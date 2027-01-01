#!/usr/bin/env python3
"""flow.py — keep the board in step with the work: what state each issue should be in, read from the pull requests.

    flow.py <root> start 12 [--past-stage 66]     GitHub: work begins on #12; past a stage only when the user, told of it, still wants it
    flow.py <root> check [--apply]                compare every issue a pull request names with its state
    flow.py <root> close-sprint 3 [--to 4]        GitHub: carry over what is open, then close milestone 3
    flow.py <root> cancel-sprint 4 --reason "…" --user-said "…"   GitHub: its goal is no longer wanted; its issues go back to the backlog
    flow.py <root> block 12 --waits-for "#15"     GitHub: the label, and the reason in the form `check` can read again
    flow.py <root> say 12 --pr 40 --missing "…" [--decision "…"]   GitHub: where it stands, in one comment that is rewritten each time
    flow.py <root> install                        write the rules into the project's AGENTS.md

`check` works for every tracker, because the work is always on GitHub. A pull request names its issue with
`Closes #12` (GitHub), or with the key in the branch, the title or after a closing word (`LUC-12`, `SHOP-12`).
Open means in review, draft in progress, merged done (in testing first, where the project has a tester), closed unmerged back to todo. `Refs` / `Part of` marks a part:
its merge does not finish the issue; from a `docs/` branch, or when it changes only documents (`docs/`, `.workflow/`), it says nothing of the state, as the
requirements come before the work. On GitHub `--apply` makes the moves; on Linear and Jira the list is printed and
the agent makes them with the tracker's tools (references/flow.md). An issue somebody reopened is reported, never
closed again. On GitHub `check` also takes the label off a blocked issue once everything it waits for is closed as
done, and names in `status_to_write` the issues whose comment is older than the last push. A sprint planned ahead begins only after its
planning (references/planning.md), and never past a stage the user has not said yes to (`stage_waits`). It says in `needs_an_agent` whether anything is left that a script cannot do, and in `an_agent_is_for` what. Pull requests of outsiders count only once merged. Needs `gh` logged in. Stdlib only.
Exit 0 done, 1 GitHub refused, 2 missing input, 3 the step is refused and the message says why.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta_io  # noqa: E402
import tasks_file  # noqa: E402

LABELS = {"in_progress": ("status: in progress", "fbca04"), "in_review": ("status: in review", "1d76db"),
          "in_testing": ("status: in testing", "5319e7")}   # merged, and the tester has not tried it yet: triage.py knows the name too
DECIDE = ("needs decision", "d93f0b")   # next to the state, like `blocked`: a person has to choose, whoever that is
STATUS = re.compile(r"\A<!-- dev-flow:status (\{.*?\}) -->")   # triage.py knows it too, so that nobody takes it for an answer
WORDS = {"en": {"todo": "To do", "in_progress": "In progress", "in_review": "In review", "in_testing": "Merged, in testing", "done": "Done", "tester": "the tester's trial on the running app",
                "missing": "Missing", "decide": "To decide", "nothing": "No decision is needed."},
         "it": {"todo": "Da fare", "in_progress": "In corso", "in_review": "In revisione", "in_testing": "Unita, in prova", "done": "Chiusa", "tester": "la prova del tester sull'app",
                "missing": "Manca", "decide": "Da decidere", "nothing": "Non serve nessuna decisione."}}
BUG_LOCK = "fix: in progress"   # bug-fix's own claim: it already says in progress
CLOSING = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
PARTIAL = r"(?:refs?|references|part of|contributes to|towards?)"
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
WORK_BASES = {"main", "master", "develop"}
WAITS = re.compile(r"^[^\w\n]*(?:waits for|aspetta)[\s*_]*:[\s*_]*(.+)$", re.I | re.M)
DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
PLAN_LABEL, PLAN_AHEAD = "sprint plan", 2   # the proposal is written two days before the last one
PLAN_RULE = ".github/next-sprint.json"
PLAN_MARK = re.compile(r"\A<!-- sprint-plan (\{.*?\}) -->")
STAGE_LABEL = "stage"   # an issue: after this sprint the work goes on only with the user's yes (references/planning.md §Stages)
STAGE_MARK = re.compile(r"\A<!-- dev-flow:stage (\{.*?\}) -->")
CANCELLED = "<!-- dev-flow:cancelled -->"   # in the description of a milestone whose goal was dropped: sprint_history leaves it out
SPRINT = re.compile(r"sprint\b", re.I)   # a dated milestone can stand for something else, a launch for one
TRIED = re.compile(r"\A<!-- bug-triage (\{.*?\}) -->")   # what the tester saw: qa-testing/scripts/rounds.py
BY_ITSELF = timedelta(minutes=5)   # an issue closed this soon after the merge was closed by GitHub, not by a person
PAPERS = ("docs/", ".workflow/")   # requirements, screens, plan: what is written before the work
PR_PAGES = 3   # the 300 pull requests updated last
BLOCK = re.compile(r"<!-- BEGIN:scrum-flow -->.*?<!-- END:scrum-flow -->\n?", re.S)


class Refused(Exception):
    """A rule said no; the message carries the way through."""


def gh_api(method: str, path: str, body: dict | None = None):
    cmd = ["gh", "api", "-X", method, path] + (["--input", "-"] if body is not None else [])
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {method} {path}: {r.stderr.strip() or r.stdout.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def statuses(get, repo: str, number: int, sha: str) -> list[dict]:
    """The commit statuses, which older services write beside the checks. An agent's cloud session on a private repository may not read them: there GitHub's
    own verdict on the pull request counts, which includes them, and what was not read is said. Anything but a clean one is a no: a check that GitHub
    never started makes it say `unstable`, and a red status looks the same."""
    try:
        return get(f"repos/{repo}/commits/{sha}/status?per_page=100")["statuses"]
    except RuntimeError as e:
        if "not accessible by integration" not in str(e):
            raise
    pr = get(f"repos/{repo}/pulls/{number}")
    state = pr.get("mergeable_state") or "unknown"
    if pr["head"]["sha"] == sha and (pr.get("draft") or state in ("clean", "has_hooks")):   # nobody merges a draft: it is asked again when it is ready
        print(f"NOT READ: the commit statuses of {sha[:7]}, this access may not (HTTP 403). GitHub's own verdict on #{number}, which counts them: "
              f"{'a draft, not judged yet' if pr.get('draft') else state}.", file=sys.stderr)
        return []
    return [{"context": f"what this access may not read (commit statuses, HTTP 403; GitHub calls #{number} {state!r}, not clean: look at its page)", "state": "pending"}]


def ours(comment: dict) -> bool:
    """Written by someone who works on the project, or by its own workflow: on a public repository anyone comments."""
    return comment.get("author_association") in TRUSTED \
        or (comment.get("user") or {}).get("login") == "github-actions[bot]"


def named(pr: dict, provider: str, prefixes: set[str]) -> dict[str, bool]:
    """The issues a pull request names → whether its merge finishes them."""
    title, body, branch = pr.get("title") or "", pr.get("body") or "", pr["head"]["ref"]
    body = re.sub(r"<!--.*?-->|```.*?```|`[^`\n]*`", " ", body, flags=re.S)   # a template's comments, quoted code
    if provider == "github":
        ref = r"#(\d+)\b"
        inferred = re.findall(r"^[\w.-]+/(\d+)(?:-|$)", branch)
    else:
        if not prefixes:
            return {}
        ref = r"\b((?:%s)-\d+)\b" % "|".join(sorted(map(re.escape, prefixes)))
        inferred = re.findall(ref, branch + "\n" + title, re.I)

    def after(words: str) -> list[str]:
        out: list[str] = []
        for m in re.finditer(rf"\b{words}:?\s+((?:{ref}(?:\s*,\s*|\s+and\s+)?)+)", f"{title}\n{body}", re.I):
            out += re.findall(ref, m.group(1), re.I)
        return out

    found = {k.upper(): True for k in [*inferred, *after(CLOSING)]}
    found.update({k.upper(): False for k in after(PARTIAL)})
    return found


def expected(prs: list[dict], provider: str, prefixes: set[str], bases: set[str], skip: frozenset | set = frozenset()) -> dict[str, dict]:
    """Each issue's state as its pull requests tell it: an open one wins over a merged one, that over a closed one.
    `skip`: the parts that change only documents, which tell nothing (`told_by_the_work`)."""
    rank = {"todo": 0, "in_progress": 1, "done": 2, "draft": 3, "in_review": 4}
    out: dict[str, dict] = {}
    for pr in prs:
        merged = bool(pr.get("merged_at"))
        if not merged and pr.get("author_association") not in TRUSTED:
            continue
        for key, finishes in named(pr, provider, prefixes).items():
            if not finishes and (pr["head"]["ref"].startswith("docs/") or pr["number"] in skip):
                continue   # the requirements and the screens of work that nobody has begun
            if pr["state"] == "open":
                state = "draft" if pr.get("draft") else "in_review"
            elif not merged:
                state = "todo"
            elif pr["base"]["ref"] in bases or pr["base"]["ref"].startswith("release/"):
                state = "done" if finishes else "in_progress"
            else:
                state = "in_progress"   # merged into another piece of work, not yet where the work goes
            # of two merged ones the last merge counts, and not the one somebody commented on last
            # a release only carries what was merged before: it says something of an issue no other one names
            order = (rank[state], not pr["head"]["ref"].startswith("release/"), pr.get("merged_at") or "")
            if key not in out or order > out[key]["order"]:
                out[key] = {"order": order, "state": state, "pr": pr["number"], "base": pr["base"]["ref"], "head": pr["head"]["ref"], "merged_at": pr.get("merged_at"), "part": not finishes}
    for e in out.values():
        del e["order"]
        e["state"] = "in_progress" if e["state"] == "draft" else e["state"]
    return out


def told_by_the_work(board: Board, prs: list[dict], provider: str, prefixes: set[str], bases: set[str]) -> dict[str, dict]:
    """`expected`, without the parts that change only documents. A cloud session works on a branch of its own name (`claude/…`), so `docs/` in the
    branch is not enough to know them. Only the part that would decide is read, not each one: every answer is a call to GitHub."""
    read: dict[int, bool] = {}
    while True:
        want = expected(prs, provider, prefixes, bases, {n for n, papers in read.items() if papers})
        new = {e["pr"] for e in want.values() if e["part"]} - set(read)
        if not new:
            break
        for n in new:
            names = [x for f in board.pages(f"/pulls/{n}/files") for x in (f["filename"], f.get("previous_filename")) if x]
            read[n] = bool(names) and all(x.startswith(PAPERS) for x in names)
    for e in want.values():
        del e["part"]
    return want


class Board:
    tester = False   # does an independent tester try what is merged? `has_tester`
    bug_label, weeks = "bug", 2   # the project's own, from meta.json: `of_project`

    def __init__(self, repo: str, api=gh_api) -> None:
        self.repo, self.api = repo, api

    def of_project(self, meta: dict) -> Board:
        scrum = meta.get("scrum") or {}
        self.bug_label, self.weeks = str(scrum.get("bug_label") or "bug").lower(), int(scrum.get("cadence_weeks") or 2)
        return self

    def call(self, method: str, path: str, body: dict | None = None):
        return self.api(method, f"repos/{self.repo}{path}", body)

    def pages(self, path: str, limit: int = 50) -> list:
        out: list = []
        for page in range(1, limit + 1):
            got = self.call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            out += got
            if len(got) < 100:
                break
        return out

    def state(self, issue: dict) -> str:
        if issue["state"] == "closed":
            return "done"
        names = {x["name"].lower() for x in issue["labels"]}
        if LABELS["in_testing"][0] in names:
            return "in_testing"
        if LABELS["in_review"][0] in names:
            return "in_review"
        return "in_progress" if names & {LABELS["in_progress"][0], BUG_LOCK} else "todo"

    def move(self, issue: dict, state: str) -> None:
        n = issue["number"]
        want = LABELS.get(state, (None,))[0]
        if want:
            if want not in {x["name"].lower() for x in self.pages("/labels")}:
                self.call("POST", "/labels", {"name": want, "color": LABELS[state][1]})
            self.call("POST", f"/issues/{n}/labels", {"labels": [want]})
        for x in issue["labels"]:
            if x["name"].lower() in {l for l, _ in LABELS.values()} - {want} | ({BUG_LOCK} if state == "in_testing" else set()):
                self.call("DELETE", f"/issues/{n}/labels/{x['name'].replace(' ', '%20')}")
        if state == "done" and issue["state"] == "open":
            self.call("PATCH", f"/issues/{n}", {"state": "closed", "state_reason": "completed"})
        elif state == "in_testing" and issue["state"] == "closed":
            self.call("PATCH", f"/issues/{n}", {"state": "open", "state_reason": "reopened"})


def has_tester(root: Path) -> bool:
    """`qa-testing` installed next to this skill, and a test book in the project. Without both nobody would ever close what waits for a trial."""
    return (Path(__file__).resolve().parents[2] / "qa-testing" / "SKILL.md").is_file() and (root / "docs" / "test-book").is_dir()


def in_testing(issue: dict) -> bool:
    """Merged, so what comes after it can begin."""
    return issue["state"] == "open" and LABELS["in_testing"][0] in {x["name"].lower() for x in issue.get("labels") or []}


def moment(stamp: str) -> datetime:
    at = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def last_try(board: Board, number: int) -> tuple[datetime, bool] | None:
    """(when, did it work) of the tester's last trial."""
    for c in reversed(board.pages(f"/issues/{number}/comments")):
        m = TRIED.match(c.get("body") or "")
        if m and (can_write(board, c) or (c.get("user") or {}).get("type") == "Bot"):   # the tester may work as an app, as triage.py allows
            try:
                kind = json.loads(m.group(1)).get("kind")
            except ValueError:
                continue
            if kind in ("tried", "reopened"):
                return moment(c["created_at"]), kind == "tried"
    return None


