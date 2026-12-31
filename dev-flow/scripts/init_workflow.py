#!/usr/bin/env python3
"""Initialize a `.workflow/` directory in a project root.

Creates the folder if missing and writes a minimal `meta.json` consistent
with the dev-flow contract. Idempotent: if `meta.json` already exists,
prints its current phase and exits without overwriting.

Usage:
    python3 init_workflow.py <project-root> [--name "Project Name"]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import meta_io
import show_state


def slugify(name: str) -> str:
    s = re.sub(r'[^a-zA-Z0-9]+', '-', name).strip('-').lower()
    return s or 'project'


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('project_root', type=Path)
    ap.add_argument('--name', default=None, help='Human-readable project name (defaults to dir name)')
    args = ap.parse_args()

    root = args.project_root.resolve()
    if not root.exists():
        sys.stderr.write(f"Project root does not exist: {root}\n")
        sys.stderr.write("Create it first (mkdir -p) — init_workflow.py does not create the project root itself.\n")
        return 1

    workflow = root / '.workflow'
    workflow.mkdir(exist_ok=True)
    meta_path = workflow / 'meta.json'

    # Locked so two inits racing on a new project write one file, not two halves of one.
    with meta_io.locked(workflow):
        return _init(root, meta_path, args.name)


def _init(root: Path, meta_path: Path, name: str | None) -> int:
    if meta_path.exists():
        meta = meta_io.load_or_exit(meta_path)  # an invalid one is reported, never overwritten
        print(f"meta.json already exists. phase={meta.get('phase')!r}, name={meta.get('project_name')!r}")
        return 0

    name = name or root.name
    now = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    meta = {
        "project_slug": slugify(name),
        "project_name": name,
        "created_at": now,
        "updated_at": now,
        "phase": "empty",
        "contract_version": meta_io.CONTRACT_VERSION,
        "stack": {
            "framework": None, "ui": None, "auth": None, "db": None,
            "payments": None, "deploy": None,
        },
        # every choice of the user goes in here before there is code (choices.py), and every step they agreed to skip (steps.py).
        # An app that is already built did its design long ago: its steps are not asked back.
        "stack_config": {"choices": {}, **({} if any(show_state.app_code(root)) else {"steps": {}})},
        "history": [],
    }
    meta_io.write_json(meta_path, meta)
    print(f"Initialized {meta_path} (phase=empty, slug={meta['project_slug']!r})")
    return 0


if __name__ == '__main__':
    sys.exit(main())
