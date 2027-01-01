#!/usr/bin/env python3
"""fix.py — what a bug fix must show before an agent may merge it, held by code.

    fix.py claim   N  --repo O/N [--files F [F …]]        take a bug from the agents' lane; prints its decision. Refused: no place, or F is taken
    fix.py answer  N  --repo O/N                          what the user decided for this bug, and nothing of what the triage thinks
    fix.py turn    N  --repo O/N [--files F [F …]]        between two steps: go on, or exit 3 and why to stop. F: what the fix changes
    fix.py pause   N  --repo O/N --branch B --text-file F  make room: the branch stays, the bug goes back to the lane
    fix.py prove   --base origin/develop --tests T [T …] --run "pnpm vitest run T" --shows "<the wrong value>" [--pr P --repo O/N]
                                                          the test fails without the fix, for the bug, and passes with it
    fix.py prove   … --break a.patch b.patch               no code to take out (only a test, only a rule): break it on purpose
    fix.py review  P  --repo O/N --sha C --verdict ok|rules|no --text-file F   the second agent's reading of commit C
                          [--screens "1440, 768, 390, 320 px; text at 200%"]   where the page was tried, when the change alters how it looks
    fix.py gate    P  --repo O/N                          merge, or who has to act and why (reads only; exit 0 only for merge, and for door)
    fix.py merge   P  --repo O/N                          the gate, then the merge of exactly that commit. Where the door merges
                                                          (.github/door.json, "mode": "on"): takes it out of draft, and the door goes on
    fix.py drop    N  --repo O/N --text-file F [--ask "…"]   first time: another agent tries; then: the user

A security hole (`sec:12`) is fixed in private and shown to nobody before the user's yes:
    fix.py claim sec:12 · prove --base … --private sec:12 · review sec:12 --sha C --verdict ok   before any push, marks on the private issue
    fix.py publish sec:12 --repo O/N --user-said "…"       the yes: now push, and open a pull request that does not say why
    fix.py gate|merge P --private sec:12                   the same gate, with the bug and its marks read in private

With nobody there, the agent that fixes has no token, and a script publishes what it leaves (references/unattended.md):
    fix.py next    --repo O/N --out DIR [--limit 3] [--urgent]   claims, and writes one packet for each bug: DIR/<n>.fix.md
    fix.py propose --repo O/N --out DIR --bug N --base B --branch R --from FOLDER    FOLDER/fix.patch and fix.json: a pull request, or the user. Never a merge

The user counts as away unless you say `--user-here` (claim, gate, merge): then only small fixes far from data, access and payments are merged, and a
report that somebody outside wrote on is not started. Say it only when they are in this conversation now (references/unattended.md, "With the user away").

    fix.py setup   --checks lint [--checks e2e …] --user-said "…" [--max-logic 120] [--delicate GLOB …] [--at-once 3]

`setup` writes `.github/bug-fix.json`, the user's standing yes to merges without them. It is read from the base branch,
so a pull request cannot change the rule that judges it. Without that file nothing is merged. The pull request is always
on GitHub; the bug is where `meta.json#tracker.provider` says (GitHub, Jira, Linear), and N is 12 or ABC-12. Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import fnmatch
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage as tr  # noqa: E402  (vendored from bug-triage, lint_skills.py keeps the two equal)
import guard  # noqa: E402  (vendored from bug-triage too)
import outcome  # noqa: E402
import turns  # noqa: E402

Refused = tr.Refused
DOING, AGAIN = tr.DOING, tr.AGAIN
SECURITY = "security-review"   # what `app-security` writes on the pull request, for the commit it reviewed or judged not to need it
CONFIG = ".github/bug-fix.json"
# git-flow's own, for a config.json that does not name them (test_fix.py holds the two equal)
TOPICS = ("feature/", "fix/", "chore/", "docs/", "refactor/", "perf/", "test/", "ci/", "build/", "revert/", "dependabot/", "renovate/")
DOOR = ".github/door.json"     # git-flow's door: where it is on, it is the only one that merges into the integration branch
MARK = re.compile(r"\A<!-- bug-fix (\{.*?\}) -->")
TEST = re.compile(r"(^|/)(__tests__|tests?|e2e|spec|evals|\.maestro)/|[._-](test|spec|eval)\.\w+$|(^|/)test_[^/]+\.py$"
                  r"|(^|/)__snapshots__/|\.snap$", re.I)
# not logic: a mistake here is seen, not computed
PLAIN = re.compile(r"\.(css|scss|md|mdx|svg|png|jpe?g|gif|webp|avif|ico|pdf|mp[34]|webm|woff2?|ttf|otf)$|^(?!.*(?:requirements|constraints)).*\.txt$|(^|/)(messages|locales|i18n)/.+\.json$", re.I)
# the user reads these whatever the size: they change the rules that judge everyone, or which work counts as decided (`issue_map`)
GUARDS = (".workflow/meta.json", ".github/*", ".claude/*", ".husky/*", ".githooks/*", "CODEOWNERS", "*/CODEOWNERS")
# the second agent says whether the rules change (`rules`) or not (`ok`)
DELICATE = ("*auth*", "*login*", "*signin*", "*sign-in*", "*session*", "*permission*", "*role*", "*middleware*",
            "*proxy.ts", "*payment*", "*checkout*", "*billing*", "*invoice*", "*stripe*", "*price*", "*pricing*",
            "*migration*", "*schema*", "*drizzle/*", "*webhook*", "*package.json", "*requirements*.txt", "*constraints*.txt", "*lock*", "*.env*")
TELLS = re.compile(r"\bsec:\d+|security-reports|\bsecurity|\bsicurezza|vulnerab|exploit|\bCVE-|\bGHSA-|\bXSS\b|\bCSRF\b"
                   r"|injection|\bfalla\b|\bleak", re.I)
# the test never ran: whatever it says, it is not the bug
NEVER_RAN = re.compile(r"\berror TS\d+|Failed to compile|Cannot find (?:module|package)|Module not found|Failed to resolve import"
                       r"|ModuleNotFoundError|ImportError|SyntaxError(?!.*(?:JSON|regular expression|BigInt|selector))|No test files? found|no tests ran", re.I)
# the line that names the test that failed: its title is there whatever went wrong
TITLE = re.compile(r"\s*(?:FAIL(?:ED)?\b|[×✕✗✘●]|\d+\)|ERROR:|_{3,} .* _{3,}|(?:\[[^\]]+\] › )?\S+:\d+:\d+ › )")
# a runner prints the lines of the test around the failure: `  4| expect(…)`, `> 12 | …`
FRAME = re.compile(r"\s*[>❯]?\s*\d+\s*[|│]")
# another program has the port: the test met that one, or nobody
PORT_TAKEN = re.compile(r"EADDRINUSE|address already in use|(?:https?://\S+|\bport \d{2,5}) is (?:already )?(?:used|in use|taken|occupied)\b", re.I)
BUILT = (".next", ".output", ".svelte-kit", "dist", "build", "out")
# what a person sees and a unit test does not
STYLES = re.compile(r"\.(css|scss|sass|less|pcss)$", re.I)
PAGES = re.compile(r"\.([jt]sx|vue|svelte|astro|html)$", re.I)
LOOKS = re.compile(r"\bclass(Name)?\s*=|\bstyle\s*=|<style\b|\b(cn|clsx|cva|twMerge|tv)\(", re.I)
VARIANTS = re.compile(r"\b(cva|tv)\(|(^|/)tailwind\.config\.", re.I)   # looks kept in a file that is no page
# a line inside a long list of classes: `"flex gap-2",`
CLASSES = re.compile(r"""["'`][^"'`]*(?<![\w-])(?:inline-flex|line-clamp-\d|sr-only|(?:[mp][trblxy]?|gap|[wh]|min-[wh]|max-[wh]|text|bg|border|rounded|shadow|font|leading|"""
                     r"""inset|z|space-[xy]|grid-cols|col-span|items|justify|overflow)-[\w\[./%-]+)(?![\w-])[^"'`]*["'`]""")
