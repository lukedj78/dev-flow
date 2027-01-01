#!/usr/bin/env python3
"""Show current `.workflow/` state and propose the next step.

Usage:
    python3 show_state.py <project-root>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eve_security  # noqa: E402 — is the project's eve below the last security fix
import meta_io  # noqa: E402 — reads meta.json, refusing an invalid one with exit 2
import surfaces  # noqa: E402 — what the project is made of, the one place that decides it
import phases  # noqa: E402 — the phase enum and its aliases, shared with update_meta.py
import waiting  # noqa: E402 — what is open on GitHub and may be waiting for the user
import version_check  # noqa: E402 — is this dev-flow the latest, and are the project's copies its own

# Next-step proposals per phase, keyed by `stack.framework`: THE routing table. dev-flow/SKILL.md
# §Stack-aware routing does not restate it — scripts/sync_routing_table.py renders this dict into it, and
# CI fails if the rendered copy is stale. It used to be a second, hand-kept table, and the two had drifted:
# the prose sent expo-rn to rn-bootstrap before the wireframes, this file sent next/expo-rn/monorepo to the
# scaffold straight from prd_drafted (which the wireframe gate refuses), and the agent stack had a
# module_added row for a phase the contract says it never reaches.
# All phase keys are snake_case (contract §phase enum); legacy kebab-case is normalized below.
COMMON_NEXT = {
    "empty":            "ask the user how much of the market to look at (choices.py record --choice market-check): full → founder-intelligence, the full check before any PRD; quick → competitors and complaints; none → a prototype, internal tool, refactor or decided product  THEN  inventory first (references/before-you-build.md, inventory.py scan, then report)  THEN  prd-from-idea",
    "idea_captured":    "prd-from-idea (expand PROJECT.md into PRD.md) — the inventory first if steps.py list names it; if nobody asked, ask the user how much of the market to look at (full → founder-intelligence)",
}

PHASE_NEXT_BY_STACK = {
    "next": {
        "prd_drafted":      "prd-to-tasks  THEN  ask what the style starts from (stack-decisions.md §The look)  THEN  figma-to-design-md / image-to-design-md / url-to-design-md / a DESIGN.md written by hand only if they chose to describe it  THEN  wireframe-canvas  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  design-md-to-app",
        "tasks_split":      "ask what the style starts from (stack-decisions.md §The look)  THEN  figma-to-design-md / image-to-design-md / url-to-design-md / a DESIGN.md written by hand only if they chose to describe it  THEN  wireframe-canvas  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  design-md-to-app",
        "design_extracted": "wireframe-canvas (every screen, desktop + phone, approved)  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  design-md-to-app",
        "scaffolded":       "primitives guard check (setup_design_lint.py --check)  THEN  screenshot-to-page  OR  module-add (project-infra-setup first if the account does not exist)",
        "page_generated":   "spec-review on the diff (whenever work lands, whatever the phase)  THEN  module-add  OR  more screenshot-to-page  ·  app-verification create once (a manual to prove features on the real app)",
        "module_added":     "spec-review  OR  write-tests  OR  iterate  ·  automatic bug triage and fixes, asked once (bug-triage) — set phase feature_complete when the build is done",
        "feature_complete": "app-verification maintain  THEN  qa-testing (the test book, run by another agent)  THEN  gates: compliance-audit + vercel-doctor + shadscan + launch-audit + app-security  THEN  vercel-deploy",
        "deployed":         "dev-flow debt audit (docs/debt/debt-audit.md), then maintenance loop — re-run compliance-audit + vercel-doctor + shadscan + launch-audit + app-security after material changes; ci-speed when a pull request waits over 2 min at p50 or 3 at p95",
    },
    "expo-rn": {
        "prd_drafted":      "prd-to-tasks  THEN  ask what the style starts from (stack-decisions.md §The look)  THEN  figma-to-design-md / image-to-design-md / url-to-design-md / a DESIGN.md written by hand only if they chose to describe it  THEN  wireframe-canvas  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  rn-bootstrap",
        "tasks_split":      "ask what the style starts from (stack-decisions.md §The look)  THEN  figma-to-design-md / image-to-design-md / url-to-design-md / a DESIGN.md written by hand only if they chose to describe it  THEN  wireframe-canvas  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  rn-bootstrap",
        "design_extracted": "wireframe-canvas (every screen, desktop + phone, approved)  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  rn-bootstrap",
        "scaffolded":       "rn-add-screen (UI)  OR  rn-module-add (auth/db/storage/realtime/push/payments)",
        "page_generated":   "spec-review on the diff  THEN  rn-module-add  OR  more rn-add-screen  ·  app-verification create once",
        "module_added":     "spec-review  OR  rn-write-tests  OR  iterate  ·  automatic bug triage and fixes, asked once (bug-triage) — set phase feature_complete when the build is done",
        "feature_complete": "app-verification maintain  THEN  qa-testing (the test book, run by another agent)  THEN  gates: compliance-audit + app-security (dependencies, secrets, the mobile checklist)  THEN  rn-eas-deploy",
        "deployed":         "dev-flow debt audit (docs/debt/debt-audit.md), then maintenance loop — rn-add-screen for features, rn-eas-build-submit-update for OTA hotfixes, compliance-audit + app-security after material changes; ci-speed when a pull request waits over 2 min at p50 or 3 at p95",
    },
    "monorepo": {
        "prd_drafted":      "prd-to-tasks  THEN  ask what the style starts from (stack-decisions.md §The look)  THEN  figma-to-design-md / image-to-design-md / url-to-design-md / a DESIGN.md written by hand only if they chose to describe it  THEN  wireframe-canvas  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  monorepo-bootstrap",
        "tasks_split":      "ask what the style starts from (stack-decisions.md §The look)  THEN  figma-to-design-md / image-to-design-md / url-to-design-md / a DESIGN.md written by hand only if they chose to describe it  THEN  wireframe-canvas  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  monorepo-bootstrap",
        "design_extracted": "wireframe-canvas (every screen, desktop + phone, approved)  THEN  prd-to-tasks (the screens brought back into tasks.md)  THEN  scrum (Setup)  THEN  monorepo-bootstrap",
        "monorepo_initialized": "monorepo-bootstrap continues (design-md-to-app in apps/web, rn-bootstrap in apps/mobile)",
        "scaffolded":       "web: primitives guard check THEN screenshot-to-page / module-add · mobile: rn-add-screen / rn-module-add · agent: eve-agent · shared: monorepo-add-shared-package / monorepo-sync-types",
        "page_generated":   "spec-review  THEN  module-add / rn-module-add  OR  more screens  ·  app-verification create once per app",
        "module_added":     "spec-review  OR  monorepo-sync-types  OR  iterate  ·  automatic bug triage and fixes, asked once (bug-triage) — set phase feature_complete when the build is done",
        "feature_complete": "app-verification maintain  THEN  qa-testing (the test book, run by another agent)  THEN  gates: compliance-audit + app-security (+ vercel-doctor, shadscan, launch-audit for web)  THEN  vercel-deploy + rn-eas-deploy + eve deploy, as apply",
        "deployed":         "dev-flow debt audit (docs/debt/debt-audit.md), then maintenance loop on every side — the web gates, rn-eas-build-submit-update, compliance-audit + app-security after material changes; ci-speed when a pull request waits over 2 min at p50 or 3 at p95",
    },
    "agent": {
        "prd_drafted":      "eve-agent (integrations tour, then bootstrap — agent at the repo root, no web app; bumps phase to scaffolded)",
        "tasks_split":      "eve-agent (integrations tour if not done)  THEN  scrum (Setup)  THEN  eve-agent (bootstrap)",
        "scaffolded":       "eve-agent (capability mode)  OR  eve-registry-porting  ·  app-verification create once — set phase feature_complete when the build is done",
        "feature_complete": "app-verification maintain  THEN  qa-testing (the test book, run by another agent)  THEN  gates: compliance-audit + app-security  THEN  eve deploy",
        "deployed":         "dev-flow debt audit (docs/debt/debt-audit.md), then maintenance loop — more capabilities (eve-agent), compliance-audit + app-security after material changes; ci-speed when a pull request waits over 2 min at p50 or 3 at p95",
    },
}

def routing_phase(raw: object) -> str:
    """The phase to route on: aliases read as their canonical name, and anything that is not a phase as
    `empty` (contract: an unknown value must not crash and routes as `empty`). A missing phase is ''."""
    if not raw:
        return ''
    return phases.normalize(raw) if phases.index(raw) is not None else 'empty'


# dev-flow/references/contracts.md §stack — keep the two in step.
# The canonical order of the test layers. A fixed list of whole strings was the first shape and it
# was wrong: the first project to add a layer would have been told its honest value was invalid.
TEST_LAYERS = ('vitest', 'jest-expo', 'rntl', 'playwright', 'maestro', 'e2e')


def test_layers_ok(value) -> bool:
    """Known layers, in canonical order, no repeats — an array or a typo fails, a legitimate
    combination does not."""
    if not isinstance(value, str) or not value:
        return False
    parts = value.split('+')
    if len(set(parts)) != len(parts) or any(p not in TEST_LAYERS for p in parts):
        return False
    order = [TEST_LAYERS.index(p) for p in parts]
    return order == sorted(order)


LINT_VALUES = {'eslint', 'biome', 'eslint+biome', 'oxlint'}


def linters_present(root: Path) -> set[str]:
    """What the repository actually runs, read from dependencies and config files.

    ⚠️ Looks in `apps/*` and `packages/*` as well as the root: in a monorepo the toolchain lives in
    the workspaces, and a root-only scan reported six healthy projects as having no linter at all."""
    found: set[str] = set()
    roots = [root, *sorted(root.glob('apps/*')), *sorted(root.glob('packages/*'))]
    for d in roots:
        pkg = d / 'package.json'
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text())
            except json.JSONDecodeError:
                data = {}
            deps = {**(data.get('devDependencies') or {}), **(data.get('dependencies') or {})}
            if 'eslint' in deps:
                found.add('eslint')
            if any('biome' in k for k in deps):
                found.add('biome')
            if 'oxlint' in deps:
                found.add('oxlint')
        if any((d / f).exists() for f in ('eslint.config.mjs', 'eslint.config.js', 'eslint.config.ts', '.eslintrc.json')):
            found.add('eslint')
        if any((d / f).exists() for f in ('biome.json', 'biome.jsonc')):
            found.add('biome')
        if (d / '.oxlintrc.json').exists():
            found.add('oxlint')
    return found


def lint_agrees(lint: str, present: set[str]) -> bool:
    """Whether the declared value describes the repository. Oxlint often runs beside a Biome that only formats or
    an ESLint kept for one package, and the contract has no joined value for it: naming any linter that is there is right."""
    declared = set(lint.split('+'))
    return declared == present or ('oxlint' in present and declared <= present)


PRE_CODE_PHASES = set(phases.before('scaffolded')) | {''}
SKIP_DIRS = {'node_modules', '.next', '.git', '.turbo', 'dist', 'build', '.expo'}


def app_code(root: Path) -> tuple[int, int]:
    """(routes, components) already written: page/layout files under an `app/` dir, and .tsx/.jsx under a
    `components/` dir outside the vendored primitives. Root, src/ and apps/* (monorepo) are all looked at."""
    bases = [root, root / 'src', *sorted(root.glob('apps/*')), *sorted(root.glob('apps/*/src'))]
    routes = components = 0
    for b in bases:
        for kind in ('app', 'components'):
            d = b / kind
            if not d.is_dir():
                continue
            for f in d.rglob('*'):
                if f.suffix not in {'.tsx', '.jsx'} or SKIP_DIRS & set(f.relative_to(root).parts):
                    continue
                if kind == 'app' and f.stem in {'page', 'layout'}:
                    routes += 1
                elif kind == 'components' and 'ui' not in f.relative_to(d).parts[:1]:
                    components += 1
    return routes, components


