#!/usr/bin/env python3
"""plan.py — GitHub: the next sprint, proposed by an agent and decided by the user.

    plan.py <root> [--repo O/N] propose [--velocity 20]                     what would go in, in which order and why; writes nothing
    plan.py <root> [--repo O/N] propose --goal "Pay by card" [--notes-file F] --post     the same, on an issue, for the user to read
    plan.py <root> [--repo O/N] apply 40 --user-said "yes, without 12" [--without 12] [--add 15]     after their yes: the milestone and its issues

First what the current sprint leaves open, then serious bugs (outside the target), then the backlog by priority, up to what the last
sprints finished. What is left out is named with its reason. A proposal holds nothing: no milestone, no label on the issues it names.
**What enters a sprint is the user's**: `apply` needs their words, and refuses in a run with nobody there (BUG_TRIAGE_UNATTENDED=1).
Linear and Jira: references/planning.md. Needs `gh` logged in. Stdlib only. Exit codes are flow.py's.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow  # noqa: E402
import meta_io  # noqa: E402
import ready  # noqa: E402
import sprint_history  # noqa: E402
from backlog import TOO_BIG, tag  # noqa: E402

TEXT = {
    "en": {"title": "Proposal: {}", "intro": "**{goal}**\n\nFrom {start} to {end}. {n} issues, {sum} {unit} out of {target} ({source}).",
           "points": "points", "issues": "issues", "in": "Goes in, in this order", "out": "Stays out", "notes": "To know",
           "ask": "Nothing has moved. **Say yes, or what to change, to the agent you work with**: it creates the sprint and puts these issues in it. "
                  "Closing this issue means no.",
           "history": "the average of the last {} closed sprints", "current": "what the current sprint has finished so far", "given": "the project's number",
           "carried": "already started or planned, not finished", "bug": "a serious bug ({}), outside the count", "first": "#{} waits for it",
           "priority": "priority {}", "none": "no priority"},
    "it": {"title": "Proposta: {}", "intro": "**{goal}**\n\nDal {start} al {end}. {n} issue, {sum} {unit} su {target} ({source}).",
           "points": "punti", "issues": "issue", "in": "Entra, in quest'ordine", "out": "Resta fuori", "notes": "Da sapere",
           "ask": "Non si è mosso niente. **Di' sì, o che cosa cambiare, all'agente con cui lavori**: crea lui lo sprint e ci mette queste issue. "
                  "Chiudere questa issue vuol dire no.",
           "history": "la media degli ultimi {} sprint chiusi", "current": "quanto ha finito finora lo sprint in corso", "given": "il numero del progetto",
           "carried": "già cominciata o prevista, non finita", "bug": "un bug serio ({}), fuori dal conto", "first": "la aspetta la #{}",
           "priority": "priorità {}", "none": "senza priorità"}}
OUT = {
    "en": {"blocked": "blocked", "size": "too big, {} points: to split first", "criteria": "no acceptance criteria", "estimate": "no estimate",
           "outside": "written by somebody who cannot write to the repository", "untriaged": "a bug nobody has judged yet", "minor": "a minor bug (S4)",
           "after": "comes after {}, which is not in", "full": "does not fit: {} points"},
    "it": {"blocked": "bloccata", "size": "troppo grande, {} punti: prima va divisa", "criteria": "senza criteri di accettazione", "estimate": "senza stima",
           "outside": "scritta da chi non può scrivere nel progetto", "untriaged": "un bug che nessuno ha ancora giudicato", "minor": "un bug minore (S4)",
           "after": "viene dopo {}, che non entra", "full": "non ci sta: {} punti"}}


def capacity(history: dict, given: int | None) -> tuple[float, tuple]:
    """(how much fits, where the number comes from). Never a guess: with nothing to go by, the user says it."""
    if given:
        return given, ("given",)
    closed = [s for s in history["sprints"] if s["state"] == "closed"][-3:]
    done = [s["done"] for s in closed if s["done"]]
    if done:
        return round(sum(done) / len(done)), ("history", len(done))
    now = next((s["done"] for s in reversed(history["sprints"]) if s["state"] == "active"), 0)
    if now:
        return now, ("current",)
    raise flow.Refused("no sprint has finished anything yet, so nobody knows how much fits: ask the user, then --velocity N")


def written_order(root: Path) -> dict[int, int]:
    path = root / ".workflow" / "sprints.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return {int(x): k for k, x in reversed(list(enumerate(re.findall(r"(?<![\w/])#(\d+)\b", text))))}


def choose(board: flow.Board, root: Path, meta: dict, current: int | None, target: float, by_points: bool) -> tuple[list, list]:
    scrum = meta.get("scrum") or {}
    blocked = str((scrum.get("states") or {}).get("blocked_label") or "blocked").lower()
    bug_label = str(scrum.get("bug_label") or "bug").lower()
    levels = {str(v).lower(): k for k, v in (scrum.get("severity_labels") or {}).items()}
    open_ones = {i["number"]: i for i in board.pages("/issues?state=open") if not i.get("pull_request")
                 and flow.PLAN_LABEL not in {x["name"].lower() for x in i["labels"]}}
    order, taken, out, waiting, used = written_order(root), {}, [], [], 0.0

    def names(i: dict) -> set:
        return {x["name"].lower() for x in i["labels"]}

    def level(i: dict) -> str | None:
        return next((levels[x] for x in names(i) if x in levels), tag(i, "severity"))

    def weight(i: dict) -> float:
        points = sprint_history.points_of([x["name"] for x in i["labels"]])
        return (points if points is not None else 1) if by_points else 1   # a bug has no estimate

    def title(i: dict) -> str:   # a stranger's words do not enter a text that agents read as the project's: the number is enough
        return " " + i["title"] if ready.can_write(board, i) else ""

    def take(i: dict, why: tuple, counts: bool = True) -> None:
        nonlocal used
        used += weight(i) if counts else 0
        taken[i["number"]] = {"issue": i["number"], "title": title(i), "points": weight(i) if counts else 0, "why": why}

    def leave(i: dict, *why) -> None:
        out.append({"issue": i["number"], "title": title(i), "why": why})

    for i in open_ones.values():
        parts = (i.get("sub_issues_summary") or {}).get("total")
        if (i.get("milestone") or {}).get("number") == current and current is not None:
            if not parts:
                take(i, ("carried",))
        elif not i.get("milestone") and not parts and board.state(i) == "todo":
            waiting.append(i)
    rank = lambda i: (tag(i, "priority") or "P9", order.get(i["number"], 10**6), i["number"])  # noqa: E731
    queue = []
    for i in sorted(waiting, key=rank):
        bug, body = bug_label in names(i) or level(i) is not None, (i.get("body") or "").replace("\r\n", "\n")
        points = sprint_history.points_of([x["name"] for x in i["labels"]])
        if blocked in names(i):
            leave(i, "blocked")
        elif bug and (not level(i) or "triage: to confirm" in names(i)):
            leave(i, "untriaged")
        elif bug and level(i) in ("S1", "S2"):
            take(i, ("bug", level(i)), counts=False)
        elif bug and level(i) == "S4":
            leave(i, "minor")
        elif not bug and not ready.can_write(board, i):
            leave(i, "outside")
        elif not bug and not ready.has_criteria(body):
            leave(i, "criteria")
        elif not bug and points is None and by_points:
            leave(i, "estimate")
        elif (points or 0) >= TOO_BIG:
            leave(i, "size", f"{points:g}")
        else:
            queue.append(i)
    able = {i["number"]: i for i in queue}
    before = {n: ready.waits_for(board, i, open_ones) for n, i in able.items()}

    def chain(n: int, seen: tuple = ()) -> list[int] | None:
        """The issue with what it waits for in front, or None when one of those cannot go in."""
        if n in taken:
            return []
        if n not in able or n in seen:
            return None
        found: list[int] = []
        for x in before[n]:
            more = chain(x, (*seen, n))
            if more is None:
                return None
            found += [y for y in more if y not in found]
        return [*found, n]

    for i in queue:
        n = i["number"]
        if n in taken:
            continue
        group = chain(n)
        if group is None:
            leave(i, "after", ", ".join(f"#{x}" for x in before[n] if x not in taken))
        elif used + (cost := sum(weight(able[x]) for x in group)) > target and used:
            leave(i, "full", f"{cost:g}")
        else:
            for x in group:
                take(able[x], ("priority", tag(i, "priority")) if x == n and tag(i, "priority") else ("none",) if x == n else ("first", n))
    return list(taken.values()), [o for o in out if o["issue"] not in taken]


def propose(board: flow.Board, root: Path, meta: dict, today: date, goal: str | None, given: int | None, notes: str, lang: str) -> dict:
    scrum = meta.get("scrum") or {}
    weeks = int(scrum.get("cadence_weeks") or 2)
    last = flow.last_sprint(board)
    current = last if last and last["state"] == "open" else None
    history = sprint_history.github(board, weeks, datetime.now(timezone.utc))
    by_points = history["unit"] == "points"
    target, source = capacity(history, given or scrum.get("velocity_target"))
    rows, out = choose(board, root, meta, current["number"] if current else None, target, by_points)
    if not rows:
        raise flow.Refused("nothing can be planned: " + ("the backlog is empty" if not out else
                           "every issue left lacks something (" + "; ".join(f"#{o['issue']} {OUT['en'][o['why'][0]].format(*o['why'][1:])}" for o in out[:8]) + ")"))
    number = max([int(m) for x in board.pages("/milestones?state=all") for m in re.findall(r"^sprint\s+(\d+)", x["title"], re.I)] or [0]) + 1
    start = max(today, date.fromisoformat(last["due_on"][:10]) + timedelta(days=1)) if last else today
    end = start + timedelta(days=7 * weeks - 1)
    name = f"Sprint {number}" + (f" — {goal.strip()}" if goal else "")
    t, o = TEXT[lang], OUT[lang]
    line = lambda r, text: f"- #{r['issue']}{r['title']}: {text}"  # noqa: E731
    say = lambda r: t[r["why"][0]].format(*r["why"][1:]) + (f", {r['points']:g} {t['points']}" if r["points"] and by_points else "")  # noqa: E731
    body = "\n".join([t["intro"].format(goal=name, start=start, end=end, n=len(rows), sum=f"{sum(r['points'] for r in rows):g}",
                                         unit=t["points" if by_points else "issues"], target=f"{target:g}", source=t[source[0]].format(*source[1:])),
                      "", f"## {t['in']}", "", *(f"{k}. #{r['issue']}{r['title']}: {say(r)}" for k, r in enumerate(rows, 1)),
                      *(["", f"## {t['out']}", "", *(line(r, o[r["why"][0]].format(*r["why"][1:])) for r in out)] if out else []),
                      *(["", f"## {t['notes']}", "", notes.strip()] if notes.strip() else []), "", t["ask"]])
    state = {"after": last["number"] if last else None, "name": name, "due": end.isoformat(), "issues": [r["issue"] for r in rows]}
    return {"title": t["title"].format(name), "state": state, "body": body}


def post(board: flow.Board, plan: dict) -> str:
    """One open proposal for each sprint: written again, it is the same issue."""
    data = json.dumps(plan["state"], sort_keys=True, ensure_ascii=False).replace(">", "\\u003e")
    fields = {"title": plan["title"], "body": f"<!-- sprint-plan {data} -->\n{plan['body']}"}
    old = next((p for p in flow.plans(board) if p["state"] == "open"), None)
    if old:
        board.call("PATCH", f"/issues/{old['number']}", fields)
        return f"#{old['number']} updated"
    if flow.PLAN_LABEL not in {x["name"].lower() for x in board.pages("/labels")}:
        board.call("POST", "/labels", {"name": flow.PLAN_LABEL, "color": "c5def5"})
    new = board.call("POST", "/issues", {**fields, "labels": [flow.PLAN_LABEL]})
    return f"#{new['number']} opened"


def apply(board: flow.Board, n: int, said: str, without: list[int], add: list[int]) -> dict:
    if os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":
        raise flow.Refused("nobody is here to say yes: a sprint is planned only after the user's answer")
    if not said.strip():
        raise flow.Refused("--user-said is the user's own words on this proposal")
    issue = board.call("GET", f"/issues/{n}")
    m = flow.PLAN_MARK.match(issue.get("body") or "")
    if not m or not ready.can_write(board, issue):
        raise flow.Refused(f"#{n} is not a sprint proposal of this project")
    if issue["state"] != "open":
        raise flow.Refused(f"#{n} is closed: it was applied or refused. Propose again")
    plan = json.loads(m.group(1))
    if unknown := set(without) - set(plan["issues"]):
        raise flow.Refused("not in the proposal: " + ", ".join(f"#{x}" for x in sorted(unknown)))
    moved, stay, skipped = [], [], []
    same = next((x for x in board.pages("/milestones?state=all") if x["title"] == plan["name"]), None)
    if same and same["state"] != "open":
        raise flow.Refused(f"{plan['name']} exists and is closed")
    sprint = same or board.call("POST", "/milestones", {"title": plan["name"], "due_on": f"{plan['due']}T00:00:00Z"})
    for x in [*(k for k in plan["issues"] if k not in without), *(k for k in add if k not in plan["issues"])]:
        i = board.call("GET", f"/issues/{x}")
        held = (i.get("milestone") or {}).get("number")
        if i["state"] != "open" or i.get("pull_request"):
            skipped.append({"issue": x, "why": "no longer open"})
        elif held is not None and held == plan["after"]:
            stay.append(x)   # the sprint it is in may still finish it: `flow.py close-sprint --to` brings over what is left
        elif held not in (None, sprint["number"]):
            skipped.append({"issue": x, "why": f"in another sprint, {i['milestone']['title']}"})
        else:
            if held != sprint["number"]:
                board.call("PATCH", f"/issues/{x}", {"milestone": sprint["number"]})
            moved.append(x)
    board.call("POST", f"/issues/{n}/comments", {"body": f"**{plan['name']}**: " + ", ".join(f"#{x}" for x in [*moved, *stay]) + f"\n\n> {said.strip()}"})
    board.call("PATCH", f"/issues/{n}", {"state": "closed", "state_reason": "completed"})
    return {"sprint": plan["name"], "milestone": sprint["number"], "ends": plan["due"], "in_order": moved, "with_the_close_of_the_current_one": stay, "skipped": skipped,
            "next": "write the sprint in .workflow/sprints.md in this order, then its test book (references/planning.md)"}


def main(argv: list[str] | None = None, api=flow.gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo")
    sub = ap.add_subparsers(dest="op", required=True)
    p = sub.add_parser("propose")
    p.add_argument("--goal", help="what a user gets from this sprint, in a few words: it becomes the sprint's name")
    p.add_argument("--velocity", type=int, help="how much fits, when the user said it")
    p.add_argument("--notes-file", type=Path, help="what the user should know before answering")
    p.add_argument("--lang", choices=tuple(TEXT), default="en")
    p.add_argument("--post", action="store_true")
    y = sub.add_parser("apply")
    y.add_argument("number", type=int)
    y.add_argument("--user-said", required=True)
    y.add_argument("--without", type=int, nargs="+", default=[])
    y.add_argument("--add", type=int, nargs="+", default=[])
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    repo = a.repo or (tracker.get("project") or {}).get("repo")
    if tracker.get("provider") != "github" or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("this plans GitHub milestones; on Linear and Jira: references/planning.md", file=sys.stderr)
        return 2
    board = flow.Board(repo, api)
    try:
        if a.op == "apply":
            print(json.dumps(apply(board, a.number, a.user_said, a.without, a.add), indent=2, ensure_ascii=False))
            return 0
        if a.post and not (a.goal or "").strip():
            raise flow.Refused("--post needs --goal: a sprint is named by what it gives")
        notes = a.notes_file.read_text(encoding="utf-8") if a.notes_file else ""
        plan = propose(board, a.root, meta, datetime.now(timezone.utc).date(), a.goal, a.velocity, notes, a.lang)
        print(post(board, plan) if a.post else f"{plan['title']}\n\n{plan['body']}")
    except flow.Refused as err:
        print(err, file=sys.stderr)
        return 3
    except (RuntimeError, OSError) as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
