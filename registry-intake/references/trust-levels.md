# Trust levels, and the two doors of UI SDK

Read it when a registry might be installed live, or when `stack.ui` is `ui-sdk` or `coss`.

## The double gate on `stack.ui = "ui-sdk"`

UI SDK arrives through two doors, and only one of them is this skill's.

| What arrives | How | Governed by |
|---|---|---|
| **the library** (`@ui-sdk/core`, `@ui-sdk/react`) | `npm install` | the design-time choice — `design-md-to-app/references/library-choice.md`. `pnpm add` is outside this skill's perimeter |
| **a theme or a component kit for it** | a **shadcn-format registry** | **this skill**, like any other registry |

The second door is not hypothetical. Checked 2026-11-17: `spec-01.vercel.app` — a hardware theme by
one of UI SDK's own authors — ships **122 items** (62 `registry:ui`, 52 `registry:component`, 7
blocks) at `https://spec-01.vercel.app/r/registry.json`, with no GitHub repo anywhere. Its install
instruction is *"install components from the SPEC-01 shadcn registry … wrap the app in `<Hardware>`"*.

🔴 **And it would have been stopped here.** Every one of those 122 items declares
`@ui-sdk/core@0.0.0-20261111125312.ga16c1d57` — a git-sha snapshot build from the day before the
public beta, which **npm answers 404 for** (checked 2026-12-29: still 404, with `@ui-sdk/core` at `0.1.0-beta.26`). That is `D7` (an item's dependency range against what the
project has installed), caught by a `review` before an install, not by a failed `pnpm install` after
one. The lesson generalises past this registry: a themed kit for a beta library is likely to pin a
build of it, and a pin to a snapshot ages out the moment the publisher cleans up.

## Trust levels

Every allowlisted registry is `trust: "snapshot"`. The one exception is the registry of the **UI system
the project chose**, which is the project's component library rather than third-party code:

- `stack.ui = "coss"` → `@coss`, owned by `coss-ui`;
- `stack.ui = "ui-sdk"` with `stack.ui_registry.namespace` → that namespace: the project's own design
  system registry (G1; `@ui-agent` on Agentic Factory), installed into a single app's `components/ui/` or a
  monorepo's `packages/ui` by `design-md-to-app/references/ui-sdk-registry.md`.

`setup` finds that one registry, asks for the user's yes, and prints the `allow … --trust live` that records it (it used to record it by itself,
from two files that any pull request can write). Then the hook lets installs from that namespace through.
`allow --trust live` is refused for any other namespace — a second registry in a UI SDK project still goes
through snapshots. Live is not unreviewed: an update of the design system is its own pull request.

**Live trusts a URL, not a name.** shadcn resolves `@ns` from `components.json`, which the lock does not
protect, so the hook lets a live install through only while every `components.json` that names the
namespace — and the one in the directory the command runs in — gives it the **URL in the lock**, and only
for the install run alone: no other command, `cd`, environment variable or option before `add`, any of
which could change what the CLI reads after the check. A moved URL is a new registry: `allow` it again.
Found by a security review on Agentic Factory (2026-11-26); re-probing it found that an option before the
subcommand (`shadcn -c <dir> add @x/y`) hid **any** install from the hook, now refused too.
