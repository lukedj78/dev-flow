# Mobile-first responsive

Step 4.9 of `SKILL.md`. Read it before writing the first layout, and again for the 375px check.

The DESIGN.md §Responsive Behavior (or equivalent prose section) is **not optional reading**. Every project ships with non-trivial mobile usage; a desktop-only scaffold is a half-shipped scaffold. Yet the failure mode is consistent: skills generate beautiful desktop layouts, then drop responsive concerns to "I'll add `lg:` modifiers later" — and "later" never happens.

This step pins **mobile-first** as the writing discipline, not as an afterthought.

#### The mobile-first writing discipline

For every component you author:

1. **Write the mobile layout first.** The base classes — no `sm:`, `md:`, `lg:`, `xl:` prefix — describe the mobile experience. THEN add desktop modifiers as overrides:
   ```tsx
   // Right: base = mobile, lg: = desktop override
   <div className="grid grid-cols-1 gap-6 lg:grid-cols-3 lg:gap-12">

   // Wrong: base = desktop, mobile is afterthought via override
   <div className="grid grid-cols-3 gap-12 sm:grid-cols-1 sm:gap-6">
   ```

2. **Read the DESIGN.md §Responsive Behavior table** and match its breakpoints. Most DESIGN.md files declare 3-4 breakpoints:
   - Mobile ≤ 767px
   - Tablet 768–1023px
   - Desktop ≥ 1024px
   - Wide ≥ 1440px (optional)

   Map them to Tailwind:
   - default (no prefix) → mobile (≤640)
   - `md:` → 768+ (tablet)
   - `lg:` → 1024+ (desktop)
   - `xl:` → 1280+ (wide)

   Don't invent custom breakpoints — Tailwind's defaults align with the typical DESIGN.md scale.

3. **Apply the DESIGN.md's collapsing strategy.** A typical DESIGN.md will say things like:
   - "Service grid: asymmetric constellation → 2-up → 1-up stack on mobile"
   - "Hero headline drops from 64px to ~40px on mobile"
   - "Footer 4 columns → 1 column accordion on mobile"
   - "Spacing compresses from 128px to 48px"
   - "Nav full pill → compact pill with hamburger"

   Each of these is a concrete Tailwind class set:
   - `hero h1`: `text-4xl lg:text-6xl` — the theme's `--text-*` slots, redefined from DESIGN.md (`shadcn-mapping.md` §Type scale tokens
     below), so "64px" is whatever slot DESIGN.md's display level landed on. Never an arbitrary `text-[…]` value
     or an inline `fontSize`: the project's design lint rejects both. Fit the headline to two lines at 390 px in the **longest**
     locale (`references/i18n-next-intl.md` §Headlines in every locale).
   - `service grid`: `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`
   - `section padding`: `py-12 lg:py-32`
   - `footer columns`: collapse to `<details>` accordion below `md:` OR stack vertically with `grid-cols-1 md:grid-cols-4`
   - `nav`: hide primary links below `md:`, show hamburger button instead

4. **Touch target minimums (WCAG 2.5.8)**: every interactive element ≥ 44×44px. Tailwind's `h-11` (44px) is the minimum for buttons and tap-friendly icons. Avoid `h-9` or `h-10` for primary tap targets on mobile.

5. **Hamburger nav** for any nav with 4+ primary links. The DESIGN.md typically describes "Mobile Nav: full-screen overlay with primary links stacked vertically" — implement that, don't just hide the links. Use shadcn's `Sheet` primitive for the slide-in panel.

6. **Mobile-only visual elements**: orbital arcs / decorative SVGs / asymmetric layouts often work only at desktop widths. The DESIGN.md will say so explicitly ("Orbital arcs are removed on mobile — they only work with asymmetric placement"). Hide them at small viewports with `hidden lg:block`.

#### The 375px verification (best-effort but mandatory to attempt)

Before declaring the scaffold done, **verify at 375px viewport** (iPhone SE / 12 mini width, the conservative lower bound):

1. **If a browser tool is available** (Playwright MCP, Chrome MCP, Claude_Preview, etc.):
   ```
   browser_resize(width: 375, height: 812)
   browser_navigate(url: "http://localhost:3000")
   browser_take_screenshot()
   ```
   Then visit `/`, `/showcase`, and 1–2 placeholder routes. **Measure before you look**: run the render probe on
   each, in both locales — it reports horizontal overflow with the culprit, headings over two lines, text hidden
   under reduced motion, fonts that never loaded, broken images and a sidebar covering the phone:

   ```bash
   node <skills>/app-verification/scripts/render_probe.mjs http://localhost:3000/en --widths 1440,390
   node <skills>/app-verification/scripts/render_probe.mjs http://localhost:3000/it --widths 1440,390
   ```

   Fix every FAIL, then spot-check what it cannot judge. A `layout-shift` finding means a skeleton or a late block
   is not the size of what replaces it: `references/skeleton-audit.md`.

   Then spot-check:
   - No horizontal scroll
   - All primary nav reachable (hamburger visible)
   - Hero headline fits two lines at 375 in the longer locale (the probe's `headline-lines`)
   - Cards stack vertically
   - Footer columns either accordion-collapse or stack 1-up
   - All buttons ≥ 44px height
   - Showcase 9-section structure intact, just narrower

2. **If no browser tool is available**: state explicitly in the hand-off:
   > ⚠ **Mobile verification pending**: I couldn't open a browser at 375px to verify the layout. Run `pnpm dev` and check `http://localhost:3000` in DevTools mobile emulation (375×812) before considering the scaffold done.

   And surface the same warning in the final summary.

3. **Do not** declare done from a desktop-only screenshot. "Mobile works" is not the same as "mobile compiles".

#### The mobile-first checklist (apply before moving to Step 5)

- [ ] DESIGN.md §Responsive Behavior section read and consumed
- [ ] All grids start `grid-cols-1` and add larger breakpoints as overrides
- [ ] All hero/section padding starts small and grows: `py-12 lg:py-24`
- [ ] All hero headlines step through the scale (`text-4xl lg:text-6xl`) and fit two lines at 390 px in every locale
- [ ] Touch targets ≥ 44×44px (`h-11` minimum on tappable elements)
- [ ] Nav with 4+ links uses hamburger pattern below `md:` (Sheet primitive)
- [ ] Decorative SVGs (orbital arcs, etc.) hidden below `lg:` if the design intent is asymmetric placement
- [ ] Footer collapses appropriately (accordion or vertical stack)
- [ ] Verified at 375px viewport (or stated as pending)

Skipping any of these = scaffold is desktop-only and the user has to fix it before shipping.
