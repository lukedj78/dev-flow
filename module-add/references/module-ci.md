# module-add → `ci` (husky + lint-staged + GitHub Actions)

Wire a **continuous-integration scaffold**: pre-commit hooks (husky + lint-staged) and a GitHub Actions workflow that runs typecheck + lint + unit tests + build on every PR.

The aim is to fail fast locally (so CI doesn't waste minutes catching what husky could have caught in seconds) and to give the user a clean green check on every PR.

This scaffold gets CI running. Making it fast — the audit of where the minutes go, a budget per stage, faster tools measured side by side, test selection proven red — is `ci-speed` (`ci-speed/SKILL.md`).

On a project that chose git-flow (`meta.json#stack_config.git_flow`) write the triggers of §Minutes instead, and pass this job's name to its setup as a required check (`git-flow/SKILL.md`).

## Idempotency check

Before doing anything:

1. `<project-root>/package.json` contains `"husky"` in devDependencies.
2. `<project-root>/.husky/pre-commit` exists.
3. `<project-root>/.github/workflows/ci.yml` exists.

If all three: tell the user it's installed, offer to update the workflow (e.g., add e2e step, change Node version). Don't double-install.

## Prerequisites

- The project must be a git repo (`git init` already done — every scaffold should have this).
- Recommended after `module-add test` so the workflow has tests to run. If `stack.test` is null, the workflow skips the test step but still runs typecheck + lint + build.

## Install

```bash
cd <project-root>
pnpm add -D husky lint-staged
pnpm exec husky init
```

`husky init` creates `.husky/pre-commit` with a default `pnpm test` line — we'll overwrite it.

**On a project with git-flow (`.github/git-flow/` exists), run its setup again now**: `python3 <skills>/git-flow/scripts/gitflow.py setup <project-root>`. `husky init` moves
`core.hooksPath` to `.husky/_`, so git stops reading `.githooks/pre-push` and says nothing; setup writes the same line in `.husky/pre-push`. Check: `gitflow.py session`
prints nothing. The pull request then changes the checks, so the user merges it.

**`packageManager` must be in `package.json`**, since the workflow takes pnpm's version from there. Missing: `npm pkg set packageManager="pnpm@$(pnpm --version)"`.

## Files to write

### `.husky/pre-commit`

```bash
pnpm lint-staged
```

Keep it minimal. The pre-commit hook is for **fast** checks only — formatting + lint on staged files. Heavier checks (typecheck, full test suite) run in CI, not locally on every commit.

### `package.json` additions

Append, with the linter the project has: `oxlint --fix` in place of `eslint --fix` where there is `.oxlintrc.json` and no `eslint.config.*`:

```json
{
  "lint-staged": {
    "*.{ts,tsx,js,jsx}": [
      "eslint --fix",
      "prettier --write"
    ],
    "*.{json,md,css}": [
      "prettier --write"
    ]
  }
}
```

If the project doesn't use Prettier yet, drop the `prettier --write` lines or run `pnpm add -D prettier` first.

### `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read
  checks: read   # `ci_scope.py`: did this commit pass already?

jobs:
  ci:
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 2   # the change is told from the commit before it

      - name: Is there something to check?
        id: scope
        env:
          GH_TOKEN: ${{ github.token }}
        # the script of the branch it goes into: a pull request does not say by itself what is checked on it
        run: |
          from=HEAD; if [ "$GITHUB_EVENT_NAME" = pull_request ]; then from=HEAD^1; fi
          if [[ "${GITHUB_BASE_REF:-$GITHUB_REF_NAME}" =~ ^(main|develop)$ ]] && git show "$from:.github/ci_scope.py" > "$RUNNER_TEMP/ci_scope.py"; then
            python3 "$RUNNER_TEMP/ci_scope.py" >> "$GITHUB_OUTPUT"
          else
            echo "full=true" >> "$GITHUB_OUTPUT"
          fi

      - uses: pnpm/action-setup@v6   # the version is `packageManager` in package.json: one here too stops the action
        if: steps.scope.outputs.full == 'true'

      - uses: actions/setup-node@v7
        if: steps.scope.outputs.full == 'true'
        with:
          node-version: 22   # Vitest 5 requires ^22.12 || ^24 || >=26 — on 20 it fails at test time, not install
          cache: pnpm

      - name: Install dependencies
        if: steps.scope.outputs.full == 'true'
        run: pnpm install --frozen-lockfile

      - name: Typecheck
        if: steps.scope.outputs.full == 'true'
        run: pnpm typecheck

      - name: Lint
        if: steps.scope.outputs.full == 'true'
        run: pnpm lint

      - name: Unit tests
        if: steps.scope.outputs.full == 'true'
        run: pnpm test:run
        # Only runs if module-add test has wired Vitest. Safe to leave —
        # if the script is missing, the step fails fast with a clear error.

      - name: Build
        if: steps.scope.outputs.full == 'true'
        run: pnpm build
        env:
          # Placeholders so `next build` doesn't fail at module-eval time.
          # The actual values are set per-environment in Vercel/your host.
          DATABASE_URL: postgresql://placeholder:placeholder@placeholder.neon.tech/db
          BETTER_AUTH_SECRET: placeholder-secret-32-chars-minimum-aaaaaaaaaaaa
          BETTER_AUTH_URL: http://localhost:3000
          NEXT_PUBLIC_APP_URL: http://localhost:3000
```

The placeholder env vars match the `.env.local.example` shape from `module-auth` and `module-db`. They let the build resolve without leaking secrets — actual production values come from Vercel/host env config.

### Optional: `.github/workflows/e2e.yml`

If `stack.test = "vitest+playwright"`, also write the e2e workflow:

```yaml
name: E2E

on:
  pull_request:

permissions:
  contents: read

jobs:
  e2e:
    runs-on: ubuntu-latest
    timeout-minutes: 20

    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 2
      - name: Is there something to check?
        id: scope
        env:
          GH_TOKEN: ${{ github.token }}
        # the script of the branch it goes into: a pull request does not say by itself what is checked on it
        run: |
          from=HEAD; if [ "$GITHUB_EVENT_NAME" = pull_request ]; then from=HEAD^1; fi
          if [[ "${GITHUB_BASE_REF:-$GITHUB_REF_NAME}" =~ ^(main|develop)$ ]] && git show "$from:.github/ci_scope.py" > "$RUNNER_TEMP/ci_scope.py"; then
            python3 "$RUNNER_TEMP/ci_scope.py" >> "$GITHUB_OUTPUT"
          else
            echo "full=true" >> "$GITHUB_OUTPUT"
          fi
      - uses: pnpm/action-setup@v6   # the version is `packageManager` in package.json: one here too stops the action
        if: steps.scope.outputs.full == 'true'
      - uses: actions/setup-node@v7
        if: steps.scope.outputs.full == 'true'
        with:
          node-version: 22
          cache: pnpm

      - run: pnpm install --frozen-lockfile
        if: steps.scope.outputs.full == 'true'
      - run: pnpm exec playwright install --with-deps chromium
        if: steps.scope.outputs.full == 'true'

      - name: Build
        if: steps.scope.outputs.full == 'true'
        run: pnpm build
        env:
          DATABASE_URL: postgresql://placeholder:placeholder@placeholder.neon.tech/db
          BETTER_AUTH_SECRET: placeholder-secret-32-chars-minimum-aaaaaaaaaaaa
          BETTER_AUTH_URL: http://localhost:3000
          NEXT_PUBLIC_APP_URL: http://localhost:3000

      - name: Run Playwright tests
        if: steps.scope.outputs.full == 'true'
        run: pnpm test:e2e
        env:
          DATABASE_URL: postgresql://placeholder:placeholder@placeholder.neon.tech/db
          BETTER_AUTH_SECRET: placeholder-secret-32-chars-minimum-aaaaaaaaaaaa
          BETTER_AUTH_URL: http://localhost:3000
          NEXT_PUBLIC_APP_URL: http://localhost:3000

      - uses: actions/upload-artifact@v7
        if: always() && steps.scope.outputs.full == 'true'
        with:
          name: playwright-report
          path: playwright-report/
          retention-days: 7
```

Note: the e2e workflow uses `pnpm build && pnpm start` implicitly via Playwright's `webServer` config — but the config currently runs `pnpm dev`. For CI speed, edit `playwright.config.ts` so `webServer.command` becomes `pnpm start` and add a separate build step (already done above). Leave a comment in the playwright config so the user can flip it if they prefer dev mode locally.

### Minutes

A private repository pays for them, and GitHub rounds each job up to a whole one. On Mini Shop, 63 pull requests in two days, the checks took more than half of all the minutes:
20 runs on changes of documents only, 58 on `develop` after a merge.

- **Documents only.** Copy `module-add/scripts/ci_scope.py` to `.github/ci_scope.py`. The job still runs and still answers, so a required check never waits; the steps that cost
  are skipped. A document that the code, a test, a script or a workflow names is part of the app, and there everything runs. The same when it cannot tell,
  when the pull request goes to another branch (write there the project's own names), and when that branch has no `ci_scope.py` yet. Do not use `paths-ignore`: a required check
  that never starts [blocks the merge](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks).
  With git-flow only ordinary work into `develop` is judged so: what goes into `main` or a release, or comes from one, is checked whole.
  A step added later needs the same `if`. A check of the documents themselves (links, spelling) goes before `scope`, or without the `if`.
- **`develop` twice a day**, on a project with git-flow, and only if something was merged since the last green run. Each pull request was checked already, on its merge with `develop`; what this
  finds is two that are right alone and wrong together, some hours later. The clock runs on the default branch, which git-flow makes `develop`:

  ```yaml
  on:
    pull_request:
    push:
      branches: [main]
    schedule:
      - cron: '23 7,14 * * *'
        timezone: 'Europe/Rome'   # the project's
    workflow_dispatch:   # to check `develop` now: before a release, or after putting it right
  ```
  A red run by the clock is a bug that comes before the others. GitHub writes to whoever last changed the clock's line, so say to the user who that is. It turns the clock off
  after 60 days without commits on a public repository.

- **None at all for ordinary work**, on a private project with git-flow: `gitflow.py merge` runs these same commands itself (`checks_here`). It needs the user's yes:
  `git-flow/references/enforcement.md` §The project's checks, run by `merge` itself.

### `package.json` script additions

Make sure these exist (some may already be there from prior modules):

```json
{
  "typecheck": "tsc --noEmit",
  "format": "prettier --write ."
}
```

`lint` is there already, from the scaffold: `node scripts/lint-changed.mjs …` where the design lint is installed, else `eslint .`. Leave it. Never `next lint`:
[Next 16 removed it](https://nextjs.org/docs/app/guides/upgrading/version-16), and `next build` lints no more, so the *Lint* step is the only one that does.

If `tsc` isn't installed yet (e.g., a JS-only scaffold — rare), skip the typecheck script and remove the matching CI step.

## Before asking for the merge

Look at the checks of the pull request once they end. Red with no step run and the words *"The job was not started because…"* means that GitHub started nothing, for a
payment or a spending limit: nothing was tested, and nothing in the code is wrong. Tell the user first, before anything else:
the owner of the account settles it on `https://github.com/settings/billing`, then the checks are run again. With git-flow `gitflow.py ready` says it; without, read
`gh api repos/<owner/name>/check-runs/<id>/annotations`. What to do until then, with git-flow or without: `git-flow/references/enforcement.md` §GitHub starts no check at all.

## Update meta.json

```json
{
  "stack": {
    "ci": "husky+gh-actions"
  }
}
```

## Known caveats

- **Husky requires `prepare` script in package.json**: `"prepare": "husky"`. `husky init` adds this automatically — don't remove it, or hooks won't install on `pnpm install`.
- **CI `pnpm install --frozen-lockfile` fails if lockfile is out of sync**. If a teammate updated `package.json` without committing the new lockfile, CI breaks. The fix is always to commit the lockfile, never to drop `--frozen-lockfile`.
- **Build env vars in CI are placeholders**, not real secrets. Production secrets live in the host (Vercel/Fly/etc.). Don't be tempted to add real `DATABASE_URL` to GitHub secrets unless you actually want CI to hit prod data — that's almost never the right move.
- **Pre-commit hooks slow down rapid commits**. If a teammate pushes back hard, suggest `git commit --no-verify` for emergencies and consider moving heavy linting to CI only. Don't widen the hook scope by default.
- **The e2e workflow is opt-in**: only write `e2e.yml` if `stack.test = "vitest+playwright"`. For lighter projects, the unit-test step in `ci.yml` is enough.
