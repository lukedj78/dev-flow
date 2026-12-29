#!/usr/bin/env python3
"""keep_issue.py — one issue per watch: opened when there is something to do, rewritten while there is, closed when there is not.

    python3 scripts/keep_issue.py --title "…" --state act|clear|unknown --body-file report.md

Until 2026-12-29 the two watches only ever added a comment: the list grew every week, nobody could tell what was still
true, and an issue whose work was done stayed open until a person noticed. Now the body is the current list, and:

- `act`      there is work: the issue is opened, or its body replaced;
- `clear`    there is none: the open issue is closed, with a line that says why;
- `unknown`  something could not be checked and nothing else is due: the issue is left exactly as it is. Not knowing is
             not the same as nothing to do.

`gh` and `GH_TOKEN`, as in every workflow here. Only issues this same bot opened are touched.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

LIMIT = 60_000   # GitHub refuses a body over 65,536 characters
BOT = ("github-actions[bot]", "app/github-actions", "github-actions")


def gh(*args: str) -> str:
    out = subprocess.run(["gh", *args], capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"gh {args[0]} {args[1]}: {out.stderr.strip()[:300]}")
    return out.stdout


def ours(title: str, run=gh) -> int | None:
    """The open issue with exactly this title that the job opened. A person's issue with the same words is not ours to close."""
    rows = json.loads(run("issue", "list", "--state", "open", "--limit", "200", "--json", "number,title,author") or "[]")
    mine = [r["number"] for r in rows if r["title"] == title and (r.get("author") or {}).get("login") in BOT]
    return min(mine) if mine else None


def keep(title: str, state: str, body: str, run=gh) -> str:
    number = ours(title, run)
    if state == "unknown":
        return f"#{number} left as it is: not everything could be checked" if number else "nothing opened: not everything could be checked"
    if state == "clear":
        if not number:
            return "nothing to do, and no issue open"
        run("issue", "close", str(number), "--reason", "completed", "--comment",
            "Checked again: nothing is left to do, so this closes by itself. It opens again when something ages.")
        return f"#{number} closed"
    if len(body) > LIMIT:
        body = body[:LIMIT] + "\n…\n```\nCut here: the whole report is in the run's summary."
    if number:
        run("issue", "edit", str(number), "--body", body)
        return f"#{number} rewritten with the current list"
    return "opened " + run("issue", "create", "--title", title, "--body", body).strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--title", required=True)
    ap.add_argument("--state", required=True, choices=("act", "clear", "unknown"))
    ap.add_argument("--body-file", required=True, type=Path)
    a = ap.parse_args(argv)
    print(keep(a.title, a.state, a.body_file.read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
