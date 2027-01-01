#!/usr/bin/env python3
"""Page = board: a screen is done only when its render matches its approved artboard, desktop and phone.

    board_check.py record <root> --screen C1 --desktop <render-1440.png> --phone <render-390.png> [--threshold 1.0]
    board_check.py accept <root> --screens A1,A2 --renders <dir> --change "<what the user decided>" --asked "<the question>" \\
                          --option accept="<as shown>" --option fix="<as shown>" --user-said "<their words>"
    board_check.py waive  <root> --screen D3 --reason "..." --user-said "<the user's words>"
    board_check.py postpone <root> --screens C1,D3 --until 2027-01-18 --why "before Sprint 3" --user-said "<their words>"
    board_check.py unbuilt <root> --screens A1 --issue 17      # its route shows a placeholder, or another screen: issue 17 builds it
    board_check.py verify <root> [--json]      # exit 1 when a built screen has no passing check

`record` diffs each render against `docs/wireframes/png/<ID>-desktop.png` / `-phone.png` with
`screenshot-to-page/scripts/visual_diff.py` (the number is measured here, never typed in) and stores the
result in `.workflow/board-checks.json` with the board's sha256, so a board changed after the check makes the
check stale. `verify` lists the screens of the inventory whose route has a `page.tsx` in the app, and refuses
each one without a passing, current check or a waiver the user gave in words.

A decided change that is on every page (a new entry in the menu) takes every page away from its board, and on a phone
it moves all that is below. `accept` makes the renders the user has seen the new boards, all together: `<ID>-desktop.png`
and `<ID>-phone.png` in one folder, each measured by `record` before, so there is a difference to show them. It keeps
the change, the question, their words and how far each page was. `record` refuses a board file that changed any other
way: without an `accept`, or an approval of that screen in `wireframes`, an agent could move the target by itself.
What this cannot see: whether the pictures were really shown, or whether a second difference hides beside the decided one.

`postpone` is a comparison the user wants later: it holds until the day before `--until`, `verify` keeps showing it, and from that
day the screen is refused again. A sprint is given as the day it starts.

`unbuilt` is for a screen whose route answers and shows something else: a placeholder, or another screen of the same route. It asks nothing of the user,
because it is a fact and not a choice, and it ends by itself. A placeholder is sealed: the page and what it imports, so its first change makes the
comparison due. From then on a screen of the same route holds only while another one there matches its board and the issue is open.
What it cannot see: a screen built and merged on a shared route before its issue is closed.

Why (measured 2026-12-19 on cpq-platform): twelve routes were built and merged with CI green, and none had
been compared with its approved board — the screenshot-to-page loop that does it is a step in one skill, and
pages written without that skill never met it. `update_meta.py` refuses `page_generated` and every later phase
while `verify` fails; run `verify` in the project's CI to catch it on the pull request that adds the page.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import meta_io  # noqa: E402

CHECKS = ".workflow/board-checks.json"
PNG_DIR = "docs/wireframes/png"
INVENTORY = "docs/wireframes/screen-inventory.md"
VARIANTS = ("desktop", "phone")
DEFAULT_THRESHOLD = 2.0
SCREEN_ID = re.compile(r"^[A-Z]{1,3}\d{1,3}[a-z]?$")
PAGE_FILES = ("page.tsx", "page.jsx", "page.ts", "page.js", "page.mdx")
SKIP_DIRS = {"node_modules", ".next", ".git", ".turbo", "dist", "build", ".vercel"}
LOCALE_SEGMENTS = {"[locale]", "[lang]", "[lng]"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm_route(route: str) -> str:
    """`/invite/[token]`, `/invite/:id` and `/invite/<id>` are one route: parameters become `*`."""
    route = route.split("?")[0].split("#")[0].strip()
    segs = [s for s in route.strip("/").split("/") if s]
    out = ["*" if re.fullmatch(r"\[\[?\.{0,3}[^\]]+\]\]?|:[\w-]+|<[^>]+>|\{[^}]+\}", s) else s for s in segs]
    return "/" + "/".join(out)


def route_cell(cell: str) -> str | None:
    """The route in an inventory cell: the first `code span` starting with `/`, else the cell if it is a path."""
    for m in re.findall(r"`([^`]+)`", cell):
        if m.strip().startswith("/"):
            return m.strip()
    cell = cell.strip()
    return cell.split()[0] if cell.startswith("/") else None


def inventory_rows(root: Path, inventory: str) -> list[dict]:
    """[{id, route}] from every inventory table with ID and Route columns."""
    path = root / inventory
    if not path.is_file():
        return []
    rows, header = [], None
    for line in path.read_text().splitlines():
        if not line.lstrip().startswith("|"):
            header = None
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if header is None:
            low = [x.lower() for x in c]
            header = low if "id" in low and any(h in low for h in ("route", "path", "url")) else None
            continue
        if all(set(x) <= set("-: ") for x in c):
            continue
        row = dict(zip(header, c))
        if SCREEN_ID.match(row.get("id", "")):
            cell = next((row[h] for h in ("route", "path", "url") if h in row), "")
            route = route_cell(cell)
            if route:
                rows.append({"id": row["id"], "route": route})
    return rows


def app_routes(root: Path) -> dict[str, str]:
    """{normalised route: page file} for every Next.js App Router page under root, monorepo apps included."""
    found: dict[str, str] = {}
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for e in entries:
            if e.is_dir() and e.name not in SKIP_DIRS and not e.name.startswith("."):
                stack.append(e)
            elif e.is_file() and e.name in PAGE_FILES:
                parts = e.relative_to(root).parts[:-1]
                # The App Router root: the first `app` folder whose parent is a package or `src`.
                start = next((i for i, p in enumerate(parts) if p == "app" and (
                    (root.joinpath(*parts[:i]) / "package.json").is_file() or (i > 0 and parts[i - 1] == "src"))), None)
                if start is None:
                    continue
                segs = [s for s in parts[start + 1:] if not (s.startswith("(") and s.endswith(")"))
                        and not s.startswith("@")]
                if segs and segs[0] in LOCALE_SEGMENTS:
                    segs = segs[1:]
                found.setdefault(norm_route("/" + "/".join(segs)), str(e.relative_to(root)))
    return found


def load_checks(root: Path) -> dict:
    p = root / CHECKS
    if not p.is_file():
        return {"screens": {}}
    data = json.loads(p.read_text())
    data.setdefault("screens", {})
    return data


def save_checks(root: Path, data: dict) -> None:
    p = root / CHECKS
    p.parent.mkdir(parents=True, exist_ok=True)
    meta_io.write_text(p, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def visual_diff_script() -> Path | None:
    here = Path(__file__).resolve()
    for cand in (here.parents[2] / "screenshot-to-page" / "scripts" / "visual_diff.py",
                 here.parents[1] / "screenshot-to-page" / "scripts" / "visual_diff.py"):
        if cand.is_file():
            return cand
    return None


def measure(board: Path, render: Path, threshold: float, out: Path) -> tuple[float, bool]:
    script = visual_diff_script()
    if script is None:
        sys.exit("visual_diff.py not found: install the screenshot-to-page skill beside dev-flow.")
    proc = subprocess.run([sys.executable, str(script), str(board), str(render), "--threshold", str(threshold),
                           "--out", str(out)], capture_output=True, text=True)
    m = re.search(r"delta=([\d.]+)%", proc.stdout)
    if proc.returncode not in (0, 1) or not m:
        sys.exit(f"visual_diff.py failed on {render}: {proc.stderr.strip() or proc.stdout.strip()}")
    return float(m.group(1)), proc.returncode == 0


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


IMPORTED = re.compile(r"""(?:\bfrom|\bimport|\bimport\s*\()\s*['"](\.{1,2}/[^'"]*|@/[^'"]*)['"]""")
WORKS = re.compile(r"<(?:form|input|textarea|select|video|canvas|table)\b|\buse(?:State|Reducer|ActionState|Form|Query|Mutation|SWR)\b|\bfetch\(|['\"]use server['\"]", re.I)

FILLED = re.compile(r"<(?:form|textarea|video|canvas|table)\b|\buse(?:ActionState|Form|Query|Mutation|SWR)\b|\bfetch\(|['\"]use server['\"]", re.I)   # never only a frame


def route_code(root: Path, page: str) -> list[Path]:
    """The page and all it imports from the project, except the primitives in `components/ui`: what has to change for the route to show something else."""
    first = (root / page).resolve()
    home = next((d for d in first.parents if (d / "package.json").is_file()), root)
    found, todo = [], [first]
    while todo:
        f = todo.pop()
        if f in found:
            continue
        found.append(f)
        for name in IMPORTED.findall(f.read_text(encoding="utf-8", errors="replace")):
            if name.startswith("@/components/ui/"):
                continue
            for base in ([home / name[2:], home / "src" / name[2:]] if name.startswith("@/") else [f.parent / name]):
                hit = next((c for c in (base, *(base.parent / (base.name + x) for x in (".tsx", ".ts", ".jsx", ".js")), *(base / f"index{x}" for x in (".tsx", ".ts", ".jsx", ".js")))
                            if c.is_file() and c.suffix in (".tsx", ".ts", ".jsx", ".js")), None)
                if hit:
                    todo.append(hit.resolve())
                    break
    return found


def seal(root: Path, page: str) -> str:
    return hashlib.sha256("\n".join(sorted(sha256(f) for f in route_code(root, page))).encode()).hexdigest()


def issue_state(root: Path, issue: str) -> str | None:
    """`open` or `closed`, on GitHub. None when it cannot be read: another tracker, no network, no login."""
    tracker = read_meta(root).get("tracker") or {}
    repo = str((tracker.get("project") or {}).get("repo") or "")
    if tracker.get("provider") != "github" or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not issue.isdigit():
        return None
    try:
        r = subprocess.run(["gh", "api", f"repos/{repo}/issues/{issue}"], capture_output=True, text=True, timeout=15)
        got = json.loads(r.stdout) if r.returncode == 0 else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return None if got.get("pull_request") else got.get("state")


def not_built(root: Path, page: str, entry: dict | None, beside: list[str], state: str | None) -> tuple[bool, str]:
    """(is it still unbuilt, why) for a screen recorded with `unbuilt`. `beside`: the other screens of the route that match their boards."""
    kept = (entry or {}).get("unbuilt")
    if not kept:
        return False, ""
    name = f"#{kept['issue']}" if str(kept["issue"]).isdigit() else kept["issue"]
    if state == "closed":
        return False, f"{name}, which builds it, is closed"
    unread = "" if state else f" ({name} was not read: nobody knows here if it is closed)"
    if kept.get("seal") and kept.get("page") == page and kept["seal"] == seal(root, page):
        return True, f"a placeholder, {name} builds it{unread}"
    if beside and (state or str(kept["issue"]).isdigit()):
        return True, f"the route shows {', '.join(beside)}, {name} builds this one{unread}"
    return False, f"its page changed since it was recorded as not built ({name}). Still a placeholder: `unbuilt` again"


def screen_status(root: Path, sid: str, entry: dict | None) -> tuple[bool, str]:
    ok, why = compared(root, sid, entry)
    if ok or not (later := (entry or {}).get("postponed")):
        return ok, why
    if today() < str(later.get("until")):
        return True, f"postponed by the user to {later.get('until')} ({later.get('why')})"
    return False, f"{why} — the user had postponed it to {later.get('until')} ({later.get('why')}), and that day has come"


def compared(root: Path, sid: str, entry: dict | None) -> tuple[bool, str]:
    if not entry:
        return False, "no check"
    if not any(entry.get(k) for k in ("waived", *VARIANTS)):
        return False, "no check"
    if entry.get("waived"):
        w = entry["waived"]
        return (bool(str(w.get("reason", "")).strip() and str(w.get("user_said", "")).strip()),
                f"waived by the user: {w.get('reason')}")
    for v in VARIANTS:
        e = entry.get(v) or {}
        board = root / PNG_DIR / f"{sid}-{v}.png"
        if not board.is_file():
            return False, f"{v} board {board.relative_to(root)} is missing"
        if e.get("board_sha256") != sha256(board):
            return False, f"{v} board changed after the check — re-run it"
        if not e.get("passed"):
            return False, f"{v} differs from the board by {e.get('delta_pct')}% (threshold {entry.get('threshold')}%)"
    return True, "matches its board, desktop and phone"


def read_meta(root: Path) -> dict:
    path = root / ".workflow" / "meta.json"
    return meta_io.read_meta(path) if path.is_file() else {}


def known_board(data: dict, sid: str) -> dict:
    """{"desktop": sha, "phone": sha, "at"}: the board this screen was last measured against or that the user accepted. {} the first time."""
    if kept := data.get("boards", {}).get(sid):
        return kept
    e = data["screens"].get(sid) or {}   # a check recorded before `boards` was kept
    return {**{v: e[v]["board_sha256"] for v in VARIANTS}, "at": e.get("checked_at", "")} if all(e.get(v) for v in VARIANTS) else {}


def approved_since(meta: dict, sid: str, at: str) -> bool:
    """Did the user approve this screen's drawing after `at`? wireframes.py approve, with --amend or --replace."""
    wf = meta.get("wireframes") or {}
    times = [wf.get("approved_at")] + [x.get("approved_at") for x in wf.get("amendments") or [] if sid in (x.get("screens") or [])]
    return any(str(t or "") > at for t in times)


def moved_board(root: Path, data: dict, sid: str) -> str | None:
    """Why the board file is not the one the user approved, or None."""
    known = known_board(data, sid)
    changed = [v for v in VARIANTS if known and sha256(root / PNG_DIR / f"{sid}-{v}.png") != known[v]]
    if not changed or approved_since(read_meta(root), sid, known["at"]):
        return None
    return (f"{sid}: the {' and '.join(changed)} board is not the file of the last check, and no approval of the user came in between. Restore it from git. "
            f"If they decided to change the drawing: wireframe-canvas/scripts/wireframes.py approve --amend --screens {sid} --user-said \"<their words>\"")


def png_width(path: Path) -> int | None:
    head = path.read_bytes()[:24]
    return int.from_bytes(head[16:20], "big") if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) == 24 else None


