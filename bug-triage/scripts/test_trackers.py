"""Tests for trackers.py: the same bug, from report to merge, on an in-memory Jira and an in-memory Linear."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trackers  # noqa: E402
import triage as tr  # noqa: E402

AT = "2026-12-28T03:00:00.000Z"


class FakeJira:
    """The endpoints trackers.Jira uses, with Jira's own rules: no space in a label, a priority on every issue."""
    ME = "me"
    WAYS = [("1", "To Do", "new"), ("2", "In Progress", "indeterminate"), ("3", "In Review", "indeterminate"),
            ("4", "Won't do", "done"), ("5", "Done", "done")]

    def __init__(self):
        self.issues, self.comments, self.priorities, self.hosts = {}, {}, True, set()

    def __call__(self, method, url, headers, body=None):
        host, path = re.fullmatch(r"(https://[^/]+)/rest/api/3/(.*)", url).groups()
        self.hosts.add(host)
        assert headers["Authorization"].startswith("Basic ")
        path, _, query = path.partition("?")
        return self.route(method, path, query, body)

    def person(self, key, text, who="other"):
        self.comments[key].append({"id": str(100 + sum(map(len, self.comments.values()))), "author": {"accountId": who},
                                   "body": trackers.to_adf(text), "created": AT, "updated": AT, "properties": []})

    def route(self, method, path, query, body):
        if path == "myself":
            return 200, {"accountId": self.ME}
        if path == "label":
            return 200, {"values": ["question"], "isLast": True}
        if path == "project/ABC":
            return 200, {"issueTypes": [{"name": "Task"}, {"name": "Bug"}]}
        if path == "search/jql":
            assert body["jql"].startswith('project = "ABC" AND ')
            want = "statusCategory != Done" in body["jql"]
            rows = [i for i in self.issues.values() if (i["fields"]["status"]["statusCategory"]["key"] != "done") == want]
            k = int(body.get("nextPageToken") or 0)   # one issue a page
            return 200, {"issues": rows[k:k + 1], **({"nextPageToken": str(k + 1)} if k + 1 < len(rows) else {})}
        if path == "comment/list":
            return 200, {"values": [c for cs in self.comments.values() for c in cs if int(c["id"]) in body["ids"]]}
        if path == "issue":
            key = f"ABC-{len(self.issues) + 1}"
            f = {**body["fields"], "priority": {"name": "Medium"}, "created": AT, "updated": AT,
                 "status": self.status(self.WAYS[0])}
            self.issues[key] = {"key": key, "fields": f, "properties": {p["key"]: p["value"] for p in body["properties"]}}
            self.comments[key] = []
            return 201, {"key": key}
        key, _, rest = path[len("issue/"):].partition("/")
        if key not in self.issues:
            return 404, {"errorMessages": ["no issue"]}
        issue = self.issues[key]
        if rest == "transitions":
            if method == "GET":
                return 200, {"transitions": [{"id": w[0], "to": self.status(w)} for w in self.WAYS]}
            issue["fields"]["status"] = self.status(next(w for w in self.WAYS if w[0] == body["transition"]["id"]))
            return 204, None
        if rest.startswith("comment"):
            if method == "GET":   # no properties here, as on the real endpoint
                rows = [{k: v for k, v in c.items() if k != "properties"} for c in self.comments[key]]
                return 200, {"comments": rows, "total": len(rows)}
            new = {"author": {"accountId": self.ME}, "properties": [], "created": AT, "updated": AT, **body}
            if method == "PUT":
                next(c for c in self.comments[key] if c["id"] == rest.split("/")[1]).update(new)
            else:
                self.comments[key].append({"id": str(100 + sum(map(len, self.comments.values()))), **new})
            return 200, None
        if method == "PUT":
            up = body["update"]
            if "priority" in up:
                if not self.priorities:
                    return 400, {"errors": {"priority": "Field 'priority' cannot be set"}}
                issue["fields"]["priority"] = up["priority"][0]["set"]
            for op in up["labels"]:
                (how, name), = op.items()
                assert " " not in name, name
                have = issue["fields"]["labels"]
                issue["fields"]["labels"] = [x for x in have if x != name] + ([name] if how == "add" else [])
            return 204, None
        return 200, issue

    @staticmethod
    def status(way):
        return {"name": way[1], "statusCategory": {"key": way[2]}}

    def status_of(self, key):
        return self.issues[key]["fields"]["status"]["name"]

    def set_status(self, key, name):
        self.issues[key]["fields"]["status"] = self.status(next(w for w in self.WAYS if w[1] == name))

    def unlabel(self, key, name):
        self.issues[key]["fields"]["labels"].remove(trackers.Jira.slug(name))


