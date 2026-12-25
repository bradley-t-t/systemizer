"""Says which version of Systemizer runs here, whether a newer one is out, and what an update left undone."""
import importlib.metadata
import pathlib
import re
import subprocess
import time
import tomllib

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import slugs
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.upkeep import UpkeepStateService as state

REPOSITORY = "https://github.com/bradley-t-t/systemizer"
NEWEST = "newest"
DAY, SECONDS = 24 * 3600, 20
TAG = re.compile(r"refs/tags/v(\d+(?:\.\d+)+)$", re.M)


def version():
    """The version of the code that runs, installed or read from its own repository."""
    project = pathlib.Path(__file__).resolve().parents[3] / "pyproject.toml"
    if project.is_file():
        return tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
    try:
        return importlib.metadata.version("systemizer")
    except importlib.metadata.PackageNotFoundError:
        return "0"


def number(words):
    return tuple(int(part) for part in re.findall(r"\d+", words))


def ask():
    """Asks once a day which release is the newest. Kept for this computer, since every systems folder on it runs one Systemizer."""
    if time.time() - state.whole().get(NEWEST, {}).get("asked", 0) < DAY:
        return
    try:
        said = subprocess.run(["git", "ls-remote", "--tags", "--refs", REPOSITORY], capture_output=True, text=True, timeout=SECONDS, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.TimeoutExpired):
        said = ""
    found = max(TAG.findall(said), key=number, default=None)
    with state.writing() as data:
        # With no answer the last one stands until tomorrow.
        data[NEWEST] = {**data.get(NEWEST, {}), "asked": time.time(), **({"version": found} if found else {})}


def behind():
    """What an owner is missing, one line each: a newer release, or an update that `install` has not finished."""
    newest, mine = state.whole().get(NEWEST, {}).get("version"), version()
    out = [f"Systemizer {newest} is out and {mine} runs here; update it the way it was installed, such as `uv tool upgrade systemizer`, then run `systemizer install`"] \
        if newest and number(mine) < number(newest) else []
    if state.here() is None:
        return out
    fresh = [slug for slug in slugs() if slug not in register.registry().get("defaults", {})]
    if fresh:
        out.append(f"this version comes with {', '.join(fresh)}, which is not set up yet; run `systemizer install`")
    if setup.outdated():
        out.append("the skills on this computer are from another version; run `systemizer install`")
    return out
