"""Tests for triage.py against an in-memory GitHub: the rules that must hold when nobody is watching."""
from __future__ import annotations

import os
import re
import sys
import unittest
from datetime import datetime, timezone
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

    def test_a_waiting_bug_is_not_decided_by_a_second_run(self):
        n = self.hub.add(labels=["bug"])
        self.wait(n, "S2")
        for s in ("S2", "S4"):
            with self.assertRaises(tr.Refused):
                self.apply(n, s)
        self.assertEqual(self.queued(), {"new": [], "answered": [], "confirmed": []})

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
        self.assertEqual(self.queued(), {"new": [], "answered": [], "confirmed": []})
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
        self.hub.issues[first]["state"] = "closed"   # fixed, and it fails again: it came back
        self.assertEqual(tr.file(self.t, "x", "b", keys[1]), "#4 created")
        self.assertIn("#4 already open", tr.file(self.t, "x", "b", keys[1]))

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
        self.assertTrue(out.startswith("## To confirm (1)\n- S1 · P0 — #2 payments down"))
        self.assertIn("## Decided in the last 24 hours (1)", out)
        self.assertIn("#3 old — duplicate of #1", out)

    def test_an_email_never_reaches_the_issue(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.md"
            f.write_text("seen by mario.rossi@example.com")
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
            self.assertEqual(go("blockers"), 3)   # not checked is not a yes
            self.assertEqual(go("ready"), 0)
        self.assertNotIn("receipt", out.getvalue() + err.getvalue())
        self.assertIn("NOT CHECKED", err.getvalue())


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
        self.assertIn("out with the next release", tr.report(self.t, now=tr.when(NOW)))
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
            call = ["apply", str(n), "--repo", "o/r", "--root", d, "--severity", "S3", "--evidence", "code",
                    "--text-file", str(root / "t.md")]
            with mock.patch.object(tr, "tracker", return_value=self.t), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                (root / ".github" / "git-flow").mkdir(parents=True)
                (root / ".github" / "git-flow" / "config.json").write_text(json.dumps({"main": "stable"}))
                self.assertEqual(tr.flow_of(root), {"main": "stable", "develop": "develop"})
                self.assertEqual(tr.main(call + ["--where", "production"]), 2)
                self.hub.private = True   # private code: no other place to look at
                self.assertEqual(tr.main(call + ["--published", "v1:works", "--develop", "abc1234:broken"]), 0)
                self.assertEqual(tr.main(["blockers", "--repo", "o/r", "--root", d]), 0)
                self.hub.add("new", ["bug"])
                self.assertEqual(tr.main(["blockers", "--repo", "o/r", "--root", d]), 3)


if __name__ == "__main__":
    unittest.main()
