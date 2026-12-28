"""Jira and Linear, seen by triage.py and fix.py as the same `Tracker` GitHub is: the rules stay in one place.

Each class answers with issues and comments in GitHub's shape, so no command knows where a bug lives. What differs:

- **credentials** come from the environment only (`JIRA_EMAIL` and `JIRA_API_TOKEN`, or `LINEAR_API_KEY`), are never
  printed, and go only to the tracker's own host;
- **priority** is native there. The `priority: P1` label stays as the sign that the triage decided it (Jira gives every
  new issue a priority), the native field carries the value, and a person can change it;
- **our comments** are recognised by the account the credentials belong to, since these trackers do not say who may write
  to the code. Another account's marker does not count;
- **the state** sits in a comment property on Jira, and in a line of code at the end of the comment on Linear.

Shapes read on 2026-12-28 from Linear's published schema and from the generated Jira Cloud v3 client. Stdlib only.
"""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlparse

import triage as tr

CLOSED = "triage: closed"   # an open issue that carries it was closed by `tidy` and reopened by a person
REF = re.compile(r"[A-Z][A-Z0-9_]*-\d+")
STATE = re.compile(r"\n*`bug-triage (\{.*\})`\s*\Z")
KEYLINE = re.compile(r"\A`bug-report (\S+)`\n*")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):   # urllib would carry the credentials to the new host
        return None


def http(method: str, url: str, headers: dict, body: dict | None = None) -> tuple[int, object]:
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), method=method,
                                 headers={"Content-Type": "application/json", "Accept": "application/json", **headers})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except urllib.error.URLError as e:
        raise RuntimeError(f"could not reach {urlparse(url).hostname}: {e.reason}") from e
    try:
        return status, json.loads(raw) if raw.strip() else None
    except ValueError:
        return status, raw[:300].decode("utf-8", "replace")


def env(*names: str) -> list:
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise tr.Refused(f"{' and '.join(missing)} not in the environment (never on the command line or in the chat). "
                         "Without them follow references/other-trackers.md §By hand, and nothing merges alone")
    return [os.environ[n] for n in names]


