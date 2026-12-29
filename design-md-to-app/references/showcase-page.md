# The `/showcase` page and the site-shell

Step 5 of `SKILL.md`. Read it before writing `/showcase`, the top navigation or the footer. The full HTML
pattern is in `showcase-template.md`.

It is not optional, not "nice to have", not skippable for time. The reason: without `/showcase` the user has no way to visually verify that the DESIGN.md tokens landed correctly in the running app. Every primitive that shadcn `add --all` installed is dark code unless `/showcase` proves it's themed. Skipping `/showcase` and declaring the scaffold "done" is a contract violation.

**The only valid skip** is **theme-only mode**, where the user explicitly opted out of any new pages — in that case the verification is a code review of the diff, not a visual check.

In full-scaffold mode (the default): generate `/showcase` (or `/design-system`).

#### Required structure (in this exact order)

The `/showcase` page is **not a free-form gallery**. It is a fixed sequence of sections, listed in `showcase-template.md`. Skipping a section, reordering them, or replacing them with shadcn primitives stripped of context is a contract violation.

**The structural template is non-negotiable.** Every showcase across every project must use the same skeleton — only the brand-specific contents inside change. See `references/showcase-template.md` for the full HTML pattern (vendored from airbnb-clone, aetherfield, devops-graphite, notarius-crm — four projects that converge on the same shape).

#### Site-shell (Step 5a, mandatory)

The `/showcase` page is wrapped in a **site-shell**, NOT in the app's internal AppShell:

```tsx
export default function Showcase() {
  return (
    <>
      <SiteTopNav />
      <main className="bg-surface text-on-surface">
        { the sections here }
      </main>
      <WordmarkFooter />
    </>
  );
}
```

The site-shell has two components, both **mandatory** and both written by this skill alongside `/showcase`:

**`<SiteTopNav>`** at `components/shared/site/site-top-nav.tsx`:
- Container `mx-auto max-w-[1280px] px-6 lg:px-12 h-14 flex items-center gap-8`.
- Brand on the left: small logo box (`size-7 rounded-md bg-primary text-surface`) with the project initial + project name in `text-sm font-semibold`.
- Nav links in the middle: 4–6 links to the project's main routes (`/`, `/showcase`, plus 2–4 product routes), `text-sm text-on-surface-variant hover:text-on-surface`.
- Right side: a secondary text link (sign in) + the project's primary CTA as a small `<Button>` named for what it does.
- **Every label is a message** (`getTranslations("SiteNav")`, en + it — golden rule 2) and `Link` comes from
  `@/i18n/navigation`; the project's name is a brand constant, not a message. Start from
  `references/site-top-nav.template.tsx`, which shows the keys for both locales.
- Background `bg-surface` with `border-b border-outline`.

**`<SiteFooter>`** at `components/shared/site/site-footer.tsx` (or `wordmark-footer.tsx` if the wordmark variant is chosen — see below):

The footer **must be DESIGN.md-faithful**. Hardcoding the same wordmark template for every project is a contract violation — Mastercard-style design systems describe a 4-column link grid with a conversational H2; minimal portfolio designs may want a one-line footer; editorial brands use the giant wordmark. **Read the DESIGN.md before writing the footer.**

#### Decision flow (mandatory in this order)

1. **Look in DESIGN.md for an explicit footer specification.** The likely sections are §4 Components → Footer, §Layout, §Footer (top-level), or a `components.footer` block in YAML frontmatter. If found, generate the footer described there — colors, padding, structure, copy patterns. **The DESIGN.md is the spec.**

2. **If the DESIGN.md describes a footer with named columns + conversational H2** (Mastercard pattern, common in institutional brands): generate a `SiteFooter` matching the spec — typically:
   - Background: the spec's stated footer color (often a dark warm-black, sometimes a lifted brand surface)
   - Layout: large left-aligned conversational H2 ("We're always here when you need us"-style), then a 4-column link grid below with uppercase muted column headers
   - Bottom row: copyright, legal links, optional country/language selector pill, social icons
   - **Skip the giant lowercase wordmark** unless the spec specifically asks for it

3. **If the DESIGN.md is silent on the footer, OR explicitly describes a wordmark/marquee footer**, default to the WordmarkFooter pattern below. Editorial / portfolio / brand-focused projects (Aetherfield, Notarius, Wisely-style) live here — a giant lowercase project name **is** the footer's identity.

