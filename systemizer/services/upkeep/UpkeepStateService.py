"""Keeps what this computer knows about its own upkeep, outside every repository: which computer it is, where it may publish, how
to start an agent, and how each job last went."""
import contextlib
import hashlib
import json
import os
import pathlib
import secrets
import time

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.registers import SystemRegistryService as register

FOLDER = "~/.local/share/systemizer"
NAME = "upkeep.json"


def folder():
    return pathlib.Path(FOLDER).expanduser()


def whole():
    try:
        data = json.loads((folder() / NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"folders": {}}
    except ValueError:
        raise SystemExit(f"{folder() / NAME} cannot be read. Remove it and run `systemizer install` again.") from None
    return data


@contextlib.contextmanager
def writing():
    """The whole record to change, saved when the block ends without a fault. One writer at a time."""
    folder().mkdir(parents=True, exist_ok=True)
    lock = folder() / "upkeep.lock"
    lock.touch()
    with store.locked(lock):
        data = whole()
        yield data
        fresh = folder() / f"{NAME}.new"
        fresh.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # It can hold the owner's own publish command.
        fresh.chmod(0o600)
        os.replace(fresh, folder() / NAME)


def computer():
    """This computer's own id: made up, since a register others can read holds it."""
    known = whole().get("computer")
    if known:
        return known
    with writing() as data:
        return data.setdefault("computer", secrets.token_hex(4))


def here():
    """What is kept for the systems folder in use, or None when no upkeep was set up for it on this computer."""
    return whole()["folders"].get(str(register.home()))


def change(**values):
    """Sets fields for the systems folder in use. None takes one out."""
    with writing() as data:
        held = data["folders"].setdefault(str(register.home()), {})
        held.update(values)
        for name in [name for name, value in held.items() if value is None]:
            del held[name]


def beat():
    """Says that the upkeep is alive: for `check`, and in a file of its own for the watch, which reads nothing but numbers."""
    change(tick=time.time())
    beat_file().write_text(f"{int(time.time())}\n", encoding="utf-8")


def beat_file():
    return folder() / f"{key()}-tick"


def job(slug):
    return (here() or {}).get("jobs", {}).get(slug, {})


def note(slug, **values):
    """Sets fields of one job, as `change` does."""
    with writing() as data:
        held = data["folders"].setdefault(str(register.home()), {}).setdefault("jobs", {}).setdefault(slug, {})
        held.update(values)
        for name in [name for name, value in held.items() if value is None]:
            del held[name]


def key():
    """A short name for the systems folder in use, for files and timers that are its own."""
    return hashlib.sha256(str(register.home()).encode()).hexdigest()[:8]


@contextlib.contextmanager
def only_one(slug):
    """Whether this run is the only one of its job. It never waits: a run in progress does the work."""
    folder().mkdir(parents=True, exist_ok=True)
    with open(folder() / f"{key()}-{slug}.lock", "a+b", buffering=0) as file:
        yield store.try_lock(file)
