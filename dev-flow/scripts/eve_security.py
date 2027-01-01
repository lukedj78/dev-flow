#!/usr/bin/env python3
"""eve_security.py — is this project's eve older than the last version that fixes a published advisory?

    python3 eve_security.py <project-root>      # exit 1 when a copy of eve is below the floor

FLOOR is the one place that holds the number. The advisories behind it, and who each one concerns:
eve-agent/references/eve-security.md. Source: https://github.com/vercel/eve/security/advisories

Every version the project can end up running is read: the lockfile, each package.json that depends on eve,
and the pin in .workflow/meta.json. `pnpm audit` is no substitute: on 2027-01-01 npm's own advisory service
still answered "nothing" for versions the maintainers had already declared vulnerable.

The canonical copy lives in dev-flow/scripts/; eve-agent carries a byte copy (lint_skills.py, VENDORED_SOURCE).
Stdlib only, no network.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

FLOOR = "1.34.0"
READ_ON = "2027-01-01"
CRITICAL_BELOW = "1.11.0"   # remote code execution under this one; from here to FLOOR, high and moderate

WORKSPACES = ("", "apps/*/", "packages/*/", "agents/*/", "capabilities/*/")
NUMBER = re.compile(r"(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?")
LOCKS = (
    ("pnpm-lock.yaml", re.compile(r"^ {2}['\"]?/?eve@(\d+\.\d+\.\d+[0-9A-Za-z.-]*)", re.M)),
    ("yarn.lock", re.compile(r"^['\"]?eve@[^\n]*:\n\s+version:?\s+['\"]?(\d+\.\d+\.\d+[0-9A-Za-z.-]*)", re.M)),
    ("bun.lock", re.compile(r"\[\s*\"eve@(\d+\.\d+\.\d+[0-9A-Za-z.-]*)\"")),
)


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def below(version: object, limit: str = FLOOR) -> bool:
    """True when the version, or the lowest one a range names, is older than the limit. Unreadable: False."""
    found = NUMBER.search(version) if isinstance(version, str) else None
    if not found:
        return False
    here, floor = tuple(map(int, found.groups()[:3])), tuple(map(int, limit.split(".")))
    return here < floor or (here == floor and bool(found.group(4)))   # 1.34.0-rc.1 comes before 1.34.0


def versions(root: Path) -> list[tuple[str, str]]:
    """(where, version) for every place that says which eve this project runs."""
    root, out = Path(root), []
    for name, pattern in LOCKS:
        try:
            text = (root / name).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        out += [(name, v) for v in sorted(set(pattern.findall(text)))]
    for path, entry in _dict(_json(root / "package-lock.json").get("packages")).items():
        if path.endswith("node_modules/eve") and isinstance(_dict(entry).get("version"), str):
            out.append(("package-lock.json", entry["version"]))
    for pattern in WORKSPACES:
        for file in sorted(root.glob(pattern + "package.json")):
            pkg = _json(file)
            spec = {**_dict(pkg.get("devDependencies")), **_dict(pkg.get("dependencies"))}.get("eve")
            if isinstance(spec, str):
                out.append((file.relative_to(root).as_posix(), spec))
    pinned = _dict(_json(root / ".workflow" / "meta.json").get("stack_config")).get("eve_version")
    if isinstance(pinned, str):
        out.append(("stack_config.eve_version", pinned))
    return list(dict.fromkeys(out))


def note(root: Path) -> str | None:
    """What to tell the user, or None when no copy of eve is below the floor."""
    old = [(where, v) for where, v in versions(root) if below(v)]
    if not old:
        return None
    worst = ("one critical: remote code execution below " + CRITICAL_BELOW
             if any(below(v, CRITICAL_BELOW) for _, v in old) else "the worst one high")
    return (f"🔴 SECURITY — eve below {FLOOR}: {', '.join(f'{v} ({where})' for where, v in old)}\n"
            f"  Published advisories concern this version ({worst}; read {READ_ON}). {FLOOR} closes them all.\n"
            "  Tell the user now: what concerns this project, how to update and redeploy, what to do with live sessions:\n"
            "  eve-agent/references/eve-security.md")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0]).is_dir():
        print("usage: python3 eve_security.py <project-root>")
        return 2
    root = Path(args[0]).resolve()
    if text := note(root):
        print(text)
        return 1
    found = versions(root)
    print(f"✓ eve is at {FLOOR} or later: {', '.join(f'{v} ({w})' for w, v in found)}" if found
          else "No eve in this project (lockfile, package.json, .workflow/meta.json).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
