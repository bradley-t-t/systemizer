"""Puts the session hook in Claude Code's settings and takes it out: at the start of a session in the owner's repository, it
tells the agent what waits to be streamlined. Everything else in the settings is left as it is."""
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys

import systemizer.services.registers.SystemRegistryService as register

EVENT, SECONDS = "SessionStart", 60
# What marks a hook as this one, whatever folder it is for.
OURS = "systemizer"
# Left beside the skills when the owner turns the hook off, so an update does not turn it on again.
OFF = "hook.off"


def starts():
    """The words that start Systemizer, spelled in full because a hook or a timer may run without the user's own PATH. None when it
    runs from a folder of its own here and is not installed, since nothing else could start it."""
    found = shutil.which("systemizer")
    if found:
        return [found]
    return [sys.executable, "-m", "systemizer"] if importable() else None


def command():
    """The hook's command, or None when a session could not start it."""
    run = starts()
    if not run:
        return None
    words = [*run, "hook", "--at", str(register.home())]
    return " ".join(f'"{word}"' if " " in word else word for word in words) if os.name == "nt" else shlex.join(words)


def importable():
    """Whether this Python finds Systemizer from any folder, with nothing in the environment to help it."""
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    return not subprocess.run([sys.executable, "-c", "import systemizer"], cwd=pathlib.Path(sys.executable).anchor, env=env,
                              capture_output=True, check=False).returncode


def is_ours(hook, home=None):
    words = hook.get("command", "") if isinstance(hook, dict) else ""
    return OURS in words and " hook --at " in words and (home is None or str(home) in words)


def without(groups, home=None):
    """A list of hook groups with ours taken out, for one systems folder or for every one."""
    kept = []
    for group in groups:
        hooks = group.get("hooks") if isinstance(group, dict) else None
        if not isinstance(hooks, list) or not any(is_ours(hook, home) for hook in hooks):
            kept.append(group)
            continue
        rest = [hook for hook in hooks if not is_ours(hook, home)]
        kept += [{**group, "hooks": rest}] if rest else []
    return kept


def edited(path, change):
    """Writes the settings with their session hooks as `change` makes them. Settings that cannot be read are left alone, and said."""
    # The file may be a link into the user's own dotfiles.
    path = path.resolve()
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        hooks = settings.get("hooks", {})
        groups = hooks.get(EVENT, [])
        if not isinstance(groups, list):
            raise ValueError
    except (ValueError, AttributeError):
        print(f"left alone: {path} could not be read as settings, so the hook was not changed")
        return False
    fresh = change(groups)
    if fresh == groups:
        return True
    hooks = {**hooks, EVENT: fresh}
    if not fresh:
        del hooks[EVENT]
    settings = {**settings, "hooks": hooks}
    if not hooks:
        del settings["hooks"]
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f"{path.name}.systemizer-new")
    new.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if path.is_file():
        shutil.copymode(path, new)
    os.replace(new, path)
    return True


def turn_off(skills):
    if edited(skills.parent / "settings.json", without):
        (skills / "systems").mkdir(parents=True, exist_ok=True)
        (skills / "systems" / OFF).write_text("The owner turned the session hook off. `systemizer install --hook` turns it on.\n", encoding="utf-8")
        print("hook: off. Nothing is handed to a session until `systemizer install --hook`")


def turn_on(skills, asked=False):
    """Adds the hook for the systems folder in use. An owner who turned it off keeps it off until they ask for it."""
    off = skills / "systems" / OFF
    if off.exists() and not asked:
        print("hook: off, as you left it. `systemizer install --hook` turns it on")
        return
    if not (register.home() / register.NAME).is_file():
        print(f"hook: not added, because {register.home()} holds no {register.NAME}. Run this again from the repository that holds your systems")
        return
    run = command()
    if not run:
        print("hook: not added, because the systemizer command is not installed on this computer. Install it, then run this again")
        return
    off.unlink(missing_ok=True)
    ours = {"matcher": "startup", "hooks": [{"type": "command", "command": run, "timeout": SECONDS}]}
    path = skills.parent / "settings.json"
    if edited(path, lambda groups: [*without(groups, register.home()), ours]):
        print(f"hook: on, in {path}. When a session starts in {register.repo()}, it tells the agent about overlap and waste to fix. "
              "`systemizer install --no-hook` turns it off")
