"""Every workflow that dev-flow gives to a project is one that GitHub can read. A file that is not valid YAML starts nothing, says so on no pull
request, and leaves the required check missing on all of them."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

import yaml   # not skipped when it is missing: a test that did not run let a broken file out on 2026-12-31

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "git-flow" / "scripts"), str(ROOT / "dev-flow" / "scripts")]
import door  # noqa: E402
import jobs  # noqa: E402
import test_jobs  # noqa: E402

AGENT = 'claude -p --tools "" --strict-mcp-config'


class Strict(yaml.SafeLoader):
    """GitHub refuses a key written twice, PyYAML keeps the last one."""

    def construct_mapping(self, node, deep=False):
        names = [k.value for k, _ in node.value]
        if len(names) != len(set(names)):
            raise yaml.constructor.ConstructorError(None, None, f"a key is there twice: {names}", node.start_mark)
        return super().construct_mapping(node, deep)


def read(text: str) -> dict:
    got = yaml.load(text, Strict)
    on = got.get("on", got.get(True))   # YAML 1.1 reads `on` as true
    assert on and got["jobs"], "it starts on nothing, or has no job"
    for name in ("name", "run-name"):
        assert isinstance(got.get(name, ""), str), f"{name} is not a text"
    for name, job in got["jobs"].items():
        assert isinstance(job["runs-on"], str) and job["steps"], name
        for step in job["steps"]:
            assert ("run" in step) != ("uses" in step), (name, step)
            assert all(isinstance(step.get(k, ""), str) for k in ("run", "uses", "if", "name")), (name, step)
    return got


class Workflows(unittest.TestCase):
    def test_the_files_that_are_copied(self):
        found = [p for folder in ROOT.glob("*/assets") for p in folder.rglob("*.y*ml") if "runs-on:" in p.read_text(encoding="utf-8") and p.name != "door.yml"]
        self.assertIn(ROOT / "git-flow/assets/git-flow.yml", found)
        for p in found:
            with self.subTest(p.relative_to(ROOT)):
                read(p.read_text(encoding="utf-8"))

    def test_the_door(self):
        for look in ("", f"{AGENT} --input-format stream-json --output-format stream-json --verbose"):
            read(door.workflow("npm i -g x", AGENT, AGENT, "KEY", "Europe/Rome", "08:00-20:00", "a" * 40, ["ci"], look=look))

    def test_the_ones_written_in_the_pages(self):
        seen = 0
        for p in ROOT.glob("*/references/*.md"):
            for block in re.findall(r"^```ya?ml\n(.*?)^```", p.read_text(encoding="utf-8"), re.S | re.M):
                if "runs-on:" in block and re.search(r"^on:", block, re.M):   # Expo's own have another form
                    seen += 1
                    with self.subTest(p.relative_to(ROOT), block=block[:40]):
                        read(block)
        self.assertGreaterEqual(seen, 2)


class Jobs(test_jobs.Jobs):
    """The scheduled jobs: the ones its own tests write, all of them read here."""

    def setUp(self):
        super().setUp()
        for name in ("workflow", "live_workflow"):
            real = getattr(jobs, name)

            def checked(*a, real=real, **k):
                text = real(*a, **k)
                read(text)
                return text
            patch = unittest.mock.patch.object(jobs, name, checked)
            patch.start()
            self.addCleanup(patch.stop)


if __name__ == "__main__":
    unittest.main()
