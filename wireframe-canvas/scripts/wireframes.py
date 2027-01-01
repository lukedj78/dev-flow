#!/usr/bin/env python3
"""The wireframe step as commands: check the screen inventory, record the user's approval, track the PNGs.

    wireframes.py coverage <root>                      every PRD story maps to >= 1 screen; every row has states;
                                                       how many files the canvas will hold, against its limit
    wireframes.py blocks   <root> [--area B] [--search "404 offline"] [--all] [--file <registry.json>]
                                                       the library's ready-made blocks that fit each screen, before it is drawn
    wireframes.py argument <root>                      the public area's page argument is complete (or not needed)
    wireframes.py like     <root> --as own|site|library|new [--from <link or file>] --looked "<projects looked at>" --asked … --option … --user-said …
                                                       what the sign-in, error and empty pages start from: the user's answer
    wireframes.py canvas   <root>                      the Design canvas holds every screen, 1440 and 390 wide (docs/wireframes/canvas.json)
    wireframes.py canvas   <root> --other "<where>" --asked … --option design=… --option other=… --user-said …
                                                       the user agreed to draw somewhere else
    wireframes.py area     <root> --area B --first B1 --user-said "<their words>"    one screen shown, before the others of its area
    wireframes.py area     <root> --area B --user-said "<their words>"               the whole area, reviewed by the user
                           [--together "<their words>"]  no first screen: the user had asked for all of them at once, and saw them so
                           [--no-blocks "<reason>"]    the list of the library's blocks cannot be read from here
    wireframes.py approve  <root> --canvas-url <url> [--canvas-url <second canvas>] --user-said "<their words>" [--artboards N]
                           [--no-argument "<reason>"]  public screens need docs/wireframes/page-argument.md
    wireframes.py approve  <root> --amend --screens A2,B1 --user-said "<their words>"
                                                       a change approved after the first approval, which stays recorded;
                                                       the whole canvas approved again is `--replace`
    wireframes.py skip     <root> --reason "..."       explicit opt-out, kept in meta.json
    wireframes.py pngs     <root>                      which docs/wireframes/png/<ID>-{desktop,phone}.png are missing,
                                                       or not 1440 and 390 wide
    wireframes.py targets  <root>                      story -> screens -> PNGs, as JSON
    wireframes.py comments <root> --repo O/N --ref <sha> --out <dir> [--map .workflow/github-issues.json] [--lang it]
                                                       one comment body per issue whose story maps to a screen,
                                                       in the language of the issues
    wireframes.py comments <root> --repo O/N --ref <new sha> --out <dir> --update [--changed] [--apply] [--adopt ID,ID|reworded]
                                                       GitHub: rewrite the comments already posted; --apply does it.
                                                       --changed (or --screens A2,B1): only where a screen changed
    wireframes.py posted   <root>                      record wireframes.screenshots_posted_at

`approve` and `skip` write `meta.json#wireframes`, which `dev-flow/scripts/update_meta.py set-phase` checks
before a project leaves `design_extracted` for the scaffold. Stdlib only. Exit 0 ok, 1 refused or gaps.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import asked  # vendored copy of dev-flow/scripts/asked.py, same rule
import blocks
import meta_io  # vendored copy of dev-flow/scripts/meta_io.py — lint_skills.py keeps the copies identical
import task_lines  # vendored copy of scrum/scripts/task_lines.py, same rule

INVENTORY = "docs/wireframes/screen-inventory.md"
PNG_DIR = "docs/wireframes/png"
ARGUMENT = "docs/wireframes/page-argument.md"
CANVAS = "docs/wireframes/canvas.json"   # a copy of the Design canvas's own project/canvas.json: its boards, with title and width
MORE_CANVASES = "canvas-[0-9]*.json"   # beside it, one for each other canvas, when the screens do not fit one: canvas-2.json
# The Design type's own limits, and publish_files' (read 2027-01-01). A board is a file; uploads are not, the index and a design system's files are.
CANVAS_FILES, CANVAS_PAGES, PUBLISH_FILES = 512, 40, 256
ROOM = 32   # files kept free on a canvas: the index, a design system, the boards a review adds
LIKE = {"own": "the same pages of another product of theirs", "site": "a page they like", "library": "the component library's block", "new": "nothing: drawn from DESIGN.md"}
SMALL_AREA = 2   # an area with more screens than this is shown one screen first
WIDTHS = {"desktop": 1440, "phone": 390}   # or a whole multiple, for a screenshot at a higher density
MIN_INVENTORY = 8
# A placeholder is a template slot or a marker, or a value that is nothing but dots — "closed Sundays… and August"
# is real content.
PLACEHOLDER = re.compile(r"<[^>]*>|\bTBD\b|\bTODO\b|^\s*(?:\.\.\.|…)\s*$")
# The idea's link word in the languages our users write in, or an arrow (references/page-argument.md).
IDEA_LINK = re.compile(r"\b(?:becomes|diventa|diventano|devient|wird|se convierte en|se torna|torna-se)\b|→|->", re.I)
PUBLIC_ROLE = re.compile(r"\b(?:visitors?|visitatori|visitatore|visiteurs?|besucher)\b", re.I)
ROLE_COLUMNS = ("roles", "role", "ruoli", "ruolo")
BLOCK_COLUMNS = ("block", "blocks", "blocco", "blocchi")
STORY = re.compile(r"\bUS-\d+\b")
SCREEN_ID = re.compile(r"^[A-Z]{1,3}\d{1,3}[a-z]?$")
# Words that one language has and the others our users write in do not: "per" is English too, "la" and "un" are French.
SPOKEN = {"it": re.compile(r"\b(?:che|della|delle|degli|dei|dello|nella|nel|alla|gli|sono|è|di)\b", re.I),
          "en": re.compile(r"\b(?:the|and|of|with|is|are|when|from|that)\b", re.I)}
# The first line of a comment posted on GitHub: how `comments --update` knows its own.
MARK = "<!-- dev-flow:wireframes -->"
# Changing a text here? Keep the old one in GENERATED below, or the comments already posted are no longer recognised.
COMMENT = {
    "en": {"intro": "**Wireframes** — approved canvas, the screens this issue's user story touches.",
           "desktop": "desktop", "phone": "phone", "attach": "attach", "inventory": "Inventory"},
    "it": {"intro": "**Wireframe** — canvas approvato: le schermate toccate dalla user story di questa issue.",
           "desktop": "desktop", "phone": "telefono", "attach": "da allegare", "inventory": "Inventario delle schermate"},
}

# A whole comment as `comment_body` writes it, with the mark or, before 2026-12-30, without. All of them are posted with
# the user's own account, so the text is the only sign of whose it is. An agent in a cloud session signs what it posts
# (SIGNATURE), so the signature is taken off before the comparison and put back on.
_SCREENS = (rf"(?:### [^\n]+\n\n(?:!\[[^\]\n]*\]\(https://github\.com/[^)\s]+/{re.escape(PNG_DIR)}/[^)\s]+\?raw=true\)\n){{2}}\n)+")
_CLOSE = rf": \[`{re.escape(INVENTORY)}`\]\(https://github\.com/[^)\s]+\)"
GENERATED = re.compile(rf"(?:{re.escape(MARK)}\n)?(?:{'|'.join(re.escape(w['intro']) for w in COMMENT.values())})\n\n"
                       rf"{_SCREENS}(?:{'|'.join(w['inventory'] for w in COMMENT.values())}){_CLOSE}")
# The same comment with its first line and its last label in other words: an agent put them in the project's language by
# hand before the script did (fitness game, 53 comments). A person may have written that line too, so it is asked.
REWORDED = re.compile(rf"(?:{re.escape(MARK)}\n)?[^\n]+\n\n{_SCREENS}[^\n:\[\]]{{1,80}}{_CLOSE}")
SIGNATURE = re.compile(r"\n+---\n+(?:_Generated by \[Claude Code\]\([^)\s]+\)_|🤖 Generated with \[Claude Code\]\([^)\s]+\))\s*\Z")
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}   # as in scrum's flow.py: on a public repository anyone comments


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def load(root: Path) -> tuple[Path, dict]:
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        sys.exit(f"No .workflow/meta.json at {root}")
    return path, json.loads(path.read_text())


def save(path: Path, meta: dict) -> None:
    meta["updated_at"] = now_iso()
    meta_io.write_json(path, meta)


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_inventory(text: str) -> list[dict]:
    """Rows of every table whose header has ID, Stories and States columns. Other tables are ignored."""
    rows, header = [], None
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            header = None
            continue
        c = cells(line)
        if header is None:
            low = [x.lower() for x in c]
            if "id" in low and "stories" in low and "states" in low:
                header = low
            continue
        if all(set(x) <= set("-: ") for x in c):
            continue
        row = dict(zip(header, c))
        if SCREEN_ID.match(row.get("id", "")):
            roles = next((row[c] for c in ROLE_COLUMNS if c in row), "")
            block = next((row[c] for c in BLOCK_COLUMNS if c in row), "")
            rows.append({"id": row["id"], "screen": row.get("screen", ""), "route": row.get("route", ""), "block": block, "stories": STORY.findall(row.get("stories", "")),
                         "states": row.get("states", ""), "roles": roles})
    return rows


def prd_stories(root: Path) -> list[str]:
    prd = root / ".workflow" / "PRD.md"
    if not prd.is_file():
        return []
    return sorted(set(STORY.findall(prd.read_text())), key=lambda s: int(s[3:]))


def coverage(root: Path, inventory: str) -> tuple[list[dict], list[str]]:
    """(rows, problems)."""
    path = root / inventory
    if not path.is_file():
        return [], [f"{inventory} does not exist"]
    rows = parse_inventory(path.read_text())
    problems = []
    if not rows:
        problems.append(f"{inventory} has no screen rows (a table with ID | … | Stories | … | States columns)")
    ids = [r["id"] for r in rows]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        problems.append(f"duplicate screen IDs: {', '.join(dupes)}")
    stories = prd_stories(root)
    if not stories:
        problems.append(".workflow/PRD.md has no US-N user stories to map the screens to")
    mapped = {s for r in rows for s in r["stories"]}
    missing = [s for s in stories if s not in mapped]
    if missing:
        problems.append(f"user stories with no screen: {', '.join(missing)}")
    unknown = sorted(mapped - set(stories), key=lambda s: int(s[3:]))
    if stories and unknown:
        problems.append(f"stories in the inventory that the PRD does not define: {', '.join(unknown)}")
    parsed = set(ids)
    skipped = sorted({c[0] for line in path.read_text().splitlines() if line.lstrip().startswith("|")
                      for c in [cells(line)] if c and SCREEN_ID.match(c[0]) and c[0] not in parsed})
    if skipped:
        problems.append("screen rows in tables without ID, Stories and States columns, so not counted: "
                        + ", ".join(skipped))
    no_states = [r["id"] for r in rows if not r["states"]]
    if no_states:
        problems.append(f"rows with an empty States cell (write — when a screen has none): {', '.join(no_states)}")
    return rows, problems


def public_rows(rows: list[dict]) -> list[dict]:
    """Screens a visitor sees before signing in: the ones that need a page argument."""
    return [r for r in rows if PUBLIC_ROLE.search(r["roles"])]


def _section(text: str, title: str) -> str | None:
    m = re.search(rf"^##\s+{re.escape(title)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else None


def _filled(value: str) -> bool:
    return bool(value.strip()) and not PLACEHOLDER.search(value)


def argument_gaps(root: Path) -> list[str]:
    """What is missing from docs/wireframes/page-argument.md (references/page-argument.md has the format)."""
    path = root / ARGUMENT
    if not path.is_file():
        return [f"{ARGUMENT} does not exist"]
    text = path.read_text().replace("**", "")  # `**Idea:**` in bold is the same label
    gaps = []
    inv = _section(text, "Inventory")
    items = [l for l in (inv or "").splitlines() if re.match(r"\s*[-*]\s+\S", l) and _filled(l.lstrip(" -*"))]
    if len(items) < MIN_INVENTORY:
        gaps.append(f"## Inventory has {len(items)} inventory items — at least {MIN_INVENTORY} things only this client has")
    idea = re.search(r"^Idea:\s*(.+)$", _section(text, "Idea") or "", re.M)
    if not idea or not _filled(idea.group(1)) or not IDEA_LINK.search(idea.group(1)):
        gaps.append("## Idea needs one line `Idea: On this page, <something of the subject> becomes <the device>` "
                    "(in the user's language — diventa, devient, wird… — or with →)")
    comp = _section(text, "Competitor test") or ""
    for label in ("Competitor:", "Result:"):
        m = re.search(rf"^{label}\s*(.*)$", comp, re.M)
        if not m or not _filled(m.group(1)):
            gaps.append(f"## Competitor test needs `{label}` filled")
    arg = _section(text, "Argument") or ""
    table = [cells(l) for l in arg.splitlines() if l.lstrip().startswith("|")]
    head = [h.lower() for h in table[0]] if table else []
    cols = [head.index(n) if n in head else None for n in ("section", "claim", "proof")]
    rows = [r for r in table[1:] if not all(set(x) <= set("-: ") for x in r)]
    if not rows or None in cols:
        gaps.append("## Argument needs a table with `Section`, `Claim` and `Proof` columns, one row per section")
    else:
        for r in rows:
            section, claim, proof = (r[i] if i < len(r) else "" for i in cols)
            if not all(_filled(x) for x in (section, claim, proof)):
                gaps.append(f"## Argument row `{section or '?'}` needs a section, a claim and its proof "
                            "(a section with no claim is cut)")
    return gaps


def cmd_argument(a: argparse.Namespace) -> int:
    if not (a.root / a.inventory).is_file():
        print(f"  ✗ {a.inventory} does not exist — write the screen inventory first (Step 1)")
        return 1
    rows, _ = coverage(a.root, a.inventory)
    public = public_rows(rows)
    if not public:
        print("no public screen (no `visitor` role in the inventory) — no page argument needed")
        return 0
    gaps = argument_gaps(a.root)
    print(f"{len(public)} public screens ({', '.join(r['id'] for r in public)}), argument {ARGUMENT}")
    for g in gaps:
        print(f"  ✗ {g}")
    if not gaps:
        print("  ✓ inventory, idea, competitor test and argument are complete")
    return 1 if gaps else 0


def missing_pngs(root: Path, rows: list[dict]) -> list[str]:
    return [f"{PNG_DIR}/{r['id']}-{v}.png" for r in rows for v in ("desktop", "phone")
            if not (root / PNG_DIR / f"{r['id']}-{v}.png").is_file()]


def wrong_pngs(root: Path, rows: list[dict]) -> list[str]:
    """The PNGs that are there and are not a PNG of the artboard's width: screenshot-to-page compares pixels with them."""
    out = []
    for r in rows:
        for v, width in WIDTHS.items():
            path = root / PNG_DIR / f"{r['id']}-{v}.png"
            if not path.is_file():
                continue
            with path.open("rb") as f:
                head = f.read(24)
            if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
                out.append(f"{PNG_DIR}/{path.name} is not a PNG")
                continue
            got = int.from_bytes(head[16:20], "big")
            if got not in (width, 2 * width, 3 * width):
                out.append(f"{PNG_DIR}/{path.name} is {got} px wide, not {width} (or 2 or 3 times that)")
    return out