4. **End with a legal row** whatever the pattern: `© {year} {name}`, the legal links and any regional note
   (hosting region, VAT number), as one translated message in `text-xs text-on-surface-variant`. **No generator
   signature.** This is the client's page; that the scaffold came from DESIGN.md is recorded in
   `_design-md-mapping.json` and visible on `/showcase`, which are ours.

#### WordmarkFooter pattern (the fallback)

When DESIGN.md is silent or asks for a wordmark, write `wordmark-footer.tsx`:

- Background: a soft branded surface — for projects with a brand banner color (Aetherfield lime, Notarius lavender), use it; otherwise `bg-background-primary` or equivalent tinted surface.
- Container `mx-auto max-w-[1280px] px-6 lg:px-12 pt-16 pb-10 space-y-10`.
- **Meta row** (top): the brand description on the left (1–2 sentences) + 2–3 columns of nav links on the right (a sentence-case column heading + 3 links each).
- **Wordmark** (middle, the load-bearing visual): the project name in lowercase on the scale's largest slots (`text-7xl sm:text-8xl lg:text-9xl`), color = primary, `leading-none`, `tracking-tighter`, `aria-hidden` (the name is already in the nav). It must span enough of the container width to BE the footer's identity, not garnish it.
- **Legal row** (bottom): step 4 above.
- Every string is a message (`getTranslations("SiteFooter")`); start from `references/wordmark-footer.template.tsx`.

Visual reference: see Aetherfield's giant "aetherfield" lime wordmark and Notarius's purple "notarius" wordmark on lavender — both sized to fill the container, both unmistakably the project's signature.

#### Why this order

Hardcoding wordmark for every project produces an identity mismatch on Mastercard-style designs (warm cream, 4-column institutional footer with "We're always here when you need us"). The wordmark is great for editorial brands; it's wrong for institutional / payments-network / corporate-brand designs. Always start from the DESIGN.md.

When in doubt: which specific brands does the DESIGN.md prose evoke? Aetherfield-style (warm/editorial/portfolio) → wordmark fits. Mastercard/IBM/Stripe/Apple-style (institutional/utility) → 4-column link grid fits. The skill's job is to read that signal and produce the right one.

#### Either way: site-shell is mandatory

Whatever footer pattern is chosen, the site-shell rule stands: every page wrapped in `<SiteTopNav>` + `<SiteFooter>` (or `<WordmarkFooter>`). A naked `<main>` is a contract violation regardless.

The site-shell is what makes the showcase **a complete document about the design system**. Without it the page reads as a free-floating gallery; with it the page reads as a real branded surface that proves the system works in shipping context.

#### The skeleton — every section follows this exact wrapper

```tsx
<section className="border-b border-outline">
  <div className="mx-auto max-w-[1280px] px-6 lg:px-12 py-20 space-y-10">
    <div className="space-y-3">
      <Eyebrow>{ section name uppercase }</Eyebrow>
      <h2 className="text-3xl">
        { brand-voice tagline, ends with period }
      </h2>
      <p className="text-base text-on-surface-variant">
        { 1–2 sentence description with token references in <code> chips }
      </p>
    </div>
    { section content }
  </div>
</section>
```

**The heading uses a token class, not `style={{ fontSize }}`.** Emit the type scale as theme tokens in
`@theme inline` (`shadcn-mapping.md` §Typography), then consume them: a scale that lives only in class strings
means that changing the display size is a search across every `text-[…]` literal.

The type **specimen** rows are the one exception, and they stay inline: a specimen renders the
literal spec because it is demonstrating the scale, not consuming it — the same reason a palette
swatch renders a literal colour. Everything else on the page consumes tokens like any other screen.

**Three rules that distinguish a real showcase from a generic one**:
1. **Every section is full-width with `border-b`**. The whole page is a vertical stack of bordered bands. Not a single container with everything inside.
2. **Every section has an Eyebrow** (small uppercase mono label) above the h2.
3. **Every h2 is 48px in the display font**, with a brand-voice tagline ending in a period. Generic titles like "Colors" or "Typography" go in the Eyebrow above; the h2 is "The palette." or "The voice." or "Quietly opinionated CRM for X."

#### The 9 sections (in order)