def after_merge(board: Board, issue: dict, e: dict, default: str) -> str:
    """Where merged work goes: `in_testing`, `done`, `back` (the tester sent it back after this merge), or `look`."""
    if board.tester and in_testing(issue):
        return "in_testing"
    # a hotfix and a release were tried before they went out
    if not board.tester or e["base"] in ("main", "master") and (default == "develop" or e["head"].startswith(("hotfix/", "release/"))):
        return "look" if issue["state"] == "open" and issue.get("state_reason") == "reopened" else "done"
    merged = moment(e["merged_at"])
    if issue["state"] == "closed":
        # GitHub closes it with the merge and leaves the label. Closed later, or with no label, somebody was done with it
        left = {x["name"].lower() for x in issue["labels"]} & {BUG_LOCK, *(l for l, _ in LABELS.values())}
        if not left or issue.get("state_reason") in ("not_planned", "duplicate") or not issue.get("closed_at") \
                or not -timedelta(minutes=1) < moment(issue["closed_at"]) - merged < BY_ITSELF:
            return "done"
        try:
            if moment(board.call("GET", "/releases/latest")["published_at"]) > merged:
                return "done"   # it is out: it was tried with its release
        except RuntimeError as err:
            if "404" not in str(err):
                raise
    tried = last_try(board, issue["number"])
    if tried and tried[0] > merged:
        if tried[1] and issue["state"] == "open" and issue.get("state_reason") == "reopened":
            return "look"   # it worked for the tester and not for who reopened it: theirs to say
        return "done" if tried[1] else "back"
    if not tried and issue["state"] == "open" and issue.get("state_reason") == "reopened":
        return "look"
    return "in_testing"


