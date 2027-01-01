---
name: design-md-to-app
description: >-
  Generate or customize a frontend app from a DESIGN.md (Google design.md spec): reads its tokens and
  produces a working React app pre-styled to match. Next.js 16 + App Router only; pre-16 refused. Four UI
  libraries — shadcn/ui, Base UI, MUI, Coss/UI (via `coss-ui`) — and TanStack Form + Zod (default) or
  react-hook-form. Bumps phase to `scaffolded`. Use when the user has a DESIGN.md and wants to scaffold an
  app, set up a theme, or customize shadcn / Base UI / MUI from its tokens: "use this DESIGN.md to start
  an app", "DESIGN.md → app", "scaffold from design.md", "applica il DESIGN.md a shadcn / Base UI / MUI",
  "crea l'app dal DESIGN.md", "init shadcn con questo DESIGN.md". Owns the chat surface too: shadcn
  chat components, `typeset`, and the blocks for what an agent *did* — **`trace`**, **`code-block`**.
  Not for: mobile apps (use rn-bootstrap),
  writing PRDs (use prd-from-idea), or generating pages after the scaffold exists (use
  screenshot-to-page).
---

## Dev-flow contract

This skill participates in the **dev-flow** workflow. When invoked on a project that has a `.workflow/` folder at its root:

- **Input** is `<root>/.workflow/DESIGN.md` (mandatory) and `<root>/.workflow/meta.json#stack` (preferred — if `framework` and `ui` are set, use them; if not, ask the user once and persist).
- **Output** is the codebase scaffold at `<project-root>/`, **alongside** the existing `.workflow/` directory (NOT nested inside it). The framework's standard layout — `package.json`, `app/`, `components/`, `lib/`, etc. — sits at the top so `cd <project-root> && pnpm dev` works the way every developer expects.
- **State** is updated by setting `meta.json#phase = "scaffolded"`, refreshing `updated_at`, and appending an entry to `meta.json#history` describing the run (skill name, inputs, outputs, phase delta).
- **Standalone mode** (no `.workflow/` present) is still supported — fall back to the original "ask the user where to scaffold" behavior. The contract is opt-in.

The canonical contract spec is in `references/contracts.md`. Read it if any of the rules above are unclear.

# DESIGN.md → App

Take a `DESIGN.md` (Google design.md spec — see `references/spec.md`) and produce a working React app where shadcn/ui or MUI components are already themed and ready to compose into the actual product. The user picks the library; this skill turns design tokens into theme code, customizes component variants according to the `components` block, and leaves the user with a runnable scaffold plus a `/showcase` page they can visually verify.

## When this skill applies

Trigger on any of:
- A `DESIGN.md` (or `design.md`) file path or content provided by the user.
- Explicit requests: "fai partire l'app dal DESIGN.md", "scaffold from design.md", "customize shadcn/MUI from this DESIGN.md", "apply these tokens to shadcn/MUI".
- A user describing wanting to start a project where the design system is already specified in `DESIGN.md` form.

If the user has a `DESIGN.md` but only mentions shadcn/MUI without referencing the file, still trigger — they likely want their tokens applied.

## What you produce

A scaffolded (or augmented) **React + TypeScript** project where:

1. The chosen UI library (shadcn/ui or MUI) is installed and configured.
2. **Design tokens** from the YAML frontmatter are wired into the theme:
   - `colors` → CSS variables (shadcn) or `palette` (MUI). **Always two modes**: dark + light, with the source DESIGN.md driving the canonical mode and the other auto-derived (see §Dark + light below).
   - `typography` → typography scale, **inside shadcn's own scale**: each DESIGN.md level redefines
     its *nearest* Tailwind slot (`--text-xs`, `--text-sm`, `--text-base`, `--text-xl`, `--text-3xl`…)
     with its `--line-height` / `--letter-spacing` / `--font-weight` modifiers in `@theme inline`.
     **Never a parallel set of semantic names** (`text-body`, `text-headline-xl`): the primitives are
     written with `text-sm` / `text-xs` / `text-base`, and a scale they cannot see never reaches them.
     See `references/shadcn-mapping.md` §Type scale. A scale that exists in DESIGN.md but not in the
     theme is a scale every consumer retypes as `text-[17px]`.
   - `rounded` → radius scale (`borderRadius` extension or `theme.shape`).
   - `spacing` → spacing scale (Tailwind extension or `theme.spacing` overrides).
3. **Components** from the `components` block are reflected in:
   - shadcn: variant overrides on the corresponding component (e.g. `button-primary` → `Button` `default` variant in `components/ui/button.tsx`). All shadcn primitives are installed (`shadcn add --all`) so the app comes out of the box ready to compose.
   - MUI: `theme.components.MuiXxx.styleOverrides` and/or `defaultProps`.
