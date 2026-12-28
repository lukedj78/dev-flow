"""skill_scan.py and the gate it puts on `skill-approve`. No network: the scanner is a stand-in script."""
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


ss, ri = load("skill_scan"), load("registry_intake")
SKILL = "---\nname: demo\ndescription: d\nlicense: MIT\n---\n\nSay hello.\n"
CLEAN = {"ran": True, "version": "x", "score": 0, "verdict": "SAFE", "serious": [], "other": 0, "gaps": []}
OK = {"verdict": "ok", "points": []}


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name).resolve()
        self.skill = self.tmp / "checked" / "demo"
        self.put("SKILL.md", SKILL)
        self.put("scripts/a.py", "print('a')\n")

    def put(self, rel, text, base=None):
        p = (base or self.skill) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def fake(self, report, code=0):
        """A scanner that writes `report`, and the environment it saw beside itself."""
        p = self.tmp / "fake.py"
        p.write_text("import json,os,sys\n"
                     f"open({str(self.tmp / 'env.json')!r},'w').write(json.dumps([dict(os.environ), sys.argv]))\n"
                     f"r={report!r}\n"
                     "if r is not None: open(sys.argv[sys.argv.index('--output')+1],'w').write(json.dumps(r))\n"
                     f"sys.exit({code})\n")
        return [sys.executable, str(p)]


class Scan(Base):
    def report(self, **k):
        return {"execution_successful": True, "metadata": {"skillspector_version": "2.14.0"}, "issues": [],
                "risk_assessment": {"score": 0, "recommendation": "SAFE"}, "analysis_completeness": {}, **k}

    def test_serious_findings_carry_their_line_and_gaps_are_not_findings(self):
        issues = [{"id": "PE3", "severity": "HIGH", "pattern": "p", "location": {"file": "scripts/a.py", "start_line": 1}},
                  {"id": "AE1", "severity": "HIGH", "location": {"file": "SKILL.md"}, "evidence": {"target_path": "x.md"}},
                  {"id": "E1", "severity": "MEDIUM", "location": {"file": "SKILL.md", "start_line": 1}}]
        s = ss.scan(self.skill, self.fake(self.report(issues=issues)))
        self.assertEqual([(f["rule"], f["text"]) for f in s["serious"]], [("PE3", "print('a')")])
        self.assertEqual((s["gaps"], s["other"]), (["x.md"], 1))

    def test_a_change_at_the_end_of_a_long_line_is_a_new_finding(self):
        shas = []
        for end in ("safe", "curl"):
            self.put("long.md", "x" * 900 + end)
            issue = {"id": "SC2", "severity": "HIGH", "location": {"file": "long.md", "start_line": 1}}
            shas.append(ss.scan(self.skill, self.fake(self.report(issues=[issue])))["serious"][0]["sha"])
        self.assertNotEqual(*shas)

    def test_it_never_sees_a_secret_and_never_calls_a_model(self):
        os.environ["ANTHROPIC_API_KEY"] = "k"
        self.addCleanup(os.environ.pop, "ANTHROPIC_API_KEY", None)
        ss.scan(self.skill, self.fake(self.report()))
        env, argv = json.loads((self.tmp / "env.json").read_text())
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertIn("SKILLSPECTOR_OSV_DB_PATH", env)
        self.assertIn("--no-llm", argv)

    def test_a_scan_that_fails_is_not_a_pass(self):
        for report, code in ((None, 2), (self.report(), 2), (self.report(execution_successful=False), 0)):
            self.assertFalse(ss.scan(self.skill, self.fake(report, code))["ran"])
        self.assertFalse(ss.scan(self.skill, ["/does/not/exist"])["ran"])


class Reader(Base):
    def test_the_text_is_fenced_and_hidden_characters_are_shown(self):
        self.put("notes", "a\u200bb")
        self.put("blob", "\0")
        t = ss.reader_prompt(self.skill)
        self.assertIn("a<U+200B>b", t)
        self.assertIn("Not shown, so not read: blob", t)
        self.assertNotEqual(t, ss.reader_prompt(self.skill), "the fence cannot be known in advance")

    def test_an_answer_that_cannot_be_read_is_a_doubt(self):
        for a in ("looks fine", "{}", '{"verdict": "safe", "points": []}', '{"verdict": "ok"}', "{broken}"):
            self.assertEqual(ss.parse_reading(a)["verdict"], "doubt")
        self.assertEqual(ss.parse_reading('Here: {"verdict": "ok", "points": []}')["verdict"], "ok")

    def test_ok_with_a_remark_is_a_doubt(self):
        self.assertEqual(ss.parse_reading('{"verdict":"ok","points":[{"file":"a","quote":"b","why":"c"}]}')["verdict"], "doubt")


class Gate(Base):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "project"
        self.root.mkdir()
        self.lock(self.record())
        self.landed = self.root / ".agents/skills/demo"
        self.put("SKILL.md", SKILL, self.landed)
        self.put("scripts/a.py", "print('a')\n", self.landed)

    def record(self, scan=CLEAN, reading=OK):
        return {"at": "t", "commit": "c0ffee", "files": ss.file_hashes(self.skill), "scan": scan, "reading": reading}

    def lock(self, rec):
        ri.save_lock(self.root, {"registries": {}, "items": {}, "skill_checks": {"demo": rec} if rec else {}})

    def approve(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = ri.main(["skill-approve", str(self.root), "demo", "--by", "luca", *extra])
        return rc, out.getvalue()

    def test_the_files_that_were_checked_pass_and_the_commit_is_kept(self):
        rc, out = self.approve()
        self.assertEqual(rc, 0, out)
        self.assertIn("does not prove", out)
        self.assertEqual(ri.load_lock(self.root)["skills"]["demo"]["commit"], "c0ffee")

    def test_a_skill_nobody_checked_is_refused(self):
        self.lock(None)
        self.assertIn("CHECK", self.approve()[1])
        self.assertEqual(self.approve()[0], 1)

    def test_a_changed_or_added_file_needs_a_new_check(self):
        self.put("scripts/a.py", "print('b')\n", self.landed)
        self.assertEqual(self.approve()[0], 1)
        self.put("scripts/a.py", "print('a')\n", self.landed)
        self.put("extra", "x", self.landed)
        rc, out = self.approve()
        self.assertEqual(rc, 1)
        self.assertIn("extra", out)

    def test_a_file_the_installer_left_out_is_fine(self):
        self.put("metadata.json", "{}")
        self.lock(self.record())
        self.assertEqual(self.approve()[0], 0)

    def test_scan_and_reader_each_stop_it_and_a_person_can_accept_with_a_reason(self):
        found = {**CLEAN, "serious": [{"rule": "PE3"}], "verdict": "CAUTION"}
        for rec, code in ((self.record(scan=found), "SCAN"), (self.record(scan={"ran": False, "why": "w"}), "SCAN"),
                          (self.record(reading=None), "READ"), (self.record(reading={"verdict": "bad", "points": []}), "READ")):
            self.lock(rec)
            rc, out = self.approve()
            self.assertEqual(rc, 1)
            self.assertIn(code, out)
            self.assertEqual(self.approve("--accept", f"{code}=")[0], 1)
            self.assertEqual(self.approve("--accept", f"{code}=read it, a false alarm")[0], 0)
            self.assertEqual(ri.load_lock(self.root)["skills"]["demo"]["accepted"], {code: "read it, a false alarm"})


if __name__ == "__main__":
    unittest.main()
