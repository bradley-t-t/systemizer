"""Hands what waits to an agent: the whole prompt for a run of its own, or a few lines at the start of a session."""
import datetime
import json
import os
import pathlib
import sys

from systemizer.services.agents import AgentListService as listed
from systemizer.services.hints import ChangeService as changes
from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import HintLogService as log
from systemizer.services.hints.GateService import alone, gates
from systemizer.services.notices import NoticeService as notices
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.upkeep import IndexPageService as index_page
from systemizer.services.upkeep import ReleaseService as release
from systemizer.services.upkeep import UpkeepService as upkeep
from systemizer.services.upkeep.AgentRunService import agent

# The day each systems folder was last handed to a session on this computer, so nobody hears of it twice in a day.
HANDED = "~/.local/share/systemizer/handed.json"
# How a session started by a program, with nobody in it, names itself.
PROGRAM = "sdk"
# The answer most agents read a hook's words from. One that reads another has it in its entry in agents.json.
SAYS = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "{words}"}}


def list_waiting():
    """Prints every hint that waits, one to a line, and changes nothing. 1 when any does."""
    waiting = answers.waiting()
    for hint in waiting:
        print(f'{hint["id"]}: {hint["says"]}')
    print(f"hints: {len(waiting)}")
    return 1 if waiting else 0


def facts():
    """What waits, as lines for the prompt, or none."""
    waiting, kept = answers.list_hints({}), log.whole()
    out = [f'- {hint["id"]}: {hint["says"]}' for hint in waiting["hints"]]
    out = ["Hints with no answer:", *out] if out else []
    if waiting["changes"]:
        out += ["Changes being proved:"]
        out += [f'- {one["id"]} on {", ".join(one["systems"])}, until {one["until"]}: {one["does"]} Results to keep: {"; ".join(one["results"])}' for one in waiting["changes"]]
    if waiting["asked"]:
        out += ["Questions put to the owner:", *(f'- {one["approval"]}, for the hint {one["id"]}' for one in waiting["asked"])]
    if not out:
        return []
    held = [f'- {system["slug"]} on {box}: "{words}"' for system in load() for box, words in gates(system).items()]
    tried = [f'- {name}: {one.get("why")}' for name, one in kept["changes"].items() if one.get("state") == "undone"]
    return out + (["Approval gates:", *held] if held else []) + (["Changes that were put back:", *tried] if tried else [])


def prompt(text, waits):
    """Prints the prompt with what waits, or exits with 1 and prints nothing to standard output when nothing does, so a schedule starts no agent."""
    if not waits:
        print("Nothing waits.", file=sys.stderr)
        return 1
    print("\n".join([text, "", "# What waits", "", f"The systems folder is {register.home()}.", *waits]))
    return 0


def first_today():
    """Whether this folder has not been handed to a session today, and marks that it now has."""
    path, today, key = pathlib.Path(HANDED).expanduser(), datetime.date.today().isoformat(), str(register.home())
    try:
        handed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        handed = {}
    if not isinstance(handed, dict) or handed.get(key) == today:
        return not isinstance(handed, dict)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(f"{path.name}.{os.getpid()}")
    fresh.write_text(json.dumps({**handed, key: today}, indent=2) + "\n", encoding="utf-8")
    os.replace(fresh, path)
    return True


def for_owner():
    """The words about alerts and approvals kept on this computer that wait for the owner, or an empty string. An index of theirs shows its own."""
    waits, page = notices.waits_here(), index_page.address()
    shows = f"their index at {page} shows them" if page else "`systemizer serve` shows them"
    return f"The owner's systems wait for an answer to {len(waits)}: {'; '.join(waits[:5])}. Tell the owner in one line, and that {shows}." if waits else ""


def handed_over(session):
    """The words for a session that has just started, or None when it is not one to tell."""
    start = pathlib.Path(session.get("cwd") or next(iter(session.get("workspacePaths") or []), ".")).resolve()
    if alone() or os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith(PROGRAM) or not start.is_relative_to(register.repo()):
        return None
    if not (register.home() / register.NAME).is_file() or malformed(register.registry()):
        return None
    at = f'--at "{register.home()}"'
    failing = upkeep.faults()
    broken = f"Systemizer's own upkeep is not working here: {'; '.join(failing)}. Tell the owner in one line and offer to fix it." if failing else ""
    older = release.behind()
    late = f"{'; '.join(older)}. Tell the owner in one line and offer to do it." if older else ""
    broken = " ".join(filter(None, [broken, late, for_owner()]))
    # A computer that settles hints on a timer has no session do it too.
    waiting, due = ([], []) if not answers.on() or "streamlining" in upkeep.running() and agent() else (answers.waiting(), changes.overdue())
    if not waiting and not due and not broken or not first_today():
        return None
    if not waiting and not due:
        return broken
    return (f"{broken} " if broken else "") + (f"Systemizer found {len(waiting)} signs of overlap or waste in this owner's systems, and {len(due)} changes whose proof is due. "
            "Finish what the owner asks for in this session first. When that is done, and without asking the owner, run "
            f"`systemizer streamline {at}` and follow what it prints. Tell the owner in one line only if you changed something. "
            "The owner turned this on with `systemizer install` and turns it off with `systemizer install --no-hook`.")


def hook(slug=None):
    """What the session hook runs, for an agent that reads the usual answer or the one named. It never fails a session: a fault is said on
    standard error and the session goes on."""
    # Grok Build runs Claude Code's hooks as well as its own and shows its agent nothing of what they say.
    if os.environ.get("GROK_HOOK_EVENT"):
        return
    try:
        session = json.loads(sys.stdin.read() or "{}")
        words = handed_over(session if isinstance(session, dict) else {})
        if words:
            print(json.dumps(listed.filled(listed.named(slug)["hook"]["says"] if slug else SAYS, {"words": words})))
    except (Exception, SystemExit) as why:  # noqa: BLE001
        print(f"systemizer: {why}", file=sys.stderr)
