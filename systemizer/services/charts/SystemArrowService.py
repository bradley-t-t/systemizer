"""Draws an arrow of a chart in straight runs with square turns: finds a way between the boxes, keeps two arrows apart, and
weighs how hard a chart's arrows are to follow."""
import heapq

# The least room between two arrows that run side by side, whatever they are.
APART = 18
# Space between two arrows on one side of a box, and between two arrows that turn beside the same box.
PORT, BUS = 20, APART
# The straight run an arrow needs at the end it reaches: its head and some line behind it, which nothing else may cover or cross.
HEAD = 30
# The length of an arrow's head, on a flow and on feedback.
TIP = {"flow": 12, "info": 8}
# What a crossing costs a chart: of two feedback arrows, of one with a flow, and of two flows.
CROSSED = (0.12, 0.15, 0.3)
# How far along two arrows may run closer than APART.
BESIDE = 4
# How far back from a turn an arrow starts to round it.
BEND = 14


def label_half(words):
    """Half the width a label takes, at the size every label is set in."""
    return len(words) * 3.05 + 6


def through(starts, ends, box, frame, room=HEAD):
    """The way from one of `starts` to one of `ends`, each (point, direction out of its box), that enters no box: the fewest
    turns for its length, along lines `room` clear of every box. None when the boxes leave no way."""
    left, top, right, bottom = frame
    walls = [(cx - w / 2 - 5, cy - h / 2 - 5, cx + w / 2 + 5, cy + h / 2 + 5) for (cx, cy), (w, h) in box.values()]
    ahead = lambda point, way: (point[0] + way[0] * room, point[1] + way[1] * room)
    begins, stops = [(p, d, ahead(p, d)) for p, d in starts], [(p, d, ahead(p, d)) for p, d in ends]
    xs = sorted({x for a, _, b, _ in walls for x in (a - room, b + room) if left <= x <= right} | {q[0] for _, _, q in begins + stops})
    ys = sorted({y for _, a, _, b in walls for y in (a - room, b + room) if top <= y <= bottom} | {q[1] for _, _, q in begins + stops})
    column, line = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}

    def shut(a, b):
        west, east, north, south = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        for l, u, r, d in walls:
            if west < r and east > l and north < d and south > u:
                return True
        return False
    aims = {(q, (-d[0], -d[1])): p for p, d, q in stops if not shut(q, q)}
    heap, seen = [(0, n, q, d, (p, q)) for n, (p, d, q) in enumerate(begins) if not shut(q, q)], set()
    count = len(heap)
    while heap:
        cost, _, at, way, path = heapq.heappop(heap)
        if (at, way) in seen:
            continue
        seen.add((at, way))
        if (at, way) in aims:
            points = [*path, aims[at, way]]
            # Only the turns are kept.
            return [p for i, p in enumerate(points) if i in (0, len(points) - 1)
                    or (points[i - 1][0] == p[0]) != (p[0] == points[i + 1][0])]
        for turn in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if turn == (-way[0], -way[1]):
                continue
            i, j = column[at[0]] + turn[0], line[at[1]] + turn[1]
            if 0 <= i < len(xs) and 0 <= j < len(ys):
                to = (xs[i], ys[j])
                if not shut(at, to):
                    count += 1
                    heapq.heappush(heap, (cost + abs(to[0] - at[0]) + abs(to[1] - at[1]) + 90 * (turn != way), count, to, turn, (*path, to)))
    return None


def polyline(points):
    """An SVG path through the points: straight runs whose turns are rounded off, each corner at most BEND across and never
    more than half of either run beside it, so the path keeps its route and only softens where it turns."""
    out = [f"M{points[0][0]:.1f} {points[0][1]:.1f}"]
    for (ax, ay), (bx, by), (cx, cy) in zip(points, points[1:], points[2:]):
        before, after = abs(bx - ax) + abs(by - ay), abs(cx - bx) + abs(cy - by)
        r = min(BEND, before / 2, after / 2)
        if r < 0.5:
            out.append(f"L{bx:.1f} {by:.1f}")
            continue
        sx, sy = bx - (bx - ax) / before * r, by - (by - ay) / before * r
        ex, ey = bx + (cx - bx) / after * r, by + (cy - by) / after * r
        out.append(f"L{sx:.1f} {sy:.1f}Q{bx:.1f} {by:.1f} {ex:.1f} {ey:.1f}")
    out.append(f"L{points[-1][0]:.1f} {points[-1][1]:.1f}")
    return "".join(out)


def headed(edge, path):
    """The arrow as it is drawn: its line stops where its head starts, so a pipe never shows past its point. The half of a flow
    that runs into a valve has no head."""
    points = [path["segments"][0][0], *(end for _, end in path["segments"])]
    (ax, ay), (bx, by) = points[-2:]
    long, head = abs(bx - ax) + abs(by - ay), 0 if edge.get("pipe") else TIP["flow" if edge["kind"] == "flow" else "info"]
    k = max(0, long - head) / long if long else 1
    return polyline([*points[:-1], (ax + (bx - ax) * k, ay + (by - ay) * k)])


