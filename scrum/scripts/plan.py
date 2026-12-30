#!/usr/bin/env python3
"""plan.py — GitHub: the next sprint, proposed by an agent and decided by the user.

    plan.py <root> [--repo O/N] propose [--velocity 20]                     what would go in, in which order and why; writes nothing
    plan.py <root> [--repo O/N] propose --goal "Pay by card" [--notes-file F] [--ideas-file F] --post     the same, on an issue, for the user to read
    plan.py <root> [--repo O/N] rule --user-said "…" [--ask]       from now on bugs and decided features enter by themselves, or ask again
    plan.py <root> [--repo O/N] start --goal "…" [--notes-file F] [--ideas-file F]     with that rule: the sprint, now; the ideas on an issue
    plan.py <root> [--repo O/N] apply 40 --user-said "yes, without 12" [--without 12] [--add 15]     after their yes: the milestone and its issues
    plan.py <root> [--repo O/N] refresh [--apply]      with that rule: the planning of the sprint planned ahead, now (check --apply does it as it begins)
    plan.py <root> [--repo O/N] stage --after 4 --question "…" [--who "…"]       a stage: after milestone 4 the work goes on only with the user's yes
    plan.py <root> [--repo O/N] stage-answer 66 --user-said "…" [--no]           their answer to it

First what the current sprint leaves open, then serious bugs (outside the target), then the backlog by priority, up to what the last
sprints finished. **Every sprint has this planning, also one planned ahead at Setup** (the user's rule, 2026-12-30): then its own issues come first,
what does not fit moves to the sprint after it, and what is left of the room takes the work decided since, then the first issues of that sprint. What is left out is named with its reason. A proposal holds nothing: no milestone, no label on the issues it names.
**What enters a sprint is the user's**: `apply` needs their words, and refuses in a run with nobody there (BUG_TRIAGE_UNATTENDED=1).
`start` needs their standing words, in `.github/next-sprint.json` on the default branch, and takes only judged bugs and features of `tasks.md`.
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
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow  # noqa: E402
import issue_times  # noqa: E402
import meta_io  # noqa: E402
import project_state  # noqa: E402
import ready  # noqa: E402
import sprint_history  # noqa: E402
import tasks_file  # noqa: E402
from backlog import TOO_BIG, tag  # noqa: E402

TEXT = {
    "en": {"title": "Proposal: {}", "intro": "**{goal}**\n\nFrom {start} to {end}. {n} issues, {sum} {unit} out of {target} ({source}).",
           "points": "points", "issues": "issues", "in": "Goes in, in this order", "out": "Stays out", "notes": "To know", "ideas": "Ideas to approve",
           "idea_title": "Ideas after {}", "ask_alone": "The sprint has started with these issues, as you asked. **The ideas wait for you**: say which ones you want "
                                                                 "to the agent you work with. Closing this issue means none.",
           "ask_only": "No decided work is left, so no sprint has started. **Say which ideas you want, or something else, to the agent you work with.** "
                       "Closing this issue means none.",
           "idea_note": "Nobody has decided these and no issue exists: they fill the room that is left. Say which ones you want.",
           "ask": "Nothing has moved. **Say yes, or what to change, to the agent you work with**: it creates the sprint and puts these issues in it. "
                  "Closing this issue means no.",
           "limit": "The last day is a limit: the sprint closes as soon as its goal is reached.",
           "times": "At the times measured on the last {n} issues it is about {t} of work, and {e} from start to end with pauses and answers.",
           "history": "the average of the last sprints that had enough work: {}", "current": "what the current sprint has finished so far", "given": "the project's number",
           "carried": "already started or planned, not finished", "bug": "a serious bug ({}), outside the count", "first": "#{} waits for it",
           "priority": "priority {}", "none": "no priority", "guess": "the project's guess, until a sprint has finished",
           "planned": "planned for this sprint", "started": "already begun", "forward": "brought forward from the sprint after", "moves": "moves to {}",
           "backlog": "the backlog"},
    "it": {"title": "Proposta: {}", "intro": "**{goal}**\n\nDal {start} al {end}. {n} issue, {sum} {unit} su {target} ({source}).",
           "points": "punti", "issues": "issue", "in": "Entra, in quest'ordine", "out": "Resta fuori", "notes": "Da sapere", "ideas": "Idee da approvare",
           "idea_title": "Idee dopo {}", "ask_alone": "Lo sprint è cominciato con queste issue, come hai chiesto. **Le idee aspettano te**: di' quali vuoi "
                                                               "all'agente con cui lavori. Chiudere questa issue vuol dire nessuna.",
           "ask_only": "Non resta lavoro già deciso, quindi non è cominciato nessuno sprint. **Di' quali idee vuoi, o altro, all'agente con cui lavori.** "
                       "Chiudere questa issue vuol dire nessuna.",
           "idea_note": "Queste non le ha ancora decise nessuno e non c'è una issue: servono a riempire il posto che resta. Di' quali vuoi.",
           "ask": "Non si è mosso niente. **Di' sì, o che cosa cambiare, all'agente con cui lavori**: crea lui lo sprint e ci mette queste issue. "
                  "Chiudere questa issue vuol dire no.",
           "limit": "L'ultimo giorno è un limite: lo sprint si chiude appena l'obiettivo è raggiunto.",
           "times": "Ai tempi misurati sulle ultime {n} issue sono circa {t} di lavoro, e {e} dall'inizio alla fine con pause e risposte.",
           "history": "la media degli ultimi sprint con abbastanza lavoro: {}", "current": "quanto ha finito finora lo sprint in corso", "given": "il numero del progetto",
           "carried": "già cominciata o prevista, non finita", "bug": "un bug serio ({}), fuori dal conto", "first": "la aspetta la #{}",
           "priority": "priorità {}", "none": "senza priorità", "guess": "l'ipotesi del progetto, finché uno sprint non è finito",
           "planned": "prevista per questo sprint", "started": "già cominciata", "forward": "anticipata dallo sprint dopo", "moves": "passa a {}",
           "backlog": "il backlog"}}
STAGE = {
    "en": {"title": "Stage after {s}: {q}", "body": "**{q}**\n\nThe sprints after **{s}** begin only after your yes. Say yes, or no, to the agent you work "
                                                     "with: closing this issue says nothing.\n\nWho decides: {who}."},
    "it": {"title": "Tappa dopo {s}: {q}", "body": "**{q}**\n\nGli sprint dopo **{s}** cominciano solo dopo il tuo sì. Di' sì, o no, all'agente con cui "
                                                    "lavori: chiudere questa issue non dice niente.\n\nChi decide: {who}."}}
OUT = {
    "en": {"blocked": "blocked", "question": "waits for the user's answer to a question", "size": "too big, {} points: to split first", "criteria": "no acceptance criteria", "estimate": "no estimate",
           "undecided": "not in `tasks.md`: nobody has decided it",
           "outside": "written by somebody who cannot write to the repository", "untriaged": "a bug nobody has judged yet", "minor": "a minor bug (S4)",
           "after": "comes after {}, which is not in", "full": "does not fit: {} points"},
    "it": {"blocked": "bloccata", "question": "aspetta una risposta a una domanda", "size": "troppo grande, {} punti: prima va divisa", "criteria": "senza criteri di accettazione", "estimate": "senza stima",
           "undecided": "non è in `tasks.md`: nessuno l'ha ancora decisa",
           "outside": "scritta da chi non può scrivere nel progetto", "untriaged": "un bug che nessuno ha ancora giudicato", "minor": "un bug minore (S4)",
           "after": "viene dopo {}, che non entra", "full": "non ci sta: {} punti"}}


def capacity(history: dict, given: int | None, guess: int | None = None) -> tuple[float, tuple]:
    """(how much fits, where the number comes from). `given` is the user's for this sprint; then the sprints that finished; then the
    project's guess (`scrum.velocity_target`, written at Setup), which the first real number replaces. With nothing, the user says it."""
    if given:
        return given, ("given",)
    done = [s["done"] for s in sprint_history.usual(history["sprints"])[0]]
    if done:
        return round(sum(done) / len(done)), ("history", len(done))
    if guess:
        return guess, ("guess",)
    now = next((s["done"] for s in reversed(history["sprints"]) if s["state"] == "active"), 0)
    if now:
        return now, ("current",)
    raise flow.Refused("no sprint has finished anything yet, so nobody knows how much fits: ask the user, then --velocity N")


