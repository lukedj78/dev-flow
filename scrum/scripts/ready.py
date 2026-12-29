"""ready.py — GitHub: can an issue be planned, and built? A library, for plan.py and for `feature-build`: one meaning of "it has criteria",
of "it comes after another", and of "somebody of the project wrote it". Reads only. Stdlib only."""
from __future__ import annotations

import re

import flow

SECTION = r"^#+[ \t]*(?:%s)[^\n]*\n(.*?)(?=^#+[ \t]|\Z)"
CRITERIA = re.compile(SECTION % "criteri di accettazione|acceptance criteria", re.I | re.M | re.S)
ACCEPTANCE = re.compile(r"^\s*[-*]\s*(?:acceptance|accettazione):\s*\S", re.I | re.M)
DEPENDS = re.compile(SECTION % "dipendenze|dependencies", re.I | re.M | re.S)
BEFORE = re.compile(r"\b(?:prima|before)\s*:(.*?)(?=\b(?:dopo|after)\s*:|\Z)", re.I | re.S)


def can_write(board: flow.Board, said: dict) -> bool:
    """Is this issue or comment by somebody who can write to the repository, or by its own workflow? `flow.ours` is not enough:
    a member of the organization, or somebody invited only to read, passes it and has no write access."""
    who = (said.get("user") or {}).get("login") or ""
    if not flow.ours(said) or who == "github-actions[bot]":
        return flow.ours(said)
    known = board.__dict__.setdefault("writers", {})
    if who not in known:
        try:
            known[who] = board.call("GET", f"/collaborators/{who}/permission")["permission"] in ("admin", "write")
        except RuntimeError as e:
            if "404" not in str(e):
                raise   # not known is not a no: the command stops and says so
            known[who] = False
    return known[who]


def has_criteria(body: str) -> bool:
    m = CRITERIA.search(body)
    return bool(m and re.search(r"^\s*[-*]\s*(?:\[[ xX]\]\s*)?\S", m.group(1), re.M) or ACCEPTANCE.search(body))


def waits_for(board: flow.Board, issue: dict, open_ones: dict[int, dict]) -> list[int]:
    """The open issues this one comes after: GitHub's own `blocked by`, and what its Dependencies section names, by number or title.
    By title only one the project wrote: anybody can open an issue with the title of another and hold it."""
    n, body = issue["number"], (issue.get("body") or "").replace("\r\n", "\n")
    try:
        found = {x["number"] for x in board.pages(f"/issues/{n}/dependencies/blocked_by") if x["state"] == "open"}
    except RuntimeError as e:
        if "404" not in str(e):
            raise
        found = set()   # a GitHub without issue dependencies
    section = DEPENDS.search(body)
    before = BEFORE.search(section.group(1)) if section else None
    if before:
        text = before.group(1)
        found |= {int(x) for x in re.findall(r"(?<![\w/])#(\d+)\b", text)} & set(open_ones)
        found |= {k for k, i in open_ones.items() if len(i["title"]) > 8 and i["title"].lower() in text.lower() and can_write(board, i)}
    return sorted(found - {n})
