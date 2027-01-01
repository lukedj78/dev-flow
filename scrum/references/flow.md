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
| A criterion fails on the running app, before the merge | In Progress | the pull request goes back to draft; a comment says which criterion and what happens instead. No bug is opened (§Ready, and done) |
| Merged into the branch the work goes to (`develop` with git-flow, else the default) | **In testing** where the project has a tester (§Merged is not tried), else Done | every tracker, bug or task. What has shipped is told by the release, not by the board |
| In testing, and it works | Done | the tester writes what it tried and closes it (`qa-testing` §One finished issue). Nobody else does |
| In testing or Done, and the tester finds a criterion that fails | Todo | the same step does it, with what was seen in a comment. The first to take back. No bug is opened |
| Merged, but it was a part (`Refs`) | stays In Progress | |
| The pull request with its requirements and screens (`Refs`, from a `docs/` branch or with changes only in `docs/` and `.workflow/`), open or merged | unchanged | nobody has begun the work yet |
| Pull request closed unmerged, or work dropped | Todo | a comment: what was tried, what is left |
| A person has to choose, the merge included | unchanged, plus the `needs decision` label | the question, in the status comment (§Where it stands) |
| Waiting on something | unchanged, plus the `blocked` label | a comment, `Waits for: …` (§Blocked). The label goes when it arrives |
| Descoped | Backlog | the reason in a comment (`prd-from-idea/references/scope-check.md`), never deleted |

**The first row holds however the work began**: from the sprint, or because the user asked for a feature in the chat. A label put on together
with the pull request has told nobody anything (seen 2026-12-29: five seconds after the last code commit).

Three rules keep it safe with other hands on the same board:

- **Read the state, then move.** Someone, or an integration, may have been there first: then there is nothing to do.
- **Forward only**, except the rows that say Todo and Backlog, and the criterion that fails.
- **A reopened issue is a decision**, a person's or the tester's. Never close it again because an old pull request was merged:
  only a new one.

**Naming the issue** is what lets anything else follow. GitHub: `Closes #12` in the description. Linear and Jira: the
key in the branch (`feature/LUC-12-login`) **and** in the title (`LUC-12 Login`); their GitHub integrations read those.
Several issues in one pull request: only as `git-flow` §Several people allows, each with its own `Closes`. A part of the work: `Refs #12`, `Part of LUC-12`. `Closes` works by itself only when the pull request targets the
default branch, so after a merge run `flow.py check --apply`, which puts it where it should be.

Bugs: `bug-fix` makes these moves for the bug it holds, and `feature-build` for the issue it builds.

### Where it stands

*In review* alone does not say whether the pull request waits for a check, a correction or a person (the user, 2026-12-30). Two things say it:

- **One comment, always the same, rewritten at each step**: the state and the pull request, what is missing, what has to be decided. Never a
  new one: whoever opens the issue finds one that is true. In the project's language, one line each, for a person who does not read code.
- **The label `needs decision`**, only while a person has to choose: a question, a merge that is theirs. Whoever acts on the answer takes it off.
  It is not `blocked`, which waits for a thing; a question that also stops the work has both, and both go with the answer.
  A bug not started yet says it with `triage: to confirm`.

GitHub: `flow.py <root> say 12 --pr 40 --missing "the check on the phone"`, or `--decision "Merge #40?"`: without `--decision` the label goes.
Say it when the pull request opens, after each push, after a review, and when only a person is left. `feature-build` does it by itself, but for
that last one. `check` names in `status_to_write` the issues whose comment is older than the last push, and in `needs_decision`
what waits for a person: the first lines of a report. **What is for later is left out of them**: a stage not reached yet, and what the user put off; `dev-flow/scripts/waiting.py` lists
it apart, and writes the day (`dev-flow/references/telling-the-user.md`). `check --apply` closes the comment and takes the label off when the work is merged or dropped.
Of a security problem say only the state. Linear and Jira: the same comment, edited with their tools, and the same label; on a bug the label
alone, because the triage there would take the comment for new text.

No state for each step (*being read*, *being corrected*): they would be too many, and late.

### Merged is not tried

The rule is the user's (2026-12-30): **a closed issue is one that was tried**. So a merge does not close it. On GitHub it stays open with the label
`status: in testing`, and its status comment says that the trial is missing, until the independent tester closes it or sends it back.

