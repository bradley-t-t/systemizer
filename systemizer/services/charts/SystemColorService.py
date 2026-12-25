"""Each color's one meaning on every chart, and the mark each box wears. Green helps the goal, red works against it, by the
entry's `keep`: kept low, inflows are red and outflows green; kept high, the reverse. Blue is a feedback loop, amber a missing
loop, gray a tool. A box that stands for another system keeps the color of what it does here and wears an arrow in its corner."""
import collections
import html

# meaning: (legend name, color on white, color on black). Each reads as words on its page and on its card (4.5:1), and red and
# green stay at least 20 apart for red-green color-blind readers.
ROLES = {
    "good": ("Helps the Goal", "#0a7d5a", "#3fcf9f"),
    "bad": ("Works Against the Goal", "#be181e", "#ff6172"),
    "loop": ("A Feedback Loop", "#3d53d3", "#93a4ff"),
    "miss": ("A Missing Loop", "#a35a00", "#f2b24d"),
    "help": ("A Tool", "#62656d", "#a5a8b0"),
}
# Another system has no color of its own on a chart. The page takes this one for the lines it draws between systems.
SYSTEM = ("Another System", "#62656d", "#a5a8b0")
# Which way the stock should go decides what is good. The stock itself wears the color of what fills it. A stock that
# should only keep moving, such as leads that should be won or dropped, has both its flows good and a plain gray stock.
KEEP = {"low": {"stock": "bad", "in": "bad", "out": "good"}, "high": {"stock": "good", "in": "good", "out": "bad"},
        "moving": {"stock": "help", "in": "good", "out": "good"}}
KEPT = {"low": "Keep It Low", "high": "Keep It High", "moving": "Keep It Moving"}
# The black and white every chart is drawn on, (on white, on black): the page and every stored chart take it from here.
BASE = {"ink": ("#0a0a0a", "#ededed"), "onink": ("#ffffff", "#0a0a0a"), "text": ("#17181c", "#f0f0f2"),
        "soft": ("#595c65", "#a9acb5"), "film": ("#f1f1f3", "#1b1c1f"), "label": ("#ffffff", "#101113"),
        "box": ("#ffffff", "#1d1e22"), "rim": ("#d9dade", "#3a3c43"), "tint": ("#f1f3fe", "#1f2333")}
# Each box's mark, a Lucide icon (24 by 24, drawn in strokes) inlined so a chart needs no font or script: a check when it
# helps the goal, an x when it works against it, the stock, a feedback loop, a missing loop, a tool and another system.
ICONS = {
    "good": '<path d="M20 6 9 17l-5-5"/>',
    "bad": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "stock": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5V19A9 3 0 0 0 21 19V5"/><path d="M3 12A9 3 0 0 0 21 12"/>',
    "loop": '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
    "miss": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "gate": '<path d="M5 21V5a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v16"/><path d="M2 21h20"/><path d="M15 12v.01"/>',
    "low": '<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>',
    "high": '<path d="M12 19V5"/><path d="m5 12 7-7 7 7"/>',
    "moving": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "help": ('<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3'
             'l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>'),
    "alerts": '<path d="M10.27 21a2 2 0 0 0 3.46 0"/><path d="M3.26 15.33A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.67C19.41 13.96 18 12.5 18 8A6 6 0 0 0 6 8c0 4.5-1.41 5.96-2.74 7.33"/>',
    "approvals": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "ask": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "link": '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
}
# What each box says it is, at its top beside its mark, so a color is never read from the legend alone.
BOX = {"stock": "The Stock", "in": "Adds to the Stock", "out": "Takes From the Stock", "loop": "A Feedback Loop",
       "miss": "A Missing Loop", "help": "A Tool"}
LINK = "Another System"
VALVE = "A Valve That Opens or Holds a Flow"
GATE = {"gate": "A Gate: Only a Yes Goes On", "nogate": "A Missing Gate"}
# How far a gate's two side points stand out past its long top and bottom, where its words sit.
SLANT = 18
LEGEND_ROW, LEGEND_SIZE = 26, 12
# How full the tank of a stock is drawn before anything moves, by the way it should go. The page's animation starts from it.
LEVEL = {"low": 0.25, "high": 0.625, "moving": 0.375}


