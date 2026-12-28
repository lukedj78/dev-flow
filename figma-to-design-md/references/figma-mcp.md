# Path A — Figma MCP server

Use this when an MCP server exposes Figma tools to the session. Figma has two official servers: the **remote** one, which it recommends and which needs no desktop app, and the **desktop** one, which needs Figma Desktop open. There are also third-party servers like `figma-developer-mcp`.

> Checked 2026-12-28 on [Figma's tool list](https://developers.figma.com/docs/figma-mcp-server/tools-and-prompts) and [limits](https://developers.figma.com/docs/figma-mcp-server/rate-limits-access/). Read on the documentation, not tried on a file.

## Detect

Look for any tool whose name contains `figma`. Common shapes:

- `mcp__figma__*` — generic Figma MCP servers
- `mcp__figma_dev_mode__*` — Figma's desktop server
- `mcp__figma_developer_mcp__*` — popular community server

If you see one, use it. If multiple, prefer an official one.

## What you typically get

On the official servers, remote and desktop alike:

| Tool | Use it for |
|---|---|
| `get_metadata` | the outline of a node: start here, it is light |
| `get_variable_defs` | the variables and styles a selection uses: the tokens |
| `get_design_context` | one component or frame in detail |
| `get_screenshot` | what a frame looks like |

⚠️ `get_variable_defs` answers for **a selection, not the whole file**: ask it on the frames that show the
system (type specimen, colours, components), and say in the DESIGN.md which frames were read.

⚠️ **Calls are counted**: up to 20 a *month* on a View or Collab seat, 200 a day or more on a paid Dev or
Full seat. Choose the nodes first.

This skill only reads: never call a tool that writes to the user's file.

Third-party servers usually have some subset of:

- A tool that **fetches a node by URL or ID** and returns its tree (frames, components, styles applied).
- A tool that **lists styles / variables** for a file.
- A tool that **exports an image** of a node (PNG/SVG).
- A tool that **returns code** (CSS / Tailwind / React) for a selection.

Read the tool descriptions in your environment — don't assume names.

## How to use them

1. **Resolve the URL to a file key.** A Figma URL has shape:
   ```
   https://www.figma.com/design/<FILE_KEY>/<file-name>?node-id=<NODE_ID>&...
   ```
   Extract `<FILE_KEY>` (and `<NODE_ID>` if present) from the URL.

2. **Get the file's variables and styles first.** These give you tokens directly:
   - Color variables → `colors` tokens
   - Number variables (radius, spacing) → `rounded` and `spacing` tokens
   - Text styles → `typography` tokens
   - Effect styles (shadows) → input for the **Elevation & Depth** prose

3. **Walk the components.** Look for top-level component sets named like `Button`, `Chip`, `Input`, `Card`. For each, read its variant properties (default, hover, active, disabled) and capture `fill`, `stroke`, `cornerRadius`, `padding` — map these to `components.<name>` tokens with references to the color tokens (`{colors.primary}`).

4. **Sample 2–4 hero frames** to inform the prose sections (Overview, Layout, Shapes). Use the image-export tool if you need to "see" them; otherwise the frame structure (children, auto-layout settings, padding) is often enough to write meaningful prose about the layout system.

## Mapping notes

- **Figma Variables vs. Styles**: modern files use Variables (typed, scoped, support modes for light/dark). Older files use Styles (untyped, name-based). Both are fine — Variables map more cleanly to design.md tokens because they already have names like `color/primary/60` that you can flatten to `primary-60`.
- **Modes (light/dark)**: design.md alpha doesn't formally specify multi-mode token sets. If the Figma file has light + dark variables, generate the DESIGN.md for one mode (the default) and note the other mode's existence in the **Overview** prose. Don't invent a multi-mode YAML structure that isn't in the spec.
- **Auto-layout padding** in Figma → the component's `padding` token. design.md accepts only a single dimension per key (no CSS shorthand). If Figma's auto-layout has different vertical and horizontal paddings, pick the dominant axis and note the asymmetry in the **Components** prose. Never emit `padding: "12px 24px"` — that fails the spec.
- **Effects** (`drop-shadow`, `inner-shadow`, `background-blur`) → describe in **Elevation & Depth** prose. The current spec doesn't have a dedicated `shadows` token group, so don't create one — describe in prose.

## If the MCP tool fails

If a Figma MCP tool errors with "file not found" or "no permission", the signed-in account probably can't see the file; on the desktop server, Figma Desktop may not be running or may have another file open. A limit error means the seat has no calls left. Tell the user, then **fall back to Path B (REST API)** — see `figma-api.md`.
