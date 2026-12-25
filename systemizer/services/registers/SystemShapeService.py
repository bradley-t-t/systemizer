"""Finds the parts of a register that no chart can be drawn from, before anything reads it, and names the entry each is in."""
import datetime
import re

from systemizer.services.charts import SystemColorService as colors

BOX_KINDS = ("part", "stock", "check", "gate", "miss")
ARROW_KINDS = ("flow", "info", "miss")
# The pages a notification card may lead to.
CARD_PAGES = ("alerts", "approvals")
# What an approval gate on all of a system stands on, where one on a part names its box.
WHOLE = "system"
# A slug names the system's drawing file and its place on the page, where two charts of all the systems have these.
SLUG, TAKEN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*"), ("overview", "network")
# What an entry may say about its system's result.
RESULT = ("shows", "read", "look")
# The furthest column or row a box may stand in.
FURTHEST = 50


def words(value):
    return isinstance(value, str) and bool(value.strip())


def texts(value):
    return isinstance(value, list) and all(isinstance(one, str) for one in value)


def pairs(value, second):
    return isinstance(value, list) and all(isinstance(one, list) and len(one) == 2 and words(one[0]) and second(one[1]) for one in value)


def box_faults(node):
    """Why one box is not `[id, label, column, row, kind, link]`, one line each."""
    if not isinstance(node, list) or not 4 <= len(node) <= 6 or not words(node[0]) or not words(node[1]):
        return [f"box {node} is not [id, label, column, row, kind, link]"]
    kind, link = [*node[4:], *("part", "")[len(node) - 4:]]
    found = [f'box id "{node[0]}" holds a ">"'] * (">" in node[0])
    found += [f"box {node[0]} has a column or a row that is not a whole number from 0 to {FURTHEST}"] * any(type(at) is not int or not 0 <= at <= FURTHEST for at in node[2:4])
    found += [f'box {node[0]} is of kind "{kind}", not one of {", ".join(BOX_KINDS)}'] * (kind not in BOX_KINDS)
    found += [f"box {node[0]} has a link that is not a slug or a list of slugs"] * (not (isinstance(link, str) or texts(link)))
    return found


def arrow_faults(edge, ids, flows):
    """Why one arrow is not `[from, to, label, kind]` between things the chart holds, one line each."""
    if not texts(edge) or not 2 <= len(edge) <= 4:
        return [f"arrow {edge} is not [from, to, label, kind]"]
    start, end = edge[:2]
    kind = edge[3] if len(edge) > 3 else "flow"
    found = [f'arrow {start} to {end} is of kind "{kind}", not one of {", ".join(ARROW_KINDS)}'] * (kind not in ARROW_KINDS)
    found += [f"arrow {start} to {end} starts at {start}, which is no box"] * (start not in ids)
    if ">" in end:
        found += [f"arrow {start} to {end} points at a flow the chart does not have"] * (end not in flows)
    elif end not in ids:
        found.append(f"arrow {start} to {end} ends at {end}, which is no box")
    return found


def card_faults(cards, nodes):
    """Why a chart's notification cards are not [page, box] pairs, one card at most for each page, one line each."""
    if not pairs(cards, words):
        return ["has `cards` that are not a list of [page, box]"]
    kinds = {node[0]: node[4] if len(node) > 4 else "part" for node in nodes}
    found = [f'has a card for "{page}", not one of {", ".join(CARD_PAGES)}' for page, _ in cards if page not in CARD_PAGES]
    found += [f"has two {page} cards" for page in CARD_PAGES if [card[0] for card in cards].count(page) > 1]
    found += [f"has a card on {box}, which is no box" for _, box in cards if box not in kinds]
    return found + [f"has a card on {box}, a missing loop, which raises nothing" for _, box in cards if kinds.get(box) == "miss"]


def gate_faults(gates, drawing):
    """Why a system's approval gates are not [box id or `system`, the owner's words] pairs, one line each."""
    if not pairs(gates, words):
        return ["has an `ask_first` that is not a list of [box id or \"system\", the owner's words]"]
    on = [gate[0] for gate in gates]
    kinds = {} if drawing_faults(drawing) else {node[0]: node[4] if len(node) > 4 else "part" for node in drawing["nodes"]}
    found = [f"has an approval gate on {box}, which is no box" for box in on if kinds and box != WHOLE and box not in kinds]
    found += [f"has an approval gate on {box}, a missing loop, which has nothing to change yet" for box in on if kinds.get(box) == "miss"]
    return found + [f"has two approval gates on {box}" for box in sorted(set(on)) if on.count(box) > 1]


def drawing_faults(drawing):
    if not isinstance(drawing, dict) or not all(isinstance(drawing.get(part), list) for part in ("nodes", "edges")) or not drawing["nodes"]:
        return ["has no list of `nodes` and list of `edges`"]
    found = [line for node in drawing["nodes"] for line in box_faults(node)]
    if found:
        return found
    ids = [node[0] for node in drawing["nodes"]]
    found = [f"has two boxes with the id {name}" for name in sorted({name for name in ids if ids.count(name) > 1})]
    flows = {f"{e[0]}>{e[1]}" for e in drawing["edges"] if texts(e) and len(e) > 1 and ">" not in e[1] and (len(e) in (2, 3) or len(e) == 4 and e[3] == "flow")}
    found += card_faults(drawing.get("cards", []), drawing["nodes"])
    return found + [line for edge in drawing["edges"] for line in arrow_faults(edge, ids, flows)]


