#!/usr/bin/env python3
"""fix.py — what a bug fix must show before an agent may merge it, held by code.

    fix.py claim   N  --repo O/N                          take a bug from the agents' lane; prints its decision
    fix.py prove   --base origin/develop --tests T [T …] --run "pnpm vitest run T" [--pr P --repo O/N]
                                                          the test fails without the fix and passes with it
    fix.py review  P  --repo O/N --verdict ok|rules|no --text-file F      the second agent's reading of the diff
    fix.py gate    P  --repo O/N                          merge, or who has to act and why (reads only)
    fix.py merge   P  --repo O/N                          the gate, then the merge of exactly that commit
    fix.py drop    N  --repo O/N --text-file F [--ask "…"]   first time: another agent tries; then: the user
    fix.py setup   --checks lint [--checks e2e …] --user-said "…" [--max-logic 120] [--delicate GLOB …]

`setup` writes `.github/bug-fix.json`, the user's standing yes to merges without them. It is read from the base branch,
so a pull request cannot change the rule that judges it. Without that file nothing is merged. Only `gh api` and git are
used. Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage as tr  # noqa: E402  (vendored from bug-triage, lint_skills.py keeps the two equal)

Refused = tr.Refused
DOING, AGAIN = tr.DOING, "fix: second try"
CONFIG = ".github/bug-fix.json"
MARK = re.compile(r"\A<!-- bug-fix (\{.*?\}) -->")
TEST = re.compile(r"(^|/)(__tests__|tests?|e2e|spec|evals|\.maestro)/|[._-](test|spec|eval)\.\w+$|(^|/)test_[^/]+\.py$",
                  re.I)
# not logic: a mistake here is seen, not computed
PLAIN = re.compile(r"\.(css|scss|md|mdx|svg|png|jpe?g|webp|avif|ico|txt)$|(^|/)(messages|locales|i18n)/.+\.json$", re.I)
# the user reads these whatever the size: they change the rules that judge everyone
GUARDS = (".github/*", ".claude/*", ".husky/*", ".githooks/*", "CODEOWNERS", "*/CODEOWNERS")
# the second agent says whether the rules change (`rules`) or not (`ok`)
DELICATE = ("*auth*", "*login*", "*signin*", "*sign-in*", "*session*", "*permission*", "*role*", "*middleware*",
            "*proxy.ts", "*payment*", "*checkout*", "*billing*", "*invoice*", "*stripe*", "*price*", "*pricing*",
            "*migration*", "*schema*", "*drizzle/*", "*webhook*", "*package.json", "*lock*", "*.env*")
NO_ANSWER = ("cancelled", "timed_out", "stale", "startup_failure")
SKIPS = re.compile(r"\b(it|test|describe)\.(skip|only|todo|fixme)\b|\bx(it|describe)\("
                   r"|@pytest\.mark\.(skip|xfail)|unittest\.skip")


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


# --- the bug --------------------------------------------------------------------------------------------------
def claim(t: tr.Tracker, n: int) -> dict:
    row = next((x for x in tr.ready(t) if x["number"] == n), None)
    if not row:
        raise Refused(f"#{n} is not in the agents' lane: not triaged, waiting for a person, or already taken")
    t.add(n, [t.ensure(DOING, "1d76db")])
    return row


def drop(t: tr.Tracker, n: int, text: str, ask: str | None = None) -> str:
    i = t.issue(n)
    have = tr.names_of(i)
    if AGAIN not in have and not ask:
        t.say(n, {"kind": "dropped"}, text)
        t.add(n, [t.ensure(AGAIN, "c5def5")])
        t.drop(n, i, [DOING])
        return f"#{n} back in the agents' lane for one more agent"
    if not ask:
        raise Refused(f"two agents could not fix #{n}: pass --ask with the one question that would unblock it")
    if tr.EMAIL.search(ask):
        raise Refused("--ask holds an email address")
    mine = t.own_comment(n, kind="severity")
    if not mine:
        raise Refused(f"#{n} was never triaged")
    t.say(n, {**mine[1], "decide": ask}, f"{mine[0]['body'].split(chr(10), 1)[1]}\n\n{text}\n\n**?** {ask}")
    t.add(n, [t.ensure(tr.CONFIRM, "d93f0b")])
    t.drop(n, i, [DOING, AGAIN] + [t.priority_label(p) for p in tr.PRIORITY.values()])
    return f"#{n} waits for the user: {ask}"


# --- the proof ------------------------------------------------------------------------------------------------
def prove(base: str, tests: list, run: str) -> dict:
    """Run the tests on the fix, then on the same tree with everything but the tests put back as it was."""
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise Refused("commit first: the proof swaps files in place and puts back what is committed")
    fork = git("merge-base", base, "HEAD").strip()
    changed = [line.split("\t") for line in git("diff", "--no-renames", "--name-status", fork, "HEAD").splitlines()]
    missing = [x for x in tests if not any(p == x for _, p in changed)]
    if missing:
        raise Refused(f"not changed by this branch: {', '.join(missing)}. The proof is a test this fix adds or changes")
    source = [(s, p) for s, p in changed if p not in tests and not TEST.search(p)]
    if not source:
        raise Refused("the branch changes only tests: there is no fix to prove")

    def go() -> tuple[int, str]:
        r = subprocess.run(run, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           errors="replace")
        return r.returncode, r.stdout[-1500:]

    green, out = go()
    if green:
        raise Refused(f"the test does not pass with the fix (exit {green}):\n{out}")
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise Refused("the test run changes tracked files: the proof could not put them back safely")
    try:
        for status, path in source:
            if status == "A":
                Path(git("rev-parse", "--show-toplevel").strip(), path).unlink()
            else:
                git("-C", git("rev-parse", "--show-toplevel").strip(), "checkout", fork, "--", path)
        red, out = go()
    finally:
        git("reset", "--hard", "-q", "HEAD")
    if not red:
        raise Refused("the test passes without the fix too: it does not show this bug")
    return {"kind": "proof", "sha": git("rev-parse", "HEAD").strip(), "tests": tests, "red": red, "out": out}


# --- the pull request -----------------------------------------------------------------------------------------
class Pull:
    def __init__(self, t: tr.Tracker, n: int):
        self.t, self.n = t, n
        self.pr = t.api("GET", f"repos/{t.repo}/pulls/{n}")
        if self.pr["state"] != "open":
            raise Refused(f"pull request {n} is not open")
        self.sha, self.base = self.pr["head"]["sha"], self.pr["base"]["ref"]
        self.marks: list = []
        for c in t.comments(n):
            m = MARK.match(c["body"] or "")
            if m and (c.get("author_association") in tr.TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
                self.marks.append(json.loads(m.group(1)))

    def mark(self, kind: str) -> dict | None:
        """The last one of its kind, only if it speaks of the commit that would be merged."""
        got = [m for m in self.marks if m.get("kind") == kind]
        return got[-1] if got and got[-1].get("sha") == self.sha else None

    def say(self, state: dict, text: str) -> None:
        data = json.dumps(state, sort_keys=True).replace(">", "\\u003e")
        self.t.api("POST", f"repos/{self.t.repo}/issues/{self.n}/comments",
                   {"body": f"<!-- bug-fix {data} -->\n{text}"})

    def file(self, path: str) -> dict | None:
        """A JSON file as the base branch has it."""
        try:
            got = self.t.api("GET", f"repos/{self.t.repo}/contents/{path}?ref={self.base}")
        except RuntimeError as e:
            if "404" in str(e):
                return None
            raise
        return json.loads(base64.b64decode(got["content"]))

    def bugs(self) -> list:
        body = re.sub(r"<!--.*?-->", "", self.pr.get("body") or "", flags=re.S)
        return [int(x) for x in re.findall(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", body, re.I)]


def hit(path: str, globs) -> str | None:
    return next((g for g in globs if fnmatch.fnmatch(path.lower(), g.lower())), None)


def gate(t: tr.Tracker, n: int) -> tuple[str, list]:
    """('merge' | 'fix' | 'review' | 'user', reasons). `fix` and `review` are an agent's work, `user` is not."""
    p = Pull(t, n)
    cfg = p.file(CONFIG) or {}
    user, review, fix = [], [], []

    if p.pr["head"]["repo"] is None or p.pr["head"]["repo"]["full_name"].lower() != t.repo.lower():
        user.append("it comes from a fork")
    if not cfg.get("auto_merge"):
        user.append(f"no {CONFIG} on {p.base}: this project has not said yes to merges without the user")
    flow = p.file(".github/git-flow/config.json")
    if flow and p.base == flow.get("main", "main"):
        user.append(f"it goes to {p.base}: with git-flow that is a release, and a release is the user's")

    bugs = p.bugs()
    if len(bugs) != 1:
        fix.append("the description must close exactly one issue (`Closes #n`): one bug, one pull request")
    else:
        i = t.issue(bugs[0])
        mine = t.own_comment(bugs[0], kind="severity")
        if tr.CONFIRM in tr.names_of(i):
            user.append(f"#{bugs[0]} still waits for the user's answer")
        elif not mine:
            fix.append(f"#{bugs[0]} was never triaged (`bug-triage`)")

    logic, weak, delicate, changed = 0, [], [], t.pages(f"pulls/{n}/files")
    for f in changed:
        name, patch = f["filename"], f.get("patch") or ""
        added = [x[1:] for x in patch.splitlines() if x.startswith("+")]
        if hit(name, GUARDS):
            user.append(f"{name} is part of the rules that judge a pull request")
        if TEST.search(name):
            if f["status"] == "removed" or f["deletions"] > f["additions"] or any(SKIPS.search(x) for x in added):
                weak.append(name)
            continue
        old = f.get("previous_filename")
        g = hit(name, [*DELICATE, *cfg.get("delicate", [])]) or (old and hit(old, DELICATE))
        if g:
            delicate.append(name)
        if not PLAIN.search(name):
            logic += f["additions"] + f["deletions"]
    if weak:
        user.append(f"it removes, shortens or skips tests: {', '.join(weak)}")
    top = cfg.get("max_logic_lines", 120)
    if logic > top:
        user.append(f"{logic} lines of logic, over the {top} this project lets an agent merge")

    if logic and not p.mark("proof"):
        fix.append("no proof on this commit that the test fails without the fix: `fix.py prove … --pr`")
    seen = p.mark("review")
    if not seen:
        review.append("no second agent has read this commit"
                      + (f"; it must say whether the rules change in {', '.join(delicate)}" if delicate else ""))
    elif seen["verdict"] == "rules":
        user.append("the second agent says it changes a business rule")
    elif seen["verdict"] == "no":
        fix.append("the second agent refused it: read its comment")

    runs = {r["name"]: r for r in sorted(checks(t, p.sha), key=lambda r: r["id"])}
    for name in cfg.get("checks", []):
        if name not in runs:
            fix.append(f"the check {name!r} has not run on this commit")
    for name, r in sorted(runs.items()):
        if r["status"] != "completed":
            fix.append(f"{name} is still running")
        elif r["conclusion"] not in ("success", "neutral", "skipped") or (
                name in cfg.get("checks", []) and r["conclusion"] != "success"):
            # no runner, a timeout: it says nothing about the code, and changing the code would not help
            again = ", it gave no answer: re-run it, once" if r["conclusion"] in NO_ANSWER else ""
            fix.append(f"{name}: {r['conclusion']}{again}")
    state = t.api("GET", f"repos/{t.repo}/commits/{p.sha}/status")
    if state["statuses"] and state["state"] != "success":
        fix.append(f"commit status: {state['state']}")
    if p.pr.get("mergeable") is False:
        fix.append(f"it conflicts with {p.base}")
    if p.pr.get("draft"):
        fix.append("it is a draft")
    for verdict, why in (("fix", fix), ("review", review), ("user", user)):
        if why:
            return verdict, why + ([f"then the user: {x}" for x in user] if verdict != "user" else [])
    return "merge", [f"{logic} lines of logic, proved, read by a second agent, checks green"]


