"""Tests for check_ui_registry.py: each rule against the shape that broke a measured install (2026-11-26, 2026-12-02), and its fix."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import check_ui_registry as c  # noqa: E402

BASE = "https://ds.example/r/"
V = "0.1.0-beta.17"


def item(name, deps=(), reg=(), files=(), type_="registry:ui"):
    return {"name": name, "type": type_, "dependencies": list(deps), "registryDependencies": list(reg), "files": list(files)}


def ui_file(path, content="export const x = 1\n", type_="registry:ui"):
    return {"path": path, "type": type_, "content": content}


BUTTON = "'use client'\nexport function buttonClass(p) { return '' }\nexport function Button(p) { return <button {...p} /> }\n"
TOOLTIP = ("import { TooltipTrigger as Primitive } from '@ui-sdk/react/tooltip'\nimport { buttonClass, type ButtonSize } from '@/components/ui/button'\n"
           "export function TooltipTrigger({ variant, ...p }) { return <Primitive className={variant && buttonClass({ variant })} {...p} /> }\n")
TOAST = ("import { ToastRegion } from '@ui-sdk/react/toast'\nexport function Toaster() {\n  return <ToastRegion {...{\n"
         "    children: (item) => (\n      <p>{item.title}</p>\n    ),\n  }} />\n}\n")
METER = ("import { MeterTrack } from '@ui-sdk/react/meter'\nexport const Ring = () => (\n  <MeterTrack>\n"
         "    {(state: { percent: number }) => <b>{state.percent}</b>}\n  </MeterTrack>\n)\n")


class Items(unittest.TestCase):
    def run_items(self, served, names, version=V, shape="monorepo"):
        def get(url):
            name = url.rsplit("/", 1)[1].removesuffix(".json")
            if name not in served:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO())
            return served[name]

        return c.check_items(BASE, names, version, get=get, shape=shape)

    def codes(self, findings):
        return sorted({f["code"] for f in findings})

    def test_a_clean_item_and_its_dependencies(self):
        served = {
            "button": item("button", [f"@ui-sdk/react@{V}", "cva@0.7.1"], [f"{BASE}utils.json"], [ui_file("ui/button.tsx")]),
            "utils": item("utils", ["cn@0.5.2"], type_="registry:lib"),
        }
        self.assertEqual(self.run_items(served, ["button"]), [])

    def test_stops_on_another_ui_sdk_version_and_a_second_behaviour_library(self):
        served = {"x": item("x", ["@ui-sdk/react@0.1.0-beta.6", "@shadcn/react@0.3.1", "@radix-ui/react-slot@1.0.0"])}
        found = self.run_items(served, ["x"])
        self.assertEqual(self.codes(found), ["U1", "U2"])
        self.assertTrue(all(f["level"] == "stop" for f in found))

    def test_warns_on_unpinned_dependencies_and_css_outside_a_theme(self):
        served = {
            "map": item("map", ["geojson", "leaflet@^1.9.0"], files=[ui_file("styles/map.css", "")]),
            "theme": item("theme", files=[ui_file("styles/dark.css", "")], type_="registry:theme"),
        }
        found = self.run_items(served, ["map", "theme"])
        self.assertEqual(self.codes(found), ["U3", "U4"])
        self.assertTrue(all(f["where"] == "map" for f in found), "a theme may ship CSS")

    def test_stops_on_a_block_copied_as_is_and_on_a_local_origin(self):
        block = ui_file("blocks/login/form.tsx", "'use client'\nimport { Card } from '@/components/ui/card'\n", "registry:file")
        served = {
            "login": item("login", reg=["http://localhost:5174/r/card.json"], files=[block], type_="registry:block"),
            "card": item("card"),
        }
        found = self.run_items(served, ["login"])
        self.assertEqual(self.codes(found), ["U5", "U6"])
        self.assertEqual(len([f for f in found if f["code"] == "U6"]), 1, "one finding per local origin")

    def test_a_block_copied_as_is_resolves_in_a_single_app(self):
        block = ui_file("blocks/login/form.tsx", "'use client'\nimport { Card } from '@/components/ui/card'\n", "registry:file")
        served = {"login": item("login", files=[block], type_="registry:block")}
        self.assertEqual(self.run_items(served, ["login"], shape="single"), [])

    def test_stops_on_an_item_the_registry_lists_but_does_not_serve(self):
        # measured 2026-12-02: shop-01 is in registry.json and answers 404; a traceback told nobody which one
        served = {"page": item("page", reg=[f"{BASE}shop-01.json"])}
        found = self.run_items(served, ["page", "missing"])
        self.assertEqual(self.codes(found), ["U8"])
        self.assertEqual(sorted(f["where"].rsplit("/", 1)[1] for f in found), ["missing.json", "shop-01.json"])

    def test_a_paid_item_is_not_a_broken_one(self):
        def get(url):
            raise urllib.error.HTTPError(url, 402 if "pro" in url else 500, "no", None, io.BytesIO())
        found = c.check_items(BASE, ["pro-01", "down"], "1", get=get)
        self.assertEqual([(f["code"], f["level"]) for f in found], [("U9", "warn"), ("U8", "stop"), ("U9", "stop")])
        free = c.check_items(BASE, ["pro-01", "ok"], "1", get=lambda u: get(u) if "pro" in u else item("ok"))
        self.assertEqual([(f["code"], f["level"]) for f in free], [("U9", "warn")])

    def test_warns_on_handlers_without_use_client(self):
        served = {"f": item("f", files=[ui_file("f.tsx", "export function F() { return <form onSubmit={() => {}} /> }\n")])}
        self.assertEqual(self.codes(self.run_items(served, ["f"])), ["U7"])
        served["f"]["files"][0]["content"] = "'use client'\n" + served["f"]["files"][0]["content"]
        self.assertEqual(self.run_items(served, ["f"]), [])

    def test_warns_on_a_function_that_crosses_to_client_code(self):
        # ui-agent's toast, alert-dialog and tooltip, 2026-12-30: no handler and no hook, and `next build` stopped on each
        served = {
            "button": item("button", files=[ui_file("registry/kit/ui/button.tsx", BUTTON)]),
            "tooltip": item("tooltip", reg=[f"{BASE}button.json"], files=[ui_file("registry/kit/ui/tooltip.tsx", TOOLTIP)]),
            "toast": item("toast", files=[ui_file("registry/kit/ui/toast.tsx", TOAST)]),
            "meter": item("meter", files=[ui_file("registry/kit/ui/meter.tsx", METER)]),
        }
        found = self.run_items(served, ["tooltip", "toast", "meter"])
        self.assertEqual({(f["code"], f["level"], f["where"]) for f in found}, {("U7", "warn", n) for n in ("tooltip", "toast", "meter")})
        self.assertIn("buttonClass()", next(f["what"] for f in found if f["where"] == "tooltip"))

    def test_a_plain_wrapper_needs_no_directive(self):
        plain = {
            # renders client components, lists with map, types a callback, and names the call only in a comment
            "card.tsx": "import { Button } from './button'\nimport { cn } from '@/lib/cn'\n// buttonClass({}) is not used here\n"
                        "export function C({ rows }: { rows: string[]; children: (x: string) => ReactNode }) {\n"
                        "  return <div className={cn('a')}>{rows.map((r) => <Button key={r}>{r}</Button>)}</div>\n}\n",
            # a type is not a value: it does not cross
            "link.tsx": "import { type buttonClass, Button } from './button'\nexport const L = () => <Button />\n",
            # a function passed to a component that is not @ui-sdk/react's: it may be a server component
            "list.tsx": "import { List } from './rows'\nexport const X = () => <List>{(r) => <b>{r}</b>}</List>\n",
        }
        files = {f"ui/{k}": v for k, v in plain.items()} | {"ui/button.tsx": BUTTON}
        self.assertEqual(c.needs_client(files), [])


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        w = lambda rel, data: (self.root / rel).parent.mkdir(parents=True, exist_ok=True) or (self.root / rel).write_text(
            data if isinstance(data, str) else json.dumps(data)
        )
        self.w = w
        w("package.json", {"name": "mono", "devDependencies": {"turbo": "2.0.0"}})
        w("packages/ui/package.json", {"name": "@workspace/ui", "dependencies": {"@ui-sdk/react": V}})
        w("packages/ui/components.json", {"tailwind": {"css": "src/styles/globals.css"}})
        w("packages/ui/src/styles/globals.css", f'{c.LAYER_ORDER}\n@import "tailwindcss";\n@layer ui-sdk {{}}\n')
        w("apps/web/package.json", {"name": "web", "dependencies": {"next": "16.4.6", "react": "19.3.1", "@ui-sdk/react": V}})
        w("apps/web/components.json", {"aliases": {"lib": "@workspace/ui/lib", "ui": "@workspace/ui/components"}})
        w("apps/web/app/page.tsx", "import { Button } from '@workspace/ui/components/button'\nimport Link from 'next/link'\n")
        w("apps/web/components/agent/bridge.ts", "import { createAgent } from '@ui-sdk/react/agent'\n")

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self):
        return sorted({f["code"] for f in c.check_project(self.root)})

    def test_the_fixed_monorepo_is_clean(self):
        self.assertEqual(self.codes(), [])

    def test_a_kit_file_that_needs_use_client(self):
        self.w("packages/ui/src/components/button.tsx", BUTTON)
        self.w("packages/ui/src/components/tooltip.tsx", TOOLTIP.replace("@/components/ui/button", "@workspace/ui/components/button"))
        [found] = c.check_project(self.root)
        self.assertEqual((found["code"], found["level"], found["where"]), ("P9", "warn", "packages/ui/src/components/tooltip.tsx"))
        self.w("packages/ui/src/components/tooltip.tsx", "'use client'\n" + TOOLTIP)
        self.assertEqual(self.codes(), [])

    def test_the_template_lib_alias(self):
        self.w("apps/web/components.json", {"aliases": {"lib": "@/lib"}})
        self.assertEqual(self.codes(), ["P1"])

    def test_the_layer_order_missing_or_after_tailwind(self):
        self.w("packages/ui/src/styles/globals.css", '@import "tailwindcss";\n@layer ui-sdk {}\n')
        self.assertEqual(self.codes(), ["P2"])
        self.w("packages/ui/src/styles/globals.css", f'@import "tailwindcss";\n{c.LAYER_ORDER}\n')
        self.assertEqual(self.codes(), ["P2"])

    def test_two_copies_of_ui_sdk_core(self):
        self.w("pnpm-lock.yaml", "packages:\n\n  '@ui-sdk/core@0.1.0-beta.17':\n    x: 1\n\n  '@ui-sdk/core@0.1.0-beta.16':\n    x: 1\n")
        self.assertEqual(self.codes(), ["P3"])

    def test_an_app_file_importing_what_only_packages_ui_declares(self):
        self.w("apps/web/package.json", {"name": "web", "dependencies": {"next": "16.4.6", "react": "19.3.1"}})
        self.assertEqual(self.codes(), ["P4"])

    def test_sql_in_a_string_is_not_an_import(self):
        # measured on a real app: a test's `select … from "user"` read as a package `user`
        self.w("apps/web/e2e/harness.ts", 'import pg from "pg"\nconst q = `select id from "user" where x = 1`\n')
        self.w("apps/web/package.json", {"name": "web", "dependencies": {"next": "16.4.6", "react": "19.3.1", "@ui-sdk/react": V, "pg": "8.0.0"}})
        self.assertEqual(self.codes(), [])

    def test_multiline_and_dynamic_imports_are_still_read(self):
        self.w("apps/web/lib/x.ts", 'import {\n  a,\n  b,\n} from "missing-pkg"\nconst m = await import("other-missing")\n')
        found = [f for f in c.check_project(self.root) if f["code"] == "P4"]
        self.assertEqual(sorted(f["what"].split()[1] for f in found), ["missing-pkg,", "other-missing,"])

    def test_an_alias_import_left_unrewritten(self):
        self.w("apps/web/components/blocks/login.tsx", "import { Card } from '@/components/ui/card'\n")
        self.assertEqual(self.codes(), ["P5"])

    def test_the_template_behaviour_library_left_in_packages_ui(self):
        # measured 2026-12-02: shadcn 4.23.1's monorepo template ships @base-ui/react and a Base UI button
        self.w("packages/ui/package.json", {"name": "@workspace/ui", "dependencies": {"@ui-sdk/react": V, "@base-ui/react": "1.9.0"}})
        self.assertEqual(self.codes(), ["P6"])
        self.assertEqual(c.check_project(self.root, allow=("@base-ui/react",)), [], "a recorded exception is passed by name")

    def test_the_template_tsconfig_through_a_workspace_package(self):
        # the template's packages/typescript-config/base.json: NodeNext (262 errors) and lib es2022 (Intl useGrouping)
        base = {"compilerOptions": {"module": "NodeNext", "moduleResolution": "NodeNext", "lib": ["es2022", "DOM"], "strict": True}}
        nextjs = {"extends": "./base.json", "compilerOptions": {"module": "ESNext", "moduleResolution": "Bundler"}}
        for d in ("node_modules/@workspace/typescript-config", "apps/web/node_modules/@workspace/typescript-config"):
            self.w(f"{d}/base.json", base)
            self.w(f"{d}/nextjs.json", nextjs)
        self.w("packages/ui/node_modules/@workspace/typescript-config/base.json", base)
        self.w("packages/ui/tsconfig.json", '{\n  // the template\n  "extends": "@workspace/typescript-config/base.json",\n  "compilerOptions": { "paths": { "@workspace/ui/*": ["./src/*"] } },\n  "include": ["**/*.ts",],\n}\n')
        self.w("apps/web/tsconfig.json", {"extends": "@workspace/typescript-config/nextjs.json", "compilerOptions": {"paths": {"@/*": ["./*"]}}})
        found = [(f["where"], f["what"].split()[0]) for f in c.check_project(self.root)]
        self.assertEqual(sorted(found), [("apps/web/tsconfig.json", "lib"), ("packages/ui/tsconfig.json", "lib"), ("packages/ui/tsconfig.json", "moduleResolution")])
        base["compilerOptions"].update(module="ESNext", moduleResolution="Bundler", lib=["ES2023", "DOM"])
        for d in ("node_modules", "apps/web/node_modules", "packages/ui/node_modules"):
            self.w(f"{d}/@workspace/typescript-config/base.json", base)
        self.assertEqual(self.codes(), [])


class SingleApp(unittest.TestCase):
    """A create-next-app@16 root with the registry installed as measured on 2026-12-02 (`@/` aliases, one package.json)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

        def w(rel, data):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(data if isinstance(data, str) else json.dumps(data))

        self.w = w
        w("package.json", {"name": "dealhunter", "dependencies": {"next": "16.5.0", "react": "19.3.1", "@ui-sdk/core": V, "@ui-sdk/react": V, "cn": "0.5.2"}})
        w("components.json", {"tailwind": {"css": "app/globals.css"}, "aliases": {"lib": "@/lib", "ui": "@/components/ui"}, "registries": {"@ui-agent": "https://ds.example/r/{name}.json"}})
        w("tsconfig.json", {"compilerOptions": {"lib": ["dom", "dom.iterable", "esnext"], "moduleResolution": "bundler", "paths": {"@/*": ["./*"]}}, "include": ["**/*.ts"]})
        w("app/globals.css", f'{c.LAYER_ORDER}\n@import "tailwindcss";\n\n:root {{\n  --page: #f5f5f5;\n}}\n\n@layer base {{\n  body {{ background: var(--page); }}\n}}\n')
        w("app/page.tsx", "import { Block } from '@/components/blocks/login-01/block'\nimport Link from 'next/link'\n")
        w("components/ui/button.tsx", "'use client'\nimport { cn } from '@/lib/cn'\nimport { createButton } from '@ui-sdk/react/button'\n")
        w("lib/cn.ts", "import { createCn } from 'cn/config'\n")
        w("components/agent/bridge.ts", "import { createAgent } from '@ui-sdk/react/agent'\n")
        w("node_modules/left-pad/index.ts", "import x from 'not-a-dep'\n")

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self, **kw):
        return sorted({f["code"] for f in c.check_project(self.root, **kw)})

    def test_the_measured_install_is_clean_and_read_as_a_single_app(self):
        # the monorepo rules would have given 188 false P5 here: `@/components/ui/…` is the app's own path
        self.assertEqual(self.codes(), [])
        self.assertEqual(self.codes(shape="single"), [])

    def test_the_template_globals_left_under_the_tokens(self):
        self.w("app/globals.css", f'{c.LAYER_ORDER}\n@import "tailwindcss";\n\n@media (prefers-color-scheme: dark) {{\n  :root {{ --background: #0a0a0a; }}\n}}\n\nbody {{\n  font-family: Arial, Helvetica, sans-serif;\n}}\n\n@layer base {{ body {{ color: red; }} }}\n')
        found = c.check_project(self.root)
        self.assertEqual([f["code"] for f in found], ["P8", "P8"], "two template rules; the one inside @layer base is the design system's")

    def test_shadcn_init_with_the_base_style(self):
        # measured: `shadcn init <origin>/r/base.json` adds radix-ui (base has no `extends: "none"`) and no layer line
        self.w("package.json", {"name": "dealhunter", "dependencies": {"next": "16.5.0", "@ui-sdk/react": V, "cn": "0.5.2", "radix-ui": "1.8.1"}})
        self.w("app/globals.css", '@import "tailwindcss";\n@import "tw-animate-css";\n@layer ui-sdk {}\n')
        self.assertEqual(self.codes(), ["P2", "P6"])

    def test_an_import_no_item_declared(self):
        self.w("components/ui/chart.tsx", "import { scaleLinear } from 'd3-scale'\n")
        found = [f for f in c.check_project(self.root) if f["code"] == "P4"]
        self.assertEqual(len(found), 1)
        self.assertIn("did not declare it", found[0]["what"])

    def test_an_old_lib(self):
        self.w("tsconfig.json", {"compilerOptions": {"target": "ES2017", "moduleResolution": "bundler"}})
        self.assertEqual(self.codes(), ["P7"])


if __name__ == "__main__":
    unittest.main()
