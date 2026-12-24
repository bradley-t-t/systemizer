"""Draws one laid-out chart as an SVG, for a stored file or for the page, and the key to it."""
import html

from systemizer.services.charts import SystemColorService as colors
from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.charts import SystemRingService as rings
from systemizer.services.charts.SystemArrowService import TIP
from systemizer.services.charts.SystemBoxService import (HEAD_LINE, HEAD_SIZE, KEEP_LINE, LABEL_SIZE, PAD, ROW_SIDE, SIDE, TAG_LINE, TAG_SIZE, TITLE_H, TOP,
                                                         WORD_LINE, WORD_SIZE, box_kinds, box_size, center, head_size, lines_of, row_lines, rows_of, tank_top)
from systemizer.services.charts.SystemLayoutService import geometry

# What the page cuts off the top of a chart: it heads each chart with the system's name, so the chart does not repeat it.
HEAD = 30
# How round a box's corners are, a row's, and how far the level of a stock stands in from its walls.
ROUND, ROW_ROUND, INSET = 14, 10, 5
# How thick the wall-to-wall of a flow's pipe is and its inside, and a line of feedback.
PIPE, BORE, LINE = 10, 7, 1.6


def theme(uid):
    """A stored chart's own colors, on white or on black by the viewer's theme."""
    light, dark, own = colors.css(), colors.css(dark=True), f".chart-{uid}"
    return (f"<style>{own} {{ {light} }} @media (prefers-color-scheme: dark) {{ {own} {{ {dark} }} }} "
            f"[data-mode=light] {own}, [data-theme=light] {own} {{ {light} }} "
            f"[data-mode=dark] {own}, [data-theme=dark] {own} {{ {dark} }}</style>")


def keyed(drawing):
    """What a chart's key names, and nothing the chart does not have: the stock, each color's meaning, each shape that needs a name."""
    nodes, edges = network.parts(drawing)
    boxes, arrows = colors.roles(nodes, edges)
    worn = {colors.paint(role, drawing.get("keep", "low")) for role in [*(role for name, role in boxes.items() if nodes[name]["kind"] != "stock"), *arrows]}
    some = [kind for kind in (*colors.GATE, "valve") if any(node["kind"] == kind for node in nodes.values())]
    return ["stock", *(role for role in colors.ROLES if role in worn), *some, *(["link"] if any(node["links"] for node in nodes.values()) else [])]


def key_html(drawing):
    """The key to a chart on the page: each item a small drawing of its own, so the row wraps to the page's width. It names
    what moves on the page too, which a still chart does not have."""
    moves = ["thing", "word"] if "loop" in keyed(drawing) else ["thing"]
    items = colors.legend(0, 0, [*keyed(drawing), *moves], network.stock_name(drawing), drawing.get("keep", "low"), items=True)
    return '<div class="key">' + "".join(
        f'<svg viewBox="-1 -12 {wide + 4} 24" width="{wide + 4}" height="24">{markup}</svg>' for markup, wide in items) + "</div>"


def words(x, y, lines, size, step, look):
    """Lines of text from x, the first one's baseline at y."""
    return [f'<text x="{x:.1f}" y="{y + i * step:.1f}" style="font-size:{size}px;{look}">{html.escape(line)}</text>' for i, line in enumerate(lines)]


def arrowheads(uid):
    """One head for each color, in the size of a flow and in that of feedback. Each starts where its line stops."""
    made = []
    for role in colors.ROLES:
        for way, long in TIP.items():
            high = long * (0.8 if way == "flow" else 0.55)
            made.append(f'<marker id="{uid}-{way}-{role}" viewBox="0 {-high:.1f} {long} {2 * high:.1f}" refX="0.6" refY="0" markerWidth="{long}" '
                        f'markerHeight="{2 * high:.1f}" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
                        f'<path d="M0 {-high:.1f}L{long} 0L0 {high:.1f}z" style="fill:var(--{role})"/></marker>')
    return "".join(made)


