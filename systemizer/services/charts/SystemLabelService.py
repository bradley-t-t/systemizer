"""Finds the spot on its arrow where each arrow's label sits."""
from systemizer.services.charts.SystemArrowService import HEAD, label_half, meets

# How far above or below its arrow the label sits between a box and the loop beside it.
RING_LABEL = 13
# Where along a stretch a label may sit, as a share of its length: the middle first, then farther out.
SPOTS = (0.5, 0.4, 0.6, 0.3, 0.7, 0.22, 0.78, 0.15, 0.85)


# Half the height of a label, and how far one stands off an upright arrow it sits beside.
HALF_H, OFF = 9, 10


def spots_of(path, half_w, half_h):
    """The points where a label may sit on one arrow, best first: the middle of its longest level stretch, then of the
    others, then points farther out toward their ends, then every few points along them, then points just beside them."""
    # A label reads best on a level stretch, so the longest level one is tried first.
    stretches = sorted(path["segments"], key=lambda s: (abs(s[1][0] - s[0][0]) < abs(s[1][1] - s[0][1]) * 0.5,
                                                        -(abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))))
    (ax, ay), (bx, by) = path["segments"][0]
    long = abs(bx - ax) + abs(by - ay)
    if len(path["segments"]) == 1 and abs(bx - ax) < 0.1:
        # A straight drop from one box to the next keeps its line in sight, so its label stands beside it.
        low, high = min(ay, by), max(ay, by)
        upright = [(ax + side * (half_w + OFF), low + (high - low) * f) for f in (0.42, 0.5, 0.36, 0.6, 0.28, 0.22) for side in (1, -1)]
    else:
        upright = []
    if len(path["segments"]) == 1 and long < 3 * HEAD:
        # On a short straight arrow the label takes the middle of the line, not of the line and its head.
        middle = (long - HEAD / 2 + 4) / 2 / long
        stretches = [((ax, ay), (ax + (bx - ax) * middle * 2, ay + (by - ay) * middle * 2)), *stretches]
    spots = upright + [(ax + (bx - ax) * f, ay + (by - ay) * f) for f in SPOTS for (ax, ay), (bx, by) in stretches]
    # Then every few points along each stretch, so a label can still find the gap between two boxes on a long run.
    for (ax, ay), (bx, by) in stretches:
        length = abs(bx - ax) + abs(by - ay)
        spots += [(ax + (bx - ax) * k * 4 / length, ay + (by - ay) * k * 4 / length) for k in range(1, int(length // 4))]
    # Last, beside the line instead of on it: left or right of an upright stretch, above or below a level one.
    for (ax, ay), (bx, by) in stretches:
        length = abs(bx - ax) + abs(by - ay)
        off = 3 + path.get("wall", 0)
        shifts = [(-half_w - off, 0), (half_w + off, 0)] if abs(bx - ax) < abs(by - ay) else [(0, -half_h - off), (0, half_h + off)]
        for k in sorted(range(1, int(length // 4)), key=lambda k: abs(k * 4 - length / 2)):
            x, y = ax + (bx - ax) * k * 4 / length, ay + (by - ay) * k * 4 / length
            spots += [(x + dx, y + dy) for dx, dy in shifts]
    return spots


def labels(paths, edges, box, nodes, spots_for=spots_of):
    """Where each arrow's label sits: the first spot clear of every box, of labels already placed and of other arrows (or it
    reads as theirs). The most crowded label goes first, so it keeps room; with no spot clear, the one covering least."""
    def cut(x, y, half_w, half_h, px, py, pw, ph):
        return max(0, min(x + half_w, px + pw) - max(x - half_w, px - pw)) * max(0, min(y + half_h, py + ph) - max(y - half_h, py - ph))
    def on_box(x, y, half_w, half_h):
        return any(abs(x - cx) <= half_w + w / 2 and abs(y - cy) <= half_h + h / 2 for (cx, cy), (w, h) in box.values())
    wanted, placed = [], []
    for path, e in zip(paths, edges):
        # Half of what a flow takes across: it is a pipe with two walls.
        path["wall"] = 5 if e["kind"] == "flow" else 0
    for path, e in zip(paths, edges):
        if e.get("ring"):
            # The label of the arrow that goes out sits above it, and of the one that comes back below it, so both lines stay whole.
            (ax, ay), (bx, _) = path["segments"][0]
            path["label"] = ((ax + bx) / 2, ay + (-RING_LABEL if e["out"] else RING_LABEL))
            placed.append((*path["label"], label_half(e["label"]), HALF_H))
            continue
        (ax, ay), (bx, by) = max(path["segments"], key=lambda s: abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))
        path["label"] = ((ax + bx) / 2, (ay + by) / 2)
        if e["label"]:
            half_w, half_h = label_half(e["label"]), HALF_H
            spots = spots_for(path, half_w, half_h)
            if e.get("no"):
                # A No is read at the gate that says it, so its first run comes before any other spot.
                (ax, ay), (bx, by) = path["segments"][0]
                spots = [((ax + bx) / 2, (ay + by) / 2), *spots]
            # On a lane at the chart's left edge it moves right until all of it is on the chart.
            spots = [(max(x, half_w + 6), y) for x, y in spots]
            # It is placed before the others, so none of them takes that spot.
            wanted.append(((not e.get("no"), sum(not on_box(x, y, half_w, half_h) for x, y in spots)), path, spots, half_w, half_h))
    tips = []
    for path, e in zip(paths, edges):
        (ax, ay), (bx, by) = path["segments"][-1]
        long, side = (17, 9) if e["kind"] == "flow" else (12, 6)
        tips.append((bx, by, bx - long * ((bx > ax) - (bx < ax)), by - long * ((by > ay) - (by < ay)), side))
    for _, path, spots, half_w, half_h in sorted(wanted, key=lambda w: w[0]):
        # The heads of all the arrows, wider than their lines, which no label may cover.
        heads = [((x1 + x2) / 2, (y1 + y2) / 2, abs(x2 - x1) / 2 + side, abs(y2 - y1) / 2 + side) for x1, y1, x2, y2, side in tips]
        others = [(min(ax, bx) - wide, max(ax, bx) + wide, min(ay, by) - wide, max(ay, by) + wide) for other, wide in ((o, o["wall"]) for o in paths) if other is not path for (ax, ay), (bx, by) in other["segments"]]

        def on_arrow(x, y):
            return any(abs(x - hx) < half_w + hw and abs(y - hy) < half_h + hh for hx, hy, hw, hh in heads) or any(x - half_w - 2 < right and x + half_w + 2 > left and y - half_h - 2 < low and y + half_h + 2 > high for left, right, high, low in others)

        def whole(x, y, least=None):
            """Whether the arrow still shows its head, its start and every turn with the label there, or at `least` that much of each."""
            for k, ((ax, ay), (bx, by)) in enumerate(path["segments"]):
                if not meets(((ax, ay), (bx, by)), x, y, half_w, half_h):
                    continue
                level, last = abs(ay - by) < 0.1, k == len(path["segments"]) - 1
                at, half, a, b = (x, half_w, ax, bx) if level else (y, half_h, ay, by)
                # A pipe needs more of its start in sight than a line, or it looks cut there.
                if least is not None:
                    # Only on the line itself: beside it, the label would cut into a corner.
                    other, line = (y, ay) if level else (x, ax)
                    if last or abs(other - line) > 0.1 or min(abs(at - a), abs(at - b)) < half + least:
                        return False
                    continue
                if abs(at - a) < half + 7 + 2 * path["wall"] or abs(at - b) < half + (HEAD - 10 if last else 10) + 2 * path["wall"]:
                    return False
            return True

        def clear(x, y):
            return not on_box(x, y, half_w, half_h) and all(
                abs(x - px) > half_w + pw or abs(y - py) >= half_h + ph for px, py, pw, ph in placed)
        def overlap(x, y):
            # Covering another label hides words, so it costs far more than covering the edge of a box.
            return round(sum(cut(x, y, half_w, half_h, *other) for other in placed) * 10
                         + sum(cut(x, y, half_w, half_h, cx, cy, w / 2, h / 2) for (cx, cy), (w, h) in box.values()), 3)
        def near(x, y):
            """Whether the label stands off its own arrow and close to another, or right under or over another label."""
            return any(abs(x - px) < half_w + pw and abs(y - py) < half_h + ph + 14 for px, py, pw, ph in placed) or (not any(meets(run, x, y, 1, 1) for run in path["segments"])
                    and any(x - half_w - 10 < right and x + half_w + 10 > left and y - half_h - 10 < low and y + half_h + 10 > high for left, right, high, low in others))
        # A label on another arrow reads as that arrow's, so a spot clear of the other arrows comes first.
        best = (next((spot for spot in spots if clear(*spot) and not on_arrow(*spot) and whole(*spot) and not near(*spot)), None)
                or next((spot for spot in spots if clear(*spot) and not on_arrow(*spot) and whole(*spot)), None)
                or next((spot for spot in spots if clear(*spot) and not on_arrow(*spot) and whole(*spot, 3)), None)
                or next((spot for spot in spots if clear(*spot) and not on_arrow(*spot)), None)
                or next((spot for spot in spots if clear(*spot)), None) or min(spots, key=lambda spot: overlap(*spot)))
        path["label"] = best
        placed.append((*best, half_w, half_h))
