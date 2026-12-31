#!/usr/bin/env python3
"""project_state.py — what the project's page says beside the sprint charts: the roadmap, what is going on now, the bugs, and
whether the work is on time. A library: project_page.py draws it.

Everything is read from where it already lives. The features are the headings of `.workflow/tasks.md`, tied to their issues by
`meta.json#tracker.issue_map`; the sprints, the state of each issue and the bugs come from the tracker (sprint_history.py);
the versions are the list under `## Versions` in `.workflow/sprints.md`; what is published is a tag. Whether the next version is ready is asked
to `triage.py blockers` and `book.py ready`, where those skills are installed. What cannot be read is `None`, never a yes.

A security problem is never named: no title, no number, no link. A bug nobody has judged may be one, so it keeps its number and
loses its title. Reads only. Stdlib only.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_times  # noqa: E402
import sprint_history  # noqa: E402
from task_key import task_key  # noqa: E402

SKILLS = Path(__file__).resolve().parents[2]
NOT_WORK = ("Non-goals", "Open questions")
TASK = re.compile(r"^- \[[ xX]\] \*\*(.+?)\*\*")
WANTS = re.compile(r"(?:\bvoglio|\bI want(?: to)?)\s+(.+?)(?:,?\s+(?:così|cosi|in modo|perché|so that|so I|in order)\b.*)?$", re.I)
VERSION = re.compile(r"^\s*[-*]\s+\*\*v?(\d+\.\d+(?:\.\d+)?)\*\*\s*(?:[—–:-]\s*)?(.*)$")
SLACK = 2   # days of difference that are still "on time"


def wanted(title: str) -> str:
    """`US-1: As a buyer, I want to pay by card, so that …` → `Pay by card`."""
    title = re.sub(r"^(?:US-\d+|Epic)\s*:\s*", "", title.strip())
    m = WANTS.search(title)
    text = (m.group(1) if m else title).strip().rstrip(".")
    return text[:1].upper() + text[1:]


def features(tasks_md: str, issue_map: dict) -> dict[str, str]:
    """issue key → the feature it belongs to: its user story, or the section when it has none."""
    out, name, skip = {}, "", False
    for line in tasks_md.splitlines():
        h = re.match(r"^(##|###)\s+(.*)$", line)
        if h:
            skip = h.group(2).startswith(NOT_WORK) if h.group(1) == "##" else skip
            name = wanted(h.group(2))
        elif TASK.match(line) and not skip:
            key = issue_map.get(task_key(line))
            if key:
                out[str(key)] = name
    return out


def described(items: list[dict], scrum: dict, waits: dict[str, str]) -> list[dict]:
    """Each issue with what its labels say, and with nothing in it that the page must not show."""
    severity = {str(v).lower(): k for k, v in (scrum.get("severity_labels") or {f"S{n}": f"severity: S{n}" for n in range(1, 5)}).items()}
    bug, blocked = str(scrum.get("bug_label") or "bug").lower(), str((scrum.get("states") or {}).get("blocked_label") or "blocked").lower()
    out = []
    for i in items:
        names = {x.lower() for x in i.get("labels") or []}
        level = next((severity[x] for x in names if x in severity), None)
        row = {**{k: i.get(k) for k in ("key", "title", "url", "sprint", "points", "time")}, "state": i["state"],
               "step": i.get("step") or "todo", "severity": level, "bug": bug in names or level is not None,
               "blocked": blocked in names, "confirm": bool(names & {"triage: to confirm", "needs decision"}), "asked": "triage: needs info" in names,
               "secret": any("security" in x for x in names), "waits": waits.get(i["key"])}
        row["unjudged"] = row["bug"] and level is None and i["state"] == "open"
        if row["secret"]:
            row.update(key=None, title=None, url=None, waits=None)
        elif row["unjudged"]:
            row.update(title=None, waits=None)
        if not str(row["url"] or "").startswith("https://"):
            row["url"] = None
        out.append(row)
    return out


def number_in(name: str | None) -> int | None:
    m = re.search(r"\d+", name or "")
    return int(m.group()) if m else None


def versions(sprints_md: str, published: dict[str, str]) -> list[dict]:
    """`- **1.1.0** — search and export (Sprint 3, Sprint 4)`, in the order they are written."""
    out, inside = [], False
    for line in sprints_md.splitlines():
        if line.startswith("#"):
            inside = bool(re.match(r"^#+\s+(?:versions|versioni)\s*$", line, re.I))
        elif inside and (m := VERSION.match(line)):
            found = re.search(r"\s*\(([^()]*)\)\s*\.?$", m.group(2))
            held = [int(n) for n in re.findall(r"sprint\s+(\d+)", found.group(1), re.I)] if found else []
            text = m.group(2)[:found.start()] if held else m.group(2)
            out.append({"name": m.group(1), "text": text.strip(), "sprints": held, "published": published.get(m.group(1))})
    return out


STAGE = re.compile(r"^\s*[-*]\s+\*\*(?:after|dopo)(?:\s+lo)?\s+sprint\s+(\d+)\*\*\s*(?:[—–:-]\s*)?(.*)$", re.I)


def stages(sprints_md: str) -> list[dict]:
    """`- **After Sprint 4** — Does the trial hold? (the owner decides)`, under `## Stages`: where the work waits for the user's yes (planning.md §Stages)."""
    out, inside = [], False
    for line in sprints_md.splitlines():
        if line.startswith("#"):
            inside = bool(re.match(r"^#+\s+(?:stages|tappe)\s*$", line, re.I))
        elif inside and (m := STAGE.match(line)):
            out.append({"after": int(m.group(1)), "text": m.group(2).strip()})
    return out


