"""The page = board gate, shared by update_meta.py (blocks) and show_state.py (warns).

Every screen of the inventory whose route has a page in the app must match its approved artboard, desktop and
phone, measured by `board_check.py record`, or carry a waiver the user gave in words. Checked at
`page_generated` and every later phase. Applies to web projects whose wireframes were approved (a recorded
wireframe skip has no boards to match); the computation is `board_check.report`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def applies(meta: dict) -> bool:
    stack = meta.get("stack") or {}
    wf = meta.get("wireframes") or {}
    return stack.get("framework") in ("next", "monorepo") and wf.get("approved_by_user") is True


def verify(root: Path, meta: dict) -> tuple[bool, str]:
    if not applies(meta):
        return True, "page = board not applicable: no approved wireframes on a web project"
    import board_check

    try:
        r = board_check.report(root)
    except Exception as e:  # a gate never raises: an unreadable checks file is a refusal, with its reason
        return False, f"board checks unreadable: {e}"
    if r["failing"]:
        lines = [f"{len(r['failing'])} of {len(r['built'])} built screens do not match their board:"]
        lines += [f"{i['id']} {i['route']} — {i['why']}" for i in r["failing"][:12]]
        if len(r["failing"]) > 12:
            lines.append(f"… and {len(r['failing']) - 12} more (board_check.py verify)")
        return False, "\n".join(lines)
    later = [i for i in r["built"] if i["why"].startswith("postponed")]
    return True, f"{len(r['built']) - len(later)} built screens match their boards" + "".join(f"\n⏳ {i['id']} {i['route']} — {i['why']}" for i in later) \
        + "".join(f"\n⬚ {i['id']} {i['route']} — not built: {i['why']}" for i in r["unbuilt"])


def remedy(root: Path) -> str:
    script = Path(__file__).resolve().parent / "board_check.py"
    return (f"  Fix: for each screen, screenshot the route at 1440 and 390 and run\n"
            f"       python3 {script} record {root} --screen <ID> --desktop <1440.png> --phone <390.png>\n"
            f"       tuning the primitives until it passes (screenshot-to-page Step 6). A change the user decided, on several pages at once: show them, ask, then\n"
            f"       python3 {script} accept {root} --screens <IDS> --renders <dir> …   (--help). Only the user can waive one:\n"
            f"       python3 {script} waive {root} --screen <ID> --reason \"...\" --user-said \"<their words>\"\n"
            f"       A route that shows only a placeholder, or another screen: the open issue that builds this one\n"
            f"       python3 {script} unbuilt {root} --screens <IDS> --issue <N>\n"
            f"       or put the comparison off to a day:\n"
            f"       python3 {script} postpone {root} --screens <IDS> --until <YYYY-MM-DD> --why \"...\" --user-said \"<their words>\"")
