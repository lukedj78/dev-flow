"""The issue a watch keeps: opened, rewritten, closed, and never closed for not knowing."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keep_issue as k  # noqa: E402


class Keep(unittest.TestCase):
    def setUp(self):
        self.rows, self.calls = [], []

    def gh(self, *a):
        self.calls.append(a)
        return json.dumps(self.rows) if a[1] == "list" else "https://github.com/o/r/issues/9\n"

    def has(self, number=7, title="T", login="app/github-actions"):
        self.rows.append({"number": number, "title": title, "author": {"login": login}})

    def did(self, state, body="b"):
        k.keep("T", state, body, self.gh)
        return [c[1] for c in self.calls if c[1] != "list"]

    def test_work_opens_one_issue_then_rewrites_it(self):
        self.assertEqual(self.did("act"), ["create"])
        self.calls.clear()
        self.has()
        self.assertEqual(self.did("act"), ["edit"])

    def test_nothing_left_closes_it(self):
        self.has()
        self.assertEqual(self.did("clear"), ["close"])

    def test_nothing_left_and_nothing_open_does_nothing(self):
        self.assertEqual(self.did("clear"), [])

    def test_not_knowing_closes_nothing_and_opens_nothing(self):
        self.assertEqual(self.did("unknown"), [])
        self.has()
        self.assertEqual(self.did("unknown"), [])

    def test_a_persons_issue_with_the_same_title_is_left_alone(self):
        self.has(login="somebody")
        self.assertEqual(self.did("clear"), [])

    def test_a_title_that_only_looks_alike_is_left_alone(self):
        self.has(title="T, but another")
        self.assertEqual(self.did("clear"), [])

    def test_a_long_report_is_cut_under_githubs_limit(self):
        self.did("act", "x" * 90_000)
        body = self.calls[-1][self.calls[-1].index("--body") + 1]
        self.assertLess(len(body), 65_536)
        self.assertIn("Cut here", body)


if __name__ == "__main__":
    unittest.main()
