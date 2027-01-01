---
name: screenshot-to-page
description: 'Generate a real, working page (route + components) inside an already-scaffolded app from a single UI screenshot, applying the project''s DESIGN.md tokens and the existing UI library (shadcn, Base UI, MUI, or Coss). Reads a screenshot from `.workflow/screenshots/`, plus `.workflow/DESIGN.md` and `.workflow/meta.json` for tokens and stack, then writes the route into the codebase at the project root. Use when the user says "fai questa pagina dallo screenshot", "build the home page from this image", "/journal route from this PNG", "convert this mockup to code", or the orchestrator routes here from phase `scaffolded` with unmapped screenshots present. Not for: scaffolding the app from scratch (use `design-md-to-app`), extracting tokens from Figma (use `figma-to-design-md`), or wiring backend modules (use `module-add`).'
---

# screenshot-to-page — screenshot → working route

This skill takes one screenshot and one route-name from the user, and produces a working page in the existing scaffolded app. The route renders close to the visual reference, uses **only** components and tokens already defined by the project's design system, and is reachable in `pnpm dev`.

## What this skill targets

**Pixel-perfect on what's reproducible**: layout, typography, color, spacing, radii, component states. The skill iterates render → screenshot → pixel-diff → fix until the visual delta is below threshold (≤ 2% against an approved board; see Step 6 for screenshots without one).

**Placeholder, with explicit flag, on what isn't**: photography, illustration, custom illustrations, brand-licensed imagery. These are static raster contents that no skill can synthesize from a screenshot alone.

**Componentized aggressively**: the skill detects repeated visual patterns in the screenshot (3 cards with the same structure, 4 nav links, a list of testimonials, ...) and extracts each pattern into a reusable component before writing JSX. The page file ends up short and readable; the heavy lifting is in `app/<route>/_components/`.

## What this skill is NOT

- Not a Figma-to-code service. The input is a static raster, not a vector.
- Not a layout designer — if the screenshot is ambiguous (e.g., two interpretations of a section break), ask the user.

## When this skill applies

- A `<project-root>/` exists (`phase >= scaffolded`).
- `.workflow/screenshots/` contains at least one image.
- A `.workflow/DESIGN.md` exists with valid tokens.
- The user names a route to build (`/`, `/pricing`, `/dashboard`, etc.) or points at a specific screenshot.

## Contract

This skill follows the dev-flow contract — see `references/contracts.md`. Key facts:
- Reads `<root>/.workflow/screenshots/<filename>`, `<root>/.workflow/DESIGN.md`, `<root>/.workflow/meta.json#stack`.
- Writes the route at the Next.js App Router path, the only web framework `design-md-to-app` scaffolds:
  `<project-root>/app/<route>/page.tsx`, or `apps/web/app/<route>/page.tsx` in a monorepo.
- **Another web framework** (a project dev-flow did not scaffold): nothing below was tried there. Say so
  before you start, put the page where that project already keeps its pages, and use its own link, image
  and data conventions instead of the Next ones named here. A mobile screen is `rn-add-screen`'s.
- Sets `phase = "page_generated"` (only if current phase is earlier in the enum).

## Workflow

### Step 1 — Pick the screenshot and route

If the user named a screenshot, use it. Otherwise list `.workflow/screenshots/*.png` and ask which one.

Ask for the route name (e.g., `/`, `/journal`, `/pricing`). Validate: must start with `/`, must be a valid URL path, must not collide with an existing route in `<project-root>/`. If there's a collision, ask: replace, or pick a different route.

### Step 2 — Read the screenshot

Use vision to inspect the screenshot. Identify, in this order:

1. **Page-level layout**: full-bleed sections vs. centered max-width column? Single column or grid? Sticky header? Footer?
2. **Sections**, top to bottom. For each section:
   - Type (hero, feature grid, testimonial, pricing table, footer, ...)
   - Vertical extent (rough height as fraction of viewport)
   - Content (text + imagery + CTAs)
3. **Components per section**: buttons, cards, inputs, navigation, list items, etc.
4. **Typography hierarchy**: which h-level for hero, which for section titles, which for body.
5. **Color usage**: where does primary appear? Where surfaces? Backgrounds?

Don't try to count pixels. Estimate, sanity-check against the design tokens.

### Step 3 — Detect repeated patterns and plan components

Before writing any JSX, scan the screenshot for **repeated visual patterns**. The output of this step is a small plan, not code.

For each section identified in Step 2, ask: *"is there a sub-element that appears 2 or more times with the same structure?"* Common patterns:

