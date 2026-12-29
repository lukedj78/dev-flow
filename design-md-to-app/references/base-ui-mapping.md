# DESIGN.md → Base UI mapping

> **Scope: the STANDALONE Base UI path** (`meta.json#stack.ui = "base-ui"`) — Base UI as a
> plain library, **no shadcn CLI, no `components.json`, no owned source**. This is NOT the
> same as running shadcn *on* Base UI primitives. If the user wants shadcn's component set +
> blocks built on Base UI, that is `ui = "shadcn"` + `ui_base = "base"` → use
> `shadcn-mapping.md`, not this file. Since shadcn CLI v4 added a Base UI base, most people
> who say "I want Base UI" actually want that; this standalone path is now the **narrower
> niche** for users who explicitly want a library-only setup with no CLI overhead. See
> `library-choice.md` for the disambiguation.

Base UI is the unstyled component library from the MUI team (formerly known as Base UI / MUI Base, relaunched as standalone in 2025). It ships **headless, accessible primitives** — you bring the styling, like Radix Primitives, but with a different API and a more focused component set.

**When to pick Base UI over shadcn vs MUI**:
- vs **shadcn**: similar philosophy (headless, you own the styles), but Base UI is a *real library* (installed as a dep) rather than copy-pasted source. You don't have to maintain CLI updates and `components.json`. Use Base UI when you want headless + library, with a slightly smaller surface (no `Calendar` or date picker yet; `Drawer` ships).
- vs **MUI**: Base UI has the same accessibility quality but **no** built-in look — the entire visual layer is yours. Use Base UI when you like MUI's a11y but want a *distinctive* visual identity that Material Design themes don't reach.

Base UI components are styled either with **Tailwind CSS** (recommended for this skill set, mirrors shadcn approach) or with the styling solution of your choice (CSS Modules, emotion, vanilla).

## Project setup