def written_order(root: Path) -> dict[int, int]:
    path = root / ".workflow" / "sprints.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return {int(x): k for k, x in reversed(list(enumerate(re.findall(r"(?<![\w/])#(\d+)\b", text))))}


def choose(board: flow.Board, root: Path, meta: dict, current: int | None, target: float, by_points: bool,
           decided: set | None = None, planned: int | None = None, later: int | None = None) -> tuple[list, list]:
    """`decided`: the issues made from `tasks.md`, when nobody is asked. None: the user reads the list and decides.
    `planned`: the milestone of a sprint planned ahead, whose planning this is. Its issues come first; then the room takes the issues in no
    sprint, then those of `later`, the sprint after it. Its issues left out carry `planned` (they move on); those of `later` left out stay
    where they are and are not named."""
    scrum = meta.get("scrum") or {}
    blocked = str((scrum.get("states") or {}).get("blocked_label") or "blocked").lower()
    bug_label = str(scrum.get("bug_label") or "bug").lower()
    levels = {str(v).lower(): k for k, v in (scrum.get("severity_labels") or {}).items()}
    open_ones = {i["number"]: i for i in board.pages("/issues?state=open") if not i.get("pull_request")
                 and flow.PLAN_LABEL not in {x["name"].lower() for x in i["labels"]}}
    order, taken, out, waiting, used, group = written_order(root), {}, [], [], 0.0, {}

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
        taken[i["number"]] = {"issue": i["number"], "title": title(i), "points": weight(i) if counts else 0, "why": why,
                             "bug": bug_label in names(i) or level(i) is not None}

    def leave(i: dict, *why) -> None:
        out.append({"issue": i["number"], "title": title(i), "why": why, "planned": group.get(i["number"]) == 0})

    for i in open_ones.values():
        parts = (i.get("sub_issues_summary") or {}).get("total")
        held = (i.get("milestone") or {}).get("number")
        if held == current and current is not None:
            if not parts:
                take(i, ("carried",), counts=not flow.in_testing(i))   # merged: only the trial is left
        elif held == planned and planned is not None and not parts:
            if board.state(i) != "todo":
                take(i, ("started",), counts=not flow.in_testing(i))   # begun already: it is never moved
            else:
                group[i["number"]] = 0
        elif not i.get("milestone") and not parts and board.state(i) == "todo":
            group[i["number"]] = 1
        elif held == later and later is not None and not parts and board.state(i) == "todo":
            group[i["number"]] = 2
        if i["number"] in group:
            waiting.append(i)
    rank = lambda i: (group[i["number"]], tag(i, "priority") or "P9", order.get(i["number"], 10**6), i["number"])  # noqa: E731
    queue = []
    for i in sorted(waiting, key=rank):
        bug, body = bug_label in names(i) or level(i) is not None, (i.get("body") or "").replace("\r\n", "\n")
        points = sprint_history.points_of([x["name"] for x in i["labels"]])
        if blocked in names(i):
            leave(i, "blocked")
        elif flow.DECIDE[0] in names(i):
            leave(i, "question")
        elif bug and (not level(i) or "triage: to confirm" in names(i)):
            leave(i, "untriaged")
        elif bug and level(i) in ("S1", "S2"):
            take(i, ("bug", level(i)), counts=False)
        elif bug and level(i) == "S4":
            leave(i, "minor")
        elif not bug and not ready.can_write(board, i):
            leave(i, "outside")
        elif not bug and decided is not None and group[i["number"]] == 1 and i["number"] not in decided:   # one in a sprint was put there by the plan
            leave(i, "undecided")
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
        found = chain(n)
        if found is None:
            leave(i, "after", ", ".join(f"#{x}" for x in before[n] if x not in taken))
        elif used + (cost := sum(weight(able[x]) for x in found)) > target and used:
            leave(i, "full", f"{cost:g}")
        else:
            for x in found:
                take(able[x], ("first", n) if x != n else ("planned",) if group[x] == 0 else ("forward",) if group[x] == 2
                     else ("priority", tag(i, "priority")) if tag(i, "priority") else ("none",))
    return list(taken.values()), [o for o in out if o["issue"] not in taken and group.get(o["issue"]) != 2]


