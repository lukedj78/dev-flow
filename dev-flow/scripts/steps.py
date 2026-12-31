#!/usr/bin/env python3
"""steps.py — the steps before there is code: which are done, with which skill and what result, and which the user agreed to skip.

    steps.py list  <root>                      every step with its state (exit 1 while one that is due is missing)
    steps.py ready <root> --for prd|design|sprints|code      may that begin? exit 1 with what is missing
    steps.py skip  <root> --step wireframes --why "<why>" --asked "<the question>" --option do="<as shown>" \\
                   --option skip="<as shown>" --user-said "<their words>"
    steps.py skip  <root> --step gaps --why "<why>" --assumed "<nobody there>"      an autonomous run

On a real project (2026-12-31) a market look that covered two channels was marked done, the full check was left out without
a question, a style was drawn by hand with no starting point, and the sprints came before the design. Nothing stopped any of
it. Here a step is done when its result is on disk, or skipped by the user, asked that question; never by the agent alone.

What this can see: files, their tables and links, the answers recorded, the skill named in the history. What it cannot: whether
a page was really read, whether a comparison is good, whether a skill's instructions were followed. That is why the recap
(choices.py) shows the user what was skipped, and the report of the search is a file they can open.

Checked by `set-phase` on projects that `init_workflow.py` started with `stack_config.steps`. An older one is only told.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import choices  # noqa: E402
import eve_integrations_gate  # noqa: E402
import meta_io  # noqa: E402
import phases  # noqa: E402
import wireframes_gate  # noqa: E402

KEY = "steps"
REPORT = ".workflow/inventory.md"
# step: what it is, for the user and for the recap. `gaps` is what the search could not cover; `order` is the sprints before the drawings.
STEPS = {
    "research": "looking at what exists already",
    "gaps": "what the search did not cover",
    "look": "the style, from a starting point the user chose",
    "wireframes": "every screen drawn and approved",
    "tasks": "the tasks, with the screens brought back into them",
    "integrations": "the tour of eve's ready-made integrations",
    "order": "the sprints only after the design and the wireframes",
}
# The starting point of the look, and the skill that owns it. None: written by hand, from the user's file, preset or words.
LOOK_SKILL = {"figma": "figma-to-design-md", "images": "image-to-design-md", "site": "url-to-design-md", "refero": "url-to-design-md",
              "own-file": None, "preset": None, "described": None}
STYLE = "other: visual style"
INSIDE, OUTSIDE = ("house", "tools", "claude"), {"github": r"github\.com", "reddit": r"reddit\.com|redd\.it",
                                                "hacker-news": r"news\.ycombinator\.com|hn\.algolia\.com", "web": r"[^/\s)]+"}
ENOUGH = 3   # competitors compared, and complaints of their users
LINK = re.compile(r"https?://[^\s)>\]|]+")
EMPTY = re.compile(r"^(?:|[-—?.…]+|tbd|todo|n/?[ad]|unknown|<.*>)$", re.I)
SCREEN = re.compile(r"^[A-Z]{1,3}\d{1,3}[a-z]?$")   # as in wireframe-canvas/scripts/wireframes.py
TEMPLATE = """# What exists already

> One row for each place. Nothing found: say so, with the link of the search. Could not look: `not covered: <why>` under Found.
> The headings and the first column stay in English: a script reads them.

## Where I looked

| Where | Looked for | Found | Link |
|---|---|---|---|
| house | | | |
| tools | | | |
| claude | | | |
| github | | | |
| reddit | | | |
| hacker-news | | | |
| web | | | |
"""
MARKET = """
## Competitors

| Name | What it does | Price | What is missing | Link |
|---|---|---|---|---|

## Complaints

