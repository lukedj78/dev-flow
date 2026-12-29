# Reading the DESIGN.md — the file that will not open, and the shapes it comes in

Step 1 of `SKILL.md`. Read it when the file cannot be opened, when the parser exits `2`, or when it returns an
empty `frontmatter`.

> **⚠️ If the file cannot be *read* at all, stop and ask for it. Never reconstruct it.**
> A path that exists and still fails to open is the dangerous case, because the obvious recovery —
> inferring what the DESIGN.md "probably" says from the brand name, the project, or what a design
> system usually contains — produces something DESIGN.md-shaped and entirely invented. And then
> everything downstream looks correct: real tokens, a real theme, a real showcase, `phase` bumped to
> `scaffolded`, and not one of them traceable to a decision the user made. **Ask the user to copy the
> file into the working directory and wait.** This is the same rule as `research.py`'s exit codes —
> *"I could not look" and "there is nothing" are different facts* — applied to the one input the whole
> skill is downstream of.
>
> The common cause on macOS is **TCC** (the Files-and-Folders privacy layer), which blocks
> `~/Downloads` and `~/Desktop` for a host that has not been granted access — shadcn's own skill
> warns about it. **It is host-dependent, not universal**: checked on this setup on 2026-10-09, both
> directories read fine (587 and 82 entries), so a failure here means something else and the message
> is worth reading rather than assumed. Either way the rule above does not change.

**A third shape exists, and it is not an input.** `design.md` now names two unrelated
artefacts. Ours is the Google spec below: token blocks in the frontmatter. The other is an
**Agent Skill** — frontmatter of exactly `name` + `description`, body in prose, zero tokens.
[`https://vercel.com/design.md`](https://vercel.com/design.md) is one: Vercel's brand guidance
for agents writing report pages, served as `text/markdown` so any agent can load it.

Fed one of those, the parser used to exit `0` with empty tokens — which shape 2 below reads as
"body-only, extract from prose", and every value in the app ends up invented. It now **exits `2`
and says so**. If a user hands you a URL or a file that turns out to be a skill, the answer is not
to parse it: it carries no design system.

**A Refero Styles export is not an input either.** It is somebody else's brand in prose and tables;
the parser exits `2` on it. Adapt it with `url-to-design-md/references/from-style.md` — before the
wireframes, since the boards are drawn in the DESIGN.md.

**Two valid input shapes — handle both:**

1. **Frontmatter + body** (the canonical Google design.md spec). The parser returns a populated `frontmatter` dict; `resolved_components` is non-empty. This is the easy path — token values are already structured for you.

2. **Body-only / prose-only** (no `---` fences, the spec written entirely as markdown). The parser returns `frontmatter: {}` and everything goes into `body_sections`. This is now common in the wild — many DESIGN.md files written for AI agents are pure prose with section headings like `## 2. Color Palette`, `## 3. Typography Rules`, etc.

   When `frontmatter` is empty, **don't stop and ask for YAML**. Extract tokens directly from the body sections. Map sections to token categories by their heading (case-insensitive partial match):
   - "Color" / "Palette" / "Colors" → colors
   - "Typography" / "Type" / "Fonts" → typography levels + font families
   - "Component" / "Components" / "Cards" / "Buttons" → component variants
   - "Layout" / "Spacing" / "Grid" → spacing scale, container widths
   - "Radius" / "Shapes" / "Border" → radius scale
   - "Depth" / "Elevation" / "Shadow" → shadow utilities
   - "Do's and Don'ts" / "Notes" / "Known Gaps" → STYLE_NOTES.md content + mode/font opt-outs

   Read each section as the source of truth for its category — extract hex values from prose, copy typography tables, lift component prose specs verbatim. Document this extraction path explicitly in `_design-md-mapping.json` under a top-level `extraction_method` field so a reviewer can see what came from prose inference vs. from a structured field.