- **Card grid** — 3+ cards with identical structure (image + title + body + meta) → extract `<FeatureCard>`, `<ArticleCard>`, etc.
- **Nav items** — 4+ links in a header → extract `<NavLink>` and map over an array.
- **Pricing tiers** — 2–4 columns with identical structure → extract `<PriceColumn>`.
- **Testimonials / logos / metrics** — list of similar items → extract `<TestimonialCard>` / `<LogoCloud>` / `<StatCard>`.
- **Form fields** — repeated label+input → extract `<FormRow>`.
- **Sidebar / nav menu items** with icon+label → extract `<MenuItem>`.

For each detected pattern, decide:
1. **Component name** (PascalCase, descriptive of *what it shows*, not *what it looks like* — `ArticleCard` not `RoundedBox`).
2. **Props** the component takes (the variable bits — title, image, href, ...).
3. **File path** — typically `app/<route>/_components/<ComponentName>.tsx`. When another route already uses the same pattern, propose `promote-component` (see Folder structure rules below).

**Don't over-componentize singletons.** A unique hero section is fine inline in `page.tsx`. Extract only when there's reuse (the same shape ≥2 times) or when the section is over ~80 lines of JSX (readability).

State the plan to the user briefly: *"Estraggo `ArticleCard` (4 occorrenze nella griglia 'Latest articles') e `NavLink` (5 occorrenze nell'header). Hero, footer, e signup-form restano inline. Procedo?"* The user can override before any code is written.

### Step 4 — Map to the design system

Read `.workflow/meta.json#stack.ui` to know which UI library the project already uses — don't guess or mix libraries into an existing app.

For each component you identified in Step 2, decide:

- **Use an existing primitive** first. Prefer this over hand-rolling. What "existing primitive" means depends on `stack.ui`:
  - `"shadcn"` — copy-pasted source in `components/ui/` (e.g. `Button`, `Card`). Import from `@/components/ui/<name>`.
  - `"mui"` — runtime-themed components from `@mui/material` (e.g. `Card`, `Stack`).
  - `"base-ui"` (standalone Base UI, no shadcn CLI, no `components/ui/` folder) — import headless primitives directly from `@base-ui/react` (e.g. `@base-ui/react/dialog`; the package was renamed from `@base-ui-components/react`, which npm marks deprecated) and style them with the project's Tailwind classes/tokens. There is no pre-styled component to fetch — the styling is part of what you write.
  - `"coss"` — primitives live in `components/ui/` just like shadcn, but originate from the `@coss/*` registry (Cal.com design system on Base UI). Treat them exactly like shadcn primitives for import purposes (`@/components/ui/<name>`); if a needed component/particle hasn't been pulled into `components/ui/` yet, **hand off to the `coss-ui` skill** to fetch it via `pnpm dlx shadcn@latest add @coss/<name>` rather than hand-rolling it here.
- **Compose primitives** if no exact match (e.g., a "stat card" = `Card` + headline typography + body). A domain component (`PricingTier`, `BookingSummary`) is always such a composition, living in `_components/` — never a new primitive.
- **Never hand-roll a primitive.** If the screenshot shows a pattern no primitive or composition covers, stop and surface it: a truly new primitive needs a recorded exception with its reason (`meta.json#stack_config.primitive_exceptions` or an ADR). Layout-only JSX for a unique section (a grid, a hero arrangement of primitives) is not a primitive and stays in the page.

**Read `design-md-to-app/references/primitives-first.md` before writing any component** — the pattern →
primitive table (a link in a sentence → `Button variant="link"`, a clickable row → `Item render`, a chip →
`ToggleGroup`, a choice tile → `FieldLabel` + `Field` + `RadioGroupItem`, a section → `Card`, a notice →
`Alert`, a tag → `Badge`…) and the complete list of allowed raw elements.

**From board to code, the primitive renders the design.** When a screenshot or a wireframe artboard differs
from the primitive — a 16 px radius against the Card's 12, a border where the Card has a ring, a different
hover tint, the background of a selected item, a weight, a padding, a pill where the Badge is square — the
screen is still built from the primitive, and **the primitive is tuned** until it renders the board: its
`cva` variants and the DESIGN.md tokens it reads (`components/ui/<name>.tsx` changes in its variants and token
classes only). A difference the whole board shares is a token or a default variant; one a single role has is
a new variant — first in DESIGN.md, then in the `cva`, named in the hand-off. Never accept the drift, never
rebuild the look with classes at the call site, and never touch the board: it changes only when the user
decides to change the design. A visual difference never justifies a `<button>`, `<label>`, `<a>`, `<hr>`,
`<img>`, a hand-written role, or a `div`/`span` whose classes redraw a Card, Badge, Alert or Separator — that is
a golden-rule-3 violation even with no import, `design/no-handmade-ui` reports it, and the write-time guard
refuses the write. **No primitive can render it without a fork → stop and ask the user**; never write it by
hand, never `eslint-disable` it.

