"""Tests for change_review.py. Real git repositories in temp folders; Cloudflare's scripts are replaced by answers.

    cd app-security/scripts && python3 -m unittest test_change_review -v

What must hold: a delicate change is picked and a page of text is not; a pull request cannot switch off its own review;
a review that did not run is never a pass; the public line does not say what was found.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import change_review as cr  # noqa: E402


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.out = Path(tmp.name) / "app", Path(tmp.name) / "out"
        self.root.mkdir()
        for p in (mock.patch.object(cr, "CACHE", Path(tmp.name) / "cache"), mock.patch.object(cr, "skill", lambda: Path("skill"))):
            p.start()
            self.addCleanup(p.stop)
        self.git("init", "-q", "-b", "main")
        self.commit({"README.md": "hello"}, f"@{int(time.time()) - 2 * 86400} +0000")
        self.git("checkout", "-q", "-b", "change")

    def git(self, *args: str, when: str | None = None) -> str:
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        if when:
            env |= {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        return subprocess.run(["git", *args], cwd=self.root, env=env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, files: dict, when: str | None = None) -> None:
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x", when=when)

    def run_it(self, *args: str) -> tuple[int, str]:
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            code = cr.main([*args, "--root", str(self.root)])
        return code, text.getvalue()

    def answers(self, code: int, findings=()):
        """Cloudflare's scripts: the packet is built, the gate gives `code`."""
        def node(script, *args):
            if script.name == "gate.cjs":
                Path(args[args.index("--json") + 1]).write_text(json.dumps({"findings": list(findings)}), encoding="utf-8")
                return subprocess.CompletedProcess([], code, "", "")
            return subprocess.CompletedProcess([], 0, "", "")
        return mock.patch.object(cr, "node", node)


class Pick(Fixture):
    def picked(self, files: dict, base: str = "main") -> int:
        self.commit(files)
        return self.run_it("pick", "--base", base)[0]

    def test_a_delicate_path(self):
        self.assertEqual(self.picked({"app/orders/[number]/receipt/page.tsx": "export default 1"}), 0)

    def test_a_delicate_line_in_an_ordinary_file(self):
        self.assertEqual(self.picked({"lib/list.ts": "where(eq(notes.userId, id))"}), 0)

    def test_nothing_delicate(self):
        self.assertEqual(self.picked({"components/hero.tsx": '<div role="search">Ciao</div>', "docs/login.md": "x",
                                      "tests/auth.test.ts": "x", "lib/authors.ts": "export const a = 1"}), cr.NOTHING)

    def test_setup_writes_the_choice_once(self):
        path = self.root / cr.CONFIG
        path.unlink(missing_ok=True)
        self.assertEqual(self.run_it("setup")[0], 0)
        self.assertEqual(json.loads(path.read_text())["review"], "delicate")
        path.write_text('{"review": "off"}')
        self.run_it("setup")
        self.assertEqual(json.loads(path.read_text())["review"], "off")

    def test_a_new_door_in_an_ordinary_file(self):
        self.commit({"lib/server/cart.ts": "'use server'\nconst a = 1\n", "lib/plain.ts": "const a = 1\n"})
        self.git("branch", "before")
        self.commit({"lib/plain.ts": "const a = 1\nexport async function add(n: number) {}\n"})
        self.assertEqual(self.run_it("pick", "--base", "before")[0], cr.NOTHING)
        self.commit({"lib/server/cart.ts": "'use server'\nconst a = 1\nexport async function again(n: number) {}\n"})
        code, text = self.run_it("pick", "--base", "before")
        self.assertEqual((code, "the browser can call: lib/server/cart.ts" in text), (0, True), text)

    def test_a_change_cannot_switch_off_its_own_review(self):
        self.assertEqual(self.picked({cr.CONFIG: '{"review": "off"}', "lib/session.ts": "x"}), 0)

    def test_the_project_switches_it_off_or_widens_it(self):
        self.commit({cr.CONFIG: '{"review": "off"}'})
        self.git("branch", "off")
        self.assertEqual(self.picked({"lib/session.ts": "x"}, "off"), cr.NOTHING)
        self.commit({cr.CONFIG: '{"also": ["^lib/exports/"], "attack_on": "local"}'})
        self.git("branch", "wide")
        self.assertEqual(self.picked({"lib/exports/csv.ts": "export const a = 1"}, "wide"), 0)

    def test_a_broken_choice_or_a_wrong_base_is_not_a_quiet_no(self):
        self.commit({cr.CONFIG: '{"review": "sometimes"}'})
        self.git("branch", "broken")
        self.assertEqual(self.picked({"lib/x.ts": "x"}, "broken"), 2)
        self.assertEqual(self.run_it("pick", "--base", "nowhere")[0], 2)


