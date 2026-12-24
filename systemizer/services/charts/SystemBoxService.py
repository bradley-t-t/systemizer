"""The size of every box on a chart, what it holds, where its words and rows sit, and which of the page's switches hide it."""
import functools

from systemizer.services.charts import SystemColorService as colors
from systemizer.services.charts import SystemRingService as rings

CELL_W, CELL_H, PAD, TITLE_H = 326, 176, 28, 46
# Every box is one width, so boxes stand in columns and their words start on one line; only its height follows what it says.
WIDE = 244
# The space inside a box: beside its words, above its first line, and under its last.
SIDE, TOP, FOOT = 16, 14, 14
# The height of the line that names what a box is, of a line of its heading and of a line of the words under it.
TAG_LINE, HEAD_LINE, WORD_LINE = 24, 18, 16.5
# The type every chart is set in: the size of each.
TAG_SIZE, HEAD_SIZE, WORD_SIZE, LABEL_SIZE = 11, 14, 12, 11.5
KEEP_LINE = 24
# The least height of a stock's tank, which stands under its words so its level never runs through them.
TANK, TANK_GAP = 52, 3
# The space inside a missing loop's row, and between two rows.
ROW_SIDE, ROW_GAP = 11, 8
# The height of a notification card, a row with one line of words.
CARD_H = 32
# How wide each letter is as a share of the type's size, a little over what the fonts a chart is set in need.
NARROW, BROAD, WIDEST = set("iljtfrI.,:;'|!()[]- "), set("mwMW@%"), set("ABCDEFGHKLNOPQRSTUVXYZ&0123456789")
# The valve drawn on a flow where feedback loops open or hold it: (width, height) of the space it takes on the line.
VALVE = (34, 32)


def text_width(words, size, bold=False):
    """How wide these words are set at this size, near enough to break lines by, and the same on every computer."""
    each = sum(0.33 if c in NARROW else 0.9 if c in BROAD else 0.68 if c in WIDEST else 0.565 for c in words)
    return round(each * size * (1.05 if bold else 1), 2)


@functools.lru_cache(maxsize=None)
def wrapped(words, room, size, bold=False):
    """The words broken into lines that fit the room. Where the last line would hold one short word, the lines are evened out."""
    def fill(most):
        lines = [""]
        for word in words.split():
            longer = f"{lines[-1]} {word}".strip()
            if lines[-1] and text_width(longer, size, bold) > most:
                lines.append(word)
            else:
                lines[-1] = longer
        return lines
    lines = fill(room)
    if len(lines) > 1 and text_width(lines[-1], size, bold) < room * 0.3:
        for most in range(int(room) - 6, int(room * 0.6), -6):
            tighter = fill(most)
            if len(tighter) > len(lines):
                break
            if text_width(tighter[-1], size, bold) >= room * 0.3:
                return tuple(tighter)
    return tuple(lines)


def said(node, room):
    """(the lines of its heading, the lines of the words under it) in a room this wide."""
    heading, _, words = node["label"].partition("\n")
    return wrapped(heading, room, HEAD_SIZE, True), wrapped(words, room, WORD_SIZE) if words.strip() else ()


def row_lines(loop, width):
    return said(loop, width - 2 * ROW_SIDE)


def row_height(loop, width):
    """The height of a missing loop drawn as a row inside the box it points at, with any row it holds in turn."""
    if loop["kind"] == "card":
        return CARD_H
    heading, words = row_lines(loop, width)
    return (10 + TAG_LINE + HEAD_LINE * len(heading) + WORD_LINE * len(words) + 10
            + sum(row_height(held, width - 16) + ROW_GAP for held in loop["loops"]))


def lines_of(node):
    return said(node, WIDE - 2 * SIDE)


def head_size(node):
    """(width, height) of a box without the rows it holds."""
    heading, words = lines_of(node)
    height = TOP + TAG_LINE + HEAD_LINE * len(heading) + (3 + WORD_LINE * len(words) if words else 0) + FOOT
    if node["kind"] == "stock":
        # The last line of a stock says which way it should go, and its tank is under that.
        height += KEEP_LINE + TANK - FOOT + 8
    return WIDE + rings.TUCK * bool(node.get("docked")), height


def tank_top(node):
    """How far below a stock's top its tank starts."""
    return head_size(node)[1] - TANK


def row_block(node):
    """(width, height, cells) of the rows in a box, one under another in run order. Each cell is (row, dx, dy, width, height)
    from the corner of the block."""
    wide, cells, y = WIDE - 20, [], 0
    for loop in node.get("loops", []):
        tall = row_height(loop, wide)
        cells.append((loop, 0, y, wide, tall))
        y += tall + ROW_GAP
    return (wide, y, cells) if cells else (0, 0, [])


def box_size(node):
    if node["kind"] == "valve":
        return VALVE
    width, height = head_size(node)
    height += row_block(node)[1] + 2 * bool(node.get("loops")) + TANK_GAP * bool(node.get("loops") and node["kind"] == "stock")
    if node["kind"] in colors.GATE:
        # Its words sit between its long top and bottom, with a point out past them at each side.
        width, height = width + 2 * colors.SLANT, max(height, node.get("tall", 0))
    return int(width), int(max(height, node.get("stretch", 0)))


