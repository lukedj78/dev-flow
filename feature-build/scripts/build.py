#!/usr/bin/env python3
"""build.py — the planned issues of the sprint, handed to the agents that build them. GitHub only.

    build.py <root> next                                  what can be built now, in order, and why the rest cannot (reads only)
    build.py <root> claim 12 [--files F …] [--by …]       take it: the lock, the board, and the brief to work from
    build.py <root> files 12 --files F …                  what the work is going to change: refused when another build is on it
    build.py <root> review 40 --sha C --verdict ok|no|rules --text-file F    the second agent's reading of commit C
    build.py <root> ready 40                              is the pull request finished, and who merges it (reads only)
    build.py <root> stop 12 --waits-for "…" [--branch B]  it needs the user: blocked, with the question; the place is free
    build.py <root> drop 12 --text "…" [--branch B]       given back: another agent goes on from that branch
    build.py <root> setup [--on] [--at-once 1] --user-said "…"    writes .github/feature-build.json

Off until the user says so: without `"mode": "on"` in `.github/feature-build.json`, on the default branch, `claim` takes only an issue
the user asked for by number (`--user-asked "<their words>"`). It never merges: that is the door's, or the user's.

Everything is on the issue and the pull request, as a comment, so it holds for any agent. A comment counts only when somebody who can
write to the repository, or its own workflow, made it. Needs `gh` logged in and the `scrum` skill next to this one. Stdlib only.
Exit 0 done, 1 GitHub refused, 2 missing input, 3 a rule said no and the message says why.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scrum" / "scripts"))
try:
    import flow
    import meta_io
    from backlog import TOO_BIG, tag
except ImportError as e:
    sys.exit(f"feature-build works on the board of the `scrum` skill, not installed next to this one ({e})")

Refused = flow.Refused
CONFIG = ".github/feature-build.json"
DOOR = ".github/door.json"
AT_ONCE, ROUNDS = 1, 2   # one issue at a time; two corrections after the first reading
LATE = (1, 2, 3, 5, 9)   # seconds between one look and the next at a list that GitHub updates late
MARK = re.compile(r"\A<!-- feature-build (\{.*?\}) -->")
SECTION = r"^#+[ \t]*(?:%s)[^\n]*\n(.*?)(?=^#+[ \t]|\Z)"
CRITERIA = re.compile(SECTION % "criteri di accettazione|acceptance criteria", re.I | re.M | re.S)
ACCEPTANCE = re.compile(r"^\s*[-*]\s*(?:acceptance|accettazione):\s*\S", re.I | re.M)
DEPENDS = re.compile(SECTION % "dipendenze|dependencies", re.I | re.M | re.S)
BEFORE = re.compile(r"\b(?:prima|before)\s*:(.*?)(?=\b(?:dopo|after)\s*:|\Z)", re.I | re.S)
BAD = ("failure", "timed_out", "cancelled", "action_required", "stale", "startup_failure")


def at_default(board: flow.Board, path: str) -> dict:
    """A JSON file as it is on the default branch: a pull request cannot change the rule it is held to."""
    try:
        got = board.call("GET", f"/contents/{path}")
    except RuntimeError as e:
        if "404" in str(e):
            return {}
        raise
    try:
        out = json.loads(base64.b64decode(got["content"]))
    except ValueError as e:
        raise Refused(f"{path} is not valid JSON: {e}") from e
    if not isinstance(out, dict):
        raise Refused(f"{path} is not an object")
    return out


def config(board: flow.Board) -> dict:
    got = at_default(board, CONFIG)
    n = got.get("at_once", AT_ONCE)
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise Refused(f"{CONFIG}: at_once is a number from 1")
    return {"on": got.get("mode") == "on", "at_once": n}


def can_write(board: flow.Board, said: dict) -> bool:
    """Is this issue or comment by somebody who can write to the repository, or by its own workflow? `flow.ours` is not enough:
    a member of the organization, or somebody invited only to read, passes it and has no write access."""
    who = (said.get("user") or {}).get("login") or ""
    if not flow.ours(said) or who == "github-actions[bot]":
        return flow.ours(said)
    known = board.__dict__.setdefault("writers", {})
    if who not in known:
        try:
            known[who] = board.call("GET", f"/collaborators/{who}/permission")["permission"] in ("admin", "write")
        except RuntimeError as e:
            if "404" not in str(e):
                raise   # not known is not a no: the command stops and says so
            known[who] = False
    return known[who]


def records(board: flow.Board, n: int) -> list[tuple[dict, dict]]:
    """(comment, what it records), oldest first."""
    out = []
    for c in board.pages(f"/issues/{n}/comments"):
        m = MARK.match(c.get("body") or "")
        if m and can_write(board, c):
            try:
                out.append((c, json.loads(m.group(1))))
            except ValueError:
                continue
    return out


def say(board: flow.Board, n: int, state: dict, text: str) -> dict:
    data = json.dumps(state, sort_keys=True).replace(">", "\\u003e")   # a `-->` in it would end the comment
    return board.call("POST", f"/issues/{n}/comments", {"body": f"<!-- feature-build {data} -->\n{text}"})


def held(board: flow.Board, issue: dict, said: list) -> dict | None:
    """The claim that holds the issue now. Back in Todo (stopped, given back, reopened by the tester), nobody holds it."""
    if board.state(issue) not in ("in_progress", "in_review"):
        return None
    claim = None
    for c, s in said:
        if s.get("kind") == "claim" and (not claim or s.get("after", 0) >= claim["id"]):   # of two written together the first holds
            claim = {"issue": issue["number"], "id": c["id"], "since": c["created_at"], "token": s.get("token"),
                     "files": set(s.get("files") or [])}
        elif s.get("kind") in ("stopped", "dropped"):
            claim = None
        elif s.get("kind") == "files" and claim:
            claim["files"] |= set(s.get("files") or [])
    return claim


def at_work(board: flow.Board, also: dict | None = None) -> list[dict]:
    """The claims that hold a place, oldest first. `also`: an issue just read by itself, which GitHub's list may not show yet."""
    seen: dict[int, dict] = {also["number"]: also} if also else {}
    for label, _ in flow.LABELS.values():
        for i in board.pages(f"/issues?state=open&labels={label.replace(' ', '%20')}"):
            if not i.get("pull_request"):
                seen.setdefault(i["number"], i)
    found = [held(board, i, records(board, n)) for n, i in seen.items()]
    return sorted((c for c in found if c), key=lambda c: c["id"])


