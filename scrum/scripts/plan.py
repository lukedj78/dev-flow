#!/usr/bin/env python3
"""plan.py — GitHub: the next sprint, proposed by an agent and decided by the user.

    plan.py <root> [--repo O/N] propose [--velocity 20]                     what would go in, in which order and why; writes nothing
    plan.py <root> [--repo O/N] propose --goal "Pay by card" [--notes-file F] [--ideas-file F] --post     the same, on an issue, for the user to read
    plan.py <root> [--repo O/N] rule --user-said "…" [--ask]       from now on bugs and decided features enter by themselves, or ask again
    plan.py <root> [--repo O/N] start --goal "…" [--notes-file F] [--ideas-file F]     with that rule: the sprint, now; the ideas on an issue
    plan.py <root> [--repo O/N] apply 40 --user-said "yes, without 12" [--without 12] [--add 15]     after their yes: the milestone and its issues
    plan.py <root> [--repo O/N] refresh [--apply]      with that rule: the planning of the sprint planned ahead, now (check --apply does it as it begins)
    plan.py <root> [--repo O/N] stage --after 4 --question "…" [--who "…"]       a stage: after milestone 4 the work goes on only with the user's yes
    plan.py <root> [--repo O/N] stage --after 4 --question "…" --replaces 35 [--free 41 42]     the same, in place of a stop made by hand on #35
    plan.py <root> [--repo O/N] stage-answer 66 --user-said "…" [--no]           their answer to it
    plan.py <root> [--repo O/N] dates [--first 2027-01-15] [--apply]     the last day back on the open sprints that lost it; without --apply, what would change
    plan.py <root> [--repo O/N] forecast [--write] [--lang it]      the sprints left, again, at the real velocity: when each version comes, against the first plan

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
           "backlog": "the backlog", "rest": "The rest of the plan", "rest_intro": "With your yes the sprints after this one follow, to the last, at {n} {u} a sprint:",
           "rest_move": "- #{i}: {a} → {b}", "rest_more": "- and {n} more moves", "rest_new": "- a new sprint: {s}", "rest_gone": "- {s} is no longer needed",
           "rest_stage": "- the stage #{i} comes after {s}", "rest_version": "- version {v}: {s}", "rest_same": "Nothing else moves.", "none": "no sprint",
           "bugs": "Open bugs, beside the sprints (the velocity holds the usual share of them): {}.", "no_bugs": "No open bug.", "unjudged": "not judged yet"},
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
           "backlog": "il backlog", "rest": "Il resto del piano", "rest_intro": "Con il tuo sì gli sprint dopo questo seguono, fino all'ultimo, con {n} {u} a sprint:",
           "rest_move": "- #{i}: {a} → {b}", "rest_more": "- e altri {n} spostamenti", "rest_new": "- uno sprint nuovo: {s}", "rest_gone": "- {s} non serve più",
           "rest_stage": "- la tappa #{i} viene dopo {s}", "rest_version": "- versione {v}: {s}", "rest_same": "Il resto non cambia.", "none": "nessuno sprint",
           "bugs": "Bug aperti, a fianco degli sprint (la velocity ne tiene già la parte solita): {}.", "no_bugs": "Nessun bug aperto.", "unjudged": "da giudicare"}}
STAGE = {
    "en": {"head": "Stages", "line": "- **After Sprint {n}** — {q} ({who} decides)", "sprint": "Sprint {n}", "user": "the user",
           "free": "No longer blocked: the stage #{new} holds the sprints after {s}.", "waits": "Waits for", "moved": "The question goes on in #{new}, which takes this issue's place.",
           "title": "Stage after {s}: {q}", "body": "**{q}**\n\nThe sprints after **{s}** begin only after your yes. Say yes, or no, to the agent you work "
                                                     "with: closing this issue says nothing.\n\nWho decides: {who}."},
    "it": {"head": "Tappe", "line": "- **Dopo lo Sprint {n}** — {q} (decide {who})", "sprint": "lo Sprint {n}", "user": "l'utente",
           "free": "Non è più bloccata: gli sprint dopo {s} li ferma la tappa #{new}.", "waits": "Aspetta", "moved": "La domanda continua nella #{new}, che prende il posto di questa issue.",
           "title": "Tappa dopo {s}: {q}", "body": "**{q}**\n\nGli sprint dopo **{s}** cominciano solo dopo il tuo sì. Di' sì, o no, all'agente con cui "
                                                    "lavori: chiudere questa issue non dice niente.\n\nChi decide: {who}."}}
OUT = {
    "en": {"blocked": "blocked", "question": "waits for the user's answer to a question", "size": "too big, {} points: to split first", "criteria": "no acceptance criteria", "estimate": "no estimate",
           "undecided": "not in `tasks.md`: nobody has decided it",
           "outside": "written by somebody who cannot write to the repository", "untriaged": "a bug nobody has judged yet", "minor": "a minor bug (S4)",
           "after": "comes after {}, which is not in", "full": "does not fit: {} points",
           "asks": "waits for the user's answer, so it takes no room. If the running sprint closes first, it comes along and goes on waiting",
           "stuck": "blocked, so it takes no room. If the running sprint closes first, it comes along and goes on waiting"},
    "it": {"blocked": "bloccata", "question": "aspetta una risposta a una domanda", "size": "troppo grande, {} punti: prima va divisa", "criteria": "senza criteri di accettazione", "estimate": "senza stima",
           "undecided": "non è in `tasks.md`: nessuno l'ha ancora decisa",
           "outside": "scritta da chi non può scrivere nel progetto", "untriaged": "un bug che nessuno ha ancora giudicato", "minor": "un bug minore (S4)",
           "after": "viene dopo {}, che non entra", "full": "non ci sta: {} punti",
           "asks": "aspetta una tua risposta, quindi non prende posto. Se lo sprint in corso si chiude prima, passa a questo e continua ad aspettare",
           "stuck": "bloccata, quindi non prende posto. Se lo sprint in corso si chiude prima, passa a questo e continua ad aspettare"}}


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


def sprints_md(root: Path | None) -> str:
    path = root / ".workflow" / "sprints.md" if root else None
    return path.read_text(encoding="utf-8") if path and path.is_file() else ""


LINK = re.compile(r"https?://[^\s<>\"'`\\|]+")


def links(board: flow.Board, issue: dict) -> list[str]:
    """The addresses outside the project that an issue names, for the agent to try before it is planned (references/planning.md §What comes
    from outside). Not those a stranger wrote: nobody opens them. Not the signature that Claude Code leaves under a text."""
    if not ready.can_write(board, issue):
        return []
    found = (x.rstrip(".,;:!?*_)]}") if "(" not in x else x.rstrip(".,;:!?*_]}") for x in LINK.findall(issue.get("body") or ""))
    inside = re.compile(rf"https?://(?:github\.com/{re.escape(board.repo)}(?:[/#?]|$)|localhost\b|127\.0\.0\.1\b"
                        r"|claude\.ai/code(?:[/#?]|$)|claude\.com/claude-code(?:[/#?]|$))", re.I)
    return [x for x in dict.fromkeys(found) if not inside.match(x)]


def to_try(rows: list) -> list[dict]:
    return [{"issue": f"#{r['issue']}", "links": r["links"]} for r in rows if r["links"]]


def to_confirm(rows: list) -> list[dict]:
    """What these issues only propose, for the user to hear now and not when the work is done (references/planning.md §What the issues only propose)."""
    return [{"issue": f"#{r['issue']}", "proposals": r["proposals"]} for r in rows if r["proposals"]]


def written_order(root: Path) -> dict[int, int]:
    text = sprints_md(root)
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
                 and not {flow.PLAN_LABEL, flow.STAGE_LABEL} & {x["name"].lower() for x in i["labels"]}}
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
                             "links": [] if flow.in_testing(i) else links(board, i),
                             "proposals": ready.proposals(i.get("body") or "") if board.state(i) == "todo" and ready.can_write(board, i) else [], "bug": bug_label in names(i) or level(i) is not None}

    def leave(i: dict, *why) -> None:
        out.append({"issue": i["number"], "title": title(i), "why": why, "planned": group.get(i["number"]) == 0})

    def awaits(i: dict) -> tuple | None:
        """Work of the running sprint that cannot go on by itself: it needs the user's answer, or something outside the plan (`flow.held`)."""
        if flow.in_testing(i):
            return None
        return ("asks",) if flow.DECIDE[0] in names(i) else ("stuck",) if i["number"] in stuck else None

    running = [i["number"] for i in open_ones.values() if current is not None and (i.get("milestone") or {}).get("number") == current]
    stuck = flow.held(board, running, blocked) if any(blocked in names(open_ones[n]) for n in running) else {}
    for i in open_ones.values():
        parts = (i.get("sub_issues_summary") or {}).get("total")
        held = (i.get("milestone") or {}).get("number")
        if held == current and current is not None:
            if not parts and (why := awaits(i)):
                leave(i, *why)
            elif not parts:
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
    rows, out = choose(board, root, meta, None, target, history["unit"] == "points", decided(board), sprint["number"], same_part(board, root, sprint, later))
    if not any(r["why"][0] in ("planned", "started", "first") for r in rows) and any(o["planned"] for o in out):
        return {"kept_as_planned": "no issue of it is ready (criteria, estimate, what it waits for): its planning needs a person"}
    held = {i["number"] for i in board.pages(f"/issues?milestone={sprint['number']}&state=open")}
    added = [r["issue"] for r in rows if r["issue"] not in held]
    moved = [o for o in out if o["planned"]]
    for n in added if apply else []:
        board.call("PATCH", f"/issues/{n}", {"milestone": sprint["number"]})
    for o in moved if apply else []:
        board.call("PATCH", f"/issues/{o['issue']}", {"milestone": later and later["number"]})
    rest = rest_of_plan(board, root, meta, sprint, target, history["unit"] == "points", [o["issue"] for o in moved], [] if apply else added)
    rest = move_rest(board, root, rest) if apply else {k: v for k, v in rest.items() if k != "_do"}
    unit = TEXT["en"]["points" if history["unit"] == "points" else "issues"]
    return {"fits": f"{target:g} {unit}, {TEXT['en'][source[0]].format(*source[1:])}", "added": [f"#{n}" for n in added],
            "moved_later": [{"issue": f"#{o['issue']}", "to": later["title"] if later else "the backlog", "why": OUT["en"][o["why"][0]].format(*o["why"][1:])}
                            for o in moved], "to_try": to_try(rows), "to_confirm": to_confirm(rows), "rest": rest}


