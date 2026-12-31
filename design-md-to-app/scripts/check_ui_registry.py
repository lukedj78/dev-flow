#!/usr/bin/env python3
"""Checks for a UI SDK design-system registry installed into a project: a single Next.js app, or a monorepo's packages/ui.

Every rule here was a failure measured on a real install of ui-agent's registry (UI SDK 0.1.0-beta.17):
into a shadcn monorepo on 2026-11-26, and on 2026-12-02 into a fresh create-next-app@16 and the shadcn 4.23.1
monorepo template (`references/ui-sdk-registry.md` has the account).

  check_ui_registry.py items   <base-url> <name>... --version 0.1.0-beta.17 [--shape single|monorepo] [--json]
      Before installing: the items and everything they pull in, read from the registry. Exit 1 on a stop,
      3 when only warnings need a person, 0 clean.
  check_ui_registry.py project <root> [--shape single|monorepo] [--ui-package packages/ui] [--app apps/web]
                               [--allow <package>]... [--json]
      After installing: what the install left in the project. The shape is read from the root when not given:
      packages/ui/package.json makes it a monorepo, a components.json at the root a single app. Same exit codes.

Standard library only; `items` fetches over HTTP(S), `project` reads files.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlparse

BEHAVIOUR_LIBS = ("@shadcn/react", "radix-ui", "@base-ui/react")
LAYER_ORDER = "@layer ui-sdk, theme, base, components, utilities;"
CLIENT_SIGNS = re.compile(r"\b(on[A-Z][A-Za-z]+=\{|use(State|Effect|Ref|Reducer|Context|Callback|Memo|LayoutEffect)\()")
ALIAS_IMPORT = re.compile(r"""from\s+['"](@/(?:components/ui|lib)/[^'"]+)['"]""")
COMMENT = re.compile(r"/\*.*?\*/|(?<![:'\"\w])//[^\n]*", re.S)
USE_CLIENT = re.compile(r"""\s*['"]use client['"]""")
# A function written as a JSX child or prop, `{(x) => …}` or `={x => …}`, or as one in a props object (`children: (x) => <…>`; a type
# has no JSX after the arrow). It cannot cross from the server to a client component.
FUNCTION_PASSED = re.compile(r"(?:=|>)\s*\{\s*(?:async\s*)?(?:\([^()]*\)|\w+)\s*=>|\b(?:children|render)\s*:\s*(?:\([^()]*\)|\w+)\s*=>\s*\(?\s*<")
VALUE_IMPORT = re.compile(r"""^\s*import\s+(?!type\b)([^;'"]*?)\sfrom\s*['"]([^'"]+)['"]""", re.M)


def finding(code: str, level: str, where: str, what: str) -> dict:
    return {"code": code, "level": level, "where": where, "what": what}


def module_key(path: str) -> str:
    """`registry/kit/ui/button.tsx` and `@/components/ui/button` → `ui/button`: the last two parts, without the extension."""
    return "/".join(re.sub(r"\.(tsx?|jsx?)$", "", path).split("/")[-2:])


def needs_client(files: dict[str, str]) -> list[tuple[str, str]]:
    """(path, why) for each .tsx that has no 'use client' and breaks when a server component renders it.

    Three ways, the last two measured on ui-agent's toast, alert-dialog and tooltip (2026-12-30, Next 16.5.3): its own handlers
    or hooks; a function handed to a component of @ui-sdk/react, which is client code; a call to a function that a 'use client'
    file exports (`buttonClass()`): there the server has a reference, not the function. `files` is path → source, and holds the
    imported files too: a call to a file that is not among them is not seen."""
    code = {p: COMMENT.sub("", t) for p, t in files.items()}
    client = {module_key(p) for p, t in code.items() if USE_CLIENT.match(t)}
    out = []
    for path, text in sorted(code.items()):
        if not path.endswith(".tsx") or USE_CLIENT.match(text):
            continue
        if CLIENT_SIGNS.search(text):
            out.append((path, "uses handlers or hooks"))
            continue
        imports = VALUE_IMPORT.findall(text)
        if FUNCTION_PASSED.search(text) and any(spec.startswith("@ui-sdk/react") for _, spec in imports):
            out.append((path, "passes a function to a component of @ui-sdk/react"))
            continue
        for names, spec in imports:
            key = module_key(f"{path.rsplit('/', 1)[0]}/{spec[2:]}" if spec.startswith("./") else spec)
            if key not in client:
                continue
            local = [n.split(" as ")[-1].strip() for n in re.sub(r"[{}]", ",", names).split(",") if not n.strip().startswith("type ")]
            called = next((n for n in local if re.fullmatch(r"[a-z]\w*", n) and re.search(rf"(?<![\w.]){n}\(", text)), None)
            if called:
                out.append((path, f"calls {called}(), which {spec} exports as client code"))
                break
    return out


