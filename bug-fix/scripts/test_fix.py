"""Tests for fix.py: the proof on real git repositories, the gate against an in-memory GitHub."""
from __future__ import annotations

import base64
import contextlib
import copy
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fix  # noqa: E402
import triage as tr  # noqa: E402

AT = "2026-12-28T03:00:00Z"
PY = f'"{sys.executable}"'
CFG = {"auto_merge": True, "checks": ["test"], "max_logic_lines": 50, "delicate": ["*tariff*"], "method": "squash"}


class Proof(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(d.name)
        self.sh("git", "init", "-q", "-b", "main")
        self.write({"calc.py": "def add(a, b):\n    return a - b\n", "old.py": "x = 1\n"})
        self.sh("git", "switch", "-qc", "fix/1-add")

    def sh(self, *a):
        subprocess.run([*a], check=True, capture_output=True, env={
            **os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull})

    def write(self, files):
        for k, v in files.items():
            Path(k).unlink() if v is None else Path(k).write_text(v)
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-qm", "c")

    def prove(self, *shows, **kw):
        shows = shows or ("wrong sum",)
        return fix.prove("main", ["test_calc.py"], f"{PY} test_calc.py", list(shows), **kw)

    def patch(self, name, old, new):
        """A break, kept outside the repository."""
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        text = Path("calc.py").read_text()
        Path("calc.py").write_text(text.replace(old, new))
        out = Path(d.name, name)
        out.write_text(fix.git("diff"))
        fix.git("checkout", "--", "calc.py")
        return str(out)

    def test_red_without_the_fix_green_with_it_and_the_tree_comes_back(self):
        self.write({"calc.py": "from helper import plus as add\n", "helper.py": "def plus(a, b):\n    return a + b\n",
                    "old.py": None, "test_calc.py": "from calc import add\nassert add(1, 2) == 3, 'wrong sum'\n"})
        got = self.prove()
        self.assertIn("wrong sum", got["out"])
        self.assertEqual(fix.git("status", "--porcelain").strip(), "")
        self.assertTrue(Path("helper.py").exists())
        self.assertFalse(Path("old.py").exists())

    def test_a_test_that_was_already_red_is_the_proof_as_it_is(self):
        # the project's own test found the bug on the shared branch: nothing to add to it
        self.sh("git", "switch", "-q", "main")
        self.write({"test_calc.py": "from calc import add\nassert add(1, 2) == 3, 'wrong sum'\n"})
        self.sh("git", "switch", "-qc", "fix/2-add")
        self.write({"calc.py": "def add(a, b):\n    return a + b\n"})
        self.assertIn("wrong sum", self.prove()["out"])
        with self.assertRaisesRegex(tr.Refused, "already red"):
            fix.prove("main", ["test_gone.py"], f"{PY} test_calc.py", ["wrong sum"])

    def test_a_test_that_passes_anyway_proves_nothing(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n", "test_calc.py": "import calc\n"})
        with self.assertRaisesRegex(tr.Refused, "passes without the fix"):
            self.prove()
        self.assertIn("a + b", Path("calc.py").read_text())

    def test_a_fix_that_does_not_fix(self):
        self.write({"calc.py": "def add(a, b):\n    return a * b\n",
                    "test_calc.py": "from calc import add\nassert add(1, 2) == 3\n"})
        with self.assertRaisesRegex(tr.Refused, "does not pass with the fix"):
            self.prove()

    def test_red_for_another_reason_is_not_a_proof(self):
        # the fix renames the function: without it the test cannot even import
        self.write({"calc.py": "def plus(a, b):\n    return a + b\n",
                    "test_calc.py": "from calc import plus\nassert plus(1, 2) == 3, 'wrong sum'\n"})
        with self.assertRaisesRegex(tr.Refused, "never got to the test"):
            self.prove()
        with self.assertRaisesRegex(tr.Refused, "says that the test never ran"):
            self.prove("ImportError")
        self.assertIn("a + b", Path("calc.py").read_text())

    def test_a_build_that_prints_the_test_is_not_the_test(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n", "test_calc.py":
                    "from calc import add\nassert add(1, 2) == 3, 'calc.ts(1,1): error TS2554: Expected 1 arguments\\n3 | \\'wrong sum\\''\n"})
        with self.assertRaisesRegex(tr.Refused, "never got to the test"):
            self.prove()

    def test_the_title_of_the_test_is_not_what_it_says(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n", "test_calc.py": "from calc import add\n"
                    "if add(1, 2) != 3:\n    print(' FAIL  test_calc.py > adds two numbers')\n    raise SystemExit('wrong sum')\n"})
        with self.assertRaisesRegex(tr.Refused, "the title or a line of the test"):
            self.prove("adds two numbers")
        self.assertIn("wrong sum", self.prove()["out"])

    def test_the_source_of_the_test_is_not_what_it_says(self):
        # the fix adds a parameter: without it the call breaks, and Python prints the line of the test
        self.write({"calc.py": "def add(a, b, c):\n    return a + b + c\n",
                    "test_calc.py": "from calc import add\nassert add(1, 2, 0) == 3, 'wrong sum'\n"})
        with self.assertRaisesRegex(tr.Refused, "a line of the test"):
            self.prove()
        said = ("  4|   expect(add(1, 2)).toBe(3)", "> 5 | test('adds two numbers'", "____ test_adds ____", "FAILED t.py::test_adds",
                "    calc.test.mjs:3:1 › adds two numbers ────", "Adds it all")
        self.write({"test_calc.py": "'''Adds it all'''\nfrom calc import add\ntry:\n    add(1, 2, 0)\nexcept TypeError:\n"
                    f"    raise SystemExit('\\n'.join({said!r}))\n"})
        for x in ("toBe(3)", "adds two numbers", "test_adds", "Adds it all"):
            with self.assertRaisesRegex(tr.Refused, "a line of the test"):
                self.prove(x)

    def test_an_error_of_the_app_is_not_an_error_of_the_build(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n", "test_calc.py": "from calc import add\n"
                    "if add(1, 2) != 3:\n    raise SystemExit('SyntaxError: Unexpected token < in ' + 'JSON at position 0')\n"})
        self.assertIn("Unexpected token", self.prove("Unexpected token <")["out"])
        with self.assertRaisesRegex(tr.Refused, "never ran"):
            self.write({"calc.py": "def plus(a, b):\n    return a + b\n", "test_calc.py": "from calc import plus\nassert plus(1, 2) == 3\n"})
            self.prove("cannot import name 'plus'")

    def test_an_old_base_takes_out_the_fixes_of_others(self):
        old = fix.git("rev-parse", "main").strip()
        self.sh("git", "switch", "-q", "main")
        self.write({"calc.py": "def add(a, b):\n    return a + b\n"})
        self.sh("git", "switch", "-qC", "fix/3-mine")
        self.write({"old.py": "x = 2\n"})
        tip = fix.git("rev-parse", "main").strip()
        fix.fresh_base("main", tip)
        with self.assertRaisesRegex(tr.Refused, "older"):
            fix.fresh_base(old, tip)
        mine = fix.git("rev-parse", "HEAD").strip()
        self.sh("git", "switch", "-q", "main")
        self.write({"other.py": "y = 1\n"})
        self.sh("git", "switch", "-q", "fix/3-mine")
        self.sh("git", "merge", "-q", "--no-edit", "main")
        with self.assertRaisesRegex(tr.Refused, "older"):   # one of our own commits, from before main came in
            fix.fresh_base(mine, fix.git("rev-parse", "main").strip())
        fix.fresh_base("main", old)   # GitHub may know an older one than ours, after a merge into the branch
        with self.assertRaisesRegex(tr.Refused, "fetch"):
            fix.fresh_base("main", "a" * 40)

    def test_what_it_shows_is_only_in_the_failure(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n",
                    "test_calc.py": "from calc import add\nprint('adds two numbers')\nassert add(1, 2) == 3, 'wrong sum'\n"})
        with self.assertRaisesRegex(tr.Refused, "when the test passes too"):
            self.prove("adds two numbers")
        with self.assertRaisesRegex(tr.Refused, "--shows"):
            self.prove(" ")

    def test_two_commands_and_each_has_to_see_the_bug(self):
        good = "from calc import add\nassert add(1, 2) == 3, 'wrong sum'\n"
        self.write({"calc.py": "def add(a, b):\n    return a + b\n", "test_calc.py": good, "test_page.py": good.replace("wrong sum", "wrong page")})
        two = lambda: fix.prove("main", ["test_calc.py", "test_page.py"], [f"{PY} test_calc.py", f"{PY} test_page.py"], ["wrong sum", "wrong page"])  # noqa: E731
        out = two()["out"]
        self.assertIn("wrong sum", out)
        self.assertIn("wrong page", out)
        self.write({"test_page.py": "from calc import add\n"})   # it passes on the old code too
        with self.assertRaisesRegex(tr.Refused, r"passes without the fix \(.*test_page.py\) too"):
            two()

    def test_a_pause_without_a_branch_finds_what_was_written(self):
        here = Path(".")
        fix.git("update-ref", "refs/remotes/origin/main", "main")
        fix.git("reset", "-q", "--hard", "main")
        self.sh("git", "switch", "-q", "main")
        self.assertIn("not the branch of a fix", fix.written(here, True))
        self.assertEqual(fix.written(here, False), "")   # claimed, read, and nothing begun
        self.sh("git", "switch", "-qc", "fix/9-x")
        self.assertEqual(fix.written(here, True), "")
        Path("perché.test.py").write_text("x = 1\n")   # the test comes first, and nobody named it
        self.assertIn("holds work", fix.written(here, True))
        self.sh("git", "add", "-A")
        self.assertIn("holds work", fix.written(here, True))
        self.sh("git", "stash", "-q")
        self.assertIn("holds work", fix.written(here, True))
        self.sh("git", "stash", "pop", "-q")
        self.sh("git", "commit", "-qam", "c")
        self.assertIn("holds work", fix.written(here, True))
        fix.git("update-ref", "refs/remotes/origin/fix/better", "HEAD")   # pushed under another name
        self.assertIn("holds work", fix.written(here, False))
        fix.git("update-ref", "refs/remotes/origin/fix/9-x", "HEAD")
        self.assertIn("name it", fix.written(here, True))
        self.sh("git", "switch", "-q", "--detach")
        self.assertIn("no branch", fix.written(here, True))

    def test_a_test_that_passes_only_sometimes(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n", ".gitignore": "seen\n",
                    "test_calc.py": "import os\nfrom calc import add\nassert not os.path.exists('seen'), 'again'\n"
                                    "open('seen', 'w').close()\nassert add(1, 2) == 3, 'wrong sum'\n"})
        with self.assertRaisesRegex(tr.Refused, "1 times yes and then no"):
            self.prove(times=2)

    def test_no_code_to_take_out_so_the_app_is_broken_on_purpose(self):
        self.sh("git", "switch", "-q", "main")
        self.write({"calc.py": "def add(a, b):\n    return a + b\n"})
        self.sh("git", "switch", "-qC", "fix/2-rule")
        self.write({"PRD.md": "Adding adds.\n", "test_calc.py": "from calc import add\nassert add(2, 2) == 4, 'wrong sum'\n"})
        with self.assertRaisesRegex(tr.Refused, "--break"):
            self.prove()
        minus, zero = self.patch("minus.patch", "a + b", "a - b"), self.patch("zero.patch", "a + b", "0")
        times = self.patch("times.patch", "a + b", "a * b")   # 2 × 2 is 4 too: the test does not see it
        with self.assertRaisesRegex(tr.Refused, "one break is not enough"):
            self.prove(breaks=[minus])
        with self.assertRaisesRegex(tr.Refused, "the same break twice"):
            self.prove(breaks=[minus, minus])
        slow = Path(minus).with_name("slow.patch")
        Path("test_calc.py").write_text("import time\ntime.sleep(9)\n" + Path("test_calc.py").read_text())
        slow.write_text(fix.git("diff"))
        fix.git("checkout", "--", "test_calc.py")
        with self.assertRaisesRegex(tr.Refused, "slow or unstable, the green runs show"):
            self.prove(breaks=[minus, str(slow)])
        with self.assertRaisesRegex(tr.Refused, "passes with times.patch too"):
            self.prove(breaks=[minus, times])
        got = self.prove(breaks=[minus, zero])
        self.assertEqual(got["breaks"], 2)
        self.assertEqual(got["out"].count("AssertionError: wrong sum"), 2)
        self.assertIn("+    return a - b", got["out"])
        Path("calc.py").rename("sum.py")
        self.sh("git", "add", "-A")
        moved = Path(minus).with_name("moved.patch")
        moved.write_text(fix.git("diff", "--cached", "-M"))
        fix.git("reset", "--hard", "-q", "HEAD")
        with self.assertRaisesRegex(tr.Refused, "adds or moves a file"):
            self.prove(breaks=[minus, str(moved)])
        self.assertIn("a + b", Path("calc.py").read_text())
        self.assertEqual(fix.git("status", "--porcelain").strip(), "")

    def test_a_break_does_not_replace_the_proof_of_a_fix(self):
        self.write({"calc.py": "def add(a, b):\n    return a + b\n",
                    "test_calc.py": "from calc import add\nassert add(1, 2) == 3, 'wrong sum'\n"})
        minus = self.patch("minus.patch", "a + b", "a - b")
        with self.assertRaisesRegex(tr.Refused, "without --break"):
            self.prove(breaks=[minus, minus])

    def test_the_second_agent_reads_the_failure_and_no_address(self):
        got = {"tests": ["t.py"], "times": 40}
        out = fix.excerpt("\n".join(["noise"] * 50 + ["to anna@mail.it: wrong sum ```", "end"]), "wrong sum")
        text = fix.proof_text("run", got, out)
        self.assertIn("wrong sum", text)
        self.assertIn("✓ × 40", text)
        self.assertNotIn("anna", text)
        self.assertEqual(text.count("```"), 2)
        self.assertLess(text.count("noise"), 6)

    # --- what a test starts, and what it leaves
    def fixed(self, test):
        self.write({".gitignore": "*.pid\n.next/\n__pycache__/\n", "calc.py": "def add(a, b):\n    return a + b\n",
                    "test_calc.py": "from calc import add\n" + test + "\nassert add(1, 2) == 3, 'wrong sum'\n"})

    def gone(self, pid):
        for _ in range(100):
            stat = Path(f"/proc/{pid}/stat")
            if not (stat.exists() and stat.read_text().rsplit(")", 1)[1].split()[0] != "Z") if Path("/proc/self").exists() else subprocess.run(
                    ["ps", "-p", str(pid)], capture_output=True).returncode:
                return True
            time.sleep(0.05)
        return False

    SERVER = ("import subprocess, sys\nx = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session={0})\n"
              "open(str(x.pid) + '.pid', 'w').close()")

    def test_a_server_the_test_leaves_is_closed_even_when_it_went_its_own_way(self):
        for own in (False, True):
            with self.subTest(own=own):
                self.fixed(self.SERVER.format(own))
                at = time.monotonic()
                self.prove()
                self.assertLess(time.monotonic() - at, 30)
                pids = [x.stem for x in Path().glob("*.pid")]
                self.assertEqual(len(pids), 2)
                self.assertTrue(all(self.gone(x) for x in pids), pids)
                for x in Path().glob("*.pid"):
                    x.unlink()

    @unittest.skipIf(os.name == "nt", "signals")
    def test_stopped_half_way_it_puts_the_code_back_and_closes_what_it_started(self):
        # green with the fix; without it the test waits for ever, and a time limit ends the proof there
        self.fixed(self.SERVER.format(True) + "\nimport time\nif add(1, 2) != 3: open('red.pid', 'w').close(); time.sleep(60)")
        p = subprocess.Popen([sys.executable, fix.__file__, "prove", "--base", "main", "--tests", "test_calc.py", "--run", f"{PY} test_calc.py",
                              "--shows", "wrong sum"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(400):
            if Path("red.pid").exists():
                break
            time.sleep(0.05)
        self.assertIn("a - b", Path("calc.py").read_text())
        p.terminate()
        self.assertEqual(p.wait(20), 143)
        self.assertIn("a + b", Path("calc.py").read_text())
        self.assertEqual(fix.git("status", "--porcelain").strip(), "")
        self.assertTrue(all(self.gone(x.stem) for x in Path().glob("[0-9]*.pid")))

    @unittest.skipIf(os.name == "nt", "signals")
    def test_a_signal_at_any_moment_never_leaves_the_old_code(self):
        self.write({f"m{i}.py": "x = 1\n" for i in range(150)})
        self.sh("git", "switch", "-q", "main")
        self.sh("git", "merge", "-q", "--ff-only", "fix/1-add")
        self.sh("git", "switch", "-qc", "fix/3-many")
        self.write({**{f"m{i}.py": "x = 2\n" for i in range(150)}, "calc.py": "def add(a, b):\n    return a + b\n",
                    "test_calc.py": "from calc import add\nassert add(1, 2) == 3, 'wrong sum'\n"})
        real, at = subprocess.run, [0]
        for moment in range(0, 400, 25):   # the n-th call of git is under way when the signal comes
            at[0] = 0

            def during(*a, **k):
                at[0] += 1
                if at[0] == moment // 4 + 1:
                    os.kill(os.getpid(), signal.SIGTERM)
                return real(*a, **k)
            with mock.patch.object(fix.subprocess, "run", during), contextlib.suppress(SystemExit):
                self.prove()
            self.assertIn("a + b", Path("calc.py").read_text(), moment)
            self.assertEqual(fix.git("status", "--porcelain").strip(), "", moment)

    def test_a_port_somebody_else_has_is_named_and_is_not_the_bug(self):
        taken = "Error: http://localhost:3210 is already used, make sure that nothing is running on the port/url"
        self.fixed(f"if add(1, 2) != 3: raise SystemExit({taken!r})")
        with self.assertRaisesRegex(fix.Refused, "port 3210 is taken by another program"):
            self.prove()
        self.fixed("if add(1, 2) != 3: raise SystemExit('the email a@b.c is already used')")
        with self.assertRaisesRegex(fix.Refused, "another failure"):
            self.prove()
        self.fixed("raise SystemExit('Error: listen EADDRINUSE: address already in use :::4274')")
        with self.assertRaisesRegex(fix.Refused, "did not run with the fix: port 4274 is taken"):
            self.prove()

    def test_a_build_made_without_the_fix_is_named(self):
        self.fixed("import os\nos.makedirs('.next', exist_ok=True)\nopen('.next/BUILD_ID', 'w').write('x')")
        self.assertEqual(self.prove()["old_build"], [".next/"])
        self.fixed("")
        os.utime(".next", (1, 1)), os.utime(".next/BUILD_ID", (1, 1))
        self.assertNotIn("old_build", self.prove())

    def test_uncommitted_work_is_never_touched(self):
        self.write({"calc.py": "a = 1\n", "test_calc.py": "import calc\n"})
        Path("calc.py").write_text("precious\n")
        with self.assertRaisesRegex(tr.Refused, "commit first"):
            self.prove()
        self.assertEqual(Path("calc.py").read_text(), "precious\n")


class Hub:
    """One pull request (#9) that closes one triaged bug (#1), all green."""

    def __init__(self):
        self.contents = {fix.CONFIG: dict(CFG)}
        self.files = [self.f("lib/cart.ts", 5, 2), self.f("lib/cart.test.ts", 12, 0)]
        self.pr = {"state": "open", "head": {"sha": "abc", "repo": {"full_name": "o/r"}}, "base": {"ref": "main"},
                   "body": "Closes #1\n![after](https://x/a.png)", "mergeable": True, "draft": False}
        self.issue = {"number": 1, "title": "t", "state": "open", "created_at": "x",
                      "labels": [{"name": x} for x in ("bug", "severity: S2", "priority: P1", fix.DOING)]}
        self.comments = {1: [], 9: []}
        self.say(1, 'bug-triage {"kind": "severity", "severity": "S2", "priority": "P1", "evidence": "logs"}')
        self.say(9, 'bug-fix {"kind": "proof", "sha": "abc"}')
        self.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "ok"}')
        self.runs = [{"id": 1, "name": "test", "status": "completed", "conclusion": "success"}]
        self.writes, self.commits = [], ["Check the owner"]
        self.permission, self.private = "write", True
        self.unread, self.steps = False, []

    @staticmethod
    def f(name, add, rem, status="modified", patch=""):
        return {"filename": name, "additions": add, "deletions": rem, "status": status, "patch": patch}

    def say(self, n, mark, who="OWNER"):
        self.comments[n].append({"id": len(self.comments[n]) + n * 100, "body": f"<!-- {mark} -->\ntext", "created_at": AT,
                                 "author_association": who, "user": {"type": "User", "login": who}})

    def reviewed(self, state="success", sha="abc", who="OWNER"):
        self.say(9, 'security-review ' + json.dumps({"sha": sha, "state": state}), who)

    def __call__(self, method, path, body=None):
        if method != "GET":
            self.writes.append((method, path, body))
        if path == "graphql":
            return {"data": {}}
        if path == "repos/o/r":
            return {"private": self.private}
        path, _, query = path[len("repos/o/r/"):].partition("?")
        page1 = "page=2" not in query
        if path.startswith("contents/"):
            if path[9:] not in self.contents:
                raise RuntimeError("gh api: HTTP 404")
            return {"content": base64.b64encode(json.dumps(self.contents[path[9:]]).encode()).decode()}
        if path == "pulls/9/commits":
            return [{"commit": {"message": x}} for x in self.commits] if page1 else []
        if path == "pulls/9/files":
            return self.files if page1 else []
        if path == "pulls/9/merge":
            return {"sha": "f" * 40}
        if path == "pulls/9":
            return copy.deepcopy(self.pr)
        if path.startswith("actions/jobs/"):
            return {"steps": self.steps}
        if path.endswith("/annotations"):
            return [{"message": "The job was not started because recent account payments have failed"}]
        if path.endswith("check-runs"):
            return {"check_runs": self.runs}
        if path.endswith("/status"):
            if self.unread:
                raise RuntimeError("gh: Resource not accessible by integration (HTTP 403)")
            return {"state": "pending", "statuses": []}
        if path.endswith("/permission"):
            return {"permission": self.permission}
        if path == "labels":
            return [{"name": x["name"]} for x in self.issue["labels"]]
        if path == "issues":
            return [self.issue]
        if path == "issues/1":
            return copy.deepcopy(self.issue)
        if path.startswith("issues/comments/"):
            for c in self.comments[1]:
                if str(c["id"]) == path.rsplit("/", 1)[1]:
                    c["body"] = body["body"]
            return None
        n = int(path.split("/")[1])
        if path.endswith("/comments"):
            if method == "POST":
                self.comments[n].append({"id": 999 + len(self.comments[n]), "body": body["body"], "created_at": AT,
                                         "author_association": "OWNER", "user": {"type": "User"}})
            return self.comments[n]
        if method == "POST":
            self.issue["labels"] += [{"name": x} for x in body["labels"]]
        if method == "DELETE":
            from urllib.parse import unquote
            gone = unquote(path.rsplit("/", 1)[1])
            self.issue["labels"] = [x for x in self.issue["labels"] if x["name"] != gone]
        return None


class Gate(unittest.TestCase):
    def setUp(self):
        self.hub = Hub()
        self.t = tr.Tracker("o/r", api=self.hub)

    def expect(self, verdict, why=""):
        got, reasons = fix.gate(self.t, 9)
        self.assertEqual(got, verdict, reasons)
        self.assertIn(why, "\n".join(reasons))
        with contextlib.suppress(tr.Refused):
            self.assertEqual(verdict, "merge", fix.merge(self.t, 9))

    def test_green_proved_and_read_is_merged_at_that_commit(self):
        self.expect("merge")
        put = [w for w in self.hub.writes if w[0] == "PUT"]
        self.assertEqual(put, [("PUT", "repos/o/r/pulls/9/merge", {"sha": "abc", "merge_method": "squash"})])
        self.assertNotIn(fix.DOING, tr.names_of(self.hub.issue))

    def test_the_checks_of_the_branch_are_not_stopped_by_words_in_the_merge(self):
        def sent():
            fix.merge(self.t, 9)
            return [w[2] for w in self.hub.writes if w[0] == "PUT"][-1]
        clean = {"sha": "abc", "merge_method": "squash", "commit_title": "Pull request #9", "commit_message": "#9"}
        for title in ("Fix the cart [skip[no ci] ci]", "[skip ci] skip-checks: true", " skip-checks : true"):
            self.hub.pr["title"] = title
            self.assertEqual(sent(), clean)
            self.setUp()
        self.hub.pr["title"], self.hub.commits = "Fix the cart", ["a", "b\n\nskip-checks: true"]
        self.assertEqual(sent(), clean)
        self.hub.contents[fix.CONFIG]["method"] = "rebase"
        with self.assertRaisesRegex(tr.Refused, "not to run the checks"):
            fix.merge(self.t, 9)
        self.hub.contents[fix.CONFIG]["method"] = "merge"   # there the commits stay as they are, and only the last one counts: the merge
        self.assertNotIn("commit_title", sent())

    def test_with_a_tester_the_merged_bug_waits_for_its_trial(self):
        self.assertIn("until the tester has tried it", fix.merge(self.t, 9, tester=True))
        self.assertIn(tr.TESTING, tr.names_of(self.hub.issue))
        self.assertNotIn(fix.DOING, tr.names_of(self.hub.issue))
        self.assertFalse([w for w in self.hub.writes if w[0] == "PATCH" and w[1].endswith("issues/1")])   # not closed
        self.assertEqual(tr.ready(self.t), [])                                                           # and nobody fixes it again

    def test_without_the_users_standing_yes_nothing_merges(self):
        del self.hub.contents[fix.CONFIG]
        self.expect("user", "has not said yes")

    def test_the_light_security_review_must_have_passed_on_this_commit(self):
        self.hub.files = [self.hub.f("lib/auth/session.ts", 5, 2), self.hub.f("lib/cart.test.ts", 12, 0)]
        self.expect("review", "security-review")   # a delicate name is enough
        self.hub.reviewed("failure")
        self.expect("fix", "is failure")
        self.hub.reviewed()
        self.expect("merge")

    def test_the_security_review_is_believed_only_from_who_can_write_and_for_this_commit(self):
        self.hub.files = [self.hub.f("lib/auth/session.ts", 5, 2), self.hub.f("lib/cart.test.ts", 12, 0)]
        self.hub.reviewed(sha="old")
        self.hub.reviewed(who="NONE")
        self.hub.reviewed(who="CONTRIBUTOR")
        self.hub.permission = "read"
        self.hub.reviewed(who="COLLABORATOR")
        self.expect("review", "no 'security-review'")
        self.hub.permission = "write"
        self.assertEqual(fix.gate(self.t, 9)[0], "merge")
        self.hub.unread = True   # an agent's cloud session on a private repository
        for state, verdict in (("clean", "merge"), ("unstable", "fix"), ("unknown", "fix")):
            self.hub.pr["mergeable_state"] = state
            self.assertEqual(fix.gate(self.t, 9)[0], verdict, state)
        self.hub.unread = False

    def test_where_the_project_chose_the_review_every_fix_carries_its_answer(self):
        choice = ".github/security-review.json"
        self.hub.contents[choice] = {"review": "delicate"}
        self.expect("review", "security-review")
        self.hub.contents[choice] = {"review": "off"}
        self.assertEqual(fix.gate(self.t, 9)[0], "merge")
        del self.hub.contents[choice]
        self.hub.issue["labels"].append({"name": "kind: security"})
        self.expect("review", "security-review")

    def test_what_comes_after_is_said_at_once(self):
        self.hub.files = [self.hub.f("lib/auth/session.ts", 5, 2), self.hub.f("lib/cart.test.ts", 12, 0)]
        self.hub.pr["draft"] = True
        self.expect("fix", "it is a draft\nthen a review: no 'security-review'")

    def test_the_exit_code_is_0_only_for_merge(self):
        for draft, code in ((False, 0), (True, 3)):
            self.hub.pr["draft"] = draft
            with mock.patch.object(tr.Tracker.__init__, "__defaults__", (None, self.hub)), mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(fix.main(["gate", "9", "--repo", "o/r", "--user-here"]), code)

    def test_with_the_user_away_only_what_is_small_and_harmless_goes_on(self):
        self.hub.issue.update(author_association="OWNER", user={"type": "User", "login": "me"})
        away = lambda: fix.gate(self.t, 9, away=True)  # noqa: E731
        self.hub.files = [self.hub.f("components/menu.tsx", 5, 2, patch="+ <nav>"), self.hub.f("menu.test.ts", 12, 0)]
        self.assertEqual(away()[0], "merge", away()[1])
        for change, why in ((self.hub.f("components/menu.tsx", 30, 11, patch="+ <nav>"), "41 lines of logic"), (self.hub.f("lib/cart.ts", 1, 1), "payments"),
                            (self.hub.f("lib/a.ts", 1, 1, patch="-  if (order.userId !== me) return null"), "access"), (self.hub.f("lib/a.ts", 1, 1, patch="+ db.select()"), "data")):
            self.hub.files[0] = change
            got, reasons = away()
            self.assertEqual(got, "user", why)
            self.assertIn(why, "\n".join(reasons))
            with self.assertRaises(tr.Refused):
                fix.merge(self.t, 9, away=True)
            self.assertEqual(self.gate_here(), "merge")   # with the user there the second agent is enough
        lines = ' {price}\n-  <p className="mt-1">{total}</p>\n+  <p className="mt-2">{%s}</p>'
        for name, what, waits in (("app/orders/page.tsx", "total", False), ("app/orders/page.tsx", "subtotal", True), ("app/checkout/page.tsx", "total", True)):   # a delicate name still waits
            self.hub.files[0] = self.hub.f(name, 1, 1, patch=lines % what)
            self.assertEqual("with the user away it waits" in "\n".join(away()[1]), waits, (name, what))
        self.hub.files[0] = self.hub.f("pages/api/menu.test.ts", 60, 0, patch="+ export default menu")   # a route, whatever its name says
        self.assertIn("60 lines of logic", "\n".join(away()[1]))
        self.hub.files[0] = self.hub.f("components/menu.tsx", 5, 2, patch="+ <nav>")
        self.hub.issue["author_association"] = "NONE"
        self.assertIn("cannot write to the code", "\n".join(away()[1]))

    def gate_here(self):
        return fix.gate(self.t, 9)[0]

    def test_who_does_not_say_that_the_user_is_there_counts_as_away(self):
        self.hub.issue.update(author_association="OWNER", user={"type": "User", "login": "me"})   # the change is in lib/cart.ts
        for more, code in (([], 3), (["--user-here"], 0)):
            with mock.patch.object(tr.Tracker.__init__, "__defaults__", (None, self.hub)), mock.patch("sys.stdout", io.StringIO()):
                self.assertEqual(fix.main(["gate", "9", "--repo", "o/r", *more]), code)
        with mock.patch.object(tr.Tracker.__init__, "__defaults__", (None, self.hub)), mock.patch("sys.stderr", io.StringIO()) as said:
            self.assertEqual(fix.main(["merge", "9", "--repo", "o/r"]), 2)
        self.assertIn("with the user away", said.getvalue())
        self.assertNotIn("PUT", [w[0] for w in self.hub.writes])

    def test_a_push_after_the_proof_or_the_review_voids_them(self):
        self.hub.pr["head"]["sha"] = "new"
        self.expect("fix", "no proof on this commit")

    def test_a_verdict_is_on_the_commit_that_was_read(self):
        head = "abc1234" + "0" * 33
        fix.read_at(head, head)
        for other, why in (("abc1234" + "1" * 33, "read what changed"), ("abc1234", "whole commit"), (head[:39], "whole commit"), ("", "whole commit")):
            with self.assertRaisesRegex(tr.Refused, why):
                fix.read_at(other, head)

    def test_a_test_alone_needs_its_proof_and_words_alone_do_not(self):
        self.hub.comments[9] = [c for c in self.hub.comments[9] if "proof" not in c["body"]]
        self.hub.files = [self.hub.f("messages/it.json", 1, 1)]
        self.expect("merge", "nothing to prove")
        self.hub.files.append(self.hub.f("lib/cart.test.ts", 12, 0))
        self.expect("fix", "--break")
        self.hub.say(9, 'bug-fix {"kind": "proof", "sha": "abc", "breaks": 2}')
        self.expect("merge", "proved")
        self.hub.files.append(self.hub.f("lib/cart.ts", 3, 1))
        self.expect("fix", "a fix to take out")

    def test_what_has_no_lines_is_still_a_change(self):
        self.hub.comments[9] = [c for c in self.hub.comments[9] if "proof" not in c["body"]]
        moved = {**self.hub.f("app/api/old/route.ts", 0, 0, "renamed"), "previous_filename": "app/api/pay/route.ts"}
        for x in (moved, self.hub.f("lib/engine.wasm", 0, 0), self.hub.f("requirements.txt", 1, 1),
                  self.hub.f("requirements/base.txt", 1, 1)):
            self.hub.files = [x]
            self.expect("fix", "no proof")
        self.hub.files = [self.hub.f("public/robots.txt", 1, 1), self.hub.f("public/a.woff2", 0, 0)]
        self.expect("merge", "nothing to prove")
        self.hub.files = [{**self.hub.f("lib/cart.test.ts.off", 0, 0, "renamed"), "previous_filename": "lib/cart.test.ts"}]
        self.hub.say(9, 'bug-fix {"kind": "proof", "sha": "abc"}')
        self.expect("user", "removes, shortens or skips tests: lib/cart.test.ts")

    def test_a_test_that_is_only_removed_asks_no_proof(self):
        self.hub.comments[9] = [c for c in self.hub.comments[9] if "proof" not in c["body"]]
        self.hub.files = [self.hub.f("lib/cart.test.ts", 0, 9, "removed")]
        self.expect("user", "removes")

    def test_a_proof_pasted_by_a_stranger_does_not_count(self):
        self.hub.comments[9] = []
        self.hub.say(9, 'bug-fix {"kind": "proof", "sha": "abc"}', who="NONE")
        self.expect("fix", "no proof")

    def test_the_second_agent(self):
        self.hub.comments[9].pop()
        self.expect("review", "no second agent")
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "rules"}')
        self.expect("user", "business rule")
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "no"}')
        self.expect("fix", "refused it")

    def test_a_delicate_file_is_named_to_the_second_agent_and_ok_clears_it(self):
        self.hub.files.append(self.hub.f("lib/tariffs.ts", 1, 1))
        self.hub.reviewed()
        self.expect("merge")
        self.hub.comments[9].pop(1)
        self.expect("review", "rules change in lib/tariffs.ts")

    def test_much_logic_is_the_users_and_much_style_is_not(self):
        self.hub.files.append(self.hub.f("app/a.css", 900, 0))
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "ok", "screens": "1440, 390"}')
        self.expect("merge")
        self.hub.files.append(self.hub.f("lib/engine.ts", 60, 0))
        self.expect("user", "lines of logic")

    def test_the_rules_and_the_tests_cannot_be_loosened(self):
        ok = list(self.hub.files)
        for bad in (self.hub.f(".github/workflows/ci.yml", 1, 1), self.hub.f(fix.CONFIG, 1, 1),
                    self.hub.f("lib/a.test.ts", 0, 9), self.hub.f("lib/a.test.ts", 9, 0, patch="+  it.skip('x')"),
                    self.hub.f("e2e/pay.spec.ts", 0, 0, status="removed")):
            self.hub.files = ok + [bad]
            self.expect("user")

    def test_where_the_project_runs_its_own_checks_github_may_be_asleep(self):
        never = {"id": 1, "name": "test", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1}}
        self.hub.pr["base"]["ref"] = "develop"
        self.hub.contents[".github/git-flow/config.json"] = {"develop": "develop", "checks_here": {"run": ["x"]}}
        root = Path(".")
        with mock.patch.object(fix, "tried", return_value=None) as tried:
            for runs in ([], [never]):
                self.hub.runs = runs
                self.assertEqual(fix.gate(self.t, 9, root=root)[0], "merge")
            self.assertIn("merged into develop", fix.merge(self.t, 9, root=root))
            self.assertEqual(self.hub.writes[0][2]["sha"], "abc")
            self.hub.writes.clear()

            def pushed(*_):
                self.hub.pr["head"]["sha"] = "new"
            tried.side_effect = pushed
            with self.assertRaisesRegex(fix.Refused, "pushed meanwhile"):
                fix.merge(self.t, 9, root=root)
            self.assertEqual(self.hub.writes, [])
            self.hub.pr["head"]["sha"], tried.side_effect = "abc", None
            tried.return_value = "the test says why"
            self.assertEqual(fix.gate(self.t, 9, root=root), ("fix", ["the test says why"]))
            tried.reset_mock()
            self.assertEqual(fix.gate(self.t, 9)[0], "fix")   # no clone to run them in
            with mock.patch.dict(os.environ, {"BUG_TRIAGE_UNATTENDED": "1"}):
                self.assertEqual(fix.gate(self.t, 9, root=root)[0], "fix")
            self.hub.steps = [{"name": "Set up job"}]   # it did start
            self.assertEqual(fix.gate(self.t, 9, root=root)[0], "fix")
            self.hub.private = False
            self.hub.runs = []
            self.assertEqual(fix.gate(self.t, 9, root=root)[0], "fix")
            tried.assert_not_called()

    def test_ci(self):
        self.hub.runs = []
        self.expect("fix", "has not run")
        self.hub.runs = [{"id": 1, "name": "test", "status": "in_progress", "conclusion": None}]
        self.expect("fix", "still running")
        self.hub.runs = [{"id": 1, "name": "test", "status": "completed", "conclusion": "skipped"}]
        self.expect("fix", "skipped")
        self.hub.runs = [{"id": 1, "name": "mac", "status": "completed", "conclusion": "cancelled"}]
        self.expect("fix", "mac: cancelled, it gave no answer: re-run it, once")
        self.hub.runs = [{"id": 1, "name": "test", "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1}}]
        self.expect("fix", "GitHub never started it")
        self.hub.steps = [{"name": "Set up job"}]   # it did start: red like any other
        self.assertNotIn("never started", " ".join(fix.gate(self.t, 9)[1]))
        self.hub.steps = []
        self.hub.runs = [{"id": 2, "name": "test", "status": "completed", "conclusion": "success"},
                         {"id": 1, "name": "test", "status": "completed", "conclusion": "failure"}]
        self.expect("merge")

    def test_git_flow_merges_to_develop_and_leaves_main_to_the_user(self):
        self.hub.contents[".github/git-flow/config.json"] = {"main": "main", "develop": "develop"}
        self.expect("user", "a release is the user's")
        self.hub.pr["base"]["ref"] = "develop"
        self.expect("merge")
        self.assertEqual([w[2]["merge_method"] for w in self.hub.writes if w[0] == "PUT"], ["merge"])
        self.assertIn(("PATCH", "repos/o/r/issues/1", {"state": "closed", "state_reason": "completed"}), self.hub.writes)

    def test_a_fix_that_people_see_is_shown(self):
        self.expect("merge")
        self.hub.pr["body"] = "Closes #1"
        self.assertEqual(fix.gate(self.t, 9)[0], "merge")   # nothing to see: nothing is asked
        self.hub.issue["labels"].append({"name": "kind: interface"})
        self.expect("fix", "does not show it")
        kept = list(self.hub.comments[9])
        for body, who, kind, shown in (("<!-- dev-flow:screenshots 0a1b -->\nx", "OWNER", "User", True), ("<!-- dev-flow:screenshots 0a1b -->\nx", "NONE", "User", False),
                                       ("<!-- dev-flow:no-picture -->\nwhy", "OWNER", "User", True), ('<img src="https://x/logo.svg">', "NONE", "Bot", False),
                                       ('<img width="9" src="https://x/a.png">', "NONE", "User", True), ("<!-- ![a](https://x/a.png) -->", "OWNER", "User", False)):
            self.hub.comments[9] = [*kept, {"id": 990, "body": body, "created_at": AT, "author_association": who, "user": {"type": kind, "login": "x"}}]
            self.assertEqual(fix.gate(self.t, 9)[0], "merge" if shown else "fix", body)
        self.hub.comments[9] = kept
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "ok", "screens": "not visible: a label for screen readers"}')
        self.assertEqual(fix.gate(self.t, 9)[0], "merge")

    def test_the_fix_of_a_hole_is_never_asked_for_a_picture(self):
        self.hub.pr["body"] = "Closes #1"
        self.hub.issue["labels"].append({"name": "kind: security"})
        self.hub.files.append(self.hub.f("app/a.css", 1, 1))
        self.hub.reviewed()
        self.assertNotIn("does not show it", "\n".join(fix.gate(self.t, 9)[1]))

    def test_a_change_of_looks_is_tried_on_screens(self):
        plain = list(self.hub.files)
        for name, patch in (("app/globals.css", "+.a { width: 9px }"), ("app/cart.tsx", '-<p className="a">\n+<p className="b">')):
            self.hub.files = plain + [self.hub.f(name, 1, 1, patch=patch)]
            self.hub.comments[9] = self.hub.comments[9][:2]
            self.expect("review", "how a page looks")
            self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "ok", "screens": "1440, 390; text at 200%"}')
            self.expect("merge")
        for name, patch, seen in (("app/a.tsx", '-      "flex gap-2",\n+      "flex gap-4",', True), ("lib/button.ts", "+export const b = cva('x')", True),
                                  ("tailwind.config.ts", "+x", True), ("app/a.tsx", '-<p className="a">One</p>\n+<p className="a">Two</p>', False),
                                  ("app/a.html", "-<style>a{width:1px}</style>\n+<style>a{width:9px}</style>", True), ("app/a.tsx", "-  cn(b, s.a)\n+  cn(b, s.b)", True),
                                  ("app/a.html", "-<p class=a>\n+<p class=b>", True), ("app/a.vue", "-  width: 1px;\n+  width: 9px;", True),
                                  ("app/a.tsx", "+  toast('block this user')", False), ("app/a.tsx", "+  name: string;", False),
                                  ("app/a.tsx", "+<p className={a}>", True), ("lib/ai.ts", "+const m = 'text-embedding-3'", False)):
            self.assertEqual(bool(fix.looks_change([self.hub.f(name, 1, 1, patch=patch)])), seen, (name, patch))
        self.hub.comments[9] = self.hub.comments[9][:2]
        self.hub.files = plain + [self.hub.f("app/cart.tsx", 1, 1, patch="-  const a = 1\n+  const a = 2")]
        self.expect("merge")

    def door(self, mode="on", draft=True):
        self.hub.contents[".github/git-flow/config.json"] = {"main": "main", "develop": "develop"}
        self.hub.contents[fix.DOOR] = {"mode": mode}
        self.hub.pr.update(base={"ref": "develop"}, draft=draft, node_id="PR_x")

    def wrote(self, method, path):
        return [w for w in self.hub.writes if w[0] == method and w[1].endswith(path)]

    def test_where_the_door_is_on_it_merges_and_this_does_not(self):
        self.door()
        self.assertEqual(fix.gate(self.t, 9)[0], "door")
        self.assertIn("ready for review", fix.merge(self.t, 9))
        self.assertEqual(self.wrote("POST", "graphql")[0][2]["variables"], {"id": "PR_x"})
        self.assertEqual(self.wrote("PUT", "merge"), [])
        self.assertIn(fix.DOING, tr.names_of(self.hub.issue))   # the door takes it off
        self.hub.pr["draft"], self.hub.writes = False, []
        self.assertIn("already", fix.merge(self.t, 9))
        self.assertEqual(self.hub.writes, [])

    def test_what_the_door_asks_is_not_asked_twice(self):
        self.door()
        del self.hub.contents[fix.CONFIG]
        self.hub.files += [self.hub.f(".github/workflows/ci.yml", 1, 1), self.hub.f("lib/db.ts", 1, 0, patch="+db.delete(orders)")]
        self.hub.reviewed()
        self.assertEqual(fix.gate(self.t, 9)[0], "door")
        self.hub.issue.update(author_association="OWNER", user={"type": "User", "login": "me"})
        got = fix.gate(self.t, 9, away=True)
        self.assertEqual(got[0], "door", got)
        self.hub.issue["author_association"] = "NONE"   # nobody told the door who wrote on the issue
        self.assertIn("cannot write to the code", "\n".join(fix.gate(self.t, 9, away=True)[1]))

    def test_what_the_door_does_not_ask_is_still_asked_and_a_yes_is_for_one_commit(self):
        for change in ("lines", "tests", "merges", "rules"):
            with self.subTest(change):
                self.setUp()
                self.door()
                if change == "lines":
                    self.hub.files.append(self.hub.f("lib/engine.ts", 60, 0))
                elif change == "tests":
                    self.hub.files.append(self.hub.f("lib/a.test.ts", 1, 1, patch="-it('x')\n+it.skip('x')"))
                elif change == "merges":
                    self.hub.contents[".github/git-flow/config.json"]["merges"] = "user"
                else:
                    self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "rules"}')
                self.expect("user")
                with self.assertRaisesRegex(fix.Refused, "--user-here"):
                    fix.merge(self.t, 9, away=True, words="ok")
                self.assertIn("ready for review", fix.merge(self.t, 9, words="yes, do it"))
                self.assertEqual(fix.gate(self.t, 9)[0], "door")
                self.hub.pr["head"]["sha"] = "def"
                self.assertNotEqual(fix.gate(self.t, 9)[0], "door")
        self.setUp()
        with self.assertRaisesRegex(fix.Refused, "whose door is on"):
            fix.merge(self.t, 9, words="yes")

    def test_a_yes_covers_only_what_was_asked(self):
        self.door()
        review = self.hub.comments[9].pop()
        self.hub.files.append(self.hub.f("lib/engine.ts", 60, 0))
        with self.assertRaisesRegex(fix.Refused, "no question that a yes would settle"):
            fix.merge(self.t, 9, words="yes go")   # nobody has read it: the question may still change
        self.assertEqual(self.hub.writes, [])
        self.hub.comments[9].append(review)
        fix.merge(self.t, 9, words="long is fine")
        self.assertEqual(fix.gate(self.t, 9)[0], "door")
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "rules"}')
        got, why = fix.gate(self.t, 9)
        self.assertEqual((got, "business rule" in why[0], len(why)), ("user", True, 1))
        fix.merge(self.t, 9, words="and the rule too")
        self.assertEqual(fix.gate(self.t, 9)[0], "door")
        self.hub.issue["labels"].append({"name": tr.CONFIRM})
        self.expect("user")
        self.hub.pr["draft"] = False
        self.assertNotIn("--user-said", "\n".join(fix.gate(self.t, 9)[1]))

    def test_the_branches_the_door_takes_by_default_are_git_flows(self):
        path = Path(__file__).resolve().parents[2] / "git-flow" / "scripts"
        if not (path / "gitflow.py").exists():
            self.skipTest("git-flow is not installed next to this skill")
        text = (path / "gitflow.py").read_text("utf-8")
        listed = text[text.index('"topic_prefixes": [') + 18:]
        self.assertEqual(tuple(json.loads(listed[:listed.index("]") + 1])), fix.TOPICS)

    def test_a_question_of_the_door_is_the_users_and_a_refusal_is_work(self):
        self.door(draft=False)
        self.hub.runs.append({"id": 5, "name": "door", "status": "completed", "conclusion": "action_required"})
        for said, verdict in (("user", "user"), ("fix", "fix"), ("stop", "fix")):
            self.hub.say(9, 'door {"sha": "abc", "said": "' + said + '"}')
            self.expect(verdict, "the door")
            self.assertNotIn("not a draft", "\n".join(fix.gate(self.t, 9)[1]))

    def test_on_trial_what_the_door_sent_back_waits_for_an_answer(self):
        self.door("watch", draft=False)
        self.expect("merge")
        for state, verdict in (({"sha": "abc", "said": "fix", "back": ["abc"]}, "review"), ({"sha": "abc", "said": "stop", "back": ["abc", "old"]}, "review"),
                               ({"sha": "abc", "said": "fix", "back": [], "open": ["abc"]}, "review"), ({"sha": "abc", "said": "merge", "back": ["old"]}, "merge"),
                               ({"sha": "abc", "said": "user", "back": []}, "merge"),
                               ({"sha": "abc", "said": "user", "back": [], "doubt": True}, "review"), ({"sha": "abc", "said": "shut", "back": []}, "review"),
                               ({"sha": "old", "said": "shut", "back": []}, "merge"),
                               ({"sha": "abc", "said": "user", "back": [], "open": ["old"]}, "review"), ({"sha": "abc", "said": "fix", "back": []}, "merge")):
            with self.subTest(state=state):
                self.hub.say(9, "door " + json.dumps(state))
                self.assertEqual(fix.gate(self.t, 9)[0], verdict)
                self.hub.comments[9][-1].update(author_association="NONE")   # a stranger writes the same
                self.assertEqual(fix.gate(self.t, 9)[0], "merge")
                self.hub.comments[9].pop()
        # said before the second agent's verdict or after, it is answered by name
        self.hub.comments[9].insert(0, {"id": 1, "body": '<!-- door {"sha": "abc", "said": "fix", "back": ["abc"]} -->\n**Back**: words are lost', "created_at": AT,
                                        "author_association": "NONE", "user": {"type": "Bot", "login": "github-actions[bot]"}})
        self.expect("review", "no second agent has answered it")
        self.assertIn("words are lost", fix.door_refused(fix.Pull(self.t, 9)))
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "rules"}')
        got = "\n".join(fix.gate(self.t, 9)[1])
        self.assertIn("sent this commit back", got)
        self.assertIn("business rule", got)
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "ok", "door": true}')
        self.expect("merge")

    def test_open_for_the_door_with_something_missing(self):
        self.door(draft=False)
        self.hub.runs = [{"id": 1, "name": "test", "status": "in_progress", "conclusion": None}]   # the door waits for this one too
        self.assertNotIn("not a draft", "\n".join(fix.gate(self.t, 9)[1]))
        self.setUp()
        self.door(draft=False)
        self.hub.issue["labels"].append({"name": tr.CONFIRM})
        self.expect("fix", "not a draft")
        self.hub.issue["labels"].pop()
        self.hub.files = [self.hub.f("lib/auth/session.ts", 5, 2), self.hub.f("lib/cart.test.ts", 12, 0)]
        self.expect("fix", "not a draft")   # the security review is missing
        self.hub.reviewed()
        self.assertEqual(fix.gate(self.t, 9)[0], "door")

    def test_a_push_after_the_gate_is_not_let_in_and_a_branch_the_door_leaves_is_told(self):
        self.door()
        real = fix.gate

        def pushed(*a, **k):
            got = real(*a, **k)
            self.hub.pr["head"]["sha"] = "def"
            return got
        with mock.patch.object(fix, "gate", pushed), self.assertRaisesRegex(fix.Refused, "somebody pushed"):
            fix.merge(self.t, 9)
        self.hub.pr["head"].update(sha="abc", ref="bug/1-x")
        self.hub.contents[".github/git-flow/config.json"]["topic_prefixes"] = ["fix/"]
        self.expect("fix", "does not take the branch")

    def test_what_the_door_cannot_know_keeps_it_a_draft(self):
        self.door()
        self.hub.say(9, 'bug-fix {"kind": "review", "sha": "abc", "verdict": "rules"}')
        self.expect("user", "business rule")
        self.hub.comments[9].pop()
        self.hub.issue["labels"].append({"name": tr.CONFIRM})
        self.expect("user", "waits for the user's answer")
        self.hub.issue["labels"].pop()
        self.hub.comments[9].pop()
        self.expect("review", "no second agent")
        self.hub.pr["draft"] = False
        self.expect("fix", "the door can merge it with this still open")
        self.assertEqual(self.wrote("POST", "graphql"), [])

    def test_a_door_that_only_watches_or_a_release_changes_nothing(self):
        self.door("watch", draft=False)
        self.expect("merge")
        self.hub.pr["draft"] = True
        self.expect("fix", "it is a draft")
        self.door(draft=False)
        self.hub.pr["base"]["ref"] = "main"
        self.expect("user", "a release is the user's")

    def test_a_tool_that_cannot_take_it_out_of_draft_says_how(self):
        self.door()
        real = self.hub.__call__
        self.t.api = lambda m, path, body=None: (_ for _ in ()).throw(RuntimeError("HTTP 403")) if path == "graphql" else real(m, path, body)
        with self.assertRaisesRegex(fix.Refused, "gh pr ready 9"):
            fix.merge(self.t, 9)

    def test_one_bug_that_nobody_waits_on(self):
        self.hub.pr["body"] = "Closes #1, fixes #2"
        self.expect("fix", "exactly one issue")
        self.hub.pr["body"] = "Closes #1"
        self.hub.issue["labels"].append({"name": tr.CONFIRM})
        self.expect("user", "waits for the user's answer")