def cmd_accept(a: argparse.Namespace) -> int:
    root, data, problems = a.root, load_checks(a.root), []
    screens = list(dict.fromkeys(x for x in re.split(r"[\s,]+", a.screens) if x))
    try:
        question = asked.shown(a.asked, a.option, "accept", ("accept", "fix"))
    except ValueError as e:
        problems.append(str(e))
    if not screens or not a.change.strip() or not a.user_said.strip():
        problems.append("--screens, --change (what the user decided) and --user-said (their words) are all needed")
    for sid in screens:
        files = {v: (root / PNG_DIR / f"{sid}-{v}.png", a.renders / f"{sid}-{v}.png") for v in VARIANTS}
        if gone := [str(f) for pair in files.values() for f in pair if not f.is_file()]:
            problems.append(f"{sid}: not there: {', '.join(gone)}")
        elif why := moved_board(root, data, sid):
            problems.append(why)
        else:
            entry = data["screens"].get(sid) or {}
            for v, (board, render) in files.items():
                e = entry.get(v) or {}
                if e.get("render_sha256") != sha256(render) or e.get("board_sha256") != sha256(board):
                    problems.append(f"{sid}: `record` never measured this {v} render against its board, so there was no difference to show the user")
                elif png_width(render) != png_width(board):
                    problems.append(f"{sid}: the {v} render is {png_width(render)} px wide, the board {png_width(board)}")
    if problems:
        print("\n".join(["Refused, nothing changed:", *(f"  ✗ {p}" for p in problems)]), file=sys.stderr)
        return 1
    at, was = now_iso(), {}
    for sid in screens:
        entry = data["screens"][sid]
        was[sid] = {v: entry[v]["delta_pct"] for v in VARIANTS}
        for v in VARIANTS:
            shutil.copyfile(a.renders / f"{sid}-{v}.png", root / PNG_DIR / f"{sid}-{v}.png")
            entry[v] = {**entry[v], "board_sha256": entry[v]["render_sha256"], "delta_pct": 0.0, "passed": True}
        entry["checked_at"] = at
        data.setdefault("boards", {})[sid] = {**{v: entry[v]["board_sha256"] for v in VARIANTS}, "at": at}
    data.setdefault("accepted", []).append({"change": a.change.strip(), "screens": was, "asked": question, "user_said": a.user_said.strip(), "at": at})
    save_checks(root, data)
    print(f"{len(screens)} screens have a new board: {a.change.strip()}\n"
          f"  Commit {PNG_DIR}/ with .workflow/board-checks.json. The canvas still shows the old drawing: start from these pictures when a screen is drawn again.")
    return 0


