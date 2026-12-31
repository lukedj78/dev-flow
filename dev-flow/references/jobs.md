# Unattended — at a fixed hour, and at every new issue

## The chain

1. **Test agents** run when they run, and `file` what fails. They hold no opinion on severity.
2. **Triage** runs at a fixed hour, on a new issue, and whenever the user asks. Two runs that overlap do no harm: a
   decided issue leaves the queue, one being examined is refused to a second run for two hours (`start`), and a second `apply` changes
   nothing.
3. **Nobody who reads an issue can act.** `bug-triage/references/untrusted-text.md` has the path: one agent without tools reads, a script acts. The
   second agent is one more of those, at the deep level (`dev-flow/references/levels.md`).
4. **The fix** starts from `ready` (`bug-fix/references/unattended.md`), an hour after the triage, and right after one that left a P0 or a P1. A separate job.
5. **The user** reads one summary, answers the delicate ones, and from there works on it live with an agent.

## The guided step: ask once, in every project

The user never has to remember this. `dev-flow/scripts/jobs.py status` says what is left; in a dev-flow project
`show_state.py` prints it from `module_added` on, until it is answered and done. Any code agent can take the step, on
any tracker (GitHub, Jira, Linear).

**Before asking**, find out two things, so that the question describes what will really happen:

- **Where they will run.** The tool you are in, if it can start an agent with the user's computer off; otherwise GitHub
  Actions with the same agent. `dev-flow/references/schedulers.md` has the table. Name it, and the alternative.
- **How a new issue starts it** on this tracker: same file, §At every new issue.

Then one question, in the user's language, with your recommendation first:

> **Attivo i lavori automatici sui bug?** Girerebbero su **<dove>**, ogni notte verso le 2: un agente classifica i bug,
> anche a ogni nuova issue e appena chi l'ha segnalata risponde, e un altro prepara la correzione e apre la pull request, che unisci tu, di notte oppure subito quando il bug è urgente. *E ogni notte un agente prova l'app in sviluppo come un cliente e
> apre le issue, così i bug saltano fuori subito e non il giorno della release: è il lavoro più caro, perché avvia l'app e la usa,
> ma se in giornata non è cambiato niente si ferma subito. E ogni notte un agente rilegge le
> novità cercando falle di sicurezza: è uno solo, di solito
> per pochi minuti, e senza novità non parte. E ogni mattina rimetto in pari la board. E ogni notte un test
> controlla che la versione pubblicata funzioni: usa l'agente solo se trova un guasto. E ogni notte un agente costruisce le prossime
> funzioni dello sprint, al massimo tre: al mattino trovi le pull request da unire e le domande a cui rispondere.*
> Ogni esecuzione consuma **<il tuo piano Claude, i crediti API…>**.
> - **Sì, tutto (consigliato)** · **Tutto tranne la prova dell'app** · **Solo i bug** · **Solo il triage** · **Più avanti** (quando?) · **No**

**`test` is part of the set you recommend**, with its cost said: a bug found the night it enters `develop` is fixed that week;
found at the release, it moves the release. The clauses in italics, and their answers, only for the jobs `status` names: `board` where `scrum` has set a board up,
`test` where `qa-testing` is installed; `security` where `app-security` has its page for the night; leave `test` out when there is no app to open; `live` once the app is
published, and on a prototype recommend leaving it out; `build` only where the user has turned `feature-build` on, and it is the dearest
of all (`feature-build/references/unattended.md`). Any mix is an answer.

**When to ask for `build`**: after the first sprint built with the user there, never before, and a yes to the App is not this yes. On GitHub Actions it needs the agents' own App: asked when the project is created, or here, the first time somebody speaks of the night (`project-infra-setup/references/agents-app.md`). With it bugs and features work the same night, in the same place; without it say which of the two stays with the user's sessions.

Another place, another hour, or only the fixed hour are answers too, and so are other hours or days for one job:
`--when live="07:15,19:15 mon-fri"`, one `--when` per job. Say it when tasks live on the same tracker: every
new task starts a run as well, which finds nothing and stops, but is not free. **Creating the jobs needs this yes in
each project**; a yes given elsewhere, or silence, is not one. Record the words:

```bash
python3 <skills>/dev-flow/scripts/jobs.py decide --answer yes --jobs triage,fix,test,board \
    --where <claude|github-actions|…> --at 02:07 --tz Europe/Rome --user-said "<their words>" \
    --asked "<the question>" --option yes="<as shown>" --option later="<as shown>" --option no="<as shown>"      # --no-new-issues: only the fixed hour; --no-urgent: fixes only at night
python3 <skills>/dev-flow/scripts/jobs.py decide --answer later --until "<what has to happen>" --user-said "…" --asked "…" --option …
```

