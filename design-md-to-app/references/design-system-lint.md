# Design-system lint — `@shadcn/lint`

> Sources: [shadcn-ui/lint](https://github.com/shadcn-ui/lint) README, `SETUP.md`, `docs/adoption.md`,
> `docs/how-it-works.md`, `docs/rules/no-raw-colors.md` · written on npm `@shadcn/lint@0.1.0` (2026-09-14); the script
> installs **0.2.5** since 2026-12-30 and upgrades an older one: 0.1.0 took a project's own `text-<name>` type scale for undeclared colours · peer `eslint >=9.30.0` · `node >=20.19` · Tailwind v4 · **shadcn/ui not
> required**, so it applies to `stack.ui` = `shadcn`, `base-ui` and `coss` alike. Written **2026-09-14**.
> Everything marked *verified* below was run, not read.

## It is automated — use the script

```bash
python3 design-md-to-app/scripts/setup_design_lint.py <project-root>          # install, wire, cap, record
python3 design-md-to-app/scripts/setup_design_lint.py <project-root> --check  # verify only
python3 design-md-to-app/scripts/setup_design_lint.py <project-root> --to-oxlint  # TypeScript 7: move ESLint to Oxlint first
```

`design-md-to-app` runs it at Step 4.10; `monorepo-bootstrap` runs it at Step 8, after the workspace
is installed. `dev-flow/scripts/update_meta.py set-phase scaffolded` runs `--check` and **refuses the
phase** until it passes or `stack.design_lint = "none"` is recorded with
`stack_config.design_lint_reason`; `show_state.py` flags projects that are already past it. The rest
of this file is the evidence each rule in the script was written from.

**Since 2026-10-12 the same script also writes golden rule 3's second half** — `design/no-handmade-ui`
(always `error`) and `design/no-card-in-card` (§Hand-made UI below) — and then calls
`setup_primitives_guard.py`, which installs the **write-time guard** (Claude Code hooks that refuse a write
adding hand-made UI). `--check` fails when the rule or the guard is missing, and `set-phase` refuses
`scaffolded` **and every later phase** without them. On a project already started, the same command is the
retrofit: it does not replace a preset the project has edited, it injects the two rules into it.

What the script was run against before it was committed, from scratch each time:

| Project | Topology | Result |
|---|---|---|
| gym-saas at the commit before its lint was added | shadcn monorepo, `only-warn` | caps 0 / 0, lint green, identical to the hand-made commit; second run changes nothing |
| a copy of notarius-crm | single app, no `only-warn`, already built | 113 findings, cap 114, 2 pre-existing errors reported and not blocked on |
| the same copy set to `design_extracted` | fresh single app | **refused** — 113 findings listed, nothing recorded, `--check` still failing |
| a web+mobile fixture (notarius as `apps/web`) | `apps/web` as a single app inside a workspace | installed with `--filter`, same numbers as the copy |
| desko | web app with no ESLint at all | `--check` names the cause: `next lint`, which Next 16 removed |

Running it on the single app turned up two things the hand-wired projects had not: shadcn's
`sidebar.tsx` fails `react-hooks/purity` (`Math.random` during render) under `eslint-config-next`,
and the first version installed and wired the plugin **before** discovering pre-existing errors, then
exited — leaving a project wired but uncapped and unrecorded. Pre-existing errors on an existing app
are now reported and the run continues; only a fresh scaffold is refused, and only after reporting.

`design-md-to-app/scripts/test_templates.py` puts every template where the scaffold copies it and runs this lint on them, on ESLint
and on Oxlint: 0 findings, or the test fails. `test_setup_design_lint.py` (no network; the rule tests run the linters from a
local project's `node_modules`, `DESIGN_LINT_NODE_PROJECT` and `DESIGN_LINT_OXLINT_PROJECT`, and skip without one; CI installs it) covers the
decisions: topology detection, where the spread lands and that it lands once, that the cap is
replaced not appended, that the policy never allows `shadow-*` or turns raw colours off in the
component directory, and that `set-phase` refuses an unwired app — including a jump straight past
`scaffolded` — while letting a reasoned opt-out, other stacks and later transitions through.

## Why it exists in this skill

This skill writes the theme — colours, the type scale, radii — from DESIGN.md, then hands the app to
agents that write classes against it. Nothing used to check that they did. A real project produced by
this pipeline ended up with **zero `--text-*` tokens and 531 `text-[…]` literals**, found only by
running this linter against it for ten minutes. A grep catches that once; a linter catches it the
moment an agent writes the class.

What makes it fit an agent loop is the error, not the check. TypeScript says what is forbidden;
this says what to do and where:

```text
"rounded-full" is not allowed on <Button>: <Button> owns its shape.
Use a variant: default, outline, secondary, ghost, destructive, link.
Add a new variant in packages/ui/src/components/button.tsx only if the design explicitly
calls for a treatment none of these provides.
```

Its value is **while an agent writes**. Run once against a finished hand-tuned app it reports mostly
policy disagreement — see §Retrofitting for what that looks like and how to adopt anyway.

## Install

One dev dependency, in **the package that owns the lint configuration**:

| Topology | Where it is installed | Where the plugin is registered |
|---|---|---|
| single Next app | the app | `eslint.config.mjs` |
| monorepo (`monorepo-bootstrap`) | `packages/eslint-config` | the preset the web app extends (`next-js`) |

```bash
pnpm add -D @shadcn/lint          # in the owning package; pnpm is strict, so not at the root
```

**Keep the framework's parser setup and add to it** — do not replace the config. Next already
configures ESLint; extend it:

```js
// eslint.config.mjs — what create-next-app@16 generates, plus the plugin.
// In a monorepo the same blocks go into the preset the web app extends.
import { defineConfig, globalIgnores } from "eslint/config"
import nextVitals from "eslint-config-next/core-web-vitals"
import nextTs from "eslint-config-next/typescript"
import { plugin as shadcn } from "@shadcn/lint"

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["**/*.{ts,tsx}"],
    plugins: { shadcn },
    rules: {
      "shadcn/no-restyle": ["error", { allow: ["layout"] }],
      "shadcn/no-raw-colors": ["error", { allow: [/* declared shadow tokens, see below */] }],
      "shadcn/no-arbitrary-values": ["error", { allow: ["layout"] }],
      "shadcn/no-inline-styles": "error",
      "shadcn/require-static-classes": "error",
      "shadcn/no-unknown-classes": "warn",
    },
  },
  // components style themselves — the adoption guide's own override
  {
    files: ["components/ui/**"],                 // monorepo: "src/components/**" in packages/ui
    rules: {
      "shadcn/no-restyle": "off",
      "shadcn/no-arbitrary-values": "off",
      "shadcn/require-static-classes": "off",
      // the registry's own variant strings trip it — see §Severity
      "shadcn/no-unknown-classes": "off",
    },
  },
  // shadcn's chart injects per-series CSS variables at runtime
  // (code-block.tsx and lib/highlighter.tsx too, for the first line number and the token colours)
  { files: ["components/ui/chart.tsx", "components/ui/code-block.tsx", "**/lib/highlighter.tsx"], rules: { "shadcn/no-inline-styles": "off" } },
  // the type specimen renders literal values on purpose (see references/showcase-page.md)
  {
    files: ["app/**/showcase/**"],
    rules: { "shadcn/no-inline-styles": "off", "shadcn/no-arbitrary-values": "off" },
  },
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts"]),
])
```

The Next half is the file `create-next-app@16` writes (`eslint-config-next/core-web-vitals` +
`eslint-config-next/typescript` inside `defineConfig`) — keep it, add to it. In a monorepo that
already has a shared preset, spread that preset instead: in annotix the working form was
`...nextJsConfig` from `@annotix/eslint-config/next-js`, and importing `@typescript-eslint/parser`
directly from `apps/web` failed because pnpm does not hoist it there.

### Monorepo: a separate preset, spread only where UI is rendered

What worked on annotix (committed `e4008bc`): a `packages/eslint-config/design-system.js` exporting the
plugin block and the overrides, added to the package's `exports`, and spread **only** into
`apps/web/eslint.config.js` and `packages/ui/eslint.config.js` —
`export default [...nextJsConfig, ...designSystemConfig]`. `packages/api` and `packages/shared` are
never asked about Tailwind classes they do not write. Overrides can live in the shared file because
each glob matches only in the package where it exists: `src/components/**` in `packages/ui`,
`app/**/showcase/**` in `apps/web`.

The shadow allow-list is read **from the theme when the config loads**, not typed into it:

```js
function declaredShadows() {
  try {
    const css = readFileSync(new URL("../ui/src/styles/globals.css", import.meta.url), "utf8")
    const theme = css.match(/@theme[^{]*\{([\s\S]*?)\n\}/)?.[1] ?? ""
    return [...theme.matchAll(/--shadow-([a-z0-9-]+)\s*:/g)].map((m) => `shadow-${m[1]}`)
  } catch {
    return []
  }
}
// "shadcn/no-raw-colors": ["warn", { allow: declaredShadows() }]
```

Adding a shadow to the theme then never produces a lint finding nobody understands. Reported
`shadow-float` count on annotix after the change: 0.

### Oxlint: the same rules where ESLint cannot parse the project

`@shadcn/lint` is not tied to ESLint: its README says *"Available for both ESLint and Oxlint"*, and its
`package.json` (0.2.5) declares `eslint` and `@typescript-eslint/parser` as **optional** peers. On Oxlint
1.80 or later it loads as a JS plugin (`"jsPlugins": ["@shadcn/lint"]` in `.oxlintrc.json`), and so do the
design rules of this file, from a module the script writes.

**Why this topology exists — TypeScript 7.** TypeScript 7 (the native port) ships no JavaScript compiler
API: `require("typescript").createSourceFile` is `undefined` (verified on 7.0.2, 2026-11-28).
`@typescript-eslint/parser` 8.74 declares `typescript >=4.8.4 <6.1.0` and calls that API, so ESLint cannot
read a `.ts`/`.tsx` file there, and neither can the write-time guard's `eslint.guard.mjs`. Its
`typescript-estree` already lists an optional `@typescript/native` peer, for TypeScript 7.1 dev and beta
builds only — until that lands, a TypeScript 7 project lints its design system on Oxlint, which parses
TypeScript itself.

**A new app on TypeScript 7** (measured 2026-12-30: `create-next-app` 16.5.3, then `typescript` 7.1.2). `create-next-app` installs TypeScript 5
and ESLint, which work together. After the upgrade `pnpm lint` stops with *"typescript-eslint does not support TS 7.0"*, and so does
`@oxlint/migrate`, which has to load the ESLint config. The script and its `--check` say it before they write anything, from the peer range of
the `typescript-eslint` installed, so the refusal ends by itself the day it reads TypeScript 7. The way out is `--to-oxlint`:

- it installs Oxlint, removes `eslint` and `eslint-config-next`, and writes `.oxlintrc.json` from `assets/lint/oxlintrc.next.json`: the rules and
  severities of `eslint-config-next` (`core-web-vitals` and `typescript`), as `@oxlint/migrate` 1.100.0 translates them from create-next-app's config;
- it removes `eslint.config.mjs` only when it is create-next-app's own. With rules of the project in it, it stops: with TypeScript 6 installed,
  `npx @oxlint/migrate eslint.config.mjs` carries them over;
- only for a single app at the root. A monorepo keeps TypeScript 6.

**An override the project already has** on the same files, such as its own `components/ui/**`, is completed with our rules, not skipped: a severity
the project chose stays. Skipped whole, it left the design rules on inside the primitives (684 findings instead of 94 on a real project).

What the script does when the root has `.oxlintrc.json` and `oxlint` in `package.json`, and no
`eslint.config.*` (ESLint keeps the lint wherever it is configured):

| Piece | Where |
|---|---|
| the design rules (R90, R38) as an Oxlint plugin named `design` | `oxlint.design-system.mjs` at the root |
| `@shadcn/lint` and that module | `jsPlugins` in `.oxlintrc.json` |
| severities, the component-directory override, chart, showcase, tests and stories | `rules` and `overrides` in `.oxlintrc.json` — the project's own rules, plugins and severities are kept; only `design/no-handmade-ui` is forced to `error` |
| the components | `components.json` when there is one; otherwise `settings.shadcn.ui` from the tsconfig `@/*` path (`@/components/ui`) |
| the theme | `components.json`'s stylesheet, or the one that imports Tailwind — what `@shadcn/lint` itself looks for |
| declared shadows | listed by exact name in `shadcn/no-raw-colors` (JSON cannot read the theme at load time; re-run after adding one) |
| the gate — no cap | copied from `assets/lint/lint-changed.mjs` and `assets/lint/lint-debt.mjs` into the project's `scripts/`; `lint` runs `lint-changed.mjs oxlint`, one Oxlint pass that fails on an error anywhere and on a warning in any file the branch changes; `lint:debt` (`lint-debt.mjs`) counts the warnings left elsewhere, a number that only goes down. A `--max-warnings` left by an earlier run is removed, and `--check` refuses one. |
| the write-time guard | the same hooks; the unit says `"engine": "oxlint"` and `oxlint.guard.mjs` lints the proposed text from a copy under `node_modules/.cache/primitives-guard/` (Oxlint reads no stdin, and `@shadcn/lint` finds the theme only from inside the project). The unit carries **every `shadcn/*` rule `.oxlintrc.json` turns on**, at `error`: a write may add no restyle, off-scale value, unknown class or raw colour either. Only additions count, per file by rule and message, so editing a file that still has old findings is never blocked. |

**An exception on Oxlint** is an override in `.oxlintrc.json` that turns a design rule off for its files,
with the reason in the commit and in the PR; the guard reads the same overrides. The `designExceptions`
block of the module is ESLint's shape and Oxlint does not read it.

Measured on the ui-agent kit (TypeScript 7.0.2, Oxlint 1.94, 2026-11-28): all six `@shadcn/lint` rules
and both design rules run; 5,309 warnings and 286 `design/no-handmade-ui` findings in 159 files, against 719
warnings before. `no-unknown-classes` found real defects on the way — `text-xs` 70 times in a theme that
resets `--text-*`, and layout classes with no CSS anywhere — once the kit's style-less hook classes were
allowed with `"allow": ["c-*"]`.

**Why no cap (the kit's owner, 2026-11-29).** A cap of 5,389 warnings reads as *5,389 is normal*. It is not: they
are restyles that undo a component (`p-0 [background:none] shadow-none` on a carousel item), classes that draw
nothing (`bg-muted` where the theme declares no `muted`, `text-xs` in a theme that resets the scale) and React
mistakes. The changed-files gate keeps the rest of the work moving while every file touched comes out clean, the
guard stops new ones at write time, and the debt is worked off by component until it is zero. ESLint projects get the same gate:
`node scripts/lint-changed.mjs eslint --zero design/no-handmade-ui` — with `eslint-plugin-only-warn` every rule is a warning, so
the hand-made UI rule is kept at zero across the tree by name.

**Not verified:** how stable Oxlint's JS plugin API is across minor versions — re-run
`setup_design_lint.py --check` after upgrading Oxlint. A monorepo on Oxlint is not detected yet: one root
`.oxlintrc.json` covering `apps/*` and `packages/ui` would work, but no project has been measured.

### ⚠️ `eslint-plugin-only-warn` makes every rule a warning

The shadcn monorepo template's `packages/eslint-config/base.js` loads `eslint-plugin-only-warn`.
annotix and gym-saas have it; eve-hospitality and bidmaster, scaffolded differently, do not. With it,
**`"error"` reports as a warning and `pnpm lint` never fails** — on annotix, before this plugin,
`0 errors` on a repo with 40 findings. A rule at `error` in that repo is a suggestion.

So the gate is the warning count, per UI package:

| Project | `lint` script |
|---|---|
| new scaffold with `only-warn` | `eslint --max-warnings 0` — this *is* "error from day one" there |
| retrofit | `eslint --max-warnings <today's measured total>`, lowered as findings are fixed, never raised |

*Verified* on annotix: caps at 1114 (`apps/web`) and 9 (`packages/ui`), one `bg-pink-500` added to a
page → `ESLint found too many warnings`, lint fails; file restored → passes. A cap of 0 also means the
pre-existing warnings count — on a fresh scaffold that is the carousel's
`react-hooks/set-state-in-effect`, which is why it has to be decided before the cap goes in.

*Verified* on gym-saas as a fresh scaffold: `--max-warnings 0` in both packages, green; a
`bg-pink-500` in app code fails it, and so does one inserted into `badge.tsx`'s `cva(...)` string —
the component-directory override switches off restyle and arbitrary values, not `no-raw-colors`.
Break-test a primitive through its `cva` string: primitives have no `className="…"` to insert into,
and a test that silently edits nothing reports "not caught" about a file it never changed.

Do not remove `only-warn` to "restore" errors without looking: it would turn every other rule in
the repo into a hard failure at once.

**Discovery needs no settings** when `components.json` exists: the linter reads its `tailwind.css`
for the theme (following `@import`s), its aliases for the component directory, and workspace package
`exports` for shared components. On annotix it resolved `@annotix/ui/components/button` to
`packages/ui/src/components/button.tsx` from `apps/web` with no configuration.

## Severity on a new scaffold: `error` from day one

The adoption guide's `warn` → `error` ladder is for codebases with a backlog. A scaffold has none, and
a guardrail is worth most before the first violation exists, so every core rule starts at `error`.
`no-unknown-classes` starts at `warn`: classes supplied by another stylesheet may need an `allow`.

*Verified* by running the config block above **verbatim** — extracted from this file, not retyped —
over a fixture holding the **61 shadcn primitives** of a real `base-nova` scaffold, its theme, a
showcase page and a page written to violate:

| | Result |
|---|---|
| `rounded-full` on `<Button>`, `bg-pink-500`, `text-[17px]` | **error** each, with the fix named — `text-[17px]` suggests `text-base (16px), text-lg (18px)` from the *redefined* scale |
| `shadow-float` (declared in `@theme`, allow-list derived from it) · `mt-4 w-full` (`layout`) | pass |
| showcase specimen, `chart.tsx`, the component directory | pass — every override holds |
| shadcn/lint on the 61 primitives | **0 errors**, 7 `no-unknown-classes` warnings |

The two rules that stay on inside the component directory fire twice on stock primitives, both in
`chart.tsx` (a `<style>` element for per-series CSS variables, an inline `backgroundColor` on the
tooltip indicator) — hence its override. The 7 warnings are `cn-input-otp`, a registry marker class,
and six variant strings in `navigation-menu.tsx` such as `xs:w-(--popup-width)` and
`data-[ending-style]:easing-[ease]` that the linter says generate no CSS. They may be dead classes
upstream; that was not confirmed by rendering. On gym-saas a further one appeared, `toaster` in
`sonner.tsx`. At `warn` they would not fail a normal lint — but under `eslint-plugin-only-warn` with
`--max-warnings 0` (§ below) **every warning fails it**, so a clean scaffold would not pass. That is why
`no-unknown-classes` is off inside the vendored component directory in the block above: those strings
are the registry's, not the agent's to fix. It stays on for app code, where a misspelled class is
exactly what it should catch.

⚠️ **Errors that are not shadcn/lint's.** `components/ui/carousel.tsx` fails
`eslint-config-next`'s `react-hooks/set-state-in-effect` (a synchronous `setState` inside an effect).
A scaffold that runs `shadcn add --all` therefore does not pass `pnpm lint` on Next 16 *before* this
plugin is added. With `AGENTS.md` telling agents to fix every error, the first agent to run lint will
rewrite a vendored primitive. Decide it once at scaffold time — override the rule for that file with a
comment, or drop the carousel if the product does not need it — rather than leaving it to the agent.
The same rule fails `hooks/use-mobile.ts`, which `shadcn add sidebar` drops into the **app**, not the
UI package (found on gym-saas). What was applied there, per package config and commented:

```js
{
  files: ["src/components/carousel.tsx"],        // packages/ui — "hooks/use-mobile.ts" in apps/web
  rules: { "react-hooks/set-state-in-effect": "off" },
},
```

An override rather than a rewrite: re-adding the component from the registry must not silently bring
back a failure an agent would then "fix" by editing vendored code.

## A flood of "unknown class" warnings means the theme did not build

`no-unknown-classes` asks the project's own Tailwind whether a class generates CSS, so it needs the
theme to build — every `@import` resolved. When one does not (`tw-animate-css` or `shadcn/tailwind.css`
not installed yet), the linter says so in **one line** and falls back to its bundled grammar:

```text
[@shadcn/lint] The Tailwind theme at app/globals.css could not be built
(@import "tw-animate-css" could not be resolved …); no-unknown-classes is using the grammar
bundled with @shadcn/lint there until it can.
```

On the fixture above that turned 7 warnings into **129** — every `data-open:fade-in-0` and
`zoom-in-95` in the primitives. Read the first line of the output before any of the rest, and run
lint after `pnpm install`, never before it.

## "This project's cn is 0.2.4"

On a project that uses the `cn` package (shadcn's newer `lib/utils`), the linter checks its version:

```text
[@shadcn/lint] This project's cn is 0.2.4. The linter's grammar needs cn 0.2.6 or later, so it used
its bundled cn 0.2.6 instead. Update cn to lint with the grammar your app merges with.
```

Not an error and not a false result — it lints with its own copy. Upgrade `cn` in the UI package so
the grammar the lint checks against is the one the app actually merges classes with.

## The shadow-token trap — verified, with the fix

`no-raw-colors` reads `--color-*` declarations in `@theme`. A **custom shadow token declared the
standard Tailwind v4 way** —

```css
@theme inline { --shadow-float: 0 4px 16px rgb(15 17 21 / 0.08); }
```

— generates a real `shadow-float` utility, and the linter reports it anyway:

```text
"shadow-float" is not a declared theme color. Use one of: primary.
```

`shadow-*` also accepts colours, and a name it cannot find among `--color-*` is read as an undeclared
colour. Built-in shadows (`shadow-lg`) are not affected. Reproduced on a minimal fixture, not only on
annotix.

**Allow each declared shadow by exact name, never by wildcard:**

| Policy | `shadow-float` | `shadow-pink-500` (a raw colour) |
|---|---|---|
| `allow: ["shadow-float"]` | passes ✅ | **reported** ✅ |
| `allow: ["shadow-*"]` | passes | **passes** ❌ — the wildcard opens the hole the rule exists to close |

Generate the list from the theme rather than typing it — every `--shadow-<name>` inside `@theme`
becomes `"shadow-<name>"` in the `allow` array — so adding a shadow to DESIGN.md never produces a
lint error nobody understands, and a raw colour on a shadow is still caught.

## Golden rule 3 — the import bans

`@shadcn/lint` checks how primitives are *styled*; nothing in it checks whether they are *used*. The
preset adds ESLint's own `no-restricted-imports` for golden rule 3 (`references/contracts.md`), on every
`.ts`/`.tsx` file **except the component directory**, where the primitives legitimately import their bases:

- **Undeclared component libraries** — `@mui/*`, `@chakra-ui/*`, `antd`, `@mantine/*`,
  `@headlessui/react`, `@heroui/*`, `@nextui-org/*`, `react-bootstrap`, `primereact`, `flowbite-react`,
  `@ark-ui/*`, `@fluentui/*`, `@blueprintjs/*`, `semantic-ui-react`, `@radix-ui/themes`. A second design
  system in a shadcn project is the violation itself.
- **The primitives' headless bases** — `radix-ui`, `@radix-ui/react-*`, `@base-ui/react`,
  `@base-ui-components/react`, `react-aria-components`, `vaul`, `cmdk`, `input-otp`. App code that imports
  `Dialog` from `radix-ui` instead of `components/ui/dialog` forks the primitive's behaviour. Skipped for
  `stack.ui = "base-ui"`, where the headless primitives are the library.

⚠️ **Slash-free names are written anchored — `/input-otp`, not `input-otp`.** The patterns are
gitignore-style, so a name without a slash matches that path segment *at any depth*: a bare `input-otp`
also banned the project's own `@/components/ui/input-otp` (shadcn ships `components/ui/input-otp.tsx`)
with the golden-rule message, and a bare `vaul` would ban any `…/vaul/…` path. The leading slash anchors
the name to the import root: the package and its subpaths (`input-otp/dist/…`) stay banned, local paths
that merely contain the name do not. `setup_design_lint.py` anchors every slash-free entry itself;
scoped names and `radix-ui/*` already contain a slash and are anchored by the gitignore rules. Measured
with eslint 10.11 on FITROOM, 2026-09-22. A preset generated before that date needs a re-run.

Not banned, on purpose: `sonner` (`toast` is called from app code in shadcn's own docs), `recharts`
(charts compose it with `ChartContainer`), `react-day-picker` (its `DateRange` type is used by callers).

Every package name was checked on npm on 2026-09-15, and the patterns were measured at **zero hits**
outside the component directory across nine projects before the rule was turned on. On gym-saas a probe
file importing `radix-ui`, `@base-ui/react/popover` and `@mui/material/Button` produced three findings
with the golden-rule message; `sonner` produced none, and the 60+ primitives in `packages/ui` stayed clean.

**A configured `cn`: the package import is banned too, primitives included.** When `lib/utils.ts`
(or `src/lib/utils.ts`) builds its `cn` with `createCn` (`cn/config`) or `extendTailwindMerge`, the
preset adds `paths: [{ name: "cn", importNames: ["cn"] }]` to the same rule, on every file except that
utils file, **and a second block on the component directory**. Since September 2026 `shadcn add`
writes `import { cn } from "cn"` into the primitives, and there the stock instance would bypass the
project's merge config: the same class-dropping bug the config exists to prevent. `cn/config` and
`{ clsx } from "cn"` stay allowed. With a stock `lib/utils.ts` nothing is added, because the package's
`cn` is the same function. Checked on ESLint 9.39.4: `import { cn } from "cn"` is reported;
`cn/config`, `@/lib/utils` and `{ clsx } from "cn"` are not. Why: `shadcn-mapping.md` §cn.

The rule is core ESLint, so a project's own `no-restricted-imports` later in its config **replaces** this
one (flat config does not merge rule options). If the project needs its own list, extend the preset's
patterns there instead of redefining the rule.

## Hand-made UI — `design/no-handmade-ui` (R90) and `design/no-card-in-card` (R38)

The import bans above see a second library or a headless base; **a raw element with Tailwind classes imports
nothing**, so they cannot see it, and neither can `@shadcn/lint`, which checks how a primitive is styled, not
whether one was used. smart-travel, 2026-10-12: three days of agents building behind a green lint, then an
audit found **238 hand-made elements** where a primitive existed — 84 div-cards, 62 `<button>`, 34 `<label>`,
22 alert boxes, 14 `<a>`, 11 span-badges, plus hand-written tab/radio roles, `<hr>`, `<img>`, `<details>`.
Worse, `shadcn/no-restyle` pushed agents toward it: restyling a primitive is reported, writing the element by
hand was not, so whenever a board did not match a variant the element got written by hand (a code comment
said «the Button's ghost turns light grey on hover, wrong here»; an agent's report said the badge was a span
«because Badge has no variant», and the orchestrator read it and did nothing). The lint was green
throughout and was taken for conformity.

The preset now defines a local plugin, `designPlugin`, between `// BEGIN:design-rules` and
`// END:design-rules`, and applies it to every `.tsx`/`.jsx` except the component directory, tests, stories,
`emails/` and the DESIGN.md specimen (`app/**/showcase/**`, whose helpers are vendored from shadcn's skill):

| Reported | Message names |
|---|---|
| a raw `<button>`, `<label>`, `<input>`, `<select>`, `<textarea>`, `<hr>`, `<details>`, `<summary>`, `<dialog>`, `<progress>`, `<meter>`, `<table>`, `<img>`, `<a>` | the primitive(s) for it, from the library's mapping (`library_primitives()` in the script: shadcn on base/radix/aria, coss, standalone Base UI) and the import path from `components.json` |
| a hand-written role: `tab`, `tablist`, `tabpanel`, `radio`, `radiogroup`, `checkbox`, `switch`, `menu`, `menuitem`, `listbox`, `option`, `dialog`, `tooltip`, `progressbar`, `separator` | Tabs, RadioGroup/ToggleGroup, DropdownMenu (coss: Menu)… |
| classes that redraw a **card**: `rounded-lg…3xl` with `border`/`border-N`/`ring-1` (prefixes stripped: `md:rounded-xl md:border` counts) | Card / Item / Empty (coss: CardPanel, Frame) |
| a **badge**: a `<span>` with `rounded`/`-sm`/`-md`/`-full`, `px-*`, `text-xs`/`text-2xs`, `bg-*` | Badge with a variant from `badge.tsx` |
| an **alert**: a tone background — `bg-{destructive,danger,error,warning,success,info}` as `-soft`/`-subtle`/`-muted` or `/N` — with padding or `role="status"`/`"alert"` | Alert, or the field's error |
| a **separator**: `h-px`/`w-px` with a `bg-*` | Separator |
| R38: a box inside a box written in the same component (choice tiles and portalled overlays excepted) | rows with dividers, a titled section, or a soft background |

**Allowed** (never reported): an element passed as a primitive's `render` or any other prop, or the child of
an `asChild` primitive (Radix base); an `<a>` whose className calls `*Variants(…)` (`buttonVariants` for a
download, `tel:`, `mailto:`); `<input type="file">` and `<input type="hidden">`; a `<table className="sr-only">`; a plain `<table>` inside `Typeset`/`Prose` or a `prose`/`typeset` class;
a file importing `next/og`, `@vercel/og`, `satori`, `@react-email/*`, `@react-pdf/*`, `@formepdf/*`,
`react-native`, `@react-three/fiber` (no DOM to compose primitives into); and a file listed in the
**recorded exceptions** block —

```js
// BEGIN:recorded-exceptions
export const designExceptions = [
  { files: ["components/map/map-marks.tsx"], rules: { "design/no-handmade-ui": "off" } }, // drawn inside MapLibre's markers
]
// END:recorded-exceptions
```

— kept verbatim when the script re-runs and read by the write-time guard too. A Satori file that builds its
JSX without importing `next/og` itself (smart-travel's `lib/pwa/generated.tsx`) goes there. **A missing
variant is never an exception**: the variant is added — first in DESIGN.md, then in the primitive's `cva` —
and no `eslint-disable` is written. A finding that keeps coming back for the same pattern is a variant DESIGN.md
is missing — add it there.

**The fix is a primitive that renders the design, not the primitive as it ships** (golden rule 3, «the
primitive renders the design»). When the board or the screen being converted differs from the primitive — a
radius, a ring against a border, a selected background, a weight, a padding — tune the primitive's `cva`
variants and the DESIGN.md tokens it reads until it matches, and prove it with a before/after screenshot and a
pixel diff (`primitives-first.md` §Converting existing screens). `shadcn/no-restyle` stays on: classes at the
call site that rebuild the look are the wrong place for the fix, the variant is the right one. smart-travel,
2026-10-12: the 238 findings were first converted to primitives used as they ship, the screens drifted from
the approved boards, and the user rejected them.

**Severity.** `no-handmade-ui` is `error` on every project, fresh or retrofitted: on an existing app the lint
goes red until each finding is a primitive, which is the retrofit's work list (the script prints it), never a
cap — and each converted screen passes the pixel-parity check before the next one starts. `no-card-in-card` follows the preset's severity (`error` on a scaffold, `warn` on a retrofit) and is on
unless DESIGN.md says cards may nest (a line matching «cards may nest», «nested cards are allowed» or
`design-lint: allow card-in-card`): boxes inside boxes are the most common way a generated screen reads as
generated, so the default is on and a design that wants nesting says so in one line.

**Measured** on smart-travel at the audit commit (`1212961`, read-only, rules extracted from the generated
preset and run with the project's ESLint 9.39 and TypeScript parser): **235 of the 238** findings of the
project's own rule, no finding the project's rule did not have. The three not reported are deliberate: two
`size-16` icon medallions on `bg-success-soft` and a swipe action's uncovered strip — tinted, but not alerts
(no padding, no status role). Outside `app/` and `components/` the generated globs found one more: an `<img>`
in a Satori file under `lib/` (a recorded exception there).

**Retrofit and edited presets.** A generated preset carries `// fingerprint: <hash>`. A re-run replaces the
file only while the fingerprint still matches (the recorded-exceptions block aside); a preset the project has
edited — or one written before the fingerprint — is kept, and the two rules are **injected** before
`export const designSystemConfig = [` and as its first block. smart-travel's preset carries i18n and
brand-logo blocks a rewrite would drop. `--check` fails on a preset without `design/no-handmade-ui` at `error`
or without `export const designPlugin`.

### The write-time guard — `setup_primitives_guard.py`

A lint run after the fact is the second line; the first is refusing the write. The script copies
`assets/guard/primitives-guard.mjs` and `assets/guard/eslint.guard.mjs` to `scripts/guard/`, writes
`scripts/guard/guard.json` (one unit per UI package: its dir, the preset, the primitives directory, ignores,
rules — `apps/web` and `packages/ui` in a shadcn monorepo), merges three hooks into `.claude/settings.json`
without removing anything (PreToolUse `Write|Edit|MultiEdit` → `pre`; `Stop` and `SubagentStop` → `stop`),
adds the «UI: only the primitives» section to `AGENTS.md` (and to `CLAUDE.md` when it does not import
`@AGENTS.md`), and records `stack.primitives_guard = "installed"`.

- `pre` lints the file **as it would be after the write** and exits 2 — the write is refused and the message
  reaches the agent — when it **adds** a finding; only added findings count, so converting a legacy file is
  never blocked. The message names the primitive and says: tune its variant to the design (DESIGN.md first);
  no primitive can render it → stop and ask the user.
- `stop` runs the same comparison on every `.tsx`/`.jsx` changed since `HEAD` (and untracked), catching what
  was written through the shell; it does not loop (`stop_hook_active`).
- `eslint.guard.mjs` loads only the two rules from the preset, so a check takes about a second. ESLint and
  `@typescript-eslint/parser` are resolved from the app, the preset's package and the root, directly or
  through `eslint-config-next` / `typescript-eslint` (pnpm does not hoist the parser).

First run on smart-travel (commit `6127a7c`, hand-written there); generalised here. Tested in
`test_setup_primitives_guard.py` against a fixture with a real `node_modules`: refused writes, allowed
writes, a legacy file not blocked, the Stop check through git.

## Agents

Put the lint command in `package.json` and this line in the project's `AGENTS.md`:

```md
After making changes, run `pnpm lint` and fix all errors.
```

The upstream evals claim nearly every task reaches zero violations after one correction round, at
10–48% lower cost than rules alone. Those are **their numbers on their fixtures**; the mechanism is
the part worth relying on — an error that names the fix is one round, an error that only forbids is
several.

## Exceptions

An intentional exception lives next to the code, with a reason:

```tsx
// eslint-disable-next-line shadcn/no-raw-colors -- partner brand colour, approved by design
<span className="bg-amber-400">Sponsor</span>
```

`rg "eslint-disable.*shadcn/"` lists them. A class that keeps needing an exception is a token or a
variant DESIGN.md is missing — fix it there, not in the disable comment.

## Retrofitting an existing project

Do not switch everything to `error` on a codebase that grew without it. Measured on annotix before
its type scale was moved into the theme:

```text
1749 findings across 133 files
  no-arbitrary-values 850 · no-restyle 733 · no-inline-styles 125 · require-static-classes 22 · no-raw-colors 19
```

Most of that was deliberate choices, not defects — and the smallest rule's 19 were ten shadow-token
reports (§ above) and nine literal colours in a theme *picker*, where the palette is the content.
Yet inside the 850 sat the real finding: 531 `text-[…]` literals meaning a missing type scale.

What that looked like on annotix once installed, after its type scale moved into the theme:
`no-arbitrary-values` **850 → 193**, `no-raw-colors` 19 → 10 (the shadow reports gone), 1074 findings
in `apps/web`, 7 in `packages/ui`.

So: rules at `warn`, `eslint . --max-warnings <measured count>` in CI so the number can only go
down, fix repeated patterns first (a missing token beats 500 one-line edits), and promote each rule to
`error` as it reaches zero. dev-flow proposes this in the `deployed` maintenance loop, never as a
blocking gate.

## Record it

`meta.json#stack.design_lint = "shadcn-lint"` once installed and registered. `null` means the project
opted out, which is a decision to record, not an omission.

## What `setup_design_lint.py` does, step by step (Step 4.10 of `SKILL.md`)

It detects the topology (single app at the root; a web+mobile app in `apps/*`; the shadcn monorepo
with `packages/eslint-config` + `packages/ui`), installs `@shadcn/lint` in the package that owns the
lint config, writes the preset, spreads it into the existing config without replacing it, sets the
lint cap, appends a block to `AGENTS.md`, and records `stack.design_lint = "shadcn-lint"`. Re-running
changes nothing. **On Oxlint** (`.oxlintrc.json` + `oxlint` ≥ 1.80 at the root, no `eslint.config.*`) — the
way for a project on TypeScript 7, which `@typescript-eslint/parser` cannot read — the same rules load as
Oxlint JS plugins, `components.json` is optional and the cap goes on the `oxlint` command of a chained
`lint` script (§Oxlint).

**Golden rule 3 is in the preset and at write time.** The preset carries `design/no-handmade-ui` (always
`error`: raw elements, hand-written roles, classes that redraw a card/badge/alert/separator, each message
naming the primitive from the library's mapping) and `design/no-card-in-card` (on unless DESIGN.md lets
cards nest). Then the script calls `scripts/setup_primitives_guard.py`, which installs the **write-time
guard**: `scripts/guard/primitives-guard.mjs` + `eslint.guard.mjs` (copied from `assets/guard/`),
`scripts/guard/guard.json`, five hooks merged into `.claude/settings.json` (PreToolUse on
`Write|Edit|MultiEdit`; PreToolUse + PostToolUse on `Bash`, which check the files a shell command touched
right after it; `Stop`, `SubagentStop`), the «UI: only the primitives» section in `AGENTS.md`, and
`stack.primitives_guard = "installed"`. A write that adds hand-made UI is refused with the primitive to use;
only added findings count, so converting a legacy file is never blocked. `--check` fails if the rule or the
guard is missing. Details and evidence: §Hand-made UI. Every rule it encodes was hit on a real project first
(above): shadows allowed by exact name from `@theme` (never `shadow-*`),
the vendored component directory exempt except for raw colours and inline styles, `chart.tsx`, `code-block.tsx`,
`lib/highlighter.tsx`, `app/global-error.tsx` and the showcase specimen exempt, `carousel.tsx` / `hooks/use-mobile.ts` / `sidebar.tsx` overridden as shadcn
delivers them, and `eslint-plugin-only-warn` answered with a `--max-warnings` cap.
