"""Tests for version_check.py, on real repositories in a temp folder and no network.

    cd dev-flow/scripts && python3 -m unittest test_version_check -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import version_check as vc  # noqa: E402

GATE = "git-flow/scripts/gitflow.py"
HOOK = "registry-intake/scripts/registry_intake.py"


def git(at: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(at), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name).resolve()
        self.origin, self.app = self.tmp / "origin", self.tmp / "app"
        self.app.mkdir()
        self.put(self.origin / "install.sh", "")
        self.put(self.origin / GATE, "VERSION = 6\n")
        self.put(self.origin / HOOK, "hook 1\n")
        git(self.origin, "init", "-q", "-b", "main")
        self.first = self.commit()
        self.clone = self.tmp / "a clone"
        git(self.tmp, "clone", "-q", str(self.origin), str(self.clone))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def put(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self) -> str:
        git(self.origin, "add", "-A")
        git(self.origin, "commit", "-q", "--allow-empty", "-m", "x")
        return git(self.origin, "rev-parse", "HEAD")

    def report(self, suite: Path, remote: str | None = None) -> tuple[int, str]:
        code, lines = vc.report(self.app, suite, remote or str(self.origin))
        return code, "\n".join(lines)

    def copy(self, **stamp) -> Path:
        """What install.sh leaves: the skills, no history."""
        skills = self.tmp / "skills"
        for s in ("git-flow", "registry-intake"):
            shutil.copytree(self.clone / s, skills / s)
        if stamp:
            self.put(skills / vc.STAMP, json.dumps(stamp))
        return skills


class Version(Fixture):
    def test_a_clone_on_main_is_up_to_date(self) -> None:
        code, out = self.report(self.clone)
        self.assertEqual(code, 0, out)
        self.assertIn(f"up to date with main ({self.first[:7]})", out)

    def test_a_clone_left_behind_says_so_and_its_command_works(self) -> None:
        self.commit()
        code, out = self.report(self.clone)
        self.assertEqual(code, 1)
        self.assertIn("behind main", out)
        command = next(x for x in out.splitlines() if "Before the work: " in x).split("Before the work: ")[1]
        subprocess.run(["bash", "-c", command], check=True, capture_output=True)      # a path with a space in it
        self.assertEqual(self.report(self.clone)[0], 0)

    def test_the_command_works_on_a_shallow_and_on_a_detached_clone(self) -> None:
        for name, args in (("shallow", ["--depth", "1"]), ("detached", [])):
            with self.subTest(name):
                there = self.tmp / name
                git(self.tmp, "clone", "-q", *args, f"file://{self.origin}", str(there))
                if name == "detached":
                    git(there, "checkout", "-q", "--detach")
                self.commit()
                self.assertEqual(self.report(there)[0], 1)
                subprocess.run(["bash", "-c", vc.how(vc.installed(there))], check=True, capture_output=True)
                self.assertEqual(self.report(there)[0], 0)

    def test_the_commits_are_counted_when_they_are_here(self) -> None:
        self.commit()
        self.commit()
        git(self.clone, "fetch", "-q")
        self.assertIn("2 commits behind main", self.report(self.clone)[1])

    def test_work_on_top_of_main_is_not_behind(self) -> None:
        git(self.clone, "commit", "-q", "--allow-empty", "-m", "mine")
        self.assertEqual(self.report(self.clone)[0], 0)

    def test_an_installed_copy_is_read_from_its_record(self) -> None:
        skills = self.copy(commit=self.first, source=str(self.clone), platform="codex", edited=False)
        self.assertEqual(self.report(skills)[0], 0)
        self.commit()
        code, out = self.report(skills)
        self.assertEqual(code, 1)
        self.assertIn("install.sh --platform codex", out)
        shutil.rmtree(self.clone)                     # the clone it came from is gone
        self.assertIn("clone https://github.com/lukedj78/dev-flow", self.report(skills)[1])

    def test_the_command_updates_the_folder_that_is_behind_not_the_platform_s_default(self) -> None:
        # Luca's Mac, 2026-12-30: ~/.codex/skills was behind, and the command updated ~/.claude/skills
        for platform, var in (("claude", "CLAUDE_SKILLS_DIR"), ("codex", "DEV_FLOW_SKILLS_DIR")):
            with self.subTest(platform):
                self.put(self.origin / "install.sh", f'#!/bin/sh\nprintf "%s|%s" "${var}" "$2" > "{self.tmp}/ran"\n')
                (self.origin / "install.sh").chmod(0o755)
                self.commit()
                skills = self.copy(commit=self.first, source=str(self.clone), platform=platform)
                subprocess.run(["bash", "-c", vc.how(vc.installed(skills))], check=True, capture_output=True)
                self.assertEqual((self.tmp / "ran").read_text(), f"{skills}|{platform}")
                shutil.rmtree(skills)

    def test_a_copy_without_a_record_is_unknown_never_current(self) -> None:
        for stamp in ({}, {"commit": "x", "source": "/"}, {"commit": None, "source": "/"}, {"source": "/"}):
            with self.subTest(stamp=stamp):
                skills = self.copy(**stamp)
                code, out = self.report(skills)
                self.assertEqual(code, 3)
                self.assertIn("cannot tell which version", out)
                shutil.rmtree(skills)

    def test_a_skills_folder_inside_another_repository_is_not_a_clone(self) -> None:
        skills = self.copy()
        git(self.tmp, "init", "-q")                   # ~/.claude kept under git
        self.assertEqual(vc.installed(skills)["kind"], "unknown")

    def test_no_answer_from_github_is_not_up_to_date(self) -> None:
        code, out = self.report(self.clone, str(self.tmp / "nowhere"))
        self.assertEqual(code, 3)
        self.assertIn("NOT checked", out)

    def test_github_counts_what_is_not_here_and_a_refusal_is_not_zero(self) -> None:
        a, b = "a" * 40, "b" * 40
        with mock.patch("urllib.request.urlopen", side_effect=OSError):
            self.assertIsNone(vc.missing(a, b, None, vc.REMOTE))
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = b'{"ahead_by": 35}'
        with mock.patch("urllib.request.urlopen", return_value=answer):
            self.assertEqual(vc.missing(a, b, None, vc.REMOTE), 35)


class Project(Fixture):
    def test_a_project_with_the_same_files_is_quiet(self) -> None:
        shutil.copytree(self.clone / "git-flow/scripts", self.app / ".github/git-flow")
        code, out = self.report(self.clone)
        self.assertEqual((code, len(out.splitlines())), (0, 1), out)

    def test_old_changed_and_newer_copies_are_told_apart(self) -> None:
        gate = self.app / ".github/git-flow/gitflow.py"
        for text, says, code in (("VERSION = 4\n", "version 4, dev-flow has 6 → git-flow §Updating", 1),
                                 ("x\n", "without a number", 1), ("VERSION = 6\n# mine\n", "somebody changed it", 1),
                                 ("VERSION = 9\n", "update dev-flow, not the project", 1), ("VERSION = 6\r\n", "up to date", 0)):
            with self.subTest(text=text):
                gate.parent.mkdir(parents=True, exist_ok=True)
                gate.write_bytes(text.encode())
                got, out = self.report(self.clone)
                self.assertEqual(got, code, out)
                self.assertIn(says, out)

    def test_a_copy_without_a_number_is_compared_by_its_text(self) -> None:
        self.put(self.app / ".claude/hooks/registry_intake.py", "hook 0\n")
        self.assertIn(".claude/hooks/registry_intake.py — differs", self.report(self.clone)[1])

    def test_the_packages_of_a_monorepo_are_looked_at(self) -> None:
        lint = "design-md-to-app/assets/lint/lint-debt.mjs"
        self.put(self.clone / lint, "new")
        self.put(self.app / "packages/eslint-config/scripts/lint-debt.mjs", "old")
        self.assertIn("packages/eslint-config/scripts/lint-debt.mjs", self.report(self.clone)[1])

    def test_a_workflow_that_downloads_an_older_commit(self) -> None:
        flow = self.app / ".github/workflows/door.yml"
        other = "c" * 40
        for text in (f"run: git fetch -q --depth 1 https://github.com/lukedj78/dev-flow {self.first} && x",
                     f"repository: lukedj78/dev-flow\n          ref: {self.first}"):
            with self.subTest(text=text):
                self.put(flow, f"uses: actions/checkout@{other}\n{text}\nuses: a/b@{other}\n")
                self.assertEqual(vc.pins(self.app), [(".github/workflows/door.yml", self.first)])
        self.assertEqual(self.report(self.clone)[0], 0)
        self.commit()
        git(self.clone, "pull", "-q")
        code, out = self.report(self.clone)
        self.assertEqual(code, 1)
        self.assertIn(f"door.yml — {self.first[:7]}, 1 commit behind main", out)

    def door(self) -> Path:
        """A door that loads a module, that loads another, in other skills; and the project's workflow, fixed at that commit."""
        self.put(self.origin / vc.DOOR, 'S = ("bug-fix",)\nM = "door.yml"\ndef f():\n    import fix\n')
        self.put(self.origin / "git-flow/assets/door.yml", "a\n")
        self.put(self.origin / "bug-fix/scripts/fix.py", 'from deep import x\nP = "loaded.py"\n')
        for f in ("deep", "loaded", "unused"):
            self.put(self.origin / f"bug-fix/scripts/{f}.py", "x = 1\n")
        pin = self.commit()
        flow = self.app / ".github/workflows/door.yml"
        self.put(flow, f"run: git fetch https://github.com/lukedj78/dev-flow {pin}\nrun: python3 dev-flow/{vc.DOOR} decide\n")
        return flow

    def test_a_door_is_behind_only_when_a_file_it_uses_changed(self) -> None:
        flow = self.door()
        for depth in ([], ["--depth", "1"]):                 # with the old commit here, and without
            self.put(self.origin / "bug-fix/scripts/unused.py", f"x = {len(depth)}2\n")
            self.put(self.origin / "git-flow/SKILL.md", f"{depth}\n")
            self.commit()
            there = self.tmp / f"suite{len(depth)}"
            git(self.tmp, "clone", "-q", *depth, f"file://{self.origin}", str(there))
            code, out = self.report(there, f"file://{self.origin}")
            self.assertEqual((code, "door.yml" in out), (0, False), out)
        for f in (vc.DOOR, "git-flow/assets/door.yml", "bug-fix/scripts/fix.py", "bug-fix/scripts/deep.py", "bug-fix/scripts/loaded.py"):
            with self.subTest(f):
                before = (self.origin / f).read_text()
                self.put(self.origin / f, before + "# new\n")
                self.commit()
                there = self.tmp / f.replace("/", "-")
                git(self.tmp, "clone", "-q", str(self.origin), str(there))
                code, out = self.report(there)
                self.assertEqual(code, 1)
                self.assertIn(f"changed for the door since: {f}", out)
                self.put(self.origin / f, before)
                self.commit()
        # a workflow that runs something else too: an agent there may read any page
        flow.write_text(flow.read_text() + "run: python3 dev-flow/bug-triage/scripts/triage.py tidy\n")
        git(self.clone, "pull", "-q")
        self.assertIn("behind main", self.report(self.clone)[1])

    def test_a_door_that_cannot_be_compared_is_named(self) -> None:
        self.door()
        self.commit()
        git(self.clone, "pull", "-q")
        with mock.patch.object(vc, "changed", return_value=None):
            code, out = self.report(self.clone)
        self.assertEqual(code, 1)
        self.assertIn("whether the door changed was NOT checked", out)

    def test_the_real_door_and_what_python_really_loads(self) -> None:
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import door; "
                "print('\\n'.join(m.__file__ for m in list(sys.modules.values()) if getattr(m, '__file__', None)))")
        r = subprocess.run([sys.executable, "-c", code, str(vc.SUITE / "git-flow/scripts")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        loaded = {str(Path(p).resolve().relative_to(vc.SUITE)) for p in r.stdout.split("\n")
                  if p and vc.SUITE in Path(p).resolve().parents}
        self.assertGreater(len(loaded), 5)
        self.assertEqual(loaded - set(vc.door_files(vc.SUITE)), set())

    def test_every_file_in_the_list_exists_in_dev_flow(self) -> None:
        for _, source, _ in vc.COPIED:
            self.assertTrue((vc.SUITE / source).is_file(), source)


class Doors(Fixture):
    def test_show_state_says_it_first_and_the_switch_turns_it_off(self) -> None:
        for off in (False, True):
            env = {k: v for k, v in os.environ.items() if k != "DEV_FLOW_VERSION_CHECK"}
            if off:
                env["DEV_FLOW_VERSION_CHECK"] = "off"
            else:                                      # no git, no network: the line must be there all the same
                env["PATH"] = str(self.tmp)
            r = subprocess.run([sys.executable, str(HERE / "show_state.py"), str(self.app)], capture_output=True, text=True, env=env)
            self.assertEqual("dev-flow: " in r.stdout.splitlines()[0], not off, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
