# Everyday Git, and undoing without losing work

The commands around the flow. The recipes that move, rewrite or recover commits were run on a scratch repository on
2026-12-28 (Git 2.43).

**What decides everything: who else has the commit.** On your own topic branch, before review, history is yours to tidy.
Once a commit is on `main`, `develop`, `release/`, `support/` or `hotfix/`, or someone else has it, it is never rewritten:
correct it with a new commit, or `git revert`, through a pull request.

**Before anything that rewrites or discards**: `git status`, then `git branch backup/<what>`. It costs nothing, and the
way back is one command. Agents always do it, and say in one line what they undid.

## Commit and push

| To | Command |
|---|---|
| see what changed | `git status`, `git diff`, `git diff --staged` |
| choose what goes in | `git add <file> …` by name, never `git add -A`: other files may be in the tree. Part of a file: `git add -p` (a person; it asks questions) |
| take a file back out, keeping the change | `git restore --staged <file>` |
| commit | `git commit -m "<what and why>"`, one thing per commit |
| push the first time, then | `git push -u origin <branch>`, then `git push` |
| put your work aside for a moment | `git stash push -u -m "<what>"`, back with `git stash pop`. A commit on your branch is safer for more than an hour |

## Correct your own commits

| To | Command |
|---|---|
| add a forgotten file to the last commit | `git add <file> && git commit --amend --no-edit` |
| change the last message | `git commit --amend -m "…"` |
| undo the last commit, keep the changes staged | `git reset --soft HEAD~1` |
| correct an older commit | `git add <file> && git commit --fixup <sha>`, then `GIT_SEQUENCE_EDITOR=true git rebase -i --autosquash origin/develop` |

All of them make new commits. If the old ones were already pushed, the normal push is refused, and it takes:

```bash
git push --force-with-lease --force-if-includes
```

**Never plain `--force`.** `--force-with-lease` alone is not enough after a `git fetch`: it then overwrites what someone
else pushed (tried; Git's [documentation](https://git-scm.com/docs/git-push) warns about it). With `--force-if-includes` the
push is refused: fetch, look at their commits, merge. Shared, or under review: no amend and no force, a new commit.

## I made a mistake

| What happened | Way back |
|---|---|
| committed on `develop` or `main` by mistake, not pushed | `git branch feature/<x>`, then `git reset --keep origin/develop`. The commits are on the new branch |
| one commit on the wrong topic branch | on the right one `git cherry-pick <sha>`; on the wrong one, if it was the last and not pushed, `git reset --keep HEAD~1` |
| a rebase or merge went wrong, still open | `git rebase --abort`, `git merge --abort` |
| it went wrong and is finished | `git reset --keep ORIG_HEAD`, right away; later, from the reflog |
| commits vanished (reset, rebase, amend) | `git reflog`, find the line before the mistake, `git branch rescue/<x> <sha>` |
| deleted a local branch | the same: its last commit is in `git reflog` |
| deleted a branch on GitHub | push it again from a clone that has it, or **Restore branch** on its pull request |
| dropped a stash, or lost a file that had been staged | `git fsck --lost-found`, then `git show <sha>` one by one |
| a file is broken, you want the last committed one | `git restore <file>`: **this throws the changes away** |
| an old version of a file | `git restore --source=<sha> -- <file>` |
| something wrong is already on `develop` | `git revert <sha>` on a `revert/…` branch, `-m 1` for a merge ([the trap](runbooks.md#take-a-feature-out-of-a-release)) |
| a password or key was committed | **revoke it first**: once pushed, it is public to whoever could read it. Then remove it from the code. GitHub [advises](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository) against rewriting history for a secret that has been revoked |

- `reset --keep`, not `--hard`: it moves the branch and refuses when it would overwrite a change you have not committed.
  `--hard`, `git clean -fd` and `git checkout -- <file>` destroy such changes, and Git has no copy unless they were
  staged. An agent never runs them on work it did not make without asking.
- The reflog is only on that computer, and does not last: by default 30 days for commits no branch reaches, 90 for the others
  ([git-gc](https://git-scm.com/docs/git-gc)). A new clone has none. What was pushed is the real copy.

## Which commit broke it

```bash
git bisect start <a bad commit> <the last good one>
git bisect run <a command that fails when the bug is there>     # e.g. pnpm test path/to/test
git bisect reset
```

It halves the range each time: a hundred commits in about seven runs. Then `git show <sha>`, and `bug-fix` takes it from
there. Who last touched a line, and why: `git blame <file>`, `git log -p -- <file>`.
