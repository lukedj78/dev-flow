# write-tests → state models (TLA-ts, web **and** mobile)

**Status: opt-in, for a few flows only.** Nothing routes here by default and `stack.test` does not
gain a layer. Reach for it when a flow has **more than one actor or more than one delivery** — a
payment webhook, an offline outbox, a multi-step agent run — and the bug you fear is an
*interleaving*, not a wrong value. `rn-write-tests` points here for the mobile half; there is one copy
of this text.

[TLA-ts](https://tla-ts.com) (npm `tla`, **MIT**, by Aiden Bai) transpiles a TypeScript file into
TLA+ and model checks it: it calls the exported functions **in every order, with every argument it
can list**, and after each step evaluates the exported checks. A violation comes back as the exact
sequence of calls that breaks the rule. Read 2026-12-29 at **`tla@0.0.35`** [VERIFY], both models below
re-run on it — a 0.0.x release that changes behaviour between patches (0.0.22 → 0.0.35 changed what
happens to `async` exports and to endless models, see below), so pin the exact version.

## Why this is a reference and not a skill

Our skills own a **stage**; our references own a **technique**. A model check is a technique inside
"write the tests for this flow", next to Vitest, Playwright and Maestro. The upstream project ships
its own agent skill for the mechanics (`aidenybai/tla-ts`, listed in
`dev-flow/references/external-skills.md`); this file holds only what that skill cannot know — which
of *our* flows deserve a model, the two models we already proved, and how a dev-flow CI runs them.

## When to write one — and when not

| Write a model | Don't |
|---|---|
| A Stripe (or any) **webhook**: at-least-once, any order, retries for days | A server action with one caller and one write — a Vitest test is cheaper |
| An **offline outbox** (Expo, a PWA): queued mutations, lost responses, replays | UI state — that is `state-discipline` |
| Two users racing for **one slot / seat / invite** (check-then-act) | Anything whose bug is a wrong value rather than a wrong order |
| An `eve` agent or job that runs **in steps** with a retry between them | Code you can't name an invariant for — a model with no rule passes and proves nothing |

The question that decides it: *can two of these things happen in an order I did not plan for?* If
yes, and the cost of that order is money, data or a security boundary, write the model.

## How a model is shaped

Keep the logic under test **pure and synchronous** in the source file (`lib/billing/apply-event.ts`),
and put the world around it in a model file next to it, named `<name>.tla.ts`:

- **State** is a top-level `let` in the model file. Keep it there, not in the imported file — the
  check is still right, but the trace prints `heap = …` instead of your variable.
- **Actions** are exported functions that change state. Each gets a **guard** (`if (...) return;`)
  that bounds it: a model whose state can grow forever is refused (exit 75).
- **Invariants** are exported functions returning `boolean`, true in every state.
- **Parameters** take their values from the type: a union of literals is exact; `number` means only
  −3…3, `string` only `""`, `"a"`, `"b"`, arrays up to 3 long. There is no flag to widen these —
  write the boundary values you care about as literals (`amount: 0 | 1 | 5000`).
- **An `async` function runs as one atomic action** — it used to be skipped. No other action is tried
  between its awaits, so a race in there **stays hidden and the run passes**. Split each `await` into its
  own action (`send` / `serverReceives` / `ack`), which is exactly where the races live.

Run one model:

```bash
pnpm add -D tla@0.0.35          # exact pin: 0.0.x
pnpm exec tla lib/billing/apply-event.tla.ts
```

Exit status: **0** no violation, **11** deadlock, **12** an invariant broke, **13** a temporal property
broke, **75** the states never end or no export can be called, **1** a bad command line, **255** the file
could not be turned into a model. Add `-frame` to print the generated TLA+ and see the set
each parameter ranges over.

## Model 1 — Stripe webhook: retries and out-of-order delivery

Pairs with `module-add/references/module-payments.md`. Its webhook template leaves the handlers as
TODOs; the obvious way to fill them in has two bugs, and this model finds both. The handler, kept
pure so the route only loads the row, calls it and saves the result:

```ts
// lib/billing/apply-event.ts
export type Status = "active" | "past_due" | "canceled";
export interface Row { status: Status | null; credits: number; lastEventAt: number; processed: number[] }
export interface Ev { id: number; type: "checkout" | "sub_updated"; created: number; status: Status }

export const applyEvent = (row: Row, ev: Ev): Row => {
  if (row.processed.includes(ev.id)) return row;              // a retry of a processed event
  const processed = [...row.processed, ev.id];
  if (ev.type === "checkout") return { ...row, credits: row.credits + 10, processed };
  if (ev.created < row.lastEventAt) return { ...row, processed }; // an older event arriving late
  return { ...row, status: ev.status, lastEventAt: ev.created, processed };
};
```

```ts
// lib/billing/apply-event.tla.ts
import { applyEvent, type Ev, type Row } from "./apply-event.ts";

// Stripe emits 3 events, delivers them in any order and may retry each (at-least-once).
let row: Row = { status: null, credits: 0, lastEventAt: 0, processed: [] };
let deliveries = [0, 0, 0];

const events: Ev[] = [
  { id: 1, type: "checkout", created: 1, status: "active" },
  { id: 2, type: "sub_updated", created: 2, status: "active" },
  { id: 3, type: "sub_updated", created: 3, status: "canceled" },
];

export const deliver = (i: 0 | 1 | 2) => {
  if (deliveries[i] >= 2) return; // at most one retry each
  deliveries[i] += 1;
  row = applyEvent(row, events[i]);
};

export const creditedOnce = () => row.credits <= 10;
export const latestWins = () =>
  !(deliveries[1] > 0 && deliveries[2] > 0) || row.status === "canceled";
```

Measured 2026-12-29 on `tla@0.0.35`, Node 22, ≈1 s per run:

- **Without the two guards** (`credits + 10` and `status = ev.status`, unconditionally): exit 12.
  `creditedOnce` breaks at `deliver(0), deliver(0)` — a retried `checkout.session.completed` grants
  the credits twice. With that rule removed, `latestWins` breaks at `deliver(2), deliver(1)` — a
  late `subscription.updated` resurrects a canceled subscription.
- **As written above**: no violation, 79 distinct states.

In the real route the `processed` list is a table with a unique key on the Stripe event id, and
`created` is `event.created`. The model proves the rule; the unique key is what enforces it under
two concurrent deliveries.

## Model 2 — Offline outbox: a lost response replays the mutation

Pairs with `rn-data-fetching` (persisted mutations) and any PWA outbox. The client queues "+1" taps
offline and replays the head of the queue when the network returns; a response that never arrives
makes the client send the same item again.

```ts
// lib/sync/apply-increment.ts — the server side
export interface Server { count: number; seen: number[] }

// The client sends an idempotency key; a replay of a seen key is a no-op.
export const applyIncrement = (s: Server, key: number): Server =>
  s.seen.includes(key) ? s : { count: s.count + 1, seen: [...s.seen, key] };
```

```ts
// lib/sync/outbox.tla.ts
import { applyIncrement, type Server } from "./apply-increment.ts";

let taps = 0;
let outbox: number[] = [];
let inFlight: number | null = null;
let delivered = false; // the server got the in-flight request
let retries = 0;
let server: Server = { count: 0, seen: [] };

export const tap = () => {
  if (taps >= 2) return;
  taps += 1;
  outbox = [...outbox, taps]; // the key is generated on the device, at tap time
};
export const send = () => {
  if (inFlight !== null || outbox.length === 0) return;
  inFlight = outbox[0];
  delivered = false;
};
export const serverReceives = () => {
  if (inFlight === null || delivered) return;
  server = applyIncrement(server, inFlight);
  delivered = true;
};
export const responseLost = () => { // timeout, app killed, airplane mode
  if (inFlight === null || retries >= 1) return;
  retries += 1;
  inFlight = null;
};
export const ack = () => {
  if (inFlight === null || !delivered) return;
  outbox = outbox.slice(1);
  inFlight = null;
};

export const neverOvercounts = () => server.count <= taps;
export const settledMeansExact = () =>
  outbox.length > 0 || inFlight !== null || server.count === taps;
```

Measured 2026-12-19, and the final result again 2026-12-29 on `tla@0.0.35`: with a server that applies
every request (no `seen` check) the run exits 12 in 7 steps — `tap, send, serverReceives, responseLost, send, serverReceives` counts one tap twice. With
the idempotency key: no violation, 30 distinct states.

## Read every run, not only the exit status

A run can pass for reasons that are not "the code is right":

1. **Skipped exports.** An untyped (`any`) parameter or more than 1,000,000 argument lists makes TLA-ts
   print `tla-ts calls no <name>: <reason>` and check the rest — **exit 0**. The states behind a skipped
   action were never visited. And an `async` export *is* called, but as one step: see above.
2. **Outside the bounds.** `number` is −3…3. A bug at 5000 stays hidden unless 5000 is a literal.
3. **A missing rule.** It checks the invariants you export and nothing else; a transfer that never
   credits the receiver passes `noOverdraft`. Before calling a model done, break the code on purpose
   (drop a guard) and watch the run fail — the same red-first habit as any other test.
4. **The model, not the route.** A pass covers the model file and the code it imports. The route's
   I/O (the DB transaction, the unique key) is still tested by `test-server-action.md`.

## CI — optional, one step

Only once a project has a model. In the workflow `module-add ci` wrote, after `pnpm install`:

```yaml
      - name: State models (TLA-ts)
        run: |
          pnpm exec tla $(git ls-files '*.tla.ts') -noGenerateSpecTE | tee tla.log
          # exit 0 can still mean an action was never called — fail on that too
          ! grep -q "^tla-ts calls no " tla.log
        shell: bash
```

The file list comes from `git ls-files` on purpose: a quoted `"**/*.tla.ts"` glob is expanded by
`tla` itself and walks every folder, `node_modules` included (measured again at 0.0.35). `shell: bash` runs with
`-eo pipefail`, which keeps `tla`'s nonzero status through the `tee`. Several files run in one
command; it exits with the first failure. `-noGenerateSpecTE` stops it
writing `Program_TTrace_*.tla` next to each failing model — add that pattern to `.gitignore` for local
runs. `-github` prints the failures as GitHub annotations. Keep each model under ~10 s: narrow the types before adding states.

## Sources

- <https://www.tla-ts.com/llms.txt> — doc index, and the upstream agent skill
- <https://www.tla-ts.com/docs/separate-models> — `.tla.ts`, imports, classes, async split
- <https://www.tla-ts.com/docs/types-and-bounds> — the values each type takes
- <https://www.tla-ts.com/docs/limits> — what a passing run does not say
- <https://www.tla-ts.com/docs/continuous-integration> and <https://www.tla-ts.com/docs/cli> — exit statuses, globs, options
