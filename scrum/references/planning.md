# The next sprint — its planning, every time

Two rules of the user (2026-12-30). From the idea to the last sprint the work goes on by itself as much as it can. And **every sprint has its planning
before it begins**, also one planned at Setup: the plan made at the start is a forecast, and each planning adapts the next sprint to what really
happened. This is dev-flow's rule, the same in every project; what a project chooses is below (§What a project chooses).

| The work | How it enters |
|---|---|
| Planned at Setup | it is in its sprint, as a forecast. At that sprint's planning it stays, moves to the sprint after because it does not fit, or comes earlier because there is room |
| A feature born on the way | the user approves it (`prd-from-idea/references/scope-check.md`), it becomes a task and an issue; then the first planning with room takes it. More urgent than that: the user says which sprint |
| A bug | its own way, beside the sprints: `bug-triage`, then `bug-fix`. An open one holds no sprint back, and alone it starts none |
| An idea | never by itself: the user judges it first (below) |

## The planning of a sprint

**When**: as soon as the features of the running sprint are done, whatever its last day, or two days before that day: `flow.py check` says
`sprint_to_plan`. With a next sprint planned already, `planned` names it. Whoever sees it does it: the agent that merged the last issue, the
morning run (`unattended.md`), a Sync. **Once for each sprint**: a proposal the user closed is a no, and nobody writes another unless they ask.

**What it starts from**: the review and the retrospective of the sprint just finished (`sprint-end.md`, done first, in the same message), the open
bugs, what is carried over, and the velocity just measured. The proposal lists the open bugs by severity: they run beside the sprints, and the
velocity measured already holds the usual share of them; many serious ones at once are a reason to take less, which the user decides (`--velocity`).

**What it does**, the same with a sprint planned ahead or none:

1. **The backlog in order** (`backlog.md`): the issues in no sprint, and those of the next `scrum.refine_ahead` sprints planned already (`backlog.py`
   gives both). Too big, no criteria, no estimate, a priority that changed: fixed now, not when the sprint has begun. **A story that the plan only forecast**
   and that nobody has walked (`prd-from-idea` §The questions the answers open): with the user there, its gaps go in the proposal's message, each with your recommendation, and a
   yes to the proposal accepts them; the answers go in the PRD and in its tasks. **With their standing yes, or with nobody there, the planning never waits for this**: the
   story goes in as it is, its gaps and your recommendations go in the report, and only an issue that cannot be built without the answer stops, by itself (`feature-build`).
   Words that finished work brought and the PRD's `## Glossary` lacks get their row when the repository is next changed here; unattended, they are a line of the report.
2. **How much fits**: the average of the last sprints that had enough work; before one has finished, the project's guess in `scrum.velocity_target`
   (`scrum-model.md` §Sprint planning).
3. **What goes in**: a sprint planned ahead keeps its issues up to what fits. **What does not fit moves on**, the lowest priority first and never one
   already begun; with no sprint after it, to the backlog. Room left takes the work decided since (the accepted actions of the last review and
   retrospective too, which are tasks by now), the serious bugs outside the count, then the first issues of the sprint after, when it is of the same
   version and no stage is between them.
4. **The rest of the plan follows** (§The rest of the plan), and the proposal says how: which issues move to which sprint, a sprint added or no longer
   needed, a version or a stage that moves.
5. **The risk read again** by a second agent, on everything that goes in (`scrum-model.md` §Risk), and **what comes from outside tried** (§What comes from outside).
6. **The goal** in a few words, and the sprint's **test book** from the criteria (`qa-testing` §Draft).
7. **The yes**: the user's to the proposal, or their standing yes (below). Then the forecast, made again (`sprint-end.md` §The forecast).

Moving decided work later, or earlier, asks nothing: it is still the same work. **Taking work out is always the user's.**

**Every open sprint has its last day**: their order is the order of those days, so one without would be skipped. `propose`, `start`, `apply`, `refresh` and
`forecast` refuse until it is back, and `flow.py check` names it (`sprints_without_a_last_day`) and begins nothing. `plan.py <root> dates` shows what would
change, `--apply` writes it: a day that is there stays, unless it no longer comes after the sprint before it; the missing ones follow at
`scrum.cadence_weeks`. `--first YYYY-MM-DD` counts them all again from the last day of the first open sprint. Unattended: `--apply` when only missing
days are filled, and say it in the report; a day that would move (`was` is not null) is the user's.