def states_of(row: dict) -> int:
    return len([x for x in re.split(r"[,;/·]+", row["states"]) if re.search(r"\w", x)])


def themes(root: Path) -> int:
    """2 when DESIGN.md declares a second theme (`colors-light` or `colors-dark` beside `colors`)."""
    path = root / ".workflow" / "DESIGN.md"
    return 2 if path.is_file() and re.search(r"^colors-(?:light|dark):", path.read_text(encoding="utf-8"), re.M) else 1


def budget(rows: list[dict], sets: int) -> list[str]:
    """How many files the boards are, and what to ask the user when one canvas cannot hold them."""
    size: dict[str, int] = {}
    for r in rows:
        size[area_of(r["id"])] = size.get(area_of(r["id"]), 0) + sets * (len(WIDTHS) + states_of(r))
    pairs, states, total = len(WIDTHS) * len(rows), sum(states_of(r) for r in rows), sum(size.values())
    out = [f"the canvas: {pairs} boards for the pairs + {states} for the states, one each" + (f", in {sets} themes" if sets > 1 else "")
           + f" = {total} files. A Design canvas holds {CANVAS_FILES}"]
    if total + ROOM <= CANVAS_FILES and len(size) <= CANVAS_PAGES:
        if total > PUBLISH_FILES:
            out.append(f"  one publish takes {PUBLISH_FILES} files: send an area at a time")
        return out
    canvases: list[tuple[list[str], int]] = []
    for area, n in size.items():
        if canvases and canvases[-1][1] + n + ROOM <= CANVAS_FILES and len(canvases[-1][0]) < CANVAS_PAGES:
            canvases[-1] = ([*canvases[-1][0], area], canvases[-1][1] + n)
        else:
            canvases.append(([area], n))
    out[0] = "⚠ " + out[0]
    out.append("  they do not fit with room for a change. Ask the user before drawing, not halfway:")
    out.append(f"  - {len(canvases)} canvases, whole areas on each: " + "; ".join(f"{' '.join(x)} ({n})" for x, n in canvases)
               + f". Their indexes go in {CANVAS}, canvas-2.json…")
    if any(n + ROOM > CANVAS_FILES for _, n in canvases):
        out.append("    an area is too large for one canvas by itself: divide it in the inventory")
    if sets > 1:
        one = total // sets + len(WIDTHS) * len(size) * (sets - 1)
        out.append(f"  - every screen in the first theme, and the second on one screen for each area: {one} files"
                   + (", still too many for one canvas" if one + ROOM > CANVAS_FILES else ""))
    return out