def start(board: Board, number: int, told: int | None = None) -> str:
    issue = board.call("GET", f"/issues/{number}")
    if issue.get("pull_request"):
        raise Refused(f"#{number} is a pull request, not an issue")
    now = board.state(issue)
    if now != "todo":
        who = ", ".join(a["login"] for a in issue.get("assignees") or []) or "nobody is assigned"
        raise Refused(f"#{number} is already {now.replace('_', ' ')} ({who}): take another, or continue its branch")
    if why := past_stage(board, issue, told):
        raise Refused(f"#{number} is {why}")
    board.move(issue, "in_progress")
    return f"#{number} in progress"


def lang(meta: dict) -> str:
    """The language the issues are written in: the project's first one."""
    locales = (meta.get("stack") or {}).get("locales") or ["en"]
    return "it" if str(locales[0] if isinstance(locales, list) else locales).lower().startswith("it") else "en"


def status_of(board: Board, number: int) -> tuple[dict, dict] | None:
    """(the comment that says where the issue stands, what it records)."""
    for c in reversed(board.pages(f"/issues/{number}/comments")):
        m = STATUS.match(c.get("body") or "")
        if m and (can_write(board, c) or (c.get("user") or {}).get("type") == "Bot"):   # an agent that works as an app finds its own again
            try:
                return c, json.loads(m.group(1))
            except ValueError:
                continue
    return None


def write_status(board: Board, issue: dict, state: str, words: str, missing: str = "", decision: str = "", pr: int | None = None,
                 only_if_there: bool = False) -> None:
    """The one comment, written or rewritten, and the label that goes with it."""
    n, w, found = issue["number"], WORDS[words], status_of(board, issue["number"])
    missing, decision = " ".join(missing.split()), " ".join(decision.split())
    if found or not only_if_there:
        pr = pr or (found[1].get("pr") if found else None)
        head = board.call("GET", f"/pulls/{pr}")["head"].get("sha") if pr else None
        data = json.dumps({"pr": pr, "sha": head}, sort_keys=True)
        lines = [f"**{w[state]}**" + (f" · #{pr}" if pr else "")]
        if missing:
            lines.append(f"**{w['missing']}:** {missing}")
        if decision:
            lines.append(f"**{w['decide']}:** {decision}")
        elif state != "done":
            lines.append(w["nothing"])
        body = f"<!-- dev-flow:status {data} -->\n" + "\n\n".join(lines)
        if not found:
            board.call("POST", f"/issues/{n}/comments", {"body": body})
        elif found[0]["body"] != body:
            board.call("PATCH", f"/issues/comments/{found[0]['id']}", {"body": body})
    has = DECIDE[0] in {x["name"].lower() for x in issue["labels"]}
    if decision and not has:   # the question first: a label with no question helps nobody
        if DECIDE[0] not in {x["name"].lower() for x in board.pages("/labels")}:
            board.call("POST", "/labels", {"name": DECIDE[0], "color": DECIDE[1]})
        board.call("POST", f"/issues/{n}/labels", {"labels": [DECIDE[0]]})
    elif has and not decision:
        board.call("DELETE", f"/issues/{n}/labels/{quote(DECIDE[0])}")


def say(board: Board, number: int, words: str, missing: str = "", decision: str = "", pr: int | None = None) -> str:
    issue = board.call("GET", f"/issues/{number}")
    if issue["state"] == "closed" or issue.get("pull_request"):
        raise Refused(f"#{number} is not an open issue")
    if not missing.strip() and not decision.strip():
        raise Refused("say what is missing, or what has to be decided")
    write_status(board, issue, board.state(issue), words, missing, decision, pr)
    return f"#{number}: " + ("waits for a decision" if decision.strip() else "no decision needed")


def due_sprints(board: Board, today: str) -> list[dict]:
    return [{"number": m["number"], "title": m["title"], "due": m["due_on"][:10], "open": m["open_issues"]}
            for m in board.pages("/milestones?state=open") if m.get("due_on") and m["due_on"][:10] < today]


def can_write(board: Board, said: dict) -> bool:
    """Is this issue or comment by somebody who can write to the repository, or by its own workflow? `ours` is not enough:
    a member of the organization, or somebody invited only to read, passes it and has no write access."""
    who = (said.get("user") or {}).get("login") or ""
    if not ours(said) or who == "github-actions[bot]":
        return ours(said)
    known = board.__dict__.setdefault("writers", {})
    if who not in known:
        try:
            known[who] = board.call("GET", f"/collaborators/{who}/permission")["permission"] in ("admin", "write")
        except RuntimeError as e:
            if "404" not in str(e):
                raise   # not known is not a no: the command stops and says so
            known[who] = False
    return known[who]


def text_at_default(board: Board, path: str) -> str | None:
    try:
        return base64.b64decode(board.call("GET", f"/contents/{path}")["content"]).decode("utf-8")
    except RuntimeError as e:
        if "404" in str(e):
            return None
        raise


def at_default(board: Board, path: str) -> dict:
    """A JSON file as it is on the default branch: a pull request cannot change the rule it is held to."""
    text = text_at_default(board, path)
    if text is None:
        return {}
    try:
        out = json.loads(text)
    except ValueError as e:
        raise Refused(f"{path} is not valid JSON: {e}") from e
    if not isinstance(out, dict):
        raise Refused(f"{path} is not an object")
    return out


def starts_alone(board: Board) -> bool:
    """Has the user said that bugs and decided features go into the next sprint without asking? `plan.py rule` writes it."""
    return at_default(board, PLAN_RULE).get("decided_work") == "starts"


