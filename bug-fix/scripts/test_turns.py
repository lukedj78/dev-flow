"""Tests for turns.py: several fixes at once, on the in-memory GitHub, Jira and Linear of bug-triage's tests."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bug-triage" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fix  # noqa: E402
import triage as tr  # noqa: E402
import turns  # noqa: E402
import test_trackers as fakes  # noqa: E402
import test_triage  # noqa: E402


class Turns:
    def setUp(self):
        env = mock.patch.dict(os.environ, {"JIRA_EMAIL": "a@b.it", "JIRA_API_TOKEN": "t", "LINEAR_API_KEY": "key"})
        env.start()
        self.addCleanup(env.stop)
        for k in ("JIRA_SITE", "BUG_TRIAGE_UNATTENDED"):
            os.environ.pop(k, None)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        (self.root / ".github").mkdir()
        still = mock.patch.object(turns, "quiet", return_value=False)   # the fakes' clock does not move
        self.quiet = still.start()
        self.addCleanup(still.stop)
        self.slots(1)
        self.make()

    def slots(self, n):
        (self.root / turns.CONFIG).write_text(json.dumps({"at_once": n}))

    def bug(self, priority, severity=None, where="unreleased"):
        severity = severity or "S" + str(int(priority[1]) + 1)
        n = self.file()
        tr.apply(self.t, n, severity, "reproduced", where, "why", priority=priority,
                 second=severity if severity in tr.SERIOUS else None)
        return n

    def claim(self, n, by=None):
        return fix.claim(self.t, n, [self.t], self.root, by=by)

    def test_who_fixes_it_is_on_the_claim(self):
        n = self.bug("P2")
        self.claim(n, "deep:codex/model-b/high")
        self.assertEqual(self.t.own_comment(n, kind="claim")[1]["by"], "deep:codex/model-b/high")

    def turn(self, n, *files):
        return turns.turn(self.t, n, [self.t], self.root, list(files))

    def pause(self, n):
        turns.pause(self.t, n, "cause found, test written", f"fix/{n}")

    def has(self, n, label):
        return label in tr.names_of(self.t.issue(n))

    def order(self):
        return [r["number"] for r in tr.in_order(tr.ready(self.t), tr.when("2026-12-28T04:00:00Z"))]

    def test_priority_then_severity_then_age(self):
        a, b, c, d = self.bug("P2", "S3"), self.bug("P1", "S3"), self.bug("P1", "S2"), self.bug("P1", "S2")
        self.assertEqual(self.order(), [c, d, b, a])

    def test_a_low_one_climbs_but_never_over_a_p1(self):
        low, mid, top = self.bug("P3"), self.bug("P2"), self.bug("P1")
        rows = tr.ready(self.t)
        now = max(tr.when(r["since"]) for r in rows)
        next(r for r in rows if r["number"] == mid)["since"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        next(r for r in rows if r["number"] == low)["since"] = (now - timedelta(days=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual([r["number"] for r in tr.in_order(rows, now)], [top, low, mid])

    def test_a_p1_pauses_the_lowest_and_that_one_comes_back(self):
        self.slots(2)
        low, mid, top = self.bug("P3"), self.bug("P2"), self.bug("P1")
        self.claim(low), self.claim(mid)
        self.assertEqual(self.turn(low, "a.ts"), (False, mock.ANY))   # the P1 waits, and nobody has it
        self.assertIn(f"{tr.ref(low)} (P3) was asked to pause", self.claim(top)["note"])
        self.assertTrue(self.has(low, tr.PAUSED) and self.has(low, tr.DOING))
        self.assertTrue(self.turn(mid)[0])
        go, why = self.turn(low)
        self.assertFalse(go)
        self.assertIn("pause", why)
        self.pause(low)
        self.assertFalse(self.has(low, tr.DOING))
        self.assertIn("Paused: goes on when a fix ends", tr.report(self.t))
        with self.assertRaisesRegex(tr.Refused, "starts when one ends"):
            self.claim(low)
        fix.drop(self.t, top, "tried")
        self.t.close(top, "completed")
        row = self.claim(low)
        self.assertEqual((row["branch"], row["files"]), (f"fix/{low}", ["a.ts"]))
        self.assertFalse(self.has(low, tr.PAUSED))
        again = self.bug("P1")   # once is enough: the other one makes room now
        self.assertIn(tr.ref(mid), self.claim(again)["note"])

    def test_a_p2_waits_and_a_p0_never_does(self):
        low, mid, worst = self.bug("P3"), self.bug("P2"), self.bug("P0")
        self.claim(low)
        with self.assertRaisesRegex(tr.Refused, "1 at once"):
            self.claim(mid)
        self.assertNotIn("note", self.claim(worst))
        self.assertFalse(self.has(low, tr.PAUSED))
        self.assertTrue(self.turn(worst)[0])

    def test_a_hotfix_starts_at_once_with_git_flow(self):
        low, hot = self.bug("P2"), self.bug("P1", "S2")
        self.claim(low)
        row = {**next(r for r in tr.ready(self.t) if r["number"] == hot), "where": "production"}
        (self.root / ".github" / "git-flow").mkdir()
        (self.root / ".github" / "git-flow" / "config.json").write_text("{}")
        self.assertEqual(turns.room(row, [self.t], self.root), "")
        self.assertFalse(self.has(low, tr.PAUSED))

    def test_a_p0_nobody_has_stops_one_fix_and_not_all(self):
        self.slots(3)
        a, b, c = self.bug("P1"), self.bug("P2"), self.bug("P3")
        for n in (a, b, c):
            self.claim(n)
        top = self.bug("P0", "S1")
        for n in (a, b):
            go, why = self.turn(n)
            self.assertTrue(go)
            self.assertIn(f"{tr.ref(top)} (P0) waits and nobody has it: {tr.ref(c)} makes room", why)
        go, why = self.turn(c)
        self.assertFalse(go)
        self.assertIn("hands out the work", why)
        self.claim(top)
        self.assertTrue(self.turn(c)[0])

    def test_a_p1_with_a_free_place_stops_nobody(self):
        self.slots(2)
        low = self.bug("P2")
        self.claim(low)
        high = self.bug("P1")
        go, why = self.turn(low)
        self.assertTrue(go)
        self.assertIn(f"{tr.ref(high)} (P1) waits and nobody has it: there is a place", why)
        self.claim(self.bug("P3"))
        self.assertTrue(self.turn(low)[0])   # full now: the P3 is the one that stops

    def test_a_finished_fix_leaves_its_place(self):
        self.slots(1)
        a, b, c = self.bug("P2"), self.bug("P2"), self.bug("P2")
        self.claim(a)
        turns.closing(self.t, a)
        self.claim(b)
        turns.closing(self.t, b)
        with self.assertRaisesRegex(tr.Refused, "finish those first"):   # two that nobody reviews are enough
            self.claim(c)

    def test_the_files_of_a_finished_fix_stop_nobody(self):
        self.slots(3)
        a, b = self.bug("P1"), self.bug("P3")
        self.claim(a)
        self.claim(b)
        self.turn(a, "lib/cart.ts")
        self.assertFalse(self.turn(b, "lib/cart.ts")[0])
        turns.closing(self.t, a)
        go, why = self.turn(b, "lib/cart.ts")
        self.assertTrue(go)
        self.assertIn("waits for its review", why)
        turns.closing(self.t, a, done=False)   # the review refused it
        self.assertFalse(self.turn(b, "lib/cart.ts")[0])

    def test_asked_to_pause_for_a_fix_that_is_finished_since(self):
        self.slots(3)
        a, b = self.bug("P1"), self.bug("P3")
        self.claim(a)
        self.claim(b)
        self.turn(b, "c.ts")
        self.turn(a, "c.ts")
        self.assertTrue(self.has(b, tr.PAUSED))
        turns.closing(self.t, a)
        self.assertTrue(self.turn(b)[0])
        self.assertFalse(self.has(b, tr.PAUSED))

    def test_new_files_make_a_finished_fix_work_again(self):
        self.slots(3)
        a, b = self.bug("P1"), self.bug("P3")
        self.claim(a)
        self.claim(b)
        turns.closing(self.t, a)
        self.assertIn("`prove` again", self.turn(a, "d.ts")[1])
        self.assertFalse(self.turn(b, "d.ts")[0])

    def test_every_conflict_is_told_not_only_the_last(self):
        self.slots(3)
        a, b, c = self.bug("P2"), self.bug("P2"), self.bug("P3")
        for n in (a, b, c):
            self.claim(n)
        self.turn(a, "x.ts")
        turns.closing(self.t, a)
        self.turn(c, "y.ts")
        go, why = self.turn(b, "x.ts", "y.ts")
        self.assertTrue(go)
        self.assertIn("waits for its review", why)
        self.assertIn("asked to pause", why)

    def test_a_paused_fix_starts_again_when_only_a_finished_one_has_its_file(self):
        self.slots(3)
        a, b = self.bug("P1"), self.bug("P3")
        self.claim(a)
        self.turn(a, "c.ts")
        row = {"number": b, "files": ["c.ts"], "priority": "P3", "severity": "S4", "where": None}
        with self.assertRaisesRegex(tr.Refused, "needs it too"):
            turns.room(row, [self.t], self.root)
        turns.closing(self.t, a)
        self.assertEqual(turns.room(row, [self.t], self.root), "")

    def test_a_claim_says_what_comes_first(self):
        self.slots(3)
        low, high = self.bug("P3"), self.bug("P1")
        rows = {r["number"]: r for r in tr.ready(self.t)}
        self.assertIn(f"{tr.ref(high)} (P1) comes first", turns.room(rows[low], [self.t], self.root))
        self.assertEqual(turns.room(rows[high], [self.t], self.root), "")

    def test_a_dead_fix_makes_no_room(self):
        self.slots(3)
        live, dead = self.bug("P2"), self.bug("P3")
        self.claim(live)
        self.claim(dead)
        self.bug("P0", "S1")
        self.quiet.side_effect = lambda i: i["number"] == dead
        self.assertFalse(self.turn(live)[0])

    def test_only_one_stops_and_a_p0_stops_who_was_paused_before(self):
        self.slots(3)
        low, mid = self.bug("P3"), self.bug("P2")
        self.claim(low)
        self.pause(low)
        self.claim(low)
        self.claim(mid)
        self.bug("P0", "S1")
        self.t.add(mid, [self.t.ensure(tr.PAUSED)])   # asked already, over a file
        self.assertTrue(self.turn(low)[0])
        self.assertFalse(self.turn(mid)[0])
        self.t.drop(mid, self.t.issue(mid), [tr.PAUSED])
        self.assertFalse(self.turn(low)[0])

    def test_a_request_to_pause_ends_with_its_reason(self):
        self.slots(1)
        low, high = self.bug("P3"), self.bug("P1")
        self.claim(low)
        self.claim(high)
        self.assertFalse(self.turn(low)[0])
        self.t.move(high, "done") if type(self.t) is not tr.Tracker else self.t.close(high, "completed")
        self.assertTrue(self.turn(low)[0])
        self.assertFalse(self.has(low, tr.PAUSED))

    def test_a_pause_with_nothing_written(self):
        n = self.bug("P2")
        self.claim(n)
        turns.pause(self.t, n, "cause known, nothing written", "none")
        self.assertIsNone(next(r for r in tr.ready(self.t) if r["number"] == n)["branch"])
        self.claim(n)
        self.turn(n, "lib/cart.ts")
        with self.assertRaisesRegex(tr.Refused, "holds work"):
            turns.pause(self.t, n, "x", "none", lambda named: "fix/1 holds work" if named else "")
        turns.pause(self.t, n, "only named, never touched", "none")
        self.claim(n)
        self.pause(n)
        self.claim(n)
        with self.assertRaisesRegex(tr.Refused, "a branch already"):   # there is work on it from before
            turns.pause(self.t, n, "x", "none")

    def test_a_clash_on_a_file_shows_before_the_bug_is_taken(self):
        self.slots(3)
        a, b = self.bug("P2"), self.bug("P3")
        self.claim(a)
        self.turn(a, "cart.ts")
        with self.assertRaisesRegex(tr.Refused, "needs it too"):
            fix.claim(self.t, b, [self.t], self.root, ["cart.ts"])
        self.assertFalse(self.has(b, tr.DOING))
        fix.claim(self.t, b, [self.t], self.root, ["other.ts"])
        self.assertFalse(self.turn(b, "cart.ts")[0])
        top = self.bug("P1")   # the same rule as `turn`: the later one makes room, not the urgent one
        self.assertEqual(fix.claim(self.t, top, [self.t], self.root, ["cart.ts"])["files"], ["cart.ts"])
        self.assertTrue(self.turn(top, "cart.ts")[0])
        self.assertTrue(self.has(a, tr.PAUSED))

    def test_almost_done_is_finished(self):
        low, top = self.bug("P3"), self.bug("P1")
        self.claim(low)
        turns.closing(self.t, low)
        self.claim(top)
        self.assertFalse(self.has(low, tr.PAUSED))
        self.assertEqual(self.turn(low), (True, "almost done: finish it"))

    def test_two_fixes_on_the_same_file(self):
        self.slots(3)
        a, b = self.bug("P2"), self.bug("P3")
        self.claim(a), self.claim(b)
        self.assertTrue(self.turn(a, "cart.ts")[0])
        self.assertTrue(self.turn(b, "other.ts")[0])
        go, why = self.turn(b, "cart.ts")
        self.assertFalse(go)
        self.assertIn("cart.ts", why)
        self.pause(b)
        with self.assertRaisesRegex(tr.Refused, "needs it too"):
            self.claim(b)
        fix.drop(self.t, a, "tried")
        self.claim(b)
        self.claim(a)   # b was paused once: now it keeps the file, and only one of the two stops
        self.assertTrue(self.turn(b)[0])
        self.assertFalse(self.turn(a, "cart.ts")[0])

    def test_two_claims_together(self):
        n = self.bug("P2")
        self.t.comment(n, turns.record({"kind": "claim", "token": "other"}, "x"))
        with self.assertRaisesRegex(tr.Refused, "a moment before"):
            self.claim(n)
        self.assertFalse(self.has(n, tr.DOING))
        self.t.say(n, {"kind": "dropped"}, "x")   # that run ended
        self.claim(n)

    def test_what_is_not_pushed_is_not_paused(self):
        n = self.bug("P2")
        self.claim(n)
        with mock.patch.object(self, "branches", False), self.assertRaisesRegex(tr.Refused, "push it first"):
            self.pause(n)
        self.assertTrue(self.has(n, tr.DOING))

    def test_a_wrong_number_of_places(self):
        n = self.bug("P2")
        for bad in (0, "3", True):
            self.slots(bad)
            with self.assertRaisesRegex(tr.Refused, "at_once"):
                self.claim(n)


class OnGitHub(Turns, unittest.TestCase):
    branches = True

    def make(self):
        self.hub = test_triage.Hub()
        self.t = tr.Tracker("o/r", api=self.api)

    def api(self, method, path, body=None):
        if "/branches/" in path:
            if not self.branches:
                raise RuntimeError("gh api: HTTP 404")
            return {}
        return self.hub(method, path, body)

    def file(self):
        return self.hub.add(labels=["bug"])

    def test_the_command_line(self):
        n = self.bug("P2")
        self.claim(n)
        out = io.StringIO()
        with mock.patch.object(tr, "tracker", return_value=self.t), contextlib.redirect_stdout(out):
            go = ["turn", str(n), "--repo", "o/r", "--root", str(self.root)]
            self.assertEqual(fix.main(go), 0)
            self.bug("P1")
            self.assertEqual(fix.main(go), 3)
        self.assertIn("nobody has it", out.getvalue())


class Elsewhere(Turns):
    branches = True

    def api(self, method, path, body=None):
        if not self.branches:
            raise RuntimeError("gh api: HTTP 404")
        return {}

    def file(self):
        tr.file(self.t, "Pay fails", "x", f"e2e/pay.spec.ts:{len(self.hub.issues)}")
        return next(reversed(self.hub.issues))

    def make(self):
        self.hub = self.FAKE()
        self.build()
        self.t.api = self.api


class OnJira(Elsewhere, unittest.TestCase):
    FAKE = fakes.FakeJira
    build = fakes.JiraFlow.make


class OnLinear(Elsewhere, unittest.TestCase):
    FAKE = fakes.FakeLinear
    build = fakes.LinearFlow.make


if __name__ == "__main__":
    unittest.main()
