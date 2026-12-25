"""Keeps every routine that failed, never started or leaves no word of how it ended, until it has run cleanly since. An agent's word
that it is fixed closes nothing: only the schedule's own record of a later clean run does."""
import contextlib
import datetime
import json
import os
import re
import shlex
import time

from systemizer.services.notices import NoticeService as notices
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.registers.SystemWordingService import unplain
from systemizer.services.routines import RoutineScheduleService as schedules
from systemizer.services.setups.HookSetupService import starts
from systemizer.services.upkeep import UpkeepStateService as state

SLUG = "routine-failure-door"
MINUTE, DAY = 60, 24 * 3600
# A look this long after the last means that the computer was off or asleep, so what was due in between is not held against a routine.
AWAKE = 30 * MINUTE
# How long after its time a routine may still not have started. Cron says only when a job ends, so its jobs get longer.
LATE, LATE_CRON = 20 * MINUTE, 60 * MINUTE
# A routine that runs every so often has stopped once it misses this many turns.
TURNS = 3
# A fault has to be there on this many looks before an agent starts, because many a routine is well again on its next run.
LOOKS = 2
# Repairs tried on one problem before the owner is told.
TRIES = 3
# The problems one repair takes, and the alerts that may wait at once, so that neither an agent nor the owner is buried.
MOST = 10
AGAIN, STOP = "Try Again", "Stop Watching It"
UNSEEN = "Nothing says how it ends, so nobody would hear of it failing."


def path():
    return state.folder() / f"{state.key()}-routines.json"


def held():
    try:
        kept = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    return {"seen": {}, "open": {}, "ignored": [], **kept}


def save(kept):
    path().parent.mkdir(parents=True, exist_ok=True)
    fresh = path().with_suffix(".new")
    fresh.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # A command line can hold what is nobody else's business.
    fresh.chmod(0o600)
    os.replace(fresh, path())


def late(one, seen, now, awake):
    """Why a routine that should have started has not, or None."""
    if one["busy"]:
        return None
    if one["every"] and now - max(seen["at"], awake) > TURNS * one["every"] + AWAKE:
        return f"It runs every {max(1, one['every'] // MINUTE)} minutes and has missed its last {TURNS} turns."
    grace = LATE_CRON if one["key"].startswith("cron:") else LATE
    if one["due"] and max(awake, seen["at"]) < one["due"] < now - grace:
        return f"It was due at {datetime.datetime.fromtimestamp(one['due']):%Y-%m-%d %H:%M} and did not start."
    return None


def fault(one, seen, now, awake):
    """(what kind of problem a routine has, why), or None."""
    if one["ok"] is False:
        return "failed", one["said"]
    if one["key"].startswith("cron:") and not one.get("reports"):
        return "unseen", UNSEEN
    missed = late(one, seen, now, awake)
    return ("late", missed) if missed else None


def upkeep_jobs(mine):
    """The other systems Systemizer comes with, as routines: one that rests after failing is a problem like any other."""
    for slug in mine:
        job = state.job(slug)
        if slug != SLUG and job:
            yield {"key": f"systemizer:{slug}", "name": slug, "how": "Systemizer's own timer", "command": f"systemizer upkeep {slug}", "file": "", "own": True,
                   "ran": str(job.get("tried")), "ok": job.get("fails", 0) < TRIES, "said": job.get("said"), "due": None, "every": None, "busy": False}


def look(mine=()):
    """Compares every routine with the last look, opens what is new and closes what has run cleanly since. Returns what is kept."""
    now, kept = time.time(), held()
    awake = kept.get("awake", now) if now - kept.get("looked", 0) < AWAKE else now
    found = {one["key"]: one for one in [*schedules.routines(now), *upkeep_jobs(mine)]}
    kept["ignored"] = [key for key in kept["ignored"] if key in found]
    seen, problems = {}, {}
    for key, one in found.items():
        old = kept["seen"].get(key, {})
        seen[key] = {"ran": one["ran"], "at": now if not old or old["ran"] != one["ran"] else old["at"]}
        wrong, before = fault(one, seen[key], now, awake), kept["open"].get(key)
        if key in kept["ignored"]:
            continue
        about = {name: one.get(name) for name in ("name", "how", "command", "file", "log", "own")}
        if wrong:
            kind, why = wrong
            problems[key] = {"since": now, "tries": 0, "looks": 0, **(before or {}), **about, "kind": kind, "why": why, "ran": one["ran"],
                             "system": None if one.get("own") else schedules.system_of(one)}
            problems[key]["looks"] += 1
        elif before and not (one["ok"] and one["ran"] != before["ran"] or before["kind"] == "unseen" or before["kind"] == "late" and one["ran"] != before["ran"]):
            # Well on paper with no run since, such as after a restart, proves nothing yet.
            problems[key] = before
    for key, before in kept["open"].items():
        if key not in found and before["tries"] and before["kind"] != "unseen":
            problems[key] = {**before, "why": "It was taken off the schedule while it was failing."}
    for key in set(kept["open"]) - set(problems):
        withdraw(key)
    kept.update(seen=seen, open=problems, looked=now, awake=awake)
    save(kept)
    return kept


