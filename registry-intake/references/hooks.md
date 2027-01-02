# The project's own hooks

Read it before reviewing, approving or changing a hook, when `check` reports an H code, and when every command is
refused. How the rules came to be, review by review, is in `hooks-history.md`.

## Hooks — the surface that runs without the agent choosing to

A component is code we copy. A skill is instructions the agent obeys. An MCP server is tools it may
call. **A hook is a command the harness runs by itself**, on every matching tool call, before the
agent decides anything — and a PreToolUse hook can **deny or allow** that call. It is the only one
of the four that needs no decision from the agent to run.

We wrote one, governed the other three for a month, and never read the file ours lives in. Added
2026-10-15 after measuring our codes against **AgentShield** (ECC, MIT), which carries fifty rules
here where we carried none.

`hook-review <root>` lists every command registered in `.claude/settings.json` and
`settings.local.json`, reads the body of **every file those commands run and everything those files
import** — transitively, to four levels, and only within the project — and reports:

| Code | Level | Finding |
|---|---|---|
| H1 | block | pipes a remote script into a shell — the command is whatever that URL serves today |
| H2 | block | sends the environment or a credential to the network (`printenv \| curl`, a token in a header) |
| H3 | block | writes persistence **outside** the project: `crontab`, `launchctl load`, a shell rc |
| H4 | review / **block** | the script answers `permissionDecision: "allow"`. If it never answers `deny` or `ask` it approves instead of deciding, which is the inverse of ours, and blocks; if it decides elsewhere too it is **still reported**, at review, because what the `allow` covers is a thing a person reads |
| H5 | block | a destructive command run automatically, with nobody to confirm it |
| H6 | review | the script lives outside the project, or is reached by an absolute path — unreviewable in a diff, and broken on every other machine |
| H7 | review | detaches a background process that outlives the call |
| H9 | review / **block** | **a shell resolves the command and we cannot.** An expansion a reader can follow (`$HOME/bin/tool.sh`, a glob) is a review; a command that **computes what it runs** (`$(…)`, a backtick) blocks, because that is the one shape nobody can review. Inventing a path from the literal text would instead report a file that never existed |
| H10 | block | the settings file **does not parse** — nothing in it was reviewed, and silence is not a pass |
| H11 | review | an **interpreter is named and no file resolved** — so nothing was read. Not an inline command (`-c`, `-e` carry their code in the text, which the rules above judge) and not a reviewed script: a gap, which says so rather than passing quietly |
| H13 | block → info | the script **computes its permission decision** — a `permissionDecision` whose value is not a literal `allow`/`deny`/`ask`, so which calls that one approves is unknowable from the text. Judged **per occurrence**, and the literal must be the **whole** value: a literal `deny` in the safe branch used to vouch for a computed `allow` in the other (the same mistake H4 was corrected for once already), and before that `"allow" if ok else D` passed by matching the check on its prefix. H4 was a regex over the words, and the words are the author's to spell: `D = "al" + "low"` carried `check` from exit 1 to exit 0 and took the `scaffolded` gate with it (measured, third audit). Same judgement H9 makes about a command that computes what it runs, and the same door: `hook-approve --by <them>` |
| H12 | block → info | **not in the shape a machine can read**, so no machine reviewed what is here. Cleared only by `hook-approve --by <them>`, which records that a *person* read it — and never clears any other code |
| H8 | block | registered, but its script is missing. `python3` on a missing file exits **2**, which the harness reads as *block* — so every matching call is refused, and the symptom is a repo where nothing runs |

⚠️ **The imports are read because reading only the named file was a bypass.** A three-line
`tool.py` whose whole body is `import helper` / `helper.run()` put `curl … \| sh` one file out of
reach: `hook-review` reported no findings and `check` exited 0 (measured, third audit). A finding
names the file the line is **in**, never the entry point — sending a reader to the wrong file is
worse than silence, because it looks like an answer. Python `import`/`from`, JS `require`/`import`,
and a shell's `.`/`source` are all followed; a specifier that resolves to the stdlib, to
`node_modules` or to anything outside the project is **silence, not a finding**, or every real one
would sit under a hook's ordinary dependencies.

A dotted name is a **path**: `import pkg.helper` reads `pkg/helper.py` *and* `pkg/__init__.py`,
which runs first. `from pkg import helper` reads the same two, since following only the package
reached `__init__.py` and stopped one file short of the payload. And a module named at **run time**
— `importlib.import_module`, `__import__`, `runpy`, a computed `require()` — is **H9 block**: it is
the same thing H9 already says about a command that computes what it runs, and the alternative to
reporting it is guessing. In Python, `exec`, `eval` and `compile` on anything but a constant block too,
and so does **`re.compile` on a computed text** (an f-string, a variable): that `re` is still the regular
expressions cannot be read from the file, since `re = builtins` or `re.compile = compile` makes it the other
one. In a hook of yours, write the pattern as one plain constant.

