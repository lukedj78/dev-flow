# With git-flow, try it on both versions

Users have the last release; `develop` is what they will have next. A bug can be in one, in the other, or in both, and
each case is fixed in a different place. So reproduce on both, whoever reported it.

```bash
git fetch origin --tags
git describe --tags --abbrev=0 origin/main                       # the published version
git worktree add --detach ../try-published <that tag>
git worktree add --detach ../try-develop origin/develop
git -C ../try-develop rev-parse --short HEAD                      # the commit to write in --develop
```

- Each worktree installs its own dependencies and has **its own local database**: the two schemas can differ, and one
  migrated by `develop` makes the published version fail for the wrong reason. Remove both at the end of the queue
  (`git worktree remove`), not after each bug.
- Same steps on both. A page that moved or was renamed in `develop` is not a fix: follow it.
- Evidence `logs` or `code`: the answer is still one per version. Read the line in each
  (`git show <tag>:<file>`); for an S4 that is enough.
- No release yet: `--published none`. Branch names other than these are in `.github/git-flow/config.json`.
- **The published version has no such page, or no such rule yet**: it does not have the bug, `works`. Say in the text that the feature is new.
- **Same symptom, another cause**: judge the cause of this report. The other one is a second bug, with its own issue.
- **Only another branch has it** (a trial, somebody's pull request): not for the queue. `apply` refuses a `--develop` commit that is not in
  `develop`; whoever works on that branch fixes it there.
- **It works in `develop`**: find what fixed it (`git log -S "<the wrong code>" <tag>..origin/develop -- <file>`), and pass it
  as `--fixed-by`. If you cannot tell which commit, leave the flag out and say so in the text. Never guess.

| Published | `develop` | | S1, S2 | S3, S4 |
|---|---|---|---|---|
| broken | broken | in production | hotfix from `main`, then back into `develop` | fixed in `develop`, out with the next release |
| broken | works | in production, already fixed | **the same fix goes in a hotfix**, not a second one | waits for the release. The issue stays open and says it: tell the reporter which release, in the text |
| works, or none | broken | not released | fixed in `develop`; **the next release waits for it** | fixed in `develop` |
| works | works | not reproduced | `info` | `info` |

`apply` works out the row from the two answers and writes both on the issue. What waits for the release is not in `ready`,
so nobody fixes it twice, and `tidy` closes it when its fix reaches the published branch.

**The fix is merged and its version is not out yet** (a hotfix waiting to be published): whatever the severity, `--fixed-by`,
`--release` and `--tell` keep it out of `ready`. It closes when the tag of that version, or of a later release, has the commit.

**The release looks at this**: `triage.py blockers` lists every open S1 and S2 the new version would still have, plus what is
waiting for the user or not triaged. `git-flow` runs it before proposing a release and again before publishing it.
A project without git-flow has one line: `--where`, and one version to try.
