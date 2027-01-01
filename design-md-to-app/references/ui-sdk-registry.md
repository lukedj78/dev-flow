# UI SDK from a design-system registry (`stack.ui_registry`) — single app or monorepo

For a project with `stack.ui = "ui-sdk"` (or `stack.monorepo.web.ui = "ui-sdk"`) **and** `stack.ui_registry`
set: the components are not written by hand, they come from the project's design-system registry.
`ui-sdk-mapping.md` stays the reference for UI SDK itself; this file is the install. ui-agent's registry is
the case it was measured on.

**Which shape** follows `meta.json#stack`, never the registry:

| Shape | `stack` | Components land in |
|---|---|---|
| **Single app** (dev-flow shape 1) | `framework: "next"` | `components/ui/` and `lib/` at the root, beside `app/` and eve's `agent/` |
| **Monorepo** (shapes 1b and 2) | `framework: "monorepo"` | `packages/ui`, the shadcn monorepo shape; blocks in `apps/web` |

A registry never asks for a monorepo: one app with the agent inside it installs the same items.

**Measured, not assumed.** Every rule below is a failure of a real install, and `scripts/check_ui_registry.py`
checks it.

- **2026-11-26, monorepo**: 981 items, `@ui-sdk/*@0.1.0-beta.17`, a shadcn monorepo converted to pnpm. Seven
  fixes nobody had predicted; an earlier plan had guessed five rules and got two wrong.
- **2026-12-02, both shapes**, from the live registry (`https://ui-agent-lab.vercel.app`, 1160 items listed),
  shadcn 4.23.1, pnpm: `base`, `button`, `input`, `card`, `dialog`, `select`, `tabs`, the blocks `cart-01`,
  `approval-card-01`, `login-01`, `chat-01` and the `agent` item (45 kit files), into a fresh
  `create-next-app@16.5.0` (Tailwind 4.3.3) and into the shadcn monorepo template (`shadcn init -d
  --monorepo`). Both ended with `tsc --noEmit` and `next build` green and five routes rendering the same,
  pixel for pixel, with no page or console error. On the way: three ways the single app breaks and two new
  ones in the monorepo, each a rule below; the registry had fixed U5 and U7 at the source since 11-26.

## Steps

### 1. Read the registry before installing anything

```bash
python3 <skill>/scripts/check_ui_registry.py items <registry-url>/r/ base button <the items> \
  --version <ui_sdk_version> --shape single|monorepo
```

It follows every `registryDependencies` and reports, per item:

| Code | Level | What it means | Whose fix |
|---|---|---|---|
| U1 | stop | `@ui-sdk/core` / `@ui-sdk/react` not at `ui_sdk_version` exactly | regenerate the registry |
| U2 | stop | a second behaviour library (`@shadcn/react`, `radix-ui`, `@radix-ui/*`, `@base-ui/react`) — golden rule 3 | the registry, or an exception the user records in `stack_config.primitive_exceptions` |
| U3 | warn | a `.css` file outside a `registry:theme` item — tokens belong in `globals.css`; themes may ship CSS | the registry |
| U4 | warn | a dependency with no version, or a range | the registry |
| U5 | stop, **monorepo only** | a `registry:file` importing `@/components/ui/…` or `@/lib/…`: shadcn copies `registry:file` **as is**, so in a monorepo the import points nowhere. In a single app those paths exist and the file resolves | type block files `registry:component` |
| U6 | stop | `registryDependencies` on `localhost`: the registry was built for a local origin | rebuild with the public origin |
| U7 | warn | a `.tsx` with no `'use client'` that a server page cannot render: it has handlers or hooks, it hands a function to a component of `@ui-sdk/react`, or it calls a function that a `'use client'` file exports (`buttonClass()`). Measured 2026-12-30 on ui-agent: 9 components of 149, `toast`, `alert-dialog` and `tooltip` among them, each a failed render on Next 16.5.3 | the registry |
| U8 | stop | an item the index lists, or another item requires, answers 404. Measured 2026-12-02: 86 of 1160, `shop-01` and `agent-approval-01` among them | look at the item's page first: some registries answer 404, not 402, for an item that is paid for or needs a key (`headers` in `components.json`). Not that: its owner publishes it. Or pick another item |
| U9 | warn | an item that answers 401, 402 or 403: it needs an account or a licence | use the project's key (`headers` in `components.json`), or pick a free item. Paying is the user's choice. A stop when not one item could be read: nothing was checked |

**Done when** it exits 0, or every stop has been fixed in the registry or recorded by the user as an
exception. The fixes on the registry's side are its owner's: name them, don't patch the copy you install.

### 2. Shape the project — single app

Scaffold with `create-next-app@16` as the rest of this skill does (App Router, TypeScript, Tailwind v4, the
`@/*` alias, pnpm; measured without `src/`). Its `tsconfig.json` already has `moduleResolution: "bundler"` and
`lib: [..., "esnext"]`, so the two TypeScript fixes of the monorepo do not apply. Then:

