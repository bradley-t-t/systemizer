"""Carries the alerts and approvals kept on this computer to the owner's index, and their answers back. The upkeep's agents have no
artifact tools, so they write here. With an index that is no Claude artifact, `systemizer serve` shows these files and nothing is carried."""
import datetime
import hashlib
import json
import time

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeService import answered
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import UpkeepStateService as state
from systemizer.services.upkeep.AgentRunService import Failed

SLUG = "notices"
PROMPT = agents.PACKAGE / "constants" / "methods" / "notices.prompt.txt"
# A write to an artifact's database always asks somebody, so auto mode reviews it in the owner's place, as it does for the other agents.
# The session gets no shell and nothing that changes the page.
BARRED = ("Bash", "Edit", "Agent", "WebFetch", "WebSearch",
          *(f"mcp__claude-artifacts__{name}" for name in ("edit_version", "publish_version", "publish_files", "declare_capabilities", "delete_artifact")))
LIMITS = ("--permission-mode", "auto", "--disallowedTools", ",".join(BARRED))
# How often the index is asked for answers while something waits on it.
ASK_SECONDS = 3 * 3600
ANSWER = ("answer", "answered", "decision", "decided", "words")


def digest(item):
    """What an agent wrote in an item, as a short mark. The owner's part is left out, since the index has it first."""
    said = {key: value for key, value in item.items() if key not in ANSWER}
    return hashlib.sha256(json.dumps(said, sort_keys=True).encode()).hexdigest()[:16]


def kept():
    return {f"{page}/{name}": item for page in store.PAGES for name, item in store.every(page).items()}


def writes(items, sent):
    """The changes the index has not had yet, in the order to make them."""
    out = []
    for path, item in items.items():
        if sent.get(path) == digest(item) or path not in sent and item.get("carried"):
            continue
        out.append({"op": "update", "path": path, "data": {"carried": item["carried"]}} if item.get("carried") else {"op": "set", "path": path, "data": item})
    return out + [{"op": "delete", "path": path} for path in sent if path not in items]


def carry(_=False):
    """Brings the index and this computer in line. Returns what it did, or None when nothing waits on either."""
    target = store.index()
    if not target or (state.here() or {}).get("index") != target:
        return None
    items, job = kept(), state.job(SLUG)
    sent = job.get("sent", {}) if job.get("to") == target else {}
    out = writes(items, sent)
    waits = any(not item.get("carried") and not answered(path.partition("/")[0], item) for path, item in items.items())
    if not out and not (waits and time.time() - job.get("asked", 0) >= ASK_SECONDS):
        return None
    with agents.workplace() as place:
        (place / "writes.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        got = agents.to_artifact(PROMPT.read_text(encoding="utf-8"), place, {"INDEX": target, "WRITES": place / "writes.json"}, name="systemizer-notices", done="items", limits=LIMITS)
    if got.get("error") or not isinstance(got.get("items"), dict):
        raise Failed(f"alerts could not be carried to the index: {str(got.get('error') or 'the session gave no items')[:200]}")
    back = bring(items, got["items"], {one["path"] for one in out})
    state.note(SLUG, to=target, sent={path: digest(item) for path, item in kept().items() if path in got["items"] or item.get("carried")}, asked=time.time())
    return f"carried {len(out)} changes to the index and {back} answers back" if out or back else None


def bring(items, there, written):
    """Takes over what the index holds: the owner's answers, and what another agent raised or finished there. Returns how many answers."""
    count = 0
    with store.held():
        for path, item in there.items():
            page, _, name = path.partition("/")
            if page not in store.PAGES or not isinstance(item, dict):
                continue
            mine = store.read(page, name)
            if mine and (mine.get("carried") or mine.get("asked") != item.get("asked")):
                continue
            if answered(page, item) and not (mine and answered(page, mine)):
                count += 1
                store.write(page, name, {**(mine or item), **{key: item[key] for key in ANSWER if key in item}})
            elif not mine:
                store.write(page, name, item)
        for path, item in items.items():
            page, _, name = path.partition("/")
            if path in there or item.get("carried") or store.read(page, name) != item:
                continue
            if path in written:
                raise Failed(f"{path} did not reach the index")
            if answered(page, item):
                store.write(page, name, {**item, "carried": datetime.date.today().isoformat()})
            else:
                store.remove(page, name)
    return count
