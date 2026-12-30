#!/usr/bin/env python3
"""book.py — the test books of a project: their cases, what the tester saw, and whether a version passed.

    book.py new      sprint-7 [--scope sprint|release|hotfix]   the file to fill (a version number is a release)
    book.py check    sprint-7                 is the book complete? (exit 1 and the list when it is not)
    book.py list     1.2.0 [--json]           what this book brings, and every case it runs
    book.py list     product|sprint-7 --area cart | --of US-4
                                              one part of the app, or one feature, with the critical paths linked to it
    book.py result   1.2.0 CASE pass|fail|blocked --observed "…" [--issue 51] [--evidence PATH] [--commit SHA]
                                              what the tester saw. `fail` needs --issue; `--was-not-the-app "why"` lets
                                              a failed case pass on the same code
    book.py explored 1.2.0 --areas "cart, sign-in" [--issue 52]... [--private 1] | --not-done "why"
                                              adds to what was explored before; --private counts the reports that must
                                              not be described here (security)
    book.py ready    1.2.0 [--commit SHA] [--json]
                                              exit 0 only when every case has an answer and every must-pass case passed
                                              on this very code

Books live in `docs/test-book/`. `product.md` is the whole application: its must-pass cases are the critical paths.
A sprint (and a hotfix) runs its own cases and the critical paths; a release runs its own, those of the sprints it
includes, and the whole product. `<name>.results.json` is written only here. A result belongs to a commit and to the
text of its case: when the code or the case changes, a must-pass case runs again. `docs/test-book/`, the changelog,
`.workflow/` and the `verify-<app>` manuals are not code. It never opens an issue and never judges severity: `bug-triage` does. Needs git. Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import story_lines  # noqa: E402 — vendored copy of prd-from-idea/scripts/story_lines.py

DIR = "docs/test-book"
NAME = re.compile(r"(?!product$)[A-Za-z0-9][\w.-]*")
BY = re.compile(r"(light|standard|deep):[\w.-]+/[\w.:/@#+\[\]=-]+/[\w-]+(,tokens=\d+)?")   # as in bug-triage/scripts/triage.py
CASE = re.compile(r"^### +(\S+) +(?:—|–|-) +(.+?)\s*$")
FIELD = re.compile(r"^- \*\*(Must|From|Area|Given|Steps|Expected):\*\*\s*(.*)$")
ITEM = re.compile(r"^- +(.+?)(?: +(?:—|–) +(.*))?$")
HEAD = re.compile(r"^(Stage|Scope|Includes): *(.*?)\s*$", re.M)
SCOPES = ("sprint", "release", "hotfix")
UNTESTED = re.compile(r"not tested: *(\S.*)$", re.I)
# what changes nothing in the app: the books, the changelog, dev-flow's papers (requirements, plan, state) and the manuals of app-verification.
# The rest of `.claude/` counts: an app can read its own skills from there
NOT_CODE = (":(exclude,glob)**/CHANGELOG.md", ":(exclude,glob)**/.workflow/**", ":(exclude,glob)**/.claude/skills/verify-*/**")
CASE_TEMPLATE = """### <fill: pay-declined-card> — <fill: a declined card does not lose the cart>

- **Must:** <fill: yes or no>
- **From:** <fill: #31, US-4>
- **Area:** <fill: cart, or delete this line where the project has no areas>
- **Given:** <fill: who, on which device, with which data>
- **Steps:**
  1. <fill: what the customer does>
- **Expected:** <fill: what they see, and what is saved>
"""
TEMPLATE = """# Test book — {name}

Stage: draft
Scope: {scope}
{includes}
## Contents

What it brings, one line each: issues, stories, fixed bugs. A line no case can check ends with `not tested: <why>`.

- <fill: #31 — pay by card>

## Cases

""" + CASE_TEMPLATE
PRODUCT = """# Test book — the product

The whole application, as it is today. `Must: yes` marks the critical paths: what the product cannot live without, run
in every sprint. The rest runs at every release, and in the full run between two of them.

