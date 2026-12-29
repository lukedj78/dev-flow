# Which primitive covers which pattern — the scaffold's table

Step 4.3 of `SKILL.md`. Read it before writing any component. The table by raw element, and how to tune a
primitive until it matches the board, is in `primitives-first.md`.

This is the single most-violated rule in scaffolders. The skill installs `shadcn add --all` (or MUI's full theme), giving the project access to dozens of pre-built, accessible, mobile-aware, theme-integrated primitives — and then the skill writes a custom 100-line `<Sidebar>` from scratch using `<aside>` + flex + lucide icons. The custom version is worse on every axis: less accessible, no mobile drawer, no collapsed state, no tooltip support, no keyboard shortcuts, no persistent state.

#### The mandate

Before authoring **any** component beyond the simplest (Eyebrow, simple text wrappers), **scan `components/ui/*.tsx`** for a primitive that matches the pattern. Common shadcn primitives projects miss:

| Pattern in DESIGN.md / Figma | shadcn primitive | What you get for free |
|---|---|---|
| Vertical app sidebar (icon-only or expanded) | `Sidebar` + `SidebarProvider` + `SidebarMenu*` | Collapsible state (icon ↔ expanded), mobile drawer via Sheet, tooltips on hover when collapsed, `Cmd+B` toggle, persistent state in cookies, active-route detection via context |
| Top navigation menu with hover dropdowns | `NavigationMenu` | Keyboard navigation, ARIA menu, hover delays |
| Dialog / modal | `Dialog` + `AlertDialog` | Focus trap, Escape close, scroll lock, portal |
| Hamburger drawer (mobile nav) | `Sheet` | Slide-in animation, focus management, swipe close |
| Autocomplete / type-ahead | `Combobox` (Command + Popover) | Async search, keyboard nav, fuzzy match |
| Command palette / cmd+k | `Command` (CMDK) | Categorized search, keyboard, animations |
| **Chat / conversation / AI console / support inbox** | `MessageScroller` + `Message` + `Bubble` + `Marker` (shadcn chat, Jun 2026) | Autoscroll that yields to the user, scroll-to-bottom button, edge scroll-fade, virtualization — see `references/chat-and-typeset.md` |
| **Rendered markdown / AI output / rich description** | `.typeset` (shadcn/typeset, Jul 2026) + `streamdown` | Consistent typography on rendered markdown; `whitespace-pre-wrap` on model output leaves `**bold**` literal — see `references/chat-and-typeset.md` |
| **Map / location / route / store-locator** | **mapcn** (MapLibre GL, shadcn registry) — `Map` + Markers/Popups/Routes/Clusters/Controls | Theme-aware, Tailwind-styled, declarative composition; ⚠️ default CARTO tiles need an Enterprise license for **commercial** use — swap the tile provider before shipping. See `references/maps-mapcn.md`; record `stack.maps = "mapcn"` |
| **Node graph / pipeline editor / workflow builder / org chart the user acts on** | **React Flow** (`@xyflow/react`) — custom nodes composed from shadcn primitives; node UI from React Flow UI through `registry-intake` | Pan/zoom, drag-to-connect, keyboard focus, `ariaLabelConfig` for i18n. A read-only graph that fits the screen is cards, not a canvas. Theme through the un-suffixed `--xy-*` variables, `colorMode` from `resolvedTheme`, a list below `md:`, attribution kept unless subscribed. See `references/react-flow.md`; record `stack.graphs = "react-flow"` |
| **Audio UI the user reads or sets — level meter, fader, knob, waveform, spectrum, soundboard, mixer** | **audiocn** (`@audiocn`, shadcn registry, MIT) — 23 components, **18 Web Audio hooks**, 2 lib files, 6 blocks | Uses our own semantic tokens (`bg-muted`, `text-card`…) with no raw palette colours, installs into `components/ui/` · `lib/audio/` · `hooks/` rather than a second namespace, and shares one `requestAnimationFrame` loop across every meter. ⚠️ `registry-intake` **blocks it on C1**: `@audiocn/core` adds twelve audio-domain tokens (`meter-ok|warn|clip`, `channel-mute|solo|monitor`) — the right move is to accept C1 with the twelve values **re-derived from DESIGN.md**, not to refuse. `@base-ui/react` comes only with `fader` and `audio-player`. A canvas loop is a `vgpu-shaders` gating question (battery, reduced motion). See `references/audio-audiocn.md` |
| **Gauge / dial — a bounded value whose zones mean something (disk filling, rate limit, temperature band, a thermostat the user turns)** | **gauge-ui** (`https://www.gauge-ui.dev/r/gauge.json`, shadcn registry, MIT) — composable SVG: `Gauge` + `Arcs`/`Ticks`/`Needle`/`Dot`/`Text`/`Inset`, plus `Control` for a dial the user drags | `registry-intake` review: **clean, zero findings** — no npm dependencies, no `cssVars`, and **no colour of its own** (`currentColor`, no hex, no palette class), so DESIGN.md's tokens apply untouched. One cancelled rAF loop, `prefers-reduced-motion` honoured by snapping. ⚠️ `Control` has full slider ARIA; the **read-only** gauge has none — add `role="img"` + an `aria-label` naming the measure, or `aria-hidden` it and keep the value in text. Use `www` (the apex 308-redirects). A single unbounded number is a number with a sparkline, not a gauge. See `references/gauge-gauge-ui.md` |
| Date range picker | `Calendar` + `Popover` | Locale-aware, keyboard nav, range selection |
| Tabs (route-driven or panel) | `Tabs` | ARIA roles, keyboard nav, animations |
| Sheet / slide-out panel | `Sheet` | Right/left/top/bottom variants |
| Toast / notification | `Toast` (shadcn's first-party Toast, Base UI, 2026-07 — actions, status types, promises, stacking, swipe-dismiss; `sonner` still fine on Radix) | ARIA live region, stacking, swipe |
| Form with validation | the `forms` skill's `lib/forms/` toolkit on the library in `stack.forms` (TanStack Form by default, react-hook-form opt-in) | Zod-validated, inline errors, accessible labels |
| Table with sort/filter | `Table` (+ optional `tanstack-table` recipe) | ARIA grid, sortable columns, virtualizable |
| Combobox toggle group | `ToggleGroup` | Single/multi select, keyboard |
| Resizable panel layout | `Resizable` (react-resizable-panels) | Saved sizes, accessible, keyboard resize |
| Right-click menu | `ContextMenu` | Submenu, keyboard, ARIA |
| Tooltip | `Tooltip` + `TooltipProvider` | Delay, position, accessible |
| Slider | `Slider` | Range / single, keyboard, ARIA |
| Progress bar | `Progress` | ARIA progressbar, animations |
| Skeleton loading | `Skeleton` | Pulse animation, theme-aware |
| Avatar + fallback initials | `Avatar` + `AvatarFallback` | Image error fallback, accessible alt |
| Pagination controls | `Pagination` | Keyboard, ellipsis, ARIA |

The same logic applies to MUI: prefer `Drawer`, `AppBar`, `Modal`, `Autocomplete`, `DatePicker`, `Tabs`, `Snackbar`, `Table`, etc. over `<div>` constructions.

#### When custom IS appropriate

- The pattern doesn't exist in the library (e.g., a brand-specific WordmarkFooter, a project-specific KpiCard with a particular icon-badge + progress-bar shape).
- The component is so trivial it'd be 5 lines either way (Eyebrow, simple section wrappers).

In all other cases: **default to the primitive**. The custom version is technical debt the user has to maintain forever.

**A primitive that looks different from the DESIGN.md is not a case for custom: tune it** — its `cva` variants and the DESIGN.md tokens it reads — until it matches the board pixel by pixel; a new variant goes into DESIGN.md first, then into the `cva`. Never accept the drift, never rebuild the look with classes at the call site, never an element by hand. Only when no primitive can render it without a fork: stop and ask the user.

#### Anti-patterns

- ❌ Writing `<aside class="flex flex-col w-64 ...">` when `Sidebar` exists.
- ❌ Building a hamburger drawer with `useState` + `<div className="fixed inset-0">` when `Sheet` exists.
- ❌ Authoring a "command palette" lookalike with `<input>` + `useEffect` when `Command` exists.
- ❌ Custom date pickers, custom modals, custom tooltips, custom comboboxes — all have shadcn primitives.

#### How to apply at scaffold time

1. Read the DESIGN.md / screenshot to identify the pattern (sidebar, modal, picker, etc).
2. **Grep `components/ui/` for a matching primitive** (`grep -l Sidebar components/ui/*.tsx`).
3. Check the primitive's exports + usage docs at https://ui.shadcn.com (or the primitive's source).
4. Compose with the primitive **as it is** — its variants and sizes, layout classes only (`shadcn/no-restyle` allows `layout`). Brand faithfulness comes from the DESIGN.md tokens in `globals.css` and the `cva` variants in `components/ui/`, not from classes on the call site or an element rebuilt by hand.

When in doubt: open `components/ui/<primitive>.tsx` and read its API. If the API supports your pattern, use it.
