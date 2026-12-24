"""Lays a chart out, whole or with some kinds of box switched off, and keeps each layout so it is made once."""
import itertools
import json

from systemizer.services.charts import SystemArrowService as arrow_layout
from systemizer.services.charts import SystemColorService as colors
from systemizer.services.charts import SystemLineService as line_layout
from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.charts import SystemPlaceService as place_layout
from systemizer.services.charts import SystemRingService as rings
from systemizer.services.charts.SystemBoxService import KINDS, PAD, TITLE_H, box_kinds, box_size, center, fold, head_size, prune, ring_boxes, rows_of
from systemizer.services.charts.SystemGridService import grid
from systemizer.services.charts.SystemOverlapService import overlaps
from systemizer.services.registers.SystemShapeService import WHOLE

# What the row of an approval gate says: on one box, and on the whole system.
ASKS = ("Ask Before Changing", "Ask Before Any Change")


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
# How each whole chart came to be laid out, so a mix of switches keeps that way and its boxes move least.
WAYS = {}
# The column and row of each box, for a chart that is not one line (SystemPlaceService.py).
PLACED = {}


def geometry(drawing, hide=frozenset()):
    """The chart laid out (`laid_out`), once for each chart and mix of hidden kinds however often it is asked for."""
    chart = chart_key(drawing)
    key = chart, frozenset(hide)
    if hide and chart not in WAYS:
        geometry(drawing)
    if key not in LAID:
        *LAID[key], way = laid_out(drawing, hide, WAYS.get(chart))
        _, edges, _, _, paths, _ = LAID[key]
        for edge, path in zip(edges, paths):
            path["d"] = arrow_layout.headed(edge, path)
        WAYS.setdefault(chart, way)
    return LAID[key]


def lay_out(work):
    """One chart laid out, with every mix of its switches when asked, as what LAID and WAYS then hold."""
    drawing, mixes = work
    LAID.clear()
    WAYS.clear()
    if mixes:
        views(drawing)
    else:
        geometry(drawing)
    return LAID, WAYS


def chart_key(drawing):
    return json.dumps([drawing["nodes"], drawing["edges"], drawing.get("keep", "low"), drawing.get("cards", []), *drawing.get("ask_first", [])])


def placed(drawing, free, main, nodes):
    """The column and row of each box of a chart that is no single line, found once for the whole chart, so its boxes keep
    their places as the reader's switches hide some."""
    key = chart_key(drawing)
    if key not in PLACED:
        docked = {node["host"] for node in nodes.values() if node.get("docked")}
        beside = {name: [node for node in nodes.values() if node.get("host") == name and not node.get("docked")] for name in free}
        wide = {name: tuple(int(bool(side)) for side in reversed(rings.parted(free[name], beside[name], name in docked))) for name in free}
        PLACED[key] = place_layout.spots(free, main, wide)
    return PLACED[key]


