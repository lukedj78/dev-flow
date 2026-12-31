#!/usr/bin/env python3
"""github_sync.py — push tasks.md to GitHub Issues the scrum way: one issue per open task, recorded by task_key.

    github_sync.py <project-root> --repo OWNER/NAME [--milestone "Sprint 1 — <goal>"] [--footer TEXT] [--dry-run]
    github_sync.py <project-root> --repo OWNER/NAME --rename-labels [--epic "Comprare=buying"]... [--dry-run]
    github_sync.py <project-root> --repo OWNER/NAME --fill-labels [--dry-run]

On GitHub a sprint is one milestone named by its goal, and every issue carries `priority: Pn` (the user's rule,
2026-10-14), plus `estimate: N` (Fibonacci, from the task's `Estimated:` hint) and the `epic:` / `type:` labels.
Label names are English in every project (`references/scrum-model.md`): an epic whose heading is in another language is
named once with `--epic`, kept in meta.json#scrum.epic_labels. `area:` is the part of the app, for tasks and bugs alike
(the task's `Area:` hint, one of meta.json#scrum.areas); this script used it for epics, and `--rename-labels` renames those
labels in place, so every issue keeps its own. `risk:` (low, medium, high) comes from the `Risk:` hint and is never guessed.
`--fill-labels` puts the area and the risk on the open issues created before; one that has its own keeps it.
The repository's existing labels are reused, compared without case; only missing ones are created. Each issue is
written into meta.json#tracker.issue_map (keyed by task_key) as soon as it exists, so a run that stops halfway resumes
without duplicates. `--dry-run` only reads (the label and milestone lists). Bodies are the skeleton the agent then
rewrites to `references/issue-standard.md`. An open checkbox that cannot be read as a task stops the run, with its line
number: none is left out in silence. Needs `gh` logged in. Stdlib only.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
import task_lines  # noqa: E402
import tasks_file  # noqa: E402
from meta_tracker import legacy_shape, migrate, record_issues  # noqa: E402
from task_key import task_key  # noqa: E402

PALETTE = ["0b5d57", "1d76db", "4a3fc9", "9a5b00", "0e8a16", "5319e7", "b60205", "d93f0b", "fbca04", "c5def5", "bfd4f2", "6e7781", "000000"]
TYPES = {"page": ("type: page", "0075ca"), "agent": ("type: agent", "4a3fc9"), "backend": ("type: backend", "1b6e43"),
         "spike": ("type: spike", "fef2c0"), "setup": ("type: setup", "6e7781")}
OLD_TYPES = {"tipo: pagina": "page", "tipo: agente": "agent", "tipo: backend": "backend", "tipo: spike": "spike",
             "tipo: setup": "setup"}
RISKS = {"low": "c2e0c6", "medium": "fbca04", "high": "b60205"}
FIBONACCI = ((2, 1), (4, 2), (8, 3), (24, 5), (40, 8))
HOURS = {"h": 1, "d": 8, "w": 40}


def parse_all(text):
    """The tasks an issue can be made from, and what is wrong with the lines that say they are open work and give none."""
    found, unread = task_lines.read(text)
    tasks = [t for t in found if not t["cut"]]
    for t in tasks:
        m = task_lines.TASK.match(t["line"])   # the text as written: a word struck through stays struck through
        body = m.group(3) if m else t["body"]
        t["body"] = "" if body.strip() == "—" else body
    wrong = task_lines.complaints(unread) + [f"line {t['n']}: under no `## ` heading, so it has no epic: {t['title']}"
                                             for t in tasks if not t["epic"] and not t["done"]]
    return [t for t in tasks if t["epic"]], wrong


def parse(text):
    return parse_all(text)[0]


def epic_name(heading):
    """`Epic: Auth (US-1) · S0` → `Auth`."""
    return re.split(r" \(|·", re.sub(r"^Epic:\s*", "", heading))[0].strip()


def epic_label(epics_in_order, epic, english=None):
    """The epic's label and colour. `english`: the names given to headings in another language, by heading."""
    name = (english or {}).get(epic_name(epic), epic_name(epic)).lower()
    name = name.replace(",", "")  # GitHub rejects commas in label names (HTTP 422)
    return f"epic: {name}"[:50], PALETTE[epics_in_order.index(epic) % len(PALETTE)]


