"""Makes every feedback loop go round and says what stands beside what: a loop that joins one box stands beside it with an
arrow each way, and a tool that only serves one box is docked to it. The rest of a chart is laid out around those groups."""
from systemizer.services.charts.SystemArrowService import label_half
from systemizer.services.charts.SystemLabelService import RING_LABEL
from systemizer.services.registers import SystemRegistryService as register

# Space beside the longest label of a loop's two arrows, between two loops, and between two docked tools.
RING_ROOM, LOOP_GAP, DOCK_GAP = 34, 22, 10
# How many loops beside one box part between its two sides.
CROWD = 3
# How far a loop's two arrows stand from the middle of its words.
RING = 13
# How far a docked tool's end reaches in behind its box.
TUCK = 26
# The least room below the loops or tools at a box's side for arrows that reach that side, and what each one takes.
SIDE_ROOM, SIDE_EACH = 28, 20
# What an arrow into a loop says when the entry draws none, by what the loop does to the box.
LEARNS = ("Is read first", "Teaches", "Adds lessons")
RETRIES = ("Retries", "Reruns", "Resumes", "Resends", "Restarts", "Tries again", "Stands in", "Reroutes", "Reopens", "Copies again")


def reaches(edges, start):
    """Every box the arrows lead to from this one, itself too when they come back round."""
    found, todo = set(), [e["to"] for e in edges if e["from"] == start]
    while todo:
        name = todo.pop()
        if name not in found:
            found.add(name)
            todo += [e["to"] for e in edges if e["from"] == name]
    return found


def close(nodes, edges):
    """The arrows, with the one each feedback loop lacks to go round. A loop notices the box it acts on, so an arrow comes to it
    from there; one the entry only leads into, such as a failure door, acts on the box that sets it going."""
    edges = list(edges)
    loops = [name for name, node in nodes.items() if node["kind"] == "check"]
    real = [e for e in edges if e["kind"] != "miss"]

    def add(a, b, label):
        edge = {"from": a, "to": b, "label": label, "kind": "info", "made": True}
        edges.append(edge)
        real.append(edge)

    def source(name, seen=()):
        """The box whose trouble reaches this loop, past any loop that passes it on."""
        for want in (False, True):
            for e in real:
                if e["to"] == name and e["from"] not in seen and (nodes[e["from"]]["kind"] == "check") == want:
                    if not want:
                        return e["from"]
                    acts = [o["to"] for o in real if o["from"] == e["from"] and o["to"] != name and nodes[o["to"]]["kind"] != "check"]
                    return acts[0] if acts else source(e["from"], (*seen, name)) or e["from"]
        return None
    for name in sorted(loops, key=lambda n: any(e["from"] == n for e in real)):
        if name in reaches(real, name):
            continue
        acts = [e for e in real if e["from"] == name]
        if acts:
            first = next((e for e in acts if nodes[e["to"]]["kind"] != "check"), acts[0])
            add(first["to"], name, "Leaves lessons" if first["label"] in LEARNS else "Fails" if first["label"] in RETRIES else "Is checked")
        else:
            start, words = source(name), nodes[name]["label"].replace("\n", " ")
            fixed = register.fixed_labels(words)
            if start:
                add(name, start, fixed[1] if fixed else "Opens a ticket" if "opens a ticket" in words else "Corrects")
    return edges


def attach(nodes, edges, roles):
    """Sets each docked tool's and each lone loop's `host`, and gives back the arrows still drawn: a docked tool's arrow is
    its place, and its label joins the tool's heading. The arrows between a box and a loop beside it are marked `ring`."""
    for name, node in nodes.items():
        node["pill"] = roles[name] == "help" and node["kind"] == "part"
    for name, node in nodes.items():
        joined = [e for e in edges if name in (e["from"], e["to"])]
        if node["pill"] and len(joined) == 1 and joined[0]["from"] == name and joined[0]["kind"] == "info":
            host = nodes[joined[0]["to"]]
            if host["kind"] in ("valve", "gate", "nogate") or host.get("host"):
                continue
            node.update(host=host["id"], docked=True, says=joined[0]["label"])
    docked = {name for name, node in nodes.items() if node.get("docked")}
    edges = [e for e in edges if e["from"] not in docked]
    while True:
        # The loops farthest out first, so one that loops of its own act on can still stand beside its box.
        lone = None
        for name, node in nodes.items():
            if node["kind"] != "check" or node.get("host") or roles[name] != "loop":
                continue
            if sum(n.get("host") == name and not n.get("docked") for n in nodes.values()) >= CROWD:
                # With this many loops of its own it needs both its sides.
                continue
            joined = [e for e in edges if name in (e["from"], e["to"]) and not e.get("ring")]
            others = {e["to"] if e["from"] == name else e["from"] for e in joined}
            out, back = [e for e in joined if e["from"] == name], [e for e in joined if e["to"] == name]
            if len(others) == 1 and len(out) == len(back) == 1 and joined[0]["kind"] == joined[1]["kind"] == "info":
                host = nodes[next(iter(others))]
                # Two loops that only join each other: the one the entry names first is the other's box.
                if host["kind"] in ("valve", "gate", "nogate") or host.get("host"):
                    continue
                if any(nodes[t]["docked"] and nodes[t]["host"] == name for t in docked) and any(n.get("host") == name and not n.get("docked") for n in nodes.values()):
                    continue
                lone = (node, host, out + back)
                break
        if not lone:
            return edges
        node, host, pair = lone
        node["host"] = host["id"]
        for e in pair:
            e.update(ring=True, out=e["to"] == node["id"])


