#!/usr/bin/env python3
"""How the project uses Git, chosen by the user at the stack decision and recorded with their words.

    git_flow.py decide <root> --model git-flow|free --user-said "<the user's own words>" [--main main] [--develop develop]
                       [--protections agent|user]                # required with git-flow
    git_flow.py decide <root> --model free --assumed "<why>"     # autonomous run: nobody to ask, listed as an assumption
    git_flow.py protections <root> --by agent|user --user-said "<their words>"   # a project that chose before this was asked
    git_flow.py verified <root> --repo <owner/name>              # records it only when GitHub really enforces the flow
    git_flow.py unavailable <root> --why "<private repository on a free plan>"   # GitHub cannot enforce it: a convention
    git_flow.py check  <root>                                    # exit 1 when the gate would refuse

`git-flow`: `develop` collects the work, only releases and hotfixes enter `main`, and the `git-flow` skill installs
what enforces it. `free`: nothing is installed or enforced; dev-flow's habit stays a branch per task and a pull
request to the default branch. The answer lives in `meta.json#stack_config.git_flow`; `git_flow_gate.py` refuses the
first phase with code without it.

`--protections` is who turns GitHub's rules on once the setup is merged: `agent` (nobody is asked again) or `user`
(the agent hands over the command). It is part of the same question, and `show_state.py` shows it until `verified`.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_flow_gate  # noqa: E402
import meta_io  # noqa: E402

BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")


def cmd_decide(a: argparse.Namespace) -> int:
    said, assumed = (a.user_said or "").strip(), (a.assumed or "").strip()
    if bool(said) == bool(assumed):
        print("give either --user-said (the user's own words) or --assumed (an autonomous run)", file=sys.stderr)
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
    if a.model == "free" and (a.root / git_flow_gate.INSTALLED[1]).is_file():
        print("git-flow is installed in this project. Leaving it is a reviewed pull request that removes its files, "
              "and the user deleting the rulesets; record `free` after that.", file=sys.stderr)
        return 1
    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {a.root}", file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    record: dict = {"model": a.model}
    if a.model == "git-flow":
        record.update(main=a.main, develop=a.develop)
    record.update({"user_said": said} if said else {"assumed": assumed})
    record["decided_at"] = now
    if a.model == "git-flow":
        record["protections"] = {"by": a.protections, "user_said": said, "decided_at": now}
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        meta.setdefault("stack_config", {})["git_flow"] = record
        meta["updated_at"] = now
        meta_io.write_json(path, meta)
    print(f"git: {a.model}" + (" — assumed: list it in PRD.md §Open questions" if assumed else ", chosen by the user"))
    if a.model == "git-flow":
        print("next: once the scaffold is committed, the git-flow skill's setup installs the gate")
    return 0


def _update(root: Path, change) -> int:
    """`change(protections, now)` on a project that chose git-flow."""
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {root}", file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        d = git_flow_gate.decision(meta)
        if d.get("model") != "git-flow":
            print("this project did not choose git-flow", file=sys.stderr)
            return 1
        d["protections"] = change(d.get("protections") or {}, now)
        meta["updated_at"] = now
        meta_io.write_json(path, meta)
    return 0


def cmd_protections(a: argparse.Namespace) -> int:
    said = a.user_said.strip()
    if not said:
        print("--user-said is empty: only the user's own words give this step away", file=sys.stderr)
        return 1
    code = _update(a.root, lambda _, now: {"by": a.by, "user_said": said, "decided_at": now})
    if code == 0:
        print(f"protections: turned on by the {a.by}. If git-flow is already installed, run its setup again and merge "
              "the pull request: the choice counts once it is in .github/git-flow/config.json")
    return code


def cmd_verified(a: argparse.Namespace) -> int:
    script = a.root / git_flow_gate.INSTALLED[0]
    if not script.is_file():
        print("git-flow is not installed in this project", file=sys.stderr)
        return 1
    r = subprocess.run([sys.executable, "-I", str(script.resolve()), "verify", "--repo", a.repo], cwd=a.root)
    if r.returncode:
        return r.returncode
    return _update(a.root, lambda p, now: {
        **{k: v for k, v in p.items() if k != "unavailable"}, "verified_at": now})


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
    d.add_argument("--assumed", help="why `free` was taken without asking (autonomous runs only)")
    d.add_argument("--main", default="main")
    d.add_argument("--develop", default="develop")
    d.add_argument("--protections", choices=("agent", "user"), help="who turns GitHub's rules on (git-flow only)")
    d.set_defaults(func=cmd_decide)
    p = sub.add_parser("protections")
    p.add_argument("root", type=Path)
    p.add_argument("--by", required=True, choices=("agent", "user"))
    p.add_argument("--user-said", required=True, help="the user's choice, quoted")
    p.set_defaults(func=cmd_protections)
    u = sub.add_parser("unavailable")
    u.add_argument("root", type=Path)
    u.add_argument("--why", required=True, help="why GitHub cannot enforce the rules here")
    u.set_defaults(func=cmd_unavailable)
    v = sub.add_parser("verified")
    v.add_argument("root", type=Path)
    v.add_argument("--repo", required=True, help="owner/name")
    v.set_defaults(func=cmd_verified)
    c = sub.add_parser("check")
    c.add_argument("root", type=Path)
    c.set_defaults(func=cmd_check)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
