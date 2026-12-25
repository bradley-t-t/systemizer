"""Keeps where each missing loop stands on its way to being built. The charts say which loops are missing. `loops` in streamline.json
says what was done about one, until a second reader has ruled on it: whoever builds a loop never says that it works."""
import datetime
import hashlib
import json
import os

from systemizer.services.hints import HintLogService as log
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeService import answered, said, system_of
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.upkeep import UpkeepStateService as state

SLUG = "loop-builder"
# Names the default system an agent was started for, so the builder's own run can be kept from ruling.
RUN = "SYSTEMIZER_RUN"
MISS = "miss"
RECORDS, RULINGS = ("built", "declined", "asked"), ("proven", "waiting", "returned", "dropped")
TEXT_LIMIT = 300
# Times one loop may be built and not work before it rests, and for how many days.
TRIES, REST_DAYS = 3, 30
# The longest a second reader waits before it looks for the proof of a loop again.
MOST_WAIT = 60
# Days after which a run that settled nothing is tried again on the same loops.
IDLE_DAYS = 7
# Days a loop may wait with nothing done about it before `check` says so.
WAIT_DAYS = 14


def today():
    return datetime.date.today()


def days_since(day):
    try:
        return (today() - datetime.date.fromisoformat(day)).days
    except (TypeError, ValueError):
        return MOST_WAIT


def boxes(systems):
    """{"slug/box": (the system, what the box says, its kind)} for every box on these charts."""
    return {f'{system["slug"]}/{node[0]}': (system, " ".join(node[1].replace("\n", ". ", 1).split()), node[4] if len(node) > 4 and node[4] else "part")
            for system in systems for node in system["now"]["nodes"]}


def undone(record, changes):
    """Whether what was built for a loop has been put back since."""
    return record["state"] == "built" and changes.get(record.get("change"), {}).get("state") == "undone"


def spent(record):
    return record["state"] == "returned" and record.get("tries", 0) >= TRIES and days_since(record.get("on")) < REST_DAYS


def heard(record):
    """Whether it is time to act on a question put to the owner. The index of a Claude artifact keeps its answers where no script
    reads them, so there an agent looks once in a while."""
    if store.away():
        return days_since(record.get("on")) >= IDLE_DAYS
    item = store.read("approvals", record.get("approval"))
    return not item or answered("approvals", item)


def waiting():
    """{key: its record or None} for every missing loop that can be built now."""
    kept = log.whole()
    busy = {slug for change in kept["changes"].values() if change.get("state") == "proving" for slug in change["systems"]}
    found = {}
    for key, (system, _, kind) in boxes(load()).items():
        record = kept["loops"].get(key)
        if kind != MISS or system["slug"] in busy:
            continue
        if not record or record["state"] == "returned" and not spent(record) or undone(record, kept["changes"]) or record["state"] == "asked" and heard(record):
            found[key] = record
    return found


def to_rule():
    """{key: its record} for every loop a second reader has to rule on: one that was turned down, one whose proof can be read by now,
    and one whose box was changed before anybody ruled."""
    kept, drawn = log.whole(), boxes(load())
    slugs = {system["slug"] for system in load()}
    found = {}
    for key, record in kept["loops"].items():
        if key.partition("/")[0] not in slugs or undone(record, kept["changes"]):
            continue
        changed = key not in drawn or drawn[key][2] != MISS
        if changed or record["state"] == "declined" or record["state"] == "built" and record.get("ready", "") <= today().isoformat():
            found[key] = record
    return found


def unruled():
    """Loops whose box no longer says they are missing while no second reader has ruled, one line each."""
    drawn = boxes(load())
    return [f"{key} is no longer drawn as missing and no second reader has ruled on it; draw it as missing again, or have `systemizer prove` followed"
            for key in log.whole()["loops"] if key in drawn and drawn[key][2] != MISS]


def self_drawn(base, kept, before):
    """At the door: loops this change both builds and draws as working."""
    began = {slug for name, change in kept["changes"].items() if name not in before["changes"] for slug in change["systems"]}
    was, now = boxes(base["systems"]), boxes(register.registry()["systems"])
    return [f"{key} is built and drawn as working in one change; leave it drawn as missing until a second reader has seen it work"
            for key, (system, _, kind) in was.items() if kind == MISS and system["slug"] in began and key in now and now[key][2] != MISS]


