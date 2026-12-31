#!/usr/bin/env python3
"""ci_scope.py — does this run of the checks have something to check? A private repository pays for every minute.

    python3 ci_scope.py >> "$GITHUB_OUTPUT"      full=true | full=false

It runs inside the job of the checks, after the checkout (`fetch-depth: 2` at least), and the steps that cost look at its answer. A filter
on the workflow (`paths-ignore`) would leave a required check waiting for ever.

Take it from the branch the pull request goes into, never from the pull request (module-add/references/module-ci.md has the step).

- A pull request that changes only documents: no. A document that the code, a test or a script names is part of the app: yes. On a project with git-flow
  only the ordinary work that goes into `develop` is judged so: what goes into a release, or comes from one, is checked whole.
- A run by the clock, on a commit where the same check passed already: no.
- Anything else, and whenever it cannot tell: yes.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import PurePosixPath

# the README and the like, the folder of the documents, dev-flow's notes. A text anywhere else may be a page of the app
DOCUMENT = re.compile(r"[^/]+\.md|docs/.+\.(md|png|jpe?g|webp|svg|pdf|html|json)|\.workflow/.+\.(md|png|jpe?g|webp|html|json)")
# files that name documents without reading them in a check: what to lint, the rules of the branches and of the agents
SILENT = (":(exclude)docs", ":(exclude).workflow", ":(exclude).claude", ":(exclude).githooks", ":(exclude).husky", ":(exclude).github/*",
          ":(exclude,glob)**/*.md", ":(exclude,glob)**/*eslint*", ":(exclude,glob)**/.prettier*", ":(exclude,glob)**/*-lock.*", ":(exclude,glob)**/*.lock")
WORKFLOWS = (":(glob).github/workflows/*.yml", ":(glob).github/workflows/*.yaml", ":(exclude,glob).github/workflows/door.yml",
             ":(exclude,glob).github/workflows/git-flow.yml")
CONFIG = ".github/git-flow/config.json"
SHELL = (":(glob)**/*.sh", ":(glob)**/Makefile", ":(glob)**/Dockerfile*")


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, errors="replace")
    if r.returncode and not (args[0] == "grep" and r.returncode == 1 and not r.stderr.strip()):   # 1: nothing found
        raise RuntimeError(f"git {args[0]}: {r.stderr.strip()[-200:]}")
    return r.stdout


def named(path: str) -> str | None:
    """The first file that names this document, or a folder it is in, where a program would: between quotes, or in a command."""
    p, any_of = PurePosixPath(path), re.escape
    folders = [str(x) for x in p.parents if str(x) != "."]
    # a shell line has no quotes: there the name is enough
    bare = [any_of(p.name), *(rf"(^|[^[:alnum:]_-]){any_of(x)}/?([[:space:]\"'*]|$)" for x in folders)]
    quoted = [rf"[\"'`][^\"'`]*{any_of(p.name)}", rf"[\"'`][^\"'`]*{any_of(p.parent.name)}/{any_of(p.stem)}[\"'`]" if folders else rf"[\"'`][./]+{any_of(p.stem)}[\"'`]",
              *(rf"[\"'`]([^\"'`]*/)?{any_of(x)}/?(\*[^\"'`]*)?[\"'`]" for x in folders), rf"\*{any_of(p.suffix)}[\"'`]"]
    for patterns, where in ((quoted, (".", *SILENT)), (bare, SHELL), (bare, WORKFLOWS)):
        found = git("grep", "-IlE", *(a for x in patterns for a in ("-e", x)), "--", *where).splitlines()
        if found:
            return found[0]
    return None


def of_a_release() -> str | None:
    """With git-flow: this is not ordinary work on its way to develop. The rules are those of the branch it goes into."""
    if not git("ls-tree", "--name-only", "HEAD^1", "--", CONFIG).strip():
        return None
    base, head = os.environ.get("GITHUB_BASE_REF", ""), os.environ.get("GITHUB_HEAD_REF", "")
    if base != json.loads(git("show", f"HEAD^1:{CONFIG}")).get("develop", "develop"):
        return f"it goes into {base or 'a branch that is not said'}"
    return f"it comes from {head or 'a branch that is not said'}" if not head or head.startswith(("release/", "hotfix/", "support/")) else None


def scope(event: str) -> tuple[bool, str]:
    if event == "pull_request":
        if len(git("rev-list", "--parents", "-n", "1", "HEAD").split()) != 3:
            return True, "this is not the merge that GitHub prepares: cannot tell what changed"
        if why := of_a_release():
            return True, why
        files = git("diff", "--name-only", "--no-renames", "HEAD^1", "HEAD").splitlines()
        code = [f for f in files if not DOCUMENT.fullmatch(f)]
        if code or not files:
            return True, f"{len(code)} files that are not documents"
        for f in files:
            if by := named(f):
                return True, f"{f} is a document, and {by} names it"
        return False, "only documents changed, and nothing reads them"
    if event == "schedule":
        r = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/commits/{os.environ['GITHUB_SHA']}/check-runs"
                            f"?check_name={os.environ['GITHUB_JOB']}&filter=all&per_page=100"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[-200:])
        # 15368 is GitHub Actions: another app can write a check with the same name
        if any(x["conclusion"] == "success" and (x.get("app") or {}).get("id") == 15368 for x in json.loads(r.stdout)["check_runs"]):
            return False, "nothing was merged since these checks passed"
    return True, event


def main() -> int:
    try:
        full, why = scope(os.environ.get("GITHUB_EVENT_NAME", ""))
    except (RuntimeError, OSError, KeyError, ValueError, TypeError) as e:
        full, why = True, f"cannot tell ({e})"
    print(f"full={str(full).lower()}")
    print(f"::notice::{'everything is checked' if full else 'nothing to check'}: {' '.join(why.split())}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