def plans(board: Board) -> list[dict]:
    """The proposals of a sprint, open and closed, by somebody who can write to the repository: plan.py's issues, with the sprint each comes after."""
    out = []
    for i in board.pages(f"/issues?state=all&labels={PLAN_LABEL.replace(' ', '%20')}"):
        m = PLAN_MARK.match(i.get("body") or "")
        if m and not i.get("pull_request") and can_write(board, i):
            try:
                state = json.loads(m.group(1))
                out.append({"number": i["number"], "state": i["state"], "after": state.get("after"), "only_ideas": bool(state.get("only_ideas")),
                            "yes": bool(state.get("yes"))})
            except (ValueError, AttributeError):
                continue
    return out


def last_sprint(board: Board) -> dict | None:
    """The one that ends last. A proposal is for the sprint after it."""
    return max((m for m in board.pages("/milestones?state=all") if m.get("due_on")), key=lambda m: (m["due_on"], m["number"]), default=None)


def open_sprints(board: Board) -> list[dict]:
    """The open milestones with a last day, the running one first."""
    return sorted((m for m in board.pages("/milestones?state=open") if m.get("due_on")), key=lambda m: (m["due_on"], m["number"]))


def undated(board: Board) -> list[dict]:
    """The open sprints with no last day. The order of the sprints is that of their last days, so one without is not seen: the sprint after it
    would be taken for the next one, and new ones made in its place. `plan.py dates` puts them back; until then nothing is planned or begun."""
    return [m for m in board.pages("/milestones?state=open") if not m.get("due_on") and SPRINT.match(m["title"])]


def ahead(board: Board) -> tuple[dict | None, dict | None, dict | None]:
    """(the running sprint, the next one already planned, the sprint after that): what a planning works on. The next is the first open
    milestone after the running one that holds work; the one after it takes what does not fit, and is a sprint by its name."""
    dated = open_sprints(board)
    if not dated:
        return None, None, None
    after = next((m for m in dated[1:] if m["open_issues"]), None)
    later = next((m for m in dated[dated.index(after) + 1:] if SPRINT.match(m["title"])), None) if after else None
    return dated[0], after, later


def stages(board: Board) -> list[dict]:
    """The stages, open and closed, by somebody who can write to the repository: the sprint each comes after, and whether the user said yes."""
    out = []
    for i in board.pages(f"/issues?state=all&labels={STAGE_LABEL}"):
        m = STAGE_MARK.match(i.get("body") or "")
        if m and not i.get("pull_request") and can_write(board, i):
            try:
                state = json.loads(m.group(1))
                out.append({"number": i["number"], "state": i["state"], "after": int(state["after"]), "answer": state.get("answer"), "title": i["title"]})
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
    return out


def stage_before(board: Board, sprint: int | None, or_after_it: bool = False) -> dict | None:
    """The first stage that comes before this sprint and has no yes: its work waits, whether the milestones before it are open or were closed by
    hand. A no holds too, until the user decides what follows. The sprints are in the order of their last days; one with none, or no longer there, goes by its number."""
    waits = [s for s in stages(board) if s["answer"] != "yes"] if sprint is not None else []
    if not waits:
        return None
    known = {m["number"]: m for m in board.pages("/milestones?state=all")}

    def comes_before(a: int, b: int) -> bool:
        x, y = known.get(a, {}), known.get(b, {})
        if x.get("due_on") and y.get("due_on"):
            return (x["due_on"], a) < (y["due_on"], b)
        n = [re.match(r"sprint\s+(\d+)", m.get("title") or "", re.I) for m in (x, y)]
        return int(n[0].group(1)) < int(n[1].group(1)) if all(n) else a < b
    return next((s for s in sorted(waits, key=lambda s: s["number"]) if or_after_it and s["after"] == sprint or comes_before(s["after"], sprint)), None)


def stage_holds(board: Board, sprint: int) -> dict | None:
    """The stage after this sprint, or one before it, while the user has not said yes to it: no sprint after it begins."""
    return stage_before(board, sprint, or_after_it=True)


def past_stage(board: Board, issue: dict, told: int | None = None) -> str | None:
    """Why work on this issue does not begin: it is in a sprint after a stage with no yes. A bug runs beside the sprints. `told`: the stage the
    user was told of, and wants this issue anyway."""
    at = (issue.get("milestone") or {}).get("number")
    memo = board.__dict__.setdefault("stage_before", {})   # one answer for each sprint in a run
    if at not in memo:
        memo[at] = stage_before(board, at)
    s = memo[at]
    if not s or s["number"] == told or is_bug(issue, board.bug_label):
        return None
    return (f"after the stage #{s['number']}, which has {'a no' if s['answer'] else 'no answer'} from the user: ask them its question (plan.py stage-answer). "
            f"If they are told so and want this one anyway: --past-stage {s['number']}")


def said_yes(board: Board, sprint: int) -> bool:
    """Did the user say yes to the plan of the sprint that comes after this one? `plan.py apply` writes it on the proposal."""
    return any(p["after"] == sprint and p["yes"] for p in plans(board))


def may_begin(board: Board, sprint: int) -> str | None:
    """Why the sprint after this one cannot begin yet, or None. Every sprint has its planning first (the user's rule, 2026-12-30): their yes to
    its plan, or their standing yes, with which `plan.refresh` does the planning by itself."""
    if s := stage_holds(board, sprint):
        return f"the stage #{s['number']} waits for the user's answer: the sprints after it begin only after their yes (plan.py stage-answer)"
    if said_yes(board, sprint) or starts_alone(board):
        return None
    return "the next sprint has not had its planning: plan.py propose --post, then apply after the user's yes (references/planning.md)"


def is_bug(issue: dict, label: str = "bug") -> bool:
    return any(x["name"].lower() == label or x["name"].lower().startswith("severity:") for x in issue["labels"])


def finished(board: Board, sprint: dict) -> bool:
    """Whatever its last day: closed, or everything in it is. One with nothing done in it has not begun. Bugs run beside the sprints, from
    `bug-triage` to `bug-fix`: one still open does not hold the next back, and goes along with it."""
    if sprint["state"] == "closed" or not sprint.get("closed_issues"):
        return sprint["state"] == "closed"
    return not sprint["open_issues"] or all(i.get("pull_request") or is_bug(i, board.bug_label)
                                            for i in board.pages(f"/issues?milestone={sprint['number']}&state=open"))


def ending(board: Board, sprint: dict, today: str) -> bool:
    return finished(board, sprint) or (date.fromisoformat(sprint["due_on"][:10]) - date.fromisoformat(today)).days <= PLAN_AHEAD


def only_testing_left(board: Board) -> bool:
    """The running sprint has nothing left but what the tester has to try: until then the next one does not begin."""
    dated = [m for m in board.pages("/milestones?state=open") if m.get("due_on")]
    if not dated:
        return False
    sprint = min(dated, key=lambda m: (m["due_on"], m["number"]))["number"]
    left = [i for i in board.pages(f"/issues?milestone={sprint}&state=open") if not i.get("pull_request") and not is_bug(i, board.bug_label)]
    return bool(left) and all(map(in_testing, left))