def sampled(points, each=6):
    """Points every few pixels along a polyline, for the crossing count."""
    out = []
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        n = max(1, int((abs(bx - ax) + abs(by - ay)) / each))
        out += [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n)]
    return out + [points[-1]]


def meets(points, cx, cy, half_w, half_h):
    """Whether straight, square-turned runs through these points enter the box around (cx, cy)."""
    left, right, top, bottom = cx - half_w, cx + half_w, cy - half_h, cy + half_h
    ax, ay = points[0]
    for bx, by in points[1:]:
        if (ax < right or bx < right) and (ax > left or bx > left) and (ay < bottom or by < bottom) and (ay > top or by > top):
            return True
        ax, ay = bx, by
    return False


def together(one, other):
    """How far two straight runs go side by side with less than APART between them."""
    ((x1, y1), (x2, y2)), ((u1, v1), (u2, v2)) = one, other
    level, across = abs(y1 - y2) < 0.1, abs(v1 - v2) < 0.1
    if level != across or abs(y1 - v1 if level else x1 - u1) >= APART - 0.1:
        return 0
    a, b, c, d = (x1, x2, u1, u2) if level else (y1, y2, v1, v2)
    run = min(max(a, b), max(c, d)) - max(min(a, b), min(c, d))
    return run if run > BESIDE else 0


def beside_each_other(edges, paths):
    """Every two arrows that run along the same lane, so they read as one."""
    return [(e, o) for k, (e, path) in enumerate(zip(edges, paths)) for o, other in zip(edges[:k], paths)
            if any(together(s, t) for s in path["segments"] for t in other["segments"])]


def run_to(path, points):
    """Gives an arrow a new course."""
    path.update(ends=points, d=polyline(points), points=sampled(points), segments=list(zip(points, points[1:])))


def untangle(paths, box):
    """Two arrows that run side by side trade places where that takes a crossing away, as when the one that goes farther runs
    on the inside. Whether any did."""
    def shift(points, k, axis, spot):
        return [tuple(spot if j == axis and i in (k, k + 1) else v for j, v in enumerate(p)) for i, p in enumerate(points)]

    def cost(one, two):
        runs = [list(zip(one, one[1:])), list(zip(two, two[1:]))]
        others = [path["segments"] for path in paths if path["ends"] is not kept[0] and path["ends"] is not kept[1]]
        crossed = sum(across(a, b) for a in runs[0] for b in runs[1])
        crossed += sum(across(a, b) for mine in runs for a in mine for other in others for b in other)
        shared = sum(together(a, b) for a in runs[0] for b in runs[1]) + sum(together(a, b) for mine in runs for a in mine for other in others for b in other)
        return crossed + 9 * shared + 9 * sum(meets(run, cx, cy, w / 2 + 4, h / 2 + 4) for mine in runs for run in mine for (cx, cy), (w, h) in box.values())
    changed = False
    for i, one in enumerate(paths):
        for two in paths[i + 1:]:
            for k in range(1, len(one["ends"]) - 2):
                for m in range(1, len(two["ends"]) - 2):
                    kept = a, b = one["ends"], two["ends"]
                    axis = 1 if a[k][1] == a[k + 1][1] else 0
                    if b[m][axis] != b[m + 1][axis] or not 0 < abs(a[k][axis] - b[m][axis]) < 3 * APART:
                        continue
                    if min(max(a[k][1 - axis], a[k + 1][1 - axis]), max(b[m][1 - axis], b[m + 1][1 - axis])) <= max(min(a[k][1 - axis], a[k + 1][1 - axis]), min(b[m][1 - axis], b[m + 1][1 - axis])):
                        continue
                    traded = shift(a, k, axis, b[m][axis]), shift(b, m, axis, a[k][axis])
                    if cost(*traded) < cost(a, b):
                        run_to(one, traded[0])
                        run_to(two, traded[1])
                        changed = True
    return changed


