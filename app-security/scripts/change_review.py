#!/usr/bin/env python3
"""change_review.py — the light security review: one change, one read-only agent, timed from start to end.

    change_review.py start  --base origin/develop --out DIR --repo O/N --pr 12
                                                                         needed? write the prompt, start the clock (exit 10: not needed)
    change_review.py pick   --base origin/develop [--head HEAD]          only the question, without starting: exit 0 yes, 10 no
    change_review.py start  --night --out DIR                            the same, on what landed in the last 24 hours
    change_review.py start  --files app/a.ts lib/b.ts --out DIR          the same, on whole files, changed or not
    change_review.py finish --out DIR                                    judge DIR/replies/change.txt, stop the clock
    change_review.py accept --repo O/N --pr 12 --user-said "…"           the user merges without it, or in spite of it
    change_review.py check  --repo O/N --pr 12                           is the last commit covered? exit 0 yes, 1 no

Between `start` and `finish` one agent that did not write the code answers DIR/packets/change.md
(references/change-review.md). Prompt and verdict are Cloudflare's security-audit skill, from a pinned copy
(references/full-audit.md §2); this script chooses the change, keeps the time, and says what may be written in public.
With --repo the outcome is a commit status, `security-review`, on that exact commit: a new commit has none, so what was
pushed after the review is not covered by it, and git-flow's `ready` stops there.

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
import shlex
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
STATUS = "security-review"

# Read in the path. A name proves nothing; here a wrong guess costs one short review, so it leans towards yes.
PATHS = {
    "sign-in and permissions": r"auth(?!or)|log-?in|log-?out|sign-?(in|up|out)|session|passkey|password|otp|token|permission|"
                               r"polic(y|ies)|role|middleware|(^|/)proxy\.[jt]s|admin|cors|csrf|(^|/)(mcp|identity)([/._-]|$)",
    "payments": r"payment|checkout|billing|invoice|stripe|refund|subscription|receipt|webhook",
    "personal data": r"account|profile|customer|(^|/)users?([/._-]|$)|orders?([/._-]|$)|address|consent|privacy|gdpr|export|upload",
    "secrets and pipelines": r"(^|/)\.env|(^|/)security-review\.json$|secret|credential|(^|/)\.github/workflows/",
}
# Read in the changed lines, comments left out: a hole is often opened in a file whose name says nothing, such as a cookie
# made readable or an amount worked out differently. Each pattern is one way that happens, not a word that sounds serious.
MONEY = r"\w*(?:cents|price|percent|discount|amount|total)\w*"
LINES = {
    "sign-in and permissions": r"get(Server)?Session|getCurrentUser|require(User|Auth|Admin|Member)|verifySession|\bauth\(|"
                               r"\bcookies\(|\bjwt|is_?admin|\brole\b(?!=[\"'{])|authorization['\"]?\s*[:\]]|\bprincipal|"
                               r"\bheaders\.get\(|\bauth:\s*none|\bexpire[sd]?(_?at)?\b",
    "personal data": r"\b(user|owner|customer|account|tenant|org)_?id\b|\.(email|phone)\b|\b(email|phone|buyer)\??\s*:|"
                     r"(query\.|from\(|update\(|insert\(|delete\(|join\()\s*(orders?|users?|accounts?|customers?|invoices?|payments?|sessions?)\b",
    "payments": rf"{MONEY}\)?\s[-+*/]\s|\s[-+*/]\s\(?{MONEY}",
    "what the browser is told to trust": r"X-Frame-Options|Content-Security-Policy|\b(default|script|style|img|connect|object|font|frame)-src\b|"
                                         r"frame-ancestors|form-action|\bhttpOnly\b|\bsameSite\b|Access-Control-|Strict-Transport|nosniff|remotePatterns",
    "what the server accepts": r"\bz\.(string|number|array|object|enum|coerce|email|url|any|unknown)\b|\.(safeParse|passthrough)\(",
    "secrets and pipelines": r"process\.env\.(?!NODE_ENV\b)|import\.meta\.env\.(?!DEV\b|PROD\b|MODE\b)|\bapi_?key\b|private_?key|"
                             r"\"(pre|post)?install\"\s*:|\"prepare\"\s*:",
    "code or an address made from text": r"\beval\(|new Function\(|innerHTML|__html|\b(spawn|execSync|execFile)\(|\.(exec|query|raw|unsafe)\(\s*`|"
                                         r"\bfetch\((?!\s*['\"`])|\bredirect\((?!\s*['\"`{)])",
}
COMMENT = re.compile(r"^\s*(//|/?\*)")
# A door the browser can knock on is delicate whoever wrote it: nobody else checks who is asking.
DOOR = re.compile(r"^\s*export\s+(?:async\s+function|const)\s+(GET|POST|PUT|PATCH|DELETE)\b|dangerouslySetInnerHTML|\bsql\.raw\(|"
                  r"\$queryRawUnsafe|child_process", re.M)
ACTION = re.compile(r"^\s*export\s+(?:async\s+function|const)\s+\w+", re.M)
SKIP = re.compile(r"(^|/)(__tests__|tests?|e2e|fixtures|docs|node_modules|dist)/|\.(test|spec)\.[a-z]+$|\.(md|mdx|png|jpe?g|svg|webp|ico|"
                  r"css|woff2?|snap)$|^(\.claude|\.agents|scripts)/|^\.github/git-flow/|(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|bun\.lockb?)$", re.I)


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


def text_at(root: Path, head: str, file: str) -> str:
    got = subprocess.run(["git", "-C", str(root), "show", f"{head}:{file}"], capture_output=True, text=True, errors="replace")
    return got.stdout if got.returncode == 0 else ""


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
                                if x[:1] in "+-" and x[:3] not in ("+++", "---") and not COMMENT.match(x[1:]))
            reasons += [name for name, rx in LINES.items() if name not in reasons and re.search(rx, changed, re.I)]
            if DOOR.search(changed) or (ACTION.search(changed) and "use server" in text_at(root, head, f)):
                reasons.append("something new the browser can call")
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


def gh(path: str, method: str = "GET", body: str | None = None):
    try:
        got = subprocess.run(["gh", "api", path, "-X", method, *(["-f", f"body={body}"] if body is not None else [])],
                             capture_output=True, text=True)
    except FileNotFoundError as e:
        raise CannotRun("gh is missing") from e
    if got.returncode:
        raise CannotRun(f"GitHub, {path}: {(got.stderr or got.stdout).strip()[:300]}")
    return json.loads(got.stdout or "null")


# The same words whether a hole was found or the review broke: on a public repository anyone reads them.
SAID = {"pending": "running, or waiting to run", "failure": "not passed yet: who opened the pull request has the details"}
MARK = re.compile(r"\A<!-- " + STATUS + r" (\{.*?\}) -->")


def records(repo: str, pr: str) -> list[tuple[int, dict]]:
    """(comment, what it says), oldest first. Anyone can comment on a public pull request: only who can write to the
    repository is believed, and a bot that repeats other people's text is not one of them."""
    out, page, may = [], 1, {}
    while True:
        got = gh(f"repos/{repo}/issues/{pr}/comments?per_page=100&page={page}")
        for c in got:
            m = MARK.match(c.get("body") or "")
            if not m:
                continue
            who = c["user"]["login"]
            if who not in may:
                may[who] = who == "github-actions[bot]" or c.get("author_association") == "OWNER" or (
                    c.get("author_association") in ("MEMBER", "COLLABORATOR")
                    and gh(f"repos/{repo}/collaborators/{who}/permission")["permission"] in ("admin", "write"))
            if may[who]:
                try:
                    out.append((c["id"], json.loads(m.group(1))))
                except ValueError:
                    pass
        if len(got) < 100:
            return out
        page += 1


