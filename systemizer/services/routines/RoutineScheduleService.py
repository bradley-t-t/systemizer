"""Reads the schedules this computer already keeps, to see each of the owner's routines and how its last run ended: launchd on a Mac,
cron and systemd on Linux, Task Scheduler on Windows. It only reads.

A routine is {"key", "name", "how", "command", "file", "ran", "ok", "said", "due", "every", "busy"}: `ran` changes with every run,
`ok` is None when nothing can tell how it ended, `due` is when it should last have started and `every` how many seconds apart it runs."""
import json
import os
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemPlaceService import IN_WORDS, RUN_MADE
from systemizer.services.routines import RoutineClockService as clock
from systemizer.services.routines import RoutineReportService as report

SECONDS = 60
# The timers Systemizer itself runs on, which watch each other.
OWN = ("systemizer.upkeep.", "systemizer.watch.")
# Folders in the owner's home that programs fill, not the owner.
PROGRAMS = ("Library", "Applications", "AppData", "snap")
# In a folder that starts with a dot, only a script is taken for the owner's own.
SCRIPT = re.compile(r"\.(py|sh|zsh|bash|js|mjs|ts|rb|pl|php|ps1|bat|cmd|scpt|applescript)\Z", re.I)
# The end of a job that was told to stop, which is no failure.
STOPPED = 15
UNREAD = "Nothing says how it ended."
WINDOWS = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
@(Get-ScheduledTask | Where-Object { $_.TaskPath -notlike '\Microsoft\*' -and $_.State -ne 'Disabled' } | ForEach-Object {
  $i = $_ | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue
  [pscustomobject]@{ name = $_.TaskPath + $_.TaskName; command = (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments) $($_.WorkingDirectory)" }) -join ' ; ')
    ran = "$($i.LastRunTime)"; code = $i.LastTaskResult; missed = $i.NumberOfMissedRuns; state = "$($_.State)" }
}) | ConvertTo-Json -Compress
"""
# What Windows says of a task that has never run, is running or was stopped by its owner.
WINDOWS_NEVER, WINDOWS_BUSY, WINDOWS_STOPPED = 267011, 267009, 267014
# It refused a second start because the first is still at work.
WINDOWS_STILL = 0x800710E0


def out(*words):
    """What a command prints, or None when it is not here or fails."""
    if not shutil.which(words[0]):
        return None
    try:
        done = subprocess.run(words, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def routine(key, name, how, command, file, **more):
    return {"key": key, "name": name, "how": how, "command": command, "file": str(file), "ran": None, "ok": None, "said": UNREAD,
            "due": None, "every": None, "busy": False, **more}


def ended(code):
    return "It ended well." if code == 0 else f"It ended with exit code {code}."


def named_paths():
    """{a path an entry's `files` name, spelled in full: the system's slug}."""
    found = {}
    for system in register.registry()["systems"]:
        for line in system["files"]:
            path = line.removesuffix(RUN_MADE)
            if not path.startswith(IN_WORDS) and "/" in path:
                found.setdefault(os.path.expanduser(path).rstrip("/") if path[0] in "~/" else str(register.repo() / path).rstrip("/"), system["slug"])
    return found


def system_of(one):
    """The slug of the system a routine belongs to: the longest path of an entry that its command or its own file holds."""
    text = f'{one["command"]} {one["file"]}'
    return max(((path, slug) for path, slug in named_paths().items() if path in text), key=lambda row: len(row[0]), default=(None, None))[1]


def owners(one):
    """Whether a routine is the owner's and not a program's: its command names a file of theirs, or an entry names it."""
    home = re.escape(str(pathlib.Path.home()))
    for inside, rest in re.findall(rf"{home}[\\/]([^\\/\s\"']+)[\\/]([^\s\"']*)", one["command"], re.I if os.name == "nt" else 0):
        if inside not in PROGRAMS and (not inside.startswith(".") or SCRIPT.search(rest)):
            return True
    return str(register.repo()) in one["command"] or system_of(one) is not None


def on_mac(user, now):
    for file in sorted(pathlib.Path("~/Library/LaunchAgents").expanduser().glob("*.plist")):
        try:
            job = plistlib.loads(file.read_bytes())
            label = job["Label"]
        except (OSError, KeyError, ValueError, plistlib.InvalidFileException):
            continue
        if label.startswith(OWN) or job.get("Disabled"):
            continue
        words = [str(word) for word in job.get("ProgramArguments") or [job.get("Program", "")]]
        one = routine(f"launchd:{label}", label.rpartition(".")[2], f"launchd, as {label}", " ".join(words), file,
                      log=job.get("StandardErrorPath") or job.get("StandardOutPath"))
        if not owners(one):
            continue
        shown = out("launchctl", "print", f"gui/{user}/{label}")
        if shown is None:
            if f'"{label}" => disabled' not in (out("launchctl", "print-disabled", f"gui/{user}") or ""):
                yield {**one, "ok": False, "ran": "off", "said": "It is on the schedule and launchd has not loaded it."}
            continue
        held = lambda name: next(iter(re.findall(rf"^\t{name} = (.*)$", shown, re.M)), "")
        code, signal = re.match(r"-?\d+", held("last exit code")), re.search(r": (\d+)$", held("last terminating signal"))
        one.update(ran=held("runs"), busy=held("state") == "running", every=job.get("StartInterval"),
                   due=clock.last_due(clock.launchd(job["StartCalendarInterval"]), now) if job.get("StartCalendarInterval") else None)
        if signal and int(signal[1]) != STOPPED:
            one.update(ok=False, said=f"The computer stopped it with signal {signal[1]}.")
        elif code and not signal:
            one.update(ok=int(code[0]) in (0, -STOPPED), said=ended(int(code[0])))
        elif signal:
            one.update(ok=True, said="It was told to stop.")
        if job.get("KeepAlive") and one["busy"]:
            one.update(ok=True, said="It is running.")
        yield one


def cron_name(command, taken):
    """A name for a job that has none: its script's, with the word after it or a number when another job has that one."""
    found = re.search(r"(?:^|[\s;|&\"'])(?!/usr/|/bin/|/dev/|/opt/)[^\s;|&<>\"']+/([\w.-]+)[\"']?(?:\s+(\w[\w-]*))?", command)
    file = pathlib.PurePath(found[1] if found else command.split()[0]).stem
    names = [file, *([f"{file}-{found[2]}"] if found and found[2] else []), *(f"{file}-{at}" for at in range(2, 1000))]
    name = next(name for name in names if name not in taken)
    taken.add(name)
    return name


