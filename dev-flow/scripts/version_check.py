#!/usr/bin/env python3
"""Is this dev-flow the latest one on main, and are the files it copied into the project still its own?

    python3 version_check.py [<project-root>]      # the current folder when left out

Nothing updates dev-flow by itself: a clone in a cloud container stays where it was cloned, the skills on a computer
stay as install.sh copied them, and a project keeps its copies until a pull request changes them. So this is asked at
the start of every job. It only reads: it updates nothing, and what it asks git to download goes in a temporary folder.

- **The version.** From git when this is a clone of dev-flow; from `.dev-flow-version`, written by install.sh, when it is
  an installed copy. An install older than that file, a plugin or a `.skill` file has neither: it says it cannot tell.
- **The copies.** Files a project runs that are byte for byte dev-flow's (COPIED). Files generated for the project
  (workflows, lint presets, AGENTS.md blocks) differ by design and are not compared.
- **The pins.** Workflows of the project that download dev-flow at a fixed commit. One that runs only the door is behind when a file
  the door uses changed since, loaded by it or by what it loads (door_files): each new pin costs the project a security review
  and the user a yes. Any other is behind as soon as main moved, because an agent there reads whole skills.

Exit 0: all current. 1: something is behind. 3: nothing found behind, but something could not be checked.
DEV_FLOW_VERSION_CHECK=off skips it, and `waiting.py` inside show_state.py (the test suites, which must not depend on the network).
"""
from __future__ import annotations

import ast
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

SUITE = Path(__file__).resolve().parents[2]          # the folder that holds every skill
REPO = "lukedj78/dev-flow"
REMOTE = f"https://github.com/{REPO}"
STAMP = ".dev-flow-version"                          # install.sh writes it, uninstall.sh removes it
SHA = re.compile(r"[0-9a-f]{40}")

GUARD = "design-md-to-app/scripts/setup_primitives_guard.py <root>"
LINT = "design-md-to-app/scripts/setup_design_lint.py <root>"
# in the project (a glob where a monorepo has one per package) → in dev-flow, and what brings it up to date
COPIED = (
    (".github/git-flow/gitflow.py", "git-flow/scripts/gitflow.py", "git-flow §Updating a project"),
    (".claude/hooks/registry_intake.py", "registry-intake/scripts/registry_intake.py",
     "registry-intake/scripts/registry_intake.py setup <root>"),
    *((f"scripts/guard/{n}", f"design-md-to-app/assets/guard/{n}", GUARD)
      for n in ("primitives-guard.mjs", "eslint.guard.mjs", "oxlint.guard.mjs")),
    *((f"{where}scripts/{n}", f"design-md-to-app/assets/lint/{n}", LINT)
      for n in ("lint-changed.mjs", "lint-debt.mjs") for where in ("", "apps/*/", "packages/*/")),
)
PINS = (re.compile(rf"{REPO}\b[^\n]*?\b([0-9a-f]{{40}})\b"),                                  # git fetch <url> <sha>, uses: …@<sha>
        re.compile(rf"repository:\s*['\"]?{REPO}['\"]?\s*\n\s*ref:\s*['\"]?([0-9a-f]{{40}})\b"))   # actions/checkout


def git(*args: str, at: Path | None = None) -> str | None:
    """stdout, or None when git is missing, fails or takes too long. Never asks for a password."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    try:
        r = subprocess.run(["git", *(["-C", str(at)] if at else []), *args], capture_output=True, text=True, timeout=15,
                           stdin=subprocess.DEVNULL, env={**env, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def is_clone(folder: Path) -> bool:
    """dev-flow's own repository, not a skills folder that happens to sit inside another one (~/.claude under git)."""
    top = git("rev-parse", "--show-toplevel", at=folder)
    return bool(top) and Path(top).resolve() == folder.resolve() and (folder / "install.sh").is_file()


def installed(suite: Path) -> dict:
    """What is running here: {kind: clone|copy|unknown, commit, …}."""
    if is_clone(suite):
        return {"kind": "clone", "commit": git("rev-parse", "HEAD", at=suite), "repo": suite,
                "branch": git("branch", "--show-current", at=suite) or ""}
    try:
        stamp = json.loads((suite / STAMP).read_text(encoding="utf-8"))
        commit = str(stamp["commit"])
        source = Path(str(stamp["source"]))
    except (OSError, ValueError, KeyError, TypeError):
        return {"kind": "unknown", "commit": None}
    if not SHA.fullmatch(commit):
        return {"kind": "unknown", "commit": None}
    return {"kind": "copy", "commit": commit, "repo": source, "folder": suite, "platform": str(stamp.get("platform") or "claude"),
            "edited": stamp.get("edited") is True}


