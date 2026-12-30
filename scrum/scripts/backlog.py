#!/usr/bin/env python3
"""backlog.py — GitHub: what the backlog needs before a sprint is planned. Reads only.

    backlog.py <root> [--repo OWNER/NAME] [--stale-days 90] [--ahead 2]

The backlog is every open issue nobody has started and no sprint holds, and, because every sprint has its planning, the issues not started
of the next `--ahead` sprints planned already (`scrum.refine_ahead`, 2): each of those carries its `sprint`. Printed: it in order of priority, and apart what
has no priority, no estimate or no risk (a bug has a severity instead), what is too big for a sprint (13 points), what looks like the same thing twice, what
nobody has touched for a long time, and what was split and has every part done. A title written by somebody who cannot write to the repository is `null`. What to do with each, on every tracker:
references/backlog.md. Dropping is always the user's. Needs `gh` logged in. Stdlib only. Exit codes are flow.py's.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
from flow import Board, can_write, gh_api, open_sprints  # noqa: E402

TOO_BIG = 13
STALE_DAYS = 90
TWINS = 0.85


def tag(issue: dict, name: str) -> str | None:
    for x in issue["labels"]:
        if m := re.match(rf"{name}:\s*(\S+)$", x["name"], re.I):
            return m.group(1).upper()
    return None


def review(board: Board, blocked: str, today: datetime, days: int, ahead: int = 2) -> dict:
    todo = [i for i in board.pages("/issues?state=open") if not i.get("pull_request") and board.state(i) == "todo"]
    near = {m["number"]: m["title"] for m in open_sprints(board)[1:1 + ahead]}   # the running one is planned: its issues are being built
    before = (today - timedelta(days=days)).strftime("%Y-%m-%d")
    rows, stale, big, done, no_risk = [], [], [], [], []
    for i in todo:
        points, parts = tag(i, "estimate"), i.get("sub_issues_summary") or {}
        row = {"issue": f"#{i['number']}", "title": i["title"], "priority": tag(i, "priority"),
               "points": int(points) if points and points.isdigit() else None,
               "area": (tag(i, "area") or "").lower() or None, "risk": (tag(i, "risk") or "").lower() or None}
        if parts.get("total"):
            if parts["completed"] == parts["total"]:
                done.append(row)
            continue   # its parts are the work
        if (row["points"] or 0) >= TOO_BIG:
            big.append(row)   # in a coming sprint too
        sprint = (i.get("milestone") or {}).get("number")
        if sprint and sprint not in near:
            continue
        rows.append({**row, "sprint": near[sprint]} if sprint else row)
        if not row["risk"] and not tag(i, "severity"):
            no_risk.append(row["issue"])
        if not sprint and i["updated_at"][:10] < before and row["priority"] not in ("P0", "P1") \
                and tag(i, "severity") not in ("S1", "S2") \
                and blocked.lower() not in {x["name"].lower() for x in i["labels"]}:
            stale.append({**row, "untouched_since": i["updated_at"][:10]})
    rows.sort(key=lambda r: (r["priority"] or "P9", int(r["issue"][1:])))
    twins = [[a["issue"], b["issue"]] for n, a in enumerate(rows) for b in rows[n + 1:]
             if difflib.SequenceMatcher(None, a["title"].lower(), b["title"].lower()).ratio() >= TWINS]
    # the morning run reads this holding a token: a stranger's words are not for it. The number is enough to open the issue
    theirs = {f"#{i['number']}" for i in todo if not can_write(board, i)}
    for r in (*rows, *stale, *big, *done):
        if r["issue"] in theirs:
            r["title"] = None
    return {"backlog": rows, "no_priority": [r["issue"] for r in rows if not r["priority"]],
            "no_estimate": [r["issue"] for r in rows if r["points"] is None], "no_risk": no_risk, "too_big": big, "look_alike": twins,
            "stale": stale, "every_part_done": done}


def main(argv: list[str] | None = None, api=gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo")
    ap.add_argument("--stale-days", type=int, default=STALE_DAYS)
    ap.add_argument("--ahead", type=int, help="the planned sprints whose issues are put in order too (default: scrum.refine_ahead, else 2)")
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    repo = a.repo or (tracker.get("project") or {}).get("repo")
    if tracker.get("provider") != "github" or not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("this reads GitHub issues; on Linear and Jira: references/backlog.md", file=sys.stderr)
        return 2
    label = ((meta.get("scrum") or {}).get("states") or {}).get("blocked_label") or "blocked"
    try:
        ahead = a.ahead if a.ahead is not None else int((meta.get("scrum") or {}).get("refine_ahead") or 2)
        print(json.dumps(review(Board(repo, api), label, datetime.now(timezone.utc), a.stale_days, ahead), indent=2,
                         ensure_ascii=False))
    except RuntimeError as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