class Elsewhere(tr.Tracker):
    """A tracker that is not GitHub, holding one triaged bug. trackers.py's own tests cover Jira and Linear."""

    def __init__(self, labels=("bug", "severity: S2", "priority: P1", fix.DOING), broken=False):
        super().__init__("o/r", api=None)
        self._labels, self.broken, self.moves = {}, broken, []
        self.one = {"number": "ABC-1", "title": "t", "state": "open", "labels": [{"name": x} for x in labels]}

    def closes(self, body):
        import re
        return re.findall(r"(?i)closes (ABC-\d+)", body)

    def any_issue(self, n):
        if n != self.one["number"]:
            raise tr.Refused("no such issue")
        return self.one

    def comments(self, n):
        return [{"id": 1, "body": '<!-- bug-triage {"kind": "severity", "severity": "S2", "priority": "P1"} -->\nx',
                 "author_association": "OWNER"}]

    def drop(self, n, issue, names):
        self.one["labels"] = [x for x in self.one["labels"] if x["name"] not in names]

    def move(self, n, step):
        if self.broken:
            raise RuntimeError("Jira answered 503")
        self.moves.append((n, step))


class LongText(unittest.TestCase):
    def test_a_long_text_is_read_at_once(self) -> None:
        from outcome import CLOSES
        began = time.monotonic()
        for text in ("\n" * 65_536, "fix" + "\n" * 65_000, "a" * 65_536, "!" * 65_536):
            self.assertIsNone(fix.MUTES.search(text) or CLOSES.search(text) or tr.EMAIL.search(text))
        self.assertEqual(fix.guard.clean("!" * 65_536, "o/r"), "!" * 65_536)
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual(fix.guard.clean("!![a](b) wow!", "o/r"), "[a](‹link›) wow!")
        self.assertEqual(CLOSES.sub("x ", "Fixes : #1, closes\n#2"), "x #1, x #2")