def is_moment(until):
    try:
        return isinstance(until, str) and bool(datetime.datetime.fromisoformat(until))
    except ValueError:
        return False


def prior_faults(prior):
    if not isinstance(prior, dict):
        return ["prior is not an object"]
    found = [f"prior has an `until` that is not a date: {prior.get('until')}"] * (not is_moment(prior.get("until")))
    found += [f"prior {prior.get('until')} has no `why`"] * (not words(prior.get("why")))
    return found + [f"prior {prior.get('until')} {line}" for line in drawing_faults(prior)]


def chart_faults(entry, fields):
    """What every chart's entry needs, the overview's included."""
    found = [f"has no `{field}`" for field in fields if not words(entry.get(field))]
    keep = entry.get("keep")
    return found + [f'has a `keep` of "{keep}", not one of {", ".join(colors.KEEP)}' if keep else "has no `keep`"] * (keep not in tuple(colors.KEEP))


def result_faults(result):
    """Why a system's `result` does not say what its right result is, one line each."""
    if not isinstance(result, dict) or set(result) - set(RESULT):
        return ['has a `result` that is not {"shows": what a person sees when it is right, "read": where to look, "look": a command that judges it}']
    return [f"has a `result` whose `{name}` is not words" for name, value in result.items() if not words(value)]


def system_faults(system):
    found = chart_faults(system, ("slug", "name", "project", "goal", "stock"))
    slug = system.get("slug")
    if words(slug) and (slug in TAKEN or not SLUG.fullmatch(slug)):
        found.append(f"has the slug {slug}, which the index page uses" if slug in TAKEN else "has a slug that is not lowercase words joined by hyphens")
    found += ["has no list of `files`"] * (not texts(system.get("files")))
    found += ["has an `apart` that is not a list of [slug, why]"] * (not pairs(system.get("apart", []), words))
    found += [f"now {line}" for line in drawing_faults(system.get("now"))]
    found += gate_faults(system.get("ask_first", []), system.get("now"))
    found += result_faults(system.get("result", {}))
    priors = system.get("prior", [])
    return found + ([line for prior in priors for line in prior_faults(prior)] if isinstance(priors, list) else ["has a `prior` that is not a list"])


def malformed(data):
    """Everything in the register that no command can work from, as one line each."""
    if not isinstance(data, dict) or not isinstance(data.get("systems"), list):
        return ["the register has no list of `systems`"]
    found = [] if pairs(data.get("categories"), texts) else ["the register's `categories` is not a list of [category, [projects]]"]
    found += ["the register's `private` is not the path of a folder"] * ("private" in data and not words(data["private"]))
    found += ["the register's `notices` is not the path of a folder"] * ("notices" in data and not words(data["notices"]))
    found += ["the register's `index` is not the https link of an artifact"] * (
        "index" in data and not (words(data["index"]) and data["index"].startswith("https://")))
    found += [f'the register\'s `streamline` is "{data.get("streamline")}", not "on" or "off"'] * (data.get("streamline", "on") not in ("on", "off"))
    found += ["the register's `kept` is not the path of a folder"] * ("kept" in data and not words(data["kept"]))
    found += ["the register's `repositories` is not {name: [folders]}"] * (
        "repositories" in data and not (isinstance(data["repositories"], dict) and all(texts(folders) for folders in data["repositories"].values())))
    pace = lambda held: isinstance(held, dict) and all(type(hours) is int and hours > 0 for hours in held.values())
    found += ["the register's `defaults` is not {\"computer\": id, <slug>: \"on\" or \"off\", \"hours\": {<slug>: whole hours}}"] * ("defaults" in data and not (
        isinstance(data["defaults"], dict) and all(
            words(value) if name == "computer" else pace(value) if name == "hours" else value in ("on", "off") for name, value in data["defaults"].items())))
    labels = data.get("labels", {})
    found += ["the register's `labels` is not {heading: [the label into it, the label back]}"] * (
        not isinstance(labels, dict) or not all(texts(pair) and len(pair) == 2 for pair in labels.values()))
    slugs = []
    for at, system in enumerate(data["systems"], 1):
        if not isinstance(system, dict):
            found.append(f"system {at} is not an object")
            continue
        slugs.append(system.get("slug"))
        found += [f"{system.get('slug') or f'system {at}'} {line}" for line in system_faults(system)]
    found += [f"{slug} is the slug of two systems" for slug in sorted({slug for slug in slugs if words(slug) and slugs.count(slug) > 1})]
    overview = data.get("overview")
    if overview is not None:
        found += ["overview has notification cards, and only a system can raise anything"] * (isinstance(overview, dict) and "cards" in overview)
        found += [f"overview {line}" for line in (chart_faults(overview, ("name", "stock")) + drawing_faults(overview)
                                                   if isinstance(overview, dict) else ["is not an object"])]
    return found