def has_criteria(body: str) -> bool:
    m = CRITERIA.search(body)
    return bool(m and re.search(r"^\s*[-*]\s*(?:\[[ xX]\]\s*)?\S", m.group(1), re.M) or ACCEPTANCE.search(body))


def waits_for(board: flow.Board, issue: dict, open_ones: dict[int, dict]) -> list[int]:
    """The open issues this one comes after: GitHub's own `blocked by`, and what its Dependencies section names, by number or title.
    By title only one the project wrote: anybody can open an issue with the title of another and hold it."""
    n, body = issue["number"], (issue.get("body") or "").replace("\r\n", "\n")
    try:
        found = {x["number"] for x in board.pages(f"/issues/{n}/dependencies/blocked_by") if x["state"] == "open"}
    except RuntimeError as e:
        if "404" not in str(e):
            raise
        found = set()   # a GitHub without issue dependencies
    section = DEPENDS.search(body)
    before = BEFORE.search(section.group(1)) if section else None
    if before:
        text = before.group(1)
        found |= {int(x) for x in re.findall(r"(?<![\w/])#(\d+)\b", text)} & set(open_ones)
        found |= {k for k, i in open_ones.items() if len(i["title"]) > 8 and i["title"].lower() in text.lower() and can_write(board, i)}
    return sorted(found - {n})


