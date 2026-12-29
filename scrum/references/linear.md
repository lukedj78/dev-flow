# Linear — the adapter

How each `scrum` operation maps to Linear MCP tools when `meta.json#tracker.provider` is `linear`. Tool names/params below have been exercised
live and are confirmed for this workspace; the one part that stays workspace-specific and needs
re-checking on a new workspace is the **label taxonomy** (flagged `[VERIFY]` at that row) — everything
else does not need re-verification.

> **Why that marker can't be closed from here** (checked 2026-08-26, **re-checked 2026-11-05 and unchanged** — both quoted phrases are still on the page, and `list_issues` / `create_issue` / any `search_*` name still appear nowhere on it): Linear's own MCP page does not
> enumerate tool names — it says only that the server *"has tools available for finding, creating and
> updating objects in Linear like issues, projects, and comments — **with more functionality on the
> way**"*. So the table below is confirmed by having *run* it, not by reading a spec, and the only way
> to re-confirm it on another workspace is to run it there. That is the honest shape of this
> dependency, not a gap in the write-up.

## Connecting — and the endpoint worth knowing

From <https://linear.app/docs/mcp> (2026-08-26): transport is **Streamable HTTP**, setup is OAuth 2.1
with dynamic client registration (a bearer token or Linear API key also works).

⚠️ **There is a read-only endpoint, and this skill's Sync/Adopt discovery should prefer it.**

| Endpoint | Exposes |
|---|---|
| `https://mcp.linear.app/mcp` | read **and** write (the default) |
| **`https://mcp.linear.app/mcp/readonly`** | *"only ever exposes read tools"* |

There is also a scope route: connect to `/mcp` but request only the **`read`** OAuth scope, and
*"the underlying token can't reach write APIs"*. Either way the guarantee is enforced by the server,
not by the agent remembering to behave — which is the right place for it when a skill's whole job is
writing to someone's issue tracker. Reach for a read-write connection only for the modes that actually
write.

| Operation | MCP tool | Notes |
|---|---|---|
| Turn on cycles and estimates | none — `scripts/linear_setup.py <root>` | §Starting a project. |
| Resolve team | `list_teams` | The workspace's team (today the user's single team, `Lucadigerlando`). Always call first. Record `team_id`, `team_name`, `project_id` in `tracker.project`. |
| List / find project | `list_projects` | Adopt mode discovery. |
| Create / link project | `save_project` | One per dev-flow project. Capture id + url. |
| Create milestone | `save_milestone` | Map epics from `tasks.md`. |
| Create issue | `save_issue` | Pass title, description, estimate, labels, project, milestone, `cycle`, `state`. `estimate` (numeric Fibonacci point) **works** when the team has an estimate scale enabled — confirmed live. |
| List issues | `list_issues` | Status/velocity pull; duplicate check in DoD. |
| Issue statuses | `list_issue_statuses` | Confirms the state names in `scrum-model.md`. |
| Issue labels | `list_issue_labels` / `create_issue_label` | **Discover the workspace taxonomy and map onto it** (see `scrum-model.md`); don't assume `epic:*`/`type:*`. Create a label only when nothing matches. `[VERIFY]` — **and this one is permanent**: a label taxonomy is a property of *someone's workspace*, not of Linear, so it cannot be verified once and stamped like a version number. Re-discover on every workspace, and expect it to drift inside one. Discovery is a read — use the read-only endpoint above. |
| Cycles | `list_cycles` | **List only.** Nobody creates a cycle by hand: Linear generates them once the team has cycles on (§Starting a project). Then attach issues via `save_issue`'s `cycle` field. |
| Comment | `save_comment` | Optional: post the sprint report as a project comment (still also to chat). |

## Starting a project

What Linear lets an agent create, checked 2026-12-28 on Linear's docs, changelog and public GraphQL schema:

| Needed | Who creates it | Permission |
|---|---|---|
| Project, milestones, labels, issues | the MCP: `save_project`, `save_milestone`, `create_issue_label`, `save_issue` | the user's own, with a read-write connection that includes the team |
| Cycles (the sprints) | Linear, on its own schedule, once the **team** has cycles on. `cycleCreate` "always returns an error; cycles are generated from the team's cycle settings" | managing the team's settings |
| Estimates | a team setting too | the same |
| A team | not needed: a workspace always has one, and Free stops at 2. `teamCreate` exists in the API; use it only if the user asks for a separate team | creating teams, which an admin may restrict |

