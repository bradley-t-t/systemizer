"""Lays a chart out on a grid, when its flows do not make one line."""
import collections
import itertools

from systemizer.services.charts import SystemArrowService as arrow_layout
from systemizer.services.charts import SystemLabelService as label_layout
from systemizer.services.charts import SystemLineService as line_layout
from systemizer.services.charts.SystemBoxService import CELL_H, CELL_W, PAD, TITLE_H, box_size, center, head_size
from systemizer.services.charts.SystemOverlapService import overlaps

# The least room kept clear beside a box (across, down) on the grid, half of the least gap between two boxes, so arrows and
# their labels always have space between them.
GAP = (44, 30)
# The clutter past which a grid is cramped, and the room (across, down) it then tries adding between its boxes.
CRAMPED, AIR = 0.4, ((0, 30), (44, 0), (88, 0), (44, 30), (88, 60))

# How the boxes of a cramped grid move, one move or trade a round: at most this many rounds, the LIKELY best moves of each
# drawn in full, only the KEPT best looked at again in the next, and an end once a round leaves over WORTH of the cost.
ROUNDS, LIKELY, KEPT, WORTH = 6, 10, 40, 0.95


def grid(nodes, edges, held, first=None, close=""):
    """The grid laid out from each place its boxes may take (`spots`), by whichever crosses least and then costs its reader the
    least room, and which way that is. `first` is the way to take without weighing the others when it has no fault, and
    `close` names the axes, "c" and "r", on which a column or row left with no box goes."""
    best = None

    def way(which, snug, air, rough=0):
        for name, node in nodes.items():
            node["c"], node["r"] = which[name] if isinstance(which, dict) else node["spots"][which]
        for axis in close:
            at = {v: i for i, v in enumerate(sorted({node[axis] for node in nodes.values()}))}
            for node in nodes.values():
                node[axis] = at[node[axis]]
        return gridded(nodes, edges, held, snug, air, rough)
    places = lambda: {name: (center(node), box_size(node)) for name, node in held.nodes.items() if not node.get("docked")}
    ways = [(which, snug, (0, 0)) for which in range(min(len(node["spots"]) for node in nodes.values())) for snug in (True, False)]
    ways[:0] = [first] if first else []

    def tried(one):
        laid = way(*one)
        mess = arrow_layout.clutter(edges + held.edges, laid[2], places())
        return laid, mess, (len(overlaps(held.nodes, edges + held.edges, laid[2])), line_layout.room_of(*laid[:2]) * (1 + mess))

    def guessed(one, most):
        """What a layout is likely to score, told from its arrows before they are moved apart and named, or None once it is past `most`."""
        width, floor, paths = way(*one, rough=most)
        if not paths:
            return None
        flows = [edge["kind"] == "flow" for edge in edges]
        long = sum(max(0, sum(abs(x2 - x1) + abs(y2 - y1) for (x1, y1), (x2, y2) in path["segments"]) - 160) / (2500 if flow else 6000) for path, flow in zip(paths, flows))
        turns = sum(len(path["segments"]) - 1 for path, flow in zip(paths, flows) if flow)
        return line_layout.room_of(width, floor) * (1 + long + 0.12 * turns + sum(
            arrow_layout.CROSSED[flows[i] + flows[j]] * sum(arrow_layout.across(a, b) for a in one["segments"] for b in two["segments"])
            for i, one in enumerate(paths) for j, two in enumerate(paths[:i])))
    for one in ways:
        laid, mess, score = tried(one)
        if best is None or score < best[0]:
            best = (score, one, mess)
        if one == first and not score[0]:
            break
        if one == ways[-1] and not any(one[2]) and (best[2] > CRAMPED or best[0][0]):
            # Even the best of them is cramped, so it tries that one again with more room.
            ways += [(best[1][0], snug, more) for more in AIR for snug in (True, False)]
    if not first and best[2] > CRAMPED:
        best = moved(nodes, edges, best, tried, guessed)
    # The boxes keep the places of the layout made last, so the best one is made again.
    laid = way(*best[1])
    return *laid, best[1]