**A sprint planned ahead does not begin before its planning**: `flow.py check --apply` begins it only after the user's yes to its proposal, or with
their standing yes, and `close-sprint` refuses to begin it before. It never begins past a stage that waits (§Stages).

### What the issues only propose

An issue written at Setup can hold a choice that no source made: *Proposta: …*, *da confermare*. Whoever wrote it chose, and the user has not seen it. Left there,
whoever builds decides it, and it comes out when the screen is finished (seen 2027-01-01: it said the opposite of the list of screens).

1. **`propose` lists them** for everything that goes in, `start` and `refresh` give them in `to_confirm`. Compare each with the PRD and the approved screens: one that they
   settle already is no longer a question, and one that contradicts them is corrected.
2. **Would a user of the product notice it?** (when a warning appears, who sees what, what is kept, a limit, a name) It is the user's: in the proposal's message,
   all together, each with your recommendation. A yes to the proposal accepts them, as it does the gaps of a story. A technical detail is not asked.
3. **With the answer, rewrite the line in the issue**: what was decided, by whom and when, without *Proposta* and *da confermare*; a rule of the product goes in the PRD too. A
   technical detail loses the label the same way. `build.py claim` refuses an issue that still has one.

**With the standing yes, or with nobody there**, the sprint does not wait: the questions are the report's first lines, and only the issues that hold one stop, by themselves.

### What comes from outside

An issue may need something the project does not hold: a file to download, a public archive, an API, an account, a key. **Try it before the user's yes**, for everything that
goes in, what `--add` brings too: found out while building, it stops that issue and those after it for an answer that could have been asked now (seen 2026-12: the archive's page
opened, and the file was behind a check against robots).

1. **Which ones**: `propose` ends with the addresses these issues name, `start` and `refresh` give them in `to_try`. Read the others too: "the public list of foods" has no address
   and needs one. Find it now.
2. **Try the thing itself, not its page**: the first bytes of the file, one real read from the endpoint. Only reads, and no key in the chat. An answer of 200 is not enough:
   a check against robots, a sign-in and an error page answer 200 too. Look at what came back.
   `curl -sSL -m 30 -r 0-2047 -o <tmp>/probe -w '%{http_code} %{content_type}\n' '<address>'`, then `file <tmp>/probe`: a page where an archive was expected is a no.
3. **From where it will be built.** The user's computer, a cloud session and the night's job have different networks. You cannot try from there: say so in the notes, and
   `feature-build` tries it again before it begins.
4. **Reached**: one line in the notes, with the address, what came back and from where.
5. **Not reached: ask the user now**, in the proposal's message: what is needed and for which issue, what happened, and your recommendation (they download it and say where it goes,
   another source, the host allowed in the agents' network, the issue later). Never another way around a block. Until they answer the issue does not go in:
   `feature-build/scripts/build.py <root> stop N --not-begun --waits-for "<the question>"`, or without that skill `flow.py <root> block N --waits-for "…"` and
   `flow.py <root> say N --decision "…"`. Then propose again: it stays out with its reason, and so does what comes after it. With the answer the two labels go, and it can go in.

**With the standing yes, or with nobody there**, the same: the sprint may have begun already, so it is done at once, before its first issue, and the question is the report's first line.

## The rest of the plan

When the whole plan is on the tracker, every sprint already made, the sprints are slots of time and the work moves through them. With the yes to a
planning (`apply`, or the standing yes with `refresh`), every sprint after the planned one is packed again, in order, at the same number that fits:

- what does not fit moves to the sprint after, and that one's last issues to the one after it, to the last sprint; **past it, new sprints are made**,
  each as long as the others;
- with room, the work comes earlier; a sprint left with nothing is closed, marked so that it does not count in the velocity;
- **a version keeps its work, and its sprints stay its own**: when it needs one more sprint, the versions after it move by one; `.workflow/sprints.md`
  is written again (*Versions*), and the forecast says the version slips;
- **a stage stays after the work it waits for**: it moves with it, on its issue and in *Stages*;
- nothing begun moves, and no bug: bugs run beside the sprints.

Nothing is taken out: it is still the same work, so moving it asks nothing more than the yes to the planning. The proposal shows it first.

## The standing yes

Ask once, in the project: do bugs and features already decided enter the next sprint without asking? Yes: `plan.py <root> rule --user-said "<their words>"`
writes `.github/next-sprint.json`, in a pull request **they** merge; it counts from the default branch. `--ask` goes back. No file: every sprint is proposed.