class FakeLinear:
    ME = "me"
    STATES = [{"id": f"s{k}", "name": n, "type": t, "position": k} for k, (n, t) in enumerate(
        (("Backlog", "backlog"), ("Todo", "unstarted"), ("In Progress", "started"), ("In Review", "started"),
         ("Done", "completed"), ("Canceled", "canceled")))]

    def __init__(self):
        self.issues, self.comments, self.labels = {}, {}, {"l1": "question"}

    def person(self, key, text, who="other"):
        self.comments[key].append({"id": f"c{sum(map(len, self.comments.values()))}", "body": text, "createdAt": AT,
                                   "updatedAt": AT, "user": {"id": who}})

    def __call__(self, method, url, headers, body=None):
        assert (method, url, headers["Authorization"]) == ("POST", "https://api.linear.app/graphql", "key")
        q, v = body["query"], body["variables"]
        page = lambda rows: {"nodes": rows, "pageInfo": {"hasNextPage": False, "endCursor": None}}  # noqa: E731
        name = re.search(r"\{(\w+)", q).group(1)
        ok = {"success": True}
        if name == "viewer":
            data = {"viewer": {"id": self.ME}}
        elif name == "issueLabels":
            data = {name: page([{"id": k, "name": n} for k, n in self.labels.items()])}
        elif name == "issueLabelCreate":
            k = f"l{len(self.labels) + 1}"
            self.labels[k] = v["input"]["name"]
            data = {name: {**ok, "issueLabel": {"id": k, "name": self.labels[k]}}}
        elif name == "team":
            data = {"team": {"states": {"nodes": self.STATES}}}
        elif name == "issues":
            (how, types), = v["filter"]["state"]["type"].items()
            data = {"issues": page([self.shown(i) for i in self.issues.values()
                                    if (i["state"]["type"] in types) == (how == "in")])}
        elif name == "issueCreate":
            key = f"ENG-{len(self.issues) + 1}"
            self.issues[key] = {"identifier": key, "title": v["input"]["title"], "description": v["input"]["description"],
                                "priority": 0, "createdAt": AT, "updatedAt": AT, "state": self.STATES[0], "cycle": None,
                                "team": {"id": "T"}, "labels": list(v["input"]["labelIds"])}
            self.comments[key] = []
            data = {name: {**ok, "issue": {"identifier": key}}}
        elif name == "issueUpdate":
            i, x = self.issues[v["id"]], v["input"]
            i["labels"] = [y for y in i["labels"] + x.get("addedLabelIds", []) if y not in x.get("removedLabelIds", [])]
            i["priority"] = x.get("priority", i["priority"])
            i["state"] = next((s for s in self.STATES if s["id"] == x.get("stateId")), i["state"])
            data = {name: ok}
        elif name == "commentCreate":
            self.person(v["input"]["issueId"], v["input"]["body"], self.ME)
            data = {name: ok}
        elif name == "commentUpdate":
            next(c for cs in self.comments.values() for c in cs if c["id"] == v["id"])["body"] = v["input"]["body"]
            data = {name: ok}
        elif v["id"] not in self.issues:
            return 200, {"errors": [{"message": "Entity not found"}], "data": None}
        elif "comments(" in q:
            data = {"issue": {"comments": page(self.comments[v["id"]])}}
        else:
            data = {"issue": self.shown(self.issues[v["id"]])}
        return 200, {"data": data}

    def shown(self, i):
        return {**i, "labels": {"nodes": [{"id": x, "name": self.labels[x]} for x in i["labels"]]}}

    def status_of(self, key):
        return self.issues[key]["state"]["name"]

    def set_status(self, key, name):
        self.issues[key]["state"] = next(s for s in self.STATES if s["name"] == name)

    def unlabel(self, key, name):
        self.issues[key]["labels"] = [x for x in self.issues[key]["labels"] if self.labels[x] != name]


