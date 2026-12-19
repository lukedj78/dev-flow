#!/usr/bin/env python3
"""Page = board: a screen is done only when its render matches its approved artboard, desktop and phone.

    board_check.py record <root> --screen C1 --desktop <render-1440.png> --phone <render-390.png> [--threshold 2.0]
    board_check.py waive  <root> --screen D3 --reason "..." --user-said "<the user's words>"
    board_check.py verify <root> [--json]      # exit 1 when a built screen has no passing check

`record` diffs each render against `docs/wireframes/png/<ID>-desktop.png` / `-phone.png` with
`screenshot-to-page/scripts/visual_diff.py` (the number is measured here, never typed in) and stores the
result in `.workflow/board-checks.json` with the board's sha256, so a board changed after the check makes the
check stale. `verify` lists the screens of the inventory whose route has a `page.tsx` in the app, and refuses
each one without a passing, current check or a waiver the user gave in words.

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
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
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


def screen_status(root: Path, sid: str, entry: dict | None) -> tuple[bool, str]:
    if not entry:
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


def report(root: Path) -> dict:
    meta_path = root / ".workflow" / "meta.json"
    meta = meta_io.read_meta(meta_path) if meta_path.is_file() else {}
    inventory = str((meta.get("wireframes") or {}).get("inventory") or INVENTORY)
    rows = inventory_rows(root, inventory)
    routes = app_routes(root)
    checks = load_checks(root)["screens"]
    built, failing = [], []
    for r in rows:
        page = routes.get(norm_route(r["route"]))
        if not page:
            continue
        ok, why = screen_status(root, r["id"], checks.get(r["id"]))
        item = {"id": r["id"], "route": r["route"], "page": page, "ok": ok, "why": why}
        built.append(item)
        if not ok:
            failing.append(item)
    return {"inventory": inventory, "screens": len(rows), "built": built, "failing": failing}


def cmd_record(a: argparse.Namespace) -> int:
    root = a.root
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
    data = load_checks(root)
    data["screens"][a.screen] = entry
    save_checks(root, data)
    ok = all(entry[v]["passed"] for v in VARIANTS)
    print(f"{'✓' if ok else '✗'} {a.screen}: desktop {entry['desktop']['delta_pct']}%, phone {entry['phone']['delta_pct']}% "
          f"(threshold {a.threshold}%) — diffs in .workflow/board-checks/")
    if not ok:
        print("  Not done: tune the primitive until it renders the board (golden rule 3), then record again.")
    return 0 if ok else 1


def cmd_waive(a: argparse.Namespace) -> int:
    if not a.reason.strip() or not a.user_said.strip():
        print("Refused: a waiver needs --reason and --user-said, the user's own words.", file=sys.stderr)
        return 1
    data = load_checks(a.root)
    data["screens"][a.screen] = {"waived": {"reason": a.reason.strip(), "user_said": a.user_said.strip(),
                                            "recorded_at": now_iso()}}
    save_checks(a.root, data)
    print(f"{a.screen}: waived — {a.reason.strip()}")
    return 0


def cmd_verify(a: argparse.Namespace) -> int:
    r = report(a.root)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{len(r['built'])} built screens of {r['screens']} in {r['inventory']}")
        for item in r["built"]:
            print(f"  {'✓' if item['ok'] else '✗'} {item['id']} {item['route']} ({item['page']}): {item['why']}")
    return 1 if r["failing"] else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record")
    p.add_argument("root", type=Path)
    p.add_argument("--screen", required=True)
    p.add_argument("--desktop", type=Path, required=True, help="the route rendered at 1440")
    p.add_argument("--phone", type=Path, required=True, help="the route rendered at 390")
    p.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    p.set_defaults(func=cmd_record)
    w = sub.add_parser("waive")
    w.add_argument("root", type=Path)
    w.add_argument("--screen", required=True)
    w.add_argument("--reason", required=True)
    w.add_argument("--user-said", required=True)
    w.set_defaults(func=cmd_waive)
    v = sub.add_parser("verify")
    v.add_argument("root", type=Path)
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=cmd_verify)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
