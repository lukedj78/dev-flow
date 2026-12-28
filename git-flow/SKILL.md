---
name: git-flow
description: >-
  Give a project that needs it the git-flow branching model, and make it hold: `main` is production, work lands on `develop` through pull requests, `release/X.Y.Z` and `hotfix/X.Y.Z` are the only way into `main`, fixes move between lines with cherry-pick. Built on Vincent Driessen's original post and the official Git and GitHub docs, for large projects with several people and several agents: a required check, GitHub rulesets with no bypass, git and agent hooks. Opt-in per project; a simple web app gets GitHub flow. Triggers: "git flow", "gitflow", "hotfix", "cherry-pick", "release branch", "branching strategy", "back-merge", "proteggi main", "strategia di branch". Not for: solving a merge conflict (`dev-flow/references/merge-conflicts.md`), wiring CI (`module-add` ci), making CI fast (`ci-speed`), shipping the build (`vercel-deploy`, `rn-eas-deploy`), progressive rollout (`release-intelligence`), reviewing a diff (`spec-review`).
---

# git-flow — a branching model that holds under many hands

One invariant carries the rest: **`main` only ever receives a tagged release, and everything on `main` is in the
next one.** Every rule below keeps it true, and each rule that can be code is code (`scripts/gitflow.py`).

## Pick the mode

| State | Go to |
|---|---|
| `.github/git-flow/config.json` exists | **Work** below; run the step the user asked for |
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
`dev-flow/scripts/git_flow.py decide <root> --model git-flow|free --user-said "<their words>"` (git-flow: plus
`--protections agent|user`, asked in the same question); `setup` refuses a
dev-flow project without that record. In an autonomous run take `free` with `--assumed`. For `free`, stop here:
install nothing; GitHub flow is the habit to suggest, with `main` protected (`docs/loop-engineering.md` §2).

## Step 2 — Set it up

Read `references/enforcement.md` first: it says what each layer stops and what it cannot.

1. Ask who can approve a pull request. Agents that open pull requests as the user leave nobody else to approve
   them: recommend a separate identity for the agents, without admin rights. Only if the user declines, `--approvals 0`.
2. Create the integration branch if it is missing: `git push origin origin/main:refs/heads/develop`.
3. On a `chore/git-flow` branch cut from `develop`:
   ```bash
   python3 <skills>/git-flow/scripts/gitflow.py setup <root> \
     --owners @<reviewer> --prefix claude/ --check <the CI job that must pass>
   ```
   Without `.workflow/meta.json`, add `--user-said "<their words>"` and `--protections agent|user`. `--prefix` once per prefix the project's agents and bots use; `--check` once per required CI job, spelled as
   the pull request shows it.
