"""Finds the systems folder and reads its register, systems.json. Paths in the register start at the repository that holds the folder."""
import json
import pathlib
import subprocess
import sys

NAME = "systems.json"
# The folder in use, set once by the command line before anything reads it.
AT = {"home": pathlib.Path("systems")}


def use(folder):
    AT["home"] = pathlib.Path(folder).expanduser().resolve()


def home():
    return AT["home"]


def git_out(*args, at=None):
    """The stdout of a git command run where the systems folder is, or None when it fails."""
    try:
        done = subprocess.run(["git", "-C", str(at or home()), *args], capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def repo():
    """The top of the repository that holds the systems folder, or the folder's parent when it is in none."""
    top = git_out("rev-parse", "--show-toplevel")
    return pathlib.Path(top.strip()).resolve() if top else home().parent


def registry():
    """The whole register as one object."""
    path = home() / NAME
    if not path.is_file():
        sys.exit(f"No {NAME} in {home()}. Run `systemizer init` to start one, or name its folder with --at.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as fault:
        sys.exit(f"{path} is not valid JSON in UTF-8: {fault}")


def tracked():
    """Every file the repository tracks, by its path from the top. Empty when there is no repository."""
    return (git_out("ls-files", at=repo()) or "").splitlines()


def read(path):
    """A tracked file's text, or nothing when it is gone from the disk."""
    full = repo() / path
    return full.read_text(encoding="utf-8", errors="ignore") if full.is_file() else ""