def decided(board: flow.Board) -> set[int]:
    """The issues of `tasks.md`, read on the default branch: `bug-fix` and the door leave a change to this file to the user."""
    tracker = flow.at_default(board, ".workflow/meta.json").get("tracker") or {}
    now = tasks_file.tasks(flow.text_at_default(board, tasks_file.TASKS) or "")   # a task cut or gone since is not decided any more
    return {int(m[1]) for k, x in (tracker.get("issue_map") or {}).items()
            if k in now and not now[k]["cut"] and (m := re.fullmatch(r"#(\d+)", str(x)))}


def decided_work(board: flow.Board, root: Path, meta: dict) -> list:
    """The features nobody has planned yet. A bug alone starts no sprint: `bug-fix` takes it, sprint or not."""
    return [r for r in choose(board, root, meta, None, float("inf"), True, decided(board))[0] if not r["bug"]]


def refresh(board: flow.Board, root: Path, meta: dict, sprint: dict, later: dict | None, apply: bool) -> dict:
    """With the user's standing yes, the planning of a sprint planned ahead, as it begins: its issues up to what fits, what does not fit to
    the sprint after it (`later`, else the backlog), the room to the work decided since and the judged bugs, then to the first issues of
    `later`. Nothing begun is moved, and nothing leaves the decided work: taking work out is the user's."""
    scrum = meta.get("scrum") or {}
    history = sprint_history.github(board, int(scrum.get("cadence_weeks") or 2), datetime.now(timezone.utc), str((scrum.get("states") or {}).get("blocked_label") or "blocked"))
    try:
        target, source = capacity(history, None, scrum.get("velocity_target"))
    except flow.Refused:
        return {"kept_as_planned": "nobody knows how much fits yet"}
    rows, out = choose(board, root, meta, None, target, history["unit"] == "points", decided(board), sprint["number"], later and later["number"])
    if not any(r["why"][0] in ("planned", "started", "first") for r in rows) and any(o["planned"] for o in out):
        return {"kept_as_planned": "no issue of it is ready (criteria, estimate, what it waits for): its planning needs a person"}
    held = {i["number"] for i in board.pages(f"/issues?milestone={sprint['number']}&state=open")}
    added = [r["issue"] for r in rows if r["issue"] not in held]
    moved = [o for o in out if o["planned"]]
    for n in added if apply else []:
        board.call("PATCH", f"/issues/{n}", {"milestone": sprint["number"]})
    for o in moved if apply else []:
        board.call("PATCH", f"/issues/{o['issue']}", {"milestone": later and later["number"]})
    unit = TEXT["en"]["points" if history["unit"] == "points" else "issues"]
    return {"fits": f"{target:g} {unit}, {TEXT['en'][source[0]].format(*source[1:])}", "added": [f"#{n}" for n in added],
            "moved_later": [{"issue": f"#{o['issue']}", "to": later["title"] if later else "the backlog", "why": OUT["en"][o["why"][0]].format(*o["why"][1:])}
                            for o in moved]}


