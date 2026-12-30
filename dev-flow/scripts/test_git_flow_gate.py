"""Tests for git_flow.py, git_flow_gate.py and the door in update_meta.py. Temp directories only.

    cd dev-flow/scripts && python3 -m unittest test_git_flow_gate -v
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import git_flow  # noqa: E402
import git_flow_gate as gate  # noqa: E402
import meta_io  # noqa: E402
import update_meta  # noqa: E402
from phases import PHASES  # noqa: E402


ASKED = ("--asked", "Come lavoriamo su Git?", "--option", "git-flow=Git flow, le protezioni le attivi tu", "--option", "free=Liberi")
WHO = ("--asked", "Chi accende le protezioni?", "--option", "agent=Tu", "--option", "user=Io")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".workflow").mkdir()
        self.path = self.root / ".workflow" / "meta.json"
        # the gates that come first are answered, so what is refused here is refused by this one
        self.path.write_text(json.dumps({
            "phase": "design_extracted", "stack": {"framework": "expo-rn", "data_residency": "none"},
            "wireframes": {"skipped": True, "reason": "not under test here"}}))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def decide(self, *a: str) -> int:
        a = a + ASKED if "--user-said" in a and "--asked" not in a else a
        return subprocess.run([sys.executable, str(HERE / "git_flow.py"), "decide", str(self.root), *a],
                              capture_output=True, text=True).returncode

    def meta(self) -> dict:
        return json.loads(self.path.read_text())

    def door(self, now: str, to: str) -> str:
        return update_meta.gate_refusal(self.root, self.meta(), PHASES.index(now), PHASES.index(to), now, to) or ""

    def install(self) -> None:
        for f in gate.INSTALLED:
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            (self.root / f).write_text("x")


class Decide(Case):
    def test_records_the_words_and_keeps_the_digest_valid(self) -> None:
        self.assertEqual(self.decide("--model", "git-flow", "--user-said", "git flow", "--develop", "dev",
                                     "--protections", "agent"), 0)
        d = self.meta()["stack_config"]["git_flow"]
        self.assertEqual((d["model"], d["develop"], d["user_said"]), ("git-flow", "dev", "git flow"))
        self.assertFalse(meta_io.edited_outside(self.meta()))

    def test_needs_words_and_never_assumes_git_flow(self) -> None:
        self.assertNotEqual(self.decide("--model", "free"), 0)
        self.assertNotEqual(self.decide("--model", "free", "--user-said", " "), 0)
        self.assertNotEqual(self.decide("--model", "git-flow", "--assumed", "large"), 0)
        self.assertEqual(self.decide("--model", "free", "--assumed", "autonomous run"), 0)
        self.assertTrue(gate.verify(self.root, self.meta())[0])

    def run_it(self, *a: str) -> int:
        a = a + WHO if a[0] == "protections" and "--asked" not in a else a
        return subprocess.run([sys.executable, str(HERE / "git_flow.py"), a[0], str(self.root), *a[1:]],
                              capture_output=True, text=True).returncode

    def test_the_answer_to_another_question_is_no_choice(self) -> None:
        """2026-12-30: `free` recorded with the answer to a card about GitHub and Vercel. Git flow was never proposed."""
        said = ("--model", "free", "--user-said", "va bene, GitHub e Vercel")
        both = ("--option", "git-flow=Git flow", "--option", "free=Liberi")
        for shown in (("--asked", ""), ("--asked", "Come lavoriamo su Git?"), ("--asked", " ", *both),
                      ("--asked", "Git flow?", "--option", "free=Liberi"),                              # told, not asked
                      ("--asked", "Git flow?", "--option", "git-flow=Git flow", "--option", "git-flow=Git flow, tu"),
                      ("--asked", "Git flow?", "--option", "vercel=Vercel", *both), ("--asked", "Git flow?", "--option", "free", *both),
                      ("--asked", "Uso GitHub e Vercel?", "--option", "free=Sì", "--option", "git-flow=No")):
            with self.subTest(shown=shown):
                self.assertEqual(self.decide(*said, *shown), 1)
        self.assertNotIn("stack_config", self.meta())
        self.assertEqual(self.decide(*said, "--asked", "Come lavoriamo\nsu Git?", *both), 0)
        self.assertEqual(self.meta()["stack_config"]["git_flow"]["asked"], {
            "question": "Come lavoriamo su Git?", "options": [{"key": "git-flow", "label": "Git flow"}, {"key": "free", "label": "Liberi"}]})
        self.assertNotEqual(self.decide("--model", "free", "--assumed", "nobody", *ASKED), 0)

    def test_a_choice_recorded_before_the_question_was_kept_still_counts(self) -> None:
        self.assertTrue(gate.verify(self.root, {"stack_config": {"git_flow": {"model": "free", "user_said": "liberi"}}})[0])

    def test_a_choice_left_to_the_agent_says_so_and_gives_no_access(self) -> None:
        fai = ("--user-said", "fai tu", "--delegated", "one version live")
        self.assertNotEqual(self.decide("--model", "free", "--assumed", "x", "--delegated", "y"), 0)
        self.assertNotEqual(self.decide("--model", "git-flow", "--protections", "agent", *fai), 0)
        self.assertEqual(self.decide("--model", "git-flow", "--protections", "user", *fai), 0)
        self.assertNotEqual(self.run_it("protections", "--by", "agent", "--user-said", "fai tu"), 0)
        self.assertEqual(self.run_it("protections", "--by", "agent", "--user-said", "accendile tu"), 0)
        self.assertEqual(self.decide("--model", "free", *fai), 0)
        got = self.meta()["stack_config"]["git_flow"]
        self.assertEqual((got["user_said"], got["delegated"]), ("fai tu", "one version live"))

    def test_who_turns_the_protections_on_is_part_of_the_choice(self) -> None:
        self.assertNotEqual(self.decide("--model", "git-flow", "--user-said", "git flow"), 0)
        self.assertNotEqual(self.run_it("protections", "--by", "agent", "--user-said", "tu"), 0)  # git-flow not chosen
        self.assertEqual(self.decide("--model", "git-flow", "--user-said", "git flow, fai tu", "--protections", "agent"), 0)
        self.assertEqual(self.meta()["stack_config"]["git_flow"]["protections"]["by"], "agent")
        self.assertNotEqual(self.run_it("protections", "--by", "user", "--user-said", " "), 0)
        self.assertEqual(self.run_it("protections", "--by", "user", "--user-said", "faccio io"), 0)
        self.assertEqual(self.meta()["stack_config"]["git_flow"]["protections"]["by"], "user")
        self.assertFalse(meta_io.edited_outside(self.meta()))

    def test_verified_is_recorded_only_when_github_enforces_it(self) -> None:
        self.decide("--model", "git-flow", "--user-said", "git flow", "--protections", "agent")
        self.assertNotEqual(self.run_it("verified", "--repo", "o/r"), 0)  # not installed
        self.install()
        script = self.root / gate.INSTALLED[0]
        script.write_text("raise SystemExit(1)")
        self.assertEqual(self.run_it("verified", "--repo", "o/r"), 1)
        self.assertNotIn("verified_at", self.meta()["stack_config"]["git_flow"]["protections"])
        self.assertEqual(self.run_it("unavailable", "--why", "private, free plan"), 0)
        self.assertIn("unavailable", self.meta()["stack_config"]["git_flow"]["protections"])
        script.write_text("")
        self.assertEqual(self.run_it("verified", "--repo", "o/r"), 0)
        p = self.meta()["stack_config"]["git_flow"]["protections"]
        self.assertNotIn("unavailable", p)
        self.assertTrue(p["verified_at"] and p["by"] == "agent")

    def github(self, live: dict, *a: str, denied: bool = False, develop: bool = True) -> tuple[int, str]:
        """`git_flow.py repo` against a `gh` of our own on the PATH: the exit code and what was printed."""
        state, stub = self.root / "live.json", self.root / "bin" / "gh"
        state.write_text(json.dumps(live))
        stub.parent.mkdir(exist_ok=True)
        stub.write_text(f"""#!{sys.executable}
