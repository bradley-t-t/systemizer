"""Sets up the systems Systemizer comes with: their entries and charts in the owner's register, and the timer that runs them."""
import os
import shlex
import sys
import time

from systemizer.services.agents import AgentListService as listed
from systemizer.services.charts.SystemStoredChartService import draw_new
from systemizer.services.chats import ChatReadService as reader
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import DefaultSystemService as defaults
from systemizer.services.upkeep import IndexPageService as index_page
from systemizer.services.upkeep import IndexSyncService as index_sync
from systemizer.services.upkeep import TimerService as timer
from systemizer.services.upkeep import UpkeepStateService as state
from systemizer.services.upkeep import WatchService as watch

# What reads the owner's own conversations, which they have to hear of.
READ_CHATS = ("owner-corrections", "skill-lessons")
NEED_AGENT = ("chart-review", "streamlining", "use-check", "routine-failure-door", "loop-builder", "result-check", *READ_CHATS)


def install(given, here=False):
    """Adds what is new, sets what the owner asked for and says what runs. Done again, it changes nothing but what is asked."""
    if not (register.home() / register.NAME).is_file():
        print(f"default systems: not added, because {register.home()} holds no {register.NAME}. Run this again from the repository that holds your systems")
        return
    faults = malformed(register.registry())
    if faults:
        sys.exit("\n".join(["default systems: not added, because the register cannot be read:", *faults]))
    turn_on, turn_off = defaults.chosen(given.get("with"), "--with"), defaults.chosen(given.get("without"), "--without")
    added, lines = defaults.put(turn_on, turn_off, here, defaults.paces(given.get("hours")))
    if added:
        draw_new(added)
        print(f"default systems: added {', '.join(added)} to {register.home() / register.NAME}. Commit it with the drawings")
    print(*lines, sep="\n", end="\n" * bool(lines))
    if worktree():
        print("timer: not set, because this is a worktree for one change. Once it has landed, run this again in the repository's own folder")
        return
    keep(given)
    run_them()


def worktree():
    """Whether the systems folder is in a linked worktree, which is gone after its change and would leave its timer behind."""
    own, shared = (register.git_out("rev-parse", "--path-format=absolute", which, at=register.repo()) for which in ("--git-dir", "--git-common-dir"))
    return own != shared


def keep(given):
    """Keeps what this computer needs to know, and never drops what it was told before."""
    known = state.here() or {}
    asked = {name: given[name] for name in ("agent", "publish", "command") if name in given}
    shown = index_page.chosen(given.get("page"), given.get("also-at"))
    state.change(path=os.environ.get("PATH", ""), set=time.time(), homes=listed.moved() or None, **shown, **{name: None if value == "off" else value for name, value in asked.items()})
    # Whoever installs again may have fixed what made a job rest.
    for slug in (state.here() or {}).get("jobs", {}):
        state.note(slug, fails=None)
    # Naming an artifact as the index and running this is the owner's choice of where the page goes.
    index_sync.adopt()
    stamped = index_sync.published_before()
    if stamped and "page" not in state.job(index_sync.SLUG) and not known:
        state.note(index_sync.SLUG, page=stamped, to=index_sync.chosen())


def run_them():
    mine, held = defaults.running(), register.registry().get(defaults.FIELD, {})
    on = [slug for slug in defaults.slugs() if held.get(slug) == "on"]
    if not mine:
        # The watch goes first, or it would set the timer again.
        watch.place(None)
        timer.place(None)
        show()
        why = "none is switched on" if not on else "another computer runs them. `systemizer install --here` moves them to this one"
        print(f"timer: not set, because {why}")
        return
    run = timer.words((state.here() or {}).get("command"))
    if not run:
        print("timer: not set, because the systemizer command is not installed on this computer. Install it, then run this again")
        return
    fault = timer.place(run)
    if fault:
        print(f"timer: could not be set: {fault}. Have this run every {timer.MINUTES} minutes yourself: {shlex.join(run)}")
    else:
        print(f"timer: every {timer.MINUTES} minutes, for {', '.join(mine)}. `systemizer install --without <names>` switches any of them off")
    unwatched = watch.place(run)
    state.change(watched=time.time(), unwatched=unwatched)
    print(f"watch: could not be set: {unwatched}. Nothing on this computer would notice the timer stopping" if unwatched else
          "watch: every hour, on a timer of its own. It starts the upkeep again when it has stopped, and tells you when it cannot")
    show()
    target = index_sync.chosen()
    if index_sync.SLUG in mine and target:
        print(f"index-sync: publishes to {target}")
    need = [slug for slug in NEED_AGENT if slug in mine]
    if need:
        command = agents.agent()
        print(f"{', '.join(need)}: run on your own AI plan or model, through `{command}`, only when something waits" if command else
              f"{', '.join(need)}: need an agent, and none was found. Name yours with `--agent <name or command>`. `systemizer agents` lists the names")
        one = listed.of(command)
        if one and not one["approves"]:
            print(f"{one['name']}: has no review of its own for a run with nobody there, so it carries out every step it decides on")
    read, chats = [slug for slug in READ_CHATS if slug in mine], [one["name"] for one in listed.known() if reader.files(one)]
    if read and chats:
        print(f"{', '.join(read)}: read your {', '.join(chats)} chats on this computer. What they keep stays outside every repository. "
              f"`systemizer install --without {','.join(read)}` switches them off")


def show():
    """Opens the index on this computer, or closes it, and says where it is."""
    try:
        with state.only_one(index_page.SLUG) as mine:
            if mine:
                index_page.keep(again=True)
    except agents.Failed as why:
        print(f"index: not open, because {why}")
        return
    if index_page.address():
        also = (state.here() or {}).get("also")
        print(f"index: {index_page.address()}{f', and https://{also}' if also else ''}. Your systems, alerts and approvals are there, and it stays open. "
              "`systemizer install --page off` closes it")