- **Write `components.json` by hand; `shadcn init` stays unused.** `shadcn init <origin>/r/base.json` added
  `radix-ui` — a second behaviour library, golden rule 3 — plus `lucide-react`, `class-variance-authority`,
  `tw-animate-css`, `shadcn`, and `@import "tw-animate-css"` / `@import "shadcn/tailwind.css"` in the
  stylesheet, because `base` is a `registry:style` without `extends: "none"` (the registry owner's fix). This is
  the file the measured install used; ui-agent's own `test:install` writes the same:

  ```json
  {
    "$schema": "https://ui.shadcn.com/schema.json",
    "style": "new-york",
    "rsc": true,
    "tsx": true,
    "tailwind": { "config": "", "css": "app/globals.css", "baseColor": "neutral", "cssVariables": true, "prefix": "" },
    "aliases": { "components": "@/components", "utils": "@/lib/utils", "ui": "@/components/ui", "lib": "@/lib", "hooks": "@/hooks" },
    "registries": { "<namespace>": "<url>" }
  }
  ```

  `<namespace>` and `<url>` are `stack.ui_registry`'s, e.g. `"@ui-agent": "https://ui-agent-lab.vercel.app/r/{name}.json"`.
- **`app/globals.css` becomes exactly two lines** before `base` is installed:

  ```css
  @layer ui-sdk, theme, base, components, utilities;
  @import "tailwindcss";
  ```

  create-next-app's own rules survive the merge outside any `@layer`, and unlayered CSS beats every layered
  rule: measured, `body { font-family: Arial }` put every page in Arial, and its
  `@media (prefers-color-scheme: dark) :root` turned the page dark on a dark OS while the components, which
  switch on the `.dark` class, stayed light. `tsc` and `next build` were green throughout.
- **`noUncheckedIndexedAccess: true`** in `tsconfig.json`: the registry compiles under it (0 errors measured),
  and it is the strictness the project should keep.
- **`registry_intake.py setup <root>`**: it prints the `allow … --trust live` for `stack.ui_registry.namespace`. Show the user the address, ask, and run it with their name: without it the first install is refused.

**Done when** `pnpm install` passes, `components.json` names the registry, and `globals.css` is those two lines.

### 2. Shape the project — monorepo

Start from the shadcn monorepo, `pnpm dlx shadcn@<pinned> init -d --monorepo -n <name>` (4.23.1 asks for a
preset without `-d`), then make it the project's:

- **pnpm**: 4.23.1's template already writes `pnpm-workspace.yaml`; the template measured on 11-26 wrote npm,
  and an npm one is converted (`pnpm-workspace.yaml`, `"workspace:*"` for internal packages).
- **Remove `@base-ui/react` from `packages/ui`** (`pnpm remove @base-ui/react` there): the template ships it,
  with a Base UI `button.tsx` the registry's replaces in step 3. Golden rule 3; measured, `tsc` and the build
  stay green without it.
- **`packages/typescript-config/base.json`** — the base every package extends:
  - `"moduleResolution": "Bundler"` and `"module": "ESNext"`, not the template's `NodeNext`, under which
    re-exports without an extension do not resolve: 262 errors in `packages/ui` measured (225 on 11-26).
    `apps/web` gets `Bundler` from `nextjs.json`; `packages/ui` does not.
  - `"lib": ["ES2023", "DOM", "DOM.Iterable"]`, not `es2022`: the registry's code uses ES2023 APIs
    (`Intl.NumberFormat` with `useGrouping: 'always'`, six errors measured in the blocks).
- **`apps/web/components.json` → `"aliases": { "lib": "@<ui-package>/lib" }`**. With the template's `@/lib`,
  `registry:lib` items (`cn`, `render`, the fonts) land in `apps/web/lib` while the components in
  `packages/ui` import them from `@<ui-package>/lib`: broken imports.
- `registries: { "<namespace>": "<url>" }` in both `components.json`, from `stack.ui_registry`.
- **`registry_intake.py setup <root>`**, as above.

**Done when** `pnpm install` passes and `apps/web/components.json` names the UI package's `lib`.

### 3. Install — single app

From the root:

```bash
pnpm dlx shadcn@<pinned> add <namespace>/base <namespace>/<item> …
```

Then:

- **Import the fonts once** in `app/layout.tsx`: `import '@/lib/ui-agent-fonts'`, above `./globals.css`
  (the path `base`'s own docs print).
- **The `agent` item** lands in `components/agent/`: the browser bridge (`createAgent`, approvals). It is not
  eve, which lives in `agent/` at the root; the two meet only through the app's routes. `bridge.ts` must run on
  the client, and the root layout is a server component, so mount it from a client component:

  ```tsx
  // app/agent-host.tsx
  'use client'

  import '@/components/agent/bridge'
  import { AgentConfirmHost } from '@/components/agent/confirm'

  export function AgentHost() {
    return <AgentConfirmHost />
  }
  ```

  and render `<AgentHost />` inside `<body>` in the layout.

One `package.json` holds every dependency, so the monorepo's pnpm visibility fix and `pnpm.overrides` are
not needed; P3 and P4 still check them.

**Done when** `check_ui_registry.py project <root>` exits 0.

### 3. Install — monorepo

From `apps/web` (the shadcn monorepo rule: it routes `registry:ui` to `packages/ui`):

```bash
pnpm dlx shadcn@<pinned> add <namespace>/base <namespace>/<item> … --overwrite
```

`--overwrite` replaces the template's `button.tsx` with the registry's. Then:

- **The layer order goes first in `packages/ui`'s `globals.css`**, before `@import "tailwindcss"`:
  `@layer ui-sdk, theme, base, components, utilities;` — `base` does not carry it, so the merged file has
  `@layer ui-sdk { … }` *after* Tailwind's layers and a utility can no longer override a component. Nothing
  looks wrong until one should.
- **Import the fonts once**, in the root layout: `import "@<ui-package>/lib/ui-agent-fonts"`. The `@/lib/…`
  path `base`'s docs print is the app's, where the file is not.
- **Dependencies of files that land in the app** (blocks, `components/agent/…`) are installed into
  `packages/ui` only. With pnpm the app cannot see them: add them to `apps/web/package.json` too (measured
  twice: `@ui-sdk/react` for `components/agent/bridge.ts`).
- **The `agent` item** mounts as in the single app, from `apps/web/app/agent-host.tsx`.
- **`pnpm.overrides`** for `@ui-sdk/core` at `ui_sdk_version`: one copy.

**Done when** `check_ui_registry.py project <root>` exits 0.

### The project check

`check_ui_registry.py project <root>` reads the shape from the root (`packages/ui/package.json` → monorepo,
otherwise a single app; `--shape` forces it):

| Code | Shape | What |
|---|---|---|
| P1 | monorepo | `apps/web`'s `lib` alias is the UI package's |
| P2 | both | the layer order line comes before `@import "tailwindcss"` |
| P3 | both | one `@ui-sdk/core` in `pnpm-lock.yaml` |
| P4 | both | every package an app file imports is a dependency of the app (or of the workspace root) |
| P5 | monorepo | no `@/components/ui/…` or `@/lib/…` import left in the app (U5, installed anyway). In a single app these are the app's own paths — the monorepo rules read the measured single app as 188 findings |
| P6 | both | no second behaviour library in any `package.json` — `--allow <package>` only for an exception the user recorded |
| P7 | both | each `tsconfig.json`, after its `extends`: `moduleResolution` not `Node16`/`NodeNext`, `lib` ES2023 or later |
| P8 | both | no `html`/`body` rule or `prefers-color-scheme` block outside any `@layer` in the stylesheet |
| P9 | both | no component in the kit's folder needs `'use client'` and lacks it (U7, on what is installed; a warning). Until the registry adds the line, render it from a `'use client'` component of the app |

### 4. Prove it

`tsc --noEmit` (in `packages/ui` and `apps/web` for a monorepo), `next build`, and every page **looked at** in
a browser, light and dark OS scheme both, not only built: P8's failure compiles, and the registry's entry
animations start at opacity 0, so an early screenshot shows empty cards.

**Done when** the build passes and the blocks render with the design system's type, spacing and colour in both
schemes.

## Icons: `<Icon name>`, with no list of names to keep

The registry's `Icon` draws any icon of `stack.icon_library`, with no name list in the project
(lukedj78/ui-agent#235). Its `name` takes either:

- **a kit name** (`<Icon name="chevron-down" />`): the registry's blocks use these, because they redraw when a
  design switches library;
- **any icon imported from the project's library** (`<Icon name={Building06Icon} />`, from
  `@hugeicons/core-free-icons`; `Building2` from `lucide-react`; `Buildings` from `@phosphor-icons/react`): sized
  and stroked like a named one, from the design's tokens.

So a page never imports the library's own React wrapper (`@hugeicons/react`, a raw `<HugeiconsIcon>`), and never
keeps a list of "extra" names or a gap component for icons the kit's names lack: it imports the icon and passes it.
A lint can allow the library's icon data package and refuse its wrapper. Icônes (`missing-icon.md`) is only for an icon the
library itself does not have.

## Two settings the registry and the project disagree on

- **`noUncheckedIndexedAccess`**: on 11-26 a project with it on rejected registry code written without it (six
  unchecked index reads in `kanban-primitive.ts`). ui-agent's `audit:registry` now keeps it on, and 2026-12-02
  measured 0 errors in both shapes. If it comes back, fix it in the registry; turning the option off is a
  recorded exception, never a silent one.
- **Updates**: the registry is the source of the components and of `ui_sdk_version`. Reinstalling from it is a
  pull request of its own, `registry-intake` trusts it live, and step 1 runs again first.
