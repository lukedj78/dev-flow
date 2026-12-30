#!/usr/bin/env python3
"""attach.py — put screenshots on a GitHub issue or pull request, as one comment.

    attach.py N --repo O/N --shot "before=.verification/evidence/a.png" --shot "after=.verification/evidence/b.png"
              --only-test-data [--note "Cart at 390 px, in Italian"] [--root <project>]

`--only-test-data` is your word that you looked at each picture and no real person's data, key or token is in it. PNG, JPEG or WebP, 5 MB
each, six at most. Two pictures stand side by side.

GitHub gives its picture upload to people signed in, not to an agent in the cloud. So the files go on a branch of their own,
`claude/screenshots`, which shares no history with the code, and the comment shows them from there. Who can read the
repository can see them; deleting that branch takes them away. Exit 0 posted (or there already), 2 bad input, 3 this environment cannot
push or comment: say in words what the picture shows, and go on. Stdlib, git and gh.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BRANCH = "claude/screenshots"
MAX_BYTES, MAX_SHOTS, TRIES = 5_000_000, 6, 4
# Vercel builds every branch it sees: this one has nothing to build
NO_DEPLOY = '{"git":{"deploymentEnabled":false}}\n'
WHO = {f"GIT_{r}_{k}": v for r in ("AUTHOR", "COMMITTER")
       for k, v in (("NAME", "dev-flow screenshots"), ("EMAIL", "noreply@users.noreply.github.com"))}


class Refused(Exception):
    """Bad input: nothing was sent."""


class Unable(Exception):
    """This environment cannot do it: the work goes on without the picture."""


def kind_of(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None


def plain(text: str) -> str:
    """Words that cannot become a link, a mention, a table cell or HTML."""
    return re.sub(r"\s+", " ", re.sub(r"[\[\]()<>|`@#!*\\]", " ", text)).strip()[:200]


def read_shot(arg: str) -> tuple[str, bytes, str]:
    cuts = [i for i, x in enumerate(arg) if x == "="]   # a label may hold one too, "text at font=32", and so may a path
    at = next((i for i in cuts if Path(arg[i + 1:]).is_file()), cuts[-1] if cuts else len(arg))
    label, path = plain(arg[:at]), arg[at + 1:]
    if not label or not path:
        raise Refused(f'--shot is "what it shows=path", not {arg!r}')
    p = Path(path)
    if not p.is_file():
        raise Refused(f"no picture at {p}")
    if p.stat().st_size > MAX_BYTES:
        raise Refused(f"{p} is over {MAX_BYTES // 1_000_000} MB: take the part that matters")
    data = p.read_bytes()
    kind = kind_of(data)
    if not kind:   # by content: an SVG can carry a script, and a renamed log can carry a secret
        raise Refused(f"{p} is not a PNG, JPEG or WebP picture")
    return label, data, kind


def git(root: Path, *args: str, data: bytes | None = None, env: dict | None = None) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], input=data, capture_output=True,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})
    if r.returncode:
        raise Unable(f"git {args[0]}: {r.stderr.decode(errors='replace').strip()[-300:]}")
    return r.stdout.decode().strip()


def gh(path: str, body: dict | None = None):
    cmd = ["gh", "api", path] + (["-X", "POST", "--input", "-"] if body else [])
    try:
        r = subprocess.run(cmd, input=json.dumps(body) if body else None, capture_output=True, text=True)
    except FileNotFoundError:
        raise Unable("gh is not installed") from None
    if r.returncode:
        raise Unable(f"GitHub refused {path}: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout or "null")


def store(root: Path, number: int, shots: list) -> tuple[str, list[str]]:
    """(the commit that holds them all, their paths in it). Two agents at once: the one refused starts again on the other's."""
    paths = [f"{number}/{hashlib.sha256(d).hexdigest()[:16]}.{k}" for _, d, k in shots]
    problem: Unable | None = None
    for _ in range(TRIES):
        there = git(root, "ls-remote", "origin", f"refs/heads/{BRANCH}")
        parent = there.split()[0] if there else None
        if parent:
            git(root, "fetch", "--quiet", "--no-tags", "origin", f"refs/heads/{BRANCH}")
            have = git(root, "ls-tree", "-r", "--name-only", parent).splitlines()
            if all(p in have for p in paths):
                return parent, paths
        with tempfile.TemporaryDirectory() as tmp:
            env = {"GIT_INDEX_FILE": str(Path(tmp) / "index"), **WHO}
            git(root, "read-tree", *([parent] if parent else ["--empty"]), env=env)
            for path, data in [*zip(paths, (d for _, d, _ in shots)), ("vercel.json", NO_DEPLOY.encode())]:
                blob = git(root, "hash-object", "-w", "--no-filters", "--stdin", data=data)
                git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
            commit = git(root, "commit-tree", git(root, "write-tree", env=env), *(["-p", parent] if parent else []),
                         "-m", f"Screenshots for {number}", env=env)
        try:
            git(root, "push", "--quiet", "origin", f"{commit}:refs/heads/{BRANCH}")
            return commit, paths
        except Unable as e:
            problem = e
    raise problem


