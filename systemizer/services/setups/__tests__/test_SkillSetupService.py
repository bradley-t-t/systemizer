"""Installing the skills must never cost a user a file of their own."""
import contextlib
import hashlib
import io
import pathlib
import tempfile
import unittest
from unittest import mock

import systemizer.services.setups.SkillSetupService as setup


class SkillSetupTest(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.home = pathlib.Path(held.name)

    def install(self):
        with contextlib.redirect_stdout(io.StringIO()):
            setup.install(self.home)

    def write(self, name, text, file="SKILL.md"):
        path = self.home / name / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_writes_both_skills_and_replaces_its_own(self):
        self.install()
        self.assertEqual({"system", "systems"}, {path.name for path in self.home.iterdir()})
        old = self.write("systems", f"an older version\n{setup.OURS}\n")
        self.install()
        self.assertEqual(setup.skills()["systems"].read_text(encoding="utf-8"), old.read_text(encoding="utf-8"))

    def test_keeps_what_the_setup_adds(self):
        self.install()
        added = self.write("systems", "ours", "SETUP.md")
        self.install()
        self.assertEqual("ours", added.read_text(encoding="utf-8"))

    def test_a_skill_of_the_users_own_stops_it_before_anything_is_written(self):
        own = self.write("systems", "the user's own")
        with self.assertRaises(SystemExit):
            self.install()
        self.assertEqual("the user's own", own.read_text(encoding="utf-8"))
        self.assertFalse((self.home / "system").exists())

    def test_the_former_skill_goes_only_when_nobody_changed_it(self):
        former = self.write(setup.FORMER, "as shipped")
        self.install()
        self.assertTrue(former.exists())
        with mock.patch.object(setup, "FORMER_HASH", hashlib.sha256(b"as shipped").hexdigest()):
            self.install()
        self.assertFalse(former.parent.exists())


if __name__ == "__main__":
    unittest.main()
