"""Streamlining from an agent's side: hints, answers, changes that go back, approval gates, the pull request check and the hook."""
import contextlib
import copy
import datetime
import io
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from systemizer.services.hints import ChangeService as changes
from systemizer.services.hints import DoorService as door
from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import HintLogService as log
from systemizer.services.hints import StreamlineService as streamline
from systemizer.services.hints.HintToolService import TOOLS
from systemizer.services.notices import NoticeService as notices
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import SOURCE
from systemizer.services.registers.SystemChangeService import base_register
from systemizer.services.registers.SystemShapeService import malformed
from systemizer.services.setups import HookSetupService as hook

SCRIPT = "\n".join(f"step_{n} = work(number={n})" for n in range(20)) + "\n"


class Case(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.top, ignore_errors=True)
        self.repo = self.top / "repo"
        self.path = self.repo / "systems" / register.NAME
        shutil.copytree(SOURCE.parent, self.repo / "systems")
        for name in ("jobs/copy.py", "jobs/repair.py"):
            (self.repo / name).parent.mkdir(exist_ok=True)
            (self.repo / name).write_text(f"# {name}\n{name.count('r')}\n", encoding="utf-8")
        self.edit(lambda data: data.update(kept=str(self.top / "kept")))
        # Under a name of its own a default system counts as the owner's, which hints read and Systemizer's own they pass over.
        self.edit(lambda data: self.system(data, "index-sync").update(slug="page-copy", files=["jobs/copy.py"]))
        self.edit(lambda data: self.system(data, "chart-review").update(files=["jobs/repair.py"]))
        self.git("init", "-q", "-b", "main")
        self.commit()
        for name, value in (("SYSTEMIZER_BASE", self.git("rev-parse", "HEAD").strip()), ("SYSTEMIZER_ALONE", ""), ("CLAUDE_CODE_ENTRYPOINT", "cli")):
            patch = mock.patch.dict(os.environ, {name: value})
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *words):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
                              check=True, capture_output=True, text=True).stdout

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    @staticmethod
    def system(data, slug):
        return next(s for s in data["systems"] if s["slug"] == slug)

    def edit(self, change):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        change(data)
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        register.use(self.repo / "systems")

    def call(self, name, **values):
        return notices.call(name, values, TOOLS)

    def refused(self, told, name, **values):
        with self.assertRaisesRegex(Refused, told):
            self.call(name, **values)

    def ids(self):
        return [hint["id"] for hint in answers.waiting()]

    def start(self, **values):
        return self.call("start_change", **{"id": "one-copy", "systems": ["page-copy"], "does": "Copies once.", "results": ["A copy that opens"],
                                            "files": ["jobs/copy.py", "jobs/new.py"], "undo": "Files only", **values})

    def twin(self, slug="second-copy"):
        def change(data):
            new = copy.deepcopy(self.system(data, "page-copy"))
            new.update(slug=slug, name="Second Copy", prior=[], files=["jobs/copy.py"])
            data["systems"].append(new)
        self.edit(change)


