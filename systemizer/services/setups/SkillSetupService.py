"""Puts the method where an AI agent finds it, and starts a systems folder."""
import datetime
import pathlib
import re
import shutil
import sys

import systemizer.services.registers.SystemRegistryService as register

CONSTANTS = pathlib.Path(__file__).resolve().parents[2] / "constants"
TEXTS = {"method": CONSTANTS / "methods" / "method.txt", "judge": CONSTANTS / "methods" / "judge.prompt.txt"}
EXAMPLES = CONSTANTS / "examples"
# Where Claude Code reads a user's own skills. Another agent takes the folder it reads as an argument.
SKILLS = "~/.claude/skills"


def text(name):
    return TEXTS[name].read_text(encoding="utf-8").strip()


def start():
    """Copies the worked examples into a new systems folder, dated today. One that already holds a register is left alone."""
    home = register.home()
    examples = (EXAMPLES / register.NAME).read_text(encoding="utf-8")
    home.mkdir(parents=True, exist_ok=True)
    try:
        # Mode x refuses a file that exists, so of two starts at once only one goes on.
        with open(home / register.NAME, "x", encoding="utf-8") as file:
            file.write(re.sub(r'("checked": ")[^"]*', rf"\g<1>{datetime.date.today()}", examples))
    except FileExistsError:
        sys.exit(f"{home} already holds a {register.NAME}. Nothing was changed.")
    shutil.copytree(EXAMPLES, home, dirs_exist_ok=True, ignore=shutil.ignore_patterns(register.NAME))
    print(f"started: {home}")


def install(folder=SKILLS):
    """Writes the skill that sends an agent to the method. Only the skill's own file is ever replaced."""
    target = pathlib.Path(folder).expanduser() / "systemizer" / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(CONSTANTS / "skills" / "skill.txt", target)
    print(f"installed: {target}")
