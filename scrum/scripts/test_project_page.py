"""Tests for sprint_history.py and project_page.py, against in-memory trackers."""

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
import issue_times as t  # noqa: E402
import project_page as p  # noqa: E402
import project_state as st  # noqa: E402
import sprint_history as h  # noqa: E402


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
        issue = {"identifier": "LUC-1", "title": "T", "url": "https://linear.app/x", "estimate": 3, "labels": {"nodes": [{"name": "Bug"}]},
                 "state": {"name": "In Review", "type": "started"}, "cycle": {"number": 3, "name": None}}

        def call(query, v):
            if "Issues" in query:
                self.assertEqual(v["where"]["project"], {"id": {"eq": "p"}})
                return {"issues": {"nodes": [issue], "pageInfo": {"hasNextPage": False, "endCursor": None}}}
            return {"team": {"issueEstimationType": "fibonacci", "cycles": {"nodes": [cycle]}}}
        out = h.linear(call, "t", at("2026-06-16T12:00:00"), "p")
        s, i = out["sprints"][0], out["items"][0]
        self.assertEqual((i["key"], i["step"], i["sprint"], i["state"]), ("LUC-1", "in_review", "Cycle 3", "open"))
        self.assertEqual(out["calendar"][0]["state"], "active")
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
            return {"issues": [{"key": "SHOP-1", "fields": {"created": "2026-05-30T08:00:00.000Z", "summary": "Pay", "status": {"id": "3", "name": "Done"},
                                                             "customfield_1": 5.0, "customfield_2": [{"id": 7, "name": "S 1"}, {"id": 9, "name": "S 2"}]}}]}
        out = h.jira(get, post, "SHOP", "4", at("2026-06-17T12:00:00"), "https://a.atlassian.net")
        one, two = out["sprints"]
        self.assertEqual({k: out["items"][0][k] for k in ("url", "sprint", "state")},
                         {"url": "https://a.atlassian.net/browse/SHOP-1", "sprint": "S 2", "state": "done"})
        self.assertEqual((one["committed"], one["done"]), (5, 0))
        self.assertEqual([d["left"] for d in two["days"]], [5, 0, 0])


