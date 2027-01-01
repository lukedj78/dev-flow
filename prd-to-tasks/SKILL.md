---
name: prd-to-tasks
description: 'Break down a PRD.md into a concrete, executable `tasks.md` checklist that a developer or an AI agent can pick up and ship. Reads `.workflow/PRD.md` (and `.workflow/PROJECT.md` for context), produces `.workflow/tasks.md` with one task per checkable bullet, grouped by user story or epic, sized to ~2–8 hours each. Output is compatible with beads, GitHub Issues import, `scrum` (Linear, Jira or GitHub), and ralph-tui task sources. Use when the user says "split this into tasks", "make the issues", "ticket the PRD", "task breakdown", "create the issues from the PRD", or the orchestrator routes here from phase `prd_drafted`. Not for: writing code or implementing the tasks (those run later).'
---

# prd-to-tasks — PRD.md → executable task list

This skill turns a PRD into a flat, ordered list of tasks small enough to be picked up by a developer or an AI executor. The output is `.workflow/tasks.md` — Markdown with `- [ ]` checkboxes — designed to be:

- **Readable by humans** as a project punch-list.
- **Importable** into beads (the gstack convention), GitHub Issues (one task per issue), or fed to ralph-tui as the task source.
- **Pushable to the project's tracker** (Linear, Jira or GitHub) via the `scrum` skill (Setup mode), which creates one issue per task — not a CSV import.
- **Atomic enough** that each line items represents 2–8 hours of work for a typical developer (or one focused session for an AI agent).

## When this skill applies

- A `.workflow/PRD.md` exists and `phase` is `prd_drafted`.
- The user asks to "make the issues", "split the PRD", "create the task list", "ticket this".
- The orchestrator routes here from `prd_drafted` (optional next step before scaffolding).

If `.workflow/tasks.md` already exists, enter **revise mode**: read the existing tasks and propose specific edits (add, remove, re-order, re-size) rather than overwriting. A **new** task cites the PRD story it serves, the `## Scope changes` row that let it in, or the debt-audit finding it fixes (`debt:<id>`, from `.workflow/debt/findings.json` — debt is work on what was already promised, not new scope) — a task that serves none is a scope change and passes `prd-from-idea/references/scope-check.md` first. A **cut** task is not deleted: it stays, struck through, `~~…~~ cut <date>: <reason>`, so what was planned remains readable. A task whose **requirement changes** keeps its title and changes its text: `scrum` then tells its issue at the next Sync. Never rewrite a done task into different work: that is a new task.

## Contract

This skill follows the dev-flow contract — see `references/contracts.md` for the canonical schema. Key facts:
- Reads `<root>/.workflow/PRD.md` (mandatory) and `.workflow/PROJECT.md` (for stack/audience context).
- Writes `<root>/.workflow/tasks.md`.
- Sets `phase = "tasks_split"` on success (only if current phase is earlier in the enum).

## Workflow

### Step 1 — Read inputs and decide structure

Read `.workflow/PRD.md`. Extract:
- The list of user stories (`As a … I want … so that …`).
- The acceptance criteria for each story.
- Any non-goals (these become **negative** tasks: explicit "do NOT do X" notes, not work items).
- Technical constraints (e.g., "must use Postgres" → tasks like "set up Drizzle + Neon" go on the list early).

Group tasks into epics when there are 3+ user stories. With fewer stories, keep a flat list.

### Step 2 — Decompose each user story into tasks

**A task is a slice, never a layer.** Each one goes through everything it needs, from the data to the screen, with its tests, and when it is merged there is something
to try. "The tables", then "the server actions", then "the page" is the same work cut the wrong way: nothing can be tried until the last one, and a wrong idea in the
first is found at the end. **Who tries it is an agent**: its tests, then the criteria on the running app, then the tester. No task waits for the user to try it, and none is written so that it
must, unless a criterion is one that only a person can judge.

| Cut by layer: no | Cut in slices: yes |
|---|---|
| Add the bookings tables · Write the booking actions · Build the booking page · Test the bookings | Book a free hour · Refuse an hour that is taken · Cancel a booking up to the day before |

