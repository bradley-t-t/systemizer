"""Runs the systems Systemizer comes with, each when it has something to do. A timer starts this every few minutes, so it ends at once
when nothing is due, and no agent starts for nothing."""
import contextlib
import datetime
import hashlib
import os
import sys
import time

from systemizer.services.chats import ChatRecordService as record
from systemizer.services.chats import CorrectionService as corrections
from systemizer.services.chats import SkillLessonService as skill_lessons
from systemizer.services.hints import ChangeService as changes
from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.loops import LoopService as loops
from systemizer.services.notices.NoticeService import waits_here
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.proofs import ProofService as proofs
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import slugs
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.results import ResultCheckService as results
from systemizer.services.routines import RoutineFailureService as failures
from systemizer.services.routines import RoutineScheduleService as schedules
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import IndexPageService as index_page
from systemizer.services.upkeep import IndexSyncService as index
from systemizer.services.upkeep import NoticeCarryService as notices
from systemizer.services.upkeep import ReleaseService as release
from systemizer.services.upkeep import TimerService as timer
from systemizer.services.upkeep import UpkeepStateService as state
from systemizer.services.upkeep import WatchService as watch
from systemizer.services.upkeep.AgentRunService import Failed
from systemizer.services.upkeep.DefaultSystemService import hours, running

HOUR = 3600
DAY = 24 * HOUR
# Every chart is read whole again after this many days, well before `check` counts it as unchecked. Between two readings a script looks for
# proof that changed, this often, and an agent starts only for what it finds.
REVIEW, READ_DAYS, WATCH = "chart-review", 3, 12 * HOUR
# After this many failures in a row a job is tried once a day, and `check` says so.
TRIES = 3
# How long a timer may be silent, or a job wait for the owner's own work, before `check` says so.
QUIET, WAITED = DAY, 7 * DAY
# Runs in a row that leave the same work waiting before a job rests, and for how long.
SAME, SAME_REST = 3, 7 * DAY
REPORT_LENGTH = 20000
ALONE = """

# This run

A timer started you in the owner's own checkout, and nobody is there. Bring the checkout up to date with its main branch first. Land what you change the way this repository lands any other work, and leave the checkout clean and on the branch you found it on. When you cannot land it, leave it on a branch of its own and say so."""
READS = """

# This run

A timer started you, and nobody is there. You read and record, and change nothing."""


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


def report_file(slug):
    return state.folder() / f"{state.key()}-{slug}.txt"


def report(slug, words):
    file = report_file(slug)
    file.write_text(words[-REPORT_LENGTH:] + "\n", encoding="utf-8")
    return file


def meanwhile():
    """Keeps the index open or in step while an agent works, which can take hours and holds up the timer's next start."""
    # Whatever goes wrong here, the agent's work goes on and the timer's next start tries again.
    with contextlib.suppress(Exception, SystemExit):
        state.beat()
        carry_out(index_page.SLUG, False)
        register.git_out("fetch", "--quiet", "origin", timeout=register.FETCH_SECONDS)
        if index.SLUG in running():
            carry_out(index.SLUG, False)
        if failures.SLUG in running():
            failures.look(running())


def due(slug, usual, last="ran"):
    """Whether it is time to run a default again: at the owner's own pace when they set one. `last` names the time it counts from."""
    own = hours(slug)
    return time.time() - state.job(slug).get(last, 0) >= (own * HOUR if own else usual)


def with_agent(slug, prompt, run=None, reads=False):
    """Has an agent do one job. One that only reads may start on top of the owner's unfinished work."""
    if not reads:
        ready()
    own = (state.here() or {}).get("command")
    spelled = f" Where these words say `systemizer`, run `{own}` instead." if own else ""
    return f"done; its report is in {report(slug, agents.run(prompt + (READS if reads else ALONE) + spelled, meanwhile, **{loops.RUN: run or slug}))}"


def catch_up():
    """Brings a checkout that is ready for an agent up to its main branch, so the look at the proof is at what has landed. One the owner is
    at work in stays as it is."""
    with contextlib.suppress(Waits):
        ready()
        register.git_out("merge", "--ff-only", "--quiet", "origin/HEAD", at=register.repo())
        register.held.cache_clear()


def review(again):
    """Has every chart compared with its files every few days, and in between only the boxes whose proof changed and the charts that are new.
    The owner's own pace says how often it may do either."""
    began = time.time()
    oldest = min((system.get("checked") or "" for system in load()), default="9999")
    late = (datetime.date.today() - datetime.timedelta(days=READ_DAYS)).isoformat()
    # A chart that was corrected keeps its old date, so the date alone would have every chart read again at once.
    full = again or oldest <= late and began - state.job(REVIEW).get("whole", 0) >= READ_DAYS * DAY - HOUR
    if not again and not due(REVIEW, 0 if full else WATCH):
        return None
    if not full:
        catch_up()
        return daily(REVIEW, "recheck", again, WATCH)
    said = with_agent(REVIEW, printed("judge") + unnamed_jobs())
    state.note(REVIEW, whole=began, same=None, left=None)
    return said


def unnamed_jobs():
    """The owner's scheduled jobs that no entry names, as lines for the second reader, or nothing."""
    found = [f'- {one["name"]}: {one["how"]}. It runs: {one["command"]}' for one in schedules.routines(time.time()) if schedules.system_of(one) is None]
    return "\n".join(["", "# Jobs on this computer that no system names", "",
                      "Add each one's file to the `files` of the system it belongs to, or an entry of its own when it belongs to none.", *found]) if found else ""


