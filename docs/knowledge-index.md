# Knowledge index — the doc-grounded how-tos

The skills are a **second brain**: when a skill says *"use library X"*, there must be a reference that says **how**, grounded in X's official documentation. A bare name-drop is an incomplete skill (contract §Knowledge principle — rule zero).

This index is the map of those how-tos: what we're expert in, where the knowledge lives, and which upstream to re-verify when it moves. **Use it two ways**: before wiring a library, read its how-to instead of improvising; when running a periodic knowledge refresh, walk this table and re-check each upstream.

> 🧠 Browsing this as a graph? The repo is also an Obsidian vault — see **[OBSIDIAN.md](OBSIDIAN.md)**. Pin this note as your home.

## Frontend foundations

| Domain | How-to | Upstream (source of truth) | Used by |
|---|---|---|---|
| **i18n — web** | `design-md-to-app/references/i18n-next-intl.md` | <https://next-intl.dev/docs> | golden rule 2; `design-md-to-app`, `forms` |
| **i18n — mobile** | `rn-bootstrap/references/i18n-rn.md` | <https://docs.expo.dev/guides/localization/>, <https://react.i18next.com> | golden rule 2; `rn-bootstrap`, `rn-add-screen` |
| **URL state** | `data-fetching/references/nuqs.md` | <https://nuqs.dev/docs> | `data-fetching` rung 2, `state-discipline` rung 2 |
| **Motion (Tier 0)** | `transitions/references/tw-animate-css.md` | <https://github.com/Wombosvideo/tw-animate-css> | `transitions`, shadcn scaffolds |
| **Motion (runtime)** | `module-add/references/module-motion.md` | <https://motion.dev/docs/react> | `transitions` Tier 3, `animated-icons` |
| **Illustrations** | `design-md-to-app/references/illustrations.md` | <https://koboyo.com/icons> + its [licence](https://koboyo.com/icons/license) | `design-md-to-app` (⚠️ use sparingly — DESIGN.md decides; licence forbids art-as-the-product) |
| **Node graphs** | `design-md-to-app/references/react-flow.md` | <https://reactflow.dev/learn> · [React Flow UI](https://reactflow.dev/ui) · [repo](https://github.com/xyflow/xyflow) | `design-md-to-app` (`stack.graphs`); ⚠️ `--xy-*` names and props re-verified per minor version |
| **Maps — web** | `design-md-to-app/references/maps-mapcn.md` | <https://mapcn.dev/docs> | `design-md-to-app` (⚠️ CARTO tiles: commercial licence) |
| **Maps — mobile** | `rn-components-apis/references/maps-mapcn-rn.md` | <https://mapcn-rn.dev/docs> | `rn-add-screen` (⚠️ needs a dev build) |

## Backend & infrastructure modules (`module-add`)

| Module | How-to | Upstream | Default |
|---|---|---|---|
| `auth` | `module-add/references/module-auth.md` | <https://better-auth.com/docs> | better-auth |
| `db` | `module-add/references/module-db.md` | <https://orm.drizzle.team>, <https://neon.tech/docs> | drizzle + neon |
| `payments` | `module-add/references/module-payments.md` | <https://docs.stripe.com> | Stripe |
| `email` | `module-add/references/module-email.md` | <https://resend.com/docs>, <https://react.email> | Resend + React Email |
| `storage` | `module-add/references/module-storage.md` | <https://vercel.com/docs/vercel-blob> | **Vercel Blob** (UploadThing / S3 optional) |
| `deploy` | `module-add/references/module-deploy.md` | <https://vercel.com/docs> | Vercel project config |
| `realtime` | `module-add/references/module-realtime.md` | provider docs | per stack |
| `voice` | `module-add/references/module-voice.md` | AI Gateway / STT-TTS docs | per stack |
| `ci` · `test` | `module-add/references/module-ci.md` · `module-test.md` | GitHub Actions · Vitest/Playwright | — |
| `cms` | `module-add/references/module-cms.md` | <https://github.com/sanity-io/next-sanity>, <https://www.sanity.io/docs/api-versioning>, <https://www.sanity.io/docs/studio/deployment> | Sanity (`next-sanity`, Studio as a `cms/` package) |

## Mobile stack

| Domain | How-to | Upstream |
|---|---|---|
| **Server state** | `rn-data-fetching/references/tanstack-query-rn.md` | <https://tanstack.com/query/latest> |
| **Client state** | `rn-fundamentals/references/zustand-rn.md` | <https://zustand.docs.pmnd.rs> |
| **E2E tests** | `rn-write-tests/references/maestro.md` | <https://docs.maestro.dev> |
| **Content (CMS)** | `rn-module-add/references/module-cms-sanity.md` | <https://www.sanity.io/docs/http-query>, <https://www.sanity.io/docs/keeping-your-data-safe>, <https://www.sanity.io/docs/studio/deployment> |
| **Versions** | `rn-fundamentals/references/stack-defaults.md` | npm registry (snapshot-dated) |