def open_bugs(board: flow.Board, meta: dict, lang: str) -> str:
    """The open bugs by severity, for the planning: `S2 #12; S3 #14 #15`."""
    scrum = meta.get("scrum") or {}
    bug_label = str(scrum.get("bug_label") or "bug").lower()
    levels = {str(v).lower(): k for k, v in (scrum.get("severity_labels") or {}).items()}
    found: dict[str, list[int]] = {}
    for i in board.pages("/issues?state=open"):
        names = {x["name"].lower() for x in i["labels"]}
        level = next((levels[x] for x in names if x in levels), tag(i, "severity"))
        if not i.get("pull_request") and (bug_label in names or level):
            found.setdefault(level or "~", []).append(i["number"])
    t = TEXT[lang]
    return t["bugs"].format("; ".join(f"{t['unjudged'] if k == '~' else k} " + " ".join(f"#{n}" for n in sorted(v)) for k, v in sorted(found.items()))) \
        if found else t["no_bugs"]


def same_part(board: flow.Board, root: Path | None, sprint: dict, later: dict | None) -> int | None:
    """The sprint after this one, when its work may come earlier into this one: of the same version, and no stage between them."""
    if not later or flow.stage_holds(board, sprint["number"]):
        return None
    owner = {n: v["name"] for v in reversed(project_state.versions(sprints_md(root), {})) for n in v["sprints"]}
    return later["number"] if owner.get(project_state.number_in(sprint["title"])) == owner.get(project_state.number_in(later["title"])) else None


