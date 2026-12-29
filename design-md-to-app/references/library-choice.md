# Picking libraries — the UI system, then the per-task gaps

Two questions, two sections. **§1 (this one) chooses the UI system** — shadcn/ui vs Base UI vs MUI vs Coss — once per project. **§2 (*Per-task picks*, at the bottom) answers "I need a thing that does X"** after the scaffold exists: virtualization, drag and drop, animated numbers, OTP inputs.

The user picks. This file is for **how to suggest** before they do.

The three libraries solve overlapping problems with three different philosophies. The DESIGN.md usually contains enough hints to pick a strong default — but always frame it as a suggestion, not a decision.

## One-line mental model

- **shadcn/ui**: you own the source. Every component lives in `components/ui/` and you edit it. Tailwind-based. No runtime theming layer — CSS variables + utility classes. CLI-managed (`shadcn@latest add ...`).
- **Base UI**: headless React library (installed dep, not copy-pasted source). Same Tailwind philosophy as shadcn for styling, but no CLI — you `import` each primitive from `@base-ui/react` on demand. Same accessibility quality as MUI.
- **MUI** (Material UI): runtime themed library. The source stays in `node_modules`. Emotion-based. A single `theme` object propagates everywhere through `ThemeProvider`.

Practical implication:
- shadcn = max flexibility (own the code) + ongoing source maintenance.
- Base UI = shadcn-like flexibility (headless + Tailwind) without source maintenance (it's a library).
- MUI = "good enough Material defaults" fast, resists deep customization unless disciplined with overrides.

## Strong signals for shadcn

Pick shadcn when the DESIGN.md shows any of:

- **Custom visual language** that's unlike Material: glassmorphism, brutalism, neumorphism, editorial, retro, cyberpunk, hand-drawn, etc.
- **Many invented component names** (`card-glass-level-2`, `badge-celestial`, `hero-headline`) — these will need source-level work, easier when you own the file.
- **Distinctive typography** with non-standard hierarchies (e.g. `headline-xl` 72px+, monumental display sizes) — Tailwind's per-size config is a cleaner fit than MUI's variant system.
- **Tailwind already in the project** or any mention of utility-first CSS.
- **Need for fine-grained light/dark or themed surfaces** — CSS variables + Tailwind opacity modifiers are very flexible here.
- The user says "I want to ship fast and customize later" with a custom-looking design.
- The user wants to **inspect, copy, and modify** UI source on a per-component basis (shadcn ships source you can edit; Base UI doesn't).

## Strong signals for Base UI

Pick Base UI when the DESIGN.md shows any of:

- **Headless + Tailwind philosophy preferred** (same as shadcn), BUT the user does NOT want to maintain copy-pasted source — they want a library they can `pnpm update` and not think about.
- **Strong accessibility requirements** (WCAG AA+, screenreader-first, keyboard navigation rigor) — Base UI inherits MUI team's a11y track record without Material's visual baggage.
- **Modest component surface** suffices: the DESIGN.md uses Buttons, Dialogs, Popovers, Tabs, Forms — none of the things Base UI hasn't shipped yet (**re-read 2026-12-29 against `@base-ui/react@1.10.0`** — note the package rename from `@base-ui-components/react`, which is frozen at `1.0.0-rc.0`: Calendar and DatePicker are still absent, but **Drawer now ships**, as do Combobox, Autocomplete and OTP field; Listbox and Password Field are there as previews, exported as `ListboxPreview` / `PasswordFieldPreview`).
- The user has tried shadcn before and found CLI updates / `components.json` maintenance friction.
- **Tree-shake matters** — Base UI imports cleanly per-primitive; shadcn ships everything you `add --all` (negligible for most apps, mentionable for embedded / kiosks).
- **The project is part of an MUI shop** but the new app's visual identity wants to escape Material — Base UI is the smooth migration path because the headless layer is the same team.

## Strong signals for MUI

Pick MUI when the DESIGN.md shows any of:

- **Material Design heritage**: the `colors` block uses Material 3 token names (`surface-container-high`, `on-secondary-container`, `inverse-primary`) AND the visual identity is essentially Material — that's a strong "this design was authored against Material 3, ride that wave."
- **Dashboard / data-heavy / enterprise CRUD**: lots of tables, dialogs, drawers, autocomplete, date pickers, complex form controls — MUI ships these out of the box and well-tested. Building them in shadcn means installing 20 separate primitives.
- **Built-in component breadth matters more than visual distinctiveness**: the user wants "professional, gets out of the way" rather than "make it look unique."
- **The user already uses MUI in adjacent projects** and wants consistency.

## Strong signals for UI SDK (`ui="ui-sdk"`)

⚠️ **Beta, and never the default.** `@ui-sdk/core@0.1.0-beta.1` was first published **2026-11-12** (`0.1.0-beta.26`, checked 2026-12-29, still no stable release)
under Vercel's public-beta terms, which reserve API changes; three of its most interesting APIs — the
`agent` key, `createHistory`, `stageChanges` — are marked experimental. Two signals earn it. Without
one of them the answer is `"shadcn"`, and say so.

**1. The product must run on more than one framework.** It is the only option here that ships the same
parts in **React, Vue, Svelte, Solid and Web Components** from one primitive definition. A design
system that has to serve a Next app and a Nuxt app is the case; one React app is not.

**2. 🔴 An agent drives the interface.** This is the signal that matters for our portfolio, and it is
not about the catalogue. A domain component built on shadcn is markup: an agent has to click it
through the accessibility tree, and giving it a tool means writing one. A component built with
`definePrimitive` **joins the agent bridge on one line** —

```ts
agent: { actions: ["rate"] },
```

— and from there `agent.snapshot()` lists it, `agent.act()` calls it, `data-agent-confirm` / `-secret`
/ `-hidden` govern it, and its change callbacks receive `source: "agent"`. Their docs put it plainly:
*"an app that installs your rating from npm creates the bridge, renders `<Rating>`, and its agent can
rate, **with no tool or schema to write**."* On a project with an eve agent that is the difference
between a UI the agent can operate and one it cannot.

Their own benchmark, three-run medians on one settings-screen task through Claude Code, measures the
same thing from the other end: **59% fewer tool calls, 76% fewer tokens, 68% cheaper** than Base UI
with browser tools — with a control group (the same ui-sdk screen driven by browser tools cost about
what the others did, so the delta is the bridge, not the library). ⚠️ Read from their repo, not run by
us; it is reproducible at `benchmarks/agent`.

### What it is not a signal for

- **A component shadcn lacks.** Measured 2026-11-17 against the shadcn registry's 65 `registry:ui`
  items: **35 overlap**, 20 are ui-sdk's alone and 30 are shadcn's alone — and the two exclusive
  columns are categorically different. ui-sdk's 20 are interaction-heavy (date picker, color picker,
  tree, toolbar, cropper, token input); shadcn's 30 are presentational (badge, card, skeleton, alert,
  empty) plus our chat surface. **shadcn ships what things look like; ui-sdk ships what they do.** One
  missing control is not a reason to change the whole library — compose it, or take the specialist pick
  from the table at the end of this file.
