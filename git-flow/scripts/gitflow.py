#!/usr/bin/env python3
"""gitflow.py — the git-flow rules as code: one file, copied into the project, used by every layer.

    setup    <root>   install the gate, the hooks and the AGENTS.md block (opt-in: needs the user's choice)
    gate              is this pull request allowed into this base? (CI, required check)
    pre-push          git hook: refuse a push to a long-lived branch
    hook              Claude Code PreToolUse hook: refuse the shortcuts before they run
    session           Claude Code SessionStart hook: say so when this clone does not have `pre-push` on
    audit             what the gate cannot see: untagged releases, missing back-merges, stale branches
    protect           print the GitHub rulesets; --apply sets the repository settings and creates or updates the
                      rulesets, and can be run again (an agent adds --agent, and only where the project's config
                      says the user gave it that step)
    enforceable       before the setup: can GitHub enforce rules on this repository at all? (works anywhere)
    publish           after a release or hotfix is merged: its tag and its GitHub release (run by the workflow, on GitHub)
    release-page      the same by hand: one link with tag, title and description filled in, for a person to press Publish
    ready             may this pull request be merged, and by whom? The only stop left where GitHub cannot enforce the
                      rules. --yes "<the user's words>" when it needs them, --harmless "<why>" when only a name did.
                      --by-permission for what `feature-build` built, where the user gave their permission once for all (`permission`)
    merge             the same check, and the merge itself, in one command: how an agent merges. A refusal here cannot get lost on
                      the way, in a pipe or in somebody's reading, because nothing else has to be run after it.
                      Where the project has `checks_here`, both run the project's checks themselves, on a clean copy in a closed environment: it takes minutes
    permission <root> write down, or take away, the user's permission to merge what `feature-build` built with nobody there. It counts only once
                      the user has merged it: no agent can
    try               only the project's own checks (`checks_here`), on a clean copy: for the skills that judge the rest themselves. Not a yes to a merge
    verify            read the settings and the rulesets back from GitHub and say whether the flow is really enforced

Exit codes: 0 allowed / clean, 1 refused / findings, 2 usage or could-not-check (also "block" for a hook),
3 (protect, verify) the settings are in place and this plan has no rulesets: a private repository on the free plan.
A check that could not run is never reported as a pass. Python 3.9+, standard library only.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import glob
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

DEFAULTS = {
    "main": "main",
    "develop": "develop",
    "tag_prefix": "v",
    # what may enter develop; add the prefixes your agents and bots use
    "topic_prefixes": ["feature/", "fix/", "chore/", "docs/", "refactor/", "perf/", "test/", "ci/", "build/",
                       "revert/", "dependabot/", "renovate/"],
    # what may enter an open release or a support line: no features
    "stabilise_prefixes": ["fix/", "chore/", "docs/", "test/", "ci/", "build/", "revert/"],
    "approvals": 1,
    "stale_days": 30,
    "protections": "user",  # who turns the rulesets on: the user, or an agent the user gave this step to
    "merges": "agent",  # who merges ordinary work into develop once it is green; "user" keeps a yes for each one
    "publish": True,  # GitHub tags and publishes a merged release by itself; false when a person signs the tags
}
PROJECT_DIR = ".github/git-flow"
SCRIPT = f"{PROJECT_DIR}/gitflow.py"
CONFIG = f"{PROJECT_DIR}/config.json"
PERMISSION = f"{PROJECT_DIR}/agent-merges.json"   # the user's words, in a folder where only the user merges a change
SUSPENDED = "chore/user-merges-again"   # while this branch exists the permission does not count: taking it away does not wait for a merge
WORKFLOW = ".github/workflows/git-flow.yml"
SECURITY = "security-review"  # what `app-security` writes on the pull request, for the commit it reviewed or judged not to need it
REVIEW = ".github/security-review.json"
ACTIONS_APP_ID = 15368  # GitHub Actions: only its checks count, not a status posted by hand
RULESET = "git-flow: "
# One more each time installed projects should take a change of this file or of the workflow: dev-flow's show_state.py
# compares it with the project's copy and proposes the update. test_gitflow.py says when it was forgotten.
VERSION = 40
# On every plan, private repositories included. The same values are in dev-flow/scripts/git_flow.py, for the day the
# repository is created and this file is not in it yet.
SETTINGS = {"delete_branch_on_merge": True, "allow_merge_commit": True, "allow_squash_merge": False,
            "allow_rebase_merge": False}
SEMVER = r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
BEGIN, END = "<!-- BEGIN:git-flow -->", "<!-- END:git-flow -->"


class CannotCheck(Exception):
    """The answer is unknown. Never a pass."""


class NotInstalled(CannotCheck):
    """This folder has no git-flow config."""


class NotOnThisPlan(CannotCheck):
    """GitHub has no rulesets for this repository: private, on a free plan. Nobody's access would change that."""


# --- git ------------------------------------------------------------------------------------------------