> Since 2026-10-09 the list of sections is the wider one in `showcase-template.md`, which covers every installed
> component. The nine below say how a band of that kind looks; they are not the whole page.

**1. Header — standalone, NOT wrapped in AppShell.**
Same wrapper, but `py-20` and the h1 is bigger (`72px / 80px / -0.02em / 600`). The Eyebrow says `<PROJECT NAME> design system` (e.g., `Notarius design system`, `Aetherfield design system`). The h1 is a brand-voice tagline ending with a period: `"Quietly opinionated CRM for notary studios."` / `"Aetherfield design tokens."` / `"Production: Healthy"`. Below: 1-paragraph description with `<code>` chips on `.workflow/DESIGN.md` and `design-md-to-app`. Last: a back-link to `/`.

**2. Colors — "color-as-card" with 3 lines of info.**
- Grid `grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4`.
- Each card: `h-32 rounded-md p-4 flex flex-col justify-between`. The swatch IS the background.
- **3 lines of content** (this is what distinguishes a real showcase from a chip+label gallery):
  - Top: hex in `font-mono text-[12px] opacity-80`
  - Bottom-top: token name `text-[14px] font-semibold`
  - Bottom-bottom: 1-line note explaining the role (`text-[12px] opacity-80`) — e.g., `"Brand purple — primary CTAs, active sidebar item"`
- All three lines use the on-color text variant — the swatch must be readable inside itself.

**3. Typography — ladder with spec-in-mono + DOMAIN-CONTEXTUAL samples.**
- Three-column grid `[140px_240px_1fr]` with `divide-y divide-outline`.
- Column 1: token name (regular weight, 14px).
- Column 2: spec in `text-[12px] tracking-wide uppercase font-mono text-on-surface-variant` — e.g., `"Inter · 32 / 40 · 600 · -0.01em"`.
- Column 3: sample rendered AT the actual size and weight via inline style.
- **Sample is real product copy.** Examples by domain:
  - Notary CRM: `"Compravendita immobile via Roma 12"`, `"P.IVA 01234567890 · 3 pratiche aperte"`
  - Airbnb: `"Hosted by Marco"`, `"$280 / night · 4.81 · 124 reviews"`
  - DevOps console: `"Production: Healthy"`, `"Last deployment 14 minutes ago — 240 tests passed"`
- This is the single most important rule. Generic samples ("Body 16 / 400 / body text") = useless showcase.

**4. Buttons — flex-wrap with DOMAIN-SPECIFIC copy, NOT card-per-variant.**
- A single `<div className="flex flex-wrap gap-4 items-center">`.
- Each `<Button>` has copy that comes from the actual product, not "Default" / "Secondary" / "Click me":
  - Notary: `"Nuova pratica"`, `"Filtra pratiche"`, `"Esporta CSV"`, `"Annulla pratica"`, `"Termini di servizio"`
  - Airbnb: `"Reserve"`, `"Become a host"`, `"View all wishlists"`, `"Cancel reservation"`
  - DevOps: `"Deploy to production"`, `"Cancel"`, `"Logs"`, `"View commit"`, `"Roll back"`
- Cover variants: default (primary CTA), outline, secondary, ghost, link, destructive, disabled. One per kind, in this exact order.
- **Do NOT make one card per variant.** That was a wrong interpretation. The reference projects all use a single flex-wrap.

**5. Cards & containers — product-level blocks that prove the system scales.**
- Grid `sm:grid-cols-2 lg:grid-cols-3 gap-6`.
- 3 cards, each demonstrating a different SURFACE LEVEL:
  - One **default surface card** showing a real product block with stats (e.g., a practice card with status badge + dl/dt list of metrics; a service health card; a listing card).
  - One **tinted accent card** (for Notarius `bg-background-primary`, for Aetherfield `bg-aether-surface-soft`) — used for callouts, pull-quotes, primary-emphasis information.
  - One **bright/contrast card** (for Notarius `bg-surface-bright`, for designs with multiple surfaces) — used for nested content or high-importance summaries.
- Each card has real-looking content with mono code chips for technical fields (versions, IDs, timestamps).

