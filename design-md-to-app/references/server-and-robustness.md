# Server actions and the robustness files

Steps 4.7 and 4.8 of `SKILL.md`. Read it before writing those files.

## Step 4.7 — Server actions scaffold

Scaffold **at least one** server-action file at `lib/server/<domain>.ts` so the next developer (or skill) has a referenceable pattern to copy. Pick the domain from the PRD's most-prominent user story (for Notarius: `practices.ts`; for an e-commerce: `orders.ts`; for a CRM: `contacts.ts`).

#### Install dependencies

```bash
pnpm add zod
```

#### File template

The scaffold must include:

1. `"use server";` directive at the top.
2. A typed `ActionResult<T>` discriminated union returned by every action — never throw across the server boundary.
3. Zod schemas for input validation (one per action), grouped at the top of the file.
4. A `flattenZod()` helper that converts `z.ZodError` into `{ message, fieldErrors }` for form-friendly responses.
5. 2–3 actions covering the verb spread the user is most likely to need:
   - **Create**: validate input → insert → `revalidatePath(<list-route>)` → return `{ ok: true, data: { id } }`.
   - **Update**: validate input → update by id → `revalidatePath` for both list and detail → return.
   - **Archive / soft-delete**: prefer over hard delete; same shape.
6. A `getCurrentTenantId()` helper stub that throws "not yet wired — implement after `module-add auth` runs" — leaves a clear TODO without lying about authorization.
7. A comment block at the top documenting the convention (return shape, throw policy, revalidatePath usage, tenant scoping).

A reference implementation lives at `references/server-action.template.ts` — copy-and-rename. The template is wired to the Drizzle schema produced by `module-add db`.

#### Why this is mandatory

Server actions are the load-bearing connection between forms and the database. Without a reference file, every developer invents their own return shape, error handling, and validation pattern. A single scaffolded file pins the convention for the whole project.

## Step 4.8 — Robustness scaffold

Five tiny files that make the difference between "demo-grade scaffold" and "senior fullstack scaffold". Every project gets them — they take ~3 minutes to write and prevent entire categories of production incidents.

Write each file from its template under `references/`:

| File | Template | Why it matters |
|---|---|---|
| `app/global-error.tsx` | `references/global-error.template.tsx` | The boundary for an error thrown by the root layout itself, which `error.tsx` cannot catch: it renders its own `<html>`/`<body>`, plain and self-contained: inline styles and a raw `<button>` on purpose, since the stylesheet or the components may be what failed, and the design-system lint exempts this one file. `module-add observability` adds the report to the tracker. |
| `app/error.tsx` (`app/[locale]/error.tsx` with i18n routing, inside the intl provider) | `references/error.template.tsx` | Root error boundary. Without it, a single uncaught render error blanks the whole app to a Next default page that leaks `error.message` to the user. The template scrubs the message, shows a clean fallback with `reset()`, and surfaces `digest` for log lookup. |
| `app/loading.tsx` | `references/loading.template.tsx` | Streaming-RSC suspense fallback. Without it, navigating to a route that does any async work hangs on a blank page until the server finishes. The template uses shadcn `<Skeleton>` to render a content-shaped placeholder — a **placeholder shape** until the route has real data: then size it to the loaded UI with `references/skeleton-audit.md` (measure, rebuild, re-measure; CLS ≤ 0.05). |
| `lib/env.ts` | `references/env.template.ts` | Zod-validated environment at boot. Without it, a missing `DATABASE_URL` only blows up the first time a request hits the DB layer — often in production, never in dev. The template fails fast with a clear message at module-eval time. **Import `env` from this file** instead of reading `process.env` ad hoc. |
| `lib/queries/<domain>.ts` | `references/queries.template.ts` | Counterpart to `lib/server/<domain>.ts`. **Reads** live here (called from RSC), **mutations** live in `lib/server/`. Keeps the boundary clean — read-from-anywhere, mutate-only-from-actions. |
| `next.config.ts` | `references/next-config.template.ts` | Security headers (CSP, X-Frame-Options DENY, X-Content-Type-Options nosniff, Referrer-Policy strict-origin-when-cross-origin, Permissions-Policy minimal, HSTS). Default Next config has none of these. The template ships sane defaults; the user tightens CSP later if they introduce inline scripts. |

These are **not optional** in dev-flow mode. A scaffold without `app/error.tsx` is a scaffold that crashes loudly the first time a server action throws. A scaffold without `lib/env.ts` is a scaffold where missing secrets are discovered in production.

#### Wiring notes

- `lib/env.ts` should be imported by `lib/db/index.ts`, `lib/auth.ts`, and any other module that reads env. The `module-add db` and `module-add auth` references already produce code that reads `process.env.DATABASE_URL` — when this skill runs **before** those, they pick up `env.DATABASE_URL` automatically; when they run after, do a quick pass on the existing files to swap `process.env.X` → `env.X`.
- `next.config.ts` may already exist (Next scaffolds it). **Merge** the security headers block into the existing config — don't overwrite settings the user/scaffold has already chosen.
- **Next 16.3 (stable, 2026-08-03) — scaffold on `next@latest`.** Most of 16.3 is zero-config (dev memory, build cache, native Node streams, TS 7 type-checking) and needs no decision. **Instant navigation is opt-in in Next and on in a new app**: `create-next-app` 16.5.3 writes `cacheComponents: true` + `partialPrefetching: true` in `next.config.ts` without asking (measured 2026-12-30). So the user sees it as a line of the configuration they confirm at Step 4 (`stack.instant_navigation`), not as a second question. On → keep both lines when you merge the template, and remember that Cache Components turns on navigation validation in dev (`validationLevel: 'warning'`), which is a feature, not noise. Off → remove both lines. Don't switch an *existing* app silently: route to the official [migration guide](https://nextjs.org/docs/app/guides/migrating-to-cache-components). Details in `data-fetching/SKILL.md` §Instant Navigations.
- The `lib/queries/` folder is created empty alongside `lib/server/` in Step 4.4. The queries template is dropped in for the same domain as the server action template (e.g., `lib/queries/practices.ts` next to `lib/server/practices.ts`).
