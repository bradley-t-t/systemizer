"""Starts Systemizer itself and the owner's own agent, with nobody there to answer either."""
import contextlib
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from systemizer.services.agents import AgentListService as listed
from systemizer.services.loops import LoopService as loops
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.upkeep import UpkeepStateService as state

PACKAGE = pathlib.Path(__file__).resolve().parents[2]
CLAUDE = "claude"
AGENT_SECONDS, PUBLISH_SECONDS, COMMAND_SECONDS = 2 * 3600, 900, 600
LOOK_SECONDS = 3
PROMPT = "{prompt}"
# How often the caller has a turn while an agent works.
TURN_SECONDS = 600
# Claude Code stops helpers ten minutes after a printed run's last message, which cuts long work off half done. 0 leaves AGENT_SECONDS as the only limit.
HELPERS_FINISH = {"CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0"}
# Publishing is a few fixed steps, which a smaller model does as well for less.
PUBLISH_MODEL = "sonnet"
# What publishing needs and nothing more, with the files to read and the receipt to write: an Edit rule covers a new file too. Anything else the session tries is refused, because nobody is there to ask.
PUBLISH_TOOLS = ("ToolSearch", "Artifact", "mcp__claude-artifacts")
# A sign-in made for scripts has no artifact tools and hides the owner's own, which does.
SCRIPT_SIGN_IN = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
# What a publish session is told of its own, on top of the owner's settings. It keeps no conversation, so none is left in the owner's list of
# sessions. It writes its receipt where it works: Claude Code would have it move to a worktree first, which its files are not in, and its
# rules let it write nothing but the receipt.
OWN_SETTINGS = json.dumps({"env": {"CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1"}, "worktree": {"bgIsolation": "none"}})
LOG_LENGTH = 20000
# Tells whatever is started that nobody is there, and that the upkeep carries alerts and approvals to the index.
ALONE = {"SYSTEMIZER_ALONE": "1", "SYSTEMIZER_CARRIES": "1"}
WORK, UNTRACKED, RECEIPT = ".systemizer-", "*\n", "receipt.json"
COLORS = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# The first line of every prompt, naming the run, which is how a count of what each scheduled job spends tells one run from another.
MARK = "[SCHEDULED TASK {}]\n"


class Failed(Exception):
    """A job that did not do its work, with the reason in words."""


def environment(**more):
    """The owner's own PATH as `install` saw it, since a timer starts with almost none."""
    here = state.here() or {}
    return {**os.environ, **here.get("homes", {}), **({"PATH": here["path"]} if here.get("path") else {}), **ALONE, **more}


def search_path():
    """Where Python finds this same copy of Systemizer, from any folder."""
    return os.pathsep.join(filter(None, [str(PACKAGE.parent), os.environ.get("PYTHONPATH")]))


def itself(*words, at=None):
    """Runs a command of this same copy of Systemizer and returns the finished process."""
    env = environment(PYTHONPATH=search_path())
    return subprocess.run([sys.executable, "-m", "systemizer", *words, "--at", str(at or register.home())], capture_output=True, text=True,
                          encoding="utf-8", cwd=register.repo(), env=env, stdin=subprocess.DEVNULL, timeout=COMMAND_SECONDS)


def last_words(done):
    said = COLORS.sub("", done.stderr.strip() or done.stdout.strip())
    return " ".join(said[-300:].split()) or f"it ended with {done.returncode} and said nothing"


def quoted(path):
    return subprocess.list2cmdline([str(path)]) if os.name == "nt" else shlex.quote(str(path))


def start_of(one):
    """The command that starts a known agent with nobody there, or None when this computer has no such program. It has each step reviewed
    in the owner's place where the agent can do that."""
    found = listed.on_path(one, environment()["PATH"])
    return f'{quoted(found)} {one["run"].replace("{kept}", str(state.folder()))}' if found else None


def agent():
    """The command that starts the owner's agent, or None when there is none. The prompt goes in on its standard input, or in a file whose
    path takes the place of {prompt}."""
    own = (state.here() or {}).get("agent")
    if own:
        return start_of(listed.named(own)) if listed.named(own) else own
    return next(filter(None, map(start_of, listed.known())), None)


def run(prompt, meanwhile=lambda: None, **told):
    """One run of the owner's agent, with `told` in its environment. `meanwhile` is called every few minutes until it ends. Returns its report."""
    command = agent()
    if not command:
        raise Failed("no agent was found; name yours with `systemizer install --agent <name or command>`. `systemizer agents` lists the names")
    name = re.sub(r"[^\w-]", "-", told.get(loops.RUN) or "systemizer")
    with prompt_file(command, MARK.format(name) + prompt) as (started, words):
        return finished(started, words, meanwhile, told)


@contextlib.contextmanager
def prompt_file(command, prompt):
    """The command and what goes in on its standard input, with the prompt in a file while it runs when the command asks for one."""
    if PROMPT not in command:
        yield command, prompt
        return
    state.folder().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="prompt-", dir=state.folder()) as place:
        file = pathlib.Path(place) / "prompt.md"
        file.write_text(prompt, encoding="utf-8")
        yield command.replace(PROMPT, str(file)), ""


