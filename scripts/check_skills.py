#!/usr/bin/env python3
"""The security check of the skills in THIS repository: the scanner a third-party skill gets, on our own.

    python3 scripts/check_skills.py --changed origin/main      # what a pull request changed
    python3 scripts/check_skills.py --all                      # every skill
    python3 scripts/check_skills.py --all --counts-only        # for a public log: how many, never what
    python3 scripts/check_skills.py --all --newest             # the newest scanner that is at least 7 days old
    python3 scripts/check_skills.py --accept "why" SKILL ...   # after reading them: these findings are not a danger

Exit 0 nothing new · 1 a serious finding nobody accepted · 2 a skill could not be checked, which is not a pass.

Why a list of accepted findings (`skill-security-accepted.json`) and not the scanner's own verdict: on 2026-12-28
SkillSpector 2.14.0 said DO_NOT_INSTALL for 40 of our 65 skills, over sentences such as a test that contains `rm -rf /`.
So the question here is what is NEW. A finding is its rule, its file and the text of its line: moving the line changes
nothing, editing it asks again. An acceptance is a line in the diff, so the person who merges sees it.

It reads patterns, not meaning. An order written in plain words passes: registry-intake's `skill_scan.py prompt`
prints the text for an agent that reads a skill and can do nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACCEPTED = ROOT / "scripts" / "skill-security-accepted.json"
WORKERS = 4
MIN_AGE_DAYS = 7


def scanner():
    p = ROOT / "registry-intake" / "scripts" / "skill_scan.py"
    spec = importlib.util.spec_from_file_location("skill_scan_for_repo", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_paths(*args: str) -> list[str]:
    """Paths, NUL-separated. Without -z git quotes a name with an accent, and the skill it is in looks unchanged."""
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]


def skills() -> list[str]:
    return sorted(p.split("/")[0] for p in git_paths("ls-files", "-z", "--", "*/SKILL.md") if p.count("/") == 1)


def changed(base: str) -> list[str]:
    paths = git_paths("diff", "--name-only", "-z", f"{base}...HEAD")
    touched = {p.split("/")[0] for p in paths}
    # A new scanner version or a change to the check itself is judged on every skill.
    if {"registry-intake/scripts/skill_scan.py", "scripts/check_skills.py"} & set(paths):
        return skills()
    return [s for s in skills() if s in touched]


def key(finding: dict) -> str:
    return f"{finding['rule']} {finding['file']} {finding['sha']}"


def load() -> dict:
    return json.loads(ACCEPTED.read_text(encoding="utf-8")) if ACCEPTED.exists() else {"reasons": {}, "skills": {}}


def tracked_copy(name: str, into: Path) -> Path:
    """The skill as git has it. A local __pycache__ is not shipped, and the scanner calls one a hidden program."""
    for rel in git_paths("ls-files", "-z", "--", name):
        src, dst = ROOT / rel, into / rel
        if src.is_symlink() or src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst, follow_symlinks=False)
    return into / name


def check(ss, name: str, tmp: Path, command: list[str] | None) -> dict:
    if (ROOT / name / "SKILL.md").is_symlink():
        return {"ran": False, "why": "SKILL.md is a link, and the scanner does not follow one"}
    return ss.scan(tracked_copy(name, tmp), command)


def new_findings(result: dict, accepted: list[str]) -> list[dict]:
    return [f for f in result["serious"] if key(f) not in accepted]


def newest_command(ss) -> list[str]:
    day = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=MIN_AGE_DAYS)).strftime("%Y-%m-%dT00:00:00Z")
    cmd = ss.scanner_command(before=day)
    return cmd and [*cmd[:-1], ss.SCANNER]


def main(argv: list[str] | None = None, ss=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--changed", metavar="BASE")
    ap.add_argument("--counts-only", action="store_true")
    ap.add_argument("--newest", action="store_true")
    ap.add_argument("--accept", metavar="WHY")
    args = ap.parse_args(argv)
    ss = ss or scanner()
    names = skills() if args.all else changed(args.changed) if args.changed else args.names
    if unknown := sorted(set(names) - set(skills())):
        print(f"not a skill here: {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not names:
        if args.changed:
            print("no skill changed")
            return 0
        ap.error("name a skill, or use --all or --changed")
    if args.accept is not None and not args.accept.strip():
        ap.error("--accept needs a reason")
    command = newest_command(ss) if args.newest else ss.scanner_command()
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="check-skills-") as tmp, ThreadPoolExecutor(WORKERS) as pool:
        results = dict(zip(names, pool.map(lambda n: check(ss, n, Path(tmp), command), names)))
    book, fresh, failed = load(), 0, []
    for name, r in results.items():
        if not r["ran"]:
            failed.append(name)
            print(f"{name}: NOT CHECKED. {r['why']}")
            continue
        if args.accept:
            why = book["reasons"].setdefault(name, {})
            keys = sorted({key(f) for f in r["serious"]})
            old = set(book["skills"].get(name, []))
            if set(keys) - old:
                day = dt.date.today().isoformat()
                why[day] = "; ".join(filter(None, (why.get(day), args.accept.strip())))
            book["skills"][name] = keys
            book["skills"], book["reasons"] = ({k: v for k, v in sorted(book[b].items()) if v} for b in ("skills", "reasons"))
            continue
        new = new_findings(r, book["skills"].get(name, []))
        fresh += len(new)
        if not args.counts_only:
            for f in new:
                print(f"{name}/{f['file']}:{f['line'] or '?'}  {f['level']} {f['rule']} {f['what']}\n    {f['text'][:200]}")
    if args.accept:
        ACCEPTED.write_text(json.dumps(book, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    partly = sum(len(r["gaps"]) for r in results.values() if r["ran"])
    version = next((r["version"] for r in results.values() if r["ran"]), "?")
    print(f"\n{len(names)} skill(s) · SkillSpector {version} · {time.monotonic() - start:.0f} s · "
          + ("accepted" if args.accept else f"{fresh} new serious finding(s)") + (f" · {len(failed)} NOT CHECKED" if failed else "")
          + (f" · {partly} file(s) the scanner read only in part" if partly else ""))
    if fresh and not args.counts_only:
        print('Fix them, or read them and run: python3 scripts/check_skills.py --accept "why" <skill>')
    print(ss.NOT_PROOF)
    return 2 if failed else 1 if fresh else 0


if __name__ == "__main__":
    sys.exit(main())
