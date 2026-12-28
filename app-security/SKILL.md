---
name: app-security
description: 'Check whether an app''s own code can be attacked — vulnerable dependencies, secrets in code and git history, Next.js authorization gaps (Server Actions and routes with no session check, queries by id with no owner filter — IDOR), data over-exposure. Four levels: scan and review before shipping; a quick read of every pull request with code in it, followed by a light review when it has a doubt, and at night on what landed; only on request, a full audit by many agents, or Strix attacking a disposable copy. The fifth pre-deploy gate, beside compliance-audit, vercel-doctor, shadscan and launch-audit; reports and routes. Triggers: "security review", "è sicura l''app?", "controllo di sicurezza prima del deploy", "IDOR", "secrets in the repo", "pentest", "audit di sicurezza completo". Not for: GDPR and legal (compliance-audit), UI quality (shadscan), cost (vercel-doctor), launch readiness (launch-audit), whether a diff does what was asked (spec-review), third-party registry code (registry-intake).'
---

# app-security — can this code be attacked?

The fifth pre-deploy gate. The other four ask different questions, and none of them asks this one:

| Gate | Question |
|---|---|
| `compliance-audit` | is it legal? |
| `vercel-doctor` | what will it cost? |
| `shadscan` | is the UI complete and accessible? |
| `launch-audit` | can a stranger find it, trust it and buy from it? |
| **`app-security`** | **can someone use it to read or change what is not theirs?** |

No gate replaces another. A product can pass all four others with every Server Action open to anyone who
sends a POST.

## Four levels

| Level | What | When |
|---|---|---|
| **1. Base** | A **scan** (`scripts/scan_security.py`: dependencies, secrets, static analysis, our own Next.js checks; it calls OSV-Scanner or `pnpm audit` / `npm audit`, gitleaks and Semgrep when installed), then a **review**: you read the code with `references/review.md`, every flagged file and **every** Server Action and mutating route | before shipping, and after material changes |
| **2. Light review** | two small agents read the change, about ten seconds; on a doubt one read-only agent reviews it, a minute or so — `references/change-review.md` | **by itself, and it holds the merge**: the quick read on every pull request that changes code, the review when that has a doubt, while the CI runs. At night on what landed, only where the user said yes to that job — `references/unattended.md` |
| **3. Full audit** | dozens of agents read every file, a second check on every finding; no code runs — `references/full-audit.md` | **only when the user asks, after a yes to its time and cost, each time** |
| **4. Strix** | real attacks on a disposable copy of the running app, with invented data — `references/dynamic.md`, `references/test-environment.md` | **only when the user asks, after a yes to its time and cost, each time.** Never production |

Levels 2 and 3 use Cloudflare's security-audit skill, from a pinned copy. No gate, schedule or unattended run ever starts
3 or 4.

**Every one of them is announced in the chat**: when it starts, which one, on what, why and how long it should take; when it
ends, the result and how long it took. The user watches for slowdowns this way, so a review that found nothing is
announced too. Without a measure to go by, say so instead of guessing. With no chat open, `change-review.md` §Noticing a
slow one says where it goes.

**Before an important release** (the first public one, payments or personal data that are new, an app handed to a client)
remind the user once, in two lines, that levels 3 and 4 exist, with their time and cost for this project: `advise.cjs`
gives the audit's for free, `dynamic.md` §6 has what is known of Strix's. Offer, never start.

## Run

1. **Scan.**

   ```bash
   python3 <skills>/app-security/scripts/scan_security.py <project-root>          # the report
   python3 <skills>/app-security/scripts/scan_security.py <project-root> --json   # for the agent
   ```

   It finds the app at the root and in `apps/*` and `packages/*` of a monorepo. Each check reports
   **found**, **ok**, **not checked**, or **not applicable** (the Next.js checks on an Expo app). A missing tool, no network, a timeout or output that does not
   parse is *not checked*, never ok, and the report never calls a project clean. A secret found in git
   history comes first: it must be **rotated**, because deleting the file leaves it in every clone.

2. **Missing tools: propose, ask, never install alone.** The report prints the command for each one
   (`brew install osv-scanner`, `brew install gitleaks`, `pipx install semgrep`). Ask the user once for
   all of them. Without them the scan still runs our own checks and the dependency fallback (`pnpm audit`
   / `npm audit`, which need the network), and says what it could not look at. Semgrep downloads its
   rules at run time: their licence forbids shipping them, so this skill never contains one.

3. **Review.** The Next.js checks are **heuristics, and say so**: a regex cannot follow a helper across
   files. Open every flagged file and read it with `references/review.md`. Then read every exported
   Server Action and every `POST`/`PUT`/`PATCH`/`DELETE` handler, flagged or not, because the dangerous
   case — a session check that does not check *ownership* — passes every check here. A finding goes in
   the report only after you have read the code that makes it real.

   On a large project, read in this order: actions and routes that write; queries by id; what reaches
   `"use client"` components; the rest.

4. **Levels 3 and 4, only on request.** Read `references/full-audit.md` or `references/dynamic.md` before anything else:
   each begins with what to tell the user, and waits for a yes given for that run.

