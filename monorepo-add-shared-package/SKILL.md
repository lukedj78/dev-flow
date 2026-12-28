---
name: monorepo-add-shared-package
description: 'Extract logic from apps/web/ or apps/mobile/ into a new or existing shared package under packages/ in a turborepo monorepo, OR create a fresh empty shared package skeleton. Reads .workflow/meta.json with stack.framework="monorepo". Adds the package to pnpm-workspace.yaml (already covered by the wildcard), gives it the exports its imports need, registers it as workspace:* in the apps that use it. Use to "estrai questa logica in shared", "spostala in packages/shared", "create a shared @<slug>/foo package", "factor X out of the apps". Not for: scaffolding the whole monorepo (use monorepo-bootstrap), backend modules (use module-add or rn-module-add — they install into packages/api/ automatically), generating types from a backend schema (use monorepo-sync-types).'
---

# monorepo-add-shared-package — factor shared logic into packages/

## Contract

See `references/contracts.md` (vendored from `dev-flow`). Key facts:
- Reads `<project-root>/.workflow/meta.json#stack.framework` — must be `"monorepo"`.
- Requires `meta.json#phase ≥ "scaffolded"`.
- Adds entries to:
  - `packages/<name>/package.json#exports` — what can be imported from the package. **Not** `paths` in
    `packages/typescript-config/base.json`: an app's own `paths` replace the inherited ones, so they never reach it
  - `dependencies` of each app that imports the package (`apps/web`, and `apps/mobile` when it exists), as `workspace:*`
  - `meta.json#stack_config.shared_packages` array
- Does NOT modify `phase`.

## When this skill applies

- User says: "estrai questa logica in shared", "create a shared @<slug>/foo package", "spostala in packages/shared", "factor X out of the apps".
- Orchestrator does NOT route here automatically — invoked on demand.

## Knowledge dependencies

- `monorepo-bootstrap/references/structure.md` — for the canonical layout.
- `monorepo-bootstrap/references/patterns.md` — for the workspace protocol + import conventions.

## Workflow

### Step 1 — Verify preconditions

Read `.workflow/meta.json`. Abort with clear message if:
- `stack.framework != "monorepo"` → "This skill is monorepo-only. For non-monorepo projects use plain TS path aliases inside the app."
- `phase < "scaffolded"` → "Need at least scaffolded — run monorepo-bootstrap first."

Read `meta.json#project_slug` for the namespace.

**Topology `"web-agent-inapp"`** (`stack.monorepo.topology`): do not follow Steps 3 and 4. Declare the package in
`boundaries.json` first, then run `monorepo-bootstrap/scripts/scaffold_packages.py <project-root>`, which creates it
(`monorepo-bootstrap/references/boundaries.md`). It has no `packages/typescript-config`.

### Step 2 — Determine the package name

Ask the user (one round-trip):

> "Package name (without namespace)? E.g. 'shared', 'design', 'api', 'ui', 'config-eslint'. Or a topic-specific one like 'forms', 'analytics', 'payments-client'."

Validate:
- kebab-case only (lowercase a-z, 0-9, hyphens).
- Reject reserved names: `web`, `mobile`, `root` (those are app names, not packages).
- If the user picks `shared`, `design`, or `api` and the package already exists, route to that existing package (add files there instead of creating a new one).

Resulting package: `@<slug>/<name>` lives at `packages/<name>/`.

### Step 3 — Decide the source mode

Two flows:

**(a) Create-empty mode** — user wants a fresh skeleton.
- Create `packages/<name>/src/index.ts` (empty barrel export).
- Create `packages/<name>/package.json` and `packages/<name>/tsconfig.json` in the shapes of `references/patterns.md`: `exports` with `"."` and `"./*": "./src/*.ts"`, `@<slug>/typescript-config` as a `devDependency`.

**(b) Extract-from-app mode** — user wants to move existing files out of an app.
- Ask user: "Which file(s) or folder(s) to extract? E.g. `apps/web/lib/format.ts` or `apps/mobile/types/Post.ts`."
- Create the package skeleton (same as mode A).
- `mv` the listed files into `packages/<name>/src/`.
- Give every moved file that is not a plain `.ts` (a `.tsx`, a `.css`, a folder with an `index.ts`) its own `exports` entry.
- Add to the package the dependencies the moved files import (`zod`, `date-fns`, another `@<slug>/*` package).
- Run a codebase-wide find-replace:
  - `from "@/lib/format"` and `from "../lib/format"` → `from "@<slug>/<name>/format"`
  - Same for any import that referenced the moved files.

### Step 4 — Register the package in the apps

In the `package.json` of each app that imports it (`apps/web`, and `apps/mobile` when it exists), and of each package
that does, add `"@<slug>/<name>": "workspace:*"` to `dependencies`.

Leave `packages/typescript-config/base.json` alone. On a project scaffolded before the `exports` rule, it still has
`baseUrl` and `paths`: remove both, and give the existing packages the `exports` of
`monorepo-bootstrap/references/structure.md`.

### Step 5 — Run `pnpm install`

```bash
pnpm install
```

This wires the workspace properly. Without it, imports from the new package fail.

### Step 6 — Verify

Run `pnpm exec tsc --noEmit` from each app. Must pass. With `apps/mobile`, also run
`pnpm exec expo export --platform ios --output-dir <tmp>` there: `tsc` does not see what Metro cannot resolve.

If extract mode was used, also verify the moved files compile inside their new home: `cd packages/<name> && pnpm exec tsc --noEmit`.

### Step 7 — Update meta.json + commit

```json
{
  "stack_config": {
    "shared_packages": ["@<slug>/shared", "@<slug>/design", "@<slug>/api", "@<slug>/<name>"]
  },
  "history": [
    ...,
    { "skill": "monorepo-add-shared-package", "ran_at": "<iso>", "inputs": {"name": "<name>", "mode": "create|extract", "files_moved": [...]}, "phase_before": "...", "phase_after": "..." }
  ]
}
```

If git repo: commit with `feat(packages/<name>): create shared package` or `refactor: extract <files> into @<slug>/<name>`.

## Common anti-patterns (NEVER do)

- ❌ Import a package from an app that does not list it as `workspace:*` — pnpm does not link it, and the import does not resolve.
- ❌ Write `"./*": "./src/*"` without `.ts`, or add `paths` to `packages/typescript-config/base.json` — TypeScript does not find the import in either case.
- ❌ Move files without grep-ing the entire codebase for imports — broken references everywhere.
- ❌ Use the package name `web`, `mobile`, or `root` — collision with app/root names.
- ❌ Create circular dependencies (`packages/foo` importing from `packages/bar` while `bar` imports from `foo`) — turborepo will complain but it's avoidable upfront.
- ❌ Use `file:../packages/<name>` style instead of `workspace:*` — pnpm won't deduplicate.

## Updating meta.json (recommended pattern)

When this skill modifies state (artifact written, phase advanced, history appended), use the canonical script when available:

```bash
python3 .../dev-flow/scripts/update_meta.py <project-root> append-history \
    --skill 'monorepo-add-shared-package' --inputs '{"name": "<name>"}' --outputs '{"files": [...]}'
```

## Sources

- Spec: `docs/superpowers/specs/2026-05-29-monorepo-set-design.md`
- `monorepo-bootstrap/references/structure.md` — canonical layout
- `monorepo-bootstrap/references/patterns.md` — workspace + import conventions
