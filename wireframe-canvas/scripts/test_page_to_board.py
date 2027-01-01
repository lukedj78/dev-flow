"""Tests for page_to_board.mjs: a real headless Chrome, two fixture pages served on this machine.

    cd wireframe-canvas/scripts && python3 -m unittest test_page_to_board

Skipped (and counted as skipped by run_skill_tests.py) without Node >= 22 or an installed Chrome, Chromium or Edge.
"""

from __future__ import annotations

import functools
import http.server
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "page_to_board.mjs"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", str(SCRIPT), *args], capture_output=True, text=True, timeout=180)


def has_browser() -> bool:
    return bool(shutil.which("node")) and run("--find-browser").returncode == 0


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class Input(unittest.TestCase):
    def test_bad_input_is_refused(self):
        for args, why in [(["--out", "x"], "usage"), (["--out", "x", "A1=page.html"], "http"), (["--out", "x", "A/1=http://localhost/"], "letters"),
                          (["--out", "x", "A1=file:///etc/hosts"], "http"), (["--dark", "night", "--out", "x", "A1=http://localhost/"], "--dark"),
                          (["--out", "x", "--widths", "1440,1200", "A1=http://localhost/"], "--widths"),
                          (["--out", "x", "A1=http://localhost/", "A1=http://localhost/b"], "twice")]:
            r = run(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn(why, r.stderr)

    def test_link_writes_the_addresses_and_says_what_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "A1-desktop.dc.html").write_text('<img src="/_blob/0123456789abcdef.webp"><img src="/_blob/fedcba9876543210.png">')
            (out / "assets.json").write_text('{"0123456789abcdef.webp": "/_blob/up1"}')
            r = run("--out", d, "--link")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('src="/_blob/up1"', (out / "A1-desktop.dc.html").read_text())
            self.assertIn("assets/fedcba9876543210.png", r.stdout)
            self.assertIn("nothing changed", run("--out", d, "--link").stdout)
            (out / "assets.json").write_text('{"0123456789abcdef.webp": "https://example.com/x.webp"}')
            self.assertEqual(run("--out", d, "--link").returncode, 2)


@unittest.skipUnless(has_browser(), "needs Node >= 22 and an installed Chrome, Chromium or Edge")
class Boards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(HERE / "fixtures" / "board")))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.at = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.args = ["--out", str(cls.out), "--dark", "class:dark", "--title", "A1=Ordini", "--until", "window.ready || document.querySelector('dialog')",
                    f"A1={cls.at}/page.html", f"A2={cls.at}/other.html"]
        cls.first = run("--check", *cls.args)
        cls.desktop = cls.read("A1-desktop")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    @classmethod
    def read(cls, name: str) -> str:
        path = cls.out / f"{name}.dc.html"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def test_the_boards_look_like_the_pages(self):
        self.assertEqual(self.first.returncode, 0, self.first.stdout + self.first.stderr)
        self.assertEqual(len(re.findall(r"% differs", self.first.stdout)), 8, self.first.stdout)
        self.assertNotIn("LOOK", self.first.stdout)
        self.assertTrue((self.out / "check" / "A1-phone-board.png").is_file())

    def test_a_board_is_what_the_canvas_reads(self):
        html = self.desktop
        for part in ('<script src="./support.js"></script>', "<x-dc>", "<helmet>", 'data-dc-script data-props=\'{"$preview":{"width":1440,', '<html lang="it">',
                     "<title>A1 · Ordini · desktop</title>"):
            self.assertIn(part, html)
        self.assertNotIn("data:", html)
        self.assertNotIn("{{name}}", html)   # on the canvas that is a hole, and it would be drawn empty
        self.assertFalse(re.search(r'style="[^"]*url\(', html), "url() is not read from a style attribute")
        self.assertNotRegex(html, r"@(asset|picture|link)\(")
        self.assertNotIn("oklch", html)
        board = json.loads((self.out / "boards.json").read_text(encoding="utf-8"))["A1-phone.dc.html"]
        self.assertEqual((board["title"], board["w"]), ("A1 · Ordini · phone", 390))

    def test_words_stay_words_and_only_the_canvas_is_a_picture(self):
        html = self.desktop
        self.assertIn(">Pagina 1 di 7</div>", html)            # six texts to the browser, one to who reads
        self.assertIn(">3</span>", html)                        # made by CSS
        self.assertIn("text-overflow:ellipsis", html)
        self.assertRegex(html, r'<input [^>]*placeholder="Numero o cliente"[^>]*aria-label="Cerca"')
        self.assertRegex(html, r'<input type="checkbox"[^>]*checked=""')
        for hidden in ("nascosto", "solo per lo screen reader", "<script>", "<canvas"):
            self.assertNotIn(hidden, html)
        self.assertRegex(html, r'<img src="/_blob/[0-9a-f]{16}\.webp" alt="Andamento"')
        kinds = sorted(p.suffix for p in (self.out / "assets").iterdir())
        self.assertEqual(kinds, [".svg", ".webp"])

    def test_dark_is_another_drawing_and_a_page_without_it_is_told(self):
        self.assertIn("background-color:#111111", self.read("A1-desktop-dark"))
        self.assertNotIn("background-color:#111111", self.desktop)
        self.assertEqual(self.first.stdout.count("--dark did not change this page"), 2)

    def test_a_dialog_is_drawn_over_the_window_and_screens_are_linked(self):
        html = self.read("A2-desktop")
        self.assertIn('"width":1440,"height":900', html)       # not the page under it, which is taller
        self.assertIn("background-color:rgba(0, 0, 0, 0.5)", html)
        self.assertIn('href="A1-desktop.dc.html"', html)
        self.assertIn('href="A2-desktop.dc.html"', self.desktop)
        self.assertNotIn("example.com", self.desktop)

    def test_a_second_run_writes_nothing_and_a_page_that_is_not_there_is_named(self):
        r = run(*self.args, "B1=http://127.0.0.1:9/")
        self.assertIn("to publish: nothing changed", r.stdout)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not drawn: B1", r.stdout)


if __name__ == "__main__":
    unittest.main()
