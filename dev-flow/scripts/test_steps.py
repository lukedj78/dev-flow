"""steps.py and its doors: a step is done when its result is there, or skipped by the user who was asked.

    cd dev-flow/scripts && python3 -m unittest test_steps -v
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.path.insert(0, str(HERE))
import steps  # noqa: E402

LOOKED = """## Where I looked
| Where | Looked for | Found | Link |
|---|---|---|---|
| house | tender | nothing | |
| tools | tender | nothing | |
| claude | tender | nothing | |
| github | tender app | two old ones | https://github.com/search?q=tender |
| reddit | tender app | three threads | https://www.reddit.com/r/x/1 |
| hacker-news | tender | nothing | https://hn.algolia.com/?q=tender |
| web | tender software | five products | https://example.com |
"""
MARKET = LOOKED + """
## Competitors
| Name | What it does | Price | What is missing | Link |
|---|---|---|---|---|
| A | alerts | 10 € | no export | https://a.example |
| B | alerts | 20 € | slow | https://b.example |
| C | alerts | free | no phone | https://c.example |

## Complaints
| What their users complain about | Product | Link |
|---|---|---|
| too slow | A | https://www.reddit.com/r/x/1 |
| too dear | B | https://www.reddit.com/r/x/2 |
| no export | C | https://example.com/review |
"""
SCREENS = """| ID | Screen | Route | Roles | Stories | States |
|---|---|---|---|---|---|
| A1 | Home | / | user | US-1 | — |
| A2 | Detail | /x | user | US-1 | — |
"""


class Steps(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.py("init_workflow.py", self.root)
        self.path = self.root / ".workflow/meta.json"

    def py(self, script: str, *a) -> subprocess.CompletedProcess:
        path = SKILLS / script if "/" in script else HERE / script
        return subprocess.run([sys.executable, str(path), *map(str, a)], capture_output=True, text=True)

    def meta(self) -> dict:
        return json.loads(self.path.read_text())

    def change(self, edit) -> None:
        meta = self.meta()
        edit(meta)
        self.path.write_text(json.dumps(meta))

    def write(self, name: str, text: str) -> None:
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text)

    def choose(self, choice: str, answer: str, *others: str) -> subprocess.CompletedProcess:
        shown = [x for k in (answer, *others) for x in ("--option", f"{k}=opzione {k}")] if others else []
        return self.py("choices.py", "record", self.root, "--choice", choice, "--answer", answer, "--asked", "Domanda?", *shown, "--user-said", "la prima")

    def skip(self, step: str, *a) -> subprocess.CompletedProcess:
        a = a or ("--asked", "Lo saltiamo?", "--option", "do=Lo facciamo", "--option", "skip=Lo saltiamo", "--user-said", "saltiamolo")
        return self.py("steps.py", "skip", self.root, "--step", step, "--why", "prova", *a)

    def phase(self, name: str, skill: str = "x") -> subprocess.CompletedProcess:
        return self.py("update_meta.py", self.root, "set-phase", name, "--skill", skill)

    def verdict(self, *a) -> subprocess.CompletedProcess:
        return self.py("inventory.py", "record", self.root, *(a or ("--verdict", "build")))

    def test_the_market_question_comes_before_the_prd(self) -> None:
        self.assertIn("market: nobody asked", self.phase("prd_drafted").stderr + self.py("steps.py", "ready", self.root, "--for", "prd").stdout)
        self.assertIn("✗ market", self.py("show_state.py", self.root).stdout)      # seen at the beginning, not at the door
        self.write(steps.REPORT, LOOKED)
        self.assertEqual(self.verdict().returncode, 0)
        r = self.phase("prd_drafted")
        self.assertEqual((r.returncode, "nobody asked the user how much of the market" in r.stderr), (1, True))
        self.assertEqual(self.choose("market-check", "full", "quick", "none").returncode, 0)
        self.assertIn("founder-intelligence is not under way", self.phase("prd_drafted").stderr)
        self.assertEqual(self.choose("market-check", "none", "full", "quick").returncode, 0)
        r = self.phase("prd_drafted")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_shallow_search_stops_until_the_user_says_it_is_enough(self) -> None:
        """2026-12-31: a few competitors, no prices, no complaints, Reddit and Hacker News not covered, marked done."""
        self.choose("market-check", "quick", "full", "none")
        self.assertEqual(self.verdict("--verdict", "build", "--searched", "web", "github").returncode, 1)   # words are not a report
        self.assertEqual(self.py("inventory.py", "report", self.root).returncode, 1)
        self.assertIn("covers no place yet", self.verdict().stderr)
        self.write(steps.REPORT, LOOKED.replace("| three threads | https://www.reddit.com/r/x/1 |", "| not covered: blocked here | |"))
        self.assertIn("reddit: not covered (blocked here)", self.verdict().stdout)
        r = self.phase("prd_drafted")
        for text in ("reddit: not covered", "competitors: 0 of 3", "complaints: 0 of 3"):
            self.assertIn(text, r.stderr)
        self.assertEqual(self.skip("gaps").returncode, 0)
        self.assertEqual(self.phase("prd_drafted").returncode, 0)
        self.assertIn("reddit: not covered", self.py("choices.py", "recap", self.root).stdout)

    def test_a_gap_found_later_is_asked_again(self) -> None:
        self.choose("market-check", "none", "full", "quick")
        self.write(steps.REPORT, LOOKED.replace("https://hn.algolia.com/?q=tender", ""))
        self.verdict()
        self.skip("gaps")
        self.assertIsNone(steps.research(self.root, self.meta(), ""))
        self.write(steps.REPORT, LOOKED.replace("https://hn.algolia.com/?q=tender", "").replace("https://example.com", ""))
        self.assertIn("web: no link", steps.research(self.root, self.meta(), ""))

    def test_what_counts_as_covered(self) -> None:
        self.assertEqual(steps.gaps(MARKET, True), [])
        self.assertEqual(len(steps.gaps(steps.TEMPLATE + steps.MARKET, True)), 9)
        self.assertIn("github: no link to what was read", steps.gaps(LOOKED.replace("github.com/search", "example.com/search"), False))
        self.assertIn("competitors: 2 of 3 ", "".join(steps.gaps(MARKET.replace("20 €", "?"), True)))
        self.assertIn("competitors: 2 of 3 ", "".join(steps.gaps(MARKET.replace("https://b.example", "https://a.example"), True)))

    def test_only_the_user_skips(self) -> None:
        self.choose("market-check", "none", "full", "quick")
        self.assertEqual(self.verdict("--verdict", "skipped", "--reason", "it is simple").returncode, 1)
        self.assertEqual(self.py("wireframe-canvas/scripts/wireframes.py", "skip", self.root, "--reason", "simple").returncode, 1)
        self.assertEqual(self.py("eve_integrations.py", "skip", self.root, "--reason", "simple").returncode, 1)
        self.assertEqual(self.skip("research", "--user-said", "ok").returncode, 1)                 # no question
        self.assertEqual(self.skip("research", "--asked", "Salto?", "--option", "skip=Sì", "--user-said", "ok").returncode, 1)   # told, not asked
        self.assertEqual(self.skip("research", "--assumed", "nobody there").returncode, 1)         # the user has answered: they are there
        self.change(lambda m: m.update(inventory={"verdict": "skipped", "reason": "by hand"}))
        self.assertIn("the agent skipped it", self.phase("prd_drafted").stderr)
        self.assertEqual(self.skip("research").returncode, 0)
        self.assertEqual(self.phase("prd_drafted").returncode, 0)

    def test_an_autonomous_run_goes_on_and_says_so(self) -> None:
        r = self.py("choices.py", "record", self.root, "--choice", "market-check", "--answer", "none", "--assumed", "from the brief")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.skip("research", "--assumed", "nobody there").returncode, 0)
        self.assertEqual(self.phase("prd_drafted").returncode, 0)
        self.assertIn("nobody was asked: nobody there", self.py("choices.py", "recap", self.root).stdout)

    def design(self, start: str) -> str:
        self.change(lambda m: m.update(phase="tasks_split", meta_digest=None) or m.pop("meta_digest"))
        self.change(lambda m: m["stack"].update(framework="next", ui="shadcn"))
        if start:
            self.assertEqual(self.choose("look-from", start, "own-file", "preset").returncode, 0)
        return self.phase("design_extracted").stderr

    def test_the_look_starts_from_what_the_user_chose(self) -> None:
        self.write(".workflow/DESIGN.md", "x")
        self.assertIn("nobody asked the user what the style starts from", self.design(""))
        self.assertIn("image-to-design-md has not run", self.design("images"))
        self.assertEqual(self.phase("design_extracted", "image-to-design-md").returncode, 0)

    def test_the_look_from_a_site_or_by_hand(self) -> None:
        self.write(".workflow/DESIGN.md", "x")
        self.design("site")
        self.assertIn("design-source.md", self.phase("design_extracted", "url-to-design-md").stderr)
        self.assertIn("written by hand", self.design("described"))
        self.assertEqual(self.choose("other: visual style", "calda e sobria").returncode, 0)
        self.assertEqual(self.phase("design_extracted").returncode, 0)

    def drawn(self) -> None:
        self.write("docs/wireframes/screen-inventory.md", SCREENS)
        self.write(".workflow/DESIGN.md", "x")
        self.design("own-file")
        self.change(lambda m: m.update(wireframes={"canvas_url": "u", "inventory": "docs/wireframes/screen-inventory.md", "screens": 2, "artboards": 4,
                                                   "approved_at": "2026-12-31T10:00:00Z", "approved_by_user": True}))

    def test_what_the_wireframes_found_goes_back_into_the_tasks(self) -> None:
        self.write(".workflow/tasks.md", "## Epic: Uno\n\n- [ ] **Home** — testo\n  - Screens: A1, B9\n- [ ] ~~**Detail** — testo~~ cut\n  - Screens: A2\n")
        self.drawn()
        (self.root / ".workflow/tasks.md").rename(self.root / "t")
        self.assertIn("no .workflow/tasks.md", self.py("steps.py", "ready", self.root, "--for", "code").stdout)
        (self.root / "t").rename(self.root / ".workflow/tasks.md")
        r = self.py("steps.py", "ready", self.root, "--for", "code")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no task builds A2", r.stdout)
        self.assertIn("not drawn: B9", r.stdout)
        self.assertIn("no task builds A2", self.phase("scaffolded").stderr)
        self.write(".workflow/tasks.md", "- [ ] **Home** — testo\n  - Screens: A1, A2\n")
        self.assertEqual(self.py("steps.py", "ready", self.root, "--for", "code").returncode, 0)

    def test_the_sprints_wait_for_the_drawings(self) -> None:
        self.write(".workflow/tasks.md", "- [ ] **Home** — testo\n  - Screens: A1, A2\n")
        self.change(lambda m: m.update(phase="tasks_split", tracker={"provider": "github"}))
        sync = lambda: self.py("scrum/scripts/github_sync.py", self.root, "--repo", "o/r")  # noqa: E731
        r = sync()
        self.assertEqual(r.returncode, 2)
        self.assertIn("the sprints come after the design and the wireframes", r.stderr)
        ready = lambda: self.py("steps.py", "ready", self.root, "--for", "sprints").returncode  # noqa: E731 — what github_sync.py asks
        self.assertEqual(ready(), 1)
        self.skip("order")
        self.assertEqual(ready(), 0)
        self.change(lambda m: m["stack_config"].update(steps={}))
        self.assertEqual(ready(), 1)
        self.change(lambda m: m["tracker"].update(issue_map={"0123456789ab": 1}))    # already on the board: a new task goes up as always
        self.assertEqual(ready(), 0)
        self.change(lambda m: m["tracker"].pop("issue_map"))
        self.change(lambda m: m.update(phase="page_generated"))                      # there is code
        self.assertEqual(ready(), 0)
        self.drawn()
        self.assertEqual(ready(), 0)

    def test_the_tour_of_eve_is_a_question(self) -> None:
        self.change(lambda m: m["stack"].update(framework="agent", agent="eve"))
        rec = lambda *a: self.py("eve_integrations.py", "record", self.root, "--list", "docs/e.md", "--chosen", "memory/file", "--user-said", "quella", *a)  # noqa: E731
        ask = ("--asked", "Quali?", "--option", "memory/file=Memoria", "--option", "none=Nessuna")
        self.write("docs/e.md", "memory/file")
        self.assertIn("official catalogue", rec(*ask).stderr)
        self.write("docs/e.md", "[memory/file](https://eve.dev/integrations/file)")
        self.assertIn("--asked is missing", rec().stderr)
        self.assertEqual(rec(*ask).returncode, 0)
        self.assertEqual(self.py("steps.py", "ready", self.root, "--for", "code").returncode, 0)
        self.assertNotIn("✗ look", self.py("steps.py", "list", self.root).stdout)     # an agent alone has no screens

    def test_an_older_project_is_told_and_never_stopped(self) -> None:
        self.change(lambda m: m["stack_config"].pop("steps"))
        self.change(lambda m: m.update(phase="prd_drafted", inventory={"verdict": "build", "searched": ["web"]}))
        out = self.py("show_state.py", self.root).stdout
        self.assertIn("Steps: this project began before", out)
        self.assertNotIn("market-check:", self.py("choices.py", "list", self.root).stdout)
        self.assertEqual(self.phase("design_extracted").returncode, 0)
        self.assertEqual(self.py("steps.py", "ready", self.root, "--for", "sprints").returncode, 0)

    def test_an_app_already_built_is_not_asked_its_design_back(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "app").mkdir()
            (Path(d) / "app/page.tsx").write_text("x")
            self.py("init_workflow.py", d)
            self.assertNotIn("steps", json.loads((Path(d) / ".workflow/meta.json").read_text())["stack_config"])

    def test_the_founder_path_has_its_own_research(self) -> None:
        self.change(lambda m: m.update(founder={"mode": "new", "decision": "pending"}, inventory={"verdict": "build", "searched": ["web"]}))
        self.assertEqual(steps.problems(self.root, self.meta(), "prd"), [])
        self.change(lambda m: m["founder"].update(decision="bypassed", reason="x"))
        self.assertEqual(len(steps.problems(self.root, self.meta(), "prd")), 2)


if __name__ == "__main__":
    unittest.main()