def apart(paths, edges, box, frame):
    """Slides a run of an arrow that lies along another arrow's run sideways, by the least that clears it, so any two keep
    APART between them. A run that meets a box stays on that side of it; none goes through a box or out of the frame."""
    left, top, right, bottom = frame
    lines = [[path["segments"][0][0], *(end for _, end in path["segments"])] for path in paths]
    runs = lambda points: list(zip(points, points[1:]))

    def lane(run):
        """(whether it is level, where it lies, where it starts, where it ends)"""
        (ax, ay), (bx, by) = run
        return (True, ay, min(ax, bx), max(ax, bx)) if abs(ay - by) < 0.1 else (False, ax, min(ay, by), max(ay, by))
    flat = [(j, *map(lane, runs(line))) for j, line in enumerate(lines)]

    def cost(i, points):
        """(how far it shares a lane, how many arrows it crosses)"""
        shared = crossed = 0
        for one in runs(points):
            level, at, low, high = lane(one)
            for j, *others in flat:
                if j == i:
                    continue
                for way, there, near, far in others:
                    if way != level:
                        crossed += low < there < high and near < at < far
                    elif -APART + 0.1 < at - there < APART - 0.1:
                        run = min(high, far) - max(low, near)
                        shared += run if run > BESIDE else 0
        return shared, crossed

    def fits(i, before, points, k):
        if any(not (left <= x <= right and top <= y <= bottom) for x, y in points[k:k + 2]):
            return False
        axis = 1 if abs(before[k][1] - before[k + 1][1]) < 0.1 else 0
        for at, name in ((0, edges[i]["from"]), (len(points) - 1, edges[i]["to"])):
            if at in (k, k + 1) and abs(points[at][axis] - box[name][0][axis]) > box[name][1][axis] / 2 - 6:
                return False
        # The runs on either side keep their direction, and enough length to turn and to hold an arrowhead.
        for n in (k - 1, k + 1):
            if 0 <= n < len(points) - 1:
                was, now = before[n + 1][axis] - before[n][axis], points[n + 1][axis] - points[n][axis]
                if was * now <= 0 or abs(now) < min(abs(was), HEAD if n == len(points) - 2 else BUS):
                    return False
        # It stays clear of a box it does not join, and moves no closer to one than 12, where it would look like the box's edge.
        return not any(meets(points, cx, cy, w / 2 + 4, h / 2 + 4)
                       or meets(points, cx, cy, w / 2 + 12, h / 2 + 12) and not meets(before, cx, cy, w / 2 + 12, h / 2 + 12)
                       for name, ((cx, cy), (w, h)) in box.items() if name not in (edges[i]["from"], edges[i]["to"]))

    for _ in range(4 * len(paths)):
        best = None
        for i, points in enumerate(lines):
            now = cost(i, points)
            # An arrow between a box and the loop beside it keeps its place; the other one moves.
            if not now[0] or edges[i].get("ring"):
                continue
            for k, one in enumerate(runs(points)):
                if not any(together(one, two) for j, other in enumerate(lines)
                           if j != i for two in runs(other)):
                    continue
                axis = 1 if abs(one[0][1] - one[1][1]) < 0.1 else 0
                for by in (sign * d for d in range(1, 81) for sign in (1, -1)):
                    moved = [tuple(v + by * (n in (k, k + 1) and a == axis) for a, v in enumerate(p)) for n, p in enumerate(points)]
                    if fits(i, points, moved, k):
                        shared, crossed = cost(i, moved)
                        if shared < now[0]:
                            # A move that clears the arrow comes first, then one that crosses no more arrows, then the shortest.
                            score = (shared > 0, crossed - now[1], shared, abs(by), i, k, by)
                            if best is None or score < best[0]:
                                best = (score, i, moved)
        if best is None:
            break
        lines[best[1]] = best[2]
        flat[best[1]] = (best[1], *map(lane, runs(best[2])))
    # Last, a run left close along a box its arrow does not join steps away from it, where that shares no lane and crosses nothing new.
    for i in range(len(lines)):
        strange = [spot for name, spot in box.items() if name not in (edges[i]["from"], edges[i]["to"])]
        close = lambda points: sum(meets(run, cx, cy, w / 2 + 12, h / 2 + 12) for run in runs(points) for (cx, cy), (w, h) in strange)
        if edges[i].get("ring") or not close(lines[i]):
            continue
        points, found = lines[i], []
        for k, one in enumerate(runs(points)):
            axis = 1 if abs(one[0][1] - one[1][1]) < 0.1 else 0
            for by in (sign * d for d in range(1, 25) for sign in (1, -1)):
                moved = [tuple(v + by * (n in (k, k + 1) and a == axis) for a, v in enumerate(p)) for n, p in enumerate(points)]
                if close(moved) < close(points) and fits(i, points, moved, k) and all(now <= was for now, was in zip(cost(i, moved), cost(i, points))):
                    found.append((close(moved), abs(by), k, by, moved))
        if found:
            lines[i] = min(found)[-1]
            flat[i] = (i, *map(lane, runs(lines[i])))
    for path, points in zip(paths, lines):
        run_to(path, points)
    untangle(paths, box)