class Hints(Case):
    def test_a_new_setup_waits_for_nothing(self):
        self.assertEqual(self.ids(), [])

    def test_two_systems_alike_are_found_in_every_way(self):
        self.twin()
        pair = "page-copy+second-copy"
        self.assertEqual(self.ids(), [f"goal:{pair}", "goals", f"step:{pair}"])

    def test_lines_copied_between_two_systems_are_found(self):
        for name in ("jobs/copy.py", "jobs/repair.py"):
            (self.repo / name).write_text(f"# {name}\n{SCRIPT}", encoding="utf-8")
        self.assertEqual(self.ids(), ["copy:chart-review+page-copy"])

    def test_lessons_that_repeat_each_other_are_found_however_many_there_are(self):
        path = self.repo / "skills" / "lessons.txt"
        path.parent.mkdir()
        own = [f"- Case{n} needs tool{n}, setting{n} and place{n}.\n\n  Seen in run{n}, where fault{n} came back." for n in range(60)]
        path.write_text("# Lessons\n\n" + "\n".join(own), encoding="utf-8")
        self.commit()
        self.assertEqual(self.ids(), [])
        path.write_text("\n".join(["# Lessons", *own, "- Setting7 and place7 matter to case7, and so does tool7.\n  Fault7 was seen again."]), encoding="utf-8")
        self.assertEqual(self.ids(), ["lessons:skills/lessons.txt"])
        self.assertEqual(door.judged(base_register()[0])[0], [])
        self.call("answer_hint", id=self.ids()[0], answer="keep", why="They are two cases.", read=["skills/lessons.txt"])
        self.assertEqual(self.ids(), [])

    def test_a_loop_that_corrects_nothing_is_found(self):
        self.edit(lambda data: self.system(data, "page-copy")["now"]["edges"].remove(["receipt", "publish", "Repeats", "info"]))
        self.assertEqual(self.ids(), ["idle:page-copy:receipt"])

    def test_an_answer_holds_until_the_facts_change(self):
        self.twin()
        self.call("answer_hint", id="goals", answer="keep", why="They copy to two disks.", read=["systems.json"])
        self.assertNotIn("goals", self.ids())
        self.twin("third-copy")
        self.assertIn("goals", self.ids())

    def test_an_answer_names_real_files(self):
        self.twin()
        self.refused("no file here", "answer_hint", id="goals", answer="keep", why="Fine.", read=["nowhere.py"])
        self.refused("read", "answer_hint", id="goals", answer="keep", why="Fine.", read=[])
        self.refused("start_change", "answer_hint", id="goals", answer="fix", why="Fine.", read=["systems.json"], change="none")
        self.refused("No hint", "answer_hint", id="size:nothing", answer="keep", why="Fine.", read=["systems.json"])

    def test_a_setup_can_turn_it_off(self):
        self.twin()
        self.edit(lambda data: data.update(streamline="off"))
        self.assertEqual(self.ids(), [])
        self.edit(lambda data: data.update(streamline="no"))
        self.assertIn("streamline", " ".join(malformed(register.registry())))

    def test_what_names_a_private_system_stays_private(self):
        private = self.top / "private"
        private.mkdir()
        secret = copy.deepcopy(self.system(json.loads(self.path.read_text(encoding="utf-8")), "page-copy"))
        secret.update(slug="secret-copy", name="Secret Copy", prior=[])
        (private / register.NAME).write_text(json.dumps({"systems": [secret]}), encoding="utf-8")
        self.edit(lambda data: data.update(private=str(private)))
        self.assertTrue(self.ids() and all(name.startswith("private:") for name in self.ids()))
        for name in self.ids():
            self.call("answer_hint", id=name, answer="keep", why="The secret one goes elsewhere.", read=["systems.json"])
        self.start(systems=["secret-copy"])
        self.assertEqual(self.ids(), [])
        self.assertFalse((self.repo / "systems" / log.NAME).exists())
        self.assertIn("secret-copy", (private / log.NAME).read_text(encoding="utf-8"))
        self.assertEqual(self.git("status", "--short").split(), ["M", "systems/systems.json"])
        # One reading of every goal, private ones too, answers for the public ones, and leaves its words behind.
        self.twin()
        (private / log.NAME).unlink()
        self.assertEqual([name for name in self.ids() if name.endswith("goals")], ["private:goals"])
        self.call("answer_hint", id="private:goals", answer="keep", why="The secret one is alone.", read=["systems.json"])
        self.assertEqual([name for name in self.ids() if name.endswith("goals")], [])
        self.assertNotIn("secret", (self.repo / "systems" / log.NAME).read_text(encoding="utf-8"))