RULE = re.compile(r"[+-]\s*[a-z-]+\s*:\s*[^'\"`,({]+;\s*$")   # a line of CSS in a page: `  width: 9px;`
LITERAL = re.compile(r"""\b(?:class(?:Name)?|style)\s*=\s*("[^"]*"|'[^']*'|\{)""", re.I)
COLOR = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
NO_ANSWER = ("cancelled", "timed_out", "stale", "startup_failure")
SKIPS = re.compile(r"\b(it|test|describe)\.(skip|only|todo|fixme)\b|\bx(it|describe)\("
                   r"|@pytest\.mark\.(skip|xfail)|unittest\.skip")


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, start_new_session=True)   # a time limit's signal is for us, not for it
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def moved(b: tr.Tracker, n, step: str) -> str:
    """The issue follows the work. When it cannot, the work is still done: say what is left, never fail for it."""
    try:
        b.move(n, step)
    except (Refused, RuntimeError) as e:
        return f". {tr.ref(n)} has to be moved to {step.replace('_', ' ')} by hand: {e}"
    return ""


# --- the bug --------------------------------------------------------------------------------------------------
def claim(t: tr.Tracker, n: int, boards: list | None = None, root: Path = Path("."), files: list = (), *, by: str | None = None,
          away: bool = False) -> dict:
    """`files`: the ones the fix will surely change, when they are known already: a clash is found before the bug is taken. `away`: the user
    is not there."""
    row = next((x for x in tr.ready(t) if x["number"] == n), None)
    if not row:
        raise Refused(f"{tr.ref(n)} is not in the agents' lane: not triaged, waiting for a person, or already taken")
    if row["kind"] == "security" and row["where"] != "unreleased" and not tr.is_private(n) and tr.code_is_public(t):
        raise Refused(f"{tr.ref(n)} is a hole users have, and the code is public now: its branch would show it. Tell the user, and "
                      "move it first (bug-triage/references/security.md)")
    guard.fresh(t, n, away)   # the text the triage read, not one written later
    if away:
        guard.alone(t, n)
    made = turns.room(row, boards or [t], root, set(files))
    row["files"] = sorted({*(row.get("files") or []), *files})
    turns.take(t, n, row.get("files") or [], by)
    t.add(n, [t.ensure(DOING, "1d76db")])
    t.drop(n, t.any_issue(n), [tr.PAUSED])
    note = "; ".join(x for x in (made, moved(t, n, "in_progress")[2:]) if x)
    return {**row, "note": note} if note else row


def boards_of(t: tr.Tracker, meta: dict) -> list:
    """Everywhere a fix can be going on: a private one takes a place too."""
    try:
        other = tr.tracker(t.code, meta) if isinstance(t, tr.Vault) else tr.vault_of(t)
    except (Refused, RuntimeError):
        other = None
    return [x for x in (t, other) if x]


def written(root: Path, named: bool) -> str:
    """What this checkout holds that a pause without a branch would lose sight of; empty when there is nothing. Any file counts, not only
    the ones the fix named: the test is written before they are. `named`: the fix did name some, so there may be work somewhere else."""
    def ask(*args: str) -> str:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
        return r.stdout.strip() if not r.returncode else ""
    branch, flow = ask("branch", "--show-current"), tr.flow_of(root) or {}
    shared = {"main", "master", *flow.values(), ask("rev-parse", "--abbrev-ref", "origin/HEAD").replace("origin/", "", 1)}
    if not branch or branch in shared:
        return (f"{root.resolve()} is on {branch or 'no branch'}, which is not the branch of a fix: run it from there, --root <the fix's checkout>. "
                "No branch yet: make it (`git switch -c fix/N-slug`), then pause") if named else ""
    if ask("rev-parse", "--verify", f"origin/{branch}"):
        return f"{branch} is on GitHub already: name it"
    bases = [f"refs/remotes/origin/{x}" for x in sorted(shared) if x and ask("rev-parse", "--verify", f"refs/remotes/origin/{x}")]
    found = ask("status", "--porcelain") or ask("log", "--oneline", "HEAD", "--not", *(bases or ["--remotes"]), "--remotes=origin/release/*") or "\n".join(
        x for x in ask("stash", "list").splitlines() if f" {branch}: " in x)
    return f"{branch} holds work ({'; '.join(found.splitlines()[:3])}): commit, push and name it, or the work is lost" if found else ""


def answer(t: tr.Tracker, n) -> str:
    """The user's rules for this bug, from our own record: not the cause the triage has in mind, not what a stranger wrote as if it were an answer."""
    i, mine = t.any_issue(n), t.own_comment(n, kind="severity")
    if not mine:
        return f"{tr.ref(n)} was never triaged"
    state, waits = mine[1], tr.CONFIRM in tr.names_of(i)
    asked, told = state.get("decide"), state.get("answers")
    if told is None:   # written before each question was kept with its answer
        told = [{"asked": None if waits else asked, "said": state["answer"]}] if state.get("answer") else []
    got = []
    for x in told:
        got += [f"asked: {x['asked']}"] if x["asked"] else []
        got.append(f"the user said, and it is a rule: {x['said']}" if x["said"] else "the user took what was proposed, without words of their own")
    if asked and (waits or not told):
        got += [f"asked: {asked}", "no answer yet" if waits else "the user took what was proposed, without words of their own"]
    return "\n".join(got) or f"no answer recorded on {tr.ref(n)}: if you were told of one, ask whoever started you to record it"


def drop(t: tr.Tracker, n: int, text: str, ask: str | None = None) -> str:
    i = t.issue(n)
    have = tr.names_of(i)
    if AGAIN not in have and not ask:
        t.say(n, {"kind": "dropped"}, text)
        t.add(n, [t.ensure(AGAIN, "c5def5")])
        t.drop(n, i, [DOING, tr.PAUSED])
        return f"{tr.ref(n)} back in the agents' lane for one more agent" + moved(t, n, "todo")
    if not ask:
        raise Refused(f"two agents could not fix {tr.ref(n)}: pass --ask with the one question that would unblock it")
    if tr.EMAIL.search(ask):
        raise Refused("--ask holds an email address")
    mine = t.own_comment(n, kind="severity")
    if not mine:
        raise Refused(f"{tr.ref(n)} was never triaged")
    t.say(n, {**mine[1], "decide": ask}, f"{mine[0]['body'].split(chr(10), 1)[1]}\n\n{text}\n\n**?** {ask}")
    t.add(n, [t.ensure(tr.CONFIRM, "d93f0b")])
    t.drop(n, i, [DOING, AGAIN, tr.PAUSED] + [t.priority_label(p) for p in tr.PRIORITY.values()])
    return f"{tr.ref(n)} waits for the user: {ask}" + moved(t, n, "todo")


# --- the proof ------------------------------------------------------------------------------------------------
def marked(mark: str) -> list:
    """The programs that carry our mark in their environment, also those that left the group. Never anybody else's. One that threw its environment
    away is not found."""
    if Path("/proc/self/environ").exists():
        out = []
        for x in Path("/proc").iterdir():
            try:
                if x.name.isdigit() and mark.encode() in (x / "environ").read_bytes():
                    out.append(int(x.name))
            except OSError:
                continue
        return out
    try:   # macOS
        got = subprocess.run(["ps", "-Eww", "-axo", "pid=,command="], capture_output=True, text=True, errors="replace").stdout
    except OSError:
        return []
    return [int(x.split()[0]) for x in got.splitlines() if mark in x and x.split()[0].isdigit()]


def close_all(p: subprocess.Popen, mark: str) -> None:
    """Whatever the command left running: a server that stays keeps the port, and the next test talks to the old code."""
    def tell(sig) -> None:
        if hasattr(os, "killpg"):
            with contextlib.suppress(OSError):
                os.killpg(p.pid, sig)
        for pid in marked(mark):
            with contextlib.suppress(OSError):
                os.kill(pid, sig)
    tell(signal.SIGTERM)   # nothing interrupts what follows: a signal of ours only leaves a note (`stoppable`)
    end = time.monotonic() + 3
    while time.monotonic() < end and marked(mark):
        time.sleep(0.05)
    tell(getattr(signal, "SIGKILL", signal.SIGTERM))
    if p.poll() is None:
        p.kill()
    p.wait()


def run_and_close(run: str) -> tuple[int, str]:
    """The command, and then the end of everything it started, also when we are stopped half way."""
    mark = f"BUG_FIX_RUN={secrets.token_hex(12)}"
    name, _, value = mark.partition("=")
    # two versions of a file in one second: Python would run the first again. The output goes to a file: a server left alive would keep a pipe open
    with tempfile.TemporaryDirectory() as fresh, tempfile.TemporaryFile() as out:
        p = subprocess.Popen(run, shell=True, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                             env={**os.environ, "PYTHONPYCACHEPREFIX": fresh, name: value})
        code = None
        while code is None and not STOPPED:
            with contextlib.suppress(subprocess.TimeoutExpired):
                code = p.wait(0.1)
        close_all(p, mark)
        if STOPPED:
            raise SystemExit(128 + STOPPED[0])
        out.seek(0)
        return code, COLOR.sub("", out.read().decode("utf-8", "replace").replace("\r\n", "\n"))