1. **Start from the acceptance criteria**: which is the smallest part of the story that somebody can already use? That is the first task. Each of the others
   adds one or more criteria to it. Every criterion is in one task, and none is left out.
2. **Then check that each slice has what it needs**, as sub-bullets or in its body, never as tasks of their own: data and migrations; server logic and validation; who may
   do it; the screen with its loading, empty and error states; what is logged; the tests. Skip what it does not touch.
3. **Write what it comes after** (`After:`), only where it could not be built without the other. Two slices that can go together are left free: more agents can take them.

**Where there is no screen**, the slice ends at what its user calls or reads: an endpoint, a message, a file. **Two kinds of work are not slices**: the **Setup** (scaffold,
modules, accounts), and a **change that touches everything** (a column renamed in a hundred places), done in three steps that each leave the project working: add the
new form beside the old, move the uses over in groups, remove the old.

**Sizing target**: each task ≈ 2–8 hours of focused work. If a task feels bigger, split. If a task is < 1 hour, merge with a sibling.

**Title convention**: imperative verb first ("Add user-settings page", "Wire login flow", "Set up Drizzle schema for posts"). Avoid "Implement X" — too vague.

### Step 3 — Write `tasks.md`

Use this exact format:

```markdown
# <Project Name> — Tasks

> Generated by `prd-to-tasks` from PRD.md on <ISO date>. Compatible with beads, GitHub Issues import, `scrum` (Linear, Jira or GitHub), ralph-tui task source.

## Setup

- [ ] **Set up Next.js + shadcn scaffold** *(addressed by `design-md-to-app`)*
- [ ] **Configure Drizzle + Neon** *(addressed by `module-add db`)*
- [ ] **Wire better-auth + email/password** *(addressed by `module-add auth`)*

## Epic: <user-story name or epic title>

### US-1: As a <persona>, I want <action>, so that <outcome>

- [ ] **<Imperative title>** — <one-sentence body>
  - Acceptance: <bulleted criteria pulled from PRD>
  - Files likely touched: `<best-guess paths>`
  - After: <the exact titles of the tasks it cannot be built without; leave the line out when there are none>
  - Estimated: <1|2|3|5|8> — <what makes it hard or uncertain>
  - Priority: <P1|P2|P3> — <why, in a few words>
  - Area: <one of meta.json#scrum.areas, or none>
  - Risk: <low|medium|high> — <the worst it can do if built wrong>
  - Screens: <the IDs of the screens it builds, A1, A2: added after the wireframes>
- [ ] **<Imperative title>** — …

### US-2: ...

…

## Non-goals (do NOT do)

- <Item from PRD non-goals>
- <Item from PRD non-goals>

## Open questions

- <Question pulled from PRD's "Open questions" section>
```

