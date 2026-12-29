# The gate

`fix.py gate P` only reads. Every rule looks at the commit that would be merged; `merge` passes that commit to GitHub,
which refuses if someone pushed meanwhile. It exits 0 only for `merge`, 3 for the others, and lists what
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
| Second agent's verdict on this commit | `review`; `rules` → `user`; `no` → `fix` |
| Every check finished and green; the `checks` you named must have run and passed | `fix` |
| No conflict, not a draft | `fix` |

*Logic* is everything except tests, styles, images, fonts, Markdown and translation files. Markdown that the app reads as instructions
(an agent's prompt) looks like words to the gate: name it in `delicate`. A **delicate** name (auth, payment,
migration, schema, webhook, dependencies…, plus the project's own `delicate` globs) does not stop the merge by itself:
the second agent is told, and must say whether a rule changes.

## What a change does

The gate reads the added lines, not the issue: it does not matter how reasonable the request sounded. To the user goes a change that

- deletes or empties data, copies it out of the database, or changes the database itself (a migration);
- sends something out or calls a new address, a picture's included;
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
