"""Keeps the stored charts in drawings/: writes them, reads one back, and tells when one is out of date."""
import concurrent.futures
import sys

import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.charts.SystemChartService import draw
from systemizer.services.charts.SystemLayoutService import LAID, lay_out
from systemizer.services.registers.SystemEntryService import stored


def drawings():
    return register.home() / "drawings"


def lay_out_all():
    """Lays out every stored chart on all the machine's cores before they are asked for one at a time."""
    with concurrent.futures.ProcessPoolExecutor() as pool:
        for laid in pool.map(lay_out, [drawing for _, drawing in stored()], chunksize=2):
            LAID.update(laid)


def out_of_date(name, drawing):
    target = drawings() / name
    return not target.exists() or target.read_text(encoding="utf-8") != draw(drawing) + "\n"


def chart(name):
    """One stored chart exactly as its file holds it, once the file is what the register gives."""
    found = dict(stored())
    path = next((p for p in (f"{name}.svg", f"prior/{name}.svg") if p in found), None)
    if path is None:
        sys.exit(f"No stored chart is named {name}. A name is a slug in {register.NAME}, overview, or a file name in drawings/prior.")
    if out_of_date(path, found[path]):
        sys.exit(f"drawings/{path} is not the chart {register.NAME} gives. Run build first.")
    return (drawings() / path).read_text(encoding="utf-8").strip()


def build():
    """Writes every chart and removes the ones the register no longer gives."""
    wanted = {drawings() / name: drawing for name, drawing in stored()}
    for target, drawing in wanted.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(draw(drawing) + "\n", encoding="utf-8")
    for left in set(drawings().rglob("*.svg")) - set(wanted):
        left.unlink()
    print(f"drawings: {len(wanted)}")
