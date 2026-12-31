#!/usr/bin/env python3
"""Mutate `.workflow/meta.json` from the command line.

Four operations:

  1. record-artifact — hash a file on disk and store it in meta.json#artifacts.
     Skills call this after writing/updating any file that's part of the
     contract (DESIGN.md, registry.json, generated pages, schema, etc).
     This is the foundation of the drift-detection model: an artifact
     entry says "skill X wrote this file with this exact content at time T".
     If the on-disk hash drifts later, that artifact is "stale".

  2. set-phase — bump `phase` (only if monotonic forward) and `updated_at`, and record
     the change in history (`action: "set-phase"`, `--skill` names who moved it).

  3. append-history — record a skill run with inputs, outputs, phase delta. A
     `--phase-after` behind the current phase is not applied, and the entry records
     the phase the project actually has (`phase_requested` keeps what was asked).

  4. set — write the fields that hold an answer of the user and have no script of their own:
     `stack.*` and `scrum.plan_scope` / `scrum.velocity_target`. All the pairs are written, or none.
     A field that another script owns is refused, with the name of that script.

Usage:
    # Record an artifact
    python3 update_meta.py <project-root> record-artifact \
        --path .workflow/DESIGN.md \
        --produced-by image-to-design-md
    python3 update_meta.py <project-root> record-artifact \
        --path registry.json \
        --produced-by design-md-to-app \
        --derived-from .workflow/DESIGN.md

    # Set phase
    python3 update_meta.py <project-root> set-phase scaffolded --skill design-md-to-app

    # Append history
    python3 update_meta.py <project-root> append-history \
        --skill design-md-to-app \
        --inputs '{"design_md": ".workflow/DESIGN.md"}' \
        --outputs '["registry.json", "app/showcase/page.tsx"]' \
        --phase-after scaffolded

    # Write what the user chose
    python3 update_meta.py <project-root> set stack.framework=monorepo stack.agent=eve \
        stack.monorepo.topology=web-agent-inapp stack.monorepo.web.framework=next scrum.plan_scope=full
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import meta_io
import phases
from phases import PHASES  # the enum and its legacy aliases live in phases.py, shared with show_state.py


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    """Stream the file through SHA-256. Works for any size."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_meta(root: Path) -> tuple[Path, dict[str, Any]]:
    meta_path = root / ".workflow" / "meta.json"
    if not meta_path.exists():
        sys.stderr.write(f"No .workflow/meta.json at {root}\n")
        sys.stderr.write("Run init_workflow.py first.\n")
        sys.exit(1)
    return meta_path, meta_io.load_or_exit(meta_path)


def save_meta(meta_path: Path, meta: dict[str, Any], checked: str | None = None) -> None:
    """`checked` is passed only by a phase move whose gates just passed: it becomes meta_digest's checked_phase."""
    meta["updated_at"] = now_iso()
    meta_io.write_json(meta_path, meta, phase_checked=checked)


def gate_baseline(meta: dict[str, Any], cur_idx: int) -> int:
    """Where the gates are checked from: the current phase, or the last phase they checked when the current
    one was set by hand. Without this, a phase typed into meta.json skipped its gates, and so did every
    set-phase after it, since each started from the phase already "reached" (AUDIT.md P1-33)."""
    checked = meta_io.checked_phase(meta)
    checked_idx = phases.index(checked)
    if checked_idx is not None and checked_idx < cur_idx:
        sys.stderr.write(f"note: phase {meta.get('phase')!r} was set outside dev-flow's scripts; the gates are "
                         f"checked from {checked!r}, the last phase they passed.\n")
        return checked_idx
    return cur_idx


# ---------------------------------------------------------------------------
# Operation: record-artifact
# ---------------------------------------------------------------------------


