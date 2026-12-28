"""Tests for sprint_history.py and sprint_page.py, against in-memory trackers."""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_history as h  # noqa: E402
import sprint_page as p  # noqa: E402


def at(text):
    return h.moment(text + "Z")


class GitHub:
    """A board with two sprints: 1 closed (1-14 June), 2 running (15-28 June)."""

    def __init__(self):
        self.milestones = [
            {"number": 1, "title": "Sprint 1", "due_on": "2026-06-14T00:00:00Z", "state": "closed", "closed_at": "2026-06-15T09:00:00Z"},
            {"number": 2, "title": "Sprint 2", "due_on": "2026-06-28T00:00:00Z", "state": "open", "closed_at": None}]
        self.issues, self.events = [], []

    def issue(self, n, points, sprint, state="open", reason=None):
        labels = [{"name": f"estimate: {points}"}] if points else []
        self.issues.append({"number": n, "created_at": "2026-05-30T08:00:00Z", "state": state, "state_reason": reason,
                            "milestone": {"number": sprint} if sprint else None, "labels": labels})

    def event(self, when, n, kind, **more):
        self.events.append({"id": len(self.events), "created_at": when + "Z", "event": kind, "issue": {"number": n}, **more})

    def into(self, when, n, title, kind="milestoned"):
        self.event(when, n, kind, milestone={"title": title})

    def pages(self, path, limit=50):
        return self.milestones if path.startswith("/milestones") else self.issues

    def call(self, method, path, body=None):
        page = int(re.search(r"page=(\d+)$", path).group(1))
        return sorted(self.events, key=lambda e: -e["id"])[(page - 1) * 100:page * 100]


