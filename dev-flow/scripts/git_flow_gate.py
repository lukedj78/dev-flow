"""The Git gate, used by update_meta.py: how the project uses Git is decided before there is code.

Two checks at two moments. `verify` at the crossing into the first phase with code: a choice between git-flow and
free is recorded. `verify_installed` from `page_generated` on, only for a project that chose git-flow: its gate is
in the repository, so the choice is not just a line in meta.json. A project scaffolded before this gate existed is
never asked: it has no record, and nothing about it changes.
"""

from __future__ import annotations

from pathlib import Path

MODELS = ("git-flow", "free")
INSTALLED = (".github/git-flow/gitflow.py", ".github/git-flow/config.json", ".github/workflows/git-flow.yml")


def decision(meta: dict) -> dict:
    d = (meta.get("stack_config") or {}).get("git_flow")
    return d if isinstance(d, dict) else {}


def missing(root: Path) -> list[str]:
    return [f for f in INSTALLED if not (root / f).is_file()]


def verify(root: Path, meta: dict) -> tuple[bool, str]:
    """(passes, explanation). Never raises."""
    d = decision(meta)
    if d.get("model") not in MODELS:
        return False, "nobody chose how this project uses Git: git-flow, or free."
    if not str(d.get("user_said") or "").strip() and not (d["model"] == "free" and str(d.get("assumed") or "").strip()):
        return False, "stack_config.git_flow has no user_said: only the user's own words record a choice."
    return True, f"git: {d['model']}"


def remedy(root: Path) -> str:
    script = Path(__file__).resolve().parent / "git_flow.py"
    return ("  Fix: ask the user (dev-flow/references/stack-decisions.md §How the project uses Git), then\n"
            f"       python3 {script} decide {root} --model git-flow|free --user-said \"<their words>\"\n"
            "         --asked \"<the question>\" --option git-flow=\"<as shown>\" --option free=\"<as shown>\"\n"
            "       (with git-flow, also --protections agent|user: who turns GitHub's rules on)")


def verify_installed(root: Path, meta: dict) -> tuple[bool, str]:
    if decision(meta).get("model") != "git-flow":
        return True, "git-flow not chosen"
    gone = missing(root)
    if gone:
        return False, f"the user chose git-flow, but {', '.join(gone)} is missing: nothing checks a pull request."
    return True, "git-flow installed"


def remedy_installed(root: Path) -> str:
    return "  Fix: run the git-flow skill's setup (git-flow/SKILL.md §Step 2)."