4. A `/showcase` page renders every styled primitive so the user can verify the result.
5. Fonts referenced in `typography.fontFamily` are loaded — via `next/font/google` when the font is on Google Fonts, otherwise self-hosted from a local `public/fonts/` (see §Font loading).
6. A `_design-md-mapping.json` is written at the project root showing exactly how each DESIGN.md token resolved to library values — useful for debugging and for the user to verify the mapping at a glance.
7. **`@shadcn/lint` is installed and registered** with the design-system rules at `error`, so an agent
   that writes `bg-pink-500`, `text-[17px]` or `rounded-full` on a `<Button>` gets an error naming the
   token or variant to use instead. See `references/design-system-lint.md`.
8. The markdown body's qualitative rules (gradients, glow, glassmorphism, "do's and don'ts") are encoded as utility classes / theme effects where they translate to CSS, and otherwise summarized in a `STYLE_NOTES.md` so the user — and future agents — can apply them consistently.

**Never invent the spec.** When in doubt about a token shape, valid units, references like `{colors.primary}`, or canonical section ordering, read `references/spec.md` first.

## Workflow

**This file has the steps and the rules that hold in all of them. Each step names the document with its details:
open it when you reach the step, before you write anything for it.** Not all at once, and never skipped because the
step looks familiar: the summary here is not enough to do the step.

| Step | Read |
|---|---|
| 1 — the DESIGN.md does not open, or has no frontmatter | `references/input-shapes.md` |
| 2 — library | `references/library-choice.md`, then **only** the file of the one chosen: `shadcn-mapping.md` · `base-ui-mapping.md` · `mui-mapping.md` · `coss-mapping.md` · `ui-sdk-mapping.md` (with `stack.ui_registry`: `ui-sdk-registry.md`) |
| 3 — i18n wiring | `references/i18n-next-intl.md` |
| 4 — before the tokens: one mode or two, and the fonts | `references/dark-and-light.md` · `references/fonts.md` |
| 4 — install and theme | the library's file (shadcn: from §Scaffolding with shadcn) · `references/chat-and-typeset.md` for any chat or rendered markdown |
| 4.3 — before any component | `references/primitives-first.md` + `references/scaffold-primitives.md` |
| 4.4 — folders | `references/folder-structure.md` |
| 4.5 — navigation stubs · an icon the set lacks | `references/placeholder-routes.md` · `references/missing-icon.md` |
| 4.5b, 4.5c — always, before the home page or any page copy | `references/screenshots-and-copy.md` |
| 4.5d — the source is silent | `references/anti-slop-fallbacks.md` + `references/mobile-web.md` |
| 4.6, 4.6b — root layout | `references/theme-and-announcer.md` |
| 4.7, 4.8 — server actions, robustness | `references/server-and-robustness.md` |
| 4.5, before the first layout, and again at 4.9 | `references/mobile-first.md` |
| 4.10 — design lint | `references/design-system-lint.md` |
| 5 — showcase and site-shell | `references/showcase-page.md` + `references/showcase-template.md` |
| forms, data fetching, client state, motion — before writing any | `references/companion-skills.md` |

### Step 1 — Locate and parse the DESIGN.md

- **Preferred (dev-flow mode):** if a `.workflow/meta.json` exists at the project root, the DESIGN.md is at `.workflow/DESIGN.md`. Don't search further.
- **Fallback:** if the user gave a file path, use it. Otherwise look for `DESIGN.md` in the project root (case-insensitive). If multiple are found, ask which one.
- Run `python scripts/parse_design_md.py <path>` to get a normalized JSON dump of `{ frontmatter, body_sections, resolved_components }` where token references like `{colors.primary}` are resolved to literal values.
- If parsing fails (malformed YAML, duplicate sections), surface the error and stop. The user must fix the source.
- **If the file exists and cannot be read, stop and ask the user to copy it into the working directory.** Never
  reconstruct it from the brand, the project or habit: everything after it would look right and be invented.
- **Exit `2`: read the message.** An Agent Skill (`name` + `description` and prose, like `vercel.com/design.md`) or a
  Refero Styles export is not a DESIGN.md: do not parse it. A missing `pyyaml` or a wrong path exits `2` too: fix that and
  run it again. A Refero export is adapted with
  `url-to-design-md/references/from-style.md`, before the wireframes.
- **Empty `frontmatter` is a valid file** written in prose. Do not ask for YAML: extract the tokens section by
  section and record how under `extraction_method` in `_design-md-mapping.json`. All three cases: `references/input-shapes.md`.

### Step 2 — Pick the library

**In a dev-flow project the user may have chosen already: read `meta.json#stack_config.ui_decision` first** (`python3 dev-flow/scripts/ui_library.py check <root>`). Recorded → use it, do not ask again. Missing → ask below, then record the answer with `ui_library.py decide` (`--asked`, `--offered`, `--user-said`), never by editing `stack.ui`: the scaffold gate refuses a web project without it.

Otherwise ask the user once: **shadcn/ui, Base UI, MUI, or Coss/UI?** Recommend one with a one-line reason, from
`references/library-choice.md`. End with "or another one, or a component registry of your own (e.g. `@ui-agent`)?"; what they write themselves is recorded with `--outside`.