def finished(command, words, meanwhile, told):
    ends = time.monotonic() + AGENT_SECONDS
    with subprocess.Popen(command, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                          cwd=register.repo(), env=environment(**HELPERS_FINISH, **told)) as agents_own:
        said = None
        while said is None:
            try:
                said = agents_own.communicate(words, timeout=max(1, min(TURN_SECONDS, ends - time.monotonic())))
            except subprocess.TimeoutExpired:
                if time.monotonic() >= ends:
                    agents_own.kill()
                    raise Failed(f"the agent was still working after {AGENT_SECONDS // 3600} hours and was stopped") from None
                words = None
                meanwhile()
            except BaseException:
                agents_own.kill()
                raise
        done = subprocess.CompletedProcess(command, agents_own.returncode, *said)
    if done.returncode:
        raise Failed(f"the agent stopped: {last_words(done)}")
    return done.stdout.strip()


def command(words, page):
    """Runs the owner's own publish command, with the page's path where it says {page}."""
    try:
        done = subprocess.run(words.replace("{page}", quoted(page)), shell=True, capture_output=True, text=True, encoding="utf-8", cwd=register.repo(),
                              env=environment(), stdin=subprocess.DEVNULL, timeout=COMMAND_SECONDS)
    except subprocess.TimeoutExpired:
        raise Failed(f"the publish command was still running after {COMMAND_SECONDS // 60} minutes and was stopped") from None
    if done.returncode:
        raise Failed(f"the publish command failed: {last_words(done)}")


def claude(*words):
    env = {name: value for name, value in environment().items() if name not in SCRIPT_SIGN_IN}
    found = shutil.which(CLAUDE, path=env["PATH"])
    if not found:
        raise Failed("Claude Code is not on this computer, and only it can publish to a Claude artifact")
    return subprocess.run([found, *words], capture_output=True, text=True, encoding="utf-8", cwd=register.repo(), env=env,
                          stdin=subprocess.DEVNULL, timeout=120)


def to_artifact(prompt, folder, values, name="systemizer-index-sync", done="version", limits=None):
    """Has Claude Code change one artifact as a prompt says and returns the receipt it wrote, which holds `done` when it worked. `claude -p` has no
    artifact tools, so this is a background session, and the receipt file is how it says that it is done."""
    if claude("auth", "status").returncode:
        # A session would start all the same and wait at its sign-in message until the time ran out.
        raise Failed("Claude Code is not signed in on this computer; run `claude auth login` once")
    end_session()
    result = folder / RECEIPT
    result.unlink(missing_ok=True)
    for slot, value in {**values, "FOLDER": folder, "RESULT": result}.items():
        prompt = prompt.replace(f"{{{{{slot}}}}}", str(value))
    begun = claude("--bg", "--name", name, "--model", PUBLISH_MODEL, "--settings", OWN_SETTINGS, *(limits or ("--permission-mode", "dontAsk")),
                   "--allowedTools", ",".join([*PUBLISH_TOOLS, f"Read(/{folder}/**)", f"Edit(/{result})"]), "--", prompt)
    started = re.search(r"backgrounded\W+([0-9a-f]{6,})", COLORS.sub("", begun.stdout))
    if begun.returncode or not started:
        raise Failed(f"Claude Code did not start: {last_words(begun)}")
    state.change(session=started[1])
    said = None
    try:
        said = receipt(result)
        return said
    finally:
        if not said or done not in said:
            # Nothing is left of the session after this, so what it did is kept for whoever looks into the failure.
            keep_log(started[1])
        end_session()


def end_session():
    """Stops and removes the publish session this computer started last, also when the run that started it was cut off."""
    session = (state.here() or {}).get("session")
    if not session:
        return
    for word in ("stop", "rm"):
        with contextlib.suppress(Failed, subprocess.TimeoutExpired):
            claude(word, session)
    state.change(session=None)


@contextlib.contextmanager
def workplace():
    """A folder of its own inside the owner's, for the files a publish session reads and writes. Claude Code refuses a folder it was never
    told to trust, and a temporary one never is. Git leaves this one out, and it is gone when the work is done."""
    for left in register.repo().glob(f"{WORK}*"):
        # A run that was cut off could not clear up. Only one publishes at a time.
        if (left / ".gitignore").is_file() and (left / ".gitignore").read_text(encoding="utf-8") == UNTRACKED:
            shutil.rmtree(left, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix=WORK, dir=register.repo()) as work:
        (pathlib.Path(work) / ".gitignore").write_text(UNTRACKED, encoding="utf-8")
        yield pathlib.Path(work).resolve()


def keep_log(session):
    with contextlib.suppress(Failed, OSError, subprocess.TimeoutExpired):
        words = COLORS.sub("", claude("logs", session).stdout)
        log_file().write_text(words[-LOG_LENGTH:], encoding="utf-8")


def log_file():
    """What the last publish session that failed did."""
    return state.folder() / f"{state.key()}-publish-failed.txt"


def receipt(path):
    ended = time.monotonic() + PUBLISH_SECONDS
    while time.monotonic() < ended:
        state.beat()
        time.sleep(LOOK_SECONDS)
        with contextlib.suppress(OSError, ValueError):
            held = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(held, dict):
                return held
    raise Failed(f"Claude Code did not say within {PUBLISH_SECONDS // 60} minutes that it had changed the artifact")
