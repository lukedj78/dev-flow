# The next sprint — planned at the start, or proposed when it is time

The user's rule (2026-12-30): from the idea to the last sprint the work goes on by itself as much as it can. **The normal case needs nothing from this page**: Setup
puts every task of `tasks.md` in its sprint, and when the work of one is done `flow.py check --apply` begins the next (`flow.md` §A sprint).
This page is for the rest: no next sprint is planned, or work was decided after the plan.

| The work | How it enters |
|---|---|
| Planned at Setup | it is in its sprint already |
| A feature born on the way | the user approves it (`prd-from-idea/references/scope-check.md`), it becomes a task and an issue; then, with the standing yes below, the first sprint that begins with room takes it. More urgent than that: the user says which sprint |
| A bug | its own way, beside the sprints: `bug-triage`, then `bug-fix`. An open one holds no sprint back, and alone it starts none |
| An idea | never by itself: the user judges it first (below) |

## When there is no next sprint

**As soon as the features of the last one are done**, whatever its last day, or two days before that day: `flow.py check` says `sprint_to_plan`.
Whoever sees it does it: the agent that merged the last issue, the morning run (`unattended.md`), a Sync. **Once for each sprint**: a proposal the
user closed is a no, and nobody writes another unless they ask.

## The standing yes

Ask once, in the project: do bugs and features already decided enter the next sprint without asking? Yes: `plan.py <root> rule --user-said "<their words>"`
writes `.github/next-sprint.json`, in a pull request **they** merge; it counts from the default branch. `--ask` goes back. No file: every sprint is proposed.

With it (`starts_alone: true`), in place of the steps 5 and 6 below: `plan.py <root> start --goal "…" --notes-file F --ideas-file F --lang it`. It creates the sprint now,
with the judged bugs and the issues that come from `tasks.md`, closes the finished one, and leaves the ideas on an issue for the user. Any other issue stays out,
as *undecided*. Only ideas: no sprint, the issue waits, and decided work that arrives later still starts one. Tell the user what began and what waits for them;
one they do not want comes out of the milestone when they say so. The building has its own yes (`feature-build`, `bug-fix`).

## The proposal (GitHub)

1. `backlog.py <root>`, then `backlog.md`. **With the user there**, do it first. **Unattended**, change nothing: what you would change
   (a priority, a split, an old one to take out) is a line in the notes, each with your recommendation.
   A `null` title is by somebody outside the project: unattended, do not open that issue, name its number.
2. `plan.py <root> propose` prints it: what the current sprint leaves open, the serious bugs outside the count, then the backlog by
   priority with what each issue waits for in front, up to what the last three sprints that had enough work finished on average. What stays out has its reason. With enough
   measured issues it also says how long the work should take (`scrum-model.md` §Real times).
3. **Read it as the user would.** Does it make one thing somebody can use? Is an issue left out only because it has no criteria or no estimate,
   when the PRD already has them? With the user there, write them and propose again. Unattended, a line in the notes.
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

## The answer

| The user says | Then |
|---|---|
| Yes | `plan.py <root> apply N --user-said "<their words>"` |
| Yes, but | the same, with `--without 12` and `--add 15`. An idea they chose is written first (`prd-from-idea/references/scope-check.md`), as an issue with criteria and estimate, then `--add` |
| No | ask what is wrong, propose again. They closed the issue: the same as no |
| Nothing | nothing starts. The morning report counts it, a Sync asks again |

**Silence is not a yes**, nor is a comment on the issue by the account the agents use too: GitHub shows the same name for both. The words are those said
to an agent, in a conversation.

`apply` creates the milestone, puts the issues in it and closes the proposal with their words. An issue of the sprint still running stays there:
`flow.py close-sprint --to` brings it over if it is not finished. A sprint with its work done is closed now, by `flow.md` §A sprint: the same yes covers it. Then, in one small pull request: the sprint in `.workflow/sprints.md`, with its
goal, dates and the issues **in the order printed** (`feature-build` follows it), and its test book (`qa-testing` §Draft).

Then the building: `feature-build` works alone only where the user turned it on. Off, say that the sprint is ready and what the first issue is.

## Linear and Jira

No script: the same steps with the tracker's tools (`linear.md`, `jira.md`), the proposal in the chat, or, in an unattended run, in one issue
labelled `sprint plan`. The next cycle or sprint gets its issues only after the yes.
