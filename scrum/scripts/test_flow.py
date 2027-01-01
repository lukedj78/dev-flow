"""Tests for flow.py, against an in-memory GitHub."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flow  # noqa: E402
import meta_io  # noqa: E402


def pr(number, body="", *, title="Work", branch="feature/x", base="develop", state="closed", merged=True, draft=False,
       who="OWNER", sha="a1"):
    return {"number": number, "title": title, "body": body, "head": {"ref": branch, "sha": sha}, "base": {"ref": base},
            "state": state, "merged_at": "2026-12-28" if merged and state == "closed" else None, "draft": draft,
            "author_association": who}


class Hub:
    """The few GitHub endpoints flow.py calls."""

    def __init__(self) -> None:
        self.prs: list[dict] = []
        self.issues: dict[int, dict] = {}
        self.milestones: dict[int, dict] = {}
        self.labels: list[str] = []
        self.writes: list[tuple] = []
        self.comments: dict[int, list[dict]] = {}
        self.blocked_by: dict[int, list[int]] = {}
        self.files: dict[str, dict] = {}

    def comment(self, n, body, who="OWNER", login="x"):
        self.comments.setdefault(n, []).append({"id": sum(map(len, self.comments.values())) + 1, "body": body, "author_association": who, "user": {"login": login}})

    def issue(self, n, *labels, state="open", reason=None, milestone=None, **more):
        self.issues[n] = {"number": n, "state": state, "state_reason": reason, "labels": [{"name": x} for x in labels],
                          "assignees": [], "updated_at": "2026-12-01T00:00:00Z", "milestone": milestone, "title": f"Issue {n}",
                          "body": "", "repository_url": "https://api.github.com/repos/o/r", **more}

    def names(self, n):
        return {x["name"] for x in self.issues[n]["labels"]}

    def seen(self, i):
        """As GitHub answers: an issue holds its whole milestone, not the number that was written."""
        n = i["milestone"]
        return json.loads(json.dumps({**i, "milestone": {"title": "", "state": "open", **self.milestones.get(n, {}), "number": n} if isinstance(n, int) else n}))

    def __call__(self, method, path, body=None):
        u = urlsplit(path)
        path, q = unquote(u.path).replace("repos/o/r", "", 1), {k: v[0] for k, v in parse_qs(u.query).items()}
        if method != "GET":
            self.writes.append((method, path, body))
        page = int(q.get("page", 1))
        if path == "":
            return {"default_branch": "develop"}
        if path == "/releases/latest":
            if not getattr(self, "release", None):
                raise RuntimeError("HTTP 404")
            return {"published_at": self.release}
        if path == "/pulls":
            return self.prs[(page - 1) * 100:page * 100]
        if m := re.fullmatch(r"/pulls/(\d+)/files", path):
            return [{"filename": x} for x in next(p for p in self.prs if p["number"] == int(m[1])).get("files", ["src/a.ts"])]
        if m := re.fullmatch(r"/pulls/(\d+)", path):
            return next(p for p in self.prs if p["number"] == int(m[1]))
        if m := re.fullmatch(r"/issues/comments/(\d+)", path):
            next(c for x in self.comments.values() for c in x if c["id"] == int(m[1])).update(body)
            return None
        if path == "/labels":
            if method == "POST":
                self.labels.append(body["name"])
                return None
            return [{"name": x} for x in self.labels]
        if path == "/milestones":
            if method == "POST":
                n = max(self.milestones, default=0) + 1
                self.milestones[n] = {"number": n, "state": "open", "open_issues": 0, **body}
                return self.milestones[n]
            return [m for m in self.milestones.values() if m["state"] == "open" or q.get("state") == "all"]
        if m := re.fullmatch(r"/collaborators/(.+)/permission", path):
            return {"permission": "read" if m[1] == "reader" else "write"}
        if path.startswith("/contents/"):
            if path[10:] not in self.files:
                raise RuntimeError("HTTP 404")
            return {"content": base64.b64encode((self.files[path[10:]] if isinstance(self.files[path[10:]], str) else json.dumps(self.files[path[10:]])).encode()).decode()}
        if path == "/issues/events":
            return []
        if m := re.fullmatch(r"/milestones/(\d+)", path):
            self.milestones[int(m[1])].update(body or {})
            return self.milestones[int(m[1])]
        if path == "/issues":
            if method == "POST":
                n = max(self.issues, default=0) + 1
                self.issue(n, *body["labels"], title=body["title"], body=body["body"], author_association="OWNER", user={"login": "x"}, created_at="2026-01-02T00:00:00Z")
                return self.issues[n]
            return [self.seen(i) for i in self.issues.values() if (i["state"] == "open" or q.get("state") == "all")
                    and ("labels" not in q or q["labels"] in self.names(i["number"]))
                    and ("milestone" not in q or (self.seen(i)["milestone"] or {}).get("number") == int(q["milestone"]))]
        n, rest = re.fullmatch(r"/issues/(\d+)(.*)", path).groups()
        if int(n) not in self.issues:
            raise RuntimeError("HTTP 404")
        issue = self.issues[int(n)]
        if rest == "/comments":
            if method == "POST":
                self.comment(int(n), body["body"])
            return self.comments.get(int(n), [])
        if rest == "/dependencies/blocked_by":
            return [self.issues[k] for k in self.blocked_by.get(int(n), [])]
        if rest == "/labels":
            issue["labels"] += [{"name": x} for x in body["labels"]]
        elif rest:
            issue["labels"] = [x for x in issue["labels"] if x["name"] != rest.split("/", 2)[2]]
        elif body:
            issue.update(body)
        return self.seen(issue)


class Flow(unittest.TestCase):
    def setUp(self) -> None:
        self.hub = Hub()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".workflow").mkdir()
        self.meta({"provider": "github", "project": {"repo": "o/r"}})

    def meta(self, tracker: dict) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json", {"tracker": tracker})

    def run_cli(self, *args: str):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = flow.main([str(self.root), *args], api=self.hub)
        return code, out.getvalue(), err.getvalue()

    def check(self, *args: str) -> dict:
        code, out, err = self.run_cli("check", *args)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_an_issue_goes_through_the_whole_board(self) -> None:
        self.hub.issue(12)
        self.assertEqual(self.run_cli("start", "12")[0], 0)
        self.assertEqual(self.hub.names(12), {"status: in progress"})
        self.hub.prs = [pr(1, "Closes #12", state="open")]
        self.check("--apply")
        self.assertEqual(self.hub.names(12), {"status: in review"})
        self.hub.prs = [pr(1, "Closes #12")]
        self.check("--apply")
        self.assertEqual(self.hub.issues[12]["state"], "closed")
        self.assertEqual(self.hub.names(12), set())
        writes = len(self.hub.writes)
        self.assertEqual(self.check("--apply")["moves"], [])
        self.assertEqual(len(self.hub.writes), writes)

    def test_check_without_apply_writes_nothing(self) -> None:
        self.hub.issue(12)
        self.hub.prs = [pr(1, "Fixes #12")]
        self.assertEqual(self.check()["moves"], [{"issue": "#12", "from": "todo", "to": "done", "pr": 1}])
        self.assertEqual(self.hub.writes, [])

    def test_start_refuses_what_somebody_has(self) -> None:
        self.hub.issue(12, "status: in progress")
        self.hub.issue(13, state="closed")
        self.hub.issue(14, "fix: in progress")
        for n in ("12", "13", "14"):
            self.assertEqual(self.run_cli("start", n)[0], 3, n)
        self.assertEqual(self.hub.writes, [])

    def test_a_part_or_a_stacked_merge_does_not_finish_the_issue(self) -> None:
        for n in (1, 2, 3):
            self.hub.issue(n, "status: in progress")
        self.hub.prs = [pr(10, "Refs #1"), pr(11, "Closes #2", base="feature/big"),
                        pr(12, "Closes #3"), pr(13, "Closes #3", state="open")]
        self.assertEqual([(m["issue"], m["to"]) for m in self.check()["moves"]], [("#3", "in_review")])

    def test_the_requirements_of_an_issue_do_not_put_it_in_progress(self) -> None:
        for n in (1, 2, 3):
            self.hub.issue(n)
        self.hub.prs = [pr(10, "Refs #1", branch="docs/1-requirements"), pr(11, "Refs #2", branch="docs/2-screens", state="open"),
                        pr(12, "Closes #3", branch="docs/3-guide"), pr(13, "Refs #2")]
        self.assertEqual([(m["issue"], m["to"], m["pr"]) for m in self.check()["moves"]], [("#2", "in_progress", 13), ("#3", "done", 12)])

    def test_a_part_that_changes_only_documents_says_nothing_from_any_branch(self) -> None:
        """2027-01-01 (Officina3D): a cloud session works on `claude/…`, and its requirements put in progress what nobody had begun."""
        papers = {"files": ["docs/wireframes/a.md", ".workflow/tasks.md"]}
        for n in (1, 2, 3, 4):
            self.hub.issue(n)
        self.hub.prs = [{**pr(10, "Refs #1", branch="claude/x"), **papers}, {**pr(11, "Refs #2", branch="claude/y", state="open"), **papers},
                        {**pr(12, "Refs #3", branch="claude/z"), "files": ["docs/a.md", "src/a.ts"]},
                        {**pr(13, "Refs #4", branch="claude/w", state="open"), **papers}, pr(14, "Refs #4")]
        self.assertEqual([(m["issue"], m["to"], m["pr"]) for m in self.check()["moves"]], [("#3", "in_progress", 12), ("#4", "in_progress", 14)])
        self.hub.issue(5, "status: in review")   # the case they met: out of review, after a merge that changed only meta.json
        self.hub.prs = [{**pr(55, "Refs #5", branch="claude/project-thread-x"), "files": [".workflow/meta.json"]}]
        self.assertEqual(self.check()["moves"], [])

    def test_the_label_left_on_an_issue_github_closed_itself_comes_off(self) -> None:
        self.hub.issue(1, "status: in review", "area: catalog", state="closed", reason="completed")
        self.hub.prs = [pr(10, "Closes #1")]
        got = self.check()
        self.assertEqual((got["labels_off"], got["moves"], got["needs_an_agent"]), (["#1"], [], False))   # a label left on a closed issue is work for nobody
        self.assertEqual(self.hub.writes, [])
        got = self.check("--apply")
        self.assertEqual((got["labels_off"], got["needs_an_agent"]), (["#1"], False))
        self.assertEqual((self.hub.names(1), self.hub.issues[1]["state"]), ({"area: catalog"}, "closed"))
        self.assertEqual(self.check("--apply")["labels_off"], [])

    def test_the_next_planned_sprint_begins_when_the_work_is_done(self) -> None:
        sprint = lambda n, left, done=0: {"number": n, "title": f"Sprint {n}", "state": "open", "due_on": f"2026-02-{n:02}T00:00:00Z",  # noqa: E731
                                          "open_issues": left, "closed_issues": done}
        self.hub.milestones = {n: sprint(n, 2) for n in (3, 17)} | {18: {**sprint(18, 1), "title": "Launch"}, 28: sprint(28, 1)}
        self.hub.files[flow.PLAN_RULE] = {"decided_work": "starts"}    # the standing yes: its planning is done as it begins
        self.hub.issue(7, milestone={"number": 3})
        board, go = flow.Board("o/r", self.hub), lambda apply: flow.advance(board, apply, "2026-01-30")  # noqa: E731
        self.assertIsNone(go(True))
        self.hub.milestones[3] = sprint(3, 1, 4)
        self.assertIsNone(go(True))
        self.hub.issue(7, "bug", milestone={"number": 3})           # it goes along, and holds nothing back
        want = {"finished": "Sprint 3", "begins": "Sprint 17", "days_early": 5, "days_late": 0, "added": [], "moved_later": []}
        self.assertEqual(go(False), want)
        self.assertEqual(self.hub.writes, [])
        self.assertEqual(go(True), want)
        self.assertEqual((self.hub.milestones[3]["state"], self.hub.issues[7]["milestone"]), ("closed", 17))
        self.assertEqual([self.hub.milestones[n]["due_on"][:10] for n in (17, 18, 28)], ["2026-02-12", "2026-02-18", "2026-02-23"])
        self.hub.milestones = {3: self.hub.milestones[3], 4: {**sprint(4, 2), "due_on": "2099-01-01T00:00:00Z"}}
        for n, who in ((1, "x"), (3, "reader")):
            self.hub.issue(n, reason="reopened", milestone={"number": 3, "state": "closed"}, author_association="OWNER", user={"login": who})
        self.hub.issue(2, milestone={"number": 3, "state": "closed"})
        got = self.check("--apply")
        self.assertEqual((got["next_sprint_begins"], got["back_in_the_sprint"]), (None, ["#1"]))
        self.assertEqual(self.hub.issues[1]["milestone"], 4)

    def planned_ahead(self) -> flow.Board:
        """Sprint 1 is done; Sprints 2 and 3 were planned at Setup."""
        self.hub.milestones = {n: {"number": n, "title": f"Sprint {n}", "state": "open", "due_on": due, "open_issues": int(n > 1), "closed_issues": int(n == 1)}
                               for n, due in ((1, "2026-01-10T00:00:00Z"), (2, "2026-01-24T00:00:00Z"), (3, "2026-02-07T00:00:00Z"))}
        self.hub.issue(5, milestone=2)
        self.hub.issue(6, milestone=3)
        return flow.Board("o/r", self.hub)

    def test_a_sprint_planned_ahead_begins_only_after_its_planning(self) -> None:
        board = self.planned_ahead()
        self.assertIsNone(flow.advance(board, True, "2026-01-05"))
        self.assertEqual(flow.to_plan(board, "2026-01-05"), {"after": "Sprint 1", "ends": "2026-01-10", "finished": True, "starts_alone": False,
                                                           "planned": "Sprint 2"})
        code, _, err = self.run_cli("close-sprint", "1", "--to", "2")
        self.assertEqual((code, "planning" in err, self.hub.writes), (3, True, []))
        got = self.check("--apply")
        self.assertEqual((got["next_sprint_begins"], got["sprint_goal_reached"], got["needs_an_agent"]), (None, None, True))
        mark = lambda state: '<!-- sprint-plan ' + json.dumps(state) + ' -->\nThe proposal'  # noqa: E731
        self.hub.issue(9, flow.PLAN_LABEL, body=mark({"after": 1, "issues": [5]}), author_association="OWNER", user={"login": "x"})
        self.assertIsNone(flow.to_plan(board, "2026-01-05"))        # proposed: it waits for the answer
        self.assertIsNone(flow.advance(board, True, "2026-01-05"))
        self.hub.issue(9, flow.PLAN_LABEL, state="closed", body=mark({"after": 1, "issues": [5], "yes": "2026-01-05"}), author_association="OWNER",
                       user={"login": "x"})
        got = flow.advance(board, True, "2026-01-05")
        self.assertEqual((got["begins"], got["days_early"], self.hub.milestones[1]["state"]), ("Sprint 2", 6, "closed"))
        self.assertEqual([self.hub.milestones[n]["due_on"][:10] for n in (2, 3)], ["2026-01-18", "2026-02-01"])

    def test_a_sprint_that_begins_late_keeps_its_length(self) -> None:
        board = self.planned_ahead()
        self.hub.files[flow.PLAN_RULE] = {"decided_work": "starts"}
        got = flow.advance(board, True, "2026-01-14")
        self.assertEqual((got["days_early"], got["days_late"]), (0, 3))
        self.assertEqual([self.hub.milestones[n]["due_on"][:10] for n in (2, 3)], ["2026-01-27", "2026-02-10"])

    def test_no_sprint_begins_past_a_stage_the_user_has_not_said_yes_to(self) -> None:
        board = self.planned_ahead()
        self.hub.files[flow.PLAN_RULE] = {"decided_work": "starts"}
        stage = lambda answer=None, who="OWNER": self.hub.issue(  # noqa: E731
            8, flow.STAGE_LABEL, "needs decision", body='<!-- dev-flow:stage ' + json.dumps({"after": 1, **({"answer": answer} if answer else {})}) + ' -->\nGo on?',
            author_association=who, user={"login": "x" if who == "OWNER" else "z"})
        stage(who="NONE")                                           # a stranger's is not a stage
        self.assertIsNotNone(flow.advance(board, False, "2026-01-05"))
        stage()
        self.assertIsNone(flow.advance(board, True, "2026-01-05"))
        got = self.check("--apply")
        self.assertEqual((got["stage_waits"], got["sprint_to_plan"], got["needs_decision"]),
                         ({"stage": "#8", "after": "Sprint 1", "answer": "none yet"}, None, ["#8"]))
        self.assertEqual(self.run_cli("close-sprint", "1", "--to", "2")[0], 3)
        stage("no")
        self.assertIsNone(flow.advance(board, True, "2026-01-05"))
        stage("yes")
        self.assertEqual(flow.advance(board, True, "2026-01-05")["begins"], "Sprint 2")

    def test_a_sprint_whose_goal_is_dropped_is_cancelled_with_the_users_words(self) -> None:
        self.planned_ahead()
        self.assertEqual(self.run_cli("cancel-sprint", "3", "--reason", "the test said no", "--user-said", " ")[0], 3)
        with mock.patch.dict(os.environ, {"BUG_TRIAGE_UNATTENDED": "1"}):
            self.assertEqual(self.run_cli("cancel-sprint", "3", "--reason", "the test said no", "--user-said", "stop")[0], 3)
        self.assertEqual(self.hub.writes, [])
        code, out, _ = self.run_cli("cancel-sprint", "3", "--reason", "the test said no", "--user-said", "stop there")
        self.assertEqual((code, out.strip()), (0, "Sprint 3 cancelled: 1 back in the backlog"))
        self.assertEqual((self.hub.issues[6]["milestone"], self.hub.milestones[3]["state"]), (None, "closed"))
        self.assertIn("the test said no", self.hub.comments[6][0]["body"])
        self.assertIn(flow.CANCELLED, self.hub.milestones[3]["description"])
        self.assertEqual(self.run_cli("cancel-sprint", "3", "--reason", "again", "--user-said", "stop")[0], 3)

    def test_a_sprint_whose_work_is_done_with_no_next_one_waits_for_its_review_and_planning(self) -> None:
        self.hub.milestones = {3: {"number": 3, "title": "Sprint 3", "state": "open", "due_on": "2099-02-03T00:00:00Z", "open_issues": 1, "closed_issues": 4}}
        self.hub.issue(7, milestone={"number": 3})
        self.assertIsNone(self.check("--apply")["sprint_goal_reached"])
        self.hub.issue(7, "bug", milestone={"number": 3})
        got = self.check("--apply")              # its end comes now, but the review, the retrospective and the planning come first
        self.assertEqual((got["sprint_goal_reached"], got["needs_an_agent"], got["sprint_to_plan"]["after"]), ("Sprint 3", True, "Sprint 3"))
        self.assertEqual((self.hub.milestones[3]["state"], self.hub.issues[7]["milestone"]), ("open", {"number": 3}))
        self.assertEqual(self.hub.writes, [])
        code, out, _ = self.run_cli("close-sprint", "3")   # after them: the open bug leaves it
        self.assertEqual((code, out.strip()), (0, "Sprint 3 closed, 1 open bug(s) left it for bug-fix"))
        self.assertEqual((self.hub.milestones[3]["state"], self.hub.issues[7]["milestone"]), ("closed", None))
        self.assertIsNone(self.check("--apply")["sprint_goal_reached"])

    def test_a_reopened_issue_is_never_closed_again(self) -> None:
        self.hub.issue(1, reason="reopened")
        self.hub.prs = [pr(10, "Closes #1")]
        got = self.check("--apply")
        self.assertEqual(got["moves"], [])
        self.assertIn("reopened", got["look_at"][0]["why"])
        self.assertEqual(self.hub.writes, [])

    def merged(self, at="2026-12-28T10:00:00Z", **more):
        self.hub.prs = [{**pr(10, "Closes #1", **more), "merged_at": at}]
        (self.root / "docs/test-book").mkdir(parents=True, exist_ok=True)

    def saw(self, kind, at, who="x"):
        self.hub.comment(1, f'<!-- bug-triage {{"kind": "{kind}"}} -->\nseen')
        self.hub.comments[1][-1].update(created_at=at, user={"login": who})

    def test_with_a_tester_a_merge_leaves_the_issue_open_until_it_is_tried(self) -> None:
        self.hub.issue(1, "status: in review", "fix: in progress", "area: catalog")
        self.merged()
        self.assertEqual([(m["from"], m["to"]) for m in self.check()["moves"]], [("in_review", "in_testing")])
        self.assertEqual(self.hub.writes, [])
        got = self.check("--apply")
        self.assertEqual((got["to_test"], got["labels_off"]), (["#1"], []))
        self.assertEqual((self.hub.names(1), self.hub.issues[1]["state"]), ({"status: in testing", "area: catalog"}, "open"))
        self.assertIn("**Merged, in testing** · #10\n\n**Missing:** the tester's trial", self.hub.comments[1][0]["body"])
        self.hub.writes.clear()
        got = self.check("--apply")   # again: nothing moves
        self.assertEqual((got["moves"], got["to_test"], self.hub.writes), ([], ["#1"], []))

    def test_without_a_test_book_a_merge_is_done(self) -> None:
        self.hub.issue(1, "status: in review")
        self.merged()
        (self.root / "docs/test-book").rmdir()
        self.check("--apply")
        self.assertEqual((self.hub.names(1), self.hub.issues[1]["state"]), (set(), "closed"))

    def test_what_github_closed_with_the_merge_is_opened_again_and_nothing_else(self) -> None:
        self.merged()
        for left, closed, release, state in (("status: in review", "10:00:03", None, "open"), ("status: in testing", "10:00:03", None, "open"),
                                             ("status: in testing", "18:00:00", None, "closed"),        # a person tried it
                                             ("area: catalog", "10:00:03", None, "closed"),             # from before this rule
                                             ("status: in review", "10:00:03", "2026-12-29", "closed")):   # it is out
            with self.subTest(left=left, closed=closed, release=release):
                self.hub.release = release
                self.hub.issue(1, left, state="closed", reason="completed", closed_at=f"2026-12-28T{closed}Z")
                self.check("--apply")
                self.assertEqual(self.hub.issues[1]["state"], state)
                self.assertEqual("status: in testing" in self.hub.names(1), state == "open")

    def test_what_the_tester_said_counts_until_a_new_merge(self) -> None:
        self.hub.issue(1)
        self.merged()
        self.saw("reopened", "2026-12-28T12:00:00Z")
        self.assertEqual((self.check("--apply")["moves"], self.hub.writes), ([], []))   # it went back to work
        self.saw("tried", "2026-12-28T13:00:00Z", who="reader")                       # not somebody who can write
        self.assertEqual(self.check("--apply")["moves"], [])
        self.merged(at="2026-12-28T15:00:00Z")
        self.hub.issues[1]["state_reason"] = "reopened"
        self.assertEqual([m["to"] for m in self.check("--apply")["moves"]], ["in_testing"])

    def test_a_reopened_issue_nobody_tried_and_a_hotfix_are_not_put_in_testing(self) -> None:
        self.hub.issue(1, reason="reopened")
        self.merged()
        self.assertIn("reopened", self.check("--apply")["look_at"][0]["why"])
        self.hub.issue(1, "status: in review")
        self.merged(base="main")
        self.assertEqual([m["to"] for m in self.check("--apply")["moves"]], ["done"])

    def test_who_reopens_what_the_tester_passed_is_not_contradicted(self) -> None:
        self.hub.issue(1, "status: in progress", reason="reopened")
        self.merged()
        self.saw("tried", "2026-12-28T11:00:00Z")
        got = self.check("--apply")
        self.assertEqual((got["moves"], len(got["look_at"]), got["needs_an_agent"], self.hub.writes), ([], 1, True, []))

    def test_the_last_merge_counts_whatever_the_order(self) -> None:
        self.merged()
        first = {**self.hub.prs[0], "merged_at": "2026-12-28T10:00:00Z"}
        for prs in ([first, {**first, "number": 12, "merged_at": "2026-12-28T15:00:00Z"}], [{**first, "number": 12, "merged_at": "2026-12-28T15:00:00Z"}, first]):
            self.hub.comments.clear()
            self.saw("reopened", "2026-12-28T12:00:00Z")
            self.hub.issue(1, "status: in review", reason="reopened")
            self.hub.prs = prs
            self.assertEqual([(m["to"], m["pr"]) for m in self.check("--apply")["moves"]], [("in_testing", 12)])
        self.hub.prs = [{**first, "base": {"ref": "main"}, "head": {"ref": "release/1.0.0", "sha": "a"}, "merged_at": "2026-12-29T15:00:00Z"}, first]
        self.assertEqual((self.check("--apply")["moves"], self.hub.issues[1]["state"]), ([], "open"))   # a release does not try it

    def test_a_release_that_names_what_the_tester_sent_back_does_not_close_it(self) -> None:
        self.hub.issue(1)
        self.merged()
        self.saw("reopened", "2026-12-28T12:00:00Z")
        self.hub.prs.insert(0, {**pr(20, "Closes #1", base="main", branch="release/1.0.0"), "merged_at": "2026-12-29T10:00:00Z"})
        self.check("--apply")
        self.assertEqual(self.hub.issues[1]["state"], "open")

    def test_one_state_and_one_comment_also_when_an_app_does_the_work(self) -> None:
        self.hub.issue(1, "status: in testing", "status: in review", updated_at="2026-12-01T00:00:00Z")
        self.merged()
        self.hub.comment(1, '<!-- dev-flow:status {"pr": 10, "sha": "a1"} -->\n**Merged, in testing** · #10', who="NONE")
        self.hub.comments[1][0]["user"] = {"login": "agent[bot]", "type": "Bot"}
        self.assertTrue(self.check("--apply")["needs_an_agent"])
        self.assertEqual((self.hub.names(1), len(self.hub.comments[1])), ({"status: in testing"}, 1))
        self.hub.issue(1, "status: in testing", "needs decision", updated_at="2026-12-01T00:00:00Z")
        self.assertFalse(self.check("--apply")["needs_an_agent"])   # it waits for a person

    def test_a_second_fix_closed_unmerged_goes_back(self) -> None:
        self.hub.issue(1, "status: in review")
        self.merged()
        self.hub.prs.insert(0, pr(12, "Closes #1", merged=False))
        self.saw("reopened", "2026-12-28T12:00:00Z")
        self.assertEqual([m["to"] for m in self.check("--apply")["moves"]], ["todo"])
        self.assertEqual((self.hub.names(1), self.check("--apply")["moves"]), (set(), []))

    def test_a_question_on_an_issue_in_testing_stays(self) -> None:
        self.hub.issue(1, "status: in review")
        self.merged()
        self.check("--apply")
        self.assertEqual(self.run_cli("say", "1", "--decision", "Which total?")[0], 0)
        self.hub.writes.clear()
        self.assertEqual(self.check("--apply")["needs_decision"], ["#1"])
        self.assertEqual(self.hub.writes, [])

    def test_the_failure_written_by_an_app_counts(self) -> None:
        self.hub.issue(1)
        self.merged()
        self.saw("reopened", "2026-12-28T12:00:00Z")
        self.hub.comments[1][0].update(author_association="NONE", user={"login": "agent[bot]", "type": "Bot"})
        self.assertEqual(self.check("--apply")["moves"], [])

    def test_a_hotfix_with_main_as_default_and_what_was_closed_before_the_merge(self) -> None:
        self.hub.issue(1)
        self.merged(base="main", branch="hotfix/1.0.1")
        issue = {"state": "closed", "state_reason": "completed", "closed_at": "2026-12-28T10:00:02Z", "labels": [{"name": "status: in review"}], "number": 1}
        board = flow.Board("o/r", self.hub)
        board.tester = True
        e = flow.expected(self.hub.prs, "github", set(), {"main", "develop"})["1"]
        self.assertEqual(flow.after_merge(board, issue, e, "main"), "done")
        e.update(base="develop", head="feature/x")
        self.assertEqual(flow.after_merge(board, issue, e, "main"), "in_testing")
        self.assertEqual(flow.after_merge(board, {**issue, "closed_at": "2026-12-28T08:00:00Z"}, e, "main"), "done")

    def test_the_sprint_waits_for_the_tester_and_asks_for_one(self) -> None:
        self.merged()
        self.hub.prs = []
        self.hub.milestones = {n: {"number": n, "title": f"Sprint {n}", "state": "open", "due_on": f"2099-01-{n:02}T00:00:00Z", "open_issues": 1,
                                   "closed_issues": int(n == 3)} for n in (3, 17)}
        now = flow.datetime.now(flow.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.hub.issue(1, "status: in testing", milestone=3, updated_at=now)
        got = self.check("--apply")
        self.assertEqual((got["next_sprint_begins"], got["to_test"], got["needs_an_agent"]), (None, ["#1"], True))
        self.assertEqual(got["in_progress_without_a_pull_request"], [])
        self.hub.issue(2, milestone=3)
        got = self.check("--apply")
        self.assertFalse(got["needs_an_agent"], got)
        self.hub.issues[1]["updated_at"] = "2026-12-01T00:00:00Z"   # nobody tries it
        self.assertTrue(self.check("--apply")["needs_an_agent"])

    def test_what_waited_for_an_issue_in_testing_can_begin(self) -> None:
        self.hub.issue(1, "status: in testing")
        self.hub.issue(2, "blocked")
        self.hub.blocked_by[2] = [1]
        self.assertEqual([x["issue"] for x in self.check("--apply")["blocked"]["unblocked"]], ["#2"])

    def test_a_closed_pull_request_sends_the_issue_back(self) -> None:
        self.hub.issue(1, "status: in review")
        self.hub.prs = [pr(10, "Closes #1", merged=False)]
        self.check("--apply")
        self.assertEqual(self.hub.names(1), set())

    def test_an_outsiders_open_pull_request_moves_nothing(self) -> None:
        self.hub.issue(1)
        self.hub.prs = [pr(10, "Closes #1", state="open", who="NONE")]
        self.assertEqual(self.check("--apply")["moves"], [])

    def test_quoted_and_commented_references_do_not_count(self) -> None:
        self.hub.issue(1)
        self.hub.prs = [pr(10, "<!-- Closes #1 --> write `Closes #1` here, see #1")]
        self.assertEqual(self.check()["moves"], [])

    def test_work_with_no_pull_request_and_late_sprints_are_named(self) -> None:
        self.hub.issue(1, "status: in progress")
        self.hub.milestones = {3: {"number": 3, "title": "Sprint 1 — base", "state": "open", "due_on": "2020-01-01T00:00:00Z",
                                   "open_issues": 1}}
        got = self.check()
        self.assertEqual(got["in_progress_without_a_pull_request"][0]["issue"], "#1")
        self.assertEqual(got["sprints_past_their_end"][0]["number"], 3)

    def test_closing_a_sprint_carries_over_what_is_open(self) -> None:
        self.hub.milestones = {n: {"number": n, "title": f"Sprint {n}", "state": "open"} for n in (3, 4)}
        self.hub.issue(1, milestone=3)
        code, _, err = self.run_cli("close-sprint", "3")
        self.assertEqual((code, self.hub.writes), (3, []))
        self.assertIn("#1", err)
        self.assertEqual(self.run_cli("close-sprint", "3", "--to", "3")[0], 3)
        self.assertEqual(self.run_cli("close-sprint", "3", "--to", "4")[0], 0)
        self.assertEqual(self.hub.issues[1]["milestone"], 4)
        self.assertEqual(self.hub.milestones[3]["state"], "closed")

    def test_linear_and_jira_get_the_list_and_nothing_is_written(self) -> None:
        for tracker in ({"provider": "linear", "issue_map": {"a" * 12: "LUC-1"}},
                        {"provider": "jira", "project": {"project_key": "LUC"}}):
            self.meta(tracker)
            self.hub.prs = [pr(1, branch="feature/luc-7-login", state="open"), pr(2, title="LUC-8 Logout"),
                            pr(3, "Fixes LUC-9, LUC-10"), pr(4, "Part of LUC-11"), pr(5, "UTF-8 and ISO-27")]
            code, out, _ = self.run_cli("--repo", "o/r", "check")
            self.assertEqual(code, 0)
            self.assertEqual({e["issue"]: e["state"] for e in json.loads(out)["expected"]},
                             {"LUC-7": "in_review", "LUC-8": "done", "LUC-9": "done", "LUC-10": "done",
                              "LUC-11": "in_progress"})
            self.assertEqual(self.run_cli("--repo", "o/r", "start", "1")[0], 2)
        self.assertEqual(self.hub.writes, [])

    def test_a_blocked_issue_is_freed_when_everything_it_waits_for_is_done(self) -> None:
        for n in (1, 2, 3):
            self.hub.issue(n)
        self.assertEqual(self.run_cli("block", "1", "--waits-for", "#2 and #3")[0], 0)
        self.hub.issue(2, state="closed", reason="completed")
        got = self.check("--apply")
        self.assertEqual((got["blocked"]["waiting"][0]["issue"], got["needs_an_agent"]), ("#1", False))
        self.assertEqual(self.hub.names(1), {"blocked"})
        self.hub.issue(3, state="closed", reason="completed")
        self.assertTrue(self.check()["needs_an_agent"])   # without --apply somebody still has to do it
        self.assertEqual(self.hub.names(1), {"blocked"})
        got = self.check("--apply")
        self.assertEqual((got["blocked"]["unblocked"][0]["issue"], got["needs_an_agent"]), ("#1", False))
        self.assertEqual(self.hub.names(1), set())

    def test_what_a_script_cannot_know_keeps_the_label(self) -> None:
        self.hub.issue(9, state="closed", reason="not_planned")
        self.hub.issue(8, state="closed", reason="completed")
        waits = {1: "#9", 2: "the client's logo", 3: "the contract, by 2020-01-01", 4: None, 5: "#8 and the logo", 6: "#77"}
        for n, why in waits.items():
            self.hub.issue(n, "blocked")
            if why:
                self.hub.comment(n, f"**Waits for:** {why}")
        self.hub.comment(2, "Waits for: #8", who="NONE")   # an outsider's word frees nothing
        self.hub.comment(2, "Waits for: #8", who="MEMBER", login="reader")   # nor a member's who can only read
        got = self.check("--apply")["blocked"]
        self.assertEqual({x["issue"] for x in got["to_judge"]}, {"#1", "#3", "#6"})
        self.assertEqual({x["issue"] for x in got["waiting"]}, {"#2", "#4", "#5"})
        self.assertEqual((got["unblocked"], self.hub.writes), ([], []))

    def test_githubs_own_dependencies_count_too(self) -> None:
        self.hub.issue(1, "blocked")
        self.hub.issue(2)
        self.hub.blocked_by = {1: [2]}
        self.assertEqual(self.check("--apply")["blocked"]["waiting"][0]["waits_for"], "#2")
        self.hub.issue(2, state="closed", reason="completed")
        self.assertEqual(len(self.check("--apply")["blocked"]["unblocked"]), 1)

    def test_one_comment_says_where_it_stands_and_the_label_follows_the_question(self) -> None:
        self.hub.issue(12, "status: in review")
        self.hub.prs = [pr(1, "Closes #12", state="open")]
        self.assertEqual(self.check()["status_to_write"], [{"issue": "#12", "pr": 1}])
        self.assertEqual(self.run_cli("say", "12")[0], 3)
        self.assertEqual(self.run_cli("say", "12", "--pr", "1", "--missing", "the checks")[0], 0)
        got = self.check()
        self.assertEqual((got["status_to_write"], got["needs_decision"]), ([], []))
        self.assertEqual(self.run_cli("say", "12", "--decision", "Merge\n#1?")[0], 0)
        self.assertEqual(len(self.hub.comments[12]), 1)
        text = self.hub.comments[12][0]["body"]
        self.assertIn("**In review** · #1", text)   # the pull request is remembered
        self.assertIn("**To decide:** Merge #1?", text)
        self.assertNotIn("the checks", text)
        self.assertEqual((self.hub.names(12), self.hub.labels), ({"status: in review", "needs decision"}, ["needs decision"]))
        self.assertEqual(self.check()["needs_decision"], ["#12"])
        self.hub.prs[0]["head"]["sha"] = "b2"   # pushed since
        self.assertEqual(self.check()["status_to_write"], [{"issue": "#12", "pr": 1}])
        self.run_cli("say", "12", "--missing", "the merge")
        self.assertEqual(self.hub.names(12), {"status: in review"})

    def test_what_is_over_is_said_by_itself(self) -> None:
        for merged, closed, word in ((True, False, "**Done** · #1"), (True, True, "**Done** · #1"), (False, False, "**To do** · #1")):
            self.hub = Hub()
            self.hub.issue(12, "status: in review")
            self.hub.prs = [pr(1, "Closes #12", state="open")]
            self.run_cli("say", "12", "--pr", "1", "--decision", "Merge #1?")
            self.hub.prs = [pr(1, "Closes #12", merged=merged)]
            if closed:   # by GitHub, with the merge
                self.hub.issues[12]["state"] = "closed"
            self.check("--apply")
            self.assertEqual((self.hub.names(12), len(self.hub.comments[12])), (set(), 1))
            self.assertIn(word, self.hub.comments[12][0]["body"])
            self.assertNotIn("Merge #1?", self.hub.comments[12][0]["body"])
            writes = len(self.hub.writes)
            self.check("--apply")
            self.assertEqual(len(self.hub.writes), writes)

    def test_a_strangers_status_is_not_ours(self) -> None:
        self.hub.issue(12, "status: in review")
        self.hub.comment(12, '<!-- dev-flow:status {"pr": 9} -->', who="NONE")
        self.run_cli("say", "12", "--missing", "x")
        self.assertEqual(len(self.hub.comments[12]), 2)
        self.assertNotIn("#9", self.hub.comments[12][1]["body"])

    def test_the_status_is_in_the_projects_language_and_the_label_in_english(self) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json", {"tracker": {"provider": "github", "project": {"repo": "o/r"}},
                                                               "stack": {"locales": ["it", "en"]}})
        self.hub.issue(12)
        self.run_cli("say", "12", "--decision", "Uniamo?")
        self.assertIn("**Da decidere:** Uniamo?", self.hub.comments[12][0]["body"])
        self.assertEqual(self.hub.names(12), {"needs decision"})
        self.assertEqual({k for k in flow.WORDS["en"]}, {k for k in flow.WORDS["it"]})

    def test_a_quiet_board_needs_no_agent(self) -> None:
        self.hub.issue(1)
        got = self.check("--apply")
        self.assertFalse(got["needs_an_agent"], got)
        self.hub.issue(2, reason="reopened")
        self.hub.prs = [pr(10, "Closes #2")]
        self.assertTrue(self.check("--apply")["needs_an_agent"])

    def test_install_keeps_the_file_and_is_idempotent(self) -> None:
        path = self.root / "AGENTS.md"
        path.write_text("# Mine\n", encoding="utf-8")
        self.run_cli("install")
        once = path.read_text(encoding="utf-8")
        self.assertTrue(once.startswith("# Mine\n"))
        self.run_cli("install")
        self.assertEqual(path.read_text(encoding="utf-8"), once)
        (self.root / "new").mkdir()
        self.assertIn("the whole section added", flow.install(self.root / "new", "github"))
        self.meta({"provider": "jira"})
        self.run_cli("install")
        self.assertEqual(path.read_text(encoding="utf-8").count("<!-- BEGIN:scrum-flow -->"), 1)
        self.assertIn("Issues on Jira", path.read_text(encoding="utf-8"))


class LongText(unittest.TestCase):
    def test_a_long_text_is_read_at_once(self) -> None:
        import ready
        began = time.monotonic()
        text = "\n" * 65_536
        self.assertFalse(flow.WAITS.search(text) or ready.has_criteria(f"## Acceptance criteria\n{text}"))
        self.assertLess(time.monotonic() - began, 3)
        self.assertEqual(flow.WAITS.findall("\n\n > **waits for**: Ada"), ["Ada"])
        self.assertTrue(ready.has_criteria("## Acceptance criteria\n\n  - [ ] it opens"))


if __name__ == "__main__":
    unittest.main()
