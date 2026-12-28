# The labels, and what each one means

An issue shows where it is without opening it. The repository's own spelling wins (`severity::3`, `P2`, `area/cart`…), then
`meta.json#scrum`, then the names below, created when missing. On Jira, with no space: `kind:data`.

| Label | Means | Who moves it on |
|---|---|---|
| `triage: in progress` | an agent is examining it now | off by itself at the end; `tidy` removes one left by a run that died |
| `triage: needs info` | the reporter was asked one question | the reporter; closed after 20 days |
| `triage: to confirm` | only the user can decide, the question is in the comment | the user: an answer, or removing the label for "as you propose" |
| `question` | not a bug, a question | the agent, from the documents; the user when nothing is written |
| `severity: S1`…`S4` | how broken it is | — |
| `priority: P0`…`P3` | how soon | — |
| `kind: …` | what sort of bug (below) | — |
| `area: …` | which part of the app | — |
| `fix: in progress` | an agent is fixing it | that agent, or the next run of the fixes |
| `fix: paused` | with `fix: in progress`: asked to make room for a more urgent one. Alone: stopped, with its branch in the comment | the next run of the fixes, when there is a place |
| `fix: second try` | one agent gave up, another one starts from its notes | the next run of the fixes |
| `duplicate` | same bug as another issue | closed once a second agent agrees |

## The kind: one, the first that fits

| | The bug |
|---|---|
| `security` | somebody can see or do what they should not |
| `data` | something is lost, or saved or computed wrong: a total, a date, a stock count |
| `performance` | right, but slow, or it wears the server out |
| `interface` | it works, but it looks, reads or answers badly: layout, copy, keyboard, screen reader |
| `function` | something does not do what it should. Everything else |

Judge the effect on the user, not where the wrong line is: a total wrong because of a rounding in a component is `data`.

**`security` starts the light review of `app-security`** on the files the hole goes through, once: the same mistake is often made
twice. What it finds is filed with `file --security --key audit/<id>`, and an `audit/` bug starts no other review.
Only on public code, where the label would tell everyone, `apply` refuses it on a hole that users have: `references/security.md`.

## The area: at most one

The names are the project's: `--area` takes one that exists and refuses a new one with the list, so that `cart` and `basket`
do not split the count. `--new-area` when none fits. Name it as the users of the app would, one or two words, in the project's
language: the pages and stories of the PRD are the place to look. About ten are enough. A bug that hits the whole app has none.

`report` ends with how many bugs each kind and area had in the last 30 days; on the tracker the same comes from filtering by label.
Bugs triaged before these labels: `label N --kind data --area cart`, closed ones too.
