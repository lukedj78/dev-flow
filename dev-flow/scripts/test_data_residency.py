"""Tests for data_residency.py and the gate that relies on it. No network.

    cd dev-flow/scripts && python3 -m unittest test_data_residency -v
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
import data_residency as dr  # noqa: E402


def write(root: Path, rel: str, data) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data, indent=2))
    return p


def project(root: Path, phase: str = "design_extracted", **stack) -> None:
    # the other scaffold gates are opted out: this file tests the residency gate only
    write(root, ".workflow/meta.json", {"phase": phase, "stack": {"framework": "expo-rn", **stack},
                                        "stack_config": {"git_flow": {"model": "free", "user_said": "not under test here"}},
                                        "wireframes": {"skipped": True, "reason": "not under test here"}})


KEYS = ("eu-subjects", "categories", "residency-obligations", "avoid-cloud-act")
SAID = tuple(x for k in KEYS for x in ("--asked", f"{k}=domanda {k}?", "--user-said", f"{k}=risposta {k}"))


def run(*argv: str) -> tuple[int, str]:
    if argv[0] == "decide" and not {"--asked", "--user-said", "--assumed"} & set(argv):
        argv += SAID
    out = io.StringIO()
    with redirect_stdout(out):
        rc = dr.main(list(argv))
    return rc, out.getvalue()


class Regions(unittest.TestCase):
    def test_classification(self) -> None:
        cases = {
            "fra1": "eu", "cdg1": "eu", "dub1": "eu", "arn1": "eu", "aws-eu-central-1": "eu",
            "eu-west-1": "eu", "europe-west3": "eu", "fr-par": "eu", "nl-ams": "eu", "pl-waw": "eu", "it-mil": "eu", "fsn1": "eu", "hel1": "eu",
            "gra": "non-eu",  # an ambiguous short code is not assumed to be EU
            "Frankfurt": "eu", "iad1": "non-eu", "us-east-1": "non-eu", "sfo1": "non-eu",
            "lhr1": "adequacy", "eu-west-2": "adequacy", "europe-west6": "adequacy",
            "global": "global", "": "unknown",
        }
        for region, expected in cases.items():
            with self.subTest(region=region):
                self.assertEqual(dr.region_class(region), expected)


class Decide(unittest.TestCase):
    def test_answers_suggest_and_record(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root)
            rc, out = run("decide", str(root), "--eu-subjects", "yes", "--categories", "identity-documents,tax,contact",
                          "--residency-obligations", "no", "--avoid-cloud-act", "yes")
            self.assertEqual(rc, 0)
            meta = json.loads((root / ".workflow/meta.json").read_text())
            self.assertEqual(meta["stack"]["data_residency"], "eu-sovereign")
            self.assertEqual(meta["compliance"]["data_categories"], ["identity-documents", "tax", "contact"])
            self.assertEqual(meta["stack_config"]["data_residency_answers"]["special_categories"], ["identity-documents", "tax"])
            self.assertIn("DPIA", out)
            self.assertTrue((root / dr.REGISTER_MD).exists())
        self.assertEqual(dr.suggest(False, [], True, True), "none")
        self.assertEqual(dr.suggest(True, ["contact"], False, False), "eu")

    def test_every_answer_has_its_question_and_words(self) -> None:
        with tempfile.TemporaryDirectory() as d, redirect_stderr(io.StringIO()) as err:
            root = Path(d)
            project(root)
            go = ("decide", str(root), "--categories", "contact", "--residency-obligations", "no", "--avoid-cloud-act", "no", "--eu-subjects")
            before = (root / ".workflow/meta.json").read_text()
            self.assertEqual(run(*go, "yes", "--user-said", "eu-subjects=sì")[0], 1)                     # no question
            self.assertEqual(run(*go, "yes", *SAID[:4])[0], 1)                                           # one answer for four
            self.assertIn("categories, residency-obligations, avoid-cloud-act", err.getvalue())
            self.assertEqual(run(*go, "yes", *SAID, "--assumed", "x")[0], 1)
            self.assertEqual(run(*go, "yes", *SAID, "--asked", "altro=boh?")[0], 1)
            self.assertEqual((root / ".workflow/meta.json").read_text(), before)
            self.assertEqual(run(*go, "no", *SAID[:4])[0], 0)                                            # a no answers the others
            self.assertEqual(run(*go, "yes", *SAID)[0], 0)
            config = json.loads((root / ".workflow/meta.json").read_text())["stack_config"]
            self.assertEqual(config["data_residency_answers"]["user_said"]["categories"], "risposta categories")
            self.assertNotIn("choices", config)                                                          # an older project stays as it is
            write(root, ".workflow/meta.json", {"phase": "prd_drafted", "stack": {}, "stack_config": {"choices": {}}})
            run(*go, "yes", *SAID)
            got = json.loads((root / ".workflow/meta.json").read_text())["stack_config"]["choices"]["residency"]
            self.assertEqual(got["answer"], "eu")
            self.assertIn("domanda avoid-cloud-act?", got["asked"]["question"])

    def test_a_provider_is_picked_among_those_shown(self) -> None:
        with tempfile.TemporaryDirectory() as d, redirect_stderr(io.StringIO()):
            root = Path(d)
            project(root, data_residency="eu")
            go = ("pick", str(root), "--service", "Database", "--name", "neon")
            shown = ("--asked", "Quale database?", "--option", "neon=Neon, Francoforte", "--option", "scaleway=Scaleway, Parigi")
            for bad in ((), shown, ("--user-said", "il primo"), (*shown[:4], "--user-said", "sì"), (*shown[:2], *shown[4:], "--option", "aiven=Aiven", "--user-said", "sì"),
                        (*shown, "--user-said", "sì", "--assumed", "x")):
                self.assertEqual(run(*go, *bad)[0], 1, bad)
            rc, out = run(*go, *shown, "--user-said", "il primo", "--region", "iad1")
            self.assertEqual(rc, 0)
            self.assertIn("not in the EU", out)
            meta = json.loads((root / ".workflow/meta.json").read_text())
            self.assertEqual(meta["stack_config"]["service_picks"]["database"]["user_said"], "il primo")
            import choices
            self.assertFalse(any(x.startswith("services") for x in choices.problems(meta, root)))
            self.assertIn("### Service: database: neon (iad1)", choices.recap(meta, root))

    def test_a_second_provider_never_takes_the_first_ones_place_in_silence(self) -> None:
        """2026-12-31: two providers, meant to live together. The second pick replaced the first, and nothing said so."""
        with tempfile.TemporaryDirectory() as d, redirect_stderr(io.StringIO()) as err:
            root = Path(d)
            project(root, data_residency="eu")
            ask = ("--asked", "Quale?", "--option", "openai=OpenAI", "--option", "mistral=Mistral", "--option", "google=Google", "--user-said", "tutti e due")
            def pick(name: str, *more: str) -> int:
                return run("pick", str(root), "--service", "ai", "--name", name, "--region", "eu-west-1", "--also", "none", *ask, *more)[0]
            def picks() -> dict:
                return json.loads((root / ".workflow/meta.json").read_text())["stack_config"]["service_picks"]
            def names() -> dict:
                return {k: r["name"] for k, r in picks().items()}
            self.assertEqual(pick("openai", "--beside", "x"), 1)                    # nothing to be beside
            self.assertEqual(pick("openai"), 0)
            self.assertEqual(pick("mistral"), 1)
            self.assertIn("ai already has openai", err.getvalue())
            self.assertEqual(pick("mistral", "--replace", "google"), 1)
            self.assertEqual(names(), {"ai": "openai"})
            self.assertEqual(pick("mistral", "--beside", "mistral for the free plan"), 0)
            self.assertEqual(names(), {"ai": "openai", "ai: mistral": "mistral"})
            import choices
            meta = json.loads((root / ".workflow/meta.json").read_text())
            self.assertIn("Service: ai: mistral: mistral (eu-west-1) — together with the others: mistral for the free plan", choices.recap(meta, root))
            self.assertEqual(pick("openai"), 0)                                     # again, with nothing new: the split stays
            self.assertEqual(pick("mistral"), 0)
            self.assertEqual(picks()["ai: mistral"]["beside"], "mistral for the free plan")
            self.assertEqual(pick("google", "--replace", "openai"), 1)              # two stay: who uses which must be said again
            self.assertEqual(pick("google", "--replace", "openai", "--beside", "google for the free plan"), 0)
            self.assertEqual(names(), {"ai": "google", "ai: mistral": "mistral"})
            self.assertEqual([k for k, r in picks().items() if r.get("beside")], ["ai"])
            self.assertEqual(pick("mistral", "--replace", "google"), 0)             # back to one
            self.assertEqual(names(), {"ai": "mistral"})
            self.assertNotIn("beside", picks()["ai"])
            self.assertEqual(pick("openai", "--replace", "Mistral"), 0)
            self.assertEqual(names(), {"ai": "openai"})

    def test_no_category_is_lost(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project(root)
            go = ("decide", str(root), "--eu-subjects", "yes", "--categories", "contact,health", "--residency-obligations", "no", "--avoid-cloud-act", "no")
            rc, out = run(*go, "--not-present", "tax")
            self.assertEqual(rc, 0)
            self.assertIn("nobody said yes or no to: identity-documents, biometric", out)
            rest = ",".join(c for c in dr.CATEGORIES if c not in ("contact", "health"))
            self.assertNotIn("nobody said", run(*go, "--not-present", rest)[1])
            meta = json.loads((root / ".workflow/meta.json").read_text())
            self.assertEqual(len(meta["stack_config"]["data_residency_answers"]["not_present"]), len(dr.CATEGORIES) - 2)
            for bad in ("health", "salute"):   # in both lists, or not a category
                self.assertEqual(run(*go, "--not-present", bad)[0], 1)
            text = (Path(__file__).resolve().parents[1] / "references/eu-data-sovereignty.md").read_text()
            for c in dr.CATEGORIES:            # each has its words for the user
                self.assertIn(f"| `{c}` |", text)

    def test_unknown_category_refused(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root)
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = dr.main(["decide", str(root), "--eu-subjects", "yes", "--categories", "passport-scans",
                              "--residency-obligations", "no", "--avoid-cloud-act", "no"])
            self.assertEqual(rc, 1)


class Register(unittest.TestCase):
    def test_non_eu_provider_is_flagged_not_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root, data_residency="eu")
            rc, out = run("add", str(root), "--name", "Expo", "--service", "Push notifications", "--data", "device tokens",
                          "--region", "us-east-1", "--by", "rn-module-add")
            self.assertEqual(rc, 0, "a provider without an EU region never fails the module")
            self.assertIn("flagged, not blocked", out)
            meta = json.loads((root / ".workflow/meta.json").read_text())
            (row,) = meta["compliance"]["sub_processors"]
            self.assertTrue(any("not in the EU" in f for f in row["flags"]))
            self.assertTrue(any("transfer basis" in f for f in row["flags"]))
            md = (root / dr.REGISTER_MD).read_text()
            self.assertIn("| Expo | Push notifications | device tokens | us-east-1 |", md)
            # re-adding the same service replaces the row, and a DPF basis removes that flag
            run("add", str(root), "--name", "Expo", "--service", "Push notifications", "--data", "device tokens",
                "--region", "us-east-1", "--transfer", "dpf", "--eu-alternative", "none available")
            meta = json.loads((root / ".workflow/meta.json").read_text())
            (row,) = meta["compliance"]["sub_processors"]
            self.assertFalse(any("transfer basis" in f for f in row["flags"]))

    def test_sovereign_flags_us_control_even_in_an_eu_region(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root, data_residency="eu-sovereign")
            run("add", str(root), "--name", "Vercel", "--service", "Hosting", "--data", "request logs",
                "--region", "fra1", "--transfer", "dpf", "--us-controlled")
            (row,) = json.loads((root / ".workflow/meta.json").read_text())["compliance"]["sub_processors"]
            self.assertTrue(any("CLOUD Act" in f for f in row["flags"]))
            self.assertFalse(any("not in the EU" in f for f in row["flags"]))

    def test_register_keeps_text_outside_markers(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root, data_residency="eu")
            write(root, dr.REGISTER_MD, "# Sub-processors\n\nReviewed by our DPO on 2026-09-01.\n")
            run("add", str(root), "--name", "Neon", "--service", "Postgres", "--data", "accounts", "--region", "aws-eu-central-1",
                "--transfer", "none")
            run("render", str(root))
            md = (root / dr.REGISTER_MD).read_text()
            self.assertIn("Reviewed by our DPO", md)
            self.assertEqual(md.count(dr.MARK[0]), 1)


class Check(unittest.TestCase):
    def test_missing_rows_and_config_regions(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project(root, data_residency="eu", deploy="vercel", db="neon-drizzle")
            write(root, "vercel.json", {"regions": ["iad1"]})
            write(root, ".env.example", "DATABASE_URL=postgresql://u:p@ep-x.us-east-2.aws.neon.tech/db\n")
            run("render", str(root))
            res = dr.check(root)
            text = "\n".join(res["warnings"])
            self.assertIn("implies Vercel", text)
            self.assertIn("implies Neon", text)
            self.assertIn("vercel.json sets region iad1", text)
            self.assertIn("us-east-2", text)
            self.assertTrue(res["decided"])
            rc, _ = run("check", str(root))
            self.assertEqual(rc, 0, "warnings inform; they do not fail")

    def test_analytics_provider_is_implied(self) -> None:
        for provider, name in (("posthog", "PostHog"), ("openpanel", "OpenPanel")):
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                project(root, data_residency="eu", analytics=["traffic", "advanced"], analytics_provider=provider)
                self.assertIn(f"implies {name}", "\n".join(dr.check(root)["warnings"]))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project(root, data_residency="eu", analytics=["product"])
            text = "\n".join(dr.check(root)["warnings"])
            self.assertNotIn("PostHog", text)
            self.assertNotIn("OpenPanel", text)

    def eve_warnings(self, files: dict[str, str], phase: str = "scaffolded", picks: dict | None = None, **stack) -> str:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project(root, phase=phase, data_residency="eu", agent="eve", **stack)
            if picks:
                meta = json.loads((root / ".workflow/meta.json").read_text())
                meta["stack_config"]["service_picks"] = picks
                write(root, ".workflow/meta.json", meta)
            for name, text in files.items():
                write(root, name, text)
            return "\n".join(w for w in dr.check(root)["warnings"] if "Vercel" in w)

    def test_an_eve_agent_that_nothing_sends_to_vercel(self) -> None:
        direct = 'import { anthropic } from "@ai-sdk/anthropic";\n// model: "openai/gpt" would go through the Gateway\n'\
                 'export default defineAgent({ model: anthropic("claude-sonnet-5.5") });\n'
        mock = 'export default defineAgent({\n  model: mockModel({ provider: "our-shop", modelId: "%s", respond: answer }),\n});\n'
        for files, stack in (({}, {}), ({"agent/agent.ts": direct}, {}), ({"agent/agent.ts": mock % "fixed-answers"}, {}),
                             ({"agent/agent.ts": mock % "our-shop/fixed-answers"}, {}), ({"apps/web/agent/agent.ts": direct}, {}),
                             ({"agent/agent.ts": direct}, {"deploy": "fly", "phase": "deployed"})):
            with self.subTest(files=list(files), stack=stack):
                self.assertEqual(self.eve_warnings(files, **stack), "")

    def test_an_eve_agent_that_reaches_vercel_says_why(self) -> None:
        gateway = 'export default defineAgent({ model: "anthropic/claude-sonnet-5.5" });\n'
        for files, more, why in (
                ({}, {"deploy": "vercel"}, "stack.deploy = 'vercel'"),
                ({}, {"picks": {"hosting": {"name": "Vercel"}}}, "the choice for hosting"),
                ({"apps/web/vercel.json": "{}"}, {}, "apps/web/vercel.json"),
                ({".vercel/project.json": "{}"}, {}, ".vercel/project.json"),
                ({}, {"phase": "deployed"}, "does not say where"),
                ({"agent/agent.ts": gateway}, {}, "anthropic/claude-sonnet-5.5"),
                ({"apps/agent/agent/agent.ts": 'const MODEL = "openai/gpt-6";\nexport default defineAgent({ model: MODEL });'},
                 {"deploy": "fly"}, "openai/gpt-6"),
                ({"agent/agent.ts": "export default defineAgent({});"}, {}, "names no model")):
            with self.subTest(why=why):
                text = self.eve_warnings(files, **more)
                self.assertIn(why, text)
                self.assertEqual(text.count("implies Vercel"), 1)

    def test_undecided_fails(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root)
            rc, _ = run("check", str(root))
            self.assertEqual(rc, 1)


class PhaseGate(unittest.TestCase):
    def set_phase(self, root: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HERE / "update_meta.py"), str(root), "set-phase", "scaffolded"],
                              capture_output=True, text=True, check=False)

    def test_only_an_undecided_residency_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); project(root)
            r = self.set_phase(root)
            self.assertEqual(r.returncode, 1)
            self.assertIn("data-residency decision", r.stderr)
            self.assertIn("data_residency.py decide", r.stderr)
            run("decide", str(root), "--eu-subjects", "yes", "--categories", "contact",
                "--residency-obligations", "no", "--avoid-cloud-act", "no")
            run("add", str(root), "--name", "RevenueCat", "--service", "In-app purchases", "--data", "purchase history",
                "--region", "us-east-1")
            r = self.set_phase(root)
            self.assertEqual(r.returncode, 0, "a flagged, non-EU provider does not block the phase: " + r.stderr)


if __name__ == "__main__":
    unittest.main()