class Changes(Case):
    def test_an_undo_puts_everything_back(self):
        self.twin()
        before = (self.repo / "jobs/copy.py").read_text(encoding="utf-8")
        self.start(systems=["page-copy", "second-copy"])
        (self.repo / "jobs/copy.py").unlink()
        (self.repo / "jobs/new.py").write_text("new", encoding="utf-8")
        self.call("seal_change", id="one-copy")
        self.call("answer_hint", id="goals", answer="fix", change="one-copy", why="One copy is enough.", read=["jobs/new.py"])
        self.assertNotIn("goals", self.ids())
        done = self.call("undo_change", id="one-copy", why="The copy did not open.")
        self.assertEqual((self.repo / "jobs/copy.py").read_text(encoding="utf-8"), before)
        self.assertFalse((self.repo / "jobs/new.py").exists())
        self.assertIn("second-copy", json.loads(pathlib.Path(done["entries"]).read_text(encoding="utf-8")))
        self.assertIn("put back", log.whole()["answers"]["goals"]["why"])
        self.assertNotIn("goals", self.ids())

    def test_an_undo_never_writes_over_later_work(self):
        self.start()
        (self.repo / "jobs/copy.py").write_text("changed", encoding="utf-8")
        self.call("seal_change", id="one-copy")
        (self.repo / "jobs/copy.py").write_text("somebody else's", encoding="utf-8")
        self.refused("nothing was put back", "undo_change", id="one-copy", why="It broke.")
        self.assertEqual((self.repo / "jobs/copy.py").read_text(encoding="utf-8"), "somebody else's")

    def test_one_change_at_a_time_for_each_system(self):
        self.start()
        with self.assertRaisesRegex(Refused, "still proving"):
            self.start(id="two")
        self.start(id="three", systems=["chart-review"], files=["jobs/repair.py"])
        self.assertFalse((self.top / "kept" / "two").exists())

    def test_a_change_holds_only_when_its_days_are_over_and_every_result_was_seen(self):
        self.start()
        self.refused("until", "hold_change", id="one-copy", saw=["It opened."])
        self.refused("results", "hold_change", id="one-copy", saw=["It opened.", "And more."])
        self.assertEqual(changes.overdue(), [])
        later = datetime.date.today() + datetime.timedelta(days=8)
        with mock.patch.object(changes.datetime, "date", mock.Mock(today=lambda: later)):
            self.assertEqual(len(changes.overdue()), 1)
            self.call("hold_change", id="one-copy", saw=["It opened."])
        self.assertEqual(log.whole()["changes"]["one-copy"]["state"], "held")
        self.call("undo_change", id="one-copy", why="The owner wants it back.")

    def test_a_change_names_real_things(self):
        for wrong in ({"files": []}, {"results": []}, {"undo": ""}, {"systems": ["nothing"]}, {"id": "../x"}, {"days": 0}, {"files": ["systems/systems.json"]}):
            with self.assertRaises(Refused):
                self.start(**wrong)
        self.assertEqual(log.whole()["changes"], {})


class Gates(Case):
    WORDS = "Ask me before you change my page."

    def gate(self, **values):
        self.call("add_gate", system="page-copy", words=self.WORDS, **values)

    def judged(self):
        register.use(self.repo / "systems", private=False)
        base, fault = base_register()
        self.assertIsNone(fault)
        return door.judged(base)

    def rebase(self):
        self.commit()
        os.environ["SYSTEMIZER_BASE"] = self.git("rev-parse", "HEAD").strip()

    def test_a_gate_goes_on_and_off_and_changes_nothing_else(self):
        for text in (self.path.read_text(encoding="utf-8"), SOURCE.read_text(encoding="utf-8").replace('"slug": "index-sync"', '"slug": "page-copy"')):
            self.path.write_text(text, encoding="utf-8")
            register.use(self.repo / "systems")
            self.gate()
            self.gate(box="publish")
            self.assertEqual([row[0] for row in self.system(register.registry(), "page-copy")["ask_first"]], ["system", "publish"])
            self.call("remove_gate", system="page-copy", box="publish", words="Not that one.")
            self.call("remove_gate", system="page-copy", words="Go ahead from now on.")
            self.assertEqual(self.path.read_text(encoding="utf-8"), text)
        self.refused("no box", "add_gate", system="page-copy", box="nothing", words="x")

    def test_nothing_starts_behind_a_gate_without_a_yes(self):
        self.gate()
        with self.assertRaisesRegex(Refused, "approval gate"):
            self.start()
        asked = notices.call("ask_approval", {"system": "page-copy", "id": "one-copy", "title": "Copy once", "does": "One copy.", "why": "Two do one job."})["asked"]
        with self.assertRaisesRegex(Refused, "has not approved"):
            self.start(approval="one-copy")
        notices.answer({"page": "approvals", "id": "one-copy", "asked": asked, "answer": "approved"})
        self.start(approval="one-copy")

    def test_a_run_alone_can_neither_quote_the_owner_nor_take_a_gate_off(self):
        self.gate()
        with mock.patch.dict(os.environ, {"SYSTEMIZER_ALONE": "1"}):
            self.refused("Only the owner", "remove_gate", system="page-copy", words="Yes")
            with self.assertRaisesRegex(Refused, "approval gate"):
                self.start(words="Yes, do it.")
        self.start(words="Yes, do it.")

    def test_the_door_stops_a_gated_change_with_no_yes(self):
        self.gate()
        self.rebase()
        self.assertEqual(self.judged(), ([], []))
        (self.repo / "jobs/copy.py").write_text("changed", encoding="utf-8")
        self.assertIn("behind its approval gate", self.judged()[1][0])
        self.start(words="Yes, do it.")
        self.assertEqual(self.judged()[1], [])

    def test_a_gate_on_one_box_guards_that_box(self):
        self.gate(box="publish")
        self.rebase()
        self.edit(lambda data: self.system(data, "page-copy")["now"]["edges"].remove(["compare", "behind", "Counts", "info"]))
        self.assertEqual(self.judged()[1], [])
        self.edit(lambda data: self.system(data, "page-copy")["now"]["edges"].remove(["behind", "publish", "Goes out"]))
        self.assertEqual(len(self.judged()[1]), 1)

    def test_a_gate_cannot_go_quietly_or_with_a_change(self):
        self.gate()
        self.rebase()
        self.edit(lambda data: self.system(data, "page-copy").pop("ask_first"))
        self.assertIn("no word from the owner", self.judged()[1][0])
        self.git("checkout", "-q", ".")
        register.use(self.repo / "systems")
        self.call("remove_gate", system="page-copy", words="Go ahead from now on.")
        self.assertEqual(self.judged()[1], [])
        (self.repo / "jobs/copy.py").write_text("changed", encoding="utf-8")
        self.assertIn("pull request of its own", self.judged()[1][0])

    def test_removing_a_gated_system_needs_a_yes(self):
        self.gate()
        self.rebase()
        self.edit(lambda data: data["systems"].remove(self.system(data, "page-copy")))
        self.assertEqual(len(self.judged()[1]), 1)

    def test_the_door_asks_only_about_what_a_change_brings_in(self):
        self.twin()
        self.assertEqual(len(self.judged()[0]), 3)
        self.rebase()
        self.assertEqual(self.judged()[0], [])
        self.edit(lambda data: self.system(data, "second-copy").update(checked="2026-12-24"))
        self.assertEqual(self.judged()[0], [])
        self.edit(lambda data: self.system(data, "second-copy").update(keep="moving"))
        self.assertEqual(len(self.judged()[0]), 2)


