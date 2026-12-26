"""Reads the files a proof rests on, wherever this computer can reach them, with no agent."""
import os
import pathlib

from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemExtensionService import added
from systemizer.services.registers.SystemPlaceService import FIELD, HERE, IN_WORDS, TRUNKS, elsewhere, named

# A file past this size is a log or data, and a script that looks often leaves it alone.
MOST_BYTES = 4_000_000


def on_disk(path):
    """A file's text from the repository, the private folder that mirrors it or this computer, or None when it is in none of them."""
    parts = []
    for top in register.tops():
        file = top / os.path.expanduser(path)
        if file.is_file() and file.stat().st_size <= MOST_BYTES:
            parts.append(file.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(dict.fromkeys(parts)) if parts else None


def on_main(name, path):
    """A file's text on the main branch of another repository, "" when it is gone from there, or None with no checkout here."""
    if not elsewhere(name, path):
        return None if elsewhere(name, path) is None else ""
    folders = [folder for folder in (pathlib.Path(one).expanduser() for one in register.registry()[FIELD][name]) if folder.is_dir()]
    return next((text for folder in folders for trunk in TRUNKS for text in [register.git_out("show", f"{trunk}:{path}", at=folder)] if text is not None), None)


def text(line):
    """What one `files` line says, "" when the file is gone, or None when this computer cannot tell."""
    if line.startswith(IN_WORDS):
        return None
    name, path = named(line)
    if name and HERE not in register.registry()[FIELD][name]:
        return on_main(name, path)
    try:
        held = on_disk(path)
    except OSError:
        return None
    # A path in this repository is here or gone. Any other may be on another computer.
    return "" if held is None and (name or not path.startswith(("~", "/")) and FIELD not in register.registry()) else held


def texts(lines):
    """{line: its text} for all of them. What the engine cannot reach is asked of the setup's own `texts`, all in one call."""
    found = {line: text(line) for line in lines}
    rest, own = [line for line, held in found.items() if held is None], added("texts")
    return {**found, **{line: held for line, held in (own(rest) if own and rest else {}).items() if line in found}}


def is_private(line):
    """Whether only the private folder holds the file, so not even its name may reach the repository."""
    name, path = named(line)
    home = register.private_home() if register.AT["private"] else None
    if home is None or name and HERE not in register.registry()[FIELD][name]:
        return False
    file = pathlib.Path(os.path.expanduser(path))
    if file.is_absolute():
        return file.resolve().is_relative_to(home) or bool(register.private_top()) and file.resolve().is_relative_to(register.private_top())
    return not (register.repo() / file).exists() and any((top / file).exists() for top in register.tops()[1:])
