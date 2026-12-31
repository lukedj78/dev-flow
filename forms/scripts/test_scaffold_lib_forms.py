"""The scaffold on a throwaway project: python3 -m unittest test_scaffold_lib_forms"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHADCN_TOAST = '"use client"\n\nconst toast = ToastPrimitive.createToastManager()\n'
UI_AGENT_TOAST = "import { toast as sdkToast } from '@ui-sdk/react/toast'\nconst toast = Object.assign(sdkToast, {\n    add({ timeout, ...options }) {\n      return sdkToast(options)\n    },\n})\n"


class Scaffold(unittest.TestCase):
    def run_it(self, library="tanstack-form", ui=None, app=".", extra=None, **stack):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        for d in (f"{app}/app", ".workflow", "components/ui"):
            (root / d).mkdir(parents=True)
        for name, body in (ui or {}).items():
            (root / "components/ui" / name).write_text(body)
        for name, body in (extra or {}).items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(body)
        meta = {"stack": {"framework": "next", "nextjs_version": "16", "forms": library, **stack}, "history": []}
        (root / ".workflow/meta.json").write_text(json.dumps(meta))
        r = subprocess.run([sys.executable, str(HERE / "scaffold_lib_forms.py"), "--root", str(root)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return {p.name: p.read_text() for p in (root / app / "lib/forms").iterdir()}, r.stdout + r.stderr

    def test_both_backends_write_every_file_their_index_exports(self):
        for library in ("tanstack-form", "react-hook-form"):
            files, _ = self.run_it(library)
            for line in files["index.ts"].splitlines():
                name = line.split('"./')[1].split('"')[0]
                self.assertTrue(f"{name}.ts" in files or f"{name}.tsx" in files, f"{library}: {name}")

    def test_a_ui_sdk_toast_counts_as_installed_and_is_mounted_from_a_client_component(self):
        files, out = self.run_it(ui={"toast.tsx": UI_AGENT_TOAST}, ui_registry={"namespace": "@ui-agent"})
        self.assertNotIn("No toast primitive found", out)
        self.assertIn("app/toast-host.tsx", out)
        self.assertIn("@ui-agent/field", out)
        self.assertIn("toast.add({", files["mapFormError.ts"])

    def test_shadcn_toast_is_mounted_directly(self):
        _, out = self.run_it(ui={"toast.tsx": SHADCN_TOAST})
        self.assertNotIn("No toast primitive found", out)
        self.assertNotIn("toast-host", out)

    def test_sonner_and_nothing_installed(self):
        files, _ = self.run_it(ui={"sonner.tsx": '"use client"\n'})
        self.assertIn('from "sonner"', files["mapFormError.ts"])
        _, out = self.run_it()
        self.assertIn("No toast primitive found", out)

    def test_the_sentences_follow_the_project_language(self):
        files, _ = self.run_it(locales=["en", "it"])
        self.assertIn("Network error", files["messages.ts"])
        files, _ = self.run_it(locales=["it"])
        self.assertIn("Errore di rete", files["messages.ts"])
        self.assertNotIn("attention", files["messages.ts"])

    def test_next_intl_reads_keys_and_the_script_prints_them(self):
        files, out = self.run_it(i18n="next-intl", locales=["en", "it", "fr"])
        self.assertIn('useTranslations("forms.toolkit")', files["messages.ts"])
        self.assertIn("Errore di rete", out)
        self.assertIn("fr: ", out)
        self.assertIn("translate it", out)

    def test_no_sentence_is_left_outside_messages(self):
        for library in ("tanstack-form", "react-hook-form"):
            files, _ = self.run_it(library)
            self.assertNotRegex(files["mapFormError.ts"], r'notifyError\("')

    def test_next_intl_in_the_project_counts_when_meta_does_not_say(self):
        files, out = self.run_it(extra={"package.json": '{"dependencies": {"next-intl": "4.17.4"}}', "messages/it.json": "{}", "messages/en.json": "{}"})
        self.assertIn("useTranslations", files["messages.ts"])
        self.assertIn("stack.i18n is not set", out)
        self.assertIn("en, it", out)

    def test_an_unknown_language_is_said_and_a_known_one_is_not(self):
        _, out = self.run_it()
        self.assertIn("stack.locales is not set", out)
        _, out = self.run_it(locales=["it"])
        self.assertNotIn("is not set", out)

    def test_a_shadcn_monorepo_writes_in_the_app_and_imports_from_the_ui_package(self):
        web = {"framework": "next", "nextjs_version": "16", "forms": "tanstack-form", "locales": ["en"]}
        files, out = self.run_it(app="apps/web", framework="monorepo", monorepo={"web": web}, extra={
            "apps/web/components.json": '{"aliases": {"ui": "@workspace/ui/components"}}',
            "packages/ui/package.json": '{"name": "@workspace/ui", "exports": {"./components/*": "./src/components/*.tsx"}}',
            "packages/ui/src/components/toast.tsx": UI_AGENT_TOAST})
        self.assertNotIn("No toast primitive found", out)
        self.assertIn('from "@workspace/ui/components/toast"', files["mapFormError.ts"])
        self.assertIn('from "@workspace/ui/components/field"', files["FormField.tsx"])
        self.assertNotIn("@/components/ui", "".join(files.values()))


if __name__ == "__main__":
    unittest.main()