def advance(board: Board, apply: bool, today: str, refresh=None) -> dict | None:
    """Every issue of the running sprint is closed and the next is planned already: it begins now, whatever the dates, once it has had its
    planning: the user's yes to its plan, or their standing yes, with which `refresh` re-packs it to what fits first. Early or late, this
    sprint and the ones after it move by the same days: a sprint keeps its length. Never past a stage that waits for the user."""
    running, after, later = ahead(board)
    if not running or not after or not finished(board, running) or may_begin(board, running["number"]):
        return None
    planned = refresh(after, later) if refresh and not said_yes(board, running["number"]) else {}
    starts = date.fromisoformat(after["due_on"][:10]) - timedelta(days=7 * board.weeks - 1)
    shift = (starts - date.fromisoformat(today)).days
    if apply:
        close_sprint(board, running["number"], after["number"])
        dated = open_sprints(board)
        for m in dated[dated.index(next(x for x in dated if x["number"] == after["number"])):] if shift else []:
            if m["number"] == after["number"] or SPRINT.match(m["title"]):
                due = date.fromisoformat(m["due_on"][:10]) - timedelta(days=shift)
                board.call("PATCH", f"/milestones/{m['number']}", {"due_on": f"{due}T00:00:00Z"})
    return {"finished": running["title"], "begins": after["title"], "days_early": max(shift, 0), "days_late": max(-shift, 0),
            "added": [], "moved_later": [], **planned}


def reached(board: Board) -> str | None:
    """The running sprint has done everything and no other is planned: its last day is only a limit, and its end comes now. It does not close
    by itself: first its review, its retrospective and the planning of what follows (`sprint_to_plan`), then `close-sprint`, which lets a
    bug still open leave it, for `bug-fix` and the sprint that comes. With a next one planned, `advance` closes it after that one's planning."""
    dated = [m for m in board.pages("/milestones?state=open") if m.get("due_on")]
    return dated[0]["title"] if len(dated) == 1 and finished(board, dated[0]) else None


def come_back(board: Board, apply: bool) -> list[str]:
    """Reopened after its sprint was closed, by the tester or a person: it goes to the running one, or nobody would take it.
    Not one written by somebody outside the project: its author can reopen it, and would hold the next sprint back."""
    dated = [m for m in board.pages("/milestones?state=open") if m.get("due_on")]
    if not dated:
        return []
    out, to = [], min(dated, key=lambda m: (m["due_on"], m["number"]))["number"]
    for i in board.pages("/issues?state=open"):
        if not i.get("pull_request") and i.get("state_reason") == "reopened" and (i.get("milestone") or {}).get("state") == "closed" \
                and can_write(board, i):
            if apply:
                board.call("PATCH", f"/issues/{i['number']}", {"milestone": to})
            out.append(f"#{i['number']}")
    return out


def to_plan(board: Board, today: str, work=None) -> dict | None:
    """The sprint about to end, ended, or with all its work done, whose next one has had no planning yet. Planned ahead: `planned` names it,
    and its planning is proposed (with the standing yes `advance` does it). None planned: one proposal for each, and a refused one is an
    answer. Only ideas were proposed: then the decided work that has arrived since, `work()`, still starts one. Nothing past a stage that waits."""
    running, after, _ = ahead(board)
    if running and after:
        if not ending(board, running, today) or stage_holds(board, running["number"]) or not may_begin(board, running["number"]) \
                or any(p["after"] == running["number"] for p in plans(board)):
            return None
        return {"after": running["title"], "ends": running["due_on"][:10], "finished": finished(board, running), "starts_alone": False,
                "planned": after["title"]}
    last = last_sprint(board)
    if not last or not ending(board, last, today) or stage_holds(board, last["number"]):
        return None
    said = [p for p in plans(board) if p["after"] == last["number"]]
    if said and not (work and all(p["only_ideas"] for p in said) and work()):
        return None
    return {"after": last["title"], "ends": last["due_on"][:10], "finished": finished(board, last), "starts_alone": starts_alone(board)}


def stage_waits(board: Board, today: str) -> dict | None:
    """The sprint before a stage is done, or about to end, and the user has not said yes: the question goes to them, with what was done.
    At once when the running sprint is already past it, because the milestone before it was closed by hand."""
    running = (open_sprints(board) or [None])[0] or last_sprint(board)
    if not running:
        return None
    s = stage_before(board, running["number"]) or (stage_holds(board, running["number"]) if ending(board, running, today) else None)
    after = s and next((m["title"] for m in board.pages("/milestones?state=all") if m["number"] == s["after"]), f"milestone {s['after']}")
    return s and {"stage": f"#{s['number']}", "after": after, "answer": s["answer"] or "none yet"}


