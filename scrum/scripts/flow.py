#!/usr/bin/env python3
"""flow.py — keep the board in step with the work: what state each issue should be in, read from the pull requests.

    flow.py <root> start 12                       GitHub: work begins on #12
    flow.py <root> check [--apply]                compare every issue a pull request names with its state
    flow.py <root> close-sprint 3 [--to 4]        GitHub: carry over what is open, then close milestone 3
    flow.py <root> install                        write the rules into the project's AGENTS.md

`check` works for every tracker, because the work is always on GitHub. A pull request names its issue with
`Closes #12` (GitHub), or with the key in the branch, the title or after a closing word (`LUC-12`, `SHOP-12`).
Open means in review, draft in progress, merged done, closed unmerged back to todo. `Refs` / `Part of` marks a part:
its merge does not finish the issue. On GitHub `--apply` makes the moves; on Linear and Jira the list is printed and
the agent makes them with the tracker's tools (references/flow.md). An issue somebody reopened is reported, never
closed again. Pull requests of outsiders count only once merged. Needs `gh` logged in. Stdlib only.
Exit 0 done, 1 GitHub refused, 2 missing input, 3 the step is refused and the message says why.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402

LABELS = {"in_progress": ("status: in progress", "fbca04"), "in_review": ("status: in review", "1d76db")}
BUG_LOCK = "fix: in progress"   # bug-fix's own claim: it already says in progress
CLOSING = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
PARTIAL = r"(?:refs?|references|part of|contributes to|towards?)"
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
WORK_BASES = {"main", "master", "develop"}
PR_PAGES = 3   # the 300 pull requests updated last
BLOCK = re.compile(r"<!-- BEGIN:scrum-flow -->.*?<!-- END:scrum-flow -->\n?", re.S)


class Refused(Exception):
    """A rule said no; the message carries the way through."""


def gh_api(method: str, path: str, body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path] + (["--input", "-"] if body is not None else [])
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {method} {path}: {r.stderr.strip() or r.stdout.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def named(pr: dict, provider: str, prefixes: set[str]) -> dict[str, bool]:
    """The issues a pull request names → whether its merge finishes them."""
    title, body, branch = pr.get("title") or "", pr.get("body") or "", pr["head"]["ref"]
    body = re.sub(r"<!--.*?-->|```.*?```|`[^`\n]*`", " ", body, flags=re.S)   # a template's comments, quoted code
    if provider == "github":
        ref = r"#(\d+)\b"
        inferred = re.findall(r"^[\w.-]+/(\d+)(?:-|$)", branch)
    else:
        if not prefixes:
            return {}
        ref = r"\b((?:%s)-\d+)\b" % "|".join(sorted(map(re.escape, prefixes)))
        inferred = re.findall(ref, branch + "\n" + title, re.I)

    def after(words: str) -> list[str]:
        out: list[str] = []
        for m in re.finditer(rf"\b{words}:?\s+((?:{ref}(?:\s*,\s*|\s+and\s+)?)+)", f"{title}\n{body}", re.I):
            out += re.findall(ref, m.group(1), re.I)
        return out

    found = {k.upper(): True for k in [*inferred, *after(CLOSING)]}
    found.update({k.upper(): False for k in after(PARTIAL)})
    return found


def expected(prs: list[dict], provider: str, prefixes: set[str], bases: set[str]) -> dict[str, dict]:
    """Each issue's state as its pull requests tell it: an open one wins over a merged one, that over a closed one."""
    rank = {"todo": 0, "in_progress": 1, "done": 2, "draft": 3, "in_review": 4}
    out: dict[str, dict] = {}
    for pr in prs:
        merged = bool(pr.get("merged_at"))
        if not merged and pr.get("author_association") not in TRUSTED:
            continue
        for key, finishes in named(pr, provider, prefixes).items():
            if pr["state"] == "open":
                state = "draft" if pr.get("draft") else "in_review"
            elif not merged:
                state = "todo"
            elif pr["base"]["ref"] in bases or pr["base"]["ref"].startswith("release/"):
                state = "done" if finishes else "in_progress"
            else:
                state = "in_progress"   # merged into another piece of work, not yet where the work goes
            if key not in out or rank[state] > rank[out[key]["state"]]:
                out[key] = {"state": state, "pr": pr["number"]}
    for e in out.values():
        e["state"] = "in_progress" if e["state"] == "draft" else e["state"]
    return out


