"""Keeps what was found about each system's use: whether it runs when it should, work goes around it, or nothing needs it.

A script cannot tell a system that is rarely needed from one that is broken, so it only says which are due for a look. An agent
compares when each should have run with what it left behind, and records what it found."""
import datetime

from systemizer.services.hints import HintLogService as log
from systemizer.services.hints.GateService import alone
from systemizer.services.notices.NoticeService import said, system_of
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import switched_on as defaults
from systemizer.services.registers.SystemEntryService import load

# Each finding, and the days it stands before the system is looked into again. The owner's own word stands for good.
FINDINGS = {"used": 60, "bypassed": 7, "unused": 60, "unknown": 30, "kept": None}
# The most systems one run looks into, so each one gets a real look.
AT_ONCE = 10
TEXT_LIMIT = 300


def stands(record):
    """Whether a finding still holds today."""
    days = FINDINGS.get(record.get("finding"), 0)
    try:
        return days is None or (datetime.date.today() - datetime.date.fromisoformat(record["on"])).days < days
    except (KeyError, TypeError, ValueError):
        return False


def due():
    """The systems to look into, the longest unseen first. Systemizer's own are watched by `upkeep`."""
    found = log.whole()["use"]
    late = [system["slug"] for system in load() if system["slug"] not in defaults() and not stands(found.get(system["slug"], {}))]
    return sorted(late, key=lambda slug: found.get(slug, {}).get("on", ""))


def unused():
    """{slug: its record} for every system found to be needed by nothing."""
    return {slug: record for slug, record in log.whole()["use"].items() if record.get("finding") == "unused"}


def facts():
    """The systems to look into in one run, as lines for the prompt, or none."""
    found, systems = log.whole(), {system["slug"]: system for system in load()}
    out = []
    for slug in due()[:AT_ONCE]:
        out.append(f'- {slug}: {systems[slug]["goal"]}')
        before = found["use"].get(slug)
        if before:
            out.append(f'  Found {before.get("finding")} on {before.get("on")}: {before.get("why")}')
    busy = sorted({slug for change in found["changes"].values() if change.get("state") == "proving" for slug in change["systems"]})
    return out + ([f"Proving a change now, so change nothing on them: {', '.join(busy)}"] if out and busy else [])


def record_use(values):
    slug, finding = system_of(values.get("system"))["slug"], values.get("finding")
    if finding not in FINDINGS:
        raise Refused(f'finding is "{finding}", not one of {", ".join(FINDINGS)}.')
    if finding == "kept" and alone():
        raise Refused("Only the owner can say that an unused system stays, and this run has no owner in it.")
    record = {"finding": finding, "why": said(values, "why", TEXT_LIMIT), "starts": said(values, "starts", TEXT_LIMIT),
              "saw": said(values, "saw", TEXT_LIMIT), "on": datetime.date.today().isoformat()}
    change = values.get("change")
    if change is not None:
        if finding != "bypassed" or slug not in log.whole()["changes"].get(change, {}).get("systems", []):
            raise Refused("change goes with `bypassed`, and names one that start_change began on this system.")
        record["change"] = change
    private = log.is_private([slug])
    with log.writing(private) as data:
        have = {system["slug"] for system in register.registry()["systems"]}
        data["use"] = {name: old for name, old in data["use"].items() if name in have} | {slug: record}
    return {"recorded": True, "system": slug, "next": "The index shows the owner that it is not in use. Leave it as it is." if finding == "unused" else "Commit streamline.json."}