5. **Report, then route.** One list, most severe first: secrets in history, then proven exploits, then
   authorization, then the rest. Each finding names the file and line, why it is real (what you read),
   and who fixes it:

   | Finding | Routed to |
   |---|---|
   | an action or route with no session or ownership check | `module-add auth` for the helper; the code owner for the call |
   | a query by id with no owner filter, a raw row returned | the code owner, with the fix from `review.md` |
   | a secret in the code, in history or in a public variable | **the user**: rotate first, then move it to the environment |
   | no security headers or CSP | `vercel-deploy` (headers in `next.config.ts`) |
   | a vulnerable dependency | the user: upgrade, or record why not |
   | a third-party component | `registry-intake` |
   | a hole confirmed by levels 2, 3 or 4 in code already merged | `bug-triage`, one report each with `file --security` |

   This skill proposes fixes and does not apply them silently. Apply one when the user says so, and
   re-run the scan afterwards.

6. **Record** the `security` block by editing `.workflow/meta.json` directly, as `launch-audit` does with its own
   block, then append the run with `dev-flow/scripts/update_meta.py <root> append-history --skill app-security`.
   **Never bump `phase`, never block the deploy.** A risk the user decides to keep goes in
   `findings.accepted` with **their** reason, so the next run does not raise it again as new:

   ```json
   "security": {
     "last_run_at": "<ISO-8601 UTC>",
     "tools": { "deps": "osv-scanner", "secrets": "not-run", "static": "not-run" },
     "findings": { "open": 3, "fixed": 5, "accepted": [{ "check": "public-env-secret", "reason": "…" }] },
     "dynamic": null
   }
   ```

## A project's own session helpers

The scan accepts a call to `getSession`, `getCurrentUserId`, `getCurrentTenantId`, `requireUser`,
`verifySession` or `auth(` inside the body as a session check. A project with its own helper declares it
once, and the scan reads it:

```json
"stack_config": { "security_session_calls": ["requireMember", "withOrg"] }
```

Only a **bare call** counts: a helper named in a comment does not, and neither does a method of the same name
(`db.update(` is not a helper called `update`). A function of the project that itself takes the session counts as
a session check too, but only in a file that **imports** it, or in the file that defines it; a local function
with the same name shadows it.

## Expo and eve

- **Expo.** The Next.js checks do not apply and are skipped (the scan detects Expo from `app.json`, `app.config.*`, or `expo` without `next` in `package.json`). The
  dependency and secret scans apply in full, and so does the mobile part of `review.md`: tokens in
  `expo-secure-store`, never in AsyncStorage, and nothing secret in `EXPO_PUBLIC_`, which ships in plain
  text inside the app bundle.
- **eve agents.** The agent's own defenses — identity taken from the channel, approvals on every side
  effect, guards — are `eve-agent`'s (`eve-agent/references/eve-patterns.md` §1–2). Here, check only that
  the tools an agent calls reach data through the same owner-scoped access layer as the app.

## Relationship to other skills

- **`vercel-deploy`** keeps the Next.js version floor against known CVEs: that is about the version, not
  the code, and this skill points to it rather than repeating it.
- **`module-add auth`** owns the session helpers (`lib/auth-server.ts`). This skill checks that they are
  called, and that ownership is checked as well.
- **`registry-intake`** owns third-party component code. A finding inside `vendor/registry/` goes there.
- **An agent skill from outside is `registry-intake`'s too**, before it is installed and before every update: *Before a
  skill is installed* there runs Nvidia's SkillSpector, our own rules and a reader without tools. When the project has
  skills that dev-flow did not bring, run its `check` and say in the report which nobody approved. It knows those
  installed with `npx skills`; one copied in by hand you find by looking at the skills folder.
- **`compliance-audit`** owns the law. A leaked personal record is a security finding here and a possible
  breach notification there; say both.
- **Claude Code's `/security-review`** also reads one branch's diff, in one tool only, and does not keep the time.
  Level 2 does the same job with any agent: do not run both.
- **`spec-review`** asks whether a change does what was asked. On a pull request run both, at the same time.
- **`bug-triage`** receives what is confirmed and decides severity; a hole in public code stays private there.

## Definition of done

- The scan ran, and every check that could not run is reported as not checked, with the install command.
- Every flagged file, and every Server Action and mutating route, was read with `review.md`.
- Every finding in the report names what made it real; rejected flags are dropped, with no padding.
- `meta.json#security` written, with the user's reason on every accepted risk; `history` appended;
  `phase` unchanged.
- Every review of levels 2, 3 and 4 was announced at its start and at its end, with the time it took.

## Reference files

- `references/review.md` — the checklist, ordered by OWASP Top 10:2025, with right and wrong examples.
- `references/change-review.md` — the quick read and the light review of a pull request: when, how, what to say, the project's choice.
- `references/unattended.md` — the nightly review of what landed on the integration branch.
- `references/dynamic.md` — the opt-in Strix level: authorization first, then how to run it.
- `references/test-environment.md` — the disposable copy that Strix attacks, and its deletion.
- `references/full-audit.md` — the full audit on request: the estimate, the question, the run, what stays private.
- `references/contracts.md` — the `.workflow/` dev-flow contract (vendored).
