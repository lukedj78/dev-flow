#!/usr/bin/env python3
"""sprint_history.py — how much work was left in each sprint, day by day, read from the tracker's own history. A library:
project_page.py draws it.

Nothing here is estimated. GitHub (issue events) and Jira (the changelog) record every time an issue entered or left a
sprint, was closed, reopened or re-estimated: the current state is read, then undone change by change back to each day.
Linear keeps the daily totals of a cycle itself. Where a history is not there, the sprint has no `days` and `notes` says so.

Each sprint: name, start, end, state (closed, active), committed (the work in it at the end of its first day), done,
carried, unestimated, and days [{date, left, scope}], one for each day that has passed. Days are UTC.

Beside them, what the same reading gives of today: `items`, every issue (key, title, url, state open, done or dropped, step,
sprint, points, labels, and `time`, how long it really took: issue_times.py), and `calendar`, every sprint with its dates, the future ones too. Reads only. Stdlib only.
"""
from __future__ import annotations

import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_times  # noqa: E402

SHOWN = 8           # the sprints a page looks back on
EVENT_PAGES = 100   # 10,000 events
UTC = timezone.utc


class NoHistory(Exception):
    """The tracker could not be read; the message says what is missing."""


def moment(text: str) -> datetime:
    text = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", text.replace("Z", "+00:00"))   # Jira writes +0100
    text = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], text)
    at = datetime.fromisoformat(text)
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(UTC)


