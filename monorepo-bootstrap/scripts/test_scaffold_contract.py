"""The monorepo scripts must agree with each other: what scaffold-web.sh / scaffold-mobile.sh make each app's
tsconfig extend, and what verify.ts checks, must be files init-monorepo.sh actually writes.

Found on a branch of 2026-08-12 and recovered on 2026-10-19: the scaffold scripts extended `../../tsconfig.base.json`,
which init never writes (it builds the Turborepo `packages/typescript-config/` preset instead), so `tsc` failed on
every generated app and verify.ts — checking for that same root file — kept the phase from ever reaching scaffolded.
init-monorepo.sh only writes files, so it runs here for real; the scaffold scripts need create-next-app and the
network, so they are read, or run with --patch on a minimal app.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SLUG = "demo"


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        r = subprocess.run(["bash", str(HERE / "init-monorepo.sh"), str(cls.root), SLUG], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def resolve(self, extends: str, app: str) -> Path:
        """An `extends` value as the app sees it: a workspace package name, or a path relative to apps/<app>/."""
        pkg = f"@{SLUG}/typescript-config/"
        target = extends.replace("${SLUG}", SLUG).replace("$SLUG", SLUG)
        if target.startswith(pkg):
            return self.root / "packages" / "typescript-config" / target[len(pkg):]
        return (self.root / "apps" / app / target).resolve()

    def test_each_app_extends_a_preset_init_writes(self) -> None:
        for script, app in (("scaffold-web.sh", "web"), ("scaffold-mobile.sh", "mobile")):
            text = (HERE / script).read_text(encoding="utf-8")
            m = re.search(r"cfg\.extends\s*=\s*['\"]([^'\"]+)['\"]", text)
            self.assertIsNotNone(m, script)
            self.assertTrue(self.resolve(m.group(1), app).is_file(),
                            f"{script} extends {m.group(1)}, which init-monorepo.sh does not write")

    def test_each_app_depends_on_the_preset_package(self) -> None:
        # without the workspace dependency pnpm never links the preset, and the extends cannot resolve
        for script in ("scaffold-web.sh", "scaffold-mobile.sh"):
            text = (HERE / script).read_text(encoding="utf-8")
            found = re.search(r"typescript-config['\"]?\s*\]?\s*=\s*['\"]workspace:\*['\"]", text)
            self.assertTrue(found, f"{script} never adds @<slug>/typescript-config as a workspace dependency")

    def test_verify_checks_only_files_init_writes(self) -> None:
        text = (HERE / "verify.ts").read_text(encoding="utf-8")
        for path in re.findall(r'name: "root: [^"]*", run: \(\) => fileExists\("([^"]+)"\)', text):
            self.assertTrue((self.root / path).exists(), f"verify.ts checks {path}, which init-monorepo.sh does not write")
        self.assertIn('fileExists("packages/typescript-config/base.json")', text)

    def test_init_header_names_what_it_writes(self) -> None:
        header = (HERE / "init-monorepo.sh").read_text(encoding="utf-8").split("set -euo")[0]
        writes = header[header.index("# Writes:"):].split("\n# Idempotent")[0].split("No tsconfig")[0]
        self.assertNotIn("tsconfig.base.json", writes)   # it may say it does NOT write one
        self.assertFalse((self.root / "tsconfig.base.json").exists())

    # --- packages resolve through `exports` (2026-12-28) ---------------------------------------------
    # base.json used to carry `baseUrl` + `paths: packages/<pkg>/src/*`: the folder was relative to
    # packages/typescript-config/, so nothing resolved; and an app with its own `paths` drops them anyway.

    def options(self, preset: str) -> dict:
        text = (self.root / "packages" / "typescript-config" / preset).read_text(encoding="utf-8")
        return json.loads(text)["compilerOptions"]

    def target(self, spec: str) -> Path | None:
        """The file an import reaches through the package's `exports`, as TypeScript and Metro read them."""
        pkg, _, sub = spec[len(f"@{SLUG}/"):].partition("/")
        exports = json.loads((self.root / "packages" / pkg / "package.json").read_text(encoding="utf-8"))["exports"]
        key = f"./{sub}" if sub else "."
        hit = exports.get(key) or (exports["./*"].replace("*", sub) if "./*" in exports else None)
        return self.root / "packages" / pkg / hit if hit else None

    def test_presets_have_no_paths_and_no_base_url(self) -> None:
        for preset in ("base.json", "nextjs.json", "react-native.json"):
            options = self.options(preset)
            self.assertNotIn("paths", options, preset)
            self.assertNotIn("baseUrl", options, preset)      # an error in TypeScript 6, removed in 7
        for preset in ("base.json", "nextjs.json", "react-native.json"):
            merged = {**self.options("base.json"), **self.options(preset)}
            self.assertEqual(merged["moduleResolution"], "Bundler", preset)   # "Node" does not read exports

    def test_documented_imports_reach_a_file(self) -> None:
        src = self.root / "packages"
        (src / "shared/src/types/database.ts").write_text("export type Database = {};\n", encoding="utf-8")
        (src / "api/src/client.ts").write_text("export {};\n", encoding="utf-8")
        for spec in ("shared", "shared/types", "shared/types/database", "shared/validators", "shared/utils",
                     "api", "api/client", "design"):
            found = self.target(f"@{SLUG}/{spec}")
            self.assertTrue(found and found.is_file(), f"@{SLUG}/{spec} -> {found}")
        for spec in ("tokens", "theme.css", "tailwind", "nativewind"):   # files Step 3 writes from DESIGN.md
            self.assertIsNotNone(self.target(f"@{SLUG}/design/{spec}"), spec)

    def test_no_package_sets_root_dir_and_all_link_the_preset(self) -> None:
        for pkg in ("shared", "api", "design"):
            tsconfig = json.loads((self.root / "packages" / pkg / "tsconfig.json").read_text(encoding="utf-8"))
            self.assertNotIn("rootDir", tsconfig["compilerOptions"], pkg)   # TS6059 on another package's source
            manifest = json.loads((self.root / "packages" / pkg / "package.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["devDependencies"][f"@{SLUG}/typescript-config"], "workspace:*", pkg)

    def test_topologies_without_mobile_get_no_design_package(self) -> None:
        for topology in ("web-only", "web-agent"):
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(["bash", str(HERE / "init-monorepo.sh"), tmp, SLUG, topology], check=True,
                               capture_output=True)
                self.assertTrue((Path(tmp) / "packages/shared/package.json").is_file())
                self.assertFalse((Path(tmp) / "packages/design").exists())

    def test_the_skills_do_not_teach_the_broken_forms(self) -> None:
        suite = HERE.parent.parent
        for skill in ("monorepo-bootstrap", "monorepo-add-shared-package", "monorepo-sync-types"):
            if not (suite / skill).is_dir():
                continue   # installed alone
            for md in [suite / skill / "SKILL.md", *(suite / skill / "references").glob("*.md")]:
                text = md.read_text(encoding="utf-8")
                for bad in (r'"baseUrl"\s*:', r"\[\s*\"packages/[^\"]+/src/\*\"", r'"\./\*": "\./src/\*",?\n',
                            r"disableHierarchicalLookup\s*=\s*true"):
                    self.assertIsNone(re.search(bad, text), f"{md.name} of {skill}: {bad}")

    @staticmethod
    def app(root: Path, name: str, files: dict[str, str]) -> None:
        for rel, text in files.items():
            path = root / "apps" / name / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def patch(self, script: str, *args: str) -> str:
        r = subprocess.run(["bash", str(HERE / script), str(self.root), SLUG, *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    @unittest.skipUnless(shutil.which("node"), "the patch scripts need node")
    def test_web_patch_runs_on_a_scaffolded_app(self) -> None:
        # it used to stop at "already scaffolded", --patch or not, so the packages were never wired
        self.app(self.root, "web", {"package.json": "{}", "tsconfig.json": "{}",
                                    "app/globals.css": '@import "tailwindcss";\n'})
        self.patch("scaffold-web.sh", "shadcn", "--patch")
        web = self.root / "apps" / "web"
        self.assertEqual(json.loads((web / "package.json").read_text())["dependencies"][f"@{SLUG}/shared"], "workspace:*")
        self.assertIn(f"@{SLUG}/design/theme.css", (web / "app/globals.css").read_text())

    @unittest.skipUnless(shutil.which("node"), "the patch scripts need node")
    def test_mobile_patch_leaves_the_workspace_to_expo(self) -> None:
        # with pnpm's isolated node_modules, disableHierarchicalLookup stops the bundle
        self.app(self.root, "mobile", {
            "package.json": "{}", "tsconfig.json": "{}",
            "tailwind.config.js": "module.exports = { presets: [require('nativewind/preset')] };\n",
            "metro.config.js": "config.watchFolders = [root];\nconfig.resolver.disableHierarchicalLookup = true;\n"})
        self.patch("scaffold-mobile.sh", "--patch")
        metro = (self.root / "apps/mobile/metro.config.js").read_text()
        self.assertIn("withNativeWind", metro)
        for setting in ("watchFolders", "nodeModulesPaths", "disableHierarchicalLookup"):
            self.assertNotIn(setting, metro)


if __name__ == "__main__":
    unittest.main()