| What their users complain about | Product | Link |
|---|---|---|
"""


def config(meta: dict) -> dict:
    got = choices.part(meta, "stack_config").get(KEY)
    return got if isinstance(got, dict) else {}


def strict(meta: dict) -> bool:
    return KEY in choices.part(meta, "stack_config")


def answer(meta: dict, choice: str) -> str:
    return str(choices.part(choices.records(meta), choice).get("answer") or "")


def skipped(meta: dict, step: str, about: list | None = None) -> bool:
    """The user agreed to do without it. For `gaps`, to do without exactly these."""
    r = config(meta).get(step)
    if not isinstance(r, dict) or not (r.get("assumed") or r.get("user_said") and r.get("asked")):
        return False
    return about is None or set(about) <= set(r.get("about") or [])


def table(text: str, heading: str) -> list:
    """The rows under `## heading`, without its header."""
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in (m[1] if m else "").splitlines() if x.lstrip().startswith("|")]
    return [r for r in rows[1:] if not all(set(c) <= set("-: ") for c in r)]


def full(row: list, n: int) -> bool:
    return len(row) >= n and not any(EMPTY.match(c) for c in row[:n])


def gaps(text: str, market: bool) -> list:
    """What the report of the search does not cover, one line each."""
    out, rows = [], {r[0].strip("`* ").lower(): r for r in table(text, "Where I looked")}
    for where in (*INSIDE, *OUTSIDE):
        row = rows.get(where)
        if row and len(row) > 2 and (m := re.match(r"not covered:?\s*(.*)", row[2], re.I)):
            out.append(f"{where}: not covered" + (f" ({m[1]})" if m[1] else ", and no reason written"))
        elif not row or not full(row, 3):
            out.append(f"{where}: nothing written")
        elif where in OUTSIDE and not re.search(rf"https?://(?:[\w-]+\.)*(?:{OUTSIDE[where]})(?=[/\s)?#|]|$)", " ".join(row)):
            out.append(f"{where}: no link to what was read")
    if market:
        for heading, columns, what in (("Competitors", 5, "with what they do, price, what is missing and link"), ("Complaints", 3, "of their users, with link")):
            good = {m[0] for r in table(text, heading) if full(r, columns) and (m := LINK.search(" ".join(r)))}
            if len(good) < ENOUGH:
                out.append(f"{heading.lower()}: {len(good)} of {ENOUGH} {what}")
    return out


def founder(meta: dict) -> bool:
    """The founder path has its own research and its own gate (founder_gate.py)."""
    f = meta.get("founder")
    return isinstance(f, dict) and f.get("decision") != "bypassed"


def report_gaps(root: Path, meta: dict) -> list | None:
    """None when there is no report."""
    path = root / REPORT
    return gaps(path.read_text(encoding="utf-8", errors="replace"), answer(meta, "market-check") == "quick") if path.is_file() else None


def market(root: Path, meta: dict, skill: str) -> str | None:
    if founder(meta):
        return None
    got = answer(meta, "market-check")
    if not got:
        return "nobody asked the user how much of the market to look at: choices.py record --choice market-check"
    return ("the user chose the full check, and founder-intelligence is not under way (founder.py start). If they changed their mind, "
            "ask again and record it") if got == "full" else None


def research(root: Path, meta: dict, skill: str) -> str | None:
    if founder(meta) or skipped(meta, "research"):
        return None
    inv = choices.part(meta, "inventory")
    if not inv:
        return "not done (inventory.py report, then record)"
    if inv.get("verdict") == "skipped":
        return "the agent skipped it, and the user was not asked"
    left = report_gaps(root, meta)
    if left is None:
        return f"there is a verdict and no {REPORT}: write what was looked at and found (inventory.py report)"
    if left and not skipped(meta, "gaps", left):
        return ("not covered, and the user has not said that it is enough:\n" + "\n".join(f"  - {x}" for x in left)
                + "\n  Look there, or tell the user what is missing and ask (step `gaps`)")
    return None


def ran(root: Path, meta: dict, owner: str, now: str) -> bool:
    made = choices.part(choices.part(meta, "artifacts"), ".workflow/DESIGN.md").get("produced_by")
    return owner in {now, made, *(h.get("skill") for h in meta.get("history") or [] if isinstance(h, dict))}


def agent_only(meta: dict) -> bool:
    return choices.part(meta, "stack").get("framework") == "agent"


def look(root: Path, meta: dict, skill: str) -> str | None:
    if agent_only(meta) or skipped(meta, "look"):
        return None
    got = answer(meta, "look-from")
    if got not in LOOK_SKILL:
        return "nobody asked the user what the style starts from: choices.py record --choice look-from (stack-decisions.md §The look)"
    owner = LOOK_SKILL[got]
    if owner and not ran(root, meta, owner, skill):
        return f"the user chose to start from {got}, and {owner} has not run: use that skill, and pass --skill {owner}"
    if owner == "url-to-design-md" and not any((root / ".workflow" / x).exists() for x in ("design-source.md", "design-source")):
        return "url-to-design-md leaves .workflow/design-source.md beside DESIGN.md, and it is not there: run its scripts"
    if not (root / ".workflow/DESIGN.md").is_file():
        return ".workflow/DESIGN.md is not there"
    if got == "described" and not answer(meta, STYLE):
        return f"written by hand: show the user the colours, type and a sample screen, and record their yes (--choice \"{STYLE}\")"
    return None


def wireframes(root: Path, meta: dict, skill: str) -> str | None:
    if agent_only(meta) or skipped(meta, "wireframes"):
        return None
    passed, why = wireframes_gate.verify(root, meta)
    if not passed:
        return why.splitlines()[0]
    return "the agent skipped them, and the user was not asked" if choices.part(meta, "wireframes").get("skipped") else None


def screens(text: str) -> list:
    """The IDs of the screen inventory, from every table with ID, Stories and States."""
    out, at = [], None
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            at = None
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        low = [x.lower() for x in c]
        if at is None:
            at = low.index("id") if {"id", "stories", "states"} <= set(low) else -1
        elif 0 <= at < len(c) and SCREEN.match(c[at]):
            out.append(c[at])
    return out


def named(text: str) -> set:
    """The screens that the `Screens:` lines of tasks.md name. A task that was cut builds nothing."""
    out, cut = set(), False
    for line in text.splitlines():
        if re.match(r"- (?:~~)?\[", line):
            cut = "~~" in line.split("**")[0]
        elif not cut and (m := re.match(r"\s+[-*]\s+Screens:\s*(.*)", line)):
            out |= {x for x in re.split(r"[\s,;]+", m[1].split("—")[0]) if SCREEN.match(x)}
    return out


def tasks(root: Path, meta: dict, skill: str) -> str | None:
    wf, path = choices.part(meta, "wireframes"), root / ".workflow/tasks.md"
    if agent_only(meta) or skipped(meta, "tasks"):
        return None
    if not path.is_file():
        return "no .workflow/tasks.md (prd-to-tasks)"
    if wf.get("skipped"):   # whether the user agreed to that is the step before
        return None
    listed = root / str(wf.get("inventory") or "docs/wireframes/screen-inventory.md")
    if not listed.is_file():
        return "waits for the screen inventory"
    drawn, have = screens(listed.read_text(encoding="utf-8", errors="replace")), named(path.read_text(encoding="utf-8", errors="replace"))
    out = []
    if left := [x for x in drawn if x not in have]:
        out.append(f"no task builds {', '.join(left)}")
    if gone := sorted(have - set(drawn)):
        out.append(f"tasks.md names screens that are not drawn: {', '.join(gone)}")
    return ("; ".join(out) + ". Add the missing tasks, or `Screens: A1, A2` under the task that builds them (prd-to-tasks §After the wireframes)") if out else None


def integrations(root: Path, meta: dict, skill: str) -> str | None:
    if not eve_integrations_gate.applies(meta) or skipped(meta, "integrations"):
        return None
    passed, why = eve_integrations_gate.verify(root, meta)
    if not passed:
        return why
    d = eve_integrations_gate.decision(meta)
    if "skipped" in d:
        return "the agent skipped the tour, and the user was not asked"
    return None if d.get("assumed") or d.get("asked") else "the user's words are there, not the question they answered: eve_integrations.py record --asked --option"


CHECKS = {"market": market, "research": research, "look": look, "wireframes": wireframes, "tasks": tasks, "integrations": integrations}
# When each has to be settled. Every line includes what it alone adds: a project crosses them in order, or all at once.
DUE = {"prd": ("market", "research"), "design": ("look",), "sprints": ("look", "wireframes", "tasks", "integrations"),
       "code": ("look", "wireframes", "tasks", "integrations")}
CROSSING = {"prd": "prd_drafted", "design": "design_extracted", "code": "monorepo_initialized"}


def problems(root: Path, meta: dict, what: str, skill: str = "") -> list:
    return [f"{step}: {why}" for step in DUE[what] if (why := CHECKS[step](root, meta, skill))]


def refusal(root: Path, meta: dict, cur: int, new: int, skill: str = "") -> str | None:
    """For update_meta.py: what the phases being crossed still miss. An older project is never stopped."""
    if not strict(meta):
        return None
    left = [x for what, phase in CROSSING.items() if cur < phases.PHASES.index(phase) <= new for x in problems(root, meta, what, skill)]
    return "\n".join(dict.fromkeys(left)) or None


def before_sprints(root: Path, meta: dict) -> list:
    """For scrum: the issues are made after the drawings. Nothing once the work is on the tracker, when there is code, or when the user wants them first."""
    at = phases.index(meta.get("phase"))
    if skipped(meta, "order") or choices.part(meta, "tracker").get("issue_map") or (at or 0) >= phases.PHASES.index("monorepo_initialized"):
        return []
    return problems(root, meta, "sprints")


def remedy(root: Path) -> str:
    me = f"python3 {Path(__file__).resolve()}"
    return (f"  Fix:  do the step with the skill that owns it. `{me} list {root}` shows them all\n"
            f"  Skip: ask the user first, then {me} skip {root} --step <{'|'.join(STEPS)}> --why \"<why>\" --asked \"<the question>\"\n"
            f"        --option do=\"<as shown>\" --option skip=\"<as shown>\" --user-said \"<their words>\"")


def due(meta: dict) -> set:
    """The steps that the project's phase has already gone past, or is at."""
    at = phases.index(meta.get("phase")) or 0
    return {s for what, phase in CROSSING.items() if at >= phases.PHASES.index(phase) for s in DUE[what]}


