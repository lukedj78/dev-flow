# DESIGN.md → shadcn/ui mapping

> **`shadcn` CLI 4.24.1 (checked 2026-12-29 by running it).** `add`'s flags are unchanged, and every claim in
> this file still holds. Two things are new: `4.24.0` added **`--base ui-sdk`** (shadcn's components on UI SDK
> primitives, beside `base`, `radix` and `aria`), and `4.24.1` fixes import rewriting when the alias root is not
> `src/`. **We do not offer the `ui-sdk` base yet**: UI SDK is still a beta (`library-choice.md`), and the
> contract's `stack.ui_base` accepts only the other three.

> **`shadcn` CLI 4.21.1 → 4.23.0 (2026-10-01 → 10-27): all internal, with one behaviour worth knowing.**
> Re-checked 2026-11-05 at **4.23.0**: `add`'s flags (`--overwrite`, `--view`, `--diff`, `--dry-run`, `--all`,
> `--path`, `--cwd`, `--yes`) are byte-for-byte the same count as 4.21.4, and `init`, the registry resolution and
> the item format are unchanged — **nothing of ours was wrong**. One dependency change only, and it is in the MCP
> surface: `@modelcontextprotocol/sdk` + `zod-to-json-schema` out, `@modelcontextprotocol/server` in. That is the
> **third** dependency swap since `registry-intake` pinned its lock at `4.21.0`, which is now a reason to review
> that pin rather than a curiosity — the pin itself stays deliberate.
>
> The patches drop `ts-morph` and replace `cosmiconfig` with a smaller reader, fix `ERR_REQUIRE_CYCLE_MODULE`
> under `pnpm dlx` on Windows, accept a UTF-8 BOM in `components.json` / `package.json`, and skip
> `npm audit` and the funding check on npm installs. Nothing about `add`, `init`, registries or the
> item format changed, so every claim in this file still holds (checked 2026-10-09).
>
> **The one behaviour to know: for a font item's Next.js layout edit and for `tailwind.config`, the
> CLI now skips with a warning instead of writing a broken file.** A skip reads like a no-op in the
> output, so **read the warning** — the config the item expected was not written, and that is on you
> to finish. Companion packages at the same date: `@shadcn/react` 0.3.1, `@shadcn/registry` 0.1.3,
> `@shadcn/helpers` 0.2.0, `@shadcn/lint` 0.2.0. `registry-intake`'s lock stays deliberately on
> `4.21.0`; the two dropped dependencies are a reason to review a bump, not to take one silently.


shadcn/ui is not a runtime library — it's a CLI that copies component source into your repo. The theme lives in:

1. **CSS variables** in `app/globals.css` under `:root` (and `.dark` if you wire dark mode).
2. **An `@theme inline {}` block** in the same CSS file that exposes those variables to Tailwind.

Component-level customization happens by **editing the component source** in `components/ui/*` — usually the `cva` `variants` block.

> **Modern stack (current shadcn + Tailwind v4) is the default this reference assumes.** If you're integrating into an older project on Tailwind v3, see the **Tailwind v3 legacy notes** subsection at the end of "Color tokens".

## Project setup

Always run `init` non-interactively and **always run `add --all`** so the user starts with the full kit pre-styled — every primitive in `components/ui/` is yours to customize per the DESIGN.md.

### Next.js (App Router)

```bash
pnpm create next-app@latest <dir> --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-pnpm --turbopack --yes
cd <dir>
pnpm dlx shadcn@latest init --defaults --no-monorepo
pnpm dlx shadcn@latest add --all --yes
```

This produces a Next.js 16 + Tailwind v4 + shadcn project. `init --defaults` uses the canonical preset (`--template=next --preset=base-nova`), enables CSS variables, writes `components.json`, installs dependencies, scaffolds `lib/utils.ts`, `components/ui/button.tsx`, and **rewrites `app/globals.css`** with `@theme inline {}` + neutral base palette. **Don't overwrite `globals.css` from scratch afterwards — read what's there and edit/extend it.**

### Monorepo (shared `packages/ui` — the official shadcn layout)

**When `meta.json#stack.framework == "monorepo"` and `stack.ui == "shadcn"`, do NOT run `--no-monorepo` and do NOT dump components into `apps/web/components/ui/`.** Use shadcn's official monorepo structure instead: the components live in a shared **`packages/ui`** package imported as **`@workspace/ui`**, and `apps/web` consumes them.

> **Why a branch.** dev-flow's default monorepo (see `monorepo-bootstrap`) keeps shadcn components in `apps/web/components/ui/` and shares only *tokens* via `packages/design/`. That model exists for **web + mobile** monorepos, where components can't be shared across React DOM and React Native anyway (mobile uses NativeWind), so only tokens are shareable. **For a web-centric monorepo with no NativeWind consumer** — web-only, **web + agent**, or multiple web apps — that rationale doesn't hold, and the canonical shadcn `packages/ui` (`@workspace/ui`) layout is correct: it's the official path, it lets multiple web surfaces share one component set, and `shadcn add` knows how to target it. Pick this branch whenever the monorepo has no mobile/NativeWind side.