def moved(nodes, edges, best, tried, guessed):
    """The best layout after each box off the stock moves, or trades places with another, wherever that makes the drawn chart easier
    to follow. The places in `spots` are found without its arrows, and only the arrows show where two of them cross."""
    flows = [(e["from"], e["to"]) for e in edges if e["kind"] == "flow"]
    stock = next(name for name, node in nodes.items() if node["kind"] == "stock")

    def off(at):
        """How far the flows are from running straight down the chart, or straight across into the stock or out of it."""
        return sum(0 if at[a][0] == at[b][0] and at[a][1] < at[b][1] or at[a][1] == at[b][1] and stock in (a, b) else 1 + (at[b][1] <= at[a][1]) for a, b in flows)
    which, snug, air = best[1]
    at = {name: node["spots"][which] for name, node in nodes.items()}
    movable = [name for name, node in nodes.items() if node["kind"] != "stock"]
    columns, rows = (range(max(spot[k] for spot in at.values()) + 1) for k in (0, 1))
    # A move is a box and where it goes: a free place, or that of another box, which then takes its own.
    moves = [(name, (c, r)) for name in movable for c in columns for r in rows] + list(itertools.combinations(movable, 2))
    for _ in range(ROUNDS):
        found, before = [], best
        for move in moves:
            name, to = move
            if to in at.values():
                continue
            places = {**at, name: at[to], to: at[name]} if to in at else {**at, name: to}
            if off(places) > off(at):
                continue
            # A column or row left with no box closes up.
            lines = [{v: i for i, v in enumerate(sorted({spot[k] for spot in places.values()}))} for k in (0, 1)]
            places = {box: (lines[0][c], lines[1][r]) for box, (c, r) in places.items()}
            score = guessed((places, snug, air), before[0][1])
            if score:
                found.append((score, len(found), move, places))
        found.sort(key=lambda one: one[:2])
        for _, _, _, places in found[:LIKELY]:
            _, mess, score = tried((places, snug, air))
            if score < best[0]:
                best = (score, (places, snug, air), mess)
        if best[0][0] == before[0][0] and best[0][1] > WORTH * before[0][1]:
            break
        at = best[1][0]
        # What did little good in one round does little in the next.
        moves = [move for _, _, move, _ in found[:KEPT]]
    return best


