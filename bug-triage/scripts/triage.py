#!/usr/bin/env python3
"""triage.py — the bug queue of a project, on GitHub, Jira or Linear, with the confirmation rule held by code.

    triage.py file    --repo O/N --title T --body-file B --key K --from "nightly test, e2e/pay.spec.ts"
                      (--shot "what it shows=a.png" --only-test-data | --no-picture "why there is none")
                                                         a tester, person or agent, reports a bug once per key
    triage.py queue   --repo O/N [--limit 20]            what still needs a decision, oldest first (reads only)
    triage.py queue   --repo O/N --mark                  the same, and each of them gets `triage: queued`: seen, not forgotten
    triage.py check   --repo O/N                         the end of a triage: open issues with no outcome; exit 3 when there are
    triage.py start   N --repo O/N                       the examination begins: `triage: in progress`, off by itself at the end
    triage.py stop    [N] --repo O/N                     it ends with no decision; without N, every one a run left behind
    triage.py apply   N --repo O/N --severity S3 --kind data [--area cart [--new-area]]
                      --evidence reproduced --where production --text-file F
                      [--priority P2] [--second S2] [--needs-person "what has to be decided"]
                      with git-flow, instead of --where, what each version did:
                      --published v1.2.0:broken --develop 1a2b3c4:works [--fixed-by <commit>]
                      fixed already and waiting for a version: --fixed-by <commit> --release 1.2.1 --tell "for the reporter"
    triage.py label   N --repo O/N --kind data [--area cart]   only the kind and the area, on a bug already decided or closed
    triage.py info    N --repo O/N --text-file F         ask the reporter for what is missing
    triage.py duplicate N --of M --repo O/N --text-file F [--second-agrees [--adds-file F]]
    triage.py tidy    --repo O/N                         close what nobody answered in 20 days
    triage.py other   N --repo O/N --label enhancement   not a bug: an existing label takes it out of the queue
                                        [--second-agrees --text-file F]: nothing to do at all, it is closed too
                                        [--judged]: also a bug already judged, when the fix finds no defect
                                        [--user-said "…"]: for what only the user closes
    triage.py answer  N --repo O/N --text-file F --source .workflow/PRD.md:41 [--user-said "…"]
                      or --source "#12" --quote "words of its acceptance criteria"
                                                         a question: answered with the line that says so, and closed
    triage.py answer  N --repo O/N --ask "the question, and what I would do"   nothing written says it: the user decides
    triage.py hold    N --repo O/N                       security: a person looks at it, nothing is said in public
    triage.py confirm N --repo O/N (--user-said "…" | --on-github) [--severity S2] [--priority P1]
    triage.py sources --repo O/N                         the documents where this project writes its rules, in order
    triage.py ready   --repo O/N [--json] [--urgent]     the agents' lane: what a fix can start on, by priority; only P0 and P1
    triage.py doing   --repo O/N                         taken by a fix and not finished
    triage.py blockers --repo O/N                        what stops a release (reads only): exit 3 when there is something, 4 when nothing
                                                         does but the private security reports could not be read: the user decides
    triage.py shipped N --repo O/N --commit C            its fix is in the published version: close it
    triage.py reopen  N --repo O/N --text-file F         its fix does not work: back to the fixing agents, same issue
    triage.py no-picture N --repo O/N --why "…"          GitHub: why a bug that can be seen, or its pull request, has no picture
    triage.py move    N --repo O/N --to in_review         Jira and Linear: the issue's step on the board, forward only
    triage.py visibility --repo O/N                      asked to GitHub now; exit 3 when the code is public, or nobody can tell
    triage.py report  --repo O/N [--hours 24]            the summary: to confirm first (reads only)
    triage.py reviewed --repo O/N --commit C --commits 5 --started "$(date +%s)" [--job test]   a night job finished, up to C
    triage.py unread --repo O/N --job security|test                         the commit it starts from: nothing printed, nothing to do
                                                         the nightly security review ran up to C: the report says it

Two lanes. The agents' lane is the rule, whatever the severity; S1 and S2 enter it only with the severity a second agent
gave on its own (`--second`), and the worse of the two stands. Only what a person must decide (`--needs-person`) waits:
the issue gets its severity and the label `triage: to confirm`, and its priority once they answer. With
BUG_TRIAGE_UNATTENDED=1 (a night run) `--user-said` is refused, because nobody is there to say anything. Nothing here
touches code; an issue is closed only as a duplicate a second agent agreed on, when nobody answered, or when its fix is
published. GitHub goes
through `gh api`, Jira and Linear through `trackers.py`; `meta.json#tracker.provider` says which. N is 12 or ABC-12.

A security hole of a public repository goes to `file --security`, which writes it in the owner's private repository
`security-reports` (another one: BUG_SECURITY_REPO). There it is `sec:12`, and every command above takes it; the lists name it
without its title, because where they end up may be public. Stdlib only.
"""
from __future__ import annotations

