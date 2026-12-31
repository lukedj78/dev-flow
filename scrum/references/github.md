# GitHub — the adapter

How each `scrum` operation maps to GitHub when `meta.json#tracker.provider` is `github`. Everything goes through
`gh` (logged in: `gh auth status`), and the issue push is a script, `scripts/github_sync.py`.

## The rules (the user's, 2026-10-14)

- **A sprint is one milestone, named by its goal** (`Sprint 1 — Fondamenta`, not `Sprint 1`), with `due_on` the
  sprint's last day and, in its description, the goal in a sentence, dates, load against capacity, priorities, stories,
  ceremonies, Definition of Done.
- **Every issue carries `priority: Pn`** (P1–P3; P0 only for an S1 bug).
- **Every body is written to the project's format** (`.workflow/issue-format.md`, else `issue-standard.md`), never left as the stub the script creates.
- Size the sprints in **points**, never in hours: agents do the work, and how long it takes is measured, not given (`scrum-model.md` §Real times).
  At Setup no sprint has finished, so propose one number of points per sprint as a guess, from the estimates and how many pieces a sprint
  should hold; with the user's yes write it (`dev-flow/scripts/update_meta.py <root> set scrum.velocity_target=<n>`) and record the question (`dev-flow/scripts/choices.py record --choice velocity`). From the first sprint that finishes, the real velocity counts instead
  (`scrum-model.md` §Sprint planning). Pack in dependency order, setup and domain first; start a new sprint at the boundary between priority bands,
  so a release closes on a sprint boundary. Spare capacity in the last sprint of a release is kept for testing and review. **Each sprint leaves
  something the user can try**: one story whole rather than pieces of three. Write the plan to `.workflow/sprints.md`. **It is a forecast**: each
  sprint has its planning before it begins (`planning.md`).
- **Every sprint of the plan is made at Setup**, one milestone each, and every issue goes into its sprint: the first version only, or every
  version and stage with `scrum.plan_scope: full` (`planning.md` §What a project chooses). At each planning the rest follows (`planning.md` §The rest
  of the plan). Then the first forecast, which is the base: `plan.py <root> forecast --write` (`sprint-end.md` §The forecast).

GitHub Projects v2 is **not** used: the rule is milestones, and the projects already on GitHub use them.

## Operations