- **Where**: GitHub, in a project that has a test book (`docs/test-book/`) with `qa-testing` installed. Elsewhere nobody would ever close it, and a merge
  is Done as before. So it is on Linear and Jira, whose own integrations close at the merge.
- **Keep writing `Closes #N`**: it is what ties the pull request to the issue. GitHub then closes the issue by itself when the pull request targets the default
  branch, and `check --apply` opens it again at once as *in testing*: run it right after each merge. To spare the back and forth, the user can turn that off once,
  in the repository's Settings, General, Issues, *Auto-close issues with merged linked pull requests*. The API has no such switch.
- **Nobody waits for it**: the next issue begins, also one that comes after this one, because the code is there. Nobody takes this one either.
- **The sprint ends when its features are tried**: one in testing is not finished yet. `check` lists them in `to_test`, and asks for an agent when nothing
  else is left: start the tester, do not close them by hand.
- A person who closes one has tried it themselves: it stays closed. One who reopens it after the tester closed it is not contradicted: `check` names it in `look_at`.
  The issues closed before this rule stay closed. A hotfix was tried before it went out.
- **One that waits for more than a day**, and not for an answer of the user, makes `check` ask for an agent: nobody is trying it.

### Ready, and done

The rule is the user's (2026-12-28): **an issue is ready when it has acceptance criteria**, so that whoever does it tests
it as part of the work.

- **Ready**: at least one criterion that can be checked on the running app, or by a command for work with no screen.
  Without one, planning does not take it: write the criteria from the story first, and ask when the PRD does not say.
  And what it needs from outside (a file, a service, a key) was tried and answers: `planning.md` §What comes from outside.
- **Done**: before the merge each criterion is tried on the running app, and the pull request says how each one went.
- **One that fails is still this issue's work**: back to In Progress with the comment, fixed, tried again. It opens no bug.
- **After the merge the independent tester tries them again**, issue by issue, while the work goes on (`qa-testing` §One
  finished issue, where installed), and only then is it closed. What fails goes back to work, so that no known bug is carried along.
- **Any other problem found after Done is a bug**: `bug-triage`. So is a criterion that fails at the sprint's round, or once a
  release came out.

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
without this skill follows them too. Setup and Adopt run it; Sync runs it when
`install --check` exits 1, which means the block is missing or older. **The rule is written here and nowhere else**: a project only
holds the copy, and one that started before a change gets it because `dev-flow/scripts/show_state.py` says so at the start of a session.
Never edit the block by hand in a project.

## Blocked

The reason is a comment that starts with **`Waits for:`** (`Aspetta:` in Italian): the issues or pull requests (`#15,
#16`), or words **with the day it is expected** (`the logo from the client, by 2027-01-15`). A label with no reason
cannot be checked by anybody. GitHub: `flow.py block 12 --waits-for "#15"`.

**At every Sync each blocked issue is read again**, against that reason:

- everything it names is done → the label goes, with a comment, and the issue is ready for the next planning;
- what it waited for was dropped, or the day has passed → look, and ask who knows, once, with the date;
- words with no day → check what an agent can check (a version published, an account open), leave the rest;
- no reason → write the one you can find in the issue, or ask.

On GitHub `flow.py check` does the first by itself and lists the others. Blocked at two Syncs in a row for the same
reason: it goes in the report's first lines, with what would free it.

## A requirement that changes

The order is always **PRD, then `tasks.md`, then the issue**: a story that changes in the PRD changes its tasks
(`prd-to-tasks`, revise mode), and Sync carries that to the tracker. An issue must never go on asking for what is no
longer wanted.

`scripts/changed.py <root> check` compares each task with what its issue was told (`tracker.task_revs`). Estimate,
priority and checkbox do not count: once the issue exists they belong to the tracker. Then, for each one (`apply` does it
on GitHub):

1. **A comment, always**: the text before, the text now.
2. **The description, only where the old words still stand** exactly as they were written, once. A line a person changed,
   added or ticked is theirs: it stays, and the comment says that it holds instead. In a body written to the project's
   format the words are rarely identical: correct only passages this skill wrote and nobody touched since; in doubt,
   the comment is enough.
3. Record it: `changed.py <root> told <issue>` (Linear, Jira).

