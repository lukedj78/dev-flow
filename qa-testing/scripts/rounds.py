#!/usr/bin/env python3
"""rounds.py — the tester's small round and the periodic one: what waits for it, what it saw, how long it took.

    rounds.py waiting  --repo O/N [--since 2027-01-04]   issues finished and not tried by the tester: on GitHub the open ones with
                                              `status: in testing`, and what was closed without a trial
                       [--ours]               with nobody there: only those written by who can write to the repository
    rounds.py tried N  --repo O/N --works|--fails|--nothing-to-see --commit SHA --started "$(date +%s)" --text-file F
                                              one finished issue, task or bug: what was seen, as a comment on it, then it is
                                              closed. `--fails` sends that same issue back to work. `--started` is the second its round began
    rounds.py times    --repo O/N [--since …]            how many were tried, how many went back, how many minutes each took
    rounds.py full-due  --repo O/N                       is the whole application due for a run? exit 1 when it is
    rounds.py full-done --repo O/N --commit SHA --cases 60 --failed 7 --started "$(date +%s)"
                                              the trace of a full run with no release: a comment on one closed issue

Without --since, the last 14 days. GitHub, Jira and Linear, through the `bug-triage` skill's trackers. How often the full
run comes is a line of `docs/test-book/product.md`, `Full run: every 14 days without a release`, or `Full run: never`.
A release's book, once every case of it has a result, counts as a full run. Stdlib only.
"""
from __future__ import annotations

import argparse
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "bug-triage" / "scripts")]
import book  # noqa: E402

try:
    import triage as tr  # noqa: E402
except ImportError:
    sys.exit("the tester files and reopens through the `bug-triage` skill, which is not installed next to this one")

DAYS = 14
TRACE = "full-test-run"
EVERY = re.compile(r"^Full run: *(?:every (\d+) days?\b.*|(never)\b.*)$", re.M | re.I)
SEEN = ("tried", "reopened")
PLANS = ("sprint plan", "stage")   # a question to the user, not work: PLAN_LABEL and STAGE_LABEL of scrum/scripts/flow.py
STATUS = re.compile(r"\A(<!-- dev-flow:status \{.*?\} -->)\n\*\*[^*\n]+\*\*( · #\d+)?")


