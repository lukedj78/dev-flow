# eve docs coverage map

Every page of <https://eve.dev/docs> mapped to where this skill covers it. Purpose: prove and *maintain* full coverage — when eve adds a docs page, add a row and point it at a reference. The golden rule still holds: this skill encodes the **workflow + conventions**, not a frozen copy — always `[VERIFY]` against `node_modules/eve/docs/` — the published package ships its full docs **and a CHANGELOG**, which is the only place the breaking-change history exists (eve.dev has no changelog page). `npm pack eve@<version>` is enough; you do not need to install it.

> **Verification pass 2026-12-29 against eve@1.30.0 — ten minors, one import path of ours gone, and no step limit per turn any more.**
> Part of the package re-read asked for in dev-flow issue 45. `npm pack` of **1.20.0** and **1.30.0**; `CHANGELOG.md` sliced 1.21.0 → 1.30.0. **94 entries differ in `docs/`**: `experimental/compaction.md` removed, `experimental/harness.md` new, plus two `_parts` includes. `exports`: `./experimental/harness`, `./experimental/agent` (with `/browser` and `/storage`) and `./internal` added; `./experimental/compaction` and `./internal/compiled/*` removed. All `eve/*` imports and doc paths in our references were resolved against both versions: **one** went dead, `eve/experimental/compaction`.
>
> **Behaviour that changes what we tell people (each checked in 1.30.0's `.d.ts`, `dist` or docs):**
> 1. **1.26.0 — no per-turn step limit by default** (50, then 200 since 1.24.0). `limits.sessionUsage` is the only brake left. → `eve-concepts.md` §limits.
> 2. **1.21.0 — `sessionUsage` also takes `{ limit, onExceed: "ask" | "fail" }`.** → `eve-concepts.md` §limits.
> 3. **`experimental.compaction` replaced by `experimental.harness`.** → `eve-concepts.md` `compaction`.
> 4. **1.21.0 — eve's own default model is `google/gemini-helium`**, medium reasoning. We pin ours, so only a config-less agent changes provider. → `eve-concepts.md`, `eve-scaffold.md`, `eve-conventions.md`.
> 5. **1.22.0 — Workflow 5.13.1**; self-hosted Postgres needs `world-postgres` **5.9.0** and `bootstrap` (migrations 0037/0038). → `eve-concepts.md` §Self-hosting.
> 6. **1.28.0 — new runtime ID for workspace members and custom `publicRoutePrefix` deployments**: their earlier sessions are unreachable after the upgrade. → `eve-concepts.md` §Self-hosting.
> 7. **An agent-wide `approval` policy also gates `eve__search` and `eve__skill`.** → `eve-conventions.md` §approval.
>
> **Privacy, for `compliance-audit`:** run-data retention `0` now also covers session-timeout and workflow-tool runs; run, step and event records stay. → `gdpr-ai-act-checklist.md` R4. **Security:** 1.26.0 updates the bundled `parse5` (CVE-2026-133245).
>
> **Only new — registered, not written up:** `createAgent()` embedded agents, `createSleep`, skills over MCP, `slackAttachFilesTool`, transcript selectors, the opt-in QuickJS workflow VM, `ctx.approval.responder` on tools without a `response` policy (1.28.0), tool-output budget 100,000 bytes (1.28.0; the task-output budget in `eve-concepts.md` is a different one), a failed model call failing only its turn (1.28.0).
>
> The baseline for the next weekly run is **1.30.0** — this note keeps the *Verification pass* title so the sweep's grep finds it.

> **Verification pass 2026-12-18 against eve@1.20.0 — eleven minors, one access rule that changes who can answer an approval.**
> Full-suite update on request (not the weekly task). `npm pack` of **1.9.0** and **1.20.0**; cumulative `CHANGELOG.md` from `vercel/eve` `main` (5,079 lines), sliced 1.10.0 → 1.20.0. Releases: **1.10.0 → 1.20.0, 11 minors in 11 days**. **122 files differ in `docs/`**, 7 new (`guides/deployment/data-storage-and-residency.md`, `guides/portable-bundles.md`, `evals/ci.mdx`, `patterns/software-factory.mdx`, three `channels/_parts/board/*`), none removed. `exports` 114 → 118 (`./client/errors`, `./bundle`, `./internal/compiled/*`, `./internal/compiled-artifacts-override`), **none removed**.
>
> **Behaviour that changes code we tell people to write (each checked in 1.20.0's `.d.ts`):**
> 1. **1.10.0 — session routes admit only the session's members.** Approvals answered by a teammate, shared sessions and `eve eval --url` against schedule-started sessions are refused unless `eveChannel({ sessionAccess })` admits the caller; 1.19.0 passes `channelAddress` (`EveSessionAccessContext`, `dist/src/eve-channel/types.d.ts`). → `SKILL.md` step 5.
> 2. **1.10.0 — `eve dev --resume` removed**; durable local recovery is `eve build` + `eve start` + `eve remote connect --url <url> --session <id>`. Our restart test already uses a production build. `localDev()` behind the `withEve`/Vite/Nuxt/TanStack/SvelteKit dev proxies now refuses callers from other machines.
> 3. **1.11.0 — `eve add channel/web` always deploys as Vercel services.** → `eve-web-integration.md`.
> 4. **1.12.0 — Workflow 5.10.1, speculative decisions on by default**; self-hosted Postgres needs `world-postgres` 5.6.3 + `bootstrap` (migrations 0035/0036) and `WORKFLOW_ALLOW_SPECULATIVE_DECISIONS=0` during a rolling deploy; unversioned local run IDs changed. → `eve-concepts.md` §Self-hosting. Compiled `agent-entry.mjs` no longer has a default `agentEntry` export (we import none).
> 5. **1.11.0 — a schedule-started session may now wait for approval or input after a person messages it**; only the turn a dynamic schedule occurrence starts is unattended. `eve-patterns.md` §b ("deny, don't park" for unattended runs) still holds for that turn.
> 6. **1.19.0 — `modelOptions.promptCache.experimentalCacheAwareWaits` (added 1.16.0) moved to `modelOptions.experimentalCacheAwareWaits`**; the nested spelling is gone. We never documented it.
>
> **Privacy, for `compliance-audit`:** 1.14.0 suppresses AI Gateway transcripts whenever `tracePolicy` declines content; the new data-storage page states that no call deletes one person's sessions on demand. → `gdpr-ai-act-checklist.md` R4.
>
> **Only new — registered, not written up:** `eve/bundle` portable bundles (1.12.0), multi-agent deployments via `compiled-artifacts-override` (1.12.0), `ctx.emitData()` / `data.emitted` custom data events and `Session.reply()` (1.11.0), `agent({ models: "*" })` (1.11.0), `modelOptions.gatewayAgentTag` (1.11.0), `nativeCompaction()` / `referenceCompaction()` (1.13.0), `responseModelId` on `model.settled` (1.13.0), `experimental.eagerToolExecution` (1.12.0), `getCurrentAuth()` from `eve/context` (1.12.0), Slack native Stop button + `onStop` (1.16.0), `eve/nuxt` `remote` (1.17.0), `credentials` on `Client`/`useEveAgent` (1.17.0), `surfaceEvents({ omitReply })` and `web_search` stubs in evals (1.19.0), `preserveAuthAttributes` (1.20.0), ~20 new `eve add connection/*` registry items (Jira, GitLab, Cloudflare, Resend, Attio, Exa…). `read_file`/`edit_file` stop at 20 MiB (1.12.0).
>
> (Baseline for the pass above: **1.20.0**.)

> **Verification pass 2026-12-07 against eve@1.9.0 — thirteen releases, and two of our claims had been false since 1.0.0.**
> Scheduled weekly sweep. `npm pack` of **1.4.0** (the real baseline — see the last paragraph) and **1.9.0**. The package now ships **only its own release's changelog**, so the cumulative `CHANGELOG.md` came from `vercel/eve` at tag `eve@1.9.0` (4,706 lines). Releases: 1.0.1 and 1.0.2 already counted, then **1.1.0 → 1.9.0, 13 stable in 14 days** from the 1.4.0 pin (1.5.0, 1.6.0, 1.6.1, 1.7.0, 1.8.0, 1.9.0 after it). **102 entries differ in `docs/`**: 6 new pages, 4 directories moved to where their site URL already pointed (`observability/`, `guides/dynamic-capabilities/`, `human-in-the-loop.md`, `dynamic-schedules.mdx`), and `_parts/` includes everywhere. `exports` 106 → 114, **none removed**. Same three surfaces as 11-24, measured on both versions: **5 doc paths** went dead between them (all moves); **0 subpaths**.
>
> **Wrong in our files — not stale, wrong — and missed by the 1.0.1 and 1.4.0 passes because those measured paths and identifiers, not behaviour:**
> 1. **Static schedules run on Vercel *Schedules*, not Cron Jobs — since 1.0.0** (#6087). We said every `defineSchedule` became a legacy Cron Job with Hobby's once-a-day limit. Corrected in `eve-capabilities.md` §Schedule from 1.9.0's `docs/schedules.mdx`: private function, `eve.<path>` names, renaming a file makes a new schedule, no retry, Vercel CLI ≥ 65.14.0 for `withEve` builds (before 62.7.0 schedules drop silently).
> 2. **Dynamic schedules: both reasons we gave for "you cannot turn it on" are gone from eve.** Preview and custom environments allowed **since 1.0.0** (#5946); the `production deployments only` error is absent from the 1.4.0 and 1.9.0 `dist`. ⚠️ **The changelog and the `dist` disagree by silence**: the *"gated by an organization-level feature flag"* sentence left the docs between 0.91.0 and 1.4.0 with **no changelog entry at all**. Since the flag is Vercel's, the artefact proves only that eve stopped saying it — written as `[VERIFY]` on a preview deployment, not as lifted. **1.6.0** promoted the API to `eve/schedules` (`eve/experimental/schedules` still exported — both checked in `exports`). Landed in `eve-capabilities.md` §Schedule and `eve-patterns.md` §4 (the primitive is now evaluated first, the recipe is the fallback and its invariants the checklist).
> 3. **"Upgrading eve strands every session, on Postgres alike"** — no longer a law. eve 1.7 + `world-postgres` 5.5.2 have **deployment routing** (`WORKFLOW_POSTGRES_DEPLOYMENT_ID` per build; new page `guides/deployment/postgres-multi-deployment.md`). `eve-concepts.md` §Self-hosting owns it; `eve-scaffold.md`'s world table and its 🔴 now point there instead of contradicting it.
>
> **Breaking, by the release that introduced it (read from the `CHANGELOG`, each checked in 1.9.0's `.d.ts`/`dist`):**
> 1. **1.5.0** — `routeAuth` honours only `HttpError` instances (`eve/channels/auth`; `ForbiddenError`/`UnauthenticatedError` now extend it, `TooManyRequestsError` new). A custom error carrying a `Response` no longer reaches the client. → `eve-scaffold.md` auth bullet.
> 2. **1.5.0** — eve reserves `/eve/v1/` at compile time; `@eve/board`'s wake route moved to `POST /eve/v1/board/wake` (old one served for one release). None of our examples route there — recorded only. Also Workflow 5.8 (spec 10; `world-postgres` 5.5.0 needs migration 0033 via `bootstrap`). → `eve-concepts.md` §Self-hosting.
> 3. **1.6.0** — **MCP `experimental.events`**: `eve__subscription_get`, the per-connection `events_get_subscription`/`events_unsubscribe` and the hashed `events_subscribe_<hash>` tools are removed; events are found with `eve__search` and subscribed with one `eve__subscribe { source, event, input, ttlMs }`; `tools.allow` lists that name other tools now offer **no** events. Our references never documented those tools (the 2026-10-16 watch row stands as history) — recorded only.
> 4. **1.6.0** — self-modification subagent `agent` → **`modify`** (`self__modify`, mount `self`, config `agent/extensions/self/extension.ts`), and the local one now runs on **`HostSandbox` — the real host shell and filesystem**, POSIX only. → `eve-capabilities.md` §Extension ②, with eve's own tunnel warning: a proxy in front of `eve dev` hands host access to whoever `localDev()` accepts.
> 5. **1.6.0** — a Vercel build **fails when agents in one deployment resolve to different eve versions** (`CORRUPTED_EVENT_LOG` otherwise — string confirmed in `dist`). → `eve-scaffold.md` §2.
> 6. **1.7.0** — OpenAI Responses models compact **on OpenAI**, keeping the **encrypted record** as history. → `eve-concepts.md` `compaction`. Not an EU-sovereignty change (same provider the turn already goes to), so `eu-data-sovereignty.md` §4.10 untouched; it is a readability/DSAR fact.
> 7. **1.8.0** — Workflow 5.9 (`world-postgres` 5.5.3, migration 0034 for pre-5.0 databases); `withEve` writes `.vercel/output/config.json` only during `next build`. First → `eve-concepts.md`; second recorded only.
>
> **A security floor, from a Bug Fixes line: eve ≥ 1.7.0.** Before it, a tool call that paused for a connection sign-in **resumed without the approval its policy required** (#7022). → `eve-conventions.md` §approval (the rule), and `compliance-audit/references/gdpr-ai-act-checklist.md`, whose *credit where due* line counted eve approvals as satisfied Art. 14 oversight with no version condition — now credited only at ≥ 1.7.0 when a gated tool needs a sign-in.
>
> **Only new — registered, not written up:** `tools/code-mode` (1.5.0), `sandbox/host` (1.6.0), `experimental/compaction` (1.7.0), `extensions/video`, `API-INDEX.md` — rows below, ⏳/↪. Also new and not covered: channel `experimental.subscriptions` and GitHub webhook subscriptions (1.6.0), `TurnFailedError`/`SessionFailedError` on `eve/client`, `t.session({ history })` in evals, `getStepMetadata()`, `createEveHandle()` for SvelteKit, `credentials: { npm: true }` on Vercel Sandbox, Slack `onView` modals, `supersede: "append"` on memory slots. All identifiers above present in 1.9.0's `.d.ts`.
>
> **Doc paths fixed:** `eve-concepts.md:3`, `eve-conventions.md` (two instrumentation paths → `observability/`), `eve-patterns.md` (`human-in-the-loop.md`), and the table row for `dynamic-schedules`.
>
> **The baseline the sweep's own instruction finds is wrong.** `grep 'Verification pass … against eve@'` returns **0.91.0**, because the 11-17 and 11-24 notes were titled *Coverage pass* and the pin moved to 1.4.0 in commit `e94cbac`. This note uses the *Verification pass* title again so the next run's grep lands on **1.9.0**. The scaffold pin itself is untouched: it lives in each project's `meta.json#stack_config.eve_version`, and moving a project is that project's decision.

> **Coverage pass 2026-11-24 against `eve@1.4.0` — scripted from the skill's own text, same three surfaces as the 1.0.1 measurement.**
> Installed package (`docs/`, `dist/**/*.d.ts`, `package.json#exports`: 106 entries). Scope: `SKILL.md` + every `references/*.md` except `contracts.md`/`ai-elements.md` (they cite dev-flow and shadcn docs, not eve's). A `/docs/…` URL counts as live if a file **or** a page's frontmatter `url:` matches — 1.4.0 keeps the old site URLs for moved pages (`/human-in-the-loop`, `/guides/dynamic-capabilities`, `/observability/{instrumentation,otel,agent-runs}`), so the website link survives where the file path does not.
>
> | | measured |
> |---|---|
> | cited eve doc paths | **19 of 107 dead** — 4 only in history (`guides/acp`, `guides/instrumentation.md`, `prepare-for-1-0`, `introduction`); **15 needed action**: 7 in other files (below), the rest table rows fixed here |
> | imported eve subpaths | **9 of 66 missing** — 5 are recorded as removed in the text; **4 live** |
> | named identifiers | **8 of 85 not declared** in `dist` — 6 are recorded as removed/non-existent; **2 live** |
>
> **Live problems in other files (not fixed here — for the maintainer):**
> - `eve-concepts.md:3` — `/docs/guides/state` → `concepts/state.md`; `/docs/guides/dynamic-workflows` has no page (the `workflow` tool is in `concepts/built-in-tools.md`).
> - `eve-concepts.md:9` — "the bundled `docs/guides/evaluate.md` is the source" → `docs/guides/decide.md`.
> - `eve-conventions.md:303` — `/docs/installation` → `getting-started.mdx` (model credentials).
> - `eve-conventions.md:544` — `docs/guides/instrumentation-providers.md` → `guides/instrumentation/instrumentation.mdx` (where `tracePolicy` is now).
> - `eve-conventions.md:590` — `docs/observability/instrumentation-migration.md`: gone, no successor.
> - `eve-conventions.md:599` — `node_modules/eve/docs/observability/otel.mdx` → `docs/guides/instrumentation/otel.mdx`.
> - `eve-capabilities.md:883-885` — `eve/self-modification/local`, `/remote` and the bare `eve/self-modification` alias are **not exported**; 1.4.0 has `eve/extensions/self-modification/{local,remote}` and no bare alias.
> - `eve-capabilities.md:826` — `eve/extensions/code/tools` (the deprecated `gh`) is **gone**; `eve/extensions/code/sandbox` is still exported.
> - `eve-conventions.md:18` — the per-tool subpath list still includes `/todo` (removed 0.65.0, as `eve-concepts.md:69` says) and omits `/edit_file`.
> - `eve-capabilities.md:367` — the code block still does `import { parseInputResponses } from "eve/client"`. The name is also absent from 1.4.0, so the warning at :352 holds and the example should go.
>
> **Fixed in this file's table:** `connections/overview`, `client/overview`, `frontend/overview`, `deployment/overview` and `evals/overview` became `index`. `guides/evaluate` became `guides/decide`, `guides/instrumentation-providers` became `guides/instrumentation/instrumentation`, and `patterns/dynamic-scheduling` became `experimental/dynamic-schedules`. `tools/tasks-upgrade`, `observability/instrumentation-migration` and `tutorial/*` are struck through as gone. The `microsandbox` sandbox page was dropped, and the Workflow row's `experimental_workflow()` became `workflow()`.
> **Not done:** about 20 pages in 1.4.0 have no row yet: `channels/{a2a,board,recall}`, `concepts/{project-structure,session-views-and-selectors}`, `experimental/custom-skills`, `extensions/self-improvement`, `patterns/ambient-listening`, `reference/agent-files`, `sandbox/{custom-providers,troubleshooting}`, `guides/frontend/{vite,use-eve-agent,use-eve-agent-solid}`, the new **`guides/upgrade/*`** set (7 pages), and `use-cases`. Runtime behaviour is still not measured by this pass.

> **Coverage pass 2026-11-05 (second session) against eve@0.91.0 — nine pages read, and 1.0 is still an RC.**
> The session was asked for "the eve 1.0 migration". **1.0.0 stable does not exist**: npm `latest` is
> `1.0.0-rc.5` (published 2026-11-05) and the newest stable is `0.91.0`, so migrating *to 1.0* would mean
> writing our skills against a release candidate. The work split cleanly instead, because **all nine pages at
> issue already exist at 0.91.0, the version we pin** — so this is coverage at our own version, not a bet on
> the RC. (The only one absent from rc.5 is `prepare-for-1-0.md`, which makes sense: it is the guide for
> getting *to* 1.0.)
>
> **① One claim of ours was wrong for three passes, and no pass caught it because every pass asked the wrong
> question.** `SKILL.md` said eve's scaffold default is `openai/gpt-5.6-luna-fast` — a string with **zero
> occurrences** in the `dist` of 0.80.1, 0.91.0 *or* rc.5. The shipped
> `dist/src/shared/default-agent-model.d.ts` declares `DEFAULT_AGENT_MODEL_ID = "openai/gpt-6-luna-fast"` and
> `DEFAULT_AGENT_REASONING = "high"`. The passes of 10-03, 10-19 and 11-05 all checked what eve had *removed
> or renamed*; none checked what it **defaults to**, which is not a rename and so never appears in a changelog
> diff. Also recovered: the default is **per connection** (Gateway and OpenAI → `gpt-6-luna-fast`, Anthropic →
> `claude-sonnet-5`), a nuance the old line flattened.
>
> **② The largest gap was `evals/tool-stubs`, and its sharp edge is a default rather than an API.** Stubs fix
> what a tool returns, for local *and* deployed agents, with no mock to deploy. **When no rule matches, eve
> runs the real tool** — so a typo in `tool` produces a *passing* eval that quietly exercised production, and
> eve's own warning about unmatched rules **does not fail the eval**. Plus the grant's real scope: the
> `allowToolStubs` permission is checked **only at session creation**, after which anyone the channel admits to
> that session can use its stubs — which makes it deployment-wide in effect, not caller-wide, and makes "a
> separate eval deployment" the honest answer for a multi-tenant product.
>
> **③ A deliberate ⛔ was reversed, and the reversal is recorded rather than quietly flipped.**
> `memory/custom-provider` had been declined as framework work no product asks for. Reading it showed the
> judgement was right about provider-*building* and wrong about the page: four of its rules bind anyone who
> merely uses a slot — recall is a **user-role message, never a system instruction** (memory is an injection
> surface), a message **without an `id` accumulates a copy every turn** into every later model call, a
> `capture["turn.completed"]` failure is **only logged**, and *include the scope key in the query itself, not
> as a filter after a global search* is the multi-tenant rule in one sentence.
>
> **④ One pattern of ours was confirmed by eve and completed by it.** `eve-patterns.md` §10 had argued the
> outbox case before eve documented it; eve's page reaches the same conclusion and supplies what we lacked —
> and one trap we did not know: ⚠️ **on a built-in channel, an authored `events` handler replaces the built-in
> handler for that event key**, so attaching a notification to `turn.settled` can silently remove behaviour you
> depend on.
>
> **⑤ The self-hosting pair carries a release-planning fact, not an ops detail**: upgrading eve **strands every
> session the previous version built**, on the local *and* Postgres worlds alike — history readable, cannot
> resume, a new message starts a replacement with `ctx.session.predecessor`. Only Vercel Workflow carries runs
> across. And the Postgres world stores inputs, outputs and stream contents **unencrypted**, which is a
> `compliance-audit` register entry wherever it is used.
>
> **Still open, and still deliberately**: the 1.0 docs reorganisation (`overview.mdx` → `index.mdx`, channels
> as directories, `tutorial/` deleted, `guides/evaluate` → `guides/decide.md`, `observability/*` under
> `guides/instrumentation/`) is **RC-only** — at 0.91.0 the current paths stand, so the rows below resolve
> today and break the day we take 1.0. ~~**The pin stays `eve@0.91.0` until 1.0.0 ships stable.**~~ **Lifted 2026-11-18** — see below.
>
> 🔴 **Both halves of that sentence are now settled, and the prediction was wrong. Measured 2026-11-17
> against `eve@1.0.1`** (published 2026-11-16; `1.0.0` on 2026-11-15), after `freshness.py` reported the
> pin's condition met:
>
> | | expected | measured |
> |---|---|---|
> | doc paths this file cites | *"break the day we take 1.0"* | **4 of 39** — `channels/overview`, `tools/overview`, `evals/overview` (all renamed to `index`) and `prepare-for-1-0` (gone, as it should be) |
> | eve subpaths our references import | — | **32 of 32 still exported** (the package goes 102 → 105 entries) |
> | runtime behaviour | — | ⚠️ **not measurable from the artefact.** This is the half a script cannot do, and the reason the scaffold pin is still a decision rather than a bump |
>
> The docs reorganised rather than broke: every channel went from `channels/slack.mdx` to
> `channels/slack/{index,reference}.mdx`, and two channels are new (`a2a`, `recall`). 113 → 124 pages.
> So **taking 1.0 is a small job, not the large one this note assumed** — but it is still a job, and
> what it costs is a re-read of behaviour, not a path rewrite. `eve-scaffold.md` still pins
> ~~`eve@0.91.0`; moving it changes what every new project installs.~~ **Taken 2026-11-18: the pin is lifted and the scaffold is `eve@1.0.1`** (`SKILL.md`, `eve-scaffold.md`, `eve-capabilities.md`). A third surface was measured before deciding — the **identifiers** our imports name: **37 of 38** are still declared in 1.0.1, and the 38th, `parseInputResponses`, turns out to exist in **neither** version, so it was an invented API this file had been carrying rather than anything the move broke (corrected in `eve-capabilities.md`). Runtime behaviour stays unmeasured by construction: the first project on 1.0.1 is where it is learned.

> **Verification pass 2026-11-05 against eve@0.91.0 and 1.0.0-rc.5 — the pre-1.0 cleanup, and `latest` is now an RC.**
> `npm pack` of **0.80.1, 0.91.0 and 1.0.0-rc.5**, the cumulative `CHANGELOG` from `vercel/eve` (**24 releases**
> between them), `diff -rq` of the `docs/` trees, and the shipped `.d.ts` for every identifier below.
>
> **① `latest` is `1.0.0-rc.5`; there is no stable `latest` any more.** eve's only other npm tag is a stale
> `beta: 0.6.0-beta.20`. The last stable is **0.91.0** (2026-10-30); `1.0.0-rc.0` landed the next day and rc.5
> the day of this pass. Our scaffold said `npx eve@latest init`, so **from 2026-10-31 it would have handed every
> new project a release candidate** — pinned at the time to `eve@0.91.0` in `SKILL.md`, `eve-scaffold.md` and
> `eve-capabilities.md`. This is the first time `latest` has not been the version to build on, and it makes
> `@latest` in a scaffold command a standing hazard rather than a convenience.
>
> **② eve ships its own migration guide, and we had not read it: `docs/guides/prepare-for-1-0.md` (277 lines,
> 17 sections).** The important discovery is *when* its contents apply. Checked identifier by identifier against
> both `dist` trees: **`streamReconnectPolicy`, `retryableErrorStatuses`, `MemoryToolDefinition` and
> `EVE_SESSION_NOT_ACTIVE` are already absent at 0.91.0**, and `eveVercelOidc`, `retryableStatuses`, `EveError`,
> `info_forbidden`, `allowAgentInfo`, `defineMcpClientConnection`, `MemoryToolSet` and `--show-tools` are already
> present. **So the whole pre-1.0 cleanup landed in the 0.84.0 wave — pinning 0.91.0 does not avoid it.** That
> corrects the obvious assumption: the breaking surface is not "1.0", it is 0.84.0, which we are already past.
>
> **③ Nine identifiers of ours were wrong against the shipped `dist`, not merely aged.** Each verified by counting
> occurrences in both trees rather than trusting the changelog: `approvedTools` (14 files at 0.80.1 → **0**, with
> `approvalKey`, when tools and connections merged onto one `Approval` contract), `maxInputTokensPerSession` /
> `maxOutputTokensPerSession` / `maxTokenCostUsdPerSession` (13 → **0** each, replaced by one `limits.sessionUsage`
> **function** whose default — read from `agent-definition.d.ts` — is
> `({ window }) => window.inputTokens - window.cacheReadTokens >= 40_000_000`, so **cache reads no longer count**),
> `calledSubagent` → `calledAgent`, `loadedSkill` → `calledSkill`, `noFailedActions` → `noFailedCalls`, and
> `remoteUrl`, which at 0.91.0 survives only inside a vendored third-party SDK — an eval still carrying it does not
> fail loudly, it just never matches.
>
> **④ The changelog was wrong twice and the `dist` settled it, in both directions.** It says `decide` takes `signal`
> *instead of* `abortSignal`, which reads as a removal: `abortSignal` is in **122 files** at 0.91.0 and is still a
> field of `ApprovalContext`, so only `decide`'s own parameter moved. And `thresholdPercent` is still in the `dist`
> (46 occurrences) while the **authored** field is `compaction.threshold` — the old name survives in the internal
> and compiled types and in a dynamic subagent's serialized config, and authoring it *fails validation*. Counting
> occurrences is not enough on its own; the question is which surface the name is on.
>
> **⑤ Two changes whose names did not move, which is the dangerous kind.** `limits.sessionTimeoutMs` became an
> **idle** timeout in 0.82.0 — the window restarts each time a turn settles and never fires while a turn is open —
> so our "30 days from creation" was describing different behaviour under the same field. And `once()` now remembers
> the latest approval *or denial* per resolved tool, which a custom policy must return **unchanged** to reuse consent.
>
> **⑥ One addition worth more than the corrections: `ApprovalContext.toolAnnotations`.** For a *connection's* tool it
> carries the server's own MCP `ToolAnnotations` — `readOnlyHint`, `destructiveHint`, `idempotentHint`,
> `openWorldHint` — so an approval policy can demand a person only for what the server itself calls destructive,
> instead of matching tool names by hand. eve's own type states the limit: *hints are only as trustworthy as the
> server*, and they are absent for authored tools. Written up in `eve-conventions.md` with that caveat attached,
> because a `readOnlyHint: true` from a third party is unknown, never safe.
>
> **Also applied**: `agent.reset()` → **`agent.newSession()`** in `ai-elements.md` (and the reason — `end()` retires
> the session server-side, which eve's guide says is the wrong call behind a New-chat button, while `clear()` wipes
> context inside the same session); `source.reset()` → `source.end()`. **Verified unaffected**: we already prescribe
> `defineMcpClientConnection` and `export default defineAgent(...)`, and we nowhere do bare `workflow` imports,
> `client.info()` from a browser, `MemoryToolDefinition`, `streamReconnectPolicy` or `session.snapshot()` — five of
> the guide's 17 sections cost us nothing. `eve set --reasoning` is **correct as written**: the guide renames the
> *display* flags (`--tools` → `--show-tools`) and says model-effort `--reasoning` is unchanged.
>
> **Deliberately not done, and this is the next deep item**: the docs tree moved **87 pages changed, 32 new,
> 26 removed** between 0.80.1 and rc.5 — `overview.mdx` → `index.mdx` throughout, channels becoming directories,
> `tutorial/` deleted in rc.1, `guides/evaluate` → `guides/decide.md`, `observability/*` folded under
> `guides/instrumentation/`. **Most of that is 1.0-only**: at 0.91.0 the `overview.mdx` names still stand, so the
> coverage rows below resolve against the version we pin and will break the day we take 1.0.
> **Baseline for the next pass: 0.91.0 stable / 1.0.0-rc.5.**
>
> ✅ **Closed 2026-11-05 (same day, second session) — see the note above this one.** This list said nine pages
> were "new at 0.91.0 and uncovered", and **two of those nine were already in the table**: the
> `durable-cross-channel-notifications` row was ✅, and `memory/custom-provider` was a **deliberate ⛔**, not a
> gap. The list was built by diffing the docs tree and never checked against the table it was describing, which
> is the exact mistake this file exists to prevent. Six were genuinely missing, the seventh was a decision to
> revisit (and it was reversed, with the reason in its row), and all nine now resolve.

> **Verification pass 2026-10-19 against eve@0.80.1 — thirteen releases, a namespace, and a reversed security rule.**
> `npm pack` of **0.75.1 and 0.80.1**, `diff -rq` of the two `docs/` trees (**49 pages differ, 1 new**:
> `guides/frontend/tanstack`), the `CHANGELOG` from 0.76.0 forward, and the shipped `.d.ts`, `dist` and
> `exports` map for every identifier below. Thirteen stable releases in ten days (0.76.0 → 0.80.1).
>
> **① The `eve` namespace, with no aliases** (0.76.0). `load_skill` → `eve__skill` (input `{ name }`),
> `connection_search`/`connection_execute` → `eve__search`/`eve__tool`, `task_wait`/`task_cancel` →
> `eve__task_wait`/`eve__task_cancel`, `final_output` → `eve__reply`; `eve`/`eve__*` names fail the
> build, a connection owns `<name>__*`, saved connection "always approve" decisions reset. In the
> package: `./tools/load_skill` **gone from `exports`**, `"task_wait"`/`"final_output"` **0** in `dist`,
> `eve__task_wait` 13, `eve__skill` 20; the four `load_skill` hits left are the retired-name table and
> the replay shim that fills `name` from `input.skill`. Fixed in `eve-conventions.md` §Built-in default
> harness + §Import map, `eve-concepts.md` §Default harness + §Tasks, `eve-capabilities.md` §Skill +
> §Connection, `eve-evals.md` (`loadedSkill`, and `calledTool` now **throws** on retired names —
> before, `notCalledTool` on them always passed), `eve-patterns.md`, and the repo's `CONTEXT.md`.
>
> **② Approval is consent, not a loan of identity** (0.78.0, reversing the earlier rule). An approved
> call now always runs as the **requester**; before, a call approved by someone else ran with the
> approver's credentials — a privilege escalation. 0.79.1 adds `ctx.approval.responder.getToken()` for
> a tool that deliberately acts as the approver (`readonly responder: SessionAuthContext` in the
> `.d.ts`). We had never written the old rule down, so nothing was false; the new invariant is in
> `eve-conventions.md` §Durability (with `approval.prompt` 0.79.0 and connection `toolAnnotations`),
> and the **below-0.78 finding** in `compliance-audit` next to the task-ownership note. The task
> ownership hole itself is **unchanged** — `tools/tasks.md` still says eve does not check which
> caller started a task.
>
> **③ GitHub left `eve/extensions/code`** (0.76.0) for `eve/extensions/git` (+ `/tools`, `/sandbox`,
> all three new in `exports`); `code({})` no longer contributes `code__gh`/`code__pr`; the old
> surface is `@deprecated` in the `.d.ts`. 0.80.0 adds `git({ github: { authorize } })`, which gates
> caller × repository, not operations. `eve-capabilities.md` §Extension.
>
> **④ Tracing now decides transcript retention** (0.80.0). Private and unknown-audience sessions outside
> development request Workflow deletion at run end; `experimental.workflow.retention` overrides
> (`readonly retention?` in `shared/agent-definition.d.ts`; `experimental_retention` must be `0` or
> `"default"` in `dist`). The `@workflow/core` `.d.ts` adds what the changelog does not: **a World that
> does not recognise the value keeps the data**. `eve-conventions.md` §Observability (new subsection)
> and `compliance-audit` R4.
>
> **⑤ Smaller breaks.** Dynamic schedules gain `update`; **custom providers must implement it**, and a
> payload replacement makes the updater the creator (0.76.0, `operation: "create" | "update"` in the
> `.d.ts`) — `eve-patterns.md` §4, beside the recipe, as the rule says. `AssertionResult.score`/
> `threshold`/`passed` optional and `t.score()` added (0.79.0) — `eve-evals.md`. `read_file`'s output
> `image` → `file`, with PDFs (0.77.0; `file?: { …, pages? }` in `tools/provided/read-file.d.ts`).
> `eve/vue`/`eve/svelte` drop the internal `Session*` projection types (0.77.0; 0 hits in all three
> framework `.d.ts`). Peers: **`ai ^7.0.137`** (0.77.0) and **`chat ^4.42.0`** (0.80.0, chat 4.41 breaks
> Workflow DevKit) — `eve-channels.md`, whose 0.47.6 note pinned the adapters at 4.39.0.
>
> **⑥ Wrong before this range, and caught only because this pass read `exports`.** The `todo` tool
> and `eve/tools/todo` were **removed in 0.65.0** — inside the range the 2026-10-03 pass covered — and
> four of our lines still listed it as always-on, plus an import-map row. Worse than stale: 0.65.0 makes
> an `agent/tools/todo.ts` **fail the build even as a `disableTool()` sentinel**, so a hardening step
> that copied our list would have broken the agent. Fixed in `eve-conventions.md` and
> `eve-concepts.md`. And **the span-contract file we cite is gone**: `dist/src/tracing/agent-span-contract.js`
> does not exist at 0.80.1, because 0.79.0 moved spans onto a shared library published in 0.80.1 as
> `@vercel/agent-runs`. Schema version is still **4** (inline in `dist`), the four span names still
> occur — `eve-conventions.md` now says where to grep.
>
> **Changelog vs `dist`.** No contradiction this time, but two places where the shipped source said
> more: the retention request can be silently ignored by a World (④), and the `load_skill` hits in
> `dist` look like a surviving alias until you read them — they are the *refusal* table (①).
>
> **Noted, not written up.** `webSearch({ provider: "native" })` (0.76.0; recorded as a processor
> choice in `eve-concepts.md` and `eu-data-sovereignty.md` §4.10); eve downloading attachment links
> itself and `uploadPolicy` on every staged file (0.77.0, a paragraph in `eve-channels.md`);
> stranded sessions, `SessionStrandedError` and `ctx.session.predecessor` + `transcriptReducer()`
> (0.76.1–0.76.2); `modelOptions.promptCache` for a 1-hour Anthropic cache (0.76.2); sandbox commands
> get `AI_AGENT=eve` (0.78.0); a 10-minute stalled-stream timeout (0.77.0); `followIdle: false`
> (0.79.1, already in `eve-web-integration.md`); experimental Connect event subscriptions (0.80.0).
> `eve-web-integration.md` was re-verified against 0.80.1 the same morning (commit 90afb85).

> **Verification pass 2026-08-12 against eve@0.31.3.** All 15 cited subpaths and all 16 cited exports exist; `eve add` / `eve registry` / `eve extension build` / `eve channels list` confirmed (and no `eve channels add`, as documented). The Slack hook set and `ctx.*` surface match. **One table was wrong**: the channel-kind list — `channel/linear` does not exist (it is `channel/linear-agent`, or the `eve add linear` bundle), `teams`/`telegram`/`twilio` are hand-authored rather than registry items, and `twilio` was missing entirely.
>
> **Verification pass 2026-08-16 against eve@0.38.3** (eve shipped 0.32.0 through 0.38.3 in the four
> days since the last pass — pulled `npm pack eve@0.38.3` and read `CHANGELOG.md` + `docs/`, same
> technique). CLI surface, auth fallback, and channel-kind list from the previous pass all still hold.
> **Four things had drifted**: ① **eve's own scaffold default model changed in 0.36.0** from
> `anthropic/claude-sonnet-5` to `zai/glm-5.2` — this skill's *recommendation* is unchanged, but three
> files described it as "the scaffold default," which stopped being true; ② **`defineDynamic` dropped
> `fallback`** in 0.33.0 — every matching handler must now return a concrete model/tool/instruction,
> no compiled fallback; ③ **frontend agent bindings renamed `stop()` → `cancel()`** in 0.38.0; ④
> separately (not itself a change this pass — shipped 0.33.0, just never logged before), the `eve`
> channel's default `turnPolicy` (**`"steer"`**, cancel-and-replace on an overlapping send) was
> documented backwards as a hard reject/queue in two files. All four fixed, across six files:
> `eve-scaffold.md`, `eve-conventions.md`, `eve-concepts.md`, `SKILL.md`, `ai-elements.md`, and
> `eve-web-integration.md`. Not re-verified this pass (logged for the next one): the 0.31.0
> session/channel API surface already covered by the 08-12 pass, and the newer 0.37.x background-tasks
> / MCP-channel-route / Vercel-Sandbox-Drives surfaces, which this skill doesn't document yet.
>
> **Rebase note, 2026-08-16, landing the standalone `eve-channels.md`** (per-surface Telegram /
> Discord / Teams / WhatsApp guides, proposed 2026-08-06, predates the 08-12 channel-table fix
> above). Its three section headers claimed `eve add channel/telegram` and `eve add channel/teams`
> and `eve add channel/chat-sdk-whatsapp` — checked against `eve@0.38.3`'s own docs (`telegram.mdx`
> / `teams.mdx` show hand-authored setup only, `channel/discord` is the one of the three that is
> real and documented, `chat-sdk.mdx` confirms WhatsApp rides the Chat SDK with no registry item
> of its own) and corrected to match §Channel's already-verified table instead of re-diverging
> from it. The Linear §Channel subsection this branch predates was kept in place rather than
> dropped by the merge.
>
> **Verification pass 2026-10-09 against eve@0.75.1 — ten releases, and one rename with no alias.**
> `npm pack eve@0.75.1`, its `CHANGELOG` from 0.71.0 forward, and the shipped `.d.ts` for every
> identifier below. Ten stable releases in six days (0.71.1 → 0.75.1). **The method earned its keep
> twice**, in both directions:
>
> **① `evaluate` is `decide`, and in eve there is no alias** (0.72.0). eve follows the AI SDK's rename
> of *evaluation* to **decisions** and moves to `ai@7.0.128`: `evaluate` from `eve/ai` is now
> **`decide`**, and `auto` and `t.judge(...)` take an `Experimental_DecisionModel` such as
> `provider.decisionModel(...)`. The difference that matters is one the changelog does not state:
> **the AI SDK keeps `@deprecated` aliases** (`experimental_evaluate` → `experimental_decide`,
> `Experimental_EvaluationModel` → `Experimental_DecisionModel`, and the whole event family), while
> **`eve/ai` exports no `evaluate` at all** — zero occurrences in 0.75.1's `index.d.ts`. So AI SDK
> code keeps compiling with a warning and eve code **fails to resolve**. This is the *third* move of
> this surface (`autoModel` → `auto` at 0.60.0, the subpath to `eve/ai`, now the name), and it was
> documented in nine of our files. Corrected in `eve-patterns.md` §13, `eve-scaffold.md`,
> `eve-concepts.md`, `eve-evals.md`, `eu-data-sovereignty.md` §4.10 and `resources.md`. Extensions
> built against the older `tool`/`dynamicTool` capability must be rebuilt against this release.
>
> **② The changelog would have made us break a correct page.** It says `defineInstrumentation` no
> longer supports **`action.*` handlers** (use `tool.call.started` / `.completed` / `.failed`,
> `InstrumentationToolCall*`, `InstrumentationToolOutput`, and read `event.toolName` rather than
> `event.name`; one `execute_tool` span replaces the `agent.action` wrapper plus its tool child,
> trace schema still version 4). Read as prose that looks like "the `action.*` events are gone" — and
> **`action.result` and `action.partial` are still there**, 56 and 34 occurrences in `dist`, because
> those are *stream* events and the removal is about *instrumentation handlers*. Two different
> surfaces, one prefix. Our hook list in `eve-capabilities.md` §Hook and the stream list in
> `eve-concepts.md` cite the stream events and were **correctly left alone**. We document no
> `action.*` instrumentation handler, so nothing needed fixing — which is only knowable by looking.
>
> **③ 0.72.0 closed half of the task-ownership hole this file recorded on 2026-10-03.** An approval
> with no `response` policy can now be approved or cancelled **only by the principal whose turn
> requested the call**, so a shared thread no longer lets someone else run a tool under the
> requester's turn; a tool needing other approvers declares `approval.response`. 0.75.0 extends it to
> subagents — a subagent's approval stays open on the parent until the subagent settles it, and a
> typed `approve` answers it on text-only channels (Linq, Twilio, Linear). **The half still open** is
> reading and continuing: ownership landed on *approvals*, not on tasks, so `task_wait`,
> `task_cancel`, the `[Tasks]` note and a continued `serve` task keeping an earlier caller's state
> are unchanged. Noted in `eve-concepts.md` §Tasks rather than deleted.
>
> **④ Trace sampling is wider than we wrote, and has an opt-out we missed** (0.75.1). eve configures
> 100% sampling whenever **it** creates the Vercel project — `eve link`, `eve deploy`, *and*
> integration setup, not `eve deploy` alone as our §Observability said — for all environments;
> existing projects keep their settings, and **`eve deploy --no-trace-sampling` skips it**. Corrected
> in `eve-conventions.md`.
>
> **⑤ Renames and splits, each verified in `dist` or `exports`:** custom sandbox provider handles
> `onSessionStop()` → **`onSandboxStop()`** and `onSessionDelete()` → **`onSandboxDelete()`**, plus a
> new **`onSessionEnd()`** called when a durable session completes, expires or fails (0.75.0; only
> `defineSandboxProvider()` implementations are affected) → `eve-concepts.md` §Sandbox.
> **Self-modification split** into `eve/self-modification/local` and `/remote`, with the bare
> subpath an alias for *local* that now **rejects `deployed`** (0.73.0) → `eve-capabilities.md`.
> **Schedule creation no longer accepts an initial state** (active by default; enable/disable after),
> and subscriptions **default to Vercel Schedules in production, process-local under `eve dev`**
> (0.74.0–0.75.0) → `eve-capabilities.md` §Schedule.
>
> **⑥ New and experimental: `defineDynamicSchedules`** (0.74.0) — direct operation tools, optional
> `preparePayload`, **top-level per-operation approval**, **creator-bound execution**, and a create
> approval that receives the *prepared* data and **rejects a changed result before writing**;
> `ctx.session.schedule` exposes scheduled-turn provenance without auth attributes. That is a
> first-party primitive for `eve-patterns.md` §4, which until now was a hand-rolled dispatcher.
> Recorded there **beside** the recipe rather than replacing it: the recipe owes nothing to an
> experimental API and its invariants are the checklist for trusting this one.
>
> **⑦ Noted, not yet written up.** `mcpChannel({ skills: true })` serves the agent's skills as
> **SEP-2640** under `skill://` with per-file size and SHA-256, and `{ tools: true }` publishes the
> agent's own tools next to `agent_*`; `trustedForwarders` + the `eve-forwarded-principal` header and
> `forwardPrincipal` let one agent run a tool as the user another forwards; `invokeTool` gained
> `key` (same key ⇒ one session id and a kept sandbox, expiring a day after last use) and
> `initiator`. Session-scoped **JSON tool stubs** for evals with argument matching and outcome
> sequences (0.75.0), and **deployment handoffs use a new checkpoint version**, so a session cannot
> hand off to a deployment running an older one. `eve add`/`eve registry` now use `@shadcn/registry`
> instead of the full `shadcn` CLI (9.7 MB → 3.8 MB). Web Chat renders `ask_question` with shadcn's
> `Questionnaire` — which `forms` already owns, so the two should be reconciled when that page is
> next touched.

> **Verification pass 2026-10-03 against eve@0.71.0 — tasks replace background tasks.** Same technique:
> `npm pack` of both 0.64.0 and 0.71.0, a file-by-file diff of the two `docs/` trees and the CHANGELOG
> between them — **16 stable releases, 67 doc files changed, 5 pages new**. This pass is different from the
> others in kind: the previous ones found claims that had *aged*, this one found four passages that were
> **actively wrong** — they described options and events that the framework now rejects at build time or no
> longer emits. eve ships the migration itself in `docs/tools/tasks-upgrade.md`, which is the page to read
> before touching an existing agent.
>
> **① `execution: "background"` is gone; you export a different function** (0.71.0). Rename `execute` to
> **`task(input, ctx)`** and drop the option — the body is unchanged, and `defineWorkflowTool` rejects
> `execution` with *"`execution` was replaced by `task()`"*. The three forms now are `execute` (an ordinary
> call: the turn waits for the result), `task` (runs as a task; the result arrives as a `task.result`
> message at a step boundary) and **`serve(receive, ctx)`** for work the model should be able to send more
> input to while it runs. One behaviour changed for *every* `execute` tool: **a steering message now aborts
> its `ctx.abortSignal`**, which is why `dismissible` was dropped from `ctx.ask` — a new message withdraws
> the open questions of the calls the turn waits on (a withdrawn question resolves `{ status: "cancelled" }`,
> and the `input.resolved` outcome `"dismissed"` is now `"cancelled"`). Corrected in `eve-concepts.md`
> §`defineWorkflowTool` (the "two execution axes" bullet and the section's closing paragraph).
>
> **② `taskDeliveryPolicy` is gone, and with it the whole cohort model** (0.71.0) — the feature this file
> recorded as ② of the 0.64 pass and we had just finished writing up. Results reach the model **one way: a
> `task.result` message at a step boundary**. The `tasks` option of `session.cancel()` is removed (it now
> cancels the turn, the `execute` calls it waits on and every working task, and still takes `turnId` and
> `signal`); the model no longer sees `[Task state]` or `[Agents]` notes, prose notifications,
> `<eve-empty-delivery/>` or result turns — a `[Tasks]` note lists working and idle tasks instead; and the
> `BACKGROUND_TASK_FAILED` / `BACKGROUND_TASK_CANCELLED` codes are removed. Rewritten in
> `eve-capabilities.md` §Subagent, where two paragraphs described the policy and its defaults.
>
> **③ The `subagent.*` events do not exist any more** (0.71.0): `task.started` replaces `subagent.called`,
> `task.settled` replaces `subagent.completed` (adding `status` and `output`/`error`), `agent.started`
> replaces `subagent.started` (adding `sessionId` and `streamPath`), and `subagent.event` is replaced by
> `session.agent(started).stream()` — `session.streamSubagent()` is gone. A hook that filtered on completion
> subscribes `task.settled` and returns early unless `event.data.status === "completed"`; the eval assertion
> `t.calledSubagent(name, { status })` keeps its API and reads task events. This hits the hook example in
> `eve-capabilities.md` §Hook (the parent-session note from the 0.64 pass, still true) and the event list in
> `eve-concepts.md` §Client/stream. **`agentId` is removed everywhere**: the model continues a child by
> **`taskId`**, every agent tool is a `serve` tool, the codes `AGENT_BUSY` / `AGENT_MISMATCH` /
> `AGENT_UNREACHABLE` / `AGENT_INVOCATION_NOT_ADMITTED` have no replacement, and the limit is **32 working
> tasks** (`TOO_MANY_TASKS`; an unknown id is `UNKNOWN_TASK`).
>
> **④ `ctx.agent(name)` returns a session, not an output** (0.71.0):
> `await ctx.agent("reviewer").send(plan, { signal }).result()` gives `{ message, status }`, and a
> `status === "failed"` must be handled because nothing throws. Each call opens a *new* session; later
> `send`s on the same handle continue it until the run finishes. Corrected in `eve-concepts.md`.
>
> **⑤ A turn no longer ends while its tasks work** — the part that breaks *clients*, not agents. The new
> **`turn.waiting`** event marks each wait and carries the open `turnId`; a question or sign-in from inside
> a running call emits `input.requested` then `turn.waiting` and resumes under the same `turnId`, where it
> used to emit `turn.completed` + `session.waiting` mid-turn. So `turn.completed` now means the turn really
> ended, and **a client that closes its response on the first completed message shows the text written
> before the wait instead of the reply**. The TypeScript client's `send(...).result()` already reads past
> `turn.waiting`. The message stream version is **26** (the client accepts 21–26; a client capped at 25
> fails the stream). Task results are no longer stream events at all — `message.received` lost `kind`, and
> `data.kind: "execution.background_task"` is gone. Noted in `eve-concepts.md`'s event list, which is where
> this skill tells the web app what it is consuming.
>
> **⑥ `ctx.getSkill(id)` was removed**, with `SkillHandle` and `SkillFile` from `eve/skills` (0.71.0):
> `getSkill` appeared in six pages at 0.64 and in none at 0.71. The model still reads a skill's supporting
> files; a tool no longer opens one by hand. Corrected in `eve-capabilities.md` and `eve-concepts.md`.
>
> **⑦ Remote agents are on protocol 2.** Deploy every remote agent **before** the deployments that call it:
> a 0.71 remote agent still serves callers on 0.66–0.68 (protocol 1), but a 0.71 *caller* fails a call at
> start against a protocol-1 remote agent, with an error naming both versions. Two things differ when
> serving an older caller: the caller's channel does not nest the remote agent's live tool activity under
> the call, and `ctx.ask()` in the remote agent returns `unavailable`.
>
> **Update 2026-10-04: all five are now covered** — `tools/tasks` as `eve-concepts.md` §Tasks plus
> `eve-patterns.md` §14, the other four as described in their rows below. The paragraph that follows
> is the backlog as this pass left it, kept because it is the record of what was deferred and why.
>
> **Five new pages, none covered yet — the backlog this pass leaves.** `tools/tasks.md` (the model of the
> above; the one to read next), `tools/tasks-upgrade.md` (the migration), **`code-extension.mdx`** —
> `eve/extensions/code`, "eve-code", ships *inside* the `eve` package and turns an agent into a coding agent
> (file-editing and search tools, an authenticated GitHub CLI tool, coding skills, a read-only worker
> subagent, sandbox bootstrap), with a benchmark table against other harnesses dated 2026-10-03;
> **`guides/self-modification.md`** — `eve dev` mounts a self-modification extension by default and
> delegates source edits to a `self-modification__agent` subagent, local development only and never in a
> production build (this is the successor to the `getLocalDevCapability()` removal logged as ⑤ of the 0.64
> pass); and `guides/instrumentation/agent-runs.mdx` — Vercel **Agent Runs**, in Beta on Hobby, Pro and
> Enterprise, for browsing eve sessions and conversation traces, which belongs beside
> `eve-conventions.md` §Observability. Decided deliberately: this pass fixes what was **wrong** and records
> what is **missing**, rather than growing the skill by five pages in one commit.
>
> **Verification pass 2026-09-23 against eve@0.64.0 — full sweep.** `npm pack` of **both** 0.63.0 and
> 0.64.0, a file-by-file diff of the two `docs/` trees (26 pages changed, one directory added, one page
> split into a directory) and the CHANGELOG between them. **It also corrects the partial 0.64 note this
> file carried from 2026-09-22, which attributed to 0.64 three changes that are older** — the versions
> below are now read from the CHANGELOG entry for each commit, not inferred from the version that
> happened to be current.
>
> **① The sandbox API is rewritten, and the object form is gone** (0.64.0, `49971b7`): a module exports a
> **provider environment** and returns a sandbox from a `defineSandbox()` **selector** —
> `export const environment = VercelSandbox.environment({ prepare }); export default defineSandbox(() => environment.open())`.
> `defaultBackend()` → `DefaultSandbox.environment()`; `vercel()`/`docker()`/`justbash()`/`microsandbox()` →
> `VercelSandbox` / `DockerSandbox` / `JustBashSandbox` / `MicrosandboxSandbox` classes on the same subpaths;
> `bootstrap` → the environment's `prepare`; `onSession` → code after `open()`; **`revalidationKey` is gone**
> (the generation is derived from sandbox source, preparation code, Dockerfile, environment options, workspace
> resources and skills); custom providers use `defineSandboxProvider()` from `eve/sandbox/provider`. The
> selector runs **until initialization succeeds and then never again** — later steps and restarts call the
> provider's `resume()`. Runtime never rebuilds a missing artifact, which is what makes
> `eve build --skip-sandbox-prewarm` output undeployable. `docs/sandbox.mdx` became `docs/sandbox/` with a
> page per provider. Corrected in `eve-concepts.md` §Sandbox (rewritten), `eve-conventions.md` (exports table,
> the just-bash snippet, the security and cost passages, the Vercel-region answer).
>
> **② `taskDeliveryPolicy: "auto" | "cohort"` on every `send(...)`** (0.64.0, `3be0b74`): new channel
> sessions default to `"auto"` (a ready result can invoke the parent while siblings run; a turn may finish
> with no user-visible message), schedules default to `"cohort"` (hold until the whole cohort is terminal,
> then one turn). It rewrote the completion-batching rules in `subagents/index.mdx`, `tools/overview.mdx`,
> `channels/overview.mdx` and `schedules.mdx`. This skill documented none of it — added to
> `eve-capabilities.md` §Subagent.
>
> **③ eve's scaffold default model moved a third time**: `openai/gpt-5.6-luna-fast` → **`spacexai/grok-4.7`**
> (0.63.0, `3d96b69`; `DEFAULT_AGENT_MODEL_ID` read off 0.64.0's `dist`, with `agent-config.md` and the dev-TUI
> page updated in 0.64). In the TUI the default is now per connection: Gateway `grok-4.7`, OpenAI/ChatGPT
> `gpt-5.6-luna-fast`, Anthropic `claude-sonnet-5`. Corrected in `eve-concepts.md`, `eve-scaffold.md`,
> `eve-conventions.md`. This skill's own pin (`anthropic/claude-sonnet-5`) is unchanged and is the reason the
> drift never reached a project.
>
> **④ Evals gain `setup`/`teardown` with a typed `t.context`** (0.64, `evals/overview.mdx`): setup runs once
> per `eve eval` before the target starts, its return value becomes `t.context` when the eval is declared
> `defineEval<typeof config>`, the object is shared in the runner process and never serialized, concurrent
> evals share it, and `timeoutMs` applies to neither. Added to `eve-evals.md`.
>
> **⑤ Smaller, all verified:** `eve init -n/--non-interactive` (0.64.0, `d98edb2`) and the tightened
> `eve build --skip-sandbox-prewarm` wording (`9f17453`) → `eve-scaffold.md`; **agent-info version 4 → 6** on
> `GET /eve/v1/info` → `eve-web-integration.md`; `subagent.called`/`subagent.completed` hooks now carry the
> **parent** `ctx.session.id` → `eve-capabilities.md` §Hook; `getLocalDevCapability()` / `eve/local-dev` was
> **removed from the docs** (0.64.0, `aceb298` — local self-modification now depends on `eve dev` host
> facilities), and this skill never documented it, so nothing to undo. Nav-only: a `dynamic-configuration/`
> group over the existing dynamic-capabilities and evaluate pages, and three page titles renamed.
>
> **Corrected attributions from the 09-22 partial note**: the lowercase **`workflow()` factory replaced
> `experimental_workflow` in 0.60.0** (`8bc931f`), not 0.64; **`ctx.agents` landed in 0.60.1** (`76d4dd8`,
> extended in 0.61.0 and made step-hostile in 0.61.1); `task.postMessage` was removed with background
> execution on ordinary tools in **0.63.0** (`d2c92df`), which the earlier note had right. The corrections
> those notes produced in `eve-concepts.md` stand; only the version labels were wrong.

> **Verification pass 2026-09-22 against eve@0.63.0** (eve shipped 0.58.1 → 0.63.0 — five minor
> releases — in the five days since the 09-17 pass; `npm pack eve@0.63.0`, then `CHANGELOG.md` +
> `docs/`, same technique). **Three breaking renames land on identifiers this skill had just
> documented from the 09-17 pass, all confirmed against the shipped `docs/`, not the changelog
> bullets alone**: ① **`autoModel` → `auto`, and its module moved**: `eve/experimental/evaluate`
> is gone; the per-turn model picker is `auto` from `eve/models`, the standalone question-asker is
> `evaluate` from `eve/ai` (0.60.0, `docs/guides/evaluate.md` rewritten around the new names — note
> a second, unrelated `auto` now lives at `eve/tools/approval` for tool approvals). ② **`t.judge.autoevals.*`
> is gone**; `t.judge(...)` is called directly (criteria string / typed question / batch), itself
> calling `evaluate` under the hood and defaulting to `typesafe-ai/jev` (0.62.0, `docs/evals/judge.mdx`).
> ③ **`agent/instrumentation.ts` no longer builds**; `agent/instrumentation/` (one file per slot) is
> the only supported layout, `experimental.instrumentationProviders` no longer exists, and the OTel
> destination's `exportPolicy` shape changed (`redactSpanInputs`/`redactSpanOutputs`/destination
> `recordInputs`/`recordOutputs`/`content`/`composeSpanExportPolicies` all removed and now throw)
> (0.62.0 removing the flat file, 0.60.0 for the export-policy shape; `docs/observability/instrumentation-migration.md`
> is new and gives the field-by-field mapping). Also noted, not yet acted on: `t.newSession()` →
> `await t.session()` (0.59.0); durable background execution is now `defineWorkflowTool`-only, removed
> from `defineTool`/dynamic tools (0.63.0) — this skill never documented background execution outside
> `defineWorkflowTool`, so nothing here needed correcting for that one. Corrected across `eve-concepts.md`,
> `eve-scaffold.md`, `eve-patterns.md` §13, `eve-evals.md`, `eve-capabilities.md`, `eve-conventions.md`
> §Observability, `SKILL.md`, `README.md`, `eu-data-sovereignty.md` §4.10.
>
> **Verification pass 2026-09-17 against eve@0.58.1** (`npm pack eve@0.58.1`, scoped to one new page).
> **New**: `docs/guides/evaluate.md` — `autoModel` from `eve/experimental/evaluate` (the package's
> `exports` has `./experimental/evaluate`; `agent-config.md` §Choose the model dynamically and
> `reference/typescript-api.md` both point at it). It rides the AI SDK evaluation API that shipped on
> AI Gateway the day before (`experimental_evaluate`, `typesafe-ai/jev`, `ai@7.0.105`). Written up in
> `eve-concepts.md` §Agent config next to `defineDynamic`, with the two things the page leaves to us:
> the evaluator is a processor that sees recent conversation text, and it adds a call per turn.
>
> **Verification pass 2026-09-08 against eve@0.52.2** (eve shipped 0.47.7 → 0.52.2 in the week since
> the 09-01 pass; `npm pack eve@0.52.2`, then `CHANGELOG.md` + `docs/` + the `.d.ts`, same technique —
> scoped to the one real new capability in range, not a full re-walk of every prior claim). **One page
> is new**: `docs/tools/workflows.mdx` (`defineWorkflowTool` from `eve/tools`, shipped 0.48.0–0.52.0)
> — a durable-tool mechanism distinct from `experimental_workflow`, which the naming invites confusing:
> the existing tool lets **the model** write orchestration code as one durable step; this one lets
> **you** write an ordinary static tool whose own executor is a durable Workflow run, for waiting on a
> person/webhook/timer without holding compute. Written up in `eve-concepts.md` §Workflow tools,
> against the full shipped page (executor rules, `WorkflowToolContext`, the background-vs-waiting
> execution table, identity/replay semantics) rather than the changelog bullets alone. `task.delegated()`
> was removed the same cycle (0.52.0) — not an identifier this skill ever cited, no action.
>
> **Verification pass 2026-09-01 against eve@0.47.6** (eve shipped 0.45.1 → 0.47.6 in the six days
> since the 08-26 pass; `npm pack eve@0.47.6`, then `CHANGELOG.md` + `docs/` + the `exports` map and
> `.d.ts`, same technique). Mechanical checks first: **38 of the 39 `eve/…` subpaths this skill cites
> still exist** — the one absent is `eve/tools/defaults`, which this skill already documents as removed
> in 0.45.0 — and **63 of the 69 eve-owned identifiers** it names resolve. The six that do not are all
> correct as written: `createGithubTools` and `createRedisState` belong to third-party packages,
> `addToolApprovalResponse` is the AI SDK's, `onTurnEnd` is phrased as "-style", and `isLoopbackRequest`
> and `resolveActiveSession` are documented here *as removed*. `DynamicResolveContext` still carries no
> `clientContext`; `failoverRegions`, `EveMessagePart` and the Telegram identifiers all survive;
> `experimental.subagentPersistentSessions` is gone from the types, which is what this skill already says.
>
> **Two capabilities were missing entirely.** ① **Memory** (`agent/memory/<slot>.ts`, `defineMemory` on
> `eve/memory`, `fileMemory()` on `eve/memory/file`, `byPrincipal` on `eve/memory/scope`) shipped across
> 0.45.1–0.47.5 and is the only way to hold context **across** sessions — everything this skill documented
> under State is per-session. Four new subpaths, a new docs page, and a fifth pattern page. Now
> `eve-capabilities.md` §Memory, with the parts that fail closed spelled out: a `scope` resolver returning
> `null` disables the slot rather than sharing one, providers must partition on `memory.scope.key` and not
> the raw value, and `fileMemory()` **errors** rather than guessing a backend outside Vercel and `eve dev`.
> ② **The MCP channel** (`mcpChannel` on `eve/channels/mcp`) — the agent published *as* an MCP server so a
> client like Claude Code can delegate to it, auth mandatory even in development. It is the mirror image of
> the MCP *connection* this skill already covered, and the two are easy to confuse by name alone.
>
> **Three things this skill asserted are now false:**
>
> ① **eve's scaffold default model moved again**, `zai/glm-5.2` → **`openai/gpt-5.6-luna-fast`** in 0.47.2.
> It is one constant, `DEFAULT_AGENT_MODEL_ID`, used for `eve init`, for a config-less agent and for the
> setup picker's pre-selection. Three files said `glm-5.2`; at 0.47.6 that string survives only in the
> CHANGELOG and one guide example. Twice in eleven minor versions is the argument for this skill's own
> rule — pin explicitly, never inherit.
> ② **The scaffold does not pin `zod 4.4.3`**, or any literal: `eve init` substitutes a
> `__EVE_INIT_ZOD_VERSION__` token whose default tracks eve's own dependency (**4.5.4** at 0.47.6), the
> same mechanism that pins `ai` `^7.0.82`, `@vercel/connect` `1.0.0` and the Node engine. The durable
> instruction is to read the generated `package.json`, not to memorise a number.
> ③ **The auth-fallback line still said "still current at 0.38.3 — current npm `latest`"**, three releases
> after that stopped being true. The claim itself held; its stamp had rotted.
>
> **Three additions to surfaces already covered**: Slack gained `onSlashCommand` and `onShortcut` in
> 0.47.4 — both acknowledged immediately with the handler kept alive, so the ack is not the reply — and
> the 0.47.6 docs are now explicit that `onEvent` sees **only** JSON `event_callback` deliveries, never
> slash commands or interactive payloads. Sandbox handles gained `delete()` in 0.47.0, which drops the
> session's sandbox without retiring the session, with per-backend caveats. Eval contexts gained
> `transcript`, which is what a multi-turn judge should be pointed at instead of `t.reply`.
>
> **`ai-elements.md`, re-verified the same day against `ai@7.0.87` + `eve@0.47.6`** (`npm pack` on both;
> they no longer pin each other, so one pass proves nothing about the other). `ChatStatus` is still the
> same four values, so the `"resuming"` mismatch is stable rather than transitional; `EveMessagePart`
> still resolves to exactly `text` / `reasoning` / `file` / `step-start` / `authorization` /
> `dynamic-tool`; `addToolApprovalResponse` survives, now with `reason` and `options`. **Two rows were
> wrong**: the AI-SDK-only column said `"custom-content"`, which is the *type name* while the
> discriminant is **`"custom"`** — a `switch` written from that row would never match — and `ai@7.0.87`
> added **`"reasoning-file"`**, which eve does not emit. Added the `state` lifecycles for both eve-side
> parts, since which fields exist depends on the state and reading one without narrowing is
> `undefined` at runtime. **One dead link**: the setup page moved from `/setup` to `/docs/setup`; its
> prerequisites and both install commands re-read and unchanged.
>
> **`eve-channels.md`, also closed the same day.** Read in full against `eve@0.47.6`'s
> `docs/channels/*.mdx` plus the emitted `.d.ts` and channel implementations. Every behavioural claim
> held — Telegram's group dispatch rules, Discord's three-second ACK, the hour-long global-command
> propagation, the 2000-character split, unsupported inbound attachments, Teams' `defaultTeamsAuth` —
> and the `eve add channel/<kind>` list is unchanged. **Nothing was wrong; two Discord details were
> missing**: `onCommand` also accepts `title`, `context` and `ephemeral` in its result, and generated
> messages default to `allowed_mentions: { parse: [] }`, so the agent cannot ping `@everyone`, a role
> or a user unless you override it. Package names in the WhatsApp example re-checked on npm rather
> than assumed: `@chat-adapter/whatsapp@4.39.0` does export `createWhatsAppAdapter`.
>
> **With this, nothing in `eve-agent` carries a stamp older than the current release.**
> **Addendum, same day — the three unread surfaces are now written up.** Stream protocol v24 in
> `eve-web-integration.md` (`action.input.appended` before `actions.requested`, the UTF-16
> `inputTextOffset` and the reducer's restart-at-0/reject-a-gap rule, `message.completed` firing
> several times per turn and now preceding a call's streamed input, and the `meta.id` skew in
> pre-upgrade sessions). `tracePolicy` in `eve-conventions.md` §Observability — **and the notable part
> is where it is documented**: `tracePolicy` appears **zero times** in
> `docs/guides/instrumentation.md` at 0.47.6, so the shipped `.d.ts` is the only source, the inverse
> of this skill's usual "read the bundled docs" advice. `defineDynamic` for `connections/` in
> `eve-capabilities.md` §Connection, with the two things that fail closed written as such: the
> resolver receives only `ctx.session` and `ctx.channel.kind` — never messages, tool inputs or channel
> metadata — and a throwing handler fails the lifecycle *without* letting a shadowed static connection
> reappear as a fallback.

> **Verification pass 2026-08-26 against eve@0.45.0** (eve shipped 0.39.0 → 0.45.0 in the ten days
> since the 08-16 pass; `npm pack eve@0.45.0`, then `CHANGELOG.md` + `docs/` + the `exports` map and
> `.d.ts`, same technique). Mechanical checks first: **28 of the 29 `eve/…` subpaths this skill cites
> still exist**, and every export named in the module table resolves. **Three things this skill
> asserted are now false:**
>
> ① **`eve/tools/defaults` was removed in 0.45.0.** Every built-in definition moved to its own
> subpath named after the *tool* (`eve/tools/write_file`, `/read_file`, `/bash`, `/todo`,
> `/web_fetch`, `/load_skill`) while the export keeps camelCase. Four files carried the old path,
> including the override recipe — the one line a reader would actually copy.
> ② **`glob` and `grep` left the default tool set in 0.39.0.** Two files listed them as built-ins and
> one claimed "~12 tools with zero code". The real set is at most ten, and half of it is
> *conditional* on the session — `agent` is root-only, `ask_question` needs a session that can
> request input, `web_search` needs a supporting provider, `load_skill`/`connection_search` appear
> only when those resources are declared.
> ③ **`experimental_workflow` moved off `eve/tools` to `eve/tools/workflow`** — the import in the
> Dynamic-workflows example would not have resolved.
>
> **Also closed a `[VERIFY]` that had an answer all along:** `web_search` has no local executor, and
> **on AI Gateway models eve already defaults to Exa**, switchable with
> `webSearch({ provider: "parallel" })` from `eve/tools/web_search`. The note had been speculating
> about wrapping a Gateway tool in `defineTool()` when the framework ships the config helper.
>
> **Four gaps filled** from the changelog, each verified in the types before writing: persistent
> subagent sessions are the **default** since 0.45.0 (`experimental.subagentPersistentSessions` is
> gone and `false` is no longer an opt-out); `useEveAgent({ resume: true })` + `resume()` (0.44.1)
> resume a *still-running* turn, which the hand-rolled event-log pattern cannot; a child may return
> `parent.sandbox` to share the parent's live sandbox (0.39.0); and `ctx.isDMOrPrivateChannel()`
> (0.39.1) — async, and **fails closed to `true`**. Plus `respond()`'s 0.42.0 strictness
> (an escape hatch for anything widened to `InputResponse[]` — ⚠️ **the name recorded here, `parseInputResponses()` from `eve/client`, is not in either shipped package**, see `eve-capabilities.md`), the new
> **Linq** channel (iMessage *and* SMS, `eve add channel/linq`), and Telegram/Chat-SDK authorization
> challenges.
>
> **The map itself had rotted**: eight rows pointed at paths that have moved
> (`/docs/tools` → `/tools/overview`, `/docs/human-in-the-loop` → `/tools/human-in-the-loop`,
> `/docs/guides/state` → `/concepts/state`, `/docs/guides/acp` → `/protocols/acp`,
> `/docs/connections` → `/connections/overview`, and `guides/dynamic-workflows`,
> `reference/project-layout`, `introduction` no longer exist as pages in the shipped set). Four pages
> were uncovered: `concepts/built-in-tools`, `channels/linq`, `protocols/ucp` (↪ — agentic commerce,
> a `/.well-known/ucp` profile off a custom channel), and
> `patterns/durable-cross-channel-notifications`, which became **`eve-patterns.md` §10**. Coverage is
> back to 82/82.
>
> > **Full pass 2026-09-12 — eve@0.54.3, nine minors on from the 08-26 one.** Method: `npm pack`, then
> > the shipped `docs/` (89 pages, 79 non-tutorial) and `dist/src/**/*.d.ts` — no docs site.
> >
> > **Nothing our skills cite has broken.** All **28** `eve/…` subpaths quoted across `eve-agent/`
> > resolve in 0.54.3's `exports`; `experimental_workflow` and `defineWorkflowTool` both still ship.
> > The 09-08 pass had already landed `defineWorkflowTool` / `"use workflow"` / `ctx.agent(target,
> > input)`, so those needed nothing.
> >
> > **Three pages had no home**, now three new rows under §Observability, telemetry, providers:
> > `reference/telemetry` (the CLI phones home — new to us), `guides/instrumentation-providers`
> > (which **replaced** `guides/instrumentation.md` and finally documents `tracePolicy`), and
> > `memory/custom-provider`, marked ⛔ on purpose. `subagents/index` was already covered under other
> > paths.
> >
> > **One removal cost us nothing and one is worth knowing**: `task_update` was deleted and we never
> > documented it; `agent.trace.schema.version` went 3 → 4, dropping the `agent.session` and
> > `agent.channel.delivery` spans. That one is now its own section in `eve-conventions.md`, because a
> > query against a retired span returns *no rows*, which reads identically to *nothing went wrong*.
> >
> > **A claim of ours expired quietly**, which is the reusable lesson: we had written that
> > `tracePolicy` is "types-only, the docs page is the stale source". At 0.54.3 that is false. A
> > surface being undocumented is a **snapshot, not a property** — re-check it, do not inherit the
> > sentence.
>
> **Method note for the next pass:** the package's `docs/` folder is the set to diff against, and it
> is *not* identical to eve.dev — `docs/README.md` plays the role of `/docs/introduction`. Treat a
> page missing from the package as "not in the shipped set", not as proof the website deleted it.
>
> **Spot check 2026-08-26 against eve@0.45.0 — sandbox surface only, superseded by the pass above.** Closed the
> `eve-conventions.md` `[VERIFY]` on Vercel Sandbox regions. Answer: eve's `vercel()` options are a
> structural passthrough of the SDK's create params minus a fixed exclusion list (`region` is not on
> it), but eve compiles in `@vercel/sandbox` **2.8.0**, and `region`/`failoverRegions` only exist from
> **3.x** — so the region is a project-level setting today, and it will start working through
> `vercel()` the moment eve revendors, with nothing to announce it.
>
> > **Closed 2026-09-12: it revendored, and nothing announced it — exactly as predicted.** `eve@0.54.3`
> > bundles `@vercel/sandbox` **3.2.1**, whose types carry both `region?: SandboxRegion` and
> > `failoverRegions?`. So the passthrough now works: `vercel({ region, failoverRegions })` reaches the
> > SDK, and the region is no longer stuck at the project level. Read this as the pattern rather than the
> > fact — a vendored dependency's capabilities change under you on a normal minor bump, and the only
> > signal is the version. (Also: **eve is at 0.54.3**, nine minors past the 08-26 pass. Due a full one.) **One table was wrong**: the module
> map put `vercel()`/`docker()` on `eve/sandbox`; each backend has **its own subpath**
> (`eve/sandbox/vercel`, `/docker`, `/just-bash`, `/microsandbox`), and only `defineSandbox` +
> `defaultBackend` come from `eve/sandbox` itself. The `just-bash` `[VERIFY]` is confirmed and dropped.
> **Note for the next full pass: eve is at 0.45.0**, seven minors past the 08-16 pass; everything in
> this skill outside the sandbox surface is still only verified against 0.38.3.

Legend: **✅ deep** (written up here) · **↪ pointer** (named + where to read) · **⛔ out of scope** (with reason) · **⏳ not covered yet** (the row says what a write-up would be).

## Foundational & getting started
| eve docs page | Covered in | |
|---|---|---|
| `/docs/introduction` (the shipped set's entry point is `docs/README.md`) | `SKILL.md` (what eve is, the two layouts) | ✅ |
| `/docs/getting-started` | `eve-scaffold.md` (init, first tool, local dev, HTTP API) | ✅ |
| `/docs/agent-config` | `eve-concepts.md` §Agent config (+ `eve-scaffold.md` §3 model/limits/service-tier) | ✅ |
| `/docs/instructions` | `eve-concepts.md` §Instructions | ✅ |
| `/docs/responsible-use` | `eve-concepts.md` §Responsible use (+ `eve-conventions.md` security) | ✅ |

## Concepts
| Page | Covered in | |
|---|---|---|
| `/docs/concepts/context-control` | `eve-concepts.md` §Context control | ✅ |
| `/docs/concepts/default-harness` | `eve-concepts.md` §Default harness | ✅ |
| `/docs/concepts/execution-model-and-durability` | `eve-concepts.md` §Execution model + `eve-conventions.md` durability | ✅ |
| `/docs/concepts/built-in-tools` | `eve-conventions.md` §Built-in default harness + `eve-concepts.md` §Default harness — the ten defaults and which are conditional, the per-tool subpaths, `glob`/`grep` as opt-ins, `webSearch({ provider })` | ✅ |
| `/docs/concepts/security-model` | `eve-conventions.md` §Security + `eve-patterns.md` | ✅ |
| `/docs/concepts/sessions-runs-and-streaming` | `eve-concepts.md` §Sessions + `eve-web-integration.md` (incl. §Stream protocol v24 — streamed tool inputs) | ✅ |

## Building blocks
| Page | Covered in | |
|---|---|---|
| `/docs/tools/index` (was `tools/overview`, renamed at 1.0) | `eve-capabilities.md` §Tool + `eve-conventions.md` (idempotency/approval) | ✅ |
| `/docs/skills` | `eve-capabilities.md` §Skill + `eve-concepts.md` (context) | ✅ |
| `/docs/subagents` | `eve-capabilities.md` §Subagent | ✅ |
| `/docs/sandbox` — **split into a directory in 0.64** (`index` + `default`/`vercel`/`docker`/`just-bash`, and at 1.4.0 `custom-providers`/`troubleshooting`; `microsandbox` gone since 0.83.0) | `eve-concepts.md` §Sandbox — rewritten 2026-09-23 for the environment API (`DefaultSandbox`/`VercelSandbox`/… `.environment()` + `defineSandbox(selector)`, `prepare`, post-open init, lifecycle, seeding, network policy, credential brokering, `defineParentSandbox`) | ✅ |
| `/docs/tools/human-in-the-loop` | `eve-concepts.md` §HITL + `eve-conventions.md` (approval) + `eve-capabilities.md` (`respond()` / `parseInputResponses`) | ✅ |
| `/docs/tools/tasks` + ~~`/docs/tools/tasks-upgrade`~~ (gone at 1.4.0, no successor page) — **two new pages, eve 0.71.0** | `eve-concepts.md` **§Tasks** (new, 2026-10-03): the three entry points as a design decision, why waiting does not need a task, the turn rule and `turn.waiting`, the 50 KB / 2,000-line result budget, 32 working tasks, no task timeout, the 30-second unwind, `task_wait`/`task_cancel`, and the **unowned-task tenancy hole** in a shared session. The ordering consequence is `eve-patterns.md` **§14**. Breaking surface in `eve-capabilities.md` §Subagent. **Read `tasks-upgrade` before touching an existing agent** | ✅ |
| *(no eve page)* | `staged-writes.md` — an agent that changes a business's data has no write verb: propose, apply, discard. eve documents approvals, not this shape | ➕ |

## Connections & channels
| Page | Covered in | |
|---|---|---|
| `/docs/connections/index` (was `connections/overview`) · `/mcp` · `/openapi` | `eve-capabilities.md` §Connection (`defineMcpClientConnection` / `defineOpenAPIConnection`) | ✅ |
| `/docs/channels/index` (was `channels/overview`, renamed at 1.0) · `/eve` · `/slack` · `/github` · `/linear` · `/twilio` | `eve-capabilities.md` §Channel (all kinds + Vercel Connect; Slack `onMessage`/`onEvent` hooks + `ctx.cancel()`/`ctx.reset()` session controls) | ✅ |
| `/docs/channels/telegram` · `/discord` · `/teams` | `eve-channels.md` — per-surface guides: webhook registration, group dispatch, `onMessage` gate + the two send paths (Telegram); 3s ACK + command propagation (Discord); `onInputResponse` authorization bypass + file opt-in (Teams) | ✅ |
| `/docs/channels/linq` | `eve-capabilities.md` §Channel — `eve add channel/linq`, Connect vs portable credentials, iMessage **and** SMS (Photon stays iMessage-only) | ✅ |
| `/docs/channels/mcp` | `eve-capabilities.md` §Channel — `mcpChannel()` on `eve/channels/mcp`: the agent published **as** an MCP server (`agent_start` / `agent_get` / `agent_update` / `agent_cancel`), auth mandatory even in dev. Distinct from `/docs/connections/mcp`, which is the agent *calling* one. | ✅ |
| `/docs/channels/custom` | `eve-capabilities.md` §Channel (`defineChannel`) | ↪ |
| `/docs/channels/chat-sdk` | `eve-capabilities.md` §Channel — `chatSdkChannel()` shape + the Resend worked example (official code); `eve-channels.md` — WhatsApp adapter + when an adapter's thread model doesn't fit your domain | ✅ |

## Schedules, extensions, hooks, state
| Page | Covered in | |
|---|---|---|
| `/docs/schedules` | `eve-capabilities.md` §Schedule + `eve-patterns.md` §4 (dynamic) | ✅ |
| `/docs/memory` · `/docs/patterns/multi-tenant-memory` | `eve-capabilities.md` §Memory — slots, `defineMemory`, `fileMemory()` + backends, scope/visibility/namespace, `eve add memory/supermemory` | ✅ |
| `/docs/extensions` | `eve-capabilities.md` §Extension | ✅ |
| `/docs/guides/hooks` | `eve-capabilities.md` §Hook (+ observability-sink pattern) | ✅ |
| `/docs/concepts/state` | `eve-concepts.md` §State (`defineState` — session-scoped) + `eve-patterns.md` §3 (the external store it explicitly defers to) | ✅ |

## Dynamic & advanced guides
| Page | Covered in | |
|---|---|---|
| `/docs/guides/dynamic-capabilities` | `eve-concepts.md` §Dynamic capabilities + `eve-capabilities.md` §Connection (the `connections/` form, 0.47.4) | ✅ |
| the `Workflow` tool (now inside `/docs/concepts/built-in-tools`; there is no `guides/dynamic-workflows` page) | `eve-concepts.md` §Dynamic workflows (`workflow()` from `eve/tools/workflow`; `experimental_workflow` is gone since 0.60.0) | ✅ |
| `/docs/tools/workflows` — **new page, shipped between 0.48.0 and 0.52.0**, not present at the 0.45.0/0.47.6 passes | `eve-concepts.md` §Workflow tools (`defineWorkflowTool` from `eve/tools`, `"use workflow"`/`"use step"`, `ctx.ask`/`ctx.agent`, and since 0.71 `execute`-vs-`task`-vs-`serve` in place of background-vs-waiting) — distinct from `experimental_workflow` above, added 2026-09-08, corrected 2026-10-03 | ✅ |
| `/docs/guides/session-context` | `eve-conventions.md` + `eve-concepts.md` + `eve-patterns.md` (`ctx.session.auth`) | ✅ |
| `/docs/guides/auth-and-route-protection` | `eve-scaffold.md` §4 (helpers `jwtHmac`/`jwtEcdsa`/`httpBasic`/`oidc`, `ForbiddenError`/`UnauthenticatedError`, `withAuthChallenges`) + `eve-conventions.md` (fail-closed) + `eve-patterns.md` §1 | ✅ |
| `/docs/guides/remote-agents` | `eve-capabilities.md` §Subagent (`defineRemoteAgent`) | ↪ |
| `/docs/observability/instrumentation` (moved under a new `/docs/guides/instrumentation/` directory in eve 0.62.0) | `eve-conventions.md` §Observability — `agent/instrumentation/` is now the only supported layout (a flat `instrumentation.ts` fails the build); per-file `tracePolicy` unchanged in shape | ✅ |
| ~~`/docs/observability/instrumentation-migration`~~ — **new page, eve 0.62.0; gone at 1.4.0**, no successor (the `agent/instrumentation/` layout it migrated to is in `guides/instrumentation/instrumentation`) | `eve-conventions.md` §Observability (migration warning + before/after field mapping) | ✅ |
| `/docs/guides/decide` (was `guides/evaluate`) | `eve-concepts.md` §Agent config — `auto` (renamed from `autoModel`/`eve/experimental/evaluate` in eve 0.60.0; now `eve/models`, experimental, eve@0.63.0) | ✅ |
| `/docs/guides/self-modification` — **new page, eve 0.71.0** | `eve-capabilities.md` §Extension → *The two extensions that ship inside `eve`* ② — mounted by `eve dev` by default, delegates to `self-modification__agent`, never in a production build, not added by `eve remote connect --url`, `--no-default-extensions` to disable the bundled set, `agent/extensions/self-modification/extension.ts` for the model. Successor to the removed `getLocalDevCapability()`. **Plus the part the page leaves to us**: its output is an authored-source change, so it can drift from this skill's own conventions — read the diff as a pull request | ✅ |
| `/docs/code-extension` — **new page, eve 0.71.0** | `eve-capabilities.md` §Extension → *The two extensions that ship inside `eve`* ① — mounting and the filename namespace, what it contributes, `installCodeTooling` in `prepare` and the trap that **upgrading eve does not rebuild a prepared environment**, firewall-vs-command credential delivery (tokens never enter the sandbox; the `gh` token scoped per repository per invocation; the broker callback must preserve your other rules), and the benchmark read against its own overlapping 95% intervals — the defensible claim is "same band as `pi` on 12 tasks", not better or worse | ✅ |
| `/docs/guides/dev-tui` | `eve-scaffold.md` §The terminal UI — the `/new` vs `/clear` vs `/cancel` distinction, the six commands that **only work in local `eve dev`**, credentials in the **OS secret store** with `/login` overriding a shell key, **credential discovery as local-only** (so ChatGPT-subscription models cannot back a deployment), steering mid-turn, `.eve/logs/` written regardless of `/loglevel`, and a **stranded session refusing `/clear`** | ✅ |

## Client, frontend, deployment
| Page | Covered in | |
|---|---|---|
| `/docs/guides/client/{index,messages,streaming,continuations}` (`overview` → `index`) | `eve-web-integration.md` + `eve-concepts.md` §Sessions | ✅ |
| `/docs/guides/client/output-schema` | `eve-concepts.md` §Agent config (`outputSchema`) + evals structured-output | ↪ |
| `/docs/guides/frontend/{index,nextjs}` (`overview` → `index`) | `eve-web-integration.md` (`withEve()` + `useEveAgent()`) | ✅ |
| `/docs/guides/frontend/{nuxt,sveltekit,use-eve-agent-svelte,use-eve-agent-vue}` | dev-flow web is **Next-only**; RN consumes over HTTP (`eve/client`) | ⛔ |
| `/docs/guides/frontend/tanstack` — **new page, eve 0.76.2** | **Not covered.** `eve/tanstack` is a Vite plugin running an eve agent inside a TanStack Start app (Nitro proxies `/eve/v1/**` in dev, Vercel deploys eve as a sibling service); `eve add channel/web` now asks Next.js or TanStack. Same position as the other non-Next frontends — dev-flow web is Next-only — so it would become a section of `eve-web-integration.md` only if TanStack Start ever joins the stack | ⛔ |
| `/docs/guides/deployment/{index,vercel,self-hosting}` (`overview` → `index`) | `eve-scaffold.md` §Deploy + `eve-conventions.md` §self-host | ✅ |

## Observability, telemetry, providers
| Page | Covered in | |
|---|---|---|
| `/docs/reference/telemetry` | `eve-conventions.md` §eve's CLI phones home — what the CLI sends, `EVE_TELEMETRY_DEBUG=1` to inspect it, `eve telemetry disable` / `EVE_TELEMETRY_DISABLED=1`, and why the client is told although it is no row of the register | ✅ |
| `/docs/guides/instrumentation/instrumentation` (was `guides/instrumentation-providers`; site URL `/observability/instrumentation`) | `eve-conventions.md` §What each trace records — the page that **replaced** `guides/instrumentation.md`; it finally documents `tracePolicy` (6 mentions) plus provider slots, redaction and lifecycle events | ✅ |
| `/docs/observability/agent-runs` — **new page, eve 0.71.0** | `eve-conventions.md` §Observability — the existing paragraph corrected (Beta, and the tab needs **team enablement**, not automatic; Always-on Tracing rates; 30-day retention), plus a new subsection on the thing the page buries: **the export is ON by default and `eve deploy` sets 100% sampling on a new project**, so a fresh agent traces every turn in full. The three positions (off / content-free / public-only), the `exportPolicy` semantics (`redact` implies emission and needs a direction; a throwing `span` drops the span), and the first-matching-rule asymmetry between new and existing projects. Consequences recorded where they bind: a **sub-processor row** in `dev-flow/references/eu-data-sovereignty.md` §4.9 and an **R7/R8/R3 audit signal** in `compliance-audit` | ✅ |
| `/docs/memory/custom-provider` | **⛔ → ✅, reversed 2026-11-05, and the reversal is worth reading before trusting either call.** The ⛔ said provider-building is framework work a product never asks for — **still true, and the page was covered anyway**, because reading it showed most of its content is not about *building* a provider at all. Four of its rules bind anyone who merely **uses** a slot: recalled content is added as a **user-role message, never a system instruction** (so memory is an injection surface); a recall message **without an `id` accumulates a copy every turn**, forever, into every later model call; `capture["turn.completed"]` failures are **only logged**, so a broken write is invisible; and the tenant rule — *include the scope key in the query itself, not as a filter after a global search* — is the multi-tenant question in one line. Now in `eve-capabilities.md` §Writing a provider, with the contract table, the failure matrix and eve's size limits. **The earlier decision was not wrong about provider-building; it was wrong that the page was only about that.** | ✅ |

## Evals, patterns, reference
| Page | Covered in | |
|---|---|---|
| `/docs/evals/{index,cases,assertions,judge,targets,reporters,running}` (`overview` → `index`) | `eve-evals.md` (full) + `eve-capabilities.md` §Eval | ✅ |
| `/docs/patterns/{multi-tenant-auth,multi-tenant-approvals,multi-tenant-memory}` + `/docs/dynamic-schedules` (was `experimental/dynamic-schedules` until 1.6.0, `patterns/dynamic-scheduling` before that) | `eve-patterns.md` (§4 corrected 2026-12-07: the Vercel gate is gone from eve) + `eve-capabilities.md` §Schedule | ✅ |
| `/docs/evals/tool-stubs` — **new** | `eve-evals.md` §Tool stubs — `{ id, tool, match?, outcome \| outcomes }`; **first match wins top-to-bottom**, and **no match runs the real tool**, so a typo in `tool` yields a *passing* eval that exercised production (eve warns and does not fail); `outcomes` is a sequence, not a database; a broken stub fails the eval even when the agent recovers. **Refused by default, including in development** — `eveVercelOidc` + `allowToolStubs: true` on the runner's subject, granted only by server config. 🔴 **The permission is checked only at session creation**, so anyone the channel admits to that session can use its stubs: isolate, or use a separate eval deployment. Plus `throw`, subagent paths, the persistent-tool rule, qualified connection names, and the limits | ✅ |
| ~~`/docs/guides/prepare-for-1-0`~~ — **gone at 1.0.0**, as it should be: it was the guide for getting there | **applied 2026-11-05**, see the pass note at the top of this file. 17 sections; the load-bearing discovery is *when* they apply — **the whole pre-1.0 cleanup landed at 0.84.0**, so pinning the last stable (0.91.0) does not avoid it. Nine identifiers of ours were wrong against the shipped `dist` and are fixed across `eve-concepts.md`, `eve-conventions.md`, `eve-patterns.md`, `eve-capabilities.md`, `eve-evals.md`, `ai-elements.md` and `eve-scaffold.md`. Five of its sections cost us nothing (we already use `defineMcpClientConnection`, `export default defineAgent(...)`, and never bare `workflow` imports, `client.info()` from a browser or `session.snapshot()`) | ✅ |
| `/docs/guides/deployment/workflow-worlds` · `/self-hosted-operations` — **new** | `eve-scaffold.md` §Self-hosting — the three worlds and what each does on upgrade; 🔴 **upgrading eve strands every session the previous version built** on the local *and* Postgres worlds (history readable, cannot resume; `ctx.session.predecessor` names it), which is a release-planning fact for any product with long-lived sessions. Replicas need Postgres (`bootstrap` before first start **and** before any build that upgrades the package), schedules on **one** replica, shared sandbox access or `SandboxTemplateNotProvisionedError`, pool ≥ concurrency + 2 (so 52, not the default 10). ⚠️ **Postgres stores inputs, outputs and stream contents unencrypted and keeps finished runs** — a `compliance-audit` register entry. Callbacks are refused to loopback/private/link-local addresses outside `eve dev` | ✅ |
| `/docs/patterns/fork-conversations-into-new-threads` — **new** | `eve-patterns.md` §11bis — the same `ctx.to().send()` as a hand-off, with `history`; what makes it a *fork* is a target that always starts a new session (Slack with **only** a `channelId`), and ⚠️ **many built-in channels reuse one session per chat**, so the same code appends the whole transcript to someone's existing conversation instead. `isChannel()` to narrow metadata, `auth: ctx.session.auth.current`, and an `idempotencyKey` so a retried tool call does not open a second thread | ✅ |
| `/docs/patterns/voice-notes` — **new** | `eve-patterns.md` §11ter — **audio reaches the agent as a sandbox file and the model does not transcribe it**, so a voice note is invisible without a tool. `transcribe()` from `ai` on the agent's own credentials. 🔴 The path comes from the model, so normalise it and refuse anything outside `/workspace/.eve/attachments/`; put the recovery instruction **in the thrown error**, because that text is the model's recovery UX. A file over the channel limit (25 MB default) arrives as a note, not a file | ✅ |
| `/docs/patterns/durable-cross-channel-notifications` | `eve-patterns.md` §10 — `to()` starts a turn, so a notification goes through the platform API plus an app-owned outbox; at-least-once and what that costs | ✅ |
| `/docs/protocols/ucp` | `eve-capabilities.md` §Channel (`defineChannel` + route verbs) — a UCP profile is a JSON document served from `/.well-known/ucp` on a custom channel; the protocol itself is agentic commerce, out of dev-flow's remit | ↪ |
| `/docs/reference/cli` | `eve-scaffold.md` §CLI quick reference + `eve-evals.md` (`eve eval` flags) | ↪ |
| project layout (folded into `/docs/getting-started`; no standalone `reference/project-layout` page in the shipped set) | `eve-scaffold.md` + `SKILL.md` layout | ✅ |
| `/integrations` (directory) | `eve-capabilities.md` §Connection/Channel/Extension + `SKILL.md` (ecosystem-first) — adopt prebuilt connections/channels/extensions before hand-rolling | ✅ |
| `/docs/channels/photon` | `eve-capabilities.md` §Channel — `photonIMessageChannel` (`eve/channels/photon`), `eve add channel/photon-imessage`, `connectPhotonCredentials`, route `/eve/v1/photon` (new in 0.29.3) | ✅ |
| `/docs/protocols/acp` | `eve-scaffold.md` §CLI — `eve acp [url]` (Agent Client Protocol v1 over stdio, `--scope` / `EVE_VERCEL_SCOPE`, new in 0.29.4) | ✅ |
| `/docs/install-integrations` | `eve-capabilities.md` §Install from the registry FIRST (`eve add` / `eve registry list/search/view/add`, third-party shadcn-format sources) + `SKILL.md` ecosystem-first + `eve-registry-porting` sourcing priority | ✅ |
| `/docs/guides/deployment/postgres-multi-deployment` — **new, eve 1.7/1.9** | `eve-concepts.md` §Self-hosting — deployment routing: a unique `WORKFLOW_POSTGRES_DEPLOYMENT_ID` per build lets the old build finish its runs, so an upgrade no longer has to strand Postgres sessions | ✅ |
| `/docs/sandbox/host` — **new, eve 1.6.0** | `eve-capabilities.md` §Extension ② — only as the thing self-modification now runs on (*no container or VM isolation*). As a sandbox for a product agent: **not covered**, and it should stay a deliberate choice, never a default | ↪ |
| `/docs/tools/code-mode` — **new, eve 1.5.0** (`workflow({ mode: "execute", tools: true })`) | **not covered.** The model writes one JavaScript program that calls tools, connections and subagents with approvals and replay. What a write-up would need: which approvals still fire inside a program, and how it interacts with `eve-patterns.md` §1 tenancy | ⏳ |
| `/docs/experimental/compaction` — **new, eve 1.7.0** | `eve-concepts.md` §Agent config `compaction` — one line: it exists and is experimental, plus the OpenAI encrypted-history default. The strategy API itself: **not covered** | ↪ |
| `/docs/extensions/video` — **new** | **not covered.** A video-generation extension (background workflow tasks, multi-model routing, Slack delivery); no product of ours asks for it | ⏳ |
| `docs/API-INDEX.md` — **new in the shipped set** (no frontmatter, not a site page) | an index of the public API for agents reading `node_modules/eve/docs/`; useful as the first file to grep, nothing to write up | ↪ |
| `/docs/reference/typescript-api` | read the installed `.d.ts` / `node_modules/eve/docs/` — never mirror types | ⛔ |
| ~~`/docs/tutorial/*`~~ (9-part series; deleted in 1.0.0-rc.1, absent at 1.4.0) | a learning tutorial, not API surface — this skill encodes the workflow, not tutorials | ⛔ |

**Result:** every non-tutorial, non-type-reference eve docs page has a home. The two intentional `⛔` are the multi-framework frontends (we're Next-only for web) and the raw TypeScript-API/tutorial pages (read the installed source).
