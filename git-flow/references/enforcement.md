# Enforcement — what stops a shortcut, and what cannot

Only GitHub's rules bind everyone. The local layers save time by refusing early; assume they can be walked around.

| Layer | Binds | Stops |
|---|---|---|
| **Rulesets** (`gitflow.py protect`) | everyone who pushes, admins included: the bypass list is empty | direct and forced pushes, deleting `main`/`develop`/`support`, squash and rebase merges, merging without the checks or the approval, moving a release tag |
| **The gate** (`.github/workflows/git-flow.yml`, required) | every pull request into a long-lived branch | wrong source, wrong version, unreleased work smuggled into a hotfix or release, a release missing something from `main`, an untagged predecessor |
| **Audit** (same workflow, daily) | nobody; reports | a missing tag or back-merge, a release tag on a stray commit, several releases open, stale branches |
| **Publish** (same workflow, after a merge into `main` or `support/`) | nobody; does the last step | a forgotten tag, a tag on the wrong commit. It refuses what did not come from a release or hotfix pull request |
| **Agent hook** (`.claude/settings.json`) | Claude Code sessions in the repository, **not the cloud threads of a claude.ai Project** ([below](#in-a-cloud-thread-the-hooks-do-not-run)) | the same things before they run, `--no-verify`, `--admin`, API calls and edits that change the rules |
| **`pre-push`** | clones that enabled it | pushes to a long-lived branch |
| **Session notice** (`gitflow.py session`, in `.claude/settings.json`) | nobody; tells the user and the agent | a clone where `pre-push` was never turned on, or was turned off, going unnoticed. Claude Code only, and silent on GitHub Actions. It turns nothing on by itself |

## In a cloud thread the hooks do not run

A cloud thread of a claude.ai Project [does not run the hooks](https://code.claude.com/docs/en/claude-projects.md#what-threads-pick-up-from-your-repositories)
in a repository's `.claude/settings.json`, nor its permission rules; a cloud session with several repositories does not run them either (read 2027-01-02). Nothing says so in the thread. So there:

- **The agent hook refuses nothing**, and the session notice does not speak. The same holds for the hooks of `registry-intake` and of the primitives guard.
- **`pre-push` is off** in the fresh clone until someone turns it on: `git config core.hooksPath .githooks` at the start
  (husky does it by itself when the packages are installed).
- **What still holds**: GitHub's rulesets and the required checks, where the plan enforces them, and the checks that `gitflow.py` makes by itself
  (`ready`, `merge`). On a free private repository only the second is left, and only for who goes through it: in a thread, merge with `gitflow.py merge` and nothing else.
- **To have the hooks**, run the thread as a Remote Control session, on the user's computer.

## Shortcuts considered

| Shortcut | What happens |
|---|---|
| Push to `main` or `develop`, or merge locally and push | the ruleset refuses it. GitHub accepts a local merge only when it is an open pull request's own, already green and approved |
| Name a feature branch `hotfix/1.2.1` | the gate finds commits that live on `develop` |
| Open the pull request to `develop`, go green, retarget it to `main` | the required check is `git-flow (main)`; a green `git-flow (develop)` does not count |
| Change the rules in the same pull request | the gate reads `gitflow.py` and `config.json` from the default branch |
| Merge after `ready` said no, because a pipe hid its exit code or nobody read its lines | `gitflow.py merge` checks again in the same run that merges, and `ready` ends with one line that says no by itself. The agent hook refuses the other ways (§Who merges a change to the checks, for what is left) |
| Rewrite the workflow file in the same pull request | **not stopped by the check itself**: `pull_request` runs the pull request's copy. `ready` refuses it, so agents leave it to the user; where GitHub enforces, the code owner's review is needed (approvals ≥ 1) |
| Copy the gate's job name into another workflow | the real job still runs, and must pass |
| Post a green status by hand | the ruleset accepts the check only from GitHub Actions |
| `[skip ci]` | the gate does not run ([docs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/skip-workflow-runs)): the required check stays pending, and `ready` finds it missing |
| Push after the approval | approvals are dismissed, and the last push needs someone else's |
| Skip the back-merge | the next release is refused: `main` is not contained in it |
| Merge with `--admin` | no bypass list, nothing to use |
| Weaken `config.json` or the workflow through a pull request | it needs the code owner's approval (`--owners`, approvals ≥ 1) |

## Which plan

From [GitHub's documentation](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets), read 2026-12-28. The older branch protection rules have the same limits, so they are not a way around it.

| Plan | Public repository | Private repository |
|---|---|---|
| Free (personal account or organization) | enforced | **not available: a convention** |
| Pro, Team, Enterprise Cloud | enforced | enforced |

`gitflow.py enforceable` asks GitHub. When the answer is no, this is what is left:

| Still there | Holds against | Does not hold against |
|---|---|---|
| the gate and the project's CI, red or green on every pull request | not noticing | someone who merges anyway |
| `gitflow.py merge`, the only way an agent merges: it stops on any red or running check, and the merges that need the user's yes | agents that follow `AGENTS.md` | an agent or a person that merges another way, or that writes a yes nobody gave. It knows files by name: a price rule in `utils.ts` passes |
| the agent hook and `pre-push` | direct pushes from a clone that has them, merges that do not go through `gitflow.py merge` | another clone, the GitHub website, an agent started outside the project's folder, a cloud thread of a claude.ai Project, a script that calls GitHub |
| the daily audit, red with a mail from GitHub | a direct push, a squash, a forgotten tag or back-merge staying hidden | the mistake itself: it speaks afterwards. A pull request merged while red is not in it |

A repository that becomes private on a free plan
falls into this case: run `verify` after such a change.

## Before a private repository becomes public

It cannot be taken back: a copy made in the first minute stays. So first look, then show the user one list of what everyone would
read, with what you found in each, and ask. Never do it as a step of something else.

| Becomes readable | Look for |
|---|---|
| the code, `.workflow/` included | the PRD, business rules, prices, customers' names; keys (`app-security` scan) |
| **the whole history**, every branch and tag | what was deleted is still there: keys, data, old names |
| issues and pull requests, closed ones too, with every comment | security holes (`kind: security`), customers, internal talk |
| [the history and logs of Actions](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility) | values printed by a job |
| releases and their files, the wiki | builds with test keys, internal notes |

By the same page, anyone can then fork it and the push rulesets are switched off: run `verify` after. A key that was ever in it is
revoked before, not after. Open security issues move first (`bug-triage/references/security.md`). When the list is long, propose a new
public repository with only the current code: the history stays private.

## The user's yes: what an agent may then do

With `"protections": "agent"` the user has said yes once, for this repository. The agent then, without asking:

| It may | It may not, and asks |
|---|---|
| make `develop` the default branch, when it is still `main`, allow merge commits only, let GitHub delete merged branches | change any other repository setting |
| create the five rulesets from the `config.json` merged on `develop` | apply a `config.json` that is not merged |
| apply them again after a reviewed change that tightens them, or when one is missing | loosen a live rule, even if the merged file says so |
| run `verify` and record it | delete a ruleset, add a bypass, or switch back on what a person switched off |

`protect --apply --agent` checks all of this on GitHub before the first write. With or without `--agent`, `protect` refuses
to require a gate that GitHub does not start, because no pull request could then be merged. The agent hook lets only that form
through; without the user's yes it refuses every `--apply`. The yes does not cover merges, releases or tags.

It is a guard against mistakes, not a wall: an agent that can apply rulesets has admin rights, and could change them
another way. Where that matters, choose `user` and give the agents an identity without admin rights.

## What remains, and who holds it

- **An admin can edit or delete a ruleset.** No repository setting prevents it. So agents get an identity **without
  admin rights**, and an organization can define the rulesets above the repository. `verify` shows a loosened rule;
  run it when access changes and before each release.
- **An agent acting as the user is the user to GitHub.** With one shared account, either nobody can approve (an
  author cannot approve their own pull request) or approvals are 0 and the review is a promise. A machine user or a
  GitHub App for the agents makes the user's approval mean something. This matters more than any hook. At night the planned
  features are opened by that App (`project-infra-setup/references/agents-app.md`); in a session the agent is still the user.
- **`--approvals 0`** also switches off code-owner review: a pull request that weakens the gate can then merge once
  its checks pass. Read those yourself.
- **Private repository on a free plan**: no wall at all, see *Which plan*.
- **The agent hook reads command text.** A script that pushes gets past it and meets the ruleset. It fails closed
  (`onFailure: "block"`, Claude Code ≥ 2.1.295; older versions let a crashed hook through). Other runtimes have no
  hook: `AGENTS.md` and GitHub are their layers.
- **The publish job writes with GitHub's own token**, `contents: write` for that job only, and runs only code already merged.
  What it creates [starts no other workflow](https://docs.github.com/en/actions/tutorials/authenticate-with-github_token): a
  project that deploys or publishes a package on a tag or a release must do it on the push to `main` instead.
- **A tag made by hand** can still land on the wrong commit; the audit names it, and it cannot be moved afterwards.
- **Merge queue** is not wired: the gate does not run on `merge_group`, so a queue would wait forever.
- **Disabling Actions** or the workflow leaves the required check pending: merges stop, they do not slip through.

## Who merges a change to the checks

The user, by pressing Merge: not an agent, not with a yes in chat, not when a second agent has read it. Whoever can change the check
can pass it, and `ready` and `merge` have no `--yes` for these files. It is true whatever branch the pull request goes to.

**One exception, an update of git-flow that is identical to dev-flow's** (Luca, 2026-12-31). `merge` lets an agent merge it into `develop` when the whole project, with the pull request merged in, is
exactly the project plus what `setup` writes at a commit of dev-flow's main branch, with a higher version than the one there. It makes the comparison itself, with dev-flow's files read from its repository
and nothing taken from the pull request. Everything else stays the user's: another file in it, a choice in `config.json` (new keys that `setup` adds too), a copy the project had changed, a release that
carries the update, dev-flow out of reach. When it refuses, it says which. To make the comparison it runs `setup` as dev-flow's main branch
has it, at the commit that it then names, with none of this machine's variables: a commit fixed in advance could not know the next version, so what is trusted here is that branch. The checks, the security review and the other questions are asked as always.

- **Run it with dev-flow's own copy, from the project on `develop`**: `python3 <skills>/git-flow/scripts/gitflow.py merge --repo <owner/name> --pr <n>`, never with the one in the pull request's branch.
- Nothing else in that pull request: what `setup_design_lint.py` or another skill writes goes in one of its own.
- Afterwards tell the user in one line what will be stopped, or allowed, that was not before.

What an agent does: a pull request with nothing else in it; one comment that says in plain words what will be stopped, or allowed, that was
not before; the tests of the new copy. Then one message with the link, and other work meanwhile. Nothing else waits for it: work that
needs the new check goes in a pull request after it.

On a real project (mini shop, December 2026) an agent merged one by mistake: `ready` had refused, but its output went through `| tail`, which
threw the exit code away, and the user had said yes in chat. What holds now, and what does not:

| | Guarantee |
|---|---|
| `gitflow.py merge` | **full, for who uses it**: it checks and merges in one process, on the exact commit. A pipe, a yes in chat or a hurry cannot get such a change through |
| the agent hook | **good, not full**, and absent in the cloud threads of a claude.ai Project: Claude Code sessions opened in the project, with the updated hook merged, cannot use `gh pr merge`, the merge API, GraphQL, `curl` or a GitHub tool. It reads the command as the shell would, and what it cannot know before the command runs counts as a merge into this project. It does not see what a program or a saved script does once it has started, another runtime, or a session opened in a folder above: there only a GitHub rule can hold |
| GitHub, agents on the user's own account | **none on who merges**: for GitHub the agent and the user are one person. No required check, review, environment or ruleset can let one in and keep the other out. A rule that stops the agent stops the user too |
| GitHub, agents on **their own** account or App, without admin rights | **real**, where GitHub enforces rules (§Which plan): with `approvals` ≥ 1 and `--owners` naming the user, GitHub refuses the merge until the user has approved on GitHub |

The user's permission for what was built with nobody there (`SKILL.md`) is one of these files, so the same table says what it is worth: no agent can merge it with `merge`, and `merge` counts it only
when a pull request brought it into `develop` and a person's account merged that one. What `feature-build` and `app-security` wrote on a pull request are comments: an agent with the user's account can write a
reading that nobody made.

So with one shared account this is protection against mistakes, not against an agent that sets out to get past it. Only the last row is a wall.

## GitHub starts no check at all

`ready` says "never started": a payment failed, or the month's included use of Actions is finished. On private repositories with a free plan it can come back every month. With no payment method GitHub
blocks Actions [until the next billing cycle](https://docs.github.com/en/billing/concepts/product-billing/github-actions) (read 2026-12-31); a failed payment stays until the owner settles it.
What counts is a check that really started for this commit and ended well, wherever the project runs its checks: the machine can change, this rule does not.

**Where the project has `checks_here`** (next section), `merge` runs the checks itself for ordinary work into `develop`: points 1 to 4 are then only for what it does not cover,
a release and the pull requests that change the checks. Where it has not, tell the user once that it exists.

1. **Tell the user once**, not at each pull request: nothing was tested, nothing in the code is wrong, and which of the two it is can be read on `https://github.com/settings/billing` (an organization has
   its own page). Do not propose a paid plan, nor take for granted that they will pay: with no payment, the wait is until the new cycle, and the points below are for that wait.
2. **Try the change yourself, on the last commit**: a clean checkout of it, and the same commands that the CI job runs, in its order.
   No CI job on this branch yet: those of the pull request that brings it. A script that the branch does not have (`test:run`) goes under *non provato*, it is not a red. On the setup's own pull request the
   gate has nothing to say: it reads the rules from `develop`, where they are not yet, and answers "nothing is judged". Do not report that as a check that passed. The browser: next section. Write in the pull request:
   > GitHub non ha avviato i controlli (pagamento o quota). Questa è una prova dell'agente, non il controllo. Commit `<sha>` · comandi ed esiti: … · non provato: …

   A new commit makes it old: run it again. It tells the user what is known. **It is not a check: `ready` still says no, and so does `merge`.**
3. **The pull requests stay open and complete**, and you go on with other work. **No agent merges, not even with the user's yes in chat**, documents included.
4. **The user who does not want to wait can merge, by pressing Merge on the page**, and it is theirs to decide: say that GitHub checked nothing, and give them the link and the comment of point 2. The pull
   request of the setup is the same: the user merges it anyway. Say it once and do not press: into `main` it also publishes, with nothing tested by GitHub.
5. **When GitHub starts again**, before any other merge: the checks on `develop` (`gh workflow run <the CI workflow> --ref develop`, or `main` without git-flow) if something was merged meanwhile, and red there
   comes first. Then bring `develop` into the open pull requests, so that their checks run on what is there now. Nothing merged meanwhile: run again the checks that never started.

## The project's checks, run by `merge` itself

For a **private** repository that pays nothing: GitHub's minutes end, or a payment fails, and no check starts. With `checks_here` in `config.json`, `gitflow.py merge` runs the
project's checks where it is started, normally the project's cloud environment, in a closed environment, and merges **into `develop`** only what passed. Without that key nothing changes. Luca chose it on 2026-12-31.

```json
"checks_here": {
  "run": ["pnpm install --frozen-lockfile", "pnpm typecheck", "pnpm lint", "pnpm test:run", "pnpm build"],
  "env": {"DATABASE_URL": "postgresql://placeholder:placeholder@localhost/db"},
  "minutes": 30
}
```

`run`: the commands of the CI job, in its order, each in its own `bash`. `env`: made-up values only, the file is in the repository. `minutes`: for all of them together (30 if not said). `hosts`: see below.

| What it does not have to believe | Why |
|---|---|
| that an agent ran them, and what it says of them | nothing written before counts: `ready` and `merge` run them again each time, `merge` in the same run that merges |
| which commit it was | the one GitHub has for the pull request, merged with `develop` as it is now, in a new folder. If either moves meanwhile, it merges nothing |
| which commands | read on GitHub, from `develop`. A change to them changes the check: the user merges it |
| the gate | judged again here by the same rules, as `merge` does towards every long-lived branch, with or without `checks_here` |
| what a command compares with | the copy has no way back to GitHub, and still has `origin/<branch>` and `<branch>` for the base, `main` and `develop`, as they are now. A command that compares with something else must fail when it does not find it |

- **A check that GitHub did start still counts**, red or running. One that never started, or is not there, does not stop the merge: `merge` names it, and whether the commands cover it is for who writes them. A last commit that asks GitHub to skip the checks (`[skip ci]`) is refused. The security review and the user's yes are asked as always.
- **`bug-fix` and `feature-build`** ask the same of `gitflow.py try`, which asks first what `merge` asks before it runs anything, then runs only these checks: `fix.py gate` and `merge`, and `build.py ready`, from a clone of the project (`--root`). It is not a yes to a merge. A change to the checks is tried
  like any other, because trying it gives it nothing more: the commands are `develop`'s, and whoever merges asks again whose merge it is.
- After the merge it writes on the pull request the commit, the commands and how long they took. That comment is for people: no program believes it.
- **It takes minutes.** Run it in the background, or with a long time limit, and read its last line. `ready` runs everything too: to merge, go straight to `merge`.
- **The commands run in a closed environment**, or they do not run. In it there are the system's programs, to read, one folder to write in, with the copy and an empty home, and nothing of who runs
  `merge`: no variable, file, process or socket. Of `/etc` it has what programs need to start, of `/opt` the programs on the `PATH`, of a person's folders only the programs themselves, of the clone the pull request, `main` and `develop` as they are on GitHub:
  no other branch, no tag. The git settings of the machine do not count: a file kept by Git LFS stays a pointer. It is made with `unshare` and `setpriv`, which a Linux machine and a cloud environment have. Elsewhere, a Mac included, `ready`, `merge` and `try` say so and
  run nothing. Docker cannot be reached from it. It is not a virtual machine: a hole in the kernel would open it, and only `minutes`, and 8 GB for one file, limit what it uses.
- **Its network reaches only the places packages come from**: the npm and Yarn registries, Playwright's, Prisma's engines, Google Fonts; encrypted, and by those names. `"hosts": ["name.example.com"]` in
  `checks_here` adds others, whole names, and the user merges it as any change to the checks. The places that hold code and accounts, GitHub first, are never opened. A command that fails for this says which
  name was refused. The npm registry also takes what is sent to it, and what is sent is encrypted: this limits the places, not
  what leaves, which is why nothing is in there but the project's own code. Next's telemetry is one of the refused: set `NEXT_TELEMETRY_DISABLED` in `env`.
- **Nothing is kept from one run to the next**: packages and the browser are downloaded each time, so that one pull request leaves nothing for another.
- **Who may take a check away**: a pull request that touches `.github/workflows/` or `.github/actions/` is the user's to merge, because here a check that is not on GitHub does not stop it.
- **What it cannot do.** GitHub enforces nothing here, so an agent that merges another way passes, as before (§Which plan). A pull request can weaken a script that a command calls, as it can with
  GitHub's checks: that is for who reads the diff.
- **Where an agent may not read the commit statuses** (HTTP 403), GitHub's own verdict has to be clean. So with `checks_here` the `git-flow` workflow does not start on pull requests into `develop`, where `merge`
  judges the same rules: a check that never starts would make every one `unstable`, and a red status of another service would look the same. A pull request opened before that needs `develop` brought into it, once. The other workflows must not start there either (point 4 below).
- **Not covered**: a pull request into `main`, a release or a support line, and the publish job, wait for GitHub (`references/runbooks.md` §Publish by hand). The door wants GitHub's checks too, and so
  does every run with nobody there: it holds keys, and the pull request's code must not run beside them. A public repository ignores the key: Actions are free there. Where GitHub can hold the rules (§Which plan) the two do not go together: `protect` and `verify` say to take the key out.

**Tried on a real project**, fitness game, 2026-12-31: five green pull requests merged in 39 to 45 seconds each, browser tests included; one made red on purpose refused in 10. There the commit statuses
could never be read (HTTP 403). In the closed environment, on a small Next.js project the same day: install, build, types, browser download and a browser test in 24 seconds.

**Turn it on**, with the user's yes, in one pull request that they merge, after the setup's. The one that brings the CI job is the right one. A branch born before it needs nothing: it is tried merged
with `develop`, so the scripts are there.

1. Take the commands from the CI job. A service container becomes a command that starts the same program from the
   machine's own, without Docker. If there is none, say which checks are left out before asking.
2. Try them all where agents work, in a clean clone. What passes only on one machine is not ready.
3. **The browser** has to be the one of the project's Playwright, not the one the machine happens to have: put `pnpm exec playwright install chromium` before the tests (`--with-deps` wants administrator
   rights). It does not write among the machine's own browsers: `merge` drops `PLAYWRIGHT_BROWSERS_PATH`, and a project that wants a place of its own says it in `env`. What that variable, or `PATH`, names under the machine's `/tmp` is not there either: the room's `/tmp` starts empty, and `merge` says what it left out. It downloads from `cdn.playwright.dev`, which a cloud environment may refuse (seen on 2026-12-31, HTTP 403): the user adds that host to the environment's allowed ones. It then sends to `storage.googleapis.com` (seen on 2026-12-31): put that name in `hosts`. Until then, either leave the
   browser tests out and say so, or point `launchOptions.executablePath` in `playwright.config.ts` at the browser that is there, by a variable set in that one command: another version than GitHub's, and that is said too.
4. In `ci.yml`, so that ordinary work asks GitHub for nothing: `pull_request: branches: [main, 'release/**', 'support/**']`, and no `schedule`. Keep `push` on `main` and `workflow_dispatch`.
5. Write `checks_here`, run `gitflow.py setup` again (it tells the agents in `AGENTS.md`, and takes the gate's workflow off pull requests into `develop`), open the pull request. The same `setup` when the key is removed.

## Fields worth knowing

- `config.json`: `main`, `develop`, `tag_prefix`, `topic_prefixes`, `stabilise_prefixes`, `approvals`,
  `required_checks`, `stale_days`, `protections`, `publish`, `merges`, `checks_here` (only by hand). `agent-merges.json`, beside it, is the user's permission for what was built with nobody there (`SKILL.md`). The gate reads it from the default branch. A second `setup` keeps it as it is and adds only the keys it lacks:
  change it in a pull request, then `protect --apply` runs again (by the user when it loosens something). Only `protections` follows the
  latest recorded answer.
- `main`, `release/*` and `support/*` need the branch up to date with its base; `develop` does not, or every merge
  would restart everyone else's checks. The project's own CI on `push` to `develop` catches two pull requests that
  only break together.
- A required check that a path filter skips stays pending and blocks: the jobs passed with `--check` run on every
  pull request.

## Verified, and not

`scripts/test_gitflow.py` runs the gate, the audit, the hooks and `setup` on real repositories with a real `origin`.
The rulesets were written from GitHub's documentation (2026-12-26) and applied for the first time on a real repository
on 2026-12-28: the user ran `protect --apply`, all five were created and `verify` came back clean. **Not run on GitHub
yet**: `protect --apply --agent` and the publish job, tested with real git and an in-memory GitHub only. On each project the proof stays Step 2.7 of
the skill, the refused throwaway pull request. One thing to watch
there: that the ruleset lets the first push create a `release/` branch at a commit already on `develop`. The Actions
app id (15368) was read from this repository's own check runs.
