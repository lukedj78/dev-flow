"""Tests for wireframes.py. Temp directories only: nothing real is read or written.

    cd wireframe-canvas/scripts && python3 -m unittest -v
"""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
DEVFLOW = HERE.parents[1] / "dev-flow" / "scripts"
sys.path.insert(0, str(HERE))
import wireframes as wf  # noqa: E402

PRD = "## User stories\n- **US-1.** As a visitor…\n- **US-2.** As a traveller…\n- **US-3.** As an agency…\n"
INVENTORY = """# Inventory

## A — Public

| ID | Screen | Route | Roles | Stories | States |
|---|---|---|---|---|---|
| A1 | Home | `/` | visitor | US-1 | L |
| A2 | Sign in | `/sign-in` | all | US-2, US-3 | Er |

| Legend | Meaning |
|---|---|
| L | loading |
"""


ARGUMENT = """# Page argument

## Inventory
- Via dei Sette Portoni, the street the agency is named after
- the 1924 tram timetable framed in the office
- forty-two villages, each visited before it is sold
- the ferry at seven from Milazzo
- one guide per eight travellers, never more
- lemon groves of the Conca d'Oro
- the founders' grandmother's recipe book
- closed in August, when the island is for islanders

## Idea
Idea: On this page, the 1924 tram timetable becomes the itinerary format every trip is shown in.

## Competitor test
Competitor: Sicily Uncovered, two streets away.
Result: their trips have no timetable of their own — the sentence fails for them.

## Argument
| Section | Claim | Proof |
|---|---|---|
| Hero | Small groups that see the island by timetable | the timetable itinerary, real stops and times |
| Trips | Every village visited before it is sold | the 42 villages on the map, with visit dates |
"""


def run(*argv: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = wf.main(list(argv))
    return rc, out.getvalue() + err.getvalue()


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".workflow").mkdir()
        (self.root / "docs/wireframes").mkdir(parents=True)
        (self.root / ".workflow/PRD.md").write_text(PRD)
        self.inv = self.root / "docs/wireframes/screen-inventory.md"
        self.inv.write_text(INVENTORY)
        self.arg = self.root / "docs/wireframes/page-argument.md"
        self.arg.write_text(ARGUMENT)
        self.meta_path = self.root / ".workflow/meta.json"
        self.meta_path.write_text(json.dumps({"phase": "design_extracted", "history": [],
                                              "stack_config": {"git_flow": {"model": "free", "user_said": "not under test here"}},
                                              "stack": {"framework": "expo-rn", "data_residency": "none"}}))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def meta(self) -> dict:
        return json.loads(self.meta_path.read_text())

    def approve(self, *extra: str) -> tuple[int, str]:
        return run("approve", str(self.root), "--canvas-url", "https://claude.ai/artifact/x",
                   "--user-said", "approvato, procedi", *extra)


