# Babylon's editors through MCP: authoring a graph, shipping it as JSON

Read on **2026-12-18** from `doc.babylonjs.com/toolsAndResources/mcpServers.md` and from the
installed package `@babylonjs/mcp-servers` **9.40.0** (published 2026-12-14 by Microsoft's release
account, same maintainers as `@babylonjs/core`). Tool names below are read from the package's
`dist/nme-mcp-server.js`; the other six servers follow the same shape, `[VERIFY]` theirs the same way
before relying on a name.

## What it is

Seven **stdio** MCP servers, one per Babylon editor:

| Dispatcher | Editor | Direct binary |
|---|---|---|
| `nme` | Node Material Editor | `babylonjs-nme-mcp-server` |
| `nge` | Node Geometry Editor | `babylonjs-nge-mcp-server` |
| `nrge` | Node Render Graph Editor | `babylonjs-nrge-mcp-server` |
| `npe` | Node Particle Editor | `babylonjs-npe-mcp-server` |
| `gui` | GUI Editor | `babylonjs-gui-mcp-server` |
| `flow-graph` | Flow Graph Editor | `babylonjs-flow-graph-mcp-server` |
| `smart-filters` | Smart Filters Editor | `babylonjs-smart-filters-mcp-server` |

They "create, edit, validate, import, export, and live-sync editor graphs." No server searches the docs
or drives a running app; for docs use `llms.txt`.

## Client config

The command is the same for every client; only the wrapper differs. Pin the version to the project's
`@babylonjs/core`, so the graph the agent writes is one the runtime can parse:

```jsonc
// Claude Code: .mcp.json at the project root (Claude Desktop / Cursor use the same "mcpServers" shape)
{
  "mcpServers": {
    "babylon-nme": {
      "command": "npx",
      "args": ["-y", "@babylonjs/mcp-servers@9.40.0", "nme"]
    }
  }
}
```

```jsonc
// VS Code: .vscode/mcp.json
{
  "servers": {
    "babylon-nme": { "type": "stdio", "command": "npx", "args": ["-y", "@babylonjs/mcp-servers@9.40.0", "nme"] }
  }
}
```

Add only the editors the project uses. Each is a separate process.

## The tools an agent gets (`nme`, 9.40.0)

Graph: `create_material`, `add_block`, `add_blocks_batch`, `remove_block`, `connect_blocks`,
`connect_blocks_batch`, `disconnect_input`, `set_block_properties`, `clear_all`, `delete_material`.
Discovery: `list_block_types`, `get_block_type_info`, `describe_block`, `describe_material`,
`list_materials`. Checking: `validate_material`. In and out: `export_material_json`,
`import_material_json`, `import_from_snippet`, `save_snippet`, `get_snippet_url`. Live editor:
`start_session`, `get_session_url`, `close_session`, `stop_session_server`.

Use `list_block_types` and `get_block_type_info` before adding blocks: the server knows the block set of
its own version, which is the doc-grounded source for "which blocks exist".

## The human in the loop: the session flow

1. The agent calls `start_session` / `get_session_url`.
2. The developer opens the editor (`nme.babylonjs.com` for materials), pastes the session URL into the
   editor's **MCP session** panel and presses **Connect and push**.
3. They look, tweak by hand, then **Push to MCP server**, and tell the agent, which reads the updated graph.

The session is served from `127.0.0.1`/`localhost` and stops when the MCP process exits, when the
session server is stopped, or after a period of inactivity. Nothing is exposed beyond the machine.

## Shipping the result: committed JSON, not a snippet ID

`export_material_json` with `outputFile` writes the graph to disk and returns only the path ("avoids
large JSON payloads in the conversation context"). Commit that file next to the scene code:

```
lib/3d/graphs/fabric.nme.json
```

At runtime, parse it with the core API the package's own tool description names:

```ts
import "@babylonjs/core/Materials/colorCurves";                 // side effect the parser asks for
import "@babylonjs/core/Materials/Node/Blocks/allBlocks";       // registers every block class
import { NodeMaterial } from "@babylonjs/core/Materials/Node/nodeMaterial";   // not nodeMaterial.pure
import graph from "@/lib/3d/graphs/fabric.nme.json";

const fabric = NodeMaterial.Parse(graph, scene);
```

Measured on 9.40.0 with `NullEngine` (a default graph serialized, then parsed back: 8 blocks). Each of
the two side-effect imports was found by leaving it out:

- without `colorCurves`: `ColorCurves needs to be imported before as it contains a side-effect required
  by your code.` (Babylon names the module itself);
- without the block registrations: `TypeError: Cannot read properties of undefined (reading 'target')`
  inside `addOutputNode`. Nothing names the cause: the JSON refers to block classes by name, and a
  class nobody imported was never registered. `allBlocks` registers all of them; a smaller bundle
  imports only the block files the graph uses.

⚠️ **This is the side-effect trap in its purest form** (read in 9.40.0's typings). `NodeMaterial.Parse`,
`ParseFromFileAsync`, `ParseFromSnippetAsync` and `CreateDefault` are attached to the class by
`Materials/Node/nodeMaterial.js`; `nodeMaterial.pure.js` exports the class **without** them and offers
standalone functions instead (`NodeMaterialParse(source, scene, rootUrl?, shaderLanguage?)`,
`NodeMaterialParseFromFileAsync(name, url, scene, …)`). Import from the pure file and `NodeMaterial.Parse`
is `undefined` at runtime while the editor still autocompletes it.

Why not `save_snippet`: a snippet lives on Babylon's snippet server. Loading it at runtime
(`ParseFromSnippetAsync`) makes every page view depend on a third-party host you have no agreement
with, and the graph is no longer reviewed in a pull request. Snippets are for sharing a graph in the
forum or the Playground.

## Where this sits in dev-flow

- An **authoring tool on the developer's machine**, like a design tool. It never runs in production and
  is not a dependency of the app.
- **Not `module-add mcp`**: that publishes the product as an MCP server. This consumes Babylon's.
- Record the graphs in `meta.json#engine3d.graphs`, so the next session knows the JSON is generated
  from an editor and should be edited there, not by hand.
