"""Puts the session hook in an agent's settings and takes it out: at the start of a session in the owner's repository, it tells the agent
what waits to be streamlined. Everything else in the settings is left as it is."""
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tomllib

import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.agents import AgentListService as listed

CLAUDE = listed.named("claude")
# What marks a hook as this one, whatever folder it is for.
OURS = "systemizer"
# Left beside the skills when the owner turns the hook off, so an update does not turn it on again.
OFF = "hook.off"
HOOK = re.compile(r" hook( [a-z]+)? --at ")
# One entry of a TOML list of hooks, which is edited as text to keep the owner's own lines and comments.
TOML_HOOK = re.compile(r"\n?^\[\[hooks\]\]\n(?:[A-Za-z_\"].*\n?)*", re.M)


def starts():
    """The words that start Systemizer, spelled in full because a hook or a timer may run without the user's own PATH. None when it
    runs from a folder of its own here and is not installed, since nothing else could start it."""
    found = shutil.which("systemizer")
    if found:
        return [found]
    return [sys.executable, "-m", "systemizer"] if importable() else None


def command(one):
    """The hook's command for one agent, or None when a session could not start it. An agent that reads the usual answer is not named in it."""
    run = starts()
    if not run:
        return None
    words = [*run, "hook", *([one["slug"]] if "says" in one["hook"] else []), "--at", str(register.home())]
    return " ".join(f'"{word}"' if " " in word else word for word in words) if os.name == "nt" else shlex.join(words)


def importable():
    """Whether this Python finds Systemizer from any folder, with nothing in the environment to help it."""
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    return not subprocess.run([sys.executable, "-c", "import systemizer"], cwd=pathlib.Path(sys.executable).anchor, env=env,
                              capture_output=True, check=False).returncode


def is_ours(hook, home=None):
    words = hook.get("command", "") if isinstance(hook, dict) else ""
    return bool(isinstance(words, str) and OURS in words and HOOK.search(words)) and (home is None or str(home) in words)


def without(entries, home=None):
    """A list of hooks with ours taken out, for one systems folder or for every one. Some agents keep hooks in groups."""
    kept = []
    for entry in entries:
        hooks = entry.get("hooks") if isinstance(entry, dict) else None
        if not isinstance(hooks, list):
            kept += [] if is_ours(entry, home) else [entry]
        elif not any(is_ours(hook, home) for hook in hooks):
            kept.append(entry)
        else:
            rest = [hook for hook in hooks if not is_ours(hook, home)]
            kept += [{**entry, "hooks": rest}] if rest else []
    return kept


def put(settings, at, entries):
    """The settings with the list at these keys replaced, and nothing empty left behind."""
    key, rest = at[0], at[1:]
    inner = put(settings.get(key, {}), rest, entries) if rest else entries
    return {**settings, key: inner} if inner else {name: value for name, value in settings.items() if name != key}


def fresh_toml(text, entries):
    """A TOML file with our hooks replaced, or None when that cannot be done without rewriting the owner's own lines."""
    kept = TOML_HOOK.sub(lambda found: "" if is_ours(tomllib.loads(found[0])["hooks"][0]) else found[0], text).rstrip("\n")
    mine = [entry for entry in entries if is_ours(entry)]
    for entry in mine:
        lines = [f"{name} = {json.dumps(value, ensure_ascii=False)}" for name, value in entry.items()]
        kept = "\n".join([*([kept, ""] if kept else []), "[[hooks]]", *lines])
    try:
        return f"{kept}\n" if tomllib.loads(kept).get("hooks", []) == [*without(entries), *mine] else None
    except tomllib.TOMLDecodeError:
        return None


def edited(path, one, change):
    """Writes an agent's settings with their session hooks as `change` makes them. Settings that cannot be read are left alone, and said."""
    # The file may be a link into the user's own dotfiles.
    path, at, toml = path.resolve(), one["hook"]["at"], path.suffix == ".toml"
    try:
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        held = settings = (tomllib.loads(text) if toml else json.loads(text)) if text.strip() else one["hook"].get("new", {})
        for key in at:
            held = held.get(key, [] if key == at[-1] else {})
        if not isinstance(held, list):
            raise ValueError
        entries = change(held)
        if entries == held:
            return True
        words = fresh_toml(text, entries) if toml else json.dumps(put(settings, at, entries), ensure_ascii=False, indent=2) + "\n"
        if words is None:
            raise ValueError
    except (ValueError, AttributeError):
        print(f"left alone: {path} could not be read as settings, so the hook was not changed")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f"{path.name}.systemizer-new")
    new.write_text(words, encoding="utf-8")
    if path.is_file():
        shutil.copymode(path, new)
    os.replace(new, path)
    return True


def settings_file(one, folder=None):
    """The file an agent reads its hooks from. A skills folder the owner named has its settings beside it, as Claude Code keeps them."""
    return (folder.parent if folder else listed.home(one)) / one["hook"]["file"]


def turn_off(folder=None, one=CLAUDE):
    """Takes the hook out for every systems folder, and keeps it out."""
    skills = folder or listed.skills(one)
    if "hook" not in one or not edited(settings_file(one, folder), one, without):
        return
    (skills / "systems").mkdir(parents=True, exist_ok=True)
    (skills / "systems" / OFF).write_text("The owner turned the session hook off. `systemizer install --hook` turns it on.\n", encoding="utf-8")
    print("hook: off. Nothing is handed to a session until `systemizer install --hook`")


def take_out(one):
    """Takes the hook for the systems folder in use out of one agent's settings."""
    return "hook" not in one or edited(settings_file(one), one, lambda entries: without(entries, register.home()))


def turn_on(folder=None, one=CLAUDE, asked=False):
    """Adds the hook for the systems folder in use. An owner who turned it off keeps it off until they ask for it."""
    if "hook" not in one:
        print(f"hook: none, because {one['name']} has no way for one to tell the agent something. What waits is on your index, and in `systemizer hints`")
        return
    off = (folder or listed.skills(one)) / "systems" / OFF
    if off.exists() and not asked:
        print("hook: off, as you left it. `systemizer install --hook` turns it on")
        return
    if not (register.home() / register.NAME).is_file():
        print(f"hook: not added, because {register.home()} holds no {register.NAME}. Run this again from the repository that holds your systems")
        return
    run = command(one)
    if not run:
        print("hook: not added, because the systemizer command is not installed on this computer. Install it, then run this again")
        return
    off.unlink(missing_ok=True)
    ours, path = listed.filled(one["hook"]["entry"], {"hook": run}), settings_file(one, folder)
    if edited(path, one, lambda entries: [*without(entries, register.home()), ours]):
        note = one["hook"].get("note")
        print(f"hook: on, in {path}. When a session starts in {register.repo()}, it tells the agent about overlap and waste to fix. "
              f"`systemizer install --no-hook` turns it off{f'. {note}' if note else ''}")
