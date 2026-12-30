#!/usr/bin/env python3
"""own_tests.py — the project's own tests are red on the integration branch: one issue per cause, never one per test.

    own_tests.py run  --repo O/N --suite unit --run "npx vitest run --reporter=junit --outputFile=/tmp/unit.xml" --junit /tmp/unit.xml
                      --out /tmp/red.json [--branch develop] [--runs 5] [--minutes 5] [--seen "<part of a test's name>"] [--root R]
    own_tests.py file --repo O/N --from /tmp/red.json --cause "<what is wrong, in one sentence>" (--group 1 | --test "<part of a name>")…
                      [--change "#41"] [--link <the CI run>] [--issue 12] [--root R]

`run` opens nothing. It tries the last commit of the branch, tries everything again when something fails (twice at least, then up
to `--runs` times for as long as `--minutes` allows: an unstable test can fail twice in a row), and lists what is red: every time or now and then, gathered by error, and what an open issue already names. The same error is only a first guess at the
same cause: who reads it decides, and calls `file` once per cause. `file` opens one issue that lists every test (key
`tests/<suite>/…`), or adds them to `--issue` when its cause is the same. A test that an open issue names is never filed twice.
A red test on a pull request is not for here: it stops that merge. The rules: references/own-tests.md.

Exit 0 all green or filed, 1 something is red, 2 a rule refused, 3 the tests did not run, and it says why. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage as tr  # noqa: E402
from live import DidNotRun, clean, run_once  # noqa: E402

NAMED = re.compile(r"\btests/[a-z0-9-]+/[\w./:#@-]+", re.ASCII)
LIST = 150   # tests written on one issue: a comment on GitHub holds 65,536 characters


def key_for(suite: str, name: str) -> str:
    return f"tests/{suite}/" + re.sub(r"[^\w./:#@-]+", "-", name, flags=re.ASCII).strip("-.:")[:180]


def tested_commit(root: Path, branch: str) -> str:
    """The commit under test. A red test of work in progress is not a bug of the branch everybody works on."""
    def git(*args) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise tr.Refused("there are changes that are not committed: test the branch as it is, in a clean worktree")
    here, there = git("rev-parse", "HEAD").stdout.strip(), git("rev-parse", f"origin/{branch}").stdout.strip()
    if not here or here != there:
        raise tr.Refused(f"this is not the last commit of origin/{branch}: git fetch origin {branch}, then a worktree on it")
    return here[:10]


def look(suite: str, attempt, runs: int, seen: list = (), minutes: float = 5, clock=time.monotonic) -> list:
    """Every red test: its name, its key, its error, and whether it is red every time."""
    start = clock()
    got = [attempt()]
    asked = {x: next((n for n in got[0] if x in n), None) for x in seen}
    if lost := [x for x, n in asked.items() if n is None]:
        raise tr.Refused(f"no test here is called {', '.join(map(repr, lost))}: write a part of its name as the runner prints it")
    if not asked and not any(got[0].values()):
        return []
    while len(got) < runs and (len(got) < 2 or (clock() - start) * (len(got) + 1) / len(got) <= minutes * 60):
        try:
            got.append(attempt())
        except (DidNotRun, subprocess.TimeoutExpired):   # what the first run saw still stands
            break
    out = []
    for name in sorted({n for run in got for n, why in run.items() if why} | set(asked.values())):
        fails = [run[name] for run in got if run.get(name)]
        always = len(fails) == len(got)
        out.append({"name": name, "key": key_for(suite, name), "always": always, "why": clean(fails[0]) if fails else "",
                    "how": f"{len(fails)} of {len(got)}" + (", and seen failing in CI" if name in asked.values() else "")})
    return out


def grouped(red: list) -> list:
    """The same error, whatever its numbers, is one group. The unstable ones never go with the others."""
    groups: dict = {}
    for x in red:
        groups.setdefault((not x["always"], re.sub(r"\d+", "N", x["why"]).lower() or x["name"]), []).append(x)
    return [groups[k] for k in sorted(groups)]


def known(t) -> dict:
    """The tests that an issue still open already names → that issue. One closed as a duplicate counts for its original."""
    out = {}
    for i in t.closed_duplicates():
        key = tr.key_of(i) or ""
        if key.startswith("tests/") and (first := tr.original(t, key)):
            out.update({k: first["number"] for k in NAMED.findall(i.get("body") or "")})
    for i in t.open_issues():
        if (tr.key_of(i) or "").startswith("tests/"):
            said = [i.get("body") or "", *(c.get("body") or "" for c in t.comments(i["number"]))]
            out.update({k: i["number"] for text in said for k in NAMED.findall(text)})
    return out


def shown(groups: list, have: dict) -> str:
    lines = []
    for n, group in enumerate(groups, 1):
        lines.append(f"group {n} · {'every time' if group[0]['always'] else 'now and then'} · {len(group)} "
                     f"{'test' if len(group) == 1 else 'tests'} · {group[0]['why'] or 'no error here'}")
        lines += [f"  {clean(x['name'])} ({x['how']})" + (f" — already in {tr.ref(have[x['key']])}" if x["key"] in have else "")
                  for x in group]
    return "\n".join(lines)


def chosen(red: list, groups: list, parts: list) -> list:
    all_groups = grouped(red)
    if bad := [g for g in groups if not 1 <= g <= len(all_groups)]:
        raise tr.Refused(f"there is no group {bad[0]}: `run` listed {len(all_groups)}")
    if lost := [p for p in parts if not any(p in x["name"] for x in red)]:
        raise tr.Refused(f"no red test is called {', '.join(map(repr, lost))}")
    picked = [x for g in groups for x in all_groups[g - 1]]
    picked += [x for x in red if x not in picked and any(p in x["name"] for p in parts)]
    if not picked:
        raise tr.Refused("say which tests this cause explains: --group or --test")
    return picked


def file(t, found: dict, cause: str, groups: list, parts: list, change: str = "", link: str = "", issue=None) -> str:
    cause = " ".join(cause.split())
    if len(cause) < 10:
        raise tr.Refused("--cause is a sentence: what is wrong, not the name of a test")
    if tr.EMAIL.search(cause):
        raise tr.Refused("the cause holds an email address")
    have = known(t)
    picked = chosen(found["red"], groups, parts)
    new = [x for x in picked if x["key"] not in have]
    if not new:
        return "nothing to add: already in " + ", ".join(sorted({tr.ref(have[x["key"]]) for x in picked}))
    if len({x["always"] for x in new}) > 1:
        raise tr.Refused("some fail every time and some now and then: that is not one cause until somebody shows it. Two issues")
    rows = "\n".join(f"- `{x['key']}` ({x['how']}) {x['why']}" for x in new[:LIST])
    if len(new) > LIST:
        rows += f"\n- and {len(new) - LIST} more"
    if issue:
        i = t.issue(issue)
        if not (tr.key_of(i) or "").startswith("tests/"):
            raise tr.Refused(f"{tr.ref(issue)} was not opened for the project's tests: file this one, the triage joins them")
        t.comment(issue, f"Red for the same cause: {cause}\n\n{rows}")
        return f"{len(new)} added to {tr.ref(issue)}"
    how = "fail every time" if new[0]["always"] else "fail now and then: unstable tests until somebody shows that the app is wrong"
    body = (f"{cause}\n\nThese tests {how}.\n\n{rows}\n\nFound by the project's own tests on `{found['branch']}`, commit "
            f"{found['commit']}: `{found['command']}`"
            + (f"\nRed since: {change}" if change else "") + (f"\n{link}" if link else ""))
    title = cause if new[0]["always"] else f"Unstable: {cause}"
    origin = "test automatici del progetto" if t.italian else "the project's own tests"
    return tr.file(t, title[:140], body, new[0]["key"], origin=origin)


def span(text: str) -> list:
    a, _, b = text.partition("-")
    return list(range(int(a), int(b or a) + 1))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    for name in ("--suite", "--run", "--junit"):
        r.add_argument(name, required=True)
    r.add_argument("--out", type=Path, required=True, help="where `file` will read it from, outside the repository")
    r.add_argument("--branch", default="develop", help="the branch everybody merges into")
    r.add_argument("--runs", type=int, default=5, help="at most, when something is red")
    r.add_argument("--minutes", type=float, default=5, help="after the second run, stop when one more would go past this")
    r.add_argument("--seen", action="append", default=[], help="a test that CI saw failing on this branch, repeatable")
    f = sub.add_parser("file")
    f.add_argument("--from", dest="found", type=Path, required=True)
    f.add_argument("--cause", required=True)
    f.add_argument("--group", type=span, action="extend", default=[], help="1, or 1-10; repeatable")
    f.add_argument("--test", action="append", default=[])
    f.add_argument("--change", default="", help="the merge that turned them red, when it is known")
    f.add_argument("--link", default="")
    f.add_argument("--issue", type=tr.issue_id, help="the open issue with the same cause")
    for p in (r, f):
        p.add_argument("--repo", required=True)
        p.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        t = tr.tracker(a.repo, tr.meta_of(a.root))
        if a.cmd == "file":
            print(file(t, json.loads(a.found.read_text(encoding="utf-8")), a.cause, a.group, a.test, a.change, a.link, a.issue))
            return 0
        if not re.fullmatch(r"[a-z0-9-]{2,20}", a.suite) or a.runs < 1:
            raise tr.Refused("--suite is one short word, always the same (unit, e2e), and --runs at least 1")
        at = tested_commit(a.root, a.branch)
        red = look(a.suite, lambda: run_once(a.run, None, a.root / a.junit, a.root), a.runs, a.seen, a.minutes)
        a.out.write_text(json.dumps({"branch": a.branch, "commit": at, "command": clean(a.run), "red": red}, ensure_ascii=False,
                                    indent=1), encoding="utf-8")
        few = ("\nonly a run or two: an unstable test can fail both. Run one test of each group alone, ten times, before calling "
               "it broken" if red and int(re.search(r"of (\d+)", red[0]["how"]).group(1)) < 3 else "")
        print(shown(grouped(red), known(t)) + few if red else f"every {a.suite} test passes on {a.branch}, commit {at}")
        return 1 if red else 0
    except tr.Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (DidNotRun, subprocess.TimeoutExpired, OSError, RuntimeError, ValueError) as e:
        print(f"it did not run to the end: {clean(str(e))}. If the last commit broke the tests, that is a bug to file; "
              "if something is missing here, it is not", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
