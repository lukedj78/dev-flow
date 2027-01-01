# Placeholder routes for the declared navigation

Step 4.5 of `SKILL.md`. Read it when the DESIGN.md, the screenshots or the PRD show a navigation.

If the DESIGN.md, the source Figma screenshots, or the PRD describes a primary navigation (sidebar / topbar / nav menu) with N items, **every navigable item must resolve to a real route** in the scaffold. A nav that points to `<Link href="/clienti">` and that link goes to `/_not-found` is a worse first impression than no nav at all — it makes the user think the app is broken.

This step is **mandatory in dev-flow mode** when a navigation is detected. It is independent of `screenshot-to-page`: that skill builds **one** rich page from a single screenshot. This step builds **stub** pages for the remaining nav items so nothing 404s.

#### Detection

Look for navigation declarations in this order:

1. The **first screenshot** in `.workflow/screenshots/` (typically the dashboard / home) usually shows the primary nav. Identify the items visually.
2. The DESIGN.md `## Components` section, if it documents nav items.
3. The PRD's user stories, which often imply navigation (e.g., "as a user I want to see /clienti, /pratiche, /scadenze").
4. If unclear, **ask the user once**: "Quali voci di navigazione iniziali devo creare come placeholder? (es. /clienti, /pratiche, /scadenze, /impostazioni)".

#### What to write

For each nav item that is **not** the primary screen (which `screenshot-to-page` will build properly), generate a stub at the canonical path:

- `<project-root>/app/<slug>/page.tsx`

The stub:

- Renders inside the same `<AppShell>` (or layout component) used by the home page, so the sidebar + topbar are consistent.
- Sets `active="/<slug>"` so the sidebar item highlights correctly.
- Shows a **"empty-state" card**: an icon (relevant to the section), the route name as title, a 1-sentence description of what the page will eventually do, and a CTA button (no-op for now).
- Optionally: a **"Task pianificati"** list inside the empty state, pulled from `tasks.md` for that user story (e.g., for `/clienti`, list the 3 tasks tagged with the relevant user story). This makes the placeholder useful — the user sees what's coming.
- Does **not** include real data, real forms, or any business logic.
- The icon here is a **UI icon** (`stack.icon_library`), not an illustration. A hand-drawn illustration is a *stylistic commitment* — only if DESIGN.md's visual language admits it, only at emotional moments (first-run empty state, onboarding, 404), and only a handful per product. See `references/illustrations.md` (Koboyo, `stack.illustrations` — default `null`); when in doubt, type and spacing beat borrowed art.

#### Reusable placeholder component

Generate a single `<PlaceholderPage>` component that all stubs use, so:
- The visual consistency is automatic.
- Removing a stub later (when the real page lands) is replacing one file, not refactoring.
- The component itself becomes a shadcn-themed example that proves the design system works on a non-trivial layout.

#### What this step is NOT

- **Not feature implementation.** Stubs are visual scaffolding. Real CRUD lives in tasks owned by the user (or by `screenshot-to-page` when a screenshot becomes available).
- **Not a substitute for `screenshot-to-page`.** When the user has a screenshot for `/clienti`, `screenshot-to-page` replaces the stub with the real page.
- **Not for "every imaginable route".** Only for items declared in nav. A page like `/admin/users/new` is too deep — it's a feature task, not a top-level nav stub.

**With approved wireframes, say that they are stubs**: a route with a page counts as a built screen, and its comparison with the board is asked for. Write "placeholder" in each stub (the
component's name is enough) and, once the issues exist, `dev-flow/scripts/board_check.py unbuilt <root> --screens <IDS> --issue <N>`.

After writing stubs: rerun `pnpm run build` to confirm everything still compiles.
