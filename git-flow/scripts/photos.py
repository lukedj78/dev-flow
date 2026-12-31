#!/usr/bin/env python3
"""photos.py — the project's own checks photograph its pages, and the door looks at the pictures (references/door.md §What it sees).

    photos.py --start "pnpm start --port 3311" --url http://localhost:3311 --out DIR [--base HEAD^1] [--widths 1440,390] / /cart

A step of the project's checks, after the build: it starts what they built, takes each page at each width, stops it. Never in the door, that has
the key and the rights to merge, and must not run a pull request's code.

It does nothing when no screen changed since `--base`: on GitHub the first parent of the pull request's trial merge. When git cannot say, it
takes them. Exit 0, also with nothing to do; 1 when a page could not be taken (the others are kept); 2 bad input; 3 no browser or no `node`.
Stdlib only. `app-verification` must be next to this skill: its probe opens the browser.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

PROBE = Path(__file__).resolve().parents[2] / "app-verification" / "scripts" / "render_probe.mjs"
SLICE = 1600   # a page as long as it is wide many times over is made small before anybody looks at it, and a word cut in two is not seen
# what can change how a page looks. The texts too: a longer word is what breaks a button
SCREEN = re.compile(r"\.(tsx|jsx|vue|svelte|astro|html|mdx|css|scss|sass|less|svg|png|jpe?g|webp|avif|gif|woff2?)$|(^|/)(messages|locales|i18n)/.+\.json$", re.I)
NOT_SHOWN = re.compile(r"(^|/)(__tests__|tests?|e2e|spec|evals|docs|\.[^/]+)/|[._-](test|spec|eval|stories)\.\w+$", re.I)


def screens(names: list[str]) -> list[str]:
    return [x for x in names if SCREEN.search(x) and not NOT_SHOWN.search(x)]


def changed(base: str) -> list[str] | None:
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", base, "HEAD", "--"], capture_output=True, text=True)
    return None if r.returncode else [x for x in r.stdout.split("\0") if x]


def ready(url: str, app: subprocess.Popen, seconds: int) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if app.poll() is not None:
            return False
        try:
            urllib.request.urlopen(url, timeout=5).close()
            return True
        except urllib.error.HTTPError:
            return True   # it answers: what it says is in the picture
        except OSError:
            time.sleep(0.5)
    return False


def stop(app: subprocess.Popen) -> None:
    """Its whole group: `pnpm start` leaves the server behind when only pnpm is stopped."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(app.pid, sig)
            app.wait(timeout=10)
        except (ProcessLookupError, PermissionError):   # nobody left; a Mac says it the second way
            return
        except subprocess.TimeoutExpired:
            continue
    # a kill is only sent: the server that the command left behind can still answer for a moment
    for _ in range(50):
        try:
            os.killpg(app.pid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.1)


def name_of(page: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", page.lower()).strip("-")[:60] or "home"


def take(url: str, pages: list[str], widths: str, out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    worst = 0
    for n, page in enumerate(pages, 1):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(["node", str(PROBE), url.rstrip("/") + page, "--widths", widths, "--photos", "--slice", str(SLICE), "--out", tmp], capture_output=True, text=True)
            if r.returncode == 3:
                print(r.stderr.strip(), file=sys.stderr)
                return 3
            if r.returncode:
                print(f"{page} could not be taken: {r.stderr.strip()[-300:]}", file=sys.stderr)
                worst = 1
            for shot in sorted(Path(tmp).glob("probe-*.png")):   # the number keeps two pages with the same name apart
                (out / f"{n}-{name_of(page)}-{shot.name[6:]}").write_bytes(shot.read_bytes())
    return worst


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages", nargs="+", help="addresses that begin with /")
    ap.add_argument("--start", required=True, help="the command that starts what the checks built, with no shell: variables go in the step's `env`")
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base", default="HEAD^1")
    ap.add_argument("--widths", default="1440,390")
    ap.add_argument("--wait", type=int, default=60, help="seconds for the app to answer")
    a = ap.parse_args(argv)
    if bad := [p for p in a.pages if not p.startswith("/") or p.startswith("//")]:
        print(f"a page begins with one /: {', '.join(bad)}", file=sys.stderr)
        return 2
    names = changed(a.base)
    if names is not None and not screens(names):
        print("no screen changed: no photos")
        return 0
    try:
        app = subprocess.Popen(shlex.split(a.start), start_new_session=True)
    except (OSError, ValueError, IndexError) as e:
        print(f"--start cannot be run: {e}", file=sys.stderr)
        return 2
    try:
        if not ready(a.url, app, a.wait):
            print(f"nothing answers at {a.url}: no photos", file=sys.stderr)
            return 1
        code = take(a.url, a.pages, a.widths, a.out)
    except FileNotFoundError:
        print("`node` is not here: no photos", file=sys.stderr)
        return 3
    finally:
        stop(app)
    print(f"{len(list(a.out.glob('*.png')))} photos in {a.out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