def propose(board: flow.Board, root: Path, meta: dict, today: date, goal: str | None, given: int | None, notes: str, lang: str,
            ideas: str = "", alone: bool = False) -> dict:
    scrum = meta.get("scrum") or {}
    weeks = int(scrum.get("cadence_weeks") or 2)
    running, nxt, later = flow.ahead(board) if not alone else (None, None, None)
    if nxt:   # planned at Setup: this is its planning
        last = current = running
    else:
        last, later = flow.last_sprint(board), None
        current = last if last and last["state"] == "open" else None
    history = sprint_history.github(board, weeks, datetime.now(timezone.utc), str((scrum.get("states") or {}).get("blocked_label") or "blocked"))
    by_points = history["unit"] == "points"
    target, source = capacity(history, given, scrum.get("velocity_target"))
    rows, out = choose(board, root, meta, current["number"] if current else None, target, by_points, decided(board) if alone else None,
                       nxt and nxt["number"], later and later["number"])
    if alone and all(r["bug"] for r in rows):
        rows = []   # bugs run beside the sprints: with nothing else there is no sprint to make
    if not rows and not ideas.strip():
        raise flow.Refused("nothing can be planned: " + ("the backlog is empty" if not out else
                           "every issue left lacks something (" + "; ".join(f"#{o['issue']} {OUT['en'][o['why'][0]].format(*o['why'][1:])}" for o in out[:8]) + ")")
                           + ". Ideas of yours, for the user to approve: --ideas-file")
    number = max([int(m) for x in board.pages("/milestones?state=all") for m in re.findall(r"^sprint\s+(\d+)", x["title"], re.I)] or [0]) + 1
    if nxt:
        number = int(m.group(1)) if (m := re.match(r"sprint\s+(\d+)", nxt["title"], re.I)) else None
    # with the work done nobody waits for the last day
    start = max(today, date.fromisoformat(last["due_on"][:10]) + timedelta(days=1)) if last and not flow.finished(board, last) else today
    end = start + timedelta(days=7 * weeks - 1)
    name = f"Sprint {number}" + (f" — {goal.strip()}" if goal else "") if not nxt or goal and number else nxt["title"]
    t, o = TEXT[lang], OUT[lang]
    items = project_state.described(history["items"], scrum, {})
    known = {i["number"]: i for i in ({**i, "number": int(raw["key"][1:])} for i, raw in zip(items, history["items"]))}
    ahead = issue_times.forecast(items, [s["name"] for s in history["sprints"]], [known.get(r["issue"], r) for r in rows if not r["bug"]],
                                 datetime.now(timezone.utc))
    pace = [t["times"].format(n=ahead["measured"], t=issue_times.lasts(ahead["work"], lang), e=issue_times.lasts(ahead["hours"], lang))] if ahead else []
    goes = t["moves"].format(later["title"] if later else t["backlog"])
    line = lambda r, text: f"- #{r['issue']}{r['title']}: {text}" + (f" → {goes}" if r.get("planned") else "")  # noqa: E731
    say = lambda r: t[r["why"][0]].format(*r["why"][1:]) + (f", {r['points']:g} {t['points']}" if r["points"] and by_points else "")  # noqa: E731
    head = [t["intro"].format(goal=name, start=start, end=end, n=len(rows), sum=f"{sum(r['points'] for r in rows):g}",
                              unit=t["points" if by_points else "issues"], target=f"{target:g}", source=t[source[0]].format(*source[1:])),
            "", " ".join([*pace, t["limit"]]), "", f"## {t['in']}", "", *(f"{k}. #{r['issue']}{r['title']}: {say(r)}" for k, r in enumerate(rows, 1))]
    body = "\n".join([*(head if rows else []),
                      *(["", f"## {t['out']}", "", *(line(r, o[r["why"][0]].format(*r["why"][1:])) for r in out)] if out else []),
                      *(["", f"## {t['ideas']}", "", t["idea_note"], "", ideas.strip()] if ideas.strip() else []),
                      *(["", f"## {t['notes']}", "", notes.strip()] if notes.strip() else []),
                      "", t["ask" if not alone else "ask_alone" if rows else "ask_only"]]).strip()
    state = {"after": last["number"] if last else None, "name": name, "start": start.isoformat(), "due": end.isoformat(), "issues": [r["issue"] for r in rows],
             **({"only_ideas": True} if alone and not rows else {}),
             **({"milestone": nxt["number"], "later": later and later["number"], "moved": [o["issue"] for o in out if o["planned"]]} if nxt else {})}
    room = target - sum(r["points"] for r in rows)
    return {"title": t["idea_title"].format(last["title"]) if alone and last else t["title"].format(name), "state": state, "body": body,
            "room": f"{room:g} {TEXT['en']['points' if by_points else 'issues']} of {target:g} are free" if room >= target / 4 else ""}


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


