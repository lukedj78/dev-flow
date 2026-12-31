"""Tests for photos.py.

    cd git-flow/scripts && python3 -m unittest test_photos
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import photos  # noqa: E402


def browser() -> bool:
    try:
        return subprocess.run(["node", str(photos.PROBE), "--find-browser"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


class Photos(unittest.TestCase):
    def test_what_is_a_screen(self):
        yes = ["app/page.tsx", "app/globals.css", "messages/it.json", "public/logo.svg", "src/A.vue"]
        no = ["lib/price.ts", "app/api/route.ts", "e2e/cart.spec.tsx", "components/a.test.tsx", "docs/shot.png", "README.md", "package.json", ".claude/x.html"]
        self.assertEqual(photos.screens(yes + no), yes)

    def test_two_addresses_never_have_the_same_name(self):
        self.assertEqual([photos.name_of(x) for x in ("/", "/en/cart?a=1", "/../x")], ["home", "en-cart-a-1", "x"])

    def repo(self, name: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        def git(*a):
            subprocess.run(["git", "-C", tmp.name, "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True)
        git("init", "-q")
        (root / "index.html").write_text("<h1>Shop</h1>")
        git("add", "-A")
        git("commit", "-qm", "a")
        (root / name).write_text("<h1>Cart</h1>")
        git("add", "-A")
        git("commit", "-qm", "b")
        here = os.getcwd()
        os.chdir(root)
        self.addCleanup(os.chdir, here)
        return root

    def go(self, root: Path, *pages: str, start: str | None = None, **over) -> int:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        with mock.patch("builtins.print"):
            return photos.main(["--start", start or f"sh -c '{sys.executable} -m http.server {self.port} --bind 127.0.0.1 >/dev/null 2>&1; true'", "--url", f"http://127.0.0.1:{self.port}",
                                "--out", str(root / "out"), "--wait", "20", *pages])

    def test_no_screen_changed_and_nothing_starts(self):
        root = self.repo("price.ts")
        self.assertEqual(self.go(root, "/", start="touch started"), 0)
        self.assertFalse((root / "started").exists())

    def test_an_app_that_stops_or_a_bad_page_is_said(self):
        root = self.repo("cart.html")
        self.assertEqual(self.go(root, "/", start="false"), 1)
        self.assertEqual(self.go(root, "/", start="no-such-command-here"), 2)
        self.assertEqual(self.go(root, "//elsewhere.example"), 2)

    @unittest.skipUnless(browser(), "no browser, or no node")
    def test_it_takes_each_page_and_leaves_nothing_running(self):
        root = self.repo("cart.html")
        self.assertEqual(self.go(root, "/", "/cart.html"), 0)
        self.assertEqual(sorted(x.name for x in (root / "out").iterdir()),
                         ["1-home-1440-1.png", "1-home-390-1.png", "2-cart-html-1440-1.png", "2-cart-html-390-1.png"])
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), timeout=2)


if __name__ == "__main__":
    unittest.main()