Full run: every 14 days without a release

## Contents

Only what no case can check, with `not tested: <why>`.

## Cases

""" + CASE_TEMPLATE


class Refused(Exception):
    """A rule said no; the message carries the way through."""


# --- reading a book -----------------------------------------------------------------------------------------------
def visible(text: str) -> str:
    """Comments blanked out, line numbers kept."""
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


def parse(text: str) -> dict:
    text = visible(text)
    head = {k.lower(): v for k, v in reversed(HEAD.findall(text.split("\n## ", 1)[0]))}
    book: dict = {"stage": head.get("stage", "").lower(), "scope": head.get("scope", "").lower(), "items": [],
                  "includes": [x.strip() for x in head.get("includes", "").split(",") if x.strip()],
                  "cases": [], "problems": []}
    case, field, section = None, None, ""
    for line in text.splitlines():
        if line.startswith("## "):
            case, field, section = None, None, line[3:].strip().lower()
            continue
        if line.startswith("### "):
            field = None
            m = CASE.match(line)
            if not m:
                case = None
                book["problems"].append(f"a case heading is not `### id — title`: {line}")
                continue
            case = {"id": m.group(1), "title": m.group(2)}
            book["cases"].append(case)
            continue
        if case is None:
            m = ITEM.match(line) if section == "contents" else None
            if m:
                book["items"].append({"ref": m.group(1).strip(), "text": (m.group(2) or "").strip()})
            continue
        m = FIELD.match(line)
        if m:
            field = m.group(1).lower()
            if field in case:
                book["problems"].append(f"{case['id']}: {m.group(1)} is there twice")
            case[field] = m.group(2)
        elif field:
            case[field] += "\n" + line.rstrip()
    for c in book["cases"]:
        for k in ("must", "from", "given", "steps", "expected"):
            c[k] = c.get(k, "").strip()
        c["refs"] = [x.strip() for x in c["from"].split(",") if x.strip()]
        c["areas"] = [x.strip().lower() for x in c.get("area", "").split(",") if x.strip()]
        c["is_must"] = c["must"].lower().startswith("yes")
        # the words the result answers: a new expected result is a new question
        words = [c["title"], "yes" if c["is_must"] else "no", c["given"], c["steps"], c["expected"]]
        c["hash"] = hashlib.sha256(json.dumps([" ".join(w.split()) for w in words]).encode()).hexdigest()[:12]
    return book


def folder(root: Path) -> Path:
    return root / DIR


def read(root: Path, name: str) -> dict:
    path = folder(root) / f"{name}.md"
    if not path.is_file():
        raise Refused(f"no {DIR}/{name}.md: `book.py new {name}`" if name != "product" else
                      f"no {DIR}/product.md, the whole application's cases: `book.py new` writes it")
    text = path.read_text(encoding="utf-8")
    return {**parse(text), "name": name, "fill": visible(text).count("<fill:")}


def load(root: Path, name: str) -> tuple[list, list]:
    """The books that make up this one, itself first, and every case it runs, the critical paths first."""
    if not NAME.fullmatch(name):
        raise Refused("a book's name is letters, digits, dots and dashes, and not `product`")
    book, product = read(root, name), read(root, "product")
    release = book["scope"] == "release"
    for x in book["includes"]:
        if not NAME.fullmatch(x) or x == name:
            raise Refused(f"Includes: {x!r} is not another book's name")
    books = [book] + [read(root, x) for x in book["includes"]] + [product]
    cases = [{**c, "book": k["name"]} for k in books for c in k["cases"]
             if k is not product or release or c["is_must"]]
    return books, sorted(cases, key=lambda c: (not c["is_must"], c["book"] != "product"))


def named_areas(root: Path) -> list:
    """The project's own list of areas, the one the triage labels with: `meta.json#scrum.areas`."""
    try:
        return [x.lower() for x in json.loads((root / ".workflow" / "meta.json").read_text(encoding="utf-8"))["scrum"]["areas"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def pick(root: Path, name: str, area: str | None, of: str | None) -> tuple[list, int]:
    """One area or one feature, and the critical paths that go through it. A critical path that names no area could go
    through any, so it is always there. Also how many cases say no area, and may be missing here."""
    books = [read(root, "product")] if name == "product" else load(root, name)[0]
    cases = [{**c, "book": k["name"]} for k in books for c in k["cases"]]
    area = area.strip().lower() if area else None
    mine = [c for c in cases if (area in c["areas"] if area else of in c["refs"])]
    if not mine:
        there = sorted({x for c in cases for x in (c["areas"] if area else c["refs"])} | set(named_areas(root) if area else []))
        raise Refused(f"no case of {'the area ' + area if area else of} in {', '.join(k['name'] for k in books)}. There is: "
                      f"{', '.join(there) or 'none'}")
    through = {area} if area else {x for c in mine for x in c["areas"]}
    ids = {c["id"] for c in mine}
    paths = [c for c in cases if c["is_must"] and c["id"] not in ids and (not c["areas"] or not through or through & set(c["areas"]))]
    unsaid = sum(not c["areas"] and not c["is_must"] for c in cases) if area else 0
    return mine + paths, unsaid


def problems(root: Path, name: str) -> list:
    books, cases = load(root, name)
    book, product, out = books[0], books[-1], []
    for k in books:
        if k["fill"]:
            out.append(f"{k['name']}.md: {k['fill']} `<fill: …>` left")
        out += k["problems"]
    if book["stage"] not in ("draft", "final"):
        out.append(f"{name}.md needs a line `Stage: draft` or `Stage: final`")
    if book["scope"] not in SCOPES:
        out.append(f"{name}.md needs a line `Scope:` with one of {', '.join(SCOPES)}")
    if book["includes"] and book["scope"] != "release":
        out.append(f"{name}.md: only a release includes other books")
    if not any(c["is_must"] for c in product["cases"]):
        out.append("product.md has no must-pass case: the critical paths come first")
    seen: dict = {}
    areas = named_areas(root)
    for c in [{**c, "book": k["name"]} for k in books for c in k["cases"]]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,60}", c["id"]):
            out.append(f"{c['id']}: an id is lowercase letters, digits and dashes")
        if c["id"] in seen:
            out.append(f"{c['id']}: two cases have this id ({seen[c['id']]}.md and {c['book']}.md)")
        seen[c["id"]] = c["book"]
        out += [f"{c['id']}: {k.capitalize()} is empty" for k in ("from", "given", "steps", "expected") if not c[k]]
        out += [f"{c['id']}: {x!r} is not an area of this project ({', '.join(areas)})" for x in c["areas"] if areas and x not in areas]
        if not re.match(r"(yes|no)\b", c["must"], re.I):
            out.append(f"{c['id']}: Must is `yes` or `no`")
    if not book["items"] and not book["includes"]:
        out.append(f"{name}.md: Contents lists nothing it brings")
    refs = {r for k in books for c in k["cases"] for r in c["refs"]}
    items = [i for k in books for i in k["items"]]
    out += [f"{i['ref']}: no case comes from it. Write one, or end its line with `not tested: <why>`"
            for i in items if i["ref"] not in refs and not UNTESTED.search(i["text"])]
    prd = root / ".workflow" / "PRD.md"
    if book["scope"] == "release" and prd.is_file():  # a release answers for the whole application
        text = prd.read_text(encoding="utf-8")
        known = refs | {i["ref"] for i in items}
        out += [f"{s}: a story of the PRD with no case. Write it in product.md, or list it there under Contents with "
                "`not tested: <why>`" for s, _ in story_lines.read(text) if s not in known]
        if lost := story_lines.problem(text):   # a story nobody read would leave with no case, and no word
            out.append(lost)
    return out


# --- git ----------------------------------------------------------------------------------------------------------
def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def commit_of(root: Path, ref: str | None) -> str:
    r = git(root, "rev-parse", "--verify", "--quiet", f"{ref or 'HEAD'}^{{commit}}")
    if r.returncode:
        raise Refused(f"{ref or 'HEAD'} is not a commit here: a result belongs to one. Fetch it first")
    return r.stdout.strip()


def same_code(root: Path, a: str, b: str) -> bool:
    if a == b:
        return True
    top = git(root, "rev-parse", "--show-toplevel").stdout.strip() or str(root)
    here = Path(root).resolve().relative_to(Path(top).resolve()).as_posix()
    books = DIR if here == "." else f"{here}/{DIR}"
    r = git(Path(top), "diff", "--quiet", a, b, "--", ".", f":(exclude){books}", *NOT_CODE)
    return r.returncode == 0  # an unknown commit is not the same code


def clean(root: Path) -> None:
    r = git(root, "status", "--porcelain", "--", ".", f":(exclude){DIR}", *NOT_CODE)
    if r.returncode or r.stdout.strip():
        what = ", ".join(x[3:] for x in r.stdout.splitlines()[:3])
        raise Refused(f"files that are in no commit ({what}), so what was tested has none. Test a clean checkout, have git "
                      "ignore what is not code, or pass --commit with the one the tested build was made from")


# --- results ------------------------------------------------------------------------------------------------------
def results(root: Path, name: str) -> dict:
    p = folder(root) / f"{name}.results.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"cases": {}, "explored": []}


def save(root: Path, name: str, data: dict) -> None:
    p = folder(root) / f"{name}.results.json"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def final(root: Path, name: str) -> list:
    """The cases, when the book may be run: complete, and brought up to date with what was built."""
    left = problems(root, name)
    if left:
        raise Refused(f"the book is not complete: {left[0]}" + (f" (+{len(left) - 1} more: book.py check)" if left[1:] else ""))
    books, cases = load(root, name)
    if books[0]["stage"] != "final":
        raise Refused(f"{name}.md is still a draft: bring it up to date with what was built, then write `Stage: final`")
    return cases


def ref(issue: str | None) -> str | None:
    """`51` and `#51` are the same issue; `SHOP-51` stays as it is."""
    issue = (issue or "").strip()
    return f"#{issue}" if issue.isdigit() else issue or None


def signed(by: str | None) -> str | None:
    """Which level, agent, model and effort did the work, in the form `triage.py compare` uses too."""
    if by and not BY.fullmatch(by):
        raise Refused(f"--by {by!r} is not level:agent/model/effort, e.g. standard:codex/<model>/medium, with `unknown` for what "
                      "you cannot tell (dev-flow/references/levels.md)")
    return by


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def record(root: Path, name: str, case_id: str, outcome: str, observed: str, issue: str | None = None,
           evidence: str | None = None, commit: str | None = None, not_app: str | None = None, by: str | None = None) -> str:
    case = next((c for c in final(root, name) if c["id"] == case_id), None)
    if not case:
        raise Refused(f"{name} runs no case {case_id}: `book.py list {name}`")
    if not observed.strip():
        raise Refused("--observed is what was seen on the screen, not the expected result again")
    issue = ref(issue)
    if outcome == "fail" and not issue:
        raise Refused("a failed case needs its issue: file it through `bug-triage` (Report), then pass --issue")
    if not commit:
        clean(root)
    sha, data = commit_of(root, commit), results(root, name)
    old = data["cases"].get(case_id)
    if (outcome == "pass" and old and old["outcome"] == "fail" and old["hash"] == case["hash"]
            and same_code(root, old["commit"], sha) and not (not_app or "").strip()):
        raise Refused(f"{case_id} failed on this same code ({old['issue']}): a case that fails and then passes is an "
                      "intermittent bug, and stays failed. Only if the cause was the test environment: "
                      "--was-not-the-app \"<what it was>\"")
    new = {"outcome": outcome, "observed": observed.strip(), "issue": issue, "evidence": evidence, "commit": sha,
           "hash": case["hash"], "at": now(), "was_not_the_app": not_app, "by": signed(by)}
    data["cases"][case_id] = {k: v for k, v in new.items() if v}
    save(root, name, data)
    return f"{case_id}: {outcome}" + (f" ({issue})" if issue else "")


def explored(root: Path, name: str, areas: str | None, issues: list, not_done: str | None,
             commit: str | None = None, private: int = 0, by: str | None = None) -> str:
    final(root, name)
    if not (areas or not_done or "").strip():
        raise Refused("say which areas were explored, or why it was not done")
    if not commit:
        clean(root)
    data = results(root, name)
    new = {"areas": areas, "issues": [ref(x) for x in issues], "private": private, "not_done": not_done,
           "commit": commit_of(root, commit), "at": now(), "by": signed(by)}
    data["explored"].append({k: v for k, v in new.items() if v})
    save(root, name, data)
    return "exploration recorded"


def ready(root: Path, name: str, commit: str | None = None) -> dict:
    cases = final(root, name)
    if not commit:
        clean(root)
    sha, data = commit_of(root, commit), results(root, name)
    out: dict = {"version": name, "commit": sha, "cases": len(cases), "passed": [], "failed": [], "to_run": [], "open": [], "untested": []}
    for c in cases:
        r = data["cases"].get(c["id"])
        what = f"{c['id']} — {c['title']}"
        if not r:
            out["to_run"].append(f"{what}: never run")
        elif r["hash"] != c["hash"]:
            out["to_run"].append(f"{what}: the case changed after it was run")
        elif c["is_must"] and not same_code(root, r["commit"], sha):
            out["to_run"].append(f"{what}: was {r['outcome']} on {r['commit'][:8]}, and the code changed since")
        elif r["outcome"] == "pass":
            out["passed"].append(what)
        elif not c["is_must"]:
            out["open"].append(f"{what}: {r['outcome']}, {r.get('issue') or r['observed']}")
        elif r["outcome"] == "fail":
            out["failed"].append(f"{what}: {r['issue']}")
        else:
            out["to_run"].append(f"{what}: blocked, {r['observed']}")
    done = data["explored"]
    if not done:
        out["to_run"].append("the free exploration: never done")
    elif not any(x.get("areas") for x in done):
        out["open"].append(f"no free exploration: {done[-1]['not_done']}")
    elif not any(same_code(root, x["commit"], sha) for x in done if x.get("areas")):
        out["open"].append("the free exploration was done on older code")
    found = list(dict.fromkeys(i for x in done for i in x.get("issues", [])))
    if found:
        out["open"].append(f"found by exploring, for the triage to judge: {', '.join(found)}")
    if n := sum(x.get("private", 0) for x in done):
        out["open"].append(f"{n} private report{'s' if n > 1 else ''} (security): ask the tester, not written here")
    out["untested"] = [f"{i['ref']}: {UNTESTED.search(i['text']).group(1)}" for k in load(root, name)[0]
                       for i in k["items"] if UNTESTED.search(i["text"])]
    out["ready"] = not out["failed"] and not out["to_run"]
    return out


def show(r: dict) -> str:
    heads = (("failed", "Must pass, and failed"), ("to_run", "Not checked"), ("open", "Open: a serious one still stops a release"),
             ("untested", "Not tested, by choice"))
    parts = [f"{r['version']} on {r['commit'][:8]}: " + ("the test book passed" if r["ready"] else "NOT passed")
             + f" — {len(r['passed'])} of {r['cases']} cases passed"]
    parts += [f"{h}\n" + "\n".join(f"- {x}" for x in r[k]) for k, h in heads if r[k]]
    return "\n\n".join(parts)


def new(root: Path, name: str, scope: str | None = None) -> str:
    d, done = folder(root), []
    d.mkdir(parents=True, exist_ok=True)
    scope = scope or ("release" if re.match(r"v?\d+\.\d+", name) else "sprint")
    includes = "Includes: <fill: sprint-6, sprint-7, or delete this line>\n" if scope == "release" else ""
    for n, text in (("product", PRODUCT), (name, TEMPLATE.format(name=name, scope=scope, includes=includes))):
        if (d / f"{n}.md").exists():
            done.append(f"{n}.md already there, not touched")
        else:
            (d / f"{n}.md").write_text(text, encoding="utf-8")
            done.append(f"{n}.md to fill")
    return "; ".join(done)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("new", "check", "list", "result", "explored", "ready"):
        c = sub.add_parser(cmd)
        c.add_argument("name", help="the book: sprint-7, 1.2.0")
        c.add_argument("--root", type=Path, default=Path("."))
        if cmd in ("result", "explored", "ready"):
            c.add_argument("--commit", help="the commit the tested build was made from (default: HEAD, clean)")
    c = sub.choices["result"]
    c.add_argument("case")
    c.add_argument("outcome", choices=("pass", "fail", "blocked"))
    c.add_argument("--observed", required=True, help="what was on the screen")
    c.add_argument("--issue", help="the issue filed for it: 51, SHOP-51")
    c.add_argument("--evidence", help="what proves it, where others can open it")
    c.add_argument("--was-not-the-app", metavar="WHY", help="it failed because of the test environment, now repaired")
    c = sub.choices["explored"]
    c.add_argument("--areas", help="what was explored")
    c.add_argument("--issue", action="append", default=[], help="one found while exploring; repeat it for each")
    c.add_argument("--private", type=int, default=0, metavar="N", help="security reports made in private")
    c.add_argument("--not-done", metavar="WHY")
    sub.choices["new"].add_argument("--scope", choices=SCOPES)
    for cmd in ("result", "explored"):
        sub.choices[cmd].add_argument("--by", metavar="LEVEL:AGENT/MODEL/EFFORT", help="which level, agent, model and effort tested it")
    for cmd in ("list", "ready"):
        sub.choices[cmd].add_argument("--json", action="store_true")
    part = sub.choices["list"].add_mutually_exclusive_group()
    part.add_argument("--area", help="only this part of the app, and the critical paths that go through it")
    part.add_argument("--of", metavar="REF", help="only one feature: the reference its cases have in From, US-4 or #31")
    a = ap.parse_args(argv)
    try:
        if not NAME.fullmatch(a.name) and not (a.cmd == "list" and a.name == "product"):
            raise Refused("a book's name is letters, digits, dots and dashes, and not `product`")
        if a.cmd == "new":
            print(new(a.root, a.name, a.scope))
        elif a.cmd == "list":
            if a.area or a.of:
                cases, unsaid = pick(a.root, a.name, a.area, a.of)
                head = f"{len(cases)} cases" + (f". {unsaid} more say no area: look whether they belong here" if unsaid else "") + "\n\n"
            elif a.name == "product":
                cases, head = [{**c, "book": "product"} for c in read(a.root, "product")["cases"]], ""
            else:
                books, cases = load(a.root, a.name)
                brings = [f"- {i['ref']} — {i['text']}" for k in books[:-1] for i in k["items"]]
                head = "What it brings\n" + "\n".join(brings) + "\n\n"
            print(json.dumps(cases, ensure_ascii=False, indent=1) if a.json else head + "\n\n".join(
                f"{c['id']} — {c['title']}  ({'must pass, ' if c['is_must'] else ''}{c['book']}.md)\nGiven: {c['given']}\n"
                f"Steps: {c['steps']}\nExpected: {c['expected']}" for c in cases))
        elif a.cmd == "check":
            left = problems(a.root, a.name)
            books, cases = load(a.root, a.name)
            print("\n".join(left) or f"{a.name}: complete, {books[0]['stage']}, {len(cases)} cases to run")
            return 1 if left else 0
        elif a.cmd == "result":
            print(record(a.root, a.name, a.case, a.outcome, a.observed, a.issue, a.evidence, a.commit,
                         a.was_not_the_app, a.by))
        elif a.cmd == "explored":
            print(explored(a.root, a.name, a.areas, a.issue, a.not_done, a.commit, a.private, a.by))
        else:
            r = ready(a.root, a.name, a.commit)
            print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else show(r))
            return 0 if r["ready"] else 1
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
