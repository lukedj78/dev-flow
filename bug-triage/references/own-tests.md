# The project's own tests are red

Unit and end-to-end tests find bugs too. **One issue per cause, never one per test**, and often none:

| Red on | Then |
|---|---|
| a pull request | the merge waits, and whoever wrote it fixes it there. Never an issue |
| the branch everybody merges into (`develop`, or `main` without git-flow), right after a merge that caused it | that change is fixed or reverted at once, by whoever merged it. An issue only if nobody is there to do it |
| the same branch, for another reason or found at night | an issue for each cause, below |
| the same branch, but green at the second try | an unstable test: its own issue, low priority. Not a bug of the app until somebody shows it |
| the published version | `production-check.md` |

**A revert is an ordinary pull request**: `git revert -m 1 <merge commit>` on a `fix/…` branch, the same checks, the same rules for
who says yes. The issue that the reverted change had closed goes back with `triage.py reopen N`.

## Look, then file

In a clean worktree on the last commit of the branch, one `run` for each kind of test, with the runner's own retries off: a retry
hides what is looked for. Any runner that writes a JUnit file works.

```bash
git fetch origin develop && git worktree add --detach ../own-tests origin/develop      # then install and build there
own="python3 <skills>/bug-triage/scripts/own_tests.py"
$own run --repo O/N --suite unit --root ../own-tests --out /tmp/red-unit.json --junit /tmp/unit.xml \
    --run "npx vitest run --retry=0 --reporter=junit --outputFile=/tmp/unit.xml"
$own run --repo O/N --suite e2e --root ../own-tests --out /tmp/red-e2e.json --junit /tmp/e2e.xml \
    --run "env PLAYWRIGHT_JUNIT_OUTPUT_FILE=/tmp/e2e.xml npx playwright test --retries=0 --reporter=junit"
```

`run` opens nothing. When something fails it runs everything again, up to five times within five minutes and never less than twice (`--runs`,
`--minutes`), then lists what is red in groups: *every time* or *now and
then*, by error, with the open issue that already names a test. `--seen "<part of a name>"` adds one that CI saw failing and that passes here.

**Two runs are few**: a test that fails half of the times fails both once in four, and is listed as *every time*. When that is all
the time allowed, the script says so: run one test of each group alone, ten times, before filing.

1. **Find the causes.** A group is only a first guess: `expected true, got false` in three files can be three bugs, and a server
   that does not answer gives ten different errors. On a real shop one wrong line in the total turned 15 tests red with ten errors.
   Read the errors and the code they go through until each cause is one sentence. To be sure of what it explains, correct the
   line in the worktree, run again, see which tests turn green, and take the change out. Unit and end-to-end tests can share one too.
2. **Find the merge**, when it is quick: the same test on `git log --first-parent`, back to where it is green.
3. **File once per cause**, with all its tests:
   `$own file --repo O/N --from /tmp/red-unit.json --cause "The cart total ignores the discount" --group 1 --test "receipt" --change "#41"`.
   The cause is already in an open issue: `--issue 12` adds the new tests there. The same cause in the other suite: that too.
   A test that an open issue names is never filed again.

Exit 3: the tests did not run. If the last commit broke the build, file that with `triage.py file --key tests/<suite>/does-not-run --from "…"`;
if this machine lacks something, say what.

## Triage: the app, the test, or chance

Run one of its tests alone, twenty times when it is unstable, some with the machine busy. Then read what it expects and find who decides
it: the documents, not the code (`rules.md`).

| | What it is | Severity, and what the fix does |
|---|---|---|
| The app does not do what the document says | a bug like any other | from the table of severities, by what a user would see. Reproduce it on the app too |
| The document changed and the test did not follow | the test is wrong | S4, P1 while it fails every time: nobody can merge. The fix corrects the test and cites the line |
| Now and then, and the app is right: a wait, the order, shared data, a date | an unstable test | S4, P3; P2 if it keeps stopping merges. The fix removes the cause. No longer wait, no retry, no `skip` |
| Now and then, **because the app is** (two requests at once, a double click) | a bug, and a hard one to see | by what a user would see |
| No document says which of the two is right | the user's | `--needs-person` |

- `Red since` names a merge that is not released yet, and the test fails every time: P1 whatever the severity, so that it is corrected or
  reverted right after the triage. A test that fails now and then keeps the priority of its row, whatever merge it came with.
- With git-flow `apply` still wants the two versions. When only the test is wrong: `--published <tag>:works --develop <commit>:broken`,
  because what is broken is the test, on `develop`. No hotfix for that.
- Two causes in one issue: keep the first, `file` the other with its own tests, and say it on both.
- Write which of the five rows it is, and the line that settles it: the agent that fixes starts from there.
