"""Direct tests for show_state.py: the routing table, phase-behind-the-code, and the read-only checks.

    cd dev-flow/scripts && python3 -m unittest test_show_state -v

show_state is the deterministic half of the router: dev-flow/SKILL.md tells the agent what to do,
and this prints the proposal from meta.json. Until now nothing tested it, which is how an unknown
phase came to print five "scaffolded" warnings and then route as `empty`.
"""

from __future__ import annotations

import json
import re
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import phases  # noqa: E402
import show_state as ss  # noqa: E402


class Routing(unittest.TestCase):
    def test_every_entry_of_the_table_is_what_it_proposes(self) -> None:
        for fw, table in ss.PHASE_NEXT_BY_STACK.items():
            for phase, proposal in table.items():
                with self.subTest(fw=fw, phase=phase):
                    self.assertIn(phase, phases.PHASES)
                    self.assertEqual(ss.next_step(phase, fw), proposal)

    def test_the_common_phases_route_the_same_on_every_stack(self) -> None:
        for fw in ss.PHASE_NEXT_BY_STACK:
            for phase, proposal in ss.COMMON_NEXT.items():
                with self.subTest(fw=fw, phase=phase):
                    self.assertEqual(ss.next_step(phase, fw), proposal)

    def test_a_valid_phase_is_never_called_unknown(self) -> None:
        # A phase the contract defines but a stack never passes through (agent-only has no page_generated)
        # used to print "unknown phase — treat as empty: prd-from-idea": send a built project back to the PRD.
        for fw in ss.PHASE_NEXT_BY_STACK:
            for phase in phases.PHASES:
                with self.subTest(fw=fw, phase=phase):
                    self.assertNotIn("unknown phase", ss.next_step(phase, fw))

    def test_no_framework_means_next(self) -> None:
        self.assertEqual(ss.next_step("scaffolded", None), ss.PHASE_NEXT_BY_STACK["next"]["scaffolded"])

    def test_feature_complete_proposes_app_security_on_every_stack(self) -> None:
        # the fifth pre-deploy gate applies to every stack: all of them have dependencies and secrets
        for fw in ss.PHASE_NEXT_BY_STACK:
            for phase in ("feature_complete", "deployed"):
                self.assertIn("app-security", ss.next_step(phase, fw), (fw, phase))

    def test_an_unrecognized_framework_is_not_guessed(self) -> None:
        self.assertIn("refuses to guess", ss.next_step("scaffolded", "astro"))

    def test_a_legacy_spelling_routes_like_the_canonical_one(self) -> None:
        for old, new in phases.ALIASES.items():
            with self.subTest(old=old):
                self.assertEqual(ss.next_step(old, "next"), ss.next_step(new, "next"))

    def test_an_unknown_phase_routes_as_empty(self) -> None:
        self.assertEqual(ss.next_step("shipping", "next"), ss.COMMON_NEXT["empty"])


    def test_every_entrance_to_the_design_is_proposed(self) -> None:
        for stack in ("next", "expo-rn", "monorepo"):
            for phase in ("prd_drafted", "tasks_split"):
                with self.subTest(stack=stack, phase=phase):
                    self.assertIn("url-to-design-md", ss.next_step(phase, stack))


class TestLayers(unittest.TestCase):
    def test_the_stack_test_enum(self) -> None:
        for good in ("vitest", "vitest+playwright", "jest-expo+rntl+maestro"):
            self.assertTrue(ss.test_layers_ok(good), good)
        for bad in ("playwright+vitest", "vitest+vitest", "jest", "", ["vitest"], None):
            self.assertFalse(ss.test_layers_ok(bad), bad)


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".workflow").mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, **meta) -> None:
        (self.root / ".workflow" / "meta.json").write_text(json.dumps({"history": [], **meta}))

    def show(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HERE / "show_state.py"), str(self.root)],
                              capture_output=True, text=True)


