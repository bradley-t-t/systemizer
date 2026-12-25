"""Reads the owner's own Claude Code chats on this computer: what they typed, and the skills that ran. Nothing read here leaves the
computer except to the owner's own agent, and a chat that a program started is left out."""
import datetime
import hashlib
import json
import pathlib
import re
import time

CHATS = "~/.claude/projects"
DAY = 24 * 3600
# A chat is read once nobody has written in it for this long, so a fault put right in the same chat is seen with its fix.
QUIET = 3600
SAID, BEFORE = 3000, 900
# How a chat started by a program, with nobody in it, names itself.
PROGRAM = "sdk"
TAGGED = re.compile(r"<([a-z_-]+)\b[^>]*>.*?</\1\b[^>]*>|<[a-z_-]+\b[^>]*/>", re.S)
COMMAND = re.compile(r"<command-name>/?([^<]+)</command-name>")
# In a project's thread the owner's words come wrapped with what they answer, and only the one marked is new and theirs.
WRAPPED = re.compile(r'<message\b(?=[^>]*\btrigger="true")(?=[^>]*\bfrom="human")(?=[^>]*\btrust="principal")[^>]*>(.*?)</message>', re.S)


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(part.get("text", "") for part in content or [] if isinstance(part, dict) and part.get("type") == "text")


def own_words(text):
    """What the owner typed, without what programs put around it."""
    return TAGGED.sub(" ", "\n".join(WRAPPED.findall(text)) if text.lstrip().startswith("<wake") else text).strip()


def typed(row):
    """The words of a row the owner typed, or an empty string for any other."""
    if row.get("type") == "attachment":
        source = row.get("attachment") or {}
        if source.get("type") != "queued_command":
            return ""
        content = source.get("prompt")
    elif row.get("type") == "user":
        source, content = row, (row.get("message") or {}).get("content")
    else:
        return ""
    # An older chat does not say who wrote a row. There, what a tool returned is a list with no text in it.
    if (source.get("origin") or {"kind": "human"}).get("kind") != "human":
        return ""
    return own_words(text_of(content))


def skill_of(row):
    """The skill a row starts, or None."""
    if row.get("invokedSkill"):
        return row["invokedSkill"].get("name")
    message = row.get("message") or {}
    if row.get("type") == "assistant":
        return next((part.get("input", {}).get("skill") for part in message.get("content") or [] if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") == "Skill"), None)
    found = COMMAND.search(text_of(message.get("content"))) if row.get("type") == "user" else None
    return found[1].strip() if found else None


def mark(*parts):
    # A chat that is taken up again copies its earlier rows to a new file, so the file is no part of the id.
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:10]


def chat(file, since):
    """One chat as {"file", "title", "said": [what the owner typed], "skills": [the skills that ran]}."""
    before, found, last = "", {"file": str(file), "title": "", "said": [], "skills": []}, None
    with open(file, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            if row.get("type") in ("ai-title", "custom-title"):
                found["title"] = row.get("customTitle") or row.get("aiTitle") or found["title"]
            at = row.get("timestamp") or ""
            if row.get("isSidechain") or row.get("isCompactSummary") or not at or str(row.get("entrypoint", "")).startswith(PROGRAM):
                continue
            name = skill_of(row)
            # A skill's words follow the call that started it, so the two rows are one run.
            if name and at >= since and not (last and last["skill"] == name and not last["after"] and not last["ended"]):
                last = {"id": mark(at, name), "at": at, "skill": name, "after": [], "ended": ""}
                found["skills"].append(last)
            if row.get("isMeta"):
                continue
            if row.get("type") == "assistant":
                before = text_of((row.get("message") or {}).get("content")).strip() or before
                if last and not last["after"]:
                    last["ended"] = before[-BEFORE:]
                continue
            words = typed(row)
            if words and at >= since:
                found["said"].append({"id": mark(at, words), "at": at, "said": words[:SAID], "before": before[-BEFORE:]})
                if last:
                    last["after"].append(words[:BEFORE])
    return found


def chats(days):
    """The chats somebody wrote in over the last so many days and that are quiet now."""
    now = time.time()
    since = datetime.datetime.fromtimestamp(now - days * DAY, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    for file in sorted(pathlib.Path(CHATS).expanduser().glob("*/*.jsonl")):
        try:
            if now - days * DAY < file.stat().st_mtime < now - QUIET:
                yield chat(file, since)
        except OSError:
            continue
