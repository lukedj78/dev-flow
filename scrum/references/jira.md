# Jira — the adapter

How each `scrum` operation maps to Jira when `meta.json#tracker.provider` is `jira`. Jira is driven through the
**Atlassian Rovo MCP** (`https://mcp.atlassian.com`, OAuth — the user connects it; tools as listed on Atlassian's
«supported tools» page, read 2026-10-18), plus one script for story points.

**First real run: 2026-10-20** (streaming-hub, a new team-managed Scrum project on Jira Cloud). What the run proved
is in §Verified on a real site below; where it contradicts the table, the verified section wins.

## Connecting

- The MCP needs Jira enabled for the user's account; `delete_jira` and `manage_jira` are off by default. This skill
  never needs the first; the second lets it create the project (§Starting a project).
- Data residency: EU or Germany on the Standard, Premium and Enterprise plans (Atlassian's data-residency page); Free
  is not listed.

## Starting a project

The skill creates the project; Jira adds the board. Checked 2026-12-28 on Atlassian's *Supported tools* and REST pages,
and on what `discover` offers a connected account (Jira now calls a project a *space*).

| Needed | Way | Permission |
|---|---|---|
| Project | `createJiraProject` (MCP) | the `manage_jira` group, **off until an organization admin allows it**, and the user's own right to create projects |
| Project, second way | `scripts/jira_setup.py` (`POST /rest/api/3/project`) | *Administer Jira*, with `JIRA_EMAIL` / `JIRA_API_TOKEN` |
| Scrum board | comes with a project made from a scrum template. `createJiraBoard` only adds one to a **company-managed** project, from a saved filter; it refuses team-managed ones, which have exactly one | `write_jira` (on by default) |
| Sprint | `manageJiraSprint`: `create`, `addIssues`, `start` | `write_jira`, and *Manage sprints* on the project |

First `listJiraProjects`: a project that is already this one is linked, not duplicated. Otherwise, in order:

1. **`discover` "create a jira project" returns `createJiraProject`** → run it with the inputs `discover` gives (they
   cannot be read while the group is off): scrum software template, team-managed, the product's name, a short key.
2. **It answers that `manage_jira` is disabled, and the Jira credentials are already in the environment** →
   `python3 scripts/jira_setup.py <root> --site <name> --key SHOP --name "Mini shop"` (`--dry-run` only reads). It
   creates a team-managed scrum project, waits for the board and prints `project` and `url` for `meta_tracker.py
   upsert`. A second run creates nothing; a key taken by another project is refused.
3. **Otherwise one action for the user**, and which one depends on who they are:
   - *organization admin*: allow **manage_jira** in [Atlassian Administration](https://admin.atlassian.com) → Connectors
     → Atlassian MCP server → Permissions. Once for every future project; then go back to 1. It also lets agents edit
     workflows and screens: say so, and that it can be turned off again afterwards. If the tool is still missing after
     that, reconnect the connector: the group has its own OAuth scope.
   - *not an admin*: create an empty space from the **Scrum** template in Jira (Spaces → +). By default any user may.
     Setup finds it with `listJiraProjects` and does the rest.

   Why it cannot be skipped: Atlassian keeps project creation behind that switch, and no agent can turn it on.
   Do not ask for an API token just for this.

Then the sprint: `listJiraBoardSprints`. A new team-managed scrum project ships with `<KEY> Sprint 1`: `update` it with
the goal and dates (resend the name: `update` clears what is omitted), `create` the next ones, `addIssues`. `start` it
on the day the sprint begins, not at Setup.

**Tested**: the script against a local stand-in for Jira; `manageJiraSprint`, `listJiraBoards` and `createJiraBoard` are
offered by `discover` and `createJiraProject` is named there as hidden. **Not tested**: creating a project on a real
site, by either way, and running those tools.

## Operations

| Operation | Tool | Notes |
|---|---|---|
| Find the project | `listJiraProjects` | record `site` (`<name>.atlassian.net`), `project_key` in `tracker.project` |
| Create the project | `createJiraProject`, else `scripts/jira_setup.py` | §Starting a project |
| Find the scrum board | `listJiraBoards`, `getJiraBoardConfig` | record `board_id`; the config names the board's estimation field |
| Issue types and fields | `listJiraProjectIssueTypesMetadata`, `getJiraIssueTypeMetaWithFields` | which types exist (Story, Task, Bug) and which fields are editable |
| Create an issue | `createJiraIssue` | summary, description (the issue standard), type, labels, priority |
| Edit an issue | `editJiraIssue` | labels, priority; **not story points** (below) |
| Story points | `scripts/jira_estimate.py <root> --key ABC-1 --points 3` | Jira's estimation endpoint, credentials from `JIRA_EMAIL` / `JIRA_API_TOKEN` |
| Move an issue | `listJiraIssueTransitions` → `transitionJiraIssue` | also moves it into a sprint or the backlog |
| Sprints | `listJiraBoardSprints`, `manageJiraSprint` | create, populate, start, close a sprint (since 2026-08-29) |
| Search | `searchJiraIssuesUsingJql` | Adopt discovery, velocity, the duplicate check |
| Comment | `addOrEditJiraIssueComment` | scope-change reasons, the sprint report if the user wants it there |

## Moving and closing

`flow.md` says when; here is how.

- **Move**: `listJiraIssueTransitions`, then `transitionJiraIssue`. A transition's name is not the status it leads to:
  choose by the target, using the names in `scrum.states`. A team-managed project starts with To Do, In Progress and Done
  only, and *In Review* is **one action for the user**, once per project: on the board, **+** after the last column, name it
  *In Review* and drag it before *Done*. The column brings its status with it. Then check with `getJiraBoardConfig` that
  the column has that status, and record the project's own names in `scrum.states`. Until then the issue stays In Progress.
  **Why the skill does not do it** (checked 2026-12-28): no public API adds a column
  ([JRACLOUD-94779](https://jira.atlassian.com/browse/JRACLOUD-94779), open), and the one that creates a project with its
  columns is for the Enterprise plan. The workflow API could add the status alone, but **an issue in a status without a
  column disappears from the board and from the backlog**: never do half of it.
- **A changed requirement**: `scripts/changed.py <root> check` lists it; `getJiraIssue`, `editJiraIssue` for the
  description, `addOrEditJiraIssueComment`, by `flow.md` §A requirement that changes; then `changed.py <root> told SHOP-12`.
- **Blocked**: `labels = blocked AND statusCategory != Done`, plus each issue's *is blocked by* links.
- **Backlog** (`backlog.md`): `project = SHOP AND sprint is EMPTY AND statusCategory = "To Do" ORDER BY priority DESC`; the
  old ones add `AND updated <= -90d`. The parts of a split issue are issues of the same type, linked to it: a sub-task
  cannot be put in a sprint without its parent.
- **Start a sprint**: `manageJiraSprint` `start`, with both dates.
- **Close a sprint**: first `addIssues` to the next sprint for everything not done; a done parent with an open sub-task
  blocks the close in Jira's own screen, so finish or move those too. Then `close`, which **cannot be undone**.
- **Jira moves nothing by itself.** With the GitHub app connected by an admin, an automation rule can move an issue when
  a branch or a pull request is created or merged. The rules are made in Jira by a project admin (Atlassian keeps their
  API closed to OAuth apps, the MCP included), so propose it only if people often merge without the agent. Otherwise the
  agent makes every move and `flow.py check` finds what was missed.
  (<https://support.atlassian.com/cloud-automation/docs/jira-automation-triggers/>, read 2026-12-28.)

## Story points — why a script

`editJiraIssue` sets only fields that are editable on the issue's screen, and writing the story-points custom field
through the MCP is reported not to work. Jira's agile REST writes the **board's** estimation field whatever the
screen: `PUT /rest/agile/1.0/issue/{key}/estimation?boardId=`. `jira_estimate.py` does that with Basic auth from
the environment. It sends the credentials only to `https://<name>.atlassian.net`, or to the exact site in `JIRA_SITE`
(Jira Data Center, a proxy) — `meta.json` is in the repository and must not be able to point them elsewhere. The
token is created by the user at id.atlassian.com → Security, and **never passes through the chat**.

## Priority and severity

Planned work gets the labels `area:…` and `risk:…` from the task's hints, with no space (`scrum-model.md` §Risk); the reasons go in the description.

Jira's priority is native. A bug is the Bug issue type (or the `bug` label where the project has no such type), with
the severity label and a priority: S1 → Highest, S2 → High, S3 → Medium, S4 → Low (set by `bug-triage`).

## Velocity

There is no velocity endpoint. Sum the estimates of the issues Done in the last closed sprints
(`listJiraBoardSprints` state closed, then `searchJiraIssuesUsingJql` `sprint = <id> AND statusCategory = Done`).

## Idempotency

Never create an issue whose `task_key` is in `meta.json#tracker.issue_map`; record each new one with
`meta_tracker.py record-issues` right after it is created.


## Verified on a real site (2026-10-20, team-managed project)

What the MCP exposes has grown since: the lines marked *2026-12-28* say what `discover` offers now. Ask `discover`
before believing a tool is missing.

- **How the tools are exposed.** Only a few are direct tools (`createJiraIssue`, `editJiraIssue`,
  `transitionJiraIssue`, `getJiraIssue`, `searchJiraIssuesUsingJql`, `addOrEditJiraIssueComment`,
  `getAccessibleAtlassianResources`). Everything else is found with `discover` and run through `executeRead` /
  `executeWrite` by name, always with `cloudId` (from `getAccessibleAtlassianResources`, once per session).
- **`listJiraBoards` was not exposed; *2026-12-28*: it is.** Without it, find the board with `getJiraBoardSprintData` (`projectKeyOrId`, `boardType:
  "all"`, a dummy `sprintName`): with no active sprint it errors, with an unknown sprint name it returns the board
  id **and** the list of sprints. A team-managed project has one "simple" board; `createJiraBoard` rejects it.
- **`manageJiraSprint` was not exposed; *2026-12-28*: it is**, through `executeDestructive`. Without it, a new Scrum
  project still ships with `<KEY> Sprint 1` (future): fill it with `createJiraIssue(assignToSprint: <id>)` or
  `transitionJiraIssue(sprintId)`, and write the plan to `.workflow/sprints.md`.
- **Story points work through the MCP** on team-managed projects: the field is `Story point estimate`. Its
  `customfield_*` ID differs per site — read it on the site with `getJiraIssueTypeMetaWithFields`
  (`requiredFieldsOnly: false`), never reuse one from another project. Set it with
  `createJiraIssue(additional_fields: {"<that id>": 3})` and read it back with `getJiraIssue(fields: [...])`. `scripts/jira_estimate.py` stays the fallback for company-managed screens; no token
  was needed here.
- **Priority:** the field is not on a team-managed Story's create screen, yet every issue reads `Medium`. The
  owner chose labels `P1`/`P2`; whether `createJiraIssue(priority: …)` is accepted there is **untested**.
- **Epics:** `issueType: "Epic"`, then Stories with `parent: <EPIC-KEY>` — verified.
- **Task lists:** markdown `- [ ]` is stored escaped (`\[ \]`), shown as literal brackets — readable, not interactive.
- **The project was created by the user** in Jira; *2026-12-28*: see §Starting a project. `createProject` is still an
  Atlassian *Projects* item, not a Jira project: never use it here.
- **Versions (milestones):** `manageJiraProjectVersion` (via `executeDestructive`) creates them, but on a team-managed
  project `fixVersions` is not on the Story screen until the owner turns on **Releases** (Project settings ›
  Features): `editJiraIssue` fails with `INVALID_FIELD_VALUE … "fixVersions" was not found`. Ask the owner first.
- **Subtasks:** `createJiraIssue(issueType: "Subtask", parent: <STORY>)` works (89 created, 2026-10-20); plan kept in
  `.workflow/subtasks.md`.