def clutter(edges, paths, boxes):
    """How hard the arrows are to follow, as a share to add to the room a layout takes: a label lying on another arrow reads as
    that arrow's, one on a piece of its own arrow too short for it hides where the arrow goes, and a crossing is one more line to tell apart.
    A line close along a box it does not join looks like that box's edge. `boxes` holds each box's center and size by name."""
    cost, wide = 0, [path["segments"][-1][1] if edge["kind"] == "flow" else None for edge, path in zip(edges, paths)]
    # The arrows to and from the loops beside a box come after the chart's own, and none of them is a flow.
    flows = [edge["kind"] == "flow" for edge in edges] + [False] * (len(paths) - len(edges))
    for i, (edge, path) in enumerate(zip(edges, paths)):
        half = label_half(edge["label"])
        turn, tip = path["segments"][-1]
        way = [(t > s) - (t < s) for s, t in zip(turn, tip)]
        mid, room = [t - 8 * w for t, w in zip(tip, way)], [8 if w else 7 for w in way]
        on_own = any(meets(run, *path["label"], 1, 1) for run in path["segments"])
        for j, other in enumerate(paths):
            if j != i and edge["label"] and any(meets(run, *path["label"], half, 8) for run in other["segments"]):
                cost += 1 + flows[j]
            elif j != i and edge["label"] and not on_own and any(meets(run, *path["label"], half + 10, 18) for run in other["segments"]):
                # Beside its own arrow, a label this near another may be read as that one's.
                cost += 0.6
            if j > i:
                cost += CROSSED[flows[i] + flows[j]] * sum(across(one, two) for one in path["segments"] for two in other["segments"])
            # Two wide heads side by side need the space of both.
            if i < j < len(wide) and wide[i] and wide[j] and abs(tip[0] - wide[j][0]) + abs(tip[1] - wide[j][1]) < 22:
                cost += 0.8
            # An arrow's head needs its last run to itself.
            if j != i and not edge.get("ring"):
                cost += 4 * any(meets(run, *mid, *room) for run in other["segments"][:-1])
        if len(path["segments"]) > 1 and abs(tip[0] - turn[0]) + abs(tip[1] - turn[1]) < HEAD - 2:
            # With no straight run at all, its head points along the box and not into it.
            cost += 0.8 if abs(tip[0] - turn[0]) + abs(tip[1] - turn[1]) > 18 else 4
        if not edge.get("ring"):
            cost += 0.4 * sum(any(meets(run, cx, cy, w / 2 + 11, h / 2 + 11) for run in path["segments"])
                              for name, ((cx, cy), (w, h)) in boxes.items() if name not in (edge["from"], edge["to"]))
            cost += 1.5 * hugs(path["segments"], [boxes[name] for name in (edge["from"], edge["to"]) if name in boxes])
        if edge["kind"] == "flow":
            # The main line reads best straight, and every arrow short.
            cost += 0.12 * (len(path["segments"]) - 1)
        cost += max(0, sum(abs(t[0] - s[0]) + abs(t[1] - s[1]) for s, t in path["segments"]) - 160) / (2500 if edge["kind"] == "flow" else 6000)
        x, y = path["label"]
        if edge["label"] and not edge.get("ring") and any(
                ay == by and min(ax, bx) <= x <= max(ax, bx) and abs(y - ay) < 2 and abs(ax - bx) < 2 * half + 20 for (ax, ay), (bx, by) in path["segments"]):
            cost += 0.15
        if edge["label"] and edge["kind"] == "flow" and len(path["segments"]) > 1:
            # A pipe whose start or corner lies under its label looks cut there.
            cost += 3 * any(meets(run, x, y, half, 8) and min(abs(at - a), abs(at - b)) < long + 12 for run in path["segments"][:-1]
                              for at, long, a, b in [(x, half, run[0][0], run[1][0]) if run[0][1] == run[1][1] else (y, 8, run[0][1], run[1][1])])
    # Rounded, so every version of Python weighs two layouts the same.
    return round(cost, 4)


def hugs(runs, joined):
    """How many runs of an arrow go close along a side of a box it joins, where they would look like that box's edge."""
    found = 0
    for (x1, y1), (x2, y2) in runs:
        for (cx, cy), (w, h) in joined:
            if y1 == y2:
                found += abs(abs(y1 - cy) - h / 2) < 16 and min(max(x1, x2), cx + w / 2) - max(min(x1, x2), cx - w / 2) > 6
            elif x1 == x2:
                found += abs(abs(x1 - cx) - w / 2) < 16 and min(max(y1, y2), cy + h / 2) - max(min(y1, y2), cy - h / 2) > 6
    return found


def across(one, two):
    """Whether a level run and an upright one cross."""
    ((ax, ay), (bx, by)), ((cx, cy), (dx, dy)) = one, two
    if ay != by:
        ((ax, ay), (bx, by)), ((cx, cy), (dx, dy)) = two, one
    return ay == by and cx == dx and min(ax, bx) < cx < max(ax, bx) and min(cy, dy) < ay < max(cy, dy)
