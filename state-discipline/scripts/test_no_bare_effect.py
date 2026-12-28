"""The lint block this skill copies into a project: what it reports and what it leaves alone.

Runs the rule on hand-written syntax nodes, so it needs node and nothing installed.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "eslint-no-bare-effect.mjs"

DRIVER = """
const { rule, default: config } = await import(process.argv[1]);
const id = (name) => ({ type: "Identifier", name });
const named = (imported, local = imported) =>
  ({ type: "ImportSpecifier", imported: id(imported), local: id(local) });
const run = (source, specifiers, callee) => {
  let n = 0;
  const v = rule.create({ report: () => { n += 1; } });
  if (source) v.ImportDeclaration({ source: { value: source }, specifiers });
  v.CallExpression({ callee });
  return n;
};
const member = (o, p) => ({ type: "MemberExpression", object: id(o), property: id(p) });
console.log(JSON.stringify({
  named: run("react", [named("useEffect")], id("useEffect")),
  renamed: run("react", [named("useEffect", "effect")], id("effect")),
  member: run(null, [], member("React", "useEffect")),
  namespace: run("react", [{ type: "ImportNamespaceSpecifier", local: id("R") }], member("R", "useEffect")),
  mount: run("@/lib/hooks/use-mount-effect", [named("useMountEffect")], id("useMountEffect")),
  layout: run("react", [named("useLayoutEffect")], id("useLayoutEffect")),
  otherLibrary: run("effects", [named("useEffect")], id("useEffect")),
  config,
}));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class NoBareEffect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", DRIVER, ASSET.as_uri()],
                           capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_every_way_of_calling_it_is_reported(self):
        for case in ("named", "renamed", "member", "namespace"):
            self.assertEqual(self.out[case], 1, case)

    def test_the_wrapper_and_other_hooks_are_not(self):
        for case in ("mount", "layout", "otherLibrary"):
            self.assertEqual(self.out[case], 0, case)

    def test_the_block_is_on_and_skips_the_files_it_must(self):
        block, = self.out["config"]
        self.assertEqual(block["rules"], {"state-discipline/no-bare-effect": "error"})
        self.assertIn("**/use-mount-effect.*", block["ignores"])
        self.assertIn("**/components/ui/**", block["ignores"])


if __name__ == "__main__":
    unittest.main()
