"""Keeps proof.json beside the register: for each box and arrow, which lines of which files show that it is true, and when each chart was
last read whole. A script can then tell which boxes a change in a file touches, and only those are read again.

A line is kept as a fingerprint, never as its words: a register others can read may rest on files they may not. What names a private
system or a private file is kept in the private folder's own proof.json."""
import contextlib
import datetime
import hashlib
import json
import os
import re

from systemizer.services.hints.HintLogService import folders
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemChangeService import workings
from systemizer.services.registers.SystemEntryService import load, overview_drawing
from systemizer.services.registers.SystemPlaceService import IN_WORDS
from systemizer.services.proofs.ProofSourceService import texts

NAME, OVERVIEW = "proof.json", "overview"
MISS = "miss"
# A chart that is new or drawn again is read whole this many times, each by another reader.
READINGS = 2
# Two readings less than this apart may be one agent's, so the second does not count. An upkeep's agent is stopped after two hours.
APART = datetime.timedelta(hours=3)
# The fewest letters and digits a line needs to say anything: a lone bracket is in every file, and `LIMIT = 3` in one.
LEAST = 6
SENTENCE = re.compile(r"(?<=[.!?;])\s+")
LETTERS = re.compile(r"[^\W_]")


def mark(words):
    return hashlib.sha256(" ".join(words.split()).encode()).hexdigest()[:12]


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def stamp():
    return now().isoformat(timespec="seconds")


def lately(moment):
    """Whether this was so short a time ago that the same agent may still be at work."""
    try:
        return now() - datetime.datetime.fromisoformat(moment) < APART
    except (TypeError, ValueError):
        return False


def telling(line):
    """The parts of one line that can be known again: each sentence of a line of prose, or a line of code whole. A part too short to stand
    alone stays with the one before it, so a number or a setting at the end of a line is never left unwatched."""
    out, says = [], lambda part: len(LETTERS.findall(part)) >= LEAST
    for part in SENTENCE.split(" ".join(line.split())):
        if out and not (says(out[-1]) and says(part)):
            out[-1] += f" {part}"
        else:
            out.append(part)
    return [part for part in out if says(part)]


def marks(text):
    """{fingerprint: (line number, words)} of all a file says."""
    return {mark(part): (at, part) for at, line in enumerate(text.splitlines(), 1) for part in telling(line)}


def drawn(node):
    return node[4] if len(node) > 4 and node[4] else "part"


def claims(system):
    """{claim: its words} for every box and arrow that needs proof. A box is claimed by its id, an arrow by `from>to`. What is missing has
    no line to show, and neither has a system whose `files` name nothing but words."""
    if all(line.startswith(IN_WORDS) for line in system["files"]):
        return {}
    gone = {node[0] for node in system["now"]["nodes"] if drawn(node) == MISS}
    out = {node[0]: f"{node[1]} ({drawn(node)})" for node in system["now"]["nodes"] if node[0] not in gone}
    for start, end, *rest in system["now"]["edges"]:
        label, kind = [*rest, *("", "flow")[len(rest):]]
        if kind != MISS and not gone & {start, *end.split(">")}:
            said, name = f"{label} ({kind})", f"{start}>{end}"
            out[name] = f"{out[name]}, {said}" if name in out else said
    return out


def charts():
    """Every chart by slug, the overview's too, which is read whole but holds no proof: its boxes stand for other systems."""
    overview = overview_drawing()
    return {system["slug"]: system for system in load()} | ({OVERVIEW: dict(overview, now=overview, files=[])} if overview else {})


def shape(system):
    """One value that changes when a chart is drawn again, and not when a box is only reworded."""
    boxes, flows, keep = workings(system)
    return mark(json.dumps([sorted(map(list, boxes)), sorted(map(list, flows)), keep]))


def fits(data):
    """Whether what a file holds is proof: an object of objects all the way down to the lines."""
    if not isinstance(data, dict):
        return False
    systems = list(data.values())
    if not all(isinstance(one, dict) for one in systems) or not all(isinstance(part, dict) for one in systems for part in (one.get("read", {}), one.get("claims", {}))):
        return False
    held = [claim for one in systems for claim in one.get("claims", {}).values()]
    return all(isinstance(claim, dict) and isinstance(claim.get("words"), str) and isinstance(claim.get("lines", {}), dict) for claim in held)


def read(folder):
    path = folder / NAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        data = None
    if not fits(data):
        raise SystemExit(f"{path} cannot be read as the proof of the charts. Mend it, or put back the one Git holds.")
    return data


def whole():
    """{slug: {"read": the last whole reading, "claims": {claim: its proof}}}, the private part laid over the rest."""
    out = {}
    for folder, _ in folders():
        for slug, held in read(folder).items():
            mine = out.setdefault(slug, {"read": {}, "claims": {}})
            mine["read"] = held.get("read") or mine["read"]
            mine["claims"] = {**mine["claims"], **held.get("claims", {})}
    return out


