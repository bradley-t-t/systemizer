"""Names the systems Systemizer comes with, which live in constants/defaults/systems.json as an owner's own do."""
import functools
import json
import pathlib

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "constants" / "defaults" / "systems.json"


@functools.lru_cache(maxsize=None)
def slugs():
    return tuple(system["slug"] for system in json.loads(SOURCE.read_text(encoding="utf-8"))["systems"])
