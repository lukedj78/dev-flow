> Sources: docs.expo.dev/workflow/overview, docs.expo.dev/development-builds, https://expo.dev/changelog/expo-go-and-app-store-may-2026, https://expo.dev/go, internal opinion.

# Decision tree — fundamentals

## Q1: Expo managed or bare?

```
Need a native library Expo cannot wrap?
├── NO  → MANAGED. Always start here.
└── YES → Check expo-modules registry first. Still NO?
         ├── Library is a one-off (e.g. legacy SDK) → BARE
         └── Library is broadly useful → write a config plugin instead, stay MANAGED
```

**Default: managed. 95% of apps stay here.**

## Q2: Expo Go or dev client?

```
Do you need the app on a physical iPhone?
├── YES → DEV BUILD (expo-dev-client). No store Expo Go loads SDK 58 yet (2026-10-17).
└── NO  → Android device, or iOS simulator? Expo Go is still fine for a quick spin.
         Adding a custom native module / config plugin / custom build flag?
         └── YES → DEV BUILD anyway.
```

**Default for a brand-new app: a development build (`expo-dev-client`).**

This flipped in 2026. Through SDK 57 the App Store build of Expo Go was **frozen at SDK 54** — SDK 55, 56 and 57 were never approved by App Review. We now ship **SDK 58**, and the store builds caught up: the SDK 59 beta changelog (2026-12-16, read 2026-12-18) says *"The App Store and Google Play versions of Expo Go will update to SDK 59 in early January, and stay on SDK 58 until then"* — so today **the store Expo Go opens SDK 58 projects, on iOS and Android**, and `npx create-expo-app` scaffolds SDK 58 (`expo-template-default@latest` = `58.0.40`). Expo Go also **requires a login** to run projects since 2026-08-20 (Expo changelog).

The same trap will come back in January: when the store Expo Go moves to SDK 59 it **stops opening SDK 58 projects**. A project that stays on 58 after that needs a dev build — plan the upgrade or the dev build before the store update, not after.

What still works:
- **Android / iOS store Expo Go** — SDK 58 today; SDK 59 from early January 2027.
- **iOS simulator** — current-SDK Expo Go is installed by Expo CLI (or from https://expo.dev/go), bypassing App Review entirely; this is also how an SDK 59 beta runs before the store update.
- **iOS physical device on an SDK the store Expo Go does not run** (a beta, or 58 after January) — you need either a dev build, or `eas go` (builds *your own* copy of Expo Go and delivers it via TestFlight; requires a paid Apple Developer membership).

Expo now positions Expo Go as an educational tool for beginners' first steps and recommends development builds for real work. Treat Expo Go as a demo convenience, not the team's daily driver: one `eas build --profile development` per native change buys you a client that matches the app you actually ship.

## Q3: New Architecture ON or OFF?

```
ON, unless: a critical library is still incompatible (very rare in 2026).
```

If you turn it OFF: write the reason in `app.json` as a comment-equivalent (a `// reason` in README) and add a TODO to flip ON later.

## Q4: TypeScript strict mode?

```
ALWAYS strict: true in tsconfig.json. extends "expo/tsconfig.base".
```

## Q5: Monorepo?

Out of scope for Wave 1. If asked, defer with: "single-package Expo app for now; if you need a monorepo, that's a separate setup (pnpm workspaces or bun workspaces) outside this skill set."
