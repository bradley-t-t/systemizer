"""Puts the method where an AI agent finds it, and starts a systems folder."""
import datetime
import hashlib
import pathlib
import re
import shutil
import sys

import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.agents import AgentListService as listed
from systemizer.services.registers.DefaultListService import SOURCE, slugs
from systemizer.services.setups import HookSetupService as session_hook
from systemizer.services.upkeep.DefaultSystemService import with_map

CONSTANTS = pathlib.Path(__file__).resolve().parents[2] / "constants"
TEXTS = {"method": CONSTANTS / "methods" / "method.txt", "judge": CONSTANTS / "methods" / "judge.prompt.txt",
         "recheck": CONSTANTS / "methods" / "recheck.prompt.txt",
         "streamline": CONSTANTS / "methods" / "streamline.prompt.txt", "use": CONSTANTS / "methods" / "use.prompt.txt",
         "failures": CONSTANTS / "methods" / "failures.prompt.txt", "corrections": CONSTANTS / "methods" / "corrections.prompt.txt",
         "skills": CONSTANTS / "methods" / "skills.prompt.txt",
         "results": CONSTANTS / "methods" / "results.prompt.txt", "result-repairs": CONSTANTS / "methods" / "result-repairs.prompt.txt",
         "loops": CONSTANTS / "methods" / "loops.prompt.txt", "prove": CONSTANTS / "methods" / "prove.prompt.txt"}
# The one copy of the skills is .skills at the top of the repository. An installed package carries it as constants/skills.
SOURCES = (CONSTANTS.parents[1] / ".skills", CONSTANTS / "skills")
# Only a file with this line is one install may replace: a user may have a skill of their own called "system".
OURS = "`systemizer install` writes it from https://github.com/bradley-t-t/systemizer"
# The skill was first called "systemizer". Left beside the new ones, an agent would find the same skill twice.
FORMER, FORMER_HASH = "systemizer", "17b81d782bf6366142f46fc98514bbb13eae6c1ebc5806aa87823d1c0256f6de"


def text(name):
    return TEXTS[name].read_text(encoding="utf-8").strip()


def prompt(name):
    """A prompt with what this setup adds to it: a file of the same name in the systems folder, such as judge.txt."""
    own = register.home() / f"{name}.txt"
    added = own.read_text(encoding="utf-8").strip() if own.is_file() else ""
    return "\n\n".join([text(name), *(["# What this setup adds", added] if added else [])])


def start():
    """Starts a systems folder with the systems Systemizer comes with, dated today. One that already holds a register is left alone."""
    home = register.home()
    shipped = re.sub(r'("checked": ")[^"]*', rf"\g<1>{datetime.date.today()}", SOURCE.read_text(encoding="utf-8"))
    # Named as on, or `install` would take them for systems of the owner's own.
    fresh = with_map(shipped, dict.fromkeys(slugs(), "on"))
    home.mkdir(parents=True, exist_ok=True)
    try:
        # Mode x refuses a file that exists, so of two starts at once only one goes on.
        with open(home / register.NAME, "x", encoding="utf-8") as file:
            file.write(fresh)
    except FileExistsError:
        sys.exit(f"{home} already holds a {register.NAME}. Nothing was changed.")
    shutil.copytree(SOURCE.parent, home, dirs_exist_ok=True, ignore=shutil.ignore_patterns(register.NAME))
    print(f"started: {home}")


def skills():
    """Each skill's name and its file, which is plain text here and becomes SKILL.md where an agent reads it."""
    source = next(folder for folder in SOURCES if folder.is_dir())
    return {file.parent.name: file for file in sorted(source.glob("*/SKILL.txt"))}


def install(folder=None, hook=None, agents=(None,)):
    """Writes the skills that send an agent to the method, where each of these agents reads its own, or in one folder the owner named. None
    among them is an agent that is not on the list, for which the shared folder is the best guess. Nothing else in a folder is touched, and a skill of the user's own with the same name stops it before anything is written. `hook` is
    True to turn the session hook on, False to turn it off, and None to leave the owner's choice."""
    named = pathlib.Path(folder).expanduser() if folder else None
    homes = [named] if named else list(dict.fromkeys(map(listed.skills, agents)))
    targets = {home / name / "SKILL.md": file for home in homes for name, file in skills().items()}
    taken = [str(target) for target in targets if target.exists() and OURS not in target.read_text(encoding="utf-8")]
    if taken:
        sys.exit("\n".join(["Nothing was written. Systemizer did not write these skills, so move or rename them first:", *taken]))
    for target, file in targets.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
        print(f"installed: {target}")
    for home in homes:
        retire(home / FORMER / "SKILL.md")
    for one in [session_hook.CLAUDE] if named else filter(None, agents):
        if hook is False:
            session_hook.turn_off(named, one)
        elif hook or not named:
            session_hook.turn_on(named, one, asked=bool(hook))


def outdated():
    """Whether a skill Systemizer wrote for any agent here is not the one this version writes."""
    held = {home / name / "SKILL.md": file.read_text(encoding="utf-8") for home in listed.skill_folders() for name, file in skills().items()}
    return any(target.is_file() and OURS in (words := target.read_text(encoding="utf-8")) and words != own for target, own in held.items())


def retire(file):
    """Removes the skill under its former name, unless somebody has changed it."""
    if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != FORMER_HASH:
        return
    file.unlink()
    if not any(file.parent.iterdir()):
        file.parent.rmdir()
    print(f"removed: {file}, now called systems")