def end_of(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(days=1)


def state_at(issue: dict, when: datetime) -> dict | None:
    """The issue as it was just before `when`: {sprint, state, points}; None when it did not exist yet.

    `changes` go from the newest to the oldest. A change is undone only when it explains the value held at that point,
    so two halves of one move (out of a sprint, into another) may come in either order."""
    if issue["created"] >= when:
        return None
    now = {k: issue[k] for k in ("sprint", "state", "points")}
    for c in issue["changes"]:
        if c["at"] < when:
            break
        if c["to"] is None or now[c["what"]] == c["to"]:
            now[c["what"]] = c["from"]
    return now


def measure(issues: list[dict], sprint: dict, now: datetime, by_points: bool) -> dict:
    """One sprint's numbers. `sprint` has id, name, start, end (dates) and closed (a datetime, or None)."""
    def weight(s: dict) -> float:
        return (s["points"] or 0) if by_points else 1

    def inside(when: datetime) -> dict[str, dict]:
        found = {i["key"]: state_at(i, when) for i in issues}
        return {k: s for k, s in found.items() if s and s["sprint"] == sprint["id"] and s["state"] != "dropped"}

    over = min(sprint["closed"] or now, now)
    days = []
    day = sprint["start"]
    while day <= sprint["end"] and day <= now.date() and (not days or end_of(day - timedelta(days=1)) < over):
        held = inside(min(end_of(day), now))
        days.append({"date": day.isoformat(), "scope": sum(map(weight, held.values())),
                     "left": sum(weight(s) for s in held.values() if s["state"] != "done")})
        day += timedelta(days=1)
    first = inside(min(end_of(sprint["start"]), now))
    last = inside(over)
    done = {k for k, s in last.items() if s["state"] == "done"}
    carried = 0.0
    if sprint["closed"]:
        by_key = {i["key"]: i for i in issues}
        moments = [end_of(sprint["start"] + timedelta(days=n)) for n in range((sprint["end"] - sprint["start"]).days + 1)]
        was_in = set().union(*(inside(m) for m in moments if m < over), first, last)
        for k in was_in - done:
            s = state_at(by_key[k], over)
            if s and s["state"] == "open" and s["sprint"] is not None:   # with no sprint it was taken out, not carried
                carried += weight(s)
    return {"name": sprint["name"], "start": sprint["start"].isoformat(), "end": sprint["end"].isoformat(),
            "closed": sprint["closed"] and sprint["closed"].date().isoformat(),
            "state": "closed" if sprint["closed"] else "active", "committed": sum(map(weight, first.values())),
            "done": sum(weight(last[k]) for k in done), "carried": carried,
            "unestimated": sum(1 for s in last.values() if s["points"] is None), "days": days, **({"cancelled": True} if sprint.get("cancelled") else {})}


def place(name: str, start: date | None, end: date | None, closed: bool, now: datetime) -> dict:
    state = "closed" if closed else "active" if start and start <= now.date() else "future"
    return {"name": name, "start": start and start.isoformat(), "end": end and end.isoformat(), "state": state}


def ran_out(sprint: dict) -> bool:
    """Everything in it was done before its last day: it says how much work there was, not how much fits."""
    if sprint["state"] != "closed" or sprint.get("carried") or not sprint.get("end"):
        return False
    empty = None
    for d in sprint.get("days") or []:
        empty = None if d["left"] else empty or d["date"]
    return (empty or sprint.get("closed") or sprint["end"]) < sprint["end"]


def usual(sprints: list[dict]) -> tuple[list[dict], list[dict]]:
    """(the last three closed sprints the average is made from, the ones left out). A sprint that ran out of work did *at least* that much:
    it can raise the average, never lower it. The first one has nothing to be compared with, and counts."""
    held, small = [], []
    for s in sprints:
        if s["state"] != "closed" or not s["done"] or s.get("cancelled"):   # its goal was dropped: what it did says nothing of what fits
            continue
        last = held[-3:]
        (small if ran_out(s) and last and s["done"] < sum(x["done"] for x in last) / len(last) else held).append(s)
    return held[-3:], small


def unit_of(held: list[dict]) -> str:
    """Points when at least half of the issues have an estimate, else issues."""
    return "points" if held and 2 * sum(i["points"] is not None for i in held) >= len(held) else "issues"


def replay(issues: list[dict], sprints: list[dict], now: datetime) -> dict:
    """Every sprint already started, oldest first; points when most of their issues have an estimate, else issues."""
    sprints = sorted((s for s in sprints if s["start"] <= now.date()), key=lambda s: (s["start"], s["end"]))[-SHOWN:]
    ids = {s["id"] for s in sprints}
    held = [i for i in issues if i["sprint"] in ids]
    unit = unit_of(held)
    return {"unit": unit, "sprints": [measure(issues, s, now, unit == "points") for s in sprints]}


# GitHub: a sprint is a milestone, an estimate is a label

ESTIMATE = re.compile(r"^estimate:\s*(\d+(?:\.\d+)?)$", re.I)


def points_of(labels: list[str]) -> float | None:
    return next((float(m.group(1)) for m in map(ESTIMATE.match, labels) if m), None)


def github(board, weeks: int, now: datetime, blocked: str = "blocked") -> dict:
    """`board` is flow.py's Board. A milestone has no first day: it is `weeks` before its due date, and not before it was created."""
    notes = []
    sprints = []
    titles = {}
    calendar = []
    for m in sorted(board.pages("/milestones?state=all"), key=lambda m: m["number"]):
        titles[m["title"]] = m["number"]
        end = date.fromisoformat(m["due_on"][:10]) if m.get("due_on") else None
        start = end and end - timedelta(days=7 * weeks - 1)
        if start and m.get("created_at"):
            start = min(max(start, moment(m["created_at"]).date()), end)
        calendar.append(place(m["title"], start, end, m["state"] == "closed", now))
        if not end:
            continue
        sprints.append({"id": m["number"], "name": m["title"], "end": end, "start": start,
                        "closed": moment(m["closed_at"]) if m["state"] == "closed" and m.get("closed_at") else None,
                        **({"cancelled": True} if "<!-- dev-flow:cancelled -->" in (m.get("description") or "") else {})})
    started = sorted((s for s in sprints if s["start"] <= now.date()), key=lambda s: s["start"])[-SHOWN:]
    since = datetime.combine(started[0]["start"], datetime.min.time(), UTC) if started else now
    issues, items, told = {}, [], {}
    for i in board.pages("/issues?state=all", EVENT_PAGES):
        if i.get("pull_request"):
            continue
        dropped = i.get("state_reason") in ("not_planned", "duplicate")
        issues[i["number"]] = {
            "key": str(i["number"]), "created": moment(i["created_at"]), "sprint": (i.get("milestone") or {}).get("number"),
            "state": "open" if i["state"] == "open" else "dropped" if dropped else "done",
            "points": points_of([x["name"] for x in i["labels"]]), "changes": []}
        names = [x["name"] for x in i["labels"]]
        low = {x.lower() for x in names}
        items.append({"key": f"#{i['number']}", "title": i.get("title", ""), "url": i.get("html_url", ""), "labels": names,
                      "state": issues[i["number"]]["state"], "sprint": (i.get("milestone") or {}).get("title"),
                      "points": issues[i["number"]]["points"], "step": "in_testing" if "status: in testing" in low else "in_review" if "status: in review" in low else
                      "in_progress" if low & {"status: in progress", "fix: in progress"} else "todo"})
    if not started:
        return {"unit": unit_of(items), "sprints": [], "notes": notes, "items": items, "calendar": calendar}
    whole = False
    unknown = set()
    for page in range(1, EVENT_PAGES + 1):
        got = board.call("GET", f"/issues/events?per_page=100&page={page}")
        for e in sorted(got, key=lambda e: e["id"], reverse=True):
            issue = issues.get((e.get("issue") or {}).get("number"))
            if issue is None:
                continue
            at, kind = moment(e["created_at"]), e["event"]
            if kind in ("labeled", "unlabeled", "closed", "reopened"):
                name = e["label"]["name"].lower() if "label" in kind else issue_times.CLOSED
                told.setdefault(issue["key"], []).append((at, name, kind in ("labeled", "closed")))
            add = lambda what, old, new: issue["changes"].append({"at": at, "what": what, "from": old, "to": new})  # noqa: E731
            if kind in ("milestoned", "demilestoned"):
                title = e["milestone"]["title"]
                if title not in titles:
                    unknown.add(title)
                number = titles.get(title, f"?{title}")
                add("sprint", *((None, number) if kind == "milestoned" else (number, None)))
            elif kind == "closed":
                seen = any(c["what"] == "state" for c in issue["changes"])
                add("state", "open", issue["state"] if not seen and issue["state"] != "open" else "done")
            elif kind == "reopened":
                add("state", "done", "open")
            elif kind in ("labeled", "unlabeled"):
                value = points_of([e["label"]["name"]])
                if value is not None:
                    add("points", *((None, value) if kind == "labeled" else (value, None)))
        if len(got) < 100 or moment(got[-1]["created_at"]) < since:
            whole = True
            break
    for i in items:
        i["time"] = issue_times.clock(told.get(i["key"][1:], [])[::-1], now, blocked.lower())
    if unknown:
        notes.append({"code": "renamed", "names": sorted(unknown)})
    if not whole:
        notes.append({"code": "cut"})
    out = replay(list(issues.values()), sprints, now)
    if not whole:   # a history with a missing beginning would draw a line that never was
        for s in out["sprints"]:
            if s["state"] == "closed":
                s["days"] = []
    return {**out, "notes": notes, "items": items, "calendar": calendar}


# Linear: the cycle has its own daily totals

LINEAR = """query Sprints($id: String!) { team(id: $id) { issueEstimationType
  cycles(first: 50) { nodes { number name startsAt endsAt completedAt scopeHistory completedScopeHistory } } } }"""
LINEAR_ISSUES = """query Issues($where: IssueFilter, $after: String) { issues(filter: $where, first: 100, after: $after) {
  nodes { identifier title url estimate startedAt completedAt state { name type } cycle { number name } labels { nodes { name } } }
  pageInfo { hasNextPage endCursor } } }"""


def linear(call, team_id: str, now: datetime, project_id: str | None = None, review: str = "In Review") -> dict:
    """`call(query, variables)` returns GraphQL's `data`. The totals are the whole team's, whatever the project."""
    team = call(LINEAR, {"id": team_id}).get("team")
    if not team:
        raise NoHistory("no such team on Linear, or the key cannot see it")
    sprints, calendar, items = [], [], []
    called = lambda c: c.get("name") or f"Cycle {c['number']:g}"  # noqa: E731
    where, after = {"team": {"id": {"eq": team_id}}, **({"project": {"id": {"eq": project_id}}} if project_id else {})}, None
    while True:
        got = call(LINEAR_ISSUES, {"where": where, "after": after})["issues"]
        for i in got["nodes"]:
            kind = i["state"]["type"]
            began, over = i.get("startedAt"), i.get("completedAt")
            steps = [(moment(x), what, True) for x, what in ((began, "status: in progress"), (over, issue_times.CLOSED)) if x]
            items.append({"key": i["identifier"], "title": i["title"], "url": i["url"], "points": i.get("estimate"),
                          "labels": [x["name"] for x in i["labels"]["nodes"]], "sprint": called(i["cycle"]) if i.get("cycle") else None,
                          "state": "done" if kind == "completed" else "dropped" if kind in ("canceled", "duplicate") else "open",
                          "step": "in_review" if i["state"]["name"].lower() == review.lower() else
                          "in_progress" if kind == "started" else "todo",
                          "time": issue_times.clock(steps, now) if kind in ("started", "completed") else None})
        after = got["pageInfo"]["endCursor"]
        if not got["pageInfo"]["hasNextPage"]:
            break
    for c in sorted(team["cycles"]["nodes"], key=lambda c: c["startsAt"]):
        start, end = moment(c["startsAt"]), moment(c["endsAt"])
        calendar.append(place(called(c), start.date(), (end - timedelta(seconds=1)).date(), bool(c.get("completedAt")), now))
        if start > now:
            continue
        scope, done = c["scopeHistory"], c["completedScopeHistory"]
        days = [{"date": (start.date() + timedelta(days=n)).isoformat(), "scope": s, "left": s - d}
                for n, (s, d) in enumerate(zip(scope, done))]
        over = bool(c.get("completedAt"))
        sprints.append({"name": called(c), "start": start.date().isoformat(),
                        "end": (end - timedelta(seconds=1)).date().isoformat(), "state": "closed" if over else "active",
                        "closed": moment(c["completedAt"]).date().isoformat() if over else None,
                        "committed": scope[0] if scope else 0, "done": done[-1] if done else 0,
                        "carried": days[-1]["left"] if over and days else 0, "unestimated": 0, "days": days})
    return {"unit": "issues" if team["issueEstimationType"] == "notUsed" else "points", "sprints": sprints[-SHOWN:],
            "notes": [{"code": "whole_team"}, {"code": "no_waits"}], "items": items, "calendar": calendar}


# Jira: every issue's changelog

def jira(get, post, project_key: str, board_id: str, now: datetime, base: str = "", review: str = "In Review") -> dict:
    """`get(path)` and `post(path, body)` return parsed JSON, or raise NoHistory."""
    def paged(path: str, limit: int = 100) -> list:
        out: list = []
        for _ in range(limit):
            got = get(f"{path}{'&' if '?' in path else '?'}startAt={len(out)}&maxResults=50")
            values = got.get("values") or []
            out += values
            if not values or got.get("isLast") or len(out) >= got.get("total", float("inf")):
                break
        return out

    sprints, calendar, items = [], [], []
    for s in paged(f"/rest/agile/1.0/board/{board_id}/sprint?state=active,closed,future"):
        dated = [moment(s[k]).date() if s.get(k) else None for k in ("startDate", "endDate")]
        calendar.append({**place(s["name"], *dated, s["state"] == "closed", now), "state": s["state"]})
        if s["state"] != "future" and s.get("startDate") and s.get("endDate"):
            done = moment(s["completeDate"]) if s["state"] == "closed" and s.get("completeDate") else None
            sprints.append({"id": str(s["id"]), "name": s["name"], "start": moment(s["startDate"]).date(),
                            "end": moment(s["endDate"]).date(), "closed": done})
    sprints = sorted(sprints, key=lambda s: s["start"])[-SHOWN:]
    since = sprints[0]["start"] if sprints else now.date()
    field = ((get(f"/rest/agile/1.0/board/{board_id}/configuration").get("estimation") or {}).get("field") or {}).get("fieldId")
    sprint_field = next((f["id"] for f in get("/rest/api/3/field")
                         if (f.get("schema") or {}).get("custom") == "com.pyxis.greenhopper.jira:gh-sprint"), None)
    if not sprint_field:
        raise NoHistory("this Jira site has no Sprint field")
    category = {str(s["id"]): (s.get("statusCategory") or {}).get("key") for s in get("/rest/api/3/status")}
    finished = {k for k, v in category.items() if v == "done"}

    def last(ids: str | None) -> str | None:   # "12, 15": an issue keeps its closed sprints, the last one holds it
        found = re.findall(r"\d+", ids or "")
        return found[-1] if found else None

    def number(value) -> float | None:
        return float(value) if value not in (None, "") else None

    fields = ["created", "status", "issuetype", "summary", "labels", sprint_field] + ([field] if field else [])
    body = {"jql": f'project = "{project_key}" AND (statusCategory != Done OR updated >= "{since.isoformat()}")', "fields": fields,
            "maxResults": 100}
    issues = []
    while True:
        got = post("/rest/api/3/search/jql", body)
        for i in got.get("issues") or []:
            f = i["fields"]
            if (f.get("issuetype") or {}).get("subtask"):
                continue   # it lives in its parent's sprint, and the parent carries the estimate
            changes, steps = [], []
            held = f.get(sprint_field) or []
            state = "done" if str(f["status"]["id"]) in finished else "open"
            points = number(f.get(field)) if field else None
            bug = ["bug"] if ((f.get("issuetype") or {}).get("name") or "").lower() == "bug" else []
            items.append({"key": i["key"], "title": f.get("summary") or "", "url": f"{base}/browse/{i['key']}", "points": points,
                          "labels": (f.get("labels") or []) + bug, "state": state,
                          "sprint": max(held, key=lambda s: s["id"]).get("name") if held else None,
                          "step": "in_review" if (f["status"].get("name") or "").lower() == review.lower() else
                          "in_progress" if (f["status"].get("statusCategory") or {}).get("key") == "indeterminate" else "todo"})
            for h in paged(f"/rest/api/3/issue/{i['key']}/changelog"):
                for x in h["items"]:
                    row = {"at": moment(h["created"])}
                    if x.get("fieldId") == sprint_field:
                        changes.append({**row, "what": "sprint", "from": last(x.get("from")), "to": last(x.get("to"))})
                    elif x.get("fieldId") == "status":
                        changes.append({**row, "what": "state", "from": "done" if x.get("from") in finished else "open",
                                        "to": "done" if x.get("to") in finished else "open"})
                        steps += [(row["at"], "status: in progress", category.get(x.get("to")) == "indeterminate"),
                                  (row["at"], issue_times.CLOSED, x.get("to") in finished)]
                    elif field and x.get("fieldId") == field:
                        changes.append({**row, "what": "points", "from": number(x.get("fromString")), "to": number(x.get("toString"))})
            items[-1]["time"] = issue_times.clock(sorted(steps, key=lambda s: s[0]), now)
            issues.append({"key": i["key"], "created": moment(f["created"]), "changes": sorted(changes, key=lambda c: c["at"], reverse=True),
                           "sprint": str(max(held, key=lambda s: s["id"])["id"]) if held else None,
                           "state": state, "points": points})
        if not got.get("nextPageToken"):
            break
        body["nextPageToken"] = got["nextPageToken"]
    return {**replay(issues, sprints, now), "notes": [{"code": "no_waits"}], "items": items, "calendar": calendar}