def report(root: Path) -> dict:
    meta = read_meta(root)
    inventory = str((meta.get("wireframes") or {}).get("inventory") or INVENTORY)
    rows = inventory_rows(root, inventory)
    routes = app_routes(root)
    checks = load_checks(root)["screens"]
    built, failing, unbuilt = [], [], []
    match = {r["id"]: compared(root, r["id"], checks.get(r["id"]))[0] and not checks[r["id"]].get("waived") for r in rows}
    states: dict[str, str | None] = {}
    for r in rows:
        page = routes.get(norm_route(r["route"]))
        if not page:
            continue
        entry, still = checks.get(r["id"]), ""
        if kept := (entry or {}).get("unbuilt"):
            issue = str(kept["issue"])
            if issue not in states:
                states[issue] = issue_state(root, issue)
            beside = [x["id"] for x in rows if x["id"] != r["id"] and match[x["id"]] and norm_route(x["route"]) == norm_route(r["route"])]
            holds, still = not_built(root, page, entry, beside, states[issue])
            if holds:
                unbuilt.append({"id": r["id"], "route": r["route"], "page": page, "why": still})
                continue
        ok, why = screen_status(root, r["id"], entry)
        if still and not ok:
            why = f"{why}: {still}"
        item = {"id": r["id"], "route": r["route"], "page": page, "ok": ok, "why": why}
        built.append(item)
        if not ok:
            failing.append(item)
    return {"inventory": inventory, "screens": len(rows), "built": built, "failing": failing, "unbuilt": unbuilt}


