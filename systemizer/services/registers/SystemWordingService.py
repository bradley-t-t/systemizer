"""The wording rules of the method, as the faults they find in a system's entry."""
import collections
import re

from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import newest_prior

# A system's name is only what it is: no brackets and no slash command.
NAME_NOISE = re.compile(r"[()\[\]{}]|(^|\s)/\w")

SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "off", "on", "or", "the", "to", "with"}


def title_cased(words):
    parts = words.split()
    return all(not part[0].isalpha() or part[0].isupper() or (index and part in SMALL_WORDS)
               for index, part in enumerate(parts))


# An arrow says what the box it leaves does, in the present tense: "Counts", "Opens a ticket", "Is read".
# The arrow of a missing loop says what does not happen: "Not counted", "No ticket", "Never pruned".
MISSING_WORDS = ("Not", "No", "Never")

# One act has one label on every chart.
TICKET_LABEL = "Opens a ticket"
# A label that means opening a ticket: a verb for making one, and the ticket it makes.
OPENS_A_TICKET = re.compile(r"^(Opens|Files|Raises|Mints|Creates|Writes|Adds|Logs|Reports)\b.*\btickets?\b")


def arrow_fault(label, kind, into=None):
    """Why an arrow label breaks the one grammar every chart uses, or None. `into` is the box it points at, whose heading the
    register's `labels` may fix the label for."""
    if not label:
        return "has no label"
    if not label[0].isupper() or any(mark in label for mark in ".?:;!"):
        return "is not a phrase that starts with a capital and has no stop, colon or question mark"
    first = label.split()[0]
    if kind == "miss":
        return None if first in MISSING_WORDS else 'does not say what does not happen, starting "Not", "No" or "Never"'
    if first in MISSING_WORDS or not (first.endswith("s") or first == "Are"):
        return "does not say what the box it leaves does, starting with a verb such as Counts or Is"
    fixed = register.fixed_labels(into["label"]) if into else None
    if fixed and label != fixed[0]:
        return f'into the {into["label"].partition(chr(10))[0]} does not say "{fixed[0]}", the one label for that act'
    if OPENS_A_TICKET.match(label) and label != TICKET_LABEL:
        return f'says a ticket is opened in its own words, not "{TICKET_LABEL}", the one label for that act'
    return None


# What a gate does with a thing it says no to, the only three words its arrow may carry.
GATE_SAYS = ("Refuses", "Sends back", "Holds")


def gate_faults(drawing):
    """Every gate that does not stand on exactly one flow or says no in its own words, and every other loop drawn on a flow."""
    kinds = {n[0]: n[4] if len(n) > 4 else "part" for n in drawing["nodes"]}
    found, on = [], collections.Counter()
    for start, end, label in (e[:3] for e in drawing["edges"]):
        if ">" not in end:
            continue
        on[start] += 1
        if kinds[start] == "gate" and label not in GATE_SAYS:
            found.append(f'gate {start} says "{label}", not one of {", ".join(GATE_SAYS)}')
        elif kinds[start] not in ("gate", "miss"):
            found.append(f"box {start} points at a flow and is not a gate")
    return found + [f"gate {name} stands on {on[name]} flows, not one" for name, kind in kinds.items() if kind == "gate" and on[name] != 1]


# The newest prior's `why` is read as the system's last change, by someone who has not seen the code: what the system now does
# differently, in plain words, and never a description of the chart itself.
NOTE_LIMIT = 200
NOTE_JARGON = re.compile(r"#\d|\b[0-9a-f]{7,40}\b|\bUTC\b|\w\.(py|json|md|sh|tsv|svg|yml|txt)\b", re.I)
NOTE_CHART = re.compile(r"\bbox(es)?\b|\blabels?\b|\bnow says\b|\bno longer says\b|\bis drawn\b|\bredrawn\b", re.I)


def update_note_fault(why):
    """Why an update note is not a short plain-English note, or None."""
    if len(why) > NOTE_LIMIT:
        return f"is {len(why)} characters, over {NOTE_LIMIT}"
    if len(re.findall(r"[.!?](\s|$)", why)) > 2:
        return "is more than two sentences"
    if NOTE_JARGON.search(why):
        return "names a ticket, commit, file or UTC time"
    if NOTE_CHART.search(why):
        return "describes the chart instead of what the system does"
    if not re.search(r"\bbecause\b", why, re.I):
        return 'gives no reason: say what changed, "because" why, "so" what it means'
    if not re.search(r"\bso\b", why, re.I):
        return 'gives no outcome: say what changed, "because" why, "so" what it means'
    return None


# A box says what its part does, never how it has fared so far: a run's history goes stale and does not explain the system.
BOX_LIMIT = 110
HEADING_LIMIT = 60
BOX_SENTENCES = 2
BOX_HISTORY = re.compile(r"(^|[.!?] )(It|That|This|They|None|Nothing|Its \w+|No \w+) (has|have) (not|never|been|\w+ed|caught|held|undone|taken|put|begun)\b|\bso far\b|\b20\d\d-\d\d", re.I)