Linear documents no MCP tool for team settings. In order:

1. `list_teams`, then `save_project` under the team.
2. **The connected MCP lists a tool that edits team settings** → use it, with the script's rules below. Look at the
   tool list: Linear adds tools without a public list.
3. **`LINEAR_API_KEY` is already in the environment** → `python3 scripts/linear_setup.py <root> --team <id>`
   (`--dry-run` shows the change). It turns cycles on with the length in `scrum.cadence_weeks`, the extended
   Fibonacci scale (up to 13 and 21) and an *In Review* status, **only where they are missing**; what the team already uses stays and comes back in
   `notes`. It prints the cycles. Exit 3: the team has other members, whose settings would change too, so ask once and
   pass `--shared-ok`.
4. **Otherwise one action for the user**, once per team: *Team settings → Workflows → Cycles → Enable cycles* (2 weeks),
   and in the same settings *Estimates → Fibonacci, extended* and an *In Review* status (*Issues → Statuses*). Why: it is a team setting and the MCP cannot reach it.
   Do not ask for an API key instead: it is longer and leaves a secret around.

Meanwhile create the project and the issues; when cycles are on, `list_cycles` gives them and `save_issue` puts the
issues in. A sub-team takes its cycles from the parent team: turn them on there.

**Tested**: the script's queries validate against Linear's published schema and its logic against a stand-in.
**Not tested**: a run on a real workspace, which permission an API key needs for `teamUpdate` (Linear lists Read,
Write and Admin without mapping them), and how soon the first cycle appears.

## Moving and closing

`flow.md` says when; here is how.

- **Move**: `save_issue` with `state`, by the names in `scrum.states` (`list_issue_statuses`). A team with no *In Review*
  status: `linear_setup.py` adds it (§Starting a project); until then the issue stays In Progress.
- **A changed requirement**: `scripts/changed.py <root> check` lists it; `get_issue`, then `save_issue` with the
  description and a comment, by `flow.md` §A requirement that changes; then `changed.py <root> told LUC-12`.
- **Blocked**: `list_issues` with the `blocked` label, plus the *blocked by* relations of each issue.
- **Backlog** (`backlog.md`): `list_issues` with no cycle, in the backlog and unstarted statuses, by priority. A part of
  a split issue is a sub-issue: `save_issue` with the parent. The old ones are those not updated for 90 days.
- **Cycles start and close by themselves**, and unfinished issues roll over to the next one. Take the report from
  `list_cycles` and `list_issues`; there is nothing to close.
- **The project**: `save_project` with a status of the completed category.
- **The GitHub integration does part of this alone** once an admin has connected it (*Settings → Integrations → GitHub*):
  by default a linked pull request moves the issue to In Progress when opened and to Done when merged, **into any
  branch**. It is worth proposing once at Setup, because it also catches merges nobody told the agent about. In Review
  needs a line in *Team settings → Issues → Rules → Pull request and commit automations*. Without it the agent makes
  every move and `flow.py check` finds what was missed. (<https://linear.app/docs/github>, read 2026-12-28.)

## Idempotency
Never create an issue whose `task_key` is already in `meta.json#tracker.issue_map`. Re-running Setup/Sync must be a no-op for already-pushed tasks. Verify by re-running and confirming `list_issues` count is unchanged.

## Headless loop handoff
The autonomous server loop (Linear → Claude Code → PR) uses a **Linear API key**, not this MCP — see `docs/loop-engineering.md` §1. The states, atomic-issue rule, and `type:*` labels there are the same conventions this skill sets up, so a project bootstrapped here drops straight into that loop. The Linear meter is separate from both billing meters in that runbook (it's just the PM tool).

## Priority and severity

Planned work gets the labels `area: …` and `risk: …` from the task's hints (`scrum-model.md` §Risk); the reasons go in the description.

Linear's priority is native (`save_issue` `priority`: 0 none, 1 urgent, 2 high, 3 medium, 4 low — the API's scale;
check it on the first real run, the MCP docs do not list parameters). A bug carries the severity label
(`scrum.severity_labels`) **and** a priority: S1 → 1, S2 → 2, S3 → 3, S4 → 4 (set by `bug-triage`).

## Velocity

Completed points of the last cycles (`list_cycles`, `list_issues` filtered by cycle and state Done).
