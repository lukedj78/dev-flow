#!/usr/bin/env python3
"""jobs.py — the automatic triage and the automatic fixes of a project: asked once, created on a yes, never forgotten.

    jobs.py status  [--root R]                           what is still to do (exit 1 when something is)
    jobs.py decide  --answer both|triage|no --user-said "…" [--where claude|github-actions|<name>]
                    [--at 02:07 --tz Europe/Rome] [--new-issues|--no-new-issues]
                                                         the user's answer; a new answer replaces the old one
    jobs.py decide  --answer later --until "after the ten-bug trial" --user-said "…"
    jobs.py show    --repo O/N                           each job, ready to create: name, prompt, schedule, access
    jobs.py workflow --job triage|fix --install "npm install -g <cli>" --run '<cli> -p "$PROMPT"' --secret NAME
                                                         the same job as a GitHub Actions workflow, for any agent with a CLI
    jobs.py created --job triage|fix --ref <link or id> --on schedule [--on new-issue]

The record is `.github/bug-jobs.json`. This script creates nothing: the agent does, whichever it is, with the scheduler
named in `where`. `show` and `workflow` refuse without the user's yes, because every run spends their plan. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triage as tr  # noqa: E402

Refused = tr.Refused
RECORD = ".github/bug-jobs.json"
JOBS = {"both": ("triage", "fix"), "triage": ("triage",), "no": (), "later": ()}
SOURCE = "https://github.com/lukedj78/dev-flow"
PROMPTS = {
    "triage": "Use the `bug-triage` skill on the queue of `{repo}`, unattended: put `BUG_TRIAGE_UNATTENDED=1` in front "
              "of every script it runs. If the queue is empty, say so and stop. Never push code. Finish with the report.",
    "fix": "Use the `bug-fix` skill on `{repo}`, unattended: put `BUG_TRIAGE_UNATTENDED=1` in front of every script it "
           "runs. If the agents' lane is empty and no issue is left `fix: in progress`, say so and stop. At most 5 bugs, worst first, on the branch names the "
           "skill gives (`fix/…`, `hotfix/…`). Merge only what `fix.py merge` accepts: the user's standing yes is "
           "`.github/bug-fix.json` on the base branch. Finish with the report and the pull requests that wait for me.",
}
FALLBACK = (" If the skill is not among yours, clone {source} outside the repository and follow its "
            "`{skill}/SKILL.md`.")


EVENTS = {"github": "issue opened",
          "jira": "a Jira Automation rule, work item created, that calls this job (references/schedulers.md)",
          "linear": "Linear's issue-created event, where the scheduler listens to it (references/schedulers.md)"}


def here() -> str | None:
    """The tool this runs in, when it says so. Claude Code sets CLAUDECODE in every shell it opens."""
    return "claude" if os.environ.get("CLAUDECODE") else None


def load(root: Path) -> dict:
    try:
        got = json.loads((root / RECORD).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise Refused(f"{RECORD} is not JSON ({e}): repair it, do not ask the user again") from e
    if not isinstance(got, dict) or got.get("answer") not in JOBS:
        raise Refused(f"{RECORD} has no valid `answer`: repair it, do not ask the user again")
    return got


def save(root: Path, record: dict) -> None:
    path = root / RECORD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def provider(root: Path) -> str:
    try:
        meta = json.loads((root / ".workflow" / "meta.json").read_text(encoding="utf-8"))
        return (meta.get("tracker") or {}).get("provider") or "github"
    except (OSError, ValueError, AttributeError):
        return "github"


def wanted(record: dict, job: str) -> set:
    return {"schedule"} | ({"new-issue"} if job == "triage" and record.get("new_issues") else set())


def todo(root: Path) -> str | None:
    """What is left, in one line. None when the user said no, or when every job they wanted is there."""
    r = load(root)
    if not r:
        return "never asked: automatic triage and fixes. Ask once, bug-triage/references/unattended.md"
    if r["answer"] == "later":
        return (f"automatic triage and fixes postponed by the user until: {r.get('until')}. When that is true, ask again "
                "(bug-triage/references/unattended.md)")
    left = []
    for job in JOBS[r["answer"]]:
        missing = wanted(r, job) - set((r.get("created") or {}).get(job, {}).get("on", []))
        if missing:
            left.append(f"{job} ({', '.join(sorted(missing))})")
    if not left:
        return None
    return (f"the user said yes, still to create on {r['where']}: {'; '.join(left)}. "
            "bug-triage/references/unattended.md §Create them")


def decide(root: Path, answer: str, words: str, where: str | None = None, at: str | None = None, tz: str | None = None,
           new_issues: bool = True, until: str | None = None) -> str:
    words = tr.said(words)
    if tr.EMAIL.search(words):
        raise Refused("the words hold an email address, and this file is committed: leave it out")
    record = {"answer": answer, "user_said": words,
              "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    if answer == "later":
        if not (until or "").strip():
            raise Refused("--until is missing: what has to happen before asking again")
        record["until"] = until.strip()
    if JOBS[answer]:
        where = where or here()
        if not where:
            raise Refused("--where is missing: the tool that will run the jobs, as the user was told")
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at or "") or not tz:
            raise Refused("--at HH:MM and --tz (Europe/Rome) are missing: the hour the user said yes to")
        old = load(root) if (root / RECORD).exists() else {}
        # what exists stays recorded, unless it runs somewhere else now or at another hour
        record["new_issues"] = new_issues
        same = all(old.get(k) == v for k, v in (("where", where), ("at", at), ("tz", tz)))
        record.update(where=where, at=at, tz=tz, created=old.get("created", {}) if same else {})
    save(root, record)
    return f"{RECORD} written: {answer}. {todo(root) or 'Nothing left to do'}"


def show(root: Path, repo: str) -> list:
    r = load(root)
    if not JOBS.get(r.get("answer", "no")):
        raise Refused("the user has not said yes to these jobs: ask first (references/unattended.md)")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise Refused("--repo is owner/name")
    hour, minute = map(int, r["at"].split(":"))
    tracker, out = provider(root), []
    for job in JOBS[r["answer"]]:
        skill = f"bug-{job}"
        h = (hour + 1) % 24 if job == "fix" else hour   # after the triage has filled its lane
        out.append({
            "job": job, "name": f"{skill} {repo}", "where": r["where"], "repository": repo,
            "schedule": f"every day at {h:02d}:{minute:02d}, {r['tz']}",
            "cron": f"CRON_TZ={r['tz']} {minute} {h} * * *",
            "also_on": EVENTS.get(tracker, "issue created") if "new-issue" in wanted(r, job) else None,
            "connectors": [] if tracker == "github" else [tracker],
            "prompt": PROMPTS[job].format(repo=repo) + FALLBACK.format(source=SOURCE, skill=skill),
            "created": (r.get("created") or {}).get(job)})
    return out


def workflow(root: Path, job: str, install: str, run: str, secret: str) -> str:
    """The job for an agent that has a command line and no scheduler of its own. Two things are held by GitHub here and
    not by the prompt: the triage's token cannot push, and an empty queue starts no agent."""
    r = load(root)
    if job not in JOBS.get(r.get("answer", "no"), ()):
        raise Refused(f"the user has not said yes to the {job} job")
    if "$PROMPT" not in run:
        raise Refused('--run must pass "$PROMPT" to the agent')
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", secret):
        raise Refused("--secret is the NAME of the repository secret, never its value")
    if "\n" in install + run:
        raise Refused("--install and --run are one line each")
    (spec,) = [x for x in show(root, "OWNER/REPO") if x["job"] == job]
    skill, flow = f"bug-{job}", "${{ runner.temp }}/dev-flow"
    prompt = PROMPTS[job].format(repo="${{ github.repository }}") + f" The skill is in {flow}/{skill}/SKILL.md."
    fixes = job == "fix"
    # a pull request opened with GITHUB_TOKEN starts no CI, so the gate would wait for checks that never run
    token = "${{ secrets.BUG_FIX_TOKEN }}" if fixes else "${{ github.token }}"
    lines = [f"name: {skill}", "on:", "  schedule:", f"    - cron: '{' '.join(spec['cron'].split()[1:])}'",
             f"      timezone: {json.dumps(r['tz'])}", "  workflow_dispatch:"]
    if "new-issue" in wanted(r, job) and provider(root) == "github":
        lines += ["  issues:", "    types: [opened]"]
    lines += ["permissions:", "  contents: read"] + ([] if fixes else ["  issues: write"])
    lines += ["concurrency:", f"  group: {skill}", "jobs:", f"  {job}:", "    runs-on: ubuntu-latest",
              f"    timeout-minutes: {180 if fixes else 60}", "    env:", f"      GH_TOKEN: {token}",
              "      BUG_TRIAGE_UNATTENDED: '1'", "    steps:", "      - uses: actions/checkout@v6", "        with:"]
    lines += ["          fetch-depth: 0", f"          token: {token}"] if fixes else ["          persist-credentials: false"]
    lines += [f'      - run: git clone --depth 1 {SOURCE} "$RUNNER_TEMP/dev-flow"']
    guard = provider(root) == "github"
    if guard:
        ask = f'python3 "$RUNNER_TEMP/dev-flow/bug-triage/scripts/triage.py" {{}} --repo "$GITHUB_REPOSITORY"'
        lines += ["      - id: work", "        run: |"]
        if fixes:
            lines += ["          todo=$(" + ask.format("ready") + ")",
                      '          left=$(gh api "repos/$GITHUB_REPOSITORY/issues?state=open&labels=fix:%20in%20progress"'
                      " --jq '.[].number')"]
        else:
            lines += ["          " + ask.format("tidy"), "          todo=$(" + ask.format("queue") + ")", "          left="]
        lines += ['          if [ -n "$todo$left" ]; then echo "any=yes" >> "$GITHUB_OUTPUT"; fi']
    when = ["        if: steps.work.outputs.any == 'yes'"] if guard else []
    lines += [f"      - run: {json.dumps(install)}", *when, f"      - run: {json.dumps(run)}", *when, "        env:",
              f"          {secret}: ${{{{ secrets.{secret} }}}}", f"          PROMPT: {json.dumps(prompt)}"]
    return "\n".join(lines)