def library_blocks(root: Path, meta: dict) -> str | None:
    """Where the chosen library lists its blocks; None when there is nothing to look through."""
    library = drawn_on(meta)
    return blocks.source(meta, library) if library else None


def block_gaps(root: Path, url: str, rows: list[dict]) -> list[str]:
    """The screens of which nobody said what ready-made block they start from, or why from none."""
    kept = blocks.cached(root)
    if not kept or kept.get("source") != url:
        return ["nobody looked through the library's blocks: `blocks --area <letters>`"]
    there, gaps, empty = {b["name"] for b in kept["blocks"]}, [], []
    for r in rows:
        names, why = blocks.named(r["block"])
        if not names and len(why) < 3:
            empty.append(r["id"])
        elif wrong := [n for n in names if n not in there]:
            gaps.append(f"{r['id']}: {', '.join(wrong)} is not a block of the library")
    if empty:
        gaps.insert(0, f"no `Block` in the inventory for {', '.join(empty)}: the block it starts from, or `— <why none fits>`")
    return gaps


def cmd_blocks(a: argparse.Namespace) -> int:
    meta = load(a.root)[1]
    if drawn_on(meta) is False:
        return refuse("no one recorded which component library the user chose: dev-flow/scripts/ui_library.py decide.")
    url = library_blocks(a.root, meta)
    if not url:
        print("this project's library has no list of ready-made blocks that can be read: nothing to look through")
        return 0
    try:
        found, where = blocks.read(a.root, url, a.file)
    except ValueError as e:
        return refuse(f"the list of blocks cannot be read: {e}. Download {url} and pass it with --file; "
                      "if that is not possible either, `area --no-blocks \"<why>\"`.")
    print(f"{len(found)} blocks, {where}")

    def show(b: dict) -> None:
        print(f"    {b['name']} [{', '.join(b['categories'])}] {b['description'][:170]}")
    if a.search or a.all:
        for b in blocks.rank(found, a.search, 15) if a.search else sorted(found, key=lambda b: (b["categories"], b["name"])):
            show(b)
        return 0
    rows = [r for r in coverage(a.root, a.inventory)[0] if not a.area or area_of(r["id"]) == a.area]
    if not rows:
        return refuse(f"{a.inventory} has no " + (f"area {a.area}." if a.area else "screens."))
    for r in rows:
        print(f"  {r['id']} {r['screen']} {r['route']}" + (f"  → {r['block']}" if r["block"] else ""))
        for b in blocks.rank(found, f"{r['screen']} {r['route']}"):
            show(b)
    print("The words only suggest. Look for the others with --search, or read them all with --all, open the block, then write in the inventory's\n"
          "`Block` column what each screen starts from, or `— <why none fits>`.")
    return 0


def cmd_coverage(a: argparse.Namespace) -> int:
    rows, problems = coverage(a.root, a.inventory)
    print(f"{len(rows)} screens, {len(prd_stories(a.root))} PRD stories, inventory {a.inventory}")
    for p in problems:
        print(f"  ✗ {p}")
    if not problems:
        print("  ✓ every story maps to at least one screen")
    if rows:
        print("\n".join(budget(rows, a.themes or themes(a.root))))
    return 1 if problems else 0


def drawn_on(meta: dict) -> dict | None | bool:
    """The library the boards are drawn on: {ui, registry} from the user's recorded choice; None when the project
    has no web UI (Expo's is fixed, agent-only has none); False when a web UI has no recorded choice. The gate in
    dev-flow/scripts/ui_library_gate.py refuses the scaffold when the stack later differs from this."""
    stack = meta.get("stack") or {}
    web = stack.get("framework") == "next" or (stack.get("framework") == "monorepo"
                                                and bool((stack.get("monorepo") or {}).get("web") or stack.get("ui")))
    if not web:
        return None
    decision = (meta.get("stack_config") or {}).get("ui_decision")
    if not isinstance(decision, dict) or not decision.get("ui") or not str(decision.get("user_said") or "").strip():
        return False
    return {"ui": decision["ui"], "registry": decision.get("registry")}