def inside(root: Path, path: Path) -> str | None:
    """`path` relative to the project root, or None when it resolves outside it (absolute, `..`, a symlink
    out). Artifact keys stay relative so meta.json is portable; this used to raise a bare ValueError."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return None


def cmd_record_artifact(args: argparse.Namespace) -> int:
    """Hash a file and record it under meta.json#artifacts.

    The artifact path is stored relative to the project root so the meta is
    portable. Hash is computed from the absolute path on disk.

    If the artifact already exists at the same path, its entry is replaced
    (this is the "I just rewrote this file, take a fresh hash" case).
    """
    root = args.project_root.resolve()
    meta_path, meta = load_meta(root)

    target_abs = (root / args.path).resolve()
    if not target_abs.exists():
        sys.stderr.write(f"Cannot record artifact — file does not exist: {target_abs}\n")
        return 1

    rel_path = inside(root, target_abs)
    if rel_path is None:
        sys.stderr.write(f"Cannot record artifact — {target_abs} is outside the project ({root})\n")
        return 1
    sha = sha256_file(target_abs)

    artifacts = meta.setdefault("artifacts", {})
    entry: dict[str, Any] = {
        "sha256": sha,
        "produced_by": args.produced_by,
        "produced_at": now_iso(),
    }
    if args.derived_from:
        # Each input is a path relative to project root. We snapshot which
        # version we derived from by recording its current hash too — that's
        # how we'll later detect that an upstream changed and we're stale.
        deps = []
        for dep_path in args.derived_from:
            dep_abs = (root / dep_path).resolve()
            if not dep_abs.exists():
                sys.stderr.write(f"Cannot derive from missing file: {dep_abs}\n")
                return 1
            dep_rel = inside(root, dep_abs)
            if dep_rel is None:
                sys.stderr.write(f"Cannot derive from {dep_abs} — it is outside the project ({root})\n")
                return 1
            deps.append({
                "path": dep_rel,
                "sha256": sha256_file(dep_abs),
            })
        entry["derived_from"] = deps

    artifacts[rel_path] = entry
    save_meta(meta_path, meta)
    print(f"recorded artifact: {rel_path}  sha256={sha[:12]}…  by={args.produced_by}")
    if args.derived_from:
        print(f"  derived from: {', '.join(d['path'] for d in entry['derived_from'])}")
    return 0


# ---------------------------------------------------------------------------
# Operation: set-phase
# ---------------------------------------------------------------------------


def inventory_refusal(root: Path, meta: dict, cur_idx: int, new_idx: int, current: str, requested: str) -> str | None:
    """Leaving `idea_captured` requires the inventory on record. Looking before building is the cheapest
    step in the flow and the one skipped most, so it is checked where phase moves — in `set-phase` and in
    `append-history --phase-after` alike — and not left to prose."""
    if not cur_idx < PHASES.index("prd_drafted") <= new_idx:
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import inventory_gate

    passed, why = inventory_gate.verify(root, meta)
    if passed:
        return None
    return (
        f"Phase change refused: {current!r} → {requested!r} needs an inventory (does this already exist?).\n"
        + "".join(f"  {line}\n" for line in why.splitlines())
        + inventory_gate.remedy(root) + "\n"
    )


def founder_refusal(root: Path, meta: dict, cur_idx: int, new_idx: int, current: str, requested: str) -> str | None:
    """On the founder path, no PRD before the founder has approved the Playbook. Checked at the crossing into
    `prd_drafted`, through both doors, before the inventory: its remedy is the more specific one, and
    founder-intelligence records the inventory verdict itself. A project without meta.json#founder is
    on the direct path and the gate passes without looking further."""
    if not cur_idx < PHASES.index("prd_drafted") <= new_idx:
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import founder_gate

    passed, why = founder_gate.verify(root, meta)
    if passed:
        return None
    return (
        f"Phase change refused: {current!r} → {requested!r} needs the founder's approval of the Playbook.\n"
        + "".join(f"  {line}\n" for line in why.splitlines())
        + founder_gate.remedy(root) + "\n"
    )


def wireframes_refusal(root: Path, meta: dict, cur_idx: int, new_idx: int, current: str, requested: str) -> str | None:
    """No scaffold before the screens are drawn and approved. The threshold is the first phase where code
    exists — `monorepo_initialized` for a monorepo, `scaffolded` for everything else — so it is checked
    when a project crosses into the monorepo checkpoint or later, through both doors, like the inventory."""
    if not cur_idx < PHASES.index("monorepo_initialized") <= new_idx:
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import wireframes_gate

    passed, why = wireframes_gate.verify(root, meta)
    if passed:
        return None
    return (
        f"Phase change refused: {current!r} → {requested!r} needs an approved wireframe canvas (every screen, desktop + phone).\n"
        + "".join(f"  {line}\n" for line in why.splitlines())
        + wireframes_gate.remedy(root) + "\n"
    )


def release_refusal(root: Path, meta: dict, cur_idx: int, new_idx: int, current: str, requested: str) -> str | None:
    """On a project that opted into release-intelligence, no `deployed` without a Release Manifest — and
    no `high`/`critical` release without a person's recorded yes. Checked at the crossing into `deployed`,
    through both doors. A project without meta.json#release (every project until someone enables it) passes
    without looking further; `release.py disable` lifts the gate and leaves the decision in the file."""
    if not cur_idx < PHASES.index("deployed") <= new_idx:
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_gate

    passed, why = release_gate.verify(root, meta)
    if passed:
        return None
    return (
        f"Phase change refused: {current!r} → {requested!r} needs a Release Manifest, approved where the risk asks for it.\n"
        + "".join(f"  {line}\n" for line in why.splitlines())
        + release_gate.remedy(root) + "\n"
    )


def gate_refusal(root: Path, meta: dict, cur_idx: int, new_idx: int, current: str, requested: str, skill: str = "") -> str | None:
    """Every phase gate, in order. The first refusal is returned; None means the move may happen.

    The one list both doors use: `set-phase` and `append-history --phase-after`. append-history used to
    check only the inventory and the wireframes, so it moved a project past the data-residency, design-lint,
    registry-intake and primitives-guard gates with exit 0 (AUDIT.md §6.2). The bootstrap templates for
    Codex, Gemini and generic runtimes move phase through append-history, so there it was the normal path.
    """
    refusal = founder_refusal(root, meta, cur_idx, new_idx, current, requested)
    if refusal:
        return refusal

    # The steps before the code: done with their skill and their result on disk, or skipped by the user, who was asked.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import steps

    if left := steps.refusal(root, meta, cur_idx, new_idx, skill):
        return (f"Phase change refused: {current!r} → {requested!r} needs every step before it done, or skipped by the user.\n"
                + "".join(f"  {line}\n" for line in left.splitlines()) + steps.remedy(root) + "\n")

    refusal = inventory_refusal(root, meta, cur_idx, new_idx, current, requested)
    if refusal:
        return refusal

    def refused(gate, what: str) -> str | None:
        passed, why = gate.verify(root, meta)
        if passed:
            return None
        return (
            f"Phase change refused: {current!r} → {requested!r} needs {what}.\n"
            + "".join(f"  {line}\n" for line in why.splitlines())
            + gate.remedy(root) + "\n"
        )

    # Crossing into `scaffolded` requires the design lint to be wired, or an explicit
    # opt-out recorded. Checked here because this is where phase moves: a skill that edits
    # meta.json#phase by hand skips it, which is why the skills that scaffold call set-phase.
    # Registry intake is checked at the same crossing: from `scaffolded` on, skills install components.
    scaffold_idx = PHASES.index("scaffolded")
    if cur_idx < scaffold_idx <= new_idx:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import data_residency_gate
        import design_lint_gate
        import eve_integrations_gate
        import registry_intake_gate
        import scaffold_config

        for gate, what in ((data_residency_gate, "a data-residency decision"),
                           (design_lint_gate, "the design lint"), (registry_intake_gate, "registry intake"),
                           (eve_integrations_gate, "the tour of eve's ready-made integrations"),
                           (scaffold_config, "the user's yes on the configuration the app is created with")):
            refusal = refused(gate, what)
            if refusal:
                return refusal

        import boundaries_gate

        passed, why = boundaries_gate.verify(root, meta)
        if not passed:
            return (f"Phase change refused: {current!r} → {requested!r} needs the package boundaries clean.\n"
                    + "".join(f"  {line}\n" for line in why.splitlines()) + boundaries_gate.remedy(root) + "\n")

    # Golden rule 3 at every phase from `scaffolded` on, not only at the crossing: the design lint must
    # carry design/no-handmade-ui and the write-time guard must be installed (or each opted out with a
    # reason). smart-travel built 238 hand-made elements while its phase still said `design_extracted`;
    # a project already past `scaffolded` without them is refused here too — the retrofit is one command.
    if new_idx >= scaffold_idx:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import design_lint_gate
        import primitives_guard_gate

        gates = [(primitives_guard_gate, "the primitives guard (golden rule 3)")]
        if cur_idx >= scaffold_idx:  # at the crossing the design lint was checked above
            gates.insert(0, (design_lint_gate, "the design lint"))
        for gate, what in gates:
            refusal = refused(gate, what)
            if refusal:
                return refusal

    # The component library, chosen by the user, from the first phase with code on — the same threshold as the
    # wireframes, and at every later phase, so a project past its scaffold is refused at its next move too.
    # cpq-platform (2026-12-19) passed every gate above with `stack.ui` a default nobody chose.
    if new_idx >= PHASES.index("monorepo_initialized"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ui_library_gate

        refusal = refused(ui_library_gate, "a component library the user chose")
        if refusal:
            return refusal

    # Page = board: from `page_generated` on, every built screen matches its approved artboard.
    if new_idx >= PHASES.index("page_generated"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import board_check_gate

        refusal = refused(board_check_gate, "every built screen matching its board (page = board)")
        if refusal:
            return refusal

    refusal = (wireframes_refusal(root, meta, cur_idx, new_idx, current, requested)
               or release_refusal(root, meta, cur_idx, new_idx, current, requested))
    if refusal:
        return refusal

    # How the project uses Git: asked before the first code, at the crossing only, so a project scaffolded before
    # this gate existed is not stopped. Once git-flow is chosen, its files must be there from the first page on.
    first_code = PHASES.index("monorepo_initialized")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import git_flow_gate

    if cur_idx < first_code <= new_idx:
        refusal = refused(git_flow_gate, "the user's choice between git-flow and free")
        if refusal:
            return refusal
        # Every choice that is the user's, and their yes on the recap: a question nobody asked shows here, not in the product.
        import choices

        refusal = refused(choices, "the user's choices, all asked and confirmed")
        if refusal:
            return refusal
    if new_idx >= PHASES.index("page_generated"):
        passed, why = git_flow_gate.verify_installed(root, meta)
        if not passed:
            return (f"Phase change refused: {current!r} → {requested!r} needs git-flow installed.\n  {why}\n"
                    + git_flow_gate.remedy_installed(root) + "\n")
    return None


def unknown_phase_refusal(current: object, action: str) -> str:
    return (
        f"Phase change refused: the current phase {current!r} is not a phase this script knows.\n"
        f"  Valid phases: {', '.join(PHASES)}\n"
        f"  It may come from a newer contract, so `{action}` could move the project backwards.\n"
        f"  To reset it on purpose: update_meta.py <root> set-phase <phase> --allow-regress\n"
    )


def cmd_set_phase(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    meta_path, meta = load_meta(root)

    # Normalize aliases (e.g. legacy kebab "module-added" → "module_added")
    requested = phases.normalize(args.phase)

    if requested not in PHASES:
        sys.stderr.write(f"Unknown phase: {args.phase!r}\n")
        sys.stderr.write(f"Valid phases: {', '.join(PHASES)}\n")
        return 1

    current_raw = meta.get("phase", "empty")
    current = phases.normalize(current_raw)
    cur_idx = phases.index(current_raw)
    if cur_idx is None:
        # It may be a phase a newer contract added, so moving it could be a regression nobody can see.
        # It used to count as index -1, which let any move through.
        if not args.allow_regress:
            sys.stderr.write(unknown_phase_refusal(current_raw, f"set-phase {requested}"))
            return 1
        cur_idx = -1  # an explicit reset: every gate up to the target still runs
    new_idx = PHASES.index(requested)

    if new_idx < cur_idx and not args.allow_regress:
        sys.stderr.write(
            f"Phase regression refused: current={current!r} → requested={requested!r}\n"
            f"Use --allow-regress only if you know what you're doing (e.g., manual reset).\n"
        )
        return 1

    refusal = gate_refusal(root, meta, gate_baseline(meta, cur_idx), new_idx, current, requested, args.skill or "")
    if refusal:
        sys.stderr.write(refusal)
        return 1

    # A phase change is recorded, so history never misses a move the project made. Setting the phase it
    # already has changes nothing and records nothing.
    if requested != current_raw:
        entry: dict[str, Any] = {
            "skill": args.skill or "set-phase",
            "action": "set-phase",
            "ran_at": now_iso(),
            "phase_before": current_raw,
            "phase_after": requested,
        }
        if new_idx < cur_idx or args.allow_regress and cur_idx == -1:
            entry["allow_regress"] = True
        meta.setdefault("history", []).append(entry)
    meta["phase"] = requested
    save_meta(meta_path, meta, checked=requested)
    print(f"phase: {current_raw} → {requested}")
    return 0


# ---------------------------------------------------------------------------
# Operation: append-history
# ---------------------------------------------------------------------------


def cmd_append_history(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    meta_path, meta = load_meta(root)

    try:
        inputs = json.loads(args.inputs) if args.inputs else {}
        outputs = json.loads(args.outputs) if args.outputs else []
    except json.JSONDecodeError as e:
        sys.stderr.write(f"--inputs / --outputs must be valid JSON: {e}\n")
        return 1

    # `set-phase` rejects an unknown phase; this used to accept one, write it into
    # history, and then silently skip the bump — so a caller that mistyped got a
    # success line, a history entry naming a phase that does not exist, and a
    # project still sitting on the previous one. Found the first time a new project
    # was taken through the whole flow: `tasks_ready` for `tasks_split`.
    phase_after = None
    if args.phase_after:
        phase_after = phases.normalize(args.phase_after)
        if phase_after not in PHASES:
            sys.stderr.write(f"Unknown phase: {args.phase_after}\n")
            sys.stderr.write(f"Valid phases: {', '.join(PHASES)}\n")
            return 2

    if phase_after:
        cur_raw = meta.get("phase", "empty")
        cur = phases.normalize(cur_raw)
        cur_idx = phases.index(cur_raw)
        if cur_idx is None:
            sys.stderr.write(unknown_phase_refusal(cur_raw, f"append-history --phase-after {phase_after}"))
            return 1
        # Gated only when the phase moves forward: a run recorded at the current phase (rn-upgrade,
        # rn-write-tests) crosses nothing, and one below it is not applied.
        new_idx = PHASES.index(phase_after)
        gate_idx = gate_baseline(meta, cur_idx)
        refusal = gate_refusal(root, meta, gate_idx, new_idx, cur, phase_after, args.skill) if new_idx > gate_idx else None
        if refusal:
            sys.stderr.write(refusal)
            return 1

    phase_before = meta.get("phase")
    entry: dict[str, Any] = {
        "skill": args.skill,
        "ran_at": now_iso(),
        "inputs": inputs,
        "outputs": outputs,
        "phase_before": phase_before,
        "phase_after": phase_after,
    }
    checked = None
    if phase_after:
        cur_idx = phases.index(meta.get("phase", "empty"))
        new_idx = PHASES.index(phase_after)
        if new_idx >= cur_idx:
            meta["phase"] = phase_after
            checked = phase_after  # the gates above ran from the last checked phase up to this one
        else:
            # Behind the current phase: not applied, so not recorded as reached. It used to be written as
            # phase_after anyway, and history then named a phase the project had already left.
            entry["phase_after"] = phase_before
            entry["phase_requested"] = phase_after
            sys.stderr.write(f"note: phase stays {phase_before!r}; {phase_after!r} is behind it and was not applied\n")
    meta.setdefault("history", []).append(entry)

    save_meta(meta_path, meta, checked=checked)
    print(f"history += {{ skill: {args.skill}, phase_after: {args.phase_after} }}")
    return 0


# ---------------------------------------------------------------------------
# Operation: set
# ---------------------------------------------------------------------------

# field: the values it takes (a tuple: one of them; a set: a list of some of them), or the type of a free one. The values are those of
# references/contracts.md §`stack` field that dev-flow's skills can act on.
TEXT, NUMBER, FLAG, WORDS = "a word", "a whole number above zero", "true or false", "a list of words"
FORMS = ("tanstack-form", "react-hook-form")
FIELDS: dict[str, Any] = {
    "stack.framework": ("next", "expo-rn", "monorepo", "agent"),
    "stack.agent": ("eve",),
    "stack.ui": ("nativewind",),
    "stack.monorepo.topology": ("web-mobile", "web-agent", "web-agent-inapp", "web-only"),
    "stack.monorepo.web.framework": ("next",),
    "stack.monorepo.web.forms": FORMS,
    "stack.monorepo.mobile.framework": ("expo-rn",),
    "stack.monorepo.mobile.ui": ("nativewind",),
    "stack.forms": FORMS,
    "stack.route_groups": {"(marketing)", "(auth)", "(app)", "(tabs)"},
    "stack.analytics": {"traffic", "product", "advanced"},
    "stack.ui_base": ("base", "radix", "aria"),
    "stack.locales": WORDS,
    **{f"stack.{k}": FLAG for k in ("rtl", "css_variables", "instant_navigation", "multi_tenant")},
    **{f"stack.{k}": TEXT for k in ("auth", "db", "payments", "deploy", "storage", "cms", "i18n", "nextjs_version", "icon_library",
                                    "shadcn_preset", "base_color", "ui_theme")},
    "scrum.plan_scope": ("first_version", "full"),
    "scrum.velocity_target": NUMBER,
}
# What another script writes, because it keeps the user's words or checks something with it.
OWNED = {"phase": "update_meta.py set-phase", "history": "update_meta.py append-history", "artifacts": "update_meta.py record-artifact",
         "stack.ui": "ui_library.py decide", "stack.monorepo.web.ui": "ui_library.py decide", "stack.ui_registry": "ui_library.py decide",
         "stack.data_residency": "data_residency.py decide", "tracker": "scrum/scripts/meta_tracker.py choose",
         "stack_config.git_flow": "git_flow.py decide", "stack_config.choices": "choices.py record", "stack_config.steps": "steps.py skip",
         "stack_config.service_picks": "data_residency.py pick"}


def field_value(field: str, text: str) -> Any:
    """`text` as the field keeps it. ValueError when the field is not written here, or does not take it."""
    takes = FIELDS.get(field)
    owner = next((s for k, s in OWNED.items() if field == k or field.startswith(k + ".")), None)
    if takes is None:
        raise ValueError(f"{field}: " + (f"written by {owner}" if owner else f"not a field this writes. It writes: {', '.join(FIELDS)}"))
    text = text.strip()
    if text == "null":
        return None
    if isinstance(takes, tuple):
        if text not in takes:
            raise ValueError(f"{field}={text}: one of {', '.join(takes)}, or null" + (f". Any other value is written by {owner}" if owner else ""))
        return text
    if isinstance(takes, set) or takes == WORDS:
        words = [w.strip() for w in text.split(",") if w.strip()]
        if isinstance(takes, set) and (odd := [w for w in words if w not in takes]):
            raise ValueError(f"{field}: {', '.join(odd)} is not one of {', '.join(sorted(takes))} (more than one: separated by commas)")
        if takes == WORDS and not words:
            raise ValueError(f"{field} is empty")
        return words
    if takes == FLAG and text in ("true", "false"):
        return text == "true"
    if takes == NUMBER and re.fullmatch(r"[1-9]\d*", text):
        return int(text)
    if takes == TEXT and re.fullmatch(r"\w[\w.+-]*", text):
        return text
    raise ValueError(f"{field}={text}: {takes}, or null")


def cmd_set(args: argparse.Namespace) -> int:
    root = args.project_root.resolve()
    meta_path, meta = load_meta(root)
    done = []
    try:
        for pair in args.pairs:
            field, eq, text = pair.partition("=")
            field = field.strip()
            if not eq:
                raise ValueError(f"{pair!r}: write field=value")
            new = field_value(field, text)
            *path, last = field.split(".")
            block = meta
            for key in path:
                if not isinstance(block.get(key), dict):
                    block[key] = {}
                block = block[key]
            done.append(f"{field}: {json.dumps(block.get(last))} → {json.dumps(new)}")
            block[last] = new
        stack = meta.get("stack") or {}
        if any(p.startswith("stack.monorepo.") for p in args.pairs) and stack.get("framework") != "monorepo":
            raise ValueError(f"stack.monorepo.* is for a monorepo, and stack.framework is {stack.get('framework')!r}: set both together")
        if stack.get("framework") == "agent" and stack.get("agent") != "eve":
            raise ValueError("stack.framework=agent goes with stack.agent=eve: set both together")
    except ValueError as e:
        sys.stderr.write(f"refused, nothing written: {e}\n")
        return 1
    save_meta(meta_path, meta)
    print("\n".join(done))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("project_root", type=Path)
    sub = ap.add_subparsers(dest="op", required=True)

    p_art = sub.add_parser("record-artifact", help="Hash a file and store under meta#artifacts")
    p_art.add_argument("--path", required=True, help="Path to the artifact, relative to project root")
    p_art.add_argument("--produced-by", required=True, help="Skill name that wrote this artifact")
    p_art.add_argument(
        "--derived-from",
        nargs="*",
        default=[],
        help="Paths (relative to project root) of inputs this artifact was derived from",
    )
    p_art.set_defaults(func=cmd_record_artifact)

    p_ph = sub.add_parser("set-phase", help="Bump meta#phase (forward-only by default)")
    p_ph.add_argument("phase")
    p_ph.add_argument("--allow-regress", action="store_true")
    p_ph.add_argument("--skill", default=None, help="the skill moving the phase, recorded in history")
    p_ph.set_defaults(func=cmd_set_phase)

    p_h = sub.add_parser("append-history", help="Append a skill run to meta#history")
    p_h.add_argument("--skill", required=True)
    p_h.add_argument("--inputs", default="{}", help="JSON object string")
    p_h.add_argument("--outputs", default="[]", help="JSON array string")
    p_h.add_argument("--phase-after", default=None)
    p_h.set_defaults(func=cmd_append_history)

    p_set = sub.add_parser("set", help="Write what the user chose in stack.* or scrum.*")
    p_set.add_argument("pairs", nargs="+", metavar="FIELD=VALUE", help=f"null empties it; a list is separated by commas. Fields: {', '.join(FIELDS)}")
    p_set.set_defaults(func=cmd_set)

    args = ap.parse_args()
    # One lock around the whole read-modify-write: every operation loads meta.json, changes it and
    # saves it, and two runs that interleave there lose one of the two changes (see meta_io.py).
    with meta_io.locked(args.project_root.resolve() / ".workflow"):
        return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
