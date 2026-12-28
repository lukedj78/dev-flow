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
        public = next(x for x in text.splitlines() if x.startswith("for a public"))
        for secret in ("receipt", "session.ts", "fix", "high"):
            self.assertNotIn(secret, public)

    def test_no_answer_and_a_partial_one_are_never_a_pass(self):
        for gate, want in ((2, 2), (4, 4), (99, 2)):
            code, text = self.go(gate, reply=None)
            self.assertEqual(code, want)
            self.assertIn("not completed", text)

    def test_the_next_one_knows_how_long_it_took(self):
        self.go(0)
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        with self.answers(0):
            self.assertIn("from the last 1 here", self.run_it("start", "--base", "main", "--out", str(self.out))[1])

    def test_never_inside_the_repository(self):
        self.commit({"lib/session.ts": "x"})
        with self.answers(0):
            self.assertEqual(self.run_it("start", "--base", "main", "--out", str(self.root / "report"))[0], 2)

    def test_finish_without_a_start(self):
        self.assertEqual(self.run_it("finish", "--out", str(self.out))[0], 2)

    def test_the_key_does_not_change_with_the_words_or_the_line(self):
        again = {**self.HOLE, "title": "Receipts have no owner check", "line": 9}
        self.assertEqual(cr.keyed([self.HOLE])[0][0], cr.keyed([again])[0][0])
        two = [k for k, _ in cr.keyed([self.HOLE, again])]
        self.assertEqual(two[1], two[0] + "-2")
        self.assertRegex(two[0], r"^audit/[0-9a-f]{12}$")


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
