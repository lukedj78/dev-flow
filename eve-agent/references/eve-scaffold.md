# eve-scaffold — full scaffold procedure

Goal: a runnable eve agent at `apps/agent`, wired into the Turborepo/pnpm monorepo, exposing its HTTP API, with a baseline eval and a shared types package the web app re-exports.

**Reminder:** confirm every eve-specific command and path against `node_modules/eve/docs/` (live: <https://eve.dev/docs>) and `eve info` / `npx eve --help` before running. The steps below are the workflow; the exact flags belong to the installed eve version.

## eve CLI quick reference (verify against your version)

* `eve init [target]` — scaffold a new agent, or add one to an existing directory. **`-n`/`--non-interactive`** (0.64) scaffolds and installs without opening the TUI — the flag to use from a script or another agent.
* `eve dev` — local dev server + terminal UI. `eve dev --no-ui` = headless/controllable background mode (use for verification). `eve dev <url>` — attach the UI to a remote deployment.
* `eve info` — print the resolved app: discovered tools, skills, subagents, schedules, channels, routes, artifact paths, discovery diagnostics.
* `eve build` — compile `.eve/` artifacts, **prepare the sandbox artifacts**, and publish the host output. `--skip-sandbox-prewarm` skips that preparation for a faster compile (a typecheck, say) and its output **cannot start its sandbox**, so never deploy it (wording tightened in 0.64).
* `eve start` — serve the built output; prints the listening URL.
* `eve eval` — run evals against the local app or a remote target.
* `eve add channel/<kind>` — install a channel (`eve channels add` was **removed in 0.29.0**); `eve channels list` — list user-authored channels.
* `eve extension init <name>` — scaffold an installable **extension** package (bundles tools/connections/skills/instructions/hooks); `eve extension build` compiles it. Consume one from an agent via `agent/extensions/<name>.ts`. (New 2026-07 — verify against the installed docs.)
* `eve set` — change the root agent's model and reasoning effort (`--model` / `--reasoning`) without hand-editing `agent/agent.ts`.
* `eve link` — link to a Vercel project and pull AI Gateway credentials.
* `eve traces` / `eve traces ls` — inspect run traces (**renamed** from `eve trace` in 0.29.0; the singular form is gone).
* `eve logs` / `eve logs ls` — deployment logs.
* `eve invoke` — invoke the agent directly; `eve acp [url]` — expose it over the Agent Client Protocol (stdio).
* `eve deploy` — deploy to Vercel production (links first if needed).

See `eve-conventions.md` for the import map, durability/idempotency, security model, and
deploy rules referenced throughout.

## Before step 0 — the integrations tour

If the project has no record of it, do `integrations-tour.md` first: what the user picks can change the layout (a
channel instead of a web app) and saves building what exists.

## 0. Resolve the layout FIRST (embedded vs monorepo)

Before anything, settle **where the agent lives** using SKILL.md → *Which layout? Count the consumers*. The rule: one consumer (this Next app only) → **layout A, embedded single-app** (`agent/` + `app/` at the root, one deploy); a second consumer — **mobile/React Native**, a 2nd web, or external services — → **layout B, monorepo** with an independently-deployable `apps/agent`. When `stack.framework` doesn't already settle it (`"monorepo"` → B; existing `apps/*` → B), **ask the user** whether a mobile/other client will consume the agent before you create files. The steps below are written for layout B; for layout A, read `apps/agent` as the root, scaffold `agent/` + `app/` in one project, wire `withEve(nextConfig)` with the default `eveRoot`, and **skip steps 5 and 7** (no workspace wiring, no `packages/types`).

## 1. Preconditions

* **Node ≥ 24** and npm.
* **Layout B (monorepo):** a monorepo already exists (Turborepo + pnpm); if not, stop and run the monorepo bootstrap first (`apps/` + `packages/` + `turbo.json` + `pnpm-workspace.yaml`). **Layout A (embedded):** a single Next.js app exists (or scaffold it first via `design-md-to-app`) — no workspace needed.
* The target dir (`apps/agent` for B, the project root for A) does not yet contain an eve agent (otherwise switch to Capability mode).
* ⚠️ **pnpm 11 holds a freshly published `eve` for 24 hours.** `minimumReleaseAge` delays installing
  any version published less than N minutes ago — the window in which a compromised release is
  usually caught and pulled — and **since pnpm v11 its default is `1440` (one day)**, where before
  v11 it was `0`. Track eve closely enough and `pnpm add eve@latest` will quietly resolve to
  yesterday's version instead of failing. Exempt the fast-moving packages by name in
  `pnpm-workspace.yaml`, which is what Vercel's own eve templates do:

  ```yaml
  # pnpm-workspace.yaml — leave minimumReleaseAge at its default for everything else
  minimumReleaseAgeExclude:
    - eve
    - ai
    - "@ai-sdk/*"
    - "@vercel/*"
    - "@workflow/*"
    - workflow
  ```

  Exempt by name, never by lowering `minimumReleaseAge` globally: the delay is worth keeping for the
  hundreds of transitive dependencies you did not choose. Patterns need pnpm ≥ 10.17.
  Ref: <https://pnpm.io/settings/dependency-resolution#minimumreleaseage>.

## 2. Initialize eve inside apps/agent

* Read `node_modules/eve/docs/` for the current init flow, then run `npx eve@<version> init apps/agent` (or `eve init .` from within `apps/agent`; `apps/web` in layout A). **`<version>` is `meta.json#stack_config.eve_version`** when the project has one. Without it, take the current `latest`, pin it **exactly** in `package.json` (no caret) and record it there. One place holds the version; this file never does, because it goes stale within days (eve releases every 1–3 days). Upgrading is a project decision with a cost: a self-hosted world strands every live session on a version change unless Postgres deployment routing is on (`eve-concepts.md` §Self-hosting), so drain first. 🔴 **Never below the security floor** (`eve-security.md`, `scripts/eve_security.py`): an older `stack_config.eve_version` is raised first, with the user told. ⚠️ Never take the `beta` dist-tag, which still points at a stale `0.6.0-beta.20`.
* **Then remove the caret `eve init` writes** (`"eve": "^1.4.0"` on 1.4.0) and read its edits to the workspace root: `allowBuilds` in `pnpm-workspace.yaml` and `engines.node: "26.x"` in the root `package.json`, which overrides a project's own Node pin.
* **Check the pin after install:** the version in `node_modules/eve/package.json` equals `stack_config.eve_version`. A mismatch means the lockfile or a caret moved it; fix that before anything else.
* **One eve version per deployment — since 1.6.0 the Vercel build enforces it.** Agents deployed together share the deployment's Workflow runs, and a run replayed by another eve version fails with `CORRUPTED_EVENT_LOG`, so `eve build` now refuses a deployment whose agents resolve to different eve versions. In a monorepo with more than one agent (or `withEve` hosting an `agents/` workspace), declare `eve` once — eve suggests the root `package.json` — or keep every `apps/*` pin identical.
* Keep the default HTTP channel (`agent/channels/eve.ts`) — the web app consumes it. The Next.js app supplies the UI via `useEveAgent()`, so you do not need eve's own starter chat UI.
* Confirm the generated layout against the docs. Expect under `agent/`:
  * `agent.ts` — model & runtime config,
  * `instructions.md` — system prompt,
  * `tools/` — one file per tool, auto-registered by filename,
  * `channels/eve.ts` — the default HTTP channel + auth policy,
  * plus optional `skills/`, `connections/`, `schedules/`, `subagents/`, `hooks/`, `sandbox/`, `lib/`, `instrumentation.ts`,
  * and an `evals/` directory at the app root — a **sibling of `agent/`**, not inside it.

## 3. Pin the model and write instructions

* Set the model explicitly in `agent/agent.ts` rather than relying on an implicit default, so the choice is reviewable in Git: `stack_config.default_model` when the project has a model registry, otherwise `anthropic/claude-sonnet-5.5` (our choice, 2026-11-24). eve's own scaffold default is `google/gemini-helium` since eve 1.21.0 (a different provider from the one before, which matters for data residency) and has moved several times; call ours "our default choice", never "the scaffold default". Document the choice in a comment.
* **A model instance needs `modelContextWindowTokens`.** When `model` is an AI SDK provider instance rather than a Gateway string — a direct provider, OpenRouter, a local server, or a model newer than the Gateway catalog — set `modelContextWindowTokens` to the context the endpoint really serves. Without it eve cannot plan compaction and the agent does not start (measured on eve 1.4.0). `docs/agent-config.md` §local models has the shape.
* **`defaultTools: false`** goes in the same `defineAgent` call (SKILL.md, Scaffold step 4).
* **Service tiers (AI Gateway).** For an **OpenAI or Gemini** model you can trade latency/throughput/cost per request via `providerOptions: { gateway: { serviceTier: 'priority' | 'flex' | 'default' } }`: `priority` = faster at higher cost (interactive/voice paths), `flex` = cheaper at possibly higher latency (batch schedules / low-urgency subagents), `default` = baseline. It is **best-effort** — an unavailable tier silently falls back to `default` and only an *invalid* value fails the request — and the tier that actually served the request is echoed back in the provider metadata, so log it if you depend on it. At launch this covers **OpenAI and Gemini only**: with our recommended `anthropic/claude-sonnet-5.5` pin it is a **no-op**, so reach for it only when you've pinned an OpenAI/Gemini model. **Answered at 0.45.0: eve does forward it — but not under the name written above.** On `defineAgent` the field is **`modelOptions.providerOptions`** (`Record<string, JsonObject>`), not a bare `providerOptions`, so the service tier is `modelOptions: { providerOptions: { gateway: { serviceTier: "flex" } } }`. The same block is where BYOK lives (`providerOptions.gateway.byok`), and eve decides at *compile* time whether a model is reached through the gateway or as a direct provider instance — a direct instance bypasses the gateway, and with it anything you set under `gateway`. Ref: <https://vercel.com/changelog/service-tiers-now-available-on-ai-gateway>.
* **Evaluation models (AI Gateway, AI SDK only).** For classification, routing, rubric scoring or verification *inside a tool*, an evaluation model answers typed questions about a `state` (string, object or array) instead of generating text: `import { experimental_decide as decide } from "ai"` (**AI SDK ≥ 7.0.128**), `model: "typesafe-ai/jev"` (or `gateway.decisionModel("typesafe-ai/jev")` with the Gateway provider instance), `questions` of type **`boolean`** (→ `probability`, optional `criteria: { true, false }`), **`choice`** (`criteria` = option → description; → `choice` + `probabilities`) or **`score`** (`criteria` = ≥ 2 labels lowest → highest; → interpolated `score` + per-rung `probabilities`). Several questions share one request; `result.usage` reports tokens and billing is per token. **Three ways in, all billed through the Gateway and all visible in its usage and observability** (changelog 2026-09-21): the **AI SDK** (`experimental_decide`, the path this skill uses); an existing **TypeSafe client** pointed at the Gateway — `new TypeSafeClient({ apiKey: process.env.AI_GATEWAY_API_KEY, baseURL: "https://ai-gateway.vercel.sh/typesafe" })`, whose `systemOne()` calls and `noul` questions stay unchanged; and a native **HTTP API**, `POST https://ai-gateway.vercel.sh/v1/evaluate` with `{ model, state, questions }` and a bearer key — the way a Python or Go service calls Jev without an AI SDK. **Not available** through the OpenAI-, Anthropic- or Cohere-compatible chat endpoints. Supports `providerOptions: { gateway: { zeroDataRetention: true } }`. Vendor claim, not ours: *"up to 193.6x faster and 444.6x cheaper than LLMs"* on TypeSafe's own workflow evaluations — measure on yours. Refs: <https://vercel.com/docs/ai-gateway/modalities/evaluation> · <https://vercel.com/changelog/typesafe-ai-jev-now-available-on-ai-gateway>. The eve-side use of the same API, `auto` (renamed from `autoModel` in eve 0.60.0, now imported from `eve/models`), is in `eve-concepts.md` §Agent config; the patterns for using it inside an agent — approval policy, tool guardrail, evals, triage, and where it does **not** fit — are `eve-patterns.md` §13.
* **Per-session token budget (cost control).** Set `limits` in `agent/agent.ts` to cap spend and
  cut off runaway loops before they bill:

  ```ts
  export default defineAgent({
    model: "anthropic/claude-sonnet-5.5",   // explicit pin — eve's own default keeps moving (google/gemini-helium since 1.21.0)
    defaultTools: false,
    // Since 0.82.0 the three token caps are replaced by one function (see eve-concepts.md §limits).
    limits: { sessionUsage: ({ window }) => window.inputTokens - window.cacheReadTokens >= 100_000 },
  });
  ```

  When a session exhausts the budget, eve ends it with a `session.failed` stream event carrying
  code `SESSION_TOKEN_LIMIT_REACHED` — the web client detects that to show a terminal "limit
  reached" state (see `eve-web-integration.md` → resumable chats). Size the caps to the surface:
  a public demo wants tight caps + the Vercel Firewall rate limit; an internal tool can run looser.
  For a cheap non-reasoning path, worldcup-eve also pins `reasoning: "low"` with a near-zero
  `providerOptions.anthropic.thinkingBudget`. ⚠️ **`[VERIFY]` the *field names* against the AI SDK / AI Gateway provider docs, not against eve** — eve types the block as `Record<string, JsonObject>` and hands it to the provider unopened, so `anthropic.thinkingBudget` and friends appear nowhere in `node_modules/eve/docs/` (re-checked at 0.45.0) and looking for them there will wrongly suggest they are stale. Note the nesting: they go under **`modelOptions.providerOptions`**, which *is* eve's and is typed.
* Write a real `agent/instructions.md` (system prompt) that states the agent's purpose and boundaries — the baseline eval will assert against it.
* **Copy `references/guards.template.ts` to `agent/lib/guards.ts`** — verbatim, no edits on the way in. It is the four defences from `eve-patterns.md` §11 in one dependency-free file: fence untrusted tool results, gate writes on provenance, bound what memory accepts, refuse in the result instead of throwing. Copy it whenever **any** tool will return content the business did not author — a review, a ticket, a page, an MCP connection's result — which is nearly every agent. Then add the fence notice to `instructions.md`, once, with nothing untrusted inside it. Re-copy it when the skill updates: the linter guarantees the template equals the file dev-flow's CI tests, so a re-copy is safe and the diff is readable.

## 4. Set the channel auth (fail closed)

* The scaffolded `agent/channels/eve.ts` ships `placeholderAuth()`, which **rejects production traffic** so an unauthenticated app can't go live by accident. The auth fallback is `[vercelOidc(), localDev(), placeholderAuth()]` (verified 0.30.0, still current at **0.47.6** — current npm `latest`) and does not admit browser users in production. ⚠️ **0.30.0 security fix**: `localDev()` now grants local access based on the *deployment*, not the request `Host` — a spoofed Host could previously obtain local-dev access on a self-hosted deploy; the exported `isLoopbackRequest` helper was removed. Upgrade if you self-host. To accept browser traffic, replace it with real auth — **first choice, a custom `AuthFn` on the session the web app already has** (Better Auth, Clerk, Auth.js), typically wired via `agent/lib/auth.ts`, with `tenantId` + identity attributes on the principal; OIDC-JWT or API keys for machine callers. `vercelOidc()` belongs only on Vercel and never as the only entry. `localDev()` is development only: a production build rejects it (401), and behind the Next proxy every request reaches the agent from loopback, so an IP allowlist inside the agent protects nothing (measured on eve 1.4.0). In a multi-tenant app add session ownership in the same file (`eve-patterns.md` §1bis). Never hardcode secrets; use env vars. Auth helpers are first-class and documented (`jwtHmac`, `jwtEcdsa`, `httpBasic`, `oidc`, plus `ForbiddenError`/`UnauthenticatedError` and `withAuthChallenges`). ⚠️ **Since 1.5.0 a rejection must be an `HttpError`** (`eve/channels/auth`; `ForbiddenError`/`UnauthenticatedError` extend it, `TooManyRequestsError` for a 429, `new HttpError(402, {...})` for any status): `routeAuth` no longer honours an arbitrary thrown object with a `response` property, so a hand-rolled error class that carried a `Response` no longer reaches the client with its status — throw an `HttpError` instead. A refused message creates no session. Since 1.7.0 `httpBasic()` rejects every request when its username or password is unset or blank, instead of comparing against an empty string — see the eve docs' *Auth and route protection* guide rather than guessing.

**Verified at 0.47.6**, including the scaffold's own template: the walk is still `[vercelOidc(), localDev(), placeholderAuth()]`, and **order is load-bearing** — put your own provider *first* and keep `vercelOidc()` ahead of `localDev()`, or a local Vercel OIDC bearer gets shadowed by the synthetic local principal. An entry that doesn't recognise the caller returns `null` and the walk continues; if every entry skips, eve answers **401 with a `WWW-Authenticate`** naming the schemes the configured entries declare. On a non-Vercel host, drop `vercelOidc()` unless you actually want to accept Vercel-issued tokens.

⚠️ **`none()` is the one that isn't a placeholder.** It accepts every request anonymously *and* **terminates whatever array it appears in** — entries after it never run. It is the right answer for a public demo and a silent hole anywhere else, so it belongs in a diff a human reads, never in a "make the 401 go away" edit.

## 5. Wire into the monorepo

* Add `apps/agent` to `pnpm-workspace.yaml` (if it uses an `apps/*` glob this is automatic).
* Add tasks to `turbo.json` so these run for the agent: `dev`, `build`, `lint`, `typecheck`, and an `eval` task that runs `eve eval`. `eve build` emits Nitro output under `.output/` and workflow state under `.workflow-data` — list both as the agent's Turbo `outputs` and add them to `.gitignore` (alongside `.eve/`).
* Make sure `pnpm install` at the root resolves the agent's deps.
* If `apps/web` fronts the agent (proxy/rewrites), forward **both** `/eve/` **and** `/.well-known/workflow/` (on the Postgres world only its `v1/webhook/`: `eve-security.md`). `withEve()` forwards only `/eve/*`, so in layout A the second one is a `rewrite` you write: `eve-web-integration.md` §Workflow callbacks.

## 6. Baseline eval

* Add at least one real eval case in `evals/` (sibling of `agent/`, file `*.eval.ts`) plus an `evals.config.ts`, using `defineEval` from `eve/evals`:

  ```ts
  import { defineEval } from "eve/evals";
  import { includes } from "eve/evals/expect";
  export default defineEval({
    description: "Agent responds and stays on its declared purpose.",
    async test(t) {
      await t.send("Hello — what do you do?");
      t.succeeded();
      t.check(t.reply, includes("..."));   // assert something true of your instructions
    },
  });
  ```

  CI gate: `eve eval --strict --junit .eve/junit.xml`. See `eve-capabilities.md` (Eval section) for assertions and the LLM judge.

## 7. Shared types package

* If `packages/types` does not yet exist in the monorepo, do not assume it or hand-roll it here — invoke **`monorepo-add-shared-package`** to create the package skeleton (package.json, tsconfig, exports map) following the monorepo's conventions, then populate it as below. This keeps the package consistent with every other `packages/*` in the workspace instead of a one-off.
* Create or update `packages/types` so it **re-exports eve's** session request shape and stream-event union (see `eve-web-integration.md`). Both `apps/web` and `apps/agent` import from here so the contract is single-sourced — do not redefine a parallel set of types.

## 8. Verify (Definition of Done)

```bash
eve info                                      # app resolves; routes + tools discovered
pnpm --filter agent lint typecheck build
pnpm --filter agent eval                      # runs `eve eval`
```

Then prove the HTTP API works end-to-end. Start the agent headless (`eve dev --no-ui`), open a session and read the stream:

```bash
# POST /eve/v1/session  -> sessionId in body + x-eve-session-id header (no continuation token since 0.31.0)
# GET  /eve/v1/session/:sessionId/stream  -> NDJSON (application/x-ndjson)
```

Record the exact commands used. (`GET /eve/v1/health` is the public health route for load balancers.)

## 9. Update the workflow contract

If `.workflow/meta.json` exists:

* Set `stack.agent = "eve"`.
* Append to `history`:

```json
{ "skill": "eve-agent", "action": "scaffold", "ran_at": "<ISO8601>" }
```

If there is no `.workflow/`, skip this and tell the user the agent is scaffolded but not tracked in a dev-flow workflow.

## The terminal UI — what `eve dev` actually gives you

**Read 2026-11-05 against eve@0.91.0's `docs/guides/dev-tui.md`**, previously uncovered. `eve dev` is not
only a server: it opens an interactive TUI where you talk to the agent, approve tool calls and answer its
questions. Worth knowing before telling anyone to "run eve dev and check".

**Slash commands**, and the two distinctions that bite: `/new` (alias `/reset`) starts a **fresh session**
and clears the screen, while `/clear` cancels the running turn and every working task and then wipes the
**model-message history of the session you keep**; `/cancel` cancels the turn but keeps the context of
work that already finished, while `/compact` compacts the current context. Then `/model`, `/login`,
`/add`, `/deploy`, `/traces`, `/loglevel`, `/info`, `/help`, `/exit`. ⚠️ **`/login`, `/model`, `/add`,
`/deploy`, `/info` and `/traces` work only in local `eve dev`, never through `eve remote connect`.**

**Credentials, which is the part worth being precise about in a shared repo:** eve stores API keys and its
OAuth refresh credentials in the **OS secret store, never in project files**, and records only the
non-secret connection and team in `.eve/provider.json`. The last successful login becomes the machine
default, and a key chosen through `/login` **takes precedence over the same provider's key in your
shell** — so a project that looks like it reads your env may not be. **Credential discovery runs only in
local development**: a deployment needs `AI_GATEWAY_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or
project OIDC credentials, and **ChatGPT subscription models are local-only** — a subscription cannot
back a deployed agent.

**Steering, which is a real capability and not just a nicety:** pressing `Enter` during a turn adds your
message to the *running* turn. Before the agent starts writing its reply, steering stops the model and
continues the turn with your message (running tools finish first); after the reply starts, the streamed
text stays and your message joins at the next step. Slash commands run immediately, even mid-turn.

**Display flags** are the renamed ones: `--show-tools`, `--show-reasoning`, `--show-subagents`
(`collapsed` default, `full`, `hidden`), plus `--logs`, `--host`, `--port` and `--no-ui`. Every `eve dev`
process writes diagnostics to `.eve/logs/` **regardless of the display mode**, so `/loglevel` filters what
you see and never what is recorded — read the rest with `eve logs`. `EVE_TUI_RENDER_MARKDOWN=0` drops
rendered Markdown.

⚠️ **A "stranded" session refuses new messages and approvals**, and the TUI says why. `/new` ends it;
**`/clear` is refused**, because it would keep the stranded session. See §Self-hosting below for what
strands one.

## Self-hosting — the two pages that decide whether `eve start` survives an upgrade

**Read 2026-11-05 against `docs/guides/deployment/workflow-worlds.md` and `self-hosted-operations.md`**,
both previously uncovered. Only relevant when a project runs `eve start` on its own infrastructure
rather than deploying to Vercel — but when it does, these two facts decide the architecture.

**A Workflow world is where sessions live.** eve runs every session as a Workflow SDK workflow, and the
world stores its event log, step results, pending input and streams:

| World | Storage | Processes | After an eve version upgrade |
|---|---|---|---|
| **Local** (default for `eve start`) | files under `.eve/.workflow-data` | **one** | existing sessions cannot resume |
| **Postgres** (`@workflow/world-postgres`) | a PostgreSQL database | any number of replicas | cannot resume by default; **with deployment routing** (eve ≥ 1.7, world ≥ 5.5.2) the old build finishes its runs and idle sessions can move |
| **Vercel Workflow** | managed | managed | runs continue on their deployments; idle sessions can move |

🔴 **Upgrading eve strands every session the previous version built.** Their history stays readable and
they cannot resume — on the local world always, and on Postgres unless the deployment routing of eve ≥ 1.7
was on *before* those runs started (`eve-concepts.md` §Self-hosting has the setup); Vercel Workflow carries runs across.
A new message to the channel address starts a **replacement** session, with `ctx.session.predecessor`
naming the stranded one. A new build on the *same* eve version resumes everything, so this is a cost of
upgrading eve, not of deploying. For a product with long-lived sessions, that is a release-planning fact,
not an ops detail.

**Replicas need the Postgres world** — the local world serves one process, and pointing
`WORKFLOW_LOCAL_BASE_URL` at a load balancer makes another replica reject forwarded messages with **401**.
With Postgres: `pnpm add @workflow/world-postgres`, select it as `experimental.workflow.world` in
`agent/agent.ts`, set `WORKFLOW_POSTGRES_URL` (it also reads `DATABASE_URL`), and run `bootstrap`
**before the first start and again before any build that upgrades the package**. Two operational traps:
**run schedules on one replica only** (`eve start --no-schedules` or `EVE_SCHEDULES_DISABLED=1` on the
others, or they fire once per replica), and **give every replica access to the same sandboxes** — a
Docker sandbox lives on its creating host's daemon, so a replica elsewhere either starts a fresh one
without the earlier files or fails with `SandboxTemplateNotProvisionedError`. Use Vercel Sandbox or a
custom provider across hosts.

⚠️ **The Postgres world stores workflow inputs, outputs and stream contents unencrypted, and keeps
finished runs until you delete them.** That is conversation content in a database you back up — it
belongs in the GDPR register `compliance-audit` builds, and `agent-config` §run-data-retention is where
the deletion policy lives. Also pool sizing, since the default fails under load: concurrency defaults to
50 and the pool to 10, while Graphile Worker wants at least concurrency + 2, so set
`WORKFLOW_POSTGRES_MAX_POOL_SIZE=52` and size the database for **every replica's** pool.

**Callbacks will not work on a private network.** Outside `eve dev`, eve **refuses callback hosts that
are, or resolve to, loopback, private, link-local or reserved addresses** — so remote agents and
sign-in links between services over `127.0.0.1` or a private LAN simply do not work, and need a public
callback origin. A world package must also match eve's `@workflow/*` major (currently **5.x**); eve
checks at startup and fails with the version to install.

## Deploy (when asked)

* `eve link` to attach the Vercel project + pull AI Gateway credentials, then `eve deploy` for production. Model usage bills through the Vercel AI Gateway.

## Common pitfalls

* Adding the agent at the repo root instead of `apps/agent` (breaks the monorepo).
* Putting `evals/` inside `agent/` — it must be a sibling of `agent/`.
* Letting `apps/web` import the agent as a library, or hand-rolling fetch/NDJSON parsing instead of using `withEve()` + `useEveAgent()`.
* Hardcoding secrets in `agent.ts` or `channels/eve.ts` — always use env vars.
* Forgetting the `eval` task in `turbo.json`, which silently removes the quality gate.
* Shipping a prod channel with no real authenticator — eve fails closed, so the agent will reject traffic.
* ⚠️ **Trusting the `AGENTS.md` that ships with Vercel's eve templates.** Both
  [`vercel/eve-examples`](https://github.com/vercel/eve-examples) and the archived
  `vercel-labs/eve-slack-agent-template` write one standing instruction —
  *"always read the relevant guide in `node_modules/eve/dist/docs/public/`"* — and **that directory
  does not exist**. Checked with `npm pack` at 0.24.0 (the archived template's own pin), 0.39.3 (the
  maintained one's) and 0.47.6: zero entries under `dist/docs/`, 88–99 under `docs/`. The path has
  always been **`node_modules/eve/docs/`**. It is the worst place for the error to sit: the agent
  reads it once at session start, the directory listing comes back empty, and it falls back to
  recalling an API instead of reading one. **If a project was scaffolded from an eve template, fix
  its `AGENTS.md` before trusting anything built in it.**