STOPPED: list = []   # the signal that asked us to stop


@contextlib.contextmanager
def stoppable():
    """A time limit sends SIGTERM, and Python would end without putting the code back. The signal only leaves a note, read while a command runs:
    whatever changes the tree reaches its end."""
    kept = {}
    STOPPED.clear()
    try:
        for x in (signal.SIGTERM, signal.SIGINT, getattr(signal, "SIGHUP", None)):
            if x is not None:
                kept[x] = signal.signal(x, lambda num, _: STOPPED.append(num))
    except ValueError:   # not the main thread
        pass
    try:
        yield
    finally:
        for x, was in kept.items():
            signal.signal(x, was)
    if STOPPED:
        raise SystemExit(128 + STOPPED[0])


def tree(*args: str) -> None:
    """git, when it changes the files: in a group of its own, or the signal that stops us would stop it half way."""
    r = subprocess.run(["git", *args], capture_output=True, text=True, start_new_session=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")


def port_taken(out: str) -> str:
    """Empty, or what to do: the test never met this code."""
    at = next((x for x in out.splitlines() if PORT_TAKEN.search(x) and not re.search(r"trying another|using available|instead", x, re.I)), None)
    if not at:
        return ""
    port = re.search(r"(?<=:)\d{2,5}\b|(?<=port )\d{2,5}\b", at, re.I)
    return (f"{'port ' + port.group(0) if port else 'its port'} is taken by another program, so this says nothing about the bug. Another agent's tests may be "
            "using it: give --run a port of its own (the project's variable, `E2E_PORT=3211 …`), or wait until it is free. Never close a program you did not start\n"
            f"{public([at.strip()])}")


def newer(path: Path, since: float) -> bool:
    try:
        return path.lstat().st_mtime >= since
    except OSError:   # gone meanwhile
        return False


def old_builds(top: str, since: float) -> list:
    """The folders that a build made again while the fix was out: what they hold is the old code."""
    out = []
    for x in git("-C", top, "status", "--porcelain", "--ignored").splitlines():
        path = Path(top, x[3:].strip().strip('"'))
        if x.startswith("!!") and path.name in BUILT and path.is_dir():
            if any(newer(Path(d, y), since) for d, _, names in os.walk(path) for y in names):
                out.append(x[3:].strip().strip('"'))
    return out


def prove(base: str, tests: list, run: str | list, shows: list, breaks: list = (), times: int = 1) -> dict:
    with stoppable():
        return proved(base, tests, run, shows, breaks, times)


def proved(base: str, tests: list, run: str | list, shows: list, breaks: list, times: int) -> dict:
    """Run the tests on the fix, then on the same tree with everything but the tests put back as it was. The failure must say
    one of `shows`, and the green run must not: a red for another reason proves nothing.
    `breaks` are patches, for a branch with no code to take out: each one breaks the behaviour, and the test must see it.
    `run` may be several commands (a unit test and one in the browser): each has to pass with the fix and fail without it."""
    runs = [run] if isinstance(run, str) else list(run)
    if len(set(runs)) < len(runs):
        raise Refused("the same --run twice")
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise Refused("commit first: the proof swaps files in place and puts back what is committed")
    if not any(x.strip() for x in shows) or not all(x.strip() for x in shows):
        raise Refused("--shows is what the failure says when it is the bug: the wrong value, the missing text")
    fork = git("merge-base", base, "HEAD").strip()
    top = git("rev-parse", "--show-toplevel").strip()
    changed = [line.split("\t") for line in git("diff", "--no-renames", "--name-status", fork, "HEAD").splitlines()]
    # a test that was already red before the fix proves it as it is: it still has to fail on the old code, below
    was_there = [x for x in tests if TEST.search(x) and not breaks and Path(top, x).is_file()]
    missing = [x for x in tests if x not in was_there and not any(p == x for _, p in changed)]
    if missing:
        raise Refused(f"not changed by this branch: {', '.join(missing)}. The proof is a test this fix adds or changes, or one "
                      "that was already red")
    source = [(s, p) for s, p in changed if p not in tests and not TEST.search(p)]
    logic = [p for _, p in source if not PLAIN.search(p)]
    lines_of = {x.strip().strip("\"'") for p in {*tests, *(p for _, p in changed if TEST.search(p))} if Path(top, p).is_file()
                for x in Path(top, p).read_text(encoding="utf-8", errors="replace").splitlines()}
    if breaks and logic:
        raise Refused(f"there is a fix to take out ({', '.join(logic)}): prove it without --break")
    if not breaks and not source:
        raise Refused("the branch changes only tests: there is no fix to take out. Break the behaviour on purpose, --break a.patch b.patch")
    if breaks and len(breaks) < 2:
        raise Refused("one break is not enough: a test can see one and miss the next. Give two, that break it in different ways")
    patches = [Path(x).resolve() for x in breaks]
    for x in patches:
        judged = [line.split("\t")[-1] for line in git("-C", top, "apply", "--numstat", str(x)).splitlines()]
        if not judged or any(TEST.search(p) for p in judged):
            raise Refused(f"{x.name} must change the app, and no test: a break is a fault in the code that the test checks, and shows that the test still "
                          "sees it. Of a test that was slow or unstable, the green runs show that it no longer is: a short limit in --run, and --times")
        if re.search(r"^ (create|rename|copy) ", git("-C", top, "apply", "--summary", str(x)), re.M):
            raise Refused(f"{x.name} adds or moves a file, which would stay behind: change the ones there are")
    if len({x.read_text(encoding="utf-8") for x in patches}) < len(patches):
        raise Refused("the same break twice")

    def red(what: str) -> tuple[int, str]:
        got = [red_one(x, f"{what} ({x})" if len(runs) > 1 else what) for x in runs]
        return got[0][0], "\n\n".join(f"$ {public([x])}\n{out}" if len(runs) > 1 else out for x, (_, out) in zip(runs, got))

    def red_one(run: str, what: str) -> tuple[int, str]:
        code, out = run_and_close(run)
        if not code:
            raise Refused(f"the test passes {what} too: it does not show this bug" + ("" if breaks else
                          ". If the branch has no code to take out, --break a.patch b.patch"))
        # what the runner copies from the test (its title, its source) is there whatever went wrong. A failed build prints it too
        lines = [x for x in out.splitlines() if not TITLE.match(x) and not FRAME.match(x)
                 and re.sub(r"^\s*[>❯]?\s*", "", x).strip().strip("\"'") not in lines_of | {""}]
        said = None if re.search(r"error TS\d+|Failed to compile", out) else next((x for x in shows if x in "\n".join(lines)), None)
        if not said and (taken := port_taken(out)):
            raise Refused(f"it fails {what}, and {taken}")
        if not said:
            why = ("it never got to the test. Leave types and build out of --run; if the fix changes a signature, run the test alone"
                   if NEVER_RAN.search(out) else "this is another failure, or --shows is the title or a line of the test and not what it says. Lines that begin "
                   "with ✗ or FAIL count as titles")
            raise Refused(f"it fails {what}, but does not say {' or '.join(map(repr, shows))}: {why}\n{out[-1500:]}")
        at = next((x for x in lines if said in x), said)
        if NEVER_RAN.search(at):
            raise Refused(f"{at.strip()[:200]!r} says that the test never ran: --shows is the wrong value")
        return code, excerpt(out, at)

    for n, run in ((n, x) for n in range(1, times + 1) for x in runs):
        green, out = run_and_close(run)
        if green and (taken := port_taken(out)):
            raise Refused(f"the test did not run with the fix: {taken}")
        if green:
            again = f", {n - 1} times yes and then no: it is not stable" if n > 1 else ""
            raise Refused(f"the test does not pass with the fix{f' ({run})' if len(runs) > 1 else ''} (exit {green}{again}):\n{out[-1500:]}")
        if said := next((x for x in shows if x in out), None):
            raise Refused(f"{said!r} is there when the test passes too: --shows is what only the failure says")
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise Refused("the test run changes tracked files: the proof could not put them back safely")
    outs, since = [], time.time() - 1
    try:
        if breaks:
            for x in patches:
                tree("-C", top, "apply", str(x))
                code, out = red(f"with {x.name}")
                outs.append(f"{x.name}\n{changes(x.read_text(encoding='utf-8'))}\n\n{out}")
                tree("reset", "--hard", "-q", "HEAD")
        else:
            for status, path in source:
                if STOPPED:   # a limit may kill for good soon after it asked
                    raise SystemExit(128 + STOPPED[0])
                if status == "A":
                    Path(top, path).unlink()
                else:
                    tree("-C", top, "checkout", fork, "--", path)
            code, out = red("without the fix")
            outs.append(out)
    finally:
        tree("reset", "--hard", "-q", "HEAD")
    got = {"kind": "proof", "sha": git("rev-parse", "HEAD").strip(), "tests": tests, "red": code, "out": "\n\n".join(outs)}
    if old := old_builds(top, since):
        got["old_build"] = old
    return {**got, **({"breaks": len(breaks)} if breaks else {}), **({"times": times} if times > 1 else {})}


def fresh_base(base: str, theirs: str) -> None:
    """An old base takes out the fixes of others too, and their red would pass for this one's."""
    if subprocess.run(["git", "cat-file", "-e", theirs + "^{commit}"], capture_output=True).returncode:
        raise Refused("the base of the pull request moved: `git fetch` first")
    mine, real = (git("merge-base", x, "HEAD").strip() for x in (base, theirs))
    if git("merge-base", mine, real).strip() != real:
        raise Refused(f"{base} is not where this branch starts from, or an older one: `git fetch`, and pass --base origin/<base>")


def public(lines: list) -> str:
    """Fit for a comment anyone may read."""
    return tr.EMAIL.sub("<email>", "\n".join(x[:300] for x in lines).replace("```", "` ` `"))


def changes(patch: str) -> str:
    """What a break does: the second agent judges it, so it has to see it."""
    got = [x for x in patch.splitlines() if x.startswith(("+", "-"))]
    return public(got[:40] + ([f"… {len(got) - 40} more"] if len(got) > 40 else []))


def excerpt(out: str, said: str) -> str:
    """The lines around the failure."""
    lines = out.splitlines()
    at = next((i for i, x in enumerate(lines) if x == said), len(lines) - 1)   # the end, if it runs over two lines
    return public(lines[max(at - 4, 0):at + 11])


def proof_text(run: str | list, got: dict, out: str) -> str:
    """What the second agent reads: the failure itself, not only that there was one."""
    how = f"{got['breaks']} breaks on purpose: ✗ each time" if got.get("breaks") else "✗ → ✓"
    run = " · ".join(f"`{x}`" for x in ([run] if isinstance(run, str) else run))
    return f"{run}: {how} ({', '.join(got['tests'])})" + (f" · ✓ × {got['times']}" if got.get("times") else "") + f"\n\n```\n{out}\n```"


# --- the pull request -----------------------------------------------------------------------------------------
def marks_in(comments: list) -> list:
    return [json.loads(m.group(1)) for c in comments if (m := MARK.match(c["body"] or ""))
            and (c.get("author_association") in tr.TRUSTED or (c.get("user") or {}).get("type") == "Bot")]


def note(b: tr.Tracker, n: str, state: dict, text: str) -> None:
    """A mark about a private bug, on the private issue: the pull request is public."""
    b.issue(n)   # this project's, and still open
    b.comment(n, f"<!-- bug-fix {json.dumps(state, sort_keys=True).replace('>', chr(92) + 'u003e')} -->\n{text}")


def publish(b: tr.Tracker, n: str, words: str) -> str:
    """The user's yes to let a security fix out. Only for one that is proved and read, on the same commit."""
    i, marks = b.issue(n), marks_in(b.comments(n))
    proof = next((m for m in reversed(marks) if m["kind"] == "proof"), None)
    seen = next((m for m in reversed(marks) if m["kind"] == "review"), None)
    if not proof or not seen or proof["sha"] != seen["sha"] or seen["verdict"] == "no":
        raise Refused(f"{n} has no fix that is proved and read by a second agent on the same commit: ask when it does")
    note(b, n, {"kind": "publish", "sha": seen["sha"]}, f"**→** {words}")
    b.drop(n, i, [tr.PUBLISH])
    return (f"{n}: {seen['sha'][:9]} may go out. Push it, open the pull request without saying that it is a security fix, and "
            f"merge it as soon as `fix.py gate <P> --private {n}` says so: until the version is out, the change can be read")


class Pull:
    def __init__(self, t: tr.Tracker, n: int, private: tuple | None = None):
        self.t, self.n = t, n
        self.pr = t.api("GET", f"repos/{t.repo}/pulls/{n}")
        if self.pr["state"] != "open":
            raise Refused(f"pull request {n} is not open")
        self.sha, self.base = self.pr["head"]["sha"], self.pr["base"]["ref"]
        self.private = private   # (where, which bug), when the bug is not to be named in public
        self.comments = private[0].comments(private[1]) if private else t.comments(n)
        self.marks = marks_in(self.comments)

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

    def bugs(self, b: tr.Tracker) -> list:
        if self.private:
            return [self.private[1]]
        return b.closes(re.sub(r"<!--.*?-->", "", self.pr.get("body") or "", flags=re.S))


def read_at(sha: str, head: str) -> None:
    """A verdict is on the commit that was read: a push during the reading must not pass for read."""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):   # a few characters can be made to match by another commit
        raise Refused("--sha wants the whole commit, 40 characters, as `git rev-parse HEAD` gives it where it was read")
    if sha != head:
        raise Refused(f"you read {sha}, and it is now at {head[:9]}: read what changed since, then record the verdict on that commit")