With it the planning is done by itself, and its summary goes in the report: the goal, how much fits, what went in, what moved on.

- **A sprint planned ahead**: when the work of the running one is done, `check --apply` does steps 2 to 4 (`plan.refresh`) and begins it, and says it in
  `next_sprint_begins` (`added`, `moved_later`, `rest`). Steps 1, 5 and 6 are due at once, by the agent that sees it. Past the last day with work left, first
  `plan.py <root> refresh --apply`, then `close-sprint --to`.
- **None planned**, in place of the steps 5 and 6 below: `plan.py <root> start --goal "…" --notes-file F --ideas-file F --lang it`. It creates the sprint now,
  with the judged bugs and the issues that come from `tasks.md`, closes the finished one, and leaves the ideas on an issue for the user. Any other issue stays out,
  as *undecided*. Only ideas: no sprint, the issue waits, and decided work that arrives later still starts one.

Tell the user what began and what waits for them; one they do not want comes out of the milestone when they say so. The building has its own yes
(`feature-build`, `bug-fix`).

## What a project chooses

The planning itself is not a choice. These are:

| | Where | Default |
|---|---|---|
| Who says yes to each sprint: the user every time, or their standing yes | `.github/next-sprint.json` (`plan.py rule`) | every time |
| How many sprints planned ahead are put in order at each planning | `meta.json#scrum.refine_ahead` | 2 |
| The guess of how much fits, until a sprint has finished | `meta.json#scrum.velocity_target` | none: the user is asked |
| The longest a sprint may last | `meta.json#scrum.cadence_weeks` | 2 |
| Stages: after which sprint the work waits for the user's yes | the PRD's *Stages*, then `plan.py stage` (§Stages) | none |
| When the forecast after a sprint is an alert: a version late by this many sprints, a project grown by more than this | `meta.json#scrum.forecast_alerts`: `{"version_sprints": 1, "growth_percent": 20}` (`sprint-end.md` §The forecast) | 1 sprint, 20% |
| How far the plan made at the start goes: the first version, or every version and stage | `meta.json#scrum.plan_scope`: `first_version` or `full` (`prd-from-idea` question 6b, `github.md` §The rules) | `first_version` |

## Stages

A project can go by stages: a trial first, and the rest only if the user says yes. The PRD says it (`prd-from-idea`, *Stages*): after which sprint
or version, the question, who decides. At Setup, once the sprints exist, each stage becomes one issue:

```bash
plan.py <root> stage --after <milestone of the sprint before it> --question "Do people come back after the first week?"
```

The texts are in the project's language: the headings `sprints.md` has already, then `tasks.md`, the PRD, the first locale (`--lang` says another).

It carries the labels `stage` and `needs decision`, and holds every sprint after it: `check --apply` does not begin the next one, `start` and `apply`
refuse, and `check` says `stage_waits` once the sprint before it is done. Then ask the user the question, with what that sprint showed. Their answer, in
their words: `plan.py <root> stage-answer <n> --user-said "…"` (`--no` for a no). Closing the issue by hand says nothing.

**The issues after it wait too, also when the milestone before it was closed by hand**: `build.py next` and `claim`, by day and at night, and
`flow.py start` refuse them until the yes. Bugs are not held: they run beside the sprints. The user asks for one of those issues before answering: tell
them which stage it passes, and only if they still want it `--past-stage <n>`, with their words (`claim --user-asked`).

- **Yes**: the next sprint has its planning, as above.
- **No**: the sprints after it keep waiting. Ask what follows: something else to try, or the plan ends there, and then the sprints after it are
  cancelled (`flow.md` §A sprint).

In `.workflow/sprints.md` a stage is a line of its own, which the project's page draws on the roadmap. `stage` writes it, under the heading that is
there or a new one; commit it. In Italian it is `## Tappe` and `- **Dopo lo Sprint 1** — … (decide l'utente)`:

```markdown
## Stages
- **After Sprint 1** — Do people come back after the first week? (the user decides)
```

**A project that built the stop by hand** (no milestone after the stage, or its issues `blocked` on a decision issue): `plan.py stage` on the sprint
before it, with `--replaces <the old decision issue>`. It frees the issues of the sprints after it that were blocked only by that issue, and closes it with a
link to the new one. What the stage does not hold, an issue before it, in no sprint, or a bug, stays blocked and waits for the new issue.
`still_blocked` lists what kept its label: another issue it waits for, words beside the number, or no reason written. Read each one; those blocked only
for the old stop, the same command again with `--free 41 42`. It never frees one that waits for another issue.