def alert_id(key):
    return ("routine-" + re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-"))[:store.ID_LIMIT].strip("-")


def withdraw(key):
    """Takes the alert of a problem that is over off the page, unless the owner has answered it."""
    item = store.read("alerts", alert_id(key))
    if item and not item.get("carried"):
        with contextlib.suppress(Refused):
            notices.finish({"page": "alerts", "id": alert_id(key), "asked": item.get("asked"), "answer": item.get("answer")})


def hear():
    """Does what the owner answered."""
    kept = held()
    for key, problem in list(kept["open"].items()):
        item = store.read("alerts", alert_id(key))
        if not item or item.get("carried") or not notices.answered("alerts", item):
            continue
        answer = item["answer"]
        if answer == STOP:
            kept["ignored"].append(key)
            del kept["open"][key]
        elif answer == notices.NOTHING:
            problem["quiet"] = True
        else:
            choice = next((c["does"] for c in item.get("choices") or [] if c["label"] == answer), "")
            problem.update(tries=0, tried=0, told=False, owner=" ".join(filter(None, [answer + ".", choice, item.get("words")])))
        notices.finish({"page": "alerts", "id": alert_id(key), "asked": item["asked"], "answer": answer})
    save(kept)


def told(key):
    """Whether an alert about this problem waits for the owner."""
    item = store.read("alerts", alert_id(key))
    return bool(item and not item.get("carried"))


def moved(problem, now):
    """Whether a repair has had its chance: the routine has run again and failed again since, or a day has gone by."""
    return not problem["tries"] or problem["ran"] != problem.get("ran_then") or now - problem.get("tried", 0) > DAY


def to_repair(kept):
    now = time.time()
    found = {key: one for key, one in kept["open"].items()
             if not one.get("own") and not one.get("quiet") and not told(key) and one["looks"] >= LOOKS and one["tries"] < TRIES and moved(one, now)}
    # What fails comes before what only leaves no word.
    return dict(sorted(found.items(), key=lambda row: row[1]["kind"] == "unseen")[:MOST])


def tried(keys, got, cut=False):
    """Writes down that a repair was tried on these, and what the agent reported, or why it was cut short."""
    kept = held()
    for key in set(keys) & set(kept["open"]):
        one = kept["open"][key]
        one.update(tries=one["tries"] + 1, tried=time.time(), ran_then=one["ran"], got=got[-1500:], cut=cut)
    save(kept)


def readable(problem):
    """What the owner would call it: its system's name, or its own made plain."""
    name = next((s["name"] for s in load() if s["slug"] == (problem["system"] or problem["name"])), None) or \
        " ".join(word.capitalize() for word in re.split(r"[^A-Za-z0-9]+", problem["name"]) if word)
    return name if 0 < len(name) <= 40 and not unplain(name) else "A Scheduled Job"


PLAIN = {"failed": "It stops with an error each time it runs.", "late": "It does not start when it should.",
         "unseen": "It leaves no word of how it ended, so nobody would know if it had stopped working."}


def tell(kept, stuck=None):
    """Puts the problems no repair has settled in front of the owner. `stuck` says why no agent can start at all."""
    now, names = time.time(), {s["slug"] for s in load()}
    waiting = sum(told(key) for key in kept["open"])
    for key, one in kept["open"].items():
        spent = one.get("own") or one["tries"] >= TRIES and moved(one, now) or not one["tries"] and (stuck or now - one["since"] > DAY)
        if one.get("quiet") or told(key) or one["looks"] < LOOKS or not spent:
            continue
        if waiting >= MOST:
            break
        waiting += 1
        day = datetime.date.fromtimestamp(one["since"])
        name, since = readable(one), f"{day:%B} {day.day}"
        about = one["system"] or (one["name"] if one.get("own") else SLUG)
        tries = [{"route": f"{one['tries']} Repairs", "tried": "An agent looked for the cause and tried to fix it.", "got": "The last one was cut short." if one.get("cut") else "It has not run cleanly since."}] if one["tries"] else []
        notices.raise_alert({
            "system": about if about in names else SLUG, "by": SLUG, "id": alert_id(key), "problem": f"{name} Is Not Working",
            "harm": f"What it does has not been done properly since {since}." if one["kind"] != "unseen" else PLAIN["unseen"],
            "needs": f"{PLAIN[one['kind']]} " + (stuck or "Say whether to try again or to stop watching it. If you know the cause, write it in your own words."),
            "tried": tries, "choices": [{"label": AGAIN, "does": "An agent looks for the cause again and tries another way."},
                                        {"label": STOP, "does": "You hear no more about it. It stays on its schedule."}]})


def facts(problems):
    """The problems as lines for the prompt."""
    out = []
    for key, one in problems.items():
        out += [f'- {one["name"]}: {one["why"]}', f'  Schedule: {one["how"]}. Its file: {one["file"]}. Its system: {one["system"] or "none in the register"}.',
                f'  Command: {one["command"]}', f'  Open since {datetime.datetime.fromtimestamp(one["since"]):%Y-%m-%d %H:%M}. Repairs tried: {one["tries"]}. Alert id: {alert_id(key)}.']
        out += [f'  Its log: {one["log"]}'] if one.get("log") else []
        out += [f'  The owner said: {one["owner"]}'] if one.get("owner") else []
        out += ["  What the last repair reported: " + " ".join(one["got"].split())] if one.get("got") else []
        if one["kind"] == "unseen":
            name = re.sub(r"[^a-z0-9]+", "-", one["name"].lower()).strip("-") or "job"
            out.append(f"  The ending it lacks: ; {ending(name)}")
    return out


def ending(name):
    return f"{shlex.join(starts() or ['systemizer'])} ran {name} $?"


def listed():
    """Prints every routine that is watched and how its last run ended. 1 when one has a problem."""
    kept, bad = held(), 0
    for one in schedules.routines(time.time()):
        wrong, left = kept["open"].get(one["key"]), one["key"] in kept["ignored"]
        bad += not left and bool(wrong or one["ok"] is False)
        print(f'{one["name"]} ({one["how"].partition(",")[0].partition(":")[0]}): ' + ("Not watched, as you asked." if left else wrong["why"] if wrong else one["said"]))
    print(f"problems: {bad}")
    return 1 if bad else 0
