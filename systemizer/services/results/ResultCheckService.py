"""Keeps whether each system's result is right, apart from whether it ran: a job can end well and leave an empty file behind. An agent
that repaired nothing reads the results, and a problem closes only when a later look finds the result right."""
import datetime
import os
import subprocess
import time

from systemizer.services.chats import ChatRecordService as record
from systemizer.services.hints import HintLogService as log
from systemizer.services.loops.LoopService import RUN
from systemizer.services.notices import NoticeService as notices
from systemizer.services.notices import ProblemAlertService as alerts
from systemizer.services.notices.NoticeService import said, system_of
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import switched_on as defaults
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.registers.SystemWordingService import unplain
from systemizer.services.routines import RoutineFailureService as failures
from systemizer.services.upkeep import AgentRunService as agents

SLUG, REPAIRS = "result-check", "result-repairs"
HOUR, DAY = 3600, 24 * 3600
# Each verdict, and the days it stands before the result is read again.
VERDICTS = {"right": 3, "wrong": 1, "unseen": 3, "nothing-yet": 3}
# The most results one run reads and the most problems one run repairs, so each gets a real look.
AT_ONCE, MOST = 10, 3
# A command says wrong this many times in a row before it counts, because a result may be half written.
LOOKS = 2
# A result nobody can judge this many times in a row is a problem of its own.
BLIND = 3
TRIES = 3
# A problem that is back this soon after it closed was never fixed at its cause.
BACK_DAYS = 30
# How long nothing may be read, or a problem stay open with nobody told, before `check` says so.
WAIT_DAYS = 14
LOOK_SECONDS, TEXT_LIMIT = 60, 300
AGAIN, STOP = "Try Again", "Stop Checking It"


def held():
    return shaped(record.read(SLUG))


def shaped(kept):
    for name in ("seen", "open", "closed", "blind"):
        kept.setdefault(name, {})
    kept.setdefault("ignored", [])
    kept.setdefault("began", time.time())
    return kept


def writing():
    return record.writing(SLUG)


def alert_id(slug):
    return alerts.name_of("result", slug)


def watched(kept):
    """{slug: its system} for every system whose result is looked at. Systemizer's own are watched by `upkeep`."""
    return {system["slug"]: system for system in load() if system["slug"] not in (*defaults(), *kept["ignored"])}


def verdict_on(kept, slug, verdict, saw, by):
    """Keeps one verdict, and opens or closes the problem it speaks of."""
    now, problem = time.time(), kept["open"].get(slug)
    seen = kept["seen"].setdefault(slug, {})
    if verdict == "right":
        # What the reader found wrong, a command that sees less does not close.
        if problem and (by == "read" or problem["by"] == "look"):
            del kept["open"][slug]
            kept["closed"][slug] = {"on": now, "why": problem["why"], "got": problem.get("got"), "tries": problem["tries"]}
            alerts.withdraw(alert_id(slug))
        return
    wrong = verdict == "wrong" or verdict == "unseen" and seen.get("blind", 0) >= BLIND
    if not wrong or problem and problem["tries"] and by == "look" and now - problem["tried"] < DAY:
        # A repair is judged on the next result, which a command cannot tell from the last.
        return
    if problem:
        problem.update(why=saw, confirmed=now, by="read" if by == "read" else problem["by"])
        return
    last = kept["closed"].get(slug)
    back = last and now - last["on"] < BACK_DAYS * DAY and last["tries"]
    kept["open"][slug] = {"since": now, "by": by, "kind": verdict, "why": saw, "confirmed": now, "tries": 0,
                          **({"back": last["why"], "got": last["got"]} if back else {})}


def look():
    """Runs the command each entry gives in `result`, once an hour: 0 says right, 1 says wrong and prints why, and anything else that it
    could not tell."""
    with writing() as kept:
        shaped(kept)
        if time.time() - kept.get("looked", 0) < HOUR:
            return
        kept["looked"] = time.time()
        commands = {slug: system["result"]["look"] for slug, system in watched(kept).items() if system.get("result", {}).get("look")}
    # Each may take a while, so nobody else waits on the record meanwhile.
    found = {slug: one_look(command) for slug, command in commands.items()}
    with writing() as kept:
        shaped(kept)
        kept["blind"] = {slug: old for slug, old in kept["blind"].items() if slug in found}
        for slug, (verdict, words) in found.items():
            seen = kept["seen"].setdefault(slug, {})
            seen["wrong"] = seen.get("wrong", 0) + 1 if verdict == "wrong" else 0
            if verdict == "unseen":
                kept["blind"][slug] = {"since": kept["blind"].get(slug, {}).get("since", time.time()), "said": words}
                continue
            kept["blind"].pop(slug, None)
            if verdict == "right" or seen["wrong"] >= LOOKS:
                verdict_on(kept, slug, verdict, words, "look")