class Board:
    def __init__(self, repo: str, api=gh_api) -> None:
        self.repo, self.api = repo, api

    def call(self, method: str, path: str, body: dict | None = None):
        return self.api(method, f"repos/{self.repo}{path}", body)

    def pages(self, path: str, limit: int = 50) -> list:
        out: list = []
        for page in range(1, limit + 1):
            got = self.call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            out += got
            if len(got) < 100:
                break
        return out

    def state(self, issue: dict) -> str:
        if issue["state"] == "closed":
            return "done"
        names = {x["name"].lower() for x in issue["labels"]}
        if LABELS["in_review"][0] in names:
            return "in_review"
        return "in_progress" if names & {LABELS["in_progress"][0], BUG_LOCK} else "todo"

    def move(self, issue: dict, state: str) -> None:
        n = issue["number"]
        want = LABELS.get(state, (None,))[0]
        if want:
            if want not in {x["name"].lower() for x in self.pages("/labels")}:
                self.call("POST", "/labels", {"name": want, "color": LABELS[state][1]})
            self.call("POST", f"/issues/{n}/labels", {"labels": [want]})
        for x in issue["labels"]:
            if x["name"].lower() in {l for l, _ in LABELS.values()} - {want}:
                self.call("DELETE", f"/issues/{n}/labels/{x['name'].replace(' ', '%20')}")
        if state == "done" and issue["state"] == "open":
            self.call("PATCH", f"/issues/{n}", {"state": "closed", "state_reason": "completed"})


def start(board: Board, number: int) -> str:
    issue = board.call("GET", f"/issues/{number}")
    if issue.get("pull_request"):
        raise Refused(f"#{number} is a pull request, not an issue")
    now = board.state(issue)
    if now != "todo":
        who = ", ".join(a["login"] for a in issue.get("assignees") or []) or "nobody is assigned"
        raise Refused(f"#{number} is already {now.replace('_', ' ')} ({who}): take another, or continue its branch")
    board.move(issue, "in_progress")
    return f"#{number} in progress"


def due_sprints(board: Board, today: str) -> list[dict]:
    return [{"number": m["number"], "title": m["title"], "due": m["due_on"][:10], "open": m["open_issues"]}
            for m in board.pages("/milestones?state=open") if m.get("due_on") and m["due_on"][:10] < today]


def check(board: Board, provider: str, prefixes: set[str], apply: bool, today: str) -> dict:
    default = board.call("GET", "")["default_branch"]
    prs = board.pages("/pulls?state=all&sort=updated&direction=desc", PR_PAGES)
    want = expected(prs, provider, prefixes, WORK_BASES | {default})
    if provider != "github":
        return {"apply_with_the_tracker_tools": True,
                "expected": [{"issue": k, **v} for k, v in sorted(want.items())]}
    moves, look = [], []
    for key, e in sorted(want.items(), key=lambda kv: int(kv[0])):
        try:
            issue = board.call("GET", f"/issues/{key}")
        except RuntimeError as err:
            if "404" in str(err) or "410" in str(err):
                continue   # a number typed wrong, or a deleted issue
            raise
        now = board.state(issue)
        if issue.get("pull_request") or now == e["state"]:
            continue
        row = {"issue": f"#{key}", "from": now, "to": e["state"], "pr": e["pr"]}
        if now == "done":
            if e["state"] == "in_review":
                look.append({**row, "why": "closed, but a pull request for it is still open"})
        elif e["state"] == "done" and issue.get("state_reason") == "reopened":
            look.append({**row, "why": "somebody reopened it after a merge"})
        elif e["state"] in ("todo", "in_progress") and now in ("in_progress", "in_review") \
                and BUG_LOCK in {x["name"].lower() for x in issue["labels"]}:
            continue   # bug-fix holds it and moves it itself
        elif e["state"] == "todo" and now == "in_progress":
            look.append({**row, "why": "its pull request was closed unmerged: is somebody still on it?"})
        else:
            if apply:
                board.move(issue, e["state"])
            moves.append(row)
    held = {i["number"]: i for l, _ in LABELS.values()
            for i in board.pages(f"/issues?state=open&labels={l.replace(' ', '%20')}")}
    stalled = [{"issue": f"#{n}", "since": i["updated_at"][:10]} for n, i in sorted(held.items())
               if str(n) not in want and not i.get("pull_request")]
    return {"applied": apply, "moves": moves, "look_at": look, "in_progress_without_a_pull_request": stalled,
            "sprints_past_their_end": due_sprints(board, today)}