def git(*args: str, cwd: Path | None = None) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise CannotCheck(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def exists(ref: str, cwd: Path | None = None) -> bool:
    return subprocess.run(["git", "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"], cwd=cwd,
                          capture_output=True).returncode == 0


def remote_ref(branch: str, cwd: Path | None = None) -> str:
    """The branch as origin has it. A stale local copy must not decide what may be released."""
    ref = f"refs/remotes/origin/{branch}"
    if not exists(ref, cwd):
        raise CannotCheck(f"origin/{branch} not found — fetch it (CI needs fetch-depth: 0)")
    return ref


def revs(*args: str, cwd: Path | None = None) -> set[str]:
    return set(git("rev-list", *args, cwd=cwd).split())


def load_config(root: Path) -> dict:
    p = root / CONFIG
    if not p.is_file():
        raise NotInstalled(f"{CONFIG} not found: this project has not opted in to git-flow")
    return {**DEFAULTS, **json.loads(p.read_text(encoding="utf-8"))}


def version(text: str) -> tuple[int, ...] | None:
    m = re.fullmatch(SEMVER, text)
    return tuple(int(x) for x in m.groups()) if m else None


def tags_on(ref: str, cfg: dict, cwd: Path | None = None) -> dict[tuple[int, ...], str]:
    out = {}
    for t in git("tag", "--merged", ref, cwd=cwd).split():
        v = version(t[len(cfg["tag_prefix"]):]) if t.startswith(cfg["tag_prefix"]) else None
        if v:
            out[v] = t
    return out


def dotted(v: tuple[int, ...]) -> str:
    return ".".join(map(str, v))


# --- the rules ------------------------------------------------------------------------------------------

def kind(branch: str, cfg: dict) -> str:
    if branch in (cfg["main"], cfg["develop"]):
        return "main" if branch == cfg["main"] else "develop"
    for k in ("release", "hotfix", "support", "backmerge"):
        if branch.startswith(k + "/"):
            return k
    return "topic" if branch.startswith(tuple(cfg["topic_prefixes"])) else "unknown"


# the pictures shown on issues and pull requests (app-verification/scripts/attach.py): never merged, never stale
SCREENSHOTS = "claude/screenshots"


def protected(branch: str, cfg: dict) -> bool:
    return kind(branch, cfg) in ("main", "develop", "release", "support")


def smuggled(head: str, base: str, unreleased: list[str], allowed: list[str], cwd: Path | None) -> set[str]:
    """Commits this pull request would add to `base` that already live on a branch `base` must not receive.
    A cherry-pick has a new hash, so it passes; a branch cut from develop does not."""
    exclude = [f"^{r}" for r in (base, *allowed)]
    new = revs(head, *exclude, cwd=cwd)
    clean = revs(head, *exclude, *[f"^{r}" for r in unreleased], cwd=cwd)
    return new - clean


def show(commits: set[str], cwd: Path | None) -> str:
    some = [git("log", "-1", "--format=%h %s", c, cwd=cwd)[:80] for c in sorted(commits)[:3]]
    return "; ".join(some) + (f"; and {len(commits) - 3} more" if len(commits) > 3 else "")


def wrong_way(base: str, head: str, cfg: dict) -> str | None:
    """The rule of the branches that the two names alone break: said by `gate`, and by `ready` when nobody can run the gate."""
    bk, hk, main_n, dev_n = kind(base, cfg), kind(head, cfg), cfg["main"], cfg["develop"]
    if bk == "main" and hk not in ("release", "hotfix"):
        return f"only release/X.Y.Z and hotfix/X.Y.Z enter {main_n}. Point this pull request at {dev_n}."
    if bk == "develop" and hk in ("release", "hotfix", "main", "support"):
        return (f"{head} does not enter {dev_n} directly: after the tag, back-merge {main_n} through a "
                f"backmerge/X.Y.Z branch, so conflicts are solved off {main_n}.")
    if bk == "develop" and hk == "unknown":
        return f"branch name {head}: use one of {', '.join(cfg['topic_prefixes'])} or add the prefix to {CONFIG}."
    return None


def gate(base: str, head: str, head_ref: str, same_repo: bool, cfg: dict, cwd: Path | None = None) -> list[str]:
    """Reasons to refuse. Empty: allowed."""
    bk, hk = kind(base, cfg), kind(head, cfg)
    main_n, dev_n, pre = cfg["main"], cfg["develop"], cfg["tag_prefix"]
    if not exists(head_ref, cwd):
        raise CannotCheck(f"{head_ref} not found")
    no: list[str] = []

    if bk in ("topic", "hotfix", "backmerge", "unknown"):
        return no  # a stacked pull request: it is judged when it reaches a long-lived branch
    main, dev = remote_ref(main_n, cwd), remote_ref(dev_n, cwd)

    if bk == "main":
        if wrong := wrong_way(base, head, cfg):
            return [wrong]
        if not same_repo:
            return [f"{head} comes from a fork: a release or hotfix is cut in this repository."]
        v = version(head.split("/", 1)[1])
        if v is None:
            return [f"{head}: name it {hk}/X.Y.Z (semver, no '{pre}' prefix)."]
        tags = tags_on(main, cfg, cwd)
        if exists(f"refs/tags/{pre}{dotted(v)}", cwd):
            no.append(f"{pre}{dotted(v)} is already released: pick the next version.")
        missing = revs(main, f"^{head_ref}", cwd=cwd)
        if missing:
            no.append(f"{head} is missing {len(missing)} commit(s) already on {main_n} ({show(missing, cwd)}): "
                      f"it would ship without them. Bring {main_n} in first"
                      + (" with a backmerge/ pull request into the release." if hk == "release" else "."))
        if tags:
            last = max(tags)
            if v <= last:
                no.append(f"version {dotted(v)} is not above the last release {dotted(last)}.")
            elif hk == "hotfix" and v[:2] != last[:2]:
                no.append(f"a hotfix is a patch of {dotted(last)}: name it hotfix/{last[0]}.{last[1]}.{last[2] + 1}.")
            if git("rev-parse", f"refs/tags/{tags[last]}^{{commit}}", cwd=cwd) != git("rev-parse", main, cwd=cwd):
                no.append(f"the last merge on {main_n} was never tagged: every commit on {main_n} is a release. "
                          f"Tag it before shipping the next one.")
        elif hk == "hotfix":
            no.append(f"no {pre}X.Y.Z tag on {main_n}: there is no release to fix.")
        if hk == "hotfix":
            s = smuggled(head_ref, main, [dev], [], cwd)
            if s:
                no.append(f"carries {len(s)} commit(s) from {dev_n} ({show(s, cwd)}). Cut the hotfix from {main_n} "
                          f"and take the fix with git cherry-pick -x.")

    elif bk == "develop":
        if wrong := wrong_way(base, head, cfg):
            no.append(wrong)
        elif hk == "backmerge":
            missing = revs(main, f"^{head_ref}", cwd=cwd)
            if missing:
                no.append(f"a back-merge must bring all of {main_n}; missing {show(missing, cwd)}.")

    elif bk in ("release", "support"):
        if not head.startswith((*cfg["stabilise_prefixes"], "backmerge/", "hotfix/")) or \
                (hk == "hotfix" and bk == "release") or (hk == "backmerge" and bk == "support"):
            no.append(f"{base} takes only {', '.join(cfg['stabilise_prefixes'])} "
                      + ("and backmerge/" if bk == "release" else "and hotfix/")
                      + f": anything else waits on {dev_n} for the next release.")
        base_ref = remote_ref(base, cwd)
        s = smuggled(head_ref, base_ref, [dev] if bk == "release" else [dev, main],
                     [main] if bk == "release" else [], cwd)
        if s:
            no.append(f"carries {len(s)} commit(s) that {base} does not have ({show(s, cwd)}), so work from another "
                      f"line would ship with it. Cut the branch from {base} and use git cherry-pick -x.")
        if bk == "support" and hk == "hotfix":
            v, tags = version(head.split("/", 1)[1]), tags_on(base_ref, cfg, cwd)
            if v is None or not tags or v <= max(tags) or v[:2] != max(tags)[:2]:
                no.append(f"{head} must be the next patch of {base}"
                          + (f" (last: {dotted(max(tags))})." if tags else ", which has no release tag."))
    return no


def audit(cfg: dict, cwd: Path | None = None, now: float | None = None) -> list[str]:
    main, dev = remote_ref(cfg["main"], cwd), remote_ref(cfg["develop"], cwd)
    out: list[str] = []
    tags = tags_on(main, cfg, cwd)
    if tags:
        tagged = {git("rev-parse", f"refs/tags/{t}^{{commit}}", cwd=cwd) for t in tags.values()}
        first = tags[min(tags)]
        line = git("rev-list", "--first-parent", main, f"^refs/tags/{first}", cwd=cwd).split()
        loose = {c for c in line if c not in tagged}
        if loose:
            out.append(f"{cfg['main']}: {len(loose)} commit(s) with no release tag ({show(loose, cwd)})")
    supports = git("for-each-ref", "--format=%(refname)", "refs/remotes/origin/support", cwd=cwd).split()
    known = set(tags.values()) | {t for b in supports for t in tags_on(b, cfg, cwd).values()}
    stray = [t for t in git("tag", cwd=cwd).split() if t.startswith(cfg["tag_prefix"])
             and version(t[len(cfg["tag_prefix"]):]) and t not in known]
    if stray:
        out.append(f"release tag(s) on a commit that is on neither {cfg['main']} nor a support line: {', '.join(stray)}")
    refs = git("for-each-ref", "--format=%(refname) %(committerdate:unix)", "refs/remotes/origin", cwd=cwd)
    branches = {}
    for row in refs.splitlines():
        name, when = row.rsplit(" ", 1)
        branches[name[len("refs/remotes/origin/"):]] = int(when)
    releases = [b for b in branches if b.startswith("release/")
                and revs(f"refs/remotes/origin/{b}", f"^{main}", cwd=cwd)]
    lost = revs(main, f"^{dev}", cwd=cwd)
    for r in releases:  # Driessen's exception: a hotfix goes to the open release, and reaches develop with it
        lost &= revs(main, f"^refs/remotes/origin/{r}", cwd=cwd)
    if lost:
        out.append(f"back-merge missing: {len(lost)} commit(s) on {cfg['main']} are in neither {cfg['develop']} nor "
                   f"an open release ({show(lost, cwd)})")
    began = git("log", "--diff-filter=A", "--format=%H", dev, "--", CONFIG, cwd=cwd).split()
    if began:  # only merge commits enter develop; where GitHub enforces nothing, this is how a direct push shows
        direct = revs("--first-parent", "--no-merges", dev, f"^{began[-1]}", cwd=cwd)
        if direct:
            out.append(f"{cfg['develop']}: {len(direct)} commit(s) that no pull request merged as the flow asks: pushed "
                       f"directly, squashed or rebased ({show(direct, cwd)})")
    if len(releases) > 1:
        out.append(f"{len(releases)} releases open at once ({', '.join(sorted(releases))}): finish one first")
    now = now or dt.datetime.now(dt.timezone.utc).timestamp()
    # a branch with no work of its own yet sits on the first-parent line of develop or main: that one is not "merged"
    trunk = revs("--first-parent", dev, main, cwd=cwd)
    done = []
    for b, when in sorted(branches.items()):
        k, ref = kind(b, cfg), f"refs/remotes/origin/{b}"
        if b == "HEAD" or k in ("main", "develop", "support") or now - when < 86400 \
                or git("rev-parse", ref, cwd=cwd) in trunk:
            continue
        lines = [dev, main] if k in ("release", "hotfix") else [dev]
        if not any(revs(ref, f"^{line}", cwd=cwd) for line in lines):
            done.append(b)
    if done:
        out.append(f"{len(done)} branch(es) already merged and still there: {', '.join(done)}. Delete each one unless an "
                   "open pull request is based on it (git push origin --delete <branch>)")
    for b, when in sorted(branches.items()):
        days = int((now - when) // 86400)
        if b not in ("HEAD", SCREENSHOTS) and b not in done and not protected(b, cfg) and days > cfg["stale_days"]:
            out.append(f"{b}: no commit for {days} days — merge it, split it or delete it")
    return out


# --- local layers: early, friendly, not the wall ----------------------------------------------------------

def pre_push(lines: list[str], cfg: dict) -> list[str]:
    no = []
    for line in lines:
        parts = line.split()
        if len(parts) != 4 or not parts[2].startswith("refs/heads/"):
            continue
        branch = parts[2][len("refs/heads/"):]
        deleting, creating = not parts[1].strip("0"), not parts[3].strip("0")
        if protected(branch, cfg) and not creating and not (deleting and kind(branch, cfg) == "release"):
            no.append(f"{branch} changes only through a pull request. Push a topic branch instead.")
    return no


def has_husky(root: Path) -> bool:
    """Whether the project uses husky on this branch. `.husky/_` alone proves nothing: git ignores it, so it stays after a branch that had husky."""
    folder = root / ".husky"
    if folder.is_dir() and any(p.name != "_" for p in folder.iterdir()):
        return True
    try:
        pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
        return any("husky" in (pkg.get(k) or {}) for k in ("devDependencies", "dependencies"))
    except (OSError, ValueError, AttributeError):
        return False


def hook_off(root: Path) -> str | None:
    """None when git runs our `pre-push` in this clone, else what to say. It reads the files and starts none of them: a project's own
    hook can run its whole test suite."""
    where = root / git("rev-parse", "--git-path", "hooks", cwd=root)   # as git resolves it: core.hooksPath, worktrees
    ours = re.compile(r"^[^#\n]*gitflow\.py pre-push", re.M)

    def runs(p: Path) -> bool:
        return p.is_file() and os.access(p, os.X_OK)
    first = where / "pre-push"
    # husky points git at `.husky/_`, whose files start the one with the same name a folder above
    real = where.parent / "pre-push" if where.name == "_" else first
    if runs(first) and real.is_file() and ours.search(real.read_text(encoding="utf-8", errors="replace")):
        return None
    say = "git-flow: the `pre-push` hook is off in this clone, so git does not stop a push to a long-lived branch from here. "
    husky = (root / ".husky/pre-push").is_file()
    name = ".husky/pre-push" if husky else ".githooks/pre-push"
    file = root / name
    if where.name == "_" and not husky and has_husky(root):   # husky came after us: git's folder is its own now, and pointing it back would switch husky off
        return say + ("This project uses husky now, and git no longer reads .githooks: run git-flow's setup again, the skill's copy, which writes "
                      ".husky/pre-push. Do not change core.hooksPath.")
    if not file.is_file():
        return say + f"Its file, {name}, is missing: bring it back from git, or run git-flow's setup again."
    if not ours.search(file.read_text(encoding="utf-8", errors="replace")):   # turning the folder on would not help
        return say + f"{name} no longer has the line that starts it: bring it back from git, or run git-flow's setup again."
    if husky:
        return say + "This project uses husky: installing its dependencies turns it on."
    steps = [] if runs(file) else [f"chmod +x {name}"]
    others: list[str] = []
    if where.resolve() != file.parent.resolve():
        steps.append("git config core.hooksPath .githooks")
        # husky's own files, left by another branch, only start what is not there
        others = [] if where.name == "_" else sorted(p.name for p in where.glob("*") if p.suffix != ".sample" and runs(p))
    return say + "To turn it on: " + " && ".join(steps) + (
        f". First look at the hooks that would stop running: {', '.join(others)}" if others else "")


ENFORCEMENT = re.compile(r"(^|/)(\.github/(git-flow/|workflows/git-flow\.yml|CODEOWNERS)|CODEOWNERS$|"
                         r"\.claude/settings(\.local)?\.json|\.husky/pre-push|\.githooks/pre-push)")


MERGE_TOOLS = "mcp__.*merge.*"
MATCHERS_BEFORE = ("Bash|Write|Edit|MultiEdit|NotebookEdit",  # what older versions installed
                   "^(Bash|Write|Edit|MultiEdit|NotebookEdit|mcp__.*__(merge_pull_request|enable_pr_auto_merge))$")
MATCHER = f"^(Bash|Write|Edit|MultiEdit|NotebookEdit|{MERGE_TOOLS})$"


# --- reading a shell line -----------------------------------------------------------------------------------
# The agent hook judges what a command does, so it reads the command as the shell would: words, not text. A text that only talks
# about a merge is not one. What cannot be known before it runs is UNKNOWN, and whoever asks a yes-or-no question about it stops.

UNKNOWN = "\0"
COUNT = itertools.count()
UNREAD = "\0unread"                         # a place where this reader and the shell may not agree on what is a command
FROM_FILE = re.compile(r"\0<([^\0]*)\0")   # what a file holds: it can still be read
KEYWORDS = {"", "if", "then", "elif", "else", "while", "until", "do", "{", "!", "function"}
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "time", "timeout", "nohup", "nice", "ionice", "stdbuf", "setsid", "xargs",
            "parallel", "find", "watch", "flock", "caffeinate", "coproc", "function", "su", "runuser", "pkexec", "chroot", "unshare",
            "nsenter", "systemd-run", "strace", "ltrace", "script", "unbuffer", "taskset", "chrt", "setarch", "busybox", "gtimeout", "genv",
            "xvfb-run", "dbus-run-session", "fakeroot", "direnv", "mise", "npx"}
TAKE_A_LINE = {"watch", "parallel", "flock", "su", "runuser", "script"}   # one of their words can be a whole command line
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
WEB = {"curl", "wget", "http", "https", "xh"}
CODE = re.compile(r"python[\d.]*|node|deno|bun|ruby|perl|php")
KNOWN = {"cd", "pushd", "popd", "git", "gh", "hub", "eval", "alias", "trap", "rm", "mv", "sed", "tee", "cp", "truncate"} | SHELLS | WEB


class Command:
    def __init__(self, before: "Command | None" = None) -> None:
        self.words: list[str] = []
        self.before = before              # the command that writes into this one, through a pipe
        self.fed: str | None = None       # a here-document or a here-string
        self.writes: list[str] = []
        self.sets: list[str] = []         # the variables set for this command alone
        self.scope: tuple = ()            # the brackets it is in: a `cd` inside them ends with them
        self.op = self.then = ";"         # what stands between it and the command before, and the one after
        self.maybe = False                # it may not run, or not in this shell


class Reader:
    """Enough of the shell's grammar for one tool call: quotes, substitutions, here-documents, redirections, simple variables."""

    def __init__(self, text: str, known: dict[str, str] | None = None) -> None:
        self.s, self.i, self.vars, self.found, self.later = text, 0, dict(known or {}), [], []
        self.scope, self.blocks, self.functions = (), 0, False

    def read(self, closing: bool = False) -> list[Command]:
        mine: list[Command] = []
        cur, word, plain, into, outer, op = Command(), None, True, "", [], ";"
        s, home = self.s, self.scope
        if closing:
            self.scope += (next(COUNT),)

        def end_word() -> None:
            nonlocal word, plain, into
            if word is None:
                return
            w, was, into = word, into, ""
            bare, word, plain = plain, None, True
            if was in ("<<", "<<-"):
                self.later.append((cur, w, was == "<<-", bare))
            elif was == "<<<":
                cur.fed = w
            elif was == "<":
                cur.fed = f"\0<{w}\0"
            elif was:
                cur.writes.append(w)
            elif not cur.words and re.match(r"\w+(\[[^\]]*\])?\+?=", w):
                name, _, value = w.partition("=")
                cur.sets.append(w)
                self.learn(name, value)
            elif bare and re.fullmatch(r"\{[^{}]*,[^{}]*\}", w):
                cur.words += w[1:-1].split(",")
            else:
                cur.words.append(w)

        def end_command(pipe: bool = False, then: str = ";") -> None:
            nonlocal cur, op
            end_word()
            if cur.words or cur.writes or cur.sets:
                if cur.words[:1] and cur.words[0] in ("export", "declare", "local", "readonly", "typeset"):
                    for w in cur.words[1:]:
                        if "=" in w:
                            self.learn(*w.split("=", 1))
                elif cur.words[:1] and cur.words[0] in ("for", "read", "mapfile", "readarray", "printf", "select"):
                    for w in cur.words[1:]:
                        if re.fullmatch(r"\w+", w):
                            self.vars[w] = UNKNOWN
                first = cur.words[0] if cur.words else ""
                self.functions = self.functions or first == "function"   # when its body runs is not followed
                self.blocks += (first in ("if", "while", "until", "for", "case", "select")) - (first in ("fi", "done", "esac"))
                cur.scope, cur.op, cur.then, cur.maybe = self.scope, op, then, self.blocks > 0 or self.functions
                op = then
                mine.append(cur)
                self.found.append(cur)
            elif then in ("&&", "||", "|") or op not in ("&&", "||", "|"):
                op = then
            cur = Command(cur if pipe else None)

        while self.i < len(s):
            c = s[self.i]
            if c == "\\":
                if s[self.i + 1:self.i + 2] != "\n":
                    word, plain = (word or "") + s[self.i + 1:self.i + 2], False
                self.i += 2
            elif c == "'":
                end = s.find("'", self.i + 1)
                end = len(s) if end < 0 else end
                word, plain, self.i = (word or "") + s[self.i + 1:end], False, end + 1
            elif c == '"' or s.startswith('$"', self.i):
                self.i += 1 + (c == "$")
                word, plain = (word or "") + self.quoted(), False
            elif s.startswith("$'", self.i):
                m = re.compile(r"((?:[^'\\]|\\.)*)'?", re.S).match(s, self.i + 2)
                word, plain, self.i = (word or "") + re.sub(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|[0-7]{1,3}|.)", unescaped, m.group(1)), False, m.end()
            elif c in "$`":
                value = self.expansion()
                first, *more = re.split(r"\s+", value) if value.strip() else [value]
                word = (word or "") + first
                for w in more:   # without quotes a value becomes several words
                    end_word()
                    word = w
            elif s.startswith(("<(", ">("), self.i):
                self.i += 2
                self.read(closing=True)
                word = (word or "") + UNKNOWN
            elif c in " \t\r":
                end_word()
                self.i += 1
            elif c == "#" and word is None:
                end = s.find("\n", self.i)
                self.i = len(s) if end < 0 else end
            elif c in "<>" or s.startswith("&>", self.i):
                if word is not None and plain and word.isdigit():
                    word = None   # 2> is a channel, not a word
                end_word()
                into = re.compile(r"&>>?|<<<|<<-?|<>|<&|>>|>&|>\||[<>]").match(s, self.i).group(0)
                self.i += len(into)
            elif c == "\n":
                end_command()
                self.i += 1
                self.here_documents()
            elif c in ";&|":
                pipe = c == "|" and not s.startswith("||", self.i)
                two = s[self.i:self.i + 2] in ("||", "&&", "|&", ";;")
                self.i += 2 if two else 1
                end_command(pipe, "|" if pipe else c * 2 if two else c)
            elif c == "[" and not cur.words and word and re.fullmatch(r"\w+", word) and (m := re.compile(r"\[[^\]\n]*\]\+?=").match(s, self.i)):
                word, self.i = word + m.group(0), m.end()   # an index is arithmetic: `<` in it is not a redirection
            elif s.startswith("((", self.i) and self.arithmetic(self.i + 2):
                pass
            elif c == "(":
                end_command()
                self.functions = self.functions or bool(re.compile(r"\(\s*\)").match(s, self.i))
                outer.append(self.scope)
                self.scope += (next(COUNT),)
                self.i += 1
            elif c == ")":
                self.i += 1
                end_command()
                if closing and not outer:
                    self.scope = home
                    return mine
                if outer:
                    self.scope = outer.pop()
            else:
                word = (word or "") + c
                self.i += 1
        end_command()
        self.scope = home
        if self.later and not closing:
            self.unread()
        return mine

    def unread(self) -> None:
        c = Command()
        c.words = [UNREAD]
        self.found.append(c)

    def arithmetic(self, start: int) -> bool:
        """Read `…))` from `start`: numbers, where `<<` is a shift and only `$…` runs something. False, and nothing read, when it does not
        close like that: then it is a command in brackets."""
        s, back, depth = self.s, self.i, 0
        self.i = start
        while self.i < len(s):
            c = s[self.i]
            if c in "$`":
                self.expansion()
                continue
            if c == ")" and not depth:
                if s.startswith("))", self.i):
                    self.i += 2
                    return True
                break
            depth += {"(": 1, ")": -1}.get(c, 0)
            self.i += 1
        self.i = back
        return False

    def learn(self, name: str, value: str) -> None:
        name = name.strip()
        if name.endswith("+") or self.vars.get(name, value) != value:
            name, value = name.rstrip("+"), UNKNOWN   # two values in one line: which one counts is not known here
        self.vars[name] = value

    def quoted(self) -> str:
        out, s = "", self.s
        while self.i < len(s) and s[self.i] != '"':
            c = s[self.i]
            if c == "\\" and s[self.i + 1:self.i + 2] in ('"', "\\", "$", "`", "\n"):
                out += s[self.i + 1].replace("\n", "")
                self.i += 2
            elif c in "$`":
                out += self.expansion()
            else:
                out += c
                self.i += 1
        self.i += 1
        return out

    def expansion(self) -> str:
        """The value of `$…` or of a back-quoted command, or UNKNOWN. The commands inside it are commands like the others."""
        s = self.s
        if s[self.i] == "`":
            m = re.compile(r"((?:[^`\\]|\\.)*)`?", re.S).match(s, self.i + 1)
            self.i = m.end()
            return self.said(self.inside(re.sub(r"\\([`\\$])", r"\1", m.group(1))))
        if s.startswith("$((", self.i) and self.arithmetic(self.i + 3):
            return UNKNOWN
        if s.startswith("$[", self.i):   # the old way to write the same
            self.i += 2
            while self.i < len(s) and s[self.i] != "]":
                if s[self.i] in "$`":
                    self.expansion()
                else:
                    self.i += 1
            self.i += 1
            return UNKNOWN
        if s.startswith("$(", self.i):
            self.i += 2
            return self.said(self.read(closing=True))
        if s.startswith("${", self.i):
            level, start = 0, self.i + 2
            while self.i < len(s):
                level += {"{": 1, "}": -1}.get(s[self.i], 0)
                self.i += 1
                if s[self.i - 1] == "}" and not level:
                    break
            name = s[start:self.i - 1]
            if not re.fullmatch(r"\w+", name):
                self.inside(name)
            return self.vars.get(name, UNKNOWN)
        m = re.compile(r"\$(\w+|[@*#?$!-])").match(s, self.i)
        self.i = m.end() if m else self.i + 1
        return self.vars.get(m.group(1), UNKNOWN) if m else "$"

    def inside(self, text: str) -> list[Command]:
        sub = Reader(text, self.vars)
        sub.scope = self.scope + (next(COUNT),)
        got = sub.read()
        self.found += sub.found
        return got

    @staticmethod
    def said(commands: list[Command]) -> str:
        text = output(commands[0]) if len(commands) == 1 else None
        return UNKNOWN if text is None else text.rstrip("\n")

    def here_documents(self) -> None:
        for command, end, tabs, bare in self.later:
            lines = []
            while self.i < len(self.s):
                stop = self.s.find("\n", self.i)
                line = self.s[self.i:stop if stop >= 0 else len(self.s)]
                self.i += len(line) + 1
                line = line.lstrip("\t") if tabs else line
                if line == end:
                    break
                lines.append(line)
            else:
                self.unread()
            command.fed = "\n".join(lines)
            if bare and re.search(r"[$`]", command.fed):   # an unquoted end word: what is inside is expanded
                sub = Reader(command.fed.replace('"', '\\"') + '"', self.vars)
                sub.scope = self.scope + (next(COUNT),)
                command.fed = sub.quoted()
                self.found += sub.found
        self.later = []


def commands(text: str) -> list[Command]:
    reader = Reader(text)
    reader.read()
    return reader.found


def unescaped(m: re.Match) -> str:
    t = m.group(1)
    if t[0] in "xu" and len(t) > 1:
        return chr(int(t[1:], 16))
    return chr(int(t, 8) % 256) if t[0] in "01234567" else {"n": "\n", "t": "\t", "r": "\r"}.get(t, t)


def output(c: Command) -> str | None:
    """What a simple command prints, when it can be known: text, or the name of the file it shows."""
    prog, args = (Path(c.words[0]).name, c.words[1:]) if c.words else ("", [])
    if prog in ("echo", "printf"):
        return " ".join(a for a in args if a not in ("-n", "-e", "-ne", "%s", "%s\\n"))
    if prog == "cat" and not args:
        return fed(c)
    if prog == "cat" and not any(a.startswith("-") for a in args):
        return "\n".join(f"\0<{a}\0" for a in args)
    return None


def fed(c: Command) -> str | None:
    return c.fed if c.fed is not None else output(c.before) if c.before else None


def starts(words: list[str]) -> list[int]:
    return [n for n, w in enumerate(words) if Path(w).name.lower() in KNOWN or w[:1] == UNKNOWN or CODE.fullmatch(Path(w).name)]


def unwrapped(c: Command) -> list[Command]:
    """The command without what stands in front of it. After a wrapper (`env`, `timeout`…) the program can be any of the words, because an
    option or a variable can look like one too: each is judged, not only the first."""
    words, out = c.words, []
    while words and words[0] in KEYWORDS:
        words = words[1:]
    c.words = words
    prog = Path(words[0]).name if words else ""
    if prog not in WRAPPERS:
        return [c]
    if prog in ("env", "genv"):   # -S hands over several words in one
        for n, w in enumerate(words):
            m = re.match(r"(?:-[a-zA-Z0]*S|--split-string(?:=|$))(.*)$", w, re.S)
            if m:
                line = [m.group(1)] if m.group(1) else words[n + 1:n + 2]
                words = words[:n] + re.sub(r"[\"']", "", " ".join(line)).split() + words[n + 1 + (not m.group(1)):]
                break
    if prog in TAKE_A_LINE:
        out += [x for a in words[1:] if re.search(r"\s", a) for x in handed(c, a)]
    if prog in ("watch", "parallel"):   # they join their words and hand them to a shell
        out += handed(c, "command " + " ".join(words[1:]))
    at = starts(words[1:])
    if prog in ("xargs", "parallel"):
        given = fed(c) or UNKNOWN
        if UNKNOWN not in given:
            words = [w.replace("{}", given) for w in words]
        more = given.split()
        at += [len(words) - 1 + n for n in starts(more[:50])] if UNKNOWN not in given else []
        words = words + more
    for n in at:
        one = Command(c.before)
        one.words, one.fed, one.writes, one.sets = words[n + 1:], c.fed, c.writes, c.sets + words[1:n + 1]
        one.scope, one.op, one.then, one.maybe = c.scope, c.op, c.then, True
        out.append(one)
    return out or [c]


def handed(c: Command, text: str, here: bool = False) -> list[Command]:
    """The commands in a text that `c` runs: in a shell of its own, or `here`, in the same one."""
    out, inside = simple(text), c.scope if here else c.scope + (next(COUNT),)
    for x in out:
        x.scope, x.maybe = inside + x.scope, x.maybe or here
    return out


def simple(text: str) -> list[Command]:
    """The commands in a shell line that matter here, without what stands in front of them, and the ones handed to another shell."""
    out = []
    for c in [one for c in commands(text) for one in unwrapped(c)]:
        words = c.words
        out.append(c)
        if not words:
            continue
        prog = Path(words[0]).name
        shown = fed(c) if prog == "tee" else output(c)
        if prog == "eval":
            out += handed(c, " ".join(words[1:]), here=True)
        elif prog in ("alias", "trap"):
            out += [x for a in words[1:] for x in handed(c, re.sub(r"^\w+=", "", a) if prog == "alias" else a)]
        elif prog in SHELLS:
            code = [a for a in words[1:] if re.search(r"\s", a)]
            piped = fed(c)
            for t in code or ([piped] if piped else []):
                out += handed(c, t)
        elif shown and any(re.search(r"(^|/)[^./]+$|\.(ba|z)?sh$", w) for w in c.writes + (words[1:] if prog == "tee" else [])):
            out += handed(c, shown)   # a script written here and run a moment later
    return out


def placed(found: list[Command], cwd: Path) -> list[tuple[Command, Path]]:
    """Each command with the folder it runs in, or with every folder that is possible when that is not sure."""
    at, after, seen, out = {(): [cwd]}, {}, [cwd], []
    for c in found:
        if c.scope not in at:
            at[c.scope] = next(at[c.scope[:n]] for n in range(len(c.scope) - 1, -1, -1) if c.scope[:n] in at)
        if c.op != "&&" and c.scope in after:
            at[c.scope] = after.pop(c.scope)
        here = at[c.scope]
        out += [(c, p) for p in here]
        prog = Path(c.words[0]).name if c.words else ""
        if prog not in ("cd", "pushd", "popd"):
            continue
        args, i = c.words[1:], 0
        while i < len(args) and args[i].startswith("-") and args[i] not in ("-", "--"):
            i += 1
        options, to = args[:i], args[i + (args[i:i + 1] == ["--"]):]
        # `pushd -n` stays where it is, and with an option that it does not know so does `cd`
        known = all(re.fullmatch("-[LPe@]+", x) for x in options) if prog == "cd" else prog == "pushd" and not options
        if not known and len(to) == 1:
            there = [*here, *seen, *(p for p in (h / os.path.expanduser(to[0]) for h in here) if p.is_dir())] if UNKNOWN not in to[0] else [*here, *seen]
        elif len(to) == 1 and (to[0] != "-" or "--" in args) and not (prog == "pushd" and re.fullmatch(r"\+\d+", to[0])) and UNKNOWN not in to[0]:
            there = [p / os.path.expanduser(to[0]) for p in here]
            there = [p for p in there if p.is_dir()]
            if not there:
                continue   # it fails, or the folder is made by this same command: what follows is judged where it was
        else:
            there = seen
        seen = list(dict.fromkeys([*seen, *there]))
        both = list(dict.fromkeys([*there, *here]))
        if c.maybe or c.op in ("||", "|") or c.then in ("|", "&"):
            at[c.scope] = both
        else:
            at[c.scope] = there
            if c.op == "&&":   # what `&&` joins to it runs only if it did
                after[c.scope] = list(dict.fromkeys([*both, *after.get(c.scope, [])]))
    return out


def flags(args: list[str], short: str, long: tuple) -> tuple[list[str], dict[str, list[str]]]:
    """(the words that are not options, {option: its values}), as gh reads them. `short` and `long` are the options that take a value:
    without them the text of a message would be read as an option."""
    words, got, i = [], {}, 0
    while i < len(args):
        a, i = args[i], i + 1
        if a == "--":
            return words + args[i:], got
        if a.startswith("--"):
            name, eq, value = a[2:].partition("=")
            if not eq:
                value = "true"
                if name in long:
                    value, i = args[i] if i < len(args) else "", i + 1
            got.setdefault(name, []).append(value)
        elif a.startswith("-") and len(a) > 1:
            for n, letter in enumerate(a[1:], 2):
                if letter in short:
                    value = a[n:].removeprefix("=") if a[n:] else args[i] if i < len(args) else ""
                    i += not a[n:]
                    got.setdefault(letter, []).append(value)
                    break
                got.setdefault(letter, []).append("true")
        else:
            words.append(a)
    return words, got


def on(got: dict, *names: str) -> bool:
    return any(got[n][-1].lower() in ("true", "1", "t") for n in names if n in got)


def named(text: str) -> str:
    """owner/name out of what gh and an address accept, or "" when it cannot be told."""
    text = urllib.parse.unquote(text)
    if ".." in text:
        return ""
    m = re.search(r"/repos/([^/]+/[^/?#]+)", text) or re.search(r"^(?:repos/)([^/]+/[^/?#]+)", text) or \
        re.search(r"^(?:https?://|ssh://)?(?:[\w.-]*@)?[\w.-]+\.[a-z]+(?::\d+)?[/:]([^/]+/[^/?#]+)", text) or re.fullmatch(r"([^/]+/[^/]+)", text)
    name = re.sub(r"\.git$", "", m.group(1)).lower() if m else ""
    return name if re.fullmatch(r"[\w.-]+/[\w.-]+", name) else ""


def another_repo(names: list[str], cwd: Path) -> bool:
    """Every repository the command names is known and is not this project's: this project's rules are not the ones for it. In doubt,
    it is this one."""
    home = Path(__file__).resolve().parents[2]
    try:
        url = git("remote", "get-url", "origin", cwd=home if (home / CONFIG).is_file() else cwd)
    except (CannotCheck, OSError):
        return False
    ours = re.search(r"([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
    names = [named(n) for n in names]
    return bool(ours and names and all(names)) and ours.group(1).lower() not in names


def route(address: str) -> str:
    """The path of an API address, the way the server reads it; UNKNOWN where a variable stands."""
    path = FROM_FILE.sub(UNKNOWN, address)
    for _ in range(2):
        path = urllib.parse.unquote(path)
    path = re.sub(r"^https?://[^/\0]*", "", re.split(r"[?#]", path)[0])
    parts: list[str] = []
    for p in path.lower().split("/"):
        if p == "..":
            parts = parts[:-1]
        elif p not in ("", "."):
            parts.append(p)
    return "/".join(parts)


def may_be_merge(path: str) -> bool:
    merges = r"(.*/)?pulls/[^/]+/(\S*auto_)?merge"
    if UNKNOWN not in path:
        return bool(re.fullmatch(merges, path))
    whole = path.split("/")
    base = whole[:3] if whole[0] == "repos" and len(whole) > 2 and UNKNOWN not in "".join(whole[:3]) else ["repos", "o", "r"]
    shape = ".*".join(re.escape(x) for x in path.split(UNKNOWN))
    return any(re.fullmatch(shape, "/".join([*base, "pulls", n, last])) for n in ["1", *re.findall(r"\d+", path)] for last in ("merge", "auto_merge"))


MUTATIONS = re.compile(r"mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch|updateRefs?\b|"
                       r"(update|delete)(RepositoryRuleset|BranchProtectionRule)")


def query_reason(texts: list[str | None], cwd: Path, written: list[str], through: str) -> str | None:
    """A GraphQL request is read before it leaves, wherever its text is. One that cannot be read does not leave."""
    unread = ("this GraphQL request cannot be read before it runs, so it could be a merge: write the query in the command, or in a file "
              "made in an earlier one.")
    for t in texts:
        if t is None:
            return unread
        for name in FROM_FILE.findall(t):
            try:
                if UNKNOWN in name or Path(name).name in {Path(w).name for w in written}:
                    return unread
                t += (cwd / name).read_text(encoding="utf-8")
            except (OSError, ValueError):
                return unread
        t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), FROM_FILE.sub("", t))
        if MUTATIONS.search(t):
            return through
        code = t if t.lstrip().startswith('{"') else re.sub(r'"(\\.|[^"\\])*"', "", t)   # a value in quotes is not an operation
        if UNKNOWN in code and ("{" not in code or "mutation" in code or code.lstrip()[0] == UNKNOWN or code is t):
            return unread
    return None


