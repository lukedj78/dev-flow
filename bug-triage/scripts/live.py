#!/usr/bin/env python3
"""live.py — is the published version broken? A plain test run, no agent: what fails twice becomes an issue.

    live.py --repo O/N --url https://shop.example --run "npx playwright test -c playwright.live.config.ts" --junit live.xml
            [--link <this run>] [--wait 120] [--root R]

The command gets the address in LIVE_URL and must write a JUnit file. A failure is tried again after --wait seconds, and
only what failed both times is filed, one open issue per test (`triage.py file`, key `live/…`); when everything fails, one
issue says so. The issue carries the test's name and the first line of the error, never an email address or a secret.
The tests, and what they may touch: references/production-check.md.

Exit 0 healthy, 1 something is broken and filed (the run goes red on purpose), 2 a rule refused, 3 the check itself did
not run, which says nothing about the site: no issue. Stdlib only.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage as tr  # noqa: E402

OURS = ("GH_TOKEN", "GITHUB_TOKEN", "JIRA_EMAIL", "JIRA_API_TOKEN", "LINEAR_API_KEY")   # for the issue, not for the tests


class DidNotRun(Exception):
    """The check is broken, not the site."""


def address(url: str) -> str:
    at = urlsplit(url)
    if at.scheme != "https" or not at.hostname or "." not in at.hostname or at.username:
        raise tr.Refused("--url is the published address, https://…, with no user in it")
    return url.rstrip("/")


def results(path: Path) -> dict:
    """Every test that ran → the first line of its error, or None when it passed."""
    try:
        cases = list(ET.parse(path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as e:
        raise DidNotRun(f"no readable JUnit file at {path} ({e})") from e
    out = {}
    for c in cases:
        if c.find("skipped") is not None:
            continue
        bad = next((x for x in (c.find("failure"), c.find("error")) if x is not None), None)
        text = None if bad is None else (bad.get("message") or bad.text or "").strip() or "failed"
        name = f"{c.get('classname') or ''}:{c.get('name') or ''}"
        out[name] = out.get(name) or (text and text.splitlines()[0])   # the same test in two browsers: one red is red
    if not out:
        raise DidNotRun("no test ran")
    return out


def run_once(command: str, url: str | None, junit: Path, root: Path) -> dict:
    junit.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in OURS}
    code = subprocess.run(shlex.split(command), cwd=root, env={**env, **({"LIVE_URL": url} if url else {})}, timeout=1800).returncode
    got = results(junit)
    if code and not any(got.values()):
        raise DidNotRun(f"the command ended with {code} and no test failed")
    return got


def clean(text: str) -> str:
    """The issue may be public: no address, no value of a variable the tests were given."""
    for k, v in os.environ.items():
        if len(v) >= 6 and re.search(r"LIVE_(?!URL)|SECRET|TOKEN|PASSW|KEY", k):
            text = text.replace(v, "[hidden]")
    return tr.EMAIL.sub("[email]", re.sub(r"\x1b\[[\d;]*m", "", text))[:300]


def check(t, url: str, attempt, wait: float, link: str = "", sleep=time.sleep) -> list:
    """What was filed: empty when the published version is healthy."""
    first = attempt()
    if not any(first.values()):
        return []
    sleep(wait)
    again = attempt()
    broken = {k: v for k, v in again.items() if v and first.get(k)}
    if not broken:
        return []
    tail = f"\n\nFound by the check of the published version, twice in a row, on {url}. Where: production." + \
           (f"\n{link}" if link else "")
    origin = "controllo della versione pubblicata" if t.italian else "the check of the published version"
    if len(broken) == len(again) > 1:
        lines = "\n".join(f"- {clean(k)}: {clean(v)}" for k, v in list(broken.items())[:20])
        return [tr.file(t, "Production: every check fails", lines + tail, "live/everything", origin=origin)]
    out = []
    for name, why in broken.items():
        key = "live/" + re.sub(r"[^\w./:#@-]+", "-", name, flags=re.ASCII).strip("-")[:190]
        out.append(tr.file(t, f"Production: {clean(name.split(':', 1)[1])[:120]}", f"{clean(name)}\n\n{clean(why)}{tail}", key,
                           origin=origin))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for name in ("--repo", "--url", "--run", "--junit"):
        ap.add_argument(name, required=True)
    ap.add_argument("--link", default="")
    ap.add_argument("--wait", type=float, default=120)
    ap.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    seen: dict = {}

    def attempt() -> dict:
        got = run_once(a.run, url, a.root / a.junit, a.root)
        seen.clear()
        seen.update(got)
        return got

    try:
        url = address(a.url)
        filed = check(tr.tracker(a.repo, tr.meta_of(a.root)), url, attempt, a.wait, a.link)
    except tr.Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (DidNotRun, subprocess.TimeoutExpired, OSError, RuntimeError, ValueError) as e:
        print(f"the check did not run to the end: {clean(str(e))}. This says nothing about the site", file=sys.stderr)
        return 3
    print(f"{url}\n" + "\n".join(f"{'FAIL' if v else 'ok  '} {clean(k)}{': ' + clean(v) if v else ''}" for k, v in seen.items()))
    print("\n".join(filed) or "the published version is healthy")
    return 1 if filed else 0


if __name__ == "__main__":
    sys.exit(main())