def why_not(board: flow.Board, issue: dict, open_ones: dict, meta: dict) -> str | None:
    """The first reason why an agent does not build this issue now."""
    scrum = meta.get("scrum") or {}
    names = {x["name"].lower() for x in issue["labels"]}
    severities = {str(x).lower() for x in (scrum.get("severity_labels") or {}).values()}
    if issue["state"] == "closed":
        return "it is closed"
    if names & (severities | {str(scrum.get("bug_label") or "bug").lower()}) or tag(issue, "severity"):
        return "a bug: `bug-fix` takes it"
    if str((scrum.get("states") or {}).get("blocked_label") or "blocked").lower() in names:
        return "blocked: its last `Waits for:` comment says by what"
    if not can_write(board, issue):
        return "written by somebody who cannot write to the repository: a person takes it into the plan first"
    parts = issue.get("sub_issues_summary") or {}
    if parts.get("total"):
        return "split: its parts are the work"
    points = tag(issue, "estimate")
    if points and points.isdigit() and int(points) >= TOO_BIG:
        return f"too big ({points} points): split it first (scrum/references/backlog.md)"
    if not has_criteria((issue.get("body") or "").replace("\r\n", "\n")):
        return "no acceptance criteria: nobody could say when it is done"
    if board.state(issue) != "todo":
        said = records(board, issue["number"])
        if held(board, issue, said) or not said:
            who = ", ".join(a["login"] for a in issue.get("assignees") or [])
            return "already being worked on" + (f" ({who})" if who else "")
    if first := waits_for(board, issue, open_ones):
        return "comes after " + ", ".join(f"#{x}" for x in first)
    return None


def written_order(root: Path) -> dict[int, int]:
    """`.workflow/sprints.md` lists the issues in the order that suits the work."""
    path = root / ".workflow" / "sprints.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return {int(x): k for k, x in reversed(list(enumerate(re.findall(r"(?<![\w/])#(\d+)\b", text))))}


def current_sprint(board: flow.Board) -> dict:
    found = [m for m in board.pages("/milestones?state=open") if m.get("due_on")]
    if not found:
        raise Refused("no open sprint: plan one with `scrum`. What goes in it is the user's choice")
    return min(found, key=lambda m: m["due_on"])


def open_issues(board: flow.Board) -> dict[int, dict]:
    return {i["number"]: i for i in board.pages("/issues?state=open") if not i.get("pull_request")}


def queue(board: flow.Board, root: Path, meta: dict, today: str) -> dict:
    cfg, sprint, working = config(board), current_sprint(board), at_work(board)
    open_ones, order = open_issues(board), written_order(root)
    take, skipped = [], []
    for i in sorted((i for i in open_ones.values() if (i.get("milestone") or {}).get("number") == sprint["number"]),
                    key=lambda i: (tag(i, "priority") or "P9", order.get(i["number"], 10**6), i["number"])):
        why = why_not(board, i, open_ones, meta)
        row = {"issue": i["number"], "title": i["title"], "priority": tag(i, "priority"), "risk": (tag(i, "risk") or "").lower() or None}
        (skipped if why else take).append({**row, **({"why": why} if why else {})})
    late = sprint["due_on"][:10] < today
    return {"mode": "on" if cfg["on"] else "off", "sprint": sprint["title"],
            **({"sprint_is_over": "close it with `scrum` before taking new work"} if late else {}),
            "at_once": cfg["at_once"], "free_places": max(0, cfg["at_once"] - len(working)),
            "being_built": [{"issue": c["issue"], "since": c["since"], "files": sorted(c["files"])} for c in working],
            "take": take, "skipped": skipped}


def clash(files: set, working: list[dict], n: int) -> str | None:
    for c in working:
        if c["issue"] != n and (both := files & c["files"]):
            return f"#{c['issue']} is changing {', '.join(sorted(both))} too: this one waits for its merge"
    return None


def settled(board: flow.Board, n: int) -> tuple[list[dict], dict | None]:
    """(every claim that holds a place, the one on this issue), read when GitHub shows what was just written. Its list by label comes
    some seconds late (seen 2026-12-29), and a second agent's claim would be as late: so wait for this one to be in the list."""
    for pause in (*LATE, None):
        listed = at_work(board)
        if pause is None or any(c["issue"] == n for c in listed):
            break
        time.sleep(pause)
    after = at_work(board, board.call("GET", f"/issues/{n}"))
    return after, next((c for c in after if c["issue"] == n), None)


