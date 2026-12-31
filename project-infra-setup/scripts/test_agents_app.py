"""agents_app.py against a made-up GitHub: nothing without a yes, the key is never shown, and an App that can do too much is refused."""
import base64
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agents_app as app  # noqa: E402

def made_key() -> str:
    """A key that opens nothing, built here from two known primes: no key is written in this file."""
    def der(x: int) -> bytes:
        raw = x.to_bytes(x.bit_length() // 8 + 1, "big")
        return b"\x02" + size(raw) + raw

    def size(raw: bytes) -> bytes:
        n = len(raw)
        return bytes([n]) if n < 128 else bytes([0x82]) + n.to_bytes(2, "big")
    p, q, e = 2**521 - 1, 2**607 - 1, 65537
    d = pow(e, -1, (p - 1) * (q - 1))
    body = b"".join(map(der, (0, p * q, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p))))
    text = base64.encodebytes(b"\x30" + size(body) + body).decode()
    kind = "RSA PRIVATE" + " KEY-----"
    return f"-----BEGIN {kind}\n{text}-----END {kind}\n"


PEM = made_key()
SHOWN = {"question": "Vuoi che gli agenti lavorino anche di notte?", "options": ["yes=Sì", "later=Più avanti", "no=No"]}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class App(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for k in ("BUG_TRIAGE_UNATTENDED", "CLAUDE_CODE_REMOTE", "CI"):
            os.environ.pop(k, None)
        self.repo = {"full_name": "o/shop", "name": "shop", "html_url": "https://github.com/o/shop", "default_branch": "develop", "private": False,
                     "permissions": {"admin": True}, "owner": {"login": "o", "type": "User"}}
        self.rights = {"contents": "write", "pull_requests": "write", "metadata": "read"}
        self.selection, self.there, self.no_place = "selected", True, False
        self.policies, self.closed, self.sent, self.codes = [], False, [], []
        for name, fake in (("gh", self.gh), ("call", self.call)):
            m = mock.patch.object(app, name, fake)
            m.start()
            self.addCleanup(m.stop)

    def gh(self, *args, given=None):
        if args[0] == "secret":
            self.sent.append((args[1:], given))
            return ""
        method, path = args[2], args[3]
        if "/environments/" in path and self.no_place:
            raise RuntimeError("HTTP 404")
        if path == "repos/o/shop":
            return json.dumps(self.repo)
        if path.endswith("/deployment-branch-policies"):
            if method == "POST":
                self.policies.append({"id": 9, "name": json.loads(given)["name"]})
            return json.dumps({"branch_policies": self.policies})
        if method == "DELETE":
            self.policies = [x for x in self.policies if not path.endswith(f"/{x['id']}")]
            return ""
        if method == "PUT":
            self.closed = json.loads(given)["deployment_branch_policy"]["custom_branch_policies"]
        return json.dumps({"deployment_branch_policy": {"custom_branch_policies": self.closed}})

    def call(self, method, path, token=None):
        if path.startswith("/app-manifests/"):
            self.codes.append(path.split("/")[2])
            return {"slug": "shop-agents", "client_id": "Iv23abc", "pem": PEM, "webhook_secret": "w", "client_secret": "c"}
        assert token
        if path == "/app":
            return {"slug": "shop-agents"}
        if not self.there:
            raise RuntimeError("HTTP 404 from repos")
        return {"permissions": self.rights, "repository_selection": self.selection}

    def yes(self):
        app.decide(self.root, "yes", "sì, anche di notte", **SHOWN)

    # --- the question
    def test_an_answer_given_on_a_card_with_other_points_is_kept_as_it_was(self):
        """2026-12-31, fitness game: three points and one answer. No options for this one had been shown, and none is made up."""
        line = "Lavoro di notte: sì, con un'identità nuova per gli agenti."
        card = f"Tre punti. Stile: Refero. {line} Tappe: dopo ogni versione. Va bene così?"
        for bad in (dict(card=card, line="Lavoro di notte: con la App che ho"), dict(card=card), dict(card=card, line="notte"), dict(card=line, line=line),
                    dict(card=card, line=line, question="Di notte?")):
            with self.assertRaises(app.Refused):
                app.decide(self.root, "yes", "ok tutto", **bad)
        self.assertIn("one point of a card", app.decide(self.root, "yes", "ok tutto", card=card, line=line))
        self.assertEqual(app.load(self.root)["asked"], {"question": line, "card": card})

    def test_the_question_is_asked_once(self):
        self.assertIn("never asked", app.todo(self.root))
        with self.assertRaises(app.Refused):
            app.decide(self.root, "later", "dopo", **SHOWN)
        app.decide(self.root, "later", "dopo", "the first sprint", **SHOWN)
        self.assertIn("the first sprint", app.todo(self.root))
        app.decide(self.root, "no", "no", **SHOWN)
        self.assertIsNone(app.todo(self.root))
        self.yes()
        self.assertIn("not connected yet", app.todo(self.root))
        self.assertIsNone(app.connected(self.root))

    def test_an_answer_that_was_not_offered_is_refused(self):
        for bad in ({}, {**SHOWN, "options": ["later=Più avanti", "no=No"]}, {**SHOWN, "question": "scrivo a a@b.it?"}):
            with self.assertRaises(app.Refused):
                app.decide(self.root, "yes", "sì", **bad)
        self.assertEqual(app.load(self.root), {})
        self.yes()
        self.assertEqual(app.load(self.root)["asked"]["question"], SHOWN["question"])

    def test_nobody_there_or_no_yes(self):
        with self.assertRaisesRegex(app.Refused, "not said yes"):
            app.create(self.root, "o/shop", None)
        for bad in ("", "scrivi a a@b.it"):
            with self.assertRaises(app.Refused):
                app.decide(self.root, "yes", bad, **SHOWN)
        self.yes()
        for k, v in (("BUG_TRIAGE_UNATTENDED", "1"), ("CLAUDE_CODE_REMOTE", "true")):
            with mock.patch.dict(os.environ, {k: v}), self.assertRaises(app.Refused):
                app.create(self.root, "o/shop", None)
        self.repo["permissions"]["admin"] = False
        with self.assertRaisesRegex(app.Refused, "administer"):
            app.create(self.root, "o/shop", None)
        self.assertEqual((self.codes, self.sent), ([], []))

    # --- a new App, through the real pages on this computer
    def browser(self, home, code="abcdefgh1234", state=None, host=None):
        def go(path, **h):
            try:
                r = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(urllib.request.Request(home.rstrip("/") + path, headers=h), timeout=10)
                return r.status, r.read().decode(), None
            except urllib.error.HTTPError as e:
                return e.code, "", e.headers.get("Location")
        self.seen = go("/")[1]
        real = self.seen.split("?state=")[1].split('"')[0]
        return go("/done?" + urllib.parse.urlencode({"code": code, "state": state or real}), **({"Host": host} if host else {}))

    def make(self, seconds=20, **kw):
        got, out = {}, io.StringIO()

        def show(home):
            threading.Thread(target=lambda: got.update(answer=self.browser(home, **kw)), daemon=True).start()
        with contextlib.redirect_stdout(out):
            said = app.create(self.root, "o/shop", None, show=show, seconds=seconds)
        return said + out.getvalue(), got.get("answer")

    def test_a_new_app(self):
        self.yes()
        text, answer = self.make()
        self.assertEqual(answer[::2], (303, "https://github.com/apps/shop-agents/installations/new"))
        self.assertEqual(self.codes, ["abcdefgh1234"])
        self.assertEqual(self.sent, [(("set", "AGENTS_APP_KEY", "--repo", "o/shop", "--env", "agents"), PEM)])   # on its standard input
        self.assertEqual([x["name"] for x in self.policies], ["develop"])
        import html
        form = json.loads(html.unescape(self.seen.split('value="')[1].split('"')[0]))
        self.assertEqual((form["default_permissions"], form["public"], form["hook_attributes"]["active"], form["name"]),
                         ({"contents": "write", "pull_requests": "write"}, False, False, "shop-agents"))
        self.assertIn('action="https://github.com/settings/apps/new?state=', self.seen)
        self.assertEqual(app.connected(self.root)["key_in"], "environment")
        self.assertIsNone(app.todo(self.root))
        written = (self.root / app.RECORD).read_text() + text + self.seen
        for secret in (PEM.split("\n")[1], "webhook", "BEGIN"):
            self.assertNotIn(secret, written)
        with self.assertRaisesRegex(app.Refused, "already"):
            app.create(self.root, "o/shop", None)

    def test_only_what_github_sends_back_is_taken(self):
        self.yes()
        for kw in ({"state": "another"}, {"code": "../x"}, {"host": "evil.example"}):
            with self.assertRaisesRegex(app.Refused, "in time"):
                self.make(seconds=1, **kw)
        self.assertEqual((self.codes, self.sent), ([], []))

    def test_the_organization_owns_its_app(self):
        self.yes()
        self.repo["owner"] = {"login": "acme", "type": "Organization"}
        self.make()
        self.assertIn('action="https://github.com/organizations/acme/settings/apps/new?state=', self.seen)

    def test_the_key_stays_out_of_an_open_place(self):
        self.yes()
        self.no_place = True
        with self.assertRaisesRegex(RuntimeError, "exists, without its key"):   # public: it can be closed, so it must be
            self.make()
        self.assertEqual(self.sent, [])
        self.repo["private"] = True
        text, _ = self.make()
        self.assertEqual(self.sent[0][0], ("set", "AGENTS_APP_KEY", "--repo", "o/shop"))
        self.assertIn("a workflow on any branch can read it", text)

    def test_the_branch_that_was_the_default_loses_the_key(self):
        self.policies = [{"id": 1, "name": "main"}, {"id": 2, "name": "*"}]
        self.assertEqual(app.keep(self.repo, PEM), "environment")
        self.assertEqual([x["name"] for x in self.policies], ["develop"])

    # --- one they have
    def key(self, text=PEM):
        path = self.root / "k.pem"
        path.write_text(text)
        return path

    def test_an_app_they_have(self):
        self.yes()
        go = lambda **k: app.connect(self.root, **{**dict(repo="o/shop", slug="shop-agents", client_id="Iv23abc", key=k.get("key") or self.key()), **k})  # noqa: E731
        with self.assertRaisesRegex(app.Refused, "is of shop-agents, not of other"):
            go(slug="other")
        with self.assertRaisesRegex(app.Refused, "not a private key"):
            go(key=self.key("hello"))
        self.there = False
        with self.assertRaisesRegex(app.Refused, "is not on o/shop yet"):
            go()
        self.there = True
        for rights in ({"administration": "write"}, {"workflows": "write"}, {"organization_secrets": "write"}, {"contents": "read"}):
            before, self.rights = self.rights, {**self.rights, **rights}
            with self.assertRaises(app.Refused):
                go()
            self.rights = before
        self.assertEqual(self.sent, [])                 # refused before its key went anywhere
        self.selection = "all"
        text = go()
        self.assertIn("EVERY repository", text)
        self.assertIn("Delete", text)
        self.assertEqual(len(self.sent), 1)
        with self.assertRaisesRegex(app.Refused, "forget"):
            app.decide(self.root, "no", "no", **SHOWN)
        app.forget(self.root, "o/shop", "spegni")
        self.assertEqual(self.sent[-1][0], ("delete", "AGENTS_APP_KEY", "--repo", "o/shop", "--env", "agents"))
        self.assertIsNone(app.connected(self.root))

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_the_signature_is_one_that_others_accept(self):
        made = subprocess.run(["openssl", "genrsa", "-traditional", "2048"], capture_output=True, text=True)
        if made.returncode:
            made = subprocess.run(["openssl", "genrsa", "2048"], capture_output=True, text=True)
        path = self.key(made.stdout)
        text, _, mark = app.signed("Iv23abc", made.stdout).rpartition(".")
        (self.root / "sig").write_bytes(base64.urlsafe_b64decode(mark + "=" * (-len(mark) % 4)))
        public = subprocess.run(["openssl", "rsa", "-in", str(path), "-pubout"], capture_output=True, text=True).stdout
        (self.root / "pub").write_text(public)
        r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(self.root / "pub"), "-signature", str(self.root / "sig")], input=text.encode(), capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(base64.urlsafe_b64decode(text.split(".")[1] + "=="))["iss"], "Iv23abc")


if __name__ == "__main__":
    unittest.main()