def fill(board: flow.Board, plan: dict, numbers: list[int], today: date) -> dict:
    """The milestone, made if it is not there, with these issues in it. A sprint planned ahead keeps its own, and what moves on leaves it."""
    if plan.get("milestone"):
        sprint = board.call("GET", f"/milestones/{plan['milestone']}")
        if sprint["state"] != "open":
            raise flow.Refused(f"{sprint['title']} is closed")
        if sprint["title"] != plan["name"]:   # the goal was said again at its planning
            sprint = board.call("PATCH", f"/milestones/{sprint['number']}", {"title": plan["name"]})
        due = sprint["due_on"][:10]
    else:
        same = next((x for x in board.pages("/milestones?state=all") if x["title"] == plan["name"]), None)
        if same and same["state"] != "open":
            raise flow.Refused(f"{plan['name']} exists and is closed")
        late = max((today - date.fromisoformat(plan["start"])).days, 0) if plan.get("start") else 0   # a late yes does not shorten the sprint
        due = (date.fromisoformat(plan["due"]) + timedelta(days=late)).isoformat()
        sprint = same or board.call("POST", "/milestones", {"title": plan["name"], "due_on": f"{due}T00:00:00Z"})
    moved, stay, skipped, later = [], [], [], []
    for x in plan.get("moved") or []:
        i = board.call("GET", f"/issues/{x}")
        if i["state"] == "open" and (i.get("milestone") or {}).get("number") == sprint["number"] and board.state(i) == "todo" and x not in numbers:
            board.call("PATCH", f"/issues/{x}", {"milestone": plan.get("later")})
            later.append(x)
    for x in numbers:
        i = board.call("GET", f"/issues/{x}")
        held = (i.get("milestone") or {}).get("number")
        if i["state"] != "open" or i.get("pull_request"):
            skipped.append({"issue": x, "why": "no longer open"})
        elif held is not None and held == plan["after"]:
            stay.append(x)   # the sprint it is in may still finish it: `flow.py close-sprint --to` brings over what is left
        elif held not in (None, sprint["number"], plan.get("later")):
            skipped.append({"issue": x, "why": f"in another sprint, {i['milestone']['title']}"})
        else:
            if held != sprint["number"]:
                board.call("PATCH", f"/issues/{x}", {"milestone": sprint["number"]})
            moved.append(x)
    old = next((x for x in board.pages("/milestones?state=open") if x["number"] == plan["after"]), None)
    begin = ("it begins as soon as the running sprint is done: flow.py check --apply; " if old and not flow.finished(board, old) else
             "flow.py check --apply begins it now; ") if plan.get("milestone") else \
            f"close the finished one: flow.py close-sprint {old['number']} --to {sprint['number']}; " if old and flow.finished(board, old) else ""
    return {"sprint": plan["name"], "milestone": sprint["number"], "ends": (sprint.get("due_on") or due)[:10], "in_order": moved, "with_the_close_of_the_current_one": stay,
            "skipped": skipped, **({"moved_later": later} if plan.get("milestone") else {}),
            "next": begin + ("then " if begin else "") + "write the sprint in .workflow/sprints.md in this order, then its test book (references/planning.md)"}


