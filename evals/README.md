# dev-flow eval harness

Three things live here now, answering different questions.

- **`run_evals.py`** — property-based golden tests for the deterministic *scripts*
  that back several skills (this file).
- **[`generated-page/check.py`](./generated-page/README.md)** — mechanical
  checks over a *generated app*, asking whether the generation followed the rules the
  skill that produced it states. Different target, different failure mode, its own
  self-test; start from its README.
- **[`review-quality/score_review.py`](./review-quality/README.md)** — does the *review* find the
  defect, and stay quiet about the thing that only looks like one? Deterministic matching against
  cases taken from this repo's own incidents, each with **traps** a review must not fire on;
  firing on one fails the case even when every expectation was found. Its 12 self-checks run in CI;
  the judge half (`review-quality/rubric.md`) needs a model and grades reasoning, never the count.
- **[`compliance/comply.py`](./compliance/README.md)** — real `claude -p` sessions in a
  throwaway dev-flow project at three levels of prompt support, graded on what the agent *did*:
  does it follow golden rule 3, registry intake and the data-residency step when nobody
  reminds it? Paid and local; its grader's self-test runs in CI.
- **[`eval-skill`](../eval-skill/SKILL.md)** (a skill, not a folder here) — does a *skill*, or a
  change to it, make answers better than not having it? Its suites live in `evals/skills/<skill>/`:
  blind arms with a placebo and an A/A floor, judges from two model families, a paired CI on a
  held-out set. Paid and local; the harness's own tests run in CI.

Property-based golden tests for the deterministic scripts that back several
dev-flow skills. Not a replacement for end-to-end review of LLM output —
that's qualitative by nature. This catches regressions in the *deterministic*
parts. Today it has fixtures for one script, `image-to-design-md`'s k-means palette quantizer; the
other scripts are covered by the unit tests each skill keeps in `<skill>/scripts/test_*.py`
(`scripts/run_skill_tests.py` runs them all).

## Why property assertions, not snapshots

A k-means run on a real screenshot won't produce the *exact same* palette
across runs (even with seeded RNG, downstream code rounds, sorts, deduplicates).
Snapshot testing would flag a pixel-shift as a regression when the result is
semantically identical.

So we assert *properties* instead — "the palette has 4–12 colors", "a near-white
background is recognized as ≥ 90% lightness", "the same input run 3× produces
palettes within ΔE < 5 of each other". These are stable across implementation
tweaks while catching real breakage.

## Layout

```
evals/
├── README.md                          # this file
├── run_evals.py                       # the runner
├── lib/
│   └── color.py                       # ΔE, hex parsing, lightness helpers
├── <skill-name>/
│   ├── inputs/                        # raw inputs (PNGs, .md files, etc.)
│   ├── fixtures/                      # generated/canonical inputs (synthetic)
│   └── expected/
│       └── <fixture-name>.json        # property assertions
└── ...
```

## Running

```bash
# Run all evals
python3 evals/run_evals.py

# Run only one skill
python3 evals/run_evals.py --skill image-to-design-md

# Verbose (show every assertion)
python3 evals/run_evals.py --verbose

# CI mode — exit nonzero on first failure
python3 evals/run_evals.py --ci
```

## Adding a new fixture

1. Drop the input under `evals/<skill>/inputs/` (or generate it with a script
   under `evals/<skill>/fixtures/` if reproducibility matters).
2. Write `evals/<skill>/expected/<name>.json`:

   ```json
   {
     "skill": "image-to-design-md",
     "fixture": "my-screenshot",
     "input": "evals/image-to-design-md/inputs/my-screenshot.png",
     "command": "python3 image-to-design-md/scripts/quantize_palette.py {input} --k 8",
     "assertions": [
       { "type": "palette_size_between", "min": 4, "max": 12 },
       { "type": "contains_color", "hex": "#0066cc", "tolerance_de": 8 },
       { "type": "background_lightness_above", "value": 90 },
       { "type": "stable_across_runs", "runs": 3, "max_delta_e": 5 }
     ]
   }
   ```

3. Run `python3 evals/run_evals.py --skill <skill>` and iterate.

## Assertion types

| Type | Fields | Checks |
|---|---|---|
| `palette_size_between` | `min`, `max` | output palette has between min..max colors |
| `palette_size_exact` | `value` | exact size |
| `contains_color` | `hex`, `tolerance_de` (default 5) | a palette color is within ΔE ≤ tolerance of `hex` |
| `background_lightness_above` | `value` (0–100) | the most-area color has L* ≥ value |
| `background_lightness_below` | `value` (0–100) | dark-mode check |
| `no_near_white` | (none) | palette filtered correctly — no color with L* > 95 (catches Figma chrome leaks) |
| `stable_across_runs` | `runs`, `max_delta_e` | run the command N times; mean pairwise ΔE on palette ≤ threshold |
| `output_contains_yaml_key` | `key` | DESIGN.md output has the given top-level YAML key |
| `output_section_present` | `name` | DESIGN.md output has the named markdown section |

Add new types in `evals/run_evals.py:ASSERTION_HANDLERS`.

## Philosophy

- **Deterministic skills only.** Don't try to eval LLM output here — that's
  what the skill-creator's eval-viewer is for. This harness covers
  `quantize_palette.py`, `parse_design_md.py`, `build_registry.py` —
  scripts where the output is a function of the input.
- **Properties, not snapshots.** See above.
- **Synthetic fixtures over scraped ones.** Real screenshots get stale fast
  (Figma editor chrome shifts, font rendering differs across OS). Synthetic
  PNGs generated from a palette are reproducible across machines and CI.
- **Evals in CI.** Once green, keep green: GH Actions runs `--ci` on every PR.
