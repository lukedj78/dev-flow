> Sources: turborepo.dev/docs, pnpm.io/workspaces, internal opinion.

# Patterns and anti-patterns — monorepo bootstrap

## Workspace protocol

Always use `workspace:*` for cross-workspace dependencies:

```json
// apps/web/package.json
{
  "dependencies": {
    "@<slug>/shared": "workspace:*",
    "@<slug>/design": "workspace:*",
    "@<slug>/api": "workspace:*"
  }
}
```

`workspace:*` resolves to the local copy at install time. When you publish (rare for monorepo repos), pnpm rewrites this to the actual version. For private monorepos, this is purely a development concern.

**DO NOT** use `file:../packages/shared` — that's the npm style, doesn't deduplicate correctly.

## Turborepo pipeline rules

```json
{
  "tasks": {
    "build": {
      "dependsOn": ["^build"],  // ← ^ means "all dependencies' build first"
      "outputs": [".next/**", "dist/**", "build/**"]
    },
    "dev": {
      "cache": false,            // ← never cache dev (it's interactive)
      "persistent": true         // ← long-running process
    },
    "test": {
      "dependsOn": ["^build"]    // ← need built packages to test
    },
    "typecheck": {
      "dependsOn": ["^build"]
    },
    "lint": {}                   // ← no dependencies, parallelizable
  }
}
```

**DO NOT** add `"build:web"`, `"build:mobile"` etc. as separate tasks. Use turborepo's `--filter`:

```bash
pnpm turbo build --filter=@<slug>/web
pnpm turbo build --filter=@<slug>/mobile
```

## Naming conventions

| Item | Convention | Example |
|---|---|---|
| Root package name | `@<slug>/root` | `@daysnap/root` |
| App packages | `@<slug>/web`, `@<slug>/mobile` | `@daysnap/web` |
| Shared packages | `@<slug>/<noun>` | `@daysnap/shared`, `@daysnap/design`, `@daysnap/api` |
| Imports from a package | its name + an `exports` entry | `@daysnap/shared/types/database` → `packages/shared/src/types/database.ts` |

The slug comes from `meta.json#project_slug`. The skill enforces this — don't override.

## Importing across workspaces

In any TypeScript file, you can:

```ts
// apps/web/app/posts/page.tsx
import { Post } from "@<slug>/shared/types";
import { createPostSchema } from "@<slug>/shared/validators";
import { tokens } from "@<slug>/design/tokens";
import { supabase } from "@<slug>/api/client";
import { listPosts } from "@<slug>/api/queries/posts";
```

```ts
// apps/mobile/app/(app)/feed.tsx
import { Post } from "@<slug>/shared/types";
import { tokens } from "@<slug>/design/tokens";
import { supabase } from "@<slug>/api/client";
import { listPosts } from "@<slug>/api/queries/posts";
```

Same import paths in both apps. Same `Post` type. Same `listPosts()` function. **Single source.**

## Tailwind + NativeWind presets — wiring the design tokens

**Web app** (`apps/web/tailwind.config.js`):
```js
const designPreset = require('@<slug>/design/tailwind').default;
module.exports = {
  presets: [designPreset],
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
};
```

**Mobile app** (`apps/mobile/tailwind.config.js`):
```js
const designPreset = require('@<slug>/design/nativewind').default;
module.exports = {
  presets: [require('nativewind/preset'), designPreset],
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
};
```

Then in both apps, the same Tailwind class names work: `bg-primary`, `text-foreground`, `rounded-card`, etc.

## Metro config for the mobile side

`expo/metro-config` finds the workspace root by itself (SDK 52 and later):

```js
// apps/mobile/metro.config.js
const { getDefaultConfig } = require('expo/metro-config');
const { withNativeWind } = require('nativewind/metro');

const config = getDefaultConfig(__dirname);

module.exports = withNativeWind(config, { input: './global.css' });
```

**Never add `watchFolders`, `resolver.nodeModulesPaths`, `resolver.extraNodeModules` or
`resolver.disableHierarchicalLookup`.** Expo asks to remove them (<https://docs.expo.dev/guides/monorepos/>), and with
pnpm's isolated `node_modules` the last one stops the bundle: *"Unable to resolve module invariant"*. Two copies of
React are fixed in the dependencies (one version in every `package.json`, or a root `pnpm.overrides`), not in Metro.

## How an import finds its package

**No `paths` and no `baseUrl` in `packages/typescript-config/base.json`.** Apps reach a package through its `exports`. A `paths` entry in that
file cannot do it: `create-next-app` and `rn-bootstrap` give the app its own `paths` (`@/*`), and an app's
`paths` replace the inherited ones entirely. `baseUrl` is an error in TypeScript 6 and gone in 7.

Each package says what can be imported from it, in its own `package.json`:

```json
{
  "name": "@<slug>/shared",
  "exports": {
    ".": "./src/index.ts",
    "./types": "./src/types/index.ts",
    "./validators": "./src/validators/index.ts",
    "./utils": "./src/utils/index.ts",
    "./*": "./src/*.ts"
  }
}
```

`@<slug>/shared/types/database` resolves to `packages/shared/src/types/database.ts`. The `./*` target needs the
`.ts`, because `exports` does not guess extensions. A folder needs its own entry pointing at its `index.ts`, and a
`.tsx`, `.css` or `.json` file needs an explicit entry too.

Each `apps/*/tsconfig.json` extends `@<slug>/typescript-config/<nextjs|react-native>.json`; `packages/*/tsconfig.json`
extends `base.json` directly. All of them need `@<slug>/typescript-config` as a `devDependency` (`workspace:*`), or
pnpm never links the preset and the `extends` cannot resolve.

## Common pitfalls

- ❌ Two copies of React → "Invalid hook call". Fix: one version of `react` in every `package.json`; `pnpm why react` shows who brings the second.
- ❌ Two copies of Reanimated → opaque crash on launch. Fix: same — one version.
- ❌ Importing from `../../packages/shared/src/types` instead of `@<slug>/shared/types` → skips the package boundary. Fix: import by package name.
- ❌ Adding a workspace dependency without updating `pnpm-workspace.yaml` — pnpm won't see it.
- ❌ `pnpm install` from inside `apps/mobile/` instead of root — installs at app level only, breaks hoisting. Always install from root.
- ❌ Forgetting to add `@<slug>/design` to BOTH `apps/web/package.json` AND `apps/mobile/package.json` — preset import breaks.

## DO

- ✅ Run `pnpm install --recursive` from root after any package change.
- ✅ Use `pnpm turbo dev` to run web + mobile in parallel (they don't conflict — different ports).
- ✅ Use `pnpm --filter @<slug>/<pkg> <command>` for single-workspace operations.
- ✅ Keep each package's `exports` as the single list of what can be imported from it.
- ✅ When adding a new shared package, immediately add it to BOTH apps' package.json with `workspace:*`.

## DON'T

- ❌ Mix package managers — pnpm-lock.yaml is the only lockfile that exists.
- ❌ Commit `node_modules/` — they're hoisted to root, can be huge.
- ❌ Run two terminals' worth of `pnpm install` simultaneously — race conditions on the lockfile.
- ❌ Use `@<slug>/shared` without `workspace:*` in package.json — npm thinks you want to fetch from registry, fails.
- ❌ Put shared types in `apps/web/types/` and import them from mobile — circular dependency between apps. Always go through `packages/`.