Official layout (per <https://ui.shadcn.com/docs/monorepo>):

```
apps/web/
├── components.json          # ui alias → "@workspace/ui/components", utils → "@workspace/ui/lib/utils"
├── components/              # app-specific blocks only (not primitives)
└── package.json             # depends on "@workspace/ui": "workspace:*"

packages/ui/
├── components.json          # ui alias → "@workspace/ui/components" (install target = local)
├── src/
│   ├── components/          # shadcn primitives land HERE (add --all)
│   ├── hooks/
│   ├── lib/utils.ts
│   └── styles/globals.css   # @theme inline + DESIGN.md token vars live HERE
└── package.json             # name "@workspace/ui" (or "@<slug>/ui")
```

Scaffold it with the monorepo flow (verify flags against `pnpm dlx shadcn@latest init --help`):

```bash
# from the monorepo root — uses the next-monorepo template
pnpm dlx shadcn@latest init --monorepo --base <radix|base> -d
# then add primitives FROM apps/web; the CLI routes them into packages/ui
cd apps/web && pnpm dlx shadcn@latest add --all --yes
```

Rules specific to this branch:
- **Both** `components.json` files must share identical `style`, `iconLibrary`, `baseColor`. For Tailwind v4, leave the `tailwind.config` empty in `components.json`.
- DESIGN.md tokens (the `@theme inline {}` + `:root`/`.dark` vars) go in **`packages/ui/src/styles/globals.css`**, which `apps/web/app/globals.css` imports. Don't duplicate the palette in the app.
- Imports become `import { Button } from "@workspace/ui/components/button"` (not `@/components/ui/button`).
- The web app's `next.config` must `transpilePackages: ["@workspace/ui"]` (or the `@<slug>/ui` name).
- Golden rule 3 (the "library primitive priority" below) and the folder-convention rules still apply; search and import primitives from `@workspace/ui/components/*` instead of `components/ui/*`.

### Helpers — single source of truth (mandatory)

Generic helpers (`cn`, hooks like `use-mobile`, DOM/React utilities) live in **exactly one
place** and every consumer imports from there — never copy an implementation into an app:

- **Monorepo (`packages/ui`)**: `@workspace/ui/lib/utils` (`cn`) and `@workspace/ui/src/hooks/*`.
  The `components.json` aliases already point there; `shadcn add` may still drop a hook into
  `apps/web/hooks/` (CLI quirk) — if the same hook exists in `packages/ui/src/hooks/`, the
  app-side copy is dead code: delete it.
- **Single app**: `lib/utils.ts` (`cn`) + `hooks/` — the shadcn defaults.
- **App-specific utilities** (formatters, domain helpers, slugify…) stay in the app's
  `lib/utils.ts` or a domain module — they are NOT generic helpers and don't move.

> ⚠ **`@shadcn/helpers` is NOT a generic-utils package.** The npm package `@shadcn/helpers`
> (official, shadcn, published 2026-07) exports ONLY AI-chat mock builders — `createChat`
> from `@shadcn/helpers/ai-sdk` and `@shadcn/helpers/tanstack-ai` (scripted user/assistant
> turns, simulated reasoning/tool calls/streaming with `sleep`). Use it to prototype chat
> UIs or build showcase demos **before a real backend exists**. It does NOT export `cn`,
> `composeRefs`, `useControllableState` or any DOM/React utility — never "migrate" generic
> helpers to it, and never install it for that purpose. Verify with `npm view @shadcn/helpers`
> if in doubt (the package is young; its surface may grow).

### About the `init` and `add` commands

The CLI changed in 2024-2025. **There is no `--base-color`, `--style`, or interactive "Style: New York / Default" prompt anymore.** Current flags:

- `init --defaults` — equivalent to `--template=next --preset=base-nova`. Use for new projects.
- `init --template <next|vite|react-router|laravel|astro|start>` — pick framework explicitly.
- `init --base <radix|base>` — choose the underlying primitive library. Default `base` (uses `@base-ui/react`).
- `init --no-monorepo` — skip the monorepo prompt. **Single-app projects only.** In a `stack.framework == "monorepo"` project use `--monorepo` instead (see the "Monorepo (shared `packages/ui`)" section above) — `--no-monorepo` there produces the non-canonical layout that dumps primitives into `apps/web/components/ui/`.
- `init --css-variables` / `--no-css-variables` — opt in/out of CSS variable theming. Default: yes.
- `add --all --yes` — install every component non-interactively. **This is the default in this skill** because the workflow is "customize all primitives per DESIGN.md".

`init` writes `components.json` at the project root — the anchor file `add` reads on every invocation. Don't rename or move it.

Standard dependencies installed by `init`: `cn`, `class-variance-authority`, `lucide-react`, `tw-animate-css`, plus `@base-ui/react` (or `@radix-ui/react-*` if `--base radix` was chosen) packages added per-component. In theme-only mode (no `init` run), you can assume these are present if `package.json` lists them; if not, document the gap in `STYLE_NOTES.md`.

### `cn` — one class merger, imported the way shadcn now writes it

**What changed upstream (shadcn changelog, "September 2026 - cn", read 2026-09-22):** every registry
component, block and example now imports `cn` **from the [`cn`](https://github.com/shadcn-ui/cn) package**
(`import { cn } from "cn"`), not from `@/lib/utils`. Each item declares `cn` as a dependency, so
`shadcn add` installs it in older projects too. `init` installs `cn` and writes a one-line
`lib/utils.ts` (`export { cn } from "cn"`), which is kept so your own code has one place for helpers.
*"Existing projects: Nothing breaks."* Verified on the served item (`r/styles/base-nova/separator.json`:
`dependencies: ["cn"]`) and with `shadcn add --dry-run` on a real project. We had already made `cn` our
default on 2026-09-02, behind `@/lib/utils`. What is new is that the primitives now name the package.

**Two rules follow, and they point opposite ways depending on one file:**

1. **A stock `lib/utils.ts`** (`export { cn } from "cn"`, or the old clsx + tailwind-merge helper with no
   config): **leave the `from "cn"` imports in `components/ui/` alone.** They are the same function.
   Rewriting them to `@/lib/utils` is an edit to a vendored primitive for nothing (golden rule 3), and it
   comes back on the next `add`. Agents did exactly this in the 2026-09-22 compliance runs, reading the
   new import as a broken install.
2. **A configured `lib/utils.ts`** (`createCn(...)` from `cn/config`, or `extendTailwindMerge`): **every
   `cn` must come from `@/lib/utils`, primitives included.** The package's `cn` is the *stock* instance.
   A primitive importing it bypasses the config and brings back the bug the config exists for, a class
   silently dropped. A custom type scale is the usual case: to stock tables `text-body` is a colour, so
   `cn("text-pure-white", "text-body")` loses the colour. bottega and video both carry that config for
   that reason. After every `shadcn add`, rewrite `from "cn"` to the utils alias
   (`@workspace/ui/lib/utils` in a shadcn monorepo). **The design-lint preset enforces it**: when
   `setup_design_lint.py` finds `createCn`/`extendTailwindMerge` in `lib/utils.ts`, it bans importing
   `cn` from the package everywhere but that file, `components/ui/**` included (`cn/config` and
   `{ clsx } from "cn"` stay allowed). Better still, avoid the config: with typography inside shadcn's
   numeric scale (`text-sm`…`text-4xl`, slots redefined), the stock tables are right and nothing needs
   configuring.

**Never two mergers in one workspace.** A monorepo whose `packages/ui` is on `cn` and whose `apps/web`
still has `clsx` + `tailwind-merge` runs two engines that can disagree on the same class string.
Run `migrate cn` in the lagging package. On 2026-09-22 that was bidmaster and eve-hospitality
(`apps/web`), and desko, which was never migrated. Libraries in `node_modules` that still import
`tailwind-merge`/`clsx` can be aliased to `cn`. ⚠️ **cn's `docs/aliasing.md` shows the webpack form, which
a Next 16 project never runs** — Turbopack is the default bundler. The working form is the one the official
`chatbot-template` adopted on 2026-09-28: `turbopack: { resolveAlias: { clsx: "cn", "tailwind-merge": "cn" } }`
in `next.config.ts`. The alias does not reach a library that bundles its own copy.

```ts
// lib/utils.ts — stock (what init writes now)
export { cn } from "cn"
```

```bash
npx shadcn@latest migrate cn             # an existing project on clsx + tailwind-merge — add --yes to skip the prompt
```

⚠️ **`npm i cn@0.1.x` is a different package.** The `cn` name was reused: 0.1.0–0.1.1 (2013) were
rumpl/cn, "Chuck Norris jokes"; shadcn's line starts at 0.2.0 (2026-09-01). `registry-intake` reports
this as D8, and dates D5 from the current line, not from 2013. It also reads `^0.2.4` as refusing
0.3.x, because under 1.0 the minor is the breaking number (D7).

⚠️ **`migrate` has no `--dry-run`** (that flag belongs to `add`; `migrate` takes only `-c`, `-l/--list`,
`-y`, `-f/--from`, `-t/--to`). The safety net is git: migrate on a clean tree, read `git diff`, commit
or `git checkout .`. The diff is three files — `lib/utils.ts`, that package's `package.json`, and the
lockfile.

**Three things a batch of 28 real projects taught, none of them in the docs:**

1. **In a pnpm workspace, run it inside the package that owns `components.json`**, not at the repo
   root. From the root, pnpm refuses with `ERR_PNPM_ADDING_TO_ROOT` and the CLI reports a generic
   failure that reads like a version problem.
2. **Then run `pnpm install` at the workspace root.** The migration's own install can leave sibling
   packages under-linked — one monorepo came back with 49 typecheck errors, all of them
   `Cannot find module 'next'` / `'next-intl'` in a package the migration never touched. A root
   install fixed every one.
3. **On Tailwind v3 the CLI refuses, by name**: *"The cn migration requires Tailwind CSS v4 and
   tailwind-merge v3."* You do not have to check the version yourself — but do read the error, because
   it is printed under a generic "Something went wrong" banner that invites you to retry with an older
   CLI, which will not help.

**A custom merge config survives.** A project that had built its own
`extendTailwindMerge({ extend: { classGroups: { "font-size": [...] } } })` around twenty bespoke type
tokens was rewritten onto `cn` + `cn/config` with the config intact — not flattened to the one-line
re-export — and its merge test still passed 5/5. That is parity demonstrated on real code rather than
claimed.

**Why adopting it on 2026-09-02 was safe, and what changed since:** then, the components `shadcn add` wrote imported **only `cn` from `@/lib/utils`**, so what sat behind that name was ours to choose. Since the September 2026 registry change they import the package directly (above). `cn` is a compiled drop-in with the same API and zero dependencies, and its parity is enforced in CI over 56,346 differential cases, 300,000 fuzzed strings and 5,054 custom-config cases.

**Four conditions.** Tailwind **v4 only** — on v3 stay with tailwind-merge v2. `cn build` is optional and unnecessary for most projects (*"if you're unsure whether you need it, you don't"*). **Never `cn build` in a published component library**: your consumers' classes aren't in your corpus. And `experimentalParseClassName` has no equivalent.

**Rolling back is no longer two commands.** Since the registry imports the package, every primitive added after September 2026 depends on `cn` directly. `cn` was at `0.2.4` on 2026-09-02 and `0.3.2` on 2026-09-22: re-check the line before assuming it is still pre-1.0, and remember that a `^0.2.x` range will not take 0.3.

### Serving a registry: search is opt-in, and the opt-in is the response itself

Only relevant when you **publish** a registry (ours: `@coss/*`, the eve registry). Consuming one needs
nothing here.

The CLI sends search as query params on the registry URL:

```
GET https://acme.com/r/registry.json?q=button&type=registry:ui,registry:block&limit=50&offset=0
```

`q` (query), `type` (comma-separated item types), `limit`, `offset` — all optional. A **static**
`registry.json` simply **ignores them** and returns everything; the CLI then filters locally. Nothing
breaks, no configuration, no version negotiation.

To move filtering server-side, return a `pagination` object next to `items`:

```json
{
  "name": "acme",
  "homepage": "https://acme.com",
  "items": [{ "name": "button", "type": "registry:ui", "description": "A button component." }],
  "pagination": { "total": 12, "offset": 0, "limit": 2, "hasMore": true }
}
```

**The presence of `pagination` *is* the opt-in signal** — it tells the CLI "I already filtered, don't
filter again". There is no flag to set and nothing to declare. The corollary matters more than the
feature: **if you return `pagination` you own the filtering**, so a registry that echoes a `pagination`
object while ignoring `q` will silently serve unfiltered results as if they were matches. Either
implement `q`/`type` properly or omit `pagination` entirely and let the CLI do it.

Worth reaching for only when a registry grows past what's sane to ship in one document. Below that,
static is correct and cheaper.

### Token-first install via `registry.json` (recommended for DESIGN.md projects)

shadcn's CLI accepts a **registry URL or local file path** as input to `init`. A registry is a JSON file that declares CSS variables, theme colors, dependencies, and (optionally) component recipes. When the user has a DESIGN.md, **emit a `registry.json` first**, then point `init` at it. This is more declarative, idempotent, and reproducible than running `init` and patching `globals.css` afterward.

**Three-step flow (use this in dev-flow mode for shadcn):**

The codebase lives at the **project root** (alongside `.workflow/`, NOT inside it). All commands run from the project root.

```bash
# 0. cd into the project root (where .workflow/ already exists)
cd <project-root>

# 1. Scaffold framework into the current directory (the project root).
#    `.` as the target means "scaffold here, alongside .workflow/".
pnpm create next-app@latest . --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-pnpm --turbopack --yes

# 2. Generate registry.json from DESIGN.md tokens (skill writes this file at the root).
python3 scripts/build_registry.py <project-root>
#    → <project-root>/registry.json

# 3. shadcn init using our registry (applies tokens) + add --all (installs every primitive)
pnpm dlx shadcn@latest init ./registry.json --yes
pnpm dlx shadcn@latest add --all --yes
```

**Important — `pnpm create next-app .` and `.workflow/`**: the Next.js scaffolder is happy to scaffold into a non-empty directory as long as the existing files don't clash with what it wants to write (`package.json`, `app/`, etc.). `.workflow/` is unknown to Next so it's left alone. If your scaffolder version refuses (rare), the workaround is: scaffold to a temp dir, then `mv temp/* temp/.* <project-root>/` (taking care not to overwrite `.workflow/`).

**`add --all` STAYS — the registry replaces only the *theme* portion of `init`, not component installation.** All primitives still land in `components/ui/*` and get customized per DESIGN.md `components` block in the customization step (`cva` blocks).

#### `registry.json` schema (the subset we use)

shadcn's full registry schema is at https://ui.shadcn.com/schema/registry.json. We write a `registry:style` item that carries the theme:

```json
{
  "$schema": "https://ui.shadcn.com/schema/registry.json",
  "name": "<project-slug>-design-system",
  "homepage": "<optional>",
  "items": [
    {
      "name": "design-system",
      "type": "registry:style",
      "cssVars": {
        "theme": {
          "font-display": "var(--font-display)",
          "font-body": "var(--font-body)",
          "radius": "0.5rem"
        },
        "light": {
          "background": "0 0% 100%",
          "foreground": "240 10% 3.9%",
          "primary": "55 98% 64%",
          "primary-foreground": "60 80% 8%",
          "secondary": "215 80% 53%",
          "muted": "240 5% 96%",
          "muted-foreground": "240 4% 46%",
          "border": "240 6% 90%",
          "ring": "55 98% 64%",
          "...": "..."
        },
        "dark": {
          "background": "240 10% 4%",
          "foreground": "0 0% 98%",
          "...": "..."
        }
      },
      "tailwind": {
        "config": {
          "theme": {
            "extend": {
              "borderRadius": {
                "lg": "var(--radius)",
                "md": "calc(var(--radius) - 2px)",
                "sm": "calc(var(--radius) - 4px)"
              },
              "fontFamily": {
                "display": ["var(--font-display)", "serif"],
                "body": ["var(--font-body)", "sans-serif"]
              }
            }
          }
        }
      }
    }
  ]
}
```

#### Mapping DESIGN.md → registry.json

| DESIGN.md frontmatter | registry.json target |
|---|---|
| `colors.<name>: "#hex"` | `cssVars.light.<name>: "<H S% L%>"` (HSL channels, no `hsl()` wrapper — that's how shadcn cssVars work) and an inverted derivation for `cssVars.dark.<name>` (see `dark-and-light.md`) |
| `typography.<level>.fontFamily: "Inter"` | `cssVars.theme.font-<level>: "var(--font-<level>)"` plus a `tailwind.config.theme.extend.fontFamily.<level>` entry |
| `typography.<level>.fontSize` etc. | applied later in the per-component `cva` step or in `globals.css` extra rules — registry.json's primary job is the color/font-family/radius layer |
| `rounded.<level>: "<dim>"` | `cssVars.theme.radius` (use the `md` value as canonical) plus `tailwind.config.theme.extend.borderRadius` derivations |
| `spacing.<level>: "<dim>"` | tailwind config `theme.extend.spacing.<level>` |
| `components.<name>.<prop>: "{ref}"` | not in registry.json — applied as a `cva` `variants` edit in `components/ui/<name>.tsx` after `add --all` (the customization step) |

**Rule of thumb**: registry.json carries the *theme atoms* (colors, fonts, radii, spacing). The per-component customization (Button variants, Card surfaces, Input states) is **not** baked into the registry — it's a follow-up edit on the source files installed by `add --all`. This separation keeps the registry small, reusable, and aligned with shadcn's own opinions.

#### Generating registry.json — script

There's a helper in `scripts/build_registry.py`. It reads `<root>/.workflow/DESIGN.md`, parses the YAML frontmatter, and writes `<root>/registry.json`. Use it instead of hand-writing the JSON. If a DESIGN.md token has no clean shadcn equivalent (e.g., a custom `surface-tint` not in the standard scale), preserve it under `cssVars.light` / `cssVars.dark` anyway — shadcn passes through unknown CSS variable names without errors.

#### Why this matters

Without the registry approach: skill runs `init` (writes neutral defaults), then patches `globals.css` to overwrite. Two writes, one of which is "fix what `init` just did". Fragile, hard to re-run.

With the registry approach: skill writes one declarative file, `init` reads it once. Re-running the skill (e.g., after the user edits DESIGN.md) regenerates the registry and re-runs `init` cleanly — no editing, no merging.

### About the modern Button component

shadcn's current Button uses `@base-ui/react/button` (not `@radix-ui/react-slot`). The `cva` shape is similar but the size names changed:

```tsx
import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"

const buttonVariants = cva(
  "group/button inline-flex shrink-0 items-center justify-center …",
  {
    variants: {
      variant: { default: "…", outline: "…", secondary: "…", ghost: "…", destructive: "…", link: "…" },
      size:    { default: "h-8 …", xs: "h-6 …", sm: "h-7 …", lg: "h-9 …", icon: "size-8", "icon-xs": "…", "icon-sm": "…", "icon-lg": "…" },
    },
  }
)
```

When customizing, **read the file shadcn just wrote** — copy its existing structure and edit only the variant strings to match the DESIGN.md `components` block. Don't replace the file with a simpler Radix-era stub.

### Install all primitives

`add --all --yes` is part of the standard setup commands above. The reason is intentional: this skill's job is to customize the entire kit per DESIGN.md, not to pick components à la carte. Even if the DESIGN.md only names a handful of components in §4, the user will compose the app from the full kit (button, card, input, dialog, dropdown-menu, table, sheet, tabs, toast, form, command, calendar, popover, tooltip, accordion, alert-dialog, separator, avatar, label, etc.), so everything must be present and themed.

The DESIGN.md `components` block (or its prose equivalent) then drives **per-variant overrides** (see §Components below) — you decide which variants of which already-installed components to customize.

## Color tokens → CSS variables (dark + light)

### Color value format

**Hex literals are the path of least resistance.** Tailwind v4 + the modern shadcn init both accept any CSS color format in custom properties — hex, rgb, hsl, oklch — and the `@theme inline {}` block exposes them through `var(--X)` references regardless of the underlying format. Read the file shadcn just wrote and match its convention:

- **Current shadcn (post-2024) writes OKLCH** for the base palette (e.g. `--primary: oklch(0.205 0 0)`). It's the modern P3-aware default. If you keep OKLCH, copy the format.
- **Earlier shadcn (and most existing repos) used HSL channel triplets** (e.g. `--primary: 49 100% 94%`) so opacity modifiers like `bg-primary/80` worked. If the existing repo uses this format, stay with it.
- **Hex (e.g. `--primary: #ff385c`) works too in v4** and is the most readable when the DESIGN.md gives you raw hex values directly. This is the recommended format when the spec lists hexes literally and you want one-to-one traceability.

Don't mix formats within a single file. **Read the existing `globals.css` and use what's there.** If you're rewriting from a literal-hex DESIGN.md, hex is fine — Tailwind v4's `bg-primary/80` opacity modifier works on hex variables when they're declared without a wrapper (`--primary: #ff385c`, then `var(--primary)` is colorspace-aware).

### Dark + light modes

**Generate both modes by default**, but **respect explicit single-mode declarations.** If the DESIGN.md says (in prose, in §Known Gaps, or anywhere): "no dark mode", "single light-mode theme only", "dark mode out of scope", "this is a light-only design" — **don't auto-derive the opposite mode**. Skip the `.dark` block entirely, omit `prefers-color-scheme`, and document the choice in `_design-md-mapping.json` and `STYLE_NOTES.md`. Forcing a mode the spec rejects is worse than missing one the spec wants.

For specs that don't make this declaration, generate both:

- Canonical mode = light → write tokens directly under `:root`, derive dark under `.dark`.
- Canonical mode = dark → write the **derived** light values under `:root` (so the default mode is still light unless the user opts into dark), and the canonical dark values under `.dark`. Add a hint in `STYLE_NOTES.md` explaining that dark is the source of truth.

### Where the variables live (Tailwind v4 + modern shadcn)

**`init` already wrote `globals.css` with the structure you need — extend it, don't replace it.** The file looks like this after `init`:

```css
@import "tailwindcss";
@import "tw-animate-css";
@import "shadcn/tailwind.css";

@custom-variant dark (&:is(.dark *));

@theme inline {
  --color-background: var(--background);
  --color-foreground: var(--foreground);
  --color-primary: var(--primary);
  /* …shadcn semantics… */
}

:root {
  --background: oklch(1 0 0);
  --foreground: oklch(0.145 0 0);
  /* …neutral defaults… */
}

.dark {
  /* …inverted neutrals… */
}
```

Your job is to:

1. Inside the existing `@theme inline {}` block, **add named entries for every DESIGN.md custom color** so they become Tailwind utilities (`bg-rausch`, `text-ink-black`, etc.):
   ```css
   @theme inline {
     /* keep all the shadcn semantic mappings the init wrote */
     --color-background: var(--background);
     --color-foreground: var(--foreground);
     /* …existing… */

     /* add: one entry per custom DESIGN.md token */
     --color-rausch: var(--rausch);
     --color-ink-black: var(--ink-black);
     --color-ash-gray: var(--ash-gray);
     /* … */
   }
   ```
2. Inside `:root`, **replace the neutral defaults with DESIGN.md values** AND **add the raw color variables** for the custom names:
   ```css
   :root {
     /* DESIGN.md raw values */
     --rausch: #ff385c;
     --ink-black: #222222;
     --ash-gray: #6a6a6a;
     /* … */

     /* shadcn semantic mapping (point at the raw values) */
     --background: var(--canvas-white);
     --foreground: var(--ink-black);
     --primary: var(--rausch);
     --primary-foreground: var(--canvas-white);
     /* … */
   }
   ```
3. If both modes are needed, repeat the mapping inside `.dark` with appropriate inverts. If single-mode only, **delete the `.dark` block** the init wrote.

This is the v4 way. There's no separate `tailwind.config.ts`. Don't try to add one — Tailwind v4 ignores it unless you opt in via `@config`.

### Tailwind v3 legacy notes

If integrating into an existing Tailwind v3 project (check `package.json` for `tailwindcss` version starting with `3`), the convention is different:
- Variables go in `:root` / `.dark` in `globals.css` using HSL channel triplets (`H S% L%`, no wrapper).
- Tailwind reads them via `extend.colors` in `tailwind.config.ts` using `hsl(var(--X) / <alpha-value>)`.
- The `<alpha-value>` placeholder is required for opacity modifiers to work.

In this case, write the colors as HSL triplets, keep the `tailwind.config.ts` extend block, and don't try to migrate the project to v4 unless the user explicitly asks.

### Derivation rule for the non-canonical mode

- For surfaces (`background`, `card`, `popover`, `muted`): invert the L channel within the same H/S family. A 9% L surface becomes a 96% L surface; a 14% L muted becomes an 88% L muted. Keep the relative ladder intact.
- For `foreground` / `*-foreground`: invert L symmetrically so contrast is preserved.
- For brand colors (`primary`, `secondary`, `accent`, `destructive`, `ring`): keep them. Only adjust their `*-foreground` if the inverted contrast demands it.
- For `border` / `input`: shift L towards the opposite mode's neutral (e.g. dark border at 22% → light border at 90%).

```css
:root {
  /* Auto-derived light values (canonical mode = dark in DESIGN.md) */
  --background: 230 9% 96%;
  --foreground: 240 6% 12%;
  --primary: 49 100% 94%;
  --primary-foreground: 47 100% 11%;
  --secondary: 191 100% 87%;
  --secondary-foreground: 191 100% 12%;
  --card: 232 9% 12%;
  --card-foreground: 240 6% 90%;
  --muted: 232 9% 14%;
  --muted-foreground: 240 6% 65%;
  --accent: 191 100% 50%;
  --accent-foreground: 191 100% 12%;
  --destructive: 4 100% 84%;
  --destructive-foreground: 358 100% 21%;
  --border: 234 6% 22%;
  --input: 234 6% 22%;
  --ring: 49 100% 50%;
  --radius: 0.5rem;
}

.dark {
  /* Canonical mode from DESIGN.md (e.g. dark) */
  --background: 230 9% 9%;
  --foreground: 240 6% 90%;
  --primary: 49 100% 94%;
  --primary-foreground: 47 100% 11%;
  --secondary: 191 100% 87%;
  --secondary-foreground: 191 100% 12%;
  --card: 232 9% 12%;
  --card-foreground: 240 6% 90%;
  --muted: 232 9% 14%;
  --muted-foreground: 240 6% 65%;
  --accent: 191 100% 50%;
  --accent-foreground: 191 100% 12%;
  --destructive: 4 100% 84%;
  --destructive-foreground: 358 100% 21%;
  --border: 234 6% 22%;
  --input: 234 6% 22%;
  --ring: 49 100% 50%;
  --radius: 0.5rem;
}
```

Wire the toggle with `next-themes` (`<ThemeProvider attribute="class" defaultTheme="dark">` if dark is canonical).

Mapping rule of thumb (DESIGN.md → shadcn semantic names):

| design.md token             | shadcn variable                       |
|-----------------------------|---------------------------------------|
| `colors.background`         | `--background`                        |
| `colors.surface`            | `--background` (if no separate bg)    |
| `colors.on-surface`         | `--foreground`                        |
| `colors.surface-container`  | `--card`, `--popover`                 |
| `colors.on-surface-variant` | `--muted-foreground`                  |
| `colors.primary`            | `--primary`                           |
| `colors.on-primary`         | `--primary-foreground`                |
| `colors.secondary`          | `--secondary`                         |
| `colors.on-secondary`       | `--secondary-foreground`              |
| `colors.tertiary`           | `--accent`                            |
| `colors.on-tertiary`        | `--accent-foreground`                 |
| `colors.error`              | `--destructive`                       |
| `colors.on-error`           | `--destructive-foreground`            |
| `colors.outline`            | `--border`, `--input`                 |
| `colors.surface-tint`       | `--ring`                              |

For tokens that don't have a clean semantic counterpart (e.g. `primary-fixed`, `secondary-container`, custom names), add **extra variables** in `:root` and reference them via Tailwind's `extend.colors` so they remain usable:

```js
// tailwind.config.ts (excerpt)
extend: {
  colors: {
    "primary-container": "hsl(var(--primary-container) / <alpha-value>)",
    "on-primary-container": "hsl(var(--on-primary-container) / <alpha-value>)",
    // ...
  },
}
```

### Handling Material 3-style token sets

When the DESIGN.md uses the full Material 3 palette (you'll spot it from the long list of `surface-container-lowest/low/.../highest`, `*-fixed`, `*-fixed-dim`, `inverse-*`, `outline-variant` etc.), the spec is going to define 40-50 colors instead of shadcn's ~14 semantics. **Expose every extra token as its own named Tailwind color** pointing at a CSS variable — don't try to fold them into the closest shadcn semantic.

The reasoning: the user will want to write `bg-tertiary-container` or `text-on-surface-variant` directly on their components. Shadcn's 14 semantics are only for the primitives that ship with the library — they're not a "complete palette," they're "the names shadcn's own components read." Everything outside that set is the user's API surface and must be named clearly.

So for a M3-style DESIGN.md, the workflow is:

1. Map the 14 shadcn semantics from the table above (so the stock `Button`, `Card` etc. look right).
2. Then write **one CSS variable + one Tailwind color entry per remaining DESIGN.md color**, keeping the original kebab-case names. Don't drop, don't merge.

### Sanity checks before declaring colors done

Run these checks after writing the variables. They catch the failure modes that the spec → CSS pipeline produces silently:

1. **Identical colors across different roles.** If two `colors.X` resolve to the same hex (e.g. `surface-tint: #e9c400` equals `primary-fixed-dim: #e9c400`), and they map to roles meant to be visually distinct (focus ring vs. brand highlight), flag the collision in `_design-md-mapping.json` under a `collisions` key. The user may want to nudge one of them by a few percent L for distinguishability.

2. **`tertiary` is near-white or near-black with non-default mode.** `colors.tertiary` → `--accent` is the recommended map, but shadcn primitives like `Command`, `DropdownMenu`, `Select` use `bg-accent` for hover states. If `--accent` ends up near-foreground (e.g. tertiary `#fcf3ff` in a dark theme), those hovers become invisible. Either remap to a different M3 token (`tertiary-container` is often safer for hover surfaces) or leave the shadcn semantic at its default and expose `tertiary` only as a custom Tailwind color. Document the choice in `_design-md-mapping.json` under `inferred`.

3. **`on-X` contrast is reasonable against `X`.** If the parsed `on-error` ends up *darker* than `error` in dark mode (a literal port of M3 light values into a dark spec), text on the destructive surface will be unreadable. Spot-check the worst-case pairs with a quick contrast estimate (luminance diff > 0.5 is fine; below that, flag in `STYLE_NOTES.md` so the user reviews).

These don't have to block writing the files — but they have to land in `_design-md-mapping.json` so a reviewer (human or future agent) can see what was inferred.

## Typography → @theme + font loading

For each typography level the DESIGN.md defines:

### Step 1 — Resolve which fonts to load

The DESIGN.md will list font families. Sort them into three buckets:

**A. Google Fonts** (Inter, Space Grotesk, Public Sans, Manrope, Geist, etc.):
- **Next.js**: `next/font/google` in `app/layout.tsx`. Expose as a CSS variable on `<html>`.

**B. System fallbacks** (`system-ui`, `ui-sans-serif`, `-apple-system`): no loading — pass through directly in the font-family chain.

**B-bis. On npm but not on Google Fonts** — **Fontsource** (`@fontsource-variable/<family>`) packages
a large set of open faces, including many Google Fonts and plenty that are not. It is **self-hosted by
construction** (the files ship in the package), so it has the same privacy property as
`next/font/google` and none of the runtime fetch. Prefer `next/font/google` when the face *is* on
Google Fonts — it subsets and handles `font-display` for you — and reach for Fontsource when it is
not. **Import every face you reference**, at the top of the CSS file:

```bash
npm install @fontsource-variable/inter @fontsource-variable/cormorant-garamond
```

```css
@import "@fontsource-variable/inter";
@import "@fontsource-variable/cormorant-garamond";
```

A face referenced in `--font-*` but never imported does not error — it falls through to the next
entry in the chain, so the page renders in the system font and looks merely *slightly* wrong. Check
the chain against the imports before declaring the fonts done.

**C. Custom / proprietary / non-Google fonts** (Airbnb Cereal VF, Circular Std, Söhne, F37 Glare, brand-licensed fonts): **STOP and ASK THE USER** before substituting. See "Missing font policy" below.

### Missing font policy — ASK, don't silently substitute

**First: does the DESIGN.md already name its substitute?** A well-written one does — brand faces are
licensed and their authors know it, so the spec says what to use instead. **If it does, that is the
answer and there is nothing to ask**: install the named substitute (Google Fonts or Fontsource), and
say in the report which brand face was replaced by which substitute, citing the DESIGN.md. Asking a
user to decide something their own spec already decided is noise.

When the DESIGN.md specifies a custom or proprietary font that isn't a Google Font **and names no
substitute**:

1. **Check the project for `.woff2` files** under `public/fonts/<family>/` or any sibling location. If present, use them via `next/font/local`. Done.

2. **If no font files are found**, **explicitly ask the user** before falling back:

   > Il DESIGN.md menziona **`<Brand Font>`**, che è proprietario / non disponibile su Google Fonts. Tre opzioni:
   >
   > 1. **Hai i file `.woff2`** (e/o `.woff`, `.ttf`)? Se sì, dimmi il path o droppali in `public/fonts/<brand-font>/` e procedo.
   > 2. **Vuoi che usi il fallback documentato dal DESIGN.md** (di solito menzionato in §Typography sotto "Note on Substitutes" o simile — es. Inter per Cereal, Inter per Circular)?
   > 3. **Vuoi che suggerisca un fallback** in base al carattere (geometrico → Inter / Manrope; humanist → Source Sans 3 / Public Sans; serif → Lora / Source Serif)?
   >
   > Se procedi con un fallback, lo annoto in `STYLE_NOTES.md` come gap esplicito così l'utente potrà sostituire più tardi senza perdere il riferimento.

   Wait for the user's answer before generating any font code. Don't pick silently — the user may have the licensed file on disk, may want to hold off until they purchase, or may have a strong opinion about the substitute. Silent fallback hides the cost of the choice.

3. **When using a fallback**, document the deviation explicitly in:
   - `STYLE_NOTES.md` under "Known gaps" with a short paragraph: which font was requested, which is being used, why, and how to swap later.
   - `_design-md-mapping.json` under `fallbacks` with `{ token, fallback, reason }`.
   - Add a `.tracking-display-tight` (`-0.01em` letter-spacing) utility if the substitute is visibly looser than the original at display sizes — most geometric sans-serif substitutes are.

### Step 2 — Load only the weights the DESIGN.md declares

**Read the typography table.** If the DESIGN.md says "weights observed: 500, 600, 700. No 400-regular — body weight is 500", **load only those weights**. Don't default to `["400", "500", "600", "700"]` for safety.

```tsx
// app/layout.tsx — Next.js example
const cereal = Inter({
  variable: "--font-cereal",
  subsets: ["latin"],
  weight: ["500", "600", "700"], // exactly what DESIGN.md §3 lists
  display: "swap",
});
```

Loading every weight "just in case" doubles or triples the font payload and silently allows code to render in 400-regular when the design system explicitly forbids it. The DESIGN.md is your contract.

### Step 3 — Wire fonts in `@theme inline {}`

> #### ⚠️ `--font-heading` is read by small component titles, not by page headings
>
> Verified 2026-10-09 against the `base-nova` registry: **`card`, `dialog` and `sheet` write
> `font-heading` in their source** — so `CardTitle`, `DialogTitle` and `SheetTitle` take that token,
> at roughly 16px.
>
> **So pointing `--font-heading` at the display face is a trap**: a serif cut for 48px, set at 16px
> inside every card, is the kind of wrongness nobody can locate — the page looks off and the tokens
> all check out. **Keep `--font-heading` on the sans unless the display face genuinely reads at
> 16px**, and give page headings the display face through the type tokens instead
> (`type-display-lg` and friends, §Step 4). When the DESIGN.md's display face does read small — many
> grotesques do — point it there and say so in the report, because it is a deliberate choice either
> way.


In `globals.css`:

```css
@theme inline {
  --font-sans:    var(--font-cereal), Inter, "ui-sans-serif", "system-ui", "-apple-system", sans-serif;
  --font-display: var(--font-cereal), Inter, "ui-sans-serif", "system-ui", sans-serif;
  --font-mono:    var(--font-geist-mono);
}
```

Tailwind v4 reads `--font-X` directly to generate `font-X` utilities. **Always include a fallback chain** so layout doesn't shift before the variable resolves.

### Step 4 — Type scale tokens: inside shadcn's scale, never beside it

**Redefine Tailwind's own slots. Do not add semantic names.** The shadcn primitives are written with
`text-sm`, `text-xs` and `text-base` — on a real `base-nova` scaffold, `text-sm` ×92, `text-xs` ×29,
`text-base` ×10 across 60 components, and no other type vocabulary. A parallel set such as
`--text-body` / `--text-headline-xl` compiles, renders, and never reaches a single `<Button>`, which
keeps Tailwind's default line-height while the design system talks to nobody.

> **And there is a second reason, mechanical and worse: `cn()` silently drops one of the two classes.**
> Verified on 2026-10-09 by running `cn@0.4.0`, after shadcn's own skill flagged it, and **re-run on 2026-11-05 at
> `cn@0.5.2`** (still the current release on 2026-12-29) — unchanged, although `cn` was rewritten in between (zero runtime dependencies now, with
> `tailwind-merge` inlined and new `./engine` / `./compiler` entries). The re-run also measured the half that
> makes this a rule rather than a warning: **the numeric scale is immune in both write orders** —
> `cn("text-2xl text-muted-foreground")` and `cn("text-muted-foreground text-2xl")` both keep the two classes —
> while the semantic name loses one either way round:
>
> ```
> cn("text-display-lg text-muted-foreground")  →  "text-muted-foreground"   // the size vanishes
> cn("text-muted-foreground text-display-lg")  →  "text-display-lg"         // the colour vanishes
> cn("text-2xl text-muted-foreground")         →  both survive              // a KNOWN key is fine
> cn("type-display-lg text-muted-foreground")  →  both survive              // a different prefix is fine
> ```
>
> `tailwind-merge` cannot classify a custom `text-*` key, so it files it with the **colours** and
> keeps only the last of the group — **and which one dies depends on the order they were written in**.
> So a parallel semantic scale does not merely fail to reach the primitives: wherever a size and a
> text colour meet on one element, one of them disappears, silently, order-dependently, and only in
> the places where both happen to be present. That is the worst shape a styling bug can have, and we
> adopted `cn` across the fleet on 2026-09-02, so it applies to every project.
>
> **If a DESIGN.md genuinely demands named type tokens** — some do, and forcing them onto `text-sm`
> loses the author's intent — the escape hatch is a **different prefix**, not a `--text-*` key:
> declare each level as `@utility type-<name>` with the family, size, weight, line-height and
> tracking inside it. `type-*` is unknown to `tailwind-merge` in a way that costs nothing, because it
> collides with no group. Convert pixel tracking to `em` so the ratio survives a `clamp()`
> (`-1px / 48px = -0.021em`), which is the same size-specific-tracking rule
> `transitions/references/animation-standards.md` records from Apple's typography guidance.

Map each DESIGN.md level onto its **nearest** slot, so every name keeps the sense it has in any
shadcn block, and carry DESIGN.md's line-height, tracking and weight as modifiers:

```css
@theme inline {
  /* DESIGN.md caption 12px → text-xs (default 12px) */
  --text-xs: 12px;
  --text-xs--line-height: 1.4;
  --text-xs--letter-spacing: 0.01em;
  /* DESIGN.md body 14px → text-sm (default 14px) */
  --text-sm: 14px;
  --text-sm--line-height: 1.55;
  /* DESIGN.md body-lg 16px → text-base (default 16px) */
  --text-base: 16px;
  --text-base--line-height: 1.6;
  /* DESIGN.md h2 22px → text-xl (default 20px, nearest) */
  --text-xl: 22px;
  --text-xl--line-height: 1.25;
  --text-xl--letter-spacing: -0.01em;
  --text-xl--font-weight: 600;
  /* DESIGN.md h1 32px → text-3xl (default 30px, nearest) */
  --text-3xl: 32px;
  --text-3xl--line-height: 1.15;
  --text-3xl--letter-spacing: -0.02em;
  --text-3xl--font-weight: 700;
}
```

Rules that fall out of it:

- **A level with the same size as another and a different weight is not a token.** An `h3` at 16px/600
  next to a `body-lg` at 16px/400 is `text-base font-semibold`.
- **Two levels that land on the same slot need a decision, not a new name.** Either one moves (a
  13px `label` beside a 12px `caption` both want `text-xs`) and DESIGN.md is updated to match, or the
  document is wrong about having two levels. Record the choice in `_design-md-mapping.json`.
- **Write the mapping as a comment beside each slot**, as above. Traceability to DESIGN.md lives there,
  not in the class name.
- **Redefining a slot changes every existing use of it.** On a scaffold that is the point — the
  primitives start rendering DESIGN.md. On an existing app, compare computed font-size, weight,
  line-height and tracking before and after on real pages; on annotix that comparison found exactly
  two size transitions across 680 text nodes, both intended, and 148 line-height changes the code had
  never declared and was inheriting by accident.

`@shadcn/lint`'s `no-arbitrary-values` then speaks the same scale: `text-[17px]` is reported with
*"Nearest on the scale: text-base (16px), text-lg (18px)"*, reading the redefined values.

### Tailwind v3 legacy — type scale

If the project is v3, the equivalent goes in `tailwind.config.ts`:

```ts
extend: {
  fontFamily: {
    display: ["var(--font-display)", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
    sans:    ["var(--font-sans)",    "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
  },
  fontSize: {
    "headline-xl": ["72px", { lineHeight: "80px", letterSpacing: "-0.04em", fontWeight: "700" }],
    // one entry per level
  },
}
```

## Rounded → @theme radius scale

> ### ⚠️ Corrected 2026-10-09 — this section was making the mistake §Step 4 forbids
>
> Step 4 says a parallel set of semantic type names *"compiles, renders, and never reaches a single
> `<Button>`"*. **The same is true of semantic radius names, and this section used to prescribe
> them.** Verified by reading the real component sources from the `base-nova` registry:
>
> | Component | What its source actually writes |
> |---|---|
> | `button` | `rounded-lg`, plus the cap `rounded-[min(var(--radius-md),10px)]` / `…,12px)]` |
> | `input` | `rounded-lg` |
> | `card`, `dialog` | `rounded-xl` (`rounded-t-xl` / `rounded-b-xl` on card parts) |
> | `badge` | `rounded-4xl` (the pill) |
>
> So `--radius-button: 8px` reaches nothing: `button.tsx` asks for `rounded-lg`, which reads
> `--radius-lg`. **Pin the Tailwind steps the components use**, with the DESIGN.md's step written in
> the comment so the mapping stays readable:
>
> ```css
> @theme inline {
>   --radius-sm:  4px;    /* DESIGN.md xs — small accents */
>   --radius-md:  6px;    /* sm — menu, select and command items */
>   --radius-lg:  8px;    /* md — buttons, inputs, selects, tabs, popovers, menus */
>   --radius-xl:  12px;   /* lg — cards, dialogs, command */
>   --radius-2xl: 16px;   /* xl — toasts, large containers */
>   --radius-4xl: 9999px; /* pill — badges */
> }
> ```
>
> **Replace the existing `--radius-*` lines rather than adding a second block**, and confirm the
> classes for the style you actually installed, because the eight differ
> (`references/shadcn-styles.md`):
>
> ```bash
> grep -ohE "rounded-(\[[^ \"]+\]|[a-z0-9]+)" components/ui/*.tsx | sort | uniq -c
> ```
>
> **The cap is deliberate**: `rounded-[min(var(--radius-md),10px)]` keeps small buttons and select
> triggers from going rounder than their height allows. When the DESIGN.md wants rounder small
> controls, **edit the cap** — raising `--radius-md` alone will not move them.
>
> A semantic name still earns its place for something with **no** Tailwind step behind it — a
> `--radius-search` on a bespoke search field you wrote yourself. The rule is the same as Step 4's:
> redefine the slot the primitives read; add a name only for what the primitives never see.

In Tailwind v4, write radius tokens directly into `@theme inline {}`:

```css
@theme inline {
  --radius-tag:    4px;
  --radius-button: 8px;
  --radius-card:   14px;
  --radius-pill:   20px;
  --radius-search: 32px;
  --radius-circle: 9999px;

  /* If the DESIGN.md declares a shadcn-compatible scale, also set: */
  --radius: var(--radius-button); /* shadcn's components consume this */
}
```

Then `rounded-card`, `rounded-pill`, etc. work as utilities. Use the DESIGN.md's literal values — don't compute from a base unless the spec uses relative math.

### Tailwind v3 legacy — radius

```ts
extend: {
  borderRadius: {
    sm: "calc(var(--radius) - 4px)",
    DEFAULT: "var(--radius)",
    lg: "var(--radius)",
    xl: "calc(var(--radius) + 4px)",
    full: "9999px",
  },
}
```

## Spacing → @theme spacing extension

Tailwind v4's default spacing scale (4px base) is kept; **don't replace it**. Add named tokens for DESIGN.md custom values inside `@theme inline {}`:

```ts
extend: {
  spacing: {
    gutter: "24px",
    "container-max": "1280px",
    "margin-mobile": "16px",
    "margin-desktop": "64px",
  },
  maxWidth: {
    container: "var(--container-max, 1280px)",
  },
}
```

## Elevation, control heights, dark bands and focus

Four alignments taken from shadcn's own `design-system` skill (MIT, 2026-10-09) and kept because each
one is a mechanical fact rather than a preference.

### Elevation goes in `@theme`, not `@theme inline`

`@theme inline` is for variables that point at other variables; a shadow is a literal value, so it
belongs in `@theme`. Copy multi-layer shadows **verbatim** from the DESIGN.md — flattening two layers
into one is the difference between a surface that floats and one that looks printed on.

```css
@theme {
  --shadow-xs: 0 0 #0000;
  --shadow-sm: 0 1px 3px rgb(20 20 19 / 0.08);
  --shadow-lg: 0 1px 3px rgb(20 20 19 / 0.08), 0 8px 24px rgb(20 20 19 / 0.06);
}
```

**Set `--shadow-xs` to `0 0 #0000` when the DESIGN.md is hairline-only**, because inputs and outline
buttons use that step — leave it at the default and a system that specified borders instead of
shadows gets a faint shadow on every field anyway.

### Control heights move together, or forms misalign

Changing a button's height is never one edit. In `base-nova` the 32px default lives in **eleven**
places, and a form with a 40px button beside a 32px input reads as broken without anyone being able
to say why:

`button.tsx` (`h-8`, `size-8` icon) · `input.tsx` (`h-8`) · `input-group.tsx` (`h-8`) · `select.tsx`
(`data-[size=default]:h-8`) · `native-select.tsx` (`h-8`) · `combobox.tsx` (`min-h-8` chips) ·
`toggle.tsx` (`h-8 min-w-8`) · `input-otp.tsx` (`size-8` slot) · `tabs.tsx`
(`group-data-horizontal/tabs:h-8`) · `menubar.tsx` (`h-8`) · `command.tsx` (`h-8!` input group).

**Re-grep before editing, because the eight styles use different values:**

```bash
grep -n "\bh-8\b\|\bsize-8\b" components/ui/*.tsx
```

### A dark band is free — `className="dark"` on the section

shadcn's dark variant is `@custom-variant dark (&:is(.dark *))`, which scopes to **descendants**. So
`className="dark"` on any wrapper renders everything inside it with the dark tokens: a dark footer, a
featured pricing card, a product mockup band, with no duplicated styles and no second theme.

- **The DESIGN.md defines dark surfaces** (mockups, footers) → put them in `.dark` and use the
  wrapper for the bands that want them.
- **The DESIGN.md is light-only** → derive `.dark` from the brand's known dark surfaces, **and tell
  the user it is derived**. A derived dark mode presented as specified is the kind of silent
  invention `anti-slop-fallbacks.md` exists to prevent.

### Focus: match the treatment, do not default to the ring

Two shapes. The DESIGN.md names one; **when it says nothing about focus, take the solid outline**: the default ring at
50% is about 2:1 on a light page, under the 3:1 a focus mark needs, and on a filled button it is all that shows.

- **Ring with alpha** ("3px coral at 15%") → replace `ring-ring/50` with the documented alpha on the
  field components: `input`, `textarea`, `input-group`, `select`, `native-select`, `combobox`,
  `input-otp`.
- **Solid outline with offset** → an **unlayered** rule, so it beats the components' `outline-none`,
  and cancel the ring shadow it would otherwise sit on top of:

```css
:is(button, a[href], [role="button"], [role="tab"], [role="checkbox"],
    [role="radio"], [role="switch"], [role="slider"]):focus-visible {
  outline: 2px solid var(--ring);
  outline-offset: 2px;
  --tw-ring-shadow: 0 0 #0000;
}
```

That selector covers **actions only**; field controls keep their ring. Add
`input, textarea, select, [role="combobox"]` only when the DESIGN.md puts the outline on fields too.
Either way `shadscan`'s a11y rules still apply — a focus style that matches the brand and fails
contrast is a finding, not a win.

## Components → variant overrides

The `components` block describes **how a named component should look**. In shadcn, that means editing the `cva` definition in `components/ui/<name>.tsx`.

Pattern: group the spec keys per component (`button-primary`, `button-primary-hover` → `Button` `default` variant + its hover state).

Example for `button-primary` / `button-primary-hover`:

```tsx
// components/ui/button.tsx (excerpt)
const buttonVariants = cva(
  "inline-flex items-center justify-center font-display uppercase tracking-wider transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "bg-primary text-primary-foreground rounded-lg hover:bg-primary-fixed",
        secondary:
          "bg-transparent text-secondary border border-secondary/40 rounded-lg hover:bg-secondary/10",
        // ...
      },
      size: {
        default: "h-12 px-3",
        // ...
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);
```

Mapping rules:

- `backgroundColor` → `bg-<token>` (use the exact extend name).
- `textColor` → `text-<token>`.
- `rounded` → `rounded-<scale>`.
- `padding` → `p-[12px]` literal, or a Tailwind shorthand if it lines up with the scale.
- `height` / `width` → `h-12` / `w-…` (use arbitrary values when no scale match).
- `typography` → corresponding `text-<level> font-<family>` combo.

**When the markdown body contradicts or extends the YAML, trust the body.** The YAML is the schema-bound subset; the body is the human-readable rationale and often carries detail the spec can't express. Examples: the YAML says `button-secondary: { backgroundColor: transparent }` with no `borderColor`, but the body says "secondary buttons remain ethereal with a cyan outline" — add the border. Body says "subtle text-shadow glow on headline-xl on dark backgrounds", spec doesn't have a `textShadow` field — encode it as a `.headline-glow` utility. In every such inference, write it down in `_design-md-mapping.json` under `inferred` so the next reader knows it wasn't in the YAML.

If the DESIGN.md component name has no obvious shadcn counterpart (e.g. `card-glass-level-2`, `badge-celestial`, `hero-headline`), don't force-fit. Instead:

- Add a new variant to the closest shadcn component (e.g. `Card` gets a `glass` variant).
- If it's purely decorative (hero headline, custom badge), create `components/styled/<name>.tsx` as a thin wrapper component the user can import.

## Markdown body → STYLE_NOTES.md + Tailwind plugins

Many qualitative rules in the body don't map to tokens. Translate them as follows:

| Body says…                                   | Encoding                                                              |
|----------------------------------------------|-----------------------------------------------------------------------|
| "Use radial gradients for hero backgrounds"  | Add `.bg-hero-radial` utility in `globals.css` `@layer utilities`.    |
| "Glassmorphism: 20px blur, 1px inner stroke" | Add `.glass` utility (`backdrop-blur-xl bg-white/5 border-white/10`). |
| "Ambient glow on hover"                      | Add `.glow-primary` utility with `box-shadow: 0 0 24px hsl(var(--primary)/0.6)`. |
| "Tight letter spacing on monumental headers" | Already encoded in `fontSize` `letterSpacing` if the spec defined it. Otherwise note in STYLE_NOTES. |
| "Do/Don't" rules                             | Verbatim into `STYLE_NOTES.md`. |

Always create `STYLE_NOTES.md` at the project root with:
- a one-paragraph summary of the brand (from Overview),
- the verbatim Do's and Don'ts,
- any rules that couldn't be encoded mechanically,
- a link back to `DESIGN.md` as the source of truth.

## Showcase page

Generate `app/showcase/page.tsx` (or `src/app/showcase/page.tsx`). Render:

1. A grid of color swatches (one per `colors.*`).
2. A typography ladder (one paragraph per `typography.*` level showing the actual font + size + leading).
3. Every defined `components.*` rendered in its real Tailwind classes — both base and hover states (you can use `:hover` group classes or a "hovered" state flag for the static page).
4. The radius scale and the spacing tokens visualized as boxes.

Keep it visual, no business logic. This is the verification surface.

## Sanity checklist before declaring done

- `pnpm dev` runs without errors.
- `/showcase` renders.
- A spot check of 3 colors and 2 typography levels matches the DESIGN.md visually (use a color picker on the screenshot if uncertain).
- Buttons defined in the spec have the right hover state.
- `STYLE_NOTES.md` is present and references `DESIGN.md`.

## Found on streaming-hub (2026-10-20, base-luma, Next 16.4.2) — check each on the next scaffold

- **Hooks and `$CLAUDE_PROJECT_DIR`.** In a Claude desktop session whose primary folder is a scratch
  workspace (the project only an *added* directory), `$CLAUDE_PROJECT_DIR` and the hook's cwd are the scratch
  folder. Then `python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/registry_intake.py"` exits **2** (file not found)
  and blocks every Bash/Write/Edit — the agent cannot repair the file itself; the user has to move
  `.claude/settings.json` aside. The node guard exits **1** in the same spot: no error, no protection.
  Keep the standard form (it is what `registry-intake check` can review) and tell the user to open sessions
  on the project folder; probe the guard once (`Write` a file with a raw `<button>`, expect a refusal).
- **Overwriting `next.config.ts` drops create-next-app 16.4's Tailwind loader**
  (`turbopack.rules["*.css"] = { loaders: ["@tailwindcss/turbopack"], as: "*.css" }`, no postcss config).
  Symptom: `Can't resolve 'tw-animate-css'` from globals.css. Merge into the generated config, never replace it.
- **`loading.tsx` at `app/[locale]/` turns every 404 into HTTP 200**: the Suspense boundary streams the
  status before the catch-all calls `notFound()`. Put it in the route group that needs it.
- **Primitives ship English strings** (`sr-only` "Close", "Previous slide", `aria-label="Loading"`, toast,
  pagination, breadcrumb, sidebar): golden rule 2 — route them through a `Primitives` next-intl namespace.
- **If the DESIGN.md's canonical background is dark and `destructive` is a fill colour**, `text-destructive`
  used as text (field errors, alert, menus) can fail contrast: measure it, and when it fails add a `*-text`
  token and use it for every text use in `ui/`.
- **If the DESIGN.md bans blur**, remove the `backdrop-blur` the overlays ship with (dialog, alert-dialog,
  sheet, drawer); otherwise leave it.
- **Links styled as buttons:** `<Button nativeButton={false} render={<Link/>}>` gives the anchor
  `role="button"`. Navigation stays a link: `<Link className={cn(buttonVariants({ variant }))}>`, **with `cn`**: `cva` only
  joins the classes, so without it the base `border-transparent` can beat the variant's border and an outline link has none.
- **Biome** must exclude `src/components/ui`, the shadcn-added lib/hooks files, `scripts/guard`,
  `eslint.design-system.mjs`, `.claude`, `.workflow` and `registry-lock.json`: `biome check --write` on the
  guard copies breaks `setup_design_lint.py --check` (it compares them byte for byte). The `lint` script runs
  `biome check --error-on-warnings && eslint src --max-warnings 0` — Biome has no `--max-warnings`.

## Scaffolding with shadcn — what Steps 2 and 4 of `SKILL.md` need

### The follow-up question: which primitive base

**If they pick shadcn, ask the follow-up: which primitive base — Base UI, Radix, or React Aria?** (`shadcn create --base base|radix|aria`). shadcn CLI v4 builds on any of them, with the same component API and blocks across variants. **Default Base UI** (shadcn's default for new projects since 2026-07; full component + block coverage, MUI-team a11y). Pick **Radix** (the long-standing base, still fully supported) or **React Aria** (`--base aria`, Adobe's a11y-first primitives, first-class since 2026-07) explicitly. Record as `stack.ui_base`. This is distinct from picking standalone Base UI (`stack.ui = "base-ui"`, no shadcn CLI) — see `references/library-choice.md`. **Hybrid asking** (per dev-flow): also ask `icon_library` (lucide default), and `rtl` only when the project is multilingual/RTL. **Don't** ask base color / theme — the DESIGN.md tokens own the visual layer; `css_variables` stays `true`.

### Monorepo, preset or DESIGN.md-first, and the parameters

- **Monorepo first:** if `meta.json#stack.framework == "monorepo"` and the monorepo is web-centric (no NativeWind/mobile side — e.g. web-only or web + agent), follow this file's **"Monorepo (shared `packages/ui`)"** section: scaffold with `shadcn init --monorepo` so primitives land in a shared `packages/ui` (`@workspace/ui`), NOT in `apps/web/components/ui/`. The single-app flow below (and `--no-monorepo`) is for non-monorepo projects (or the web+mobile case where components stay app-local). **Two visual-config paths — they are mutually exclusive:**
  - **A) Preset path** (when `stack.shadcn_preset` is set): the preset owns the visual layer. Scaffold with `pnpm dlx shadcn@latest init --preset ${stack.shadcn_preset} --template ${framework} --base ${stack.ui_base ?? "base"} --yes`, then `pnpm dlx shadcn@latest add --all --yes`. **Skip `build_registry.py` / the `registry.json` token install** — the preset already encodes colors/theme/fonts/icons/radius. (Helpers: `preset decode` to inspect, `preset url`/`preset open` to view in browser.)
  - **Pick a style first, in both paths — it is the layer the tokens cannot reach.** `references/shadcn-styles.md` has the eight (`vega`, `nova`, `maia`, `lyra`, `mira`, `luma`, `rhea`, `sera`) with what each one *actually* sets, read from the CLI's own bundle: the icon library, the body font and the heading font. CSS variables carry colour, radius, shadows and type; **the style carries control padding, density, how rounded and how raised**, baked into the component source — so the wrong one means fighting `button.tsx` for the rest of the project. Read the DESIGN.md's radius scale, control heights, shadow treatment and density, match the character column, and **state the choice and the reason in one line** before writing code. ⚠️ **The style sets the icon library**: `maia` and `mira` are `hugeicons`, **`lyra` is `phosphor`** — which `icon_library`'s enum does not name — so record what `info --json` reports in `stack.icon_library` rather than assuming `lucide`.
  - **B) DESIGN.md-first path** (default, no preset): the recommended **token-first install via `registry.json`** (see the dedicated section in this file). Three steps: scaffold framework → emit `registry.json` from DESIGN.md tokens (use `scripts/build_registry.py`) → run `pnpm dlx shadcn@latest init ./registry.json --yes` followed by `pnpm dlx shadcn@latest add --all --yes`. **`add --all` stays** — every primitive lands in `components/ui/*` and gets customized in the next step per the DESIGN.md `components` block (`cva` edits).
  - ⚠️ **Top up `add --all`.** It installs what the shadcn search index lists, and shadcn has shipped components that are **installable by name but absent from the index**. The agent-UI work later assumes `trace` and `code-block` exist (`code-block` pulls `use-highlighted-code` as a registry dependency), so run the line below too; it is a no-op when they are already there:

    ```bash
    pnpm dlx shadcn@latest add trace code-block --yes
    ```

    They only resolve under a **new style namespace** (`base-*`, `radix-*`, `aria-*`); on `new-york`/`new-york-v4` the registry answers 404 and the command cannot work — see `references/shadcn-styles.md`. When a future release adds more unindexed items, this list grows: the check is `curl -s -o /dev/null -w '%{http_code}' https://ui.shadcn.com/r/styles/<style>/<name>.json` against the project's own style.
  - **Pass the create parameters from `meta.json#stack`** (shadcn CLI v4): `--base ${stack.ui_base ?? "base"}` (Base UI / Radix / React Aria primitives), `--base-color ${stack.base_color ?? "neutral"}`, `${stack.css_variables === false ? "--no-css-variables" : "--css-variables"}`, and `--rtl` when `stack.rtl`. The DESIGN.md tokens (via `registry.json`) override base color / theme / fonts, so those flags are only the starting scaffold. **`--base` is NOT overridden by DESIGN.md** — it picks the primitive engine, so honor `stack.ui_base` exactly. If `stack.ui_base` is unset, ask before scaffolding (don't silently pick a base on a fresh project).
  - Every shadcn block/component exists in both Radix and Base UI variants; once `--base` is set, `shadcn add` pulls the matching variant automatically.

### Single-mode opt-out

- shadcn → write tokens under `:root` only. **Delete the `.dark` block** the `init` command wrote, and remove the `prefers-color-scheme` media query if any. Don't write a `<ThemeProvider>` toggle.