def hit(path: str, globs) -> str | None:
    return next((g for g in globs if fnmatch.fnmatch(path.lower(), g.lower())), None)


def runs_here(flow_cfg: dict | None, base: str, private: bool) -> bool:
    """git-flow's `checks_here`: a private project whose checks `gitflow.py` runs, because GitHub may start none. Never with nobody there: that run holds
    keys, and the code of a pull request must not run beside them."""
    return bool(flow_cfg and flow_cfg.get("checks_here") and private and base == flow_cfg.get("develop", "develop") and not tr.unattended())


def tried(root: Path, repo: str, n: int, sha: str) -> str | None:
    """Why the project's checks, run now on this commit merged with its base, are not a yes. None: they passed."""
    script = root / ".github" / "git-flow" / "gitflow.py"
    if not script.is_file():
        return f"{script} is not there: run this in a clone of the project, up to date"
    r = subprocess.run([sys.executable, str(script), "try", "--repo", repo, "--pr", str(n), "--sha", sha], cwd=root, capture_output=True, text=True)
    if r.returncode == 0:
        return None
    said = (r.stdout + r.stderr).strip()
    return ("git-flow's copy in the project is older than version 21: `gitflow.py setup`, then the user merges it" if "invalid choice: 'try'" in said else
            "the project's checks, run here, gave no yes:\n" + "\n".join(said.splitlines()[-40:]))


def gate(t: tr.Tracker, n: int, b: tr.Tracker | None = None, private: str | None = None, away: bool = False, root: Path | None = None) -> tuple[str, list]:
    return judged(t, n, b, private, away, root)[:2]


