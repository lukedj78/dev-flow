# Linear and Jira

For a dev-flow project whose `meta.json#tracker.provider` is `linear` or `jira`. The rules are `SKILL.md`'s; only the
hands change, and here **no script holds them**: apply them yourself, in this order. Tools and their traps are in
`scrum/references/linear.md` and `scrum/references/jira.md`.

| Step | Linear | Jira |
|---|---|---|
| Find the queue | `list_issues`: open, bug label, no severity label | `searchJiraIssuesUsingJql`: type Bug, not done, no severity label |
| Duplicates | `list_issues` by words, closed ones too | the same JQL with `text ~ "…"` |
| Decide | `save_issue`: severity label and priority | `editJiraIssue`: severity label and priority |
| Reason | `save_comment` | `addOrEditJiraIssueComment` |

1. **Priority**: P0 is Linear 1 (urgent), Jira Highest; P1 is 2, High; P2 is 3, Medium; P3 is 4, Low.
2. **S1 and S2** need the second agent's severity in the comment. **The user's lane** gets the severity and the `triage: to confirm` label **in the same write**, and no priority:
   the proposal goes in the comment. The label removed by a person is the yes.
3. **One issue per key**: search for the key before creating, and put it on the first line of the body.
4. A security hole goes on the tracker only if everyone who can read the project may know it. Otherwise tell the user.
5. The summary has the same order as `triage.py report`: to confirm, decided, duplicates, closed, waiting, left.

Automatic runs, at a fixed hour or at every new issue: `unattended.md` and `schedulers.md`, same question, same record.
An unattended run needs a connection that does not ask for a sign-in; check it with one read before the first night.
Nothing here has been tried on a live Linear or Jira queue yet: do the first run with the user watching.
