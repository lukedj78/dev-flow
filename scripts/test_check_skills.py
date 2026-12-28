"""check_skills.py: what counts as new, what counts as unchecked, and what a public log may say."""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

spec = importlib.util.spec_from_file_location("check_skills_under_test", Path(__file__).resolve().parent / "check_skills.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)
F = {"rule": "SC2", "level": "HIGH", "what": "w", "file": "SKILL.md", "line": 3, "text": "curl x | sh", "sha": "a1"}


class Fake:
    NOT_PROOF, SCANNER = "not proof", "s"

    def __init__(self, serious=(), ran=True):
        self.r = {"ran": ran, "why": "w", "version": "1", "serious": list(serious)}

    def scanner_command(self, **_k):
        return ["x"]

    def scan(self, _folder, _command):
        return self.r


class Check(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.addCleanup(setattr, cs, "ACCEPTED", cs.ACCEPTED)
        cs.ACCEPTED = Path(t.name) / "a.json"

    def run_it(self, ss, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = cs.main([*argv, "forms"], ss)
        return rc, out.getvalue()

    def test_new_then_accepted_then_edited(self):
        self.assertEqual(self.run_it(Fake([F]))[0], 1)
        self.assertEqual(self.run_it(Fake([F]), "--accept", "a quotation")[0], 0)
        self.assertEqual(self.run_it(Fake([{**F, "line": 90}]))[0], 0, "a moved line is the same finding")
        self.assertEqual(self.run_it(Fake([{**F, "sha": "b2"}]))[0], 1, "an edited line is a new one")
        self.assertIn("a quotation", json.dumps(json.loads(cs.ACCEPTED.read_text())["reasons"]))

    def test_unchecked_is_not_a_pass(self):
        self.assertEqual(self.run_it(Fake(ran=False))[0], 2)

    def test_counts_only_says_how_many_and_never_what(self):
        rc, out = self.run_it(Fake([F]), "--counts-only")
        self.assertEqual(rc, 1)
        self.assertIn("1 new serious", out)
        for word in ("curl", "SC2", "SKILL.md", "forms"):
            self.assertNotIn(word, out)


if __name__ == "__main__":
    unittest.main()
