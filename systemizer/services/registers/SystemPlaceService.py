"""Finds the files an entry names when a setup covers more than one repository or computer.

`repositories` in the register is {name: [folders a checkout of it may be in]}, and "." is the repository that holds the systems
folder. A `files` line `<name>:<path>` is then a file of that repository."""
import functools
import os
import pathlib

from systemizer.services.registers import SystemRegistryService as register

FIELD, HERE = "repositories", "."
# A `files` line for something no path can name, and the note on a path that a run writes, so it may not exist yet.
IN_WORDS, RUN_MADE = "other:", " (made by a run)"
# The branches a checkout is read at, whichever it has, since its own files may be on somebody's branch.
TRUNKS = ("origin/HEAD", "origin/main", "origin/master")


def named(line):
    """(the repository a line names, the path in it), or (None, the line) when it names none of the register's."""
    name, colon, path = line.partition(":")
    return (name, path) if colon and name in register.registry().get(FIELD, {}) else (None, line)


def own(line):
    """The path in this repository a line stands for, or None when it is another repository's."""
    name, path = named(line)
    return path if name is None or HERE in register.registry()[FIELD][name] else None


@functools.lru_cache(maxsize=None)
def listing(folder):
    """The files on the main branch of a checkout, or None when there is none here. It is fetched first; when that fails, the last fetch stands."""
    if register.git_out("rev-parse", "--git-dir", at=folder) is None:
        return None
    register.git_out("fetch", "--quiet", "origin", at=folder, timeout=register.FETCH_SECONDS)
    return next((set(files.splitlines()) for files in (register.git_out("ls-tree", "-r", "--full-tree", "--name-only", trunk, at=folder) for trunk in TRUNKS)
                 if files is not None), None)


def elsewhere(name, path):
    """Whether another repository holds a path, or None when no checkout of it is on this computer."""
    folders = (pathlib.Path(folder).expanduser() for folder in register.registry()[FIELD][name])
    files = next((found for found in map(listing, (folder for folder in folders if folder.is_dir())) if found is not None), None)
    return None if files is None else path in files or path.endswith("/") and any(file.startswith(path) for file in files)


def stale_paths(systems):
    """(stale, untested): the `files` paths that are gone, and the lines nothing here can test. With `repositories`, a line that is
    neither on this computer nor in a repository it holds is somewhere else, so it is untested."""
    stale, untested, tops, several = [], [], register.tops(), FIELD in register.registry()
    for system in systems:
        for name in system["files"]:
            line, path = f'{system["slug"]} {name}', own(name)
            if name.startswith(IN_WORDS) or name.endswith(RUN_MADE):
                untested.append(line)
                continue
            found = elsewhere(*named(name)) if path is None else any((top / os.path.expanduser(path)).exists() for top in tops)
            if found is None or not found and path == name and several:
                untested.append(line)
            elif not found:
                stale.append(line)
    return stale, untested
