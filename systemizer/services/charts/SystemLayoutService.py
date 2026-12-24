"""Lays a chart out and keeps each layout, so it is made once."""
import itertools
import json

from systemizer.services.charts import SystemArrowService as arrow_layout
from systemizer.services.charts import SystemColorService as colors
from systemizer.services.charts import SystemLineService as line_layout
from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.charts import SystemRingService as rings
from systemizer.services.charts.SystemBoxService import PAD, TITLE_H, box_size, center, fold, head_size, ring_boxes
from systemizer.services.charts.SystemGridService import grid
from systemizer.services.charts.SystemOverlapService import overlaps


class Groups:
    """What stands beside the boxes of one chart, for the layouts to measure and place with them (SystemRingService.py)."""
    def __init__(self, nodes, edges):
        self.nodes, self.edges = nodes, [e for e in edges if e.get("ring")]

    def measure(self, name, sides=None):
        return rings.measure(self.nodes, self.edges, name, box_size, sides)

    def stand(self, name, x, y):
        rings.stand(self.nodes, name, x, y, box_size)

    def fixed(self):
        """(place and size of each box in a group, their arrows, the arrows' paths)."""
        paths = []
        for edge in self.edges:
            ends = rings.ring_path(self.nodes, edge, box_size, head_size)
            paths.append({"d": arrow_layout.polyline(ends), "points": arrow_layout.sampled(ends), "segments": [tuple(ends)], "ends": ends})
        held = {name: (center(node), box_size(node)) for name, node in self.nodes.items() if node.get("host")}
        return {**held, **ring_boxes(self.nodes)}, self.edges, paths


def apart_from_groups(nodes, edges):
    """The boxes the layout places itself, and the arrows it draws between them."""
    return {name: node for name, node in nodes.items() if not node.get("host")}, [e for e in edges if not e.get("ring")]


LAID = {}


def geometry(drawing):
    """The chart laid out (`laid_out`), once however often it is asked for."""
    key = json.dumps([drawing["nodes"], drawing["edges"], drawing.get("keep", "low")])
    if key not in LAID:
        LAID[key] = laid_out(drawing)
    return LAID[key]


def lay_out(drawing):
    """One chart laid out, as what LAID then holds, for a worker process to hand back."""
    LAID.clear()
    geometry(drawing)
    return LAID


def laid_out(drawing):
    """(boxes, arrows, width, floor, paths, steps): the chart laid out as a line when its flows make one (SystemLineService.py),
    otherwise on the grid its entry gives. Each path is its SVG `d`, its label point and points along it."""
    nodes, edges = network.parts(drawing)
    for node in nodes.values():
        node["label"] = rings.folded(node["label"])
    nodes, edges = fold(nodes, rings.close(nodes, edges), colors.roles(nodes, edges)[0])
    edges = rings.attach(nodes, edges, colors.roles(nodes, edges)[0])
    boxes, _ = colors.roles(nodes, edges)
    kept = colors.KEPT[drawing.get("keep", "low")]
    free, main = apart_from_groups(nodes, edges)
    steps = line_layout.numbered(nodes, line_layout.steps_of(free, main) or [])
    turn = itertools.count(1)
    for name, node in nodes.items():
        if node["kind"] == "valve":
            continue
        if node["kind"] in colors.GATE:
            node["tag"] = "A Gate" if node["kind"] == "gate" else "A Missing Gate"
            continue
        node["tag"] = ((f"Step {steps[name]} · " if name in steps else "") + colors.BOX[boxes[name]]
                       + (f": {kept}" if boxes[name] == "stock" else "") + (f' · {node["says"]}' if node.get("docked") else ""))
        if boxes[name] == "loop":
            # A loop beside its box wears its number inside the ring its arrows make; any other says it in its heading.
            node["turn"] = f"Loop {next(turn)}"
            if not node.get("host"):
                node["tag"] = node["tag"].replace(colors.BOX["loop"], f'{node["turn"]} · {colors.BOX["loop"]}')
    free, main = apart_from_groups(nodes, edges)
    held = Groups(nodes, edges)
    # The arrows of the groups come last, in the order their paths do.
    edges = main + held.edges
    laid = line_layout.lay(free, main, box_size, TITLE_H, PAD, lambda paths: overlaps(nodes, edges, paths), held)
    if laid:
        return nodes, edges, laid["width"], laid["floor"], laid["paths"], laid["steps"]
    return (nodes, edges, *grid(free, main, held), {})


def crossings(drawing):
    """Every arrow that runs through a box it does not join or along another arrow, every arrow label that sits on a box, and
    every label that covers another."""
    nodes, edges, _, _, paths, _ = geometry(drawing)
    return overlaps(nodes, edges, paths)


