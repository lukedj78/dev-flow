# The project's sprint page

One page for each project, to see at a glance how the work is going. The rule is the user's (2026-12-28): the current
sprint's **burndown** (what is left, day by day), the **velocity** of the sprints (what was planned, what was finished),
and the **reviews and retrospectives** (`sprint-end.md`). It is light, and nobody fills it in.

```bash
python3 scripts/sprint_page.py <root> --lang it        # the project's language: en or it
```

It writes `.workflow/sprint-page.html`: one file, no server. Do not commit it, it can always be made again: add it to
`.gitignore` the first time.

**When**: at the end of every Sync, with nothing asked. In the morning run only when that agent can publish; on GitHub a
quiet morning starts no agent, so the page waits for the next Sync. Its last line says the day it was updated.

## Where the user sees it

- **An agent that can publish a private page** (Claude: an artifact): publish it, then
  `sprint_page.py <root> --published <url>`. From then on the script prints `published_at`: **update that page, never
  create a second one**, and name the link in the report. It stays private to the user: sharing it is theirs.
- **Any other agent**: give the user the file's path. They open it in a browser.

## Where the numbers come from

From the tracker's own history. **Nothing is estimated**: a day that cannot be known is not drawn.

| | History | Needs | To know |
|---|---|---|---|
| GitHub | issue events: in and out of a milestone, closed, reopened, `estimate:` labels | `gh` | complete. The first day is the due date minus `scrum.cadence_weeks`; a renamed milestone loses the days before, and the page says so |
| Linear | the cycle's daily totals | `LINEAR_API_KEY` | the cycle is the whole team's, so other projects of the team are counted, and the page says so |
| Jira | each issue's changelog | `JIRA_EMAIL`, `JIRA_API_TOKEN` | one request for each issue changed since the oldest sprint shown |

A key that is not in the environment is not asked for just for this page. Read the sprints with the tracker's MCP instead and pass
them with `--data`: the page then has the velocity, no burndown, and says why. Never fill `days` in by hand.

```json
{"unit": "points", "sprints": [{"name": "Sprint 4 — Orders", "start": "2026-12-21", "end": "2027-01-03",
  "state": "active", "committed": 26, "done": 13, "carried": 0, "days": []}]}
```

- **Planned** is what the sprint held at the end of its first day. What came in later is marked on the line.
- **Points**, when at least half of the sprints' issues have an estimate; else it counts issues. Issues with no estimate are named.
- **Not planned** and duplicate issues leave the total, they are not done work. The last eight sprints are shown.

**Tested**: on GitHub, on a real project's first sprint; Linear's query against its published schema. **Not tested**: a real
Linear workspace or Jira site; the logic is tried against stand-ins.
