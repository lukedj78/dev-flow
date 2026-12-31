#!/usr/bin/env python3
"""The tour of ready-made eve integrations: what was proposed, what the user picked, or why it was skipped.

    eve_integrations.py record <root> --list docs/eve-integrations.md --chosen connection/stripe,memory/file|none
                                      --user-said "<the user's own words>" --asked "<the question>"
                                      --option connection/stripe="<as shown>" --option none="<as shown>"
    eve_integrations.py record <root> --list … --chosen none --assumed "<why>"   # autonomous run: nobody to ask
    eve_integrations.py skip   <root> --reason "<why this project does not need the tour>"
    eve_integrations.py check  <root>                                           # exit 1 when the gate would refuse

It installs nothing. `--list` is the file with the proposals, inside the project: what is not in it was not
proposed, and cannot be recorded as picked. An autonomous run records the list
and picks nothing: an integration is a third-party service, often with a cost, and only the user adds one.
Stored in `meta.json#stack_config.eve_integrations`; `eve_integrations_gate.py` refuses `scaffolded` without it.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asked  # noqa: E402
import eve_integrations_gate as gate  # noqa: E402
import meta_io  # noqa: E402
import steps  # noqa: E402


def fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def save(root: Path, record: dict) -> int:
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {root}", file=sys.stderr)
        return 2
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with meta_io.locked(path.parent):
        meta = meta_io.load_or_exit(path)
        meta.setdefault("stack_config", {})["eve_integrations"] = {**record, "decided_at": now}
        meta["updated_at"] = now
        meta_io.write_json(path, meta)
    return 0


def cmd_record(a: argparse.Namespace) -> int:
    said, assumed = (a.user_said or "").strip(), (a.assumed or "").strip()
    if bool(said) == bool(assumed):
        return fail("give either --user-said (the user's own words) or --assumed (an autonomous run)")
    names = [n.strip() for n in a.chosen.split(",") if n.strip()]
    if not names:
        return fail("--chosen is empty: name what the user picked, or say none")
    chosen = [] if names == ["none"] else list(dict.fromkeys(names))
    if "none" in chosen:
        return fail("--chosen is either none or a list of names, not both")
    if assumed and chosen:
        return fail("an autonomous run picks nothing: record --chosen none and leave the list for the user")
    root = a.root.resolve()
    listed = (root / a.list).resolve()
    if not listed.is_relative_to(root):
        return fail("--list must be a file inside the project")
    if not listed.is_file() or not listed.read_text(encoding="utf-8").strip():
        return fail(f"--list: {a.list} is missing or empty. Write the proposals there first.")
    text = plain(listed.read_text(encoding="utf-8"))
    absent = [n for n in chosen if plain(n.rsplit("/", 1)[-1]) not in text]
    if absent:
        return fail(f"{', '.join(absent)}: not in {a.list}, so the user was not shown it. Correct --chosen, or, if they asked for it "
                    "themselves, add it to the list first")
    path, shown = root / ".workflow" / "meta.json", None
    keys = tuple(o.partition("=")[0].strip() for o in a.option)
    strict = path.is_file() and steps.strict(meta_io.load_or_exit(path))
    if strict and "eve.dev/integrations" not in listed.read_text(encoding="utf-8"):
        return fail(f"{a.list} has no link to eve.dev/integrations: the official catalogue was not looked at (eve-agent/references/integrations-tour.md)")
    if said and (strict or a.asked or a.option):
        try:
            for name in chosen or ["none"]:
                shown = asked.shown(a.asked, a.option, name, keys)
        except ValueError as e:
            return fail(str(e))
    code = save(root, {**({"asked": shown} if shown else {}), "list": listed.relative_to(root).as_posix(), "chosen": chosen,
                       **({"user_said": said} if said else {"assumed": assumed})})
    if code == 0:
        print(f"eve integrations: {', '.join(chosen) or 'none'}"
              + (" — assumed: the list waits for the user" if assumed else ", chosen by the user"))
    return code


def cmd_skip(a: argparse.Namespace) -> int:
    if not a.reason.strip():
        return fail("--reason is empty: a skip says why")
    path = a.root.resolve() / ".workflow" / "meta.json"
    if path.is_file() and steps.strict(meta_io.load_or_exit(path)):
        return fail("skipping the tour is the user's answer to a question: steps.py skip --step integrations")
    code = save(a.root.resolve(), {"skipped": a.reason.strip()})
    if code == 0:
        print(f"eve integrations: tour skipped — {a.reason.strip()}")
    return code


def cmd_check(a: argparse.Namespace) -> int:
    root = a.root.resolve()
    path = root / ".workflow" / "meta.json"
    if not path.is_file():
        print(f"No .workflow/meta.json at {root}", file=sys.stderr)
        return 2
    passed, why = gate.verify(root, meta_io.load_or_exit(path))
    print(("✓ " if passed else "✗ ") + why)
    if not passed:
        print(gate.remedy(root))
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="The tour of ready-made eve integrations")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("root", type=Path)
    r.add_argument("--list", required=True)
    r.add_argument("--chosen", required=True)
    r.add_argument("--user-said")
    r.add_argument("--assumed")
    r.add_argument("--asked", default="", metavar="QUESTION", help="the question, as the user read it")
    r.add_argument("--option", action="append", default=[], metavar="NAME=LABEL", help="once for each integration shown, plus none=\"…\"")
    r.set_defaults(fn=cmd_record)
    s = sub.add_parser("skip")
    s.add_argument("root", type=Path)
    s.add_argument("--reason", required=True)
    s.set_defaults(fn=cmd_skip)
    c = sub.add_parser("check")
    c.add_argument("root", type=Path)
    c.set_defaults(fn=cmd_check)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
