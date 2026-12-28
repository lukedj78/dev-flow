#!/usr/bin/env python3
"""triage.py — the bug queue of a project, on GitHub, Jira or Linear, with the confirmation rule held by code.

    triage.py file    --repo O/N --title T --body-file B --key K   a tester, person or agent, reports a bug once per key
    triage.py queue   --repo O/N [--limit 20]            what still needs a decision, oldest first (reads only)
    triage.py apply   N --repo O/N --severity S3 --evidence reproduced --where production --text-file F
                      [--priority P2] [--second S2] [--needs-person "what has to be decided"]
                      with git-flow, instead of --where, what each version did:
                      --published v1.2.0:broken --develop 1a2b3c4:works [--fixed-by <commit>]
    triage.py info    N --repo O/N --text-file F         ask the reporter for what is missing
    triage.py duplicate N --of M --repo O/N --text-file F [--second-agrees]
    triage.py tidy    --repo O/N                         close what nobody answered in 20 days
    triage.py other   N --repo O/N --label question      not a bug: an existing label takes it out of the queue
    triage.py hold    N --repo O/N                       security: a person looks at it, nothing is said in public
    triage.py confirm N --repo O/N (--user-said "…" | --on-github) [--severity S2] [--priority P1]
    triage.py ready   --repo O/N [--json]                the agents' lane: what a fix can start on, worst first
    triage.py doing   --repo O/N                         taken by a fix and not finished
    triage.py blockers --repo O/N                        what stops a release; exit 3 when there is something (reads only)
    triage.py shipped N --repo O/N --commit C            its fix is in the published version: close it
    triage.py move    N --repo O/N --to in_review         Jira and Linear: the issue's step on the board, forward only
    triage.py report  --repo O/N [--hours 24]            the summary: to confirm first (reads only)
    triage.py reviewed --repo O/N --commit C --commits 5 --started "$(date +%s)"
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
PUBLISH = "fix: ready to publish"  # a security fix that waits, private, for the user's yes
COLORS = {"S1": "b60205", "S2": "d93f0b", "S3": "fbca04", "S4": "c5def5"}
EVIDENCE = ("reproduced", "logs", "code")
STALE_DAYS = 20
KEY = re.compile(r"\A<!-- bug-report (\S+) -->")
MARK = re.compile(r"\A<!-- bug-triage (\{.*?\}) -->")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.I)
TRIED = re.compile(r"([\w./+-]+):(broken|works)")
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
        self.code = repo   # where the code is; the bugs may be elsewhere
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

    def closed_duplicates(self) -> list:
        """Newest first."""
        return [i for i in self.pages("issues?state=closed&labels=duplicate") if "pull_request" not in i
                and "duplicate" in names_of(i)]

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
                          f"({str(e)[-80:]}). The user creates it once for all their projects: https://github.com/new?owner="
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

    def link(self, n: str) -> str:
        return f"https://github.com/{self.repo}/issues/{n[len(self.ID):]}"


def is_private(n) -> bool:
    return isinstance(n, str) and n.startswith(Vault.ID)


def code_is_public(t: Tracker) -> bool:
    return not (t.api or gh_api)("GET", f"repos/{t.code}")["private"]


def vault_of(t: Tracker) -> Vault | None:
    """None when the code is private: there a hole is a normal issue. Refused when there should be one and it is missing."""
    return Vault(t.code, t.api) if code_is_public(t) else None


def holder(repo: str, meta: dict, n) -> Tracker:
    """Where bug N is."""
    return Vault(repo) if is_private(n) else tracker(repo, meta)


def name_of(t: Tracker, i: dict) -> str:
    """How a list names an issue: a private one by its number and link, never by its title."""
    return f"{i['number']} {t.link(i['number'])}" if isinstance(t, Vault) else f"{ref(i['number'])} {i['title']}"


def ref(n) -> str:
    """How people write it: #12 on GitHub, ABC-12 elsewhere."""
    return n if isinstance(n, str) else f"#{n}"


def issue_id(text: str):
    text = text.lstrip("#")
    if text.isdigit():
        return int(text)
    if re.fullmatch(r"sec:\d+", text):
        return text
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", text):
        return text.upper()
    raise argparse.ArgumentTypeError(f"{text!r} is not an issue: 12, ABC-12 or sec:12")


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


