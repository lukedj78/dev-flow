# AI Elements — shadcn's own patterns for an agent interface

**Re-decided 2026-10-17**, against the registry rather than the page. The file below this section is
the how-to for the **old** AI SDK kit (`elements.ai-sdk.dev`), kept because projects that installed
it still run on it. For anything new, read this section instead.

## What changed, and why the old verdict fell

AI Elements used to be Vercel's kit at `elements.ai-sdk.dev` — a second component library beside
shadcn, with its own home and its own update path. We made it an **option** and kept *shadcn chat +
`shadcn/typeset`* as the default, because a second kit beside ours is a second authority.

On **2026-10-14 it became shadcn's own**: 21 patterns documented at `ui.shadcn.com/docs/ai-elements`,
composed from the shadcn components a dev-flow project already installs, **with no package and no
registry item of their own**. AI SDK Elements is the one being deprecated. Installed components keep
working, and each pattern page carries a migration prompt that rebuilds the wrapper on the new
building blocks.

So the objection is gone: there is no second library to adopt. **AI Elements is how you compose the
chat components we already have**, and `shadcn/typeset` keeps its job — rendering the prose *inside*
a message. They were never alternatives; the old file read them as if they were.

## How you actually get one — three different things, three different paths

| What | Where it lives | How to take it |
|---|---|---|
| **Building blocks** — `trace`, `code-block`, `use-highlighted-code`, `message-scroller`, `message`, `bubble` | the registry, as ordinary `registry:ui` items | `pnpm dlx shadcn@latest add trace code-block`. `add --all` did not reach the first three until the index caught up (re-checked 2026-12-18: it does now) — see `design-md-to-app/references/shadcn-mapping.md` §Scaffolding with shadcn |
| **The 21 patterns** — Chat, Prompt Input, Reasoning, Tool, Plan, Subagent, Chain of Thought, Confirmation, Context, File Tree, Inline Citation, Message, Model Selector, Queue, Sources, Stack Trace, Suggestion, Task, Terminal, Test Results | documentation pages | copy from the page, or hand the agent the **markdown** version: `https://ui.shadcn.com/docs/ai-elements/<base>/<pattern>.md`, where `<base>` is `base`, `radix` or `aria` — match `stack.ui_base`. Verified 2026-10-17; re-checked 2026-12-18 (`base/chat.md`, `radix/reasoning.md`, `aria/tool.md` all answer 200) |
| **Prose inside a message** | `shadcn/typeset` | unchanged — `design-md-to-app/references/chat-and-typeset.md` |

## The two that matter most for an eve agent

**`trace`** renders what the agent *did*: reasoning, tool calls, sources, plans and subagent runs,
each a line with an icon, a title, a status (`running` / `error` / `pending`, with a shimmer while a
step runs), expandable and nestable. One file, one registry dependency (`collapsible`).

**`code-block`** renders code, terminal output, logs and diffs, with a small size meant for tool
output **inside** a Trace. Registry dependencies: `button` and `use-highlighted-code`, which adds
`shiki`. How the two compose — what wraps a line, when a tool row becomes collapsible, what status
means — is in `design-md-to-app/references/chat-and-typeset.md` §1-bis, the one place it is written.

⚠️ **We hand-rolled this once already.** fit-room's assistant draws tool parts through its own
`ToolPartView` in `components/assistant/assistant-chat.tsx`, written before these existed. That is the
component to replace first, and the reason this file is worth reading before the next agent UI.

## What is still open

The patterns' **input shape** is not documented on the index page — whether they consume AI SDK
message parts directly, or expect a mapping from eve's own event stream. `eve-agent` streams
`task.started` / `task.settled` / `agent.started`, not AI SDK parts, so **the adapter between the two
is ours to write and has not been written**. Read one pattern's markdown page before promising a
wiring; do not assume the AI SDK shape.

---

> **The old AI SDK Elements how-to, kept for projects already on it.**