def rest_of_plan(board: flow.Board, root: Path | None, meta: dict, after: dict, target: float, by_points: bool,
                 carry: list[int] = (), skip: list[int] = (), extra: list[dict] = ()) -> dict:
    """The sprints after `after`, packed again in order at what fits, to the last: what does not fit moves on, what fits comes earlier, and
    past the last sprint new ones are made. The sprints are slots of time, and the work moves through them. A version keeps its work, and its
    sprints stay its own: when it needs one more, the versions after it move by one sprint, and when it needs one less they come earlier. A stage
    stays after the work it waits for. Nothing begun moves, and no bug: bugs run beside the sprints.
    `carry`: issues of `after` that do not fit in it, first in its version; `skip`: issues that enter `after`; `extra`: decided work in no
    sprint, at the end (the forecast)."""
    scrum = meta.get("scrum") or {}
    weeks = int(scrum.get("cadence_weeks") or 2)
    bug_label = str(scrum.get("bug_label") or "bug").lower()
    levels = {str(v).lower() for v in (scrum.get("severity_labels") or {}).values()}
    dated = flow.open_sprints(board)
    at = next(k for k, m in enumerate(dated) if m["number"] == after["number"])
    title = {m["number"]: m["title"] for m in dated}
    rest = [m for m in dated[at + 1:] if flow.SPRINT.match(m["title"])]
    text, order = sprints_md(root), written_order(root) if root else {}
    owner: dict[int, str] = {}
    for v in project_state.versions(text, {}):
        for n in v["sprints"]:
            owner.setdefault(n, v["name"])
    stops = {s["after"]: s for s in flow.stages(board) if s["answer"] != "yes"}
    names = lambda i: {x["name"].lower() for x in i["labels"]}  # noqa: E731
    weigh = lambda i: (p if (p := sprint_history.points_of([x["name"] for x in i["labels"]])) is not None else 1) if by_points else 1  # noqa: E731
    rank = lambda i: (tag(i, "priority") or "P9", order.get(i["number"], 10**6), i["number"])  # noqa: E731

    def work(m: dict) -> list[dict]:
        return sorted((i for i in board.pages(f"/issues?milestone={m['number']}&state=open") if not i.get("pull_request")
                       and i["number"] not in skip and i["number"] not in carry and not (i.get("sub_issues_summary") or {}).get("total")
                       and bug_label not in names(i) and not names(i) & levels and not tag(i, "severity")
                       and not names(i) & {flow.PLAN_LABEL, flow.STAGE_LABEL}), key=rank)
    parts: list[dict] = []
    for m in [after, *rest]:
        v = owner.get(project_state.number_in(m["title"]))
        if not parts or parts[-1]["version"] != v or parts[-1]["stage"]:
            parts.append({"version": v, "sprints": [], "stage": None, "work": []})
        parts[-1]["sprints"].append(m)
        parts[-1]["stage"] = stops.get(m["number"])
        parts[-1]["work"] += [board.call("GET", f"/issues/{n}") for n in carry] if m is after else work(m)
    if extra:
        parts.append({"version": None, "sprints": [], "stage": None, "work": list(extra)})
    top = max([int(x) for m in board.pages("/milestones?state=all") for x in re.findall(r"^sprint\s+(\d+)", m["title"], re.I)] or [0])
    last = date.fromisoformat((rest or [after])[-1]["due_on"][:10])
    slots, made = list(rest), []

    def slot(k: int) -> dict:
        while k >= len(slots):
            made.append({"number": None, "title": f"Sprint {top + len(made) + 1}", "due_on": f"{last + timedelta(days=7 * weeks * (len(made) + 1))}T00:00:00Z"})
            slots.append(made[-1])
        return slots[k]
    moves, kept, held, stages, where, load = [], [], {}, [], 0, {}
    for part in parts:
        bins: list[list[dict]] = []
        for i in part["work"]:
            if not bins or bins[-1] and sum(map(weigh, bins[-1])) + weigh(i) > target:
                bins.append([])
            bins[-1].append(i)
        part["slots"] = [slot(where + k) for k in range(len(bins))]
        for to, b in zip(part["slots"], bins):
            load[to["title"]] = sum(map(weigh, b))
            for i in b:
                now = (i.get("milestone") or {}).get("number")
                if now == to["number"]:
                    continue
                if now is not None and board.state(i) != "todo":
                    kept.append(f"#{i['number']}")   # begun: it stays where it is
                else:
                    moves.append({"issue": i["number"], "from": title.get(now), "to": to["title"]})
        where += len(bins)
        end = part["slots"][-1] if part["slots"] else slots[where - 1] if where else after
        part["end"] = end
        if part["stage"] and part["stage"]["after"] != end["number"]:
            stages.append({"stage": part["stage"], "to": end})
        if part["version"]:
            held.setdefault(part["version"], []).extend(m for m in [*(x for x in part["sprints"] if x is after), *part["slots"]])
    emptied = [m for m in rest[where:]]
    spans = {}
    numbers_now = {project_state.number_in(m["title"]) for m in [after, *rest]}
    for v in project_state.versions(text, {}):
        if v["name"] in held:
            new = sorted({*(n for n in v["sprints"] if n not in numbers_now), *(project_state.number_in(m["title"]) for m in held[v["name"]])})
            if new != v["sprints"]:
                spans[v["name"]] = new
    ends = {}
    for part in parts:
        if part["version"]:
            ends[part["version"]] = part["end"]["due_on"][:10]
    return {"fits": target, "moves": [{**x, "issue": f"#{x['issue']}"} for x in moves], "new_sprints": [m["title"] for m in made],
            "emptied": [m["title"] for m in emptied], "kept_begun": kept,
            "stages": [{"stage": f"#{x['stage']['number']}", "after": x["to"]["title"]} for x in stages],
            "versions": {v: [f"Sprint {n}" for n in ns] for v, ns in spans.items()}, "ends": ends,
            "sprints": [{"sprint": m["title"], "ends": m["due_on"][:10], "points": load[m["title"]]} for m in slots[:where]],
            "_do": {"moves": moves, "made": made, "emptied": emptied, "stages": stages, "spans": spans,
                    "order": [(part["version"], [i["number"] for i in part["work"]]) for part in parts]}}


