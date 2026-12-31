# Dark + light

`SKILL.md` §Dark + light. Read it before writing the second mode, or when the DESIGN.md declares only one.

A DESIGN.md typically describes a single visual mode (often dark, sometimes light, rarely both). By default the skill generates **both** modes so the resulting app supports `prefers-color-scheme` / a theme toggle out of the box — **unless the spec explicitly opts out** (see below).

### Two themes declared

A `colors-dark` or `colors-light` block in the frontmatter, beside `colors`, is the second theme, with the same roles (`url-to-design-md/references/from-style.md` writes it).
**Use its values as they are and derive nothing**: `colors` goes in the mode of its own background, the other block in the other mode. The `components` name roles, so
each theme gives them its own colours; the literals in the parser's `resolved_components` are those of `colors` only. `scripts/build_registry.py` reads both.

### Single-mode opt-out

**Before generating both modes, scan the DESIGN.md for an explicit single-mode declaration.** If any section (typically §Known Gaps, §Notes, §Themes, or a body paragraph) says any of:

- "no dark mode" / "no light mode"
- "single light-mode theme only" / "single dark-mode theme only"
- "dark mode is out of scope" / "light mode is out of scope"
- "this document describes the [light|dark]-mode theme only"
- equivalent phrasings

…**respect it**. Generate only the declared mode:

- shadcn → write tokens under `:root` only. **Delete the `.dark` block** the `init` command wrote, and remove the `prefers-color-scheme` media query if any. Don't write a `<ThemeProvider>` toggle.
- MUI → use `createTheme` with a single `palette.mode`, not `extendTheme` with both schemes. Skip `<CssVarsProvider>` in favor of plain `<ThemeProvider>`.
- Document the choice in `_design-md-mapping.json` under `modes_skipped` with the exact quote from the DESIGN.md as `reason`. Repeat in `STYLE_NOTES.md` so future agents don't try to "fix" the missing mode.

Forcing a mode the spec rejects is worse than missing one the spec wants — derived dark modes from a spec written for light-only usually look broken (e.g. Airbnb's photography-first aesthetic doesn't translate to dark surfaces).

### Process (when both modes are needed)

1. Detect the source mode by inspecting `colors.background` / `colors.surface`. If the L (lightness) channel is below ~25%, treat the source as **dark**; above ~75% as **light**; otherwise ask the user.
2. Wire the source mode into the canonical block (`:root` for shadcn, the primary theme for MUI).
3. Auto-derive the opposite mode. The rule depends on the token family:
   - **Surfaces and backgrounds** (`surface*`, `background`, `card`, `popover`, `muted`): invert L (e.g. 9% → 96%, 12% → 92%, 14% → 88%) while keeping H and S unchanged.
   - **Foreground / text colors** (`on-surface`, `on-background`, `foreground`, `muted-foreground`): invert L correspondingly so the contrast against the inverted surface is preserved.
   - **Brand colors** (`primary`, `secondary`, `tertiary`, `accent`, `error`, `destructive`, `ring`): **keep H, S, and L unchanged across both modes.** A well-designed M3 brand value is already chosen to read on both light and dark surfaces; flipping its L destroys the visual identity (a vivid amber becomes navy). The contrast comes from the `*-foreground` partners, which *do* flip.
   - **Brand foregrounds** (`primary-foreground`, `on-primary`, `secondary-foreground`, etc.): typically these have `light brand → dark on-color` and `dark brand → light on-color` baked into M3. If the spec defines only one mode, derive the opposite by flipping the on-color's L and leaving brand H/S/L alone.
   - **Borders, outlines, dividers** (`border`, `input`, `outline`, `outline-variant`): shift L towards the opposite mode's neutral (dark border at 22% L → light border at 88% L, same H/S).
   - **Decorative tints** (`surface-tint`, `*-fixed`, `*-fixed-dim`): treat as brand-ish — keep H/S/L unless the prose argues otherwise.
4. Wire the derived mode into the secondary block (`.dark` / `.light` selector for shadcn, second `createTheme` call merged with the dark counterpart for MUI).
5. Surface this in `_design-md-mapping.json` and `STYLE_NOTES.md`: explicitly state which mode is canonical and that the other was auto-derived from it. The user may want to hand-tune the derived mode later.

**The canonical mode is the source of truth.** If the user later edits `DESIGN.md`, the derived mode is regenerated.