def shown(data):
    """The file's text with one claim to a line, so two branches that prove different boxes merge."""
    line = lambda value: json.dumps(value, ensure_ascii=False)
    out = []
    for slug, held in sorted(data.items()):
        rows = [f'      {line(name)}: {line(one)}' for name, one in sorted(held.get("claims", {}).items())]
        parts = ([f'    "read": {line(held["read"])}'] if held.get("read") else []) + (['    "claims": {\n' + ",\n".join(rows) + "\n    }"] if rows else [])
        if parts:
            out.append(f"  {line(slug)}: {{\n" + ",\n".join(parts) + "\n  }")
    return "{\n" + ",\n".join(out) + "\n}\n"


@contextlib.contextmanager
def writing(private):
    """The proof to change, saved when the block ends without a fault. What is no longer on a chart leaves with it."""
    folder = next((folder for folder, own in folders() if own == private), None)
    if folder is None:
        raise store.Refused("This is about a private system, and its folder is not on this computer.")
    with store.locked(folder / register.NAME):
        data = read(folder)
        yield data
        have = {slug: claims(system) for slug, system in charts().items()}
        kept = {slug: {**held, "claims": {name: one for name, one in held.get("claims", {}).items() if name in have[slug]}}
                for slug, held in data.items() if slug in have}
        fresh = folder / f"{NAME}.new"
        fresh.write_text(shown(kept), encoding="utf-8")
        os.replace(fresh, folder / NAME)


def lines_of(kept):
    return {file for held in kept.values() for one in held["claims"].values() for file in one.get("lines", {})}


def missing(one, found):
    """The files of one proof that no longer hold a line it rests on. A file nothing here can read says nothing either way."""
    return [file for file, held in one.get("lines", {}).items() if found.get(file) is not None and not set(held) <= found[file].keys()]


def fault(words, one, found):
    """Why a claim has to be compared again, or None."""
    if not one or one.get("words") != mark(words):
        return "its words have no proof yet"
    changed = missing(one, found)
    if changed:
        return f"a line that proved it changed in {', '.join(changed)}"
    if one.get("new") and not lately(one.get("at")):
        return "it was reworded, and only the one who did it has compared it with its proof"
    return None


def owed(system, held):
    """Whether a chart that is new or was drawn again still waits for a reading of the whole."""
    last = held["read"]
    again = last.get("shape") != shape(system)
    return (again or last.get("times", 0) < READINGS) and not lately(last.get("at"))


def waiting():
    """(the charts to read whole, {slug: {claim: why}} for the single claims to compare again). A chart that never had any proof is not
    here: the regular reading of every chart gives it its first."""
    kept, all_charts = whole(), charts()
    found = {file: None if text is None else marks(text) for file, text in texts(sorted(lines_of(kept))).items()}
    readings = [slug for slug, system in all_charts.items() if slug in kept and owed(system, kept[slug])]
    pieces = {}
    for slug, system in all_charts.items():
        if slug in kept and kept[slug]["claims"] and slug not in readings:
            faults = {name: fault(words, kept[slug]["claims"].get(name), found) for name, words in claims(system).items()}
            pieces[slug] = {name: why for name, why in faults.items() if why}
    return readings, {slug: faults for slug, faults in pieces.items() if faults}


def facts():
    """What waits for a reader, as lines for the prompt, or none."""
    readings, pieces = waiting()
    have = charts()
    out = ["Charts to read whole:", *(f'- {slug}: {have[slug]["name"]}' for slug in readings)] if readings else []
    for slug, faults in pieces.items():
        words = claims(have[slug])
        out += [f'On the chart {slug}:', *(f'- {name}: "{" ".join(words[name].split())}". Compare it again: {why}.' for name, why in faults.items())]
    return out


def unsourced(base):
    """Boxes and arrows this change adds or rewords with no proof for their words, one line each, once the setup keeps proof. What was
    there before `base` is left to the readers, and a private system, which no base holds, to the watch."""
    with register.public_only():
        kept, old = whole(), {system["slug"]: claims(system) for system in base["systems"]}
        return [f'{system["slug"]} {name} has no proof for its words; read the file that shows it and call record_proof'
                for system in load() if kept for name, words in claims(system).items()
                if old.get(system["slug"], {}).get(name) != words and kept.get(system["slug"], {}).get("claims", {}).get(name, {}).get("words") != mark(words)]


def listed(slug):
    """One chart's claims, each with the lines that prove it as the files hold them now."""
    system = charts().get(slug)
    if not system:
        raise SystemExit(f"No system is named {slug}. Run `systemizer list` for the names.")
    held = whole().get(slug, {"read": {}, "claims": {}})
    found = {file: None if text is None else marks(text) for file, text in texts(sorted(lines_of({slug: held}))).items()}
    out = [f'{system["name"]}. Read whole {held["read"].get("times", 0)} times since it was last drawn again, last on {held["read"].get("at", "no day")}.']
    for name, words in claims(system).items():
        one = held["claims"].get(name, {})
        why = fault(words, one, found)
        out += ["", f'{name}: "{" ".join(words.split())}"', *([f"  To compare again: {why}."] if why else [])]
        out += [f'  No file shows it: {one["unseen"]}'] if one.get("unseen") else []
        for file, prints in one.get("lines", {}).items():
            has = found.get(file)
            out += [f"  {file}: cannot be read from here"] if has is None else [f"  {file}:{has[print_][0]}: {has[print_][1]}" if print_ in has else f"  {file}: a line that is gone" for print_ in prints]
    return out