def beside(nodes, name):
    """(the loops, the docked tools) that stand beside this box, in the entry's order."""
    mine = [node for node in nodes.values() if node.get("host") == name]
    return [n for n in mine if not n.get("docked")], [n for n in mine if n.get("docked")]


def parted(node, loops, docks):
    """The loops that stand to the right of a box and to its left. Three or more part between its two sides, so the box is no
    taller than it has to be, unless its left is taken: by docked tools, or by the box it stands beside itself."""
    if node.get("at") == "left":
        # What stands on the left of a box grows on to the left.
        return [], loops
    if len(loops) < CROWD or docks or node.get("host"):
        return loops, []
    return loops[:(len(loops) + 1) // 2], loops[(len(loops) + 1) // 2:]


def measure(nodes, edges, name, box_size, sides=None):
    """(left, width, right, height) of a box with what stands beside it: its own width, and how far the rest reaches past it on
    each side. `sides` counts the arrows that come to its left and right, which pass below what stands there."""
    node, (loops, docks) = nodes[name], beside(nodes, name)
    node.pop("stretch", None)
    (width, height), sides = box_size(node), sides or {}
    node["held"], left, right, tall = [], 0, 0, {"left": 0, "right": 0}
    dock_side = node["at"] if node.get("host") else "left"
    node["dock_side"] = dock_side
    if loops:
        gap = max(label_half(e["label"]) * 2 for e in edges if e.get("ring") and name in (e["from"], e["to"])
                  and nodes[e["to"] if e["from"] == name else e["from"]].get("host") == name) + RING_ROOM
        node["gap"], reach = gap, {"left": 0, "right": 0}
        for side, those in zip(("right", "left"), parted(node, loops, docks)):
            y = 0
            for loop in those:
                loop["at"] = side
                before, w, after, h = measure(nodes, edges, loop["id"], box_size)
                node["held"].append((loop["id"], y, h))
                reach[side], y = max(reach[side], gap + w + (after if side == "right" else before)), y + h + LOOP_GAP
            tall[side] = max(0, y - LOOP_GAP)
        left, right = reach["left"], reach["right"]
    if docks:
        y, reach = 0, 0
        node["docks"] = []
        for tool in docks:
            w, h = box_size(tool)
            node["docks"].append((tool["id"], y, h))
            reach, y = max(reach, w - TUCK), y + h + DOCK_GAP
        tall[dock_side] = y - DOCK_GAP
        left, right = (reach, right) if dock_side == "left" else (left, reach)
    node["stack"] = tall
    # A docked tool shows a little of its box above and below it.
    need = [tall[side] + 12 * bool(docks and side == dock_side) + (SIDE_ROOM + SIDE_EACH * sides[side] if tall[side] and sides.get(side) else 0)
            for side in ("left", "right")]
    if max(need) > height:
        node["stretch"] = height = int(max(need))
    node["below"] = {side: (SIDE_ROOM + SIDE_EACH * sides[side]) if tall[side] and sides.get(side) else 0 for side in ("left", "right")}
    return left, width, right, height


def stand(nodes, name, x, y, box_size):
    """Puts a box's middle at (x, y) and everything beside it where it belongs."""
    node = nodes[name]
    node["x"], node["y"] = x, y
    w, h = box_size(node)
    top = y - h / 2
    start = {side: top + max(0, h - node["below"][side] - node["stack"][side]) / 2 for side in ("left", "right")}
    for loop, dy, tall in node["held"]:
        side, out = nodes[loop]["at"], w / 2 + node["gap"] + box_size(nodes[loop])[0] / 2
        stand(nodes, loop, x + (out if side == "right" else -out), start[side] + dy + tall / 2, box_size)
    side = node["dock_side"]
    for tool, dy, tall in node.get("docks", []) if beside(nodes, name)[1] else []:
        tw, _ = box_size(nodes[tool])
        out = w / 2 + tw / 2 - TUCK
        nodes[tool].update(x=x + (out if side == "right" else -out), y=start[side] + dy + tall / 2, side=side)


def ring_path(nodes, edge, box_size, head_size):
    """The two ends of an arrow between a box and the loop beside it: the one to the loop above, the one back below."""
    out = nodes[edge["to"]].get("host") == edge["from"]
    loop, host = (nodes[edge["to"]], nodes[edge["from"]]) if out else (nodes[edge["from"]], nodes[edge["to"]])
    (lw, lh), (hw, _) = box_size(loop), box_size(host)
    y = loop["y"] - lh / 2 + head_size(loop)[1] / 2 + (-RING if out else RING)
    way = 1 if loop["at"] == "right" else -1
    ends = [(host["x"] + way * (hw / 2 + 3), y), (loop["x"] - way * (lw / 2 + 3), y)]
    return ends if out else ends[::-1]


def ring_box(nodes, loop, box_size, head_size):
    """(middle, size) of the room a loop's two arrows and its number take, which no other arrow or label may cross."""
    node, host = nodes[loop], nodes[nodes[loop]["host"]]
    way = 1 if node["at"] == "right" else -1
    left, right = sorted((host["x"] + way * box_size(host)[0] / 2, node["x"] - way * box_size(node)[0] / 2))
    y = node["y"] - box_size(node)[1] / 2 + head_size(node)[1] / 2
    return ((left + right) / 2, y), (right - left - 8, 2 * (RING + RING_LABEL) + 16)
