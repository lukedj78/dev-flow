"""eve_security.py names every copy of eve older than the security floor, wherever the project writes it."""
import json
import tempfile
import unittest
from pathlib import Path

import eve_security as es


class EveSecurity(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name: str, content: object) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def test_order(self) -> None:
        for old in ("0.91.0", "1.4.0", "1.33.9", "^1.4.0", "1.34.0-rc.1"):
            self.assertTrue(es.below(old), old)
        for fine in ("1.34.0", "1.34.1", "^1.34.0", "1.100.0", "2.0.0", "2.0.0-rc.1", "latest", "catalog:", None):
            self.assertFalse(es.below(fine), fine)

    def test_each_lockfile(self) -> None:
        for name, text in (
            ("pnpm-lock.yaml", "packages:\n\n  eve@1.20.0:\n    resolution: {}\n\nsnapshots:\n\n  eve@1.20.0(ai@7.0.1):\n"),
            ("yarn.lock", '"eve@npm:^1.4.0":\n  version: 1.20.0\n'),
            ("bun.lock", '"eve": ["eve@1.20.0", "", {}]'),
            ("package-lock.json", {"packages": {"node_modules/eve": {"version": "1.20.0"}}}),
        ):
            with self.subTest(name):
                self.write(name, text)
                self.assertEqual(es.versions(self.root), [(name, "1.20.0")])
                self.assertIn("1.20.0", es.note(self.root))
                (self.root / name).unlink()

    def test_a_lock_still_on_the_old_one_is_named(self) -> None:
        self.write("apps/agent/package.json", {"dependencies": {"eve": "1.34.0"}})
        self.write(".workflow/meta.json", {"stack_config": {"eve_version": "1.34.0"}})
        self.assertIsNone(es.note(self.root))
        self.write("pnpm-lock.yaml", "packages:\n\n  eve@1.34.0:\n    x: 1\n\n  eve@1.32.0:\n    x: 1\n")
        self.assertIn("1.32.0 (pnpm-lock.yaml)", es.note(self.root))

    def test_the_pin_alone_counts(self) -> None:
        self.write(".workflow/meta.json", {"stack_config": {"eve_version": "1.4.0"}})
        self.assertIn("stack_config.eve_version", es.note(self.root))
        self.assertIn("critical", es.note(self.root))

    def test_critical_is_said_only_where_it_is_true(self) -> None:
        self.write("package.json", {"dependencies": {"eve": "1.32.0"}})
        self.assertNotIn("critical", es.note(self.root))

    def test_other_packages_and_broken_files_are_quiet(self) -> None:
        self.write("package.json", {"dependencies": {"steve": "1.0.0"}, "devDependencies": None})
        self.write("pnpm-lock.yaml", "packages:\n\n  steve@1.0.0:\n  '@x/eve@1.0.0':\n")
        self.write(".workflow/meta.json", "{broken")
        self.assertEqual(es.versions(self.root), [])
        self.assertEqual(es.main([str(self.root)]), 0)


if __name__ == "__main__":
    unittest.main()
