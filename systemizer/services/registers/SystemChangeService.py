"""What a change does to the register: the charts it both edits and dates, and the systems it alters with no record of why."""
import json
import os

import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import mark, newest_prior
from systemizer.services.registers.SystemExtensionService import added
from systemizer.services.registers.SystemShapeService import malformed

# What a chart says. A change to any of these needs a second reader before its `checked` date moves.
CHART_FIELDS = ("now", "goal", "stock", "keep")
# What a review of the charts may change in the systems folder, and where the rest of what judges it is kept.
REVIEWED, WORKFLOWS = (register.NAME, "proof.json", "streamline.json", "lessons.txt", "drawings/"), ".github/workflows"
# Where a branch is taken to have started, when SYSTEMIZER_BASE names no commit.
TRUNKS = ("origin/HEAD", "origin/main", "origin/master")


def charts_and_dates(data):
    """Each chart's fields and its `checked` date, by slug, the overview included."""
    found = {s["slug"]: ({k: s.get(k) for k in CHART_FIELDS}, s.get("checked")) for s in data["systems"]}
    overview = data.get("overview") or {}
    found["overview"] = ({k: v for k, v in overview.items() if k != "checked"}, overview.get("checked"))
    return found


def base_commit():
    """The commit this change starts from, or None."""
    return os.environ.get("SYSTEMIZER_BASE") or next(
        (found.strip() for found in (register.git_out("merge-base", "HEAD", trunk) for trunk in TRUNKS) if found), None)


def base_register():
    """(the register this change starts from, None), or (None, why it could not be read). A base that holds no register
    yet, or one no chart can be drawn from, gives an empty one, so a first register and a repair both pass."""
    base = base_commit()
    if not base or register.git_out("rev-parse", "--verify", f"{base}^{{commit}}") is None:
        return None, "no base to compare with was found; fetch the main branch, or name a commit in SYSTEMIZER_BASE"
    path = (register.home() / register.NAME).relative_to(register.repo()).as_posix()
    shown = register.git_out("show", f"{base}:{path}")
    try:
        data = json.loads(shown or "")
    except json.JSONDecodeError:
        data = None
    return ({"systems": []} if malformed(data) else data), None


def self_checked(base):
    """Charts this change both edits and dates as checked. The one who edits a chart never dates it."""
    before, after = charts_and_dates(base), charts_and_dates(register.registry())
    return [f"{slug} is edited and dated {date} in one change; leave the date for a reader that did not make the edit"
            for slug, (chart, date) in after.items()
            if chart and before.get(slug, ({}, None))[0] and chart != before[slug][0] and date != before[slug][1]]


def overreach(base):
    """What a review changed of what it is judged by. A change that dates a chart that was there before is a review, and whoever
    reads the charts for faults must not also loosen what counts as one."""
    before, after = charts_and_dates(base), charts_and_dates(register.registry())
    read = [slug for slug, (chart, date) in after.items() if before.get(slug, ({}, None))[0] and chart and date != before[slug][1]]
    if not read:
        return []
    folder = register.home().relative_to(register.repo()).as_posix()
    # A systems folder that is the whole repository holds the owner's own work too, which judges nothing.
    judges = [*([folder] if folder != "." else []), WORKFLOWS, *(added("judged_by") or list)()]
    touched = register.git_out("diff", "--name-only", "--no-renames", base_commit(), "--", *judges, at=register.repo()) or ""
    own = tuple(f"{folder}/{name}" for name in REVIEWED)
    pairs = lambda data: {(system["slug"], other) for system in data["systems"] for other, _ in system.get("apart", [])}
    why = f"and this change dates {read[0]} as read"
    return [f"{path} is part of what charts are judged by, {why}; change it in a pull request of its own" for path in touched.splitlines() if not path.startswith(own)] + [
        f"{one} and {other} are newly set apart, {why}; set them apart in a pull request of its own" for one, other in sorted(pairs(register.registry()) - pairs(base))]


def workings(system):
    """What a chart says the system does, apart from its words: its boxes, which loops are missing, its flows and its aim."""
    now = system["now"]
    return ({(n[0], len(n) > 4 and n[4] == "miss") for n in now["nodes"]},
            {tuple(e[:2]) for e in now["edges"] if len(e) < 4 or e[3] == "flow"}, system.get("keep"))


def works_differently(old, system):
    """Whether two charts say a system does different things. Feedback redrawn as a flow between the same two boxes, either
    way round, corrects how the chart says it and leaves what the system does as it was."""
    boxes, flows, keep = workings(old)
    new_boxes, new_flows, new_keep = workings(system)
    said = {frozenset(e[:2]) for e in old["now"]["edges"] if len(e) > 3 and e[3] == "info"}
    return (boxes, keep) != (new_boxes, new_keep) or bool(flows - new_flows) or any(frozenset(f) not in said for f in new_flows - flows)


def unrecorded(base):
    """Systems that work differently with no new prior saying why, and boxes reworded in `now` whose twin in the newest
    prior keeps the old words, which reads as a change in what the box does."""
    was, found = {s["slug"]: s for s in base["systems"]}, []
    for system in register.registry()["systems"]:
        old = was.get(system["slug"])
        if not old or mark(old) != mark(system):
            continue
        if works_differently(old, system):
            found.append(f'{system["slug"]} works differently and has no new prior that says why')
        labels = lambda drawing: {n[0]: n[1] for n in (drawing or {}).get("nodes", [])}
        before, now = labels(old["now"]), labels(system["now"])
        twin, kept = labels(newest_prior(old)), labels(newest_prior(system))
        found += [f'{system["slug"]} box {name} is reworded in now and not in the newest prior, which had the same words'
                  for name in now if name in before and now[name] != before[name] and twin.get(name) == before[name] != now[name]
                  and kept.get(name) != now[name]]
    return found