def check(board: Board, provider: str, prefixes: set[str], apply: bool, today: str, label: str = "blocked",
          found: dict | None = None, words: str = "en", work=None, refresh=None) -> dict:
    default = board.call("GET", "")["default_branch"]
    prs = board.pages("/pulls?state=all&sort=updated&direction=desc", PR_PAGES)
    want = told_by_the_work(board, prs, provider, prefixes, WORK_BASES | {default})
    if provider != "github":
        return {"apply_with_the_tracker_tools": True, "needs_an_agent": True,
                "expected": [{"issue": k, **v} for k, v in sorted(want.items())]}
    moves, look, tidied, testing = [], [], [], []
    for key, e in sorted(want.items(), key=lambda kv: int(kv[0])):
        try:
            issue = board.call("GET", f"/issues/{key}")
        except RuntimeError as err:
            if "404" in str(err) or "410" in str(err):
                continue   # a number typed wrong, or a deleted issue
            raise
        if issue.get("pull_request"):
            continue
        now, goal = board.state(issue), after_merge(board, issue, e, default) if e["state"] == "done" else e["state"]
        if goal == "back":   # it is work again, whatever the old pull request says
            if now == "in_review" and BUG_LOCK not in {x["name"].lower() for x in issue["labels"]}:   # its new one was closed unmerged
                if apply:
                    board.move(issue, "todo")
                    write_status(board, issue, "todo", words, only_if_there=True)
                moves.append({"issue": f"#{key}", "from": now, "to": "todo", "pr": e["pr"]})
            continue
        if goal == "in_testing":
            if apply:
                if now != goal or {x["name"].lower() for x in issue["labels"]} & {BUG_LOCK, LABELS["in_progress"][0], LABELS["in_review"][0]}:
                    board.move(issue, goal)
                told = status_of(board, issue["number"])
                if now != goal or not told or told[1].get("pr") != e["pr"] or WORDS[words][goal] not in told[0]["body"]:   # a question written meanwhile stays
                    write_status(board, issue, goal, words, WORDS[words]["tester"], pr=e["pr"])
            if now != goal:
                moves.append({"issue": f"#{key}", "from": now, "to": goal, "pr": e["pr"]})
            testing.append(f"#{key}")
            continue
        if now == e["state"]:
            # GitHub closes the issue with the merge and leaves the label: reopened one day, it would look under way
            if now == "done" and any(x["name"].lower() in {l for l, _ in (*LABELS.values(), DECIDE)} for x in issue["labels"]):
                if apply:
                    board.move(issue, "done")
                    write_status(board, issue, "done", words, pr=e["pr"], only_if_there=True)
                tidied.append(f"#{key}")
            continue
        row = {"issue": f"#{key}", "from": now, "to": e["state"], "pr": e["pr"]}
        if now == "done":
            if e["state"] == "in_review":
                look.append({**row, "why": "closed, but a pull request for it is still open"})
        elif goal == "look":
            look.append({**row, "why": "somebody reopened it after a merge"})
        elif e["state"] in ("todo", "in_progress") and now in ("in_progress", "in_review") \
                and BUG_LOCK in {x["name"].lower() for x in issue["labels"]}:
            continue   # bug-fix holds it and moves it itself
        elif e["state"] == "todo" and now == "in_progress":
            look.append({**row, "why": "its pull request was closed unmerged: is somebody still on it?"})
        else:
            if apply:
                board.move(issue, e["state"])
                if e["state"] in ("done", "todo"):   # what it said was about work that is over
                    write_status(board, issue, e["state"], words, pr=e["pr"], only_if_there=True)
            moves.append(row)
    held = {i["number"]: i for l in (LABELS["in_progress"][0], LABELS["in_review"][0])
            for i in board.pages(f"/issues?state=open&labels={l.replace(' ', '%20')}")}
    stalled = [{"issue": f"#{n}", "since": i["updated_at"][:10]} for n, i in sorted(held.items())
               if str(n) not in want and not i.get("pull_request")]
    heads = {p["number"]: p["head"].get("sha") for p in prs if p["state"] == "open"}
    old = []
    for n in sorted(held):
        p = want.get(str(n), {}).get("pr")
        if p in heads and not held[n].get("pull_request"):
            told = status_of(board, n)
            if not told or (told[1].get("pr"), told[1].get("sha")) != (p, heads[p]):
                old.append({"issue": f"#{n}", "pr": p})
    trials = [i for i in board.pages(f"/issues?state=open&labels={quote(LABELS['in_testing'][0])}") if not i.get("pull_request")]
    testing += [f"#{i['number']}" for i in trials if f"#{i['number']}" not in testing]
    forgotten = any(date.fromisoformat(i["updated_at"][:10]) < date.fromisoformat(today) - timedelta(days=1) for i in trials
                    if DECIDE[0] not in {x["name"].lower() for x in i["labels"]})   # that one waits for a person
    dateless = [m["title"] for m in undated(board)]   # which sprint is running, and which comes next, is not known
    began, back = (None, []) if dateless else (advance(board, apply, today, refresh), come_back(board, apply))
    closed = None if began or dateless else reached(board)
    out = {"applied": apply, "moves": moves, "next_sprint_begins": began, "sprint_goal_reached": closed, "back_in_the_sprint": back, "labels_off": tidied, "to_test": testing, "look_at": look, "in_progress_without_a_pull_request": stalled,
           "status_to_write": old,
           "needs_decision": [f"#{i['number']}" for i in board.pages(f"/issues?state=open&labels={quote(DECIDE[0])}") if not i.get("pull_request")],
           "blocked": recheck(board, label, apply, today),
           "requirements_to_tell": untold(board, found) if found else [], "changed_after_done": after_done(board, found) if found else [],
           "sprints_past_their_end": due_sprints(board, today), "sprints_without_a_last_day": dateless,
           "sprint_to_plan": None if dateless else to_plan(board, today, work), "stage_waits": stage_waits(board, today),
           "proposals_waiting": [f"#{p['number']}" for p in plans(board) if p["state"] == "open"]}
    # `labels_off` asks for nobody: the issue is closed, and the next --apply takes the label off
    why = {"look_at": look, "next_sprint_begins": began, "sprint_goal_reached": closed, "to_test": forgotten or testing and only_testing_left(board),
           "blocked.to_judge": out["blocked"]["to_judge"], "requirements_to_tell": out["requirements_to_tell"],
           "sprints_past_their_end": out["sprints_past_their_end"], "sprints_without_a_last_day": dateless, "sprint_to_plan": out["sprint_to_plan"],
           # whether it is new work is for a person: with nobody there it is in the report, and starts no agent every morning
           "changed_after_done": out["changed_after_done"] and os.environ.get("BUG_TRIAGE_UNATTENDED") != "1",
           **({} if apply else {"moves": moves, "back_in_the_sprint": back, "blocked.unblocked": out["blocked"]["unblocked"]})}
    out["an_agent_is_for"] = [k for k, v in why.items() if v]
    out["needs_an_agent"] = bool(out["an_agent_is_for"])
    return out


def block(board: Board, number: int, waits: str, label: str) -> str:
    issue = board.call("GET", f"/issues/{number}")
    if issue["state"] == "closed" or issue.get("pull_request"):
        raise Refused(f"#{number} is not an open issue")
    waits = " ".join(waits.split())
    if not waits:
        raise Refused("say what it waits for")
    board.call("POST", f"/issues/{number}/comments", {"body": f"**Waits for:** {waits}"})   # the reason before the label
    board.call("POST", f"/issues/{number}/labels", {"labels": [label]})
    return f"#{number} blocked: waits for {waits}"


REF = re.compile(r"(?<![\w/])#(\d+)\b")


def reasons(board: Board, number: int) -> tuple[str, dict[str, dict]]:
    """Why an issue is blocked: the last `Waits for:` comment, and the issues GitHub itself says it is `blocked by`."""
    said = [m.group(1).strip() for c in board.pages(f"/issues/{number}/comments") if can_write(board, c) for m in WAITS.finditer(c.get("body") or "")]
    try:
        on = {str(x["number"]): x for x in board.pages(f"/issues/{number}/dependencies/blocked_by")
              if x.get("repository_url", "").lower().endswith(f"/{board.repo.lower()}")}
    except RuntimeError as err:
        if "404" not in str(err):
            raise
        on = {}   # a GitHub without issue dependencies
    return said[-1] if said else "", on


def beyond(why: str) -> str:
    """What a reason says besides the issues it names."""
    return re.sub(r"(?<![\w/])#\d+\b|\b(?:and|e|ed)\b|[\s,;.&+]", "", why)


def held(board: Board, planned: list[int], label: str) -> dict[int, int]:
    """The planned issues that cannot go on by themselves, each with the issue whose answer they wait for: a stage with no yes, a decision, a
    blocker outside the plan, or the issue itself when its reason is in words. One that waits only for planned work that goes on is not held;
    one that waits for held work waits for the same thing. The forecast and the project's page both read it: neither gives held work a date."""
    is_open = {i["number"]: i for i in board.pages("/issues?state=open") if not i.get("pull_request")}
    stage_at: dict[int | None, dict | None] = {}
    out: dict[int, int] = {}
    chain: dict[int, list[int]] = {}
    for n in planned:
        i = is_open.get(n)
        if not i or is_bug(i, board.bug_label):
            continue
        at, names = (i.get("milestone") or {}).get("number"), {x["name"].lower() for x in i["labels"]}
        if at not in stage_at:
            stage_at[at] = stage_before(board, at)
        if stage_at[at]:
            out[n] = stage_at[at]["number"]
        elif DECIDE[0] in names:
            out[n] = n
        elif label.lower() in names:
            why, on = reasons(board, n)
            left = [k for k in dict.fromkeys([*map(int, REF.findall(why)), *(int(k) for k, x in on.items() if x["state"] == "open")]) if k in is_open and k != n]
            if outside := [k for k in left if k not in planned]:
                out[n] = outside[0]
            elif beyond(why) or not why and not on:
                out[n] = n
            else:
                chain[n] = left
    while found := {n: out[k] for n, ks in chain.items() if n not in out for k in ks if k in out}:
        out |= found
    return out


