#!/usr/bin/env python3
"""Tests for attach.py: a real git remote on disk, GitHub's answers faked."""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attach as at  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n"


def sh(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


class Attach(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.remote, self.root = self.tmp / "acme" / "shop.git", self.tmp / "work"
        sh("git", "init", "-q", "--bare", str(self.remote))
        sh("git", "init", "-q", str(self.root))
        sh("git", "-C", str(self.root), "remote", "add", "origin", str(self.remote))
        self.labels: list = []
        self.private, self.comments = False, []
        patch = mock.patch.object(at, "gh", self.gh)
        patch.start()
        self.addCleanup(patch.stop)

    def gh(self, path: str, body: dict | None = None):
        if body:
            self.comments.append({"body": body["body"], "html_url": f"https://x/{len(self.comments) + 1}"})
            return self.comments[-1]
        if "/comments" in path:
            return self.comments
        return {"labels": [{"name": n} for n in self.labels]} if "/issues/" in path else {"private": self.private}

    def pic(self, name: str, data: bytes = b"") -> str:
        (self.tmp / name).write_bytes(PNG + (data or name.encode()))
        return str(self.tmp / name)

    def run_it(self, *shots: str, number: str = "7", extra: tuple = ("--only-test-data",)) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = at.main([number, "--repo", "acme/shop", "--root", str(self.root),
                          *(x for s in shots for x in ("--shot", s)), *extra])
        return rc, out.getvalue()

    def files(self) -> list[str]:
        return sh("git", "-C", str(self.remote), "ls-tree", "-r", "--name-only", at.BRANCH).splitlines()

    def commits(self) -> int:
        return int(sh("git", "-C", str(self.remote), "rev-list", "--count", at.BRANCH))

    def test_a_label_or_a_path_with_an_equals_sign(self) -> None:
        self.assertEqual(at.read_shot(f"text at font=32={self.pic('a.png')}")[0], "text at font=32")
        self.assertEqual(at.read_shot(f"after={self.pic('w=390.png')}")[0], "after")
        with self.assertRaisesRegex(at.Refused, "no picture at missing.png"):
            at.read_shot("font=32=missing.png")
        with self.assertRaises(at.Refused):
            at.read_shot(self.pic("b.png"))

    def test_before_and_after_side_by_side(self) -> None:
        rc, out = self.run_it(f"before={self.pic('a.png')}", f"after={self.pic('b.png')}")
        self.assertEqual(rc, 0, out)
        body = self.comments[0]["body"]
        self.assertIn("| before | after |", body)
        head = sh("git", "-C", str(self.remote), "rev-parse", at.BRANCH)
        self.assertEqual(body.count(f"https://github.com/acme/shop/blob/{head}/7/"), 2)
        self.assertEqual(len([f for f in self.files() if f.startswith("7/")]), 2)
        self.assertIn("vercel.json", self.files())
        # "#7" in the message would add a line to the issue's history for every picture
        self.assertNotIn("#", sh("git", "-C", str(self.remote), "log", "-1", "--format=%B", at.BRANCH))

    def test_the_project_is_left_as_it_was(self) -> None:
        self.run_it(f"a={self.pic('a.png')}")
        self.assertEqual(sh("git", "-C", str(self.root), "status", "--porcelain"), "")
        self.assertEqual(sh("git", "-C", str(self.root), "branch", "--list"), "")

    def test_a_second_issue_keeps_the_first_ones_pictures(self) -> None:
        self.run_it(f"a={self.pic('a.png')}")
        self.run_it(f"b={self.pic('b.png')}", number="8")
        self.assertEqual({f.split("/")[0] for f in self.files()}, {"7", "8", "vercel.json"})

    def test_the_same_pictures_twice_make_one_comment(self) -> None:
        shot = f"a={self.pic('a.png')}"
        self.run_it(shot)
        rc, out = self.run_it(shot)
        self.assertEqual((rc, len(self.comments), self.commits()), (0, 1, 1))
        self.assertIn("there already", out)

    def test_another_agent_pushed_meanwhile(self) -> None:
        self.run_it(f"a={self.pic('a.png')}")
        shot, real, once = f"b={self.pic('b.png')}", at.git, []

        def git(root, *args, **kw):
            if args[0] == "push" and not once:
                once.append(1)
                at.store(self.root, 9, [("c", PNG + b"c", "png")])
            return real(root, *args, **kw)
        with mock.patch.object(at, "git", git):
            rc, out = self.run_it(shot, number="8")
        self.assertEqual(rc, 0, out)
        self.assertEqual({f.split("/")[0] for f in self.files()}, {"7", "8", "9", "vercel.json"})

    def test_no_word_on_the_data_no_picture(self) -> None:
        rc, out = self.run_it(f"a={self.pic('a.png')}", extra=())
        self.assertEqual((rc, self.comments), (2, []))
        self.assertIn("--only-test-data", out)

    def test_a_security_issue_on_public_code_gets_none(self) -> None:
        self.labels = ["kind: security"]
        rc, _ = self.run_it(f"a={self.pic('a.png')}")
        self.assertEqual((rc, self.comments), (2, []))
        self.assertEqual(sh("git", "-C", str(self.remote), "branch", "--list"), "")
        self.private = True
        self.assertEqual(self.run_it(f"a={self.pic('a.png')}")[0], 0)

    def test_what_is_not_a_picture_is_refused(self) -> None:
        for name, data in (("env.png", b"TOKEN=1"), ("x.svg", b"<svg onload='x'/>")):
            (self.tmp / name).write_bytes(data)
            self.assertEqual(self.run_it(f"a={self.tmp / name}")[0], 2)

    def test_too_big_or_too_many(self) -> None:
        with mock.patch.object(at, "MAX_BYTES", 4):
            self.assertEqual(self.run_it(f"a={self.pic('a.png')}")[0], 2)
        self.assertEqual(self.run_it(*[f"a={self.pic('a.png')}"] * 7)[0], 2)

    def test_another_project_is_refused(self) -> None:
        sh("git", "-C", str(self.root), "remote", "set-url", "origin", "https://github.com/acme/other.git")
        self.assertEqual(self.run_it(f"a={self.pic('a.png')}")[0], 2)

    def test_words_from_outside_stay_words(self) -> None:
        self.run_it(f"a](http://evil) @luca | <b>x={self.pic('a.png')}")
        body = self.comments[0]["body"].replace("<!--", "")
        for bad in ("](http://evil", "@luca", "<b>"):
            self.assertNotIn(bad, body)

    def test_no_right_to_push_is_not_a_wall(self) -> None:
        real = at.git

        def git(root, *args, **kw):
            if args[0] == "push":
                raise at.Unable("403")
            return real(root, *args, **kw)
        with mock.patch.object(at, "git", git):
            rc, out = self.run_it(f"a={self.pic('a.png')}")
        self.assertEqual((rc, self.comments), (3, []))
        self.assertIn("in words", out)


if __name__ == "__main__":
    unittest.main()