Rules:
- One `## Epic:` heading per epic, one `### US-N:` per user story.
- One `- [ ]` per concrete task. Sub-bullets under it are details, not separate tasks.
- The `*(addressed by …)*` annotation marks tasks that are owned by another dev-flow skill — the user (or orchestrator) doesn't have to write code for these, just invoke the right skill. **Always tag scaffolding/setup tasks** with which skill owns them.
- Order: **Setup first** (foundation), then epics in priority order from the PRD.
- `Estimated:` on every task: Fibonacci points for how hard and uncertain it is, **never hours** (the table is in `scrum/references/scrum-model.md` §Estimates). Agents do the work, and how long it takes is measured, not guessed. 13 means split it.
- `Priority:` on every task — **P1** what the first release cannot ship without (Setup and the MVP's must-have stories), **P2** the rest of the MVP, **P3** what can slip past it. `scrum` turns it into the tracker's priority (on GitHub the `priority: Pn` label, the user's rule) and packs the sprints by it. The reason is part of it: *P1, nobody can book without it*. When nearly everything is P1 the order says nothing: ask of each one "would the release wait for this alone?".
- `After:` only for a real need, with the titles copied exactly: `scrum` turns it into the issue's dependencies, which decide what can be built now. It is part of the task's text, so
  adding it to a task that has an issue already counts as a change of that issue: tasks already planned are not rewritten for it.
- `Area:` and `Risk:` on every task: the part of the app, and what happens if it is built wrong (`scrum/references/scrum-model.md` §Risk says which is which). A task for the whole app, setup for example, has `Area: none`. No list of areas yet: write it in `meta.json#scrum.areas` from the PRD's pages, in English, about ten. These hints are not requirements: changing one does not reopen the issue's text.
- Don't enumerate `[ ]` checkboxes for sub-bullets — they're details, not actionable items.
- **The `- [ ] **<Title>** — <body>` format (with the em-dash ` — ` separator) is load-bearing.** `scrum/scripts/task_key.py` parses each task line with `split(" — ")[0]` to derive the title it hashes for dedup (`meta.json#tracker.issue_map`). Do not swap the em-dash for a hyphen, colon, or any other separator — doing so breaks re-run idempotency in `scrum`.

### Step 4 — Update state and report

Update `.workflow/meta.json`:
- if current phase is earlier than `tasks_split`, set `phase = "tasks_split"`
- bump `updated_at`
- append history:
  ```json
  {
    "skill": "prd-to-tasks",
    "ran_at": "<now>",
    "outputs": ["tasks.md"],
    "phase_before": "<prev>",
    "phase_after": "tasks_split"
  }
  ```

Tell the user:
- Number of epics + tasks generated.
- Any open questions still flagged.
- Next-step proposal: the design. Ask what the style starts from (`dev-flow/references/stack-decisions.md` §The look), then `wireframe-canvas`, then this skill again (below). `scrum` (Setup) comes after that, not now; on an agent-only project it is next, after the tour of eve's integrations.

If the user wants to move tasks into beads/GitHub Issues/Linear, point at the file — it's already in the right shape. They can use `gh issue create` per task, `ralph-tui-create-beads` / `ralph-tui-create-json` skills if installed, or invoke `scrum` (Setup mode) to push `tasks.md` to the chosen tracker (Linear, Jira or GitHub) — not a CSV import.

## After the wireframes — bring back what the drawings found

As soon as the canvas is approved, before any sprint. Drawing every screen finds work that the PRD did not name: a reset, an empty state, a settings page.

1. Read `docs/wireframes/screen-inventory.md` beside `tasks.md`. Under each task that builds a screen add `  - Screens: A1, A2`.
2. A screen that no task builds needs one: a new task under its story, or a wider one (estimate it again). One that serves no story is a scope change (`prd-from-idea/references/scope-check.md`).
3. `python3 dev-flow/scripts/steps.py ready <root> --for sprints` must name no screen. `scrum` and the first code are refused until then.
4. Tell the user which tasks the drawings added, then `scrum` (Setup).

The script sees that each screen has a task, not that the task describes it well.

## Important constraints

- **Don't invent acceptance criteria.** If the PRD doesn't specify them for a story, ask the user before writing tasks for that story. A task with vague acceptance is worse than no task.
- **Don't generate a 100-task list from a 3-story MVP.** If the math gives you more than ~15 tasks, you're over-decomposing. Merge.
  **The whole plan** (`meta.json#scrum.plan_scope: full`, the PRD's *— forecast* story sections): the limit holds for each version or stage, not for
  the project. The first is split as always. The later ones get their tasks too, under their own `##` heading, with `(forecast)` after the
  title: estimated and ordered, so that the plan shows the whole effort, and written again at the planning of their sprint
  (`scrum/references/planning.md`); their acceptance is what the PRD knows today, never invented.
- **A red check blocks the merge: say who keeps that, and never ask for a GitHub plan.** On a private repository with the free plan GitHub refuses no merge
  (`git-flow/references/enforcement.md` §Which plan), so *"a pull request with a red test cannot be merged"* is a criterion nobody can meet. Write *"every pull request shows
  the checks, and agents merge only when they are green"*. A paid plan is never a task, a proposal or a question of the plan: the user stays on the free one until they say otherwise.
- **Don't include tasks for non-goals.** They're explicitly out of scope. List them under `## Non-goals` so they stay visible but not actionable.
- **Tag setup tasks with the owning skill.** "Set up auth" should always say `*(addressed by module-add auth)*` — this is the bridge between the task list and the skill ecosystem.
- **One file, one project.** Don't shard `tasks.md` across multiple files.