def recheck(board: Board, label: str, apply: bool, today: str) -> dict:
    """Every blocked issue against what it waits for: the last `Waits for:` comment, and GitHub's own `blocked by`."""
    out: dict[str, list] = {"unblocked": [], "waiting": [], "to_judge": []}
    for issue in board.pages(f"/issues?state=open&labels={quote(label)}"):
        if issue.get("pull_request"):
            continue
        n = issue["number"]
        why, on = reasons(board, n)
        refs, words = REF.findall(why), beyond(why)
        row = {"issue": f"#{n}", "waits_for": why or ", ".join(f"#{k}" for k in on) or None}
        lost = []
        for r in refs:
            try:
                on[r] = board.call("GET", f"/issues/{r}")
            except RuntimeError as err:
                if "404" not in str(err) and "410" not in str(err):
                    raise
                lost.append(r)
        dropped = [k for k, x in on.items() if x["state"] == "closed" and (
            not x["pull_request"].get("merged_at") if x.get("pull_request") else x.get("state_reason") == "not_planned")]
        late = [d for d in DATE.findall(why) if d < today]
        if lost or dropped:
            gone = ", ".join(f"#{k}" for k in lost + dropped)
            out["to_judge"].append({**row, "why": f"{gone} was dropped or is not there: is it still blocked?"})
        elif any(x["state"] == "open" and not in_testing(x) for x in on.values()):
            out["waiting"].append(row)
        elif late:
            out["to_judge"].append({**row, "why": f"{late[-1]} has passed: did it arrive?"})
        elif words or not on:
            out["waiting"].append({**row, "only_a_person_or_an_agent_can_tell": True})
        else:
            if apply:
                board.call("DELETE", f"/issues/{n}/labels/{quote(label)}")
                board.call("POST", f"/issues/{n}/comments",
                           {"body": "No longer blocked: " + ", ".join(f"#{k}" for k in on) + " done."})
            out["unblocked"].append(row)
    return out


def untold(board: Board, found: dict) -> list[dict]:
    """The changed and the cut tasks whose open issue does not say so yet."""
    from changed import was_told   # changed.py is built on this file
    out = []
    for row in found["changed"] + found["cut"]:
        issue = board.call("GET", f"/issues/{str(row['issue']).lstrip('#')}")
        if issue["state"] == "open" and not in_testing(issue) \
                and not was_told(board, row["issue"], row["rev"]):
            out.append({"issue": row["issue"], "title": row["title"], "cut": row["rev"] == "cut"})
    return out


def after_done(board: Board, found: dict) -> list[dict]:
    """The tasks whose words changed once their issue was closed or merged: maybe new work, that no issue holds. Not a change of form, nor a cut."""
    out = []
    for row in found["changed"]:
        issue = None if row["form_only"] else board.call("GET", f"/issues/{str(row['issue']).lstrip('#')}")
        if issue and (issue["state"] == "closed" or in_testing(issue)):
            out.append({"issue": row["issue"], "title": row["title"], "state": "closed" if issue["state"] == "closed" else "merged", "was": row["was"], "now": row["now"]})
    return out


def close_sprint(board: Board, number: int, to: int | None) -> str:
    """Closing the running sprint begins the next open one on GitHub: so it waits for that one's planning, and for a stage."""
    m = board.call("GET", f"/milestones/{number}")
    if m["state"] == "closed":
        return f"{m['title']} was already closed"
    dated = open_sprints(board)
    if dated and any(x["number"] == number for x in undated(board)):   # the next would begin with no planning
        raise Refused(f"{m['title']} is not closed: it has no last day, so what begins after it is not known. plan.py dates")
    if len(dated) > 1 and dated[0]["number"] == number and (why := may_begin(board, number)):
        raise Refused(f"{m['title']} is not closed: {why}")
    left = [i for i in board.pages(f"/issues?milestone={number}&state=open") if not i.get("pull_request")]
    if left and to is None and all(is_bug(i, board.bug_label) for i in left):   # bugs run beside the sprints: they leave it
        for i in left:
            board.call("PATCH", f"/issues/{i['number']}", {"milestone": None})
        board.call("PATCH", f"/milestones/{number}", {"state": "closed"})
        return f"{m['title']} closed, {len(left)} open bug(s) left it for bug-fix"
    if left and to is None:
        raise Refused(f"{m['title']} still has {len(left)} open: " + ", ".join(f"#{i['number']}" for i in left)
                      + ". Name the next sprint with --to")
    if left:
        target = board.call("GET", f"/milestones/{to}")
        if to == number or target["state"] != "open":
            raise Refused(f"milestone {to} is not an open sprint to carry the work into")
        for i in left:
            board.call("PATCH", f"/issues/{i['number']}", {"milestone": to})
    board.call("PATCH", f"/milestones/{number}", {"state": "closed"})
    return f"{m['title']} closed" + (f", {len(left)} carried over to {target['title']}" if left else "")


def cancel_sprint(board: Board, number: int, reason: str, said: str, words: str = "en") -> str:
    """Its goal is no longer wanted (a no at a stage, a change of plan): what is open in it goes back to the backlog with the reason, and the
    milestone closes, marked so that it does not lower the velocity. Only with the user's words, never in a run with nobody there."""
    if os.environ.get("BUG_TRIAGE_UNATTENDED") == "1":
        raise Refused("nobody is here to say yes: a sprint is cancelled only after the user's answer")
    if not reason.strip() or not said.strip():
        raise Refused("--reason is why its goal is no longer wanted, --user-said the user's own words")
    m = board.call("GET", f"/milestones/{number}")
    if m["state"] == "closed":
        raise Refused(f"{m['title']} is closed already")
    left = [i for i in board.pages(f"/issues?milestone={number}&state=open") if not i.get("pull_request")]
    note = {"en": "{s} was cancelled: {r}. This issue goes back to the backlog.", "it": "{s} è stato annullato: {r}. Questa issue torna nel backlog."}
    for i in left:
        board.call("PATCH", f"/issues/{i['number']}", {"milestone": None})
        board.call("POST", f"/issues/{i['number']}/comments", {"body": note.get(words, note["en"]).format(s=m["title"], r=reason.strip())})
    text = ((m.get("description") or "").rstrip() + f"\n\n{CANCELLED}\n> {said.strip()}\n\n{reason.strip()}").strip()
    board.call("PATCH", f"/milestones/{number}", {"state": "closed", "description": text})
    return f"{m['title']} cancelled: {len(left)} back in the backlog"