def old_labels(existing, headings, english):
    """The labels this script gave before, and what each is called now: `area: <epic>` and the Italian `tipo:`. A project
    that has an `epic:` label was already moved over: there `area: auth` is the part of the app, though an epic is called Auth."""
    out = {existing[old]: TYPES[new][0] for old, new in OLD_TYPES.items() if old in existing}
    if not any(re.match(r"epic\b", x) for x in existing):
        for h in headings:
            old = f"area: {epic_name(h).lower().replace(',', '')}"[:50]
            if old in existing:
                out[existing[old]] = epic_label(headings, h, english)[0]
    return out


def unnamed(headings, existing, english):
    """The epics about to get a new label whose name nobody said is English."""
    return [n for h in headings for n in [epic_name(h)]
            if n not in english and n.lower() != "setup" and epic_label(headings, h)[0] not in existing]


def rename(repo, old, new, existing, mine, dry_run):
    """One label renamed in place. False when GitHub refuses."""
    if new.lower() in existing:
        print(f"⚠ {old} → {new}: both exist. Put {new} on the issues that carry {old}, then delete {old}")
        return False
    try:
        on = [f"#{x['number']}" for x in pages(f"repos/{repo}/issues?state=all&labels={quote(old, safe='')}") if not x.get("pull_request")]
        if not dry_run:
            api("PATCH", f"repos/{repo}/labels/{quote(old, safe='')}", {"new_name": new})
    except Failed as e:
        print(f"rename failed: {old} → {new}: {e}")
        return False
    print(f"{old} → {new} ({len(on)} issues keep it)")
    others = [n for n in on if n not in mine]
    if others and old.lower().startswith("area"):
        print(f"  not from tasks.md, and they carry it too: {', '.join(others)}. A bug among them needs its area again "
              "(bug-triage: `triage.py label N --area …`)")
    return True


def type_of(t):
    ex = "\n".join(t["extra"])
    if t["title"].lower().startswith("spike"):
        return TYPES["spike"]
    if "screenshot-to-page" in t["body"]:
        return TYPES["page"]
    if "agent/" in ex or "agent/" in t["body"]:
        return TYPES["agent"]
    if t["epic"].lower().startswith("setup"):
        return TYPES["setup"]
    return TYPES["backend"]


def body_of(t, tasks_path, extra_footer=""):
    out = [t["body"], ""] + [l[2:] for l in t["extra"]]
    out += ["", "---", f"Epic: **{re.sub(r'^Epic: *', '', t['epic'])}**", f"Tracked in `{tasks_path}`." + (" " + extra_footer if extra_footer else "")]
    return "\n".join(out)


def points(hint: str):
    """An `Estimated:` hint → the Fibonacci point: `3 — a new table`, how hard and uncertain it is, or the hours of an older
    `tasks.md` (`4h`, `2-8h`, `1d`, `2-3d`, `1w`), where the upper bound decides. None when it is neither."""
    hint = re.split(r"\s[—–]\s", hint.strip().lower())[0]   # the reason may have numbers of its own
    if m := re.fullmatch(r"(\d+)\s*(?:points?|punt[io])?", hint):
        return next((p for _, p in FIBONACCI if int(m.group(1)) <= p), 13)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*([hdw])", hint)
    if not m:
        return None
    hours = float(m.group(2) or m.group(1)) * HOURS[m.group(3)]
    return next((p for limit, p in FIBONACCI if hours <= limit), 13)


def _hint(t, name):
    m = re.search(rf"{name}:\s*([^\n]+)", "\n".join(t["extra"]))
    return m.group(1).strip() if m else None


def judged(t, areas):
    """The task's `Area:` and `Risk:` hints as labels with their colours, and what is wrong with them. The words after a dash
    are the reason, for people. A whole-app task has no area. `areas`: the project's fixed list."""
    out, wrong = [], []
    area, risk = (re.split(r"\s+[—–-]\s+", _hint(t, x) or "")[0].strip(" `").lower() for x in ("Area", "Risk"))
    area = re.sub(r"\s+", "-", area)
    if area and area != "none":
        if area in areas:
            out.append((f"area: {area}", "bfdadc"))
        else:
            wrong.append(f"{t['title']}: no area {area!r} in meta.json#scrum.areas ({', '.join(areas) or 'no list yet: write it first'})")
    if risk in RISKS:
        out.append((f"risk: {risk}", RISKS[risk]))
    elif risk:
        wrong.append(f"{t['title']}: risk {risk!r} is not low, medium or high")
    return out, wrong