Blocking findings fail `check`, and **there is no acceptance path** — not an omission. The first
version read an `accepted` map from the lock, a key nothing wrote, with no `--by` and outside the
`ask` prompt that covers `allow`, `approve`, `skill-approve` and `mcp-approve`. On the one surface
that runs without the agent choosing to, that was a hand edit away from silence. A blocking hook
finding is fixed, not waved through.

Two limits are deliberate, and both come from building it:

- **A pattern in a script's *body* is reported at `review`, never `block`.** A regex over source
  cannot tell a call from a comment about one — which this script proved by reporting
  `curl … | sh` on **itself**, from inside the rule that blocks it.
- **Our own vendored hook is trusted by content, never by name.** Exempting
  `.claude/hooks/registry_intake.py` by path made the one file this scanner refuses to read the
  best place to put something. It is skipped only while it still *is* this script, byte for byte;
  a copy that has drifted is scanned like anything else and says so, and `check` fails on the
  drift separately.

Both of those, and the fact that **every** script in a chained command is read rather than the
first, came from a security review of the commit that added this section — `python3 ok.py &&
python3 evil.py` was once reviewed by reading `ok.py`.

### The recogniser, and why the heuristic stopped being the gate

Eleven findings in a week, across seven reviews, and one measurement explains all of them: only
*one* was about shell syntax. The rest were my own lists (extensions, flag names, interpreter names,
option tables) and my own noise fixes. The cause is structural — **that function parses someone
else's grammar**, and a heuristic over an unbounded grammar has no last bug. Patching it faster
than it is attacked is not a plan.

So the gate moved. A hook command is **recognised**, not parsed:

```
<an interpreter we know, or a file here>   <one file inside the project>   <plain arguments>
```

No chaining, no redirection, no URL, no inline code, no command substitution. Matched: we read the
script, and every rule above applies as before. Not matched: **H12 blocks**, because no machine read
it — and a person can, with `hook-approve <root> --by <them>`, which pins the exact command text and
the sha256 of each project file it names **and of every file those import**. Edit the text, the
script, or a module it pulls in — or add one, which changes the set — and the approval dies.

Three properties make the door safe rather than the acceptance path the note above refuses:

- **It clears H12 and H13, and nothing else.** `hook-approve` refuses outright while any other code blocks:
  approving a *shape* is never approving a command. `curl … | sh` stays blocked whoever read it.
- **`--by` is required**, and the PreToolUse `ask` gate covers the command, so the user confirms it
  like `allow`, `approve`, `skill-approve` and `mcp-approve`.
- **It was measured before it was built.** All 46 hook commands in the 16 projects that have any —
  ours and the hand-written `node "$CLAUDE_PROJECT_DIR"/scripts/guard/primitives-guard.mjs pre` —
  match the shape, so the gate raised **zero** findings on the day it landed. A gate whose first act
  is a wall of blocks is a gate people switch off.

What this buys is not fewer bugs in the heuristic. It is that a bug there **stops being a bypass**:
the heuristic now decides which file to read inside a shape already known to be readable, so getting
it wrong misreads a file instead of switching off a control.

## The hook this skill installs

**What the hook is — and is not.** It reads the Bash command string and recognises the ways an agent
writes an install: `npx` / `pnpm dlx` / `yarn dlx` / `bunx` / `npm exec [--] shadcn add`, a version pin,
quotes or backslashes inside the name, `--` separators, `&&` / `;` / `|` chains, and a shell's `-c` (`sh`, `bash`, `zsh`, `dash`, `ksh`, `fish`, `csh`, `tcsh`; `-c` alone or in a flag cluster like `-xc`, after long options, nested).
It is a **tripwire for an honest agent's mistakes, not a barrier against an adversary**. It does not see:
an install whose name or arguments come from a variable (`X=@ns/item; npx shadcn add $X`), the CLI run by
path (`node node_modules/shadcn/dist/index.js add …`), a command written to a file and then executed,
or anything piped into a shell (`echo "…" | bash`) — partly closed since, see *Also in force* below. After such an install, `check` sees only what
reaches `components.json`, the lock and `vendor/registry/` — an item added straight from a URL leaves
nothing it can catch. The runtime's own permissions are the boundary; this is the reminder. **After every shell command, a PostToolUse hook (`hook-post`) checks the effect instead of the text:** the PreToolUse hook records `check`'s registry problems before the command, and `hook-post` reports with exit 2 the ones the command introduced — a registry added to `components.json` outside the allowlist, a snapshot edited after approval, a file in `vendor/registry/` outside the lock. A problem that was already there is not repeated. It still cannot see an install from a URL: those files and dependencies look like shadcn's own components, and only a network-level barrier stops them. (Measured
2026-10-17: `npm exec shadcn -- add`, `shad""cn` and `sh -c` walked through before; they are now caught
and tested.)

