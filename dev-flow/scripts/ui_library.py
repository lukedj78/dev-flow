#!/usr/bin/env python3
"""The component library, chosen by the user and recorded with their words.

    ui_library.py decide <root> --ui shadcn|base-ui|mui|coss|ui-sdk --offered shadcn,ui-sdk,... \
        --asked "<the question, as the user read it>" --user-said "<the user's own words>" [--registry-namespace @ui-agent --registry-url https://.../r/{name}.json \
        --ui-sdk-version 0.1.0-beta.17] [--ui-base base|radix|aria]
        [--outside "<their words that name it>"]   # the user wrote a library that was not among the options
    ui_library.py decide <root> --ui mui --user-said "<their whole sentence>" --unprompted "<link to it, or the file>"
        # they had named the library before being asked: it counts after their yes on the recap (choices.py confirm)
    ui_library.py check  <root>   # exit 1 when the gate would refuse
    ui_library.py signals <root>  # libraries and registries the brief, PRD and DESIGN.md name

Why this exists (measured 2026-12-19 on cpq-platform): `prd-from-idea` wrote `stack.ui = "shadcn"` as a default
nobody chose and did not even list it among its assumptions; the wireframes were then drawn and approved on
ui-agent's components, and the scaffold installed plain shadcn. Every later gate — the design lint, the
primitives guard, registry intake — checked that the UI was built from *the chosen library*, and none of them
asked whether the library had been chosen at all. A default is not a choice: this records the choice, and
`ui_library_gate.py` refuses the first phase with code, and every later one, without it.

The decision lives in `meta.json#stack_config.ui_decision`; `stack.ui` (or `stack.monorepo.web.ui`) and
`stack.ui_registry` are written from it, so the two cannot disagree on the day it is recorded.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import meta_io  # noqa: E402
import phases  # noqa: E402

UI_CHOICES = ("shadcn", "base-ui", "mui", "coss", "ui-sdk")
UI_BASES = ("base", "radix", "aria")
# Names a brief, PRD or DESIGN.md uses for a component library or registry. A match is a signal to show the
# user next to the question, never an answer.
SIGNALS = {
    "shadcn": re.compile(r"\bshadcn\b", re.I),
    "base-ui": re.compile(r"\bbase[ -]ui\b", re.I),
    "mui": re.compile(r"\b(?:mui|material[ -]ui)\b", re.I),
    "coss": re.compile(r"\bcoss(?:/ui)?\b", re.I),
    "ui-sdk": re.compile(r"\bui[ -]sdk\b", re.I),
    "registry": re.compile(r"\bui-agent\b|\bdesign[- ]system registry\b|\bshadcn registry\b", re.I),
}
SOURCES = (".workflow/_source", ".workflow/PROJECT.md", ".workflow/PRD.md", ".workflow/DESIGN.md",
           "docs/wireframes/screen-inventory.md")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def signals(root: Path) -> dict[str, list[str]]:
    """{library: [file:line, ...]} for every library or registry the project's own documents name."""
    found: dict[str, list[str]] = {}
    files: list[Path] = []
    for rel in SOURCES:
        p = root / rel
        if p.is_dir():
            files += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix in (".md", ".txt"))
        elif p.is_file():
            files.append(p)
    for f in files:
        for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            for name, rx in SIGNALS.items():
                if rx.search(line):
                    found.setdefault(name, []).append(f"{f.relative_to(root)}:{n}")
    return found


def unprompted(a: argparse.Namespace) -> str:
    """The source of a sentence that named the library before the question. ValueError when it cannot stand in for it."""
    if a.asked or a.offered or a.outside or a.delegated:
        raise ValueError("--unprompted is for a library named before the question: no --asked, --offered, --outside or --delegated with it")
    said = a.user_said.lower()
    names = [SIGNALS[a.ui]] if a.ui in SIGNALS else []
    if a.registry_namespace:   # the registry is the choice, and `ui-sdk` only what it runs on
        names = [re.compile(re.escape(a.registry_namespace.lstrip("@").lower()))]
    if not any(rx.search(said) for rx in names):
        raise ValueError(f"these words do not name {a.registry_namespace or a.ui}: what you deduce from them is a question. {asked.ASK}")
    path = a.root / ".workflow" / "meta.json"
    if path.is_file():
        meta = meta_io.load_or_exit(path)
        if not isinstance((meta.get("stack_config") or {}).get("choices"), dict):
            raise ValueError(f"this project began before the list of choices, so no recap waits for the user's yes. {asked.ASK}")
        if (phases.index(meta.get("phase", "empty")) or 0) >= phases.PHASES.index("monorepo_initialized"):
            raise ValueError(f"there is code already, and the recap comes before it: nothing would wait for the user's yes. {asked.ASK}")
    return asked.own_words(a.unprompted, a.user_said, a.root)


