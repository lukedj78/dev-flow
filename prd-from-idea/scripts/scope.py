#!/usr/bin/env python3
"""scope.py — the PRD's scope rules, and the record of every scope decision.

    python3 scope.py check  <project-root>
    python3 scope.py record <project-root> --request "…" --decision add|defer|reject|experiment --reason "…"
                            [--by user] [--date YYYY-MM-DD]

A request the PRD does not contain passes a short check before it becomes work (`references/scope-check.md`): is it
already in the PRD, does it contradict a Non-goal, does it meet the evidence written in `## Scope rules`, what does
it displace. The user decides; `record` writes the decision as one row of `## Scope changes`, the only place it is
written (plus a history entry: `update_meta.py append-history --skill prd-from-idea`). `check` reports a PRD whose
`## Scope rules` is missing or still has an unfilled line, and the stories that no script can read (`story_lines.py`). Nothing here blocks anything.

Stdlib only.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date as _date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import story_lines  # noqa: E402

RULE_LINES = ("A new feature enters the MVP when", "Not before launch, whatever the evidence", "Who decides")
DECISIONS = ("add", "defer", "reject", "experiment")
RULES_HEADING = "## Scope rules"
CHANGES_HEADING = "## Scope changes"
TABLE_HEAD = "| Date | Request | Decision | Evidence / reason | Decided by |\n|---|---|---|---|---|"


def _heading(prd: str, heading: str):
    """`## Scope rules`, `## Scope rules (MVP)`: the heading, with or without trailing words."""
    return re.search(rf"^{re.escape(heading)}\b[^\n]*$", prd, re.M)


def unfilled(value: str) -> bool:
    """A rule line not yet written: empty, a template placeholder anywhere (`<…>`, even partly edited), TBD/TODO/…"""
    v = value.strip()
    return not v or re.search(r"<[^<>\n]*>|<[^\n]*$", v) is not None or re.match(r"(?i)(tbd|todo|…|\.\.\.)(\b|$)", v) is not None


def _section(prd: str, heading: str) -> str | None:
    """The body of a `## …` section, up to the next `## ` heading; None when the section is absent."""
    m = _heading(prd, heading)
    if not m:
        return None
    nxt = re.search(r"^## ", prd[m.end():], re.M)
    return prd[m.end():m.end() + nxt.start()] if nxt else prd[m.end():]


def check(prd: str) -> list[str]:
    body = _section(prd, RULES_HEADING)
    if body is None:
        return [f"PRD has no `{RULES_HEADING}` — the evidence that lets a new feature in is not written down "
                "(prd-from-idea, revise mode; on the founder path, copy Playbook §12)"]
    problems = []
    for label in RULE_LINES:
        m = re.search(rf"^[ \t]*-[ \t]*\*\*{re.escape(label)}\*\*[ \t]*:([^\n]*)$", body, re.M)
        if not m:
            problems.append(f"`{RULES_HEADING}`: the line `{label}` is missing")
        elif unfilled(m.group(1)):
            problems.append(f"`{RULES_HEADING}`: `{label}` is still to fill")
    return problems


def check_stories(prd: str) -> list[str]:
    """What the next skills would lose: they read the stories from the PRD, and one written in another shape is not there for them."""
    if lost := story_lines.problem(prd):
        return [lost]
    return [] if story_lines.read(prd) else ["PRD: no user story can be read — write each as `- **US-N.** As a …`"]


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def record(prd: str, date: str, request: str, decision: str, reason: str, by: str) -> str:
    """The PRD with one more row in `## Scope changes`; the section is created at the end the first time."""
    if decision not in DECISIONS:
        raise ValueError(f"decision is one of {', '.join(DECISIONS)}, not {decision!r}")
    row = f"| {_cell(date)} | {_cell(request)} | {decision} | {_cell(reason)} | {_cell(by)} |"
    m = _heading(prd, CHANGES_HEADING)
    if not m:
        return prd.rstrip("\n") + f"\n\n{CHANGES_HEADING}\n\n{TABLE_HEAD}\n{row}\n"
    nxt = re.search(r"^## ", prd[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(prd)
    lines = prd[m.end():end].split("\n")
    head = next((i for i, line in enumerate(lines) if line.startswith("| Date |")), None)
    if head is None:   # the section exists without its table: the table goes at the end of the section
        body = "\n".join(lines).rstrip("\n") + f"\n\n{TABLE_HEAD}\n{row}\n"
        tail = prd[end:]
        return prd[:m.end()] + body + ("\n" + tail if tail else "")
    last = head
    while last + 1 < len(lines) and lines[last + 1].startswith("|"):   # the row goes right after the table, before any note
        last += 1
    lines.insert(last + 1, row)
    return prd[:m.end()] + "\n".join(lines) + prd[end:]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("op", choices=("check", "record"))
    ap.add_argument("project_root", type=Path)
    ap.add_argument("--request")
    ap.add_argument("--decision", choices=DECISIONS)
    ap.add_argument("--reason")
    ap.add_argument("--by", default="user")
    ap.add_argument("--date", default=_date.today().isoformat(), help="YYYY-MM-DD")
    a = ap.parse_args(argv)
    path = a.project_root / ".workflow" / "PRD.md"
    if not path.is_file():
        if a.op == "record":
            print(f"no PRD at {path}", file=sys.stderr)
            return 2
        return 0   # nothing to apply the rules to yet
    prd = path.read_text(encoding="utf-8")
    if a.op == "check":
        problems = check(prd) + check_stories(prd)
        print("\n".join(problems) if problems else f"Scope rules complete. Stories read: {len(story_lines.read(prd))}.")
        return 1 if problems else 0
    if not (a.request and a.decision and a.reason):
        print("record needs --request, --decision and --reason", file=sys.stderr)
        return 2
    try:
        _date.fromisoformat(a.date)
    except ValueError:
        print(f"--date must be YYYY-MM-DD, not {a.date!r}", file=sys.stderr)
        return 2
    path.write_text(record(prd, a.date, a.request, a.decision, a.reason, a.by), encoding="utf-8")
    print(f"recorded in {CHANGES_HEADING}: {a.decision} — {a.request}. Append history: "
          f"update_meta.py {a.project_root} append-history --skill prd-from-idea")
    return 0


if __name__ == "__main__":
    sys.exit(main())
