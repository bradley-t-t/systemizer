"""Changes that can be put back: what a system held before one is copied first, one change at a time for each system, and a change
stands only once every result it had to keep was seen after it."""
import datetime
import hashlib
import json
import os
import pathlib
import shutil

from systemizer.services.hints import GateService as gate_rules
from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import HintLogService as log
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeService import said, system_of
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemPlaceService import own

# Where copies go unless the register's `kept` names a folder. It is outside every repository, so no copy is ever committed.
KEPT = "~/.local/share/systemizer/kept"
DAYS, MOST_DAYS = 7, 60
MOST_RESULTS, MOST_FILES, MOST_BYTES = 20, 500, 100_000_000
TEXT_LIMIT = 300


def kept_folder(name):
    return pathlib.Path(register.registry().get("kept") or KEPT).expanduser().resolve() / name


def on_disk(name):
    """The file a path in the register's own words stands for: from the repository's top, or from `~/` or `/`."""
    name = own(name) or name
    found = pathlib.Path(name).expanduser()
    if found.is_absolute():
        return found
    return next((top / name for top in register.tops() if (top / name).exists()), register.repo() / name)


def digest(path):
    """What a file holds, as a short mark, or None when it is not there."""
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def lines(values, name, most):
    given = values.get(name)
    if not isinstance(given, list) or not 0 < len(given) <= most:
        raise Refused(f"{name} is not a list of 1 to {most} lines.")
    return [said({name: line}, name, TEXT_LIMIT) for line in given]


def files_of(values):
    """{name: file} for every file the change will edit, move, remove or make, those in a folder one by one."""
    given = values.get("files")
    if not isinstance(given, list) or not given or not all(isinstance(name, str) and name.strip() for name in given):
        raise Refused("files is not a list of paths. Name every file the change will edit, move, remove or make.")
    found = {}
    for name in given:
        path = on_disk(name)
        if path.is_symlink():
            raise Refused(f"{name} is a link. Name the file it leads to.")
        inside = sorted(p for p in path.rglob("*") if p.is_file() and not p.is_symlink()) if path.is_dir() else [path]
        found.update({(f"{name.rstrip('/')}/{p.relative_to(path).as_posix()}" if path.is_dir() else name): p for p in inside})
        if len(found) > MOST_FILES:
            raise Refused(f"files holds more than {MOST_FILES}. Make a smaller change.")
    if register.NAME in {path.name for path in found.values() if path.parent in {folder for folder, _ in log.folders()}}:
        raise Refused(f"files names {register.NAME}. Every entry is copied without being named, and an undo gives it back on its own.")
    if sum(path.stat().st_size for path in found.values() if path.is_file()) > MOST_BYTES:
        raise Refused("These files are too large to keep a copy of, so the change could not be put back. Leave them as they are.")
    return found


def owner_said_yes(values, systems):
    """The owner's yes to a change behind an approval gate, or None where no gate stands."""
    gated = sorted(slug for slug in systems if gate_rules.gates(system_of(slug)))
    if not gated:
        return None
    approval, words = values.get("approval"), values.get("words")
    if approval:
        if store.away():
            return f"approval {approval}, as read from the index"
        item = store.read("approvals", approval)
        if not item or item.get("decision") != "approved" or item.get("system") not in gated:
            raise Refused(f"The owner has not approved {approval} for {', '.join(gated)}. Read the answer with read_answers.")
        return f"approval {approval}"
    if words and not gate_rules.alone():
        return said(values, "words", TEXT_LIMIT)
    raise Refused(f"{', '.join(gated)} has an approval gate, so nothing in it changes without the owner's yes. Ask with ask_approval and give its id as `approval`"
                  + (". Until then, answer the hint with `ask`." if gate_rules.alone() else ", or give the owner's own words from this session as `words`."))


def start_change(values):
    """Copies what the change will touch and records it. Nothing of the system is changed here."""
    name = values.get("id")
    if not isinstance(name, str) or not store.ID.fullmatch(name) or len(name) > store.ID_LIMIT:
        raise Refused("id must be lowercase letters and digits joined by hyphens.")
    systems = values.get("systems")
    if not isinstance(systems, list) or len(set(map(str, systems))) != len(systems):
        raise Refused("systems is not a list of slugs. Leave it empty only when what the change touches has no entry.")
    entries = {slug: system_of(slug) for slug in systems}
    days = values.get("days", DAYS)
    if type(days) is not int or not 1 <= days <= MOST_DAYS:
        raise Refused(f"days is not a whole number from 1 to {MOST_DAYS}.")
    change = {"systems": sorted(systems), "does": said(values, "does", TEXT_LIMIT), "results": lines(values, "results", MOST_RESULTS),
              "undo": said(values, "undo", TEXT_LIMIT), "yes": owner_said_yes(values, systems)}
    files, home, today = files_of(values), kept_folder(name), datetime.date.today()
    with log.writing(log.is_private(systems)) as data:
        # Read once the lock is held, so of two agents that start on one system only one goes on.
        known = log.whole()["changes"]
        if name in known or home.exists():
            raise Refused(f"A change named {name} was made before. Give this one a name of its own.")
        busy = next((f"{slug} is still proving the change {other}" for other, old in known.items() if old.get("state") == "proving"
                     for slug in systems if slug in old["systems"]), None)
        if busy:
            raise Refused(f"{busy}. One change at a time for each system: settle that one first.")
        copies = []
        (home / "files").mkdir(parents=True)
        for at, (path_name, path) in enumerate(files.items()):
            if path.is_file():
                shutil.copy2(path, home / "files" / str(at))
            copies.append({"name": path_name, "path": str(path), "before": digest(path)})
        (home / "entries.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (home / "copies.json").write_text(json.dumps(copies, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        data["changes"][name] = {**{key: value for key, value in change.items() if value}, "began": today.isoformat(),
                                 "until": (today + datetime.timedelta(days=days)).isoformat(), "state": "proving"}
    return {"started": True, "id": name, "kept": str(home), "until": data["changes"][name]["until"],
            "next": "Make the change now, then call seal_change. A system this one replaces is switched off and left ready until the change has held."}


