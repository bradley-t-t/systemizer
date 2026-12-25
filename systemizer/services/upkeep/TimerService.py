"""Has the computer start `systemizer upkeep` every ten minutes, and the watch that notices when it stops every hour, with the timer it
already has: launchd on a Mac, cron on Linux and Task Scheduler on Windows. Each systems folder has timers of its own, and setting one
twice leaves one."""
import os
import pathlib
import plistlib
import shlex
import shutil
import subprocess
import sys

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.setups import HookSetupService as session_hook
from systemizer.services.upkeep import UpkeepStateService as state

MINUTES = 10
UPKEEP, WATCH = "upkeep", "watch"


def name(which=UPKEEP):
    return f"systemizer.{which}.{state.key()}"


def words(command):
    """What the timer runs, as a list of words, or None when this computer has no command that starts Systemizer."""
    start = shlex.split(command, posix=os.name != "nt") if command else session_hook.starts()
    return [*start, "upkeep", "--at", str(register.home())] if start else None


def ran(*words, text=None):
    """Whether a command ended well, and what it printed."""
    try:
        done = subprocess.run(words, input=text, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as why:
        return False, str(why)
    return done.returncode == 0, done.stdout if done.returncode == 0 else done.stderr.strip()


def agent_file(which=UPKEEP):
    return pathlib.Path("~/Library/LaunchAgents").expanduser() / f"{name(which)}.plist"


def on_mac(words, which, minutes):
    file, user = agent_file(which), f"gui/{os.getuid()}"
    ran("launchctl", "bootout", f"{user}/{name(which)}")
    if words is None:
        file.unlink(missing_ok=True)
        return None
    file.parent.mkdir(parents=True, exist_ok=True)
    # The watch has to start when the repository is gone too.
    file.write_bytes(plistlib.dumps({"Label": name(which), "ProgramArguments": words, "StartInterval": minutes * 60, "ProcessType": "Background",
                                     "WorkingDirectory": str(register.repo() if which == UPKEEP else state.folder()), "StandardOutPath": os.devnull, "StandardErrorPath": os.devnull}))
    good, said = ran("launchctl", "bootstrap", user, str(file))
    return None if good else said


def crontab_line(words, which, minutes):
    """One line of a crontab. What the watch prints, cron mails to the owner."""
    when = f"*/{minutes} * * * *" if minutes < 60 else "7 * * * *"
    # A percent sign ends a command in a crontab.
    return f"{when} {shlex.join(words).replace('%', chr(92) + '%')} {'>/dev/null 2>&1 ' * (which == UPKEEP)}# {name(which)}"


def on_linux(words, which, minutes):
    if not shutil.which("crontab"):
        return None if words is None else "this computer has no crontab"
    good, held = ran("crontab", "-l")
    if not good and "no crontab" not in held:
        return held
    before = held.splitlines() if good else []
    lines = [line for line in before if not line.endswith(f"# {name(which)}")] + ([crontab_line(words, which, minutes)] if words else [])
    if sorted(lines) == sorted(before):
        return None
    good, said = ran("crontab", "-", text="".join(f"{line}\n" for line in lines))
    return None if good else said


def on_windows(words, which, minutes):
    if words is None:
        ran("schtasks", "/Delete", "/TN", name(which), "/F")
        return None
    good, said = ran("schtasks", "/Create", "/SC", "MINUTE", "/MO", str(minutes), "/TN", name(which), "/TR", subprocess.list2cmdline(words), "/F")
    return None if good else said


def place(words, which=UPKEEP, minutes=MINUTES):
    """Sets one timer to run these words, or takes it away when there are none. Returns why it could not, or None."""
    way = {"darwin": on_mac, "win32": on_windows}.get(sys.platform, on_linux)
    return way(words, which, minutes)