def loop_kinds(loop):
    """The kinds a row answers to on the page's switches, as a box would (KINDS)."""
    return ["system"] * bool(loop["links"]) + [loop["kind"]]


def prune(loops, hide):
    """The rows left once the kinds in `hide` are switched off: a hidden row takes the rows inside it with it."""
    return [dict(loop, loops=prune(loop["loops"], hide)) for loop in loops if not hide & set(loop_kinds(loop))]


def rows_of(node):
    """Every row inside a box, nested ones too: (row, x, top, width, height), from the box's place and size."""
    found = []
    (cx, cy), h = center(node), box_size(node)[1]

    def inside(loop, x, y, width):
        heading, words = row_lines(loop, width)
        y += 10 + TAG_LINE + HEAD_LINE * len(heading) + WORD_LINE * len(words) + ROW_GAP
        for held in loop["loops"]:
            tall = row_height(held, width - 16)
            found.append((held, x + 8, y, width - 16, tall))
            inside(held, x + 8, y, width - 16)
            y += tall + ROW_GAP
    block_w, _, cells = row_block(node)
    for loop, dx, dy, width, height in cells:
        x, y = cx - block_w / 2 + dx, cy - h / 2 + head_size(node)[1] + dy + TANK_GAP * (node["kind"] == "stock")
        found.append((loop, x, y, width, height))
        inside(loop, x, y, width)
    return found


def fold(nodes, edges, roles):
    """Each missing loop whose arrows all point at one box becomes a numbered row in it, and its arrow goes: it does not go
    round, so it has no place beside the box. Rows follow the entry's loop order, the order they would run."""
    order = {name: i for i, name in enumerate(nodes)}
    while True:
        # An arrow that aims at a valve, or a loop that points at more than one box, stays an arrow.
        leaf = next((name for name, node in nodes.items() if node["kind"] == "miss"
                     and not any(e["to"] == name for e in edges)
                     and len({e["to"] for e in edges if e["from"] == name}) == 1
                     and all(e["kind"] in ("info", "miss") for e in edges if e["from"] == name)
                     and nodes[next(e["to"] for e in edges if e["from"] == name)]["kind"] != "valve"), None)
        if leaf is None:
            break
        edge = next(e for e in edges if e["from"] == leaf)
        node = nodes.pop(leaf)
        edges.remove(edge)
        held = nodes[edge["to"]].setdefault("loops", [])
        held.append(dict(node, role=roles[leaf], verb=edge["label"], loops=node.get("loops", [])))
        held.sort(key=lambda loop: order[loop["id"]])
    def number(loops):
        for i, loop in enumerate(loops, 1):
            loop["tag"] = f"{colors.BOX.get(loop['role'], 'A Feedback Loop')} · {loop['verb']}"
            if text_width(loop["tag"], TAG_SIZE, True) > WIDE - 20 - 2 * ROW_SIDE - 23 - 22 * bool(loop["links"]):
                # A verb too long to stand beside the tag is the first thing the row says instead.
                heading, _, words = loop["label"].partition("\n")
                loop["tag"], loop["label"] = colors.BOX.get(loop["role"], "A Feedback Loop"), f"{heading}\n{loop['verb']}. {words}".rstrip()
            number(loop["loops"])
    for node in nodes.values():
        number(node.get("loops", []))
    return nodes, edges


def center(node):
    if "x" in node:
        return node["x"], node["y"]
    return PAD + node["c"] * CELL_W + CELL_W / 2, TITLE_H + node["r"] * CELL_H + CELL_H / 2


# What a reader can switch off on the page, by what a box is: another system, a feedback loop, a missing loop or a tool.
KINDS = (("system", "Other Systems", "var(--system)"), ("check", "Feedback Loops", "var(--loop)"),
         ("miss", "Missing Loops", "var(--miss)"), ("help", "Tools", "var(--help)"))


def box_kinds(nodes, boxes):
    """Each box's kinds a reader can switch off. A box can be two at once, such as a feedback loop that is another system.
    The stock and the boxes that add to or take from it never switch off, so the main line always reads end to end."""
    found = {}
    for name, node in nodes.items():
        kind, moves = node["kind"], boxes[name] in ("in", "out")
        if kind in colors.GATE:
            # A gate stands on the main line, so no switch hides it.
            found[name] = []
            continue
        found[name] = (["system"] * (bool(node["links"]) and boxes[name] not in ("stock", "in", "out", "miss"))
                       + [kind] * (kind in ("check", "miss") and not moves) + ["help"] * (boxes[name] == "help"))
    return found


def ring_boxes(nodes):
    """The room each loop beside a box takes between the two, by a name of its own."""
    return {f"the ring of {name}": rings.ring_box(nodes, name, box_size, head_size) for name, node in nodes.items()
            if node.get("host") and not node.get("docked")}
