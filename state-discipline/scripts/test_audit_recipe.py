"""Every search of the audit recipe finds the mistake SKILL.md shows for it.

Until 2026-12-28 none did: the commands asked ripgrep for a `tsx` file type, which it does not have, and
several matched one line of a mistake that spans five. An audit whose searches fail reads as a clean one.
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RECIPE = Path(__file__).resolve().parents[1] / "references" / "audit-recipe.md"

WRONG = {
    "A": 'useEffect(() => { track(); }, []);\n',
    "B": 'const [local, setLocal] = useState(value);\nuseEffect(() => setLocal(value), [value]);\n',
    "C": 'const [full, setFull] = useState("");\nuseEffect(() => {\n  setFull(`${first} ${last}`);\n}, [first, last]);\n',
    "D": 'const [status, setStatus] = useState<"open" | "closed">("open");\n',
    "E": 'const [n, setN] = useState(0);\nuseEffect(() => {\n  if (n > 9) setN(9);\n}, [n]);\n',
    "F": 'useEffect(() => {\n  if (submitted) {\n    toast.success("Saved!");\n  }\n}, [submitted]);\n',
    "G": 'setMsgs((m) => [...m, { text, pending: true }]);\n',
    "H": 'useEffect(() => {\n  setDraft(""); // reset\n}, [userId]);\n',
}
RIGHT = '''const full = `${first} ${last}`;
const [open, setOpen] = useState(false);
useMountEffect(() => { ref.current?.focus(); });
'''


def searches() -> dict:
    text = RECIPE.read_text(encoding="utf-8")
    return dict(re.findall(r"^### ([A-H])\..*?```bash\n(.*?)\n```", text, re.S | re.M))


@unittest.skipUnless(shutil.which("rg") and shutil.which("bash"), "needs ripgrep")
class Recipe(unittest.TestCase):
    def run_on(self, command: str, code: str) -> str:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "page.tsx").write_text(code, encoding="utf-8")
            r = subprocess.run(["bash", "-c", command], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.stderr, "")
            return r.stdout

    def test_each_search_finds_its_mistake(self):
        found = searches()
        self.assertEqual(sorted(found), sorted(WRONG))
        for kind, command in found.items():
            with self.subTest(kind):
                self.assertIn("page.tsx", self.run_on(command, WRONG[kind]))

    def test_none_reports_the_right_way(self):
        for kind, command in searches().items():
            with self.subTest(kind):
                self.assertEqual(self.run_on(command, RIGHT), "")


if __name__ == "__main__":
    unittest.main()
