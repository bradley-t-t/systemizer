"""Reads the owner's own chats with their agents on this computer: what they typed, and the skills that ran. Nothing read here leaves the
computer except to the owner's own agent, and a chat that a program started is left out."""
import datetime
import hashlib
import json
import pathlib
import re
import time

from systemizer.services.agents import AgentListService as listed
from systemizer.services.chats import ChatFormService as forms

DAY = 24 * 3600
# A chat is read once nobody has written in it for this long, so a fault put right in the same chat is seen with its fix.
QUIET = 3600
SAID, BEFORE = 3000, 900
# How a chat started by a program, with nobody in it, names itself.
PROGRAM = "sdk"
TAGGED = re.compile(r"<([a-z_-]+)\b[^>]*>.*?</\1\b[^>]*>|<[a-z_-]+\b[^>]*/>", re.S)
COMMAND = re.compile(r"<command-name>/?([^<]+)</command-name>")
# A skill the owner starts by name, and the words they gave it.
CALL = re.compile(r"[/$](?:skill:)?([a-z][\w:.-]*)(?:\s+(.*))?", re.S)
# How Systemizer tells an agent it started that nobody is there. A chat that opens so is none of the owner's.
STARTED = "A timer started you"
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
    """One Claude Code chat as {"file", "title", "said": [what the owner typed], "skills": [the skills that ran]}."""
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


def gathered(file, rows, since):
    """A chat of any other agent, in the same shape, from the rows its form gives."""
    before, found, last = "", {"file": str(file), "title": "", "said": [], "skills": []}, None
    for kind, at, text in rows:
        words = text.strip()
        if kind == "title":
            found["title"] = words
        elif kind == "answer":
            before = words or before
            if last and not last["after"]:
                last["ended"] = before[-BEFORE:]
        else:
            called = CALL.fullmatch(words) if kind == "said" else None
            name, words = (called[1], own_words(called[2] or "")) if called else (words, "") if kind == "skill" else (None, own_words(words))
            if name and at >= since and not (last and last["skill"] == name and not last["after"] and not last["ended"]):
                last = {"id": mark(at, name), "at": at, "skill": name, "after": [], "ended": ""}
                found["skills"].append(last)
            if words and at >= since:
                found["said"].append({"id": mark(at, words), "at": at, "said": words[:SAID], "before": before[-BEFORE:]})
                if last and not name:
                    last["after"].append(words[:BEFORE])
    found["title"] = found["title"] or next((row["said"][:80] for row in found["said"]), "")
    return found


def files(one):
    """The files one agent keeps its chats in."""
    kept = one.get("chats")
    top = pathlib.Path(kept["in"]).expanduser() if kept and "in" in kept else listed.home(one)
    return sorted(top.glob(kept["files"])) if kept else []


def read(form, file, since, floor):
    """The chats in one file of any other agent, without those a program started."""
    found = forms.opencode(file, floor) if form == "opencode" else [(None, forms.FORMS[form](file))]
    for name, rows in found:
        if rows and not any(kind == "said" and STARTED in text for kind, _, text in rows):
            yield gathered(f"{file}#{name}" if name else file, rows, since)


def chats(days):
    """The chats somebody wrote in over the last so many days and that are quiet now."""
    now = time.time()
    floor = now - days * DAY
    since, quiet = (datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime(forms.STAMP) for at in (floor, now - QUIET))
    for one in listed.known():
        for file in files(one):
            form = one["chats"]["form"]
            try:
                # One database holds every chat of OpenCode, so its own age says nothing about any of them.
                if form == "opencode":
                    yield from (held for held in read(form, file, since, floor) if all(row["at"] < quiet for row in held["said"]))
                elif floor < file.stat().st_mtime < now - QUIET:
                    yield from [chat(file, since)] if form == "claude" else read(form, file, since, floor)
            except OSError:
                continue