def listing(root: Path, meta: dict) -> str:
    lines = []
    for step, check in CHECKS.items():
        why = check(root, meta, "")
        if step == "integrations" and not eve_integrations_gate.applies(meta) or agent_only(meta) and step in ("look", "wireframes", "tasks"):
            continue
        r = config(meta).get("gaps" if step == "research" and not skipped(meta, "research") else step)
        how = ""
        if not why and isinstance(r, dict):
            how = (" — skipped, nobody was asked: " + str(r["assumed"])) if r.get("assumed") else f" — {'without: ' + '; '.join(r['about']) if r.get('about') else 'skipped'}, the user: «{r.get('user_said')}»"
        elif not why and step == "look":
            how = f" — from {answer(meta, 'look-from')}, {LOOK_SKILL.get(answer(meta, 'look-from')) or 'by hand'}"
        label = "how much of the market to look at" if step == "market" else STEPS[step]
        lines.append(f"  {'✗' if why else '✓'} {step} ({label}){': ' + why if why else how}")
    return "\n".join(lines)


def note(root: Path, meta: dict, code: bool) -> str | None:
    """For show_state.py, until there is code."""
    if code or not any(f(root, meta, "") for f in CHECKS.values()):
        return None
    if strict(meta):
        return "Steps: each one is done with its skill, or skipped by the user, asked. set-phase refuses what is missing when its turn comes\n" + listing(root, meta)
    late = [f"  ✗ {s}: {why}" for s, f in CHECKS.items() if s in due(meta) and (why := f(root, meta, ""))]
    return "Steps: this project began before they were checked. Nothing is blocked; tell the user what was never done, and ask\n" + "\n".join(late) if late else None


