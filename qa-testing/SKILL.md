---
name: qa-testing
description: >-
  Give a project its QA, in layers: a testing agent that did not write the code uses the running app as a customer would, on every finished task or fix (what fails goes back), on each sprint, on one area or feature when asked, and on the whole application before a release and every two weeks. It follows a written test book (cases with steps and expected result) that starts from the acceptance criteria and grows with every feature, then explores freely. What fails goes to `bug-triage`; a failed must-pass case keeps the version from being ready. Any coding agent, any tracker, web and mobile. Triggers: "test book", "piano di test", "casi di test", "fai provare l'app", "collauda la release", "prova solo il carrello", "agente tester", "QA", "test plan", "test the release", "exploratory testing". Not for: automated tests in the code (`write-tests`, `rn-write-tests`), how to launch and drive the app (`app-verification`), severity (`bug-triage`), fixes (`bug-fix`), diffs (`spec-review`), publishing (`git-flow`).
---

# qa-testing — the test book, and the agent that carries it out

Automated tests check what the developer thought of. This skill adds what a QA person does: decide in writing what has
to be verified, use the app to verify it, and report what is broken.

## What is tested, and when

In layers, like an onion: the smallest one that covers what changed, and a wider one when it finds something serious. The
rule is the user's (2026-12-28).

| Layer | What the tester tries | When | What fails |
|---|---|---|---|
| **1. One issue** | the acceptance criteria of a task, the steps of a fixed bug. Nothing else | each time one is finished, inside the sprint | **that same issue goes back to work**, with what was seen. No new bug |
| **2. One area, or one feature** | its cases, plus the critical paths that go through it | when the user asks ("only the cart"), or layer 1 found something serious | a bug, through `bug-triage` |
| **3. The sprint** | the sprint's cases, plus the critical paths | before the sprint closes | a bug. It never holds the sprint open |
| **4. Everything** | the whole application: every case of the product, of the version and of its sprints | before every release; every two weeks when none came out | a bug. Before a release, a failed must-pass case, or an S1 or S2, stops it |
| **Hotfix** | the bug's own case, plus the critical paths; not the whole book | before it goes to `main` | the hotfix waits, and is corrected |

**Widen** to the next layer when what failed breaks a critical path, or the triage calls it S1 or S2: something that serious
has rarely broken alone. One step at a time, and say so to the user in a line, with why.

Whoever does the work still tries each criterion before the merge (`dev-flow/references/finishing-a-feature.md` §1): layer 1
is the second pair of eyes, and does not replace the first.
The automated tests still run on every pull request, where a red one stops the merge, and at the start of each night run on
`develop`, where each cause becomes one issue (`bug-triage/references/own-tests.md`).

**The tester is one of the two doors into the triage**; people's reports are the other, and from there a bug is a bug:

```
people ──────────────┐
the tester ──────────┴→ bug-triage → bug-fix → the tester tries it again (layer 1) → release or hotfix
(layers 2, 3, 4,                 ↑                     │ fails: the same issue, reopened
 hotfix, night)                  └─────────────────────┘
```

What it finds before a release never reaches a customer. A hotfix is for what got past it, and it is tried too.

## The books

In `docs/test-book/`, in the project's language, under git:

- **`product.md`** is the whole application as it is today. `Must: yes` marks the critical paths (sign in, buy, pay),
  which every sprint runs. The rest runs in every full run. `Area:` on a case is what lets one part be tried alone, and
  `Full run: every 14 days without a release` near the top is how often everything is: a number the user can change, or `never`.
- **`sprint-7.md`** holds the cases of what one sprint brings.
- **`1.2.0.md`** is a release: `Includes: sprint-6, sprint-7`, plus the fixed bugs and what no sprint covers. A hotfix is
  a book too (`new 1.2.1 --scope hotfix`), written in a minute: the case is the steps of the bug's issue.
- **`<name>.results.json`** is what the tester saw, on which commit. Only `scripts/book.py` writes it.

No sprints here? One book per release is enough. How to write a case: `references/cases.md`.

## Pick the mode

| Now | Mode |
|---|---|
| An issue was just finished: merged, its deploy or build has it | **One finished issue** |
| "Try only the cart", "try the discounts again" | **One area** |
| A sprint is being planned, a feature is added and split, a requirement changed | **Draft** |
| A sprint is about to close, a version is about to be proposed, a hotfix is ready, the user asks | **Update**, then **Run** |
| A fix landed after a failed case | **One finished issue**; before a release also **Run**, only what `ready` lists |
| A Sync, or a night run, and `rounds.py full-due` exits 1 | **The periodic full run** |
| A version shipped | **Keep** |
| A scheduled run | `references/unattended.md` |

## One finished issue — layer 1, small on purpose

```bash
rounds="python3 <skills>/qa-testing/scripts/rounds.py"
$rounds waiting --repo O/N --since <the sprint's first day>     # merged, and not tried yet; closed before the test book is done
$rounds tried 31 --repo O/N --works --commit <sha> --started <second> --text-file seen.md      # or --fails, --nothing-to-see
$rounds times --repo O/N --since <the sprint's first day>
```

1. **After the merge, on a build that has it.** Nobody waits: the developer takes the next issue, the merge was not held.
   Several finished close together are tried on one build, one after the other.
