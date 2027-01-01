# eve-capabilities — adding one capability at a time

Add exactly ONE capability per invocation, idempotently. Read the matching section of
`node_modules/eve/docs/` (live: <https://eve.dev/docs>) first, and see
`eve-conventions.md` for the import map, identity-by-path, durability/idempotency, and
security rules that apply to all of these.

## Install from the registry FIRST — `eve add` / `eve registry`

Before hand-authoring any capability below, check whether the ecosystem already ships it — the
same ecosystem-first rule as everywhere in dev-flow, now with a **first-class CLI** (source: eve.dev/docs/install-integrations). An **integration** is the umbrella term: it writes files
straight into your project and can add *anything an agent uses* — a single tool, a channel, a
connection, or a whole extension (an extension is one *kind* of integration).

```bash
# Discover (official eve catalog + any configured third-party sources)
eve registry list                       # all available integrations
eve registry search browser             # find a capability
eve registry view extension/agent-browser   # inspect before installing

# Install (kind/name, or a direct registry URL)
eve add extension/agent-browser
eve add channel/slack
eve add connection/linear
eve add instrumentation/braintrust
eve add https://registry.acme.com/r/analytics.json
#   flags: --skip-install (defer dep install)   --overwrite (replace existing files)

# Third-party registries (shadcn registry format; stored in package.json#registries)
eve registry add @acme=https://registry.acme.com/r/{name}.json
```

Where files land: **extensions** → a mount under `agent/extensions/`; **connections** →
`agent/connections/` (+ installs `@vercel/connect` when required); **instrumentation** →
one file per slot under `agent/instrumentation/` (eve ≥ 0.62.0 — a flat `agent/instrumentation.ts`
is no longer discovered and fails the build; see `eve-conventions.md` §Observability). After any
install: **review the generated files and add required config
(env vars, Connect provisioning) before running the agent.** The full catalog is the
integrations directory (<https://eve.dev/integrations>). Only fall through to hand-authoring the
sections below when nothing in the registry fits (or you must own/modify the source — then see
`eve-registry-porting`). Syntax verified against `eve@0.47.6`'s `docs/reference/cli.md`.

## Tool — `agent/tools/<name>.ts`

The most common operation, and the most loop-friendly. The filename slug becomes the tool
name and eve auto-registers it (`agent/tools/get_weather.ts` → `get_weather`).

```ts
import { defineTool } from "eve/tools";
import { z } from "zod";

export default defineTool({
  description: "Get the current weather for a city.",
  inputSchema: z.object({ city: z.string().min(1) }),   // z.object({}) for no input
  async execute({ city }, ctx) {
    return { city, condition: "Sunny", temperatureF: 72 };
  },
});
```

* `inputSchema` is required (Zod / any Standard Schema / a plain JSON Schema object).
* **Return plain JSON.** The runtime rejects non-JSON-serializable tool outputs at call
  time ("returned a non-JSON-serializable result") — returning raw ORM rows (Drizzle rows
  carry `Date` objects) fails on real runs while passing typecheck and mock evals. Project
  to plain objects (dates → ISO strings) in a shared `lib/` helper so every copy of the
  tool gets the fix.
* `ctx` gives `ctx.session` (id, turn, `auth.current`/`auth.initiator`, `parent`) and
  `ctx.getSandbox()`. **`ctx.getSkill(id)` was removed**, with the `SkillHandle` and `SkillFile`
  types from `eve/skills` (0.71.0): the model still reads a skill's supporting files, a tool no
  longer opens one by hand.
* `execute` runs in the **trusted app runtime** — read secrets from `process.env` here; the
  model only sees the returned value.
* **Idempotency:** an interrupted step re-runs. Any non-idempotent side effect must be made
  idempotent or gated with `approval: always()` / `once()` from `eve/tools/approval` — or a
  **custom policy** `({ session, toolName, toolInput, … }) => "user-approval" |
  "not-applicable" | "approved" | "denied"` when the decision depends on input or caller
  (threshold amounts, cross-tenant guards). See eve-conventions.md for the full shape.
* Optional: `outputSchema` (return typing / task mode), `toModelOutput(output)` to project
  what the model sees vs what channels receive.
* Override a built-in tool by re-importing it from **its own** subpath — `eve/tools/write_file`, `eve/tools/bash`, … (`eve/tools/defaults` was removed in 0.45.0); disable via `disableTool()`.

### Prebuilt toolsets (don't hand-write what a preset already gives)

Before hand-writing many tools for a well-known service, check for a **prebuilt toolset** — a
single file in `agent/tools/` that exposes a whole family of tools. The first is **GitHub
Tools**: `createGithubTools` from `@github-tools/sdk/eve` ([VERIFY] against the installed
package). One file covers pull requests, code review, issues, commits, and repo management:

```ts
// agent/tools/github.ts
import { createGithubTools } from "@github-tools/sdk/eve";
export default createGithubTools({ preset: "maintainer" });
```

Five presets scope the surface — `code-review`, `issue-triage`, `repo-explorer`, `ci-ops`,
`maintainer` — usable alone or merged. **Safe by default**: write tools (`mergePullRequest`)
require approval; read tools (`listPullRequestFiles`, `getCommit`) trim what the model sees.
Prefer a toolset + preset over reinventing per-tool files for that service.

More prebuilt capabilities ship as **extensions** in the eve integrations directory (<https://eve.dev/integrations>) — GitHub Tools, **agent-browser**, **Browserbase**, **Browser Use**, **KERNEL**, **Jetty**. Install one per the **Extension** section below instead of hand-writing its tools.

## Skill — `agent/skills/<name>.md`

An on-demand procedure the framework-owned `eve__skill` tool (`load_skill` until 0.76.0) pulls into the active turn when
the request matches the skill's description (or the user names it). Three shapes: flat
`agent/skills/<name>.md`, packaged `agent/skills/<name>/SKILL.md` (with sibling `references/`,
`assets/`, `scripts/`), or TypeScript via `defineSkill` from `eve/skills`. Write the
description as a **task trigger, not a label**. Skills are per-agent scoped — a subagent's
skills are invisible to the root. **Name rules since 0.76.0**: ASCII letters, digits, `_` and `-`, starting
alphanumeric, at most 64 characters — the compiler rejects anything else, and a dynamic resolver
returning one is skipped. `deferred: true` in the frontmatter (or on `defineSkill`) drops the skill
from the system prompt; the model finds it with `eve__search`. Worth it past a dozen skills.

## Channel — `eve add channel/<kind>`

A new entrypoint. Not every channel is a registry item — verified against `node_modules/eve@0.47.6/docs/channels/`:

| Channel | How you add it |
|---|---|
| `web` · `slack` · `discord` · `github` · `photon-imessage` · **`linq`** | **`eve add channel/<kind>`** |
| **Linq** (iMessage **and SMS**, new in 0.41.0) | **`eve add channel/linq`** — two setup paths: Vercel Connect (eve provisions or links a Linq account and line, then you pick which of the account's phone numbers the agent answers on) or portable credentials (`LINQ_API_KEY` + `LINQ_WEBHOOK_SECRET` in `.env.local`). **Photon is still the iMessage-only option**; Linq is the one that also carries SMS |
| **Linear** | **`eve add linear`** — a bundle whose checklist offers the Linear *channel* **and** the Linear MCP connection (both selected by default). For the channel alone the item is **`eve add channel/linear-agent`** — ⚠️ **not `channel/linear`, which does not exist** |
| `teams` · `telegram` · `twilio` | **authored by hand** — they ship a subpath (`eve/channels/<kind>`) and a docs page, but no registry item. Write the file; there is no `eve add` for them |
| **`mcp`** | **authored by hand** — `mcpChannel()` from `eve/channels/mcp`. Publishes the agent **as an MCP server**, so a client like Claude Code can delegate durable work to it through four tools: `agent_start`, `agent_get`, `agent_update`, `agent_cancel`. ⚠️ **Auth is required explicitly, even in development** — there is no unauthenticated fallback here as there is on the `eve` channel. Do not confuse it with an MCP **connection** (`agent/connections/`), which is the opposite direction: your agent *calling* someone else's MCP server. |
| `chat-sdk` · custom | `chatSdkChannel()` / `defineChannel()` — see below |
| **a machine caller** (alerting, CI, a webhook) | **authored by hand**, and kept *separate from the human channels* — see below |

**A webhook channel is its own thing — don't bolt machine traffic onto a human one.** Vercel's [SRE agent guide](https://vercel.com/kb/guide/eve-incident-sre-agent) authors `agent/channels/webhook.ts` beside its Slack channel, exposing `POST /v1/investigate` for incident tooling. Three differences make it a separate channel rather than a route on the existing one:

- **The auth is a secret, not a person.** It verifies `x-sre-webhook-secret`, or `Authorization: Bearer` — the header wins when both are present. There is no principal to stamp trust onto the way a Slack `author_association` gives you one.
- **The caller wants an ack, not a turn.** The session starts under **`waitUntil`**, so the HTTP request returns immediately instead of holding the connection open for the length of an investigation.
- **Nobody is reading the reply.** Which is exactly the unattended case `eve-patterns.md` §8b covers: approvals must be *denied* rather than parked, because a card nobody can answer parks the session forever.

**`twilio` puts the agent on a phone number**: inbound SMS as a webhook, inbound *calls* answered with TwiML `<Gather input="speech">` so the transcript feeds the same session — a caller and a texter are identical downstream. Every request is checked against `X-Twilio-Signature`.

Or use the `/add` browser in the dev TUI. ⚠️ **`eve channels add` was removed in eve 0.29.0**; only `eve channels list` (user-authored channels) survives — still the only `eve channels` subcommand at 0.45.0. Re-checked at 0.45.0 against the shipped `docs/channels/` (which channel pages name an `eve add`), and it now holds — but `[VERIFY]` it against `eve registry list` on upgrade anyway: **this table was wrong for months in three ways at once**, and it gained a whole channel (Linq) in the ten days between the last two passes.
The file stem is the channel id and the channel is the module's **default export**
(`defineChannel` from `eve/channels` for custom ones). The default HTTP channel
(`agent/channels/eve.ts`) already exists from scaffold — only add a channel for another
surface. Platform channels read secrets from env vars (`DISCORD_*`, `LINEAR_*`, `MICROSOFT_*`,
`TELEGRAM_*`, `TWILIO_*`); **Slack and GitHub go through Vercel Connect** (no `SLACK_*` env
vars — credentials via `connectSlackCredentials`/`connectGitHubCredentials` from
`@vercel/connect/eve`). Most need a one-time out-of-band registration (Discord command PUT,
Telegram `setWebhook`, GitHub App events, Linear OAuth `actor=app`). For messaging surfaces not in that list — WhatsApp, email, or a unified adapter — use the **Vercel Chat SDK** channel (`/docs/channels/chat-sdk`); for a bespoke HTTP/WebSocket surface (CORS, file uploads), author a **custom channel** with `defineChannel` (`/docs/channels/custom`). Both confirmed at 0.45.0. The **eve integrations directory** (<https://eve.dev/integrations>) is the full channel catalog — Google Chat, WhatsApp, X, Messenger, Resend/email, and provider-official adapters beyond the CLI kinds.

**Per-surface deep dives live in `references/eve-channels.md`** — Telegram (webhook registration,
group dispatch rules, the `onMessage` gate, the two send paths), Discord (3-second ACK, command
propagation), Teams (the `onInputResponse` authorization bypass), WhatsApp via Chat SDK, and when
an adapter's threading model does *not* fit your domain. Slack, Chat SDK/Resend, Linear and custom
channels stay here.

#### Linear concretely — **Agent Sessions**, not comments

Linear gives agents a **native surface**: an *Agent Session* is a dedicated workspace where a user
delegates work, instead of a comment thread you have to parse. Credentials go through Vercel Connect:

```ts
import { connectLinearCredentials } from "@vercel/connect/eve";
import { linearChannel } from "eve/channels/linear";

export default linearChannel({
  credentials: connectLinearCredentials("linear/my-agent"),
});
```

(Self-managed OAuth is the alternative: `{ accessToken: LINEAR_AGENT_ACCESS_TOKEN, webhookSecret: LINEAR_WEBHOOK_SECRET }`.)

**`onAgentSession(ctx, event)`** fires on Linear's `AgentSessionEvent` webhooks (`created` / `prompted`).
Its **return value is the admission decision** — this is the hook's whole point:

```ts
onAgentSession: (_ctx, event) => {
  if (event.agentSession.issue?.identifier?.startsWith("OPS-") !== true) return null;
  return {
    auth: defaultLinearAuth(event),
    context: ["Only make reversible changes unless the issue says otherwise."],
  };
}
```

| Return | Effect |
|---|---|
| `{ auth: defaultLinearAuth(event) }` | dispatch the agent for this session |
| `+ context: string[]` | same, with extra per-session instructions |
| **`null`** | **acknowledge the webhook without activating the agent** |

That `null` is the scoping tool: filter by `event.agentSession.issue?.identifier` and the agent simply
does not run outside its remit — cheaper and safer than letting it start and then refuse. Note the
contrast with canonical `onMessage` hooks, which **since 0.31.0 can no longer drop an authorized
delivery by returning `null`** (§Session API): here `null` still means "don't run".

The channel posts **five native activity types** — `thought` (ephemeral reasoning), `action` (tool call),
**`elicitation` (human-in-the-loop input requests)**, `response` (the durable final output), and `error`.
So HITL on Linear renders as a first-class Linear activity, not as chat text you format yourself.

Webhook security is HMAC over the `Linear-Signature` header plus a **timestamp check, 60 s by default**
as Linear recommends. Retries can arrive later than that — widen it with **`maxSkewMs`** rather than
disabling verification (eve 0.31.3 added this knob precisely for retry deliveries).

Slack concretely (re-verified against `eve@0.47.6`'s `docs/channels/slack.mdx` — the Connect flow has changed before):

```ts
// agent/channels/slack.ts   (scaffolded by `eve add channel/slack`)
import { connectSlackCredentials } from "@vercel/connect/eve";
import { slackChannel } from "eve/channels/slack";
export default slackChannel({ credentials: connectSlackCredentials("slack/<agent-name>") });
```

`connectSlackCredentials` returns `{ botToken, webhookVerifier }` — token rotation, multi-workspace
tenancy and request verification stay inside Connect instead of your code. A **function-form**
`botToken` receives `{ teamId }` (the app-installation workspace, since 0.44.4), which is how a
self-managed multi-workspace app picks an installation — and ⚠️ **that id can differ from the actor's
or the content's workspace on Slack Connect events**, so don't reuse it as a tenant key without
deciding which of the three you actually mean.

```bash
vercel connect create slack --triggers                                  # provision + enable Event Subscriptions
vercel connect attach <uid> --triggers --trigger-path /eve/v1/slack --yes   # point triggers at eve's route
```

Gotchas: `--triggers` is needed on BOTH create (connector) and attach (destination) — a bot
that appears in Slack but never replies is almost always missing one of the two; the trigger
path must be `/eve/v1/slack`, not Connect's default `/slack`; re-running `create` installs a
duplicate Slack app. Slack delivers over the public internet, so it cannot be tested on
localhost — deploy first, then smoke-test with `eve dev <url>`.

**Slack event hooks + session controls** (verified against `eve@0.47.6`'s `slackChannel.d.ts` + `docs/channels/slack.mdx`) — configured on the
`slackChannel({ … })` options in `agent/channels/slack.ts`:
- **`onMessage(ctx)`** — intercept an incoming message before it starts/continues a turn. Helpers on `ctx`: `ctx.isBotMentioned()` (explicit @-mention — the only **sync** one), `await ctx.isSubscribed()` (the thread already owns an active eve session), `await ctx.isDMOrPrivateChannel()` (DM, group DM **or** private channel — added in 0.39.1, and it **fails closed**: an unknown conversation type returns `true`, so treat it as "assume private" rather than "assume public"), `ctx.thread.listParticipants()` (unique human Slack user ids, first-appearance order). Use it to gate *when* the agent replies (e.g. only on mention, or always inside a subscribed thread).
- **`onAppMention(ctx)`** / **`onDirectMessage(ctx)`** — the mention- and DM-specific hooks. Don't hand-roll that gating inside `onMessage`: eve already routes it. (`onInteraction(ctx)` handles interactive components.) All the message hooks receive the same `ctx` helpers and the session controls below.
- **`onSlashCommand(command, ctx)`** *(0.47.4)* — commands configured under **Slash Commands** in the
  Slack app. Receives the command name, the argument text, the invoking user, channel, workspace,
  trigger id and response URL, plus workspace-scoped Slack API access. eve acknowledges with an empty
  `200 OK` **immediately** and keeps the handler alive in the background — so the ack is not your
  reply; send that yourself.
- **`onShortcut(shortcut, ctx)`** *(0.47.4)* — message and global shortcuts from **Interactivity &
  Shortcuts**. Receives the callback id, user, workspace and trigger id; *message* shortcuts also carry
  the selected message and channel. Global shortcuts have no channel, which is why the context gives
  **workspace-scoped** API access. Acknowledged immediately, handler kept alive, same as above.
- **`onEvent(ctx)`** — the **raw fallback after the message hooks**: Slack **Events API** callbacks that aren't messages (`reaction_added`, `team_join`, `channel_created`, …). It can still **fan one event out to multiple targets** (e.g. greet every new member), but ⚠️ **`ctx.receive` was removed in 0.31.0**: for generic events the target is now passed **in each operation's options** — `ctx.send(message, { target, auth })`. `resolveActiveSession` is gone too; use `ctx.resolveSession(address)`. ⚠️ **`onEvent` only covers JSON `event_callback` deliveries** — URL verification, slash commands and interactive payloads never reach it (0.47.6 docs are explicit). Slash commands go to `onSlashCommand`, shortcuts to `onShortcut`; and every event you want must be listed in the Slack app's Event Subscriptions with its OAuth scope, or the callback simply never arrives.
- **Session controls** (thread-bound, callable from the hooks) — ⚠️ **the two take different options**: **`ctx.cancel({ turnId? })`** stops the current turn but **keeps the session** (for mid-turn corrections; new input queues onto the same session) — from `onEvent` it needs the thread explicitly: `ctx.cancel({ channelId, threadTs, turnId? })`. **`ctx.reset({ reason? })`** **terminally retires** the session owning the thread — the next message starts a fresh session (new history, state, and sandbox). `reason` belongs to `reset` only. These are the messaging-channel surface of the runtime's turn-cancel / session-lifecycle model (see `eve-concepts.md` §Sessions/HITL).

A realtime **voice** surface (AI Gateway `gpt-realtime-2` / STT / TTS, built web-side via the
`module-add voice` stub) should treat the agent as the brain and voice as an I/O channel
(STT → agent → TTS) — never run the speech-to-speech model's own tool loop *and* eve's
durable loop in parallel; two control loops compete and fragment the logic.

### Chat SDK channel — messaging surfaces via adapters

For **messaging platforms** (Facebook Messenger, WhatsApp, email via Resend, Liveblocks, and
any surface with an adapter), use the **Chat SDK channel** instead of a bespoke `defineChannel`.
It's `chatSdkChannel()` from `eve/channels/chat-sdk`, in a channel file named after the surface
(e.g. `agent/channels/resend.ts`). One channel reaches many platforms through pluggable adapters:

Shape verified against Vercel Labs' [`kody-eve-template`](https://github.com/vercel-labs/kody-eve-template)
(`agent/channels/resend.ts`, MIT) — an earlier version of this reference guessed it and got four
things wrong, so copy this, don't improvise (`createResendAdapter` and its options checked 2026-12-29 against
`@resend/chat-sdk-adapter@0.6.1`, whose peers are `chat` and `@chat-adapter/shared` `^4.15.0`):

```ts
// agent/channels/resend.ts — email in and out
import { createRedisState } from "@chat-adapter/state-redis";
import { createResendAdapter } from "@resend/chat-sdk-adapter";
import type { Message, Thread } from "chat";
import { chatSdkChannel } from "eve/channels/chat-sdk";

export const { bot, channel, send } = chatSdkChannel({
  adapters: {                                   // an OBJECT keyed by name, not an array
    resend: createResendAdapter({
      fromAddress: requireEnv("RESEND_FROM_ADDRESS", "kody@yourdomain.com"),
      fromName: process.env.RESEND_FROM_NAME ?? "Kody",
    }),
  },
  state: createRedisState(),                    // durable thread state
  streaming: false,                             // email has no incremental rendering
  userName: "Kody Agent",
});

bot.onNewMention(async (thread: Thread, message: Message) => {
  await thread.subscribe();                     // opt this thread into follow-ups
  await send(message.text, { thread });
});

bot.onSubscribedMessage(async (thread: Thread, message: Message) => {
  await send(message.text, { thread });
});

export default channel;                          // the channel is the default export
```

The four things worth reading twice:

1. **`adapters` is an object keyed by name**, not an array — the key is how the adapter is addressed.
2. **Factories are `create*`**: `createResendAdapter`, `createRedisState`. There is no `handler:`
   callback — you **destructure `{ bot, channel, send }`** from the call and register hooks on `bot`,
   then `export default channel` separately.
3. **`bot.onNewMention` / `bot.onSubscribedMessage`** are the two hooks. The mention handler calls
   `thread.subscribe()` first — without it the agent answers once and never hears the reply.
4. **`streaming: false` for email.** There is nothing to render incrementally in an inbox; each reply is
   delivered as one message. Leaving streaming on is a silent-quality bug, not an error.

Set `fromAddress` from the **same env var the system prompt and any digest task use**, so channel
replies and agent-sent mail share one identity — otherwise the agent answers from two addresses.

It gives you out of the box: a **webhook route per adapter**, typing indicators + automatic
reply posting, **HITL input requests rendered as cards with buttons**, **thread persistence
across sessions**, and in-conversation error reporting. Adapter creds go in env vars; state has
pluggable backends (`@chat-adapter/state-redis` for durability, `state-memory` only for local
dev — memory state loses every thread on redeploy). Use this for reach across chat platforms;
keep the default HTTP channel (`agent/channels/eve.ts`) for the Next.js web app via
`withEve()`/`useEveAgent()`.

**Email is a first-class inbound surface, not just an outbox.** The template's whole loop is a
scheduled digest emailed out, a human replying in natural language ("create Linear issues for #1
and #2"), and the agent acting and confirming by email. If a product already has an email
relationship with its users, that is a channel — don't build a web UI to get a conversation you
already have.

## Session API — fixed, ID-addressed handles (0.31.0)

⚠️ **eve 0.31.0 was a breaking migration of this whole surface.** Continuation tokens are gone from the
client: a session is addressed by its **`sessionId`** and nothing else. Code written against 0.30.x will
not compile or will fail at runtime. The surface has now held across the 0.38.3, 0.45.0 and 0.47.6 passes, so
it is no longer the fast-moving part — but note the word *client*: a **channel** may still carry its
own `continuationToken` in `DynamicResolveContext.channel`, because that one is channel-owned.

**Inside a channel**, three entry points and one cross-channel handoff:

| Call | What it gives you |
|---|---|
| `from(address)` | operations bound to a **channel-local continuation address**; the first `send()` creates a session if the address is unowned |
| `resolveSession(address)` | a fixed `Session` handle pinned to whichever session **currently owns** that address (a snapshot, not a live pointer) |
| `attachSession(sessionId)` | an **I/O-free** handle pinned to one durable id — no lookup; the first operation reports whether the id is still active |
| `to(channel, target)` | hand work to **another authored channel**; chain `.send(message, options)` |

```ts
const source = from(threadId);
const session = await source.send("Hello", { auth });   // positional message, then options
await source.respond(inputResponses, { auth });          // HITL answers — a SEPARATE call
await source.cancel({ turnId });
await source.end({ reason: "Start over" }); // `reset()` → `end()` in the pre-1.0 cleanup

const s = attachSession(sessionId);
await s.getEventStream({ startIndex: 12 });
```

**Four traps in the migration:**

1. **`send` is positional.** `send(message, options)` — not one options bag. And `message` and
   `inputResponses` are **mutually exclusive**: a HITL reply goes through `respond()`, so you can no
   longer smuggle one inside a send. **Since 0.42.0 `respond()` also refuses a widened
   `InputResponse[]`** — it takes exact response literals, or a value *proved* by
   **`parseAnswers()` from `eve/client`** (eve 1.4.0, `docs/channels/custom.mdx` §respond — found 2026-11-24; an earlier version of this note named a `parseInputResponses()` that never existed, a reminder to read the shipped docs rather than infer a name). That bites exactly where a custom channel decodes a
   platform payload, because decoding is what widens the type; the strict parse is there so a
   channel-local extra key can't ride into the session inbox:

   ```ts
   import { parseAnswers } from "eve/client";
   await source.respond(parseAnswers(decoded), { auth });
   ```
2. **`receive()`, `ctx.receive` and `resolveActiveSession` are removed.** Handoff is
   `to(channel, target).send(...)`; for generic Slack events the target rides **in each operation's
   options**. Channel event identity is now `ctx.session.id`.
3. **`onMessage` can no longer veto by returning `null`.** A canonical eve `onMessage` hook cannot drop
   an otherwise authorized delivery — if you relied on that for authorization, it is now a hole. Move the
   check into auth.
4. **"Continuation" still exists, but only as a channel address.** A custom channel owns its own token
   format (`channel.continuation?.rekey(rawToken)`) — "the framework derives nothing for you". That is
   not the old client session cursor; don't reintroduce one.

Client-side the same shape applies: `client.sessions.create(input)` and
`client.sessions.attach(sessionId)` replace `client.session(...)`. See `eve-web-integration.md`.

## Connection — `agent/connections/<service>.ts`

Auth + access to an external service via **MCP** or **OpenAPI**. The filename is the
connection id; tools surface to the model as `<connection>__<tool>` and are discoverable via
the catalog tools `eve__search` / `eve__tool` (they replaced `connection_search` /
`connection_execute` in 0.76.0; a query like `linear__` searches one connection). `eve__search` never
asks the user to sign in — `eve__tool({ name: "linear" })` does. The model never sees the URL or
credentials. Since 0.79.0 a connection approval policy also receives the MCP server's
`toolAnnotations` (`readOnlyHint`, `destructiveHint`).

**Check the eve integrations directory first** — <https://eve.dev/integrations> lists **50+ prebuilt MCP/OpenAPI connections** (Stripe, Supabase, Notion, Linear, Sentry, PostHog, Vercel, PlanetScale, Datadog, Airtable, Cloudinary, Mixpanel, Zapier, …). Adopt the official/prebuilt one over hand-authoring a `defineMcpClientConnection` / `defineOpenAPIConnection` when it exists — same ecosystem-first rule as everywhere in dev-flow.

```ts
// MCP
import { defineMcpClientConnection } from "eve/connections";
export default defineMcpClientConnection({
  url: "https://mcp.linear.app/mcp",   // [VERIFY] Streamable HTTP endpoint; the /sse transport is deprecated
  description: "Linear workspace: issues, projects, comments.",
  auth: { getToken: async () => ({ token: process.env.LINEAR_API_TOKEN! }) },
  tools: { allow: ["list_issues", "create_issue"] },   // set exactly one of allow / block
});
```

`defineOpenAPIConnection` takes `spec` (HTTPS URL or inline OpenAPI 3.x), `description`,
`auth.getToken`, and `operations: { allow|block }` by `operationId`. Prefer `allow` when
write operations are involved. Keep a Linear *connection* (agent reads/updates issues at
runtime) distinct from the build loop's own Linear access.

**Dynamic connections — one connection set per caller (0.47.4).** When *which* services exist depends
on the authenticated user or tenant, the file exports `defineDynamic` instead of a single definition.
A handler on `session.started` or `turn.started` returns one definition, a **map** of them, or `null`:

```ts title="agent/connections/accounts.ts"
import { defineDynamic, defineMcpClientConnection } from "eve/connections";

export default defineDynamic({
  events: {
    "session.started": async (_event, ctx) => {
      const principal = ctx.session.auth.current;
      if (principal?.principalType !== "user") return null;      // fail closed
      const accounts = await listEnabledAccounts(principal);
      return Object.fromEntries(accounts.map((a) => [a.slug, defineMcpClientConnection({
        url: "https://mcp.cloud.example.com",
        description: `${a.label} (${a.accountId})`,
        instanceKey: a.accountId,                                // stable, non-secret
        auth: { principalType: "user", getToken: ({ principal }) => mintAccountToken(principal, a) },
      })]));
    },
  },
});
```

- **The resolver is deliberately starved of untrusted input.** It gets `ctx.session` and
  `ctx.channel.kind` — and *not* conversation messages, delivery payloads, tool inputs, model outputs,
  continuation tokens or free-form channel metadata. Select accounts from authenticated identity or
  your own data; there is no path by which the model can talk you into a connection.
- **`instanceKey` is mandatory for authenticated entries** and must be a stable, non-secret account or
  tenant id. It is what pins durable authorization to one resolved instance across a replay — get it
  wrong and a parked turn can resume against a different account's credentials.
- **Naming**: a single returned definition takes the *filename*; a map's keys are used **bare**, with
  no file-slug prefix (`accounts.ts` returning `{ production, staging }` yields exactly those two
  names). Keys are lowercase ASCII letters/digits/dashes, letter-initial, ≤64 chars. A dynamic
  connection **overrides** a same-named static one, and two effective resolvers may not emit the same
  name — namespace a key to break the tie.
- **A turn result replaces that file's session result for the turn, including when the turn handler
  returns `null`.** And a throwing or invalid handler **fails the lifecycle without rebuilding the
  registry**, so a static connection that the dynamic result shadowed cannot reappear as a fallback.
  That is fail-closed, and it is the behaviour to rely on rather than a rescue path.
- **Keep resolvers idempotent and side-effect-free**: eve re-runs the active session and turn handlers
  when a parked turn resumes or a durable step retries, precisely so live auth, header, approval and
  provided-argument callbacks are rebuilt instead of being serialized into workflow state.

Same shape as the other dynamic capabilities (model, subagents, tools, skills, instructions) — see
`/docs/guides/dynamic-capabilities`. ⚠️ Still no `fallback` since 0.33.0: every matching handler must
return something concrete or `null`.

## Schedule — `agent/schedules/<name>.ts` (root-only)

```ts
import { defineSchedule } from "eve/schedules";
export default defineSchedule({
  cron: "0 9 * * 1-5",                  // 5-field, minute granularity; UTC unless `timezone` is set
  timezone: "Europe/Rome",              // optional IANA zone (1.0.0) — Vercel and self-hosted Node only; other Nitro presets reject it
  markdown: "Post the morning standup summary.",   // OR a run() handler — exactly one
});
```

**Two changes from 0.74.0–0.75.0.** **Creation no longer accepts an initial state**: a schedule is
created *active* by default (or *completed* if a one-time schedule is already in the past), and you
change it afterwards with the existing enable and disable operations — so code that created a
schedule disabled must now create it and disable it. And **subscriptions default to Vercel Schedules
in production and process-local storage under `eve dev`**, so an explicit `provider` is no longer
required; pass one to override the backend, or `vercelScheduleProvider` from
`eve/schedules/vercel` to customise the Vercel endpoint (`eve/experimental/schedules/vercel` before
1.6.0, still exported). For the *dynamic*, tenant-created case there is a first-party primitive —
`defineDynamicSchedules`, **promoted from `eve/experimental/schedules` to `eve/schedules` in 1.6.0**
(the old path still resolves) — see `eve-patterns.md` §4, which weighs it against the hand-rolled
dispatcher.

`eve dev` does **not** fire schedules on cadence; trigger manually in dev via
`POST /eve/v1/dev/schedules/<name>`. Self-hosted needs the Nitro task runner under `eve start` — a
process manager or preset that only serves HTTP builds the schedules and never fires them.

**A static `defineSchedule` runs on Vercel *Schedules*, not Cron Jobs, since eve 1.0.0** (#6087;
re-read in 1.9.0's `docs/schedules.mdx`). ~~Until 0.91.0 every schedule became a legacy Cron Job
entry with Hobby's once-a-day limit~~ — this file said so through 1.0.1 and 1.4.0, because those
passes measured paths and identifiers, not behaviour. Now: each schedule is its own Vercel schedule
in `.vercel/output/config.json`, invoking a **private function with no public route** (no
`CRON_SECRET`), one invocation per schedule, **failed invocations not retried**. Named `eve.` + its
path with `/` → `.` (`agent/schedules/billing/sweep.ts` → `eve.billing.sweep`; `withEve` adds the
agent name), so **renaming the file creates a new schedule**. Run it by hand with
`vercel schedules invoke eve.billing.sweep`, history with `vercel schedules executions list <name>`.
Vercel Schedules is **beta**, with a jitter window; on Hobby at most every 15 minutes. A local
`vercel build` of a `withEve` project needs **Vercel CLI ≥ 65.14.0** — older releases fail the
build, and before 62.7.0 they drop the schedules **silently**. `module-add/references/module-deploy.md`
has the plan tables.

**The dynamic half: the gate we recorded is gone from eve, and was never eve's to lift.**
`defineDynamicSchedules` runs on Vercel Schedules with occurrences delivered through **Vercel
Queues**. At 0.91.0 its page opened with *"gated by an organization-level feature flag"* and the
default provider rejected preview deployments. **Preview and custom environments are allowed since
1.0.0** (#5946 — preview schedules are separate from production's, on the deployment's own OIDC
credentials), and the `production deployments only` error is absent from the 1.4.0 and 1.9.0 `dist`.
**The feature-flag sentence left the docs between 0.91.0 and 1.4.0 with no changelog entry** — and the
flag is Vercel's, on the platform, so an eve artefact can show only that eve stopped saying it.
`[VERIFY]` on the first real project by creating one schedule on a preview deployment; until then
treat it as available-but-unproven, and the recipe in `eve-patterns.md` §4 as the fallback that owes
nothing to the platform.

Handler-form gotchas (`run({ receive, waitUntil, appAuth })`), learned the hard way:

⚠️ **`receive()` was removed in eve 0.31.0** — see §Session API above. Schedules now hand off with
`to(channel, target).send(message, { auth })`.

* A markdown schedule runs as the bare app principal — in a multi-tenant agent whose tools
  require a tenant id, it can't call anything. Use the handler form: enumerate tenants in
  code, then `to(channel, target).send(message, { auth })` one session per tenant with the
  tenant id stamped onto `auth.attributes` (eve's "dynamic scheduling" pattern — full recipe, incl. the atomic-lease `ScheduleStore` and at-least-once idempotency, in `references/eve-patterns.md` §4).
* **Give the handoff channel at least one (inert) route.** The target is resolved by
  module reference, falling back to a route fingerprint — and a channel with `routes: []`
  has no fingerprint, so cross-bundle module duplication makes it unresolvable at runtime
  ("channel is not registered in this agent's channels/").

## Subagent — local dir or remote

* **Local:** `agent/subagents/<name>/agent.ts` exporting a description, mirroring the
  `agent/` layout (own `tools/`, `skills/`, `instructions.md`, `sandbox/`). It **cannot**
  have `channels/` or `schedules/` (root-only). The dir name becomes the delegation tool;
  it must not collide with a tool name. The child sees none of the parent's history/state.
* **Remote:** `agent/subagents/<name>.ts` with `defineRemoteAgent` from `eve` (`url`,
  `description`, `auth` from `eve/agents/auth`) to call a separately-deployed eve agent as
  if it were a local subagent.

**Subagent sessions are persistent, and that is now the default** (0.45.0 — `experimental.subagentPersistentSessions`
is gone, and `false` is no longer an opt-out). A finished child stays reachable for follow-up messages instead
of ending at its first answer, addressed by its **`taskId`** since 0.71, and eve publishes the listing to the
parent by itself. Two consequences for how you write the child: its instructions should survive
a second question about the same work, and the parent's prompt shouldn't re-explain context the child already
has — the point of persistence is that the second turn is cheaper than the first.

**When results reach the parent: one way, `task.result` at a step boundary (0.71).** `taskDeliveryPolicy`,
its `"auto"` and `"cohort"` modes and the delivery cohorts are **gone**, together with the `tasks` option of
`session.cancel()` — which now cancels the turn, the `execute` calls it waits on and every working task, and
still takes `turnId` and `signal`. The model no longer sees `[Task state]` or `[Agents]` notes, prose task
notifications or result turns; a `[Tasks]` note lists its working and idle tasks instead. The
`BACKGROUND_TASK_FAILED` and `BACKGROUND_TASK_CANCELLED` codes are removed: a failed task reports its error in
`task.settled` and in its `task.result` block.

Each **agent tool is now a `serve` tool**, so every delegation is a resumable task: the call returns a receipt
at once and the child's reply arrives later as a `task.result` message. The model continues a child by
**`taskId`** (`{ message, taskId: "researcher-7k2m9q" }`), not `agentId`, which is removed — update the
instructions, the prompts and the evals that named it. `agentRouter()` and the `workflow` tool run each call
as a task too. The old codes `AGENT_BUSY`, `AGENT_MISMATCH`, `AGENT_UNREACHABLE` and
`AGENT_INVOCATION_NOT_ADMITTED` have no replacement; a `taskId` naming no unfinished task of that tool fails
`UNKNOWN_TASK`, and the **33rd working task** fails `TOO_MANY_TASKS` (the limit is 32).

Prefer a **skill** when a subagent would be overkill (a skill is lighter).

**Building a whole team of them?** The mechanics above are one subagent; the *architecture* — a lead that routes depth-1 to non-overlapping specialists, boundaries drawn by job rather than artifact, shared state with exactly one writer, handoff artifacts passed **by id** so documents never enter the lead's context, and the subagent `description` written as a routing contract — is **`eve-patterns.md` §7**. Read it before adding the second subagent, not the fifth.

## Hook — `agent/hooks/<name>.ts` (lifecycle subscriber)

```ts
import { defineHook } from "eve/hooks";
export default defineHook({
  events: {
    async "session.started"(event, ctx) { /* audit / metrics / persist */ },
    async "message.completed"(event) { /* … */ },
  },
});
```

Events include `session.started`, `turn.completed`, `message.completed`, `action.result`,
and `*`. Handlers run after each event is durably recorded — use for audit logging, metrics,
persisting sessions to your own DB. Not a place for behavior the model should invoke (use a tool).
The **`subagent.*` events are removed (0.71)**: `task.started` replaces `subagent.called` (`taskId`,
`callId`, `turnId`, `name`, `kind`), `task.settled` replaces `subagent.completed` (adding `status` and
`output` or `error` unless cancelled), and `agent.started` replaces `subagent.started` (adding `sessionId`
and `streamPath`). A hook that filtered on completion now subscribes `task.settled` and returns early unless
`event.data.status === "completed"`. `ctx.session.id` is still the **parent** session, for typed and `*`
handlers alike and even between parent turns, so an audit sink files child activity under the session a
person can actually find. To follow a child's own events, `session.streamSubagent()` is now
`session.agent(started).stream()` and takes the `agent.started` event. The eval assertion kept its
behaviour and lost its name: it is **`t.calledAgent(name, { status })` since 0.84.0** (`calledSubagent`
is in nine files of the shipped `dist` at 0.80.1 and none at 0.91.0) and still reads task events.

**Observability sink (external), the way worldcup-eve does it** — `turn.completed` + `session.failed`
posting to an external store. Two rules learned the hard way:

* **`await` the request.** The workflow runtime **suspends once the handler resolves**, so a
  dangling (un-awaited) `fetch` never completes. Since the user's reply is already delivered by
  then, awaiting adds no visible latency.
* **Observability must never fail a turn.** No-op when the sink's env vars are unset, bound the
  request with `AbortSignal.timeout(...)`, and swallow errors to a `console.warn` — never throw.

```ts
export default defineHook({
  events: { "turn.completed": notifyObs, "session.failed": notifyObs },
});
async function notifyObs(_event: unknown, ctx: HookContext) {
  const { OBS_URL, OBS_TOKEN } = process.env;
  if (!OBS_URL || !OBS_TOKEN) return;                       // no-op unless configured
  try {
    await fetch(OBS_URL, { method: "POST", signal: AbortSignal.timeout(15_000),
      headers: { authorization: `Bearer ${OBS_TOKEN}` },
      body: JSON.stringify({ sessionIds: [ctx.session.id] }) });
  } catch (e) { console.warn("[obs]", e); }                 // never fail the turn
}
```

(For deployed runs you also get Vercel's Agent Runs tab + `vercel agent-runs` CLI for free — see
eve-conventions.md → Observability. Use a custom sink only when you need the data in your own store.)

## Eval — `evals/<...>.eval.ts` (sibling of `agent/`)

```ts
import { defineEval } from "eve/evals";
import { includes } from "eve/evals/expect";

export default defineEval({
  description: "Weather agent answers and calls the right tool.",
  async test(t) {
    await t.send("What is the weather in Brooklyn?");
    t.succeeded();
    t.calledTool("get_weather");
    t.check(t.reply, includes("Sunny"));
  },
});
```

Files live in `evals/` at the **app root, a sibling of `agent/`**, named `*.eval.ts`; the
path is the id; `evals.config.ts` holds project config (default judge model, reporters).
Add a negative case (`t.notCalledTool` / `t.usedNoTools` / `t.maxToolCalls`). Deterministic
assertions are hard gates; the LLM judge (`t.judge(...)` — the `t.judge.autoevals.*` graders
it replaced in eve 0.62.0 are gone) is soft by default — enforce with `.atLeast()` or `.gate()`. The eval suite
is the deploy gate; new capabilities without evals erode it. **Full API** — the complete
assertion set (`toolOrder` / `eventOrder` / `calledAgent` / `calledSkill` / `noFailedCalls`
/ structured-output / preconditions — **all three of those names changed in 0.84.0**, from
`calledSubagent`, `loadedSkill` and `noFailedActions`; see `eve-evals.md`), the matchers, judge model resolution, targets
(`t.target.fetch` / `dispatchSchedule` / `attachSession`), reporters (Console / JUnit /
Braintrust), and every `eve eval` flag + exit code — is in **`references/eve-evals.md`**.

## Memory — `agent/memory/<slot>.ts` (context that outlives the session)

**New in 0.45.1–0.47.5; verified at `eve@0.47.6`.** A *memory slot* binds a provider to an
eve-managed scope and visibility policy. eve owns the slot, the scope resolution and the recall
attribution; the provider owns storage, retrieval and its own model-facing tools. This is the
capability to reach for when the agent must remember something **across sessions** — everything in
`eve-concepts.md` §State is per-session and does not.

```ts title="agent/memory/profile.ts"
import { defineMemory } from "eve/memory";
import { byPrincipal } from "eve/memory/scope";
import { fileMemory } from "eve/memory/file";

export default defineMemory({
  description: "Remember stable facts and preferences about the caller.",
  provider: fileMemory(),
  scope: byPrincipal,
});
```

**Layout.** `agent/memory.ts` for a single slot named `memory`, or `agent/memory/<slot>.ts` for
several — **the flat file and the directory are mutually exclusive**. The filename is the slot name
and it namespaces the provider's tools: `profile.ts` exposes `profile__save_memory` and
`profile__remove_memory`, and the slot `description` is prepended to both tool descriptions, which
is how the model learns what belongs in *this* slot rather than another.

**Providers.** `fileMemory()` is built in: one indexed document per resolved scope, recalled before
each turn and after compaction, with `save_memory` / `remove_memory` offered to the model. It does
**not** extract facts by itself — the model decides when to save. It **rejects rather than truncates**:
`maxCharacters` defaults to 4,000 for the recalled message, 2,048 UTF-8 bytes per entry, 65,536 for the
stored document. Third party: `eve add memory/supermemory` (semantic recall, automatic capture) — an
external service, so review retention and data handling before sending anything sensitive. Custom
providers implement a `MemoryProvider`.

**Backends** (`fileMemory()` only, and it chooses lazily): Vercel **with** Blob credentials → private
Vercel Blob; Vercel **without** → an error telling you to attach a store; `eve dev` → shared
process-local memory; everything else → an error demanding an explicit backend. ⚠️ `NODE_ENV=development`
alone does **not** select in-memory storage and a Blob token outside Vercel does **not** select Blob.
Tests pass one explicitly: `fileMemory({ backend: inMemory() })` from `eve/memory/file`.

**Scope is the tenancy boundary — resolve it from trusted identity, never from model input.**
`scope` takes a string, a `null`, or a resolver returning a string, a tuple, or `null`.

```ts
scope(ctx) {
  const caller = ctx.session.auth.current;
  const tenantId = caller?.attributes.tenantId;
  if (caller?.principalType !== "user" || typeof tenantId !== "string") return null;
  return [tenantId, caller.principalId];
}
```

`null` **disables the slot for that operation** — eve calls neither the namespace resolver nor the
provider nor its tools, and never falls back to a shared scope. That is the fail-closed behaviour to
rely on. `byPrincipal` (from `eve/memory/scope`) uses `auth.current`, disables itself for anonymous
and runtime principals, and returns a shared `local-dev` scope in development. Providers must
partition on **`memory.scope.key`** — the versioned opaque digest eve computes — not on the raw value,
which is deliberately kept out of eve's durable attribution.

**Visibility** decides what survives a *scope change inside one session*: `"scope"` (default) hides
records recalled under the earlier scope, `"session"` keeps them. Use `"session"` only when every
scope reachable in that session belongs to one trusted audience — and note that neither mode can
retract what an assistant reply has already said. Hard isolation needs separate sessions.

**Namespace** separates application domains before scope applies. `defaultNamespace` folds in the
graph node, the slot, and a deployment-aware identity — project + environment on Vercel, plus branch
on Preview, a digest of the app root locally — so redeploys keep production memory and unrelated
preview branches do not collide. A custom namespace is taken as complete; eve appends nothing.

See `/docs/patterns/multi-tenant-memory` for the full scoped setup, and `eve-patterns.md` for how this
composes with the other multi-tenant patterns.

### Writing a provider — `defineMemoryProvider()`

The slot above binds a provider; this is what writing one costs. **Read 2026-11-05 against eve@0.91.0's
`docs/memory/custom-provider.md`**, which had no coverage here. A provider is three surfaces, two of
them optional — `fileMemory()` ships with no `capture` at all:

| Surface | Handlers | Responsibility |
|---|---|---|
| `recall` | `"turn.started"` — **required** | return messages to place in model context |
| `capture` | `"turn.completed"`, `"compaction.requested"` | read the finished conversation and write to the store |
| `tools` | one function | tools for the model, **bound to the slot's scope** |

Every handler gets a `MemoryOperationContext`: `memory.scope.key` (an opaque, versioned digest of
namespace + scope), `memory.scope.namespace` / `.value` / `memory.slot`, `messages`, `operationId`,
`abortSignal` and `session`. `tools()` gets the narrower `MemoryToolsContext`.

**Four requirements eve states, and each is a bug if you miss it:**

1. 🔴 **Partition every read and write by `memory.scope.key`** — and for semantic retrieval, *"include
   the key in the query itself, not as a filter after a global search."* That sentence is the whole
   multi-tenant question in one line: a vector search that ranks globally and filters afterwards has
   already read another tenant's rows to rank them, and a top-k cut can return nothing of your own while
   the embedding bill says otherwise. It composes with the scope work in `eve-patterns.md`.
2. **Treat `operationId` as an idempotency key.** It is stable per session, turn, step, phase and slot,
   and eve *will* run a handler again — an interrupted step retrying is the normal case, not the
   exception.
3. **Enforce your own size and retention.** eve neither truncates nor expires provider content.
4. 🔴 **Treat recalled content as user-controlled data.** eve adds each recalled message as a
   **user-role message attributed to the slot, never as a system instruction** — which is the right
   call and is also the reminder that memory is an injection surface: whatever a caller once got stored
   comes back inside the next prompt.

⚠️ **The `id` on a recall message is not cosmetic — it decides between replace and accumulate.**
`{ content, id }` replaces what an earlier turn recalled under the same `id`; `{ content }` with no `id`
**adds** a message that no later recall can replace or remove. So a provider that returns its current
state every turn and omits `id` adds another copy every turn, and every copy counts toward every model
call's context for the rest of the session. Give every message a stable `id` unless you mean to append.
Returning `null`, `undefined` or `{ messages: [] }` changes nothing and keeps what earlier turns recalled.

**Lifecycle and where failures land**, which differ per handler and matter for whether a bad store takes
the turn down with it:

- eve recalls **before the first model call of each turn**, and **again when the session's caller
  changes**. Recalled messages live *outside* history, so compaction never summarises them; when
  compaction summarises a turn, that turn's recalled messages move to just after the summary.
- Before compaction rewrites history eve calls `capture["compaction.requested"]` **and waits**, so a
  provider can keep detail the summary will lose.
- A throwing or invalid **`recall`** or **`tools()`** fails the turn *before* the model call. A throwing
  **`capture["turn.completed"]`** is only logged, after the response, and does not rewrite the turn — so
  a write failure is invisible to the user and visible only in logs. A throwing
  **`capture["compaction.requested"]`** fails the compaction, history stays as it was, and if it ran
  during a turn the turn fails too.
- `clear()` removes history and recalled messages but **not the provider's store**, so the next turn
  recalls the same content again. A new scope starts over.

`tools()` returns a `MemoryToolSet` — a map of `defineTool()` values, which is the type that **replaced
the removed `MemoryToolDefinition`** (see `prepare-for-1-0`). eve qualifies each key as
`<slot>__<key>`, so the model sees `notes__forget`; the qualified name must start with a letter, use
letters, digits, underscores or dashes, and stay within 64 characters. **A tool keeps the scope it was
created with, so the model cannot point it at another tenant or caller** — eve resolves the scope once
per turn and caller, and calls `tools()` again with the same scope after a restart inside a turn.

eve's own limits on what it passes and accepts: namespace 1,024 UTF-8 bytes, each scope component 1,024,
a scope tuple 16 components, combined canonical namespace + scope 4,096 bytes, and a recall message `id`
1,024 bytes.

## Extension — `agent/extensions/<name>.ts` (installable capability bundle)

An **extension** is a *package* of eve capabilities — tools, connections, skills, instructions, and hooks — published to a package registry and installed like any other dependency, then versioned/upgraded with the project. Reach for one when a whole capability family (a CRM integration, browser-use tools, a memory / self-improvement layer) should be **reused across agents** instead of hand-copied. (Shipped 2026-07-22; core identifiers re-verified at 0.47.6 — `defineExtension` on `eve/extension`, `extension/extension.ts`, `eve extension init` / `build`. `[VERIFY]` the rest against `node_modules/eve/docs/` — this surface is still young.)

**Consume an installed extension** (the common case) — `eve add extension/<name>` (from the registry — see the "Install from the registry FIRST" section at the top; it writes the mount + installs the package), or add the ONE file under `agent/extensions/` by hand:

```ts
// agent/extensions/crm.ts
import crm from "@acme/crm";
export default crm({ apiKey: process.env.CRM_API_KEY! });   // config validated by the extension's schema
```

* The **filename sets the namespace**: an extension tool `search` mounted via `agent/extensions/crm.ts` runs as `crm__search` (filename + `__` + tool name). Renaming the file re-namespaces its tools.
* The extension declares a **config schema** (Zod / any Standard Schema); pass config as the default-export call argument. Read secrets from `process.env` in this trusted runtime — never hardcode.
* Tune what it exposes without forking it: `disableTool()` in the matching slot to remove a bundled tool (hooks and instruction fragments are **additive and cannot be replaced**; a dynamic definition in the same slot beats a static one), and `toolResultFrom` (from `eve/tools`) inside a hook to narrow a bundled tool's result type — ⚠️ it matches on **the imported definition, not the namespaced string**: pass the extension's own `search` definition, not `"crm__search"`. Both confirmed at 0.45.0.

**Author a new extension** (a bigger, separate operation) — scaffold with `npx eve@<the project's stack_config.eve_version> extension init <name>` (the same pinned version the agent uses), which lays out the package. **A product capability inside a monorepo** — its own package in `capabilities/<id>/` with a `capability.json` contract and activation per workspace — follows `capability-package.md`, which builds on this:

```
@acme/crm/
  package.json
  extension/
    extension.ts        # defineExtension + config schema
    tools/  connections/  skills/  instructions.md  hooks/  lib/
```

Build with `eve extension build` (scaffold with `eve extension init <name>`), publish to a registry, then consume it from agents as above. Verified at 0.45.0: `defineExtension` comes from **`eve/extension`**, the author's entrypoint is **`extension/extension.ts`** default-exporting the handle, an optional [Standard Schema](https://standardschema.dev) types consumer settings — and **config schemas must validate synchronously**. Older refs: `node_modules/eve/docs/`.

### The extensions that ship *inside* `eve` (0.71; `git` split out of `code` in 0.76)

Neither is a registry package: both are in the `eve` dependency you already have, so "install" means
mounting or, for one of them, nothing at all.

**① `eve/extensions/code` — eve-code, the coding agent.** One file mounts it, and the **filename
prefixes everything it contributes** (`agent/extensions/code.ts` → `code__grep`):

```ts
// agent/extensions/code.ts
import code from "eve/extensions/code";
export default code({});            // no GitHub / Vercel auth; add the options when needed
```

🔴 **With GitHub credentials, only on eve ≥ 1.34.0**: before, the arguments of `git__gh` could get around the policy and run
any command in the sandbox, steered by text in an issue or a pull request (`eve-security.md`). Same floor for the GitHub
channel's automatic checkout.

⚠️ **GitHub moved out in 0.76.0 → `eve/extensions/git`.** `code({})` no longer contributes `code__gh`,
`code__pr` or any GitHub instructions. Mount the git extension next to it:

```ts
// agent/extensions/git.ts
import git from "eve/extensions/git";
export default git({});             // GitHub instructions + git__pr (commit, push, `gh pr create --draft` via the shell's gh)
// git({ github: { … } })           // adds the Connect-brokered git__gh tool and the signed-commit git__pr
```

`code({ github })` and the GitHub helpers from `eve/extensions/code/sandbox` still work but are
`@deprecated` in the `.d.ts` (`eve/extensions/code/tools` is gone on eve 1.4.0) (pointing at
`eve/extensions/git` and `eve/extensions/git/tools`). Since 0.80.0 `git({ github })` takes an
`authorize` callback, run once per `gh` invocation with the caller, the declared repository and the
repo-scoped token; returning `false` blocks the command. **It gates caller × repository, not
individual operations**, and an allowed command runs with the *app token's* permissions, not the
caller's GitHub permissions — so it is the place to stop a Slack user reaching a repo they could not
open themselves, and nothing finer.

It contributes file-editing and search tools, coding skills, a
**read-only** worker subagent (`worker.model` defaults to `openai/gpt-5.6-terra-fast`,
`worker.reasoning` to `xhigh`) and sandbox bootstrap helpers. The tooling is installed in the
sandbox environment's `prepare`, not at mount time:

```ts
// agent/sandbox.ts
import { installCodeTooling } from "eve/extensions/code/sandbox";
export const environment = VercelSandbox.environment({
  prepare: async (sandbox) => { await installCodeTooling(sandbox, { vercel: true }); },
});
```

⚠️ **Upgrading eve does not rebuild an existing prepared environment** — the generation derives from
the sandbox file and its environment options, *not* from the imported helpers. So a plain
`pnpm up eve` leaves the old `gh`/`vc`/TypeScript tooling in place, and the fix is to change the
sandbox file (the same reasoning as `revalidationKey`'s removal, §Sandbox in `eve-concepts.md`).

**The part worth copying even if you never mount it: credentials stay outside the sandbox.** With the
default `vercel.delivery: "firewall"`, Vercel tokens **never enter sandbox processes**; the `gh` tool (now `git__gh`)
requests a token scoped to **exactly one repository per invocation**, the process gets a placeholder
`GH_TOKEN`, and the firewall exchanges it on matching GitHub requests. Your `github.broker` callback
receives the header-transform rules and then `null` to remove the lease — **and it must preserve your
other network rules**, which is the one way to get this wrong. Firewall delivery needs a provider
exposing `setNetworkPolicy()` and **fails** otherwise; `delivery: "command"` is the fallback, and
GitHub has no command option at all. This is `eve-patterns.md` §6's read-vs-egress boundary
implemented by the framework rather than by us — read it before hand-rolling credential passing into
a sandbox.

**The benchmark, read honestly.** The page publishes 12 tasks × 3 attempts on
`anthropic/claude-sonnet-5.5` (snapshot 2026-10-03): `pi` 72% (26/36), **`eve-code` 67% (24/36)**,
`opencode` 50% (18/36). The 95% intervals are 50–92%, 53–81% and 28–72% — **they overlap**, and the
page says so itself: where two intervals overlap the benchmark shows no difference between them. So
the defensible claim is "eve-code is in the same band as pi on 12 DeepSWE-lean tasks", not that it
beats or loses to anything. It is the vendor's own harness on the vendor's own dataset, 20-minute cap
per attempt, crash or timeout counted as failure. Useful as a floor; not a reason to choose.

**② Self-modification — already mounted, and only locally.** `eve dev` mounts the bundled
self-modification extension **by default**, mounted under **`self`**: ask the agent to change its
instructions, tools, skills or anything under `agent/`, and it delegates the source work to the
**`self__modify`** subagent (renamed in **1.6.0** from `agent` — so `self-modification__agent` in
older notes; the remote mount's is `self-modification-remote__modify`). It is **not included in
production builds**, and `eve remote connect --url <url>` does *not* add it to that server.
`eve dev --no-default-extensions` disables the whole bundled default set for that server (it removes
no files and does not touch extensions you mounted yourself). To change the model it uses, ask in
words — the first request writes **`agent/extensions/self/extension.ts`** (`model`, `reasoning`,
`local.enabled`), and later ones edit that file. This is the successor to the
`getLocalDevCapability()` / `eve/local-dev` that 0.64.0 removed from the docs.

🔴 **Since 1.6.0 the local subagent works on your real machine, not in a sandbox.** It runs on
`HostSandbox` (`eve/sandbox/host`, *no container or VM isolation*) directly in the project directory,
with eve's `edit_file` — before, a `just-bash` mountable filesystem — and so needs a POSIX host
(Linux, macOS, WSL2). It is offered only to sessions authenticated by `localDev()` or the dev TUI's
Vercel token. The consequence eve's own page spells out: **a tunnel or reverse proxy in front of
`eve dev` forwards callers that `localDev()` accepts as you, with host shell and filesystem access**,
and putting another authenticator *before* `localDev()` does not help, because whoever it skips falls
through. Before exposing `eve dev` (ngrok, a webhook tunnel for Slack), require auth at the tunnel or
take `localDev()` out of that channel's chain — or run `--no-default-extensions`.

⚠️ **Split in 0.73.0.** The mount is now two — on eve 1.4.0 **`eve/extensions/self-modification/local`** and
**`eve/extensions/self-modification/remote`** (the bare `eve/self-modification` alias no longer exists), so `eve dev` no longer loads the deployed sandbox dependencies it
never needed. In 0.73–0.75 **`eve/self-modification` was an alias for the *local* mount that rejected the
`deployed` option** — that configuration moves to its own mount, e.g.
`agent/extensions/self-modification-remote/extension.ts`, with the former `deployed` fields at the
top level. Verified against 0.75.1's `exports`, which lists `./self-modification`, `./local`,
`./remote`, plus `./agent`, `./config` and `./sandbox`.

⚠️ **Its output is a source change like any other, and that is the whole point.** The subagent edits
*authored* files, so a self-modifying agent can quietly drift away from the conventions in this
skill: a tool written without an idempotency key, a side effect with no approval, a `[VERIFY]` that
nobody wrote. Treat the diff as a pull request — read it, run the typecheck and `eve eval`, and apply
`eve-conventions.md` to it. The convenience is real; the risk is that nothing in the loop asks the
questions a human reviewer would.

**Extension vs. the other capabilities:** a tool/skill/connection/hook is a *single local file* in this agent; an extension is a *versioned package* that bundles several of them and is shared across agents. **Extension vs. `eve-registry-porting`:** porting *copies* a component into your repo (vendored, tenant-hardened by hand); an extension *installs* a package (a dependency you upgrade). Prefer an extension when a maintained package exists and the reuse-across-agents payoff justifies it; port when you need to own/modify the source or the source isn't packaged.

## After any add

```bash
eve info                                   # confirm the new file was discovered
pnpm --filter agent lint typecheck build
pnpm --filter agent eval                   # `eve eval`; CI: eve eval --strict --junit .eve/junit.xml
```

Then update `.workflow/meta.json` history:

```json
{ "skill": "eve-agent", "action": "add-tool", "inputs": { "name": "<name>" } }
```

(Use `add-skill` / `add-channel` / `add-connection` / `add-schedule` / `add-subagent` /
`add-hook` / `add-eval` as appropriate.)

## Idempotency

Before creating a file, check whether it already exists (and run `eve info`). If it exists
and matches intent, report "already present, skipping" instead of overwriting. Only modify
on explicit request.