def move_rest(board: flow.Board, root: Path | None, got: dict) -> dict:
    """Does what `rest_of_plan` found: the new sprints, the issues moved, the emptied sprints closed, the stages and the versions after the
    work they follow, in `.workflow/sprints.md` too."""
    do = got.pop("_do")
    number = {m["title"]: m["number"] for m in flow.open_sprints(board)}
    for m in do["made"]:
        number[m["title"]] = board.call("POST", "/milestones", {"title": m["title"], "due_on": m["due_on"]})["number"]
    place = {m["number"]: k for k, m in enumerate(flow.open_sprints(board))}

    def follow(x: dict) -> None:
        issue = board.call("GET", f"/issues/{x['stage']['number']}")
        m = flow.STAGE_MARK.match(issue.get("body") or "")
        was = project_state.number_in(board.call("GET", f"/milestones/{x['stage']['after']}")["title"])
        new = number.get(x["to"]["title"], x["to"]["number"])
        mark = json.dumps({**json.loads(m.group(1)), "after": new}, ensure_ascii=False).replace(">", "\\u003e")
        named = lambda text, to=x["to"]["title"]: re.sub(rf"\bSprint\s+{was}\b(?:\s+—[^:*\n]*)?", lambda _: to, text)  # noqa: E731
        short = f"Sprint {n}" if (n := sprint_number(x["to"])) else x["to"]["title"]
        board.call("PATCH", f"/issues/{issue['number']}", {"title": named(issue["title"], short),
                                                            "body": f"<!-- dev-flow:stage {mark} -->" + named(issue["body"][m.end():])})

    # an interruption must leave work waiting for a yes it does not need, never work past one it does: a stage that comes earlier moves before the
    # issues, one that goes later moves after them
    earlier = [x for x in do["stages"] if place.get(number.get(x["to"]["title"], x["to"]["number"]), len(place)) < place.get(x["stage"]["after"], -1)]
    for x in earlier:
        follow(x)
    for x in do["moves"]:
        board.call("PATCH", f"/issues/{x['issue']}", {"milestone": number[x["to"]]})
    for m in do["emptied"]:
        if not any(not i.get("pull_request") for i in board.pages(f"/issues?milestone={m['number']}&state=open")):
            board.call("PATCH", f"/milestones/{m['number']}", {"state": "closed", "description": f"{flow.CANCELLED}\nNo work left for it: the plan got shorter."})
    for x in do["stages"]:
        if x not in earlier:
            follow(x)
    text = sprints_md(root)
    if root and text and (do["spans"] or do["stages"]):
        renumber = {project_state.number_in(board.call("GET", f"/milestones/{x['stage']['after']}")["title"]): project_state.number_in(x["to"]["title"])
                    for x in do["stages"]}
        out, inside = [], ""
        for line in text.splitlines(keepends=True):
            if line.startswith("#"):
                inside = "v" if re.match(r"^#+\s+(?:versions|versioni)\s*$", line, re.I) else "s" if re.match(r"^#+\s+(?:stages|tappe)\s*$", line, re.I) else ""
            elif inside == "v" and (m := project_state.VERSION.match(line)) and m.group(1) in do["spans"]:
                line = re.sub(r"\(([^()]*)\)(\s*\.?\s*)$", "(" + ", ".join(f"Sprint {n}" for n in do["spans"][m.group(1)]) + r")\2", line)
            elif inside == "s" and (m := project_state.STAGE.match(line)) and int(m.group(1)) in renumber:
                line = line[:m.start(1)] + str(renumber[int(m.group(1))]) + line[m.end(1):]
            out.append(line)
        (root / ".workflow" / "sprints.md").write_text("".join(out), encoding="utf-8")
    return got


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
                       nxt and nxt["number"], same_part(board, root, nxt, later) if nxt else None)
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
    rest = rest_of_plan(board, root, meta, nxt, target, by_points, [o["issue"] for o in out if o["planned"]], [r["issue"] for r in rows]) if nxt else None
    lands = {x["issue"]: x["to"] for x in (rest or {}).get("moves") or []}
    goes = lambda r: t["moves"].format(lands.get(f"#{r['issue']}") or (later["title"] if later else t["backlog"]))  # noqa: E731
    line = lambda r, text: f"- #{r['issue']}{r['title']}: {text}" + (f" → {goes(r)}" if r.get("planned") else "")  # noqa: E731
    told = []
    if rest:
        moved = [m for m in rest["moves"] if m["from"] != nxt["title"]]
        told = [*(t["rest_move"].format(i=m["issue"][1:], a=m["from"] or t["backlog"], b=m["to"]) for m in moved[:12]),
                *([t["rest_more"].format(n=len(moved) - 12)] if len(moved) > 12 else []),
                *(t["rest_new"].format(s=x) for x in rest["new_sprints"]), *(t["rest_gone"].format(s=x) for x in rest["emptied"]),
                *(t["rest_stage"].format(i=x["stage"][1:], s=x["after"]) for x in rest["stages"]),
                *(t["rest_version"].format(v=v, s=", ".join(x)) for v, x in rest["versions"].items())]
        told = [t["rest_intro"].format(n=f"{target:g}", u=t["points" if by_points else "issues"]), "", *told] if told else [t["rest_same"]]
    say = lambda r: t[r["why"][0]].format(*r["why"][1:]) + (f", {r['points']:g} {t['points']}" if r["points"] and by_points else "")  # noqa: E731
    head = [t["intro"].format(goal=name, start=start, end=end, n=len(rows), sum=f"{sum(r['points'] for r in rows):g}",
                              unit=t["points" if by_points else "issues"], target=f"{target:g}", source=t[source[0]].format(*source[1:])),
            "", " ".join([*pace, t["limit"]]), "", open_bugs(board, meta, lang), "", f"## {t['in']}", "", *(f"{k}. #{r['issue']}{r['title']}: {say(r)}" for k, r in enumerate(rows, 1))]
    body = "\n".join([*(head if rows else []),
                      *(["", f"## {t['out']}", "", *(line(r, o[r["why"][0]].format(*r["why"][1:])) for r in out)] if out else []),
                      *(["", f"## {t['rest']}", "", *told] if told else []),
                      *(["", f"## {t['ideas']}", "", t["idea_note"], "", ideas.strip()] if ideas.strip() else []),
                      *(["", f"## {t['notes']}", "", notes.strip()] if notes.strip() else []),
                      "", t["ask" if not alone else "ask_alone" if rows else "ask_only"]]).strip()
    state = {"after": last["number"] if last else None, "name": name, "start": start.isoformat(), "due": end.isoformat(), "issues": [r["issue"] for r in rows],
             **({"only_ideas": True} if alone and not rows else {}),
             **({"milestone": nxt["number"], "later": later and later["number"], "moved": [o["issue"] for o in out if o["planned"]],
                 "fits": target, "by_points": by_points, "planned": sorted(i["number"] for i in board.pages(f"/issues?milestone={nxt['number']}&state=open"))}
                if nxt else {})}
    room = target - sum(r["points"] for r in rows)
    return {"title": t["idea_title"].format(last["title"]) if alone and last else t["title"].format(name), "state": state, "body": body,
            "to_try": to_try(rows), "to_confirm": to_confirm(rows), "goes_in": bool(rows),
            "room": f"{room:g} {TEXT['en']['points' if by_points else 'issues']} of {target:g} are free" if room >= target / 4 else ""}


def post(board: flow.Board, plan: dict) -> str:
    """One open proposal for each sprint: written again, it is the same issue. Any other open one is left as it is: it may hold ideas the user
    has approved and nobody has written elsewhere yet. Ideas alone, then a sprint with work, are two proposals also after the same sprint."""
    data = json.dumps(plan["state"], sort_keys=True, ensure_ascii=False).replace(">", "\\u003e")
    fields = {"title": plan["title"], "body": f"<!-- sprint-plan {data} -->\n{plan['body']}"}
    waiting = [p for p in flow.plans(board) if p["state"] == "open"]
    old = next((p for p in waiting if (p["after"], p["only_ideas"]) == (plan["state"]["after"], bool(plan["state"].get("only_ideas")))), None)
    others = ", ".join(f"#{p['number']}" for p in waiting if p is not old)
    more = f"; {others} still open, not touched: has the user answered it? (references/planning.md §Ideas)" if others else ""
    if old:
        board.call("PATCH", f"/issues/{old['number']}", fields)
        return f"#{old['number']} updated{more}"
    if flow.PLAN_LABEL not in {x["name"].lower() for x in board.pages("/labels")}:
        board.call("POST", "/labels", {"name": flow.PLAN_LABEL, "color": "c5def5"})
    new = board.call("POST", "/issues", {**fields, "labels": [flow.PLAN_LABEL]})
    return f"#{new['number']} opened{more}"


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