def claim(board: flow.Board, root: Path, meta: dict, n: int, files: list, by: str | None, asked: str | None, today: str) -> dict:
    cfg = config(board)
    if not cfg["on"] and not (asked or "").strip():
        raise Refused(f"feature-build is off here ({CONFIG}). It takes only an issue the user asks for: --user-asked \"<their words>\"")
    issue = board.call("GET", f"/issues/{n}")
    if issue.get("pull_request"):
        raise Refused(f"#{n} is a pull request, not an issue")
    if not (asked or "").strip():
        sprint = current_sprint(board)
        if (issue.get("milestone") or {}).get("number") != sprint["number"]:
            raise Refused(f"#{n} is not in {sprint['title']}: what enters a sprint is the user's choice")
        if sprint["due_on"][:10] < today:
            raise Refused(f"{sprint['title']} is over: close it with `scrum` first")
    if why := why_not(board, issue, open_issues(board), meta):
        raise Refused(f"#{n}: {why}")
    working = at_work(board)
    if len(working) >= cfg["at_once"]:
        raise Refused(f"{', '.join('#%d' % c['issue'] for c in working)} being built, and the project runs {cfg['at_once']} at once "
                      f"(`at_once` in {CONFIG}): finish that first")
    if why := clash(set(files), working, n):
        raise Refused(why)
    said = records(board, n)
    branch = next((s["branch"] for _, s in reversed(said) if s.get("branch")), None)
    if board.state(issue) == "todo":
        board.move(issue, "in_progress")
    token = uuid.uuid4().hex[:12]
    say(board, n, {"kind": "claim", "token": token, "after": said[-1][0]["id"] if said else 0, "files": sorted(set(files)),
                   **({"by": by} if by else {}),
                   **({"asked": asked.strip()} if asked else {})}, "Being built by an agent." + (f"\n\n_{by}_" if by else ""))
    # two agents may have asked together: the comments written first keep the places
    after, mine = settled(board, n)
    first = [c["token"] for c in after[:cfg["at_once"]]]
    if not mine:
        give_back(board, n, "dropped", "The claim could not be read back.", branch)
        raise Refused(f"GitHub does not show the claim on #{n}, so it was given back: claim it again in a minute")
    if mine["token"] != token:
        raise Refused(f"another agent took #{n} a moment before: take the next one")
    if token not in first:
        give_back(board, n, "dropped", "Another build took the last place a moment before.", branch)
        raise Refused("another build took the last place a moment before")
    return brief(board, issue, branch)


def brief(board: flow.Board, issue: dict, branch: str | None) -> dict:
    """What the builder works from: the issue, and the comments of who can write to the repository. Nobody else's words."""
    comments = [c for c in board.pages(f"/issues/{issue['number']}/comments")]
    ours = [c for c in comments if can_write(board, c) and not MARK.match(c.get("body") or "")]
    return {"issue": issue["number"], "title": issue["title"], "risk": (tag(issue, "risk") or "").lower() or None,
            "body": issue.get("body") or "", "comments": [{"by": c["user"]["login"], "text": c["body"]} for c in ours],
            "left_out": sum(not can_write(board, c) for c in comments), "go_on_from_branch": branch}


def give_back(board: flow.Board, n: int, kind: str, text: str, branch: str | None) -> None:
    say(board, n, {"kind": kind, **({"branch": branch} if branch else {})}, text + (f"\n\n`{branch}`" if branch else ""))
    board.move(board.call("GET", f"/issues/{n}"), "todo")


def mine_now(board: flow.Board, n: int) -> dict:
    c = held(board, board.call("GET", f"/issues/{n}"), records(board, n))
    if not c:
        raise Refused(f"#{n} is not being built: `claim` it first. If you had, somebody took it back: stop, and read the issue")
    return c


def add_files(board: flow.Board, n: int, files: list) -> str:
    c = mine_now(board, n)
    if why := clash(set(files), at_work(board), n):
        raise Refused(why)
    if new := sorted(set(files) - c["files"]):
        say(board, n, {"kind": "files", "files": new}, "Files this work changes:" + "".join(f"\n- `{x}`" for x in new))
    return "go on"


