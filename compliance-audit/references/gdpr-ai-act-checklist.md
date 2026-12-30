# GDPR + EU AI Act checklist & remediation recipes

The 11 risks the skill audits, each with: **what it is**, **audit signals** (what to look for / what `scan.py` flags — verify in code before reporting), **safe-fix** (auto-apply, reversible), and **flag** (decision — never auto-decide). **Not legal advice.**

Severity guide: **H** = likely non-compliance or store rejection · **M** = gap that needs a control · **L** = hardening.

---

## R1 — DSAR: data export & erasure · Art. 15/17/20 (+ Apple 5.1.1(v) / Play) · H

**Audit signals:** auth/user tables exist (`user`/`session`/`account`, Supabase `auth.users`, Firebase Auth) but no route/function for **account export** or **account deletion**; sign-in/out only. Mobile with an account and no in-app delete = **store-rejection risk**, not just GDPR.
**Safe-fix:**
- Web: `lib/server/account.actions.ts` with `exportMyData()` (gathers all rows for the current tenant/user → JSON) and `deleteMyAccount()` (erasure **cascade** across the user's tables, `archivedAt`→hard-delete after grace, revoke sessions), both re-checking tenancy; a `/settings/privacy` UI (reuse `forms`).
- Mobile: a `deleteAccount()` in the auth lib (Supabase → server function `supabase.auth.admin.deleteUser` + row cleanup; Firebase → `user.delete()` + Firestore cleanup) + a settings entry.
- eve agent: add `export_memories(scope)` and `erase_all_memories(scope)` tools (both `approval: always()`, scope from `requireTenantCaller(ctx)`) so a DSAR is end-to-end, not per-key `forget`.
**Flag:** grace period / legal-hold exceptions; whether soft-deleted rows count as erased for your basis.

## R2 — Consent & cookies · Art. 6/7, ePrivacy · H

**Audit signals:** no cookie-consent banner / `lib/consent`; `next-themes` or analytics set cookies/localStorage before consent; sign-up/auth forms with no ToS/privacy checkbox; the `forms` audit A–J doesn't check consent.
**Safe-fix:** a `CookieConsentBanner` + `lib/consent.ts` gate that blocks non-essential cookies/scripts until consent (default-decline non-essential); a consent-field pattern in the sign-up form; `/legal/privacy` + `/legal/cookies` page stubs (with the caveat banner).
**Flag:** the **lawful basis** per processing purpose and the exact consent copy — legal wording is a decision, not a scaffold.

## R3 — International transfer & EU data residency · Art. 44+ · H (eve) / M

**Baseline first:** `stack.data_residency` and the register (`python3 dev-flow/scripts/data_residency.py check <root> --json`) — the audit verifies the code against the decision recorded at the stack decision (`dev-flow/references/eu-data-sovereignty.md`). An undecided residency is itself the finding. Known traps from that reference: Neon's only EU region is `aws-eu-central-1`; Supabase's generic "Europe" includes London and Zurich; Resend's EU region moves sending only; Sentry, Linear and Clerk keep account data in the US; Firebase Auth and Expo Push have no EU option; the AI Gateway `inferenceRegion` does not pin the gateway hop.
**Audit signals:** `stack.db="neon-drizzle"`/`supabase`/`firebase` with no EU-region marker; `DATABASE_URL` = generic `*.neon.tech`; Vercel default `iad1`; `stack.agent="eve"` → prompts routed through the AI Gateway to US LLM providers (Anthropic/OpenAI/Google); voice audio → US.
**Safe-fix:** a note in `docs/compliance/`, and the decision recorded where the contract keeps it — `stack.data_residency` via `data_residency.py decide`, never by hand; a data-minimization pass so prompts/logs carry no unnecessary PII.
**Flag:** *which* EU region to pick (Neon/Vercel/Supabase project region) and whether **SCCs / adequacy / a provider DPA** are in place — a contractual/product decision. Note: self-hosting the eve app runtime does **not** relocate the LLM inference call.

## R4 — Retention, TTL & PII-scrubbing · Art. 5(1)(e) · H (eve) / M

**Audit signals:** durable stores with no TTL/cleanup — eve event-log + persisted `events` (full transcripts = personal data), `auditLog` metadata, `session`/`verification` tables, soft-deleted rows never purged, TanStack Query `PersistQueryClientProvider` (whole cache to AsyncStorage) not cleared on sign-out, uploaded files, realtime payloads, voice transcripts.
**Safe-fix:** a documented retention policy (`docs/compliance/retention.md`); a cleanup/TTL **job stub** tied to the R1 erasure path; purge persisted caches on sign-out; a `lib/log.ts` redaction helper.
**Flag:** the retention **periods** per data class (a product/legal decision).

**eve ≥ 0.80.0 changed the transcript default, and the change runs in R4's favour.** Workflow
run-data retention now follows the session's resolved trace policy: a **private or unknown-audience
session outside development requests deletion of its durable payloads and streams when the run
ends** (Workflow's `experimental_retention: 0`), even with no trace destination installed; public
and development sessions keep the World's default. `experimental.workflow.retention` on the agent
overrides it (`0` always delete, `"default"` always keep). **Audit signals, in this order:** the eve
version (below 0.80.0 nothing is deleted by default — the old finding stands); an explicit
`retention: "default"` (transcripts kept — then the period must be documented); an
`audience: "public"` channel (kept by default). **Two limits to state in the report:** it is a
*request* the World honours — Vercel, Local and Postgres implement it, and a World that does not
recognise the value **keeps the data** (`@workflow/core` `start.d.ts`); and it does not touch
exported traces, memory stores or anything a tool persisted. A history read after deletion returns
`410 session_expired`, so a product feature that replays old sessions breaks under the default —
which is a product decision, not a compliance one.

**eve 1.20.0 documents its own limits (`docs/guides/deployment/data-storage-and-residency.md`, new
between 1.9.0 and 1.20.0, read 2026-12-18) — quote them in R1 and R4 instead of inferring.** *"No call
deletes a session's stored data on demand, or every session that belongs to one person"*: an erasure
request cannot be served by eve alone, so the R1 path must either rely on the run-data retention above
(private sessions already request deletion when the run ends) or record which sessions belong to whom
and end them. Session-timeout and workflow-tool runs follow the same retention as the session by **1.30.0** (read
2026-12-29; at 1.20.0 they always kept the World's default). What `0` never deletes is the run, step and
event **records**, whose attributes can include the session title. An idle session keeps its content until
it times out, 30 days by default;
memory survives session end and file memory is removed only through the model's `*__remove_memory`
tool or in the backend store; exported traces, channel messages and provider data are deleted at each
destination. The same page has an 8-step **single-region review** (function region — `iad1` by default
on Vercel —, Workflow world location, trace endpoint, direct model providers instead of the Gateway
string, sandbox `region`, memory store) — use it as the R3 checklist for an eve app. Since **eve 1.14.0**
AI Gateway transcripts are suppressed (`providerOptions.gateway.transcripts: false`) whenever the
resolved `tracePolicy` declines content, so a declined destination no longer leaves a copy at the Gateway.

⚠️ **A scrubber that exists is not a scrubber that works, and the failure is silent.** Where the
scrubbing is a *model* rather than a regex — an NER finding names, a classifier finding
special-category text — it can return zero findings on a document full of them and the endpoint
answers `200`. Measured on a real project: a BERT fine-tuned on Wikipedia found **no person at
all** across a 325-page bank statement, because a statement has no sentences to read. Nothing in
the code was broken; the model was out of domain, and the system reported success.

So when a project claims PII-scrubbing or redaction, **do not stop at "it is implemented"**:

- Ask what the model was **trained on**, and compare it with the documents the product actually
  ingests. Prose-trained NER against statements, tables, forms, registries and listings is the
  common mismatch, and it fails to nothing rather than to noise.
- Check the scrubber **pairs the model with checked rules** (codice fiscale control character,
  IBAN ISO 7064) and that the rules win every overlap — a model must not override a checksum.
- Check a **zero-finding result is surfaced**, not treated as a clean document. This is the single
  signal that separates "nothing to redact" from "the redactor could not read this".
- Look for a **token limit crossed silently**: a 512-position encoder handed a long document
  truncates and answers rather than raising, so everything past the first page is never examined.

Finding this needs a run against real documents, not a code read. Where `stack.monorepo.services`
has an ML service, say so in the report if nobody has ever measured it.

## R5 — AI transparency & synthetic content · AI Act Art. 50 · H

**Audit signals:** a chat/agent/voice surface (eve `useEveAgent`, `chat-and-typeset` primitives, `module-voice`) whose only "AI" signal is an avatar/`"Assistant"` label; no first-turn/persistent disclosure; TTS output not labeled as AI-generated.
**Safe-fix:** bake an explicit "you're interacting with an AI system" disclosure into `agent/instructions.md` **and** the chat UI (persistent header or first message); label synthetic voice output as AI-generated where the platform doesn't already.
**Flag:** none usually — this is a hard requirement; only the copy/placement is adjustable.

## R6 — High-risk classification & DPIA · AI Act Annex III; GDPR Art. 35 · M/H

**Audit signals:** the product's domain touches **credit/creditworthiness, employment/recruitment, access to essential services, education/exam scoring, biometric categorization, law enforcement, migration** (from PRD/PROJECT.md or the app's purpose), yet no DPIA / risk-management artifact exists.
**Safe-fix:** if high-risk is suspected, drop `docs/compliance/dpia-template.md` (a blank DPIA scaffold) — do **not** fill it in.
**Flag:** the classification itself and the full Annex III conformity duties (risk management, data governance, accuracy/robustness, technical documentation, conformity assessment) — a decision + likely external counsel.

## R7 — PII in logs · Art. 32 · M

**Audit signals:** `console.error(e)` / `console.log(<errorOrToken>)` on the server or in shipped RN code; raw backend error `detail`/`title` toasted to the client; realtime message payloads logged.
**Safe-fix:** a `lib/log.ts` (or RN equivalent) with a redaction step; replace raw `console.error(e)` with the scrubbing logger; strip PII from error text before it reaches a toast or a third-party sink.
**Flag:** none.

## R8 — Sub-processors & DPA · Art. 28 · M

**Audit signals:** third parties receiving personal data — LLM provider(s), Vercel (host/AI Gateway/Sandbox/Connect), Neon/Supabase/Firebase, Resend, Linear (via `scrum`), RevenueCat, Expo push relay — with no sub-processor register or DPA note.
**Safe-fix:** the register is `meta.json#compliance.sub_processors`, kept by every `module-add` through `data_residency.py add` and rendered to `docs/compliance/subprocessors.md`. Add the rows the code shows and the register lacks (same command); only for a project that predates the register, **generate `docs/compliance/subprocessors.md` from `meta.json#stack`** — one row per provider (service, data categories, region, DPA-link `TODO`). It's a standing customer-facing artifact, not one-time setup.
**Flag:** obtaining/verifying each DPA.

⚠️ **One sub-processor arrives through a single function call and no scan sees it: WebMCP.** On a
project with `stack.ui = "ui-sdk"`, `registerTools(agent, …)` publishes the page's components to the
agent built into the **visitor's** browser. `snapshot()` returns component labels and values, which on
a real screen is names, amounts and addresses — so the call sends personal data to whatever model that
browser runs, a processor the project never declared (**R3** as well, when that model is outside the
EU). The code looks like one line of setup. Check `meta.json#stack.ui`, then the PRD's §Agent
authority for whether the browser's agent was allowed at all; `data-agent-hidden` on the regions that
must not leave is a mitigation, not the decision.

## R9 — Special-category data · Art. 9 · M/H

**Audit signals:** an agent/memory or forms that can collect health, religion, political opinion, sexual orientation, union membership, biometric/genetic, racial/ethnic data (eve memory guardrail lists only secrets; voice = biometric-adjacent).
**Safe-fix:** extend the eve memory guardrail to refuse Art. 9 data unless an explicit-consent flow exists; treat voice as potentially biometric.
**Flag:** the Art. 9(2) legal basis + explicit-consent implementation.

## R10 — Memory & manipulation · AI Act Art. 5 · M

**Audit signals:** durable per-user memory/personalization used (or usable) to build behavior-scoring or engagement-optimizing features against the user's interest.
**Safe-fix:** add a guardrail line to the memory instructions: "memory is for user-requested continuity, not for behavior-scoring or manipulative personalization."
**Flag:** product review of any personalization that steers user behavior.

---

## R11 — Client analytics before consent · Art. 6/7 + ePrivacy · H

**Audit signals:** an analytics SDK initialised in the browser with its default persistence (cookies or
localStorage) — today `posthog.init(` — in a file that neither sets `cookieless_mode` nor reads the consent gate.
Judged **per init file**: a consent banner elsewhere in the project does not make that init wait. Heuristic: a gate
written another way (a wrapper that only calls `init` after consent) is a false positive; read the init before
reporting. Not concerned: Vercel Web Analytics (cookieless), OpenPanel (cookieless), the product level of
`module-add analytics` (server-side, keyed by the authenticated user).
**Safe-fix:** `cookieless_mode: "on_reject"` (nothing captured or stored before the choice), then
`opt_in_capturing()` and `identify()` only behind `lib/consent.ts`; on Expo, `defaultOptIn: false` and `optIn()` on
consent (`module-add/references/module-analytics.md`, `rn-module-add/references/module-analytics.md`).
Comments are ignored when looking for the gate, so a `// TODO consent` does not count as one; a gate written as plain
code is still recognised by name only, so read the file.
**Flag:** whether identified analytics of logged-in users needs consent at all is a DPO's call.

---

## R12 — Subscription cancellation · §312k BGB / ROSCA · H where consumers pay

**Why it is here at all:** we ship the mechanism and never check it. `module-add payments` wires the
**Stripe Customer Portal**, which is a compliant self-serve cancellation — so a project that took the
default is usually fine *by accident*. A project that built its own billing UI, gated cancellation behind
a support email, or dropped the portal link from the account page has a **legal** defect, and until
2026-11-11 nothing in this suite looked.

**Audit signals:** a paid subscription sold to consumers (`stack.payments` set and the product is not
B2B-only) **and** any of: no cancellation entry point in the authenticated UI; cancellation only by email,
chat or phone; a cancel flow that requires more steps than the sign-up did; a confirmation step offering
a discount, a pause or an alternative instead of confirming; a renewal that is not announced.

**The rule, where it is actually binding** — read 2026-11-11, from law-firm and trade-association
commentary, **not** from the primary texts; confirm against the statute and the judgment before relying on
either line:

| | Status |
|---|---|
| **Germany, §312k BGB** | **In force since July 2022.** A paid continuing-obligation contract concluded online needs a cancellation button. B2B-only contracts are out of scope. **BGH 16 July 2026 (I ZR 200/25): the confirmation page may contain only what §312k provides** — no alternatives, no "pause instead?" offers. Get it wrong and the consumer may terminate **at any time, with no notice period**, plus the usual Abmahnung and injunction exposure. ⚠️ **Open:** a BGH hearing on whether a login may stand in front of the button was listed for November 2026; outcome not published in the sources read. |
| **United States** | 🔴 **The "click-to-cancel" rule is not in force.** The 2024 amendments to the Negative Option Rule were **vacated by the Eighth Circuit on 8 July 2025** on procedural grounds, the FTC recodified the pre-2024 rule (February 2026) and opened an ANPRM (March 2026). **ROSCA still applies and the FTC still enforces cancellation practices under it**, and state auto-renewal laws are unaffected. So "the rule was struck down" is not a defence. |

**Safe-fix:** keep the Stripe Customer Portal and link it from the account page, one click from signed-in,
with no extra gate; make the confirmation step confirm and nothing else.
**Flag:** which jurisdictions the product actually sells to, the notice period, and the wording — this row
tells an audit where to look, it is not legal advice and the dates above are already ageing.

## Cross-cutting notes

- **Accounts open to anybody, and no minimum age.** `minors` missing from `compliance.data_categories` proves nothing if anybody can sign up. Read `stack_config.choices.minimum-age`
  and the sign-up form: report a missing or `open` answer, and an age that the PRD states and the form never asks for. **Flag:** which age applies, counsel's call
  (`dev-flow/references/eu-data-sovereignty.md` §The minimum age).
- **Credit where due — don't over-report.** Strong controls already common in dev-flow projects: fail-closed auth, tenant isolation, per-tenant encrypted secrets, RLS, security headers, secure-store, eve approval/HITL (Art. 14 oversight), eve durable event log (Art. 12 traceability). Report these as *satisfied*, not as gaps. ⚠️ **Credit eve approvals only at eve ≥ 1.7.0 when an approval-gated tool also needs a connection sign-in**: below it, a call that paused for the sign-in resumed *without* the approval its policy required (eve #7022, a Bug Fixes line). Read the pin in `meta.json#stack_config.eve_version`; below 1.7.0 with such a tool, it is a finding (H, Art. 14), not a satisfied control. Source: `eve-agent/references/eve-conventions.md` §approval.
- **An eve agent on Vercel exports trace *metadata* by default, and conversation *content* only if a channel says `audience: "public"`.** Both halves matter and the second is the finding. The `agent-runs` destination is seeded whenever `VERCEL_ENV` is `preview` or `production`, with no file in the project — so Vercel is a processor of **agent telemetry** on every deployed eve agent, which is an **R8** row (`dev-flow/references/eu-data-sovereignty.md` §4.9) even when no conversation content moves. Content is a separate question decided upstream of the destination: the process-wide `tracePolicy` default records inputs and outputs only when `audience === "public"` or `environment === "development"`, and the eve channel classifies anonymous callers as `unknown` and `user`/`service`/`runtime` principals as `private`. **`public` is never inferred — it is written by hand.** **Audit signal, in this order:** grep the channels for `audience: "public"`, then for an explicit `tracePolicy`, then for `recordInputs`/`recordOutputs: true`; only if one of those is present is conversation content leaving, and then it is **R7** as well — and note a `lib/log.ts` scrubber does not touch the trace path, so "logs are scrubbed" is not an answer to it. **R3**: no region selector is documented and beta retention is 30 days on every plan. **Safe-fix** (only where content is actually captured): `agent/instrumentation/agent-runs.ts` default-exporting `agentRuns({ exportPolicy: { span: () => ({ redact: true, inputs: true, outputs: true }) } })`, or `disableInstrumentation()`. ⚠️ **Corrected 2026-10-04**: the first version of this note said content was exported by default and told auditors to look for a missing instrumentation file. It was wrong on both counts — eve's default is content-free in preview and production, and the file's absence is not a finding. A checklist that reports a leak where there is none gets ignored where there is one.
- ⚠️ **Tenant isolation is not person isolation, and an eve agent in a shared channel is where the two come apart.** Since eve 0.71 a **task has no owner**: tasks belong to the session's open turn, not to the caller that started them, and eve states that it does not check which caller started one. In a session several people share — a Slack thread, a Teams channel, a shared inbox — the model working for one person can read, continue or cancel a task another person started, and a continued resumable (`serve`) task **keeps the state its body built for the earlier caller** while running under the new caller's auth. Under Art. 5(1)(f) and Art. 32 that is a confidentiality finding *inside* a correctly isolated tenant, so a project that passes every tenancy check can still fail here. **Audit signal:** `stack.agent="eve"` plus a multi-person channel plus any `serve` tool or agent tool that caches per-person data. **Fix:** key that data on the principal and enforce per-person access inside the tool body — `eve-agent/references/eve-concepts.md` §Tasks and `eve-patterns.md` §1. Do **not** list "tenant isolation" as satisfied for a shared-channel agent without having read the task bodies. **Related, and fixed upstream in eve 0.78.0:** before it, a call approved by *another* person ran with the **approver's** identity and credentials, so a requester could get a tool to act with access they lack. From 0.78.0 an approved call always runs as the requester; a tool that deliberately uses the approver's access reads `ctx.approval.responder.getToken(…)` (0.79.1). **Audit signal:** eve below 0.78.0 plus a multi-person channel plus approval-gated tools → privilege-escalation finding (Art. 32), fixed by the upgrade; on ≥ 0.79.1, grep for `approval.responder` and check each use is intended.
- **Reuse, don't reinvent:** where `module-add` (auth/db/email/storage), `forms`, `design-md-to-app`, or `rn-module-add` own the surface, invoke/extend them for the fix instead of hand-rolling.
- **For `stack.agent = "eve"` projects, two eve recipes are the safe-fix** (`eve-agent/references/eve-patterns.md`): the **audit-hook** (#5) is Art. 12 traceability + the R7-safe way to record agent activity (store event *shape*/ids, not PII payloads); the **read-vs-egress data boundary** (#6) is the concrete control for R3 (no customer text in third-party/LLM calls), R7 (nothing sensitive logged) and R4 (nothing from a record into the sandbox `/workspace`). When auditing an eve agent, check these exist before flagging R3/R7.
- **Every generated artifact** (report, subprocessors, retention, DPIA, privacy pages) carries the **"not legal advice — DPO/counsel must confirm"** caveat.