## Agent engine (eve)

`eve-agent/references/` is a complete mirror of the eve docs surface — `eve-docs-coverage.md` maps **every** page of <https://eve.dev/docs> to the reference that covers it. Highlights: `eve-scaffold.md` (init/deploy), `eve-capabilities.md` (tools/skills/channels/connections/extensions + the `eve add` registry CLI), `eve-concepts.md` (sandbox, durability, HITL), `eve-patterns.md` (multi-tenant, audit hook, read-vs-egress), `eve-evals.md`, `eve-web-integration.md` (+ `ai-elements.md` as the opt-in UI kit), and `eve-channels.md` for the per-surface channels — including **what an agent's reply looks like on a client that is not ours** (§json-render).

## UI system

`design-md-to-app/references/` — `shadcn-mapping.md`, `base-ui-mapping.md`, `mui-mapping.md`, `library-choice.md`, `chat-and-typeset.md`, `anti-slop-fallbacks.md`, `primitives-first.md` (+ `scripts/pixel_diff.py`, the conformity rule's second half); plus `coss-ui/references/` for the Coss/UI registry.

## EU data residency and sovereignty

`dev-flow/references/eu-data-sovereignty.md` + `dev-flow/scripts/data_residency.py`. The service table (13 categories, default · EU region · European alternative) and the regulation table were read on primary sources on **2026-09-15**. Vendor rows: re-verify **quarterly**; regulation rows: on the cadence in the file's §5 (monthly while the DPF appeal C-703/25 P and the Data Omnibus are open).

## Third-party registries (supply chain)

`registry-intake/SKILL.md` + `scripts/registry_intake.py`. Three moving surfaces it is pinned against — re-verify
when any of them moves:

| Surface | Upstream (source of truth) | What the script depends on |
|---|---|---|
| **shadcn registry item** | <https://ui.shadcn.com/schema/registry-item.json> · `components.json` schema <https://ui.shadcn.com/schema.json> | `files[].target`, `registryDependencies`, `envVars`, `cssVars`/`css`/`tailwind`, `registries` as `@ns → url with {name}`; `shadcn add` accepting a local item and root-relative `registryDependencies` (verified on **4.21.0**, pinned in the lock) |
| **eve tool definition** | `node_modules/eve/dist/src/internal/authored-definition/schema-backed.js` | the key list passed to `expectOnlyKnownKeys` — read from the installed eve; fallback list from **0.55.0** |
| **Claude Code hooks** | <https://code.claude.com/docs/en/hooks-guide> | PreToolUse stdin `tool_input.command` + `cwd`; stdout `hookSpecificOutput.permissionDecision: "deny"` |

## Release — flags, exposure and health (optional)

`release-intelligence/SKILL.md`. Opt-in per project; the how-tos are doc-grounded against the shipped
artefacts, not the vendors' landing pages.

| Surface | How-to | Upstream (source of truth) | What depends on it |
|---|---|---|---|
| **Installing the flag library** | `module-add/references/module-flags.md` | the shipped `assertEnv` calls of `flags@4.4.0` (re-read at `4.7.0`, 2026-12-18) and each `@flags-sdk/*` adapter | 🔴 **the default is `@flags-sdk/vercel`** — zero env vars (OIDC), no new sub-processor, definitions bundled at build time as an outage fallback. `FLAGS_SECRET` is still 32 bytes and `precompute` needs it on every provider. LaunchDarkly's connection string is `EXPERIMENTATION_CONFIG`, wants a `clientSideId`, and needs the Vercel integration. `module-add/scripts/flags_check.py` checks it |
| **Flag declaration + the provider abstraction** | `release-intelligence/references/provider-contracts.md` | `flags@4.4.0`'s shipped `dist/types-*.d.ts` (the `Adapter` interface; identical at `4.7.0`) · <https://flags-sdk.dev> | the `adapter:` line is the only thing that changes per provider; `precompute` keeps a flagged page statically served |
| **LaunchDarkly management API** | `release-intelligence/references/provider-launchdarkly.md` | <https://app.launchdarkly.com/api/v2/openapi.json> (read 2026-11-06, OpenAPI 3.0.3) | the exact paths, the 52 semantic-patch instruction kinds, `releases` / `approval-requests` / `migration-safety-issues`, and 🔴 `rolloutWeights` in **thousandths of a percent** |
| **Native progressive rollouts (both providers)** | `release-intelligence/references/progressive-delivery.md` | <https://vercel.com/changelog/progressive-rollouts-in-vercel-flags> (2026-05-11) · LaunchDarkly's `releases` resource | 🔴 **both advance on elapsed time** — Vercel's stages are a percentage *and a duration*. The provider is where you **set** the percentage; **when** it moves is the manifest's decision, on measured health |
| **Traffic-level progressive delivery** | `vercel-deploy/SKILL.md` + `references/rollback-runbook.md` | <https://vercel.com/docs/rolling-releases> · <https://vercel.com/docs/instant-rollback> | this skill routes here and never re-documents it |
| **Release health evidence** | `release-intelligence/references/release-health.md` | what `module-add observability` wired (Sentry / GlitchTip), checked by `module-add/scripts/observability_check.py` | the `--evidence` shape; nothing here holds a token |
| **Expand/contract migrations** | `release-intelligence/references/database-migrations.md` | <https://orm.drizzle.team> · <https://neon.tech/docs> (branching as the rehearsal) | `risk.py`'s destructive-SQL rules; the one operation the skill never executes |

⚠️ Adding a flag provider adds a **sub-processor** — register it per
`dev-flow/references/eu-data-sovereignty.md`, and note that LaunchDarkly's EU host
(`app.eu.launchdarkly.com`) is **not** in the `servers` list of its own OpenAPI spec.

## Pre-deploy gates (third-party CLIs)

Five gates run at `feature_complete` — legal, cost, UI, commercial readiness, code security. Two of them wrap an **external CLI whose flags and
report schema move independently of us**, so they belong in this index: a gate documented against a stale
surface fails silently.

| Gate | How-to | Upstream (source of truth) | Pinned surface to re-verify |
|---|---|---|---|
| **Legal** — GDPR / EU AI Act | `compliance-audit/SKILL.md` + `references/` | EU regulation texts (see the skill) | the 11-point risk register |
| **Cost/perf** — Vercel | `vercel-doctor/SKILL.md` | <https://www.vercel-doctor.com/> · [repo](https://github.com/Aniket-508/vercel-doctor) | CLI flags (`--help`), the **required path argument**, `--offline` vs score |
| **UI quality + a11y** | `shadscan/SKILL.md` | <https://www.shadscan.com/> · [repo](https://github.com/TheOrcDev/shadscan) | CLI flags (`--help`), report `schemaVersion` + `rulesetVersion`, the `agentHandoff` shape |

⚠️ shadscan's report is **versioned** (`schemaVersion`, `rulesetVersion`, `engineVersion`): scores only compare
within the same ruleset, and the `agentHandoff.actionables` shape this skill parses can change with the schema.
Re-read the JSON before trusting a diff across versions. shadscan also **ships its own agent skills**
(`.agents/skills/migrate-radix-to-base/` — Radix → **Base UI**, our default `ui_base`): ecosystem-first, read
theirs rather than writing our own migration notes.

## Measuring the gates (behaviour, not scripts)

`evals/compliance/` — does an agent follow golden rule 3, registry intake and the data-residency step
when nobody reminds it? Real `claude -p` sessions at three levels of prompt support, graded
deterministically ([README](../evals/compliance/README.md), [first baseline](../evals/compliance/baselines/2026-09-22/README.md)).
Pinned surfaces to re-verify when they move:

| Surface | Upstream (source of truth) | What the harness depends on |
|---|---|---|
| **`claude -p` stream-json** | <https://code.claude.com/docs/en/headless> | `assistant` → `tool_use` blocks, `user` → `tool_result` by `tool_use_id`, the final `result` message's `result` and `total_cost_usd`; flags `--max-budget-usd`, `--allowedTools`, `--disallowedTools` (verified on **2.1.218**) |
| **ECC `skill-comply`** | <https://github.com/affaan-m/ECC/tree/main/skills/skill-comply> (MIT) | the idea only — three strictness levels, trace-then-grade; no code copied |

## Keeping it current (rule zero #4)

Stale grounding is a bug. Two mechanisms:

1. **`docs/vercel-changelog-watch.md`** — the dated watch log for the Vercel/eve and shadcn ecosystems (fetch changelog → classify → apply → log the pass).
2. **Periodic sweep of this index** — walk the upstreams above, verify the pinned APIs/commands still hold, fix what drifted, and note the pass. Past sweeps have caught real breakage: a wrong CLI invocation, a removed utility class, a deprecated option, an API removed two majors ago.

When you add a new "use library X" default anywhere in the skills, **add its row here** — that's what keeps the index the true map of what we know.
