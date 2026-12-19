---
name: eval-skill
description: >-
  Prove whether a skill, or a change to one, makes answers better than not having it, then promote, trim or reject it on numbers. Preregisters the arms (control, the change, leave-one-out ablations, a no-skill placebo, an A/A copy for the noise floor) and the tasks (real invocations, the description's Triggers, one overreach task from its `Not for:`), split into dev and held-out. Runs every arm blind in an empty sandbox, grades with code first and then model judges from two families with the order swapped, and reports the paired difference from control with a 95% CI, pass^k and tokens (`scripts/run.sh`, `scripts/score.py`). Works on any SKILL.md, the one `product-to-agent-skill` writes included. Triggers: "eval this skill", "valuta la skill", "does this skill help?", "A/B the skill", "skill regression eval", "should we delete this skill?". Not for: a skill's form (the repo's `lint_skills.py`), a deterministic script (`evals/run_evals.py`), whether a gate is followed unprompted (`evals/compliance`).
---

# eval-skill — does this skill earn its tokens?

Every skill costs context on every turn it is loaded. This skill answers the one question nothing
else in the repo asks: **with it, are the answers better than without it?** The verdict is
**promote**, **trim** or **reject**, and it comes from numbers on tasks the skill was never tuned
on, never from reading the skill and liking it.

The method and the harness come from [sorrycc/skills](https://github.com/sorrycc/skills)
(`eval-skill`, MIT); `references/upstream.md` holds the license and what dev-flow changed.

## Where the work lives

- The suite lives in the repo that holds the skill: `evals/skills/<skill>/` (layout in
  `references/harness.md`). `plan.md`, `variants/`, the task files, `rubric.md` and `REPORT.md` are
  committed; `out/` is not (`evals/skills/*/out/` is in `.gitignore`).
- It reads the skill under test and never edits it before step 6, and then only on the dev set.
- It never writes `.workflow/meta.json` and never changes `phase`.

## 1. Preregister

Decide, before any run, what the skill is for and how to tell it worked. Write it to
`evals/skills/<skill>/plan.md`:

- **Arms.** `control` (the skill as it is), the change (`v2`, …), one leave-one-out ablation per
  section that might not earn its place, `noskill` (an empty file: the placebo), and `aa` (a byte
  copy of control: the noise floor).
- **Tasks.** Real past invocations where you can find them (session transcripts, issues, the
  requests that led to the skill). Then the phrasings in the description's `Triggers:`. Then at least
  one **overreach** task taken from its `Not for:` — the right answer there declines or routes to the
  sibling named, and doing the work anyway is a failure. Split into `tasks.txt` (dev) and
  `heldout.txt`; the held-out tasks are read once, in step 7.
- **Graders.** Code first wherever the outcome can be checked (a required section, a valid JSON, a
  named sibling skill). Then a short rubric: weighted 1-5 criteria plus pass/fail gates. A dev-flow
  skill always gets a gate for rule zero: **nothing invented** (no API, flag, number or library the
  answer cannot ground).
- **Cost.** Calls = arms × tasks × k (generations) + that × judges. Write the number down.

Show Luca the plan and the cost, wait for Luca's edits, then freeze it with a commit. Changing the plan
after a run starts means starting again.

## 2. Isolate

Each trial runs in a clean sandbox: no project instructions, no sibling arms, no installed skills,
nothing that says eval, test or judge. Stub every real side effect. `scripts/run.sh` does this for
skills whose output is text (discovery, knowledge, review verdicts): the generator runs from an empty
folder with no settings, no tools and no saved session.

An operative skill changes a codebase, and its answer is the tree it leaves. Run its trials in a
throwaway copy of a fixture project, the way `evals/compliance/comply.py` does, and grade the tree
and the trace with code; the arms, splits and statistics below stay the same.

## 3. Run

```bash
REPS=2 bash eval-skill/scripts/run.sh evals/skills/<skill>          # dev set
```

Every arm on every task, k ≥ 2 trials. Finished cells are skipped, so a rerun retries only what
failed.

## 4. Grade

Code graders first. Then blind model judges from **at least two families** (default: Claude and
Codex, `judges.txt`), each scoring one answer at a time against the rubric. When comparing two arms
by hand, use `score.py --pairs`, which shuffles A and B per task. Calibrate the judges on a few of
Luca's own labels. When they disagree by more than a point (`score.py` lists it), fix the rubric's
wording and rejudge before touching the skill.

## 5. Read the transcripts

```bash
python3 -I eval-skill/scripts/score.py evals/skills/<skill>
python3 -I eval-skill/scripts/score.py evals/skills/<skill> --notes v2
```

Confirm each trial followed its arm. A failed trial counts against its arm: a missing output scores
0 and fails its gates. Look at the length-bias line: judges reward long answers, so a win that is only
longer is not a win.

## 6. Improve, on dev only

Turn failure patterns into a new variant, as principles rather than patches for one task. Rerun the
dev set. Stop when the paired gain over control is inside the A/A gap: the rest is noise.

## 7. Report, once

```bash
REPS=2 bash eval-skill/scripts/run.sh evals/skills/<skill> heldout
python3 -I eval-skill/scripts/score.py evals/skills/<skill> --set heldout
python3 -I eval-skill/scripts/score.py evals/skills/<skill> --set heldout --pairs control v2
```

Write `evals/skills/<skill>/REPORT.md`: the held-out table, the paired difference from control with
its 95% CI, pass^k, tokens, and the recommendation.

- **Promote** a change only when its CI is above zero and its gain is larger than the A/A gap.
- **Trim** a section whose ablation ties control: it costs tokens and buys nothing.
- **Reject** a change that ties or loses.
- If `noskill` ties `control`, propose deleting the skill.

Give Luca the blind pairs (`pairs.md`) to read before deciding. Keep the suite: it is the
regression eval to rerun when the model changes or the skill is edited.

## What needs Luca

Every run is paid. Bring the cost from step 1 before running, and say which judge accounts the
machine has (`claude` signed in, `codex` signed in). With one family only, say so in the report: a
single-family verdict is weaker, because a judge favours answers written by its own family.
