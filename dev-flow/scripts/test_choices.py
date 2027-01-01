"""choices.py and its door in update_meta.py: no choice of the user is silent, and the recap has their yes.

    cd dev-flow/scripts && python3 -m unittest test_choices -v
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import choices  # noqa: E402

GIT = {"model": "free", "user_said": "liberi"}


class Choices(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.call("init_workflow.py", self.root)
        self.path = self.root / ".workflow/meta.json"
        self.change(lambda m: m.update(phase="design_extracted", wireframes={"skipped": True, "reason": "t"}, inventory={"verdict": "skipped", "reason": "t"}, tracker={"provider": "github"}))
        self.change(lambda m: m["stack"].update(framework="agent", agent="eve", data_residency="eu", registry_intake="none"))
        self.change(lambda m: m["stack_config"].pop("steps"))   # the steps have their own tests: test_steps.py
        self.change(lambda m: m["stack_config"].update(git_flow=GIT, registry_intake_reason="t", eve_integrations={"skipped": "t"}))

    def call(self, script: str, *a) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HERE / script), *map(str, a)], capture_output=True, text=True)

    def meta(self) -> dict:
        return json.loads(self.path.read_text())

    def change(self, edit) -> None:
        meta = self.meta()
        edit(meta)
        self.path.write_text(json.dumps(meta))

    def run_(self, cmd: str, *a) -> subprocess.CompletedProcess:
        return self.call("choices.py", cmd, self.root, *a)

    def record(self, choice: str, answer: str, *keys: str, said: str = "sì") -> int:
        shown = [x for k in keys for x in ("--option", f"{k}=opzione {k}")]
        return self.run_("record", "--choice", choice, "--answer", answer, "--asked", f"Domanda {choice}?", *shown, "--user-said", said).returncode

    def settle(self) -> None:
        for c, answer, *keys in (("app", "agent", "web", "agent"), ("agent", "eve", "eve", "none"), ("shape", "agent-only", "single-app", "agent-only"),
                                 ("residency", "eu"), ("tracker", "github", "github", "linear")):
            self.assertEqual(self.record(c, answer, *keys), 0, c)
        for c in ("access", "services", "cms", "measurement", "scope-rule", "plan-scope", "stages", "velocity"):
            self.assertEqual(self.run_("skip", "--choice", c, "--why", "non serve qui").returncode, 0, c)

    def door(self) -> subprocess.CompletedProcess:
        return self.call("update_meta.py", self.root, "set-phase", "scaffolded")

    def test_the_first_code_waits_for_every_question_and_for_the_yes(self) -> None:
        r = self.door()
        self.assertEqual(r.returncode, 1)
        for c in ("app", "agent", "shape", "residency", "tracker", "access", "services", "cms", "measurement"):
            self.assertIn(f"{c}: ", r.stderr)
        self.assertNotIn("forms: ", r.stderr)              # no web here
        self.assertIn("never asked", self.call("show_state.py", self.root).stdout)   # seen before the scaffold
        self.assertEqual(self.run_("confirm", "--user-said", "ok").returncode, 1)    # nothing to confirm yet
        self.settle()
        self.assertIn("has not seen the recap", self.door().stderr)
        self.assertEqual(self.run_("confirm", "--user-said", "tutto giusto").returncode, 0)
        r = self.door()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_choice_changed_after_the_yes_asks_again(self) -> None:
        self.settle()
        self.run_("confirm", "--user-said", "ok")
        self.assertTrue(choices.verify(self.root, self.meta())[0])
        self.assertEqual(self.record("shape", "single-app", "single-app", "agent-only"), 0)
        self.assertIn("after the user confirmed", choices.verify(self.root, self.meta())[1])
        self.run_("confirm", "--user-said", "ok")
        self.change(lambda m: m["stack_config"]["git_flow"].update(repository={"name": "o/r"}))   # not a choice
        self.assertTrue(choices.verify(self.root, self.meta())[0])
        self.change(lambda m: m["tracker"].update(provider="jira"))                                # changed without the user
        self.assertIn("tracker: the user's answer is 'github'", choices.verify(self.root, self.meta())[1])

    def test_refused_records_write_nothing(self) -> None:
        self.assertEqual(self.record("tracker", "github"), 1)                       # no options
        self.assertEqual(self.record("tracker", "github", "linear", "jira"), 1)     # not one of them
        self.assertEqual(self.record("tracker", "trello", "github", "linear"), 1)
        self.assertEqual(self.record("tracker", "linear", "github", "linear"), 1)   # meta.json says github
        self.assertEqual(self.record("access", "passkey,social", "passkey", "password"), 1)
        self.assertEqual(self.record("plan-scope", "full", "first_version", "full"), 1)   # scrum.plan_scope was not written
        self.assertEqual(self.record("tracker", "github", "github", "linear", said=" "), 1)
        self.assertEqual(self.run_("record", "--choice", "residency", "--answer", "eu", "--user-said", "sì").returncode, 1)  # no question
        self.assertEqual(self.run_("skip", "--choice", "app", "--why", "ovvio").returncode, 1)
        self.assertEqual(self.run_("skip", "--choice", "cms", "--why", " ").returncode, 1)
        self.assertEqual(self.meta()["stack_config"]["choices"], {})
        self.assertEqual(self.record("access", "passkey,password", "passkey", "password"), 0)

    def test_a_sentence_written_before_the_question_waits_for_the_yes(self) -> None:
        """2026-12-30: "Voglio creare un gioco di fitness nel browser" had to be asked again, because no options had been shown."""
        said, link = "Voglio creare un agente per il fitness", "https://claude.ai/code/x"
        own = lambda c, answer, words, source, *more: self.run_("record", "--choice", c, "--answer", answer, "--user-said", words, "--unprompted", source, *more)
        self.settle()
        before = self.meta()["stack_config"]["choices"]
        for bad in (("app", "agent", "va bene", link), ("app", "agent", said, "il brief"), ("app", "web", said, link), ("residency", "eu", "i dati in Europa", link),
                    ("app", "agent", said, link, "--asked", "Che cosa?"), ("app", "agent", said, ".workflow/meta.json")):
            self.assertEqual(own(*bad).returncode, 1, bad)
        self.assertEqual(self.meta()["stack_config"]["choices"], before)
        self.assertIn("copy it whole", own("app", "agent", said, "cmsg_123").stderr)          # a chat with no link: the refusal says what to do
        text = "Ciao.\nVoglio creare un agente\nper il fitness."
        source = self.root / ".workflow/_source"
        source.mkdir(exist_ok=True)
        (source / "brief.md").write_text(text)
        (self.root / ".workflow/PROJECT.md").write_text(text)
        self.assertEqual(own("app", "agent", said, ".workflow/PROJECT.md").returncode, 1)   # the agent's own page is not the user's message
        self.assertEqual(own("app", "agent", said, str(Path(__file__))).returncode, 1)
        self.assertEqual(own("app", "agent", said, ".workflow/_source/brief.md").returncode, 0)
        self.assertEqual(own("app", "agent", said, link).returncode, 0)
        self.assertIn("? app: agent", self.run_("list").stdout)
        self.assertEqual(self.door().returncode, 1)                                # not a choice yet
        out = self.run_("recap").stdout
        self.assertLess(out.index("without asking you"), out.index("## The other choices"))
        self.assertLess(out.index(f"«{said}» ({link})"), out.index("## The other choices"))
        self.assertIn("It could also be: web · mobile · both", out)
        r = self.run_("confirm", "--user-said", "ok")                              # a yes that does not name it
        self.assertEqual(r.returncode, 1)
        self.assertIn("without asking: app", r.stderr)
        self.assertEqual(self.run_("confirm", "--user-said", "ok", "--unprompted", "app,tracker").returncode, 1)
        self.assertEqual(self.run_("confirm", "--assumed", "nobody there").returncode, 1)
        self.assertEqual(self.run_("confirm", "--user-said", "ok", "--unprompted", "app").returncode, 0)
        self.assertIn("✓ app: agent", self.run_("list").stdout)
        self.assertEqual(self.door().returncode, 0)

    def test_the_recap_shows_what_the_user_has_to_check(self) -> None:
        self.record("tracker", "github", "github", "linear", said="il primo")
        self.run_("record", "--choice", "agent", "--answer", "eve", "--assumed", "nobody there")
        out = self.run_("recap").stdout
        for text in ("Question: Domanda tracker?", "opzione github · opzione linear", "«il primo»", "Decided by the agent, nobody was asked",
                     "The question was not recorded", "Still missing", "app: "):   # the third is git's, recorded before questions were kept
            self.assertIn(text, out)

    def test_an_autonomous_run_goes_on_and_says_so(self) -> None:
        for c, answer in (("app", "agent"), ("agent", "eve"), ("shape", "agent-only"), ("residency", "eu"), ("tracker", "github")):
            self.run_("record", "--choice", c, "--answer", answer, "--assumed", "from the brief")
        for c in ("access", "services", "cms", "measurement", "scope-rule", "plan-scope", "stages", "velocity"):
            self.run_("skip", "--choice", c, "--why", "not in the brief")
        self.assertEqual(self.run_("confirm", "--assumed", "nobody there").returncode, 1)   # git was answered: the user is there
        self.change(lambda m: m["stack_config"].update(git_flow={"model": "free", "assumed": "nobody there"}))
        self.assertEqual(self.run_("confirm", "--assumed", "nobody there").returncode, 0)
        self.assertIn("confirmed by nobody", self.call("show_state.py", self.root).stdout)
        self.assertEqual(self.door().returncode, 0)

    def test_a_web_project_has_its_forms_and_its_library(self) -> None:
        self.change(lambda m: m["stack"].update(framework="next", agent=None))
        left = "\n".join(choices.problems(self.meta(), self.root))
        self.assertIn("forms: ", left)
        self.assertIn("ui: ", left)
        self.assertNotIn("shape: ", left)

    def web(self, **stack) -> None:
        """A web project on ui-sdk with no agent yet, everything answered."""
        ui = {"ui": "ui-sdk", "registry": None, "offered": ["shadcn", "ui-sdk"], "user_said": "la seconda"}
        self.change(lambda m: (m["stack"].update({"framework": "next", "agent": None, "ui": "ui-sdk", "forms": "tanstack-form", **stack}),
                               m["stack_config"].update(ui_decision=ui)))
        for c, answer, *keys in (("app", "web", "web", "mobile"), ("agent", "none", "eve", "none"), ("residency", "eu"), ("tracker", "github", "github", "linear"),
                                 ("agent-authority", "none", "ours", "none"), ("forms", "tanstack-form", "tanstack-form", "react-hook-form"), ("services", "neon")):
            self.assertEqual(self.record(c, answer, *keys), 0, c)
        for c in ("access", "cms", "measurement", "scope-rule", "plan-scope", "stages", "velocity"):
            self.run_("skip", "--choice", c, "--why", "non serve qui")

    def left(self) -> str:
        return "\n".join(choices.problems(self.meta(), self.root))

    def test_what_an_agent_may_do_is_asked_with_ui_sdk(self) -> None:
        """2026-12-30: the PRD said that no agent operates the interface. The agent had written it, and nobody was asked."""
        self.web()
        self.assertEqual(self.left(), "")
        self.change(lambda m: m["stack_config"]["choices"].pop("agent-authority"))
        self.assertIn("agent-authority: ", self.left())
        self.assertEqual(self.record("agent-authority", "ours", "ours", "visitors", "none"), 0)
        self.assertIn("has no action in it", self.left())
        prd = self.root / ".workflow/PRD.md"
        prd.write_text("## Agent authority\n\n| Action | An agent may | Sentence |\n|---|---|---|\n\n## Next\n\n| a | b |\n| c | d |\n| e | f |\n")
        self.assertIn("has no action in it", self.left())
        prd.write_text("## Agent authority\n\n| Action | An agent may | Sentence |\n|---|---|---|\n| delete | never | — |\n")
        self.assertEqual(self.left(), "")
        self.change(lambda m: (m["stack"].update(ui="shadcn"), m["stack_config"]["ui_decision"].update(ui="shadcn")))
        self.change(lambda m: m["stack_config"]["choices"].pop("agent-authority"))
        self.assertEqual(self.left(), "")                                  # no other library has the bridge

    def test_a_site_on_vercel_asks_who_can_open_it(self) -> None:
        self.web(ui="shadcn")
        self.assertNotIn("site-access", self.left())       # no host chosen yet, or another one
        self.web(ui="shadcn", deploy="vercel")
        self.assertIn("site-access: who can open the site before it is launched — never asked", self.left())
        self.assertEqual(0, self.record("site-access", "members", "members", "anyone"))
        self.assertNotIn("site-access", self.left())

    def test_a_library_chosen_before_the_app_already_opens_its_questions(self) -> None:
        """2026-12-31: ui-sdk was recorded while stack.framework was still null, and the question about the agent was not on the list."""
        self.change(lambda m: m["stack"].update(framework=None, agent=None))
        self.assertIn("cannot tell whether the component library and the forms are needed", self.left())
        self.assertNotIn("agent-authority: ", self.left())
        r = self.call("ui_library.py", "check", self.root)
        self.assertEqual((r.returncode, r.stdout[:1]), (0, "?"), r.stdout)
        ui = {"ui": "ui-sdk", "registry": None, "offered": ["shadcn", "ui-sdk"], "user_said": "la seconda"}
        self.change(lambda m: (m["stack"].update(ui="ui-sdk"), m["stack_config"].update(ui_decision=ui)))
        for text in ("app: ", "agent-authority: ", "forms: "):
            self.assertIn(text, self.left())
        self.assertNotIn("cannot tell", self.left())
        self.assertIn("chosen by the user: ui-sdk", self.call("ui_library.py", "check", self.root).stdout)
        self.change(lambda m: m["stack"].update(framework="expo-rn", ui="nativewind"))   # it was a mobile app after all
        self.assertNotIn("agent-authority: ", self.left())

    def test_a_change_after_the_yes_opens_that_choice_only_and_says_so(self) -> None:
        """2026-12-30, fitness game: a yes on the recap was undone by a later change to other choices, in silence."""
        self.web()
        self.assertEqual(self.run_("confirm", "--user-said", "tutto giusto").returncode, 0)
        self.change(lambda m: m["stack_config"]["choices_confirmed"].pop("seen"))   # a yes recorded before the marks existed
        same = self.run_("record", "--choice", "tracker", "--answer", "github", "--asked", "Domanda tracker?", "--option", "github=opzione github",
                         "--option", "linear=opzione linear", "--user-said", "sì")
        self.assertNotIn("does not hold", same.stderr)                              # the same record: nothing falls
        r = self.run_("record", "--choice", "velocity", "--answer", "12", "--asked", "Quanto lavoro?", "--user-said", "dodici punti")
        self.assertIn("does not hold any more for: velocity.", r.stderr)
        self.assertEqual(choices.changed(self.meta()), ["velocity"])
        self.assertIn("confirmed the recap: velocity.", choices.verify(self.root, self.meta())[1])
        recap = self.run_("recap").stdout
        self.assertLess(recap.index("### How much work"), recap.index("## Already confirmed, and not changed"))
        self.assertIn("- Where the work is managed: github", recap)
        self.assertNotIn("Domanda tracker?", recap)
        r = self.call("git_flow.py", "decide", self.root, "--model", "free", "--asked", "Git flow o liberi?", "--option", "git-flow=Git flow", "--option", "free=Liberi", "--user-said", "liberi")
        self.assertIn("does not hold any more for: git.", r.stderr, r.stdout)
        self.change(lambda m: m.update(phase="module_added"))
        self.assertIn("changed after the user's yes on the recap: velocity, git", self.call("show_state.py", self.root).stdout)
        self.assertEqual(self.run_("confirm", "--user-said", "ok").returncode, 0)
        self.assertEqual(choices.changed(self.meta()), [])

    def test_an_older_project_keeps_what_the_user_was_shown_and_nothing_else(self) -> None:
        """2026-12-31, mini shop: "Sì, vanno bene tutte" on the choices as they were. No record could hold it, and `list` said never asked."""
        text = "Le scelte di base. Prodotto: app web. Lavoro: su GitHub. Contenuti: nessun CMS. Vanno bene?"
        app, tracker, cms = "app=web=Prodotto: app web.", "tracker=github=Lavoro: su GitHub.", "cms=none=Contenuti: nessun CMS."
        self.change(lambda m: m["stack"].update(framework="next", agent=None))
        keep = lambda *rows, how=("--asked", text, "--user-said", "Sì, vanno bene tutte"): self.run_("keep", *(x for r in rows for x in ("--shown", r)), *how)
        self.change(lambda m: (m.update(created_at="2026-12-31T00:00:00Z"), m["stack_config"].pop("steps", None)))
        self.assertIn("started with the list", keep(tracker).stderr)            # a new project is asked, with every option
        self.change(lambda m: m.update(created_at="2026-12-28T10:00:00Z"))
        for bad, why in (("plan-scope=first_version=Piano: prima versione", "did not read"), ("tracker=linear=Lavoro: su GitHub.", "the project says 'github'"),
                         ("residency=eu=Lavoro: su GitHub.", "one of app"), ("agent-authority=none=Lavoro: su GitHub.", "one of app"), ("tracker=github=GitHub.", "is not the line")):
            r = keep(app, bad)
            self.assertEqual(r.returncode, 1, bad)
            self.assertIn(why, r.stderr)
        self.assertNotIn("app", self.meta()["stack_config"]["choices"])          # all of them or none
        self.assertEqual(keep(app, tracker, how=("--asked", text)).returncode, 1)
        self.assertEqual(self.run_("record", "--choice", "other: scelte di base", "--answer", "come sono", "--asked", text, "--option", "ok=Vanno bene", "--option", "no=Qualcosa cambia",
                                   "--user-said", "Sì, vanno bene tutte", "--decided-at", "2026-12-31").returncode, 0)
        r = keep(app, tracker, cms, how=("--from", "other: scelte di base"))
        self.assertEqual(r.returncode, 0, r.stderr)
        row = self.meta()["stack_config"]["choices"]["tracker"]
        self.assertEqual((row["answer"], row["user_said"], row["decided_at"], "asked" in row), ("github", "Sì, vanno bene tutte", "2026-12-31", False))
        left = self.left()
        for c in ("app: ", "tracker: ", "cms: "):
            self.assertNotIn(c, left)
        for c in ("residency: ", "forms: ", "access: "):
            self.assertIn(c, left)                                              # not in the message: still to ask
        self.assertIn("no alternative shown", self.run_("list").stdout)
        recap = self.run_("recap").stdout
        self.assertIn("«Lavoro: su GitHub.»", recap)
        self.assertIn("You were shown no alternative. It could also be: linear · jira", recap)
        self.assertEqual(self.record("tracker", "github", "github", "linear"), 0)
        self.assertIn("already asked", keep(tracker).stderr)
        self.change(lambda m: m["tracker"].update(provider="linear"))
        self.assertIn("tracker: the user's answer is 'github'", self.left())     # and it follows the project like the others

    def test_an_agent_chosen_later_opens_the_questions_it_changes(self) -> None:
        self.web()
        self.run_("confirm", "--user-said", "ok")
        self.change(lambda m: m["stack"].update(agent="eve"))
        self.record("agent", "eve", "eve", "none")
        for text in ("shape: ", "agent-authority: whose agent may use the interface, and what it may do — ask again: agent was none, now it is eve",
                     "services: login, database, payments and hosting — ask again"):
            self.assertIn(text, self.left())
        self.assertNotIn("access: ", self.left())
        self.assertEqual(self.run_("record", "--choice", "services", "--answer", "neon", "--user-said", "il database su Neon", "--unprompted", "https://x.y/z").returncode, 1)
        self.assertEqual(self.record("services", "neon e AI Gateway"), 0)
        self.assertNotIn("services: ", self.left())
        self.change(lambda m: m["stack_config"].update(service_picks={"database": {"name": "neon"}}))
        self.assertIn("eve needs an AI provider", self.left())
        self.change(lambda m: m["stack_config"]["service_picks"].update(ai={"name": "gateway"}))
        self.assertNotIn("services: ", self.left())
        self.change(lambda m: m.update(phase="module_added"))              # with code it is said, and stops nothing
        out = self.call("show_state.py", self.root).stdout
        self.assertIn("Nothing is blocked", out)
        self.assertIn("agent-authority: ", out)

    def test_the_recap_opens_with_the_data_that_leaves_the_eu(self) -> None:
        """2026-12-30: Resend was recorded as `eu`. It sends from there, and keeps accounts, addresses and logs in the US."""
        pick = lambda service, name, region, *also: self.call("data_residency.py", "pick", self.root, "--service", service, "--name", name, "--region", region,
                                                              "--asked", "Quale?", "--option", f"{name}=A", "--option", "altro=B", "--user-said", "il primo", *also)
        self.assertIn("nobody checked", pick("email", "resend", "eu-west-1").stdout)
        self.assertIn("email, resend: nobody checked", self.run_("recap").stdout)
        self.assertEqual(pick("email", "resend", "eu-west-1", "--also", "gli account").returncode, 1)
        pick("email", "resend", "eu-west-1", "--also", "accounts, addresses and logs=us-east-1")
        pick("hosting", "vercel", "fra1", "--also", "none")
        pick("ai", "gateway", "")
        out = self.run_("recap").stdout
        head = out[:out.index("## The other choices")]
        for text in ("You chose the EU", "email, resend: accounts, addresses and logs in us-east-1", "ai, gateway: in a region that is not known"):
            self.assertIn(text, head)
        self.assertNotIn("hosting", head)
        self.assertIn("resend (eu-west-1); accounts, addresses and logs: us-east-1", out)
        self.change(lambda m: m["stack"].update(data_residency="none"))
        self.assertNotIn("You chose the EU", self.run_("recap").stdout)

    def test_one_option_can_hold_two_answers(self) -> None:
        go = lambda answer, *options: self.run_("record", "--choice", "access", "--answer", answer, "--asked", "Come si entra?", "--user-said", "la seconda",
                                                *(x for o in options for x in ("--option", o))).returncode
        both = "passkey,email-code=Codice via email, più passkey"
        self.assertEqual(go("email-code,passkey", "email-code=Solo codice", both), 0)
        labels = [o["label"] for o in self.meta()["stack_config"]["choices"]["access"]["asked"]["options"]]
        self.assertEqual(labels, ["Solo codice", "Codice via email, più passkey"])
        self.assertEqual(go("passkey", "email-code=Solo codice", both), 1)                 # passkey alone was not offered
        self.assertEqual(go("email-code,passkey", "email-code=Solo codice", "passkey,sms=Altro"), 1)

    def test_accounts_bring_the_question_of_the_minimum_age(self) -> None:
        """2026-12-30: an app open to everybody, `minors` answered no, and nobody had asked from what age one can sign up."""
        self.settle()                                                              # no account in any story
        self.assertNotIn("minimum-age", self.left())
        self.record("access", "passkey", "passkey", "password")
        self.assertIn("minimum-age: the minimum age to sign up — never asked", self.left())
        self.assertEqual([self.record("minimum-age", x) for x in ("adulti", "18", "none", "open")], [1, 0, 0, 0])
        self.assertNotIn("minimum-age", self.left())
        self.assertIn("Still to settle, before anybody can sign up", self.run_("recap").stdout)

    def test_every_sentence_has_its_other_answers_beside(self) -> None:
        """2026-12-30: `stages` was in the recap with the user's sentence and nothing to compare it with."""
        self.change(lambda m: m["stack"].update(auth="better-auth"))
        for c, (_, keys, _) in choices.CHOICES.items():
            if not keys:
                self.assertIn(c, choices.ALSO)
                self.run_("record", "--choice", c, "--answer", "18", "--user-said", "una frase intera di prova", "--unprompted", "https://x.y/z")
        out = self.run_("recap").stdout
        self.assertEqual(out.count("It could also be: "), len(set(choices.ALSO) & set(choices.CHOICES)))
        self.assertIn("no stop at all", out)

    def test_an_answer_outside_the_list_has_a_place(self) -> None:
        for bad in ("rimborsi", "other: ", "other: a, b", "other: minimum age", "other: Git"):
            self.assertNotEqual(self.record(bad, "x"), 0, bad)
        self.settle()
        self.assertEqual(self.record("other: rimborsi", "entro 14 giorni", said="sì, 14 giorni"), 0)
        self.assertNotEqual(self.run_("skip", "--choice", "other: rimborsi", "--why", "no").returncode, 0)
        self.assertIn("other: rimborsi: entro 14 giorni — asked", self.run_("list").stdout)
        self.assertIn("### Rimborsi: entro 14 giorni", self.run_("recap").stdout)
        self.run_("confirm", "--user-said", "ok")
        self.record("other: rimborsi", "entro 30 giorni", said="meglio 30")        # changed after the yes: the user sees it again
        self.assertIn("after the user confirmed", choices.verify(self.root, self.meta())[1])

    def test_an_answer_outside_the_options_is_told_apart(self) -> None:
        go = lambda c, answer, said, out, *options: self.run_("record", "--choice", c, "--answer", answer, "--asked", "Dove?", "--user-said", said, "--outside", out,
                                                             *(x for o in options for x in ("--option", o))).returncode
        two = ("linear=Linear", "jira=Jira")
        self.assertEqual(go("tracker", "github", "ok", "ok", *two), 1)
        self.assertEqual(go("tracker", "linear", "la linear", "linear", *two), 1)                       # it was shown
        self.assertEqual(go("services", "neon", "neon", "neon"), 1)                                    # an open question
        self.assertEqual(go("tracker", "github", "meglio GitHub", "GitHub", *two), 0)
        self.assertEqual(go("access", "email-code,passkey", "la prima, e anche passkey", "passkey", "email-code=Codice", "social=Google"), 0)
        self.assertIn("answered outside the options", self.run_("list").stdout)
        self.assertEqual(self.run_("recap").stdout.count("It was not among the options: «"), 2)
        pick = ("pick", self.root, "--service", "email", "--name", "scaleway", "--region", "fr-par", "--asked", "Quale?", "--option", "resend=Resend", "--option",
                "ses=SES", "--user-said", "usiamo Scaleway")
        self.assertEqual(self.call("data_residency.py", *pick).returncode, 1)
        self.assertEqual(self.call("data_residency.py", *pick, "--outside", "Scaleway").returncode, 0)
        self.assertIn("«Scaleway» was read as this answer", self.run_("recap").stdout)

    def test_the_moment_of_an_answer_is_not_lost(self) -> None:
        at = lambda: self.meta()["stack_config"]["choices"]["tracker"]["decided_at"]
        self.record("tracker", "github", "github", "linear", said="il primo")
        self.change(lambda m: m["stack_config"]["choices"]["tracker"].update(decided_at="2026-12-01T10:00:00Z"))
        self.record("tracker", "github", "github", "linear", "jira", said="il primo")      # the same answer, recorded better
        self.assertEqual(at(), "2026-12-01T10:00:00Z")
        self.record("tracker", "github", "github", "linear", said="sempre GitHub")
        self.assertNotEqual(at(), "2026-12-01T10:00:00Z")
        go = ("record", "--choice", "tracker", "--answer", "github", "--asked", "Dove?", "--option", "github=A", "--option", "jira=B", "--user-said", "A", "--decided-at")
        self.assertEqual([self.run_(*go, x).returncode for x in ("ieri", "2999-01-01", "2026-12-02")], [1, 1, 0])
        self.assertEqual(at(), "2026-12-02")

    def test_residency_decided_before_the_list_is_found(self) -> None:
        self.change(lambda m: m["stack_config"].pop("choices"))
        said = [x for k in ("eu-subjects", "categories", "residency-obligations", "avoid-cloud-act") for x in ("--asked", f"{k}=d?", "--user-said", f"{k}=r")]
        self.assertEqual(self.call("data_residency.py", "decide", self.root, "--eu-subjects", "yes", "--categories", "contact", "--residency-obligations", "no",
                                   "--avoid-cloud-act", "no", *said).returncode, 0)
        self.assertFalse(choices.strict(self.meta()))                                      # deciding it does not put an older project on the list
        self.record("tracker", "github", "github", "linear")
        self.assertNotIn("residency: ", self.left())
        self.assertIn("✓ residency: eu — asked", self.run_("list").stdout)

    def test_a_plan_of_every_version_needs_its_setting(self) -> None:
        (self.root / ".workflow/PRD.md").write_text("## User stories (0.2.0) — forecast\n")
        self.assertIn("scrum.plan_scope says first_version", self.left())
        self.change(lambda m: m.update(phase="module_added"))
        self.assertIn("scrum.plan_scope says first_version", self.call("show_state.py", self.root).stdout)
        self.change(lambda m: m.setdefault("scrum", {}).update(plan_scope="full"))
        self.assertNotIn("says first_version", self.left())
        self.assertIn("never asked (the project says full)", self.left())

    def test_the_configuration_of_the_app_needs_its_own_yes(self) -> None:
        # fitness game, 2026-12-30: an agent confirmed it in the user's place, and nothing in the project said so
        self.change(lambda m: m["stack"].update(framework="next", ui="shadcn", agent=None))
        gate = lambda: self.call("scaffold_config.py", self.root)  # noqa: E731
        yes = ("record", "--choice", "scaffold", "--answer", "confirmed", "--option", "confirmed=Confermo", "--option", "changes=Cambio qualcosa",
               "--user-said", "confermo", "--asked")
        whole = "Creo l'app così: next, shadcn, primitivi base, colore neutral, icone lucide, navigazione istantanea accesa. Confermi?"
        self.assertIn("ui_base, instant_navigation: still to decide", self.run_(*yes, whole).stderr)
        self.change(lambda m: m["stack"].update(ui_base="base", instant_navigation=True))
        r = self.run_(*yes, "Confermi la configurazione?")
        self.assertEqual(r.returncode, 1)
        self.assertIn("icon_library=lucide", r.stderr)                 # the user confirms what they read
        self.assertEqual(gate().returncode, 1)
        self.assertEqual(self.run_(*yes, whole).returncode, 0)
        self.assertEqual(gate().returncode, 0, gate().stdout)
        self.assertIn("icon_library lucide", self.run_("recap").stdout)
        self.change(lambda m: m["stack"].update(icon_library="lucide", rtl=False))   # the defaults, written out: nothing changed
        self.assertEqual(gate().returncode, 0)
        self.change(lambda m: m["stack"].update(ui_base="radix"))
        self.assertIn("ui_base was base, now it is radix", gate().stdout)
        for wrong in (("--answer", "changes"), ("--unprompted", "https://x.test/1")):
            args = [*yes, whole]
            args[3:5] = wrong if wrong[0] == "--answer" else ["--answer", "confirmed", *wrong]
            self.assertEqual(self.run_(*args).returncode, 1, wrong)

    def test_the_library_is_read_in_the_question_as_a_person_writes_it(self) -> None:
        """2027-01-01 (Officina3D): only the exact text "ui-sdk" was taken."""
        import scaffold_config
        why = lambda ui, q, **more: scaffold_config.refusal({"stack": {"framework": "next", "ui": ui, "instant_navigation": True, **more}}, q)  # noqa: E731
        own = {"ui_registry": {"namespace": "@ui-agent", "url": "https://x.y/r/{name}.json"}}
        for ui, q, more in (("ui-sdk", "Next.js con UI SDK", {}), ("ui-sdk", "next, ui-sdk", {}), ("ui-sdk", "Next.js, componenti di ui-agent", own),
                            ("mui", "Next.js e Material UI", {}), ("base-ui", "Next.js, Base UI", {})):
            self.assertIsNone(why(ui, q, **more), q)
        for ui, q, more in (("ui-sdk", "Next.js, confermi?", own), ("ui-sdk", "Next.js, componenti di ui-agent", {}), ("ui-sdk", "Next.js con shadcn", own)):
            self.assertIn("ui=ui-sdk", why(ui, q, **more), q)

    def test_the_configuration_is_asked_after_the_recap_and_does_not_reopen_it(self) -> None:
        self.change(lambda m: m["stack"].update(ui_base="base", instant_navigation=True))
        self.settle()
        self.run_("confirm", "--user-said", "tutto giusto")
        web = lambda m: m["stack"].update(framework="next", ui="mui")  # noqa: E731
        meta = self.meta()
        web(meta)
        self.assertNotIn("scaffold", " ".join(choices.problems(meta, self.root)))
        before = choices.digest(meta)
        meta["stack_config"]["choices"]["scaffold"] = {"answer": "confirmed", "user_said": "ok"}
        self.assertEqual(choices.digest(meta), before)
        import scaffold_config
        del meta["stack_config"]["choices"]["scaffold"]
        self.assertFalse(scaffold_config.verify(self.root, meta)[0])
        del meta["stack_config"]["choices"]
        self.assertTrue(scaffold_config.verify(self.root, meta)[0], "a project older than the list is not stopped")

    def test_the_first_web_code_waits_for_that_yes(self) -> None:
        self.change(lambda m: m["stack"].update(framework="next", ui="mui", agent=None, design_lint="none", instant_navigation=True))
        self.change(lambda m: m["stack_config"].update(design_lint_reason="t", handmade_ui_check_reason="t"))
        self.assertIn("configuration the app is created with was never confirmed", self.door().stderr)
        self.assertEqual(self.run_("record", "--choice", "scaffold", "--answer", "confirmed", "--asked", "next, mui, navigazione istantanea. Confermi?",
                                   "--option", "confirmed=Confermo", "--option", "changes=Cambio", "--user-said", "ok").returncode, 0)
        self.assertNotIn("configuration the app", self.door().stderr)

    def test_an_older_project_is_not_stopped(self) -> None:
        self.change(lambda m: m["stack_config"].pop("choices"))
        self.assertIn("Nothing is blocked", self.call("show_state.py", self.root).stdout)
        self.assertEqual(self.door().returncode, 0)
        self.assertNotIn("Choices:", self.call("show_state.py", self.root).stdout)   # there is code now

    def test_the_seven_questions_never_asked_on_a_real_project(self) -> None:
        """2026-12-30: seven planned questions were assumed with the user there, and show_state.py said nothing."""
        self.change(lambda m: (m.update(phase="idea_captured"), m["stack_config"].pop("choices"), m["stack"].update(framework="next", agent=None)))
        out = self.call("show_state.py", self.root).stdout
        for c in ("residency", "measurement", "forms", "access", "agent", "scope-rule", "plan-scope", "stages", "velocity"):
            self.assertIn(f"✗ {c}: ", out)
        self.run_("record", "--choice", "agent", "--answer", "none", "--assumed", "no need seen")
        out = self.call("show_state.py", self.root).stdout
        self.assertIn("agent: none — ASSUMED, nobody was asked", out)
        self.assertIn("refused until", out)                                          # one record puts it on the list


if __name__ == "__main__":
    unittest.main()