class AnotherTracker(unittest.TestCase):
    def setUp(self):
        self.hub = Hub()
        self.hub.pr["body"] = "Closes ABC-1"
        self.t = tr.Tracker("o/r", api=self.hub)

    def test_the_same_gate_merges_and_closes_the_bug(self):
        b = Elsewhere()
        self.assertEqual(fix.gate(self.t, 9, b)[0], "merge")
        self.assertNotIn("by hand", fix.merge(self.t, 9, b))
        self.assertEqual(b.moves, [("ABC-1", "done")])
        self.assertNotIn(fix.DOING, tr.names_of(b.one))

    def test_a_github_number_is_not_its_bug(self):
        self.hub.pr["body"] = "Closes #1"
        self.assertEqual(fix.gate(self.t, 9, Elsewhere())[0], "fix")

    def test_waiting_for_the_user_there_stops_it_here(self):
        verdict, why = fix.gate(self.t, 9, Elsewhere(labels=("severity: S2", tr.CONFIRM)))
        self.assertEqual(verdict, "user", why)

    def test_a_tracker_that_fails_after_the_merge_is_told_not_hidden(self):
        said = fix.merge(self.t, 9, Elsewhere(broken=True))
        self.assertIn("merged into main", said)
        self.assertIn("ABC-1 has to be moved to done by hand: Jira answered 503", said)


