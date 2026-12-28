---
name: release-testing
description: >-
  Give a project its QA: a written test book for every sprint and every release (cases with steps and expected result), carried out by a testing agent that uses the running app as a customer would and is not the one that wrote the code. The book starts with the sprint, from the acceptance criteria, grows with every feature, and the release tests the whole application again. Then the tester explores freely. What fails goes to `bug-triage`; a failed must-pass case keeps the version from being ready. Any coding agent, any tracker, web and mobile. Triggers: "test book", "piano di test", "casi di test", "fai provare l'app", "collauda la release", "agente tester", "QA", "test plan", "test the release", "exploratory testing". Not for: automated tests in the code (`write-tests`, `rn-write-tests`), how to launch and drive the app (`app-verification`), severity (`bug-triage`), fixes (`bug-fix`), diffs (`spec-review`), publishing (`git-flow`).
---

# release-testing — the test book, and the agent that carries it out

Automated tests check what the developer thought of. This skill adds what a QA person does: decide in writing what has
to be verified, use the app to verify it, and report what is broken.

## What is tested, and when

| Level | What is checked | When | What fails |
|---|---|---|---|
| **Issue** | its acceptance criteria, on the running app | before it is closed | goes back to work, with a note on the issue. No bug: it is not finished |
| **Sprint** | the sprint's cases, plus the critical paths | before the sprint closes | a bug, through `bug-triage`. It never holds the sprint open |
| **Hotfix** | the bug's own case, plus the critical paths; not the whole book | before it goes to `main` | the hotfix waits, and is corrected |
| **Release** | the whole application: the version's cases, its sprints', every case of the product | before the version is proposed | a bug. A failed must-pass case, or an S1 or S2, stops the release |

The first line belongs to whoever does the work (`dev-flow/references/finishing-a-feature.md` §1). The others are here.
The automated tests still run on every pull request, where a red one stops the merge, and at the start of each night run on
`develop`, where each cause becomes one issue (`bug-triage/references/own-tests.md`).

**The tester is one of the two doors into the triage**; people's reports are the other, and from there a bug is a bug:

```
people ──────────────┐
the tester ──────────┴→ bug-triage → bug-fix → the tester tries it again → release or hotfix
(sprint, release,                                      │ fails
 hotfix, night)      ←─────────────────────────────────┘
```

What it finds before a release never reaches a customer. A hotfix is for what got past it, and it is tried too.

## The books

In `docs/test-book/`, in the project's language, under git:

- **`product.md`** is the whole application as it is today. `Must: yes` marks the critical paths (sign in, buy, pay),
  which every sprint runs. The rest runs at every release.
- **`sprint-7.md`** holds the cases of what one sprint brings.
- **`1.2.0.md`** is a release: `Includes: sprint-6, sprint-7`, plus the fixed bugs and what no sprint covers. A hotfix is
  a book too (`new 1.2.1 --scope hotfix`), written in a minute: the case is the steps of the bug's issue.
- **`<name>.results.json`** is what the tester saw, on which commit. Only `scripts/book.py` writes it.

No sprints here? One book per release is enough. How to write a case: `references/cases.md`.

## Pick the mode

| Now | Mode |
|---|---|
| A sprint is being planned, a feature is added and split, a requirement changed | **Draft** |
| A sprint is about to close, a version is about to be proposed, a hotfix is ready, the user asks | **Update**, then **Run** |
| A fix landed after a failed case | **Run**, only what `ready` lists |
| A version shipped | **Keep** |
| A scheduled run | `references/unattended.md` |

## Draft — before the code

```bash
python3 <skills>/release-testing/scripts/book.py new sprint-7      # also writes product.md, the first time
```

1. **From the requirements, never from the code**: the issues' acceptance criteria, the PRD stories, the screens and their
   states. An expected result read in the code passes by definition. One that is written nowhere is a question for the
   user, now, while it is cheap.
2. One line under *Contents* for each issue, and at least one case for each line.
3. On an existing project fill the critical paths in `product.md` first; the rest grows, and is complete at the first
   release.
4. Leave `Stage: draft`. Whoever develops reads it: it says what will be checked.

