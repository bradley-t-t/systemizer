"""Finds the systems folder and reads its register, systems.json, with the private folder's register laid over it.

Paths in the register start at the repository that holds the folder. A register that others can read names a private folder in
`private`, and the entries, links and charts kept there never reach the repository."""
import contextlib
import copy
import functools
import json
import pathlib
import subprocess
import sys

NAME = "systems.json"
# The folder in use, set once by the command line before anything reads it, and whether the private part is read with it.
# A pull request is judged on what the repository alone holds, whichever computer the door runs on.
AT = {"home": pathlib.Path("systems"), "private": True}
# What tells one object in a list from the next. A list item with none of these is only ever added.
IDENTITY = ("slug", "until")
# A network fetch needs longer than a local git command.
GIT_SECONDS, FETCH_SECONDS = 20, 10


def use(folder, private=True):
    AT.update(home=pathlib.Path(folder).expanduser().resolve(), private=private)
    held.cache_clear()
    top_of.cache_clear()


@contextlib.contextmanager
def public_only():
    """Reads the repository's own part alone while it lasts, as a pull request does."""
    was, AT["private"] = AT["private"], False
    try:
        yield
    finally:
        AT["private"] = was


def home():
    return AT["home"]


def git_out(*args, at=None, timeout=GIT_SECONDS):
    """The stdout of a git command run where the systems folder is, or None when it fails."""
    try:
        done = subprocess.run(["git", "-C", str(at or home()), *args], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def repo():
    """The top of the repository that holds the systems folder, or the folder's parent when it is in none."""
    return top_of(home())


@functools.lru_cache(maxsize=None)
def top_of(folder):
    top = git_out("rev-parse", "--show-toplevel", at=folder)
    return pathlib.Path(top.strip()).resolve() if top else folder.parent


def identity(item, field):
    if field == "edges":
        # Many arrows leave one box, so an arrow is known by both its ends.
        return tuple(item[:2]) if isinstance(item, list) else None
    if isinstance(item, dict):
        return next((item[key] for key in IDENTITY if key in item), None)
    return item[0] if isinstance(item, list) and item and isinstance(item[0], str) else None


def overlaid(base, over, field=None):
    """`over` laid on `base`: objects merge by key, a list of objects or rows by what identifies each item, a list of plain
    values gains the new ones, and null leaves the base's value. `field` is the name the two are held under. Neither argument is changed."""
    if over is None:
        return copy.deepcopy(base)
    if isinstance(base, dict) and isinstance(over, dict):
        return {**copy.deepcopy(base), **{key: overlaid(base.get(key), value, key) for key, value in over.items()}}
    if not (isinstance(base, list) and isinstance(over, list)):
        return copy.deepcopy(over)
    out = copy.deepcopy(base)
    for item in over:
        name = identity(item, field)
        at = next((i for i, kept in enumerate(out) if name is not None and identity(kept, field) == name), None)
        if at is None:
            if isinstance(item, (dict, list)) or item not in out:
                out.append(copy.deepcopy(item))
        elif isinstance(item, dict):
            out[at] = overlaid(out[at], item)
        else:
            # A row is read by position, so each place in it is laid over the same place.
            row = out[at] + [None] * (len(item) - len(out[at]))
            out[at] = [overlaid(kept, new) for kept, new in zip(row, item)] + row[len(item):]
    return out


def parsed(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as fault:
        sys.exit(f"{path} is not valid JSON in UTF-8: {fault}")


@functools.lru_cache(maxsize=None)
def held(private):
    path = home() / NAME
    if not path.is_file():
        sys.exit(f"No {NAME} in {home()}. Run `systemizer init` to start one, or name its folder with --at.")
    data = parsed(path)
    folder = private_home(data) if private else None
    if not folder or not (folder / NAME).is_file():
        return data
    whole = overlaid(data, parsed(folder / NAME))
    # The register keeps three priors, so a private link can outlive the prior it was laid over: that one has no arrows.
    for system in whole.get("systems", []):
        if isinstance(system.get("prior"), list):
            system["prior"] = [prior for prior in system["prior"] if "edges" in prior]
    return whole


def registry(private=None):
    """The whole register as one object. `private=False` is what the repository alone holds."""
    return held(AT["private"] if private is None else private)


def fixed_labels(words):
    """(the label of every arrow into it, the label of its arrow back) for a box the register's `labels` fixes both for, by the
    heading its words start with, or None."""
    return next((pair for heading, pair in registry().get("labels", {}).items() if words.startswith(heading)), None)


def private_home(data=None):
    """The folder of the private register and its charts, or None when the register names none."""
    named = (held(False) if data is None else data).get("private")
    return pathlib.Path(named).expanduser().resolve() if isinstance(named, str) and named else None


def private_top():
    """The folder that mirrors the repository when the private folder sits at the path the systems folder has in it, or None."""
    folder = private_home()
    inside = home().relative_to(repo()).parts if home().is_relative_to(repo()) else ()
    if not folder or not inside or folder.parts[-len(inside):] != inside:
        return None
    return folder.parents[len(inside) - 1]


def tops():
    """The folders a path in the register may start from: the repository, and the one a private folder mirrors it with."""
    return [repo()] + ([private_top()] if AT["private"] and private_top() else [])


def tracked():
    """Every file a system may own, by its path from the top: the repository's, and those of a private folder that mirrors it."""
    files = set((git_out("ls-files", at=repo()) or "").splitlines())
    for top in tops()[1:]:
        files |= {path.relative_to(top).as_posix() for path in top.rglob("*") if path.is_file() and "__pycache__" not in path.parts}
    return sorted(files)


def read(path):
    """A tracked file's text, its private part included, or nothing when it is gone from the disk."""
    return "".join((top / path).read_text(encoding="utf-8", errors="ignore") for top in tops() if (top / path).is_file())
