"""Has the computer itself look at the upkeep once an hour, so that somebody notices when Systemizer has stopped. The watch is a short
script that needs neither Python nor Systemizer: it would be no use if it stopped with what it watches."""
import os
import pathlib
import shlex
import sys

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.upkeep import TimerService as timer
from systemizer.services.upkeep import UpkeepStateService as state

MINUTES = 60
# The upkeep says it is alive every ten minutes, an agent's long run included.
SILENT_SECONDS = 2 * 3600
# Looks in a row that find it silent before its timer is set again, before the owner is told, and before a folder that is gone counts as removed.
START_AFTER, TELL_AFTER, GONE_AFTER = 2, 4, 48
SOURCES = pathlib.Path(__file__).resolve().parents[2] / "constants" / "watches"
STOPPED = "Systemizer has stopped on this computer and could not be started again. Ask your AI agent to run: systemizer install"


def windows():
    return sys.platform == "win32"


def file(ending):
    return state.folder() / f"{state.key()}-{ending}"


def script():
    """The watch with this folder's own paths in it."""
    quote = (lambda value: "'" + str(value).replace("'", "''") + "'") if windows() else (lambda value: shlex.quote(str(value)))
    text = (SOURCES / ("watch.ps1.txt" if windows() else "watch.sh.txt")).read_text(encoding="utf-8")
    values = {"TICK": state.beat_file(), "KEPT": file("watch-kept"), "TROUBLE": file("trouble.txt"), "TIMER": file("timer-copy"), "NAME": timer.name(),
              "OWN": timer.name(timer.WATCH), "PLIST": timer.agent_file(), "OWN_PLIST": timer.agent_file(timer.WATCH), "REGISTER": register.home() / register.NAME,
              "STOPPED": STOPPED}
    for name, value in values.items():
        text = text.replace(f"{{{{{name}}}}}", quote(value))
    for name, value in {"SILENT": SILENT_SECONDS, "START_AFTER": START_AFTER, "TELL_AFTER": TELL_AFTER, "GONE_AFTER": GONE_AFTER}.items():
        text = text.replace(f"{{{{{name}}}}}", str(value))
    return text


def keep_timer(words):
    """Keeps a copy of the timer beside the watch, to set it again from when it is gone."""
    copy = file("timer-copy")
    if sys.platform == "darwin":
        # An owner who runs the upkeep from a scheduler of their own has none.
        if timer.agent_file().is_file():
            copy.write_bytes(timer.agent_file().read_bytes())
    elif windows():
        good, said = timer.ran("schtasks", "/Query", "/TN", timer.name(), "/XML")
        copy.write_text(said if good else "", encoding="utf-16")
    else:
        copy.write_text(timer.crontab_line(words, timer.UPKEEP, timer.MINUTES) + "\n", encoding="utf-8")


def place(words):
    """Sets the watch over a timer that runs these words, or takes it away when there are none. Returns why it could not, or None."""
    own = file("watch.ps1" if windows() else "watch.sh")
    if words is None:
        for left in (own, file("timer-copy"), file("watch-kept"), file("trouble.txt")):
            left.unlink(missing_ok=True)
        return timer.place(None, timer.WATCH)
    state.beat()
    state.folder().mkdir(parents=True, exist_ok=True)
    keep_timer(words)
    # A task on Windows reads a file with no mark of its encoding in the computer's own.
    fresh = own.with_name(f"{own.name}.new")
    fresh.write_text(script(), encoding="utf-8-sig" if windows() else "utf-8")
    os.replace(fresh, own)
    run = ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", str(own)] if windows() else ["/bin/sh", str(own)]
    return timer.place(run, timer.WATCH, MINUTES)


def trouble(words):
    """Leaves words for the watch to put in front of the owner, for what no alert could reach them with, or takes them back."""
    if words:
        file("trouble.txt").write_text(" ".join(words.split())[:240] + "\n", encoding="utf-8")
    else:
        file("trouble.txt").unlink(missing_ok=True)
