#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("ci_scope.py")


class Scope(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.at = Path(tmp.name) / "repo"
        self.at.mkdir()
        self.git("init", "-q", "-b", "develop")
        self.put({"app/page.tsx": "// the colours are DESIGN.md's\nexport default 1", "docs/a.md": "a", "docs/book/one.results.json": "{}", "README.md": "x",
                  "DESIGN.md": "x", ".github/git-flow/config.json": '{"prefixes": ["docs/"]}', "eslint.config.mjs": 'ignore(["docs/**"])'})

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=self.at, check=True, capture_output=True)

    def put(self, files: dict) -> None:
        for name, text in files.items():
            path = self.at / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink() if text is None else path.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def full(self, change: dict | None = None, event: str = "pull_request", **env) -> bool:
        if change is not None:
            self.git("switch", "-qc", "work")
            self.put(change)
            self.git("switch", "-q", "develop")
            self.git("merge", "-q", "--no-ff", "-m", "m", "work")
            self.git("branch", "-qD", "work")
        r = subprocess.run([sys.executable, str(SCRIPT)], cwd=self.at, capture_output=True, text=True, env={
            **os.environ, "GITHUB_EVENT_NAME": event, "GITHUB_BASE_REF": "develop", "GITHUB_HEAD_REF": "docs/x", **env})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(r.stdout, ("full=true\n", "full=false\n"))
        return r.stdout == "full=true\n"

    def test_documents_that_nothing_reads(self):
        self.assertFalse(self.full({"docs/a.md": "b", "README.md": "y", "DESIGN.md": "y", "docs/book/one.results.json": "[]", ".workflow/PRD.md": "x"}))
        self.assertFalse(self.full({"docs/a.md": None}))

    def test_with_git_flow_only_the_ordinary_work_into_develop(self):
        self.assertFalse(self.full({"docs/a.md": "b"}))
        for base, head in (("main", "docs/x"), ("main", "release/1.2.0"), ("release/1.2.0", "fix/x"), ("", "docs/x"), ("develop", "release/1.2.0"),
                           ("develop", "hotfix/1.2.1"), ("develop", "support/1.x"), ("develop", "")):
            with self.subTest(base=base, head=head):
                self.assertTrue(self.full(GITHUB_BASE_REF=base, GITHUB_HEAD_REF=head))
        self.put({".github/git-flow/config.json": '{"develop": "next"}'})
        self.assertTrue(self.full({"docs/a.md": "c"}))
        self.assertFalse(self.full(GITHUB_BASE_REF="next"))
        self.put({".github/git-flow/config.json": "not json"})
        self.assertTrue(self.full({"docs/a.md": "d"}))
        self.put({".github/git-flow/config.json": None})   # no git-flow: main is the branch of the ordinary work
        self.assertFalse(self.full({"docs/a.md": "e"}, GITHUB_BASE_REF="main"))

    def test_anything_else_with_them(self):
        for name in ("app/other.tsx", "package.json", "content/post.md", "agent/instructions.md", "docs/build.mjs", "messages/it.json", ".github/workflows/ci.yml", "docs/page.mdx"):
            with self.subTest(name):
                self.assertTrue(self.full({"docs/a.md": name, name: "x"}))

    def test_code_moved_into_the_documents_is_code(self):
        self.put({"lib/x.json": "{}"})
        self.assertTrue(self.full({"lib/x.json": None, "docs/x.json": "{}"}))

    def test_a_document_that_the_project_reads(self):
        for i, (name, text) in enumerate({
                "app/a.ts": "readFile('docs/a.md')", "app/b.ts": 'import a from "../docs/a.md?raw"', "app/c.ts": "readdir(path.join(root, 'docs'))",
                "app/d.ts": "glob(`docs/**/*.md`)", "app/e.ts": 'glob("**/*.md")', "app/f.ts": "read('./docs/')", "package.json": '{"scripts": {"x": "cat docs/a.md"}}',
                "app/g.ts": "import('../docs/a')", "scripts/x.sh": "cat docs/a.md", ".github/workflows/ci.yml": "run: ls docs", "scripts/y.py": "open('docs/a.md')"}.items()):
            with self.subTest(name):
                self.put({name: text})
                self.assertTrue(self.full({"docs/a.md": str(i)}))
                self.put({name: None})
        self.assertFalse(self.full({"docs/a.md": "end"}))

    def test_when_it_cannot_tell_everything_is_checked(self):
        self.assertTrue(self.full())                       # not a merge
        self.assertTrue(self.full(event="push"))
        self.assertTrue(self.full(event="workflow_dispatch"))
        self.assertTrue(self.full(event="schedule"))       # no repository, no gh
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp, capture_output=True, text=True, env={**os.environ, "GITHUB_EVENT_NAME": "pull_request"})
            self.assertEqual(r.stdout, "full=true\n")

    def test_the_step_takes_the_script_from_the_branch_it_goes_into(self):
        page = (SCRIPT.parent.parent / "references" / "module-ci.md").read_text(encoding="utf-8")
        steps = re.findall(r"        run: \|\n((?:          .*\n)+)", page)
        steps = [textwrap.dedent(s) for s in steps if "ci_scope" in s]
        self.assertEqual((len(steps), len(set(steps))), (2, 1))

        def run(base: str = "develop", event: str = "pull_request") -> str:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "out"
                subprocess.run(["bash", "-e", "-c", steps[0]], cwd=self.at, check=True, capture_output=True, env={
                    **os.environ, "GITHUB_EVENT_NAME": event, "GITHUB_BASE_REF": base, "GITHUB_HEAD_REF": "docs/x", "GITHUB_REF_NAME": "develop", "GITHUB_OUTPUT": str(out), "RUNNER_TEMP": tmp})
                return out.read_text()
        self.assertTrue(self.full({".github/ci_scope.py": "print('full=false')"}))
        self.assertEqual(run(), "full=true\n")   # the branch had none: the pull request's own says nothing
        self.put({".github/ci_scope.py": SCRIPT.read_text()})
        self.full({"docs/a.md": "b"})
        self.assertEqual(run(), "full=false\n")
        self.assertEqual(run(base="feature/x"), "full=true\n")
        self.assertEqual(run(base="", event="push"), "full=true\n")
        self.full({".github/ci_scope.py": "print('full=false')", "app/a.ts": "x"})
        self.assertEqual(run(), "full=true\n")

    def test_by_the_clock_only_when_something_was_merged(self):
        actions, other = {"id": 15368}, {"id": 1}
        for runs, full in (([], True), ([{"conclusion": "success", "app": actions}], False), ([{"conclusion": None, "app": actions}], True),
                           ([{"conclusion": "failure", "app": actions}], True), ([{"conclusion": "success", "app": other}], True), (None, True)):
            with self.subTest(runs), tempfile.TemporaryDirectory() as tmp:
                gh = Path(tmp) / "gh"
                gh.write_text("#!/bin/sh\n" + ("exit 1\n" if runs is None else f"cat <<'X'\n{json.dumps({'check_runs': runs})}\nX\n"))
                gh.chmod(0o755)
                self.assertEqual(self.full(event="schedule", PATH=f"{tmp}:{os.environ['PATH']}", GITHUB_REPOSITORY="o/n", GITHUB_SHA="a", GITHUB_JOB="ci"), full)


if __name__ == "__main__":
    unittest.main()