def box_faults(text):
    """Why the words under a box's heading are more than a reader needs, one line each."""
    words = " ".join(text.split())
    found = [f"has {len(words)} characters under its heading, over {BOX_LIMIT}"] * (len(words) > BOX_LIMIT)
    found += [f"has more than {BOX_SENTENCES} sentences"] * (len(re.findall(r"[.!?](\s|$)", words)) > BOX_SENTENCES)
    found += ["says how it has fared so far instead of what it does"] * bool(BOX_HISTORY.search(words))
    return found


def wording_faults(system):
    """Every name, goal, box and arrow that breaks the wording rules of the method, one line each."""
    slug, found = system["slug"], []
    if not title_cased(system["name"]):
        found.append(f'{slug} name "{system["name"]}" is not in Title Case')
    if NAME_NOISE.search(system["name"]):
        found.append(f'{slug} name "{system["name"]}" carries brackets or a command; a name says what the system is, and its files say how it is run')
    if not system.get("goal", "").endswith("."):
        found.append(f"{slug} goal does not end with a period")
    newest = newest_prior(system)
    if newest and update_note_fault(newest["why"]):
        found.append(f"{slug} update note {update_note_fault(newest['why'])}")
    for which, drawing in [("now", system["now"])] + [(p["until"], p) for p in system.get("prior", [])]:
        nodes, edges = network.parts(drawing)
        for node in nodes.values():
            heading, _, rest = node["label"].partition("\n")
            if not title_cased(heading):
                found.append(f'{slug} {which} box "{heading}" is not in Title Case')
            if len(heading) > HEADING_LIMIT:
                found.append(f'{slug} {which} box "{heading[:HEADING_LIMIT]}" has a heading of {len(heading)} characters, over {HEADING_LIMIT}')
            if rest and not rest.endswith("."):
                found.append(f'{slug} {which} box "{heading}" does not end its sentence with a period')
            if drawing is system["now"] or drawing is newest:
                found += [f'{slug} {which} box "{heading}" {fault}' for fault in box_faults(rest)]
        # A prior is the record of how a chart was; it meets the arrow grammar once it is copied from a `now` that does.
        # The arrows a gate makes on its flow are worded by the drawing, so its own arrow is read from the entry.
        if which == "now":
            found += [f"{slug} now {line}" for line in gate_faults(drawing)]
        for edge in [e for e in edges if not e.get("pipe") and not e.get("made")] if which == "now" else []:
            fault = arrow_fault(edge["label"], edge["kind"], nodes.get(edge["to"]))
            if fault:
                found.append(f'{slug} {which} arrow "{edge["label"]}" from {edge["from"]} to {edge["to"]} {fault}')
    return found


def undefined(system):
    """What keeps a reader from knowing what the system keeps track of, as one line each."""
    nodes, edges = network.parts(system["now"])
    stocks = {name for name, node in nodes.items() if node["kind"] == "stock"}
    found = [f'{system["slug"]} has no sentence that defines its stock'] * (not system.get("stock", "").endswith("."))
    found += [f'{system["slug"]} has {len(stocks)} stocks, not one'] * (len(stocks) != 1)
    for end, words in (("to", "adds to"), ("from", "takes from")):
        if not any(e["kind"] == "flow" and e[end] in stocks for e in edges):
            found.append(f'{system["slug"]} has nothing that {words} its stock')
    return found


# What an owner cannot read at a glance on the Alerts and Approvals pages: (what finds it, what to write instead).
UNPLAIN = (
    (re.compile(r"https?://"), "holds a link. Put it in `url`"),
    (re.compile(r"`|~/|(?<!\w)/\w+/\w|\w/\w+/\w|\b\w+\.(?:py|sh|js|ts|json|md|txt|log|ya?ml|toml|html|css)\b|[a-z]_[a-z]|\w\(\)"), "holds code, a path or a file name. Say what it is in plain words"),
    (re.compile(r"\b\d{4}-\d\d-\d\d|\bUTC\b"), "holds a computer's date or time. Write it as a person would, such as December 18"),
    (re.compile(r"(?<!\w)#\d"), "holds a ticket number. Say what the ticket is about"),
    (re.compile(r"[\u2013\u2014]|\s--\s"), "joins its parts with a dash. Write two sentences"),
)
SENTENCE_WORDS = 30


def unplain(text):
    """Why the owner could not read this at a glance, or None."""
    for found, fault in UNPLAIN:
        if found.search(text):
            return fault
    if any(len(sentence.split()) > SENTENCE_WORDS for sentence in re.split(r"(?<=[.?!])\s", text)):
        return f"has a sentence of over {SENTENCE_WORDS} words. Write shorter ones"
    return None
