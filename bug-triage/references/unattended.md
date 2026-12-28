# Unattended — at a fixed hour, and at every new issue

## The chain

1. **Test agents** run when they run, and `file` what fails. They hold no opinion on severity.
2. **Triage** runs at a fixed hour, on a new issue, and whenever the user asks. Two runs that overlap do no harm: a
   decided issue leaves the queue, and a second `apply` on it is refused or changes nothing.
3. **The second agent** is a subagent of the triage run, or a new session: the job must be allowed to start one.
4. **The fix** starts from `ready` (`bug-fix/references/unattended.md`), an hour after the triage. A separate job.
5. **The user** reads one summary, answers the delicate ones, and from there works on it live with an agent.

## The guided step: ask once, in every project

The user never has to remember this. `scripts/jobs.py status` says what is left; in a dev-flow project
`show_state.py` prints it from `module_added` on, until it is answered and done. Any code agent can take the step, on
any tracker (GitHub, Jira, Linear).

**Before asking**, find out two things, so that the question describes what will really happen:

- **Where they will run.** The tool you are in, if it can start an agent with the user's computer off; otherwise GitHub
  Actions with the same agent. `references/schedulers.md` has the table. Name it, and the alternative.
- **How a new issue starts it** on this tracker: same file, §At every new issue.

Then one question, in the user's language, with your recommendation first:

> **Attivo il triage e le correzioni automatiche dei bug?** Girerebbero su **<dove>**, ogni notte verso le 2 e il triage
> anche a ogni nuova issue. Ogni esecuzione consuma **<il tuo piano Claude, i crediti API…>**.
> - **Sì, tutti e due** · **Solo il triage** · **Più avanti** (quando?) · **No**

Another place, another hour, or only the fixed hour are answers too. Say it when tasks live on the same tracker: every
new task starts a run as well, which finds nothing and stops, but is not free. **Creating the jobs needs this yes in
each project**; a yes given elsewhere, or silence, is not one. Record the words:

```bash
python3 <skills>/bug-triage/scripts/jobs.py decide --answer both --where <claude|github-actions|…> \
    --at 02:07 --tz Europe/Rome --user-said "<their words>"      # --no-new-issues: only the fixed hour
python3 <skills>/bug-triage/scripts/jobs.py decide --answer later --until "<what has to happen>" --user-said "…"
```

A `no` is never asked again. Pick a minute off the hour: jobs set on the hour start late.

## Create them

The yes covers this whole section: do it, do not hand the user a list. What only they can do (sign in, install an app,
paste a secret) is one message with the link and the exact values.

1. **`jobs.py show --repo O/N`** prints each job: name, prompt, hours, access. Create them as printed, by
   `references/schedulers.md`. That repository only, no connectors; on Jira and Linear
   the job needs the variables listed under `environment` (`references/other-trackers.md` §Once).
2. **What the fix needs first**: CI that runs the tests, and `.github/bug-fix.json` for merging alone (`bug-fix` §Once per
   project). Ask that one in the same sitting. With no CI yet, create the triage now and the fix when CI is there: the
   yes holds, and `status` keeps naming it.
3. **Run each once, now, and read the run**: it found the skill, read the queue, could start a second agent, ended with
   the report. A job nobody has seen work is not created.
4. **`jobs.py created --job triage --ref <link> --on schedule --on new-issue`**, only for the triggers that exist. Then commit
   `.github/bug-jobs.json`, together with `bug-fix.json` when that is new.
5. Tell the user in two lines: what runs when, and the link where they can switch it off.

More runs than the user said yes to (another hour, a new trigger) is a new question. Fewer is not.

## The least it needs

- **Token.** Triage: Issues read and write, Contents read; no push, no admin. On GitHub Actions the generated workflow
  has exactly that, so "triage never touches code" is a fact. Where the job acts as the user (Claude's scheduled
  tasks), it is only an instruction in the prompt: branch protection is what holds.
- **Reproducing** happens on a local build or a preview with test accounts. No production credentials in the job.
- `BUG_TRIAGE_UNATTENDED` keeps an honest agent from answering for the user. It is not a lock.
- **An S1 in production** should not wait for the morning summary: if the job has a way to reach the user (a push, a
  chat connector), use it once per bug, with the rollback as the proposal. If it has none, say so when setting it up.
- `--limit` bounds a night's work. What is left is in the summary and first in line tomorrow.

## The first week

Read what the agents decided, not only what waits. A user's lane that is empty is good news; one that fills up with
questions an agent could answer means the project has not written its rules down. A wrong severity is corrected with
`confirm N --severity S2 --user-said "…"`. If the same kind of bug is wrong twice, write the rule in the project's
`AGENTS.md`, where the next run reads it.
