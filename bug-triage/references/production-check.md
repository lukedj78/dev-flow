# Is the published version broken?

A few plain tests against the published address. **No agent runs while everything works**, so it spends no plan: an issue
is opened when a test fails twice in a row, the triage of the same night decides, and an S1 or S2 becomes a hotfix.
It is not the tester's night run (`qa-testing`), which tries what is *not* published yet.

Off unless the user wants it. On a prototype say so and recommend leaving it off.

## On request

"Controlla la produzione", "come sta l'app pubblicata?": do it now, whether or not it is scheduled. The request is the yes.

- **The tests are there** (`playwright.live.config.ts`): from the published commit (the last tag on the main branch, in a
  worktree of its own), run the command of §Run. The test account's variables are needed; without them run what needs no
  sign-in and say which part was not tried. When the workflow exists and this place cannot reach the site or lacks the account,
  start it there: `gh api -X POST repos/O/N/actions/workflows/production-check.yml/dispatches -f ref=<default branch>`,
  then read that run.
- **They are not**: open the critical pages yourself with a browser, reading only, by the rules below. Then offer to write
  the tests.
- **Answer in two or three lines**: which version is online, what was tried, what fails and its issue. *Not tried* is never
  *works*. With something serious, propose the rollback (`vercel-deploy/references/rollback-runbook.md`) or the hotfix at once.

## What the tests may do

**Real people use that site, with real data.**

1. **Read, and sign in with a test account** made for this. Never an order, a payment, an email, a message, an upload, a
   sign-up. Stop at the step before: the checkout page opens and shows the right total, nobody presses *Pay*.
2. The fixture below stops every request that writes, except the paths you list. It does not see a `GET` that writes, or
   calls made with Playwright's `request`: use only `page`.
3. **Few**: the critical paths, five to ten. When there is a test book, the cases marked `Must: yes` in
   `docs/test-book/product.md`, up to where they start writing.
4. Look for what must always be true (the list is not empty, the total has a currency), never for today's content: a new
   price is not a bug.
5. The account's email and password are secrets named `LIVE_…`; the user creates the account. No admin account.

`e2e/live/fixture.ts`:

```ts
import { test as base, expect } from "@playwright/test"

/** The only requests that may write: signing in. */
const MAY_WRITE = [/^\/api\/auth\/sign-in/]

export const test = base.extend({
  context: async ({ context }, use) => {
    await context.route("**/*", (route) => {
      const request = route.request()
      const reads = ["GET", "HEAD", "OPTIONS"].includes(request.method())
      const path = new URL(request.url()).pathname
      return reads || MAY_WRITE.some((x) => x.test(path)) ? route.continue() : route.abort()
    })
    await use(context)
  },
})
export { expect }
```

`playwright.live.config.ts`, and `testIgnore: "live/**"` in the normal config:

```ts
import { defineConfig, devices } from "@playwright/test"

export default defineConfig({
  testDir: "./e2e/live",
  workers: 1,
  reporter: [["list"], ["junit", { outputFile: "live.xml" }]],
  use: { baseURL: process.env.LIVE_URL, serviceWorkers: "block", trace: "off", ...devices["Desktop Chrome"] },
})
```

Add `live.xml` to `.gitignore`. A sign-in made by a Server Action posts to the page itself: list that page's path.

## Run

```bash
python3 <skills>/bug-triage/scripts/live.py --repo O/N --url https://<address> \
    --run "npx playwright test -c playwright.live.config.ts" --junit live.xml
```

It prints each test with its result. Exit 0: healthy. 1: broken twice, two minutes apart, and filed: one issue per test,
or one for all when everything fails; a failure already open adds nothing. 3: the check itself did not run, which says
nothing about the site. The issue holds the test's name and one line of the error, no addresses and no secrets.

Any other test runner works, if it reads `LIVE_URL` and writes a JUnit file.

## Every night, or when the user says

Job `live` of the one question (`dev-flow/references/jobs.md`). An hour before the triage unless the user picks other hours
or days, for example `--when live="07:15,19:15 mon-fri"`. **It always runs on GitHub Actions**, also when the other jobs
run elsewhere, because a scheduled agent would spend the plan only to start a test:

```bash
python3 <skills>/dev-flow/scripts/jobs.py workflow --job live --url https://<address> \
    --install "npm ci && npx playwright install --with-deps chromium" \
    --run "npx playwright test -c playwright.live.config.ts" --junit live.xml \
    --secret LIVE_EMAIL --secret LIVE_PASSWORD > .github/workflows/production-check.yml
```

It checks out the published branch, not `develop`, so a feature that is not out yet is not looked for. The run goes red
when something is broken. On a private repository it uses Actions minutes. Without the triage job, nobody reads the issue
until someone asks: say it.

## Later, not now

Written down so they are not forgotten; none needs a decision or an account today.

- **Error tracking.** The check sees only the paths it walks; a tracker sees the error a real person met. `module-add
  observability` wires it, with the provider the project chooses; `show_state.py` keeps naming it until then. What is
  missing here is the last step, an issue by itself when a new error passes a threshold:
  [Sentry](https://docs.sentry.io/integrations/source-code-mgmt/github/) does it on its Business plan (read 2026-12-28);
  [GlitchTip](https://glitchtip.com/documentation/error-tracking/) calls a webhook, which would need a small relay to
  `triage.py file`, with the tool's name in `--from`. Whatever the tool, the issue enters by the same door, one per error, with no personal data.
- **How long the runs take.** Record the duration of each job, to know what a run during the day would cost in time.
  Until then, on GitHub Actions each run's page shows it.
