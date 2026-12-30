"""Tests for backlog.py, against test_flow's in-memory GitHub."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import backlog  # noqa: E402
from flow import Board  # noqa: E402
from test_flow import Hub  # noqa: E402

OLD = "2026-01-10T00:00:00Z"


class Backlog(unittest.TestCase):
    def test_what_needs_a_decision_is_named_and_nothing_is_written(self) -> None:
        hub = Hub()
        hub.issue(1, "priority: P2", "estimate: 3", "risk: high", "area: cart")
        hub.issue(2, "priority: P1", "estimate: 13")
        hub.issue(3, title="Export to CSV", updated_at=OLD)
        hub.issue(4, "priority: P3", title="Export to a CSV")
        hub.issue(5, "status: in progress", updated_at=OLD)
        hub.issue(6, "priority: P2", "estimate: 21", milestone=7)
        hub.issue(7, sub_issues_summary={"total": 2, "completed": 2})
        hub.issue(8, sub_issues_summary={"total": 2, "completed": 1}, updated_at=OLD)
        for n, label in ((9, "blocked"), (10, "priority: P1"), (11, "severity: S2")):
            hub.issue(n, label, "estimate: 1", updated_at=OLD)
        got = backlog.review(Board("o/r", hub), "blocked", datetime(2026, 12, 28, tzinfo=timezone.utc), 90)
        self.assertEqual([r["issue"] for r in got["backlog"]], ["#2", "#10", "#1", "#4", "#3", "#9", "#11"])
        self.assertEqual({r["issue"] for r in got["too_big"]}, {"#2", "#6"})
        self.assertEqual([r["issue"] for r in got["stale"]], ["#3"])
        self.assertEqual([r["issue"] for r in got["every_part_done"]], ["#7"])
        self.assertIn(["#4", "#3"], got["look_alike"])
        self.assertEqual(got["no_estimate"], ["#4", "#3"])
        self.assertNotIn("#1", got["no_risk"])
        self.assertNotIn("#11", got["no_risk"])   # a bug has a severity
        self.assertIn("#2", got["no_risk"])
        first = next(r for r in got["backlog"] if r["issue"] == "#1")
        self.assertEqual((first["area"], first["risk"]), ("cart", "high"))
        self.assertEqual(hub.writes, [])

    def test_the_next_planned_sprints_are_put_in_order_too(self) -> None:
        hub = Hub()
        for n, due in ((1, "2027-01-10"), (2, "2027-01-24"), (3, "2027-02-07"), (4, "2027-02-21")):
            hub.milestones[n] = {"number": n, "title": f"Sprint {n}", "state": "open", "due_on": f"{due}T00:00:00Z", "open_issues": 1}
            hub.issue(10 + n, "priority: P2", "estimate: 3", milestone=n, updated_at=OLD)
        hub.issue(20, "priority: P1", "estimate: 2")
        got = backlog.review(Board("o/r", hub), "blocked", datetime(2026, 12, 28, tzinfo=timezone.utc), 90, ahead=2)
        self.assertEqual([(r["issue"], r.get("sprint")) for r in got["backlog"]], [("#20", None), ("#12", "Sprint 2"), ("#13", "Sprint 3")])
        self.assertEqual((got["stale"], got["no_risk"]), ([], ["#12", "#13", "#20"]))

    def test_a_strangers_title_is_not_printed(self) -> None:
        hub = Hub()
        for n, who, kind in ((1, "x", "OWNER"), (2, "z", "NONE"), (3, "reader", "MEMBER")):
            hub.issue(n, "estimate: 13", updated_at=OLD, title=f"Words {n}", author_association=kind, user={"login": who})
        got = backlog.review(Board("o/r", hub), "blocked", datetime(2026, 12, 28, tzinfo=timezone.utc), 90)
        for part in ("backlog", "stale", "too_big"):
            self.assertEqual({r["issue"]: r["title"] for r in got[part]}, {"#1": "Words 1", "#2": None, "#3": None}, part)


if __name__ == "__main__":
    unittest.main()