**Verify the page against the board pixel by pixel.** Screenshot the route at the board's widths (1440 and
390) and diff it against the artboard PNG with `scripts/visual_diff.py` (Step 6); every red area of the diff
PNG that comes from a primitive's measures is a token or a variant still to tune. **The screen is done only
when the check is recorded:** `python3 dev-flow/scripts/board_check.py record <root> --screen <ID> --desktop
<1440.png> --phone <390.png>` runs the same diff against `docs/wireframes/png/<ID>-*.png` and stores the result;
`set-phase page_generated` and later refuse a built screen without a passing check, and `board_check.py verify`
in CI catches it on the pull request — a page written without this skill meets the same check (cpq-platform,
2026-12-19: twelve routes merged, none compared with its board).
**A decided change that is on every page** (an entry added to the menu) takes them all over the limit, and on a phone it moves what is below. Do not tune, waive or
overwrite the PNGs: `record` every page, keeping the renders as `<ID>-desktop.png` and `<ID>-phone.png` in one folder; look at each one beside its board for anything
*else* that differs, and fix that first; then show the user the pages and ask once, "the menu has the new entry: do these become the reference?". Their yes is
`board_check.py accept <root> --screens <IDS> --renders <folder> --change "<the change>" --asked … --option accept=… --option fix=… --user-said …`. **A comparison the user wants later**: `board_check.py postpone <root> --screens <IDS> --until <YYYY-MM-DD> --why "before Sprint 3" --user-said …`; for a sprint, the day it starts. It stays in sight, and from that day the screen is refused again. **A route that shows only a placeholder, or another screen of the same route**, is not
a question for the user: `board_check.py unbuilt <root> --screens <IDS> --issue <the open issue that builds them>`. It ends when the placeholder changes or the issue closes; a screen that works is refused. Never
ask the user about a comparison before looking at what the route shows. **Converting a page that
already exists** (hand-made elements replaced, a retrofit): screenshot it *before* the change, convert,
screenshot *after*, and diff the pair (`python3 scripts/visual_diff.py before.png after.png --threshold 0.1`)
— the target is zero changed pixels; a diff left on purpose is a design change and needs the user's yes. Procedure: `design-md-to-app/references/primitives-first.md` §Converting
existing screens.

**Golden rule 3 — primitives first** (`references/contracts.md` §Golden rules). Before writing a component, search `components/ui/` (shadcn monorepo: `packages/ui/src/components/`) for a primitive that covers the pattern; if it is there, use it, and if two together cover it, compose them. Never hand-roll one the library ships, never import a second component library, never change a primitive beyond its `cva` variants and tokens. A truly new primitive needs a recorded exception with its reason (ADR or `meta.json#stack_config.primitive_exceptions`).

**Chat / conversation / rendered-markdown surfaces are NOT hand-rolled.** If the screenshot shows a chat, an AI console, a support inbox, a comment thread — or any surface rendering markdown/AI output — compose the official shadcn chat primitives (`MessageScroller` / `Message` / `Bubble` / `Marker`, Jun 2026) + `.typeset` (Jul 2026) + `streamdown`. Follow `design-md-to-app/references/chat-and-typeset.md`. Never build chat with `div` bubbles + manual autoscroll, and never render model markdown as `whitespace-pre-wrap` (bold/lists/code leak as literal syntax).

For each color/spacing/radius decision, **reference the token by name**. Don't hardcode hex codes — use `bg-primary`, `text-on-surface-variant`, `rounded-md` (shadcn) or theme values (MUI). If the screenshot shows a color that's not in DESIGN.md, **ask the user before adding** — it's either an oversight in DESIGN.md or a one-off photo color that shouldn't become a token.

### Step 5 — Write the route + extracted components

Generate the files at the path in the Contract. Constraints:

- **TypeScript** for everything.
- **Extracted components first**, then the page that imports them. This keeps `page.tsx` readable.
- **Imagery placeholders**: the screenshot likely has photography you don't have. Use a `<div>` with `bg-muted` and the dimensions of the original, plus an HTML comment `{/* TODO: replace with hero image */}`. Don't link to external image services.
- **Copy**: use the actual text visible in the screenshot. If text is illegible, write a one-line placeholder and flag it in the report.
- **Async data**: a route or a section that waits for data gets a skeleton sized to the page you just built — the
  same containers, measured blocks, shadcn `<Skeleton>` on the scale — and proof the page does not jump when it
  lands (CLS ≤ 0.05): `design-md-to-app/references/skeleton-audit.md`.
- **Responsive**: read the DESIGN.md `## Layout` section for breakpoint rules. If the system documents 3 breakpoints (Desktop/Tablet/Mobile), generate the page with appropriate Tailwind breakpoint classes (`md:`, `lg:`) or MUI breakpoint props.

#### Accessibility checklist (always apply)

A page that looks right but fails basic a11y checks is not done. Run through this list as you write — most items take seconds when done at write-time and hours when retrofitted:

- **Semantic landmarks**: one `<main>` per page. Use `<nav>`, `<header>`, `<footer>`, `<aside>` instead of `<div>` when the role applies. Avoid wrapping everything in nested `<div>`s.
- **Heading hierarchy**: exactly one `<h1>` per page, then `<h2>` → `<h3>` without skipping levels. Visual size and heading level are independent — style with classes, not by demoting `<h1>` to `<h3>`.
- **Alt text**: every `<img>` and `<Image>` needs `alt`. For decorative-only imagery, use `alt=""` (empty string, not absent) so screen readers skip it. Photography placeholders inherit `alt="TODO"` plus a comment.
- **Buttons vs. links**: `Button` (a `<button>` underneath) for actions inside the page, `Link` for navigation — a navigation that must look like a button is `Button` rendering a `Link`, not a restyled anchor. Don't style a `<div onClick>` as a button — keyboard users can't reach it.
- **Focus visible**: never `outline: none` without a replacement. shadcn ships `focus-visible:ring-2 focus-visible:ring-ring` by default — preserve it. If the design hides outlines for aesthetic reasons, add a custom `:focus-visible` style that's visible against the background.
- **Form labels**: every input has an associated `<label>` (matched by `htmlFor`+`id`, or wrapping). Placeholder text is **not** a label substitute — it disappears on focus and many screen readers ignore it.
- **Color contrast**: body text against its background needs ≥ 4.5:1 (WCAG AA). Brand colors that fail this on the surface they sit on are a DESIGN.md bug, not a screenshot-to-page bug — flag it back to the user instead of silently swapping the color.
- **Interactive target size**: tappable elements are ≥ 24×24px (WCAG 2.5.8). Tight icon-only buttons need `p-2` minimum.
- **`aria-label` for icon-only buttons**: a `<Button size="icon">` with only an icon inside is invisible to screen readers without `aria-label="Toggle theme"` or equivalent.
- **`prefers-reduced-motion`**: handled globally by `globals.css` if the scaffold ran `design-md-to-app`. If you add a new long animation here, double-check it respects the global guard.

If any item can't be fixed in the screenshot-to-page run (e.g., the DESIGN.md mandates a low-contrast color), document it explicitly in the hand-off message under "Accessibility notes" — never silently ship an a11y violation.

### Step 6 — Verification loop (two modes)

The work isn't done after the first write. Iterate until visual quality matches the threshold for the chosen mode. **Required when a browser tool (Playwright / Chrome MCP / etc.) is available** — without one, fall back to the sub-section "No browser available" below.

#### Pick the mode FIRST, before writing a single iteration

Two modes — they're not interchangeable, and over-applying pixel-tight is a real failure pattern:

**`structure-first` (screenshots with no approved board: dashboards, forms, internal product pages)**
- Target: **token correctness** + **semantic correctness** + visual delta ≤ 8%.
- Stop after 3 iterations, or when delta plateaus.
- The HTML is allowed to differ from the screenshot in pixel position by up to ~8 px on most edges, AS LONG AS:
  - The colors used are the right tokens (no `bg-[#abc123]`, only `bg-primary` / `bg-card` / etc.).
  - The typography uses the declared scale (`text-display-lg`, etc.), not free `text-[42px]`.
  - The component structure is correct (a `<Card>` IS a `<Card>`, not a `<div>` faking it).
  - The layout is responsive and respects the breakpoint rules from DESIGN.md.