def cmd_record(a: argparse.Namespace) -> int:
    root, data = a.root, load_checks(a.root)
    if a.threshold > DEFAULT_THRESHOLD:
        print(f"Refused: the limit is {DEFAULT_THRESHOLD}%. A page the user accepts as it is: `waive`; a change they decided: `accept`.", file=sys.stderr)
        return 1
    if all((root / PNG_DIR / f"{a.screen}-{v}.png").is_file() for v in VARIANTS) and (why := moved_board(root, data, a.screen)):
        print(f"Refused: {why}", file=sys.stderr)
        return 1
    entry: dict = {"threshold": a.threshold, "checked_at": now_iso()}
    out_dir = root / ".workflow" / "board-checks"
    out_dir.mkdir(parents=True, exist_ok=True)
    for v, render in (("desktop", a.desktop), ("phone", a.phone)):
        board = root / PNG_DIR / f"{a.screen}-{v}.png"
        if not board.is_file():
            print(f"Refused: {board.relative_to(root)} does not exist — export the approved artboards first "
                  "(wireframe-canvas/scripts/wireframes.py pngs).", file=sys.stderr)
            return 1
        if not render.is_file():
            print(f"Refused: the render {render} does not exist.", file=sys.stderr)
            return 1
        delta, passed = measure(board, render, a.threshold, out_dir / f"{a.screen}-{v}.diff.png")
        entry[v] = {"board_sha256": sha256(board), "render_sha256": sha256(render), "delta_pct": round(delta, 2),
                    "passed": passed}
    shas = {v: entry[v]["board_sha256"] for v in VARIANTS}
    known = known_board(data, a.screen)
    if shas != {v: known.get(v) for v in VARIANTS}:   # `at` stays when the board is the same: an approval may be waiting for its new file
        known = {**shas, "at": entry["checked_at"]}
    data.setdefault("boards", {})[a.screen] = known
    ok = all(entry[v]["passed"] for v in VARIANTS)
    if not ok and (later := (data["screens"].get(a.screen) or {}).get("postponed")):
        entry["postponed"] = later   # looking earlier than agreed takes nothing away
    data["screens"][a.screen] = entry
    save_checks(root, data)
    print(f"{'✓' if ok else '✗'} {a.screen}: desktop {entry['desktop']['delta_pct']}%, phone {entry['phone']['delta_pct']}% "
          f"(threshold {a.threshold}%) — diffs in .workflow/board-checks/")
    if not ok:
        print("  Not done: tune the primitive until it renders the board (golden rule 3), then record again.\n"
              "  Only a change the user decided, on several pages at once (a menu entry): show them the pages, then `accept`.")
    return 0 if ok else 1