class Output(Fixture):
    def test_no_meta_json(self) -> None:
        r = self.show()
        self.assertEqual(r.returncode, 1)
        self.assertIn("init_workflow.py", r.stdout)

    def test_prints_the_proposal_for_the_stack(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "expo-rn"})
        r = self.show()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(ss.PHASE_NEXT_BY_STACK["expo-rn"]["tasks_split"], r.stdout)

    def test_a_phase_behind_the_code_asks_to_realign(self) -> None:
        # smart-travel: phase design_extracted, three days of pages, every check switched off.
        self.write(phase="design_extracted", stack={"framework": "next"})
        (self.root / "app").mkdir()
        (self.root / "app" / "page.tsx").write_text("export default function P() { return null }")
        out = self.show().stdout
        self.assertIn("PHASE BEHIND THE CODE", out)
        self.assertIn("REALIGN THE PHASE", out)

    def test_an_agent_only_project_is_not_behind_its_code(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "agent"})
        (self.root / "app").mkdir()
        (self.root / "app" / "page.tsx").write_text("")
        self.assertNotIn("PHASE BEHIND THE CODE", self.show().stdout)

    def test_a_malformed_stack_test_is_reported(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "next", "test": ["vitest"]})
        self.assertIn("stack.test is an array", self.show().stdout)

    def test_a_stale_stack_lint_is_reported(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "next", "lint": "biome"})
        (self.root / "package.json").write_text(json.dumps({"devDependencies": {"eslint": "9"}}))
        self.assertIn("stack.lint says biome, the repository runs eslint", self.show().stdout)

    def test_what_the_oxlint_setup_records_is_not_reported(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "next", "lint": "oxlint", "design_lint": "shadcn-lint"})
        (self.root / ".oxlintrc.json").write_text("{}")
        for deps in ({"oxlint": "1.94.0"}, {"oxlint": "1.94.0", "@biomejs/biome": "2"}, {"oxlint": "1.94.0", "eslint": "9"}):
            with self.subTest(deps=sorted(deps)):
                (self.root / "package.json").write_text(json.dumps({"devDependencies": deps}))
                out = self.show().stdout
                self.assertNotIn("stack.lint", out)
                self.assertNotIn("neither ESLint nor Oxlint", out)

    def test_oxlint_declared_or_missing_wrongly_is_reported(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "next", "lint": "oxlint"})
        (self.root / "package.json").write_text(json.dumps({"devDependencies": {"eslint": "9"}}))
        self.assertIn("stack.lint says oxlint, the repository runs eslint", self.show().stdout)
        self.write(phase="tasks_split", stack={"framework": "next", "lint": "eslint"})
        (self.root / "package.json").write_text(json.dumps({"devDependencies": {"oxlint": "1.94.0"}}))
        self.assertIn("stack.lint says eslint, the repository runs oxlint", self.show().stdout)

    def test_a_biome_only_project_cannot_run_the_design_lint(self) -> None:
        self.write(phase="tasks_split", stack={"framework": "next", "design_lint": "shadcn-lint"})
        (self.root / "biome.json").write_text("{}")
        self.assertIn("neither ESLint nor Oxlint", self.show().stdout)

    def test_the_values_it_accepts_are_those_of_the_contract(self) -> None:
        contract = (HERE.parent / "references/contracts.md").read_text()
        lint = re.search(r'^- `lint` \(optional\): (.+?) \| `null`', contract, re.M).group(1)
        self.assertEqual(set(re.findall(r'`"([^"]+)"`', lint)), ss.LINT_VALUES)
        test = re.search(r"^- `test`: .+?canonical order: (.+?)\.", contract, re.M).group(1)
        self.assertEqual(tuple(re.findall(r"`([^`]+)`", test)), ss.TEST_LAYERS)