def apply(board: flow.Board, n: int, said: str, without: list[int], add: list[int], today: date) -> dict:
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
    if stage := flow.stage_holds(board, plan["after"]):
        raise flow.Refused(f"the stage #{stage['number']} comes first: ask the user its question, then plan.py stage-answer")
    if unknown := set(without) - set(plan["issues"]):
        raise flow.Refused("not in the proposal: " + ", ".join(f"#{x}" for x in sorted(unknown)))
    if not add and not set(plan["issues"]) - set(without):
        raise flow.Refused("no issue is left to put in it: write the ideas the user chose as issues first, then --add")
    got = fill(board, plan, [*(k for k in plan["issues"] if k not in without), *(k for k in add if k not in plan["issues"])], today)
    board.call("POST", f"/issues/{n}/comments",
               {"body": f"**{plan['name']}**: " + ", ".join(f"#{x}" for x in [*got["in_order"], *got["with_the_close_of_the_current_one"]]) + f"\n\n> {said.strip()}"})
    mark = json.dumps({**plan, "yes": today.isoformat()}, sort_keys=True, ensure_ascii=False).replace(">", "\\u003e")
    board.call("PATCH", f"/issues/{n}", {"state": "closed", "state_reason": "completed", "body": f"<!-- sprint-plan {mark} -->" + issue["body"][m.end():]})
    return got