def finishes(board: flow.Board, pr: dict) -> int:
    found = [int(k) for k, whole in flow.named(pr, "github", set()).items() if whole]
    if len(found) != 1:
        raise Refused(f"the pull request has to finish one issue, with `Closes #N` in its description; it names {len(found)}")
    return found[0]


def readings(board: flow.Board, p: int, since: str) -> list[dict]:
    """The verdicts given since the issue was taken: what was said before the user's answer is settled."""
    return [s for c, s in records(board, p) if s.get("kind") == "review" and c["created_at"] >= since]


def review(board: flow.Board, p: int, sha: str, verdict: str, text: str, by: str | None) -> str:
    pr = board.call("GET", f"/pulls/{p}")
    if pr["state"] != "open":
        raise Refused(f"pull request {p} is not open")
    if len(sha) < 7 or not pr["head"]["sha"].startswith(sha):
        raise Refused(f"the last commit is {pr['head']['sha'][:12]}, not {sha[:12]}: read what changed, then record that one")
    if not text.strip():
        raise Refused("say what was checked, or what is wrong and where")
    n = finishes(board, pr)
    since = mine_now(board, n)["since"]
    title = {"ok": "Second agent: yes", "no": "Second agent: to correct", "rules": "Second agent: a rule of the product changes"}[verdict]
    say(board, p, {"kind": "review", "sha": pr["head"]["sha"], "verdict": verdict, **({"by": by} if by else {})},
        f"**{title}**\n\n{text.strip()}" + (f"\n\n_{by}_" if by else ""))
    issue = board.call("GET", f"/issues/{n}")
    if not pr.get("draft") and board.state(issue) == "in_progress":
        board.move(issue, "in_review")   # whoever opened it may have forgotten the board
    if verdict == "ok":
        return "ok: `ready` says what is left"
    if verdict == "rules":
        return f"nobody asked for that rule: `stop {n}` with the question for the user"
    noes = sum(s["verdict"] == "no" for s in readings(board, p, since))
    return (f"correct it, then a new reading ({noes} of {ROUNDS} corrections)" if noes <= ROUNDS else
            f"corrected {ROUNDS} times and still refused: `stop {n}`, and tell the user what does not come together")


def checks(board: flow.Board, sha: str) -> tuple[list, list, int]:
    """(red, still running, how many passed). The door's own check is not counted: it comes after."""
    red, running, green = [], [], 0
    page = 1
    while True:
        got = board.call("GET", f"/commits/{sha}/check-runs?per_page=100&page={page}")["check_runs"]
        for r in got:
            if r["name"] == "door":
                continue
            if r["status"] != "completed":
                running.append(r["name"])
            elif r["conclusion"] in BAD:
                red.append(r["name"])
            elif r["conclusion"] == "success":
                green += 1
        if len(got) < 100:
            break
        page += 1
    for s in board.call("GET", f"/commits/{sha}/status")["statuses"]:
        if s["context"] == "door":
            continue
        if s["state"] == "success":
            green += 1
        else:
            (running if s["state"] == "pending" else red).append(s["context"])
    return red, running, green


def ready(board: flow.Board, p: int) -> str:
    pr = board.call("GET", f"/pulls/{p}")
    if pr["state"] != "open":
        raise Refused(f"pull request {p} is not open")
    n = finishes(board, pr)
    since, sha, left = mine_now(board, n)["since"], pr["head"]["sha"], []
    if pr["base"]["ref"] not in {board.call("GET", "")["default_branch"], "develop"}:
        left.append(f"it goes into {pr['base']['ref']}, not where the work goes")
    if pr.get("draft"):
        left.append("it is a draft")
    if pr.get("mergeable") is False:
        left.append("it conflicts with its base")
    red, running, green = checks(board, sha)
    if red:
        left.append("red: " + ", ".join(red))
    if running:
        left.append("still running: " + ", ".join(running))
    if not green and not running:
        left.append("no check has tested this commit")
    said = [s for s in readings(board, p, since) if s.get("sha") == sha]
    if not said:
        left.append("no second agent has read the last commit")
    elif said[-1]["verdict"] != "ok":
        left.append(f"the second agent said `{said[-1]['verdict']}`")
    if left:
        raise Refused(f"pull request {p} is not finished: " + "; ".join(left))
    if at_default(board, DOOR).get("mode") == "on":
        return f"finished. The door judges and merges pull request {p}: do not merge it"
    return f"finished. The user merges pull request {p}: give them the link and one line on what it does. Do not merge it"


