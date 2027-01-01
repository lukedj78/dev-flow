#!/usr/bin/env python3
"""build.py — the planned issues of the sprint, handed to the agents that build them. GitHub only.

    build.py <root> next                                  what can be built now, in order, and why the rest cannot (reads only)
    build.py <root> claim 12 [--files F …] [--by …]       take it: the lock, the board, and the brief to work from
    build.py <root> claim 12 --user-asked "…" --past-stage 66      the user, told that the stage #66 has no yes yet, wants it anyway
    build.py <root> claim 12 --proposals "…"              the issue still holds proposals: how each one was settled
    build.py <root> files 12 --files F …                  what the work is going to change: refused when another build is on it
    build.py <root> review 40 --sha C --verdict ok|no|rules --text-file F    the second agent's reading of commit C
    build.py <root> ready 40                              is the pull request finished, and who merges it; then its place is free
    build.py <root> stop 12 --waits-for "…" [--branch B]  it needs the user: blocked, with the question; the place is free
    build.py <root> stop 12 --not-begun --waits-for "…"   the same before `claim`: it needs something this machine cannot reach
    build.py <root> drop 12 --text "…" [--branch B]       given back: another agent goes on from that branch
    build.py <root> setup [--on] [--at-once 1] [--a-night 3] [--night-total 5] --user-said "…"    writes .github/feature-build.json

Off until the user says so: without `"mode": "on"` in `.github/feature-build.json`, on the default branch, `claim` takes only an issue
the user asked for by number (`--user-asked "<their words>"`). It never merges: that is the door's, or the user's.
With BUG_TRIAGE_UNATTENDED=1 (a run that starts by itself) `--user-asked` is refused, and only `a_night` issues are begun, `night_total` with the bugs.

Everything is on the issue and the pull request, as a comment, so it holds for any agent. A comment counts only when somebody who can
write to the repository, or its own workflow, made it. Needs `gh` logged in and the `scrum` skill next to this one. Stdlib only.
Exit 0 done, 1 GitHub refused, 2 missing input, 3 a rule said no and the message says why.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scrum" / "scripts"))
try:
    import flow
    import meta_io
    from backlog import TOO_BIG, tag
    from ready import can_write, has_criteria, proposals, waits_for
except ImportError as e:
    sys.exit(f"feature-build works on the board of the `scrum` skill, not installed next to this one ({e})")

Refused = flow.Refused
CONFIG = ".github/feature-build.json"
DOOR = ".github/door.json"
PERMISSION = ".github/git-flow/agent-merges.json"   # the user's, for what is built with nobody there. git-flow judges it, and its limits
AT_ONCE, ROUNDS = 1, 2   # one issue at a time; two corrections after the first reading
WAITING = 3              # finished pull requests that may wait for their merge before no new work begins
TOTAL = 5                # with the bugs fixed that night, which come first (`night_total`)
NIGHT = 3                # issues begun in one run with nobody there (`a_night`)
LATE = (1, 2, 3, 5, 9)   # seconds between one look and the next at a list that GitHub updates late
MARK = re.compile(r"\A<!-- feature-build (\{.*?\}) -->")
FIX = re.compile(r'\A<!-- bug-triage \{[^\n]*"kind": "claim"')   # bug-fix/scripts/turns.py
WHERE = {"en": {"claim": "the pull request", "ok": "the merge; a second agent has read it and said yes", "no": "the corrections a second agent asked for",
                "dropped": "an agent that goes on from where the last one stopped"},
         "it": {"claim": "la pull request", "ok": "l'unione; un secondo agente l'ha riletta e ha detto sì", "no": "le correzioni chieste da un secondo agente",
                "dropped": "un agente che riprenda da dove si è fermato l'ultimo"}}
BAD = ("failure", "timed_out", "cancelled", "action_required", "stale", "startup_failure")


def config(board: flow.Board) -> dict:
    got = flow.at_default(board, CONFIG)
    out = {"on": got.get("mode") == "on", "at_once": got.get("at_once", AT_ONCE), "a_night": got.get("a_night", NIGHT), "night_total": got.get("night_total", TOTAL)}
    for key in ("at_once", "a_night", "night_total"):
        if not isinstance(out[key], int) or isinstance(out[key], bool) or out[key] < 1:
            raise Refused(f"{CONFIG}: {key} is a number from 1")
    return out


def unattended() -> bool:
    return os.environ.get("BUG_TRIAGE_UNATTENDED") == "1"


def tonight(board: flow.Board) -> int:
    """How many issues the runs with nobody there have begun in the last twelve hours, finished or not."""
    since = (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return sum(any(s.get("kind") == "claim" and s.get("night") and c["created_at"] >= since for c, s in records(board, i["number"]))
               for i in board.pages(f"/issues?state=all&since={since}") if not i.get("pull_request"))


def fixes_tonight(board: flow.Board) -> int:
    """The bugs taken by the job that fixes with nobody there: one night has one limit, for the user's plan and for what they find in the morning."""
    since = (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return sum(any(c["created_at"] >= since and (c.get("user") or {}).get("login") == "github-actions[bot]" and FIX.match(c.get("body") or "")
                   for c in board.pages(f"/issues/{i['number']}/comments"))
               for i in board.pages(f"/issues?state=all&since={since}") if not i.get("pull_request"))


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


def tell(board: flow.Board, n: int, meta: dict, step: str = "", decision: str = "", pr: int | None = None) -> None:
    """The issue says where it stands. The step itself is done: when this fails, say so and go on."""
    words = flow.lang(meta)
    try:
        flow.say(board, n, words, WHERE[words].get(step, ""), decision, pr)
    except (Refused, RuntimeError) as e:
        print(f"the status comment on #{n} was not written: {e}", file=sys.stderr)


def held(board: flow.Board, issue: dict, said: list) -> dict | None:
    """The claim that holds the issue now. Back in Todo (stopped, given back, reopened by the tester), nobody holds it."""
    if board.state(issue) not in ("in_progress", "in_review"):
        return None
    claim = None
    for c, s in said:
        if s.get("kind") == "claim" and (not claim or s.get("after", 0) >= claim["id"]):   # of two written together the first holds
            claim = {"issue": issue["number"], "id": c["id"], "since": c["created_at"], "token": s.get("token"),
                     "finished": None, "after_stage": None, "merged": False, "files": set(s.get("files") or [])}
        elif s.get("kind") in ("stopped", "dropped"):
            claim = None
        elif s.get("kind") == "files" and claim:
            claim["files"] |= set(s.get("files") or [])
        elif s.get("kind") == "finished" and claim:
            claim["finished"], claim["after_stage"], sha = s.get("pr"), s.get("after_stage"), s.get("sha")
        elif s.get("kind") == "again" and claim:
            claim["finished"] = None
    if claim and claim["finished"]:   # true of that commit only, and until somebody closes or merges it
        pr = board.call("GET", f"/pulls/{claim['finished']}")
        claim["merged"] = bool(pr.get("merged_at"))
        said_no = [s for _, s in records(board, claim["finished"]) if s.get("kind") == "review" and s.get("sha") == sha][-1:]
        if not claim["merged"] and (pr["state"] != "open" or pr["head"]["sha"] != sha or (said_no and said_no[0]["verdict"] != "ok")):
            claim["finished"] = None
    return claim


def at_work(board: flow.Board, also: dict | None = None) -> list[dict]:
    """The claims that nobody has merged or given back, oldest first: they hold their files, and until `ready` a place too. `also`: an issue just read by itself, which GitHub's list may not show yet."""
    seen: dict[int, dict] = {also["number"]: also} if also else {}
    for label, _ in flow.LABELS.values():
        for i in board.pages(f"/issues?state=open&labels={label.replace(' ', '%20')}"):
            if not i.get("pull_request"):
                seen.setdefault(i["number"], i)
    found = [held(board, i, records(board, n)) for n, i in seen.items()]
    return sorted((c for c in found if c and not c["merged"]), key=lambda c: c["id"])


def places(working: list[dict]) -> list[dict]:
    return [c for c in working if not c["finished"]]


def full(board: flow.Board, cfg: dict, working: list[dict]) -> str | None:
    """Why nothing new begins now. A finished pull request frees its place: only too many of them, all waiting, stop the work."""
    building, waiting = places(working), [c for c in working if c["finished"]]
    if len(building) >= cfg["at_once"]:
        return (f"{', '.join('#%d' % c['issue'] for c in building)} being built, and the project runs {cfg['at_once']} at once "
                f"(`at_once` in {CONFIG}): finish that first")
    if len(waiting) >= WAITING:
        return (f"{len(waiting)} finished pull requests wait for their merge ({', '.join('#%d' % c['finished'] for c in waiting)}): "
                "more would only grow old. They come first")
    if unattended() and (begun := tonight(board)) >= cfg["a_night"]:
        return f"{begun} issues begun tonight, the most for one night (`a_night` in {CONFIG}): end here, with the summary"
    if unattended() and begun + (fixes := fixes_tonight(board)) >= cfg["night_total"]:
        return f"{fixes} bugs and {begun} issues begun tonight, the most for one night (`night_total` in {CONFIG}): end here, with the summary"
    return None


def why_not(board: flow.Board, issue: dict, open_ones: dict, meta: dict, told: int | None = None) -> str | None:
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
    if flow.DECIDE[0] in names:
        return "waits for a decision: the question is in its status comment"
    if why := flow.past_stage(board, issue, told):
        return why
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
    if flow.in_testing(issue):
        return "merged: the tester has it"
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
        # An author who cannot write can change the title at any time, and whoever reads this list has a shell: they get the number only.
        row = {"issue": i["number"], "title": i["title"] if can_write(board, i) else None, "priority": tag(i, "priority"), "risk": (tag(i, "risk") or "").lower() or None}
        open_ = [] if why else proposals(i.get("body") or "")
        (skipped if why else take).append({**row, **({"why": why} if why else {}), **({"proposals": open_} if open_ else {})})
    late, stage = sprint["due_on"][:10] < today, flow.stage_before(board, sprint["number"])
    return {"mode": "on" if cfg["on"] else "off", "sprint": sprint["title"],
            **({"sprint_is_over": "close it with `scrum` before taking new work"} if late else {}),
            **({"stage_waits": {"stage": f"#{stage['number']}", "question": stage["title"], "answer": stage["answer"] or "none yet"}} if stage else {}),
            "at_once": cfg["at_once"], "free_places": 0 if (stop := full(board, cfg, working)) else cfg["at_once"] - len(places(working)),
            **({"nothing_new": stop} if stop else {}),
            "being_built": [{"issue": c["issue"], "since": c["since"], "files": sorted(c["files"])} for c in places(working)],
            "wait_for_the_merge": [{"issue": c["issue"], "pr": c["finished"], "files": sorted(c["files"])} for c in working if c["finished"]],
            "take": take, "skipped": skipped}


def clash(files: set, working: list[dict], n: int) -> str | None:
    for c in working:
        if c["issue"] != n and (both := files & c["files"]):
            return f"#{c['issue']} {'has changed' if c['finished'] else 'is changing'} {', '.join(sorted(both))} too: this one waits for its merge"
    return None


def settled(board: flow.Board, n: int) -> tuple[list[dict], dict | None]:
    """(every claim not merged yet, the one on this issue), read when GitHub shows what was just written. Its list by label comes
    some seconds late (seen 2026-12-29), and a second agent's claim would be as late: so wait for this one to be in the list."""
    for pause in (*LATE, None):
        listed = at_work(board)
        if pause is None or any(c["issue"] == n for c in listed):
            break
        time.sleep(pause)
    after = at_work(board, board.call("GET", f"/issues/{n}"))
    return after, next((c for c in after if c["issue"] == n), None)


def claim(board: flow.Board, root: Path, meta: dict, n: int, files: list, by: str | None, asked: str | None, today: str, told: int | None = None,
          settled_: str | None = None) -> dict:
    cfg = config(board)
    if unattended() and asked is not None:
        raise Refused("--user-asked in a run with nobody there (BUG_TRIAGE_UNATTENDED): it takes what `next` gives")
    if told and not (asked or "").strip():
        raise Refused("--past-stage goes with --user-asked: what they said after you told them that the stage has no yes")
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
    passed = told if told and flow.past_stage(board, issue) else None
    if why := why_not(board, issue, open_issues(board), meta, told):
        raise Refused(f"#{n}: {why}")
    if (open_ := proposals(issue.get("body") or "")) and not (settled_ or "").strip():
        raise Refused(f"#{n} holds choices that are only proposed:" + "".join(f"\n  - {x}" for x in open_) + "\nOne that a user would notice is the user's: "
                      f"`stop {n} --not-begun --waits-for \"<all of them in one question, with your recommendation>\"`. Nobody would notice any of them, or the user has "
                      "answered: `claim` again with --proposals \"<for each one, whose choice it is and what it is>\"")
    working = at_work(board)
    if stop := full(board, cfg, working):
        raise Refused(stop)
    if why := clash(set(files), working, n):
        raise Refused(why)
    said = records(board, n)
    branch = next((s["branch"] for _, s in reversed(said) if s.get("branch")), None)
    if board.state(issue) == "todo":
        board.move(issue, "in_progress")
    token = uuid.uuid4().hex[:12]
    say(board, n, {"kind": "claim", "token": token, "after": said[-1][0]["id"] if said else 0, "files": sorted(set(files)),
                   **({"by": by} if by else {}), **({"night": True} if unattended() else {}),
                   **({"proposals": settled_.strip()} if open_ else {}), **({"asked": asked.strip()} if asked else {}), **({"past_stage": passed} if passed else {})},
        "Being built by an agent." + (f" The user asked for it before the answer to the stage #{passed}." if passed else "")
        + (f"\n\nWhat the issue only proposed: {settled_.strip()}" if open_ else "") + (f"\n\n_{by}_" if by else ""))
    # two agents may have asked together: the comments written first keep the places
    after, mine = settled(board, n)
    first = [c["token"] for c in places(after)[:cfg["at_once"]]]
    if not mine:
        give_back(board, n, "dropped", "The claim could not be read back.", branch)
        raise Refused(f"GitHub does not show the claim on #{n}, so it was given back: claim it again in a minute")
    if mine["token"] != token:
        raise Refused(f"another agent took #{n} a moment before: take the next one")
    if token not in first:
        give_back(board, n, "dropped", "Another build took the last place a moment before.", branch)
        raise Refused("another build took the last place a moment before")
    if unattended() and (begun := tonight(board)) > cfg["a_night"]:
        give_back(board, n, "dropped", "Another run began the last issue of the night a moment before.", branch)
        raise Refused(f"{begun} issues begun tonight, one more than `a_night` in {CONFIG}: end here")
    tell(board, n, meta, "claim")
    return brief(board, issue, branch)


def brief(board: flow.Board, issue: dict, branch: str | None) -> dict:
    """What the builder works from: the issue, and the comments of who can write to the repository. Nobody else's words."""
    comments = [c for c in board.pages(f"/issues/{issue['number']}/comments")]
    ours = [c for c in comments if can_write(board, c) and not MARK.match(c.get("body") or "") and not flow.STATUS.match(c.get("body") or "")]
    return {"issue": issue["number"], "title": issue["title"], "risk": (tag(issue, "risk") or "").lower() or None,
            "body": issue.get("body") or "", "comments": [{"by": c["user"]["login"], "text": c["body"]} for c in ours],
            **({"proposals": open_} if (open_ := proposals(issue.get("body") or "")) else {}),
            "left_out": sum(not can_write(board, c) for c in comments), "go_on_from_branch": branch}


def give_back(board: flow.Board, n: int, kind: str, text: str, branch: str | None) -> None:
    say(board, n, {"kind": kind, **({"branch": branch} if branch else {})}, text + (f"\n\n`{branch}`" if branch else ""))
    board.move(board.call("GET", f"/issues/{n}"), "todo")


def mine_now(board: flow.Board, n: int) -> dict:
    c = held(board, board.call("GET", f"/issues/{n}"), records(board, n))
    if not c:
        raise Refused(f"#{n} is not being built: `claim` it first. If you had, somebody took it back: stop, and read the issue")
    return c


def not_begun(board: flow.Board, n: int) -> None:
    """Nobody is on it, so it can be stopped without taking it first: no place, no issue of the night, no claim that says it was being built."""
    issue = board.call("GET", f"/issues/{n}")
    if issue["state"] != "open" or issue.get("pull_request") or flow.in_testing(issue):
        raise Refused(f"#{n} is not an issue to build")
    if held(board, issue, records(board, n)) or board.state(issue) != "todo":
        raise Refused(f"#{n} is being worked on: only who has it stops it, without --not-begun")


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


def review(board: flow.Board, meta: dict, p: int, sha: str, verdict: str, text: str, by: str | None) -> str:
    pr = board.call("GET", f"/pulls/{p}")
    if pr["state"] != "open":
        raise Refused(f"pull request {p} is not open")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):   # a few characters can be made to match by another commit
        raise Refused("--sha wants the whole commit, 40 characters, as `git rev-parse HEAD` gives it where it was read")
    old = pr["head"]["sha"] != sha
    if old and (verdict == "ok" or not any(c["sha"] == sha for c in board.pages(f"/pulls/{p}/commits"))):   # a refusal stays true of what was read, a yes does not
        raise Refused(f"the last commit is {pr['head']['sha'][:12]}, not {sha[:12]}: read what changed, then record that one"
                      + ("" if verdict == "ok" else ". A `no` or `rules` can be of an older commit, when the pull request has it"))
    if not text.strip():
        raise Refused("say what was checked, or what is wrong and where")
    n = finishes(board, pr)
    since = mine_now(board, n)["since"]
    title = {"ok": "Second agent: yes", "no": "Second agent: to correct", "rules": "Second agent: a rule of the product changes"}[verdict]
    say(board, p, {"kind": "review", "sha": sha, "verdict": verdict, **({"by": by} if by else {})},
        f"**{title}**" + (f" (of `{sha[:12]}`, not the last commit)" if old else "") + f"\n\n{text.strip()}" + (f"\n\n_{by}_" if by else ""))
    issue = board.call("GET", f"/issues/{n}")
    if not pr.get("draft") and board.state(issue) == "in_progress":
        board.move(issue, "in_review")   # whoever opened it may have forgotten the board
    if verdict != "rules" and not old:   # then comes `stop`, with the question
        tell(board, n, meta, verdict, pr=p)
    if verdict == "ok":
        return "ok: `ready` says what is left"
    if verdict == "rules":
        return f"nobody asked for that rule: `stop {n}` with the question for the user"
    noes = sum(s["verdict"] == "no" for s in readings(board, p, since))
    return (f"recorded on {sha[:12]}: what came after it still wants its reading ({noes} of {ROUNDS} corrections)" if old and noes <= ROUNDS else
            f"correct it, then a new reading ({noes} of {ROUNDS} corrections)" if noes <= ROUNDS else
            f"corrected {ROUNDS} times and still refused: `stop {n}`, and tell the user what does not come together")


