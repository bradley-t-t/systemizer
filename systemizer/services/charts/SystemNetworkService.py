"""How the systems connect: the parts of a chart, the links its boxes hold, and the network and its panel drawn from them."""
import collections
import html

from systemizer.services.charts import SystemColorService as colors

WIDTH, LEFT, RIGHT, ROW, GROUP, TOP, BOX, BULGE = 760, 262, 498, 34, 30, 8, 26, 108
# How large the drawing may grow on a wide screen.
GROWS = 1.37
NO_LINES = '<p class="key">No chart names another system yet. When one does, a line joins the two here.</p>'


def linked(node):
    """The slugs a box points to."""
    slugs = node[5] if len(node) > 5 else []
    return [slugs] if isinstance(slugs, str) else slugs


def parts(drawing):
    """The drawing's boxes by id, and its arrows."""
    nodes = {n[0]: {"id": n[0], "label": n[1], "c": n[2], "r": n[3], "kind": n[4] if len(n) > 4 else "part", "links": linked(n)}
             for n in drawing["nodes"]}
    edges = [{"from": e[0], "to": e[1], "label": e[2] if len(e) > 2 else "", "kind": e[3] if len(e) > 3 else "flow"}
             for e in drawing["edges"]]
    # A gate aims at a flow instead of a box, written "from>to", and stands on it: the flow runs through each of its gates in the
    # entry's order, and what a gate turns away goes back to the box it came from. A missing gate stands there and turns nothing away.
    valves = any(">" in e["to"] and nodes[e["from"]]["kind"] not in ("gate", "miss") for e in edges)
    for name in dict.fromkeys(e["to"] for e in edges if ">" in e["to"]):
        a, b = name.split(">")
        held = [e for e in edges if e["to"] == name and nodes[e["from"]]["kind"] in ("gate", "miss")]
        if held and not valves:
            at = next(i for i, e in enumerate(edges) if e["kind"] == "flow" and (e["from"], e["to"]) == (a, b))
            flow, ways, stop, yes = edges[at], [], a, ""
            for e in held:
                ways.append(dict(flow, **{"from": stop, "to": e["from"], "label": yes, "made": True}))
                stop, yes = e["from"], "Yes" if nodes[e["from"]]["kind"] == "gate" else ""
                if nodes[stop]["kind"] == "miss":
                    nodes[stop]["kind"] = "nogate"
            last = f'Yes, {flow["label"][:1].lower()}{flow["label"][1:]}' if yes else flow["label"]
            ways.append(dict(flow, **{"from": stop, "label": last, "made": True}))
            ways += [{"from": e["from"], "to": a, "label": f'No, {e["label"].lower()}', "kind": "info", "no": True, "made": True}
                     for e in held if nodes[e["from"]]["kind"] == "gate"]
            edges[at:at + 1] = ways
            edges = [e for e in edges if e not in held]
            continue
        # Any other loop aimed at a flow is drawn as a valve on it, and `unworded` counts it.
        nodes[name] = {"id": name, "label": "", "c": (nodes[a]["c"] + nodes[b]["c"]) / 2,
                       "r": (nodes[a]["r"] + nodes[b]["r"]) / 2, "kind": "valve", "links": []}
        at = next(i for i, e in enumerate(edges) if e["kind"] == "flow" and (e["from"], e["to"]) == (a, b))
        flow = edges[at]
        edges[at:at + 1] = [dict(flow, to=name, label="", pipe=True), dict(flow, **{"from": name})]
    return nodes, edges


def stock_name(drawing):
    """The heading of the drawing's stock box."""
    return next((node["label"].partition("\n")[0] for node in parts(drawing)[0].values() if node["kind"] == "stock"), "None")


def links(systems):
    """Every (system, other system, box label, role of the box) the charts hold."""
    found = []
    for s in systems:
        nodes, edges = parts(s["now"])
        boxes, _ = colors.roles(nodes, edges)
        # A link is a chart box's sixth item (a slug or a list of slugs); nothing else records a connection.
        found += [(s["slug"], other, node["label"], colors.paint(boxes[name], s.get("keep", "low")))
                  for name, node in nodes.items() for other in node["links"]]
    return found


