---
name: git-flow
description: >-
  Give a project that needs it the git-flow branching model, and make it hold: `main` is production, work lands on `develop` through pull requests, `release/X.Y.Z` and `hotfix/X.Y.Z` are the only way into `main`, fixes move between lines with cherry-pick. Built on Vincent Driessen's original post and the official Git and GitHub docs, for large projects with several people and several agents: a required check, GitHub rulesets with no bypass, git and agent hooks. Opt-in per project; a simple web app gets GitHub flow. Triggers: "git flow", "gitflow", "hotfix", "cherry-pick", "release branch", "branching strategy", "back-merge", "proteggi main", "strategia di branch". Not for: solving a merge conflict (`dev-flow/references/merge-conflicts.md`), wiring CI (`module-add` ci), making CI fast (`ci-speed`), shipping the build (`vercel-deploy`, `rn-eas-deploy`), progressive rollout (`release-intelligence`), reviewing a diff (`spec-review`).
---

# git-flow — a branching model that holds under many hands

One invariant carries the rest: **`main` only ever receives a tagged release, and everything on `main` is in the
next one.** Every rule below keeps it true, and each rule that can be code is code (`scripts/gitflow.py`).

**First, once per conversation**: `python3 <skills>/dev-flow/scripts/version_check.py <root>`, and tell the user at once what is behind
(`dev-flow/SKILL.md` §First, at the start of every job). What waits for the user is told at once, and again until it is
settled: `dev-flow/references/telling-the-user.md`.

## Pick the mode

| State | Go to |
|---|---|
| `.github/git-flow/config.json` exists | **Work** below; run the step the user asked for. Its copy is older than this skill: also §Updating a project |
| It does not, and the user wants git-flow or is choosing a strategy | **Step 1** |
| It does not, and the user wants a branch, a pull request or a cherry-pick | do that on the project's own flow; adopt nothing |

## Step 1 — Does this project need it?

Git-flow is opt-in. Its author says so himself: for continuously delivered software he suggests "a much simpler
workflow (like GitHub flow)", and keeps git-flow for software that is explicitly versioned or has several versions
in the wild.

| The project | Recommend |
|---|---|
| A web app deployed on every merge, one version live | **GitHub flow**: a branch, a pull request to `main`, delete the branch |
| Versioned releases, a release window or client acceptance, store releases, several versions supported | **git-flow** |
| A monorepo whose packages release on independent versions | GitHub flow: the gate here knows one version per repository |

On a dev-flow project the user usually chose already, before the scaffold: read `meta.json#stack_config.git_flow` and
do not ask again. Otherwise recommend one with its reason, wait for the user's words, and record them with
`dev-flow/scripts/git_flow.py decide <root> --model git-flow|free --user-said "<their words>"`, with `--asked` and `--option` for what they were shown (git-flow: plus
`--protections agent|user`, asked in the same question); `setup` refuses a
dev-flow project without that record. In an autonomous run take `free` with `--assumed`. For `free`, stop here:
install nothing; GitHub flow is the habit to suggest, with `main` protected (`docs/loop-engineering.md` §2).

## Step 2 — Set it up

**When**: as soon as the choice is made and the repository exists, the scaffold not needed; at the latest before the first pull request with code. Until then
`gitflow.py merge`, this skill's copy, lets in only pull requests of documents (`.workflow/`, `docs/`, the README) with nothing red, and refuses the rest. A CI
job that comes later is added to `required_checks` in `config.json`, in a pull request that the user merges. **A refusal is never a reason to merge another way**: it
says what is missing.

Read `references/enforcement.md` first: it says what each layer stops and what it cannot. Then find out whether GitHub
can enforce the rules here, and tell the user before any work. Expect the answer to be no: a private repository on the free plan is the normal case.

```bash
python3 <skills>/git-flow/scripts/gitflow.py enforceable --repo <owner/name>   # 0 yes, 1 no (a convention), 2 unknown
```

1. Ask who can approve a pull request. Agents that open pull requests as the user leave nobody else to approve
   them: recommend a separate identity for the agents, without admin rights. Only if the user declines, `--approvals 0`.