A feature added later adds its line and its cases, in the same turn as its issues. Tell the user in two lines what the book
covers and what it leaves out; do not wait for an approval.

## Update — before running

Read what was really built: the issues closed, the pull requests merged, the bugs fixed since the last version, and any
scope change in the PRD. Add, correct, remove; each fixed bug becomes a case, with the steps from its issue. Then
`Stage: final`, and `book.py check <name>` until it exits 0. It refuses a line with no case and no `not tested: <why>`, an
incomplete case and, for a release, a PRD story that no book mentions.

**The code differs from the requirement?** The requirement wins, and the case stays: the tester will find it. Only the
user changes what the product promises.

## Run — another agent, on the real app

**The tester is not who wrote the code**: a fresh subagent, or a new session, of any coding agent, at the **standard** level (`dev-flow/references/levels.md`). It gets
`references/tester.md`, the book's name and where the app is, and not the diff nor what you think of it. No way to start
one: say so, and do not run it in its place unless the user accepts that.

1. **The build.** Local or preview, with test accounts and payments in test mode, **never production**. How to start it
   and drive it: the project's `verify-<app>` manual (`app-verification`); without one, create it first, or outside
   dev-flow use what the project documents. Know its commit: results belong to it.
2. **The cases**, `book.py list <name>`, critical paths first. Each ends in `pass`, `fail` or `blocked`.
3. **What fails** is filed through `bug-triage` §Report, with the key `test-book/<case id>` and **no severity**: a tester that
   judges its own finding is judged by nobody. It works on the project's tracker, whichever it is.
4. **Then it explores**, off the book: empty cart, back button, wrong data, double tap, small phone. Areas and limits are in
   `references/tester.md`. What it finds is filed the same way.
5. **The answer** is `book.py ready <name>`: exit 0, or what is missing.

Then triage what was filed, in the same sitting: what the exploration found is listed by `ready` but judged only there. Commit
the results file with the book. **Not yet, on public code, when a failed case says `private`**: with the case's title it tells
everyone where the hole is. It goes in once the fix is published.

**After the fixes, the tester tries each one again**, on a build that has them: the failed cases (`ready` lists them), and for
what the exploration found, the steps of its issue. Closed is what the fixer says; fixed is what the tester sees. The issue
that still fails is **reopened**, never opened a second time (`references/tester.md`, *Trying a fix again*), and the round
starts over.

## When something fails before a release

| | |
|---|---|
| A must-pass case, an S1 or an S2 | the release waits. `bug-fix` fixes it on the line being released (`fix/…` from the release branch if it exists), the tester runs again what `ready` lists |
| Anything else | does not wait: it stays in the backlog, goes among the known problems in the proposal and in the release notes |
| The user wants to ship anyway | their choice: it is recorded in the release pull request (`git-flow/references/release-readiness.md`) |

`ready` asks for the must-pass cases again after any change of the code, because a fix can break something else. The
others keep the answer they had on this version. A case that fails and then passes on the same code stays failed: it is
an intermittent bug. **Never turn a failure green by editing the case**, or by making it `Must: no`: only the user does that.

## Keep — after a release

- Copy to `product.md` the sprints' cases that will still matter, and correct those the version changed. Old books stay as
  they are: they are the record.
- A case that is run every time is asking to be automated: propose it to `write-tests` or `rn-write-tests`. When the test
  is in CI, the case leaves the book, unless it is a critical path.
- What the exploration found, and **every bug that reached production**, become cases of `product.md`: it got past the book
  once.

## Contract

Writes `docs/test-book/` in the project and issues on the tracker; the files go in with a pull request, like any change.
Reads `.workflow/PRD.md` and `meta.json#tracker` when they exist, and works without them. One `history` entry per run,
through `dev-flow/scripts/update_meta.py append-history`. Never changes `phase`. It touches no code.

Runs of its own accord, at night, need the user's yes in each project: `references/unattended.md`.

## Reference files

- `references/cases.md`: writing a case, and which ones to write.
- `references/tester.md`: the brief for the testing agent.
- `references/unattended.md`: the night run.
