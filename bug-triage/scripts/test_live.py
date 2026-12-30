"""Tests for live.py: only what fails twice is a bug, a check that did not run is not, and nothing private is written."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live  # noqa: E402
import triage as tr  # noqa: E402

URL = "https://shop.example"


class Issues(tr.Tracker):
    def __init__(self):
        super().__init__("o/r", api=None)
        self.made = []

    def open_issues(self):
        return [{"number": n, "body": f"<!-- bug-report {k} -->\n{b}", "labels": []} for n, (_, k, b) in enumerate(self.made, 1)]

    def closed_duplicates(self):
        return []

    def bug_label(self):
        return "bug"

    def ensure(self, name, *_):
        return name

    def add(self, n, names):
        pass

    def any_issue(self, n):
        raise RuntimeError("HTTP 404")

    def create(self, title, key, body, bug):
        self.made.append((title, key, body))
        return len(self.made)


class Check(unittest.TestCase):
    def setUp(self):
        self.t, self.waits = Issues(), []

    def go(self, *runs):
        left = iter(runs)
        return live.check(self.t, URL, lambda: next(left), 120, "https://run", self.waits.append)

    def test_healthy_runs_once(self):
        self.assertEqual(self.go({"a:home": None}), [])
        self.assertEqual(self.waits, [])

    def test_only_what_fails_twice(self):
        self.assertEqual(self.go({"a:home": "x", "a:cart": None}, {"a:home": None, "a:cart": "x"}), [])
        self.assertEqual(self.waits, [120])
        self.go({"a:home": "x", "a:cart": "y"}, {"a:home": None, "a:cart": "y"})
        ((title, key, body),) = self.t.made
        self.assertEqual((title, key), ("Production: cart", "live/a:cart"))
        self.assertIn("Where: production", body)
        self.assertTrue(body.startswith("**Where it comes from:** the check of the published version\n"))

    def test_the_same_failure_opens_one_issue(self):
        for _ in range(2):
            self.go(*[{"a.spec.ts:sign in › works": "x", "a:b": None}] * 2)
        self.assertEqual([k for _, k, _ in self.t.made], ["live/a.spec.ts:sign-in-works"])

    def test_a_site_that_is_down_is_one_issue(self):
        self.go(*[{"a:home": "refused", "a:cart": "refused"}] * 2)
        self.assertEqual([k for _, k, _ in self.t.made], ["live/everything"])

    def test_nothing_private_in_the_issue(self):
        with mock.patch.dict(os.environ, {"LIVE_PASSWORD": "hunter2hunter2"}):
            self.go(*[{"a:home": "sent hunter2hunter2 for anna@mail.it", "a:b": None}] * 2)
        body = self.t.made[0][2]
        self.assertIn("sent [hidden] for [email]", body)


class Command(unittest.TestCase):
    """The command itself, with a stand-in for the test runner."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root, self.t = Path(d.name), Issues()

    def main(self, xml, code=0, before=""):
        (self.root / "runner.py").write_text(
            f"import os, sys\n{before}\nassert os.environ['LIVE_URL'] == {URL!r} and 'GH_TOKEN' not in os.environ\n"
            + (f"open('live.xml', 'w').write({xml!r})\n" if xml else "") + f"sys.exit({code})\n")
        with mock.patch.object(live.tr, "tracker", lambda *_: self.t), mock.patch.dict(os.environ, {"GH_TOKEN": "x"}):
            return live.main(["--repo", "o/r", "--url", URL + "/", "--run", f"{sys.executable} runner.py", "--junit", "live.xml",
                              "--wait", "0", "--root", str(self.root)])

    def test_exit_codes(self):
        ok = '<testsuites><testsuite><testcase classname="a" name="home"/></testsuite></testsuites>'
        bad = ok.replace('name="home"/>', 'name="home"><failure message="no title&#10;more"/></testcase>')
        self.assertEqual(self.main(ok), 0)
        self.assertEqual(self.main(bad, 1), 1)
        self.assertEqual(self.t.made[0][:2], ("Production: home", "live/a:home"))
        self.assertNotIn("more", self.t.made[0][2])

    def test_a_check_that_did_not_run_opens_nothing(self):
        skipped = '<testsuite><testcase classname="a" name="home"><skipped/></testcase></testsuite>'
        ok = '<testsuite><testcase classname="a" name="home"/></testsuite>'
        (self.root / "live.xml").write_text(ok)     # left by an older run: must not count
        for xml, code in ((None, 1), ("<broken", 0), (skipped, 0), ("<testsuites/>", 0), (ok, 1)):
            self.assertEqual(self.main(xml, code), 3, (xml, code))
        self.assertEqual(self.t.made, [])

    def test_only_a_published_address(self):
        for url in ("http://shop.example", "https://localhost", "https://u:p@shop.example", "shop.example"):
            with self.assertRaises(tr.Refused):
                live.address(url)


if __name__ == "__main__":
    unittest.main()
