"""Tests for jobs.py: nothing is created without a yes, and an unanswered or unfinished step is never silent."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobs  # noqa: E402

YES = {"where": "claude", "at": "02:07", "tz": "Europe/Rome"}


class Jobs(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDECODE", "BUG_TRIAGE_UNATTENDED"):
            os.environ.pop(k, None)

    def record(self):
        return json.loads((self.root / jobs.RECORD).read_text())

    def test_nothing_without_a_yes(self):
        self.assertIn("never asked", jobs.todo(self.root))
        for answer, extra in ((None, {}), ("no", {}), ("later", {"until": "the trial"})):
            if answer:
                jobs.decide(self.root, answer, "parole", **extra)
            with self.assertRaises(jobs.Refused):
                jobs.show(self.root, "o/n")
            with self.assertRaises(jobs.Refused):
                jobs.created(self.root, "triage", "x", ["schedule"])

    def test_no_is_silent_and_later_is_not(self):
        jobs.decide(self.root, "no", "no")
        self.assertIsNone(jobs.todo(self.root))
        with self.assertRaises(jobs.Refused):
            jobs.decide(self.root, "later", "dopo")
        jobs.decide(self.root, "later", "dopo", until="the ten-bug trial")
        self.assertIn("the ten-bug trial", jobs.todo(self.root))

    def test_a_yes_stays_open_until_every_trigger_exists(self):
        jobs.decide(self.root, "both", "sì", **YES)
        self.assertIn("triage (new-issue, schedule); fix (schedule)", jobs.todo(self.root))
        jobs.created(self.root, "triage", "link", ["schedule"])
        self.assertIn("triage (new-issue)", jobs.todo(self.root))
        jobs.created(self.root, "triage", "link", ["schedule", "new-issue"])
        self.assertIn("fix (schedule)", jobs.todo(self.root))
        jobs.created(self.root, "fix", "link", ["schedule"])
        self.assertIsNone(jobs.todo(self.root))
        # the same answer again keeps them; another hour means they have to be changed
        jobs.decide(self.root, "both", "sì", **YES)
        self.assertIsNone(jobs.todo(self.root))
        jobs.decide(self.root, "both", "alle tre", **{**YES, "at": "03:07"})
        self.assertIn("still to create", jobs.todo(self.root))

    def test_where_comes_from_the_tool_or_from_the_user(self):
        with self.assertRaises(jobs.Refused):
            jobs.decide(self.root, "both", "sì", at="02:07", tz="Europe/Rome")
        os.environ["CLAUDECODE"] = "1"
        jobs.decide(self.root, "both", "sì", at="02:07", tz="Europe/Rome")
        self.assertEqual(self.record()["where"], "claude")
        jobs.decide(self.root, "both", "sì", **{**YES, "where": "codex"})
        self.assertEqual(self.record()["where"], "codex")

    def test_the_jobs(self):
        jobs.decide(self.root, "both", "sì", **{**YES, "at": "23:30"})
        triage, fix = jobs.show(self.root, "o/n")
        self.assertEqual((triage["cron"], fix["cron"]),
                         ("CRON_TZ=Europe/Rome 30 23 * * *", "CRON_TZ=Europe/Rome 30 0 * * *"))
        self.assertEqual((triage["also_on"], fix["also_on"]), ("issue opened", None))
        self.assertIn("bug-triage/SKILL.md", triage["prompt"])
        self.assertIn("Never push code", triage["prompt"])
        self.assertIn(".github/bug-fix.json", fix["prompt"])
        with self.assertRaises(jobs.Refused):
            jobs.show(self.root, "o/n; rm")

    def test_another_tracker(self):
        (self.root / ".workflow").mkdir()
        (self.root / ".workflow" / "meta.json").write_text('{"tracker": {"provider": "linear"}}')
        jobs.decide(self.root, "triage", "sì", new_issues=False, **YES)
        (triage,) = jobs.show(self.root, "o/n")
        self.assertEqual((triage["also_on"], triage["environment"]), (None, ["LINEAR_API_KEY"]))
        (self.root / ".workflow" / "meta.json").write_text('{"tracker": {"provider": "jira"}}')
        jobs.decide(self.root, "triage", "sì", **YES)
        self.assertIn("Jira Automation", jobs.show(self.root, "o/n")[0]["also_on"])
        self.assertIn("triage (new-issue, schedule)", jobs.todo(self.root))
        text = jobs.workflow(self.root, "triage", "i", 'a "$PROMPT"', "KEY")
        self.assertNotIn("issues:\n    types", text)     # Jira's rule starts it through workflow_dispatch
        self.assertIn("steps.work", text)
        self.assertIn("JIRA_API_TOKEN: ${{ secrets.JIRA_API_TOKEN }}", text)

    def test_the_workflow_for_any_agent(self):
        with self.assertRaises(jobs.Refused):
            jobs.workflow(self.root, "triage", "i", 'a "$PROMPT"', "KEY")
        jobs.decide(self.root, "both", "sì", **{**YES, "where": "github-actions"})
        go = lambda job: jobs.workflow(self.root, job, "npm i -g agent", 'agent -p "$PROMPT"', "KEY")  # noqa: E731
        triage, fix = go("triage"), go("fix")
        self.assertIn("  contents: read\n  issues: write\n", triage)
        self.assertNotIn("contents: write", triage)
        self.assertIn("persist-credentials: false", triage)
        self.assertNotIn("BUG_FIX_TOKEN", triage)
        self.assertIn("types: [opened]", triage)
        self.assertNotIn("types: [opened]", fix)
        self.assertIn("cron: '7 3 * * *'\n      timezone: \"Europe/Rome\"", fix)
        self.assertIn("BUG_FIX_TOKEN", fix)
        for bad in (("i", "agent -p", "KEY"), ("i", 'a "$PROMPT"', "sk-123"), ("i\nx", 'a "$PROMPT"', "KEY")):
            with self.assertRaises(jobs.Refused):
                jobs.workflow(self.root, "triage", *bad)
        try:
            import yaml
        except ImportError:
            return
        for text in (triage, fix):
            steps = next(iter(yaml.safe_load(text)["jobs"].values()))["steps"]
            self.assertEqual(steps[-1]["run"], 'agent -p "$PROMPT"')
            self.assertEqual(steps[-1]["if"], "steps.work.outputs.any == 'yes'")

    def test_refusals(self):
        for bad in ({"at": "2"}, {"at": "24:00"}, {"tz": None}):
            with self.assertRaises(jobs.Refused):
                jobs.decide(self.root, "both", "sì", **{**YES, **bad})
        with self.assertRaises(jobs.Refused):
            jobs.decide(self.root, "no", "no, scrivi a a@b.it")
        os.environ["BUG_TRIAGE_UNATTENDED"] = "1"
        with self.assertRaises(jobs.Refused):
            jobs.decide(self.root, "both", "sì", **YES)

    def test_a_broken_record_is_not_a_missing_answer(self):
        (self.root / ".github").mkdir()
        for text in ("{", "[]", '{"answer": "maybe"}'):
            (self.root / jobs.RECORD).write_text(text)
            with self.assertRaises(jobs.Refused):
                jobs.todo(self.root)


if __name__ == "__main__":
    unittest.main()