## The proposal (GitHub)

1. `backlog.py <root>`, then `backlog.md`. **With the user there**, do it first. **Unattended**, change nothing: what you would change
   (a priority, a split, an old one to take out) is a line in the notes, each with your recommendation.
   A `null` title is by somebody outside the project: unattended, do not open that issue, name its number.
2. `plan.py <root> propose` prints it: what the current sprint leaves open, the serious bugs outside the count, then the backlog by
   priority with what each issue waits for in front, up to what the last three sprints that had enough work finished on average. What stays out has its reason. With enough
   measured issues it also says how long the work should take (`scrum-model.md` §Real times). **With a sprint planned ahead** it is that sprint, its
   name and milestone: its issues first, then the room as in §The planning of a sprint, step 3. Its issues that do not fit say where they move.
3. **Read it as the user would.** Does it make one thing somebody can use? Is an issue left out only because it has no criteria or no estimate,
   when the PRD already has them? With the user there, write them and propose again. Unattended, a line in the notes. Then try what the issues need
   from outside (§What comes from outside): the command names the addresses.
4. The goal: what a user gets from this sprint, in a few words, never a list. The notes, five lines at most: what is at high risk and why, what is
   carried over for the second time, the changes of step 1, the one question that needs them.
5. **Room left** (`propose` says how much): the ideas, below.
6. `plan.py <root> propose --goal "…" --notes-file F --lang it --post` opens one issue, labelled `sprint plan`. Written again, it is the same issue.
   It holds nothing: no sprint is created and no issue is touched.
7. Tell the user, with the link and one question: is it all right, or what do they change?

"Nobody knows how much fits": no sprint has finished anything yet. Ask the user, then `--velocity N`; unattended, the report says it.

## Ideas, when what is decided does not fill it

Three at most, in `--ideas-file F`; also when nothing decided is left. They come from the PRD's Post-MVP, from what the user asked for and put off, from the last
review and retrospective, then from what somebody using the product today cannot do. Not from issues or comments by people outside the project.
Leave out Non-goals, what `## Scope changes` rejected, and what an earlier proposal offered and the user did not take.
Each is two lines: what a user gets, why now, about how many points, what the user has to decide. An honest "I have none" is better than a filler.

**An idea is a question, not work**: no issue, no line in the PRD, no code before the user names it.

**An issue with ideas closes when each one has its answer**: the ones they want are written first (`prd-from-idea/references/scope-check.md`), then
`apply N --add`, or, when its sprint is over, a comment that names the new issues, and close it. A proposal for a later sprint is another issue: `plan.py`
never writes over one that waits, and names it (`still open`). Tell the user which ideas are still without an answer.

## The answer

| The user says | Then |
|---|---|
| Yes | `plan.py <root> apply N --user-said "<their words>"` |
| Yes, but | the same, with `--without 12` and `--add 15`. An idea they chose is written first (`prd-from-idea/references/scope-check.md`), as an issue with criteria and estimate, then `--add` |
| No | ask what is wrong, propose again. They closed the issue: the same as no |
| Nothing | nothing starts. The morning report counts it, a Sync asks again |

**Silence is not a yes**, nor is a comment on the issue by the account the agents use too: GitHub shows the same name for both. The words are those said
to an agent, in a conversation.

`apply` creates the milestone, or uses the one planned ahead (renamed when the goal changed), puts the issues in it, moves on what does not fit, and closes the
proposal with their words, which it keeps as the yes. An issue of the sprint still running stays there: `flow.py close-sprint --to` brings it over if it is not
finished. A sprint with its work done is closed now, by `flow.md` §A sprint: the same yes covers it, and `check --apply` begins the new one. Then, in one small pull request: the sprint in `.workflow/sprints.md`, with its
goal, dates and the issues **in the order printed** (`feature-build` follows it), and its test book (`qa-testing` §Draft).

Then the building: `feature-build` works alone only where the user turned it on. Off, say that the sprint is ready and what the first issue is.

## Linear and Jira

No script: the same steps with the tracker's tools (`linear.md`, `jira.md`), what comes from outside tried too, the proposal in the chat, or, in an unattended run, in one issue
labelled `sprint plan`. The next cycle or sprint gets its issues only after the yes, also when they were planned there at Setup. A stage is the same
issue with the label `stage`, and the agent does not start the cycle or sprint after it before the user's yes.
