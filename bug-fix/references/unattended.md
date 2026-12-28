# Unattended

The third job of the chain in `bug-triage/references/unattended.md`: test agents file, triage decides, this one fixes.
Keep it apart from triage: triage reads what strangers write and needs no push, this one pushes and reads only bugs that
were already decided.

**It is asked and created together with the triage**, in the guided step of `bug-triage/references/unattended.md`: one
question for both, one explicit yes per project, and `bug-triage/scripts/jobs.py` holds the prompt and says what is missing.

- **Rights**: Contents, Issues and Pull requests write, Checks and Commit statuses read, Actions write
  (to re-run a check that found no runner; with read alone, that stays the user's), on that repository.
  With bugs on Jira or Linear, that tracker's key too. No admin, no Workflows, no production credentials. Branch protection stays on: the gate is the skill's own rule,
  GitHub's is the one nobody walks around.
- **Security fixes** (`sec:12`): prepared up to the user's yes and left on this machine's branch, so finish them in a session that lasts, or
  write the patch on the private issue. On GitHub Actions of a public repository they are not touched: the log is public.
- **Bounds**: a number of bugs per run, and a time limit per bug in the scheduler. After **two reverts in a run, stop
  merging**: finish as pull requests and say so. Something is wrong with the checks, not with the bugs.
- **Several agents**: one worktree each. `claim` keeps them off the same bug, but it is a label, not a lock: two claims in
  the same second can both succeed, so start them from one orchestrator that hands out the numbers. Merge one at a
  time; the others then need the base merged in, and with it a new proof and review.
- **A run that dies** leaves `fix: in progress`. The next one looks at each: an open pull request is continued from the
  gate; none in a day, `drop` it with that as the note.
- **The summary**, in this order: what waits for the user and the one-line question, what was merged (bug, cause, pull
  request), what was reverted, what went back to the lane.