def gh_reasons(c: Command, args: list[str], cwd: Path, written: list[str], through: str, sure: bool) -> list[str]:
    no: list[str] = []
    # gh finds its subcommand past options it does not know yet, and then takes the word after each for its value
    eager = [a for n, a in enumerate(args) if not a.startswith("-") and not (n and re.match(r"-[^=]*$", args[n - 1]))]
    ways = [(w + ["", ""])[:2] for w in (flags(args, "R", ("repo", "hostname"))[0], eager)]
    group, sub = next((w for w in ways if w[0] == "api" or (w[0] == "pr" and w[1] in ("merge", UNKNOWN))), ways[0])
    if group == "api":
        words, got = flags(args, "XHfFqtp", ("method", "header", "raw-field", "field", "input", "jq", "template", "preview", "cache", "hostname"))
        address = (words + ["", UNKNOWN])[1]
        path = route(address)
        fields = [x for n in ("f", "F", "field", "raw-field") for x in got.get(n, [])]
        method = [*got.get("X", []), *got.get("method", [])]
        method = [m.upper() for m in method] or ["POST" if fields or "input" in got else "GET"]
        write = any(m not in ("GET", "HEAD") for m in method)
        stdin = fed(c)
        if path.split("/")[-1] == "graphql" or (UNKNOWN in path and any(x.startswith("query=") for x in fields)):
            texts: list[str | None] = [stdin if x == "-" else f"\0<{x}\0" for x in got.get("input", [])]
            texts += [x[6:] for n in ("f", "raw-field") for x in got.get(n, []) if x.startswith("query=")]
            for x in (x[6:] for n in ("F", "field") for x in got.get(n, []) if x.startswith("query=")):
                texts.append(stdin if x == "@-" else f"\0<{x[1:]}\0" if x.startswith("@") else x)
            no += filter(None, [query_reason(texts, cwd, written, through)])
        elif write and any(m != "DELETE" for m in method) and may_be_merge(path):
            if not another_repo([path], cwd):
                no.append(through)
            elif not (any(x.startswith("sha=") and x != "sha=" for x in fields) and "merge_method=merge" in fields):
                no.append("merge with -f merge_method=merge -f sha=<the commit you checked>.")
        elif write and re.search(r"(^|/)(rulesets|protection|git/refs|merges)(/|$)", path):
            no.append("the rules and the refs are not changed through the API by an agent.")
    elif group == "pr" and (sub == "merge" or sub[:1] == UNKNOWN):
        words, got = flags(args, "tbFAR", ("subject", "body", "body-file", "author-email", "match-head-commit", "repo", "hostname"))
        if on(got, "help", "h"):
            return []
        if on(got, "admin"):
            no.append("--admin merges past the rules. Wait for the checks and the review.")
        if on(got, "squash", "s", "rebase", "r"):
            no.append("merge with --merge: a squash or rebase breaks the ancestry the back-merge relies on.")
        if not on(got, "disable-auto"):
            if not another_repo([*got.get("R", []), *got.get("repo", []), *(w for w in words[2:] if re.match(r"https?://[^/]+/[^/]+/[^/]+/pull/", w))], cwd):
                no.append(through)
            elif not got.get("match-head-commit"):
                no.append("name the commit you checked: --match-head-commit <sha>.")
    elif group == "alias" and (sub == "import" or (sub == "set" and re.search(r"merge|api|!|\0", " ".join(args)))):
        no.append("no alias for a merge or an API call: a short name hides what runs.")
    elif group == "repo" and sub == "edit":
        no.append("repository settings are the user's to change.")
    return no if sure or group in ("api", "pr") else []


def web_reasons(c: Command, args: list[str], cwd: Path, written: list[str], through: str) -> list[str]:
    methods, body = [], False
    for n, a in enumerate(args):
        m = re.match(r"(?:-[a-zA-Z]*?X|--request|--method)(?:=|$)?(.*)$", a, re.S)
        if m and (a[1:2] != "-" or re.match(r"--(request|method)(=|$)", a)):
            methods.append((m.group(1) or (args + [""] * 2)[n + 1]).upper())
        body = body or bool(re.match(r"-[a-zA-Z]*[TK]|--(upload-file|config)\b", a)) or a.upper() == "PUT"
    write = body or any(m not in ("GET", "HEAD", "DELETE") for m in methods)
    for a in (re.sub(r"^--url=", "", a) for a in args):
        path = route(a)
        if write and may_be_merge(path) and re.search(r"github|pulls|merge", a, re.I) and not another_repo([path], cwd):
            return [through]
        if re.search(r"github[^/]*/(api/)?graphql", a, re.I):
            files = [f"\0<{m}\0" for x in args for m in re.findall(r"^(?:-d|--data[\w-]*=|--json=)?@(.+)$", x) if m != "-"]
            texts: list[str | None] = [*args, *files] + ([fed(c)] if any(x.endswith("@-") for x in args) else [])
            return list(filter(None, [query_reason([t for t in texts if t != UNKNOWN], cwd, written, through)]))
    return []


def hook_reasons(payload: dict, cfg: dict) -> list[str]:
    tool, data = payload.get("tool_name", ""), payload.get("tool_input") or {}
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = str(data.get("file_path") or data.get("notebook_path") or "")
        if ENFORCEMENT.search(path):
            return [f"{path} is part of the git-flow enforcement: the user changes it, not an agent."]
        return []
    no: list[str] = []
    cwd = Path(payload.get("cwd") or ".")
    through = (f"an agent merges only with: python3 {SCRIPT} merge --repo <owner/name> --pr <n>. It checks and merges in one step. "
               "If it refuses, the pull request is not merged another way.")
    if re.fullmatch(MERGE_TOOLS, tool):
        name = tool.rpartition("__")[2].lower()
        if not re.search(r"pull|pr(_|$)|auto_?merge", name) or re.match(r"(get|list|read|check|search|disable)", name):
            return []
        return [] if another_repo([f"{data.get('owner') or ''}/{data.get('repo') or ''}"], cwd) else [through]
    if tool != "Bash":
        return []
    found = simple(str(data.get("command", "")))
    written = [w for c in found for w in c.writes + (c.words[1:] if c.words[:1] and Path(c.words[0]).name in ("tee", "cp", "mv") else [])]
    if any(ENFORCEMENT.search(w) for w in written):
        no.append("those files are the git-flow enforcement: the user changes them, not an agent.")
    for c, cwd in placed(found, cwd):
        if any(re.match(r"GIT_CONFIG\w*=.*core\.hookspath", x, re.I | re.S) for x in c.sets + c.words):
            no.append("core.hooksPath is not overridden: the hooks are part of the flow.")
        if not c.words:
            continue
        w = c.words
        if w[0] == UNREAD:
            no.append("a here-document in this command has no line that ends it, so what follows cannot be judged: close it.")
            continue
        prog, args = Path(w[0]).name.lower().removesuffix(".exe"), w[1:]
        if prog == "git":
            where = cwd
            while args and args[0].startswith("-"):
                if args[0] == "-C" and len(args) > 1:
                    where = where / args[1]
                setting = args[0].partition("=")[2] or (args + [""])[1] if re.match(r"-c$|--config-env(=|$)", args[0]) else ""
                if setting.lower().startswith("alias."):
                    no.append("no alias inside a command: a short name hides what runs.")
                if setting.lower().startswith("core.hookspath"):
                    no.append("core.hooksPath is not overridden: the hooks are part of the flow.")
                args = args[2:] if args[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source") else args[1:]
            if not args:
                continue
            sub, rest = args[0], args[1:]
            if "--no-verify" in rest or (sub == "commit" and any(re.fullmatch(r"-[a-zA-Z]*n[a-zA-Z]*", a) and
                                                                 not a.startswith("-m") for a in rest)):
                no.append("--no-verify skips the checks: fix what they report.")
            if sub == "config" and any(a.lower() == "core.hookspath" for a in rest) and "--get" not in rest \
                    and ".githooks" not in rest:
                no.append("core.hooksPath is not changed by an agent.")
            try:
                current = git("symbolic-ref", "--short", "-q", "HEAD", cwd=where)
            except (CannotCheck, OSError, ValueError):
                current = ""
            if sub in ("commit", "merge", "cherry-pick", "revert", "rebase") and protected(current, cfg) and \
                    not {"--abort", "--quit", "--ff-only"} & set(rest):
                no.append(f"you are on {current}: no commits there. Start a branch from it (git switch -c …).")
            if sub == "push":
                pos = [a for a in rest if not a.startswith("-")][1:]
                if {"--mirror", "--all"} & set(rest):
                    no.append("push one branch by name, not --all or --mirror.")
                for spec in pos or ([current] if current else []):
                    src, _, dst = spec.lstrip("+").partition(":")
                    dst = (dst or src).replace("refs/heads/", "", 1)
                    dst = current if dst == "HEAD" else dst
                    k = kind(dst, cfg)
                    gone = "--delete" in rest or "-d" in rest or (":" in spec and not src)
                    if k in ("main", "develop") or (k in ("release", "support") and (
                            spec.startswith("+") or any(a.startswith(("--force", "-f")) for a in rest))) or \
                            (k == "support" and gone):
                        no.append(f"{dst} changes only through a pull request: no push, force-push or delete.")
        elif prog in ("gh", "hub") or w[0] == UNKNOWN:
            no += gh_reasons(c, args, cwd, written, through, w[0] != UNKNOWN)
        elif prog in WEB:
            no += web_reasons(c, args, cwd, written, through)
        elif CODE.fullmatch(prog) and not any(a.endswith("gitflow.py") for a in args):
            code = " ".join([a for a in args if re.search(r"[\s(]", a)] + [c.fed or ""])
            if re.search(r"request|urllib|http|fetch|subprocess|system|exec|spawn", code) and \
                    re.search(r"pulls/.{1,80}?/merge\b|mergePullRequest|enablePullRequestAutoMerge|\bpr\b\W{1,10}merge\b", code):
                no.append(through)
        elif w[0].endswith("gitflow.py") or any(a.endswith("gitflow.py") for a in args):
            apply = any(len(a) > 3 and "--apply".startswith(a) for a in args)   # argparse takes a shortened option
            if apply and cfg.get("protections") != "agent":
                no.append("protect --apply changes the repository's rules, and here the user kept that step: give them "
                          "the command.")
            elif apply and "--agent" not in args:
                no.append("add --agent: it applies the rules only as merged, and never loosens them.")
        if prog in ("rm", "mv", "sed", "tee", "cp", "truncate") and any(ENFORCEMENT.search(a) for a in args):
            no.append("those files are the git-flow enforcement: the user changes them, not an agent.")
    return list(dict.fromkeys(no))


def judged(payload: dict, cfg: dict, seconds: float = 7) -> list[str]:
    """`hook_reasons`, and a no when it breaks or does not end: an older Claude Code runs the
    command when its hook fails or passes ten seconds."""
    def late() -> None:
        print("git-flow: this command takes too long to read. Write it in a simpler way.", file=sys.stderr, flush=True)
        os._exit(2)
    clock = threading.Timer(seconds, late)
    clock.daemon = True
    clock.start()
    try:
        return hook_reasons(payload, cfg)
    except Exception as e:
        return [f"this command could not be read ({type(e).__name__}). Write it in a simpler way."]
    finally:
        clock.cancel()


# --- the wall: GitHub rulesets ----------------------------------------------------------------------------

def rulesets(cfg: dict) -> list[dict]:
    n = int(cfg["approvals"])

    def branch(name: str, refs: list[str], check: str, strict: bool, keep: bool) -> dict:
        rules = [
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "allowed_merge_methods": ["merge"], "required_approving_review_count": n,
                "dismiss_stale_reviews_on_push": n > 0, "require_last_push_approval": n > 0,
                "require_code_owner_review": n > 0, "required_review_thread_resolution": True}},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": strict, "do_not_enforce_on_create": True,
                "required_status_checks": [{"context": c, "integration_id": ACTIONS_APP_ID}
                                           for c in [f"git-flow ({check})", *cfg.get("required_checks", [])]]}},
        ]
        if keep:
            rules.insert(0, {"type": "deletion"})
        return {"name": RULESET + name, "target": "branch", "enforcement": "active", "bypass_actors": [],
                "conditions": {"ref_name": {"include": [f"refs/heads/{r}" for r in refs], "exclude": []}},
                "rules": rules}

    return [
        branch("main", [cfg["main"]], cfg["main"], True, True),
        branch("develop", [cfg["develop"]], cfg["develop"], False, True),
        branch("release", ["release/**/*", "release/*"], "release", True, False),
        branch("support", ["support/**/*", "support/*"], "support", True, True),
        {"name": RULESET + "tags", "target": "tag", "enforcement": "active", "bypass_actors": [],
         "conditions": {"ref_name": {"include": [f"refs/tags/{cfg['tag_prefix']}*"], "exclude": []}},
         "rules": [{"type": "deletion"}, {"type": "update"}, {"type": "non_fast_forward"}]},
    ]


def gh(path: str, method: str = "GET", body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path] + (["--input", "-"] if body is not None else [])
    try:
        r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    except FileNotFoundError:
        raise CannotCheck("the gh CLI is not installed") from None
    if r.returncode and re.search(r"upgrade to github|make this repository public", r.stdout + r.stderr, re.I):
        raise NotOnThisPlan("private repository on the free plan: GitHub does not enforce rules here, so git-flow is a "
                            "CONVENTION. The checks run and turn red, the hooks and `ready` stop the agents, the audit "
                            "reports what slipped through; GitHub blocks no push and no merge. Tell the user.")
    if r.returncode:
        raise CannotCheck(f"gh api {method} {path}: {(r.stderr or r.stdout).strip()[:300]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def compare(want: list[dict], have: list[dict]) -> list[str]:
    """What the live rulesets lack. Extra strictness is fine."""
    out, by_name = [], {h.get("name"): h for h in have}
    for w in want:
        h = by_name.get(w["name"])
        if h is None:
            out.append(f"ruleset '{w['name']}' does not exist")
            continue
        if h.get("enforcement") != "active":
            out.append(f"'{w['name']}' is {h.get('enforcement')}, not active")
        if "bypass_actors" not in h:
            out.append(f"'{w['name']}': bypass list not visible to this token — not checked")
        elif h["bypass_actors"]:
            out.append(f"'{w['name']}' can be bypassed by {len(h['bypass_actors'])} actor(s): that is the shortcut")
        cond = (h.get("conditions") or {}).get("ref_name") or {}
        if not set(w["conditions"]["ref_name"]["include"]) <= set(cond.get("include") or []) or cond.get("exclude"):
            out.append(f"'{w['name']}' does not cover {', '.join(w['conditions']['ref_name']['include'])}")
        rules = {r["type"]: r.get("parameters") or {} for r in h.get("rules") or []}
        for r in w["rules"]:
            t, p = r["type"], r.get("parameters") or {}
            if t not in rules:
                out.append(f"'{w['name']}' lacks the {t} rule")
                continue
            got = rules[t]
            if t == "pull_request":
                if set(got.get("allowed_merge_methods") or ["merge", "squash", "rebase"]) != {"merge"}:
                    out.append(f"'{w['name']}' allows squash or rebase merges")
                if got.get("required_approving_review_count", 0) < p.get("required_approving_review_count", 0):
                    out.append(f"'{w['name']}' requires fewer than {p['required_approving_review_count']} approval(s)")
                for k in ("dismiss_stale_reviews_on_push", "require_last_push_approval", "require_code_owner_review",
                          "required_review_thread_resolution"):
                    if p.get(k) and not got.get(k):
                        out.append(f"'{w['name']}': {k} is off")
            if t == "required_status_checks":
                live = {(c["context"], c.get("integration_id")) for c in got.get("required_status_checks") or []}
                for c in p.get("required_status_checks") or []:
                    if (c["context"], c.get("integration_id")) not in live:
                        out.append(f"'{w['name']}' does not require '{c['context']}' from GitHub Actions")
                if p.get("strict_required_status_checks_policy") and not got.get("strict_required_status_checks_policy"):
                    out.append(f"'{w['name']}' accepts a branch that is behind its base")
    return out


BOTH = (f"GitHub can hold the rules on this repository, and checks_here in {CONFIG} takes the gate off pull requests into the integration branch: its rule would "
        "wait for a check that never starts. checks_here is for a plan without rules: take it out, run `setup` again, and merge that first")


def verify(repo: str, cfg: dict) -> list[str]:
    """What is not as it must be. NotOnThisPlan only when everything the plan offers is in place."""
    info = gh(f"repos/{repo}")
    out = [f"repository setting {k} is {info.get(k, 'not visible to this token')}, not {v}: `protect --apply` sets it"
           for k, v in settings(repo, cfg).items()]
    if info.get("default_branch") != cfg["develop"]:
        out.append(f"with {info.get('default_branch')} as default branch, new pull requests point at the wrong base and "
                   f"'Closes #n' does nothing on {cfg['develop']}")
    if why := asleep(repo):   # on every plan: where GitHub enforces nothing, the checks are all there is
        out.append(pay(why, bool(cfg.get("checks_here") and info.get("private"))))
    try:
        have = [gh(f"repos/{repo}/rulesets/{r['id']}") for r in gh(f"repos/{repo}/rulesets?per_page=100")]
    except NotOnThisPlan:
        if out:
            return out
        raise
    out += compare(rulesets(cfg), have)
    if cfg.get("checks_here"):
        out.append(BOTH)
    state = gate_state(repo)
    if state != "ran" and not why:
        out.append("the gate has not run on a pull request yet: open the throwaway one, then verify again"
                   if state == "never" else "GitHub does not start the gate, so its required check never reports and "
                   "every pull request is stuck: fix the workflow")
    return out


def enforceable(repo: str) -> str:
    """Raises NotOnThisPlan when GitHub has no rules for this repository."""
    if not gh(f"repos/{repo}").get("private"):
        return "public repository: GitHub enforces the rules on every plan"
    gh(f"repos/{repo}/rulesets?per_page=1")
    return "private repository, and GitHub offers it rulesets: `verify` after `protect --apply` is the proof"


# Names that suggest one of the subjects the user keeps. A name proves nothing, so whoever read the diff may answer
# --harmless; a migration does change the database, so that one always waits for the user.
MIGRATION = re.compile(r"(^|/)(migrations?|drizzle)/|\.sql$", re.I)
SENSITIVE = {
    "money": re.compile(r"payment|checkout|billing|invoice|stripe|pric(e|ing)|discount|coupon|refund|subscription", re.I),
    "personal data or access": re.compile(r"auth(?!or)|login|sign-?(in|up)|session|permission|role|middleware|account|"
                                          r"profile|customer|consent|privacy|gdpr", re.I),
    "the database": re.compile(r"schema|migrat|webhook|(^|/)(db|database)/", re.I),
}


def changed(repo: str, pr: dict) -> list[dict]:
    number, total = pr["number"], pr.get("changed_files", 0)
    files, page = gh(f"repos/{repo}/pulls/{number}/files?per_page=100"), 2
    while len(files) < total and page <= 30:
        files, page = files + gh(f"repos/{repo}/pulls/{number}/files?per_page=100&page={page}"), page + 1
    if total > len(files):
        raise CannotCheck(f"#{number} changes more files than GitHub lists")
    return files


def some(names: list[str]) -> str:
    return f"{', '.join(names[:3])}{'…' if len(names) > 3 else ''}"


def users_call(repo: str, number: int, cfg: dict, pr: dict | None = None, by_permission: bool = False) -> tuple[list[str], list[str]]:
    """(what only the user can say yes to, what an agent may settle by reading the diff). It sees names, not meaning:
    a product rule changed in a plain file is for the agent to recognise. `by_permission`: `beyond` answers for `limits`, and there none can be settled."""
    pr = {"number": number, **(pr or gh(f"repos/{repo}/pulls/{number}"))}
    base, head = pr["base"]["ref"], pr["head"]
    k, must, look = kind(base, cfg), [], []
    if k in ("main", "support"):
        serious = "" if not (head.get("ref") or "").startswith("release/") else (
            " No serious bug may be open: `triage.py blockers` of bug-triage says it (release-readiness.md).")
        return [f"it goes into {base}: that is a release.{serious}"], []
    if k not in ("develop", "release"):
        return [], []
    if ((head.get("repo") or {}).get("full_name") or "").lower() != repo.lower():
        must.append("it comes from a fork: somebody else's code.")
    elif head["ref"].startswith("backmerge/"):
        return [], []  # already approved with its release
    if cfg.get("merges", "agent") != "agent":
        must.append(f"{CONFIG} says that the user approves every merge.")
    files = changed(repo, pr)
    names = sorted({n for f in files for n in (f["filename"], f.get("previous_filename") or "") if n})
    moved = [n for n in names if MIGRATION.search(n)]
    if moved:
        must.append(f"it changes the database ({', '.join(moved[:3])}).")
    for what, pattern in SENSITIVE.items():
        hit = [n for n in names if n not in moved and pattern.search(n)]
        if hit:
            look.append(f"it may touch {what} ({some(hit)}).")
    # with a file of the enforcement in it, `ready` leaves the whole of it to the user, or it is an update identical to dev-flow's
    if not by_permission and not any(ENFORCEMENT.search(n) for n in names):
        # the measures of the screens stop nothing here: not read, so that a file nobody can read does not stop it either
        found, before = limits(repo, cfg, pr, [f for f in files if f["filename"] != BOARD_CHECKS], strict=False)
        obeyed = found.pop(OBEY)
        ours = [n for n in obeyed if from_dev_flow(repo, n, before, head["sha"])]
        if theirs := [n for n in obeyed if n not in ours]:
            must.append(f"{OBEY} ({some(theirs)}).")
        if ours:
            look.append(f"it changes only dev-flow's sections for the agents, its copy of a script, or the manual for trying the app ({some(ours)}): harmless only if it is what dev-flow's script writes, or how the app is tried.")
        found[MEANT] = [n for n in found[MEANT] if PAPER_OF_RULES.search(n)]   # the rest of `.workflow/` is the state of the work: nearly every pull request writes it
        look += [f"{why} ({some(hit)})." for why, hit in found.items() if hit]
    runs = gh(f"repos/{repo}/commits/{head['sha']}/check-runs?per_page=100")["check_runs"]
    if not any(r.get("conclusion") == "success" and (r.get("app") or {}).get("id") == ACTIONS_APP_ID
               and not r["name"].startswith("git-flow") for r in runs):
        must.append(UNTESTED)
    return must, look


# --- what was built with nobody there, and the user's permission to merge it --------------------------------

CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+#(\d+)", re.I)
BUILD_MARK = re.compile(r"\A<!-- feature-build (\{.*?\}) -->")   # feature-build/scripts/build.py
# whatever the permission says, these are the user's: what judges a pull request, what agents obey, what the product is
MANUAL = re.compile(r"^\.claude/skills/verify-[\w-]+/features/[^/]+\.md$")   # how a feature is tried: every new one writes its page
CONTROLS = re.compile(
    r"^\.(github|husky|githooks|circleci)/|(^|/)(CODEOWNERS|Makefile|\.gitlab-ci\.yml|pytest\.ini|tox\.ini|pyproject\.toml|ruff\.toml|\.npmrc|pnpm-workspace\.yaml)$|"
    r"(^|/)tsconfig[\w.-]*\.json$|(^|/)\.?(eslint|oxlint|biome|prettier|stylelint|vitest|jest|playwright|cypress|turbo|nx|lefthook|commitlint|lint-?staged|knip|"
    r"dependency-cruiser|coderabbit|gitleaks|semgrep|codecov)(\.(config|conf|setup|workspace)[\w.-]*|rc[\w.-]*|ignore|\.(jsonc?|ya?ml|toml))$", re.I)
AGENTS = re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI|SKILL)(\.[\w-]+)?\.md$|(^|/)\.(claude|agents|codex|cursor|gemini|windsurf)/|(^|/)(\.mcp\.json|\.cursorrules|\.windsurfrules)$", re.I)
# what a second run of dev-flow's scripts writes again: their marked sections in the agents' file, the copy of registry-intake, the manual for trying the app
# A plain constant: registry-intake blocks a hook that compiles a computed text. In two pieces, or a skill scanner takes `system` for an order hidden in a comment
SECTIONS = re.compile(r"<!-- BEGIN:(git-flow|scrum-flow|registry-intake|design-system-lint|primitives-first) --" r">.*?<!-- END:\1 -->|"
                      r"<!-- (app-verification):start -->.*?<!-- \2:end -->", re.S)
