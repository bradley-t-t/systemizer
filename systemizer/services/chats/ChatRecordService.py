"""Keeps what an agent ruled on the owner's chats, and what one run was handed, outside every repository: it holds the owner's own words."""
import contextlib
import json
import os

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.upkeep import UpkeepStateService as state


def path(slug):
    return state.folder() / f"{state.key()}-{slug}.json"


def read(slug):
    try:
        kept = json.loads(path(slug).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    return {"ruled": {}, "handed": [], **kept}


@contextlib.contextmanager
def writing(slug):
    """The record to change, saved when the block ends without a fault. One writer at a time."""
    state.folder().mkdir(parents=True, exist_ok=True)
    lock = path(slug).with_suffix(".json.lock")
    lock.touch()
    with store.locked(lock):
        kept = read(slug)
        yield kept
        fresh = path(slug).with_suffix(".new")
        fresh.touch(mode=0o600)
        fresh.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(fresh, path(slug))


def given(slug):
    return path(slug).with_name(f"{state.key()}-{slug}-given.json")


def handed(slug, rows):
    """Writes down what this run is given and returns the file an agent reads it from."""
    with writing(slug) as kept:
        kept["handed"] = [row["id"] for row in rows]
    file = given(slug)
    file.touch(mode=0o600)
    file.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return file


def left(slug):
    """The ids this run was given and has not ruled on."""
    kept = read(slug)
    return [name for name in kept["handed"] if name not in kept["ruled"]]
