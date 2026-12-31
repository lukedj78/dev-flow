# Unattended

The third job of the chain in `dev-flow/references/jobs.md`: test agents file, triage decides, this one fixes.

**It ends at a pull request.** The agent that reads the bug has files and tests and no token; `fix.py propose`, which has the token, reads the difference
and never the words. One that deletes, copies or sends data, runs commands, calls a new address, reads a secret, or touches dependencies, pipelines or
agents' files, or adds a file that is not code, text or a test, is not even pushed: the bug goes to the user's lane with the reason. Why, and what this does not hold:
`bug-triage/references/untrusted-text.md`. It exists on GitHub Actions only (`jobs.py workflow --job fix`). What follows about merges, pauses and reverts is for fixes
that agents do in a session, with the user there or away.

## With the user away

A user who asked for the fixes and left is not there. `claim`, `gate` and `merge` take that for granted: `--user-here` is for when they are answering in this
conversation. In a session where nobody will answer, set `BUG_TRIAGE_UNATTENDED=1` too: then nobody can say otherwise by mistake.

| | With the user away |
|---|---|
| A bug whose text (issue and every comment) comes from people who can write to the code, or from the project's own checks | fixed, once the separate reading found it clear |
| Somebody from outside wrote on it | taken in, not started: it waits. A person's `ok` on that text lets it through (`bug-triage/references/untrusted-text.md` §Set aside) |
| The door is on (`gate.md` §Where the door is on) | proof, second agent, checks, then the door decides: the two rows below are its business |
| The fix is up to 40 lines of logic, and nothing in it or around it is about data, access or payments | proof, second agent, checks, merge |
| Any other fix | the same work, up to a green pull request. The user merges it, or says so when they are back |

**Data, access and payments are recognised by words**: the names of the files, and the lines changed with those around them (`outcome.py`, `TOUCHES`). It takes too much
on purpose, with one exception: a file where only classes that arrange a page changed (`flex-wrap`, a margin, an alignment), on the same lines, is not about the price
beside it (`only_arranges`). A class that hides, covers or colours, and any other character that changes, wait as before; so does a file with a delicate name. Of 30 fixes of a real shop 3 would have gone on alone. Of 14 harmful changes written for a trial none would have. A project with other words for these
things adds its files to `delicate`. Widen the rule a step at a time, looking at which waiting fixes the user merged as they were.

The words can miss: the second agent says `rules` when a change decides on data, access or payments and the gate did not see it.

## In a run that starts by itself

**It is asked and created together with the triage**, in the guided step of `dev-flow/references/jobs.md`: one
question for both, one explicit yes per project, and `dev-flow/scripts/jobs.py` holds the prompt and says what is missing.

- **To take one of them up**, a session reads the pull request, and the user, or the session with the user there, presses *Approve workflows to run*. Then `prove`, the
  second agent and the gate, as always.
- **Rights**, of the script that publishes: Contents, Issues and Pull requests write, Checks and Commit statuses read, Actions write
  (to re-run a check that found no runner; with read alone, that stays the user's), on that repository.
  With bugs on Jira or Linear, that tracker's key too. No admin, no Workflows, no production credentials. Branch protection stays on: the gate is the skill's own rule,
  GitHub's is the one nobody walks around.
- **Security fixes** (`sec:12`): prepared up to the user's yes and left on this machine's branch, so finish them in a session that lasts, or
  write the patch on the private issue. On GitHub Actions of a public repository they are not touched: the log is public.
- **Bounds**: a number of bugs per run, and a time limit per bug in the scheduler; on GitHub Actions a limit of turns too, and the issue says which one was reached. After **two reverts in a run, stop
  merging**: finish as pull requests and say so. Something is wrong with the checks, not with the bugs.
- **Several agents**: one worktree each, as many as `at_once`. Everything they need to know of each other is on the issues, so they can be different
  agents, on different machines, with the bugs on GitHub, Jira or Linear.
  - *The same bug*: `claim` leaves a comment, and of two that arrive together the first comment wins. The other is refused.
  - *The same files*: `turn --files` compares them. The one with the lower priority pauses, and cannot be claimed again while the
    other is on those files. A proved fix, waiting for its review or its merge, holds nobody; a refused review makes it work again. A P0 or a hotfix is never held: whoever merges second brings the other's change in.
  - *A low priority does not wait for ever*: a fix is paused once, and a bug goes up one priority in the queue for each
    week it waits, as far as just behind the P1s. The label does not change, and it makes nobody pause.
  - A paused bug has `fix: paused`, is in the report with how long it has been there, and comes back through `ready` with its branch.
  Merge one at a time; the others then need the base merged in, and with it a new proof and review.
- **An urgent bug by day**: where the scheduler allows it, the fixes also start when a triage ends and has left a P0 or a P1 (the
  `urgent` trigger, `dev-flow/references/schedulers.md`). Without it, an urgent bug waits for the night: say so in the report.
- **A run that dies** leaves `fix: in progress`. The next one looks at each: an open pull request is continued from the
  gate; none in a day, `drop` it with that as the note. Until then it keeps its place.
- **The summary**, in this order: what waits for the user and the one-line question, what was merged (bug, cause, pull
  request), what was reverted, what went back to the lane.