def mark_waiting():
    """Keeps the day each loop that waits was first seen waiting."""
    old, drawn, kept = state.job(SLUG).get("missing") or {}, boxes(load()), log.whole()["loops"]
    # One whose system is proving another change waits all the same.
    held = [key for key in old if key in drawn and drawn[key][2] == MISS and key not in kept]
    now = {key: old.get(key, today().isoformat()) for key in [*waiting(), *held]}
    if now != old:
        state.note(SLUG, missing=now or None)


def stuck():
    """Loops that were built again and again and never worked, and ones nothing was done about for too long, one line each."""
    drawn = boxes(load())
    return [f'{SLUG} built {key} {record["tries"]} times and it never worked: {record.get("why")}'
            for key, record in log.whole()["loops"].items() if key in drawn and spent(record)] + [
        f"{key} has been drawn as missing since {day} and {SLUG} has done nothing about it"
        for key, day in (state.job(SLUG).get("missing") or {}).items() if key in drawn and drawn[key][2] == MISS and days_since(day) >= WAIT_DAYS]


def seen(loops):
    """One value that stays the same for as long as the loops that wait do."""
    drawn, changes = boxes(load()), log.whole()["changes"]
    rows = [(key, drawn[key][1], record, bool(record and undone(record, changes))) for key, record in sorted(loops.items())]
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def idle():
    """Whether the last run settled nothing and nothing has changed since, so another would see the same."""
    job = state.job(SLUG)
    return job.get("idle") == seen(waiting()) and days_since(job.get("idle_on")) < IDLE_DAYS


def mark_idle(before):
    """Keeps that a run left every loop as `before` had it, or that it did not."""
    after = seen(waiting())
    state.note(SLUG, idle=after if after == before else None, idle_on=today().isoformat() if after == before else None)


def told(key, record, drawn):
    """One loop as lines for a prompt."""
    system, words, kind = drawn.get(key, (None, record and record.get("box"), None))
    out = [f"- {key}: {words}"] + ([f'  The goal of its system: {system["goal"]}'] if system else [])
    if kind and kind != MISS:
        out.append(f"  Its box is a {kind} now, and nobody has ruled on it.")
    if kind is None:
        out.append("  Its box is gone from the chart, and nobody has ruled on it.")
    for name, words in (("state", "Last recorded as"), ("why", "Reason"), ("shows", "What a run that proves it shows"), ("change", "Change"), ("approval", "Approval"),
                        ("tries", "Times it was built and sent back"), ("must", "Sent back by the second reader, so it may not be declined again")):
        if record and record.get(name):
            out.append(f"  {words}." if name == "must" else f"  {words}: {record[name]}")
    return out


def facts():
    """What waits for the builder, as lines for the prompt, or none."""
    found, drawn, kept = waiting(), boxes(load()), log.whole()
    if not found:
        return []
    out = ["Missing loops:"] + [line for key, record in found.items() for line in told(key, record, drawn)]
    undo = [f'- {name}: {one.get("why")}' for name, one in kept["changes"].items() if one.get("state") == "undone"]
    busy = sorted({slug for change in kept["changes"].values() if change.get("state") == "proving" for slug in change["systems"]})
    return out + (["Changes that were put back:", *undo] if undo else []) + ([f"Proving a change now, so change nothing on them: {', '.join(busy)}"] if busy else [])


def proof_facts():
    """What waits for the second reader, as lines for the prompt, or none."""
    drawn = boxes(load())
    return [line for key, record in to_rule().items() for line in told(key, record, drawn)]


def day_of(values, name):
    try:
        day = datetime.date.fromisoformat(values.get(name) or "")
    except (TypeError, ValueError):
        raise Refused(f"{name} is not a day such as 2027-01-31.") from None
    if not today() <= day <= today() + datetime.timedelta(days=MOST_WAIT):
        raise Refused(f"{name} is not between today and {MOST_WAIT} days from now.")
    return day


def is_private(key):
    """Whether the repository's own register does not hold this box, so nothing about it may reach the repository."""
    return key not in boxes(system for system in register.registry(private=False)["systems"] if "now" in system)


