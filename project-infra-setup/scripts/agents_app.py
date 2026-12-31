#!/usr/bin/env python3
"""agents_app.py — a name of their own for the agents that work at night: a GitHub App with two permissions, asked once for each project.

    agents_app.py status  [--root R]                                       what is still to do (exit 1 when something is)
    agents_app.py decide  --answer yes|no --user-said "…"                  should the agents of this project work at night too?
                          --asked "<the question>" --option yes="<as shown>" --option no="<as shown>"   what the user read (asked.py)
    agents_app.py decide  --answer later --until "after the first sprint" --user-said "…" --asked "…" --option …
    agents_app.py decide  --answer … --user-said "…" --card "<the whole card>" --line "<its point about the night>"   asked with other points, one answer for all
    agents_app.py create  --repo O/N [--name N]                            a new App. The user presses Create, then Install
    agents_app.py connect --repo O/N --app <slug> --client-id <id> --key-file <file.pem>    an App they already have, with a new key
    agents_app.py forget  --repo O/N --user-said "…"                       takes the key out of the project

`create` and `connect` run on the user's own computer, where their browser and their `gh` are. The key goes from GitHub to the project's secrets
in memory: never printed, never on disk, never in chat. Nothing starts at night because of this: the jobs have a yes of their own
(`dev-flow/scripts/jobs.py`). The record is `.github/agents-app.json`, and holds nothing secret. Stdlib and `gh`. Exit 0 done, 1 something is left or
GitHub refused, 2 refused.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import http.server
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402

ANSWERS = ("yes", "no", "later")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.\w")
RECORD = ".github/agents-app.json"
SECRET = "AGENTS_APP_KEY"
PLACE = "agents"          # the GitHub environment that holds the key: only jobs of the default branch can read it
RIGHTS = {"contents": "write", "pull_requests": "write"}   # GitHub adds `metadata: read` by itself
# with one of these, whoever has the key can take the project's protections away, or read its secrets
TOO_MUCH = ("administration", "workflows", "secrets", "environments", "actions", "actions_variables", "members", "repository_hooks")
NAME = 34                 # the most GitHub takes
WAIT = 15 * 60
API = "https://api.github.com"
GUIDE = "project-infra-setup/references/agents-app.md"


class Refused(Exception):
    pass


def unattended() -> bool:
    return os.environ.get("BUG_TRIAGE_UNATTENDED") == "1"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


# --- the record ---------------------------------------------------------------------------------------------------
def load(root: Path) -> dict:
    try:
        got = json.loads((root / RECORD).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise Refused(f"{RECORD} is not JSON ({e}): repair it, do not ask the user again") from e
    if not isinstance(got, dict) or got.get("answer") not in ANSWERS or not isinstance(got.get("app", {}), dict):
        raise Refused(f"{RECORD} has no valid `answer`: repair it, do not ask the user again")
    return got


def save(root: Path, record: dict) -> None:
    path = root / RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def connected(root: Path) -> dict | None:
    """The App of this project, once its key is in place and it was seen working here."""
    app = load(root).get("app") or {}
    return app if app.get("connected_at") and app.get("client_id") else None


def todo(root: Path) -> str | None:
    r = load(root)
    if not r:
        return f"never asked whether the agents should work at night too. One question, {GUIDE}"
    if r["answer"] == "later":
        return f"postponed by the user until: {r.get('until')}. When that is true, ask again ({GUIDE})"
    if r["answer"] == "yes" and not connected(root):
        return f"the user wants the agents to work at night: their App is not connected yet. {GUIDE} §Connect it"
    return None


def said(words: str) -> str:
    if unattended():
        raise Refused("nobody is there to answer (BUG_TRIAGE_UNATTENDED): this waits for the user")
    if not words.strip():
        raise Refused("--user-said: their words, as they said them")
    if EMAIL.search(words):
        raise Refused("the words hold an email address, and this file is committed: leave it out")
    return words.strip()


def decide(root: Path, answer: str, words: str, until: str | None = None, question: str = "", options: list | None = None,
           card: str = "", line: str = "") -> str:
    words, old = said(words), load(root)
    if answer == "later" and not (until or "").strip():
        raise Refused("--until is missing: what has to happen before asking again")
    if answer != "yes" and old.get("app"):
        raise Refused("this project has an App connected: `forget` takes its key away first")
    try:
        if (card or line) and (question or options):
            raise ValueError("--card and --line are for a card with more points and one answer: no --asked or --option with them")
        shown = asked.on_card(card, line) if card or line else asked.shown(question, options or [], answer, ANSWERS)
    except ValueError as e:
        raise Refused(str(e)) from None
    if EMAIL.search(json.dumps(shown, ensure_ascii=False)):
        raise Refused("the question or an option holds an email address, and this file is committed: leave it out")
    save(root, {"answer": answer, "user_said": words, "asked": shown, "decided_at": asked.when("", old, {"answer": answer, "user_said": words}, now()), **({"until": until.strip()} if answer == "later" else {}),
                **({"app": old["app"]} if old.get("app") else {})})
    return (f"{RECORD} written: {answer}. {todo(root) or 'Nothing left to do'}"
            + ("\nIt was one point of a card: tell the user in one line what was recorded, so that they can correct it" if card else ""))


# --- GitHub -------------------------------------------------------------------------------------------------------
def gh(*args: str, given: str | None = None) -> str:
    try:
        r = subprocess.run(["gh", *args], input=given, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise Refused("the `gh` command is not installed: https://cli.github.com, then `gh auth login`") from e
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def gh_json(method: str, path: str, body: dict | None = None):
    out = gh("api", "-X", method, path, *(["--input", "-"] if body is not None else []), given=json.dumps(body) if body is not None else None)
    return json.loads(out) if out.strip() else {}


def call(method: str, path: str, token: str | None = None) -> dict:
    """As the App, or as nobody. Not through `gh`, which would add the user's own token."""
    req = urllib.request.Request(API + path, method=method, data=b"" if method == "POST" else None, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "dev-flow", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:   # never the answer's text: the one of a conversion could hold the key
        raise RuntimeError(f"HTTP {e.code} from {path.split('/')[1]}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"GitHub cannot be reached: {e.reason}") from None


def numbers(pem: str) -> tuple[int, int]:
    """(n, d) of an RSA key as GitHub writes it (PKCS#1). By hand, so that the key needs neither a file nor another program."""
    m = re.fullmatch(r"-----BEGIN RSA PRIVATE KEY-----\s+([A-Za-z0-9+/=\s]+)-----END RSA PRIVATE KEY-----", pem.strip())
    try:
        der = base64.b64decode("".join(m.group(1).split()), validate=True) if m else b""

        def read(at: int, tag: int) -> tuple[int, int]:
            if der[at] != tag:
                raise ValueError
            size, at = der[at + 1], at + 2
            if size & 0x80:
                count = size & 0x7F
                size, at = int.from_bytes(der[at:at + count], "big"), at + count
            if at + size > len(der):
                raise ValueError
            return at, at + size

        at, _ = read(0, 0x30)
        got = []
        for _ in range(4):   # version, n, e, d
            start, at = read(at, 0x02)
            got.append(int.from_bytes(der[start:at], "big"))
    except (ValueError, IndexError):
        raise Refused("this is not a private key of a GitHub App: it is the .pem file that its page downloads") from None
    return got[1], got[3]


def signed(client_id: str, pem: str) -> str:
    """The pass with which the App says who it is, for nine minutes (RS256)."""
    b64 = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=")  # noqa: E731
    at = int(time.time())
    text = b64(b'{"alg":"RS256","typ":"JWT"}') + b"." + b64(json.dumps({"iat": at - 60, "exp": at + 540, "iss": client_id}).encode())
    n, d = numbers(pem)
    size = (n.bit_length() + 7) // 8
    tail = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(text).digest()
    block = b"\x00\x01" + b"\xff" * (size - len(tail) - 3) + b"\x00" + tail
    return (text + b"." + b64(pow(int.from_bytes(block, "big"), d, n).to_bytes(size, "big"))).decode()


# --- before anything is created ------------------------------------------------------------------------------------
def repository(repo: str) -> dict:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise Refused("--repo is owner/name")
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true" or os.environ.get("CI"):
        raise Refused("this is not the user's computer: GitHub's page has to come back to the browser they press the button in. Run it there "
                      f"({GUIDE} §Connect it)")
    got = gh_json("GET", f"repos/{repo}")
    if not (got.get("permissions") or {}).get("admin"):
        raise Refused(f"who is signed in to `gh` does not administer {repo}: the key cannot be put there")
    return got


def settings(owner: dict, slug: str = "new") -> str:
    base = f"https://github.com/organizations/{owner['login']}" if owner["type"] == "Organization" else "https://github.com"
    return f"{base}/settings/apps/{slug}"


def wanted(root: Path) -> None:
    if unattended():
        raise Refused("nobody is there to press the buttons (BUG_TRIAGE_UNATTENDED)")
    if load(root).get("answer") != "yes":
        raise Refused(f"the user has not said yes to the work at night: ask first ({GUIDE})")


# --- the key's place ------------------------------------------------------------------------------------------------
def keep(repo: dict, pem: str) -> str:   # "environment", or "repository: <why>"
    """Puts the key where only the jobs of the default branch can read it, and says where it is. A repository's own secret can be read by a
    workflow on any branch, so that is only for the private repositories where GitHub's free plan has no environments."""
    name, branch = repo["full_name"], repo["default_branch"]
    place = f"repos/{name}/environments/{PLACE}"
    why = ""
    try:
        gh_json("PUT", place, {"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}})
        rows = gh_json("GET", f"{place}/deployment-branch-policies").get("branch_policies", [])
        if not any(x["name"] == branch for x in rows):
            gh_json("POST", f"{place}/deployment-branch-policies", {"name": branch, "type": "branch"})
        for x in rows:   # a branch that was the default one, or a pattern
            if x["name"] != branch:
                gh_json("DELETE", f"{place}/deployment-branch-policies/{x['id']}")
        rows = gh_json("GET", f"{place}/deployment-branch-policies").get("branch_policies", [])
        rule = gh_json("GET", place).get("deployment_branch_policy") or {}
        if [x["name"] for x in rows] != [branch] or not rule.get("custom_branch_policies"):
            why = "GitHub did not keep the limit to one branch"
    except RuntimeError as e:
        why = str(e)
    if why and not repo.get("private"):
        raise RuntimeError(f"the place for the key could not be closed to the other branches: {why}")
    gh("secret", "set", SECRET, "--repo", name, *([] if why else ["--env", PLACE]), given=pem)
    return f"repository: {why}" if why else "environment"


# --- the check ------------------------------------------------------------------------------------------------------
def installed(repo: str, client_id: str, pem: str) -> dict | None:
    try:
        return call("GET", f"/repos/{repo}/installation", signed(client_id, pem))
    except RuntimeError as e:
        if "HTTP 404" in str(e):
            return None
        raise


def fits(got: dict) -> None:
    """The installation as it is on this repository: enough to work, and nothing that takes the protections away."""
    has = got.get("permissions") or {}
    if missing := [k for k, v in RIGHTS.items() if has.get(k) != v]:
        raise Refused(f"this App cannot write {' and '.join(missing).replace('_', ' ')}: another one is needed, or its owner adds that permission")
    if more := [k for k in has if has[k] in ("write", "admin") and (k in TOO_MUCH or k.startswith("organization_"))]:
        raise Refused(f"this App can also change {', '.join(more).replace('_', ' ')}: whoever has its key could switch the protections off. "
                      "Take a new one for the agents (`create`)")


def wait_for(repo: str, client_id: str, pem: str, seconds: int = WAIT) -> dict:
    until = time.monotonic() + seconds
    while True:
        if got := installed(repo, client_id, pem):
            fits(got)
            return got
        if time.monotonic() > until:
            raise Refused(f"the App is not installed on {repo} yet. Press Install, then make a new private key on its page and run `connect` with it: the first one cannot be read back")
        time.sleep(4)


def note(root: Path, slug: str, client_id: str, where: str, got: dict) -> str:
    r, (where, _, why) = load(root), where.partition(": ")
    r["app"] = {"slug": slug, "client_id": client_id, "key_in": where, "connected_at": now()}
    save(root, r)
    return "\n".join(filter(None, [
        f"{slug} is connected: it was seen on this repository, with the right to write code and pull requests and nothing else that counts.",
        "It can work on EVERY repository of this account: on its page, Configure, choose *Only select repositories*." if got.get("repository_selection") == "all" else "",
        "The key is a secret of the whole repository, and a workflow on any branch can read it: a private repository gets the closed place only on a "
        f"paid plan ({why})." if why else "",
        f"Commit {RECORD}: nothing in it is secret. Nothing starts at night until the jobs have their own yes (dev-flow/scripts/jobs.py)."]))


# --- a new App ------------------------------------------------------------------------------------------------------
def manifest(repo: dict, name: str, back: str) -> dict:
    """What GitHub's page shows already filled in. No event is listened to, so nothing of ours has to be always on."""
    return {"name": name, "url": repo["html_url"], "hook_attributes": {"url": repo["html_url"], "active": False}, "redirect_url": back,
            "public": False, "default_permissions": dict(RIGHTS), "default_events": [],
            "description": f"The agents that work on {repo['full_name']} at night (dev-flow)."[:200]}


def page(text: str, form: str = "") -> bytes:
    return ("<!doctype html><meta charset=utf-8><title>dev-flow</title><body style='font:18px system-ui;max-width:34em;margin:4em auto;padding:0 1em'>"
            f"<p>{text}</p>{form}").encode()


class Desk(http.server.BaseHTTPRequestHandler):
    """Two pages on this computer only: one sends the filled form to GitHub, the other receives what GitHub sends back."""
    protocol_version = "HTTP/1.0"

    def log_message(self, *a) -> None:   # the address holds the code
        pass

    def answer(self, status: int, body: bytes = b"", to: str | None = None) -> None:
        self.send_response(status)
        for k, v in {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                     **({"Location": to} if to else {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        desk, at = self.server, urlsplit(self.path)
        if self.headers.get("Host") != f"127.0.0.1:{desk.server_port}":   # a page elsewhere whose name was pointed here
            return self.answer(404)
        if at.path == "/":
            return self.answer(200, page("Opening GitHub…", desk.form))
        asked = parse_qs(at.query)
        state, code = asked.get("state", [""])[0], asked.get("code", [""])[0]
        if at.path != "/done" or not secrets.compare_digest(state.encode(), desk.state.encode()) or not re.fullmatch(r"[\w-]{8,200}", code):
            return self.answer(404)
        with desk.once:
            if desk.app or desk.failed:
                return self.answer(410, page("Already done: go back to dev-flow."))
            try:
                desk.app = desk.take(code)
            except (Refused, RuntimeError, OSError, KeyError, ValueError) as e:
                desk.failed = e
        if desk.failed:
            self.answer(500, page("It did not work. Go back to dev-flow, which says why."))
        else:
            self.answer(303, to=f"https://github.com/apps/{desk.app['slug']}/installations/new")
        desk.over.set()


def create(root: Path, repo: str, name: str | None, show=webbrowser.open, seconds: int = WAIT) -> str:
    wanted(root)
    if app := connected(root):
        raise Refused(f"{app['slug']} is connected already: `forget` it first")
    got = repository(repo)
    name = name or f"{got['name'][:NAME - 7]}-agents"
    if len(name) > NAME:
        raise Refused(f"--name has at most {NAME} characters")
    where = settings(got["owner"])
    kept: dict = {}

    def take(code: str) -> dict:
        app = call("POST", f"/app-manifests/{code}/conversions")   # once only: from here on this is the one copy of the key
        kept.update(pem=app["pem"], slug=app["slug"])
        numbers(app["pem"])
        kept["in"] = keep(got, app["pem"])
        return {"slug": app["slug"], "client_id": app["client_id"]}

    desk = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Desk)
    desk.state, desk.take, desk.app, desk.failed, desk.once, desk.over = secrets.token_urlsafe(24), take, None, None, threading.Lock(), threading.Event()
    home = f"http://127.0.0.1:{desk.server_port}"
    desk.form = (f'<form method="post" action="{html.escape(where)}?state={desk.state}"><input type="hidden" name="manifest" '
                 f'value="{html.escape(json.dumps(manifest(got, name, home + "/done")))}"><button>Go to GitHub</button></form>'
                 "<script>document.forms[0].submit()</script>")
    threading.Thread(target=desk.serve_forever, daemon=True).start()
    try:
        print(f"Open {home}/ on this computer, then press Create GitHub App, then Install (Only select repositories: {repo}).", flush=True)
        show(home + "/")
        if not desk.over.wait(seconds):
            raise Refused("nobody pressed Create in time: nothing was made. Run it again")
    finally:
        desk.shutdown()
        desk.server_close()
    if desk.failed:
        made = f" The App {kept['slug']} exists, without its key in the project: delete it ({settings(got['owner'], kept['slug'])}/advanced) and start again" if kept else ""
        raise RuntimeError(f"{desk.failed}.{made}")
    app = desk.app
    return note(root, app["slug"], app["client_id"], kept["in"], wait_for(repo, app["client_id"], kept["pem"], seconds))


# --- an App they have ------------------------------------------------------------------------------------------------
def connect(root: Path, repo: str, slug: str, client_id: str, key: Path) -> str:
    wanted(root)
    got = repository(repo)
    if not re.fullmatch(r"[a-z0-9-]{1,60}", slug) or not re.fullmatch(r"[\w.]{4,60}", client_id):
        raise Refused("--app is the last word of the App's address, --client-id is on its page (it begins with Iv)")
    pem = key.expanduser().read_text(encoding="utf-8")
    try:
        mine = call("GET", "/app", signed(client_id, pem))
    except RuntimeError as e:
        raise Refused(f"GitHub does not take this key for this App ({e}): both come from the same page") from e
    if mine.get("slug") != slug:
        raise Refused(f"this key is of {mine.get('slug')}, not of {slug}")
    here = installed(repo, client_id, pem)
    if not here:
        raise Refused(f"{slug} is not on {repo} yet: add the repository at https://github.com/apps/{slug}/installations/new, then run this again")
    fits(here)   # before its key goes anywhere
    return note(root, slug, client_id, keep(got, pem), here) + f"\nDelete {key} now: nobody needs it any more, and whoever finds it can act as the App."


def forget(root: Path, repo: str, words: str) -> str:
    words, r = said(words), load(root)
    app = r.pop("app", None)
    if not app:
        raise Refused("no App is connected here")
    got = repository(repo)
    gh("secret", "delete", SECRET, "--repo", repo, *(["--env", PLACE] if app.get("key_in") == "environment" else []))
    save(root, {**r, "answer": "no", "user_said": words, "decided_at": now()})
    return (f"The key is out of {repo}. The App still exists: its owner takes it off the repository, and deletes this key, at "
            f"{settings(got['owner'], app['slug'])}. Until then a copy of the key would still work")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    c = {x: sub.add_parser(x) for x in ("status", "decide", "create", "connect", "forget")}
    for p in c.values():
        p.add_argument("--root", type=Path, default=Path("."))
    for x in ("create", "connect", "forget"):
        c[x].add_argument("--repo", required=True)
    c["decide"].add_argument("--answer", required=True, choices=ANSWERS)
    asked.add_arguments(c["decide"], ANSWERS)
    c["decide"].add_argument("--card", default="", metavar="TEXT", help="the whole card, as the user read it, when this question stood there with others")
    c["decide"].add_argument("--line", default="", metavar="TEXT", help="the point of that card about the work at night, copied")
    c["decide"].add_argument("--until")
    for x in ("decide", "forget"):
        c[x].add_argument("--user-said", required=True)
    c["create"].add_argument("--name", help="the App's name, at most 34 characters: nobody else on GitHub may have it")
    c["connect"].add_argument("--app", required=True)
    c["connect"].add_argument("--client-id", required=True)
    c["connect"].add_argument("--key-file", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        if a.op == "status":
            left = todo(a.root)
            print(left or "nothing to do")
            return 1 if left else 0
        print(decide(a.root, a.answer, a.user_said, a.until, a.asked, a.option, a.card, a.line) if a.op == "decide" else create(a.root, a.repo, a.name) if a.op == "create" else
              connect(a.root, a.repo, a.app, a.client_id, a.key_file) if a.op == "connect" else forget(a.root, a.repo, a.user_said))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
