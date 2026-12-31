# Provisioning with the Vercel CLI (verified 2026-10-03, CLI 60.1.3; flags re-read 2026-12-18 in CLI 69.5.1)

> **What changed between 60.1.3 and 69.5.1** (each read from the CLI's own `--help` and its CHANGELOG):
> `vercel` is now a **native binary** (no JS fallback on macOS/Linux/Windows x64/arm64 since 66.0.0);
> `project add` still works but is **deprecated for `project create`** (64.1.0); short flags outside the
> standard set, such as `-m`, are **hidden and warn** — write `--meta` (65.1.0); and since 68.10.0
> `integration remove`, `integration resource delete` (alias `remove`) and `resource disconnect` take
> **`--confirm-name`** instead of `--yes` — an agent passing `--yes` gets `confirmation_required` (exit 2)
> with the preview and the command to run once the person approves. Everything else below is unchanged.

The user is logged in; check with `vercel whoami`, `vercel teams ls`, `vercel domains ls`. Run every command with `--cwd <project>` or from the project folder: the user's own terminal may start elsewhere ("Your codebase isn't linked").

## Decide before creating
- **Plan.** Vercel's fair-use terms restrict **Hobby to non-commercial personal use** and define commercial as any deployment serving the financial gain of anyone involved, a paid consultant writing the code included. A company tool is arguably commercial. It is the user's call; record it as a known risk to revisit when the prototype becomes real use. Hobby functions run at most 300 s (Pro 800 s).
- **Previews on Hobby.** Vercel's documentation says that from a **private** GitHub repository a commit is deployed on Hobby only when its **author owns the account**, matched through the Git login connected to it, and that otherwise "the deployment will be prevented" (<https://vercel.com/docs/git#using-hobby-teams>, read 2026-12-31). A private repository of a GitHub **organization** cannot be deployed from at all. Fitness game saw the opposite, more than once, on 2026-12-31: its branches with commits signed by Claude are deployed, the first one and the previews after it. So previews **probably start**, against what the documentation says, and Vercel can begin to apply its rule any day: **do not promise them**. Say it before the project is connected, in one or two plain lines, and then:
  - **Look at the first branch an agent pushes**: is there a deployment of that commit (`vercel ls -m githubCommitSha=<sha>`), and does it open the app (§Who can open the site, "After the first deploy")? Write the answer in `docs/infrastructure.md`. Look again after the first merge: its author can be somebody else.
  - **Until one has been seen, no issue, test or review requires a preview address.** A branch is tried on its production build run locally (`next build`, `next start`).
  - **A blocked deployment is not a red build**: nothing is wrong in the code, so nobody corrects it.
  - **Never** propose a paid plan for it, and never put the user's name on an agent's commit: it would hide who wrote the code. Making the repository public also lifts the check, and publishes the code: name it only if the user asks for a way out.
- **Who can open the site before the launch.** The user's choice, asked before the project exists (§Who can open the site).
- **Regions.** The default is **US (`iad1`)** for functions, Blob and Neon. Choose the EU region first and verify after.

## GitHub repository
```bash
gh repo create <owner>/<name> --private --description "…" --source . --remote origin --push
```
Initial commit by file name (never `git add -A`: other files may sit in the tree). **Scan the staged diff for secrets first**: key-looking assignments, `eyJ…`, `sk-`, `re_`, `npg_`, `ghp_`, `xox`; and check `git ls-files` shows no `.env`, `.env.local` or `.vercel`. `.gitignore` needs `.env*` **and** `!.env.example`, or the example is ignored.

**Then its settings, in the same step.** They depend on how the project uses Git, which the user already chose, and that yes
covers them: do not ask again.
```bash
git push origin origin/main:refs/heads/develop        # with git-flow only, when develop is missing
python3 <skills>/dev-flow/scripts/git_flow.py repo <root> --repo <owner>/<name> --apply
```
- **git-flow**: `develop` as default branch, merge commits only, merged branches deleted by GitHub. The rulesets need the gate:
  the same command adds them after `git-flow`'s setup, where the plan has them. **free**: only the deletion of merged branches.
- **The user creates the repository** (they often do, and an agent's environment may not have the access): push, then run the
  command. Exit 2 prints one line for them, filled in, safe to paste again; when they say it is done, run it without
  `--apply` to read it back. If they must create it anyway, give them the creation and that line together, once.
- **A repository that already exists**: the same command. It changes only what differs.
- `show_state.py` names this step on every project whose remote is GitHub, until it has been read back.

**Then the question on the work at night**, while the user is there: `agents-app.md`.

The issues come next, from the `scrum` skill's Setup on the chosen tracker (on GitHub `scrum/scripts/github_sync.py`, which records each issue in `meta.json#tracker.issue_map` and migrates an old `.workflow/github-issues.json` first, so nothing is created twice). The old `make_issues.py` command still works and runs it. A comma breaks a GitHub label (HTTP 422), so area labels strip commas from the epic name (`Epic: Search, filters` → `area: search filters`).

## Issues and sprints

The issues, their bodies (the user's standard of 2026-10-14) and the sprints belong to the `scrum` skill, on
whichever tracker the project chose: `scrum/references/issue-standard.md`, and for GitHub's one-milestone-per-sprint
rule `scrum/references/github.md`. This skill creates the repository; `scrum` fills it.

## Project
```bash
vercel project create <name>          # `project add` is a deprecated alias
vercel link --yes --project <name>      # writes .vercel/ and .env.local (OIDC token); adds both to .gitignore
vercel project update <name> --framework nextjs   # a project created from the CLI has no framework preset
```
**Set the framework now** (a Next.js app; in a monorepo also `--root-directory apps/web`). `vercel project create` leaves it empty, and Vercel treats that as "Other": it serves `public/`, or the files of the root directory, instead of the app, and the deployment still says **Ready** (<https://vercel.com/docs/builds/configure-a-build#framework-settings>, read 2026-12-31). Fitness game's branches without a `vercel.json` did that. `module-add deploy` writes `"framework": "nextjs"` there too, which covers only the branches that have the file. Read it back: `framework` in `vercel api /v9/projects/<id>`. (The flag comes from the help of CLI 69.12.0, not run on a real project.)

Function region: `PATCH /v9/projects/<id>` with `{"resourceConfig":{"functionDefaultRegions":["fra1"]}}` via `vercel api … --input file`, then **read it back with `vercel api /v9/projects/<id>`** (`vercel project inspect` keeps showing `iad1`).
**Do not connect Git yet** (`vercel git connect`): the first push would publish the repo's documents at a public `*.vercel.app` URL. Connect when the app exists, after saying what Hobby may do to branch previews (§Decide before creating) **and after setting the protection below**. Do not assign the custom domain before the first deploy.

**The Vercel Toolbar and the CSP.** Vercel puts its toolbar on **every preview, on by default**, with a script from `https://vercel.live`. A CSP that
lists its hosts blocks it: an error in the console of every preview, which is not the app's fault (met in fitness game, 2026-12-31). Either:

- **turn it off on previews** (advised when nobody uses its comments): *Settings → General → Vercel Toolbar → Pre-Production Deployments: Off*, or, from the CLI,
  `printf '{"enablePreviewFeedback":false}' | vercel api /v9/projects/<id> -X PATCH --input -`, then read the field back. It counts for new deployments. When the team's
  settings forbid the projects to choose, only the team's can change it;
- **keep it and open the CSP to it on previews only** (`process.env.VERCEL_ENV === "preview"`): `script-src https://vercel.live`; `connect-src https://vercel.live
  wss://ws-us3.pusher.com`; `img-src https://vercel.live https://vercel.com data: blob:`; `frame-src https://vercel.live`; `style-src https://vercel.live 'unsafe-inline'`;
  `font-src https://vercel.live https://assets.vercel.com`. Never in production's CSP for this.

A browser test on a preview sends the header `x-vercel-skip-toolbar: 1` instead. Read 2026-12-31 on <https://vercel.com/docs/vercel-toolbar/managing-toolbar>; the API field
in Vercel's REST reference, *Update an existing project*, not run on a real project.

### Who can open the site (before Git is connected, before any deploy)
Vercel's rules, read 2026-12-31 (<https://vercel.com/docs/deployments/environments#first-deployment>, <https://vercel.com/docs/deployment-protection>):
- **The first deployment of a project is always production**: from a feature branch, without `--prod`, with `--target=preview`, and even if it then fails. It is built with the **Production** variables. Fitness game connected Git and pushed a feature branch first: it went out as production, and anybody could open it.
- **A new project leaves its production addresses public** (Standard Protection covers the rest). Since 2026-09-09 protecting production too is free on every plan.

Ask, with the project's own words, before creating the project:

> Finché il sito non è lanciato, chi può aprirlo? **Solo chi ha accesso al progetto su Vercel** (consigliata: si apre a tutti il giorno del lancio) · **Chiunque abbia l'indirizzo**

`choices.py record --choice site-access --answer members|anyone` (`dev-flow/references/stack-decisions.md` §The list of choices). Say what the first one costs: whoever tries the site needs a Vercel login with access to the project, and calls from outside (a payment provider's webhook, an uptime check, the image of a shared link) are refused too. A password is a paid option: do not offer it. Then:

```bash
vercel project protection enable <name> --vercel-authentication --deployment-type all        # members
vercel project protection enable <name> --vercel-authentication --deployment-type standard   # anyone: production open, the rest closed
vercel project protection status <name> --json                                              # read it back
```
**Update the CLI first**: 69.12.0 has these commands; 65.0.0 has neither `status` (there it is `vercel project protection <name> --json`) nor `--deployment-type`. Always write `--deployment-type`: without it the CLI keeps the current setting, or a legacy one. `all` was run on a real Hobby project on 2026-12-31 (fitness game): no error, no bypass secret created, and the production address went from 200 to a 302 towards Vercel's login. `npx vercel@69.12.0 project protection …` does it without touching the installed CLI. `standard` comes from the help, not run.

**After the first deploy, open the app.** "Ready" says that the build ended, not that the app is there: with no framework it is Ready and serves loose files. Look at a page of the app with its own text, in a browser logged in to Vercel when the address is protected. With no browser, the build log has to show `next build` and the app's routes (`vercel inspect <url> --logs`): say that this is all you saw.

**Then check where it went and who can open it**: its target (`vercel inspect <url>`), and the production address asked for with no login, `curl -sI https://<name>.vercel.app`. A 200 with the app's page means that it is public. A redirect to Vercel's login means that it is closed. **Believe the address, not the setting's name**: on fitness game the setting read `all_except_custom_domains`, nobody had touched it, and `<name>.vercel.app` answered 200 with no login all the same. Only `all` covers the production addresses. If that is not what the user chose, set the protection now, then tell them that it was open and since when.

**`vercel curl` changes the project.** To open a protected address it uses the project's bypass secret and, when there is none, **creates one**: it opens every deployment of the project until it is revoked. Say so and have the user's yes the first time; later calls reuse it. It is a secret: never in a file, an issue or a chat. To see only *whether* an address is protected, plain `curl -sI` is enough.

## Postgres: Neon through the marketplace
```bash
vercel integration add neon --name <db> --meta region=fra1 --meta auth=false
```
- Metadata keys are not in the generic `--help` (69.5.1's help now says `vercel integration add <name> --help` lists them; not re-checked, it needs a login). They are in `vercel api /v1/integrations/configuration/<icfg_id>/products` (`metadataSchema`). For Neon: `region` (Vercel region codes) and `auth` (**Neon Auth is on by default**: turn it off if the stack uses its own auth).
- **The region cannot be changed afterwards.** Omitting `--meta region=` put the first database in Virginia. Fix: `vercel integration resource delete <db> --disconnect-all` (an agent gets `confirmation_required` and re-runs the suggested command with `--confirm-name <id>` and `--effects-digest` **after the person approves**; severe, so it also needs an explicit `--scope` when the user has several teams), recreate, and **verify** from `PGHOST` in `.env.local` (`…eu-central-1.aws.neon.tech`). Never print credentials.
- After removing a resource, delete its leftover variables from `.env.local`.
- The install adds `neondatabase/agent-skills` into the repo (`.agents/`, `.claude/skills/`, `skills-lock.json`), **every time**. Move them out of the repo and decide (see SKILL.md rule 3). Free plan: 1 GB per project; vector embeddings can fill it.
- A first-time marketplace integration returns `userActionRequired` with a `verification_uri`: a human accepts the terms in the browser. Neon needed no step because the team already had it.

## Files: Blob
```bash
vercel blob create-store <name> --access private --region fra1 --yes
```
Without `--yes` the CLI returns `confirmation_required` as JSON. It links the store and writes `BLOB_READ_WRITE_TOKEN`.

## Email: Resend
- **The marketplace route collided with an account the user already had** (their zone already held Resend records for another subdomain) and stalled in the browser. Prefer the existing account.
- The user creates a **Full access** key at resend.com and stores it themselves: `vercel env add RESEND_API_KEY --cwd <project>` (value hidden; choose all environments). Never in chat.
- Pull it (`vercel env pull .env.local --yes`) and call the API from a script that never prints it: `POST /domains {"name":"app.example.com","region":"eu-west-1"}` → records. Free plan: 3 domains.
- Records Resend returned for a sub-domain `app.example.com` of a zone `example.com`: TXT `resend._domainkey.app` (DKIM), MX `send.app` priority 10, TXT `send.app` (SPF), CNAME `rsend.app`. All on technical names, so they do not touch the site. Add each with `vercel dns add <zone> <name> <TYPE> <value> [priority]`, from a script (TXT values contain spaces and `=`). Works because the zone uses Vercel's nameservers.
- Verify: `POST /domains/<id>/verify`, then poll `GET /domains/<id>`; it took about 90 s.
- **Narrow the key**: `POST /api-keys {"name":"…-send","permission":"sending_access","domain_id":"<id>"}`; test it with a send to `delivered@resend.dev` (Resend's sink, never delivered to a real inbox); replace the variable in every environment (value on stdin, `--sensitive --force`); only then `DELETE /api-keys/<old id>`.
- Remove a half-installed marketplace integration with `vercel integration remove resend --confirm-name resend` (after the person approves) once it has no resources.

## Variables
```bash
printf '%s\n' "$VALUE" | vercel env add NAME production --sensitive --force   # same for preview, development
vercel env pull .env.local --yes
```
Generate secrets locally (`secrets.token_bytes(32)`) and pass them on stdin, never in arguments or chat. Config (non-secret) values use `--no-sensitive`. App URLs: production at the real domain, development at `http://localhost:3000`, preview left to Vercel.

## Record it
`data_residency.py add` one row per service (region, transfer basis, DPA "to verify"); `render`. Services without a known EU region are flagged, not blocked. Write `docs/infrastructure.md` (what, where, how, open risks, lessons): names and ids only, no values.
