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


class Security(unittest.TestCase):
    FORWARD_ALL = 'rewrites: [{ source: "/.well-known/workflow/:path*" }]; withEve(x)'
    FORWARD_HOOKS = 'rewrites: [{ source: "/.well-known/workflow/v1/webhook/:path*" }]; withEve(x)'

    def run_on(self, config: str = "", agent: str = "", eve: str = "1.34.0") -> str:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent").mkdir()
            (root / "agent/agent.ts").write_text(agent, encoding="utf-8")
            (root / "next.config.ts").write_text(config, encoding="utf-8")
            (root / "package.json").write_text(json.dumps({"dependencies": {"eve": eve}}), encoding="utf-8")
            return subprocess.run([sys.executable, str(SCRIPT), tmp], capture_output=True, text=True, check=True).stdout

    def test_an_eve_below_the_floor_is_said_first(self):
        out = self.run_on(eve="1.20.0")
        self.assertLess(out.index("SECURITY"), out.index("FIRST:"))
        self.assertNotIn("SECURITY", self.run_on())

    def test_postgres_exposes_only_the_webhooks(self):
        postgres = 'world: "@workflow/world-postgres"'
        self.assertIn("v1/flow must not be public", self.run_on(self.FORWARD_ALL, postgres))
        for config in (self.FORWARD_HOOKS, "withEve(x)"):
            out = self.run_on(config, postgres)
            self.assertNotIn("v1/flow must not be public", out)
            self.assertNotIn("does not forward", out)

    def test_the_local_world_still_needs_the_callbacks(self):
        self.assertIn("does not forward", self.run_on("withEve(x)"))
        self.assertNotIn("must not be public", self.run_on(self.FORWARD_ALL))


if __name__ == "__main__":
    unittest.main()