class History(unittest.TestCase):
    def setUp(self):
        self.g = g = GitHub()
        g.issue(1, 3, 1, "closed", "completed")
        g.issue(2, 5, 2)                             # carried from 1 to 2
        g.issue(3, 2, 2, "closed", "completed")      # added while 2 was running
        g.issue(4, 8, 1, "closed", "not_planned")
        for n in (1, 2, 4):
            g.into("2026-05-31T08:00:00", n, "Sprint 1")
        g.event("2026-06-03T10:00:00", 1, "closed")
        g.event("2026-06-05T10:00:00", 4, "closed")
        g.into("2026-06-15T08:59:00", 2, "Sprint 2")                      # GitHub may write the two halves of a move
        g.into("2026-06-15T08:59:00", 2, "Sprint 1", "demilestoned")      # in either order
        g.into("2026-06-17T10:00:00", 3, "Sprint 2")
        g.event("2026-06-18T10:00:00", 3, "closed")
        self.out = h.github(g, 2, at("2026-06-19T12:00:00"))

    def test_the_closed_sprint(self):
        one = self.out["sprints"][0]
        self.assertEqual((one["committed"], one["done"], one["carried"], one["state"]), (16, 3, 5, "closed"))
        left = {d["date"]: d["left"] for d in one["days"]}
        self.assertEqual([left[f"2026-06-{d:02}"] for d in (1, 2, 3, 4, 5, 14)], [16, 16, 13, 13, 5, 5])

    def test_the_running_sprint_shows_what_was_added(self):
        two = self.out["sprints"][1]
        self.assertEqual([(d["left"], d["scope"]) for d in two["days"]], [(5, 5), (5, 5), (7, 7), (5, 7), (5, 7)])
        self.assertEqual((two["committed"], two["done"], two["state"]), (5, 2, "active"))

    def test_an_estimate_that_changed_counts_as_it_was(self):
        self.g.event("2026-06-18T11:00:00", 2, "unlabeled", label={"name": "estimate: 1"})
        self.g.event("2026-06-18T11:00:00", 2, "labeled", label={"name": "estimate: 5"})
        two = h.github(self.g, 2, at("2026-06-19T12:00:00"))["sprints"][1]
        self.assertEqual([d["left"] for d in two["days"]], [1, 1, 3, 5, 5])

    def test_reopened_goes_back_up(self):
        self.g.issues[2]["state"] = "open"
        self.g.event("2026-06-19T09:00:00", 3, "reopened")
        two = h.github(self.g, 2, at("2026-06-19T12:00:00"))["sprints"][1]
        self.assertEqual([d["left"] for d in two["days"]], [5, 5, 7, 5, 7])

    def test_taken_out_of_every_sprint_is_not_carried(self):
        self.g.issues[1]["milestone"] = None
        self.g.events[5]["event"] = "assigned"
        self.assertEqual(h.github(self.g, 2, at("2026-06-19T12:00:00"))["sprints"][0]["carried"], 0)

    def test_without_estimates_it_counts_issues(self):
        for i in self.g.issues:
            i["labels"] = []
        out = h.github(self.g, 2, at("2026-06-19T12:00:00"))
        self.assertEqual((out["unit"], out["sprints"][0]["committed"]), ("issues", 3))

    def test_a_renamed_sprint_and_a_cut_history_are_said(self):
        self.g.into("2026-06-01T08:00:00", 1, "Old name")
        self.assertIn({"code": "renamed", "names": ["Old name"]}, h.github(self.g, 2, at("2026-06-19T12:00:00"))["notes"])
        pages, h.EVENT_PAGES = h.EVENT_PAGES, 0
        try:
            out = h.github(self.g, 2, at("2026-06-19T12:00:00"))
        finally:
            h.EVENT_PAGES = pages
        self.assertIn({"code": "cut"}, out["notes"])
        self.assertEqual(out["sprints"][0]["days"], [])

    def test_linear_uses_the_cycles_own_totals(self):
        cycle = {"number": 3, "name": None, "startsAt": "2026-06-15T00:00:00.000Z", "endsAt": "2026-06-29T00:00:00.000Z",
                 "completedAt": None, "scopeHistory": [10, 12], "completedScopeHistory": [0, 4]}
        call = lambda q, v: {"team": {"issueEstimationType": "fibonacci", "cycles": {"nodes": [cycle]}}}  # noqa: E731
        s = h.linear(call, "t", at("2026-06-16T12:00:00"))["sprints"][0]
        self.assertEqual((s["name"], s["end"], s["committed"], s["done"]), ("Cycle 3", "2026-06-28", 10, 4))
        self.assertEqual([d["left"] for d in s["days"]], [10, 8])

    def test_jira_reads_the_changelog(self):
        def get(path):
            path = path.split("?")[0]
            if path.endswith("/sprint"):
                return {"isLast": True, "values": [
                    {"id": 7, "name": "S 1", "state": "closed", "startDate": "2026-06-01T08:00:00.000+0200",
                     "endDate": "2026-06-14T08:00:00.000Z", "completeDate": "2026-06-15T08:00:00.000Z"},
                    {"id": 9, "name": "S 2", "state": "active", "startDate": "2026-06-15T09:00:00.000Z", "endDate": "2026-06-28T08:00:00.000Z"}]}
            if path.endswith("/configuration"):
                return {"estimation": {"field": {"fieldId": "customfield_1"}}}
            if path.endswith("/field"):
                return [{"id": "customfield_2", "schema": {"custom": "com.pyxis.greenhopper.jira:gh-sprint"}}]
            if path.endswith("/status"):
                return [{"id": "1", "statusCategory": {"key": "new"}}, {"id": "3", "statusCategory": {"key": "done"}}]
            return {"isLast": True, "values": [
                {"created": "2026-05-31T08:00:00.000Z", "items": [{"fieldId": "customfield_2", "from": "", "to": "7"},
                                                                 {"fieldId": "customfield_1", "fromString": None, "toString": "5"}]},
                {"created": "2026-06-15T08:00:00.000Z", "items": [{"fieldId": "customfield_2", "from": "7", "to": "7, 9"}]},
                {"created": "2026-06-16T10:00:00.000Z", "items": [{"fieldId": "status", "from": "1", "to": "3"}]}]}

        def post(path, body):
            return {"issues": [{"key": "SHOP-1", "fields": {"created": "2026-05-30T08:00:00.000Z", "status": {"id": "3"},
                                                             "customfield_1": 5.0, "customfield_2": [{"id": 7}, {"id": 9}]}}]}
        one, two = h.jira(get, post, "SHOP", "4", at("2026-06-17T12:00:00"))["sprints"]
        self.assertEqual((one["committed"], one["done"]), (5, 0))
        self.assertEqual([d["left"] for d in two["days"]], [5, 0, 0])


MD = """# Plan
## Sprint 1 — One
- P1: #2
### Review — 2026-06-15
Goal **reached** <img src=x onerror=alert(1)>, see #41 and [here](javascript:alert(1)).
### Retrospective
- Slow tests
  on two lines
- A login nobody has
## Sprint 2 — Two
### Revisione
Bene.
"""


