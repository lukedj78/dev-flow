"""check_eve_state.py warns when the agent leaves its sandbox to eve's default."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check_eve_state.py")
WARNING = "no agent/sandbox.ts"


class SandboxWarning(unittest.TestCase):
    def run_on(self, *files: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("agent/agent.ts", *files):
                path = Path(tmp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("export default defineAgent({ defaultTools: false })\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(SCRIPT), tmp], capture_output=True, text=True, check=True)
        self.assertIn("scaffolded", done.stdout)
        return done.stdout

    def test_warns_without_the_file(self):
        self.assertIn(WARNING, self.run_on())

    def test_quiet_with_either_form(self):
        self.assertNotIn(WARNING, self.run_on("agent/sandbox.ts"))
        self.assertNotIn(WARNING, self.run_on("agent/sandbox/sandbox.ts"))


class IntegrationsTour(unittest.TestCase):
    def run_on(self, stack_config: dict) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".workflow").mkdir()
            (Path(tmp) / ".workflow/meta.json").write_text(json.dumps(
                {"stack": {"agent": "eve"}, "stack_config": stack_config}), encoding="utf-8")
            return subprocess.run([sys.executable, str(SCRIPT), tmp], capture_output=True, text=True, check=True).stdout

    def test_the_tour_comes_before_the_scaffold(self):
        out = self.run_on({})
        self.assertLess(out.index("FIRST: the integrations tour"), out.index("MODE: scaffold"))

    def test_quiet_once_recorded_or_skipped(self):
        out = self.run_on({"eve_integrations": {"list": "docs/eve-integrations.md", "chosen": ["memory/file"]}})
        self.assertNotIn("FIRST:", out)
        self.assertIn("chosen memory/file", out)
        self.assertIn("tour skipped — no services", self.run_on({"eve_integrations": {"skipped": "no services"}}))


if __name__ == "__main__":
    unittest.main()
