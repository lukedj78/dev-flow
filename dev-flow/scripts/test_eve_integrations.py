"""Tests for eve_integrations.py, its gate in update_meta.py set-phase, and show_state.py's warning."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WHY = "ready-made integrations"


class Tour(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / ".workflow").mkdir()
        self.meta()

    def meta(self, phase: str = "tasks_split", **stack) -> None:
        stack = stack or {"framework": "agent", "agent": "eve"}
        (self.root / ".workflow/meta.json").write_text(json.dumps({
            "project_slug": "t", "phase": phase, "history": [], "artifacts": {},
            "stack": {"data_residency": "none", "registry_intake": "none", **stack},
            "stack_config": {"registry_intake_reason": "t", "git_flow": {"model": "free", "user_said": "t"}},
            "wireframes": {"skipped": True, "reason": "t"}}))

    def listing(self, text: str = "| connection/stripe | payments |\n| [File memory](https://eve.dev/integrations/file) | remembers |\n") -> None:
        (self.root / "docs").mkdir(exist_ok=True)
        (self.root / "docs/eve-integrations.md").write_text(text)

    def run_(self, script: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HERE / script), *args], capture_output=True, text=True, check=False)

    def tour(self, cmd: str, *args: str) -> subprocess.CompletedProcess:
        return self.run_("eve_integrations.py", cmd, str(self.root), *args)

    def record(self, chosen: str, *args: str) -> subprocess.CompletedProcess:
        return self.tour("record", "--list", "docs/eve-integrations.md", "--chosen", chosen, *args)

    def scaffold(self) -> subprocess.CompletedProcess:
        return self.run_("update_meta.py", str(self.root), "set-phase", "scaffolded")

    def saved(self) -> dict:
        return json.loads((self.root / ".workflow/meta.json").read_text())["stack_config"].get("eve_integrations", {})

    def test_scaffold_is_refused_until_the_tour(self) -> None:
        r = self.scaffold()
        self.assertEqual(r.returncode, 1)
        self.assertIn(WHY, r.stderr)
        self.listing()
        self.assertEqual(self.record("connection/stripe, memory/file", "--user-said", "prendi questi due").returncode, 0)
        self.assertEqual(self.saved()["chosen"], ["connection/stripe", "memory/file"])
        r = self.scaffold()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_append_history_is_the_same_door(self) -> None:
        r = self.run_("update_meta.py", str(self.root), "append-history", "--skill", "eve-agent", "--phase-after", "scaffolded")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(WHY, r.stderr)

    def test_only_what_was_shown_can_be_picked(self) -> None:
        self.listing()
        r = self.record("connection/stripe,extension/github-tools", "--user-said", "sì")
        self.assertEqual((r.returncode, "extension/github-tools" in r.stderr, "connection/stripe" in r.stderr), (1, True, False))
        self.assertEqual(self.saved(), {})

    def test_none_is_an_answer(self) -> None:
        self.listing()
        self.assertEqual(self.record("none", "--user-said", "nessuna per ora").returncode, 0)
        self.assertEqual(self.tour("check").returncode, 0)

    def test_a_skip_needs_a_reason(self) -> None:
        self.assertEqual(self.tour("skip", "--reason", "  ").returncode, 1)
        self.assertEqual(self.tour("check").returncode, 1)
        self.assertEqual(self.tour("skip", "--reason", "agent with no outside service").returncode, 0)
        self.assertEqual(self.scaffold().returncode, 0)

    def test_an_autonomous_run_picks_nothing(self) -> None:
        self.listing()
        self.assertEqual(self.record("connection/stripe", "--assumed", "nobody to ask").returncode, 1)
        self.assertEqual(self.saved(), {})
        self.assertEqual(self.record("none", "--assumed", "nobody to ask").returncode, 0)
        self.assertEqual(self.tour("check").returncode, 0)

    def test_refused_records_change_nothing(self) -> None:
        self.assertEqual(self.record("none", "--user-said", "ok").returncode, 1)  # no list yet
        self.listing(" \n")
        self.assertEqual(self.record("none", "--user-said", "ok").returncode, 1)  # an empty one
        self.listing()
        self.assertEqual(self.record("none").returncode, 1)                        # nobody's words
        self.assertEqual(self.record("none,memory/file", "--user-said", "ok").returncode, 1)
        self.assertEqual(self.record(" , ", "--user-said", "ok").returncode, 1)
        self.assertEqual(self.tour("record", "--list", "../x.md", "--chosen", "none", "--user-said", "ok").returncode, 1)
        self.assertEqual(self.saved(), {})

    def test_a_hand_written_record_is_checked(self) -> None:
        sys.path.insert(0, str(HERE))
        import eve_integrations_gate as gate
        self.listing()
        good = {"list": "docs/eve-integrations.md", "chosen": ["memory/file"], "user_said": "sì"}
        for d, ok in ((good, True), ({**good, "user_said": ""}, False), ({**good, "list": "docs/gone.md"}, False),
                      ({**good, "chosen": "memory/file"}, False), ({**good, "user_said": "", "assumed": "x"}, False),
                      ({"skipped": ""}, False), ({"skipped": None}, False), ("yes", False)):
            with self.subTest(d=d):
                meta = {"stack": {"agent": "eve"}, "stack_config": {"eve_integrations": d}}
                self.assertEqual(gate.verify(self.root, meta)[0], ok)

    def test_a_project_without_eve_is_never_asked(self) -> None:
        self.meta(framework="expo-rn")
        self.assertEqual(self.tour("check").returncode, 0)
        self.assertNotIn(WHY, self.scaffold().stderr)

    def test_an_older_project_is_warned_not_stopped(self) -> None:
        self.meta(phase="scaffolded", framework="agent", agent="eve")
        self.assertIn(WHY, self.run_("show_state.py", str(self.root)).stdout)
        self.assertNotIn(WHY, self.run_("update_meta.py", str(self.root), "set-phase", "feature_complete").stderr)


if __name__ == "__main__":
    unittest.main()
