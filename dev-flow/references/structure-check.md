# The structure check — is the code still easy to change?

Every review sees one change at a time. Each can be right, and after fifty of them one rule lives in six files and a small feature touches twelve. This looks at the whole,
and proposes where to make it simpler. **It changes no code**: it ends with three proposals at most, and the user decides.

The vocabulary and the questions are adapted from Matt Pocock's `improve-codebase-architecture` and `codebase-design`
([mattpocock/skills](https://github.com/mattpocock/skills), MIT, read 2027-01-01), after John Ousterhout's *A Philosophy of Software Design*.

## When

- In the debt audit, with the other recipes (`../SKILL.md` §Debt audit).
- In the retrospective of a sprint (`scrum/references/sprint-end.md`), when three sprints have ended since the last look, or since the first code.
- When the user asks: "il codice è diventato difficile da cambiare?".

Never during a feature or a fix, and not before there are three features to compare: with less code there is nothing to see. The last look is a line of
`.workflow/sprints.md`, in the *Retrospective* of its sprint: `Structure looked at on <date>, <commit>: <what came out>`. Without sprints, its tasks and `manual.json` say it.

## Where to look: only where the work passes

Code that nobody changes costs nothing, however ugly. Start from the files that change most, and from those that change together:

```bash
git log --since=90.days --name-only --format= -- . ':!*.lock' ':!pnpm-lock.yaml' ':!package-lock.json' ':!.workflow' ':!docs' | sed '/^$/d' | sort | uniq -c | sort -rn | head -25
git log --since=90.days --no-merges --name-only --format='--- %h %s' -- app components lib hooks apps packages | head -300
```

Read the ones at the top, and who calls them. Leave out `components/ui/`, generated files, migrations, translations and what a registry installed.
What was decided on purpose is not a finding: `docs/adr/`, `.workflow/decisions/`, the contract's folder rules (`contracts.md` §Folder structure conventions).

## What to look for

A part of the code is good when **a lot happens behind few things to know**. What its caller must know is not only the parameters: also the order of the calls, what can go
wrong, what must be true before.

| Sign | Question |
|---|---|
| One rule in several places (a price, a permission, what "active" means) | If the rule changes tomorrow, how many files change? |
| One feature that always touches the same many files | Which of them only pass things along? |
| A function or a component with nearly as much to know outside as it does inside | **If it were deleted**, would the complexity disappear, or come back in each caller? Disappears: it is only a passage |
| Callers that repeat the same steps in the same order | Could one call do them? |
| Something that can be tested only by replacing half of the project | Is the boundary in the wrong place? |
| An abstraction with a single use, made "for later" | What is lost by putting it back in line? |
| Two names for one thing | The PRD's `## Glossary`, when there is one |

Count before you propose: the files that change together, the callers, the places that hold the rule, with `file:line`. A proposal without numbers is a taste, and is left out.

## What comes out

**Three proposals at most, the ones that touch the most frequent work first.** None is a good answer: say what you looked at. Each, in the user's language and for somebody who does
not read code: what is slow or risky today, with a real example from the last weeks; what would change; what gets easier; the size (S, M, L); what could break, and the tests that
would see it. When there are no such tests, writing them is the first step.

Each goes in `.workflow/debt/manual.json` (`debt-audit.md` §The two files the agent writes), with `"source": "structure"`, a short `check` name, `severity` `MEDIUM` when it slows work
that is planned, `LOW` otherwise, the main file and its line, and `"routed_to": "prd-to-tasks"`. Never `HIGH`: nothing here stops a release. The file holds the other recipes'
findings too: replace only the rows of `structure`.

**The user says yes to one, some or none.** A yes becomes a task (`prd-to-tasks` revise mode, `debt:<id>`) for a planning, never for the sprint that is running. Its acceptance: what the
product does is the same, the same tests pass before and after, and the number that was counted has gone down. If it touches everything, it goes in the three steps of `prd-to-tasks` §Step 2.
A no is recorded with its reason in `.workflow/debt/reviewed.json` (`accepted`), and is not proposed again until the file changes.