def fill(repo, tasks, issue_map, areas, existing, dry_run):
    """The area and the risk on open issues that lack them. A label already there was somebody's decision: it stays."""
    done = 0
    for t in tasks:
        n = str(issue_map.get(task_key(t["line"]), "")).lstrip("#")
        want = judged(t, areas)[0]
        if not n or not want:
            continue
        try:
            issue = api("GET", f"repos/{repo}/issues/{n}")
            have = {x["name"].split(":")[0].strip().lower() for x in issue["labels"]}
            add = [(name, color) for name, color in want if name.split(":")[0] not in have]
            if issue["state"] != "open" or not add:
                continue
            if not dry_run:
                for name, color in add:
                    if name not in existing:
                        api("POST", f"repos/{repo}/labels", {"name": name, "color": color})
                        existing[name] = name
                api("POST", f"repos/{repo}/issues/{n}/labels", {"labels": [existing[name] for name, _ in add]})
        except Failed as e:
            print(f"FAILED at #{n}: {e}\nRun again to go on: what is done stays.")
            return 1
        done += 1
        print(f"#{n} {t['title']}: " + ", ".join(name for name, _ in add))
    print(f"{done} issue(s) " + ("to label" if dry_run else "labelled"))
    return 0


class Failed(Exception):
    """GitHub said no: its own words."""


def api(method, path, body=None):
    """REST only: cloud sessions refuse `gh issue` and `gh label`, which speak GraphQL."""
    cmd = ["gh", "api", "-X", method, path] + (["--input", "-"] if body is not None else [])
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    if r.returncode:
        raise Failed(r.stderr.strip() or r.stdout.strip())
    return json.loads(r.stdout) if r.stdout.strip() else None


