"""Tests for ui_library.py, ui_library_gate.py and the door in update_meta.py. Temp directories only.

    cd dev-flow/scripts && python3 -m unittest test_ui_library_gate -v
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ui_library  # noqa: E402
import ui_library_gate as gate  # noqa: E402

DECIDED = {"ui": "shadcn", "registry": None, "offered": ["shadcn", "ui-sdk"], "user_said": "shadcn, va bene"}
REGISTRY = {"namespace": "@ui-agent", "url": "https://ui-agent-lab.vercel.app/r/{name}.json",
            "ui_sdk_version": "0.1.0-beta.17"}


def quiet(fn, argv):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(argv)


class Verify(unittest.TestCase):
    root = Path("/nonexistent")

    def ok(self, stack: dict, decision: dict | None = None, wireframes: dict | None = None) -> bool:
        meta: dict = {"stack": stack}
        if decision is not None:
            meta["stack_config"] = {"ui_decision": decision}
        if wireframes is not None:
            meta["wireframes"] = wireframes
        return gate.verify(self.root, meta)[0]

    def test_cpq_platform_a_default_nobody_chose_is_refused(self) -> None:
        # the measured case: prd-from-idea wrote "shadcn" and listed it among no assumptions
        self.assertFalse(self.ok({"framework": "monorepo", "ui": "shadcn",
                                  "monorepo": {"web": {"framework": "next", "ui": "shadcn"}}}))
        ok, why = gate.verify(self.root, {"stack": {"framework": "next", "ui": "shadcn"}})
        self.assertIn("a default is not a choice", why)

    def test_a_recorded_choice_passes(self) -> None:
        self.assertTrue(self.ok({"framework": "next", "ui": "shadcn"}, DECIDED))

    def test_the_users_words_and_a_real_question_are_required(self) -> None:
        self.assertFalse(self.ok({"framework": "next", "ui": "shadcn"}, {**DECIDED, "user_said": " "}))
        self.assertFalse(self.ok({"framework": "next", "ui": "shadcn"}, {**DECIDED, "offered": ["shadcn"]}))

    def test_a_stack_changed_after_the_choice_is_refused(self) -> None:
        self.assertFalse(self.ok({"framework": "next", "ui": "mui"}, DECIDED))
        self.assertFalse(self.ok({"framework": "next", "ui": "ui-sdk", "ui_registry": REGISTRY},
                                 {**DECIDED, "ui": "ui-sdk"}))  # registry chosen: none; stack: @ui-agent

    def test_wireframes_drawn_on_another_library_are_refused(self) -> None:
        drawn = {"approved_by_user": True, "ui_library": {"ui": "ui-sdk", "registry": "@ui-agent"}}
        self.assertFalse(self.ok({"framework": "next", "ui": "shadcn"}, DECIDED, drawn))
        self.assertTrue(self.ok({"framework": "next", "ui": "ui-sdk", "ui_registry": REGISTRY},
                                {**DECIDED, "ui": "ui-sdk", "registry": "@ui-agent"}, drawn))

    def test_mobile_and_agent_only_have_no_web_library(self) -> None:
        self.assertTrue(self.ok({"framework": "expo-rn", "ui": "nativewind"}))
        self.assertTrue(self.ok({"framework": "agent"}))


class Decide(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".workflow").mkdir()
        self.write({"phase": "design_extracted", "stack": {"framework": "monorepo", "ui": "shadcn",
                                                           "monorepo": {"web": {"framework": "next", "ui": "shadcn"}}}})

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, meta: dict) -> None:
        (self.root / ".workflow/meta.json").write_text(json.dumps(meta))

    def meta(self) -> dict:
        return json.loads((self.root / ".workflow/meta.json").read_text())

    def decide(self, *extra: str) -> int:
        extra = extra if "--asked" in extra else ("--asked", "Quale libreria di componenti?", *extra)
        return quiet(ui_library.main, ["decide", str(self.root), *extra])

    def test_a_registry_choice_writes_stack_and_decision_together(self) -> None:
        rc = self.decide("--ui", "ui-sdk", "--offered", "shadcn,base-ui,mui,coss,ui-sdk",
                         "--user-said", "ui-agent, quella delle tavole", "--registry-namespace", "@ui-agent",
                         "--registry-url", REGISTRY["url"], "--ui-sdk-version", "0.1.0-beta.17")
        self.assertEqual(rc, 0)
        m = self.meta()
        self.assertEqual(m["stack"]["monorepo"]["web"]["ui"], "ui-sdk")
        self.assertEqual(m["stack"]["ui_registry"]["namespace"], "@ui-agent")
        self.assertEqual(m["stack_config"]["ui_decision"]["registry"], "@ui-agent")
        self.assertTrue(gate.verify(self.root, m)[0])

    def test_a_new_library_does_not_keep_what_the_old_one_was_built_on(self) -> None:
        said = ("--offered", "shadcn,mui,coss", "--user-said", "x")
        self.assertEqual(self.decide("--ui", "shadcn", "--ui-base", "radix", *said), 0)
        self.assertEqual(self.decide("--ui", "shadcn", *said), 0)
        self.assertEqual(self.meta()["stack"]["ui_base"], "radix")
        self.assertEqual(self.decide("--ui", "mui", *said), 0)
        self.assertNotIn("ui_base", self.meta()["stack"])

    def test_a_choice_left_to_the_agent_says_so(self) -> None:
        ask = ("--ui", "shadcn", "--offered", "shadcn,mui", "--user-said", "fai tu")
        self.assertNotEqual(self.decide(*ask, "--delegated", " "), 0)
        self.assertEqual(self.decide(*ask, "--delegated", "a custom brand"), 0)
        self.assertEqual(self.meta()["stack_config"]["ui_decision"]["delegated"], "a custom brand")

    def test_the_question_is_kept_and_cannot_be_missing(self) -> None:
        ok = ("--ui", "mui", "--offered", "shadcn,mui", "--user-said", "la seconda")
        self.assertEqual(self.decide("--asked", " ", *ok), 1)
        self.assertNotIn("stack_config", self.meta())
        self.assertEqual(self.decide(*ok), 0)
        self.assertEqual(self.meta()["stack_config"]["ui_decision"]["asked"], {"question": "Quale libreria di componenti?"})

    def test_a_library_the_user_wrote_themselves_is_recorded_as_such(self) -> None:
        """2026-12-31 (Dieta): four libraries shown, "ui-agent" answered. It could be recorded only by declaring an option nobody had shown."""
        go = ("--ui", "ui-sdk", "--offered", "shadcn,base-ui,mui,coss", "--user-said", "Vorrei ui-agent", "--registry-namespace", "@ui-agent",
              "--registry-url", REGISTRY["url"], "--ui-sdk-version", "x")
        self.assertEqual(self.decide(*go), 1)
        for bad in ("mui", "vorrei anche"):                                                      # not their words
            self.assertEqual(self.decide(*go, "--outside", bad), 1)
        self.assertEqual(self.decide("--ui", "ui-sdk", "--offered", "shadcn,mui", "--user-said", "sì, va bene", "--outside", "va bene"), 1)
        self.assertEqual(self.decide("--ui", "mui", "--offered", "shadcn,mui", "--user-said", "la mui", "--outside", "mui"), 1)   # it was shown
        self.assertNotIn("stack_config", self.meta())
        self.assertEqual(self.decide(*go, "--outside", "ui-agent"), 0)
        got = self.meta()["stack_config"]["ui_decision"]
        self.assertEqual((got["offered"], got["asked"]["outside"]), (["shadcn", "base-ui", "mui", "coss"], "ui-agent"))
        self.assertTrue(gate.verify(self.root, self.meta())[0])

    def test_a_library_named_before_the_question_waits_for_the_recap(self) -> None:
        """2026-12-31: the user had chosen the library, and had to choose it again among options, only to have it recorded."""
        said = "Le schermate le voglio con MUI, che conosco"
        def go(*extra: str) -> int:
            return quiet(ui_library.main, ["decide", str(self.root), *extra])
        ok = ("--ui", "mui", "--user-said", said, "--unprompted", ".workflow/_source/chat.md")
        source = self.root / ".workflow/_source"
        source.mkdir()
        (source / "chat.md").write_text(f"Ciao.\n{said}.")
        self.assertEqual(go(*ok), 1)                                                # older than the list: no recap waits for it
        self.write({"phase": "prd_drafted", "stack": {"framework": "next"}, "stack_config": {"choices": {}}})
        for bad in (("--ui", "shadcn", *ok[2:]), (*ok[:3], "sì, va bene, mui", *ok[4:]), (*ok, "--offered", "shadcn,mui"), (*ok, "--asked", "Quale?"),
                    (*ok[:5], "cmsg_123"), (*ok[:3], "MUI ok", *ok[4:])):
            self.assertEqual(go(*bad), 1, bad)
        self.assertNotIn("ui_decision", self.meta()["stack_config"])
        self.assertEqual(go(*ok), 0)
        meta = self.meta()
        self.assertEqual((meta["stack"]["ui"], meta["stack_config"]["ui_decision"]["unprompted"]), ("mui", ".workflow/_source/chat.md"))
        self.assertTrue(gate.verify(self.root, meta)[0])
        import choices
        self.assertEqual(choices.waiting(meta), ["ui"])                             # `confirm` wants its name
        out = choices.recap(meta, self.root)
        self.assertLess(out.index("without asking you"), out.index(said))
        self.assertIn("It could also be: shadcn/ui", out)
        self.write({**meta, "phase": "scaffolded"})
        self.assertEqual(go(*ok), 1)                                                # the recap is behind: nothing would wait for the yes

    def test_a_registry_is_named_by_its_own_name(self) -> None:
        self.write({"phase": "prd_drafted", "stack": {"framework": "next"}, "stack_config": {"choices": {}}})
        go = lambda said: quiet(ui_library.main, ["decide", str(self.root), "--ui", "ui-sdk", "--unprompted", "https://x.y/z", "--user-said", said,  # noqa: E731
                                                  "--registry-namespace", "@ui-agent", "--registry-url", REGISTRY["url"], "--ui-sdk-version", "x"])
        self.assertEqual(go("usiamo il ui sdk di Vercel"), 1)
        self.assertEqual(go("usiamo i componenti di ui-agent"), 0)

    def test_refusals(self) -> None:
        self.assertEqual(self.decide("--ui", "shadcn", "--offered", "shadcn", "--user-said", "ok"), 1)
        self.assertEqual(self.decide("--ui", "shadcn", "--offered", "shadcn,mui", "--user-said", " "), 1)
        self.assertEqual(self.decide("--ui", "shadcn", "--offered", "mui,coss", "--user-said", "ok"), 1)
        self.assertEqual(self.decide("--ui", "shadcn", "--offered", "shadcn,ui-sdk", "--user-said", "ok",
                                     "--registry-namespace", "@ui-agent", "--registry-url", REGISTRY["url"],
                                     "--ui-sdk-version", "x"), 1)  # a registry is a ui-sdk choice
        self.assertNotIn("stack_config", self.meta())

    def test_signals_find_the_library_the_documents_name(self) -> None:
        (self.root / ".workflow/PRD.md").write_text("Graph with the Knowledge Graph of ui-agent.\n")
        self.assertIn("registry", ui_library.signals(self.root))


class Door(unittest.TestCase):
    """update_meta.py refuses the first phase with code, and every later one, without the choice."""

    def run_set_phase(self, root: Path, phase: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HERE / "update_meta.py"), str(root), "set-phase", phase],
                              capture_output=True, text=True, check=False)

    def test_a_design_written_by_hand_is_proposed_with_its_question(self) -> None:
        import show_state
        rows = json.dumps([v for k, v in vars(show_state).items() if k.isupper() and isinstance(v, dict)], default=str)
        self.assertIn("ask what the style starts from", rows)
        self.assertLess(rows.index("ask what the style starts from"), rows.index("a DESIGN.md written by hand only if they chose to describe it"))

    def test_scaffolded_and_later_are_refused_without_it(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".workflow").mkdir()
            (root / ".workflow/meta.json").write_text(json.dumps({
                "phase": "design_extracted",
                "stack": {"framework": "next", "ui": "mui", "data_residency": "none", "registry_intake": "none"},
                "stack_config": {"registry_intake_reason": "not under test here",
                                 "git_flow": {"model": "free", "user_said": "not under test here"}},
                "wireframes": {"skipped": True, "reason": "not under test here"}}))
            r = self.run_set_phase(root, "scaffolded")
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("component library the user chose", r.stderr)
            self.assertIn("ui_library.py", r.stderr)
            quiet(ui_library.main, ["decide", str(root), "--ui", "mui", "--offered", "shadcn,mui",
                                    "--asked", "Quale libreria?", "--user-said", "MUI, è un gestionale"])
            r = self.run_set_phase(root, "scaffolded")
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
