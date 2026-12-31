#!/usr/bin/env python3
"""
Scaffold lib/forms/ for a Next.js 16 App Router project.

Reads meta.json#stack.forms to pick the underlying library (TanStack Form
or react-hook-form), then writes the toolkit files into <root>/lib/forms/
with the matching backend. Surface API is identical across both — only the
internals differ.

Idempotent: if lib/forms/index.ts already exists, prints a warning and exits
0 (no overwrite). Pass --force to overwrite.

Refuses to apply if:
- meta.json#stack.framework not in {"next", "monorepo"}
- meta.json#stack.nextjs_version != "16"
- pages/ directory exists (Pages Router) at the project root

After writing the files, appends a history entry to meta.json. Does NOT bump
phase (forms live inside the implementation phase).

Reference files used as source-of-truth for the wiring:
- forms/references/toolkit-tanstack.md  → stack.forms = "tanstack-form"
- forms/references/toolkit-rhf.md       → stack.forms = "react-hook-form"
- forms/references/toolkit-shared.md    → messages.ts, focusFirstInvalid.ts, for both

Usage:
  python3 scaffold_lib_forms.py --root <project-root> [--force] [--monorepo-app web]

Notes:
- The script extracts code blocks marked with fenced code fence "```ts" or
  "```tsx" from the matching toolkit reference and writes them out by
  recognizing the file path mentioned in the section heading immediately
  above the fence (e.g. "## `lib/forms/useEditForm.ts`").
- In a monorepo --root is the repository, the files go to apps/web/lib/forms/ and the
  primitives are imported from where apps/web/components.json says (`aliases.ui`)
- messages.ts follows stack.i18n (or next-intl in package.json) and stack.locales: next-intl keys, or a plain
  object in Italian or English
- After scaffolding, prints a checklist of remaining manual steps:
  * Install dependencies (npm install … or pnpm add …)
  * Mount the toaster in app/layout.tsx (<Toaster /> from components/ui/toast,
    or sonner's), through a client component when its file has no "use client"
  * Add the shadcn primitives (field input textarea select checkbox switch
    radio-group button label + toast or sonner) via `npx shadcn@latest add …`
- The toast backend follows the installed primitive: a components/ui/toast.tsx
  with toast.add (shadcn Base UI, the 2026-07 default, or a UI SDK registry's)
  or components/ui/sonner.tsx. The toolkit's mapFormError.ts carries two lines
  tagged `// forms:toast-import` / `// forms:toast-call`; they are rewritten
  for the detected backend and the tags stripped.
  * Optionally adapt the error classes inside mapFormError.ts to your
    services layer (SessionExpiredError, ForbiddenError, ValidationProblem,
    ServerProblem are placeholders).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import meta_io  # vendored copy of dev-flow/scripts/meta_io.py — lint_skills.py keeps the copies identical

EXPECTED_FILES = [
    "index.ts",
    "FormProvider.tsx",
    "useEditForm.ts",
    "useCreateForm.ts",
    "FormField.tsx",
    "FormActions.tsx",
    "mapFormError.ts",
]
SHARED_FILES = ["messages.ts", "focusFirstInvalid.ts"]
EXTRA_FILES = {"tanstack-form": [], "react-hook-form": ["useSharedForm.ts"]}

# Both toolkits' invalid-submit paths announce through this. `design-md-to-app` §Step 4.6b owns it
# and mounts it in the root layout; scaffolding forms into an app that never ran that step leaves a
# dangling import, so say so here rather than letting tsc be the one to explain it.
ANNOUNCER_PATH = "lib/a11y/announcer.tsx"


def fail(msg: str, code: int = 1) -> None:
    print(f"✗ {msg}", file=sys.stderr)
    sys.exit(code)


def warn(msg: str) -> None:
    print(f"⚠ {msg}", file=sys.stderr)


def info(msg: str) -> None:
    print(f"  {msg}")


def find_skill_dir() -> Path:
    """The directory containing the toolkit reference markdown files."""
    # This script lives at <skills-root>/forms/scripts/scaffold_lib_forms.py
    # References at  <skills-root>/forms/references/toolkit-*.md
    here = Path(__file__).resolve().parent
    return here.parent  # …/forms


def read_meta(root: Path) -> dict:
    meta_path = root / ".workflow" / "meta.json"
    if not meta_path.exists():
        fail(
            f"No .workflow/meta.json at {root}. Run dev-flow's init_workflow.py first."
        )
    with meta_path.open() as f:
        return json.load(f)


def resolve_stack(meta: dict, monorepo_app: str | None) -> dict:
    """Return the effective stack section for the web target."""
    stack = meta.get("stack", {})
    framework = stack.get("framework")
    if framework == "next":
        return stack
    if framework == "monorepo":
        web = stack.get("monorepo", {}).get(monorepo_app or "web", {})
        # Inherit nextjs_version + forms if set on the web sub-stack
        merged = dict(stack)
        merged.update(web)
        return merged
    fail(
        f"meta.json#stack.framework={framework!r} — this skill only applies "
        "to 'next' or 'monorepo' targets."
    )


def check_app_router(root: Path) -> None:
    if (root / "pages").exists():
        fail(
            f"Found pages/ at {root} — this skill only applies to App Router "
            "projects. Migrate to app/ first."
        )
    if not (root / "app").exists():
        fail(
            f"No app/ directory at {root}. Initialize Next.js 16 App Router first."
        )


def parse_toolkit_md(md_path: Path, expected: list[str]) -> dict[str, str]:
    """Extract the toolkit's code blocks from a toolkit reference markdown file.

    Each section heading like ``## `lib/forms/<file>` `` is followed by a
    fenced code block. We capture the body of each fence and map it to the
    filename.
    """
    text = md_path.read_text()
    # Pattern: heading line `## ` lib/forms/<file> `, then any markdown, then
    # the next fenced code block whose body is captured.
    pattern = re.compile(
        r"^##\s+`lib/forms/(?P<file>[^`]+)`\s*\n"   # heading
        r"(?:.*?\n)*?"                              # any preamble lines
        r"```(?:ts|tsx)\n"                          # fence opening
        r"(?P<body>.*?)\n"                          # captured body
        r"```",                                     # fence closing
        re.MULTILINE | re.DOTALL,
    )
    extracted: dict[str, str] = {}
    for m in pattern.finditer(text):
        extracted[m.group("file")] = m.group("body")
    missing = [f for f in expected if f not in extracted]
    if missing:
        fail(
            f"Toolkit reference {md_path} is missing code blocks for: {missing}. "
            "Check section headings — they must look like '## `lib/forms/<file>`'."
        )
    return extracted


TOAST_VARIANTS = {
    "toast.add": {
        "import": 'import { toast } from "@/components/ui/toast";',
        "call": 'toast.add({ title: message, type: "error" });',
    },
    "sonner": {
        "import": 'import { toast } from "sonner";',
        "call": "toast.error(message);",
    },
}
TOAST_TAG = re.compile(r"^(?P<indent>[ \t]*).*// forms:toast-(?P<kind>import|call)[ \t]*$", re.MULTILINE)


# shadcn's Base UI toast gets `add` from createToastManager; a UI SDK registry's (ui-agent) writes it out.
TOAST_ADD = re.compile(r"createToastManager|^\s*(?:async\s+)?add\s*[(:]", re.MULTILINE)
USE_CLIENT = re.compile(r"""^\s*(?:(?://[^\n]*\n|/\*.*?\*/)\s*)*["']use client["']""", re.DOTALL)


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def find_app(root: Path, framework: str, name: str) -> Path:
    """The Next.js app: the root, or apps/<name> in a monorepo."""
    if framework == "monorepo" and not (root / "app").exists():
        return root / "apps" / name
    return root


def find_ui(root: Path, app: Path) -> tuple[str, Path]:
    """(import prefix, folder) of the primitives, from the app's components.json. A shadcn monorepo keeps them in a
    workspace package (`@workspace/ui/components` → packages/ui/src/components)."""
    alias = str((read_json(app / "components.json").get("aliases") or {}).get("ui") or "@/components/ui").rstrip("/")
    if alias.startswith("@/"):
        return alias, app / alias[2:]
    for pkg in sorted(root.glob("packages/*/package.json")):
        data = read_json(pkg)
        name = data.get("name")
        if name and alias.startswith(f"{name}/"):
            rest = alias[len(name) + 1:]
            target = (data.get("exports") or {}).get(f"./{rest}/*")
            folder = target.split("*")[0] if isinstance(target, str) else f"src/{rest}"
            return alias, pkg.parent / folder
    fail(f"{app / 'components.json'} says the primitives are in {alias!r}, and no packages/*/package.json has that name.")


def detect_i18n(root: Path, app: Path, stack: dict) -> dict:
    """The stack with `i18n` and `locales` filled in from the project when meta.json does not say."""
    out = dict(stack)
    if not stack.get("i18n"):
        deps = {**read_json(app / "package.json").get("dependencies", {}), **read_json(root / "package.json").get("dependencies", {})}
        if "next-intl" in deps:
            out["i18n"] = "next-intl"
            warn("meta.json#stack.i18n is not set, and next-intl is in package.json: messages.ts reads its keys. "
                 'Record it: stack.i18n = "next-intl".')
    if not stack.get("locales"):
        found = sorted(p.stem for p in (app / "messages").glob("*.json")) if (app / "messages").is_dir() else []
        out["locales"] = found or ["en"]
        warn("meta.json#stack.locales is not set: "
             + (f"taken from messages/: {', '.join(found)}." if found else "the toolkit's sentences are in English.")
             + " Record it, and run again with --force if the language is wrong.")
    return out


def detect_toast(ui_dir: Path, stack: dict) -> tuple[str, Path | None]:
    """Return (backend, its file if installed). `toast.add` wins when both exist."""
    toast_file = ui_dir / "toast.tsx"
    if toast_file.exists() and TOAST_ADD.search(toast_file.read_text()):
        return "toast.add", toast_file
    if (ui_dir / "sonner.tsx").exists():
        return "sonner", ui_dir / "sonner.tsx"
    # Nothing installed yet: follow the primitive base shadcn will install.
    return ("toast.add" if stack.get("ui_base", "base") == "base" else "sonner"), None


MESSAGES_IT = {
    "You don't have permission to do this.": "Non hai il permesso di farlo.",
    "Some fields need attention.": "Alcuni campi sono da correggere.",
    "Network error. Please retry.": "Errore di rete. Riprova.",
    "Something went wrong.": "Qualcosa è andato storto.",
    'reset: "Reset"': 'reset: "Annulla le modifiche"',
    "${count} fields need attention": "${count} campi da correggere",
}
# What `messages.ts` reads under next-intl, for messages/<locale>.json
MESSAGE_KEYS = {
    "en": {"forbidden": "You don't have permission to do this.", "fields": "Some fields need attention.",
           "network": "Network error. Please retry.", "generic": "Something went wrong.", "reset": "Reset",
           "invalidCount": "{count} fields need attention"},
    "it": {"forbidden": "Non hai il permesso di farlo.", "fields": "Alcuni campi sono da correggere.",
           "network": "Errore di rete. Riprova.", "generic": "Qualcosa è andato storto.", "reset": "Annulla le modifiche",
           "invalidCount": "{count} campi da correggere"},
}


def project_locales(stack: dict) -> list[str]:
    return [str(x) for x in stack.get("locales") or ["en"]]


def apply_messages(files: dict[str, str], stack: dict, shared_md: Path) -> dict[str, str]:
    """`messages.ts` for the project's i18n: next-intl keys, or a plain object in its first locale."""
    out = dict(files)
    if stack.get("i18n") == "next-intl":
        m = re.search(r"^## messages\.ts with next-intl\n+```ts\n(.*?)\n```", shared_md.read_text(), re.M | re.S)
        if not m:
            fail(f"{shared_md} has no '## messages.ts with next-intl' block.")
        out["messages.ts"] = m.group(1)
    elif project_locales(stack)[0].split("-")[0] == "it":
        body = out["messages.ts"]
        for en, it in MESSAGES_IT.items():
            if en not in body:
                fail(f"messages.ts in {shared_md} no longer says {en!r}: update MESSAGES_IT.")
            body = body.replace(en, it)
        out["messages.ts"] = body
    return out


def apply_toast(files: dict[str, str], backend: str) -> dict[str, str]:
    variant = TOAST_VARIANTS[backend]

    def repl(m: re.Match[str]) -> str:
        return m.group("indent") + variant[m.group("kind")]

    out = dict(files)
    body = out["mapFormError.ts"]
    if len(TOAST_TAG.findall(body)) != 2:
        fail("mapFormError.ts in the toolkit reference must carry exactly one "
             "`// forms:toast-import` and one `// forms:toast-call` line.")
    out["mapFormError.ts"] = TOAST_TAG.sub(repl, body)
    return out


def write_files(target_dir: Path, files: dict[str, str], force: bool) -> list[str]:
    target_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for name, body in files.items():
        dest = target_dir / name
        if dest.exists() and not force:
            warn(f"{dest.relative_to(target_dir.parent.parent)} exists — skipping (use --force to overwrite)")
            continue
        dest.write_text(body + "\n")
        written.append(str(dest.relative_to(target_dir.parent.parent)))
        info(f"✓ {dest.relative_to(target_dir.parent.parent)}")
    return written


def append_history(
    meta_path: Path,
    library: str,
    written: list[str],
) -> None:
    with meta_io.locked(meta_path.parent):
        _append_history(meta_path, library, written)


def _append_history(meta_path: Path, library: str, written: list[str]) -> None:
    with meta_path.open() as f:
        meta = json.load(f)
    history = meta.setdefault("history", [])
    history.append(
        {
            "skill": "forms",
            "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "action": f"scaffold lib/forms/ ({library})",
            "outputs": written,
            "phase_before": meta.get("phase"),
            "phase_after": meta.get("phase"),
        }
    )
    meta["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    meta_io.write_json(meta_path, meta)


def print_next_steps(root: Path, ui: str, stack: dict, library: str, toast: str, toast_file: Path | None) -> None:
    toast_pkg = " sonner" if toast == "sonner" else ""
    toast_primitive = "sonner" if toast == "sonner" else "toast"
    namespace = (stack.get("ui_registry") or {}).get("namespace")
    print()
    print("Next steps:")
    print()
    print("1. Install dependencies:")
    if library == "tanstack-form":
        print(f"     npm install @tanstack/react-form zod{toast_pkg}")
    else:
        print(f"     npm install react-hook-form @hookform/resolvers zod{toast_pkg}")
    print()
    primitives = ["field", "input", "textarea", "select", "checkbox", "switch", "radio-group", "button", "label"]
    print("2. Install the primitives (skip the ones already installed), from the app's folder:")
    print("     npx shadcn@latest add "
          + " ".join(f"{namespace}/{p}" if namespace else p for p in [*primitives, toast_primitive]))
    if not toast_file:
        print(f"   ⚠ No toast primitive found — mapFormError.ts was written for {toast}.")
    print()
    print("3. Mount the toaster in app/layout.tsx:")
    props = ' richColors position="top-right"' if toast == "sonner" else ""
    if toast_file and not USE_CLIENT.match(toast_file.read_text()):
        print(f"   ⚠ {toast_file.name} has no \"use client\": mounted directly in the layout, a")
        print("   server component, it breaks the build. Write app/toast-host.tsx:")
        print("     \"use client\";")
        print(f"     import {{ Toaster }} from \"{ui}/{toast_primitive}\";")
        print(f"     export function ToastHost() {{ return <Toaster{props} />; }}")
        print("   and render <ToastHost /> in the layout.")
    else:
        print(f"     import {{ Toaster }} from \"{ui}/{toast_primitive}\";")
        print(f"     <Toaster{props} />")
        if not toast_file:
            print("   If the installed file has no \"use client\", mount it from a client component instead.")
    print()
    if not (root / ANNOUNCER_PATH).exists():
        print(f"4. ⚠ MISSING: {ANNOUNCER_PATH} — the toolkit imports announce() from it.")
        print("   The failed-submit path cannot reach a screen reader without it, and the")
        print("   build will not compile. Scaffold it with design-md-to-app's Step 4.6b")
        print("   (\"The page's live region\") and mount <Announcer /> in app/layout.tsx.")
    else:
        print(f"4. {ANNOUNCER_PATH} found. Confirm <Announcer /> is mounted in app/layout.tsx —")
        print("   the file existing is not the same as the region being in the DOM.")
    print()
    print("5. Adapt the error classes inside lib/forms/mapFormError.ts to")
    print("   match your services layer (SessionExpiredError, ForbiddenError,")
    print("   ValidationProblem, ServerProblem are placeholders).")
    print()
    if stack.get("i18n") == "next-intl":
        print("6. Add the toolkit's own sentences to each messages/<locale>.json:")
        for locale in project_locales(stack):
            keys = MESSAGE_KEYS.get(locale.split("-")[0])
            note = "" if keys else "   (translate it: only en and it are ready)"
            block = json.dumps({"forms": {"toolkit": keys or MESSAGE_KEYS["en"]}}, ensure_ascii=False)
            print(f"     {locale}: {block}{note}")
    else:
        print("6. The toolkit's own sentences are in lib/forms/messages.ts: read them.")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Project root containing .workflow/")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files in lib/forms/",
    )
    parser.add_argument(
        "--monorepo-app",
        default="web",
        help="For monorepo projects: which app to scaffold into (default: web)",
    )
    parser.add_argument(
        "--library",
        choices=["tanstack-form", "react-hook-form"],
        help="Override meta.json#stack.forms (rarely needed)",
    )
    args = parser.parse_args()

    root: Path = args.root.resolve()
    if not root.is_dir():
        fail(f"--root {root} is not a directory.")

    meta = read_meta(root)
    stack = resolve_stack(meta, args.monorepo_app)

    nextjs_version = str(stack.get("nextjs_version", ""))
    if nextjs_version != "16":
        fail(
            f"meta.json#stack.nextjs_version={nextjs_version!r} — this skill "
            "only applies to Next.js 16. Pages Router and pre-16 are out of scope."
        )

    app = find_app(root, meta["stack"]["framework"], args.monorepo_app)
    check_app_router(app)
    ui, ui_dir = find_ui(root, app)
    stack = detect_i18n(root, app, stack)

    library = args.library or stack.get("forms")
    if not library:
        fail(
            "meta.json#stack.forms is not set. Run prd-from-idea Q8 first, or "
            "pass --library tanstack-form|react-hook-form."
        )
    if library not in ("tanstack-form", "react-hook-form"):
        fail(f"Unknown library {library!r}. Expected tanstack-form or react-hook-form.")

    skill_dir = find_skill_dir()
    md_name = "toolkit-tanstack.md" if library == "tanstack-form" else "toolkit-rhf.md"
    md_path = skill_dir / "references" / md_name
    shared_md = skill_dir / "references" / "toolkit-shared.md"
    for path in (md_path, shared_md):
        if not path.exists():
            fail(f"Missing toolkit reference {path}.")

    print(f"→ Scaffolding lib/forms/ ({library}) at {app}")
    files = parse_toolkit_md(md_path, EXPECTED_FILES + EXTRA_FILES[library])
    files.update(parse_toolkit_md(shared_md, SHARED_FILES))
    toast, toast_file = detect_toast(ui_dir, stack)
    info(f"toast backend: {toast}{'' if toast_file else ' (not installed yet)'}")
    files = apply_toast(files, toast)
    files = apply_messages(files, stack, shared_md)
    files = {name: body.replace("@/components/ui/", f"{ui}/") for name, body in files.items()}
    target_dir = app / "lib" / "forms"
    written = write_files(target_dir, files, args.force)
    if not written:
        print()
        print("Nothing written (all files already exist). Use --force to overwrite.")
        sys.exit(0)

    meta_path = root / ".workflow" / "meta.json"
    append_history(meta_path, library, [str((app / w).relative_to(root)) for w in written])
    print()
    print(f"✓ Wrote {len(written)} file(s) into lib/forms/")
    print(f"✓ Appended history entry to {meta_path.relative_to(root)}")
    print_next_steps(app, ui, stack, library, toast, toast_file)


if __name__ == "__main__":
    main()