**If they pick shadcn, ask the follow-up: which primitive base — Base UI (default), Radix, or React Aria?** Record it
as `stack.ui_base`. Ask `icon_library` too, and `rtl` only when the project is multilingual or RTL. Don't ask base
color or theme: the DESIGN.md owns them. Why, and how it differs from standalone Base UI: `references/shadcn-mapping.md`
§Scaffolding with shadcn.

Mapping skill choice → `meta.json#stack.ui` → `references/<lib>-mapping.md`:
- "shadcn" → `references/shadcn-mapping.md` (+ `stack.ui_base` = base|radix|aria)
- "base-ui" → `references/base-ui-mapping.md` (standalone Base UI, no shadcn CLI)
- "mui" → `references/mui-mapping.md`
- "ui-sdk" → `references/ui-sdk-mapping.md` — offered only on the two signals of `references/library-choice.md` (more than one framework, or an agent drives the interface). **With `stack.ui_registry` set** — the components come from the project's design-system registry (`ui-agent` on Agentic Factory) — follow `references/ui-sdk-registry.md` instead of writing components, in either shape: a single app (`framework: "next"`, into `components/ui/`) or a monorepo (into `packages/ui`). It runs `scripts/check_ui_registry.py items` before the install and `project` after, and the failures of real installs in both shapes are its rules.
- "coss" → `references/coss-mapping.md`, which hands off to `coss-ui/SKILL.md` (needs Tailwind v4; mixed MIT/AGPLv3 license)

State the suggestion with a one-line rationale ("Suggerisco Base UI perché vuoi l'aesthetics flessibile di shadcn ma senza la source-maintenance del CLI"), then accept whatever the user picks. After picking, load the matching `<lib>-mapping.md` and follow it for installation, theming, and component wiring.

### Step 3 — Pick the project target, framework, and scope

Two things are settled in this step:

**3a. Project target**

- **Dev-flow mode** (`.workflow/meta.json` exists): scaffold the codebase **at `<project-root>/` alongside `.workflow/`** (e.g., `pnpm create next-app .` from the project root). Do NOT create a sub-directory like `app/` or `code/` to nest the codebase. The framework comes from `meta.json#stack.framework` if set, otherwise ask. The user does **not** pick the path — the contract pins it.
- **New project (standalone)** → Next.js 16 with App Router, in a folder of the user's choice, with TS + the chosen UI library wired in (see the relevant mapping reference for exact init commands).
- **Existing project?** → ask for the project root, then detect the framework by inspecting `package.json` and the file layout:
  - Next.js → `next` in deps + `app/` or `pages/`.
  - Anything else → tell the user what you found and that this skill targets Next.js 16 with App Router; the most it offers there is the theme files, for them to wire up.

The mapping references describe the framework-specific glue (font loading, root layout/provider wiring, where to put `theme.ts` / `globals.css`).

**3b. Scope: full scaffold vs. theme-only — a question only when there is code**

**No app yet** (no `package.json` at the root or in `apps/*`): it is the full scaffold. Do not ask; say so in one line. A theme patch
with nothing to patch is not an app. **There is an app already** → ask: **"Vuoi lo scaffold completo (showcase + STYLE_NOTES + provider
wiring) o solo le patch al tema?"** Two modes:

- **Full scaffold** (default for new projects): everything described in §What you produce — theme files + component overrides + `/showcase` route + `STYLE_NOTES.md` + `_design-md-mapping.json` + provider wiring. **Golden rule 2 — wire i18n now** (follow the doc-grounded how-to in `references/i18n-next-intl.md`, don't improvise the setup): install **next-intl** (`stack.i18n`), scaffold `messages/en.json` + `messages/it.json` (minimum `stack.locales = ["en","it"]`, default `en`), the `[locale]` routing (`routing.ts`/`navigation.ts`/`proxy.ts`/`request.ts`) with `setRequestLocale` + `generateStaticParams`, and `<NextIntlClientProvider>` in the root layout. All scaffolded copy uses `useTranslations` keys — never hardcoded strings (the `forms` skill already assumes this). Adding i18n later touches every page, so it's part of the initial scaffold, not deferred.
- **Theme-only patch** (recommended for mature existing projects): write *only* the design-token files as a reviewable diff:
  - shadcn: `globals.css` (Tailwind v4 is CSS-first — tokens live in `@theme` inside `globals.css`; only touch `tailwind.config.ts` if the project still uses a v3 JS config), the `cva` blocks of components named in DESIGN.md.
  - MUI: `lib/theme.ts` only (or wherever the theme already lives).
  - **Plus** `_design-md-mapping.json` and `STYLE_NOTES.md` because they're cheap to add and useful for the reviewer.

  In theme-only mode, **don't** create `/showcase`, **don't** install new dependencies, **don't** touch the root layout/provider unless the user explicitly asks. The goal is a diff a senior reviewer can read in five minutes.

With extensive code, suggest theme-only. State the suggestion in one line, accept whatever the user picks.

If overwriting any existing theme/config (`globals.css`, `tailwind.config.*`, `theme.ts`), show a diff of what will change and confirm before writing.

### Step 4 — Apply the chosen mapping

**Confirmation gate (BLOCKING — do this before scaffolding).** Before running `create-next-app`,
`shadcn create` or any install command, show the user the **full resolved configuration** and
**wait for them to confirm or adjust**. An agent never confirms it in their place, a coordinator included.
```bash
python3 <dev-flow>/scripts/scaffold_config.py <root>    # every value; exit 1 until the user confirmed exactly these
```

Show every value it prints, in their language, including the ones derived from DESIGN.md:
```
Sto per creare l'app così: next (App Router) · shadcn su Base UI · colore base neutral (poi i token del DESIGN.md) ·
tema dal DESIGN.md · icone lucide · css variables accese · rtl no · monorepo no · navigazione istantanea accesa
(create-next-app la accende già). Confermi, o vuoi cambiare qualcosa?
```

On "cambia X", update `meta.json#stack` and show it again. **Then record their yes, and only then create the app**:
`choices.py record <root> --choice scaffold --answer confirmed --asked "<the configuration as shown, and the question>" --option
confirmed="…" --option changes="…" --user-said "<their words>"`. It refuses a question that leaves a value out, a value changed later
opens it again, and `set-phase scaffolded` refuses without it. Nobody there to answer, on an autonomous run: `--assumed "<why>"` in place
of the question and the words. Outside dev-flow, show and wait all the same.
With `stack.shadcn_preset` set, run `pnpm dlx shadcn@latest preset decode <code>` and show what the preset carries too.

**Before writing any token**, read `references/dark-and-light.md` (one mode or two: look for a single-mode declaration
first) and `references/fonts.md`.

Read the relevant mapping reference and follow it:

- Any conversational surface or rendered markdown → `references/chat-and-typeset.md` (shadcn chat components + typeset + streamdown, the standard — never hand-roll chat or render model markdown as plain text).
- shadcn → `references/shadcn-mapping.md`, **starting from §Scaffolding with shadcn**: the monorepo flow
  (`packages/ui`), preset or DESIGN.md-first (mutually exclusive), the style to pick and state **before** writing code
  (it sets density, control heights and the icon library), `add --all` plus `trace code-block`, and the CLI parameters.
  `--base` is never overridden by the DESIGN.md: if `stack.ui_base` is unset, ask. **After the tokens, align the
  primitives once, in their own files**, with §Elevation, control heights, dark bands and focus: every control the same
  height, its text at the DESIGN.md level it should have, a 44px hit area on checkbox and switch too, a solid focus outline unless the design names another.
- Base UI → `references/base-ui-mapping.md`
- MUI → `references/mui-mapping.md`
- Coss/UI → `references/coss-mapping.md`
- UI SDK → `references/ui-sdk-mapping.md`, or `references/ui-sdk-registry.md` when `stack.ui_registry` is set

Each reference describes:
- the exact files to write,
- how each token category maps,
- which components to install/override (shadcn: `add --all` so the user has the full kit pre-themed; MUI: theme overrides cover all primitives by default),
- how to encode the qualitative rules from the markdown body that **can** be expressed in code (e.g. radial background gradients, glass surfaces with backdrop-filter, ambient glow as a custom utility),
- what to put in `STYLE_NOTES.md` for the rest (e.g. "Use radial gradients for hero backgrounds — see DESIGN.md §Layout").

The asset templates in `assets/shadcn/` and `assets/mui/` are starting points — read them, fill the placeholders with resolved tokens, write to disk. Do not paste them verbatim if the DESIGN.md doesn't define a value; fall back to library defaults rather than invent.

After writing the theme files, also write `_design-md-mapping.json` at the project root. This is a debug artifact: a JSON dump of `{ token_path → resolved_value → library_target }` for every color/typography/component that was mapped, plus the list of fallbacks that were used because the DESIGN.md didn't define a value. Add `_design-md-mapping.json` to `.gitignore` if the user wants to keep it local-only — by default leave it tracked since it's useful for reviewers.

### Step 4.3 — Library primitive priority (mandatory, supersedes custom components)

**Rule**: when the chosen UI library (shadcn or MUI) ships a primitive for the pattern, **use it**. Don't roll custom.

> **Mandatory before writing ANY component — here and in every later skill: read
> `references/primitives-first.md`** (the pattern → primitive table, the complete list of allowed raw
> elements, «the primitive renders the design» — when the board differs, tune the primitive's `cva`
> variants and DESIGN.md tokens until it matches, pixel by pixel — and the pixel-parity check for screens
> already built; «no primitive can render it → stop and ask the user»). A raw
> `<button>`, `<label>`, `<a>`, `<hr>`, `<img>`, a hand-written ARIA role, or a `div`/`span` whose classes
> redraw a Card, Badge, Alert or Separator is a golden-rule-3 violation even though it imports nothing. It is
> reported by `design/no-handmade-ui` and **refused at write time** by the guard Step 4.10 installs.

> This step is where **golden rule 3** (`references/contracts.md` §Golden rules) is applied first, and the rule does not end here: every skill that writes UI after the scaffold repeats the same "search `components/ui/` before writing" step, the design-system lint bans imports of undeclared component libraries and of the primitives' headless bases outside `components/ui/`, and `spec-review` checks it on every diff. The `add --all` below is what makes the rule always applicable. A primitive that genuinely does not exist is a recorded exception (`meta.json#stack_config.primitive_exceptions`), not a quiet custom component.

**Before authoring any component, scan `components/ui/*.tsx` for a primitive that matches the pattern**, with the table
in `references/scaffold-primitives.md` (sidebar, drawer, combobox, command palette, chat, maps, node graphs, audio,
gauges, date range, tables…; on MUI, its own `Drawer`, `Autocomplete`, `DatePicker`…). Custom is right only when the
library has no such pattern, or when it would be five lines either way.

**A primitive that looks different from the DESIGN.md is not a case for custom: tune it** — its `cva` variants and the DESIGN.md tokens it reads — until it matches the board pixel by pixel; a new variant goes into DESIGN.md first, then into the `cva`. Never accept the drift, never rebuild the look with classes at the call site, never an element by hand. Only when no primitive can render it without a fork: stop and ask the user.

### Step 4.4 — Folder convention (mandatory)

**Pin it now**, before writing application code. Tree and rules: `references/folder-structure.md`.

- A new component starts in `app/<route>/_components/` (L0). Second use → **copy** the file. Third use → `app/(group)/_components/` in the same route
  group (L1), or `components/shared/<business domain>/` across groups (L2), with `promote-component`.
- `components/ui/` holds the primitives, touched only for `cva` variants; `components/theme/` the theme.
- `"use server"` files in `lib/server/<domain>.ts`, never under `app/`; reads in `lib/queries/<domain>.ts`.
- No import from another route group's `_components/`, and no folder named "shared", "common", "global" or "misc" inside
  `components/shared/`.

### Step 4.5 — Generate placeholder routes for declared navigation

**Every item of the primary navigation must resolve to a real route**: mandatory in dev-flow mode when a navigation is
detected (first screenshot, DESIGN.md components, PRD stories; unclear → ask once). One stub per item except the
primary screen, all through one `<PlaceholderPage>`, inside the app's shell, with an empty state and no real data, forms
or business logic. Then `pnpm run build`. Details: `references/placeholder-routes.md`.

**An icon missing from `stack.icon_library`** is taken as one source file, never as a second icon dependency, and
**only after checking its set's licence**: `references/missing-icon.md`.

### Step 4.5b — Read `.workflow/screenshots/` before authoring the home page (mandatory)

**Before the first layout, read `references/mobile-first.md`**; Step 4.9 is its verification. A public page's nav and
footer: `references/showcase-page.md` §Site-shell.
List the folder and `Read` the images. If one shows the product's canonical layout (dashboard, home, app), the home
page **mirrors it**: same layout, density, metric names, chart types and navigation. Name the source image in the
hand-off. Only marketing frames, an empty folder with no PROJECT.md
describing a specific product, or the user's word justify a generic home, and the hand-off says so.
Protocol: `references/screenshots-and-copy.md`.

### Step 4.5c — Verbatim copy from screenshots, never invent (mandatory)

Text a screenshot shows is **transcribed character for character**: not reworded, translated or tidied. Too small →
crop the source at full resolution and read again. Still illegible → `<TBD — …>`, never plausible filler. A page that is
not in the source gets a visible `<TbdBanner>`, and the hand-off **lists all invented content**. Rules and examples:
`references/screenshots-and-copy.md`.

### Step 4.5d — Anti-slop fallbacks for under-specified surfaces

Step 4.5c pins the verbatim-Figma rule for content the **source actually shows**. This step covers the inverse: surfaces where DESIGN.md is **silent** and Figma is **absent** (TBD pages, stub data, invented copy, body-only DESIGN.md without YAML tokens). Without explicit defaults, the LLM tilts to recognizable "AI generic" choices — pure black `#000000`, `h-screen` (broken on iOS), "John Doe" placeholders, "Acme" brand names, "Elevate / Seamless" filler words, three equal cards in a row.

`references/anti-slop-fallbacks.md` enumerates 13 portable rules (off-black, `min-h-[100dvh]`/`svh`, sample data yes and invented proof never, banned filler vocabulary, real pictures before a logged placeholder, no 3-equal-card default, hardware-accelerated motion, tactile `:active` feedback, skeleton loaders, CSS-cascade stagger, composition reflexes, numbers and charts in app screens, copy shape). **`references/mobile-web.md`** is the platform layer next to it — the tells that say "this is a website" on a phone (sticky hover, the tap-highlight flash, inputs that zoom, the 300 ms tap delay, the notch, `touch-action`), with a four-line baseline to ship before the first component.

**Read it before writing any of these surfaces:**
- Stub data in `lib/queries/<domain>.ts` for routes not in Figma.
- Copy on `<TbdBanner>` pages (sign-in, contact, /coaches, journal articles).
- Empty states and loading states on any route.
- Invented animations / hover effects when DESIGN.md is silent on motion.

Illustrations only if the DESIGN.md admits them: `references/illustrations.md`. The rules are explicitly subordinate to Steps 4.5b and 4.5c — when Figma shows a value, Figma wins. Anti-slop fallbacks fire **only** where the source is silent.

When you apply a fallback, log it to `_design-md-mapping.json` under `fallbacks_applied` so the reviewer can audit every opinionated default in one place.

### Step 4.6 — Theme system + dark/light toggle (mandatory)

Install `next-themes`; write `components/theme/theme-provider.tsx` and `components/theme/mode-toggle.tsx` (from
`references/mode-toggle.template.tsx`: `D` toggles, **never while the user is typing**); wrap the root layout with
`suppressHydrationWarning` on `<html>`; mount the toggle in both the public and the app shell. Default mode is light
unless the DESIGN.md says dark; no toggle when it declares a single mode. Code: `references/theme-and-announcer.md`.

### Step 4.6b — The page's live region (mandatory, one per app)

One polite live region in `lib/a11y/announcer.tsx`, mounted **once** in the root layout next to `<Toaster>`, in the DOM
and empty from first paint, `sr-only` and never `hidden`. `forms` announces through it. Copy the code from
`references/theme-and-announcer.md`.

### Step 4.7 — Server actions scaffold (mandatory)

At least one `lib/server/<domain>.ts`, for the PRD's most prominent story, from `references/server-action.template.ts`:
`"use server"`, Zod input, a typed `ActionResult<T>` returned and never a throw, `revalidatePath`, and a
`getCurrentTenantId()` stub that throws until `module-add auth` runs. Details: `references/server-and-robustness.md`.

### Step 4.8 — Robustness scaffold (mandatory)

Write each from its template in `references/`; what each one is for, and how to wire it, in
`references/server-and-robustness.md`:

- `app/global-error.tsx` · `app/error.tsx` (`app/[locale]/error.tsx` with i18n routing) · `app/loading.tsx`
- `lib/env.ts`, imported instead of `process.env` · `lib/queries/<domain>.ts` · `next.config.ts` security headers,
  **merged** into the existing config

Scaffold on `next@latest`. **Instant navigation is on in what `create-next-app` writes** (16.5.3: `cacheComponents` and `partialPrefetching`
in `next.config.ts`): leave both when the confirmed configuration says on, remove both when it says off. Never switch an existing app silently.

### Step 4.9 — Mobile-first responsive (mandatory)

Read the DESIGN.md's responsive section, then `references/mobile-first.md`. **Base classes are the phone; `md:` and `lg:`
are overrides.** Touch targets ≥ 44×44px: `h-11` on every button, since a
primitive's `lg` can be smaller; hamburger in a `Sheet` for 4+ links; headlines on the theme's scale, two lines
at 390 px in the longest locale. Before Step 5: the checklist at the end of that file, the render probe in both locales,
every FAIL fixed, and a look at 375px. No browser → say **"Mobile verification pending"** in the hand-off.

### Step 4.10 — Design-system lint (mandatory, `stack.framework` in {next, monorepo})

**Run the script — do not wire it by hand:**

```bash
python3 scripts/setup_design_lint.py <project-root>          # install, wire, measure, record
python3 scripts/setup_design_lint.py <project-root> --check  # verify only
python3 scripts/setup_design_lint.py <project-root> --to-oxlint  # an app on TypeScript 7: ESLint → Oxlint, then the same
```

`create-next-app` installs TypeScript 5 with ESLint: leave them, unless the project asks for TypeScript 7, which ESLint cannot read (§Oxlint).

What it detects, installs and records, on ESLint and on Oxlint: `references/design-system-lint.md` §What
`setup_design_lint.py` does. It also installs the write-time guard: a write that adds hand-made UI is refused with the
primitive to use.

On a **fresh scaffold** the rules are `error` and the script **fails** — listing them — if the
scaffold itself produced design-lint findings or other lint errors. Fix those; never cap them. On an
existing app it uses `warn` and caps at today's count.

**Then set up registry intake**, in the same step, because it records the lint cap this step just set
as the baseline that imported components may not raise:

```bash
python3 <skills>/registry-intake/scripts/registry_intake.py setup <project-root>
```

It writes `registry-lock.json`, the PreToolUse hook in `.claude/settings.json` and an `AGENTS.md`
block, and records `stack.registry_intake = "enforced"`. From here on a component from any registry
other than shadcn's own (pdfcn, emailcn, ogimagecn, mcpcn…) goes through `review → approve → install`
— see `registry-intake`. It exits `1` while a registry of `components.json`
(with `stack.ui = "coss"`, `@coss`) has no yes: show the user its address, ask, and run the `allow` command that it prints, with their name.

**In a monorepo, `monorepo-bootstrap` runs this at its Step 8**, after `pnpm install --recursive` —
here in Step 4 the workspace is not installed yet. Skip it when invoked from `monorepo-bootstrap`.

### Step 5 — `/showcase` page (mandatory in dev-flow mode)

**Not optional and not skippable for time**: without it nobody can see that the tokens landed. The only valid skip is
theme-only mode.

Read `references/showcase-page.md` for the site-shell (`<SiteTopNav>` and a footer **decided by the DESIGN.md**, never a
wordmark by habit; silent → wordmark) and for how each band looks: full-width, `border-b`, an Eyebrow, a brand-voice h2.
**Which sections, and in what order, is `references/showcase-template.md`:** header · overview · foundations, with measured
contrast pairs · actions · inputs · navigation · data display · feedback · overlays · conversation · do's and don'ts ·
recipes and one example screen · footer. **Every installed component appears**, primitives as a variant × state matrix;
skip a section only when none of its components is installed, and say which.

Samples are real product copy, never "Body 16 / 400". No internal `AppShell`, no generator signature in the client's
footer, every shell label a message.

Then start the dev server (`pnpm dev` / `npm run dev`) and report the URL.

**Token verification — two greps, before you look at anything.** A screenshot cannot tell a token
from a literal that happens to render the same pixel, which is exactly how a scale goes missing
without anyone noticing:

```bash
grep -cE '^\s*--text-(xs|sm|base|lg|[0-9]?xl):' <ui>/globals.css   # 0: the scale never reached the theme
grep -rn 'text-\[' app components | grep -v showcase   # each one is a consumer retyping the scale
```

The first must be the number of levels in DESIGN.md. The second must be empty outside the type
specimen. A project that shipped without this check ended up with **zero tokens and 531 literals**;
both greps would have caught it on day one. If DESIGN.md defines a level the Tailwind scale already
sits on a slot, the slot carries it; every level lands on its **nearest** slot, never on a new name —
`grep -E '^\s*--text-[a-z0-9-]+:' <ui>/globals.css | grep -vE -- '--text-(xs|sm|base|lg|[0-9]?xl)(--|:)'` — a name that is not a slot — must print nothing.

**Then run the design-system lint.** The greps catch drift once; `@shadcn/lint` catches it every time
an agent writes a class, and names the fix: *"`rounded-full` is not allowed on `<Button>`: `<Button>`
owns its shape. Use a variant: default, outline, secondary, ghost, destructive, link."* It is installed
in Step 4.10; here `pnpm lint` must end with **0 errors**. Read the **first line** of the output
before the rest — a flood of `no-unknown-classes` warnings means a theme `@import` did not resolve,
not that the primitives are wrong.

**Visual verification — best-effort obbligatorio.** The work is not done until you've either looked at it or explicitly told the user you couldn't:

1. Scan the available tools for a browser-control surface. The common names are `mcp__plugin_playwright_playwright__*`, `browse`, `gstack`, `mcp__Claude_Preview__*`, `mcp__Claude_in_Chrome__*`, `connect-chrome`. **Any** of these counts.
2. **If at least one is available**: navigate to `/showcase` (and the equivalent dark/light counterpart), take a screenshot, and compare against the DESIGN.md. Spot-check 3 colors, 2 typography levels, and 1 component hover state — on the typography, check the *class* in the DOM as well as the rendered size, because `text-[17px]` and `text-base` look identical in a screenshot and only one of them survives a change to the scale. If anything is off, fix it and re-shoot. Don't declare done from a single broken screenshot.
3. **If none is available**: do not silently claim done. State explicitly in your hand-off message:

   > ⚠ **Verifica manuale richiesta**: nessun browser tool è disponibile in questa sessione, quindi non posso confermare visivamente che `/showcase` rispecchi il DESIGN.md. Apri http://localhost:3000/showcase e verifica i colori e la tipografia prima di considerare il task chiuso.

   …and surface the same warning in the final summary so the user can't miss it.

**Do not** mark the task complete based on "code compiles" or "TypeScript passes" — the design must visibly match (or be explicitly flagged as unverified).

### Step 6 — Hand off + state update

**Dev-flow mode:** before reporting, update `<root>/.workflow/meta.json`:
- move the phase **through the script, never by editing the field**:
  `python3 <dev-flow>/scripts/update_meta.py <root> set-phase scaffolded`. That is where the
  design-lint gate runs — it refuses `scaffolded` until `setup_design_lint.py --check` passes or an
  opt-out is recorded (`stack.design_lint = "none"` plus `stack_config.design_lint_reason`) — and the
  registry-intake gate, which wants `registry_intake.py check` to pass (or `stack.registry_intake =
  "none"` with `stack_config.registry_intake_reason`). Writing
  `phase` by hand skips the gate, and `show_state.py` will flag the project on every read after.
- bump `updated_at` to ISO-8601 UTC now
- append a `history` entry:
  ```json
  {
    "skill": "design-md-to-app",
    "ran_at": "<now>",
    "inputs": {"design_md": ".workflow/DESIGN.md", "stack": {"framework": "...", "ui": "..."}},
    "outputs": ["package.json", "app/", "components/ui/", "lib/utils.ts", "registry.json"],
    "phase_before": "<prev>",
    "phase_after": "scaffolded"
  }
  ```
- if `stack.framework` / `stack.ui` were null and the user picked them now, persist them: `stack.framework` in `stack`, the library only through `dev-flow/scripts/ui_library.py decide` (Step 2).

Do this **after** confirming the build succeeded — don't bump phase on a broken scaffold.

**Then summarize for the user:**
- what was scaffolded / changed,
- which files hold the tokens (so they can tweak),
- which components were customized,
- what's in `STYLE_NOTES.md` and why those rules couldn't be fully encoded,
- in dev-flow mode: the new phase and the next-step proposal (`screenshot-to-page` if `.workflow/screenshots/` has unmapped images; `module-add` to wire auth/db/etc.).

If the user is going to keep building, point them at the showcase as their living reference.

## Dark + light
Generate **both** modes, **unless the DESIGN.md declares one** ("no dark mode", "light-mode only"…): then only that one,
recorded with its quote under `modes_skipped`. A `colors-dark` / `colors-light` block is the second theme, declared: use it, derive nothing. When deriving the other mode, surfaces and text invert their lightness and
**brand colours stay unchanged**. How: `references/dark-and-light.md`.

## Font loading
- Google font → `next/font/google`. System stack → as it is. Load **only the weights the DESIGN.md declares**, and in every case declare a CSS fallback chain.
- **Any other font: never substitute it silently.** Files in `public/fonts/<family>/` → `next/font/local`. No files →
  **stop and ask**, with exactly two alternatives and their differences. No answer → `system-ui`, a warning in
  `STYLE_NOTES.md` and one in the hand-off.

The question to ask, the pairs per family and what to record: `references/fonts.md`.

## Notes on faithful translation
- **Token references** (`{colors.primary}`) must be resolved to literal values at write time. The theme files should hold concrete values — re-resolving at runtime is out of scope.
- **Variants** in the `components` block (e.g. `button-primary`, `button-primary-hover`) are sibling keys in the spec, not nested. Group them per component when generating override code.
- **Missing tokens** are normal. The spec allows omitting sections. Don't fabricate; fall back to library defaults and note it in `_design-md-mapping.json` under `fallbacks`.
- **Unknown sections / fields** in the body must be preserved (per spec consumer rules) — copy them into `STYLE_NOTES.md` so nothing is lost.
- The markdown body is **prose, not config**. It's the source for `STYLE_NOTES.md` and for inferring qualitative rules. Never try to parse it like YAML.

## Things to avoid
- Don't pick the library for the user without asking.
- Don't generate a 50-component showcase if the DESIGN.md only defines four — only render what's defined plus the absolute basics needed to verify the theme.
- Don't run `npx create-next-app` non-interactively without confirming the directory and package manager with the user.
- Don't silently overwrite an existing `theme.ts` / `globals.css`.
- Don't skip the visual verification step. Token files passing TypeScript means nothing if buttons render the wrong color. If no browser tool is available, **say so explicitly** in the hand-off — never imply you've verified when you haven't.
- Don't run `/showcase` generation, `next dev`, dependency installs, or `create-next-app` in **theme-only** mode. The point of that mode is a small, reviewable diff.

## Companion skills (Next.js 16 App Router)

`forms`, `data-fetching`, `state-discipline` and `transitions` are loaded alongside this skill, and their
bans hold for the code the scaffold writes: no fetch in `useEffect`, no bare `useEffect`, no raw `useForm`, no inline
`toast`, motion tokens with a reduced-motion fallback. What each one covers: `references/companion-skills.md`.

## Next.js 16 + App Router — canonical

This skill scaffolds **Next.js 16 with App Router** as the canonical default. It refuses to:

- Generate Pages Router (`pages/` directory) projects.
- Apply to existing projects pinned to Next.js 15 or earlier.
- Mix App Router and Pages Router in the same scaffold.

If the user explicitly requests Pages Router or older Next, the skill stops and explains: "The dev-flow web skills target Next.js 16 App Router. For Pages Router, this skill does not apply — you'll need a different setup."

Write `meta.json#stack.nextjs_version = "16"` at scaffold time.

## Form library — TanStack Form vs react-hook-form

Read `meta.json#stack.forms`: `"tanstack-form"` (default) or `"react-hook-form"`; `null` → ask. Scaffold `lib/forms/` with
the same surface on either, and never disable Save on `isValid`. Dependencies and shared rules:
`references/companion-skills.md`; the toolkit is `forms`'.