def skip(a: argparse.Namespace) -> str:
    said, assumed, why = a.user_said.strip(), a.assumed.strip(), a.why.strip()
    choices.either(said, assumed)
    if not why:
        raise ValueError("--why is empty: the user reads it in the recap")
    if assumed and (a.asked or a.option):
        raise ValueError("--assumed is for a run where nobody was asked: no --asked or --option with it")
    row = {"why": why, **({"assumed": assumed} if assumed else {"asked": asked.shown(a.asked, a.option, "skip", ("do", "skip")), "user_said": said})}

    def edit(meta: dict, now: str) -> None:
        if assumed and choices.present(meta):
            raise ValueError("the user has answered other questions of this project, so they are there: ask them")
        if a.step == "gaps":
            left = report_gaps(a.root, meta)
            if left is None:
                raise ValueError(f"no {REPORT} yet: `gaps` is about what a search did not cover (inventory.py report)")
            if not left:
                raise ValueError("the report has no gap")
            row["about"] = left
        meta.setdefault("stack_config", {}).setdefault(KEY, {})[a.step] = {**row, "decided_at": now}
        reason = f"{why} (the user: «{said}»)" if said else f"{why} (assumed: {assumed})"   # what each older gate reads
        if a.step == "research":
            meta["inventory"] = {"verdict": "skipped", "reason": reason, "searched": [], "not_covered": [], "summary": "", "ran_at": now}
        elif a.step == "wireframes":
            if choices.part(meta, "wireframes").get("approved_by_user") is True:
                raise ValueError("the wireframes are approved: there is nothing to skip")
            meta["wireframes"] = {"skipped": True, "reason": reason, "recorded_at": now}
        elif a.step == "integrations":
            meta["stack_config"]["eve_integrations"] = {"skipped": reason, "decided_at": now}
    choices.change(a.root, edit)
    return f"{a.step}: skipped — " + (f"assumed: {assumed}" if assumed else f"the user: «{said}»") + "".join(f"\n  - {x}" for x in row.get("about", []))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = {x: sub.add_parser(x) for x in ("list", "ready", "skip")}
    for p in c.values():
        p.add_argument("root", type=Path)
    c["ready"].add_argument("--for", dest="what", required=True, choices=sorted(DUE))
    c["skip"].add_argument("--step", required=True, choices=list(STEPS))
    c["skip"].add_argument("--why", required=True)
    asked.add_arguments(c["skip"], ("do", "skip"))
    c["skip"].add_argument("--user-said", default="")
    c["skip"].add_argument("--assumed", default="", help="autonomous run: why nobody was asked")
    a = ap.parse_args(argv)
    a.root = a.root.resolve()
    try:
        if a.cmd == "skip":
            print(skip(a))
            return 0
        path = a.root / ".workflow" / "meta.json"
        if not path.is_file():
            raise ValueError(f"no .workflow/meta.json in {a.root}")
        meta = meta_io.load_or_exit(path)
        if a.cmd == "list":
            print(listing(a.root, meta))
            return 1 if any(CHECKS[s](a.root, meta, "") for s in due(meta)) else 0
        left = before_sprints(a.root, meta) if a.what == "sprints" else problems(a.root, meta, a.what)
        if left:
            print("\n".join(f"✗ {x}" for x in left) + "\n" + remedy(a.root))
            if not strict(meta):
                print("  This project began before the steps were checked: nothing is blocked. Tell the user, and let them say.")
            return 1 if strict(meta) else 0
        print(f"✓ {a.what}: nothing missing before it")
        return 0
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
