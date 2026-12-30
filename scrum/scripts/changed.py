#!/usr/bin/env python3
"""changed.py — a requirement changed after its issue was created: the issue is told, and nobody's words are lost.

    changed.py <root> check                      what tasks.md says that the issues were not told (reads only)
    changed.py <root> apply [--lang it]          GitHub: tell them. --no-record: leave meta.json alone (unattended)
    changed.py <root> told ISSUE…                Linear, Jira, or handled by hand: this issue is up to date
    changed.py <root> link ISSUE TASK_KEY        this issue is that task, renamed

Each changed task gets a comment with the text before and after. The description is corrected only where the old words
still stand exactly as this skill wrote them; anything a person rewrote, added or ticked stays, and then the comment
says so. A cut task's issue leaves its sprint with the reason. An issue in progress or closed is never touched beyond
the comment: it is listed for a look. Needs `gh` logged in. Stdlib only. Exit codes are flow.py's.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
import tasks_file  # noqa: E402
from flow import Board, Refused, gh_api, ours  # noqa: E402

TEXT = {
    "en": {"changed": "**The requirement changed** in the project's plan (`.workflow/tasks.md`).",
           "was": "Before:", "now": "Now:", "nothing": "(nothing)",
           "all": "The description is updated in that point; the rest is as it was.",
           "some": "The description is updated only in part: where its words had been edited they were left alone, and "
                   "this comment holds.",
           "none": "The description was not touched, because its words are no longer the original ones: this comment holds.",
           "cut": "**Taken out of the plan**: {why}. The issue goes back to the backlog and stays here.",
           "no_why": "no reason is written in the plan", "renamed": "**Renamed** in the plan: {old} → {new}."},
    "it": {"changed": "**Il requisito è cambiato** nel piano del progetto (`.workflow/tasks.md`).",
           "was": "Prima:", "now": "Ora:", "nothing": "(niente)",
           "all": "La descrizione è aggiornata in quel punto; il resto è rimasto com'era.",
           "some": "La descrizione è aggiornata solo in parte: dove il testo era stato modificato non è stato toccato, e "
                   "vale questo commento.",
           "none": "La descrizione non è stata toccata, perché il suo testo non è più quello originale: vale questo commento.",
           "cut": "**Tolta dal piano**: {why}. La issue torna nel backlog e resta qui.",
           "no_why": "nel piano non è scritto il motivo", "renamed": "**Rinominata** nel piano: {old} → {new}."},
}


def corrected(body: str, was: list[str] | None, now: list[str]) -> tuple[str, str]:
    """The description with the old words replaced where they still stand, once and exactly, and how much of the change
    went in: all, some, none. Every other line is kept byte by byte."""
    if was is None:
        return body, "none"
    lines = body.split("\n")
    end = "\r" if any(x.endswith("\r") for x in lines) else ""
    done = left = 0

    def places(block: list[str]) -> list[int]:
        return [i for i in range(len(lines) - len(block) + 1)
                if [x.rstrip("\r") for x in lines[i:i + len(block)]] == block] if block else []

    for op, a1, a2, b1, b2 in reversed(difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes()):
        if op == "equal":
            continue
        near = was[a1 - 1:a1] if op == "insert" and a1 else []   # an added line goes after the one it follows
        old, new = near + was[a1:a2], near + now[b1:b2]
        if op != "delete" and len(places(new)) == 1:
            done += 1   # already there: a run that stopped halfway, or a person did it
            continue
        at = places(old)
        if len(at) != 1:
            left += 1
            continue
        lines[at[0] + len(near):at[0] + len(old)] = [x + end for x in new[len(near):]]
        done += 1
    return "\n".join(lines), "all" if not left else "some" if done else "none"


def note(row: dict, went: str, t: dict) -> str:
    def quote(lines: list[str]) -> str:
        return "\n".join("> " + x for x in lines or [t["nothing"]])

    parts = [t["changed"]]
    if row["was"] is not None:
        parts += [t["was"], quote(row["was"])]
    return "\n\n".join([*parts, t["now"], quote(row["now"]), t[went]])


def signed(text: str, rev: str) -> str:
    return f"{text}\n\n<sub>tasks.md · {rev}</sub>"


def was_told(board: Board, issue: str, rev: str) -> bool:
    """The last thing said on the issue about its text is this revision."""
    found = [m.group(1) for c in board.pages(f"/issues/{issue.lstrip('#')}/comments") if ours(c)
             for m in [re.search(r"<sub>tasks\.md · (\w+)</sub>\s*$", c.get("body") or "")] if m]
    return bool(found) and found[-1] == rev


def apply(board: Board, found: dict, t: dict, record: bool) -> tuple[dict, list[str]]:
    """Tell the issues. Returns the report and the keys whose issues are now up to date."""
    told, look, keys = [], [], []

    def say(n: str, text: str, rev: str) -> None:
        board.call("POST", f"/issues/{n}/comments", {"body": signed(text, rev)})

    for row in found["changed"] + found["cut"]:
        n, short = row["issue"].lstrip("#"), {"issue": row["issue"], "title": row["title"]}
        issue = board.call("GET", f"/issues/{n}")
        state = board.state(issue)
        if state in ("done", "in_testing"):   # the tester tries what was asked when it was built
            if row.get("form_only"):
                keys.append(row["key"])
                continue
            look.append({**short, "why": f"{'closed' if state == 'done' else 'merged'}, and its task changed since: is it new work? Then a new task, and `told`"})
            continue
        again = was_told(board, n, row["rev"])
        if row["rev"] == "cut":
            if not again:
                say(n, t["cut"].format(why=(row["why"] or t["no_why"]).rstrip(".")), "cut")
            if state != "todo":
                look.append({**short, "why": f"cut from the plan while {state.replace('_', ' ')}: stop it?"})
            elif issue.get("milestone"):
                board.call("PATCH", f"/issues/{n}", {"milestone": None})
        elif not again:
            body = issue.get("body") or ""
            new, went = corrected(body, row["was"], row["now"])
            if new != body:
                board.call("PATCH", f"/issues/{n}", {"body": new})
            say(n, note(row, went, t), row["rev"])
            if state != "todo":
                look.append({**short, "why": f"the requirement changed while {state.replace('_', ' ')}"})
        if not again:
            told.append({**short, "what": "cut" if row["rev"] == "cut" else "changed"})
        keys.append(row["key"])
    if record:   # a new title moves the issue's key in meta.json: with nowhere to write it, leave it for later
        for row in found["renamed"]:
            n = row["issue"].lstrip("#")
            issue = board.call("GET", f"/issues/{n}")
            if row["old_title"] and issue["title"] == row["old_title"]:
                board.call("PATCH", f"/issues/{n}", {"title": row["title"]})
                board.call("POST", f"/issues/{n}/comments",
                           {"body": t["renamed"].format(old=row["old_title"], new=row["title"])})
            told.append({"issue": row["issue"], "title": row["title"], "what": "renamed"})
    return {"told": told, "look_at": look, "renamed_not_recorded": [] if record else found["renamed"],
            "maybe_renamed": found["maybe"], "line_gone": found["gone"]}, keys


def link(tracker: dict, issue: str, key: str) -> None:
    issue_map = tracker.setdefault("issue_map", {})
    if key in issue_map and issue_map[key] != issue:
        raise Refused(f"{key} already has {issue_map[key]}")
    for old in [k for k, v in issue_map.items() if v == issue and k != key]:
        del issue_map[old]
        rev = (tracker.get("task_revs") or {}).pop(old, None)
        if rev:
            tracker["task_revs"][key] = rev   # what the issue was told stays; a changed text still shows
    for old in [k for k, v in (tracker.get("unmatched") or {}).items() if v == issue]:
        del tracker["unmatched"][old]
    issue_map[key] = issue


def main(argv: list[str] | None = None, api=gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("check")
    p = sub.add_parser("apply")
    p.add_argument("--lang", choices=sorted(TEXT), default="en", help="the language the issues are written in")
    p.add_argument("--no-record", action="store_true", help="do not write meta.json: the comments are the record")
    q = sub.add_parser("told")
    q.add_argument("issues", nargs="+")
    r = sub.add_parser("link")
    r.add_argument("issue")
    r.add_argument("key")
    a = ap.parse_args(argv)
    path = a.root / ".workflow" / "meta.json"
    tracker = meta_io.load_or_exit(path).get("tracker") or {}
    provider = tracker.get("provider")

    def name(issue: str) -> str:
        return f"#{issue.lstrip('#')}" if provider == "github" else issue.upper()

    def save(change) -> None:
        with meta_io.locked(path.parent):
            meta = meta_io.read_meta(path)
            change(meta.setdefault("tracker", {}))
            meta_io.write_json(path, meta)

    try:
        if a.op == "told":
            wanted = {name(i) for i in a.issues}
            keys = [k for k, v in (tracker.get("issue_map") or {}).items() if str(v) in wanted]
            if len({str(tracker["issue_map"][k]) for k in keys}) != len(wanted):
                raise Refused("not all of these are in tracker.issue_map: " + ", ".join(sorted(wanted)))
            save(lambda t: tasks_file.tell(t, a.root, keys))
            print(f"{len(keys)} up to date")
            return 0
        if a.op == "link":
            if a.key not in tasks_file.read(a.root):
                raise Refused(f"no task in tasks.md has the key {a.key}")
            save(lambda t: link(t, name(a.issue), a.key))
            print(f"{name(a.issue)} is {a.key}")
            return 0
        found = tasks_file.changes(a.root, tracker)
        if a.op == "check":
            print(json.dumps(found, indent=2, ensure_ascii=False))
            return 0
        repo = (tracker.get("project") or {}).get("repo")
        if provider != "github" or not repo:
            print("apply is GitHub's: elsewhere run `check`, then references/flow.md §A requirement that changes",
                  file=sys.stderr)
            return 2
        # a run that fails halfway records nothing; the comments keep the next one from saying things twice
        report, keys = apply(Board(repo, api), found, TEXT[a.lang], not a.no_record)
        keys += [x["key"] for x in found["untold"]] + [x["to"] for x in found["renamed"]]
        if keys and not a.no_record:
            def change(t: dict) -> None:
                for row in found["renamed"]:
                    link(t, row["issue"], row["to"])
                tasks_file.tell(t, a.root, keys)
            save(change)
        report["first_seen"] = 0 if a.no_record else len(found["untold"])
        print(json.dumps(report, indent=2, ensure_ascii=False))
    except Refused as err:
        print(err, file=sys.stderr)
        return 3
    except RuntimeError as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
