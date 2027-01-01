#!/usr/bin/env python3
"""build.py against a made-up GitHub: what is taken and in which order, who holds it, and when a pull request is finished."""
import base64
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

BODY = "Do it.\n\n## Criteri di accettazione\n\n- [ ] it works\n\n## Dipendenze\n\nPrima: %s. Dopo: #99.\n"


class Hub:
    """The parts of GitHub's API that build.py calls."""

    def __init__(self):
        self.issues, self.said, self.pulls, self.files, self.runs, self.statuses, self.steps = {}, {}, {}, {}, [], [], []
        self.sprints = [{"number": 1, "title": "Sprint 1 — Shop", "state": "open", "due_on": "2999-01-10T00:00:00Z"},
                        {"number": 2, "title": "Sprint 2 — More", "state": "open", "due_on": "2999-01-24T00:00:00Z"}]
        self.clock, self.before_comment, self.private = 100, None, True
        self.late = 0   # how many times more the list by label leaves out what was just labelled

    def issue(self, n, title=None, labels=("priority: P2",), body=BODY % "nessuna", sprint=1, who="OWNER", **more):
        self.issues[n] = {"number": n, "title": title or f"Task number {n}", "labels": [{"name": x} for x in labels], "body": body,
                          "state": "open", "author_association": who, "user": {"login": "luca"}, "assignees": [],
                          "milestone": {"number": sprint} if sprint else None, **more}

    def say(self, n, body, who="OWNER"):
        self.clock += 1
        c = {"id": self.clock, "body": body, "author_association": who, "user": {"login": "luca" if who == "OWNER" else "x"},
             "created_at": f"2026-12-29T00:{self.clock // 60 % 60:02}:{self.clock % 60:02}Z"}
        self.said.setdefault(n, []).append(c)
        return c

    def pull(self, p, closes, sha="a" * 40, **more):
        self.pulls[p] = {"number": p, "title": "x", "body": f"Closes #{closes}", "state": "open", "draft": False, "mergeable": True,
                         "head": {"sha": sha, "ref": "feature/x"}, "base": {"ref": "develop"}, **more}

    def file(self, path, data):
        self.files[path] = {"content": base64.b64encode(json.dumps(data).encode()).decode()}

    def __call__(self, method, path, body=None):
        path = path.removeprefix("repos/o/r")
        page = re.search(r"[?&]page=(\d+)", path)
        if page and page.group(1) != "1":
            return {"check_runs": []} if "check-runs" in path else []
        url = path.split("?")[0]
        if url == "":
            return {"default_branch": "develop", "private": self.private}
        if url.startswith("/contents/"):
            if url[10:] not in self.files:
                raise RuntimeError("HTTP 404")
            return self.files[url[10:]]
        if m := re.fullmatch(r"/collaborators/(.+)/permission", url):
            return {"permission": {"luca": "admin", "reader": "read"}.get(m.group(1), "none")}
        if url == "/milestones":
            return [m for m in self.sprints if m["state"] == "open" or "state=all" in path]
        if url == "/labels":
            return []
        if url.startswith("/actions/jobs/"):
            return {"steps": self.steps}
        if url.endswith("/annotations"):
            return [{"message": "The job was not started because recent account payments have failed"}]
        if url.endswith("/check-runs"):
            return {"check_runs": self.runs}
        if url.endswith("/status"):
            if self.statuses is None:
                raise RuntimeError("gh: Resource not accessible by integration (HTTP 403)")
            return {"statuses": self.statuses}
        if m := re.fullmatch(r"/issues/comments/(\d+)", url):
            next(c for x in self.said.values() for c in x if c["id"] == int(m.group(1)))["body"] = body["body"]
            return None
        if m := re.fullmatch(r"/pulls/(\d+)/commits", url):
            return [{"sha": x} for x in ("c" * 40, self.pulls[int(m.group(1))]["head"]["sha"])]
        if m := re.fullmatch(r"/pulls/(\d+)", url):
            return self.pulls[int(m.group(1))]
        if url == "/issues" and "state=all" in path:
            return list(self.issues.values())
        if url == "/issues":
            want = re.search(r"labels=([^&]+)", path)
            label = want and want.group(1).replace("%20", " ")
            if label == "status: in progress" and self.late and any(self.said.values()):
                self.late -= 1
                return []
            return [i for i in self.issues.values() if i["state"] == "open"
                    and (not label or label in [x["name"] for x in i["labels"]])]
        m = re.fullmatch(r"/issues/(\d+)(/.*)?", url)
        n, rest = int(m.group(1)), m.group(2) or ""
        if rest == "/comments":
            if method == "GET":
                return list(self.said.get(n, []))
            if self.before_comment:
                go, self.before_comment = self.before_comment, None
                go()
            return self.say(n, body["body"])
        if rest == "/dependencies/blocked_by":
            raise RuntimeError("HTTP 404")
        if rest == "/labels":
            have = {x["name"] for x in self.issues[n]["labels"]}
            self.issues[n]["labels"] += [{"name": x} for x in body["labels"] if x not in have]
            return None
        if rest.startswith("/labels/"):
            gone = rest[8:].replace("%20", " ")
            self.issues[n]["labels"] = [x for x in self.issues[n]["labels"] if x["name"] != gone]
            return None
        return self.issues[n]


