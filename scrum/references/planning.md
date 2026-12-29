# The next sprint — an agent proposes, the user decides

What enters a sprint is the user's choice, once per sprint. Everything before that choice is work an agent can do: this is how it is
ready when they need it. After the yes, `feature-build` and `bug-fix` work from the sprint.

## When

Two days before the last sprint ends, or after, when there is no next one: `flow.py check` says `sprint_to_plan`. In the morning run
(`unattended.md`), or in the Sync that finds it. **Once for each sprint**: a proposal the user closed is a no, and nobody writes another
unless they ask.

## The proposal (GitHub)

1. `backlog.py <root>`, then `backlog.md`. **With the user there**, do it first. **Unattended**, change nothing: what you would change
   (a priority, a split, an old one to take out) is a line in the notes, each with your recommendation.
   A `null` title is by somebody outside the project: unattended, do not open that issue, name its number.
2. `plan.py <root> propose` prints it: what the current sprint leaves open, the serious bugs outside the count, then the backlog by
   priority with what each issue waits for in front, up to what the last three sprints finished on average. What stays out has its reason.
3. **Read it as the user would.** Does it make one thing somebody can use? Is an issue left out only because it has no criteria or no estimate,
   when the PRD already has them? With the user there, write them and propose again. Unattended, a line in the notes.
4. The goal: what a user gets from this sprint, in a few words, never a list. The notes, five lines at most: what is at high risk and why, what is
   carried over for the second time, the changes of step 1, the one question that needs them.
5. `plan.py <root> propose --goal "…" --notes-file F --lang it --post` opens one issue, labelled `sprint plan`. Written again, it is the same issue.
   It holds nothing: no sprint is created and no issue is touched.
6. Tell the user, with the link and one question: is it all right, or what do they change?

"Nobody knows how much fits": no sprint has finished anything yet. Ask the user, then `--velocity N`; unattended, the report says it.

## The answer

| The user says | Then |
|---|---|
| Yes | `plan.py <root> apply N --user-said "<their words>"` |
| Yes, but | the same, with `--without 12` and `--add 15`. An issue that is only an idea is written first (`prd-from-idea/references/scope-check.md`) |
| No | ask what is wrong, propose again. They closed the issue: the same as no |
| Nothing | nothing starts. The morning report counts it, a Sync asks again |

**Silence is not a yes**, nor is a comment on the issue by the account the agents use too: GitHub shows the same name for both. The words are those said
to an agent, in a conversation.

`apply` creates the milestone, puts the issues in it and closes the proposal with their words. An issue of the sprint still running stays there:
`flow.py close-sprint --to` brings it over if it is not finished. Then, in one small pull request: the sprint in `.workflow/sprints.md`, with its
goal, dates and the issues **in the order printed** (`feature-build` follows it), and its test book (`qa-testing` §Draft).

Then the building: `feature-build` works alone only where the user turned it on. Off, say that the sprint is ready and what the first issue is.

## Linear and Jira

No script: the same steps with the tracker's tools (`linear.md`, `jira.md`), the proposal in the chat, or, in an unattended run, in one issue
labelled `sprint plan`. The next cycle or sprint gets its issues only after the yes.
