#!/usr/bin/env python3
"""triage.py — the bug queue of a project, on GitHub, Jira or Linear, with the confirmation rule held by code.

    triage.py file    --repo O/N --title T --body-file B --key K   a tester, person or agent, reports a bug once per key
    triage.py queue   --repo O/N [--limit 20]            what still needs a decision, oldest first (reads only)
    triage.py apply   N --repo O/N --severity S3 --evidence reproduced --where production --text-file F
                      [--priority P2] [--second S2] [--needs-person "what has to be decided"]
    triage.py info    N --repo O/N --text-file F         ask the reporter for what is missing
    triage.py duplicate N --of M --repo O/N --text-file F [--second-agrees]
    triage.py tidy    --repo O/N                         close what nobody answered in 20 days
    triage.py other   N --repo O/N --label question      not a bug: an existing label takes it out of the queue
    triage.py hold    N --repo O/N                       security: a person looks at it, nothing is said in public
    triage.py confirm N --repo O/N (--user-said "…" | --on-github) [--severity S2] [--priority P1]
    triage.py ready   --repo O/N [--json]                the agents' lane: what a fix can start on, worst first
    triage.py doing   --repo O/N                         taken by a fix and not finished
    triage.py move    N --repo O/N --to in_review         Jira and Linear: the issue's step on the board, forward only
    triage.py report  --repo O/N [--hours 24]            the summary: to confirm first (reads only)

Two lanes. The agents' lane is the rule, whatever the severity; S1 and S2 enter it only with the severity a second agent
gave on its own (`--second`), and the worse of the two stands. Only what a person must decide (`--needs-person`) waits:
the issue gets its severity and the label `triage: to confirm`, and its priority once they answer. With
BUG_TRIAGE_UNATTENDED=1 (a night run) `--user-said` is refused, because nobody is there to say anything. Nothing here
touches code; an issue is closed only as a duplicate a second agent agreed on, or when nobody answered. GitHub goes
through `gh api`, Jira and Linear through `trackers.py`; `meta.json#tracker.provider` says which. N is 12 or ABC-12.
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PRIORITY = {"S1": "P0", "S2": "P1", "S3": "P2", "S4": "P3"}
SERIOUS = ("S1", "S2")
CONFIRM, INFO = "triage: to confirm", "triage: needs info"
DOING = "fix: in progress"  # bug-fix took it
COLORS = {"S1": "b60205", "S2": "d93f0b", "S3": "fbca04", "S4": "c5def5"}
EVIDENCE = ("reproduced", "logs", "code")
STALE_DAYS = 20
KEY = re.compile(r"\A<!-- bug-report (\S+) -->")
MARK = re.compile(r"\A<!-- bug-triage (\{.*?\}) -->")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.I)
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}


class Refused(Exception):
    """A rule said no; the message carries the way through."""


def gh_api(method: str, path: str, body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path]
    if body is not None:
        cmd += ["--input", "-"]
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {method} {path}: {r.stderr.strip() or r.stdout.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


class Tracker:
    def __init__(self, repo: str, meta: dict | None = None, api=gh_api):
        self.repo, self.api = repo, api
        self.scrum = (meta or {}).get("scrum") or {}
        self._labels: dict[str, str] | None = None

    def pages(self, path: str) -> list:
        out, page = [], 1
        while True:
            sep = "&" if "?" in path else "?"
            got = self.api("GET", f"repos/{self.repo}/{path}{sep}per_page=100&page={page}")
            out += got
            if len(got) < 100:
                return out
            page += 1

    # --- labels: the repository's own spelling wins -----------------------------------------------------------
    @property
    def labels(self) -> dict[str, str]:
        if self._labels is None:
            self._labels = {x["name"].lower(): x["name"] for x in self.pages("labels")}
        return self._labels

    def severity_label(self, s: str) -> str:
        n = s[1]
        names = [(self.scrum.get("severity_labels") or {}).get(s), f"severity: {s}", f"severity:{s}", f"severity::{n}",
                 f"severity/{s}", f"severity: {n}", f"sev{n}", f"sev-{n}", s]
        return self._own(names, f"severity: {s}")

    def priority_label(self, p: str) -> str:
        return self._own([f"priority: {p}", f"priority:{p}", f"priority/{p}", f"priority::{p[1]}", p], f"priority: {p}")

    def bug_label(self) -> str:
        return self._own([self.scrum.get("bug_label"), "bug", "type: bug", "type::bug", "kind/bug"], "bug")

    def _own(self, names: list, default: str) -> str:
        for n in names:
            if n and n.lower() in self.labels:
                return self.labels[n.lower()]
        return next((n for n in names if n), default)

    def ensure(self, name: str, color: str = "ededed") -> str:
        if name.lower() not in self.labels:
            self.api("POST", f"repos/{self.repo}/labels", {"name": name, "color": color})
            self.labels[name.lower()] = name
        return self.labels[name.lower()]

    # --- reading an issue -------------------------------------------------------------------------------------
    def severity_of(self, issue: dict) -> str | None:
        have = names_of(issue)
        return next((s for s in PRIORITY if self.severity_label(s).lower() in have), None)

    def priority_of(self, issue: dict) -> str | None:
        have = names_of(issue)
        return next((p for p in PRIORITY.values() if self.priority_label(p).lower() in have), None)

    def issue(self, n: int) -> dict:
        i = self.any_issue(n)
        if i["state"] != "open":
            raise Refused(f"{ref(n)} is closed; a bug that came back is a new issue that cites it")
        return i

    def any_issue(self, n: int) -> dict:
        i = self.api("GET", f"repos/{self.repo}/issues/{n}")
        if "pull_request" in i:
            raise Refused(f"{ref(n)} is a pull request, not an issue")
        return i

    def open_issues(self) -> list:
        """Oldest first."""
        return [i for i in self.pages("issues?state=open&sort=created&direction=asc") if "pull_request" not in i]

    def closed_issues(self, since: str) -> list:
        """Touched since then; `closed_at` says when each was closed."""
        return [i for i in self.pages(f"issues?state=closed&since={since}") if "pull_request" not in i]

    def comments(self, n: int) -> list:
        return self.pages(f"issues/{n}/comments")

    def private(self) -> bool:
        return self.api("GET", f"repos/{self.repo}")["private"]

    def closes(self, body: str) -> list:
        """The issues a pull request's description closes."""
        return [int(x) for x in re.findall(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", body, re.I)]

    def own_comment(self, n: int, comments: list | None = None, kind: str | None = None) -> tuple[dict, dict] | None:
        """Our last comment (of that kind) and its state. Anyone can paste the marker: the author must be able to write."""
        for c in reversed(self.comments(n) if comments is None else comments):
            m = MARK.match(c["body"] or "")
            if m and (c.get("author_association") in TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
                try:
                    state = json.loads(m.group(1))
                except ValueError:
                    continue
                if kind in (None, state.get("kind")):
                    return c, state
        return None

    # --- writing ----------------------------------------------------------------------------------------------
    def say(self, n: int, state: dict, text: str) -> None:
        data = json.dumps(state, sort_keys=True).replace(">", "\\u003e")  # a `-->` in it would end the comment
        body = f"<!-- bug-triage {data} -->\n{text}"
        mine = self.own_comment(n, kind="severity") if state["kind"] == "severity" else None
        if mine:
            self.edit_comment(n, mine[0]["id"], body)
        else:
            self.comment(n, body)

    def comment(self, n: int, body: str) -> None:
        self.api("POST", f"repos/{self.repo}/issues/{n}/comments", {"body": body})

    def edit_comment(self, n: int, id_: int, body: str) -> None:
        self.api("PATCH", f"repos/{self.repo}/issues/comments/{id_}", {"body": body})

    def create(self, title: str, key: str, body: str, bug: str) -> int:
        return self.api("POST", f"repos/{self.repo}/issues",
                        {"title": title, "body": f"<!-- bug-report {key} -->\n{body}", "labels": [bug]})["number"]

    def add(self, n: int, names: list) -> None:
        # one call: a severity must never land without its `to confirm`, or it would read as confirmed
        self.api("POST", f"repos/{self.repo}/issues/{n}/labels", {"labels": names})

    def close(self, n: int, reason: str) -> None:
        self.api("PATCH", f"repos/{self.repo}/issues/{n}", {"state": "closed", "state_reason": reason})

    def move(self, n: int, step: str) -> None:
        """todo · in_progress · in_review · done. GitHub has no columns: the labels say it, and done is closed. A pull
        request closes its issue by itself only on the default branch, so it is not left to that."""
        if step == "done" and self.any_issue(n)["state"] == "open":
            self.close(n, "completed")

    def drop(self, n: int, issue: dict, names: list) -> None:
        from urllib.parse import quote
        gone = {x.lower() for x in names}
        for x in issue["labels"]:
            if x["name"].lower() in gone:
                self.api("DELETE", f"repos/{self.repo}/issues/{n}/labels/{quote(x['name'], safe='')}")


def ref(n) -> str:
    """How people write it: #12 on GitHub, ABC-12 elsewhere."""
    return n if isinstance(n, str) else f"#{n}"


def issue_id(text: str):
    text = text.lstrip("#")
    if text.isdigit():
        return int(text)
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", text):
        return text.upper()
    raise argparse.ArgumentTypeError(f"{text!r} is not an issue: 12 or ABC-12")


def age(n) -> int:
    return n if isinstance(n, int) else int(n.rsplit("-", 1)[1])


def tracker(repo: str, meta: dict) -> Tracker:
    """Where the project's bugs live: `meta.json#tracker.provider`, GitHub when nothing says otherwise."""
    provider = (meta.get("tracker") or {}).get("provider") or "github"
    if provider == "github":
        return Tracker(repo, meta)
    sys.modules.setdefault("triage", sys.modules[__name__])   # run as a script, this module is `__main__`
    import trackers
    if provider not in trackers.KINDS:
        raise Refused(f"no tracker called {provider!r} here: github, jira or linear")
    return trackers.KINDS[provider](repo, meta)


def names_of(issue: dict) -> set:
    return {x["name"].lower() for x in issue.get("labels", [])}


def when(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def text_of(path) -> str:
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        raise Refused(f"{path} is empty: say why, in the project's language")
    if EMAIL.search(text):
        raise Refused("the text holds an email address: an issue never carries a person's data, use an internal id")
    return text


def said(words: str | None) -> str | None:
    if words is None:
        return None
    if os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":
        raise Refused("--user-said in an unattended run: nobody is there to confirm. Leave it `to confirm`")
    if not words.strip():
        raise Refused("--user-said needs the person's own words")
    return words.strip()


# --- the commands ---------------------------------------------------------------------------------------------
def queue(t: Tracker) -> dict:
    """new · answered (the reporter replied) · confirmed (a person removed `to confirm` on GitHub)."""
    out: dict = {"new": [], "answered": [], "confirmed": []}
    bug = t.bug_label().lower()
    for i in t.open_issues():
        have = names_of(i)
        if CONFIRM in have or "duplicate" in have:
            continue
        if INFO in have:
            comments = t.comments(i["number"])
            mine = t.own_comment(i["number"], comments)
            if not mine or comments[-1]["id"] != mine[0]["id"] or i.get("state_reason") == "reopened":
                out["answered"].append(i)
        elif t.severity_of(i):
            if not t.priority_of(i) and t.own_comment(i["number"]):
                out["confirmed"].append(i)
        else:
            kind = ((i.get("type") or {}).get("name") or "").lower()
            if bug in have or kind == "bug" or not (have or kind or i.get("milestone")):
                out["new"].append(i)
    return out


def apply(t: Tracker, n: int, severity: str, evidence: str, where: str, text: str, priority: str | None = None,
          user_said: str | None = None, needs_person: str | None = None, second: str | None = None) -> str:
    i = t.issue(n)
    have = t.severity_of(i)
    if have and have != severity and not user_said:
        raise Refused(f"{ref(n)} already has {have}: a person changes it with `confirm {n} --severity {severity}`")
    if have and have == severity and t.priority_of(i):
        return f"{ref(n)} already triaged: {have} · {t.priority_of(i)}"
    if have and not user_said and (CONFIRM in names_of(i) or t.own_comment(n)):
        raise Refused(f"{ref(n)} is {have} already: it is waiting for a person, or confirmed (`confirm {n} --on-github`)")
    if severity in SERIOUS and not (second or needs_person or user_said):
        raise Refused(f"{severity} needs a second agent: one that has not seen your answer reads {ref(n)} and gives "
                      "its own severity; pass it with --second")
    if second and second < severity:  # "S1" < "S2": a smaller number is worse
        raise Refused(f"the second agent says {second}: the worse of the two stands, so --severity {second}")
    p = priority or PRIORITY[severity]
    waits = bool(needs_person) and not user_said
    t.ensure(t.severity_label(severity), COLORS[severity])
    t.ensure(t.bug_label(), "d73a4a")
    line = f"**{severity} · {p}** · {where}" + (f" · `{CONFIRM}`" if waits else "")
    state = {"kind": "severity", "severity": severity, "priority": p, "evidence": evidence, "where": where,
             "decide": needs_person if waits else None, "second": second}
    t.say(n, state, f"{line}\n\n" + (f"**?** {needs_person}\n\n" if state["decide"] else "") + text)
    add = [t.bug_label(), t.severity_label(severity)]
    add.append(t.ensure(CONFIRM, "d93f0b") if waits else t.ensure(t.priority_label(p), "d93f0b"))
    t.add(n, add)
    t.drop(n, i, [INFO, CONFIRM] if not waits else [INFO])
    if have and have != severity:
        t.drop(n, i, [t.severity_label(have)])
    return f"{ref(n)} {severity} · {p}" + (" — proposed, waits for a person" if waits else "")


def confirm(t: Tracker, n: int, severity: str | None = None, priority: str | None = None,
            on_github: bool = False, words: str | None = None) -> str:
    i = t.issue(n)
    have, mine = t.severity_of(i), t.own_comment(n, kind="severity")
    state = mine[1] if mine else {}
    if on_github:
        if CONFIRM in names_of(i):
            raise Refused(f"{ref(n)} still has `{CONFIRM}`: nobody has confirmed it")
        if not have or not state:
            raise Refused(f"{ref(n)} was never proposed by a triage: run `apply`")
        if severity or priority:
            raise Refused("--on-github takes what the person left on the issue; drop --severity and --priority")
    s = severity or have
    if not s:
        raise Refused(f"{ref(n)} has no severity: pass --severity")
    p = priority or (state["priority"] if state.get("severity") == s and state.get("priority") else PRIORITY[s])
    if words:  # the fix starts from this answer, so it is written where the fix will read it
        if EMAIL.search(words):
            raise Refused("the answer holds an email address: write it without")
        before = mine[0]["body"].split("\n", 1)[1] if state else ""
        t.say(n, {**state, "kind": "severity", "severity": s, "priority": p, "answer": words},
              f"{before}\n\n**→** {words}")
    t.ensure(t.severity_label(s), COLORS[s])
    t.add(n, [t.bug_label(), t.severity_label(s), t.ensure(t.priority_label(p), "d93f0b")])
    old = [t.severity_label(x) for x in PRIORITY if x != s] + [t.priority_label(x) for x in PRIORITY.values() if x != p]
    t.drop(n, i, old + [CONFIRM])
    return f"{ref(n)} {s} · {p} — confirmed"


def info(t: Tracker, n: int, text: str) -> str:
    i = t.issue(n)
    if t.severity_of(i):
        raise Refused(f"{ref(n)} already has a severity")
    t.say(n, {"kind": "info"}, text)
    t.add(n, [t.ensure(INFO, "d4c5f9")])
    return f"{ref(n)} waits for the reporter"


def duplicate(t: Tracker, n: int, of: int, text: str, second_agrees: bool = False) -> str:
    if n == of:
        raise Refused("an issue is not a duplicate of itself")
    i = t.issue(n)
    if t.any_issue(of)["state"] != "open":
        raise Refused(f"{ref(of)} is not an open issue: a bug that came back is triaged, and cites the old one")
    t.say(n, {"kind": "duplicate", "of": of}, f"{ref(of)}\n\n{text}")
    t.add(n, [t.ensure("duplicate", "cfd3d7")])
    t.drop(n, i, [INFO])
    if not second_agrees:
        return f"{ref(n)} marked as a duplicate of {ref(of)}, still open"
    t.close(n, "duplicate")
    return f"{ref(n)} closed as a duplicate of {ref(of)}"


def tidy(t: Tracker, now: datetime | None = None) -> list:
    """Close the issues whose question got no answer in STALE_DAYS. A closed one can always be reopened."""
    now, closed = now or datetime.now(timezone.utc), []
    for i in t.open_issues():
        if INFO not in names_of(i) or i.get("state_reason") == "reopened":
            continue
        comments = t.comments(i["number"])
        mine = t.own_comment(i["number"], comments)
        if (mine and comments[-1]["id"] == mine[0]["id"]
                and now - when(mine[0]["created_at"]) > timedelta(days=STALE_DAYS)):
            t.close(i["number"], "not_planned")
            closed.append(i["number"])
    return closed


def other(t: Tracker, n: int, label: str) -> str:
    t.issue(n)
    if label.lower() not in t.labels:
        raise Refused(f"no label {label!r} here; the repository has: {', '.join(sorted(t.labels.values()))}")
    if label.lower() == t.bug_label().lower() or label.lower() in (CONFIRM, INFO):
        raise Refused(f"{label!r} would keep it in the triage")
    t.add(n, [t.labels[label.lower()]])
    return f"{ref(n)} is not a bug: {label}"


def hold(t: Tracker, n: int) -> str:
    t.issue(n)
    t.add(n, [t.ensure(CONFIRM, "d93f0b")])
    return f"{ref(n)} waits for a person; the details go in the private advisory and in the report, never on the issue"


def file(t: Tracker, title: str, body: str, key: str, security: bool = False) -> str:
    """One open issue per key, whoever finds the bug and however often. The issue enters the queue; no severity here."""
    if not re.fullmatch(r"[\w./:#@-]{3,200}", key):
        raise Refused("--key is 3-200 letters, digits or ./:#@_- : the failing check's own name, stable across runs")
    if EMAIL.search(title):
        raise Refused("the title holds an email address")
    if security and not t.private():
        raise Refused("a security hole on a public repository: no issue. Open a draft advisory "
                      "(references/github.md, Security), which only the repository's admins read")
    for i in t.open_issues():
        m = KEY.match(i.get("body") or "")
        if m and m.group(1) == key:
            if INFO in names_of(i):  # nobody else answers for a test agent: seeing it again is the answer
                t.comment(i["number"], body)
                return f"{ref(i['number'])} was waiting for information: seen again, back in the queue"
            return f"{ref(i['number'])} already open for {key}"
    bug = t.ensure(t.bug_label(), "d73a4a")
    n = t.create(title, key, body, bug)
    return f"{ref(n)} created"


def ready(t: Tracker) -> list:
    """The agents' lane: decided here, or confirmed by a person. What still waits for a person is in `report`."""
    out = []
    for i in t.open_issues():
        s = t.severity_of(i)
        have = names_of(i)
        if not s or have & {CONFIRM, INFO, DOING, "duplicate"}:
            continue
        mine = t.own_comment(i["number"], kind="severity")
        if not mine:
            continue
        out.append({"number": i["number"], "title": i["title"], "severity": s,
                    "priority": t.priority_of(i) or mine[1]["priority"],
                    "evidence": mine[1].get("evidence"), "where": mine[1].get("where"),
                    "answer": mine[1].get("answer")})
    return sorted(out, key=lambda x: (x["severity"], x["priority"], age(x["number"])))


def doing(t: Tracker) -> list:
    """Taken by a fix and not finished: a run that died leaves them here."""
    return [i for i in t.open_issues() if DOING in names_of(i)]


def report(t: Tracker, hours: int = 24, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    rows: dict = {"confirm": [], "doing": [], "decided": [], "duplicate": [], "closed": [], "waiting": []}
    for i in t.open_issues():
        have, line = names_of(i), f"{ref(i['number'])} {i['title']}"
        s = t.severity_of(i)
        if CONFIRM in have:
            mine = t.own_comment(i["number"], kind="severity")
            p = mine[1].get("priority") if mine else None
            ask = f" — {mine[1]['decide']}" if mine and mine[1].get("decide") else ""
            rows["confirm"].append((s or "S0", f"{s} · {p or PRIORITY[s]} — {line}{ask}" if s
                                    else f"no severity on the issue: read the private advisory — {line}"))
        elif INFO in have:
            rows["waiting"].append(("", line))
        elif DOING in have:
            rows["doing"].append((s or "", f"{s} — {line}"))
        elif now - when(i["updated_at"]) <= timedelta(hours=hours):
            mine = t.own_comment(i["number"])
            if mine and now - when(mine[0]["updated_at"]) <= timedelta(hours=hours):
                if "duplicate" in have:
                    rows["duplicate"].append(("", f"{line} → {ref(mine[1].get('of'))}"))
                elif s:
                    rows["decided"].append((s, f"{s} · {t.priority_of(i) or '?'} — {line}"))
    since = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for i in t.closed_issues(since):
        if i["closed_at"] < since:
            continue
        mine = t.own_comment(i["number"])
        if mine and mine[1].get("kind") in ("duplicate", "info") and names_of(i) & {"duplicate", INFO}:
            why = (f"duplicate of {ref(mine[1]['of'])}" if mine[1]["kind"] == "duplicate"
                   else f"no answer in {STALE_DAYS} days")
            rows["closed"].append(("", f"{ref(i['number'])} {i['title']} — {why}"))
    q = queue(t)
    rows["left"] = [("", f"{ref(i['number'])} {i['title']}") for k in q for i in q[k]]
    heads = [("confirm", "To confirm"), ("doing", "Being fixed"), ("decided", f"Decided in the last {hours} hours"),
             ("duplicate", "Possible duplicates, still open"), ("closed", f"Closed in the last {hours} hours"),
             ("waiting", "Waiting for the reporter"), ("left", "Still in the queue")]
    out = [f"## {head} ({len(rows[k])})\n" + "\n".join(f"- {x}" for _, x in sorted(rows[k], key=lambda r: r[0]))
           for k, head in heads if rows[k]]
    return "\n\n".join(out) or "Nothing to triage."


def meta_of(root: Path) -> dict:
    path = root / ".workflow" / "meta.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name: str, number: bool = True):
        c = sub.add_parser(name)
        if number:
            c.add_argument("number", type=issue_id)
        c.add_argument("--repo", required=True)
        c.add_argument("--root", type=Path, default=Path("."), help="reads .workflow/meta.json when there")
        return c

    cmd("queue", False).add_argument("--limit", type=int, default=20)
    c = cmd("file", False)
    c.add_argument("--title", required=True)
    c.add_argument("--body-file", required=True)
    c.add_argument("--key", required=True, help="what found it, stable across runs: e2e/pay.spec.ts:card")
    c.add_argument("--security", action="store_true")
    c = cmd("apply")
    c.add_argument("--severity", required=True, choices=list(PRIORITY))
    c.add_argument("--priority", choices=list(PRIORITY.values()))
    c.add_argument("--evidence", required=True, choices=EVIDENCE)
    c.add_argument("--second", choices=list(PRIORITY), help="the severity a second agent gave without seeing yours")
    c.add_argument("--needs-person", metavar="QUESTION", help="what only a person can decide, whatever the severity")
    c.add_argument("--where", required=True, choices=("production", "unreleased"))
    c.add_argument("--text-file", required=True)
    c.add_argument("--user-said")
    cmd("info").add_argument("--text-file", required=True)
    c = cmd("duplicate")
    c.add_argument("--of", type=issue_id, required=True)
    c.add_argument("--text-file", required=True)
    c.add_argument("--second-agrees", action="store_true", help="a second agent, on its own, found the same cause")
    cmd("tidy", False)
    cmd("other").add_argument("--label", required=True)
    cmd("hold")
    c = cmd("confirm")
    who = c.add_mutually_exclusive_group(required=True)
    who.add_argument("--user-said")
    who.add_argument("--on-github", action="store_true")
    c.add_argument("--severity", choices=list(PRIORITY))
    c.add_argument("--priority", choices=list(PRIORITY.values()))
    cmd("ready", False).add_argument("--json", action="store_true")
    cmd("doing", False)
    cmd("move").add_argument("--to", required=True, choices=("todo", "in_progress", "in_review", "done"))
    cmd("report", False).add_argument("--hours", type=int, default=24)
    a = ap.parse_args(argv)

    try:
        t = tracker(a.repo, meta_of(a.root))
        if a.cmd == "queue":
            q = queue(t)
            total, left = sum(map(len, q.values())), a.limit
            for kind, issues in ((k, q[k]) for k in ("confirmed", "answered", "new")):
                for i in issues[:max(left, 0)]:
                    print(f"{kind}\t{ref(i['number'])}\t{i['created_at'][:10]}\t{i['author_association']}\t{i['title']}")
                left -= len(issues)
            print(f"{total} in the queue" + (f", {a.limit} shown" if total > a.limit else ""), file=sys.stderr)
        elif a.cmd == "report":
            print(report(t, a.hours))
        elif a.cmd == "doing":
            for i in doing(t):
                print(f"{ref(i['number'])}\t{i['title']}")
        elif a.cmd == "move":
            if type(t) is Tracker:
                raise Refused("on GitHub the board is labels: scrum/scripts/flow.py moves them")
            t.move(a.number, a.to)
            now = t.any_issue(a.number)["status"]
            print(f"{ref(a.number)} is now: {now['name'] if isinstance(now, dict) else now}")
        elif a.cmd == "ready":
            rows = ready(t)
            if a.json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            for x in [] if a.json else rows:
                print(f"{x['severity']} · {x['priority']}\t{ref(x['number'])}\t{x['where']}\t{x['title']}")
        elif a.cmd == "file":
            print(file(t, a.title, text_of(a.body_file), a.key, a.security))
        elif a.cmd == "apply":
            if a.needs_person is not None and (not a.needs_person.strip() or EMAIL.search(a.needs_person)):
                raise Refused("--needs-person is the question to answer, with no email address in it")
            print(apply(t, a.number, a.severity, a.evidence, a.where, text_of(a.text_file), a.priority,
                        said(a.user_said), a.needs_person, a.second))
        elif a.cmd == "info":
            print(info(t, a.number, text_of(a.text_file)))
        elif a.cmd == "duplicate":
            print(duplicate(t, a.number, a.of, text_of(a.text_file), a.second_agrees))
        elif a.cmd == "tidy":
            print("\n".join(f"{ref(n)} closed: no answer in {STALE_DAYS} days" for n in tidy(t)) or "nothing to close")
        elif a.cmd == "other":
            print(other(t, a.number, a.label))
        elif a.cmd == "hold":
            print(hold(t, a.number))
        else:
            print(confirm(t, a.number, a.severity, a.priority, a.on_github, said(a.user_said)))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, ValueError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