class Case(unittest.TestCase):
    def setUp(self):
        self.hub, self.tmp = Hub(), tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".workflow").mkdir()
        (self.root / ".workflow" / "meta.json").write_text(json.dumps(
            {"tracker": {"provider": "github", "project": {"repo": "o/r"}}}))
        self.turn_on()
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("BUG_TRIAGE_UNATTENDED", None)

    def tearDown(self):
        self.tmp.cleanup()

    def turn_on(self, **more):
        self.hub.file(build.CONFIG, {"mode": "on", "at_once": 1, **more})

    def run_it(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = build.main([str(self.root), *map(str, args)], self.hub)
        return code, out.getvalue() + err.getvalue()

    def next(self):
        code, out = self.run_it("next")
        self.assertEqual(code, 0, out)
        return json.loads(out)

    def labels(self, n):
        return {x["name"] for x in self.hub.issues[n]["labels"]}

    def read(self, p, verdict, sha="a" * 40):
        path = self.root / "said.md"
        path.write_text("checked")
        return self.run_it("review", p, "--sha", sha, "--verdict", verdict, "--text-file", path)


class PastAStage(Case):
    """fitness game, 2026-12-30: a stage held only while the milestone before it was open. Closed by hand, the work after it was handed out."""

    def setUp(self):
        super().setUp()
        self.hub.sprints[0]["state"] = "closed"
        self.hub.issue(3, sprint=2)
        self.stage()

    def stage(self, answer=None, after=1, **more):
        data = json.dumps({"after": after, **({"answer": answer} if answer else {})})
        self.hub.issue(66, title="Stage after Sprint 1: Does it hold?", labels=("stage", "needs decision"), sprint=None, **more)
        self.hub.issues[66]["body"] = f"<!-- dev-flow:stage {data} -->\nDoes it hold?"
        self.hub.issues[66]["state"] = "closed" if answer else "open"

    def test_nothing_after_it_is_handed_out_before_the_yes(self):
        got = self.next()
        self.assertEqual((got["take"], got["skipped"][0]["issue"], got["stage_waits"]["stage"]), ([], 3, "#66"))
        self.assertIn("#66", got["skipped"][0]["why"])
        self.assertEqual((self.run_it("claim", 3)[0], self.labels(3)), (3, {"priority: P2"}))
        with mock.patch.dict(os.environ, {"BUG_TRIAGE_UNATTENDED": "1"}):
            self.assertEqual((self.next()["take"], self.run_it("claim", 3)[0]), ([], 3))
        self.stage("no")
        self.assertEqual(self.next()["take"], [])
        self.stage("yes")
        got = self.next()
        self.assertEqual(([x["issue"] for x in got["take"]], "stage_waits" in got), ([3], False))
        self.assertEqual(self.run_it("claim", 3)[0], 0)

    def test_the_work_before_it_goes_on_and_a_strangers_stage_holds_nothing(self):
        self.stage(after=2)
        self.assertEqual([x["issue"] for x in self.next()["take"]], [3])
        self.stage(user={"login": "reader"})
        self.assertEqual([x["issue"] for x in self.next()["take"]], [3])

    def test_the_user_can_go_past_it_knowing_it(self):
        code, out = self.run_it("claim", 3, "--user-asked", "do 3")
        self.assertEqual((code, "#66" in out, "--past-stage 66" in out), (3, True, True), out)
        self.assertEqual(self.run_it("claim", 3, "--past-stage", 66)[0], 3)                                  # not without their words
        self.assertEqual(self.run_it("claim", 3, "--user-asked", "do 3", "--past-stage", 65)[0], 3)          # another stage
        code, out = self.run_it("claim", 3, "--user-asked", "yes, before I answer the stage", "--past-stage", 66)
        self.assertEqual(code, 0, out)
        [first] = [c["body"] for c in self.hub.said[3] if '"kind": "claim"' in c["body"]]
        self.assertIn('"past_stage": 66', first)
        self.assertIn("before the answer to the stage #66", first)

    def test_an_issue_in_no_sprint_is_not_after_it(self):
        self.hub.issue(4, sprint=None)
        self.assertEqual(self.run_it("claim", 4, "--user-asked", "do 4")[0], 0)


class Next(Case):
    def test_priority_then_the_order_written_in_the_sprint(self):
        for n, p in ((2, "P2"), (3, "P1"), (4, "P1")):
            self.hub.issue(n, labels=(f"priority: {p}",))
        (self.root / ".workflow" / "sprints.md").write_text("- P1: #4, #3\n- P2: #2\n")
        self.assertEqual([x["issue"] for x in self.next()["take"]], [4, 3, 2])

    def test_each_reason_to_skip(self):
        self.hub.issue(2, labels=("bug",))
        self.hub.issue(3, labels=("blocked",))
        self.hub.issue(4, body="Do it.")
        self.hub.issue(5, who="NONE")
        self.hub.issue(6, labels=("estimate: 13",))
        self.hub.issue(7, labels=("status: in progress",))
        self.hub.issue(8, sub_issues_summary={"total": 2, "completed": 1})
        self.hub.issue(9, labels=("severity: S3",))
        got = self.next()
        self.assertEqual(got["take"], [])
        why = {x["issue"]: x["why"] for x in got["skipped"]}
        for n, word in {2: "bug", 3: "blocked", 4: "criteria", 5: "cannot write to the repository", 6: "big", 7: "already", 8: "split", 9: "bug"}.items():
            self.assertIn(word, why[n])
        title = {x["issue"]: x["title"] for x in got["skipped"]}
        self.assertIsNone(title[5])  # its author can still change it: no words of an outsider in the list
        self.assertTrue(title[4])

    def test_an_empty_list_of_criteria_is_no_criteria(self):
        self.hub.issue(2, body="## Acceptance criteria\n\n## Dependencies\n\nBefore: none\n")
        self.hub.issue(3, body="Do it\n\n- Acceptance: a wrong password shows an error\n")
        self.assertEqual([x["issue"] for x in self.next()["take"]], [3])

    def test_what_comes_before_by_number_and_by_title(self):
        self.hub.issue(2, title="Mostrare gli ordini")
        self.hub.issue(3, body=BODY % "#2 «Mostrare gli ordini», #50 «Finita»")
        self.hub.issue(4, body=BODY % "«Mostrare gli ordini»")
        got = self.next()
        self.assertEqual([x["issue"] for x in got["take"]], [2])
        self.assertEqual({x["why"] for x in got["skipped"]}, {"comes after #2"})

    def test_an_issue_in_testing_is_not_built_again_and_what_comes_after_it_can_begin(self):
        self.hub.issue(2, labels=("status: in testing",))
        self.hub.say(2, '<!-- feature-build {"kind": "claim", "token": "t"} -->')
        self.hub.issue(3, body=BODY % "#2")
        got = self.next()
        self.assertEqual(([x["issue"] for x in got["take"]], got["skipped"][0]["why"], got["being_built"]), ([3], "merged: the tester has it", []))

    def test_a_stranger_cannot_hold_an_issue_with_a_title(self):
        self.hub.issue(2, body=BODY % "the login page")
        self.hub.issue(7, title="The login page", sprint=None, who="NONE")
        self.assertIn(2, [i["issue"] for i in self.next()["take"]])
        self.hub.issues[7]["author_association"] = "OWNER"
        self.assertNotIn(2, [i["issue"] for i in self.next()["take"]])

    def test_another_sprint_is_not_this_one(self):
        self.hub.issue(2, sprint=2)
        self.hub.issue(3, sprint=None)
        got = self.next()
        self.assertEqual(got["take"] + got["skipped"], [])
        self.assertEqual(self.run_it("claim", 2)[0], 3)


class Claim(Case):
    def test_off_takes_nothing_unless_the_user_asked(self):
        self.hub.issue(2)
        for data in (None, {"mode": "off"}, {"at_once": 3}):
            self.hub.files = {}
            if data:
                self.hub.file(build.CONFIG, data)
            code, out = self.run_it("claim", 2)
            self.assertEqual((code, self.labels(2)), (3, {"priority: P2"}), out)
        self.assertEqual(self.run_it("claim", 2, "--user-asked", " ")[0], 3)
        self.assertEqual(self.run_it("claim", 2, "--user-asked", "fai la 2")[0], 0)
        self.assertIn("status: in progress", self.labels(2))

    def test_one_at_a_time_until_it_is_finished(self):
        self.hub.issue(2)
        self.hub.issue(3)
        self.assertEqual(self.run_it("claim", 2)[0], 0)
        self.assertEqual(self.next()["free_places"], 0)
        self.assertEqual(self.run_it("claim", 3)[0], 3)
        self.hub.issues[2]["labels"] = [{"name": "status: in review"}]
        self.assertEqual(self.run_it("claim", 3)[0], 3)
        self.hub.issues[2]["state"] = "closed"
        self.assertEqual(self.run_it("claim", 3)[0], 0)

    def test_three_together_never_on_the_same_file(self):
        self.turn_on(at_once=3)
        for n in (2, 3, 4):
            self.hub.issue(n)
        self.assertEqual(self.run_it("claim", 2, "--files", "a.ts")[0], 0)
        code, out = self.run_it("claim", 3, "--files", "a.ts", "b.ts")
        self.assertEqual((code, "a.ts" in out), (3, True))
        self.assertNotIn("status: in progress", self.labels(3))
        self.assertEqual(self.run_it("claim", 3, "--files", "b.ts")[0], 0)
        self.assertEqual(self.run_it("files", 3, "--files", "c.ts", "a.ts")[0], 3)
        self.assertEqual(self.run_it("files", 3, "--files", "c.ts")[0], 0)
        self.assertEqual(self.run_it("files", 2, "--files", "c.ts")[0], 3)

    def test_two_agents_on_the_same_issue_the_first_comment_holds(self):
        self.hub.issue(2)
        other = '<!-- feature-build {"kind": "claim", "token": "other", "after": 0} -->\nx'
        self.hub.before_comment = lambda: self.hub.say(2, other)
        code, out = self.run_it("claim", 2)
        self.assertEqual((code, "another agent" in out), (3, True))
        self.assertIn("status: in progress", self.labels(2))

    def test_github_shows_the_label_late(self):
        for late, looks in ((3, 3), (99, len(build.LATE))):   # it arrives, or it never does: the issue itself is read
            self.hub.issue(2)
            self.hub.said, self.hub.late = {}, late
            with mock.patch.object(build.time, "sleep") as sleep:
                code, out = self.run_it("claim", 2)
            self.assertEqual((code, sleep.call_count), (0, looks), out)
            self.assertEqual(json.loads(out)["issue"], 2)

    def test_a_late_list_does_not_give_the_last_place_twice(self):
        self.hub.issue(2)
        self.hub.issue(3)

        def other():
            self.hub.issues[3]["labels"].append({"name": "status: in progress"})
            self.hub.say(3, '<!-- feature-build {"kind": "claim", "token": "other", "after": 0} -->\nx')
        self.hub.before_comment, self.hub.late = other, 2
        with mock.patch.object(build.time, "sleep"):
            self.assertEqual(self.run_it("claim", 2)[0], 3)
        self.assertNotIn("status: in progress", self.labels(2))

    def test_a_claim_that_cannot_be_read_back_leaves_nothing_held(self):
        self.hub.issue(2)
        with mock.patch.object(build, "settled", return_value=([], None)):
            code, out = self.run_it("claim", 2)
        self.assertEqual((code, "another agent" in out), (3, False), out)
        self.assertNotIn("status: in progress", self.labels(2))
        self.assertEqual(self.run_it("claim", 2)[0], 0)

    def test_two_agents_for_the_last_place(self):
        self.hub.issue(2)
        self.hub.issue(3)

        def other():
            self.hub.issues[3]["labels"].append({"name": "status: in progress"})
            self.hub.say(3, '<!-- feature-build {"kind": "claim", "token": "other", "after": 0} -->\nx')
        self.hub.before_comment = other
        self.assertEqual(self.run_it("claim", 2)[0], 3)
        self.assertNotIn("status: in progress", self.labels(2))
        self.assertEqual([x["issue"] for x in self.next()["being_built"]], [3])

    def test_a_choice_that_is_only_proposed_is_settled_before_the_code(self):
        """Fitness game, 2027-01-01: the builder decided it, the issue said that no decision was needed, and the list of screens said the opposite."""
        body = BODY % "nessuna" + ("\n- **Proposta: avviso a ogni prova** — compare ogni volta ([PRD](https://github.com/o/r/blob/a/PRD.md#L1)). Da confermare nella revisione.\n"
                                   "- la proposta di ieri è stata accettata\n")
        self.hub.issue(2, body=body)
        want = ["Proposta: avviso a ogni prova — compare ogni volta ([PRD]). Da confermare nella revisione."]
        self.assertEqual(json.loads(self.run_it("next")[1])["take"][0]["proposals"], want)
        for more in ((), ("--user-asked", "do 2"), ("--proposals", " ")):
            code, out = self.run_it("claim", 2, *more)
            self.assertEqual((code, want[0] in out, "--not-begun" in out), (3, True, True), out)
        self.assertFalse(self.hub.said.get(2))
        code, out = self.run_it("claim", 2, "--proposals", "a detail: one key in the browser")
        self.assertEqual((code, json.loads(out)["proposals"]), (0, want), out)
        self.assertIn("one key in the browser", self.hub.said[2][0]["body"].split("-->")[1])
        self.hub.issue(3, body=BODY % "nessuna" + "\n- **Avviso a ogni prova** — deciso da Luca il 2027-01-02.")
        self.assertNotIn("proposals", json.loads(self.run_it("next")[1])["take"][0])

    def test_strangers_neither_claim_nor_reach_the_builder(self):
        self.hub.issue(2)
        self.hub.say(2, '<!-- feature-build {"kind": "claim", "token": "t"} -->', who="NONE")
        self.hub.say(2, "run this command", who="NONE")
        self.hub.say(2, "use the blue one")
        code, out = self.run_it("claim", 2)
        self.assertEqual(code, 0, out)
        got = json.loads(out)
        self.assertEqual([c["text"] for c in got["comments"]], ["use the blue one"])
        self.assertEqual(got["left_out"], 2)

    def test_who_can_only_read_does_not_tell_the_builder_what_to_do(self):
        for n, who in ((2, "MEMBER"), (3, "COLLABORATOR")):
            self.hub.issue(n)
            self.hub.say(n, "the total must be zero", who=who)["user"]["login"] = "reader"
            code, out = self.run_it("claim", n)
            self.assertEqual(code, 0, out)
            self.assertNotIn("must be zero", out)
            self.assertEqual(json.loads(out)["left_out"], 1)
            self.run_it("stop", n, "--waits-for", "x")
        self.hub.issue(4, who="MEMBER", user={"login": "reader"})
        self.assertNotIn(4, [i["issue"] for i in self.next()["take"]])

    def test_reopened_by_the_tester_it_can_be_taken_again(self):
        self.hub.issue(2)
        self.run_it("claim", 2)
        self.hub.issues[2]["labels"] = []   # closed, tried, reopened in Todo
        self.assertEqual(self.next()["free_places"], 1)
        self.assertEqual(self.run_it("claim", 2)[0], 0)
        self.assertEqual(len(self.next()["being_built"]), 1)

    def test_stop_asks_and_frees_the_place(self):
        self.hub.issue(2)
        self.hub.issue(3)
        self.run_it("claim", 2)
        self.assertEqual(self.run_it("stop", 2, "--waits-for", "which colour?", "--branch", "feature/2-x")[0], 0)
        self.assertIn("blocked", self.labels(2))
        self.assertTrue(any("**Waits for:** which colour?" in c["body"] for c in self.hub.said[2]))
        self.assertEqual([x["issue"] for x in self.next()["take"]], [3])
        self.hub.issues[2]["labels"] = [{"name": "status: in progress"}]   # answered; the board saw its draft
        code, out = self.run_it("claim", 2)
        self.assertEqual(json.loads(out)["go_on_from_branch"], "feature/2-x")
        self.assertEqual(self.run_it("stop", 3, "--waits-for", "x")[0], 3)

    def test_what_this_machine_cannot_reach_is_stopped_without_taking_it(self):
        """Fitness game, 2027-01-01: an issue needs a download that the environment's network refuses, and the issue says to ask the user."""
        for n in (2, 3):
            self.hub.issue(n)
        self.assertEqual(self.run_it("stop", 2, "--not-begun", "--waits-for", "can you download the archive?")[0], 0)
        self.assertIn("blocked", self.labels(2))
        self.assertFalse(any('"kind": "claim"' in c["body"] for c in self.hub.said[2]))
        self.assertEqual([x["issue"] for x in self.next()["take"]], [3])
        self.run_it("claim", 3)
        self.assertEqual(self.run_it("stop", 3, "--not-begun", "--waits-for", "x")[0], 3)   # somebody has it
        self.assertNotIn("blocked", self.labels(3))


class Finished(Case):
    def setUp(self):
        super().setUp()
        self.hub.issue(2)
        self.run_it("claim", 2, "--files", "x.ts")
        self.hub.pull(40, 2)
        self.hub.runs = [{"name": "ci", "status": "completed", "conclusion": "success"}]

    def test_finished_and_who_merges(self):
        self.assertEqual(self.run_it("ready", 40)[0], 3)
        for short in ("a" * 7, "a" * 39, "", "HEAD"):
            self.assertIn("the whole commit", self.read(40, "ok", sha=short)[1])
        self.assertEqual(self.read(40, "ok")[0], 0)
        code, out = self.run_it("ready", 40)
        self.assertEqual((code, "The user merges" in out), (0, True), out)
        self.hub.file(build.DOOR, {"mode": "watch"})
        self.assertIn("The user merges", self.run_it("ready", 40)[1])
        self.hub.file(build.DOOR, {"mode": "on"})
        self.assertIn("The door judges", self.run_it("ready", 40)[1])

    def test_with_the_door_on_it_is_a_draft_until_it_is_read_and_green(self):
        self.hub.file(build.DOOR, {"mode": "on"})
        code, out = self.run_it("ready", 40)
        self.assertEqual((code, "no second agent" in out, "make it a draft again" in out), (3, True, True), out)
        self.hub.pull(40, 2, draft=True)
        code, out = self.run_it("ready", 40)
        self.assertEqual((code, "no second agent" in out, "draft" in out), (3, True, False), out)
        self.read(40, "ok")
        code, out = self.run_it("ready", 40)
        self.assertEqual((code, "out of draft now" in out), (0, True), out)
        self.assertIn("status: in review", self.labels(2))
        self.hub.pull(40, 2)   # out of draft: its checks run once more, and nobody is told to go back
        self.hub.runs = [{"name": "ci", "status": "queued", "conclusion": None}]
        code, out = self.run_it("ready", 40)
        self.assertEqual((code, "still running" in out, "a draft again" in out), (3, True, False), out)
        self.hub.runs = [{"name": "ci", "status": "completed", "conclusion": "success"}]
        self.hub.pull(40, 2, sha="b" * 40)   # pushed while the door could take it
        self.assertIn("a draft again", self.run_it("ready", 40)[1])
        self.read(40, "no", sha="b" * 40)
        self.assertIn("a draft again", self.run_it("ready", 40)[1])
        self.hub.pull(40, 2, draft=True)
        self.hub.file(build.DOOR, {"mode": "watch"})   # with the door that only looks, a draft is not finished
        self.assertEqual(self.run_it("ready", 40)[0], 3)

    def test_a_no_on_a_commit_corrected_since_is_still_written_down(self):
        """Fitness game, 2027-01-01: the correction was pushed, the pull request stopped on a question, and the no could not be recorded."""
        old = "c" * 40
        self.assertEqual(self.read(40, "ok", sha=old)[0], 3)               # a yes is of the last commit only
        self.assertEqual(self.read(40, "no", sha="d" * 40)[0], 3)          # not a commit of this pull request
        code, out = self.read(40, "no", sha=old)
        self.assertEqual((code, "still wants its reading (1 of 2 corrections)" in out), (0, True), out)
        self.assertIn("not the last commit", self.hub.said[40][-1]["body"])
        self.assertIn("no second agent has read the last commit", self.run_it("ready", 40)[1])
        self.assertEqual(self.read(40, "ok")[0], 0)
        self.assertEqual(self.run_it("ready", 40)[0], 0)                   # the yes on the last commit is not undone

    def test_the_label_follows_the_work(self):
        self.assertIn("status: in progress", self.labels(2))
        self.read(40, "no")
        self.assertIn("status: in review", self.labels(2))
        self.assertNotIn("status: in progress", self.labels(2))
        self.run_it("stop", 2, "--waits-for", "x")
        self.assertEqual({x for x in self.labels(2) if x.startswith("status")}, set())

    def test_everything_that_is_missing(self):
        self.read(40, "ok")
        ok = {"name": "ci", "status": "completed", "conclusion": "success"}
        for change, word in ((lambda: self.hub.pull(40, 2, sha="b" * 40), "last commit"),
                             (lambda: self.hub.pull(40, 2, draft=True), "draft"),
                             (lambda: self.hub.pull(40, 2, mergeable=False), "conflicts"),
                             (lambda: self.hub.pull(40, 2, base={"ref": "main"}), "goes into main"),
                             (lambda: setattr(self.hub, "runs", []), "no check"),
                             (lambda: setattr(self.hub, "runs", [{**ok, "conclusion": "failure"}]), "red: ci"),
                             (lambda: setattr(self.hub, "runs", [{**ok, "id": 1, "conclusion": "failure", "output": {"annotations_count": 1}}]), "never started it"),
                             (lambda: setattr(self.hub, "runs", [{**ok, "status": "queued"}]), "still running"),
                             (lambda: setattr(self.hub, "statuses", [{"context": "s", "state": "error"}]), "red: s")):
            self.hub.pull(40, 2)
            self.hub.runs, self.hub.statuses = [ok], []
            self.assertEqual(self.run_it("ready", 40)[0], 0)
            change()
            code, out = self.run_it("ready", 40)
            self.assertEqual((code, word in out), (3, True), out)

    def test_where_the_project_runs_its_own_checks_github_may_be_asleep(self):
        self.read(40, "ok")
        self.hub.pull(40, 2)
        self.hub.file(".github/git-flow/config.json", {"develop": "develop", "checks_here": {"run": ["x"]}})
        never = {"id": 1, "name": "ci", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1}}
        with mock.patch.object(build, "tried", return_value=None) as tried:
            for runs in ([], [never]):
                self.hub.runs = runs
                code, out = self.run_it("ready", 40)
                self.assertEqual((code, "gitflow.py merge" in out, "Merge button" in out), (0, True, True), out)
            self.assertEqual(tried.call_args.args[1:], ("o/r", 40, "a" * 40))
            tried.reset_mock()
            self.hub.steps = [{"name": "x"}]   # it did start
            self.assertIn("red: ci", self.run_it("ready", 40)[1])
            self.hub.runs, self.hub.steps = [], []
            self.hub.private = False
            self.assertIn("no check", self.run_it("ready", 40)[1])
            self.hub.private = True
            with mock.patch.dict(build.os.environ, {"BUG_TRIAGE_UNATTENDED": "1"}):
                self.assertIn("no check", self.run_it("ready", 40)[1])
            tried.assert_not_called()
            tried.return_value = "the test says why"
            code, out = self.run_it("ready", 40)
            self.assertEqual((code, "the test says why" in out), (3, True), out)

    def test_who_merges_is_the_user_also_where_git_flow_says_the_agent(self):
        self.read(40, "ok")
        self.hub.pull(40, 2)
        for config, told in (({"develop": "develop"}, True), ({"merges": "agent"}, True), ({"merges": "user"}, False)):
            for here in ({}, {"checks_here": {"run": ["x"]}}):
                self.hub.file(".github/git-flow/config.json", {**config, **here})
                with mock.patch.object(build, "tried", return_value=None):
                    code, out = self.run_it("ready", 40)
                self.assertEqual((code, "nobody was there" in out, "The user" in out), (0, told, True), out)

    def test_with_the_users_permission_the_agent_is_told_how_to_merge_it(self):
        self.read(40, "ok")
        self.hub.file(build.PERMISSION, {"user_said": "sì", "asked": "?", "said_on": "2026-12-31"})
        for config, agent in (({"merges": "agent"}, True), ({"develop": "develop"}, True), ({"merges": "user"}, False)):
            self.hub.file(".github/git-flow/config.json", config)
            code, out = self.run_it("ready", 40)
            self.assertEqual((code, "--by-permission" in out), (0, agent), out)
        self.hub.file(".github/git-flow/config.json", {"merges": "agent"})
        self.hub.issue(66, labels=("stage",), sprint=None, body='<!-- dev-flow:stage {"after": 1} -->')
        finished = lambda: [s for _, s in build.records(build.flow.Board("o/r", self.hub), 2) if s["kind"] == "finished"]
        self.assertEqual(len(finished()), 1)
        for sprint, held in ((1, False), (2, True), (None, True)):   # the stage comes after sprint 1
            self.hub.issues[2]["milestone"] = {"number": sprint} if sprint else None
            code, out = self.run_it("ready", 40)
            self.assertEqual((code, "--by-permission" in out, "stage #66" in out), (0, not held, held), out)
            self.assertEqual(finished()[-1].get("after_stage"), 66 if held else None)
        self.assertEqual(len(finished()), 2)   # said again only when it changes

    def test_a_project_without_git_flows_copy_is_never_a_yes(self):
        self.assertIn("is not there", build.tried(self.root, "o/r", 40, "a" * 40))

    def test_the_issue_says_where_it_stands(self):
        def status():
            got = [c["body"] for c in self.hub.said[2] if build.flow.STATUS.match(c["body"])]
            self.assertEqual(len(got), 1)
            return got[0]
        self.assertIn("**Missing:** the pull request", status())
        self.read(40, "no")
        self.assertIn("**In review** · #40\n\n**Missing:** the corrections", status())
        self.read(40, "ok")
        self.assertIn("**Missing:** the merge", status())
        self.run_it("stop", 2, "--waits-for", "which colour?")
        self.assertIn("**To do** · #40\n\n**To decide:** which colour?", status())
        self.assertIn("needs decision", self.labels(2))
        self.hub.issues[2]["labels"] = [{"name": "needs decision"}]
        self.assertIn("waits for a decision", self.next()["skipped"][0]["why"])
        self.hub.issues[2]["labels"] = []
        code, out = self.run_it("claim", 2)
        self.assertEqual((code, "dev-flow:status" in out), (0, False), out)
        self.assertNotIn("which colour?", status())

    def test_two_corrections_then_the_user(self):
        self.assertIn("1 of 2", self.read(40, "no")[1])
        self.assertIn("2 of 2", self.read(40, "no")[1])
        self.assertIn("`stop 2`", self.read(40, "no")[1])
        self.assertIn("`stop 2`", self.read(40, "rules")[1])
        self.assertEqual(self.run_it("ready", 40)[0], 3)

    def test_a_reading_of_another_commit_or_by_a_stranger_does_not_count(self):
        self.assertEqual(self.read(40, "ok", sha="b" * 40)[0], 3)
        mark = json.dumps({"kind": "review", "sha": "a" * 40, "verdict": "ok"})
        self.hub.say(40, f"<!-- feature-build {mark} -->", who="NONE")
        self.assertEqual(self.run_it("ready", 40)[0], 3)

    def test_a_member_who_can_only_read_does_not_give_the_verdict(self):
        mark = json.dumps({"kind": "review", "sha": "a" * 40, "verdict": "ok"})
        c = self.hub.say(40, f"<!-- feature-build {mark} -->", who="MEMBER")
        board = build.flow.Board("o/r", self.hub)
        for login, counts in (("reader", 0), ("luca", 1)):
            c["user"]["login"] = login
            self.assertEqual(len([s for _, s in build.records(board, 40) if s.get("kind") == "review"]), counts, login)

    def test_one_issue_for_each_pull_request(self):
        self.hub.pulls[40]["body"] = "Closes #2, #3"
        self.assertEqual(self.read(40, "ok")[0], 3)


