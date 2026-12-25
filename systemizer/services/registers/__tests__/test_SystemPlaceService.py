"""A `files` line is looked for in the repository it names, and is only called gone where this computer can tell."""
import json
import pathlib
import subprocess
import tempfile
import unittest

from systemizer.services.registers import SystemPlaceService as places
from systemizer.services.registers import SystemRegistryService as register


class SystemPlaceTest(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.top = pathlib.Path(held.name).resolve()
        self.repo, self.other = self.top / "setup", self.top / "website"
        for name in ("setup/systems/note.txt", "setup/jobs/copy.py", "website/jobs/report.py"):
            (self.top / name).parent.mkdir(parents=True, exist_ok=True)
            (self.top / name).write_text("x", encoding="utf-8")
        for repo in (self.repo, self.other):
            self.git(repo, "init", "-q", "-b", "main")
            self.git(repo, "add", "-A")
            self.git(repo, "commit", "-qm", "x")
        # The checkout is its own origin, so its main branch can be read without a network.
        self.git(self.other, "remote", "add", "origin", str(self.other))
        self.git(self.other, "fetch", "-q", "origin")
        self.addCleanup(places.listing.cache_clear)
        self.use({"setup": ["."], "website": [str(self.top / "nowhere"), str(self.other)], "app": [str(self.top / "nowhere")]})

    @staticmethod
    def git(repo, *words):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True)

    def use(self, repositories):
        data = {"categories": [], "systems": [], **({"repositories": repositories} if repositories else {})}
        (self.repo / "systems" / register.NAME).write_text(json.dumps(data), encoding="utf-8")
        register.use(self.repo / "systems")
        places.listing.cache_clear()

    def judged(self, *files):
        return places.stale_paths([{"slug": "a", "files": list(files)}])

    def test_a_named_repository_is_read_on_its_main_branch(self):
        (self.other / "jobs" / "new.py").write_text("x", encoding="utf-8")
        self.assertEqual((["a website:jobs/new.py"], []), self.judged("website:jobs/report.py", "website:jobs/", "website:jobs/new.py"))

    def test_this_repository_goes_by_its_name_too(self):
        self.assertEqual("jobs/copy.py", places.own("setup:jobs/copy.py"))
        self.assertIsNone(places.own("website:jobs/report.py"))
        self.assertEqual((["a setup:jobs/gone.py"], []), self.judged("setup:jobs/copy.py", "setup:jobs/gone.py"))

    def test_what_is_not_on_this_computer_is_untested(self):
        lines = ("app:main.py", "~/no-such-folder/x", "server:crontab nightly", "other:the bank's own alert")
        self.assertEqual(([], [f"a {line}" for line in lines]), self.judged(*lines))

    def test_without_repositories_a_missing_path_is_gone(self):
        self.use(None)
        self.assertEqual((["a jobs/gone.py", "a website:jobs/report.py"], []), self.judged("jobs/copy.py", "jobs/gone.py", "website:jobs/report.py"))


if __name__ == "__main__":
    unittest.main()
