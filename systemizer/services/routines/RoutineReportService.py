"""Keeps how each cron job last ended. Cron tells nobody, so the job's own line ends with `systemizer ran <name> $?`, which is what
writes it here. It comes after the command, so the job runs just the same on a computer where Systemizer is gone."""
import json
import re
import time

from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.upkeep import UpkeepStateService as state

NAME = "ran.json"
ENDING = re.compile(r"\bran +([a-z0-9][a-z0-9-]*) +\$\?")


def reports():
    """{name: {"at": when it ended, "code": the exit code}}."""
    try:
        return json.loads((state.folder() / NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ran(name, code):
    """Writes down one end of one job."""
    path = state.folder() / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix(".lock")
    lock.touch()
    with store.locked(lock):
        fresh = path.with_suffix(".new")
        fresh.write_text(json.dumps({**reports(), name: {"at": time.time(), "code": int(code)}}, indent=2) + "\n", encoding="utf-8")
        fresh.replace(path)


def reported_name(command):
    """The name a crontab line reports under, or None when it reports nothing."""
    found = ENDING.search(command)
    return found[1] if found else None