def cmd_decide(a: argparse.Namespace) -> int:
    offered = [o.strip() for o in a.offered.split(",") if o.strip()]
    problems = []
    if a.ui not in UI_CHOICES:
        problems.append(f"--ui {a.ui!r} is not one of {', '.join(UI_CHOICES)}")
    outside = source = ""
    if a.unprompted:
        try:
            source = unprompted(a)
        except ValueError as e:
            problems.append(str(e))
    elif a.outside:
        try:
            outside = asked.outside(a.outside, a.user_said, a.ui in offered)
        except ValueError as e:
            problems.append(str(e))
    elif a.ui not in offered:
        problems.append("--offered does not have the library chosen. It lists what the user was shown, and nothing else: if they wrote this one "
                        "themselves, add --outside with their words that name it (or --unprompted, when they had written it before the question); "
                        "otherwise ask again with it among the options")
    if len(offered) < 2 and not a.unprompted:
        problems.append("--offered lists one option: the user was told a library, not asked to choose one")
    if not a.user_said.strip():
        problems.append("--user-said must quote the user's own words; a default or an assumption is not a choice")
    question = ""
    try:
        question = "" if a.unprompted else asked.question(a.asked)
    except ValueError as e:
        problems.append(str(e))
    try:
        asked.when(a.decided_at, None, {}, "")
    except ValueError as e:
        problems.append(str(e))
    if a.delegated is not None and not a.delegated.strip():
        problems.append("--delegated is why you chose this one")
    registry = None
    if a.registry_namespace or a.registry_url:
        if a.ui != "ui-sdk":
            problems.append("a design-system registry is recorded with --ui ui-sdk (contracts.md, `ui_registry`)")
        if not (a.registry_namespace and a.registry_url and a.ui_sdk_version):
            problems.append("a registry needs --registry-namespace, --registry-url and --ui-sdk-version together")
        elif "localhost" in a.registry_url:
            problems.append("--registry-url is the registry's public origin, never localhost")
        registry = {"namespace": a.registry_namespace, "url": a.registry_url, "ui_sdk_version": a.ui_sdk_version}
    if problems:
        print("Refused:", file=sys.stderr)
        for p in problems:
            print(f"  ✗ {p}", file=sys.stderr)
        return 1

    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {a.root}", file=sys.stderr)
        return 2
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        stack = meta.setdefault("stack", {})
        if stack.get("framework") == "monorepo":
            stack.setdefault("monorepo", {}).setdefault("web", {})["ui"] = a.ui
        stack["ui"] = a.ui
        if a.ui_base:
            stack["ui_base"] = a.ui_base
        elif a.ui == "coss":
            stack["ui_base"] = "base"
        elif a.ui != "shadcn":   # it says what shadcn is built on: with another library it would be the old choice, still there
            stack.pop("ui_base", None)
        if registry is not None or "ui_registry" in stack:
            stack["ui_registry"] = registry
        old = meta.setdefault("stack_config", {}).get("ui_decision")
        meta["stack_config"]["ui_decision"] = {
            "ui": a.ui, "registry": registry["namespace"] if registry else None,
            **({"unprompted": source} if source else
               {"offered": offered, "asked": {"question": question, **({"outside": outside} if outside else {})}}),
            "user_said": a.user_said.strip(), "decided_at": asked.when(a.decided_at, old, {"ui": a.ui, "user_said": a.user_said.strip()}, now_iso()),
            **({"delegated": a.delegated.strip()} if a.delegated else {})}
        meta["updated_at"] = now_iso()
        import choices   # here: it reads the other choices' scripts
        choices.carry(path, meta)
        meta_io.write_json(path, meta)
    chosen = a.ui + (f" from {registry['namespace']}" if registry else "")
    if source:
        print(f"component library named by the user before the question: {chosen}. It counts only after their yes on the recap; "
              "say it back to them in one line before the boards are drawn on it")
    else:
        print(f"component library chosen by the user: {chosen} (offered: {', '.join(offered)})")
    other = {k: v for k, v in signals(a.root).items() if k not in (a.ui, "registry") or (k == "registry" and not registry)}
    if other:
        print("⚠ the project's documents also name — read them back to the user if they were not part of the question:")
        for k, where in sorted(other.items()):
            print(f"    {k}: {', '.join(where[:3])}{' …' if len(where) > 3 else ''}")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    import ui_library_gate

    path = a.root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {a.root}", file=sys.stderr)
        return 2
    meta = meta_io.load_or_exit(path)
    passed, why = ui_library_gate.verify(a.root, meta)
    known = (meta.get("stack") or {}).get("framework") or ui_library_gate.applies(meta)
    print(("✗ " if not passed else "✓ " if known else "? ") + why.replace("\n", "\n  "))
    if not passed:
        print(ui_library_gate.remedy(a.root))
    return 0 if passed else 1


def cmd_signals(a: argparse.Namespace) -> int:
    print(json.dumps(signals(a.root), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decide")
    d.add_argument("root", type=Path)
    d.add_argument("--ui", required=True)
    d.add_argument("--offered", default="", help="comma-separated: the options the user was shown")
    d.add_argument("--asked", default="", help="the question, as the user read it")
    d.add_argument("--user-said", required=True, help="the user's choice, quoted")
    asked.add_when(d)
    asked.add_outside(d)
    d.add_argument("--unprompted", default="", metavar="SOURCE",
                   help="the user had named the library before being asked: the link to that message, or the file that holds it (.workflow/_source/)")
    d.add_argument("--delegated", metavar="WHY", help="the user left the choice to you: why this one")
    d.add_argument("--ui-base", choices=UI_BASES)
    d.add_argument("--registry-namespace")
    d.add_argument("--registry-url")
    d.add_argument("--ui-sdk-version")
    d.set_defaults(func=cmd_decide)
    for name, fn in (("check", cmd_check), ("signals", cmd_signals)):
        p = sub.add_parser(name)
        p.add_argument("root", type=Path)
        p.set_defaults(func=fn)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