def mark(repo: str | None, pr: str | None, sha: str, state: str, text: str = "") -> bool:
    """The outcome of that commit, in one comment of the pull request that is rewritten each time. A commit status would be
    the natural place, but an agent's token often may not write one. When it cannot be written it is said: silence would
    read as a review nobody ran."""
    if not repo:
        return True
    data = json.dumps({"sha": sha, "state": state}, sort_keys=True)
    sign = os.environ.get("COMMENT_FOOTER", "")   # some agents must sign what they post
    body = f"<!-- {STATUS} {data} -->\nSecurity review of {sha[:8]}: {text or SAID[state]}." + (f"\n\n{sign}" if sign else "")
    try:
        old = records(repo, pr)
        if old:
            gh(f"repos/{repo}/issues/comments/{old[-1][0]}", "PATCH", body)
        else:
            gh(f"repos/{repo}/issues/{pr}/comments", "POST", body)
        print(f"on GitHub: {STATUS} is {state} on {sha[:8]}")
        return True
    except CannotRun as e:
        print(f"NOT written on GitHub ({e}): the merge check will not see this review. Tell the user", file=sys.stderr)
        return False


def covered(repo: str, pr: str) -> tuple[bool, str]:
    sha = gh(f"repos/{repo}/pulls/{pr}")["head"]["sha"]
    last = next((r for _, r in reversed(records(repo, pr)) if r.get("sha") == sha), None)
    if last is None:
        return False, f"no security review on {sha[:8]}, the last commit: run `start` on it, also when an earlier commit had one"
    return last["state"] == "success", f"{last['state']} on {sha[:8]}"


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
          files: list[str] | None = None, because: str | None = None, repo: str | None = None) -> int:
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
    repo = None if night or files else repo   # only a pull request has a merge to hold
    if repo and not pr:
        raise CannotRun("--repo needs --pr: the outcome is written on the pull request")
    sha = git(root, "rev-parse", head).strip()
    if cfg["review"] == "off" or not (night or files or reasons):
        mark(repo, pr, sha, "success", "not needed for this change")
        print("switched off by the project" if cfg["review"] == "off" else "nothing delicate in this change")
        return NOTHING
    for d in ("packets", "replies"):
        (out / d).mkdir(parents=True, exist_ok=True, mode=0o700)
    for x in ("packets/verify.md", "replies/change.txt", "replies/verify.txt"):
        (out / x).unlink(missing_ok=True)
    got = node(skill() / "diff-review" / "build-packet.cjs", "--repo", str(root), "--base", base, "--head", head,
               "--out", str(out / "packets" / "change.md"), "--meta", str(out / "meta.json"), *(["--no-merge-base"] if files else []))
    if got.returncode == NOTHING:
        mark(repo, pr, sha, "success", "not needed for this change")
        print("only documents, tests or generated files: nothing to review")
        return NOTHING
    if got.returncode:
        raise CannotRun(f"build-packet: {(got.stderr or got.stdout).strip()[:500]}")
    kind = "night" if night else "files" if files else "change"
    state = {"kind": kind, "pr": pr, "base": git(root, "rev-parse", base).strip(), "head": sha, "repo": repo,
             "why": reasons, "started": time.time()}
    (out / "state.json").write_text(json.dumps(state), encoding="utf-8")
    print(f"start: {'night' if night else 'light'} security review of "
          f"{'what landed in the last 24 hours' if night else f'{len(files)} file(s), whole' if files else f'pull request {pr}' if pr else 'this change'}")
    for r, touched in reasons.items():
        print(f"why: {r}{' — ' if touched else ''}{', '.join(touched[:4])}{f' and {len(touched) - 4} more' if len(touched) > 4 else ''}")
    print(f"expected: {expected(kind)}")
    print(f"packet: {out / 'packets' / 'change.md'}")
    print(f"reply goes in: {out / 'replies' / 'change.txt'}")
    print(f"without sub-agents: {runner(root, out, '=== CHANGE DATA ===')}")
    mark(repo, pr, sha, "pending")
    if repo and not on_base(root, chosen):
        print(f"{CONFIG} is not on {chosen}: until it is, git-flow's `ready` does not notice a review that nobody ran. Propose adding it.")
    return 0


