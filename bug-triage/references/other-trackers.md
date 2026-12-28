# Linear and Jira

For a project whose `meta.json#tracker.provider` is `linear` or `jira`. **The same scripts hold the same rules**:
`triage.py` and `bug-fix`'s `fix.py` read the provider and work there, with `ABC-12` where GitHub has `12`. The pull request
stays on GitHub and says `Closes ABC-12`; with the user's yes (`.github/bug-fix.json`) it merges alone there too.

## Once

The scripts need a key, because nobody can sign in for them at night:

| | In the environment | Created at |
|---|---|---|
| Linear | `LINEAR_API_KEY` | Settings → Security & access → Personal API keys |
| Jira | `JIRA_EMAIL`, `JIRA_API_TOKEN` (`JIRA_SITE` only when the site is not `*.atlassian.net`) | id.atlassian.com → Security |

The user creates it and puts it in the environment, or in the job's secrets: never in the chat or in a file of the
repository. The scripts send it only to `api.linear.app` or to the Jira site; an environment that filters the network has to
allow that host. Where the team or the project is comes from `meta.json#tracker.project` (`team_id`; `site`, `project_key`),
written by `scrum`'s Setup. Check with one read: `triage.py queue --repo O/N`.

**One account for triage and fixes.** A triage comment counts only when it comes from the account of the key, since these
trackers do not say who may write to the code. A bug triaged with another account reads as *never triaged*.

## What differs from GitHub

- **Labels.** Jira allows no spaces: `triage: to confirm` is written `triage:to-confirm`, `severity: S2` `severity:S2`. A
  person who removes `triage:to-confirm` says yes to the recommendation, as on GitHub.
- **Priority** is also the native field: P0 is Linear Urgent, Jira Highest; P1 High; P2 Medium; P3 Low. A person can change
  it there and the fixes follow. The `priority: P1` label only says that the triage decided.
- **What the queue takes**: on Jira type Bug or the bug label; on Linear the bug label, or no label and no cycle.
- **The board**: `fix.py` moves the issue as the work goes: claimed, in review, done, back to do when dropped. Forward only,
  with the names in `meta.json#scrum.states`. `triage.py` closes duplicates and unanswered questions as canceled.
- **Security**: with private code a hole is a normal issue, read by everyone who can open the project. With public code it goes to
  the private repository: `references/security.md`.

## By hand

With no key, use the connector and follow the rules yourself. **Nothing merges alone then**: the gate cannot read the bug.

| Step | Linear | Jira |
|---|---|---|
| Find the queue | `list_issues`: open, bug label, no severity label | `searchJiraIssuesUsingJql`: type Bug, not done, no severity label |
| Duplicates | `list_issues` by words, closed ones too | the same JQL with `text ~ "…"` |
| Decide | `save_issue`: severity label and priority | `editJiraIssue`: severity label and priority |
| Reason | `save_comment` | `addOrEditJiraIssueComment` |

S1 and S2 carry the second agent's severity in the comment. The user's lane gets severity and `to confirm` **in the same
write**. One issue per key: search for it first, and put it on the first line of the body. The summary has the order of
`triage.py report`. Do not mix the two ways on one bug: the scripts do not read a comment written by hand.

Not tried yet on a live Linear or Jira: do the first run with the user watching.
