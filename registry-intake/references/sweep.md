# `sweep` — what a hand port left behind

Read it before running `sweep`, or when it says "clean".

## `sweep` — the check the ported path never had

`install` records a hashed snapshot, so an item that came through the gate stays known. But our own
verdict for most registries in `dev-flow/references/resources.md` is **"port, do not install"**
(Watermelon UI, unlumen UI, React Bits), and a port is done by hand: no snapshot, no record, no
check. Golden rule 3 says one namespace, and a hand port is exactly how a second one arrives —
`components/unlumen-ui/`, a `WatermelonButton`, a comment naming the source, an asset still served
from the registry's domain.

**It deliberately does not look for hardcoded colours or arbitrary values.** `shadcn/no-raw-colors`
and `shadcn/no-arbitrary-values` already catch those, and they stay **on** inside the vendored
component directory, so the lint owns that half and duplicating it would only produce two voices on
one finding. What the lint cannot see is what this reads: **file and folder names**, comments,
markdown, JSON, CSS — and a **URL**, which is not a lint concern at all.

🔴 **The trap, and it is the common case: `WatermelonButton` does not contain "Watermelon UI".**
A port renames to the distinctive first word alone. Widening the pattern to match that word
everywhere would flag `Arc` inside `Architecture` and the tool would become noise nobody runs, so
instead it **says so**: when the full name finds nothing, the output names the first word and tells
you to re-run with it. A silent "clean" on the spelling that was never going to match is the one
outcome this must not produce.

It skips the places where naming the source is **correct** — `.workflow/`, `docs/adr/`, and
`registry-lock.json` — because our own rules require recording provenance there. A sweep that
flagged the record you were told to keep gets switched off after the second run.
