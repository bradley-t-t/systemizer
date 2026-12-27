"""The systems Systemizer comes with must install once, keep out of the owner's way and never publish where nobody asked."""
import contextlib
import io
import json
import os
import pathlib
import re
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from systemizer.services.hints import HintAnswerService as answers
from systemizer.services.hints import UseService as use
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.pages.PagePieceService import pieces
from systemizer.services.pages.SystemPageService import page_html
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.DefaultListService import SOURCE, slugs
from systemizer.services.registers.SystemCheckService import counts
from systemizer.services.setups import HookSetupService as session_hook
from systemizer.services.setups import SkillSetupService as setup
from systemizer.services.setups import UpkeepSetupService as upkeep_setup
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import IndexPageService as index_page
from systemizer.services.upkeep import IndexSyncService as index
from systemizer.services.upkeep import ReleaseService as release
from systemizer.services.upkeep import TimerService as timer
from systemizer.services.upkeep import UpkeepService as upkeep
from systemizer.services.upkeep import UpkeepStateService as state

LINK = "https://claude.ai/artifact/made-up"
# Every default but the one that publishes: they would read this computer's own schedule and chats.
WITH_AGENTS = ",".join(upkeep_setup.NEED_AGENT)


class UpkeepTest(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.top = pathlib.Path(held.name).resolve()
        self.repo, self.out = self.top / "repo", self.top / "published.html"
        self.repo.mkdir()
        self.timer = mock.Mock(return_value=None)
        for patch in (mock.patch.object(state, "FOLDER", str(self.top / "state")), mock.patch.object(timer, "place", self.timer),
                      mock.patch.object(release, "ask"), mock.patch.object(index_page, "keep", return_value=None), mock.patch.object(setup, "outdated", return_value=False),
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

    def with_systems_of_their_own(self):
        """A register that was there before Systemizer's own systems were: three of the owner's, and nothing about the defaults."""
        def own(thing, does):
            return {"slug": thing, "name": thing.title(), "project": "House", "goal": f"Make sure {does}.", "stock": f"The {thing} still waiting.",
                    "keep": "low", "files": [f"other: the {thing} list"], "checked": "2026-12-25",
                    "now": {"nodes": [["in", f"New {thing.title()}\nThey arrive.", 0, 0], ["held", f"Waiting {thing.title()}\nNobody took them yet.", 1, 0, "stock"],
                                      ["out", f"Finished {thing.title()}\nThey leave.", 2, 0], ["count", f"Tally of {thing.title()}\nA number is read.", 0, 1, "check"]],
                            "edges": [["in", "held", "Comes in"], ["held", "out", "Goes out"], ["count", "held", "Counts", "info"]]}}
        data = {"categories": [["Home", ["House"]]],
                "systems": [own("dishes", "supper starts with clean plates"), own("letters", "post gets a reply"), own("plants", "no leaf dries out")]}
        self.path().write_text(json.dumps(data, indent=2), encoding="utf-8")
        register.held.cache_clear()

    def held(self):
        return [system["slug"] for system in self.data()["systems"]]

    def publish_by_copy(self):
        self.install(publish=f"cp {{page}} '{self.out}'", without=WITH_AGENTS)
        self.commit()

    def test_install_starts_every_default_a_new_setup_holds(self):
        self.install()
        self.assertEqual(list(slugs()), self.held())
        self.assertEqual(list(slugs()), upkeep.running())
        self.assertEqual({}, {name: lines for name, lines in counts().items() if lines and name != "untested"})

    def test_install_adds_every_default_once_and_leaves_a_clean_check(self):
        self.with_systems_of_their_own()
        before = self.path().read_text(encoding="utf-8")
        self.install()
        self.assertEqual(list(slugs()), self.held()[3:])
        self.assertEqual({"on"}, {self.data()["defaults"][slug] for slug in slugs()})
        lines = set(self.path().read_text(encoding="utf-8").splitlines())
        self.assertLess(len(set(before.splitlines()) - lines), 4)
        for slug in slugs():
            self.assertTrue((register.home() / "drawings" / f"{slug}.svg").is_file())
        # The owner's own three wait for a first reading of their goals, with the defaults there or not.
        found = counts()
        self.assertEqual({}, {name: lines for name, lines in found.items() if lines and name not in ("untested", "undrawn", "unanswered")})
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
        self.with_systems_of_their_own()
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

    def test_a_worktree_gets_the_entries_and_no_timer(self):
        self.git("worktree", "add", "-q", "-b", "a-change", str(self.top / "tree"))
        register.use(self.top / "tree" / "systems")
        self.install()
        self.assertIn("index-sync", self.held())
        self.assertIsNone(state.here())
        self.timer.assert_not_called()

    def test_nothing_is_published_until_the_owner_chose_where(self):
        self.install(without=WITH_AGENTS)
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
        self.install(without=WITH_AGENTS)
        self.commit()
        with mock.patch.object(agents, "to_artifact", return_value={"before": "1", "version": "2"}) as publish:
            self.assertEqual(0, self.upkeep())
            self.assertEqual(LINK, publish.call_args.args[2]["INDEX"])
            before = publish.call_count
            self.edit(lambda data: data.update(index=LINK + "-elsewhere"))
            self.commit()
            self.assertEqual(1, self.upkeep())
            self.assertEqual(before, publish.call_count)

    def test_an_artifact_gets_only_the_files_that_changed_and_the_page_last(self):
        self.edit(lambda data: data.update(index=LINK))
        self.install(without=WITH_AGENTS)
        self.commit()
        served, calls = {}, []

        def publish(_, folder, values):
            sent, gone, kept = (json.loads(values[name]) for name in ("FILES", "REMOVE", "KEPT"))
            calls.append(sent)
            lost = [name for name in kept if name not in served]
            if lost:
                return {"missing": lost}
            served.update({name: (folder / name).read_text(encoding="utf-8") for name in sent})
            for name in gone:
                del served[name]
            return {"before": "1", "version": "2"}

        def whole():
            loads = set(re.findall(r"pieces/[\w.-]+", served["index.html"]))
            self.assertEqual(loads | {"index.html"}, set(served))

        with mock.patch.object(agents, "to_artifact", side_effect=publish), mock.patch.object(index, "BATCH_SIZE", 60_000):
            self.assertEqual(0, self.upkeep())
            self.assertGreater(len(calls), 1)
            self.assertEqual(["index.html"], [name for sent in calls for name in sent if name == "index.html"])
            self.assertEqual("index.html", calls[-1][-1])
            whole()
            calls.clear()
            self.edit(lambda data: data["systems"][0].update(goal="Reworded by the owner."))
            self.commit()
            self.upkeep()
            self.assertEqual({"systems", self.held()[0], "index"}, {name.split("/")[-1].split(".")[0] for sent in calls for name in sent})
            self.assertTrue(any("Reworded" in words for words in served.values()))
            whole()
            del served[next(name for name in served if "network" in name)]
            self.edit(lambda data: data["systems"][0].update(goal="Reworded again."))
            self.commit()
            self.assertEqual(1, self.upkeep())
            self.assertEqual(0, self.upkeep())
            whole()

    def test_a_publish_session_is_not_listed_and_a_failed_one_leaves_its_log(self):
        self.install()
        calls, says = [], {}

        def claude(*words):
            calls.append(words)
            if words[0] == "--bg":
                at = re.search(r"to (\S+receipt\.json)", words[-1])[1]
                pathlib.Path(at).write_text(json.dumps(says), encoding="utf-8")
            return subprocess.CompletedProcess(words, 0, "backgrounded · abc1234\n" if words[0] == "--bg" else "what it did", "")

        with mock.patch.object(agents, "claude", side_effect=claude), mock.patch.object(agents, "LOOK_SECONDS", 0):
            left = self.repo / ".systemizer-cut-off"
            left.mkdir()
            (left / ".gitignore").write_text("*\n", encoding="utf-8")
            for held, log in (({"version": "2"}, False), ({"error": "refused"}, True)):
                calls.clear()
                says.clear()
                says.update(held)
                with agents.workplace() as place:
                    self.assertFalse(left.exists())
                    self.assertTrue(place.is_relative_to(self.repo))
                    self.assertEqual(held, agents.to_artifact("Write to {{RESULT}}: it.", place, {}))
                    status = subprocess.run(["git", "-C", str(self.repo), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
                    self.assertNotIn(".systemizer-", status)
                self.assertFalse(place.exists())
                begun = next(words for words in calls if words[0] == "--bg")
                self.assertNotIn("--add-dir", begun)
                self.assertIn("SKIP_PROMPT_HISTORY", begun[begun.index("--settings") + 1])
                self.assertEqual([("stop", "abc1234"), ("rm", "abc1234")], calls[-2:])
                self.assertEqual(log, agents.log_file().is_file())

    def test_the_pieces_hold_the_whole_page(self):
        page = page_html()
        files = pieces(page)
        words = "".join(words for name, words in files.items() if name.endswith(".txt"))
        self.assertEqual(page[page.index('<main id="main">') + 17:page.index("</main>")], words)
        for name, words in files.items():
            if name.endswith((".css", ".js")):
                self.assertIn(words, page)

    def test_only_a_new_version_counts_as_published(self):
        for receipt in ({"error": "not signed in"}, {"before": "1", "version": "1"}, {}):
            with self.assertRaises(agents.Failed):
                index.confirm(receipt)
        index.confirm({"before": "1", "version": "1", "same": True})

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
        self.install(without="routine-failure-door,owner-corrections,skill-lessons,streamlining,result-check")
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
        self.with_systems_of_their_own()
        look = {"why": "Nothing starts it.", "starts": "By hand.", "saw": "No output."}
        self.assertEqual(3, len(use.due()))
        for slug, finding in (("dishes", "used"), ("letters", "unknown"), ("plants", "unused")):
            use.record_use({"system": slug, "finding": finding, **look})
        self.assertEqual([], use.due())
        self.assertEqual(["plants"], list(use.unused()))
        self.assertEqual(1, page_html().count("</i>Not in Use"))
        with mock.patch.dict(os.environ, {"SYSTEMIZER_ALONE": "1"}), self.assertRaises(Refused):
            use.record_use({"system": "plants", "finding": "kept", **look})
        use.record_use({"system": "plants", "finding": "kept", **look})
        self.assertEqual(0, page_html().count("</i>Not in Use"))
        with self.assertRaises(Refused):
            use.record_use({"system": "dishes", "finding": "bypassed", "change": "never-begun", **look})

    def test_the_defaults_open_no_hint_of_their_own(self):
        self.with_systems_of_their_own()

        def grow(data):
            data["systems"][0]["now"]["nodes"] += [[f"more-{n}", f"More {n}\nA box.", 5, n] for n in range(17 - len(data["systems"][0]["now"]["nodes"]))]
            for system in data["systems"][1:]:
                system["now"]["nodes"] += [[f"more-{n}", f"More {n}\nA box.", 5, n] for n in range(10 - len(system["now"]["nodes"]))]
        self.edit(grow)
        before = {hint["id"]: hint["seen"] for hint in answers.found()}
        self.install()
        self.assertEqual(before, {hint["id"]: hint["seen"] for hint in answers.found()})


if __name__ == "__main__":
    unittest.main()