def strict(meta: dict) -> bool:
    """A project that init_workflow.py started with `steps`: an older one is not asked for what it was never told."""
    return "steps" in (meta.get("stack_config") or {})


def canvases(root: Path) -> list[Path]:
    """The index of every canvas: the first, and those beside it when the screens do not fit one."""
    first = root / CANVAS
    return [first, *sorted(first.parent.glob(MORE_CANVASES))]


def boards(root: Path) -> tuple[dict[str, set[str]], int, str | None]:
    """({screen ID: the variants drawn}, how many boards show a screen, what is wrong with the file)."""
    path = root / CANVAS
    if not path.is_file():
        return {}, 0, (f"{CANVAS} is not there. It is the canvas's own project/canvas.json, which only an artifact of type Design has: "
                       "read it from the canvas and save it as it is. A page or a gallery of pictures has none")
    found, n = {}, 0
    for path in canvases(root):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not data["pages"]:
                raise ValueError
            for b in data["boards"].values():
                m = re.match(r"\s*([A-Z]{1,3}\d{1,3}[a-z]?)\b", str(b.get("title") or ""))
                if m:
                    n += 1
                    found.setdefault(m[1], set()).update(v for v, w in WIDTHS.items() if b.get("w") == w)
        except (ValueError, KeyError, TypeError, AttributeError):
            return {}, 0, f"{path.relative_to(root)} is not the project/canvas.json of a Design canvas (pages, and boards with a title and a width)"
    return found, n, None


def canvas_gaps(root: Path, wf: dict, rows: list[dict]) -> list[str]:
    """What the canvas does not have for these screens. Nothing to check when the user agreed to draw elsewhere."""
    if isinstance(wf.get("canvas"), dict) and wf["canvas"].get("other"):
        return []
    found, _, wrong = boards(root)
    if wrong:
        return [wrong]
    missing = [f"{r['id']} ({' and '.join(f'{v} {w}' for v, w in WIDTHS.items() if v not in found.get(r['id'], set()))})"
               for r in rows if set(WIDTHS) - found.get(r["id"], set())]
    return [f"not on the canvas, or its title does not begin with the ID: {', '.join(missing)}"] if missing else []


def area_of(screen: str) -> str:
    return re.match(r"[A-Z]+", screen)[0]


def review_gaps(wf: dict, rows: list[dict]) -> list[str]:
    """What the user was not shown, or not asked, before the whole canvas."""
    gaps = [] if wf.get("like") else ["nobody asked the user what the sign-in, error and empty pages start from: `like`"]
    seen = wf.get("areas") or {}
    left = [x for x in dict.fromkeys(area_of(r["id"]) for r in rows) if not (seen.get(x) or {}).get("user_said")]
    return gaps + ([f"areas the user has not reviewed one by one: {', '.join(left)}: `area`"] if left else [])


def refuse(why: str, gaps: list[str] = ()) -> int:
    print("\n".join([f"Refused: {why}", *(f"  ✗ {g}" for g in gaps)]), file=sys.stderr)
    return 1


def cmd_like(a: argparse.Namespace) -> int:
    try:
        question = asked.shown(a.asked, a.option, a.start, tuple(LIKE))
    except ValueError as e:
        return refuse(str(e))
    if not a.user_said.strip():
        return refuse("--user-said must quote the user's answer.")
    if not a.looked.strip():
        return refuse("--looked is empty: name the user's other products whose sign-in and error pages you opened, or say why you could not.")
    if a.start in ("own", "site"):
        if not (re.match(r"https?://\S+$", a.source.strip()) or a.source.strip() and (a.root / a.source.strip()).is_file()):
            return refuse(f"--from {a.source!r}: the link to that page, or its picture in the project. Draw it with the page open beside you.")
    path, meta = load(a.root)
    meta.setdefault("wireframes", {})["like"] = {"start": a.start, **({"from": a.source.strip()} if a.source.strip() else {}), "looked": a.looked.strip(),
                                                 "asked": question, "user_said": a.user_said.strip(), "decided_at": now_iso()}
    save(path, meta)
    print(f"sign-in, error and empty pages start from {LIKE[a.start]}{': ' + a.source.strip() if a.source.strip() else ''}")
    return 0


def cmd_canvas(a: argparse.Namespace) -> int:
    path, meta = load(a.root)
    if a.other is not None:
        try:
            question = asked.shown(a.asked, a.option, "other", ("design", "other"))
        except ValueError as e:
            return refuse(str(e))
        if not a.other.strip() or not a.user_said.strip():
            return refuse("--other says where the screens are drawn, and --user-said quotes the user agreeing to it.")
        meta.setdefault("wireframes", {})["canvas"] = {"other": a.other.strip(), "asked": question, "user_said": a.user_said.strip(), "decided_at": now_iso()}
        save(path, meta)
        print(f"drawn elsewhere, as the user agreed: {a.other.strip()}")
        return 0
    rows, _ = coverage(a.root, a.inventory)
    gaps = canvas_gaps(a.root, meta.get("wireframes") or {}, rows)
    for g in gaps or [] if rows else [f"{a.inventory} has no screens"]:
        print(f"  ✗ {g}")
    if gaps or not rows:
        return 1
    other = ((meta.get("wireframes") or {}).get("canvas") or {}).get("other")
    print(f"  ✓ drawn elsewhere, as the user agreed: {other}" if other else f"  ✓ all {len(rows)} screens are on the Design canvas, 1440 and 390 wide")
    for path in [] if other else canvases(a.root):
        n = len(json.loads(path.read_text(encoding="utf-8"))["boards"])
        print(f"  {'⚠' if n + ROOM > CANVAS_FILES else '·'} {path.relative_to(a.root)}: {n} boards of the {CANVAS_FILES} files a canvas holds")
    return 0


