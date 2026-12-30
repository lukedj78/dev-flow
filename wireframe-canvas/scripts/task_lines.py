"""task_lines.py — the one reading of the task lines of `.workflow/tasks.md`. A library: scrum's tasks_file.py and
github_sync.py read through it, and so does wireframe-canvas, which carries a copy (lint_skills.py keeps it identical).

A task is `- [ ] **Title** — text`. The text is optional: `prd-to-tasks` writes the Setup tasks as
`- [ ] **Title** *(addressed by …)*`. Three scripts each had a pattern of their own, and two of them dropped those tasks
without a word (issue 165). So an open checkbox nobody can read is returned too, for the caller to stop on. Stdlib only.
"""
from __future__ import annotations

import re

SKIP = ("Non-goals", "Open questions")
TASK = re.compile(r"^- \[([ xX])\] \*\*(.+?)\*\*(?: — |\s*)(.*)$")
OPEN = re.compile(r"^\s*[-*+]\s*\[\s*\](?!\s*~~)")


def read(text: str) -> tuple[list[dict], list[tuple[int, str]]]:
    """The tasks in order, and the open checkboxes that are not readable as one: (line number, line).

    A task: n, line; title and body without strikethrough; done; cut (struck through); epic and story, the `## ` and
    `### ` headings above it or None; extra, the indented lines under it as they are written.
    """
    tasks: list[dict] = []
    unread: list[tuple[int, str]] = []
    epic, story, cur, skip = None, None, None, False
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            epic, story, cur = line[3:].strip(), None, None
            skip = epic.startswith(SKIP)
            continue
        if line.startswith("### "):
            story, cur = line[4:].strip(), None
            continue
        if skip:
            continue
        if m := TASK.match(line.replace("~~", "")):
            cur = {"n": n, "line": line, "title": m.group(2), "body": m.group(3), "done": m.group(1) != " ",
                   "cut": "~~" in line.split("**")[0], "epic": epic, "story": story, "extra": []}
            tasks.append(cur)
        elif cur is not None and line.startswith("  "):
            cur["extra"].append(line)      # a checkbox in here is a detail of the task, and stays in its text
        elif line.strip():
            cur = None
            if OPEN.match(line):
                unread.append((n, line.strip()))
    return tasks, unread


def complaints(unread: list[tuple[int, str]]) -> list[str]:
    return [f"line {n}: not readable as a task, write `- [ ] **Title** — text`: {line}" for n, line in unread]