def unstarted(board: flow.Board, run: dict) -> str | None:
    """Why GitHub never started this check: red, and nothing was tested. A job that did start has steps, whatever it says of itself."""
    if run["conclusion"] != "failure" or not (run.get("output") or {}).get("annotations_count"):
        return None
    try:
        if board.call("GET", f"/actions/jobs/{run['id']}").get("steps"):
            return None
        said = [a.get("message") or "" for a in board.call("GET", f"/check-runs/{run['id']}/annotations")]
    except RuntimeError:
        return None   # it stays red
    # our words: a job can write GitHub's itself
    return "a payment of the account failed, or its spending limit is reached." if any(x.startswith("The job was not started because") for x in said) else None


def runs_here(flow_cfg: dict | None, base: str, private: bool) -> bool:
    """git-flow's `checks_here`: a private project whose checks `gitflow.py` runs, because GitHub may start none. Never with nobody there: that run holds
    keys, and the code of a pull request must not run beside them."""
    return bool(flow_cfg and flow_cfg.get("checks_here") and private and base == flow_cfg.get("develop", "develop") and not unattended())


def tried(root: Path, repo: str, n: int, sha: str) -> str | None:
    """Why the project's checks, run now on this commit merged with its base, are not a yes. None: they passed."""
    script = root / ".github" / "git-flow" / "gitflow.py"
    if not script.is_file():
        return f"{script} is not there: run this in a clone of the project, up to date"
    r = subprocess.run([sys.executable, str(script), "try", "--repo", repo, "--pr", str(n), "--sha", sha], cwd=root, capture_output=True, text=True)
    if r.returncode == 0:
        return None
    said = (r.stdout + r.stderr).strip()
    return ("git-flow's copy in the project is older than version 21: `gitflow.py setup`, then the user merges it" if "invalid choice: 'try'" in said else
            "the project's checks, run here, gave no yes:\n" + "\n".join(said.splitlines()[-40:]))