def dep_name_version(dep: str) -> tuple[str, str | None]:
    m = re.match(r"^(@?[^@]+)@(.+)$", dep)
    return (m.group(1), m.group(2)) if m else (dep, None)


def fetch(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=20) as r:  # noqa: S310 — the registry URL the user named
        return json.loads(r.read())


def item_url(base: str, name: str) -> str:
    return name if "://" in name else urljoin(base.rstrip("/") + "/", f"{name}.json")


def check_items(base: str, names: list[str], version: str, get=fetch, shape: str = "monorepo") -> list[dict]:
    """The items and their registryDependencies, transitively, each read once."""
    out: list[dict] = []
    seen: set[str] = set()
    local_origins: dict[str, int] = {}
    sources: dict[str, str] = {}
    owner: dict[str, str] = {}
    queue = [item_url(base, n) for n in names]
    read = 0
    while queue:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            item = get(url)
        except (urllib.error.URLError, OSError, ValueError) as e:
            if isinstance(e, urllib.error.HTTPError):
                e.close()
                if e.code in (401, 402, 403):
                    out.append(finding("U9", "warn", url, f"needs an account or a licence{', or refuses this client' if e.code == 403 else ''} (HTTP {e.code}): nothing to rebuild. "
                                       "Installed with a key when the project has one (`headers` in components.json); without, pick a free item. "
                                       "Paying is the user's choice. Its contents were not checked"))
                    continue
            # Measured 2026-12-02: 86 of the 1160 items ui-agent's registry.json lists answered 404 (shop-01 among them).
            out.append(finding("U8", "stop", url, f"not served ({e}): it is listed or required, and this address does not give it. Some registries answer so for an item that is paid for or needs a key: "
                                   "look at its page, or ask with the project's key. Neither: its owner has to publish it, or pick another item"))
            continue
        read += 1
        name = item.get("name", url)
        for dep in item.get("registryDependencies", []):
            host = urlparse(dep).hostname if "://" in dep else None
            if host in ("localhost", "127.0.0.1", "::1"):
                origin = f"{urlparse(dep).scheme}://{urlparse(dep).netloc}"
                local_origins[origin] = local_origins.get(origin, 0) + 1
            queue.append(dep if "://" in dep else item_url(base, dep))
        for dep in item.get("dependencies", []):
            pkg, ver = dep_name_version(dep)
            if pkg in ("@ui-sdk/core", "@ui-sdk/react") and ver != version:
                out.append(finding("U1", "stop", name, f"{pkg}@{ver} — the project pins {version} exactly: regenerate the registry"))
            if pkg in BEHAVIOUR_LIBS or pkg.startswith("@radix-ui/"):
                out.append(finding("U2", "stop", name, f"depends on {pkg}: a second behaviour library beside UI SDK (golden rule 3) — fix the item or record an exception"))
            if ver is None:
                out.append(finding("U4", "warn", name, f"{pkg} has no version: pin it in the registry"))
            elif ver[0] in "^~":
                out.append(finding("U4", "warn", name, f"{dep}: a range, not an exact version"))
        for f in item.get("files", []):
            path, ftype, content = f.get("path", ""), f.get("type", ""), f.get("content", "")
            if path.endswith(".css") and item.get("type") != "registry:theme":
                out.append(finding("U3", "warn", name, f"{path}: CSS outside a theme item — tokens belong in globals.css"))
            # In a single app `@/components/ui/…` and `@/lib/…` exist, so a file copied as is still resolves.
            if shape == "monorepo" and ftype == "registry:file" and ALIAS_IMPORT.search(content):
                alias = ALIAS_IMPORT.search(content).group(1)
                out.append(finding("U5", "stop", name, f"{path} is registry:file, copied as is: its import {alias} is not rewritten and does not exist in a monorepo — type it registry:component"))
            sources[path] = content
            owner.setdefault(path, name)
    for path, why in needs_client(sources):
        out.append(finding("U7", "warn", owner[path], f"{path} {why} without 'use client': it breaks a server page's prerender"))
    if out and not read and any(f["code"] == "U9" for f in out):
        out.append(finding("U9", "stop", base, "not one item could be read: nothing was checked. Use the project's key, or another registry"))
    for origin, n in local_origins.items():
        out.append(finding("U6", "stop", origin, f"{n} registryDependencies point at {origin}: the registry was built for a local origin — rebuild it with its public one"))
    return out