class Page(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".workflow").mkdir()
        self.meta({"provider": "github", "project": {"repo": "o/r"}})
        (self.root / ".workflow" / "sprints.md").write_text(MD, encoding="utf-8")
        self.sprint = {"name": "Sprint 2 — </script><b>", "start": "2026-06-15", "end": "2026-06-28", "state": "active",
                       "committed": 10, "done": 4, "days": [{"date": "2026-06-15", "left": 6, "scope": 10}]}

    def meta(self, tracker):
        (self.root / ".workflow" / "meta.json").write_text(json.dumps({"project_name": "A & B", "tracker": tracker}))

    def run_page(self, *args, data=None):
        if data is not None:
            (self.root / "d.json").write_text(json.dumps(data))
            args += ("--data", str(self.root / "d.json"))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = p.main([str(self.root), *args])
        page = self.root / p.OUT
        return code, out.getvalue() + err.getvalue(), page.read_text(encoding="utf-8") if page.exists() else ""

    def test_text_from_the_project_is_never_markup(self):
        code, _, page = self.run_page(data={"unit": "points", "sprints": [self.sprint]})
        self.assertEqual(code, 0)
        self.assertNotIn("<img", page)
        self.assertNotIn('href="javascript', page)
        self.assertNotIn("</script><b>", page)
        self.assertEqual(page.count("</script>"), 2)
        self.assertNotIn("{{", page)
        self.assertIn("A &amp; B", page)
        self.assertIn('<a href="https://github.com/o/r/issues/41">#41</a>', page)
        json.loads(re.search(r'id="data">(.*?)</script>', page, re.S).group(1))

    def test_reports_newest_first_in_either_language(self):
        self.assertEqual([r["name"] for r in p.reports(MD)], ["Sprint 2 — Two", "Sprint 1 — One"])
        _, _, page = self.run_page(data={"unit": "points", "sprints": [self.sprint]})
        self.assertIn("<ul><li>Slow tests on two lines</li><li>A login nobody has</li></ul>", page)

    def test_no_daily_history_no_line(self):
        self.sprint["days"] = []
        _, said, page = self.run_page("--lang", "it", data={"unit": "points", "sprints": [self.sprint]})
        self.assertNotIn('id="burn"', page)
        self.assertIn("non viene inventata", page)
        self.assertIn(self.sprint["name"], json.loads(said)["without_burndown"])

    def test_what_the_title_says(self):
        def say(today, **more):
            page = p.render("P", "github", None, p.checked({"unit": "points", "sprints": [{**self.sprint, "name": "Sprint 2 — Two", **more}]}),
                            "", date.fromisoformat(today), "en")
            return re.search(r"<h1>(.*?)</h1>", page).group(1)
        self.assertEqual(say("2026-06-15"), "Sprint 2: 6 points to go, 13 days left")
        self.assertEqual(say("2026-06-28"), "Sprint 2: 6 points to go on the last day")
        self.assertEqual(say("2026-06-30"), "Sprint 2: 6 points still open past its last day")
        self.assertEqual(say("2026-06-30", state="closed"), "No sprint is running")
        self.assertEqual(say("2026-06-16", days=[{"date": "2026-06-15", "left": 0, "scope": 10}]), "Sprint 2: everything is done")

    def test_no_sprints_yet_still_makes_a_page(self):
        code, _, page = self.run_page(data={"unit": "points", "sprints": []})
        self.assertEqual(code, 0)
        self.assertIn("No sprint has started yet", page)

    def test_both_languages_have_the_same_words(self):
        self.assertEqual(set(p.WORDS["en"]), set(p.WORDS["it"]))

    def test_the_address_is_remembered(self):
        self.assertEqual(self.run_page("--published", "https://example.com/p")[0], 0)
        _, said, _ = self.run_page(data={"unit": "issues", "sprints": []})
        self.assertEqual(json.loads(said)["published_at"], "https://example.com/p")
        self.assertEqual(self.run_page("--published", "javascript:x")[0], 2)

    def test_wrong_input_is_refused(self):
        self.assertEqual(self.run_page(data={"unit": "hours", "sprints": []})[0], 2)
        del self.sprint["done"]
        self.assertEqual(self.run_page(data={"unit": "points", "sprints": [self.sprint]})[0], 2)
        self.meta({"provider": "linear", "project": {"team_id": "t"}})
        import os
        key = os.environ.pop("LINEAR_API_KEY", None)
        try:
            code, said, _ = self.run_page()
        finally:
            if key:
                os.environ["LINEAR_API_KEY"] = key
        self.assertEqual(code, 2)
        self.assertIn("LINEAR_API_KEY", said)


if __name__ == "__main__":
    unittest.main()
