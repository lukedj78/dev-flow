# Finishing a feature — the five questions before main

The moment a piece of work is done is the only moment when the cost of a mistake is still cheap, and
it is the one moment dev-flow had no step for. `spec-review` existed and was invocable, and in
archistudio — 200 merged PRs, 94 branches — it had **never run once**, because nothing ever asked.

This is that step. It is a conversation, in order, and each question is only asked when the previous
one was answered.

## 1. Are the acceptance criteria true? — with output, not with an opinion

`tasks.md` carries acceptance criteria per task, and in a real project most of them are commands:
*"build verde"*, *"`setup_design_lint.py --check` passa"*, *"migrazioni eseguibili in locale e in
anteprima"*, *"regione UE verificata"*.

Go through them **one at a time** and, for each, do one of exactly two things:

- **run the command and show its output.** Not a summary of it — the output. "build verde ✓" is an
  opinion; the last ten lines of `pnpm build` are a fact the user can re-run.
- **say it needs a human eye**, and why. A criterion like *"il cambio lingua funziona"* or *"la pagina
  è leggibile da telefono"* is not something to claim. Name it and leave it open.

**A criterion you see on a screen gets its picture on the pull request**: before and after for a change, the result for something new
(`app-verification` §Show it). It helps whoever looks, and is not the output of a command.

Then say which of the two each criterion was. **A criterion in the second group drops the work to
level 3 or worse** (`contracts.md`, "Intervention levels") — not as a punishment, but because nobody
else can check it.

**A criterion that fails is unfinished work, not a bug**: the pull request goes back to draft and the issue to in progress,
with a comment saying what was seen, and nothing separate is opened. An issue with no criteria was never ready to start: write them first. After the
merge an independent tester tries them again (`qa-testing` §One finished issue) and reopens the same issue if one fails; anything else
that turns up after the issue is closed is a bug (`bug-triage`).

Never write "lo sviluppo è finito" without that list. The sentence is worth exactly as much as the
output under it.

## 2. Merge this to `main`?

**With git-flow the target is `develop` and this question is not asked**: the agent merges when `ready` and the review
allow it, and asks only for the subjects in `git-flow/SKILL.md` §Who merges. Treat the review as `"on_merge"`. A criterion that needs a
human eye goes on the release's list and does not hold the merge. The rest of this section is for the other projects.

Ask it plainly, once, naming the branch and the target. This is the hinge of the whole step: the
review hangs off the *intention to merge*, which is a moment that exists, rather than off a phase in
`meta.json`, which is a value nobody looks at.

A question about the merge is asked in the chat the moment the pull request is ready, with its link, and again until it is answered
(`telling-the-user.md`): a pull request that nobody mentioned is not a question.

If the answer is no — the work continues, or waits — stop here. Nothing below runs.

## 3. The review — who starts it depends on who merges

Read `meta.json#stack_config.review_policy`.

**`"on_merge"`** — the agent is the one merging, so the review is **part of merging** and it runs
without asking. Say that it is running and what it looks at (three axes on the diff between the branch
and the fixed point, a few thousand tokens, no changes to the code). The user can stop it.

**`"on_request"`**, or the field absent — say what it costs and what it looks at, then **ask**.

🔴 **Why the default depends on the policy, and is not simply "ask".** The question *"run the full
review?"* only makes sense when the person being asked is the one who will merge, deciding how to
spend the agent's tokens. **Where the agent merges, asking permission to check its own work has one
cheap answer**, and the archistudio measurement is what that produces: 200 merged PRs, 94 branches,
`spec-review` never run once, because nothing ever asked.

Either way, **if it does not run, record that** — `findings.py skip --user-said "<their words>"`, plus
a line on the PR. Not a note the agent means to write later: the command, which also stores the sha
that was never read. **An unrun review and a clean review must never look the same**, and from
`page_generated` on `show_state.py` reports a project where no review ever ran, a last review that was
skipped, and work piling up past the staleness threshold.

It still **never blocks** the merge (the user's decision, 2026-11-06). What changed is who starts it,
and that forgetting is now visible.

**Every pull request with code in it also gets the security read**, at the same time and while the CI runs:
`app-security/scripts/change_review.py start`, after its last push. Two small agents read the change in about ten seconds; only when one
has a doubt the light review follows, about a minute. Both are said in the chat at the start and at the end, with the time they
took (`app-security/references/change-review.md`). `ready` refuses a pull request that did not pass.

## 4. Run it, and report three columns

`spec-review` spawns one sub-agent per axis, in parallel, and reports under `## Spec`, `## Standards`
and `## Risk` without merging them. Close with the **level**.

The level is mechanical (`contracts.md`): command-verified criteria plus zero findings is 1; mechanical
findings already fixed is 2; anything needing a decision is 3; a diff that exceeds its spec is 4. It is
not a feeling about the diff.

**If the pass found something worth a second look**, the cycle is
`spec-review/references/review-cycle.md`: findings as data, a depth profile, and an iteration cap that
sends what will not converge to the user rather than looping. A clean pass closes here and stops —
running a second round on a review with nothing open is how this step becomes the wall the last
section warns about.

## 5. Act on the level, and only on the level

- **Level 1** — merge, then say what was merged and link the output that justified it.
- **Level 2** — list the findings and the fixes already applied, then merge unless the user objects.
- **With git-flow, into `develop`**: a level 3 that comes only from a criterion for the human eye is merged and listed for
  the release. Any open question about the subjects in `git-flow/SKILL.md` §Who merges waits for the user.
- **Level 3** — ask the specific questions, one per finding, and **wait**. Each answer is either a fix
  or an acceptance written into the PR. An accepted trade that is not written down is not accepted;
  it is forgotten — which is why `findings.py resolve --as accepted` requires the user's own words,
  and why `spec-review/references/pr-documentation.md` puts every acceptance in the body where a reviewer of the
  PR can actually see it.
- **Level 4** — stop and explain. The diff and the spec disagree, and that is the user's to settle:
  change the PRD through `prd-from-idea/references/scope-check.md`, or remove the code.

## After the merge

**Its issue moves on the tracker**, today and not at the next sprint: in testing where the project has a tester, else Done (`scrum/references/flow.md`).

**Then the tester tries it**, another agent, on a build that has it: `qa-testing` §One finished issue, where installed. You
go on with the next one. It closes the issue, not you. If it comes back, that is the next one.

`set-phase feature_complete` when the planned work is done — then `app-verification`, the five gates,
deploy. The level is recorded in `meta.json#spec_review.level`; it never bumps `phase` and never
blocks a gate.

## Two things this step must not become

**A checklist the agent ticks for itself.** Every question above produces either shown output or an
open item. If a run of this step produces neither, it did not happen.

**A wall.** It asks four questions at the end of a feature, not during it. If it ever fires more often
than that — on every commit, on every push — it will be switched off, and the gate layers that depend
on nobody switching off the hooks go with it. The same mistake cost a whole day on 2026-10-20: a check
that asked on one command in five, built by the person who had written the warning about walls two
sections above it in the same file.