def cmd_area(a: argparse.Namespace) -> int:
    path, meta = load(a.root)
    wf = meta.setdefault("wireframes", {})
    rows = [r for r in coverage(a.root, a.inventory)[0] if area_of(r["id"]) == a.area]
    first = next((r for r in rows if r["id"] == a.first), None)
    if not rows or a.first and not first:
        return refuse(f"{a.inventory} has no " + (f"screen {a.first} in area {a.area}." if rows else f"area {a.area}."))
    if not a.user_said.strip():
        return refuse("--user-said must quote what the user said of it. Another agent's opinion is not their yes.")
    if strict(meta) and not wf.get("like"):
        return refuse("ask the user first what the sign-in, error and empty pages start from: `like`.")
    before = (wf.get("areas") or {}).get(a.area) or {}
    if a.together is not None:
        bare = lambda text: " ".join(re.findall(r"\w+", text.lower()))
        if first or before.get("first"):
            return refuse(f"the user saw {(first or {}).get('id') or before['first']['screen']} before the others: --together is for an area where no screen came first.")
        if not bare(a.together):
            return refuse("--together must quote the words with which the user asked for all the screens at once. Without such a request, show one screen first.")
        if bare(a.together) == bare(a.user_said):
            return refuse("--together and --user-said are the same words. One is the user asking, before the drawing, for all the screens at once; the other is "
                          "what they said after seeing them. A yes to the result is not that request.")
    if gaps := canvas_gaps(a.root, wf, [first] if first else rows):
        return refuse("the canvas does not hold what the user is said to have reviewed.", gaps)
    entry = dict(before)
    if a.no_blocks.strip():
        entry["no_blocks"] = a.no_blocks.strip()
    # an area the user has already reviewed is not asked for it: it was drawn before this was
    elif strict(meta) and not entry.get("user_said") and not entry.get("no_blocks") and (url := library_blocks(a.root, meta)):
        if gaps := block_gaps(a.root, url, [first] if first else rows):
            return refuse("nobody said which ready-made blocks these screens start from.", gaps)
    said = {"user_said": a.user_said.strip(), "at": now_iso()}
    if first:
        entry["first"] = {"screen": first["id"], **said}
    elif strict(meta) and len(rows) > SMALL_AREA and not entry.get("first") and not entry.get("together") and a.together is None:
        return refuse(f"area {a.area} has {len(rows)} screens, and the user never saw one before the others: show one, then `area --area {a.area} --first <ID>`. "
                      "Only if the user themselves had asked to have them all drawn at once: `--together \"<the words they asked it with>\"`.")
    else:
        if a.together is not None:
            entry["together"] = {"user_said": a.together.strip(), "at": now_iso()}
        entry.update(said, screens=[r["id"] for r in rows])
    wf.setdefault("areas", {})[a.area] = entry
    save(path, meta)
    print(f"area {a.area}: " + (f"the user saw {first['id']}, now the other screens" if first else f"{len(rows)} screens reviewed"))
    return 0


def ids(text: str | None) -> list[str]:
    return list(dict.fromkeys(x for x in re.split(r"[\s,]+", text or "") if x))


def waiting(wf: dict) -> list[str]:
    """The screens changed, added or removed since the comments were last brought up to date."""
    if wf.get("screenshots_posted_at"):
        return []
    return list(dict.fromkeys(s for x in wf.get("amendments") or [] if not x.get("posted_at")
                              for s in [*(x.get("screens") or []), *(x.get("removed") or [])]))


def amended(a: argparse.Namespace, wf: dict, rows: list[dict]) -> dict | None:
    """The record of a change approved later, or None when it is refused. It names screens, so it says nothing of the
    others: approving a project one stage at a time (issue 166) can sit beside it."""
    named = ids(a.screens)
    wrong = [x for x in named if not SCREEN_ID.match(x)]
    if wf.get("approved_by_user") is not True:
        print("Refused: --amend changes an approved canvas, and this one is not approved yet.", file=sys.stderr)
    elif not named or wrong:
        print(f"Refused: --amend needs --screens with the IDs the user approved again{': not an ID: ' + ', '.join(wrong) if wrong else ''}.",
              file=sys.stderr)
    else:
        there = {r["id"] for r in rows}
        entry = {"approved_at": now_iso(), "approval_quote": a.user_said.strip(), "screens": [x for x in named if x in there]}
        gone = [x for x in named if x not in there]
        return {**entry, "removed": gone} if gone else entry
    return None


def cmd_approve(a: argparse.Namespace) -> int:
    before = load(a.root)[1].get("wireframes") or {}
    if a.amend and a.replace:
        print("Refused: --amend adds to the approval, --replace takes its place: one of the two.", file=sys.stderr)
        return 1
    if a.amend:
        a.inventory = before.get("inventory") or a.inventory
    elif a.screens:
        print("Refused: --screens goes with --amend; a first approval is for the whole canvas.", file=sys.stderr)
        return 1
    elif not a.canvas_url:
        print("Refused: --canvas-url is missing.", file=sys.stderr)
        return 1
    elif before.get("approved_by_user") is True and not a.replace:
        print(f"Refused: the canvas is approved since {before.get('approved_at')}, and approving again would erase those words. "
              "For the screens that changed: --amend --screens <IDs>. If the user approved the whole canvas again: --replace.", file=sys.stderr)
        return 1
    rows, problems = coverage(a.root, a.inventory)
    if problems:
        print("Refused: the inventory is not complete, so the canvas cannot be.", file=sys.stderr)
        for p in problems:
            print(f"  ✗ {p}", file=sys.stderr)
        return 1
    if strict(load(a.root)[1]) and not a.amend and (gaps := canvas_gaps(a.root, before, rows) + review_gaps(before, rows)):
        return refuse("the canvas is not ready for the user's yes.", gaps)
    urls = a.canvas_url or []
    if not a.amend and len(urls) < len(canvases(a.root)) and not (before.get("canvas") or {}).get("other"):
        return refuse(f"the screens are on {len(canvases(a.root))} canvases: one --canvas-url for each, in the order of their files.")
    artboards = a.artboards
    if artboards is None and not a.amend and not canvas_gaps(a.root, {}, rows):
        artboards = boards(a.root)[1]   # counted on the canvas, not declared
    if artboards is None:   # the artboards already drawn for the states are kept, the screens added or gone are counted
        extra = max(0, (before.get("artboards") or 0) - 2 * (before.get("screens") or 0))
        artboards = 2 * len(rows) + extra
    if artboards < 2 * len(rows):
        print(f"Refused: {artboards} artboards for {len(rows)} screens — each needs desktop 1440 and phone 390.",
              file=sys.stderr)
        return 1
    if not a.user_said.strip():
        print("Refused: --user-said must quote the user's approval.", file=sys.stderr)
        return 1
    amendment = amended(a, before, rows) if a.amend else None
    if a.amend and amendment is None:
        return 1
    argument: object = None
    if a.amend and isinstance(before.get("argument"), dict) and a.no_argument is None:
        argument = before["argument"]   # the exception the user already accepted
    elif public_rows(rows):
        if a.no_argument is not None:
            if not a.no_argument.strip():
                print("Refused: --no-argument needs a reason.", file=sys.stderr)
                return 1
            argument = {"skipped": a.no_argument.strip()}
        else:
            gaps = argument_gaps(a.root)
            if gaps:
                print(f"Refused: the inventory has public screens and {ARGUMENT} is not complete "
                      "(references/page-argument.md). Write it, or pass --no-argument \"<reason>\".", file=sys.stderr)
                for g in gaps:
                    print(f"  ✗ {g}", file=sys.stderr)
                return 1
            argument = ARGUMENT
    path, meta = load(a.root)
    library = drawn_on(meta)
    if library is False:
        print("Refused: the boards draw the primitives of the project's component library, and no one recorded the "
              "user choosing it (meta.json#stack_config.ui_decision). Ask, then run dev-flow/scripts/ui_library.py "
              "decide — a default is not a choice.", file=sys.stderr)
        return 1
    wf = {k: v for k, v in (meta.get("wireframes") or {}).items() if k not in ("skipped", "reason")}
    if urls:
        wf["canvas_url"] = urls[0]
        wf.pop("canvas_urls", None)
        if len(urls) > 1:
            wf["canvas_urls"] = urls
    wf.update({"canvas_url": wf.get("canvas_url"), "inventory": a.inventory, "screens": len(rows), "artboards": artboards})
    if amendment:   # the first approval and its words stay; the screenshots on the issues are from before the change
        wf["amendments"] = [*(wf.get("amendments") or []), amendment]
    else:
        wf.pop("amendments", None)   # they changed the approval this one replaces
        wf.update({"approved_at": now_iso(), "approved_by_user": True, "approval_quote": a.user_said.strip()})
    if argument is not None:
        wf["argument"] = argument
    if library:
        wf["ui_library"] = library
    wf["screenshots_posted_at"] = None   # what is on the issues is from before this approval
    meta["wireframes"] = wf
    save(path, meta)
    if amendment:
        print(f"change approved: {', '.join(amendment['screens']) or 'no screen redrawn'}"
              + (f"; not in the inventory any more: {', '.join(amendment['removed'])}" if amendment.get("removed") else "")
              + f". {len(rows)} screens, {artboards} artboards. Next: the new PNGs, then `comments --update --changed`, then `posted`.")
        return 0
    print(f"wireframes approved: {len(rows)} screens, {artboards} artboards, {' '.join(urls)}\n"
          "Next: bring into tasks.md what the drawings found (`Screens:` under each task); dev-flow/scripts/steps.py ready --for sprints says what is missing.")
    return 0


