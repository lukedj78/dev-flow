# The gate

`fix.py gate P` only reads. Every rule looks at the commit that would be merged; `merge` passes that commit to GitHub,
which refuses if someone pushed meanwhile. It exits 0 only for `merge` and `door`, 3 for the others, and lists what
comes after too: a missing review is named even while something is still to fix.

| Check | Fails to |
|---|---|
| `.github/bug-fix.json` on the **base** branch, with the user's yes | `user` |
| Base is not git-flow's `main` | `user` |
| Same repository, not a fork | `user` |
| Files that judge the pull request: `.github/`, `.claude/`, git hooks, `CODEOWNERS` | `user` |
| What the change does (below) | `user` |
| Without `--user-here`: at most 40 lines of logic, nothing about data, access or payments, no text from outside on the issue (`unattended.md` §With the user away) | `user` |
| No test file removed, shortened, skipped or marked `only` | `user` |
| Lines of logic, added plus removed, within `max_logic_lines` | `user` |
| With `--private sec:N`: the user said publish; the public text does not say that it is a security fix. Bug, proof and review are read on the private issue | `user`; `fix` |
| Exactly one `Closes #N` (or `Closes ABC-12`), a triaged bug not waiting for the user, read on its own tracker | `fix` or `user` |
| Proof on this commit, when there is code or a test. A file that is only moved, or that is not text, is code too | `fix` |
| Where the page was tried (`--screens`), when the change is in styles or in the classes of a page | `review` |
| A picture on the pull request, or why there is none (`triage.py no-picture P --why "…"`), when the bug is `kind: interface` or the change is in how a page looks. Not for security, nor when the second agent wrote `--screens "not visible: …"` | `fix` |
| Second agent's verdict on this commit | `review`; `rules` → `user`; `no` → `fix` |
| Door on trial (`"mode": "watch"`): its readers refused this commit, or could not tell, and no second agent has answered (`fix.py review … --door "why it does not hold"`). A door that has not spoken yet is not waited for | `review` |
| Every check finished and green; the `checks` you named must have run and passed. Where git-flow has `checks_here`, they are run here instead, last, and it takes minutes; one that GitHub did start and is red still counts | `fix` |
| No conflict, not a draft | `fix` |

*Logic* is everything except tests, styles, images, fonts, Markdown and translation files. Markdown that the app reads as instructions
(an agent's prompt) looks like words to the gate: name it in `delicate`. A **delicate** name (auth, payment,
migration, schema, webhook, dependencies…, plus the project's own `delicate` globs) does not stop the merge by itself:
the second agent is told, and must say whether a rule changes.

## Where the door is on

`.github/door.json` with `"mode": "on"`, and a pull request to git-flow's integration branch: the door (`git-flow/references/door.md`) is the only one that merges
there, for functions and bugs alike. `gate` then answers `door` instead of `merge`, and `fix.py merge` only takes the pull request out of draft.

- **It stays a draft until it is proved, read and green**: the door takes whatever is not a draft as soon as its checks pass, and does not know that a second agent was
  expected. Open to it with something missing, `gate` says to make it a draft again. A plan of GitHub without drafts cannot use the two together.
- **Still asked here**: the second agent's `rules`, a bug that waits for the user's answer, a fork, text from outside on the issue with the user away, tests removed, shortened or
  skipped, more logic than `max_logic_lines`, `"merges": "user"` in git-flow's `config.json`. The user's yes to a rule, the tests, the size or `merges` is recorded with
  `fix.py merge P --user-here --user-said "<their words>"`, for that commit and for what was asked then: a question that comes up later is asked. A test that is removed or
  shortened, and a fork, the door may ask about too.
- **Asked by the door, not here**: what deletes data or changes the database, what is installed or run, agents' instructions, the files that judge, secrets written in the code, lines nobody can
  read; and, unless `door.json` says `"high": "alone"`, whatever weighs `high`: a new address, a command, a secret that is read. With `"alone"` its deep readers' yes is enough for these.
- **Asked by nobody any more: this is what turning the door on changes.** What weighs `medium` goes in on its readers' yes: a fix near data, access or payments, and with the user away
  more than 40 lines. So do the project's papers (`PRD.md`, `DESIGN.md`, the pages of `verify-<app>`) unless a reader finds a new rule in them, a test that reaches outside or reads a
  secret, and a picture. Tell the user this before they turn it on.
- `user` because **the door asks**: its question is in its comment, and the user answers there. Do not push meanwhile: a new commit starts it again.
- A release, a hotfix and a security fix do not pass there: everything above holds for them as it is. In `watch` only the row about it above.

## What a change does

The gate reads the added lines, not the issue: it does not matter how reasonable the request sounded. To the user goes a change that

- deletes or empties data, copies it out of the database, or changes the database itself (a migration);
- sends something out or calls a new address, a picture's included (a browser test that compares the page's address, `toHaveURL(/…/)`, does not);
- runs commands or code made from text, reads a secret, or writes one in a log;
- touches what is installed, built or run (dependencies, `Dockerfile`, scripts), or the instructions agents follow (`AGENTS.md`, `.workflow/`, prompts);
- holds lines nobody can read: a binary, a line of thousands of characters, invisible characters.

It knows the usual ways, not all: a filter taken away or a check loosened looks like any other line. Those are for the second agent.

## The file

```json
{ "auto_merge": true, "user_said": "sì, con la CI verde", "checks": ["test"],
  "max_logic_lines": 120, "delicate": ["*tariff*"], "method": "squash",
  "at_once": 3 }
```

`user_said` is in the repository: on public code everyone reads it. Agree on a sentence that can be public.
`checks` are the CI jobs by the name GitHub shows. Name the ones that run the tests: without them a repository whose
only check is a bot would look green. The user changes the file through a pull request they merge; `auto_merge: false`
turns the merges off at once. With git-flow the merge is always a merge commit.
`at_once` is how many fixes go on together (`setup --at-once`): each one spends the plan and its own CI. Missing, it is 3.

120 is a starting point, not a measurement. After twenty merged fixes look at which ones the user sent back or
reverted, and move it.

## What it cannot see

- **Whether the second agent was independent**, and whether the author wrote its verdict. Marks count only from people
  with write access, and an agent has it. Two identities, one per role, make it true.
- **Whether the test failed for the right reason.** `prove` wants the words given with `--shows`, refuses them when the test passes too, when the
  test never ran, or when they are only its title or its source, and puts the lines around them on the pull request. Whether those words are the bug is the second agent's to say. Those lines are
  public where the code is: no secret in a test's output.
- **Whether the breaks were good ones.** Two that break the same thing count as two. They are on the pull request with the proof: the second agent
  reads them and tries one of its own.
- **Whether CI is honest.** A job that always passes is green.
- **GitHub's own rules stay above it.** If the branch needs an approval, an agent cannot approve its own pull request:
  the merge is refused, and the pull request waits for the user. To let fixes through, a second identity approves, or
  the user lowers the approvals on `develop` (`git-flow/references/enforcement.md` says what that costs).