# A role comes from the arrows and the box kinds, never from an entry, so no chart can color the same thing another way.
def roles(nodes, edges):
    """(role of each box by id, role of each arrow in order). A part is `in` when flow arrows lead from it to the stock,
    `out` when it has any other flow arrow, and `help` when only feedback joins it."""
    back = collections.defaultdict(list)
    for edge in edges:
        if edge["kind"] == "flow":
            back[edge["to"]].append(edge["from"])
    stocks = {name for name, node in nodes.items() if node["kind"] == "stock"}
    toward, queue = set(), list(stocks)
    while queue:
        for name in back[queue.pop()]:
            if name not in toward | stocks:
                toward.add(name)
                queue.append(name)
    flowing = {edge[end] for edge in edges if edge["kind"] == "flow" for end in ("from", "to")}
    # A flow with gates on it still joins the two boxes at its ends.
    onward = {edge["from"]: edge["to"] for edge in edges if edge["kind"] == "flow" and nodes[edge["from"]]["kind"] in GATE}

    def past(name):
        while name in onward:
            name = onward[name]
        return name
    flows = [(edge["from"], past(edge["to"])) for edge in edges if edge["kind"] == "flow" and edge["from"] not in onward]
    beside = {start: "in" for start, end in flows if end in stocks}
    beside.update({end: "out" for start, end in flows if start in stocks})
    fixed = {"stock": "stock", "check": "loop", "gate": "loop", "miss": "miss", "nogate": "miss"}
    # A feedback loop the stock flows straight into or out of moves the stock itself, so it is `in` or `out`, not `loop`.
    boxes = {name: (beside.get(name) if node["kind"] == "check" else None) or fixed.get(node["kind"])
             or ("in" if name in toward else "out" if name in flowing else "help") for name, node in nodes.items()}
    arrows = [{"info": "loop", "miss": "miss"}.get(edge["kind"])
              or ("in" if edge["from"] not in stocks and edge["to"] in toward | stocks else "out") for edge in edges]
    return boxes, arrows


def paint(role, keep="low"):
    """The meaning a box or arrow of this role wears, for a system that keeps its stock `keep`."""
    return KEEP[keep].get(role, role)


def icon(name, x, y, size, hue, weight=2.2):
    """The Lucide icon `name`, `size` across and centered on (x, y), drawn in `hue`."""
    k = size / 24
    return (f'<g transform="translate({x - size / 2:.1f} {y - size / 2:.1f}) scale({k:.3f})" style="fill:none;stroke:{hue};'
            f'stroke-width:{weight};stroke-linecap:round;stroke-linejoin:round">{ICONS[name]}</g>')


def mark(name, x, y, hue, r=9.0, hollow=False):
    """A box's mark centered on (x, y): its icon in white on a disc of its color, or, for what is missing, in a dashed ring."""
    ring = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r - 0.7:.1f}" style="fill:none;stroke:{hue};stroke-width:1.4;stroke-dasharray:3 2.4"/>'
            if hollow else f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" style="fill:{hue}"/>')
    return ring + icon(name, x, y, r * 1.15, hue if hollow else "var(--label)", 2.6)


def corner(x, y, hue="var(--soft)"):
    """The arrow in the corner of a box that stands for another system, its square centered on (x, y)."""
    return (f'<rect x="{x - 8:.1f}" y="{y - 8:.1f}" width="16" height="16" rx="5" style="fill:none;stroke:{hue};stroke-width:1.2"/>'
            + icon("link", x, y, 11, hue, 2.6))


def valve(x, y, hue, edge):
    """A valve on an upright flow, centered on (x, y): two triangles that meet where the checks open or hold it."""
    return (f'<rect x="{x - 15:.1f}" y="{y - 15:.1f}" width="30" height="30" rx="7" style="fill:var(--label)"/>'
            f'<path d="M{x - 11:.1f} {y - 13:.1f}L{x + 11:.1f} {y - 13:.1f}L{x:.1f} {y:.1f}ZM{x - 11:.1f} {y + 13:.1f}L{x + 11:.1f} {y + 13:.1f}'
            f'L{x:.1f} {y:.1f}Z" style="fill:{hue};fill-opacity:.35;stroke:{hue};stroke-width:1.8;stroke-linejoin:round"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" style="fill:{edge}"/>')


def gate(cx, cy, w, h, look, r=7):
    """A gate's six sides, centered on (cx, cy): a long top and bottom and a point at each side, its corners softened."""
    x, y, s = w / 2, h / 2, SLANT
    points = [(-x + s, -y), (x - s, -y), (x, 0), (x - s, y), (-x + s, y), (-x, 0)]
    out = []
    for i, (px, py) in enumerate(points):
        (ax, ay), (bx, by) = points[i - 1], points[(i + 1) % 6]
        before, after = ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5, ((bx - px) ** 2 + (by - py) ** 2) ** 0.5
        out.append(f'{"L" if i else "M"}{cx + px + (ax - px) / before * r:.1f} {cy + py + (ay - py) / before * r:.1f}'
                   f'Q{cx + px:.1f} {cy + py:.1f} {cx + px + (bx - px) / after * r:.1f} {cy + py + (by - py) / after * r:.1f}')
    return f'<path class="hex" d="{"".join(out)}Z" style="{look}"/>'


