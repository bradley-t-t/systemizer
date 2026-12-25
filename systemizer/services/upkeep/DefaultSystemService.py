"""Puts the systems Systemizer comes with in the owner's register, each once, and says which of them run and on which computer.

`defaults` in the register is {"computer": the id of the one that runs them, <slug>: "on" or "off"}, with
"hours": {<slug>: a number} for one the owner runs at a pace of their own. A default it does not name is new to this register. One it names is never added again, so an entry the owner edited or removed stays as they left it."""
import datetime
import functools
import json
import re
import sys

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeService import rewrite
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import SOURCE, slugs
from systemizer.services.registers.SystemPlaceService import TRUNKS
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.upkeep import UpkeepStateService as state

FIELD, COMPUTER, HOURS = "defaults", "computer", "hours"
USUAL = "usual"
SPACE = re.compile(r"[\s,:]*")


def spans(text, at=0):
    """Where each part of the object or list that starts at `at` stands in the text: {key: (start, end)}, or a list of (start, end)."""
    read, inside = json.JSONDecoder().raw_decode, SPACE.match(text, at).end() + 1
    rows, named = [], text[inside - 1] == "{"
    while text[(start := SPACE.match(text, inside).end())] not in "]}":
        name = None
        if named:
            name, start = read(text, start)
            start = SPACE.match(text, start).end()
        _, inside = read(text, start)
        rows.append((name, (start, inside)))
    return dict(rows) if named else [span for _, span in rows]


def appended(text, name, rows):
    """The register's text with rows, each already text, at the end of one of its lists."""
    start, end = spans(text)[name]
    last = spans(text, start)
    at = last[-1][1] if last else start + 1
    return text[:at] + ("," if last else "") + "\n    " + ",\n    ".join(rows) + (text[at:] if last else "\n  " + text[end - 1:])


def with_map(text, value):
    """The register's text with `defaults` set."""
    said, held = json.dumps(value, ensure_ascii=False), spans(text)
    if FIELD in held:
        return text[:held[FIELD][0]] + said + text[held[FIELD][1]:]
    return re.sub(r"\{", lambda _: f'{{\n  "{FIELD}": {said},', text, count=1)


@functools.lru_cache(maxsize=None)
def shipped():
    """{slug: its entry as text, laid out as it is shipped and dated today}, and the text of the category they sit in."""
    text = SOURCE.read_text(encoding="utf-8")
    entries = {json.loads(text[a:b])["slug"]: text[a:b] for a, b in spans(text, spans(text)["systems"][0])}
    today = datetime.date.today().isoformat()
    dated = {slug: re.sub(r'("checked": ")[^"]*', rf"\g<1>{today}", entry) for slug, entry in entries.items()}
    a, b = spans(text, spans(text)["categories"][0])[0]
    return dated, text[a:b]


def chosen(words, flag):
    """The slugs a flag's words name."""
    names = slugs() if words == "all" else [word for word in (words or "").split(",") if word]
    wrong = [name for name in names if name not in slugs()]
    if wrong:
        sys.exit(f"{flag} names {', '.join(wrong)}. The default systems are {', '.join(slugs())}, or say all.")
    return names


def paces(words):
    """{slug: hours between two runs, or None for the usual pace} from words such as `chart-review=12`."""
    asked = dict(pair.partition("=")[::2] for pair in (words or "").split(",") if pair)
    chosen(",".join(asked), "--hours")
    # The index is looked at each time the timer runs, and publishes only what changed.
    wrong = [f"{slug}={hours}" for slug, hours in asked.items() if slug == "index-sync" or hours != USUAL and not re.fullmatch(r"[1-9]\d{0,3}", hours)]
    if wrong:
        sys.exit(f"--hours cannot take {', '.join(wrong)}. Give whole hours between two runs, such as chart-review=12, or chart-review={USUAL}.")
    return {slug: None if hours == USUAL else int(hours) for slug, hours in asked.items()}


def hours(slug):
    """The owner's own pace for one default, in hours, or None for the usual one."""
    return register.registry().get(FIELD, {}).get(HOURS, {}).get(slug)


def settled(data, turn_on, turn_off, here, pace):
    """(`defaults` as it should be, the slugs whose entry is missing and should be added, lines for the owner)."""
    was, have = data.get(FIELD, {}), {system["slug"] for system in data["systems"]}
    now, add, lines = dict(was), [], []
    for slug in slugs():
        if slug in turn_off:
            now[slug] = "off"
        elif slug in turn_on:
            now[slug] = "on"
            add += [slug] * (slug not in have)
        elif slug not in was:
            # An entry of this name that Systemizer never added is a system of the owner's own.
            now[slug] = "off" if slug in have else "on"
            add += [slug] * (slug not in have)
            if slug in have:
                lines.append(f"{slug}: left off, because you have a system of that name. `systemizer install --with {slug}` runs Systemizer's too")
    if here or COMPUTER not in was:
        now[COMPUTER] = state.computer()
    if pace:
        kept = {slug: own for slug, own in {**was.get(HOURS, {}), **pace}.items() if own}
        now.pop(HOURS, None)
        now.update({HOURS: kept} if kept else {})
    return now, add, lines


def put(turn_on=(), turn_off=(), here=False, pace=None):
    """Brings the register's `defaults` in line and adds the entries that are missing. Returns (the slugs added, lines to print)."""
    path = register.home() / register.NAME
    with store.locked(path):
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
        now, add, lines = settled(data, turn_on, turn_off, here, pace)
        if now == data.get(FIELD) and not add:
            return [], lines
        entries, category = shipped()
        fresh = appended(text, "systems", [entries[slug] for slug in add]) if add else text
        held = {project for _, projects in data["categories"] for project in projects}
        if add and not {json.loads(entries[slug])["project"] for slug in add} <= held:
            fresh = appended(fresh, "categories", [category])
        fresh = with_map(fresh, now)
        faults = malformed(json.loads(fresh))
        if faults:
            sys.exit("\n".join([f"{path} was left as it was, because the default systems do not fit in it:", *faults]))
        rewrite(path, text, fresh)
    register.held.cache_clear()
    return add, lines


def landed_computer():
    """The computer the main branch says the defaults run on, so one that moved them away is heard before this checkout is brought
    up to date. None when it does not say."""
    here = register.home().relative_to(register.repo()).as_posix()
    shown = next((text for text in (register.git_out("show", f"{trunk}:{here}/{register.NAME}") for trunk in TRUNKS) if text), "{}")
    try:
        return json.loads(shown).get(FIELD, {}).get(COMPUTER)
    except (ValueError, AttributeError):
        return None


def running():
    """The defaults this computer runs: switched on, still in the register, and not given to another computer."""
    data, mine = register.registry(), state.whole().get("computer")
    held = data.get(FIELD, {})
    if not mine or held.get(COMPUTER) != mine or (landed_computer() or mine) != mine:
        return []
    have = {system["slug"] for system in data["systems"]}
    return [slug for slug in slugs() if held.get(slug) == "on" and slug in have]
