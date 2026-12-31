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

BOTH = ["triage", "fix"]
SHOWN = {"question": "Accendo i lavori automatici?", "options": ["yes=Sì, tutto", "yes=Solo i bug", "later=Più avanti", "no=No"]}


def decide(*a, **k) -> str:
    return jobs.decide(*a, **{**SHOWN, **k})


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
        rules = mock.patch.object(jobs, "rules", lambda job: job in self.installed)
        self.installed = ()
        rules.start()
        self.addCleanup(rules.stop)

    def test_the_level_of_a_job_and_the_model_the_project_chose(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **YES)
        self.assertEqual([(x["level"], x["model"], x["effort"]) for x in jobs.show(self.root, "o/r")], [("standard", "inherit", "default")] * 2)
        (self.root / ".workflow").mkdir()
        row = {"standard": {"model": "model-a", "effort": "medium"}}
        for agents, model in (({"claude": row}, "model-a"), ({"codex": row}, "inherit")):
            (self.root / ".workflow" / "meta.json").write_text(json.dumps({"stack_config": {"work_levels": {"agents": agents}}}))
            self.assertEqual(jobs.show(self.root, "o/r")[0]["model"], model)
        self.assertEqual(jobs.served(self.root, "fix", "github-actions")["model"], "model-a")

    def record(self):
        return json.loads((self.root / jobs.RECORD).read_text())

    def test_nothing_without_a_yes(self):
        self.assertIn("never asked", jobs.todo(self.root))
        for answer, extra in ((None, {}), ("no", {}), ("later", {"until": "the trial"})):
            if answer:
                decide(self.root, answer, "parole", **extra)
            with self.assertRaises(jobs.Refused):
                jobs.show(self.root, "o/n")
            with self.assertRaises(jobs.Refused):
                jobs.created(self.root, "triage", "x", ["schedule"])

    def test_an_answer_that_was_not_offered_is_refused(self):
        for bad in ({"question": " "}, {"options": []}, {"options": ["yes=Sì"]}, {"options": ["later=Dopo", "no=No"]}, {"question": "a@b.it?"}):
            with self.subTest(bad=bad), self.assertRaises(jobs.Refused):
                decide(self.root, "yes", "sì", jobs=BOTH, **YES, **bad)
        decide(self.root, "yes", "sì", jobs=BOTH, **YES)
        self.assertEqual(self.record()["shown"]["question"], SHOWN["question"])

    def test_no_is_silent_and_later_is_not(self):
        decide(self.root, "no", "no")
        self.assertIsNone(jobs.todo(self.root))
        with self.assertRaises(jobs.Refused):
            decide(self.root, "later", "dopo")
        decide(self.root, "later", "dopo", until="the ten-bug trial")
        self.assertIn("the ten-bug trial", jobs.todo(self.root))

    def test_a_yes_stays_open_until_every_trigger_exists(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **YES)
        self.assertIn("triage (new-issue, schedule); fix (schedule, urgent)", jobs.todo(self.root))
        jobs.created(self.root, "triage", "link", ["schedule"])
        self.assertIn("triage (new-issue)", jobs.todo(self.root))
        jobs.created(self.root, "triage", "link", ["schedule", "new-issue"])
        self.assertIn("fix (schedule, urgent)", jobs.todo(self.root))
        jobs.created(self.root, "fix", "link", ["schedule", "urgent"])
        self.assertIsNone(jobs.todo(self.root))
        # the same answer again keeps them; another hour means they have to be changed
        decide(self.root, "yes", "sì", jobs=BOTH, **YES)
        self.assertIsNone(jobs.todo(self.root))
        decide(self.root, "yes", "alle tre", jobs=BOTH, **{**YES, "at": "03:07"})
        self.assertIn("still to create", jobs.todo(self.root))

    def test_where_comes_from_the_tool_or_from_the_user(self):
        with self.assertRaises(jobs.Refused):
            decide(self.root, "yes", "sì", jobs=BOTH, at="02:07", tz="Europe/Rome")
        os.environ["CLAUDECODE"] = "1"
        decide(self.root, "yes", "sì", jobs=BOTH, at="02:07", tz="Europe/Rome")
        self.assertEqual(self.record()["where"], "claude")
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "codex"})
        self.assertEqual(self.record()["where"], "codex")

    def test_the_jobs(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "at": "23:30"})
        triage, fix = jobs.show(self.root, "o/n")
        self.assertEqual((triage["cron"], fix["cron"]),
                         ("CRON_TZ=Europe/Rome 30 23 * * *", "CRON_TZ=Europe/Rome 30 0 * * *"))
        self.assertEqual((triage["also_on"], fix["also_on"]), (jobs.EVENTS["github"], jobs.AFTER_TRIAGE))
        self.assertIn("bug-triage/SKILL.md", triage["prompt"])
        self.assertIn("Never push code", triage["prompt"])
        self.assertIn("never open an issue", triage["prompt"])
        self.assertNotIn("prompt", fix)   # one agent that reads issues and holds a token is not started here
        self.assertIn("GitHub Actions", fix["blocked"])
        with self.assertRaises(jobs.Refused):
            jobs.show(self.root, "o/n; rm")

    def test_another_tracker(self):
        (self.root / ".workflow").mkdir()
        (self.root / ".workflow" / "meta.json").write_text('{"tracker": {"provider": "linear"}}')
        decide(self.root, "yes", "sì", jobs=["triage"], new_issues=False, **YES)
        (triage,) = jobs.show(self.root, "o/n")
        self.assertEqual((triage["also_on"], triage["environment"]), (None, ["LINEAR_API_KEY"]))
        (self.root / ".workflow" / "meta.json").write_text('{"tracker": {"provider": "jira"}}')
        decide(self.root, "yes", "sì", jobs=["triage"], **YES)
        self.assertIn("Jira Automation", jobs.show(self.root, "o/n")[0]["also_on"])
        self.assertIn("triage (new-issue, schedule)", jobs.todo(self.root))
        text = jobs.workflow(self.root, "triage", "i", "a --only-read", "KEY", "a --nothing")
        self.assertNotIn("issues:\n    types", text)     # Jira's rule starts it through workflow_dispatch
        self.assertIn("JIRA_API_TOKEN: ${{ secrets.JIRA_API_TOKEN }}", text)

    def board(self, provider="github"):
        (self.root / ".workflow").mkdir(exist_ok=True)
        (self.root / ".workflow" / "meta.json").write_text(
            json.dumps({"tracker": {"provider": provider, "project": {"repo": "o/n"}}}))

    def test_the_other_jobs_are_asked_only_where_they_fit(self):
        self.board()
        self.assertEqual(jobs.offered(self.root), BOTH)              # the skills that own them are not there yet
        self.installed = ("board", "test")
        self.assertEqual(jobs.offered(self.root), [*BOTH, "board", "test"])
        self.assertIn("the night test of the app", jobs.todo(self.root))
        (self.root / ".workflow" / "meta.json").write_text("{}")
        with self.assertRaisesRegex(jobs.Refused, "not offered here: board"):
            decide(self.root, "yes", "sì", jobs=["board"], **YES)
        with self.assertRaises(jobs.Refused):
            decide(self.root, "yes", "sì", **YES)
        with self.assertRaises(jobs.Refused):
            decide(self.root, "no", "no", jobs=["triage"])

    def test_the_hours_follow_the_triage(self):
        self.board()
        self.installed = ("board", "test")
        decide(self.root, "yes", "sì", jobs=["test", "board", "fix", "triage"], **{**YES, "at": "01:07"})
        got = {x["job"]: x for x in jobs.show(self.root, "o/n")}
        self.assertEqual({k: x["cron"].split()[2] for k, x in got.items()}, {"test": "23", "triage": "1", "fix": "2", "board": "6"})
        self.assertIn("scrum/SKILL.md", got["board"]["prompt"])
        self.assertIn("never test on production", got["test"]["prompt"])
        self.assertIsNone(got["test"]["also_on"])

    def test_an_older_answer_is_asked_about_a_new_job_once(self):
        self.board()
        old = {"answer": "both", "user_said": "sì", "new_issues": True, **YES,
               "created": {"triage": {"on": ["schedule", "new-issue"]}, "fix": {"on": ["schedule"]}}}
        (self.root / ".github").mkdir()
        (self.root / jobs.RECORD).write_text(json.dumps(old))
        self.assertIsNone(jobs.todo(self.root))
        self.installed = ("board",)
        self.assertEqual(jobs.todo(self.root).split(".")[0], "never asked: the morning check of the board")
        with self.assertRaises(jobs.Refused):                        # not a yes for it
            jobs.created(self.root, "board", "link", ["schedule"])
        decide(self.root, "yes", "sì", jobs=[*BOTH, "board"], **YES)
        self.assertIn("claude: board (schedule).", jobs.todo(self.root))      # what already runs is not created again
        decide(self.root, "yes", "no, la board no", jobs=BOTH, **YES)
        self.assertIsNone(jobs.todo(self.root))
        self.installed = ("board", "test")
        self.assertIn("night test", jobs.todo(self.root))
        decide(self.root, "no", "basta")
        self.assertIsNone(jobs.todo(self.root))

    def test_the_board_and_the_test_cannot_push(self):
        self.board("linear")
        self.installed = ("board", "test")
        decide(self.root, "yes", "sì", jobs=["board", "test"], **{**YES, "where": "github-actions"})
        board, test = (jobs.workflow(self.root, x, "i", 'a "$PROMPT"', "KEY") for x in ("board", "test"))
        for text in (board, test):
            self.assertIn("  contents: read\n  issues: write\n", text)
            self.assertIn("persist-credentials: false", text)
            self.assertNotIn("types: [opened]", text)
            self.assertIn("LINEAR_API_KEY", text)
        self.assertNotIn("triage.py", board)
        self.assertIn("  pull-requests: read\n", board)
        self.assertIn("needs_an_agent", board)
        self.assertIn('triage.py" unread --repo "$GITHUB_REPOSITORY" --job test', test)   # from the last night that finished
        self.assertIn("  statuses: write\n", test)
        self.assertIn("fetch-depth: 0", test)

    def test_the_features_at_night_only_where_they_are_on_and_the_job_acts_as_the_user(self):
        self.installed = ("build",)
        config = self.root / ".github" / "feature-build.json"
        config.parent.mkdir()
        for text in (None, "{", '{"mode": "off"}'):
            if text:
                config.write_text(text)
            self.assertNotIn("build", jobs.offered(self.root))
            with self.assertRaises(jobs.Refused):
                decide(self.root, "yes", "sì", jobs=["build"], **YES)
        config.write_text('{"mode": "on"}')
        self.assertIn("planned issues", jobs.todo(self.root))
        decide(self.root, "yes", "sì", jobs=["triage", "build"], **YES)
        got = {x["job"]: x for x in jobs.show(self.root, "o/n")}["build"]
        self.assertEqual((got["name"], got["cron"]), ("night-build o/n", "CRON_TZ=Europe/Rome 7 4 * * *"))
        self.assertIn("feature-build/SKILL.md", got["prompt"])
        self.assertIn("Never merge", got["prompt"])
        decide(self.root, "yes", "sì", jobs=["triage", "build"], **{**YES, "where": "github-actions"})
        self.assertIn("agents' own App", {x["job"]: x for x in jobs.show(self.root, "o/n")}["build"]["blocked"])
        with self.assertRaisesRegex(jobs.Refused, "agents_app.py"):
            jobs.workflow(self.root, "build", "i", "a", "KEY")

    def app(self, **more):
        (self.root / ".github").mkdir(exist_ok=True)
        (self.root / ".github" / "feature-build.json").write_text('{"mode": "on"}')
        (self.root / ".github" / "agents-app.json").write_text(json.dumps(
            {"answer": "yes", "app": {"slug": "s", "client_id": "Iv23abc", "key_in": "environment", "connected_at": "x", **more}}))

    def test_with_the_app_bugs_and_features_work_in_the_same_place(self):
        self.installed = ("build",)
        self.app()
        decide(self.root, "yes", "sì", jobs=["triage", "fix", "build"], **{**YES, "where": "github-actions"})
        self.assertFalse([x["job"] for x in jobs.show(self.root, "o/n") if "blocked" in x])
        try:
            import yaml
        except ImportError:
            self.skipTest("no yaml")
        go = lambda: yaml.safe_load(jobs.workflow(self.root, "build", "i", "a --work", "KEY", prepare="npm ci", second="a --deep"))  # noqa: E731
        got = go()
        self.assertEqual(got["permissions"], {})
        for name, job in got["jobs"].items():
            text = json.dumps(job)
            agent = "a --work <" in text or "a --deep <" in text
            self.assertEqual(agent, name in ("build", "read"))
            self.assertEqual("AGENTS_APP_KEY" in text, name == "propose")      # the key of the App: one job, and no agent in it
            self.assertEqual(job.get("environment"), "agents" if name == "propose" else None)
            self.assertEqual("npm ci" in text, agent)                           # nor anything that runs the project's code
            self.assertEqual(text.count("actions/checkout"), text.count('"persist-credentials": false'))
            if agent:
                self.assertEqual(job["permissions"], {"contents": "read"})
                self.assertNotIn("GH_TOKEN", text)
                self.assertNotIn("github.token", text)
            else:
                self.assertNotIn("secrets.KEY", text)
        self.assertIn("/out/answer", json.dumps(got["jobs"]["settle"]))          # what an agent was next to covers none of ours
        with self.assertRaises(jobs.Refused):
            jobs.workflow(self.root, "build", "i", "a --yolo", "KEY")
        self.app(key_in="repository")                                           # a private repository on the free plan has no environments
        self.assertNotIn("environment", go()["jobs"]["propose"])
        self.app(client_id="x\n  evil: y")
        with self.assertRaisesRegex(jobs.Refused, "client id"):
            go()
        self.assertNotIn("AGENTS_APP_KEY", jobs.workflow(self.root, "fix", "i", "a", "KEY"))   # a stranger's words: a person looks before it runs

    def test_the_security_review_reads_and_never_in_a_public_log(self):
        self.board()
        self.installed = ("security",)
        self.assertIn("nightly security review", jobs.todo(self.root))
        decide(self.root, "yes", "sì", jobs=["triage", "security"], **{**YES, "where": "github-actions"})
        got = {x["job"]: x for x in jobs.show(self.root, "o/n")}["security"]
        self.assertEqual((got["cron"].split()[2], got["also_on"]), ("23", None))
        self.assertIn("app-security/SKILL.md", got["prompt"])
        text = jobs.workflow(self.root, "security", "i", 'a "$PROMPT"', "KEY")
        self.assertIn("  contents: read\n  issues: write\n  statuses: write\n", text)
        self.assertLess(text.index("exit 1"), text.index("unread --repo"))
        self.assertIn("--jq .private", text)
        self.assertIn("fetch-depth: 0", text)
        self.assertIn("persist-credentials: false", text)
        self.installed = ()
        with self.assertRaises(jobs.Refused):
            decide(self.root, "yes", "sì", jobs=["security"], **YES)

    def test_the_published_version_is_proposed_once_there_is_one(self):
        (self.root / ".workflow").mkdir()
        path = self.root / ".workflow" / "meta.json"
        path.write_text('{"phase": "module_added"}')
        decide(self.root, "yes", "sì", jobs=["triage"], new_issues=False, **YES)
        jobs.created(self.root, "triage", "link", ["schedule"])
        self.assertIsNone(jobs.todo(self.root))
        path.write_text('{"phase": "deployed"}')
        self.installed = ("live",)
        self.assertIn("never asked: the check of the published version", jobs.todo(self.root))
        decide(self.root, "yes", "no, è un prototipo", jobs=["triage"], new_issues=False, **YES)
        self.assertIsNone(jobs.todo(self.root))

    def test_every_job_can_have_its_own_hours(self):
        self.installed = ("live",)
        go = lambda **when: decide(self.root, "yes", "sì", jobs=[*BOTH, "live"], when=when, **YES)  # noqa: E731
        cron = lambda: {x["job"]: x["cron"].split(" ", 1)[1] for x in jobs.show(self.root, "o/n")}  # noqa: E731
        go()
        self.assertEqual(cron(), {"triage": "7 2 * * *", "fix": "7 3 * * *", "live": "7 1 * * *"})
        for job in (*BOTH, "live"):
            jobs.created(self.root, job, "link", ["schedule", "new-issue", "urgent"])
        go(live="07:15,19:15 mon-fri")
        self.assertEqual(cron()["live"], "15 7,19 * * 1-5")
        self.assertEqual(jobs.todo(self.root).split(". ")[0],      # only the job that moved has to be changed
                         "the user said yes, still to create on claude: live (schedule, always on github-actions)")
        go(live="04:00 mon,thu")
        self.assertEqual(cron()["live"], "0 4 * * 1,4")
        for bad in ("7:15", "07:15,19:30", "07:15 lun", "07:15 sat-sun", "* * * * *", ""):
            if bad:
                with self.assertRaises(jobs.Refused, msg=bad):
                    go(live=bad)
        with self.assertRaises(jobs.Refused):
            decide(self.root, "yes", "sì", jobs=["triage"], when={"live": "07:15"}, **YES)

    def test_the_production_workflow_has_no_agent(self):
        go = lambda **x: jobs.live_workflow(self.root, **{**dict(  # noqa: E731
            url="https://shop.example", install="npm ci", run="npx playwright test", junit="live.xml",
            secrets=["LIVE_PASSWORD"]), **x})
        with self.assertRaises(jobs.Refused):
            go()
        decide(self.root, "yes", "sì", jobs=["live"], at="02:07", tz="Europe/Rome")
        self.assertEqual(self.record()["where"], "github-actions")
        self.assertNotIn("ref:", go())
        self.board("linear")
        meta = json.loads((self.root / ".workflow" / "meta.json").read_text())
        meta["stack_config"] = {"git_flow": {"model": "git-flow", "main": "main"}}
        (self.root / ".workflow" / "meta.json").write_text(json.dumps(meta))
        text = go()
        self.assertIn('ref: "main"', text)                         # the tests of what is published, not of develop
        self.assertIn("  contents: read\n  issues: write\n", text)
        for name in ("LIVE_PASSWORD", "LINEAR_API_KEY"):
            self.assertIn(f"{name}: ${{{{ secrets.{name} }}}}", text)
        self.assertNotIn("PROMPT", text)
        for bad in ({"url": "http://localhost:3000"}, {"url": "https://a.it/'; x"}, {"run": "a 'b'"}, {"secrets": ["p-1"]}):
            with self.assertRaises(jobs.Refused):
                go(**bad)

    def test_the_second_agent_has_its_own_command_and_each_outcome_says_who(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "github-actions"})
        a, b = "standard:claude/m[x=1]/medium", "deep:claude/big/high"
        text = jobs.workflow(self.root, "triage", "i", "a --files", "KEY", "a --nothing", second="a --big", by=a, second_by=b)
        self.assertEqual((text.count("a --big <"), text.count("a --files <")), (1, 1))
        self.assertEqual(text.count(f"--by '{a}' --second-by '{b}'"), 2)
        self.assertIn(f"--by '{a}'", jobs.workflow(self.root, "fix", "i", "a --files", "KEY", by=a))
        with self.assertRaisesRegex(jobs.Refused, "--second"):
            jobs.workflow(self.root, "triage", "i", "a", "KEY", "a -n", second="a --yolo")

    def split(self, job, **kw):
        import yaml
        return yaml.safe_load(jobs.workflow(self.root, job, "npm i -g agent", "agent -p --work", "KEY", **kw))

    def test_who_reads_an_issue_holds_no_token_and_who_holds_one_runs_no_agent(self):
        with self.assertRaises(jobs.Refused):
            jobs.workflow(self.root, "triage", "i", "a", "KEY", "a")
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "github-actions"})
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("no yaml")
        (self.root / ".github" / "git-flow").mkdir()
        for flow in (False, True):
            if flow:
                (self.root / ".github" / "git-flow" / "config.json").write_text("{}")
            for got in (self.split("triage", read="agent -p --nothing"), self.split("fix", prepare="npm ci")):
                self.assertEqual(got["permissions"], {})
                agents = 0
                for name, job in got["jobs"].items():
                    text = json.dumps(job)
                    if "agent -p" in text:
                        agents += 1
                        self.assertNotIn("GH_TOKEN", text, name)
                        self.assertNotIn("github.token", text, name)
                        self.assertIn(job["permissions"], ({}, {"contents": "read"}))
                        self.assertNotIn('"persist-credentials": true', text)
                        self.assertEqual(text.count("actions/checkout"), text.count('"persist-credentials": false'))
                    else:
                        self.assertNotIn("secrets.KEY", text, name)
                self.assertEqual(agents, 3 if "read" in got["jobs"] else 1)
        triage = jobs.workflow(self.root, "triage", "i", "a --files", "KEY", "a --nothing")
        self.assertIn("types: [opened]", triage)
        self.assertIn("'triage: needs info'", triage)
        self.assertIn("'triage: set aside'", triage)   # a person's yes starts it
        self.assertNotIn("contents: write", triage)
        fix = jobs.workflow(self.root, "fix", "i", "a", "KEY")
        self.assertEqual(set(jobs.re.findall(r"secrets\.(\w+)", fix)), {"KEY"})   # another token would start the CI by itself
        self.assertIn("  workflow_run:\n    workflows: [bug-triage]", fix)
        self.assertIn("--urgent", fix)
        self.assertNotIn("fix.py merge", fix)
        self.assertIn("cron: '7 3 * * *'\n      timezone: \"Europe/Rome\"", fix)
        decide(self.root, "yes", "sì, solo di notte", jobs=BOTH, urgent=False, **{**YES, "where": "github-actions"})
        self.assertNotIn("workflow_run", jobs.workflow(self.root, "fix", "i", "a", "KEY"))

    def test_a_limit_of_turns_only_where_the_agent_has_one(self):
        self.assertEqual(jobs.capped("claude -p --model m", "fix"), ("claude -p --max-turns 200 --output-format json --model m", 200))
        self.assertEqual(jobs.capped('claude --model m -p "$PROMPT"', "test")[0], 'claude --model m -p --max-turns 500 --output-format json "$PROMPT"')
        self.assertEqual(jobs.capped("claude -p --max-turns 7 --output-format text", "fix"), ("claude -p --max-turns 7 --output-format text", 7))
        for other in ("codex exec --sandbox read-only -", "claude-like -p", "agent -p"):
            self.assertEqual(jobs.capped(other, "fix"), (other, None))
        self.assertEqual(jobs.capped("claude -p", "read"), ("claude -p", None))      # no tools: one turn
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "github-actions"})
        text = jobs.workflow(self.root, "triage", "i", "claude -p --tools Read", "KEY", 'claude -p --tools ""')
        self.assertEqual((text.count("--max-turns 40"), text.count("--cap 40")), (2, 2))
        self.assertIn('claude -p --tools "" <', text)

    def ran(self, job: dict, agent: str, before: str = "") -> tuple:
        """The steps of the workflow from the agent on, run for real, with a made-up agent."""
        import subprocess
        tmp = self.root / "tmp"
        (tmp / "out").mkdir(parents=True)
        for x in ("dev-flow", "dev-flow-after"):
            (tmp / x).symlink_to(Path(jobs.__file__).resolve().parents[2])
        (tmp / "out" / "7.fix.md").write_text("packet")
        (tmp / "claude").write_text(f"#!/bin/bash\n{agent}\n")
        (tmp / "claude").chmod(0o755)
        env = {**os.environ, "RUNNER_TEMP": str(tmp), "PATH": f"{tmp}:{os.environ['PATH']}", "KEY": "k", "GITHUB_REPOSITORY": "o/n"}
        steps, went, said = job["steps"], "", ""
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        for s in steps[next(k for k, s in enumerate(steps) if s.get("id") == "agent"):]:
            if "run" not in s or "git clone" in s["run"] or went == "failure" and "always()" not in s.get("if", ""):
                continue
            run = s["run"].replace("${{ matrix.bug.n }}", "7").replace("${{ steps.agent.outcome }}", went)
            r = subprocess.run(["bash", "-e", "-c", run], cwd=self.root, env=env, capture_output=True, text=True)
            said += r.stdout + r.stderr
            if s.get("id") == "agent":
                went = "failure" if r.returncode else "success"
            else:
                self.assertEqual(r.returncode, 0, r.stderr)
        return went, sorted(x.name for x in (tmp / "out" / "7").iterdir()), said, tmp / "out" / "7" / "ended"

    def test_an_agent_at_its_limit_leaves_why_and_never_half_a_fix(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "github-actions"})
        try:
            import yaml
        except ImportError:
            self.skipTest("no yaml")
        job = yaml.safe_load(jobs.workflow(self.root, "fix", "i", "claude -p --x", "KEY"))["jobs"]["fix"]
        self.assertLess(next(s for s in job["steps"] if s.get("id") == "agent")["timeout-minutes"], job["timeout-minutes"])
        went, files, said, ended = self.ran(job, """echo half > code.ts; echo '{}' > .fix.json
echo '{"type":"result","subtype":"error_max_turns","is_error":true,"num_turns":201}'; exit 1""")
        self.assertEqual((went, files), ("failure", ["ended"]))
        self.assertEqual(json.loads(ended.read_text()), {"why": "turns", "turns": 201})
        self.assertIn('"turns": 201, "cap": 200, "why": "turns"', said)

    def test_an_agent_that_finishes_leaves_its_fix_and_its_turns(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "github-actions"})
        try:
            import yaml
        except ImportError:
            self.skipTest("no yaml")
        job = yaml.safe_load(jobs.workflow(self.root, "fix", "i", "claude -p --x", "KEY"))["jobs"]["fix"]
        went, files, said, ended = self.ran(job, """echo whole > code.ts; echo '{"a": 1}' > .fix.json
echo '{"type":"result","subtype":"success","is_error":false,"num_turns":12,"result":"done"}'""")
        self.assertEqual((went, files), ("success", ["ended", "fix.json", "fix.patch"]))
        self.assertEqual(json.loads(ended.read_text()), {"why": None, "turns": 12})

    def test_the_turns_of_the_runs_are_read_back(self):
        note = lambda n, why=None: [{"title": "agent-turns", "message": json.dumps({"job": "fix", "turns": n, "cap": 200, "why": why})}, {"title": "x", "message": "y"}]  # noqa: E731
        notes = {1: note(30), 2: note(201, "turns"), 3: note(50)}

        def api(method, path):
            if "/annotations" in path:
                return notes[int(path.split("/")[4])]
            if "/jobs" in path:
                return {"jobs": [{"id": int(path.split("/")[5]), "conclusion": "success"}, {"id": 99, "conclusion": "skipped"}]}
            return {"workflow_runs": [{"id": k, "name": "bug-fix"} for k in notes] + [{"id": 9, "name": "ci"}]}
        self.assertIn("fix\t3\t50\t201\t200\t1 turns", jobs.turns("o/n", api))
        self.assertIn("no agent", jobs.turns("o/n", lambda m, p: {"workflow_runs": []}))

    def test_an_agent_with_its_limits_taken_away_is_refused(self):
        decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, "where": "github-actions"})
        for bad in ("claude --dangerously-skip-permissions", "claude --permission-mode bypassPermissions", "codex exec --yolo",
                    "codex exec --sandbox danger-full-access", 'a "$PROMPT"', "a\nb"):
            with self.assertRaises(jobs.Refused):
                jobs.workflow(self.root, "fix", "i", bad, "KEY")
            with self.assertRaises(jobs.Refused):
                jobs.workflow(self.root, "triage", "i", "a", "KEY", bad)
        for bad in (("i", "a", "sk-123", "a"), ("i\nx", "a", "KEY", "a"), ("i", "a", "KEY", None)):
            with self.assertRaises(jobs.Refused):
                jobs.workflow(self.root, "triage", *bad)

    def test_refusals(self):
        for bad in ({"at": "2"}, {"at": "24:00"}, {"tz": None}):
            with self.assertRaises(jobs.Refused):
                decide(self.root, "yes", "sì", jobs=BOTH, **{**YES, **bad})
        with self.assertRaises(jobs.Refused):
            decide(self.root, "no", "no, scrivi a a@b.it")
        os.environ["BUG_TRIAGE_UNATTENDED"] = "1"
        with self.assertRaises(jobs.Refused):
            decide(self.root, "yes", "sì", jobs=BOTH, **YES)

    def test_the_board_job_says_that_nobody_is_there(self):   # any scheduler: plan.py apply refuses only when it is told
        self.assertIn("BUG_TRIAGE_UNATTENDED=1", jobs.PROMPTS["board"])

    def test_the_record_a_project_already_has_is_read_and_renamed_at_the_next_answer(self):
        old = self.root / ".github" / "bug-jobs.json"
        old.parent.mkdir()
        decide(self.root, "yes", "sì", jobs=["triage"], new_issues=False, **YES)
        jobs.created(self.root, "triage", "link", ["schedule"])
        (self.root / jobs.RECORD).rename(old)
        self.assertIsNone(jobs.todo(self.root))                      # what runs goes on running, nobody is asked again
        decide(self.root, "yes", "anche le correzioni", jobs=BOTH, new_issues=False, **YES)
        self.assertFalse(old.exists())
        self.assertEqual(self.record()["created"], {"triage": {"ref": "link", "on": ["schedule"]}})

    def test_a_broken_record_is_not_a_missing_answer(self):
        (self.root / ".github").mkdir()
        for text in ("{", "[]", '{"answer": "maybe"}', '{"answer": "yes"}', '{"answer": "yes", "jobs": ["x"]}'):
            (self.root / jobs.RECORD).write_text(text)
            with self.assertRaises(jobs.Refused):
                jobs.todo(self.root)


if __name__ == "__main__":
    unittest.main()
