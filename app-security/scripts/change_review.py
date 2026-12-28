#!/usr/bin/env python3
"""change_review.py — the light security review: one change, one read-only agent, timed from start to end.

    change_review.py pick   --base origin/develop [--head HEAD]          does this change need it? exit 0 yes, 10 no
    change_review.py start  --base origin/develop --out DIR [--pr 12]    write the prompt, start the clock
    change_review.py start  --night --out DIR                            the same, on what landed in the last 24 hours
    change_review.py start  --files app/a.ts lib/b.ts --out DIR          the same, on whole files, changed or not
    change_review.py finish --out DIR                                    judge DIR/replies/change.txt, stop the clock

Between `start` and `finish` one agent that did not write the code answers DIR/packets/change.md
(references/change-review.md). Prompt and verdict are Cloudflare's security-audit skill, from a pinned copy
(references/full-audit.md §2); this script chooses the change, keeps the time, and says what may be written in public.

`finish` exits 0 nothing serious, 1 something to fix before the merge, 2 the review did not run, 4 only part was read.
2 and 4 are never a pass. The project's choice is `.github/security-review.json`, read from the base of the change:
{"review": "delicate" | "all" | "off", "also": ["^lib/exports/"]}. No file means "delicate". Other keys are not read here.
Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PIN = "ff8913ca900023b4b50b7d0db54fb9c321d7d29f"
CONFIG = ".github/security-review.json"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "dev-flow"
NOTHING = 10

# Read in the path. A name proves nothing; here a wrong guess costs one short review, so it leans towards yes.
PATHS = {
    "sign-in and permissions": r"auth(?!or)|log-?in|log-?out|sign-?(in|up|out)|session|passkey|password|otp|token|permission|"
                               r"polic(y|ies)|role|middleware|(^|/)proxy\.[jt]s|admin|cors|csrf",
    "payments": r"payment|checkout|billing|invoice|stripe|refund|subscription|receipt|webhook",
    "personal data": r"account|profile|customer|(^|/)users?([/._-]|$)|orders?([/._-]|$)|address|consent|privacy|gdpr|export|upload",
    "secrets and pipelines": r"(^|/)\.env|secret|credential|(^|/)\.github/workflows/",
}
# Read in the changed lines: who is asking, and whose data it is. A page named receipt/[id] is caught by neither its
# folder nor its author, so the code has the last word.
LINES = {
    "sign-in and permissions": r"get(Server)?Session|getCurrentUser|require(User|Auth|Admin|Member)|verifySession|\bauth\(|"
                               r"\bcookies\(|\bjwt|is_?admin|\brole\b(?!=[\"'{])|authorization['\"]?\s*[:\]]",
    "personal data": r"\b(user|owner|customer|account|tenant|org)_?id\b",
}
SKIP = re.compile(r"(^|/)(__tests__|tests?|e2e|fixtures|docs|node_modules|dist)/|\.(test|spec)\.[a-z]+$|\.(md|mdx|png|jpe?g|svg|webp|ico|"
                  r"css|woff2?|snap)$|(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|bun\.lockb?)$", re.I)


class CannotRun(Exception):
    pass


def git(root: Path, *args: str) -> str:
    got = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, errors="replace")
    if got.returncode:
        raise CannotRun(f"git {' '.join(args[:3])}: {got.stderr.strip()[:300]}")
    return got.stdout


def config(root: Path, base: str) -> dict:
    """From the base, not from the change: a pull request cannot switch off its own review."""
    got = subprocess.run(["git", "-C", str(root), "show", f"{base}:{CONFIG}"], capture_output=True, text=True)
    if got.returncode:
        git(root, "rev-parse", "--verify", f"{base}^{{commit}}")  # a wrong base is an error, a missing file is not
        return {"review": "delicate", "also": []}
    try:
        c = json.loads(got.stdout)
        also = c.get("also", [])
        if c.get("review", "delicate") not in ("delicate", "all", "off") or not isinstance(also, list):
            raise ValueError("`review` is delicate, all or off; `also` is a list of patterns")
        for x in also:
            re.compile(x)
    except (ValueError, AttributeError, TypeError, re.error) as e:
        raise CannotRun(f"{CONFIG} on {base} is not valid: {e}") from e
    return {"review": c.get("review", "delicate"), "also": also}


def why(root: Path, base: str, head: str, cfg: dict) -> dict[str, list[str]]:
    """{reason: files}. Empty means that nothing in the change is delicate."""
    out: dict[str, list[str]] = {}
    span = f"{base}...{head}"
    files = [f for f in git(root, "diff", "--name-only", "--no-renames", "-z", span).split("\0") if f]
    for f in files:
        reasons = [f"the project's own list ({x})" for x in cfg["also"] if re.search(x, f, re.I)]
        if not SKIP.search(f):
            if cfg["review"] == "all":
                reasons.append("every change is reviewed here")
            reasons += [name for name, rx in PATHS.items() if re.search(rx, f, re.I)]
            changed = "\n".join(x[1:] for x in git(root, "diff", "--no-renames", "-U0", span, "--", f":(literal){f}").splitlines()
                                if x[:1] in "+-" and x[:3] not in ("+++", "---"))
            reasons += [name for name, rx in LINES.items() if name not in reasons and re.search(rx, changed, re.I)]
        for r in reasons:
            out.setdefault(r, []).append(f)
    return out


def skill() -> Path:
    home = Path(os.environ.get("SECURITY_AUDIT_HOME") or CACHE / "security-audit-skill")
    if not (home / "skills" / "security-audit" / "SKILL.md").is_file():
        raise CannotRun(f"Cloudflare's skill is not in {home}: references/full-audit.md §2")
    if git(home, "rev-parse", "HEAD").strip() != PIN or git(home, "status", "--porcelain").strip():
        raise CannotRun(f"{home} is not the pinned copy ({PIN[:8]}): references/full-audit.md §2")
    return home / "skills" / "security-audit"


def node(script: Path, *args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["node", str(script), *args], capture_output=True, text=True)
    except FileNotFoundError as e:
        raise CannotRun("Node 18 or later is missing") from e


def spoken(seconds: float) -> str:
    return "less than a minute" if seconds < 60 else f"{round(seconds / 60)} min"


def expected(kind: str) -> str:
    """What the last ones took on this machine. Nothing to go by: say so, do not guess."""
    took = []
    try:
        for line in (CACHE / "security-reviews.jsonl").read_text(encoding="utf-8").splitlines():
            x = json.loads(line)
            if x["kind"] == kind and x["exit"] in (0, 1):
                took.append(x["seconds"])
    except (OSError, ValueError, KeyError):
        pass
    return f"about {spoken(statistics.median(took[-5:]))}, from the last {len(took[-5:])} here" if took else \
        "no earlier review on this machine (references/change-review.md has what was measured)"


def without(root: Path, head: str, files: list[str]) -> str:
    """A commit equal to `head` without `files`: next to it, those files are all new, so they are read whole. It hangs from
    no branch, and git throws it away by itself."""
    there = set(git(root, "ls-tree", "-r", "--name-only", "--full-tree", "-z", head).split("\0"))
    missing = [f for f in files if f not in there]
    if missing:
        raise CannotRun(f"not in {head}: {', '.join(missing)} (paths start from the repository's root)")
    who = {f"GIT_{x}_{y}": z for x in ("AUTHOR", "COMMITTER") for y, z in (("NAME", "review"), ("EMAIL", "review@localhost"))}
    with tempfile.TemporaryDirectory() as d:
        env = {**os.environ, **who, "GIT_INDEX_FILE": str(Path(d) / "index")}
        sha = ""
        for args in (["read-tree", head], ["rm", "-q", "-f", "--cached", "--", *(f":(top,literal){f}" for f in files)], ["write-tree"], None):
            got = subprocess.run(["git", "-C", str(root), *(args or ["commit-tree", sha, "-m", "review"])], env=env, capture_output=True, text=True)
            if got.returncode:
                raise CannotRun(f"git {(args or ['commit-tree'])[0]}: {got.stderr.strip()[:300]}")
            sha = got.stdout.strip()
    return sha


def start(root: Path, base: str | None, head: str, out: Path, night: bool = False, pr: str | None = None,
          files: list[str] | None = None, because: str | None = None) -> int:
    chosen = base or head   # whose choice counts: the branch the change goes into, or the code itself
    if files:
        base = without(root, head, files)
    elif night:
        base = git(root, "rev-list", "-1", "--first-parent", "--before=24 hours ago", head).strip()
        if not base:   # a project born today: everything after its first commit. A shallow clone looks the same, and is not
            if git(root, "rev-parse", "--is-shallow-repository").strip() == "true":
                raise CannotRun("this clone is shallow: fetch the whole history first")
            base = git(root, "rev-list", "--first-parent", head).split()[-1]
        if base == git(root, "rev-parse", head).strip():
            print("nothing landed in the last 24 hours")
            return NOTHING
    elif not base:
        raise CannotRun("--base is missing: the branch the change goes into")
    out = out.resolve()
    if out == root.resolve() or root.resolve() in out.parents:
        raise CannotRun("--out must be outside the repository: what is written there may describe an open hole")
    cfg = config(root, base if night else chosen)
    reasons = {} if night or files else why(root, base, head, cfg)
    if because:
        reasons[because] = files or []
    if cfg["review"] == "off" or not (night or files or reasons):
        print("switched off by the project" if cfg["review"] == "off" else "nothing delicate in this change")
        return NOTHING
    for d in ("packets", "replies"):
        (out / d).mkdir(parents=True, exist_ok=True, mode=0o700)
    (out / "replies" / "change.txt").unlink(missing_ok=True)
    got = node(skill() / "diff-review" / "build-packet.cjs", "--repo", str(root), "--base", base, "--head", head,
               "--out", str(out / "packets" / "change.md"), "--meta", str(out / "meta.json"), *(["--no-merge-base"] if files else []))
    if got.returncode == NOTHING:
        print("only documents, tests or generated files: nothing to review")
        return NOTHING
    if got.returncode:
        raise CannotRun(f"build-packet: {(got.stderr or got.stdout).strip()[:500]}")
    kind = "night" if night else "files" if files else "change"
    state = {"kind": kind, "pr": pr, "base": git(root, "rev-parse", base).strip(), "head": git(root, "rev-parse", head).strip(),
             "why": reasons, "started": time.time()}
    (out / "state.json").write_text(json.dumps(state), encoding="utf-8")
    print(f"start: {'night' if night else 'light'} security review of "
          f"{'what landed in the last 24 hours' if night else f'{len(files)} file(s), whole' if files else f'pull request {pr}' if pr else 'this change'}")
    for r, touched in reasons.items():
        print(f"why: {r}{' — ' if touched else ''}{', '.join(touched[:4])}{f' and {len(touched) - 4} more' if len(touched) > 4 else ''}")
    print(f"expected: {expected(kind)}")
    print(f"packet: {out / 'packets' / 'change.md'}")
    return 0


def finish(root: Path, out: Path) -> int:
    try:
        state = json.loads((out / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise CannotRun(f"no review was started in {out}") from e
    reply = out / "replies" / "change.txt"
    seconds = (reply.stat().st_mtime if reply.is_file() else time.time()) - state["started"]
    reply.parent.mkdir(parents=True, exist_ok=True)
    reply.touch()   # an empty answer makes the gate say that the review did not run
    got = node(skill() / "diff-review" / "gate.cjs", "--input", str(reply), "--meta", str(out / "meta.json"), "--repo", str(root),
               "--markdown", str(out / "report.md"), "--json", str(out / "result.json"))
    code = got.returncode if got.returncode in (0, 1, 4) else 2
    said = {0: "nothing to fix before the merge", 1: "something to fix before the merge",
            2: "NOT completed", 4: "only part of the change was read"}[code]
    name = {"night": "Night security review"}.get(state["kind"], "Light security review")
    # enough to notice a slow one, nothing that tells a stranger where to look
    line = f"{name} of {state['head'][:8]}: {'completed' if code in (0, 1) else 'not completed'} in {spoken(seconds)}."
    if not state.get("finished"):
        state["finished"] = time.time()
        (out / "state.json").write_text(json.dumps(state), encoding="utf-8")
        CACHE.mkdir(parents=True, exist_ok=True)
        with (CACHE / "security-reviews.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": state["kind"], "seconds": round(seconds), "exit": code, "head": state["head"][:8]}) + "\n")
    print(f"result: {said}")
    print(f"took: {spoken(seconds)} ({round(seconds)} s)")
    print(f"for a public pull request, only this: {line}")
    print(f"details, private: {out / 'report.md'}")
    try:
        found = json.loads((out / "result.json").read_text(encoding="utf-8")).get("findings", []) if code != 2 else []
    except (OSError, ValueError):
        found = []
    for key, f in keyed(found):
        print(f"  {f['severity']:<8} {key}  {f['file']}:{f['line']}  {f['title']}")
    if code == 2:
        print((got.stderr or got.stdout).strip()[:500], file=sys.stderr)
    return code


def keyed(findings: list) -> list[tuple[str, dict]]:
    """A key for bug-triage that is the same the night after: file and kind of defect. Never the title, which the reviewer
    words anew each time, nor the line, which moves."""
    out, seen = [], {}
    for f in findings:
        key = "audit/" + hashlib.sha256(f"{f.get('file')}\n{f.get('cwe') or f.get('category')}".encode()).hexdigest()[:12]
        seen[key] = seen.get(key, 0) + 1
        out.append((key if seen[key] == 1 else f"{key}-{seen[key]}", f))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--base", required=True)
    s = sub.add_parser("start")
    s.add_argument("--base")
    s.add_argument("--night", action="store_true", help="what landed in the last 24 hours, whatever it touches")
    s.add_argument("--files", nargs="+", help="read these whole, changed or not: paths from the repository's root")
    s.add_argument("--because", help="review it even if nothing in it looks delicate, and say this as the reason")
    s.add_argument("--pr", help="the pull request's number, for the announcement")
    f = sub.add_parser("finish")
    for x in (p, s):
        x.add_argument("--head", default="HEAD")
    for x in (s, f):
        x.add_argument("--out", type=Path, required=True, help="a folder outside the repository")
    for x in (p, s, f):
        x.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        if a.cmd == "finish":
            return finish(a.root, a.out)
        if a.cmd == "start":
            return start(a.root, a.base, a.head, a.out, a.night, a.pr, a.files, a.because)
        cfg = config(a.root, a.base)
        reasons = {} if cfg["review"] == "off" else why(a.root, a.base, a.head, cfg)
        for r, files in reasons.items():
            print(f"{r}: {', '.join(files)}")
        if not reasons:
            print("switched off by the project" if cfg["review"] == "off" else "nothing delicate in this change")
        return 0 if reasons else NOTHING
    except CannotRun as e:
        print(f"cannot run: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