2. Create the integration branch if it is missing: `git push origin origin/main:refs/heads/develop`. On a dev-flow
   project set the repository up now, new or not, before the gate exists (§The repository's settings):
   `python3 <skills>/dev-flow/scripts/git_flow.py repo <root> --repo <owner/name> --apply`.
3. On a `chore/git-flow` branch cut from `develop`:
   ```bash
   python3 <skills>/git-flow/scripts/gitflow.py setup <root> \
     --owners @<reviewer> --prefix claude/ --check <the CI job that must pass>
   ```
   Without `.workflow/meta.json`, add `--user-said "<their words>"` and `--protections agent|user`. `--prefix` once per prefix the project's agents and bots use; `--check` once per required CI job, spelled as
   the pull request shows it.
   **It exits 1 and ends with "NOT FINISHED" while the default branch is not `develop` or the security reading is not ready on this machine.** It
   gets the reading ready itself (`app-security`'s pinned copy and its reader). Settle what it names and run it again before any other work: missed, `Closes #n` closes nothing and
   the first pull request with code waits for a reading that cannot start. What this environment may not do goes to the user at once, with the line it prints.
4. Point the project's CI at the new branches: `pull_request` with no `branches` filter, `push` on `main`, and `develop` twice a day by the clock (`module-add/references/module-ci.md` §Minutes).
5. Open the pull request to `develop`. Before you ask the user to merge it, run `gitflow.py ready` on it, from its branch: that it changes
   the checks is expected, anything else comes first. **"never started" means that GitHub ran nothing**, for a payment or a spending limit: say that first, with the line it prints. Red like that is not a
   mistake in the code, and it is never a yes. `enforceable` and `verify` say it too. What you try yourself, what you write in the pull request and who can merge meanwhile: `references/enforcement.md` §GitHub starts no check at all.
   **Its `Closes #n` works only if `develop` is already the default branch**, which point 2 does: `gh api repos/<owner/name> --jq .default_branch`. If it still says `main`, do point 2 before the merge; where
   this environment may not, close that issue by hand after it.
   **Until the user has merged it, no pull request with code goes in**: `merge` refuses it. Tell them once, with the link, that this one holds up the rest, and go
   on: open the others towards `develop` and leave them open. After the merge bring `develop` into each one, or the gate does not start on it.
6. **Turn the protections on.** Who does it was decided with git-flow: `meta.json#stack_config.git_flow.protections`,
   copied into `config.json`. Never ask it again. Missing on an older project: ask once and record it
   (`dev-flow/scripts/git_flow.py protections`), then run `setup` again and merge that pull request.
   First check that the host's production branch is set to `main` by name. Then:
   - **`agent`**: run it yourself, without asking, and say it is done. It applies the repository's settings
     and the rulesets as merged, and refuses to loosen them (`references/enforcement.md` §The user's yes).
     ```bash
     python3 .github/git-flow/gitflow.py protect --repo <owner/name> --apply --agent
     ```
     **The yes is not the access**: a cloud environment or a token without admin rights may be stopped even so. Do not
     look for a way around it: hand over the line below, already filled in, and say why.
   - **`user`**: give them one line, filled in, for a terminal where `gh` is logged in as an admin. It needs no clone, does
     settings and rulesets together, and can be pasted again at any time:
     ```bash
     d=$(mktemp -d) && gh repo clone <owner/name> "$d" -- -q -b develop && python3 "$d/.github/git-flow/gitflow.py" protect --repo <owner/name> --apply
     ```
   After a handover go on with other work. When the user says it is done, check it yourself with step 7; their pasted
   output is a good sign, not the proof. If `verify` cannot see the bypass list with your token, say that this one line
   rests on their output.
7. Prove it: `gitflow.py verify --repo <owner/name>` exits 0, and a throwaway pull request
   to `main` is refused by GitHub. **It gets its own branch and its own commit**, never the branch of real work: checks
   belong to the commit, so its red would show on the real pull request too and block it.
   ```bash
   git fetch origin && git switch -c feature/gate-proof --no-track origin/develop
   git commit --allow-empty -m "Prove that the gate refuses this" && git push origin feature/gate-proof
   ```
   Open it with base `main` and a title that says it is a test meant to fail, see the refusal, close it, delete the
   branch. On a dev-flow project record it with
   `dev-flow/scripts/git_flow.py repo <root> --repo <owner/name>` (without `--apply` it only reads): until then `show_state.py` keeps naming the step.

Done when `setup` says nothing is missing, `verify` is clean and the refusal was seen. Until then say **"installed, not enforced"**.

### The normal case: a private repository on the free plan

`enforceable` exits 1: GitHub enforces nothing, and the free safeguards do the work. Do everything above, step 6 included: the same command
applies the settings, which are free, and exits 3 because there are no rulesets to add. Then:

1. Tell the user once, plainly, what still protects the branches and what does not: "I controlli partono su ogni pull
   request e diventano rossi, gli hook fermano i push diretti da questo computer e gli agenti non uniscono senza controlli
   verdi. Ma GitHub non blocca nulla: chi unisce a mano, o salta gli hook, passa; il
   controllo di ogni giorno lo segnala dopo." Do not propose a paid plan or a public repository; if the user asks how to
   have real blocks, `references/enforcement.md` §Which plan.
2. Record it: `dev-flow/scripts/git_flow.py repo <root> --repo <owner/name>` reads it back and writes it down.
   `show_state.py` then repeats it, and nobody asks again.
3. **An agent merges only with `gitflow.py merge --repo <owner/name> --pr <n>`.** It asks GitHub whether the gate
   and every required check are green on the last commit. Missing, running or skipped is a no, for the user's hurry too. The
   agent hook refuses every other way to merge.
4. Enable the `pre-push` hook in every clone (`git config core.hooksPath .githooks`; husky does it by itself, once `setup` has run after `husky init`), the
   user's included: give them the line. A new copy does not have it, and git says nothing: Claude Code says it at the start of
   each session there (`gitflow.py session`), and other tools do not.
5. Prove the gate runs: the throwaway pull request of step 7, on its own branch and commit, turns red. Close it.
6. If the plan changes, run `enforceable` again and finish step 6.
7. **GitHub's free minutes end, or a payment fails**: with the user's yes, `merge` can run the project's checks itself, for work into `develop`.
   `references/enforcement.md` §The project's checks, run by `merge` itself.

### The repository's settings

A default on every repository that uses git-flow, on every plan, private and free included. They are part of the user's
one yes to git-flow, never a question of their own:

| Setting | Why |
|---|---|
| default branch `develop` | pull requests start with the right base, the gate runs from there, `Closes #n` works |
| merge commits only: squash and rebase off | the back-merge relies on the ancestry. On the free plan this is the one rule GitHub really enforces |
| merged branches deleted by GitHub | nobody has to remember it (§After the merge, the branch goes) |

**A bot that reviews pull requests** (CodeRabbit and the like) usually reads only those towards the default branch, and no draft. While that is still `main`,
work towards `develop` gets no review and nothing says why. With `develop` as the default it does; otherwise name it in the bot's own file, for CodeRabbit
`.coderabbit.yaml`: `reviews: auto_review: base_branches: ["^develop$"]`
([its docs](https://docs.coderabbit.ai/configuration/auto-review)). Read its comment first: a free plan can have a reason of its own, such as
"fewer than 10 stars" on a public repository (seen on 2026-12-30), and then only its *Trigger review* box starts one. Its silence is never a yes, and no merge waits for it unless the user made it a required check.

**New repository**: at creation, by `project-infra-setup` or right after the user made it by hand. **Existing one**: the same
command; it changes only what differs. For a project whose git-flow is older than this, first
§Updating a project. Without dev-flow, `gitflow.py protect --apply` does it with the rulesets. `verify` reports a setting that changed.

### Updating a project

Each project runs its own copy of the gate, so a change here reaches it only through a pull request. The user does not
have to remember it: `dev-flow/scripts/version_check.py` compares the two copies. Without dev-flow, compare the line `VERSION =` of
`.github/git-flow/gitflow.py` with this skill's; none means older. When the project's is lower, propose the update in one line.

1. On a `chore/git-flow-update` branch from `develop`: `python3 <skills>/git-flow/scripts/gitflow.py setup <root>`. No other
   option: `config.json` keeps every choice already made, and `setup` names the ones that did nothing. Without
   `.workflow/meta.json` it still wants `--user-said` and `--protections`.
2. **Tell the user what changes for them**, from the new keys `setup` prints and the diff of `AGENTS.md`: `merges` is who merges
   ordinary work, `publish` is who tags a release. A new `SessionStart` line in `.claude/settings.json` only
   warns, when a copy of the project has the git hook off. A new `.github/security-review.json` means that from the merge on agents
   do not merge without the security review's answer (`app-security`). `setup` adds the reader that can only read, for the same pull request, and
   ends with "NOT FINISHED" when something is missing, as in Step 2.
3. Pull request to `develop`, with nothing but what `setup` wrote. An agent merges it when it is identical to dev-flow's and changes no choice in `config.json`: `merge`, run with this
   skill's copy from the project on `develop`, looks and says so. Otherwise the user does (`references/enforcement.md` §Who merges a change to the checks). After the merge run `verify`. A project already protected stays so; a setting that is new here
   shows as missing, and Step 2.6 says who applies it. For `user`, clicking works too:
   `https://github.com/<owner/name>/settings`, *Pull Requests*: only *Allow merge commits* and *Automatically delete head branches* on.
4. **Publishing starts with the first release cut from `develop` after that merge**: the job runs from the commit that lands on
   `main`. A hotfix cut from an older `main` does not have it: `references/runbooks.md` §Publish by hand.

**Making a private repository public** is never in the user's yes to git-flow. Before it, tell them what everyone would read:
`references/enforcement.md` §Before a private repository becomes public.

## Work

| Step | From | Into | Name |
|---|---|---|---|
| Any task | `develop` | `develop` | `feature/…`, `fix/…`, `chore/…` |
| Prepare a release | `develop` | `main` | `release/X.Y.Z` |
| Fix what a release broke before it ships | the release | the release | `fix/…` |
| Repair production | `main` | `main` | `hotfix/X.Y.Z` |
| After every merge into `main` | `develop`, or the open release | the same | `backmerge/X.Y.Z` |
| Patch an old version | its tag | `support/X.Y` | `hotfix/X.Y.Z` |

- Every merge: `gitflow.py merge --repo <owner/name> --pr <n>`. It checks and merges in one run, so a refusal cannot be lost between
  the two, and applies the rule of the branches itself, towards every long-lived one, whatever GitHub's check says or does not say; `ready`, same options, only checks. Never `gh pr merge`, the API or a GitHub tool. Who decides is in *Who merges*, below.
  The project's copy has no `merge` (older than version 8): run this skill's copy from inside the project, same options.
- A task: `git fetch origin && git switch -c feature/x --no-track origin/develop`, small commits, pull request with
  `--base develop`, merged with a merge commit, branch deleted at once (below).
- **The agent says when a version is ready, the user does not have to work it out**: when the last planned issue lands on
  `develop`, or the user asks, go through `references/release-readiness.md`, propose the release in a few lines, wait
  for the yes.
- Release, hotfix, back-merge, cherry-pick, support lines, reverts: follow the matching section of
  `references/runbooks.md` to its end. A hotfix is finished when it is published **and** back-merged.
- **Tag and GitHub release are made by GitHub** when a release or hotfix is merged (`git-flow publish`, in the workflow): nobody
  opens a page for it. The description comes from the version's section in
  `CHANGELOG.md`, in plain words, and `ready` refuses a release without it. Check that it happened; when it did not, `references/runbooks.md` §Publish by hand.
- Add, commit, amend, stash, force-push, and every way back from a mistake (reset, reflog, bisect):
  `references/everyday-git.md`. Read it before rewriting or discarding anything.
- The model rule by rule, with what we changed from the original: `references/model.md`.
- Production is down: roll back first (`vercel-deploy`), then cut the hotfix. The hotfix is the fast path; there is
  no faster one.
- Merging into `main` publishes the version, and anything that deploys goes live: both need the user's go-ahead for that
  release. One yes covers the merge, the tag, the release and the back-merge.

### Before the push, somebody else reads it

Each push of code pays for a run of the checks and, where there is a door, for its readers. A defect found after it costs another whole round: a pull
request of Mini Shop took five (2026-12-31).

1. A correction: search the whole code for the same defect, not only the places the issue names; correct those with the same cause, file the others. Then commit without pushing. Run the project's own checks here first: types, lint, tests. Where the project has `checks_here`, `merge` runs them all again on
   a clean copy: here the quick ones and the tests of what changed are enough. The reading is needed there too, those checks do not replace it.
2. From the branch: `python3 <skills>/git-flow/scripts/before.py --repo <owner/name> --closes <issue> --out <folder outside the project>`. It
   writes the texts the door's readers would get, on today's `develop`, and says how to have them read: a fresh agent for each (where `claude -p` is
   not signed in, a subagent that can only read), that gets that text and nothing from you. The comments of who can write to the project are in it: write the user's choices on the issue. It works without a door too, and without git-flow.
   `--asked <file>` with the request when it is not a GitHub issue (Jira, Linear, `sec:N`); `--base release/X.Y.Z` or `--base main` for a fix that
   goes there.
3. Look on the code whether each thing they say is so; in doubt, a test tells. What counts is the `verdict` and the `why`. Their `security: true` says only
   that the words may not be safe to publish, and in doubt they have to say it, also about a rule of a game: on an `ok` it asks for nothing more. For what is true: look for **the same defect in the rest of the change
   and in what uses it**, correct all of it, commit, and have it read once more. Twice is enough: then push, and write on the pull request, in your
   own words, what is still in doubt. A doubt about security that is still open is not pushed and not written there: tell the user in chat.
4. **One push with everything.** After a refusal, from the door or from a second agent, start again from step 1: never push a correction alone.

This is not a yes. The checks, the second agent and the door judge as before.

### Who merges

**The agent merges ordinary work into `develop`, or into an open release, as soon as `ready` says yes, with `merge`.** It does not ask;
it says so in one line. The user's yes to git-flow covers it. A yes is still needed, always in chat and never on a GitHub page
(only a change to the checks is merged there, by the user), for:

| Subject | Who recognises it |
|---|---|
| Money: prices, payments, discounts, refunds | `ready` stops on the file names; you read the diff |
| Personal data, sign-in, who may see or do what | the same |
| The database | `ready` always stops on a migration; a schema or a webhook you read |
| A rule of the product: what the app does, for whom, within which limits, when nobody asked for that change | **only you**: no name shows it. What the issue or `PRD.md` already asks for was decided |
| What agents obey: `AGENTS.md`, `CLAUDE.md`, skills, `.claude/`, `.mcp.json` | `ready` always stops. Where only the sections that dev-flow's scripts write changed, the copy of `registry-intake`, or the manual for trying the app, you read it: `--harmless "<which script wrote it>"` |
| The checks, a test taken away or turned off, the commands in `package.json`; the text of `PRD.md`, `PROJECT.md`, `CONTEXT.md` | `ready` stops on the file names; you read the diff. A check that asks for less, or a rule nobody asked to change, is the user's |
| A release: anything into `main` or `support/` | `ready` always stops |

These are the same limits as the user's permission below, from one list in the script. The permission leaves each of them to the user; here the agent that read the diff may settle the second row.
The rest of `.workflow/` and `docs/wireframes/` is the state of the work and stops nothing here.

- `ready` stopped on a name only (a colour on the payment page): `--harmless "<why>"`. The user said yes: `--yes "<their words>"`,
  for this pull request only. `merge` takes the same options and makes the same stops. Write the line it prints in the pull request. In doubt, ask.
- Ask one plain question about the change, not about the merge: "Lo sconto ora vale anche sui prodotti in saldo: va bene?".
  Go on with other work meanwhile.
- `ready` also stops when no check has tested the code, on a fork's pull request, and on a change to the enforcement
  files. That one **no agent merges, not even after the user's yes in chat**, unless `merge` finds that it is only an identical update of git-flow: give them the link
  (`references/enforcement.md` §Who merges a change to the checks).
- What only an eye can judge (a page's look, a text) does not hold a merge into `develop`: list it for the release, where
  the user tries the app (`references/release-readiness.md`).
- `app-security`'s light review (`app-security/references/change-review.md`) is started on every pull request into `develop` after its last push:
  it says by itself when it is not needed. `ready` refuses the merge without it. **GitHub's own merge button does not ask**: a person
  can still press it, and the red or missing `security-review` on the page is all that tells them.
- `spec-review` still runs before the merge; its open questions follow the table above. `bug-fix` keeps its own, stricter gate. What `feature-build` built with nobody there waits for the user's yes, one for each pull request: `merge` refuses it without `--yes`, or the permission below.
- A project that wants a yes for each merge: `"merges": "user"` in `config.json`.
- A project that wants a program to merge instead of the agent that wrote the code: `references/door.md`. Where `.github/door.json` says
  `"mode": "on"`, never merge into `develop` yourself.

### The user's permission for what was built with nobody there

Only when the user asks to stop approving those pull requests one by one. Ask once, with the limits below in the question, and record the answer, on a branch from `develop`:

```bash
python3 <skills>/git-flow/scripts/gitflow.py permission <root> --on --user-said "<their words>" --asked "<the question or option they answered>" --said-on <YYYY-MM-DD>
```

It writes `.github/git-flow/agent-merges.json`. Open a pull request with that file alone: **the user merges it, and that is the permission**. Before that it counts for nothing, and no agent
may merge it. Never write words they did not say. Git-flow must be at version 36 or later in the project: an update is a pull request of its own, first.

From then on `build.py ready` prints `gitflow.py merge … --by-permission`, which reads the permission on GitHub, from `develop`, and looks at each limit itself:

| An agent merges only | Always the user's |
|---|---|
| what `feature-build` built, every commit by the agent, for one issue | the checks: workflows, hooks, settings of the test and lint tools, the scripts they call, a test taken away or turned off |
| into `develop` | a release, and anything into `main` |
| finished for `build.py ready`, with every check green | what agents obey: `AGENTS.md`, `CLAUDE.md`, skills, `.claude/` |
| read by `app-security`, with a yes on the last commit | the product: `.workflow/`, `docs/wireframes/`, a rule that the second agent found, a choice that the issue only proposed |
| read by a second agent, with a yes on the last commit | work after a stage that has no yes (`scrum/references/planning.md` §Stages) |

Money, personal data, access and the database stop as in the table above. The file holds the words, the question and the date: a limit written there changes nothing, and the file with
anything else in it counts for nothing. Two things that every new feature writes do not stop a merge: the pages on how to try it (`.claude/skills/verify-*/features/`), and the measures of its screens in
`.workflow/board-checks.json`, when they are only measures and no exemption.
**What no name shows is still yours to recognise**: a rule of the product in an ordinary file goes to the user.

**A stop that the project decided** is a stage, or the program does not see it: `scrum/scripts/plan.py <root> stage --after <milestone> --question "…"`.

**Taking it back**: `permission <root> --off`, then push the change on the branch `chore/user-merges-again`. While that branch exists the permission does not count, so it stops
at the push and not at the merge; then the user merges its pull request. The user says stop in chat: no agent merges from that moment, and this is done at once.

### After the merge, look at `develop`

The checks run again on `develop`, where two pull requests that were green apart can be red together. Whoever merged reads them. Red
because of that merge: fix it or revert it at once, before anything else goes in, with no issue. A revert is an ordinary pull request
(`git revert -m 1 <merge commit>`), with the same checks. Red for another reason, or green only at the second try: one issue per cause,
never one per test, by `bug-triage/references/own-tests.md` where that skill is installed.

### After the merge, the branch goes

Part of the merge, not a clean-up for later: whoever merges deletes the branch right away. Its commits are in the target
branch, and GitHub can restore it from the pull request. `ready` prints the command, or why the branch stays:

| Branch | Delete it |
|---|---|
| `feature/`, `fix/`, `chore/`… and `backmerge/` | right after its merge |
| `release/X.Y.Z`, `hotfix/X.Y.Z` | after the merge into `main`, the tag **and** the back-merge: until then the branch is the reminder |
| one that another open pull request is based on | after moving that one: `gh api -X PATCH repos/<owner/name>/pulls/<m> -f base=<this one's base>` |
| one with commits after the merge, or not merged | no: ask whoever works on it |
| `main`, `develop`, `support/X.Y` | never (a support line: the user, at the end of support) |

`git push origin --delete <branch>`, then remove its worktree and the local copy (`git branch -d`). The first time on an
older project, delete what is already merged: the daily audit lists it. If this environment may not delete branches, give
the user the one command with all the names.

**GitHub does it alone** on every repository set up here, with *Automatically delete head branches* (`delete_branch_on_merge`,
[docs](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-the-automatic-deletion-of-branches), read 2026-12-28), on every plan. It works
whoever merges and from wherever, also where the agent's environment may not delete. What it does here:

- `release/` and `hotfix/` go at the merge into `main`. Nothing is lost: the tag and the back-merge start from `main`,
  and the audit still reports a missing one.
- A pull request based on the deleted branch moves to the merged one's base. Right for stacked work; wrong for a fix
  still open on a release, which would move to `main`: point it at `develop` first. `ready` names it.
- A second open pull request **from** the same branch is closed: `ready` names it too.
- `main`, `develop` and `support/` are safe where the rulesets hold. On a private repository on the free plan only the
  default branch is: never merge a pull request opened from `main` or `support/` (the gate refuses both). If it
  happened, restore the branch from that pull request.
- It does not delete what was merged before, nor a fork's branches.

## Several people, several agents

- **One issue, one pull request.** Several in one only when they cannot be merged or taken back apart: the same lines, or one is useless
  without the other. Then name each with its own word (`Closes #12, closes #13`: `Closes #12, #13` closes only the first), say in one line
  why they are together, and try the acceptance criteria of each. "They are small" is not a reason: one that has to be taken back takes the
  others with it. A bug is always alone (`bug-fix` refuses two).
- **One task, one branch, one worktree.** Two agents never share a branch: they push over each other.
  `git worktree add ../wt/<task> -b feature/<task> --no-track origin/develop`.
- **Short branches.** Split work that will not merge within days; hide what is unfinished behind a flag
  (`release-intelligence`). Renames and moves land first, before the others branch.
- **Bring `develop` in for a reason** (a conflict, an API you need), not daily: Git's own guide asks for
  "well-defined points". **Rebase when the branch is only yours, merge when it is shared or under review**
  (`references/runbooks.md` §Update a feature). Into `develop` it always enters with a merge commit.
- **Conflicts go to whoever wrote the change** (`dev-flow/references/merge-conflicts.md`).
- **One owner per release**: one person or agent cuts it, collects the fixes, checks that it was published and back-merges. One release
  open at a time.
- Before merging agents' work, the parallel build policy applies as is (`dev-flow/references/policies.md`).

## When something refuses

A refusal names the rule and the way through. Fix the branch and push again. `--no-verify`, `--admin`, a squash, a
renamed branch, a retargeted pull request, an edit to the gate, the hooks or the rulesets are never the answer, not
even when the user is in a hurry: tell them what blocks and what the shortest correct path is. If a rule is wrong
for the project, the user changes it through a reviewed pull request to `.github/git-flow/config.json`.
`NOT CHECKED` is a refusal too.

## Contract

Writes `.github/git-flow/`, `.github/workflows/git-flow.yml`, a `PreToolUse` and a `SessionStart` hook in `.claude/settings.json`, a
`pre-push` hook and a block in `AGENTS.md`. Reads `meta.json#stack_config.git_flow`, which only
`dev-flow/scripts/git_flow.py` writes (`dev-flow/references/contracts.md`). Append a `history` entry with `update_meta.py`. Never changes `phase`. Works
without `.workflow/`.