def gridded(nodes, edges, held, snug, air=(0, 0), rough=0):
    """(width, floor, paths) of a chart on the grid its boxes' columns and rows give. A column or row is as wide or tall as
    its biggest box needs, so a box that holds its feedback loops keeps the room around it a smaller box would have.
    `air` is room added (across, down) between the boxes, for arrows that need it to turn and carry their labels.
    With `rough`, the arrows are left before they are moved apart and named, and a chart that costs more room than that has none."""
    reach = {name: held.measure(name) for name in nodes}
    size = {name: (width, height) for name, (_, width, _, height) in reach.items()}

    # The room the longest label between two boxes needs, with some of its arrow in sight at both ends.
    said = {}
    for edge in edges:
        ends = frozenset((edge["from"], edge["to"]))
        said[ends] = max(said.get(ends, 0), 2 * arrow_layout.label_half(edge["label"]) + (3.4 if edge["kind"] == "flow" else 2) * arrow_layout.HEAD)

    def axis(key, cell, box, start):
        whole = sorted({int(node[key]) for node in nodes.values() if node[key] == int(node[key])})
        # Every box keeps at least GAP clear on each side of it, so an arrow and its label fit between any two.
        span = {i: max([cell + max([0] + [size[n][box] - head_size(node)[box] for n, node in nodes.items()
                                          if node[key] == i and node["kind"] != "valve"])]
                       + [size[n][box] + 2 * GAP[box] for n, node in nodes.items() if node[key] == i and node["kind"] != "valve"])
                for i in range(int(max(whole)) + 1)}
        mids, at = {}, start
        for i in range(int(max(whole)) + 1):
            # What stands beside a box widens its column on that side, and the boxes of a column keep their middles in line.
            before, after = [max([span[i] / 2] + [size[n][0] / 2 + reach[n][side] + GAP[0] for n, node in nodes.items()
                                                  if box == 0 and node[key] == i and (reach[n][0] or reach[n][2])]) for side in (0, 2)]
            mids[i] = at + before
            if box == 0 and snug and i:
                # A column stands only as far out as the boxes on its own rows need.
                mids[i] = max([mids[i - 1] + cell + air[0]] + [mids[int(o["c"])] + size[m][0] / 2 + reach[m][2] + max(2 * GAP[0], said.get(frozenset((m, n)), 0)) + air[0] + size[n][0] / 2 + reach[n][0]
                                                      for n, node in nodes.items() if node["c"] == i for m, o in nodes.items()
                                                      if o["c"] < i and o["c"] == int(o["c"]) and o["r"] == node["r"]])
            elif box == 0:
                # Two boxes side by side leave their arrow the room its label needs.
                mids[i] = max([mids[i]] + [mids[int(o["c"])] + size[m][0] / 2 + reach[m][2] + said.get(frozenset((m, n)), 0) + size[n][0] / 2 + reach[n][0]
                                          for n, node in nodes.items() if node["c"] == i for m, o in nodes.items()
                                          if o["c"] < i and o["c"] == int(o["c"]) and o["r"] == node["r"]])
            if box == 0 and snug:
                # What stands to the left of a box stays on the chart.
                mids[i] = max([mids[i]] + [start + reach[n][0] + size[n][0] / 2 for n, node in nodes.items() if node[key] == i])
            at = max(at if snug else 0, mids[i] + after) + air[box]
        # A valve sits between two whole places, so it takes the point between their centers.
        place = lambda v: mids[int(v)] if v == int(v) else mids[int(v)] + (mids[int(v) + 1] - mids[int(v)]) * (v - int(v))
        return place, at
    across, right = axis("c", CELL_W, 0, PAD)
    down, bottom = axis("r", CELL_H, 1, TITLE_H)
    if rough and line_layout.room_of(int(right + PAD), int(bottom)) >= rough:
        return int(right + PAD), int(bottom), []
    for node in nodes.values():
        node["x"], node["y"] = across(node["c"]), down(node["r"])
    for name, node in nodes.items():
        held.stand(name, node["x"], node["y"])
    inside, ringed, ways = held.fixed()
    box = {**{name: (center(node), size[name]) for name, node in nodes.items()}, **inside}
    made, taken = {}, [run for way in ways for run in way["segments"]]
    # What runs straight from one box to the next is drawn first, flows before feedback, so the main line has no turn in it.
    level = lambda e: nodes[e["from"]]["c"] == nodes[e["to"]]["c"] or nodes[e["from"]]["r"] == nodes[e["to"]]["r"]
    for i in sorted(range(len(edges)), key=lambda i: (edges[i]["kind"] != "flow", not level(edges[i]), i)):
        made[i] = orthogonal(edges[i], box, (PAD, TITLE_H - 4, right, bottom - 4), taken, plain=rough)
        taken += made[i]["segments"]
    paths = [made[i] for i in range(len(edges))]
    spread(paths, edges, box)
    settle(paths, box, [run for way in ways for run in way["segments"]])
    # The runs that moved may now turn in another order.
    spread(paths, edges, box)
    if arrow_layout.untangle(paths, box):
        spread(paths, edges, box)
    if rough:
        return int(right + PAD), int(bottom), paths
    edges, paths = edges + ringed, paths + ways
    arrow_layout.apart(paths, edges, box, (PAD / 2, TITLE_H - 4, right + PAD / 2, bottom - 4))
    # A label sits on its arrow, on the longest level run first, and never on a box or another label.
    label_layout.labels(paths, edges, box, nodes)
    return int(right + PAD), int(bottom), paths


