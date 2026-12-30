"""Tests for github_sync.py, against a fake `gh` on PATH that logs every call."""

from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import github_sync as gs  # noqa: E402
import meta_io  # noqa: E402
import tasks_file  # noqa: E402
from task_key import task_key  # noqa: E402

TASKS = """# Tasks

## Epic: Auth (US-1)

- [ ] **Login** — the form signs a user in
  - Estimated: 4h
  - Priority: P1
- [ ] **Logout** — ends the session
  - Estimated: 2-3d
- [x] **Done already** — shipped

## Non-goals

- [ ] **Not work** — never created
"""

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
d = os.environ["FAKE_GH_DIR"]
_, _, method, path, *rest = sys.argv[1:]     # gh api -X METHOD path [--input -]
body = json.load(sys.stdin) if rest else None
with open(os.path.join(d, "calls.log"), "a") as f:
    f.write(json.dumps([method, path, body]) + "\n")
name = path.partition("?")[0].rsplit("/", 1)[1]
if method == "GET":
    if name == "milestones" and os.environ.get("FAKE_GH_MILESTONES_FAIL"):
        sys.stderr.write("HTTP 500\n"); sys.exit(1)
    if name.isdigit() and "/issues/" in path:
        print(os.environ["FAKE_GH_ISSUE"]); sys.exit()
    if "&labels=" in path:
        print(json.dumps([{"number": 7}, {"number": 8}, {"number": 9, "pull_request": {}}])); sys.exit()
    all_ = [{"name": n} for n in json.loads(os.environ.get("FAKE_GH_LABELS", "[]"))] if name == "labels" else \
           [{"title": t, "number": i, "state": "closed" if t.startswith("Old") else "open"} for i, t in enumerate(json.loads(os.environ.get("FAKE_GH_MILESTONES", "[]")), 1)]
    page = int(path.rsplit("page=", 1)[1])
    print(json.dumps(all_[(page - 1) * 100:page * 100]))
elif name == "issues":
    counter = os.path.join(d, "n")
    n = int(open(counter).read()) if os.path.exists(counter) else 100
    fail_on = int(os.environ.get("FAKE_GH_FAIL_ON", "0"))
    if fail_on and n - 99 == fail_on:
        sys.stderr.write("HTTP 502\n"); sys.exit(1)
    open(counter, "w").write(str(n + 1))
    print(json.dumps({"number": n}))
else:
    print(json.dumps({"number": 7}))
