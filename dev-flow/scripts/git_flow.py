#!/usr/bin/env python3
"""How the project uses Git, chosen by the user at the stack decision and recorded with their words.

    git_flow.py decide <root> --model git-flow|free --user-said "<the user's own words>"
                       --asked "<the question>" --option git-flow="<as shown>" --option free="<as shown>"
                       [--main main] [--develop develop]
                       [--protections agent|user]                # required with git-flow
    git_flow.py decide <root> --model free --assumed "<why>"     # autonomous run: nobody to ask, listed as an assumption
    git_flow.py protections <root> --by agent|user --user-said "<their words>"   # a project that chose before this was asked
                       --asked "<the question>" --option agent="<as shown>" --option user="<as shown>"
    git_flow.py repo   <root> --repo <owner/name> [--apply]      # the GitHub repository as the choice needs it: at its
                                                                 # creation, on an existing one, again at any time
    git_flow.py verified <root> --repo <owner/name>              # the same as `repo` without --apply
    git_flow.py unavailable <root> --why "<private repository on a free plan>"   # GitHub cannot enforce it: a convention
    git_flow.py check  <root>                                    # exit 1 when the gate would refuse

`git-flow`: `develop` collects the work, only releases and hotfixes enter `main`, and the `git-flow` skill installs
what enforces it. `free`: nothing is installed or enforced; dev-flow's habit stays a branch per task and a pull
request to the default branch. The answer lives in `meta.json#stack_config.git_flow`; `git_flow_gate.py` refuses the
first phase with code without it.

`--asked` and `--option` are what the user read (asked.py): a choice that was not among the options is refused.
`--protections` is who turns GitHub's rules on once the setup is merged: `agent` (nobody is asked again) or `user`
(the agent hands over the command). It is part of the same question, and `show_state.py` shows it until `verified`.

`repo` is the one step for GitHub's settings: the default branch, merge commits only, merged branches deleted by GitHub,
and the rulesets once git-flow's gate is in the repository. It changes only what differs, reads it back, records it.
Exit 0: as it must be. 1: something is missing (named). 2: no access, and it prints the line for the user.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import git_flow_gate  # noqa: E402
import meta_io  # noqa: E402

# with git-flow, as in git-flow/scripts/gitflow.py (SETTINGS): a test keeps the two equal
SETTINGS = {"git-flow": {"delete_branch_on_merge": True, "allow_merge_commit": True, "allow_squash_merge": False,
                         "allow_rebase_merge": False},
            "free": {"delete_branch_on_merge": True}}
GIT_FLOW = r"git[\s_-]*flow"  # in the question or an option: a card about GitHub is not this one
BY = ("agent", "user")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")


def cmd_decide(a: argparse.Namespace) -> int:
    said, assumed = (a.user_said or "").strip(), (a.assumed or "").strip()
    if bool(said) == bool(assumed):
        print("give either --user-said (the user's own words) or --assumed (an autonomous run)", file=sys.stderr)
        return 1
    if assumed and (a.asked or a.option):
        print("--assumed is for a run where nobody was asked: --asked and --option go with --user-said", file=sys.stderr)
        return 1
    if a.delegated is not None and not (said and a.delegated.strip()):
        print("--delegated is why you chose this one, next to the words with which the user left it to you (--user-said)", file=sys.stderr)
        return 1
    if assumed and a.model != "free":
        print("git-flow is never assumed: it changes how everyone works. Assume free, and list it.", file=sys.stderr)
        return 1
    if not BRANCH.fullmatch(a.main) or not BRANCH.fullmatch(a.develop) or a.main == a.develop:
        print("--main and --develop must be two different branch names", file=sys.stderr)
        return 1
    if a.model == "git-flow" and not a.protections:
        print("--protections agent|user is missing: who turns the protections on is part of the same question "
              "(references/stack-decisions.md §How the project uses Git)", file=sys.stderr)
        return 1
    if a.delegated and a.protections == "agent":
        print("the choice of git-flow was left to you, the access to GitHub's settings was not: ask who turns the protections on, or "
              "--protections user", file=sys.stderr)
        return 1
    if a.model == "free" and (a.root / git_flow_gate.INSTALLED[1]).is_file():
        print("git-flow is installed in this project. Leaving it is a reviewed pull request that removes its files, "
              "and the user deleting the rulesets; record `free` after that.", file=sys.stderr)
        return 1
    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {a.root}", file=sys.stderr)
        return 2
    try:
        shown = asked.shown(a.asked, a.option, a.model, git_flow_gate.MODELS, GIT_FLOW) if said else None
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        at = asked.when(a.decided_at, git_flow_gate.decision(meta_io.load_or_exit(path)), {"model": a.model, "user_said": said}, now)
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    record: dict = {"model": a.model}
    if a.model == "git-flow":
        record.update(main=a.main, develop=a.develop)
    record.update({"user_said": said} if said else {"assumed": assumed})
    if shown:
        record["asked"] = shown
    if a.delegated:
        record["delegated"] = a.delegated.strip()
    record["decided_at"] = at
    if a.model == "git-flow":
        record["protections"] = {"by": a.protections, "user_said": said, "decided_at": at}
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        meta.setdefault("stack_config", {})["git_flow"] = record
        meta["updated_at"] = now
        import choices   # here: it reads the other choices' scripts
        choices.carry(path, meta)
        meta_io.write_json(path, meta)
    print(f"git: {a.model}" + (" — assumed: list it in PRD.md §Open questions" if assumed else ", left to you by the user" if a.delegated else ", chosen by the user"))
    if a.model == "git-flow":
        print("next: once the scaffold is committed, the git-flow skill's setup installs the gate")
    return 0


def _record(root: Path, note) -> int:
    """`note(record, now)` changes the recorded choice in place."""
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {root}", file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        note(git_flow_gate.decision(meta), now)
        meta["updated_at"] = now
        meta_io.write_json(path, meta)
    return 0


def _update(root: Path, change) -> int:
    """`change(protections, now)` on a project that chose git-flow."""
    path = root / ".workflow" / "meta.json"
    if path.is_file() and git_flow_gate.decision(meta_io.load_or_exit(path)).get("model") != "git-flow":
        print("this project did not choose git-flow", file=sys.stderr)
        return 1
    return _record(root, lambda d, now: d.update(protections=change(d.get("protections") or {}, now)))


def cmd_protections(a: argparse.Namespace) -> int:
    said = a.user_said.strip()
    if not said:
        print("--user-said is empty: only the user's own words give this step away", file=sys.stderr)
        return 1
    path = a.root / ".workflow" / "meta.json"
    made = git_flow_gate.decision(meta_io.load_or_exit(path)) if path.is_file() else {}
    if a.by == "agent" and made.get("delegated") and made.get("user_said") == said:
        print("those words left you the choice of git-flow. Who turns the protections on is another question: ask it, and quote that answer",
              file=sys.stderr)
        return 1
    try:
        shown = asked.shown(a.asked, a.option, a.by, BY)
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    code = _update(a.root, lambda _, now: {"by": a.by, "user_said": said, "asked": shown, "decided_at": now})
    if code == 0:
        print(f"protections: turned on by the {a.by}. If git-flow is already installed, run its setup again and merge "
              "the pull request: the choice counts once it is in .github/git-flow/config.json")
    return code


def _gh(path: str, method: str = "GET", body: dict | None = None) -> tuple[dict, str]:
    """(answer, error). One of the two is empty."""
    try:
        r = subprocess.run(["gh", "api", "-X", method, path] + (["--input", "-"] if body is not None else []),
                           input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    except FileNotFoundError:
        return {}, "the gh CLI is not installed"
    if r.returncode:
        return {}, (r.stderr or r.stdout).strip()[:300] or "gh failed"
    return (json.loads(r.stdout) if r.stdout.strip() else {}), ""


def paste(repo: str, want: dict) -> str:
    return f"gh api -X PATCH repos/{repo} " + " ".join(
        f"-F {k}={str(v).lower()}" if isinstance(v, bool) else f"-f {k}={v}" for k, v in want.items()) + " --silent"


def _settings(a: argparse.Namespace, d: dict) -> int:
    """The settings that need nothing in the repository but its branches."""
    want = dict(SETTINGS[d["model"]])
    if d["model"] == "git-flow":
        want["default_branch"] = dev = d.get("develop") or "develop"
        _, err = _gh(f"repos/{a.repo}/branches/{dev}")
        if err:
            print(f"{dev} is not readable on {a.repo} ({err}). Push the first commit, then "
                  f"git push origin origin/{d.get('main') or 'main'}:refs/heads/{dev}, and run this again", file=sys.stderr)
            return 2
    info, err = _gh(f"repos/{a.repo}")
    if err:
        print(f"NOT CHECKED: {err}", file=sys.stderr)
        return 2
    change = {k: v for k, v in want.items() if info.get(k) != v}
    if change and a.apply:
        if d["model"] == "git-flow" and (d.get("protections") or {}).get("by") != "agent":
            print(f"the user kept this step. Their line, safe to run again:\n\n{paste(a.repo, want)}", file=sys.stderr)
            return 2
        _, err = _gh(f"repos/{a.repo}", "PATCH", change)
        if err:
            print(f"NOT APPLIED: {err}\nIf this environment may not change the repository's settings, give the user this "
                  f"line, safe to run again, then run this without --apply:\n\n{paste(a.repo, want)}", file=sys.stderr)
            return 2
        info, err = _gh(f"repos/{a.repo}")  # what GitHub has now, not what was sent
        change = {k: v for k, v in want.items() if err or info.get(k) != v}
    for k, v in want.items():
        print(f"✗ {k} is {info.get(k, 'not visible to this token')}, not {v}" if k in change else f"✓ {k}: {v}")
    return 1 if change else 0


def cmd_repo(a: argparse.Namespace) -> int:
    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {a.root}", file=sys.stderr)
        return 2
    d = git_flow_gate.decision(meta_io.load_or_exit(path))
    if d.get("model") not in git_flow_gate.MODELS:
        print("git-flow or free was not chosen yet: the settings depend on it "
              "(references/stack-decisions.md §How the project uses Git)", file=sys.stderr)
        return 1
    script, seen = a.root / git_flow_gate.INSTALLED[0], {}
    if d["model"] == "git-flow" and script.is_file():
        run = [sys.executable, "-I", str(script.resolve())]
        if a.apply:
            code = subprocess.run([*run, "protect", "--repo", a.repo, "--apply", "--agent"], cwd=a.root).returncode
            if code not in (0, 3):
                return code
        code = subprocess.run([*run, "verify", "--repo", a.repo], cwd=a.root).returncode
        if code not in (0, 3):
            return code
        seen = {"verified_at": None} if code == 0 else {"unavailable": {"why": "private repository, free plan"}}
    else:
        code = _settings(a, d)
        if code:
            return code
        if d["model"] == "git-flow":
            print("settings in place. The rules come with the gate: git-flow's setup, then this command again")

    def note(d: dict, now: str) -> None:
        d["repository"] = {"name": a.repo, "checked_at": now}
        if seen:
            p = {k: v for k, v in (d.get("protections") or {}).items() if k not in ("verified_at", "unavailable")}
            if "unavailable" in seen:
                p["unavailable"] = {**seen["unavailable"], "at": now}
            else:
                p["verified_at"] = now
            d["protections"] = p
    return _record(a.root, note)


def cmd_unavailable(a: argparse.Namespace) -> int:
    if not a.why.strip():
        print("--why is empty", file=sys.stderr)
        return 1
    return _update(a.root, lambda p, now: {
        **{k: v for k, v in p.items() if k != "verified_at"}, "unavailable": {"why": a.why.strip(), "at": now}})


def cmd_check(a: argparse.Namespace) -> int:
    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {a.root}", file=sys.stderr)
        return 2
    passed, why = git_flow_gate.verify(a.root, meta_io.load_or_exit(path))
    print(("✓ " if passed else "✗ ") + why)
    if not passed:
        print(git_flow_gate.remedy(a.root))
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decide")
    d.add_argument("root", type=Path)
    d.add_argument("--model", required=True, choices=git_flow_gate.MODELS)
    d.add_argument("--user-said", help="the user's choice, quoted")
    asked.add_arguments(d, git_flow_gate.MODELS)
    asked.add_when(d)
    d.add_argument("--delegated", metavar="WHY", help="the user left the choice to you: why this one")
    d.add_argument("--assumed", help="why `free` was taken without asking (autonomous runs only)")
    d.add_argument("--main", default="main")
    d.add_argument("--develop", default="develop")
    d.add_argument("--protections", choices=BY, help="who turns GitHub's rules on (git-flow only)")
    d.set_defaults(func=cmd_decide)
    p = sub.add_parser("protections")
    p.add_argument("root", type=Path)
    p.add_argument("--by", required=True, choices=BY)
    p.add_argument("--user-said", required=True, help="the user's choice, quoted")
    asked.add_arguments(p, BY)
    p.set_defaults(func=cmd_protections)
    u = sub.add_parser("unavailable")
    u.add_argument("root", type=Path)
    u.add_argument("--why", required=True, help="why GitHub cannot enforce the rules here")
    u.set_defaults(func=cmd_unavailable)
    for name in ("repo", "verified"):
        v = sub.add_parser(name)
        v.add_argument("root", type=Path)
        v.add_argument("--repo", required=True, help="owner/name")
        if name == "repo":
            v.add_argument("--apply", action="store_true", help="change what differs; without it, only read")
        v.set_defaults(func=cmd_repo, apply=False)
    c = sub.add_parser("check")
    c.add_argument("root", type=Path)
    c.set_defaults(func=cmd_check)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
