"""The connector's tools for reading the register: what systems there are, one system's entry, its chart as a picture, and the counts."""
import subprocess
import sys

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load

COMMAND_SECONDS = 180
SYSTEM = {"type": "string", "description": "The system's slug, as list_systems gives it."}


class Unread(Exception):
    """A question the register cannot answer, in words for the agent."""


def run(*words):
    """A Systemizer command in a process of its own: what it prints must stay out of the protocol, and it must read files edited since this one started."""
    try:
        return subprocess.run([sys.executable, "-m", "systemizer", *words, "--at", str(register.home())],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=COMMAND_SECONDS)
    except subprocess.TimeoutExpired:
        raise Unread(f"{words[0]} did not finish in {COMMAND_SECONDS} seconds.") from None


def entry(slug):
    found = next((system for system in load() if system["slug"] == slug), None)
    if found is None:
        raise Unread(f"No system is named {slug}. Call list_systems for the names.")
    return found


def list_systems(_):
    return {"systems": [{key: system.get(key) for key in ("slug", "name", "project", "goal")} for system in load()]}


def read_system(values):
    return {"system": {key: value for key, value in entry(values["system"]).items() if key != "prior"}}


def picture_system(values):
    done = run("png", entry(values["system"])["slug"], *(["--light"] if values.get("light") else []))
    if done.returncode:
        raise Unread(done.stderr.strip() or "The picture could not be made.")
    return {"picture": done.stdout.strip()}


def check_systems(_):
    done = run("check")
    if not done.stdout.startswith("systems:"):
        raise Unread(done.stderr.strip() or "The check could not run.")
    counts, *faults = done.stdout.strip().splitlines()
    return {"clean": done.returncode == 0, "counts": counts, "faults": faults}


def shape(needed=(), **properties):
    return {"type": "object", "properties": properties, "required": list(needed), "additionalProperties": False}


# name: (what does it, what it is for, what it takes, whether it only reads)
TOOLS = {
    "list_systems": (list_systems, "List every system in the register, with its goal.", shape(), True),
    "read_system": (read_system, "Read one system: its goal, its files, and the boxes and arrows of its chart. Read it before changing anything the system runs.",
                    shape(("system",), system=SYSTEM), True),
    "picture_system": (picture_system, "Make a PNG of one system's stored chart and return its path on this computer. Needs Chrome, Chromium or Edge.",
                       shape(("system",), system=SYSTEM, light={"type": "boolean", "description": "White instead of dark."}), True),
    "check_systems": (check_systems, "Count what is out of date or against the rules, with a line for each fault. Call it after editing the register or a system's files.",
                      shape(), True),
}
