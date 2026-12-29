# Companion skills and the form library

`SKILL.md` §Companion skills and §Form library. Read it when scaffolding `lib/forms/`, or to know which sibling
owns a kind of work.

## Companion skills (Next.js 16 App Router)

When scaffolding a Next.js project, the dev-flow set ships four sibling discipline skills that the orchestrator loads automatically alongside `design-md-to-app`:

- **`forms`** — `lib/forms/` shared toolkit (`useEditForm`, `useCreateForm`, `FormProvider`, `FormField`, `FormActions`, `mapFormError`) on top of either TanStack Form + Zod (default) or react-hook-form + Zod (opt-in via `meta.json#stack.forms`). Consumer code is identical; backend swap is invisible. Bans `useState` for field values, auto-save, inline `toast`, raw `useForm`.
- **`data-fetching`** — Read in async Server Components, mutate via Server Actions + `revalidatePath`/`revalidateTag`. Bans `useEffect`+fetch / `useState`+`useEffect`+`getX` in Client Components. Walks the migration ladder: Server Component → URL `searchParams` → `Promise<T>` + `use()` + `<Suspense>` → Route Handler + SWR (last resort).
- **`state-discipline`** — Eight-rung ladder for "should I `useState` here?". Derive, URL, lift, query lib, event handler, `key` to reset, `useMountEffect` for one-time external sync, then `useState`. Bans bare `useEffect` (lint-enforced).
- **`transitions`** — One tokenized motion system (`lib/motion/`): cheapest-tier-first (Tailwind + `tw-animate-css` → CSS keyframes → View Transitions → Motion), always with a `prefers-reduced-motion` fallback, tokens instead of magic-number durations/easings. Sits above `module-add motion`.

The four are installed by `./install.sh` together with `design-md-to-app` — no extra step. Their source lives in this repo at `forms/`, `data-fetching/`, `state-discipline/`, `transitions/`. The first three are adapted (with attribution) from `lusentis/next-skills`; `transitions` is our own (inspired by transitions.dev). All are tailored to the dev-flow contract (`meta.json#stack` reads + history append + refusal on framework/version mismatch).

## Form library — TanStack Form vs react-hook-form

Read `meta.json#stack.forms`:

- `"tanstack-form"` (default): scaffold `lib/forms/` with the TanStack Form toolkit (`useEditForm`, `useCreateForm`, `FormProvider`, `FormField`, `FormActions`, `mapFormError`). Install deps: `@tanstack/react-form`, `zod` >= 4.
- `"react-hook-form"` (opt-in): scaffold `lib/forms/` with the RHF equivalent (same hook + component names; `useForm` + `useFormContext` + `Controller` from `react-hook-form` underneath, plus the same `FormField` / `FormActions` / `mapFormError` surface so consumers don't see a difference). Install deps: `react-hook-form`, `@hookform/resolvers`, `zod` >= 4.

Both share: explicit Save button gated by `canSave` (`isDirty && !isSubmitting`) for edit, or `!isSubmitting` alone for create — **never on `isValid`**, because disabling Save on an invalid form deletes the failed submit, which is the event that announces the error to a screen reader (`forms` §The Save button is not a validity light). Zod schema as validator, error mapping via `mapFormError`, no auto-save, no save-on-blur. The `forms` sibling skill (in-tree) owns the full toolkit + audit recipe — `design-md-to-app` only scaffolds the initial wiring at project bootstrap; subsequent form work routes through `forms`.

When `null`, ask the user which to install — default to TanStack Form.
