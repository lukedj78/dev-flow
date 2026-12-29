# By itself, at night — not ready, and what is missing

Nothing in this suite starts `feature-build` on a schedule, and `bug-triage/scripts/jobs.py` does not offer it. Do not create the job by hand: a
project where it is `on` said yes to a session that builds, not to a run with nobody there. When the pieces below exist it is one more
question, with its own yes.

1. **Checks that start.** GitHub runs no workflow for a pull request opened with a workflow's own token until a person approves it, so by morning
   nothing would be tested and the door would have nothing to read. The runs need an identity of their own. A GitHub App fits best: rights on
   chosen repositories only, tokens that expire within the hour, and the pull requests carry its name and not the user's. `[VERIFY]` on GitHub's documentation when it is built.
2. **The door on**, after its trial (`git-flow/references/door.md`): with the user asleep, one at a time means one a night without it.
3. **Hands without keys.** The agent that writes code from an issue's text must not hold the token that publishes it, as for the bugs
   (`bug-triage/references/untrusted-text.md`).
4. **A limit**: how many issues in a run, how long for each, and what it may use. Measured on issues built with the user there.