class Review(Fixture):
    HOLE = {"severity": "high", "file": "lib/session.ts", "line": 3, "cwe": "CWE-639", "title": "Anyone reads any receipt"}

    def go(self, code: int, findings=(), reply: str | None = "{}") -> tuple[int, str]:
        self.commit({"lib/session.ts": f"x{code}"})
        with self.answers(code, findings):
            started = self.run_it("start", "--base", "main", "--pr", "12", "--out", str(self.out))
            self.assertEqual(started[0], 0, started[1])
            self.assertIn("pull request 12", started[1])
            self.assertIn("sign-in and permissions", started[1])
            if reply is not None:
                (self.out / "replies" / "change.txt").write_text(reply, encoding="utf-8")
            return self.run_it("finish", "--out", str(self.out))

    def test_result_time_and_a_public_line_without_the_hole(self):
        code, text = self.go(1, [self.HOLE])
        self.assertEqual(code, 1)
        self.assertRegex(text, r"took: less than a minute \(\d+ s\)")
        self.assertNotIn("only this", text)
        public = next(x for x in self.go(0, [self.HOLE])[1].splitlines() if x.startswith("for a public"))
        for secret in ("receipt", "session.ts", "fix", "high"):
            self.assertNotIn(secret, public)

    def test_no_answer_and_a_partial_one_are_never_a_pass(self):
        for gate, want in ((2, 2), (4, 4), (99, 2)):
            code, text = self.go(gate, reply=None)
            self.assertEqual(code, want)
            self.assertNotIn("for a public pull request, only this", text)

    def test_the_next_one_knows_how_long_it_took(self):
        self.go(0)
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        with self.answers(0):
            self.assertIn("from the last 1 here", self.run_it("start", "--base", "main", "--out", str(self.out))[1])

    def test_never_inside_the_repository(self):
        self.commit({"lib/session.ts": "x"})
        with self.answers(0):
            self.assertEqual(self.run_it("start", "--base", "main", "--out", str(self.root / "report"))[0], 2)

    def test_the_model_the_project_uses_for_deep_work(self):
        self.assertEqual(cr.served(self.root)[1:], ("<model>", "medium"))
        path = self.root / ".workflow" / "meta.json"
        path.parent.mkdir(exist_ok=True)
        deep = lambda m: {"deep": {"model": m, "effort": "high"}}  # noqa: E731
        for got, want in (({"agents": {"claude": deep("a")}}, "a"), ({"agents": {"claude": deep("a"), "codex": deep("b")}}, "<model>"),
                          ({"agents": {"claude": deep("a"), "codex": deep("b")}, "second_agent": "codex"}, "b"),
                          ({"agents": {"claude": deep("inherit")}}, "<model>"), ("broken", "<model>")):
            path.write_text(json.dumps({"stack_config": {"work_levels": got}}))
            self.assertEqual(cr.served(self.root)[1], want)

    def test_finish_without_a_start(self):
        self.assertEqual(self.run_it("finish", "--out", str(self.out))[0], 2)

    def test_the_key_does_not_change_with_the_words_or_the_line(self):
        again = {**self.HOLE, "title": "Receipts have no owner check", "line": 9}
        self.assertEqual(cr.keyed([self.HOLE])[0][0], cr.keyed([again])[0][0])
        two = [k for k, _ in cr.keyed([self.HOLE, again])]
        self.assertEqual(two[1], two[0] + "-2")
        self.assertRegex(two[0], r"^audit/[0-9a-f]{12}$")