def forecast_alerts(sprints_md: str) -> list[str]:
    """The alerts of the last forecast, written in `.workflow/sprints.md` by `plan.py forecast --write`."""
    m = re.search(r"<!-- dev-flow:forecast (\{.*?\}) -->", sprints_md, re.S)
    try:
        return [str(a) for a in json.loads(m.group(1)).get("alerts") or []] if m else []
    except ValueError:
        return []


def roadmap(items: list[dict], keys: list[str], told: dict[str, str], calendar: list[dict]) -> list[dict]:
    """The sprints in order, each with its features and their issues; last, what is in no sprint. `keys` are the issues' own keys,
    which `items` may have lost."""
    rows = [{**s, "features": {}} for s in sorted(calendar, key=lambda s: (s["start"] or "9999", number_in(s["name"]) or 0))]
    by_name = {s["name"]: s for s in rows}
    later = {"name": None, "start": None, "end": None, "state": "later", "features": {}}
    for key, i in zip(keys, items):
        if i["state"] == "dropped" or (i["sprint"] is None and (i["bug"] or i["state"] == "done" or key not in told)):
            continue   # a bug outside the sprints is under quality; other loose issues are not planned work
        row = by_name.get(i["sprint"], later)
        row["features"].setdefault("bugs" if i["bug"] else told.get(key) or "other", []).append(i)
    order = {name: n for n, name in enumerate(dict.fromkeys(told.values()))}   # as tasks.md tells them, then the fixes
    for s in (*rows, later):
        s["features"] = dict(sorted(s["features"].items(), key=lambda f: order.get(f[0], len(order) + (f[0] == "bugs"))))
    return rows + ([later] if later["features"] else [])


def answers(items: list[dict], among: list[dict]) -> list[dict]:
    """What the held work waits for, the first one first: the issue's title, and how many issues of `among` it holds. Each has in
    `held` the key of what it waits for (flow.held). The title of a security problem or of a report nobody judged is not said. No `#12` and no markup in it: it goes in `sprints.md`."""
    known, out = {i["key"]: i for i in items if i["key"]}, {}
    for i in among:
        if on := i.get("held"):
            row = out.setdefault(on, {"issue": on if on in known else None, "title": " ".join(re.sub(r"[<>`|]|#(?=\d)", " ", (known.get(on) or {}).get("title") or "").split()), "holds": 0})
            row["holds"] += 1
    return list(out.values())


def named(waits: list[dict], lang: str) -> str:
    """`«Does the squat work?» (9 issues), «Who signs in?» (2)`, three at most."""
    nameless, more = {"it": ("una decisione", "e altre {n}")}.get(lang, ("a decision", "and {n} more"))
    said = [(f"«{x['title']}»" if x["title"] else nameless) + f" ({x['holds']} issue{'s' if lang != 'it' and x['holds'] != 1 else ''})" for x in waits[:3]]
    return ", ".join(said) + (" " + more.format(n=len(waits) - 3) if len(waits) > 3 else "")