class FounderPath(unittest.TestCase):
    """The founder path: dev-flow proposes it, never requires it, and routes by the founder's decision."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".workflow/founder").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def meta(self, phase="idea_captured", **founder) -> dict:
        base = {"mode": "new", "research": "complete", "decision": "pending",
                "playbook": ".workflow/founder/founder-playbook.md", "version": 1, "open_hypotheses": []}
        base.update(founder)
        return {"phase": phase, "stack": {}, "founder": base}

    def show(self, meta: dict) -> str:
        (self.root / ".workflow/meta.json").write_text(json.dumps({"history": [], "artifacts": {}, **meta}))
        r = subprocess.run([sys.executable, str(HERE / "show_state.py"), str(self.root)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_empty_and_idea_captured_mention_both_doors(self) -> None:
        for phase in ("empty", "idea_captured"):
            with self.subTest(phase=phase):
                text = ss.COMMON_NEXT[phase]
                self.assertTrue(text.startswith(("ask the user", "prd-from-idea")))
                self.assertIn("inventory first", text)   # the direct door is still named
                self.assertIn("founder-intelligence", text)
                self.assertIn("ask the user", text)

    def test_no_founder_field_routes_as_before(self) -> None:
        for phase in phases.PHASES:
            with self.subTest(phase=phase):
                self.assertIsNone(ss.founder_step({"phase": phase}, self.root))

    def test_pending_routes_to_founder_intelligence_and_prints_labels(self) -> None:
        out = self.show(self.meta())
        self.assertIn("READY_FOR_FOUNDER_APPROVAL", out)
        self.assertIn("Next step proposal", out)
        self.assertIn("founder-intelligence", out.split("Next step proposal")[1])

    def test_approved_new_routes_to_prd_from_idea_with_playbook(self) -> None:
        import hashlib
        pb = self.root / ".workflow/founder/founder-playbook.md"
        pb.write_text("approved\n")
        step = ss.founder_step(self.meta(decision="approved", approved_by_user=True, approval_quote="sì",
                                         playbook_sha256=hashlib.sha256(pb.read_bytes()).hexdigest()), self.root)
        self.assertIn("prd-from-idea", step)
        self.assertIn("founder-playbook.md", step)

    def test_approved_but_changed_playbook_asks_for_reapproval(self) -> None:
        # The gate would refuse prd_drafted; proposing the PRD would waste a whole PRD before the refusal.
        pb = self.root / ".workflow/founder/founder-playbook.md"
        pb.write_text("approved text\n")
        import hashlib
        meta = self.meta(decision="approved", playbook_sha256=hashlib.sha256(pb.read_bytes()).hexdigest(),
                         approved_by_user=True, approval_quote="sì")
        self.assertIn("prd-from-idea", ss.founder_step(meta, self.root))
        pb.write_text("approved text\nedited after\n")
        step = ss.founder_step(meta, self.root)
        self.assertNotIn("prd-from-idea,", step)
        self.assertIn("approve", step)
        pb.unlink()
        self.assertIn("approve", ss.founder_step(meta, self.root))

    def test_ready_for_approval_proposes_presenting_not_continuing(self) -> None:
        step = ss.founder_step(self.meta(research="complete", decision="pending"), self.root)
        self.assertIn("present the Playbook to the founder", step)
        self.assertNotIn("continue the Playbook", step)
        self.assertIn("continue the Playbook", ss.founder_step(self.meta(research="in_progress"), self.root))

    def test_approved_new_past_the_prd_routes_normally(self) -> None:
        self.assertIsNone(ss.founder_step(self.meta(phase="tasks_split", decision="approved"), self.root))

    def test_approved_existing_routes_to_apply_handoff(self) -> None:
        step = ss.founder_step(self.meta(phase="tasks_split", mode="existing", decision="approved"), self.root)
        for word in ("handoff.md", "prd-from-idea", "prd-to-tasks"):
            self.assertIn(word, step)

    def test_stop_proposes_nothing_and_says_how_to_reopen(self) -> None:
        step = ss.founder_step(self.meta(decision="stop", reason="no market"), self.root)
        self.assertIn("stopped", step)
        self.assertIn("founder.py start", step)
        self.assertNotIn("prd-from-idea", step)

    def test_bypassed_routes_to_inventory(self) -> None:
        self.assertIsNone(ss.founder_step(self.meta(phase="empty", decision="bypassed", reason="x"), self.root))
        out = self.show(self.meta(phase="empty", decision="bypassed", reason="internal tool"))
        self.assertIn("inventory first", out.split("Next step proposal")[1])

    def test_a_null_founder_field_is_the_direct_path(self) -> None:
        out = self.show({"phase": "empty", "stack": {}, "founder": None})
        self.assertNotIn("Founder:", out)
        self.assertIn("ask the user", out.split("Next step proposal")[1])

    def test_labels_do_not_grow_sys_path(self) -> None:
        before = list(sys.path)
        for _ in range(3):
            ss.founder_labels(self.meta()["founder"])
        added = [p for p in sys.path if p not in before]
        self.assertLessEqual(len(added), 1)
        self.assertEqual(sys.path.count(str(ss.FOUNDER_SCRIPT.parent)), 1 if ss.FOUNDER_SCRIPT.is_file() else 0)

    def test_works_without_the_skill_installed(self) -> None:
        saved = ss.FOUNDER_SCRIPT
        ss.FOUNDER_SCRIPT = self.root / "nowhere" / "founder.py"
        try:
            self.assertIn("pending", ss.founder_line(self.meta()["founder"]))
            self.assertIn("founder-intelligence", ss.founder_step(self.meta(), self.root))
        finally:
            ss.FOUNDER_SCRIPT = saved


if __name__ == "__main__":
    unittest.main()


class Verification(unittest.TestCase):
    """app-verification: a manual once there is something to drive, and a note when it is older than the code."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def line(self, **meta):
        meta.setdefault("history", [])
        return ss.verification_line(meta, self.root)

    def test_no_note_before_there_is_something_to_drive(self) -> None:
        self.assertIsNone(self.line(phase="scaffolded", stack={"framework": "next"}))

    def test_missing_manual_is_noted(self) -> None:
        self.assertIn("app-verification create", self.line(phase="page_generated", stack={"framework": "next"}))

    def test_manual_on_disk_without_meta_is_not_missing(self) -> None:
        skill = self.root / ".claude" / "skills" / "verify-web" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("---\nname: verify-web\n---\n")
        self.assertNotIn("create", self.line(phase="page_generated", stack={"framework": "next"}) or "")

    def test_stale_manual_is_noted(self) -> None:
        out = self.line(phase="module_added", stack={"framework": "next"},
                        verification={"skill": ".claude/skills/verify-web", "proven_at": "2026-10-01T00:00:00Z"},
                        history=[{"skill": "module-add", "ran_at": "2026-10-10T00:00:00Z"}])
        self.assertIn("maintain", out)

    def test_fresh_manual_is_silent(self) -> None:
        self.assertIsNone(self.line(phase="module_added", stack={"framework": "next"},
                                    verification={"proven_at": "2026-10-01T00:00:00Z", "maintained_at": "2026-10-12T00:00:00Z"},
                                    history=[{"skill": "module-add", "ran_at": "2026-10-10T00:00:00Z"},
                                             {"skill": "spec-review", "ran_at": "2026-10-13T00:00:00Z"}]))

    def test_missing_manual_named_per_surface(self) -> None:
        # Archi Studio / fit-coach: a Next app serving an eve agent has two surfaces, so two manuals
        (self.root / "package.json").write_text('{"dependencies": {"next": "16.3.8", "eve": "1.0.0"}}')
        (self.root / "agent").mkdir()
        (self.root / "agent" / "agent.ts").write_text("export default {}\n")
        skill = self.root / ".claude" / "skills" / "verify-web" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("---\nname: verify-web\n---\n")
        out = self.line(phase="page_generated", stack={"framework": "next"})
        self.assertIn("verify-agent", out)
        self.assertNotIn("verify-web", out.split("missing")[-1] if "missing" in out else out)

    def manual(self, name: str) -> None:
        skill = self.root / ".claude" / "skills" / f"verify-{name}" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(f"---\nname: verify-{name}\n---\n")

    def test_i5_an_orphaned_manual_is_named(self) -> None:
        # final review: apps/web renamed to apps/site — the filled verify-web must not sit there unmentioned
        (self.root / "package.json").write_text('{"dependencies": {"next": "16"}}')
        (self.root / "app").mkdir()
        self.manual("web")
        self.manual("old-admin")
        out = self.line(phase="page_generated", stack={"framework": "next"},
                        verification={"proven_at": "2026-10-18T00:00:00Z"})
        self.assertIn("verify-old-admin", out)
        self.assertIn("no surface", out)

    def test_m11_a_manual_never_proven_is_a_draft(self) -> None:
        (self.root / "package.json").write_text('{"dependencies": {"next": "16"}}')
        (self.root / "app").mkdir()
        self.manual("web")
        out = self.line(phase="page_generated", stack={"framework": "next"})
        self.assertIn("not proven", out)

    def test_agent_projects_from_scaffolded(self) -> None:
        self.assertIn("create", self.line(phase="scaffolded", stack={"framework": "agent"}))

    def test_routing_mentions_verification(self) -> None:
        self.assertIn("app-verification", ss.next_step("page_generated", "next"))
        for fw in ss.PHASE_NEXT_BY_STACK:
            self.assertIn("app-verification", ss.next_step("feature_complete", fw), fw)


