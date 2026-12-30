"""Tests for tasks_file.py and changed.py, on a real Git repository and test_flow's in-memory GitHub."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import changed  # noqa: E402
import flow  # noqa: E402
import meta_io  # noqa: E402
import tasks_file  # noqa: E402
from meta_tracker import record_issues  # noqa: E402
from task_key import task_key  # noqa: E402
from test_flow import Hub  # noqa: E402

LOGIN = """- [ ] **Login** — the form signs a user in
  - Acceptance: wrong password shows an error
  - Estimated: 4h
"""
LOGOUT = "- [ ] **Logout** — ends the session\n"
BODY = "the form signs a user in\n\n- Acceptance: wrong password shows an error\n- Estimated: 4h\n\n---\nArea: **Auth**"
KEY, KEY2 = task_key("- [ ] **Login** — x"), task_key("- [ ] **Logout** — x")


class Changed(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.hub = Path(tmp.name), Hub()
        (self.root / ".workflow").mkdir()
        self.git("init", "-q")
        self.tasks(LOGIN + LOGOUT)
        self.hub.issue(1, body=BODY, title="Login")
        self.hub.issue(2, body="ends the session", title="Logout")
        meta = {"tracker": {"provider": "github", "project": {"repo": "o/r"}}}
        self.meta(record_issues(meta, {KEY: "#1", KEY2: "#2"}, self.root))

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True)

    def tasks(self, text: str) -> None:
        (self.root / tasks_file.TASKS).write_text("# T\n\n## Epic: Auth\n\n" + text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")

    def meta(self, value: dict | None = None) -> dict:
        path = self.root / ".workflow/meta.json"
        if value is not None:
            meta_io.write_json(path, value)
        return meta_io.read_meta(path)["tracker"]

    def run_cli(self, *args: str, tool=changed):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tool.main([str(self.root), *args], api=self.hub)
        return code, out.getvalue(), err.getvalue()

    def apply(self, *args: str) -> dict:
        code, out, err = self.run_cli("apply", *args)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_nothing_changed_nothing_said(self) -> None:
        self.tasks(LOGIN.replace("4h", "2d").replace("[ ]", "[x]") + LOGOUT)   # the tracker owns estimate and state
        self.assertEqual(self.apply()["told"], [])
        self.assertEqual(self.hub.writes, [])

    def test_the_old_words_are_replaced_and_peoples_words_stay(self) -> None:
        self.hub.issues[1]["body"] = BODY.replace("\n", "\r\n") + "\r\n\r\nAsk Anna about SSO \r\n"
        self.tasks(LOGIN.replace("shows an error", "locks after five tries\n  - Acceptance: a reset link") + LOGOUT)
        got = self.apply("--lang", "it")
        self.assertEqual(got["told"], [{"issue": "#1", "title": "Login", "what": "changed"}])
        self.assertEqual(self.hub.issues[1]["body"], BODY.replace(
            "shows an error", "locks after five tries\n- Acceptance: a reset link").replace("\n", "\r\n")
            + "\r\n\r\nAsk Anna about SSO \r\n")
        said = self.hub.comments[1][0]["body"]
        self.assertIn("> - Acceptance: wrong password shows an error", said)
        self.assertIn("> - Acceptance: a reset link", said)
        self.assertIn("La descrizione è aggiornata", said)
        writes = len(self.hub.writes)
        self.apply()
        self.assertEqual(len(self.hub.writes), writes)

    def test_words_a_person_edited_are_left_and_the_comment_says_so(self) -> None:
        mine = BODY.replace("shows an error", "shows OUR error")
        self.hub.issues[1]["body"] = mine
        self.tasks(LOGIN.replace("shows an error", "locks the account") + LOGOUT)
        self.apply()
        self.assertEqual(self.hub.issues[1]["body"], mine)
        self.assertIn("not touched", self.hub.comments[1][0]["body"])

    def test_words_that_stand_twice_are_not_guessed(self) -> None:
        self.assertEqual(changed.corrected("a\nb\na", ["a"], ["c"]), ("a\nb\na", "none"))
        self.assertEqual(changed.corrected("a\nb", ["a", "b"], ["a", "c"]), ("a\nc", "all"))
        self.assertEqual(changed.corrected("a\nc", ["a", "b"], ["a", "c"]), ("a\nc", "all"))
        self.assertEqual(changed.corrected("a\nb\nx", ["a", "b"], ["a"]), ("a\nx", "all"))

    def test_unattended_says_it_once_and_leaves_the_repository_alone(self) -> None:
        before = self.meta()
        self.tasks(LOGIN.replace("shows an error", "locks the account") + LOGOUT)
        code, out, _ = self.run_cli("check", tool=flow)
        self.assertEqual((code, json.loads(out)["requirements_to_tell"][0]["issue"]), (0, "#1"))
        self.apply("--no-record")
        self.assertEqual(self.apply("--no-record")["told"], [])
        self.assertEqual(len(self.hub.comments[1]), 1)
        self.assertEqual(self.meta(), before)
        self.assertFalse(json.loads(self.run_cli("check", tool=flow)[1])["needs_an_agent"])
        self.apply()
        self.assertEqual(len(self.hub.comments[1]), 1)
        self.assertNotEqual(self.meta(), before)

    def test_a_change_in_work_under_way_or_done_is_named(self) -> None:
        self.hub.issue(1, "status: in progress", body=BODY)
        self.hub.issue(2, state="closed")
        self.tasks(LOGIN.replace("shows an error", "locks") + LOGOUT.replace("session", "session everywhere"))
        got = self.apply()
        self.assertEqual({x["issue"] for x in got["look_at"]}, {"#1", "#2"})
        self.assertNotIn(2, self.hub.comments)
        self.assertEqual({x["issue"] for x in self.apply()["look_at"]}, {"#2"})   # until somebody settles it
        self.assertEqual(self.run_cli("told", "2")[0], 0)
        self.assertEqual(self.apply()["look_at"], [])

    def test_what_is_merged_and_waits_for_the_tester_keeps_its_criteria(self) -> None:
        self.hub.issue(1, "status: in testing", body=BODY)
        self.tasks(LOGIN.replace("shows an error", "locks") + LOGOUT)
        self.assertIn("merged", self.apply()["look_at"][0]["why"])
        self.assertEqual(json.loads(self.run_cli("check", tool=flow)[1])["requirements_to_tell"], [])
        self.assertEqual((self.hub.issues[1]["body"], self.hub.comments.get(1)), (BODY, None))

    def test_the_check_sees_new_work_in_a_task_whose_issue_is_closed(self) -> None:
        """fitness game, 2026-12-30: the choice of Git flow changed the task of an issue closed already, and no step said so."""
        self.hub.issue(1, body=BODY, state="closed", reason="completed")
        self.hub.issue(2, "status: in testing", body="ends the session")
        self.tasks(LOGIN.replace("shows an error", "locks the account") + LOGOUT.replace("session", "session everywhere"))
        got = json.loads(self.run_cli("check", tool=flow)[1])
        self.assertEqual([(x["issue"], x["state"]) for x in got["changed_after_done"]], [("#1", "closed"), ("#2", "merged")])
        self.assertIn("- Acceptance: wrong password locks the account", got["changed_after_done"][0]["now"])
        self.assertEqual((got["requirements_to_tell"], "changed_after_done" in got["an_agent_is_for"]), ([], True))
        with mock.patch.dict(os.environ, {"BUG_TRIAGE_UNATTENDED": "1"}):   # a person says whether it is new work: no agent every morning for it
            got = json.loads(self.run_cli("check", tool=flow)[1])
        self.assertEqual((len(got["changed_after_done"]), "changed_after_done" in got["an_agent_is_for"]), (2, False))
        self.run_cli("told", "1", "2")
        self.assertEqual(json.loads(self.run_cli("check", tool=flow)[1])["changed_after_done"], [])

    def test_a_change_of_form_in_a_closed_issue_is_no_new_work(self) -> None:
        self.hub.issue(1, body=BODY, state="closed", reason="completed")
        self.tasks("- [ ] **Login** — The form signs a **user** in.\n  - Acceptance: wrong password shows “an error”;\n  - Estimated: 4h\n" + LOGOUT)
        self.assertEqual(json.loads(self.run_cli("check", tool=flow)[1])["changed_after_done"], [])
        got = self.apply()
        self.assertEqual((got["look_at"], got["told"], self.hub.writes), ([], [], []))
        self.assertEqual(json.loads(self.run_cli("check")[1])["changed"], [])   # recorded: it does not come back

    def test_what_is_only_form(self) -> None:
        same = tasks_file.only_form
        self.assertTrue(same(["a user, in", "- Acceptance: x", "- Acceptance: y"], ["A `user` in.", "- Acceptance: y", "- Acceptance: x"]))
        self.assertTrue(same(["one line cut", "in two"], ["one line cut in two"]))
        for was, now in ((["at most 5"], ["at most 6"]), (["< 5"], ["> 5"]), (["1.5 s"], ["15 s"]), (["-5"], ["5"]), (["a"], ["a", "- Acceptance: b"]), (None, ["a"])):
            self.assertFalse(same(was, now), (was, now))

    def test_a_cut_task_leaves_its_sprint_with_the_reason(self) -> None:
        self.hub.issues[2]["milestone"] = {"number": 3}
        self.tasks(LOGIN + "- [ ] ~~**Logout** — ends the session~~ cut 2026-12-28: sessions — they expire alone\n")
        self.apply()
        self.assertIsNone(self.hub.issues[2]["milestone"])
        self.assertEqual(self.hub.issues[2]["state"], "open")
        self.assertIn("2026-12-28: sessions — they expire alone", self.hub.comments[2][0]["body"])
        self.assertEqual(self.apply()["told"], [])

    def test_a_new_title_keeps_the_issue(self) -> None:
        self.tasks(LOGIN.replace("**Login**", "**Sign in**") + LOGOUT)
        self.assertEqual(self.apply()["told"][0]["what"], "renamed")
        self.assertEqual(self.hub.issues[1]["title"], "Sign in")
        self.assertEqual(self.meta()["issue_map"], {task_key("- [ ] **Sign in** — x"): "#1", KEY2: "#2"})
        self.assertEqual(self.apply()["told"], [])

    def test_a_similar_title_with_another_text_is_asked_not_guessed(self) -> None:
        self.tasks(LOGIN + "- [ ] **Logout button** — in the header\n")
        got = self.apply()
        new = task_key("- [ ] **Logout button** — x")
        self.assertEqual((got["maybe_renamed"][0]["issue"], got["maybe_renamed"][0]["to"]), ("#2", new))
        self.assertEqual(self.run_cli("link", "2", new)[0], 0)
        self.assertEqual(self.apply()["told"], [{"issue": "#2", "title": "Logout button", "what": "changed"}])
        self.assertEqual(self.run_cli("link", "1", new)[0], 3)

    def test_an_older_project_starts_from_today(self) -> None:
        meta = {"tracker": {**self.meta(), "task_revs": {}}}
        self.meta(meta)
        self.assertEqual(self.apply()["first_seen"], 2)
        self.assertEqual(self.hub.writes, [])
        self.assertEqual(len(self.meta()["task_revs"]), 2)

    def test_linear_and_jira_get_the_list(self) -> None:
        self.meta({"tracker": {**self.meta(), "provider": "linear", "issue_map": {KEY: "LUC-1"}}})
        self.tasks(LOGIN.replace("shows an error", "locks"))
        self.assertEqual(self.run_cli("apply")[0], 2)
        row = json.loads(self.run_cli("check")[1])["changed"][0]
        self.assertEqual(row["issue"], "LUC-1")
        self.assertIn("- Acceptance: wrong password shows an error", row["was"])
        self.assertEqual(self.run_cli("told", "luc-1")[0], 0)
        self.assertEqual(json.loads(self.run_cli("check")[1])["changed"], [])


if __name__ == "__main__":
    unittest.main()
