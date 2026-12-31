#!/usr/bin/env python3
"""meta_merge.py — resolve a git conflict in `.workflow/meta.json` by what the fields mean, not by their lines.

    meta_merge.py <project-root>                              while a merge, rebase or cherry-pick is stopped on the file
    meta_merge.py <project-root> --take stack.db=theirs …     after the user answered: which side each choice comes from

Every write changes `updated_at`, `meta_digest` and the end of `history`, so two branches that each recorded one step
always conflict, even when they agree on everything. This reads the three versions git keeps (the common ancestor,
`ours`, `theirs`) and joins them: what one side changed is kept, and both histories stay whole.

A field that both sides changed to different values is NOT resolved: it is printed with the three values, nothing is
written, exit 1. When it is a choice, it is the user's. `--take` then records the side they picked.

There is no git merge driver on purpose: it has to be configured in every clone, and GitHub never runs it. This needs
no setup, so it also works in a cloud session that cloned the project a minute ago.

Exit 0: written and staged. 1: something is left to decide, nothing written. 2: it could not run, nothing written.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
import phases  # noqa: E402
from update_meta import sha256_file  # noqa: E402

FILE = ".workflow/meta.json"
ABSENT = object()   # the key is not there: different from null, which is a recorded value

# Blocks a tool rewrites whole at each run: a measurement, not a choice. When both sides ran it, the later run stands.
MEASURED = ("debt_audit", "verification", "security", "spec_review", "stack_config.choices_confirmed")
# Inside them, what must survive the later run: the user's accepted risks, the findings and their answers.
KEPT = {"security.findings.accepted": None, "spec_review.findings": ("fingerprint",)}
# Lists whose items have an identity: joined item by item. Any other list that both sides changed is a conflict.
KEYED = {"compliance.sub_processors": ("name", "service"), "release.releases": ("id",),
         "stack_config.primitive_exceptions": ("component", "path"), **{k: v for k, v in KEPT.items() if v}}
# Lists that are sets of words.
SETS = ("compliance.data_categories", "stack_config.verification_surfaces", "stack_config.security_session_calls")
# Objects that hold a timestamp and are still a group of separate values. Every other object with a timestamp is one
# record (a decision with its date and the user's words) and is never put together from two halves.
GROUPS = ("tracker", "scrum", "compliance", "release", "stack", "stack_config")
HANDLED = ("history", "phase", "artifacts", "updated_at", "contract_version", meta_io.DIGEST_KEY)


def canon(value: Any) -> str:
    return "absent" if value is ABSENT else json.dumps(value, sort_keys=True, ensure_ascii=False)


def same(a: Any, b: Any) -> bool:
    return canon(a) == canon(b)


def is_time(key: Any) -> bool:
    return isinstance(key, str) and (key == "at" or key.endswith("_at"))


def when(value: Any) -> datetime | None:
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def latest(value: Any) -> datetime:
    """The latest timestamp anywhere inside `value`."""
    found = [datetime.min.replace(tzinfo=timezone.utc)]
    if isinstance(value, dict):
        found += [t for k, v in value.items() if is_time(k) and (t := when(v))]
        found += [latest(v) for v in value.values() if isinstance(v, (dict, list))]
    elif isinstance(value, list):
        found += [latest(v) for v in value]
    return max(found)


def timeless(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: timeless(v) for k, v in value.items() if not is_time(k)}
    return [timeless(v) for v in value] if isinstance(value, list) else value


class Merge:
    """`take` maps a conflict's label to the side the user picked; what it does not name stays in `conflicts`."""

    def __init__(self, take: dict[str, str] | None = None, shared: str = "theirs") -> None:
        self.take = dict(take or {})
        self.used: set[str] = set()
        self.shared = shared   # the side others already have: its finding numbers stay
        self.conflicts: list[tuple[str, Any, Any, Any]] = []
        self.notes: list[str] = []

    def conflict(self, label: str, base: Any, ours: Any, theirs: Any) -> Any:
        if label in self.take:
            self.used.add(label)
            return ours if self.take[label] == "ours" else theirs
        self.conflicts.append((label, base, ours, theirs))
        return ours

    # -- one value ------------------------------------------------------------------------------------------------
    def value(self, path: str, base: Any, ours: Any, theirs: Any, record: bool = False) -> Any:
        if same(ours, theirs) or same(theirs, base):
            return ours
        if same(ours, base):
            return theirs
        if path in MEASURED and isinstance(ours, dict) and isinstance(theirs, dict):
            return self.measured(path, base, ours, theirs)
        if isinstance(ours, dict) and isinstance(theirs, dict):
            if same(timeless(ours), timeless(theirs)):
                return ours if latest(ours) >= latest(theirs) else theirs
            if record or path not in GROUPS and any(map(is_time, [*ours, *theirs])):
                return self.conflict(path, base, ours, theirs)
            return self.group(path, base if isinstance(base, dict) else {}, ours, theirs)
        if isinstance(ours, list) and isinstance(theirs, list):
            before = base if isinstance(base, list) else []
            if path in KEYED:
                return self.keyed(path, KEYED[path], before, ours, theirs)
            if path in SETS:
                return self.words(before, ours, theirs)
        if is_time(path.rsplit(".", 1)[-1]) and when(ours) and when(theirs):
            return ours if when(ours) >= when(theirs) else theirs
        return self.conflict(path, base, ours, theirs)

    def group(self, path: str, base: dict, ours: dict, theirs: dict) -> dict:
        out = {}
        for key in [*ours, *(k for k in theirs if k not in ours)]:
            got = self.value(f"{path}.{key}" if path else key,
                             *(side.get(key, ABSENT) for side in (base, ours, theirs)))
            if got is not ABSENT:
                out[key] = got
        return out

    def words(self, base: list, ours: list, theirs: list) -> list:
        """What both have, minus what either removed, plus what either added."""
        o, t, b = (set(map(canon, side)) for side in (ours, theirs, base))
        keep = (o & t) | ((o | t) - b)
        out = {canon(x): x for x in [*ours, *theirs] if canon(x) in keep}
        return list(out.values())

    def keyed(self, path: str, keys: tuple, base: list, ours: list, theirs: list) -> list:
        def table(side: list) -> dict | None:
            rows = {tuple(canon(x.get(k)) for k in keys): x for x in side if isinstance(x, dict)}
            return rows if len(rows) == len(side) else None   # an item with no identity, or two with the same one
        b, o, t = table(base), table(ours), table(theirs)
        if b is None or o is None or t is None:
            return self.conflict(path, base, ours, theirs)
        out = []
        for row in [*o, *(r for r in t if r not in o)]:
            sides = [side.get(row, ABSENT) for side in (b, o, t)]
            item = next(x for x in reversed(sides) if x is not ABSENT)
            got = self.value(f"{path}[{' · '.join(str(item.get(k)) for k in keys)}]", *sides, record=True)
            if got is not ABSENT:
                out.append(got)
        return out

    def measured(self, path: str, base: Any, ours: dict, theirs: dict) -> dict:
        def ran(block: dict) -> datetime:   # when the tool ran, not when an answer inside it was written
            skipped = block.get("skipped")
            times = [t for part in (block, skipped if isinstance(skipped, dict) else {})
                     for k, v in part.items() if is_time(k) and (t := when(v))]
            return max(times) if times else latest(block)
        first = ran(ours) >= ran(theirs)
        out = json.loads(json.dumps(ours if first else theirs))
        self.notes.append(f"{path}: recorded on both sides; the later one ({'ours' if first else 'theirs'}) stands")
        if path == "spec_review" and ours.get("branch") and theirs.get("branch") and ours["branch"] != theirs["branch"]:
            return self.reviews(out, theirs if first else ours)
        for kept, keys in KEPT.items():
            if not kept.startswith(path + "."):
                continue
            steps = kept[len(path) + 1:].split(".")

            def lists(block: Any) -> list:
                for s in steps:
                    block = block.get(s) if isinstance(block, dict) else None
                return block if isinstance(block, list) else []
            b, o, t = lists(base), lists(ours), lists(theirs)
            if not o and not t:
                continue
            rows = self.words(b, o, t) if keys is None else self.keyed(kept, keys, b, o, t)
            if kept == "spec_review.findings":
                rows = self.renumber(rows, t if self.shared == "theirs" else o)
            place = out
            for s in steps[:-1]:
                if not isinstance(place.get(s), dict):
                    place[s] = {}
                place = place[s]
            place[steps[-1]] = rows
        return out

    def reviews(self, last: dict, other: dict) -> dict:
        """Two changes, each with its own review: the other one goes beside the last, with its findings and its level."""
        rows: dict = {}
        for side in (other, last):
            for e in [*(side.get("earlier") or []), *([{k: v for k, v in other.items() if k != "earlier"}] if side is other else [])]:
                if isinstance(e, dict):
                    rows[canon([e.get("branch"), e.get("head_sha")])] = e
        self.notes.append(f"spec_review: the review of {other['branch']} is kept in `earlier`")
        return {**last, "earlier": list(rows.values())}

    def renumber(self, rows: list, shared: list) -> list:
        """Both branches gave F3 to a different finding: the number the others already read stays."""
        known = {(r.get("id"), r.get("fingerprint")) for r in shared if isinstance(r, dict)}
        taken = {i for i, _ in known}
        ids = [str(r.get("id")) for r in rows] + [str(i) for i in taken]
        top = max([int(i[1:]) for i in ids if i[:1] == "F" and i[1:].isdigit()] or [0])
        out = []
        for r in rows:
            if (r.get("id"), r.get("fingerprint")) not in known and r.get("id") in taken:
                top += 1
                self.notes.append(f"spec_review: finding {r.get('id')} ({r.get('summary')}) is now F{top}, "
                                  "the other side had used its number")
                r = {**r, "id": f"F{top}"}
            taken.add(r.get("id"))
            out.append(r)
        return out

    # -- the fields with rules of their own -----------------------------------------------------------------------
    def history(self, base: list, ours: list, theirs: list) -> list:
        """The common past as it is, then what each side added, by date. An entry both added counts once."""
        b, o, t = (Counter(map(canon, side)) for side in (base, ours, theirs))
        if b - o and b - t:
            if same(ours, theirs):
                return ours
            return self.conflict("history", base, ours, theirs)   # both rewrote what was already there
        past = ours if b - o else theirs if b - t else base

        def added(side: list, skip: Counter) -> list:
            skip, out, last = Counter(skip), [], datetime.min.replace(tzinfo=timezone.utc)
            for entry in side:
                if skip[canon(entry)] > 0:
                    skip[canon(entry)] -= 1
                    continue
                last = (when(entry.get("ran_at")) if isinstance(entry, dict) else None) or last   # undated: stays beside the one before
                out.append((last, entry))
            return out
        if past is ours:
            new = added(theirs, b + (o - b))
        elif past is theirs:
            new = added(ours, b + (t - b))
        else:
            new = added(ours, b) + added(theirs, b + (o - b))
        return [*past, *(e for _, e in sorted(new, key=lambda x: x[0]))]

    def phase(self, base: dict, ours: dict, theirs: dict) -> tuple[Any, Any]:
        """(phase, the last phase the gates checked). Never further than one of the two sides was checked."""
        b, o, t = ((phases.normalize(m.get("phase")), meta_io.checked_phase(m)) for m in (base, ours, theirs))
        if o == t or t == b:
            return o
        if o == b:
            return t
        i, j, start = phases.index(o[0]), phases.index(t[0]), phases.index(b[0])
        if i is None or j is None or i != j and min(i, j) < (start or 0):   # unknown, or one side went back on purpose
            picked = self.conflict("phase", b[0], o[0], t[0])
            return t if picked == t[0] and picked != o[0] else o
        low, high = (o, t) if i <= j else (t, o)
        if i == j:   # the same phase, checked up to a different point: the lower one is what is sure
            return min(o, t, key=lambda p: -1 if phases.index(p[1]) is None else phases.index(p[1]))
        self.notes.append(f"phase: one side is at {low[0]}, the other at {high[0]}. The file says {low[0]}: once the merge "
                          f"is complete, run `update_meta.py <root> set-phase {high[0]}`, so the gates read the merged code")
        return low

    def artifacts(self, root: Path, base: dict, ours: dict, theirs: dict) -> dict:
        """The entry that describes the file as it is after the merge."""
        out = {}
        for path in [*ours, *(p for p in theirs if p not in ours)]:
            b, o, t = (side.get(path, ABSENT) for side in (base, ours, theirs))
            if same(o, t) or same(t, b):
                got = o
            elif same(o, b):
                got = t
            else:
                sides = [x for x in (o, t) if x is not ABSENT]
                file = root / path
                sha = sha256_file(file) if file.is_file() else None
                match = [x for x in sides if x.get("sha256") == sha]
                got = max(match or sides, key=latest)
                if not match:
                    self.notes.append(f"artifacts: {path} is not the file either side recorded. When it is as you want it, "
                                      "record it again with `update_meta.py <root> record-artifact`")
            if got is not ABSENT:
                out[path] = got
        return out

    def run(self, root: Path, base: dict, ours: dict, theirs: dict) -> tuple[dict, Any]:
        """The merged document and its checked phase. Read `conflicts` before using them."""
        rest = self.group("", *({k: v for k, v in m.items() if k not in HANDLED} for m in (base, ours, theirs)))
        phase, checked = self.phase(base, ours, theirs)
        special = {
            "phase": phase,
            "history": self.history(*(m.get("history") or [] for m in (base, ours, theirs))),
            "artifacts": self.artifacts(root, *(m.get("artifacts") or {} for m in (base, ours, theirs))),
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "contract_version": max(m.get("contract_version") or 1 for m in (ours, theirs)),
        }
        order = [*ours, *(k for k in theirs if k not in ours)]
        out = {k: special[k] if k in special else rest[k] for k in order if k in special or k in rest}
        out.update({k: v for k, v in special.items() if k not in out and v not in (None, [], {})})
        return out, checked