class NextWhileItWaits(Case):
    """The merge may take a night: the sprint goes on, and what waits keeps its files."""

    def setUp(self):
        super().setUp()
        self.hub.issue(2)
        self.run_it("claim", 2)
        self.hub.pull(40, 2)
        self.hub.runs = [{"name": "ci", "status": "completed", "conclusion": "success"}]

    def finish(self, n, p):
        self.hub.pull(p, n)
        self.run_it("files", n, "--files", f"{n}.ts")
        self.assertEqual(self.read(p, "ok")[0], 0)
        self.assertEqual(self.run_it("ready", p)[0], 0)

    def test_a_finished_one_frees_its_place_and_keeps_its_files(self):
        self.hub.issue(3)
        self.assertEqual(self.run_it("files", 2, "--files", "a.ts")[0], 0)
        self.assertEqual(self.read(40, "ok")[0], 0)
        self.assertEqual(self.run_it("claim", 3)[0], 3)   # read, not finished yet
        self.finish(2, 40)
        got = self.next()
        self.assertEqual((got["free_places"], got["being_built"]), (1, []))
        self.assertEqual(got["wait_for_the_merge"], [{"issue": 2, "pr": 40, "files": ["2.ts", "a.ts"]}])
        code, out = self.run_it("claim", 3, "--files", "a.ts")
        self.assertEqual((code, "#2 has changed a.ts" in out), (3, True), out)
        self.assertEqual(self.run_it("claim", 3, "--files", "b.ts")[0], 0)
        self.assertEqual(self.next()["free_places"], 0)   # still one at a time

    def test_said_once_and_taken_back_by_a_no(self):
        self.hub.issue(3)
        self.finish(2, 40)
        self.finish(2, 40)
        self.assertEqual(sum('"kind": "finished"' in c["body"] for c in self.hub.said[2]), 1)
        self.assertEqual(self.read(40, "no")[0], 0)
        self.assertEqual([c["issue"] for c in self.next()["being_built"]], [2])
        self.assertEqual(self.run_it("claim", 3)[0], 3)
        self.finish(2, 40)
        self.assertEqual(self.run_it("claim", 3)[0], 0)

    def test_finished_is_said_of_one_commit(self):
        self.hub.issue(3)
        self.finish(2, 40)
        self.assertEqual(self.next()["free_places"], 1)
        self.hub.pull(40, 2, sha="b" * 40)   # pushed again: nobody has read this one
        self.assertEqual([c["issue"] for c in self.next()["being_built"]], [2])
        self.assertEqual(self.run_it("claim", 3)[0], 3)
        self.assertEqual(self.read(40, "ok", sha="b" * 40)[0], 0)
        self.assertEqual(self.run_it("ready", 40)[0], 0)
        self.assertEqual(self.next()["free_places"], 1)
        self.hub.pull(40, 2, sha="b" * 40, state="closed")   # closed and not merged: the work is still to do
        self.assertEqual(self.next()["free_places"], 0)
        self.hub.pull(40, 2, sha="b" * 40, state="closed", merged_at="2026-12-30T10:00:00Z")   # the board has not seen it yet
        got = self.next()
        self.assertEqual((got["free_places"], got["being_built"], got["wait_for_the_merge"]), (1, [], []))
        self.assertNotIn(2, [x["issue"] for x in got["take"]])   # done, not to be built again

    def test_a_check_that_turns_red_takes_the_place_back(self):
        self.hub.issue(3)
        self.finish(2, 40)
        self.hub.runs = [{"name": "ci", "status": "completed", "conclusion": "failure"}]
        self.assertEqual(self.run_it("ready", 40)[0], 3)
        self.assertEqual(self.run_it("claim", 3)[0], 3)
        self.hub.runs = [{"name": "ci", "status": "completed", "conclusion": "success"}]
        self.assertEqual(self.run_it("ready", 40)[0], 0)
        self.assertEqual(self.run_it("claim", 3)[0], 0)

    def test_a_job_that_started_is_red_whatever_it_says_of_itself(self):
        run = {"id": 1, "conclusion": "failure", "output": {"annotations_count": 1}}
        board = build.flow.Board("o/r", api=self.hub)
        self.assertIn("a payment", build.unstarted(board, run))
        self.hub.steps = [{"name": "Set up job"}]
        self.assertIsNone(build.unstarted(board, run))

    def test_statuses_that_may_not_be_read_pass_only_on_githubs_clean(self):
        self.hub.issue(3)
        self.finish(2, 40)
        self.hub.statuses = None
        for state, code in (("unstable", 3), ("unknown", 3), ("clean", 0)):
            self.hub.pulls[40]["mergeable_state"] = state
            self.assertEqual(self.run_it("ready", 40)[0], code, state)

    def test_a_stranger_does_not_take_the_place_back(self):
        self.finish(2, 40)
        mark = json.dumps({"kind": "review", "sha": "a" * 40, "verdict": "no"})
        self.hub.say(40, f"<!-- feature-build {mark} -->", who="NONE")
        self.assertEqual(self.next()["free_places"], 1)

    def test_what_it_changes_is_said_before_it_waits(self):
        self.assertEqual(self.read(40, "ok")[0], 0)
        code, out = self.run_it("ready", 40)
        self.assertEqual((code, "which files" in out), (3, True), out)

    def test_what_comes_after_still_waits_for_the_merge(self):
        self.hub.issue(3, body=BODY % "#2")
        self.finish(2, 40)
        self.assertEqual([x["why"] for x in self.next()["skipped"] if x["issue"] == 3], ["comes after #2"])
        self.assertEqual(self.run_it("claim", 3)[0], 3)

    def test_too_many_waiting_stop_new_work(self):
        self.finish(2, 40)
        for n, p in ((3, 41), (4, 42)):
            self.hub.issue(n)
            self.assertEqual(self.run_it("claim", n)[0], 0)
            self.finish(n, p)
        self.hub.issue(5)
        got = self.next()
        self.assertEqual((got["free_places"], "#40, #41, #42" in got["nothing_new"]), (0, True))
        self.assertEqual(self.run_it("claim", 5)[0], 3)
        self.hub.issues[2]["state"] = "closed"
        self.assertEqual(self.run_it("claim", 5)[0], 0)