def checks(board: flow.Board, p: int, sha: str, here: bool = False) -> tuple[list, list, int]:
    """(red, still running, how many passed). The door's own check is not counted: it comes after.
    `here`: the caller runs the project's checks itself, so one that GitHub never started is not red."""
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
                why = unstarted(board, r)
                if why and here:
                    continue
                red.append(r["name"] + (f" (GitHub never started it: {why} Nothing to correct in the code: tell the user, then re-run it)" if why else ""))
            elif r["conclusion"] == "success":
                green += 1
        if len(got) < 100:
            break
        page += 1
    for s in flow.statuses(lambda path: board.api("GET", path), board.repo, p, sha):
        if s["context"] == "door":
            continue
        if s["state"] == "success":
            green += 1
        else:
            (running if s["state"] == "pending" else red).append(s["context"])
    return red, running, green


def waits_at(board: flow.Board, issue: dict) -> int | None:
    """The stage without a yes that this work is past. Of an issue in no sprint nobody can say on which side it is: any stage that waits holds it."""
    sprint = (issue.get("milestone") or {}).get("number")
    if sprint is None:
        return next((s["number"] for s in flow.stages(board) if s["answer"] != "yes"), None)
    s = flow.stage_before(board, sprint)
    return s["number"] if s else None


def ready(board: flow.Board, p: int, root: Path | None = None) -> str:
    pr = board.call("GET", f"/pulls/{p}")
    if pr["state"] != "open":
        raise Refused(f"pull request {p} is not open")
    n = finishes(board, pr)
    mine = mine_now(board, n)
    since, sha, left = mine["since"], pr["head"]["sha"], []
    # The door merges only into the branch the work goes to: elsewhere a draft is just unfinished.
    door = (flow.at_default(board, DOOR).get("mode") == "on"
            and pr["base"]["ref"] == flow.at_default(board, ".github/git-flow/config.json").get("develop", "develop"))
    git_flow = flow.at_default(board, ".github/git-flow/config.json") if not door else {}
    here = bool(root and git_flow.get("checks_here")) and runs_here(git_flow, pr["base"]["ref"], board.call("GET", "").get("private") is True)
    if pr["base"]["ref"] not in {board.call("GET", "")["default_branch"], "develop"}:
        left.append(f"it goes into {pr['base']['ref']}, not where the work goes")
    if pr.get("draft") and not door:
        left.append("it is a draft")
    if pr.get("mergeable") is False:
        left.append("it conflicts with its base")
    red, running, green = checks(board, p, sha, here)
    if red:
        left.append("red: " + ", ".join(red))
    if running:
        left.append("still running: " + ", ".join(running))
    if not green and not running and not here:
        left.append("no check has tested this commit")
    checked = len(left)   # up to here what the door sees and waits for by itself
    said = [s for s in readings(board, p, since) if s.get("sha") == sha]
    if not said:
        left.append("no second agent has read the last commit")
    elif said[-1]["verdict"] != "ok":
        left.append(f"the second agent said `{said[-1]['verdict']}`")
    if not mine["files"]:
        left.append(f"nobody said which files it changes, and the next issue has to keep off them: `files {n} --files …`")
    if here and not left and (why := tried(root, board.repo, p, sha)):   # last, because it takes minutes
        left.append(why)
    if left:
        if mine["finished"] == p:
            say(board, n, {"kind": "again", "pr": p}, f"#{p} is not finished any more: " + "; ".join(left))
        raise Refused(f"pull request {p} is not finished: " + "; ".join(left)
                      + (". It is not a draft, and the door merges it as soon as its checks pass: make it a draft again now "
                         f"(`gh pr ready {p} --undo`, or the tool you have)" if door and not pr.get("draft") and len(left) > checked else ""))
    issue = board.call("GET", f"/issues/{n}")
    stage = waits_at(board, issue)
    if mine["finished"] != p or mine["after_stage"] != stage:
        say(board, n, {"kind": "finished", "pr": p, "sha": sha, **({"after_stage": stage} if stage else {})},
            f"#{p} is finished and waits for its merge: the next issue can begin.")
    if board.state(issue) == "in_progress":
        board.move(issue, "in_review")   # a draft was work in progress until now
    if door and pr.get("draft"):
        return (f"finished. Take pull request {p} out of draft now (`gh pr ready {p}`, or the tool you have): the door then judges and merges it. "
                "Do not merge it, take the next issue")
    if door:
        return f"finished. The door judges and merges pull request {p}: do not merge it, take the next issue"
    if git_flow and git_flow.get("merges", "agent") == "agent" and flow.at_default(board, PERMISSION):
        if not stage:
            return (f"finished. The user gave their permission for what is built with nobody there ({PERMISSION}): merge pull request {p} with "
                    f"`python3 .github/git-flow/gitflow.py merge --repo {board.repo} --pr {p} --by-permission`. It looks at the limits of the permission itself. When it refuses "
                    "for one of them, the user merges it: give them the link and the reason, and take the next issue")
        return (f"finished. The user merges pull request {p}: #{n} is held by the stage #{stage}, which has no yes, and their permission does not pass it. "
                "Give them the link and one line on what it does. Do not merge it, and do not wait: take the next issue")
    # two rules that look like one: git-flow's is for work done with the user there
    why = " git-flow lets an agent merge (`\"merges\": \"agent\"`), but not this: nobody was there while it was built." if (
        git_flow and git_flow.get("merges", "agent") == "agent") else ""
    if here:
        return (f"finished: its checks passed here, and GitHub ran none. The user decides on pull request {p}.{why} Give them the link and one line on what it does. After their yes to "
                f"this one: `python3 .github/git-flow/gitflow.py merge --repo {board.repo} --pr {p} --yes \"<their words>\"`, which runs the checks again on what is there then. "
                "The Merge button on the page checks nothing: say so. Do not wait: take the next issue")
    return (f"finished. The user merges pull request {p}.{why} Give them the link and one line on what it does. Do not merge it, "
            "and do not wait: take the next issue")


