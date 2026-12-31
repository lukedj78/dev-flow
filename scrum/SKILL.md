---
name: scrum
description: 'Run a dev-flow project with agile scrum on Linear, Jira or GitHub Issues: records the choice, creates or links the project, pushes `.workflow/tasks.md` into estimated, labelled, prioritised issues, sets up sprints (Linear cycles, Jira sprints, GitHub milestones), then keeps **the tracker as the source of truth** — new tasks up, status and velocity down, each sprint planned to the velocity target, triaged bugs placed in it, a review and a retrospective at its end. Triggers: "porta il progetto in Linear / Jira / GitHub", "crea le issue", "formato delle issue", "modello di issue", "setup scrum", "pianifica lo sprint", "report di velocity", "sposta le issue", "chiudi lo sprint", "revisione dello sprint", "retrospettiva", "chiudi il progetto", "adotta questo progetto", or dev-flow routing from `tasks_split`. Modes: Choose, Setup, Adopt, Sync, Close. Not for: triaging a bug (`bug-triage`), writing or estimating the tasks (prd-to-tasks), fixing the bug or building the app (the owning skill).'
---

# scrum — agile scrum on Linear, Jira or GitHub

This skill owns the **tracker side** of a dev-flow project. It writes to the chosen tracker and to the `tracker` /
`scrum` blocks of `.workflow/meta.json`. It **never** touches app code, and it **never changes `phase`**: it records
state and appends `history`, and is never a phase gate.

The method is the same on every tracker (`references/scrum-model.md`), and so is **the flow**: who moves an issue, when,
and how a sprint and the project are closed (`references/flow.md`). Only the adapter changes; read the one of the
project's tracker, not the others:

| | Reference | How it talks |
|---|---|---|
| Linear | `references/linear.md` | the Linear MCP; cycles and estimates turned on with `scripts/linear_setup.py` |
| Jira | `references/jira.md` | the Atlassian Rovo MCP; the project with `scripts/jira_setup.py` when the MCP may not, story points with `scripts/jira_estimate.py` |
| GitHub | `references/github.md` | `gh`; issues with `scripts/github_sync.py`; a sprint is a milestone |

Issue bodies follow the project's own format, `.workflow/issue-format.md`, decided once with the questions and models in
`references/issue-format.md`; the rules for filling it are `references/issue-standard.md`. Bugs are triaged by
`bug-triage`, which owns severity, priority and duplicates; this skill only places them in a sprint.
The `.workflow/` contract is `references/contracts.md`.

**First, once per conversation**: `python3 <skills>/dev-flow/scripts/version_check.py <root>`, and tell the user at once what is behind
(`dev-flow/SKILL.md` §First, at the start of every job). What waits for the user is told at once, and again until it is
settled: `dev-flow/references/telling-the-user.md`.

## Preconditions

- `.workflow/meta.json` exists (a dev-flow project). If not, say so and stop.
- The tracker's connection works, checked with a read before any write: `list_teams` (Linear), `listJiraProjects`
  (Jira), `gh auth status` (GitHub). No account is created by this skill, and **no token goes through the chat**:
  Jira REST reads `JIRA_EMAIL` / `JIRA_API_TOKEN` and Linear's API `LINEAR_API_KEY` from the environment, GitHub uses `gh auth`, the MCPs the user's
  OAuth.
- **Setup comes after the design and the wireframes**: `python3 <skills>/dev-flow/scripts/steps.py ready <root> --for sprints` first, on every tracker. If it names something, do that
  and stop here: the drawings still add tasks. On GitHub `github_sync.py` refuses by itself. A user who wants the sprints first is asked (`steps.py skip --step order`).
- Setup needs `.workflow/tasks.md` (`prd-to-tasks` first). **Coupled format**: `scripts/task_key.py` derives the
  dedup key from the `- [ ] **<Title>** — <body>` line, splitting on the em-dash; a hand-edited separator breaks
  dedup.

## Read state, then pick a mode

Run `python3 scripts/meta_tracker.py <root>/.workflow/meta.json migrate` first when `meta.json` has an older shape (a
`linear` block, `tracker.kind`, a map keyed by title — `show_state.py` names it): it moves everything into
`tracker` without dropping a key, and keeps titles it cannot find in `tracker.unmatched`.

- No `tracker.provider` → **Choose**.
- A provider, no `tracker.project`, `tasks.md` present → **Setup**.
- The project already exists on the tracker but `tracker.project` or `issue_map` is missing → **Adopt**.
- `tracker.project` present → **Sync**.
- A bug reported (by the user, a test, an alert), or bugs with no severity on the tracker → the `bug-triage` skill,
  whatever the state; then place what it decided (Sync).

