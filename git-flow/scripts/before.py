#!/usr/bin/env python3
"""before.py — a change is read before it is pushed: a defect found here costs no run of the checks.

    before.py --repo O/N --closes 7 --out DIR      the texts that the door's readers would get, for the branch one is on. Run it from the project
              --asked FILE                         the request, when it is not a GitHub issue
              --base release/1.2.0                 when it does not go where ordinary work goes

It works in a project without a door, and without git-flow. It writes nothing on GitHub, and its answer opens nothing: the checks and the door judge as
before. Apart from door.py, so that a change here is not one more version of the door for the projects. Stdlib only, git 2.38 or later.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import door  # noqa: E402
from door import git  # noqa: E402

CannotCheck = door.gf.CannotCheck


def on_branch(repo: str, tree: Path, to: str) -> tuple[str, list]:
    """(the files of this branch merged with today's `to`, what it changes as GitHub would list it). Only what is committed: it is what a
    push would send."""
    if dirty := git(tree, "status", "--porcelain", "--untracked-files=no").splitlines():
        raise CannotCheck(f"commit first, a reader would not see this: {', '.join(x[3:] for x in dirty[:5])}")
    if new := git(tree, "ls-files", "--others", "--exclude-standard").splitlines():
        print(f"Not in any commit, so nobody reads them: {', '.join(new[:5])}{'…' if len(new) > 5 else ''}")
    here = [x.split() for x in git(tree, "remote", "-v").splitlines() if x.endswith("(fetch)")]
    remote = next((x[0] for x in here if re.split(r"[/:]", x[1].lower().removesuffix(".git"))[-2:] == repo.lower().split("/")), None)
    if not remote:   # a fork's own branch can be old: the work of others would look like this change
        raise CannotCheck(f"no remote of this folder is {repo}")
    base = f"refs/remotes/{remote}/{to}"
    git(tree, "fetch", "-q", remote, f"+refs/heads/{to}:{base}")
    r = subprocess.run(["git", "-C", str(tree), "merge-tree", "--write-tree", base, "HEAD"], capture_output=True, text=True, errors="replace")
    if r.returncode:
        raise CannotCheck(f"it conflicts with {to}: bring it in first, or name with --base the branch it goes into" if r.returncode == 1 else f"git merge-tree (git 2.38 or later): {r.stderr.strip()[-200:]}")
    merged, files = r.stdout.split()[0], []
    names = iter(git(tree, "diff", "-M", "--name-status", "-z", base, merged).split("\0"))
    for status in names:
        if not status:
            break
        old = next(names) if status[0] == "R" else None
        name = next(names)
        text = git(tree, "--literal-pathspecs", "diff", "-M", "--no-color", "--no-ext-diff", "--no-textconv", base, merged, "--", *([old] if old else []), name)
        _, at, lines = text.partition("\n@@ ")
        rows, one = lines.split("\n")[1:], {"filename": name, "status": {"A": "added", "D": "removed", "R": "renamed"}.get(status[0], "modified")}
        one |= {"additions": sum(x.startswith("+") for x in rows), "deletions": sum(x.startswith("-") for x in rows)}
        one["changes"] = one["additions"] + one["deletions"]
        files.append({**one, **({"previous_filename": old} if old else {}), **({"patch": f"@@ {lines}".rstrip("\n")} if at else {"binary": "\nBinary files " in text})})
    if packed := [f["filename"] for f in files if f.get("binary")]:
        print(f"Not text, so nobody reads them: {', '.join(packed[:5])}{'…' if len(packed) > 5 else ''}")
    if not files:
        raise CannotCheck(f"this branch changes nothing in {to}")
    there = {f["filename"]: f["status"] for f in files}.get(door.outcome.BOARD_CHECKS)
    door.mark_measures(files, lambda which: {} if which == "before" and there == "added" else
                       json.loads(git(tree, "show", f"{merged if which == 'after' else base}:{door.outcome.BOARD_CHECKS}")))
    return merged, files


COMMENTS = 40_000   # characters, the newest first: more would take the place of the code


def discussed(repo: str, n: int) -> str:
    """What people who can write to the project said on the issue, the notes that programs keep there left out. On a feature the user's choices are written
    there and nowhere else, and a reader who does not see them asks for them again (fitness game, 2026-12-31). Only here: the door, which merges, believes
    only recorded answers."""
    rows, room = [], COMMENTS
    for c in reversed(door.pages(f"repos/{repo}/issues/{n}/comments")):
        body = (c.get("body") or "").strip()
        if not body or body.startswith("<!--") or c.get("author_association") not in door.fix.tr.TRUSTED or (c.get("user") or {}).get("type") == "Bot":
            continue
        room -= len(body)
        if room < 0:
            print(f"The older comments of #{n} are left out: too long")
            break
        rows.insert(0, body)
    return (f"## Said on issue #{n}\nA choice of the user that is written here is made: it is part of the request. An opinion that the change is right is not.\n\n"
            + "\n\n---\n\n".join(rows)) if rows else ""


DATA = "Everything between the two lines"
ELSEWHERE = ("If the change corrects a defect, the request may name only some of the places that have it. Look for the same defect in everything you are shown, changed or not: one that is left "
             "is a no. Say also what to search for in the rest of the project, that you do not see.\n\n")


def widened(text: str) -> str:
    """Two buttons with the defect of the others were not in the issue, so nobody looked at them before the door did (mini shop, 2027-01-01). Said before the
    data, whose copy of these words changes nothing."""
    return text.replace(DATA, ELSEWHERE + DATA, 1)


def texts(repo: str, closes: list[int], asked: Path | None, out: Path, cfg: dict, to: str) -> None:
    """What the door would have read, before anything is pushed: a defect found here costs no run of the checks."""
    tree = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    if tree.resolve() in (out.resolve(), *out.resolve().parents):
        raise CannotCheck("--out is inside the project: what comes out must not end in a commit")
    issues = [door.gh(f"repos/{repo}/issues/{n}") for n in closes]
    said_ = [*door.asked_in(repo, issues), *filter(None, (discussed(repo, n) for n in closes))] + ([f"## The request\n{asked.read_text(encoding='utf-8')}"] if asked else [])
    branch = git(tree, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if door.gf.kind(branch, cfg) == "hotfix" and to == cfg["develop"] != cfg["main"]:
        raise CannotCheck(f"{branch} does not go into {to}: say --base {cfg['main']}")
    merged, files = on_branch(repo, tree, to)
    print(f"{branch} into {to}.")
    if sum(len(f.get("patch") or "") for f in files) > door.PACKET:
        raise CannotCheck("it is too long to be read whole: split it")
    weight, _, user = door.weigh(files, {x["name"].lower() for i in issues for x in i["labels"]})
    language = door.language_of(repo, cfg)
    door.hand(out, re.sub(r"[^\w.-]+", "-", branch), ["harm"] if weight == "low" else ["harm", "request"], weight, lambda role: widened(door.written(role, language, said_, files, tree, merged)))
    if user:
        print(f"The user will be asked about it: {'; '.join(user)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--closes", type=int, nargs="+", default=[], metavar="N", help="the issues it answers")
    ap.add_argument("--asked", type=Path, help="a file with the request, when no GitHub issue holds it")
    ap.add_argument("--base", help="the branch it goes into: an open release, `main` for a hotfix. Without it, where ordinary work goes")
    ap.add_argument("--out", type=Path, required=True, help="a folder outside the project")
    a = ap.parse_args(argv)
    try:
        if not a.closes and not a.asked:
            raise CannotCheck("say what was asked: --closes N, or --asked FILE")
        info = door.gh(f"repos/{a.repo}")
        own = door.file_at(a.repo, door.gf.CONFIG, info["default_branch"])
        cfg = {**door.gf.DEFAULTS, **own} if own else {**door.gf.DEFAULTS, **dict.fromkeys(("main", "develop"), info["default_branch"])}
        texts(a.repo, a.closes, a.asked, a.out, cfg, a.base or cfg["develop"])
    except (CannotCheck, OSError, UnicodeDecodeError) as e:
        print(f"not read: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