'''


class Sync(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.root = self.dir / "proj"
        (self.root / ".workflow").mkdir(parents=True)
        (self.root / ".workflow/tasks.md").write_text(TASKS, encoding="utf-8")
        meta_io.write_json(self.root / ".workflow/meta.json", {"phase": "tasks_split", "tracker": {"provider": "github"}})
        bin_ = self.dir / "bin"
        bin_.mkdir()
        gh = bin_ / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.env = {"PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "FAKE_GH_DIR": str(self.dir)}
        self._saved = {k: os.environ.get(k) for k in ("PATH", "FAKE_GH_DIR", "FAKE_GH_LABELS", "FAKE_GH_FAIL_ON",
                                                     "FAKE_GH_MILESTONES")}
        os.environ.update(self.env)

    def tearDown(self) -> None:
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def run_sync(self, *extra: str) -> int:
        return gs.main([str(self.root), "--repo", "o/r", "--pause", "0", "--epic", "Auth=auth", *extra])

    def calls(self) -> list[list[str]]:
        log = self.dir / "calls.log"
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    def writes(self) -> list[list[str]]:
        return [c for c in self.calls() if c[0] != "GET"]

    def made(self, what: str) -> list[dict]:
        return [body for method, path, body in self.calls() if (method, path) == ("POST", f"repos/o/r/{what}")]

    def issue_map(self) -> dict:
        return meta_io.read_meta(self.root / ".workflow/meta.json")["tracker"].get("issue_map", {})

    def test_a_renamed_task_is_not_created_twice(self) -> None:
        self.run_sync()
        path = self.root / ".workflow/tasks.md"
        path.write_text(TASKS.replace("**Login**", "**Sign in**"), encoding="utf-8")
        before = len(self.writes())
        self.assertEqual(self.run_sync(), 0)
        self.assertEqual(len(self.writes()), before)
        new = task_key("- [ ] **Sign in** — x")
        self.assertNotIn(new, self.issue_map())
        self.run_sync("--new", new)
        self.assertIn(new, self.issue_map())

    def write_tasks(self, text: str) -> None:
        (self.root / ".workflow/tasks.md").write_text(text, encoding="utf-8")

    def test_setup_tasks_written_as_the_model_writes_them_are_created(self) -> None:
        # issue 165: only the lines with ` — ` were read, and 5 tasks of 65 never reached GitHub
        model = (HERE.parents[1] / "prd-to-tasks" / "SKILL.md").read_text(encoding="utf-8")
        setup = [l for l in model.splitlines() if l.startswith("- [ ] **") and "*(addressed by" in l]
        self.assertGreater(len(setup), 1)
        text = "## Setup\n\n" + "\n".join(setup) + "\n- [ ] **Bare title**\n- [ ] **Dash and nothing** —\n" + TASKS
        self.write_tasks(text)
        self.assertEqual(self.run_sync(), 0)
        issues = {i["title"]: i for i in self.made("issues")}
        self.assertEqual(len(issues), len(setup) + 4)
        self.assertIn("addressed by", issues["Configure Drizzle + Neon"]["body"])
        self.assertIn("type: setup", issues["Bare title"]["labels"])
        self.assertFalse(issues["Dash and nothing"]["body"].startswith("—"))
        self.assertEqual(set(self.issue_map()), {k for k, t in tasks_file.tasks(text).items() if t["title"] != "Done already"})

    def test_an_open_checkbox_nobody_can_read_stops_with_its_line(self) -> None:
        for bad in ("- [ ] Login without bold", "* [ ] **Star**", "- [] **No space**", " - [ ] **Indented by one**"):
            with self.subTest(bad):
                self.write_tasks("## Epic: Auth\n\n- [ ] **Good** — yes\n" + bad + "\n")
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(self.run_sync(), 2)
                self.assertIn("line 4", err.getvalue())
                self.assertEqual(self.calls(), [])

    def test_a_task_under_no_heading_stops_too(self) -> None:
        self.write_tasks("# Tasks\n\n- [ ] **Lost** — no epic\n\n" + TASKS)
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(self.run_sync(), 2)
        self.assertIn("line 3", err.getvalue())

    def test_what_is_not_open_work_neither_stops_nor_is_created(self) -> None:
        self.write_tasks(TASKS.replace("- [x] **Done", "- [ ] ~~**Cut** — x~~ cut 2026-12-01: no\n- [ ] ~~Cut, no bold~~\n- [X] done\n- [x] **Done")
                         .replace("  - Priority: P1", "  - Priority: P1\n  - [ ] a detail") + "- [ ] not bold either\n")
        self.assertEqual(self.run_sync(), 0)
        self.assertEqual([i["title"] for i in self.made("issues")], ["Login", "Logout"])
        self.assertIn("- [ ] a detail", self.made("issues")[0]["body"])

    def test_dry_run_calls_nothing_that_writes(self) -> None:
        self.assertEqual(self.run_sync("--dry-run"), 0)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.issue_map(), {})

    def test_creates_missing_issues_and_records_them_by_task_key(self) -> None:
        self.assertEqual(self.run_sync(), 0)
        self.assertEqual([c["title"] for c in self.made("issues")], ["Login", "Logout"])
        self.assertEqual(self.issue_map(), {task_key("- [ ] **Login** — x"): "#100", task_key("- [ ] **Logout** — x"): "#101"})

    def test_a_rerun_creates_nothing(self) -> None:
        self.run_sync()
        before = len(self.made("issues"))
        self.assertEqual(self.run_sync(), 0)
        self.assertEqual(len(self.made("issues")), before)

    def test_existing_labels_are_reused(self) -> None:
        os.environ["FAKE_GH_LABELS"] = json.dumps(["priority: P1", "Epic: Auth"])
        self.run_sync()
        made = [c["name"] for c in self.made("labels")]
        self.assertNotIn("priority: P1", made)
        self.assertFalse(any(m.lower() == "epic: auth" for m in made), made)
        login = next(c for c in self.made("issues") if c["title"] == "Login")
        self.assertIn("Epic: Auth", login["labels"])   # the repo's own spelling

    def bare(self, *args: str) -> tuple[int, str]:
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = gs.main([str(self.root), "--repo", "o/r", "--pause", "0", *args])
        return code, err.getvalue()

    def test_an_epic_in_another_language_is_named_once(self) -> None:
        path = self.root / ".workflow/tasks.md"
        path.write_text(TASKS.replace("Epic: Auth", "Epic: Comprare"), encoding="utf-8")
        code, err = self.bare()
        self.assertEqual((code, self.writes()), (2, []))
        self.assertIn('--epic "Comprare=…"', err)
        for bad in ("Comprare=", "Comprare=qualità", "Vendere=selling", "buying"):
            self.assertEqual(self.bare("--epic", bad)[0], 2, bad)
        self.assertEqual(self.bare("--epic", "Comprare=Buying")[0], 0)
        self.assertIn("epic: buying", self.made("issues")[0]["labels"])
        path.write_text(path.read_text(encoding="utf-8").replace("## Non-goals", "- [ ] **Pay** — by card\n\n## Non-goals"),
                        encoding="utf-8")
        self.assertEqual(self.bare()[0], 0)   # said once

    def test_every_label_it_makes_is_english_and_none_is_an_area(self) -> None:
        self.run_sync()
        made = [c["name"] for c in self.made("labels")]
        self.assertEqual({m.split(":")[0] for m in made}, {"epic", "type", "estimate", "priority"})
        self.assertFalse(any("area" in n or "tipo" in n for n, _ in gs.TYPES.values()))

    def test_old_labels_are_renamed_before_anything_else(self) -> None:
        os.environ["FAKE_GH_LABELS"] = json.dumps(["area: auth", "area: checkout", "tipo: pagina", "bug"])
        code, err = self.bare("--epic", "Auth=auth")
        self.assertEqual((code, self.writes()), (2, []))
        self.assertIn("--rename-labels", err)
        self.assertEqual(self.bare("--rename-labels")[0], 2)   # the epic has no English name yet
        self.assertEqual(self.bare("--rename-labels", "--epic", "Auth=sign in", "--dry-run")[0], 0)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.bare("--rename-labels", "--epic", "Auth=sign in")[0], 0)
        self.assertEqual([(path, body["new_name"]) for _, path, body in self.writes()],
                         [("repos/o/r/labels/tipo%3A%20pagina", "type: page"),
                          ("repos/o/r/labels/area%3A%20auth", "epic: sign in")])   # checkout is the bugs'
        self.assertEqual(self.issue_map(), {})

    def test_an_area_may_share_the_name_of_an_epic(self) -> None:
        os.environ["FAKE_GH_LABELS"] = json.dumps(["area: auth", "epic: auth"])
        self.assertEqual(self.bare()[0], 0)

    def test_estimate_and_priority_labels(self) -> None:
        self.run_sync()
        by_title = {c["title"]: c["labels"] for c in self.made("issues")}
        self.assertIn("estimate: 2", by_title["Login"])     # 4h → half a day → 2
        self.assertIn("priority: P1", by_title["Login"])
        self.assertIn("estimate: 5", by_title["Logout"])    # 2-3 days → 5
        self.assertIn("priority: P2", by_title["Logout"])   # the default

    def test_points(self) -> None:
        for hint, pts in (("1h", 1), ("2h", 1), ("4h", 2), ("2-8h", 3), ("1d", 3), ("2-3d", 5), ("1w", 8), ("3w", 13)):
            self.assertEqual(gs.points(hint), pts, hint)
        for hint, pts in (("3 — a table, about 2 h", 3), ("8 – unknown", 8), ("5 points", 5), ("4", 5), ("20", 13), ("8h — long", 3)):
            self.assertEqual(gs.points(hint), pts, hint)
        self.assertIsNone(gs.points("soon"))

    def test_milestone_is_passed_and_created_when_missing(self) -> None:
        self.run_sync("--milestone", "Sprint 1 — sign in")
        self.assertEqual(self.made("milestones"), [{"title": "Sprint 1 — sign in"}])
        self.assertEqual([c["milestone"] for c in self.made("issues")], [7, 7])

    def test_an_existing_milestone_is_not_recreated(self) -> None:
        os.environ["FAKE_GH_MILESTONES"] = json.dumps([f"Old {n}" for n in range(100)] + ["Sprint 1 — sign in"])
        self.run_sync("--milestone", "Sprint 1 — sign in")
        self.assertEqual(self.made("milestones"), [])
        self.assertEqual([c["milestone"] for c in self.made("issues")], [101, 101])   # it is on the second page

    def test_a_closed_sprint_takes_no_new_issue(self) -> None:
        os.environ["FAKE_GH_MILESTONES"] = json.dumps(["Old sprint"])
        self.assertEqual(self.bare("--milestone", "Old sprint")[0], 2)
        self.assertEqual(self.writes(), [])

    def test_a_failure_midway_keeps_what_was_created(self) -> None:
        os.environ["FAKE_GH_FAIL_ON"] = "2"
        self.assertEqual(self.run_sync(), 1)
        self.assertEqual(self.issue_map(), {task_key("- [ ] **Login** — x"): "#100"})
        os.environ["FAKE_GH_FAIL_ON"] = "0"
        self.assertEqual(self.run_sync(), 0)
        self.assertEqual(len(self.issue_map()), 2)

    # final review, 2026-10-18
    def test_an_unmigrated_map_creates_no_duplicates(self) -> None:
        (self.root / ".workflow/github-issues.json").write_text(json.dumps({"Login": 7, "Logout": 8}))
        meta_io.write_json(self.root / ".workflow/meta.json", {"phase": "tasks_split"})
        self.assertEqual(self.run_sync(), 0)
        self.assertEqual(self.made("issues"), [])
        self.assertEqual(self.issue_map(), {task_key("- [ ] **Login** — x"): "#7", task_key("- [ ] **Logout** — x"): "#8"})

    def test_dry_run_on_an_unmigrated_map_writes_nothing(self) -> None:
        (self.root / ".workflow/github-issues.json").write_text(json.dumps({"Login": 7, "Logout": 8}))
        meta_io.write_json(self.root / ".workflow/meta.json", {"phase": "tasks_split"})
        before = (self.root / ".workflow/meta.json").read_text()
        self.assertEqual(self.run_sync("--dry-run"), 0)
        self.assertEqual((self.root / ".workflow/meta.json").read_text(), before)
        self.assertEqual(self.writes(), [])

    def test_another_tracker_is_refused(self) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json", {"tracker": {"provider": "linear", "issue_map": {}}})
        self.assertEqual(self.run_sync(), 2)
        self.assertEqual(self.writes(), [])

    def test_another_repo_is_refused(self) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json", {"tracker": {"provider": "github", "project": {"repo": "o/other"}}})
        self.assertEqual(self.run_sync(), 2)

    def test_the_provider_and_repo_are_recorded(self) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json", {"phase": "tasks_split"})
        self.run_sync()
        t = meta_io.read_meta(self.root / ".workflow/meta.json")["tracker"]
        self.assertEqual((t["provider"], t["project"]["repo"]), ("github", "o/r"))

    def test_defaulted_priorities_and_unmatched_titles_are_named(self) -> None:
        meta_io.write_json(self.root / ".workflow/meta.json",
                           {"tracker": {"provider": "github", "unmatched": {"Old login": "#3"}}})
        out = io.StringIO()
        with redirect_stdout(out):
            self.run_sync("--dry-run")
        text = out.getvalue()
        self.assertIn("Logout", text[text.index("priority"):])   # no Priority: hint → named as defaulted to P2
        self.assertIn("Old login", text)

    def judged_tasks(self, area: str = "sign-in — the login page", risk: str = "high — decides who gets in") -> None:
        (self.root / ".workflow/tasks.md").write_text(TASKS.replace(
            "  - Priority: P1", f"  - Priority: P1 — nobody can buy without it\n  - Area: {area}\n  - Risk: {risk}"), encoding="utf-8")
        meta_io.write_json(self.root / ".workflow/meta.json",
                           {"tracker": {"provider": "github"}, "scrum": {"areas": {"sign-in": "getting in"}}})

    def test_area_and_risk_become_labels_and_a_missing_risk_is_named_not_guessed(self) -> None:
        self.judged_tasks()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_sync(), 0)
        login, logout = self.made("issues")
        self.assertLessEqual({"area: sign-in", "risk: high", "priority: P1"}, set(login["labels"]))
        self.assertIn("nobody can buy without it", login["body"])
        self.assertFalse([x for x in logout["labels"] if x.startswith(("risk", "area"))])
        self.assertIn("Logout", out.getvalue()[out.getvalue().index("`Risk:`"):])

    def test_an_area_out_of_the_list_or_an_unknown_risk_stops_before_anything(self) -> None:
        for bad in ({"area": "login"}, {"risk": "huge"}):
            self.judged_tasks(**bad)
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.run_sync(), 2)
            self.assertIn(next(iter(bad.values())), err.getvalue())
        self.assertEqual(self.writes(), [])

    def test_the_whole_app_has_no_area(self) -> None:
        self.judged_tasks(area="none")
        self.assertEqual(self.run_sync(), 0)
        self.assertFalse([x for x in self.made("issues")[0]["labels"] if x.startswith("area")])

    def test_fill_labels_adds_what_is_missing_and_keeps_what_is_there(self) -> None:
        self.run_sync()
        meta = meta_io.read_meta(self.root / ".workflow/meta.json")
        self.judged_tasks()
        meta["scrum"] = {"areas": {"sign-in": "getting in"}}
        meta_io.write_json(self.root / ".workflow/meta.json", meta)
        for labels, state, want in ((["risk: low"], "open", ["area: sign-in"]), ([], "closed", None),
                                    ([], "open", ["area: sign-in", "risk: high"])):
            os.environ["FAKE_GH_ISSUE"] = json.dumps({"number": 100, "state": state, "labels": [{"name": x} for x in labels]})
            try:
                before = len(self.writes())
                self.assertEqual(self.run_sync("--fill-labels", "--dry-run"), 0)
                self.assertEqual(len(self.writes()), before)
                self.assertEqual(self.run_sync("--fill-labels"), 0)
            finally:
                os.environ.pop("FAKE_GH_ISSUE")
            put = [b["labels"] for _, p, b in self.writes()[before:] if p.endswith("/issues/100/labels")]
            self.assertEqual(put, [want] if want else [])
        self.assertEqual(len(self.made("issues")), 2)

    def test_judging_a_task_does_not_look_like_a_changed_requirement(self) -> None:
        before = gs.tasks_file.read(self.root)
        self.judged_tasks()
        self.assertEqual({k: t["rev"] for k, t in before.items()},
                         {k: t["rev"] for k, t in gs.tasks_file.read(self.root).items()})

    def test_a_failed_milestone_listing_stops_before_anything(self) -> None:
        os.environ["FAKE_GH_MILESTONES_FAIL"] = "1"
        try:
            self.assertEqual(self.run_sync("--milestone", "Sprint 1 — sign in"), 1)
        finally:
            os.environ.pop("FAKE_GH_MILESTONES_FAIL")
        self.assertEqual(self.writes(), [])

    def test_make_issues_shim_still_works(self) -> None:
        shim = HERE.parents[1] / "project-infra-setup/scripts/make_issues.py"
        r = subprocess.run([sys.executable, str(shim), "--repo", "o/r", "--tasks", str(self.root / ".workflow/tasks.md"),
                            "--map", str(self.root / ".workflow/github-issues.json"), "--pause", "0", "--epic", "Auth=auth"],
                           capture_output=True, text=True, env={**os.environ})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.issue_map()), 2)
        self.assertIn("github_sync.py", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