def tank(cx, top, bottom, w, keep, hue):
    """The tank of a stock and its level, filled as far as LEVEL says. The page's animation raises and lowers it."""
    x, wide, floor, share = cx - w / 2 + INSET, w - 2 * INSET, bottom - INSET, colors.LEVEL[keep]
    tall = (floor - top) * share
    return (f'<rect class="tank" x="{x:.1f}" y="{top:.1f}" width="{wide:.1f}" height="{floor - top:.1f}" rx="{ROUND - INSET}" style="fill:{hue};fill-opacity:.07"/>'
            f'<rect class="level" data-share="{share}" data-low="{floor:.1f}" x="{x:.1f}" y="{floor - tall:.1f}" width="{wide:.1f}" height="{tall:.1f}" '
            f'rx="{min(ROUND - INSET, tall / 2):.1f}" style="fill:{hue};fill-opacity:.3"/>')


def card_marks(card, node, x, y, width, tall, inline):
    """A notification card: a strip in its box that leads to the page it names, where the page counts what waits. An approval
    gate is the same strip with a lock, and leads nowhere."""
    leads = f' data-card="{card["page"]}" role="link" tabindex="0" aria-label="{card["label"]}"' if card["page"] != "ask" else " data-ask"
    held = (f' class="row{" card-row" if card["page"] != "ask" else ""}" data-n="{html.escape(card["id"])}" data-in="{html.escape(node["id"])}"{leads}' if inline else "")
    middle, look = y + tall / 2, "fill:var(--text);font-weight:600"
    return [f'<g{held}><rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{tall:.1f}" rx="{ROW_ROUND}" style="fill:var(--text);fill-opacity:.06"/>',
            colors.icon(card["page"], x + ROW_SIDE + 8, middle, 14, "var(--text)", 2),
            *words(x + ROW_SIDE + 23, middle + 4.2, [card["label"]], WORD_SIZE, 0, look),
            f'<text class="card-n" x="{x + width - ROW_SIDE - 1:.1f}" y="{middle + 4.2:.1f}" text-anchor="end" style="font-size:{WORD_SIZE}px;{look}"></text></g>']


def row_marks(node, drawing, keep, inline):
    """The missing loops drawn as rows inside a box."""
    marks = []
    for loop, x, y, width, tall in rows_of(node):
        if loop["kind"] == "card":
            marks += card_marks(loop, node, x, y, width, tall, inline)
            continue
        meaning = colors.paint(loop["role"], keep)
        hue, missing = f"var(--{meaning})", loop["kind"] == "miss"
        if inline:
            to = loop["links"]
            opens = f' data-{"open" if len(to) == 1 else "pick"}="{to[0] if len(to) == 1 else drawing["slug"]}" role="link" tabindex="0"' if to else ""
            marks.append(f'<g class="row" data-n="{html.escape(loop["id"])}" data-in="{html.escape(node["id"])}" data-kind="{loop["kind"]}"{opens}>')
        look = f"fill:var(--label);stroke:{hue};stroke-width:1.4;stroke-dasharray:5 4" if missing else f"fill:{hue};fill-opacity:.09"
        marks.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{tall:.1f}" rx="{ROW_ROUND}" style="{look}"/>')
        marks.append(colors.mark("miss" if missing else "loop", x + ROW_SIDE + 8, y + 18, hue, r=8, hollow=missing))
        marks += words(x + ROW_SIDE + 23, y + 21.8, [loop["tag"]], TAG_SIZE, 0, f"fill:{hue};font-weight:600")
        if loop["links"]:
            marks.append(colors.corner(x + width - 17, y + 18))
        heading, said = row_lines(loop, width)
        top = y + 10 + TAG_LINE + 10
        marks += words(x + ROW_SIDE, top, heading, HEAD_SIZE - 1, HEAD_LINE, "fill:var(--text);font-weight:600")
        marks += words(x + ROW_SIDE, top + HEAD_LINE * len(heading), said, WORD_SIZE, WORD_LINE, "fill:var(--soft)")
        if inline:
            marks.append("</g>")
    return marks


def look_of(node, role, hue):
    """How the card of a box is drawn. Its shape and its surface say what kind of thing it is: a tank for the stock, a tinted
    card for a feedback loop, a dashed outline for what is missing, a flat gray card for a tool, a plain card for the rest."""
    kind = node["kind"]
    if kind in ("miss", "nogate"):
        return f"fill:var(--label);stroke:{hue};stroke-width:1.6;stroke-dasharray:6 4"
    if kind == "gate":
        return f"fill:var(--tint);stroke:{hue};stroke-width:1.8"
    if kind == "stock":
        return f"fill:var(--box);stroke:{hue};stroke-width:2.4"
    if role == "loop":
        return f"fill:var(--tint);stroke:{hue};stroke-opacity:.45;stroke-width:1.2"
    return f'fill:var(--{"film" if role == "help" else "box"});stroke:var(--rim);stroke-width:1.2'