def deps_of(pkg_json: Path) -> set[str]:
    p = json.loads(pkg_json.read_text())
    return {*p.get("dependencies", {}), *p.get("devDependencies", {}), *p.get("peerDependencies", {})}


# Real module specifiers only: `import … from "x"`, `export … from "x"`, `import "x"` at the start of a statement, and
# `import("x")`. A looser pattern read SQL as imports — `select … from "user"` in a test became a package `user` (P4
# false positive, measured on Agentic Factory's apps/web, 2026-11-26).
STATIC_IMPORT = re.compile(r"""^\s*(?:import|export)\s(?:[^;'"]*?\sfrom\s*)?['"]([^'"]+)['"]""", re.M)
DYNAMIC_IMPORT = re.compile(r"""\bimport\(\s*['"]([^'"]+)['"]\s*\)""")


def import_specs(text: str) -> list[str]:
    return STATIC_IMPORT.findall(text) + DYNAMIC_IMPORT.findall(text)


def package_of(spec: str) -> str | None:
    if spec.startswith((".", "/", "@/", "~/", "node:")):
        return None
    parts = spec.split("/")
    return "/".join(parts[:2]) if spec.startswith("@") else parts[0]


BEHAVIOUR_PKG = re.compile(r"^(radix-ui|@radix-ui/.+|@base-ui/react|@shadcn/react)$")
# create-next-app's globals.css, kept under the merged tokens: outside any @layer it beats every layered rule.
TEMPLATE_RULE = re.compile(r"^(?:html|body)\b|^@media\s*\(\s*prefers-color-scheme")


def top_level_preludes(css: str) -> list[str]:
    """The selector or at-rule before each `{` at depth 0: what is not inside any block, @layer included."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, depth, start = [], 0, 0
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                out.append(css[start:i].strip().split(";")[-1].strip())
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                start = i + 1
        elif ch == ";" and depth == 0:
            start = i + 1
    return out


JSONC_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/|,(?=\s*[}\]])', re.S)


def read_jsonc(path: Path) -> dict:
    """tsconfig is JSON with comments and trailing commas; strings (`"@/*"`, `"**/*.ts"`) are kept whole."""
    text = path.read_text()
    return json.loads(JSONC_TOKEN.sub(lambda m: m.group(0) if m.group(0).startswith('"') else "", text))


def resolve_extends(spec: str, from_dir: Path) -> Path | None:
    if spec.startswith("."):
        p = (from_dir / spec).resolve()
        return p if p.suffix == ".json" else p.with_suffix(".json") if p.with_suffix(".json").exists() else p
    for d in (from_dir, *from_dir.parents):
        p = d / "node_modules" / spec
        if p.exists():
            return p if p.is_file() else p / "tsconfig.json"
    return None


def compiler_options(tsconfig: Path, depth: int = 0) -> dict:
    """compilerOptions after following `extends` (relative or a package), nearest wins."""
    if depth > 8 or not tsconfig or not tsconfig.is_file():
        return {}
    cfg = read_jsonc(tsconfig)
    merged: dict = {}
    ext = cfg.get("extends")
    for spec in ([ext] if isinstance(ext, str) else ext or []):
        parent = resolve_extends(spec, tsconfig.parent)
        if parent:
            merged.update(compiler_options(parent, depth + 1))
    merged.update(cfg.get("compilerOptions", {}))
    return merged


def es_year(name: str) -> int:
    n = name.lower()
    if n == "esnext":
        return 9999
    m = re.match(r"es(\d{4})$", n)
    return int(m.group(1)) if m else {"es5": 2009, "es6": 2015}.get(n, 0)


def check_tsconfig(tsconfig: Path, root: Path) -> list[dict]:
    """P7: what the registry's code needs from the compiler, measured on the shadcn monorepo template."""
    opts = compiler_options(tsconfig)
    where = str(tsconfig.relative_to(root))
    out = []
    res = str(opts.get("moduleResolution", "")).lower()
    if res in ("node16", "nodenext"):
        out.append(finding("P7", "stop", where, f'moduleResolution is {opts["moduleResolution"]}: re-exports without an extension do not resolve (262 errors measured) — set "Bundler" (and "module": "ESNext")'))
    libs = opts.get("lib")
    years = [es_year(x.split(".")[0]) for x in libs] if libs else [es_year(str(opts.get("target", "")))]
    if years and max(years) and max(years) < 2023:
        out.append(finding("P7", "stop", where, f"lib {libs or opts.get('target')} is older than ES2023: the registry's code uses ES2023 APIs (Intl.NumberFormat useGrouping: 'always', measured) — add \"ES2023\" or \"ESNext\""))
    return out