def apply(board: flow.Board, n: int, said: str, without: list[int], add: list[int], today: date, root: Path | None = None, meta: dict | None = None) -> dict:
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
    if plan.get("milestone") and plan.get("fits"):   # the sprints after it follow, to the last
        sprint = board.call("GET", f"/milestones/{plan['milestone']}")
        got["rest"] = move_rest(board, root, rest_of_plan(board, root, meta or {}, sprint, plan["fits"], plan.get("by_points", True),
                                                          [*got.get("moved_later", []), *(k for k in without if k in plan.get("planned", []))], []))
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
    return {**got, "to_try": plan["to_try"], "to_confirm": plan["to_confirm"], "room": plan["room"]}


SPOKEN = {"it": re.compile(r"\b(?:che|della|delle|degli|dei|dello|nella|nel|alla|gli|sono|è|di)\b", re.I),   # wireframe-canvas reads them the same way
          "en": re.compile(r"\b(?:the|and|of|with|is|are|when|from|that)\b", re.I)}


def project_language(root: Path, meta: dict) -> str:
    """The heading `sprints.md` has already, else the language of `tasks.md`, then of the PRD (issue-format.md), else the first locale: the locales
    alone are the app's, and an Italian project may have the default ones."""
    if m := re.search(r"^#+\s+(?:(tappe|versioni)|stages|versions)\s*$", sprints_md(root), re.I | re.M):
        return "it" if m.group(1) else "en"
    for name in ("tasks.md", "PRD.md"):
        path = root / ".workflow" / name
        prose = re.sub(r"```.*?```|`[^`\n]*`", " ", path.read_text(encoding="utf-8"), flags=re.S) if path.is_file() else ""
        n = {code: len(words.findall(prose)) for code, words in SPOKEN.items()}
        if n["it"] != n["en"]:
            return max(n, key=n.get)
    return flow.lang(meta)


def sprint_number(sprint: dict) -> int | None:
    return project_state.number_in(sprint["title"]) if re.match(r"sprint\s+\d", sprint["title"], re.I) else None


def write_stage(root: Path, sprint: dict, question: str, who: str, lang: str) -> str:
    """The stage's line in `.workflow/sprints.md`, which the project's page draws (`project_state.STAGE` reads it back). Written again, it is the
    same line. No issue number in it: `sprints.md` orders the work by the numbers it names."""
    n, t = sprint_number(sprint), STAGE[lang]
    if n is None:
        return f"{sprint['title']} has no number, so the project's page cannot draw the stage: nothing is written in .workflow/sprints.md"
    line = t["line"].format(n=n, q=re.sub(r"(?<![\w/])#(?=\d)", "", " ".join(question.split())), who=" ".join(who.split()) or t["user"])
    lines = sprints_md(root).splitlines()
    head = next((k for k, x in enumerate(lines) if re.match(r"^#+\s+(?:stages|tappe)\s*$", x, re.I)), None)
    if head is None:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += [*([""] if lines else []), f"## {t['head']}", "", line]
    else:
        end = next((k for k in range(head + 1, len(lines)) if lines[k].startswith(("#", "<!--"))), len(lines))
        there = [(k, int(m.group(1))) for k in range(head + 1, end) if (m := project_state.STAGE.match(lines[k]))]
        same, later = next((k for k, x in there if x == n), None), next((k for k, x in there if x > n), None)
        if same is not None:
            stop = same + 1
            while stop < end and re.match(r"\s+\S", lines[stop]):   # the rest of a line somebody wrapped
                stop += 1
            lines[same:stop] = [line]
        else:
            while later is None and end > head + 1 and not lines[end - 1].strip():
                end -= 1
            lines.insert(end if later is None else later, line)
            if end == head + 1:
                lines.insert(end, "")
    path = root / ".workflow" / "sprints.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f".workflow/sprints.md, to commit: {line}"


def old_stop(board: flow.Board, number: int) -> dict:
    """The decision issue of a stop made by hand, before anything is written."""
    issue = board.call("GET", f"/issues/{number}")
    if issue.get("pull_request") or not ready.can_write(board, issue) or {flow.STAGE_LABEL, flow.PLAN_LABEL} & {x["name"].lower() for x in issue["labels"]}:
        raise flow.Refused(f"--replaces #{number}: it is not the decision issue of a stop made by hand")
    return issue


def take_over(board: flow.Board, old: dict, new: int, sprint: dict, free: list[int], blocked: str, lang: str) -> dict:
    """The stage in place of a stop made by hand. An issue in a sprint after it, blocked only by the old decision, is freed: the stage holds its
    sprint. One the stage does not hold (before it, in no sprint, or a bug) stays blocked and waits for the new issue. Any other reason keeps its label:
    another issue always, words until somebody has read them and names the issue in `free`. The old issue closes last, as done, so that `check`
    does not take it for dropped."""
    t, was = STAGE[lang], old["number"]
    place = lambda m: (m["due_on"], m["number"])  # noqa: E731
    behind = {m["number"] for m in flow.open_sprints(board) if flow.SPRINT.match(m["title"]) and place(m) > place(sprint)}
    out: dict = {"freed": [], "waits_for_the_stage": [], "still_blocked": []}
    for i in board.pages(f"/issues?state=open&labels={quote(blocked)}"):
        n = i["number"]
        if i.get("pull_request") or n in (was, new):
            continue
        held = (i.get("milestone") or {}).get("number") in behind and not flow.is_bug(i, board.bug_label)   # a bug runs beside the sprints: no stage holds it
        why, on = flow.reasons(board, n)
        named = {int(x) for x in flow.REF.findall(why)}
        others = (named | {int(k) for k, x in on.items() if x["state"] == "open"}) - {was, new}
        words = flow.beyond(why)
        if was not in named and str(was) not in on:
            if not held:
                continue   # blocked for something else, and the stage says nothing of it
            if why or others or n not in free:
                out["still_blocked"].append({"issue": f"#{n}", "why": why or ", ".join(f"#{x}" for x in sorted(others)) or "no reason is written: read it, then --free"})
                continue
        if not held:
            text = re.sub(rf"(?<![\w/])#{was}\b", f"#{new}", why) if was in named else f"#{new}" + (f", {why}" if why else "")
            board.call("POST", f"/issues/{n}/comments", {"body": f"**{t['waits']}:** {text}"})
            out["waits_for_the_stage"].append(f"#{n}")
        elif others or words and n not in free:
            out["still_blocked"].append({"issue": f"#{n}", "why": why or ", ".join(f"#{x}" for x in sorted(others)),
                                         **({} if others else {"then": "read it: when the words only speak of the old stop, --free"})})
        else:
            board.call("DELETE", f"/issues/{n}/labels/{quote(blocked)}")
            board.call("POST", f"/issues/{n}/comments", {"body": t["free"].format(new=new, s=sprint["title"])})
            out["freed"].append(f"#{n}")
    seen = {*out["freed"], *out["waits_for_the_stage"], *(x["issue"] for x in out["still_blocked"])}
    if lost := [f"#{n}" for n in free if f"#{n}" not in seen]:
        out["not_freed"] = lost   # not blocked, or not by this stop
    if old["state"] == "open":
        board.call("POST", f"/issues/{was}/comments", {"body": t["moved"].format(new=new)})
        if flow.DECIDE[0] in {x["name"].lower() for x in old["labels"]}:
            board.call("DELETE", f"/issues/{was}/labels/{quote(flow.DECIDE[0])}")
        board.call("PATCH", f"/issues/{was}", {"state": "closed", "state_reason": "completed"})
    return {"replaced": f"#{was}", **out}


