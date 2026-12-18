# The motion library — tokenized, tiered, reduced-motion-safe

Our curated set of production micro-interactions (inspired by [transitions.dev](https://transitions.dev/), rebuilt token-driven for Next.js 16 + Tailwind v4 + `tw-animate-css` + Motion). Each entry lists its **tier** (cheapest engine that does the job — see SKILL.md ladder), the **tokens** it uses, a **snippet**, and its **`prefers-reduced-motion` fallback**. Add new entries to `lib/motion/transitions.ts` as *tokenized* variants — never inline a magic number.

> **Version note, 2026-12-18: `motion@15` (15.0.0 on npm 2026-12-04, now `15.0.3`) is a major with
> behaviour changes, read from its `CHANGELOG.md` and its own `dist`.** The public API is the same — every
> import in this file, `motion/react-animate-view` included, still resolves — but four things move under
> code that does not change:
> - **"Adaptive acceleration": `x` / `y` / `scale` / `rotate` can now run on the compositor** — see the
>   callout below, which was true through 14.x and is not on 15.
> - **`opacity: 0` on mount is rendered as `0.001`.** A test that asserts `opacity: 0` on an element
>   Motion mounted breaks; assert visibility another way.
> - **`AnimatePresence` sets `inert` on exiting elements.** Good for focus and screen readers; a test
>   that clicks or focuses an element mid-exit now fails, as it should.
> - **SVG values (`cx`, `r`, `strokeWidth`, …) are written as styles, not attributes**, and **`layout`
>   and `drag` load on demand** (~30 % smaller initial bundle). A selector or snapshot on SVG
>   attributes changes.
> Peer range is still `react ^18 || ^19`.
>
> *Earlier, 2026-10-03:* `motion@14.0.0` (2026-10-02) only removed internal APIs that `13.5.1` had
> restored for `framer-motion` 13.0–13.4 and pinned the internal `framer-motion` / `motion-dom` /
> `motion-utils` dependencies. Two late-13 additions still worth knowing: `spring` accepts a
> **negative `bounce`** (`0` to `-1`) for overdamped springs (13.5.0), and `scroll`/`useScroll` moved
> **all** `offset` animations back to the main thread (13.5.0) after hardware-accelerating them via
> `ViewTimeline` in 13.4.7 — so a scroll-offset performance claim read anywhere older than 13.5.0 is
> wrong in both directions.

> **⚠️ Motion's `x` / `y` / `scale` shorthands: not hardware-accelerated through 14.x, accelerated
> by default on 15 — with conditions. Verified in the source both times, not taken on trust.** The
> original claim comes from `emilkowalski/skills`; it was checked against `motion@14.0.0`'s `dist` per
> `before-you-build.md` §Shipped source outranks the prose, and re-checked on 2026-12-18 against
> `motion-dom@14.14.0` and `motion-dom@15.0.3`.
>
> **Through 14.x** the WAAPI gate was this set, and `x`, `y`, `scale`, `rotate` were not in it — only
> the literal `"transform"` was. So `animate={{ x: 100 }}` ran on the main thread through rAF, dropping
> frames while the page loads, scripts or paints; `animate={{ transform: "translateX(100px)" }}` did not.
>
> ```js
> /** A list of values that can be hardware-accelerated. */  // 14.14.0 and 15.0.3
> const acceleratedValues = new Set(["opacity", "clipPath", "filter", "transform"]);
> ```
>
> **On 15** the independent transforms are composed into one `transform` WAAPI animation per element
> (`animation/waapi/transforms/TransformAnimation.mjs`, `getTransformComposition`), on these conditions,
> all read from the source:
> - the element is an **`HTMLElement`** (SVG still never accelerates), and the browser has WAAPI and
>   `linear()` easing;
> - no literal `transform` style and no `pathRotation` on the element, and **no layout animation
>   projecting it** (layout writes `transform` every frame);
> - **no `onUpdate`, `transformTemplate`, inertia or custom mixer** — each keeps the group on the main thread;
> - and it is *adaptive*: while too many elements repaint from main-thread styles, Motion may **hold**
>   transforms on the main thread and moves them back to the compositor when other scripts make frames
>   long (`transforms/groups.mjs`). Scrubbing and drag stay on the main thread.
>
> `backgroundColor` is **no longer** accelerable — it was in the set at 14.0.0 and is gone by 14.14.0 (WAAPI mixes colours in sRGB and Motion's JS in
> linear space, so an interruption would jump).
>
> So: **on 15, keep the shorthand** — it is now the accelerated path — and drop `onUpdate` /
> `transformTemplate` on anything that animates while the page is busy. **On 14 or older**, write the
> full transform string for motion that must survive a busy main thread. Either way, a layout
> animation (`layout`, `layoutId`) is main-thread work: that is the Vercel tab-indicator case in
> `animation-standards.md`.

## The token → CSS-var bridge (Setup writes this)

`lib/motion/tokens.ts` (see SKILL.md) is the TS source of truth. Setup also emits matching CSS variables into the global stylesheet so Tailwind arbitraries and hand-written CSS read `var(--motion-*)` instead of literals:

```css
/* app/globals.css */
:root {
  --motion-duration-fast: 120ms;  --motion-duration-base: 200ms;  --motion-duration-slow: 320ms;
  --motion-ease-standard: cubic-bezier(0.2, 0, 0, 1);
  --motion-ease-emphasized: cubic-bezier(0.3, 0, 0, 1);
  --motion-ease-exit: cubic-bezier(0.4, 0, 1, 1);
  --motion-distance-md: 8px;
}
/* Global reduced-motion guard — the floor, not a substitute for per-effect fallbacks. */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important; animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important; scroll-behavior: auto !important;
  }
}
```

`tw-animate-css` exposes its own `--tw-duration`/`--tw-ease`; point them at the tokens in the Tailwind layer so `animate-in`/`fade-in` inherit the system's timing.

---

## Enter / exit (Tier 0)

### fade-in / fade-up on mount
Tokens: `duration.base`, `ease.standard`, `distance.md`. Engine: `tw-animate-css`.
```tsx
<div className="animate-in fade-in slide-in-from-bottom-2 duration-[var(--motion-duration-base)] ease-[var(--motion-ease-standard)] motion-reduce:animate-none">
```
Reduced-motion: `motion-reduce:animate-none` (content appears instantly, no slide).

### staggered reveal of N items
Tokens: `duration.base`. Engine: CSS `animationDelay` (Tier 0, no JS — reuses the anti-slop stagger rule).
```tsx
{items.map((it, i) => (
  <li key={it.id}
      className="animate-in fade-in slide-in-from-bottom-2 fill-mode-both motion-reduce:animate-none"
      style={{ animationDelay: `calc(${i} * 60ms)`, animationDuration: "var(--motion-duration-base)" }}>
```
Reduced-motion: `motion-reduce:animate-none` drops both the fade delay and the slide.

### exit (unmount) — pair with a presence wrapper
Tier 0 handles enter; a clean **exit** needs presence tracking. Tier 2 (View Transitions) for same-doc swaps, or Tier 3 `<AnimatePresence>` when already on Motion. Don't add Motion solely for an exit fade — a CSS `data-[state=closed]:` variant on a Radix/Base-UI primitive (below) covers most.

## Toggle / open-close (Tier 0–1)

Most toggles ride the underlying primitive's `data-[state]` attribute (Radix/Base UI/shadcn) — no JS beyond the primitive.

### modal / dialog open-close
Tokens: `duration.base`/`ease.standard` (in), `duration.fast`/`ease.exit` (out). Engine: Tailwind `data-[state]` variants.
```tsx
// content
className="data-[state=open]:animate-in data-[state=open]:fade-in data-[state=open]:zoom-in-95
           data-[state=closed]:animate-out data-[state=closed]:fade-out data-[state=closed]:zoom-out-95
           duration-[var(--motion-duration-base)] motion-reduce:data-[state=open]:zoom-in-100"
// overlay: fade only
```
Reduced-motion: keep the fade, drop the zoom (`zoom-in-100`).

### dropdown / popover / tooltip
Same `data-[state]` pattern with `slide-in-from-top-1` keyed to `side`. Tooltip: `duration.fast`. Reduced-motion: fade-only.

### accordion / collapsible
Tokens: `duration.base`, `ease.standard`. Engine: CSS grid-rows or the primitive's `--radix-accordion-content-height`.
```tsx
className="data-[state=open]:animate-accordion-down data-[state=closed]:animate-accordion-up motion-reduce:transition-none"
```
Reduced-motion: instant show/hide.

### toast open-close
`slide-in-from-right-full` (in, `ease.standard`) / `slide-out-to-right-full` (out, `ease.exit`). Reduced-motion: fade-only.

### panel / drawer reveal
`translate-x` via `data-[state]`, `duration.slow`, `ease.emphasized`. Animate `transform`, never `width`.

## Hover (Tier 0–1)

### lift
Tokens: `duration.fast`, `ease.standard`. `transition-transform` on transform only.
```tsx
className="transition-transform duration-[var(--motion-duration-fast)] ease-[var(--motion-ease-standard)]
           hover:-translate-y-0.5 active:translate-y-0 motion-reduce:transition-none motion-reduce:hover:translate-y-0"
```

### 3D tilt (pointer-follow)
**Tier 3** — needs pointer math. Route to `module-add motion`; use `useMotionValue` + `useTransform`, `spring.snappy`. Reduced-motion: `useReducedMotion()` → return the static card. Don't ship tilt at Tier 0.

### avatar-group / card-stack hover spread
Tier 1 CSS: sibling `hover:` translate with a per-index `--i` custom property; `duration.fast`. Reduced-motion: `transition-none`.

## Feedback (Tier 1)

### success check draw
Tokens: `duration.slow`, `ease.emphasized`. Engine: CSS `stroke-dashoffset` keyframe on the SVG path.
```css
@keyframes check-draw { from { stroke-dashoffset: 24 } to { stroke-dashoffset: 0 } }
.check-draw { animation: check-draw var(--motion-duration-slow) var(--motion-ease-emphasized) forwards; }
@media (prefers-reduced-motion: reduce) { .check-draw { animation: none; stroke-dashoffset: 0 } }
```

### error shake
Tokens: `duration.base`, `ease.standard`. `@keyframes` on `translateX` (±`distance.md`), 3 cycles. Reduced-motion: no shake, show the error color/text only.

### number pop / count roll
Tier 1 (scale keyframe on change) or Tier 3 for a rolling odometer. Reduced-motion: set final value instantly.

### skeleton pulse
Tier 0 — content-shaped `<Skeleton>` (per anti-slop rule 9) with Tailwind's core **`animate-pulse`**, opacity only. ⚠️ `tw-animate-css` ships **no shimmer utility** (its only ready-made animations are accordion/collapsible/caret-blink — see `references/tw-animate-css.md`). **No sweeping gradient shimmer by default:** it is a decorative gradient, which anti-slop rule 11 bans; only a DESIGN.md that specifies one gets it, as a Tier-1 `@keyframes` on `transform: translateX()` over the overlay, never `background-position`. Reduced-motion: static muted block.

## Layout (Tier 2–3)

### card resize / list reorder / shared-element
Tier 2 (**View Transitions API**) for same-document DOM changes without React overhead; Tier 3 (`layout` / `layoutId` in Motion) when already on Motion and you need spring. Never animate `width`/`height` by hand. ⚠️ **Not `layoutId` for anything that moves during a route change** — a nav or tab indicator plays while the next page loads, and a JS-driven layout animation on a busy main thread stutters (Vercel's dashboard tab indicator; `animation-standards.md` §Frame budget): use CSS or a View Transition there.
```tsx
// Tier 2 — same-doc swap
document.startViewTransition?.(() => flushSync(() => setState(next)));
```
Reduced-motion: guard with `if (!matchMedia("(prefers-reduced-motion: reduce)").matches)` — else swap instantly.

**Sitting on the Tier-2/Tier-3 seam: Motion's `animateView`** (graduated from Motion+ into the main library in 12.41.0; confirmed present at **`motion@13.1.1`** — reached through two `export *` hops, `motion` → `framer-motion/dom` → **`motion-dom`**, which is where the declaration actually lives, so grepping the `motion` tarball alone finds nothing but the browser bundle). `animateView(update, options?)` returns a builder whose full method set at 13.1.1 is `.add()`, `.crop()`,
`.group()`, `.class()`, `.layout()`, `.enter()`, `.exit()`, `.new()`, `.old()`, `.updateTarget()` and
`.then()` — a first-party choreography layer *over* the browser's View Transitions, so you keep the
native API's cheapness but get scriptable control over which elements pair up and how.

⚠️ **`.new()`/`.old()` and `.enter()`/`.exit()` are not synonyms**, and the library says so in its own
types: `.old()` animates the old view *"whether the element is leaving or persisting"*, while `.exit()`
*"only fires for a pure leaver"* — same asymmetry for `.new()` vs `.enter()`. A crossfade or a
slide-through wants the `.new()`/`.old()` pair; reaching for `.enter()`/`.exit()` there gives you an
animation that silently skips every element that survives the transition, which is usually most of them. Reach for it when a plain `document.startViewTransition` can't express the pairing you need, **before** escalating to Motion `layout`/`layoutId` (which re-renders through React). Requires the `motion` runtime (`module-add motion`). Signature and builder surface verified against **`motion@13.1.1`** (2026-08-26). `[VERIFY]` again on a minor — it's young, and **the declarations live in `motion-dom`**, so check there rather than concluding from the `motion` package that it's gone.


### The same seam as a component: `<AnimateView>` (motion 13.4.0, React 19.3)

`animateView` above is imperative — you call it around a DOM update. **`<AnimateView>`** is the same
idea declared in JSX, and it is what to reach for when the pairing is structural rather than
event-driven (a page shell, a list item that must match its detail view).

```tsx
"use client"
import { AnimateView } from "motion/react-animate-view"
import { startTransition, useState } from "react"

const [show, setShow] = useState(true)
<button onClick={() => startTransition(() => setShow(!show))}>Toggle</button>
{show && (
  <AnimateView name="card" enter={{ opacity: [0, 1] }} exit={{ opacity: 0 }} transition={{ duration: DURATION.base / 1000 }}>
    <div className="card" />
  </AnimateView>
)}
```

Props, read off `framer-motion@13.4.0`'s `animate-view.d.ts`: `name`, `transition`, and four animation
slots — `enter`, `exit`, `share`, `update` — each a target object **or** a function of the transition
types, plus `onAnimationStart(animation, type)` / `onAnimationComplete(type)`. `update` covers content,
size or position changes; `share` pairs elements carrying the same `name` across the update.

**What it actually renders, and the version gate.** The component returns React's `<ViewTransition>`
with `onEnter`/`onExit`/`onShare`/`onUpdate` wired to Motion's animation layers — so the browser still
runs the transition and Motion only choreographs it. Its source starts with
`const ViewTransition = React.ViewTransition` and then:

```js
if (!ViewTransition) {
  throw new Error("AnimateView requires React 19.3 or later.")
}
```

That throw is the whole compatibility story: `motion`'s `peerDependencies` still say `^18 || ^19`, so
npm installs it happily on React 19.2 and the component **fails at runtime, not at install**.
`React.ViewTransition` became a plain export in **react@19.3.0** (verified in the package's
`cjs/react.production.js`: `exports.ViewTransition = REACT_VIEW_TRANSITION_TYPE`) — before that it was
`unstable_ViewTransition`. **That rung arrived on 2026-09-28**: `react@19.3.0` is npm's `latest`, and
shadcn's own `chatbot-template` shipped `next@16.3.6` + `react@19.3.0` then (`next@16.5.0` + `react@19.3.1` on 2026-12-18), so a fresh Next 16 scaffold can use
`<AnimateView>` today. An **existing** project is a different answer: most of ours were scaffolded on
19.2.4, where `motion`'s `peerDependencies` (`^18 || ^19`) install it happily and the component throws in
the browser. So check `react`'s installed version before proposing it, and treat the bump to 19.3 as its
own change with its own test pass, not as a detail of adding an animation.

**Three constraints the docs state, and one they don't.** It is **not interruptible** — no changing
direction mid-animation; **a duplicate `name`** on either side of the transition makes the animation
fail; it is for page-level transitions, not micro-interactions. And the docs never mention
`prefers-reduced-motion`: as with vgpu, non-negotiable 2 is entirely ours here — gate the state change,
or pass `enter`/`exit` targets that are opacity-only, when the user asks for reduced motion.

## Route / page transitions (Tier 2)

Next.js 16 App Router route transitions via the View Transitions API — Tier 2, no Motion needed.

**For production, drive it from the stable browser API** — wrap the navigation in `document.startViewTransition(...)` (the same primitive shown above for same-doc swaps) and name shared regions with `view-transition-name`. This is the path the Next.js docs recommend for route transitions today.

The React `<ViewTransition>` component below was React's **experimental** `unstable_ViewTransition`. It
**graduated in react@19.3.0**, which exports it as plain `ViewTransition` (verified in that package's
`cjs/react.production.js`). Our projects are on **19.2.4**, so the experimental import and the Next.js
flag below are still what applies to them; on a project already on 19.3, drop the `unstable_` prefix and
`[VERIFY]` whether the Next.js flag is still required. Either way `document.startViewTransition` stays
the safe production path:
```js
// next.config.js
const nextConfig = { experimental: { viewTransition: true } };
```
```tsx
// EXPERIMENTAL — opt-in only; prefer document.startViewTransition() for production route transitions
// wrap navigations in a view transition; name the shared regions with `view-transition-name`
import { unstable_ViewTransition as ViewTransition } from "react";
<ViewTransition><main>{children}</main></ViewTransition>
```
Tokens: `duration.slow`, `ease.emphasized` via `::view-transition-group(*)` CSS. Reduced-motion: the global guard neutralizes the group animation; keep a plain crossfade or nothing.

---

## Choosing tier — quick rules

- Enter/exit fade/slide/scale, hover, skeleton, stagger → **Tier 0**.
- Bespoke feedback (draw/shake/pop), state crossfade → **Tier 1**.
- Route change, same-doc reorder/shared-element → **Tier 2**.
- Spring, drag/gesture, pointer-follow, scroll choreography, Motion `layout` → **Tier 3** (route to `module-add motion` first).

If two tiers both work, pick the lower one. If you're adding Motion for a single fade, stop — that's a Tier 0 job.