class OnGitHub(Fixture):
    """What `ready` will read, on which commit, and in words that say nothing to a stranger."""
    def setUp(self) -> None:
        super().setUp()
        self.wrote, self.comments, self.refuse = [], [], False

        def gh(path, method="GET", body=None):
            if method != "GET" and self.refuse:
                raise cr.CannotRun("403")
            if method == "PATCH":
                next(c for c in self.comments if str(c["id"]) == path.rsplit("/", 1)[1])["body"] = body
            elif method == "POST":
                self.comments.append({"id": len(self.comments), "body": body, "user": {"login": "luca"}, "author_association": "OWNER"})
            if method != "GET":
                m = cr.MARK.match(body)
                self.wrote.insert(0, {**json.loads(m.group(1)), "description": body.partition("\n")[2].partition(": ")[2]})
                return None
            if path.endswith("/permission"):
                return {"permission": "read"}
            return {"head": {"sha": self.git("rev-parse", "HEAD")}} if "/pulls/" in path else list(self.comments)
        p = mock.patch.object(cr, "gh", gh)
        p.start()
        self.addCleanup(p.stop)

    def review(self, gate: int, name: str = "lib/session.ts") -> int:
        self.commit({name: f"x{gate}{len(self.wrote)}"})
        with self.answers(gate):
            code = self.run_it("start", "--base", "main", "--repo", "o/r", "--pr", "1", "--out", str(self.out))[0]
            return code or self.run_it("finish", "--out", str(self.out))[0]

    def state(self) -> str:
        return self.wrote[0]["state"]

    def check(self) -> int:
        return cr.main(["check", "--repo", "o/r", "--pr", "1"])

    def test_every_end_is_written_and_only_a_pass_passes(self):
        words = set()
        for gate, want in ((0, "success"), (1, "failure"), (3, "failure"), (2, "failure"), (4, "failure")):
            self.review(gate)
            self.assertEqual(self.state(), want)
            self.assertEqual(self.wrote[1]["state"], "pending")
            if gate:
                words.add(self.wrote[0]["description"])
        self.assertEqual(len(words), 1)   # a hole and a broken review read the same from outside

    def test_not_needed_is_written_too(self):
        self.commit({"components/hero.tsx": "x"})
        self.assertEqual(self.run_it("start", "--base", "main", "--repo", "o/r", "--pr", "1", "--out", str(self.out))[0], cr.NOTHING)
        self.assertEqual((self.state(), self.wrote[0]["description"]), ("success", "not needed for this change."))

    def test_a_commit_after_the_review_is_not_covered(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.review(0)
            self.assertEqual(self.check(), 0)
            self.commit({"lib/x.ts": "later"})
            self.assertEqual(self.check(), 1)
            cr.main(["accept", "--repo", "o/r", "--pr", "1", "--user-said", "va bene così"])
            self.assertEqual(self.check(), 0)

    def test_one_comment_and_only_from_who_can_write(self):
        for who, role in (("eve", "NONE"), ("reader", "COLLABORATOR"), ("helper[bot]", "NONE")):
            self.comments.append({"id": len(self.comments), "user": {"login": who}, "author_association": role, "body":
                                  '<!-- security-review {"sha": "%s", "state": "success"} -->' % self.git("rev-parse", "HEAD")})
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.check(), 1)
            self.review(1)
            self.review(0)
        self.assertEqual(len(self.comments), 4)

    def test_a_status_that_cannot_be_written_is_said(self):
        self.refuse = True
        self.commit({"lib/session.ts": "x"})
        with self.answers(0):
            self.assertIn("NOT written on GitHub", self.run_it("start", "--base", "main", "--repo", "o/r", "--pr", "1", "--out", str(self.out))[1])

    def test_the_night_and_whole_files_hold_no_merge(self):
        self.commit({"lib/x.ts": "x"})
        with self.answers(0):
            self.run_it("start", "--night", "--repo", "o/r", "--out", str(self.out))
            self.run_it("start", "--files", "lib/x.ts", "--repo", "o/r", "--out", str(self.out))
        self.assertEqual(self.wrote, [])


