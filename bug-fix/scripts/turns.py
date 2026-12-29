"""turns.py — several fixes at once: who starts, who makes room, and how the work comes back. Used by fix.py.

Everything is on the issue (a label and a comment), so it holds for any agent and on GitHub, Jira and Linear alike. An agent
cannot be interrupted from outside: it asks `fix.py turn N` between one step and the next, and pauses itself.

Only the priority decides who goes first and who is paused; the severity breaks a tie, then the older bug.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import triage as tr

AT_ONCE = 3
QUIET = timedelta(hours=2)   # a fix that wrote nothing for so long may be dead: nobody counts on it to make room
TOGETHER = timedelta(minutes=5)   # two claims this close are a race, an older one is a run that ended
CONFIG = ".github/bug-fix.json"


def slots(root: Path) -> int:
    path = root / CONFIG
    n = json.loads(path.read_text(encoding="utf-8")).get("at_once", AT_ONCE) if path.exists() else AT_ONCE
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise tr.Refused(f"{CONFIG}: at_once is a number from 1")
    return n


def record(state: dict, text: str) -> str:
    return f"<!-- bug-triage {json.dumps(state, sort_keys=True).replace('>', chr(92) + 'u003e')} -->\n{text}"


class Work:
    """A bug an agent has taken."""

    def __init__(self, t: tr.Tracker, i: dict, git_flow: bool = False):
        self.t, self.n, self.i = t, i["number"], i
        ours = t.own_comments(self.n)
        self.comment, self.state = next(((c, s) for c, s in reversed(ours) if s.get("kind") == "claim"), (None, {}))
        self.rested = any(s.get("kind") == "paused" for _, s in ours)
        self.priority = t.priority_of(i) or "P3"
        self.severity = t.severity_of(i) or "S4"
        where = next((s.get("where") for _, s in reversed(ours) if s.get("kind") == "severity"), None)
        self.urgent = never_waits({"priority": self.priority, "severity": self.severity, "where": where}, git_flow)
        self.asked = tr.PAUSED in tr.names_of(i)
        self.closing = bool(self.state.get("closing"))
        self.files = set(self.state.get("files") or [])

    def place(self) -> tuple:
        """Who keeps a file two fixes need: what never waits, then what was paused already, then the priority. A proved fix holds nobody."""
        return not self.urgent, not self.closing, not self.rested, self.priority, self.severity, tr.age(self.n)

    def write(self, **more) -> None:
        self.state.update(more)
        if self.comment:
            text = f"`{tr.DOING}`" + "".join(f"\n- `{x}`" for x in self.state.get("files") or [])
            self.t.edit_comment(self.n, self.comment["id"], record(self.state, text))

    def ask_to_pause(self) -> None:
        self.t.add(self.n, [self.t.ensure(tr.PAUSED, "e4e669")])
        self.asked = True


def quiet(i: dict) -> bool:
    return datetime.now(timezone.utc) - tr.when(i["updated_at"]) > QUIET


def at_work(boards: list, git_flow: bool) -> list:
    return [Work(t, i, git_flow) for t in boards for i in t.open_issues() if tr.DOING in tr.names_of(i)]


def never_waits(row: dict, git_flow: bool) -> bool:
    """P0, or a hotfix: it starts whatever else is going on."""
    return row["priority"] == "P0" or git_flow and row["where"] == "production" and row["severity"] in tr.SERIOUS


def full(working: list, limit: int) -> bool:
    """A fix that only misses its review or its merge leaves its place to another one, but they must not pile up either."""
    busy = [w for w in working if not w.asked]
    return len([w for w in busy if not w.closing]) >= limit or len(busy) >= 2 * limit


def room(row: dict, boards: list, root: Path, files: set = frozenset()) -> str:
    """`files`: the ones a new fix knows it will change. Refused when the bug has to wait. When somebody has to make room for it, they are asked to."""
    git_flow = tr.flow_of(root) is not None
    working, urgent = at_work(boards, git_flow), never_waits(row, git_flow)
    kept = set(row.get("files") or [])   # a paused fix waits for whoever has its files now; a new one only for who comes first, as in `turn`
    mine = (not urgent, True, not row.get("paused"), row["priority"], row["severity"], tr.age(row["number"]))
    if (kept or files) and not urgent:
        for w in working:
            if w.closing:
                continue
            if both := w.files & (kept | files if w.place() < mine else kept):
                raise tr.Refused(f"{tr.ref(w.n)} is changing {', '.join(sorted(both))}, and {tr.ref(row['number'])} needs it too: "
                                 "it waits, take the next one")
    busy = [w for w in working if not w.asked]
    limit = slots(root)
    if urgent:
        return ""
    if not full(working, limit):
        first = next((r for r in tr.in_order([r for b in boards for r in tr.ready(b)])
                      if r["priority"] < "P2" and r["priority"] < row["priority"] and r["number"] != row["number"]), None)
        return f"{tr.ref(first['number'])} ({first['priority']}) comes first and nobody has it: `claim` it too" if first else ""
    if row["priority"] == "P1":
        # never the one that is almost done, and never the same one twice
        free = [w for w in busy if w.priority > "P1" and not (w.closing or w.rested or w.urgent)]
        if free:
            w = max(free, key=lambda w: (w.priority, w.severity, tr.age(w.n)))
            w.ask_to_pause()
            return f"{tr.ref(w.n)} ({w.priority}) was asked to pause and make room"
    raise tr.Refused(f"{len(busy)} fixes are going on and the project runs {limit} at once (`at_once` in {CONFIG}): "
                     f"{tr.ref(row['number'])} starts when one ends, and so does every other P2 and P3. " + (
                         f"{', '.join(tr.ref(w.n) for w in done)} only miss the review or the merge: finish those first"
                         if (done := [w for w in busy if w.closing]) else "Wait, or help one that is going on"))


def take(t: tr.Tracker, n, files: list) -> None:
    """The label alone is not a lock. Of two agents that claim together, the first comment wins; the other one is told."""
    token = uuid.uuid4().hex[:12]
    t.comment(n, record({"kind": "claim", "token": token, "files": files}, f"`{tr.DOING}`"))
    ours, claims = t.own_comments(n), []
    for c, s in ours:
        if s.get("kind") in ("paused", "dropped", "reopened"):
            claims = []
        elif s.get("kind") == "claim":
            claims.append((c, s))
    mine = next((c for c, s in claims if s.get("token") == token), None)
    if not mine:
        raise RuntimeError(f"the claim on {tr.ref(n)} cannot be read back: run it again")
    first = next(s for c, s in claims if tr.when(mine["created_at"]) - tr.when(c["created_at"]) <= TOGETHER)
    if first["token"] != token:
        raise tr.Refused(f"another agent took {tr.ref(n)} a moment before: take the next one")


def turn(t: tr.Tracker, n, boards: list, root: Path, files: list) -> tuple[bool, str]:
    """Between two steps: (go on?, why). `files` are the ones the fix is going to change."""
    git_flow = tr.flow_of(root) is not None
    working = at_work(boards, git_flow)
    me = next((w for w in working if w.n == n), None)
    if not me:
        raise tr.Refused(f"{tr.ref(n)} is not `{tr.DOING}`: `claim` it first. If you had, somebody took it back: stop, and look at the issue")
    again = ""
    if files:
        if me.closing and set(files) - me.files:   # new files: it is being worked on again, `prove` will say when it is done
            me.closing, again = False, ". New files: `prove` again at the end"
        me.write(files=sorted(me.files | set(files)), closing=me.closing)
        me.files |= set(files)
    if me.closing:
        if me.asked:
            t.drop(n, me.i, [tr.PAUSED])
        return True, "almost done: finish it"
    held_by = set().union(*(w.files for w in working if w.n != n and not w.closing))
    waiting = [r for r in tr.in_order([r for b in boards for r in tr.ready(b)]) if r["priority"] < me.priority and (
        never_waits(r, git_flow) or r["priority"] == "P1" and not held_by & set(r.get("files") or []))]   # that one could not start
    others = [w for w in working if w.n != n and not w.asked]
    if me.asked and not me.urgent:
        held = any(me.files & w.files and not w.closing and w.place() < me.place() for w in others)
        if waiting or held or full(others, slots(root)):
            return False, "a more urgent bug needs the place. Commit, push, then `pause`"
        t.drop(n, me.i, [tr.PAUSED])   # who asked is done already
        me.asked = False
    note = again
    for w in working:
        both = me.files & w.files if w.n != n else set()
        if not both:
            continue
        what = f"{tr.ref(w.n)} is changing {', '.join(sorted(both))} too"
        if me.urgent:
            note += f". {what}: whoever merges second brings the other's change in"
        elif w.closing:   # proved, it only misses its review: pausing for it would cost more than a merge
            note += (f". {what}, and is proved: it waits for its review or its merge. Go on. If it is merged first, bring the base in "
                     "before you prove; if not, whoever merges second does it")
        elif w.place() < me.place():
            return False, f"{what}, and it comes first. `pause`, and take the next one"
        elif not w.asked:
            w.ask_to_pause()
            note += f". {what}, and was asked to pause"
    if waiting and not me.urgent:
        row = waiting[0]
        name = f"{tr.ref(row['number'])} ({row['priority']}) waits and nobody has it"
        # one makes room, the least urgent: an urgent bug must not stop every other fix
        now = never_waits(row, git_flow)
        free = [w for w in working if w.priority > row["priority"] and not (w.urgent or w.closing or w.rested and not now)
                and (w.n == n or not quiet(w.i))]
        last = max(free, key=lambda w: (w.asked, w.priority, w.severity, tr.age(w.n), str(w.n)), default=None)
        if not now and not full(working, slots(root)):
            note += f". {name}: there is a place for it, `claim` it as well"
        elif last and last.n == n:
            return False, (f"{name}. If you can start another agent, have it `claim {row['number']}` and go on. If somebody else "
                           f"hands out the work, tell them and wait for the answer. If you are alone, `claim` it, then `pause` this one")
        else:
            note += f". {name}" + (f": {tr.ref(last.n)} makes room for it" if last else "")
    return True, "go on" + note


def pause(t: tr.Tracker, n, text: str, branch: str, written=lambda: "") -> None:
    """What the next agent needs: where the work is and where it stopped. `written`: what the checkout holds, asked once files were named."""
    i = t.issue(n)
    if tr.DOING not in tr.names_of(i):
        raise tr.Refused(f"{tr.ref(n)} is not `{tr.DOING}`")
    if branch == "none":   # nothing was written yet: the notes are all there is
        if any(s.get("kind") == "paused" and s.get("branch") for _, s in t.own_comments(n)):
            raise tr.Refused("this fix has a branch already: name it, or the work is lost")
        if Work(t, i).files and (why := written()):
            raise tr.Refused(f"this fix named its files already, and {why}")
    elif not tr.is_private(n):   # the branch of a security fix stays on this machine
        from urllib.parse import quote
        try:
            (t.api or tr.gh_api)("GET", f"repos/{t.code}/branches/{quote(branch, safe='')}")
        except RuntimeError as e:
            raise tr.Refused(f"the branch {branch} is not on GitHub: commit and push it first, or the work is lost") from e
    w = Work(t, i)
    t.say(n, {"kind": "paused", "branch": None if branch == "none" else branch, "files": sorted(w.files)}, f"`{tr.PAUSED}`" + ("" if branch == "none" else f" · `{branch}`") + f"\n\n{text}")
    t.add(n, [t.ensure(tr.PAUSED, "e4e669")])
    t.drop(n, i, [tr.DOING])


def closing(t: tr.Tracker, n, done: bool = True) -> None:
    """Proved and in review: from here it is quicker to finish than to stop. `done=False`: the review refused it, it is work again."""
    w = Work(t, t.any_issue(n))
    if w.comment:
        w.write(closing=done)