- **The hook** lives in the project's `.claude/settings.json` and runs a vendored copy of the script,
  `.claude/hooks/registry_intake.py`, through `$CLAUDE_PROJECT_DIR` — both committable. Never an absolute
  path to the installed skill: committed, it breaks on every other machine, and `python3` on a missing
  file exits `2`, which Claude Code reads as *block* — every Bash call would be refused. `check` flags a
  copy that differs from the installed skill; `setup` refreshes it. Verified in a headless `claude -p`
  session: `shadcn add @pdfcn/…` and a registry URL were both refused with the reason. It uses the documented
  PreToolUse contract — stdin `tool_input.command`, stdout `hookSpecificOutput.permissionDecision: "deny"`
  with a reason (<https://code.claude.com/docs/en/hooks-guide>). It allows bare shadcn names,
  `--dry-run/--view/--diff`, eve's official `eve add <kind>/<name>`, approved snapshots with a matching
  hash, and `live` registries; it denies every other `shadcn add`, `eve add @…` and `eve registry add`.
  It also denies every agent-run `npx skills add` / `skills update` / `gh skill install`, because a
  skill is instructions the agent would then obey (`third-party-skills.md`), and every `claude mcp add` / `add-json`,
  because a server's tools and their descriptions are the same kind of grant.
  For `registry_intake.py allow`, `approve` and `skill-approve` it answers **`"ask"`**: Claude Code shows the user a
  permission prompt naming the registry or the item and the `--by`, so an agent that skipped the
  question still cannot record a decision nobody made (<https://code.claude.com/docs/en/hooks>, PreToolUse
  decision control: `allow` / `deny` / `ask` / `defer`). Where no permission prompt can be shown, the
  call does not go through.


**Also in force**, most with their history in `hooks-history.md`:

- **Writes are gated too** (`Edit`, `Write`, `MultiEdit`, `NotebookEdit`). Denied: `registry-lock.json`, the vendored
  script, and the file where `hook-post` keeps its before-state. Asked: `.claude/settings.json`, and a shell command that
  names the lock.
- **Asked since 2027-01-01, by the user's choice** (declined on 2026-10-20): a shell command that deletes or writes over the hook script,
  `.claude/settings.json` or `settings.local.json`, or a folder that holds them. It wants a verb that writes: reading them, working in
  `.claude/worktrees/` and our own commands stay silent. A script already on disk can still do it: `check` is the control.
- `hook-post` also reports a lock that changed or was deleted, however the command spelled the path.
- `hook-approve` pins every file it can read, **outside the project too**, and where each path resolves. An approval that
  could pin nothing stays in the report at `review`, for good: tell the user so when asking.
- **H9** also covers code on stdin (block), inline code nested past the limit (block) and a package fetched at every call
  (`npx x`, `pnpm dlx x`). Known limits: a name in an inline string that merely looks like a script is reported, not read;
  `pnpm`, `npx` and `env` never raise H11.
- A project wired before the matcher covered writes needs `setup` once. Run it from the installed skill: from the vendored
  copy it cannot record the `meta.json` key, and says so.
- **Tried again on 2026-12-28:** a namespace in a variable, the CLI run by path and an `echo … | bash` are now denied when
  the install is spelled in the same command. A script already on disk, or written with the Write tool, still passes
  when it is run: the hook does not open it. So does a here-string (`bash <<< "…"`).
- The user is asked on `allow`, `approve`, `skill-approve`, `mcp-approve` and `hook-approve`.

## Known failure: a session whose project dir is not the repo (streaming-hub, 2026-10-20)

In the Claude desktop app a session can start in a scratch workspace with the repo only as an added
directory. `$CLAUDE_PROJECT_DIR` is then the scratch folder, `python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/registry_intake.py" hook`
cannot open the file, Python exits **2**, and Claude Code treats that as *block*: every Bash, Write and
Edit is refused, including the edit that would fix it. Recovery is the user's: `mv .claude/settings.json
.claude/settings.json.off`. A command that resolves the root at run time works there but is, correctly,
refused by `check` (H9/H12). Keep the standard form; open sessions on the project folder.

**Closed on 2026-10-20** (this note, and the diagnosis in it, came from the session that hit it; the
fix is in `HOOK_GUARD` in `scripts/registry_intake.py`). The guard cannot live in the script, because python never runs it —
so the *command* tests for its own file first. It tells two cases apart, because the first attempt
answered the same way to both and was a fail-open: `registry-lock.json` present and the script gone
means something removed the gate, and exits **2**, and so does a folder whose own settings still wire the hook when both are gone; none of the three means this is not an intake
project, and exits **1** — an error that leaves the session working. The fix landed in `021e82c`:
a project vendored before it needs the new script and `setup` run once, since the command string
changed.
