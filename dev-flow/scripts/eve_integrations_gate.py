"""The eve-integrations gate, shared by update_meta.py (blocks the scaffold) and show_state.py (warns).

A project with an eve agent looks at what the catalogues already offer before it builds: the user gets a short
list with a reason for each item and picks. What the gate enforces is that the look happened, never that something
was installed: "none of them" is a valid answer. The way out is a skip with its reason.

How the look is done: eve-agent/references/integrations-tour.md. The record is written by eve_integrations.py.
"""

from __future__ import annotations

from pathlib import Path


def applies(meta: dict) -> bool:
    stack = meta.get("stack") or {}
    return stack.get("agent") == "eve" or stack.get("framework") == "agent"


def decision(meta: dict) -> dict:
    d = (meta.get("stack_config") or {}).get("eve_integrations")
    return d if isinstance(d, dict) else {}


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def verify(root: Path, meta: dict) -> tuple[bool, str]:
    """(passes, explanation). Never raises."""
    if not applies(meta):
        return True, "no eve agent in this project"
    d = decision(meta)
    if not d:
        return False, "nobody has looked yet at which ready-made integrations this eve agent could use."
    if "skipped" in d:
        if _text(d["skipped"]):
            return True, f"integrations tour skipped: {_text(d['skipped'])}"
        return False, "stack_config.eve_integrations.skipped has no reason: a skip says why."
    if not isinstance(d.get("chosen"), list):
        return False, "stack_config.eve_integrations has no `chosen` list (an empty one is a valid answer)."
    if not _text(d.get("user_said")) and not (_text(d.get("assumed")) and not d["chosen"]):
        return False, "stack_config.eve_integrations has no user_said: only the user picks what gets installed."
    listed = _text(d.get("list"))
    if not listed or not (Path(root) / listed).is_file():
        return False, f"the list shown to the user is missing: {listed or 'stack_config.eve_integrations.list is empty'}"
    return True, f"integrations looked at: {', '.join(map(str, d['chosen'])) or 'none chosen'} (list: {listed})"


def remedy(root: Path) -> str:
    script = Path(__file__).resolve().parent / "eve_integrations.py"
    return ("  Fix:  do the tour (eve-agent/references/integrations-tour.md), show the user the list, then\n"
            f"        python3 {script} record {root} --list docs/eve-integrations.md "
            "--chosen <kind/name,…|none> --user-said \"<their words>\"\n"
            "        --asked \"<the question>\" --option <kind/name>=\"<as shown>\" … --option none=\"<as shown>\"\n"
            f"  Skip: ask the user, then python3 {script.with_name('steps.py')} skip {root} --step integrations …\n"
            f"        (a project that began before the steps: python3 {script} skip {root} --reason \"<why>\")")