def orthogonal(edge, box, frame, taken=(), plain=False):
    """An arrow on the grid in straight runs and square turns: straight across or down when the boxes face each other,
    else one turn, else two, else round the outside. When all of those are shut, it looks for a way between the boxes, unless `plain`."""
    (ax, ay), (aw, ah) = box[edge["from"]]
    (bx, by), (bw, bh) = box[edge["to"]]
    a0, a1, b0, b1 = (ax - aw / 2 - 3, ay - ah / 2 - 3), (ax + aw / 2 + 3, ay + ah / 2 + 3), (bx - bw / 2 - 3, by - bh / 2 - 3), (bx + bw / 2 + 3, by + bh / 2 + 3)
    ways = []
    # Straight, where the two boxes share a stretch of height or of width.
    lo, hi = max(a0[1], b0[1]) + 10, min(a1[1], b1[1]) - 10
    if lo <= hi and (b0[0] > a1[0] or b1[0] < a0[0]):
        y = min(max((ay + by) / 2, lo), hi)
        ways.append([(a1[0] if bx > ax else a0[0], y), (b0[0] if bx > ax else b1[0], y)])
    lo, hi = max(a0[0], b0[0]) + 10, min(a1[0], b1[0]) - 10
    if lo <= hi and (b0[1] > a1[1] or b1[1] < a0[1]):
        x = min(max((ax + bx) / 2, lo), hi)
        ways.append([(x, a1[1] if by > ay else a0[1]), (x, b0[1] if by > ay else b1[1])])
    side_a = a1[0] if bx > ax else a0[0]
    side_b = b0[0] if bx > ax else b1[0]
    end_a = a1[1] if by > ay else a0[1]
    end_b = b0[1] if by > ay else b1[1]
    # One turn: out of a side and down into the top or bottom, or out of the top or bottom and into a side.
    ways.append([(side_a, ay), (bx, ay), (bx, end_b)])
    ways.append([(ax, end_a), (ax, by), (side_b, by)])
    # Two turns: across, down at a point between them, across again; or down, across, down.
    for f in (0.5, 0.3, 0.7, 0.15, 0.85):
        x = side_a + (side_b - side_a) * f
        ways.append([(side_a, ay), (x, ay), (x, by), (side_b, by)])
        y = end_a + (end_b - end_a) * f
        ways.append([(ax, end_a), (ax, y), (bx, y), (bx, end_b)])
    # Round the outside: out the same side of both boxes and back in, farther out each time.
    for d in range(24, 276, 24):
        top, bottom = min(a0[1], b0[1]) - d, max(a1[1], b1[1]) + d
        left, right = min(a0[0], b0[0]) - d, max(a1[0], b1[0]) + d
        ways += [[(ax, a0[1]), (ax, top), (bx, top), (bx, b0[1])], [(ax, a1[1]), (ax, bottom), (bx, bottom), (bx, b1[1])],
                 [(a0[0], ay), (left, ay), (left, by), (b0[0], by)], [(a1[0], ay), (right, ay), (right, by), (b1[0], by)]]
    # Round a box standing in the band between the two ends: out of a side, along the clear lane above or below
    # that box, past it, and back in.
    for name, ((cx, cy), (cw, ch)) in box.items():
        if name in (edge["from"], edge["to"]):
            continue
        # Only a box the arrow has to get past: one standing across the width between the ends and level with them.
        if cx + cw / 2 <= min(ax, bx) or cx - cw / 2 >= max(ax, bx):
            continue
        if cy + ch / 2 + 4 < min(a0[1], b0[1]) or cy - ch / 2 - 4 > max(a1[1], b1[1]):
            continue
        # Rounding the outside only ever goes straight up or down from each end's middle, so a box directly above
        # or below either end shut every way round one in the middle, and the arrow was drawn through it.
        near, far = (cx - cw / 2, cx + cw / 2) if bx > ax else (cx + cw / 2, cx - cw / 2)
        x1, x2 = (side_a + near) / 2, (far + side_b) / 2
        for out in (0.5, 1, 1.5):
            for lane in (cy - ch / 2 - GAP[1] * out, cy + ch / 2 + GAP[1] * out):
                # Out of a side and back into a side; or out of the top or bottom at one end and into a side.
                ways.append([(side_a, ay), (x1, ay), (x1, lane), (x2, lane), (x2, by), (side_b, by)])
                ways.append([(ax, end_a), (ax, lane), (x2, lane), (x2, by), (side_b, by)])
                ways.append([(side_a, ay), (x1, ay), (x1, lane), (bx, lane), (bx, end_b)])

    # The ends may touch their own boxes only where they leave and arrive.
    walls = [(cx, cy, *((w / 2 - 1, h / 2 - 1) if name in (edge["from"], edge["to"]) else (w / 2 + 4, h / 2 + 4))) for name, ((cx, cy), (w, h)) in box.items()]

    def hits(points):
        return sum(arrow_layout.meets(points, *wall) for wall in walls)

    def stubby(points):
        """Whether the last run is too short to show the arrow's head and some line behind it."""
        (x1, y1), (x2, y2) = points[-2:]
        return abs(x2 - x1) + abs(y2 - y1) < arrow_layout.HEAD

    def tight(points):
        """How many boxes it does not join it runs close along, where it would look like their edge."""
        return sum(arrow_layout.meets(points, cx, cy, w / 2 + 12, h / 2 + 12) for name, ((cx, cy), (w, h)) in box.items() if name not in (edge["from"], edge["to"]))

    def backward(points):
        """Whether a flow that goes down the chart leaves or arrives against its own direction."""
        return edge["kind"] == "flow" and by > ay + 1 and (points[1][1] < points[0][1] or points[-1][1] < points[-2][1])

    def length(points):
        # Rounded, so two ways of one length tie on every version of Python and the first of them is taken.
        return round(sum(abs(x2 - x1) + abs(y2 - y1) for (x1, y1), (x2, y2) in zip(points, points[1:])), 3)
    # A way that leaves the chart's frame is no way at all.
    ways = [w for w in ways if all(frame[0] <= x <= frame[2] and frame[1] <= y <= frame[3] for x, y in w)] or ways
    levels = [(y1, min(x1, x2), max(x1, x2)) for (x1, y1), (x2, y2) in taken if y1 == y2]
    uprights = [(x1, min(y1, y2), max(y1, y2)) for (x1, y1), (x2, y2) in taken if x1 == x2 and y1 != y2]

    def shared(points):
        """Whether the way runs along an arrow already drawn, and how many it crosses."""
        along_, across = 0, 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            at, low, high, same, other = (y1, min(x1, x2), max(x1, x2), levels, uprights) if y1 == y2 else (x1, min(y1, y2), max(y1, y2), uprights, levels)
            for there, near, far in same:
                if -arrow_layout.APART < at - there < arrow_layout.APART and near < high and low < far:
                    along_ += min(high, far) - max(low, near)
            for there, near, far in other:
                across += low < there < high and near < at < far
        return along_ > 8, across

    def bends(points):
        """What the way costs its reader before the arrows it crosses are counted."""
        ends = box[edge["from"]], box[edge["to"]]
        return len(points) + 2 * stubby(points) + 2 * tight(points) + 3 * arrow_layout.hugs(list(zip(points, points[1:])), ends) + 3 * backward(points)
    # Of the ways through no box, the fewest turns and crossings, then the shortest, off the runs of arrows already drawn;
    # with none clear, the one through the fewest boxes. A way that bends too much to win is not weighed further.
    struck = [hits(points) for points in ways]
    best, least = None, None
    for bent, _, points in sorted((bends(points), k, points) for k, (points, hit) in enumerate(zip(ways, struck)) if hit == min(struck)):
        if least and not least[0] and bent > least[1]:
            break
        along, crossed = shared(points)
        score = along, crossed + bent, length(points), ways.index(points)
        if least is None or score < least:
            best, least = points, score
    if min(struck) and not plain:
        # None of the plain ways is clear, so it finds one between the boxes.
        doors = lambda cx, cy, lo, hi: [((lo[0], cy), (-1, 0)), ((hi[0], cy), (1, 0)), ((cx, lo[1]), (0, -1)), ((cx, hi[1]), (0, 1))]
        best = arrow_layout.through(doors(ax, ay, a0, a1), doors(bx, by, b0, b1), box, frame) or best
    return {"d": arrow_layout.polyline(best), "points": arrow_layout.sampled(best), "segments": list(zip(best, best[1:])), "ends": best}


