"""Approval gates: `ask_first` on a system, a list of [what is behind the gate, the owner's words]. The first is a box's id, or
`system` for all of it. An agent asks the owner before it changes what is behind one."""
import datetime
import json
import os
import re

from systemizer.services.hints import HintLogService as log
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeService import rewrite, said, system_of, unrepeated
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemChangeService import works_differently
from systemizer.services.registers.SystemLinkService import owned_files
from systemizer.services.registers.SystemShapeService import WHOLE, malformed

FIELD, WORDS_LIMIT = "ask_first", 300
# Set to anything where an agent runs with no owner there to ask, such as a scheduled run.
ALONE = "SYSTEMIZER_ALONE"


def alone():
    return bool(os.environ.get(ALONE))


def gates(system):
    """{what is behind the gate: the owner's words} for one system."""
    return dict(system.get(FIELD, []))


def with_field(text, slug, value):
    """A register's text with one system's gates set to `value`, or taken out when it is empty, and every other character as it
    was. None when its layout leaves no sure place for them."""
    wanted = json.loads(text)
    entry = next(s for s in wanted["systems"] if s.get("slug") == slug)
    entry.pop(FIELD, None)
    if value:
        entry[FIELD] = value
    spelled = f'"{FIELD}": {json.dumps(value, ensure_ascii=False)}'
    tries = []
    for start in re.finditer(r'"slug"\s*:\s*' + re.escape(json.dumps(slug)) + r"\s*,(\s*)", text):
        old = re.compile(rf'"{FIELD}"\s*:\s*').search(text, start.end())
        if old:
            end = json.JSONDecoder().raw_decode(text, old.end())[1]
            after = re.compile(r"\s*,\s*").match(text, end)
            tries.append(text[:old.start()] + (spelled + text[end:] if value else text[after.end() if after else end:]))
            if not value:
                tries.append(text[:old.start()].rstrip().removesuffix(",") + text[end:])
        if value:
            tries.append(text[:start.end()] + f"{spelled},{start[1] or ' '}" + text[start.end():])
    for tried in tries:
        try:
            if json.loads(tried, object_pairs_hook=unrepeated) == wanted:
                return tried
        except ValueError:
            continue
    return None


def set_gates(slug, change):
    """Puts what `change` makes of a system's gates in the register that holds its chart. Returns whether that one is private."""
    paths = [(folder / register.NAME, private) for folder, private in log.folders()]
    # A gate on a public system belongs in the repository, where every pull request meets it.
    for path, private in paths:
        if not any(s.get("slug") == slug and "now" in s for s in json.loads(path.read_text(encoding="utf-8")).get("systems", [])):
            continue
        with store.locked(path):
            text = path.read_text(encoding="utf-8")
            entry = next(s for s in json.loads(text)["systems"] if s.get("slug") == slug)
            value = change([list(row) for row in entry.get(FIELD, [])])
            fresh = with_field(text, slug, value)
            if fresh is None:
                raise Refused(f'{path} is laid out in a way this tool cannot edit safely. Set "{FIELD}": {json.dumps(value)} on {slug} by hand.')
            rewrite(path, text, fresh)
            faults = malformed(register.registry())
            if faults:
                rewrite(path, fresh, text)
                raise Refused("; ".join(faults))
        return private
    raise Refused(f"No register file here holds the chart of {slug}.")


def behind(values):
    system, box = system_of(values.get("system")), values.get("box") or WHOLE
    boxes = [node[0] for node in system["now"]["nodes"]]
    if box != WHOLE and box not in boxes:
        raise Refused(f"{system['slug']} has no box {box}. Its boxes are {', '.join(boxes)}. Leave `box` out for the whole system.")
    return system, box


def add_gate(values):
    system, box = behind(values)
    words = said(values, "words", WORDS_LIMIT)
    set_gates(system["slug"], lambda rows: [row for row in rows if row[0] != box] + [[box, words]])
    return {"gated": True, "system": system["slug"], "behind": box, "next": "Run `systemizer build` and `systemizer check`, and commit the register with its charts."}


def remove_gate(values):
    """Takes a gate off once the owner has said so. A run on its own can never do it."""
    if alone():
        raise Refused("Only the owner can have a gate taken off, and this run has no owner in it. Leave the gate and what is behind it alone.")
    slug, box = values.get("system"), values.get("box") or WHOLE
    system, words = system_of(slug), said(values, "words", WORDS_LIMIT)
    if box not in gates(system):
        raise Refused(f"{slug} has no gate on {box}. Its gates are on {', '.join(gates(system)) or 'nothing'}.")
    private = set_gates(slug, lambda rows: [row for row in rows if row[0] != box])
    with log.writing(private) as data:
        data["released"].append({"system": slug, "box": box, "words": words, "on": datetime.date.today().isoformat()})
    return {"removed": True, "next": "Run `systemizer build` and commit this on its own. A pull request that also changes the system is refused."}


def part(system, box):
    """What a chart says one box does: its kind and its arrows."""
    now = system["now"]
    return ([node[4:5] for node in now["nodes"] if node[0] == box],
            sorted([*e[:2], *e[3:]] for e in now["edges"] if box in (*e[:1], *e[1].split(">"))))


def altered(old, new, touched):
    """What this change does to a system, as {what is behind a gate on it}: every box that works differently, and `system` for any change."""
    if new is None:
        return {WHOLE, *(node[0] for node in old["now"]["nodes"])}
    found = {node[0] for node in old["now"]["nodes"] if part(old, node[0]) != part(new, node[0])}
    return found | {WHOLE} if found or touched or works_differently(old, new) else found


def ungated(base, kept, kept_before, changed):
    """Changes to what is behind an approval gate with no yes of the owner's on record, and gates taken off without one. `changed`
    holds the files the pull request changes."""
    now, lines = {s["slug"]: s for s in register.registry()["systems"]}, []
    gated = [s for s in base["systems"] if gates(s)]
    files = owned_files(gated, sorted(changed)) if gated else {}
    allowed = {slug for name, change in kept["changes"].items() for slug in change["systems"]
               if change.get("yes") and (change.get("state") == "proving" or change != kept_before["changes"].get(name))}
    freed = [(one.get("system"), one.get("box")) for one in kept["released"] if one not in kept_before["released"]]
    for old in gated:
        slug, new = old["slug"], now.get(old["slug"])
        moved = altered(old, new, files[slug])
        for box in gates(old):
            gone = new is not None and box not in gates(new)
            if gone and (slug, box) not in freed:
                lines.append(f"{slug} lost its approval gate on {box} with no word from the owner on record; put it back, or use remove_gate when the owner asks")
            elif gone and moved:
                lines.append(f"{slug} loses its approval gate on {box} and is changed too; take the gate off in a pull request of its own")
            elif box in moved and slug not in allowed:
                lines.append(f"{slug} is changed behind its approval gate on {box} with no yes on record; ask the owner, then record it with start_change")
    return lines