def rules(provider: str) -> str:
    name = {"github": "GitHub", "linear": "Linear", "jira": "Jira"}[provider]
    ref = "`Closes #<n>` in the description" if provider == "github" else "the issue's key in the branch name and in the title"
    shown = {"in_progress": "", "in_review": "", "in_testing": ""}
    how = "" if provider != "github" else " (`flow.py say`)"
    if provider == "github":
        shown = {k: f" (the label `{label}`)" for k, (label, _) in LABELS.items()}
    merged = "- **Merged** into the branch the work goes to: Done. Closing words alone do not always do it: check."
    if provider == "github":
        merged += f"""
  With a test book (`docs/test-book/`) it is not Done yet: it stays open{shown["in_testing"]} until another agent has tried it on the
  running app. It works: the tester says what it tried and closes it. It does not: back to Todo with the reason. Nobody else closes it."""
    return f"""<!-- BEGIN:scrum-flow -->
## Issues on {name}: whoever does the work moves them

The board says what is happening now. Move the issue in the same step as the work, without being asked:

- **Before the first change**, a new feature as much as a bug: In Progress{shown["in_progress"]}. It is the first step, not one to
  catch up on with the pull request: the user looks there to see who is on what. Already in progress by someone else: take another.
  A bug that `bug-fix` has taken carries `fix: in progress`, which counts the same.
- **Pull request opened**: In Review{shown["in_review"]}, with {ref}. A part of the work: `Refs` instead.
- **Then say where it stands**, in one comment on the issue that is rewritten at each step, never a new one{how}: the pull request, what
  is missing, what has to be decided. When a person has to choose, the merge included, also the label `needs decision`; off with the answer.
{merged}
- **The user is told in the chat too**, at once and with the link, when something is ready for them, stops or changes direction; and again at the end of each
  turn until it is settled, because they can forget. The board alone tells nobody. The rule: `dev-flow`'s `references/telling-the-user.md`.
- **Stopped or dropped**: back to Todo, with a comment that says what is left.
- **Blocked**: the `blocked` label and a comment, `Waits for: <the issue, or the thing and by when>`.

How, and closing a sprint or the project: the `scrum` skill, `references/flow.md`.
<!-- END:scrum-flow -->
"""


def up_to_date(root: Path, provider: str) -> bool:
    path = root / "AGENTS.md"
    found = BLOCK.search(path.read_text(encoding="utf-8")) if path.exists() else None
    return bool(found) and found.group(0).strip() == rules(provider).strip()


def install(root: Path, provider: str) -> str:
    path = root / "AGENTS.md"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    block = rules(provider)
    new = BLOCK.sub(lambda _: block, old, count=1) if BLOCK.search(old) else (old.rstrip() + "\n\n" if old.strip() else "") + block
    if new == old:
        return "AGENTS.md already has these rules"
    path.write_text(new, encoding="utf-8")
    return "AGENTS.md: rules for moving the issues " + ("written again" if BLOCK.search(old) else f"were not there: the whole section added, {len(block.splitlines())} lines")


def main(argv: list[str] | None = None, api=gh_api) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", type=Path)
    ap.add_argument("--repo", help="OWNER/NAME where the code is (default: meta.json#tracker.project.repo)")
    sub = ap.add_subparsers(dest="op", required=True)
    s = sub.add_parser("start")
    s.add_argument("number", type=int)
    s.add_argument("--past-stage", type=int, metavar="N", help="the stage the user was told of, when they want this issue before answering it")
    c = sub.add_parser("check")
    c.add_argument("--apply", action="store_true", help="GitHub: make the moves")
    e = sub.add_parser("close-sprint")
    e.add_argument("number", type=int, help="the milestone's number")
    e.add_argument("--to", type=int, help="the milestone that takes what is still open")
    x = sub.add_parser("cancel-sprint")
    x.add_argument("number", type=int, help="the milestone's number")
    x.add_argument("--reason", required=True, help="why its goal is no longer wanted, in the project's language")
    x.add_argument("--user-said", required=True, help="the user's own words")
    b = sub.add_parser("block")
    b.add_argument("number", type=int)
    b.add_argument("--waits-for", required=True, help="issues or pull requests (#15, #16), or words with a date YYYY-MM-DD")
    y = sub.add_parser("say")
    y.add_argument("number", type=int)
    y.add_argument("--missing", default="", help="what is left before it is done, in the project's language")
    y.add_argument("--decision", default="", help="the question a person has to answer: puts the label on. Without it the label goes")
    y.add_argument("--pr", type=int, help="the pull request (default: the one named last time)")
    i = sub.add_parser("install")
    i.add_argument("--check", action="store_true", help="write nothing: exit 1 when the rules are missing or older than these")
    a = ap.parse_args(argv)
    meta = meta_io.load_or_exit(a.root / ".workflow" / "meta.json")
    tracker = meta.get("tracker") or {}
    label = ((meta.get("scrum") or {}).get("states") or {}).get("blocked_label") or "blocked"
    provider, project = tracker.get("provider"), tracker.get("project") or {}
    if provider not in ("github", "linear", "jira"):
        print("no tracker chosen in meta.json#tracker.provider", file=sys.stderr)
        return 2
    if a.op == "install" and a.check:
        ok = up_to_date(a.root, provider)
        there = (a.root / "AGENTS.md").is_file() and BLOCK.search((a.root / "AGENTS.md").read_text(encoding="utf-8"))
        print("AGENTS.md has these rules" if ok else "AGENTS.md: the rules for moving issues are older: `install` writes that section again" if there else
              f"AGENTS.md: the rules for moving issues are missing: `install` adds the whole section, {len(rules(provider).splitlines())} lines")
        return 0 if ok else 1
    if a.op == "install":
        print(install(a.root, provider))
        return 0
    if provider != "github" and a.op != "check":
        print(f"{a.op} is GitHub's: on {provider} use the tools in references/{provider}.md", file=sys.stderr)
        return 2
    repo = a.repo or project.get("repo")
    if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        print("pass --repo OWNER/NAME", file=sys.stderr)
        return 2
    prefixes = {str(v).rsplit("-", 1)[0].upper() for v in (tracker.get("issue_map") or {}).values()
                if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", str(v))}
    if project.get("project_key"):
        prefixes.add(str(project["project_key"]).upper())
    board = Board(repo, api).of_project(meta)
    board.tester = has_tester(a.root)
    try:
        if a.op == "start":
            print(start(board, a.number, a.past_stage))
        elif a.op == "block":
            print(block(board, a.number, a.waits_for, label))
        elif a.op == "say":
            print(say(board, a.number, lang(meta), a.missing, a.decision, a.pr))
        elif a.op == "close-sprint":
            print(close_sprint(board, a.number, a.to))
        elif a.op == "cancel-sprint":
            print(cancel_sprint(board, a.number, a.reason, a.user_said, lang(meta)))
        else:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            found = tasks_file.changes(a.root, tracker) if provider == "github" else None
            sys.modules.setdefault("flow", sys.modules[__name__])   # run as a script, plan.py must see this file and not a second copy
            import plan
            work = lambda: starts_alone(board) and bool(plan.decided_work(board, a.root, meta))  # noqa: E731
            refresh = lambda sprint, later: plan.refresh(board, a.root, meta, sprint, later, a.apply)  # noqa: E731
            print(json.dumps(check(board, provider, prefixes, a.apply, today, label, found, lang(meta), work, refresh), indent=2,
                             ensure_ascii=False))
    except Refused as err:
        print(err, file=sys.stderr)
        return 3
    except RuntimeError as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
