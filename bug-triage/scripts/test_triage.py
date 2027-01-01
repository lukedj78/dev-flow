"""Tests for triage.py against an in-memory GitHub: the rules that must hold when nobody is watching."""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage as tr  # noqa: E402

NOW = "2026-12-28T03:00:00Z"


class Hub:
    """The handful of GitHub endpoints triage.py uses."""

    def __init__(self, private=False, labels=("bug", "question")):
        self.private, self.labels, self.vault, self.issues, self.comments, self.writes = private, list(labels), None, {}, {}, []
        self.released: str | None = None
        self.book: list = []   # the days of the commits that touched the test book
        self.main: set | None = set()   # the commits the published branch has

    def add(self, title="t", labels=(), **kw):
        n = len(self.issues) + 1
        self.issues[n] = {"number": n, "title": title, "state": "open", "body": "",
                          "labels": [{"name": x} for x in labels],
                          "created_at": NOW, "updated_at": NOW, "author_association": "NONE", **kw}
        self.comments[n] = []
        return n

    def comment(self, n, body, who="OWNER", at=NOW):
        c = {"id": 1000 + sum(map(len, self.comments.values())), "body": body, "author_association": who,
             "user": {"type": "User"}, "created_at": at, "updated_at": at}
        self.comments[n].append(c)
        return c

    def fixed(self, n, at=None):
        """The fix was merged: closed, just now or then."""
        self.issues[n].update(state="closed", state_reason="completed",
                              closed_at=at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def names(self, n):
        return {x["name"] for x in self.issues[n]["labels"]}

    def __call__(self, method, path, body=None):
        if path.startswith("repos/o/security-reports"):
            if self.vault is None:
                raise RuntimeError("gh api: HTTP 404")
            return self.vault(method, path.replace("repos/o/security-reports", "repos/o/r"), body)
        if method != "GET":
            self.writes.append((method, path, body))
        state = "closed" if "state=closed" in path else "open"
        path = path.split("?")[0] if "page=1" in path or "?" not in path else None
        if path is None:
            return []
        rest = path[len("repos/o/r"):].strip("/")
        if rest.startswith("compare/"):
            if self.main is None:
                raise RuntimeError("gh api: HTTP 404")
            return {"status": "ahead" if rest.split("/")[1].split("...")[0] in self.main else "diverged"}
        if rest == "releases/latest":
            if self.released:
                return {"tag_name": "v9.0.0", "published_at": self.released}
            raise RuntimeError("gh api: HTTP 404")
        if rest == "commits":   # of the test book
            return [{"commit": {"committer": {"date": x}}} for x in self.book]
        if rest.startswith("commits/"):
            return {"sha": rest.split("/")[1]}
        if rest == "":
            return {"private": self.private}
        if rest == "labels":
            if method == "POST":
                self.labels.append(body["name"])
            return [{"name": x} for x in self.labels]
        if rest == "issues":
            if method == "POST":
                return {"number": self.add(body["title"], body["labels"], body=body["body"])}
            return [i for i in self.issues.values() if i["state"] == state]
        if m := re.fullmatch(r"issues/comments/(\d+)", rest):
            for cs in self.comments.values():
                for c in cs:
                    if c["id"] == int(m.group(1)):
                        c["body"] = body["body"]
            return None
        m = re.fullmatch(r"issues/(\d+)(?:/(comments|labels)(?:/(.+))?)?", rest)
        n = int(m.group(1))
        if m.group(2) is None:
            if method == "PATCH":
                self.issues[n] = {**self.issues[n], **body, "closed_at": NOW}
            return self.issues[n]
        if m.group(2) == "comments":
            return self.comments[n] if method == "GET" else self.comment(n, body["body"])
        if method == "DELETE":
            self.issues[n]["labels"] = [x for x in self.issues[n]["labels"] if x["name"] != unquote(m.group(3))]
        else:
            have = self.names(n)
            self.issues[n] = {**self.issues[n], "labels": self.issues[n]["labels"]
                              + [{"name": x} for x in body["labels"] if x not in have]}
        return None


class Base(unittest.TestCase):
    def setUp(self):
        self.hub = Hub()
        self.t = tr.Tracker("o/r", api=self.hub)

    def apply(self, n, severity, **kw):
        if severity in tr.SERIOUS:
            kw.setdefault("second", severity)
        return tr.apply(self.t, n, severity, "reproduced", kw.pop("where", "unreleased"), "why", **kw)

    def wait(self, n, severity, **kw):
        return self.apply(n, severity, needs_person="before --> or after?", **kw)

    def queued(self):
        return {k: [i["number"] for i in v] for k, v in tr.queue(self.t).items()}


class Pictures(Base):
    """A bug that can be seen has its picture, or the reason why there is none."""
    FROM = "found while working on #177"

    def setUp(self):
        super().setUp()
        self.hub.private = True   # on public code `check` also wants the private place of the holes
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        (self.root / "b.md").write_text("Steps")
        (self.root / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
        for p in (mock.patch.object(tr, "nobody_retries", lambda: False), mock.patch.object(tr, "tracker", return_value=self.t)):
            p.start()
            self.addCleanup(p.stop)

    def run_(self, *args):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            code = tr.main([*args, "--repo", "o/r", "--root", str(self.root)])
        return code, out.getvalue()

    def report(self, *args):
        return self.run_("file", "--title", "Stretched", "--body-file", str(self.root / "b.md"), "--key", "explore/x", "--from", self.FROM, *args)

    def shot(self):
        return "--shot", f"as it is={self.root / 'a.png'}"

    def test_a_report_shows_it_or_says_why_not(self):
        for args, why in (((), "a picture is missing"), (self.shot(), "look at each picture first"), (("--no-picture", "no"), "8 to 200"),
                          ((*self.shot(), "--no-picture", "nothing to see"), "not both"),
                          (("--shot", "x=gone.png", "--only-test-data"), "no picture at"), ((*self.shot(), "--only-test-data", "--security"), "never a picture")):
            code, out = self.report(*args)
            self.assertEqual((code, len(self.hub.issues)), (2, 0), out)
            self.assertIn(why, out)
        self.assertEqual(self.report("--no-picture", "nothing to see: a total in the database")[0], 0)
        self.assertEqual(tr.picture_of(self.t, self.hub.issues[1]), "excused")
        self.assertIn("**No picture:** nothing to see", self.hub.issues[1]["body"])
        self.assertEqual(self.report()[0], 0)   # seen again: nothing is asked

    def test_the_picture_goes_on_the_new_issue_and_a_failure_does_not_lose_the_report(self):
        shots = tr.Shots([self.shot()[1]], True, self.root)
        with mock.patch.object(shots.tool, "attach", return_value="https://x") as put:
            self.assertIn("#1 created\npicture: https://x", tr.file(self.t, "a", "b", "explore/a", shots=shots, ask=True))
        self.assertEqual(put.call_args.args[:2], (1, "o/r"))
        with mock.patch.object(shots.tool, "attach", side_effect=shots.tool.Unable("no push")):
            self.assertIn("#2 created\nNO PICTURE", tr.file(self.t, "a", "b", "explore/b", shots=shots, ask=True))
        self.assertEqual(tr.picture_of(self.t, self.hub.issues[2]), "excused")
        with mock.patch.object(shots.tool, "attach", side_effect=shots.tool.Refused("another project")):
            self.assertIn("NO PICTURE on it yet", tr.file(self.t, "a", "b", "explore/c", shots=shots, ask=True))
        self.assertIsNone(tr.picture_of(self.t, self.hub.issues[3]))

    def test_with_nobody_there_nothing_is_refused(self):
        with mock.patch.object(tr, "nobody_retries", lambda: True):
            self.assertEqual(self.report()[0], 0)
        self.assertIsNone(tr.picture_of(self.t, self.hub.issues[1]))

    def judge(self, n, kind):
        return self.run_("apply", str(n), "--severity", "S3", "--kind", kind, "--evidence", "code", "--where", "unreleased",
                         "--text-file", str(self.root / "b.md"))

    def test_only_what_can_be_seen_is_stopped(self):
        a, b = self.hub.add(labels=["bug"]), self.hub.add(labels=["bug"])
        self.assertEqual(self.judge(b, "data")[0], 0)
        code, out = self.judge(a, "interface")
        self.assertEqual(code, 2)
        self.assertIn("nobody shows it", out)
        self.assertEqual(self.run_("no-picture", str(a), "--why", "read in the code, the page does not open here")[0], 0)
        self.assertEqual(self.judge(a, "interface")[0], 0)
        self.assertEqual(self.run_("check")[0], 0)

    def test_the_end_of_a_triage_names_the_ones_without(self):
        n = self.hub.add(labels=["bug"])
        self.apply(n, "S3", kind="interface")   # by a road that does not ask
        code, out = self.run_("check")
        self.assertEqual(code, 3)
        self.assertIn("no picture of it", out)
        self.hub.comment(n, "![mine](https://github.com/user-attachments/assets/1)", who="NONE")
        self.assertEqual(self.run_("check")[0], 0)

    def test_the_reason_is_no_answer_of_the_reporter(self):
        n = self.hub.add(labels=["bug"])
        tr.info(self.t, n, "Which browser?")
        tr.excuse(self.t, n, "the reporter sent none")
        self.assertEqual(self.queued()["answered"], [])


class WhoDidIt(unittest.TestCase):
    MINE, OTHER = "standard:claude/model-a/medium", "deep:codex/model-b/high,tokens=40000"

    def setUp(self):
        self.hub = Hub()
        self.t = tr.Tracker("o/r", api=self.hub)
        self.now = tr.when(NOW) + timedelta(hours=1)

    def test_a_form_nobody_can_read_back_is_refused(self):
        for good in (self.MINE, self.OTHER, "light:opencode/vendor/model-x/low", "deep:cursor/unknown/unknown", "deep:x/m[effort=high]/high"):
            self.assertEqual(tr.by(good), good)
        self.assertEqual(tr.BY.fullmatch("light:opencode/vendor/model-x/low").groups()[2:4], ("vendor/model-x", "low"))
        for bad in ("claude/opus/high", "high:claude/opus/high", "deep:claude", "deep:claude/a b/high", "deep:claude/x/high -->", ""):
            with self.assertRaises(argparse.ArgumentTypeError):
                tr.by(bad)

    def test_first_only_when_the_second_was_worse(self):
        n = self.hub.add()
        for first, second in (("S3", None), ("S2", "S2")):
            with self.assertRaisesRegex(tr.Refused, "--first"):
                tr.apply(self.t, n, "S2", "code", "unreleased", "why", second=second, needs_person="x?", first=first)

    def test_said_on_the_issue_and_counted(self):
        n, bare = self.hub.add(), self.hub.add()
        tr.apply(self.t, n, "S2", "code", "unreleased", "why", second="S2", first="S3", by=self.MINE, second_by=self.OTHER)
        tr.apply(self.t, bare, "S3", "code", "unreleased", "why")
        text = self.hub.comments[n][0]["body"]
        self.assertIn(f"_{self.MINE} · second agent {self.OTHER}_", text)
        self.assertNotIn("_", self.hub.comments[bare][0]["body"].split("-->")[1])
        self.hub.comment(n, '<!-- bug-triage {"kind": "claim", "by": "deep:claude/model-c/high"} -->\nx')
        self.hub.comment(n, '<!-- bug-triage {"kind": "reopened"} -->\nx')
        with mock.patch.object(tr, "readings", return_value=[{"kind": "review", "verdict": "no", "by": self.OTHER}, {"verdict": "ok", "by": self.OTHER}]):
            out = tr.compare(self.t, now=self.now)
        for row in ("triage\tstandard\tclaude/model-a/medium\t1\t1 made worse by the second agent",
                    "triage\tnot recorded\t-\t1\t-",
                    "second opinion\tdeep\tcodex/model-b/high\t1\t1 found worse than the first, 40000 tokens each (1 of 1 said it)",
                    "fix\tdeep\tclaude/model-c/high\t1\t1 reopened",
                    "reading of a fix\tdeep\tcodex/model-b/high\t2\t1 sent back, 40000 tokens each (2 of 2 said it)"):
            self.assertIn(row, out.split("\n"))

    def test_readings_only_from_who_can_write(self):
        mark = '<!-- bug-fix {"kind": "review", "verdict": "%s"} -->'
        said = [{"body": mark % v, "author_association": who, "created_at": NOW} for v, who in (("ok", "OWNER"), ("no", "NONE"))]
        pulls = [{"number": 1, "updated_at": NOW, "head": {"ref": "fix/1-x"}}, {"number": 2, "updated_at": NOW, "head": {"ref": "feat/x"}}]
        self.t.api = lambda m, path, body=None: pulls if "/pulls?" in path else said if "/issues/1/" in path else self.fail(path)
        self.assertEqual([x["verdict"] for x in tr.readings(self.t, "2000-01-01T00:00:00Z")], ["ok"])


class Documents(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        subprocess.run(["git", "init", "-q", d.name], check=True)

    def write(self, *files, text="Returns within 30 days\n"):
        for f in files:
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            (self.root / f).write_text(text)
        subprocess.run(["git", "-C", str(self.root), "add", "-A"], check=True)

    def test_the_ones_the_project_has_in_order(self):
        self.assertEqual(tr.documents(self.root), [])
        self.write("docs/test-book/sprint-9.md", "docs/test-book/sprint-10.md", "docs/test-book/product.md", "docs/adr/0002-b.md",
                   "docs/adr/0001-a.md", ".workflow/DESIGN.md", ".workflow/PRD.md", "docs/test-book/sprint-9.results.json", "README.md")
        self.assertEqual([p for p, _ in tr.documents(self.root)], [
            ".workflow/PRD.md", "docs/adr/0002-b.md", "docs/adr/0001-a.md", ".workflow/DESIGN.md", "docs/test-book/product.md",
            "docs/test-book/sprint-10.md", "docs/test-book/sprint-9.md"])

    def test_what_answers_and_what_does_not(self):
        self.write("docs/test-book/product.md", "docs/test-book/product.results.json")
        self.assertEqual(tr.cited("docs/test-book/product.md:1", self.root), "Returns within 30 days")
        with self.assertRaisesRegex(tr.Refused, "what the app does today"):
            tr.cited("docs/test-book/product.results.json:1", self.root)
        for guess in ("- Assumed: 30 days — because the brief is silent", "Returns: <TBD — needs user input>", "needs a human: returns"):
            self.write(".workflow/PRD.md", text=guess + "\n")
            with self.assertRaisesRegex(tr.Refused, "nobody has confirmed"):
                tr.cited(".workflow/PRD.md:1", self.root)


class TheRule(Base):
    def test_minor_bugs_are_decided(self):
        for s, p in (("S3", "P2"), ("S4", "P3")):
            n = self.hub.add(labels=["bug"])
            self.apply(n, s)
            self.assertEqual(self.hub.names(n), {"bug", f"severity: {s}", f"priority: {p}"})

    def test_serious_bugs_need_a_second_agent_not_a_person(self):
        n = self.hub.add(labels=["bug"])
        with self.assertRaises(tr.Refused):
            self.apply(n, "S1", second=None)
        self.apply(n, "S1")
        self.assertEqual(self.hub.names(n), {"bug", "severity: S1", "priority: P0"})

    def test_the_worse_of_two_severities_stands(self):
        n = self.hub.add(labels=["bug"])
        with self.assertRaises(tr.Refused):
            self.apply(n, "S3", second="S2")
        self.apply(n, "S2", second="S3")
        self.assertIn("severity: S2", self.hub.names(n))

    def test_delicate_bugs_wait_without_a_priority_and_land_in_one_call(self):
        for s in tr.PRIORITY:
            n = self.hub.add(labels=["bug"])
            self.assertIn("waits for a person", self.wait(n, s))
            self.assertEqual(self.hub.names(n), {"bug", f"severity: {s}", tr.CONFIRM})
            self.assertEqual(self.t.own_comment(n)[1]["decide"], "before --> or after?")
            calls = [b["labels"] for m, p, b in self.hub.writes if m == "POST" and p.endswith(f"/{n}/labels")]
            self.assertEqual(len(calls), 1)

    def test_an_unattended_run_cannot_speak_for_a_person(self):
        with mock.patch.dict(os.environ, {"BUG_TRIAGE_UNATTENDED": "1"}):
            with self.assertRaises(tr.Refused):
                tr.said("ok")
        self.assertEqual(tr.said("ok"), "ok")

    def test_a_serious_bug_is_not_put_later_by_one_agent(self):
        n = self.hub.add(labels=["bug"])
        with self.assertRaisesRegex(tr.Refused, "--second-priority"):
            self.apply(n, "S2", priority="P2")
        with self.assertRaisesRegex(tr.Refused, "more urgent"):
            self.apply(n, "S2", priority="P2", second_priority="P1")
        with self.assertRaisesRegex(tr.Refused, "more urgent"):
            self.apply(n, "S2", second_priority="P0")
        self.apply(n, "S2", priority="P2", second_priority="P3")
        self.assertEqual(self.t.priority_of(self.hub.issues[n]), "P2")
        self.apply(self.hub.add(labels=["bug"]), "S2", priority="P0")   # sooner, and a minor one either way: one is enough
        self.apply(self.hub.add(labels=["bug"]), "S3", priority="P3")

    def test_a_waiting_bug_is_not_decided_by_a_second_run(self):
        n = self.hub.add(labels=["bug"])
        self.wait(n, "S2")
        for s in ("S2", "S4"):
            with self.assertRaises(tr.Refused):
                self.apply(n, s)
        self.assertEqual(self.queued(), {"new": [], "answered": [], "confirmed": [], "question": []})

    def test_a_severity_a_person_set_is_kept(self):
        n = self.hub.add(labels=["bug", "severity: S3"])
        with self.assertRaises(tr.Refused):
            self.apply(n, "S4")

    def test_a_duplicate_closes_only_when_a_second_agent_agrees(self):
        a, b, c = (self.hub.add(labels=["bug"]) for _ in range(3))
        self.apply(a, "S3")
        tr.duplicate(self.t, b, a, "same")
        self.assertEqual(self.hub.issues[b]["state"], "open")
        tr.duplicate(self.t, c, a, "same", second_agrees=True)
        self.assertEqual((self.hub.issues[c]["state"], self.hub.issues[c]["state_reason"]), ("closed", "duplicate"))
        with self.assertRaises(tr.Refused):
            tr.duplicate(self.t, b, c, "closed one")

    def test_what_a_duplicate_adds_reaches_the_original(self):
        a, b = (self.hub.add(labels=["bug"]) for _ in range(2))
        tr.duplicate(self.t, b, a, "same", adds="It also happens after a purchase")
        self.assertEqual(self.hub.comments.get(a, []), [])   # only a second agent makes it a duplicate
        tr.duplicate(self.t, b, a, "same", second_agrees=True, adds="It also happens after a purchase")
        self.assertIn("after a purchase", self.hub.comments[a][-1]["body"])

    def test_a_reporter_who_is_not_here_is_asked_by_the_user(self):
        n = self.hub.add("no email", ["bug"])
        tr.info(self.t, n, "which browser?", outside=True)
        self.hub.comments[n][0]["created_at"] = "2026-12-01T00:00:00Z"
        self.assertEqual(tr.tidy(self.t, now=tr.when(NOW)), [])
        self.assertTrue(tr.report(self.t, now=tr.when(NOW)).startswith("## To confirm: waits for you (1)\n- a question to carry"))
        self.hub.comment(n, "Safari")
        self.assertEqual(self.queued()["answered"], [n])

    def test_our_own_screenshot_or_status_is_not_an_answer(self):
        shot, status = "<!-- dev-flow:screenshots 0a1b --> picture", '<!-- dev-flow:status {"pr": 4, "sha": "a"} -->\n**In review**'
        for shot, who, answered in ((shot, "OWNER", False), (shot, "NONE", True), (status, "OWNER", False), (status, "NONE", True),
                                    ("<!-- dev-flow:later 2027-01-21 -->\n⏳ 2027-01-21 — dopo", "OWNER", False)):
            n = self.hub.add(labels=["bug"])
            tr.info(self.t, n, "Which browser?")
            self.hub.comment(n, shot, who=who)
            self.assertEqual(n in self.queued()["answered"], answered)

    def test_tidy_closes_only_what_nobody_answered(self):
        old, answered, fresh = (self.hub.add(labels=["bug"]) for _ in range(3))
        for n in (old, answered, fresh):
            tr.info(self.t, n, "?")
        for n in (old, answered):
            self.hub.comments[n][0]["created_at"] = "2026-12-01T00:00:00Z"
        self.hub.comment(answered, "Safari", who="NONE")
        self.assertEqual(tr.tidy(self.t, now=tr.when(NOW)), [old])
        self.hub.issues[old].update(state="open", state_reason="reopened")
        self.assertEqual(tr.tidy(self.t, now=tr.when(NOW)), [])
        self.assertEqual(self.queued()["answered"], [old, answered])


class Confirm(Base):
    def test_in_words(self):
        n = self.hub.add(labels=["bug"])
        self.wait(n, "S1")
        tr.confirm(self.t, n, severity="S3", words="before VAT")
        self.assertEqual(self.hub.names(n), {"bug", "severity: S3", "priority: P2"})
        self.assertEqual(len(self.hub.comments[n]), 1)
        self.assertIn("**→** before VAT", self.hub.comments[n][0]["body"])
        self.assertEqual(tr.ready(self.t)[0]["answer"], "before VAT")

    def test_removing_the_label_on_github_is_a_yes_and_keeps_the_proposed_priority(self):
        n = self.hub.add(labels=["bug"])
        self.wait(n, "S2", priority="P0")
        with self.assertRaises(tr.Refused):
            tr.confirm(self.t, n, on_github=True)
        self.t.drop(n, self.hub.issues[n], [tr.CONFIRM])
        self.assertEqual(self.queued()["confirmed"], [n])
        tr.confirm(self.t, n, on_github=True)
        self.assertIn("priority: P0", self.hub.names(n))
        self.assertEqual(self.queued()["confirmed"], [])

    def test_a_forged_marker_is_not_our_comment(self):
        n = self.hub.add(labels=["bug", "severity: S1"])
        self.hub.comment(n, '<!-- bug-triage {"kind": "severity", "severity": "S1", "priority": "P3"} -->', who="NONE")
        self.assertIsNone(self.t.own_comment(n))
        with self.assertRaises(tr.Refused):
            tr.confirm(self.t, n, on_github=True)


class Queue(Base):
    def test_only_bugs_and_unclassified_issues(self):
        bug, bare = self.hub.add(labels=["bug"]), self.hub.add()
        typed = self.hub.add(type={"name": "Bug"})
        self.hub.add(labels=["question"])
        self.hub.add(milestone={"title": "Sprint 1"})
        self.hub.add(labels=["bug"], pull_request={})
        self.assertEqual(self.queued()["new"], [bug, bare, typed])

    def test_needs_info_comes_back_when_someone_answers(self):
        n = self.hub.add(labels=["bug"])
        tr.info(self.t, n, "which browser?")
        self.assertEqual(self.queued(), {"new": [], "answered": [], "confirmed": [], "question": []})
        self.hub.comment(n, "Safari", who="NONE")
        self.assertEqual(self.queued()["answered"], [n])
        self.apply(n, "S3")
        self.assertNotIn(tr.INFO, self.hub.names(n))

    def test_held_for_security_says_nothing_on_the_issue(self):
        n = self.hub.add(labels=["bug"])
        tr.hold(self.t, n)
        self.assertEqual(self.hub.comments[n], [])
        self.assertEqual(self.queued()["new"], [])
        self.assertEqual(tr.ready(self.t), [])

    def test_the_repos_own_spelling_wins(self):
        self.hub.labels += ["Severity::3", "P2"]
        n = self.hub.add(labels=["bug"])
        self.apply(n, "S3")
        self.assertEqual(self.hub.names(n), {"bug", "Severity::3", "P2"})


class File(Base):
    def test_one_open_issue_per_key(self):
        self.assertEqual(tr.file(self.t, "Pay fails", "b", "e2e/pay.spec.ts:card"), "#1 created")
        self.assertIn("already open", tr.file(self.t, "Pay fails again", "b", "e2e/pay.spec.ts:card"))
        self.hub.issues[1]["state"] = "closed"
        self.assertEqual(tr.file(self.t, "Pay fails", "b", "e2e/pay.spec.ts:card"), "#2 created")
        self.assertEqual(self.queued()["new"], [2])

    def test_a_failing_check_answers_for_itself(self):
        tr.file(self.t, "Pay fails", "b", "e2e/pay.spec.ts:card")
        tr.info(self.t, 1, "passes here")
        self.assertIn("back in the queue", tr.file(self.t, "Pay fails", "again", "e2e/pay.spec.ts:card"))
        self.assertEqual(self.queued()["answered"], [1])

    def test_three_reports_of_one_bug_end_in_one_issue_and_stay_there(self):
        keys = ("customer-cart-empty", "test-book/cart-3", "live/cart.spec.ts:opens")
        first, tester, live = (int(tr.file(self.t, k, "b", k)[1:].split()[0]) for k in keys)
        self.apply(first, "S3")
        tr.duplicate(self.t, tester, first, "same", second_agrees=True)
        tr.duplicate(self.t, live, first, "same", second_agrees=True)
        for k in keys:   # the next night
            self.assertIn(f"#{first} already open", tr.file(self.t, k, "b", k))
        self.assertEqual(len(self.hub.issues), 3)
        self.hub.fixed(first)   # and it still fails
        self.assertEqual(tr.file(self.t, "x", "b", keys[2]), "#4 created")   # the published version has no fix yet
        self.assertIn(f"#{first} reopened", tr.file(self.t, "x", "b", keys[1]))

    def test_a_fix_that_does_not_work_reopens_the_same_issue(self):
        tr.file(self.t, "Cart", "b", "test-book/cart-3")
        tr.apply(self.t, 1, "S2", "reproduced", {"where": "production", "fixed_in": "abc1234", "published": "v1.0.0:broken", "develop": "abc1234:works"},
                 "why it is\ntwo lines", second="S2")
        self.hub.fixed(1)
        self.assertEqual(tr.blockers(self.t), [])
        self.assertIn("#1 reopened, back to the agents", tr.file(self.t, "Cart", "still empty on def5678", "test-book/cart-3"))
        (row,) = tr.ready(self.t)
        self.assertEqual((row["number"], row["severity"], row["priority"], row["fixed_in_develop"]), (1, "S2", "P1", False))
        self.assertEqual(len(tr.blockers(self.t)), 1)   # and it stops the release again
        self.assertIn("why it is\ntwo lines", self.t.own_comment(1, kind="severity")[0]["body"])
        self.assertIn("still empty on def5678", self.hub.comments[1][-1]["body"])
        self.hub.fixed(1)   # a second fix, and it does not work either: nobody has understood it
        self.assertIn("back to the triage", tr.reopen(self.t, 1, "the same"))
        self.assertEqual((tr.ready(self.t), self.queued()["new"], len(self.hub.issues)), ([], [1], 1))

    def test_one_that_came_back_later_is_a_new_issue(self):
        for case in ("release", "long ago", "not a fix"):
            with self.subTest(case):
                self.setUp()
                tr.file(self.t, "Cart", "b", "test-book/cart-3")
                self.apply(1, "S3")
                self.hub.fixed(1, "2026-10-01T00:00:00Z" if case == "long ago" else None)
                if case == "release":
                    self.hub.released = "2999-01-01T00:00:00Z"
                if case == "not a fix":
                    self.hub.issues[1]["state_reason"] = "not_planned"
                with self.assertRaisesRegex(tr.Refused, "stays closed"):
                    tr.reopen(self.t, 1, "again")
                self.assertEqual(tr.file(self.t, "Cart", "again", "test-book/cart-3"), "#2 created")
                self.assertIn("#1", self.hub.issues[2]["body"])   # it cites the old one

    def test_an_open_one_is_not_reopened(self):
        with self.assertRaisesRegex(tr.Refused, "open already"):
            tr.reopen(self.t, self.hub.add(labels=["bug"]), "x")

    def test_a_duplicate_of_a_duplicate_leads_to_the_one_that_is_open(self):
        a, b, c = (int(tr.file(self.t, k, "b", k)[1:].split()[0]) for k in ("key-a", "key-b", "key-c"))
        tr.duplicate(self.t, c, b, "same", second_agrees=True)
        tr.duplicate(self.t, b, a, "same", second_agrees=True)
        self.assertIn(f"#{a} already open", tr.file(self.t, "x", "b", "key-c"))
        tr.info(self.t, a, "?")
        self.assertIn(f"#{a} was waiting", tr.file(self.t, "x", "seen again", "key-c"))
        self.assertEqual(self.queued()["answered"], [a])

    def test_a_question_leaves_the_queue(self):
        tr.file(self.t, "Why is the discount still valid?", "b", "staff-discount")
        tr.other(self.t, 1, "question")
        self.assertEqual((self.queued()["new"], self.hub.names(1)), ([], {"question"}))
        typed = self.hub.add(type={"name": "Bug"})
        self.assertIn("change it", tr.other(self.t, typed, "question"))

    def test_a_report_with_nothing_wrong_behind_it_does_not_stay_open(self):
        self.hub.labels.append("invalid")
        tr.file(self.t, "The typo is back", "b", "typo")
        tr.other(self.t, 1, "invalid")   # one agent alone closes nothing
        self.assertEqual(self.hub.issues[1]["state"], "open")
        tr.file(self.t, "The other typo is back", "b", "typo-2")
        self.assertIn("closed", tr.other(self.t, 2, "invalid", "the word is right in both versions"))
        self.assertEqual((self.hub.issues[2]["state"], self.hub.issues[2]["state_reason"]), ("closed", "not_planned"))
        self.assertIn("two agents agree", tr.report(self.t, now=tr.when(NOW)))
        self.hub.issues[2].update(state="open", state_reason="reopened")   # the reporter says we were wrong
        self.assertIn(2, self.queued()["new"])

    def test_what_was_judged_is_not_closed_as_nothing(self):
        self.hub.labels.append("invalid")
        for have in ("severity: S1", tr.CONFIRM, tr.ASIDE, tr.DOING):
            n = self.hub.add(labels=("bug", have))
            with self.assertRaisesRegex(tr.Refused, "nobody judged|waits for a person"):
                tr.other(self.t, n, "invalid", "nothing here")
            self.assertEqual(self.hub.issues[n]["state"], "open")

    def test_a_judged_bug_with_no_defect_closes_with_two_agents_and_a_serious_one_with_the_user(self):
        self.hub.labels.append("invalid")
        n = self.hub.add(labels=("bug", "severity: S3", "priority: P2", tr.DOING, tr.PAUSED, tr.AGAIN))
        self.assertIn("closed", tr.other(self.t, n, "invalid", "right on 1a2b3c4", judged=True))
        self.assertEqual((self.hub.issues[n]["state_reason"], self.hub.names(n)), ("not_planned", {"bug", "invalid"}))
        self.hub.issues[n].update(state="open", state_reason="reopened")
        self.assertIn(n, self.queued()["new"])
        for have in ({"severity: S1"}, {"severity: S2"}, {"severity: S4", "kind: security"}):
            n = self.hub.add(labels=("bug", *have))
            with self.assertRaisesRegex(tr.Refused, "only the user"):
                tr.other(self.t, n, "invalid", "right", judged=True)
            self.assertEqual(self.hub.issues[n]["state"], "open")
            tr.other(self.t, n, "invalid", "right", judged=True, user_said="Yes, close it")
            self.assertEqual(self.hub.issues[n]["state"], "closed")
            self.assertIn("Yes, close it", self.hub.comments[n][-1]["body"])

    def test_judged_does_not_open_the_other_doors(self):
        self.hub.labels.append("invalid")
        for have, why in ((("severity: S3", tr.ASIDE), "waits for a person"), (("severity: S3", tr.ASIDE), "waits for a person"), ((), "never judged"),
                          ((tr.DOING,), "being fixed")):
            n = self.hub.add(labels=("bug", *have))
            with self.assertRaisesRegex(tr.Refused, why):
                tr.other(self.t, n, "invalid", "right", judged=True, user_said="yes")
            self.assertEqual(self.hub.issues[n]["state"], "open")

    def test_what_the_user_or_security_has_a_say_in_does_not_close_without_them(self):
        self.hub.labels.append("invalid")
        shut = lambda n, words=None: tr.other(self.t, n, "invalid", "right", judged=True, user_said=words)  # noqa: E731
        place = {"where": "unreleased"}
        decided = int(tr.file(self.t, "Wrong total", "b", "total")[1:].split()[0])
        tr.apply(self.t, decided, "S3", "code", place, "x", needs_person="Before VAT?")
        with self.assertRaisesRegex(tr.Refused, "waits for a person"):
            shut(decided)
        tr.confirm(self.t, decided, words="Before VAT, fix it")
        with self.assertRaisesRegex(tr.Refused, "decided on"):
            shut(decided)
        hole = int(tr.file(self.t, "Open door", "b", "door")[1:].split()[0])
        tr.apply(self.t, hole, "S3", "code", place, "x", kind="security")
        tr.label(self.t, hole, "function", None)   # one agent takes the label off
        with self.assertRaisesRegex(tr.Refused, "security report"):
            shut(hole)
        filed = int(tr.file(self.t, "Open window", "b", "window", security=True, published="none")[1:].split()[0])
        tr.apply(self.t, filed, "S3", "code", place, "x", kind="function")
        with self.assertRaisesRegex(tr.Refused, "security report"):
            shut(filed)
        ready = self.hub.add(labels=("bug", "severity: S3", tr.PUBLISH))
        with self.assertRaisesRegex(tr.Refused, "security report"):
            shut(ready)
        asked = self.hub.add(labels=("bug", "severity: S1", tr.CONFIRM))   # `drop --ask`, then their yes
        for n in (decided, hole, filed, ready, asked):
            shut(n, "yes, close it")
            self.assertEqual((self.hub.issues[n]["state"], self.hub.names(n) & {tr.PUBLISH, tr.CONFIRM}), ("closed", set()))

    def test_a_security_report_is_remembered_and_only_the_user_closes_it(self):
        self.hub.labels.append("invalid")
        n = int(tr.file(self.t, "Open window", "b", "window", security=True, published="none")[1:].split()[0])
        with self.assertRaisesRegex(tr.Refused, "nobody has judged"):
            tr.label(self.t, n, "function", None)
        with self.assertRaisesRegex(tr.Refused, "security report"):
            tr.other(self.t, n, "invalid", "nothing here")
        place = {"where": "unreleased"}
        self.assertIn("light review", tr.apply(self.t, n, "S3", "code", place, "x", kind="function"))
        tr.other(self.t, n, "invalid", "right", judged=True, user_said="yes")
        self.hub.issues[n].update(state="open", state_reason="reopened")
        with self.assertRaisesRegex(tr.Refused, "security report.*leave it in the queue"):
            tr.other(self.t, n, "invalid", "right")
        tr.apply(self.t, n, "S3", "code", place, "x", kind="function")
        with self.assertRaisesRegex(tr.Refused, "security report"):
            tr.other(self.t, n, "invalid", "right", judged=True)

    def test_the_kind_of_an_old_bug_without_our_record_can_still_change(self):
        old = self.hub.add(labels=("bug", "severity: S3", "priority: P2", "kind: security"))
        self.assertIn("data", tr.label(self.t, old, "data", None))

    def test_a_bug_users_still_have_is_not_nothing(self):
        self.hub.labels.append("invalid")
        n = int(tr.file(self.t, "Wrong total", "b", "total")[1:].split()[0])
        tr.apply(self.t, n, "S3", "code", {"where": "production", "fixed_in": "develop"}, "x")
        with self.assertRaisesRegex(tr.Refused, "waits for its release"):
            tr.other(self.t, n, "invalid", "right", judged=True)

    def test_a_request_is_not_closed_as_nothing(self):
        self.hub.labels.append("enhancement")
        n = self.hub.add(labels=("bug",))
        with self.assertRaisesRegex(tr.Refused, "a request"):
            tr.other(self.t, n, "enhancement", "nice idea")
        self.assertEqual(self.hub.issues[n]["state"], "open")

    def test_a_closing_the_tracker_refuses_leaves_the_issue_as_it_was(self):
        self.hub.labels.append("invalid")
        tr.file(self.t, "The typo is back", "b", "typo")
        with mock.patch.object(self.t, "close", side_effect=tr.Refused("no way to a closed status")), self.assertRaises(tr.Refused):
            tr.other(self.t, 1, "invalid", "nothing here")
        self.assertIn(1, self.queued()["new"])

    def test_closing_as_nothing_wants_both_the_second_agent_and_the_reason(self):
        self.assertEqual(tr.main(["other", "1", "--repo", "o/r", "--label", "invalid", "--second-agrees"]), 2)

    def test_a_hole_on_private_code_is_a_normal_issue(self):
        self.hub.private = True
        self.assertEqual(tr.file(self.t, "Hole", "b", "sec/x", security=True), "#1 created")


class Out(Base):
    def test_ready_is_the_agents_lane_worst_first(self):
        a, b, c = (self.hub.add(labels=["bug"]) for _ in range(3))
        self.apply(a, "S4")
        self.wait(b, "S1", where="production")
        self.apply(c, "S3")
        self.assertEqual([x["number"] for x in tr.ready(self.t)], [c, a])
        tr.confirm(self.t, b)
        got = [(x["number"], x["priority"], x["where"]) for x in tr.ready(self.t)]
        self.assertEqual(got[0], (b, "P0", "production"))

    def test_a_delicate_minor_bug_waits_with_its_question(self):
        n = self.hub.add("discount", ["bug"])
        self.apply(n, "S4", needs_person="Does the discount apply before VAT?")
        self.assertIn(tr.CONFIRM, self.hub.names(n))
        self.assertEqual(tr.ready(self.t), [])
        self.assertIn("Does the discount apply before VAT?", tr.report(self.t, now=tr.when(NOW)))
        with self.assertRaises(tr.Refused):
            self.apply(n, "S4")
        self.t.drop(n, self.hub.issues[n], [tr.CONFIRM])
        self.assertEqual(self.queued()["confirmed"], [n])

    def test_report_leads_with_what_waits(self):
        a, b, c = self.hub.add("minor", ["bug"]), self.hub.add("payments down", ["bug"]), self.hub.add("old", ["bug"])
        self.apply(a, "S3")
        self.wait(b, "S1")
        tr.duplicate(self.t, c, a, "same", second_agrees=True)
        out = tr.report(self.t, now=datetime(2026, 12, 28, 8, tzinfo=timezone.utc))
        self.assertTrue(out.startswith("## To confirm: waits for you (1)\n- S1 · P0 — #2 payments down"))
        self.assertIn("## Decided in the last 24 hours (1)", out)
        self.assertIn("#3 old — duplicate of #1", out)

    def test_an_email_never_reaches_the_issue(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.md"
            f.write_text("seen by mario.rossi@mail.it")
            with self.assertRaises(tr.Refused):
                tr.text_of(f)
            f.write_text("the demo account ada@example.com, or q@shop.test")   # reserved: nobody's
            self.assertIn("ada@", tr.text_of(f))
            for real in ("a@example.com.evil.org", "a@myexample.com", "a@example.it"):
                f.write_text(real)
                with self.assertRaises(tr.Refused):
                    tr.text_of(f)


class Security(Base):
    """Public code: the hole lives in the owner's private repository, and every command finds it there."""

    def setUp(self):
        super().setUp()
        self.hub.vault = Hub(private=True)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for k in ("GITHUB_ACTIONS", "BUG_SECURITY_REPO"):
            os.environ.pop(k, None)

    def hole(self, key="e2e/receipt"):
        return tr.file(self.t, "Anyone reads a receipt", "steps", key, security=True).split()[0]

    def test_from_report_to_the_lane_with_nothing_in_public(self):
        n = self.hole()
        self.assertEqual((n, self.hub.issues), ("sec:1", {}))
        self.assertIn("already open", tr.file(self.t, "again", "b", "e2e/receipt", security=True))
        v = tr.vault_of(self.t)
        self.assertEqual([i["number"] for i in tr.queue(v)["new"]], [n])
        tr.apply(v, n, "S1", "reproduced", "production", "why", second="S1")
        (row,) = tr.ready(v)
        self.assertEqual((row["number"], row["private"], row["link"]),
                         (n, True, "https://github.com/o/security-reports/issues/1"))
        for said in (str(row), tr.private_report(self.t, now=tr.when(NOW)), "\n".join(tr.blockers(v))):
            self.assertIn("sec:1", said)
            self.assertNotIn("receipt", said)   # the lists may end up in public
        self.assertEqual(self.hub.writes, [])

    def test_one_project_does_not_see_anothers(self):
        self.hole()
        self.hub.vault.add("other project", ["bug"], body="<!-- bug-report o/r2|x -->\nb")
        v = tr.vault_of(self.t)
        self.assertEqual([i["number"] for i in v.open_issues()], ["sec:1"])
        with self.assertRaises(tr.Refused):
            v.any_issue("sec:2")

    def test_a_vault_that_is_missing_or_public_is_said_and_never_written(self):
        self.hub.vault.private = False
        with self.assertRaisesRegex(tr.Refused, "is PUBLIC"):
            self.hole()
        self.hub.vault = None
        with self.assertRaisesRegex(tr.Refused, "github.com/new"):
            self.hole()
        self.assertTrue(tr.private_report(self.t).startswith("# Security\n\nNOT CHECKED"))
        self.assertEqual(self.hub.writes, [])

    def test_not_from_a_public_log(self):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), self.assertRaisesRegex(tr.Refused, "log"):
            self.hole()

    def test_a_hole_no_user_has_is_a_normal_issue(self):
        self.assertEqual(tr.file(self.t, "Hole", "b", "sec/x", security=True, published="v1.0.0:works"), "#1 created")
        self.assertEqual(tr.file(self.t, "Hole", "b", "sec/y", security=True, published="v1.0.0:broken"), "sec:1 created")
        with self.assertRaises(tr.Refused):
            tr.file(self.t, "Hole", "b", "sec/z", security=True, published="no")

    def test_a_release_waits_for_it_and_the_command_lines_find_it(self):
        import contextlib
        import io
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(tr, "tracker", return_value=self.t), mock.patch.object(tr, "gh_api", self.hub), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            go = lambda *a: tr.main([*a, "--repo", "o/r"])  # noqa: E731
            self.assertEqual(go("blockers"), 0)
            self.hole()
            self.assertEqual(go("blockers"), 3)
            self.assertEqual(go("queue"), 0)
            self.assertEqual(go("shipped", "sec:1", "--commit", "fee1dead"), 2)
            self.hub.main = {"fee1dead"}
            self.assertEqual(go("shipped", "sec:1", "--commit", "fee1dead"), 0)   # the commit is looked for in the code
            self.assertEqual(go("duplicate", "1", "--of", "sec:1", "--text-file", "x"), 2)
            self.hub.vault = None
            out.truncate(0)
            self.assertEqual(go("blockers"), 4)   # not checked is not a yes, and is not a bug either
            self.assertIn("among those that can be read\nsecurity reports — not checked: no private place", out.getvalue())
            self.hub.add("new", ["bug"])
            self.assertEqual(go("blockers"), 3)   # a bug that can be seen wins
            self.assertIn("security reports — not checked", out.getvalue().split("not triaged")[1])
            self.assertEqual(go("ready"), 0)
        self.assertNotIn("receipt", out.getvalue() + err.getvalue())
        self.assertIn("NOT CHECKED", err.getvalue())


class Labels(Base):
    """What kind of bug, which part of the app, and that somebody is on it."""

    def test_one_kind_and_one_area_whatever_the_issue_said(self):
        self.hub.labels += ["area/Sign in", "kind/bug"]
        n = self.hub.add(labels=["bug", "kind: interface", "kind/bug", "area: x"])
        self.apply(n, "S3", kind="data", area="sign in")
        self.assertEqual({x for x in self.hub.names(n) if x[:4] in ("kind", "area")}, {"kind: data", "kind/bug", "area/Sign in"})
        self.assertIn("· data · sign-in", self.hub.comments[n][0]["body"])
        (row,) = tr.ready(self.t)
        self.assertEqual((row["kind"], row["area"]), ("data", "sign-in"))

    def test_a_new_area_is_asked_for(self):
        self.hub.labels.append("area: cart")
        n = self.hub.add(labels=["bug"])
        with self.assertRaisesRegex(tr.Refused, "cart"):
            self.apply(n, "S3", kind="data", area="basket")
        self.assertEqual(self.hub.names(n), {"bug"})   # refused before writing anything
        self.apply(n, "S3", kind="data", area="Checkout", new_area=True)
        self.assertIn("area: checkout", self.hub.names(n))
        with self.assertRaises(tr.Refused):
            tr.label(self.t, n, None, "a, b", True)

    def test_the_list_of_the_project_is_closed(self):
        self.hub.labels += ["area/Cart", "area: basket"]
        t = tr.Tracker("o/r", {"scrum": {"areas": {"cart": "the cart and discount codes", "checkout": "paying"}}}, api=self.hub)
        self.assertEqual(t.areas(), {"cart": "area/Cart", "checkout": "area: checkout"})
        n = self.hub.add(labels=["bug"])
        with self.assertRaisesRegex(tr.Refused, "discount codes"):
            tr.label(t, n, None, "basket", True)   # not even with --new-area
        tr.label(t, n, None, "checkout")
        self.assertEqual(self.hub.names(n), {"bug", "area: checkout"})

    def test_the_groups_of_a_sprint_are_not_areas(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(tr.mixed(self.t, root), "")
            (root / ".workflow").mkdir()
            (root / ".workflow/tasks.md").write_text("## Setup\n## Epic: Scegliere, comprare (US-1)\n## Non-goals\n", encoding="utf-8")
            self.hub.labels += ["area: scegliere comprare", "area: cart", "area: non-goals"]
            t = tr.Tracker("o/r", api=self.hub)
            self.assertEqual(tr.epics_as_areas(t, root), ["area: scegliere comprare"])
            self.assertIn("--rename-labels", tr.mixed(t, root))
            n = self.hub.add(labels=["bug"])
            with mock.patch.object(tr, "tracker", return_value=t), mock.patch.object(tr, "gh_api", self.hub):
                self.assertEqual(tr.main(["label", str(n), "--repo", "o/r", "--root", d, "--area", "cart"]), 2)
            self.assertEqual(self.hub.names(n), {"bug"})
            self.hub.labels.append("epic: setup")
            self.assertEqual(tr.mixed(tr.Tracker("o/r", api=self.hub), root), "")

    def test_a_hole_is_never_named_in_public(self):
        n = self.hub.add(labels=["bug"])
        with self.assertRaisesRegex(tr.Refused, "file --security"):
            self.apply(n, "S1", kind="security", where="production")
        self.assertEqual((self.hub.names(n), self.hub.comments[n]), ({"bug"}, []))
        with self.assertRaises(tr.Refused):
            tr.label(self.t, n, "security", None)
        self.assertIn("light review", self.apply(n, "S1", kind="security"))   # no user has it
        self.hub.private = True
        m = self.hub.add(labels=["bug"], body="<!-- bug-report audit/idor -->\nb")
        self.assertNotIn("light review", self.apply(m, "S1", kind="security", where="production"))

    def test_a_repository_that_was_opened_later(self):
        self.hub.private = True
        n = self.hub.add("Anyone reads a receipt", ["bug"])
        self.apply(n, "S1", kind="security", where="production")
        self.assertEqual(tr.exposed(self.t), "")
        self.hub.private = False
        self.assertIn(f"- #{n}\n", tr.exposed(self.t))
        self.assertNotIn("receipt", tr.exposed(self.t))

    def test_no_answer_counts_as_public(self):
        for got in (RuntimeError("HTTP 500"), {}, None, {"private": None}):
            api = mock.Mock(side_effect=got) if isinstance(got, Exception) else mock.Mock(return_value=got)
            self.assertTrue(tr.code_is_public(tr.Tracker("o/r", api=api)), got)
        self.hub.private = True
        self.assertFalse(tr.code_is_public(self.t))

    def test_a_private_hole_keeps_its_area_out_of_the_lists(self):
        self.hub.vault = Hub(private=True, labels=("bug", "area: other-project"))
        self.hub.labels.append("area: orders")
        with mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_ACTIONS", None)
            n = tr.file(self.t, "Hole", "b", "sec/x", security=True).split()[0]
            v = tr.vault_of(self.t)
            self.assertEqual(set(v.areas()), {"orders"})
            tr.apply(v, n, "S1", "reproduced", "production", "why", second="S1", kind="security", area="orders")
            self.assertEqual(self.hub.vault.names(1) & {"kind: security", "area: orders"}, {"kind: security", "area: orders"})
            self.assertIsNone(tr.ready(v)[0]["area"])
            self.assertNotIn("orders", tr.report(v, now=tr.when(NOW)))
        self.assertEqual(self.hub.writes, [])

    def test_in_progress_from_the_start_to_any_end(self):
        ends = [lambda n: self.apply(n, "S3"), lambda n: self.wait(n, "S3"), lambda n: tr.info(self.t, n, "?"),
                lambda n: tr.duplicate(self.t, n, 1, "same"), lambda n: tr.other(self.t, n, "question"),
                lambda n: tr.hold(self.t, n), lambda n: tr.stop(self.t, n), lambda n: tr.stop(self.t)]
        self.hub.add(labels=["bug"])
        for end in ends:
            n = self.hub.add(labels=["bug"])
            tr.start(self.t, n, tr.when(NOW))
            self.assertIn(tr.BUSY, self.hub.names(n))
            end(n)
            self.assertNotIn(tr.BUSY, self.hub.names(n))

    def test_a_run_that_died(self):
        n = self.hub.add()   # no label at all: it must stay in the queue once it has ours
        now, later = tr.when(NOW), tr.when("2026-12-28T06:00:00Z")
        tr.start(self.t, n, now)
        self.assertEqual(self.queued()["new"], [n])
        self.assertIn("## Being examined (1)", tr.report(self.t, now=now))
        self.assertEqual(tr.stop(self.t, dead_only=True, now=now), [])
        with self.assertRaisesRegex(tr.Refused, "another run"):
            tr.start(self.t, n, now)
        self.assertIn("a run began it and stopped", tr.report(self.t, now=later))
        tr.start(self.t, n, later)
        self.assertEqual(tr.stop(self.t, dead_only=True, now=later), [n])   # the fake never moves updated_at
        self.assertEqual(self.hub.names(n), {tr.QUEUED})   # nobody examines it, and it still waits
        self.assertEqual(self.queued()["new"], [n])

    def test_what_waits_says_it(self):
        bare, bug, done, feature = self.hub.add(), self.hub.add(labels=["bug"]), self.hub.add(labels=["bug"]), self.hub.add(labels=["idea"])
        self.apply(done, "S3", kind="data")
        self.hub.issues[done]["labels"].append({"name": tr.QUEUED})   # left there by hand
        self.assertEqual(tr.mark(self.t), 2)
        self.assertEqual([tr.QUEUED in self.hub.names(n) for n in (bare, bug, done, feature)], [True, True, False, False])
        self.assertEqual(self.queued()["new"], [bare, bug])   # the label is not a decision
        tr.start(self.t, bug, tr.when(NOW))
        self.assertNotIn(tr.QUEUED, self.hub.names(bug))
        self.apply(bare, "S4", kind="interface")
        self.assertNotIn(tr.QUEUED, self.hub.names(bare))

    def test_nothing_is_left_without_an_outcome(self):
        left = lambda: {i["number"]: why for i, why in tr.no_outcome(self.t)}  # noqa: E731
        new, idea, asked, twin, old, mine = (self.hub.add(labels=x) for x in (["bug"], ["idea"], ["bug"], ["bug"], ["bug"], ["bug"]))
        self.hub.add(milestone={"title": "1.2"})   # planned work, not a report
        self.hub.add(type={"name": "Task"})
        hand = self.hub.add(labels=["bug", "severity: S2", "priority: P1", "kind: data"])
        tr.info(self.t, asked, "which browser?")
        tr.duplicate(self.t, twin, new, "same page")
        self.apply(old, "S3")
        self.wait(mine, "S3", kind="data")
        self.assertEqual(sorted(left()), [new, twin, old, hand])
        self.assertIn("by hand", left()[hand])
        self.assertIn("never judged", left()[new])
        self.assertIn("second agent", left()[twin])
        self.assertIn("--kind", left()[old])
        tr.start(self.t, new, tr.when(NOW))
        self.assertIn("examined", left()[new])
        self.apply(new, "S3", kind="data")
        tr.label(self.t, old, "data", None)
        tr.duplicate(self.t, twin, new, "same page", second_agrees=True)
        tr.confirm(self.t, hand, words="yes, that bad")
        self.assertEqual(left(), {})

    def test_two_reports_opened_together(self):
        tr.file(self.t, "one", "body", "e2e/pay.spec.ts:card")
        listed = self.hub.issues.pop(1)
        first = tr.Tracker.open_issues
        self.hub.issues[1] = listed
        with mock.patch.object(tr.Tracker, "open_issues", lambda t: [i for i in first(t) if i["number"] != 1]):   # the list is late
            said = tr.file(self.t, "two", "body", "e2e/pay.spec.ts:card")
        self.assertIn("#1 already open", said)
        self.assertEqual((self.hub.issues[1]["state"], self.hub.issues[2]["state"]), ("open", "closed"))
        self.assertIn("duplicate", self.hub.names(2))
        self.assertIn("#3 created", tr.file(self.t, "three", "body", "e2e/pay.spec.ts:cash"))

    def test_a_key_with_spaces_is_told_how(self):
        with self.assertRaisesRegex(tr.Refused, "--key e2e/pay:the-card$"):
            tr.file(self.t, "t", "body", "e2e/pay:the card")

    @mock.patch.object(tr, "nobody_retries", lambda: False)   # CI runs this too
    def test_the_issue_opens_with_where_it_comes_from(self):
        tr.file(self.t, "Pay fails", "Steps", "e2e/pay", origin="nightly  test,\n`e2e/pay`")
        self.assertIn("-->\n**Where it comes from:** nightly test, `e2e/pay`\n\nSteps", self.hub.issues[1]["body"])
        self.assertEqual(tr.key_of(self.hub.issues[1]), "e2e/pay")
        self.t.italian = True
        tr.file(self.t, "Pay fails", "Steps", "e2e/pay-2", origin="un cliente")
        self.assertIn("**Da dove arriva:** un cliente\n", self.hub.issues[2]["body"])
        for bad in ("", " ", "x" * 201, "the customer mario@rossi.it"):
            with self.assertRaisesRegex(tr.Refused, "--from"):
                tr.file(self.t, "Other", "b", "e2e/other", origin=bad)
        self.assertEqual(len(self.hub.issues), 2)

    def test_no_report_is_lost_for_a_missing_origin(self):
        env = lambda **kw: mock.patch.dict(os.environ, kw)  # noqa: E731
        for k, nobody in enumerate(({"BUG_TRIAGE_UNATTENDED": "1"}, {"CI": "true"}, {"GITHUB_ACTIONS": "true"}), 1):
            with env(**nobody):
                self.assertEqual(tr.file(self.t, "Pay fails", "Steps", f"e2e/pay-{k}", origin=""), f"#{k} created")
            self.assertIn("**Where it comes from:** not said\n\nSteps", self.hub.issues[k]["body"])
        with env(BUG_TRIAGE_UNATTENDED="1"):
            tr.file(self.t, "Pay fails", "Steps", "e2e/mail", origin="mario@rossi.it " + "x" * 200)
            tr.file(self.t, "Pay fails", "Steps", "e2e/long", origin="y" * 300)
        self.assertNotIn("mario", self.hub.issues[4]["body"])
        self.assertIn("y" * 199 + "…\n\nSteps", self.hub.issues[5]["body"])
        self.assertIn("already open", tr.file(self.t, "Pay fails", "Again", "e2e/pay-1", origin=""))   # an old caller, somebody there
        self.hub.issues[2]["labels"].append({"name": tr.INFO})
        self.assertIn("back in the queue", tr.file(self.t, "Pay fails", "Again", "e2e/pay-2", origin=""))

    def test_the_language_is_the_projects_first_one(self):
        for locales, italian in ((["it", "en"], True), (["en", "it"], False), ("it-IT", True), (None, False)):
            self.assertIs(tr.Tracker("o/r", {"stack": {"locales": locales}}).italian, italian)
        self.assertFalse(tr.Tracker("o/r").italian)

    @mock.patch.object(tr, "nobody_retries", lambda: False)
    def test_the_command_line_wants_the_origin(self):
        import contextlib
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as d, mock.patch.object(tr, "tracker", return_value=self.t):
            body, err = Path(d) / "b.md", io.StringIO()
            body.write_text("Steps")
            go = ["file", "--repo", "o/r", "--root", d, "--title", "Pay fails", "--body-file", str(body), "--key", "e2e/pay"]
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(tr.main(go), 2)
                self.assertFalse(self.hub.issues)
                self.assertEqual(tr.main([*go, "--from", "found while working on #177", "--no-picture", "nothing to see: a wrong total"]), 0)
            self.assertIn("--from is missing", err.getvalue())
            self.assertIn("NOT FILED YET", err.getvalue())
            self.assertIn("found while working on #177", self.hub.issues[1]["body"])

    def test_the_report_names_the_answered_questions(self):
        n = self.hub.add(labels=["question"])
        with mock.patch.object(tr, "cited", return_value="Within 30 days"):
            tr.answer(self.t, n, "yes", "PRD.md:3", Path("."))
        self.assertIn(f"#{n} t — answered from PRD.md:3", tr.report(self.t, now=tr.when(NOW)))

    def test_the_report_says_where_they_are(self):
        for kind, area in (("data", "cart"), ("function", "cart"), ("data", None)):
            self.apply(self.hub.add(labels=["bug"]), "S3", kind=kind, area=area, new_area=True)
        self.hub.issues[1].update(state="closed", closed_at="2026-12-10T00:00:00Z")
        self.hub.add(labels=["area: cart", "risk: high", "type: page"])   # planned work
        out = tr.report(self.t, now=tr.when(NOW))
        self.assertIn("- kind: data 2 · function 1\n- area: cart 2", out)

    def test_the_command_line_wants_the_kind(self):
        import contextlib
        import io
        n, err = self.hub.add(labels=["bug"]), io.StringIO()
        with mock.patch.object(tr, "tracker", return_value=self.t), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                tr.main(["apply", str(n), "--repo", "o/r", "--severity", "S3", "--evidence", "code", "--where", "production",
                         "--text-file", "x"])
            self.assertIn("--kind", err.getvalue())
            self.assertEqual(tr.main(["start", str(n), "--repo", "o/r"]), 0)
            self.assertEqual(tr.main(["label", str(n), "--repo", "o/r", "--kind", "data"]), 0)
            self.assertEqual(tr.main(["stop", str(n), "--repo", "o/r"]), 0)
        self.assertEqual(self.hub.names(n), {"bug", "kind: data", tr.QUEUED})


class Coming(Base):
    """The same bug as a closed one, whose fix is merged and not published."""

    def test_nobody_fixes_it_twice_and_the_reporter_hears_when_it_is_out(self):
        n = self.hub.add(labels=["bug"])
        for bad in ({"release": "1.0.2"}, {"release": "1.0.2", "tell": "out", "fixed_by": None}, {"release": "soon", "tell": "x"},
                    {"release": "1.0.2", "tell": "x", "where": "unreleased"}, {"release": "1.0.2", "tell": "write a@b.it"}):
            kw = {"where": "production", "fixed_by": "abc1234", "tell": None, **bad}
            with self.assertRaises(tr.Refused, msg=bad):
                tr.placed(kw["where"], None, None, kw["fixed_by"], None, kw["release"], kw["tell"])
        place = tr.placed("production", None, None, "abc1234", None, "1.0.2", "Corretto nella 1.0.2.")
        self.apply(n, "S2", where=place)
        self.assertEqual((tr.ready(self.t), tr.blockers(self.t)), ([], []))
        self.assertIn(f"waits for the release (1)\n- S2 · P1 — #{n} t — in 1.0.2", tr.report(self.t, now=tr.when(NOW)))
        self.hub.main = {"abc1234"}
        real, self.t.api = self.hub, lambda m, path, body=None: self.missing(m, path, body)
        self.published = set()
        self.assertEqual(tr.sweep(self.t, "main"), [])   # merged into main is not published
        self.published = {"v1.0.2"}
        self.assertIn("closed", tr.sweep(self.t, None)[0])
        self.assertTrue(real.comments[n][-1]["body"].endswith("Corretto nella 1.0.2."))
        self.assertEqual(real.issues[n]["state"], "closed")

    def missing(self, method, path, body):
        if "/compare/" in path and path.split("...")[1] not in self.published:
            raise RuntimeError("gh api: HTTP 404")
        return self.hub(method, path, body)

    def test_with_git_flow_also_when_develop_does_not_have_it_yet(self):
        flow = {"main": "main", "develop": "develop"}
        got = tr.placed(None, "v1.0.1:broken", "1a2b3c4:broken", "abc1234", flow, "1.0.2", "x")
        self.assertEqual((got["where"], got["fixed_in"], got["release"]), ("production", "abc1234", "1.0.2"))
        with self.assertRaises(tr.Refused):
            tr.placed(None, "v1.0.1:works", "1a2b3c4:broken", "abc1234", flow, "1.0.2", "x")


class Questions(Base):
    """A question has an owner: the agent, from what is written; the user once, when nothing is."""

    def setUp(self):
        import subprocess
        import tempfile
        super().setUp()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        (self.root / "PRD.md").write_text("# Rules\n\nA discount is fixed when the order is paid.\nAsk a@b.it\n")
        (self.root / ".env").write_text("KEY=secret\n")
        subprocess.run("git init -q . && git add PRD.md", shell=True, cwd=d.name, check=True)

    def test_answered_with_the_line_and_closed(self):
        n = self.hub.add(labels=["bug"])
        self.assertIn("Now `answer` it", tr.other(self.t, n, "question"))
        self.assertEqual(self.queued()["question"], [n])
        self.assertEqual(tr.blockers(self.t), [])   # a question stops no release
        tr.answer(self.t, n, "The price at payment.", "PRD.md:3", self.root)
        self.assertIn("> A discount is fixed when the order is paid.\n\n`PRD.md:3`", self.hub.comments[n][-1]["body"])
        self.assertEqual((self.hub.issues[n]["state"], self.hub.issues[n]["state_reason"]), ("closed", "completed"))
        self.hub.issues[n].update(state="open", state_reason="reopened")
        with self.assertRaisesRegex(tr.Refused, "reopened"):
            tr.answer(self.t, n, "Again.", "PRD.md:3", self.root)

    def test_only_what_the_repository_says_counts(self):
        n = self.hub.add(labels=["question"])
        for source in (".env:1", "PRD.md:2", "PRD.md:4", "PRD.md:0", "PRD.md:99", "PRD.md", "../x:1", "none.md:1"):
            with self.assertRaises(tr.Refused, msg=source):
                tr.answer(self.t, n, "x", source, self.root)
        self.assertEqual((self.hub.comments[n], self.hub.issues[n]["state"]), ([], "open"))

    def test_the_criteria_of_an_issue_of_the_project(self):
        story = self.hub.add(body="## Acceptance criteria\n- The discount is fixed\n  at payment.", author_association="OWNER")
        outside = self.hub.add(body="The discount never expires at all.")
        n = self.hub.add(labels=["question"], body="The discount never expires at all.", author_association="OWNER")
        go = lambda s, q: tr.answer(self.t, n, "At payment.", s, self.root, quote=q)  # noqa: E731
        for s, q in ((f"#{outside}", "The discount never expires"), (f"#{n}", "The discount never expires"),
                     (f"#{story}", "The discount is fixed at the cart"), (f"#{story}", "discount"), ("PRD.md:3", "A discount is fixed")):
            with self.assertRaises(tr.Refused, msg=(s, q)):
                go(s, q)
        self.assertEqual(self.hub.comments[n], [])
        go(f"#{story}", "The discount is fixed at payment.")
        self.assertTrue(self.hub.comments[n][-1]["body"].endswith(f"> The discount is fixed at payment.\n\n#{story}"))

    def test_a_test_decides_nothing(self):
        n = self.hub.add(labels=["question"])
        for path in ("e2e/pay.spec.ts:3", "tests/pay.py:1", "lib/pay.test.ts:9", "a/test_pay.py:2"):
            with self.assertRaisesRegex(tr.Refused, "--ask"):
                tr.answer(self.t, n, "x", path, self.root)

    def test_a_rule_that_must_not_be_public(self):
        n = self.hub.add(labels=["question"])
        go = lambda: tr.answer(self.t, n, "It follows a rule of the shop.", "private", self.root)  # noqa: E731
        with mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_ACTIONS", None)
            self.hub.private = True
            with self.assertRaisesRegex(tr.Refused, "cite the PRD"):
                go()
            self.hub.private = False
            vault = Hub(private=True)

            def empty(m, path, body=None):
                if "/contents/" in path:
                    raise RuntimeError("HTTP 404")
                return vault(m, path, body)
            self.hub.vault = empty
            with self.assertRaisesRegex(tr.Refused, "rules/r.md"):
                go()
            self.hub.vault = lambda m, path, body=None: {} if path.endswith("/contents/rules/r.md") else vault(m, path, body)
            go()
        self.assertTrue(self.hub.comments[n][-1]["body"].endswith("\nIt follows a rule of the shop."))

    def test_the_user_is_asked_once(self):
        n = self.hub.add(labels=["question"])
        ask = lambda: tr.answer(self.t, n, None, None, self.root, ask="At payment or at the cart? I would say payment")  # noqa: E731
        ask()
        with self.assertRaisesRegex(tr.Refused, "already"):
            ask()
        with self.assertRaisesRegex(tr.Refused, "waits for the user"):
            tr.answer(self.t, n, "x", "PRD.md:3", self.root)
        self.assertIn(f"a question — #{n} t — At payment or at the cart?", tr.report(self.t, now=tr.when(NOW)))
        self.assertEqual(tr.blockers(self.t), [])
        tr.answer(self.t, n, "At payment.", "PRD.md:3", self.root, words="payment")
        self.assertEqual((self.hub.issues[n]["state"], self.hub.names(n)), ("closed", {"question"}))

    def test_a_question_that_was_a_bug(self):
        n = self.hub.add(labels=["question"])
        self.apply(n, "S3", kind="function")
        self.assertNotIn("question", self.hub.names(n))
        with self.assertRaises(tr.Refused):
            tr.answer(self.t, n, "x", "PRD.md:3", self.root)

    def test_what_waits_for_whom_and_for_how_long(self):
        kinds = {k: self.hub.add(k, ["bug"]) for k in ("ready", "asked", "taken", "same", "new", "user", "released")}
        self.apply(kinds["ready"], "S3")
        tr.info(self.t, kinds["asked"], "?")
        self.apply(kinds["taken"], "S2")
        self.hub.issues[kinds["taken"]]["labels"].append({"name": tr.DOING})
        tr.duplicate(self.t, kinds["same"], kinds["ready"], "same")
        self.wait(kinds["user"], "S3")
        self.apply(kinds["released"], "S3", where={"where": "production", "fixed_in": "abc1234"})
        out = tr.report(self.t, now=tr.when("2027-01-02T03:00:00Z"))
        for head, title in (("Decided earlier: waits for an agent", "ready"), ("Waits for the reporter", "asked"),
                            ("Being fixed", "taken"), ("wait for a second agent", "same"), ("waits for the triage", "new"),
                            ("waits for you", "user"), ("waits for the release", "released")):
            part = next(p for p in out.split("\n\n") if head in p)
            self.assertIn(f"#{kinds[title]} {title}", part)
            self.assertIn("(5 days", part)
        self.assertIn("the run on it may have stopped", out)


class NightReview(unittest.TestCase):
    """The report says that the security review ran, and how long it took. Never what it found."""

    def setUp(self):
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root, self.statuses = Path(d.name), {"b" * 40: [], "a" * 40: []}
        (self.root / ".github").mkdir()
        self.job('["triage", "security"]')
        self.t = tr.Tracker("o/r", api=self.api)
        self.now = tr.when(NOW)

    def job(self, jobs):
        (self.root / ".github" / "bug-jobs.json").write_text('{"jobs": %s}' % jobs)

    def api(self, method, path, body=None):
        path = path[len("repos/o/r/"):].split("?")[0]
        if method == "POST":
            self.statuses[path.split("/")[1]].append({**body, "created_at": self.now.strftime("%Y-%m-%dT%H:%M:%SZ")})
        elif path == "commits":
            return [{"sha": x} for x in self.statuses]
        elif path.endswith("/statuses"):
            return self.statuses[path.split("/")[1]]
        else:
            return {"sha": next(x for x in self.statuses if x.startswith(path.split("/")[1]))}

    def ran(self, commit, minutes, hour):
        self.now = self.now.replace(hour=hour)
        return tr.reviewed(self.t, commit, 5, int(self.now.timestamp()) - minutes * 60, self.now)

    def test_when_it_ran_how_long_and_the_time_before(self):
        self.assertIn("no trace", tr.review_lines(self.t, self.root, 24, self.now))
        self.ran("aaaaaaa", 3, 1)
        self.ran("bbbbbbb", 9, 2)
        said = tr.review_lines(self.t, self.root, 24, self.now)
        self.assertIn("5 commits read in 9 min, up to bbbbbbbbb (the time before: 5 commits read in 3 min)", said)
        late = self.now.replace(month=12, day=30)
        self.assertIn("no trace", tr.review_lines(self.t, self.root, 24, late))

    def test_the_day_of_a_night_that_broke_off_is_read_by_the_next(self):
        import subprocess
        def git(*x, when_="2026-01-01T00:00:00Z"):
            return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=a", "-c", "user.email=a@b", *x], check=True, capture_output=True, text=True,
                                  env={**os.environ, "GIT_COMMITTER_DATE": when_}).stdout.strip()
        git("init", "-q")
        shas = []
        for k in range(4):
            git("commit", "-q", "--allow-empty", "-m", str(k), when_=f"2026-01-0{k + 1}T00:00:00Z")
            shas.append(git("rev-parse", "HEAD"))
        self.statuses = {x: [] for x in shas}
        start = lambda job="security": tr.starts_from(self.t, self.root, job)[0]  # noqa: E731
        self.assertEqual(start(), "")                                  # it never finished, and today nothing landed
        self.ran(shas[1], 3, 1)
        self.assertEqual(start(), shas[1])                             # two days were missed: both are read
        self.assertEqual(start("test"), "")                            # the other job has a trace of its own
        self.ran(shas[3], 3, 2)
        self.assertEqual(start(), "")
        git("commit", "-q", "--allow-empty", "-m", "today", when_=datetime.now(timezone.utc).isoformat())
        self.statuses[git("rev-parse", "HEAD")] = []
        self.assertEqual((start(), start("test")), (shas[3], shas[3]))  # the first time, the last 24 hours
        self.assertIn("Say it in the report", tr.starts_from(self.t, self.root, "test")[1])

    def test_nothing_is_asked_without_the_job(self):
        self.job('["triage"]')
        self.t.api = None
        self.assertEqual(tr.review_lines(self.t, self.root), "")
        self.assertEqual(tr.review_lines(self.t, self.root / "none"), "")

    def test_the_start_is_a_real_one(self):
        with self.assertRaises(tr.Refused):
            tr.reviewed(self.t, "aaaaaaa", 5, 12, self.now)


FLOW = {"main": "main", "develop": "develop"}


class TwoVersions(Base):
    """git-flow: the published release and develop are both tried, and the two answers decide."""

    def put(self, severity, published, develop, fixed_by=None, **kw):
        n = self.hub.add(f"bug {len(self.hub.issues) + 1}", ["bug"])
        self.apply(n, severity, where=tr.placed(None, published, develop, fixed_by, FLOW), **kw)
        return n

    def test_both_answers_are_needed_and_where_follows(self):
        for args in (("production", None, None), (None, "v1.0.0:broken", None), (None, None, "abc1234:broken"),
                     (None, "v1.0.0", "abc1234:broken"), (None, "v1.0.0:broken", "develop:works"),
                     (None, "v1.0.0:works", "abc1234:works"), (None, "none", "abc1234:works")):
            with self.assertRaises(tr.Refused, msg=args):
                tr.placed(*args, None, FLOW)
        with self.assertRaises(tr.Refused):
            tr.placed(None, "v1.0.0:broken", "abc1234:broken", "def5678", FLOW)
        for published, develop, where in (("v1.0.0:broken", "abc1234:broken", "production"),
                                          ("v1.0.0:broken", "abc1234:works", "production"),
                                          ("v1.0.0:works", "abc1234:broken", "unreleased"),
                                          ("none", "abc1234:broken", "unreleased")):
            self.assertEqual(tr.placed(None, published, develop, None, FLOW)["where"], where)

    def test_without_git_flow_there_is_one_line(self):
        self.assertEqual(tr.placed("production", None, None, None, None), {"where": "production"})
        for args in ((None, None, None, None), ("production", "v1:broken", "abc1234:broken", None)):
            with self.assertRaises(tr.Refused):
                tr.placed(*args, None)

    def test_a_serious_bug_already_fixed_reaches_the_hotfix_with_its_commit(self):
        n = self.put("S1", "v1.0.0:broken", "abc1234:works", "def5678")
        (row,) = tr.ready(self.t)
        self.assertEqual((row["number"], row["where"], row["fixed_in_develop"], row["fixed_by"]), (n, "production", True, "def5678"))
        self.assertIn("v1.0.0 ✗ · develop abc1234 ✓ (def5678)", self.hub.comments[n][0]["body"])
        self.assertEqual(tr.blockers(self.t), [])   # the release carries the fix

    def test_a_minor_one_waits_for_the_release_and_closes_with_it(self):
        n = self.put("S3", "v1.0.0:broken", "abc1234:works")
        self.assertEqual(tr.ready(self.t), [])
        self.assertIn("waits for the release", tr.report(self.t, now=tr.when(NOW)))
        self.assertEqual(tr.sweep(self.t, "main"), [])
        self.hub.main = None
        self.assertIn("left open", tr.sweep(self.t, "main")[0])
        self.hub.main = {"abc1234"}
        self.assertIn("closed", tr.sweep(self.t, "main")[0])
        self.assertEqual((self.hub.issues[n]["state"], self.hub.issues[n]["state_reason"]), ("closed", "completed"))

    def test_a_minor_one_raised_by_a_person_is_for_the_hotfix(self):
        n = self.put("S3", "v1.0.0:broken", "abc1234:works")
        tr.confirm(self.t, n, severity="S2", words="a customer is stuck")
        self.assertEqual([(x["number"], x["fixed_in_develop"]) for x in tr.ready(self.t)], [(n, True)])

    def test_what_stops_a_release(self):
        self.assertEqual(tr.blockers(self.t), [])
        self.put("S3", "v1.0.0:works", "abc1234:broken")
        self.assertEqual(tr.blockers(self.t), [])
        a = self.put("S2", "v1.0.0:works", "abc1234:broken")
        b = self.put("S1", "v1.0.0:broken", "abc1234:broken")
        c = self.put("S4", "none", "abc1234:broken", needs_person="A or B?")
        d, e = self.hub.add("new", ["bug"]), self.hub.add("asked", ["bug"])
        tr.info(self.t, e, "?")
        self.t.add(a, [self.t.ensure(tr.DOING)])
        rows = tr.blockers(self.t)
        self.assertEqual([re.search(r"#(\d+)", x).group(1) for x in rows], [str(x) for x in (a, b, c, e, d)])
        self.assertIn("being fixed", rows[0])
        self.assertIn("hotfix and back-merge first", rows[1])

    def test_a_hotfixed_bug_closes_only_when_it_is_published(self):
        n = self.put("S1", "v1.0.0:broken", "abc1234:broken")
        self.t.add(n, [self.t.ensure(tr.DOING)])
        with self.assertRaises(tr.Refused):
            tr.shipped(self.t, n, "fee1dead", "main")
        self.hub.main = {"fee1dead"}
        tr.shipped(self.t, n, "fee1dead", "main")
        self.assertEqual(self.hub.issues[n]["state"], "closed")
        self.assertNotIn(tr.DOING, self.hub.names(n))

    def test_the_command_reads_the_projects_branches(self):
        import contextlib
        import io
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "t.md").write_text("why")
            n = self.hub.add(labels=["bug"])
            call = ["apply", str(n), "--repo", "o/r", "--root", d, "--severity", "S3", "--kind", "data", "--evidence", "code",
                    "--text-file", str(root / "t.md")]
            with mock.patch.object(tr, "tracker", return_value=self.t), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                (root / ".github" / "git-flow").mkdir(parents=True)
                (root / ".github" / "git-flow" / "config.json").write_text(json.dumps({"main": "stable"}))
                self.assertEqual(tr.flow_of(root), {"main": "stable", "develop": "develop"})
                self.assertEqual(tr.main(call + ["--where", "production"]), 2)
                self.hub.private = True   # private code: no other place to look at
                self.assertEqual(tr.main(call + ["--published", "v1:works", "--develop", "abc1234:broken"]), 2)   # another branch
                self.hub.main.add("abc1234")
                self.assertEqual(tr.main(["check", "--repo", "o/r", "--root", d]), 3)
                self.assertEqual(tr.main(call + ["--published", "v1:works", "--develop", "abc1234:broken"]), 0)
                self.assertEqual(tr.main(["blockers", "--repo", "o/r", "--root", d]), 0)
                self.hub.add("new", ["bug"])
                self.assertEqual(tr.main(["blockers", "--repo", "o/r", "--root", d]), 3)


if __name__ == "__main__":
    unittest.main()