import argparse
import importlib.util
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
QUEUED = "triage: queued"  # seen, waits for its turn
BUSY = "triage: in progress"  # somebody is examining it
BUSY_FOR = timedelta(hours=2)  # with nothing new on the issue since: that run is dead
DOING = "fix: in progress"  # bug-fix took it
AGAIN = "fix: second try"
TESTING = "status: in testing"  # its fix is merged, and the tester has not tried it yet: the board's label (scrum/scripts/flow.py)
BOARD = ["status: in progress", "status: in review", TESTING]
PAUSED = "fix: paused"  # with `in progress`: asked to make room; alone: waiting for a place, with its branch
STEP_UP = 7  # days of waiting that move a bug one priority up in the lane
ASIDE = "triage: set aside"  # its text gives orders, or asks for something done to data: a person's yes first (guard.py)
PUBLISH = "fix: ready to publish"  # a security fix that waits, private, for the user's yes
# the first one that fits, in this order; what each means is in SKILL.md
KINDS = ("security", "data", "performance", "interface", "function")
TAG = re.compile(r"(kind|area)\s*(?:::?|/)\s*(.+)", re.I)
TEST = re.compile(r"(^|/)(tests?|__tests__|e2e|spec)/|[._-](test|spec)\.|(^|/)test_|\.results\.json$", re.I)
GUESS = re.compile(r"\bAssumed:|\bneeds a human:|<TBD", re.I)   # how dev-flow marks what nobody has decided
# where a project writes its rules, and what each document decides: references/rules.md
DOCUMENTS = (
    (r"\.workflow/PRD\.md", "what the product does: stories, acceptance criteria, non-goals, scope changes"),
    (r"\.workflow/founder/founder-playbook\.md", "what the founder locked (§18); the rest is in the PRD"),
    (r"(\.workflow/decisions|docs/adr)/.+\.md", "one decision each, with its reason"),
    (r"\.workflow/DESIGN\.md", "how it looks"),
    (r"docs/wireframes/(screen-inventory|page-argument)\.md", "which screens there are, for whom, in which states; what the public page says"),
    (r"docs/compliance/.+\.md", "personal data: what is kept, for how long, who receives it"),
    (r"docs/test-book/product\.md", "the expected results, from the requirements"),
    (r"docs/test-book/.+\.md", "the expected results of one sprint or release, as they were then"),
)
AREA = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")   # English, as every label name (contracts.md, golden rule 1)
COLORS = {"S1": "b60205", "S2": "d93f0b", "S3": "fbca04", "S4": "c5def5"}
EVIDENCE = ("reproduced", "logs", "code")
STALE_DAYS = 20
TWINS = 5  # how many numbers back a report opened at the same time can be
SAME_BUG_DAYS = 30  # closed longer ago than this, or before the last release: a new issue that cites it
KEY = re.compile(r"\A<!-- bug-report (\S+) -->")
MARK = re.compile(r"\A<!-- bug-triage (\{.*?\}) -->")
OURS = re.compile(r"\A<!-- dev-flow:(?:screenshots [0-9a-f]+|status \{.*?\}|later [\d-]+|no-picture) -->")  # app-verification/scripts/attach.py, scrum/scripts/flow.py, dev-flow/scripts/waiting.py
NO_PICTURE = "<!-- dev-flow:no-picture -->"
SHOTS = re.compile(r"\A<!-- dev-flow:screenshots [0-9a-f]+ -->")
# a picture somebody put there, by our script or by hand
PICTURE = re.compile(r"!\[[^\]]*\]\(\s*[^)\s]|<img\b[^>]*\bsrc=|https://github\.com/user-attachments/assets/", re.I)
ATTACH = Path(__file__).resolve().parents[2] / "app-verification" / "scripts" / "attach.py"
# an address that can be somebody's: the domains reserved for examples (RFC 2606) belong to nobody
EMAIL = re.compile(r"[\w.+-]+@(?!(?:[\w-]+\.)*(?:example\.(?:com|net|org)|[\w-]+\.(?:example|test|invalid))(?![\w-]|\.\w))"
                   r"[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)
TRIED = re.compile(r"([\w./+-]+):(broken|works)")
JOBS, OLD_JOBS = ".github/jobs.json", ".github/bug-jobs.json"   # what runs by itself here: dev-flow/scripts/jobs.py writes it
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
# who did the work: level:agent/model/effort, `unknown` for what the agent cannot tell, and the tokens when they are known
BY = re.compile(r"(light|standard|deep):([\w.-]+)/([\w.:/@#+\[\]=-]+)/([\w-]+)(?:,tokens=(\d+))?")
BY_FORM = "level:agent/model/effort, e.g. deep:codex/<model>/high, or deep:codex/unknown/unknown,tokens=48000 (dev-flow/references/levels.md)"


class Refused(Exception):
    """A rule said no; the message carries the way through."""


class NotAnIssue(Refused, argparse.ArgumentTypeError):
    pass


def gh_api(method: str, path: str, body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path]
    if body is not None:
        cmd += ["--input", "-"]
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {method} {path}: {r.stderr.strip() or r.stdout.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def statuses(get, repo: str, number: int, sha: str, unstable: bool = False) -> list[dict]:
    """The commit statuses, which older services write beside the checks. An agent's cloud session on a private repository may not read them: there GitHub's
    own verdict on the pull request counts, which includes them, and what was not read is said. Anything but a clean one is a no.
    `unstable`: the caller knows of a check that GitHub never started, which alone makes GitHub say so. A red status could then hide behind it: it is said."""
    try:
        return get(f"repos/{repo}/commits/{sha}/status?per_page=100")["statuses"]
    except RuntimeError as e:
        if "not accessible by integration" not in str(e):
            raise
    pr = get(f"repos/{repo}/pulls/{number}")
    state = pr.get("mergeable_state") or "unknown"
    if pr["head"]["sha"] == sha and (pr.get("draft") or state in ("clean", "has_hooks", *(["unstable"] if unstable else []))):   # nobody merges a draft: it is asked again when it is ready
        print(f"NOT READ: the commit statuses of {sha[:7]}, this access may not (HTTP 403). GitHub's own verdict on #{number}, which counts them: "
              f"{'a draft, not judged yet' if pr.get('draft') else state}."
              + (" The checks that never started explain it, and a red status would look the same: look at the page." if state == "unstable" else ""), file=sys.stderr)
        return []
    return [{"context": f"what this access may not read (commit statuses, HTTP 403; GitHub calls #{number} {state!r}, not clean: look at its page)", "state": "pending"}]


def short(e: Exception) -> str:
    """GitHub's answer in a few words: a cut in the middle of a message says nothing."""
    code = re.search(r"HTTP \d{3}", str(e))
    return code.group(0) if code else str(e).splitlines()[0][:80]


class Tracker:
    def __init__(self, repo: str, meta: dict | None = None, api=gh_api):
        self.repo, self.api = repo, api
        self.code = repo   # where the code is; the bugs may be elsewhere
        self.scrum = (meta or {}).get("scrum") or {}
        locales = ((meta or {}).get("stack") or {}).get("locales") or ["en"]   # issues are written in the first one
        self.italian = str(locales[0] if isinstance(locales, list) else locales).lower().startswith("it")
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

    def kind_label(self, k: str) -> str:
        return self._own([f"kind: {k}", f"kind:{k}", f"kind/{k}", f"kind::{k}"], f"kind: {k}")

    def areas(self) -> dict[str, str]:
        """The parts of the app this project names, and the label each one has: the fixed list of `meta.json#scrum.areas` where
        there is one, otherwise the labels already in use."""
        used, listed = areas_in(self.labels.values()), self.scrum.get("areas") or {}
        return {a: used.get(a, f"area: {a}") for a in listed} if listed else used

    def question_label(self) -> str:
        return self._own(["question", "type: question", "type::question", "kind/question"], "question")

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
            raise Refused(f"{ref(n)} is closed. Its fix does not work and no release had it: `reopen`. It "
                          "came back after a release: a new issue that cites it")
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

    def closed_duplicates(self) -> list:
        """Newest first."""
        return [i for i in self.pages("issues?state=closed&labels=duplicate") if "pull_request" not in i
                and "duplicate" in names_of(i)]

    def comments(self, n: int) -> list:
        """Not our own pictures, nor the comment that says where the issue stands: neither is an answer, or a change to what was reported."""
        return [c for c in self.pages(f"issues/{n}/comments")
                if not (OURS.match(c["body"] or "") and c.get("author_association") in TRUSTED)]

    def private(self) -> bool:
        return self.api("GET", f"repos/{self.repo}")["private"]

    def closes(self, body: str) -> list:
        """The issues a pull request's description closes."""
        return [int(x) for x in re.findall(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", body, re.I)]

    def own_comment(self, n: int, comments: list | None = None, kind: str | None = None) -> tuple[dict, dict] | None:
        """Our last comment (of that kind) and its state."""
        return next((x for x in reversed(self.own_comments(n, comments)) if kind in (None, x[1].get("kind"))), None)

    def own_comments(self, n: int, comments: list | None = None) -> list:
        """(comment, state), oldest first. Anyone can paste the marker: the author must be able to write."""
        out = []
        for c in self.comments(n) if comments is None else comments:
            m = MARK.match(c["body"] or "")
            if m and (c.get("author_association") in TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
                try:
                    out.append((c, json.loads(m.group(1))))
                except ValueError:
                    continue
        return out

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

    def reopen(self, n: int) -> None:
        self.api("PATCH", f"repos/{self.repo}/issues/{n}", {"state": "open", "state_reason": "reopened"})

    def move(self, n: int, step: str) -> None:
        """todo · in_progress · in_review · in_testing · done. GitHub has no columns: the labels say it, and done is closed. A pull
        request closes its issue by itself only on the default branch, so it is not left to that. `in_testing` is GitHub's only."""
        if step == "in_testing":
            self.add(n, [self.ensure(TESTING, "5319e7")])   # the label first: closed with it on, it still waits for the tester
            if self.any_issue(n)["state"] == "closed":
                self.reopen(n)
        if step == "done" and self.any_issue(n)["state"] == "open":
            self.close(n, "completed")

    def drop(self, n: int, issue: dict, names: list) -> None:
        from urllib.parse import quote
        gone = {x.lower() for x in names}
        for x in issue["labels"]:
            if x["name"].lower() in gone:
                self.api("DELETE", f"repos/{self.repo}/issues/{n}/labels/{quote(x['name'], safe='')}")


class Vault(Tracker):
    """The private repository that holds the security holes of the owner's public ones, seen from one project."""
    ID = "sec:"

    def __init__(self, code: str, api=None):
        api = api or gh_api
        owner = code.split("/")[0]
        repo = os.environ.get("BUG_SECURITY_REPO") or f"{owner}/security-reports"
        super().__init__(repo, api=lambda m, path, body=None: api(m, path.replace(f"issues/{self.ID}", "issues/"), body))
        self.code = code
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise Refused("security reports are not read here: the log of a public repository is public. Work on them from "
                          "a private session")
        try:
            private = self.private()
        except RuntimeError as e:
            raise Refused(f"no private place for security reports: {repo} does not exist, or this environment cannot reach it "
                          f"({short(e)}). The user creates it once for all their projects: https://github.com/new?owner="
                          f"{owner}&name={repo.split('/')[-1]}&visibility=private . Until then tell them that a report "
                          "waits, with no details in public") from e
        if private is not True:
            raise Refused(f"{repo} is PUBLIC: nothing is written there. Tell the user now: it must be private")

    def _mine(self, i: dict) -> bool:
        mark, own = (key_of(i) or "").lower(), self.code.lower()
        return "pull_request" not in i and (mark.startswith(own + "|") or self.code[:50].lower() in names_of(i))

    def _shape(self, i: dict) -> dict:
        n, body = i["number"], i.get("body") or ""
        return {**i, "number": n if isinstance(n, str) else f"{self.ID}{n}",
                "body": re.sub(r"\A(<!-- bug-report )[^|\s]+\|", r"\1", body)}

    def _ours(self, rows: list) -> list:
        return [self._shape(i) for i in rows if self._mine(i)]

    def open_issues(self) -> list:
        return self._ours(super().open_issues())

    def closed_issues(self, since: str) -> list:
        return self._ours(super().closed_issues(since))

    def closed_duplicates(self) -> list:
        return self._ours(super().closed_duplicates())

    def any_issue(self, n) -> dict:
        i = super().any_issue(n)
        if not self._mine(i):
            raise Refused(f"{n} belongs to another project")
        return self._shape(i)

    def create(self, title: str, key: str, body: str, bug: str) -> str:
        n = super().create(title, f"{self.code}|{key}", body, bug)
        self.add(n, [self.ensure(self.code[:50], "bfd4f2")])
        return f"{self.ID}{n}"

    def areas(self) -> dict[str, str]:
        """The labels here belong to every project of the owner: only the ones on this project's own issues count, and the
        names its public repository uses, written the way a new label is."""
        there = {a: f"area: {a}" for a in areas_in(Tracker(self.code, api=self.api).labels.values())}
        return {**there, **areas_in(x["name"] for i in self.open_issues() for x in i["labels"])}

    def link(self, n: str) -> str:
        return f"https://github.com/{self.repo}/issues/{n[len(self.ID):]}"


def is_private(n) -> bool:
    return isinstance(n, str) and n.startswith(Vault.ID)


def code_is_public(t: Tracker) -> bool:
    """Asked every time, right before something that must not be public is written: a private repository can be opened later.
    No answer counts as public."""
    try:
        return (t.api or gh_api)("GET", f"repos/{t.code}")["private"] is not True
    except (RuntimeError, KeyError, TypeError):
        return True


def exposed(t: Tracker) -> str:
    """Holes filed as normal issues while the repository was private, and readable by everyone now."""
    if type(t) is not Tracker or not code_is_public(t):
        return ""
    rows = []
    for i in t.open_issues():
        if tag_of(i, "kind") == "security":
            mine = t.own_comment(i["number"], kind="severity")
            if not mine or mine[1].get("where") != "unreleased":
                rows.append(f"- {ref(i['number'])}")
    return ("# The repository is PUBLIC and these security issues are open in it: tell the user now\n\n" + "\n".join(rows)
            + "\n\nreferences/security.md, what to do when a repository was opened\n\n") if rows else ""


def vault_of(t: Tracker) -> Vault | None:
    """None when the code is private: there a hole is a normal issue. Refused when there should be one and it is missing."""
    return Vault(t.code, t.api) if code_is_public(t) else None


def holder(repo: str, meta: dict, n) -> Tracker:
    """Where bug N is."""
    return Vault(repo) if is_private(n) else tracker(repo, meta)


def jobs_file(root: Path) -> Path:
    """The record of the automatic jobs. It had another name when they were only about bugs."""
    return root / OLD_JOBS if (root / OLD_JOBS).is_file() and not (root / JOBS).is_file() else root / JOBS


def unattended() -> bool:
    return os.environ.get("BUG_TRIAGE_UNATTENDED") == "1"


def titles_hidden() -> bool:
    """A title is written by a stranger. With nobody there it does not reach the agent that holds the tracker's token; on
    GitHub Actions these lists are read by people only."""
    return unattended() and os.environ.get("GITHUB_ACTIONS") != "true"


def name_of(t: Tracker, i: dict) -> str:
    """How a list names an issue: a private one by its number and link, never by its title."""
    if isinstance(t, Vault):
        return f"{i['number']} {t.link(i['number'])}"
    return ref(i["number"]) if titles_hidden() else f"{ref(i['number'])} {i['title']}"


def ref(n) -> str:
    """How people write it: #12 on GitHub, ABC-12 elsewhere."""
    return n if isinstance(n, str) else f"#{n}"


def issue_id(text: str):
    """argparse turns the refusal into its own message; elsewhere it is a rule like the others."""
    text = text.lstrip("#")
    if text.isdigit():
        return int(text)
    if re.fullmatch(r"sec:\d+", text):
        return text
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", text):
        return text.upper()
    raise NotAnIssue(f"{text!r} is not an issue: 12, ABC-12 or sec:12")


def age(n) -> int:
    return n if isinstance(n, int) else int(re.split(r"[-:]", n)[-1])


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


def tag(label: str) -> tuple[str, str] | None:
    """(kind | area, its name) of a label, however the repository spells it. `kind/bug` is not one of our kinds."""
    m = TAG.fullmatch(label)
    if not m:
        return None
    what, name = m.group(1).lower(), re.sub(r"\s+", "-", m.group(2).strip().lower())
    return (what, name) if what == "area" or name in KINDS else None


def areas_in(labels) -> dict[str, str]:
    return {t[1]: x for x in labels for t in [tag(x)] if t and t[0] == "area"}


def epics_as_areas(t, root: Path) -> list[str]:
    """`area:` labels that name an epic of tasks.md: a sprint's group of work, not a part of the app. Older versions of `scrum`
    made them. Where an `epic:` label exists the two are already apart, and an epic and an area may share a name."""
    path = root / ".workflow" / "tasks.md"
    if isinstance(t, Vault) or not path.exists() or any(re.match(r"epic\b", x, re.I) for x in t.labels):
        return []
    named = {tag("area: " + re.split(r" \(|·", re.sub(r"^Epic:\s*", "", h))[0].replace(",", "").strip())
             for h in re.findall(r"^## (?!Non-goals|Open questions)(\S.*)$", path.read_text(encoding="utf-8"), re.M)}
    return sorted(x for x in t.labels.values() if tag(x) in named)


def mixed(t, root: Path) -> str:
    found = epics_as_areas(t, root)
    return found and (f"{', '.join(found)}: here `area:` names the epics of the sprint, not the parts of the app. Rename them to "
                      "`epic: <English name>` first, the issues keep them (GitHub: `scrum`'s github_sync.py --rename-labels; "
                      "elsewhere in the tracker)") or ""


def tag_of(issue: dict, what: str) -> str | None:
    return next((t[1] for x in issue["labels"] for t in [tag(x["name"])] if t and t[0] == what), None)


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
    if unattended():
        raise Refused("--user-said in an unattended run: nobody is there to confirm. Leave it `to confirm`")
    if not words.strip():
        raise Refused("--user-said needs the person's own words")
    return words.strip()


def flow_of(root: Path) -> dict | None:
    """git-flow's branches when the project uses it, else None."""
    path = root / ".github" / "git-flow" / "config.json"
    if not path.exists():
        return None
    cfg = json.loads(path.read_text(encoding="utf-8"))
    return {"main": cfg.get("main", "main"), "develop": cfg.get("develop", "develop")}


def placed(where: str | None, published: str | None, develop: str | None, fixed_by: str | None, flow: dict | None,
           release: str | None = None, tell: str | None = None) -> dict:
    """Where the bug is. With git-flow it is not an opinion: it follows from what the two versions did."""
    coming = {}
    if release or tell:
        if not (release and tell and tell.strip() and fixed_by) or where == "unreleased" or EMAIL.search(tell):
            raise Refused("a bug users have, whose fix is merged and not out yet, takes three things: --fixed-by <commit>, "
                          "--release <the version it comes with>, --tell \"<what to say to the reporter once it is out>\"")
        if not re.fullmatch(r"v?\d+(\.\d+)+[\w.+-]*", release):
            raise Refused(f"{release!r} is not a version")
        coming = {"release": release, "tell": tell.strip(), "fixed_in": fixed_by, "fixed_by": fixed_by}
    if not flow:
        if coming and where and re.fullmatch(r"[0-9a-f]{7,40}", fixed_by):
            return {"where": where, **coming}
        if published or develop or fixed_by:
            raise Refused("--published, --develop and --fixed-by are for a project with .github/git-flow/config.json: "
                          "here there is one line, use --where")
        if not where:
            raise Refused("--where is missing: production, or unreleased when no user has it yet")
        return {"where": where}
    if where or not (published and develop):
        raise Refused("with git-flow a bug is tried on both versions, and --where follows from them: "
                      "--published v1.2.0:broken|works (`none` before the first release) and --develop <commit>:broken|works")
    old, new = TRIED.fullmatch(published), TRIED.fullmatch(develop)
    if not (old or published == "none") or not new:
        raise Refused("--published is v1.2.0:broken, v1.2.0:works or none; --develop is <commit>:broken or <commit>:works")
    for sha in filter(None, (new.group(1), fixed_by)):
        if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
            raise Refused(f"{sha!r} is not a commit: a branch name moves, write the commit you tried")
    there, here = bool(old) and old.group(2) == "broken", new.group(2) == "broken"
    if not there and not here:
        raise Refused("it works on both versions, so it is not reproduced: ask the reporter (`info`)")
    if coming and not there:
        raise Refused("--release is for a bug the published version has")
    if fixed_by and here and not coming:
        raise Refused("--fixed-by with --develop broken: that commit did not fix it")
    out = {"where": "production" if there else "unreleased", "published": published, "develop": develop}
    if not here:   # broken for users, already right in develop
        out["fixed_in"] = fixed_by or new.group(1)
        out["fixed_by"] = fixed_by
    return {**out, **coming}


def contains(t: Tracker, branch: str, commit: str) -> bool:
    """Is that commit in the branch? The code is on GitHub whatever the tracker."""
    from urllib.parse import quote
    got = (t.api or gh_api)("GET", f"repos/{t.code}/compare/{commit}...{quote(branch, safe='')}")
    return got["status"] in ("ahead", "identical")


# --- the commands ---------------------------------------------------------------------------------------------
def queue(t: Tracker) -> dict:
    """new · answered (the reporter replied) · confirmed (a person removed `to confirm` on GitHub) · question (to answer)."""
    out: dict = {"new": [], "answered": [], "confirmed": [], "question": []}
    for i in t.open_issues():
        have = names_of(i) - {BUSY, QUEUED}   # neither is a decision
        if have & {CONFIRM, ASIDE, TESTING, "duplicate"}:
            continue
        if INFO in have:
            comments = t.comments(i["number"])
            mine = t.own_comment(i["number"], comments)
            if not mine or comments[-1]["id"] != mine[0]["id"] or i.get("state_reason") == "reopened":
                out["answered"].append(i)
        elif t.severity_of(i):
            if not t.priority_of(i) and t.own_comment(i["number"]):
                out["confirmed"].append(i)
        elif is_question(t, i):
            out["confirmed" if t.own_comment(i["number"], kind="question") else "question"].append(i)
        elif is_new(t, i):
            out["new"].append(i)
    return out


def is_new(t: Tracker, i: dict) -> bool:
    """A bug nobody judged, or something nobody planned, typed or labelled."""
    have, kind = names_of(i) - {BUSY, QUEUED}, ((i.get("type") or {}).get("name") or "").lower()
    return t.bug_label().lower() in have or kind == "bug" or not (have or kind or i.get("milestone"))


def mark(t: Tracker) -> int:
    """`triage: queued` on what waits for its turn, and off what no longer does."""
    waits = {i["number"] for issues in queue(t).values() for i in issues if BUSY not in names_of(i)}
    for i in t.open_issues():
        if i["number"] in waits and QUEUED not in names_of(i):
            t.add(i["number"], [t.ensure(QUEUED, "ededed")])
        elif i["number"] not in waits:
            t.drop(i["number"], i, [QUEUED])
    return len(waits)


def no_outcome(t: Tracker) -> list:
    """(issue, what is missing) for every open issue the triage has not finished with. At the end there is none."""
    waits = {i["number"]: kind for kind, issues in queue(t).items() for i in issues}
    out = []
    for i in t.open_issues():
        have, n = names_of(i), i["number"]
        if BUSY in have:
            why = "still being examined"
        elif n in waits:
            why = {"new": "never judged", "answered": "the reporter answered", "question": "a question nobody answered",
                   "confirmed": "a person answered: `confirm --on-github`, or `answer`"}[waits[n]]
        elif have & {CONFIRM, ASIDE, INFO}:
            continue   # it waits for a person, and says so
        elif "duplicate" in have:
            why = "perhaps a duplicate: a second agent has to say it"
        elif t.severity_of(i) and not t.own_comment(n, kind="severity"):
            why = f"a severity put by hand, and no fix starts on it: `confirm {n} --user-said`, or take it off and triage it"
        elif t.severity_of(i) and not tag_of(i, "kind"):
            why = f"no kind: `label {n} --kind …`"
        elif no_picture(t, i):
            why = f"it can be seen, and there is no picture of it: `attach.py {n} …`, or `no-picture {n} --why …`"
        else:
            continue   # decided, or not a bug: work that somebody planned
        out.append((i, why))
    return out


def is_question(t: Tracker, i: dict) -> bool:
    have = names_of(i)
    return t.question_label().lower() in have and t.bug_label().lower() not in have and not t.severity_of(i)


def documents(root: Path) -> list:
    """The ones this project has, in the order they are asked: (path, what it decides)."""
    r = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True)
    left, out = r.stdout.splitlines(), []
    for pattern, decides in DOCUMENTS:
        mine = [x for x in left if re.fullmatch(pattern, x)]
        left = [x for x in left if x not in mine]
        # the last decision and the last sprint first: 0010 after 0009, sprint-10 after sprint-9
        out += [(x, decides) for x in sorted(mine, key=lambda x: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", x)],
                                             reverse=True)]
    return out


def cited(source: str, root: Path, t: Tracker | None = None, quote: str | None = None) -> str:
    """The line an answer rests on, read here and not retyped: from a file git already has, or from another issue. On public
    code a rule nobody outside may read is `private`: the answer says that it follows a rule, not which."""
    if source == "private":
        v = vault_of(t)
        if not v:
            raise Refused("the code is private, so nothing is hidden from who reads the issue: cite the PRD")
        path = f"rules/{t.code.split('/')[1]}.md"
        try:
            v.api("GET", f"repos/{v.repo}/contents/{path}")
        except RuntimeError as e:
            raise Refused(f"no {path} in {v.repo}: the rule is not written there ({str(e)[-60:]})") from e
        return ""
    if quote is not None:
        i = t.any_issue(issue_id(source))
        if type(t) is Tracker and i.get("author_association") not in TRUSTED:
            raise Refused(f"{source} was written by somebody outside the project: it decides nothing")
        flat = lambda s: re.sub(r"\s+", " ", s).strip()  # noqa: E731
        if len(flat(quote)) < 10 or flat(quote) not in flat(i.get("body") or ""):
            raise Refused(f"{source} does not say that: --quote is a sentence of its description, word for word")
        if EMAIL.search(quote):
            raise Refused("--quote holds an email address")
        return flat(quote)
    m = re.fullmatch(r"([^:]+):(\d+)", source)
    if not m:
        raise Refused("--source is file:line, the line that answers, or an issue with --quote")
    if TEST.search(m.group(1)):
        raise Refused(f"{m.group(1)} is a test: it says what the app does today, not what it should. Nothing else says it: --ask")
    r = subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", "--", m.group(1)], capture_output=True)
    if r.returncode:
        raise Refused(f"{m.group(1)} is not a file of this repository: only what is written there can answer")
    lines = (root / m.group(1)).read_text(encoding="utf-8").splitlines()
    quote = lines[int(m.group(2)) - 1].strip() if 0 < int(m.group(2)) <= len(lines) else ""
    if not quote:
        raise Refused(f"{source} is empty")
    if EMAIL.search(quote):
        raise Refused(f"{source} holds an email address")
    if GUESS.search(quote):
        raise Refused(f"{source} is a guess nobody has confirmed: --ask, and once they answer write their words in its place")
    return quote


def answer(t: Tracker, n, text: str | None, source: str | None, root: Path, ask: str | None = None,
           words: str | None = None, quote: str | None = None) -> str:
    i = t.issue(n)
    if t.severity_of(i):
        raise Refused(f"{ref(n)} is a triaged bug: its question is `confirm`")
    asked = t.own_comment(n, kind="question")
    off = [INFO, BUSY, QUEUED, t.bug_label()]
    if ask is not None:
        if not ask.strip() or EMAIL.search(ask):
            raise Refused("--ask is one line, the question and what you would do, with no email address in it")
        if CONFIRM in names_of(i):
            raise Refused(f"{ref(n)} was asked already: it waits for the user")
        t.say(n, {"kind": "question", "decide": ask}, f"**?** {ask}")
        t.add(n, [t.ensure(t.question_label(), "d876e3"), t.ensure(CONFIRM, "d93f0b")])
        t.drop(n, i, off)
        return f"{ref(n)} waits for the user: {ask}"
    if not (text and source):
        raise Refused("--text-file and --source file:line, or --ask when nothing written answers it")
    if words is None and CONFIRM in names_of(i):
        raise Refused(f"{ref(n)} waits for the user's answer")
    if words is None and not asked and i.get("state_reason") == "reopened":
        raise Refused(f"{ref(n)} was reopened: the last answer was not enough. --ask")
    if quote is not None and issue_id(source) == n:
        raise Refused("a question does not answer itself")
    line = cited(source, root, t, quote)
    where = source if quote is not None else f"`{source}`"   # an issue stays a link
    t.say(n, {"kind": "answer", "source": source}, f"{text}\n\n> {line}\n\n{where}" if line else text)
    t.add(n, [t.ensure(t.question_label(), "d876e3")])
    t.drop(n, i, [*off, CONFIRM])
    t.move(n, "done")
    return f"{ref(n)} answered from {source}, and closed"


def busy(i: dict, now: datetime | None = None) -> bool:
    return BUSY in names_of(i) and (now or datetime.now(timezone.utc)) - when(i["updated_at"]) < BUSY_FOR


def start(t: Tracker, n, now: datetime | None = None) -> str:
    """Whoever looks at the issue sees that it is being examined, and a second run leaves it alone."""
    i = t.issue(n)
    if busy(i, now):
        raise Refused(f"another run is examining {ref(n)}: take the next one. If you know that run is dead: `stop {n}`, then start")
    if t.severity_of(i) and t.priority_of(i) and CONFIRM not in names_of(i):
        raise Refused(f"{ref(n)} is already triaged")
    t.drop(n, i, [BUSY, QUEUED])   # BUSY left by a dead run: off and on again, so that the two hours start now
    t.add(n, [t.ensure(BUSY, "fef2c0")])
    return f"{ref(n)} is being examined"


def stop(t: Tracker, n=None, dead_only: bool = False, now: datetime | None = None) -> list:
    out = []
    for i in [t.any_issue(n)] if n else t.open_issues():
        if BUSY in names_of(i) and not (dead_only and busy(i, now)):
            t.drop(i["number"], i, [BUSY])
            if i["state"] == "open" and is_new(t, i) and not (
                    t.severity_of(i) or names_of(i) & {CONFIRM, ASIDE, INFO, "duplicate"}):
                t.add(i["number"], [t.ensure(QUEUED, "ededed")])
            out.append(i["number"])
    return out


def tags(t: Tracker, i: dict, kind: str | None, area: str | None, new_area: bool, users_have_it: bool) -> tuple[list, list]:
    """The labels to add and the ones they replace. An issue has one kind and at most one area."""
    add, old = [], []
    if kind == "security" and users_have_it and not isinstance(t, Vault) and code_is_public(t):
        raise Refused(f"a hole users have, and the code is public: the label would tell everyone. `hold {i['number']}`, then "
                      f"`file --security --key issue-{i['number']}` (references/security.md)")
    if area:
        area, known = re.sub(r"\s+", "-", area.strip().lower()), t.areas()
        if area not in known and (not AREA.fullmatch(area) or len(area) > 30):
            raise Refused(f"{area!r} is not an area: one or two English words for that part of the app")
        if area not in known and t.scrum.get("areas"):
            listed = "; ".join(f"{a} ({what})" for a, what in t.scrum["areas"].items())
            raise Refused(f"no area {area!r} in meta.json#scrum.areas, which is the whole list: {listed}. None fits: leave --area out, "
                          "and propose the new one in a pull request that adds it there")
        if area not in known and not new_area:
            raise Refused(f"no area {area!r} here. Take one of these when it fits: {', '.join(sorted(known)) or '(none yet)'}. "
                          "Only when none does: --new-area")
    for what, name in (("kind", kind), ("area", area)):
        if name:
            label = t.kind_label(name) if what == "kind" else known.get(name, f"area: {name}")
            add.append(t.ensure(label, "1d76db" if what == "kind" else "bfdadc"))
            old += [x["name"] for x in i["labels"] if (tag(x["name"]) or ("",))[0] == what and x["name"].lower() != add[-1].lower()]
    return add, old


def label(t: Tracker, n, kind: str | None, area: str | None, new_area: bool = False) -> str:
    if not (kind or area):
        raise Refused("--kind or --area")
    i = t.any_issue(n)
    mine = t.own_comment(n, kind="severity")
    unreleased = bool(mine) and mine[1].get("where") == "unreleased"
    add, old = tags(t, i, kind, area, new_area, i["state"] == "open" and not unreleased)
    if not mine and kind and kind != "security" and is_hole(i) and i["state"] == "open" and not t.severity_of(i):
        raise Refused(f"{ref(n)} was reported as a security hole and nobody has judged it: `apply` first")
    if mine and kind and kind != "security" and is_hole(i) and not mine[1].get("hole"):   # taken off by one agent, it is still remembered
        t.say(n, {**mine[1], "hole": True}, mine[0]["body"].split("\n", 1)[1])
    t.add(n, add)
    t.drop(n, i, old)
    return f"{ref(n)} {', '.join(add)}"


def apply(t: Tracker, n: int, severity: str, evidence: str, where: str | dict, text: str, priority: str | None = None,
          user_said: str | None = None, needs_person: str | None = None, second: str | None = None,
          kind: str | None = None, area: str | None = None, new_area: bool = False,
          second_priority: str | None = None, first: str | None = None, by: str | None = None,
          second_by: str | None = None) -> str:
    place = where if isinstance(where, dict) else {"where": where}
    i = t.issue(n)
    have = t.severity_of(i)
    if have and have != severity and not user_said:
        raise Refused(f"{ref(n)} already has {have}: a person changes it with `confirm {n} --severity {severity}`")
    if have and have == severity and t.priority_of(i):
        t.drop(n, i, [BUSY, QUEUED])
        return f"{ref(n)} already triaged: {have} · {t.priority_of(i)}"
    if have and not user_said and (CONFIRM in names_of(i) or t.own_comment(n)):
        raise Refused(f"{ref(n)} is {have} already: it is waiting for a person, or confirmed (`confirm {n} --on-github`)")
    if severity in SERIOUS and not (second or needs_person or user_said):
        raise Refused(f"{severity} needs a second agent: one that has not seen your answer reads {ref(n)} and gives "
                      "its own severity; pass it with --second")
    if first and not (second and first > severity):
        raise Refused("--first is the severity you gave before the second agent's stood: with --second, and milder than --severity")
    if second and second < severity:  # "S1" < "S2": a smaller number is worse
        raise Refused(f"the second agent says {second}: the worse of the two stands, so --severity {second}")
    if second_priority and second_priority < (priority or PRIORITY[severity]) and not user_said:
        raise Refused(f"the second agent says {second_priority}: the more urgent of the two stands, so --priority {second_priority}")
    lower = lambda p: severity in SERIOUS and p and p > PRIORITY[severity]  # noqa: E731  "P2" > "P1": a bigger number is later
    if lower(priority) and not (user_said or needs_person):
        if not second_priority:
            raise Refused(f"{severity} is {PRIORITY[severity]}, and {priority} makes a serious bug wait: the second agent gives its own "
                          "priority too; pass it with --second-priority")
    add, old = tags(t, i, kind, area, new_area, place["where"] == "production")
    p = priority or PRIORITY[severity]
    waits = bool(needs_person) and not user_said
    t.ensure(t.severity_label(severity), COLORS[severity])
    t.ensure(t.bug_label(), "d73a4a")
    line = " · ".join([f"**{severity} · {p}**", place["where"], *(tag(x)[1] for x in add)]) + (f" · `{CONFIRM}`" if waits else "")
    if place.get("develop"):
        sign = lambda x: x.replace(":broken", " ✗").replace(":works", " ✓")  # noqa: E731
        line += f"\n\n{sign(place['published'])} · develop {sign(place['develop'])}" + (
            f" ({place['fixed_by']})" if place.get("fixed_by") else "")
    if place.get("release"):
        (t.api or gh_api)("GET", f"repos/{t.code}/commits/{place['fixed_by']}")   # a wrong one would wait for ever
        line += f"\n\n✓ {place['fixed_by']} → {place['release']}"
    before = t.own_comment(n, kind="severity")
    hole = is_hole(i) or kind == "security" or bool(before and before[1].get("hole"))
    state = {"kind": "severity", "severity": severity, "priority": p, "evidence": evidence, **place,
             "decide": needs_person if waits else None, "second": second, **({"first": first} if first else {}),
             **({"hole": True} if hole else {})}
    t.say(n, *signed(state, f"{line}\n\n" + (f"**?** {needs_person}\n\n" if state["decide"] else "") + text, by=by,
                     second_by=second_by))
    add += [t.bug_label(), t.severity_label(severity)]
    add.append(t.ensure(CONFIRM, "d93f0b") if waits else t.ensure(t.priority_label(p), "d93f0b"))
    t.add(n, add)
    t.drop(n, i, [INFO, BUSY, QUEUED, t.question_label(), *old] + ([] if waits else [CONFIRM]))
    if have and have != severity:
        t.drop(n, i, [t.severity_label(have)])
    # what that review finds is filed as audit/…: it must not start another one
    look = hole and not (key_of(i) or "").startswith("audit/")
    return f"{ref(n)} {severity} · {p}" + (" — proposed, waits for a person" if waits else "") + (
        "\nnow the light review of `app-security`, once, on the files this hole goes through" if look else "")


def answered(state: dict, words: str | None) -> list:
    """Every question with its answer: a second one must not take the place of the first. No words: they took what was proposed."""
    before = state.get("answers") or ([{"asked": None, "said": state["answer"]}] if state.get("answer") else [])
    return [*before, {"asked": state.get("decide"), "said": words}]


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
        t.say(n, {**state, "kind": "severity", "severity": s, "priority": p, "answer": words, "answers": answered(state, words)},
              f"{before}\n\n**→** {words}")
    elif on_github and state.get("decide"):
        t.say(n, {**state, "answers": answered(state, None)}, mine[0]["body"].split("\n", 1)[1])
    t.ensure(t.severity_label(s), COLORS[s])
    t.add(n, [t.bug_label(), t.severity_label(s), t.ensure(t.priority_label(p), "d93f0b")])
    old = [t.severity_label(x) for x in PRIORITY if x != s] + [t.priority_label(x) for x in PRIORITY.values() if x != p]
    t.drop(n, i, old + [CONFIRM, BUSY, QUEUED])
    return f"{ref(n)} {s} · {p} — confirmed"


def info(t: Tracker, n: int, text: str, outside: bool = False) -> str:
    """`outside`: the reporter does not read this tracker, so somebody has to carry the question to them."""
    i = t.issue(n)
    if t.severity_of(i):
        raise Refused(f"{ref(n)} already has a severity")
    t.say(n, {"kind": "info", **({"outside": True} if outside else {})}, text)
    t.add(n, [t.ensure(INFO, "d4c5f9")])
    t.drop(n, i, [BUSY, QUEUED])
    return f"{ref(n)} waits for the reporter" + (": the report asks the user to carry the question" if outside else "")


def by(text: str) -> str:
    """The value of --by. Read back by `compare`, so a form nobody can read is refused here."""
    if not BY.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r} is not {BY_FORM}")
    return text


def signed(state: dict, text: str, **who: str | None) -> tuple[dict, str]:
    """The comment with who did the work, for the machine and for people. Nothing is added when nobody said it."""
    who = {k: v for k, v in who.items() if v}
    words = {"by": "", "second_by": "second agent "}
    return {**state, **who}, text + (f"\n\n_{' · '.join(words[k] + v for k, v in who.items())}_" if who else "")


def duplicate(t: Tracker, n: int, of: int, text: str, second_agrees: bool = False, adds: str | None = None,
              by: str | None = None, second_by: str | None = None) -> str:
    if n == of:
        raise Refused("an issue is not a duplicate of itself")
    i = t.issue(n)
    if t.any_issue(of)["state"] != "open":
        raise Refused(f"{ref(of)} is not an open issue. Its fix is merged and not out yet: `apply` with --fixed-by, --release "
                      "and --tell. It came back: triage it, and cite the old one")
    t.say(n, *signed({"kind": "duplicate", "of": of}, f"{ref(of)}\n\n{text}", by=by, second_by=second_by))
    t.add(n, [t.ensure("duplicate", "cfd3d7")])
    t.drop(n, i, [INFO, BUSY, QUEUED])
    if not second_agrees:
        return (f"{ref(n)} marked as a duplicate of {ref(of)}, still open"
                + (". What it adds goes there when it closes: pass --adds-file again with --second-agrees" if adds else ""))
    if adds:   # whoever fixes reads the original only
        t.comment(of, f"{ref(n)} → {ref(of)}\n\n{adds}")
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
        if mine and mine[1].get("outside"):
            continue   # silence here says nothing: they were never asked on this page
        if (mine and comments[-1]["id"] == mine[0]["id"]
                and now - when(mine[0]["created_at"]) > timedelta(days=STALE_DAYS)):
            t.close(i["number"], "not_planned")
            closed.append(i["number"])
    return closed


def shipped(t: Tracker, n: int, commit: str, main: str) -> str:
    """Closed once the fix is in the published version, never on somebody's word."""
    i = t.issue(n)
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise Refused(f"{commit!r} is not a commit")
    if not contains(t, main, commit):
        raise Refused(f"{commit} is not in {main}: the fix is not published yet")
    t.move(n, "done")
    t.drop(n, i, [DOING, PAUSED, PUBLISH, CONFIRM])
    return f"{ref(n)} closed: {commit} is in {main}"


def waits_for_release(state: dict, severity: str) -> bool:
    """Broken for users and fixed: in a version that is about to go out, or in develop and not serious enough for a hotfix.
    Nobody fixes it again."""
    return bool(state.get("release")) or bool(state.get("fixed_in")) and severity not in SERIOUS


def is_out(t: Tracker, release: str, commit: str) -> str | None:
    """The published version that has the commit: the one promised, or the latest if that one was skipped."""
    api, tags = t.api or gh_api, [release, release[1:] if release[0] == "v" else f"v{release}"]
    try:
        tags.append(api("GET", f"repos/{t.code}/releases/latest")["tag_name"])
    except RuntimeError as e:
        if "404" not in str(e):
            raise
    for x in tags:
        try:
            if contains(t, x, commit):
                return x
        except RuntimeError as e:   # no such tag yet
            if "404" not in str(e):
                raise
    return None


def sweep(t: Tracker, main: str | None) -> list:
    """Close what was only waiting for the release, now that the release is out."""
    out = []
    for i in t.open_issues():
        s = t.severity_of(i)
        if not s or names_of(i) & {CONFIRM, INFO, "duplicate"}:
            continue
        mine = t.own_comment(i["number"], kind="severity")
        if mine and mine[1].get("fixed_in"):
            try:
                if mine[1].get("release"):
                    if tag_ := is_out(t, mine[1]["release"], mine[1]["fixed_in"]):
                        t.say(i["number"], {"kind": "shipped", "release": tag_}, mine[1]["tell"])
                        out.append(shipped(t, i["number"], mine[1]["fixed_in"], tag_))
                elif main and contains(t, main, mine[1]["fixed_in"]):
                    out.append(shipped(t, i["number"], mine[1]["fixed_in"], main))
            except RuntimeError as e:   # one commit GitHub no longer knows must not stop the night's triage
                out.append(f"{ref(i['number'])} left open, could not tell whether its fix is published: {e}")
    return out


def blockers(t: Tracker) -> list:
    """What stops a release: a serious bug the new version would still have, and every bug nobody has judged."""
    out = []
    for i in t.open_issues():
        have, s, line = names_of(i), t.severity_of(i), name_of(t, i)
        if "duplicate" in have or is_question(t, i):
            continue
        if have & {CONFIRM, ASIDE}:
            out.append(f"{s or 'no severity'} — {line} — waits for the user")
        elif INFO in have:
            out.append(f"no severity — {line} — waits for the reporter")
        elif s in SERIOUS:
            mine = t.own_comment(i["number"], kind="severity")
            state = mine[1] if mine else {}
            if state.get("fixed_in"):
                continue   # the release carries the fix; the hotfix is for whoever cannot wait for it
            first = " — in production: hotfix and back-merge first" if state.get("where") == "production" else ""
            out.append(f"{s} — {line}{first}" + (" — merged, the tester has not tried it yet" if TESTING in have else " — being fixed" if DOING in have else ""))
    q = queue(t)
    return out + [f"not triaged — {name_of(t, i)}" for k in ("new", "answered") for i in q[k]]


def is_hole(i: dict) -> bool:
    return any(tag(x) == ("kind", "security") or x == "security" for x in names_of(i))


def users_word(t: Tracker, i: dict, have: str | None) -> str | None:
    """Why a bug, or a report nobody has judged (no `have`), is not for agents to close as nothing. None: two of them may."""
    mine = t.own_comment(i["number"], kind="severity")
    state = mine[1] if mine else {}
    if isinstance(t, Vault) or PUBLISH in names_of(i) or is_hole(i) or state.get("hole"):
        return "a security report"
    if not have:
        return None
    if have in SERIOUS:
        return have
    return "a bug the user has decided on" if CONFIRM in names_of(i) or any(state.get(k) for k in ("decide", "answer", "answers")) else None


def other(t: Tracker, n: int, label: str, nothing: str | None = None, judged: bool = False, user_said: str | None = None) -> str:
    """`nothing`: why there is nothing to do at all, once two agents have found so. Then the issue is closed: open, it would wait for nobody.
    `judged`: it has a severity, and whoever went to fix it found no defect. What `users_word` names closes only with the user's words."""
    i = t.issue(n)
    if label.lower() not in t.labels:
        raise Refused(f"no label {label!r} here; the repository has: {', '.join(sorted(t.labels.values()))}")
    if label.lower() == t.bug_label().lower() or label.lower() in (CONFIRM, INFO):
        raise Refused(f"{label!r} would keep it in the triage")
    if nothing:
        if re.search(r"(^|[\s:/])(enhancement|feature( request)?|idea|richiesta)$", label.lower()):
            raise Refused(f"a request is not nothing: without --second-agrees it stays open as {label!r}, for whoever decides what to build")
        have = t.severity_of(i)
        if names_of(i) & ({ASIDE} if judged and user_said else {CONFIRM, ASIDE}) or label.lower() == t.question_label().lower():
            raise Refused(f"{ref(n)} waits for a person or is a question: it does not close as nothing")
        if (have or DOING in names_of(i)) and not (judged and have):
            raise Refused(f"{ref(n)} was judged or is being fixed: this way closes only a report nobody judged. A fix that found no defect: --judged")
        if judged and not have:
            raise Refused(f"{ref(n)} was never judged: without --judged")
        why = None if user_said else users_word(t, i, have)
        if why:
            raise Refused(f"{ref(n)} is {why}: only the user closes it as nothing, with --user-said. Nobody there: "
                          + ("`fix.py drop --ask`" if have else "leave it in the queue, or `apply --needs-person`"))
        mine = t.own_comment(n, kind="severity") if judged else None
        if mine and waits_for_release(mine[1], have):
            raise Refused(f"{ref(n)} is fixed and waits for its release: users still have it, and `tidy` or `shipped` closes it then")
        t.close(n, "not_planned")   # first: refused by the tracker, the issue has to stay in the queue as it is
        t.say(n, {"kind": "nothing", "label": label}, nothing + (f"\n\n**→** {user_said}" if user_said else ""))
        t.add(n, [t.labels[label.lower()], t.labels.get(t.bug_label().lower()) or t.ensure(t.bug_label(), "d73a4a")])   # reopened, it is new again
        t.drop(n, i, [BUSY, QUEUED, INFO] + ([DOING, PAUSED, AGAIN, PUBLISH, CONFIRM, *map(t.severity_label, PRIORITY),
                                                    *map(t.priority_label, PRIORITY.values())] if judged else []))
        left = names_of(i) & {DOING, PAUSED, PUBLISH}
        return f"{ref(n)} closed: {label}" + (". A fix had begun: tell who has it, and close its pull request and branch" if left else "")
    t.add(n, [t.labels[label.lower()]])
    t.drop(n, i, [t.bug_label(), BUSY, QUEUED, INFO])   # with it the issue would stay in the queue, and stop a release as never triaged
    typed = ((i.get("type") or {}).get("name") or "").lower() == "bug"
    todo = ". Now `answer` it" if label.lower() == t.question_label().lower() else ""
    return f"{ref(n)} is not a bug: {label}{todo}" + (". Its type is still Bug: change it, or it stays in the queue" if typed else "")


def hold(t: Tracker, n: int) -> str:
    i = t.issue(n)
    t.add(n, [t.ensure(CONFIRM, "d93f0b")])
    t.drop(n, i, [BUSY, QUEUED])
    return f"{ref(n)} waits for a person; now `file --security --key issue-{n}`: the details go there, never on this issue"


def key_of(issue: dict) -> str | None:
    m = KEY.match(issue.get("body") or "")
    return m.group(1) if m else None


def original(t: Tracker, key: str) -> dict | None:
    """The issue that a report with this key was closed as a duplicate of; an open one first. Without it, a check that
    fails every night would open its duplicate again every night, until the original is fixed."""
    last = None
    for i in t.closed_duplicates():
        if key_of(i) != key:
            continue
        seen = set()
        while i["state"] != "open" and i["number"] not in seen and "duplicate" in names_of(i):
            seen.add(i["number"])
            mine = t.own_comment(i["number"], kind="duplicate")
            if not mine:
                break
            i = t.any_issue(mine[1]["of"])
        if i["state"] == "open":
            return i
        if "duplicate" not in names_of(i):
            last = last or i
    return last


def released_at(t: Tracker) -> datetime | None:
    try:
        return when((t.api or gh_api)("GET", f"repos/{t.code}/releases/latest")["published_at"])
    except RuntimeError as e:
        if "404" not in str(e):
            raise
        return None


def came_back(t: Tracker, i: dict, now: datetime | None = None) -> str | None:
    """Why a failure seen now is not this closed bug any more. None: it is, and its fix did not work."""
    if i.get("state_reason") in ("not_planned", "duplicate") or "duplicate" in names_of(i):
        return "it was not closed by a fix"
    if not t.severity_of(i) or not t.own_comment(i["number"], kind="severity"):
        return "it was never triaged"
    closed, out = when(i["closed_at"]), released_at(t)
    if out and out > closed:
        return "a release came out after it was closed"
    if (now or datetime.now(timezone.utc)) - closed > timedelta(days=SAME_BUG_DAYS):
        return f"it was closed more than {SAME_BUG_DAYS} days ago"
    return None


def reopen(t: Tracker, n, text: str, now: datetime | None = None, **trace) -> str:
    """The fix is merged and the bug is still there. The first time it goes back to the agents that fix, with the severity it
    had. The second time to the triage: two fixes that did not work mean that nobody has understood it. `trace` is
    what the tester measured (qa-testing/scripts/rounds.py)."""
    i = t.any_issue(n)
    testing = i["state"] == "open" and TESTING in names_of(i)   # merged, and never closed
    if i["state"] == "open" and not testing:
        raise Refused(f"{ref(n)} is open already")
    if testing and not t.own_comment(n, kind="severity"):
        raise Refused(f"{ref(n)} was never triaged")
    if why := None if testing else came_back(t, i, now):
        raise Refused(f"{ref(n)} stays closed: {why}. `file` a new issue that cites it")
    c, state = t.own_comment(n, kind="severity")
    again = any(s.get("kind") == "reopened" for _, s in t.own_comments(n))
    # what said that develop has the fix is no longer true, and would keep the bug out of the lane and of `blockers`
    kept = {k: v for k, v in state.items() if k not in ("develop", "fixed_in", "fixed_by", "release", "tell")}
    t.say(n, kept, c["body"].split("\n", 1)[1])
    t.say(n, {**trace, "kind": "reopened"}, text)
    judged = [t.severity_label(s) for s in PRIORITY] + [t.priority_label(p) for p in PRIORITY.values()]
    t.drop(n, i, [DOING, PAUSED, PUBLISH, CONFIRM, *BOARD] + (judged if again else []))
    if not testing:
        t.reopen(n)
    return f"{ref(n)} reopened, " + ("the second fix that does not work: back to the triage" if again else
                                     "back to the agents that fix")


def picture_of(t: Tracker, i: dict) -> str | None:
    """'shown' · 'excused', somebody wrote why there is none · None. For an issue and for a pull request. The pictures that a
    program puts in its comments (a badge, a logo) show nothing of the bug."""
    ours = lambda c: c.get("author_association") in TRUSTED or (c.get("user") or {}).get("type") == "Bot"  # noqa: E731
    said = t.pages(f"issues/{i['number']}/comments")
    texts = [i.get("body") or "", *(c["body"] or "" for c in said if (c.get("user") or {}).get("type") != "Bot")]
    if any(SHOTS.match(c["body"] or "") and ours(c) for c in said) or any(
            PICTURE.search(re.sub(r"<!--.*?-->", "", x, flags=re.S)) for x in texts):
        return "shown"
    return "excused" if NO_PICTURE in texts[0] or any((c["body"] or "").startswith(NO_PICTURE) and ours(c) for c in said) else None


def no_picture(t: Tracker, i: dict) -> bool:
    """A bug that can be seen (`kind: interface`), with no picture and no reason. GitHub only: elsewhere the file goes through the
    tracker's own tool, and nothing here can see it. Never asked for a hole."""
    return type(t) is Tracker and tag_of(i, "kind") == "interface" and not is_hole(i) and not picture_of(t, i)


def how_to_show(t: Tracker, n) -> str:
    return (f"`python3 {ATTACH} {n} --repo {t.repo} --only-test-data --shot \"what it shows=<file>\"` (app-verification, §Show it), or, when it "
            f"cannot be made, `python3 {Path(__file__).resolve()} no-picture {n} --repo {t.repo} --why \"…\"`")


def reason(t: Tracker, why: str) -> str:
    """The marker and the line that says why there is no picture."""
    said = " ".join(why.split())
    if not 8 <= len(said) <= 200 or EMAIL.search(said) or "<!--" in said or "-->" in said:
        raise Refused("the reason why there is no picture is one short line, 8 to 200 characters, with no email address: \"nothing to see: "
                      "the total is wrong in the database\", \"the page does not open here, no access to the preview\"")
    return f"{NO_PICTURE}\n**{'Nessuna immagine' if t.italian else 'No picture'}:** {said}"


def excuse(t: Tracker, n, why: str) -> str:
    if type(t) is not Tracker:
        raise Refused("on GitHub only: elsewhere write it in the issue's text")
    text, i = reason(t, why), t.api("GET", f"repos/{t.repo}/issues/{n}")   # a pull request too
    if have := picture_of(t, i):
        return f"{ref(n)} " + ("has a picture already" if have == "shown" else "says already why there is none")
    t.comment(n, text)
    return f"{ref(n)} says why there is no picture"


class Shots:
    """The pictures of a report: read before the issue exists, so that a wrong path loses nothing, and put on it afterwards."""

    def __init__(self, args: list, only_test_data: bool, root: Path):
        if not ATTACH.is_file():
            raise Refused("the `app-verification` skill, which puts pictures on GitHub, is not installed next to this one. NOT FILED YET: "
                          "--no-picture \"…\", and say in words what it shows")
        spec = importlib.util.spec_from_file_location("attach", ATTACH)
        self.tool, self.root = importlib.util.module_from_spec(spec), root
        spec.loader.exec_module(self.tool)
        if not only_test_data:
            raise Refused("look at each picture first: no real person's data, key or token in it. Then add --only-test-data. NOT FILED YET")
        if len(args) > self.tool.MAX_SHOTS:
            raise Refused(f"{self.tool.MAX_SHOTS} pictures at most: the ones that show it. NOT FILED YET")
        try:
            self.shots = [self.tool.read_shot(x) for x in args]
        except self.tool.Refused as e:
            raise Refused(f"{e}. NOT FILED YET") from e

    def put(self, t: Tracker, n) -> str:
        """The issue is there by now: whatever happens here, the report is not lost."""
        try:
            return f"\npicture: {self.tool.attach(n, t.repo, self.shots, '', self.root)}"
        except self.tool.Unable as e:
            excuse(t, n, "non si è potuta caricare da questo ambiente" if t.italian else "it could not be uploaded from this environment")
            return f"\nNO PICTURE on it, and the issue says so: {e}"
        except self.tool.Refused as e:
            return f"\nNO PICTURE on it yet: {e}. Then {how_to_show(t, n)}"


def nobody_retries() -> bool:
    """A script or a run with nobody there: a refusal could be the end of the report."""
    return unattended() or "true" in (os.environ.get("CI"), os.environ.get("GITHUB_ACTIONS"))


def origin_line(t: Tracker, origin: str) -> str:
    """The first line a reader sees: which way the issue came in. For people: no step of the triage rests on it.
    Who can write it again is asked to. With nobody there the bug matters more than the line: it goes in, and says it is missing."""
    said, wrong = " ".join(origin.split()), None
    if len(said) < 3:
        wrong = ("--from is missing: where this bug comes from, in the project's language, in a few words: \"nightly test, "
                 "e2e/pay.spec.ts\", \"found while working on #177\", \"a customer, on the published site\". Never a name")
    elif EMAIL.search(said):
        wrong = "--from holds an email address: say what they are (a customer, the staff), never who"
    elif len(said) > 200:
        wrong = "--from is one short line, 200 characters at most: the rest goes in the body"
    if wrong and not nobody_retries():
        raise Refused(f"{wrong}. NOT FILED YET: run the same command again with it, or the report is lost. Not known: say that")
    if wrong:
        said = said[:199] + "…" if len(said) > 200 and not EMAIL.search(said) else "non indicata" if t.italian else "not said"
    return f"**{'Da dove arriva' if t.italian else 'Where it comes from'}:** {said}"


def file(t: Tracker, title: str, body: str, key: str, security: bool = False, published: str | None = None,
         origin: str | None = None, shots: Shots | None = None, why: str | None = None, ask: bool = False) -> str:
    """One open issue per key, whoever finds the bug and however often. The issue enters the queue; no severity here.
    `ask`: a new one wants its picture, or `why` there is none. Our own scripts, which file what a test said, have neither."""
    if security and shots:
        raise Refused("never a picture of a security hole: say it in words. NOT FILED YET")
    if shots and type(t) is not Tracker:
        raise Refused("--shot is for GitHub: here file it first, then attach the picture with the tracker's own tool. NOT FILED YET")
    show = lambda n: shots.put(t, n) if shots else ""  # noqa: E731
    if published and not (published == "none" or TRIED.fullmatch(published)):
        raise Refused("--published is v1.2.0:broken, v1.2.0:works or none")
    if not re.fullmatch(r"[\w./:#@-]{3,200}", key):
        fits = re.sub(r"[^\w./:#@-]+", "-", key.strip()).strip("-")[:200]
        raise Refused("--key is 3-200 letters, digits or ./:#@_- , no spaces: the failing check's own name, the same at every run"
                      + (f". This one fits: --key {fits}" if len(fits) > 2 else ""))
    if EMAIL.search(title):
        raise Refused("the title holds an email address")
    project = t   # the vault does not know the project's language
    if security and (published is None or published.endswith(":broken")):   # nobody can use a hole no user has
        t = vault_of(t) or t
    i = next((i for i in t.open_issues() if key_of(i) == key), None) or original(t, key)
    live = key.startswith("live/")   # it tries the published version: a closed bug may be fixed and not there yet
    if not i and not live:
        since = (datetime.now(timezone.utc) - timedelta(days=SAME_BUG_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        i = next((i for i in t.closed_issues(since) if key_of(i) == key and "duplicate" not in names_of(i)), None)
    if i and i.get("state") == "closed":
        if not live and not came_back(t, i):
            return reopen(t, i["number"], body) + show(i["number"])
        body, i = f"{body}\n\n{ref(i['number'])}", None
    if i and TESTING in names_of(i) and not live and t.own_comment(i["number"], kind="severity"):
        return reopen(t, i["number"], body) + show(i["number"])   # merged, and seen again
    if i:
        if INFO in names_of(i):  # nobody else answers for a test agent: seeing it again is the answer
            t.comment(i["number"], body)
            return f"{ref(i['number'])} was waiting for information: seen again, back in the queue" + show(i["number"])
        # a check that fails every night must not add a picture every night
        return f"{ref(i['number'])} already open for {key}" + (show(i["number"]) if shots and not picture_of(t, i) else "")
    top = "" if origin is None else origin_line(project, origin) + "\n\n"   # asked only here: a bug seen again finds its issue without it
    if ask and not (shots or why or security or nobody_retries()) and type(t) is Tracker:
        raise Refused("a picture is missing. The bug can be seen (a page, a message, an image, a document): --shot \"what it shows=<file>\" "
                      "--only-test-data, and next to it how it should be, when that exists. Nothing to see, or it cannot be made: --no-picture "
                      "\"<why>\". NOT FILED YET: run the same command again with one of the two")
    if why:
        body = f"{body}\n\n{reason(project, why)}"
    bug = t.ensure(t.bug_label(), "d73a4a")
    n = t.create(title, key, top + body, bug)
    if first := twin(t, n, key):
        duplicate(t, n, first, f"`{key}`", second_agrees=True)
        return f"{ref(first)} already open for {key}: {ref(n)}, opened in the same moment, is closed as its duplicate"
    t.add(n, [t.ensure(QUEUED, "ededed")] + ([t.ensure(t.kind_label("security"), "1d76db")] if security else []))   # who judges it may forget to say so
    return f"{ref(n)} created" + show(n)


def twin(t: Tracker, n, key: str) -> int | None:
    """The same report opened by another run a moment before. GitHub's list shows a new issue some seconds late, reading it by its
    number does not: so the numbers just before this one are read one by one. The lower one stays."""
    if type(t) is not Tracker:
        return None
    for x in range(max(1, n - TWINS), n):
        try:
            i = t.issue(x)
        except (Refused, RuntimeError):   # a pull request, a closed one, a number that is not there
            continue
        if key_of(i) == key:
            return x
    return None


def ready(t: Tracker) -> list:
    """The agents' lane: decided here, or confirmed by a person. What still waits for a person is in `report`."""
    out = []
    for i in t.open_issues():
        s = t.severity_of(i)
        have = names_of(i)
        if not s or have & {CONFIRM, INFO, DOING, ASIDE, TESTING, "duplicate"}:
            continue
        ours = t.own_comments(i["number"])
        last = {state.get("kind"): (c, state) for c, state in ours}
        mine = last.get("severity")
        if not mine or waits_for_release(mine[1], s):
            continue
        stopped = last["paused"][1] if PAUSED in have and "paused" in last else None
        out.append({"number": i["number"], "title": "a security report, private" if isinstance(t, Vault) else i["title"],
                    **({"private": True, "link": t.link(i["number"])} if isinstance(t, Vault) else {}), "severity": s,
                    "priority": t.priority_of(i) or mine[1]["priority"],
                    **({} if mine[1].get("digest") else {"unread": True}),   # not read apart: `fix.py claim` refuses it with the user away
                    "evidence": mine[1].get("evidence"), "where": mine[1].get("where"),
                    "fixed_in_develop": bool(mine[1].get("fixed_in")), "fixed_by": mine[1].get("fixed_by"),
                    "answer": mine[1].get("answer"), "kind": tag_of(i, "kind"),
                    "area": None if isinstance(t, Vault) else tag_of(i, "area"), "since": mine[0].get("created_at"),
                    **({"paused": True, "branch": stopped["branch"], "files": stopped["files"]} if stopped else {})})
    return in_order(out)


def in_order(rows: list, now: datetime | None = None) -> list:
    """The priority decides, the severity breaks a tie, then the older bug. A bug that waits goes up one step a week, as far as
    just behind the P1s: otherwise a P3 could wait for ever."""
    now = now or datetime.now(timezone.utc)

    def place(x: dict) -> tuple:
        p = int(x["priority"][1])
        weeks = (now - when(x["since"])).days // STEP_UP if x.get("since") else 0
        return min(p, max(1, p - weeks)), p, x["severity"], age(x["number"])
    return sorted(rows, key=place)


def doing(t: Tracker) -> list:
    """Taken by a fix and not finished: a run that died leaves them here."""
    return [i for i in t.open_issues() if DOING in names_of(i)]


def report(t: Tracker, hours: int = 24, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    rows: dict = {k: [] for k in ("confirm", "doing", "testing", "decided", "idle", "paused", "release", "duplicate", "closed", "waiting", "left")}
    ago = lambda stamp: lasted(now - when(stamp))  # noqa: E731
    for i in t.open_issues():
        have, line = names_of(i), name_of(t, i)
        s = t.severity_of(i)
        if ASIDE in have:
            rows["confirm"].append(("S0", f"set aside, its text gives orders or asks for something done to data: read it, the "
                                    f"answer to give is on the issue — {line} ({ago(i['updated_at'])})"))
        elif PUBLISH in have:
            rows["confirm"].append((s or "S0", f"{s} — {line} — the fix is ready and nobody has seen it: publish it?"
                                    f" ({ago(i['updated_at'])})"))
        elif CONFIRM in have:
            asked = is_question(t, i)
            mine = t.own_comment(i["number"], kind="question" if asked else "severity")
            p = mine[1].get("priority") if mine else None
            since = f" ({ago((mine[0] if mine else i)['updated_at'])})"
            ask = "" if not (mine and mine[1].get("decide")) or isinstance(t, Vault) else (
                " — the question is on the issue" if titles_hidden() else f" — {mine[1]['decide']}")
            rows["confirm"].append((s or ("S9" if asked else "S0"), f"{s} · {p or PRIORITY[s]} — {line}{ask}{since}" if s
                                    else f"a question — {line}{ask}{since}" if asked
                                    else f"waits for a person — {line}{since}" if os.environ.get("GITHUB_ACTIONS") == "true"   # that page is public
                                    else f"no severity on the issue: a security report, look among the private ones — {line}{since}"))
        elif INFO in have:
            mine = t.own_comment(i["number"], kind="info")
            since = f" ({ago((mine[0] if mine else i)['updated_at'])})"
            if mine and mine[1].get("outside"):
                rows["confirm"].append(("S8", f"a question to carry to who reported it, who does not read this page — {line}{since}"))
            else:
                rows["waiting"].append(("", line + since))
        elif TESTING in have:
            rows["testing"].append((s or "", f"{s + ' — ' if s else ''}{line} ({ago(i['updated_at'])})"))
        elif DOING in have:
            quiet = now - when(i["updated_at"]) > timedelta(days=1)
            line += " — asked to pause for a more urgent one" if PAUSED in have else ""
            rows["doing"].append((s or "", f"{s} — {line} ({ago(i['updated_at'])}"
                                  + (": the run on it may have stopped, the next one takes it over)" if quiet else ")")))
        elif PAUSED in have:
            mine = t.own_comment(i["number"], kind="paused")
            rows["paused"].append((s or "", f"{s} · {t.priority_of(i)} — {line} ({ago((mine[0] if mine else i)['updated_at'])})"))
        elif mine := t.own_comment(i["number"]):
            since = f" ({ago(mine[0]['updated_at'])})"
            if "duplicate" in have:
                rows["duplicate"].append(("", f"{line} → {ref(mine[1].get('of'))}{since}"))
            elif s and t.priority_of(i):
                state = (t.own_comment(i["number"], kind="severity") or mine)[1]
                kind = ("release" if waits_for_release(state, s) else
                        "decided" if now - when(mine[0]["updated_at"]) <= timedelta(hours=hours) else "idle")
                comes = f" — in {state['release']}" if state.get("release") else ""
                rows[kind].append((s, f"{s} · {t.priority_of(i)} — {line}{comes}{since}"))
    since = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    month = (now - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    closed = [i for i in t.closed_issues(month) if i["closed_at"] >= month]
    for i in closed:
        if i["closed_at"] < since:
            continue
        mine = t.own_comment(i["number"])
        if mine and mine[1].get("kind") in ("duplicate", "info") and names_of(i) & {"duplicate", INFO}:
            why = (f"duplicate of {ref(mine[1]['of'])}" if mine[1]["kind"] == "duplicate"
                   else f"no answer in {STALE_DAYS} days")
            rows["closed"].append(("", f"{name_of(t, i)} — {why}"))
        elif mine and mine[1].get("kind") == "answer":
            rows["closed"].append(("", f"{name_of(t, i)} — answered from {mine[1]['source']}"))
        elif mine and mine[1].get("kind") == "nothing":
            rows["closed"].append(("", f"{name_of(t, i)} — nothing to fix, two agents agree"))
    q = queue(t)
    left = [i for k in q for i in q[k]]
    rows["busy"] = [("", f"{name_of(t, i)} ({ago(i['updated_at'])})") for i in left if busy(i, now)]
    for i in left:
        why = (" — the user has answered: write it in the PRD, then `answer`" if i in q["confirmed"] and is_question(t, i)
               else " — a question to answer" if i in q["question"] else "")
        if not busy(i, now):
            rows["left"].append(("", name_of(t, i) + why + (" — a run began it and stopped" if BUSY in names_of(i) else "")
                                 + f" ({ago(i['created_at'] if i in q['new'] else i['updated_at'])})"))
    rows["map"] = [] if isinstance(t, Vault) else clusters([i for i in t.open_issues() + closed if t.severity_of(i) or tag_of(i, "kind")])   # planned work has an area too
    # every issue that waits, for whom, and for how long: what nobody moves has to be seen
    heads = [("confirm", "To confirm: waits for you"), ("busy", "Being examined"), ("doing", "Being fixed"), ("testing", "Merged: waits for the tester"),
             ("paused", "Paused: goes on when a fix ends"), ("decided", f"Decided in the last {hours} hours"),
             ("idle", "Decided earlier: waits for an agent to fix it"), ("release", "Fixed already: waits for the release"),
             ("duplicate", "Possible duplicates: wait for a second agent"), ("closed", f"Closed in the last {hours} hours"),
             ("waiting", "Waits for the reporter"), ("left", "Still in the queue: waits for the triage"), ("map", "Where the bugs are, open and closed in the last 30 days")]
    out = [f"## {head}" + (f" ({len(rows[k])})" if k != "map" else "") + "\n" + "\n".join(f"- {x}" for _, x in sorted(rows[k], key=lambda r: r[0]))
           for k, head in heads if rows[k]]
    return "\n\n".join(out) or "Nothing to triage."


def lasted(d: timedelta) -> str:
    hours = int(d.total_seconds() // 3600)
    return "less than an hour" if hours < 1 else f"{hours} h" if hours < 48 else f"{hours // 24} days"


def clusters(issues: list) -> list:
    from collections import Counter
    out = []
    for what in ("kind", "area"):
        n = Counter(filter(None, (tag_of(i, what) for i in issues if "duplicate" not in names_of(i))))
        if n:
            out.append(("", f"{what}: " + " · ".join(f"{k} {v}" for k, v in sorted(n.items(), key=lambda x: (-x[1], x[0])))))
    return out


def private_report(t: Tracker, hours: int = 24, now: datetime | None = None) -> str:
    """What goes above the report: the security holes, or why they could not be read. Never silence."""
    try:
        v = vault_of(t)
        got = report(v, hours, now) if v else ""
    except (Refused, RuntimeError) as e:
        return f"# Security\n\nNOT CHECKED: {e}\n\n"
    return f"# Security, private\n\n{got}\n\n# Bugs\n\n" if got not in ("", "Nothing to triage.") else ""


def compare(t: Tracker, days: int = 30, now: datetime | None = None) -> str:
    """What each level, agent and model did, and how it went, from the records on the issues and on the fixes' pull requests.
    It counts; whether one is better is for who reads the numbers, and a handful of bugs says nothing."""
    from collections import Counter, defaultdict
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows: dict = defaultdict(Counter)

    def add(work: str, who: str | None, **went: bool) -> tuple:
        m = BY.fullmatch(who or "")
        at = (work, *(m.groups()[:4] if m else ("not recorded", "", "", "")))
        rows[at]["n"] += 1
        rows[at].update({k: 1 for k, v in went.items() if v})
        if m and m.group(5):
            rows[at].update(tokens=int(m.group(5)), told=1)
        return at

    for i in t.open_issues() + t.closed_issues(since):
        fixer = None
        for c, s in t.own_comments(i["number"]):
            kind = s.get("kind")
            if kind == "reopened" and fixer:
                rows[fixer]["reopened"] += 1
                fixer = None
            if c["created_at"] < since:
                continue
            if kind in ("severity", "duplicate"):
                worse = s.get("first") not in (None, s.get("severity"))
                add("triage", s.get("by"), corrected=worse)
                if s.get("second") or s.get("second_by"):
                    add("second opinion", s.get("second_by"), corrections=worse)
            elif kind == "claim":
                fixer = add("fix", s.get("by"))
    for m in readings(t, since):
        add("reading of a fix", m.get("by"), refused=m.get("verdict") == "no")
    words = {"corrected": "made worse by the second agent", "corrections": "found worse than the first", "reopened": "reopened",
             "refused": "sent back"}
    out = []
    for (work, level, agent, model, effort), n in sorted(rows.items()):
        went = [f"{n[k]} {w}" for k, w in words.items() if n[k]]
        cost = [f"{n['tokens'] // n['told']} tokens each ({n['told']} of {n['n']} said it)"] if n["told"] else []
        out.append(f"{work}\t{level}\t{'/'.join(x for x in (agent, model, effort) if x) or '-'}\t{n['n']}\t{', '.join(went + cost) or '-'}")
    return f"work\tlevel\twho\tdone\thow it went, last {days} days\n" + "\n".join(out) if out else "nothing recorded yet"


FIXED = re.compile(r"\A<!-- bug-fix (\{.*?\}) -->")


def readings(t: Tracker, since: str) -> list:
    """The verdicts on the fixes' pull requests, always on GitHub whatever the tracker is."""
    api, out = t.api if type(t) is Tracker and t.api else gh_api, []
    for p in api("GET", f"repos/{t.code}/pulls?state=all&sort=updated&direction=desc&per_page=100"):
        if p["updated_at"] < since or not p["head"]["ref"].startswith(("fix/", "hotfix/")):
            continue
        for c in api("GET", f"repos/{t.code}/issues/{p['number']}/comments?per_page=100"):
            m = FIXED.match(c["body"] or "")
            if m and (c.get("author_association") in TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
                mark = json.loads(m.group(1))
                if mark.get("kind") == "review" and c["created_at"] >= since:
                    out.append(mark)
    return out


REVIEW = "night-security"
TRACES = {"security": REVIEW, "test": "night-test"}   # the status each night job leaves on the last commit it finished with
FAR = 60   # merges looked at, back from today, for the last trace
# what an agent decides after reading an issue. With nobody there guard.py carries it out, on that issue only
DECIDES = ("apply", "label", "info", "duplicate", "other", "answer", "hold", "confirm")


def reviewed(t: Tracker, commit: str, commits: int, started: int, now: datetime | None = None, job: str = "security") -> str:
    """A trace that the review ran, or the night test and how long it took, as a status on the last commit it read. Never what it found: on public
    code everyone sees it, and the findings are issues already."""
    now = now or datetime.now(timezone.utc)
    seconds = int(now.timestamp()) - started
    if not 0 <= seconds < 86400:
        raise Refused("--started is the second the review began, from `date +%s` run then")
    api = t.api or gh_api
    sha = api("GET", f"repos/{t.code}/commits/{commit}")["sha"]
    said = f"{commits} commits read in {max(1, round(seconds / 60))} min"
    api("POST", f"repos/{t.code}/statuses/{sha}", {"state": "success", "context": TRACES[job], "description": said})
    return f"recorded on {sha[:9]}: {said}"


def starts_from(t: Tracker, root: Path, job: str) -> tuple[str, str]:
    """(the commit this job starts from, in words). What landed after the last commit it finished with, so the day of a run that broke off
    is read by the next one. An empty commit: nothing is new."""
    def git(*args: str) -> str:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"git {args[0]}: {r.stderr.strip()[:300]}")
        return r.stdout.strip()
    if git("rev-parse", "--is-shallow-repository") == "true":
        raise Refused("this clone is shallow: fetch the whole history first")
    line, api = git("rev-list", "--first-parent", "HEAD").split(), t.api or gh_api
    for k, sha in enumerate(line[:FAR + 1]):
        if any(s["context"] == TRACES[job] and s["state"] == "success" for s in api("GET", f"repos/{t.code}/commits/{sha}/statuses?per_page=100")):
            return (sha, f"{k} merges or commits since the last time it finished, on {sha[:9]}") if k else ("", "nothing landed since the last time it finished")
    base = git("rev-list", "-1", "--first-parent", "--before=24 hours ago", "HEAD") or line[-1]
    if base == line[0]:
        return "", "nothing landed in the last 24 hours, and it never finished before"
    return base, f"no trace that it ever finished, in the last {min(FAR + 1, len(line))}: only the last 24 hours. Say it in the report"


def review_lines(t: Tracker, root: Path, hours: int = 24, now: datetime | None = None) -> str:
    """The first lines of the report when the project has that job: when it last ran and how long it took, or that it left
    no trace, which nobody would notice otherwise."""
    path = jobs_file(root)
    try:
        if "security" not in json.loads(path.read_text(encoding="utf-8")).get("jobs", []):
            return ""
    except (OSError, ValueError, AttributeError):
        return ""
    now, seen = now or datetime.now(timezone.utc), []
    api = t.api or gh_api
    try:
        for c in api("GET", f"repos/{t.code}/commits?per_page=50"):
            seen += [(s["created_at"], c["sha"][:9], s["description"]) for s in
                     api("GET", f"repos/{t.code}/commits/{c['sha']}/statuses?per_page=100") if s["context"] == REVIEW]
            if len(seen) > 1:
                break
    except RuntimeError as e:
        return f"Security review: NOT CHECKED, {e}\n\n"
    seen.sort(reverse=True)
    if not seen or now - when(seen[0][0]) > timedelta(hours=hours):
        last = f" The last one: {seen[0][0]}, {seen[0][2]}." if seen else ""
        return f"Security review: no trace of one in the last {hours} hours. Nothing landed, or it did not run.{last}\n\n"
    before = f" (the time before: {seen[1][2]})" if len(seen) > 1 else ""
    return f"Security review: {seen[0][2]}, up to {seen[0][1]}{before}. What it found is among the issues.\n\n"


def unsigned(a: argparse.Namespace) -> str:
    """The work is done and stays; the note is for the next one."""
    return "" if a.by else f"\nnot recorded who did it: next time --by {BY_FORM}"


def has_tester(root: Path) -> bool:
    """`qa-testing` installed next to this skill, and a test book in the project: then what is merged waits for its trial (scrum/scripts/flow.py)."""
    return (Path(__file__).resolve().parents[2] / "qa-testing" / "SKILL.md").is_file() and (root / "docs" / "test-book").is_dir()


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

    c = cmd("queue", False)
    c.add_argument("--limit", type=int, default=20)
    c.add_argument("--mark", action="store_true", help="put `triage: queued` on them")
    cmd("check", False)
    c = cmd("file", False)
    c.add_argument("--title", required=True)
    c.add_argument("--body-file", required=True)
    c.add_argument("--key", required=True, help="what found it, stable across runs: e2e/pay.spec.ts:card")
    c.add_argument("--from", dest="origin", help="where it comes from, for whoever reads the issue: 'found while working on #177'. Never a name")
    c.add_argument("--shot", action="append", metavar="WHAT=PATH", help="GitHub: a picture of what is wrong; again for how it should be")
    c.add_argument("--only-test-data", action="store_true", help="with --shot: you looked, and no real person's data, key or token is in it")
    c.add_argument("--no-picture", metavar="WHY", help="nothing to see, or it cannot be made")
    c.add_argument("--security", action="store_true", help="a hole: on public code it goes to the private repository")
    c.add_argument("--published", metavar="TAG:works|none", help="with --security: no user has it, so it is a normal issue")
    cmd("start")
    c = cmd("stop", False)
    c.add_argument("number", type=issue_id, nargs="?")
    for c in (cmd("label"), cmd("apply")):
        c.add_argument("--kind", choices=KINDS, required=c.prog.endswith("apply"))
        c.add_argument("--area", help="the part of the app; an area the project already has")
        c.add_argument("--new-area", action="store_true", help="none of those fits")
    c.add_argument("--severity", required=True, choices=list(PRIORITY))
    c.add_argument("--priority", choices=list(PRIORITY.values()))
    c.add_argument("--evidence", required=True, choices=EVIDENCE)
    c.add_argument("--second", choices=list(PRIORITY), help="the severity a second agent gave without seeing yours")
    c.add_argument("--second-priority", choices=list(PRIORITY.values()), help="the priority it gave: needed to lower an S1 or S2")
    c.add_argument("--first", choices=list(PRIORITY), help="the severity you gave, when the second agent's was worse and stands")
    c.add_argument("--needs-person", metavar="QUESTION", help="what only a person can decide, whatever the severity")
    c.add_argument("--where", choices=("production", "unreleased"), help="without git-flow")
    c.add_argument("--published", metavar="TAG:broken|works", help="git-flow: the last release, or `none`")
    c.add_argument("--develop", metavar="COMMIT:broken|works", help="git-flow: the integration branch today")
    c.add_argument("--fixed-by", metavar="COMMIT", help="the commit on develop that already fixed it")
    c.add_argument("--release", metavar="VERSION", help="the fix is merged and comes with this version: nobody fixes it again")
    c.add_argument("--tell", metavar="WORDS", help="with --release: what the reporter reads once it is out")
    c.add_argument("--text-file", required=True)
    c.add_argument("--user-said")
    c = cmd("info")
    c.add_argument("--text-file", required=True)
    c.add_argument("--outside", action="store_true", help="the reporter does not read this tracker: the user carries the question")
    c = cmd("duplicate")
    c.add_argument("--of", type=issue_id, required=True)
    c.add_argument("--text-file", required=True)
    c.add_argument("--second-agrees", action="store_true", help="a second agent, on its own, found the same cause")
    c.add_argument("--adds-file", help="what this report has and the original lacks: another way in, a version, a step")
    for name in ("apply", "duplicate"):
        sub.choices[name].add_argument("--by", type=by, metavar="LEVEL:AGENT/MODEL/EFFORT", help="who triaged it: " + BY_FORM)
        sub.choices[name].add_argument("--second-by", type=by, metavar="LEVEL:AGENT/MODEL/EFFORT", help="who gave the second opinion")
    cmd("compare", False).add_argument("--days", type=int, default=30)
    cmd("tidy", False)
    c = cmd("other")
    c.add_argument("--label", required=True)
    c.add_argument("--second-agrees", action="store_true", help="there is nothing to do, and a second agent, on its own, says so too: close it")
    c.add_argument("--text-file", help="with --second-agrees: why there is nothing to do")
    c.add_argument("--judged", action="store_true", help="with --second-agrees: it has a severity, and who went to fix it found no defect")
    c.add_argument("--user-said", help="with --second-agrees: the user's words, for S1, S2, a security hole and a bug they decided on")
    cmd("hold")
    c = cmd("answer")
    c.add_argument("--text-file")
    c.add_argument("--source", metavar="FILE:LINE", help="the line that answers, quoted; or an issue, with --quote; on public "
                   "code `private`, a rule kept in the private repository")
    c.add_argument("--quote", help="with an issue as --source: the sentence of its acceptance criteria, word for word")
    c.add_argument("--ask", metavar="QUESTION", help="nothing written answers it: the user does, once")
    c.add_argument("--user-said")
    c = cmd("confirm")
    who = c.add_mutually_exclusive_group(required=True)
    who.add_argument("--user-said")
    who.add_argument("--on-github", action="store_true")
    c.add_argument("--severity", choices=list(PRIORITY))
    c.add_argument("--priority", choices=list(PRIORITY.values()))
    c = cmd("ready", False)
    c.add_argument("--json", action="store_true")
    c.add_argument("--urgent", action="store_true", help="only P0 and P1")
    cmd("doing", False)
    cmd("sources", False)
    cmd("visibility", False)
    cmd("blockers", False)
    c = cmd("reviewed", False)
    c.add_argument("--commit", required=True)
    c.add_argument("--commits", type=int, required=True, help="how many it read")
    c.add_argument("--started", type=int, required=True, metavar="SECONDS", help="`date +%%s`, run when the review began")
    c.add_argument("--job", choices=list(TRACES), default="security")
    cmd("unread", False).add_argument("--job", choices=list(TRACES), required=True)
    cmd("shipped").add_argument("--commit", required=True)
    cmd("reopen").add_argument("--text-file", required=True)
    cmd("no-picture").add_argument("--why", required=True)
    cmd("move").add_argument("--to", required=True, choices=("todo", "in_progress", "in_review", "done"))
    cmd("report", False).add_argument("--hours", type=int, default=24)
    a = ap.parse_args(argv)

    if not (a.root / ".workflow").exists() and not (a.root / ".github").exists():
        print(f"note: {a.root.resolve()} has neither .workflow nor .github: the project's areas, labels and git-flow are not known. "
              "Run from its checkout, or pass --root", file=sys.stderr)
    try:
        if unattended() and a.cmd in DECIDES:
            raise Refused(f"`{a.cmd}` with nobody there: whoever read the issue does not write on the tracker. The outcome goes "
                          "through `guard.py write` (references/untrusted-text.md)")
        t = holder(a.repo, meta_of(a.root), getattr(a, "number", None))
        if a.cmd == "duplicate" and is_private(a.number) != is_private(a.of):
            raise Refused("one is private and the other is not: a link between them would tell. Keep both")
        both = [t]
        if a.cmd in ("queue", "check", "ready", "doing", "tidy", "blockers") or a.cmd == "stop" and not a.number:
            try:
                both = [x for x in (vault_of(t), t) if x]
            except (Refused, RuntimeError) as e:
                print(f"security reports NOT CHECKED: {e}", file=sys.stderr)
                unread, cause = True, str(e).split(". ")[0].split("; ")[0]
            else:
                unread = False
        if getattr(a, "area", None) and mixed(t, a.root):
            raise Refused(mixed(t, a.root))
        if a.cmd == "queue":
            q: dict = {"new": [], "answered": [], "confirmed": [], "question": []}
            if a.mark:
                for x in both:
                    mark(x)
            for x in both:
                for kind, issues in queue(x).items():
                    q[kind] += [{**i, "title": "a security report, private"} if x is not t else i for i in issues]
            total, left = sum(map(len, q.values())), a.limit
            for kind, issues in ((k, q[k]) for k in ("confirmed", "answered", "new", "question")):
                for i in issues[:max(left, 0)]:
                    print(f"{kind}\t{ref(i['number'])}\t{i['created_at'][:10]}\t{i['author_association']}"
                          + ("\tbeing examined" if busy(i) else "") + ("" if titles_hidden() else f"\t{i['title']}"))
                left -= len(issues)
            print(f"{total} in the queue" + (f", {a.limit} shown" if total > a.limit else ""), file=sys.stderr)
        elif a.cmd == "check":
            rows = [f"{name_of(x, i)} — {why}" for x in both for i, why in no_outcome(x)]
            rows += ["security reports — not checked, see above"] * unread
            print("\n".join(rows) or "every open issue has its outcome")
            return 3 if rows else 0
        elif a.cmd == "report":
            print(exposed(t) + review_lines(t, a.root, a.hours) + private_report(t, a.hours) + report(t, a.hours)
                  + (f"\n\n**Labels**: {mixed(t, a.root)}" if mixed(t, a.root) else ""))
        elif a.cmd == "visibility":
            open_ = code_is_public(t)
            print("PUBLIC, or no answer from GitHub: nothing sensitive goes in it (references/security.md)" if open_ else "private")
            return 3 if open_ else 0
        elif a.cmd == "doing":
            for x in both:
                for i in doing(x):
                    print(f"{ref(i['number'])}\t{name_of(x, i)}")
        elif a.cmd == "blockers":
            rows = [r for x in both for r in blockers(x)]
            # two answers, never one: what stops it, and what nobody could look at. Not checked is no yes, and no bug either
            blind = [f"security reports — not checked: {cause}"] if unread else []
            if blind and not rows:
                rows = ["no bug stops a release, among those that can be read"]
                blind.append("a serious hole reported there would not show here. The user decides, knowing this (release-readiness.md, point 3)")
                print("\n".join(rows + blind))
                return 4
            print("\n".join(rows + blind) or "no bug stops a release")
            return 3 if rows else 0
        elif a.cmd == "start":
            print(start(t, a.number))
        elif a.cmd == "stop":
            print("\n".join(f"{ref(n)} is no longer being examined" for x in both for n in stop(x, a.number)) or "nothing to stop")
        elif a.cmd == "label":
            print(label(t, a.number, a.kind, a.area, a.new_area))
        elif a.cmd == "reviewed":
            print(reviewed(t, a.commit, a.commits, a.started, job=a.job))
        elif a.cmd == "unread":
            base, words = starts_from(t, a.root, a.job)
            print(words, file=sys.stderr)
            print(base)
        elif a.cmd == "shipped":
            print(shipped(t, a.number, a.commit, (flow_of(a.root) or {"main": "main"})["main"]))
        elif a.cmd == "reopen":
            print(reopen(t, a.number, text_of(a.text_file)))
        elif a.cmd == "move":
            if type(t) is Tracker:
                raise Refused("on GitHub the board is labels: scrum/scripts/flow.py moves them")
            t.move(a.number, a.to)
            now = t.any_issue(a.number)["status"]
            print(f"{ref(a.number)} is now: {now['name'] if isinstance(now, dict) else now}")
        elif a.cmd == "ready":
            rows = in_order([r for x in both for r in ready(x) if not a.urgent or r["priority"] < "P2"])
            if titles_hidden():
                rows = [{**r, "title": "on the issue", "answer": r["answer"] and "on the issue"} for r in rows]
            if a.json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            for x in [] if a.json else rows:
                print(f"{x['severity']} · {x['priority']}\t{ref(x['number'])}\t{x['where']}"
                      f"{', fixed in develop' if x['fixed_in_develop'] else ''}{', paused' if x.get('paused') else ''}{', unread' if x.get('unread') else ''}"
                      + ("" if titles_hidden() else f"\t{x['title']}"))
        elif a.cmd == "sources":
            print("\n".join(f"{p}\t{decides}" for p, decides in documents(a.root))
                  or "none of dev-flow's documents: the README and what docs/ has, then the issues")
        elif a.cmd == "file":
            if a.shot and a.no_picture:
                raise Refused("--shot or --no-picture, not both. NOT FILED YET")
            print(file(t, a.title, text_of(a.body_file), a.key, a.security, a.published, a.origin or "",
                       Shots(a.shot, a.only_test_data, a.root) if a.shot else None, a.no_picture, ask=True))
        elif a.cmd == "no-picture":
            print(excuse(t, a.number, a.why))
        elif a.cmd == "apply":
            if a.needs_person is not None and (not a.needs_person.strip() or EMAIL.search(a.needs_person)):
                raise Refused("--needs-person is the question to answer, with no email address in it")
            if a.kind == "interface" and type(t) is Tracker and not is_hole(i := t.issue(a.number)) and not picture_of(t, i):
                raise Refused(f"{ref(a.number)} is a bug that can be seen, and nobody shows it. While you reproduce it: {how_to_show(t, a.number)}")
            flow = flow_of(a.root)
            place = placed(a.where, a.published, a.develop, a.fixed_by, flow, a.release, a.tell)
            if flow:
                tried = a.develop.split(":")[0]
                try:
                    there = contains(t, flow["develop"], tried)
                except RuntimeError as e:
                    if "404" not in str(e):
                        raise
                    raise Refused(f"GitHub does not know the commit {tried}: write the one of {flow['develop']} you tried") from e
                if not there:
                    raise Refused(f"{tried} is not in {flow['develop']}. Try the bug on {flow['develop']}. If only another branch has it, it "
                                  "belongs to who is working there: say it on that branch's pull request, then take this one out of "
                                  f"the queue with `other {a.number} --label <invalid, or the label this repository uses>`")
            print(apply(t, a.number, a.severity, a.evidence, place, text_of(a.text_file), a.priority,
                        said(a.user_said), a.needs_person, a.second, a.kind, a.area, a.new_area,
                        a.second_priority, a.first, a.by, a.second_by) + unsigned(a))
        elif a.cmd == "info":
            print(info(t, a.number, text_of(a.text_file), a.outside))
        elif a.cmd == "duplicate":
            print(duplicate(t, a.number, a.of, text_of(a.text_file), a.second_agrees,
                            text_of(a.adds_file) if a.adds_file else None, a.by, a.second_by) + unsigned(a))
        elif a.cmd == "compare":
            print(compare(t, a.days))
        elif a.cmd == "tidy":
            flow = flow_of(a.root)
            gone = [f"{ref(n)}: a run began it and stopped, back in the queue" for x in both for n in stop(x, dead_only=True)]
            gone += [f"{ref(n)} closed: no answer in {STALE_DAYS} days" for x in both for n in tidy(x)]
            print("\n".join(gone + [r for x in both for r in sweep(x, flow["main"] if flow else None)]) or "nothing to close")
        elif a.cmd == "other":
            if a.second_agrees != bool(a.text_file):
                raise Refused("to close it: --second-agrees, and --text-file with the reason")
            if (a.judged and not a.second_agrees) or (a.user_said is not None and not a.second_agrees):
                raise Refused("--judged and --user-said go with --second-agrees")
            if EMAIL.search(a.user_said or ""):
                raise Refused("--user-said holds an email address: write it without")
            print(other(t, a.number, a.label, text_of(a.text_file) if a.second_agrees else None, a.judged, said(a.user_said)))
        elif a.cmd == "answer":
            print(answer(t, a.number, text_of(a.text_file) if a.text_file else None, a.source, a.root, a.ask, said(a.user_said),
                         a.quote))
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