class Scope(unittest.TestCase):
    """A PRD past prd_drafted without `## Scope rules` gets a note — never a block."""

    RULES = ("## Scope rules\n\n- **A new feature enters the MVP when**: three users ask.\n"
             "- **Not before launch, whatever the evidence**: billing.\n- **Who decides**: the user.\n")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".workflow").mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def prd(self, text: str) -> None:
        (self.root / ".workflow" / "PRD.md").write_text(text, encoding="utf-8")

    def test_no_note_before_the_prd(self) -> None:
        self.prd("# PRD\n")
        self.assertIsNone(ss.scope_line({"phase": "idea_captured"}, self.root))

    def test_no_prd_file_is_quiet(self) -> None:
        self.assertIsNone(ss.scope_line({"phase": "module_added"}, self.root))

    def test_missing_rules_are_noted(self) -> None:
        self.prd("# PRD\n\n## Non-goals\n\n- x\n")
        out = ss.scope_line({"phase": "module_added"}, self.root)
        self.assertIn("## Scope rules", out)
        self.assertIn("prd-from-idea", out)

    def test_founder_path_points_to_the_playbook(self) -> None:
        self.prd("# PRD\n")
        out = ss.scope_line({"phase": "prd_drafted", "founder": {"decision": "approved"}}, self.root)
        self.assertIn("§12", out)

    def test_complete_rules_are_silent(self) -> None:
        self.prd("# PRD\n\n" + self.RULES)
        self.assertIsNone(ss.scope_line({"phase": "module_added"}, self.root))

    def test_i1_show_state_and_scope_check_agree(self) -> None:
        # final review: two implementations disagreed on TBD, …, an empty line, a partly edited placeholder
        values = [" TBD", " …", "", " <evidence> or three users", ' <the evidence, e.g. "x > y">', " tbd", " three users ask"]
        for value in values:
            text = "# PRD\n\n" + self.RULES.replace("- **A new feature enters the MVP when**: three users ask.",
                                                 f"- **A new feature enters the MVP when**:{value}")
            self.prd(text)
            noted = ss.scope_line({"phase": "module_added"}, self.root) is not None
            self.assertEqual(noted, value.strip() not in ("three users ask",), value)


class Tracker(unittest.TestCase):
    """The tracker is chosen at design time; an older tracker shape is noted until scrum migrates it."""

    def test_legacy_linear_block_is_noted(self) -> None:
        out = ss.tracker_line({"phase": "tasks_split", "linear": {"team_id": "T"}})
        self.assertIn("meta_tracker.py", out)
        self.assertIn("linear", out)

    def test_hand_written_github_block_is_noted(self) -> None:
        self.assertIn("kind", ss.tracker_line({"phase": "tasks_split", "tracker": {"kind": "github", "repo": "o/r"}}))
        out = ss.tracker_line({"phase": "tasks_split", "tracker": {"provider": "github", "issue_map": {"Login": 7}}})
        self.assertIn("title", out)

    def test_a_lone_github_issues_file_is_noted_not_called_unchosen(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".workflow").mkdir()
            (Path(d) / ".workflow/github-issues.json").write_text("{}")
            out = ss.tracker_line({"phase": "deployed"}, Path(d))
        self.assertIn("github-issues.json", out)
        self.assertNotIn("not chosen", out)

    def test_a_lone_github_file_on_another_tracker_is_not_noted(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".workflow").mkdir()
            (Path(d) / ".workflow/github-issues.json").write_text("{}")
            self.assertIsNone(ss.tracker_line({"phase": "deployed", "tracker": {"provider": "linear"}}, Path(d)))

    def test_not_chosen_after_prd(self) -> None:
        self.assertIn("Tracker: not chosen", ss.tracker_line({"phase": "tasks_split"}))
        self.assertIsNone(ss.tracker_line({"phase": "idea_captured"}))

    def test_chosen_and_current_is_silent(self) -> None:
        self.assertIsNone(ss.tracker_line({"phase": "tasks_split", "tracker": {"provider": "jira"}}))
        self.assertIsNone(ss.tracker_line({"phase": "deployed", "tracker": {"provider": "github",
                                                                            "issue_map": {"0123456789ab": "#7"}}}))

    def test_tasks_split_routes_to_scrum(self) -> None:
        for topology, rows in ss.PHASE_NEXT_BY_STACK.items():
            self.assertIn("scrum (Setup)", rows["tasks_split"], topology)
            self.assertNotIn("linear-scrum", rows["tasks_split"], topology)


