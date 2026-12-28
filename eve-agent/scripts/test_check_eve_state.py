"""check_eve_state.py warns when the agent leaves its sandbox to eve's default."""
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


if __name__ == "__main__":
    unittest.main()
