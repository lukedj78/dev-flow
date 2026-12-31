#!/usr/bin/env python3
"""tasks_file.py — what `.workflow/tasks.md` says of each task, and what changed since its issue was told. A library:
changed.py, flow.py, github_sync.py and meta_tracker.py read tasks through it.

A task's **revision** is a digest of its text without the title, the `Estimated:`, `Priority:`, `Area:` and
`Risk:` hints and the checkbox, which belong to the tracker once the issue exists. `meta.json#tracker.task_revs` holds, by task_key, the
revision the issue was last told; a cut task's revision is the word `cut`. Stdlib only.
"""
from __future__ import annotations

import difflib
import hashlib
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task_lines  # noqa: E402
from task_key import task_key  # noqa: E402

TASKS = ".workflow/tasks.md"
HINT = re.compile(r"^\s*- (?:Estimated|Priority|Area|Risk|Screens):", re.I)
CUT = re.compile(r"\s*\bcut\b\s*(.*)$", re.I)
VERSIONS = 200   # how far back in the history of tasks.md an old text is looked for
ALIKE = 0.6      # two titles closer than this may be one task renamed


def tasks(text: str) -> dict[str, dict]:
    """Every task by its key: title, lines (as github_sync writes them in the issue), cut, why, rev."""
    out: dict[str, dict] = {}
    for t in task_lines.read(text)[0]:
        line, cut, body, why = t["line"], t["cut"], t["body"], ""
        if cut:
            body, _, tail = line.split("**", 2)[-1].rpartition("~~")
            body = re.sub(r"^\s*— ", "", body)
            why = CUT.sub(r"\1", tail).strip()
        head = (line.rpartition("~~")[0] if cut else line).replace("~~", "").split(" — ")[0]
        lines = [body.strip()] if body.strip() else []
        lines += [x.replace("~~", "")[2:].rstrip() for x in t["extra"] if not HINT.match(x)]
        out.setdefault(task_key(head), {"title": t["title"], "lines": lines, "cut": cut, "why": why})
    for t in out.values():
        while t["lines"] and not t["lines"][-1]:
            t["lines"].pop()
        t["rev"] = "cut" if t["cut"] else revision(t["lines"])
    return out


def revision(lines: list[str]) -> str:
    words = " ".join(" ".join(lines).split())
    return hashlib.sha1(words.encode("utf-8")).hexdigest()[:12]


def only_form(was: list[str] | None, now: list[str]) -> bool:
    """The same words, written another way: capitals, emphasis, quotes, the punctuation that ends or joins a phrase, where a line breaks, the order
    of the lines. A number, a sign or a word that changes is a change. An old text that cannot be found is never called the same."""
    def plain(line: str) -> str:
        line = re.sub(r"\*\*|~~|[`\"'“”‘’«»]", "", line.lower())
        return " ".join(re.sub(r"[.,;:!](?=\s|$)|(?:(?<=\s)|^)[—–-](?=\s)", " ", line).split())
    if was is None:
        return False
    a, b = [x for x in map(plain, was) if x], [x for x in map(plain, now) if x]
    return " ".join(a) == " ".join(b) or sorted(a) == sorted(b)


def read(root: Path) -> dict[str, dict]:
    try:
        return tasks((root / TASKS).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def past(root: Path):
    """The committed versions of tasks.md, newest first. None at all outside Git or in a shallow clone's missing part."""
    def git(*args: str) -> str | None:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8")
        return r.stdout if r.returncode == 0 else None

    for sha in (git("log", f"-n{VERSIONS}", "--format=%H", "--", TASKS) or "").split():
        text = git("show", f"{sha}:./{TASKS}")
        if text is not None:
            yield tasks(text)


def changes(root: Path, tracker: dict) -> dict:
    """What tasks.md says today that the issues were not told. Reads files and Git only.

    changed   the text is different (`form_only`: in form, not in words)
    cut       struck through since
    renamed   same text, another title     maybe     a similar title: a person or an agent decides
    gone      the line is no longer there  untold    issues with no recorded revision (projects older than it)
    """
    issue_map, revs = tracker.get("issue_map") or {}, tracker.get("task_revs") or {}
    now = read(root)
    out: dict[str, list] = {k: [] for k in ("changed", "cut", "renamed", "maybe", "gone", "untold")}
    if not now:
        return out
    orphans = {k: v for k, v in issue_map.items() if k not in now}
    fresh = {k: t for k, t in now.items() if k not in issue_map and not t["cut"]}
    differ = {k for k in issue_map if k in now and k in revs and revs[k] != now[k]["rev"]}
    history = list(past(root)) if orphans or differ else []

    def before(key: str, rev: str | None) -> dict | None:
        return next((v[key] for v in history if key in v and rev in (None, v[key]["rev"])), None)

    for key, issue in issue_map.items():
        row = {"issue": issue, "key": key}
        if key in now:
            t = now[key]
            row.update(title=t["title"], rev=t["rev"])
            if key not in revs and not t["cut"]:
                out["untold"].append(row)
            elif t["cut"] and revs.get(key) != "cut":
                out["cut"].append({**row, "why": t["why"]})
            elif key in differ:
                old = before(key, revs[key])
                out["changed"].append({**row, "was": old["lines"] if old else None, "now": t["lines"],
                                       "form_only": only_form(old["lines"] if old else None, t["lines"])})
            continue
        old = before(key, None)
        row["old_title"] = old["title"] if old else None
        same = [k for k, t in fresh.items() if t["lines"] and t["rev"] == revs.get(key)]
        rivals = [k for k in orphans if revs.get(k) == revs.get(key)]
        if len(same) == 1 and len(rivals) == 1:
            out["renamed"].append({**row, "to": same[0], "title": fresh[same[0]]["title"]})
            continue
        near = [(difflib.SequenceMatcher(None, old["title"].lower(), t["title"].lower()).ratio(), k)
                for k, t in fresh.items()] if old else []
        score, best = max(near, default=(0, None))
        if score >= ALIKE:
            out["maybe"].append({**row, "to": best, "title": fresh[best]["title"]})
        else:
            out["gone"].append(row)
    return out


def tell(tracker: dict, root: Path, keys) -> None:
    """Record that the issues of these tasks say what tasks.md says now."""
    now = read(root)
    known = {k: now[k]["rev"] for k in keys if k in now}
    if known:
        tracker.setdefault("task_revs", {}).update(known)
