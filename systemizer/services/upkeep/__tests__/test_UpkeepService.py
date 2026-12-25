"""The systems Systemizer comes with must install once, keep out of the owner's way and never publish where nobody asked."""
import contextlib
import io
import json
import os
import pathlib
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import UseService as use
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.pages.SystemPageService import page_html
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import SOURCE, slugs
from systemizer.services.registers.SystemCheckService import counts
from systemizer.services.setups import HookSetupService as session_hook
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.setups import UpkeepSetupService as upkeep_setup
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import IndexSyncService as index
from systemizer.services.upkeep import TimerService as timer
from systemizer.services.upkeep import UpkeepService as upkeep
from systemizer.services.upkeep import UpkeepStateService as state

LINK = "https://claude.ai/artifact/made-up"


class UpkeepTest(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.top = pathlib.Path(held.name).resolve()
        self.repo, self.out = self.top / "repo", self.top / "published.html"
        self.repo.mkdir()
        self.timer = mock.Mock(return_value=None)
        for patch in (mock.patch.object(state, "FOLDER", str(self.top / "state")), mock.patch.object(timer, "place", self.timer),
                      mock.patch.object(session_hook, "starts", return_value=["systemizer"]),
                      mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull})):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(register.use, "systems")
        self.git("init", "-q", "-b", "main")
        register.use(self.repo / "systems")
        self.quietly(setup.start)
        self.commit()

    def git(self, *words):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=a", "-c", "user.email=a@example.com", *words], check=True, capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "a change")

    def quietly(self, run, *words):
        self.said = io.StringIO()
        with contextlib.redirect_stdout(self.said), contextlib.redirect_stderr(self.said):
            return run(*words)

    def install(self, here=False, **given):
        self.quietly(upkeep_setup.install, given, here)

    def upkeep(self, *words):
        register.held.cache_clear()
        return self.quietly(upkeep.upkeep, *words)

    def path(self):
        return register.home() / register.NAME

    def data(self):
        return json.loads(self.path().read_text(encoding="utf-8"))

    def edit(self, change):
        data = self.data()
        change(data)
        self.path().write_text(json.dumps(data, indent=2), encoding="utf-8")
        register.held.cache_clear()

    def held(self):
        return [system["slug"] for system in self.data()["systems"]]

    def publish_by_copy(self):
        self.install(publish=f"cp {{page}} '{self.out}'", without="chart-review,streamlining,use-check")
        self.commit()

    def test_install_adds_every_default_once_and_leaves_a_clean_check(self):
        before = self.path().read_text(encoding="utf-8")
        self.install()
        self.assertEqual(list(slugs()), self.held()[3:])
        self.assertEqual({"on"}, {self.data()["defaults"][slug] for slug in slugs()})
        lines = set(self.path().read_text(encoding="utf-8").splitlines())
        self.assertLess(len(set(before.splitlines()) - lines), 4)
        for slug in slugs():
            self.assertTrue((register.home() / "drawings" / f"{slug}.svg").is_file())
        found = counts()
        self.assertEqual({}, {name: lines for name, lines in found.items() if lines and name not in ("untested", "undrawn")})
        self.assertFalse([line for line in found["undrawn"] if any(slug in line for slug in slugs())])
        once = self.path().read_text(encoding="utf-8")
        self.install()
        self.assertEqual(once, self.path().read_text(encoding="utf-8"))

    def test_an_entry_the_owner_edited_or_removed_stays_that_way(self):
        self.install()
        self.edit(lambda data: data["systems"][3].update(goal="Reworded by the owner."))
        self.edit(lambda data: data["systems"].pop())
        kept = self.path().read_text(encoding="utf-8")
        self.install()
        self.assertEqual(kept, self.path().read_text(encoding="utf-8"))
        self.assertNotIn(slugs()[-1], upkeep.running())

    def test_a_system_of_the_owners_own_with_the_same_name_is_not_taken_over(self):
        self.edit(lambda data: data["systems"][0].update(slug="index-sync"))
        self.install()
        self.assertEqual(1, self.held().count("index-sync"))
        self.assertEqual("off", self.data()["defaults"]["index-sync"])

    def test_a_register_in_any_layout_is_added_to(self):
        for indent in (None, 2, "\t"):
            data = json.loads(SOURCE.read_text(encoding="utf-8"))
            self.path().write_text(json.dumps({"systems": [], "categories": [], "labels": {"A } ]": ["Fails", "Repairs"]}}, indent=indent), encoding="utf-8")
            register.held.cache_clear()
            self.install(here=True)
            self.assertEqual([s["now"] for s in data["systems"]], [s["now"] for s in self.data()["systems"]])
            self.assertEqual({"A } ]": ["Fails", "Repairs"]}, self.data()["labels"])

    def test_switching_all_of_them_off_takes_the_timer_away(self):
        self.install(without="all")
        self.assertEqual([], upkeep.running())
        self.timer.assert_called_with(None)
        self.assertIsNone(upkeep.faults())

    def test_only_one_computer_runs_them(self):
        self.install()
        self.edit(lambda data: data["defaults"].update(computer="another"))
        self.install()
        self.assertEqual("another", self.data()["defaults"]["computer"])
        self.timer.assert_called_with(None)
        self.install(here=True)
        self.assertEqual(state.computer(), self.data()["defaults"]["computer"])

    def test_nothing_is_published_until_the_owner_chose_where(self):
        self.install(without="chart-review,streamlining,use-check")
        self.commit()
        self.edit(lambda data: data.update(index=LINK))
        self.commit()
        with mock.patch.object(agents, "to_artifact") as publish, mock.patch.object(agents, "command") as command:
            self.assertEqual(0, self.upkeep())
            publish.assert_not_called()
            command.assert_not_called()

    def test_an_edit_goes_out_once_it_is_committed_and_only_once(self):
        self.publish_by_copy()
        self.assertEqual(0, self.upkeep())
        self.assertNotIn("Reworded", self.out.read_text(encoding="utf-8"))
        first = self.out.stat().st_mtime_ns
        self.edit(lambda data: data["systems"][0].update(goal="Reworded by the owner."))
        self.upkeep()
        self.assertEqual(first, self.out.stat().st_mtime_ns)
        self.commit()
        self.upkeep()
        self.assertIn("Reworded", self.out.read_text(encoding="utf-8"))
        with mock.patch.object(agents, "itself", side_effect=AssertionError("built again")):
            self.assertEqual(0, self.upkeep())

    def test_a_new_address_gets_the_page_even_when_the_page_is_the_same(self):
        self.publish_by_copy()
        self.upkeep()
        other = self.top / "other.html"
        self.install(publish=f"cp {{page}} '{other}'")
        self.upkeep()
        self.assertTrue(other.is_file())

    def test_a_page_that_would_lose_the_private_systems_stays_here(self):
        self.edit(lambda data: data.update(private=str(self.top / "missing")))
        self.publish_by_copy()
        self.assertEqual(1, self.upkeep())
        self.assertFalse(self.out.exists())

    def test_an_artifact_somebody_else_named_gets_nothing(self):
        self.edit(lambda data: data.update(index=LINK))
        self.install(without="chart-review,streamlining,use-check")
        self.commit()
        with mock.patch.object(agents, "to_artifact", return_value={"before": "1", "version": "2"}) as publish:
            self.assertEqual(0, self.upkeep())
            self.assertEqual(LINK, publish.call_args.args[2])
            self.edit(lambda data: data.update(index=LINK + "-elsewhere"))
            self.commit()
            self.assertEqual(1, self.upkeep())
            self.assertEqual(1, publish.call_count)

    def test_only_a_new_version_counts_as_published(self):
        for receipt in ({"error": "not signed in"}, {"before": "1", "version": "1"}, {}):
            with self.assertRaises(agents.Failed):
                index.confirm(receipt)

    def test_a_job_that_keeps_failing_rests_and_is_counted(self):
        self.publish_by_copy()
        self.install(publish="exit 3")
        with mock.patch.object(agents, "command", side_effect=agents.Failed("no")) as command:
            for _ in range(upkeep.TRIES + 2):
                self.upkeep()
            self.assertEqual(upkeep.TRIES, command.call_count)
        self.assertEqual(1, len(upkeep.faults()))
        self.install(publish=f"cp {{page}} '{self.out}'")
        self.assertEqual(0, self.upkeep())
        self.assertTrue(self.out.is_file())
        self.assertEqual([], upkeep.faults())

    def test_a_timer_that_stopped_is_counted(self):
        self.install()
        state.change(tick=time.time() - 2 * upkeep.DAY)
        self.assertEqual(1, len(upkeep.faults()))

    def test_no_agent_starts_until_something_waits_or_on_the_owners_work(self):
        self.install()
        self.commit()
        with mock.patch.object(agents, "run", return_value="A report.") as run:
            state.note("use-check", ran=time.time())
            self.upkeep()
            run.assert_not_called()
            self.edit(lambda data: data["systems"][0].update(checked="2020-01-01"))
            self.upkeep()
            run.assert_not_called()
            self.assertIn("not committed", state.job("chart-review")["waits"])
            self.commit()
            self.upkeep()
            self.assertEqual(1, run.call_count)
            self.assertIn("second reader", run.call_args.args[0])
            self.upkeep()
            self.assertEqual(1, run.call_count)

    def test_only_a_system_nothing_needs_is_flagged(self):
        look = {"why": "Nothing starts it.", "starts": "By hand.", "saw": "No output."}
        self.assertEqual(3, len(use.due()))
        for slug, finding in (("nightly-backup", "used"), ("failed-jobs", "unknown"), ("agent-lessons", "unused")):
            use.record_use({"system": slug, "finding": finding, **look})
        self.assertEqual([], use.due())
        self.assertEqual(["agent-lessons"], list(use.unused()))
        self.assertEqual(1, page_html().count("</i>Not in Use"))
        with mock.patch.dict(os.environ, {"SYSTEMIZER_ALONE": "1"}), self.assertRaises(Refused):
            use.record_use({"system": "agent-lessons", "finding": "kept", **look})
        use.record_use({"system": "agent-lessons", "finding": "kept", **look})
        self.assertEqual(0, page_html().count("</i>Not in Use"))
        with self.assertRaises(Refused):
            use.record_use({"system": "nightly-backup", "finding": "bypassed", "change": "never-begun", **look})

    def test_the_defaults_open_no_hint_of_their_own(self):
        before = {hint["id"]: hint["seen"] for hint in answers.found()}
        self.install()
        self.assertEqual(before, {hint["id"]: hint["seen"] for hint in answers.found()})


if __name__ == "__main__":
    unittest.main()