def body_of(repo: str, commit: str, shots: list, paths: list[str], note: str, mark: str) -> str:
    pics = [f"![{label}](https://github.com/{repo}/blob/{commit}/{p}?raw=true)" for (label, *_), p in zip(shots, paths)]
    if len(shots) == 2:
        shown = f"| {shots[0][0]} | {shots[1][0]} |\n|---|---|\n| {pics[0]} | {pics[1]} |"
    else:
        shown = "\n\n".join(f"**{label}**\n\n{pic}" for (label, *_), pic in zip(shots, pics))
    return "\n\n".join(x for x in (mark, note, shown) if x)


def attach(number: int, repo: str, shots: list, note: str, root: Path) -> str:
    origin = git(root, "remote", "get-url", "origin")
    if not re.search(rf"[/:]{re.escape(repo)}(\.git)?/?$", origin, re.I):
        raise Refused(f"the project in {root} is not {repo}: run it from that project, or give --root")
    issue = gh(f"repos/{repo}/issues/{number}")
    names = {x["name"].lower() for x in issue["labels"]}
    if any("security" in n for n in names) and gh(f"repos/{repo}")["private"] is not True:
        raise Refused(f"#{number} is about security and the repository is public: a picture shows the hole to everyone")
    key = hashlib.sha256(b"".join(label.encode() + data for label, data, _ in shots)).hexdigest()[:16]
    mark = f"<!-- dev-flow:screenshots {key} -->"
    page = 1
    while True:
        seen = gh(f"repos/{repo}/issues/{number}/comments?per_page=100&page={page}")
        for c in seen:
            if mark in (c["body"] or ""):
                return f"there already: {c['html_url']}"
        if len(seen) < 100:
            break
        page += 1
    commit, paths = store(root, number, shots)
    return gh(f"repos/{repo}/issues/{number}/comments", {"body": body_of(repo, commit, shots, paths, note, mark)})["html_url"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("number", type=int)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--shot", action="append", required=True, metavar="WHAT=PATH")
    ap.add_argument("--only-test-data", action="store_true")
    ap.add_argument("--note", default="")
    ap.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        if a.number < 1 or not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo):
            raise Refused("an issue's number and --repo owner/name")
        if not a.only_test_data:
            raise Refused("look at each picture first: no real person's data, key or token in it. Then add --only-test-data")
        if len(a.shot) > MAX_SHOTS:
            raise Refused(f"{MAX_SHOTS} pictures at most: the ones that show it")
        print(attach(a.number, a.repo, [read_shot(s) for s in a.shot], plain(a.note), a.root))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except Unable as e:
        print(f"not attached: {e}\nSay in words what the picture shows, and go on.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
