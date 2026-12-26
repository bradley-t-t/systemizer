"""What an agent may do with the owner's Alerts and Approvals pages: put a notification card on a system, raise an item through
it, read the answer and say it was acted on. Nothing here answers an item. Only the owner does, on the page."""
import contextlib
import datetime
import json
import re

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.registers.SystemWordingService import unplain

# The answers the page always offers beside an alert's own choices, and what it saves for an answer typed in.
NOTHING, OWN_WORDS = "Do Nothing", "In My Own Words"
DECISIONS = ("approved", "declined")
CHOICES, TRIED = 4, 10
# The most items one system may have waiting on one page, so a loop gone wrong cannot bury the rest.
WAITING = 20
# The longest each text may be. A longer one is refused rather than cut.
LIMITS = {"problem": 60, "harm": 140, "needs": 260, "title": 80, "does": 260, "why": 260, "contacts": 140}
CHOICE_LIMITS, TRIED_LIMITS = {"label": 40, "does": 140}, {"route": 60, "tried": 300, "got": 300}


def said(values, name, limit, needed=True):
    text = values.get(name)
    if text is None and not needed:
        return None
    if not isinstance(text, str) or not text.strip():
        raise Refused(f"{name} is missing.")
    text = " ".join(text.split())
    if len(text) > limit:
        raise Refused(f"{name} has {len(text)} characters, over {limit}.")
    fault = unplain(text)
    if fault:
        raise Refused(f"{name} {fault}.")
    return text


def rows(values, name, limits, most):
    given = values.get(name) or []
    if not isinstance(given, list) or len(given) > most or not all(isinstance(row, dict) for row in given):
        raise Refused(f"{name} is not a list of at most {most} objects.")
    return [{key: said(row, key, limit) for key, limit in limits.items()} for row in given]


def link(values):
    url = values.get("url")
    if url is not None and (not isinstance(url, str) or not re.fullmatch(r"https://\S+", url)):
        raise Refused("url must start with https://.")
    return url


def system_of(slug):
    system = next((s for s in load() if s["slug"] == slug), None)
    if not system:
        raise Refused(f"No system in {register.NAME} has the slug {slug}.")
    return system


def cards_of(system):
    """{page: box id} for the notification cards on a system's chart."""
    return {page: box for page, box in system["now"].get("cards", [])}


def with_card(slug, page):
    """The slug, once its system has a card that leads to this page. An approval gate leads to Approvals as a card does."""
    system = system_of(slug)
    if page not in cards_of(system) and not (page == "approvals" and system.get("ask_first")):
        raise Refused(f"{slug} has no {page} card on its chart. Put one on the box that raises the item with install_card, then try again.")
    return slug


def owners(values, page):
    """The system an item is about, and `by`, the one that raised it, when that is another. The one that raised it has the card."""
    slug, by = values.get("system"), values.get("by")
    if by in (None, slug):
        return {"system": with_card(slug, page)}
    return {"system": system_of(slug)["slug"], "by": with_card(by, page)}


def answered(page, item):
    """Whether the owner has answered. An empty answer, or one that is no choice and has no words, is not one."""
    if page == "approvals":
        return item.get("decision") in DECISIONS
    answer = item.get("answer")
    return bool(answer) and (bool(item.get("words")) or answer in [NOTHING] + [c.get("label") for c in item.get("choices") or []])


def waits_here():
    """What the owner has not answered yet of the items kept on this computer, in words. An index of theirs elsewhere shows its own."""
    return [] if store.index() else [str(item.get("problem") or item.get("title")) for page in store.PAGES for item in store.every(page).values()
                                     if not item.get("carried") and not answered(page, item)]


def list_cards(values):
    found = [{"system": s["slug"], "name": s["name"], "cards": cards_of(s)} for s in load()]
    return {"systems": [s for s in found if s["cards"]], "without_a_card": [s["system"] for s in found if not s["cards"]]}