def cmd_waive(a: argparse.Namespace) -> int:
    if not a.reason.strip() or not a.user_said.strip():
        print("Refused: a waiver needs --reason and --user-said, the user's own words.", file=sys.stderr)
        return 1
    data = load_checks(a.root)
    if known := known_board(data, a.screen):
        data.setdefault("boards", {})[a.screen] = known
    data["screens"][a.screen] = {"waived": {"reason": a.reason.strip(), "user_said": a.user_said.strip(),
                                            "recorded_at": now_iso()}}
    save_checks(a.root, data)
    print(f"{a.screen}: waived — {a.reason.strip()}")
    return 0


def cmd_postpone(a: argparse.Namespace) -> int:
    screens, said = list(dict.fromkeys(x for x in re.split(r"[\s,]+", a.screens) if x)), " ".join(a.user_said.split())
    built, problems = {i["id"]: i for i in report(a.root)["built"]}, []
    try:
        if date.fromisoformat(a.until).isoformat() <= today():
            problems.append(f"--until {a.until}: a day after today")
    except ValueError:
        problems.append(f"--until {a.until!r}: a day, as 2027-01-18. For a sprint, the day it starts")
    if not a.why.strip():
        problems.append("--why is empty: what the user is waiting for, e.g. \"before Sprint 3\"")
    if not a.asked.strip() and not set(re.findall(r"\w+", said.lower())) - asked.REPLY:
        problems.append(f"--user-said {said!r} agrees with something and does not say what: add --asked with the question they answered")
    if not said:
        problems.append("--user-said is empty: only the user postpones a comparison")
    if not screens:
        problems.append("--screens is empty")
    for sid in screens:
        if sid not in built:
            problems.append(f"{sid}: no built screen of the inventory has this ID")
        elif built[sid]["ok"] and not built[sid]["why"].startswith("postponed"):
            problems.append(f"{sid}: nothing to postpone, {built[sid]['why']}")
    if problems:
        print("\n".join(["Refused, nothing changed:", *(f"  ✗ {p}" for p in problems)]), file=sys.stderr)
        return 1
    data = load_checks(a.root)
    for sid in screens:
        data["screens"].setdefault(sid, {})["postponed"] = {"until": a.until, "why": a.why.strip(), "user_said": said, "recorded_at": now_iso(),
                                                            **({"asked": " ".join(a.asked.split())} if a.asked.strip() else {})}
    save_checks(a.root, data)
    print(f"{', '.join(screens)}: postponed to {a.until} — {a.why.strip()}. From that day they are refused again until they are compared")
    return 0