def close_sprint(board: Board, number: int, to: int | None) -> str:
    m = board.call("GET", f"/milestones/{number}")
    if m["state"] == "closed":
        return f"{m['title']} was already closed"
    left = [i for i in board.pages(f"/issues?milestone={number}&state=open") if not i.get("pull_request")]
    if left and to is None:
        raise Refused(f"{m['title']} still has {len(left)} open: " + ", ".join(f"#{i['number']}" for i in left)
                      + ". Name the next sprint with --to")
    if left:
        target = board.call("GET", f"/milestones/{to}")
        if to == number or target["state"] != "open":
            raise Refused(f"milestone {to} is not an open sprint to carry the work into")
        for i in left:
            board.call("PATCH", f"/issues/{i['number']}", {"milestone": to})
    board.call("PATCH", f"/milestones/{number}", {"state": "closed"})
    return f"{m['title']} closed" + (f", {len(left)} carried over to {target['title']}" if left else "")


def rules(provider: str) -> str:
    name = {"github": "GitHub", "linear": "Linear", "jira": "Jira"}[provider]
    ref = "`Closes #<n>` in the description" if provider == "github" else "the issue's key in the branch name and in the title"
    return f"""<!-- BEGIN:scrum-flow -->
## Issues on {name}: whoever does the work moves them

The board says what is happening now. Move the issue in the same step as the work, without being asked:

- **Before the first change**: In Progress. Already in progress by someone else: take another.
- **Pull request opened**: In Review, with {ref}. A part of the work: `Refs` instead.
- **Merged** into the branch the work goes to: Done. Closing words alone do not always do it: check.
- **Stopped or dropped**: back to Todo, with a comment that says what is left.
- **Blocked**: the `blocked` label and a comment with what it waits for.

How, and closing a sprint or the project: the `scrum` skill, `references/flow.md`.
<!-- END:scrum-flow -->
"""


def install(root: Path, provider: str) -> str:
    path = root / "AGENTS.md"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    block = rules(provider)
    new = BLOCK.sub(lambda _: block, old, count=1) if BLOCK.search(old) else (old.rstrip() + "\n\n" if old.strip() else "") + block
    if new == old:
        return "AGENTS.md already has these rules"
    path.write_text(new, encoding="utf-8")
    return "AGENTS.md: rules for moving the issues written"


def main(argv: list[str] | None = None, api=gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo", help="OWNER/NAME where the code is (default: meta.json#tracker.project.repo)")
    sub = ap.add_subparsers(dest="op", required=True)
    s = sub.add_parser("start")
    s.add_argument("number", type=int)
    c = sub.add_parser("check")
    c.add_argument("--apply", action="store_true", help="GitHub: make the moves")
    e = sub.add_parser("close-sprint")
    e.add_argument("number", type=int, help="the milestone's number")
    e.add_argument("--to", type=int, help="the milestone that takes what is still open")
    sub.add_parser("install")
    a = ap.parse_args(argv)
    tracker = meta_io.load_or_exit(a.root / ".workflow" / "meta.json").get("tracker") or {}
    provider, project = tracker.get("provider"), tracker.get("project") or {}
    if provider not in ("github", "linear", "jira"):
        print("no tracker chosen in meta.json#tracker.provider", file=sys.stderr)
        return 2
    if a.op == "install":
        print(install(a.root, provider))
        return 0
    if provider != "github" and a.op != "check":
        print(f"{a.op} is GitHub's: on {provider} use the tools in references/{provider}.md", file=sys.stderr)
        return 2
    repo = a.repo or project.get("repo")
    if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("pass --repo OWNER/NAME", file=sys.stderr)
        return 2
    prefixes = {str(v).rsplit("-", 1)[0].upper() for v in (tracker.get("issue_map") or {}).values()
                if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", str(v))}
    if project.get("project_key"):
        prefixes.add(str(project["project_key"]).upper())
    board = Board(repo, api)
    try:
        if a.op == "start":
            print(start(board, a.number))
        elif a.op == "close-sprint":
            print(close_sprint(board, a.number, a.to))
        else:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            print(json.dumps(check(board, provider, prefixes, a.apply, today), indent=2, ensure_ascii=False))
    except Refused as err:
        print(err, file=sys.stderr)
        return 3
    except RuntimeError as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
