"""Draws one laid-out chart as an SVG with its key."""
import html

from systemizer.services.charts import SystemColorService as colors
from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.charts import SystemRingService as rings
from systemizer.services.charts.SystemBoxService import PAD, TAG_H, TITLE_H, box_size, center, head_size, rows_of, words_at
from systemizer.services.charts.SystemLayoutService import geometry

# The most a tool's ends are rounded: on a tall one a full half circle would cut off its first and last words.
ROUND = 56


def theme(uid):
    """A chart's own colors, on white or on black by the viewer's theme, so it reads the same wherever it is shown."""
    light, dark, own = colors.css(), colors.css(dark=True), f".chart-{uid}"
    return (f"<style>{own} {{ {light} }} @media (prefers-color-scheme: dark) {{ {own} {{ {dark} }} }} "
            f"[data-mode=light] {own} {{ {light} }} "
            f"[data-mode=dark] {own} {{ {dark} }}</style>")


def keyed(nodes, boxes):
    """What a chart's key names: the stock, the five meanings, the valve when the chart has one, another system, and
    another system that adds to the stock or takes from it when the chart has one."""
    moving = [f"link-{role}" for role in ("in", "out") if any(node["links"] and boxes[name] == role for name, node in nodes.items())]
    return ["stock", *colors.ROLES, *[kind for kind in (*colors.GATE, "valve") if any(node["kind"] == kind for node in nodes.values())], "link", *moving]


def ring_mark(node, x, y):
    """A feedback loop's number between its two arrows, so the ring they make is named in its middle."""
    wide = len(node["turn"]) * 5.9 + 32
    return (f'<g><rect x="{x - wide / 2:.1f}" y="{y - 10:.1f}" width="{wide:.1f}" height="20" rx="10" '
            f'style="fill:var(--label);stroke:var(--loop);stroke-width:1.2"/>' + colors.mark("loop", x - wide / 2 + 12, y, "var(--loop)", r=7)
            + f'<text x="{x - wide / 2 + 23:.1f}" y="{y + 3.6:.1f}" style="fill:var(--text);font-size:10px;font-weight:600">{node["turn"]}</text></g>')


def pill_words(node, cx, cy, w, hue, other, first, second):
    """A tool's mark at its round end and its words beside it. A docked one wears its mark where it meets its box."""
    out, icon, lines = [], "link" if other else "help", node["label"].split("\n")
    left, text = cx - w / 2, cx - w / 2 + rings.MARK_ROOM
    if node.get("docked"):
        right = node["side"] == "right"
        joint = left + rings.TUCK if right else left + w - rings.TUCK
        text = left + rings.MARK_ROOM if right else left + rings.END_ROOM
        node["joint"] = (joint, cy, icon, hue)
    else:
        out.append(colors.mark(icon, left + 26, cy, hue, r=13))
    top = cy - (len(lines) * 14 + 13) / 2 + 9
    out.append(f'<text x="{text:.1f}" y="{top:.1f}" style="fill:{second};font-size:10.5px;font-weight:600;letter-spacing:.02em">{html.escape(node["tag"])}</text>')
    for i, line in enumerate(lines):
        style = f"fill:{first};font-size:12px;font-weight:600" if i == 0 else f"fill:{second};font-size:11px"
        out.append(f'<text x="{text:.1f}" y="{top + 14.5 + i * 14:.1f}" style="{style}">{html.escape(line)}</text>')
    return out


