"""Two branches that each recorded something join without a hand-made meta.json, and a real disagreement stops.

    cd dev-flow/scripts && python3 -m unittest test_meta_merge -v

Why this exists: with three pull requests open together (fitness game, 2026-12-30) `.workflow/meta.json` conflicted at
every one, because each write changes `updated_at`, `meta_digest` and the end of `history`. Each time someone joined
the JSON by hand. The tests run real git merges.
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
import meta_io  # noqa: E402
import meta_merge  # noqa: E402

START = {"project_name": "Shop", "phase": "page_generated", "updated_at": "2026-12-01T10:00:00Z",
         "stack": {"framework": "next", "ui": "shadcn", "db": None, "locales": ["en", "it"]}, "stack_config": {},
         "tracker": {"provider": "github", "issue_map": {"k1": "#1"}, "last_synced_at": "2026-12-01T09:00:00Z"},
         "artifacts": {}, "history": [{"skill": "init", "ran_at": "2026-12-01T10:00:00Z"}]}


def ran(skill: str, at: str, **more) -> dict:
    return {"skill": skill, "ran_at": at, **more}


class Repo(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.path = self.root / ".workflow" / "meta.json"
        self.path.parent.mkdir()
        self.git("init", "-q", "-b", "main")
        for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.hooksPath", "/dev/null")):
            self.git("config", k, v)
        self.write(START)
        self.commit("start")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def write(self, meta: dict, **kw) -> None:
        meta_io.write_json(self.path, json.loads(json.dumps(meta)), **kw)

    def commit(self, text: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", text)

    def meta(self) -> dict:
        return meta_io.read_meta(self.path)

    def script(self, name: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(HERE / name), str(self.root), *args], capture_output=True, text=True)

    def clash(self, ours, theirs, how: str = "merge") -> None:
        """Two branches from the same commit, each with its change, joined until git stops."""
        for branch, change in (("theirs", theirs), ("ours", ours)):
            self.git("checkout", "-q", "-b", branch, "main")
            meta = self.meta()
            checked = change(meta)
            self.write(meta, phase_checked=checked)
            self.commit(branch)
        self.assertNotEqual(self.git(how, "theirs", ok=False).returncode, 0, "git joined it alone: the test proves nothing")

    def join(self, *args: str, code: int = 0) -> str:
        before = self.path.read_text()
        r = self.script("meta_merge.py", *args)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        if code:
            self.assertEqual(self.path.read_text(), before)
            self.assertIn(".workflow/meta.json", self.git("ls-files", "-u").stdout)
        else:
            self.assertEqual(self.git("ls-files", "-u").stdout, "")
            self.assertFalse(meta_io.edited_outside(self.meta()))
        return r.stdout + r.stderr


class Joined(Repo):
    def test_two_steps_recorded_by_the_real_script(self) -> None:
        for branch in ("theirs", "ours"):
            self.git("checkout", "-q", "-b", branch, "main")
            r = self.script("update_meta.py", "append-history", "--skill", f"from-{branch}")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.commit(branch)
        self.assertNotEqual(self.git("merge", "theirs", ok=False).returncode, 0)
        self.join()
        self.assertEqual({h["skill"] for h in self.meta()["history"]}, {"init", "from-theirs", "from-ours"})
        self.git("commit", "-qm", "merge")
        self.assertEqual(self.script("update_meta.py", "append-history", "--skill", "after").returncode, 0)

    def test_history_is_by_date_and_a_shared_entry_counts_once(self) -> None:
        both = ran("both", "2026-12-02T09:00:00Z")
        self.clash(lambda m: m["history"].extend([both, ran("late", "2026-12-04T00:00:00+00:00")]),
                   lambda m: m["history"].extend([both, ran("early", "2026-12-03T00:00:00Z")]))
        self.join()
        self.assertEqual([h["skill"] for h in self.meta()["history"]], ["init", "both", "early", "late"])

    def test_separate_choices_and_maps_are_all_kept(self) -> None:
        def ours(m):
            m["stack"]["db"] = "neon-drizzle"
            m["tracker"]["issue_map"]["k2"] = "#2"
            m["tracker"]["last_synced_at"] = "2026-12-05T00:00:00Z"
            m["unknown_to_us"] = {"a": 1}

        def theirs(m):
            m["stack"]["maps"] = "mapcn"
            m["tracker"]["issue_map"]["k3"] = "#3"
            m["tracker"]["last_synced_at"] = "2026-12-04T00:00:00Z"
        self.clash(ours, theirs)
        self.join()
        m = self.meta()
        self.assertEqual((m["stack"]["db"], m["stack"]["maps"]), ("neon-drizzle", "mapcn"))
        self.assertEqual(m["tracker"]["issue_map"], {"k1": "#1", "k2": "#2", "k3": "#3"})
        self.assertEqual(m["tracker"]["last_synced_at"], "2026-12-05T00:00:00Z")
        self.assertEqual(m["unknown_to_us"], {"a": 1})

    def test_a_rebase(self) -> None:
        self.clash(lambda m: m["history"].append(ran("a", "2026-12-02T00:00:00Z")),
                   lambda m: m["history"].append(ran("b", "2026-12-03T00:00:00Z")), how="rebase")
        self.join()
        self.assertEqual([h["skill"] for h in self.meta()["history"]], ["init", "a", "b"])

    def test_the_project_in_a_subfolder_of_the_repository(self) -> None:
        self.git("mv", ".workflow", "app-workflow")
        (self.root / "app").mkdir()
        self.git("mv", "app-workflow", "app/.workflow")
        self.git("commit", "-qm", "move")
        self.root = self.root / "app"
        self.path = self.root / ".workflow" / "meta.json"
        self.clash(lambda m: m["history"].append(ran("a", "2026-12-02T00:00:00Z")),
                   lambda m: m["history"].append(ran("b", "2026-12-03T00:00:00Z")))
        self.join()
        self.assertEqual(len(self.meta()["history"]), 3)

    def test_a_later_audit_stands_and_the_accepted_risks_of_both_stay(self) -> None:
        def audit(at, reason):
            return lambda m: m.update(security={"last_run_at": at, "findings": {"open": 1, "accepted": [{"check": reason, "reason": "ok"}]}})
        self.clash(audit("2026-12-03T00:00:00Z", "a"), audit("2026-12-02T00:00:00Z", "b"))
        self.join()
        s = self.meta()["security"]
        self.assertEqual(s["last_run_at"], "2026-12-03T00:00:00Z")
        self.assertEqual({x["check"] for x in s["findings"]["accepted"]}, {"a", "b"})

    def test_two_reviews_keep_every_finding_under_its_own_number(self) -> None:
        def review(at, mark):
            return lambda m: m.update(spec_review={"last_run_at": at, "head_sha": mark, "findings": [
                {"id": "F1", "fingerprint": mark, "summary": mark, "resolution": "open"}]})
        self.clash(review("2026-12-03T00:00:00Z", "mine"), review("2026-12-02T00:00:00Z", "main"))
        self.assertIn("F2", self.join())
        r = self.meta()["spec_review"]
        self.assertEqual(r["head_sha"], "mine")
        self.assertEqual({(f["id"], f["fingerprint"]) for f in r["findings"]}, {("F1", "main"), ("F2", "mine")})

    def test_the_reviews_of_two_changes_stay_two(self) -> None:
        def review(branch, at, level, earlier=()):
            return lambda m: m.update(spec_review={"last_run_at": at, "branch": branch, "head_sha": branch, "level": level, "findings": [
                {"id": "F1", "fingerprint": branch, "summary": branch, "resolution": "open"}], "earlier": [{"branch": x, "head_sha": x, "level": 2} for x in earlier]})
        self.clash(review("a", "2026-12-02T00:00:00Z", 3, ("x", "y")), review("b", "2026-12-03T00:00:00Z", 1, ("x",)))
        self.join()
        r = self.meta()["spec_review"]
        self.assertEqual((r["branch"], r["level"], [f["id"] for f in r["findings"]]), ("b", 1, ["F1"]))
        self.assertEqual({e["branch"]: e["level"] for e in r["earlier"]}, {"x": 2, "y": 2, "a": 3})
        self.assertNotIn("earlier", next(e for e in r["earlier"] if e["branch"] == "a"))

    def test_a_skipped_review_that_is_newer_is_not_hidden_by_an_older_one(self) -> None:
        self.clash(lambda m: m.update(spec_review={"last_run_at": None, "closed_at": "2026-12-01T00:00:00Z",
                                                   "skipped": {"at": "2026-12-04T00:00:00Z", "quote": "salta"}}),
                   lambda m: m.update(spec_review={"last_run_at": "2026-12-03T00:00:00Z"}))
        self.join()
        self.assertEqual(self.meta()["spec_review"]["skipped"]["quote"], "salta")

    def test_answers_of_both_sides_stay_and_the_recap_is_asked_again(self) -> None:
        def answer(choice, at):
            def change(m):
                m["stack_config"]["choices"] = {choice: {"answer": "none", "user_said": "no", "decided_at": at}}
                m["stack_config"][choices.CONFIRMED] = {"user_said": "ok", "digest": choices.digest(m), "at": at}
            return change
        self.clash(answer("cms", "2026-12-02T00:00:00Z"), answer("agent", "2026-12-03T00:00:00Z"))
        self.join()
        config = self.meta()["stack_config"]
        self.assertEqual(set(config["choices"]), {"cms", "agent"})
        self.assertNotEqual(config[choices.CONFIRMED]["digest"], choices.digest(self.meta()))

    def test_nothing_in_conflict(self) -> None:
        self.assertIn("nothing to do", self.join())


class Phase(Repo):
    def test_one_side_moved_it(self) -> None:
        def ours(m):
            m["phase"] = "module_added"
            return "module_added"
        self.clash(ours, lambda m: m["history"].append(ran("b", "2026-12-03T00:00:00Z")))
        self.join()
        m = self.meta()
        self.assertEqual((m["phase"], meta_io.checked_phase(m)), ("module_added", "module_added"))

    def test_both_moved_it_the_gates_decide_the_further_one(self) -> None:
        def to(phase):
            def change(m):
                m["phase"] = phase
                return phase
            return change
        self.clash(to("deployed"), to("module_added"))
        self.assertIn("set-phase deployed", self.join())
        self.assertEqual(self.meta()["phase"], "module_added")

    def test_a_phase_typed_by_hand_is_not_laundered(self) -> None:
        self.clash(lambda m: m.update(phase="deployed"), lambda m: m["history"].append(ran("b", "2026-12-03T00:00:00Z")))
        self.join()
        self.assertEqual(meta_io.checked_phase(self.meta()), "page_generated")

    def test_one_side_went_back_on_purpose(self) -> None:
        def to(phase):
            def change(m):
                m["phase"] = phase
                return phase
            return change
        self.clash(to("scaffolded"), to("module_added"))
        self.assertIn("\nphase\n", self.join(code=1))
        self.join("--take", "phase=ours")
        m = self.meta()
        self.assertEqual((m["phase"], meta_io.checked_phase(m)), ("scaffolded", "scaffolded"))


class Artifacts(Repo):
    def test_the_entry_of_the_file_that_is_there(self) -> None:
        file = self.root / "registry.json"

        def entry(text, at):
            def change(m):
                file.write_text(text)
                m["artifacts"]["registry.json"] = {"sha256": meta_merge.sha256_file(file), "produced_at": at}
            return change
        self.clash(entry("ours", "2026-12-02T00:00:00Z"), entry("theirs", "2026-12-03T00:00:00Z"))
        file.write_text("ours")
        self.git("add", "registry.json")
        self.assertNotIn("record-artifact", self.join())
        self.assertEqual(self.meta()["artifacts"]["registry.json"]["produced_at"], "2026-12-02T00:00:00Z")

    def test_a_file_neither_side_recorded_is_said(self) -> None:
        def entry(sha):
            return lambda m: m["artifacts"].update({"x": {"sha256": sha, "produced_at": "2026-12-02T00:00:00Z"}})
        self.clash(entry("1"), entry("2"))
        self.assertIn("record-artifact", self.join())


class Stops(Repo):
    def test_the_same_choice_changed_on_both_sides(self) -> None:
        self.clash(lambda m: m["stack"].update(db="neon-drizzle"), lambda m: m["stack"].update(db="supabase"))
        said = self.join(code=1)
        for x in ("stack.db", "neon-drizzle", "supabase", "ask"):
            self.assertIn(x, said)
        self.join("--take", "stack.db=theirs")
        self.assertEqual(self.meta()["stack"]["db"], "supabase")

    def test_a_decision_is_never_made_of_two_halves(self) -> None:
        def decide(m, **more):
            m["stack_config"]["ui_decision"] = {"ui": "shadcn", "user_said": "ok", "decided_at": "2026-12-02T00:00:00Z", **more}
        self.clash(lambda m: decide(m, user_said="sì, shadcn"), lambda m: decide(m, delegated="fits"))
        said = self.join(code=1)
        self.assertIn("\nstack_config.ui_decision\n", said)
        self.join("--take", "stack_config.ui_decision=ours")
        self.assertNotIn("delegated", self.meta()["stack_config"]["ui_decision"])

    def test_the_same_decision_at_two_times_is_not_a_disagreement(self) -> None:
        def decide(at):
            return lambda m: m["stack_config"].update(git_flow={"model": "free", "user_said": "free", "decided_at": at})
        self.clash(decide("2026-12-02T00:00:00Z"), decide("2026-12-03T00:00:00Z"))
        self.join()
        self.assertEqual(self.meta()["stack_config"]["git_flow"]["decided_at"], "2026-12-03T00:00:00Z")

    def test_removed_here_and_changed_there(self) -> None:
        self.clash(lambda m: m["stack"].pop("ui"), lambda m: m["stack"].update(ui="mui"))
        self.assertIn("(not there)", self.join(code=1))
        self.join("--take", "stack.ui=ours")
        self.assertNotIn("ui", self.meta()["stack"])

    def test_a_list_it_does_not_know(self) -> None:
        self.clash(lambda m: m["stack"].update(locales=["it", "en"]), lambda m: m["stack"].update(locales=["en", "it", "fr"]))
        self.assertIn("stack.locales", self.join(code=1))

    def test_two_different_releases_with_the_same_number(self) -> None:
        def release(feature):
            return lambda m: m.update(release={"enabled": True, "releases": [{"id": "REL-1", "feature": feature}]})
        self.clash(release("US-1"), release("US-2"))
        self.assertIn("release.releases[REL-1]", self.join(code=1))

    def test_take_refuses_what_is_not_in_conflict(self) -> None:
        self.clash(lambda m: m["stack"].update(db="a"), lambda m: m["stack"].update(db="b"))
        self.join("--take", "stack.db=ours", "--take", "stack.ui=ours", code=2)
        self.join("--take", "stack.db", code=2)

    def test_a_newer_contract(self) -> None:
        self.clash(lambda m: m["stack"].update(db="a"), lambda m: m["stack"].update(db="b"))
        blob = json.dumps({**START, "contract_version": 99})
        sha = subprocess.run(["git", "-C", str(self.root), "hash-object", "-w", "--stdin"], input=blob, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "-C", str(self.root), "update-index", "--index-info"], text=True, check=True,
                       input=f"100644 {sha} 3\t.workflow/meta.json\n")
        self.assertIn("newer dev-flow contract", self.join(code=2))


class OtherScripts(Repo):
    def test_they_name_the_way_out_instead_of_git_checkout(self) -> None:
        self.clash(lambda m: m["stack"].update(db="a"), lambda m: m["stack"].update(db="b"))
        r = self.script("update_meta.py", "append-history", "--skill", "x")
        self.assertEqual(r.returncode, 2)
        self.assertIn("meta_merge.py", r.stderr)
        self.assertNotIn("git checkout", r.stderr)


if __name__ == "__main__":
    unittest.main()
