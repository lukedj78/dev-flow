# GitHub — the commands

`scripts/triage.py` uses `gh api` only. Run it from the project root, or pass `--root`; `--repo O/N` always. Texts are
files, written in the project's language; one that holds an email address is refused, unless its domain is reserved for examples
(`example.com`, `.test`).

| Step | Command |
|---|---|
| Report | `file --title T --body-file B --key e2e/pay.spec.ts:card --from "nightly test, e2e/pay.spec.ts"`, with `--shot "as it is=a.png" --only-test-data` or `--no-picture "<why>"` |
| A picture later, or why there is none (a pull request too) | `app-verification/scripts/attach.py N …` · `no-picture N --why "<why>"` |
| What needs a decision | `queue --limit 20`: `confirmed` (a person removed the label), `answered` (the reporter replied), `new`, `question`. `--mark` also puts `triage: queued` on them |
| Decide | `apply N --severity S3 --kind data [--area cart] --evidence reproduced --where production --text-file F [--priority P2] [--second S2 [--second-priority P2]] [--needs-person "…"]`; with git-flow, instead of `--where`: `--published v1.2.0:broken --develop 1a2b3c4:works [--fixed-by <commit>]` |
| The first reading, and the unattended triage | `scripts/guard.py`: `references/untrusted-text.md` |
| Set aside, and the user says it may be worked on | `guard.py approve N --user-said "…"` |
| Being examined, or not any more | `start N` · `stop N`; without a number, `stop` clears every one |
| Fixed already, not out yet | `apply` … `--fixed-by <commit> --release 1.0.2 --tell "<words for the reporter>"` |
| Kind and area only | `label N --kind data --area cart` |
| Ask the reporter | `info N --text-file F [--outside]` |
| Duplicate | `duplicate N --of M --text-file F [--adds-file F] --second-agrees` closes it; without the flag it is only marked |
| Close what nobody answered, or what a release has now fixed | `tidy` |
| Has every open issue an outcome? | `check`, at the end of a triage: exit 3 lists the ones without, and what is missing |
| What stops a release | `blockers`: exit 3 when there is something, 4 when nothing shows but the private security reports could not be read: say it to the user, who decides |
| The hotfix is published | `shipped N --commit <its merge commit>` closes the issue |
| A question | `answer N --text-file F --source .workflow/PRD.md:41 [--user-said "…"]` (or `--source "#12" --quote "…"`), or `answer N --ask "…"` |
| A request | `other N --label enhancement`, a label the repository already has |
| A judged bug that turns out to be no defect | `other N --label invalid --second-agrees --judged --text-file F`; S1, S2, security and a bug the user decided on also want `--user-said "…"` |
| Security | `file --security …`, and `hold N` when it is already on a public issue: `references/security.md` |
| The person's answer | `confirm N --user-said "…" [--severity S2] [--priority P1]`, or `confirm N --on-github` |
| The agents' lane | `ready [--json]` |
| Where are the rules written? | `sources` |
| Is the code public? | `visibility`, asked now: exit 3 is public or no answer |
| Summary | `report --hours 24` |

Exit 2 is a rule that refused, and it names the way through. Exit 1 is GitHub or the network: run it again, every
command can be repeated.

Search before calling something new, open and closed:

```bash
gh api -X GET search/issues -f q='repo:O/N is:issue "the error text"' --jq '.items[] | [.number, .state, .title] | @tsv'
```

## What the queue takes

Open issues with no severity that carry the bug label or the Bug type, plus the ones nobody has classified at all (no
label, no type, no milestone), and the ones labelled `question`. An issue with other labels, a scrum task for example, is not read.

## Labels

All of them, with what each means: `references/labels.md`. State lives in the labels, and in a comment that starts with a hidden marker; a marker written by someone without write access is
ignored.

## No answer

`tidy` closes a `needs info` that had no answer for 20 days (the
[Kubernetes](https://www.kubernetes.dev/docs/guide/issue-triage/) rule), and the report names it. One that someone
reopens goes back to the queue and `tidy` leaves it alone. With `--outside` it stays open and is among what waits for the user.

## Security

`references/security.md`.