def spread(paths, edges, box):
    """Arrows that leave or reach the same side of a box are spread along it in the order of their other ends, so none
    lie on top of each other there."""
    def side(name, end):
        (cx, cy), (w, h) = box[name]
        x, y = end
        return min((abs(x - (cx - w / 2 - 3)), "left"), (abs(x - (cx + w / 2 + 3)), "right"),
                   (abs(y - (cy - h / 2 - 3)), "top"), (abs(y - (cy + h / 2 + 3)), "bottom"))[1]
    groups = collections.defaultdict(list)
    for i, (edge, path) in enumerate(zip(edges, paths)):
        pts = path["ends"]
        groups[(edge["from"], side(edge["from"], pts[0]))].append((i, 0, pts[:3]))
        groups[(edge["to"], side(edge["to"], pts[-1]))].append((i, -1, pts[:-4:-1]))
    for (name, where), members in groups.items():
        if len(members) < 2:
            continue
        (cx, cy), (w, h) = box[name]
        across = where in ("left", "right")
        axis = 1 if across else 0

        def turned(member):
            """Which way the arrow turns once it is off the box, and how far out. Of two that turn one way, the one that turns
            nearer the box stands on the outside, so neither runs across the other."""
            points = member[2]
            way = points[-1][axis] - points[0][axis]
            way = (way > 0.1) - (way < -0.1)
            return way, -way * round(abs(points[1][1 - axis] - points[0][1 - axis]), 3), points[-1][axis]
        members.sort(key=turned)
        step = min(arrow_layout.PORT, ((h if across else w) - 24) / (len(members) - 1))
        for k, (i, at, _) in enumerate(members):
            pts = paths[i]["ends"]
            shift = (k - (len(members) - 1) / 2) * step
            near = 1 if at == 0 else -2
            base = cy if across else cx
            # The end and the corner beside it move together, so the run into the box stays square.
            # A straight arrow moves whole, so it stays straight.
            for j in ((0, 1) if len(pts) == 2 else (at, near)):
                p = list(pts[j])
                p[axis] = base + shift
                pts[j] = tuple(p)
    for path in paths:
        pts = path["ends"]
        path.update(d=arrow_layout.polyline(pts), points=arrow_layout.sampled(pts), segments=list(zip(pts, pts[1:])))


