# The integrations tour — look at what exists before building

Before an eve agent is created, look at what the catalogues already offer and give the user a short list: what each
item is, and what it would do **in this project**. They pick, and only what they pick gets installed.

## When

- **As soon as the project opts into eve** (`stack.agent = "eve"`), before `tasks.md` when there is one: what the user
  picks becomes tasks instead of being built by hand.
- **At the latest as the first step of Scaffold mode**, before `eve init`.
- **On an agent that already exists and never had one** (`check_eve_state.py` prints `FIRST:`), before the next capability.

Once per project. Later, a single new need is a search for that need (`eve-capabilities.md` §Install from the registry
FIRST), not another tour. Repeat it only when the product changes what it does, or when the user asks.

## How

1. **Start from the product, not from the catalogue.** From `PRD.md` and `PROJECT.md` (or from the user, if there are
   none) write down what the agent must do: where people reach it, what it reads, what it changes, what it must
   remember, how anyone will see that it went wrong.
2. **The official catalogue first**: <https://eve.dev/integrations> (over 140 entries on 2026-12-30) — channels,
   connections, extensions, memory, instrumentation. In a project with eve installed, `eve registry search <need>`
   and `eve registry view <kind>/<name>`; the search also covers the skills on skills.sh, written by the community.
3. **Then the community catalogues, for ideas**: atomeve.dev, eveagents.dev, agentcn. They publish whole agents: what
   is useful is a part of one, and it goes through `eve-registry-porting`. Never proposed as ready to install.
4. **Choose**, starting from §The recommended start. Five to ten items, one per need. Two services that do the same job are one line, with the one you
   would take. Leave out what no need asks for, and anything that spends money unless the product is about that.
5. **Write the list** in `docs/eve-integrations.md`, in the user's language: name with its link, what it would do
   here, what to watch (cost, account needed, personal data that leaves, text written by strangers), and your
   advice. Say what you read and what you tried: a catalogue's description is not a test.
   With `stack.data_residency` `"eu"` or `"eu-sovereign"`, say where each service keeps the data.
6. **Show it to the user and ask which ones.** Record the answer in their words:

```bash
python3 dev-flow/scripts/eve_integrations.py record <root> --list docs/eve-integrations.md \
  --chosen connection/stripe,memory/file --user-said "<their words>" --asked "<the question>" \
  --option connection/stripe="<as shown>" --option memory/file="<as shown>" --option none="<as shown>"     # or --chosen none
```

The list must link the official catalogue, or the record is refused. Writing the list is not the tour: **the tour ends with the user's answer.**

A name that is not in the list is refused: the user was not shown it. If they ask for one themselves, add it to the list first.

Each one picked is then one ordinary addition in Capability mode, with its eval (or a task in `tasks.md`). The tour
itself installs nothing.

## The recommended start

Where the list begins. It is advice, chosen by the user on 2026-12-30 as *recommended, not required*: no gate checks
it, and the user can turn down any line. Say which lines you left out because the project has no such need.

| Recommended | When |
|---|---|
| One tool to see what the agent did and where it failed: [Langfuse](https://eve.dev/integrations/langfuse) **or** [Sentry](https://eve.dev/integrations/sentry-instrumentation), never both. Sentry if the project already uses it | every project |
| The place where people reach the agent, such as [Web Chat](https://eve.dev/integrations/eve) for a site | every project where people talk to it |
| [File memory](https://eve.dev/integrations/file) | the agent must remember its users |
| [GitHub Tools](https://eve.dev/integrations/github-tools), [Context7](https://eve.dev/integrations/context7) | the agent works on code |
| [agent-browser](https://eve.dev/integrations/agent-browser) | the agent has to use web pages |
| [Self-Improvement](https://eve.dev/integrations/self-improvement) | later, once there is real use to learn from |

Three habits go with it: a confirmation before every action that writes or spends, each customer's data kept apart, some
automatic tests from the first day. They are not part of the choice. `eve-agent` already has its own, stricter rules
for them (`SKILL.md`: approval on side effects, session ownership, the baseline eval), and those stay as they are.

## Skipping it

Allowed when the user says so, asked with both options:

```bash
python3 dev-flow/scripts/steps.py skip <root> --step integrations --why "<why>" --asked "<the question>" \
  --option do="<as shown>" --option skip="<as shown>" --user-said "<their words>"
```

A project that began before `stack_config.steps` keeps `eve_integrations.py skip <root> --reason "<why>"`.

A real reason is about the project ("a closed agent that talks to one internal service"), not about time.

**Autonomous run**: do the tour, write the list, record `--chosen none --assumed "<why>"`, and put the list among the
assumptions of the report. Nothing is installed: a third-party service is the user's to add.

**Without `.workflow/`** there is nothing to record: do the tour, write the list, ask.

`update_meta.py set-phase` refuses `scaffolded` until one of the two is recorded. A project already past that phase is
only told, by `show_state.py`.
