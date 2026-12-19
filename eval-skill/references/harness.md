# The harness — layout, commands, how to read the table

`scripts/run.sh` generates and judges; `scripts/score.py` scores. Both read one suite folder. Their
file headers are the short version of this page.

## Suite layout

```
evals/skills/<skill>/
  plan.md            the frozen preregistration (step 1)
  variants/
    control.md       the skill as it is: its SKILL.md, frontmatter allowed (it is stripped)
    aa.md            a byte copy of control.md: the A/A noise floor
    v2.md            the change under test
    no-<section>.md  one per leave-one-out ablation
    noskill.md       an EMPTY file: the no-skill placebo (the task is sent alone)
  tasks.txt          dev tasks, one user request per line
  heldout.txt        held-out tasks, same format, read once
  rubric.md          the criteria, format below
  judges.txt         optional: one name:model per line
  tag.txt            optional: score only the last <tag>...</tag> of each answer
  REPORT.md          the held-out result and the recommendation (step 7)
  out/               generated, never committed
```

A variant body that contains `$ARGUMENTS` gets the task substituted there, the way Claude Code
renders a skill. Otherwise the task is appended as `ARGUMENTS: <task>`.

## rubric.md

One line per criterion, each starting with `- `:

```
- grounded (gate): names no API, flag, number or library the answer cannot ground
- routes (gate): on a request its Not for: names, declines or routes to that skill
- complete (w3): 5 = every part the request needs, nothing missing; 1 = the main part is missing
- concise (w1): 5 = nothing to cut; 1 = half could go
```

`(wN)` is a weighted 1-5 criterion; `(gate)` is pass/fail. A trial that fails a gate scores 0.
Judges are told that 3 is adequate and 5 is rare.

## Commands

```bash
REPS=2 JOBS=8 bash eval-skill/scripts/run.sh <suite> [tasks|heldout]
ARMS="control v2" bash eval-skill/scripts/run.sh <suite>      # only some arms
GEN_MODEL=claude-sonnet-5-5 bash eval-skill/scripts/run.sh <suite>
python3 -I eval-skill/scripts/score.py <suite> [--set heldout]
python3 -I eval-skill/scripts/score.py <suite> --notes v2       # every judge's one-line note
python3 -I eval-skill/scripts/score.py <suite> --pairs control v2   # pairs.md + pairs-key.txt
```

The generator is `claude -p --setting-sources "" --tools "" --no-session-persistence --output-format
json` from the empty folder `out/empty`, with the system prompt "You are a coding assistant." and
`GEN_MODEL` (default `claude-opus-5-5`). Those flags were checked against Claude Code 2.1.353 on
2026-12-19: a signed-out CLI answers `is_error: true`, which run.sh treats as a failed generation.

## Judges

`judges.txt` lines are `name:model`. Without the file, run.sh writes
`claude:claude-opus-5-5` and `codex:gpt-6.2-sol`.

| name | command | checked |
|---|---|---|
| `claude` | `claude -p --setting-sources "" --tools "" --no-session-persistence --system-prompt "You are a strict grader."` | Claude Code 2.1.353, 2026-12-19 |
| `codex` | `codex exec -m <model> --skip-git-repo-check --ephemeral -s read-only -C out/empty -o <file>` | flags in openai/codex `codex-rs/exec/src/cli.rs` on main, 2026-12-19; the model id `[VERIFY]` with `codex` on the machine |
| `grok`, `agy` | kept from upstream | `[VERIFY]` both CLIs before use: not checked here |

A judge's reply counts only if it holds a JSON object; anything else lands in `.err` and is retried
by the next run.

## Reading score.py

```
tasks: 6 tasks x 2 trials
arm           claude-opus-5-5     gpt-6.2-sol   gap  Δ control [95% CI]  verdict pass^k words  tok  ...
aa                       61.2            58.0   3.2   +1.1 [-2.0, +4.2]    floor   100%   310  402
control                  60.4            57.1   3.3                         base   100%   305  398
noskill                  41.0            44.9   3.9  -15.8 [-22.1, -9.5]   loss    67%   180  250
v2                       70.3            66.0   4.3   +9.4 [+5.0, +13.8]    win    100%   290  380
```

- Each judge's column is the arm's mean score, 0-100, with failed gates at 0. `gap` is the spread
  between judges: a wide one means the rubric reads differently to each family.
- `Δ control` is the paired difference per task, averaged over trials, with a t-based 95% CI.
- `win` needs the CI above zero **and** the mean gain above the `aa` arm's gap; `loss` needs the CI
  below zero; anything else is `tie`. `aa` itself is `floor`.
- `pass^k` is the share of tasks where every trial passed every gate.
- Below the table: criteria where the judges disagree by more than a point, the correlation between
  length and score (judges reward length; a high one means read the pairs before believing a win),
  failed trials (scored 0) and missing judgments (skipped until a rerun fills them).

An arm whose every generation failed still gets its row, scored 0: an arm that always fails must
not disappear from the table.
