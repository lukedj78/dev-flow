# Upstream — where this skill comes from, and what dev-flow changed

**Source**: [sorrycc/skills](https://github.com/sorrycc/skills), `skills/eval-skill/` at commit
`46dcafc` (2026-12-19). The method (preregistration, arms with ablations, placebo and A/A floor,
blind cross-family judges, paired CI, held-out report) and both scripts are sorrycc's.

## What dev-flow changed

- **SKILL.md** rewritten in the suite's form: a description with `Triggers:` and `Not for:`, the
  suite's place in the repo (`evals/skills/<skill>/`), and no write to `meta.json`.
- **Tasks**: the description's `Triggers:` are a task source, and at least one overreach task comes
  from its `Not for:`, graded by a routing gate. A dev-flow skill always gets a rule-zero gate
  (nothing invented).
- **Operative skills**: pointed at the throwaway-project pattern of `evals/compliance/comply.py`,
  since `run.sh` only judges text.
- **`score.py`**: arms and reps are read from every attempted cell, not only the finished ones.
  Upstream dropped an arm whose every generation failed from the table instead of scoring it 0,
  which contradicted its own intention-to-treat rule. Covered by `test_eval_harness.py`.
- **`run.sh`**: unchanged apart from the notice in its header.
- **`score.py` on Python 3.9** (dev-flow's floor): the length-bias correlation is computed by hand,
  since `statistics.correlation` is 3.10+.
- **Tests**: `scripts/test_eval_harness.py` runs `run.sh` end to end against stub `claude` and
  `codex` binaries and pins isolation, prompt shapes, retries and verdicts. Upstream has none.

## License

MIT License

Copyright (c) 2026 sorrycc

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