def pairs(systems):
    """Every pair of linked systems -> the roles of the boxes that link them, in the legend's order."""
    found = collections.defaultdict(set)
    for a, b, _, role in links(systems):
        if a != b:
            found[frozenset((a, b))].add(role)
    return {pair: [role for role in colors.ROLES if role in held] for pair, held in found.items()}


def said(label):
    """A box label on one line: its heading, then the sentences under it."""
    heading, _, rest = label.partition("\n")
    return f"{heading}. {' '.join(rest.split())}".strip()


def connections(systems):
    """slug -> {other slug: [(role, what a chart says about the two)]}, in the order of systems."""
    name = {s["slug"]: s["name"] for s in systems}
    out = {slug: collections.defaultdict(list) for slug in name}
    for a, b, label, role in links(systems):
        if b in name and a != b:
            words = role, f"The {name[a]} chart says: \u201c{said(label)}\u201d"
            out[a][b].append(words)
            out[b][a].append(words)
    return {slug: {other: found[other] for other in name if other in found} for slug, found in out.items()}


def connections_html(slug, systems, found):
    name = {s["slug"]: s["name"] for s in systems}
    if not found[slug]:
        return '<p class="none">No connection to another system was found.</p>'
    # The spans are joined outside the f-string: a quoted string nested inside an f-string of the
    # same quote needs Python 3.12, and this runs on 3.11.
    return '<ul class="conns">' + "".join(
        f'<li><button type="button" data-open="{other}">{html.escape(name[other])}</button>'
        + "".join('<span class="r-%s">%s</span>' % (role, html.escape(line)) for role, line in words)
        + "</li>"
        for other, words in found[slug].items()) + "</ul>"


def box_width(name):
    return int(len(name) * 6.6) + 26


def columns(systems, projects):
    """The projects in order, split into two columns of about the same height."""
    groups = [(p, [s for s in systems if s.get("project") == p]) for p in projects]
    groups = [(p, members) for p, members in groups if members]
    tall = [GROUP + ROW * len(members) for _, members in groups]
    split = min(range(1, len(groups) + 1), key=lambda n: abs(sum(tall[:n]) - sum(tall[n:])))
    return groups[:split], groups[split:]


def network(systems, projects):
    """One SVG of every system, grouped by project, with a line for each linked pair, and the key under it."""
    spots, marks, deepest = {}, [], TOP
    sides = columns(systems, projects)
    joined = pairs(systems)
    # With one project there is no second column, so the drawing holds the first one and the lines beside it, when there are any.
    widest = max((box_width(s["name"]) for s in systems), default=0)
    # Without a line to meet, nothing calls for a straight right edge: the names stand centered in boxes of one width.
    start, across = (0, WIDTH) if sides[1] else (LEFT - widest - 2, widest + (BULGE if joined else 4))
    for left, groups in zip((True, False), sides):
        y = TOP
        for project, members in groups:
            x, anchor = (LEFT, "end") if left else (RIGHT, "start")
            over, anchor = (x, anchor) if joined else (x + (-widest if left else widest) / 2, "middle")
            marks.append(f'<text x="{over:g}" y="{y + 20}" text-anchor="{anchor}" class="ngroup">{html.escape(project)}</text>')
            y += GROUP
            for s in members:
                spots[s["slug"]] = (x, y + ROW / 2, left)
                y += ROW
        deepest = max(deepest, y)
    lines = []
    for (a, b), held in sorted((tuple(sorted(pair)), held) for pair, held in joined.items()):
        if a not in spots or b not in spots:
            continue
        (ax, ay, al), (bx, by, bl) = spots[a], spots[b]
        pull = 100 if al != bl else min(BULGE, 34 + abs(ay - by) * 0.22)
        for i, role in enumerate(held):
            # A pair joined by boxes of two roles gets one strand of each color, side by side.
            side = (i - (len(held) - 1) / 2) * 3
            lines.append(f'<path class="nline r-{role}" data-a="{a}" data-b="{b}" d="M{ax} {ay + side:.1f}C{ax + (pull if al else -pull):.0f} '
                         f'{ay + side:.1f} {bx + (pull if bl else -pull):.0f} {by + side:.1f} {bx} {by + side:.1f}"/>')
    for s in systems:
        if s["slug"] not in spots:
            continue
        x, y, left = spots[s["slug"]]
        wide = box_width(s["name"]) if joined else widest
        edge = x - wide if left else x
        marks.append(f'<g class="node" data-pick="{s["slug"]}" role="button" tabindex="0" aria-pressed="false">'
                     f'<rect x="{edge}" y="{y - BOX / 2:.0f}" width="{wide}" height="{BOX}" rx="13"/>'
                     f'<text x="{edge + wide / 2:.0f}" y="{y + 4:.0f}" text-anchor="middle">{html.escape(s["name"])}</text></g>')
    return (f'<svg id="net" xmlns="http://www.w3.org/2000/svg" viewBox="{start} 0 {across} {deepest + TOP}" role="group" '
            f'aria-label="How the Systems Connect" style="max-width:{across * GROWS:.0f}px;width:100%;height:auto">'
            f'{"".join(lines)}{"".join(marks)}</svg>{colors.legend_html(list(colors.ROLES)) if joined else NO_LINES}')