def on_cron(now):
    told, busy, taken = report.reports(), out("ps", "-Ao", "command") or "", set()
    for line in (out("crontab", "-l") or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or re.match(r"\w+\s*=", line) or any(own in line for own in OWN):
            continue
        try:
            rule, command = clock.cron(line)
        except (ValueError, KeyError):
            continue
        name = report.reported_name(command)
        one = routine(f"cron:{name or command}", name or cron_name(command, taken), f"cron: {line}", command, "crontab",
                      due=clock.last_due([rule], now) if rule else None, reports=name)
        last = told.get(name) if name else None
        if last:
            one.update(ran=str(last["at"]), ok=last["code"] == 0, said=ended(last["code"]))
        yield {**one, "busy": command.split(";")[0].strip() in busy}


def on_systemd(whose, folder):
    for file in sorted(pathlib.Path(folder).expanduser().glob("*")):
        if file.is_symlink() or file.suffix not in (".service", ".timer") or file.suffix == ".service" and file.with_suffix(".timer").is_file():
            continue
        shown = lambda unit, *names: dict(line.partition("=")[::2] for line in (out("systemctl", *whose, "show", unit, "-p", ",".join(names)) or "").splitlines())
        timer = shown(file.name, "ActiveState", "UnitFileState", "Unit") if file.suffix == ".timer" else {}
        unit = timer.get("Unit") or f"{file.stem}.service"
        held = shown(unit, "Result", "ExecMainStatus", "ExecMainStartTimestampMonotonic", "ActiveState", "ExecStart", "UnitFileState")
        if (timer or held).get("UnitFileState") not in ("enabled", "enabled-runtime"):
            continue
        command = next(iter(re.findall(r"argv\[\]=(.*?) ;", held.get("ExecStart", ""))), "")
        one = routine(f"systemd:{file.name}", file.stem, f"systemd, as {file.name}", command, file, busy=held.get("ActiveState") in ("active", "activating"),
                      ran=held.get("ExecMainStartTimestampMonotonic"), ok=held.get("Result") == "success",
                      said=f"systemd says {held.get('Result')}, exit code {held.get('ExecMainStatus')}.")
        if not owners(one):
            continue
        if one["ran"] in ("0", "", None):
            one.update(ok=None, said="It has not run since the computer started.") if one["ok"] else None
        if timer and timer.get("ActiveState") != "active":
            one.update(ok=False, ran="off", said="Its timer is on the schedule and is not running.")
        yield one


def on_windows():
    held = json.loads(out("powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS) or "[]")
    for task in held if isinstance(held, list) else [held]:
        name = task["name"].rpartition("\\")[2]
        one = routine(f'windows:{task["name"]}', name, f'Task Scheduler, as {task["name"]}', task["command"], task["name"], ran=task["ran"],
                      busy=task["state"] == "Running" or task["code"] == WINDOWS_BUSY)
        if name.startswith(OWN) or not owners(one):
            continue
        if task["code"] not in (None, WINDOWS_NEVER, WINDOWS_BUSY):
            one.update(ok=task["code"] in (0, WINDOWS_STOPPED, WINDOWS_STILL), said="It is still at work from an earlier start." if task["code"] == WINDOWS_STILL else ended(task["code"]))
        yield one


def routines(now):
    """Every routine of the owner's this computer has on a schedule."""
    if sys.platform == "win32":
        return list(on_windows())
    found = list(on_cron(now))
    if sys.platform == "darwin":
        return found + list(on_mac(os.getuid(), now))
    return found + list(on_systemd(("--user",), "~/.config/systemd/user")) + list(on_systemd((), "/etc/systemd/system"))