Do **one** logical operation per invocation, then stop. Every mode is idempotent.

## Choose (normally done by prd-from-idea)

Ask once where the work is managed. Default: the tracker the project or the client already uses; otherwise GitHub
(the user's choice, 2026-12-28).
Record it: `meta_tracker.py <meta> choose --provider linear|jira|github`.

## Setup (new project)

**The choice of the tracker is the yes for creating on it** (the user's rule, 2026-12-28): say in one line what is
about to be created and where, then create it — project, board, sprint, labels, issues. Ask only when the provider was
`Assumed:` and not chosen, when a project with this name or key already exists and is not clearly this one, or when a
setting would change for other people too (a Linear team with more members).

1. **Create the container**, or link the one that exists: a Linear Project under the team; a Jira scrum project, whose
   board comes with it; the GitHub repository. The reference's §Starting a project gives the order of the ways.
2. **Turn on the sprints**: Linear, cycles and estimates (`scripts/linear_setup.py`; Linear then generates the cycles);
   Jira, `manageJiraSprint`; GitHub, the milestone named by the sprint goal. Then the states.
   When a step is out of reach, ask the user for **the one action** the reference names, with its link and the reason,
   do everything that does not depend on it, and check with a read once they say it is done. Never ask for a new
   token or API key where a switch in the app is enough.
3. Labels: **discover, don't assume.** Map the buckets (web / agent / scaffold) and the severity labels onto what the
   tracker already has; create only what is missing (`scrum-model.md`). The families (`epic:`, `area:`, `severity:`…)
   and their meaning are the same in every project; only the values of `epic:` and `area:` are the project's. Write both
   lists in `meta.json#scrum`, in English: `epic_labels` from the headings of `tasks.md`, `areas` from the pages of the
   PRD (about ten, each with a few words on what it holds). A project already set up without `areas` gets it now.
4. Push `tasks.md` → issues, one per open task: estimate from the `Estimated:` hint (Fibonacci: difficulty, not hours), priority from the
   `Priority:` hint, area and risk from theirs (`scrum-model.md` §Risk), labels. GitHub: `scripts/github_sync.py <root> --repo O/N` (it migrates an older map first and
   names the tasks with no priority). Linear and Jira: the reference's tools, then `meta_tracker.py <meta>
   record-issues --mapping '{"<task_key>": "<KEY>"}'`. **Then pack the sprints** (`scrum-model.md`: by priority band
   and capacity **in points**, a guess in `scrum.velocity_target` until a sprint has finished, spare capacity kept at the end of a release) and assign each issue to its sprint — on GitHub
   `gh issue edit <n> --milestone "<Sprint N — goal>"`, with the plan in `.workflow/sprints.md`, and there the versions too (`references/project-page.md`). Never every task into
   Sprint 1. Every sprint of the plan is made now: the first version, or the whole project with `scrum.plan_scope: full` (the PRD's *— forecast*
   stories). The plan is a forecast: each sprint has its planning before it begins, and the rest follows it (`references/planning.md`). **The PRD's
   stages**, if it has any: one issue each, `plan.py <root> stage --after <milestone> --question "…"`, which writes its line in `sprints.md` too
   (`planning.md` §Stages). Last, the first forecast, the base the later ones are set beside: `plan.py <root> forecast --write`.
5. **The issue format**: when `.workflow/issue-format.md` is missing, `references/issue-format.md` — read the signals,
   ask what is left in one go, one yes on two samples, save the file. When it exists, ask nothing. Then write the bodies
   to it, by the rules of `references/issue-standard.md`.
6. Persist: `meta_tracker.py <meta> upsert --provider P --project '<json ids>' --url <url>` (it also ensures the
   `scrum` defaults), then `scripts/flow.py <root> install` (the rules for moving issues, in the project's `AGENTS.md`),
   then a history entry through `dev-flow/scripts/update_meta.py append-history --skill scrum`
   (`action: setup`). No phase bump.

## Adopt (existing project, partly on the tracker)

1. Discover the existing project and issues (reads only).
2. Match issues to `tasks.md` by title → `task_key`, and **backfill** `issue_map` with `record-issues`; create
   nothing.
3. `ensure-scrum`, then `upsert` with the discovered ids, then `flow.py <root> install`. History `action: adopt`.
4. No `.workflow/issue-format.md`: derive it from the best issues already there (`references/issue-format.md`).

## Sync (ongoing)

- **Put the board in step first**: `scripts/flow.py <root> check` (`--apply` on GitHub), by `references/flow.md`. Issues
  move with the work, not at Sync: this catches what was merged or dropped with nobody looking.
- **Read the blocked issues again**: does what each one waits for still hold (`flow.md` §Blocked)?
- **Tell the issues what changed in `tasks.md`**, before pushing new tasks: `scripts/changed.py <root> check`, then
  `apply` on GitHub. A comment always; the description only where the old words still stand; people's text never
  (`flow.md` §A requirement that changes).
- **Review and retrospective of the sprint whose work is done**, first (`references/sprint-end.md`): the user is shown what was done
  and says if it is right; the agents say what slowed them down and propose changes. No answer holds anything back.
- **Then the planning of the next sprint**, which starts from them, from the open bugs and from the velocity just measured
  (`references/planning.md`). With the yes, every sprint after it follows, to the last (§The rest of the plan), and the forecast is
  made again: `plan.py <root> forecast --write` (`sprint-end.md` §The forecast), its alerts in the same message.
- **Close the sprint whose goal is reached**, or whose last day has passed, and start the next **after its planning** (`flow.md` §A sprint). With its features done and the next one planned and approved, `check --apply` has closed it and begun the next; with no next one it closes nothing and says `sprint_goal_reached`: the sprint's end, then `close-sprint`; `sprint_to_plan` asks for the planning; `stage_waits` for the user's answer at a stage.
- **Push new tasks**: each `tasks.md` line whose `task_key` is not in `issue_map` (GitHub: `github_sync.py` does
  exactly this; `--milestone` puts that run's new issues straight into the current sprint). Never push an existing
  issue again — the tracker owns status, ordering, estimates.
- **Pull status and velocity** from the tracker (the reference says how).
- **Place the triaged bugs** (read the severity, never set it): S1/S2 into the current sprint, outside the velocity
  target; S3 raised at the next sprint planning; S4 in the backlog. One that still has `triage: to confirm` is reported
  as waiting for the user. Bugs with no severity yet: run `bug-triage` first.
- **Put the backlog in order before planning**, once per sprint, with the next sprints planned ahead (`scrum.refine_ahead`): priorities, risk (a second agent reads it for the sprint), issues too big for a sprint, the old ones.
  Taking something out is always the user's answer (`references/backlog.md`).
- **Plan the sprint**, every time, also one planned at Setup: propose it and wait for the user's yes, or let their standing one do it (`references/planning.md`; a proposal may be there already, `proposals_waiting`), up to what fits (`scrum-model.md` §Sprint planning), only with issues that have acceptance criteria,
  and write its test book from them (`qa-testing`, if installed). New work pushed into a running sprint extends the book.
- **Say where the issues in review stand**: the ones in `status_to_write` (`flow.md` §Where it stands).
- **Report to chat**: first what `needs_decision` names, then committed vs done, carry-over, the real times with **the wait for the user on its own** (`scrum-model.md` §Real times), blocked, planned work at high risk with its reason, open bugs by severity. Then make the project's page again
  (`scripts/project_page.py`, `references/project-page.md`): on time or late, roadmap, what is going on, bugs, burndown, velocity. Its link goes in the report.
  With git-flow, when the last issue planned for a version is done: `git-flow/references/release-readiness.md`.
- An issue created mid-sprint that matches no PRD story is a **scope change**: it passes
  `prd-from-idea/references/scope-check.md` before it enters the sprint. A descoped story's issues go back to the
  backlog with the reason in a comment — never deleted.
- History `action: sync`.

**Unattended, in the morning**: `references/unattended.md`. It is asked in the one question on automatic jobs
(`dev-flow/references/jobs.md`), and no job exists without that yes in the project.

## Close (the project is over)

The user says so, or everything is done and they agree: `references/flow.md` §The project.

## Definition of Done (per run)

- **Setup**: the tracker lists the pushed issues; `meta.json#tracker` populated; a re-run creates **no duplicates**.
- **Sync**: the board matches the pull requests, no sprint is open past its end, the sprint holds planned issues up to the velocity target, and a report was given; the last closed sprint has its review and retrospective in `.workflow/sprints.md`, and the forecast at its top; no issue asks for something `tasks.md` no longer says.
- Scripts green: `cd scrum/scripts && python3 -m unittest discover -p 'test_*.py'`.

## What this skill does NOT do

- Write or estimate the tasks (`prd-to-tasks`), triage a bug (`bug-triage`), fix it or build the app (the owning skill).
- Hold meetings, or a daily standup: the board says it.
- Move a project from one tracker to another, or support other trackers.
- Bump `phase`.
