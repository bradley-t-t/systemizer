"""Reads the chat files of each agent into one form: rows of (kind, time, text), where a kind is `said` for the owner's words, `answer` for
the agent's, `skill` for one that started, by name, and `title`. A chat a program started, with nobody in it, gives None.

Each form was written from chats the agent itself left. The fields it reads are the agent's own and may change with a version, so one
that is missing leaves a row out and never fails."""
import contextlib
import datetime
import json
import pathlib
import re
import sqlite3

STAMP = "%Y-%m-%dT%H:%M:%S"
# What an agent writes in the owner's name when a skill starts, and where the skill's own name is in it.
SKILL_BODY = re.compile(r"Base directory for this skill: (.+)")


def rows_of(file):
    with open(file, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            with contextlib.suppress(ValueError):
                row = json.loads(line)
                if isinstance(row, dict):
                    yield row


def at_ms(milliseconds):
    whole = int(milliseconds or 0)
    return datetime.datetime.fromtimestamp(whole // 1000, datetime.timezone.utc).strftime(STAMP) + f".{whole % 1000:03d}Z"


def texts(parts, *kinds):
    """The words in a message's parts, which are a text or a list."""
    if isinstance(parts, str):
        return parts
    return "\n".join(one["text"] for one in parts or [] if isinstance(one, dict) and isinstance(one.get("text"), str) and (not kinds or one.get("type") in kinds))


def part(row, *names):
    """A field some way down, or an empty map."""
    for name in names:
        row = row.get(name) if isinstance(row, dict) else None
    return row or {}


def codex(file):
    out = []
    for row in rows_of(file):
        inside, at = part(row, "payload"), row.get("timestamp", "")
        # `codex exec` and the helpers an agent starts name themselves here.
        if row.get("type") == "session_meta" and (not isinstance(inside.get("source"), str) or inside["source"] == "exec"):
            return None
        item = part(inside, "item")
        if inside.get("type") == "item_completed" and item.get("type") == "UserMessage":
            out.append(("said", at, texts(item.get("content"), "text")))
        elif row.get("type") == "response_item" and inside.get("role") == "assistant":
            out.append(("answer", at, texts(inside.get("content"))))
    return out


def qwen(file):
    out, person = [], False
    for row in rows_of(file):
        at, words = row.get("timestamp", ""), texts(part(row, "message", "parts"))
        if row.get("type") == "system":
            # Only its own screen keeps these.
            person = person or row.get("subtype") == "file_history_snapshot"
            asked = part(row, "systemPayload")
            if row.get("subtype") == "slash_command" and asked.get("phase") == "invocation":
                out.append(("said", at, str(asked.get("rawCommand") or "")))
        elif row.get("provenance") == "real_user" and not SKILL_BODY.match(words):
            out.append(("said", at, words))
        elif row.get("type") == "assistant":
            out.append(("answer", at, words))
    return out if person else None


def copilot(file):
    out = []
    for row in rows_of(file):
        inside, at = part(row, "data"), row.get("timestamp", "")
        if row.get("type") == "user.message":
            # Only its own screen gives a message this id.
            if not inside.get("clientTurnId"):
                return None
            out.append(("said", at, str(inside.get("content") or "")))
        elif row.get("type") == "assistant.message":
            out.append(("answer", at, str(inside.get("content") or "")))
        elif row.get("type") == "skill.invoked":
            out.append(("skill", at, str(inside.get("name") or "")))
    return out


def grok(file):
    with contextlib.suppress(OSError, ValueError):
        about = json.loads((pathlib.Path(file).parent / "summary.json").read_text(encoding="utf-8"))
        if about.get("session_kind") == "headless":
            return None
    out = []
    for row in rows_of(file):
        update = part(row, "params", "update")
        kind = {"user_message_chunk": "said", "agent_message_chunk": "answer"}.get(update.get("sessionUpdate"))
        if kind:
            out.append((kind, at_ms(row.get("timestamp_us", 0) // 1000), str(part(update, "content").get("text") or "")))
    return out


def talked(out):
    """These chats do not say whether a program started them. One that did holds a single message, so a chat with one is left out."""
    return out if sum(kind == "said" for kind, _, _ in out) > 1 else None


def gemini(file):
    out = []
    for row in rows_of(file):
        at, words = row.get("timestamp", ""), texts(row.get("displayContent") or row.get("content"))
        if row.get("type") == "user" and words and not words.startswith("<session_context>"):
            out.append(("said", at, words))
        elif row.get("type") == "gemini":
            out += [("skill", at, str(part(call, "args").get("name") or "")) for call in row.get("toolCalls") or [] if part(call).get("name") == "activate_skill"]
            out.append(("answer", at, words))
    return talked(out)


def kimi(file):
    out = []
    for row in rows_of(file):
        at, inside = at_ms(row.get("time")), part(row, "event", "part")
        if row.get("type") == "turn.prompt" and part(row, "origin").get("kind") == "user":
            started = part(row, "origin", "skillActivations") or []
            out += [("said", at, f"/{one.get('skillName')} {one.get('skillArgs') or ''}") for one in started] or [("said", at, texts(row.get("input")))]
        elif inside.get("type") == "text":
            out.append(("answer", at, str(inside.get("text") or "")))
    return talked(out)


def opencode(file, since):
    """Every chat in its one database: [(name, rows)]."""
    found = []
    with contextlib.suppress(sqlite3.Error), contextlib.closing(sqlite3.connect(f"{pathlib.Path(file).as_uri()}?mode=ro", uri=True)) as held:
        chats = held.execute("select id, title, permission from session where parent_id is null and time_updated > ?", (since * 1000,)).fetchall()
        for name, title, barred in chats:
            # `opencode run` bars the question tool, since nobody is there to answer.
            if '"question"' in (barred or ""):
                continue
            out = [("title", "", title or "")]
            for made, data, message in held.execute("select p.time_created, p.data, m.data from part p join message m on m.id = p.message_id "
                                                    "where p.session_id = ? order by p.time_created, p.id", (name,)):
                words, role = json.loads(data), json.loads(message).get("role")
                if words.get("type") != "text" or words.get("synthetic"):
                    continue
                skill = SKILL_BODY.search(words.get("text", "")) if role == "user" else None
                if skill:
                    out.append(("skill", at_ms(made), pathlib.PurePath(skill[1].strip()).name))
                else:
                    out.append(("said" if role == "user" else "answer", at_ms(made), words.get("text", "")))
            found.append((name, out))
    return found


FORMS = {"codex": codex, "qwen": qwen, "copilot": copilot, "grok": grok, "gemini": gemini, "kimi": kimi}