def day(since: str | None, now: datetime) -> str:
    if since and not re.fullmatch(r"\d{4}-\d\d-\d\d", since):
        raise tr.Refused("--since is a day, 2027-01-04: the sprint's first")
    return f"{since}T00:00:00Z" if since else (now - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")


def took(started: int, now: datetime) -> int:
    seconds = int(now.timestamp()) - started
    if not 0 <= seconds < 86400:
        raise tr.Refused("--started is the second the round began, from `date +%s` run then")
    return max(1, round(seconds / 60))


def last_seen(t, i: dict) -> tuple[dict, dict] | None:
    return next((x for x in reversed(t.own_comments(i["number"])) if x[1].get("kind") in SEEN), None)


def tried_since_closed(t, i: dict) -> bool:
    """A Jira board that sets no resolution date gives the last change as the closing, and our own comment is one: hence
    the few minutes."""
    got = last_seen(t, i)
    return bool(got and got[1]["kind"] == "tried"
                and tr.when(got[0]["created_at"]) >= tr.when(i["closed_at"]) - timedelta(minutes=5))


def finished(t, i: dict) -> bool:
    """Closed because the work was done: not dropped, not a duplicate, not a question that got its answer."""
    return (i.get("state_reason") not in ("not_planned", "duplicate") and not {"duplicate", *PLANS} & set(tr.names_of(i))
            and not tr.is_question(t, i))


def book_since(t) -> datetime | None:
    """When the project got its test book. What was closed before is done, as for `scrum/scripts/flow.py`: nobody was there to try it."""
    first, page = None, 1
    while True:
        try:
            got = (t.api or tr.gh_api)("GET", f"repos/{t.code}/commits?path={book.DIR}&per_page=100&page={page}")
        except RuntimeError as e:
            if "404" not in str(e) and "409" not in str(e):   # 409: a repository with no commit
                raise
            return None
        first = got[-1]["commit"]["committer"]["date"] if got else first
        if len(got) < 100:
            return tr.when(first) if first else None
        page += 1


def waiting(t, since: str) -> list:
    """What shipped was tried with its release, and what was closed before the test book is done: only what came after waits."""
    out = max(filter(None, (tr.released_at(t), book_since(t))), default=None)
    merged = [i for i in t.open_issues() if tr.TESTING in tr.names_of(i)]   # it stays open until somebody tries it, however long
    start = max(tr.when(since), out) if out else tr.when(since)
    return merged + [i for i in t.closed_issues(since) if i.get("closed_at") and tr.when(i["closed_at"]) >= start
            and finished(t, i) and not tried_since_closed(t, i)]


def stands(t, n, passed: bool) -> None:
    """The comment that says where the issue stands (scrum/scripts/flow.py) says it still: only rewritten, never written here."""
    if type(t) is not tr.Tracker:
        return
    for c in reversed(t.pages(f"issues/{n}/comments")):
        m = STATUS.match(c["body"] or "")
        if m and (c.get("author_association") in tr.TRUSTED or (c.get("user") or {}).get("type") == "Bot"):
            state, missing = (("Chiusa" if passed else "Da fare", "**Manca:** la correzione di quello che ha visto il tester") if t.italian
                              else ("Done" if passed else "To do", "**Missing:** the correction of what the tester saw"))
            t.edit_comment(n, c["id"], f"{m.group(1)}\n**{state}**{m.group(2) or ''}" + ("" if passed else f"\n\n{missing}"))
            return


def tried(t, n, outcome: str, commit: str, started: int, text: str, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise tr.Refused("--commit is the one the tested build was made from, and it must have this work")
    minutes, i = took(started, now), t.any_issue(n)
    testing = i["state"] == "open" and tr.TESTING in tr.names_of(i)
    if i["state"] == "open" and not testing:
        raise tr.Refused(f"{tr.ref(n)} is open: whoever has it is not done, or it went back already. Write what you saw as a comment")
    if not testing and not finished(t, i):
        raise tr.Refused(f"{tr.ref(n)} was not closed by finished work: there is nothing to try")
    if outcome != "fails" and not testing and tried_since_closed(t, i):   # a later build can break it again: a failure is never refused
        before = last_seen(t, i)[1].get("commit") or ""
        if before and (before.startswith(commit) or commit.startswith(before)):
            raise tr.Refused(f"{tr.ref(n)} was tried already, on this same commit: nothing to add")
    if outcome == "works" and testing and not tr.nobody_retries() and tr.no_picture(t, i):   # the last one who looks at it
        raise tr.Refused(f"{tr.ref(n)} is a bug that can be seen, and nobody ever showed it. NOT RECORDED YET: put on it what you see now, with "
                         f"{tr.how_to_show(t, n)}. Then run this again")
    trace = {"commit": commit, "minutes": minutes}
    if outcome != "fails":
        t.say(n, {**trace, "kind": "tried", "result": outcome}, text)
        if testing:   # what was seen first, then the closing: closed means tried
            t.close(n, "completed")
            t.drop(n, i, [*tr.BOARD, tr.DOING])
            stands(t, n, True)
            return f"{tr.ref(n)}: {outcome}, closed, {minutes} min"
        return f"{tr.ref(n)}: {outcome}, {minutes} min"
    if t.severity_of(i) and (not testing or t.own_comment(n, kind="severity")):   # a bug: the triage's own rules say whether it is still the same one
        said = tr.reopen(t, n, text, now, **trace) + f", {minutes} min"
        stands(t, n, False)
        return said
    out = None if testing else tr.released_at(t)
    if out and out > tr.when(i["closed_at"]):
        raise tr.Refused(f"{tr.ref(n)} stays closed: a release came out after it. It is a bug now: `triage.py file`, and cite it")
    before = sum(s.get("kind") == "reopened" for _, s in t.own_comments(n))
    t.say(n, {**trace, "kind": "reopened"}, text)
    t.drop(n, i, tr.BOARD)
    if not testing:
        t.reopen(n)
    stands(t, n, False)
    return f"{tr.ref(n)} reopened, back to work, {minutes} min" + (
        f". It went back {before + 1} times now: tell the user, the criteria may be wrong" if before else "")


def times(t, since: str) -> str:
    start, tries, back = tr.when(since), [], {}
    for i in t.closed_issues(since) + [x for x in t.open_issues() if tr.when(x["updated_at"]) >= start]:
        for c, s in t.own_comments(i["number"]):
            if s.get("kind") in SEEN and s.get("minutes") and tr.when(c["created_at"]) >= start:
                tries.append(s["minutes"])
                if s["kind"] == "reopened":
                    back[tr.ref(i["number"])] = True
    left = len(waiting(t, since))
    if not tries:
        return f"no finished issue was tried since {since[:10]}; {left} wait"
    return (f"{len(tries)} tries of finished issues since {since[:10]}: {statistics.median(tries):g} min each (median), "
            f"{max(tries)} the longest, {sum(tries)} in all. Sent back: {', '.join(back) or 'none'}. Still to try: {left}")


# --- the whole application, between two releases --------------------------------------------------------------------
def every(root: Path) -> int | None:
    path = root / book.DIR / "product.md"
    if not path.is_file():
        raise tr.Refused(f"no {book.DIR}/product.md: there is no whole application to run yet (`book.py new`)")
    m = EVERY.search(book.visible(path.read_text(encoding="utf-8")))
    if m and m.group(1) and int(m.group(1)) < 1:
        raise tr.Refused("product.md says `Full run: every 0 days`: at least 1, or `Full run: never`")
    return None if m and m.group(2) else int(m.group(1)) if m else DAYS


def last_release(root: Path) -> tuple[datetime, str] | None:
    """The newest release whose book was run to the end."""
    out = []
    for p in (root / book.DIR).glob("*.results.json"):
        name = p.name[:-len(".results.json")]
        try:
            books, cases = book.load(root, name)
            got = book.results(root, name)["cases"]
            if books[0]["scope"] == "release" and cases and all(c["id"] in got for c in cases):
                out.append((tr.when(max(got[c["id"]]["at"] for c in cases)), name))
        except (book.Refused, ValueError, KeyError):
            continue   # an old book that no longer reads is no proof of a run
    return max(out, default=None)


def log_of(t, since: str) -> dict | None:
    """The one issue where the full runs are written, closed and with no label: Issues are what a tester may always write."""
    return next((i for i in t.closed_issues(since) + t.open_issues() if tr.key_of(i) == TRACE), None)


def last_full(t, since: datetime) -> tuple[datetime, str] | None:
    i = log_of(t, since.strftime("%Y-%m-%dT%H:%M:%SZ"))
    got = t.own_comment(i["number"], kind="full") if i else None
    return (tr.when(got[0]["created_at"]), got[1]["said"]) if got else None


def full_due(t, root: Path, now: datetime | None = None) -> tuple[bool, str]:
    now, days = now or datetime.now(timezone.utc), every(root)
    if days is None:
        return False, "this project has no periodic full run: only before a release"
    limit = now - timedelta(days=days)
    release = last_release(root)
    if release and release[0] >= limit:
        return False, f"not due: the whole application was tried for {release[1]} on {release[0]:%Y-%m-%d}"
    full = last_full(t, limit - timedelta(days=days))   # twice as far back, to say when the last one was
    if full and full[0] >= limit:
        return False, f"not due: {full[0]:%Y-%m-%d}, {full[1]}"
    last = max((x[0] for x in (release, full) if x), default=None)
    return True, f"due: every {days} days, " + (f"the last on {last:%Y-%m-%d}" if last else "and there is no trace of one")


def full_done(t, commit: str, cases: int, failed: int, started: int, now: datetime | None = None) -> str:
    minutes = took(started, now or datetime.now(timezone.utc))
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
        raise tr.Refused("--commit is the one the tested build was made from")
    if not 0 <= failed <= cases or not cases:
        raise tr.Refused("--cases is how many were run, --failed how many of them failed")
    said, log = f"{cases} cases, {failed} failed, {minutes} min", log_of(t, "2000-01-01T00:00:00Z")
    if log:
        n = log["number"]
    else:
        bug = t.ensure(t.bug_label(), "d73a4a")
        n = t.create("Full test runs: the log", TRACE, "One comment for each run of the whole application between two releases, "
                     "written by the tester (`qa-testing`). Nothing to do here: keep it closed.", bug)
        t.drop(n, t.any_issue(n), [bug])
        t.close(n, "not_planned")
    t.say(n, {"kind": "full", "said": said, "commit": commit}, f"{said}, on {commit[:9]}")
    return f"recorded on {tr.ref(n)}: {said}"


def main(argv=None, tracker=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("waiting", "tried", "times", "full-due", "full-done"):
        c = sub.add_parser(name)
        c.add_argument("--repo", required=True)
        c.add_argument("--root", type=Path, default=Path("."), help="reads .workflow/meta.json and docs/test-book/")
        if name in ("waiting", "times"):
            c.add_argument("--since", metavar="DAY", help="the sprint's first day")
        if name == "waiting":
            c.add_argument("--ours", action="store_true", help="leave out what others wrote: the tester has a shell and a token")
        if name in ("tried", "full-done"):
            c.add_argument("--commit", required=True)
            c.add_argument("--started", type=int, required=True, metavar="SECONDS", help="`date +%%s`, run when the round began")
    c = sub.choices["tried"]
    c.add_argument("number", type=tr.issue_id)
    c.add_argument("--text-file", required=True, help="what was seen, criterion by criterion")
    how = c.add_mutually_exclusive_group(required=True)
    for x, what in (("works", "every criterion holds"), ("fails", "one does not: the issue is reopened"),
                    ("nothing-to-see", "no criterion can be tried from the app")):
        how.add_argument(f"--{x}", dest="outcome", action="store_const", const=x.replace("-", " "), help=what)
    sub.choices["full-done"].add_argument("--cases", type=int, required=True)
    sub.choices["full-done"].add_argument("--failed", type=int, required=True)
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    try:
        t = tracker or tr.holder(a.repo, tr.meta_of(a.root), getattr(a, "number", None))
        if a.cmd == "waiting":
            rows = waiting(t, day(a.since, now))
            mine = [i for i in rows if not a.ours or i.get("author_association") in tr.TRUSTED]
            print("\n".join(f"{tr.ref(i['number'])}\t{i['title']}" for i in mine) or "nothing waits for the tester")
            if left := [tr.ref(i["number"]) for i in rows if i not in mine]:
                print(f"left for a session with the user, written by others: {', '.join(left)}")
        elif a.cmd == "tried":
            print(tried(t, a.number, a.outcome, a.commit, a.started, tr.text_of(a.text_file)))
        elif a.cmd == "times":
            print(times(t, day(a.since, now)))
        elif a.cmd == "full-due":
            due, why = full_due(t, a.root)
            print(why)
            return 1 if due else 0
        else:
            print(full_done(t, a.commit, a.cases, a.failed, a.started))
    except (tr.Refused, book.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, OSError, ValueError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