COPIED = re.compile(r"^\.claude/(hooks/registry_intake\.py$|skills/verify-[\w-]+/)")
PAPER_OF_RULES = re.compile(r"(^|/)(PRD|PROJECT|CONTEXT)\.md$", re.I)
OBEY, MEANT = "it changes what agents obey", "it changes what the product is meant to do"
PRODUCT = re.compile(r"^\.workflow/|^docs/wireframes/|(^|/)(PRD|CONTEXT)\.md$", re.I)
TEST = re.compile(r"(^|/)(tests?|__tests__|e2e|specs?)/|\.(test|spec)\.\w+$|(^|/)test_[^/]+\.py$|_test\.\w+$", re.I)
OFF = re.compile(r"^\+.*(\b(it|test|describe)\.(skip|only|todo|fixme)\b|\bx(it|describe)\(|@pytest\.mark\.(skip|xfail)|unittest\.skip)", re.M)


# bug-fix/scripts/outcome.py, word for word, because this file stands alone in a project: a test keeps the two equal
BOARD_CHECKS, BOARDS = ".workflow/board-checks.json", "docs/wireframes/png/"
SHAPES = {"sha": r"[0-9a-f]{64}", "at": r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", "issue": r"\d{1,9}|[A-Z][A-Z0-9_]*-\d{1,9}", "page": r"(?:[\w.()\[\]@-]+/)*page\.(?:tsx?|jsx?|mdx)"}


def measured(before, after, files: list) -> bool:
    """Is a change to board-checks.json only what `board_check.py record` and `unbuilt` write for a screen: numbers, sums of files, dates? That file lies with
    the agents' instructions and holds none, and every screen that is built changes it. What the user decided (`waived`, `postponed`, `accepted`) may go when the
    screen is compared, and never come or change here; a board never moves. Anything this does not know is a no, and the user looks as before.
    The caller reads the two versions: a difference shows a few lines, and the screen that an exemption belongs to can be outside them."""
    def fits(x, shape: str) -> bool:
        return isinstance(x, str) and bool(re.fullmatch(SHAPES[shape], x, re.ASCII))

    def side(x) -> bool:
        return (isinstance(x, dict) and set(x) == {"board_sha256", "render_sha256", "delta_pct", "passed"} and fits(x["board_sha256"], "sha") and fits(x["render_sha256"], "sha")
                and type(x["delta_pct"]) in (int, float) and 0 <= x["delta_pct"] <= 100 and type(x["passed"]) is bool)

    def compared(x: dict) -> bool:
        return (set(x) == {"threshold", "checked_at", "desktop", "phone"} and type(x["threshold"]) in (int, float) and 0 <= x["threshold"] <= 2 and fits(x["checked_at"], "at")
                and all(side(x[v]) and (not x[v]["passed"] or x[v]["delta_pct"] <= x["threshold"] + 0.01) for v in ("desktop", "phone")))

    def later(x) -> bool:
        return (isinstance(x, dict) and set(x) - {"seal"} == {"issue", "page", "recorded_at"} and fits(x["issue"], "issue") and fits(x["page"], "page")
                and fits(x["recorded_at"], "at") and fits(x.get("seal", "0" * 64), "sha"))

    parts = [x.get(k, {}) if isinstance(x, dict) else None for x in (before, after) for k in ("screens", "boards")]
    if not all(isinstance(p, dict) and all(isinstance(e, dict) for e in p.values()) for p in parts) or any(f["filename"].startswith(BOARDS) for f in files):
        return False
    was, had, now, have = parts
    if {k: v for k, v in before.items() if k not in ("screens", "boards")} != {k: v for k, v in after.items() if k not in ("screens", "boards")}:
        return False
    for sid in {*was, *now, *had, *have}:
        old, new, board = was.get(sid, {}), now.get(sid, {}), have.get(sid)
        if not re.fullmatch(r"[A-Z]{1,3}\d{1,3}[a-z]?", sid, re.ASCII):
            return False
        if new != old:
            rest = {k: v for k, v in new.items() if k not in ("postponed", "waived", "unbuilt")}
            if any(k in new and new[k] != old.get(k) for k in ("postponed", "waived")) or rest and not compared(rest):
                return False
            if "unbuilt" in new and new["unbuilt"] != old.get("unbuilt") and (not later(new["unbuilt"]) or sid in had or "desktop" in old):
                return False
        known = had.get(sid) or ({v: old[v].get("board_sha256") for v in ("desktop", "phone")} if all(isinstance(old.get(v), dict) for v in ("desktop", "phone")) else None)
        if board != had.get(sid) and not (board and set(board) == {"desktop", "phone", "at"} and fits(board["at"], "at") and all(
                fits(board[v], "sha") and board[v] == (new.get(v) or {}).get("board_sha256") and (not known or known.get(v) == board[v]) for v in ("desktop", "phone"))):
            return False
        if "desktop" in new and new != old and not board:
            return False
    return True


def pages(path: str) -> list[dict]:
    out, page = [], 1
    while True:
        got = gh(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        out += got
        if len(got) < 100:
            return out
        page += 1


def writer(repo: str, said: dict, known: dict) -> bool:
    """Can who wrote this write to the repository? As `can_write` of scrum/scripts/flow.py: the project's own workflow counts."""
    who, role = (said.get("user") or {}).get("login") or "", said.get("author_association")
    if who not in known:
        known[who] = who == "github-actions[bot]" or role == "OWNER" or (role in ("MEMBER", "COLLABORATOR") and gh(
            f"repos/{repo}/collaborators/{who}/permission")["permission"] in ("admin", "write"))
    return known[who]


def marks(repo: str, number: int) -> list[tuple[dict, dict]]:
    """(comment, what `feature-build` recorded in it), oldest first, whoever wrote it."""
    out = []
    for c in pages(f"repos/{repo}/issues/{number}/comments"):
        if m := BUILD_MARK.match(c.get("body") or ""):
            try:
                state = json.loads(m.group(1))
            except ValueError:
                continue
            if isinstance(state, dict):
                out.append((c, state))
    return out


def built(repo: str, number: int, pr: dict) -> dict | None:
    """What `feature-build` wrote about this pull request and the issue it closes; None when it did not build it. Here any author is believed: a comment
    can only make a merge ask for more."""
    read = [x for x in marks(repo, number) if x[1].get("kind") == "review"]
    held = {}
    for n in sorted({int(x) for x in CLOSES.findall(pr.get("body") or "")}):
        said = marks(repo, n)
        last = [s["kind"] for _, s in said if s.get("kind") in ("claim", "stopped", "dropped")][-1:]
        if last == ["claim"]:
            held[n] = said
    return {"read": read, "issues": held} if read or held else None


def text_at(repo: str, path: str, ref: str) -> str | None:
    """A file on GitHub at that commit or branch; None when it is not there."""
    try:
        got = gh(f"repos/{repo}/contents/{urllib.parse.quote(path)}?ref={urllib.parse.quote(ref, safe='')}")
    except CannotCheck as e:
        if "404" in str(e):
            return None
        raise
    if not isinstance(got, dict) or not isinstance(got.get("content"), str) or got.get("encoding") == "none":   # a folder, a link to another repository, or too big
        raise CannotCheck(f"{path} cannot be read: GitHub does not give its text")
    try:
        return base64.b64decode(got["content"]).decode()
    except ValueError as e:
        raise CannotCheck(f"{path} cannot be read: {e}") from e


def json_at(repo: str, path: str, ref: str, strict: bool = True) -> dict | None:
    """A JSON object on GitHub at that commit or branch, each name in it once (`strict`); None when it is not there."""
    def once(pairs: list) -> dict:
        if strict and len(dict(pairs)) != len(pairs):
            raise ValueError("a name is there twice")
        return dict(pairs)
    if (text := text_at(repo, path, ref)) is None:
        return None
    try:
        out = json.loads(text, object_pairs_hook=once)
    except (ValueError, RecursionError) as e:
        raise CannotCheck(f"{path} cannot be read: {e}") from e
    if not isinstance(out, dict):
        raise CannotCheck(f"{path} is not an object")
    return out


def permission(repo: str, cfg: dict) -> tuple[dict | None, str]:
    """(the user's permission as it is on GitHub, why there is none that counts). Never from this folder, nor from the pull request: a person has to have
    merged the one that brought it. Only the words, what they answered and the date are in it: a limit written there changes nothing here."""
    d = cfg["develop"]
    got = json_at(repo, PERMISSION, d)
    if got is None:
        return None, f"no permission of the user is recorded ({PERMISSION} on {d})."
    words = [got.get(k) for k in ("user_said", "asked", "said_on")]
    if not all(isinstance(w, str) and w.strip() for w in words) or set(got) - {"user_said", "asked", "said_on"}:
        return None, f"{PERMISSION} holds the user's words, what they answered and the date, and nothing else: as it is, it counts for nothing."
    try:
        late = dt.date.fromisoformat(got["said_on"]) > dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)   # it is tomorrow already somewhere
    except ValueError:
        late = True
    if late:
        return None, f"the date in {PERMISSION} is not one on which the user can have said it."
    try:
        gh(f"repos/{repo}/git/ref/heads/{SUSPENDED}")
        return None, f"the user is taking the permission back: the branch {SUSPENDED} exists."
    except CannotCheck as e:
        if "404" not in str(e):
            raise
    last = gh(f"repos/{repo}/commits?path={PERMISSION}&sha={urllib.parse.quote(d, safe='')}&per_page=1")
    brought = [p for p in gh(f"repos/{repo}/commits/{last[0]['sha']}/pulls") if p.get("merged_at") and p["base"]["ref"] == d] if last else []
    by = (gh(f"repos/{repo}/pulls/{brought[0]['number']}").get("merged_by") or {}) if brought else {}
    if by.get("type") != "User":
        return None, f"no person merged {PERMISSION} into {d} with a pull request: it is not the user's permission."
    return got, ""


def limits(repo: str, cfg: dict, pr: dict, files: list[dict], strict: bool = True) -> tuple[dict[str, list[str]], str]:
    """(what it changes that is not ordinary work, and in which files; the commit it starts from). One list for every merge: with the user's permission each of these
    is theirs (`beyond`); without it `users_call` says which ones are, and which an agent settles by reading. Not `strict`: a name written twice in package.json,
    which npm accepts, does not stop every ordinary merge."""
    sha = pr["head"]["sha"]
    names = sorted({n for f in files for n in (f["filename"], f.get("previous_filename") or "") if n})
    before = gh(f"repos/{repo}/compare/{urllib.parse.quote(pr['base']['ref'], safe='')}...{sha}")["merge_base_commit"]["sha"]
    run = [*((json_at(repo, "package.json", before, strict) or {}).get("scripts") or {}).values(), *((cfg.get("checks_here") or {}).get("run") or [])]
    called = {w.removeprefix("./") for line in run for w in re.split(r"[\s'\"=;&|()]+", str(line))}
    # every screen that is built writes its measures there: only those, and no exemption
    numbers = BOARD_CHECKS in names and not any(f["filename"] == BOARD_CHECKS and f.get("status") not in ("added", "modified") or f.get("previous_filename") == BOARD_CHECKS
                                                for f in files) and measured(json_at(repo, BOARD_CHECKS, before) or {}, json_at(repo, BOARD_CHECKS, sha), files)

    def rest(of: dict | None) -> dict:   # the packages it uses are ordinary work; its commands and the settings of its tools are not
        return {k: v for k, v in (of or {}).items() if k not in ("dependencies", "devDependencies")}
    return {
        "it changes the checks": [n for n in names if CONTROLS.search(n) or ENFORCEMENT.search(n) or n in called],
        OBEY: [n for n in names if AGENTS.search(n) and not MANUAL.match(n)],
        MEANT: [n for n in names if PRODUCT.search(n) and not (n == BOARD_CHECKS and numbers)],
        "it takes tests away or turns them off": [
            f["filename"] for f in files if TEST.search(f["filename"]) and (f.get("status") == "removed" or OFF.search(f.get("patch") or ""))
            or TEST.search(f.get("previous_filename") or "") and not TEST.search(f["filename"])],
        "it changes the commands or the settings in package.json, which the checks use": [
            n for n in names if n.rpartition("/")[2] == "package.json" and (old := json_at(repo, n, before, strict)) is not None and rest(old) != rest(json_at(repo, n, sha, strict))],
    }, before


def from_dev_flow(repo: str, name: str, before: str, sha: str) -> bool:
    """Is a change to what agents obey only in what dev-flow's scripts write there? It sees the place, not the words: whoever reads the diff answers for them."""
    if COPIED.match(name):
        return True
    if not OBEYED.search(name):
        return False
    was, now = (text_at(repo, name, c) for c in (before, sha))
    if now is None or {m.groups() for m in SECTIONS.finditer(was or "")} - {m.groups() for m in SECTIONS.finditer(now)}:   # taken away, or one of the sections is
        return False
    return SECTIONS.sub("", was or "").split() == SECTIONS.sub("", now).split()


def beyond(repo: str, number: int, cfg: dict, pr: dict, work: dict) -> list[str]:
    """Why this pull request is outside the user's permission. What `ready` and `users_call` ask is asked all the same, by them."""
    sha, no, known = pr["head"]["sha"], [], {}
    if kind(pr["base"]["ref"], cfg) != "develop":
        return [f"the permission is for {cfg['develop']} only."]
    # written by the agent, finished, and read by a second one
    done = [(n, [(c, s) for c, s in said if writer(repo, c, known)]) for n, said in work["issues"].items()]
    if len(done) != 1:
        no.append("it has to close one issue, held by `feature-build`.")
    for n, said in done:
        since = max((i for i, (_, s) in enumerate(said) if s.get("kind") == "claim"), default=-1)
        if since < 0:
            no.append(f"nobody who can write here has taken #{n} with `feature-build`.")
            continue
        finished = [s for _, s in said[since:] if s.get("kind") in ("finished", "again")][-1:]
        if not finished or finished[0].get("kind") != "finished" or (finished[0].get("pr"), finished[0].get("sha")) != (number, sha):
            no.append(f"`build.py ready {number}` has not said that {sha[:7]} is finished.")
        elif finished[0].get("after_stage"):
            no.append(f"#{n} comes after the stage #{finished[0]['after_stage']}, which waits for the user's yes.")
        if said[since][1].get("proposals"):
            no.append(f"#{n} held choices that were only proposed, and whoever built it settled them.")
        if said[since][1].get("past_stage"):
            no.append(f"#{n} was begun past the stage #{said[since][1]['past_stage']}, which waits for the user's yes.")
        start = said[since][0].get("created_at") or ""
        read = [s for c, s in work["read"] if writer(repo, c, known) and (c.get("created_at") or "") >= start]
        if [s.get("verdict") for s in read if s.get("sha") == sha][-1:] != ["ok"]:
            no.append(f"no second agent said yes to {sha[:7]}.")
        if any(s.get("verdict") == "rules" for s in read):
            no.append("the second agent found a rule of the product that the user did not settle.")
    mine = {(pr.get("user") or {}).get("login"), "claude"} - {None}
    commits = pages(f"repos/{repo}/pulls/{number}/commits")
    if len(commits) != pr.get("commits", len(commits)):
        raise CannotCheck(f"#{number} has more commits than GitHub lists")
    if others := sorted({(c.get("author") or {}).get("login") or f"unknown to GitHub ({c['sha'][:7]})" for c in commits} - mine):
        no.append(f"not all of it was written by the agent: {', '.join(others[:3])}.")
    if security_said(repo, number, sha) != "success":   # also where the project turned the reading off: the permission asks for it
        no.append(f"'{SECURITY}' has not said yes to {sha[:7]}: `app-security`'s light review.")
    found, _ = limits(repo, cfg, pr, changed(repo, {"number": number, **pr}))
    return no + [f"{why} ({some(hit)})." for why, hit in found.items() if hit]


def permission_file(root: Path, on: bool, said: str, asked: str, day: str) -> str:
    """Written here, given by the user's merge: `ready` has no --yes for this folder, and `merge` refuses it to every agent."""
    if os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":
        raise SystemExit("refused: the user gives this permission or takes it back, and nobody is there now")
    cfg = load_config(root)
    if (had := installed_version(root / SCRIPT) if (root / SCRIPT).is_file() else 0) < 36:
        raise SystemExit(f"refused: the project's {SCRIPT} is version {had}, and the permission is known from 36. Update git-flow first, in a pull request of its own")
    path = confined(root, PERMISSION)
    if not on:
        path.unlink(missing_ok=True)
        return (f"{PERMISSION} is gone from this folder. Push it on the branch {SUSPENDED}: from that moment the permission does not count, for any agent. "
                f"Then the pull request into {cfg['develop']}, which the user merges; the branch goes after that")
    if not said.strip() or not asked.strip():
        raise SystemExit("--user-said and --asked are missing: the user's own words, and the question or the option they answered")
    try:
        if dt.date.fromisoformat(day) > dt.date.today():
            raise ValueError
    except ValueError:
        raise SystemExit(f"--said-on {day}: the day the user said it, YYYY-MM-DD, not after today") from None
    path.write_text(json.dumps({"user_said": said.strip(), "asked": asked.strip(), "said_on": day}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return (f"{PERMISSION} is written, and counts for nothing yet. Open a pull request into {cfg['develop']} with this file alone: the user reads their words there "
            "and presses Merge, no agent can")


OWN = "it changes the check that judges it"
ON_GITHUB = (".github/workflows/", ".github/actions/")
SKIPS = re.compile(r"\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|^[^\S\n]*skip-checks\s*:\s*true", re.I | re.M)   # GitHub's own words for it
UNTESTED = "no check has tested this code: the gate only reads branches."
NEVER = "never started on"
UNSTARTED = re.compile(r"The job was not started because\b")
UNPAID = "a payment of the account failed, or its spending limit is reached."   # ours, and not the words on the page: a job can write those itself


def unstarted(repo: str, run: dict) -> str | None:
    """Why GitHub never started this job: a payment that failed, a spending limit reached. The check is then red like one that failed, and nothing was
    tested. A job that did start has steps, whatever it says of itself. This changes only what is said, never a no into a yes."""
    if run.get("conclusion") != "failure" or (run.get("app") or {}).get("id") != ACTIONS_APP_ID or not (run.get("output") or {}).get("annotations_count"):
        return None
    try:
        if gh(f"repos/{repo}/actions/jobs/{run['id']}").get("steps"):
            return None
        notes = gh(f"repos/{repo}/check-runs/{run['id']}/annotations")
    except CannotCheck:
        return None   # it stays red
    return UNPAID if any(UNSTARTED.match(a.get("message") or "") for a in notes) else None


def not_green(repo: str, name: str, run: dict | None, sha: str) -> str:
    """Why this check is not a yes."""
    if run and (why := unstarted(repo, run)):
        return f"'{name}' {NEVER} {sha[:7]}. It says why: {why}"
    return f"'{name}' is {'missing' if run is None else run.get('conclusion') or run.get('status')} on {sha[:7]}."


def text_last(pr: dict, runs: list[dict], name: str) -> str | None:
    """The check is green and GitHub waits for it all the same: seen when the workflow's last run on the commit was for an edit of the text, and skipped."""
    def newest(rows: list[dict]) -> int:
        return max((int((r.get("check_suite") or {}).get("id") or 0) for r in rows), default=0)
    ours = [r for r in runs if (r.get("app") or {}).get("id") == ACTIONS_APP_ID]
    real = [r for r in ours if r["name"] == name]
    if pr.get("mergeable_state") != "blocked" or not real or newest([r for r in ours if "'only its text'" in r["name"]]) <= newest(real):
        return None
    return f"'{name}' is green, and GitHub waits for it: its last run was for an edit of the text, and was skipped. {DRAFT}"


DRAFT = "Make the pull request a draft, then ready again: the check runs, nothing else does"


def asleep(repo: str) -> str | None:
    """The same, when the last run of any workflow that ended here is one that GitHub never started."""
    try:
        ended = [r for r in gh(f"repos/{repo}/actions/runs?per_page=30")["workflow_runs"] if r.get("conclusion") in ("success", "failure")]
        if not ended or ended[0]["conclusion"] == "success":
            return None
        jobs = gh(f"repos/{repo}/actions/runs/{ended[0]['id']}/jobs?per_page=100")["jobs"]
        return next((why for j in jobs if j.get("conclusion") == "failure" and not j.get("steps")
                     and (why := unstarted(repo, gh(f"repos/{repo}/check-runs/{j['id']}")))), None)
    except CannotCheck:
        return None   # Actions are off, or not visible to this token: nothing is known


def pay(why: str, here: bool = False) -> str:
    if here:
        return (f"GitHub starts no check on this repository: {why} Work goes on into the integration branch, where `merge` runs the checks itself "
                "(`checks_here`). A release and the publish job wait until the owner of the account settles it: https://github.com/settings/billing")
    return (f"GitHub starts no check on this repository: {why} Until the owner of the account settles it (for a personal account, "
            "https://github.com/settings/billing) every pull request is refused, right ones too. Tell the user now, then re-run the checks")


def statuses(get, repo: str, number: int, sha: str) -> list[dict]:
    """The commit statuses, which older services write beside the checks. An agent's cloud session on a private repository may not read them: there GitHub's
    own verdict on the pull request counts, which includes them, and what was not read is said. Anything but a clean one is a no: a check that GitHub
    never started makes it say `unstable`, and a red status looks the same."""
    try:
        return get(f"repos/{repo}/commits/{sha}/status?per_page=100").get("statuses", [])
    except CannotCheck as e:
        if "not accessible by integration" not in str(e):
            raise
    pr = get(f"repos/{repo}/pulls/{number}")
    state = pr.get("mergeable_state") or "unknown"
    if pr["head"]["sha"] == sha and (pr.get("draft") or state in ("clean", "has_hooks")):   # nobody merges a draft: it is asked again when it is ready
        once(f"NOT READ: the commit statuses of {sha[:7]}, this access may not (HTTP 403). GitHub's own verdict on #{number}, which counts them: "
             f"{'a draft, not judged yet' if pr.get('draft') else state}.", sys.stderr)
        return []
    return [{"context": f"what this access may not read (commit statuses, HTTP 403; GitHub calls #{number} {state!r}, not clean: look at its page)", "state": "pending"}]


def of_another_branch(repo: str, number: int, sha: str, last: dict[str, dict]) -> list[str]:
    """The green checks that began before the pull request was pointed at the branch it goes into now. A re-run of an old run keeps its old branch, so
    what counts is when the run was created."""
    moved, page = "", 1
    while True:
        events = gh(f"repos/{repo}/issues/{number}/events?per_page=100&page={page}")
        moved = max([moved, *(e["created_at"] for e in events if e["event"] in ("base_ref_changed", "automatic_base_change_succeeded"))])
        if len(events) < 100:
            break
        page += 1
    if not moved:
        return []
    runs = gh(f"repos/{repo}/actions/runs?head_sha={sha}&event=pull_request&per_page=100")
    if runs["total_count"] > len(runs["workflow_runs"]):
        raise CannotCheck(f"{runs['total_count']} runs on {sha[:7]}: more than one page")
    old = {r["check_suite_id"] for r in runs["workflow_runs"] if r["created_at"] < moved}
    return sorted(name for name, r in last.items() if not name.startswith("git-flow") and r.get("conclusion") == "success"
                  and (r.get("check_suite") or {}).get("id") in old)


def ready(repo: str, number: int, cfg: dict, pr: dict | None = None, here: dict | None = None) -> tuple[list[str], str]:
    """(reasons not to merge, the commit they were checked on). A check that is missing or running is a reason.
    `here`: the project's `checks_here`, when the caller runs the checks itself, `run_here`. Then one that GitHub never started, or was never asked for, is no reason; one that did
    start still counts, red or running."""
    pr = pr or gh(f"repos/{repo}/pulls/{number}")
    base, sha, no = pr["base"]["ref"], pr["head"]["sha"], []
    if pr.get("state") != "open" or pr.get("draft"):
        no.append(f"#{number} is not an open pull request ready for review.")
    k, files = kind(base, cfg), changed(repo, {"number": number, **pr})
    # with `here` a check that GitHub does not have is no reason to stop: so a pull request that could take one away is the user's
    own = sorted({n for f in files for n in (f["filename"], f.get("previous_filename") or "") if ENFORCEMENT.search(n) or here and n.startswith(ON_GITHUB)})
    if own:   # wherever it goes: whose merge it is does not depend on the branch
        no.append(f"{OWN} ({', '.join(own[:3])}): the user reads it and merges it. No --yes settles this.")
    if k not in ("main", "develop", "release", "support"):
        return no, sha  # a stacked pull request: the rest is judged when it reaches a long-lived branch
    runs = gh(f"repos/{repo}/commits/{sha}/check-runs?per_page=100")
    if runs["total_count"] > len(runs["check_runs"]):
        raise CannotCheck(f"{runs['total_count']} checks on {sha[:7]}: more than one page")
    last: dict[str, dict] = {}
    others: dict[tuple, dict] = {}
    for r in sorted(runs["check_runs"], key=lambda r: r["id"]):
        if (r.get("app") or {}).get("id") == ACTIONS_APP_ID:
            last[r["name"]] = r
        if not r["name"].startswith("git-flow"):  # the audit and the publish job do not judge a pull request
            others[(r.get("app") or {}).get("id"), r["name"]] = r
    must = [f"git-flow ({base if k in ('main', 'develop') else k})", *cfg.get("required_checks", [])]
    asleep_here = [n for n, x in last.items() if unstarted(repo, x)] if here else []
    if here and SKIPS.search(((gh(f"repos/{repo}/commits/{sha}").get("commit") or {}).get("message")) or ""):
        no.append(f"the message of {sha[:7]} asks GitHub not to run the checks: push a commit that does not.")
    for name in must:
        got = last.get(name)
        if here and (got is None or name in asleep_here or name.startswith("git-flow (")):   # the gate is judged here again, by the same rules
            if got is None and not name.startswith("git-flow ("):
                once(f"'{name}' is not on GitHub for {sha[:7]}: checks_here is there in its place, and nobody compared the two")
            continue
        if got is None or got.get("conclusion") != "success":
            no.append(not_green(repo, name, got, sha))
    if not no and (waits := text_last(pr, runs["check_runs"], must[0])):   # GitHub would refuse the merge, and not say why
        no.append(waits)
    # into develop a stacked pull request arrives by itself, when the one below is merged: its checks stay good
    if k != "develop" and (old := of_another_branch(repo, number, sha, last)):
        no.append(f"{', '.join(repr(x) for x in old)} ran before this pull request was pointed at {base}: they answer for another branch, and a re-run would "
                  "too. Push the next commit, or close the pull request and open it again: they run on this one.")
    v = version(pr["head"].get("ref", "").rpartition("/")[2]) if k in ("main", "support") else None
    if v:
        try:
            text = base64.b64decode(gh(f"repos/{repo}/contents/{CHANGELOG}?ref={sha}")["content"]).decode()
        except CannotCheck:
            text = ""
        if not described(text, v):
            no.append(f"{CHANGELOG} says nothing about {dotted(v)}: write what the release brings, in plain words. It becomes "
                      "the description on its GitHub page.")
    # Nobody looks after an agent's merge: a red or running check stops it even when it is not a required one.
    for (app, name), r in others.items():
        state = r.get("conclusion") or r.get("status")
        if state not in ("success", "neutral", "skipped") and not (app == ACTIONS_APP_ID and (name in must or name in asleep_here)):
            no.append(not_green(repo, name, r, sha))
    for s in statuses(gh, repo, number, sha):
        if s["state"] != "success":
            no.append(f"'{s['context']}' is {s['state']} on {sha[:7]}." + (" It has not ended: look again in a minute." if s["state"] == "pending" else ""))
    # A back-merge carries what was already judged on its own pull request; a release is judged by its own checks.
    if kind(pr["head"].get("ref", ""), cfg) in ("topic", "unknown", "hotfix"):
        said = security_said(repo, number, sha)
        if said is None and wants_security(repo, base, files):
            no.append(f"'{SECURITY}' is missing on {sha[:7]}: `app-security`'s light review was not started on the last commit. Run it: "
                      "it says by itself when a change does not need it.")
        elif said not in (None, "success"):
            no.append(f"'{SECURITY}' is {said} on {sha[:7]}: `app-security`, change-review.md.")
    return no, sha


# What a project has before its code: papers. Not what an agent obeys, nor what a program runs
PAPER = re.compile(r"^(\.workflow/|docs/)([\w-][^/]*/)*[^/.][^/]*\.(md|json|html|png|jpe?g|webp|svg|pdf)$|^(README|CHANGELOG|LICENSE)(\.md)?$", re.I)
OBEYED = re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI|SKILL)(\.[\w-]+)?\.md$", re.I)


def before_setup(repo: str, number: int, pr: dict | None = None) -> tuple[list[str], str]:
    """As `ready`, for a project where git-flow is not installed yet: only papers go in, with nothing red on them. GitHub is asked whether that is so,
    not this folder: a copy that is behind, or a deleted file, opens nothing."""
    pr = pr or gh(f"repos/{repo}/pulls/{number}")
    base, sha, no = pr["base"]["ref"], pr["head"]["sha"], []
    for ref in dict.fromkeys((base, gh(f"repos/{repo}")["default_branch"], DEFAULTS["develop"])):
        for name in (CONFIG, SCRIPT):
            try:
                gh(f"repos/{repo}/contents/{name}?ref={ref}")
            except CannotCheck as e:
                if "404" in str(e):
                    continue
                raise
            raise CannotCheck(f"git-flow is installed on {ref} and this folder does not have it: update the folder, then run this again")
    if pr.get("state") != "open" or pr.get("draft"):
        no.append(f"#{number} is not an open pull request ready for review.")
    if ((pr["head"].get("repo") or {}).get("full_name") or "").lower() != repo.lower():
        no.append("it comes from a fork: the user reads it and merges it.")
    names = {n for f in changed(repo, {"number": number, **pr}) for n in (f["filename"], f.get("previous_filename") or "") if n}
    if other := sorted(n for n in names if not PAPER.match(n) or OBEYED.search(n)):
        no.append(f"git-flow is not installed here yet, and until then only documents go in ({', '.join(other[:3])}{'…' if len(other) > 3 else ''}). Run `setup` "
                  "now (the git-flow skill, step 2), before the scaffold too: the user merges its pull request, then this one goes in with this same command.")
    runs = gh(f"repos/{repo}/commits/{sha}/check-runs?per_page=100")
    if runs["total_count"] > len(runs["check_runs"]):
        raise CannotCheck(f"{runs['total_count']} checks on {sha[:7]}: more than one page")
    last = {((r.get("app") or {}).get("id"), r["name"]): r for r in sorted(runs["check_runs"], key=lambda r: r["id"])}
    no += [not_green(repo, name, r, sha) for (_, name), r in last.items() if (r.get("conclusion") or r.get("status")) not in ("success", "neutral", "skipped")]
    no += [f"'{x['context']}' is {x['state']} on {sha[:7]}." for x in statuses(gh, repo, number, sha)
           if x["state"] != "success"]
    said = security_said(repo, number, sha)
    if said not in (None, "success"):
        no.append(f"'{SECURITY}' is {said} on {sha[:7]}: `app-security`, change-review.md.")
    return no, sha


def refusal(repo: str, number: int, no: list[str]) -> str:
    """The last line of a refusal. It stands alone: who runs this through `| tail -1` loses the exit code and the lines above."""
    who = ("GitHub never started its checks, so nothing was tested and there is nothing to correct in the code. The owner of the account settles it "
           "(for a personal account, https://github.com/settings/billing), then the checks are run again" if any(NEVER in x for x in no) else
           f"it changes the check itself, so no agent merges it, not even with the user's yes: the user presses Merge on "
           f"https://github.com/{repo}/pull/{number}" if any(x.startswith(OWN) for x in no) else
           f"{len(no)} reason{'s' if len(no) > 1 else ''} above" if no else "the check could not run, and that is not a yes")
    return f"✗ NO, #{number} is not to be merged: {who}"


# --- the project's checks, run here -------------------------------------------------------------------------

# The code of a pull request never runs as whoever runs `merge`: it runs in a closed room, or it does not run. In it there are the system's programs, to
# read; one folder to write in, with the copy; no other process, no variable, file or socket of the agent or of the user; and a network that reaches
# only the places packages come from. It is not a virtual machine: a hole in the kernel would open it.
KEPT = re.compile(r"PATH|USER|LOGNAME|SHELL|LANG|LC_\w+|TERM|TZ|JAVA_HOME", re.I)
AUTHORITY = ("SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE")   # a file of certificates: copied in
HOSTS = ("registry.npmjs.org", "registry.yarnpkg.com", "cdn.playwright.dev", "playwright.download.prss.microsoft.com", "binaries.prisma.sh",
         "fonts.googleapis.com", "fonts.gstatic.com")
HOST = re.compile(r"([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}")
# the places that hold the user's code and accounts: no project opens them
NEVER_OPEN = re.compile(r"(^|\.)(github\.com|githubusercontent\.com|ghcr\.io|github\.dev|gitlab\.com|bitbucket\.org|anthropic\.com|claude\.ai|claude\.com)$")
CAPS = "-all,+chown,+dac_override,+fowner,+fsetid,+kill,+setgid,+setuid,+net_bind_service"
WAYS = (["--user", "--map-root-user"],)   # the kernel's own room for who is not root; root of a cloud machine makes it without
WALL = r'''
import ctypes, fcntl, json, os, re, resource, socket, struct, subprocess, sys, threading, time
a = json.loads(sys.argv[1])
new, room, say, log = a["root"], a["room"], os.fdopen(os.dup(1), "w", buffering=1), os.open(a["log"], os.O_WRONLY | os.O_CREAT, 0o600)
def run(*c): subprocess.run(c, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
def mounted(under):
    for x in open("/proc/self/mountinfo"):
        f = x.split()
        path = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), f[4])
        if path == under or path.startswith(under + "/"):
            yield path, f[5].split(",")
def shown(path):   # to read, at its own place, with whatever is mounted below it
    at = new + path
    os.makedirs(at, exist_ok=True) if os.path.isdir(path) else (os.makedirs(os.path.dirname(at), exist_ok=True), open(at, "a").close())
    run("mount", "--rbind", path, at)
    for p, had in reversed(list(mounted(at))):
        run("mount", "-o", ",".join(["remount", "bind", "ro", *(o for o in had if o in ("nosuid", "nodev", "noexec", "noatime", "nodiratime", "relatime"))]), p)
def no_keys():   # the kernel keeps keys of its own for a person, and they belong to no folder: whatever starts from here cannot ask for them
    (native, a1, a3), (older, b1, b3) = {"x86_64": ((0xC000003E, 248, 250), (0x40000003, 286, 288)), "aarch64": ((0xC00000B7, 217, 219), (0x40000028, 309, 311))}[os.uname().machine]
    LD, AND, EQ, GE, GT, RET = 0x20, 0x54, 0x15, 0x35, 0x25, 0x06
    steps = [(LD, 0, 0, 4), (EQ, 0, 4, native), (LD, 0, 0, 0), (AND, 0, 0, 0xBFFFFFFF), (GE, 0, 5, a1), (GT, 4, 5, a3),
             (EQ, 0, 4, older), (LD, 0, 0, 0), (GE, 0, 1, b1), (GT, 0, 1, b3), (RET, 0, 0, 0x7FFF0000), (RET, 0, 0, 0x50000 | 38)]
    code = ctypes.create_string_buffer(b"".join(struct.pack("=HBBI", *s) for s in steps))
    prog = ctypes.create_string_buffer(struct.pack("@HP", len(steps), ctypes.addressof(code)))
    if ctypes.CDLL(None, use_errno=True).prctl(22, ctypes.c_ulong(2), prog, 0, 0):
        raise OSError(ctypes.get_errno(), "the kernel's keys cannot be closed off")
try:
    run("mount", "--make-rprivate", "/")
    run("mount", "-t", "tmpfs", "-o", "mode=755,size=64m", "tmpfs", new)
    for d in a["system"]:
        if os.path.islink(d):
            os.makedirs(os.path.dirname(new + d), exist_ok=True)
            os.symlink(os.readlink(d), new + d)
        elif os.path.exists(d):
            shown(d)
    for d in ("/root", "/home", "/run", "/var/lib/postgresql", "/sys", "/mnt", "/proc", "/dev/pts", "/dev/shm", room_in := "/room"):
        os.makedirs(new + d, exist_ok=True)
    run("mount", "-t", "tmpfs", "-o", "mode=1777,size=2g", "tmpfs", new + "/dev/shm")
    for link, to in (("/tmp", "/room/tmp"), ("/var/tmp", "/room/tmp"), ("/var/run", "/run"), ("/dev/fd", "/proc/self/fd"), ("/dev/stdin", "/proc/self/fd/0"),
                     ("/dev/stdout", "/proc/self/fd/1"), ("/dev/stderr", "/proc/self/fd/2"), ("/dev/ptmx", "pts/ptmx")):
        os.symlink(to, new + link)
    for d in a["tools"]:
        shown(d)
    for d in ("/usr", "/usr/local", *a["tools"]):   # a program's own settings can hold a key: npm keeps one there
        if os.path.isdir(new + d + "/etc"):
            run("mount", "-t", "tmpfs", "-o", "ro,mode=755,size=4k", "tmpfs", new + d + "/etc")
    for d, size in (("/run", "64m"), ("/var/lib/postgresql", "1g")):
        run("mount", "-t", "tmpfs", "-o", "mode=755,size=" + size, "tmpfs", new + d)
    os.makedirs(new + "/run/postgresql")
    for d in ("/run/postgresql", "/var/lib/postgresql"):
        os.chmod(new + d, 0o1777)
    run("mount", "--bind", room, new + room_in)
    run("mount", "-t", "proc", "proc", new + "/proc")
    for d in ("sys", "sysrq-trigger", "irq", "bus", "fs"):
        if os.path.exists(new + "/proc/" + d):
            run("mount", "--bind", new + "/proc/" + d, new + "/proc/" + d)
            run("mount", "-o", "remount,bind,ro,nosuid,nodev,noexec", new + "/proc/" + d)
    for d in ("null", "zero", "full", "random", "urandom", "tty"):
        open(new + "/dev/" + d, "a").close()
        run("mount", "--bind", "/dev/" + d, new + "/dev/" + d)
    run("mount", "-t", "devpts", "-o", "newinstance,ptmxmode=0666,mode=620", "devpts", new + "/dev/pts")
    os.mkdir(new + "/.old")
    os.chdir(new)
    run("pivot_root", ".", ".old")
    os.chdir("/")
    run("umount", "-l", "/.old")
    os.rmdir("/.old")
    run("mount", "-o", "remount,bind,ro", "/")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:   # its own network has only this machine's address, still off
        fcntl.ioctl(s, 0x8914, struct.pack("16sH14x", b"lo", 0x41))
    door = socket.create_server(("127.0.0.1", 0), backlog=128)
    no_keys()
except Exception as e:
    err = getattr(e, "stderr", None)
    say.write(json.dumps({"no": (err.decode(errors="replace").strip() if err else "") or str(e)}) + "\n")
    sys.exit(3)
def pump(x, y):
    try:
        while (b := x.recv(65536)):
            y.sendall(b)
    except OSError:
        pass
    for s in (x, y):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
def relay():
    while True:
        c, _ = door.accept()
        o = socket.socket(socket.AF_UNIX)
        try:
            o.connect("/room/out.sock")
        except OSError:
            c.close()
            continue
        for x, y in ((c, o), (o, c)):
            threading.Thread(target=pump, args=(x, y), daemon=True).start()
threading.Thread(target=relay, daemon=True).start()
out = "http://127.0.0.1:%d" % door.getsockname()[1]
env = {**a["env"], **{k: out for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY")}, **{k: "localhost,127.0.0.1,::1" for k in ("no_proxy", "NO_PROXY")},
       "NODE_USE_ENV_PROXY": "1", **a["own"]}
os.umask(0o022)
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
most = min(x for x in (8 << 30, resource.getrlimit(resource.RLIMIT_FSIZE)[1]) if x >= 0)   # one file, the log too
resource.setrlimit(resource.RLIMIT_FSIZE, (most, most))
say.write(json.dumps({"ready": True}) + "\n")
for n, line in enumerate(a["run"]):
    os.ftruncate(log, 0)
    os.lseek(log, 0, 0)
    say.write(json.dumps({"start": n}) + "\n")
    p = subprocess.Popen(["setpriv", "--bounding-set", a["caps"], "--inh-caps=-all", "--", "bash", "-eo", "pipefail", "-c", line], cwd="/room/project", env=env,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    while True:   # the first process of the room also buries what others leave
        pid, status = os.wait()
        if pid == p.pid:
            break
    code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else 128 + os.WTERMSIG(status)
    say.write(json.dumps({"end": n, "code": code}) + "\n")
    if code:
        break
'''


def name_asked(hello: bytes) -> str | None:
    """The server's name in the first message of an encrypted connection."""
    try:
        at = 9 + 2 + 32                                    # record and handshake headers, version, random
        at += 1 + hello[at]                                # session
        at += 2 + struct.unpack_from("!H", hello, at)[0]   # ciphers
        at += 1 + hello[at]                                # compression
        end = at + 2 + struct.unpack_from("!H", hello, at)[0]
        at += 2
        while at + 4 <= end:
            what, size = struct.unpack_from("!HH", hello, at)
            if what == 0:
                return hello[at + 9:at + 9 + struct.unpack_from("!H", hello, at + 7)[0]].decode("ascii").lower()
            at += 4 + size
    except (IndexError, struct.error, UnicodeDecodeError):
        pass
    return None


def exactly(s: socket.socket, n: int) -> bytes:
    got = b""
    while len(got) < n:
        b = s.recv(n - len(got))
        if not b:
            raise OSError("closed")
        got += b
    return got


def headers(s: socket.socket) -> bytes:
    got = b""
    while not got.endswith(b"\r\n\r\n"):
        got += exactly(s, 1)
        if len(got) > 16384:
            raise OSError("too long")
    return got


def outside(host: str) -> socket.socket:
    """A connection to this host, by this machine's own proxy if it has one."""
    via = urllib.parse.urlsplit(os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or "")
    if not via.hostname:
        return socket.create_connection((host, 443), 30)
    if via.scheme != "http":
        raise OSError(f"a proxy by {via.scheme} is not supported")
    s = socket.create_connection((via.hostname, via.port or 80), 30)
    who = f"{urllib.parse.unquote(via.username or '')}:{urllib.parse.unquote(via.password or '')}"
    key = f"Proxy-Authorization: Basic {base64.b64encode(who.encode()).decode()}\r\n" if via.username else ""
    s.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n{key}\r\n".encode())
    if not re.match(rb"HTTP/1\.[01] 200\b", headers(s)):
        s.close()
        raise OSError("the proxy of this machine refused it")
    return s


def doorman(c: socket.socket, hosts: set[str], refused: set[str]) -> None:
    """One connection out of the room: encrypted, to a host of the list, and to the one it says."""
    def pump(x: socket.socket, y: socket.socket) -> None:
        try:
            while b := x.recv(65536):
                y.sendall(b)
        except OSError:
            pass
        for s in (x, y):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
    o = None
    try:
        c.settimeout(60)
        first = headers(c).split(b"\r\n", 1)[0].decode("latin-1")
        m = re.fullmatch(r"CONNECT ([A-Za-z0-9.-]+):(\d+) HTTP/1\.[01]", first)
        host = m[1].lower() if m else ""
        if not m or m[2] != "443" or host not in hosts:
            refused.add(f"{host}:{m[2]}" if m else " ".join(first.split()[:2])[:100])
            c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        o = outside(host)
        c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        head = exactly(c, 5)
        hello = head + exactly(c, struct.unpack("!H", head[3:])[0]) if head[0] == 22 else b""
        if name_asked(hello) != host:
            refused.add(f"{name_asked(hello) or 'something not encrypted'} behind {host}")
            return
        o.sendall(hello)
        for s in (c, o):
            s.settimeout(None)
        back = threading.Thread(target=pump, args=(o, c), daemon=True)
        back.start()
        pump(c, o)
        back.join()
    except OSError:
        pass
    finally:
        for s in (c, o):
            if s:
                s.close()


def tools() -> list[str]:
    """The programs that are not among the system's. Of one in `/opt` its own folder; of one among a person's files only the program, or the folder that holds
    programs and nothing else: what is beside it can be theirs."""
    home, opt, out = Path(os.path.expanduser("~")).resolve(), Path("/opt"), set()

    def add(p: Path) -> None:
        """At the place it is asked for, which can be a link, and at its own: programs look for their files from either."""
        real = p.resolve()
        if real.exists() and not {opt, home, home / ".local", *home.parents} & {p, real} and not PRIVATE & {*p.parts, *real.parts}:
            out.update(x for x in (p, real) if not any(x == Path(y) or Path(y) in x.parents for y in SYSTEM))
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if os.path.isabs(d) and Path(d).name == "bin":
            p = Path(os.path.normpath(d))
            add(p.parent if opt in p.parents and p.parent != opt else p)
    for t in ("node", "npm", "pnpm", "yarn", "bun", "corepack", "google-chrome", "chromium"):
        if not (at := shutil.which(t)):
            continue
        real = Path(at).resolve()
        if "node_modules" in real.parts:   # a program made of packages: all of them
            add(Path(*real.parts[:real.parts.index("node_modules") + 1]))
        elif opt in real.parents:
            add(real.parent.parent if t == "node" and real.parent.name == "bin" else real.parent)
        else:
            add(Path(at))
        if t == "node" and Path(at).parent.name == "bin":   # with its packages, also by a manager's link to the version in use
            for top in (Path(at).parent.parent, real.parent.parent):
                add(top if opt in top.parents else top / "lib/node_modules")
    if os.path.isabs(own := os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")):   # for a project whose tests name the browser that is there
        for d in Path(own).glob("*-*"):
            if re.fullmatch(r"(chromium|firefox|webkit|ffmpeg)\w*-\d+", d.name):
                add(d)
    return sorted(str(p) for p in out if not out & set(p.parents))


PRIVATE = {".claude", ".ssh", ".aws", ".config", ".gnupg", ".kube", ".docker", ".netrc"}
SYSTEM = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/libx32", "/nix/store")
# of the machine's settings, what programs need to start and to trust a certificate: the others can hold keys and passwords
OF_ETC = ("alternatives", "ca-certificates", "ca-certificates.conf", "debian_version", "fonts", "group", "hosts", "java-*", "ld.so.*", "locale.alias", "localtime",
            "lsb-release", "mime.types", "nsswitch.conf", "os-release", "passwd", "pki/ca-trust/extracted", "pki/tls/certs", "postgresql-common/user_clusters", "protocols",
            "services", "ssl/certs", "ssl/openssl.cnf", "timezone")


def tail(log: Path) -> str:
    with log.open("rb") as f:
        f.seek(max(0, f.seek(0, os.SEEK_END) - 100_000))
        text = f.read().decode(errors="replace")
    return re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|[^\n\t\x20-\x7e\xa0-\U0010ffff]", "", "\n".join(text.splitlines()[-60:]))   # it is read in a terminal


def walled(here: dict, room: Path, tmp: Path) -> tuple[str, list[str]]:
    """(why not, what passed). Runs the commands in the closed room, one after the other: what one starts is there for the next. Every machine that cannot
    make the room raises CannotCheck, with nothing run."""
    env = {**{k: v for k, v in os.environ.items() if KEPT.fullmatch(k)}, "HOME": "/room/home", "TMPDIR": "/room/tmp", "CI": "true"}
    for k in AUTHORITY:
        if os.path.isfile(os.environ.get(k, "")):
            shutil.copyfile(os.environ[k], room / f"{k}.pem")
            env[k] = f"/room/{k}.pem"
    (tmp / "root").mkdir()
    (room / "tmp").chmod(0o1777)
    log, refused, hosts = tmp / "log", set(), {*HOSTS, *here.get("hosts", [])}
    # a path too long for a socket: its name from the folder that is open
    fd = os.open(room, os.O_RDONLY)
    door = socket.socket(getattr(socket, "AF_UNIX", socket.AF_INET))
    p, done = None, []
    try:
        if not (sys.platform == "linux" and all(shutil.which(x) for x in ("unshare", "setpriv", "mount", "umount", "pivot_root"))):
            raise CannotCheck(f"{NO_ROOM} (it wants Linux, with util-linux)")
        door.bind(f"/proc/self/fd/{fd}/out.sock")
        (room / "out.sock").chmod(0o666)
        door.listen(128)

        def answer() -> None:
            while True:
                try:
                    c, _ = door.accept()
                except OSError:
                    return
                threading.Thread(target=doorman, args=(c, hosts, refused), daemon=True).start()
        threading.Thread(target=answer, daemon=True).start()
        # what is under the machine's own /tmp cannot be shown: the room has its own there, for the commands to write in
        there = {at: any(Path(x) in Path(at).parents for x in ("/tmp", "/var/tmp")) for at in tools()}
        if away := [at for at, hidden in there.items() if hidden]:
            print(f"Not in the closed environment, where /tmp starts empty: {', '.join(away)}. A command that needs one puts it there itself, or it is kept outside /tmp")
        given = json.dumps({"root": str(tmp / "root"), "room": str(room), "log": str(log), "system": [*SYSTEM, *(x for n in OF_ETC for x in sorted(glob.glob(f"/etc/{n}")))], "tools": [at for at, hidden in there.items() if not hidden], "env": env, "own": here["env"],
                            "run": here["run"], "caps": CAPS})
        until, why, heard = time.monotonic() + here["minutes"] * 60, "", None
        for way in ([], *WAYS) if os.geteuid() == 0 else WAYS:
            p = subprocess.Popen(["unshare", *way, "--mount", "--pid", "--fork", "--net", "--ipc", "--uts", sys.executable, "-I", "-c", WALL, given],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, cwd=tmp)
            alarm = threading.Timer(max(0, until - time.monotonic()), stop, [p])   # ends the reading below too
            alarm.daemon = True
            alarm.start()
            heard = json.loads(p.stdout.readline() or b"{}")
            if heard.get("ready"):
                break
            alarm.cancel()
            stop(p)
            why = heard.get("no") or p.stderr.read().decode(errors="replace").strip()[-200:]
            p.stdout.close()
            p.stderr.close()
        if not heard.get("ready"):
            raise CannotCheck(f"{NO_ROOM} ({why})")
        try:
            for n, line in enumerate(here["run"]):
                began, code = time.monotonic(), None
                if json.loads(p.stdout.readline() or b"{}") == {"start": n}:
                    print(f"… {line}", flush=True)
                    ended = json.loads(p.stdout.readline() or b"{}")
                    code = ended.get("code") if ended.get("end") == n else None
                if code != 0:
                    if log.exists():
                        print(tail(log))
                    if refused:
                        print(f"The closed environment did not let it reach: {', '.join(sorted(re.sub(r'[^!-~ ]', '?', x)[:100] for x in list(refused))[:10])}. A place that packages come from is added by the user, "
                              f"in \"hosts\" of checks_here ({CONFIG})")
                    late = time.monotonic() >= until
                    return (f"`{line}` " + (f"did not end within the {here['minutes']} minutes of checks_here" if late else
                                            f"failed (exit code {code})" if code is not None else "was stopped from outside"), done)
                done.append(f"- `{line}`: passed, {time.monotonic() - began:.0f} s")
        finally:
            alarm.cancel()
        return "", done
    finally:
        if p:
            stop(p)
            p.stdout.close()
            p.stderr.close()
        door.close()
        os.close(fd)


NO_ROOM = ("the code of a pull request runs only in a closed environment, and this machine cannot make one: nothing was run. Do it in the project's cloud "
           "environment, or let GitHub's checks answer")


def checks_here(repo: str, base: str, cfg: dict) -> dict | None:
    """The project's `checks_here`, for work that goes into the integration branch of a private repository; None: GitHub's checks count, as ever.
    Read on GitHub from that branch: neither this folder nor the pull request can change what is run."""
    if kind(base, cfg) != "develop" or not cfg.get("checks_here"):
        return None
    if os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":   # that run holds keys, and nobody is there to see
        print("checks_here is not used in a run with nobody there: GitHub's checks count", file=sys.stderr)
        return None
    if gh(f"repos/{repo}").get("private") is not True:   # there Actions are free, and GitHub can hold the rule
        print(f"checks_here is not used: {repo} is public, and GitHub's checks count", file=sys.stderr)
        return None
    there = json.loads(base64.b64decode(gh(f"repos/{repo}/contents/{CONFIG}?ref={base}")["content"])).get("checks_here")
    if not there:
        return None   # written here and not merged yet
    run = there.get("run") if isinstance(there, dict) else None
    env, minutes = (there.get("env", {}), there.get("minutes", 30)) if isinstance(there, dict) else ({}, 0)
    if not (isinstance(run, list) and run and all(isinstance(x, str) and x.strip() for x in run) and isinstance(env, dict)
            and all(isinstance(v, str) for v in env.values()) and type(minutes) in (int, float) and minutes > 0):
        raise CannotCheck(f"checks_here in {CONFIG} on {base} is not {{\"run\": [commands], \"env\": {{name: text}}, \"minutes\": number}}")
    hosts = there.get("hosts", [])
    if not isinstance(hosts, list):
        raise CannotCheck(f"checks_here in {CONFIG} on {base}: \"hosts\" is a list of names")
    if bad := [h for h in hosts if not isinstance(h, str) or not HOST.fullmatch(h) or NEVER_OPEN.search(h)]:
        raise CannotCheck(f"checks_here in {CONFIG} on {base} may not open {bad[0]!r}: whole names only, and none of the places that hold code and accounts")
    return {"run": run, "env": env, "minutes": minutes, "hosts": hosts}


def stop(p: subprocess.Popen) -> None:
    """The command and what it left behind, a server for instance."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    p.wait()


def gate_here(number: int, pr: dict, cfg: dict, cwd: Path) -> tuple[list[str], str]:
    """(why the rule of the branches refuses it, the commit its base is at). The same `gate` as the check on GitHub, on what GitHub has now: a check that
    was green an hour ago does not know what entered the main branch since, and one that never started knows nothing."""
    base, sha, head = pr["base"]["ref"], pr["head"]["sha"], f"refs/gitflow/{number}"
    deep = ["--unshallow"] if git("rev-parse", "--is-shallow-repository", cwd=cwd) == "true" else []
    git("fetch", "-q", "--tags", *deep, "origin", f"+refs/pull/{number}/head:{head}",
        *(f"+refs/heads/{b}:refs/remotes/origin/{b}" for b in dict.fromkeys((base, cfg["main"], cfg["develop"]))), cwd=cwd)
    if git("rev-parse", head, cwd=cwd) != sha:
        raise CannotCheck(f"origin of this folder does not have {sha[:7]} as #{number}: run this in a clone of the project, or start again if somebody just pushed")
    onto = git("rev-parse", remote_ref(base, cwd), cwd=cwd)
    same = ((pr["head"].get("repo") or {}).get("full_name") or "").lower() == ((pr["base"].get("repo") or {}).get("full_name") or "?").lower()
    return gate(base, pr["head"]["ref"], head, same, cfg, cwd), onto


QUIET = ("-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false", "-c", "core.fileMode=true", "-c", "commit.gpgsign=false", "-c", "user.name=git-flow",
         "-c", "user.email=git-flow@localhost")


def calm(copy: Path, *args: str) -> subprocess.CompletedProcess:
    """git in a copy that is ours, with none of this machine's settings: its filters would run on what a pull request brings."""
    settings = copy.with_name(copy.name + ".gitconfig")   # a file: said with `-c`, git does not pass it on to the clone it reads from
    if not settings.exists():
        settings.write_text("[safe]\n\tdirectory = *\n", encoding="utf-8")
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k == "GIT_ALLOW_PROTOCOL"},
           "GIT_CONFIG_GLOBAL": str(settings), "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *QUIET, *args], cwd=copy, env=env, capture_output=True, text=True)


def merged_in(copy: Path, head: str, base: str, sha: str, onto: str, cwd: Path) -> bool:
    """A repository of its own, on the pull request's commit merged with the base as it is now. False: they conflict. Of this clone it takes those two
    and their past: other branches, and what nobody pushed, stay here."""
    copy.mkdir()
    for args in (("init", "-q"), ("fetch", "-q", "--no-tags", str((cwd / git("rev-parse", "--git-common-dir", cwd=cwd)).resolve()), f"+{head}:{head}",
                                  f"+refs/remotes/origin/{base}:refs/gitflow/base"), ("checkout", "-q", "--detach", onto)):
        if (r := calm(copy, *args)).returncode:
            raise CannotCheck(f"the copy to try could not be made: {r.stderr.strip()[-200:]}")
    return calm(copy, "merge", "-q", "--no-ff", "--no-edit", sha).returncode == 0


# --- an update of git-flow itself --------------------------------------------------------------------------

SOURCE = "https://github.com/lukedj78/dev-flow"   # where the skill comes from: only its main branch counts
FROM = {"script": "git-flow/scripts/gitflow.py", "workflow": "git-flow/assets/git-flow.yml", "reader": "app-security/scripts/change_review.py"}
# run by dev-flow's own copy, at a commit of its main branch: what its `setup` writes, on a clean copy of the project
WRITE = """
import json, pathlib, sys
src, root = map(pathlib.Path, sys.argv[1:3])
sys.path[:0] = [str(src / "git-flow/scripts"), str(src / "app-security/scripts")]
if sys.argv[3] == "setup":
    import gitflow as g
    g.setup(root, {**g.DEFAULTS, "required_checks": [], **json.loads((root / g.CONFIG).read_text(encoding="utf-8"))}, [], src / "git-flow/assets")
else:
    import change_review as c
    path = root / c.READER
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(c.READER_TEXT, encoding="utf-8")
"""


def same_json(a: str, b: str) -> bool:
    try:
        return json.dumps(json.loads(a), sort_keys=True) == json.dumps(json.loads(b), sort_keys=True)
    except ValueError:
        return False


def only_an_update(repo: str, number: int, pr: dict, cfg: dict, cwd: Path) -> str:
    """What to say of a pull request that brings the project's git-flow up to a newer version of dev-flow's main branch and does nothing else; CannotCheck
    says why it is not one. Luca's choice, 2026-12-31: an agent may merge identical copies, any difference is the user's. The comparison is made here,
    on the whole tree: the base as GitHub has it plus what `setup` writes there, taken from dev-flow and never from the pull request."""
    base, sha, head = pr["base"]["ref"], pr["head"]["sha"], f"refs/gitflow/{number}"
    if kind(base, cfg) != "develop":
        raise CannotCheck(f"an update goes into {cfg['develop']}, by itself")
    if ((pr["head"].get("repo") or {}).get("full_name") or "").lower() != repo.lower():
        raise CannotCheck("it does not come from this repository")
    no, onto = gate_here(number, pr, cfg, cwd)
    if no:
        raise CannotCheck(no[0])

    def at(where: Path, commit: str, path: str) -> str:
        r = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=where, capture_output=True)   # its bytes: `git` drops the last line break
        if r.returncode:
            raise CannotCheck(f"{path} could not be read: {r.stderr.decode(errors='replace').strip()[-200:]}")
        return r.stdout.decode()

    def blob(where: Path, commit: str, path: str) -> str:
        return git("rev-parse", "-q", "--verify", f"{commit}:{path}", cwd=where)

    try:
        with tempfile.TemporaryDirectory(prefix="gitflow-") as tmp:
            copy, flow = Path(tmp) / "project", Path(tmp) / "dev-flow.git"
            if not merged_in(copy, head, base, sha, onto, cwd):
                raise CannotCheck(f"it does not merge into {base} as it is now")
            merged = git("rev-parse", "HEAD^{commit}", cwd=copy)
            want = git("rev-parse", f"{merged}^{{tree}}", cwd=copy)
            there = json.loads(at(copy, onto, CONFIG))
            if any({**DEFAULTS, **there}[k] != cfg[k] for k in ("main", "develop")):
                raise CannotCheck(f"{CONFIG} of this folder is not the one on {base}: update the folder")
            if not same_json(at(copy, onto, CONFIG), at(copy, merged, CONFIG)):
                raise CannotCheck(f"it changes {CONFIG}, which is the project's own choice")
            was, now = blob(copy, onto, SCRIPT), blob(copy, merged, SCRIPT)
            old, new = (number_of(at(copy, c, SCRIPT)) for c in (onto, merged))
            if new <= old:
                raise CannotCheck(f"it brings version {new}, and {base} has {old}")
            git("init", "-q", "--bare", str(flow), cwd=Path(tmp))
            git("remote", "add", "origin", SOURCE, cwd=flow)
            try:
                git("fetch", "-q", "--filter=blob:none", "origin", "+refs/heads/main:refs/heads/main", cwd=flow)
            except CannotCheck as e:
                raise CannotCheck(f"{SOURCE} could not be read from here, so there is nothing to compare with") from e
            seen: dict[str, list[str]] = {}
            for c in git("log", "--first-parent", "--format=%H", "refs/heads/main", "--", *FROM.values(), cwd=flow).split():
                if found := git("ls-tree", "--object-only", c, FROM["script"], cwd=flow):
                    seen.setdefault(found, []).append(c)
            if now not in seen:
                raise CannotCheck(f"its {SCRIPT} is not one that dev-flow's main branch has had")
            if was not in seen:
                raise CannotCheck(f"the {SCRIPT} on {base} is not dev-flow's: the project changed it, and an update would undo that")
            mine = {**DEFAULTS, **there}   # with and without what `checks_here` takes away, which older versions left
            flows = {t for c in seen[was] for f in [at(flow, c, FROM["workflow"])] for t in (f, rendered(f, mine), rendered(f, {**mine, "checks_here": None}))}
            if at(copy, onto, WORKFLOW) not in flows:
                raise CannotCheck(f"the {WORKFLOW} on {base} is not dev-flow's: the project changed it, and an update would undo that")
            env = {"PATH": os.environ.get("PATH", os.defpath)}   # it writes files, and needs nothing else of this machine
            for n, c in enumerate(seen[now][:5]):   # the same script with another reader's text beside it: rare
                src = Path(tmp) / f"src{n}"
                for path in FROM.values():
                    (src / path).parent.mkdir(parents=True, exist_ok=True)
                    (src / path).write_text(at(flow, c, path), encoding="utf-8")
                if calm(copy, "checkout", "-q", "-f", "--detach", onto).returncode or calm(copy, "clean", "-q", "-ffdx").returncode:
                    raise CannotCheck("the copy to compare could not be made")
                for step in ("setup", "reader"):
                    r = subprocess.run([sys.executable, "-I", "-c", WRITE, str(src), str(copy), step], env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
                    if r.returncode:
                        break
                    (copy / CONFIG).write_text(at(copy, merged, CONFIG), encoding="utf-8")   # the same choices, compared above: only their order can differ
                    if calm(copy, "add", "-A", "-f").returncode == 0 and calm(copy, "write-tree").stdout.strip() == want:
                        return f"it only brings git-flow from version {old} to {new}, identical to dev-flow's main branch at {c[:9]}"
            raise CannotCheck("it is not exactly what dev-flow's `setup` writes there: something differs, or something else is in it")
    except (OSError, UnicodeDecodeError, ValueError, KeyError, subprocess.SubprocessError) as e:
        raise CannotCheck(f"the comparison with dev-flow was not made: {type(e).__name__}") from e


def run_here(number: int, pr: dict, here: dict, cfg: dict, cwd: Path) -> tuple[list[str], str, str]:
    """(why not, the commit of the base it was tried on, what was run). The commit GitHub has, merged with the base as it is now, in a new folder:
    not this one, with what is written and not committed, nor a result that somebody wrote down."""
    base, sha, head = pr["base"]["ref"], pr["head"]["sha"], f"refs/gitflow/{number}"
    no, onto = gate_here(number, pr, cfg, cwd)
    if no:
        return no, onto, ""
    with tempfile.TemporaryDirectory(prefix="gitflow-") as tmp:
        room = Path(tmp) / "room"   # all that the commands can write
        for d in ("home", "tmp"):
            (room / d).mkdir(parents=True)
        copy = room / "project"
        if not merged_in(copy, head, base, sha, onto, cwd):
            return [f"it does not merge into {base} as it is now: bring {base} into the branch and solve it there."], onto, ""
        for b in dict.fromkeys((base, cfg["main"], cfg["develop"])):   # a command that looks only at what changed finds what to compare with,
            at = git("rev-parse", remote_ref(b, cwd), cwd=cwd)          # by either name: without, it can pass having looked at nothing (Dieta, 2026-12-31)
            git("fetch", "-q", "--no-tags", str((cwd / git("rev-parse", "--git-common-dir", cwd=cwd)).resolve()), at, cwd=copy)
            for ref in (f"refs/remotes/origin/{b}", f"refs/heads/{b}"):
                git("update-ref", ref, at, cwd=copy)
        why, done = walled(here, room, Path(tmp))
    return [f"{why} on {sha[:7]} merged with {base} {onto[:7]}."] if why else [], onto, "\n".join(done)


def still(repo: str, number: int, sha: str, base: str, onto: str) -> dict:
    """The pull request again, after the minutes that the checks took: they answer only for what was there before."""
    pr = gh(f"repos/{repo}/pulls/{number}")
    if (pr["head"]["sha"], pr["base"]["ref"]) != (sha, base) or gh(f"repos/{repo}/commits/{base}")["sha"] != onto:
        raise CannotCheck(f"#{number} or {base} moved while the checks were running: they answer for what was there before. Start again")
    return pr


def put(repo: str, number: int, sha: str, pr: dict) -> dict:
    """The only call that merges, for `merge` and for the door. GitHub can write the title and the text of the pull request in the merge commit: the words
    that make it skip the checks would then stop those of the branch, or a release. With them there, nothing of the author's goes in: what is left of a text
    after a cut can be one of those words again."""
    said = {}
    if SKIPS.search(f"{pr.get('title') or ''}\n{pr.get('body') or ''}"):
        said = {"commit_title": f"Merge pull request #{number}", "commit_message": f"#{number}"}
    return gh(f"repos/{repo}/pulls/{number}/merge", "PUT", {"sha": sha, "merge_method": "merge", **said})


def merge(repo: str, number: int, sha: str, pr: dict) -> str:
    """GitHub merges the commit that was just checked, or nothing. `ready` has said yes in this same run, on `pr` as it was read once: whatever
    moved since, there and back too, means starting again."""
    now = gh(f"repos/{repo}/pulls/{number}")
    if (now["head"]["sha"], now["base"]["ref"], now.get("updated_at")) != (sha, pr["base"]["ref"], pr.get("updated_at")):
        raise CannotCheck(f"#{number} changed while it was being checked: start again")
    return put(repo, number, sha, now)["sha"]


def security_said(repo: str, number: int, sha: str) -> str | None:
    """The review's outcome on this commit, from the comment it leaves. Anyone can comment on a public pull request: only who
    can write to the repository is believed, and no bot, `github-actions` included: a workflow can repeat other people's text."""
    out, page, may = None, 1, {}
    while True:
        got = gh(f"repos/{repo}/issues/{number}/comments?per_page=100&page={page}")
        for c in got:
            m = re.match(r"<!-- " + SECURITY + r" (\{.*?\}) -->", c.get("body") or "")
            if not m:
                continue
            who, role = c["user"]["login"], c.get("author_association")
            if who not in may:
                may[who] = role == "OWNER" or (role in ("MEMBER", "COLLABORATOR") and gh(
                    f"repos/{repo}/collaborators/{who}/permission")["permission"] in ("admin", "write"))
            try:
                said = json.loads(m.group(1))
            except ValueError:
                continue
            if may[who] and said.get("sha") == sha:
                out = str(said.get("state"))
        if len(got) < 100:
            return out
        page += 1


def wants_security(repo: str, base: str, files: list[dict]) -> bool:
    """The project's own choice, on the branch the change goes into: then every pull request must carry an answer, because
    the review also reads the changed lines. With no choice written, the ones with a delicate name."""
    try:
        there = json.loads(base64.b64decode(gh(f"repos/{repo}/contents/{REVIEW}?ref={base}")["content"]))
    except CannotCheck as e:
        if "404" in str(e):
            return any(p.search(f["filename"]) for f in files for what, p in SENSITIVE.items() if what != "the database")
        raise
    except ValueError:
        return True   # written and unreadable: not a way to switch it off
    return not (isinstance(there, dict) and there.get("review") == "off")


def idle(repo: str, run: dict) -> bool:
    """A red run in which no job did anything: GitHub never started it."""
    return not any(j.get("steps") for j in gh(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"])


def gate_state(repo: str) -> str:
    """What the gate last did on a pull request: "ran", "never", or "blocked" (GitHub refused to start it)."""
    try:
        runs = gh(f"repos/{repo}/actions/workflows/{Path(WORKFLOW).name}/runs?per_page=50")["workflow_runs"]
    except CannotCheck:
        return "never"  # not on the default branch yet, or not visible: either way nobody saw it run
    for r in runs:
        if str(r.get("event", "")).startswith("pull_request") and r.get("conclusion"):
            if r["conclusion"] == "startup_failure":
                return "blocked"
            if r["conclusion"] == "success" or (r["conclusion"] == "failure" and not idle(repo, r)):
                return "ran"
    return "never"


def unpassable(repo: str, cfg: dict) -> list[str]:
    """A required check that can never report blocks every pull request, right ones included."""
    state = gate_state(repo)
    why = ("GitHub does not start the gate on this repository (Actions → git-flow, and Settings → Actions → Policies → "
           "Policy insights)")
    if state == "never" and not gh(f"repos/{repo}").get("private"):
        flow = gh(f"repos/{repo}/contents/{WORKFLOW}?ref={cfg['develop']}")
        if re.search(r"^\s*pull_request_target:", base64.b64decode(flow["content"]).decode(), re.M):
            state, why = "blocked", ("the gate uses pull_request_target, which GitHub blocks by default on public "
                                     "repositories since 2026-12-02")
    return [f"{why}: requiring it would block every pull request. Ask the user how to fix the workflow first."] \
        if state == "blocked" else []


def agent_refusals(repo: str, cfg: dict) -> list[str]:
    """Why an agent may not turn the protections on. The user's yes covers the rules as merged, once and again after a
    reviewed change that tightens them; it does not cover loosening, or undoing what a person changed by hand."""
    if cfg.get("protections") != "agent":
        return [f"{CONFIG} does not give this step to an agent: the user runs this line, safe to run "
                f"again:\n\n{handover(repo, cfg)}\n"]
    no, dev = [], cfg["develop"]
    info = gh(f"repos/{repo}")
    if info.get("default_branch") not in (cfg["main"], dev):
        no.append(f"the default branch is {info.get('default_branch')}, neither {cfg['main']} nor {dev}: ask the user.")
    try:
        gh(f"repos/{repo}/contents/{WORKFLOW}?ref={dev}")
        there = gh(f"repos/{repo}/contents/{CONFIG}?ref={dev}")
    except CannotCheck as e:
        raise CannotCheck(f"the gate is not readable on {dev}: merge the setup pull request first ({e})") from None
    if {**DEFAULTS, **json.loads(base64.b64decode(there["content"]))} != cfg:
        no.append(f"{CONFIG} here is not the one on {dev}: only merged rules are applied.")
    ours = {w["name"]: w for w in rulesets(cfg)}
    try:
        there_now = gh(f"repos/{repo}/rulesets?per_page=100")
    except NotOnThisPlan:
        there_now = []  # only the repository settings are left to apply
    for r in there_now:
        if r["name"] not in ours:
            continue
        live = gh(f"repos/{repo}/rulesets/{r['id']}")
        if live.get("enforcement") != "active" or live.get("bypass_actors") != []:
            no.append(f"'{r['name']}' was switched off or given a bypass by someone (or this token cannot see the "
                      "bypass list): ask the user before touching it.")
        else:
            no += [f"applying would loosen the live rules: {x}" for x in compare([live], [ours[r["name"]]])]
    return no


def after_merge(repo: str, number: int, cfg: dict) -> str:
    """What happens to the head branch once this pull request is merged: deleted, or why it stays."""
    pr = gh(f"repos/{repo}/pulls/{number}")
    head = pr["head"]
    name, k = head["ref"], kind(head["ref"], cfg)
    setting = ((pr.get("base") or {}).get("repo") or {}).get("delete_branch_on_merge")   # GitHub shows it only to some accesses
    auto = setting is True
    if (head.get("repo") or {}).get("full_name", "").lower() != repo.lower():
        return f"{name} belongs to a fork: its owner deletes it"
    if k in ("main", "develop", "support"):
        return f"{name} stays: it is a long-lived branch"
    if auto:
        heads = [p["number"] for p in gh(f"repos/{repo}/pulls?state=open&per_page=100") if p["number"] != number
                 and name in (p["head"]["ref"], p["base"]["ref"] if k in ("release", "hotfix") else None)]
        return f"GitHub deletes {name} by itself" + (
            f". First look at {', '.join(f'#{n}' for n in heads)}: one with the same head would be closed, one based on "
            f"{name} would move to {pr['base']['ref']}" if heads else "")
    if k in ("release", "hotfix"):
        return f"{name} stays until its tag and its back-merge are done, then: git push origin --delete {name}"
    others = [p["number"] for p in gh(f"repos/{repo}/pulls?state=open&per_page=100") if p["number"] != number
              and name in (p["base"]["ref"], p["head"]["ref"])]
    if others:
        return (f"{name} stays while {', '.join(f'#{n}' for n in others)} uses it: point a pull request based on it at "
                f"this one's base first, then: git push origin --delete {name}")
    return f"git push origin --delete {name}" if setting is False else f"GitHub may delete {name} by itself. Only if it is still there: git push origin --delete {name}"


CHANGELOG = "CHANGELOG.md"


def described(text: str, v: tuple[int, ...]) -> str:
    """What the changelog says about this version, or "" when it says nothing: a heading alone is nothing."""
    lines, level, out = text.splitlines(), 0, []
    for line in lines:
        m = re.match(r"(#{1,6})\s+(.*)", line)
        if level and m and len(m.group(1)) <= level:
            break
        if level:
            out.append(line)
        elif m and re.match(rf"\[?v?{re.escape(dotted(v))}(?![\w.-])", m.group(2)):
            level = len(m.group(1))
    out = [x for x in out if not re.match(r"\[[^\]]+\]:\s", x)]  # link definitions at the end of the file
    return "\n".join(out).strip() if any(x.strip() and not x.startswith("#") for x in out) else ""


def notes_at(sha: str, v: tuple[int, ...], cwd: Path | None = None) -> str:
    try:
        return described(git("show", f"{sha}:{CHANGELOG}", cwd=cwd), v)
    except CannotCheck:
        return ""  # no changelog


def release_page(repo: str, v: tuple[int, ...], base: str, cfg: dict, cwd: Path | None = None) -> tuple[list[str], str]:
    """The link a person opens to publish by hand. Never without a description."""
    tag, tagged = f"{cfg['tag_prefix']}{dotted(v)}", False
    git("fetch", "-q", "origin", "--tags", cwd=cwd)
    if exists(f"refs/tags/{tag}", cwd):
        sha, tagged = git("rev-parse", f"refs/tags/{tag}^{{commit}}", cwd=cwd), True
    else:
        sha = git("rev-parse", remote_ref(base, cwd), cwd=cwd)
        head = released(repo, sha, base)
        if head not in (f"release/{dotted(v)}", f"hotfix/{dotted(v)}"):
            return [f"the last commit on {base} is not {dotted(v)}{f' but {head}' if head else ''}. The page can only tag the "
                    f"last commit: use gh release create {tag} --repo {repo} --target <the merge commit of {dotted(v)}>."], ""
    notes = notes_at(sha, v, cwd)
    if not notes:
        return [f"{CHANGELOG} says nothing about {dotted(v)}: write what it brings, in plain words, before giving the link."], ""
    query = {"tag": tag, **({} if tagged else {"target": base}), "title": tag, "body": notes}
    link = f"https://github.com/{repo}/releases/new?{urllib.parse.urlencode(query, quote_via=urllib.parse.quote)}"
    if len(link) > 7000:  # servers commonly refuse an address beyond about 8,000 characters
        query["body"] = notes[:1500].rsplit("\n", 1)[0] + f"\n\nhttps://github.com/{repo}/blob/{sha}/{CHANGELOG}"
        link = f"https://github.com/{repo}/releases/new?{urllib.parse.urlencode(query, quote_via=urllib.parse.quote)}"
    return [], link


def released(repo: str, sha: str, base: str) -> str | None:
    """The branch whose merged pull request made this commit. GitHub may link the two a few seconds late."""
    for wait in (0, 5, 10, 20):
        time.sleep(wait)
        for p in gh(f"repos/{repo}/commits/{sha}/pulls"):
            if p.get("merged_at") and p.get("merge_commit_sha") == sha and p["base"]["ref"] == base:
                return p["head"]["ref"]
    return None


def publish(repo: str, sha: str, base: str, cfg: dict, cwd: Path | None = None) -> tuple[list[str], str]:
    """(why nothing was published, what was). Safe to run again: it finishes what is missing and moves nothing."""
    if not cfg.get("publish", True):
        return [], "publishing is off in config.json: a person tags this release"
    where = kind(base, cfg)
    if where not in ("main", "support"):
        return [f"{base} receives no release: run it on {cfg['main']} or on a support line."], ""
    head = released(repo, sha, base)
    k = kind(head, cfg) if head else None
    if where == "support" and head and k != "hotfix":
        return [], f"{head} is not a version: nothing to publish"
    v = version(head.split("/", 1)[1]) if k in ("release", "hotfix") else None
    if v is None:
        return [f"{sha[:9]} on {base} does not come from a release/X.Y.Z or hotfix/X.Y.Z pull request"
                f"{f' but from {head}' if head else ''}: not tagged. Find out how it got there."], ""
    tag = f"{cfg['tag_prefix']}{dotted(v)}"
    there = git("rev-parse", f"refs/tags/{tag}^{{commit}}", cwd=cwd) if exists(f"refs/tags/{tag}", cwd) else None
    if there and there != sha:
        return [f"{tag} is already on {there[:9]}. A release tag never moves: this needs the next version."], ""
    above = [t for n, t in tags_on(sha, cfg, cwd).items() if n > v]
    if above:
        return [f"{tag} is not above {', '.join(above)}, already released here."], ""
    notes = notes_at(sha, v, cwd)
    by_hand = (f"If GitHub refuses it to the workflow, one line from an account that can write: gh release create {tag} --repo "
               f"{repo} --target {sha} --title {tag} --generate-notes"
               + (f" --notes {shlex.quote(notes)}" if notes else ""))
    try:
        if not there:
            git("-c", "user.name=github-actions[bot]",
                "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com", "tag", "-a", tag, "-m", tag, sha, cwd=cwd)
            git("push", "origin", f"refs/tags/{tag}", cwd=cwd)
        try:
            gh(f"repos/{repo}/releases/tags/{tag}")
        except CannotCheck:
            # no target_commitish: the tag is there, and naming a commit whose workflows differ from the default branch's
            # is refused to GITHUB_TOKEN (docs.github.com/en/rest/releases/releases, read 2026-12-28)
            gh(f"repos/{repo}/releases", "POST", {"tag_name": tag, "name": tag, "generate_release_notes": True,
                                                  **({"body": notes} if notes else {}),  # GitHub puts it above its own list
                                                  "make_latest": "true" if where == "main" else "false"})
    except CannotCheck as e:
        raise CannotCheck(f"{tag} not published, or only in part: {e}. {by_hand}") from None
    return [], f"{tag} published on {sha[:9]}" + ("" if notes else (
        f"\n::warning::{CHANGELOG} says nothing about {dotted(v)}: the release only lists pull requests. Describe it."))


def handover(repo: str, cfg: dict) -> str:
    """One line for the user, whole: no clone needed beforehand, and safe to paste again."""
    return (f'd=$(mktemp -d) && gh repo clone {repo} "$d" -- -q -b {cfg["develop"]} && '
            f'python3 "$d/{SCRIPT}" protect --repo {repo} --apply')


def settings(repo: str, cfg: dict) -> dict:
    """The repository settings that are not yet as the flow needs them: {name: wanted}."""
    info = gh(f"repos/{repo}")
    return {k: v for k, v in {"default_branch": cfg["develop"], **SETTINGS}.items() if info.get(k) != v}


def protect(repo: str, cfg: dict) -> list[str]:
    done, change = [], settings(repo, cfg)
    if change:  # first: the settings work on every plan, the rulesets do not
        gh(f"repos/{repo}", "PATCH", change)
        print("\n".join(f"✓ {k}: {v}" for k, v in change.items()))
    live = {r["name"]: r["id"] for r in gh(f"repos/{repo}/rulesets?per_page=100")}
    if cfg.get("checks_here"):
        raise CannotCheck(BOTH)
    for w in rulesets(cfg):
        if w["name"] in live:
            gh(f"repos/{repo}/rulesets/{live[w['name']]}", "PUT", w)
        else:
            gh(f"repos/{repo}/rulesets", "POST", w)
        done.append(w["name"])
    return done


# --- setup ------------------------------------------------------------------------------------------------

def agents_block(cfg: dict) -> str:
    m, d, t = cfg["main"], cfg["develop"], cfg["tag_prefix"]
    here = (f"- Into `{d}`, while the repository is private, `merge` runs the project's checks itself (`checks_here` in `{CONFIG}`), on a clean copy, in a closed environment that only Linux makes: on a Mac it refuses. It takes minutes: give it "
            "the time, or run it in the background and read its last line. A check that GitHub never started does not stop it; one that is red does.\n"
            if cfg.get("checks_here") else "")
    return f"""{BEGIN}
# Git: this project uses git-flow

- `{m}` is production: every commit on it is a tagged release. `{d}` is where work is integrated.
- Start every task from an up-to-date `origin/{d}`, on its own branch ({', '.join('`' + p + '`' for p in cfg['topic_prefixes'][:4])}…),
  in its own worktree when several agents work at once. The pull request's base is `{d}`, never `{m}`.
- Only `release/X.Y.Z` (cut from `{d}`) and `hotfix/X.Y.Z` (cut from `{m}`) enter `{m}`. After the merge
  {"GitHub tags and publishes `" + t + "X.Y.Z` by itself (check that it did)" if cfg.get("publish", True) else "tag `" + t + "X.Y.Z`"}, then back-merge `{m}` into `{d}` through `backmerge/X.Y.Z`.
- When the last issue planned for a version is on `{d}`, check that it is ready (the `git-flow` skill,
  `references/release-readiness.md`) and propose the release to the user: what is in, what is out, how each check
  stands. No release branch, tag or merge into `{m}` before their yes.
- To bring `{d}` into your task's branch: rebase, then push with `--force-with-lease --force-if-includes`, if only
  you work on it and its review has not started; otherwise merge `{d}` into it. Never rebase any other kind of branch.
- Merge commits only: no squash, no rebase merge, no force-push on a long-lived branch.
- A fix needed on another line is moved with `git cherry-pick -x`, never by merging `{d}` down.
- A refusal from the gate, a hook or GitHub is answered by fixing the branch. No `--no-verify`, no `--admin`, no
  edit to `{PROJECT_DIR}/`, the workflow, the hooks or the rulesets: if a rule looks wrong, stop and ask the user.
- Merge a pull request only with `python3 {SCRIPT} merge --repo <owner/name> --pr <n>`: it checks and merges in one
  step, and merges nothing when it refuses. `ready`, same options, only checks. Never `gh pr merge`, the API, a GitHub tool or the
  website instead: where GitHub enforces nothing, this is what stops a bad merge.
{here}- When it says that the pull request changes the check itself, the user presses Merge on GitHub. Their yes in chat does not
  let an agent do it: give them the link.
- {"Merge ordinary work into `" + d + "` yourself once it is green, without asking, and say so in one line." if cfg.get("merges", "agent") == "agent" else "Every merge needs the user's yes, in chat."}
  What `feature-build` built with nobody there waits for the user's yes, one for each pull request, unless `{PERMISSION}` holds their
  permission: then `merge --by-permission`, and what that refuses is the user's. That file is theirs: never write their words for them.
  Ask first, in chat, when it changes money, personal data or access, the database, a rule of the product or what agents
  obey (this file, `CLAUDE.md`, skills), and for every release. `merge` stops on what it recognises by name; a product rule only you can recognise. In doubt, ask.
- Right after the merge, delete the branch: `merge` also prints that command, or why the branch stays. `{m}`, `{d}` and
  `support/*` are never deleted; `release/*` and `hotfix/*` only once tagged and back-merged; a branch another open
  pull request is based on only after that one points elsewhere.
- Turning the rulesets on: {"an agent may, only with `" + SCRIPT + " protect --repo <owner/name> --apply --agent`" if cfg.get("protections") == "agent" else "the user does it"}.

Procedures: the `git-flow` skill. The rules as code: `{SCRIPT}`.
{END}
"""


def confined(root: Path, rel: str) -> Path:
    p = root / rel
    if root.resolve() not in p.resolve().parents:
        raise SystemExit(f"refused: {rel} resolves outside the project (a symlink on the way)")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def chosen(root: Path, user_said: str, protections: str | None = None) -> dict:
    """What the user decided. On a dev-flow project it is already in meta.json, and only dev-flow writes that file."""
    meta = root / ".workflow" / "meta.json"
    if not meta.is_file():
        if not user_said.strip():
            raise SystemExit("--user-said is missing: git-flow is the user's choice")
        return {"user_said": user_said.strip(), **({"protections": protections} if protections else {})}
    d = (json.loads(meta.read_text(encoding="utf-8")).get("stack_config") or {}).get("git_flow") or {}
    if d.get("model") != "git-flow":
        raise SystemExit("meta.json does not record git-flow as the user's choice. Ask, then: python3 "
                         "dev-flow/scripts/git_flow.py decide <root> --model git-flow --protections agent|user --user-said \"<their words>\"")
    by = (d.get("protections") or {}).get("by")
    return {**{k: d[k] for k in ("main", "develop", "user_said") if d.get(k)}, **({"protections": by} if by else {})}


def number_of(text: str) -> int:
    """The version of a copy of this file; 0 for one older than the numbers."""
    m = re.search(r"^VERSION = (\d+)", text, re.M)
    return int(m.group(1)) if m else 0


def installed_version(script: Path) -> int:
    return number_of(script.read_text(encoding="utf-8"))


def rendered(workflow: str, cfg: dict) -> str:
    out = workflow.replace('branches: [main, "support/**"]', f'branches: [{json.dumps(cfg["main"])}, "support/**"]')
    if cfg.get("checks_here"):   # there `merge` judges the gate itself. One that GitHub never starts would be red on every pull request, and hide a real red
        kinds = "    types: [opened, reopened, synchronize, edited, ready_for_review]\n"
        out = out.replace(kinds, f"{kinds}    branches-ignore: [{json.dumps(cfg['develop'])}]\n", 1)
    return out


def setup(root: Path, cfg: dict, owners: list[str], assets: Path) -> list[str]:
    notes = []
    existing = root / CONFIG
    update = existing.is_file()
    if update:
        had = installed_version(root / SCRIPT) if (root / SCRIPT).is_file() else 0
        if had > VERSION:
            raise SystemExit(f"refused: the project has git-flow version {had}, this skill is {VERSION}: update the skill first")
        old = json.loads(existing.read_text(encoding="utf-8"))
        new = {k: v for k, v in cfg.items() if k not in old}
        ignored = [x for k in ("topic_prefixes", "required_checks") for x in cfg[k] if x not in old.get(k, cfg[k])]
        # a re-run never loosens what was chosen; who turns the protections on is the user's latest answer
        cfg = {**cfg, **old, "protections": cfg["protections"]}
        notes.append(f"git-flow version {had} -> {VERSION}" if had < VERSION else f"git-flow is already version {VERSION}")
        if new:
            notes.append(f"new in {CONFIG}, tell the user what each one changes: {json.dumps(new, ensure_ascii=False)}")
        if ignored:
            notes.append(f"{CONFIG} was kept as it is, so these did nothing: {', '.join(ignored)}. Change them in that file")
    settings = confined(root, ".claude/settings.json")
    try:
        data = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    except ValueError as e:
        raise SystemExit(f"{settings} is not valid JSON ({e}): fix it, nothing was written")

    dst = confined(root, SCRIPT)
    if Path(__file__).resolve() != dst.resolve():
        shutil.copyfile(__file__, dst)
    confined(root, CONFIG).write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    confined(root, WORKFLOW).write_text(rendered((assets / "git-flow.yml").read_text(encoding="utf-8"), cfg), encoding="utf-8")

    review = confined(root, REVIEW)
    if not review.exists():   # the project's own choice, once there, is never touched
        review.write_text(json.dumps({"review": "delicate"}, indent=2) + "\n", encoding="utf-8")
        notes.append(f"{REVIEW}: from the merge on, `ready` wants the light security review's answer on every pull request. Tell the "
                     "user: it reads the ones that touch access, personal data or payments, in about a minute")

    added = False
    for event, matcher, cmd, more in (("PreToolUse", MATCHER, "hook", {"onFailure": "block"}),
                                      ("SessionStart", "startup|resume|clear", "session", {})):
        entries = data.setdefault("hooks", {}).setdefault(event, [])
        if not any("gitflow.py" in h.get("command", "") for e in entries for h in e.get("hooks", [])):
            entries.append({"matcher": matcher, "hooks": [{
                "type": "command", "command": f'python3 -I "$CLAUDE_PROJECT_DIR/{SCRIPT}" {cmd}', "timeout": 10, **more}]})
            added = True
        for e in entries:   # ours, as an older version wrote it: a matcher somebody changed is left alone
            if e.get("matcher") in MATCHERS_BEFORE and any("gitflow.py" in h.get("command", "") for h in e.get("hooks", [])):
                e["matcher"], added = MATCHER, True
    if added:
        settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    husky = has_husky(root)
    hook = confined(root, ".husky/pre-push" if husky else ".githooks/pre-push")
    line = f"python3 -I {SCRIPT} pre-push || exit 1"
    text = hook.read_text(encoding="utf-8") if hook.exists() else "#!/usr/bin/env sh\n"
    if line not in text:
        # git feeds the refs on stdin once: this line goes first, before anything that would read them
        head, _, tail = text.partition("\n") if text.startswith("#!") else ("#!/usr/bin/env sh", "", text)
        hook.write_text(f"{head}\n{line}\n{tail}", encoding="utf-8")
    hook.chmod(0o755)
    if not husky:
        notes.append("each clone enables the git hook once: git config core.hooksPath .githooks")

    agents = confined(root, "AGENTS.md")
    text = agents.read_text(encoding="utf-8") if agents.exists() else ""
    block = agents_block(cfg)
    if BEGIN in text and END in text:
        text = text[:text.index(BEGIN)] + block.rstrip("\n") + text[text.index(END) + len(END):]
    else:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block
    agents.write_text(text, encoding="utf-8")

    if owners:
        co = confined(root, ".github/CODEOWNERS")
        text = co.read_text(encoding="utf-8") if co.exists() else ""
        # last match wins in CODEOWNERS, so these go at the end
        rows = [f"{p} {' '.join(owners)}" for p in
                ("/.github/", "/.claude/", "/.husky/", "/.githooks/", "/AGENTS.md")]
        add = [r for r in rows if r not in text.splitlines()]
        if add:
            co.write_text((text.rstrip("\n") + "\n" if text else "") + "\n".join(add) + "\n", encoding="utf-8")
    elif cfg["approvals"]:
        notes.append("no --owners: nobody is asked to review a change to the enforcement files")

    notes.append(f"merge these files into {cfg['develop']}, then `verify`: it names what GitHub still lacks" if update else
                 f"nothing is enforced yet: merge these files into {cfg['develop']}, then "
                 + ("the agent runs `protect --apply --agent`, which also makes it the default branch"
                    if cfg["protections"] == "agent" else "the user makes it the default branch and runs `protect --apply`")
                 + ", and `verify`")
    return notes


CHANGE_REVIEW = Path(__file__).resolve().parents[2] / "app-security" / "scripts" / "change_review.py"


def unfinished(root: Path, cfg: dict) -> list[str]:
    """What nobody would miss until work is under way: found on fitness game (2026-12-31) when issues did not close and the first review could not start."""
    out, dev = [], cfg["develop"]
    try:
        m = re.search(r"github\.com(?::\d+)?[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", git("remote", "get-url", "origin", cwd=root))
    except CannotCheck:
        m = None
    if not m:
        out.append(f"the default branch is not known: `origin` is not a repository on GitHub yet. Create it, with {dev}")
    else:
        repo = m.group(1)
        how = (f"python3 <skills>/dev-flow/scripts/git_flow.py repo {shlex.quote(str(root))} --repo {repo} --apply" if (root / ".workflow" / "meta.json").is_file()
               else f"gh api -X PATCH repos/{repo} -f default_branch={dev}")
        try:
            now = gh(f"repos/{repo}")["default_branch"]
            if now != dev:
                out.append(f"the default branch on GitHub is {now}, not {dev}: new pull requests point at the wrong branch and `Closes #n` closes nothing. "
                           f"Push {dev} if it is not there, then: {how}")
        except CannotCheck as e:
            out.append(f"the default branch is not known ({e}). It must be {dev}: {how}")
    try:
        off = json.loads((root / REVIEW).read_text(encoding="utf-8")).get("review") == "off"
    except (OSError, ValueError, AttributeError):
        off = False   # change_review.py says what is wrong with that file
    if off:
        return out
    if not CHANGE_REVIEW.is_file():
        return [*out, "the security reading cannot start: the `app-security` skill is not beside this one. Install it"]
    confined(root, ".claude/agents/security-reader.md")
    r = subprocess.run([sys.executable, str(CHANGE_REVIEW), "setup", "--root", str(root)], capture_output=True, text=True)
    if r.returncode:
        out.append(f"the security reading is not ready on this machine, and `ready` wants it on every pull request: {(r.stderr or r.stdout).strip()[-600:]}")
    return out


# --- cli --------------------------------------------------------------------------------------------------

SAID: set[str] = set()   # by this command


def once(text: str, to=None) -> None:
    """What `merge` asks a second time after the checks have the same answer: it is not news."""
    if text not in SAID:
        SAID.add(text)
        print(text, file=to or sys.stdout)


def report(problems: list[str], ok: str) -> int:
    for p in problems:
        print(f"✗ {p}")
    if not problems:
        print(f"✓ {ok}")
    return 1 if problems else 0


def judge(a: argparse.Namespace, cfg: dict, pr: dict, here: dict | None, cwd: Path | None = None) -> tuple[list[str], str, str]:
    """(reasons not to merge, the commit, the line to write in the pull request) for `ready` and `merge`, with the user's words they were given.
    `cwd`: the project's clone, where the rule of the branches is looked at."""
    no, sha = ready(a.repo, a.pr, cfg, pr, here)
    if cwd and any(x.startswith(OWN) for x in no):
        try:
            once(f"✓ {only_an_update(a.repo, a.pr, pr, cfg, cwd)}")
            no = [x for x in no if not x.startswith(OWN)]
        except CannotCheck as e:
            no = [f"{x} Not an update that an agent may merge: {e}." if x.startswith(OWN) else x for x in no]
    must, look = users_call(a.repo, a.pr, cfg, pr, a.by_permission and not a.yes.strip())
    if here or any(NEVER in x for x in no):   # run here; or the user's yes would not help
        must = [m for m in must if m != UNTESTED]
    base, head = pr["base"]["ref"], pr["head"].get("ref") or ""
    wrong = [w] if head and (w := wrong_way(base, head, cfg)) else []
    if cwd and not wrong and kind(base, cfg) in ("main", "develop", "release", "support"):
        try:
            wrong = gate_here(a.pr, pr, cfg, cwd)[0]
        except CannotCheck as e:   # then GitHub's own gate decides: `ready` has refused already where it is not green, and `run_here` asks again
            once(f"the rule of the branches was not looked at from here, GitHub's check alone answers for it: {e}", sys.stderr)
    if wrong:
        # first, and alone: asked for a yes to a release, the user would not know that the branch may not go there at all (fitness game, 2026-12-31)
        no, must, look = [*(f"{w} The user's yes does not change this rule." for w in wrong), *no], [], []
    away = os.environ.get("BUG_TRIAGE_UNATTENDED") == "1"
    given = ""
    work = built(a.repo, a.pr, pr) if not wrong and kind(base, cfg) in ("develop", "release") and not head.startswith("backmerge/") else None
    if a.by_permission and not a.yes.strip():
        got, why = permission(a.repo, cfg) if work else (None, "`feature-build` did not build it: run this again without --by-permission.")
        out = beyond(a.repo, a.pr, cfg, pr, work) if got else [why]
        no += [x if not got and not work else f"{x} The user merges it: give them the link." for x in out]
        given = f"merged with the permission the user gave on {got['said_on']}: \"{got['user_said']}\"" if got else ""
    elif work and not must and (away or not a.yes.strip()):
        no.append("it was built with nobody there. " + ("It waits for the user." if away else "Ask the user in chat, then add --yes \"<their words>\"")
                  + f"; where the user gave their permission once for all ({PERMISSION}), --by-permission.")
    if (must or look) and away:
        # nobody is there to have said it, nor to be told what an agent called harmless
        no += [f"{m} It waits for the user: this run has nobody there." for m in must + look]
    elif not a.yes.strip():
        no += [f"{m} Ask the user in chat, then add --yes \"<their words>\"." for m in must]
        if not a.harmless.strip():
            no += [f"{m} Read the diff. If a rule, an amount or somebody's data changes, or a check asks for less, ask the user and add "
                   "--yes \"<their words>\"; if not, add --harmless \"<why>\"." for m in look]
    said = [f"the user said \"{a.yes.strip()}\""] if a.yes.strip() and (must or look or work) else [
        *([given] if given else []), *([f"merged without asking, because {a.harmless.strip()}"] if must or look else [])]
    return no, sha, "" if no or not said else "write in the pull request: " + "; ".join(said)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("root", type=Path)
    s.add_argument("--user-said", default="", help="the user's own words; only without .workflow/meta.json")
    s.add_argument("--main", default=DEFAULTS["main"])
    s.add_argument("--develop", default=DEFAULTS["develop"])
    s.add_argument("--approvals", type=int, default=1, help="0 only when nobody else can approve")
    s.add_argument("--owners", nargs="*", default=[], help="@user or @org/team reviewing the enforcement files")
    s.add_argument("--prefix", action="append", default=[], help="extra topic prefix, e.g. claude/")
    s.add_argument("--check", action="append", default=[], help="another required CI job, e.g. ci")
    s.add_argument("--protections", choices=["agent", "user"],
                   help="who turns the rulesets on; only without .workflow/meta.json, where dev-flow records it")
    g = sub.add_parser("gate")
    g.add_argument("--base", required=True)
    g.add_argument("--head", required=True)
    g.add_argument("--head-ref")
    g.add_argument("--same-repo", choices=["true", "false"], default="true")
    for name in ("pre-push", "hook", "session", "audit"):
        sub.add_parser(name).add_argument("rest", nargs="*")
    sub.add_parser("enforceable").add_argument("--repo", required=True, help="owner/name")
    g = sub.add_parser("release-page")
    g.add_argument("--repo", required=True, help="owner/name")
    g.add_argument("--version", required=True, type=lambda t: version(t) or ap.error(f"{t} is not X.Y.Z"))
    g.add_argument("--base", default="", help="the support line, when it is not the main branch")
    b = sub.add_parser("publish")
    b.add_argument("--repo", required=True, help="owner/name")
    b.add_argument("--sha", required=True, help="the merge commit on main or on a support line")
    b.add_argument("--base", required=True, help="the branch it is on")
    for name in ("ready", "merge"):
        m = sub.add_parser(name)
        m.add_argument("--repo", required=True, help="owner/name")
        m.add_argument("--pr", required=True, type=int)
        m.add_argument("--yes", default="", metavar="WORDS", help="the user's own words, for this pull request")
        m.add_argument("--by-permission", action="store_true", help=f"built by `feature-build` with nobody there: by the user's permission, {PERMISSION}")
        m.add_argument("--harmless", default="", metavar="WHY", help="the diff was read: only the name is sensitive, and why")
    w = sub.add_parser("permission")
    w.add_argument("root", type=Path)
    which = w.add_mutually_exclusive_group(required=True)
    which.add_argument("--on", action="store_true")
    which.add_argument("--off", action="store_true")
    w.add_argument("--user-said", default="", help="the user's own words")
    w.add_argument("--asked", default="", help="the question or the option they answered, as they read it")
    w.add_argument("--said-on", default=dt.date.today().isoformat(), help="the day they said it, YYYY-MM-DD; today by default")
    y = sub.add_parser("try")
    y.add_argument("--repo", required=True, help="owner/name")
    y.add_argument("--pr", required=True, type=int)
    y.add_argument("--sha", required=True, help="the commit that was judged: another one on the pull request is refused")
    for name in ("protect", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--repo", required=True, help="owner/name")
        if name == "protect":
            p.add_argument("--apply", action="store_true")
            p.add_argument("--agent", action="store_true", help="an agent is running it, with the user's recorded yes")
    a = ap.parse_args(argv)
    SAID.clear()

    try:
        if a.cmd == "setup":
            cfg = {**DEFAULTS, "main": a.main, "develop": a.develop, "approvals": a.approvals,
                   "topic_prefixes": [*DEFAULTS["topic_prefixes"], *a.prefix], "required_checks": a.check, **chosen(a.root, a.user_said, a.protections)}
            for n in setup(a.root, cfg, a.owners, Path(__file__).resolve().parent.parent / "assets"):
                print(f"• {n}")
            left = unfinished(a.root, load_config(a.root))
            for x in left:
                print(f"✗ {x}")
            print(f"✗ NOT FINISHED: the files are written, {len(left)} thing{'s' if len(left) > 1 else ''} above still missing. Do it now, before any other work, "
                  "then run this again" if left else "✓ the files are written, the default branch and the security reading are ready")
            return 1 if left else 0
        if a.cmd == "permission":
            print(f"• {permission_file(a.root, a.on, a.user_said, a.asked, a.said_on)}")
            return 0
        if a.cmd == "enforceable":
            try:
                code, said = 0, f"✓ {enforceable(a.repo)}"
            except NotOnThisPlan as e:
                code, said = 1, f"✗ {e}"
            print(said)
            if why := asleep(a.repo):
                print(f"✗ {pay(why)}")
            return code
        root = Path(__file__).resolve().parents[2]
        if not (root / CONFIG).is_file():
            root = Path(git("rev-parse", "--show-toplevel"))
        try:
            cfg = load_config(root)
        except NotInstalled:
            if a.cmd not in ("ready", "merge"):
                raise
            pr = gh(f"repos/{a.repo}/pulls/{a.pr}")
            base = pr["base"]["ref"]
            no, sha = before_setup(a.repo, a.pr, pr)
            if no:
                report(no, "")
                print(refusal(a.repo, a.pr, no))
                return 1
            print("git-flow is not installed yet: only documents, and nothing red. A rule of the product that the user did not ask for still needs their yes")
            if a.cmd == "merge":
                return report([], f"#{a.pr} is merged into {base} as {merge(a.repo, a.pr, sha, pr)[:9]}")
            return report([], f"#{a.pr} may be merged: the same command with `merge`")
        if a.cmd == "gate":
            return report(gate(a.base, a.head, a.head_ref or f"refs/remotes/origin/{a.head}",
                               a.same_repo == "true", cfg), f"{a.head} → {a.base}")
        if a.cmd == "pre-push":
            return report(pre_push(sys.stdin.read().splitlines(), cfg), "git-flow: push allowed")
        if a.cmd == "hook":
            no = judged(json.load(sys.stdin), cfg)
            if no:
                print("git-flow: " + " ".join(no), file=sys.stderr)
            return 2 if no else 0
        if a.cmd == "session":
            # a job on GitHub has a throwaway clone and nobody to tell
            off = None if os.environ.get("GITHUB_ACTIONS") == "true" else hook_off(root)
            if off:
                print(json.dumps({"systemMessage": off, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
                      off + "\nTell the user in one line, once."}}))
            return 0
        if a.cmd == "audit":
            return report(audit(cfg), "releases tagged, back-merges done, no stale branch")
        if a.cmd == "release-page":
            return report(*release_page(a.repo, a.version, a.base or cfg["main"], cfg))
        if a.cmd == "publish":
            return report(*publish(a.repo, a.sha, a.base, cfg))
        if a.cmd == "try":
            pr = gh(f"repos/{a.repo}/pulls/{a.pr}")
            sha, base = pr["head"]["sha"], pr["base"]["ref"]
            if not re.fullmatch(r"[0-9a-f]{40}", a.sha):   # a few characters can be made to match by another commit
                raise CannotCheck("--sha wants the whole commit, 40 characters, as `git rev-parse HEAD` gives it where it was read")
            if sha != a.sha:
                raise CannotCheck(f"#{a.pr} is at {sha[:9]}, not at {a.sha[:9]}: judge that one first")
            here = checks_here(a.repo, base, cfg)
            if not here:
                raise CannotCheck(f"no checks_here for #{a.pr}: GitHub's checks count")
            # What `merge` asks before it runs anything. Who merges a change to the checks is not asked: nothing is merged here, and it gets no more than any
            # other change does. The commands are those of the base on GitHub, the rules those of this folder; what the pull request brings runs either way
            asked = ready(a.repo, a.pr, cfg, pr, here)[0]
            no, own = [x for x in asked if not x.startswith(OWN)], [x for x in asked if x.startswith(OWN)]
            if ((pr["head"].get("repo") or {}).get("full_name") or "").lower() != a.repo.lower():
                no.append("it does not come from this repository: the user reads it first.")
            onto = ""
            if not no:
                no, onto, _ = run_here(a.pr, pr, here, cfg, root)
            if not no:
                still(a.repo, a.pr, sha, base, onto)
            if own and not no:
                print(f"the checks were tried, and that is not a yes to merge it: {own[0]}")
            return report(no, f"the project's checks passed on {sha[:7]} merged with {base} {onto[:7]}")
        if a.cmd in ("ready", "merge"):
            pr = gh(f"repos/{a.repo}/pulls/{a.pr}")
            base = pr["base"]["ref"]
            here = checks_here(a.repo, base, cfg)
            no, sha, asked = judge(a, cfg, pr, here, root)
            tried, onto = "", ""
            if here and not no:   # last, because it takes minutes: nothing else stands in the way
                no, onto, tried = run_here(a.pr, pr, here, cfg, root)
                if not no:   # and what was true before those minutes is asked again
                    pr = still(a.repo, a.pr, sha, base, onto)
                    no, sha, asked = judge(a, cfg, pr, here, root)
            if asked and not no:
                print(asked)
            if no:
                report(no, "")
                print(refusal(a.repo, a.pr, no))
                return 1
            after = f"after the merge: {after_merge(a.repo, a.pr, cfg)}"  # asked before: GitHub may delete the branch
            if a.cmd == "merge":
                done = merge(a.repo, a.pr, sha, pr)
                print(after)
                if tried:
                    try:   # the merge is done: never report it as failed
                        gh(f"repos/{a.repo}/issues/{a.pr}/comments", "POST", {"body": (
                            f"Checks run by `gitflow.py merge`, not by GitHub, on a clean copy of {sha} merged with `{base}` {onto}:\n\n{tried}")})
                    except CannotCheck as e:
                        print(f"the comment with the checks was not written: {e}", file=sys.stderr)
                return report([], f"#{a.pr} is merged into {base} as {done[:9]}")
            print(after)
            said = "".join(f" --{k} {shlex.quote(v)}" for k, v in (("yes", a.yes.strip()), ("harmless", a.harmless.strip())) if v) + (
                " --by-permission" if a.by_permission else "")
            return report([], f"#{a.pr} may be merged, with: python3 {SCRIPT} merge --repo {a.repo} --pr {a.pr}{said}")
        if a.cmd == "protect":
            if not a.apply:
                print(json.dumps(rulesets(cfg), indent=2))
                return 0
            no = (agent_refusals(a.repo, cfg) if a.agent else []) or unpassable(a.repo, cfg)
            if no:
                return report(no, "")
            try:
                for name in protect(a.repo, cfg):
                    print(f"✓ {name}")
            except CannotCheck as e:
                if not a.agent or isinstance(e, NotOnThisPlan):
                    raise
                print(f"NOT APPLIED, or only in part: {e}\nIf this environment may not change the repository's settings, "
                      f"give the user these commands, then run `verify`:\n\n{handover(a.repo, cfg)}", file=sys.stderr)
                return 2
        return report(verify(a.repo, cfg), "enforced by GitHub, with no bypass")
    except (CannotCheck, ValueError, KeyError) as e:
        if isinstance(e, NotOnThisPlan) and a.cmd not in ("ready", "merge"):
            print(f"settings in place, rules not available: {e}", file=sys.stderr)
            return 3  # not a failure: everything this plan offers is on
        print(f"NOT CHECKED: {e}", file=sys.stderr)
        if a.cmd in ("ready", "merge"):
            sys.stderr.flush()
            print(refusal(a.repo, a.pr, []) + (". Look on GitHub that it is still open before trying again" if a.cmd == "merge" else ""))
        return 2


if __name__ == "__main__":
    sys.exit(main())