class Times(unittest.TestCase):
    NOW = at("2026-06-15T18:00:00")

    def clock(self, *steps, now=NOW):
        return t.clock([(at(f"2026-06-15T{when}:00"), what, put) for when, what, put in steps], now)

    def test_the_wait_for_an_answer_is_not_work(self):
        got = self.clock(("08:00", "status: in progress", True), ("08:30", "status: in review", True), ("08:30", "status: in progress", False),
                         ("09:00", "needs decision", True), ("11:00", "needs decision", False), ("11:00", "blocked", True), ("12:00", "blocked", False),
                         ("12:15", "status: in testing", True), ("12:15", "status: in review", False), ("17:00", t.CLOSED, True))
        self.assertEqual((got["work"], got["answer"], got["blocked"]), (1.25, 2, 1))
        self.assertEqual(got["end"], "2026-06-15T12:15:00+00:00")                        # the merge, not the close by the tester

    def test_sent_back_it_goes_on(self):
        got = self.clock(("08:00", "status: in progress", True), ("09:00", t.CLOSED, True), ("10:00", t.CLOSED, False), ("10:00", "status: in progress", False),
                         ("12:00", "status: in progress", True), ("12:30", "status: in testing", True))
        self.assertEqual((got["work"], got["end"][11:16]), (1.5, "12:30"))
        self.assertEqual(self.clock(("17:00", "fix: in progress", True))["end"], None)

    def test_a_start_written_late_is_no_time(self):
        late = (("08:00", "status: in progress", True), ("08:01", "status: in review", True), ("10:00", t.CLOSED, True))
        for steps in (late, late[1:], late[2:], ()):
            self.assertIsNone(self.clock(*steps))

    def item(self, start, end, points=3, state="done", sprint="S1", **more):
        time = {"start": f"2026-06-15T{start}:00+00:00", "end": f"2026-06-15T{end}:00+00:00", "work": 1.0, "answer": 1.0, "blocked": 0.0}
        return {"state": state, "bug": False, "sprint": sprint, "points": points, "step": "todo", "time": time, **more}

    def test_the_forecast_has_the_pauses_the_sprint_had(self):
        done = [self.item("08:00", "10:00"), self.item("12:00", "14:00"), self.item("18:00", "20:00")]      # 6 hours in 12
        left = [{"points": 3, "step": "todo", "time": None}] * 4
        got = t.forecast(done, ["S1"], left, self.NOW)
        self.assertEqual((got["work"], got["answer"], got["hours"], got["ends"], got["measured"]), (4, 4, 16, "2026-06-16", 3))
        self.assertEqual(t.forecast(done, ["S1"], [{**left[0], "step": "in_testing"}], self.NOW)["hours"], 0)
        begun = {**left[0], "time": {"work": 0.5, "answer": 3, "blocked": 0}}
        self.assertEqual(t.forecast(done, ["S1"], [begun], self.NOW)["hours"], 1)                           # half an hour of work left
        self.assertIsNone(t.forecast(done[:2], ["S1"], left, self.NOW))
        self.assertIsNone(t.forecast([*done[:2], {**done[2], "bug": True}], ["S1"], left, self.NOW))

    def test_the_same_size_counts_when_there_are_three(self):
        done = [self.item("08:00", "10:00", 2) for _ in range(3)] + [self.item("08:00", "10:00", 5)]
        done[3]["time"]["work"] = 5.0
        self.assertEqual([t.average(done, p)["work"] for p in (2, 5)], [1, 2])

    def test_how_it_is_said(self):
        self.assertEqual([t.lasts(h, "it") for h in (0, 0.4, 0.999, 3.34, 23.99, 24, 60)], ["0 min", "24 min", "1 h", "3 h 20 min", "24 h", "1 giorno", "2,5 giorni"])

    def test_github_reads_it_from_the_labels(self):
        g = GitHub()
        g.issue(1, 3, 2, "closed", "completed")
        g.into("2026-06-15T07:00:00", 1, "Sprint 2")
        for when, kind, name in (("08:00:00", "labeled", "Status: in progress"), ("09:00:00", "labeled", "needs decision"), ("12:00:00", "closed", None)):
            g.event(f"2026-06-15T{when}", 1, kind, **({"label": {"name": name}} if name else {}))
        got = h.github(g, 2, at("2026-06-19T12:00:00"))["items"][0]["time"]
        self.assertEqual((got["work"], got["answer"]), (1, 3))

    def test_a_sprint_does_not_begin_before_it_exists(self):
        g = GitHub()
        g.milestones[1]["created_at"] = "2026-06-17T08:00:00Z"
        self.assertEqual([s["start"] for s in h.github(g, 2, at("2026-06-19T12:00:00"))["sprints"]], ["2026-06-01", "2026-06-17"])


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

    def test_the_whole_page_and_no_security_detail(self):
        line = "- [ ] **Pay** — x"
        (self.root / ".workflow" / "tasks.md").write_text("## Epic: Buying\n### US-1: As a buyer, I want to pay by card, so that I finish\n" + line)
        meta = json.loads((self.root / ".workflow" / "meta.json").read_text())
        meta["tracker"]["issue_map"] = {st.task_key(line): "#1"}
        (self.root / ".workflow" / "meta.json").write_text(json.dumps(meta))
        (self.root / ".workflow" / "sprints.md").write_text(MD + "## Versions\n- **1.0.0** — paying (Sprint 2)\n## Stages\n- **After Sprint 2** — Do people pay?\n"
                                                             '<!-- dev-flow:forecast {"alerts": ["Version 1.0.0 slips by 1 sprint(s)"]} -->\n<!-- /dev-flow:forecast -->\n')
        items = [{"key": "#1", "title": "Pay", "url": "https://github.com/o/r/issues/1", "state": "done", "sprint": self.sprint["name"], "points": 3},
                 {"key": "#77", "title": "Anyone reads orders", "url": "https://github.com/o/r/issues/77", "state": "open", "step": "in_progress",
                  "sprint": self.sprint["name"], "labels": ["bug", "severity: S1", "kind: security", "blocked"]},
                 {"key": "#78", "title": "Strange address", "state": "open", "labels": ["bug", "triage: to confirm"]},
                 {"key": "#79", "title": "Filters", "state": "open", "labels": ["blocked", "needs decision"]}]
        code, said, page = self.run_page(data={"unit": "points", "sprints": [self.sprint], "items": items, "published": {},
                                               "waits": {"#77": "the leak in /orders", "#79": "which colour?"}})
        self.assertEqual(code, 0, said)
        for hidden in ("Anyone reads", "#77", "issues/77", "the leak", "Strange address"):
            self.assertNotIn(hidden, page)
        self.assertRegex(page, r"<b>2</b>Waiting for you</h3>.*Filters<small>Waits for: which colour\?")
        for shown in ("Real times", "Pay by card", "A security problem", "#78", "Is 1.0.0 ready?", "next version", 'id="roadmap"', "<b>Stage</b><span>Do people pay?", '<p class="say"><b>Version 1.0.0 slips by 1 sprint(s)</b>'):
            self.assertIn(shown, page)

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


