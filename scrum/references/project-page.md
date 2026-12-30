# The project's page

One page for each project, the one place to see how it is going. The rule is the user's (2026-12-28): a picture at a
glance, **read from where things already live and never edited by hand**, so that nothing is kept in two places.

```bash
python3 scripts/project_page.py <root> --lang it        # the project's language: en or it
```

It writes `.workflow/project-page.html`: one file, no server. Do not commit it, it can always be made again: add it to
`.gitignore` the first time.

**When**: at the end of every Sync, with nothing asked. In the morning run only when that agent can publish; on GitHub a
quiet morning starts no agent, so the page waits for the next Sync. Its last line says the day it was updated.

## What it shows, and where it is read

| | Read from |
|---|---|
| **On time or late**, the title | the work left in the planned sprints, at the times measured on the last issues (`scrum-model.md` §Real times), against the last planned day; with fewer than three measured, at the average of the closed sprints that had enough work. The numbers are written under it. Two days are still on time; with neither it says that it is too early. Under it, the alerts of the last forecast (`sprint-end.md` §The forecast): a version that slips, a project that grew |
| **Roadmap**: the sprints in order, the features of each with their progress, the issues when one is opened | sprints and issues: the tracker. Features: the `### US-` and `##` headings of `tasks.md`, through `tracker.issue_map`. The versions and the stages are marks along the sprints |
| **Now**: waiting for the user, in progress, blocked | the labels `triage: to confirm`, `needs decision` and `blocked`, the state of the issues; on GitHub also the `Waits for:` reason |
| **Quality**: open bugs by severity, is the next version ready | `severity:` labels; `triage.py blockers`, `book.py ready`, the checks of `develop`. What was not read is *not checked*, never a yes. It does not replace `git-flow/references/release-readiness.md` |
| **Real times**: by sprint, the hours of work, those spent waiting for the user, those blocked | the `status:`, `needs decision` and `blocked` labels, by the day and hour they came and went |
| **Burndown and velocity** | the tracker's history, below |
| **Reviews and retrospectives** | `.workflow/sprints.md` (`sprint-end.md`) |

**The versions are the one thing nothing held.** They live in `.workflow/sprints.md`, on every tracker, and only there:

```markdown
## Versions
- **1.0.0** — buying, from start to end (Sprint 1, Sprint 2)
- **1.1.0** — search and email (Sprint 3)
```

Setup writes them with the plan of the sprints; a project without them gets them at the next Sync, from what is already
decided. The stages, where the work waits for the user's yes, are a section of their own, `## Stages` (`planning.md` §Stages). Moving something to another version is the user's choice (`prd-from-idea/references/scope-check.md`). A version is
out when its tag or release exists: do not write it here.

**A security problem never shows its details**: no title, no number, only that there is one. A bug nobody has judged keeps its
number and loses its title, because it may be one. The review and the retrospective are shown as they are written: never name an
open security problem there.

## Where the user sees it

- **An agent that can publish a private page** (Claude: an artifact): publish it, then
  `project_page.py <root> --published <url>`. From then on the script prints `published_at`: **update that page, never
  create a second one**, and name the link in the report. It stays private to the user: sharing it is theirs.
- **Any other agent**: give the user the file's path. They open it in a browser.

## The history behind the charts

**Nothing is estimated**: a day that cannot be known is not drawn.

| | History | Needs | To know |
|---|---|---|---|
| GitHub | issue events: in and out of a milestone, closed, reopened, `estimate:` labels | `gh` | complete. The first day is the due date minus `scrum.cadence_weeks`, or the day the milestone was created if later; a renamed milestone loses the days before, and the page says so |
| Linear | the cycle's daily totals | `LINEAR_API_KEY`; `--repo` for the checks | the cycle is the whole team's, so other projects of the team are counted, and the page says so |
| Jira | each issue's changelog | `JIRA_EMAIL`, `JIRA_API_TOKEN`; `--repo` for the checks | one request for each issue still open or changed since the oldest sprint shown |

A key that is not in the environment is not asked for just for this page. Read sprints and issues with the tracker's MCP instead
and pass them with `--data`: the page then has everything but the burndown, and says why. Never fill `days` in by hand.
Without `items` it has the sprints alone.

```json
{"unit": "points",
 "sprints": [{"name": "Sprint 4 — Orders", "start": "2026-12-21", "end": "2027-01-03", "state": "active",
              "committed": 26, "done": 13, "carried": 0, "days": []}],
 "calendar": [{"name": "Sprint 5 — Search", "start": "2027-01-04", "end": "2027-01-17", "state": "future"}],
 "items": [{"key": "SHOP-12", "title": "Order list", "url": "https://…", "state": "open", "step": "in_progress",
            "sprint": "Sprint 4 — Orders", "points": 5, "labels": ["bug", "severity: S3"],
            "time": {"start": "2026-12-22T09:00:00+00:00", "end": null, "work": 1.5, "answer": 0.5, "blocked": 0}}],
 "waits": {"SHOP-12": "the reason written on the issue"}}
```

`calendar` holds every sprint, the running and the closed ones too; `state` is open, done or dropped; `step` is todo,
in_progress, in_review or in_testing. `time`, in hours, only where the tracker's history says it: leave it out otherwise.

- **Planned** is what the sprint held at the end of its first day. What came in later is marked on the line.
- **Points**, when at least half of the sprints' issues have an estimate; else it counts issues. Issues with no estimate are named.
- **Not planned** and duplicate issues leave the total, they are not done work. The charts show the last eight sprints.

**Tested**: on GitHub, on a real project's first sprint. **Not tested**: a real Linear workspace or Jira site; the logic is
tried against stand-ins.
