#!/usr/bin/env python3
"""linear_setup.py — give a Linear team what sprints need: cycles, Fibonacci estimates, an In Review status.

    LINEAR_API_KEY=… linear_setup.py <project-root> [--team ID] [--dry-run] [--shared-ok]

Linear's MCP creates the project, the milestones and the issues, but documents no way to change a team's settings,
and a cycle cannot be created by hand: `cycleCreate` always returns an error, "cycles are generated from the team's
cycle settings" (Linear's schema). So the sprint starts from `teamUpdate(cyclesEnabled: true)`, which this script
sends to Linear's GraphQL API.

It only turns on what is off, and adds the In Review status (named by meta.json#scrum.states.in_review) only where
the team has no such status; on Linear a status is a column by itself. Cycles already running keep their length and an estimate scale already chosen stays:
those settings belong to the whole team, and the difference is reported instead. A team with more than one member
needs --shared-ok, because the change reaches the others too. The team comes from --team or from
meta.json#tracker.project.team_id, the cycle length from meta.json#scrum.cadence_weeks. The key is read from the
environment only, sent only to api.linear.app and never printed. Prints one JSON object on stdout.
Exit 0 ready, 1 refused by Linear, 2 missing input, 3 shared team without --shared-ok. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402

API = "https://api.linear.app/graphql"   # a constant: the key must have nowhere else to go
TEAM_FIELDS = """id key name cyclesEnabled cycleDuration issueEstimationType issueEstimationExtended
  inheritIssueEstimation parent { name } members(first: 2) { nodes { id } }
  states(first: 100) { nodes { name type color } }
  cycles(first: 20) { nodes { id number name startsAt endsAt completedAt } }"""
READ = "query Team($id: String!) { team(id: $id) { %s } }" % TEAM_FIELDS
UPDATE = ("mutation Setup($id: String!, $input: TeamUpdateInput!) "
          "{ teamUpdate(id: $id, input: $input) { success team { %s } } }" % TEAM_FIELDS)

STATE = ("mutation State($input: WorkflowStateCreateInput!) "
         "{ workflowStateCreate(input: $input) { success workflowState { name type } } }")


class LinearError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):   # a redirect would carry the key to another host
        return None


def call(query: str, variables: dict, key: str, opener=None) -> dict:
    opener = opener or urllib.request.build_opener(_NoRedirect).open
    req = urllib.request.Request(API, data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": key}, method="POST")
    try:
        with opener(req, timeout=30) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read())
        except ValueError:
            payload = {}
        if not (isinstance(payload, dict) and payload.get("errors")):
            raise LinearError(f"Linear answered {e.code}") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise LinearError(f"could not read an answer from Linear: {getattr(e, 'reason', e)}") from None
    if payload.get("errors"):
        raise LinearError("; ".join(str(e.get("message", e)) for e in payload["errors"]))
    return payload.get("data") or {}


def plan(team: dict, weeks: int) -> tuple[dict, list[str]]:
    """The settings to turn on, and what stays as it is although it differs from the scrum model."""
    change: dict = {}
    notes: list[str] = []
    if not team["cyclesEnabled"]:
        if team.get("parent"):
            notes.append(f"cycles are off and come from the parent team {team['parent']['name']}: turn them on there")
        else:
            change.update(cyclesEnabled=True, cycleDuration=weeks)
    elif team["cycleDuration"] != weeks:
        notes.append(f"cycles already run every {team['cycleDuration']:g} week(s), not {weeks}: left as they are, "
                     "record that length in meta.json#scrum.cadence_weeks")
    if team["issueEstimationType"] == "notUsed":
        if team.get("parent") and team.get("inheritIssueEstimation"):
            notes.append(f"estimates are off and come from the parent team {team['parent']['name']}: turn them on there")
        else:
            change.update(issueEstimationType="fibonacci", issueEstimationExtended=True)   # extended: up to 13 and 21
    elif team["issueEstimationType"] != "fibonacci":
        notes.append(f"the team estimates with the {team['issueEstimationType']} scale: left as it is")
    elif not team["issueEstimationExtended"]:
        notes.append("the team's Fibonacci scale is not extended, so it has no 13: split those tasks")
    return change, notes


def review_status(team: dict, name: str) -> dict | None:
    """The In Review status to add, which Linear puts last among those of work in progress; None when the team has it."""
    states = team["states"]["nodes"]
    if any(s["name"].strip().lower() == name.lower() for s in states):
        return None
    started = [s for s in states if s["type"] == "started"]
    if team.get("parent") or not started:
        return None   # a sub-team can take its statuses from the parent; a team with no work in progress is not ours to shape
    return {"teamId": team["id"], "name": name, "type": "started", "color": started[-1]["color"]}


def main(argv: list[str] | None = None, opener=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--team", help="the team's id (default: meta.json#tracker.project.team_id)")
    ap.add_argument("--dry-run", action="store_true", help="read the team and print the change, write nothing")
    ap.add_argument("--shared-ok", action="store_true", help="the user agreed to change a team other people use")
    a = ap.parse_args(argv)
    key = os.environ.get("LINEAR_API_KEY")
    if not key:
        print("set LINEAR_API_KEY in the environment (never on the command line or in the chat)", file=sys.stderr)
        return 2
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    team_id = a.team or ((meta.get("tracker") or {}).get("project") or {}).get("team_id")
    if not team_id:
        print("no team: pass --team (list_teams gives the id)", file=sys.stderr)
        return 2
    weeks = (meta.get("scrum") or {}).get("cadence_weeks") or 2
    if not isinstance(weeks, int) or not 1 <= weeks <= 8:
        print("meta.json#scrum.cadence_weeks must be a whole number from 1 to 8 (Linear's limits)", file=sys.stderr)
        return 2
    try:
        team = call(READ, {"id": team_id}, key, opener).get("team")
        if not team:
            raise LinearError("no such team, or the key cannot see it")
        change, notes = plan(team, weeks)
        name = ((meta.get("scrum") or {}).get("states") or {}).get("in_review") or "In Review"
        status = review_status(team, name)
        if status is None and not any(s["name"].strip().lower() == name.lower() for s in team["states"]["nodes"]):
            notes.append(f"no {name} status, and this team's statuses are not changed from here: issues stay In Progress")
        applied = False
        if (change or status) and not a.dry_run:
            if len(team["members"]["nodes"]) > 1 and not a.shared_ok:
                print(f"{team['name']} has other members, and this would change it for them too: "
                      f"{json.dumps({**change, **({'new status': name} if status else {})})}. "
                      "Ask the user once, then pass --shared-ok", file=sys.stderr)
                return 3
            if change:
                done = call(UPDATE, {"id": team["id"], "input": change}, key, opener).get("teamUpdate") or {}
                if not done.get("success"):
                    raise LinearError("teamUpdate did not succeed")
                team = done["team"]
            if status and not (call(STATE, {"input": status}, key, opener).get("workflowStateCreate") or {}).get("success"):
                raise LinearError(f"the {name} status was not created; the rest is done, run again")
            applied = True
    except LinearError as e:
        print(f"{e}", file=sys.stderr)
        return 1
    cycles = sorted((c for c in team["cycles"]["nodes"] if not c["completedAt"]), key=lambda c: c["startsAt"])
    print(json.dumps({"team_id": team["id"], "team_name": team["name"], "change": change,
                      "new_status": status and status["name"], "applied": applied,
                      "cycles_enabled": team["cyclesEnabled"], "cycles": cycles, "notes": notes},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