class Hook(Case):
    def setUp(self):
        super().setUp()
        self.skills = self.top / "home" / "skills"
        self.settings = self.top / "home" / "settings.json"
        self.settings.parent.mkdir()
        patch = mock.patch.object(streamline, "HANDED", str(self.top / "handed.json"))
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.object(hook.shutil, "which", return_value="/usr/bin/systemizer")
        patch.start()
        self.addCleanup(patch.stop)

    def quiet(self, does, *words, **more):
        with contextlib.redirect_stdout(io.StringIO()):
            does(*words, **more)

    def test_the_hook_goes_in_once_and_comes_out_clean(self):
        own = {"model": "x", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "mine"}]}], "Stop": []}}
        self.settings.write_text(json.dumps(own), encoding="utf-8")
        for _ in range(2):
            self.quiet(hook.turn_on, self.skills)
        found = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(len(found["hooks"]["SessionStart"]), 2)
        self.quiet(hook.turn_off, self.skills)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), own)
        self.quiet(hook.turn_on, self.skills)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), own)
        self.quiet(hook.turn_on, self.skills, asked=True)
        self.assertNotEqual(json.loads(self.settings.read_text(encoding="utf-8")), own)

    def test_no_hook_goes_in_that_could_not_run(self):
        with mock.patch.object(hook.shutil, "which", return_value=None), mock.patch.object(hook, "importable", return_value=False):
            self.quiet(hook.turn_on, self.skills)
        self.assertFalse(self.settings.exists())

    def test_settings_that_cannot_be_read_are_left_alone(self):
        self.settings.write_text("{ // mine\n}", encoding="utf-8")
        self.quiet(hook.turn_on, self.skills)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{ // mine\n}")

    def test_a_session_is_told_once_a_day_and_only_in_the_owners_repository(self):
        self.assertIsNone(streamline.handed_over({"cwd": str(self.repo)}))
        self.twin()
        self.assertIsNone(streamline.handed_over({"cwd": str(self.top)}))
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}):
            self.assertIsNone(streamline.handed_over({"cwd": str(self.repo)}))
        self.assertIn("3 signs", streamline.handed_over({"cwd": str(self.repo / "jobs")}))
        self.assertIsNone(streamline.handed_over({"cwd": str(self.repo)}))

    def test_a_fault_never_reaches_the_session(self):
        self.path.write_text("not json", encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"cwd": str(self.repo)}))), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            register.use(self.repo / "systems")
            streamline.hook()
        self.assertEqual(out.getvalue(), "")
        self.assertIn("not valid JSON", err.getvalue())


if __name__ == "__main__":
    unittest.main()
