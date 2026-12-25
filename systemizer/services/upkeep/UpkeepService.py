"""Runs the systems Systemizer comes with, each when it has something to do. A timer starts this every few minutes, so it ends at once
when nothing is due, and no agent starts for nothing."""
import contextlib
import datetime
import os
import sys
import time

from systemizer.services.chats import ChatRecordService as record
from systemizer.services.chats import CorrectionService as corrections
from systemizer.services.chats import SkillLessonService as skill_lessons
from systemizer.services.loops import LoopService as loops
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import slugs
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.routines import RoutineFailureService as failures
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import IndexSyncService as index
from systemizer.services.upkeep import NoticeCarryService as notices
from systemizer.services.upkeep import UpkeepStateService as state
from systemizer.services.upkeep.AgentRunService import Failed
from systemizer.services.upkeep.DefaultSystemService import hours, running

HOUR = 3600
DAY = 24 * HOUR
# A chart this many days past its last reading is read again, well before `check` counts it as unchecked.
READ_DAYS = 7
# After this many failures in a row a job is tried once a day, and `check` says so.
TRIES = 3
# How long a timer may be silent, or a job wait for the owner's own work, before `check` says so.
QUIET, WAITED = DAY, 7 * DAY
REPORT_LENGTH = 20000
ALONE = """

# This run

A timer started you in the owner's own checkout, and nobody is there. Bring the checkout up to date with its main branch first. Land what you change the way this repository lands any other work, and leave the checkout clean and on the branch you found it on. When you cannot land it, leave it on a branch of its own and say so."""


class Waits(Exception):
    """A job that is due and may not start yet, with the reason."""