def on_base(root: Path, base: str) -> bool:
    return bool(text_at(root, base, CONFIG))


HARNESSES = ("claude", "codex", "opencode")
BY = re.compile(r"(light|standard|deep):[\w.-]+/[\w.:/@#+\[\]=-]+/[\w-]+(,tokens=\d+)?")   # as in bug-triage/scripts/triage.py


def served(root: Path) -> tuple[str, str, str]:
    """What this project uses for deep work (dev-flow/references/levels.md): its agent for second opinions, or the only one
    it has. Otherwise the names stay to be filled in, at the effort the measured times are for."""
    try:
        meta = json.loads((root / ".workflow" / "meta.json").read_text(encoding="utf-8"))
        got = meta["stack_config"]["work_levels"]
        fit = [x for x in got["agents"] if x in HARNESSES]
        agent = got.get("second_agent") if got.get("second_agent") in fit else fit[0] if len(fit) == 1 else None
        row = got["agents"][agent]["deep"]
        model, effort = str(row["model"]), str(row["effort"])
    except (OSError, ValueError, KeyError, TypeError):
        return f"<{'|'.join(HARNESSES)}>", "<model>", "medium"
    return agent, "<model>" if model == "inherit" else shlex.quote(model), "medium" if effort == "default" else shlex.quote(effort)


def runner(root: Path, out: Path, marker: str) -> str:
    harness, model, effort = served(root)
    return (f"node {skill() / 'delegate' / 'run-agents.cjs'} --harness {harness} --model {model} --effort {effort} "
            f"--packets {out / 'packets'} --replies {out / 'replies'} --repo {root.resolve()} --marker '{marker}' --yes")