def phase_behind_code(meta: dict, root: Path) -> tuple[int, int] | None:
    """The phase says nothing is built yet, but the app has routes or components. dev-flow proposes
    spec-review, shadscan and the gates only from `page_generated` on, so a phase left behind silently
    switches every check off — smart-travel was at `design_extracted` through three days of building and
    238 hand-made elements. Returns the counts when that is the case."""
    phase = routing_phase(meta.get('phase'))
    fw = (meta.get('stack') or {}).get('framework')
    if phase not in PRE_CODE_PHASES or fw == 'agent':
        return None
    routes, components = app_code(root)
    return (routes, components) if routes or components else None


def next_step(phase: object, framework: str | None) -> str:
    phase = routing_phase(phase) or 'empty'
    if phase in COMMON_NEXT:
        return COMMON_NEXT[phase]
    fw = framework or "next"
    table = PHASE_NEXT_BY_STACK.get(fw)
    if table is None:
        return f"(stack.framework={fw!r} is not recognized — dev-flow refuses to guess; ask the user which stack)"
    if phase in table:
        return table[phase]
    # A real phase this stack does not pass through (agent-only has no page_generated, a single app no
    # monorepo_initialized). It used to say "unknown phase — treat as empty: prd-from-idea", which sent a
    # built project back to the PRD.
    return (f"(no step for {phase!r} on stack {fw!r} — this stack does not pass through it; "
            "check the phase with the user before moving on)")