- **Why not pixel-tight here**: matching a loose screenshot pixel by pixel produces rigid HTML that imitates pixels instead of respecting tokens. For a dashboard / settings page / list view, that rigidity hurts more than it helps — the next developer can't tell which spacing was a "design choice" and which was an LLM matching one pixel.

**`pixel-tight` (every screen with an approved board, and marketing / landing / brand-critical pages without one)**
- Target: **visual delta ≤ 2%**, the limit `board_check.py` enforces before `set-phase page_generated`.
- Stop after 8 iterations, or earlier if delta plateaus.
- All `structure-first` rules still apply (still must use tokens, not arbitrary pixel values) — but on top of that, position, scale, and typographic detail must match the screenshot to within 2%.
- **When this is right**: a screen whose board the user approved (the board is the design, so the primitive is tuned until it matches), and hero pages, pricing pages, signup flows, conversion-critical surfaces where the visual fidelity IS the value. A landing where the headline is 4px off feels broken; a dashboard built from a loose screenshot with table padding 4px off is fine.

#### How to decide

**An approved board in `docs/wireframes/png/` for this screen → `pixel-tight`, whatever the route.** Without one, the signal is **the kind of route**, not the user's preference. Ask the user only if the case is genuinely ambiguous.

- Route looks like `/`, `/pricing`, `/about`, `/blog/<post>`, `/sign-up`, `/showcase` → **pixel-tight**.
- Route looks like `/dashboard`, `/clienti/<id>`, `/settings`, `/admin`, anything CRUD → **structure-first**.
- Mix on the same page (rare): pick `pixel-tight` for the hero, write the rest in `structure-first` style and call it good.

State the chosen mode in your hand-off message: "Iterated in `structure-first` mode (3 passes, final delta 6.4%) — token-correct, semantically clean. Switch to `pixel-tight` if you want closer fidelity for production."

#### The loop

1. **Build & start dev server**:
   ```bash
   cd <project-root>
   pnpm build       # catch syntax/type errors before launching
   pnpm dev &       # background dev server
   ```
   If build fails, fix the most likely cause once. If it still fails, stop and tell the user — don't loop on a broken build.

2. **Render and capture** the route at the same viewport as the source screenshot (typical: `1440×900` for desktop frames; read the source PNG dimensions and match):
   ```bash
   # via Playwright MCP, or equivalent
   browser_resize(width: <ref-width>, height: <ref-height>)
   browser_navigate(url: "http://localhost:3000<route>")
   browser_wait_for(time: 2)            # let fonts + animations settle
   browser_take_screenshot(filename: ".workflow/screenshots/_render-iter-N.png")
   ```

3. **Diff the renders**. Use the helper script:
   ```bash
   python3 scripts/visual_diff.py \
       <reference> .workflow/screenshots/_render-iter-N.png
   ```
   Output: a delta percentage (0–100), and an annotated diff PNG showing where the renders differ. Threshold depends on the mode you picked:
   - `structure-first` (no approved board): **≤ 8%** delta is shippable. Concentrate on token correctness over pixel match.
   - `pixel-tight` (approved board, landing/marketing): **≤ 2%** delta. Without a board, <5% is acceptable when the gap is on imagery placeholders.

4. **Identify the worst region** in the diff and fix it. Common categories of delta, in order of frequency:

   - **Spacing wrong** (padding / margin / gap off by a step) → adjust the Tailwind `p-N` / `gap-N` to the next token.
   - **Color drift** (you used `bg-muted` but the screenshot shows `bg-surface-soft`) → fix the token name.
   - **Typography weight or size** off → change `text-display-lg` → `text-display-xl` or `font-medium` → `font-semibold`.
   - **Component mis-pick** (used a `Card` where the board shows a `Item` row, or a `Badge` where it shows a
     `ToggleGroup` chip) → swap **to the other primitive**. Never "swap" a primitive for a `div` with a
     border because the board draws the box slightly differently: **tune the primitive** (see below).
   - **Primitive measures** (radius, ring vs border, a size's height, the selected or hover background, a
     weight, a padding inside the primitive) → change the primitive's `cva` variant and the DESIGN.md token
     it reads — a new variant in DESIGN.md first — never classes at the call site.
   - **Layout structure** (you stacked vertically, the original is side-by-side) → restructure the JSX section.

   Fix every region whose cause you have identified, then render again: the annotated diff shows, region by region, which fix worked. Leave a region you cannot explain for the next pass instead of guessing at it.

