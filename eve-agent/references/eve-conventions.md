# eve-conventions — cross-cutting rules, import map, and best practices

These are the rules that apply across every mode. They come from the eve.dev docs
(2026-06); always re-confirm exact signatures against `node_modules/eve/docs/` and the
TypeScript types of the **installed** version — names and defaults can drift.

## Import map (each capability has its own subpath)

> **Your own shared code**: declare a Node subpath import once — `"imports": { "#*": "./agent/*" }` in `package.json` — then import shared helpers as `#lib/<domain>/<file>.js` from anywhere in the agent, including subagents, instead of climbing relative paths. Put non-behavioural constants (key layouts, size caps, id formats, vocabularies) in `agent/lib/<domain>/config.ts` and expose capabilities as **tool factories** in `agent/lib/<domain>/tools.ts`, so several agents mount the same tool with their own parameters. See `eve-patterns.md` §7. **This is our house convention, not eve's** — eve's own docs use relative `../lib/<file>` throughout and never show a `#…` import, so nothing here depends on the eve version; what it depends on is Node's `imports` field and your `tsconfig`. Note the `.js` inside a `#…` specifier is Node's subpath-import rule and is separate from the extensionless relative imports eve's scaffolds produce.

Only `defineAgent` / `defineRemoteAgent` come from bare `eve`. Everything else is namespaced:

| Helper | Module |
|---|---|
| `defineAgent`, `defineRemoteAgent` | `eve` |
| `defineTool`, `disableTool`, `defineDynamic`, `toolOutput`, background-task types | `eve/tools` |
| approval policies `always` / `once` / `never` (+ `Approval`/`ApprovalContext`/`ApprovalStatus` types) | `eve/tools/approval` (types also on `eve/tools`) |
| built-in tool definitions — `bash`, `readFile`, `writeFile`, `webFetch` | **one subpath each**, named after the tool: `eve/tools/bash`, `/read_file`, `/write_file`, `/edit_file`, `/web_fetch`, `/web_search` (eve 1.4.0; `/todo` went in 0.65.0). **`eve/tools/defaults` was removed in 0.45.0; `eve/tools/load_skill` in 0.76.0** (skills load through the framework's `eve__skill`, which has no override subpath) |
| the opt-in ones, not registered by default — `glob`, `grep`, `workflow` (lowercase since 0.64), `sleep`, `webSearch` | `eve/tools/glob`, `/grep`, `/workflow`, `/sleep`, `/web_search` |
| `defineSkill` | `eve/skills` |
| `defineInstructions` | `eve/instructions` |
| `defineDynamic` | `eve/tools` · `eve/skills` · `eve/instructions` |
| `defineChannel` + route verbs `GET/POST/PUT/PATCH/DELETE/WS` | `eve/channels` |
| `chatSdkChannel` (messaging surfaces via adapters) | `eve/channels/chat-sdk` |
| `defineMcpClientConnection`, `defineOpenAPIConnection` | `eve/connections` |
| `defineHook` | `eve/hooks` |
| `defineMemory` | `eve/memory` — providers on `eve/memory/file` (`fileMemory`, `inMemory`, `vercelBlob` via `eve/memory/file/vercel`), scope helpers on `eve/memory/scope` (`byPrincipal`) |
| `defineSchedule` | `eve/schedules` |
| `defineState` | `eve/context` |
| `defineSandbox`, `defineParentSandbox`, `DefaultSandbox` | `eve/sandbox` |
| the provider environments — `VercelSandbox`, `DockerSandbox`, `JustBashSandbox` (**0.64: classes with `.environment()`, replacing the `vercel()`/`docker()` factories**; `MicrosandboxSandbox` and `/microsandbox` **removed in 0.83.0**), plus `defineSandboxProvider` on `eve/sandbox/provider` | `eve/sandbox/vercel`, `/docker`, `/just-bash` — **one subpath each**, not `eve/sandbox` |
| channel authenticators `localDev`/`vercelOidc`/`placeholderAuth` | `eve/channels/auth` |
| `slackChannel` (+ per-platform channels) | `eve/channels/slack` (etc.) |
| `mcpChannel` — publishes the agent **as** an MCP server | `eve/channels/mcp` (not to be confused with `defineMcpClientConnection`, which calls one) |
| Connect credentials `connectSlackCredentials`/`connectGitHubCredentials` | `@vercel/connect/eve` |
| `defineInstrumentation` | `eve/instrumentation` |
| `defineEval`, `defineEvalConfig` | `eve/evals` |
| value matchers `includes`/`equals`/`matches`/`similarity`/`satisfies` | `eve/evals/expect` |
| `Client` (typed client) | `eve/client` |
| `withEve` (Next.js config wrapper) | `eve/next` |
| `useEveAgent` (React hook) | `eve/react` (also `eve/vue`, `eve/svelte`) |
| outbound auth `vercelOidc`/`bearer`/`basic` | `eve/agents/auth` |

**There is no `defineSubagent`.** A local subagent is a directory `agent/subagents/<id>/`
with an `agent.ts` that exports a description; a remote subagent uses `defineRemoteAgent`.

## Identity is the file path

`agent/tools/get_weather.ts` → tool `get_weather`; `agent/connections/linear.ts` →
connection `linear`; `agent/schedules/billing/sweep.ts` → `billing/sweep`. No `id`/`name`
field is authored. The **root agent name comes from `package.json` `name`**. A wrong
filename fails resolution rather than silently no-op'ing, and a subagent dir colliding with
a tool name fails the build.

## Where a rule lives — tool description, instructions, or skill

Three places can hold the same sentence, and the choice is usually made by whoever is typing. It has
an answer:

| A rule that applies… | lives in… | because |
|---|---|---|
| while the model is filling in **that one tool's** arguments | the tool's **`description`** | it is read exactly when it applies, and costs nothing on turns that never call the tool |
| on **most** turns — the core journey, the house grammar, the order of operations | **`instructions.md`** | it must be true before the model decides anything, and it sits in the cached prefix |
| on a **minority** of requests, and is a multi-step procedure | an **`agent/skills/<name>.md`**, loaded on demand | it would be dead weight in the prefix on every turn that does not need it |

**The principle that decides the edge cases: a rule the core journey needs on most conversations
moves down a layer.** A skill the agent loads on nearly every turn should have been instructions; an
instruction that only matters inside one tool call should have been that tool's description. Both
mistakes are invisible — the agent still works, it just pays for the wrong thing on every turn.

Two consequences worth stating. A skill's `description` names **the class of request**, not sample
utterances: the model matches on intent, and a list of phrasings both bloats the index and makes it
worse at anything unphrased. And moving a rule between layers **changes prompt bytes**, so it
invalidates the cache — batch such moves rather than trickling them.

Adapted from Anthropic's [commerce-agents](https://github.com/anthropics/commerce-agents), whose
architecture skill states the same layering as "the one statement of the layering".

## Root-only vs subagent-local slots

Root-only: `agent.ts`, `instrumentation.ts`, `channels/`, `schedules/`. Subagent-capable:
`tools/`, `skills/`, `connections/`, `hooks/`, `sandbox/`, `lib/`, nested `subagents/`.
`instructions.md` is required at root, optional per subagent. **Never author both
`instructions.md` and `instructions.ts` at the root** — it is a build error.

## Durability & idempotency (the rule scaffolds get wrong)

Every turn runs as a **durable workflow** on the Workflow SDK: Session → Turn → Step, where
a Step is a checkpoint (one model call + its tool calls). Completed steps replay their
recorded result; **an interrupted step re-runs**. Therefore any tool with a non-idempotent
side effect (payment, delete, email, external write) MUST be either made idempotent or
**approval-gated** — gating a side effect on approval is also what makes it replay-safe.

```ts
import { defineTool } from "eve/tools";
import { always } from "eve/tools/approval";   // or once() / never() (default)
export default defineTool({
  approval: always(),
  inputSchema: z.object({ /* … */ }),
  async execute(input, ctx) { /* … */ },
});
```

`approval` also accepts a **custom policy** when the decision depends on the input or the
caller. It receives the session context plus `{ toolName, toolInput, toolAnnotations, callId, abortSignal }`
(⚠️ **`approvedTools` and `approvalKey` are gone since 0.84.0** — verified against the shipped `.d.ts`:
`approvedTools` appears in 14 files at 0.80.1 and none at 0.91.0. To reuse a prior consent, return
`once()`'s decision unchanged rather than inspecting a list.)
**`toolAnnotations` is new and is the useful half**: for a *connection's* tool it carries the server's own
MCP `ToolAnnotations` — `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint` — so a policy
can require a person only for calls the server itself calls destructive, instead of matching tool names by
hand. It is **absent for authored tools** and for servers that declare none, and eve's own type says the
quiet part: *hints are only as trustworthy as the server*. Treat a missing or `readOnlyHint: true`
annotation from a third-party server as unknown, never as safe.
⚠️ An **agent-wide `approval`** in `agent.ts` also gates `eve__search` and `eve__skill` (1.30.0
`docs/human-in-the-loop.md`): allow both by `toolName`, or every tool lookup asks a person first.
A custom policy and returns `"user-approval"` (pause for a person), `"not-applicable"` (continue),
or `"approved"`/`"denied"` (decide automatically; use `{ type, reason }` to tell the model
why). Booleans are the legacy predicate shape and still work. Guard `toolInput` — it can be
undefined:

```ts
approval: ({ session, toolInput }) => {
  if (toolInput?.tenantId !== session.auth.current?.attributes.tenantId) return "denied";
  return (toolInput?.amount ?? 0) > 1000 ? "user-approval" : "not-applicable";
},
```

**Approval is consent, never a loan of identity (eve 0.78.0).** An approved call always runs as
the **requester** — their identity, connections and credentials, policy re-checked before dispatch
— whoever approved it. This **reverses** the rule eve shipped before 0.78.0 (and its docs stated):
"if a tool is approved by another user, the approved call runs with that user's auth", which let a
requester borrow an approver's access. A tool that genuinely must act with the approver's access
says so explicitly: `ctx.approval.responder` is the approving principal and
`ctx.approval.responder.getToken(provider)` resolves *their* token (0.79.1, `defineTool` only); gate
who may approve with an `approval.response` policy on `response.principal`. Two smaller additions:
`approval: { request, prompt: ({ input }) => "…" }` puts an input-aware summary on the approval card
(0.79.0), and a connection policy now receives the MCP server's `toolAnnotations`
(`readOnlyHint`, `destructiveHint`) — **a hint the server declares about itself**, so skip approval on
`readOnlyHint` only for a server you trust.

Markdown schedules dispatch turns as the app principal (`authenticator: "app"`,
`principalId: "eve:app"`, `principalType: "runtime"`) — match all three in a policy to skip
approval for automated turns while still prompting humans (then pair with idempotency keys,
since skipped approval means a replayed step can re-fire the side effect).

🔴 **Approval floor: eve ≥ 1.7.0 for any tool that needs both a connection sign-in and a person's
approval.** Before 1.7.0 a call that paused for a connection sign-in **resumed without asking for
approval** even when its policy now required a person (#7022, a Bug Fixes line, not flagged as
security). Same release: accepted-but-unstarted approvals survive step retries instead of being
asked again (#7152), and `clientContext` sent with an approval answer no longer queues extra model
steps (#7155). A project pinned below 1.7.0 with an `always()` tool behind a sign-in is a
`compliance-audit` finding, not a drift item.

HITL surfaces as `input.requested` / `authorization.required` stream events; the run parks
durably at `session.waiting` and resumes when the client answers via `respond(inputResponses, …)` (a separate call from `send` since 0.31.0) keyed
by `requestId`. The built-in `ask_question` tool (`{ prompt, options?, allowFreeform? }`)
is the other HITL path.

## Security model

Two trust zones: the **app runtime** (trusted — has `process.env`/secrets, runs tool
`execute` and durable execution) and the **sandbox** (isolated — own `/workspace`, no
`process.env`, no secrets; only shell/`bash` runs there). Rules:

* Secrets live in `process.env` only — never in `agent.ts`, the compiled manifest, or the
  sandbox. The model sees only a tool's returned value, never the key.
* Sandbox network policy defaults to `allow-all`; set `deny-all` or an allow-list — since 0.64 as an
  option of `environment.open()`, or `sandbox.setNetworkPolicy(...)` afterwards — for
  sensitive/regulated/production workloads.
* Connection tokens come from `auth.getToken()` → `{ token, expiresAt? }`, are cached per
  step, never serialized to durable state, and never reach the model.

## Auth fails closed

The default eve HTTP channel ships `placeholderAuth()`, which **rejects production traffic**
so an unauthenticated app can't go live by accident. The auth fallback `[vercelOidc(),
localDev()]` also does not admit browser users in production. To accept browser traffic,
replace it with real auth (Clerk / Auth.js / OIDC-JWT / API keys / a custom `AuthFn`) in
`agent/channels/eve.ts`, and put a `tenantId` (and other identity attributes) on the
principal. **Never derive tenant/user from model input** — only from verified
`ctx.session.auth.current`.

## Built-in default harness

The model already has up to ten tools with zero code — and **the set is smaller than it used to
be**. On by default (eve 1.4.0, `docs/concepts/built-in-tools.md`): `bash`, `read_file`, `write_file`, **`edit_file`**, `web_fetch` (**`todo` was removed in 0.65.0** — an `agent/tools/todo.ts`, even a `disableTool()` sentinel, now fails the build). Conditional: `agent`
(root session only), `ask_question` (only where the session can request input), `web_search` (only
on a provider that supports it), and the **catalog tools** `eve__skill` (any skill), `eve__tool`
(anything it can call: a deferred tool or agent, or a connection) and `eve__search` (anything
`eve__tool` can call, plus deferred skills). **The harness advertises only what the current session
actually has**, so "it's built in" and "the model can see it right now" are two different claims.

**`defaultTools: false` in `agent.ts` removes every optional default at once** (eve 1.4.0) and is this
skill's scaffold default: add back only what the product declares, with `eve add tool/<name>`. It does
not remove the catalog tools, which eve adds from what the session can reach. One `disableTool()`
sentinel per tool is the older, weaker form — a missed one stays on (SKILL.md, Scaffold step 4).

⚠️ **0.76.0 renamed everything eve adds itself into a reserved `eve` namespace, with no aliases.**
`load_skill` → `eve__skill` (input `{ name }`, not `{ skill }`; the `eve/tools/load_skill` export is
**gone** from the `exports` map), `connection_search` + `connection_execute` → `eve__search` +
`eve__tool`, `task_wait`/`task_cancel` → `eve__task_wait`/`eve__task_cancel`, `final_output` →
`eve__reply`. A tool, subagent, skill, connection or extension mount named `eve` or `eve__*` fails
to build; a connection owns every name under `<connection>__`. **Saved "always approve" decisions on
connection tools reset**, because approvals are now keyed `<connection>__<tool>`. Update evals,
approval policies, hooks and channel code that match the old names. Skill names: ASCII letters,
digits, `_`, `-`, start alphanumeric, ≤ 64 chars. New: `deferred: true` on a tool or skill (and
`tool: "deferred"` on an agent) keeps it out of the initial tool list and findable via
`eve__search` — the lever for an agent with many tools.

**`glob` and `grep` left the default set in 0.39.0.** They are still framework tools, but an agent
that wants them has to say so — one line each:

```ts title="agent/tools/glob.ts"
export { glob as default } from "eve/tools/glob";   // same shape for grep
```

Override a default by creating `agent/tools/<name>.ts` that re-imports the definition **from its own
subpath** (`eve/tools/write_file`, `eve/tools/bash`, …) and spreads it; disable one with the
`disableTool()` sentinel. **The filename picks the tool**, both to override and to disable — not the
export name. Don't re-implement what the harness gives you.

## Sandbox backend — don't spin up a VM you don't use

The sandbox only matters for tools that run **shell / file / code** work. An agent that answers
purely from its own `defineTool` `execute` (app-runtime data, API calls) never touches it.
**`defaultTools: false` does not switch it off**: with no `agent/sandbox.ts`, `eve build` still prepares the
default one, and on a machine with Docker (every GitHub `ubuntu` runner) that means pulling
`ghcr.io/vercel/eve:<tag>` at every build. When the registry refuses, the build fails, in CI and in any
deploy that builds beside a Docker daemon (measured on eve 1.29.0, 2026-12-28: `error from registry: denied`).

**What the agent does decides, project by project.** "None" is the choice for an agent that needs neither files
nor commands today, not a rule for every agent, and it is one file to change back:

| The agent… | `agent/sandbox.ts` | At build time |
|---|---|---|
| only calls its own tools | `NoSandbox`, below | nothing to prepare |
| reads attached files, has skills, or uses file tools without native programs | `JustBashSandbox` | no container and no download; `just-bash` installed in the app, at the version eve asks for |
| runs native programs, or code nobody trusts | `DockerSandbox`, or `VercelSandbox` on Vercel | the image is downloaded, once if CI keeps it (below) |

```ts
// agent/sandbox.ts
import { defineSandbox } from "eve/sandbox";
import { defineSandboxProvider } from "eve/sandbox/provider";

// No tool here needs a shell or files, so nothing is prepared or downloaded at build time.
const refuse = async (): Promise<never> => {
  throw new Error("This agent has no sandbox. A tool that needs one has to choose a real provider in agent/sandbox.ts.");
};

const NoSandbox = defineSandboxProvider({
  name: "none",
  environment: () => ({ prepare: async () => ({}), start: refuse, resume: refuse, onSessionEnd: async () => {} }),
});

export const environment = NoSandbox.environment();
export default defineSandbox(() => environment.open());
```

It adds no package and fails closed: a tool that later calls `ctx.getSandbox()` gets that error instead of a
shell nobody chose. **An attached file needs a sandbox, not a container**: eve copies every attachment into it
before the model sees the message, so with `NoSandbox` that turn fails and with `JustBashSandbox` it is answered
(both tried on a production build, eve 1.29.0). Images and PDFs then reach a model that reads them natively.

**Moving up** goes in the pull request of the feature that needs it, with a test that uses it:

```ts
// agent/sandbox.ts — files, no container
import { defineSandbox } from "eve/sandbox";
import { JustBashSandbox } from "eve/sandbox/just-bash";
export const environment = JustBashSandbox.environment();
export default defineSandbox(() => environment.open());
```

just-bash runs no native programs and isolates no network, so it is not the place for untrusted code. For that,
`DockerSandbox.environment()` with `environment.open({ networkPolicy: "deny-all" })`.

**With Docker, CI need not download at every run.** eve pulls only when the image is missing locally (default
`pullPolicy`), so restore a `docker save` archive with `actions/cache` and `docker load` it before the build,
keyed on the eve version. The first run and each eve version that pins a new image still download. eve retries a
dropped connection by itself, but not `denied`. `[VERIFY]` the skipped pull is checked (eve 1.29.0, a stand-in
`docker` that has the image); the cache steps in a real workflow are not. The image is 134 MB compressed.

Do not get there with `eve build --skip-sandbox-prewarm` (eve marks that output as not deployable) or by
building the agent only when its files change: CI then stops proving that the agent builds, or the download
comes back on exactly the pull requests that change it.

**A child can share the parent's live sandbox** (0.39.0): return `parent.sandbox` from the child's
`defineSandbox` callback and both see the same files, processes, workspace and home across sessions — the
right shape when a specialist continues work the lead started, and the wrong one when the child is meant to
be isolated. eve rejects the combination of `parent.sandbox` with the child's own managed workspace or skill
resources **before execution**, so this fails at deploy rather than mid-turn.

Reach for a real provider only once a tool actually shells out or executes untrusted code; then
apply the network policy from the Security model below. When you do pick `VercelSandbox`, Vercel Sandbox went **globally available on 2026-08-24** and the region is now a
decision, not a given:

| | |
|---|---|
| Regions | **all Vercel compute regions** since 2026-09-10. The SDK's own union (`@vercel/sandbox@3.3.0`, `SandboxRegion`) names 19: `iad1` `sfo1` `cle1` `cdg1` `fra1` `arn1` `sin1` `pdx1` `lhr1` `icn1` `bom1` `cpt1` `dub1` `gru1` `hkg1` `syd1` `yul1` `hnd1` `kix1`, plus `(string & {})` so a new one type-checks before the union catches up |
| **Default** | **`iad1`** — US East. An EU project gets a US sandbox unless someone says otherwise |
| Per sandbox | `region` (SDK) / **`--region`** (CLI) |
| Failover | `failoverRegions` (SDK) / **`--failover-regions`** (CLI) — **Pro and Enterprise only**, so don't design around it on Hobby. From the CLI's own help: *"Must not include the sandbox region. Pass `none` for no failover regions, overriding the project default."* |
| Project default | Settings → Sandboxes. `[VERIFY]` there is no `--sandbox-region` flag on `vercel sandbox create` or `vercel project` (checked 2026-09-12, re-checked 2026-12-18 in CLI 69.5.1: `sandbox create --help` lists `--region`, default `iad1`, and `--failover-regions`, still no project-default flag) — this table said there was, and it was wrong |
| Cost | **rates vary by region** since the expansion: Active CPU and Provisioned Memory are priced per region, so "put it near the data" now has a bill attached |

Two consequences worth planning for rather than discovering:

- **The default is US.** A sandbox in `iad1` reaching an EU-resident database is both slow and a transfer question
  `compliance-audit` asks under **R3**. Put the sandbox where the data already is, and record the choice.
- **Update the SDK/CLI before naming a new region.** Vercel's changelog is explicit: *"If you use the Sandbox
  SDK or CLI, update it to the latest version before selecting one of the newly supported regions."* An old
  client with a valid region string fails at create time, not at type-check.
- **Existing sandboxes do not move.** *"Existing sandboxes remain in the regions where they were created."*
- **Snapshots are region-locked** — *"snapshots stay in the region where they were created and can't be moved."* So
  the region is effectively chosen once, at the point you start seeding; moving later means rebuilding them.

**Can you set the region from the Vercel environment? Not today** — checked against `eve@0.47.6` (`npm pack`, `.d.ts`) and unchanged by 0.64's rewrite, where the same options moved onto `VercelSandbox.environment()` / `open()` — `failoverRegions` still present, still not reachable:

- **eve's side is already open.** `VercelSandboxCreateOptions` is a structural passthrough of the SDK's
  `Sandbox.create` params minus a fixed exclusion list — `mounts`, `name`, `onResume`, `persistent`,
  `runtime`, `signal`. `region` and `failoverRegions` are not excluded, so eve forwards them *by
  construction*, with nothing to add on its side.
- **The vendored SDK is what's behind.** eve compiles `@vercel/sandbox` **2.8.0** into
  `#compiled/@vercel/sandbox`; the fields landed in **3.x** (`@vercel/sandbox@3.1.0` has `region?: SandboxRegion`
  and `failoverRegions?: SandboxRegion[]` on `BaseCreateSandboxParams`, and on `update()`). Against 2.8.0 the
  passthrough resolves to a type that has neither — so the option doesn't typecheck, and the client that
  actually calls the API is 2.8.0 either way. Bumping your own `@vercel/sandbox` does not change this:
  the copy eve calls is bundled at eve's build, not resolved from your `node_modules`.
- **So set it as the project default** (Settings → Sandboxes, or `--sandbox-region`) until eve revendors 3.x,
  and **re-check the exclusion list**, not the docs, when it does — the day the vendored SDK moves, the
  passthrough starts working with no eve release note to announce it.

Two facts worth taking from the SDK rather than the changelog, because they're stated in the types:
`DEFAULT_SANDBOX_REGION = "iad1"` (the US default is the SDK's, not a Vercel-side setting), and
`SandboxRegion = "iad1" | "sfo1" | "cle1" | "cdg1" | (string & {})` — the open union means a new region works
the moment the platform has it, without an SDK bump. The Pro/Enterprise gate on `failoverRegions` is the
changelog's claim only; a type can't express a plan tier.

**Not the same axis as `run`.** [`run`](https://github.com/vercel-labs/run) isolates *model-written JavaScript* in an in-process QuickJS context whose only egress is the `hostFunctions` you pass it; a sandbox backend isolates *shell and code tools* at the OS level. One is for "the model wrote a program", the other for "a tool needs a machine". Reaching for a VM when you meant the first is startup cost for nothing — and reaching for QuickJS when you meant the second gives you no OS isolation at all. See `eve-concepts.md` §The general form. (`roprgm/worldcup-eve` uses `just-bash`
for exactly this reason.) The `eve/sandbox/just-bash` subpath is confirmed against `eve@0.47.6`'s `exports`.

## State & per-session context

`defineState("namespaced.key", () => initial)` from `eve/context` is durable **per session**,
survives step/redeploy boundaries, does **not** reset per turn (reset via a `turn.started`
hook), and does **not** cross the parent↔subagent boundary (subagents get fresh instances).
Per-session/per-caller context that must resolve at runtime belongs in `defineDynamic`
(reading `ctx.session.auth`), not in `instructions.ts` (which runs once at build time and is
baked into the manifest). Write `execute`/resolvers as **inline** function expressions — the
bundler does not capture `execute: someFn` and it fails on replay.

## Deploy & monorepo wiring

* `eve build` emits Nitro output under `.output/` and writes workflow state under
  `.workflow-data`. Gitignore both, and list them as Turbo task `outputs` for `apps/agent`.
* Deploy with `eve link` (pulls Vercel AI Gateway credentials) + `eve deploy`, or
  `vercel deploy` (not `--prebuilt` when skipping prewarming).
* When `apps/web` fronts the agent, the proxy/rewrites must forward **both** `/eve/` **and**
  `/.well-known/workflow/` (on the Postgres world only its `v1/webhook/`: `eve-security.md`).
* Model credentials via env, three options (per `docs/getting-started.mdx`; `/docs/installation` before 1.0): `AI_GATEWAY_API_KEY`
  (gateway, the default path), **`VERCEL_OIDC_TOKEN`** (when running against a linked Vercel
  project — what `eve link` sets up), or a direct provider key (`ANTHROPIC_API_KEY`, …) plus the
  matching `@ai-sdk/*` package for direct routing.
* Prereqs: **Node ≥ 24** and npm. ⚠️ **eve's scaffold default keeps moving** — `zai/glm-5.2` (0.36.0),
  `openai/gpt-5.6-luna-fast` (0.47.2), `spacexai/grok-4.7` (0.63.0), `openai/gpt-6-luna-fast` (1.4.0) and
  **`google/gemini-helium` since 1.21.0** (`DEFAULT_AGENT_MODEL_ID`, read 2026-12-29), the single constant baked in by `eve init`,
  resolved for a config-less agent, and pre-selected in the setup model picker (`--model` overrides it).
  In the dev TUI the default also depends on the connection. That is the point: **this skill pins the
  model explicitly** (`stack_config.default_model`, else `anthropic/claude-sonnet-5.5`) and never relies on
  the scaffold default — and whatever the model is, check whether it accepts image input before handing
  an agent a screenshot.
  The `model` field also accepts `defineDynamic({ events })` for per-session model choice — since
  0.33.0 there is no `fallback`; every matching handler must return a concrete model.
* Tool `inputSchema` needs a Standard-Schema-capable Zod (**Zod 4**; Zod 3 fails) — or any
  Standard Schema / plain JSON Schema object. The scaffold does not freeze a version: `eve init` substitutes a `__EVE_INIT_ZOD_VERSION__` token, whose default tracks eve's own dependency — **`4.5.4` at 0.47.6**, up from 4.4.3 at 0.45.0. The same mechanism pins `ai` (`^7.0.82`), `@vercel/connect` (`1.0.0`) and the Node engine (`>=24`). Read the pin from the generated `package.json`, never from memory.
* ⚠️ **Relative imports do *not* need `.js` extensions** — this file said they did, and eve's own
  scaffolds disagree: `eve init`, the extension scaffold and the Web Chat template all emit
  `module: "esnext"` + `moduleResolution: "bundler"`, and every relative import in eve's docs is
  extensionless (`from "../lib/tenant"`). Add extensions only if *your* project runs `NodeNext` —
  e.g. an agent adopted into an existing repo with that setting — where it is TypeScript's rule, not
  eve's.
* `eve dev <url>` connects the TUI to a **deployed** agent — use it to smoke-test after
  deploy. Plain `vercel deploy` may need `VERCEL_USE_EXPERIMENTAL_FRAMEWORKS=1` to recognize
  eve as a framework (`eve deploy` sets it itself). `[VERIFY]` — the flag is a Vercel-side toggle, absent from eve's shipped docs at 0.45.0, so check it against the Vercel CLI rather than against eve.
* For multi-tenant work read `node_modules/eve/docs/patterns/` — `multi-tenant-auth`,
  `multi-tenant-approvals`, `multi-tenant-memory`, `dynamic-scheduling` are canonical recipes,
  written up (composition + load-bearing API + non-negotiable rules) in `references/eve-patterns.md`.
* Self-host: `eve build` + `PORT=3000 eve start --host 0.0.0.0`, persistent `.workflow-data`,
  Nitro scheduled-task runner if schedules exist, and a real authenticator replacing
  `vercelOidc()`.

## Observability — inspecting deployed runs

Deployed on Vercel, an eve project gets an **Agent Runs** tab (trigger, duration, token usage per
session). Two corrections to that sentence as of eve 0.71 / 2026-10-03, both of which change what you
tell a client: Agent Runs is in **Beta** (on Hobby, Pro and Enterprise) and **the tab requires
enablement for the Vercel team** — it is not automatic, and if it does not appear the answer is a
conversation with Vercel, not a config change. Usage bills at **Always-on Tracing rates** during
beta, and **all plans get 30-day retention** during beta. To debug from the terminal or from a coding
agent, use the `vercel agent-runs` CLI (needs `npm i -g vercel@latest`):

```bash
vercel agent-runs projects              # projects with runs
vercel agent-runs list                  # recent runs for a project
vercel agent-runs inspect <runId>       # metadata, lifecycle, usage, subagents
vercel agent-runs trace <runId>         # turns, messages, reasoning, tokens (markdown when piped)
```

Add `--json` for programmatic output. The same four operations exist as Vercel MCP tools
(`list_agent_run_projects`, `list_agent_runs`, `get_agent_run`, `get_agent_run_trace`) via
`npx add-mcp https://mcp.vercel.com` — so an autonomous loop can debug a failed run without a
human. ([VERIFY] against current Vercel CLI/MCP.)

### Agent Runs: the destination is on by default, the **content is not** — and the trigger is `audience`

**Corrected 2026-10-04, after reading the compiled source rather than the prose.** The first version of
this section said a freshly deployed agent traces every conversation *in full*. That is wrong, and it
was wrong in the direction that matters — a compliance note that cries wolf is worse than no note.
Here is what each half actually does, verified in `dist` at 0.62.0 and 0.71.0 (identical):

**True: the destination is seeded for you.** `seedInstrumentationProviders()` sets the `agent-runs`
slot whenever `VERCEL_ENV` is `preview` or `production` — so on Vercel the export exists without any
file, and only there (never locally). **eve configures 100% trace sampling whenever it creates the Vercel project** — on `eve link`, on `eve deploy`, and during
integration setup (0.75.1 widened this from `eve deploy` alone, which is what this paragraph used to
say), and it sets 100% for **all environments**. **Existing projects keep their own sampling
settings**, and **`eve deploy --no-trace-sampling` skips the configuration** — the opt-out to reach
for when a client's project must not be sampled at 100% by a deploy command. A file at
`agent/instrumentation/agent-runs.ts` takes over the destination slot; `disableInstrumentation()`
deletes it.

**False: that it carries conversation content.** Content capture is decided *upstream* of any
destination, by the process-wide `tracePolicy`, whose default is literally:

```ts
recordInputs:  audience === "public" || environment === "development",
recordOutputs: audience === "public" || environment === "development",
```

and the eve channel classifies **anonymous → `unknown`, `user`/`service`/`runtime` → `private`,
anything else → `unknown`**. `public` is never inferred: eve's own words are *"trace consumers record
metadata but omit content by default in preview and production. Set an explicit `audience: "public"`
only for intentionally public traffic."* So the out-of-the-box export is **metadata** — spans,
timings, token usage, failures — which is the content-free position worth having, already applied.
The policy is a **ceiling**: a destination can only narrow it, never widen it.

**So the thing to check is one line in the channel, not the instrumentation directory.** The moment a
project declares `audience: "public"`, it has also decided to send prompts, instructions, documents,
tool arguments, responses, reasoning and tool results to Vercel — because that is what then lands on
the span and nothing downstream is filtering it. Two corollaries: `environment === "development"`
captures content too, which is about the local `eve dev` spool rather than Vercel; and on a
**remote-agent** hop the receiver evaluates its policy against the *immutable origin audience* and
intersects it with the parent's ceiling, so a hop can only narrow capture.

**When you do want to write the file**, these are the two reasons left — not self-protection, which
the default already gives you:

```ts
// agent/instrumentation/agent-runs.ts

// ① the channel is `audience: "public"` and you still don't want content in Agent Runs
import { agentRuns } from "eve/instrumentation/otel";
export default agentRuns({
  exportPolicy: { span: () => ({ redact: true, inputs: true, outputs: true }) },
});

// ② narrow the metadata itself — an id you would rather not ship
export default agentRuns({
  exportPolicy: { attribute: ({ key }) => (key === "customer.id" ? { emit: false } : { emit: true }) },
});

// ③ or off entirely
import { disableInstrumentation } from "eve/instrumentation/otel";
export default disableInstrumentation();
```

Two behaviours of the callbacks, before relying on them. `span` returning `{ redact: true }`
**implies emission and requires at least one direction** (`inputs`, `outputs` or both) — `{ redact:
true }` alone is not valid. And **a `span` callback that throws drops the span**, which is the right
failure mode: a bug in your policy costs observability, not confidentiality. `attribute` answers
`{ emit: true }`, `{ emit: false }` or `{ replace: true, value }`. `exportPolicy` takes one object or
an **array applied in order**, and narrows *only* Agent Runs — spans to another destination are
untouched.

⚠️ **The API differs by eve version, so read the installed one before writing this file.** Verified
by `npm pack` across the range on 2026-10-04: the `agent-runs` slot and `eve/instrumentation/otel`
appear at **0.34.0** (0.29.x and earlier have neither — those projects export nothing at all);
**0.34–0.49** take `agentRuns({ recordInputs, recordOutputs })`, both defaulting to `false`;
**0.50–0.59** add `exportPolicy` with `redactSpanInputs()` / `redactSpanOutputs()` /
`composeSpanExportPolicies()` and a boolean-predicate `span`; **0.60+** is the shape above, and the
0.50-era helpers were removed and now throw. 0.62 also replaced the process-wide `capture` with
`tracePolicy` and *throws* if a provider still has `capture`.

### Reaching a cloud eve does not run on — through a tool, never through config

The question that comes up as "should we use Scaleway / Hetzner / AWS instead of Vercel here?" is
almost always the wrong one. Configuration **swaps a component out** and you pay in whatever that
component was giving you; a **tool adds a capability** and costs nothing you already had.

So the rule: **eve reaches another cloud through a tool.** The agent keeps its Gateway, its Sandbox,
its observability and its one bill, and gains something it could not do at all — most often a GPU
running *your* model (SAM 3, OCR, a fine-tuned classifier), which no Gateway configuration produces,
or a batch job that outlives a turn.

The two configuration-level exceptions, both real and both narrow:

- **`model` accepts `defineDynamic({ events })`**, so a second provider can be an *addition*: the
  default stays a Gateway id and specific turns route to an OpenAI-compatible endpoint. Write it this
  way rather than as a flat `model:` — the difference is whether the rest of the agent keeps the
  Gateway. Note that a dynamic or direct-provider model makes the config a runtime entry rather than
  compile-only.
- **The Sandbox is not one of them.** The providers are
  `eve/sandbox/{vercel,docker,just-bash}` (0.54.3; classes with `.environment()` since
  0.64; microsandbox removed in 0.83.0) — another cloud can host the Docker provider, but that is a self-hosting project, not a setting.

The worked example — a runtime diagram of who calls whom, where the question arises in the flow,
and a twelve-line tool that gives an agent a GPU without touching its model, sandbox or bill:
`module-add/references/provider-scaleway.md`.

### eve's CLI phones home

`docs/reference/telemetry.md` (shipped, read at 0.54.3, re-read at 1.32.0 on 2026-12-31): the **CLI**
sends usage data to Vercel by default — eve version, OS, CPU architecture, whether stdin is a terminal,
the command you ran and its outcome, the setup and onboarding steps with their timing and, when one
fails, a category for the failed step, whether `eve dev` connected to a local or remote agent and ran
with its UI or headless, and identifiers for session, installation and project. The project identifier
is **derived from the Git remote** when one exists, otherwise from `REPOSITORY_URL` or the working
directory, and transformed before it is sent: stable across runs, without the project's name or path.
In CI and Docker the identifiers are new at every run.

It states what it does *not* collect: command arguments, prompts, agent files, URLs, request
headers, error messages, environment variables, file paths, file contents.

Two things to do with this rather than nod at it:

- **Inspect before you trust it.** `EVE_TELEMETRY_DEBUG=1 eve info` prints the batch to stderr
  instead of sending it. That is a claim you can check in ten seconds, and checking is the point.
- **On a client project, turn it off and say you did.** `eve telemetry disable` for the machine
  (`eve telemetry status` shows the setting), or `EVE_TELEMETRY_DISABLED=1 eve dev` for one command
  without changing the saved setting. eve shows its notice once, and only on an interactive terminal:
  when an agent runs the commands, nobody may have read it, so the scaffold says it. It is
  defensible and well-scoped, and it is still a transfer to a third party: of the developers' data, not
  of the product's users, so it is said to the client and is no row of the product's register.

### The span contract has a version, and it is 4

`agent.trace.schema.version` went **3 → 4** in this range, and the bump **removed two spans**:
`agent.session` and `agent.channel.delivery`. The changelog's own instruction is to move dashboards
to the per-activation `invoke_agent` span instead.

Read the current set from the build, not from a dashboard someone wrote last quarter. ⚠️ **The file
that held it is gone**: `dist/src/tracing/agent-span-contract.js` (verified at **0.54.3**) does not
exist at **0.80.1**, because 0.79.0 moved eve's spans onto a shared tracing library, published in
0.80.1 as **`@vercel/agent-runs`** (`createAgentRun` / `AgentRun`, framework-neutral, bundled under
`dist/src/compiled/@vercel/agent-runs/` — no new runtime dependency). The constant is now inline:
`grep -r '"agent.trace.schema.version"' node_modules/eve/dist` reads **4** at 0.80.1, and the span
names below still occur in `dist`. The changelog says schema 4 is unchanged across the move, and the
build agrees:

```js
AGENT_TRACE_SCHEMA_VERSION = 4
AGENT_SPAN_NAMES = {
  action:         "agent.action",
  approval:       "agent.approval",
  channelRequest: "agent.channel.request",
  step:           "agent.step",
}
```

**Why this matters beyond eve.** An observability integration is a contract with a version, and a
minor bump can retire a span name your alerts are built on — silently, because a query against a
span that no longer exists returns *no rows*, which looks exactly like *nothing went wrong*. If a
project has dashboards or alerts on eve spans, pin the schema version next to them and re-read this
constant on every upgrade. Same failure shape as `compliance-audit`'s traceability requirement
(§5 of `eve-patterns.md`): the audit trail that quietly stopped recording is worse than none, because
it is trusted.

### Tracing now decides transcript retention too (eve 0.80.0)

The session's resolved trace capture decision **also selects Workflow run-data retention**: when the
policy allows both inputs and outputs, the World's default period; when it drops the trace or
excludes either direction, eve requests deletion of durable payloads and streams **when the run
ends** (`experimental_retention: 0`). With the default `tracePolicy` that means **private and
unknown-audience sessions outside development lose their stored transcript at the end**, even with
no destination installed, and a later history read returns **`410 session_expired`** (the TypeScript
client fails on the first response instead of retrying, 0.79.1). Override on the agent:

```ts
export default defineAgent({
  model: "…",
  experimental: { workflow: { retention: "default" } },   // keep; or 0 to always delete
});
```

Three consequences. **A feature that reads old sessions** (`stream({ follow: false })`, a
"conversation history" screen, `transcriptReducer()` over a predecessor) breaks under the default —
persist what you need from inside a tool, which is what the `.d.ts` comment says. **Destination
`exportPolicy` filters do not change it**, and deletion does not delete exported traces. And it is
a *request*: a World that does not recognise the value keeps the data. The compliance reading is in
`compliance-audit` R4.

### What each trace records — `tracePolicy` (0.46.0, extended 0.47.4)

⚠️ **This was undocumented for four minors, and now it is not.** `tracePolicy` appeared **zero
times** in `docs/guides/instrumentation.md` at 0.47.6, so this section was written from the shipped
`.d.ts` (`eve/instrumentation`, `TraceCapturePolicy` in `dist/src/shared/trace-policy.d.ts`). At
**0.54.3** the page has been replaced by `docs/guides/instrumentation-providers.md` (on eve 1.9.0: `docs/observability/instrumentation.mdx`; `guides/instrumentation/` at 1.4.0), which mentions
`tracePolicy` six times and adds sections this file should be read against: *Add a provider*,
*Control inputs and outputs*, *Redact fields in a custom provider*, *Add an OpenTelemetry
destination*, *Redact managed OpenTelemetry destinations*, *Built-in slots*, *Lifecycle events*.
Read both — and note the general lesson, which is the reason the note stays: a surface that is
"types-only" is a **snapshot**, not a property. Re-check on every pass instead of trusting the
sentence that said so.

A policy is a **function of the trace's context**, not a flag:

```ts
type TraceCaptureContext = { agentName: string; audience: ChannelAudience; channelType?: string };
type TracePolicyDecision =
  | { emit: false }
  | { emit: true; recordInputs: boolean; recordOutputs: boolean };
type TraceCapturePolicy = (trace: TraceCaptureContext) => TracePolicyDecision | boolean;
```

Two decisions that used to be one. **`emit`** admits the span at all; **`recordInputs` /
`recordOutputs`** decide, *directionally*, whether its content is attached. Returning a bare
`boolean` is the shorthand: the decision is then resolved against the channel's audience.

`audience` is the point of the whole thing. Built-in messaging channels classify every request as
**`public`**, **`private`** or **`unknown`** — a Slack public channel and a workspace-visible Chat SDK
thread are public; DMs and private conversations are private; a surface without enough evidence stays
`unknown`. **A provider that declares neither `capture` nor `tracePolicy` records content only for
`public` conversations** (0.46.0), which is the safe default you get for free and should not undo
casually: turning content capture on for `private` means a DM's text lands in your tracing backend.

`capture: "content" | "metadata"` is **deprecated** and still works — `legacyCaptureTracePolicy()`
maps it onto an equivalent policy. Two behaviours are easy to get wrong: a provider declaring
`capture: "content"` receives full content **regardless** of audience or `tracePolicy` (0.47.3), and a
`tracePolicy` that drops eve's trace **no longer disables AI SDK telemetry** — metadata-only model
spans (model, tokens, timing, no message content) still reach the ambient Workflow trace, only
`agent.session` is suppressed.

Also on the destination side: `otelIntegration()` exposes **`metricReaders`** (0.47.4) so a
destination can declare OTLP metric readers next to its span processors; readers from every
destination are collected in declaration order.

⚠️ **Reversed as of eve 0.62.0 — re-read before touching instrumentation.** The above (`capture`,
`legacyCaptureTracePolicy()`, provider `recordInputs`/`recordOutputs`, a flag-gated
`agent/instrumentation/` directory) described `eve < 0.60.0`. As shipped in eve@0.63.0:
- **The flag is gone and the direction is reversed.** `experimental.instrumentationProviders` no longer
  exists; instrumentation discovery is always on. The path-named **`agent/instrumentation/` directory is
  now the only supported API**, and a remaining root `agent/instrumentation.ts` **fails the build**
  (`docs/observability/instrumentation-migration.md`, a page eve 1.4.0 no longer ships).
- **Two separate `tracePolicy`-shaped things, don't conflate them.** A lifecycle file's own
  `defineInstrumentation({ tracePolicy })` still returns `{ emit, recordInputs, recordOutputs }` (or a
  bare boolean) and decides whether *that file* sees content — this part is unchanged. A **destination**'s
  `otelIntegration({ exportPolicy })` was overhauled in 0.60.0: `redactSpanInputs()`, `redactSpanOutputs()`,
  destination-level `recordInputs`/`recordOutputs`/`content`, and `composeSpanExportPolicies()` are
  **removed** (passing them now throws), replaced by `exportPolicy: { span: (span) => ({ emit, redact,
  inputs, outputs }) }` — an array of policies composes the way `composeSpanExportPolicies` used to.
  `otel({ functionId, tracePolicy, traceChannelRequests })` is the process-wide equivalent for the
  lifecycle side. `[VERIFY]` the exact mapping against `node_modules/eve/docs/observability/otel.mdx` (eve 1.9.0; under `guides/instrumentation/` at 1.4.0;
  the migration page is gone) before writing a destination file — this skill has not re-verified every
  field, only that the old shapes throw.

## Workspace seeding

Only two sources reach the sandbox `/workspace`: `agent/skills/` → `/workspace/skills/…`,
and `agent/sandbox/workspace/**` → `/workspace/…` at bootstrap. **`agent/lib/` is
import-only and never reaches the workspace** — don't assume helper code there is available
to shell tools at runtime. Don't seed skills via `sandbox/workspace/skills/`; use `agent/skills/`.

## Responsible use (default to safe)

eve's defaults are permissive: tools can execute without approval and sandbox egress is not
deny-all. For any action that is irreversible, regulated (financial/health/employment/
housing/legal), safety-impacting, or has external side effects, default to an approval gate
or other protective control. **Do not rely on model behavior alone** to prevent sensitive
actions.
