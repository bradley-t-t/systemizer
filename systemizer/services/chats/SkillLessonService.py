"""Has every run of the owner's own skills read once for what came of it. What it showed goes in a list of lessons beside the skill, and
a lesson seen on two days becomes a rule in the skill. The tools here write both, so nothing else in a skill is touched."""
import datetime
import os
import re
import shutil

from systemizer.services.agents import AgentListService as listed
from systemizer.services.chats import ChatReadService as reader
from systemizer.services.chats import ChatRecordService as record
from systemizer.services.hints.ChangeService import kept_folder
from systemizer.services.hints.GateService import gates
from systemizer.services.hints.HintService import LESSON, LESSONS
from systemizer.services.notices.NoticeService import TEXT, shape
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemEntryService import load
from systemizer.services.setups.SkillSetupService import OURS

SLUG = "skill-lessons"
# The days of chats a run reads, how old a run has to be before it is read, so that something can come of it, and how long it is remembered.
READ_DAYS, SETTLED_HOURS, KEPT_DAYS = 14, 24, 60
MOST = 40
OUTCOMES = ("good", "unclear")
# A lesson seen on this many days becomes a rule.
SEEN = 2
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
RULES = "## Learned rules"
HEAD = "# Lessons\n\nEach is one thing a run showed, what to do about it and the days it was seen. One seen twice becomes a rule in SKILL.md and leaves this list.\n"
POINTER = "Before you start, read `{}` beside this file and apply every line."
LESSON_LIMIT, SHOWED_LIMIT = 1000, 500


def folders():
    """{name: folder} for every skill of the owner's own here: theirs and the repository's. What Systemizer writes is left out."""
    found = {}
    for top in (*listed.skill_folders(), *(register.repo() / own / "skills" for own in (".claude", ".agents"))):
        for file in sorted(top.glob("*/SKILL.md")):
            if os.access(file, os.W_OK) and OURS not in file.read_text(encoding="utf-8", errors="replace"):
                found.setdefault(file.parent.name, file.parent.resolve())
    return found


def lessons_file(folder):
    return next((folder / name for name in LESSONS if (folder / name).is_file()), folder / "lessons.md")


def lessons(folder):
    file = lessons_file(folder)
    return [text.strip() for text in LESSON.findall(file.read_text(encoding="utf-8"))] if file.is_file() else []


def seen_twice():
    """[(skill, lesson)] for every lesson seen on enough days to be a rule."""
    return [(name, text) for name, folder in folders().items() for text in lessons(folder) if len(set(DATE.findall(text))) >= SEEN]


def waiting():
    """The runs of the owner's skills nobody has read yet, the oldest first."""
    known, mine, found = record.read(SLUG)["ruled"], folders(), {}
    limit = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=SETTLED_HOURS)).strftime("%Y-%m-%dT%H:%M:%S")
    for chat in reader.chats(READ_DAYS):
        for run in chat["skills"]:
            if run["skill"] in mine and run["id"] not in known and run["at"] < limit:
                found.setdefault(run["id"], {**run, "chat": chat["title"], "file": chat["file"]})
    return sorted(found.values(), key=lambda run: run["at"])[:MOST]


def facts(corrected):
    """What waits, as lines for the prompt, or none. `corrected` is whether Owner Corrections acts on what the owner says."""
    rows, twice = waiting(), seen_twice()
    if not rows and not twice:
        return []
    out = [f"The runs, {len(rows)} of them: {record.handed(SLUG, rows)}"] if rows else []
    where = folders()
    out += [f"- {name}: {where[name]}" for name in sorted({row["skill"] for row in rows} | {name for name, _ in twice})]
    out += ["Lessons seen twice, which have to become rules or go:", *(f"- {name}: {text}" for name, text in twice)] if twice else []
    return out + (["Owner Corrections runs here and acts on every criticism the owner types, so leave those to it and learn from the rest."] if corrected else [])


def left():
    """What this run was to settle and did not, in words, or None."""
    runs, twice = record.left(SLUG), seen_twice()
    said = [f"{len(runs)} skill runs were left unread"] * bool(runs) + [f"{len(twice)} lessons seen twice are not rules yet"] * bool(twice)
    return " and ".join(said) or None


def skill(values):
    name, found = values.get("skill"), folders()
    if name not in found:
        raise Refused(f"The owner has no skill named {name} here that may be changed. There are {', '.join(found) or 'none'}.")
    folder = found[name]
    for system in load():
        if gates(system) and any(f"skills/{name}/" in f"{line}/" for line in system["files"]):
            raise Refused(f"{system['slug']} has an approval gate, and {name} is part of it. Ask with ask_approval, and leave the skill as it is.")
    return name, folder


def words(values, field, limit):
    text = " ".join(str(values.get(field) or "").split())
    if not 0 < len(text) <= limit:
        raise Refused(f"{field} needs 1 to {limit} characters.")
    return text


def write(name, folder, files):
    """Writes a skill's files, with a copy kept of how they were at the start of the day."""
    copies = kept_folder(f"skill-{name}") / datetime.date.today().isoformat()
    for file, text in files.items():
        if file.is_file() and not (copies / file.name).exists():
            copies.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, copies / file.name)
        fresh = file.with_name(f"{file.name}.systemizer-new")
        fresh.write_text(text, encoding="utf-8")
        if file.is_file():
            shutil.copymode(file, fresh)
        os.replace(fresh, file)
    top = register.git_out("rev-parse", "--show-toplevel", at=folder)
    return {"kept": str(copies)} | ({"next": f"{folder} is in the repository {top.strip()}. Land the change there the way it lands other work."} if top else {})


