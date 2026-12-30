"""Tests for book.py on real git repositories: what must hold before a version is called tested."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import book as b  # noqa: E402

PRODUCT = """# Test book — the product

## Contents

- US-9 — gift cards · not tested: not built yet

## Cases

### buy — A customer buys one product

- **Must:** yes
- **From:** US-1
- **Given:** a new customer on a phone
- **Steps:**
  1. Open the shop
  2. Pay
- **Expected:** the order is there after a reload

### footer — The footer links open

- **Must:** no
- **From:** US-2
- **Given:** anyone
- **Steps:** open each link
- **Expected:** each page opens
"""
BOOK = """# Test book — sprint-7

Stage: final
Scope: sprint

## Contents

- #31 — pay by card
- #40 — new logger · not tested: nothing a customer can see

## Cases

### declined — A declined card

- **Must:** yes
- **From:** #31, US-4
- **Given:** a full cart
- **Steps:**
  1. Pay with the declined test card
- **Expected:** a message, and the cart is still full

### long-name — A very long name

- **Must:** no
- **From:** #31
- **Given:** a name of 80 letters
- **Steps:** pay
- **Expected:** the receipt does not break
"""


RELEASE = """# Test book — 1.2.0

Stage: final
Scope: release
Includes: sprint-7
"""


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = self.root = Path(tmp.name)
        self.git("init", "-q")
        self.setup_book()

    def setup_book(self):
        d = self.root / b.DIR
        d.mkdir(parents=True)
        (d / "product.md").write_text(PRODUCT)
        (d / "1.2.0.md").write_text(RELEASE)
        (d / "sprint-7.md").write_text(BOOK)
        (self.root / "app.js").write_text("1")
        self.commit()

    def git(self, *a):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                       capture_output=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x", "--allow-empty")

    def edit(self, old, new, name="sprint-7"):
        p = self.root / b.DIR / f"{name}.md"
        text = p.read_text()
        self.assertIn(old, text)
        p.write_text(text.replace(old, new))

    def run_all(self):
        for c in ("buy", "declined", "long-name"):
            b.record(self.root, "sprint-7", c, "pass", "seen")
        b.explored(self.root, "sprint-7", "cart", [], None)

    def left(self):
        return b.ready(self.root, "sprint-7")


class OnePart(Case):
    """One area or one feature, always with the critical paths that go through it."""

    def ids(self, name, **kw):
        cases, unsaid = b.pick(self.root, name, kw.get("area"), kw.get("of"))
        return [c["id"] for c in cases], unsaid

    def area(self, case_from, area, name="product"):
        self.edit(f"- **From:** {case_from}\n", f"- **From:** {case_from}\n- **Area:** {area}\n", name)

    def test_an_area_brings_its_cases_and_its_critical_paths(self):
        self.area("US-2", "Footer")
        self.assertEqual(self.ids("product", area="footer"), (["footer", "buy"], 0))   # `buy` names none: it could go through any
        self.area("US-1", "checkout, cart")
        self.assertEqual(self.ids("product", area="footer"), (["footer"], 0))
        self.area("#31, US-4", "cart", "sprint-7")
        self.assertEqual(self.ids("sprint-7", area="cart"), (["declined", "buy"], 1))   # long-name says no area

    def test_a_feature(self):
        self.area("#31, US-4", "cart", "sprint-7")
        self.area("US-1", "account")
        self.assertEqual(self.ids("sprint-7", of="US-4"), (["declined"], 0))
        with self.assertRaisesRegex(b.Refused, "US-1"):
            self.ids("product", of="US-77")

    def test_the_areas_are_the_projects_own(self):
        self.area("US-2", "foter")
        self.assertEqual(b.problems(self.root, "sprint-7"), [])   # a project with no list
        (self.root / ".workflow").mkdir()
        (self.root / ".workflow" / "meta.json").write_text('{"scrum": {"areas": {"cart": "x", "footer": "y"}}}')
        self.assertEqual(b.problems(self.root, "sprint-7"), ["footer: 'foter' is not an area of this project (cart, footer)"])

    def test_naming_an_area_does_not_ask_for_the_case_again(self):
        self.run_all()
        self.area("#31, US-4", "cart", "sprint-7")
        self.assertTrue(self.left()["ready"])


class TheBook(Case):
    def test_complete(self):
        self.assertEqual(b.problems(self.root, "sprint-7"), [])

    def test_every_item_has_a_case_or_a_reason(self):
        self.edit("- #40 — new logger · not tested: nothing a customer can see", "- #40 — new logger\n- #41")
        self.assertEqual([p[:3] for p in b.problems(self.root, "sprint-7")], ["#40", "#41"])
        self.edit("- #41", "- #41 — not tested:")
        self.assertEqual(len(b.problems(self.root, "sprint-7")), 2)

    def test_incomplete_books(self):
        for old, new, name in (("- **Expected:** the receipt does not break\n", "", "sprint-7"),
                               ("### long-name", "### declined", "sprint-7"), ("### long-name", "### buy", "sprint-7"),
                               ("- **Must:** no", "- **Must:** maybe", "sprint-7"), ("Stage: final", "", "sprint-7"),
                               ("### long-name — A very long name", "### long-name", "sprint-7"),
                               ("- **Must:** yes", "- **Must:** no", "product"), ("Scope: sprint", "Scope: big", "sprint-7"),
                               ("Scope: sprint", "Scope: sprint\nIncludes: 1.2.0", "sprint-7")):
            with self.subTest(new=new, old=old):
                before = {p: p.read_text() for p in (self.root / b.DIR).glob("*.md")}
                self.edit(old, new, name)
                self.assertTrue(b.problems(self.root, "sprint-7"))
                for p, text in before.items():
                    p.write_text(text)

    def test_the_product_is_required(self):
        (self.root / b.DIR / "product.md").unlink()
        with self.assertRaisesRegex(b.Refused, "product.md"):
            b.problems(self.root, "sprint-7")

    def test_what_each_book_runs(self):
        ids = lambda name: [c["id"] for c in b.load(self.root, name)[1]]  # noqa: E731
        self.assertEqual(ids("sprint-7"), ["buy", "declined", "long-name"])
        self.assertEqual(ids("1.2.0"), ["buy", "declined", "footer", "long-name"])

    def test_a_release_answers_for_every_story_of_the_prd(self):
        (self.root / ".workflow").mkdir()
        (self.root / ".workflow" / "PRD.md").write_text("".join(f"- **US-{n}.** As a…\n" for n in (1, 2, 3, 4, 9)))
        self.assertEqual(b.problems(self.root, "sprint-7"), [])
        self.assertEqual([p[:4] for p in b.problems(self.root, "1.2.0")], ["US-3"])
        with (self.root / ".workflow" / "PRD.md").open("a") as f:
            f.write("- US-10. As a user\n")
        self.assertIn("US-10 (line 6) mentioned but not read", b.problems(self.root, "1.2.0")[-1])

    def test_the_templates_do_not_pass_and_nothing_is_overwritten(self):
        self.assertIn("2.0.0.md to fill", b.new(self.root, "2.0.0"))
        self.assertIn("Scope: release", (self.root / b.DIR / "2.0.0.md").read_text())
        b.new(self.root, "sprint-8")
        self.assertIn("Scope: sprint", (self.root / b.DIR / "sprint-8.md").read_text())
        self.assertIn("<fill", b.problems(self.root, "sprint-8")[0])
        self.assertIn("not touched", b.new(self.root, "sprint-7"))
        self.assertEqual((self.root / b.DIR / "sprint-7.md").read_text(), BOOK)


class Ready(Case):
    def test_all_passed(self):
        self.assertEqual(len(self.left()["to_run"]), 4)
        self.run_all()
        self.assertTrue(self.left()["ready"])
        self.commit()  # committing the results is not a change of the code
        self.assertTrue(self.left()["ready"])

    def test_the_release_tests_again_what_the_sprint_passed(self):
        self.run_all()
        r = b.ready(self.root, "1.2.0")
        self.assertFalse(r["ready"])
        self.assertEqual(len(r["to_run"]), 5)

    def test_a_draft_is_not_run(self):
        self.edit("Stage: final", "Stage: draft")
        with self.assertRaisesRegex(b.Refused, "draft"):
            b.record(self.root, "sprint-7", "buy", "pass", "seen")
        with self.assertRaisesRegex(b.Refused, "draft"):
            self.left()

    def test_a_failed_must_case_stops_and_another_does_not(self):
        self.run_all()
        b.record(self.root, "sprint-7", "long-name", "fail", "cut", issue="#50")
        self.assertTrue(self.left()["ready"])
        self.assertIn("#50", self.left()["open"][0])
        b.record(self.root, "sprint-7", "declined", "fail", "empty cart", issue="#51")
        self.assertFalse(self.left()["ready"])
        self.assertIn("#51", self.left()["failed"][0])

    def test_blocked_is_not_a_pass(self):
        self.run_all()
        b.record(self.root, "sprint-7", "declined", "blocked", "no test card")
        self.assertFalse(self.left()["ready"])

    def test_a_fail_needs_its_issue(self):
        with self.assertRaisesRegex(b.Refused, "issue"):
            b.record(self.root, "sprint-7", "buy", "fail", "boom")

    def test_new_code_needs_the_must_cases_again(self):
        self.run_all()
        (self.root / "app.js").write_text("2")
        self.commit()
        self.assertEqual([x.split(" ")[0] for x in self.left()["to_run"]], ["buy", "declined"])

    def test_a_changed_case_runs_again(self):
        self.run_all()
        self.edit("the receipt does not break", "the name is cut")
        self.assertEqual(len(self.left()["to_run"]), 1)

    def test_fail_then_pass_on_the_same_code_stays_failed(self):
        self.run_all()
        b.record(self.root, "sprint-7", "buy", "fail", "boom", issue="#51")
        with self.assertRaisesRegex(b.Refused, "intermittent"):
            b.record(self.root, "sprint-7", "buy", "pass", "fine now")
        b.record(self.root, "sprint-7", "buy", "pass", "fine", not_app="the local database was down")
        b.record(self.root, "sprint-7", "buy", "fail", "boom", issue="#51")
        (self.root / "app.js").write_text("fixed")
        self.commit()
        b.record(self.root, "sprint-7", "buy", "pass", "fine")

    def test_a_requirement_or_a_manual_runs_nothing_again(self):
        self.run_all()
        def change(name):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("new")
        for name in (".workflow/PRD.md", ".claude/skills/verify-web/features/US-1-buy.md", ".claude/skills/verify-web/scripts/drive.mjs"):
            change(name)
            self.commit()
            self.assertEqual(self.left()["to_run"], [], name)
        change(".workflow/tasks.md")   # in no commit: what was tested still has one
        b.record(self.root, "sprint-7", "buy", "pass", "seen")
        self.commit()
        self.assertEqual(self.left()["to_run"], [])
        for name in (".claude/skills/refunds/SKILL.md", "agent/instructions.md", "docs/help.md", "app/.workflow.ts"):   # an app may read these
            change(name)
            self.commit()
            self.assertTrue(self.left()["to_run"], name)
            self.run_all()

    def test_uncommitted_code_has_no_result(self):
        (self.root / "app.js").write_text("2")
        with self.assertRaisesRegex(b.Refused, "app.js"):
            b.record(self.root, "sprint-7", "buy", "pass", "seen")
        self.commit()
        (self.root / "extra.js").write_text("served, and in no commit")
        with self.assertRaisesRegex(b.Refused, "extra.js"):
            b.record(self.root, "sprint-7", "buy", "pass", "seen")
        b.record(self.root, "sprint-7", "buy", "pass", "seen on the preview", commit="HEAD")
        with self.assertRaisesRegex(b.Refused, "not a commit"):
            b.record(self.root, "sprint-7", "buy", "pass", "seen", commit="deadbeef")

    def test_who_tested_it(self):
        b.record(self.root, "sprint-7", "buy", "pass", "seen", by="standard:codex/model-b/medium")
        self.assertEqual(b.results(self.root, "sprint-7")["cases"]["buy"]["by"], "standard:codex/model-b/medium")
        with self.assertRaisesRegex(b.Refused, "--by"):
            b.record(self.root, "sprint-7", "buy", "pass", "seen", by="codex")

    def test_exploration_is_done_or_explained(self):
        for c in ("buy", "declined", "long-name"):
            b.record(self.root, "sprint-7", c, "pass", "seen")
        b.explored(self.root, "sprint-7", None, [], "hotfix")
        self.assertTrue(self.left()["ready"])
        self.assertIn("hotfix", self.left()["open"][0])
        with self.assertRaises(b.Refused):
            b.explored(self.root, "sprint-7", None, [], None)

    def test_what_exploring_found_is_shown_and_adds_up(self):
        self.run_all()
        b.explored(self.root, "sprint-7", "two tabs", ["52", "SHOP-3"], None, private=1)
        r = self.left()
        self.assertTrue(r["ready"])
        self.assertIn("#52, SHOP-3", r["open"][0])
        self.assertIn("1 private report", r["open"][1])
        (self.root / "app.js").write_text("2")
        self.commit()
        self.assertIn("older code", self.left()["open"][0])

    def test_the_command_line(self):
        root = ["--root", str(self.root)]
        self.assertEqual(b.main(["check", "sprint-7", *root]), 0)
        self.assertEqual(b.main(["ready", "sprint-7", *root]), 1)
        self.run_all()
        self.assertEqual(b.main(["ready", "sprint-7", "--json", *root]), 0)
        self.assertEqual(b.main(["ready", "9.9.9", *root]), 2)
        self.assertEqual(b.main(["check", "../x", *root]), 2)
        self.assertEqual(b.main(["check", "product", *root]), 2)


class InAWorkspace(Ready):
    """The project is a folder of a larger repository."""

    def setup_book(self):
        self.root = self.repo / "apps" / "shop"
        self.root.mkdir(parents=True)
        super().setup_book()


if __name__ == "__main__":
    unittest.main()
