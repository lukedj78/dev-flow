# Third-party MCP servers

Read it before an MCP server is registered or approved.

## Third-party MCP servers — the surface nothing was watching

A component is code we copy and own. A skill is instructions the agent obeys. An **MCP server is a
running process whose tools the agent may call** — registered by one object in a JSON file that any
package's `init` can write. `npx e2e init` writes `.mcp.json` *and* `.cursor/mcp.json`, and until
2026-10-10 nothing here looked at either. That is a wider grant than a component: a server's tool
**descriptions** are instructions the agent reads, and they exist only once it runs, so this review
sees the registration and not the tools.

**Every server needs a human, findings or not** — the same rule as the high tier for components, for
the same reason: what the review cannot see is the part that matters. `mcp-review` never exits `0`.

| Code | Level | Finding |
|---|---|---|
| M1 | block | arbitrary execution hidden in a config entry: the command is a shell — matched on the **basename**, so `/opt/homebrew/bin/bash` counts — or an interpreter handed inline code (`node -e`, `python3 -c`, `ruby -e`), or it chains commands (`\|`, `;`, `&&`) |
| M2 | review | remote server (`url`, or `type: http`/`sse`) — every tool call and its arguments leave the machine to that host, which the finding names |
| M3 | review | fetches its package at call time without an **immutable** spec (`npx e2e mcp`, `srv@latest`, `srv@^0.19.0`) — the tools change with no diff. Only an exact version or a digest is a pin; a tag is not. K7's problem (`third-party-skills.md`) in another shape |
| M4 | review | declares environment variables it will read |
| M6 | review / **block** | the registration **pre-approves tool calls** (`alwaysAllow`, `autoApprove`…), so the agent may run them without asking. Block on `*` or `all`, which also covers the tools the server has not shipped yet |
| M5 | block | ships a **value** for a secret-looking variable. `${API_TOKEN}` is a reference to the environment and is not a finding; `sk-live-…` is the secret itself |

What gets pinned is the **registration** — a sha256 over the entry with sorted keys, so reformatting
is not a change but a new argument, a new host or a new env var is. `check` reports a registered
server nobody reviewed, and an approved one whose entry moved.

**A registration is identified by (file, name), never by name alone.** `e2e init` writes both files
and nothing makes them agree, so a name keyed on its own would let an approval of the `.mcp.json`
entry cover whatever `.cursor/mcp.json` actually runs. `mcp-review <name>` reports every file the
name appears in, and `mcp-approve` refuses an ambiguous name until `--file` says which one — an
approval pins one registration, not a name.

**The agent never registers one.** The hook denies `claude mcp add` and `claude mcp add-json` with
the reason; `mcp-review` is read-only and runs without asking; the **user** registers it; then
`mcp-approve` — which the hook answers **`ask`** — records who reviewed what actually landed.

```bash
python3 $S mcp-review    <root> [name] [--json]            # read-only; exit 3 human · 1 blocked — never 0
python3 $S mcp-approve   <root> <name> --by <name> [--file <path>] [--accept CODE="why"] [--note ...]
```