| | |
|---|---|
| Not started, or waiting | as above |
| In progress, in review | as above, and named to whoever is working on it: the report's first lines |
| In testing, closed | the issue is not touched: the tester tries what was asked when it was built. What changed is new work: a new task, then `told`. `flow.py check` lists it at every Sync, `changed_after_done`, with the text before and after: show it to the user, and ask whether it is new work when the change does not say. A change of form only (capitals, punctuation, the order of the lines) is not listed, and `apply` records it |
| Cut from `tasks.md` | the reason in a comment, out of its sprint, never closed or deleted. Under way: ask whether to stop |
| Renamed | same text, new title: the issue follows. Only a similar title: decide, then `changed.py <root> link <issue> <task_key>`; `github_sync.py` does not create the second issue meanwhile |

A project that was on the tracker before this has no record of what its issues were told: the first run starts from
today's text and says how many.

## A sprint

**Start**, on its first day: Linear starts the cycle by itself; Jira needs `start` with both dates; GitHub needs nothing.

**Close**, without asking, **when its goal is reached**: its features are all done, whatever the date and whether or not a next one is planned. The last day is only a
limit: at the first Sync after it the sprint is closed with what is left carried over. A goal reached with something left that it did not need: do not wait for it, carry it over
(`close-sprint --to`, once the next sprint exists) and say which in the report. **The next sprint begins only after its planning** (`planning.md`), also
when it was planned at Setup: the user's yes to its proposal, or their standing yes. Until then the finished sprint stays open, so that nobody begins
the next one's work, and `close-sprint` refuses to close it; nor does it close past a stage that waits for the user (`stage_waits`). On GitHub the first
is `flow.py check --apply`: once the planning is done it closes the sprint, takes its open bugs along, moves the next ones by the days gained or lost (a
sprint keeps its length), and says `next_sprint_begins`. With no next one it says `sprint_goal_reached` and **closes nothing**: the review, the
retrospective and the planning of what follows come first (§The steps, `sprint_to_plan`), then `close-sprint`, and its open bugs go back among the issues with no sprint.
An issue reopened later goes to the running sprint. **Never close a sprint's milestone by hand**: the next one would become the running sprint with
no planning, and `feature-build` would take its work. Linear's cycles keep their dates: only pull the next issues in, after the planning. Jira: propose it, its close cannot be undone.

**The steps**, in this order: the planning starts from what the sprint showed. When the sprint closed by itself (the standing yes did its planning,
or `sprint_to_plan` asks for it now), steps 1 to 3 are due at the next Sync, and what they find goes to the planning after.

1. `flow.py check`, so that what is merged is where it should be. With `qa-testing` installed: the merged issues nobody tried
   (`rounds.py waiting`), which it closes or sends back; then the sprint's test book (`docs/test-book/sprint-<n>.md`), §Run, where what
   fails is a bug. It informs the report and never holds the closing back; if it was not run, the report says so. The
   report has the line of `rounds.py times`: how many were tried, sent back, and how long it took.
2. The velocity report (`scrum-model.md`), taken **before** anything moves: committed, done, carried over.
3. The **review** and the **retrospective** (`sprint-end.md`), short. What the user wants changed becomes work for the planning, what does not work a
   bug; a proposal of the retrospective they say yes to becomes a small task for it.
4. The **planning** of the next sprint (`planning.md`), also of one planned ahead, in the same message as 2 and 3: it starts from them, from the open
   bugs and from what is carried over, at the velocity just measured. The proposal and the user's yes, or the standing yes; with it every sprint after
   it follows, to the last (§The rest of the plan), and the forecast is made again (`sprint-end.md` §The forecast).
5. What is still open goes to the next sprint, in the same state. The same issue carried over for the second time is named to the user: too big,
   blocked, or no longer wanted.
6. Close it with the tracker's own step (on GitHub `check --apply` does 5 and 6 once the next one has its yes; with no next one, `close-sprint`). **Jira's close cannot be undone**: do step 5 first and read the
   sprint again.

**Cancel**, when the goal of a sprint is no longer wanted (a no at a stage, a change of plan) and the user says so: `flow.py <root> cancel-sprint <n>
--reason "…" --user-said "…"`. Its open issues go back to the backlog with the reason in a comment, and the milestone closes, marked so that it does not
count in the velocity. What is in progress in it: ask first whether to stop it. Never in a run with nobody there. Linear and Jira: the same with their
tools, the issues out of the cycle or sprint and the reason on each.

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
