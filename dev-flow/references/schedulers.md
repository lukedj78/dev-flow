# Where the jobs run

Read from each vendor's documentation on 2026-12-28; none of these has been run by this skill yet. These products change:
open the linked page before creating a job. **Pick the first row that is the tool the user already works in and that
runs with their computer off.**

| The agent | Its own scheduler | Fixed hour | New GitHub issue |
|---|---|---|---|
| Claude (Code, app) | [scheduled tasks](https://code.claude.com/docs/en/routines), in the cloud, research preview | yes | yes |
| Cursor | [automations](https://cursor.com/docs/cloud-agent/automations), in the cloud | yes | only a label change or a comment; Linear, webhooks too |
| Codex | [scheduled tasks](https://developers.openai.com/codex/app/automations): on a local project they need the computer on | yes | not listed: use GitHub Actions |
| Copilot, Gemini, any agent with a command line | none needed: **GitHub Actions**, below | yes | yes |

No row fits: any machine that is always on, with `cron` and the agent's command line. Record its name in `--where`.

## Claude

- From the terminal: `/schedule`, then ask it to add the GitHub trigger *issue opened* (Claude Code 2.1.225 or later). From a cloud
  session `/schedule` is not there: use the session's own scheduling tool if it can bind the repository, otherwise give
  the user [claude.ai/code/routines](https://claude.ai/code/routines) and the values `show` printed, ready to paste.
- Model and effort are chosen together in the task's form, from the values `show` printed. Its *Default* model takes no effort.
- The Claude GitHub App must be on the repository, or no issue event arrives.
- Every connector the user has is attached **by default**: remove them all. The keys `show` lists go in the cloud
  environment, which must also allow the tracker's host.
- It pushes only to `claude/…` unless the prompt names other branches; the prompt from `show` does.
- It acts as the user on GitHub. Events over an hourly cap are dropped: keep the fixed hour even with the trigger.

## GitHub Actions, for any agent

`jobs.py workflow` writes the workflow. You give it the agent's install command, its non-interactive command, and the
name of the secret that signs it in, all from the agent's documentation. The model and effort of the job's level go in
`--run`: `dev-flow/scripts/levels.py show` prints the options. In the triage `--second` is the command of the second agent, deep; `--by` and
`--second-by` say what the commands run, and each outcome carries it.

```bash
python3 <skills>/dev-flow/scripts/jobs.py workflow --job triage --install "npm install -g <cli>" \
    --read '<cli, no tool at all>' --run '<cli, reads files only>' --secret <NAME> > .github/workflows/bug-triage.yml
python3 <skills>/dev-flow/scripts/jobs.py workflow --job fix --install "npm install -g <cli>" \
    --run '<cli, edits files and runs commands>' --setup "npm ci" --secret <NAME> > .github/workflows/bug-fix.yml
```

These two get the packet on standard input, and what they print is the answer: no `$PROMPT`, no token of GitHub in their job. The flags,
and what they do not hold: `bug-triage/references/untrusted-text.md` §Agent by agent. The other jobs keep `--run '<cli> -p "$PROMPT" <flags>'`.

Documentation to read the flags from: [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/automate-copilot-cli/automate-with-actions),
[Codex](https://developers.openai.com/codex/github-action), [Gemini CLI](https://github.com/google-github-actions/run-gemini-cli),
[Claude Code](https://code.claude.com/docs/en/github-actions). It never waits for a person. For `board`, `test` and `security` the agent also needs the
shell and the network (`gh api`).

- **An agent that goes round in circles is stopped.** Each agent's step has a time limit, shorter than its job's. Claude Code also gets a limit of turns
  (`--max-turns`, tried on 2.1.358: at the limit it exits with an error, never with half an answer), which `jobs.py` writes into the command: 40 the triage, 60 the
  board, 100 the security review, 150 the second reading of a feature, 200 a fix, 500 a feature and the night test. A `--max-turns` of yours stays. Codex has none
  (0.180: a budget of tokens exists, under development and off): there the time alone holds. A sub-agent's turns are not counted: it has a limit of its own.
- **Those numbers are estimates.** `jobs.py turns --repo O/N` says how many turns the runs really took; after about ten of a job, correct them.
- **Why it stopped is on the issue** (triage, fix, planned issues): turns, time, spending, an error, a preparation that failed. What it had half done is not published. For
  the board, the test and the security review it is on the run's page, and the run is red.
- **An empty queue starts no agent**: a script looks first, on any tracker. For the board (`--job board`, file
  `board-check.yml`) the script makes the plain moves itself and calls the agent only for the rest; for the night test
  (`night-test.yml`) it looks for commits of the last day. That workflow also needs the app's own test variables: add them. It costs a minute of Actions.
- **The fix uses GitHub's own token, never another one.** A pull request opened with it
  [runs no workflow](https://docs.github.com/en/actions/concepts/security/github_token) until a person who can write presses *Approve workflows to run*: the code
  an agent left is not executed before somebody looked at it. In *Settings → Actions → General* the user allows Actions to create pull
  requests. A service outside Actions that builds every branch (Vercel, for example) does not wait: give its previews no real secret, or switch them off for `fix/*`.
- **What signs the agent in, and what it costs** (read 2026-12-28). Claude Code: `CLAUDE_CODE_OAUTH_TOKEN`, made with `claude setup-token`,
  [uses the plan the user already pays](https://code.claude.com/docs/en/github-actions) and its limits; `ANTHROPIC_API_KEY` is billed by use. Codex: an API key, billed by
  use; OpenAI says [not to use a ChatGPT sign-in in the workflows of a public repository](https://learn.chatgpt.com/docs/auth/ci-cd-auth). GitHub's machines are
  [free for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions); a private one has a monthly allowance. Never add a paid key without the user's yes.
- **The user pastes the secrets**, in the repository's *Settings → Secrets and variables → Actions*. Never in chat.
- On a public repository anyone can open an issue, and so spend: set a cap on the key, or use the fixed hour alone.
- The workflows start working once merged into the default branch.

## At every new issue

| Tracker | How |
|---|---|
| GitHub | the scheduler's own trigger, or `issues: opened` in the workflow, already written |
| Jira | an Automation rule: *work item created*, type Bug → *Send web request*, `POST` to the job's address |
| Linear | a scheduler that listens to Linear (Cursor does). Its webhooks sign the request but cannot carry another service's token, so elsewhere they need a small relay |

The job's address, for Jira's rule: on Claude the task's **API trigger** (web page only: *Edit → Trigger → API*, which shows URL and
token once); on GitHub Actions `POST /repos/O/N/actions/workflows/bug-triage.yml/dispatches` with body `{"ref": "<default branch>"}`
and a token that has only Actions write there. The token goes in a header of the rule, marked hidden if Jira offers it `[VERIFY]`. An
administrator of the Jira project makes the rule.

**A reporter's reply** should start it too, or it waits for the night: `issue_comment` in the workflow, already written, which goes
on only when the issue has `triage: needs info`; on Jira a second rule, *work item commented*; elsewhere the scheduler's comment
event, if it has one. When it has none, the reply is read at the next fixed hour: say it.

**An urgent bug starts the fixes** without waiting for the night: `show` prints it under the fix's `also_on`. On GitHub Actions the workflow already
starts when `bug-triage` ends, and calls the agent only if `triage.py ready --urgent` finds a P0 or a P1. On a scheduler that can start a job through
an address or a tool, the triage's last step does it, on the same condition `[VERIFY]`. Elsewhere it waits for the fixed hour:
say it in the question, and record `--no-urgent`. A yes given before this existed does not cover it.

Where a new issue cannot start it, say so **in the question**, propose the fixed hour, and record `--no-new-issues`.

On Jira and Linear the job also needs the tracker's key: `bug-triage/references/other-trackers.md` §Once.
