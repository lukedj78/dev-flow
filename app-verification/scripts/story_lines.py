"""story_lines.py — the one reading of the user stories of `.workflow/PRD.md`. A library: scope.py reads through it, and so do
app-verification and qa-testing, which carry a copy (lint_skills.py keeps it identical).

The template writes `- **US-1.** As a …`. Projects also wrote `- **US-1 (P1).** …`, `- **US-1:** …`, `* **US-3.1** …`,
`- **US-1. Title.** As a …`, the same with no bullet, and `### US-1 — Title`: all are read. What names a story in any other way is
returned too, for the caller to say: a PRD whose stories were all lost used to count 0, without a word. Stdlib only.
"""
from __future__ import annotations

import re

ID = r"US-\d+(?:\.\d+)*"
STORY = re.compile(
    rf"^\s*(?:[-*+]\s+)?\*\*(?P<bold>{ID})(?![\w-])(?P<inside>[^*\n]*)\*\*(?P<after>[^\n]*)$"
    rf"|^#{{3,6}}\s+(?P<head>{ID})(?![\w-])(?P<title>[^\n]*)$", re.M)
MENTION = re.compile(rf"\b{ID}\b")
# a decision taken on a story, or one that left the PRD: it names it and does not define it
RECORD = re.compile(r"^## Scope changes\b.*?(?=^## |\Z)", re.M | re.S)


def _words(text: str) -> str:
    """`(P1). Title.` → `Title.`"""
    return re.sub(r"^\s*(?:\([^)]*\))?\s*[.:—–-]*\s*", "", text).strip()


def read(prd: str) -> list[tuple[str, str]]:
    """(id, sentence) in order, each story once. A table or a sentence that names US-N is not a story."""
    out: dict[str, str] = {}
    for m in STORY.finditer(prd):
        parts = [m["title"]] if m["head"] else [m["inside"], m["after"]]
        said = " ".join(x for x in map(_words, parts) if x)
        if said:
            out.setdefault(m["head"] or m["bold"], said)
    return list(out.items())


def unread(prd: str) -> list[tuple[str, int]]:
    """(id, the first line that names it) for every story named and never read as one."""
    known, out = {sid for sid, _ in read(prd)}, {}
    body = RECORD.sub(lambda m: "\n" * m.group().count("\n"), prd)   # the line numbers stay
    for n, line in enumerate(body.splitlines(), 1):
        for sid in MENTION.findall(line):
            if sid not in known:
                out.setdefault(sid, n)
    return sorted(out.items(), key=lambda x: [int(d) for d in re.findall(r"\d+", x[0])])


def problem(prd: str) -> str | None:
    """One line that says which stories were lost, or None."""
    lost = unread(prd)
    return lost and ("PRD: " + ", ".join(f"{sid} (line {n})" for sid, n in lost) + " mentioned but not read as stories — write each "
                     "as `- **US-N.** As a …`") or None