4. Point the project's CI at the new branches: `pull_request` with no `branches` filter, `push` on `main` and `develop`.
5. Open the pull request to `develop` and let the user merge it.
6. **Turn the protections on.** Who does it was decided with git-flow: `meta.json#stack_config.git_flow.protections`,
   copied into `config.json`. Never ask it again. Missing on an older project: ask once and record it
   (`dev-flow/scripts/git_flow.py protections`), then run `setup` again and merge that pull request.
   First check that the host's production branch is set to `main` by name. Then:
   - **`agent`**: run it yourself, without asking, and say it is done. It makes `develop` the default branch and applies
     the rulesets as merged; it refuses to loosen them (`references/enforcement.md` §The user's yes).
     ```bash
     python3 .github/git-flow/gitflow.py protect --repo <owner/name> --apply --agent
     ```
     **The yes is not the access**: a cloud environment or a token without admin rights may be stopped even so. Do not
     look for a way around it: hand over the commands below, already filled in, and say why.
   - **`user`**: give them the commands in one message, once, filled in and ready to paste into a terminal where `gh` is
     logged in as an admin. They need no clone of the project beforehand:
     ```bash
     gh api -X PATCH repos/<owner/name> -f default_branch=develop
     gh repo clone <owner/name> <name>-protect -- -b develop
     cd <name>-protect
     python3 .github/git-flow/gitflow.py protect --repo <owner/name> --apply
     ```
   After a handover go on with other work. When the user says it is done, check it yourself with step 7; their pasted
   output is a good sign, not the proof. If `verify` cannot see the bypass list with your token, say that this one line
   rests on their output.
7. Prove it: `gitflow.py verify --repo <owner/name>` exits 0, and a throwaway pull request from a `feature/` branch
   to `main` is refused by GitHub. Close it. On a dev-flow project record it with
   `dev-flow/scripts/git_flow.py verified <root> --repo <owner/name>`: until then `show_state.py` keeps naming the step.

Done when `verify` is clean and the refusal was seen. Until then say **"installed, not enforced"**.

**Private repository on a free plan: GitHub cannot enforce any of this** (`references/enforcement.md` §Which plan).
Check it at step 1, before the work: `gh api repos/<owner/name> --jq .private`, and the plan from the user if it is
private. `protect` says it too. Then make `develop` the default branch all the same (the gate runs from there), skip the
rulesets and tell the user once, in plain words: "le regole ci sono e i controlli diventano rossi, ma GitHub non blocca
nulla: valgono solo se le rispettiamo". Name the two ways to have them enforced, a paid plan or a public repository, and
leave the choice to them; never make a repository public for this. Record it with
`dev-flow/scripts/git_flow.py unavailable <root> --why "private repository, free plan"`. From then on, look at the checks
yourself before every merge, because nothing else will stop it.

## Work

| Step | From | Into | Name |
|---|---|---|---|
| Any task | `develop` | `develop` | `feature/…`, `fix/…`, `chore/…` |
| Prepare a release | `develop` | `main` | `release/X.Y.Z` |
| Fix what a release broke before it ships | the release | the release | `fix/…` |
| Repair production | `main` | `main` | `hotfix/X.Y.Z` |
| After every merge into `main` | `develop`, or the open release | the same | `backmerge/X.Y.Z` |
| Patch an old version | its tag | `support/X.Y` | `hotfix/X.Y.Z` |

- A task: `git fetch origin && git switch -c feature/x --no-track origin/develop`, small commits, pull request with
  `--base develop`, merged with a merge commit, branch deleted.
- Release, hotfix, back-merge, cherry-pick, support lines, reverts: follow the matching section of
  `references/runbooks.md` to its end. A hotfix is finished when it is tagged **and** back-merged.
- The model rule by rule, with what we changed from the original: `references/model.md`.
- Production is down: roll back first (`vercel-deploy`), then cut the hotfix. The hotfix is the fast path; there is
  no faster one.
- Publishing the tag, merging into `main` and anything that deploys need the user's go-ahead for that release.

## Several people, several agents

- **One task, one branch, one worktree.** Two agents never share a branch: they push over each other.
  `git worktree add ../wt/<task> -b feature/<task> --no-track origin/develop`.
- **Short branches.** Split work that will not merge within days; hide what is unfinished behind a flag
  (`release-intelligence`). Renames and moves land first, before the others branch.
- **Bring `develop` in for a reason** (a conflict, an API you need), not daily: Git's own guide asks for
  "well-defined points".
- **Conflicts go to whoever wrote the change** (`dev-flow/references/merge-conflicts.md`).
- **One owner per release**: one person or agent cuts it, collects the fixes, tags and back-merges. One release
  open at a time.
- Before merging agents' work, the parallel build policy applies as is (`dev-flow/references/policies.md`).

## When something refuses

A refusal names the rule and the way through. Fix the branch and push again. `--no-verify`, `--admin`, a squash, a
renamed branch, a retargeted pull request, an edit to the gate, the hooks or the rulesets are never the answer, not
even when the user is in a hurry: tell them what blocks and what the shortest correct path is. If a rule is wrong
for the project, the user changes it through a reviewed pull request to `.github/git-flow/config.json`.
`NOT CHECKED` is a refusal too.

## Contract

Writes `.github/git-flow/`, `.github/workflows/git-flow.yml`, a `PreToolUse` hook in `.claude/settings.json`, a
`pre-push` hook and a block in `AGENTS.md`. Reads `meta.json#stack_config.git_flow`, which only
`dev-flow/scripts/git_flow.py` writes (`dev-flow/references/contracts.md`). Append a `history` entry with `update_meta.py`. Never changes `phase`. Works
without `.workflow/`.
