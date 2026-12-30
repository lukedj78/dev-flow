#!/usr/bin/env python3
"""issue_times.py — how long an issue really took, from the first change to the merge, and what that says of the work left.
A library: sprint_history.py measures with it, project_page.py and plan.py say it.

The clock runs while the board says that somebody is on the issue: from `status: in progress` (or `fix: in progress`) to the merge,
which is `status: in testing` or the close. Back to todo, it stops, and starts again with the work. The time the issue waited for
a person's answer (`needs decision`) or for something else (`blocked`) is counted apart, never as work.

Nothing is guessed: an issue whose start nobody wrote, or wrote only when the pull request was ready, has no time. A forecast needs
three measured issues and a sprint where most were measured. Reads nothing by itself. Stdlib only.
"""
from __future__ import annotations

from datetime import datetime, timedelta

BUILDING, REVIEW, TESTING, DECIDE = {"status: in progress", "fix: in progress"}, "status: in review", "status: in testing", "needs decision"
CLOSED = "\0closed"         # not a label: the issue is closed
LATE = timedelta(minutes=2)  # a start this close to the pull request was written after the work
ENOUGH, RECENT = 3, 20       # the fewest issues an average is made from, and the most


def clock(changes: list[tuple[datetime, str, bool]], now: datetime, blocked: str = "blocked") -> dict | None:
    """`changes`: (when, label or CLOSED, put on or taken off), oldest first. Hours of `work`, `answer` and `blocked`, with `start`
    and `end`; `end` is None while it goes on. None when the start is not known."""
    on: set[str] = set()
    spent = {"work": timedelta(), "answer": timedelta(), "blocked": timedelta()}
    start = reviewed = last = end = None
    running = lambda: bool(on & {*BUILDING, REVIEW}) and not on & {CLOSED, TESTING}  # noqa: E731
    for at, what, put in [*changes, (now, "", False)]:
        if running():
            spent["answer" if DECIDE in on else "blocked" if blocked in on else "work"] += at - last
        before = running()
        if what:
            (on.add if put else on.discard)(what)
        if running() and not before:
            if start is None:
                start = at
            end = None
        elif before and not running():
            end = at
        if what == REVIEW and put and reviewed is None:
            reviewed = at
        last = at
    if start is None or (reviewed or end or now) - start < LATE:
        return None
    return {"start": start.isoformat(), "end": end and end.isoformat(), **{k: v.total_seconds() / 3600 for k, v in spent.items()}}


def whole(t: dict) -> float:
    return t["work"] + t["answer"] + t["blocked"]


def measured(items: list[dict]) -> list[dict]:
    """The last finished issues with a time. A bug is not planned work: its times would say little of a feature's."""
    done = [i for i in items if i["state"] == "done" and not i["bug"] and i.get("time") and i["time"]["end"]]
    return sorted(done, key=lambda i: i["time"]["end"])[-RECENT:]


def average(done: list[dict], points: float | None = None) -> dict | None:
    """What an issue takes: of the same size when enough were measured, else of any."""
    same = [i["time"] for i in done if points is not None and i["points"] == points]
    held = same if len(same) >= ENOUGH else [i["time"] for i in done]
    return {k: sum(t[k] for t in held) / len(held) for k in ("work", "answer", "blocked")} if len(held) >= ENOUGH else None


def by_sprint(items: list[dict], names: list[str]) -> list[dict]:
    """For each sprint with something measured: how many of its features were, the hours of each kind, and `span`, from the first start to the last end."""
    out = []
    for name in names:
        begun = [i for i in items if i["sprint"] == name and not i["bug"] and (i["state"] == "done" or i["state"] == "open" and i["step"] != "todo")]
        times = [i["time"] for i in begun if i.get("time")]
        if times:
            ends = [datetime.fromisoformat(t["end"]) for t in times if t["end"]]
            first = min(datetime.fromisoformat(t["start"]) for t in times)
            out.append({"name": name, "measured": len(times), "of": len(begun), "finished": len(ends) == len(times),
                        **{k: sum(t[k] for t in times) for k in ("work", "answer", "blocked")},
                        "span": (max(ends) - first).total_seconds() / 3600 if ends else 0})
    return out


def forecast(items: list[dict], names: list[str], left: list[dict], now: datetime) -> dict | None:
    """When the issues `left` end if the work goes on as it did. Hours measured on single issues become calendar hours with what the
    sprints really lasted: the pauses between two issues make it longer, two at a time shorter. None: too little was measured."""
    done = measured(items)
    good = [s for s in by_sprint(items, names) if s["finished"] and s["measured"] >= 2 and 2 * s["measured"] >= s["of"]]
    under_way = sum(s["work"] + s["answer"] + s["blocked"] for s in good)
    if not average(done) or not under_way:
        return None
    total = {"work": 0.0, "answer": 0.0, "blocked": 0.0}
    for i in left:
        if i.get("step") == "in_testing":
            continue   # merged: what is left is the trial
        usual, so_far = average(done, i.get("points")), i.get("time") or {}
        for k in total:
            total[k] += max(usual[k] - so_far.get(k, 0), 0)
    hours = whole(total) * sum(s["span"] for s in good) / under_way
    return {**total, "issues": len(left), "measured": len(done), "hours": hours, "ends": (now + timedelta(hours=hours)).date().isoformat()}


def lasts(hours: float, lang: str) -> str:
    """`25 min`, `3 h 20 min`, `2.5 days`: as precise as the number deserves."""
    minutes = round(hours * 60)
    if minutes < 60:
        return f"{minutes} min"
    if hours < 24:
        minutes = 5 * round(minutes / 5)
        return f"{minutes // 60} h" + (f" {minutes % 60} min" if minutes % 60 else "")
    days = f"{hours / 24:.1f}".removesuffix(".0")
    one = days == "1"
    return f"{days} day{'' if one else 's'}" if lang != "it" else f"{days.replace('.', ',')} giorn{'o' if one else 'i'}"
