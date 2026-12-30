# A security hole

**In a private repository, the normal case, there is nothing more to do**: the hole is a bug like the others, in the normal queue,
with the label `kind: security`. `file --security` checks that and puts it there. The rest of this page is for public code only.

**Which one it is, GitHub says, each time.** The scripts ask right before they write, never from a note, and no answer counts as
public. Before you write a rule or a detail about security yourself (in the PRD, on an issue, in a pull request), ask too:
`triage.py visibility --repo O/N`, exit 3 is public. Then it goes in the private repository, and the user is told in chat, with
no detail in public.

**A repository that was opened later**: holes filed while it was private are now readable. `report` opens with them, and `bug-fix`
refuses to start one. Tell the user at once, propose to close the repository again while you work, and move each one: `file
--security --key issue-N`, then, with their yes, delete the public issue (only an admin can); editing leaves the old text readable.

A public issue tells everyone before the fix exists. An issue nobody can see gets lost. So there the hole is a normal issue in
a private place, and only the user lets the fix out.

| The code is | The hole goes |
|---|---|
| in a private repository | in the normal queue |
| public, and users have the hole | in the owner's private repository, `security-reports`: one for all their projects |
| public, and no user has it (`--published v1.2.0:works`, tried) | in the normal queue. Not when real data or a password was exposed on the way: then it counts as published |

`triage.py file --security --title T --body-file B --key K --from "…"` picks the place. It checks every time that the private repository
is private, and refuses otherwise. With bugs on Jira or Linear and public code, the hole goes to `security-reports` too:
the pull request that fixes it is public.

## The private repository, once

`https://github.com/new?owner=<owner>&name=security-reports&visibility=private`: the user creates it, free, with that one
click, or the agent does if its environment may. Another name: `BUG_SECURITY_REPO=owner/name` in the environment. The agent's
environment needs access to it (Issues read and write). **When it is missing, `file --security` refuses with the link and
`report` opens with `NOT CHECKED`**: tell the user that a security report waits, without a detail in public, and keep the
details where only they read them until the place exists.

The label `kind: security` follows the same table: `file --security` and `apply` put it on an issue in the first and third row, and in the private
repository. On a public issue about a hole that users have, it refuses.

## From there on

Its number is `sec:12`, and every command takes it: `queue`, `apply`, `ready`, `report` read both places. Lists show number and
link, never the title, because a list may end up in public.

1. **Triage** as for any bug: reproduced, a second agent for S1 and S2. It goes to the user's lane only for the other
   reasons of `SKILL.md` (nobody wrote the right behaviour, data to repair, people to tell).
2. **The fix** is prepared, proved and read by a second agent in private (`bug-fix` §A security fix).
3. **The user's one step**: "publish the fix?", with what could happen, to whom, and which version it goes in.
4. A public pull request that does not say why, merged as soon as its checks are green, and the new version at once. Until
   then the change can be read by anyone: minutes, not days.

**Already on a public issue**: `hold N`, which adds only `triage: to confirm`, no comment and no severity, then `file --security
--key issue-N`. When the fix is published, `shipped N --commit …` closes the public one.

**A secret in an issue or a log**: tell the user to revoke it, never copy it. Editing the issue does not hide it.

**Nothing of this runs on GitHub Actions of a public repository**: its log is public. The scripts refuse there and the report
says so. A scheduled agent elsewhere can do it, with access to the private repository.

## Rules that must not be public

Still public code only: an internal threshold, how a price is made, a customer's name, a rule about security does not go in the PRD
of that repository. It goes in `security-reports`, file `rules/<repository>.md`. Triage reads it there, answers with `--source
private`, which quotes nothing, and never writes the rule on the issue. A new one is asked to the user directly, not with `--ask`,
which writes on the issue.

## Why not GitHub's private advisory

It exists for this, and on 2026-12-28 it did not fit: checks do not run in its
[private fork](https://docs.github.com/en/code-security/tutorials/fix-reported-vulnerabilities/collaborate-in-a-fork), and an
agent's environment could not open one. It stays the right tool to *announce* a hole after the fix, for a library
that others install: that is the user's choice.
