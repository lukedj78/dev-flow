"""Tests for attack_env.py. Real git, real processes, a stand-in for Docker.

    cd app-security/scripts && python3 -m unittest test_attack_env -v

What must hold: the copy never carries the project's own secrets, and `down` removes only what the run created.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import attack_env as ae  # noqa: E402

SERVE = [sys.executable, "-c", "import os,http.server as h; h.HTTPServer(('127.0.0.1', int(os.environ['PORT'])), h.SimpleHTTPRequestHandler).serve_forever()"]


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.root = Path(tmp.name), Path(tmp.name) / "project"
        self.root.mkdir()
        p = mock.patch.object(ae, "HOME", self.tmp / "attack")
        p.start()
        self.addCleanup(p.stop)
        (self.root / ".gitignore").write_text(".env\n")
        (self.root / "app.txt").write_text("v1")
        subprocess.run("git init -q && git add -A && git -c user.name=t -c user.email=t@example.com commit -q -m x",
                       shell=True, cwd=self.root, check=True)
        (self.root / ".env").write_text("AUTH_SECRET=the-real-secret-of-the-project\nAPP_URL=http://localhost:3000/abc\n")
        self.id = ae.new(self.root, "HEAD")
        self.copy = ae.HOME / self.id / "app"
        self.addCleanup(self.kill)

    def kill(self) -> None:
        with contextlib.suppress(ae.Refused):
            record = ae.load(self.id)
            if record.get("process"):
                ae.stop(record["process"])

    def run_it(self, *args: str) -> tuple[int, str]:
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            return ae.main(list(args)), text.getvalue()

    def port(self) -> str:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return str(s.getsockname()[1])


class Copy(Fixture):
    def test_the_commit_without_env_and_without_a_remote(self):
        self.assertEqual((self.copy / "app.txt").read_text(), "v1")
        self.assertFalse((self.copy / ".env").exists())
        self.assertEqual(ae.sh("git", "-C", str(self.copy), "remote"), "")

    def test_a_real_secret_or_a_live_key_stops_everything_and_is_not_printed(self):
        for line in ("OTHER='the-real-secret-of-the-project'", "STRIPE=" + "sk_" + "live_abc"):
            (self.copy / ".env.local").write_text(line)
            code, text = self.run_it("check", self.id)
            self.assertEqual(code, 1)
            self.assertNotIn("the-real-secret", text)
            self.assertEqual(self.run_it("run", self.id, "--", "true")[0], 2)

    def test_invented_values_and_a_local_address_pass(self):
        (self.copy / ".env").write_text("AUTH_SECRET=invented-for-this-run\nAPP_URL=http://localhost:3000/abc\n")
        self.assertEqual(self.run_it("check", self.id)[0], 0)

    def test_the_shell_s_own_keys_do_not_reach_the_copy(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgres://production"}):
            self.assertNotIn("DATABASE_URL", ae.clean(self.id))
            self.assertNotEqual(ae.clean(self.id)["HOME"], os.environ.get("HOME"))


class Down(Fixture):
    def test_the_app_stops_and_a_neighbour_does_not(self):
        neighbour = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        self.addCleanup(neighbour.wait)
        self.addCleanup(neighbour.kill)
        port = self.port()
        self.assertEqual(self.run_it("start", self.id, "--port", port, "--wait", "20", "--", *SERVE)[0], 0)
        self.assertTrue(ae.answers(f"http://localhost:{port}"))
        self.assertEqual(self.run_it("down", self.id)[0], 0)
        self.assertFalse(ae.answers(f"http://localhost:{port}"))
        self.assertIsNone(neighbour.poll())
        self.assertFalse((ae.HOME / self.id).exists())
        self.assertTrue((self.root / ".env").exists())

    def test_a_process_number_given_to_someone_else_is_left_alone(self):
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        record = ae.load(self.id)
        record["process"] = {"pid": other.pid, "born": "Thu Jan  1 00:00:00 1970"}
        ae.save(self.id, record)
        self.assertEqual(self.run_it("down", self.id)[0], 0)
        self.assertIsNone(other.poll())

    def test_something_created_elsewhere_holds_the_end_until_it_is_gone(self):
        self.run_it("note", self.id, "--what", "preview database", "--ref", "br-1", "--delete", "host delete br-1")
        code, text = self.run_it("down", self.id)
        self.assertEqual((code, "host delete br-1" in text), (1, True))
        self.assertEqual(self.run_it("gone", self.id, "--ref", "br-2")[0], 2)
        self.run_it("gone", self.id, "--ref", "br-1")
        self.assertEqual(self.run_it("down", self.id)[0], 0)

    def test_docker_is_asked_only_for_this_run_s_label(self):
        log, bin_ = self.tmp / "docker.log", self.tmp / "bin"
        bin_.mkdir()
        (bin_ / "docker").write_text(f'#!/bin/sh\necho "$@" >> {log}\n[ "$1" = ps ] && echo c1\nexit 0\n')
        (bin_ / "docker").chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": f"{bin_}:{os.environ['PATH']}"}):
            self.assertEqual(self.run_it("down", self.id)[0], 0)
        calls = log.read_text().splitlines()
        self.assertIn("rm -f -v c1", calls)
        for call in calls:
            self.assertTrue(f"label={ae.LABEL}={self.id}" in call or call == "rm -f -v c1", call)

    def test_an_id_is_not_a_path(self):
        for bad in ("../project", "", "ffffffff"):
            self.assertEqual(self.run_it("down", bad)[0], 2)
        self.assertTrue(self.root.exists())


class Start(Fixture):
    def test_a_port_already_taken_would_attack_someone_else(self):
        port = self.port()
        other = subprocess.Popen(SERVE, env={**os.environ, "PORT": port}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        for _ in range(50):
            if ae.answers(f"http://localhost:{port}"):
                break
            time.sleep(0.1)
        self.assertEqual(self.run_it("start", self.id, "--port", port, "--", *SERVE)[0], 2)
        self.assertIsNone(json.loads((ae.HOME / self.id / "run.json").read_text()).get("process"))

    def test_an_app_that_dies_is_said_at_once(self):
        code, text = self.run_it("start", self.id, "--port", self.port(), "--wait", "20", "--", sys.executable, "-c", "raise SystemExit(1)")
        self.assertEqual((code, "app.log" in text), (2, True))


if __name__ == "__main__":
    unittest.main()
