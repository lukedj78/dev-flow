# Three levels of work

A skill says how hard a piece of work is, never which model does it. Each project says which model and which effort serve
each level, for every coding agent it uses. Change agent, and the rules stay the same.

| Level | For | Where |
|---|---|---|
| **light** | mechanical work, with a script or a second agent behind it | searching for possible duplicates, kind and area labels, the morning check of the board, moving issues, the quick security read of a pull request (two readers; a doubt goes to a deep one) |
| **standard** | the normal work | triage, fixes of S3 and S4, answers to questions, running the test book |
| **deep** | where a mistake costs most, or nobody checks after | S1 and S2 fixes, delicate fixes, security holes and security reviews, **every second opinion**: on a severity, a duplicate, a fix |

In doubt between two, the higher one. The work turns out harder than its level: say so and start it again one level up; two
failed attempts at the same level are the sign. Nothing drops below its level to save money.

**A level changes only by starting another agent.** An agent that is already running keeps its model. So:

- A run has the level of its main work, and starts a deeper agent for what needs one: the triage is `standard`, and its second
  agent is `deep`.
- Do not start an agent only to do something light: explaining the job costs more than doing it. It pays when there is a lot
  of it, about ten reports to compare or more.
- No way to start another agent at that level: the work is done as it can be, and the outcome says at which level it ran. A
  second opinion is worth having from the same model too, because it has not seen the first answer.

## Ask once

`show_state.py` says it from `module_added` on, until the user answers. It never blocks: with no answer every level uses the
session's own model, with effort low, medium and high where the agent has one.

**Before asking, prepare the proposal**: open the vendor's page on its models (table below), and take its small model for
light, its everyday one for standard, its strongest one that the user's plan includes for deep. The names change every few
months: never from memory. **If the user already has a rule of theirs** (their instructions, a skill of theirs, `AGENTS.md`),
that is the proposal. In the same sitting as the automatic jobs (`dev-flow/references/jobs.md`) it is one message, in
the user's language:

> **Quali modelli uso per i tre livelli di lavoro?** Con <agente> farei: leggero <modello, effort>, normale <modello,
> effort>, difficile <modello, effort>. Il livello difficile serve per bug gravi, sicurezza e secondo parere: costa di più ma è
> una parte piccola del lavoro. Il secondo parere può darlo anche un altro agente, se lo usi già: di solito nota errori diversi.
> - **Sì, così (consigliato)** · **Lo stesso modello per tutto** · **Altri** (quali?)

```bash
python3 <skills>/dev-flow/scripts/levels.py decide <root> --agent claude --light <model> low --standard <model> medium \
    --deep <model> high --user-said "<their words>" \
    --asked "<the question>" --option levels="<as shown>" --option as-session="<as shown>"     # --second-agent codex: who gives the second opinions
python3 <skills>/dev-flow/scripts/levels.py decide <root> --as-session --user-said "<their words>" --asked "…" --option …
```

Once for each agent the project uses; the others stay. **Nobody to ask**: `--as-session --assumed "<why>"`, never a model,
because it changes what the user pays. Another agent as `--second-agent` needs the user to have it already: never propose a new
subscription for this. The answer is in `.workflow/meta.json#stack_config.work_levels`, and nowhere else.

## Use it

```bash
python3 <skills>/dev-flow/scripts/levels.py show <root> --level deep --agent <you> [--second]
```

It prints the model, the effort, the options for a run, and how to say the same to a subagent. `--second` answers for the agent
that gives second opinions here. Outside dev-flow, or without this script, name the level in what you ask the subagent and
leave its model as it is.

**What each agent can be told** (read on the vendors' pages on 2026-12-28; none was run for this table, except Claude Code's options):

| Agent | A whole run | A subagent | When it cannot |
|---|---|---|---|
| Claude Code | [`--model`, `--effort`](https://code.claude.com/docs/en/cli-reference); a scheduled task: [both, in its form](https://code.claude.com/docs/en/routines) | [`model`, `effort`](https://code.claude.com/docs/en/sub-agents), when it is started or in `.claude/agents/*.md` | an effort the model lacks becomes the nearest lower one; `CLAUDE_CODE_EFFORT_LEVEL` wins over all |
| Codex | [`--model`, `-c key=value`](https://learn.chatgpt.com/docs/cli/reference) with [`model_reasoning_effort`](https://learn.chatgpt.com/docs/config-file/config-reference) | [when spawned, or in `.codex/agents/*.toml`](https://learn.chatgpt.com/docs/agent-configuration/subagents); the file wins | which efforts exist depends on the model |
| Copilot CLI | [`--model`](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference) | [`model` in the agent's file](https://docs.github.com/en/copilot/reference/custom-agents-configuration) | no effort for one run found in its pages: it stays the one in the user's settings |
| Cursor | not found in its pages: read them before the run | [`model` in the agent's file, `model[effort=high]`](https://docs.grok.com/build/agents-window/subagents.md) | a model the plan or the admin blocks is replaced by another, so check which one ran |
| Gemini CLI | [`--model`](https://geminicli.com/docs/cli/cli-reference) | [`model` in `.gemini/agents/*.md`](https://geminicli.com/docs/core/subagents/) | no effort: only the model changes between levels |
| OpenCode | [`--model provider/model#effort`](https://opencode.ai/docs/models/) | `model` in the agent's configuration | an effort the model lacks is an error |

These products change: when an option is refused, open the linked page, then correct this table.

## Say who did it

Every outcome takes `--by <level>:<agent>/<model>/<effort>`: **what really ran**, not what was asked for. `unknown` for what you
cannot tell; never a guess. The tokens, when the agent that ran it reports them: `,tokens=48000` at the end.

- `triage.py apply` and `duplicate`: `--by` for the triage, `--second-by` for the second agent. `--first S3` when the second
  agent's severity was worse and stands: it is the only trace that the second reading was needed.
- With nobody there the agents hold no token, so whoever starts them says it, never their answer: `guard.py write --by … --second-by …`,
  `fix.py next --by …`; in a workflow, `jobs.py workflow --by … --second-by …` writes them in.
- `fix.py claim` (who fixes) and `fix.py review` (who reads the fix).
- `book.py result` and `explored`; `change_review.py finish`, kept on that machine: once for the quick read, once for the review.

`triage.py compare --repo O/N [--days 30]` puts the bugs and the fixes side by side: for each level, agent and model how many it
did, how many a second agent corrected, how many fixes were sent back or reopened, and the tokens when they were said. The
real spending is on the vendor's own usage page. **Under about twenty of the same kind it proves nothing**: say it with the numbers.