def works(root: Path, page: str, routes: dict[str, str]) -> list[Path]:
    """The files that make a route more than a placeholder. What another route shows too is the app's frame, and a header may keep a state of its own (its
    language menu): it counts only with a form or data in it."""
    others = {f for p in set(routes.values()) - {page} for f in route_code(root, p)}
    return [f for f in route_code(root, page) if (FILLED if f in others else WORKS).search(f.read_text(encoding="utf-8", errors="replace"))]


def cmd_unbuilt(a: argparse.Namespace) -> int:
    root, screens, problems = a.root, list(dict.fromkeys(x for x in re.split(r"[\s,]+", a.screens) if x)), []
    issue = a.issue.strip().lstrip("#")
    rows = {r["id"]: r["route"] for r in inventory_rows(root, str((read_meta(root).get("wireframes") or {}).get("inventory") or INVENTORY))}
    routes, data, found = app_routes(root), load_checks(root), {}
    state = issue_state(root, issue)
    if not re.fullmatch(r"\d+|[A-Z][A-Z0-9_]*-\d+", issue):
        problems.append(f"--issue {a.issue!r}: the issue that builds these screens, as 17 or ENG-12")
    elif (read_meta(root).get("tracker") or {}).get("provider") == "github" and state != "open":
        problems.append(f"#{issue} is closed: what it builds is due" if state == "closed" else f"#{issue} could not be read on GitHub: it has to be an open issue of this project")
    if not screens:
        problems.append("--screens is empty")
    for sid in screens:
        page = routes.get(norm_route(rows[sid])) if sid in rows else None
        if not page:
            problems.append(f"{sid}: " + ("its route has no page yet, so nothing asks for it" if sid in rows else "not in the inventory"))
            continue
        entry = data["screens"].get(sid) or {}
        if data.get("boards", {}).get(sid) or any(entry.get(v) for v in VARIANTS):
            problems.append(f"{sid}: it was compared with its board already, so it was built")
            continue
        beside = [x for x, route in rows.items() if x != sid and norm_route(route) == norm_route(rows[sid])
                  and compared(root, x, data["screens"].get(x))[0] and not data["screens"][x].get("waived")]
        if beside and state:
            found[sid] = {"page": page}
            continue
        if "placeholder" not in (root / page).read_text(encoding="utf-8", errors="replace").lower():
            problems.append(f"{sid}: {page} does not say that it is a placeholder, and no other screen of that route matches its board")
        elif real := works(root, page, routes):
            problems.append(f"{sid}: a placeholder has no form, data or state of its own, and there is some in {', '.join(str(f.name) for f in real[:3])}")
        else:
            found[sid] = {"page": page, "seal": seal(root, page)}
    if problems:
        print("\n".join(["Refused, nothing changed:", *(f"  ✗ {p}" for p in problems)]), file=sys.stderr)
        return 1
    for sid, kept in found.items():
        data["screens"].setdefault(sid, {})["unbuilt"] = {"issue": issue, **kept, "recorded_at": now_iso()}
    save_checks(root, data)
    print(f"{', '.join(screens)}: not built yet, {'#' if issue.isdigit() else ''}{issue} builds it. The comparison is due when it does")
    return 0


