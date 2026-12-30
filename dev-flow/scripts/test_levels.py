"""Tests for levels.py: a level never blocks, a model is never assumed, and what an agent cannot be told is said."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import levels  # noqa: E402

ASKED = ("--asked", "Quali modelli uso per i tre livelli?", "--option", "levels=Sì, così", "--option", "as-session=Lo stesso per tutto")
THREE = ["--light", "small", "low", "--standard", "mid", "medium", "--deep", "vendor/big", "high"]


class Levels(unittest.TestCase):
    def setUp(self) -> None:
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.path = self.root / ".workflow" / "meta.json"
        self.path.parent.mkdir()
        self.path.write_text('{"phase": "module_added"}')
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CLAUDECODE", None)

    def run_it(self, cmd: str, *args: str) -> tuple[int, str]:
        args = args + ASKED if "--user-said" in args and "--asked" not in args else args
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = levels.main([cmd, str(self.root), *args])
        return code, out.getvalue()

    def record(self) -> dict:
        return json.loads(self.path.read_text())["stack_config"]["work_levels"]

    def test_no_answer_never_blocks(self) -> None:
        self.assertEqual(self.run_it("status")[0], 1)
        code, out = self.run_it("show", "--level", "deep", "--agent", "claude")
        self.assertEqual(code, 0)
        self.assertIn("model inherit · effort high", out)
        self.assertIn("a run: --effort high\n", out)

    def test_one_agent_at_a_time(self) -> None:
        self.assertEqual(self.run_it("decide", "--agent", "claude", *THREE, "--second-agent", "codex", "--user-said", "sì")[0], 0)
        self.assertEqual(self.run_it("decide", "--agent", "codex", *THREE, "--user-said", "anche qui")[0], 0)
        self.assertEqual((sorted(self.record()["agents"]), self.record()["second_agent"]), (["claude", "codex"], "codex"))
        self.assertEqual(self.run_it("status"), (0, "chosen for claude, codex\n"))
        out = self.run_it("show", "--level", "deep", "--agent", "claude", "--second")[1]
        self.assertIn("a run: --model vendor/big -c model_reasoning_effort=high", out)
        self.assertIn("cannot be started from here: use claude", out)

    def test_what_an_agent_cannot_be_told_is_said(self) -> None:
        for agent in ("claude", "codex", "copilot", "cursor", "gemini", "opencode", "another"):
            self.run_it("decide", "--agent", agent, *THREE, "--user-said", "sì")
        shown = {x: self.run_it("show", "--level", "deep", "--agent", x)[1] for x in self.record()["agents"]}
        self.assertIn("--model vendor/big --effort high", shown["claude"])
        self.assertIn("--model 'vendor/big#high'", shown["opencode"])
        for agent in ("copilot", "gemini"):
            self.assertIn("no option for the effort", shown[agent])
        for agent in ("cursor", "another"):
            self.assertIn("read its documentation", shown[agent])

    def test_the_answer_to_another_question_is_no_choice(self) -> None:
        for shown in (("--asked", ""), ("--asked", "Quali modelli uso?"), ("--asked", "Quali modelli uso?", *ASKED[2:4]),
                      ("--asked", "Scrivo a a@b.it?", *ASKED[2:])):
            self.assertEqual(self.run_it("decide", "--as-session", "--user-said", "sì", *shown)[0], 2, shown)
        self.assertEqual(self.run_it("decide", "--as-session", "--assumed", "nobody there", *ASKED)[0], 2)
        self.assertNotIn("stack_config", json.loads(self.path.read_text()))
        self.assertEqual(self.run_it("decide", "--as-session", "--user-said", "lo stesso per tutto")[0], 0)
        self.assertEqual(self.record()["asked"]["question"], ASKED[1])

    def test_a_model_is_never_assumed(self) -> None:
        self.assertEqual(self.run_it("decide", "--agent", "claude", *THREE, "--assumed", "nobody there")[0], 2)
        self.assertEqual(self.run_it("decide", "--as-session", "--assumed", "nobody there")[0], 0)
        self.assertIn("assumed", self.run_it("status")[1])

    def test_refused(self) -> None:
        yes = ("--user-said", "sì")
        for args in ((*THREE, *yes), ("--agent", "claude", *THREE), ("--agent", "claude", *THREE[:6], *yes), yes,
                     ("--agent", "claude", *THREE, "--as-session", *yes), ("--agent", "Claude Code", *THREE, *yes),
                     ("--as-session", "--user-said", "write to a@b.it"),
                     ("--agent", "claude", "--light", "x; id", "low", *THREE[3:], *yes),
                     ("--agent", "claude", "--light", "x", "$(id)", *THREE[3:], *yes)):
            self.assertEqual(self.run_it("decide", *args)[0], 2, args)
        self.assertNotIn("stack_config", json.loads(self.path.read_text()))

    def test_a_record_written_by_hand_reaches_no_command_line(self) -> None:
        self.path.write_text(json.dumps({"stack_config": {"work_levels": {"agents": {"claude": {"deep": {"model": "x; id", "effort": "high"}}}}}}))
        self.assertIn("model inherit", self.run_it("show", "--level", "deep", "--agent", "claude")[1])


if __name__ == "__main__":
    unittest.main()