def start(board: flow.Board, root: Path, meta: dict, today: date, goal: str, given: int | None, notes: str, lang: str, ideas: str) -> dict:
    """With the user's standing yes: the decided work enters now, the ideas wait on an issue."""
    if not flow.starts_alone(board):
        raise flow.Refused(f"the user has not said that a sprint starts by itself ({flow.PLAN_RULE} on the default branch): propose --post")
    last = flow.last_sprint(board)
    if not last or not flow.ending(board, last, today.isoformat()):
        raise flow.Refused("no sprint is ending: the first one, and one that begins while another has work left, are the user's")
    if stage := flow.stage_holds(board, last["number"]):
        raise flow.Refused(f"the stage #{stage['number']} waits for the user's answer: no sprint begins after {last['title']} before their yes")
    if no := [p["number"] for p in flow.plans(board) if p["after"] == last["number"] and not p["only_ideas"]]:
        raise flow.Refused(f"#{no[0]} already proposed this sprint: the user's answer to it counts")
    plan = propose(board, root, meta, today, goal, given, notes, lang, ideas, alone=True)
    got = fill(board, plan["state"], plan["state"]["issues"], today) if plan["state"]["issues"] else {"sprint": None}
    if ideas.strip():
        got["ideas"] = post(board, plan)
    if got["sprint"] and last["state"] == "open" and flow.finished(board, last):
        got["closed"] = flow.close_sprint(board, last["number"], got["milestone"])
        got["next"] = got["next"].split("; then ")[-1]
    return {**got, "room": plan["room"]}


def stage(board: flow.Board, after: int, question: str, who: str, lang: str) -> str:
    """After this sprint the work goes on only with the user's yes: one issue holds the question. Written again, it is the same issue."""
    if not question.strip():
        raise flow.Refused("--question: what the user decides at this stage, in the project's language")
    sprint = board.call("GET", f"/milestones/{after}")
    t = STAGE[lang]
    data = json.dumps({"after": after}, ensure_ascii=False).replace(">", "\\u003e")
    fields = {"title": t["title"].format(s=sprint["title"], q=question.strip()),
              "body": f"<!-- dev-flow:stage {data} -->\n" + t["body"].format(s=sprint["title"], q=question.strip(), who=who.strip() or "the user")}
    old = next((x for x in flow.stages(board) if x["after"] == after), None)
    if old and old["answer"]:
        raise flow.Refused(f"#{old['number']} was answered already ({old['answer']}): ask the user before a new stage after {sprint['title']}")
    if old:
        board.call("PATCH", f"/issues/{old['number']}", fields)
        return f"#{old['number']} updated"
    have = {x["name"].lower() for x in board.pages("/labels")}
    for name, color in ((flow.STAGE_LABEL, "0e8a16"), flow.DECIDE):
        if name not in have:
            board.call("POST", "/labels", {"name": name, "color": color})
    new = board.call("POST", "/issues", {**fields, "labels": [flow.STAGE_LABEL, flow.DECIDE[0]]})
    return f"#{new['number']} opened"


def stage_answer(board: flow.Board, n: int, said: str, no: bool) -> str:
    """The user's answer at a stage, in their words. Yes: the sprints after it begin, each after its planning. No: they wait, until the user
    says what follows: cancel them (`flow.py cancel-sprint`) or plan something else."""
    if os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":
        raise flow.Refused("nobody is here to answer: a stage passes only with the user's words")
    if not said.strip():
        raise flow.Refused("--user-said is the user's own words on this question")
    issue = board.call("GET", f"/issues/{n}")
    m = flow.STAGE_MARK.match(issue.get("body") or "")
    if not m or not ready.can_write(board, issue):
        raise flow.Refused(f"#{n} is not a stage of this project")
    data = {**json.loads(m.group(1)), "answer": "no" if no else "yes"}
    mark = json.dumps(data, ensure_ascii=False).replace(">", "\\u003e")
    board.call("POST", f"/issues/{n}/comments", {"body": ("**No**" if no else "**Yes**") + f"\n\n> {said.strip()}"})
    if flow.DECIDE[0] in {x["name"].lower() for x in issue["labels"]}:
        board.call("DELETE", f"/issues/{n}/labels/{quote(flow.DECIDE[0])}")
    board.call("PATCH", f"/issues/{n}", {"body": f"<!-- dev-flow:stage {mark} -->" + issue["body"][m.end():], "state": "closed",
                                          "state_reason": "not_planned" if no else "completed"})
    return (f"#{n}: no. The sprints after it wait: ask the user what follows, flow.py cancel-sprint or a new plan" if no else
            f"#{n}: yes. The sprint after it begins with its planning (references/planning.md)")


def rule(root: Path, words: str, ask: bool) -> str:
    if not words.strip():
        raise flow.Refused("--user-said: their words, as they said them")
    path = root / flow.PLAN_RULE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"decided_work": "asks" if ask else "starts", "user_said": words.strip()}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"{flow.PLAN_RULE} written. It counts once it is on the default branch: the user merges that pull request"


