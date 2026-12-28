# The model — the original, and what we changed

**Source**: Vincent Driessen, [A successful Git branching model](https://nvie.com/posts/a-successful-git-branching-model/)
(5 January 2010, with his note of 5 March 2020), read on 2026-12-26. Licensed CC BY-SA; this page is a summary in our
words, and quotes are marked. Also read that day: [gitworkflows(7)](https://git-scm.com/docs/gitworkflows),
[git-cherry-pick](https://git-scm.com/docs/git-cherry-pick), and GitHub's pages linked below.

## The original, rule by rule

| Branch | Life | From | Back into | Name |
|---|---|---|---|---|
| `master` | forever | — | — | every commit is a production release, tagged |
| `develop` | forever | `master` | — | the latest delivered work for the next release |
| feature | short | `develop` | `develop` | anything but the reserved names |
| release | short | `develop` | `master` **and** `develop` | `release-*` |
| hotfix | short | `master` | `master` **and** `develop` | `hotfix-*` |

- **`--no-ff` always.** The merge commit keeps a feature's commits together, so it can be seen and reverted whole.
- **The version is decided when the release branch is cut**, not before.
- **A release branch takes bug fixes, never large features**; those wait for the next one. Cutting it frees
  `develop` for the next cycle.
- **The one exception**: while a release branch is open, a hotfix goes back into *it* instead of `develop`, and
  reaches `develop` when the release finishes. If `develop` cannot wait, merge it there too.

## What the note of 2020 adds

The model was made for explicitly versioned software. For continuous delivery the author suggests
[GitHub flow](https://docs.github.com/en/get-started/using-github/github-flow) "instead of trying to shoehorn
git-flow into your team", and closes: "panaceas don't exist. Consider your own context." Step 1 of the skill is
that advice.

## What we changed, and why

| Original | Here | Why |
|---|---|---|
| `master`, `release-1.2`, tag `1.2` | `main`, `release/1.2.0`, tag `v1.2.0` | today's default name; a slash lets one ruleset match them all; one version format a script can compare. Names are in the config |
| Merge locally, push | A pull request for every entry into a long-lived branch | review and checks, on a server nobody can skip |
| Merge the release or hotfix branch into `develop` | Merge **`main`** into `develop`, through `backmerge/X.Y.Z` | `main` becomes an ancestor of `develop`, so "is anything missing?" is one command. The extra branch means a conflict is solved there, never by a commit on `main` |
| Feature branches usually stay off `origin` | They are pushed | pull requests, backup, work across machines and agents |
| Not covered: old versions still supported | `support/X.Y`, cut from a tag | the author's note keeps git-flow for "multiple versions … in the wild"; gitflow-avh has the same branch |
| Not covered: cherry-pick | The only way a fix goes to an older line | gitworkflows: a merge downwards would bring everything with it |

## Squash and rebase merges

Off on every long-lived branch. GitHub's merge button uses `--no-ff`; squash writes a new commit unrelated to the
branch ([merge methods](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/about-merge-methods-on-github)).
Tried on 2026-12-26: a release squashed into `main` made the next release conflict on the very lines it had already
shipped; the same history with merge commits merged clean. For the same reason `main` cannot have the "linear
history" rule. Tidy the commits on your own branch before review instead.

## Versions

Semver. A release raises any part; a hotfix raises the patch by one or more on the last release. The gate compares
with the tags reachable from the target, so a support line has its own sequence.