def carded(text, slug, cards):
    """A register's text with these cards on one system's chart and every other character as it was, or None when its layout
    leaves no sure place for them."""
    spelled = json.dumps(cards, ensure_ascii=False)
    start = re.search(r'"slug"\s*:\s*' + re.escape(json.dumps(slug)), text)
    now = re.compile(r'"now"\s*:\s*\{(\s*)').search(text, start.end()) if start else None
    if not now:
        return None
    put = text[:now.end()] + f'"cards": {spelled},{now[1] or " "}' + text[now.end():]
    old = re.compile(r'"cards"\s*:\s*\[(?:\s*\[[^\[\]]*\]\s*,?)*\s*\]').search(text, now.end())
    swapped = text[:old.start()] + f'"cards": {spelled}' + text[old.end():] if old else None
    wanted = json.loads(text)
    next(s for s in wanted["systems"] if s.get("slug") == slug)["now"]["cards"] = cards
    # Whichever edit gives exactly the register meant is the right one: a match inside a prior or another entry does not.
    for tried in filter(None, (swapped, put)):
        try:
            if json.loads(tried, object_pairs_hook=unrepeated) == wanted:
                return tried
        except ValueError:
            continue
    return None


def unrepeated(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key is given twice")
    return found


def rewrite(path, old, new):
    """Puts `new` in a register that still reads `old`. People edit it by hand and take no lock, so one that changed is refused."""
    with open(path, "r+", encoding="utf-8") as file:
        if file.read() != old:
            raise Refused(f"{path} was edited at the same moment, so it was left as it is. Try again.")
        file.seek(0)
        file.write(new)
        file.truncate()
    register.held.cache_clear()


def install_card(values):
    folders = {f.resolve() for f in (register.home(), register.private_home()) if f and (f / register.NAME).is_file()}
    # Two systems folders can share a private one, so every caller locks the registers in the same order.
    paths = [folder / register.NAME for folder in sorted(folders)]
    with contextlib.ExitStack() as locks:
        for path in paths:
            locks.enter_context(store.locked(path))
        register.held.cache_clear()
        return place_card(values, paths)


def place_card(values, paths):
    """Puts the card in the register that holds the system's chart. The caller holds the lock of every path."""
    slug, page, box = values.get("system"), values.get("page"), values.get("box")
    system = system_of(slug)
    if page not in store.PAGES:
        raise Refused(f'page is "{page}", not one of {", ".join(store.PAGES)}.')
    boxes = {n[0]: n[1].partition("\n")[0] for n in system["now"]["nodes"] if len(n) < 5 or n[4] != "miss"}
    if box not in boxes:
        raise Refused(f"{slug} has no box {box} that can hold a card. Its boxes are {', '.join(boxes)}. A missing loop holds none.")
    if cards_of(system).get(page) == box:
        return {"installed": False, "why": "The card is already there."}
    for path in paths:
        text = path.read_text(encoding="utf-8")
        entry = next((s for s in json.loads(text).get("systems", []) if s.get("slug") == slug and box in [n[0] for n in s.get("now", {}).get("nodes", [])]), None)
        if not entry:
            continue
        cards = [card for card in entry["now"].get("cards", []) if card[0] != page] + [[page, box]]
        fresh = carded(text, slug, cards)
        if fresh is None:
            raise Refused(f'{path} is laid out in a way this tool cannot edit safely. Add "cards": {json.dumps(cards)} to the `now` of {slug} by hand.')
        rewrite(path, text, fresh)
        faults = malformed(register.registry())
        if faults:
            # An edit made since is kept, and the card with it: every command names the fault until it is mended.
            with contextlib.suppress(Refused):
                rewrite(path, fresh, text)
            raise Refused("; ".join(faults))
        return {"installed": True, "on": boxes[box], "next": "Run `systemizer build` and `systemizer check`, and commit the register with its charts."}
    raise Refused(f"No register file here holds the chart of {slug}.")


def raiser(item):
    """The system that put the item there, which is also the one that acts on its answer."""
    return item.get("by") or item.get("system")


def put(page, name, item):
    """Saves a new item, or brings an open one up to date without touching when it was first asked."""
    store.file_of(page, name)
    item["asked"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    item = {key: value for key, value in item.items() if value not in (None, [])}
    if store.away():
        path = f"{page}/{name}"
        return {"saved": False, "index": store.away(), "write": {"op": "set", "path": path, "data": item},
                "next": f"The index keeps its own store, so nothing is on it yet. Send `write` with the artifact tool db_write, on the artifact in `index`. "
                        f"If it is refused because {path} exists, read that document. When it has an answer or a decision and no `carried`, act on that "
                        "first. When it has none, send the same data as an `update` without `asked`. Read the document back before you say it was raised."}
    with store.held():
        old = store.read(page, name)
        if old and answered(page, old) and not old.get("carried"):
            raise Refused(f"The owner has answered {name} and nobody has acted on it. Read it with read_answers first.")
        if old and not old.get("carried"):
            item["asked"] = old.get("asked") or item["asked"]
        elif sum(raiser(i) == raiser(item) and not answered(page, i) for i in store.every(page).values()) >= WAITING:
            raise Refused(f"{raiser(item)} already has {WAITING} items waiting on {page}. Withdraw the ones that no longer matter with finish.")
        store.write(page, name, item)
    return {"saved": True, "page": page, "id": name, "asked": item["asked"], "next": "The owner answers on the page. Read it later with read_answers."}


def raise_alert(values):
    choices = rows(values, "choices", CHOICE_LIMITS, CHOICES)
    labels = [choice["label"] for choice in choices]
    if len({*labels, NOTHING, OWN_WORDS}) != len(labels) + 2:
        raise Refused(f'Every choice needs a label of its own, and "{NOTHING}" and "{OWN_WORDS}" are the page\'s.')
    return put("alerts", values.get("id"), {
        **owners(values, "alerts"), **{key: said(values, key, LIMITS[key]) for key in ("problem", "harm", "needs")},
        "choices": choices, "tried": rows(values, "tried", TRIED_LIMITS, TRIED), "url": link(values)})


def ask_approval(values):
    return put("approvals", values.get("id"), {
        **owners(values, "approvals"), **{key: said(values, key, LIMITS[key]) for key in ("title", "does", "why")},
        "contacts": said(values, "contacts", LIMITS["contacts"], needed=False), "url": link(values)})


def read_answers(values):
    only = values.get("system")
    if store.away():
        return {"index": store.away(), "read": list(store.PAGES),
                "next": "The index keeps its own store. List both collections with the artifact tool db_list. An alert is answered when its `answer` is one of "
                        f'its choices or "{NOTHING}", or when it has `words`. An approval is answered when its `decision` is approved or declined. '
                        "Leave out any with `carried`, act on the rest, then call finish for each."}
    found = []
    for page in store.PAGES:
        for name, item in store.every(page).items():
            if answered(page, item) and not item.get("carried") and only in (None, raiser(item)):
                found.append({"page": page, "id": name, "system": item.get("system"), "by": raiser(item), "about": item.get("problem") or item.get("title"),
                              "asked": item.get("asked"), "answer": item.get("answer") or item.get("decision"), "words": item.get("words", "")})
    return {"answers": found}


def finish(values):
    page, name, asked, answer = (values.get(key) for key in ("page", "id", "asked", "answer"))
    store.file_of(page, name)
    today = datetime.date.today().isoformat()
    if store.away():
        path = f"{page}/{name}"
        return {"index": store.away(), "write": {"op": "update", "path": path, "data": {"carried": today}} if answer else {"op": "delete", "path": path},
                "next": "Read the document with the artifact tool db_get. Only when its `asked` is the one you acted on"
                        + (", and its answer is the one you acted on," if answer else " and it has no answer")
                        + " send `write` with db_write, with the version you read as `ifVersion`."}
    with store.held():
        item = store.read(page, name)
        if not item:
            raise Refused(f"No item on {page} has the id {name}.")
        if item.get("carried"):
            return {"finished": True, "why": "It was finished before."}
        if asked != item.get("asked"):
            raise Refused("It was asked again since you read it. Read it with read_answers.")
        given = (item.get("answer") or item.get("decision")) if answered(page, item) else None
        if given != (answer or None):
            raise Refused(f'The owner\'s answer is "{given}". Act on that, then finish with it.' if given else "The owner has not answered it. Leave out `answer` to withdraw it.")
        if not given:
            store.remove(page, name)
            return {"finished": True, "withdrawn": True}
        store.write(page, name, dict(item, carried=today))
        store.prune(page)
    return {"finished": True}


def answer(values):
    """Saves the owner's answer from the page. The page's own server calls this, and the connector does not offer it."""
    page, name = values.get("page"), values.get("id")
    words = values.get("words") or ""
    if not isinstance(words, str) or len(words) > 1000:
        raise Refused("The answer has over 1,000 characters.")
    with store.held():
        item = store.read(page, name)
        if not item or values.get("asked") != item.get("asked"):
            raise Refused("This has changed since the page showed it.")
        if answered(page, item):
            raise Refused("This has an answer already.")
        today = datetime.date.today().isoformat()
        fresh = dict(item, words=words.strip(), **({"answer": values.get("answer"), "answered": today} if page == "alerts"
                                                  else {"decision": values.get("answer"), "decided": today}))
        if not answered(page, fresh):
            raise Refused("That is not one of the answers.")
        store.write(page, name, fresh)
    return {"saved": True}


TEXT, SYSTEM = {"type": "string"}, {"type": "string", "description": "The system's slug in systems.json."}
BY = {"type": "string", "description": "The slug of the system that raises the item, when it is about another one. That system has the card, and both count it. Optional."}
PAGE = {"type": "string", "enum": list(store.PAGES)}
NAME = {"type": "string", "description": "An id that stays the same for the same matter, such as disk-full. Raising it again updates the item instead of adding one."}
URL = {"type": "string", "description": "An https link with more, such as a ticket. Optional."}


def limited(limit, words):
    return {"type": "string", "maxLength": limit, "description": words}


def table(limits, most, words):
    return {"type": "array", "maxItems": most, "description": words, "items": {
        "type": "object", "properties": {key: {"type": "string", "maxLength": limit} for key, limit in limits.items()}, "required": list(limits)}}


def shape(needed, **properties):
    return {"type": "object", "properties": properties, "required": list(needed), "additionalProperties": False}


# name: (what does it, what it is for, what it takes, whether it only reads)
TOOLS = {
    "list_cards": (list_cards, "List the systems that have a notification card, and the ones that do not. Only a system with a card can raise anything.",
                   shape(()), True),
    "install_card": (install_card, "Put a notification card on a box of a system's chart, so the system can raise alerts or ask for approvals. Choose the box that "
                     "raises the item. Edits systems.json.", shape(("system", "page", "box"), system=SYSTEM, page=PAGE, box={"type": "string", "description": "The box's id on the chart."}), False),
    "raise_alert": (raise_alert, "Tell the owner about a problem only they can settle, on the Alerts page. Try every other way first. Not for progress, success or "
                    "anything that needs no answer. Write every field for somebody who has never seen the code, and put it through the humanizer skill first when you have one.",
                    shape(("system", "id", "problem", "harm", "needs"), system=SYSTEM, by=BY, id=NAME, problem=limited(60, "What is wrong, as a headline."),
                          harm=limited(140, "What goes wrong in the real world, and for whom."), needs=limited(260, "The one thing you need from the owner."),
                          choices=table(CHOICE_LIMITS, CHOICES, f'Answers to pick from, the one you recommend first. The page adds "{NOTHING}" and a box for the owner\'s own words.'),
                          tried=table(TRIED_LIMITS, TRIED, "What was tried, and what came of it, each in one plain sentence. `route` is a short name for it, in Title Case."), url=URL), False),
    "ask_approval": (ask_approval, "Ask the owner to approve something before you do it, on the Approvals page. Do not do it until read_answers says approved. Write every field "
                     "for somebody who has never seen the code, and put it through the humanizer skill first when you have one.",
                     shape(("system", "id", "title", "does", "why"), system=SYSTEM, by=BY, id=NAME, title=limited(80, "What you want to do."),
                           does=limited(260, "Exactly what happens on a yes."), why=limited(260, "Why it is worth doing."),
                           contacts=limited(140, "Who it would contact, and how, when it contacts anyone."), url=URL), False),
    "read_answers": (read_answers, "Read what the owner has answered and nobody has acted on yet. Call it at the start of a run.", shape((), system=SYSTEM), True),
    "finish": (finish, "Say that an answer was acted on, or withdraw an item that no longer matters by leaving out `answer`.",
               shape(("page", "id", "asked"), page=PAGE, id=TEXT, asked={"type": "string", "description": "The item's `asked`, as you read it."},
                     answer={"type": "string", "description": "The answer you acted on, exactly as you read it."}), False),
}


def call(name, values, tools=None):
    """One tool's result. Raises Refused when what was sent cannot be taken."""
    does, _, takes, _ = (tools or TOOLS)[name]
    if not isinstance(values, dict):
        raise Refused("The arguments are not an object.")
    unknown = set(values) - set(takes["properties"])
    if unknown:
        raise Refused(f"{name} takes no {', '.join(sorted(unknown))}.")
    missing = [key for key in takes["required"] if values.get(key) in (None, "")]
    if missing:
        raise Refused(f"{name} needs {', '.join(missing)}.")
    return does(values)