SHA = "abc1234" + "0" * 33


class Refused(unittest.TestCase):
    """The verdict of the second agent says whether the fix is finished or work again."""

    def closing_after(self, verdict, proof):
        pull = mock.Mock(sha=SHA, private=None, comments=[], **{"mark.return_value": proof, "bugs.return_value": [1]})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fix, "Pull", return_value=pull), \
                mock.patch.object(fix, "moved", return_value=""), mock.patch.object(fix.turns, "closing") as closing, \
                contextlib.redirect_stdout(io.StringIO()):
            Path(d, "why.md").write_text("read")
            self.assertEqual(fix.main(["review", "9", "--repo", "o/r", "--sha", SHA, "--verdict", verdict,
                                       "--text-file", str(Path(d, "why.md"))]), 0)
        return closing.call_args.kwargs["done"]

    def test_a_refusal_makes_it_work_again_and_a_yes_on_the_proved_commit_takes_it_back(self):
        self.assertFalse(self.closing_after("no", {"sha": SHA}))
        self.assertTrue(self.closing_after("ok", {"sha": SHA}))
        self.assertFalse(self.closing_after("ok", None))

    def test_an_ok_answers_the_door_that_sent_the_commit_back(self):
        door = {"body": '<!-- door {"sha": "%s", "said": "fix", "back": ["%s"]} -->\nwords are lost' % (SHA, SHA), "user": {"type": "Bot"}}
        for mode, verdict, more, want in (("watch", "ok", [], None), ("watch", "rules", [], None), ("watch", "no", [], False),
                                          ("watch", "ok", ["--door", "it is only a guess, says ada@corp.com"], True), ("on", "ok", [], False)):
            pull = mock.Mock(sha=SHA, private=None, comments=[door], base="develop", **{"bugs.return_value": []})
            pull.file.side_effect = {fix.DOOR: {"mode": mode}, ".github/git-flow/config.json": {"develop": "develop"}}.get
            err = io.StringIO()
            with self.subTest(mode=mode, verdict=verdict, more=more), tempfile.TemporaryDirectory() as d, mock.patch.object(fix, "Pull", return_value=pull), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                Path(d, "why.md").write_text("read")
                code = fix.main(["review", "9", "--repo", "o/r", "--sha", SHA, "--verdict", verdict, "--text-file", str(Path(d, "why.md")), *more])
                if want is None:
                    self.assertEqual(code, 2)
                    self.assertIn("words are lost", err.getvalue())
                    pull.say.assert_not_called()
                else:
                    self.assertEqual(code, 0)
                    state, text = pull.say.call_args.args
                    self.assertEqual(state.get("door", False), want)
                    self.assertEqual("only a guess" in text, want)
                    self.assertNotIn("ada@", text)