def stage(board: flow.Board, after: int, question: str, who: str, lang: str) -> str:
    """After this sprint the work goes on only with the user's yes: one issue holds the question. Written again, it is the same issue."""
    if not question.strip():
        raise flow.Refused("--question: what the user decides at this stage, in the project's language")
    sprint = board.call("GET", f"/milestones/{after}")
    t = STAGE[lang]
    data = json.dumps({"after": after}, ensure_ascii=False).replace(">", "\\u003e")
    n = sprint_number(sprint)
    fields = {"title": t["title"].format(s=t["sprint"].format(n=n) if n else sprint["title"], q=question.strip()),
              "body": f"<!-- dev-flow:stage {data} -->\n" + t["body"].format(s=sprint["title"], q=question.strip(), who=who.strip() or t["user"])}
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


FORECAST = re.compile(r"<!-- dev-flow:forecast (\{.*?\}) -->.*?<!-- /dev-flow:forecast -->\n*", re.S)
SEEN = {
    "en": {"head": "Forecast", "said": "Made again on {d}, at {n} {u} a sprint ({f}).", "base": "Base, {d}", "now": "Today",
           "points": "Points", "issues": "Issues", "sprints": "Sprints", "version": "Version {v}", "pace": "The work left ends around {d}.",
           "stops": "The work that can go on ends around {d}, and stops there.", "stuck": "Nothing planned can go on today.",
           "rest": "The rest has no date: it waits for {w}. After the answer it needs about {t} more.", "sprints_more": "{n} sprint(s)", "not_before": "not before {d}: it waits for an answer",
           "from_times": "The dates come from the times measured on {m} issues, as on the project page; the sprints are those the plan needs at what fits.",
           "from_plan": "Too few issues measured yet: the dates are the ends of the sprints, at what fits and the sprint length.",
           "alerts": "Alerts", "slips": "Version {v} slips by {n} sprint(s): {f}, in the base {b}.", "grows": "The project has grown by {p}%: {n} {u}, in the base {b}.",
           "none": "No alert."},
    "it": {"head": "Previsione", "said": "Rifatta il {d}, con {n} {u} a sprint ({f}).", "base": "Base, {d}", "now": "Oggi",
           "points": "Punti", "issues": "Issue", "sprints": "Sprint", "version": "Versione {v}", "pace": "Il lavoro che resta finisce verso il {d}.",
           "stops": "Il lavoro che può andare avanti finisce verso il {d}, e lì si ferma.", "stuck": "Oggi niente di previsto può andare avanti.",
           "rest": "Il resto non ha una data: aspetta {w}. Dopo la risposta servono circa altri {t}.", "sprints_more": "{n} sprint", "not_before": "non prima del {d}: aspetta una risposta",
           "from_times": "Le date vengono dai tempi misurati su {m} issue, come nella pagina del progetto; gli sprint sono quelli che il piano chiede a quanto ci sta.",
           "from_plan": "Ancora poche issue misurate: le date sono le fine degli sprint, a quanto ci sta e alla durata dello sprint.",
           "alerts": "Allarmi", "slips": "La versione {v} slitta di {n} sprint: {f}, nella base {b}.", "grows": "Il progetto è cresciuto del {p}%: {n} {u}, nella base {b}.",
           "none": "Nessun allarme."}}