def proving(values, states=("proving",)):
    name = values.get("id")
    change = log.whole()["changes"].get(name)
    if not change or change.get("state") not in states:
        raise Refused(f"No change named {name} is {' or '.join(states)}. Call list_hints for the ones being proved.")
    return name, change


def copies_of(name):
    path = kept_folder(name) / "copies.json"
    if not path.is_file():
        raise Refused(f"The copies of {name} are not on this computer. Undo it where it was made, or put the files back from Git.")
    return path, json.loads(path.read_text(encoding="utf-8"))


def seal_change(values):
    """Marks what each file holds once the change is made, so an undo can tell this change from a later edit by somebody else."""
    name, _ = proving(values)
    path, copies = copies_of(name)
    for copy in copies:
        copy["after"] = digest(on_disk(copy["name"]))
    path.write_text(json.dumps(copies, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"sealed": True, "same": [copy["name"] for copy in copies if copy["after"] == copy["before"]],
            "next": "Run the system, or wait for its next run, and look at each result."}


def settle(name, **fields):
    with log.writing(name not in log.read(register.home())["changes"]) as data:
        data["changes"][name] = {**data["changes"][name], **fields, "ended": datetime.date.today().isoformat()}


def hold_change(values):
    """Ends the proof of a change that kept every result."""
    name, change = proving(values)
    saw = lines(values, "saw", MOST_RESULTS)
    if len(saw) != len(change["results"]):
        raise Refused(f"saw has {len(saw)} lines and the change has {len(change['results'])} results. Say what you saw for each, in their order: "
                      + " / ".join(change["results"]))
    if datetime.date.today().isoformat() < change["until"]:
        raise Refused(f"It is being proved until {change['until']}. Look again then, and undo it at once if a result is gone.")
    settle(name, state="held", saw=saw)
    return {"held": True, "next": "Finish it: remove what it replaced, as the method's Delete section says. The copies stay in " + str(kept_folder(name))}


def undo_change(values):
    """Puts every file back as it was, and answers the change's hints so the same one is not tried again."""
    name, change = proving(values, ("proving", "held"))
    why = said(values, "why", TEXT_LIMIT)
    path, copies = copies_of(name)
    # A file nobody has touched since the change, or that is already back, is safe to put back. Any other holds somebody's later work.
    later = [copy["name"] for copy in copies if "after" in copy and digest(on_disk(copy["name"])) not in (copy["after"], copy["before"])]
    if later:
        raise Refused(f"{', '.join(later)} changed after this change was made, so nothing was put back. Take only this change's lines out of each by hand, "
                      f"with the copies in {path.parent / 'files'} beside you, call seal_change, then call this again.")
    back = []
    for at, copy in enumerate(copies):
        target, kept = on_disk(copy["name"]), path.parent / "files" / str(at)
        if digest(target) == copy["before"]:
            continue
        if target.is_file():
            # What the change made is kept too, so an undo can itself be taken back.
            (path.parent / "undone").mkdir(exist_ok=True)
            shutil.copy2(target, path.parent / "undone" / str(at))
        if copy["before"] is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            fresh = target.with_name(f"{target.name}.systemizer-new")
            shutil.copy2(kept, fresh)
            os.replace(fresh, target)
        back.append(copy["name"])
    settle(name, state="undone", why=why)
    kept = log.whole()
    for hint in answers.found():
        old = kept["answers"].get(hint["id"], {})
        if old.get("change") == name:
            answers.keep(hint, {**{key: value for key, value in old.items() if key != "change"}, "seen": hint["seen"], "answer": "keep",
                                "why": f"Tried as {name} and put back: {why}"[:answers.WHY_LIMIT], "on": datetime.date.today().isoformat()})
    return {"undone": True, "files": back, "entries": str(path.parent / "entries.json"), "undo": change["undo"],
            "next": f"Do what `undo` says, put the entries in `entries` back in {register.NAME}, look at each result again, then run `systemizer build` and `systemizer check`."}


def overdue():
    """Changes past the day they had to be settled by, one line each."""
    today = datetime.date.today().isoformat()
    return [f"{name} was to be proved by {change['until']}; look at its results, then hold it or undo it"
            for name, change in log.whole()["changes"].items() if change.get("state") == "proving" and change["until"] < today]
