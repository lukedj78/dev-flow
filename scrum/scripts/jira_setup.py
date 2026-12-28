#!/usr/bin/env python3
"""jira_setup.py — create a project's Jira space with its scrum board, when the Atlassian MCP may not.

    JIRA_EMAIL=… JIRA_API_TOKEN=… jira_setup.py <project-root> --site acme --key SHOP --name "Mini shop" [--dry-run]

The MCP's `createJiraProject` is in the `manage_jira` permission group, off until an organization admin turns it on.
Jira's own `POST /rest/api/3/project` needs no such switch, only an account with the *Administer Jira* permission.
This script creates a team-managed scrum project with it (Jira adds the board) and prints the ids that
`meta_tracker.py upsert` records. Run again, it finds the project by key and name and creates nothing; a key
already used by a project of another name is refused.

Credentials follow jira_estimate.py: from the environment only, never printed, sent only to
https://<name>.atlassian.net or to the exact site named in JIRA_SITE. Prints one JSON object on stdout.
Exit 0 ready, 1 refused by Jira, 2 missing input. Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
from jira_estimate import allowed_base  # noqa: E402

TEMPLATE = "com.pyxis.greenhopper.jira:gh-simplified-agility-scrum"   # team-managed scrum
CAUSES = {401: "JIRA_EMAIL or JIRA_API_TOKEN is wrong (create a token at id.atlassian.com → Security)",
          403: "this account may not create projects through the API: it needs the Administer Jira permission"}


class JiraError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):   # a redirect would carry the credentials to another host
        return None


class Jira:
    def __init__(self, base: str, email: str, token: str) -> None:
        self.base = base
        self._auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()
        self._open = urllib.request.build_opener(_NoRedirect).open

    def call(self, method: str, path: str, body: dict | None = None, lists: bool = False) -> tuple[int, dict]:
        req = urllib.request.Request(
            self.base + path, data=None if body is None else json.dumps(body).encode(), method=method,
            headers={"Content-Type": "application/json", "Accept": "application/json", "Authorization": self._auth})
        try:
            with self._open(req, timeout=30) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            raise JiraError(f"could not reach {self.base}: {getattr(e, 'reason', e)}") from None
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        return status, data if isinstance(data, dict) or lists else {}   # some endpoints answer a list


def _refused(what: str, status: int, data: dict) -> JiraError:
    said = [str(m) for m in data.get("errorMessages") or []] + [f"{k}: {v}" for k, v in (data.get("errors") or {}).items()]
    return JiraError(f"{what}: Jira answered {status}. " + " · ".join(filter(None, [CAUSES.get(status), *said])))


def find_board(jira: Jira, key: str, tries: int, wait: float) -> dict | None:
    """The project's board that can hold sprints: `scrum`, or `simple` on a team-managed project."""
    for n in range(tries):
        if n:
            time.sleep(wait)   # a new project's board may be listed a moment later
        status, data = jira.call("GET", f"/rest/agile/1.0/board?projectKeyOrId={key}")
        if status in (401, 403):
            raise _refused("reading the board", status, data)
        for board in data.get("values") or []:
            if board.get("type") not in ("scrum", "simple"):
                continue
            status, sprints = jira.call("GET", f"/rest/agile/1.0/board/{board['id']}/sprint?state=active,future")
            if status == 200:   # a board without sprints (kanban) answers 400
                return {"id": board["id"], "sprints": [{k: s.get(k) for k in ("id", "name", "state")}
                                                       for s in sprints.get("values") or []]}
    return None


def main(argv: list[str] | None = None, wait: float = 2.0) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--site", help="<name>.atlassian.net (default: meta.json#tracker.project.site)")
    ap.add_argument("--key", required=True, help="the project key, e.g. SHOP")
    ap.add_argument("--name", required=True, help="the project name")
    ap.add_argument("--dry-run", action="store_true", help="read only: say whether the project would be created")
    a = ap.parse_args(argv)
    email, token = os.environ.get("JIRA_EMAIL"), os.environ.get("JIRA_API_TOKEN")
    missing = [n for n, v in (("JIRA_EMAIL", email), ("JIRA_API_TOKEN", token)) if not v]
    if missing:
        print(f"set {' and '.join(missing)} in the environment (never on the command line or in the chat)", file=sys.stderr)
        return 2
    if not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}", a.key) or not a.name.strip():
        print("the key must be 2 to 10 capital letters or digits, starting with a letter, and the name not empty",
              file=sys.stderr)
        return 2
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    site = a.site or ((meta.get("tracker") or {}).get("project") or {}).get("site")
    if not site:
        print("no site: pass --site <name>.atlassian.net", file=sys.stderr)
        return 2
    if re.fullmatch(r"[A-Za-z0-9-]+", site):
        site += ".atlassian.net"
    try:
        base = allowed_base(str(site))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    jira = Jira(base, email, token)
    created = False
    try:
        status, me = jira.call("GET", "/rest/api/3/myself")   # first: with bad credentials a project reads as 404
        if status != 200:
            raise _refused("signing in", status, me)
        status, project = jira.call("GET", f"/rest/api/3/project/{a.key}")
        if status == 200 and project.get("name") != a.name:
            raise JiraError(f"the key {a.key} belongs to the project {project.get('name')!r}: choose another key")
        if status not in (200, 404):
            raise _refused("looking for the project", status, project)
        if status == 404:
            if a.dry_run:
                print(json.dumps({"would_create": {"site": base, "key": a.key, "name": a.name}}, ensure_ascii=False))
                return 0
            status, project = jira.call("POST", "/rest/api/3/project", {
                "key": a.key, "name": a.name, "projectTypeKey": "software", "projectTemplateKey": TEMPLATE,
                "leadAccountId": me["accountId"]})
            if status != 201:
                raise _refused("creating the project", status, project)
            created = True
        board = find_board(jira, a.key, 5 if created else 1, wait)
    except JiraError as e:
        print(e, file=sys.stderr)
        return 1
    out = {"created": created, "project": {"site": base.split("://", 1)[1], "project_key": a.key,
                                           "board_id": str(board["id"]) if board else None},
           "url": f"{base}/browse/{a.key}", "sprints": board["sprints"] if board else []}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if not board:
        print(f"{a.key} exists but no board with sprints was found: run this again in a minute, and if it stays so the "
              "project is not a scrum one", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