def cmd_skip(a: argparse.Namespace) -> int:
    if not a.reason.strip():
        print("Refused: a skip needs a reason.", file=sys.stderr)
        return 1
    path, meta = load(a.root)
    if "steps" in (meta.get("stack_config") or {}):
        print("Refused: leaving out the wireframes is the user's answer to a question. Ask, then dev-flow/scripts/steps.py skip --step wireframes.",
              file=sys.stderr)
        return 1
    meta["wireframes"] = {"skipped": True, "reason": a.reason.strip(), "recorded_at": now_iso()}
    save(path, meta)
    print(f"wireframes skipped: {a.reason.strip()}")
    return 0


def cmd_pngs(a: argparse.Namespace) -> int:
    rows, _ = coverage(a.root, a.inventory)
    missing = missing_pngs(a.root, rows)
    print(f"{2 * len(rows) - len(missing)}/{2 * len(rows)} PNGs present in {PNG_DIR}/")
    for m in missing:
        print(f"  ✗ {m}")
    wrong = wrong_pngs(a.root, rows)
    for w in wrong:
        print(f"  ✗ {w}")
    return 1 if missing or wrong or not rows else 0


def cmd_targets(a: argparse.Namespace) -> int:
    rows, _ = coverage(a.root, a.inventory)
    out: dict[str, list[dict]] = {}
    for r in rows:
        for s in r["stories"]:
            out.setdefault(s, []).append({"id": r["id"], "screen": r["screen"],
                                          "desktop": f"{PNG_DIR}/{r['id']}-desktop.png",
                                          "phone": f"{PNG_DIR}/{r['id']}-phone.png"})
    print(json.dumps(dict(sorted(out.items(), key=lambda kv: int(kv[0][3:]))), indent=2, ensure_ascii=False))
    return 0


def task_stories(tasks: list[dict]) -> list[dict]:
    """The tasks of task_lines.read, under `## Epic: … (US-n)` headings and optional `### US-n:` ones; a cut one is out.
    A task inherits the stories named by its epic heading and its story heading, plus any in its own text."""
    return [{"title": t["title"], "line": t["line"],
             "stories": list(dict.fromkeys(STORY.findall("\n".join([t["epic"] or "", t["story"] or "", t["line"], *t["extra"]]))))}
            for t in tasks if not t["cut"]]


def issue_language(root: Path, tasks: str) -> str:
    """The language the issues are written in: that of tasks.md, then of the PRD (scrum/references/issue-format.md).
    When neither says, the project's first locale, as in scrum's flow.py. The locales alone are not enough: they are
    the app's, and an Italian project has the default ["en", "it"] when these comments are written."""
    prd, meta = root / ".workflow" / "PRD.md", root / ".workflow" / "meta.json"
    for text in (tasks, prd.read_text(encoding="utf-8") if prd.is_file() else ""):
        prose = re.sub(r"```.*?```|`[^`\n]*`", " ", text, flags=re.S)
        n = {code: len(words.findall(prose)) for code, words in SPOKEN.items()}
        if n["it"] != n["en"]:
            return max(n, key=n.get)
    try:
        locales = (json.loads(meta.read_text(encoding="utf-8")).get("stack") or {}).get("locales") or ["en"]
    except (OSError, ValueError):
        return "en"
    return "it" if str(locales[0] if isinstance(locales, list) else locales).lower().startswith("it") else "en"


def comment_body(screens: list[dict], repo: str | None, ref: str | None, lang: str = "en") -> str:
    """On GitHub the PNGs are linked at a pinned commit; elsewhere (Linear, Jira) the body names the files, and the
    agent attaches them with the tracker's own upload."""
    w = COMMENT[lang]
    base = f"https://github.com/{repo}/blob/{ref}" if repo and ref else None
    lines = [*([MARK] if base else []), w["intro"], ""]   # Linear and Jira would show the mark as text
    for r in screens:
        lines += [f"### {r['id']} · {r['screen']}", ""]
        for v in ("desktop", "phone"):
            path = f"{PNG_DIR}/{r['id']}-{v}.png"
            lines.append(f"![{r['id']} {w[v]}]({base}/{path}?raw=true)" if base else f"- {w[v]}: {w['attach']} `{path}`")
        lines.append("")
    lines.append(f"{w['inventory']}: [`{INVENTORY}`]({base}/{INVENTORY})" if base else f"{w['inventory']}: `{INVENTORY}`")
    return "\n".join(lines) + "\n"