# -- git ----------------------------------------------------------------------------------------------------------
def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8")


def stages(root: Path) -> dict[int, dict]:
    """{1: ancestor, 2: ours, 3: theirs}, those git has. Empty when the file is not in conflict."""
    listed = git(root, "ls-files", "-u", "--", FILE)
    if listed.returncode != 0:
        raise ValueError(f"{root} is not in a git repository: {listed.stderr.strip()}")
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        for n in sorted({int(line.split("\t")[0].split()[2]) for line in listed.stdout.splitlines()}):
            text = git(root, "show", f":{n}:./{FILE}")
            if text.returncode != 0:
                raise ValueError(text.stderr.strip())
            copy = Path(tmp) / f"{n}.json"
            copy.write_text(text.stdout, encoding="utf-8")
            try:
                out[n] = meta_io.read_meta(copy)
            except meta_io.InvalidMeta as e:
                raise ValueError(f"the {('ancestor', 'ours', 'theirs')[n - 1]} version is not a valid meta.json: {e}") from None
    return out


def incoming(root: Path) -> str:
    for ref in ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if git(root, "rev-parse", "-q", "--verify", ref).returncode == 0:
            return ref
    return ""


def show(value: Any) -> str:
    return "(not there)" if value is ABSENT else json.dumps(value, ensure_ascii=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--take", action="append", default=[], metavar="FIELD=ours|theirs",
                    help="for a field reported in conflict, the side the user picked; once per field")
    a = ap.parse_args(argv)
    root, path = a.root.resolve(), a.root.resolve() / FILE
    take = {}
    for x in a.take:
        field, eq, side = x.rpartition("=")
        if not eq or side not in ("ours", "theirs"):
            print(f"--take {x!r}: write FIELD=ours or FIELD=theirs", file=sys.stderr)
            return 2
        take[field] = side
    if not path.parent.is_dir():
        print(f"no .workflow/ in {root}", file=sys.stderr)
        return 2
    with meta_io.locked(path.parent):
        try:
            got = stages(root)
        except ValueError as e:
            print(f"{e}\n  Nothing was changed.", file=sys.stderr)
            return 2
        if not got:
            print(f"{FILE} is not in conflict: nothing to do")
            return 0
        if 2 not in got or 3 not in got:
            print(f"one side deleted {FILE} and the other changed it: ask the user which one is right.", file=sys.stderr)
            return 2
        newest = max(m.get("contract_version") or 1 for m in got.values())
        if newest > meta_io.CONTRACT_VERSION:
            print(f"{FILE} was written under a newer dev-flow contract (version {newest}). Nothing was changed. "
                  "Update the dev-flow skills, then run this again.", file=sys.stderr)
            return 2
        other = incoming(root)
        m = Merge(take, shared="ours" if other == "REBASE_HEAD" else "theirs")
        merged, checked = m.run(root, got.get(1, {}), got[2], got[3])
        unknown = sorted(set(take) - m.used)
        if unknown:
            print(f"--take: not in conflict: {', '.join(unknown)}. Nothing was changed.", file=sys.stderr)
            return 2
        if m.conflicts:
            print(f"{FILE}: both sides changed the same thing in {len(m.conflicts)} place(s). Nothing was changed.")
            print(f"  ours   = {git(root, 'log', '-1', '--format=%h %s', 'HEAD').stdout.strip()}"
                  + ("   (in a rebase this is the branch you are moving onto)" if other == "REBASE_HEAD" else ""))
            if other:
                print(f"  theirs = {git(root, 'log', '-1', '--format=%h %s', other).stdout.strip()}")
            for label, base, ours, theirs in m.conflicts:
                print(f"\n{label}\n  before: {show(base)}\n  ours:   {show(ours)}\n  theirs: {show(theirs)}")
            again = " ".join([*(f"--take '{k}={v}'" for k, v in take.items()),
                              *(f"--take '{c[0]}=<ours|theirs>'" for c in m.conflicts)])
            print("\nA choice of the user's is theirs to settle: show them both sides and ask. Then run\n"
                  f"  python3 {Path(__file__).resolve()} {root} {again}")
            return 1
        meta_io.write_json(path, merged, phase_checked=checked if isinstance(checked, str) else None)
    staged = git(root, "add", "--", FILE)
    if staged.returncode != 0:
        print(f"written, but not staged: {staged.stderr.strip()}", file=sys.stderr)
        return 2
    print(f"{FILE}: joined and staged ({len(merged.get('history') or [])} history entries)")
    for n in m.notes:
        print(f"- {n.replace('<root>', str(root))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