def check_project(root: Path, ui_pkg: str = "packages/ui", app: str = "apps/web", shape: str | None = None, allow: tuple[str, ...] = ()) -> list[dict]:
    root = root.resolve()
    shape = shape or ("monorepo" if (root / ui_pkg / "package.json").exists() else "single")
    if shape == "single":
        ui_pkg = app = "."
    out: list[dict] = []
    ui_dir, app_dir = (root / ui_pkg).resolve(), (root / app).resolve()
    ui_name = json.loads((ui_dir / "package.json").read_text()).get("name", "")
    if shape == "monorepo":
        cj = json.loads((app_dir / "components.json").read_text())
        lib = cj.get("aliases", {}).get("lib")
        if lib != f"{ui_name}/lib":
            out.append(finding("P1", "stop", f"{app}/components.json", f'aliases.lib is {lib!r}: registry:lib items land in the app while packages/ui imports them from {ui_name}/lib — set it to "{ui_name}/lib"'))
    css_path = ui_dir / json.loads((ui_dir / "components.json").read_text())["tailwind"]["css"]
    css_rel = str(css_path.resolve().relative_to(root)) if css_path.exists() else str(css_path)
    css = css_path.read_text() if css_path.exists() else ""
    imp = re.search(r"""@import\s+['"]tailwindcss['"]""", css)
    order = css.find(LAYER_ORDER)
    if imp and (order == -1 or order > imp.start()):
        out.append(finding("P2", "stop", css_rel, f"`{LAYER_ORDER}` must come before @import \"tailwindcss\": without it ui-sdk's layer lands after utilities, and a utility cannot override a component"))
    for prelude in top_level_preludes(css):
        if TEMPLATE_RULE.match(prelude):
            out.append(finding("P8", "stop", css_rel, f"`{prelude}` sits outside any @layer, so it beats the design system's layered rules: the template's `body {{ font-family: Arial }}` and dark `:root` left every page in Arial and dark on a dark OS while the components stayed light (measured) — delete it"))
    lock = root / "pnpm-lock.yaml"
    if lock.exists():
        versions = set(re.findall(r"^\s{2}'?@ui-sdk/core@([^:'(\s]+)", lock.read_text(), re.M))
        if len(versions) > 1:
            out.append(finding("P3", "stop", "pnpm-lock.yaml", f"@ui-sdk/core at {sorted(versions)}: one copy only (pnpm.overrides)"))
    pkg_jsons = sorted({root / "package.json", app_dir / "package.json", ui_dir / "package.json"})
    for pj in pkg_jsons:
        if not pj.exists():
            continue
        for dep in sorted(deps_of(pj)):
            if BEHAVIOUR_PKG.match(dep) and dep not in allow:
                out.append(finding("P6", "stop", str(pj.relative_to(root)), f"depends on {dep}: a second behaviour library beside UI SDK (golden rule 3) — `shadcn init` and the shadcn monorepo template add one (measured). Remove it, or pass --allow {dep} only for an exception the user recorded"))
    tsconfigs = [app_dir / "tsconfig.json"] + ([ui_dir / "tsconfig.json"] if shape == "monorepo" else [])
    for ts in tsconfigs:
        if ts.exists():
            out.extend(check_tsconfig(ts, root))
    # What the install left in the design system's folder: the same rule as U7, for a file installed before it or changed since.
    alias = json.loads((ui_dir / "components.json").read_text()).get("aliases", {}).get("ui", "")
    folders = [d for d in ("components/ui", "src/components/ui", "src/components") if (ui_dir / d).is_dir()]
    if alias.startswith("@/") and (ui_dir / alias[2:]).is_dir():
        folders.insert(0, alias[2:])
    if folders:
        kit = {str(f.relative_to(root)): f.read_text(errors="ignore") for f in sorted((ui_dir / folders[0]).rglob("*.ts*"))}
        out += [finding("P9", "warn", path, f"{why} without 'use client': a server component that renders it stops `next build`. Its registry has to add the line; "
                        "until then render it from a 'use client' component of the app") for path, why in needs_client(kit)]
    # With pnpm a package sees only its own dependencies (and the workspace root's): packages/ui's are not the app's.
    app_deps = deps_of(app_dir / "package.json") | deps_of(root / "package.json") | {ui_name}
    skip = {"node_modules", ".next", ".git", ".turbo", ".workflow"}
    for f in sorted(app_dir.rglob("*.ts*")):
        if skip & set(f.relative_to(app_dir).parts) or f.suffix not in (".ts", ".tsx"):
            continue
        text = f.read_text(errors="ignore")
        for spec in import_specs(text):
            # In a single app `@/components/ui/…` and `@/lib/…` are the project's own paths: P5 is a monorepo rule.
            if shape == "monorepo" and ALIAS_IMPORT.search(f"from '{spec}'"):
                out.append(finding("P5", "stop", str(f.relative_to(root)), f"imports {spec}: it does not exist in the monorepo — the item was copied without rewriting (U5)"))
            pkg = package_of(spec)
            if pkg and pkg not in app_deps:
                why = "with pnpm the app cannot see packages/ui's dependencies" if shape == "monorepo" else "the registry item did not declare it"
                out.append(finding("P4", "stop", str(f.relative_to(root)), f"imports {pkg}, which is not a dependency of {app}: {why} — add it to {app}/package.json"))
    return out