[AI Elements](https://elements.ai-sdk.dev/) is Vercel's prebuilt component kit for AI surfaces, built
**on top of shadcn/ui** (same theming conventions, components copied into your repo — not a runtime
dependency). Doc-grounded against <https://elements.ai-sdk.dev/overview> and
<https://elements.ai-sdk.dev/docs/setup> (⚠️ the setup page moved: the bare `/setup` this file used to
cite now **404s**). Components are **copied into your repo** by the registry, so there is no package to
pin or diff — `[VERIFY]` component names against the version you actually `add`, because this surface
moves fast (e.g. the standalone `Response` component is now documented as `MessageResponse`, exported
from `message`). The *types* they consume, by contrast, come from the `ai` package and can be checked:
this file is verified against **`ai@7.0.87`** and **`eve@0.47.6`** (2026-09-01, `npm pack` on both).

⚠️ **These two versions now drift independently** — eve stopped declaring `ai` as a dependency, so
neither one pins the other. Re-pack **both** before trusting a part-by-part row; a pass on one of them
proves nothing about the mapping.

## Install

Prerequisites, re-read from the setup page at 2026-09-01 and unchanged: **Node 18+, React 19, Next.js 14+ (App Router), Tailwind CSS 4,
shadcn/ui initialized** (the CLI will initialize shadcn for you if it's missing).

```bash
# dedicated CLI
npx ai-elements@latest add message
# or via the shadcn CLI + the @ai-elements registry namespace
npx shadcn@latest add @ai-elements/message
```

`pnpm dlx` / `yarn dlx` / `bun x` variants are documented too. Components land in
**`@/components/ai-elements/`**. In a monorepo, install them into the shared `packages/ui`
(`@workspace/ui`) and import from `apps/web`, same as every other shadcn primitive.

The setup page also recommends Vercel **AI Gateway** (`AI_GATEWAY_API_KEY`) for model access — that
is a recommendation **for AI-SDK-backed apps and is irrelevant here**: your model calls happen inside
the eve agent, not in the Next.js route. Skip it.

## What it ships (verified categories, `overview`)

- **Chatbot** — Attachments, Chain of Thought, Checkpoint, Confirmation, Context, Conversation,
  Inline Citation, Message, Model Selector, Plan, Prompt Input, Queue, Reasoning, Shimmer, Sources,
  Suggestion, Task, Tool
- **Code** — Agent, Artifact, Code Block, Commit, Environment Variables, File Tree, JSX Preview,
  Package Info, Sandbox, Schema Display, Snippet, Stack Trace, Terminal, Test Results, Web Preview
- **Voice** — Audio Player, Mic Selector, Persona, Speech Input, Transcription, Voice Selector
- **Workflow** — Canvas, Connection, Controls, Edge, Node, Panel, Toolbar
- **Utilities** — Image, Open In Chat

A minimal eve chat needs four: `Conversation`, `Message`, `PromptInput`, and (if the agent streams
them) `Reasoning` / `Tool` / `Sources`.

## The binding problem

AI Elements' examples are written against the AI SDK's `useChat()`. **eve does not expose that hook** —
`useEveAgent()` from `eve/react` has its own shape (see `eve-web-integration.md`). There is no adapter
package; you write the ~15-line mapping yourself.

| AI SDK `useChat()` | eve `useEveAgent()` | Note |
|---|---|---|
| `messages` | `agent.data.messages` | eve's default reducer projects `{ messages }`; a custom `reducer` changes this |
| `status` | `agent.status` | ⚠️ **they no longer match**: eve added a fifth value, `"resuming"` (0.45.0), to the AI SDK's `"ready" \| "submitted" \| "streaming" \| "error"`. It is *not* an active turn — a hydrated session catching up. Map it to `"ready"` (or your own quiet state) before handing `status` to `PromptInputSubmit`; passing it straight through is now a type error waiting to happen. **Confirmed again at `ai@7.0.87`: `ChatStatus = "submitted" | "streaming" | "ready" | "error"` — still four values, and `"resuming"` is still not one of them, so the mismatch is stable rather than transitional.** |
| `sendMessage({ text })` | `agent.send(text)` | eve takes text **or** a full turn payload |
| `stop()` | `agent.cancel()` | eve renamed `stop()` → `cancel()` on frontend agent bindings in **0.38.0**; not 1:1 in name, same role |
| `error` | `agent.error` | 1:1 |
| `regenerate()` | *(none)* | re-`send` the previous user text yourself |
| `setMessages([])` | `agent.newSession()` | also clears events + the local session cursor. **Not `agent.reset()`** (gone) and **not `agent.end()`**: `end()` retires the session *on the server*, which eve's own guide says explicitly is the wrong call behind a New-chat button. `newSession()` clears local state and the cursor; `clear()` wipes the model's context inside the *same* session |
| — | `agent.session` / `agent.events` | eve-only: the resumability cursor + raw log |

Message items: eve's `EveMessage` follows the **AI SDK `UIMessage` convention** (`role` + `parts`), so
`<Message from={message.role}>` and a `switch` over `message.parts` line up — **but the part unions are
not the same one**, and a `switch` copied from an AI SDK example will silently miss cases.

Verified against `eve@0.47.6` (`EveMessagePart`) and `ai@7.0.87` (`UIMessagePart`):

| | eve | AI SDK |
|---|---|---|
| Shared | `"text"` · `"reasoning"` · `"file"` · `"step-start"` | same |
| Tool calls | **`"dynamic-tool"`** only | `"dynamic-tool"` **and** `` `tool-${name}` `` |
| eve-only | **`"authorization"`** — a connection asking the user to sign in mid-turn | — |
| AI-SDK-only | — | `"source-url"` · `"source-document"` · `` `data-${name}` `` · **`"custom"`** · **`"reasoning-file"`** |

Two fixes this pass. The AI-SDK-only row said `"custom-content"`: that is the *type name*
(`CustomContentUIPart`), but the **discriminant is `"custom"`** — a `switch` written from the old row
would never match. And `ai@7.0.87` added **`"reasoning-file"`** (`ReasoningFileUIPart`, a `mediaType` +
`url` pair), which eve does not emit.

Two things follow. **Don't switch on `` `tool-${name}` ``** — eve never emits it, so per-tool rendering
keys off the `dynamic-tool` part's own name field. And **handle `"authorization"` explicitly**: it has
no AI SDK counterpart, so a default branch will drop it — and the case it drops is the one where the
user is being asked to authorize something and nothing appears on screen.

**Narrow on `state` before reading anything else.** Both eve-side parts are discriminated twice: once
by `type`, then by `state`, and which fields exist depends on the second.

| Part | `state` values | What it means for the render |
|---|---|---|
| `"dynamic-tool"` | `"input-streaming"` · `"input-available"` · `"approval-requested"` · `"approval-responded"` · `"output-available"` · `"output-error"` · `"output-denied"` | `input`, `output`, `errorText` and `approval` are each present only in some states. `"input-streaming"` carries **possibly incomplete JSON** (see `eve-web-integration.md` §Stream protocol v24) — don't parse it as arguments. `"output-denied"` means `approval.approved === false`, and `"output-error"` puts the message in `errorText`. |
| `"authorization"` | `"required"` · `"completed"` | `"required"` carries the challenge (`url`, `userCode`, `instructions`, `expiresAt`) — render the sign-in affordance from it. `"completed"` carries `outcome` and an optional `reason`, and the two shapes are mutually exclusive in the type: reading `outcome` on a `"required"` part does not typecheck. |

Reading a field without narrowing is the failure mode this table exists to prevent — it typechecks
against the union in some editors and is `undefined` at runtime in the state you actually got.

## The adapter

```tsx
"use client";
import { useEveAgent } from "eve/react";
import { Conversation, ConversationContent, ConversationScrollButton } from "@/components/ai-elements/conversation";
import { Message, MessageContent, MessageResponse } from "@/components/ai-elements/message";
import { PromptInput, PromptInputBody, PromptInputTextarea, PromptInputSubmit,
         type PromptInputMessage } from "@/components/ai-elements/prompt-input";

export function EveChat() {
  const agent = useEveAgent();
  const messages = agent.data?.messages ?? [];

  function handleSubmit(message: PromptInputMessage) {
    if (agent.status !== "ready") return;          // one turn at a time — eve has no inbound queue
    const text = message.text?.trim();
    if (text) agent.send(text);
  }

  return (
    <>
      <Conversation>
        <ConversationContent>
          {messages.map((m) => (
            <Message key={m.id} from={m.role}>
              <MessageContent>
                {m.parts.map((part, i) =>
                  part.type === "text" ? <MessageResponse key={i}>{part.text}</MessageResponse> : null
                )}
              </MessageContent>
            </Message>
          ))}
        </ConversationContent>
        <ConversationScrollButton />
      </Conversation>

      <PromptInput onSubmit={handleSubmit}>
        <PromptInputBody><PromptInputTextarea /></PromptInputBody>
        <PromptInputSubmit status={agent.status} />
      </PromptInput>
    </>
  );
}
```

`PromptInput`'s `onSubmit` is `(message: PromptInputMessage, event: FormEvent) => void` and carries
**text + file attachments**; eve's `send` takes text or a turn payload, so if you enable attachments you
must map `message.files` into the turn payload yourself — there is no automatic path.

## Non-obvious gotchas

- **Gate on `status === "ready"`.** Don't rely on the server to reject an overlapping `send` — since
  **0.33.0** the eve channel defaults to `turnPolicy: "steer"`, so a `send` while a turn is live is
  accepted and **cancels + replaces** the active turn rather than erroring (409/`session_not_active`
  is for a `send`/`respond` on an *inactive* session — unknown or terminal ID — a different case).
  `PromptInputSubmit` renders a stop affordance from `status` but does **not** block the submit — do
  it in your handler, as above, and wire the stop button to `agent.cancel()` (renamed from `stop()`
  in eve 0.38.0).
- **HITL breaks the kit's assumptions, and there are now TWO unrelated HITL mechanisms — don't cross them.**
  eve's `input.requested` / `authorization.required` events have **no `useChat` analogue**. Render them
  from `agent.events` (AI Elements' `Confirmation` component is the natural surface) and answer via
  `respond(inputResponses, …)` keyed by `requestId` — not through `PromptInput`.

  Meanwhile **AI SDK has its own approval flow**, documented in
  [`@shadcn/helpers` §Human in the loop](https://ui.shadcn.com/docs/helpers/ai-sdk#human-in-the-loop):
  a tool declares `needsApproval: true`, the client answers with
  `addToolApprovalResponse({ id: part.approval.id, approved: true })` (the full signature also takes `reason` and `options`, confirmed at `ai@7.0.87`), and `useChat` resumes on
  `sendAutomaticallyWhen: lastAssistantMessageIsCompleteWithApprovalResponses` — "the continuation
  streams as a new step of the paused assistant message".

  **That path is for chats whose transport is the AI SDK, not eve sessions.** In an eve-backed app the
  approval lives in eve's event stream and its durable session, so `addToolApprovalResponse` has nothing
  to answer and the tool never resumes. Reach for the shadcn helper when you are prototyping a chat
  **without** a backend (which is what it is for — `createChat()` scripts a conversation in code and runs
  it through the `useChat` lifecycle); reach for `agent.events` + `respond()` the moment eve is the
  runtime. Mixing them produces a UI that renders an approval card nobody is listening to.
- **The widget protocol may not survive.** `MessageResponse` is built on Streamdown and forwards
  `components` / `remarkPlugins` / `rehypePlugins`, but its documented prop list does **not** include
  streamdown's `plugins` — which is what the widget protocol uses for custom fence renderers
  (`plugins.renderers`, see `eve-web-integration.md`). `[VERIFY]` against the installed version; if it's
  absent, render assistant text with your own `<Markdown plugins={{ renderers }}>` **inside**
  `<MessageContent>` and skip `MessageResponse`.
- **Streamdown styles are a separate step.** `MessageResponse` requires the Streamdown styles in
  `globals.css`; that overlaps with `shadcn/typeset` — don't stack both on the same subtree.
- **Resumability is still yours.** Persisting `agent.events` + `agent.session` and rehydrating via
  `initialEvents` / `initialSession` is unchanged by the choice of UI kit.
- **You still own auth.** `useEveAgent({ headers })` + a real authenticator in `agent/channels/eve.ts`
  — AI Elements changes nothing here, and `placeholderAuth()` still fails closed in production.

## When to say no

If the user has a DESIGN.md and cares about visual consistency, the shadcn chat components win: AI
Elements brings its own opinions (and a large surface of components you won't use) and drifts from the
project's tokens. Use it when the ask is explicitly "the Vercel AI chat kit", when you need one of its
non-chat surfaces (Workflow canvas, Code/Sandbox blocks) that has no equivalent in the repo, or for a
throwaway demo where speed beats fit.
