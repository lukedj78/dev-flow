# The backlog — in order before every sprint

The backlog is every issue nobody has started and no sprint holds. Planning takes from its top, so an order nobody looks
after puts the wrong work in the sprint. The rule is the user's (2026-12-28): **before each sprint the skill reviews the
priorities, splits what is too big, and proposes the old ones to take out**.

**When**: once per sprint, in its planning (`planning.md`), before anything is assigned; also when the sprint was planned at Setup. Not
at every Sync, and never in the morning run, which only counts, or writes what it would change in the proposal of the next sprint.

**What**: the issues in no sprint, and those not started of the next sprints planned already, as many as `scrum.refine_ahead` says (2 by default):
a forecast made at Setup is put in order before it becomes a sprint. `backlog.py` gives each of those with its `sprint`.

**Read**: GitHub, `scripts/backlog.py <root>` gives all the lists below. Linear and Jira: the query in the adapter's
§Moving and closing. Read the PRD's current scope and `## Scope changes` too: priorities come from there.

## 1. Priorities

An issue moves up when something says so: a story now needed for the next version, work that planned issues wait for, a
date in the PRD. It moves down when its reason is gone. Without such a reason leave it: the order the user gave holds.

- **Do it** and write the reason in one line in the report (`#12 P3 → P2: #18 in this sprint waits for it`). An issue
  with no priority gets one the same way.
- **Propose it** instead when it touches P1 either way (what the version cannot ship without is the user's), or when a
  person wrote on the issue why it has that priority.
- Bugs keep what `bug-triage` gave them.
- **Area and risk**: `no_risk` names the planned work nobody has judged. Write the hints in `tasks.md`, then
  `github_sync.py <root> --repo O/N --fill-labels` (Linear, Jira: the labels with the tracker's tools). An issue that has its own keeps
  it: to change one, change the label too. The second agent reads the ones about to be planned (`scrum-model.md` §Risk).

## 2. Too big

13 points or more does not fit a sprint. Split **only what this sprint or the next would take**: farther ahead the split
would be redone.

1. Parts that each leave something working and testable, at most 8 points. Never one part per layer (`prd-to-tasks` §Step 2).
2. Each acceptance criterion of the original goes to one part, and none is lost or added. A new criterion is new scope
   (`prd-from-idea/references/scope-check.md`).
3. In `tasks.md` the parts are new tasks under the original, each with the sub-bullet `Part of: <original title>`. The
   original's line stays as it is.
4. Push them, tie each to the original as its part (the adapter says how), and give the original no estimate and no sprint:
   its points are counted once, in the parts. Its text is not touched; a comment lists the parts.
5. When every part is done, close the original (`every_part_done`).

Already started: do not split it. Finish it, or agree with whoever has it. If no split holds water, it needs a decision
first: say which one.

## 3. Old ones

Untouched for 90 days, not P1, not an S1 or S2 bug, not blocked. **Never taken out without the user's answer**: they
are proposed, all in one question, each with its age and your recommendation.

> **Nel backlog ci sono 4 issue ferme da più di tre mesi. Tolgo quelle che ti segno?**
> #31 Esporta in CSV, ferma da maggio: **la toglierei**, l'ha sostituita la #58 · #40 Tema scuro, ferma da luglio: **la terrei** · …

- **Out**: the reason in a comment, closed as not planned (GitHub), Canceled (Linear), the project's own closing status
  (Jira). Its task is struck through in `tasks.md`; a whole story passes `scope-check.md` §Descope.
- **Stays**: a comment with the date (`Confirmed on 2026-12-28`), which also keeps it from being proposed for another 90 days.
- **No answer**: nothing changes, and planning goes on. Ask again before the next sprint, not before.

More than ten: propose the ten oldest.

## 4. The rest

- **Two that look alike**: read both. The same thing: propose which one stays, with the other question.
- **No estimate**: estimate the ones the sprint would take (`scrum-model.md` §Estimates).
- **Not ready**: no acceptance criterion that can be checked (`flow.md` §Ready, and done), or an open question that changes
  the work. Write the criteria from its story when the PRD has them; otherwise it is not planned, and the report says
  what is missing.

Then plan (`scrum-model.md` §Sprint planning), and report in three lines: what moved and why, what was split, what
waits for the user.
