# The scope check — before a new request becomes work

A request the PRD does not contain can arrive in several ways: a feature asked in chat, a story added in revise
mode, a task added to `tasks.md`, a `scope_creep` finding from `spec-review`, or an issue created mid-sprint on
the tracker. Whichever way it comes, it passes this check before anyone builds it. The point is not to say no. It is that
"the code is cheap" is not a reason by itself, the same rule `founder-intelligence` already applies at stage 9.

## First, weigh the idea: a proposal or a brainstorm

An idea born after the plan is weighed with the user before the four questions, because they need something precise to
judge. **You choose the way, and say which and why in one line; the user can ask for the other.**

| The idea | The way |
|---|---|
| **Small and clear**: you can say who uses it, what they do and when it is finished, and two people would build the same thing ("sort by price") | **Proposal**: write the rules you would give it, what stays out, and what you assumed. The user corrects it. No round of questions |
| **Large or vague**: more than one kind of user or several screens, a new thing to keep or to pay for, a goal without a way ("a loyalty programme"), or two readings that lead to different products | **Brainstorm**, below |
| In doubt | **Brainstorm**: changing one's mind here costs a sentence, after the code it costs the build |

A bug is not an idea (`bug-triage`), and neither is something the PRD already holds: build it.

**The brainstorm is short**, and it happens in the conversation:

1. **Look first**: the PRD, its Non-goals and `## Scope changes` (was it decided already?), the code, the backlog. Never ask what they answer.
2. **Ask one question at a time**, each with the answer you would give: who it is for, which problem it solves and how they
   manage today, what stays out. Three are usually enough, five at most. Stop as soon as the answers separate the ways to do it.
3. **Bring two or three ways**, really different from each other, the smallest useful one included: what the user of the product gets,
   advantages, drawbacks, size (S, M, L). Recommend one. "Not now" is always a possible answer.
4. **The user chooses.** Write the chosen way as a proposal, like a small idea: rules, what stays out, what you assumed.

Small or large, before the proposal becomes a story walk it as the MVP's were (`../SKILL.md` §The questions the answers open), and ask what a user would notice.
The limit of five is for choosing the way, not for these.

Then the four questions, on the proposal. If it is a product of its own, with a market to check, say so and offer
`founder-intelligence`.

**Nobody there to answer** (a night or morning run): do not weigh it and do not choose for them. The idea stays an idea, marked as waiting
for the user, with the proposal or the first question ready. Silence is not a yes. An agent's own idea goes the same way.

**Where it ends up**: only in the row of `## Scope changes` and in the story, with the ways turned down in the reason when
they could come back. No separate brainstorm document, even when another brainstorming skill is loaded and asks for one.

## Four questions, one line each

1. **Is it already in the PRD?** If it is in a story, an acceptance criterion or a task, there is nothing to decide:
   build it.
2. **Does it contradict a Non-goal, or the line "Not before launch, whatever the evidence"?** If so, propose
   **reject**, unless the user changes that line on purpose.
3. **Does it meet the evidence in `## Scope rules`?** Say what evidence exists and where it comes from: an
   interview, a metric, a blocked story.
4. **What does it displace?** Name the story or task that slips to make room for it.

## Four outcomes: you propose one, the user decides

| Outcome | What happens |
|---|---|
| **add** | It becomes a story or an acceptance criterion in the PRD, then `prd-to-tasks` runs in revise mode. |
| **defer** | It goes to Post-MVP, together with the evidence it is missing. |
| **reject** | It goes to Non-goals, with the reason. |
| **experiment** | It becomes a bounded trial with scope, objective, constraints and acceptance, the same shape as `founder-intelligence`'s `approved_experiment`. |

**"Do it anyway."** If the user overrides the check, the outcome is **add**, with the user's reason recorded word
for word. The check never becomes an obstacle. On the founder path, neither the override nor editing the "Not
before launch" line reaches a decision the Playbook locks in §18: that goes back to `founder-intelligence`.

## Record it, once

```bash
python3 <skills>/prd-from-idea/scripts/scope.py record <root> --request "export to CSV" --decision defer \
  --reason "one request; the rule asks for three test users" --by user
python3 <skills>/dev-flow/scripts/update_meta.py <root> append-history --skill prd-from-idea \
  --inputs '{"scope_change": "export to CSV"}' --outputs '["PRD.md"]'
```

`record` adds one row to `## Scope changes`, right after the table's last row, even when a note follows it. The first time, it creates the section at the end of the PRD. It escapes
`|` and folds newlines, so the table holds. That row is the only place the decision is written. There is no
`meta.json` field, so there is no second register to fall out of step.

`scope.py check <root>` reports a PRD whose `## Scope rules` is missing or still has a line to fill. `show_state.py`
reports the same as a note. Neither blocks anything.

## Descope: taking something out

- The story moves to Post-MVP, or to Non-goals, with a row in `## Scope changes` (decision **defer** or
  **reject**).
- Its tasks in `tasks.md` stay, struck through: `~~…~~ cut <date>: <reason>`. Nobody loses track of what was
  planned.
- Its tracker issues go back to the backlog with the reason in a comment (`scrum`, Sync mode).

## Founder path

The evidence that lets a feature in, and the exclusions, come from Playbook §12, copied without changes. `Who decides` is
the founder: the path fixes it, and §12 does not say it. A request that touches a decision the Playbook locks in
§18 (segment, MVP scope and exclusions, metrics, constraints) does not go through this check: it goes back to
`founder-intelligence` (`dev-flow/references/policies.md`), because a revision needs a new approval from the
founder.
