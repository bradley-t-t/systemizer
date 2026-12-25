"""Has the computer start `systemizer upkeep` every ten minutes, with the timer it already has: launchd on a Mac, cron on Linux and
Task Scheduler on Windows. Each systems folder has a timer of its own, and setting it twice leaves one."""
import os
import pathlib
import plistlib
import shlex
import shutil
import subprocess
import sys

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.upkeep import UpkeepStateService as state

MINUTES = 10


def name():
    return f"systemizer.upkeep.{state.key()}"


def ran(*words, text=None):
    """Whether a command ended well, and what it printed."""
    try:
        done = subprocess.run(words, input=text, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as why:
        return False, str(why)
    return done.returncode == 0, done.stdout if done.returncode == 0 else done.stderr.strip()


def agent_file():
    return pathlib.Path("~/Library/LaunchAgents").expanduser() / f"{name()}.plist"


def on_mac(words):
    file, user = agent_file(), f"gui/{os.getuid()}"
    ran("launchctl", "bootout", f"{user}/{name()}")
    if words is None:
        file.unlink(missing_ok=True)
        return None
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(plistlib.dumps({"Label": name(), "ProgramArguments": words, "StartInterval": MINUTES * 60, "ProcessType": "Background",
                                     "WorkingDirectory": str(register.repo()), "StandardOutPath": os.devnull, "StandardErrorPath": os.devnull}))
    good, said = ran("launchctl", "bootstrap", user, str(file))
    return None if good else said


def on_linux(words):
    if not shutil.which("crontab"):
        return None if words is None else "this computer has no crontab"
    good, held = ran("crontab", "-l")
    if not good and "no crontab" not in held:
        return held
    mark = f"# {name()}"
    lines = [line for line in (held if good else "").splitlines() if not line.endswith(mark)]
    if words is None and good and lines == held.splitlines() or words is None and not good:
        return None
    # A percent sign ends a command in a crontab.
    lines += [f"*/{MINUTES} * * * * {shlex.join(words).replace('%', chr(92) + '%')} >/dev/null 2>&1 {mark}"] if words else []
    good, said = ran("crontab", "-", text="".join(f"{line}\n" for line in lines))
    return None if good else said


def on_windows(words):
    if words is None:
        ran("schtasks", "/Delete", "/TN", name(), "/F")
        return None
    good, said = ran("schtasks", "/Create", "/SC", "MINUTE", "/MO", str(MINUTES), "/TN", name(), "/TR", subprocess.list2cmdline(words), "/F")
    return None if good else said


def place(words):
    """Sets the timer to run these words, or takes it away when there are none. Returns why it could not, or None."""
    way = {"darwin": on_mac, "win32": on_windows}.get(sys.platform, on_linux)
    return way(words)
