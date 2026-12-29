"""SKILL.md holds the steps; what a step needs is in a reference it names, and that file exists.

The skill was one file of 16,000 words until 2026-12-28. A reference nobody names is text nobody reads, and a
name without a file is a step without its rules.
"""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
MAX_LINES = 500  # Anthropic's guideline for a SKILL.md


class Layout(unittest.TestCase):
    def setUp(self) -> None:
        self.text = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    def test_the_main_file_stays_short(self) -> None:
        self.assertLessEqual(len(self.text.splitlines()), MAX_LINES, "move the detail to a reference")

    def test_every_reference_it_names_exists(self) -> None:
        named = set(re.findall(r"(?<![\w/-])references/([\w.-]+\.(?:md|tsx?))", self.text))
        self.assertGreater(len(named), 10)
        self.assertEqual([n for n in sorted(named) if not (SKILL / "references" / n).is_file()], [])

    def test_every_reference_is_reachable(self) -> None:
        """Named by SKILL.md, or by a reference that is."""
        refs = {p.name: p.read_text(encoding="utf-8") for p in (SKILL / "references").glob("*.md")}
        seen, queue = set(), [self.text]
        while queue:
            text = queue.pop()
            for name in refs.keys() - seen:
                if name in text:
                    seen.add(name)
                    queue.append(refs[name])
        self.assertEqual(sorted(refs.keys() - seen), [])

    def test_each_library_has_its_own_file(self) -> None:
        for lib in ("shadcn", "base-ui", "mui", "coss"):
            self.assertIn(f"references/{lib}-mapping.md", self.text)


if __name__ == "__main__":
    unittest.main()