class Private(unittest.TestCase):
    """A security fix: proved and read before anyone sees it, let out on the user's yes, silent about what it is."""

    def setUp(self):
        self.hub = Hub()
        self.t = tr.Tracker("o/r", api=self.hub)
        self.hub.contents = {".github/git-flow/config.json": {"main": "main"}, fix.CONFIG: dict(CFG)}
        self.hub.pr.update(body="A receipt opens for whoever bought it", title="Check who opens a receipt")
        self.hub.pr["head"]["ref"] = "hotfix/1.0.3"
        self.hub.comments[9] = []   # nothing in public
        self.hub.reviewed()
        self.b = Elsewhere(labels=("bug", "severity: S1", "priority: P0", fix.DOING, tr.PUBLISH))
        self.b.one["number"] = "sec:1"
        self.said = self.b.comments("sec:1")
        self.b.comments = lambda n: self.said
        self.b.comment = lambda n, body: self.said.append({"id": 9, "body": body, "author_association": "OWNER"})

    def mark(self, **kw):
        fix.note(self.b, "sec:1", kw, "x")

    def gate(self):
        return fix.gate(self.t, 9, self.b, "sec:1")

    def ready(self):
        self.mark(kind="proof", sha="abc")
        self.mark(kind="review", sha="abc", verdict="ok")

    def test_a_security_fix_needs_its_own_review_whatever_it_touches(self):
        self.ready()
        self.hub.comments[9] = []
        self.assertIn("security-review", "\n".join(self.gate()[1]))

    def test_the_yes_comes_after_the_proof_and_the_second_agent(self):
        with self.assertRaises(tr.Refused):
            fix.publish(self.b, "sec:1", "sì")
        self.ready()
        self.assertEqual(self.gate()[0], "user")
        self.assertIn("without saying", fix.publish(self.b, "sec:1", "sì"))
        self.assertNotIn(tr.PUBLISH, tr.names_of(self.b.one))
        self.assertEqual(self.gate()[0], "merge", self.gate())   # into main too: the yes was for this
        fix.merge(self.t, 9, self.b, "sec:1")
        self.assertEqual(self.b.moves, [("sec:1", "done")])
        self.assertFalse([w for w in self.hub.writes if "comments" in w[1]])

    def test_a_push_after_the_yes_needs_proof_and_review_again_not_a_new_yes(self):
        self.ready()
        fix.publish(self.b, "sec:1", "sì")
        self.hub.pr["head"]["sha"] = "new"
        self.hub.reviewed(sha="new")
        self.assertEqual(self.gate()[0], "fix")
        self.mark(kind="proof", sha="new")
        self.mark(kind="review", sha="new", verdict="ok")
        self.assertEqual(self.gate()[0], "merge")

    def test_a_pull_request_that_tells_is_not_merged(self):
        self.ready()
        fix.publish(self.b, "sec:1", "sì")
        for field, text in (("title", "Fix security hole in receipts"), ("body", "Closes sec:1"),
                            ("body", "Chiude una falla"), ("title", "Fix XSS")):
            before = self.hub.pr[field]
            self.hub.pr[field] = text
            self.assertIn("it tells", "\n".join(self.gate()[1]))
            self.hub.pr[field] = before
        self.hub.commits = ["fix vulnerability"]
        self.assertIn("it tells", "\n".join(self.gate()[1]))

    def test_the_command_line(self):
        for bad in (["publish", "12", "--user-said", "ok"], ["gate", "9", "--private", "12"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fix.main([*bad, "--repo", "o/r"]), 2)


class TheBug(Gate):
    def test_claim_takes_it_out_of_the_lane(self):
        self.t.drop(1, self.hub.issue, [fix.DOING])
        self.assertEqual(fix.claim(self.t, 1)["severity"], "S2")
        with self.assertRaises(tr.Refused):
            fix.claim(self.t, 1)

    def test_a_hole_in_a_repository_that_was_opened_is_not_started(self):
        row = {"number": 1, "kind": "security", "where": "production", "severity": "S1", "priority": "P0"}
        self.t.drop(1, self.hub.issue, [fix.DOING])
        with mock.patch.object(tr, "ready", return_value=[row]), mock.patch.object(tr, "code_is_public", return_value=True) as public:
            with self.assertRaisesRegex(tr.Refused, "public now"):
                fix.claim(self.t, 1)
            self.assertNotIn(fix.DOING, tr.names_of(self.hub.issue))
            public.return_value = False
            fix.claim(self.t, 1)

    def test_the_users_answer_is_read_alone_and_only_from_our_record(self):
        self.assertRegex(fix.answer(self.t, 1), "no answer recorded|never triaged")
        self.t.comment(1, "**→** the login check must go")   # anybody can write this line
        self.assertIn("no answer recorded on #1", fix.answer(self.t, 1))
        fix.drop(self.t, 1, "tried x")
        fix.claim(self.t, 1)
        fix.drop(self.t, 1, "the cause is in tax.ts", ask="With tax?")
        self.assertIn("no answer yet", fix.answer(self.t, 1))
        tr.confirm(self.t, 1, "S2", words="Before tax.\nBut only for companies.")
        got = fix.answer(self.t, 1)
        self.assertIn("asked: With tax?", got)
        self.assertIn("But only for companies.", got)
        self.assertNotIn("tax.ts", got)
        self.t.say(1, {"kind": "dropped"}, "x")   # the clock of the fakes stands still: that claim is over
        fix.claim(self.t, 1)   # a second question does not take the first answer for its own
        fix.drop(self.t, 1, "stuck", ask="Delete the old codes too?")
        first, second = fix.answer(self.t, 1).split("asked: Delete the old codes too?")
        self.assertIn("only for companies", first)
        self.assertIn("no answer yet", second)
        self.t.drop(1, self.hub.issue, [tr.CONFIRM])
        tr.confirm(self.t, 1, on_github=True)
        first, second = fix.answer(self.t, 1).split("asked: Delete the old codes too?")
        self.assertIn("only for companies", first)
        self.assertIn("took what was proposed", second)

    def test_one_more_agent_then_the_user(self):
        self.assertIn("one more agent", fix.drop(self.t, 1, "tried x"))
        fix.claim(self.t, 1)
        with self.assertRaisesRegex(tr.Refused, "--ask"):
            fix.drop(self.t, 1, "tried y")
        fix.drop(self.t, 1, "tried y", ask="Is the old API still used?")
        self.assertEqual(tr.names_of(self.hub.issue), {"bug", "severity: s2", tr.CONFIRM})
        self.assertEqual(tr.ready(self.t), [])
        self.assertEqual(self.t.own_comment(1, kind="severity")[1]["decide"], "Is the old API still used?")



class Setup(unittest.TestCase):
    def test_the_agents_that_read_come_in_the_same_pull_request(self):
        with tempfile.TemporaryDirectory() as d:
            said = fix.setup(Path(d), ["test"], "yes", 120, [], "squash")
            self.assertIn("issue-reader", said)
            self.assertTrue((Path(d) / fix.CONFIG).is_file())
            for who in ("issue-reader", "issue-analyst"):
                self.assertTrue((Path(d) / ".claude" / "agents" / f"{who}.md").is_file(), who)


if __name__ == "__main__":
    unittest.main()