def main(argv: list[str] | None = None, api=flow.gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo")
    sub = ap.add_subparsers(dest="op", required=True)
    p = sub.add_parser("propose")
    p.add_argument("--post", action="store_true")
    b = sub.add_parser("start")
    for q, needed in ((p, False), (b, True)):
        q.add_argument("--goal", required=needed, help="what a user gets from this sprint, in a few words: it becomes the sprint's name")
        q.add_argument("--velocity", type=int, help="how much fits, when the user said it")
        q.add_argument("--notes-file", type=Path, help="what the user should know")
        q.add_argument("--ideas-file", type=Path, help="new work nobody has decided yet, for the user to approve: it is not in the sprint")
        q.add_argument("--lang", choices=tuple(TEXT), default="en")
    r = sub.add_parser("rule")
    r.add_argument("--user-said", required=True)
    r.add_argument("--ask", action="store_true", help="go back to asking before every sprint")
    y = sub.add_parser("apply")
    y.add_argument("number", type=int)
    y.add_argument("--user-said", required=True)
    y.add_argument("--without", type=int, nargs="+", default=[])
    y.add_argument("--add", type=int, nargs="+", default=[])
    f = sub.add_parser("refresh")
    f.add_argument("--apply", action="store_true", help="make the moves; without it, say them")
    g = sub.add_parser("stage")
    g.add_argument("--after", type=int, required=True, help="the milestone of the sprint the stage comes after")
    g.add_argument("--question", required=True, help="what the user decides there, in the project's language")
    g.add_argument("--who", default="", help="who decides, when it is not the user alone")
    g.add_argument("--lang", choices=tuple(TEXT), default="en")
    h = sub.add_parser("stage-answer")
    h.add_argument("number", type=int)
    h.add_argument("--user-said", required=True)
    h.add_argument("--no", action="store_true", help="the user said no")
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    repo = a.repo or (tracker.get("project") or {}).get("repo")
    if tracker.get("provider") != "github" or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("this plans GitHub milestones; on Linear and Jira: references/planning.md", file=sys.stderr)
        return 2
    board = flow.Board(repo, api).of_project(meta)
    try:
        if a.op == "apply":
            print(json.dumps(apply(board, a.number, a.user_said, a.without, a.add, datetime.now(timezone.utc).date()), indent=2, ensure_ascii=False))
            return 0
        if a.op == "rule":
            print(rule(a.root, a.user_said, a.ask))
            return 0
        if a.op == "stage":
            print(stage(board, a.after, a.question, a.who, a.lang))
            return 0
        if a.op == "stage-answer":
            print(stage_answer(board, a.number, a.user_said, a.no))
            return 0
        if a.op == "refresh":
            if not flow.starts_alone(board):
                raise flow.Refused("without the user's standing yes the planning is a proposal: propose --post")
            running, after, later = flow.ahead(board)
            if not after or (why := flow.may_begin(board, running["number"])):
                raise flow.Refused(why or "no sprint is planned ahead: propose, or start")
            print(json.dumps({"sprint": after["title"], **refresh(board, a.root, meta, after, later, a.apply)}, indent=2, ensure_ascii=False))
            return 0
        if a.op == "propose" and a.post and not (a.goal or "").strip():
            raise flow.Refused("--post needs --goal: a sprint is named by what it gives")
        notes = a.notes_file.read_text(encoding="utf-8") if a.notes_file else ""
        ideas = a.ideas_file.read_text(encoding="utf-8") if a.ideas_file else ""
        given = (a.goal, a.velocity, notes, a.lang, ideas)
        today = datetime.now(timezone.utc).date()
        if a.op == "start":
            print(json.dumps(start(board, a.root, meta, today, *given), indent=2, ensure_ascii=False))
            return 0
        plan = propose(board, a.root, meta, today, *given)
        print(post(board, plan) if a.post else f"{plan['title']}\n\n{plan['body']}")
        if plan["room"] and not a.ideas_file:
            print(f"{plan['room']}: ideas for the user to approve, --ideas-file (references/planning.md)", file=sys.stderr)
    except flow.Refused as err:
        print(err, file=sys.stderr)
        return 3
    except (RuntimeError, OSError) as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
