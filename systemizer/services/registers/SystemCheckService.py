"""Counts what is out of date or against the rules in the register and its charts."""
import datetime
import itertools

import systemizer.services.registers.SystemRegistryService as register
import systemizer.services.registers.SystemLinkService as link_rules
from systemizer.services.charts.SystemLayoutService import crossings, views
from systemizer.services.charts.SystemOverlapService import pieces
from systemizer.services.charts.SystemStoredChartService import out_of_date, place
from systemizer.services.hints import ChangeService as changes
from systemizer.services.hints import DoorService as door
from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.loops import LoopService as loops
from systemizer.services.pages.SystemPageService import page_hash, page_html, page_template, published
from systemizer.services.proofs.ProofService import unsourced
from systemizer.services.registers.SystemChangeService import base_register, overreach, self_checked, unrecorded
from systemizer.services.registers.SystemEntryService import drawings_of, load, misordered, overview_drawing, projects, public_charts, stored
from systemizer.services.registers.SystemExtensionService import added
from systemizer.services.registers.SystemPlaceService import stale_paths
from systemizer.services.registers.SystemWordingService import undefined, wording_faults
from systemizer.services.upkeep import ReleaseService as release
from systemizer.services.upkeep import UpkeepService as upkeep

# Days a chart may go without a second reader comparing it with its files.
CHECK_DAYS = 15
MAX_PRIOR, MAX_APART = 3, 2
# The most of each kind one chart may hold, so a new one replaces the weakest rather than piling up beside it.
MOST = {"check": 8, "gate": 4}


def read_date(system):
    """The day a reader last compared the entry with its files, or None when it carries no date at all."""
    try:
        return datetime.date.fromisoformat(system.get("checked") or "")
    except (TypeError, ValueError):
        return None


def overcap(system):
    kinds = [node[4] for node in system["now"]["nodes"] if len(node) > 4]
    return (len(system.get("prior", [])) > MAX_PRIOR or len(system.get("apart", [])) > MAX_APART
            or any(kinds.count(kind) > most for kind, most in MOST.items()))


def crossed(system):
    """What crosses on a chart, whole and under every mix of kinds the page's switches can hide, since each mix is a chart it shows."""
    now = next(itertools.islice(drawings_of(system), 1))[1]
    return [f'{system["slug"]}{f" without {mix}" if mix else ""} {line}'
            for mix in views(now) for line in crossings(now, frozenset(filter(None, mix.split(","))))]


def told(hint):
    return f'{hint["id"]}: {hint["says"]}; read the files and answer it'


def with_added(found, systems, at_door):
    """The counts with the ones the systems folder's own ExtensionService.py makes."""
    count = added("counts")
    for name, lines in (count(systems, at_door) if count else {}).items():
        found[name] = found.get(name, []) + lines
    return found


def counts(at_door=False):
    """Every count as name -> its lines. At the door (a pull request) only the ones a change itself can break."""
    systems, overview, public = load(), overview_drawing(), public_charts()
    charts = systems + ([dict(overview, goal=".", now=overview)] if overview else [])
    found = {"undrawn": [f"drawings/{name} is missing or is not the chart {register.NAME} gives; run build"
                         for name, drawing in stored() if out_of_date(place(name, drawing, public), drawing)],
             "undated": [f'{s["slug"]} has no `checked` date; an entry is dated the day its chart is drawn' for s in charts if not read_date(s)],
             "overcap": [s["slug"] for s in systems if overcap(s)],
             "unordered": [line for s in systems for line in misordered(s)],
             "unworded": [line for s in charts for line in wording_faults(s)],
             "undefined": [line for s in charts for line in undefined(s)],
             "crossed": [line for s in charts for line in crossed(s)],
             "split": [f'{s["slug"]} {" / ".join(", ".join(group) for group in groups)}' for s in charts
                       for groups in [pieces(s["now"])] if len(groups) > 1],
             "unlinked": link_rules.unlinked(systems, projects(), overview)}
    if at_door:
        page_template()
        base, fault = base_register()
        found["selfchecked"] = [fault] if fault else self_checked(base)
        found["overreach"] = [] if fault else overreach(base)
        found["unrecorded"] = [] if fault else unrecorded(base)
        unanswered, found["ungated"] = ([], []) if fault else door.judged(base)
        found["unruled"] = [] if fault else door.unruled(base)
        found["unsourced"] = [] if fault else unsourced(base)
        found["unanswered"] = [told(hint) for hint in unanswered]
        return with_added(found, systems, at_door)
    today = datetime.date.today()
    found["unchecked"] = [s["slug"] for s in charts if read_date(s) and (today - read_date(s)).days > CHECK_DAYS]
    failing = upkeep.faults()
    if failing is not None:
        found["upkeep"] = failing
    found["behind"] = release.behind()
    # A computer that publishes the page itself knows when that fails, which `upkeep` counts.
    if published().exists() and not upkeep.syncs_here():
        same = published().read_text(encoding="utf-8").strip() == page_hash(page_html())
        found["unpublished"] = [] if same else ["the page as it builds now is not the one last published"]
    found["unanswered"] = [told(hint) for hint in answers.waiting()]
    found["unproven"] = changes.overdue()
    found["unruled"] = loops.unruled()
    base, fault = base_register()
    found["unsourced"] = [] if fault else unsourced(base)
    found["stale"], found["untested"] = (added("stale") or stale_paths)(systems)
    return with_added(found, systems, at_door)


def check(at_door=False):
    """Prints every count on one line, then each fault on its own. 1 when any count but `untested` is above 0."""
    found = counts(at_door)
    print(" ".join([f"systems: {len(load())}"] + [f"{name}: {len(lines)}" for name, lines in found.items()]))
    bad = [(name, line) for name, lines in found.items() if name != "untested" for line in lines]
    for name, line in bad:
        print(f"{name} {line}")
    return 1 if bad else 0