def checks(t: tr.Tracker, sha: str) -> list:
    out, page = [], 1
    while True:
        got = t.api("GET", f"repos/{t.repo}/commits/{sha}/check-runs?per_page=100&page={page}")["check_runs"]
        out += got
        if len(got) < 100:
            return out
        page += 1


def merge(t: tr.Tracker, n: int) -> str:
    verdict, why = gate(t, n)
    if verdict != "merge":
        raise Refused(f"not mergeable by an agent ({verdict}): " + "; ".join(why))
    p = Pull(t, n)
    method = "merge" if p.file(".github/git-flow/config.json") else (p.file(CONFIG) or {}).get("method", "squash")
    # `sha` makes GitHub refuse if anyone pushed after the gate read it
    got = t.api("PUT", f"repos/{t.repo}/pulls/{n}/merge", {"sha": p.sha, "merge_method": method})
    bug = p.bugs()[0]
    i = t.api("GET", f"repos/{t.repo}/issues/{bug}")
    t.drop(bug, i, [DOING, AGAIN])
    return f"pull request {n} merged into {p.base} as {got['sha'][:9]}; now watch the checks on {p.base}"


def setup(root: Path, checks_: list, words: str, max_logic: int, delicate: list, method: str) -> str:
    path = root / CONFIG
    if path.exists():
        raise Refused(f"{CONFIG} exists: change it in a pull request the user merges")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"auto_merge": True, "user_said": words, "checks": checks_, "max_logic_lines": max_logic,
                                "delicate": delicate, "method": method}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return f"{CONFIG} written. It counts once the user has merged it into the base branch"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = {}
    for name in ("claim", "drop", "review", "gate", "merge"):
        c[name] = sub.add_parser(name)
        c[name].add_argument("number", type=int)
        c[name].add_argument("--repo", required=True)
    c["drop"].add_argument("--text-file", required=True)
    c["drop"].add_argument("--ask", metavar="QUESTION")
    c["review"].add_argument("--verdict", required=True, choices=("ok", "rules", "no"))
    c["review"].add_argument("--text-file", required=True)
    s = sub.add_parser("prove")
    s.add_argument("--base", required=True)
    s.add_argument("--tests", nargs="+", required=True)
    s.add_argument("--run", required=True)
    s.add_argument("--pr", type=int)
    s.add_argument("--repo")
    s = sub.add_parser("setup")
    s.add_argument("--checks", action="append", required=True, help="a CI job that must be green, as GitHub shows it")
    s.add_argument("--user-said", required=True)
    s.add_argument("--max-logic", type=int, default=120)
    s.add_argument("--delicate", action="append", default=[], metavar="GLOB")
    s.add_argument("--method", choices=("squash", "merge", "rebase"), default="squash")
    for p in (*c.values(), *[sub.choices[x] for x in ("prove", "setup")]):
        p.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        meta = a.root / ".workflow" / "meta.json"
        t = tr.Tracker(getattr(a, "repo", None) or "", json.loads(meta.read_text("utf-8")) if meta.exists() else {})
        if a.cmd == "claim":
            print(json.dumps(claim(t, a.number), ensure_ascii=False, indent=1))
        elif a.cmd == "drop":
            print(drop(t, a.number, tr.text_of(a.text_file), a.ask))
        elif a.cmd == "prove":
            if a.pr and not a.repo:
                raise Refused("--pr needs --repo")
            os.chdir(a.root)
            got = prove(a.base, a.tests, a.run)
            print(f"proved on {got['sha'][:9]}. Without the fix (exit {got['red']}) the test said:\n{got.pop('out')}\n"
                  "Read it: it must fail for the bug, not for an import or a missing file.")
            if a.pr:
                pull = Pull(t, a.pr)
                if pull.sha != got["sha"]:
                    raise Refused(f"pull request {a.pr} is at {pull.sha[:9]}: push this commit first")
                pull.say(got, f"`{a.run}`: ✗ → ✓ ({', '.join(a.tests)})")
        elif a.cmd == "review":
            pull = Pull(t, a.number)
            pull.say({"kind": "review", "sha": pull.sha, "verdict": a.verdict},
                     f"**{a.verdict}**\n\n{tr.text_of(a.text_file)}")
            print(f"recorded on {pull.sha[:9]}")
        elif a.cmd == "gate":
            verdict, why = gate(t, a.number)
            print(verdict + "\n" + "\n".join(f"- {x}" for x in why))
        elif a.cmd == "merge":
            print(merge(t, a.number))
        else:
            print(setup(a.root, a.checks, tr.said(a.user_said), a.max_logic, a.delicate, a.method))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