- **Nicer behaviour on its own.** `@dnd-kit/core` already answers reorder and kanban keyboard-first,
  and it has years of use behind it. Swapping a working pick for a five-day-old one is not an upgrade.

### If it is chosen

(shadcn CLI ≥ 4.24.0 can also build its own components on UI SDK, `init --base ui-sdk`: a different thing, not
offered here while UI SDK is in beta.) `stack.ui = "ui-sdk"`, and then: no CLI and no copied kit, so `components/ui/` holds **your**
compositions and the headless base is an import, exactly as for `"base-ui"` standalone. DESIGN.md
still commands — `web.css` is an optional default look, and the rule is *you bring the styles*.
`@layer ui-sdk;` goes at the top of the global stylesheet, **above** `@import "tailwindcss"`.
Read `design-md-to-app/references/ui-sdk-mapping.md` before scaffolding.

🔴 **And the one security rule, which is not optional**: `createAgent`'s `allow` callback is **UI
policy, not an access control**. It runs in the client; the Server Action still checks the session and
the tenant, exactly as for a feature flag. `app-security/references/review.md` carries it.

## If shadcn: which primitive base — Base UI / Radix / React Aria (`--base`)

shadcn CLI v4 builds its components on **Base UI, Radix, or React Aria** primitives. After the user picks shadcn, ask the follow-up and record it as `stack.ui_base` (`"base"` | `"radix"` | `"aria"`). The component API and the blocks (login, sidebar, dashboard, …) are identical across all — only the underlying primitive library changes, and `shadcn add` pulls the matching variant.

