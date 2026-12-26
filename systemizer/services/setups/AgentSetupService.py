"""Sets an agent up to work with the owner's systems: its skills, its session hook and its connector. Which ones were set up is kept for
this computer, so an update reaches them all."""
import json
import os
import subprocess
import sys

from systemizer.services.agents import AgentListService as listed
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.setups import HookSetupService as session_hook
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import UpkeepStateService as state

SECONDS = 120
TRIED = {"account": "Run with an account", "stand-in": "Run on a Mac against a stand-in model", "documentation": "Set up from its documentation and not run"}


def running(asked=None):
    """(the agent that runs the jobs, or None, and whether the owner named one that is not on the list)."""
    own = asked or (state.here() or {}).get("agent")
    if own and own != "off":
        one = listed.named(own) or listed.of(own)
        return one or listed.first(), one is None
    return listed.first(), False


def set_up(asked=None):
    """The agents `install` writes for: the one that runs the jobs and each one the owner connected. None stands for one not on the list."""
    one, strange = running(asked)
    linked = [listed.named(slug) for slug in (state.here() or {}).get("agents", [])]
    found = {known["slug"]: known for known in [one, *linked] if known}
    return [*([None] if strange or not found else []), *found.values()]


def named(slug):
    one = listed.named(slug) or listed.of(slug)
    return one or sys.exit(f"{slug} is not an agent Systemizer knows. They are {', '.join(one['slug'] for one in listed.known())}. "
                           "For any other, see `systemizer install --agent <command>`.")


def server():
    """The words that start the connector for the systems folder in use."""
    run = session_hook.starts() or sys.exit("The systemizer command is not installed on this computer. Install it, then run this again.")
    return [*run, "connector", "--at", str(register.home())]


def spelled(words):
    """An agent's own words for adding a connector, with the server's in their place."""
    run, out = server(), []
    for word in words:
        if word == "{server}":
            out += run
        elif "{argument}" in word:
            out += [word.replace("{argument}", part) for part in run[1:]]
        else:
            out.append(word.replace("{program}", run[0]))
    return out


def ran(one, words):
    """Runs one of the agent's own commands. Returns why it failed, or None."""
    program = listed.on_path(one)
    if not program:
        return f"{one['command']} is not on this computer"
    try:
        done = subprocess.run([program, *words], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=register.repo(),
                              stdin=subprocess.DEVNULL, timeout=SECONDS)
    except subprocess.TimeoutExpired:
        return f"it was still running after {SECONDS} seconds"
    return agents.last_words(done) if done.returncode else None


def in_file(one, entry):
    """Writes the connector in an agent's own file, or takes it out when `entry` is None. Returns why it could not, or None."""
    path, at = (listed.home(one) / one["connect"]["file"]).resolve(), one["connect"]["at"]
    try:
        settings = json.loads(path.read_text(encoding="utf-8") or "{}") if path.is_file() else {}
        fresh = session_hook.put(settings, at, entry)
    except (ValueError, AttributeError):
        return f"{path} could not be read"
    if fresh != settings:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = path.with_name(f"{path.name}.systemizer-new")
        new.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if path.is_file():
            new.chmod(path.stat().st_mode)
        os.replace(new, path)
    return None


def plug_in(one):
    if isinstance(one["connect"], dict):
        run = server()
        return in_file(one, {"command": run[0], "args": run[1:]})
    # Most agents refuse to add a name they hold already.
    if one["disconnect"]:
        ran(one, one["disconnect"])
    return ran(one, spelled(one["connect"]))


def unplug(one):
    if isinstance(one["connect"], dict):
        return in_file(one, None)
    return ran(one, one["disconnect"]) if one["disconnect"] else f"it has no command for that, so take `systemizer` out of its own settings in {listed.home(one)}"


def connect(slug, hook=None):
    """Sets one agent up beside the one that runs the jobs."""
    one = named(slug)
    if not (register.home() / register.NAME).is_file():
        sys.exit(f"{register.home()} holds no {register.NAME}. Run this from the repository that holds your systems.")
    if not listed.on_path(one):
        sys.exit(f"{one['command']} is not on this computer, so {one['name']} was not connected.")
    setup.install(hook=hook, agents=[one])
    fault = plug_in(one)
    state.change(agents=sorted({*(state.here() or {}).get("agents", []), one["slug"]}))
    print(f"connector: could not be added to {one['name']}: {fault}" if fault else f"connector: added to {one['name']}. It starts with its next session")
    return 1 if fault else 0


def disconnect(slug):
    """Takes the session hook and the connector out of one agent. The skills stay, since other agents read the same folder."""
    one = named(slug)
    session_hook.take_out(one)
    fault = unplug(one)
    state.change(agents=[other for other in (state.here() or {}).get("agents", []) if other != one["slug"]] or None)
    print(f"connector: could not be taken out of {one['name']}: {fault}" if fault else f"{one['name']}: its session hook and connector are out")
    return 1 if fault else 0


def list_all():
    """Prints every agent on the list, what Systemizer sets up for it and how it stands on this computer."""
    command, linked = agents.agent(), (state.here() or {}).get("agents", [])
    runs = listed.of(command)
    for one in listed.known():
        can = ["jobs", "skills", *["session hook"] * ("hook" in one), "connector", *["reads its chats"] * ("chats" in one)]
        stands = [*["runs the jobs"] * (one is runs), *["connected"] * (one["slug"] in linked)] or ["here" if listed.on_path(one) else "not on this computer"]
        print(f"{one['slug']}: {one['name']} by {one['maker']}, {', '.join(stands)}. It has {', '.join(can)}. {TRIED[one['tried']]}.")
    print(f"The jobs start with: {command}" if command else "No agent is here to run the jobs. Name one with `systemizer install --agent <name or command>`.")