def ready():
    """Refuses to start an agent on top of the owner's own unfinished work."""
    if register.git_out("rev-parse", "HEAD") is None:
        return
    if (register.git_out("status", "--porcelain", at=register.repo()) or "").strip():
        raise Waits("the repository holds work that is not committed")
    branch = (register.git_out("rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    trunk = (register.git_out("rev-parse", "--abbrev-ref", "origin/HEAD") or "").strip().removeprefix("origin/")
    if branch != trunk if trunk else branch not in ("main", "master"):
        raise Waits(f"the repository is on the branch {branch}")


def report(slug, words):
    file = state.folder() / f"{state.key()}-{slug}.txt"
    file.write_text(words[-REPORT_LENGTH:] + "\n", encoding="utf-8")
    return file


def meanwhile():
    """Keeps the published index in step while an agent works, which can take hours and holds up the timer's next start."""
    # Whatever goes wrong here, the agent's work goes on and the timer's next start tries again.
    with contextlib.suppress(Exception, SystemExit):
        state.change(tick=time.time())
        register.git_out("fetch", "--quiet", "origin", timeout=register.FETCH_SECONDS)
        if index.SLUG in running():
            carry_out(index.SLUG, False)
        if failures.SLUG in running():
            failures.look(running())


def due(slug, usual, last="ran"):
    """Whether it is time to run a default again: at the owner's own pace when they set one. `last` names the time it counts from."""
    own = hours(slug)
    return time.time() - state.job(slug).get(last, 0) >= (own * HOUR if own else usual)


def with_agent(slug, prompt, run=None):
    ready()
    own = (state.here() or {}).get("command")
    spelled = f" Where these words say `systemizer`, run `{own}` instead." if own else ""
    return f"done; its report is in {report(slug, agents.run(prompt + ALONE + spelled, meanwhile, **{loops.RUN: run or slug}))}"


def review(again):
    """Has every chart compared with its files: at the owner's own pace, or once a week at most and only when one is due."""
    oldest = min((system.get("checked") or "" for system in load()), default="9999")
    late = (datetime.date.today() - datetime.timedelta(days=READ_DAYS)).isoformat()
    if not again and (oldest > late and not hours("chart-review") or not due("chart-review", READ_DAYS * DAY)):
        return None
    done = agents.itself("judge")
    if done.returncode:
        raise Failed(agents.last_words(done))
    return with_agent("chart-review", done.stdout)


def daily(slug, command, again):
    """Hands an agent the prompt a command prints, once a day at most, or at the owner's own pace, and only when something waits."""
    if not again and not due(slug, DAY):
        return None
    done = agents.itself(command)
    if done.returncode:
        # The same exit says that nothing waits and that the register is broken.
        if "Nothing waits." in done.stderr:
            state.note(slug, ran=time.time())
            return None
        raise Failed(agents.last_words(done))
    return with_agent(slug, done.stdout)


def waiting_prompt(name, lines):
    return "\n".join([setup.prompt(name), "", "# What waits", "", f"The systems folder is {register.home()}.", *lines])


def repair(again):
    """Looks at every routine each time the timer runs, and starts an agent only for a fault that stayed."""
    failures.hear()
    kept, stuck, done = failures.look(running()), None, None
    waits = failures.to_repair(kept)
    if waits and not agents.agent():
        stuck = "No agent is on this computer to repair it."
    elif waits:
        try:
            done = with_agent(failures.SLUG, waiting_prompt("failures", failures.facts(waits)))
            failures.tried(waits, state.folder().joinpath(f"{state.key()}-{failures.SLUG}.txt").read_text(encoding="utf-8"))
        except Waits:
            failures.tell(kept)
            raise
        except Failed as why:
            # Counted as a try and no failure of this job, or it would rest and stop looking at every other routine.
            failures.tried(waits, str(why), cut=True)
    failures.tell(failures.held(), stuck)
    return done


def once_a_day(slug, name, facts, left, again):
    """Hands an agent what `facts` finds, once a day at most, and fails when the agent left some of it."""
    if not again and not due(slug, DAY):
        return None
    lines = facts()
    if not lines:
        state.note(slug, ran=time.time())
        return None
    try:
        done = with_agent(slug, waiting_prompt(name, lines))
    finally:
        # It holds the owner's own words, so it is here only as long as an agent reads it.
        record.given(slug).unlink(missing_ok=True)
    missed = left()
    if missed:
        raise Failed(f"the agent ended early: {missed}")
    return done


def correct(again):
    return once_a_day(corrections.SLUG, "corrections", lambda: corrections.facts("streamlining" not in running()), corrections.left, again)


def learn(again):
    return once_a_day(skill_lessons.SLUG, "skills", lambda: skill_lessons.facts(corrections.SLUG in running()), skill_lessons.left, again)


def printed(command):
    done = agents.itself(command)
    if done.returncode:
        raise Failed(agents.last_words(done))
    return done.stdout


def build_loops(again):
    """Has a second reader rule on the loops that were built or turned down, or an agent build the ones that are missing. Each is an
    agent of its own, once a day at most or at the owner's own pace, and only when something waits for it."""
    slug = loops.SLUG
    loops.mark_waiting()
    if loops.to_rule() and (again or due(slug, DAY, "ruled")):
        said = with_agent(slug, printed("prove"), run="second-reader")
        state.note(slug, ruled=time.time())
        return said
    if not loops.waiting() or not again and (not due(slug, DAY, "built") or loops.idle()):
        return None
    before = loops.seen(loops.waiting())
    said = with_agent(slug, printed("loops"))
    state.note(slug, built=time.time())
    register.held.cache_clear()
    loops.mark_idle(before)
    return said


JOBS = {notices.SLUG: notices.carry, failures.SLUG: repair, corrections.SLUG: correct, skill_lessons.SLUG: learn, index.SLUG: index.sync, "chart-review": review, "streamlining": lambda again: daily("streamlining", "streamline", again),
        "use-check": lambda again: daily("use-check", "use", again), loops.SLUG: build_loops}


def resting(job):
    return job.get("fails", 0) >= TRIES and time.time() - job.get("tried", 0) < DAY


def carry_out(slug, again):
    """Runs one job unless it is running already, and keeps how it went. Returns whether it is well."""
    with state.only_one(slug) as mine:
        job = state.job(slug)
        if not mine or resting(job) and not again:
            return True
        now = time.time()
        try:
            did = JOBS[slug](again)
        except Waits as why:
            state.note(slug, waits=str(why), since=job.get("since", now))
            print(f"{slug}: waits, because {why}")
            return True
        except (Failed, Refused, OSError, SystemExit, ValueError, agents.subprocess.SubprocessError) as why:
            state.note(slug, ok=False, said=str(why), tried=now, fails=job.get("fails", 0) + 1)
            print(f"{slug}: failed. {why}", file=sys.stderr)
            return False
        if did:
            state.note(slug, ok=True, said=did, ran=now, tried=now, fails=None, waits=None, since=None)
            print(f"{slug}: {did}")
        elif job.get("fails") or job.get("waits"):
            state.note(slug, ok=True, said="nothing left to do", fails=None, waits=None, since=None)
        elif again:
            print(f"{slug}: nothing to do")
        return True


def upkeep(only=None):
    """Runs every default that is due, or one by name whether it is due or not. 1 when one failed."""
    if only and only not in slugs():
        sys.exit(f"{only} is not a default system. They are {', '.join(slugs())}.")
    if state.here() is None:
        sys.exit("No upkeep is set up for this systems folder on this computer. Run `systemizer install`.")
    state.change(tick=time.time())
    register.git_out("fetch", "--quiet", "origin", timeout=register.FETCH_SECONDS)
    mine = running()
    if only and only not in mine:
        sys.exit(f"{only} does not run on this computer. `systemizer install --with {only}` switches it on, and `--here` moves the upkeep here.")
    with alone():
        well = [carry_out(slug, bool(only)) for slug in mine if only in (None, slug)]
        # Last, so that what this run raised is on the index at once.
        well.append(carry_out(notices.SLUG, False))
    return 0 if all(well) else 1


@contextlib.contextmanager
def alone():
    """Marks this process, as it marks every agent it starts, as one with nobody there."""
    before = {name: os.environ.get(name) for name in agents.ALONE}
    os.environ.update(agents.ALONE)
    try:
        yield
    finally:
        for name, value in before.items():
            os.environ.pop(name) if value is None else os.environ.update({name: value})


def faults():
    """What is wrong with this computer's upkeep, one line each, or None when none is set up here."""
    here = state.here()
    mine = running() if here else []
    if not mine:
        return None
    now, out = time.time(), []
    if now - here.get("tick", here.get("set", now)) > QUIET:
        out.append("the timer has not run for a day; run `systemizer install` to set it again")
    for slug in [*mine, notices.SLUG]:
        job = state.job(slug)
        if job.get("fails", 0) >= TRIES:
            out.append(f"{slug} failed {job['fails']} times in a row: {job.get('said')}")
        if job.get("waits") and now - job["since"] > WAITED:
            out.append(f"{slug} has waited over a week, because {job['waits']}")
    if loops.SLUG in mine:
        out += loops.stuck()
    return out


def syncs_here():
    """Whether this computer keeps the published page in step on its own."""
    return bool(state.here() and index.chosen() and index.SLUG in running())
