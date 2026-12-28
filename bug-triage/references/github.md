# GitHub — the commands

`scripts/triage.py` uses `gh api` only. Run it from the project root, or pass `--root`; `--repo O/N` always. Texts are
files, written in the project's language; one that holds an email address is refused.

| Step | Command |
|---|---|
| Report | `file --title T --body-file B --key e2e/pay.spec.ts:card` |
| What needs a decision | `queue --limit 20`: `confirmed` (a person removed the label), `answered` (the reporter replied), `new` |
| Decide | `apply N --severity S3 --evidence reproduced --where production --text-file F [--priority P2] [--second S2] [--needs-person "…"]`; with git-flow, instead of `--where`: `--published v1.2.0:broken --develop 1a2b3c4:works [--fixed-by <commit>]` |
| Ask the reporter | `info N --text-file F` |
| Duplicate | `duplicate N --of M --text-file F --second-agrees` closes it; without the flag it is only marked |
| Close what nobody answered, or what a release has now fixed | `tidy` |
| What stops a release | `blockers`: exit 3 when there is something |
| The hotfix is published | `shipped N --commit <its merge commit>` closes the issue |
| Not a bug | `other N --label question`, a label the repository already has |
| Security | `hold N` (below) |
| The person's answer | `confirm N --user-said "…" [--severity S2] [--priority P1]`, or `confirm N --on-github` |
| The agents' lane | `ready [--json]` |
| Summary | `report --hours 24` |

Exit 2 is a rule that refused, and it names the way through. Exit 1 is GitHub or the network: run it again, every
command can be repeated.

Search before calling something new, open and closed:

```bash
gh api -X GET search/issues -f q='repo:O/N is:issue "the error text"' --jq '.items[] | [.number, .state, .title] | @tsv'
```

## What the queue takes

Open issues with no severity that carry the bug label or the Bug type, plus the ones nobody has classified at all (no
label, no type, no milestone). An issue with other labels, a scrum task for example, is not read.

## Labels

The repository's own spelling wins (`severity::3`, `sev3`, `P2`…), then `meta.json#scrum`, then `severity: S3` and
`priority: P2`, created when missing. Two are this skill's: `triage: to confirm` and `triage: needs info`. State lives
in the labels, and in a comment that starts with a hidden marker; a marker written by someone without write access is
ignored.

## No answer

`tidy` closes a `needs info` that had no answer for 20 days (the
[Kubernetes](https://www.kubernetes.dev/docs/guide/issue-triage/) rule), and the report names it. One that someone
reopens goes back to the queue and `tidy` leaves it alone.

## Security

A public issue tells everyone before the fix exists. So:

- **Not reported yet**: `file --security` refuses on a public repository. Open a draft advisory, which only the
  repository's admins and security managers read:

  ```bash
  gh api -X POST repos/O/N/security-advisories --input advisory.json
  # {"summary": "…", "description": "steps, impact, where", "severity": "high",
  #  "vulnerabilities": [{"package": {"ecosystem": "other", "name": "O/N"}}]}
  ```
- **Already on a public issue**: `hold N`, which adds only `triage: to confirm`. No comment, no severity: either would
  confirm it to a stranger. Details go in the draft advisory.
- The token may not have that right (advisories need their own permission). Then the summary says that a security
  report waits on issue N, with no details, and the user opens the advisory.
- A secret in an issue or a log: say that it must be revoked, never copy it. Editing the issue does not hide it.

Endpoint and required fields: [GitHub's REST reference](https://docs.github.com/en/rest/security-advisories/repository-advisories),
read 2026-12-28. `"ecosystem": "other"` `[VERIFY]` on the first real advisory.