def _task_key():
    """scrum's task_key, loaded from the sibling skill; None when scrum is not installed beside this one."""
    path = Path(__file__).resolve().parents[2] / "scrum" / "scripts" / "task_key.py"
    if not path.is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("task_key_for_wireframes", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.task_key


def gh_api(method: str, path: str, body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path] + (["--input", "-"] if body is not None else [])
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"gh api {method} {path}: {r.stderr.strip() or r.stdout.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def not_at_ref(repo: str, ref: str, plan: list[dict]) -> list[str]:
    """The PNGs the new comments would link that are not in that pushed commit."""
    there = {f["name"] for f in gh_api("GET", f"repos/{repo}/contents/{PNG_DIR}?ref={ref}")}
    return sorted({f"{s}-{v}.png" for p in plan for s in p["screens"] for v in ("desktop", "phone")} - there)


def whose(text: str, screens: list[str]) -> str:
    """What a comment is: "ours", "reworded" (ours, in other words), "extra" (shows the screens, with something more in
    it), or "" when it is about something else. In doubt it is "extra": an issue with one never gets a second comment."""
    if GENERATED.fullmatch(text):
        return "ours"
    if REWORDED.fullmatch(text):
        return "reworded"
    shown = "|".join(map(re.escape, screens))
    if MARK in text or f"{PNG_DIR}/" in text or INVENTORY in text or re.search(rf"!\[(?:{shown})\b|^#+ +(?:{shown}) ·", text, re.M):
        return "extra"
    return ""


WHY = {"reworded": "the script's comment with its first or last line in other words", "extra": "it holds more than the script writes"}


def update_comments(plan: list[dict], repo: str, apply: bool, adopt: set[str], only: set[str] | None = None,
                    pause: float = 1.0) -> tuple[dict, str]:
    """(what was found and done, the error that stopped it). Reads every issue first, then writes; it never posts.
    On each issue the newest comment that shows the screens decides: rewritten when it is ours or adopted, else left
    alone. The ones before it are the history, and are only named.
    `only`: leave out the issues with none of these screens, in the comment or in the new body; None is every screen.
    """
    out: dict = {"updated" if apply else "to_update": [], "unchanged": [], "to_post": [], "left_alone": [], "older": []}
    if only is not None:
        out["other_screens"], out["other_screens_without_a_comment"] = [], []
    writes = []
    for p in {p["issue"]: p for p in plan}.values():   # two tasks on one issue: `comments` writes one body for it
        number = p["issue"].lstrip("#")
        new = Path(p["body"]).read_text(encoding="utf-8").strip()
        found, page = [], 1
        while True:
            got = gh_api("GET", f"repos/{repo}/issues/{number}/comments?per_page=100&page={page}")
            for c in got:
                whole = (c.get("body") or "").replace("\r\n", "\n").strip()
                signed = SIGNATURE.search(whole)
                text = whole[:signed.start()] if signed else whole
                kind = whose(text, p["screens"])
                entry = {"issue": p["issue"], "comment": c["id"], "url": c.get("html_url")}
                if kind and not (c.get("author_association") in TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
                    out["left_alone"].append({**entry, "why": "not written by the project"})   # and it stands for nothing
                elif kind:
                    found.append((entry, kind, text, "\n\n" + whole[signed.start():].strip() if signed else ""))
            if len(got) < 100:
                break
            page += 1
        shown = set(re.findall(r"^### (\S+) ·", "\n".join([new, *(text for _, _, text, _ in found[-1:])]), re.M))
        if only is not None and not only & shown:
            out["other_screens"].append(p["issue"])
            if not found:
                out["other_screens_without_a_comment"].append(p["issue"])
            continue
        if not found:
            out["to_post"].append({"issue": p["issue"], "body": p["body"]})
            continue
        out["older"] += [e for e, *_ in found[:-1]]
        entry, kind, text, signature = found[-1]
        if text == new:
            out["unchanged"].append(entry)
        elif kind == "ours" or str(entry["comment"]) in adopt or (kind == "reworded" and "reworded" in adopt):
            writes.append((entry, new + signature))
        else:
            out["left_alone"].append({**entry, "why": WHY[kind], "kind": kind, "first_line": text.split("\n")[0][:200]})
    if not apply:
        out["to_update"] = [e for e, _ in writes]
        return out, ""
    for i, (entry, new) in enumerate(writes):
        if i:
            time.sleep(pause)   # GitHub slows down who writes in bursts
        try:
            gh_api("PATCH", f"repos/{repo}/issues/comments/{entry['comment']}", {"body": new + "\n"})
        except RuntimeError as e:
            return out, f"{e}\n{len(writes) - i} comments not rewritten; run the same command again, the ones already done are left as they are."
        out["updated"].append(entry)
    return out, ""


def cmd_comments(a: argparse.Namespace) -> int:
    if (a.apply or a.adopt) and not a.update:
        print("Refused: --apply and --adopt go with --update.", file=sys.stderr)
        return 1
    adopt = [x for x in re.split(r"[\s,]+", a.adopt or "") if x]
    if not all(x.isdigit() or x == "reworded" for x in adopt):
        print("Refused: --adopt takes the comment numbers printed under `left_alone`, or `reworded` for all of that kind.", file=sys.stderr)
        return 1
    rows, _ = coverage(a.root, a.inventory)
    by_story: dict[str, list[dict]] = {}
    for r in rows:
        for s_ in r["stories"]:
            by_story.setdefault(s_, []).append(r)
    tasks_path = a.root / a.tasks
    if not tasks_path.is_file():
        print(f"Refused: {a.tasks} does not exist.", file=sys.stderr)
        return 1
    issue_map = json.loads((a.root / a.map).read_text()) if a.map else {}
    tracker: dict = {}
    if not a.map:   # scrum's map: meta.json#tracker.issue_map, keyed by task_key, on any tracker
        try:
            tracker = json.loads((a.root / ".workflow" / "meta.json").read_text()).get("tracker") or {}
        except (OSError, ValueError):
            tracker = {}
    by_key = tracker.get("issue_map") or {}
    tk = _task_key() if by_key else None
    if by_key and tk is None:
        print("Refused: meta.json#tracker.issue_map needs scrum's task_key.py beside this skill.", file=sys.stderr)
        return 1
    links = bool(a.map) or tracker.get("provider") == "github"
    if links and not (a.repo and a.ref):
        print("Refused: on GitHub the images are linked — pass --repo and --ref (a commit SHA).", file=sys.stderr)
        return 1
    text = tasks_path.read_text(encoding="utf-8")
    only: set[str] | None = None
    if a.changed or a.screens:
        there = {r["id"] for r in rows}
        try:
            wf = json.loads((a.root / ".workflow" / "meta.json").read_text(encoding="utf-8")).get("wireframes") or {}
        except (OSError, ValueError):
            wf = {}
        pending = waiting(wf) if a.changed else []
        unknown = [x for x in ids(a.screens) if x not in there]
        if unknown:
            print(f"Refused: not in {a.inventory}: {', '.join(unknown)}.", file=sys.stderr)
            return 1
        if a.changed and not pending:
            print("Refused: no approved change waits for the issues (meta.json#wireframes.amendments). Record it with "
                  "`approve --amend`, or name the screens with --screens.", file=sys.stderr)
            return 1
        only = {*pending, *ids(a.screens)}
    if links and not a.update and not a.map:
        try:
            wf = json.loads((a.root / ".workflow" / "meta.json").read_text(encoding="utf-8")).get("wireframes") or {}
        except (OSError, ValueError):
            wf = {}
        if wf.get("screenshots_posted_at") or wf.get("amendments"):
            print("Refused: the screens are on the issues already, and these bodies would be a second comment on each. "
                  "Add --update: it says which to rewrite, and which issues have none yet.", file=sys.stderr)
            return 1
    if a.update and not links:
        print("Refused: --update rewrites comments on GitHub. On Linear and Jira edit them with the tracker's connector.", file=sys.stderr)
        return 1
    if a.update and not re.fullmatch(r"[0-9a-f]{7,40}", a.ref):
        print("Refused: --ref must be a commit SHA: a branch moves, and the images with it.", file=sys.stderr)
        return 1
    tasks, unread = task_lines.read(text)
    if unread:
        print(f"Refused, fix {a.tasks} first:\n  " + "\n  ".join(task_lines.complaints(unread)), file=sys.stderr)
        return 1
    lang = a.lang or issue_language(a.root, text)
    out = a.out if a.out.is_absolute() else a.root / a.out
    out.mkdir(parents=True, exist_ok=True)
    plan, unmapped = [], []
    for t in task_stories(tasks):
        screens = list({r["id"]: r for s_ in t["stories"] for r in by_story.get(s_, [])}.values())
        if not screens or (only is not None and not a.update and not only & {r["id"] for r in screens}):
            continue   # with --update the issue is read first: a screen taken away is only in the old comment
        if a.map:
            key = str(issue_map.get(t["title"], ""))
        elif by_key:
            key = str(by_key.get(tk(t["line"]), ""))
        else:
            key = t["title"]
        if not key:
            unmapped.append(t["title"])
            continue
        name = re.sub(r"[^A-Za-z0-9]+", "-", key).strip("-")[:60] or "task"
        (out / f"{name}.md").write_text(comment_body(screens, a.repo if links else None, a.ref if links else None, lang),
                                       encoding="utf-8")
        plan.append({"issue": key, "title": t["title"], "screens": [r["id"] for r in screens], "body": str(out / f"{name}.md")})
    if a.update:
        unnumbered = sorted({p["issue"] for p in plan if not p["issue"].lstrip("#").isdigit()})
        if unnumbered:
            print(f"Refused: no issue number for {', '.join(unnumbered)}: record the issues in meta.json#tracker.issue_map first "
                  "(scrum's meta_tracker.py record-issues), or pass --map.", file=sys.stderr)
            return 1
        try:
            missing = not_at_ref(a.repo, a.ref, plan) if plan else []
            if missing:
                print(f"Refused: not in {a.ref} on {a.repo}: {', '.join(missing)}. Commit and push the PNGs first.", file=sys.stderr)
                return 1
            issues = (tracker.get("project") or {}).get("repo") or a.repo   # the issues may be in another repository
            done, error = update_comments(plan, issues, a.apply, set(adopt), only)
        except RuntimeError as e:
            print(f"Nothing was rewritten. {e}", file=sys.stderr)
            return 1
        print(json.dumps({"language": lang, **done, "tasks_without_an_issue": unmapped}, indent=2, ensure_ascii=False))
        if error:
            print(error, file=sys.stderr)
        return 1 if error else 0
    print(json.dumps({"language": lang, "comments": plan, "tasks_without_an_issue": unmapped}, indent=2, ensure_ascii=False))
    return 0


def cmd_posted(a: argparse.Namespace) -> int:
    path, meta = load(a.root)
    wf = meta.get("wireframes") or {}
    if wf.get("approved_by_user") is not True:
        print("Refused: the canvas is not approved yet; screenshots go on the issues after approval.", file=sys.stderr)
        return 1
    rows, _ = coverage(a.root, wf.get("inventory") or a.inventory)
    missing = missing_pngs(a.root, rows)
    if missing:
        print(f"Refused: {len(missing)} PNGs missing, e.g. {missing[0]}", file=sys.stderr)
        return 1
    for w in wrong_pngs(a.root, rows):   # said, not refused: they are on the issues already
        print(f"⚠ {w}", file=sys.stderr)
    wf["screenshots_posted_at"] = now_iso()
    for x in wf.get("amendments") or []:
        x.setdefault("posted_at", wf["screenshots_posted_at"])
    meta["wireframes"] = wf
    save(path, meta)
    print(f"wireframes.screenshots_posted_at = {wf['screenshots_posted_at']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    specs = {
        "coverage": cmd_coverage, "blocks": cmd_blocks, "argument": cmd_argument, "approve": cmd_approve, "skip": cmd_skip,
        "like": cmd_like, "canvas": cmd_canvas, "area": cmd_area, "pngs": cmd_pngs, "targets": cmd_targets, "comments": cmd_comments, "posted": cmd_posted,
    }
    for name, fn in specs.items():
        p = sub.add_parser(name)
        p.add_argument("root", type=Path)
        p.add_argument("--inventory", default=INVENTORY)
        if name == "coverage":
            p.add_argument("--themes", type=int, choices=(1, 2), help="how many themes every screen is drawn in; omitted, those of DESIGN.md")
        if name == "blocks":
            p.add_argument("--area", default="", help="only the screens of this area")
            p.add_argument("--search", default="", help="the blocks nearest to these words")
            p.add_argument("--all", action="store_true", help="every block")
            p.add_argument("--file", default="", help="the registry's registry.json, already downloaded")
        if name == "approve":
            p.add_argument("--canvas-url", action="append", help="required, except with --amend; once for each canvas")
            p.add_argument("--amend", action="store_true", help="a change the user approved after the first approval")
            p.add_argument("--replace", action="store_true", help="the user approved the whole canvas again: the approval before it is erased")
            p.add_argument("--screens", metavar="IDS", help="with --amend: the screens changed, added or removed, e.g. A2,B1")
            p.add_argument("--user-said", required=True, help="the user's approval, quoted")
            p.add_argument("--artboards", type=int, default=None)
            p.add_argument("--no-argument", default=None, metavar="REASON",
                           help="approve public screens without docs/wireframes/page-argument.md, recorded with the reason")
        if name == "like":
            p.add_argument("--as", dest="start", required=True, choices=sorted(LIKE), help="; ".join(f"{k}: {v}" for k, v in LIKE.items()))
            p.add_argument("--from", dest="source", default="", help="own, site: the link to the page, or its picture in the project")
            p.add_argument("--looked", default="", help="the user's other products whose same pages you opened, or why you could not")
            asked.add_arguments(p, tuple(LIKE))
        if name == "canvas":
            p.add_argument("--other", help="where the screens are drawn, when the user agreed not to use a Design canvas")
            asked.add_arguments(p, ("design", "other"))
        if name == "area":
            p.add_argument("--area", required=True, help="the letters its IDs begin with, e.g. B")
            p.add_argument("--first", default="", metavar="ID", help="the one screen the user saw before the others")
            p.add_argument("--together", metavar="WORDS", help="the words with which the user asked, before the drawing, for all the screens at once; never yours to choose")
            p.add_argument("--no-blocks", default="", metavar="REASON", help="the list of the library's blocks cannot be read from here, and why")
        if name in ("like", "canvas", "area"):
            p.add_argument("--user-said", default="", help="the user's words, quoted")
        if name == "comments":
            p.add_argument("--repo", help="OWNER/NAME, for the image URLs (GitHub)")
            p.add_argument("--ref", help="the commit SHA that holds the PNGs, pinned, not a branch (GitHub)")
            p.add_argument("--out", type=Path, required=True, help="directory for the comment bodies")
            p.add_argument("--tasks", default=".workflow/tasks.md")
            p.add_argument("--map", default=None, help="an old task title -> issue number file; omitted, the issues "
                                                       "come from meta.json#tracker.issue_map (scrum), else titles")
            p.add_argument("--update", action="store_true", help="GitHub: compare the comments already posted with the new bodies")
            p.add_argument("--changed", action="store_true", help="only the issues with a screen that `approve --amend` recorded since the last `posted`")
            p.add_argument("--screens", metavar="IDS", help="only the issues with one of these screens, e.g. A2,B1")
            p.add_argument("--apply", action="store_true", help="with --update: rewrite them")
            p.add_argument("--adopt", metavar="IDS", help="with --update: comments under `left_alone` that the user agreed to overwrite, by number, or `reworded` for all of that kind")
            p.add_argument("--lang", choices=sorted(COMMENT), default=None,
                           help="the language of the comments; omitted, the one tasks.md is written in")
        if name == "skip":
            p.add_argument("--reason", required=True)
        p.set_defaults(func=fn)
    a = ap.parse_args(argv)
    a.root = a.root.resolve()
    if a.op in ("approve", "skip", "posted", "like", "canvas", "area"):  # they read, change and save meta.json
        with meta_io.locked(a.root / ".workflow"):
            return a.func(a)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