def latest(remote: str) -> str | None:
    out = git("ls-remote", remote, "refs/heads/main")
    sha = (out or "").split("\t")[0]
    return sha if SHA.fullmatch(sha) else None


def missing(have: str, main: str, repo: Path | None, remote: str) -> int | None:
    """How many commits of main `have` lacks; None when it is not known, which is not zero."""
    if have == main:
        return 0
    if repo and repo.is_dir():
        n = git("rev-list", "--count", f"{have}..{main}", at=repo)      # only when both commits are already here
        if n is not None:
            return int(n)
    if remote != REMOTE:
        return None
    try:
        with urllib.request.urlopen(f"https://api.github.com/repos/{REPO}/compare/{have}...{main}?per_page=1", timeout=10) as r:
            return int(json.load(r)["ahead_by"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def commits(n: int | None) -> str:
    return "behind main" if n is None else f"{n} commit{'' if n == 1 else 's'} behind main"


def how(here: dict) -> str:
    """The command that brings this dev-flow to main."""
    at = shlex.quote(str(here["repo"]))
    if here["kind"] == "copy":
        # the folder is always named: one platform can have two (~/.codex/skills beside ~/.codex/dev-flow-skills), and
        # install.sh alone would update its default one and leave this one behind
        var = "CLAUDE_SKILLS_DIR" if here["platform"] == "claude" else "DEV_FLOW_SKILLS_DIR"
        into, flag = f"{var}={shlex.quote(str(here['folder']))}", f"--platform {shlex.quote(here['platform'])}"
        if not here["repo"].is_dir():
            return f"clone {REMOTE} and run there: {into} ./install.sh {flag}"
        return f"git -C {at} checkout main && git -C {at} pull --ff-only && {into} {at}/install.sh {flag}"
    if here["branch"] == "main":
        return f"git -C {at} pull --ff-only"
    if not here["branch"]:
        return f"git -C {at} fetch origin main && git -C {at} checkout --detach FETCH_HEAD"
    return f"this clone is on the branch {here['branch']}: merge main into it, or use a clone that is on main"


def read(path: Path) -> bytes | None:
    try:
        return path.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return None


def number(text: bytes) -> int:
    m = re.search(rb"^VERSION = (\d+)", text, re.M)
    return int(m.group(1)) if m else 0


def old_copies(root: Path, suite: Path) -> list[str]:
    out = []
    for pattern, source, fix in COPIED:
        ours = read(suite / source)
        if ours is None:                 # that skill is not installed here: nothing to compare with
            continue
        for path in sorted(root.glob(pattern)):
            theirs = read(path)
            if theirs is None or theirs == ours:
                continue
            what = "differs from dev-flow's"
            if number(ours):             # the only copy that carries a number
                a, b = number(theirs), number(ours)
                what = (f"version {a or 'without a number'}, dev-flow has {b}" if a < b else
                        f"version {a}, newer than this dev-flow ({b}): update dev-flow, not the project" if a > b else
                        f"version {a} like dev-flow's, but its text differs: somebody changed it")
            out.append(f"{path.relative_to(root)} — {what}" + ("" if "newer than" in what else f" → {fix}"))
    return out


DOOR = "git-flow/scripts/door.py"


def door_files(suite: Path) -> list[str]:
    """What the door runs from: itself, its workflow's model, and every module it loads, however far. Read from the code, so that a
    new import needs no list to update. In doubt it takes one file too many: a name that two skills have counts in both."""
    texts, skills, names = {DOOR: None}, {DOOR.split("/")[0]}, set()
    while True:
        for rel in [r for r, seen in texts.items() if seen is None]:
            tree = ast.parse((suite / rel).read_text(encoding="utf-8"))
            texts[rel] = True
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names.add(node.module.split(".")[0])
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if re.fullmatch(r"[a-z0-9-]{1,64}", node.value) and (suite / node.value / "scripts").is_dir():
                        skills.add(node.value)                      # a folder put on sys.path
                    elif re.fullmatch(r"\w+\.py", node.value):
                        names.add(node.value[:-3])                  # a script loaded by its path
                    elif rel == DOOR and re.fullmatch(r"[\w-]+\.yml", node.value) and (suite / "git-flow" / "assets" / node.value).is_file():
                        texts[f"git-flow/assets/{node.value}"] = True
        new = {f"{s}/scripts/{n}.py" for s in skills for n in names} - set(texts)
        new = {r for r in new if (suite / r).is_file()}
        if not new:
            return sorted(texts)
        texts.update(dict.fromkeys(new))


def changed(old: str, new: str, files: list[str], repo: Path | None, remote: str) -> list[str] | None:
    """Which of these files differ between two commits; None when git cannot tell. GitHub's own comparison stops at 300 files."""
    ask = ("diff", "--name-only", "--no-renames", old, new, "--", *files)
    out = git(*ask, at=repo) if repo and repo.is_dir() else None
    if out is None:                          # a clone made with --depth 1 has only its own commit
        with tempfile.TemporaryDirectory() as tmp:
            at = Path(tmp)
            if git("init", "-q", "--bare", at=at) is None or \
                    git("fetch", "-q", "--depth", "1", "--filter=blob:none", remote, old, new, at=at) is None:   # names only: no contents
                return None
            out = git(*ask, at=at)
    return None if out is None else out.splitlines()


def only_the_door(text: str) -> bool:
    return set(re.findall(r"[a-z0-9-]+/scripts/\w+\.py", text)) == {DOOR}


def pins(root: Path) -> list[tuple[str, str]]:
    found = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        text = (read(path) or b"").decode("utf-8", "replace")
        for sha in sorted({s for p in PINS for s in p.findall(text)}):
            found.append((str(path.relative_to(root)), sha))
    return found


def report(root: Path, suite: Path = SUITE, remote: str = REMOTE) -> tuple[int, list[str]]:
    """(exit code, lines). The first line always says where dev-flow stands."""
    here, main, lines = installed(suite), latest(remote), []
    old = unsure = current = False

    if here["kind"] == "unknown":
        unsure = True
        lines.append(f"⚠ dev-flow: cannot tell which version this is ({suite}): installed before install.sh recorded it, or not by install.sh.")
        lines.append(f"  Install it again from an updated clone of {REMOTE}: ./install.sh --platform <yours> (a plugin: /plugin marketplace update).")
    elif main is None:
        unsure = True
        lines.append(f"⚠ dev-flow: {here['commit'][:7]}; GitHub did not answer, so whether it is the latest was NOT checked.")
    else:
        n = missing(here["commit"], main, here["repo"], remote)
        if n == 0:
            current = True
            lines.append(f"dev-flow: up to date with main ({here['commit'][:7]}).")
        else:
            old = True
            lines.append(f"⚠ dev-flow is {commits(n)}: here {here['commit'][:7]}, main {main[:7]}.")
            lines.append(f"  Before the work: {how(here)}")
            lines.append("  Then read again the SKILL.md files already open: the ones in this conversation are the old ones.")
    if here.get("edited"):
        lines.append("  It was installed from a clone with uncommitted changes: the installed skills may not be that commit's.")

    if root.resolve() != suite.resolve():
        copies = old_copies(root, suite)
        if copies:
            old = True
            lines.append("⚠ Files dev-flow copied into this project that are not the same any more:")
            lines += [f"  - {c}" for c in copies]
            lines.append("  Look at the diff first (the project may have changed one on purpose), then a pull request in the project.")
        behind = []
        for path, sha in pins(root):
            n = missing(sha, main, here.get("repo"), remote) if main else None
            if main is None:
                unsure = True
            elif n != 0:
                why = ""
                if only_the_door((read(root / path) or b"").decode("utf-8", "replace")) and (suite / DOOR).is_file():
                    try:
                        files = changed(sha, main, door_files(suite), here.get("repo"), remote)
                    except (OSError, SyntaxError, ValueError):       # a damaged install: say it was not checked, never stop here
                        files = None
                    if files == []:
                        continue             # main moved, the door did not
                    why = f"; changed for the door since: {', '.join(files)}" if files else "; whether the door changed was NOT checked"
                behind.append(f"  - {path} — {sha[:7]}, {commits(n)}{why}")
        if behind:
            old = True
            lines.append("⚠ Workflows of this project that download dev-flow at a fixed, older commit:")
            lines += behind
            lines.append(f"  Write them again (the door: git-flow/references/door.md) or put {main} there; pull request, the user merges it.")
        if not current:
            lines.append("  The project's files were compared with the dev-flow that is here, not with main: after updating it, run this again.")
    return (1 if old else 3 if unsure else 0), lines


def main() -> int:
    if os.environ.get("DEV_FLOW_VERSION_CHECK") == "off":
        return 0
    if len(sys.argv) > 2 or any(a.startswith("-") for a in sys.argv[1:]):
        print(__doc__)
        return 0 if sys.argv[1:] in (["-h"], ["--help"]) else 2
    code, lines = report(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
