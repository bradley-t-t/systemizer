"""Gives each box of a chart whose flows branch or meet its column and row: the flow runs down the chart through the stock, what
adds to the stock stands above it or beside it, what takes from it below or beside it, and everything else stands beside what it works with."""
import collections

# What the parts of a place cost: a step across or down for a flow and for feedback, an arrow that has to turn, one with a
# box in its way, and each column and row the chart takes.
FLOW, WORD, TURN, SHUT = 2.2, 1.0, 0.9, 2.6
# (a column's cost, a row's) of each place tried: a chart of even sides, a low one, a narrow one and a narrower one.
SHAPES = ((2.4, 1.6), (1.6, 3.0), (4.0, 0.8), (6.0, 0.4))
# The most columns a chart takes before it is wider than a page.
WIDEST = 4
ROUNDS = 12


def ranks(nodes, edges):
    """How many rows above (negative) or below the stock each box on a flow stands."""
    stock = next(name for name, node in nodes.items() if node["kind"] == "stock")
    out, into = collections.defaultdict(list), collections.defaultdict(list)
    for edge in edges:
        if edge["kind"] == "flow":
            out[edge["from"]].append(edge["to"])
            into[edge["to"]].append(edge["from"])

    def reach(start, ways, sign, at):
        """The longest way from the start, and never back through a box already on it, so a circle ends."""
        todo = [(start, (start,))]
        while todo:
            name, path = todo.pop()
            for near in ways[name]:
                if near not in path and near != stock and abs(at.get(near, 0)) < len(path):
                    at[near] = sign * len(path)
                    todo.append((near, (*path, near)))
        return at
    above = reach(stock, into, -1, {})
    below = reach(stock, out, 1, {})
    # A box in a circle with the stock is on both sides; it stands below, on its way out.
    found = {**above, **below, stock: 0}
    # What only joins the flow past the stock stands one above the box it leads to.
    while True:
        late = next(((name, near) for name in nodes if name not in found for near in out[name] if near in found), None)
        if not late:
            return found
        found[late[0]] = found[late[1]] - 1


def spots(nodes, edges, wide):
    """A few ways to place the boxes, each {box: (column, row)}, for the layout to try (`spot_each`)."""
    found = []
    for shape in SHAPES:
        for middle in (1, 2):
            one = spot_each(nodes, edges, wide, middle, *shape)
            if one not in found:
                found.append(one)
    return found


def spot_each(nodes, edges, wide, middle, column_cost, row_cost):
    """{box: (column, row)}. `wide` says how many more columns a box takes for the loops that stand beside it: (left, right).
    `middle` is the column the first boxes are put in."""
    rank, order = ranks(nodes, edges), {name: i for i, name in enumerate(sorted(nodes, key=lambda n: (nodes[n]["c"], nodes[n]["r"])))}
    names = sorted(nodes, key=lambda n: (rank.get(n, 99), order[n]))
    joined = [(e["from"], e["to"], e["kind"] == "flow") for e in edges]
    # A row for each rank, and between them none: a box off the flow takes any place that is free.
    top = min(rank.values())
    at, taken = {}, {}

    def cells(name, spot):
        left, right = wide[name]
        return [(spot[0] + k, spot[1]) for k in range(-left, right + 1)]

    def fits(name, spot):
        return spot[0] - wide[name][0] >= 0 and spot[1] >= 0 and all(taken.get(cell, name) == name for cell in cells(name, spot))

    def put(name, spot):
        for cell in [cell for cell, held in taken.items() if held == name]:
            del taken[cell]
        at[name] = spot
        for cell in cells(name, spot):
            taken[cell] = name

    def cost():
        total = 0
        for a, b, flow in joined:
            if a not in at or b not in at:
                continue
            (ac, ar), (bc, br) = at[a], at[b]
            each = FLOW if flow else WORD
            total += each * (abs(ac - bc) + abs(ar - br))
            if ac != bc and ar != br:
                total += TURN * each
            elif any(taken.get(cell, a) not in (a, b) for cell in between((ac, ar), (bc, br))):
                total += SHUT * each
            if flow and rank[b] > rank[a] and (br < ar or br == ar and rank[a] and rank[b]):
                # A flow that does not run down reads backwards, but one may run straight across into the stock or out of it.
                total += 40
        columns, rows = {c for c, _ in taken}, {r for _, r in taken}
        broad = max(columns) - min(columns) + 1
        return round(total + column_cost * broad + row_cost * (max(rows) - min(rows) + 1) + 9 * max(0, broad - WIDEST), 4)

    def between(one, two):
        (ac, ar), (bc, br) = one, two
        if ar == br:
            return [(c, ar) for c in range(min(ac, bc) + 1, max(ac, bc))]
        return [(ac, r) for r in range(min(ar, br) + 1, max(ar, br))]
    for name in names:
        row = rank[name] - top if name in rank else 0
        choices = [(c, r) for r in ([row] if name in rank else range(-top + max(rank.values()) + 2)) for c in range(middle + 5) if fits(name, (c, r))]
        best = None
        for spot in choices:
            put(name, spot)
            score = (cost(), abs(spot[0] - middle), spot)
            if best is None or score < best[0]:
                best = (score, spot)
        put(name, best[1])
    # Then each box in turn, and each two, move wherever that makes the chart easier to follow.
    now = cost()
    for _ in range(ROUNDS):
        before = now
        deep, broad = max(r for _, r in taken) + 2, max(c for c, _ in taken) + 2
        for name in names:
            home = at[name]
            for spot in [(c, r) for r in range(deep) for c in range(broad)]:
                if spot != at[name] and fits(name, spot):
                    was = at[name]
                    put(name, spot)
                    new = cost()
                    if new < now:
                        now, home = new, spot
                    else:
                        put(name, was)
        for i, one in enumerate(names):
            for two in names[i + 1:]:
                a, b = at[one], at[two]
                for name in (one, two):
                    for cell in [cell for cell, held in taken.items() if held == name]:
                        del taken[cell]
                if fits(one, b) and (put(one, b) or fits(two, a)):
                    put(two, a)
                    new = cost()
                    if new < now:
                        now = new
                        continue
                for name in (one, two):
                    for cell in [cell for cell, held in taken.items() if held == name]:
                        del taken[cell]
                put(one, a)
                put(two, b)
        if now >= before:
            break
    columns = {c: i for i, c in enumerate(sorted({c for c, _ in at.values()}))}
    rows = {r: i for i, r in enumerate(sorted({r for _, r in at.values()}))}
    return {name: (columns[c], rows[r]) for name, (c, r) in at.items()}
