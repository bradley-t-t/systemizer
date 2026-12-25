"""Keeps streamline.json beside the register: the answer to each hint, each change made to a system and every approval gate that
was taken off, what was found about each system's use, and what was done about each missing loop. What names a private system is kept in the private folder's own streamline.json and never reaches the repository."""
import contextlib
import json
import os

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register

NAME = "streamline.json"
# Each part by what it holds. A change is known by its id, the rest by their order.
PARTS = {"answers": dict, "changes": dict, "released": list, "use": dict, "loops": dict}
# Changes that are over stay as a record, up to this many.
KEPT = 50


def folders():
    """[(the folder a log is kept in, whether it is the private one)] for this view of the register."""
    private = register.private_home() if register.AT["private"] else None
    return [(register.home(), False)] + ([(private, True)] if private and (private / register.NAME).is_file() else [])


def shaped(text):
    """A log from its text, or None when it is not one."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    data = {part: data.get(part, kind()) for part, kind in PARTS.items()}
    fits = (all(isinstance(data[part], kind) for part, kind in PARTS.items())
            and all(isinstance(one, dict) for one in [*data["answers"].values(), *data["changes"].values(), *data["released"], *data["use"].values(), *data["loops"].values()])
            and all(isinstance(one.get("systems"), list) for one in data["changes"].values())
            and all(isinstance(one.get("state"), str) for one in data["loops"].values()))
    return data if fits else None


def read(folder):
    path = folder / NAME
    if not path.is_file():
        return {part: kind() for part, kind in PARTS.items()}
    data = shaped(path.read_text(encoding="utf-8", errors="replace"))
    if data is None:
        raise SystemExit(f"{path} cannot be read as the record of answers and changes. Mend it, or put back the one Git holds.")
    return data


def whole():
    """Both logs as one."""
    found = {part: kind() for part, kind in PARTS.items()}
    for folder, _ in folders():
        for part, held in read(folder).items():
            found[part] = {**found[part], **held} if isinstance(held, dict) else found[part] + held
    return found


def is_private(slugs):
    """Whether any of these systems is one the repository's own register does not hold."""
    return bool(set(slugs) - {system["slug"] for system in register.registry(private=False)["systems"]})


@contextlib.contextmanager
def writing(private):
    """The log to change, saved when the block ends without a fault. One writer at a time, and the register's writers wait too."""
    folder = next((folder for folder, own in folders() if own == private), None)
    if folder is None:
        raise Refused("This is about a private system, and its folder is not on this computer.")
    with store.locked(folder / register.NAME):
        data = read(folder)
        yield data
        over = [name for name, change in data["changes"].items() if change.get("state") != "proving"]
        for name in over[:-KEPT]:
            del data["changes"][name]
        fresh = folder / f"{NAME}.new"
        fresh.write_text(json.dumps({part: held for part, held in data.items() if held}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(fresh, folder / NAME)
