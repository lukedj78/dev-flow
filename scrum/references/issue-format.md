# The project's own issue format

Every project writes its issues its own way, and decides it **once**: four questions, two samples, one file,
`.workflow/issue-format.md`. From then on nobody asks again. Every skill that writes an issue reads that file first;
without it, `issue-standard.md` is the format for tasks and `bug-triage` §Report for bugs.

## When

- **Setup**, before the bodies are written (step 5). **Adopt**: the same, starting from the issues already there.
- **Sync**, only when it is about to write a body and the file is missing.
- The user says the issues are wrong, too long or missing something: change the file, show one sample again.

## 1. Read before asking

Do not ask what the project already says:

| Signal | What it settles |
|---|---|
| An issue the user has already approved or praised | the task format: **derive the file from it and ask nothing about tasks** |
| `.github/ISSUE_TEMPLATE/` (or `.gitlab/`, a Jira or Linear template) | those headings win over ours |
| The language of `PRD.md` and `tasks.md` | the language of the issues |
| The PRD's constraints: several languages, personal data, permissions, an agent, a UI | the lines of *Done for verification* (table below) |
| The repository is public | no customer names, no internal links, no end user's data, no quoted words of the user |

## 2. Ask what is left, in one go

One `AskUserQuestion` with at most these four, the recommended option first. Drop each one the signals answered.

1. **Quanto deve dire una issue?** *Completa*: carries the decisions with their sources, so whoever picks it up opens
   nothing else (recommended when agents or several people do the work). *Breve*: what to do, acceptance criteria,
   dependencies. *Come una che ti piace*: the user gives a link and the format is derived from it.
2. **Che cosa non deve mancare in ogni issue di questo progetto?** Several answers allowed; offer only what the PRD
   makes plausible: the screens, the files likely touched, the texts in every language, who may see the data, how to
   try it by hand.
3. **Quando una issue è finita?** Several answers allowed: tests green in CI, a second review of the diff, the screen
   approved before the code, tried by hand. Say where: on the preview only if the host has been seen
   to make one for these branches (Vercel Hobby with a private repository may refuse an agent's), otherwise on the production build run locally.
4. **Che cosa serve sapere di un bug, in questo prodotto?** On top of the fixed fields below: device and browser, the
   app's version and store, the kind of account, the language, the order or request id.

**Nobody to ask** (an autonomous run): take *Completa* and the lines the PRD implies, write the file with
`Status: assumed`, and list it among the assumptions. The first time the user is there, show the samples.

## 3. Show two samples, then save

Write one real task and one bug in the chosen format and get one yes for both. This is Setup's sample: there is no
second one. Then save the file, commit it with the project, and write the rest without stopping.

A bug sample made up for the occasion is labelled as an example and is **not** created on the tracker.

## The file

Copy this, keep the headings in the project's language, delete what the answers excluded:

````markdown
# Issue format

Status: approved | assumed · <date> · sample: <link to the approved issue>
Language: <it> · Detail: <full | short> · Repository: <public | private>

## Task

**Da dove arriva:** <the PRD story, or the approved idea with its date and issue; linked>

<one intro line: sprint, priority, epic, story, why it matters>

**Cosa fare:** <one to three sentences>
Riferimento: <link to the task line, pinned to a commit>

## Cosa è stato deciso
- **<topic>** — <decision> (<pinned link>)

## Criteri di accettazione
- [ ] <something a person can check>

## File probabilmente coinvolti
## Dipendenze
Prima: … Dopo: …

## Schermate coinvolte

## Fatto per la verifica
- [ ] <the lines chosen for this project>

Stima: <hours, points>. Fonti: <files>.

## Bug

**Da dove arriva:** <written by `triage.py file --from`: which test, which work, or which kind of person; never who>

**Passi:** 1. … 2. …
**Atteso:** …
**Osservato:** …
**Prove:** <log lines, a screenshot, the request_id; redacted>
**Versione o commit:** …
**Dove:** <production, preview, local; the page>
**In questo progetto anche:** <the fields from question 4>
````

*Short* keeps *Da dove arriva*, the intro line, *Cosa fare*, *Criteri di accettazione*, *Dipendenze* and the estimate. The rules for
filling each heading (pinned links, checked line numbers, proposals labelled as such) are in `issue-standard.md` and
hold for both.

### Lines for *Done for verification*

| The project has | Line |
|---|---|
| any code | criteria checked and tests green in CI; `spec-review` on the diff |
| a UI | the board approved before the code; primitives only |
| more than one language | the texts in each language, named |
| accounts or personal data | someone without the right gets a refusal, tried |
| a database | the migration runs on a copy with data in it |
| an agent | eval green, identity taken from the session |

## Bugs: what cannot be changed here

`bug-triage` owns the bug. A project **adds** fields, it never removes the fixed ones: where it comes from, steps, expected, observed,
evidence, version or commit, where. Severity, priority and lane are **not** in the body: the triage decides them and
writes them as labels, so a report that claims one is ignored. An end user's personal data never goes in.

## People who open issues by hand on GitHub

Only if the user says they do: copy the *Bug* section into `.github/ISSUE_TEMPLATE/bug.md`, with a front matter of
`name`, `about` and `labels: bug` (the repository's own bug label), so that a hand-written bug enters the same queue.
Copies drift: when the format changes, change both.