def box_marks(node, role, keep, inline):
    """One box: its card, what it is beside its mark, its heading and what it does."""
    (cx, cy), (w, h), kind = center(node), box_size(node), node["kind"]
    meaning = colors.paint(role, keep)
    hue, x, y = f"var(--{meaning})", cx - w / 2, cy - h / 2
    look = look_of(node, role, hue)
    out = [colors.gate(cx, cy, w, h, look) if kind in colors.GATE else
           f'<rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" rx="{ROUND}" style="{look}"/>']
    if kind == "stock":
        out.append(tank(cx, y + tank_top(node), y + (head_size(node)[1] if node.get("loops") else h), w, keep, hue))
    left = x + SIDE + (colors.SLANT if kind in colors.GATE else 0)
    right = cx + w / 2 - SIDE - (colors.SLANT if kind in colors.GATE else 0)
    if node.get("docked") and node["side"] == "right":
        left += rings.TUCK
    elif node.get("docked"):
        right -= rings.TUCK
    icon = ("gate" if kind in colors.GATE else "stock" if kind == "stock" else meaning if meaning in ("good", "bad")
            else "miss" if kind == "miss" else "help" if role == "help" else "loop")
    middle = y + TOP + 7
    out.append(colors.mark(icon, left + 9, middle, hue, hollow=kind in ("miss", "nogate")))
    tag = html.escape(node["tag"])
    if inline:
        # The step number sits apart, so the page can renumber the steps when a hidden box leaves the line.
        step, _, rest = node["tag"].rpartition(" · ") if node["tag"].startswith("Step ") else ("", "", node["tag"])
        tag = f'<tspan class="st">{html.escape(step + " · " if step else "")}</tspan>{html.escape(rest)}'
    out.append(f'<text x="{left + 25:.1f}" y="{middle + 3.9:.1f}" style="font-size:{TAG_SIZE}px;fill:{hue};font-weight:600">{tag}</text>')
    if node["links"]:
        out.append(colors.corner(right - 8, middle))
    heading, said = lines_of(node)
    top = y + TOP + TAG_LINE + 13
    out += words(left, top, heading, HEAD_SIZE, HEAD_LINE, "fill:var(--text);font-weight:600")
    out += words(left, top + 2 + HEAD_LINE * len(heading), said, WORD_SIZE, WORD_LINE, "fill:var(--soft)")
    if kind == "stock":
        foot = y + tank_top(node) - KEEP_LINE / 2 - 3
        out.append(colors.icon(keep, left + 6, foot, 13, hue, 2.8))
        out += words(left + 17, foot + 4, [node["keep"]], WORD_SIZE, 0, "fill:var(--text);font-weight:600")
    return out


