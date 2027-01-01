# DESIGN.md → Coss/UI

The fourth library. Unlike the other three, its own skill does the work: this file says what
to hand over.

- Wants the **Cal.com design system** / an AI-first, MCP-friendly copy-paste kit on Base UI, and Tailwind v4 is acceptable → **Coss/UI** (`stack.ui = "coss"`) — hand off to the `coss-ui` skill.
- "coss" → **hand off to `coss-ui/SKILL.md`** (Coss/UI — Cal.com DS on Base UI via the shadcn `@coss/*` registry; `ui_base = "base"`; requires **Tailwind v4**; mixed **MIT/AGPLv3** license). Coss's tokens are shadcn CSS vars, so DESIGN.md overrides apply as in the shadcn path.

What does not change: the confirmation gate of Step 4, primitives before custom components, the folders, the
showcase, the design lint of Step 4.10, and registry intake in the same step.

See `registry-intake`. With `stack.ui = "coss"`, `setup` prints the `allow … --trust live` for `@coss`: run it after the user's yes, before the first `add @coss/…`.