def stamp(text: str | None) -> str:
    """Any ISO time in GitHub's shape."""
    if not text:
        return "1970-01-01T00:00:00Z"
    form = "%Y-%m-%dT%H:%M:%S.%f%z" if "." in text else "%Y-%m-%dT%H:%M:%S%z"
    return datetime.strptime(text, form).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Elsewhere(tr.Tracker):
    """What Jira and Linear have in common."""

    def __init__(self, repo: str, meta: dict, http=http):
        super().__init__(repo, meta, api=None)
        self.http, self.project = http, ((meta.get("tracker") or {}).get("project") or {})
        self._me: str | None = None

    def closes(self, body: str) -> list:
        return [x.upper() for x in re.findall(
            r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+\[?([a-z][a-z0-9_]*-\d+)\b", body, re.I)]

    def priority_of(self, issue: dict) -> str | None:
        return (issue.get("native") or super().priority_of(issue)) if super().priority_of(issue) else None

    # scrum's own names for the four steps of a board; scrum/references owns when each one happens
    def status(self, step: str) -> str:
        default = {"todo": "Todo", "in_progress": "In Progress", "in_review": "In Review", "done": "Done"}
        return ((self.scrum.get("states") or {}).get(step) or default[step]).lower()

    def closed_duplicates(self) -> list:
        return [i for i in self.closed_issues("1970-01-02T00:00:00Z") if "duplicate" in tr.names_of(i)]

    def _open(self, issue: dict, n) -> dict:
        if issue["state"] != "open":
            raise tr.Refused(f"{tr.ref(n)} is closed. Its fix does not work and no release had it: `reopen`. It "
                             "came back after a release: a new issue that cites it")
        return issue

    def issue(self, n) -> dict:
        return self._open(self.any_issue(n), n)

    def _shape(self, names: list, **kw) -> dict:
        if CLOSED in (x.lower() for x in names) and kw["state"] == "open":
            kw["state_reason"] = "reopened"
        elif CLOSED in (x.lower() for x in names):
            kw["state_reason"] = "not_planned"
        return {"labels": [{"name": x} for x in names], "milestone": None, **kw}

    def _priority_in(self, names: list) -> str | None:
        return next((p for p in tr.PRIORITY.values() if self.priority_label(p) in names), None)

    def _comment(self, id_, body: str, author: str | None, created: str, updated: str) -> dict:
        return {"id": id_, "body": body, "created_at": stamp(created), "updated_at": stamp(updated or created),
                "user": {"type": "User"}, "author_association": "OWNER" if author and author == self.me else "NONE"}


def split(body: str) -> tuple[dict | None, str]:
    """(state, text) of a comment triage.py wrote."""
    m = tr.MARK.match(body)
    return (json.loads(m.group(1)), body[m.end():].lstrip("\n")) if m else (None, body)


def joined(state: dict, text: str) -> str:
    return f"<!-- bug-triage {json.dumps(state, sort_keys=True).replace('>', chr(92) + 'u003e')} -->\n{text}"


# --- Jira -----------------------------------------------------------------------------------------------------
def to_adf(text: str) -> dict:
    """Paragraphs, line breaks, **bold** and `code`: what triage.py writes, in Jira's document format."""
    blocks = []
    for para in re.split(r"\n{2,}", text.strip()):
        content: list = []
        for k, line in enumerate(para.split("\n")):
            if k:
                content.append({"type": "hardBreak"})
            for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", line):
                if not part:
                    continue
                kind = "strong" if part.startswith("**") else "code" if part.startswith("`") and len(part) > 1 else None
                node: dict = {"type": "text", "text": part.strip("*") if kind == "strong" else part.strip("`") if kind else part}
                if kind:
                    node["marks"] = [{"type": kind}]
                if node["text"]:
                    content.append(node)
        blocks.append({"type": "paragraph", "content": content})
    return {"type": "doc", "version": 1, "content": blocks}


def from_adf(node) -> str:
    if not isinstance(node, dict):
        return node or ""
    if node.get("type") == "text":
        return node.get("text", "")
    if node.get("type") == "hardBreak":
        return "\n"
    text = "".join(from_adf(x) for x in node.get("content") or [])
    return text + ("\n" if node.get("type") in ("paragraph", "heading", "listItem", "codeBlock") else "")


def jira_base(site: str) -> str:
    """https on an Atlassian Cloud host, or exactly the site the user named in JIRA_SITE: meta.json is in the repository
    and must not be able to send the credentials elsewhere (the rule of scrum/scripts/jira_estimate.py)."""
    full = lambda s: s.strip().rstrip("/") if "://" in s else f"https://{s.strip().rstrip('/')}"  # noqa: E731
    named = os.environ.get("JIRA_SITE")
    if named and full(site) == full(named):
        return full(named)
    u = urlparse(full(site))
    if u.scheme != "https" or u.username or u.password or u.port or u.path not in ("", "/") \
            or not re.fullmatch(r"[a-z0-9-]+\.atlassian\.net", (u.hostname or "").lower()):
        raise tr.Refused(f"refusing to send Jira credentials to {site!r}: not https://<name>.atlassian.net, and not the "
                         "site named in JIRA_SITE")
    return f"https://{u.hostname.lower()}"


class Jira(Elsewhere):
    NATIVE = {"P0": "Highest", "P1": "High", "P2": "Medium", "P3": "Low"}
    FIELDS = ["summary", "description", "labels", "status", "issuetype", "priority", "created", "updated",
              "resolutiondate"]

    def __init__(self, repo, meta, http=http):
        super().__init__(repo, meta, http)
        email, token = env("JIRA_EMAIL", "JIRA_API_TOKEN")
        self.key = str(self.project.get("project_key") or "")
        if not self.project.get("site") or not re.fullmatch(r"[A-Z][A-Z0-9_]*", self.key):
            raise tr.Refused("meta.json#tracker.project has no `site` or `project_key`: the scrum Setup records them")
        self.base = jira_base(str(self.project["site"]))
        self.auth = {"Authorization": "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()}

    def call(self, method: str, path: str, body: dict | None = None, ok404: bool = False):
        status, got = self.http(method, f"{self.base}/rest/api/3/{path}", self.auth, body)
        if status == 404 and ok404:
            return None
        if not 200 <= status < 300:
            said = json.dumps(got, ensure_ascii=False)[:300] if got else ""
            raise RuntimeError(f"Jira answered {status} to {method} {path.partition('?')[0]}: {said}")
        return got

    @property
    def me(self) -> str:
        self._me = self._me or self.call("GET", "myself")["accountId"]
        return self._me

    # labels there hold no spaces: `triage: to confirm` is written `triage:to-confirm`
    @staticmethod
    def slug(name: str) -> str:
        return re.sub(r":\s+", ":", name.strip()).replace(" ", "-")

    @property
    def labels(self) -> dict:
        if self._labels is None:
            out, at = [], 0
            while True:
                got = self.call("GET", f"label?startAt={at}&maxResults=1000")
                out += got["values"]
                at += len(got["values"])
                if got.get("isLast", True) or not got["values"]:
                    break
            self._labels = {x.lower(): x for x in out}
        return self._labels

    def areas(self) -> dict:
        """The labels of a Jira site are shared by every project: only the ones on this project's issues count."""
        since = (datetime.now(timezone.utc) - timedelta(days=180)).strftime("%Y-%m-%d")
        return tr.areas_in(x["name"] for i in self.open_issues() + self.closed_issues(since) for x in i["labels"])

    def ensure(self, name: str, color: str = "") -> str:
        return name   # a label exists there as soon as an issue carries it

    @property
    def known(self) -> dict:
        names = [tr.CONFIRM, tr.ASIDE, tr.INFO, tr.QUEUED, tr.BUSY, tr.DOING, tr.PAUSED, "fix: second try", CLOSED, *map(self.severity_label, tr.PRIORITY),
                 *map(self.priority_label, tr.PRIORITY.values())]
        return {self.slug(x).lower(): x for x in names}

    def _issue(self, x: dict) -> dict:
        f, known = x["fields"], self.known
        done = ((f.get("status") or {}).get("statusCategory") or {}).get("key") == "done"
        key = ((x.get("properties") or {}).get("bug-report") or {}).get("key")
        native = {**{v: k for k, v in self.NATIVE.items()}, "Lowest": "P3"}.get((f.get("priority") or {}).get("name"))
        return self._shape([known.get(y.lower(), y) for y in f.get("labels") or []], number=x["key"],
                           title=f.get("summary") or "", state="closed" if done else "open", native=native,
                           status=((f.get("status") or {}).get("name") or "").lower(),
                           stage=((f.get("status") or {}).get("statusCategory") or {}).get("key"),
                           body=(f"<!-- bug-report {key} -->\n" if key else "") + from_adf(f.get("description")),
                           type={"name": (f.get("issuetype") or {}).get("name")}, created_at=stamp(f.get("created")),
                           updated_at=stamp(f.get("updated")), closed_at=stamp(f.get("resolutiondate") or f.get("updated")))

    def _search(self, jql: str) -> list:
        out, token = [], None
        while True:
            body = {"jql": f'project = "{self.key}" AND {jql}', "fields": self.FIELDS, "properties": ["bug-report"],
                    "maxResults": 100, **({"nextPageToken": token} if token else {})}
            got = self.call("POST", "search/jql", body)
            out += [self._issue(x) for x in got.get("issues") or []]
            token = got.get("nextPageToken")
            if not token:
                return out

    def open_issues(self) -> list:
        return self._search("statusCategory != Done ORDER BY created ASC")

    def closed_issues(self, since: str) -> list:
        day = since[:10]   # JQL reads dates in the account's own zone: ask for the whole day, the caller filters
        return self._search(f'statusCategory = Done AND updated >= "{day}" ORDER BY updated DESC')

    def any_issue(self, n) -> dict:
        self._mine(n)
        return self._issue(self.call("GET", f"issue/{n}?fields={','.join(self.FIELDS)}&properties=bug-report"))

    def _mine(self, n) -> None:
        if not isinstance(n, str) or not REF.fullmatch(n) or n.rsplit("-", 1)[0] != self.key:
            raise tr.Refused(f"{n} is not an issue of the Jira project {self.key}")

    def comments(self, n) -> list:
        out, at = [], 0
        while True:
            got = self.call("GET", f"issue/{n}/comment?orderBy=created&maxResults=100&startAt={at}")
            out += got["comments"]
            at += len(got["comments"])
            if not got["comments"] or at >= got["total"]:
                break
        author = lambda c: (c.get("author") or {}).get("accountId")  # noqa: E731
        ours, states = [int(c["id"]) for c in out if author(c) == self.me], {}
        for k in range(0, len(ours), 1000):
            for c in self.call("POST", "comment/list?expand=properties", {"ids": ours[k:k + 1000]})["values"]:
                for p in c.get("properties") or []:
                    if p["key"] == "bug-triage":
                        states[str(c["id"])] = p["value"]
        rows = []
        for c in out:
            s = states.get(str(c["id"]))
            rows.append(self._comment(c["id"], joined(s["state"], s["text"]) if s else from_adf(c.get("body")), author(c),
                                      c["created"], c.get("updated")))
        return rows

    def _said(self, body: str) -> dict:
        state, text = split(body)
        prop = {"properties": [{"key": "bug-triage", "value": {"state": state, "text": text}}]} if state else {}
        return {"body": to_adf(text), **prop}

    def comment(self, n, body: str) -> None:
        self.call("POST", f"issue/{n}/comment", self._said(body))

    def edit_comment(self, n, id_, body: str) -> None:
        self.call("PUT", f"issue/{n}/comment/{id_}", self._said(body))

    def add(self, n, names: list) -> None:
        update: dict = {"labels": [{"add": self.slug(x)} for x in names]}
        p = self._priority_in(names)
        if not p:
            self.call("PUT", f"issue/{n}", {"update": update})
            return
        try:
            self.call("PUT", f"issue/{n}", {"update": {**update, "priority": [{"set": {"name": self.NATIVE[p]}}]}})
        except RuntimeError as e:   # a project with its own priorities, or none: the label still says it
            if "answered 400" not in str(e):
                raise
            self.call("PUT", f"issue/{n}", {"update": update})

    def drop(self, n, issue: dict, names: list) -> None:
        gone = [x for x in names if x.lower() in tr.names_of(issue)]
        if gone:
            self.call("PUT", f"issue/{n}", {"update": {"labels": [{"remove": self.slug(x)} for x in gone]}})

    def move(self, n, step: str) -> None:
        now, name, kind = self.any_issue(n), self.status(step), {"todo": "new", "in_progress": "indeterminate",
                                                                 "in_review": None, "done": "done"}[step]
        # Jira does not say which open status comes first: go forward only from one known to come before
        before = {"todo": now["state"] == "open", "in_progress": now["stage"] == "new", "done": now["state"] == "open",
                  "in_review": now["stage"] == "new" or now["status"] == self.status("in_progress")}
        if now["status"] == name or not before[step]:
            return
        ways = self.call("GET", f"issue/{n}/transitions")["transitions"]
        way = next((t for t in ways if t["to"]["name"].lower() == name), None) or next(
            (t for t in ways if kind and t["to"]["statusCategory"]["key"] == kind), None)
        if way:
            self.call("POST", f"issue/{n}/transitions", {"transition": {"id": way["id"]}})
        elif step != "in_review":   # many boards have no such column
            raise tr.Refused(f"Jira's workflow has no way from {now['status']!r} to {name!r} for {n}")

    def reopen(self, n) -> None:
        ways = [t for t in self.call("GET", f"issue/{n}/transitions")["transitions"]
                if ((t.get("to") or {}).get("statusCategory") or {}).get("key") in ("new", "indeterminate")]
        if not ways:
            raise tr.Refused(f"Jira's workflow has no way from here to an open status for {n}: move it by hand")
        way = min(ways, key=lambda t: (t["to"]["name"].lower() != self.status("todo"), t["to"]["statusCategory"]["key"] != "new"))
        self.call("POST", f"issue/{n}/transitions", {"transition": {"id": way["id"]}})

    def close(self, n, reason: str) -> None:
        ends = [t for t in self.call("GET", f"issue/{n}/transitions")["transitions"]
                if ((t.get("to") or {}).get("statusCategory") or {}).get("key") == "done"]
        if not ends:
            raise tr.Refused(f"Jira's workflow has no way from here to a closed status for {n}: move it by hand")
        words = {"duplicate": r"duplic", "not_planned": r"won.?t|cancel|declin|reject|annull"}.get(reason)
        end = next((t for t in ends if words and re.search(words, t["to"].get("name") or "", re.I)), ends[0])
        self.call("POST", f"issue/{n}/transitions", {"transition": {"id": end["id"]}})
        if reason == "not_planned":
            self.add(n, [CLOSED])

    def create(self, title: str, key: str, body: str, bug: str) -> str:
        fields = {"project": {"key": self.key}, "summary": title, "description": to_adf(body), "labels": [self.slug(bug)]}
        prop = [{"key": "bug-report", "value": {"key": key}}]
        types = [t["name"] for t in self.call("GET", f"project/{self.key}")["issueTypes"] if not t.get("subtask")]
        kind = next((t for t in types if t.lower() == "bug"), next((t for t in types if t.lower() == "task"), None))
        if not kind:
            raise tr.Refused(f"the Jira project {self.key} has neither a Bug nor a Task type")
        return self.call("POST", "issue", {"fields": {**fields, "issuetype": {"name": kind}}, "properties": prop})["key"]


# --- Linear ---------------------------------------------------------------------------------------------------
class Linear(Elsewhere):
    NATIVE = {"P0": 1, "P1": 2, "P2": 3, "P3": 4}
    ISSUE = ("identifier title description priority createdAt updatedAt completedAt canceledAt cycle{id} "
             "state{name type position} team{id} labels(first:50){nodes{id name}}")

    def __init__(self, repo, meta, http=http):
        super().__init__(repo, meta, http)
        (self.token,) = env("LINEAR_API_KEY")
        self.team = str(self.project.get("team_id") or "")
        if not self.team:
            raise tr.Refused("meta.json#tracker.project has no `team_id`: the scrum Setup records it")

    def call(self, query: str, **variables):
        status, got = self.http("POST", "https://api.linear.app/graphql", {"Authorization": self.token},
                                {"query": query, "variables": variables})
        errors = got.get("errors") if isinstance(got, dict) else None
        if not 200 <= status < 300 or errors or not isinstance(got, dict):
            said = "; ".join(str(e.get("message")) for e in errors or [])[:300]
            raise RuntimeError(f"Linear answered {status}: {said}")
        return got["data"]

    def _change(self, name: str, inner: str, **variables) -> dict:
        got = self.call(inner, **variables)[name]
        if not got["success"]:
            raise RuntimeError(f"Linear refused {name}")
        return got

    def _all(self, field: str, query: str, **variables) -> list:
        out, after = [], None
        while True:
            got = self.call(query, after=after, **variables)
            for part in field.split("."):
                got = got[part]
            out += got["nodes"]
            if not got["pageInfo"]["hasNextPage"]:
                return out
            after = got["pageInfo"]["endCursor"]

    @property
    def me(self) -> str:
        self._me = self._me or self.call("query{viewer{id}}")["viewer"]["id"]
        return self._me

    @property
    def labels(self) -> dict:
        if self._labels is None:
            rows = self._all("issueLabels", "query($after:String,$team:ID!){issueLabels(first:100,after:$after,filter:{or:["
                             "{team:{id:{eq:$team}}},{team:{null:true}}]}){nodes{id name} pageInfo{hasNextPage endCursor}}}",
                             team=self.team)
            self._labels = {x["name"].lower(): x["name"] for x in rows}
            self.ids = {x["name"].lower(): x["id"] for x in rows}
        return self._labels

    def ensure(self, name: str, color: str = "ededed") -> str:
        if name.lower() not in self.labels:
            got = self._change("issueLabelCreate", "mutation($input:IssueLabelCreateInput!){issueLabelCreate(input:$input)"
                               "{success issueLabel{id name}}}",
                               input={"name": name, "color": f"#{color}", "teamId": self.team})["issueLabel"]
            self.labels[name.lower()], self.ids[name.lower()] = got["name"], got["id"]
        return self.labels[name.lower()]

    def _issue(self, x: dict) -> dict:
        m = KEYLINE.match(x.get("description") or "")
        body = f"<!-- bug-report {m.group(1)} -->\n{x['description'][m.end():]}" if m else x.get("description") or ""
        return self._shape([y["name"] for y in x["labels"]["nodes"]], number=x["identifier"], title=x["title"], body=body,
                           state="closed" if x["state"]["type"] in ("completed", "canceled", "duplicate") else "open",
                           status=x["state"], native={v: k for k, v in self.NATIVE.items()}.get(int(x["priority"] or 0)), type=None,
                           milestone=x.get("cycle"), team=x["team"]["id"], created_at=stamp(x["createdAt"]),
                           updated_at=stamp(x["updatedAt"]),
                           closed_at=stamp(x.get("canceledAt") or x.get("completedAt") or x["updatedAt"]))

    def _find(self, where: dict) -> list:
        rows = self._all("issues", "query($after:String,$filter:IssueFilter){issues(first:50,after:$after,filter:$filter)"
                         "{nodes{" + self.ISSUE + "} pageInfo{hasNextPage endCursor}}}",
                         filter={"team": {"id": {"eq": self.team}}, **where})
        return sorted(map(self._issue, rows), key=lambda i: i["created_at"])

    def open_issues(self) -> list:
        return self._find({"state": {"type": {"nin": ["completed", "canceled", "duplicate"]}}})

    def closed_issues(self, since: str) -> list:
        return self._find({"state": {"type": {"in": ["completed", "canceled", "duplicate"]}}, "updatedAt": {"gte": since}})

    def any_issue(self, n) -> dict:
        if not isinstance(n, str) or not REF.fullmatch(n):
            raise tr.Refused(f"{n} is not a Linear issue")
        i = self._issue(self.call("query($id:String!){issue(id:$id){" + self.ISSUE + "}}", id=n)["issue"])
        if i["team"] != self.team:
            raise tr.Refused(f"{n} belongs to another Linear team")
        return i

    def comments(self, n) -> list:
        rows = self._all("issue.comments", "query($after:String,$id:String!){issue(id:$id){comments(first:100,after:$after)"
                         "{nodes{id body createdAt updatedAt user{id}} pageInfo{hasNextPage endCursor}}}}", id=n)
        out = []
        for c in sorted(rows, key=lambda c: c["createdAt"]):
            body, m = c["body"] or "", STATE.search(c["body"] or "")
            if m:
                try:
                    body = joined(json.loads(m.group(1)), body[:m.start()])
                except ValueError:
                    pass
            out.append(self._comment(c["id"], body, (c.get("user") or {}).get("id"), c["createdAt"], c["updatedAt"]))
        return out

    @staticmethod
    def _said(body: str) -> str:
        state, text = split(body)
        # Linear shows an HTML comment, so the state is a line of code; a backtick inside would end it
        return text + "\n\n`bug-triage " + json.dumps(state, sort_keys=True).replace("`", "\\u0060") + "`" if state else text

    def comment(self, n, body: str) -> None:
        self._change("commentCreate", "mutation($input:CommentCreateInput!){commentCreate(input:$input){success}}",
                     input={"issueId": n, "body": self._said(body)})

    def edit_comment(self, n, id_, body: str) -> None:
        self._change("commentUpdate", "mutation($id:String!,$input:CommentUpdateInput!){commentUpdate(id:$id,input:$input)"
                     "{success}}", id=id_, input={"body": self._said(body)})

    def _update(self, n, **what) -> None:
        self._change("issueUpdate", "mutation($id:String!,$input:IssueUpdateInput!){issueUpdate(id:$id,input:$input)"
                     "{success}}", id=n, input=what)

    def add(self, n, names: list) -> None:
        p = self._priority_in(names)
        self._update(n, addedLabelIds=[self.ids[self.ensure(x).lower()] for x in names],
                     **({"priority": self.NATIVE[p]} if p else {}))

    def drop(self, n, issue: dict, names: list) -> None:
        gone = [x.lower() for x in names if x.lower() in tr.names_of(issue)]
        if gone and self.labels:
            self._update(n, removedLabelIds=[self.ids[x] for x in gone])

    @staticmethod
    def _place(state: dict) -> tuple:
        order = ("triage", "backlog", "unstarted", "started", "completed", "canceled", "duplicate")
        return order.index(state["type"]), state["position"]

    def _states(self) -> list:
        got = self.call("query($id:String!){team(id:$id){states(first:100){nodes{id name type position}}}}", id=self.team)
        return sorted(got["team"]["states"]["nodes"], key=self._place)

    def move(self, n, step: str) -> None:
        now, name = self.any_issue(n), self.status(step)
        kind = {"todo": "unstarted", "in_progress": "started", "in_review": None, "done": "completed"}[step]
        states = self._states()
        to = next((s for s in states if s["name"].lower() == name), None) or next(
            (s for s in states if s["type"] == kind), None)
        if not to:
            if step != "in_review":   # many boards have no such column
                raise tr.Refused(f"the Linear team has no status for {name!r}")
        elif now["state"] == "open" and (step == "todo" or self._place(now["status"]) < self._place(to)):
            self._update(n, stateId=to["id"])

    def reopen(self, n) -> None:
        states = [s for s in self._states() if s["type"] == "unstarted"]
        if not states:
            raise tr.Refused(f"the Linear team has no status for work to do: move {n} by hand")
        self._update(n, stateId=min(states, key=lambda s: s["name"].lower() != self.status("todo"))["id"])

    def close(self, n, reason: str) -> None:
        ends = [s for s in self._states() if s["type"] == "canceled"]
        if not ends:
            raise tr.Refused(f"the Linear team has no canceled status: move {n} by hand")
        if reason == "not_planned":
            self.add(n, [CLOSED])
        self._update(n, stateId=ends[0]["id"])

    def create(self, title: str, key: str, body: str, bug: str) -> str:
        got = self._change("issueCreate", "mutation($input:IssueCreateInput!){issueCreate(input:$input)"
                           "{success issue{identifier}}}",
                           input={"teamId": self.team, "title": title, "description": f"`bug-report {key}`\n\n{body}",
                                  "labelIds": [self.ids[self.ensure(bug).lower()]]})
        return got["issue"]["identifier"]


KINDS = {"jira": Jira, "linear": Linear}