def forecast(board: flow.Board, root: Path, meta: dict, today: date, lang: str = "en", said: str = "") -> dict:
    """The work left, packed again in order at what really fits (`rest_of_plan`, after the running sprint, with the decided work in no sprint
    at the end): how many sprints are left, when each version comes. The dates come from the times measured on the issues
    (`issue_times.forecast`, the same as the project page's *On time or late*), each version at the end of the work up to it in that order;
    with too few measured, from the ends of the sprints the work was packed in. The first forecast is the base, kept in `.workflow/sprints.md`; an alert
    when a version slips by a sprint or more, or the project grows by more than 20% (`scrum.forecast_alerts`). It moves no issue: the planning
    of each sprint does, with the user's yes. **Work that waits for an answer has no date** (`flow.held`: a stage, a decision, a blocker outside the plan):
    `expected_end` is then None, `free_until` says when the work that goes on ends, `waits` what the rest depends on, and a version with held work
    is in `after_answer`, its day being the first possible one, as if the answer came today. `said`: the user's yes to new dates, and today's forecast becomes the base."""
    if said and os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":
        raise flow.Refused("a new base needs the user's yes: nobody is here to give it")
    scrum = meta.get("scrum") or {}
    weeks, limits = int(scrum.get("cadence_weeks") or 2), {"version_sprints": 1, "growth_percent": 20, **(scrum.get("forecast_alerts") or {})}
    now = datetime.now(timezone.utc)
    history = sprint_history.github(board, weeks, now, str((scrum.get("states") or {}).get("blocked_label") or "blocked"))
    by_points = history["unit"] == "points"
    target, source = capacity(history, None, scrum.get("velocity_target"))
    dated = flow.open_sprints(board)
    if not dated:
        raise flow.Refused("no sprint is open: there is nothing to forecast")
    place = {m["title"] for m in dated}
    items = project_state.described(history["items"], scrum, {})
    chosen = decided(board)
    number = lambda i: int(i["key"][1:])  # noqa: E731
    weigh = lambda i: (i["points"] or 0) if by_points else 1  # noqa: E731
    work = [i for i in items if not i["bug"] and i["state"] == "open" and (i["sprint"] in place or not i["sprint"] and number(i) in chosen)]
    loose = {number(i) for i in work if not i["sprint"]}   # decided, in no sprint yet: after the planned work
    extra = sorted((i for i in board.pages("/issues?state=open") if i["number"] in loose), key=lambda i: (tag(i, "priority") or "P9", i["number"]))
    rest = rest_of_plan(board, root, meta, dated[0], target, by_points, extra=extra)
    running = dated[0]["title"]
    text = sprints_md(root)
    known, names = {number(i): i for i in items}, [x["name"] for x in history["sprints"]]
    ahead, ends = [i for i in work if i["sprint"] == running], {}
    for v, numbers in rest["_do"]["order"]:
        ahead += [known[n] for n in numbers if n in known]
        if v:
            ends[v] = ahead[:]                               # a version ends with the work up to it, in the plan's order
    pace = issue_times.forecast(items, names, ahead, now) if ahead else None
    upto = ends
    if pace:
        ends = {v: issue_times.forecast(items, names, left, now)["ends"] for v, left in ends.items()}
    else:
        ends = rest["ends"]
    end = pace["ends"] if pace else (rest["sprints"] or [{"ends": dated[0]["due_on"][:10]}])[-1]["ends"]
    label = str((scrum.get("states") or {}).get("blocked_label") or "blocked")
    planned = [number(i) for i in work]
    held = flow.held(board, planned, label)
    if stop := next((held[n] for n in planned if n in held and held[n] not in planned), None):
        if any(s["number"] == stop for s in flow.stages(board)):
            held |= {n: stop for n in loose if n not in held}   # it comes after the planned work, so after the stage
    for i in ahead:
        i["held"] = f"#{held[number(i)]}" if number(i) in held else None
    free, waits = [i for i in ahead if not i["held"]], project_state.answers(items, ahead)
    waiting = {v for v, left in upto.items() if any(i["held"] for i in left)}
    until, more = end, ""
    if waits:
        after = [i for i in ahead if i["held"]]
        if pace:
            until = issue_times.forecast(items, names, free, now)["ends"] if free else None
            more = issue_times.lasts(issue_times.forecast(items, names, after, now)["hours"], lang)
        else:   # each issue in the sprint it was packed in
            to = {x["issue"]: x["to"] for x in rest["_do"]["moves"]}
            last_day = {running: dated[0]["due_on"][:10], **{x["sprint"]: x["ends"] for x in rest["sprints"]}}
            day = lambda i: last_day.get(to.get(number(i), i["sprint"]), end)  # noqa: E731
            until = max(map(day, free)) if free else None
            more = SEEN[lang]["sprints_more"].format(n=len({day(i) for i in after}))
    versions = [{"name": v, "forecast": d, **({"after_answer": True} if v in waiting else {})} for v, d in ends.items()]
    closed = sum(1 for m in board.pages("/milestones?state=all") if m["state"] == "closed" and flow.SPRINT.match(m["title"]) and flow.CANCELLED not in (m.get("description") or ""))
    total = sum(weigh(i) for i in items if not i["bug"] and i["state"] != "dropped" and (i["sprint"] or number(i) in chosen))
    now_is = {"date": today.isoformat(), "points": total, "sprints": closed + 1 + len(rest["sprints"]), "versions": {v["name"]: v["forecast"] for v in versions},
              **({"after_answer": sorted(waiting)} if waiting else {})}
    m = FORECAST.search(text)
    base = (None if said else json.loads(m.group(1)).get("base") if m else None) or {**now_is, **({"said": said} if said else {})}
    alerts, t = [], SEEN[lang]
    unit = TEXT[lang]["points" if by_points else "issues"]
    for v in versions:
        was = base["versions"].get(v["name"])
        late = (date.fromisoformat(v["forecast"]) - date.fromisoformat(was)).days // (7 * weeks) if was else 0
        if was and late >= limits["version_sprints"]:
            alerts.append(t["slips"].format(v=v["name"], n=late, f=t["not_before"].format(d=v["forecast"]) if v["name"] in waiting else v["forecast"], b=was))
    growth = round(100 * (total - base["points"]) / base["points"]) if base["points"] else 0
    if growth > limits["growth_percent"]:
        alerts.append(t["grows"].format(p=growth, n=f"{total:g}", u=unit, b=f"{base['points']:g}"))
    return {"fits": f"{target:g} {TEXT['en']['points' if by_points else 'issues']}, {TEXT['en'][source[0]].format(*source[1:])}",
            "said": t["said"].format(d=today.isoformat(), n=f"{target:g}", u=unit, f=TEXT[lang][source[0]].format(*source[1:])) + " "
                    + (t["from_times"].format(m=pace["measured"]) if pace else t["from_plan"]),
            "dates_from": "times" if pace else "sprints",
            "sprints": [{"sprint": running, "ends": dated[0]["due_on"][:10], "points": sum(weigh(i) for i in work if i["sprint"] == running)}, *rest["sprints"]],
            "moves": rest["moves"], "new_sprints": rest["new_sprints"],
            "versions": versions, "base": base, "now": now_is, "growth_percent": growth, "alerts": alerts, "expected_end": None if waits else end,
            **({"free_until": until, "waits": waits, "after_the_answer": more} if waits else {})}


def forecast_block(got: dict, lang: str) -> str:
    """The part of `.workflow/sprints.md` that holds the forecast. No issue number in it: `sprints.md` orders the work by the numbers it names."""
    t, base, now = SEEN[lang], got["base"], got["now"]
    grow = f" ({got['growth_percent']:+d}%)" if got["growth_percent"] else ""
    cell = lambda side, v: (t["not_before"].format(d=side["versions"][v]) if v in side.get("after_answer", []) else side["versions"].get(v, "—"))  # noqa: E731
    if waits := got.get("waits"):
        when = (t["stops"].format(d=got["free_until"]) if got["free_until"] else t["stuck"]) + " " + t["rest"].format(w=project_state.named(waits, lang), t=got["after_the_answer"])
    else:
        when = t["pace"].format(d=got["expected_end"]) if got["expected_end"] else ""
    rows = [f"| {t['points']} | {base['points']:g} | {now['points']:g}{grow} |", f"| {t['sprints']} | {base['sprints']} | {now['sprints']} |",
            *(f"| {t['version'].format(v=v)} | {cell(base, v)} | {cell(now, v)} |" for v in now["versions"])]
    mark = json.dumps({"base": base, "alerts": got["alerts"]}, sort_keys=True, ensure_ascii=False).replace(">", "\\u003e")
    return "\n".join([f"<!-- dev-flow:forecast {mark} -->", f"## {t['head']}", "", f"{got['said']} {when}".strip(), "",
                      f"| | {t['base'].format(d=base['date'])} | {t['now']} |", "|---|---|---|", *rows, "",
                      f"**{t['alerts']}**: " + (" ".join(got["alerts"]) if got["alerts"] else t["none"]), "<!-- /dev-flow:forecast -->", "", ""])