def draw(drawing, inline=False):
    """One SVG for one drawing, with a hue only where SystemColorService.py gives it a meaning. It is colored from CSS
    variables: a stored chart carries its own, and inline=True takes the page's and leaves its title and its key to the page."""
    uid = drawing["slug"].replace("/", "-")
    nodes, edges, width, floor, paths, _ = geometry(drawing)
    boxes, arrows = colors.roles(nodes, edges)
    kinds, keep = box_kinds(nodes, boxes), drawing.get("keep", "low")

    def marked(names, *more):
        """The class that lets the page fade a box or an arrow of a kind the reader switched off."""
        found = list(more) + [f"t-{k}" for k in dict.fromkeys(k for name in names for k in kinds.get(name, []))]
        return f' class="{" ".join(found)}"' if inline and found else ""
    key, key_h = colors.legend(width, PAD, keyed(drawing), network.stock_name(drawing), keep)
    drop = 0 if inline else 8
    height = floor + drop + 14 + (0 if inline else key_h + 14)
    # On the page a chart is set in the page's own type; a stored chart names its own, since a chat gives it none.
    font = "" if inline else "font-family:Geist,Inter,'SF Pro Text',system-ui,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;"
    own = "" if inline else f' class="chart-{uid}"'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg"{own} viewBox="0 {HEAD * inline} {width} {height - HEAD * inline}" role="img" '
           f'aria-label="{html.escape(drawing["title"])}" style="{font}max-width:{width}px;width:100%;height:auto">']
    if not inline:
        out.append(theme(uid))
    out.append(f"<defs>{arrowheads(uid)}</defs>")
    if inline:
        out.append(f'<g data-head="{HEAD}" data-keep="{keep}">')
    else:
        out.append(f'<rect width="{width}" height="{height}" style="fill:var(--label)"/>')
        out += words(PAD, 34, [drawing["title"]], 19, 0, "fill:var(--text);font-weight:650;letter-spacing:-.01em")
        base = floor + drop + 14
        out.append(f'<path d="M{PAD} {base}L{width - PAD} {base}" style="stroke:var(--rim);stroke-width:1"/>'
                   f'<g transform="translate(0 {base + 24})">{key}</g><g transform="translate(0 {drop})">')

    labels, lines, pipes = [], [], []
    for at, (edge, role, path) in enumerate(zip(edges, arrows, paths)):
        meaning, flow, ends = colors.paint(role, keep), edge["kind"] == "flow", (edge["from"], edge["to"])
        hue = f"var(--{meaning})"
        # The half of a flow that runs into its valve is pipe, with no head; the half that leaves it carries the arrow.
        head = "" if edge.get("pipe") else f' marker-end="url(#{uid}-{"flow" if flow else "info"}-{meaning})"'
        # The page's animation reads which boxes an arrow joins and what goes along it.
        which = (f' data-e="{at}" data-from="{html.escape(ends[0])}" data-to="{html.escape(ends[1])}" data-way="{edge["kind"]}"'
                 + (f' data-no="{html.escape(edge["label"].removeprefix("No, "))}"' if edge.get("no") else "") if inline else "")
        dash = ";stroke-dasharray:5 4" if edge["kind"] == "miss" else ""
        wide = PIPE if flow else LINE
        (pipes if flow else lines).append(f'<path{marked(ends)}{which} d="{path["d"]}" style="fill:none;stroke:{hue};stroke-width:{wide}{dash}"{head}/>')
        if flow:
            # A flow is a pipe that things move through, so it is two lines: its walls, and the space between them.
            bore = f' class="bore" data-e="{at}"' if inline else ""
            pipes.append(f'<path{bore} d="{path["d"]}" style="fill:none;stroke:var(--label);stroke-width:{BORE}"/>')
        if edge["label"]:
            labels.append((*path["label"], edge["label"], ends, at))
    out += lines + pipes

    # A docked tool reaches in behind its box, so it is drawn first.
    for name, node in sorted(nodes.items(), key=lambda item: not item[1].get("docked")):
        which = f' data-n="{html.escape(name)}" data-kind="{node["kind"]}"' if inline else ""
        if node.get("docked"):
            which += f' data-host="{html.escape(node["host"])}"' if inline else ""
        if node["kind"] == "valve":
            drawn = [colors.valve(*center(node), f"var(--{colors.paint(boxes[name], keep)})", "var(--text)")]
        else:
            drawn = box_marks(node, boxes[name], keep, inline)
        if node["links"] and inline:
            # A box for one system opens it; a box for several shows this system's own connections.
            one = len(node["links"]) == 1
            out.append(f'<g{marked([name], "go")}{which} data-{"open" if one else "pick"}="{node["links"][0] if one else drawing["slug"]}" role="link" tabindex="0">')
        elif inline:
            out.append(f'<g{marked([name], "box")}{which}>')
        out += drawn
        if inline:
            out.append("</g>")
        out += row_marks(node, drawing, keep, inline)

    for x, y, said, ends, at in labels:
        w = len(said) * 6.1 + 10
        if inline:
            out.append(f'<g{marked(ends, "lbl")} data-l="{at}">')
        out.append(f'<rect x="{x - w / 2:.1f}" y="{y - 9:.1f}" width="{w:.1f}" height="18" rx="6" style="fill:var(--label)"/>'
                   f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" style="font-size:{LABEL_SIZE}px;fill:var(--text);font-weight:500">{html.escape(said)}</text>')
        if inline:
            out.append("</g>")

    out.append("</g></svg>")
    return "\n".join(out)