def css(dark=False):
    return " ".join([f"--{name}: {values[1 if dark else 0]};" for name, values in BASE.items()]
                    + [f"--{role}: {values[2 if dark else 1]};" for role, values in ROLES.items()]
                    + [f"--system: {SYSTEM[2 if dark else 1]};"])


def css_classes():
    return " ".join(f".r-{role} {{ --hue: var(--{role}); }}" for role in ROLES)


def sample(role, x, y, keep):
    """(a small drawing of what one line of the legend names, how wide it is), from x and centered on y."""
    line = lambda hue, dash="": (f'<path d="M{x} {y}L{x + 19} {y}" style="fill:none;stroke:{hue};stroke-width:1.6{dash}"/>'
                                 f'<path d="M{x + 18} {y - 4}L{x + 26} {y}L{x + 18} {y + 4}z" style="fill:{hue}"/>')
    if role in ("good", "bad"):
        hue = f"var(--{role})"
        return (f'<path d="M{x} {y}L{x + 17} {y}" style="fill:none;stroke:{hue};stroke-width:8"/>'
                f'<path d="M{x} {y}L{x + 17} {y}" style="fill:none;stroke:var(--label);stroke-width:5"/>'
                f'<path d="M{x + 16} {y - 7}L{x + 28} {y}L{x + 16} {y + 7}z" style="fill:{hue}"/>'), 28
    if role == "loop":
        return line("var(--loop)"), 26
    if role == "miss":
        return line("var(--miss)", ";stroke-dasharray:4 3"), 26
    if role == "stock":
        hue = f'var(--{KEEP[keep]["stock"]})'
        return (f'<rect x="{x + 1}" y="{y - 8}" width="20" height="16" rx="4" style="fill:var(--box);stroke:{hue};stroke-width:2"/>'
                f'<rect x="{x + 3.5}" y="{y}" width="15" height="5.5" rx="1.5" style="fill:{hue};fill-opacity:.4"/>'), 22
    if role in GATE:
        look = ("fill:var(--tint);stroke:var(--loop);stroke-width:1.6" if role == "gate"
                else "fill:none;stroke:var(--miss);stroke-width:1.6;stroke-dasharray:4 3")
        return f'<path d="M{x + 5} {y - 7}L{x + 21} {y - 7}L{x + 26} {y}L{x + 21} {y + 7}L{x + 5} {y + 7}L{x} {y}z" style="{look}"/>', 26
    if role == "link":
        return corner(x + 9, y), 18
    if role == "valve":
        return (f'<path d="M{x + 3} {y - 6}L{x + 13} {y - 6}L{x + 8} {y}ZM{x + 3} {y + 6}L{x + 13} {y + 6}L{x + 8} {y}Z" '
                f'style="fill:none;stroke:var(--text);stroke-width:1.2;stroke-linejoin:round"/>'), 16
    if role == "thing":
        return f'<circle cx="{x + 6}" cy="{y}" r="4.2" style="fill:var(--text)"/>', 12
    if role == "word":
        return f'<circle cx="{x + 6}" cy="{y}" r="3.6" style="fill:var(--label);stroke:var(--loop);stroke-width:2"/>', 12
    return f'<rect x="{x}" y="{y - 7}" width="22" height="14" rx="4" style="fill:var(--film);stroke:var(--rim);stroke-width:1.2"/>', 22


WORDS = {"link": LINK, "valve": VALVE, **GATE, "thing": "Something Moving Through", "word": "What a Loop Finds or Says"}


def legend(width, pad, shown, stock="", keep="low", items=False):
    """(markup, height) of the legend wrapped to the width, first line centered at y 0. `stock` names the stock and `keep` is
    the way it should go. With `items`, (markup, width) of each one from x 0 instead."""
    out, x, y, each = [], pad, 0, []
    for role in shown:
        words = WORDS.get(role) or (f"The Stock: {stock}" if role == "stock" and stock else "The Stock" if role == "stock" else ROLES[role][0])
        art, broad = sample(role, 0, 0, keep)
        text = (f'<text x="{broad + 8}" y="4.2" style="fill:var(--soft);font-size:{LEGEND_SIZE}px">{html.escape(words)}</text>')
        wide = broad + 8 + round(len(words) * LEGEND_SIZE * 0.56)
        each.append((art + text, wide))
        if x > pad and x + wide > width - pad:
            x, y = pad, y + LEGEND_ROW
        out.append(f'<g transform="translate({x} {y})">{art}{text}</g>')
        x += wide + 22
    return each if items else ("".join(out), y + LEGEND_ROW)


def legend_html(shown, stock="", keep="low"):
    """The legend as a row on the page: each item a small drawing of its own, so the row wraps to the page's width."""
    return '<div class="key">' + "".join(
        f'<svg viewBox="-1 -12 {wide + 4} 24" width="{wide + 4}" height="24">{markup}</svg>'
        for markup, wide in legend(0, 0, shown, stock, keep, items=True)) + "</div>"