def write_forecast(root: Path, got: dict, lang: str) -> str:
    path = root / ".workflow" / "sprints.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    block = forecast_block(got, lang)
    if FORECAST.search(text):
        text = FORECAST.sub(lambda _: block, text, count=1)
    else:
        head = text.split("\n", 1) if text.startswith("# ") else ["", text]
        text = (head[0] + "\n\n" if head[0] else "") + block + head[1].lstrip("\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return f"{path} written: commit it with the sprint's review and retrospective"


def dated(board: flow.Board) -> None:
    """No plan is made or changed while an open sprint has no last day: it would be skipped without a word (`flow.undated`)."""
    if lost := flow.undated(board):
        raise flow.Refused(", ".join(m["title"] for m in lost) + (": no last day" if len(lost) == 1 else ": no last days")
                           + ", so the order of the sprints is not known. `plan.py <root> dates` shows the days that are missing, `--apply` writes them")


def dates(board: flow.Board, meta: dict, today: date, first: str, apply: bool) -> dict:
    """The last day of every open sprint, one after the other, each as long as `scrum.cadence_weeks`. A day that is there stays, unless it no
    longer comes after the sprint before it. The first sprint with none: counted back from the next that has one, else it begins today.
    `first`: the last day of the first open sprint, and all the others are counted again from it."""
    step = timedelta(days=7 * int((meta.get("scrum") or {}).get("cadence_weeks") or 2))
    sprints = [m for m in flow.open_sprints(board) if flow.SPRINT.match(m["title"])]
    place = lambda m: (project_state.number_in(m["title"]) or 10**6, m["number"])  # noqa: E731
    for m in sorted(flow.undated(board), key=place):
        sprints.insert(next((k for k, x in enumerate(sprints) if place(x) > place(m)), len(sprints)), m)
    if not sprints:
        raise flow.Refused("no sprint is open")
    was = [date.fromisoformat(m["due_on"][:10]) if m.get("due_on") else None for m in sprints]
    if first:
        try:
            days = [date.fromisoformat(first)]
        except ValueError:
            raise flow.Refused(f"--first {first}: a day is YYYY-MM-DD") from None
    else:
        k = next((k for k, d in enumerate(was) if d), None)
        back = was[k] - k * step if k is not None else None
        days = [back if back and (k == 0 or back >= today) else today + step - timedelta(days=1)]
    for d in was[1:]:
        days.append(d if d and d > days[-1] and not first else days[-1] + step)
    rows = [{"sprint": m["title"], "last_day": new.isoformat(), "was": old and old.isoformat()} for m, old, new in zip(sprints, was, days)]
    for m, old, new in zip(sprints, was, days) if apply else []:
        if old != new:
            board.call("PATCH", f"/milestones/{m['number']}", {"due_on": f"{new}T00:00:00Z"})
    return {"applied": apply, "to_change" if not apply else "changed": [r for r in rows if r["was"] != r["last_day"]],
            "as_they_were": [r["sprint"] for r in rows if r["was"] == r["last_day"]]}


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
    g.add_argument("--lang", choices=tuple(TEXT), help="default: the project's language")
    g.add_argument("--replaces", type=int, metavar="N", help="the decision issue of a stop made by hand: what it blocked is freed, and it closes")
    g.add_argument("--free", type=int, nargs="+", default=[], metavar="N", help="with --replaces: issues whose reason you read, blocked only for that stop")
    h = sub.add_parser("stage-answer")
    h.add_argument("number", type=int)
    h.add_argument("--user-said", required=True)
    h.add_argument("--no", action="store_true", help="the user said no")
    d = sub.add_parser("dates")
    d.add_argument("--first", metavar="YYYY-MM-DD", default="", help="the last day of the first open sprint: all the others are counted again from it")
    d.add_argument("--apply", action="store_true", help="write them; without it, say what would change")
    k = sub.add_parser("forecast")
    k.add_argument("--write", action="store_true", help="put it in .workflow/sprints.md, the first time as the base")
    k.add_argument("--lang", choices=tuple(TEXT), default="en")
    k.add_argument("--new-base", metavar="USER_SAID", default="", help="the user said yes to the new dates: their words, and today's forecast is the base")
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    repo = a.repo or (tracker.get("project") or {}).get("repo")
    if tracker.get("provider") != "github" or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("this plans GitHub milestones; on Linear and Jira: references/planning.md", file=sys.stderr)
        return 2
    board = flow.Board(repo, api).of_project(meta)
    try:
        if a.op == "dates":
            print(json.dumps(dates(board, meta, datetime.now(timezone.utc).date(), a.first.strip(), a.apply), indent=2, ensure_ascii=False))
            return 0
        if a.op in ("propose", "start", "apply", "refresh", "forecast"):
            dated(board)
        if a.op == "apply":
            print(json.dumps(apply(board, a.number, a.user_said, a.without, a.add, datetime.now(timezone.utc).date(), a.root, meta), indent=2, ensure_ascii=False))
            return 0
        if a.op == "rule":
            print(rule(a.root, a.user_said, a.ask))
            return 0
        if a.op == "stage":
            if a.free and not a.replaces:
                raise flow.Refused("--free goes with --replaces")
            words, sprint = a.lang or project_language(a.root, meta), board.call("GET", f"/milestones/{a.after}")
            old = old_stop(board, a.replaces) if a.replaces else None
            if old:
                dated(board)
                if not sprint.get("due_on"):
                    raise flow.Refused(f"{sprint['title']} has no last day: which sprints come after it is not known")
            done = stage(board, a.after, a.question, a.who, words)
            print(done, write_stage(a.root, sprint, a.question, a.who, words), sep="\n")
            if old:
                label = str(((meta.get("scrum") or {}).get("states") or {}).get("blocked_label") or "blocked")
                print(json.dumps(take_over(board, old, int(re.match(r"#(\d+)", done).group(1)), sprint, a.free, label, words), indent=2, ensure_ascii=False))
            return 0
        if a.op == "stage-answer":
            print(stage_answer(board, a.number, a.user_said, a.no))
            return 0
        if a.op == "forecast":
            got = forecast(board, a.root, meta, datetime.now(timezone.utc).date(), a.lang, a.new_base.strip())
            print(json.dumps(got, indent=2, ensure_ascii=False))
            if a.write:
                print(write_forecast(a.root, got, a.lang), file=sys.stderr)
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
        if plan["goes_in"]:
            named = "; ".join(f"{x['issue']} {' '.join(x['links'])}" for x in plan["to_try"])
            print("Before the user's yes, try what these issues need from outside, the file or the endpoint and not only its page: "
                  f"{named or 'no issue names an address'}. Read the others too: one may need something it gives no address for "
                  "(references/planning.md §What comes from outside)", file=sys.stderr)
        if plan["to_confirm"]:
            print("These issues only propose a choice, and nobody has asked the user. Those a user would notice go in this proposal's message, with your recommendation "
                  "(references/planning.md §What the issues only propose):" + "".join(f"\n  {x['issue']} {y}" for x in plan["to_confirm"] for y in x["proposals"]), file=sys.stderr)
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
