# Unattended — at night, or at every new issue

## The chain

1. **Test agents** run when they run, and `file` what fails. They hold no opinion on severity.
2. **Triage** runs on a schedule, on a new issue, or both. Two runs that overlap do no harm: a decided issue leaves
   the queue, and a second `apply` on it is refused or changes nothing.
3. **The second agent** is a subagent of the triage run: the job must be allowed to start one.
4. **The fix** starts from `ready` (`bug-fix/references/unattended.md`). It is a separate job with separate rights.
5. **The user** reads one summary, answers the delicate ones, and from there works on it live with an agent.

`dev-flow` stays the orchestrator: it proposes these jobs once the app is `deployed`, and the user turns them on.

## Setting it up

Any scheduler that starts an agent works. With Claude Code: a [cloud scheduled task](https://code.claude.com/docs/en/routines)
(research preview, read 2026-12-28) has a schedule trigger and a GitHub trigger that includes *issue opened*. Each
event starts its own session and events over an hourly cap are dropped, so keep the schedule even with the trigger.
The prompt:

> Use `bug-triage` on the queue of `O/N`, unattended. Set `BUG_TRIAGE_UNATTENDED=1`. Finish with the report.

**Creating the job is the user's step, or done on their explicit yes**: it spends their budget every night.

## The least it needs

- **Token**: a fine-grained one, on that repository only: Issues read and write, Contents read. No push, no admin.
  That is what makes "triage never touches code" true, rather than a promise.
- **Reproducing** happens on a local build or a preview with test accounts. No production credentials in the job.
- `BUG_TRIAGE_UNATTENDED` keeps an honest agent from answering for the user. It is not a lock: the token is.
- **An S1 in production** should not wait for the morning summary: if the job has a way to reach the user (a push, a
  chat connector), use it once per bug, with the rollback as the proposal. If it has none, say so when setting it up.
- `--limit` bounds a night's work. What is left is in the summary and first in line tomorrow.

## The first week

Read what the agents decided, not only what waits. A user's lane that is empty is good news; one that fills up with
questions an agent could answer means the project has not written its rules down. A wrong severity is corrected with `confirm N --severity S2
--user-said "…"`. If the same kind of bug is wrong twice, write the rule in the project's `AGENTS.md`, where the next
run reads it.