def daily(slug, command, again, usual=DAY):
    """Hands an agent the prompt a command prints, once a day at most unless `usual` or the owner says otherwise, and only when something waits.
    Runs that leave the same work waiting settle nothing, so after a few the job rests until the work changes or a week is over."""
    if not again and not due(slug, usual):
        return None
    done = agents.itself(command)
    if done.returncode:
        # The same exit says that nothing waits and that the register is broken.
        if "Nothing waits." in done.stderr:
            state.note(slug, ran=time.time(), same=None, left=None)
            return None
        raise Failed(agents.last_words(done))
    # A change whose days are over is new work, though its line reads the same as before.
    job, left = state.job(slug), hashlib.sha256(f"{done.stdout}{changes.overdue()}".encode()).hexdigest()
    same = job.get("same", 0) + 1 if job.get("left") == left else 0
    if same >= SAME and not again and time.time() - job.get("began", 0) < SAME_REST:
        state.note(slug, ran=time.time(), same=same)
        return None
    began = time.time()
    said = with_agent(slug, done.stdout)
    state.note(slug, same=same or None, left=left, began=began)
    return said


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
            failures.tried(waits, report_file(failures.SLUG).read_text(encoding="utf-8"))
        except Waits:
            failures.tell(kept)
            raise
        except Failed as why:
            # Counted as a try and no failure of this job, or it would rest and stop looking at every other routine.
            failures.tried(waits, str(why), cut=True)
    failures.tell(failures.held(), stuck)
    return done


def check_results(again):
    """Looks at every result a command can judge, then starts one agent at most for each: one that repairs what is wrong, and one that
    reads the results no command judges, once a day or at the owner's own pace."""
    slug, began, stuck, done, held_up = results.SLUG, time.time(), None, None, None
    results.hear()
    results.look()
    waits = results.to_repair()
    if waits and not agents.agent():
        stuck = "No agent is on this computer to repair it."
    elif waits:
        try:
            done = with_agent(slug, waiting_prompt(results.REPAIRS, results.repair_facts(waits)), run=results.REPAIRS)
            results.tried(waits, began, report_file(slug).read_text(encoding="utf-8"))
        except Waits as why:
            held_up = why
        except Failed as why:
            results.tried(waits, began, str(why), cut=True)
    results.tell(stuck)
    given = results.to_read() if agents.agent() and (again or due(slug, DAY, "read")) else []
    if given:
        done = with_agent(slug, waiting_prompt("results", results.hand(given)), run="result-reader", reads=True)
        state.note(slug, read=time.time())
        if results.left():
            raise Failed(f"the agent ended early and gave no verdict on {', '.join(results.left())}")
        results.tell(stuck)
    if held_up:
        raise held_up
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


JOBS = {index_page.SLUG: lambda again: index_page.keep(), notices.SLUG: notices.carry, failures.SLUG: repair, corrections.SLUG: correct, skill_lessons.SLUG: learn, index.SLUG: index.sync, REVIEW: review, "streamlining": lambda again: daily("streamlining", "streamline", again),
        "use-check": lambda again: daily("use-check", "use", again), loops.SLUG: build_loops, results.SLUG: check_results}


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
    state.beat()
    release.ask()
    register.git_out("fetch", "--quiet", "origin", timeout=register.FETCH_SECONDS)
    mine = running()
    if only and only not in mine:
        sys.exit(f"{only} does not run on this computer. `systemizer install --with {only}` switches it on, and `--here` moves the upkeep here.")
    with alone():
        well = [carry_out(index_page.SLUG, False), *(carry_out(slug, bool(only)) for slug in mine if only in (None, slug))]
        # Last, so that what this run raised is on the index at once.
        well.append(carry_out(notices.SLUG, False))
        watched()
    return 0 if all(well) else 1


def watched():
    """Keeps the watch set, and leaves it the words for an owner no alert can reach."""
    job, here, waits, page = state.job(notices.SLUG), state.here(), waits_here(), index_page.address()
    watch.trouble("Systemizer cannot put its alerts on your index, so you may be missing some. Ask your AI agent to run: systemizer check"
                  if job.get("fails", 0) >= TRIES else f"Your systems wait for an answer to {len(waits)}. Open your index: {page}" if waits and page else None)
    words = timer.words(here.get("command"))
    if words and time.time() - here.get("watched", 0) > DAY:
        fault = watch.place(words)
        state.change(watched=time.time(), unwatched=fault)


@contextlib.contextmanager
def alone():
    """Marks this process, as it marks every agent it starts, as one with nobody there."""
    # A timer starts with none of the owner's own choices of where an agent keeps its files.
    here = {**(state.here() or {}).get("homes", {}), **agents.ALONE}
    before = {name: os.environ.get(name) for name in here}
    os.environ.update(here)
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
    for slug in [*mine, notices.SLUG, index_page.SLUG]:
        job = state.job(slug)
        if job.get("fails", 0) >= TRIES:
            out.append(f"{slug} failed {job['fails']} times in a row: {job.get('said')}")
        if job.get("waits") and now - job["since"] > WAITED:
            out.append(f"{slug} has waited over a week, because {job['waits']}")
    if here.get("unwatched"):
        out.append(f"nothing would notice the timer stopping, because the watch could not be set: {here['unwatched']}")
    for slug in ("streamlining", "use-check", REVIEW):
        waits = slug == "use-check" or (proofs.facts() if slug == REVIEW and state.job(slug).get("same", 0) >= SAME else answers.waiting() or changes.overdue())
        if slug in mine and state.job(slug).get("same", 0) >= SAME and waits:
            out.append(f"{slug} left the same work waiting on {SAME} runs in a row, so it rests until that work changes or a week is over; its report is in {report_file(slug)}")
    if loops.SLUG in mine:
        out += loops.stuck()
    if results.SLUG in mine:
        out += results.stuck()
    return out


def syncs_here():
    """Whether this computer keeps the published page in step on its own."""
    return bool(state.here() and index.chosen() and index.SLUG in running())