2. **Another agent**, as in *Run*, with `references/tester.md` §One finished issue. A new one for each group of issues, not one
   kept for the whole sprint.
3. **Only the criteria** (for a bug, its steps), about ten minutes an issue. No book, no exploration, no neighbours: the
   sprint's round is for those. Something else looks broken: a report through `bug-triage`, on its own.
4. **It works**: a comment that says what was tried, and the script closes it. Until then, on GitHub, a merged issue is open with the label
   `status: in testing` (`scrum/references/flow.md` §Merged is not tried). **It does not**: `--fails` sends *that* issue back to work with what was seen, and it
   is the first work to take back, before anything new. No second issue. The comment matters: the sprint's retrospective reads
   it. After a release came out it is a bug, and the script says so.
5. **Twice on the same issue**: tell the user. A criterion two people read differently is the likely cause.
6. **Say how long it takes**: `times` goes in the sprint's report, in one line. A median over ten minutes, or a tester that
   is always behind: say it, and propose what to cut (group more issues on one build, `--nothing-to-see` for work with no
   screen, a slow start of the app). Never stop doing it in silence.

What nobody tried during the day is picked up by the night run, and whatever still waits is tried before the sprint closes.

## One area — layer 2, on request

`book.py list product --area cart` prints that area's cases and the critical paths that go through it; `--of US-4` (or
`#31`) does the same for one feature. With a sprint running, name its book instead of `product` and both are searched. The
names are the project's own, `meta.json#scrum.areas`, the ones on the `area:` labels. Then *Run*, steps 1 to 4, with the
exploration kept to that area. **Its results are not recorded in a book**: a part never says that a version is ready. The answer goes to
the user, in the chat, with the issues filed and the minutes it took.

## Draft — before the code

```bash
python3 <skills>/qa-testing/scripts/book.py new sprint-7      # also writes product.md, the first time
```

1. **From the requirements, never from the code**: the issues' acceptance criteria, the PRD stories, the screens and their
   states. An expected result read in the code passes by definition. One that is written nowhere is a question for the
   user, now, while it is cheap.
2. One line under *Contents* for each issue, and at least one case for each line.
3. **An app an agent can use** gets one more case in `product.md`: `references/agent-bridge.md`, which starts with how to tell.
4. On an existing project fill the critical paths in `product.md` first; the rest grows, and is complete at the first
   release.
5. Leave `Stage: draft`. Whoever develops reads it: it says what will be checked.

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

1. **The build.** Local or preview (a host may make none for an agent's branch: then local), with test accounts and payments in test mode, **never production**. How to start it
   and drive it: the project's `verify-<app>` manual (`app-verification`); without one, create it first, or outside
   dev-flow use what the project documents. Know its commit: results belong to it.
2. **The cases**, `book.py list <name>`, critical paths first. Each ends in `pass`, `fail` or `blocked`.
3. **What fails** is filed through `bug-triage` §Report, with the key `test-book/<case id>` and **no severity**: a tester that
   judges its own finding is judged by nobody. It works on the project's tracker, whichever it is.
4. **Then it explores**, off the book: empty cart, back button, wrong data, double tap, small phone. Areas and limits are in
   `references/tester.md`. What it finds is filed the same way. What it only *noticed*, with no rule that says what is right, is not a bug: put it to the user with the report, one
   line each; a yes becomes a task or a line of `PRD.md`, a no ends there.
5. **The answer** is `book.py ready <name>`: exit 0, or what is missing.

Then triage what was filed, in the same sitting: what the exploration found is listed by `ready` but judged only there. Commit
the results file with the book. **Not yet, on public code, when a failed case says `private`**: with the case's title it tells
everyone where the hole is. It goes in once the fix is published.

**After the fixes, the tester tries each one again**, on a build that has them, as in *One finished issue*; before a release
also the failed cases, which `ready` lists. Closed is what the fixer says; fixed is what the tester sees. The issue
that still fails is **reopened**, never opened a second time (`references/tester.md`, *Trying a fix again*), and the round
starts over.

## The periodic full run — layer 4 with no release

So that a project that ships rarely does not find everything on the last day. `rounds.py full-due --repo O/N` counts from the last
release whose book was run to the end, or from the last full run. When it is due: `book.py list product`, plus the running
sprint's cases whose issue is closed, then *Run*, steps 1 to 4. Close with `rounds.py full-done --commit … --cases … --failed …
--started …`, which writes the date and the minutes on one closed issue, the log of these runs, and nothing in the repository. The night run does it by
itself (`references/unattended.md`); in a project without one, it is proposed at the Sync that finds it due.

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
Reads `.workflow/PRD.md`, `meta.json#tracker` and `meta.json#scrum.areas` when they exist, and works without them. One `history` entry per run,
through `dev-flow/scripts/update_meta.py append-history`. Never changes `phase`. It touches no code.

Runs of its own accord, at night, need the user's yes in each project: `references/unattended.md`.

## Reference files

- `references/cases.md`: writing a case, and which ones to write.
- `references/agent-bridge.md`: the case of an agent that buys, only for a web app with UI SDK's bridge.
- `references/tester.md`: the brief for the testing agent, for a book and for one finished issue.
- `scripts/book.py`: the books, their cases and results. `scripts/rounds.py`: finished issues, and when everything is due.
- `references/unattended.md`: the night run.
