"""Tests for own_tests.py: one issue per cause and not per test, never twice, never for somebody's work in progress."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import own_tests as own  # noqa: E402
import triage as tr  # noqa: E402
from live import DidNotRun, results  # noqa: E402
from test_live import Issues  # noqa: E402


class Hub(Issues):
    def __init__(self):
        super().__init__()
        self.said = {}

    def comments(self, n):
        return [{"body": x} for x in self.said.get(n, [])]

    def comment(self, n, body):
        self.said.setdefault(n, []).append(body)

    def closed_issues(self, since):
        return []

    def issue(self, n):
        return self.open_issues()[n - 1]


class Look(unittest.TestCase):
    def go(self, *runs, **kw):
        left = iter(runs)

        def attempt():
            got = next(left)
            if isinstance(got, Exception):
                raise got
            return got
        return own.look("unit", attempt, 2, **kw)

    def test_all_green_runs_once(self):
        self.assertEqual(self.go({"a:x": None}), [])

    def test_red_is_repeated_and_the_unstable_told_apart(self):
        red = self.go({"a:sum": "5, not 4", "a:wait": "late", "a:ok": None, "a:luck": None},
                      {"a:sum": "5, not 4", "a:wait": None, "a:ok": None, "a:luck": "no"})
        self.assertEqual({x["name"]: x["always"] for x in red}, {"a:sum": True, "a:wait": False, "a:luck": False})

    def test_one_that_fails_twice_in_a_row_is_still_found_unstable(self):
        runs, now = iter([{"a:luck": "no"}, {"a:luck": "no"}, {"a:luck": None}] * 2), iter([0, 100, 100, 0, 200, 200])
        (one,) = own.look("unit", lambda: next(runs), 3, clock=lambda: 0)
        self.assertEqual((one["always"], one["how"]), (False, "2 of 3"))
        (one,) = own.look("unit", lambda: next(runs), 3, minutes=4, clock=lambda: next(now))   # 100 seconds for two: time for a third
        self.assertEqual(one["how"], "2 of 3")

    def test_a_slow_suite_stops_at_two(self):
        now = iter([0, 400])
        (one,) = own.look("e2e", lambda: {"a:x": "no"}, 5, clock=lambda: next(now))
        self.assertEqual(one["how"], "2 of 2")

    def test_what_ci_saw_is_listed_even_if_it_passes_here(self):
        (one,) = self.go(*[{"a:slow page": None, "a:x": None}] * 2, seen=["slow"])
        self.assertEqual((one["always"], one["how"]), (False, "0 of 2, and seen failing in CI"))
        with self.assertRaisesRegex(tr.Refused, "no test here is called 'gone'"):
            self.go({"a:x": None}, seen=["gone"])

    def test_a_second_run_that_breaks_does_not_lose_the_first(self):
        self.assertEqual(len(self.go({"a:x": "no"}, DidNotRun("no file"))), 1)

    def test_the_same_error_is_one_group_whatever_its_numbers(self):
        same = {f"a:t{n}": f"port {n}000 refused" for n in range(20)}
        red = self.go({**same, "a:sum": "5, not 4", "a:wait": "port 1 refused"}, {**same, "a:sum": "5, not 4", "a:wait": None})
        self.assertEqual([len(g) for g in own.grouped(red)], [1, 20, 1])


class File(unittest.TestCase):
    def setUp(self):
        self.t = Hub()

    def found(self, **tests):
        return {"branch": "develop", "commit": "abc", "command": "vitest", "red": [
            {"name": f"a:{k}", "key": f"tests/unit/a:{k}", "always": v, "why": "no", "how": "2 of 2"} for k, v in tests.items()]}

    def file(self, found, *tests, cause="The total ignores the discount", **kw):
        return own.file(self.t, found, cause, [], [f"a:{x}" for x in tests], **kw)

    def test_twenty_tests_and_one_cause_are_one_issue_with_all_of_them(self):
        found = self.found(**{f"t{n:02}": True for n in range(20)})
        own.file(self.t, found, "The database does not start", [1], [], change="#41")
        ((title, key, body),) = self.t.made
        self.assertEqual((title, key), ("The database does not start", "tests/unit/a:t00"))
        self.assertEqual(body.count("`tests/unit/a:t"), 20)
        self.assertIn("Red since: #41", body)
        self.assertTrue(body.startswith("**Where it comes from:** the project's own tests\n"))

    def test_the_next_night_adds_nothing_whoever_words_the_cause(self):
        found = self.found(x=True, y=True)
        self.file(found, "x", "y")
        self.assertIn("already in #1", self.file(found, "y", cause="Something else entirely"))
        self.assertEqual(len(self.t.made), 1)

    def test_one_more_test_for_the_same_cause_joins_the_issue(self):
        found = self.found(x=True, y=True)
        self.file(found, "x")
        self.assertEqual(self.file(found, "y", issue=1), "1 added to #1")
        self.assertIn("nothing to add", self.file(found, "x", "y"))
        self.assertEqual(len(self.t.made), 1)

    def test_an_unstable_test_never_shares_an_issue_with_a_broken_one(self):
        found = self.found(x=True, y=False)
        with self.assertRaisesRegex(tr.Refused, "Two issues"):
            self.file(found, "x", "y")
        self.file(found, "y")
        self.assertTrue(self.t.made[0][0].startswith("Unstable: "))

    def test_a_cause_is_asked_and_so_are_the_tests(self):
        for kw in ({"cause": "sum"}, {"cause": "It breaks for anna@mail.it"}):
            with self.assertRaises(tr.Refused):
                self.file(self.found(x=True), "x", **kw)
        with self.assertRaisesRegex(tr.Refused, "say which tests"):
            self.file(self.found(x=True))


class Command(unittest.TestCase):
    """The command itself on a real repository, with a stand-in for the test runner."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root, self.t, self.out = Path(d.name, "work"), Hub(), Path(d.name, "red.json")
        self.git("init", "-q", "--bare", "-b", "develop", str(Path(d.name, "hub")), at=d.name)
        self.git("clone", "-q", str(Path(d.name, "hub")), str(self.root), at=d.name)
        self.git("checkout", "-q", "-b", "develop")
        self.commit("first")
        self.git("push", "-q", "origin", "develop")

    def git(self, *args, at=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=at or self.root, check=True,
                       capture_output=True)

    def commit(self, text):
        (self.root / "app.txt").write_text(text)
        self.git("add", "app.txt")
        self.git("commit", "-qm", text)

    def main(self, xml):
        runner = self.root / "runner.py"
        runner.write_text(f"open('out.xml', 'w').write({xml!r})\n" if xml else "raise SystemExit(1)\n")
        with mock.patch.object(own.tr, "tracker", lambda *_: self.t):
            return own.main(["run", "--repo", "o/r", "--out", str(self.out), "--suite", "unit", "--run", f"{sys.executable} runner.py", "--junit", "out.xml",
                             "--root", str(self.root)])

    def test_exit_codes(self):
        ok = '<testsuite><testcase classname="a" name="home"/></testsuite>'
        self.assertEqual(self.main(ok), 0)
        self.assertEqual(self.main(None), 3)
        self.assertEqual(self.t.made, [])
        self.assertEqual(self.main(ok.replace("/></", '><failure message="no title"/></testcase></')), 1)
        self.assertEqual(self.t.made, [])   # looking opens nothing
        with mock.patch.object(own.tr, "tracker", lambda *_: self.t):
            self.assertEqual(own.main(["file", "--repo", "o/r", "--from", str(self.out), "--cause", "The home has no title",
                                       "--group", "1-1"]), 0)
        self.assertIn("on `develop`, commit", self.t.made[0][2])

    def test_work_in_progress_opens_no_issue(self):
        (self.root / "app.txt").write_text("half done")
        self.assertEqual(self.main("<x/>"), 2)
        self.commit("not merged")
        self.assertEqual(self.main("<x/>"), 2)
        self.assertEqual(self.t.made, [])

    def test_red_in_one_browser_is_red(self):
        path = self.root / "two.xml"
        case = '<testcase classname="a" name="pay">{}</testcase>'
        path.write_text("<s>" + case.format('<failure message="no"/>') + case.format("") + "</s>")
        self.assertEqual(results(path), {"a:pay": "no"})


if __name__ == "__main__":
    unittest.main()