def one_look(command):
    """(the verdict, the command's last words)."""
    try:
        done = subprocess.run(command, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=register.repo(),
                              env=agents.environment(), stdin=subprocess.DEVNULL, timeout=LOOK_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as why:
        return "unseen", str(why)[-TEXT_LIMIT:]
    words = " ".join((done.stdout.strip() or done.stderr.strip())[-TEXT_LIMIT:].split())
    # Python and most shells end with 1 on a fault of their own, so a wrong result has to be said on standard output.
    verdict = "right" if done.returncode == 0 else "wrong" if done.returncode == 1 and done.stdout.strip() else "unseen"
    return verdict, words or f"it ended with {done.returncode} and said nothing"


def hear():
    """Does what the owner answered."""
    with writing() as kept:
        shaped(kept)
        for slug, problem in list(kept["open"].items()):
            heard = alerts.heard(alert_id(slug))
            if not heard:
                continue
            answer, words = heard
            if answer == STOP:
                kept["ignored"].append(slug)
                del kept["open"][slug]
            elif answer == notices.NOTHING:
                problem["quiet"] = True
            else:
                problem.update(tries=0, owner=words)
            alerts.withdraw(alert_id(slug))
        have = {system["slug"] for system in load()}
        for slug in [slug for slug in kept["open"] if slug not in have]:
            del kept["open"][slug]
            alerts.withdraw(alert_id(slug))
        kept["seen"] = {slug: one for slug, one in kept["seen"].items() if slug in have}
        kept["closed"] = {slug: one for slug, one in kept["closed"].items() if time.time() - one["on"] < BACK_DAYS * DAY}


def failing():
    """The systems whose job itself fails now, which the failure door settles first."""
    return {problem.get("system") for problem in failures.held()["open"].values()}


def shown_wrong(problem):
    """Whether a look since the last repair still found it wrong."""
    return not problem["tries"] or problem["confirmed"] > problem["tried"]


def to_repair():
    kept, busy = held(), failing()
    found = [(slug, one) for slug, one in kept["open"].items() if slug not in busy and not one.get("quiet") and one["tries"] < TRIES
             and shown_wrong(one) and not alerts.waits(alert_id(slug))]
    return dict(sorted(found, key=lambda row: row[1]["since"])[:MOST])


def to_read():
    """The systems whose result is due to be read: the repaired ones first, then the longest unread."""
    kept, busy, now = held(), failing(), time.time()
    found = []
    for slug in watched(kept):
        seen, problem = kept["seen"].get(slug, {}), kept["open"].get(slug)
        if slug in busy or problem and problem["by"] == "look" and not problem.get("quiet"):
            continue
        waits = problem and not problem.get("quiet")
        if waits and shown_wrong(problem):
            continue
        if now - seen.get("on", 0) >= (1 if waits else VERDICTS.get(seen.get("verdict"), 0)) * DAY - HOUR:
            found.append((not waits, seen.get("on", 0), slug))
    return [slug for _, _, slug in sorted(found)[:AT_ONCE]]


def hand(slugs):
    """Writes down which results this run reads, and returns them as lines for the prompt."""
    with writing() as kept:
        shaped(kept)["handed"] = list(slugs)
    systems, out = watched(kept), []
    for slug in slugs:
        system, seen, problem = systems[slug], kept["seen"].get(slug, {}), kept["open"].get(slug)
        own = system.get("result", {})
        shows, read = own.get("shows") or seen.get("shows"), own.get("read") or seen.get("read")
        out += [f'- {slug}: {system["goal"]}', f'  Its files: {"; ".join(system["files"])}']
        out += [f"  A right result: {shows}"] if shows else ["  Nobody has written down yet what a right result is. Work it out from the files."]
        out += [f"  Where to look: {read}"] if read else []
        out += [f'  Last found {seen["verdict"]} on {day(seen["on"])}: {seen.get("saw")}'] if seen.get("verdict") else []
        out += [f'  It was repaired on {day(problem["tried"])}. Judge only a result made since. With none, the verdict is nothing-yet.'] if problem and problem["tries"] else []
    return out


def left():
    return held()["handed"]


def day(moment):
    return f"{datetime.datetime.fromtimestamp(moment):%Y-%m-%d %H:%M}"


def record_result(values):
    """What the reader found about one result."""
    if os.environ.get(RUN) == REPAIRS:
        raise Refused("The run that repairs a result never says that it is right. A later look does.")
    slug, verdict = system_of(values.get("system"))["slug"], values.get("verdict")
    if verdict not in VERDICTS:
        raise Refused(f'verdict is "{verdict}", not one of {", ".join(VERDICTS)}.')
    words = {name: said(values, name, TEXT_LIMIT) for name in ("saw", "shows", "read")}
    with writing() as kept:
        shaped(kept)
        if slug not in kept["handed"]:
            raise Refused(f"{slug} is not one of the results this run was given to read.")
        kept["handed"].remove(slug)
        blind = kept["seen"].get(slug, {}).get("blind", 0) + 1 if verdict == "unseen" else 0
        kept["seen"].setdefault(slug, {}).update(verdict=verdict, on=time.time(), blind=blind, **words)
        verdict_on(kept, slug, verdict, words["saw"], "read")
    return {"recorded": True, "system": slug, "next": "Change nothing. Another run repairs what is wrong."}


def tried(slugs, began, got, cut=False):
    """Writes down that a repair that began then was tried on these, and what the agent reported, or why it was cut short."""
    with writing() as kept:
        for slug in set(slugs) & set(shaped(kept)["open"]):
            one = kept["open"][slug]
            one.update(tries=one["tries"] + 1, tried=began, got=got[-1500:], cut=cut)


def repair_facts(problems):
    """The problems as lines for the prompt."""
    kept, changes, systems = held(), log.whole()["changes"], {system["slug"]: system for system in load()}
    out = []
    for slug, one in problems.items():
        seen, own = kept["seen"].get(slug, {}), systems[slug].get("result", {})
        out += [f'- {slug}: {one["why"]}', f'  The goal of its system: {systems[slug]["goal"]}', f'  Its files: {"; ".join(systems[slug]["files"])}',
                f'  Open since {day(one["since"])}. Repairs tried: {one["tries"]}. Alert id: {alert_id(slug)}.']
        for name, words in (("shows", "A right result"), ("read", "Where it was read"), ("look", "The command that judges it, which you leave as it is")):
            out += [f"  {words}: {own.get(name) or seen[name]}"] if own.get(name) or seen.get(name) else []
        if one["kind"] == "unseen":
            out.append("  Nobody can tell whether its result is right. Make the system leave something that shows it.")
        out += [f'  It was put right within the last {BACK_DAYS} days and is wrong again, so change the design and not only this case. Then it was: {one["back"]}'] if one.get("back") else []
        out += [f'  The owner said: {one["owner"]}'] if one.get("owner") else []
        out += ["  What the last repair reported: " + " ".join(one["got"].split())] if one.get("got") else []
        out += [f'  Being proved on it now: the change {name}. When that change caused this, put it back with undo_change.'
                for name, change in changes.items() if change.get("state") == "proving" and slug in change["systems"]]
    return out


def tell(stuck=None):
    """Puts the results no repair has put right in front of the owner. `stuck` says why no agent can start at all."""
    now, kept, systems = time.time(), held(), {system["slug"]: system for system in load()}
    for slug, one in kept["open"].items():
        spent = one["tries"] >= TRIES and shown_wrong(one) or not one["tries"] and (stuck or now - one["since"] > 2 * DAY)
        if one.get("quiet") or alerts.waits(alert_id(slug)) or not spent:
            continue
        name, since = systems[slug]["name"], datetime.date.fromtimestamp(one["since"])
        name = name if len(name) <= 40 and not unplain(name) else "One of Your Systems"
        saw = f'The last look found: {one["why"]} ' if len(one["why"]) <= 120 and not unplain(one["why"]) else ""
        notices.raise_alert({
            "system": slug, "by": SLUG, "id": alert_id(slug), "problem": f"{name} Gives Wrong Results",
            "harm": f"It runs, and what it leaves behind has not been right since {since:%B} {since.day}.",
            "needs": saw + (stuck or "Say whether to try again or to stop checking it. If you know the cause, write it in your own words."),
            "tried": [{"route": f'{one["tries"]} Repairs', "tried": "An agent looked for the cause and tried to fix it.",
                       "got": "The last one was cut short." if one.get("cut") else "The next result was still wrong."}] if one["tries"] else [],
            "choices": [{"label": AGAIN, "does": "An agent looks for the cause again and tries another way."},
                        {"label": STOP, "does": "Nobody looks at what it leaves behind any more. It goes on running."}]})


def stuck():
    """What is wrong with the result check itself, one line each."""
    kept, now = held(), time.time()
    out = [f'the command that judges the result of {slug} has not worked for a day: {one["said"]}' for slug, one in kept["blind"].items() if now - one["since"] > DAY]
    out += [f'the result of {slug} has been wrong since {day(one["since"])} and nothing has settled it' for slug, one in kept["open"].items()
            if now - one["since"] > WAIT_DAYS * DAY and not one.get("quiet") and not alerts.waits(alert_id(slug))]
    late = [slug for slug in watched(kept) if now - kept["seen"].get(slug, {}).get("on", kept["began"]) > WAIT_DAYS * DAY and slug not in failing()]
    return out + ([f"nobody has read the result of {', '.join(sorted(late))} for {WAIT_DAYS} days"] if late else [])


LINES = {"system": notices.SYSTEM, "verdict": {"type": "string", "enum": list(VERDICTS)},
         "saw": notices.limited(TEXT_LIMIT, "What you saw, with the time or the number that shows it, in plain words."),
         "shows": notices.limited(TEXT_LIMIT, "What a person sees when the result is right."),
         "read": notices.limited(TEXT_LIMIT, "Where you looked, so the next reader looks there first.")}
TOOLS = {"record_result": (record_result, "Record whether the result of a system you were given to read is right. Only the reader `systemizer upkeep result-check` starts calls it.",
                           notices.shape(LINES, **LINES), False)}