# The founder path (founder-intelligence) is optional: dev-flow must route without the skill installed, so its
# labels are borrowed from founder.py when it sits beside dev-flow, and the raw fields are shown otherwise.
FOUNDER_SCRIPT = Path(__file__).resolve().parents[2] / "founder-intelligence" / "scripts" / "founder.py"
FOUNDER_DECISIONS = ("pending", "approved", "approved_experiment", "revise", "stop", "bypassed")


# app-verification: what counts as a change the manual must follow, and where there is first something to drive
MATERIAL_SKILLS = {"module-add", "screenshot-to-page", "rn-add-screen", "rn-module-add", "eve-agent"}
# the debt audit also goes old when tests are written: its test band counts them
DEBT_CHANGES = MATERIAL_SKILLS | {"write-tests", "rn-write-tests"}


def verification_line(meta: dict, root: Path) -> str | None:
    """A note when a project that has something to drive has no verification manual, or one older than the last
    material change. None when there is nothing to say."""
    framework = (meta.get("stack") or {}).get("framework")
    first = "scaffolded" if framework == "agent" else "page_generated"
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index(first):
        return None
    found = surfaces.surfaces(root, meta)
    missing = [s for s in found if not (root / ".claude" / "skills" / f"verify-{s.name}" / "SKILL.md").is_file()]
    if not found and not isinstance(meta.get("verification"), dict) \
            and not any((root / ".claude" / "skills").glob("verify-*/SKILL.md")):
        missing = [surfaces.Surface("web", "web", ".")]
    if missing:   # one manual per surface the project has (surfaces.py)
        names = ", ".join(f"verify-{s.name} ({s.kind}" + (f", served by {s.mounted_in})" if s.mounted_in else ")")
                          for s in missing)
        return (f"Verification: missing manual for {names} — app-verification create (how to launch, drive and "
                "prove each surface, written once into .claude/skills/)")
    names = {s.name for s in found}
    skills = root / ".claude" / "skills"
    gone = sorted(d.name for d in skills.glob("verify-*") if (d / "SKILL.md").is_file()
                  and d.name[len("verify-"):] not in names) if found and skills.is_dir() else []
    if gone:   # a renamed or removed surface: the filled manual is the valuable part, say where it is
        return (f"Verification: {', '.join(gone)} — no surface by that name any more (renamed or removed?); move "
                "what it says into the new surface's manual, then delete it")
    block = meta.get("verification")
    if not isinstance(block, dict):
        return ("Verification: the manual is written but not proven (no meta.json#verification) — a manual never "
                "run is a draft: prove it live, then `verify_map.py record` (app-verification)")
    seen = block.get("maintained_at") or block.get("proven_at") or ""
    changes = [h for h in meta.get("history") or [] if isinstance(h, dict) and h.get("skill") in MATERIAL_SKILLS
               and str(h.get("ran_at") or "") > seen]
    if not changes:
        return None
    last = max(changes, key=lambda h: str(h.get("ran_at")))
    return (f"Verification: the manual predates the last change ({last.get('skill')} at {last.get('ran_at')}) — "
            "app-verification maintain")


SCOPE_SCRIPT = Path(__file__).resolve().parents[2] / "prd-from-idea" / "scripts" / "scope.py"