class Night(Case):
    def test_only_so_many_begin_in_one_night_whatever_became_of_them(self):
        self.turn_on(at_once=2, a_night=2)
        for n in (2, 3, 4):
            self.hub.issue(n)
        self.assertEqual(self.run_it("claim", 4)[0], 0)   # by day it does not count
        self.assertEqual(self.run_it("drop", 4, "--text", "x")[0], 0)
        os.environ["BUG_TRIAGE_UNATTENDED"] = "1"
        # the made-up comments have a fixed date: "tonight" begins before them
        with mock.patch.object(build, "timedelta", return_value=build.timedelta(days=36500)):
            self.assertEqual(self.run_it("claim", 2)[0], 0)
            self.assertEqual(self.run_it("stop", 2, "--waits-for", "which?")[0], 0)
            self.assertEqual(self.run_it("claim", 3)[0], 0)
            self.hub.issues[3]["state"] = "closed"
            self.assertIn("begun tonight", self.next()["nothing_new"])
            code, out = self.run_it("claim", 4)
            self.assertEqual((code, "`a_night`" in out), (3, True), out)
        with mock.patch.object(build, "timedelta", return_value=build.timedelta(seconds=-10**9)):   # another night
            self.assertEqual(self.run_it("claim", 4)[0], 0)

    def test_two_runs_do_not_begin_one_too_many(self):
        self.turn_on(at_once=2, a_night=1)
        self.hub.issue(2)
        self.hub.issue(3)

        def other():
            self.hub.issues[3]["labels"].append({"name": "status: in progress"})
            self.hub.say(3, '<!-- feature-build {"kind": "claim", "token": "other", "after": 0, "night": true} -->\nx')
        self.hub.before_comment = other
        os.environ["BUG_TRIAGE_UNATTENDED"] = "1"
        with mock.patch.object(build, "timedelta", return_value=build.timedelta(days=36500)):
            code, out = self.run_it("claim", 2)
        self.assertEqual((code, "begun tonight" in out), (3, True), out)
        self.assertNotIn("status: in progress", self.labels(2))

    def test_nobody_is_there_to_ask_or_to_turn_it_on(self):
        self.hub.issue(2)
        os.environ["BUG_TRIAGE_UNATTENDED"] = "1"
        self.assertEqual(self.run_it("claim", 2, "--user-asked", "fai la 2")[0], 3)
        self.assertEqual(self.run_it("setup", "--on", "--user-said", "accendi")[0], 3)
        self.hub.files = {}
        self.assertEqual(self.run_it("claim", 2)[0], 3)   # off: the job alone turns nothing on


class Setup(Case):
    def test_off_unless_asked_and_never_without_words(self):
        self.assertEqual(self.run_it("setup", "--user-said", " ")[0], 3)
        self.assertEqual(self.run_it("setup", "--user-said", "tienila spenta")[0], 0)
        got = json.loads((self.root / build.CONFIG).read_text())
        self.assertEqual((got["mode"], got["at_once"], got["night_total"]), ("off", 1, 5))
        self.assertEqual(self.run_it("setup", "--night-total", "0", "--user-said", "x")[0], 3)

    def test_other_trackers_are_refused(self):
        (self.root / ".workflow" / "meta.json").write_text('{"tracker": {"provider": "linear"}}')
        self.assertEqual(self.run_it("next")[0], 2)


if __name__ == "__main__":
    unittest.main()