def pages(path):
    """Every page: `--paginate` can stop after the first one without saying it."""
    out, page = [], 1
    while True:
        got = api("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        out += got
        if len(got) < 100:
            return out
        page += 1


def _record(meta_path: Path, mapping: dict, repo: str) -> None:
    """The issue, and — when not yet recorded — that the project is on GitHub, in this repo."""
    with meta_io.locked(meta_path.parent):
        meta = record_issues(meta_io.read_meta(meta_path), mapping, meta_path.parent.parent)
        t = meta["tracker"]
        t.setdefault("provider", "github")
        t.setdefault("project", {}).setdefault("repo", repo)
        meta_io.write_json(meta_path, meta)


def named(pairs, headings, english):
    """What was recorded and what `--epic "Heading=name"` adds. A name is ASCII, and its heading is in tasks.md."""
    out, known = dict(english), {epic_name(h).lower(): epic_name(h) for h in headings}
    for p in pairs:
        heading, eq, name = (x.strip() for x in p.rpartition("="))
        if not eq or not re.fullmatch(r"[a-z0-9][a-z0-9 -]*", name.lower()) or len(name) > 30:
            raise ValueError(f'--epic {p!r}: write "Heading=name", the name one to three English words')
        if epic_name(heading).lower() not in known:
            raise ValueError(f"--epic {p!r}: no such epic in tasks.md. There are: {', '.join(known.values())}")
        out[known[epic_name(heading).lower()]] = name.lower()
    return out


STEPS = Path(__file__).resolve().parents[2] / "dev-flow" / "scripts" / "steps.py"


def too_early(root: Path) -> str | None:
    """dev-flow's steps.py, in a process of its own: it has a meta_io.py too. None when it is not installed beside this skill."""
    if not STEPS.is_file():
        return None
    r = subprocess.run([sys.executable, str(STEPS), "ready", str(root), "--for", "sprints"], capture_output=True, text=True, encoding="utf-8")
    return (r.stdout.strip() or r.stderr.strip()) if r.returncode else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--milestone", help="the sprint's milestone, named by its goal; created when missing")
    ap.add_argument("--footer", default="", help="one line appended to every issue (e.g. a link to the design)")
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between creations (GitHub content limits)")
    ap.add_argument("--new", action="append", default=[], metavar="TASK_KEY",
                    help="this task is new work, not an old one renamed: create it")
    ap.add_argument("--epic", action="append", default=[], metavar="HEADING=NAME",
                    help="the English name of an epic's label; recorded, so it is said once. Repeatable")
    ap.add_argument("--rename-labels", action="store_true",
                    help="only rename the labels older versions made (area: <epic>, tipo: …); no issue is created")
    ap.add_argument("--fill-labels", action="store_true",
                    help="only put the missing area and risk on the open issues that exist; no issue is created")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    meta_path = a.root / ".workflow" / "meta.json"
    tasks_path = a.root / ".workflow" / "tasks.md"
    meta = meta_io.load_or_exit(meta_path)
    why = legacy_shape(meta, a.root)
    if why:
        # an older map (make_issues.py's file, a title-keyed or `linear` block) must be read first, or every issue
        # already on GitHub would be created again; --dry-run migrates in memory only
        print(f"meta.json has {why} — migrating it first (nothing is dropped)")
        if a.dry_run:
            meta, notes = migrate(meta, a.root)
        else:
            with meta_io.locked(meta_path.parent):
                meta, notes = migrate(meta_io.read_meta(meta_path), a.root)
                meta_io.write_json(meta_path, meta)
        for n in notes:
            print(f"  · {n}")
    t = meta.get("tracker") or {}
    if t.get("provider") not in (None, "github"):
        print(f"refused: this project's tracker is {t['provider']} (meta.json#tracker.provider), not GitHub", file=sys.stderr)
        return 2
    repo = (t.get("project") or {}).get("repo")
    if repo and repo.lower() != a.repo.lower():
        print(f"refused: meta.json#tracker.project.repo is {repo}, not {a.repo}", file=sys.stderr)
        return 2
    issue_map = t.get("issue_map") or {}
    if not (a.dry_run or a.rename_labels or a.fill_labels) and (left := too_early(a.root)):
        print(f"refused: the sprints come after the design and the wireframes, which can still add tasks.\n{left}", file=sys.stderr)
        return 2
    every, unread = parse_all(tasks_path.read_text(encoding="utf-8"))
    headings = list(dict.fromkeys(x["epic"] for x in every))
    try:
        english = named(a.epic, headings, (meta.get("scrum") or {}).get("epic_labels") or {})
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    tasks = [t for t in every if not t["done"]]
    todo = [t for t in tasks if task_key(t["line"]) not in issue_map]
    areas = list((meta.get("scrum") or {}).get("areas") or {})
    wrong = unread + [w for x in (tasks if a.fill_labels else todo) for w in judged(x, areas)[1]]
    if wrong and not a.rename_labels:
        print("refused, fix tasks.md first:\n  " + "\n  ".join(wrong), file=sys.stderr)
        return 2
    # an issue whose task line is gone and a new line that looks like it: one task renamed, not a second issue
    seen = tasks_file.changes(a.root, t)
    renamed = {x["to"]: x for x in seen["renamed"] + seen["maybe"] if x["to"] not in a.new}
    held = [x for x in todo if task_key(x["line"]) in renamed]
    todo = [x for x in todo if x not in held]
    for x in held:
        r = renamed[task_key(x["line"])]
        print(f"⚠ not created: {x['title']!r} looks like {r['issue']} renamed. The same task: changed.py <root> link "
              f"{r['issue'].lstrip('#')} {r['to']}. New work: run again with --new {r['to']}")

    try:
        existing = {x["name"].lower(): x["name"] for x in pages(f"repos/{a.repo}/labels")}
    except Failed as e:
        print("could not list labels:", e)
        return 1

    if a.fill_labels:
        return fill(a.repo, tasks, issue_map, areas, existing, a.dry_run)

    old = old_labels(existing, headings, english)
    if old and not a.rename_labels:
        print("⚠ " + ", ".join(old) + ": labels an older version of this script made. `area:` now means a part of the "
              "app. Run again with --rename-labels first: the issues keep them", file=sys.stderr)
        if not a.dry_run:
            return 2
    labelled = {x["epic"] for x in todo}
    if a.rename_labels:
        labelled = {h for h in headings if epic_label(headings, h, english)[0] in old.values()}
    ask = unnamed([h for h in headings if h in labelled], existing, english)
    if ask:
        print("⚠ label names are English in every project. Say the name of each of these epics, the same word when it is "
              "English already: " + " ".join(f'--epic "{n}=…"' for n in ask), file=sys.stderr)
        if not a.dry_run:
            return 2
    if a.epic and not a.dry_run:
        with meta_io.locked(meta_path.parent):
            meta = meta_io.read_meta(meta_path)
            meta.setdefault("scrum", {})["epic_labels"] = english
            meta_io.write_json(meta_path, meta)
    if a.rename_labels:
        done = [rename(a.repo, o, n, existing, set(issue_map.values()), a.dry_run) for o, n in old.items()]
        print(f"{sum(done)} of {len(old)} label(s) " + ("to rename" if a.dry_run else "renamed"))
        return 0 if all(done) else 1

    def label(name: str, color: str, wanted: dict) -> str:
        """The repo's own spelling when it has the label; otherwise the name, queued for creation."""
        if name.lower() in existing:
            return existing[name.lower()]
        wanted[name] = color
        return name

    wanted: dict = {}
    plans = []
    defaulted, unjudged = [], []
    for t in todo:
        names = [label(*epic_label(headings, t["epic"], english), wanted), label(*type_of(t), wanted)]
        pts = points(_hint(t, "Estimated") or "")
        if pts:
            names.append(label(f"estimate: {pts}", "c5def5", wanted))
        if not _hint(t, "Priority"):
            defaulted.append(t["title"])
        prio = (_hint(t, "Priority") or "P2").split()[0].upper()
        names.append(label(f"priority: {prio if re.fullmatch(r'P[0-3]', prio) else 'P2'}", "d93f0b", wanted))
        extra = judged(t, areas)[0]
        names += [label(name, color, wanted) for name, color in extra]
        if not any(name.startswith("risk") for name, _ in extra):
            unjudged.append(t["title"])
        plans.append((t, names))

    milestone = None
    if a.milestone:
        try:
            found = next((x for x in pages(f"repos/{a.repo}/milestones?state=all") if x["title"] == a.milestone), {})
        except Failed as e:
            print("could not list milestones:", e)
            return 1
        milestone = found.get("number")
        if found.get("state") == "closed":
            print(f"refused: {a.milestone!r} is a closed sprint. Reopen it, or name the next one", file=sys.stderr)
            return 2
    milestone_missing = bool(a.milestone) and milestone is None

    print(f"{len(tasks)} open tasks, {len(issue_map)} already on GitHub, {len(todo)} to create; "
          f"{len(wanted)} label(s) to create" + (f"; milestone {a.milestone!r} to create" if milestone_missing else ""))
    if defaulted:
        print(f"⚠ {len(defaulted)} task(s) have no `Priority:` hint and get priority: P2 — set the bands (P1–P3) "
              "in tasks.md or on the issues: " + ", ".join(defaulted[:10]) + (" …" if len(defaulted) > 10 else ""))
    if unjudged:
        print(f"⚠ {len(unjudged)} task(s) have no `Risk:` hint and get no risk label: judge them (scrum-model.md §Risk), then "
              "--fill-labels: " + ", ".join(unjudged[:10]) + (" …" if len(unjudged) > 10 else ""))
    unmatched = (meta.get("tracker") or {}).get("unmatched") or {}
    if unmatched:
        print(f"⚠ {len(unmatched)} issue(s) whose title is no longer in tasks.md (tracker.unmatched) — an edited title "
              "would be created again: link each with meta_tracker.py record-issues first: "
              + ", ".join(f"{k} → {v}" for k, v in list(unmatched.items())[:10]))
    if a.dry_run:
        for t, names in plans:
            print(f"  + {t['title']}  [{', '.join(names)}]")
        return 0

    for name, color in wanted.items():
        try:
            api("POST", f"repos/{a.repo}/labels", {"name": name, "color": color})
        except Failed as e:
            print("label failed:", name, e)
            return 1
    if milestone_missing:
        try:
            milestone = api("POST", f"repos/{a.repo}/milestones", {"title": a.milestone})["number"]
        except Failed as e:
            print("milestone failed:", a.milestone, e)
            return 1

    for i, (t, names) in enumerate(plans, 1):
        issue = {"title": t["title"], "body": body_of(t, tasks_path.name, a.footer), "labels": names}
        if milestone is not None:
            issue["milestone"] = milestone
        try:
            number = api("POST", f"repos/{a.repo}/issues", issue)["number"]
        except Failed as e:
            print(f"FAILED at {i}/{len(plans)}: {t['title']}\n{e}\n"
                  "Everything created so far is recorded: run again to resume.")
            return 1
        _record(meta_path, {task_key(t["line"]): f"#{number}"}, a.repo)
        print(f"{i}/{len(plans)} #{number} {t['title']}", flush=True)
        if a.pause:
            time.sleep(a.pause)
    print(f"done: {len(issue_map) + len(plans)} issues recorded in meta.json#tracker.issue_map")
    return 0


if __name__ == "__main__":
    sys.exit(main())
