"""Which hints still wait for an answer, and the tools an agent answers them with."""
import datetime
import os

from systemizer.services.hints import HintLogService as log
from systemizer.services.hints.HintService import hints
from systemizer.services.notices.NoticeService import said
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load

# What marks the id of a hint that only a computer with the private folder can see.
PRIVATE = "private:"
# The hint that is about every system at once, so the private reading of it covers the public one.
EVERY = "goals"
ANSWERS = ("keep", "fix", "ask")
WHY_LIMIT, MOST_READ = 300, 20


def on():
    """Whether this setup takes part. `"streamline": "off"` in the register turns all of it off."""
    return register.registry().get("streamline") != "off"


def found():
    """Every hint, the repository's own first. One that only the private systems bring out has an id of its own, so its answer
    is kept with them."""
    if not on():
        return []
    with register.public_only():
        public = hints(load(), register.tracked(), register.read)
    if len(log.folders()) == 1:
        return public
    names = {system["slug"] for system in register.registry(private=False)["systems"]}
    told = {one["id"] for one in public}
    return public + [dict(one, id=PRIVATE + one["id"]) for one in hints(load(), register.tracked(), register.read)
                     if one["id"] not in told or not one["systems"] or set(one["systems"]) - names]


def answered(hint, kept):
    """Whether a hint has an answer that still holds. One to a hint whose facts have changed since does not, and neither does a
    fix whose change is over while the hint still stands."""
    answer = kept["answers"].get(hint["id"])
    if not answer or answer.get("seen") != hint["seen"]:
        return False
    return answer.get("answer") != "fix" or kept["changes"].get(answer.get("change"), {}).get("state") == "proving"


def waiting():
    kept = log.whole()
    left = [hint for hint in found() if not answered(hint, kept)]
    both = any(hint["id"] == PRIVATE + EVERY for hint in left)
    return [hint for hint in left if not both or hint["id"] != EVERY]


def list_hints(_):
    kept = log.whole()
    return {"hints": [{"id": hint["id"], "systems": hint["systems"], "says": hint["says"]} for hint in waiting()],
            "asked": [{"id": name, "approval": answer.get("approval")} for name, answer in kept["answers"].items() if answer.get("answer") == "ask"],
            "changes": [{"id": name, **change} for name, change in kept["changes"].items() if change.get("state") == "proving"]}


def was_read(name, systems):
    """Whether a line of `read` names something real: a path here, or a line of the systems' own `files`, which may be on another computer."""
    held = {line for system in load() if not systems or system["slug"] in systems for line in system["files"]}
    return name in held or any((top / os.path.expanduser(name)).exists() for top in (register.home(), *register.tops()))


def answer_hint(values):
    name, answer = values.get("id"), values.get("answer")
    hint = next((one for one in found() if one["id"] == name), None)
    if not hint:
        raise Refused(f"No hint has the id {name}. Call list_hints for the ones that wait.")
    if answer not in ANSWERS:
        raise Refused(f'answer is "{answer}", not one of {", ".join(ANSWERS)}.')
    given = {"seen": hint["seen"], "answer": answer, "why": said(values, "why", WHY_LIMIT)}
    read = values.get("read")
    if not isinstance(read, list) or not 0 < len(read) <= MOST_READ or not all(isinstance(one, str) and one.strip() for one in read):
        raise Refused(f"read is not a list of 1 to {MOST_READ} files. Name the files you read to decide this.")
    missing = [one for one in read if not was_read(one, hint["systems"])]
    if missing:
        raise Refused(f"read names {', '.join(missing)}, which is no file here and no line in the `files` of the systems the hint is about.")
    if answer == "fix":
        given["change"] = values.get("change")
        if log.whole()["changes"].get(given["change"], {}).get("state") != "proving":
            raise Refused("A fix names in `change` one that start_change began and that is still being proved.")
    if answer == "ask":
        given["approval"] = said(values, "approval", 80)
    keep(hint, {**given, "read": read, "on": datetime.date.today().isoformat()})
    return {"answered": True, "id": name}


def keep(hint, answer):
    """Saves an answer, and drops the ones whose hint is gone."""
    private = hint["id"].startswith(PRIVATE)
    live = {one["id"] for one in found()}
    with log.writing(private) as data:
        data["answers"] = {name: old for name, old in data["answers"].items() if name in live}
        data["answers"][hint["id"]] = answer
    if hint["id"] == PRIVATE + EVERY and answer["answer"] == "keep":
        public = next((one for one in found() if one["id"] == EVERY), None)
        if public and not answered(public, log.whole()):
            # The words of the private answer stay with the private systems.
            keep(public, {**answer, "seen": public["seen"], "why": "Read side by side with every other system the owner has.",
                          "read": [register.NAME]})
