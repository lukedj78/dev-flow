"""Tests for story_lines.py: every shape projects wrote is read, and what is not read is said."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import story_lines as sl  # noqa: E402


class Stories(unittest.TestCase):
    def test_the_shapes_projects_wrote(self) -> None:
        for line, said in (("- **US-1.** As a user, I log in.", "As a user, I log in."), ("- **US-1 (P1).** As a user.", "As a user."),
                           ("* **US-1:** As a user.", "As a user."), ("- **US-1** As a user.", "As a user."), ("- **US-1**: As a user.", "As a user."),
                           ("- **US-1. Train.** As a player, I train.", "Train. As a player, I train."), ("**US-1. Train.**", "Train."),
                           ("- **US-1 — Train** — as a player", "Train as a player"), ("### US-1: Train", "Train")):
            self.assertEqual(sl.read(line), [("US-1", said)], line)
            self.assertEqual(sl.unread(line), [], line)

    def test_what_is_not_a_story(self) -> None:
        for line in ("| US-1 | Basics |", "As US-1 says, the cart stays.", "- **US-1.**", "## US-1", "- **US-1-bis.** x", "- US-1. As a user"):
            self.assertEqual(sl.read(line), [], line)

    def test_the_lost_ones_are_named_with_their_line(self) -> None:
        prd = "# PRD\n\n- **US-2.** As a user, I pay.\n- US-10. As a user, I return it.\n- US-3. As a user, I leave.\n"
        self.assertEqual(sl.unread(prd), [("US-3", 5), ("US-10", 4)])
        self.assertIn("US-3 (line 5), US-10 (line 4)", sl.problem(prd))
        self.assertIsNone(sl.problem("- **US-2.** As a user, I pay. After US-2."))

    def test_a_recorded_decision_is_not_a_lost_story(self) -> None:
        prd = "## Scope changes\n\n| 2026-12-01 | drop US-9 |\n\n## After\n\n- US-4. As a user\n"
        self.assertEqual(sl.unread(prd), [("US-4", 7)])


if __name__ == "__main__":
    unittest.main()
