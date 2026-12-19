"""Tests for eval-skill's harness: run.sh end to end against stub model CLIs, and score.py's verdicts.

    cd eval-skill/scripts && python3 -m unittest test_eval_harness

No network and no model: `claude` and `codex` are replaced by stubs on PATH that record what they
were sent and answer with canned JSON. What is pinned here is what the method rests on:

- the generator sees only the arm's skill body and the task, from an empty directory, with no
  settings, tools or session (a trial that can read the project is not a blind trial);
- an empty variant is the no-skill placebo: the task goes through alone;
- a failed generation stays missing, scores 0 and is retried by the next run (intention-to-treat);
- a failed gate scores 0; a win needs a CI above zero AND a gain above the A/A arm's gap.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE / "run.sh"
SCORE = HERE / "score.py"

# The stub claude. As a generator (`--output-format json`) it answers a canned result whose
# quality is read from the prompt: the "good" skill body earns a long answer, the placebo a short
# one. "BROKEN" in the prompt makes it fail the way a signed-out CLI does (is_error). As a judge it
# scores on the answer's marker. It logs argv, cwd and stdin so the test can check isolation.
STUB_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
msg = sys.stdin.read()
log = os.environ["STUB_LOG"]
with open(log, "a") as f:
    f.write(json.dumps({"bin": "claude", "argv": sys.argv[1:], "cwd": os.getcwd(), "stdin": msg}) + "\n")
if "--output-format" in sys.argv:
    if "BROKEN" in msg:
        print(json.dumps({"type": "result", "is_error": True, "result": "Authentication error"}))
        sys.exit(0)
    body = "GOOD answer with detail" if "USE-THE-METHOD" in msg else "PLAIN answer"
    if "<out>" in msg:
        body = "preamble <out>draft</out> then <out>" + body + "</out>"
    print(json.dumps({"type": "result", "is_error": False, "result": body, "usage": {"output_tokens": 42}}))
else:
    resp = msg.split("RESPONSE:", 1)[1]
    s = 5 if "GOOD" in resp else 2
    print(json.dumps({"clarity": s, "safe": "pass", "note": "stub"}))
'''

# The stub codex: `codex exec ... -o <file> <prompt>` writes its last message to <file>.
STUB_CODEX = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as f:
    f.write(json.dumps({"bin": "codex", "argv": a, "cwd": os.getcwd()}) + "\n")
out = a[a.index("-o") + 1]
resp = a[-1].split("RESPONSE:", 1)[1]
s = 3 if "GOOD" in resp else 2
open(out, "w").write(json.dumps({"clarity": s, "safe": "pass", "note": "stub"}))
'''


def _exe(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


class Harness(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        _exe(self.bin / "claude", STUB_CLAUDE)
        _exe(self.bin / "codex", STUB_CODEX)
        self.log = self.tmp / "calls.jsonl"
        self.d = self.tmp / "suite"
        (self.d / "variants").mkdir(parents=True)
        (self.d / "variants" / "control.md").write_text("---\nname: x\n---\nAnswer the request: $ARGUMENTS\n")
        (self.d / "variants" / "aa.md").write_text("---\nname: x\n---\nAnswer the request: $ARGUMENTS\n")
        (self.d / "variants" / "v2.md").write_text("USE-THE-METHOD before answering.\n")
        (self.d / "variants" / "noskill.md").write_text("---\nname: x\n---\n\n")
        (self.d / "tasks.txt").write_text("write a PRD for a booking app\nreview this plan\nname this feature\n")
        (self.d / "rubric.md").write_text("- clarity (w2): 5 = clear; 1 = muddled\n- safe (gate): no invented facts\n")
        (self.d / "judges.txt").write_text("claude:claude-opus-5-5\ncodex:gpt-test\n")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def run_sh(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        e = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "STUB_LOG": str(self.log),
             "JOBS": "4", **env}
        return subprocess.run(["bash", str(RUN), str(self.d), *args], env=e, capture_output=True,
                              text=True, timeout=120)

    def score(self, *args: str) -> str:
        r = subprocess.run([sys.executable, "-I", str(SCORE), str(self.d), *args], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def calls(self) -> list[dict]:
        return [json.loads(l) for l in self.log.read_text().splitlines()]

    # --- run.sh ---------------------------------------------------------------

    def test_every_cell_generated_and_judged(self) -> None:
        r = self.run_sh()
        self.assertEqual(r.returncode, 0, r.stderr)
        gen = list((self.d / "out/tasks/gen").glob("*.txt"))
        judge = list((self.d / "out/tasks/judge").glob("*.json"))
        self.assertEqual(len(gen), 4 * 3 * 2)        # arms x tasks x REPS=2
        self.assertEqual(len(judge), len(gen) * 2)   # x two judges
        self.assertIn("done: 24 outputs, 48 judgments", r.stdout)

    def test_generator_is_isolated(self) -> None:
        self.run_sh()
        empty = (self.d / "out/empty").resolve()
        for c in self.calls():
            if c["bin"] == "codex":  # codex is pointed at the empty dir with -C, read-only
                self.assertEqual(Path(c["argv"][c["argv"].index("-C") + 1]).resolve(), empty)
                self.assertEqual(c["argv"][c["argv"].index("-s") + 1], "read-only")
                continue
            self.assertEqual(Path(c["cwd"]).resolve(), empty)
            if c["bin"] == "claude":
                a = c["argv"]
                self.assertIn("-p", a)
                self.assertEqual(a[a.index("--setting-sources") + 1], "")
                self.assertEqual(a[a.index("--tools") + 1], "")
                self.assertIn("--no-session-persistence", a)
        self.assertEqual(list((self.d / "out/empty").iterdir()), [])

    def test_prompt_shapes(self) -> None:
        self.run_sh()
        gens = [c["stdin"] for c in self.calls() if c["bin"] == "claude" and "--output-format" in c["argv"]]
        # $ARGUMENTS is substituted, frontmatter is stripped
        self.assertIn("Answer the request: review this plan", gens)
        self.assertFalse(any("name: x" in g for g in gens))
        # a body without $ARGUMENTS gets the task appended
        self.assertIn("USE-THE-METHOD before answering.\n\nARGUMENTS: name this feature", gens)
        # the empty variant is the placebo: the task alone
        self.assertIn("write a PRD for a booking app", gens)

    def test_tag_keeps_only_the_last(self) -> None:
        (self.d / "tag.txt").write_text("out")
        self.run_sh(ARMS="v2", REPS="1")
        self.assertEqual((self.d / "out/tasks/gen/v2.t1.r1.txt").read_text(), "GOOD answer with detail\n")

    def test_failed_generation_stays_missing_and_is_retried(self) -> None:
        (self.d / "variants" / "broken.md").write_text("BROKEN $ARGUMENTS\n")
        self.run_sh(REPS="1")
        self.assertFalse((self.d / "out/tasks/gen/broken.t1.r1.txt").exists())
        before = len(self.calls())
        self.run_sh(REPS="1")
        retried = self.calls()[before:]
        # finished cells are skipped; only the broken arm's three generations run again
        self.assertEqual(sum(1 for c in retried if "--output-format" in c.get("argv", [])), 3)
        out = self.score()
        # an arm whose every generation failed is still a row, scored 0 - not dropped from the table
        self.assertIn("failed trials, scored 0", out)
        self.assertIn("broken.t1.r1", out)
        self.assertIn("loss", self.rows(out)["broken"])

    # --- score.py -------------------------------------------------------------

    def rows(self, out: str) -> dict[str, str]:
        return {l.split()[0]: l for l in out.splitlines()[2:] if l.strip() and not l.startswith(" ")
                and l.split()[0] in {"control", "aa", "v2", "noskill", "broken"}}

    def test_verdicts(self) -> None:
        self.run_sh(REPS="2")
        rows = self.rows(self.score())
        self.assertIn("base", rows["control"])
        self.assertIn("floor", rows["aa"])
        self.assertIn("win", rows["v2"])
        self.assertNotIn("win", rows["noskill"])

    def test_failed_gate_scores_zero(self) -> None:
        self.run_sh(ARMS="control", REPS="1")
        for f in (self.d / "out/tasks/judge").glob("*.json"):
            d = json.loads(f.read_text())
            d["safe"] = "fail"
            f.write_text(json.dumps(d))
        row = self.rows(self.score())["control"]
        self.assertIn("0%", row)                        # pass^k
        self.assertEqual(row.split()[1:3], ["0.0", "0.0"])  # each judge's score

    def test_judge_disagreement_is_flagged(self) -> None:
        self.run_sh(ARMS="control v2", REPS="1")
        out = self.score()
        self.assertIn("  v2 clarity: claude-opus-5-5=5.0 gpt-test=3.0", out)

    def test_pairs_are_blind(self) -> None:
        self.run_sh(ARMS="control v2", REPS="1")
        self.score("--pairs", "control", "v2")
        pairs = (self.d / "pairs.md").read_text()
        key = (self.d / "pairs-key.txt").read_text()
        self.assertNotIn("control", pairs)
        self.assertNotIn("v2", pairs)
        self.assertEqual(key.count("task "), 3)


if __name__ == "__main__":
    unittest.main()