def _bar(share):
    return f'<span class="nbar"><i style="width:{max(share, 0.04) * 100:.0f}%"></i></span>'


def summary_html(systems, projects):
    """The panel beside the network before a system is picked: the totals, what joins the systems, the busiest ones,
    the project pairs with the most links between them, and the systems no chart links."""
    held = pairs(systems)
    name = {s["slug"]: s["name"] for s in systems}
    project = {s["slug"]: s.get("project", "") for s in systems}
    degree = collections.Counter()
    for pair in held:
        for slug in pair:
            degree[slug] += 1
    alone = [s for s in systems if not degree[s["slug"]]]
    tiles = "".join(f'<div class="nstat"><span class="nv">{n}</span><span class="tl">{label}</span></div>'
                    for label, n in (("Systems", len(systems)), ("Links", len(held)), ("Projects" if len(set(project.values())) != 1 else "Project", len(set(project.values())))))
    roles = collections.Counter(role for kinds in held.values() for role in kinds)
    top = max(roles.values(), default=1)
    kinds = "".join(f'<li class="r-{role}" data-role="{role}"><span class="nk"><i class="dot"></i>{html.escape(colors.ROLES[role][0])}</span>'
                    f'<b>{roles[role]}</b>{_bar(roles[role] / top)}</li>' for role in colors.ROLES if roles[role])
    busy = sorted((s for s in systems if degree[s["slug"]]), key=lambda s: -degree[s["slug"]])[:8]
    most = degree[busy[0]["slug"]] if busy else 1
    hubs = "".join(f'<li><button type="button" data-pick="{s["slug"]}"><span class="nk">{html.escape(s["name"])}</span>'
                   f'<b>{degree[s["slug"]]}</b>{_bar(degree[s["slug"]] / most)}</button></li>' for s in busy)
    order = {p: i for i, p in enumerate(projects)}
    across = collections.Counter()
    for pair in held:
        a, b = sorted((project[slug] for slug in pair), key=lambda p: order.get(p, len(order)))
        if a != b:
            across[(a, b)] += 1
    ranked = across.most_common(6)
    widest = ranked[0][1] if ranked else 1
    spans = "".join(f'<li><span class="nk">{html.escape(a)}<i data-lucide="arrow-left-right" class="ico"></i>{html.escape(b)}</span>'
                    f'<b>{n}</b>{_bar(n / widest)}</li>' for (a, b), n in ranked)
    lonely = "".join(f'<button type="button" class="nchip" data-pick="{s["slug"]}">{html.escape(s["name"])}</button>' for s in alone)
    parts_ = [
        '<h2>Pick a System</h2>',
        '<p class="goal">Every line joins two systems that work together. Its color says what the box that joins them does in its chart. '
        'Pick a system to see which ones it touches and how.</p>' if held else
        '<p class="goal">Pick a system to see what it does.</p>',
        f'<div class="nstats">{tiles}</div>',
    ]
    if held:
        parts_ += [f'<section class="nsec"><h3>What Joins Them</h3><ul class="nlist nkinds">{kinds}</ul></section>',
                   f'<section class="nsec"><h3>Most Connected</h3><ul class="nlist nhubs">{hubs}</ul></section>']
    if spans:
        parts_.append(f'<section class="nsec"><h3>Most Links Between Projects</h3><ul class="nlist">{spans}</ul></section>')
    if lonely and held:
        parts_.append(f'<section class="nsec"><h3>Not Linked to Any System</h3><div class="nchips">{lonely}</div></section>')
    return "".join(parts_)
