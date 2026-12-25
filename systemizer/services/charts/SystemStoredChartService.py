"""Keeps the stored charts in drawings/, there and in the private folder: writes them, reads one back, and tells when one is out of date."""
import concurrent.futures
import sys

import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.charts.SystemChartService import draw
from systemizer.services.charts.SystemLayoutService import LAID, WAYS, lay_out
from systemizer.services.registers.SystemEntryService import drawings_of, load, overview_drawing, public_charts, stored

# The main branch, where a checkout that has fallen behind reads a chart from.
TRUNKS = ("origin/HEAD", "origin/main", "origin/master")


def drawings():
    return register.home() / "drawings"


def private_drawings():
    """Where the charts that name a private system are kept, out of the repository, or None."""
    folder = register.private_home()
    return folder / "drawings" if folder else None


def lay_out_all():
    """Lays out every stored chart on all the machine's cores before they are asked for one at a time."""
    # The page has the switches of each system's chart and of the one before it, so those two need every mix.
    work = [(drawing, age < 2) for system in load() for age, (_, drawing) in enumerate(drawings_of(system))]
    work += [(drawing, True) for drawing in [overview_drawing()] if drawing]
    # Without the private systems a chart loses its links to them, which can change its layout.
    work += [(drawing, False) for drawing in public_charts().values() if (drawing, True) not in work and (drawing, False) not in work]
    with concurrent.futures.ProcessPoolExecutor(initializer=register.use, initargs=(register.home(), register.AT["private"])) as pool:
        for laid, ways in pool.map(lay_out, work):
            LAID.update(laid)
            WAYS.update(ways)


def place(name, drawing, public):
    """Where a chart is kept: in the repository when its own register gives exactly this chart, else in the private folder."""
    return (drawings() if public.get(name) == drawing else private_drawings() or drawings()) / name


def out_of_date(target, drawing):
    return not target.exists() or target.read_text(encoding="utf-8") != draw(drawing) + "\n"


def from_main(path):
    """The chart the main branch holds at drawings/<path>, when this checkout is behind it and its own file differs. A checkout
    behind main passes every local check while printing an old chart. Any failure, such as no remote, returns None."""
    folder = drawings().relative_to(register.repo()).as_posix()
    mine = (drawings() / path).read_text(encoding="utf-8").strip() if (drawings() / path).exists() else None
    head = (register.git_out("rev-parse", "HEAD") or "").strip()
    register.git_out("fetch", "--quiet", "origin", timeout=register.FETCH_SECONDS)
    trunk = next((found.strip() for found in (register.git_out("rev-parse", "--verify", f"{ref}^{{commit}}") for ref in TRUNKS) if found), None)
    # An ancestor of main is behind it; anything else is a branch of its own and keeps its own files.
    if not head or not trunk or head == trunk or register.git_out("merge-base", "--is-ancestor", head, trunk) is None:
        return None
    drawn = (register.git_out("show", f"{trunk}:{folder}/{path}") or "").strip()
    return drawn if drawn and drawn != mine else None


def chart(name):
    """One stored chart exactly as its file holds it, once the file is what the register gives."""
    found = dict(stored())
    path = next((p for p in (f"{name}.svg", f"prior/{name}.svg") if p in found), None)
    if path is None:
        sys.exit(f"No stored chart is named {name}. A name is a slug in {register.NAME}, overview, or a file name in drawings/prior.")
    target = place(path, found[path], public_charts())
    current = from_main(path) if target.is_relative_to(drawings()) and target.is_relative_to(register.repo()) else None
    if current is not None:
        return current
    if out_of_date(target, found[path]):
        sys.exit(f"drawings/{path} is not the chart {register.NAME} gives. Run build first.")
    return target.read_text(encoding="utf-8").strip()


def draw_new(slugs):
    """Writes the charts of systems just added and leaves every other chart as it is."""
    public = public_charts()
    for name in (f"{slug}.svg" for slug in slugs):
        drawings().mkdir(parents=True, exist_ok=True)
        (drawings() / name).write_text(draw(public[name]) + "\n", encoding="utf-8")


def build():
    """Writes every chart and removes the ones the register no longer gives."""
    public = public_charts()
    wanted = {drawings() / name: drawing for name, drawing in public.items()}
    wanted.update((place(name, drawing, public), drawing) for name, drawing in stored())
    for target, drawing in wanted.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(draw(drawing) + "\n", encoding="utf-8")
    for folder in filter(None, (drawings(), private_drawings())):
        for left in set(folder.rglob("*.svg")) - set(wanted):
            left.unlink()
    print(f"drawings: {len(wanted)}")