def laid_out(drawing, hide, first=None):
    """(boxes, arrows, width, floor, paths, steps, way): the chart laid out as a line when its flows make one (SystemLineService.py),
    otherwise on a grid (SystemPlaceService.py). Each path is its SVG `d`, its label point and points along it.
    `first` is the way to try before the others, and `way` the one taken."""
    nodes, edges = network.parts(drawing)
    nodes, edges = fold(nodes, rings.close(nodes, edges), colors.roles(nodes, edges)[0])
    # A notification card is a row at the foot of its box, under any missing loops there.
    for page, box in drawing.get("cards", []):
        nodes[box].setdefault("loops", []).append({"id": f"card:{page}", "label": page.capitalize(), "kind": "card", "page": page, "links": [], "loops": []})
    # An approval gate is a row too: on its box, or on the stock when it covers the whole system.
    for box, _ in drawing.get("ask_first", []):
        whole = box == WHOLE
        held = next((node for node in nodes.values() if node["kind"] == "stock"), None) if whole else nodes.get(box)
        if held:
            held.setdefault("loops", []).append({"id": f"ask:{box}", "label": ASKS[whole], "kind": "card", "page": "ask", "links": [], "loops": []})
    edges = rings.attach(nodes, edges, colors.roles(nodes, edges)[0])
    # `hide` names kinds of box the page has switched off (KINDS): those boxes and their arrows are left out, with any
    # box they leave cut off from the stock, and the rest close up.
    if hide:
        for node in nodes.values():
            if node.get("loops"):
                if node["kind"] in colors.GATE:
                    node["tall"] = box_size(node)[1]
                node["loops"] = prune(node["loops"], hide)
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
        if boxes[name] == "stock":
            node["keep"] = kept
        node["tag"] = ((f"Step {steps[name]} · " if name in steps else "") + colors.BOX[boxes[name]]
                       + (f' · {node["says"]}' if node.get("docked") else ""))
        if boxes[name] == "loop":
            node["tag"] = node["tag"].replace(colors.BOX["loop"], f'Loop {next(turn)} · {colors.BOX["loop"]}')
    if not steps:
        # A chart with a valve keeps the grid its entry gives, since a valve stands between two places on it.
        valves = any(node["kind"] == "valve" for node in nodes.values())
        tries = [{name: (node["c"], node["r"]) for name, node in free.items()}] if valves else placed(drawing, free, main, nodes)
        for name, node in free.items():
            node["spots"] = [found[name] for found in tries]
    # Every box keeps its words; the page slides a box whose rows a switch hides, and its rows, to their new places.
    if hide:
        gone = {name for name, held in box_kinds(nodes, boxes).items() if hide & set(held)}
        nodes = {name: node for name, node in nodes.items() if name not in gone}
        edges = [e for e in edges if e["from"] not in gone and e["to"] not in gone]
        # A box the hidden ones leave with no way along the arrows to the stock is hidden too, so nothing stands alone.
        kept, todo = set(), [name for name, node in nodes.items() if node["kind"] == "stock"]
        while todo:
            name = todo.pop()
            if name not in kept:
                kept.add(name)
                todo += [e["to"] if e["from"] == name else e["from"] for e in edges if name in (e["from"], e["to"])]
                todo += [n for n, node in nodes.items() if node.get("docked") and node["host"] == name]
        nodes = {name: node for name, node in nodes.items() if name in kept}
        edges = [e for e in edges if e["from"] in kept and e["to"] in kept]
    free, main = apart_from_groups(nodes, edges)
    held = Groups(nodes, edges)
    # The arrows of the groups come last, in the order their paths do.
    edges = main + held.edges
    laid = line_layout.lay(free, main, box_size, TITLE_H, PAD, lambda paths: overlaps(nodes, edges, paths), held, first)
    if laid:
        return nodes, edges, laid["width"], laid["floor"], laid["paths"], laid["steps"], laid["way"]
    if not hide:
        *laid, way = grid(free, main, held)
        return (nodes, edges, *laid, {}, way)
    # On the grid, the columns and rows left with no box close up, unless that sends an arrow through a box or a label
    # onto one: then only the rows close, or only the columns, or neither.
    for close in ("cr", "r", "c", ""):
        width, floor, paths, way = grid(free, main, held, first, close)
        if not overlaps(nodes, edges, paths):
            break
    return nodes, edges, width, floor, paths, {}, way


def crossings(drawing, hide=frozenset()):
    """Every arrow that runs through a box it does not join or along another arrow, every arrow label that sits on a box, and
    every label that covers another, on the whole chart or with the kinds in `hide` switched off."""
    nodes, edges, _, _, paths, _ = geometry(drawing, hide)
    return overlaps(nodes, edges, paths)


def edge_key(edge):
    return edge["from"], edge["to"], edge["label"], edge["kind"]


def views(drawing):
    """How the chart lays out under every mix of switched-off kinds it has, for the page to move to as the reader switches.
    Per mix: width, floor, kept boxes' places, kept arrows' paths and label points by place on the whole chart, step numbers."""
    nodes, edges = network.parts(drawing)
    held = box_kinds(nodes, colors.roles(nodes, edges)[0])
    # A kind this chart has no box of makes no mix of its own.
    have = [key for key, _, _ in KINDS if any(key in kinds for kinds in held.values())]
    # An arrow's number is the one draw() gives it: its place once the loops are folded into their boxes, not before.
    place = {edge_key(e): i for i, e in enumerate(geometry(drawing)[1])}
    whole = {name: box_size(node)[1] for name, node in geometry(drawing)[0].items()}
    whole.update({loop["id"]: height for node in geometry(drawing)[0].values() for loop, _, _, _, height in rows_of(node)})
    found = {}
    for size in range(len(have) + 1):
        for hide in itertools.combinations(have, size):
            laid, ways, width, floor, paths, steps = geometry(drawing, frozenset(hide))
            # A box is placed by its top, so its heading and rows keep their place in it when it shrinks; a row by its corner.
            rows = [row for node in laid.values() for row in rows_of(node)]
            tall = {name: box_size(node)[1] for name, node in laid.items()}
            tall.update({loop["id"]: height for loop, _, _, _, height in rows})
            found[",".join(hide)] = {
                "w": width, "f": floor,
                "n": {**{name: [round(center(node)[0], 1), round(center(node)[1] - tall[name] / 2 + whole[name] / 2, 1)]
                         for name, node in laid.items()},
                      **{loop["id"]: [round(x, 1), round(y, 1)] for loop, x, y, _, _ in rows}},
                "h": {name: round(h, 1) for name, h in tall.items() if abs(h - whole[name]) > 0.5},
                "e": {place[edge_key(e)]: [path["d"], round(path["label"][0], 1), round(path["label"][1], 1)]
                      for e, path in zip(ways, paths)},
                "s": steps}
    return found