def cmd_verify(a: argparse.Namespace) -> int:
    r = report(a.root)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{len(r['built'])} built screens of {r['screens']} in {r['inventory']}")
        for item in r["built"]:
            print(f"  {'⏳' if item['ok'] and item['why'].startswith('postponed') else '✓' if item['ok'] else '✗'} {item['id']} {item['route']} ({item['page']}): {item['why']}")
        for item in r["unbuilt"]:
            print(f"  ⬚ {item['id']} {item['route']} ({item['page']}): {item['why']}")
    return 1 if r["failing"] else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record")
    p.add_argument("root", type=Path)
    p.add_argument("--screen", required=True)
    p.add_argument("--desktop", type=Path, required=True, help="the route rendered at 1440")
    p.add_argument("--phone", type=Path, required=True, help="the route rendered at 390")
    p.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD, help=f"stricter than {DEFAULT_THRESHOLD}, never looser")
    p.set_defaults(func=cmd_record)
    c = sub.add_parser("accept")
    c.add_argument("root", type=Path)
    c.add_argument("--screens", required=True, metavar="IDS", help="every screen the change touches, e.g. A1,A2")
    c.add_argument("--renders", type=Path, required=True, help="the folder with <ID>-desktop.png and <ID>-phone.png, as `record` measured them")
    c.add_argument("--change", required=True, help="what the user decided, in one line")
    asked.add_arguments(c, ("accept", "fix"))
    c.add_argument("--user-said", required=True)
    c.set_defaults(func=cmd_accept)
    w = sub.add_parser("waive")
    w.add_argument("root", type=Path)
    w.add_argument("--screen", required=True)
    w.add_argument("--reason", required=True)
    w.add_argument("--user-said", required=True)
    w.set_defaults(func=cmd_waive)
    l = sub.add_parser("postpone")
    l.add_argument("root", type=Path)
    l.add_argument("--screens", required=True, metavar="IDS")
    l.add_argument("--until", required=True, metavar="YYYY-MM-DD", help="the day the comparison is due again; for a sprint, the day it starts")
    l.add_argument("--why", required=True)
    l.add_argument("--asked", default="", metavar="QUESTION", help="the question, when their words are only a yes")
    l.add_argument("--user-said", required=True)
    l.set_defaults(func=cmd_postpone)
    u = sub.add_parser("unbuilt")
    u.add_argument("root", type=Path)
    u.add_argument("--screens", required=True, metavar="IDS")
    u.add_argument("--issue", required=True, metavar="N", help="the open issue that builds them")
    u.set_defaults(func=cmd_unbuilt)
    v = sub.add_parser("verify")
    v.add_argument("root", type=Path)
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=cmd_verify)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