def told_to_read(text, file):
    """A skill's words, with the line that sends every run to its lessons."""
    if file.name in text:
        return text
    head = re.match(r"---\n.*?\n---\n", text, re.S)
    at = head.end() if head else 0
    return f"{text[:at]}\n{POINTER.format(file.name)}\n{text[at:]}"


def matching(folder, start):
    """The one lesson that starts with these words."""
    found = [text for text in lessons(folder) if " ".join(text.split()).startswith(" ".join(str(start or "").split()))] if start else []
    if len(found) != 1:
        raise Refused(f"{len(found)} lessons start with those words. Give the first words of one, as the file has them.")
    return found[0]


def without(text, lesson):
    return re.sub(r"^[-*] +" + re.escape(lesson) + r"[ \t]*\n*", "", text, count=1, flags=re.M)


def mark_read(runs, outcome, why=None):
    with record.writing(SLUG) as kept:
        unknown = [run for run in runs if run not in kept["handed"]]
        if unknown or not runs:
            raise Refused(f"No run handed to you has the id {', '.join(map(str, unknown)) or 'you gave'}.")
        today = datetime.date.today()
        kept["ruled"] = {run: old for run, old in kept["ruled"].items() if old["on"] >= (today - datetime.timedelta(days=KEPT_DAYS)).isoformat()}
        kept["ruled"].update({run: {"outcome": outcome, "on": today.isoformat(), **({"why": why} if why else {})} for run in runs})


def read_skill_runs(values):
    if values.get("outcome") not in OUTCOMES:
        raise Refused(f"outcome is not one of {', '.join(OUTCOMES)}. A run that taught something is recorded by keep_lesson.")
    mark_read(values.get("runs") or [], values["outcome"], words(values, "why", SHOWED_LIMIT))
    return {"read": True, "left": record.left(SLUG)}


def keep_lesson(values):
    name, folder = skill(values)
    showed, file = words(values, "showed", SHOWED_LIMIT), lessons_file(folder)
    given = {run["id"]: run for run in waiting()}
    run = given.get(values.get("run"))
    if not run or run["skill"] != name:
        raise Refused(f"No unread run of {name} has the id {values.get('run')}.")
    evidence = f"({run['at'][:10]}: {showed})"
    text = file.read_text(encoding="utf-8") if file.is_file() else HEAD
    if values.get("same"):
        old = matching(folder, values["same"])
        text = text.replace(old, f"{old} {evidence}", 1)
    else:
        text = f"{text.rstrip()}\n{'' if lessons(folder) else chr(10)}- {words(values, 'lesson', LESSON_LIMIT)} {evidence}\n"
    main = folder / "SKILL.md"
    done = write(name, folder, {file: text, main: told_to_read(main.read_text(encoding="utf-8"), file)})
    mark_read([run["id"]], "learned", showed)
    return {"kept_lesson": True, "seen_twice": [text for skill_name, text in seen_twice() if skill_name == name], "left": record.left(SLUG), **done}


def make_rule(values):
    name, folder = skill(values)
    old, rule, file, main = matching(folder, values.get("lesson")), words(values, "rule", LESSON_LIMIT), lessons_file(folder), folder / "SKILL.md"
    if len(set(DATE.findall(old))) < SEEN:
        raise Refused(f"That lesson was seen on one day. It becomes a rule once it is seen on {SEEN}.")
    text = main.read_text(encoding="utf-8").rstrip()
    if RULES in text:
        head, _, rest = text.partition(RULES)
        body, mark, after = rest.partition("\n## ")
        text = f"{head}{RULES}{body.rstrip()}\n- {rule}\n{mark and chr(10) + mark.lstrip()}{after}".rstrip()
    else:
        text += f"\n\n{RULES}\n\n- {rule}"
    return {"ruled": True, **write(name, folder, {main: text + "\n", file: without(file.read_text(encoding="utf-8"), old)})}


def drop_lesson(values):
    name, folder = skill(values)
    words(values, "why", SHOWED_LIMIT)
    old, file = matching(folder, values.get("lesson")), lessons_file(folder)
    return {"dropped": True, **write(name, folder, {file: without(file.read_text(encoding="utf-8"), old)})}


NAME, START = {"type": "string", "description": "The skill's name."}, {"type": "string", "description": "The first words of the lesson, as the file has them."}

TOOLS = {
    "read_skill_runs": (read_skill_runs, "Record that runs of a skill were read and taught nothing new: `good` when what came of them was right, `unclear` when you could not tell.",
                        shape(("runs", "outcome", "why"), runs={"type": "array", "minItems": 1, "items": TEXT}, outcome={"type": "string", "enum": list(OUTCOMES)},
                              why={"type": "string", "maxLength": SHOWED_LIMIT, "description": "What you saw."}), False),
    "keep_lesson": (keep_lesson, "Write one lesson beside a skill, from what came of one of its runs. When a lesson there says it already, give its first words as `same` and the day is added to it.",
                    shape(("skill", "run", "showed"), skill=NAME, run={"type": "string", "description": "The id of the run that showed it."},
                          lesson={"type": "string", "maxLength": LESSON_LIMIT, "description": "What a later run should do, and when. Leave it out with `same`."},
                          showed={"type": "string", "maxLength": SHOWED_LIMIT, "description": "What came of the run that shows it."}, same=START), False),
    "make_rule": (make_rule, "Turn a lesson seen on two days into a rule in the skill's own file. The lesson leaves the list.",
                  shape(("skill", "lesson", "rule"), skill=NAME, lesson=START, rule={"type": "string", "maxLength": LESSON_LIMIT, "description": "The rule, as an instruction."}), False),
    "drop_lesson": (drop_lesson, "Take out a lesson that is no longer true or that the skill says already.",
                    shape(("skill", "lesson", "why"), skill=NAME, lesson=START, why={"type": "string", "maxLength": SHOWED_LIMIT}), False),
}
