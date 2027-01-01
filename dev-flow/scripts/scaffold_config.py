#!/usr/bin/env python3
"""scaffold_config.py — the configuration a web app is about to be created with, and the user's yes on it.

    scaffold_config.py <root>        every value, for the user to read; exit 0 when they confirmed these values, 1 when not

Run it right before the command that creates the app. On a real project (2026-12-30) an agent confirmed the configuration
in the user's place, and nothing in the project said so. The yes is recorded like the other choices:

    choices.py record <root> --choice scaffold --answer confirmed --asked "<the configuration as shown, and the question>" \\
        --option confirmed="<as shown>" --option changes="<as shown>" --user-said "<their words>"

The record keeps the values (`given`): when one changes before the app exists, the question is open again.
`set-phase scaffolded` refuses without it, on the projects that keep the list of choices.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
import ui_library  # noqa: E402
import ui_library_gate  # noqa: E402

CHOICE = "scaffold"
# value in `stack`: (what the user reads, the value when nothing is written; None = it has to be decided first)
SHADCN = {"ui_base": ("primitives", None), "shadcn_preset": ("preset", "none"), "base_color": ("base colour", "neutral"),
          "ui_theme": ("theme", "from DESIGN.md"), "icon_library": ("icons", "lucide"), "css_variables": ("CSS variables", True), "rtl": ("right to left", False)}
# create-next-app 16.5.3 writes `cacheComponents` and `partialPrefetching` on, whatever it is asked (measured 2026-12-30)
WEB = {"instant_navigation": ("instant navigation (Cache Components + Partial Prefetching; create-next-app turns it on)", None)}


def applies(meta: dict) -> bool:
    return ui_library_gate.applies(meta)


def rows(meta: dict) -> dict:
    """key → (label, value): `stack`, or `stack.monorepo.web` in a monorepo, with the documented defaults."""
    stack = meta.get("stack") or {}
    web = (stack.get("monorepo") or {}).get("web") or {}
    ui = ui_library_gate.web_ui(stack)
    out = {"framework": ("framework", stack.get("framework")), "ui": ("component library", ui)}
    for key, (label, default) in {**(SHADCN if ui == "shadcn" else {}), **WEB}.items():
        now = next((x[key] for x in (web, stack) if x.get(key) is not None), default)
        out[key] = (label, now)
    return out


def config(meta: dict) -> dict:
    return {k: v for k, (_, v) in rows(meta).items()}


def shown(value: object) -> str:
    return {True: "on", False: "off", None: "TO DECIDE"}.get(value, value) if isinstance(value, (bool, type(None))) else str(value)


def undecided(meta: dict) -> list:
    return [k for k, v in config(meta).items() if v is None]


def plain(text: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", text.lower()).split())


def registry(meta: dict) -> str | None:
    """The user's own registry, `@ui-agent`: the library they know, where `ui-sdk` is only what it runs on."""
    return ((meta.get("stack") or {}).get("ui_registry") or {}).get("namespace")


def reads(meta: dict, key: str, value: str, question: str) -> bool:
    """Is this value in the question? As a person writes it: `UI SDK`, `Material UI`, the name of their registry."""
    if key == "ui" and (own := registry(meta)) and re.search(rf"\b{re.escape(plain(own))}\b", plain(question)):
        return True
    return plain(value) in plain(question) or key == "ui" and value in ui_library.SIGNALS and bool(ui_library.SIGNALS[value].search(question))


def refusal(meta: dict, question: str) -> str | None:
    """Why this question cannot stand for a yes on the configuration."""
    if missing := undecided(meta):
        return f"{', '.join(missing)}: still to decide. Ask, write it in stack, then show the configuration"
    absent = [f"{k}={v}" for k, v in config(meta).items() if isinstance(v, str) and k != "ui_theme" and v != "none" and not reads(meta, k, v, question)]
    return f"the question does not show {', '.join(absent)}: the user confirms what they read. Show every value" if absent else None


def problem(meta: dict) -> str | None:
    if not applies(meta):
        return None
    record = ((meta.get("stack_config") or {}).get("choices") or {}).get(CHOICE)
    if not isinstance(record, dict) or record.get("answer") != "confirmed":
        return "the configuration the app is created with was never confirmed"
    before, now = record.get("given") or {}, config(meta)
    changed = [f"{k} was {shown(before.get(k))}, now it is {shown(v)}" for k, v in now.items() if before.get(k) != v]
    return f"the configuration changed after the user's yes: {'; '.join(changed)}" if changed else None


def verify(root: Path, meta: dict) -> tuple[bool, str]:
    if "choices" not in (meta.get("stack_config") or {}):
        return True, "a project older than the list of choices"
    why = problem(meta)
    return why is None, why or "confirmed by the user"


def remedy(root: Path) -> str:
    here = Path(__file__).resolve()
    return (f"  Fix: show the user the whole of `python3 {here} {root}`, wait for their answer, then\n"
            f"       python3 {here.with_name('choices.py')} record {root} --choice scaffold --answer confirmed --asked \"<the configuration and the question>\"\n"
            f"       --option confirmed=\"<as shown>\" --option changes=\"<as shown>\" --user-said \"<their words>\" (when they said it earlier: --decided-at)")


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("root", type=Path)
    root = ap.parse_args(argv).root
    meta = meta_io.load_or_exit(root / ".workflow" / "meta.json")
    if not applies(meta):
        print("no web app in this project: nothing to confirm")
        return 0
    for key, (label, value) in rows(meta).items():
        own = f" (your registry {registry(meta)})" if key == "ui" and registry(meta) else ""
        print(f"  {label}: {shown(value)}{own}    [stack.{key}]")
    why = problem(meta)
    print(f"✗ {why}\n{remedy(root)}" if why else "✓ confirmed: create the app")
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
