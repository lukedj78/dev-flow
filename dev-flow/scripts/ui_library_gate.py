"""The component-library gate, shared by update_meta.py (blocks) and show_state.py (warns).

A web project's component library is the user's choice, recorded with their words by `ui_library.py decide`
in `meta.json#stack_config.ui_decision`. A value in `stack.ui` with no decision behind it is a default someone
wrote — on cpq-platform (2026-12-19) `prd-from-idea` wrote `"shadcn"`, the wireframes were approved on
ui-agent's components, and the scaffold installed plain shadcn with every other gate green.

Checked from the first phase with code (`monorepo_initialized` for a monorepo, `scaffolded` otherwise) and at
every later one, so a project already past the scaffold is refused at its next phase move too. Applies to web
UIs only: Expo's UI is fixed (NativeWind) and an agent-only project has none.
"""

from __future__ import annotations

from pathlib import Path


def web_ui(stack: dict) -> str | None:
    if stack.get("framework") == "monorepo":
        web = (stack.get("monorepo") or {}).get("web") or {}
        return web.get("ui") or stack.get("ui")
    return stack.get("ui")


def web_before_framework(stack: dict) -> bool:
    """Nobody has recorded what is being built yet, and a library for web screens is already there: there is a web UI."""
    return not stack.get("framework") and stack.get("ui") not in (None, "", "none", "nativewind")


def applies(meta: dict) -> bool:
    stack = meta.get("stack") or {}
    if web_before_framework(stack):
        return True
    if stack.get("framework") == "next":
        return True
    if stack.get("framework") == "monorepo":
        return bool((stack.get("monorepo") or {}).get("web")) or bool(stack.get("ui"))
    return False


def verify(root: Path, meta: dict) -> tuple[bool, str]:
    """(passes, explanation). Never raises."""
    if not applies(meta):
        if not (meta.get("stack") or {}).get("framework"):
            return True, "component library not known yet: nobody has recorded what is being built (stack.framework), so this cannot say whether one is needed"
        return True, "component library not applicable: no web UI"
    stack = meta.get("stack") or {}
    ui = web_ui(stack)
    decision = (meta.get("stack_config") or {}).get("ui_decision")
    if not isinstance(decision, dict) or not decision:
        shown = f"stack.ui is {ui!r}" if ui else "stack.ui is not set"
        return False, (f"{shown}, and no one recorded the user choosing it: a default is not a choice. "
                       "Ask which component library — and which registry, if any — the screens are built from.")
    problems = []
    if not str(decision.get("user_said") or "").strip():
        problems.append("stack_config.ui_decision has no user_said: only the user's own words record a choice.")
    offered = decision.get("offered") or []
    # a sentence that named it before the question: choices.py holds the first code until the user confirms it in the recap
    if not decision.get("unprompted") and (not isinstance(offered, list) or len(offered) < 2):
        problems.append("stack_config.ui_decision.offered lists fewer than two options: the user was not asked to choose.")
    if decision.get("ui") != ui:
        problems.append(f"the user chose {decision.get('ui')!r} but the stack says {ui!r}: "
                        "the stack changed without them, or the choice was never written back.")
    registry = (stack.get("ui_registry") or {}).get("namespace") if isinstance(stack.get("ui_registry"), dict) else None
    if (decision.get("registry") or None) != registry:
        problems.append(f"the user chose registry {decision.get('registry')!r} but stack.ui_registry is {registry!r}.")
    drawn = (meta.get("wireframes") or {}).get("ui_library")
    if isinstance(drawn, dict) and (drawn.get("ui"), drawn.get("registry") or None) != (ui, registry):
        problems.append(f"the wireframes were drawn on {drawn.get('ui')!r}"
                        f"{' from ' + str(drawn.get('registry')) if drawn.get('registry') else ''}, the stack installs "
                        f"{ui!r}{' from ' + registry if registry else ''}: the screens would not match their boards.")
    if problems:
        return False, "\n".join(problems)
    return True, f"component library chosen by the user: {ui}{' from ' + registry if registry else ''}"


def remedy(root: Path) -> str:
    script = Path(__file__).resolve().parent / "ui_library.py"
    return (f"  Fix: ask the user (the options and their signals: dev-flow/references/stack-decisions.md), then\n"
            f"       python3 {script} decide {root} --ui <choice> --offered <every option shown> "
            "--asked \"<the question>\" --user-said \"<their words>\"\n"
            "       [--registry-namespace @name --registry-url https://<origin>/r/{name}.json --ui-sdk-version <x>]\n"
            "       or, when they had already named it in a message: --unprompted \"<link, or the file>\" in place of --offered and --asked\n"
            "  There is no opt-out: a project with a web UI has a component library, and someone chose it.")