The recommended pairing in 2025+ is **Base UI + Tailwind v4** (same Tailwind config you'd use for shadcn).

### Next.js (App Router)

```bash
pnpm create next-app@latest <dir> --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-pnpm --turbopack --yes
cd <dir>
pnpm add @base-ui/react
```

That's the entire install. No CLI step, no `components.json`, no `--all` import — you `import` each component on demand from `@base-ui/react`.

### Theme provider — not needed

Base UI is **render-prop based**. Each component exposes "parts" (e.g. `<Dialog.Root>`, `<Dialog.Backdrop>`, `<Dialog.Popup>`) that you style individually. There is **no global `<ThemeProvider>`** — your Tailwind tokens drive every visual decision.

This means **the theme equation is identical to shadcn**: Tailwind tokens in `app/globals.css` (or `tailwind.config.js` for v3 holdouts).

## Token mapping — color

Base UI uses the same `:root` / `.dark` CSS variable pattern as shadcn. The DESIGN.md `colors` block translates 1:1 into CSS variables, then surfaced via `@theme inline {}` so Tailwind generates `bg-primary`, `text-foreground`, etc.

```css
/* app/globals.css */
@import "tailwindcss";

:root {
  --background: 0 0% 100%;
  --foreground: 240 10% 4%;
  --primary: 220 90% 56%;
  --primary-foreground: 0 0% 100%;
  --muted: 240 5% 96%;
  --muted-foreground: 240 4% 46%;
  --border: 240 5% 91%;
  --radius: 0.625rem;
}

.dark {
  --background: 240 10% 4%;
  --foreground: 0 0% 98%;
  --primary: 220 80% 65%;
  --primary-foreground: 240 10% 4%;
  --muted: 240 4% 16%;
  --muted-foreground: 240 5% 65%;
  --border: 240 4% 16%;
}

@theme inline {
  --color-background: hsl(var(--background));
  --color-foreground: hsl(var(--foreground));
  --color-primary: hsl(var(--primary));
  --color-primary-foreground: hsl(var(--primary-foreground));
  --color-muted: hsl(var(--muted));
  --color-muted-foreground: hsl(var(--muted-foreground));
  --color-border: hsl(var(--border));
  --radius-default: var(--radius);
}
```

Mapping from the DESIGN.md `colors:` block:

| DESIGN.md key | CSS variable | Tailwind class |
|---|---|---|
| `colors.primary` | `--primary` + `--primary-foreground` | `bg-primary` / `text-primary-foreground` |
| `colors.background` | `--background` + `--foreground` | `bg-background` / `text-foreground` |
| `colors.surface` (cards, popovers) | `--card` + `--card-foreground` | `bg-card` / `text-card-foreground` |
| `colors.muted` | `--muted` + `--muted-foreground` | `bg-muted` / `text-muted-foreground` |
| `colors.border` | `--border` | `border-border` |
| `colors.success` / `warning` / `danger` | `--success` / `--warning` / `--destructive` | semantic classes |

## Token mapping — typography

```css
@theme inline {
  --font-sans: "Inter", system-ui, sans-serif;
  --font-display: "Sora", "Inter", sans-serif;
  --font-mono: "JetBrains Mono", monospace;
}
```

Then `font-sans`, `font-display`, `font-mono` Tailwind classes are available. Load fonts via `next/font` (App Router) and pass the CSS variable to `<html className={...}>`.

## Component customization pattern

Base UI components are split into "parts". A Dialog looks like this:

```tsx
import { Dialog } from "@base-ui/react/dialog";   // `import * as Dialog` does not type-check: no `Root` on it

export function ConfirmDialog({ open, onClose, children }: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={onClose}>
      <Dialog.Portal>{/* required: without it Dialog.Popup throws "<Dialog.Portal> is missing" */}
        <Dialog.Backdrop className="fixed inset-0 bg-black/40 backdrop-blur-sm" />
        <Dialog.Popup className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-background p-6 shadow-xl">
          {children}
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
```

The skill should wrap commonly-used composites into `components/ui/*` files (`Button.tsx`, `Dialog.tsx`, `Popover.tsx`, etc.) so the rest of the app imports a single ergonomic primitive — same pattern as shadcn, but composed from Base UI primitives instead of generated source.

## Component coverage (re-read 2026-12-29 against `@base-ui/react@1.10.0`)

> ⚠️ **The package was renamed.** `@base-ui-components/react` is frozen at `1.0.0-rc.0`
> (2025-12-04, ~260k downloads a week); the live package is **`@base-ui/react`**, at `1.10.0`
> (2026-12-18). Anything installing the old name is installing a package that has
> not moved in eleven months. Read from the published tarball, not the docs site.
>
> `1.10.0` adds two **previews**: `ListboxPreview` (`/listbox`) and `PasswordFieldPreview`
> (`/password-field`). The `Preview` in the name is theirs: expect it to change. Three things this file used to say are no longer true, and they
> change what to reach for:
>
> - **`drawer` ships natively** — so `vaul` is no longer needed for a drawer on a Base UI project;
> - **`combobox` and `autocomplete` ship** — the `cmdk` slot;
> - **`otp-field` ships** — the `input-otp` slot.
>
> Still absent, so the fallback below stands: **`calendar` and `date-picker`.**

Base UI ships these primitives. Map each DESIGN.md component to one:

| DESIGN.md component | Base UI primitive | Notes |
|---|---|---|
| Button | `Button` (`@base-ui/react/button`) | Style with `cva` for variants; a raw `<button>` skips the primitive (golden rule 3) |
| Toggle | `Switch.Root` + `Switch.Thumb` / `Toggle` | `Toggle` is a single component, no `.Root` |
| Checkbox | `Checkbox.Root` | |
| Radio | `RadioGroup` + `Radio.Root` + `Radio.Indicator` | two imports: `/radio-group` and `/radio` |
| Select | `Select.Root` | |
| Dialog / Modal | `Dialog.Root` + `Dialog.Portal` + `Dialog.Backdrop` + `Dialog.Popup` | `Dialog.Portal` is required |
| Popover | `Popover.Root` | |
| Tooltip | `Tooltip.Root` | |
| Tabs | `Tabs.Root` + `Tabs.List` + `Tabs.Tab` + `Tabs.Panel` | |
| Accordion | `Accordion.Root` + `Accordion.Item` + `Accordion.Header` + `Accordion.Trigger` + `Accordion.Panel` | |
| Slider | `Slider.Root` | |
| Menu | `Menu.Root` / `ContextMenu.Root` | |
| Number input | `NumberField.Root` | |
| Form / field validation | `Form` + `Field.Root` + `Field.Label` + `Field.Control` + `Field.Error` | two imports: `/form` and `/field`; optional Zod / RHF on top |
| Toast | `Toast` — shadcn's **first-party Toast for Base UI** (since 2026-07: actions, status types, promises, stacking, swipe-dismiss). `sonner` still works if you prefer it. | `pnpm dlx shadcn@latest add toast` |
| Calendar / date picker | (still not in Base UI at `1.10.0`, 2026-12-29 — fall back to `react-day-picker`) | |
| Toggle group | `ToggleGroup` + `Toggle` | |
| Avatar | `Avatar.Root` + `Avatar.Image` + `Avatar.Fallback` | |

## `/showcase` page expectations

Same 9 sections as shadcn version. Compose using the table above + Tailwind for visuals.

## Anti-patterns to avoid

- ❌ Mixing Base UI and shadcn primitives in the same project. Either-or.
- ❌ Importing all of `@base-ui/react` upfront. Each primitive imports cleanly tree-shakes.
- ❌ Using Base UI's `Provider` (deprecated) — it does nothing; remove if you find it.
- ❌ Skipping the styling — Base UI without styles is a screenreader's dream and a user's nightmare.
- ❌ Using Base UI for design systems that match Material exactly — go MUI for that.

## When NOT to pick Base UI

- The project genuinely matches **Material Design** (banking, enterprise admin, Google ecosystem) → use MUI.
- The project needs a Calendar/Date Picker out of the box → use shadcn (has it) or pair Base UI with `react-day-picker`.
- The team strongly prefers copy-pasted source they can edit → use shadcn.
- The project uses CSS-in-JS already (emotion/styled-components) → Base UI works there too but loses the "Tailwind tokens stream into both" benefit.

## Sources

- https://base-ui.com — official docs
- https://github.com/mui/base-ui — repo
- DESIGN.md spec: see `references/spec.md`
