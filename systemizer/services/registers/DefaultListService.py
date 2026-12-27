"""Names the systems Systemizer comes with, which live in constants/defaults/systems.json as an owner's own do."""
import functools
import json
import pathlib

from systemizer.services.registers import SystemRegistryService as register

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "constants" / "defaults" / "systems.json"


@functools.lru_cache(maxsize=None)
def slugs():
    return tuple(system["slug"] for system in json.loads(SOURCE.read_text(encoding="utf-8"))["systems"])


def switched_on():
    """The defaults `upkeep` watches: every one the register's `defaults` does not switch off. One switched off is the owner's own
    system of that name, and is looked at like any other."""
    held = register.registry().get("defaults", {})
    return tuple(slug for slug in slugs() if held.get(slug) != "off")
