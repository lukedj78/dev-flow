"""waiting.py: what may be waiting for the user, from GitHub's answers. No network.

    cd dev-flow/scripts && python3 -m unittest test_waiting -v
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import waiting  # noqa: E402

NOW = datetime(2026, 12, 31, 15, 28, tzinfo=timezone.utc)
DONE = {"name": "test", "status": "completed", "conclusion": "success", "completed_at": "2026-12-31T14:47:00Z"}


def pull(n: int, **more) -> dict:
    return {"number": n, "title": f"Work {n}", "draft": False, "head": {"sha": f"s{n}"}, "author_association": "OWNER",
            "created_at": "2026-12-31T10:00:00Z", "updated_at": "2026-12-31T15:00:00Z", **more}


def github(prs: list, runs: dict | None = None, states: dict | None = None, issues: list | None = None, comments: dict | None = None,
           files: dict | None = None, statuses: list | None = None):
    def api(path: str):
        if "/files?" in path:
            return [{"filename": f} for f in (files or {}).get(int(path.split("/pulls/")[1].split("/")[0]), ["src/a.ts"])]
        if "/status?" in path:
            if statuses is None:
                raise waiting.CannotLook("gh: Resource not accessible by integration (HTTP 403)")
            return {"statuses": statuses}
        if "/comments?" in path:
            return (comments or {}).get(int(path.split("/issues/")[1].split("/")[0]), [])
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

    def test_an_identical_update_of_git_flow_is_listed_with_the_others(self) -> None:
        gf, api = waiting.git_flow(), github([pull(3)], files={3: [".github/git-flow/gitflow.py"]})
        for found, root, first in (("only brings", Path("."), "nothing left to run"), (gf.CannotCheck("it differs"), Path("."), "Only the user can merge these"),
                                   ("only brings", None, "Only the user can merge these")):   # no clone here: it stays the user's
            with self.subTest(first=first, root=root), mock.patch.object(gf, "only_an_update", side_effect=[found]), mock.patch.object(gf, "load_config", lambda _: {}):
                self.assertIn(first, waiting.look("o/r", api, NOW, root)[1][0])

    def test_what_changes_the_checks_is_the_users_green_or_not(self) -> None:
        files = {3: ["src/a.ts", ".github/workflows/git-flow.yml"]}
        for runs, states in (({}, {}), ({"s3": [{**DONE, "conclusion": "failure"}]}, {}), ({}, {3: "dirty"}), ({}, {3: "unstable"})):
            with self.subTest(runs=runs, states=states):
                waits, said = text([pull(3)], runs, states, files=files)
                self.assertTrue(waits)
                self.assertIn("Only the user can merge these", said.splitlines()[0])
                self.assertIn("/pull/3", said)
                self.assertNotIn("an agent's work", said)

    def test_a_check_github_never_started_is_not_red(self) -> None:
        gf = waiting.git_flow()
        with mock.patch.object(gf, "unstarted", lambda repo, run: gf.UNPAID if run["name"] == "test" else None):
            slept = {**DONE, "conclusion": "failure"}
            said = text([pull(3)], {"s3": [slept]}, {3: "unstable"}, statuses=[])[1]
            self.assertIn("nothing left to run", said)
            self.assertIn("never started test", said)
            self.assertIn("red: lint", text([pull(3)], {"s3": [slept, {**slept, "name": "lint"}]})[1])

    def test_a_status_it_may_not_read_is_a_doubt_and_a_pending_one_is_running(self) -> None:
        self.assertIn("one may be red", text([pull(3)], states={3: "unstable"})[1])
        self.assertFalse(text([pull(3)], states={3: "unstable"}, statuses=[{"context": "security-review", "state": "pending"}])[0])
        old = {"s3": [{**DONE, "completed_at": "2026-12-31T13:00:00Z"}]}
        self.assertIn("never ended: security-review", text([pull(3)], old, {3: "unstable"}, statuses=[{"context": "security-review", "state": "pending"}])[1])

    def test_red_conflict_and_a_status_not_green_are_the_agents_work(self) -> None:
        for runs, states, why in (({"s3": [{**DONE, "conclusion": "failure"}]}, {}, "red: test"), ({}, {3: "dirty"}, "in conflict"),
                                  ({}, {3: "unstable"}, "red: security-review")):
            with self.subTest(why):
                waits, said = text([pull(3)], runs, states, statuses=[{"context": "security-review", "state": "failure"}])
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

    Q = {"number": 34, "title": "Go on?", "created_at": "2026-12-28T15:28:00Z", "author_association": "OWNER", "comments": 1, "labels": []}

    def put_off(self, day: str, who: str = "OWNER") -> dict:
        return {"body": f"<!-- dev-flow:later {day} -->\n⏳ {day} — three weeks of use", "author_association": who}

    def test_put_off_it_is_shown_apart_and_waits_for_nobody_until_its_day(self) -> None:
        waits, said = text([], issues=[self.Q], comments={34: [self.put_off("2027-01-21")]})
        self.assertFalse(waits)
        self.assertIn("NOT to be asked now", said)
        self.assertIn("#34 «Go on?» — from 2027-01-21: three weeks of use — https", said)
        for day in ("2026-12-31", "2026-12-30"):
            self.assertTrue(text([], issues=[self.Q], comments={34: [self.put_off(day)]})[0])

    def test_the_last_word_counts_and_an_outsider_hides_nothing(self) -> None:
        self.assertTrue(text([], issues=[self.Q], comments={34: [self.put_off("2027-01-21"), self.put_off("2026-12-31")]})[0])
        self.assertTrue(text([], issues=[self.Q], comments={34: [self.put_off("2027-01-21", "NONE")]})[0])

    def test_a_ready_pull_request_can_be_put_off_too(self) -> None:
        waits, said = text([pull(7)], comments={7: [self.put_off("2027-01-02")]})
        self.assertFalse(waits)
        self.assertIn("from 2027-01-02", said)

    def test_a_stage_waits_for_its_sprint(self) -> None:
        stage = {**self.Q, "comments": 0, "state": "open", "labels": [{"name": "stage"}, {"name": "needs decision"}], "user": {"login": "o"},
                 "body": '<!-- dev-flow:stage {"after": 1} -->'}

        def api_with(left: int):
            sprint = {"number": 1, "title": "Sprint 1", "state": "open", "due_on": "2027-01-20T00:00:00Z", "open_issues": left, "closed_issues": 3}

            def api(path: str):
                if "/milestones" in path:
                    return [sprint]
                if "/permission" in path:
                    return {"permission": "admin"}
                if "/issues?milestone=" in path:
                    return [{"labels": []}] * left
                return [stage] if "/issues?" in path else []
            return api
        waits, lines = waiting.look("o/r", api_with(2), NOW)
        self.assertFalse(waits)
        self.assertIn("when the sprint before it is done", "\n".join(lines))
        self.assertTrue(waiting.look("o/r", api_with(0), NOW)[0])

    def test_putting_off_writes_what_it_reads_back(self) -> None:
        sent = []

        def api(path: str, body: dict | None = None):
            if body:
                return sent.append({**body, "author_association": "OWNER"})
            return {"state": "open", "labels": [{"name": "needs decision"}]}
        waiting.put_off("o/r", 34, "2027-01-21", "dopo,\n tra tre settimane", api, NOW)
        self.assertEqual(waiting.put_off_until("o/r", 34, lambda path: sent, "2026-12-31"), ("2027-01-21", "dopo, tra tre settimane"))
        for until, why in (("2026-12-31", "x"), ("soon", "x"), ("2027-01-21", " ")):
            with self.assertRaises(ValueError):
                waiting.put_off("o/r", 34, until, why, api, NOW)
        self.assertEqual(len(sent), 1)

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
