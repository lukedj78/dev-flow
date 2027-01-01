"""Tests for board_check.py, board_check_gate.py and the door in update_meta.py. Temp directories only.

    cd dev-flow/scripts && python3 -m unittest test_board_check -v
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board_check as bc  # noqa: E402
import board_check_gate as gate  # noqa: E402

try:
    from PIL import Image
except ImportError:  # visual_diff.py needs Pillow; the route tests do not
    Image = None

INVENTORY = """# inventory

| ID | Screen | Route | Roles | Release | Stories | Features | States |
|---|---|---|---|---|---|---|---|
| C1 | Dashboard | `/app` | owner | R1 | US-1 | — | L |
| D1 | Quotes | `/app/quotes` | sales | R1 | US-2 | — | E |
| D2 | Quote detail | `/app/quotes/[id]` | sales | R1 | US-2 | — | — |
| D9 | Not built yet | `/app/reports` | sales | R2 | — | — | — |
"""


def quiet(fn, argv):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(argv)


def png(path: Path, colour: tuple[int, int, int], size=(40, 30)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, colour).save(path)
    return path


class Project(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        r = self.root
        (r / ".workflow").mkdir()
        (r / "docs/wireframes").mkdir(parents=True)
        (r / "docs/wireframes/screen-inventory.md").write_text(INVENTORY)
        (r / "apps/web").mkdir(parents=True)
        (r / "apps/web/package.json").write_text("{}")
        for route in ("app/[locale]/(app)/app", "app/[locale]/(app)/app/quotes", "app/[locale]/(app)/app/quotes/[id]"):
            (r / "apps/web" / route).mkdir(parents=True, exist_ok=True)
            (r / "apps/web" / route / "page.tsx").write_text("export default function P() { return null }\n")
        self.meta = {"phase": "scaffolded", "stack": {"framework": "monorepo", "monorepo": {"web": {"ui": "shadcn"}}},
                     "wireframes": {"approved_by_user": True, "inventory": "docs/wireframes/screen-inventory.md"}}
        (r / ".workflow/meta.json").write_text(json.dumps(self.meta))

    def tearDown(self) -> None:
        self._tmp.cleanup()


class Routes(Project):
    def test_groups_locale_and_params_are_matched(self) -> None:
        routes = bc.app_routes(self.root)
        self.assertEqual(set(routes), {"/app", "/app/quotes", "/app/quotes/*"})
        self.assertEqual(bc.norm_route("/invite/[token]"), bc.norm_route("/invite/:id"))

    def test_built_screens_without_a_check_fail_and_unbuilt_ones_are_ignored(self) -> None:
        r = bc.report(self.root)
        self.assertEqual([i["id"] for i in r["built"]], ["C1", "D1", "D2"])
        self.assertEqual(len(r["failing"]), 3)
        self.assertFalse(gate.verify(self.root, self.meta)[0])

    def test_waiver_needs_the_users_words(self) -> None:
        self.assertEqual(quiet(bc.main, ["waive", str(self.root), "--screen", "C1", "--reason", "x", "--user-said", " "]), 1)
        for sid in ("C1", "D1", "D2"):
            quiet(bc.main, ["waive", str(self.root), "--screen", sid, "--reason", "spike", "--user-said", "ok per ora"])
        self.assertTrue(gate.verify(self.root, self.meta)[0])

    def test_a_comparison_is_postponed_by_the_user_and_comes_back(self) -> None:
        """2026-12-31, fitness game: the user wanted it before Sprint 3, and it was shown as not done."""
        put = lambda *a, until="2099-01-18", said="confrontiamo prima dello Sprint 3": quiet(bc.main, [
            "postpone", str(self.root), "--screens", "C1,D1,D2", "--until", until, "--why", "prima dello Sprint 3", "--user-said", said, *a])
        for bad in (dict(until="Sprint 3"), dict(until="2020-01-01"), dict(said="ok"), dict(said=" ")):
            self.assertEqual(put(**bad), 1, bad)
        self.assertEqual(quiet(bc.main, ["postpone", str(self.root), "--screens", "D9", "--until", "2099-01-18", "--why", "x", "--user-said", "più avanti"]), 1)
        self.assertFalse(gate.verify(self.root, self.meta)[0])                 # a refusal writes nothing
        self.assertEqual(put("--asked", "Confrontiamo prima dello Sprint 3?", said="ok"), 0)
        ok, why = gate.verify(self.root, self.meta)
        self.assertTrue(ok)
        self.assertIn("0 built screens match", why)                            # never counted as done
        self.assertIn("C1 /app — postponed by the user to 2099-01-18 (prima dello Sprint 3)", why)
        shown = subprocess.run([sys.executable, str(HERE / "show_state.py"), str(self.root)], capture_output=True, text=True).stdout
        self.assertIn("comparisons the user postponed", shown)
        with mock.patch.object(bc, "today", return_value="2099-01-18"):
            ok, why = gate.verify(self.root, self.meta)
        self.assertFalse(ok)
        self.assertIn("that day has come", why)

    def test_a_placeholder_is_not_a_built_screen_until_it_changes(self) -> None:
        """2026-12-31, fitness game: a placeholder on `/` made two screens of the inventory count as built, and the user was asked about them."""
        self.meta["tracker"] = {"provider": "github", "project": {"repo": "o/r"}}
        (self.root / ".workflow/meta.json").write_text(json.dumps(self.meta))
        app = self.root / "apps/web/app/[locale]/(app)"
        page, part = app / "app/page.tsx", app / "_components/home.tsx"
        put = lambda *ids, issue="17": quiet(bc.main, ["unbuilt", str(self.root), "--screens", ",".join(ids), "--issue", issue])  # noqa: E731
        built = lambda: [i["id"] for i in bc.report(self.root)["built"]]  # noqa: E731
        part.parent.mkdir()
        part.write_text("export function Home() { return null }\n")
        with mock.patch.object(bc, "issue_state", return_value="open"):
            self.assertEqual(put("C1"), 1)                                     # the page does not say so
            page.write_text("// placeholder until #17\nimport { Home } from '../_components/home'\nexport default Home\n")
            part.write_text("export function Home() { const [a] = useState(1); return <form /> }\n")
            self.assertEqual(put("C1"), 1)                                     # it works already
            part.write_text("export function Home() { return null }\n")
            self.assertEqual((put("C1", "D9"), put("C1", issue="soon")), (1, 1))   # D9 has no page: nothing to say
            self.assertEqual(put("C1"), 0)
            self.assertEqual(built(), ["D1", "D2"])
            with mock.patch.object(bc, "screen_status", return_value=(True, "matches its board")):
                ok, why = gate.verify(self.root, self.meta)
            self.assertTrue(ok)
            self.assertIn("2 built screens match their boards\n⬚ C1 /app — not built: a placeholder, #17 builds it", why)
            part.write_text("export function Home() { return <h1>Built</h1> }\n")   # the page file is the same, what it shows is not
            self.assertEqual(built(), ["C1", "D1", "D2"])
            self.assertIn("its page changed", bc.report(self.root)["failing"][0]["why"])
            self.assertEqual(put("C1"), 0)                                     # still a placeholder
        for state, still in ((None, True), ("closed", False)):
            with mock.patch.object(bc, "issue_state", return_value=state):
                self.assertEqual("C1" not in built(), still, state)
                self.assertEqual(put("C1"), 1)                                 # closed, or nobody can tell
        with mock.patch.object(bc, "issue_state", return_value="open"), mock.patch.object(bc, "compared", return_value=(True, "matches its board")):
            data = bc.load_checks(self.root)
            data["boards"] = {"C1": {}, "D1": {"desktop": "x"}}
            bc.save_checks(self.root, data)
            self.assertEqual(put("D1"), 1)                                     # measured once: it was built

    def test_a_placeholder_may_wear_the_apps_header(self) -> None:
        """2027-01-01, fitness game: the header keeps the state of its language menu, and the placeholders had to lose it."""
        app = self.root / "apps/web/app/[locale]/(app)"
        page, header = app / "app/page.tsx", app / "_components/header.tsx"
        header.parent.mkdir()
        header.write_text("export function Header() { const [open] = useState(false); return <select /> }\n")
        page.write_text("// placeholder\nimport { Header } from '../_components/header'\nexport default Header\n")
        routes = bc.app_routes(self.root)
        mine = str(page.relative_to(self.root))
        self.assertEqual([f.name for f in bc.works(self.root, mine, routes)], ["header.tsx"])   # nobody else shows it: it is this screen's
        other = next(self.root / p for p in routes.values() if p != mine)
        up = "../" * (len(other.relative_to(app).parts) - 1) if other.is_relative_to(app) else None
        self.assertIsNotNone(up)
        other.write_text(f"import {{ Header }} from '{up or './'}_components/header'\nexport default Header\n")
        self.assertEqual(bc.works(self.root, mine, routes), [])
        header.write_text("export function Header() { return <form /> }\n")
        self.assertEqual([f.name for f in bc.works(self.root, mine, routes)], ["header.tsx"])

    def test_two_screens_of_one_route_are_built_one_at_a_time(self) -> None:
        inventory = self.root / "docs/wireframes/screen-inventory.md"
        inventory.write_text(inventory.read_text() + "| E1 | Dashboard, later | `/app` | owner | R2 | — | — | — |\n")
        data = {"screens": {"C1": {"desktop": {}}, "E1": {"unbuilt": {"issue": "26", "page": "apps/web/app/[locale]/(app)/app/page.tsx", "seal": "old"}}}}
        bc.save_checks(self.root, data)
        for c1, state, held in ((True, "open", True), (True, None, True), (False, "open", False), (True, "closed", False)):
            with mock.patch.object(bc, "issue_state", return_value=state), \
                    mock.patch.object(bc, "compared", side_effect=lambda root, sid, entry: (sid == "C1" and c1, "no check")):
                self.assertEqual([i["id"] for i in bc.report(self.root)["unbuilt"]], ["E1"] if held else [], (c1, state))

    def test_not_applicable_without_approved_wireframes(self) -> None:
        self.assertTrue(gate.verify(self.root, {**self.meta, "wireframes": {"skipped": True, "reason": "x"}})[0])


@unittest.skipIf(Image is None, "Pillow not installed")
class Record(Project):
    def boards(self, sid: str, colour=(255, 255, 255)) -> None:
        for v in ("desktop", "phone"):
            png(self.root / bc.PNG_DIR / f"{sid}-{v}.png", colour)

    def record(self, sid: str, colour) -> int:
        d = png(self.root / "shots" / f"{sid}-d.png", colour)
        p = png(self.root / "shots" / f"{sid}-p.png", colour)
        return quiet(bc.main, ["record", str(self.root), "--screen", sid, "--desktop", str(d), "--phone", str(p)])

    def test_a_matching_render_passes_and_a_different_one_does_not(self) -> None:
        for sid in ("C1", "D1", "D2"):
            self.boards(sid)
        self.assertEqual(self.record("C1", (255, 255, 255)), 0)
        self.assertEqual(self.record("D1", (255, 255, 255)), 0)
        self.assertEqual(self.record("D2", (0, 0, 0)), 1)
        r = bc.report(self.root)
        self.assertEqual([i["id"] for i in r["failing"]], ["D2"])
        self.assertIn("differs from the board", r["failing"][0]["why"])

    def test_a_board_changed_after_the_check_makes_it_stale(self) -> None:
        self.boards("C1")
        self.assertEqual(self.record("C1", (255, 255, 255)), 0)
        self.boards("C1", (250, 0, 0))
        status = bc.screen_status(self.root, "C1", bc.load_checks(self.root)["screens"]["C1"])
        self.assertEqual(status, (False, "desktop board changed after the check — re-run it"))

    ASK = ("--change", "voce Sconti nel menu", "--asked", "Il menu ha la voce nuova: queste pagine diventano il riferimento?", "--option", "accept=Sì",
           "--option", "fix=No, correggi", "--user-said", "sì, vanno bene")

    def accept(self, screens: str, *ask: str) -> int:
        folder = self.root / "seen"
        folder.mkdir(exist_ok=True)
        for f in (self.root / "shots").glob("*.png"):
            (folder / f.name.replace("-d.", "-desktop.").replace("-p.", "-phone.")).write_bytes(f.read_bytes())
        return quiet(bc.main, ["accept", str(self.root), "--screens", screens, "--renders", str(folder), *(ask or self.ASK)])

    def test_a_decided_change_moves_the_boards_of_all_its_pages(self) -> None:
        for sid in ("C1", "D1"):
            self.boards(sid)
            self.assertEqual(self.record(sid, (0, 0, 0)), 1)
        self.assertEqual(self.accept("C1,D1"), 0)
        self.assertEqual([i["id"] for i in bc.report(self.root)["failing"]], ["D2"])
        self.assertEqual(self.record("C1", (0, 0, 0)), 0)
        self.assertEqual(self.record("C1", (255, 255, 255)), 1)
        kept = bc.load_checks(self.root)["accepted"][0]
        self.assertEqual((kept["change"], kept["screens"]["D1"]["phone"]), ("voce Sconti nel menu", 100.0))

    def test_accept_is_all_or_nothing_and_needs_the_question_and_a_measure(self) -> None:
        for sid in ("C1", "D1"):
            self.boards(sid)
        self.record("C1", (0, 0, 0))
        png(self.root / "shots/D1-d.png", (0, 0, 0)), png(self.root / "shots/D1-p.png", (0, 0, 0))
        before = (self.root / bc.PNG_DIR / "C1-desktop.png").read_bytes()
        self.assertEqual(self.accept("C1,D1"), 1)   # D1 was never measured
        self.assertEqual(self.accept("C1", *self.ASK[:6], *self.ASK[8:]), 1)   # one option is not a question
        self.assertEqual((self.root / bc.PNG_DIR / "C1-desktop.png").read_bytes(), before)

    def test_an_agent_cannot_move_the_board_alone(self) -> None:
        self.boards("C1")
        self.record("C1", (0, 0, 0))
        self.boards("C1", (0, 0, 0))   # its own render over the board
        self.assertEqual(self.record("C1", (0, 0, 0)), 1)
        self.assertEqual(self.accept("C1"), 1)
        quiet(bc.main, ["waive", str(self.root), "--screen", "C1", "--reason", "x", "--user-said", "per ora"])
        self.assertEqual(self.record("C1", (0, 0, 0)), 1)
        self.meta["wireframes"]["amendments"] = [{"approved_at": "2099-01-01T00:00:00Z", "screens": ["C1"]}]
        (self.root / ".workflow/meta.json").write_text(json.dumps(self.meta))
        self.assertEqual(self.record("C1", (0, 0, 0)), 0)

    def test_a_looser_limit_is_refused(self) -> None:
        self.boards("C1")
        shot = str(png(self.root / "shots/x.png", (0, 0, 0)))
        self.assertEqual(quiet(bc.main, ["record", str(self.root), "--screen", "C1", "--desktop", shot, "--phone", shot, "--threshold", "100"]), 1)
        self.assertNotIn("C1", bc.load_checks(self.root)["screens"])

    def test_no_board_no_record(self) -> None:
        self.assertEqual(self.record("C1", (255, 255, 255)), 1)

    def test_the_door_refuses_page_generated_until_every_built_screen_matches(self) -> None:
        meta = {**self.meta, "stack": {**self.meta["stack"], "data_residency": "none", "registry_intake": "none",
                                       "design_lint": "none", "primitives_guard": "none"},
                "stack_config": {"design_lint_reason": "t", "handmade_ui_check_reason": "t", "registry_intake_reason": "t",
                                 "primitives_guard_reason": "t",
                                 "ui_decision": {"ui": "shadcn", "registry": None, "offered": ["shadcn", "mui"],
                                                 "user_said": "t"}}}
        (self.root / ".workflow/meta.json").write_text(json.dumps(meta))

        def set_phase() -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(HERE / "update_meta.py"), str(self.root), "set-phase",
                                   "page_generated"], capture_output=True, text=True, check=False)

        r = set_phase()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("page = board", r.stderr)
        for sid in ("C1", "D1", "D2"):
            self.boards(sid)
            self.record(sid, (255, 255, 255))
        r = set_phase()
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