class Debt(unittest.TestCase):
    """After deploy, dev-flow proposes the debt audit, and re-proposes it when a material change makes it old."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def meta(self, phase: str = "deployed", block: dict | None = None, history: list | None = None) -> dict:
        m = {"phase": phase, "stack": {"framework": "next"}, "history": history or []}
        if block is not None:
            m["debt_audit"] = block
        return m

    def block(self, before: int = 0, confirm: int = 0, at: str = "2026-10-10T00:00:00Z") -> dict:
        return {"last_run_at": at, "bands": {"before_release": before, "with_features": 0, "later": 0},
                "to_confirm": confirm, "not_checked": [], "sources": {}, "new": 0, "closed": 0,
                "report": "docs/debt/debt-audit.md"}

    def test_silent_before_deployed(self) -> None:
        self.assertIsNone(ss.debt_line(self.meta("feature_complete"), self.root))

    def test_never_audited(self) -> None:
        out = ss.debt_line(self.meta(), self.root)
        self.assertIn("never audited", out)
        self.assertIn("dev-flow debt audit", out)

    def test_stale_after_a_material_change(self) -> None:
        out = ss.debt_line(self.meta(block=self.block(at="2026-10-01T00:00:00Z"),
                                     history=[{"skill": "module-add", "ran_at": "2026-10-05T00:00:00Z"}]), self.root)
        self.assertIn("older than module-add", out)

    def test_new_tests_make_the_audit_old(self) -> None:
        out = ss.debt_line(self.meta(block=self.block(at="2026-10-01T00:00:00Z"),
                                     history=[{"skill": "write-tests", "ran_at": "2026-10-05T00:00:00Z"}]), self.root)
        self.assertIn("older than write-tests", out)

    def test_same_instant_in_two_formats_is_not_stale(self) -> None:
        out = ss.debt_line(self.meta(block=self.block(at="2026-10-05T10:00:00+00:00"),
                                     history=[{"skill": "module-add", "ran_at": "2026-10-05T10:00:00Z"}]), self.root)
        self.assertIsNone(out)

    def test_before_release_count(self) -> None:
        out = ss.debt_line(self.meta(block=self.block(before=2, confirm=1)), self.root)
        self.assertIn("2 to fix", out)
        self.assertIn("1 to confirm", out)

    def test_clean_and_fresh_is_silent(self) -> None:
        self.assertIsNone(ss.debt_line(self.meta(block=self.block()), self.root))

    def test_deployed_rows_start_with_the_debt_audit(self) -> None:
        for topology, rows in ss.PHASE_NEXT_BY_STACK.items():
            self.assertTrue(rows["deployed"].startswith("dev-flow debt audit"), topology)


class GitFlow(unittest.TestCase):
    """Opt-in: silent until chosen, then says where work starts, and says so when the gate is not installed."""

    CHOSEN = {"stack_config": {"git_flow": {"model": "git-flow", "main": "main", "develop": "dev"}}}

    def test_open_question_before_the_scaffold_only(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("not decided", ss.git_line({"phase": "prd_drafted"}, Path(d)))
            self.assertIn("not decided", ss.git_line({"phase": "design_extracted"}, Path(d)))
            self.assertIsNone(ss.git_line({"phase": "idea_captured"}, Path(d)))
            self.assertIsNone(ss.git_line({"phase": "prd_drafted", "stack_config": {"git_flow": {"model": "free"}}},
                                          Path(d)))

    def test_silent_when_never_chosen(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(ss.git_line({"phase": "deployed"}, Path(d)))
            self.assertIsNone(ss.git_line({"stack_config": {"git_flow": None}}, Path(d)))

    def test_chosen_but_not_installed_then_installed(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIn("nothing checks a pull request", ss.git_line(self.CHOSEN, root))
            for f in (".github/git-flow/gitflow.py", ".github/git-flow/config.json", ".github/workflows/git-flow.yml"):
                (root / f).parent.mkdir(parents=True, exist_ok=True)
                (root / f).write_text("x")
            self.assertIn("branch from dev, pull request to dev", ss.git_line(self.CHOSEN, root))
            self.assertIn("never asked", ss.git_line(self.CHOSEN, root))
            for p, words in (({"by": "agent"}, "without asking"), ({"by": "user"}, "give them the command"),
                             ({"by": "agent", "unavailable": {"why": "private, free plan"}}, "CONVENTION"),
                             ({"by": "agent", "verified_at": "2026-12-28T10:00:00Z"}, "enforced it on 2026-12-28")):
                chosen = {"stack_config": {"git_flow": {**self.CHOSEN["stack_config"]["git_flow"], "protections": p}}}
                self.assertIn(words, ss.git_line(chosen, root))


    def test_repository_settings_are_named_until_confirmed(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root, free = Path(d), {"model": "free"}
            self.assertIsNone(ss.git_line({"stack_config": {"git_flow": free}}, root))  # not on GitHub
            (root / ".git").mkdir()
            (root / ".git/config").write_text('[remote "origin"]\n\turl = git@github.com:o/r.git\n')
            done = {"repository": {"name": "o/r", "checked_at": "2026-12-28T10:00:00Z"}}
            for choice in (free, self.CHOSEN["stack_config"]["git_flow"]):
                self.assertIn("NOT confirmed (default", ss.git_line({"stack_config": {"git_flow": choice}}, root))
                self.assertNotIn("NOT confirmed (default",
                                 ss.git_line({"stack_config": {"git_flow": {**choice, **done}}}, root) or "")
            (root / ".github/git-flow").mkdir(parents=True)
            (root / ".github/git-flow/gitflow.py").write_text("x")  # installed before the settings existed
            self.assertIn("setup again", ss.git_line(self.CHOSEN, root))


class Security(unittest.TestCase):
    def test_the_missing_choice_is_named_once_there_is_code(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(ss.security_line({"phase": "prd_drafted"}, root))
            self.assertIn("change_review.py setup", ss.security_line({"phase": "deployed"}, root))
            (root / ".github").mkdir()
            (root / ".github" / "security-review.json").write_text('{"review": "off"}')
            self.assertIsNone(ss.security_line({"phase": "deployed"}, root))
            (root / ".github" / "security-review.json").write_text('{"review": "delicate"}')
            with mock.patch.dict(os.environ, {"SECURITY_AUDIT_HOME": str(root / "nothing")}):   # a new environment, before any code too
                self.assertIn("change_review.py prepare", ss.security_line({"phase": "prd_drafted"}, root))
            with mock.patch.object(ss, "REVIEW_SCRIPT", root / "ok.py"):
                (root / "ok.py").write_text("")
                self.assertIsNone(ss.security_line({"phase": "deployed"}, root))


class Board(unittest.TestCase):
    def test_a_project_without_the_current_rule_on_moving_issues(self) -> None:
        on = {"tracker": {"provider": "github", "project": {"repo": "o/r"}}}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".workflow").mkdir()
            (root / ".workflow/meta.json").write_text(json.dumps(on))
            agents = root / "AGENTS.md"
            self.assertIsNone(ss.board_line({}, root))
            self.assertIsNone(ss.board_line({"tracker": {"provider": "github"}}, root))
            self.assertIn("flow.py <root> install", ss.board_line(on, root))
            agents.write_text("# Rules\n\n<!-- BEGIN:scrum-flow -->\nan older rule\n<!-- END:scrum-flow -->\n")
            self.assertIn("flow.py <root> install", ss.board_line(on, root))
            subprocess.run([sys.executable, str(ss.FLOW_SCRIPT), str(root), "install"], check=True, capture_output=True)
            self.assertIsNone(ss.board_line(on, root))
            self.assertNotIn("an older rule", agents.read_text())
            self.assertIn("# Rules", agents.read_text())


class Bugs(unittest.TestCase):
    """The orchestrator names the bug queue, and says whether fixes merge without the user."""

    def test_lines(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(ss.bugs_line({"phase": "scaffolded"}, root))
            waits = ss.bugs_line({"phase": "deployed"}, root)
            self.assertIn("triage.py report", waits)
            self.assertIn("waits for their merge", waits)
            (root / ".github").mkdir()
            cfg = root / ".github" / "bug-fix.json"
            for text in ('{"auto_merge": false}', '{"auto_merge": "yes"}', "[]", "not json"):
                cfg.write_text(text)
                self.assertIn("waits for their merge", ss.bugs_line({"phase": "deployed"}, root), text)
            cfg.write_text('{"auto_merge": true}')
            self.assertIn("merge without them", ss.bugs_line({"phase": "deployed"}, root))
            linear = ss.bugs_line({"phase": "deployed", "tracker": {"provider": "linear"}}, root)
            self.assertIn("merge without them", linear)
            self.assertIn("LINEAR_API_KEY", linear)

    def test_the_missing_readers_are_named_before_the_first_fix(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root, meta = Path(d), {"phase": "deployed"}
            self.assertNotIn("guard.py setup", ss.bugs_line(meta, root))   # not a Claude Code project
            (root / ".claude" / "agents").mkdir(parents=True)
            (root / ".claude" / "agents" / "issue-reader.md").write_text("x")
            self.assertIn("guard.py setup", ss.bugs_line(meta, root))
            (root / ".claude" / "agents" / "issue-analyst.md").write_text("x")
            self.assertNotIn("guard.py setup", ss.bugs_line(meta, root))


class WorkLevels(unittest.TestCase):
    def test_named_until_the_user_answers(self) -> None:
        self.assertIsNone(ss.levels_line({"phase": "scaffolded"}))
        for config in ({}, {"work_levels": {"agents": {}, "assumed": "nobody there"}}):
            self.assertIn("Ask once", ss.levels_line({"phase": "module_added", "stack_config": config}))
        self.assertIsNone(ss.levels_line({"phase": "module_added", "stack_config": {"work_levels": {"agents": {}, "user_said": "così"}}}))


class WorkAtNight(unittest.TestCase):
    """The question is part of creating the project: nobody has to find a page that speaks of it."""

    def test_asked_once_when_the_repository_exists(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ask = lambda phase, **more: ss.night_line({"phase": phase, **more}, root)  # noqa: E731
            self.assertIsNone(ask("tasks_split"))                      # no repository yet
            (root / ".git").mkdir()
            (root / ".git" / "config").write_text('[remote "origin"]\n\turl = https://github.com/o/shop\n')
            self.assertIsNone(ask("prd_drafted"))
            for phase in ("tasks_split", "design_extracted", "scaffolded"):
                self.assertIn("never asked", ask(phase))
            self.assertIsNone(ask("module_added"))                     # begun before the question existed
            self.assertIsNone(ask("tasks_split", tracker={"provider": "jira"}))
            (root / ".github").mkdir()
            record = root / ".github" / "agents-app.json"
            record.write_text('{"answer": "no"}')
            self.assertIsNone(ask("tasks_split"))
            record.write_text('{"answer": "yes"}')
            self.assertIn("not connected yet", ask("module_added"))    # a yes is followed to its end, at any phase
            record.write_text("{")
            self.assertIn("repair it", ask("deployed"))


class BugJobs(unittest.TestCase):
    """The automatic triage and fixes are asked by the orchestrator, not remembered by the user."""

    def test_named_until_answered_and_done(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(ss.jobs_line({"phase": "page_generated"}, root))
            for tracker in ("github", "jira", "linear"):
                self.assertIn("never asked", ss.jobs_line({"phase": "module_added", "tracker": {"provider": tracker}}, root))
            (root / ".github").mkdir()
            record = root / ".github" / "jobs.json"
            record.write_text('{"answer": "no"}')
            self.assertIsNone(ss.jobs_line({"phase": "deployed"}, root))
            record.write_text('{"answer": "triage", "where": "claude", "new_issues": false}')
            self.assertIn("still to create on claude", ss.jobs_line({"phase": "deployed"}, root))
            record.write_text("{")
            self.assertIn("repair it", ss.jobs_line({"phase": "deployed"}, root))


class CiSpeed(unittest.TestCase):
    """From module_added on, a project that runs GitHub Actions and never audited them gets a note — never a block."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def workflow(self) -> None:
        (self.root / ".github" / "workflows").mkdir(parents=True)
        (self.root / ".github" / "workflows" / "ci.yml").write_text("on: pull_request\n")

    def test_proposes_the_audit_once_ci_exists(self) -> None:
        self.workflow()
        note = ss.ci_line({"phase": "module_added"}, self.root)
        self.assertIsNotNone(note)
        self.assertIn("ci-speed", note)

    def test_silent_before_module_added_without_ci_or_once_audited(self) -> None:
        self.assertIsNone(ss.ci_line({"phase": "deployed"}, self.root))
        self.workflow()
        self.assertIsNone(ss.ci_line({"phase": "scaffolded"}, self.root))
        (self.root / "docs" / "ci").mkdir(parents=True)
        (self.root / "docs" / "ci" / "ci-speed.md").write_text("# audit\n")
        self.assertIsNone(ss.ci_line({"phase": "deployed"}, self.root))

    def test_every_deployed_row_names_it(self) -> None:
        for topology, rows in ss.PHASE_NEXT_BY_STACK.items():
            self.assertIn("ci-speed", rows["deployed"], topology)