One `--option` for each answer shown, also when several are a yes; an answer that was not among them is refused.

A `no` is never asked again. Pick a minute off the hour: jobs set on the hour start late.

**A job that came later.** An answer says nothing about a job it did not name: `status` says so once. Ask that clause alone,
then record the whole answer again, old jobs and new, or the old ones alone on a no. Same place and hour as before: what
already runs is not created again.

## Create them

The yes covers this whole section: do it, do not hand the user a list. What only they can do (sign in, install an app,
paste a secret) is one message with the link and the exact values.

1. **`jobs.py show --repo O/N`** prints each job: name, prompt, hours, access. Create them as printed, by
   `dev-flow/references/schedulers.md`, with the model and effort it prints when the scheduler takes them (each job has its level,
   `dev-flow/references/levels.md`; not chosen yet: ask it in this same sitting). That repository only, no connectors; on Jira and Linear
   the job needs the variables listed under `environment` (`bug-triage/references/other-trackers.md` §Once).
2. **What the fix needs first**: CI that runs the tests, and GitHub Actions, the only place where the agent that fixes can be kept without a token
   (`bug-triage/references/untrusted-text.md`). Elsewhere `show` says `blocked`: the user starts the fixes and is there. Say it in the question. With no CI yet, create the triage now and the fix when CI is there: the
   yes holds, and `status` keeps naming it.
3. **Run each once, now, and read the run**: it found the skill, read the queue, could start the reading agents, ended with
   the report. A job nobody has seen work is not created.
4. **`jobs.py created --job triage --ref <link> --on schedule --on new-issue`**, only for the triggers that exist
   (`--job fix`: `schedule`, `urgent`). Then commit
   `.github/jobs.json`, together with `bug-fix.json` when that is new.
5. Tell the user in two lines: what runs when, and the link where they can switch it off.

More runs than the user said yes to (another hour, a new trigger) is a new question. Fewer is not.

## The least it needs

- **The board check** (`scrum`), five hours after the triage: Issues write, Pull requests and Contents read. It changes the
  tracker, never the repository.
- **The night test** (`qa-testing`), two hours before the triage, so what it files is decided the same night: Issues
  and Commit statuses write, Contents read with the whole history, and what the app needs to start, with test accounts. With nothing merged since the last night that finished it stops. It starts with
  the project's own unit and end-to-end tests (`bug-triage/references/own-tests.md`), then uses the app.
- **The nightly security review** (`app-security`), three hours before the triage: Contents read with the whole history, Issues
  write, Commit statuses write. Read only. (Public code only: also the private repository of `bug-triage/references/security.md`, and not on
  GitHub Actions, whose log is public: the workflow stops there and says so.) When it has read
  something it runs `triage.py reviewed`, and the triage's report opens with when it ran and how long it took, never with what
  it found; no trace of it is said too. Measured on two real changes, one agent: 18 seconds and
  about 77,000 tokens on a small one, 63 seconds and about 107,000 on one of 33 files; a whole day read at once, not yet.
- **The check of the published version** (`bug-triage/references/production-check.md`), an hour before the triage: no agent. Contents
  read, Issues write, and a test account.
- **The planned issues** (`feature-build`), two hours after the triage: Contents, Issues and Pull requests write, with an identity whose checks start:
  the agents' own App on GitHub Actions, or the user's. It never merges, begins at most `a_night` issues, and `night_total` with the bugs.
- **Token.** Triage: Issues read and write, Contents read; no push, no admin. On GitHub Actions the generated workflow
  has exactly that and never next to an agent, so "triage never touches code" is a fact. Where the job acts as the user (Claude's scheduled
  tasks), it is only an instruction in the prompt: branch protection is what holds.
- **Public code only**, security reports: the job also needs Issues read and write on the private one
  (`bug-triage/references/security.md`). On GitHub Actions it does without, and says so.
- **No production credentials in any job**: `guard.py` and `fix.py` stop when they see an address or a key of live data.
- `BUG_TRIAGE_UNATTENDED` keeps an honest agent from answering for the user. It is not a lock.
- **An S1 in production** should not wait for the morning summary: if the job has a way to reach the user (a push, a
  chat connector), use it once per bug, with the rollback as the proposal. If it has none, say so when setting it up.
- `--limit` bounds a night's work. What is left is in the summary and first in line tomorrow.

## The first week

Read what the agents decided, not only what waits. A user's lane that is empty is good news; one that fills up with
questions an agent could answer means the project has not written its rules down. A wrong severity is corrected with
`confirm N --severity S2 --user-said "…"`. If the same kind of bug is wrong twice, write the rule in the project's
`AGENTS.md`, where the next run reads it.
