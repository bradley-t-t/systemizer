"""The connector's tools for streamlining: the hints and their answers, the changes made for them, and the approval gates."""
from systemizer.services.hints import ChangeService as changes
from systemizer.services.hints import GateService as gates
from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import UseService as use
from systemizer.services.loops import LoopService as loops
from systemizer.services.notices.NoticeService import SYSTEM, TEXT, limited, shape

CHANGE = {"type": "string", "description": "The change's id."}
BOX = {"type": "string", "description": "The id of the box the gate covers. Leave it out for the whole system."}
LOOP = {"type": "string", "description": "The id of the missing loop's box on the chart."}
OWN_WORDS = limited(gates.WORDS_LIMIT, "What the owner said, word for word.")


def listed(words, most):
    return {"type": "array", "minItems": 1, "maxItems": most, "description": words, "items": TEXT}


# name: (what does it, what it is for, what it takes, whether it only reads)
TOOLS = {
    "list_hints": (answers.list_hints, "List the signs of overlap and waste that no one has answered, the questions waiting on the owner, and the changes still being "
                   "proved. A hint is where to look, not a verdict.", shape(()), True),
    "answer_hint": (answers.answer_hint, "Answer a hint after reading the real files behind it: `keep` when nothing should change or you are not sure, `fix` for a change "
                    "start_change began, `ask` when an approval gate stands in the way and you have asked the owner.",
                    shape(("id", "answer", "why", "read"), id={"type": "string", "description": "The hint's id, as list_hints gives it."},
                          answer={"type": "string", "enum": list(answers.ANSWERS)}, why=limited(answers.WHY_LIMIT, "The reason, from what the files say."),
                          read=listed("The files you read to decide.", answers.MOST_READ), change=CHANGE,
                          approval={"type": "string", "description": "With `ask`: the id you gave ask_approval."}), False),
    "start_change": (changes.start_change, "Copy everything a change will touch, before you touch it, so it can be put back. Refused while a system it names is still "
                     "proving another change, or has an approval gate and no yes from the owner.",
                     shape(("id", "systems", "does", "results", "files", "undo"), id={"type": "string", "description": "A new name for this change, such as merge-two-backups."},
                           systems={"type": "array", "maxItems": 20, "items": TEXT, "description": "The slug of every system it changes. Empty when what it touches has no entry."}, does=limited(changes.TEXT_LIMIT, "What the change does."),
                           results=listed("Everything these systems give today that must still be there after, each as something you can look at.", changes.MOST_RESULTS),
                           files=listed("Every file the change will edit, move, remove or make. A folder stands for all in it.", changes.MOST_FILES),
                           undo=limited(changes.TEXT_LIMIT, "How to put back what is not a file, such as a schedule. Say \"Files only\" when there is nothing else."),
                           days={"type": "integer", "minimum": 1, "maximum": changes.MOST_DAYS, "description": f"How long to watch it. {changes.DAYS} unless the system runs less often."},
                           approval={"type": "string", "description": "The id of the owner's approval, when a gate stands in the way."},
                           words=limited(changes.TEXT_LIMIT, "Or the owner's yes in this session, word for word. A run with no owner in it cannot use this.")), False),
    "seal_change": (changes.seal_change, "Call once the change is made, so an undo can tell it from later edits.", shape(("id",), id=CHANGE), False),
    "hold_change": (changes.hold_change, "Say a change has held: its days are over and you have just seen every result it had to keep.",
                    shape(("id", "saw"), id=CHANGE, saw=listed("What you saw for each result, in the order the change lists them.", changes.MOST_RESULTS)), False),
    "undo_change": (changes.undo_change, "Put back every file a change touched. Call it as soon as one result is gone or worse.",
                    shape(("id", "why"), id=CHANGE, why=limited(changes.TEXT_LIMIT, "What went wrong.")), False),
    "record_use": (use.record_use, "Record whether a system is really used, after comparing when it should have run with what it left behind. Rarely called is `used`. "
                   "`bypassed` means that work went around it, `unused` that nothing starts it or needs it, `unknown` that you could not tell. `kept` is only for the owner's word that an unused one stays.",
                   shape(("system", "finding", "why", "starts", "saw"), system=SYSTEM, finding={"type": "string", "enum": list(use.FINDINGS)},
                         why=limited(use.TEXT_LIMIT, "The reason, in plain words the owner can read."), starts=limited(use.TEXT_LIMIT, "How it is meant to start, and whether that still works."),
                         saw=limited(use.TEXT_LIMIT, "What it left behind, and the occasions you held it against."), change=CHANGE), False),
    "record_loop": (loops.record_loop, "Say what you did about a missing loop: `built` with the change that built it, `declined` when it should not be built, `asked` when it "
                    "waits for the owner's yes. Its box stays a miss: a second reader rules on it.",
                    shape(("system", "box", "state", "why"), system=SYSTEM, box=LOOP, state={"type": "string", "enum": list(loops.RECORDS)},
                          why=limited(loops.TEXT_LIMIT, "What was built and the harm it stops, or why it is not built."), change=CHANGE,
                          shows=limited(loops.TEXT_LIMIT, "With `built`: what a run that proves the loop leaves behind, and where to read it."),
                          ready={"type": "string", "description": "With `built`: the first day that can be read, such as 2027-01-31."},
                          approval={"type": "string", "description": "With `asked`: the id you gave ask_approval."}), False),
    "rule_loop": (loops.rule_loop, "Rule on a loop another agent built or turned down, after bringing its chart in line. Never for one you built.",
                  shape(("system", "box", "ruling", "why", "saw"), system=SYSTEM, box=LOOP, ruling={"type": "string", "enum": list(loops.RULINGS),
                        "description": "`proven`: a real run carried it. `waiting`: no such run yet. `returned`: build it, or build it again. `dropped`: it is off the chart."},
                        why=limited(loops.TEXT_LIMIT, "The reason."), saw=limited(loops.TEXT_LIMIT, "What you read in what the runs left behind."),
                        ready={"type": "string", "description": "With `waiting`: the next day its proof can be read."}), False),
    "add_gate": (gates.add_gate, "Put an approval gate on a system, or on one box of it, when the owner asks to be asked before it is changed.",
                 shape(("system", "words"), system=SYSTEM, box=BOX, words=OWN_WORDS), False),
    "remove_gate": (gates.remove_gate, "Take an approval gate off, only when the owner asks for that. Never to get a change of your own through.",
                    shape(("system", "words"), system=SYSTEM, box=BOX, words=OWN_WORDS), False),
}
