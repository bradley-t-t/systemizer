"""Loads ExtensionService.py from the systems folder, where a setup adds what only it needs. Without the file, nothing is added.

It may define any of these functions:
  counts(systems, at_door)   {count: [a line for each fault]}, added to `check`, and to `door` when `at_door` is true; lines under a
                             count the engine has join it
  stale(systems)             (gone, untested) lines for the `files` paths, in place of the engine's own look
  texts(names)               {`files` line: the file's text, "" when it is gone, or None when it could not be asked} for the files the engine
                             cannot reach, such as another computer's; a proof that rests on them is watched only with this
  own_path(name)             the repository path a `files` line stands for, or None
  other_names()              {repository path: another name its file goes by}, such as where it is installed
  judged_by()                more repository paths that say how charts are judged, which a review of them may not change
  unlinked(systems, joined)  more missing links, one line each; `joined` holds a frozenset of two slugs for each pair a chart links"""
import functools
import importlib.util
import sys

from systemizer.services.registers import SystemRegistryService as register

NAME = "ExtensionService.py"
WAYS = ("counts", "stale", "texts", "own_path", "other_names", "judged_by", "unlinked")


@functools.lru_cache(maxsize=None)
def loaded(path):
    spec = importlib.util.spec_from_file_location("systemizer_extension", path)
    module = importlib.util.module_from_spec(spec)
    # It may import the files beside it.
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    return module


def added(way):
    """The setup's own function of this name, or None."""
    path = register.home() / NAME
    return getattr(loaded(path), way, None) if path.is_file() else None
