"""SKILL.md holds the rules and the flow; every other surface is in a reference it names, and that file exists.

Until 2026-12-28 it was one file of 12,000 words, half of them the record of past reviews.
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

    def test_every_reference_it_names_exists_and_none_is_orphaned(self) -> None:
        named = set(re.findall(r"references/([\w.-]+\.md)", self.text))
        here = {p.name for p in (SKILL / "references").glob("*.md")}
        self.assertEqual(here - named, set(), "no line of SKILL.md sends a reader to these")
        # design-md-to-app's own file, named with its skill in front
        self.assertEqual(named - here, {"shadcn-mapping.md"})

    def test_the_rules_that_need_no_other_file_stay(self) -> None:
        for rule in ("always stops and asks before `allow` and before `approve`",
                     "never installs or updates one",
                     "never registers one",
                     "### Before a skill is installed, and again before every update"):
            self.assertIn(rule, self.text)


if __name__ == "__main__":
    unittest.main()