class Flow:
    """Every test runs on both."""

    def setUp(self):
        env = mock.patch.dict(os.environ, {"JIRA_EMAIL": "a@b.it", "JIRA_API_TOKEN": "t", "LINEAR_API_KEY": "key"})
        env.start()
        self.addCleanup(env.stop)
        for k in ("JIRA_SITE", "BUG_TRIAGE_UNATTENDED"):
            os.environ.pop(k, None)
        self.make()

    def bug(self, key="e2e/pay.spec.ts:card"):
        self.assertIn("created", tr.file(self.t, "Pay fails", "Steps **here**", key))
        return next(reversed(self.hub.issues))

    def apply(self, n, severity="S3", **kw):
        return tr.apply(self.t, n, severity, "reproduced", "production", "It `breaks`.\n\nWhy.", **kw)

    def test_one_issue_per_key(self):
        n = self.bug()
        self.assertEqual(tr.file(self.t, "again", "x", "e2e/pay.spec.ts:card"), f"{n} already open for e2e/pay.spec.ts:card")
        self.assertEqual([i["number"] for i in tr.queue(self.t)["new"]], [n])

    def test_from_report_to_the_lane(self):
        n = self.bug()
        self.apply(n, "S2", second="S2")
        self.assertEqual(tr.queue(self.t)["new"], [])
        (row,) = tr.ready(self.t)
        self.assertEqual((row["number"], row["severity"], row["priority"], row["where"]), (n, "S2", "P1", "production"))
        self.assertIn(f"S2 · P1 — {n} Pay fails", tr.report(self.t, hours=10 ** 6))

    def test_kind_area_and_in_progress(self):
        n = self.bug()
        soon = tr.when("2026-12-28T03:30:00Z")
        tr.start(self.t, n, soon)
        with self.assertRaisesRegex(tr.Refused, "another run"):
            tr.start(self.t, n, soon)
        self.assertEqual([i["number"] for i in tr.queue(self.t)["new"]], [n])
        self.apply(n, kind="data", area="Sign in", new_area=True)
        self.assertFalse(tr.names_of(self.t.issue(n)) & {tr.BUSY})
        self.assertEqual((tr.ready(self.t)[0]["kind"], tr.ready(self.t)[0]["area"]), ("data", "sign-in"))
        tr.label(self.t, n, "interface", "sign-in")   # known now, and one kind only
        self.assertEqual({k for x in self.t.issue(n)["labels"] for k in [tr.tag(x["name"])] if k},
                         {("area", "sign-in"), ("kind", "interface")})

    def test_a_question_is_answered_from_the_documents_and_done(self):
        n = self.bug()
        with mock.patch.object(tr, "cited", return_value="Returns within 30 days"):
            tr.answer(self.t, n, None, None, Path("."), ask="30 days or 14? I would say 30")
            self.assertEqual(sum(map(len, tr.queue(self.t).values())), 0)
            self.assertIn("a question — ", tr.report(self.t))
            self.hub.unlabel(n, tr.CONFIRM)   # the user removes the label: a yes to the recommendation
            self.assertEqual([i["number"] for i in tr.queue(self.t)["confirmed"]], [n])
            tr.answer(self.t, n, "30 days.", "PRD.md:3", Path("."))
        self.assertEqual((self.t.any_issue(n)["state"], self.hub.status_of(n)), ("closed", "Done"))

    def test_a_night_check_closed_as_a_duplicate_leads_to_the_original(self):
        n = self.bug("customer-pay")
        again = self.bug("test-book/pay-1")
        tr.duplicate(self.t, again, n, "same", second_agrees=True)
        self.assertEqual(tr.file(self.t, "x", "y", "test-book/pay-1"), f"{n} already open for test-book/pay-1")

    def test_with_git_flow_the_two_versions_travel_and_the_release_closes_it(self):
        n = self.bug()
        place = tr.placed(None, "v1.0.0:broken", "abc1234:works", "def5678", {"main": "main"})
        tr.apply(self.t, n, "S3", "reproduced", place, "why")
        self.assertEqual(self.t.own_comment(n)[1]["fixed_by"], "def5678")
        self.assertEqual((tr.ready(self.t), tr.blockers(self.t)), ([], []))
        asked = []
        with mock.patch.object(tr, "gh_api", lambda m, path, body=None: asked.append(path) or {"status": "ahead"}):
            self.assertIn("closed", tr.sweep(self.t, "main")[0])   # the code is on GitHub, the bug is not
        self.assertIn("/compare/def5678...main", asked[0])
        self.assertEqual(tr.queue(self.t)["new"] + self.t.open_issues(), [])

    def test_a_delicate_bug_waits_and_the_answer_reaches_the_fix(self):
        n = self.bug()
        self.apply(n, needs_person="Before `VAT` or after?")
        self.assertEqual(tr.ready(self.t), [])
        self.assertIn("Before `VAT` or after?", tr.report(self.t))
        self.assertEqual(tr.queue(self.t), {"new": [], "answered": [], "confirmed": [], "question": []})
        tr.confirm(self.t, n, words="prima")
        self.assertEqual(tr.ready(self.t)[0]["answer"], "prima")
        self.assertIn("**→** prima", self.t.own_comment(n)[0]["body"])
        self.assertEqual(len(self.hub.comments[n]), 1)   # edited, not repeated

    def test_the_label_removed_by_a_person_is_the_yes(self):
        n = self.bug()
        self.apply(n, needs_person="A or B?")
        self.hub.unlabel(n, tr.CONFIRM)
        self.assertEqual([i["number"] for i in tr.queue(self.t)["confirmed"]], [n])
        tr.confirm(self.t, n, on_github=True)
        self.assertEqual(tr.ready(self.t)[0]["priority"], "P2")

    def test_what_is_set_aside_stays_aside(self):
        n = self.bug()
        self.t.add(n, [tr.ASIDE])
        self.assertIn(tr.ASIDE, tr.names_of(self.t.issue(n)))
        self.assertNotIn(n, [i["number"] for rows in tr.queue(self.t).values() for i in rows])

    def test_only_our_account_speaks_for_the_triage(self):
        n = self.bug()
        self.apply(n)
        mine = self.hub.comments[n][0]
        mine["author" if "author" in mine else "user"] = {"accountId": "other", "id": "other"}
        self.assertIsNone(self.t.own_comment(n))
        self.assertEqual(tr.ready(self.t), [])

    def test_no_answer_closes_and_a_reopened_one_is_left_alone(self):
        n = self.bug()
        tr.info(self.t, n, "Which browser?")
        later = tr.when("2027-02-01T00:00:00Z")
        self.assertEqual(tr.tidy(self.t, later), [n])
        self.assertEqual(self.t.any_issue(n)["state"], "closed")
        self.hub.set_status(n, self.first)
        self.assertEqual(tr.tidy(self.t, later), [])
        self.assertEqual([i["number"] for i in tr.queue(self.t)["answered"]], [n])

    def test_an_answer_puts_it_back(self):
        n = self.bug()
        tr.info(self.t, n, "Which browser?")
        self.assertEqual(tr.queue(self.t)["answered"], [])
        self.hub.person(n, "Safari")
        self.assertEqual([i["number"] for i in tr.queue(self.t)["answered"]], [n])

    def test_duplicate_and_security(self):
        a, b = self.bug(), self.bug("other")
        tr.duplicate(self.t, b, a, "same cause", second_agrees=True)
        self.assertEqual(self.t.any_issue(b)["state"], "closed")
        code = {"private": True}
        with mock.patch.object(tr, "gh_api", lambda *a: code), mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_ACTIONS", None)
            self.assertIn("created", tr.file(self.t, "x", "y", "k:1", security=True))   # private code: only members read it
            code["private"] = False   # public code: not even here, and security-reports itself answers "public"
            with self.assertRaisesRegex(tr.Refused, "is PUBLIC"):
                tr.file(self.t, "x", "y", "k:2", security=True)

    def test_a_fix_that_does_not_work_reopens_the_same_issue(self):
        n = self.bug("test-book/pay")
        self.apply(n)
        self.t.move(n, "done")
        now = tr.when(self.t.any_issue(n)["closed_at"])
        with mock.patch.object(tr, "gh_api", side_effect=RuntimeError("HTTP 404")):   # no release yet
            self.assertIn("reopened", tr.reopen(self.t, n, "still fails", now))
        self.assertEqual((self.t.any_issue(n)["state"], self.hub.status_of(n)), ("open", self.todo))
        self.assertEqual([r["number"] for r in tr.ready(self.t)], [n])

    def test_the_board_goes_forward_only(self):
        n = self.bug()
        for step, name in (("in_progress", "In Progress"), ("in_review", "In Review"), ("in_progress", "In Review"),
                           ("todo", self.todo), ("in_review", "In Review"), ("done", "Done"), ("todo", "Done"),
                           ("in_review", "Done")):
            self.t.move(n, step)
            self.assertEqual(self.hub.status_of(n), name, step)

    def test_move_from_the_command_line(self):
        n, out = self.bug(), io.StringIO()
        with mock.patch.object(tr, "tracker", lambda *_: self.t), contextlib.redirect_stdout(out):
            self.assertEqual(tr.main(["move", n, "--repo", "o/r", "--to", "in_review"]), 0)
        self.assertEqual(out.getvalue().lower(), f"{n} is now: in review\n".lower())
        with mock.patch.object(tr, "tracker", lambda *_: tr.Tracker("o/r", api=None)), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(tr.main(["move", "12", "--repo", "o/r", "--to", "done"]), 2)

    def test_what_a_pull_request_closes(self):
        self.assertEqual(self.t.closes("Fixes ABC-1 and closes [eng-22](https://x). See DEF-3. Closes #4"), ["ABC-1", "ENG-22"])

    def test_foreign_issues(self):
        with self.assertRaises(tr.Refused):
            self.t.any_issue(12)


