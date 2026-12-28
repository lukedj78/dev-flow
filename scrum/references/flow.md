# The flow — from the first change to the closed project

Who moves what on the board, and when. The rule is the user's (2026-12-28): **the skill guides the whole flow inside
the tracker, closing included**. Nobody is asked to drag a card. The same moves hold for a task and for a bug, on every
tracker; each adapter (`linear.md`, `jira.md`, `github.md`) has its own way to make them.

## An issue

| When | State | Also |
|---|---|---|
| Before the first change | In Progress | assign it. Already in progress by someone else: take another |
| Pull request opened | In Review | the pull request names the issue (below). It stays here while it waits for the user |
| Changes asked, work resumes | In Review | the pull request is still open; its own checks say the rest |
| Merged into the branch the work goes to (`develop` with git-flow, else the default) | Done | every tracker, bug or task. What has shipped is told by the release, not by the board |
| Merged, but it was a part (`Refs`) | stays In Progress | |
| Pull request closed unmerged, or work dropped | Todo | a comment: what was tried, what is left |
| Waiting on something outside | unchanged, plus the `blocked` label | a comment: what it waits for. Remove the label when it arrives |
| Descoped | Backlog | the reason in a comment (`prd-from-idea/references/scope-check.md`), never deleted |

Three rules keep it safe with other hands on the same board:

- **Read the state, then move.** Someone, or an integration, may have been there first: then there is nothing to do.
- **Forward only**, except the two rows that say Todo and Backlog.
- **A reopened issue is a person's decision.** Never close it again because an old pull request was merged.

**Naming the issue** is what lets anything else follow. GitHub: `Closes #12` in the description. Linear and Jira: the
key in the branch (`feature/LUC-12-login`) **and** in the title (`LUC-12 Login`); their GitHub integrations read those.
A part of the work: `Refs #12`, `Part of LUC-12`. `Closes` works by itself only when the pull request targets the
default branch, so after a merge look, and close it if it is still open.

Bugs: `bug-fix` makes these moves for the bug it holds.

## The net under it — `flow.py check`

A person merges from the phone, a session dies halfway: the board drifts. At the start of every Sync,

```bash
python3 scripts/flow.py <root> check            # reads only
python3 scripts/flow.py <root> check --apply    # GitHub: makes the moves
```

It reads the last 300 pull requests and says which state each issue they name should be in. On GitHub it also makes the
moves, and lists apart what needs a look: an issue reopened after a merge, one in progress with no pull request, a
sprint past its end. **On Linear and Jira** (`--repo OWNER/NAME`) it prints the list: read each issue, and move the ones
that differ with the tracker's tools, by the three rules above. The first time on an old project, run it without
`--apply` and read the list.

`flow.py <root> install` writes the short version of these rules in the project's `AGENTS.md`, so that an agent working
without this skill follows them too. Setup and Adopt run it; Sync runs it when the block is missing.

## A sprint

**Start**, on its first day: Linear starts the cycle by itself; Jira needs `start` with both dates; GitHub needs nothing.

**Close**, at the first Sync after its last day, without asking (the date was the agreement). Before that day, only if
the user asks, even when everything is done.

1. `flow.py check`, so that what is merged counts as done.
2. The velocity report (`scrum-model.md`), taken **before** anything moves: committed, done, carried over.
3. What is still open goes to the next sprint, in the same state. Create that sprint first if it is missing. The same
   issue carried over for the second time is named to the user: too big, blocked, or no longer wanted.
4. Close it with the tracker's own step. **Jira's close cannot be undone**: do step 3 first and read the sprint again.
5. Plan the next one (`scrum-model.md` §Sprint planning).

## A version

When the last issue planned for it is done, propose the release (`git-flow/references/release-readiness.md`). When it
has shipped, close what stands for it: Linear, the project milestone needs nothing; Jira, `manageJiraProjectVersion`
`release`, if the project uses versions; GitHub, the release's sprints are already closed.

## The project

Closing it is the user's decision. Propose it once, when no issue is open and the last version is out, or when they say
the work is over. After their yes:

1. Issues still open: one question for the whole list, done elsewhere, moved to another project, or no longer wanted.
   The last are closed as *not planned* (GitHub), Canceled (Linear), or the project's own closing status (Jira).
2. Close the current sprint, as above.
3. Linear: `save_project` with a completed status. Jira: nothing closes a project; leave it, or an admin archives it.
   GitHub: close the milestones left; the repository stays, archiving it is a separate request.
4. History `action: close_project`, and a last report: versions shipped, velocity by sprint, what was left out.

Never delete an issue, a sprint or a project.