class State(unittest.TestCase):
    def test_a_feature_is_named_by_what_is_wanted(self):
        for title, name in (("US-2: Come cliente, voglio pagare il carrello, così completo l'acquisto", "Pagare il carrello"),
                            ("US-1: As a buyer, I want to see my orders, so that I check them", "See my orders"),
                            ("Epic: Checkout", "Checkout"), ("Setup", "Setup")):
            self.assertEqual(st.wanted(title), name)

    def test_the_roadmap(self):
        cal = [{"name": "Sprint 2", "start": "2026-06-15", "end": "2026-06-28", "state": "future"},
               {"name": "Sprint 1", "start": "2026-06-01", "end": "2026-06-14", "state": "active"}]
        item = lambda sprint, state="open", bug=False: {"sprint": sprint, "state": state, "bug": bug}  # noqa: E731
        items = [item("Sprint 1", bug=True), item("Sprint 1"), item("Sprint 1"), item("Sprint 2", "dropped"), item(None), item(None), item(None, bug=True)]
        rows = st.roadmap(items, list("abcdefg"), {"c": "First", "b": "Second", "e": "Later on"}, cal)
        self.assertEqual([(s["name"], list(s["features"])) for s in rows],
                         [("Sprint 1", ["First", "Second", "bugs"]), ("Sprint 2", []), (None, ["Later on"])])

    def test_on_time_or_late(self):
        done = [{"state": "closed", "start": "2026-06-01", "end": "2026-06-14", "done": 14}]
        cal = [{"name": "S2", "end": "2026-06-28"}]
        say = lambda points, sprints=done, cal=cal: st.pace(  # noqa: E731
            [{"state": "open", "sprint": "S2", "points": points}], cal, sprints, "points", date(2026, 6, 15))
        self.assertEqual((say(13)["code"], say(20)["code"], say(5)["code"]), ("on_time", "late", "ahead"))
        self.assertEqual((say(20)["days"], say(20)["expected"]), (7, "2026-07-05"))
        self.assertEqual(say(5, sprints=[])["code"], "early")
        self.assertEqual(say(5, cal=[{"name": "S2", "end": None}])["code"], "no_plan")
        self.assertEqual(st.pace([], [], [], "points", date(2026, 6, 15))["code"], "empty")

    def test_work_that_waits_for_an_answer_has_no_date(self):
        cal = [{"name": "S2", "end": "2026-06-28"}, {"name": "S3", "end": "2026-07-12"}]
        issue = lambda key, sprint, held=None: {"key": key, "title": f"T {key[1:]}", "state": "open", "sprint": sprint, "points": 3, "bug": False, "held": held}  # noqa: E731
        items = [issue("#1", "S2"), issue("#2", "S3", "#9"), issue("#3", "S3", "#9"), {**issue("#9", None), "title": "Does it #4 <b>work?"}]
        waits = st.answers(items, items)
        got = st.pace(items, cal, [], "points", date(2026, 6, 15), {"ends": "2026-06-20", "hours": 100, "issues": 1, "measured": 6}, waits)
        self.assertEqual((got["code"], got["expected"], got["planned"], got["held"]), ("waits", "2026-06-20", "2026-06-28", 2))
        title, say = p.verdict(got, "points", p.WORDS["it"], "it")
        self.assertEqual(title, "Si ferma in attesa di una risposta")
        self.assertIn("Le altre 2 non hanno una data: aspettano «Does it 4 b work?» (2 issue).", say)
        late = st.pace(items, cal, [], "points", date(2026, 6, 15), {"ends": "2026-07-09", "hours": 100}, waits)
        self.assertEqual(late["code"], "late")
        self.assertIn("Nothing planned can go on: 2 issues", p.verdict(st.pace(items[1:], cal, [], "points", date(2026, 6, 15), None, waits), "points", p.WORDS["en"], "en")[1])

    def test_the_measured_times_win_over_the_sprints(self):
        work, cal = [{"state": "open", "sprint": "S2", "points": 40}], [{"name": "S2", "end": "2026-06-28"}]
        got = st.pace(work, cal, [], "points", date(2026, 6, 15), {"ends": "2026-06-16", "hours": 20})
        self.assertEqual((got["code"], got["days"], got["expected"]), ("ahead", 12, "2026-06-16"))
        quick = [{"state": "closed", "start": "2026-06-01", "end": "2026-06-14", "closed": "2026-06-02", "done": 20}]
        self.assertEqual(st.pace(work, cal, quick, "points", date(2026, 6, 15))["expected"], "2026-06-19")   # two days for 20, not fourteen

    def test_versions_come_from_their_own_section(self):
        text = "- **9.9.9** — no\n## Versioni\n- **1.0.0** — comprare (Sprint 1, Sprint 2)\n- **1.1.0**\n## Sprint 1\n- **2.0.0** — no\n"
        got = st.versions(text, {"1.0.0": "2026-06-14"})
        self.assertEqual([(v["name"], v["text"], v["sprints"], v["published"]) for v in got],
                         [("1.0.0", "comprare", [1, 2], "2026-06-14"), ("1.1.0", "", [], None)])

    def test_stages_come_from_their_own_section(self):
        text = "- **After Sprint 9** — no\n## Tappe\n- **Dopo lo Sprint 1** — La prova regge? (decide la titolare)\n- **After Sprint 3**: go on?\n## Sprint 1\n"
        self.assertEqual(st.stages(text), [{"after": 1, "text": "La prova regge? (decide la titolare)"}, {"after": 3, "text": "go on?"}])

    def test_what_was_not_read_is_never_a_yes(self):
        version, rows = {"name": "1.0.0", "sprints": [1]}, [{"name": "Sprint 1", "features": {"A": [{"state": "done"}]}}]
        nothing = st.checks(Path("."), version, rows, "o/r", run=lambda *a: None)
        self.assertEqual([c["ok"] for c in nothing.values()], [True, None, None, None])
        for code in (3, 4):   # 3 from a bug-triage that does not know the answer 4 yet
            said = {"triage.py": (code, "security reports — not checked: no access\n"), "book.py": (2, "")}
            self.assertIsNone(st.checks(Path("."), version, rows, "o/r", run=lambda _, s, *a: said[s])["bugs"]["ok"])
        said = {"triage.py": (0, "no bug stops a release\n"), "book.py": (1, json.dumps({"failed": ["x"], "to_run": []}))}

        def call(method, path):
            if "develop" in path:
                raise RuntimeError("404")
            return {"check_runs": [{"status": "completed", "conclusion": "success"}, {"status": "queued", "conclusion": None}]} \
                if "check-runs" in path else {"default_branch": "main"}
        got = st.checks(Path("."), version, rows, "o/r", call, lambda _, s, *a: said[s])
        self.assertEqual([(c["ok"], c["n"]) for c in got.values()], [(True, 0), (True, 0), (False, 1), (False, 1)])


if __name__ == "__main__":
    unittest.main()