class JiraFlow(Flow, unittest.TestCase):
    first = todo = "To Do"

    def make(self, site="acme.atlassian.net"):
        self.hub = FakeJira()
        self.t = trackers.Jira("o/r", {"tracker": {"provider": "jira", "project": {"site": site, "project_key": "ABC"}}},
                               self.hub)

    def test_priority_is_native_and_a_person_can_change_it(self):
        n = self.bug()
        self.assertIsNone(self.t.priority_of(self.t.issue(n)))   # Jira's own Medium is nobody's decision
        self.apply(n)
        self.hub.issues[n]["fields"]["priority"] = {"name": "Highest"}
        self.assertEqual(tr.ready(self.t)[0]["priority"], "P0")

    def test_a_project_without_those_priorities(self):
        n = self.bug()
        self.hub.priorities = False
        self.hub.issues[n]["fields"]["priority"] = None
        self.apply(n, "S1", second="S1")
        self.assertEqual(tr.ready(self.t)[0]["priority"], "P0")

    def test_the_credentials_go_only_to_jira(self):
        for site in ("evil.com", "http://acme.atlassian.net", "acme.atlassian.net.evil.com", "acme.atlassian.net@evil.com",
                     "acme.atlassian.net/x"):
            with self.assertRaises(tr.Refused, msg=site):
                self.make(site)
        os.environ["JIRA_SITE"] = "https://jira.acme.it"
        self.make("jira.acme.it")
        del os.environ["JIRA_API_TOKEN"]
        with self.assertRaisesRegex(tr.Refused, "JIRA_API_TOKEN not in the environment"):
            self.make()

    def test_adf(self):
        text = "**S2 · P1** · x\nline `code`\n\nend"
        self.assertEqual(trackers.from_adf(trackers.to_adf(text)), "S2 · P1 · x\nline code\nend\n")
        self.assertNotIn('"text": ""', json.dumps(trackers.to_adf("a **b**\n\n`c`")))


class LinearFlow(Flow, unittest.TestCase):
    first, todo = "Backlog", "Todo"

    def make(self):
        self.hub = FakeLinear()
        self.t = trackers.Linear("o/r", {"tracker": {"provider": "linear", "project": {"team_id": "T"}}}, self.hub)

    def test_the_priority_is_set(self):
        n = self.bug()
        self.apply(n, "S1", second="S1")
        self.assertEqual(self.hub.issues[n]["priority"], 1)

    def test_an_error_inside_a_200_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "Entity not found"):
            self.t.any_issue("ENG-99")


class Choice(unittest.TestCase):
    def test_provider(self):
        self.assertIs(type(tr.tracker("o/r", {})), tr.Tracker)
        with self.assertRaises(tr.Refused):
            tr.tracker("o/r", {"tracker": {"provider": "trello"}})
        self.assertEqual((tr.issue_id("#12"), tr.issue_id("abc-3")), (12, "ABC-3"))


if __name__ == "__main__":
    unittest.main()