def setup(root: Path, on: bool, at_once: int, words: str) -> str:
    if not words.strip():
        raise Refused("--user-said: their words, as they said them")
    if at_once < 1:
        raise Refused("--at-once is a number from 1")
    path = root / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"mode": "on" if on else "off", "at_once": at_once, "user_said": words.strip()}, indent=2,
                               ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{CONFIG} written, {'on' if on else 'off'}. It counts once it is on the default branch: the user merges that pull request"


def main(argv: list[str] | None = None, api=flow.gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo", help="OWNER/NAME (default: meta.json#tracker.project.repo)")
    sub = ap.add_subparsers(dest="op", required=True)
    c = {name: sub.add_parser(name) for name in ("next", "claim", "files", "review", "ready", "stop", "drop", "setup")}
    for name in ("claim", "files", "review", "ready", "stop", "drop"):
        c[name].add_argument("number", type=int)
    c["claim"].add_argument("--files", nargs="+", default=[])
    c["claim"].add_argument("--user-asked", help="their words, when they asked for this issue by number")
    c["files"].add_argument("--files", nargs="+", required=True)
    c["review"].add_argument("--sha", required=True)
    c["review"].add_argument("--verdict", choices=("ok", "no", "rules"), required=True)
    c["review"].add_argument("--text-file", type=Path, required=True)
    for name in ("claim", "review"):
        c[name].add_argument("--by", help="level:agent/model/effort, as it really ran")
    c["stop"].add_argument("--waits-for", required=True, help="the question for the user, or what is missing and by when")
    c["drop"].add_argument("--text", required=True, help="what is done and the next step")
    for name in ("stop", "drop"):
        c[name].add_argument("--branch")
    c["setup"].add_argument("--on", action="store_true")
    c["setup"].add_argument("--at-once", type=int, default=AT_ONCE)
    c["setup"].add_argument("--user-said", required=True)
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    repo = a.repo or (tracker.get("project") or {}).get("repo")
    if tracker.get("provider") != "github" or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("this works on GitHub issues only, for now: meta.json#tracker.provider, and the repository (--repo OWNER/NAME)", file=sys.stderr)
        return 2
    board, today = flow.Board(repo, api), datetime.now(timezone.utc).strftime("%Y-%m-%d")
    label = ((meta.get("scrum") or {}).get("states") or {}).get("blocked_label") or "blocked"
    try:
        if a.op == "next":
            out: object = queue(board, a.root, meta, today)
        elif a.op == "claim":
            out = claim(board, a.root, meta, a.number, a.files, a.by, a.user_asked, today)
        elif a.op == "files":
            out = add_files(board, a.number, a.files)
        elif a.op == "review":
            out = review(board, a.number, a.sha, a.verdict, a.text_file.read_text(encoding="utf-8"), a.by)
        elif a.op == "ready":
            out = ready(board, a.number)
        elif a.op == "setup":
            out = setup(a.root, a.on, a.at_once, a.user_said)
        else:
            mine_now(board, a.number)
            if a.op == "stop":
                flow.block(board, a.number, a.waits_for, label)   # the question first: a stop with no reason helps nobody
                give_back(board, a.number, "stopped", "Stopped: it needs an answer.", a.branch)
            else:
                give_back(board, a.number, "dropped", a.text, a.branch)
            out = f"#{a.number} given back"
        print(out if isinstance(out, str) else json.dumps(out, indent=2, ensure_ascii=False))
    except Refused as e:
        print(e, file=sys.stderr)
        return 3
    except (RuntimeError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
