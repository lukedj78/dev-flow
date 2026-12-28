"""Tests for jira_setup.py, against a local HTTP server standing in for Jira."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jira_setup as js  # noqa: E402
import meta_io  # noqa: E402

TOKEN = "ATATT-secret-token-value"


class FakeJira(unittest.TestCase):
    def setUp(self) -> None:
        self.projects: dict[str, str] = {}
        self.posts: list[dict] = []
        self.paths: list[str] = []
        self.me = 200
        self.post_status = 201
        self.sprint_status = 200
        self.board_after = 0   # how many board reads find nothing first
        self.redirect_to: str | None = None
        test = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self, status: int, body: dict) -> None:
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):  # noqa: N802
                test.paths.append(self.path)
                if test.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", test.redirect_to)
                    self.end_headers()
                elif self.path == "/rest/api/3/myself":
                    self.answer(test.me, {"accountId": "abc"})
                elif self.path.startswith("/rest/api/3/project/"):
                    name = test.projects.get(self.path.rsplit("/", 1)[1])
                    self.answer(200, {"name": name}) if name else self.answer(404, {"errorMessages": ["No project"]})
                elif "/sprint" in self.path:
                    self.answer(test.sprint_status, {"values": [{"id": 1, "name": "SHOP Sprint 1", "state": "future"}]})
                elif test.board_after > 0:
                    test.board_after -= 1
                    self.answer(200, {"values": []})
                else:
                    self.answer(200, {"values": [{"id": 7, "type": "simple"}]})

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.posts.append({"path": self.path, "body": body})
                if test.post_status == 201:
                    test.projects[body["key"]] = body["name"]
                self.answer(test.post_status, {"key": body["key"]} if test.post_status == 201
                            else {"errors": {"projectKey": "said by Jira"}})

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.site = f"http://127.0.0.1:{self.server.server_address[1]}"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".workflow").mkdir()
        meta_io.write_json(self.root / ".workflow/meta.json", {"tracker": {"provider": "jira"}})
        env = mock.patch.dict(os.environ, {"JIRA_EMAIL": "me@example.com", "JIRA_API_TOKEN": TOKEN, "JIRA_SITE": self.site})
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, *extra: str, key: str = "SHOP", name: str = "Mini shop", site: str | None = None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = js.main([str(self.root), "--site", site or self.site, "--key", key, "--name", name, *extra], wait=0)
        self.assertNotIn(TOKEN, out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_creates_a_team_managed_scrum_project_and_returns_its_board(self) -> None:
        self.board_after = 2   # the board shows up a moment later
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.posts, [{"path": "/rest/api/3/project", "body": {
            "key": "SHOP", "name": "Mini shop", "projectTypeKey": "software", "leadAccountId": "abc",
            "projectTemplateKey": "com.pyxis.greenhopper.jira:gh-simplified-agility-scrum"}}])
        got = json.loads(out)
        self.assertTrue(got["created"])
        self.assertEqual(got["project"]["project_key"], "SHOP")
        self.assertEqual(got["project"]["board_id"], "7")
        self.assertEqual(got["sprints"][0]["name"], "SHOP Sprint 1")

    def test_second_run_creates_nothing(self) -> None:
        self.run_cli()
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertFalse(json.loads(out)["created"])
        self.assertEqual(len(self.posts), 1)

    def test_a_key_used_by_another_project_is_refused(self) -> None:
        self.projects["SHOP"] = "Somebody else's"
        code, _, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("another key", err)
        self.assertEqual(self.posts, [])

    def test_dry_run_only_reads(self) -> None:
        code, out, _ = self.run_cli("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would_create", out)
        self.assertEqual(self.posts, [])

    def test_bad_credentials_stop_before_any_write(self) -> None:
        self.me = 401
        code, _, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("JIRA_API_TOKEN", err)
        self.assertEqual(self.posts, [])

    def test_a_refusal_names_the_permission_and_what_jira_said(self) -> None:
        self.post_status = 403
        code, _, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("Administer Jira", err)
        self.assertIn("said by Jira", err)

    def test_a_project_without_sprints_is_not_reported_ready(self) -> None:
        self.projects["SHOP"] = "Mini shop"
        self.sprint_status = 400
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIsNone(json.loads(out)["project"]["board_id"])
        self.assertIn("not a scrum one", err)

    def test_credentials_stay_on_the_site(self) -> None:
        for site in ("evil.example.com", "http://acme.atlassian.net", "acme.atlassian.net.evil.com"):
            self.assertEqual(self.run_cli(site=site)[0], 2, site)
        self.assertEqual(self.paths, [])
        self.redirect_to = f"{self.site}/elsewhere"
        self.assertEqual(self.run_cli()[0], 1)
        self.assertNotIn("/elsewhere", self.paths)

    def test_the_key_cannot_reshape_the_url(self) -> None:
        for key in ("shop", "SHOP/../x", "S", "SHOP?x=1"):
            self.assertEqual(self.run_cli(key=key)[0], 2, key)
        self.assertEqual(self.paths, [])


if __name__ == "__main__":
    unittest.main()