# How near a box an arrow may run along it before it is moved to the middle of the free space there.
NEAR = 26


def settle(paths, box, fixed):
    """A run between two turns that passes close along a box moves to the middle of the space it runs through, when that
    puts it on no box and beside no other arrow. The heads of the arrows that end at that box then stay clear of it."""
    def hit(points):
        return sum(arrow_layout.meets(run, cx, cy, w / 2 - 1, h / 2 - 1) for run in zip(points, points[1:]) for (cx, cy), (w, h) in box.values())
    for path in paths:
        for k in range(1, len(path["ends"]) - 2):
            pts = path["ends"]
            (x1, y1), (x2, y2) = pts[k], pts[k + 1]
            axis = 1 if y1 == y2 else 0
            at, low, high = pts[k][axis], min(x1, x2) if axis else min(y1, y2), max(x1, x2) if axis else max(y1, y2)
            sides = [(center[axis] - size[axis] / 2, center[axis] + size[axis] / 2) for center, size in box.values()
                     if center[1 - axis] - size[1 - axis] / 2 < high and center[1 - axis] + size[1 - axis] / 2 > low]
            before, after = max((far for _, far in sides if far <= at), default=None), min((near for near, _ in sides if near >= at), default=None)
            if min(at - before if before is not None else NEAR, after - at if after is not None else NEAR) >= NEAR:
                continue
            aim = (before + after) / 2 if before is not None and after is not None else before + arrow_layout.HEAD if after is None else after - arrow_layout.HEAD
            if before is not None and after is not None and after - before > 4 * arrow_layout.HEAD:
                # In a wide space it only steps back from the box it was close to.
                aim = before + arrow_layout.HEAD if at - before < after - at else after - arrow_layout.HEAD
            others = [run for other in paths if other is not path for run in other["segments"]] + fixed
            beside = lambda spot: any(a[axis] == b[axis] and abs(a[axis] - spot) < arrow_layout.APART
                                      and min(high, max(a[1 - axis], b[1 - axis])) - max(low, min(a[1 - axis], b[1 - axis])) > 0 for a, b in others)
            for spot in (aim, aim - arrow_layout.APART / 2, aim + arrow_layout.APART / 2):
                moved = [tuple(round(spot, 3) if j == axis and i in (k, k + 1) else v for j, v in enumerate(p)) for i, p in enumerate(pts)]
                if not beside(spot) and hit(moved) <= hit(pts):
                    arrow_layout.run_to(path, moved)
                    break