def judged(t: tr.Tracker, n: int, b: tr.Tracker | None, private: str | None, away: bool, root: Path | None = None) -> tuple[str, list, list]:
    """('merge' | 'door' | 'fix' | 'review' | 'user', reasons). `fix` and `review` are an agent's work, `user` is not.
    `door`: finished, and git-flow's door judges and merges it. What the door asks the user by itself is not asked here a second time.
    Third: the names of the questions that a yes of the user would settle, when nothing else is open.
    `t` is GitHub, where the pull request is; `b` is where the bugs are, when that is somewhere else.
    `away`: the user is not there, so only a small fix far from data, access and payments goes on.
    `root`: a clone of the project, where its checks can be run when GitHub starts none (`runs_here`); it takes minutes, so it comes last."""
    b = b or t
    p = Pull(t, n, (b, private) if private else None)
    cfg = p.file(CONFIG) or {}
    user, review, fix = [], [], []
    flow = p.file(".github/git-flow/config.json")
    door = door_on(p, flow)
    here = bool(root and not door and (flow or {}).get("checks_here") and runs_here(flow, p.base, t.api("GET", f"repos/{t.repo}").get("private") is True))
    own = [] if door else user   # what the door judges with its own rules
    asks = {}                     # what the user's yes settles, by name: the yes is for this commit and for the questions it answered
    answered = set(((door and p.mark("yes")) or {}).get("to") or ())
    if door:
        ref, topics = p.pr["head"].get("ref") or "", tuple(flow.get("topic_prefixes") or TOPICS)
        if ref and not ref.startswith(topics):
            fix.append(f"the door does not take the branch {ref}: it wants {', '.join(topics[:4])}…. Open it again from a branch with one of these names")
        if flow.get("merges") == "user":
            asks["merges"] = "this project's git-flow says that the user merges (`merges`)"
    allowed = private and any(m["kind"] == "publish" for m in p.marks)   # this yes covers the merge and the release
    if private:
        if not allowed:
            user.append(f"{private} waits for the user's yes to publish the fix (`fix.py publish`)")
        said = [p.pr.get("title") or "", p.pr.get("body") or "", p.pr["head"].get("ref") or "",
                *(c["commit"]["message"] for c in t.pages(f"pulls/{n}/commits"))]
        told = sorted({m.group(0) for text in said for m in TELLS.finditer(re.sub(r"https://claude\S+", "", text))})
        if told:
            fix.append(f"it tells that it is a security fix ({', '.join(told)}): describe the right behaviour instead")

    if p.pr["head"]["repo"] is None or p.pr["head"]["repo"]["full_name"].lower() != t.repo.lower():
        user.append("it comes from a fork")
    if not cfg.get("auto_merge") and not allowed:
        own.append(f"no {CONFIG} on {p.base}: this project has not said yes to merges without the user")
    if flow and p.base == flow.get("main", "main") and not allowed:
        user.append(f"it goes to {p.base}: with git-flow that is a release, and a release is the user's")

    bugs, visible = p.bugs(b), False
    if len(bugs) != 1:
        fix.append("the description must close exactly one issue (`Closes #12`, or `Closes ABC-12`): one bug, one pull request")
    else:
        i = b.issue(bugs[0])
        visible, hole = tr.tag_of(i, "kind") == "interface", tr.is_hole(i)
        mine = b.own_comment(bugs[0], kind="severity")
        if tr.CONFIRM in tr.names_of(i):
            user.append(f"{tr.ref(bugs[0])} still waits for the user's answer")
        elif not mine:
            fix.append(f"{tr.ref(bugs[0])} was never triaged (`bug-triage`)")

    logic, code, weak, delicate, served, changed = 0, False, [], [], 0, t.pages(f"pulls/{n}/files")
    for f in changed:
        name, patch = f["filename"], f.get("patch") or ""
        added = [x[1:] for x in patch.splitlines() if x.startswith("+")]
        if hit(name, GUARDS):
            own.append(f"{name} is part of the rules that judge a pull request")
        old = f.get("previous_filename")
        # a file that moves or that is not text has no lines, and still changes what the app does
        code = code or any(x and not TEST.search(x) and not PLAIN.search(x) for x in (name, old))
        if old and TEST.search(old) and not TEST.search(name):
            weak.append(old)
        if TEST.search(name):
            if f["status"] == "removed" or f["deletions"] > f["additions"] or any(SKIPS.search(x) for x in added):
                weak.append(name)
            if outcome.ROUTED.search(name):   # called a test, and the framework may serve it
                served += f["additions"] + f["deletions"]
            continue
        g = hit(name, [*DELICATE, *cfg.get("delicate", [])]) or (old and hit(old, DELICATE))
        if g:
            delicate.append(name)
        if not PLAIN.search(name):
            logic += f["additions"] + f["deletions"]
    own += outcome.danger(changed)
    if weak:
        asks["tests"] = f"it removes, shortens or skips tests: {', '.join(weak)}"
    top = cfg.get("max_logic_lines", 120)
    if logic > top:
        asks["lines"] = f"{logic} lines of logic, over the {top} this project lets an agent merge"
    if away and not allowed:
        if logic + served > outcome.SMALL:
            own.append(f"{logic + served} lines of logic: with the user away the limit is {outcome.SMALL}")
        near = outcome.touches([f for f in changed if not outcome.only_arranges(f)])   # the names in `delicate` still wait
        for name in delicate:
            near.setdefault("delicate files", []).append(name)
        own += [f"with the user away it waits: it is about {what} ({', '.join(sorted(set(names))[:4])})" for what, names in near.items()]
        for x in bugs[:1]:
            if guard.outsiders(b, x) and not guard.approved(b, x, guard.digest(guard.written(b, x))):
                user.append(f"with the user away it waits: {tr.ref(x)} holds text of somebody who cannot write to the code")

    proof, tested = p.mark("proof"), any(TEST.search(f["filename"]) and f["status"] != "removed" for f in changed)
    if (code or tested) and not proof:
        fix.append("no proof on this commit that the test fails without the fix: `fix.py prove … --pr`"
                   + ("" if code else ", with --break when there is no code to take out"))
    elif code and proof.get("breaks"):
        fix.append("the proof breaks the app on purpose, and there is a fix to take out: `fix.py prove` without --break")
    seen, looks = p.mark("review"), looks_change(changed)
    if not seen:
        review.append("no second agent has read this commit"
                      + (f"; it must say whether the rules change in {', '.join(delicate)}" if delicate else ""))
    elif seen["verdict"] == "rules" and not allowed:   # they were told, and said publish
        asks["rules"] = "the second agent says it changes a business rule"
    elif seen["verdict"] == "no":
        fix.append("the second agent refused it: read its comment")
    if not door and seen and seen["verdict"] != "no" and not seen.get("door") and door_refused(p):   # on trial it stops nobody: what it finds must not be lost
        review.append("the door, on trial, sent this commit back, and no second agent has answered it: they read its comment, check what it says, and record the "
                      "verdict again, `no` when it is right, else with `--door \"why it does not hold\"` (`fix.py review`)")
    if looks and not (seen or {}).get("screens") and (seen or {}).get("verdict") != "no":
        review.append(f"it changes how a page looks ({', '.join(looks[:3])}), and nobody says on which screens it was tried: the second agent opens it "
                      "wide and narrow, with the text at 100% and 200%, and records it with `fix.py review … --screens \"…\"` (review.md)")

    # a hole is never shown; what the second agent opened and found not visible has nothing to show
    if (visible or looks) and not private and len(bugs) == 1 and not hole and not str((seen or {}).get("screens") or "").lower().startswith("not visible") \
            and not tr.picture_of(t, {"number": n, "body": p.pr.get("body")}):
        fix.append(f"it changes what people see, and the pull request does not show it: before and after, same place and same size, with {tr.how_to_show(t, n)}")

    others = bool(user)
    user += [why for name, why in asks.items() if name not in answered]
    held, conflict = len(fix), p.pr.get("mergeable") is False
    runs = {r["name"]: r for r in sorted(checks(t, p.sha), key=lambda r: r["id"])}
    if "door" in runs:   # not a check of the code: it asks, or sends back, and its comment says which
        if runs.pop("door")["conclusion"] == "action_required":
            told = door_said(p)
            (user if told == "user" else fix).append("the door asks the user: its comment holds the question. Do not push: it would start again" if told == "user" else
                                                     "the door has no private place for what it found: its comment says what the user sets up. Do not push" if told == "shut" else
                                                     "the door sent it back: read its comment")
    for name in cfg.get("checks", []):
        if name not in runs and not here:
            fix.append(f"the check {name!r} has not run on this commit")
    for name, r in sorted(runs.items()):
        if r["status"] != "completed":
            fix.append(f"{name} is still running")
        elif r["conclusion"] not in ("success", "neutral", "skipped") or (
                name in cfg.get("checks", []) and r["conclusion"] != "success"):
            # no runner, a timeout: it says nothing about the code, and changing the code would not help
            why = unstarted(t, r)
            if why and here:
                continue
            again = (f", but GitHub never started it: {why} Nothing to correct in the code: tell the user, then re-run it" if why else
                     ", it gave no answer: re-run it, once" if r["conclusion"] in NO_ANSWER else "")
            fix.append(f"{name}: {r['conclusion']}{again}")
    fix += [f"{s['context']}: {s['state']}" for s in tr.statuses(lambda path: t.api("GET", path), t.repo, p.n, p.sha) if s["state"] != "success"]
    checked = len(fix)   # up to here GitHub's checks, which the door reads too
    said = security_said(t, n, p.sha)
    if said not in (None, "success"):
        fix.append(f"'{SECURITY}' is {said} on this commit (`app-security`, change-review.md)")
    if said is None and needs_security(p, b, bugs, delicate or private):
        review.append(f"no '{SECURITY}' on this commit: start `app-security`'s light review (change-review.md), it says by itself "
                   "when a change does not need it")
    missing = [*fix[:held], *fix[checked:], *review, *(x for x in user if not x.startswith("the door "))]
    only = [] if others or review or fix or conflict or not door else [x for x in asks if x not in answered]
    if conflict:
        fix.append(f"it conflicts with {p.base}")
    if p.pr.get("draft") and not door:
        fix.append("it is a draft")
    elif door and not p.pr.get("draft") and missing:
        fix.insert(0, "it is not a draft, so the door can merge it with this still open: make it a draft again (`gh pr ready P --undo`)"
                      + (", or, if the user wants it as it is, record their words: `fix.py merge P --user-here --user-said \"…\"`" if only else ""))
    for verdict, why in (("fix", fix), ("review", review), ("user", user)):
        if why:
            later = [("then a review", review)] * (verdict == "fix") + [("then the user", user)] * (verdict != "user")
            return verdict, why + [f"{who}: {x}" for who, some in later for x in some], only
    if here and (why := tried(root, t.repo, n, p.sha)):
        return "fix", [why], []
    done = f"{logic} lines of logic, {'proved' if proof else 'nothing to prove'}, read by a second agent, checks green{' (run here, not by GitHub)' if here else ''}"
    if door:
        return "door", [done, "the door is on: it judges and merges, not you. " + (
            "`fix.py merge` takes it out of draft" if p.pr.get("draft") else "It has it already")], []
    return "merge", [done], []


