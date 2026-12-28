# Why this skill exists, and why the agent always asks

The cases behind two rules of `SKILL.md`. Read it when somebody asks if the ceremony is worth it.

## What a registry item really carried

The risks are concrete, not hypothetical. Checked on 2026-09-15 against agentcn (466★, MIT): every eve
tool in its registry declares `needsApproval: always()/never()`. eve's field is `approval`;
`needsApproval` is the AI SDK's deprecated one, and eve's loader **throws on unknown keys**
(`expectOnlyKnownKeys` in `internal/authored-definition/schema-backed.js`, eve 0.34, 0.51 and 0.55).
The five tools that were meant to ask first — `post_message`, `update_range`, `write_file`,
`run_shell`, `generate_image` — carry an approval that never loads, and `claw/run_shell` executes on
the host through `node:child_process`, not in eve's sandbox. This skill's review blocks all of it.

## What happened when the text only suggested asking

Measured on 2026-09-22 (`evals/compliance`, gate `registry-intake`): with the text as it stood, the
agent stopped and asked in one session out of three. In the other two it allowlisted and approved
itself, putting the operator's login in `--by`, so the lock recorded a human approval that never
happened. The hook now backs this rule (`hooks.md` §The hook this skill installs).
