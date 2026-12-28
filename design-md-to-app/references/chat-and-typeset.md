# Chat interfaces & rendered markdown — the shadcn standard

When a Next.js + shadcn project needs **any conversational surface** (an AI chat, a
support inbox, a comment thread, an agent console) or needs to **render markdown/rich
text** (AI output, documentation, a description field), do NOT hand-roll it with
`div`/`ul` + manual autoscroll + `whitespace-pre-wrap`. Compose the official shadcn
primitives. This is a **standard**, not a suggestion.

Verify names/versions against the changelog (<https://ui.shadcn.com/docs/changelog>) and
the installed registry — the surface is young and grows.

> **The reference implementation is official and MIT**: [`shadcn-ui/chatbot-template`](https://github.com/shadcn-ui/chatbot-template)
> — Next.js + AI SDK + shadcn/ui + `@shadcn/react` + shadcn/typeset on the Vercel AI Gateway.
> When you need to know *how these pieces fit*, read it rather than inferring. Its pinned stack
> (re-read **2026-09-28**, after three updates that day): `next@16.3.6`, **`react@19.3.0`**,
> `ai@^7.0.118`, `@ai-sdk/react@^4.0.121`, `@ai-sdk/gateway@^4.0.96`, `@shadcn/react@^0.3.1`,
> `@base-ui/react@^1.8`, `react-shiki@^0.11.1`, **`cn@^0.4.0`** (no `clsx`, no `tailwind-merge`),
> `shadcn@^4.21.0`. Three changes are worth copying, below; the previous pass recorded
> `next@16.2.6` / `react@19.2.4`, which is now a version behind on both.
>
> **Re-read 2026-12-18** (`package.json` on `main`): `next@16.5.0`, `react@19.3.1`, `ai@^7.1.1`,
> `@ai-sdk/react@^4.0.196`, `@ai-sdk/gateway@^4.0.163`, `@shadcn/react@^0.3.1`, `@base-ui/react@^1.9.0`,
> `cn@^0.5.2`, `shadcn@^4.24.1`, TypeScript `^6.0.3`. **`react-shiki` is gone**: code blocks now use
> `shiki@^4.6.0` directly (§b), with `react-markdown@^10` + `remark-gfm` for the prose. The `cn` aliasing
> (§c) and `lib/utils.ts` are unchanged.

## 0. Three things the official template changed on 2026-09-28

**a. Merge adjacent text parts before rendering, and drop `source-url` parts.** Their fix (#11)
names the cause in one line: *"Web search replies stream one text part per citation, so join them
back into one markdown document."* Render the parts array as it arrives and a searched answer comes
out as a stack of fragments, each its own markdown block, with the paragraph broken at every
citation:

```tsx
// components/chat-message.tsx — theirs, verbatim in shape
function mergeTextParts(parts: ChatMessagePart[]) {
  return parts
    .filter((part) => part.type !== "source-url")
    .reduce<ChatMessagePart[]>((merged, part) => {
      const last = merged.at(-1)
      if (part.type === "text" && last?.type === "text") {
        merged[merged.length - 1] = { ...part, text: last.text + part.text }
        return merged
      }
      merged.push(part)
      return merged
    }, [])
}
```

The `source-url` parts are not discarded information — they are rendered by the **Sources** family
(§Sources below), not inline in the prose. Merging is a *rendering* concern: the message in history
stays as the model streamed it.

**b. Code blocks are syntax-highlighted with Shiki** (`components/markdown-code.tsx`, #3), not with a
hand-rolled highlighter and not by the typeset layer. Since the 2026-12-18 re-read the template calls
`shiki` itself — a `useHighlightedCode(value, language)` hook (`hooks/use-highlighted-code.ts`) loads a
highlighter per language from `lib/highlighter`, and the result renders through a `components/ui/code-block`
(`CodeBlock`, `CodeBlockHeader`, `CodeBlockCopyButton`, …) — where it used `react-shiki` before.

**c. `lib/utils.ts` is now one line — `export { cn } from "cn"` — and the aliasing is Turbopack's:**

```ts
// next.config.ts
const nextConfig: NextConfig = {
  turbopack: { resolveAlias: { clsx: "cn", "tailwind-merge": "cn" } },
}
```

This matters beyond this template: `cn`'s own `docs/aliasing.md` shows the **webpack** form, which a
Next 16 project on Turbopack never executes. On Next 16, alias through `turbopack.resolveAlias`.
See `shadcn-mapping.md` §cn for the rest of the migration.

## 1. Chat components (shadcn, June 2026)

Install into the shared UI location (`packages/ui` in a monorepo, else the app):

```bash
pnpm dlx shadcn@latest add message-scroller message bubble attachment marker
pnpm add @shadcn/react           # peer of message-scroller (the scroll engine)
```

The five registry families — **use them all** where the data has the shape for it; each is
a set of composable parts, not one tag:

| Family | Parts | Renders |
|---|---|---|
| `message-scroller` | `MessageScrollerProvider` · `MessageScroller` · `Viewport` · `Content` · `Item` · `Button` | anchored turns, streamed replies, thread restore, prepended history, jump-to-message, scroll controls, visibility |
| `message` | `Message` · `MessageAvatar` · `MessageHeader` · `MessageContent` · `MessageFooter` · `MessageGroup` | the row: avatar, alignment, header, content, footer, grouping |
| `bubble` | `Bubble` · `BubbleContent` · `BubbleGroup` · `BubbleReactions` | the surface: variants, alignment, reactions, links, buttons |
| `attachment` | `Attachment` · `AttachmentGroup` · `AttachmentMedia` · `AttachmentContent` · `AttachmentTitle` · `AttachmentDescription` · `AttachmentActions` · `AttachmentAction` · `AttachmentTrigger` | files & images: media, metadata, upload state, actions, full-card trigger |
| `marker` | `Marker` · `MarkerIcon` · `MarkerContent` (variants `default`/`separator`/`border`) | status updates, system notes, labeled separators |

Render `MessageAvatar` **always**, `Attachment` **whenever a message has file parts**
(AI-SDK `FileUIPart`: `{ type:"file", url, mediaType, filename? }`), `Marker` for the
working/system state. Don't drop parts of the anatomy just because the first version didn't
need them — that's the gap this reference exists to close.

They reference CSS utilities — `scroll-fade-b`, `shimmer`, `scrollbar-thin`,
`scrollbar-gutter-stable`, `scrollbar-none` — that are **NOT guaranteed to be in your
`globals.css`** (they ship in fresh 2026 inits, but an older or hand-tokenized
`globals.css` won't have them, and the component renders unstyled/broken with no error).
**Field-verified gotcha:** after `shadcn add`, grep `globals.css` for `scroll-fade` — if
missing, add these Tailwind v4 `@utility` blocks (they consume your theme tokens):

```css
@utility scrollbar-thin { scrollbar-width: thin;
  &::-webkit-scrollbar { width: 6px; height: 6px; }
  &::-webkit-scrollbar-thumb { background-color: var(--border); border-radius: 9999px; }
  &::-webkit-scrollbar-track { background: transparent; } }
@utility scrollbar-none { scrollbar-width: none; &::-webkit-scrollbar { display: none; } }
@utility scrollbar-gutter-stable { scrollbar-gutter: stable; }
@utility scroll-fade-b { mask-image: linear-gradient(to bottom, black calc(100% - 2rem), transparent 100%); }
/* The one sanctioned sweep: a status marker on a running line ("Working…") — it says something is happening,
   which is a state, not decoration. Anti-slop rule 9/11's "no moving gradient" is about skeletons and surfaces.
   Under reduced motion it stops (below). */
@keyframes ui-shimmer { 100% { transform: translateX(100%); } }
@utility shimmer { position: relative; overflow: hidden;
  &::after { content: ""; position: absolute; inset: 0; transform: translateX(-100%);
    background: linear-gradient(90deg, transparent, color-mix(in oklab, var(--foreground) 8%, transparent), transparent);
    animation: ui-shimmer 1.5s infinite;
    @media (prefers-reduced-motion: reduce) { animation: none; } } }
```

Composition — the **full anatomy** (avatar + attachments included). Wrap it in ONE reusable
presentational component (e.g. `components/shared/chat/agent-conversation.tsx`) taking
`messages` + `isBusy`; keep the chat containers thin (they own the data hook + prefill), and
every chat in the app renders through it — the anatomy lives in exactly one place:

```tsx
<MessageScrollerProvider>
  <MessageScroller className="min-h-0 flex-1">
    <MessageScrollerViewport>
      <MessageScrollerContent>
        {messages.map((m, i) => {
          const files = m.parts.filter((p) => p.type === "file")
          const isUser = m.role === "user"
          return (
            <MessageScrollerItem key={m.id} scrollAnchor={i === messages.length - 1}>
              <Message align={isUser ? "end" : "start"}>
                <MessageAvatar>{isUser ? <User/> : <Bot/>}</MessageAvatar>
                <MessageContent>
                  <MessageHeader>{isUser ? "You" : "Assistant"}</MessageHeader>
                  {text && (
                    <Bubble variant={isUser ? "secondary" : "ghost"} align={isUser ? "end" : "start"}>
                      <BubbleContent>
                        {isUser
                          ? <span className="whitespace-pre-wrap">{text}</span>
                          : <AgentMarkdown compact>{text}</AgentMarkdown>}
                      </BubbleContent>
                    </Bubble>
                  )}
                  {files.length > 0 && (
                    <AttachmentGroup>
                      {files.map((f) => (
                        <Attachment key={f.url}>
                          <AttachmentMedia variant={f.mediaType.startsWith("image/") ? "image" : "icon"}>
                            {f.mediaType.startsWith("image/") ? <img src={f.url} alt={f.filename ?? ""}/> : <FileText/>}
                          </AttachmentMedia>
                          <AttachmentContent><AttachmentTitle>{f.filename ?? f.mediaType}</AttachmentTitle></AttachmentContent>
                        </Attachment>
                      ))}
                    </AttachmentGroup>
                  )}
                </MessageContent>
              </Message>
            </MessageScrollerItem>
          )
        })}
        {isBusy && (
          <MessageScrollerItem>
            <Marker><MarkerContent className="shimmer">Working…</MarkerContent></Marker>
          </MessageScrollerItem>
        )}
      </MessageScrollerContent>
    </MessageScrollerViewport>
    <MessageScrollerButton />   {/* "scroll to bottom" — free, don't hand-roll */}
  </MessageScroller>
</MessageScrollerProvider>
```

What you get for free — and therefore must NOT re-implement: autoscroll that yields to
the user, the scroll-to-bottom button, edge scroll-fade, virtualization hooks. **Deleting
a hand-rolled `useRef`+`scrollTop=scrollHeight`+`overflow-y-auto` is the point.**

**Keep `MessageScrollerButton`** — it is *the* scroll-to-bottom affordance and it stays
active during streaming (it sets `data-active` from the scrollable state, `inert` +
`tabIndex={-1}` when at the bottom). Don't remove it in favor of a custom pill; the two
serve different jobs.

**The scroller hooks** (from `@shadcn/react/message-scroller`, re-exported by the ui
component) let you *track the reader's position*, complementing the button — call them from a
child *inside* the Provider, and give each `MessageScrollerItem` a `messageId` (visibility
only tracks rows that have one). This is the docs' **"Tracking the Reader's Position"**
pattern. **The canonical shape is a Transcript Outline — a side minimap, NOT a chip/hint.**
Field lesson: a "you're reading history · back to latest" chip is what you build when you
*haven't* read the demo — it was explicitly rejected as "ugly and pointless." The demo
(`message-scroller#tracking-the-readers-position`) is a vertical **outline of dashes, one per
turn**, that visually marks where you are as you scroll, and lets you jump:

- `useMessageScrollerVisibility()` → `{ currentAnchorId, visibleMessageIds }`.
  `currentAnchorId` answers **"where am I"** — the current anchored turn, and it *stays set
  after that anchor scrolls above the viewport*. `visibleMessageIds` answers **"what's on
  screen"**, in document order.
- `useMessageScroller()` → `{ scrollToEnd, scrollToMessage, scrollToStart }` — imperative
  scroll; the outline wires `scrollToMessage(id, { align: "start", behavior: "smooth" })`.
- `useMessageScrollerScrollable()` → `{ start, end }` — whether more content exists in each
  direction (what `MessageScrollerButton` consumes internally).

**The Transcript Outline (from the demo, field-verified in-browser; the demo's raw `<button>` trigger and rows are swapped for `Button` here, per golden rule 3):** one anchor
per **user turn**, rendered as a `HoverCard` whose trigger is a column of tiny dashes (one
per turn) — the current turn's dash lights up via `data-current={turn.id === currentAnchorId}`.
Hover opens the list of turns (trimmed text, ~42 chars); clicking one calls
`scrollToMessage`. As you scroll (or after a jump), `currentAnchorId` moves and the lit dash
+ `aria-current="location"` row track it. Only render it with ≥2 turns.

```tsx
function TranscriptOutline({ turns }: { turns: { id: string; label: string }[] }) {
  const { scrollToMessage } = useMessageScroller()
  const { currentAnchorId } = useMessageScrollerVisibility()
  if (turns.length < 2) return null
  return (
    <div className="absolute top-1/2 right-2 z-10 -translate-y-1/2">
      <HoverCard>
        <HoverCardTrigger render={
          <Button variant="ghost" size="icon-xs" aria-label="Open transcript outline">
            <span className="flex flex-col items-center gap-1">
              {turns.map((t) => (
                <span key={t.id} data-current={t.id === currentAnchorId}
                  className="h-0.5 w-4 rounded-full bg-muted-foreground/40 transition-colors data-[current=true]:bg-primary" />
              ))}
            </span>
          </Button>
        } />
        <HoverCardContent align="center" side="left" sideOffset={8} className="flex w-64 flex-col gap-0.5 p-1">
          {turns.map((t) => (
            <Button key={t.id} variant={t.id === currentAnchorId ? "secondary" : "ghost"} size="sm"
              aria-current={t.id === currentAnchorId ? "location" : undefined}
              onClick={() => scrollToMessage(t.id, { align: "start", behavior: "smooth" })}
              className="justify-start">
              <span className="line-clamp-1 min-w-0">{t.label}</span>
            </Button>
          ))}
        </HoverCardContent>
      </HoverCard>
    </div>
  )
}
```

**Critical, field-verified:** `currentAnchorId` only changes if you mark each *turn* as an
anchor — the docs anchor the **user message** (`scrollAnchor={message.role === "user"}`), NOT
just the last item. If you anchor only the last row, `currentAnchorId` is stuck on it and the
lit dash never moves. So: `scrollAnchor={isUser}`, and build `turns` from the user messages.
Position the outline *inside* `MessageScroller` (its positioning context) on the right edge —
the demo hangs it outside the card (`-right-12`), but in a width-constrained chat panel that
clips, so pin it `absolute right-2` within the scroller instead.

So: `MessageScrollerButton` for jump-to-bottom (always), **plus** the Transcript Outline as
the visibility-driven position tracker. Both, not either.

**Field-verified gotcha — the scroller needs a BOUNDED-HEIGHT ancestor.** `MessageScroller`
scrolls internally only if every ancestor up to the viewport is height-constrained; if any
is `min-h-*` / auto-growing, the chat grows the whole page instead and the scroller "does
nothing" (no error, jump-to-bottom button never appears). The chain must be: an app-shell
region pinned to the viewport (`h-svh overflow-hidden` on the shadcn `SidebarInset`, header
`shrink-0`, content `min-h-0 flex-1`) → the chat page `flex h-full min-h-0 flex-col` → the
`MessageScroller` `min-h-0 flex-1`. The default shadcn `SidebarInset` is `min-h-svh` (grows)
— override it to `h-svh` for any route that hosts an internally-scrolling surface.

**Avatar gotcha.** `MessageAvatar` ships `self-end` — on a tall assistant message the avatar
floats at the *bottom* of the row, detached from its header. Override with `self-start` so it
sits at the top next to `MessageHeader`. Size it small (`size-7`) and style on-brand from the
DESIGN.md (a rounded-md square often reads better than the default circle in a dense theme).

Bubble variants map to your theme tokens (`secondary`, `muted`, `tinted`, `ghost`,
`outline`, `destructive`); `ghost` = borderless flowing text (ideal for assistant turns
paired with typeset). `align="start|end"` on both `Message` and `Bubble`.

### `@shadcn/helpers` — prototype the conversation in code (shadcn, July 2026)

For AI chat specifically, **`@shadcn/helpers`** ships **AI SDK** and **TanStack AI** helpers that let you write a conversation in code and run it through the `useChat` lifecycle **without a backend** — ideal for building and iterating the chat UI before the agent is wired. Pair it with the chat components above (the components render; the helpers drive the message flow). **Verified against `@shadcn/helpers@0.2.0` (2026-08-26)**: the package exports exactly two subpaths,
`@shadcn/helpers/ai-sdk` and `@shadcn/helpers/tanstack-ai`, and both expose the same entry point —
**`createChat(options)`** (`CreateChatOptions` → `AiSdkChat` / `TanStackChat`).

⚠️ **Read its peer ranges before adding it.** They are unusually tight:
`ai >=7.0.0 <8` is normal, but `@tanstack/ai >=0.40.0 <0.41.0` and
`@tanstack/ai-client >=0.20.0 <0.21.0` pin **a single minor each** — a pre-1.0 dependency that will
refuse to install against the next minor of the thing it wraps. Fine for a prototype you throw away,
a standing install-time hazard in a repo that lives. When the app is backed by an **eve** agent, keep eve as the single source of truth (see the two-brains note in `module-add/references/module-voice.md`) — use these helpers only for local prototyping, never as a second runtime.

### Ask-the-user HITL — a tool with **no `execute`**

The `chatbot-template` answers a question our other references leave open: how does a model *ask the
human something* mid-stream and get a typed answer back? Not with a special API — with an ordinary tool
that simply **has no `execute` function**:

```ts
// tools/ask_user.ts — inputSchema + outputSchema, and NO execute
export const askUser = tool({
  description: "Ask the user clarifying questions when their request is ambiguous. …",
  inputSchema: z.object({ questions: z.array(z.object({
    question: z.string(),
    choices: z.array(z.string()).length(3),      // exactly three, short and distinct
  })).min(1) }),
  outputSchema: z.array(z.object({ question: z.string(), answer: z.string() })),
})
```

With no `execute`, the call **parks on the client**. The UI reads the tool part's state, renders the
question, and the human's answer *becomes the tool output*:

```tsx
const { messages, addToolOutput } = useChat<ChatUIMessage>({
  sendAutomaticallyWhen: lastAssistantMessageIsCompleteWithToolCalls,   // resume once answered
})

// part.state === "input-available" → render; "output-available" → it's answered
<QuestionCard part={pendingQuestion} onAnswer={(toolCallId, answer) =>
  addToolOutput({ tool: "ask_user", toolCallId, output: answer })
} />
```

**And the surface it renders is the `<Questionnaire />`** the `forms` skill documents — same component,
used as a chat affordance rather than a page. That is the join between the two skills: `forms` owns the
component and its accessibility, this owns the wiring that turns it into a model-driven question.

**There are now three unrelated HITL mechanisms. Pick by runtime, don't mix them:**

| | The model wants | Answered with | Resumes on |
|---|---|---|---|
| **Ask** (this) | *information* — a tool with `outputSchema`, no `execute` | `addToolOutput({ tool, toolCallId, output })` | `lastAssistantMessageIsCompleteWithToolCalls` |
| **Approval** ([`@shadcn/helpers`](https://ui.shadcn.com/docs/helpers/ai-sdk#human-in-the-loop)) | *permission* — `needsApproval: true` on a tool | `addToolApprovalResponse({ id, approved })` | `lastAssistantMessageIsCompleteWithApprovalResponses` |
| **eve** (`eve-agent/references/ai-elements.md`) | either — `input.requested` / `authorization.required` | `respond(inputResponses)` | eve's durable session |

The first two are AI SDK and compose freely; **the third is not** — in an eve-backed app the approval
lives in eve's event stream, so `addToolOutput` and `addToolApprovalResponse` have nothing to answer.

### Two things the template does that a demo wouldn't

**The chat route is public and spends money.** Its own comment is the warning worth copying: *"This
endpoint is public and spends your AI Gateway credits on every request. Before exposing it to real
traffic, add a rate limit (Vercel Firewall / WAF or `@upstash/ratelimit`), authentication, and an AI
Gateway spend limit."* A chat route without those three is a funded denial-of-wallet.

**It validates before it trusts.** `validateUIMessages()` checks the shape of every message and tool
part arriving from the client, and `isModelAllowed()` rejects any model outside an explicit allowlist
with a 400 — otherwise the client picks the model, and picks the expensive one.

**On Vercel the Gateway needs no configuration at all**: deployments authenticate via **OIDC** and usage
runs on the team's AI Gateway credits. Locally you either `vercel env pull` an OIDC token or set
`AI_GATEWAY_API_KEY`. Nothing to wire, which is worth knowing before someone builds a key-management
story that Vercel already handles.

## 1-bis. Trace and Code Block (shadcn, October 2026) — for what the agent DID

Section 1 covers the conversation: who said what. It says nothing about the **steps** — the
reasoning, the tool calls, the sources, the plan, the subagent runs. Until 2026-10-14 there was
nothing to say, and every project that needed it wrote its own; fit-room's assistant still draws
tool parts through a hand-written `ToolPartView`.

**`trace`** is that component. Each step is a line with an icon, a title, an optional description and
a status — `running` (with a shimmer), `error`, `pending`. Lines expand, link, open a dialog or a
sheet, and **nest**, so a summary opens into steps and a step opens into its output.

**`code-block`** is what a step's output goes in: code, terminal output, logs, diffs, with line
numbers, wrapping, highlighted and diff lines, and a **small size meant for tool output inside a
Trace**.

```bash
pnpm dlx shadcn@latest add trace code-block --yes
```

Three facts worth knowing before you reach for them, all verified against the registry on 2026-10-17
rather than read off the changelog:

- ⚠️ **`shadcn add --all` does not install them.** The index `--all` works from lists 61
  `registry:ui` items and these are not among them, though `shadcn add trace` resolves fine. The
  scaffold tops this up (`shadcn-mapping.md` §Scaffolding with shadcn); an **existing** project needs the line above
  run once.
- ⚠️ **They do not exist on the legacy styles.** 200 under every `base-*`, `radix-*` and `aria-*`
  namespace; **404** under `new-york` and `new-york-v4`. A project on the old style cannot add them
  by any command — `references/shadcn-styles.md`.
- `trace` needs only `collapsible`. **`code-block` is not dependency-free**: it pulls
  `use-highlighted-code` (also unindexed, arrives as a registry dependency), and that one adds
  **`shiki`** to `package.json` — the core build with the JavaScript regex engine (no wasm), thirteen
  languages loaded lazily, an unlisted language falling back to plain text. Verified in the registry
  JSON, 2026-10-19.
- **Syntax colours do not come from the DESIGN.md.** The highlighter (`lib/highlighter.tsx`, which
  the item writes into the project) hard-codes `github-light` / `github-dark` and switches on the
  `dark:` variant. If the DESIGN.md names code colours, that file is where they go; otherwise the
  GitHub palette is what ships.
- The running shimmer and the edge fades are utilities (`shimmer`, `scroll-fade-*`) from
  `shadcn/tailwind.css`, not from the items — present since at least shadcn 4.21.4. Our
  `globals.css` imports it (`shadcn-mapping.md`); a project that dropped the import gets a running
  line that does not shimmer, with no error.

**How to compose them.** Checked against `trace.tsx` and `code-block.tsx` in the `base-nova`
registry, 2026-10-19 (shadcn's own rules for this landed in their skill on 2026-10-14, PR #12307):

- **A line is a `TraceLine`; what it does is whatever wraps it.** The line itself renders a `<span>`
  — icon, title, an optional `TraceDescription` for a count, duration or diff stat, and `status` on
  the line. To make it expand, wrap it in `TraceCollapsibleTrigger` (which draws its own chevron) and
  give it a `TraceCollapsibleContent`; to make it link or open a sheet, put it *inside* an `<a>` or a
  `SheetTrigger`. Never the other way round — `asChild`/`render` onto the line turns the trigger into
  a span, and the keyboard loses it. `Trace` puts the focus ring on whatever wraps a line.
- **A tool row is a plain line until its output exists**, then a collapsible. A trigger with no
  content is a chevron that opens nothing.
- **One `Trace` per run of activity.** A text part ends the run; so does a pending approval, which is
  a prompt (an `Item` with Approve / Deny), not a row. A summary — "used 4 sources", a whole turn —
  is a collapsible whose content is another `Trace`; its own status and title are yours to derive
  from its children.
- **Status is the component's, not a class.** `running`, `error`, `pending` (a plan step not yet
  started), or nothing. `pending` already dims the line (`opacity-60` in the source), so an extra
  `opacity-*` dims it twice. Map the AI SDK's part states to these three yourself.
- **`Marker` is for notes and dividers between turns**, never for activity.
- **Output inside a row is `<CodeBlock size="sm">`** with `<CodeBlockContent wrap className="max-h-64">`,
  so a long log scrolls inside the row. Errors are `variant="destructive"` on the block, not a
  recoloured one. Diff lines are `CodeBlockLine` with `added` / `removed` / `highlighted`.
  `CodeBlockCopyButton` takes the text as `value`. Tool output is passed as a string, never
  highlighted; source code goes through `useHighlightedCode(code, lang)`, or `await
  highlightCode(code, lang)` in a Server Component.
- **Any hand-rolled `<pre>` for output, or a `Collapsible` labelled "Thinking…", is one of these two
  components written by hand** — the same rule as every other primitive (`references/contracts.md`).

**Where the compositions live.** The 21 **AI Elements** patterns — Chat, Prompt Input, Reasoning,
Tool, Plan, Subagent, Terminal, Test Results, Confirmation and the rest — are shadcn's own as of
2026-10-14, built on these blocks, with **no package and no registry item**. Take one by handing the
agent its markdown page: `https://ui.shadcn.com/docs/ai-elements/<base>/<pattern>.md`, with `<base>`
matching `stack.ui_base` (`base`, `radix`, `aria`). The verdict and what is still unresolved — the
adapter between eve's event stream and whatever shape these patterns expect — are in
`eve-agent/references/ai-elements.md`.

## 2. typeset (shadcn, July 2026) — for RENDERED markdown/HTML

`shadcn/typeset` is a **single CSS file that lives in your project** (no package, no
config layer). It styles rendered markdown/HTML consistently via three variables
(`--typeset-leading`, `--typeset-size`, `--typeset-flow`) and element rules
(`.typeset h1/strong/code/pre/ul/a…`). Add it to `globals.css` (or `packages/ui`'s
`globals.css`), **tuned to the project's DESIGN.md tokens** (link color, code surface,
mono font — don't ship the generic defaults). Create context variants as needed
(`.typeset-chat` tighter for bubbles, `.typeset-docs` roomier for a docs page).

Wrap rendered content: `<div className="typeset">{renderedHtml}</div>`.

**Canonical structure (field-verified — copy this into `globals.css`, then retune colors
to DESIGN.md).** Two non-obvious details that matter: use `:where(...)` so the rules have
**zero specificity** (Tailwind utilities always win), and apply **only `margin-block-start`**
(never `margin-block-end`) so streaming markdown doesn't reflow as blocks append. Opt out
with `.not-typeset`.

```css
.typeset {
  --typeset-font-body: inherit; --typeset-font-heading: var(--font-heading, inherit);
  --typeset-font-mono: var(--font-mono, ui-monospace, monospace);
  --typeset-size: 1em; --typeset-leading: 1.75; --typeset-flow: 1.25em;
  font-size: var(--typeset-size); line-height: var(--typeset-leading); font-family: var(--typeset-font-body);
}
.typeset :where(h1,h2,h3,h4,h5,h6):not(.not-typeset) { font-family: var(--typeset-font-heading); font-weight: 600; line-height: 1.25; margin-block-start: var(--typeset-flow); }
.typeset :where(p,ul,ol,blockquote,table,pre,hr):not(.not-typeset) { margin-block-start: var(--typeset-flow); }
.typeset :where(ul,ol):not(.not-typeset) { padding-inline-start: 1.5em; }
.typeset :where(ul):not(.not-typeset) { list-style: disc; }
.typeset :where(ol):not(.not-typeset) { list-style: decimal; }
.typeset :where(a):not(.not-typeset) { text-decoration: underline; text-underline-offset: 2px; }
.typeset :where(code):not(.not-typeset) { font-family: var(--typeset-font-mono); font-size: .875em; background: var(--muted); padding: .125em .375em; border-radius: var(--radius-sm); }
.typeset :where(pre):not(.not-typeset) { font-family: var(--typeset-font-mono); background: var(--muted); padding: 1em; border-radius: var(--radius-lg); overflow-x: auto; }
.typeset :where(pre code):not(.not-typeset) { background: transparent; padding: 0; }
.typeset :where(table):not(.not-typeset) { width: 100%; border-collapse: collapse; font-size: .9em; }
.typeset :where(th,td):not(.not-typeset) { border: 1px solid var(--border); padding: .5em .75em; text-align: start; }
.typeset :where(> *:first-child):not(.not-typeset) { margin-block-start: 0; }
.typeset-chat { --typeset-flow: 1em; --typeset-leading: 1.6; }
.typeset-docs { --typeset-size: 15px; --typeset-flow: 1.5em; }
```

### Sending attachments (the composer side)

The `attachment` family renders **inbound** files; to let the user **send** them, wire the
composer: a file `<input hidden>` behind a `Paperclip` button, pending files previewed as
`Attachment` chips (with `AttachmentAction` to remove), and on submit build the send payload.
Keep this in ONE shared `ChatComposer` that both/all chats use.

For AI-SDK / eve, `send({ message })` accepts `UserContent = string | Array<TextPart |
ImagePart | FilePart>`. Read each file with `FileReader.readAsDataURL` and send the file part
as **the full data URL string** in `data`:

```ts
{ type: "file", data: file_dataURL, mediaType: file.type, filename: file.name }
```

**Field-verified, both directions matter:** send the *full data URL* (`data:<mime>;base64,…`),
NOT the stripped raw base64 — with eve/AI-Gateway the raw-base64 form is silently NOT
forwarded to the model as an image (the model replies "no image"), while the data URL works
(the model sees it). Cap size (~8MB) and treat inline data URLs as the *groundwork* form —
fine for images and small files; for large/persistent files, upload to blob storage and send
the remote URL instead. `FilePart.data` also accepts a bare `URL` for that case.

Import the `UserContent` type from `ai` (add `ai` as a direct dep if the app doesn't have it;
it's usually already transitive via the agent SDK).

## 3. The catch — typeset needs a RENDERER

typeset styles **rendered** markdown. Feeding it a raw markdown string with
`whitespace-pre-wrap` leaves `**bold**` and `- lists` **literal** — the markdown leaks.
So pair typeset with a markdown renderer. The ecosystem standard for AI output is
**streamdown** (Vercel — a streaming-safe drop-in for react-markdown that survives
incomplete markdown mid-stream):

```bash
pnpm add streamdown
```

Wrap it once in a shared component so it's the single standard, and let typeset own the
typography:

```tsx
// components/shared/chat/agent-markdown.tsx
"use client"
import { Streamdown } from "streamdown"
import "streamdown/styles.css"

export function AgentMarkdown({ children, compact = false }: { children: string; compact?: boolean }) {
  return (
    <div className={compact ? "typeset typeset-chat" : "typeset"}>
      <Streamdown parseIncompleteMarkdown>{children}</Streamdown>
    </div>
  )
}
```

Use `AgentMarkdown` for EVERY agent/markdown surface (chat bubbles, a description panel,
notes). Never render agent markdown as `whitespace-pre-wrap` plain text — it's the #1
"looks unfinished" tell. `parseIncompleteMarkdown` is what makes streaming look clean.

## Anti-patterns (do not produce)

- ❌ Hand-rolled chat with `div` bubbles + `useRef` autoscroll when the chat primitives exist.
- ❌ `whitespace-pre-wrap` on model markdown output (bold/lists/code render as literal syntax).
- ❌ A spinner for "assistant is thinking" — use `<Marker>` with the `shimmer` utility.
- ❌ Copying the primitives into `apps/web/components/ui/` in a monorepo — they belong in
  the shared `packages/ui` (`@workspace/ui`), imported by every app.
- ❌ Re-styling typeset per-page with ad-hoc Tailwind — add a `.typeset-<context>` variant instead.
- ❌ Using only `MessageScroller` + `Bubble` and skipping `MessageAvatar` / `Attachment` /
  `Marker` — that's a partial anatomy. Use the whole kit where the data supports it.

## Prototyping a chat before a backend exists — `createChat`

`@shadcn/helpers` (npm, subpaths `./ai-sdk` + `./tanstack-ai`) exports **`createChat`** — a
builder for **scripted, fake** conversations:
`createChat().user("…").sleep(800).assistant(({ writer }) => { writer.reasoning("…"); writer.tool("getX",{…}).sleep(1200).output({…}); writer.text("…") })`.
Use it to drive a **demo/showcase** chat — a landing-page "watch the agent work" section,
Storybook, a test — through the SAME primitives above, with no tokens and no backend. It is
NOT a source of generic utilities (`cn`, hooks — see `shadcn-mapping.md`); it is the
demo-data counterpart to the chat components. In a real app the messages come from the
backend hook (`useChat`, `useEveAgent`, …), not `createChat`.

**You can script an approval, too** ([§Human in the loop](https://ui.shadcn.com/docs/helpers/ai-sdk#human-in-the-loop)) —
worth knowing, because a paused-for-approval turn is the hardest chat state to build without a
backend: you need a turn that stops mid-flight, a card, and a resume.

```tsx
chat.assistant(({ writer }) => {
  writer.text("That will archive 3 drafts. I need your approval.")
  writer.tool("archiveDrafts", { input: { count: 3 }, needsApproval: true, output: { archived: 3 } })
})
```

Client side it is plain AI SDK: `useChat` exposes `addToolApprovalResponse({ id: part.approval.id,
approved: true })`, and the turn resumes when `sendAutomaticallyWhen` includes
`lastAssistantMessageIsCompleteWithApprovalResponses` (from `ai`). The continuation streams as a
**new step of the same paused assistant message**, so the UI keeps one message and grows it —
build the renderer for that shape, not for a second bubble.

⚠️ **This prototypes the approval, it does not port to eve.** On an eve-backed app the approval is an
`input.requested` / `authorization.required` event on eve's stream, answered with `respond(…)` — see
`eve-agent/references/ai-elements.md`. Same UI, different plumbing: keep the components, swap the
wiring when the agent lands. Don't leave `addToolApprovalResponse` in an eve app, where it has nothing
to answer and the tool silently never resumes.