def _scope_check():
    """prd-from-idea's `scope.check`: one answer to "are the scope rules written?" — a second, lighter copy here
    disagreed with it on TBD, an empty line and a half-edited placeholder (final review, 2026-10-18)."""
    if not SCOPE_SCRIPT.is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("scope_for_show_state", SCOPE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.check


def scope_line(meta: dict, root: Path) -> str | None:
    """A note when a PRD exists past prd_drafted without complete `## Scope rules`. Never a block: a new request
    is checked against these rules before it becomes work."""
    phase = routing_phase(meta.get("phase"))
    prd = root / ".workflow" / "PRD.md"
    check = _scope_check()
    if (check is None or phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("prd_drafted")
            or not prd.is_file()):
        return None
    problems = check(prd.read_text(encoding="utf-8", errors="ignore"))
    if not problems:
        return None
    where = ("on the founder path: the evidence and the exclusions from Playbook §12, `Who decides` is the founder"
             if isinstance(meta.get("founder"), dict) else "prd-from-idea, revise mode (question 7b)")
    return (f"Scope: the PRD's `## Scope rules` is not complete ({problems[0].split(': ', 1)[-1]}); {where}. A new "
            f"request passes prd-from-idea/references/scope-check.md before it becomes work.")


def observability_line(meta: dict, root: Path) -> str | None:
    """From feature_complete, a web or Expo app with no observability level gets a note: nobody would know when
    production breaks. Never a block."""
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("feature_complete"):
        return None
    if (meta.get("stack") or {}).get("observability"):
        return None
    kinds = {s.kind for s in surfaces.surfaces(root, meta)}
    if "web" in kinds:
        return ("Observability: no error tracking yet — production can break with nobody told. module-add observability "
                "(errors first: Sentry EU or GlitchTip, proven against a local fake ingest before any account). A thing to do when "
                "real people use it, not a block; the check of the published version needs no account "
                "(bug-triage/references/production-check.md)")
    if "mobile" in kinds:
        return "Observability: no crash reporting yet — rn-module-add observability (Sentry EU or GlitchTip)"
    return None


TASK_KEY_RE = re.compile(r"^[0-9a-f]{12}$")


def tracker_line(meta: dict, root: Path | None = None) -> str | None:
    """From tasks_split: a note when no tracker was chosen, or when the tracker block has an older shape (the same
    three checks as scrum/scripts/meta_tracker.py legacy_shape, which migrates it). None when there is nothing to say."""
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("tasks_split"):
        return None
    t = meta.get("tracker") if isinstance(meta.get("tracker"), dict) else {}
    why = None
    if root is not None and (root / ".workflow" / "github-issues.json").is_file() and "map" not in t \
            and t.get("provider") in (None, "github") and "kind" not in t:
        why = "a .workflow/github-issues.json that meta.json#tracker does not record (make_issues.py's map)"
    elif "linear" in meta:
        why = "a legacy `linear` block (linear-scrum)"
    elif "kind" in t:
        why = "`tracker.kind` instead of `tracker.provider`"
    elif any(not TASK_KEY_RE.match(str(k)) for k in (t.get("issue_map") or {})):
        why = "an issue_map keyed by task title, not by task_key"
    if why:
        return (f"Tracker: {why} — scrum migrates it without losing anything: "
                "scrum/scripts/meta_tracker.py .workflow/meta.json migrate")
    if not t.get("provider") and "kind" not in t:
        return ("Tracker: not chosen — where is the work managed (Linear, Jira, GitHub)? "
                "scrum/scripts/meta_tracker.py .workflow/meta.json choose --provider …")
    return None


def debt_line(meta: dict, root: Path) -> str | None:
    """From deployed: a note when the debt audit never ran, when a material change made it old, or when it left
    something to fix before the next release. None when there is nothing to say."""
    if routing_phase(meta.get("phase")) != "deployed":
        return None
    block = meta.get("debt_audit")
    if not isinstance(block, dict):
        return ("Debt: never audited — dev-flow debt audit (every audit plus the tests in one ordered list: "
                "debt_audit.py collect)")
    from debt_model import instant, later   # stdlib-only sibling: timestamps compared as instants, not as text
    ran = block.get("last_run_at") or ""
    changes = [h for h in meta.get("history") or [] if isinstance(h, dict) and h.get("skill") in DEBT_CHANGES
               and h.get("ran_at") and later(h["ran_at"], ran)]
    if changes:
        last = max(changes, key=lambda h: instant(h["ran_at"]) or instant("1970-01-01"))
        return (f"Debt: the last audit is older than {last.get('skill')} at {last.get('ran_at')} — re-run dev-flow "
                "debt audit")
    before = (block.get("bands") or {}).get("before_release") or 0
    confirm = block.get("to_confirm") or 0
    if before or confirm:
        return (f"Debt: {before} to fix before the next release, {confirm} to confirm "
                f"({block.get('report') or 'docs/debt/debt-audit.md'})")
    return None


def ci_line(meta: dict, root: Path) -> str | None:
    """From `module_added` on: a note when the project runs GitHub Actions and `ci-speed` never audited them.
    Silent once `docs/ci/ci-speed.md` exists — whether CI got slow again is measured from its runs (`ci_audit.py`),
    which this offline report cannot read, so the `deployed` row names it instead."""
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("module_added"):
        return None
    workflows = root / ".github" / "workflows"
    if not workflows.is_dir() or not any(p.suffix in (".yml", ".yaml") for p in workflows.iterdir()):
        return None
    if (root / "docs" / "ci" / "ci-speed.md").is_file():
        return None
    return ("CI: never audited — ci-speed measures where a pull request's minutes go (waiting, setup, running) "
            "and brings it under 2 min at p50 without letting it lie: ci-speed/scripts/ci_audit.py <owner/repo>")


def test_book_line(meta: dict, root: Path) -> str | None:
    """From tasks_split, when the first sprint is planned, a project with no test book gets a note. Never a block."""
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("tasks_split"):
        return None
    if any((root / "docs" / "test-book").glob("*.md")):
        return None
    return ("Test book: none yet — qa-testing: draft it with the sprint, from the acceptance criteria; another "
            "agent runs it before the sprint closes and before every release")


def bugs_line(meta: dict, root: Path) -> str | None:
    """From `module_added` on: how to see what waits for the user, and whether fixes may merge without them. Offline:
    the queue is on the tracker, so this names the command. Reads the checkout's `.github/bug-fix.json`; the gate
    reads the base branch's."""
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("module_added"):
        return None
    provider = (meta.get("tracker") or {}).get("provider") if isinstance(meta.get("tracker"), dict) else None
    try:
        cfg = json.loads((root / ".github" / "bug-fix.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = None
    merges = isinstance(cfg, dict) and cfg.get("auto_merge") is True
    key = {"jira": "JIRA_EMAIL and JIRA_API_TOKEN", "linear": "LINEAR_API_KEY"}.get(provider or "")
    return ("Bugs: what waits for the user — bug-triage/scripts/triage.py report --repo <owner/name>"
            + (f" (on {provider}: needs {key}, bug-triage/references/other-trackers.md)" if key else "") + ". " +
            ("Proved fixes merge without them (.github/bug-fix.json)" if merges else
             "Every fix waits for their merge: to let proved ones through, bug-fix §Once per project") + unread(root))


def unread(root: Path) -> str:
    """Said here, not when the first `claim` is refused. Only where Claude Code works on the project: the agents are its files."""
    there = root / ".claude"
    if not there.is_dir() or all((there / "agents" / f"{x}.md").is_file() for x in ("issue-reader", "issue-analyst")):
        return ""
    return (". The two agents that read a report apart are missing: with the user away no fix starts. bug-triage/scripts/guard.py setup, "
            "in a pull request the user merges")


REVIEW_SCRIPT = Path(__file__).resolve().parents[2] / "app-security" / "scripts" / "change_review.py"


def reading_line(root: Path) -> str | None:
    """The project wants the security reading and this machine cannot do it. Every new environment starts without the pinned copy: said here, at the
    beginning, and not when the first pull request waits for it."""
    try:
        if json.loads((root / ".github" / "security-review.json").read_text(encoding="utf-8")).get("review") == "off" or not REVIEW_SCRIPT.is_file():
            return None
    except (OSError, ValueError, AttributeError):
        return None
    import subprocess
    try:
        r = subprocess.run([sys.executable, str(REVIEW_SCRIPT), "prepare", "--check"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if r.returncode == 0 else (f"Security reading NOT ready on this machine ({r.stderr.strip().removeprefix('cannot run: ')}) — do it now, without asking: "
                                           "app-security/scripts/change_review.py prepare")


def security_line(meta: dict, root: Path) -> str | None:
    """From the first code on: nobody notices a light review that never started unless the project says it wants one."""
    if (root / ".github" / "security-review.json").exists():
        return reading_line(root)
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("scaffolded"):
        return None
    return ("Security review of pull requests: .github/security-review.json is missing, so one that never started can go "
            "unnoticed — propose it to the user in one line, then app-security/scripts/change_review.py setup --root <root>, "
            "in a small pull request")


FLOW_SCRIPT = Path(__file__).resolve().parents[2] / "scrum" / "scripts" / "flow.py"


def board_line(meta: dict, root: Path) -> str | None:
    """A project on a tracker whose AGENTS.md lacks the rule on who moves the issues, or has an older one. The rule is
    scrum's, the same for every project: this is how one that started before it gets it."""
    tracker = meta.get("tracker")
    if not isinstance(tracker, dict) or not tracker.get("project") or not FLOW_SCRIPT.is_file():
        return None
    import subprocess
    try:
        r = subprocess.run([sys.executable, str(FLOW_SCRIPT), str(root), "install", "--check"], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 1:
        return None
    said = r.stdout.decode("utf-8", "replace").strip().split(": ", 1)[-1]
    return ("Board: this project's AGENTS.md lacks dev-flow's current rule on moving issues (in progress before the first change, for a "
            "feature asked for in the chat too) — bring it in without asking: scrum/scripts/flow.py <root> install, in a small pull request"
            + (f" ({said})" if said else ""))


def levels_line(meta: dict) -> str | None:
    """From `module_added` on, until the user has said which models serve the three levels. Never a block."""
    phase = routing_phase(meta.get("phase"))
    config = meta.get("stack_config")
    got = config.get("work_levels") if isinstance(config, dict) else None
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("module_added") \
            or isinstance(got, dict) and not got.get("assumed"):
        return None
    return ("Work levels: nobody has said which model and effort serve light, standard and deep work, so every agent uses the "
            "session's own — one question, dev-flow/references/levels.md §Ask once")


TRIAGE_SCRIPT = Path(__file__).resolve().parents[2] / "bug-triage" / "scripts" / "triage.py"   # jobs.py reads the tracker with it


def jobs_line(meta: dict, root: Path) -> str | None:
    """From `module_added` on, on any tracker: the automatic triage and fixes, until the user has answered and what they
    wanted exists. `jobs.todo` decides. Never a block."""
    phase = routing_phase(meta.get("phase"))
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("module_added") \
            or not TRIAGE_SCRIPT.is_file():
        return None
    import jobs
    try:
        left = jobs.todo(root)
    except jobs.Refused as e:
        left = str(e)
    return f"Automatic jobs: {left}" if left else None


APP_SCRIPT = Path(__file__).resolve().parents[2] / "project-infra-setup" / "scripts" / "agents_app.py"


def night_line(meta: dict, root: Path) -> str | None:
    """Once the repository is on GitHub: should the agents work at night too, and their App until it is connected. A project that has
    code already is not asked here: the question comes when somebody speaks of the night. Never a block."""
    phase, record = routing_phase(meta.get("phase")), root / ".github" / "agents-app.json"
    if phase not in phases.PHASES or phases.PHASES.index(phase) < phases.PHASES.index("tasks_split") or not APP_SCRIPT.is_file():
        return None
    if not record.is_file():
        tracker = meta.get("tracker") if isinstance(meta.get("tracker"), dict) else {}   # the features are built from GitHub's issues only
        if tracker.get("provider", "github") != "github" or phases.PHASES.index(phase) >= phases.PHASES.index("page_generated"):
            return None
        try:
            if "github.com" not in (root / ".git" / "config").read_text(encoding="utf-8"):
                return None
        except (OSError, ValueError):
            return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("agents_app", APP_SCRIPT)
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    try:
        left = app.todo(root)
    except app.Refused as e:
        left = str(e)
    return f"Work at night: {left}" if left else None


def settings_line(chosen: dict, root: Path) -> str | None:
    """The repository's settings on GitHub, until `git_flow.py repo` has read them back. Reads files only: a remote on
    GitHub, whoever created it, and an installed gate older than the settings."""
    try:
        config = (root / ".git" / "config").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    if "github.com" not in config:
        return None
    script = root / ".github" / "git-flow" / "gitflow.py"
    try:
        old = "delete_branch_on_merge" not in script.read_text(encoding="utf-8")
    except (OSError, ValueError):
        old = False
    if old:
        return ("The installed git-flow does not set the repository up (merged branches stay): run git-flow's setup again, "
                "merge it, then git_flow.py repo <root> --repo <owner/name> --apply")
    if (chosen.get("repository") or {}).get("checked_at"):
        return None
    return ("Repository settings NOT confirmed (default branch, merged branches deleted): do it now, nobody has to "
            "remember it — git_flow.py repo <root> --repo <owner/name> --apply")


def git_line(meta: dict, root: Path) -> str | None:
    """Before the first code: that the choice is still open. After it: where work starts, if git-flow was chosen.
    For `free` only the repository's settings, while unconfirmed. Silent for a project scaffolded before the question existed."""
    import git_flow_gate

    chosen = git_flow_gate.decision(meta)
    if chosen.get("model") not in git_flow_gate.MODELS:
        phase = routing_phase(meta.get("phase"))
        if phase in phases.PHASES and phases.PHASES.index("prd_drafted") <= phases.PHASES.index(phase) \
                < phases.PHASES.index("monorepo_initialized"):
            return ("Git: not decided — ask git-flow or free before the scaffold "
                    "(references/stack-decisions.md §How the project uses Git)")
        return None
    settings = settings_line(chosen, root)
    if chosen["model"] != "git-flow":
        return settings and f"Git: free. {settings}"
    dev, main = chosen.get("develop") or "develop", chosen.get("main") or "main"
    missing = git_flow_gate.missing(root)
    if missing:
        return (f"Git: git-flow was chosen but {', '.join(missing)} is missing — nothing checks a pull request. "
                "Run git-flow's setup" + (f". {settings}" if settings else ""))
    p = chosen.get("protections") or {}
    if p.get("verified_at"):
        state = f"GitHub enforced it on {str(p['verified_at'])[:10]}; gitflow.py verify --repo <owner/name> says whether it still does"
    elif p.get("unavailable"):
        state = (f"a CONVENTION, GitHub blocks nothing here ({(p['unavailable'] or {}).get('why')}): merge only "
                 "with gitflow.py merge --pr <n>; when the plan or the visibility changes, git-flow §Step 2.6")
    elif p.get("by") == "agent":
        state = ("protections NOT confirmed on GitHub: the user gave you this step, so do it without asking — git-flow "
                 "§Step 2.6")
    elif p.get("by") == "user":
        state = "protections NOT confirmed on GitHub: the user kept this step — give them the command, git-flow §Step 2.6"
    else:
        state = ("who turns the protections on was never asked — ask once, then git_flow.py protections <root> "
                 "--by agent|user --user-said \"<their words>\" --asked \"<the question>\" --option agent=\"…\" --option user=\"…\"")
    return f"Git: git-flow — branch from {dev}, pull request to {dev}; {main} takes only release/ and hotfix/. {state}" + (
        f". {settings}" if settings else "")


def release_line(meta: dict) -> str | None:
    """The state of an opted-in release, or None. Silent on every project that never enabled the capability —
    `release-intelligence` is opt-in, and a note proposing it to a brochure site would be the thing it exists
    not to be. So this reports what is in flight; it never suggests enabling."""
    block = meta.get("release")
    if block is None:
        return None
    if not isinstance(block, dict):
        return ("Release:  meta.json#release is not an object — release-intelligence/scripts/release.py "
                "<root> status says what is wrong")
    if block.get("enabled") is not True:
        return None  # disabled on purpose, and recorded: nothing to say every time the state is printed
    rels = [r for r in (block.get("releases") or []) if isinstance(r, dict)]
    head = f"Release:  on · autonomy {block.get('autonomy')}"
    if not rels:
        return head + " · no manifest yet — release.py <root> plan --feature <US-N> (the gate into `deployed` asks for one)"
    last = rels[-1]
    exposure = (last.get("rollout") or {}).get("current_percent", 0)
    line = (f"{head} · {last.get('id')} {last.get('status')} · risk {last.get('risk')} · "
            f"exposure {exposure}% · feature {last.get('feature')}")
    approval = last.get("approval") if isinstance(last.get("approval"), dict) else {}
    if last.get("risk") in ("high", "critical") and approval.get("granted_by_user") is not True:
        line += "\n  ⚠ not approved — `deployed` is refused until someone says yes (release.py approve … --user-said)"
    if last.get("destructive_migration") is True:
        line += "\n  ⚠ destructive migration: a deployment rollback will not undo it"
    if last.get("status") == "paused":
        line += "\n  paused — decide: more evidence, or rollback (release-intelligence/references/incident-recovery.md)"
    if last.get("status") == "complete" and last.get("verified_at"):
        line += "\n  verified — release.py <root> cleanup-due tells you when the flag can come out"
    return line


REVIEW_STALE_COMMITS = 20   # a starting point, not a truth: override per project in stack_config


def review_line(meta: dict, root: Path) -> str | None:
    """A note when work has landed that no review ever read, or when a recorded review is far behind.

    This is the hole archistudio fell through: 200 merged PRs, 94 branches, `spec-review` never run
    once — and nothing anywhere said so, because the state report never looked. It reports; it never
    blocks, and `spec-review` stays a proposal (the user's choice, 2026-11-06).
    """
    idx = phases.index(meta.get("phase"))
    if idx is None or idx < phases.PHASES.index("page_generated"):
        return None                     # nothing built yet: nothing to have reviewed
    block = meta.get("spec_review")
    if block is not None and not isinstance(block, dict):
        return ("Review:   meta.json#spec_review is not an object — "
                "spec-review/scripts/findings.py <root> status says what is wrong")

    cfg = meta.get("stack_config") or {}
    policy = cfg.get("review_policy")
    limit = cfg.get("review_staleness_commits")
    limit = limit if isinstance(limit, int) and limit > 0 else REVIEW_STALE_COMMITS

    if not isinstance(block, dict) or not (block.get("last_run_at") or block.get("skipped")):
        n = commit_count(root, None)
        where = f" ({n} commits on this branch)" if n else ""
        return (f"Review:   no spec-review has ever run on this project{where} — the diff that landed "
                f"was never read against the PRD or the contract.\n"
                f"  spec-review on the work since the last release, then record it. "
                f"`dev-flow/references/finishing-a-feature.md` is the step it belongs to.")

    if isinstance(block.get("skipped"), dict) and not block.get("findings"):
        s = block["skipped"]
        return (f"Review:   last review was SKIPPED on {str(s.get('head_sha') or '')[:7]} — "
                f"“{s.get('quote')}”. That diff was never read.")

    since = block.get("head_sha")
    n = commit_count(root, since)
    if n is None:
        return None                     # no git, or the sha is gone: say nothing rather than guess
    if n >= limit:
        extra = "" if policy != "on_merge" else " — and this project's policy is `on_merge`"
        return (f"Review:   {n} commits since the last recorded review "
                f"({str(since or '')[:7]}, level {block.get('level')}){extra}. "
                f"The threshold is {limit}; raise it with stack_config.review_staleness_commits.")
    return None


def commit_count(root: Path, since: object) -> int | None:
    """Commits on HEAD after `since`, or all of them when `since` is None. None when git cannot answer."""
    rev = f"{since}..HEAD" if isinstance(since, str) and since else "HEAD"
    try:
        r = subprocess.run(["git", "rev-list", "--count", rev], cwd=root,
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    try:
        return int(r.stdout.strip())
    except ValueError:
        return None


def founder_labels(founder: dict) -> list[str] | None:
    if not FOUNDER_SCRIPT.is_file():
        return None
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("founder_for_show_state", FOUNDER_SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        if str(FOUNDER_SCRIPT.parent) not in sys.path:  # founder.py imports its own meta_io copy; add the folder once
            sys.path.insert(0, str(FOUNDER_SCRIPT.parent))
        spec.loader.exec_module(mod)
        return mod.labels(founder)
    except Exception:  # an installed copy that does not load must not break routing
        return None


def founder_line(founder: object) -> str:
    if not isinstance(founder, dict):
        return "meta.json#founder is not an object — run founder-intelligence/scripts/founder.py status"
    raw = (f"{founder.get('mode')} · research {founder.get('research')} · decision {founder.get('decision')}"
           f" · Playbook v{founder.get('version', 0)}")
    found = founder_labels(founder)
    return raw + (f" · {' · '.join(found)}" if found else "")


def founder_step(meta: dict, root: Path) -> str | None:
    """The proposal when the founder path decides what comes next; None to route as the phase table says."""
    founder = meta.get("founder")
    if founder is None:
        return None
    script = "founder-intelligence/scripts/founder.py"
    if not isinstance(founder, dict) or founder.get("decision") not in FOUNDER_DECISIONS:
        return f"fix meta.json#founder first ({script} status {root} says what is wrong)"
    decision, playbook = founder["decision"], founder.get("playbook") or ".workflow/founder/founder-playbook.md"
    if decision == "bypassed":
        return None
    if decision == "stop":
        return (f"nothing — the founder stopped this project ({founder.get('reason') or 'no reason recorded'}). "
                f"To reopen: python3 {script} start {root} --mode {founder.get('mode', 'new')}")
    if decision == "pending" and founder.get("research") == "complete":
        return (f"present the Playbook to the founder — conclusions, the strongest evidence against, the open "
                f"hypotheses, the recommendation and its alternatives — and record their decision: "
                f"{script} approve | decide | bypass {root}. The founder decides; dev-flow waits")
    if decision in ("pending", "revise"):
        what = "review and the proposals in handoff.md" if founder.get("mode") == "existing" else "Playbook"
        return (f"founder-intelligence — continue the {what} ({script} status {root}); "
                "dev-flow waits for the founder's decision")
    if founder.get("mode") == "existing":
        return (f"apply the proposals the founder accepted in .workflow/founder/handoff.md — prd-from-idea for the "
                f"PRD, prd-to-tasks for new tasks — then continue: {next_step(meta.get('phase'), (meta.get('stack') or {}).get('framework'))}")
    if (phases.index(routing_phase(meta.get("phase")) or "empty") or 0) >= phases.index("prd_drafted"):
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import founder_gate

    passed, why = founder_gate.verify(root, meta)
    if not passed:  # what set-phase prd_drafted would refuse: say it now, before a whole PRD is written
        return (f"the approval no longer holds ({why.splitlines()[0]}) — show the founder the current Playbook and "
                f"record their decision again: {script} approve {root} --user-said \"<their words>\"")
    scope = (" (limited to the approved experiment: founder.experiment)"
             if decision == "approved_experiment" else "")
    return (f"prd-from-idea, from the approved Playbook ({playbook}){scope} — the decisions it marks as locked "
            "go into PROJECT.md / PRD.md unchanged; the open hypotheses into §Open questions")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('project_root', type=Path)
    args = ap.parse_args()

    root = args.project_root.resolve()
    if os.environ.get("DEV_FLOW_VERSION_CHECK") != "off":   # first: old rules make everything below less true
        print("\n".join(version_check.report(root)[1]) + "\n")
    workflow = root / '.workflow'
    meta_path = workflow / 'meta.json'

    if not meta_path.exists():
        print(f"No .workflow/meta.json at {root}")
        print("Run init_workflow.py first, or this isn't a dev-flow project root.")
        return 1

    meta = meta_io.load_or_exit(meta_path)
    print(f"Project:  {meta.get('project_name')!r}  ({meta.get('project_slug')!r})")
    print(f"Phase:    {meta.get('phase')}")
    if meta_io.edited_outside(meta):
        print("⚠ meta.json was changed outside dev-flow's scripts since they last wrote it (its meta_digest no longer")
        print("  matches). That is allowed; it means nothing checked the edit.")
    checked = meta_io.checked_phase(meta)
    if (phases.index(meta.get('phase')) or 0) > (phases.index(checked) if phases.index(checked) is not None else 99):
        print(f"⚠ phase {meta.get('phase')!r} was set without the gates — the last phase they checked is {checked!r}.")
        print(f"  The next set-phase checks them from {checked!r}.")
    if (meta.get('contract_version') or 0) > meta_io.CONTRACT_VERSION:
        print(f"⚠ meta.json was written under a newer contract (version {meta['contract_version']}; this dev-flow "
              f"knows {meta_io.CONTRACT_VERSION}). Update the dev-flow skills before any script writes it.")
    if meta.get('phase') and phases.index(meta.get('phase')) is None:
        print(f"⚠ {meta.get('phase')!r} is not a phase of the contract — routed as 'empty'. update_meta.py refuses to")
        print(f"  move it without --allow-regress; valid phases: {', '.join(phases.PHASES)}")
    print(f"Updated:  {meta.get('updated_at')}")
    stack = meta.get('stack') or {}
    stack_str = ", ".join(f"{k}={v}" for k, v in stack.items() if v) or "(undecided)"
    print(f"Stack:    {stack_str}")
    if meta.get('founder') is not None:  # absent or null: the direct path, as founder.py and the gate read it
        print(f"Founder:  {founder_line(meta['founder'])}")
    print()
    if (note := eve_security.note(root)):
        print(note)
        print()

    files = []
    for f in ('PROJECT.md', 'PRD.md', 'tasks.md', 'DESIGN.md'):
        if (workflow / f).exists():
            files.append(f"  ✓ {f}")
    sd = workflow / 'screenshots'
    if sd.exists():
        n = len(list(sd.glob('*')))
        files.append(f"  ✓ screenshots/ ({n} files)")
    pkg = root / 'package.json'
    if pkg.exists():
        files.append(f"  ✓ codebase scaffolded (package.json at project root)")
    if files:
        print("Files in .workflow/:")
        for f in files:
            print(f)
        print()

    history = meta.get('history') or []
    if history:
        print(f"Skill runs: {len(history)}")
        for h in history[-3:]:
            print(f"  - {h.get('skill')} @ {h.get('ran_at')}  → phase={h.get('phase_after')}")
        print()

    # A project already at or past `scaffolded` without the design lint — it predates the gate,
    # or its phase was edited by hand. Not blocking here; set-phase blocks the transition.
    phase_norm = routing_phase(meta.get('phase'))
    behind = phase_behind_code(meta, root)
    if behind:
        routes, components = behind
        print(f"⚠⚠ PHASE BEHIND THE CODE: phase is {phase_norm or '(none)'!r}, but the app already has "
              f"{routes} route file(s) and {components} component(s).")
        print("  No check is being proposed: spec-review, shadscan and the phase gates (design lint, primitives")
        print("  guard) start from page_generated. Nothing has verified the code written so far.")
        print("  Realign before building more (see the proposal at the bottom).")
        print()
    if phase_norm not in PRE_CODE_PHASES or behind:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import data_residency_gate
        import design_lint_gate
        import eve_integrations_gate
        import primitives_guard_gate
        import registry_intake_gate
        import ui_library_gate
        import wireframes_gate
        import board_check_gate

        passed, why = board_check_gate.verify(root, meta)
        if passed and "⏳" in why:
            print("⏳ Page = board — comparisons the user postponed:")
            for line in why.splitlines()[1:]:
                if line.startswith("⏳"):
                    print(f"  {line[2:]}")
            print()
        passed, why = data_residency_gate.verify(root, meta)
        if passed and ("⚠" in why or "⚑" in why):
            print("⚑ Data residency — flagged, not blocking:")
            for line in why.splitlines()[1:]:
                print(f"  {line}")
            print()
        for gate, what in ((data_residency_gate, "Data-residency decision"),
                           (design_lint_gate, "Design lint"),
                           (primitives_guard_gate, "PRIMITIVES GUARD (golden rule 3 — hand-made UI is not blocked)"),
                           (registry_intake_gate, "Registry intake"),
                           (eve_integrations_gate, "Tour of the ready-made eve integrations"),
                           (wireframes_gate, "Wireframe canvas approval"),
                           (ui_library_gate, "COMPONENT LIBRARY CHOSEN BY THE USER"),
                           (board_check_gate, "PAGE = BOARD (built screens compared with their artboards)")):
            passed, why = gate.verify(root, meta)
            if not passed:
                print(f"⚠ {what} missing on a project with code:" if behind else
                      f"⚠ {what} missing on a scaffolded project:")
                for line in why.splitlines():
                    print(f"  {line}")
                print(gate.remedy(root))
                print()

    # Approved but not yet on the tracker: the second half of the wireframe step. Informs, never blocks.
    wf = meta.get('wireframes') or {}
    if wf.get('approved_by_user') is True and not wf.get('screenshots_posted_at'):
        print("⚑ Wireframes approved but the screenshots are not on the issues yet:")
        print("  render every artboard to docs/wireframes/png/, comment them on each issue whose story maps")
        print("  to the screen (wireframe-canvas §After approval), then: wireframes.py posted <root>")
        if wf.get('amendments'):
            print("  The canvas changed after its approval: rewrite the comments already there, `wireframes.py comments … --update`.")
        print()

    # `stack.test` was free text until 2026-10-10 and drifted into four spellings across eleven
    # projects, one of them an array. `write-tests` reads it as the NAME of a framework, so a
    # value outside the enum fails silently: no error, just tests written in whatever style the
    # sibling files happen to use. Reported, never blocking — a project may ship untested.
    test = stack.get('test')
    if test is not None and not test_layers_ok(test):
        shape = 'an array' if isinstance(test, list) else f'{type(test).__name__} {test!r}'
        print(f"⚠ stack.test is {shape} — expected the layers {' · '.join(TEST_LAYERS)} "
              "joined by `+`, in that order, no repeats")
        print("  write-tests reads this as a framework name; an unknown value picks no patterns.")
        print("  The enum is dev-flow/references/contracts.md §stack.")
        print()

    # `stack.lint` is a cache of what the repository runs, and a cache nothing checks goes stale:
    # surveyed 2026-10-10, it was declared in two projects out of 36 and wrong in both.
    lint = stack.get('lint')
    if lint is not None:
        if not (isinstance(lint, str) and lint in LINT_VALUES):
            print(f"⚠ stack.lint is {lint!r} — not one of {', '.join(sorted(LINT_VALUES))}")
            print()
        elif (present := linters_present(root)) and not lint_agrees(lint, present):
            print(f"⚠ stack.lint says {lint}, the repository runs {'+'.join(sorted(present))}")
            print("  The repository is the truth; the key is a cache of it (contracts.md §stack).")
            print()
    # @shadcn/lint runs on ESLint, and on Oxlint as a JS plugin: a biome-only project cannot run the design lint.
    if stack.get('design_lint') == 'shadcn-lint' and (present := linters_present(root)) and not present & {'eslint', 'oxlint'}:
        print("⚠ design_lint is shadcn-lint but the project has neither ESLint nor Oxlint — @shadcn/lint runs on")
        print("  one of the two, so the declared design lint cannot run. Add one, or record design_lint")
        print("  \"none\" with stack_config.design_lint_reason.")
        print()

    if (note := review_line(meta, root)):
        print(note)
        print()
    if (note := release_line(meta)):
        print(note)
        print()
    if (note := verification_line(meta, root)):
        print(note)
        print()
    if (note := scope_line(meta, root)):
        print(note)
        print()
    if (note := observability_line(meta, root)):
        print(note)
        print()
    import steps

    if (note := steps.note(root, meta, phase_norm not in PRE_CODE_PHASES or bool(behind))):
        print(note)
        print()
    if phase_norm != "empty":
        import choices

        if (note := choices.note(meta, root, phase_norm not in PRE_CODE_PHASES or bool(behind))):
            print(note)
            print()
    if (note := tracker_line(meta, root)):
        print(note)
        print()
    if (note := debt_line(meta, root)):
        print(note)
        print()
    if (note := git_line(meta, root)):
        print(note)
        print()
    if (note := test_book_line(meta, root)):
        print(note)
        print()
    if (note := board_line(meta, root)):
        print(note)
        print()
    if (note := security_line(meta, root)):
        print(note)
        print()
    if (note := bugs_line(meta, root)):
        print(note)
        print()
    if (note := levels_line(meta)):
        print(note)
        print()
    if (note := night_line(meta, root)):
        print(note)
        print()
    if (note := jobs_line(meta, root)):
        print(note)
        print()
    if (note := ci_line(meta, root)):
        print(note)
        print()

    if os.environ.get("DEV_FLOW_VERSION_CHECK") != "off" and (note := waiting.note(root)[1]):   # off: the test suites, with no network
        print(note)
        print()

    framework = stack.get('framework')
    nxt = founder_step(meta, root) or next_step(meta.get('phase'), framework)
    if behind:
        here = Path(__file__).resolve().parent
        dmta = here.parents[1] / 'design-md-to-app' / 'scripts' / 'setup_design_lint.py'
        nxt = ("REALIGN THE PHASE before anything else —\n"
               f"  1. retrofit golden rule 3 (lint rule + write-time guard + AGENTS.md, one command): python3 {dmta} {root}\n"
               f"  2. python3 {here / 'update_meta.py'} {root} set-phase page_generated   (module_added if modules are wired)\n"
               "  3. spec-review on everything built so far (Standards axis: golden rule 3) + shadscan, then resume")
    print(f"Next step proposal ({framework or 'next, default'}): {nxt}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