def record_loop(values):
    """What the builder did about one missing loop."""
    key, now = f'{system_of(values.get("system"))["slug"]}/{values.get("box")}', values.get("state")
    found = boxes(load()).get(key)
    if not found or found[2] != MISS:
        raise Refused(f"{key} is not a missing loop on its chart. Leave the box as a miss: only a second reader draws it as working.")
    if now not in RECORDS:
        raise Refused(f'state is "{now}", not one of {", ".join(RECORDS)}.')
    kept = log.whole()
    old = kept["loops"].get(key, {})
    # The owner's no to a question outranks the second reader.
    if now == "declined" and old.get("must") and old["state"] != "asked":
        raise Refused(f"The second reader has ruled that {key} must be built: {old.get('why')}")
    record = {"state": now, "box": found[1], "why": said(values, "why", TEXT_LIMIT), "on": today().isoformat(),
              **{name: old[name] for name in ("tries", "must") if old.get(name)}}
    if now == "built":
        change = kept["changes"].get(values.get("change"), {})
        if change.get("state") != "proving" or found[0]["slug"] not in change["systems"]:
            raise Refused("A loop that was built names in `change` one that start_change began on its system and that is still being proved.")
        # A loop put back by an undo was a try that did not work.
        record.update(change=values["change"], shows=said(values, "shows", TEXT_LIMIT), ready=day_of(values, "ready").isoformat(),
                      **({"tries": old.get("tries", 0) + 1} if old and undone(old, kept["changes"]) else {}))
    if now == "asked":
        record["approval"] = said(values, "approval", 80)
    with log.writing(is_private(key)) as data:
        data["loops"][key] = record
    return {"recorded": True, "loop": key, "next": "Leave its box as it is, and commit streamline.json with the change."}


def rule_loop(values):
    """What the second reader found about one loop."""
    if os.environ.get(RUN) == SLUG:
        raise Refused("The run that builds loops never rules on one. Record what you built with record_loop and leave the ruling to a second reader.")
    key, ruling = f'{values.get("system")}/{values.get("box")}', values.get("ruling")
    old = log.whole()["loops"].get(key)
    if not old:
        raise Refused(f"Nothing was recorded about {key}, so there is nothing to rule on.")
    if ruling not in RULINGS:
        raise Refused(f'ruling is "{ruling}", not one of {", ".join(RULINGS)}.')
    kind = boxes(load()).get(key, (None, None, None))[2]
    fits = {"proven": kind not in (None, MISS), "dropped": kind is None}.get(ruling, kind == MISS)
    if not fits:
        raise Refused({"proven": f"Draw {key} as a check or a gate first, then rule.", "dropped": f"Take {key} off its chart first, then rule."}.get(
            ruling, f"Draw {key} as a miss again first, then rule."))
    why, saw = said(values, "why", TEXT_LIMIT), said(values, "saw", TEXT_LIMIT)
    record = None
    if ruling == "waiting":
        if old["state"] != "built":
            raise Refused("Only a loop that was built can wait for its proof.")
        # Each wait is at least twice as long as the last, so a proof that never comes costs less and less.
        waits = old.get("waits", 0) + 1
        ready = max(day_of(values, "ready"), today() + datetime.timedelta(days=min(2 ** (waits - 1), MOST_WAIT)))
        record = {**old, "why": why, "waits": waits, "ready": ready.isoformat()}
    if ruling == "returned":
        record = {"state": "returned", "box": old["box"], "why": why, "on": today().isoformat(), "tries": old.get("tries", 0) + (old["state"] == "built"),
                  **({"must": True} if old["state"] == "declined" or old.get("must") else {})}
    private = key in next((log.read(folder)["loops"] for folder, own in log.folders() if own), {})
    with log.writing(private) as data:
        have = {system["slug"] for system in register.registry()["systems"]}
        data["loops"] = {name: one for name, one in data["loops"].items() if name != key and name.partition("/")[0] in have} | ({key: record} if record else {})
    return {"ruled": True, "loop": key, "ruling": ruling, "saw": saw, "next": "Run `systemizer build`, and commit streamline.json with the register."}