5. **Repeat** Steps 2–4 until delta drops below the threshold for your mode (≤ 8% for `structure-first`, ≤ 2% for `pixel-tight`) OR you've hit the iteration cap (3 for `structure-first`, 8 for `pixel-tight`). If stuck, stop and ask the user — usually the screenshot is ambiguous on the disputed region. Don't over-iterate in `structure-first` — past 3 passes you're chasing pixels in a context where pixels weren't the goal.

6. **Kill the dev server** when done.

#### No browser available

If no browser tool is in this session: build only, don't loop. Say explicitly:

> ⚠ Verifica visiva richiesta: nessun browser tool in questa sessione. Apri `http://localhost:3000<route>` e confronta con `.workflow/screenshots/<filename>`. Il pixel-perfect loop non è stato eseguito; il risultato è quindi un primo draft, non un match verificato.

Don't claim convergence you didn't measure.

#### What the loop tries hard NOT to fix

- **Photography content** — if the source has a hero photo of someone holding a coffee, the placeholder div will always diff. Mark this as "expected delta — imagery placeholder" in the report.
- **Custom fonts not loaded** — if DESIGN.md references a font that isn't on Google Fonts and the user hasn't supplied a local file, the rendered font is a fallback and will diff. Flag and stop chasing.
- **Animations / hover states / scroll behavior** — static screenshots can't show motion. Don't hallucinate state.
- **Never "tolerated": a primitive's own measures** — radius, ring vs border, the height of a size, the
  selected or hover background, a weight, a padding. In either mode they are not part of the allowed delta:
  the primitive is tuned until they match the board (list each variant or token changed under "primitives
  tuned" in the report), and the board is never corrected to match the primitive. A matching screenshot is
  still not proof of conformity on its own — a hand-made button identical to the board passes it;
  `design/no-handmade-ui` at zero on the files you wrote is the other half.

### Step 7 — Update state and report

Update `.workflow/meta.json`:
- if current phase is earlier than `page_generated`, set `phase = "page_generated"`
- bump `updated_at`
- append history:
  ```json
  {
    "skill": "screenshot-to-page",
    "ran_at": "<now>",
    "inputs": {"screenshot": "screenshots/<file>", "route": "<route>"},
    "outputs": ["app/<route>/page.tsx"],
    "phase_before": "<prev>",
    "phase_after": "page_generated"
  }
  ```

Tell the user:
- Path to the new route in `app/` (relative).
- Components used (existing primitives + any custom ones added).
- Tokens referenced (prove the design system was applied, not bypassed).
- Things you couldn't replicate from the screenshot (e.g., specific photography, custom illustrations, pixel-perfect spacing) — flagged for hand-tuning.
- Next-step proposal: another `screenshot-to-page` run for the next page, or `module-add` to wire features behind these routes.

## Important constraints

- **Use only tokens that exist in DESIGN.md.** If you need a color/radius/spacing not in the spec, ask the user — they decide whether to add to DESIGN.md or accept a fallback.
- **Don't add new dependencies.** Whatever's in `app/package.json` is your kit. If a library's missing (e.g., a chart library for a dashboard screenshot), flag it in the report and let `module-add` handle it.
- **Don't break the build.** A page that doesn't compile is worse than no page.
- **Don't over-componentize.** A simple landing page in one `page.tsx` is fine. Don't split into 12 files just to "follow best practices" if there's no reuse.
- **Prefer plain JSX over abstractions.** Server actions, complex hooks, custom contexts are out of scope here — they belong to the feature implementation step, not to the visual scaffolding.
- **One screenshot, one route, one run.** If the user wants 4 routes, the orchestrator (or the user) invokes this skill 4 times. Don't try to do them in one shot.


## Folder structure rules (canonical)

When generating a route + components, follow the canonical structure (spec: `docs/superpowers/specs/2026-06-06-folder-structure-refactor.md`):

- **Default for new components**: `app/<route>/_components/<Name>.tsx` (L0 page-private).
- **Detect route group from path**: if the route is under `app/(app)/dashboard/`, components go in `app/(app)/dashboard/_components/`.
- **Never `components/site/`**: the scaffold no longer creates it. The site shell is in `components/shared/site/`, the theme in `components/theme/`, and other cross-route components in `components/shared/<dominio>/`.
- **Promotion on detect**: when this skill notices a repeated pattern from another route, suggest calling `promote-component` to lift it to L1 (group `_components/`) or L2 (`components/shared/<dominio>/`).
- **Co-location for compound components**: a compound (e.g. `<Card>` + `<Card.Header>`) lives in a single file until ~250 lines, then becomes a folder with `index.ts` barrel.
