"""Tests for linear_setup.py, with an in-memory stand-in for Linear's GraphQL API."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import linear_setup as ls  # noqa: E402
import meta_io  # noqa: E402

KEY = "lin_api_secret"


class FakeLinear(unittest.TestCase):
    def setUp(self) -> None:
        self.team = {"id": "T1", "key": "LUC", "name": "Shop", "cyclesEnabled": False, "cycleDuration": 2,
                     "issueEstimationType": "notUsed", "issueEstimationExtended": False,
                     "inheritIssueEstimation": False, "parent": None, "members": {"nodes": [{"id": "u1"}]},
                     "cycles": {"nodes": []}, "states": {"nodes": [
                         {"name": "Todo", "type": "unstarted", "color": "#111"},
                         {"name": "In Progress", "type": "started", "color": "#222"},
                         {"name": "Done", "type": "completed", "color": "#333"}]}}
        self.states: list[dict] = []
        self.updates: list[dict] = []
        self.seen: list = []
        self.error: str | None = None
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".workflow").mkdir()
        self.write_meta({"tracker": {"provider": "linear", "project": {"team_id": "T1"}}})
        env = mock.patch.dict(os.environ, {"LINEAR_API_KEY": KEY})
        env.start()
        self.addCleanup(env.stop)

    def write_meta(self, meta: dict) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json", meta)

    def opener(self, req, timeout=None):
        self.seen.append(req)
        body = json.loads(req.data)
        if self.error:
            return io.BytesIO(json.dumps({"errors": [{"message": self.error}]}).encode())
        if "workflowStateCreate" in body["query"]:
            self.states.append(body["variables"]["input"])
            self.team["states"]["nodes"].append(self.states[-1])
            data = {"workflowStateCreate": {"success": True}}
        elif body["query"].startswith("mutation"):
            change = body["variables"]["input"]
            self.updates.append(change)
            self.team.update(change)
            if change.get("cyclesEnabled"):
                self.team["cycles"] = {"nodes": [
                    {"id": f"c{n}", "number": n, "name": None, "startsAt": f"2027-01-{n:02}", "endsAt": "x", "completedAt": None}
                    for n in (2, 1)]}
            data = {"teamUpdate": {"success": True, "team": self.team}}
        else:
            data = {"team": self.team}
        return io.BytesIO(json.dumps({"data": data}).encode())

    def run_cli(self, *args: str):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ls.main([str(self.root), *args], opener=self.opener)
        self.assertNotIn(KEY, out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_turns_on_cycles_and_estimates_and_returns_the_cycles_in_order(self) -> None:
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.updates, [{"cyclesEnabled": True, "cycleDuration": 2,
                                         "issueEstimationType": "fibonacci", "issueEstimationExtended": True}])
        self.assertEqual([c["number"] for c in json.loads(out)["cycles"]], [1, 2])
        self.assertEqual(self.seen[0].full_url, "https://api.linear.app/graphql")
        self.assertEqual(self.seen[0].get_header("Authorization"), KEY)

    def test_second_run_changes_nothing(self) -> None:
        self.run_cli()
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["change"], {})
        self.assertEqual(len(self.updates), 1)
        self.assertEqual([(s["name"], s["type"]) for s in self.states], [("In Review", "started")])

    def test_a_review_status_under_the_projects_own_name_is_enough(self) -> None:
        self.write_meta({"tracker": {"project": {"team_id": "T1"}}, "scrum": {"states": {"in_review": "Revisione"}}})
        self.team["states"]["nodes"].append({"name": "revisione", "type": "started", "color": "#4"})
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.states, [])

    def test_settings_already_chosen_stay(self) -> None:
        self.team.update(cyclesEnabled=True, cycleDuration=1, issueEstimationType="tShirt")
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.updates, [])
        self.assertEqual(len(json.loads(out)["notes"]), 2)

    def test_a_team_other_people_use_needs_the_users_yes(self) -> None:
        self.team["members"] = {"nodes": [{"id": "u1"}, {"id": "u2"}]}
        code, _, err = self.run_cli()
        self.assertEqual(code, 3)
        self.assertIn("--shared-ok", err)
        self.assertEqual(self.updates, [])
        self.assertEqual(self.run_cli("--shared-ok")[0], 0)
        self.assertEqual(len(self.updates), 1)

    def test_cadence_comes_from_meta_and_dry_run_writes_nothing(self) -> None:
        self.write_meta({"scrum": {"cadence_weeks": 3}})
        code, out, _ = self.run_cli("--team", "T1", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["change"]["cycleDuration"], 3)
        self.assertFalse(json.loads(out)["applied"])
        self.assertEqual(self.updates, [])

    def test_a_sub_team_takes_its_cycles_from_the_parent(self) -> None:
        self.team.update(parent={"name": "Product"}, inheritIssueEstimation=True)
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.updates, [])
        self.assertIn("Product", json.loads(out)["notes"][0])
        self.assertEqual(self.states, [])

    def test_a_refusal_is_reported(self) -> None:
        self.error = "You don't have permission"
        code, _, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("permission", err)

    def test_missing_key_or_team(self) -> None:
        self.write_meta({})
        self.assertEqual(self.run_cli()[0], 2)
        with mock.patch.dict(os.environ):
            del os.environ["LINEAR_API_KEY"]
            self.assertIn("LINEAR_API_KEY", self.run_cli("--team", "T1")[2])
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
