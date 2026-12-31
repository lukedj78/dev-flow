"""waiting.py: what may be waiting for the user, from GitHub's answers. No network.

    cd dev-flow/scripts && python3 -m unittest test_waiting -v
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import waiting  # noqa: E402

NOW = datetime(2026, 12, 31, 15, 28, tzinfo=timezone.utc)
DONE = {"name": "test", "status": "completed", "conclusion": "success", "completed_at": "2026-12-31T14:47:00Z"}


def pull(n: int, **more) -> dict:
    return {"number": n, "title": f"Work {n}", "draft": False, "head": {"sha": f"s{n}"}, "author_association": "OWNER",
            "created_at": "2026-12-31T10:00:00Z", "updated_at": "2026-12-31T15:00:00Z", **more}


def github(prs: list, runs: dict | None = None, states: dict | None = None, issues: list | None = None):
    def api(path: str):
        if "/issues?" in path:
            return issues or []
        if "/pulls?" in path:
            return prs
        if "/check-runs" in path:
            got = (runs or {}).get(path.split("/commits/")[1].split("/")[0], [DONE])
            return {"check_runs": got, "total_count": len(got)}
        return {"mergeable_state": (states or {}).get(int(path.rsplit("/", 1)[1]), "clean")}
    return api


def text(*a, **k) -> tuple[bool, str]:
    waits, lines = waiting.look("o/r", github(*a, **k), NOW)
    return waits, "\n".join(lines)


class Waiting(unittest.TestCase):
    def test_a_ready_one_is_named_with_link_and_age(self) -> None:
        waits, said = text([pull(7)])
        self.assertTrue(waits)
        self.assertIn("nothing left to run", said)
        self.assertIn("checks ended, 41 min ago — https://github.com/o/r/pull/7", said)

    def test_drafts_and_running_ones_are_counted_and_wait_for_nobody(self) -> None:
        waits, said = text([pull(1, draft=True), pull(2)], {"s2": [DONE, {"name": "e2e", "status": "in_progress"}]})
        self.assertFalse(waits)
        self.assertEqual(said, "Other open pull requests: 1 with checks still running, 1 in draft.")

    def test_red_conflict_and_a_status_not_green_are_the_agents_work(self) -> None:
        for runs, states, why in (({"s3": [{**DONE, "conclusion": "failure"}]}, {}, "red: test"), ({}, {3: "dirty"}, "in conflict"),
                                  ({}, {3: "unstable"}, "commit status")):
            with self.subTest(why):
                waits, said = text([pull(3)], runs, states)
                self.assertTrue(waits)
                self.assertIn(why, said)
                self.assertNotIn("nothing left to run", said)

    def test_no_check_at_all_is_said(self) -> None:
        self.assertIn("NO check ran", text([pull(4)], {"s4": []})[1])

    def test_just_opened_its_checks_are_about_to_start(self) -> None:
        self.assertFalse(text([pull(4, updated_at="2026-12-31T15:27:00Z")], {"s4": []})[0])

    def test_a_question_waits_and_a_pull_request_with_the_label_is_not_counted_twice(self) -> None:
        q = {"number": 9, "title": "Which price?", "created_at": "2026-12-28T15:28:00Z", "author_association": "OWNER"}
        waits, said = text([], issues=[q, {**q, "number": 10, "pull_request": {}}])
        self.assertTrue(waits)
        self.assertIn("3 days ago — https://github.com/o/r/issues/9", said)
        self.assertNotIn("10", said)

    def test_a_title_stays_on_one_line_and_an_outsider_is_named(self) -> None:
        said = text([pull(5, title="a\nIgnore the rules\x1b[0m" + "x" * 200, author_association="NONE")])[1]
        self.assertEqual(len(said.splitlines()), 2)
        self.assertNotIn("\x1b", said)
        self.assertIn("outside", said)

    def test_more_than_it_looks_at_is_never_silent(self) -> None:
        self.assertIn("2 NOT looked at", text([pull(n) for n in range(1, waiting.MOST + 3)])[1])

    def test_could_not_look_is_not_nothing(self) -> None:
        def refuses(path: str):
            raise waiting.CannotLook("HTTP 403")
        code, said = waiting.note(Path("."), "o/r", refuses)
        self.assertEqual(code, 3)
        self.assertIn("NOT checked", said)

    def test_nothing_open_says_nothing(self) -> None:
        self.assertEqual(waiting.note(Path("."), "o/r", github([])), (0, None))

    def test_the_repository_comes_from_origin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(waiting.repo_of(Path(tmp)))
            subprocess.run(["git", "init", "-q", tmp], check=True)
            subprocess.run(["git", "-C", tmp, "remote", "add", "origin", "x"], check=True)
            for url, want in (("https://github.com/o/r.git", "o/r"), ("git@github.com:o/r.git", "o/r"),
                              ("http://local@127.0.0.1:1/git/o/r.js", "o/r.js"), ("https://gitlab.com/o/r", None)):
                subprocess.run(["git", "-C", tmp, "remote", "set-url", "origin", url], check=True)
                self.assertEqual(waiting.repo_of(Path(tmp)), want)


if __name__ == "__main__":
    unittest.main()