def created(root: Path, job: str, ref: str, on: list) -> str:
    r = load(root)
    if job not in JOBS.get(r.get("answer", "no"), ()):
        raise Refused(f"the user has not said yes to the {job} job")
    if not ref.strip():
        raise Refused("--ref is the link or the id of the job, so that anyone can find it and switch it off")
    r.setdefault("created", {})[job] = {"ref": ref.strip(), "on": sorted(set(on))}
    save(root, r)
    return todo(root) or "every job the user wanted is there"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    d = sub.add_parser("decide")
    d.add_argument("--answer", required=True, choices=list(JOBS))
    d.add_argument("--user-said", required=True)
    d.add_argument("--where", help="claude, github-actions, or the name of another scheduler")
    d.add_argument("--at", metavar="HH:MM")
    d.add_argument("--tz")
    d.add_argument("--new-issues", action=argparse.BooleanOptionalAction, default=True,
                   help="start the triage at every new issue too, whatever the tracker (the default)")
    d.add_argument("--until", help="with --answer later: what has to happen first")
    sub.add_parser("show").add_argument("--repo", required=True)
    w = sub.add_parser("workflow")
    w.add_argument("--job", required=True, choices=("triage", "fix"))
    w.add_argument("--install", required=True, help="the command that installs the agent")
    w.add_argument("--run", required=True, help='the command that runs it without a person, with "$PROMPT" in it')
    w.add_argument("--secret", required=True, help="the name of the variable and of the secret that signs it in")
    c = sub.add_parser("created")
    c.add_argument("--job", required=True, choices=("triage", "fix"))
    c.add_argument("--ref", required=True)
    c.add_argument("--on", action="append", required=True, choices=("schedule", "new-issue"))
    for p in sub.choices.values():
        p.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            left = todo(a.root)
            tool = f"\nthis is {here()}: propose it as the place where they run" if left and here() else ""
            print((left or "nothing to do") + tool)
            return 1 if left else 0
        if a.cmd == "decide":
            print(decide(a.root, a.answer, a.user_said, a.where, a.at, a.tz, a.new_issues, a.until))
        elif a.cmd == "workflow":
            print(workflow(a.root, a.job, a.install, a.run, a.secret))
        elif a.cmd == "show":
            print(json.dumps(show(a.root, a.repo), ensure_ascii=False, indent=1))
        else:
            print(created(a.root, a.job, a.ref, a.on))
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