def pace(items: list[dict], calendar: list[dict], sprints: list[dict], unit: str, today: date, ahead: dict | None = None,
         waits: list[dict] | None = None) -> dict:
    """On time or late: when the work left in the planned sprints ends, against the last planned day, which is a limit. When it ends comes from
    `ahead`, the times measured on the issues (issue_times.forecast); with too few of them, from the average of the last closed sprints. `code` is empty, no_plan, done, early or late, on_time, ahead.
    `waits` (`answers`): work marked `held` waits for them. Every date is then of the work that goes on without them, and `code` is `waits` unless that is late."""
    weigh = lambda i: (i["points"] or 0) if unit == "points" else 1  # noqa: E731
    planned_work = [i for i in items if i["state"] == "open" and i["sprint"]]
    open_ones = [i for i in planned_work if not i.get("held")]
    left = sum(map(weigh, open_ones))
    out = {"left": left, "unestimated": sum(i["points"] is None for i in open_ones) if unit == "points" else 0}
    if not any(i["sprint"] for i in items):
        return {**out, "code": "empty"}
    if not planned_work:
        return {**out, "code": "done"}
    if stopped := {"waits": waits, "held": len(planned_work) - len(open_ones)} if waits else {}:
        out = {**out, **stopped}
        if not any(not i["bug"] for i in open_ones):
            return {**out, "code": "waits"}
    closed, _ = sprint_history.usual(sprints)
    done = sum(s["done"] for s in closed)
    if not done and not ahead:
        return {**out, "code": "early"}
    held = {i["sprint"] for i in open_ones}
    ends = [s["end"] for s in calendar if s["name"] in held]
    if not all(ends) or not ends:
        return {**out, "code": "no_plan"}
    planned = date.fromisoformat(max(ends))
    if ahead:
        expected, how = date.fromisoformat(ahead["ends"]), {"times": ahead}
    else:   # the days they lasted, not the ones on paper
        length = sum((date.fromisoformat(min(s.get("closed") or s["end"], s["end"])) - date.fromisoformat(s["start"])).days + 1 for s in closed) / len(closed)
        average = done / len(closed)
        expected, how = today + timedelta(days=math.ceil(left / average * length)), {"average": average, "over": len(closed)}
    gap = (expected - planned).days
    return {**out, "code": "late" if gap > SLACK else "waits" if stopped else "ahead" if gap < -SLACK else "on_time", "days": abs(gap),
            **how, "planned": planned.isoformat(), "expected": expected.isoformat()}


def times(items: list[dict], sprints: list[dict], now) -> dict:
    """What the issues really took, by sprint and on average, and when the planned ones end at that pace: those `held` by an answer have no date."""
    names = [s["name"] for s in sprints]
    left = [i for i in items if i["state"] == "open" and i["sprint"] and not i["bug"] and not i.get("held")]   # a bug holds no sprint back
    done = issue_times.measured(items)
    return {"sprints": issue_times.by_sprint(items, names), "average": issue_times.average(done), "measured": len(done),
            "forecast": issue_times.forecast(items, names, left, now)}


def run(skill: str, script: str, *args: str) -> tuple[int, str] | None:
    path = SKILLS / skill / "scripts" / script
    if not path.is_file():
        return None
    try:
        r = subprocess.run([sys.executable, str(path), *args], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.returncode, r.stdout


def checks(root: Path, version: dict, rows: list[dict], repo: str | None, call=None, run=run) -> dict:
    """The four questions of release-readiness.md a script can ask, for the next version: {ok: yes, no or None, n}."""
    held = [i for s in rows if number_in(s["name"]) in version["sprints"] for f in s["features"].values() for i in f]
    left = sum(i["state"] == "open" for i in held)
    out = {"planned": {"ok": left == 0 if held else None, "n": left}, "bugs": {"ok": None, "n": 0},
           "ci": {"ok": None, "n": 0}, "tests": {"ok": None, "n": 0}}
    got = run("bug-triage", "triage.py", "blockers", "--repo", repo, "--root", str(root)) if repo else None
    if got and got[0] in (0, 3):
        lines = [x for x in got[1].splitlines() if x.strip()] if got[0] else []
        unread = [x for x in lines if "not checked" in x.lower()]
        n = len(lines) - len(unread)
        out["bugs"] = {"ok": False if n else None if unread else True, "n": n}
    got = run("qa-testing", "book.py", "ready", version["name"], "--root", str(root), "--json")
    if got and got[0] in (0, 1):
        try:
            said = json.loads(got[1])
            out["tests"] = {"ok": got[0] == 0, "n": len(said["failed"]) + len(said["to_run"])}
        except (ValueError, KeyError):
            pass
    if call and repo:
        for branch in ("develop", None):
            try:
                ref = branch or call("GET", f"repos/{repo}")["default_branch"]
                found = call("GET", f"repos/{repo}/commits/{ref}/check-runs?per_page=100")["check_runs"]
            except (RuntimeError, KeyError, TypeError):
                continue   # no `develop` here: the default branch
            bad = sum(c["status"] != "completed" or c["conclusion"] not in ("success", "neutral", "skipped") for c in found)
            out["ci"] = {"ok": bad == 0 if found else None, "n": bad}
            break
    return out


def published(root: Path, repo: str | None, call=None) -> dict[str, str]:
    """version → the day it came out: GitHub's releases, else the tags of this clone."""
    if call and repo:
        try:
            return {r["tag_name"].lstrip("v"): r["published_at"][:10] for r in call("GET", f"repos/{repo}/releases?per_page=100")
                    if r.get("published_at") and not r.get("draft") and not r.get("prerelease")}
        except (RuntimeError, KeyError, TypeError):
            pass
    try:
        r = subprocess.run(["git", "-C", str(root), "for-each-ref", "refs/tags", "--format=%(refname:short) %(creatordate:short)"],
                           capture_output=True, text=True)
    except OSError:
        return {}
    return {n.lstrip("v"): d for n, _, d in (x.partition(" ") for x in r.stdout.splitlines())
            if re.fullmatch(r"v?\d+\.\d+(?:\.\d+)?", n)} if r.returncode == 0 else {}