| Operation | How |
|---|---|
| The container | the repository (`project-infra-setup` creates it); `tracker.project = {"repo": "owner/name"}`, `url` its address |
| Push issues | `github_sync.py <root> --repo O/N` (`--milestone` only to drop that run's new issues into the current sprint) — creates the open tasks missing from `issue_map`, with `epic:`, `type:`, `estimate: N`, `priority: Pn`, and `area:` and `risk:` from the task's hints; reuses the repo's labels (case-insensitive); records each issue in `meta.json#tracker.issue_map` as soon as it exists. `--dry-run` reads only |
| Name the epics | labels are English: an epic not named yet stops the sync, `--epic "Comprare=buying"` names it once (`scrum.epic_labels`) |
| Labels from an older version | `area: <epic>` and `tipo: …` stop the sync too: `github_sync.py <root> --repo O/N --rename-labels` renames them and every issue keeps its own; it names the bugs that carried one, which need their area again |
| Area and risk on issues made before | `github_sync.py <root> --repo O/N --fill-labels` puts them where they are missing, on open issues only. An area out of `scrum.areas` is refused |
| Bodies | one file per task under `.workflow/issue-bodies/<slug>.md`, applied with `gh issue edit <n> --body-file <file>`, 1 s apart |
| Move into a sprint | `gh issue edit <n> --milestone "<title>"`, sprint by sprint from `.workflow/sprints.md` |
| States | open / closed, plus the labels `status: in progress`, `status: in review`, `status: in testing` (merged, not tried yet) and `blocked` (`scrum.states`), and `needs decision` |
| Estimate | the label `estimate: N` (Fibonacci) |
| Comment | `gh issue comment <n> --body-file <file>` |
| Adopt | `gh issue list --repo O/N --state all --json number,title --limit 1000`, matched by title to `tasks.md`, then `meta_tracker.py record-issues`; an old `.workflow/github-issues.json` or a title-keyed map is folded in by `meta_tracker.py migrate` |

## Moving and closing

`flow.md` says when; `scripts/flow.py` does it, and refuses what the rules forbid.

| | |
|---|---|
| Work begins | `flow.py <root> start 12` — refused when somebody has it |
| Review, in testing, done, dropped | `flow.py <root> check --apply`, after opening, merging or closing the pull request |
| Where it stands | `flow.py <root> say 12 --pr 40 --missing "…"`, with `--decision "…"` when a person has to choose: one comment, rewritten, and the label `needs decision` |
| Blocked | `flow.py <root> block 12 --waits-for "#15"`; `check --apply` takes the label off when #15 is done, and reads GitHub's own *blocked by* too |
| A requirement changed | `changed.py <root> apply` (`--lang it` for a project in Italian) |
| Next sprint | its planning first (`planning.md`): `plan.py <root> propose --post`, then `apply <n> --user-said "…"`; with the standing yes, planned ahead `check --apply` does it as it begins, none planned `start`. Then `flow.py <root> check --apply` begins it |
| The rest of the plan | with the yes to a planning, `apply` (or `refresh --apply` with the standing yes) packs every later sprint again, makes the new ones, closes the empty ones, moves the stages, and writes *Versions* and *Stages* in `.workflow/sprints.md` (`planning.md` §The rest of the plan) |
| The forecast | `plan.py <root> forecast --write [--lang it]`, after the planning: the sprints left and each version's date against the base, and the alerts (`sprint-end.md` §The forecast). `--new-base "…"` after the user's yes to new dates |
| A stage | `plan.py <root> stage --after <milestone> --question "…"`; the user's answer: `plan.py <root> stage-answer <n> --user-said "…" [--no]` |
| Backlog before planning | `backlog.py <root>`, then `backlog.md`. A part of a split issue: `gh api repos/O/N/issues/12/sub_issues -F sub_issue_id=<the part's id, not its number>` |
| Close a sprint | `flow.py <root> close-sprint 3 --to 4` (milestone numbers) — moves what is open, then closes; open bugs only, and no next sprint: they leave it, for `bug-fix`. Refused when other issues are open and no next sprint is named, and while the next one has had no planning |
| Cancel a sprint | `flow.py <root> cancel-sprint 4 --reason "…" --user-said "…"` — its open issues back to the backlog, with the reason (`flow.md` §A sprint) |

**In a cloud session `gh issue`, `gh label` and `gh pr` are refused** (they speak GraphQL). The scripts here already use `gh api`; for the rows
above: `gh api -X PATCH repos/O/N/issues/12 -F body=@<file>` (body), `-F milestone=<number>` (sprint), `-f state=closed`;
`gh api repos/O/N/issues/12/comments -F body=@<file>` (comment). A list:
`gh api "repos/O/N/issues?milestone=<number>&state=closed&per_page=100&page=1"`, page by page (for Adopt: `state=all`, no `milestone`); it also holds the pull requests, the ones with a
`pull_request` field.

GitHub closes an issue by itself only when the pull request targets the **default branch**; with git-flow and `main` as
default nothing closes at the merge into `develop`, and `check --apply` does it. With a tester a merge closes nothing: `flow.md` §Merged is not tried.

## Velocity

Sum the `estimate: N` labels of the issues closed in the last closed milestones
(`gh api "repos/O/N/milestones?state=closed"`, then `gh issue list --milestone "<title>" --state closed --json labels`).

## Data residency

github.com stores data in the US. EU residency is GitHub Enterprise Cloud with data residency (`*.ghe.com`), where the
API base changes (`gh auth login --hostname <name>.ghe.com`).