def finish(root: Path, out: Path, by: str | None = None) -> int:
    out = out.resolve()
    if by and not BY.fullmatch(by):
        raise CannotRun(f"--by {by!r} is not level:agent/model/effort, e.g. deep:codex/<model>/medium, with `unknown` for what you "
                        "cannot tell (dev-flow/references/levels.md)")
    try:
        state = json.loads((out / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise CannotRun(f"no review was started in {out}") from e
    reply = out / "replies" / "change.txt"
    seconds = (reply.stat().st_mtime if reply.is_file() else time.time()) - state["started"]
    reply.parent.mkdir(parents=True, exist_ok=True)
    reply.touch()   # an empty answer makes the gate say that the review did not run
    verdict, check = out / "replies" / "verify.txt", out / "packets" / "verify.md"
    second = ["--verdicts", str(verdict)] if verdict.is_file() else ["--check-packet", str(check), "--packet", str(out / "packets" / "change.md")]
    got = node(skill() / "diff-review" / "gate.cjs", "--input", str(reply), "--meta", str(out / "meta.json"), "--repo", str(root),
               "--markdown", str(out / "report.md"), "--json", str(out / "result.json"), *second)
    code = {0: 0, 1: 1, 3: 1, 4: 4}.get(got.returncode, 2)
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
            f.write(json.dumps({"kind": state["kind"], "seconds": round(seconds), "exit": code, "head": state["head"][:8],
                                **({"by": by} if by else {})}) + "\n")
    print(f"result: {said}")
    print(f"took: {spoken(seconds)} ({round(seconds)} s)" + (f", by {by}" if by else ""))
    print(f"for a public pull request, only this: {line}" if code == 0 else
          "for a public pull request: nothing yet. Even \"it found something\" tells a stranger where to look")
    print(f"details, private: {out / 'report.md'}")
    try:
        found = json.loads((out / "result.json").read_text(encoding="utf-8")).get("findings", []) if code != 2 else []
    except (OSError, ValueError):
        found = []
    for key, f in keyed(found):
        print(f"  {f['severity']:<8} {key}  {f['file']}:{f['line']}  {f['title']}")
    if code == 1 and not verdict.is_file():
        print(f"a false alarm? Not for the author to say: a second agent answers {check}, its reply goes in {verdict}, then `finish` again\n"
              f"without sub-agents: {runner(root, out, '=== FINDINGS TO CHECK ===')}")
    mark(state.get("repo"), state.get("pr"), state["head"], "success" if code == 0 else "failure", "completed" if code == 0 else "")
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
    u = sub.add_parser("setup", help="write the project's choice, when there is none")
    p = sub.add_parser("pick")
    p.add_argument("--base", required=True)
    s = sub.add_parser("start")
    s.add_argument("--base")
    s.add_argument("--night", action="store_true", help="what landed in the last 24 hours, whatever it touches")
    s.add_argument("--files", nargs="+", help="read these whole, changed or not: paths from the repository's root")
    s.add_argument("--because", help="review it even if nothing in it looks delicate, and say this as the reason")
    s.add_argument("--pr", help="the pull request's number, for the announcement")
    s.add_argument("--repo", help="owner/name: with --pr, writes the outcome on the pull request, where `ready` reads it")
    f = sub.add_parser("finish")
    f.add_argument("--by", metavar="LEVEL:AGENT/MODEL/EFFORT", help="which level, agent, model and effort read it")
    y, c = sub.add_parser("accept"), sub.add_parser("check")
    for x in (y, c):
        x.add_argument("--repo", required=True)
        x.add_argument("--pr", required=True)
    y.add_argument("--user-said", required=True, help="their own words, for this pull request")
    for x in (p, s):
        x.add_argument("--head", default="HEAD")
    for x in (s, f):
        x.add_argument("--out", type=Path, required=True, help="a folder outside the repository")
    for x in (u, p, s, f):
        x.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        if a.cmd == "finish":
            return finish(a.root, a.out, a.by)
        if a.cmd == "start":
            return start(a.root, a.base, a.head, a.out, a.night, a.pr, a.files, a.because, a.repo)
        if a.cmd == "accept":
            sha = gh(f"repos/{a.repo}/pulls/{a.pr}")["head"]["sha"]
            if not mark(a.repo, a.pr, sha, "success", "accepted by the user"):
                return 2
            print(f"accepted on {sha[:8]}, by the user: \"{a.user_said}\". A new commit needs a new review")
            return 0
        if a.cmd == "check":
            fine, text = covered(a.repo, a.pr)
            print(text)
            return 0 if fine else 1
        if a.cmd == "setup":
            path = a.root / CONFIG
            if path.exists():
                print(f"{CONFIG} is there already: left as it is")
                return 0
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"review": "delicate"}, indent=2) + "\n", encoding="utf-8")
            print(f"{CONFIG} written. It counts once it is merged into the branch that pull requests go to")
            return 0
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
