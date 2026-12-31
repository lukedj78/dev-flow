# Runbooks

`main`, `develop` and the `v` prefix are the defaults: read the project's in `.github/git-flow/config.json`.
Start each one with `git fetch origin --tags --prune` and a clean tree. **PR** means: push, open it with
`gh pr create --base <target>`, wait for checks and review, merge with `gitflow.py merge
--repo <owner/name> --pr <n>`, and delete the branch (`SKILL.md` §After the merge, the branch goes).

## Release

1. `python3 .github/git-flow/gitflow.py audit`: a missing back-merge or tag is fixed before starting.
2. Go through [the list](release-readiness.md), propose the release and wait for the user's yes. Everything meant for it
   is on `develop`; everything else stays out. A feature already merged that must
   not ship: turn its flag off, or see [Take a feature out](#take-a-feature-out-of-a-release).
3. Decide the version now. `git push origin origin/develop:refs/heads/release/1.2.0`. Push it as it is: the first
   push creates the branch, later changes need a PR.
4. `git switch -c chore/bump-1.2.0 --no-track origin/release/1.2.0`, change the version and write its section in
   `CHANGELOG.md` (create the file if there is none), PR into `release/1.2.0`. That section becomes the description of the release
   on GitHub, for people who do not read code: what is new, what was fixed, what to know before updating, known problems.
   Plain sentences in the project's language, no commit list. `ready` refuses a release or a hotfix without it.
   ```markdown
   ## [1.2.0] - 2026-12-28

   - Si può cercare un prodotto per nome.
   - Corretto: il totale non si aggiornava dopo aver tolto un articolo.
   - Problema noto: su schermi molto piccoli il filtro copre il titolo.
   ```
5. Test the release's preview, or its production build run locally when the host makes none (Vercel Hobby with a private repository may refuse an agent's commits): `book.py ready 1.2.0` lists the must-pass cases to run again on this code
   (`qa-testing`). Each problem: `fix/…` cut **from the release**, PR into the release. `develop` keeps
   moving meanwhile.
6. Ask again for serious bugs, because days may have passed: `bug-triage`'s `triage.py blockers --repo <owner/name>` at exit 0, or at exit 4 when the user said yes knowing that
   the private security reports were not checked (`release-readiness.md`). One found
   only on `develop`, in work that is not in this release, is named to the user and does not hold it. With the user's go-ahead (the yes to the proposal, if nothing they approved changed since), PR `release/1.2.0` → `main`. On a host that deploys the production branch, this merge
   is the deploy: follow `vercel-deploy` for staging it.