def flow_of(root: Path) -> dict | None:
    """git-flow's branches when the project uses it, else None."""
    path = root / ".github" / "git-flow" / "config.json"
    if not path.exists():
        return None
    cfg = json.loads(path.read_text(encoding="utf-8"))
    return {"main": cfg.get("main", "main"), "develop": cfg.get("develop", "develop")}


def placed(where: str | None, published: str | None, develop: str | None, fixed_by: str | None, flow: dict | None) -> dict:
    """Where the bug is. With git-flow it is not an opinion: it follows from what the two versions did."""
    if not flow:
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
    if fixed_by and here:
        raise Refused("--fixed-by with --develop broken: that commit did not fix it")
    out = {"where": "production" if there else "unreleased", "published": published, "develop": develop}
    if not here:   # broken for users, already right in develop
        out["fixed_in"] = fixed_by or new.group(1)
        out["fixed_by"] = fixed_by
    return out


def contains(t: Tracker, branch: str, commit: str) -> bool:
    """Is that commit in the branch? The code is on GitHub whatever the tracker."""
    from urllib.parse import quote
    got = (t.api or gh_api)("GET", f"repos/{t.code}/compare/{commit}...{quote(branch, safe='')}")
    return got["status"] in ("ahead", "identical")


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


def apply(t: Tracker, n: int, severity: str, evidence: str, where: str | dict, text: str, priority: str | None = None,
          user_said: str | None = None, needs_person: str | None = None, second: str | None = None) -> str:
    place = where if isinstance(where, dict) else {"where": where}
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
    line = f"**{severity} · {p}** · {place['where']}" + (f" · `{CONFIRM}`" if waits else "")
    if place.get("develop"):
        sign = lambda x: x.replace(":broken", " ✗").replace(":works", " ✓")  # noqa: E731
        line += f"\n\n{sign(place['published'])} · develop {sign(place['develop'])}" + (
            f" ({place['fixed_by']})" if place.get("fixed_by") else "")
    state = {"kind": "severity", "severity": severity, "priority": p, "evidence": evidence, **place,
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


def shipped(t: Tracker, n: int, commit: str, main: str) -> str:
    """Closed once the fix is in the published version, never on somebody's word."""
    i = t.issue(n)
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise Refused(f"{commit!r} is not a commit")
    if not contains(t, main, commit):
        raise Refused(f"{commit} is not in {main}: the fix is not published yet")
    t.move(n, "done")
    t.drop(n, i, [DOING, PUBLISH, CONFIRM])
    return f"{ref(n)} closed: {commit} is in {main}"


def waits_for_release(state: dict, severity: str) -> bool:
    """Broken for users, right in develop, not serious enough for a hotfix: nobody fixes it again."""
    return bool(state.get("fixed_in")) and severity not in SERIOUS


def sweep(t: Tracker, main: str) -> list:
    """Close what was only waiting for the release, now that the release is out."""
    out = []
    for i in t.open_issues():
        s = t.severity_of(i)
        if not s or names_of(i) & {CONFIRM, INFO, "duplicate"}:
            continue
        mine = t.own_comment(i["number"], kind="severity")
        if mine and mine[1].get("fixed_in"):
            try:
                if contains(t, main, mine[1]["fixed_in"]):
                    out.append(shipped(t, i["number"], mine[1]["fixed_in"], main))
            except RuntimeError as e:   # one commit GitHub no longer knows must not stop the night's triage
                out.append(f"{ref(i['number'])} left open, could not tell whether its fix is published: {e}")
    return out


def blockers(t: Tracker) -> list:
    """What stops a release: a serious bug the new version would still have, and every bug nobody has judged."""
    out = []
    for i in t.open_issues():
        have, s, line = names_of(i), t.severity_of(i), name_of(t, i)
        if "duplicate" in have:
            continue
        if CONFIRM in have:
            out.append(f"{s or 'no severity'} — {line} — waits for the user")
        elif INFO in have:
            out.append(f"no severity — {line} — waits for the reporter")
        elif s in SERIOUS:
            mine = t.own_comment(i["number"], kind="severity")
            state = mine[1] if mine else {}
            if state.get("fixed_in"):
                continue   # the release carries the fix; the hotfix is for whoever cannot wait for it
            first = " — in production: hotfix and back-merge first" if state.get("where") == "production" else ""
            out.append(f"{s} — {line}{first}" + (" — being fixed" if DOING in have else ""))
    q = queue(t)
    return out + [f"not triaged — {name_of(t, i)}" for k in ("new", "answered") for i in q[k]]


def other(t: Tracker, n: int, label: str) -> str:
    i = t.issue(n)
    if label.lower() not in t.labels:
        raise Refused(f"no label {label!r} here; the repository has: {', '.join(sorted(t.labels.values()))}")
    if label.lower() == t.bug_label().lower() or label.lower() in (CONFIRM, INFO):
        raise Refused(f"{label!r} would keep it in the triage")
    t.add(n, [t.labels[label.lower()]])
    t.drop(n, i, [t.bug_label()])   # with it the issue would stay in the queue, and stop a release as never triaged
    typed = ((i.get("type") or {}).get("name") or "").lower() == "bug"
    return f"{ref(n)} is not a bug: {label}" + (". Its type is still Bug: change it, or it stays in the queue" if typed else "")


def hold(t: Tracker, n: int) -> str:
    t.issue(n)
    t.add(n, [t.ensure(CONFIRM, "d93f0b")])
    return f"{ref(n)} waits for a person; now `file --security --key issue-{n}`: the details go there, never on this issue"


def key_of(issue: dict) -> str | None:
    m = KEY.match(issue.get("body") or "")
    return m.group(1) if m else None


def original(t: Tracker, key: str) -> dict | None:
    """The open issue that a report with this key was closed as a duplicate of. Without it, a check that fails every night
    would open its duplicate again every night, until the original is fixed."""
    for i in t.closed_duplicates():
        if key_of(i) != key:
            continue
        seen = set()
        while i["state"] != "open" and i["number"] not in seen:
            seen.add(i["number"])
            mine = t.own_comment(i["number"], kind="duplicate") if "duplicate" in names_of(i) else None
            if not mine:
                break
            i = t.any_issue(mine[1]["of"])
        if i["state"] == "open":
            return i
    return None


def file(t: Tracker, title: str, body: str, key: str, security: bool = False, published: str | None = None) -> str:
    """One open issue per key, whoever finds the bug and however often. The issue enters the queue; no severity here."""
    if published and not (published == "none" or TRIED.fullmatch(published)):
        raise Refused("--published is v1.2.0:broken, v1.2.0:works or none")
    if not re.fullmatch(r"[\w./:#@-]{3,200}", key):
        raise Refused("--key is 3-200 letters, digits or ./:#@_- : the failing check's own name, stable across runs")
    if EMAIL.search(title):
        raise Refused("the title holds an email address")
    if security and (published is None or published.endswith(":broken")):   # nobody can use a hole no user has
        t = vault_of(t) or t
    i = next((i for i in t.open_issues() if key_of(i) == key), None) or original(t, key)
    if i:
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
        if not mine or waits_for_release(mine[1], s):
            continue
        out.append({"number": i["number"], "title": "a security report, private" if isinstance(t, Vault) else i["title"],
                    **({"private": True, "link": t.link(i["number"])} if isinstance(t, Vault) else {}), "severity": s,
                    "priority": t.priority_of(i) or mine[1]["priority"],
                    "evidence": mine[1].get("evidence"), "where": mine[1].get("where"),
                    "fixed_in_develop": bool(mine[1].get("fixed_in")), "fixed_by": mine[1].get("fixed_by"),
                    "answer": mine[1].get("answer")})
    return in_order(out)


def in_order(rows: list) -> list:
    return sorted(rows, key=lambda x: (x["severity"], x["priority"], age(x["number"])))


def doing(t: Tracker) -> list:
    """Taken by a fix and not finished: a run that died leaves them here."""
    return [i for i in t.open_issues() if DOING in names_of(i)]


def report(t: Tracker, hours: int = 24, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    rows: dict = {"confirm": [], "doing": [], "decided": [], "duplicate": [], "closed": [], "waiting": []}
    for i in t.open_issues():
        have, line = names_of(i), name_of(t, i)
        s = t.severity_of(i)
        if PUBLISH in have:
            rows["confirm"].append((s or "S0", f"{s} — {line} — the fix is ready and nobody has seen it: publish it?"))
        elif CONFIRM in have:
            mine = t.own_comment(i["number"], kind="severity")
            p = mine[1].get("priority") if mine else None
            ask = f" — {mine[1]['decide']}" if mine and mine[1].get("decide") and not isinstance(t, Vault) else ""
            rows["confirm"].append((s or "S0", f"{s} · {p or PRIORITY[s]} — {line}{ask}" if s
                                    else f"no severity on the issue: a security report, look among the private ones — {line}"))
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
                    rows["decided"].append((s, f"{s} · {t.priority_of(i) or '?'} — {line}"
                                            + (" — already right in develop, out with the next release"
                                               if waits_for_release(mine[1], s) else "")))
    since = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for i in t.closed_issues(since):
        if i["closed_at"] < since:
            continue
        mine = t.own_comment(i["number"])
        if mine and mine[1].get("kind") in ("duplicate", "info") and names_of(i) & {"duplicate", INFO}:
            why = (f"duplicate of {ref(mine[1]['of'])}" if mine[1]["kind"] == "duplicate"
                   else f"no answer in {STALE_DAYS} days")
            rows["closed"].append(("", f"{name_of(t, i)} — {why}"))
    q = queue(t)
    rows["left"] = [("", name_of(t, i)) for k in q for i in q[k]]
    heads = [("confirm", "To confirm"), ("doing", "Being fixed"), ("decided", f"Decided in the last {hours} hours"),
             ("duplicate", "Possible duplicates, still open"), ("closed", f"Closed in the last {hours} hours"),
             ("waiting", "Waiting for the reporter"), ("left", "Still in the queue")]
    out = [f"## {head} ({len(rows[k])})\n" + "\n".join(f"- {x}" for _, x in sorted(rows[k], key=lambda r: r[0]))
           for k, head in heads if rows[k]]
    return "\n\n".join(out) or "Nothing to triage."


def private_report(t: Tracker, hours: int = 24, now: datetime | None = None) -> str:
    """What goes above the report: the security holes, or why they could not be read. Never silence."""
    try:
        v = vault_of(t)
        got = report(v, hours, now) if v else ""
    except (Refused, RuntimeError) as e:
        return f"# Security\n\nNOT CHECKED: {e}\n\n"
    return f"# Security, private\n\n{got}\n\n# Bugs\n\n" if got not in ("", "Nothing to triage.") else ""


REVIEW = "night-security"


def reviewed(t: Tracker, commit: str, commits: int, started: int, now: datetime | None = None) -> str:
    """A trace that the review ran and how long it took, as a status on the last commit it read. Never what it found: on public
    code everyone sees it, and the findings are issues already."""
    now = now or datetime.now(timezone.utc)
    seconds = int(now.timestamp()) - started
    if not 0 <= seconds < 86400:
        raise Refused("--started is the second the review began, from `date +%s` run then")
    api = t.api or gh_api
    sha = api("GET", f"repos/{t.code}/commits/{commit}")["sha"]
    said = f"{commits} commits read in {max(1, round(seconds / 60))} min"
    api("POST", f"repos/{t.code}/statuses/{sha}", {"state": "success", "context": REVIEW, "description": said})
    return f"recorded on {sha[:9]}: {said}"


def review_lines(t: Tracker, root: Path, hours: int = 24, now: datetime | None = None) -> str:
    """The first lines of the report when the project has that job: when it last ran and how long it took, or that it left
    no trace, which nobody would notice otherwise."""
    path = root / ".github" / "bug-jobs.json"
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
    c.add_argument("--security", action="store_true", help="a hole: on public code it goes to the private repository")
    c.add_argument("--published", metavar="TAG:works|none", help="with --security: no user has it, so it is a normal issue")
    c = cmd("apply")
    c.add_argument("--severity", required=True, choices=list(PRIORITY))
    c.add_argument("--priority", choices=list(PRIORITY.values()))
    c.add_argument("--evidence", required=True, choices=EVIDENCE)
    c.add_argument("--second", choices=list(PRIORITY), help="the severity a second agent gave without seeing yours")
    c.add_argument("--needs-person", metavar="QUESTION", help="what only a person can decide, whatever the severity")
    c.add_argument("--where", choices=("production", "unreleased"), help="without git-flow")
    c.add_argument("--published", metavar="TAG:broken|works", help="git-flow: the last release, or `none`")
    c.add_argument("--develop", metavar="COMMIT:broken|works", help="git-flow: the integration branch today")
    c.add_argument("--fixed-by", metavar="COMMIT", help="the commit on develop that already fixed it")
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
    cmd("blockers", False)
    c = cmd("reviewed", False)
    c.add_argument("--commit", required=True)
    c.add_argument("--commits", type=int, required=True, help="how many it read")
    c.add_argument("--started", type=int, required=True, metavar="SECONDS", help="`date +%%s`, run when the review began")
    cmd("shipped").add_argument("--commit", required=True)
    cmd("move").add_argument("--to", required=True, choices=("todo", "in_progress", "in_review", "done"))
    cmd("report", False).add_argument("--hours", type=int, default=24)
    a = ap.parse_args(argv)

    try:
        t = holder(a.repo, meta_of(a.root), getattr(a, "number", None))
        if a.cmd == "duplicate" and is_private(a.number) != is_private(a.of):
            raise Refused("one is private and the other is not: a link between them would tell. Keep both")
        both = [t]
        if a.cmd in ("queue", "ready", "doing", "tidy", "blockers"):
            try:
                both = [x for x in (vault_of(t), t) if x]
            except (Refused, RuntimeError) as e:
                print(f"security reports NOT CHECKED: {e}", file=sys.stderr)
                unread = True
            else:
                unread = False
        if a.cmd == "queue":
            q = {"new": [], "answered": [], "confirmed": []}
            for x in both:
                for kind, issues in queue(x).items():
                    q[kind] += [{**i, "title": "a security report, private"} if x is not t else i for i in issues]
            total, left = sum(map(len, q.values())), a.limit
            for kind, issues in ((k, q[k]) for k in ("confirmed", "answered", "new")):
                for i in issues[:max(left, 0)]:
                    print(f"{kind}\t{ref(i['number'])}\t{i['created_at'][:10]}\t{i['author_association']}\t{i['title']}")
                left -= len(issues)
            print(f"{total} in the queue" + (f", {a.limit} shown" if total > a.limit else ""), file=sys.stderr)
        elif a.cmd == "report":
            print(review_lines(t, a.root, a.hours) + private_report(t, a.hours) + report(t, a.hours))
        elif a.cmd == "doing":
            for x in both:
                for i in doing(x):
                    print(f"{ref(i['number'])}\t{name_of(x, i)}")
        elif a.cmd == "blockers":
            rows = [r for x in both for r in blockers(x)] + ["security reports — not checked, see above"] * unread
            print("\n".join(rows) or "no bug stops a release")
            return 3 if rows else 0
        elif a.cmd == "reviewed":
            print(reviewed(t, a.commit, a.commits, a.started))
        elif a.cmd == "shipped":
            print(shipped(t, a.number, a.commit, (flow_of(a.root) or {"main": "main"})["main"]))
        elif a.cmd == "move":
            if type(t) is Tracker:
                raise Refused("on GitHub the board is labels: scrum/scripts/flow.py moves them")
            t.move(a.number, a.to)
            now = t.any_issue(a.number)["status"]
            print(f"{ref(a.number)} is now: {now['name'] if isinstance(now, dict) else now}")
        elif a.cmd == "ready":
            rows = in_order([r for x in both for r in ready(x)])
            if a.json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            for x in [] if a.json else rows:
                print(f"{x['severity']} · {x['priority']}\t{ref(x['number'])}\t{x['where']}"
                      f"{', fixed in develop' if x['fixed_in_develop'] else ''}\t{x['title']}")
        elif a.cmd == "file":
            print(file(t, a.title, text_of(a.body_file), a.key, a.security, a.published))
        elif a.cmd == "apply":
            if a.needs_person is not None and (not a.needs_person.strip() or EMAIL.search(a.needs_person)):
                raise Refused("--needs-person is the question to answer, with no email address in it")
            place = placed(a.where, a.published, a.develop, a.fixed_by, flow_of(a.root))
            print(apply(t, a.number, a.severity, a.evidence, place, text_of(a.text_file), a.priority,
                        said(a.user_said), a.needs_person, a.second))
        elif a.cmd == "info":
            print(info(t, a.number, text_of(a.text_file)))
        elif a.cmd == "duplicate":
            print(duplicate(t, a.number, a.of, text_of(a.text_file), a.second_agrees))
        elif a.cmd == "tidy":
            flow = flow_of(a.root)
            gone = [f"{ref(n)} closed: no answer in {STALE_DAYS} days" for x in both for n in tidy(x)]
            print("\n".join(gone + [r for x in both if flow for r in sweep(x, flow["main"])]) or "nothing to close")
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
