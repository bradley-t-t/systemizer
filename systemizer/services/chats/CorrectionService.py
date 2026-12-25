"""Has every message the owner typed ruled on once, so a criticism they gave once changes the system behind it. An agent's word is not
enough: a message with no ruling comes back, and a fix counts only with a change that was begun and can be put back."""
import datetime

from systemizer.services.chats import ChatReadService as reader
from systemizer.services.chats import ChatRecordService as record
from systemizer.services.hints import HintLogService as log
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeService import TEXT, shape
from systemizer.services.notices.NoticeStoreService import Refused

SLUG = "owner-corrections"
# The days of chats a run reads, and how long a ruling is kept: longer, or a message would be ruled on twice.
READ_DAYS, KEPT_DAYS = 7, 60
# The messages one run takes, oldest first, and the changes it may make, so each one gets a real look.
MOST, MOST_CHANGES = 200, 3
RULINGS = ("none", "once", "covered", "fixed", "asked", "later")
WHY_LIMIT = 300


def waiting():
    """The messages nobody has ruled on, each once."""
    ruled, found = record.read(SLUG)["ruled"], {}
    for chat in reader.chats(READ_DAYS):
        for row in chat["said"]:
            if row["id"] not in ruled or ruled[row["id"]]["ruling"] == "later":
                found.setdefault(row["id"], {**row, "chat": chat["title"], "file": chat["file"]})
    return sorted(found.values(), key=lambda row: row["at"])[:MOST]


def facts(settles):
    """(what waits as lines for the prompt, or none). `settles` is whether this run also ends the proof of its own changes."""
    rows = waiting()
    with record.writing(SLUG) as kept:
        floor = (datetime.date.today() - datetime.timedelta(days=KEPT_DAYS)).isoformat()
        kept["ruled"] = {name: old for name, old in kept["ruled"].items() if old["on"] >= floor and old["ruling"] != "later"}
        ruled = kept["ruled"]
    changes, today = log.whole()["changes"], datetime.date.today().isoformat()
    mine = {old["change"]: old for old in ruled.values() if old.get("change") in changes}
    over = [name for name in mine if changes[name]["state"] == "proving" and changes[name]["until"] <= today] if settles else []
    if not rows and not over:
        return []
    out = [f"The messages, {len(rows)} of them: {record.handed(SLUG, rows)}"] if rows else []
    if mine:
        out += ["What the owner corrected before, and the change made for it:"]
        out += [f'- "{old["said"]}" on {old["at"][:10]}: {name}, {changes[name]["state"]}. {changes[name]["does"]}' for name, old in mine.items()]
    return out + (["Changes whose days are over. Look at each result, then hold it or undo it:", *(f"- {name}: {'; '.join(changes[name]['results'])}" for name in over)] if over else [])


def left():
    """What this run was to rule on and did not, in words, or None."""
    missed = record.left(SLUG)
    return f"{len(missed)} messages have no ruling" if missed else None


def one_ruling(given, kept):
    """A ruling as it is kept, once it holds up."""
    name, ruling = given.get("id"), given.get("ruling")
    if name not in kept["handed"]:
        raise Refused(f"No message of this run has the id {name}.")
    if ruling not in RULINGS:
        raise Refused(f'The ruling on {name} is "{ruling}", not one of {", ".join(RULINGS)}.')
    why = " ".join(str(given.get("why") or "").split())
    if ruling != "none" and not 0 < len(why) <= WHY_LIMIT:
        raise Refused(f"The ruling on {name} needs a `why` of 1 to {WHY_LIMIT} characters.")
    fresh = {"ruling": ruling, "on": datetime.date.today().isoformat(), **({"why": why} if why else {})}
    if ruling == "fixed":
        if log.whole()["changes"].get(given.get("change"), {}).get("state") not in ("proving", "held"):
            raise Refused(f"The ruling on {name} is `fixed`, so `change` names one that start_change began and that still stands.")
        fresh["change"] = given["change"]
    if ruling == "asked" and not store.away() and not store.read("approvals", str(given.get("approval") or "none")):
        raise Refused(f"The ruling on {name} is `asked`, so `approval` is the id you gave ask_approval.")
    return name, fresh


def rule_corrections(values):
    rulings = values.get("rulings")
    if not isinstance(rulings, list) or not rulings or not all(isinstance(one, dict) for one in rulings):
        raise Refused("rulings is not a list of objects.")
    rows = {row["id"]: row for row in waiting()}
    with record.writing(SLUG) as kept:
        fresh = dict(one_ruling(one, kept) for one in rulings)
        whole, today = {**kept["ruled"], **fresh}, datetime.date.today().isoformat()
        if len({one["change"] for one in whole.values() if one.get("change") and one["on"] == today}) > MOST_CHANGES:
            raise Refused(f"A run makes at most {MOST_CHANGES} changes. Rule `later` on the rest, and the next run gets them again.")
        for name, one in fresh.items():
            if one["ruling"] in ("fixed", "asked"):
                one.update(at=rows.get(name, {}).get("at", today), said=rows.get(name, {}).get("said", "")[:WHY_LIMIT])
        kept["ruled"] = whole
    return {"ruled": len(fresh), "left": record.left(SLUG)}


TOOLS = {
    "rule_corrections": (rule_corrections, "Record what you ruled on messages the owner typed, as many at once as you like. `left` in the answer names the ones with no ruling yet.",
                         shape(("rulings",), rulings={"type": "array", "minItems": 1, "items": {"type": "object", "required": ["id", "ruling"], "properties": {
                             "id": TEXT, "ruling": {"type": "string", "enum": list(RULINGS), "description": "`none`: no criticism. `once`: a criticism no other use of a system would meet. "
                                                    "`covered`: the system has changed already. `fixed`: you changed it. `asked`: it waits for the owner's yes. `later`: this run has made all the changes it may."},
                             "why": {"type": "string", "maxLength": WHY_LIMIT, "description": "The reason, for every ruling but `none`."},
                             "change": {"type": "string", "description": "With `fixed`: the id you gave start_change."},
                             "approval": {"type": "string", "description": "With `asked`: the id you gave ask_approval."}}}}), False),
}
