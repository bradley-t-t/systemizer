"""The AI agents Systemizer knows: how each is started with nobody there, and where it keeps its skills, its session hook and its chats.
Each is one entry in constants/agents/agents.json, so another agent is an entry and not code."""
import functools
import json
import os
import pathlib
import re
import shlex
import shutil

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "constants" / "agents" / "agents.json"
# Where most agents read a user's own skills, and so the place for one that is not on the list.
SHARED = "~/.agents/skills"
ENDING = re.compile(r"\.(exe|cmd|bat|ps1)$", re.I)


@functools.cache
def known():
    """Every agent, in the order they are looked for."""
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def named(slug):
    return next((one for one in known() if one["slug"] == slug), None)


def of(command):
    """The agent a command starts, or None. It is the first word that names one, since the command may begin with a program that starts the
    agent, such as `ollama launch codex`."""
    try:
        words = shlex.split(command or "", posix=os.name != "nt")
    except ValueError:
        return None
    programs = [ENDING.sub("", re.split(r"[\\/]", word.strip('"'))[-1]) for word in words]
    return next((one for program in programs for one in known() if one["command"] == program), None)


def home(one):
    """The folder an agent keeps its settings in."""
    own = one["home"]["env"] and os.environ.get(one["home"]["env"])
    return pathlib.Path(own or one["home"]["usual"]).expanduser()


def moved():
    """The owner's own choice of such a folder, by the variable that names it: a timer starts without them."""
    return {name: os.environ[name] for one in known() if (name := one["home"]["env"]) and os.environ.get(name)}


def skills(one=None):
    return pathlib.Path(one["skills"] if one else SHARED).expanduser()


def skill_folders():
    """Every folder where an agent here may read the owner's own skills, each once."""
    return list(dict.fromkeys([*(skills(one) for one in known()), skills(), *(home(one) / "skills" for one in known())]))


def on_path(one, path=None):
    return shutil.which(one["command"], path=path)


def first():
    """The agent this computer has: one that can be started, or else one that has left its settings."""
    return next((one for one in known() if on_path(one)), None) or next((one for one in known() if home(one).is_dir()), None)


def filled(shape, values):
    """A copy of a JSON shape with each {name} in its texts replaced."""
    if isinstance(shape, dict):
        return {key: filled(value, values) for key, value in shape.items()}
    if isinstance(shape, list):
        return [filled(value, values) for value in shape]
    if isinstance(shape, str):
        for name, value in values.items():
            shape = shape.replace(f"{{{name}}}", str(value))
    return shape