def setup(root: Path, on: bool, at_once: int, words: str, a_night: int = NIGHT, night_total: int = TOTAL) -> str:
    if not words.strip():
        raise Refused("--user-said: their words, as they said them")
    if min(at_once, a_night, night_total) < 1:
        raise Refused("--at-once, --a-night and --night-total are numbers from 1")
    if unattended():
        raise Refused("the user turns it on or off, and nobody is there now")
    path = root / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"mode": "on" if on else "off", "at_once": at_once, "a_night": a_night, "night_total": night_total, "user_said": words.strip()}, indent=2,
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
    c["claim"].add_argument("--past-stage", type=int, metavar="N", help="with --user-asked: the stage they were told of, and want this issue anyway")
    c["claim"].add_argument("--proposals", metavar="TEXT", help="how each choice that the issue only proposes was settled: a detail nobody would notice, or the user's answer")
    c["files"].add_argument("--files", nargs="+", required=True)
    c["review"].add_argument("--sha", required=True)
    c["review"].add_argument("--verdict", choices=("ok", "no", "rules"), required=True)
    c["review"].add_argument("--text-file", type=Path, required=True)
    for name in ("claim", "review"):
        c[name].add_argument("--by", help="level:agent/model/effort, as it really ran")
    c["stop"].add_argument("--waits-for", required=True, help="the question for the user, or what is missing and by when")
    c["drop"].add_argument("--text", required=True, help="what is done and the next step")
    c["stop"].add_argument("--not-begun", action="store_true", help="nobody claimed it: block it with the question, and nothing else")
    for name in ("stop", "drop"):
        c[name].add_argument("--branch")
    c["setup"].add_argument("--on", action="store_true")
    c["setup"].add_argument("--at-once", type=int, default=AT_ONCE)
    c["setup"].add_argument("--a-night", type=int, default=NIGHT, help="issues begun in one run that starts by itself")
    c["setup"].add_argument("--night-total", type=int, default=TOTAL, help="the same, with the bugs fixed that night: they come first")
    c["setup"].add_argument("--user-said", required=True)
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    repo = a.repo or (tracker.get("project") or {}).get("repo")
    if tracker.get("provider") != "github" or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("this works on GitHub issues only, for now: meta.json#tracker.provider, and the repository (--repo OWNER/NAME)", file=sys.stderr)
        return 2
    board, today = flow.Board(repo, api).of_project(meta), datetime.now(timezone.utc).strftime("%Y-%m-%d")
    label = ((meta.get("scrum") or {}).get("states") or {}).get("blocked_label") or "blocked"
    try:
        if a.op == "next":
            out: object = queue(board, a.root, meta, today)
        elif a.op == "claim":
            out = claim(board, a.root, meta, a.number, a.files, a.by, a.user_asked, today, a.past_stage, a.proposals)
        elif a.op == "files":
            out = add_files(board, a.number, a.files)
        elif a.op == "review":
            out = review(board, meta, a.number, a.sha, a.verdict, a.text_file.read_text(encoding="utf-8"), a.by)
        elif a.op == "ready":
            out = ready(board, a.number, a.root)
        elif a.op == "setup":
            out = setup(a.root, a.on, a.at_once, a.user_said, a.a_night, a.night_total)
        elif a.op == "stop" and a.not_begun:
            not_begun(board, a.number)
            flow.block(board, a.number, a.waits_for, label)
            tell(board, a.number, meta, decision=a.waits_for)
            out = f"#{a.number} waits for the user: take the next one"
        else:
            mine_now(board, a.number)
            if a.op == "stop":
                flow.block(board, a.number, a.waits_for, label)   # the question first: a stop with no reason helps nobody
                give_back(board, a.number, "stopped", "Stopped: it needs an answer.", a.branch)
                tell(board, a.number, meta, decision=a.waits_for)
            else:
                give_back(board, a.number, "dropped", a.text, a.branch)
                tell(board, a.number, meta, "dropped")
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
