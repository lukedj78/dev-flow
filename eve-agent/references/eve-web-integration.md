# eve-web-integration — how the Next.js app consumes the agent

The web app is the **client**; the eve agent is the **engine**. Wire them with eve's
**official** Next.js integration, not by hand-rolling HTTP.

> Confirm exact API names, the hook return shape, and routes against `node_modules/eve/docs/`
> (live: <https://eve.dev/docs/guides/frontend/nextjs> and `.../client/*`). Package subpaths
> below are from the docs but should be verified against the **installed** eve version.

## The official pattern (use this)

eve ships a first-class Next.js integration so you do **not** write fetch/stream code:

> ⚠️ **If you drop to the raw HTTP stream anyway** — a deliberate choice, e.g. to keep the transport
> visible in a teaching implementation — the assistant's text arrives as `message.appended` carrying
> **`data.messageDelta`**, not `data.delta`. Reading the wrong field is silent in the worst way: the
> stream drains, `turn.completed` fires, the request is a clean 200, and the transcript stays empty.
> The sibling events follow the same naming (`reasoning.appended` → `reasoningDelta`,
> `action.input.appended` → `inputTextDelta`); the shapes are in
> `node_modules/eve/dist/src/protocol/message.d.ts`. `useEveAgent()` handles all of this, which is
> the argument for using it.

* **`withEve()` — from `eve/next`** — wrap the Next.js config so eve's routes are mounted
  **same-origin** in the web app. The browser only ever talks to the Next.js origin; no CORS,
  no agent host named in client code.

  ```ts
  // next.config.ts
  import { withEve } from "eve/next";
  const nextConfig = {};
  export default withEve(nextConfig);
  // separate agent dir: withEve(nextConfig, { eveRoot: "../agent" })
  ```

  Options (`WithEveOptions`, checked in eve 0.80.1's `.d.ts`, 2026-10-19): `eveRoot` (default = Next app root;
  may hold one `agent/` or an `agents/` workspace), `eveBuildCommand` (default: **generated** — runs the installed
  eve binary from the agent root, not the literal string `"eve build"`), `servicePrefix` (default
  `"/_eve_internal/eve"`), `devServerTimeoutMs` (default `180000`). **Multi-agent:** `agents?: Record<string,
  string | { root, buildCommand?, servicePrefix? }>` mounts named agents under **`/eve/<name>/v1/*`**, addressed from
  the client with `useEveAgent({ agent: "<name>" })`; use `eveRoot` **or** `agents`, never both.
  `eve add channel/web` (or `eve init --channel-web-nextjs`) generates a `next.config.ts`
  already wrapped with `withEve`. ⚠️ **Since eve 1.11.0 `eve add channel/web` no longer asks how to host Web Chat:
  it always deploys the app and the agents as Vercel services** (the `web-hosting` answer is not read;
  a rerun keeps an app an earlier release set up to embed the agent). For a Next.js app off Vercel, or
  for our layout A where the agent lives inside `apps/web`, wire `withEve` by hand from the Next.js guide
  rather than through the installer. Since 1.14.0 the generated Web Chat app is on Next.js 16.5.1.

* **`useEveAgent()` — from `eve/react`** — a hook that opens a session, streams events, and
  exposes UI state. (Also `eve/vue`, `eve/svelte`; Nuxt/SvelteKit have their own config plugins.)

  ```tsx
  import { useEveAgent } from "eve/react";

  const agent = useEveAgent({
    headers: async () => ({ authorization: `Bearer ${await getAccessToken()}` }),
  });
  ```

  The bearer token is matched by an authenticator in `agent/channels/eve.ts` — which ships
  as `placeholderAuth()` and **rejects production traffic** until you replace it with real
  auth (Clerk / Auth.js / OIDC-JWT / API keys / custom `AuthFn`). eve fails closed.

### `useEveAgent()` return shape (what the UI binds to)

Checked in eve 0.80.1's emitted types (`eve/react` → `UseEveAgentHelpers`, 2026-10-19):

| Field | Meaning |
|---|---|
| `data` | the view selected by the reducer; defaults to the conversation's messages |
| `conversation` | the canonical `ConversationState` (also `conversation.agents` when following subagents) |
| `status` | `"ready" \| "resuming" \| "submitted" \| "streaming" \| "error"` (see Message discipline) |
| `error` | last `Error`, if any |
| `events` | the authoritative eve stream events (optimistic events never appear here) |
| `session` | **`ClientSessionState`** cursor (`sessionId`, `streamIndex`) — the `sessionId` addresses every operation |
| `send(message, options?)` | send text or `UserContent`; while a turn is active, `{ turnPolicy: "steer" }` replaces it |
| `respond(inputResponses, options?)` | answer pending HITL input requests — rejects if a turn is already in flight |
| `cancel()` | durable cancellation of the active turn, still receiving its events — **the Stop button** |
| `resume()` | replay the attached durable session and follow its in-flight turn |
| `prewarm()` | create the session without starting a turn |
| `reset()` | detach the local stream, clear events and projected data |

There is **no `stop()`** any more (use `cancel()`), and **no `maxReconnectAttempts`** option — it appears nowhere
in the package; do not cite either.

Options (`UseEveAgentOptions`): `agent` (a named agent from `withEve({ agents })`; not with `host`), `host`
(default `""`, same-origin `/eve/v1/...`; an absolute origin to talk to eve directly), `auth`, `headers` (both may be
functions, resolved before each request), `reducer`, `initialEvents`, `initialSession`, `session`, `resume`
(default `false`), `prewarm` (default `false`), `optimistic` (default `true`), `followSubagents` (default
`false`), `followIdle` (default `true`: the stream stays open between turns to show schedule, channel and other
clients' events), and the callbacks `onEvent`, `onError`, `onFinish`, `onSessionChange`, `prepareSend`.

### Env vars (production)

* `EVE_NEXT_PRODUCTION_PORT` — port for a local production build (default `4274`).
* `EVE_NEXT_PRODUCTION_ORIGIN` — point the same-origin proxy at a **separately-deployed**
  agent on another origin. This is the seam that keeps `apps/agent` independently deployable
  while the browser still talks only to the web origin.

Do **not** introduce an ad-hoc `AGENT_BASE_URL` + manual `fetch` — `withEve()` handles routing.

### Workflow callbacks — the route `withEve()` does not forward

`withEve()` proxies **`/eve/*` only**. A durable session also needs `/.well-known/workflow/*` to reach
the agent: that is where the Workflow world delivers queued steps, and where `createWebhook()` and
approval callbacks arrive. When Next hosts the agent (`next start` in layout A, self-hosted or local
production build), nothing forwards that prefix, and the symptom is specific: **sessions start, then
stall at the first durable wait** — an approval never resumes, a webhook is accepted and nothing
happens, queued work never runs. Measured on eve 1.4.0 with a production build, 2026-11-24.

```ts title="next.config.ts"
import type { NextConfig } from "next";
import { withEve } from "eve/next";

const AGENT_ORIGIN = `http://127.0.0.1:${process.env.EVE_NEXT_PRODUCTION_PORT ?? "4274"}`;

const nextConfig: NextConfig = {
  // withEve forwards /eve/* only; workflow callbacks and webhooks must reach the agent too.
  async rewrites() {
    return [{ source: "/.well-known/workflow/:path*", destination: `${AGENT_ORIGIN}/.well-known/workflow/:path*` }];
  },
};

export default withEve(nextConfig);
```

**On the Postgres world forward only the webhooks**, and only if the agent calls `createWebhook()`:
`/.well-known/workflow/v1/webhook/:path*` in both `source` and `destination`. Its queued work does not travel over HTTP, and
the whole prefix would publish `v1/flow` (`eve-security.md`).

And set **`WORKFLOW_LOCAL_BASE_URL` to the public origin** the browser uses (`https://app.example.com`,
or `http://localhost:3000` locally), so the URLs the world hands out point at Next, which forwards them.

- **`next dev` will not tell you.** After a restart it answers `DevelopmentRunUnavailableError` instead
  of resuming, so durability and this route are checked in a production build only (SKILL.md
  §Definition of Done).
- **On Vercel** the agent runs as a Vercel service and the callbacks go through Vercel Workflow; whether
  the rewrite is still needed there was **not** measured. Check it on the first preview deploy.
- ⚠️ **The rewrite also makes `POST /.well-known/workflow/v1/flow` reachable from outside.** On the local world
  eve refuses a delivery without its key since 0.83.0 (401, measured on 1.34.0); before that it was a critical remote
  code execution. Test the deployed app: an unauthenticated `POST` there starts nothing (`eve-security.md` §What to do).
- ⚠️ **`withEve()` itself needs eve ≥ 1.34.0**: before, a crafted path could leave `/eve/v1` and reach other routes of the agent's server.

## Message discipline (one turn at a time)

⚠️ **This section's old advice — "gate the composer on `status === \"ready\"`" — is now the opposite
of what eve does.** Its own generated Web Chat keeps the composer **enabled** during a response and
steers the follow-up, and the frontend guide writes it as
`agent.send(message, isBusy ? { turnPolicy: "steer" } : undefined)`. Disabling the composer only
denies the user the thing eve's turn policy exists to allow: correcting a bad answer while it is
still being written. Give the composer one **Send / Stop** action instead of a dead input — Stop is `cancel()` (`stop()` no longer exists).

`status` has **five** values, unchanged at 0.80.1 — `"ready"`, `"resuming"`, `"submitted"`, `"streaming"`,
`"error"`. `"resuming"` is new (0.45.0): a hydrated conversation catching up on a durable session,
which is *not* an active turn — show the transcript, not the active-turn controls.

Verified against 0.47.6: since **0.33.0** the `eve` channel that
`withEve()` mounts defaults to `turnPolicy: "steer"`, **not** a queue or a hard reject — a `send`
that arrives while a turn is active is durably buffered, then cooperatively cancels that turn and
starts as its replacement (`turn.cancelled` → new turn ID; already-streamed output and completed
side effects are not rolled back). Set `turnPolicy: "queue"` on `eveChannel(...)` (or per `send`)
if you need each turn to finish before the next one starts instead. For raw `eve/client` use,
`await response.result()` before the next `send()` on the same handle regardless of policy.

⚠️ **0.31.0 replaced continuation tokens with fixed, ID-addressed handles.** There is no token
to keep current and none to go stale; a follow-up on an inactive session now fails loudly with
HTTP **409** and `code: "session_not_active"` (readable as `ClientError.code`) instead of being
rejected as a stale token.

HITL: on `input.requested` / `authorization.required`, pause the composer and answer via
**`respond(inputResponses, …)`** keyed by `requestId` — a separate call from `send` since 0.31.0. Reconnect to a live stream with the `SessionState`
cursor (`sessionId` + `streamIndex`) rather than restarting it.

## The chat UI itself — use the shadcn chat primitives, not hand-rolled divs

`useEveAgent()` gives you the data (`data.messages`, `status`, `send`); it does NOT dictate
the UI. Build that UI with the **official shadcn chat components** (`MessageScroller` /
`Message` / `Bubble` / `Marker`, Jun 2026) — you get autoscroll, a scroll-to-bottom button
and scroll-fade for free instead of a hand-rolled `useRef`+`scrollTop`. The agent emits
**markdown**, so render assistant turns through `streamdown` wrapped in `.typeset`
(shadcn/typeset, Jul 2026) — never `whitespace-pre-wrap`, which leaves `**bold**` and lists
literal. Use `<Marker className="shimmer">` for the "agent is working" state, not a spinner.
Full recipe: `design-md-to-app/references/chat-and-typeset.md`. In a monorepo the primitives
live in the shared `packages/ui` (`@workspace/ui`), imported by `apps/web`.

**Option — Vercel AI Elements.** [AI Elements](https://ai-sdk.dev/elements) is Vercel's prebuilt
component kit for AI chat surfaces (message list, prompt input, reasoning/tool blocks, etc.),
installed via the shadcn CLI. It's a legitimate alternative when you want a batteries-included
AI-chat look out of the box — but it is **not** the default here: the **best practice stays the
shadcn chat components + `shadcn/typeset`** above, which stay consistent with the rest of the
app's design system and DESIGN.md tokens. Reach for AI Elements only when the user explicitly
wants that kit. **How-to: `references/ai-elements.md`** — the verified install (`npx ai-elements@latest add <component>` / `npx shadcn@latest add @ai-elements/<component>`) plus the **binding table from AI SDK's `useChat` shape to eve's `useEveAgent()`** (`data.messages` / `status` / `send`), since the two are not drop-in compatible. Read it rather than improvising the adapter.
(Seen in the wild in the `trycompai/crm` reference monorepo's `.agents/skills/ai-elements`.)

## Rich UI from agent output — the widget protocol

When the agent should render **structured cards** (a match, a chart, a data table), don't make
it emit HTML or JSON for the client to parse, and don't stuff the data into the model's context.
Use the **widget protocol**: the agent writes a fenced code block whose **language is the widget
name** and whose **body is only an identifier**; the client routes that fence to a React component
that **fetches its own data**. This is how `roprgm/worldcup-eve` renders every card.

````text
Argentina plays Friday.
```match
today
```
````

Why this beats emitting markup or data:

* **Cheap, deterministic tokens.** The model outputs a name + an id, not a payload — so it can't
  hallucinate the numbers, and short output is faster and within tighter `limits`.
* **Fresh data, owned by the UI.** The widget self-fetches (TanStack Query), so it shows live
  data from your API, not a snapshot frozen into the turn. Agent and UI stay decoupled.
* **The instructions ARE the contract.** `agent/instructions.md` carries a *question → tool →
  widget* table telling the model which fence to write; the client carries the matching renderers.

Client side, route the fences with `streamdown`'s custom renderers (`plugins.renderers`), keyed by
the widget languages. Render **nothing while `isIncomplete`** so a half-streamed fence never
flashes, and parse the body leniently (drop a stray `team:` label, tolerate casing/spacing):

```tsx
// components/chat/rich-markdown.tsx
import type { CustomRenderer, CustomRendererProps } from "streamdown";

const WIDGET_LANGUAGES = ["match", "group", "chances", "bracket"]; // = the fence names in instructions.md

function WidgetBlock({ language, code, isIncomplete }: CustomRendererProps) {
  if (isIncomplete) return null;                 // no partial-block flash mid-stream
  return renderWidget(language, code.trim());    // switch on language → a self-fetching <Widget/>
}

const WIDGET_RENDERERS: CustomRenderer[] = [{ language: WIDGET_LANGUAGES, component: WidgetBlock }];
// <Markdown plugins={{ renderers: WIDGET_RENDERERS }}>{assistantText}</Markdown>
```

Keep widget components **pure presentation fed by their own query** — they take an id, fetch, and
render; they never receive data through the agent. The seam is: model → fence name + id → your API.

## The other direction — the agent *operating* the UI (`stack.ui = "ui-sdk"` only)

The widget protocol above is the agent **producing** interface. This is the mirror: the agent
**using** the one that is already on screen, instead of describing what the person should click.

It exists only on a project whose `meta.json#stack.ui` is `"ui-sdk"` (`library-choice.md` has the two
signals that earn it, and this is the second one). There, a component built with `definePrimitive`
joins an agent bridge on one line:

```ts
agent: { actions: ["rate"] },
```

and the page creates the bridge once, in the browser:

```ts
import { createAgent } from "@ui-sdk/react/agent"
const agent = createAgent({ allow: (step) => step.confirm ? askThePerson(step.confirm) : true })
```

`agent.snapshot()` then lists every component with its state and the actions it offers;
`agent.act({ steps })` calls them. The change goes through the component's own API and its change
callback, which receives `details.source === "agent"` and can `details.cancel()`.

**Why it matters here rather than in a UI reference.** On shadcn a domain component is markup: an eve
agent reaching it has to drive a browser and read the accessibility tree, and giving it a tool means
writing one by hand. On `ui-sdk` the component says what it can do, and anyone who renders it gets
that — *"with no tool or schema to write"*, in their words. For an agent that already has tools and
sessions, this is the difference between an interface it can operate and one it can only talk about.

### Where it sits against what this file already has

| | who acts | the channel |
|---|---|---|
| widget protocol (above) | the agent writes, the client renders | the message stream |
| `clientContext` (below) | the client tells the agent what the page knows | `prepareSend` |
| **the agent bridge** | the agent reads and changes the page | `createAgent` in the browser |

They compose: `clientContext` tells the agent what is on screen, the bridge lets it change it, and
`agent.subscribe` reports what a person changed between turns so the next turn is not working from a
stale picture.

🔴 **Three rules before building on it**, all in `app-security/references/review.md` §A01: `allow`
runs in the client and is **not** an access control — the Server Action still checks session and
tenant; an `allow` that returns `true` without reading `step.confirm` has answered for the person; and
`allow` does not know which agent is asking, only which entry point it came through. The marks
(`data-agent-confirm`, `-secret`, `-hidden`) are in `design-md-to-app/references/ui-sdk-mapping.md`.

⚠️ The bridge, the `agent` key, `createHistory` and `stageChanges` are **experimental** in a beta
package (`@ui-sdk/core@0.1.0-beta.x`, first published 2026-11-12). Re-read the installed
`docs/agents.md` before relying on a name here.

## Passing browser context to the agent (`prepareSend` → `clientContext` → `defineDynamic`)

Per-request browser state (time zone, locale, viewport, the entity the user is looking at) reaches
the agent through **`prepareSend`**, which merges fields into every outgoing turn. The agent reads
them back in a **dynamic instruction** (or a tool) on `turn.started`. This is the client→agent
bridge — distinct from `defineDynamic` reading `ctx.session.auth` (verified identity, server-side).

```tsx
// client — inject context on every send
const agent = useEveAgent({
  prepareSend: (input) => ({
    ...input,
    clientContext: { timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone },
  }),
});
```

```ts
// agent/instructions/time.ts — read it fresh each turn
import { defineDynamic, defineInstructions } from "eve/instructions";
export default defineDynamic({
  events: {
    "turn.started": (ctx) => defineInstructions({
      markdown: `The user's IANA time zone is in the client context; state kickoffs in it.`,
    }),
  },
});
```

**There is no `ctx.clientContext`** — checked against `eve@0.47.6`'s `DynamicResolveContext`, whose
whole surface is `session` (`id`, `auth`), `channel` (`kind`, `continuationToken`, `metadata`) and
`messages`. `clientContext` is delivered as **conversation content**: a string (or array of strings)
becomes user-role context message(s), an object is JSON-serialized into one. It rides along with a
`send()`/`respond()`, **never dispatches a turn of its own, and never lands in durable history**.

Two consequences that change how you write this:

- **The model sees it without you doing anything.** The instruction above works because the value is
  already in the turn's messages — which is why it says *"is in the client context"* rather than
  interpolating a value. If you genuinely need the raw value in authored code, dig it out of
  `ctx.messages`; needing that is usually a sign the value should have been a **tool argument** or
  server-side state instead.
- **Ephemeral cuts both ways.** Nothing to clean up, and nothing to audit: a decision the agent made
  because of client context leaves no record of that context in the session. If the *why* has to
  survive, put it somewhere durable.

Only send **non-sensitive** UI context this way (it is client-asserted, not verified) — never derive
tenant/user from it. Identity stays `ctx.session.auth.current`.

## Resumable chats — first `resume`, then the no-backend fallback

**Since 0.44.1 eve resumes for you.** `useEveAgent` takes `resume?: boolean` (default `false`,
and it **requires `initialSession` or `session`**) and returns a `resume()` helper — *"replays the
attached durable session and follows its in-flight turn, if any."* So the durable history lives
server-side and the client only needs the session id, which is why eve's own generated Web Chat
keeps it in the URL as `/s/{sessionId}` and serves a sessionless `/s` for a fresh chat.

**Reach for that first.** It resumes a turn that is *still running*, which the persisted-log
pattern below cannot do: a reload mid-answer rejoins the stream instead of showing a dead
half-message. Keep the session id, not the transcript.

The pattern below is still the right one when you deliberately have **no backend** and want the
transcript in the browser — and its gotchas still apply to the `initialEvents` path.

`useEveAgent` exposes `session` (the `SessionState` cursor) and `events` (the raw stream log).
To make a conversation survive a reload with **no backend**, persist `events` (keyed by a chat id
in the URL, e.g. `/chat/<id>`) and rehydrate via `initialSession` / `initialEvents`:

```tsx
const agent = useEveAgent({ initialSession: saved?.session, initialEvents: saved?.events });
useEffect(() => {
  if (agent.events.length)
    save(id, { session: { ...(agent.session), streamIndex: agent.events.length }, events: agent.events });
}, [id, agent.session, agent.events]);
```

Gotchas worldcup-eve hit (encode these):

* **Pin `streamIndex` to the log length, not the live cursor.** eve's `session` cursor lags
  mid-turn and **resets when a stream aborts** (reload, `cancel()`); saving the bare cursor over a
  good one loses resumability. Persist `streamIndex: events.length`.
* **Before the first turn boundary there is no `sessionId`** — you can only restart from the
  pending first message, not resume. After eve mints the cursor, mount as-is and the next `send`
  backfills the tail.
* **Gate reads on hydration.** The server has no restored events; reporting `messages` before
  hydration mismatches the server-rendered markup. Return `[]` until hydrated.
* **Detect terminal failure from the log.** A session that hits its token budget ends with a
  `session.failed` event carrying `SESSION_TOKEN_LIMIT_REACHED`; `status`/`error` don't survive a
  refresh but the event does — read the failure from the persisted log to keep a "limit reached"
  state sticky.

## The underlying HTTP contract (non-Next clients / debugging only)

`withEve()` proxies to eve's stable HTTP API. You normally never call it directly from the
Next app, but it is the contract for non-Next consumers and `curl` verification:

* `POST /eve/v1/session` — start a session (`sessionId` in the body **and** the `x-eve-session-id` header).
* `POST /eve/v1/session/:sessionId` — continue (next turn).
* `GET  /eve/v1/session/:sessionId/stream` — stream events as **NDJSON** (`?startIndex=<n>` to replay).
* `POST /eve/v1/session/:sessionId/{clear,compact,reset}` — session control (0.31.0 moved these off the old token-body routes).
* `GET  /eve/v1/info` — agent inspection, **agent-info version 6** since 0.64 (was 4); the TypeScript client validates the payload and rejects a malformed or older one · `GET /eve/v1/health` — public health check.

Accepted asynchronous work returns **202**; a follow-up on an inactive session returns **409** with
`code: "session_not_active"`.

### Stream protocol v24 — streamed tool inputs (0.46.1)

Only relevant if you consume the NDJSON stream yourself. `useEveAgent` and the typed `Client` already
apply the default reducer, and this is what that reducer is doing.

**`action.input.appended` now arrives *before* the matching `actions.requested`.** A tool call's
arguments stream in as deltas while the model writes them, and only then does the validated call
appear. Each append carries `callId`, `toolName`, **`inputTextDelta`** and **`inputTextOffset`** — a
zero-based **UTF-16 code-unit** position, not a byte or character offset. Only the delta and its
offset are stored durably, so the cumulative input is never repeated in every event.

The reducer's rule is the part to copy if you write your own: **start or restart accumulation at
offset `0`, and ignore any nonzero offset that is not contiguous.** That is how a gap gets rejected
instead of silently concatenated into corrupt JSON. Accepted deltas project as a `dynamic-tool` part
with `state: "input-streaming"` and cumulative raw text in **`inputText`** — which **may be incomplete
JSON mid-stream**, so do not parse it as arguments. `actions.requested` then replaces the same
`toolCallId` with `state: "input-available"` and the validated `input`. Internal actions excluded from
the stream never publish their input at all.

⚠️ **Two ordering facts that break naive consumers.** When assistant text precedes a tool call,
`message.completed` now arrives **before** that call's streamed input events. And `message.completed`
can fire **several times in one turn** — interim narration before each tool call — so a client that
treats it as "the turn is over" ends early: check `message.completed.data.finishReason`, and take
usage from `step.completed`.

**Version skew is visible in old sessions.** `meta.id` arrived in stream version 20 and
`action.input.appended` in version 24. Events written by an earlier version keep their envelope
without an id inside it, so rewinding into a session that ran before the upgrade yields events whose
`meta.id` is absent **even though the type says it is always a string** — eve passes them through
rather than dropping them, and they cannot be deduplicated. The exposure ends when those sessions do.

The typed client is `Client` from `eve/client`. ⚠️ **0.31.0 renamed this surface**: `client.session(...)`
is gone. Start one with `client.sessions.create(input)`, re-attach to a known id with
`client.sessions.attach(sessionId)`, then `send(message, options)` — **positional**, not an options bag.
HITL answers go through a **separate** `respond(inputResponses, options)`; `message` and
`inputResponses` are mutually exclusive, so you can no longer smuggle a reply inside a send.
`result()` and async-iteration for live events are unchanged — `result(): Promise<MessageResult>` and `[Symbol.asyncIterator](): AsyncIterator<MessageStreamEvent>` both still on the response handle at 0.45.0, alongside `client.sessions.attach(sessionId)`.

## Shared types (`packages/types`)

Re-export eve's own types so the wire contract is defined once — do **not** redefine them.
The relevant exports include `SessionState`, the stream-event type (`HandleMessageStreamEvent`),
and `EveMessage` (AI-SDK `UIMessage` convention). Verify the exact export surface against the
installed eve version.

## Boundary smells to avoid

* Importing agent internals as a library, or hand-rolling `fetch`/NDJSON parsing / an
  `AGENT_BASE_URL` instead of `withEve()` + `useEveAgent()`.
* Firing concurrent `send`s without gating on `status === "ready"` (turns get rejected).
* Redefining session/event types per app instead of re-exporting eve's via `packages/types`.
* Shipping a production channel still on `placeholderAuth()` (eve fails closed → rejected).