def draw(drawing):
    """One SVG for one drawing: black and white, with a hue only where SystemColorService.py gives it a meaning."""
    uid = drawing["slug"].replace("/", "-")
    nodes, edges, width, floor, paths, steps = geometry(drawing)
    boxes, arrows = colors.roles(nodes, edges)
    keep = drawing.get("keep", "low")

    text, soft, label = (f"var(--{k})" for k in ("text", "soft", "label"))
    hues = {role: f"var(--{role})" for role in colors.ROLES}
    key, key_h = colors.legend(width, PAD, hues.get, soft, keyed(nodes, boxes), network.stock_name(drawing), keep)
    # The key is read first, under the title, and the chart starts below it.
    drop = key_h + 6
    height = floor + drop + 14
    font = "font-family:'SF Pro Text',system-ui,-apple-system,'Segoe UI',sans-serif;"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="chart-{uid}" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{html.escape(drawing["title"])}" style="{font}max-width:{width}px;width:100%;height:auto">']
    out.append(theme(uid))
    out.append("<defs>" + "".join(
        f'<marker id="{uid}-{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" style="fill:{fill}"/></marker>'
        for name, fill in hues.items())
        # Every box is a card raised on a soft shadow; the shadow takes its strength from the theme.
        + f'<filter id="{uid}-lift" x="-20%" y="-25%" width="140%" height="170%"><feDropShadow dx="0" dy="3" stdDeviation="5" '
          f'style="flood-color:var(--shade)"/></filter>' + "</defs>")
    out.append(f'<rect width="{width}" height="{height}" style="fill:{label}"/>')
    out.append(f'<text x="{PAD}" y="27" style="fill:{text};font-size:15px;font-weight:700;letter-spacing:-.01em">'
                   f'{html.escape(drawing["title"])}</text>')
    out.append(f'<g transform="translate(0 {TITLE_H + 6})">{key}</g><g transform="translate(0 {drop})">')

    def line_style(kind, hue):
        if kind == "miss":
            return f"fill:none;stroke:{hue};stroke-width:1.3;stroke-dasharray:4 4"
        return f"fill:none;stroke:{hue};stroke-width:{2.4 if kind == 'flow' else 1.6}"

    def corner(x, y, stroke):
        return (f'<path d="M{x:.1f} {y + 7:.1f}L{x + 7:.1f} {y:.1f}M{x + 1.6:.1f} {y:.1f}L{x + 7:.1f} {y:.1f}L{x + 7:.1f} {y + 5.4:.1f}" '
                f'style="fill:none;stroke:{stroke};stroke-width:1.2"/>')

    def row_marks(node):
        """The missing loops drawn as rows inside a box."""
        marks = []
        for loop, x, y, width, rh in rows_of(node):
            meaning = colors.paint(loop["role"], keep)
            hue = hues[meaning]
            # A row sits flat inside its card, tinted with its color; a missing one is a dashed outline.
            if loop["kind"] == "miss":
                look = f"fill:none;stroke:{hue};stroke-width:1.2;stroke-dasharray:4 4"
            elif loop["links"]:
                look, hue = "fill:var(--system);fill-opacity:.09", "var(--system)"
            else:
                look = f"fill:{hue};fill-opacity:.09"
            marks.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{rh:.1f}" rx="11" style="{look}"/>')
            sign = meaning if meaning in ("good", "bad") else "miss" if loop["kind"] == "miss" else "link" if loop["links"] else "loop"
            marks.append(colors.mark(sign, x + 13, y + 12.5, hue, r=7.5, hollow=loop["kind"] == "miss"))
            marks.append(f'<text x="{x + 25:.1f}" y="{y + 16:.1f}" style="fill:{soft};font-size:9.5px;font-weight:600;'
                       f'letter-spacing:.02em">{html.escape(loop["tag"])}</text>')
            if loop["links"] and sign != "link":
                marks.append(corner(x + width - 15, y + 6, "var(--system)"))
            for i, line in enumerate(loop["label"].split("\n")):
                style = f"fill:{text};font-size:11.5px;font-weight:600" if i == 0 else f"fill:{soft};font-size:10.5px"
                marks.append(f'<text x="{x + width / 2:.1f}" y="{y + 34 + i * 13.5:.1f}" text-anchor="middle" style="{style}">'
                           f'{html.escape(line)}</text>')
        return marks

    labels = []
    for edge, role, path in zip(edges, arrows, paths):
        meaning = colors.paint(role, keep)
        # The half of a flow that runs into its valve is pipe, with no head; the half that leaves it carries the arrow.
        head = "" if edge.get("pipe") else f' marker-end="url(#{uid}-{meaning})"'
        out.append(f'<path d="{path["d"]}" style="{line_style(edge["kind"], hues[meaning])}"{head}/>')
        if edge["label"]:
            labels.append((*path["label"], edge["label"]))

    # A docked tool reaches in behind its box, so it is drawn first.
    for node in sorted(nodes.values(), key=lambda n: not n.get("docked")):
        cx, cy = center(node)
        w, h = box_size(node)
        kind = node["kind"]
        meaning = colors.paint(boxes[node["id"]], keep)
        if kind == "valve":
            out.append(colors.valve(cx, cy, hues[meaning], text))
            continue
        hue, first, second = hues[meaning], text, soft
        # A box that is another system wears that color; its mark keeps the meaning of what it does here. One that adds to
        # the stock or takes from it keeps the green or red of that, with the other system's color on a heavier edge.
        other = bool(node["links"]) and kind not in ("stock", "miss")
        moves = other and boxes[node["id"]] in ("in", "out")
        # Every box is a plain card on a soft shadow; its color is in its mark. The stock is ringed in the color of what
        # fills it, a missing loop is edged with a dashed line, and another system that moves the stock is ringed in that
        # system's color.
        look = f"fill:var(--box);filter:url(#{uid}-lift)"
        if kind in colors.GATE:
            look += f";stroke:{hue};stroke-width:2" + ";stroke-dasharray:5 4" * (kind == "nogate")
        elif kind == "stock":
            look += f";stroke:{hue};stroke-width:2.6"
        elif kind == "miss":
            look += f";stroke:{hue};stroke-width:1.4;stroke-dasharray:4 4"
        elif moves:
            look += ";stroke:var(--system);stroke-width:2.4"
        elif node.get("pill"):
            look += ";stroke:var(--help);stroke-width:1.4"
        if other and not moves:
            hue = "var(--system)"
        out.append(colors.gate(cx, cy, w, h, look) if kind in colors.GATE else
                   f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" rx="{min(h / 2, head_size(node)[1] / 2 + 6, ROUND):.1f}" style="{look}"/>' if node.get("pill") else
                   f'<rect x="{cx - w / 2:.1f}" y="{cy - h / 2:.1f}" width="{w}" height="{h}" rx="14" style="{look}"/>')
        if kind in colors.GATE:
            # The words keep to the width of its long sides.
            w -= 2 * colors.SLANT
        if node.get("pill"):
            words = pill_words(node, cx, cy - h / 2 + words_at(node), w, hue, other, first, second)
            out += words
            out += row_marks(node)
            continue
        # The box names what it is beside its mark: a check when it helps the goal, an x when it works against it, else
        # the icon of its kind, as on the key. Another system that does neither carries the arrow of a link.
        mx, my = cx - w / 2 + 18, cy - h / 2 + 15
        flows = kind != "stock" and meaning in ("good", "bad")
        icon = ("gate" if kind in colors.GATE else meaning if flows else "stock" if kind == "stock" else "link" if other
                else "miss" if kind == "miss" else "help" if boxes[node["id"]] == "help" else "loop")
        out.append(colors.mark(icon, mx, my, hue, hollow=kind in ("miss", "nogate")))
        tag = html.escape(node["tag"])
        out.append(f'<text x="{cx - w / 2 + 32:.1f}" y="{cy - h / 2 + 18.6:.1f}" style="fill:{second};font-size:10.5px;font-weight:600;'
                   f'letter-spacing:.02em">{tag}</text>')
        if node["links"] and icon != "link":
            out.append(corner(cx + w / 2 - 16, cy - h / 2 + 7, "var(--system)" if other else first))
        lines = node["label"].split("\n")
        hy = cy - h / 2 + words_at(node)
        top = hy - (len(lines) - 1) * 7.5 + 4 + TAG_H / 2
        for i, line in enumerate(lines):
            style = f"fill:{first};font-size:12px;font-weight:600" if i == 0 else f"fill:{second};font-size:11px"
            out.append(f'<text x="{cx:.1f}" y="{top + i * 15:.1f}" text-anchor="middle" style="{style}">{html.escape(line)}</text>')
        if node.get("host"):
            out.append(ring_mark(node, cx - w / 2 - nodes[node["host"]]["gap"] / 2, cy - h / 2 + head_size(node)[1] / 2))
        out += row_marks(node)

    for node in nodes.values():
        # The mark where a docked tool meets its box lies over both.
        if node.get("joint"):
            x, y, icon, hue = node["joint"]
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="12" style="fill:var(--label);stroke:var(--help);stroke-width:1.4"/>' + colors.mark(icon, x, y, hue, r=11))

    for lx, ly, words in labels:
        w = len(words) * 5.7 + 12
        out.append(f'<rect x="{lx - w / 2:.1f}" y="{ly - 9:.1f}" width="{w:.1f}" height="17" rx="8.5" style="fill:{label}"/>')
        out.append(f'<text x="{lx:.1f}" y="{ly + 3.5:.1f}" text-anchor="middle" style="fill:{text};font-size:10.5px">{html.escape(words)}</text>')

    out.append("</g></svg>")
    return "\n".join(out)
