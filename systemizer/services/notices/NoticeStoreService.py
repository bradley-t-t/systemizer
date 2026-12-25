"""Keeps the alerts and approvals agents leave for the owner, one JSON file each, in the folder the register's `notices` names.

By default that is notices/ in the systems folder, which Git ignores: an item can say more than a repository should hold."""
import contextlib
import errno
import json
import os
import pathlib
import re
import time

from systemizer.services.registers import SystemRegistryService as register

try:
    import fcntl
except ImportError:
    # Windows has no fcntl.
    fcntl = None
    import msvcrt

PAGES = ("alerts", "approvals")
ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
ID_LIMIT = 80
# How long one writer waits for another, and the age past which an older copy's lock folder was left by one that died.
LOCK_SECONDS, STALE_SECONDS = 5, 30
# Windows lets nobody else read a locked byte, so the one locked there is far past the end of the file.
LOCK_BYTE = 1 << 30
# Answered items an agent has acted on stay on the page as a record, up to this many on each.
KEPT = 50


class Refused(Exception):
    """An item or an answer that cannot be taken, with the reason in words for whoever sent it."""


def folder():
    named = register.registry().get("notices")
    return pathlib.Path(named).expanduser().resolve() if named else register.home() / "notices"


def index():
    """The Claude artifact the register's `index` names as the index, or None. Its own store then holds the items."""
    return register.registry().get("index")


def away():
    """The index an agent has to write to itself, or None when the items are kept here. On the upkeep's own runs they always are: those
    have no artifact tools, and the upkeep carries what is kept here to the index and back."""
    return None if os.environ.get("SYSTEMIZER_ALONE") and os.environ.get("SYSTEMIZER_CARRIES") else index()


def file_of(page, name):
    if page not in PAGES:
        raise Refused(f'page is "{page}", not one of {", ".join(PAGES)}.')
    if not isinstance(name, str) or len(name) > ID_LIMIT or not ID.fullmatch(name):
        raise Refused(f"id must be lowercase letters and digits joined by hyphens, {ID_LIMIT} characters at most.")
    return folder() / page / f"{name}.json"


def try_lock(file):
    """Whether this open file is now this holder's alone. The system frees the lock when the file closes or its process dies."""
    try:
        if fcntl:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            file.seek(LOCK_BYTE)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as fault:
        if fault.errno in (errno.EAGAIN, errno.EACCES):
            return False
        raise Refused(f"{file.name} cannot be locked, so nothing was written: {fault.strerror}. Keep its folder on a disk that has file locks.") from None
    return True


def wait_until(ended):
    """Raises Refused once the time to wait for another writer is over."""
    if time.monotonic() > ended:
        raise Refused("Another agent is writing. Try again.")
    time.sleep(0.05)


@contextlib.contextmanager
def locked(path):
    """One holder at a time of a file that exists, across threads and processes."""
    ended = time.monotonic() + LOCK_SECONDS
    while True:
        with open(path, "r+b", buffering=0) as file:
            # An editor or Git may have put a new file at the path during the wait, and that one is not locked yet.
            if try_lock(file) and os.path.samestat(os.fstat(file.fileno()), os.stat(path)):
                yield
                return
        wait_until(ended)


def clear_folder_lock(lock):
    """Older copies of this tool lock with a folder of the same name. Waits for one in use and removes one left by a copy that died."""
    ended = time.monotonic() + LOCK_SECONDS
    while lock.is_dir():
        with contextlib.suppress(OSError):
            if time.time() - lock.stat().st_mtime > STALE_SECONDS:
                lock.rmdir()
                continue
        wait_until(ended)


@contextlib.contextmanager
def held():
    """One writer at a time, across every agent and the page's own server, so an answer is never written over."""
    folder().mkdir(parents=True, exist_ok=True)
    ignore = folder() / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    lock = folder() / ".lock"
    clear_folder_lock(lock)
    # The file stays for good: deleting it would let two writers lock two files of one name.
    lock.touch()
    with locked(lock):
        yield


def read(page, name):
    """One item, or None."""
    path = file_of(page, name)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise Refused(f"{path} is not valid JSON. Mend or remove it.") from None


def write(page, name, item):
    path = file_of(page, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".new")
    fresh.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(fresh, path)


def remove(page, name):
    file_of(page, name).unlink(missing_ok=True)


def every(page):
    """{id: item} for every item on one page. A file that cannot be read is left out here, and named when its own id is asked for."""
    found = {}
    for path in sorted((folder() / page).glob("*.json")):
        with contextlib.suppress(Refused):
            item = read(page, path.stem)
            if isinstance(item, dict):
                found[path.stem] = item
    return found


def prune(page):
    """Removes the oldest items an agent has acted on, past the number kept."""
    done = sorted((item["carried"], name) for name, item in every(page).items() if item.get("carried"))
    for _, name in done[:-KEPT]:
        remove(page, name)