**6. Inputs & forms — labeled with uppercase mono, with one error state.**
- Grid `sm:grid-cols-2 gap-6 max-w-2xl`.
- Each label uses `text-[12px] font-medium tracking-wide uppercase text-on-surface-variant`.
- Inputs use the radius scale (`rounded-sm` on most systems = 4px).
- **Include exactly one input in error state** (red border + helper text in error color) so the spec's error-handling story is visible.
- Sample copy from the domain (e.g., `"Bianchi srl"`, `"VRDMRA80…"`, `"api-gateway"`, `"us-east-1"`).

**7. Badges — status pills that map 1:1 to product states.**
- Single `<div className="flex flex-wrap gap-3 items-center">`.
- Map each semantic color in the palette to a real product status badge:
  - For Notarius: `bg-success-weak text-success` for `Firmata`; `bg-alert-weak text-alert` for `In scadenza`; `bg-error-weak text-error` for `Errore validazione`; tinted-primary for `In corso`; outline for `Bozza`; on-surface for `Archiviata`.
  - For Airbnb: `Guest Favorite`, `New`, `Superhost`.
  - For DevOps: `healthy`, `building`, `degraded`.
- The badge copy is the literal status that ships in the app. Default/Secondary/Outline as 1–2 final fallbacks at the end.

**8. Radius scale + Spacing scale (two sub-sections).**
- **Radius**: `flex flex-wrap gap-6` of `size-24` squares with each radius applied + label.
- **Spacing**: `<ul className="space-y-3">` with rows `[name] [px] [horizontal bar]`. The bar is `h-3 bg-on-surface rounded-sm` and width = the actual spacing token. Visualizes the rhythm.

**9. Do's and Don'ts — VERBATIM from the DESIGN.md.**
- Two cards `grid sm:grid-cols-2 gap-6`, both `bg-surface-bright`.
- Left card: heading `DO` in `text-on-surface`, list of 3–4 do-rules from `## Do's and Don'ts` in DESIGN.md.
- Right card: heading `DON'T` in `text-on-surface`, list of 3–4 don't-rules.
- Use `<strong className="text-on-surface">` to highlight key terms (color names, tokens) inside the prose.

#### Footer

```tsx
<footer className="border-t border-outline">
  <div className="mx-auto max-w-[1280px] px-6 lg:px-12 py-10 text-center font-mono text-[12px] tracking-wide uppercase text-on-surface-variant">
    Generated from .workflow/DESIGN.md · See registry.json + .workflow/screenshots
  </div>
</footer>
```

#### Anti-patterns — do not produce

- ❌ Wrapping `/showcase` in the same `AppShell` used by the rest of the app. The showcase is a **document about the system**, not a route inside the app.
- ❌ Producing `/showcase` WITHOUT a site-shell (no `SiteTopNav`, no `SiteFooter` of any kind). The page must be branded top-and-bottom. A naked `<main>` is a contract violation.
- ❌ Using a 1-line minimal text footer when DESIGN.md describes either a wordmark OR a structured 4-column footer. Match what's specified.
- ❌ Writing the giant lowercase wordmark on a project where DESIGN.md describes an institutional 4-column link grid (Mastercard-style). The wordmark is for editorial brands; for institutional brands it reads as off-brand.
- ❌ Signing the client's footer with the generator ("Generated by design-md-to-app", a monospace version stamp). Provenance lives in `_design-md-mapping.json`; `check.py` counts it as `generator-watermark`.
- ❌ Hard-coding a label in the site shell, in any language. Nav, footer and error copy are messages (golden rule 2).
- ❌ Sections without `border-b` full-width wrapper. The whole page is a vertical stack of bordered bands.
- ❌ Sections without an Eyebrow above the h2.
- ❌ h2 at 28px or smaller. The h2 is **48px display**, always.
- ❌ Color swatches as `[icon-sized chip] [name + hex outside]`. Use color-as-card with 3 lines of info.
- ❌ Color cards with only 2 lines (hex + name). The note is mandatory.
- ❌ Typography samples that read "Body Medium — 16 / 400 / body text" or any other meta-description. Use real product copy.
- ❌ Buttons as one-card-per-variant. Use a single flex-wrap with domain-specific copy.
- ❌ Generic h1 like "Visual identity, applied" or "Showcase UI". Use a brand-voice tagline ending in a period.
- ❌ Skipping Spacing scale or Do's/Don'ts because "they take time". They take 5 minutes each and are required.
- ❌ Skipping the showcase entirely. **Mandatory in dev-flow mode.**