class SecondLook(Fixture):
    def test_a_false_alarm_goes_through_a_second_agent(self):
        seen = []

        def node(script, *args):
            if script.name == "gate.cjs":
                seen.append(args)
                Path(args[args.index("--json") + 1]).write_text('{"findings": []}')
                return subprocess.CompletedProcess([], 0 if "--verdicts" in args else 3, "", "")
            return subprocess.CompletedProcess([], 0, "", "")
        self.commit({"lib/session.ts": "x"})
        with mock.patch.object(cr, "node", node):
            self.run_it("start", "--base", "main", "--out", str(self.out))
            (self.out / "replies" / "change.txt").write_text("{}")
            code, text = self.run_it("finish", "--out", str(self.out))
            self.assertEqual((code, "a second agent" in text), (1, True))
            self.assertIn("--check-packet", seen[0])
            (self.out / "replies" / "verify.txt").write_text("{}")
            self.assertEqual(self.run_it("finish", "--out", str(self.out))[0], 0)
            self.run_it("start", "--base", "main", "--out", str(self.out))
        self.assertFalse((self.out / "replies" / "verify.txt").exists())   # an old verdict does not judge a new commit


class Files(Fixture):
    def test_whole_files_are_read_and_nothing_in_the_repository_moves(self):
        self.commit({"app/[id]/a.ts": "1", "app/i/a.ts": "2", "lib/b.ts": "3"})
        self.commit({"lib/b.ts": "4"})
        (self.root / "lib/b.ts").write_text("not committed")
        self.git("checkout", "-q", "--detach", "HEAD")
        before = self.git("for-each-ref") + self.git("status", "--porcelain") + self.git("rev-parse", "HEAD")
        with self.answers(0):
            code, text = self.run_it("start", "--files", "app/[id]/a.ts", "lib/b.ts", "--because", "kind: security", "--out", str(self.out))
        self.assertEqual(code, 0, text)
        self.assertIn("why: kind: security", text)
        base = json.loads((self.out / "state.json").read_text())["base"]
        self.assertEqual(self.git("diff", "--name-status", base, "HEAD").split(), ["A", "app/[id]/a.ts", "A", "lib/b.ts"])
        self.assertEqual(before, self.git("for-each-ref") + self.git("status", "--porcelain") + self.git("rev-parse", "HEAD"))

    def test_a_file_that_is_not_there(self):
        self.assertEqual(self.run_it("start", "--files", "nope.ts", "--out", str(self.out))[0], 2)

    def test_a_security_bug_is_reviewed_whatever_it_touches(self):
        self.commit({"components/hero.tsx": "x"})
        with self.answers(0):
            self.assertEqual(self.run_it("start", "--base", "main", "--out", str(self.out))[0], cr.NOTHING)
            self.assertEqual(self.run_it("start", "--base", "main", "--because", "kind: security", "--out", str(self.out))[0], 0)


class Night(Fixture):
    def test_a_day_with_nothing(self):
        self.git("checkout", "-q", "main")
        self.assertEqual(self.run_it("start", "--night", "--out", str(self.out))[0], cr.NOTHING)

    def test_what_landed_is_read_delicate_or_not(self):
        self.commit({"lib/x.ts": "export const a = 1"})
        with self.answers(0):
            code, text = self.run_it("start", "--night", "--out", str(self.out))
        self.assertEqual((code, "last 24 hours" in text), (0, True), text)
        self.assertEqual(json.loads((self.out / "state.json").read_text())["base"], self.git("rev-parse", "main"))

    def test_a_project_born_today_and_a_shallow_clone(self):
        self.git("checkout", "-q", "--orphan", "born")
        self.commit({"a.ts": "1"})
        first = self.git("rev-parse", "HEAD")
        self.commit({"b.ts": "2"})
        with self.answers(0):
            self.assertEqual(self.run_it("start", "--night", "--out", str(self.out))[0], 0)
            self.assertEqual(json.loads((self.out / "state.json").read_text())["base"], first)
            shallow = self.root.parent / "shallow"
            subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "born", f"file://{self.root}", str(shallow)], check=True)
            self.root = shallow
            code, text = self.run_it("start", "--night", "--out", str(self.out))
        self.assertEqual((code, "shallow" in text), (2, True), text)


class Pin(unittest.TestCase):
    def test_a_copy_that_is_not_the_pinned_one_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "skills" / "security-audit").mkdir(parents=True)
            (Path(d) / "skills" / "security-audit" / "SKILL.md").write_text("x")
            subprocess.run("git init -q && git add -A && git -c user.name=t -c user.email=t@example.com commit -q -m x",
                           shell=True, cwd=d, check=True)
            with mock.patch.dict(os.environ, {"SECURITY_AUDIT_HOME": d}), self.assertRaises(cr.CannotRun):
                cr.skill()


if __name__ == "__main__":
    unittest.main()
