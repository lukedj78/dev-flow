> Snapshot date: **2026-12-18** (dist-tags read off npm that day; `expo@58.1.4` stable, `expo@next` = `59.0.4`, the **SDK 59 beta**). Beta/preview tag conventions are the most volatile part of this workflow — and the tags themselves move without a release note. `[VERIFY]` with `npm view expo dist-tags` **and** `https://expo.dev/changelog` before running any of this on a real project.

# Upgrading to a beta / preview Expo SDK

Only follow this path on **explicit user request**. A beta SDK is, by definition, less stable than the current stable release — never move a production app here as a default or convenience.

## When this applies

- The user explicitly asks to try an upcoming SDK ahead of stable release (e.g. to unblock on a fix, or to test compatibility early).
- The user is debugging an issue that's reportedly fixed only in a preview build.

## Install path

```bash
npx expo install expo@next --fix
```

**The dist-tag map, read off npm on 2026-12-18** (`npm view expo dist-tags`):

| Tag | Means | On 2026-12-18 |
|---|---|---|
| `latest` | stable | `58.1.4` |
| `next` | **whatever the cycle is on — read it, never assume** | `59.0.4` (SDK 59 beta) |
| `canary` | nightly of the upcoming SDK | `59.0.0-canary-20261202212253-…` |
| `canary-sdk-NN` | — | one canary line per upcoming SDK |
| `sdk-NN` | pin an SDK **line** and still get its patches | `sdk-52` … `sdk-57` (`57.0.34`); still no `sdk-58` tag on `expo` (the template package has `sdk-58` and `sdk-59`) |

⚠️ **`next` means different things at different times, and that is the trap — in both directions.**
On 2026-08-26 it pointed at stable `57.0.16`, so a user who asked for "the beta" got stable while
believing they had taken a risk. On 2026-09-22 it pointed at `58.0.0-preview.5`, a **beta**. On
2026-10-17, two days after SDK 58 went stable, it pointed at `58.0.11`, three patches *behind*
`latest`: `expo install expo@next` would then have downgraded a current project. On 2026-12-18 it
points at `59.0.4`, a beta again.
Read the tag before running the command, every time: `npm view expo dist-tags` answers it, and the
answer changes without notice. Name the version you are proposing, never the tag.

### SDK 59 beta — what it costs today (changelog 2026-12-16, read 2026-12-18)

Source: <https://expo.dev/changelog/sdk-59-beta>. The beta lasts **about three weeks**; stable is
planned for **early January 2027**. Unlike the SDK 58 beta, React Native is already stable here:
`expo@59.0.4`'s `bundledNativeModules.json` pins `react-native` **`0.89.1`** (npm `latest`), React
`19.3.0`, `react-native-reanimated` `4.8.1` + `react-native-worklets` `0.14.1`,
`react-native-gesture-handler` `~3.5.1`, `jest-expo` `~59.0.2` (peer `@react-native/jest-preset ^0.89.1`).
Node engines are unchanged from SDK 58 (`^22.13 || ^24.3 || ^26 || >=27`). What makes it heavier
than a patch:

- **Expo Go for SDK 59 is not in the stores** until early January — only through Expo CLI (Android
  devices and emulators, iOS simulators) and `eas go` for iOS devices. Test on a dev build.
- **Swift Package Manager is the default for *new* projects** (`create-expo-app` sets
  `ios.useCocoaPods: false`); upgraded projects stay on CocoaPods unless they opt in. Under SwiftPM,
  Podfile-based options (`ios.useFrameworks`, `ios.forceStaticLinking`,
  `ios.buildReactNativeFromSource`, ccache, a non-Hermes engine) are ignored with a warning.
  `experiments.swiftPackageManager` is removed.
- **Native libraries must support RN 0.89** — Android libraries with pre-generated JNI codegen fail to
  build until regenerated; Kotlin 2.3.21 is the floor (`kotlinOptions` in Gradle is an error), Android
  `targetSdk` 37, OkHttp 5 on Android.
- The **breaking changes** are listed in `references/breaking-changes.md` §SDK 58 → 59 (beta); each is
  work that survives into the stable upgrade.

**Tooling from the last cycle, still not adopted here:** `@expo/agent-cli` (MIT, now `1.0.47`) sits on
top of Expo CLI, EAS CLI and `expo-doctor` and is built for agents — `status` answers Expo Go
compatibility without starting the app, `dev` starts the app in one command, **`smoke` = start +
screenshot + stop**, and `skills:sync` installs agent skills that ship inside `node_modules`.
`expo-device-hub` (now `0.29.0`) is an official dev-tools plugin: a browser dashboard streaming every
local simulator and emulator. SDK 58 is stable, so both are now candidates for the visual-verification
loop the `rn-*` skills do not have — a decision, not a version bump, and still open.

- `expo install --fix` should resolve the compatible prerelease versions of every Expo-adjacent package once the right `expo` is installed.
- Do not hand-pin individual `-preview.N` or `-canary-*` versions unless `expo install --fix` fails to resolve one.

## Checking available versions and manifests

```bash
curl -s https://exp.host/--/api/v2/versions | less
```

Useful when diagnosing "why doesn't my beta build see the runtime it expects" issues — this endpoint reflects what Expo's infrastructure currently considers valid SDK/runtime combinations.

## Before recommending this path, tell the user

- Beta SDKs can and do change API shape between the beta and final stable release — code written against a beta may need adjustment when stable ships.
- Third-party native modules frequently lag behind beta SDK compatibility; expect some to fail `expo-doctor` or crash at runtime until they publish a compatible version.
- EAS Build / Submit support for a given beta SDK may itself lag — check before assuming a beta build can go through the full pipeline.
- Recommend a throwaway branch or a separate git worktree for beta experiments rather than upgrading the main working branch, so reverting is trivial if the beta proves unusable.

## Reverting

If the beta doesn't work out:

```bash
npx expo install expo@<last-known-good-stable> --fix
```

Then repeat Step 5 (cache clean) from the main `rn-upgrade` workflow — stale artifacts from the beta attempt are a common source of confusing errors after reverting.
