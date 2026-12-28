"""Tests for flow.py, against an in-memory GitHub."""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flow  # noqa: E402
import meta_io  # noqa: E402


def pr(number, body="", *, title="Work", branch="feature/x", base="develop", state="closed", merged=True, draft=False,
       who="OWNER"):
    return {"number": number, "title": title, "body": body, "head": {"ref": branch}, "base": {"ref": base},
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

    def issue(self, n, *labels, state="open", reason=None, milestone=None):
        self.issues[n] = {"number": n, "state": state, "state_reason": reason, "labels": [{"name": x} for x in labels],
                          "assignees": [], "updated_at": "2026-12-01T00:00:00Z", "milestone": milestone}

    def names(self, n):
        return {x["name"] for x in self.issues[n]["labels"]}

    def __call__(self, method, path, body=None):
        u = urlsplit(path)
        path, q = unquote(u.path).replace("repos/o/r", "", 1), {k: v[0] for k, v in parse_qs(u.query).items()}
        if method != "GET":
            self.writes.append((method, path, body))
        page = int(q.get("page", 1))
        if path == "":
            return {"default_branch": "develop"}
        if path == "/pulls":
            return self.prs[(page - 1) * 100:page * 100]
        if path == "/labels":
            if method == "POST":
                self.labels.append(body["name"])
                return None
            return [{"name": x} for x in self.labels]
        if path == "/milestones":
            return [m for m in self.milestones.values() if m["state"] == "open"]
        if m := re.fullmatch(r"/milestones/(\d+)", path):
            self.milestones[int(m[1])].update(body or {})
            return self.milestones[int(m[1])]
        if path == "/issues":
            return [i for i in self.issues.values() if i["state"] == "open"
                    and ("labels" not in q or q["labels"] in self.names(i["number"]))
                    and ("milestone" not in q or i["milestone"] == int(q["milestone"]))]
        n, rest = re.fullmatch(r"/issues/(\d+)(.*)", path).groups()
        if int(n) not in self.issues:
            raise RuntimeError("HTTP 404")
        issue = self.issues[int(n)]
        if rest == "/labels":
            issue["labels"] += [{"name": x} for x in body["labels"]]
        elif rest:
            issue["labels"] = [x for x in issue["labels"] if x["name"] != rest.split("/", 2)[2]]
        elif body:
            issue.update(body)
        return json.loads(json.dumps(issue))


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

    def test_a_reopened_issue_is_never_closed_again(self) -> None:
        self.hub.issue(1, reason="reopened")
        self.hub.prs = [pr(10, "Closes #1")]
        got = self.check("--apply")
        self.assertEqual(got["moves"], [])
        self.assertIn("reopened", got["look_at"][0]["why"])
        self.assertEqual(self.hub.writes, [])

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

    def test_install_keeps_the_file_and_is_idempotent(self) -> None:
        path = self.root / "AGENTS.md"
        path.write_text("# Mine\n", encoding="utf-8")
        self.run_cli("install")
        once = path.read_text(encoding="utf-8")
        self.assertTrue(once.startswith("# Mine\n"))
        self.run_cli("install")
        self.assertEqual(path.read_text(encoding="utf-8"), once)
        self.meta({"provider": "jira"})
        self.run_cli("install")
        self.assertEqual(path.read_text(encoding="utf-8").count("<!-- BEGIN:scrum-flow -->"), 1)
        self.assertIn("Issues on Jira", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