def report(findings: list[dict], as_json: bool) -> int:
    if as_json:
        print(json.dumps(findings, indent=2))
    else:
        for f in findings:
            print(f"{f['level'].upper():5} {f['code']} {f['where']}: {f['what']}")
        print("clean" if not findings else f"{len(findings)} finding(s)")
    if any(f["level"] == "stop" for f in findings):
        return 1
    return 3 if findings else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("items")
    a.add_argument("base")
    a.add_argument("names", nargs="+")
    a.add_argument("--version", required=True)
    a.add_argument("--shape", choices=("single", "monorepo"), default="monorepo", help="U5 is a monorepo rule (default: monorepo)")
    a.add_argument("--json", action="store_true")
    b = sub.add_parser("project")
    b.add_argument("root", type=Path)
    b.add_argument("--ui-package", default="packages/ui")
    b.add_argument("--app", default="apps/web")
    b.add_argument("--shape", choices=("single", "monorepo"), help="read from the root when omitted")
    b.add_argument("--allow", action="append", default=[], help="a behaviour library the user recorded an exception for (P6)")
    b.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "items":
        return report(check_items(args.base, args.names, args.version, shape=args.shape), args.json)
    return report(check_project(args.root.resolve(), args.ui_package, args.app, args.shape, tuple(args.allow)), args.json)


if __name__ == "__main__":
    sys.exit(main())