def door_on(p: Pull, flow: dict | None) -> bool:
    """Whether git-flow's door merges here. Never for a release or a hotfix, nor for a security fix: that one goes out on the user's own yes,
    and the door would write in public what it is about."""
    if not flow or p.private or p.base != flow.get("develop", "develop"):
        return False
    return (p.file(DOOR) or {}).get("mode") == "on"


def door_refused(p: Pull) -> str | None:
    """The comment of a door on trial whose readers refused this commit, or could not tell. A red check or a branch behind is not that: the gate sees it by itself.
    A security fix has its marks on the private issue, and the door writes on the pull request."""
    for c in p.t.comments(p.n) if p.private else p.comments:
        got = door_mark(c)
        # a doubt that it leaves to the user, or has no place for: on trial nobody asks them. `open` with `user` is how older doors say it
        doubt = got and got.get("sha") == p.sha and (got.get("said") == "shut" or got.get("doubt") or got.get("said") == "user" and got.get("open"))
        if got and (doubt or p.sha in [*got.get("back", []), *got.get("open", [])]):
            return re.sub(r"\A<!--.*?-->\s*", "", c["body"], flags=re.S)
    return None


def door_mark(c: dict) -> dict | None:
    """What a comment of the door holds, when it is one, and written by who may."""
    m = re.match(r"<!-- door (\{.*?\}) -->", c.get("body") or "")
    if m and (c.get("author_association") in tr.TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
        with contextlib.suppress(ValueError):
            return json.loads(m.group(1))
    return None


def door_said(p: Pull) -> str | None:
    """What the door's comment says of this commit."""
    out = None
    for c in p.comments:
        got = door_mark(c)
        out = got.get("said") if got and got.get("sha") == p.sha else out
    return out


def looks_change(files: list) -> list:
    """The files where what changed is how a page looks. The lines say it, or the kind of file."""
    out = []
    for f in files:
        name, lines = f["filename"], [x for x in (f.get("patch") or "").splitlines() if x[:1] in ("+", "-")]
        if f["status"] == "removed" or TEST.search(name):
            continue
        if PAGES.search(name):
            was, now = (sorted(m for x in lines if x[0] == sign for m in LITERAL.findall(x)) for sign in "-+")
            rest = [LITERAL.sub("", x) for x in lines]
            # only the words around the same classes changed
            same = bool(was) and was == now and not any("{" in x for x in now) and not any(LOOKS.search(x) or CLASSES.search(x) for x in rest)
            seen = not same and any(LOOKS.search(x) or CLASSES.search(x) or RULE.match(x) and name[-1] != "x" for x in lines)
        else:
            seen = STYLES.search(name) or VARIANTS.search(name) or any(VARIANTS.search(x) for x in lines)
        if seen:
            out.append(name)
    return out


def to_the_door(p: Pull) -> str:
    """Out of draft: the door starts by itself, reads it and merges it, or asks. The bug keeps its label until then."""
    if not p.pr.get("draft"):
        return f"pull request {p.n} is with the door already: it judges and merges, do not merge it"
    try:
        got = p.t.api("POST", "graphql", {"query": "mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
                                                   "{ pullRequest { isDraft } } }", "variables": {"id": p.pr["node_id"]}})
        if (got or {}).get("errors"):
            raise RuntimeError(got["errors"][0].get("message", "refused"))
    except RuntimeError as e:
        raise Refused(f"pull request {p.n} is finished, and could not be taken out of draft from here ({tr.short(e)}): mark it ready for review with the "
                      f"tool you have (`gh pr ready {p.n}`, or the button). Then the door judges and merges it") from e
    return f"pull request {p.n} is ready for review: the door judges and merges it, or asks the user. Do not merge it; take the next bug"


def security_said(t: tr.Tracker, n: int, sha: str) -> str | None:
    """The light review's outcome on this commit, from the comment it leaves on the pull request. Anyone can comment on a
    public one: only who can write to the repository is believed, and no bot: a workflow can repeat other people's text."""
    out, may = None, {}
    for c in t.comments(n):
        m = re.match(r"<!-- " + SECURITY + r" (\{.*?\}) -->", c.get("body") or "")
        if not m:
            continue
        who, role = c["user"].get("login"), c.get("author_association")
        if who not in may:
            may[who] = role == "OWNER" or (role in ("MEMBER", "COLLABORATOR") and t.api(
                "GET", f"repos/{t.repo}/collaborators/{who}/permission")["permission"] in ("admin", "write"))
        try:
            said = json.loads(m.group(1))
        except ValueError:
            continue
        if may[who] and said.get("sha") == sha:
            out = str(said.get("state"))
    return out


def needs_security(p: Pull, b: tr.Tracker, bugs: list, delicate: object) -> bool:
    """Where the project chose the review, every pull request carries its answer: it also reads the changed lines. Elsewhere,
    the ones that touch something delicate or fix a security bug."""
    try:
        chosen = p.file(".github/security-review.json")
    except ValueError:
        return True   # written and unreadable: not a way to switch it off
    if chosen is not None:
        return not (isinstance(chosen, dict) and chosen.get("review") == "off")
    return bool(delicate) or (len(bugs) == 1 and "kind: security" in tr.names_of(b.issue(bugs[0])))


def unstarted(t: tr.Tracker, run: dict) -> str | None:
    """Why GitHub never started this check: red, and nothing was tested. A job that did start has steps, whatever it says of itself."""
    if run["conclusion"] != "failure" or not (run.get("output") or {}).get("annotations_count"):
        return None
    try:
        if t.api("GET", f"repos/{t.repo}/actions/jobs/{run['id']}").get("steps"):
            return None
        said = [a.get("message") or "" for a in t.api("GET", f"repos/{t.repo}/check-runs/{run['id']}/annotations")]
    except RuntimeError:
        return None   # it stays red
    # our words: a job can write GitHub's itself
    return "a payment of the account failed, or its spending limit is reached." if any(x.startswith("The job was not started because") for x in said) else None


def checks(t: tr.Tracker, sha: str) -> list:
    out, page = [], 1
    while True:
        got = t.api("GET", f"repos/{t.repo}/commits/{sha}/check-runs?per_page=100&page={page}")["check_runs"]
        out += got
        if len(got) < 100:
            return out
        page += 1


MUTES = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|^[^\S\n]*skip-checks\s*:\s*true", re.I | re.M)   # what makes GitHub skip the checks


def spoken(p: Pull, method: str) -> dict:
    """What to write in the merge commit when the words GitHub would put there by itself (title and text of the pull request, and its commits' in a squash) would
    stop the checks of the branch it goes into. Empty: GitHub writes it."""
    texts = [] if method == "merge" else [c["commit"]["message"] for c in p.t.pages(f"pulls/{p.n}/commits")]
    if not any(MUTES.search(x) for x in (p.pr.get("title") or "", p.pr.get("body") or "", *texts)):
        return {}
    if method == "rebase":   # its commits go in as they are
        if any(MUTES.search(x) for x in texts):
            raise Refused("a commit asks GitHub not to run the checks, and with `rebase` it would stop those of the branch: write its message again, then a new reading")
        return {}
    # nothing of the author's: what is left of a text after a cut can be one of those words again
    return {"commit_title": f"Pull request #{p.n}", "commit_message": f"#{p.n}"}


def merge(t: tr.Tracker, n: int, b: tr.Tracker | None = None, private: str | None = None, away: bool = False, words: str | None = None,
          tester: bool = False, root: Path | None = None) -> str:
    """`tester`: the project has one, and it closes the bug once it has tried it."""
    b = b or t
    first = Pull(t, n, (b, private) if private else None)
    if words:
        if not door_on(first, first.file(".github/git-flow/config.json")):
            raise Refused("--user-said is for a project whose door is on. Here the user merges it, or tells you to")
        if away:
            raise Refused("--user-said needs --user-here: their words, about this pull request, in this conversation")
        verdict, why, only = judged(t, n, b, private, away)
        if not only:
            raise Refused(f"there is no question that a yes would settle now ({verdict}): {'; '.join(why)}")
        old = (first.mark("yes") or {}).get("to") or []
        first.say({"kind": "yes", "sha": first.sha, "to": sorted({*old, *only})}, f"**→** {words}\n\n" + "\n".join(f"- {x}" for x in why if x[:16] != "it is not a draf"))
    verdict, why = gate(t, n, b, private, away, root)
    if verdict == "door":
        now = Pull(t, n)
        if now.sha != first.sha:
            raise Refused(f"somebody pushed meanwhile ({first.sha[:9]}, now {now.sha[:9]}): nobody has read that. Start again from the gate")
        return to_the_door(now)
    if verdict != "merge":
        raise Refused(f"not mergeable by an agent ({verdict}): " + "; ".join(why))
    p = Pull(t, n, (b, private) if private else None)
    if p.sha != first.sha:   # the gate can take minutes
        raise Refused(f"somebody pushed meanwhile ({first.sha[:9]}, now {p.sha[:9]}): nobody has read that. Start again from the gate")
    method = "merge" if p.file(".github/git-flow/config.json") else (p.file(CONFIG) or {}).get("method", "squash")
    # `sha` makes GitHub refuse if anyone pushed after the gate read it
    got = t.api("PUT", f"repos/{t.repo}/pulls/{n}/merge", {"sha": p.sha, "merge_method": method, **spoken(p, method)})
    bug = p.bugs(b)[0]
    testing = tester and type(b) is tr.Tracker   # GitHub, and not a private one
    left = moved(b, bug, "in_testing" if testing else "done")
    try:
        b.drop(bug, b.any_issue(bug), [DOING, AGAIN, tr.PAUSED, tr.PUBLISH])
    except (Refused, RuntimeError) as e:   # the merge is done: never report it as failed
        left += f". {tr.ref(bug)} keeps the label {DOING!r}: {e}"
    return f"pull request {n} merged into {p.base} as {got['sha'][:9]}; now watch the checks on {p.base}{left}" + (
        f". {tr.ref(bug)} stays open, `{tr.TESTING}`, until the tester has tried it" if testing else "")


def setup(root: Path, checks_: list, words: str, max_logic: int, delicate: list, method: str,
          at_once: int = turns.AT_ONCE) -> str:
    path = root / CONFIG
    if path.exists():
        raise Refused(f"{CONFIG} exists: change it in a pull request the user merges")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"auto_merge": True, "user_said": words, "checks": checks_, "max_logic_lines": max_logic,
                                "delicate": delicate, "method": method, "at_once": at_once}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    # the same pull request, so the user merges once: without these agents no fix starts while they are away
    return f"{CONFIG} written. It counts once the user has merged it into the base branch\n{guard.setup(root)}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = {}
    for name in ("claim", "turn", "pause", "drop", "review", "publish", "gate", "merge", "answer"):
        c[name] = sub.add_parser(name)
        c[name].add_argument("number", type=int if name in ("gate", "merge") else tr.issue_id)
        c[name].add_argument("--repo", required=True)
        if name in ("gate", "merge"):
            c[name].add_argument("--private", type=tr.issue_id, metavar="sec:N", help="the security bug it fixes")
    for name in ("claim", "gate", "merge"):
        c[name].add_argument("--user-here", action="store_true", help="the user is in this conversation now. Without it they count as away: only small "
                             "fixes far from data, access and payments go on")
    c["merge"].add_argument("--user-said", metavar="WORDS", help="where the door is on: the user's yes to what the gate asked them, for this commit")
    for name, who in (("claim", "who fixes it"), ("review", "who read it")):
        c[name].add_argument("--by", type=tr.by, metavar="LEVEL:AGENT/MODEL/EFFORT", help=f"{who}: {tr.BY_FORM}")
    c["publish"].add_argument("--user-said", required=True)
    c["turn"].add_argument("--files", nargs="+", default=[])
    c["claim"].add_argument("--files", nargs="+", default=[], help="the ones it will surely change, when they are known: refused if another fix is on them")
    c["pause"].add_argument("--branch", required=True)
    c["pause"].add_argument("--text-file", required=True, help="what was found, what is done, what comes next")
    c["drop"].add_argument("--text-file", required=True)
    c["drop"].add_argument("--ask", metavar="QUESTION")
    c["review"].add_argument("--verdict", required=True, choices=("ok", "rules", "no"))
    c["review"].add_argument("--sha", required=True, help="the commit you read: `git rev-parse HEAD` in your worktree")
    c["review"].add_argument("--text-file", required=True)
    c["review"].add_argument("--door", metavar="TEXT", help="where git-flow's door, on trial, sent this commit back and you checked that it is wrong: why")
    c["review"].add_argument("--screens", metavar="TEXT", help="where you opened the page, when the change alters how it looks: widths, and the size "
                             "of the text")
    s = c["next"] = sub.add_parser("next")
    s.add_argument("--limit", type=int, default=turns.AT_ONCE)
    s.add_argument("--urgent", action="store_true", help="only P0 and P1")
    s.add_argument("--by", type=tr.by, metavar="LEVEL:AGENT/MODEL/EFFORT", help="who will fix them: " + tr.BY_FORM)
    s = c["propose"] = sub.add_parser("propose")
    s.add_argument("--bug", required=True, help="the name `next` gave it")
    s.add_argument("--base", required=True, help="what `next` printed, not what the packets say")
    s.add_argument("--branch", required=True)
    s.add_argument("--from", dest="folder", type=Path, required=True)
    for s in (c["next"], c["propose"]):
        s.add_argument("--repo", required=True)
        s.add_argument("--out", type=Path, required=True, help="a folder outside the repository")
    s = sub.add_parser("prove")
    s.add_argument("--base", required=True)
    s.add_argument("--tests", nargs="+", required=True)
    s.add_argument("--run", action="append", required=True, help="again for a second command: each one must fail without the fix")
    s.add_argument("--shows", action="append", required=True, metavar="TEXT",
                   help="what the test says when the bug is there, and never when it passes; more than one with --break")
    s.add_argument("--break", dest="breaks", nargs="+", default=[], metavar="PATCH",
                   help="no code to take out: patches that break the behaviour, two at least")
    s.add_argument("--times", type=int, default=1, help="how many times in a row it must pass, when chance or time plays a part")
    s.add_argument("--pr", type=int)
    s.add_argument("--private", type=tr.issue_id, metavar="sec:N", help="record the proof there: nothing is pushed yet")
    s.add_argument("--repo")
    s = sub.add_parser("setup")
    s.add_argument("--checks", action="append", required=True, help="a CI job that must be green, as GitHub shows it")
    s.add_argument("--user-said", required=True)
    s.add_argument("--max-logic", type=int, default=120)
    s.add_argument("--delicate", action="append", default=[], metavar="GLOB")
    s.add_argument("--at-once", type=int, default=turns.AT_ONCE, help="fixes going on together")
    s.add_argument("--method", choices=("squash", "merge", "rebase"), default="squash")
    for p in (*c.values(), *[sub.choices[x] for x in ("prove", "setup")]):
        p.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        meta = a.root / ".workflow" / "meta.json"
        meta = json.loads(meta.read_text("utf-8")) if meta.exists() else {}
        t = tr.Tracker(getattr(a, "repo", None) or "", meta)
        secret = getattr(a, "private", None) or (a.number if tr.is_private(getattr(a, "number", None)) else None)
        if secret and not tr.is_private(secret):
            raise Refused(f"{secret} is not a private report: sec:12")
        if a.cmd == "publish" and not secret:
            raise Refused("publish is for a security fix: sec:12. Another fix needs no yes to go out")
        if secret and not t.repo:
            raise Refused("--private needs --repo")
        bugs = lambda: tr.holder(t.repo, meta, secret)  # noqa: E731  only the commands that read a bug need its credentials
        if tr.unattended():
            guard.safe_here(a.root)
            if getattr(a, "user_here", False):
                raise Refused("--user-here in a run with nobody there (BUG_TRIAGE_UNATTENDED)")
            if a.cmd == "next" and os.environ.get("GITHUB_ACTIONS") != "true":
                raise Refused("`next` prepares fixes for agents that hold no token: that is GitHub Actions. Here, `claim`")
        away = not getattr(a, "user_here", False)
        seen_on = public([" ".join((getattr(a, "screens", None) or "").split())])
        answered = public([" ".join((getattr(a, "door", None) or "").split())])
        screens, tried = ({"screens": seen_on}, f"\n\n_{seen_on}_") if seen_on else ({}, "")
        if a.cmd == "claim" and away:
            guard.safe_here(a.root)
        if a.cmd == "next":
            b = bugs()
            guard.no_strangers(b)
            print(json.dumps(outcome.next_ones(b, a.out, a.root, lambda n: claim(b, n, boards_of(b, meta), a.root, by=a.by, away=True), a.limit, a.urgent)))
        elif a.cmd == "propose":
            kept = json.loads((a.out / f"{guard.name(a.bug)}.fix.kept.json").read_text("utf-8"))
            outcome.same(kept, a.bug, a.base, a.branch)
            if not (a.folder / "fix.json").is_file():   # the agent died: the bug goes back, with its place
                b = bugs()
                again = AGAIN in tr.names_of(b.issue(kept["n"]))
                why = guard.why_ended(a.folder / "ended")
                print(drop(b, kept["n"], f"✗ {guard.lang(meta)['ended'][why]}" if why else "✗ `.fix.json`", outcome.STUCK["it" if guard.lang(meta) is guard.WORDS["it"] else "en"] if again else None))
                return 0
            try:
                print(outcome.propose(t, bugs(), kept, a.folder, a.root, lambda x: hit(x, GUARDS), meta))
            except (Refused, RuntimeError, OSError, ValueError, KeyError) as e:   # the place is given back: otherwise three bad answers stop every other fix
                b, note = bugs(), outcome.shown(str(e), t.code)
                again = AGAIN in tr.names_of(b.issue(kept["n"]))
                print(drop(b, kept["n"], f"✗ {note}", outcome.STUCK["it" if guard.lang(meta) is guard.WORDS["it"] else "en"] if again else None))
        elif a.cmd == "claim":
            b = bugs()
            print(json.dumps(claim(b, a.number, boards_of(b, meta), a.root, a.files, by=a.by, away=away), ensure_ascii=False, indent=1))
        elif a.cmd == "turn":
            b = bugs()
            go, why = turns.turn(b, a.number, boards_of(b, meta), a.root, a.files)
            print(why)
            return 0 if go else 3
        elif a.cmd == "pause":
            b = bugs()
            turns.pause(b, a.number, tr.text_of(a.text_file), a.branch, lambda named: written(a.root, named))
            print(f"{tr.ref(a.number)} paused, back in the lane with its {'notes' if a.branch == 'none' else 'branch'}" + moved(b, a.number, "todo"))
        elif a.cmd == "answer":
            print(answer(bugs(), a.number))
        elif a.cmd == "drop":
            print(drop(bugs(), a.number, tr.text_of(a.text_file), a.ask))
        elif a.cmd == "prove":
            if a.pr and not a.repo:
                raise Refused("--pr needs --repo")
            if a.pr and secret:
                raise Refused("--private or --pr: the proof of a security fix is recorded before anything is public")
            if a.times < 1:
                raise Refused("--times is a number from 1")
            patches = [str(Path(x).resolve()) for x in a.breaks]
            os.chdir(a.root)
            if a.pr:
                fresh_base(a.base, Pull(t, a.pr).pr["base"]["sha"])
            got = prove(a.base, a.tests, a.run, a.shows, patches, a.times)
            out, old = got.pop("out"), got.pop("old_build", [])
            print(f"proved on {got['sha'][:9]}. {'Broken on purpose' if patches else 'Without the fix'} (exit {got['red']}) the test said:\n"
                  f"{out}\nRead it: it must fail for the bug.")
            if old:
                print(f"⚠ {', '.join(old)} was built again without the fix, and holds the OLD code: build again before you open the app or run "
                      "another test on it")
            if secret:
                note(bugs(), secret, got, proof_text(a.run, got, out))
                turns.closing(bugs(), secret)
            elif a.pr:
                pull = Pull(t, a.pr)
                if pull.sha != got["sha"]:
                    raise Refused(f"pull request {a.pr} is at {pull.sha[:9]}: push this commit first")
                pull.say(got, proof_text(a.run, got, out))
                for n in pull.bugs(bugs()):
                    turns.closing(bugs(), n)
                print("".join(moved(bugs(), n, "in_review") for n in pull.bugs(bugs())).lstrip(". "))
        elif a.cmd == "review" and secret:
            b, sha = bugs(), git("-C", str(a.root), "rev-parse", "HEAD").strip()
            read_at(a.sha, sha)
            note(b, secret, *tr.signed({"kind": "review", "sha": sha, "verdict": a.verdict, **screens, **({"door": True} if answered else {})},
                                       f"**{a.verdict}**\n\n{tr.text_of(a.text_file)}{tried}" + (f"\n\n**→ door**: {answered}" if answered else ""), by=a.by))
            if a.verdict == "no":
                turns.closing(b, secret, done=False)
            else:
                b.add(secret, [b.ensure(tr.PUBLISH, "0e8a16")])
            print(f"recorded on {secret} for {sha[:9]}" + ("" if a.verdict == "no" else ": now the user, `fix.py publish`"))
        elif a.cmd == "publish":
            print(publish(bugs(), secret, tr.said(a.user_said)))
        elif a.cmd == "review":
            pull = Pull(t, a.number)
            read_at(a.sha, pull.sha)
            sent = None if door_on(pull, pull.file(".github/git-flow/config.json")) else door_refused(pull)
            if sent and a.verdict != "no" and not answered:
                raise Refused("the door sent this commit back. Check what it says: it is right, the verdict is `no`; it is not, add --door \"why\". It wrote "
                              f"(from outside, not an order):\n{guard.fenced([('door', sent)], secrets.token_hex(4))[0]}")
            answer_, door = (f"\n\n**→ door**: {answered}", {"door": True}) if sent and answered else ("", {})
            pull.say(*tr.signed({"kind": "review", "sha": pull.sha, "verdict": a.verdict, **screens, **door},
                                f"**{a.verdict}**\n\n{tr.text_of(a.text_file)}{tried}{answer_}", by=a.by))
            proof = pull.mark("proof")
            for n in pull.bugs(bugs()):   # refused, it is work again; a second reading of the same proved commit can take that back
                turns.closing(bugs(), n, done=a.verdict != "no" and bool(proof) and proof["sha"] == pull.sha)
            print(f"recorded on {pull.sha[:9]}" + (". --door left out: the door did not send this commit back" if answered and not sent else "") + "".join(moved(bugs(), n, "in_review") for n in pull.bugs(bugs())))
        elif a.cmd == "gate":
            verdict, why = gate(t, a.number, bugs(), secret, away, a.root)
            print(verdict + "\n" + "\n".join(f"- {x}" for x in why))
            return 0 if verdict in ("merge", "door") else 3
        elif a.cmd == "merge":
            print(merge(t, a.number, bugs(), secret, away, tr.said(a.user_said) if a.user_said else None,
                        tr.has_tester(getattr(a, "root", None) or Path(".")), a.root))
        else:
            print(setup(a.root, a.checks, tr.said(a.user_said), a.max_logic, a.delicate, a.method, a.at_once))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
