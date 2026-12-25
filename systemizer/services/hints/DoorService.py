"""What a pull request must settle: the hints it brings in or whose systems it edits, and anything it does behind an approval gate."""
import functools

from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import HintLogService as log
from systemizer.services.hints.GateService import ungated
from systemizer.services.hints.HintService import REPEATS, hints
from systemizer.services.loops import LoopService as loops
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemChangeService import base_commit


def record_at(commit):
    """The record of answers and changes as a commit holds it."""
    here = register.home().relative_to(register.repo()).as_posix()
    return log.shaped(register.git_out("show", f"{commit}:{here}/{log.NAME}") or "{}") or log.shaped("{}")


def unruled(base):
    """Loops drawn as working that no second reader has ruled on, those a pull request builds itself included."""
    return loops.unruled() + loops.self_drawn(base, log.whole(), record_at(base_commit()))


def judged(base):
    """(hints with no answer, faults at the gates) for a pull request that starts from the register `base`."""
    commit = base_commit()
    changed = set((register.git_out("diff", "--name-only", "--no-renames", commit, at=register.repo()) or "").splitlines())
    kept, before = log.whole(), record_at(commit)
    faults = ungated(base, kept, before, changed)
    # Lessons that repeat each other harm nothing while they wait, and a run that writes one down must not be held up for it.
    open_now = [hint for hint in answers.found() if not answers.answered(hint, kept) and not hint["id"].startswith(REPEATS)]
    if not open_now or not base["systems"]:
        # A first register has nothing to be compared with; `check` lists its hints.
        return [], faults

    @functools.lru_cache(maxsize=None)
    def read(path):
        return register.git_out("show", f"{commit}:{path}", at=register.repo()) or "" if path in changed else register.read(path)
    tracked = (register.git_out("ls-tree", "-r", "--name-only", commit, at=register.repo()) or "").splitlines()
    old = {(hint["id"], hint["seen"]) for hint in hints(base["systems"], tracked, read)}
    # A reader that only dates a chart has not touched the system.
    was, now = ({s["slug"]: {**s, "checked": None} for s in held["systems"]} for held in (base, register.registry()))
    edited = {slug for slug in now if now[slug] != was.get(slug)}
    return [hint for hint in open_now if (hint["id"], hint["seen"]) not in old or edited & set(hint["systems"])], faults