class Canvas(Fixture):
    """A project started with `steps`: the canvas is a Design one, and the user saw it piece by piece."""
    LIKE = ("--looked", "shop: apps/web/login", "--asked", "Da quali pagine di accesso parto?", "--option", "own=Quelle di shop", "--option", "library=Il blocco della libreria")

    def setUp(self) -> None:
        super().setUp()
        meta = self.meta()
        meta["stack_config"]["steps"] = {}
        self.meta_path.write_text(json.dumps(meta))
        self.rows = wf.parse_inventory(INVENTORY)
        self.areas = {wf.area_of(r["id"]): [x["id"] for x in self.rows if wf.area_of(x["id"]) == wf.area_of(r["id"])] for r in self.rows}

    def draw(self, *ids: str, phone: int = 390) -> None:
        b = {f"{i}-{w}.dc.html": {"x": 0, "y": 0, "w": w, "h": 900, "title": f"{i} · Pagina · {w}", "page": "a"} for i in ids for w in (1440, phone)}
        (self.root / wf.CANVAS).write_text(json.dumps({"v": 3, "pages": [{"id": "a", "name": "A"}], "boards": {"Main.dc.html": {"w": 1440, "title": "Indice"}, **b}}))

    def like(self, start: str = "own", *extra: str) -> tuple[int, str]:
        return run("like", str(self.root), "--as", start, *self.LIKE, "--user-said", "parti da shop", *extra)

    def area(self, area: str, *extra: str) -> tuple[int, str]:
        return run("area", str(self.root), "--area", area, "--user-said", "va bene così", *extra)

    def test_the_whole_way(self) -> None:
        self.assertEqual(self.like("own", "--from", "https://github.com/x/shop/login")[0], 0)
        for area, screens in self.areas.items():
            self.draw(screens[0])
            self.assertEqual(self.area(area, "--first", screens[0])[0], 0)
            self.draw(*screens)
            self.assertEqual(self.area(area)[0], 0)
        self.draw(*[r["id"] for r in self.rows])
        rc, out = self.approve()
        self.assertEqual(rc, 0, out)
        w = self.meta()["wireframes"]
        self.assertEqual((w["artboards"], w["like"]["start"], set(w["areas"])), (2 * len(self.rows), "own", set(self.areas)))

    def test_a_gallery_is_not_a_canvas(self) -> None:
        self.like("own", "--from", "https://x.it/login")
        rc, out = self.approve()
        self.assertEqual(rc, 1)
        self.assertIn("type Design", out)
        self.assertIn("areas the user has not reviewed", out)
        for text in ('{"files": []}', '[]', 'x', '{"pages": [], "boards": {}}'):
            (self.root / wf.CANVAS).write_text(text)
            self.assertIn("is not the project/canvas.json", run("canvas", str(self.root))[1])

    def test_a_board_missing_or_of_another_width_is_named(self) -> None:
        self.draw(*[r["id"] for r in self.rows[1:]])
        self.assertIn(f"{self.rows[0]['id']} (desktop 1440 and phone 390)", run("canvas", str(self.root))[1])
        self.draw(*[r["id"] for r in self.rows], phone=375)
        self.assertIn("(phone 390)", run("canvas", str(self.root))[1])

    def test_drawn_elsewhere_only_if_the_user_agreed(self) -> None:
        ask = ("--asked", "Qui non posso fare una tela Design: disegno in Figma?", "--option", "other=Sì, in Figma", "--user-said", "sì, Figma")
        self.assertEqual(run("canvas", str(self.root), "--other", "Figma", *ask)[0], 1)   # one option is not a question
        self.assertEqual(run("canvas", str(self.root), "--other", "Figma", *ask, "--option", "design=No, aspetto la tela")[0], 0)
        self.assertEqual(run("canvas", str(self.root))[0], 0)

    def test_the_first_area_waits_for_the_starting_point_and_a_big_one_for_its_first_screen(self) -> None:
        self.inv.write_text(INVENTORY + "\n## Z — Access\n\n| ID | Screen | Route | Roles | Stories | States |\n|---|---|---|---|---|---|\n"
                            + "".join(f"| Z{i} | S | `/z{i}` | user | US-1 | — |\n" for i in (1, 2, 3)))
        self.draw("Z1", "Z2", "Z3")
        self.assertIn("`like`", self.area("Z")[1])
        self.assertIn("--from", self.like()[1])
        self.assertIn("--looked", run("like", str(self.root), "--as", "library", *self.LIKE[2:], "--user-said", "il blocco")[1])
        self.assertEqual(self.like("library")[0], 0)
        self.assertIn("one before the others", self.area("Z")[1])
        self.assertIn("no screen Z9", self.area("Z", "--first", "Z9")[1])
        self.assertEqual(self.area("Z", "--first", "Z2")[0], 0)
        self.assertIn("the user saw Z2", self.area("Z", "--together", "falle tutte di seguito stanotte")[1])
        self.assertEqual(self.area("Z")[0], 0)

    def test_all_the_screens_at_once_only_with_the_words_the_user_asked_it_with(self) -> None:
        self.inv.write_text(INVENTORY + "\n## Z — Access\n\n| ID | Screen | Route | Roles | Stories | States |\n|---|---|---|---|---|---|\n"
                            + "".join(f"| Z{i} | S | `/z{i}` | user | US-1 | — |\n" for i in (1, 2, 3)))
        self.draw("Z1", "Z2")
        self.like("library")
        asked_for = ("--together", "disegna tutte le schermate di seguito stanotte")
        self.assertIn("must quote", self.area("Z", "--together", " … ")[1])
        self.assertIn("the same words", self.area("Z", "--together", "Va bene così.")[1])   # the yes to the result is not the request
        self.assertIn("no screen came first", self.area("Z", "--first", "Z1", *asked_for)[1])
        self.assertIn("Z3", self.area("Z", *asked_for)[1])   # still every screen on the canvas
        self.assertNotIn("areas", self.meta()["wireframes"])
        self.draw("Z1", "Z2", "Z3")
        self.assertIn("--together", self.area("Z")[1])
        self.assertEqual(self.area("Z", *asked_for)[0], 0)
        entry = self.meta()["wireframes"]["areas"]["Z"]
        self.assertEqual((entry["together"]["user_said"], entry["user_said"], entry["screens"]), (asked_for[1], "va bene così", ["Z1", "Z2", "Z3"]))
        self.assertNotIn("first", entry)   # nobody saw one before the others, and the record does not say so
        self.assertEqual(self.area("Z")[0], 0)   # reviewed again after a change: the request is already there

    def library(self) -> None:
        meta = self.meta()
        meta["stack"] = {"framework": "next", "ui": "ui-sdk", "ui_registry": {"namespace": "@k", "url": "https://kit.example/r/{name}.json"}}
        meta["stack_config"]["ui_decision"] = {"ui": "ui-sdk", "registry": "@k", "user_said": "il mio registro"}
        self.meta_path.write_text(json.dumps(meta))
        self.list = self.root / "registry.json"
        item = {"type": "registry:block", "categories": ["shell"]}
        self.list.write_text(json.dumps({"items": [
            {**item, "name": "service-page-01", "description": "The service pages: 404, 403, 500 and a phone offline."},
            {**item, "name": "auth-form-01", "categories": ["forms"], "description": "Sign in and sign up: email and password."},
            {**item, "name": "button-07", "categories": ["button", "variants"], "description": "A 404 button."},
            {**item, "name": "chart-pie", "categories": ["charts", "charts-pie"], "description": "404"},
            {"name": "button", "type": "registry:ui", "description": "404"}]}))

    def test_the_blocks_that_fit_a_screen_are_listed_in_the_users_language(self) -> None:
        self.library()
        self.inv.write_text(INVENTORY.replace("| A1 | Home | `/` |", "| A1 | Pagina non trovata | overlay |"))
        rc, out = run("blocks", str(self.root), "--file", str(self.list))
        self.assertEqual(rc, 0, out)
        first, second = out.split("A2 Sign in")
        self.assertIn("2 blocks", first)   # not the variants, the charts, the single components
        self.assertTrue("service-page-01" in first and "auth-form-01" not in first, out)
        self.assertTrue("auth-form-01" in second and "service-page-01" not in second, out)
        self.assertIn("service-page-01", run("blocks", str(self.root), "--file", str(self.list), "--search", "sei offline")[1])

    def test_an_area_says_which_blocks_it_starts_from(self) -> None:
        self.library()
        self.like("library")
        self.draw("A1", "A2")
        self.assertIn("nobody looked", self.area("A")[1])
        run("blocks", str(self.root), "--file", str(self.list))
        self.assertIn("no `Block` in the inventory for A1, A2", self.area("A")[1])
        table = INVENTORY.replace("| States |\n|---|---|---|---|---|---|", "| States | Block |\n|---|---|---|---|---|---|---|").replace("| L |\n| A2", "| L | %s |\n| A2")
        self.inv.write_text((table % "—").replace("| Er |", "| Er | `auth-form-9` |"))
        out = self.area("A")[1]
        self.assertIn("for A1:", out)   # a dash with no reason
        self.assertIn("A2: auth-form-9 is not a block", out)
        self.inv.write_text((table % "— la home è il visualizzatore").replace("| Er |", "| Er | `auth-form-01` |"))
        self.assertEqual(self.area("A")[0], 0)

    def test_what_was_reviewed_before_or_cannot_be_read_is_not_refused(self) -> None:
        self.library()
        self.like("library")
        self.draw("A1", "A2")
        with mock.patch("urllib.request.urlopen", side_effect=OSError("blocked")):
            rc, out = run("blocks", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("--file", out)
        self.assertEqual(self.area("A", "--no-blocks", "la rete di qui non lo raggiunge")[0], 0)
        meta = self.meta()
        del meta["wireframes"]["areas"]["A"]["no_blocks"]   # as one reviewed before the blocks were asked for
        self.meta_path.write_text(json.dumps(meta))
        self.assertEqual(self.area("A")[0], 0)

    def test_the_list_already_read_serves_when_the_network_does_not(self) -> None:
        self.library()
        run("blocks", str(self.root), "--file", str(self.list))
        with mock.patch("urllib.request.urlopen", side_effect=OSError("blocked")):
            rc, out = run("blocks", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertIn("did not answer", out)

    def test_screens_on_two_canvases(self) -> None:
        self.like("library")
        self.draw("A2")
        (self.root / wf.CANVAS).rename(self.root / "docs/wireframes/canvas-2.json")
        self.draw("A1")
        rc, out = run("canvas", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertIn("canvas-2.json: 3 boards", out)
        self.area("A")
        self.assertIn("2 canvases", self.approve()[1])
        rc, out = self.approve("--canvas-url", "https://claude.ai/artifact/y")
        self.assertEqual(rc, 0, out)
        w = self.meta()["wireframes"]
        self.assertEqual((w["canvas_url"], len(w["canvas_urls"]), w["artboards"]), ("https://claude.ai/artifact/x", 2, 4))
        self.approve("--replace", "--canvas-url", "https://claude.ai/artifact/y")
        self.assertEqual(run("approve", str(self.root), "--amend", "--screens", "A1", "--user-said", "ok")[0], 0)
        self.assertEqual(len(self.meta()["wireframes"]["canvas_urls"]), 2)   # a change does not lose the second


class Budget(Fixture):
    def screens(self, **areas: int) -> None:
        self.inv.write_text("| ID | Screen | Route | Roles | Stories | States |\n|---|---|---|---|---|---|\n"
                            + "".join(f"| {a}{i} | S | `/{a}{i}` | user | US-1, US-2, US-3 | L, E |\n" for a, n in areas.items() for i in range(1, n + 1)))

    def test_a_small_product_fits(self) -> None:
        rc, out = run("coverage", str(self.root))
        self.assertEqual(rc, 0)
        self.assertIn("4 boards for the pairs + 2 for the states, one each = 6 files", out)
        self.assertNotIn("⚠", out)

    def test_two_themes_that_do_not_fit_are_said_before_drawing(self) -> None:
        self.screens(A=40, B=50, C=28)
        self.assertIn("one publish takes 256", run("coverage", str(self.root))[1])   # 472: they fit, in more than one publish
        (self.root / ".workflow/DESIGN.md").write_text("---\ncolors:\n  a: '#fff'\ncolors-dark:\n  a: '#000'\n---\n")
        rc, out = run("coverage", str(self.root))
        self.assertEqual(rc, 0)   # a warning: the inventory is complete
        self.assertIn("in 2 themes = 944 files", out)
        self.assertIn("3 canvases, whole areas on each: A (320); B (400); C (224)", out)
        self.assertIn("one screen for each area: 478 files", out)
        self.assertNotIn("still too many", out)
        self.assertNotIn("⚠", run("coverage", str(self.root), "--themes", "1")[1])

    def test_an_area_larger_than_a_canvas(self) -> None:
        self.screens(A=150)
        self.assertIn("divide it in the inventory", run("coverage", str(self.root))[1])


class Coverage(Fixture):
    def test_complete_inventory_passes_and_other_tables_are_ignored(self) -> None:
        rc, out = run("coverage", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertIn("2 screens", out)

    def test_a_story_without_a_screen_is_named(self) -> None:
        (self.root / ".workflow/PRD.md").write_text(PRD + "- **US-4.** As a supplier…\n")
        rc, out = run("coverage", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("US-4", out)

    def test_an_empty_states_cell_is_a_gap(self) -> None:
        self.inv.write_text(INVENTORY.replace("| US-1 | L |", "| US-1 |  |"))
        rc, out = run("coverage", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("A1", out)

    def test_screen_rows_in_a_table_without_states_are_named_not_dropped(self) -> None:
        # Measured on smart-travel 2026-10-10: two tables (emails, system states) had no States column
        # and 18 screens vanished from the count without a word.
        self.inv.write_text(INVENTORY + "\n| ID | Screen | Stories |\n|---|---|---|\n| M1 | Email | US-1 |\n")
        rc, out = run("coverage", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("not counted: M1", out)


class Approve(Fixture):
    def test_approve_records_counts_and_the_users_words(self) -> None:
        rc, out = self.approve()
        self.assertEqual(rc, 0, out)
        w = self.meta()["wireframes"]
        self.assertEqual((w["screens"], w["artboards"], w["approved_by_user"]), (2, 4, True))
        self.assertEqual(w["approval_quote"], "approvato, procedi")
        self.assertIsNone(w["screenshots_posted_at"])

    def test_a_web_project_is_drawn_on_a_library_the_user_chose(self) -> None:
        # cpq-platform (2026-12-19): boards drawn on ui-agent, stack.ui a default nobody chose, scaffold on shadcn
        m = self.meta()
        m["stack"] = {"framework": "next", "ui": "shadcn", "data_residency": "none"}
        self.meta_path.write_text(json.dumps(m))
        self.assertEqual(self.approve()[0], 1)
        m["stack_config"] = {"ui_decision": {"ui": "ui-sdk", "registry": "@ui-agent", "offered": ["shadcn", "ui-sdk"],
                                             "user_said": "ui-agent"}}
        self.meta_path.write_text(json.dumps(m))
        self.assertEqual(self.approve()[0], 0)
        self.assertEqual(self.meta()["wireframes"]["ui_library"], {"ui": "ui-sdk", "registry": "@ui-agent"})

    def test_approve_refuses_an_incomplete_inventory(self) -> None:
        (self.root / ".workflow/PRD.md").write_text(PRD + "- **US-9.** …\n")
        self.assertEqual(self.approve()[0], 1)
        self.assertNotIn("wireframes", self.meta())

    def test_approve_refuses_too_few_artboards(self) -> None:
        self.assertEqual(self.approve("--artboards", "3")[0], 1)

    def test_skip_needs_a_reason(self) -> None:
        self.assertEqual(run("skip", str(self.root), "--reason", "  ")[0], 1)
        self.assertEqual(run("skip", str(self.root), "--reason", "one-screen tool")[0], 0)
        self.assertTrue(self.meta()["wireframes"]["skipped"])

    def test_approval_opens_the_scaffold_gate(self) -> None:
        def set_phase() -> int:
            return subprocess.run([sys.executable, str(DEVFLOW / "update_meta.py"), str(self.root),
                                   "set-phase", "scaffolded"], capture_output=True, text=True).returncode
        self.assertEqual(set_phase(), 1)
        self.approve()
        self.assertEqual(set_phase(), 0)


class Argument(Fixture):
    def test_a_complete_argument_passes(self) -> None:
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertIn("✓", out)

    def test_a_short_inventory_is_named(self) -> None:
        self.arg.write_text(ARGUMENT.replace("- closed in August, when the island is for islanders\n", ""))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("7 inventory items", out)

    def test_an_idea_without_becomes_is_named(self) -> None:
        self.arg.write_text(ARGUMENT.replace(" becomes the itinerary format", ", shown as the format"))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("Idea:", out)

    def test_an_empty_competitor_test_is_named(self) -> None:
        self.arg.write_text(ARGUMENT.replace("Result: their trips have no timetable of their own — the sentence fails for them.", "Result:"))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("Result:", out)

    def test_a_claim_without_proof_is_named(self) -> None:
        self.arg.write_text(ARGUMENT.replace("| the 42 villages on the map, with visit dates |", "|  |"))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("Trips", out)

    def test_placeholders_are_gaps(self) -> None:
        self.arg.write_text(ARGUMENT.replace("Competitor: Sicily Uncovered, two streets away.", "Competitor: <TBD>"))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 1)

    def test_no_public_screen_needs_no_argument(self) -> None:
        self.inv.write_text(INVENTORY.replace("| visitor |", "| traveller |"))
        self.arg.unlink()
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertIn("no public screen", out)
        rc, _ = self.approve()
        self.assertEqual(rc, 0)

    def test_the_idea_may_be_written_in_the_users_language_or_with_an_arrow(self) -> None:
        for idea in ("Idea: In questa pagina, l'orario del tram del 1924 diventa il formato di ogni viaggio.",
                     "Idea: the 1924 tram timetable → the itinerary format every trip is shown in.",
                     "**Idea:** On this page, the 1924 tram timetable becomes the itinerary format."):
            with self.subTest(idea):
                self.arg.write_text(ARGUMENT.replace(
                    "Idea: On this page, the 1924 tram timetable becomes the itinerary format every trip is shown in.", idea))
                rc, out = run("argument", str(self.root))
                self.assertEqual(rc, 0, out)

    def test_an_ellipsis_inside_real_content_is_not_a_placeholder(self) -> None:
        self.arg.write_text(ARGUMENT.replace("- closed in August, when the island is for islanders",
                                             "- closed Sundays… and all of August"))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 0, out)

    def test_the_argument_table_is_read_by_header_name(self) -> None:
        self.arg.write_text(ARGUMENT.replace("| Section | Claim | Proof |\n|---|---|---|",
                                             "| # | Proof | Section | Claim |\n|---|---|---|---|")
                            .replace("| Hero | Small groups that see the island by timetable | the timetable itinerary, real stops and times |",
                                     "| 1 | the timetable itinerary, real stops and times | Hero | Small groups that see the island by timetable |")
                            .replace("| Trips | Every village visited before it is sold | the 42 villages on the map, with visit dates |",
                                     "| 2 | the 42 villages on the map, with visit dates | Trips | Every village visited before it is sold |"))
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 0, out)

    def test_a_missing_inventory_is_a_gap_not_a_pass(self) -> None:
        self.inv.unlink()
        rc, out = run("argument", str(self.root))
        self.assertEqual(rc, 1, out)
        self.assertIn("screen-inventory.md", out)

    def test_role_column_and_word_variants_count_as_public(self) -> None:
        for header, role in (("Role", "visitor"), ("Ruoli", "visitatore"), ("Roles", "visitors")):
            with self.subTest(header=header, role=role):
                self.inv.write_text(INVENTORY.replace("| Roles |", f"| {header} |").replace("| visitor |", f"| {role} |"))
                self.arg.unlink(missing_ok=True)
                rc, out = run("argument", str(self.root))
                self.assertEqual(rc, 1, out)

    def test_approve_refuses_a_public_area_without_an_argument(self) -> None:
        self.arg.unlink()
        rc, out = self.approve()
        self.assertEqual(rc, 1)
        self.assertIn("page-argument.md", out)
        self.assertNotIn("wireframes", self.meta())

    def test_approve_records_the_argument(self) -> None:
        rc, _ = self.approve()
        self.assertEqual(rc, 0)
        self.assertEqual(self.meta()["wireframes"]["argument"], "docs/wireframes/page-argument.md")

    def test_no_argument_needs_a_reason_and_is_recorded(self) -> None:
        self.arg.unlink()
        rc, _ = self.approve("--no-argument", "  ")
        self.assertEqual(rc, 1)
        rc, _ = self.approve("--no-argument", "the public site is the client's own agency")
        self.assertEqual(rc, 0)
        self.assertEqual(self.meta()["wireframes"]["argument"],
                         {"skipped": "the public site is the client's own agency"})


class Screenshots(Fixture):
    def test_targets_map_each_story_to_its_screens(self) -> None:
        rc, out = run("targets", str(self.root))
        t = json.loads(out)
        self.assertEqual([s["id"] for s in t["US-3"]], ["A2"])
        self.assertEqual(t["US-1"][0]["phone"], "docs/wireframes/png/A1-phone.png")

    def test_comments_go_to_every_issue_whose_story_maps_to_a_screen(self) -> None:
        (self.root / ".workflow/tasks.md").write_text(
            "## Epic: Auth (US-2) · S0\n\n"
            "- [ ] **Build the sign-in page** — from the artboard\n"
            "- [ ] **Wire the session** — server side\n\n"
            "## Epic: Home\n\n### US-1: As a visitor…\n\n- [ ] **Build the home** — hero first\n"
            "- [ ] **Unrelated chore** — no story\n")
        (self.root / ".workflow/github-issues.json").write_text(json.dumps(
            {"Build the sign-in page": 12, "Wire the session": 13, "Build the home": 14}))
        rc, out = run("comments", str(self.root), "--repo", "o/n", "--ref", "abc123", "--out", "c",
                      "--map", ".workflow/github-issues.json")
        self.assertEqual(rc, 0, out)
        plan = {c["issue"]: c["screens"] for c in json.loads(out)["comments"]}
        self.assertEqual(plan, {"12": ["A2"], "13": ["A2"], "14": ["A1"]})
        body = (self.root / "c/14.md").read_text()
        self.assertIn("https://github.com/o/n/blob/abc123/docs/wireframes/png/A1-phone.png?raw=true", body)

    def test_comments_use_the_tracker_issue_map(self) -> None:
        # scrum records issues by task_key in meta.json#tracker.issue_map, on Linear, Jira or GitHub
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scrum" / "scripts"))
        from task_key import task_key
        (self.root / ".workflow/tasks.md").write_text(
            "## Epic: Auth (US-2) · S0\n\n- [ ] **Build the sign-in page** — from the artboard\n"
            "## Epic: Home\n\n### US-1: As a visitor…\n\n- [ ] **Build the home** — hero first\n")
        meta = self.meta()
        meta["tracker"] = {"provider": "linear", "issue_map": {
            task_key("- [ ] **Build the sign-in page** — x"): "LUC-3", task_key("- [ ] **Build the home** — x"): "LUC-4"}}
        (self.root / ".workflow/meta.json").write_text(json.dumps(meta))
        rc, out = run("comments", str(self.root), "--out", "c")
        self.assertEqual(rc, 0, out)
        plan = {c["issue"]: c["screens"] for c in json.loads(out)["comments"]}
        self.assertEqual(plan, {"LUC-3": ["A2"], "LUC-4": ["A1"]})
        body = (self.root / "c/LUC-4.md").read_text()
        self.assertIn("docs/wireframes/png/A1-phone.png", body)
        self.assertNotIn("github.com", body)   # not GitHub: the agent attaches the files

    def test_comments_reach_a_task_with_no_text_and_stop_on_an_unreadable_one(self) -> None:
        # issue 165: a task without ` — ` got no screens, and nobody was told
        tasks = self.root / ".workflow/tasks.md"
        tasks.write_text("## Epic: Auth (US-2)\n\n- [ ] **Build the sign-in page** *(addressed by `screenshot-to-page`)*\n"
                         "- [ ] ~~**Magic link** — by mail~~ cut 2026-12-01: later\n")
        rc, out = run("comments", str(self.root), "--out", "c")
        self.assertEqual(rc, 0, out)
        self.assertEqual([(c["title"], c["screens"]) for c in json.loads(out)["comments"]], [("Build the sign-in page", ["A2"])])
        tasks.write_text(tasks.read_text() + "- [ ] No bold title\n")
        rc, out = run("comments", str(self.root), "--out", "c2")
        self.assertEqual(rc, 1)
        self.assertFalse((self.root / "c2").exists())

    def test_comments_are_in_the_language_of_the_issues(self) -> None:
        def body(tasks: str, prd: str, locales: object, *extra: str) -> str:
            (self.root / ".workflow/tasks.md").write_text(tasks, encoding="utf-8")
            (self.root / ".workflow/PRD.md").write_text(prd, encoding="utf-8")
            self.meta_path.write_text(json.dumps({"stack": {"locales": locales}}))
            rc, out = run("comments", str(self.root), "--out", "c", *extra)
            self.assertEqual(rc, 0, out)
            text = Path(json.loads(out)["comments"][0]["body"]).read_text(encoding="utf-8")
            self.assertEqual(json.loads(out)["language"], "it" if "canvas approvato" in text else "en")
            return text

        italian = "## Epic: Accesso (US-2)\n\n- [ ] **Pagina di accesso** — il modulo della `the page of the app`\n"
        english = "## Epic: Auth (US-2)\n\n- [ ] **Sign-in page** — the form, with the errors\n"
        mute = "## Epic: Login (US-2)\n\n- [ ] **Login**\n"
        text = body(italian, PRD, ["en", "it"])   # the default locales say English, and are the app's
        for word in ("telefono: da allegare", "Inventario delle schermate:"):
            self.assertIn(word, text)
        for word in ("approved", "attach ", "Inventory:"):
            self.assertNotIn(word, text)
        self.assertIn("approved canvas", body(english, "Le storie di chi viaggia", ["it", "en"]))
        self.assertIn("canvas approvato", body(mute, "Le storie di chi viaggia", ["en", "it"]))   # the PRD, then the locales
        self.assertIn("canvas approvato", body(mute, "US-2", ["it", "en"]))
        self.assertIn("approved canvas", body(mute, "US-2", None))
        self.assertIn("approved canvas", body(italian, PRD, ["it"], "--lang", "en"))

    @staticmethod
    def png(path: Path, width: int) -> None:
        path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + width.to_bytes(4, "big") + (900).to_bytes(4, "big"))

    def test_posted_needs_approval_and_every_png(self) -> None:
        self.assertEqual(run("posted", str(self.root))[0], 1)
        self.approve()
        self.assertEqual(run("posted", str(self.root))[0], 1)
        png = self.root / "docs/wireframes/png"
        png.mkdir(parents=True)
        for i in ("A1", "A2"):
            for v in ("desktop", "phone"):
                self.png(png / f"{i}-{v}.png", 1440 if v == "desktop" else 780)   # a phone at twice the density
        self.assertEqual(run("pngs", str(self.root))[0], 0)
        self.png(png / "A1-phone.png", 1440)
        (png / "A2-phone.png").write_bytes(b"\xff\xd8\xff")
        rc, out = run("pngs", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("A1-phone.png is 1440 px wide, not 390", out)
        self.assertIn("A2-phone.png is not a PNG", out)
        run("approve", str(self.root), "--amend", "--screens", "A1", "--user-said", "ok")
        self.assertEqual(run("posted", str(self.root))[0], 0)
        w = self.meta()["wireframes"]
        self.assertEqual(w["amendments"][0]["posted_at"], w["screenshots_posted_at"])
        self.assertEqual(wf.waiting(w), [])


class Amend(Fixture):
    def test_a_later_change_is_recorded_beside_the_first_approval(self) -> None:
        self.approve("--artboards", "6")
        first = self.meta()["wireframes"]
        meta = self.meta()
        meta["wireframes"]["screenshots_posted_at"] = "2026-12-01T10:00:00Z"
        self.meta_path.write_text(json.dumps(meta))
        self.inv.write_text(INVENTORY.replace("| A2 |", "| A3 | Trips | `/trips` | all | US-3 | L |\n| A2 |"))
        rc, out = run("approve", str(self.root), "--amend", "--screens", "A3, B1", "--user-said", "ok il nuovo viaggio")
        self.assertEqual(rc, 0, out)
        w = self.meta()["wireframes"]
        for key in ("approved_at", "approval_quote", "canvas_url", "argument"):
            self.assertEqual(w[key], first[key])
        self.assertEqual((w["screens"], w["artboards"]), (3, 8))   # the two drawn for a state are still there
        self.assertIsNone(w["screenshots_posted_at"])
        change = w["amendments"][0]
        self.assertEqual((change["approval_quote"], change["screens"], change["removed"]), ("ok il nuovo viaggio", ["A3"], ["B1"]))
        run("approve", str(self.root), "--amend", "--screens", "A1", "--user-said", "va bene")
        self.assertEqual(len(self.meta()["wireframes"]["amendments"]), 2)
        self.approve("--replace")   # the whole canvas again: a new approval
        self.assertEqual(self.meta()["wireframes"]["artboards"], 8)
        self.assertNotIn("amendments", self.meta()["wireframes"])

    def test_what_amend_refuses(self) -> None:
        amend = ("approve", str(self.root), "--amend", "--user-said", "sì")
        self.assertEqual(run(*amend, "--screens", "A1")[0], 1)   # nothing approved yet
        self.approve()
        before = self.meta()
        self.assertEqual(run(*amend)[0], 1)
        self.assertEqual(run(*amend, "--screens", "A1,home")[0], 1)
        self.assertEqual(run("approve", str(self.root), "--amend", "--screens", "A1", "--user-said", " ")[0], 1)
        self.assertEqual(self.approve("--screens", "A1")[0], 1)   # not a way to approve half a canvas
        self.assertEqual(run("approve", str(self.root), "--user-said", "sì")[0], 1)
        self.assertEqual(self.meta(), before)


    def test_a_second_plain_approval_does_not_erase_the_first(self) -> None:
        self.approve("--artboards", "72")
        before = self.meta()
        rc, out = run("approve", str(self.root), "--canvas-url", "https://claude.ai/artifact/x", "--user-said", "ok le due nuove")
        self.assertEqual((rc, self.meta()), (1, before))
        self.assertIn("--amend", out)
        self.assertEqual(self.approve("--replace", "--amend", "--screens", "A1")[0], 1)
        meta = self.meta()   # a project that opted out, and then drew the canvas
        meta["wireframes"] = {"skipped": True, "reason": "x"}
        self.meta_path.write_text(json.dumps(meta))
        self.assertEqual(self.approve()[0], 0)


class Update(Fixture):
    OLD, NEW = "a" * 40, "b" * 40

    def setUp(self) -> None:
        super().setUp()
        (self.root / ".workflow/tasks.md").write_text(
            "## Epic: Auth (US-2)\n\n- [ ] **Sign-in** — the form\n\n## Epic: Home (US-1)\n\n- [ ] **Home** — the hero\n")
        (self.root / "map.json").write_text(json.dumps({"Sign-in": 12, "Home": 14}))
        self.pngs = [f"A{i}-{v}.png" for i in (1, 2) for v in ("desktop", "phone")]
        self.said: dict[int, list[dict]] = {12: [], 14: []}
        self.written: list[int] = []
        self.fail_on = 0
        for patch in (mock.patch.object(wf, "gh_api", self.api), mock.patch.object(wf.time, "sleep")):
            patch.start()
            self.addCleanup(patch.stop)

    def api(self, method: str, path: str, body: dict | None = None):
        if "/contents/" in path:
            return [{"name": n} for n in self.pngs]
        if method == "GET":
            issue, page = re.search(r"issues/(\d+)/comments\?per_page=100&page=(\d+)", path).groups()
            return self.said[int(issue)][(int(page) - 1) * 100:int(page) * 100]
        self.assertEqual(method, "PATCH")
        number = int(path.rsplit("/", 1)[1])
        if number == self.fail_on:
            raise RuntimeError("HTTP 403")
        self.written.append(number)
        next(c for cs in self.said.values() for c in cs if c["id"] == number)["body"] = body["body"]

    def say(self, issue: int, number: int, body: str, who: str = "OWNER") -> None:
        self.said[issue].append({"id": number, "body": body, "author_association": who, "html_url": f"u{number}"})

    def body(self, issue: int, ref: str, lang: str = "en") -> str:
        rc, out = run("comments", str(self.root), "--repo", "o/n", "--ref", ref, "--out", "old", "--map", "map.json", "--lang", lang)
        self.assertEqual(rc, 0, out)
        return (self.root / f"old/{issue}.md").read_text(encoding="utf-8")

    def update(self, *extra: str) -> tuple[int, dict]:
        rc, out = run("comments", str(self.root), "--repo", "o/n", "--ref", self.NEW, "--out", "c", "--map", "map.json", "--update", *extra)
        return rc, json.JSONDecoder().raw_decode(out)[0] if out.startswith("{") else {"refused": out}

    def test_its_own_comments_are_rewritten_with_or_without_the_mark(self) -> None:
        unmarked = self.body(12, self.OLD, "it").replace(wf.MARK + "\n", "")
        self.assertTrue(unmarked.startswith("**Wireframe**"))
        self.say(12, 1, "Bello!")
        self.say(12, 2, unmarked.strip().replace("\n", "\r\n"))
        self.say(14, 3, self.body(14, self.OLD))
        rc, plan = self.update()
        self.assertEqual((rc, [c["comment"] for c in plan["to_update"]], self.written), (0, [2, 3], []))   # nothing without --apply
        rc, done = self.update("--apply")
        self.assertEqual((rc, self.written, len(done["updated"])), (0, [2, 3], 2))
        self.assertIn(f"/blob/{self.NEW}/", self.said[12][1]["body"])
        self.assertTrue(self.said[12][1]["body"].startswith(wf.MARK))
        self.assertEqual(len(self.update("--apply")[1]["unchanged"]), 2)
        self.assertEqual(self.written, [2, 3])

    def test_a_comment_a_person_wrote_or_changed_is_never_touched(self) -> None:
        ours = self.body(12, self.OLD)
        for n, text in enumerate((ours + "\nThe button goes left.", ours.replace("### A2 · Sign in", "### A2 · Sign in\n\nToo dark"),
                                  "Look:\n" + ours, "> " + ours.replace("\n", "\n> "), "**Wireframes** look fine to me"), 1):
            self.said[12] = []
            self.say(12, n, text)
            rc, done = self.update("--apply")
            self.assertEqual((rc, self.written), (0, []), text)
        self.said[12] = []
        self.say(12, 7, ours + "\nThe button goes left.")
        self.say(14, 8, self.body(14, self.OLD), who="NONE")   # a stranger on a public repository
        rc, done = self.update("--apply")
        self.assertEqual([c["comment"] for c in done["left_alone"]], [7, 8])
        self.assertEqual([c["issue"] for c in done["to_post"]], ["14"])   # not 12: it would be there twice
        self.update("--apply", "--adopt", "7,8")
        self.assertEqual(self.written, [7])

    SIGNED = "\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_"

    def test_the_comments_of_a_real_project_are_known_and_never_doubled(self) -> None:
        # fitness game, 2026-12-30: translated by hand, signed by a cloud session, four with a line on top
        def theirs(issue: int) -> str:
            return (self.body(issue, self.OLD).replace(wf.MARK + "\n", "").replace(wf.COMMENT["en"]["intro"],
                    "**Schermate** — dal canvas approvato da Luca, quelle che riguardano la storia di questa issue.")
                    .replace("Inventory: ", "Elenco delle schermate: ").strip() + self.SIGNED)
        self.say(14, 1, theirs(14))
        self.say(12, 2, theirs(12))
        self.say(12, 3, "La schermata **A2** è stata ridisegnata.\n\n" + self.body(12, self.OLD, "it") + self.SIGNED)
        rc, done = self.update("--apply")
        self.assertEqual((rc, self.written, done["to_post"]), (0, [], []))
        self.assertEqual([(c["comment"], c["kind"]) for c in done["left_alone"]], [(3, "extra"), (1, "reworded")])
        self.assertEqual([c["comment"] for c in done["older"]], [2])
        done = self.update("--screens", "A2")[1]
        self.assertEqual(([c["comment"] for c in done["left_alone"]], done["other_screens"], done["to_post"]), ([3], ["14"], []))
        self.update("--apply", "--adopt", "reworded")
        self.assertEqual(self.written, [1])   # not 2: a newer one follows it
        self.assertIn(f"/blob/{self.NEW}/", self.said[14][0]["body"])
        self.assertTrue(self.said[14][0]["body"].strip().endswith(self.SIGNED))
        self.update("--apply", "--adopt", "3")
        self.assertEqual(self.written, [1, 3])

    def test_a_signed_comment_of_the_script_is_its_own(self) -> None:
        self.say(12, 1, self.body(12, self.OLD).strip() + self.SIGNED)
        self.say(14, 2, "Here: ![A1 desktop](https://github.com/user-attachments/assets/x)")   # some other hand, same screen
        done = self.update("--apply")[1]
        self.assertEqual((self.written, done["to_post"], done["left_alone"][0]["kind"]), ([1], [], "extra"))
        self.assertEqual(len(self.update()[1]["unchanged"]), 1)

    def test_a_second_round_of_new_comments_is_refused(self) -> None:
        self.meta_path.write_text(json.dumps({"tracker": {"provider": "github"}, "wireframes": {"screenshots_posted_at": "2026-12-30T15:57:43Z"}}))
        rc, out = run("comments", str(self.root), "--repo", "o/n", "--ref", self.NEW, "--out", "c")
        self.assertEqual(rc, 1)
        self.assertIn("--update", out)

    def test_the_newest_of_two_is_rewritten_and_every_page_is_read(self) -> None:
        self.say(12, 1, self.body(12, self.OLD))
        for n in range(100, 220):
            self.say(12, n, "talk")
        self.say(12, 2, self.body(12, "c" * 40))
        done = self.update("--apply")[1]
        self.assertEqual((self.written, [c["comment"] for c in done["older"]]), ([2], [1]))

    def test_it_stops_before_writing_when_an_image_or_the_ref_is_wrong(self) -> None:
        self.say(12, 1, self.body(12, self.OLD))
        self.pngs.remove("A2-phone.png")
        self.assertIn("A2-phone.png", self.update("--apply")[1]["refused"])
        self.assertEqual(run("comments", str(self.root), "--repo", "o/n", "--ref", "main", "--out", "c", "--map", "map.json", "--update")[0], 1)
        self.assertEqual(run("comments", str(self.root), "--repo", "o/n", "--ref", self.NEW, "--out", "c", "--map", "map.json", "--apply")[0], 1)
        self.assertEqual(self.written, [])

    def test_only_the_comments_with_a_changed_screen_are_rewritten(self) -> None:
        self.approve()
        self.say(12, 1, self.body(12, self.OLD))
        self.say(14, 2, self.body(14, self.OLD))
        self.assertEqual(self.update("--changed", "--apply")[0], 1)   # nothing changed yet
        self.assertEqual(self.update("--screens", "Z9", "--apply")[0], 1)
        run("approve", str(self.root), "--amend", "--screens", "A2", "--user-said", "ok")
        done = self.update("--changed", "--apply")[1]
        self.assertEqual((self.written, done["other_screens"]), ([1], ["14"]))
        self.said[14] = []
        plan = self.update("--changed")[1]
        self.assertEqual((plan["to_post"], plan["other_screens_without_a_comment"]), ([], ["14"]))   # said, not proposed
        self.say(14, 3, self.body(14, self.OLD).replace("### A1 · Home", "### B7 · Old home"))
        run("approve", str(self.root), "--amend", "--screens", "B7", "--user-said", "via la B7")
        self.update("--changed", "--apply")   # a screen removed is only in the old comment
        self.assertEqual(self.written, [1, 3])
        rc, out = run("comments", str(self.root), "--repo", "o/n", "--ref", self.NEW, "--out", "c", "--map", "map.json", "--screens", "A1")
        self.assertEqual([c["issue"] for c in json.loads(out)["comments"]], ["14"])   # Linear and Jira: the bodies to edit

    def test_a_failure_halfway_says_so_and_the_same_command_goes_on(self) -> None:
        self.say(12, 1, self.body(12, self.OLD))
        self.say(14, 2, self.body(14, self.OLD))
        self.fail_on = 2
        rc, done = self.update("--apply")
        self.assertEqual((rc, [c["comment"] for c in done["updated"]]), (1, [1]))
        self.fail_on = 0
        self.assertEqual(self.update("--apply")[0], 0)
        self.assertEqual(self.written, [1, 2])

    def test_linear_and_issues_without_a_number_are_refused(self) -> None:
        for provider in ("linear", "github"):
            self.meta_path.write_text(json.dumps({"tracker": {"provider": provider}}))
            rc, out = run("comments", str(self.root), "--repo", "o/n", "--ref", self.NEW, "--out", "c", "--update")
            self.assertEqual(rc, 1)
            self.assertIn("connector" if provider == "linear" else "no issue number", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