class TestBook(unittest.TestCase):
    """From the first sprint a project with no test book gets a note, until there is one."""

    def test_noted_from_tasks_split_until_a_book_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(ss.test_book_line({"phase": "prd_drafted"}, root))
            for phase in ("tasks_split", "feature_complete", "deployed"):
                self.assertIn("qa-testing", ss.test_book_line({"phase": phase}, root))
            (root / "docs" / "test-book").mkdir(parents=True)
            (root / "docs" / "test-book" / "product.md").write_text("x")
            self.assertIsNone(ss.test_book_line({"phase": "deployed"}, root))


class Observability(unittest.TestCase):
    """Before the first production deploy a web app with no error tracking gets a note — never a block."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def web(self) -> None:
        (self.root / "package.json").write_text('{"dependencies": {"next": "16"}}')
        (self.root / "app").mkdir()

    def test_no_note_before_feature_complete(self) -> None:
        self.web()
        self.assertIsNone(ss.observability_line({"phase": "module_added", "stack": {"framework": "next"}}, self.root))

    def test_missing_observability_noted_on_web(self) -> None:
        self.web()
        out = ss.observability_line({"phase": "feature_complete", "stack": {"framework": "next"}}, self.root)
        self.assertIn("module-add observability", out)

    def test_expo_points_to_rn_module_add(self) -> None:
        (self.root / "package.json").write_text('{"dependencies": {"expo": "58"}}')
        (self.root / "app.json").write_text('{"expo": {}}')
        out = ss.observability_line({"phase": "deployed", "stack": {"framework": "expo-rn"}}, self.root)
        self.assertIn("rn-module-add observability", out)

    def test_present_is_silent(self) -> None:
        self.web()
        self.assertIsNone(ss.observability_line({"phase": "deployed", "stack": {"framework": "next", "observability": ["errors"]}}, self.root))


class Release(unittest.TestCase):
    """release_line reports an opted-in release and says nothing on every other project.

    The first three tests are the load-bearing ones: `release-intelligence` is opt-in, and the way an
    optional capability goes wrong is by appearing on the projects that never asked for it.
    """

    def on(self, *releases, **block):
        return {"release": {"enabled": True, "autonomy": "assisted", "releases": list(releases), **block}}

    def test_silent_without_the_field(self) -> None:
        self.assertIsNone(ss.release_line({"phase": "deployed"}))

    def test_silent_with_a_null_field(self) -> None:
        self.assertIsNone(ss.release_line({"release": None}))

    def test_silent_when_disabled(self) -> None:
        self.assertIsNone(ss.release_line({"release": {"enabled": False, "releases": []}}))

    def test_a_hand_edited_block_is_reported(self) -> None:
        out = ss.release_line({"release": "on"})
        self.assertIn("not an object", out)

    def test_enabled_with_no_manifest_points_at_plan(self) -> None:
        out = ss.release_line(self.on())
        self.assertIn("no manifest yet", out)
        self.assertIn("plan", out)

    def test_a_rolling_release_shows_its_exposure(self) -> None:
        out = ss.release_line(self.on({"id": "REL-1", "status": "rolling", "risk": "low",
                                       "feature": "US-7", "rollout": {"current_percent": 25}}))
        self.assertIn("REL-1 rolling", out)
        self.assertIn("exposure 25%", out)

    def test_an_unapproved_high_risk_release_warns_about_the_gate(self) -> None:
        out = ss.release_line(self.on({"id": "REL-2", "status": "planned", "risk": "high",
                                       "rollout": {"current_percent": 0}}))
        self.assertIn("not approved", out)

    def test_an_approved_high_risk_release_does_not_warn(self) -> None:
        out = ss.release_line(self.on({"id": "REL-2", "status": "approved", "risk": "high",
                                       "approval": {"granted_by_user": True, "quote": "vai"},
                                       "rollout": {"current_percent": 0}}))
        self.assertNotIn("not approved", out)

    def test_a_destructive_migration_is_named(self) -> None:
        out = ss.release_line(self.on({"id": "REL-3", "status": "planned", "risk": "critical",
                                       "destructive_migration": True,
                                       "approval": {"granted_by_user": True, "quote": "ok"},
                                       "rollout": {"current_percent": 0}}))
        self.assertIn("destructive migration", out)

    def test_a_paused_release_asks_for_a_decision(self) -> None:
        out = ss.release_line(self.on({"id": "REL-4", "status": "paused", "risk": "low",
                                       "rollout": {"current_percent": 5}}))
        self.assertIn("paused", out)

    def test_a_verified_release_points_at_cleanup(self) -> None:
        out = ss.release_line(self.on({"id": "REL-5", "status": "complete", "risk": "low",
                                       "verified_at": "2026-11-01T00:00:00Z",
                                       "rollout": {"current_percent": 100}}))
        self.assertIn("cleanup-due", out)

    def test_the_newest_release_is_the_one_reported(self) -> None:
        out = ss.release_line(self.on(
            {"id": "REL-OLD", "status": "complete", "risk": "low", "rollout": {"current_percent": 100}},
            {"id": "REL-NEW", "status": "rolling", "risk": "low", "rollout": {"current_percent": 5}}))
        self.assertIn("REL-NEW", out)
        self.assertNotIn("REL-OLD", out)


class ReviewNote(unittest.TestCase):
    """The hole archistudio fell through: 200 merged PRs, no review, and a healthy-looking report.

    The note reports and never blocks (the user's choice, 2026-11-06), so what these tests pin is
    that it *speaks* in the cases that were silent, and stays quiet where a note would be noise.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_silent_before_any_code_exists(self) -> None:
        self.assertIsNone(ss.review_line({"phase": "design_extracted"}, self.root))

    def test_no_review_ever_is_reported_once_there_is_code(self) -> None:
        out = ss.review_line({"phase": "module_added"}, self.root)
        self.assertIn("has ever run", out)
        self.assertIn("never read", out)

    def test_a_skipped_review_is_reported_as_an_unread_diff(self) -> None:
        meta = {"phase": "module_added", "spec_review": {
            "skipped": {"at": "2026-11-06T10:00:00Z", "head_sha": "abc1234def", "quote": "non adesso"}}}
        out = ss.review_line(meta, self.root)
        self.assertIn("SKIPPED", out)
        self.assertIn("non adesso", out)

    def test_a_recent_review_is_silent(self) -> None:
        meta = {"phase": "module_added",
                "spec_review": {"last_run_at": "2026-11-06T10:00:00Z", "head_sha": "deadbeef", "level": 1}}
        # no git repo in the fixture, so commit_count returns None and the note stays quiet
        self.assertIsNone(ss.review_line(meta, self.root))

    def test_a_hand_edited_block_is_reported(self) -> None:
        out = ss.review_line({"phase": "module_added", "spec_review": "clean"}, self.root)
        self.assertIn("not an object", out)

    def test_the_threshold_is_configurable(self) -> None:
        self.assertEqual(ss.REVIEW_STALE_COMMITS, 20)

    def test_commit_count_returns_none_outside_a_repo(self) -> None:
        self.assertIsNone(ss.commit_count(self.root, None))