import json, pathlib, sys
f, a = pathlib.Path({str(state)!r}), sys.argv
live = json.loads(f.read_text())
if "/branches/" in a[4]:
    sys.exit({0 if develop else 1})
if a[3] == "PATCH":
    if {denied}: sys.exit("HTTP 403")
    live.update(json.load(sys.stdin)); live["writes"] = live.get("writes", 0) + 1
    f.write_text(json.dumps(live))
print(json.dumps(live))
""")
        stub.chmod(0o755)
        r = subprocess.run([sys.executable, str(HERE / "git_flow.py"), "repo", str(self.root), "--repo", "o/r", *a],
                           capture_output=True, text=True, env={**os.environ, "PATH": f"{stub.parent}:{os.environ['PATH']}"})
        self.live = json.loads(state.read_text())
        return r.returncode, r.stdout + r.stderr

    def test_the_repository_is_set_up_in_one_step_and_again(self) -> None:
        new = {"default_branch": "main", "delete_branch_on_merge": False, "allow_merge_commit": True,
               "allow_squash_merge": True, "allow_rebase_merge": True}
        self.assertNotEqual(self.github(new, "--apply")[0], 0)  # nothing chosen yet
        self.decide("--model", "git-flow", "--user-said", "git flow", "--protections", "agent")
        self.assertEqual(self.github(new)[0], 1)  # only reads
        self.assertNotIn("writes", self.live)
        self.assertNotIn("repository", self.meta()["stack_config"]["git_flow"])
        self.assertEqual(self.github(new, "--apply", develop=False)[0], 2)
        code, out = self.github(new, "--apply", denied=True)
        self.assertEqual(code, 2)
        for part in ("gh api -X PATCH repos/o/r", "-f default_branch=develop", "-F delete_branch_on_merge=true"):
            self.assertIn(part, out)
        self.assertEqual(self.github(new, "--apply")[0], 0)
        self.assertEqual((self.live["default_branch"], self.live["delete_branch_on_merge"], self.live["allow_squash_merge"]),
                         ("develop", True, False))
        self.assertEqual(self.meta()["stack_config"]["git_flow"]["repository"]["name"], "o/r")
        self.assertEqual((self.github(self.live, "--apply")[0], self.live["writes"]), (0, 1))  # again: nothing to write

    def test_the_step_the_user_kept_is_handed_over(self) -> None:
        self.decide("--model", "git-flow", "--user-said", "git flow, faccio io", "--protections", "user")
        code, out = self.github({"default_branch": "main"}, "--apply")
        self.assertEqual((code, "gh api -X PATCH" in out, "writes" in self.live), (2, True, False))

    def test_free_only_deletes_merged_branches(self) -> None:
        self.decide("--model", "free", "--user-said", "liberi")
        self.assertEqual(self.github({"default_branch": "main", "allow_squash_merge": True}, "--apply")[0], 0)
        self.assertEqual((self.live["default_branch"], self.live["allow_squash_merge"],
                          self.live["delete_branch_on_merge"]), ("main", True, True))

    def test_a_free_plan_is_recorded_without_being_asked(self) -> None:
        self.decide("--model", "git-flow", "--user-said", "git flow", "--protections", "agent")
        self.install()
        (self.root / gate.INSTALLED[0]).write_text("raise SystemExit(3)")
        self.assertEqual(self.run_it("repo", "--repo", "o/r", "--apply"), 0)
        d = self.meta()["stack_config"]["git_flow"]
        self.assertIn("free plan", d["protections"]["unavailable"]["why"])
        self.assertNotIn("verified_at", d["protections"])
        self.assertEqual(d["repository"]["name"], "o/r")

    def test_the_settings_are_the_same_in_both_scripts(self) -> None:
        text = (HERE.parents[1] / "git-flow/scripts/gitflow.py").read_text()
        self.assertEqual(ast.literal_eval(text.split("\nSETTINGS = ")[1].split("}")[0] + "}"),
                         git_flow.SETTINGS["git-flow"])

    def test_free_does_not_switch_off_an_installed_git_flow(self) -> None:
        self.install()
        self.assertNotEqual(self.decide("--model", "free", "--user-said", "libero"), 0)


class Door(Case):
    WHAT = "between git-flow and free"

    def test_the_first_code_needs_the_choice(self) -> None:
        for to in ("monorepo_initialized", "scaffolded", "page_generated"):
            self.assertIn(self.WHAT, self.door("design_extracted", to), to)
        self.decide("--model", "free", "--user-said", "liberi")
        self.assertNotIn(self.WHAT, self.door("design_extracted", "scaffolded"))

    def test_an_older_project_is_not_stopped(self) -> None:
        for now, to in (("scaffolded", "module_added"), ("monorepo_initialized", "scaffolded")):
            self.assertNotIn("git-flow", self.door(now, to))

    def test_a_chosen_git_flow_must_be_installed_from_the_first_page(self) -> None:
        self.decide("--model", "git-flow", "--user-said", "git flow", "--protections", "user")
        self.assertNotIn("git-flow installed", self.door("design_extracted", "scaffolded"))
        self.assertIn("git-flow installed", self.door("scaffolded", "page_generated"))
        self.install()
        self.assertNotIn("git-flow installed", self.door("scaffolded", "page_generated"))


if __name__ == "__main__":
    unittest.main()