7. **GitHub tags and publishes it by itself**: the `git-flow publish` job starts at the merge, puts `v1.2.0` on the merge
   commit and creates the GitHub release, with the changelog section as its
   description and GitHub's list of the merged pull requests below it. The yes of step 6 covers it. Check that
   it did, do not assume it: `gh api repos/<owner/name>/releases/tags/v1.2.0 --jq .html_url`. Otherwise
   [Publish by hand](#publish-by-hand). A release tag is never moved: a wrong one costs a version.
8. [Back-merge](#back-merge). Then delete `release/1.2.0`, if GitHub has not done it at the merge.

Issues: GitHub honours `Closes #n` [only on the default branch](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue).
With `develop` as default, an issue closes when the work is integrated, not when it ships; with a test book, when the tester has tried it
(`scrum/references/flow.md` §Merged is not tried).

## Publish by hand

Only when the job is red or did not start. Read its log first: it names the reason.

- **A lost run**: re-run it, or start it again on `main` (`gh workflow run git-flow.yml --ref main`) while the release is still
  the last commit there. It finishes what is missing and never publishes twice.
- **"does not come from a release or hotfix pull request"**: right to refuse. Find out how that commit reached `main`.
- **GitHub refuses it to the workflow, or the version was merged before the workflow existed**: the log prints one line,
  `gh release create …`, with the commit filled in; without a log, `--target` is the release's merge commit. It makes tag and release
  together. If your environment may not publish tags, give the user **a link with everything filled in**, once, and say in one
  sentence what the version contains: `python3 .github/git-flow/gitflow.py release-page --repo <owner/name> --version 1.2.0`
  (on a project without the workflow, the same command from this skill's `scripts/`, run inside the clone). They only press
  *Publish release*. It refuses when the changelog says nothing, or when the branch moved on and the page would tag the wrong
  commit. Never hand over a page with an empty description.
- **`"publish": false` in `config.json`**, for a project whose tags are signed by a person: `git fetch origin && git tag -s v1.2.0
  -m "v1.2.0" <merge commit> && git push origin v1.2.0`, by that person.

## Update a feature

`develop` moved on and the feature needs it. Never a pull request from `develop`: do it on the feature's own branch.

| The feature branch | How |
|---|---|
| one person or agent works on it, and nobody has started reviewing | **rebase**: its commits go on top of the new `develop`, no extra merge in the history |
| someone else has it, another branch or pull request starts from it, or its review has started | **merge** `develop` into it: nobody loses the commits they have, and the reviewer sees only what is new |
| you do not know | merge: it is never wrong, only less tidy |

```bash
git fetch origin
git rebase origin/develop && git push --force-with-lease --force-if-includes      # yours alone
git merge origin/develop && git push                                              # shared, or under review
```

- Both options, never `--force`: together they refuse when someone else pushed in the meantime (`everyday-git.md`). Refused
  means the branch is shared: look at their commits, and merge instead.
- Stopped on `.workflow/meta.json`, which every branch that records a step touches: `python3 <dev-flow>/scripts/meta_merge.py .` joins it
  (`dev-flow/references/merge-conflicts.md`).
- Test again afterwards: green before the update says nothing about the two together.
- An environment that does not allow a force-push: merge.
- **A conflict in `.workflow/meta.json`** is usually two entries added at the same time: keep every `history` entry of both sides, in order of `ran_at`, and
  the later `updated_at`. Anything else in conflict there is a decision made twice: read both. To avoid it, a pull request of a fix or a function
  does not touch that file; what a session records goes on its own.
- **Only topic branches are rebased.** Never `main`, `develop`, `release/`, `support/` or `hotfix/`, and never a `backmerge/`:
  the rebase drops the merge, and `main` is no longer contained in `develop` (tried on 2026-12-28).

## Hotfix

1. `git switch -c hotfix/1.2.1 --no-track origin/main`.
2. If the fix is already on `develop` (the triage says so: `fixed_in_develop`), take it with [cherry-pick](#cherry-pick). Otherwise write it here, with the
   test that fails without it. Only the fix: no clean-up, no dependency bump.
3. Bump the patch version and write its section in `CHANGELOG.md`. An agent that did not write the fix tries it on the running
   app before it ships: the bug's case and the critical paths, not the whole book (`qa-testing`, `book.py ready 1.2.1`
   at exit 0). Production is down and the rollback did not help: only the user may skip it, and it is done right after.
   PR → `main`; GitHub publishes `v1.2.1` by itself, as in Release step 7.
4. [Back-merge](#back-merge): into the open release if there is one, else into `develop`. Then delete `hotfix/1.2.1`, if it is still there.

Two hotfixes at once: whichever merges second must first bring `main` in (`git merge origin/main` on its own branch)
and take the next number. A hotfix with a database migration: the old code must still run on the new schema, and the
back-merge regenerates `develop`'s migrations (`dev-flow/references/merge-conflicts.md` §3).

An EAS Update "hotfix branch" (`rn-eas-deploy`) is a channel of updates, not a Git branch: the code still comes from
`hotfix/X.Y.Z`.

## Back-merge

```bash
git switch -c backmerge/1.2.1 --no-track origin/develop     # or origin/release/1.3.0 while it is open
git merge --no-ff origin/main -m "Back-merge v1.2.1"
```

Solve conflicts here. The version number almost always conflicts, as Driessen warns: keep the higher. PR into the
branch you started from. Proof for `develop` with no release open:

```bash
git fetch origin && git log --oneline origin/develop..origin/main     # prints nothing
```

Never open the pull request from `main` itself: GitHub's "Update branch" and its conflict editor commit to the head
branch, which would be production. Do it the same day: the next release is refused without it.

## Cherry-pick

For one fix that must exist on a line that cannot receive a merge: `develop` → hotfix or release, `main` → support.
In every other case merge: Git's guide uses merges for as much as possible, because a merge promises everything
arrived and a cherry-pick copies one commit and leaves no link.

```bash
git switch -c fix/login-1.2 --no-track origin/release/1.2.0    # the line that needs it
git cherry-pick -x <sha>                                        # oldest first when there are several
```

- `-x` writes the origin in the message. It is
  [not added when the pick conflicts](https://git-scm.com/docs/git-cherry-pick): add the line
  `(cherry picked from commit <sha>)` by hand.
- A merge commit needs its mainline: `git cherry-pick -x -m 1 <merge>` takes the whole pull request.
- Conflict: solve and `git cherry-pick --continue`, or `--abort` to leave no trace. If the fix leans on code this
  line does not have, write it for this line; do not drag commits in until it compiles.
- What is still missing: `git cherry -v <where> <from>`; `-` is already there, `+` is not. It compares diffs, so a
  pick changed by a conflict shows `+`.
- When the lines meet again Git sees the same change twice. Identical text merges silently; if one side has moved
  on, expect a conflict and keep the newer.
- Test on the target line. Green on `develop` says nothing here.

## Support line

Only for a version someone is still owed fixes on. Write down until when.

```bash
git push origin "v1.4.2^{commit}:refs/heads/support/1.4"
git switch -c hotfix/1.4.3 --no-track origin/support/1.4       # then PR into support/1.4: GitHub publishes v1.4.3
```

Fix the oldest supported line that has the bug first when you can, then carry it to the newer ones, each with its own
`cherry-pick -x` and its own pull request. A support line never merges into `main` or `develop`. End of support: the
user removes the branch; the tags stay.

## Take a feature out of a release

Prefer its flag. Otherwise, in a `revert/…` branch from the release: `git revert -m 1 <the feature's merge>`.

The trap, tried on 2026-12-26: the back-merge brings the revert to `develop` too, and the feature disappears there.
Merging its branch again brings back **only commits made after the revert**. Restore it right after the back-merge:
`git revert <sha of the revert>` on a `revert/…` branch into `develop`. Git's own
[explanation](https://github.com/git/git/blob/master/Documentation/howto/revert-a-faulty-merge.adoc) covers the other
case: a branch rebuilt from scratch needs no revert of the revert.

## A bad release is live

1. Roll the deployment back (`vercel-deploy` rollback runbook). No Git involved, minutes.
2. `main` still holds the bad version: hotfix with the fix, or with `git revert -m 1 <release merge>` if the fix will
   take long (then the trap above applies). It is a new version, never a moved tag.

## Adopting it on a running project

Tag what is live first: `git tag -a v<current> <the deployed commit>`. The gate reads the last release from the tags,
and refuses a hotfix when there is none. Then cut `develop` from `main` and retarget the open pull requests.
Protected names already in use (`release/…` for something else) are renamed before `protect`.