- **Base UI** (default since 2026-07): shadcn's default for new projects — the MUI team's headless primitives, best-in-class a11y, full component + block coverage. Pick it unless there's a reason not to.
- **Radix**: the long-standing shadcn base, still fully supported. Pick it for existing Radix-specific code/presets or a preference for its ecosystem.
- **React Aria** (`--base aria`, first-class since 2026-07): Adobe's a11y-first primitives. Pick it when standardizing on React Aria / Adobe interaction patterns.

How to phrase it:

> Hai scelto shadcn. Lo costruiamo su **Base UI** (default, a11y del team MUI), **Radix** (la base storica) o **React Aria** (primitivi a11y-first di Adobe)? I componenti e i blocchi sono identici nei tre casi.

### Don't confuse the two "Base UI" options

There are two distinct ways "Base UI" appears, and they are NOT the same:

| Choice | meta.json | What you get |
|---|---|---|
| **shadcn on Base UI** | `ui="shadcn"` + `ui_base="base"` | shadcn's component set + blocks + owned source, on Base UI primitives. **Usually the better way** to get "shadcn philosophy on Base UI". |
| **Standalone Base UI** | `ui="base-ui"` | Headless Base UI library, no shadcn CLI, you import primitives directly (`@base-ui/react`). Pick only when the user explicitly wants no shadcn CLI / `components.json`. |

When a user says "I want Base UI", clarify which they mean — most people who like shadcn but want Base UI primitives want the **first** option now.

## When it's a coin flip

If the DESIGN.md is moderately custom + moderately broad:

- Default to **shadcn** if the user is solo / small team and wants to iterate on look (and edit source).
- Default to **Base UI** if the user wants the same flexibility without owning the source forever (library install, normal `pnpm update`).
- Default to **MUI** if the user is in a team where multiple people will theme the app and a single source of truth (`theme.ts`) helps coordination, OR the design is already Material.

## How to phrase the suggestion

Keep it tight. Two lines, with explicit "if not, try X" fallback to one of the other two:

> **Suggerisco shadcn/ui.** Il DESIGN.md descrive vetro/glassmorphism e usa molti nomi custom (`card-glass-level-2`, `badge-celestial`) — modificare il sorgente è la via più diretta. Se preferisci una libreria senza source-maintenance, Base UI è equivalente con `pnpm add @base-ui/react`. Dimmi.

Or:

> **Suggerisco Base UI.** Il design è custom (Tailwind tokens chiari, look distintivo) ma vuoi una libreria che si aggiorna sola — Base UI è shadcn-philosophy senza il CLI overhead. shadcn rimane valido se preferisci copy-pasted source, MUI se il design fosse stato Material.

Or:

> **Suggerisco MUI.** I tuoi token sono Material 3 puro (`surface-container-*`, `inverse-on-surface`) e il prodotto sembra una dashboard — la libreria già copre il 90% di quello che ti serve. shadcn o Base UI rimangono validi se vuoi più libertà visiva.

Then accept whatever the user picks without arguing.

## Dealbreakers (rare, but worth flagging)

- **Server Components everywhere**: shadcn integrates more naturally with React Server Components since most of its primitives are stateless. MUI works but needs the `AppRouterCacheProvider` setup and most components effectively become client. If the user is building a content-heavy site (docs, marketing) where SSR/RSC is critical, lean shadcn.
- **No Tailwind, refuses to add it**: shadcn is off the table. MUI it is.

## The short heuristics (asked in Step 2 of `SKILL.md`)

Not recorded yet: ask the user once, **shadcn/ui, Base UI, MUI, or Coss/UI?**, with a recommendation based on this file. Common heuristics:

- Highly custom visual identity (glassmorphism, brutalist, editorial, distinctive shapes) + user wants to edit source → **shadcn**.
- Same custom-Tailwind philosophy as shadcn but the user prefers a library they can `pnpm update` (no CLI / `components.json` overhead) → **Base UI**.
- Material-leaning, dashboard, enterprise CRUD, lots of data tables / dialogs out of the box → **MUI**.
- Tailwind already in use, or the user wants utility-first → **shadcn** or **Base UI** (toss-up; Base UI for less source-maintenance, shadcn for max control).
- Heavy Material Icons / Material Design heritage → **MUI**.
- Best accessibility track record without Material visuals → **Base UI** (same MUI team, headless).
- Wants the **Cal.com design system** / an AI-first, MCP-friendly copy-paste kit on Base UI, and Tailwind v4 is acceptable → **Coss/UI** (`stack.ui = "coss"`).

---

# Per-task picks — a different axis from the one above

Everything above chooses the **UI system** (one decision, recorded in `meta.json#stack.ui`). This
section answers the other question, which comes up repeatedly after the scaffold exists: *"I need a
thing that does X — what do I install?"* Both are "pick a library", and conflating them is how a
project ends up with a hand-rolled toast next to shadcn.

**The rule that comes first: check `package.json`.** If the project already has one of these, use it.
If it has a competitor (`react-window` where this table says Virtuoso), **say so and leave it** — do
not churn a dependency nobody asked you to churn.

**Where we already have a pick, it stands.** The shadcn component set covers dialogs, popovers, menus,
selects, command (cmdk), charts (recharts) and toasts (Sonner) — reach for the primitive the project
already owns before installing anything (golden rule 3). `cn` is our `clsx` + `tailwind-merge`
replacement, adopted 2026-09-02 across the fleet; `cva` for variant-shaped components; `zustand` for
global state (`state-discipline` owns when that is warranted); `next-themes` for dark mode.

**These four are the gaps** — tasks that recur and where we had never made a pick, so each one got
hand-rolled or improvised. Verified on npm 2026-10-04, versions re-checked 2026-12-29, all MIT:

| Task | Pick | Version | Why this one |
|---|---|---|---|
| **Virtualization** — a long list or a large table | [`react-virtuoso`](https://virtuoso.dev) | 4.18.28 | Handles variable-height rows without measuring them yourself, which is the thing `react-window` makes you do. Reach for it **before** pagination hacks; `write-tests/references/worst-case-data.md` treats 1,000 unpaginated rows as a break. |
| **Drag and drop** — reorder, kanban, drop zones | [`@dnd-kit/core`](https://dndkit.com) | 6.3.1 | Keyboard-accessible and screen-reader-aware out of the box, which a mouse-only implementation never is — that makes it a `shadscan` concern as well as a convenience. (`@dnd-kit/react` exists at 0.5.4; stay on core until it is 1.x.) |
| **Animated numbers** — counters, prices, stats | [`@number-flow/react`](https://number-flow.barvian.me) | 0.6.2 | Digit-level transitions. The hand-rolled version re-renders the text, which jitters; `tabular-nums` fixes the alignment but not the change. Pre-1.0 — pin it. |
| **OTP / verification-code inputs** | [`input-otp`](https://input-otp.dev) | 1.5.0 | The one-box-per-digit input with paste, autofill and `inputmode` handled. shadcn's own `input-otp` component wraps this package, so if the project has shadcn, `shadcn add input-otp` is the install. |

Two more worth knowing by name rather than installing on sight: **Satori** (HTML/CSS → SVG/PNG, which
is what `next/og` is built on — and the subject of a critical RCE in September 2026, see the contract's
`nextjs_version` section) and **shiki** for syntax highlighting, which `chat-and-typeset.md` already
reaches for through `react-shiki`.

**When the task is not in this table**, say so explicitly and recommend from general knowledge — but
say you have left the curated set, so the next person knows the pick was not vetted.

*Source: the per-task half of [emilkowalski/skills](https://github.com/emilkowalski/skills)'s
`pick-ui-library` (MIT), filtered against what we already decided. Our `cn` pick is **newer** than
theirs, which still names `clsx` + `tailwind-merge` — a reminder that a curated list is a snapshot.
`dev-flow/references/resources.md` has the row.*
