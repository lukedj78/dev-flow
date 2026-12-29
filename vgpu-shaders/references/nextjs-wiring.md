> Sources: the docs inside the package, `vgpu docs cat /guides/{nextjs,getting-started,browser-testing,agent-browser-webgpu,external-ticker}.docs.md`.
> Checked **2026-12-29** against **`vgpu@0.7.1`** (npm `latest`, MIT); the config and the component below
> type-check on it. `[VERIFY]` with the same command on the installed version, which is always the authority.

# vgpu in a Next.js 16 app — the wiring

## Install

```bash
pnpm add vgpu
pnpm add -D @vgpu/wgsl      # the same version vgpu depends on: `pnpm why @vgpu/wgsl`
```

The second line is needed because `next.config.ts` imports from `@vgpu/wgsl`, and pnpm does not expose the
copy `vgpu` brings along. Keep the two versions equal: a mismatch throws `VGPU-SHADER-SOURCE-VERSION`.
`@vgpu/wgsl-std` (pure-WGSL standard modules: noise, hash, color, fullscreen) needs no install:
`import { voronoi3d } from "@vgpu/wgsl-std/noise";` resolves on its own, under pnpm too.

`VGPU-WGSL-PKG-NOTFOUND` means a WGSL import is reachable neither from your `node_modules` nor from next to
`@vgpu/wgsl`: install it, or fix the specifier.

## Do you need the loader?

**Yes, in practice.** Since `vgpu@0.6.0`, `effect`, `draw` and `compute` accept only a **prepared** shader:
a raw WGSL string throws `VGPU-SHADER-SOURCE-UNPREPARED`. The loader prepares every `.wgsl` import at build
time, so the browser never downloads the parser. For WGSL built at runtime, and for tests, there is
`prepareShader(wgsl)` from `@vgpu/wgsl/prepare`: call it once per source, outside the frame loop.

## Turbopack (the Next 16 default)

```ts
// next.config.ts
import { wgslTurbopackRule } from "@vgpu/wgsl/next";

const nextConfig = {
  turbopack: { rules: { "*.wgsl": wgslTurbopackRule() } },   // { minify: true } to shrink the shader
};
export default nextConfig;
```

- **Use the helper, not a hand-written rule** (`loaders: ["@vgpu/wgsl/loader-webpack"]`, which this page
  used to show). The helper puts a fingerprint of the compiler in the rule, so an upgrade rebuilds every
  shader. With the old rule, a restored `.next/cache` keeps serving the previous format: if you must keep
  it, delete `.next/cache` once after upgrading.
- Restart `next dev` after upgrading `@vgpu/wgsl`.
- The top-level `turbopack` key needs **Next 15.5+**. We scaffold Next 16, so this holds.

## webpack (`next dev` / `next build` without `--turbopack`)

Push `{ test: /\.wgsl$/, loader: "@vgpu/wgsl/loader-webpack" }` from the `webpack` hook: the Turbopack
helper does nothing in webpack mode.

## TypeScript

`.wgsl` imports need an ambient declaration or `tsc` will not know the module shape. One line in a `.d.ts`
file: `/// <reference types="@vgpu/wgsl/wgsl-types" />`.

## Check the shader, because the build does not

`next build` parses every `.wgsl` file but never tries it on a device, so invalid WGSL can still ship.
Run `npx vgpu check <file.wgsl> --require-validation` in CI; on a runner without a GPU, install the software
renderer first (`npx vgpu install-software-renderer`).

## The client component

**WebGPU is browser-only.** The canvas lives in a `"use client"` component and `init()` runs in an
effect after mount. There is no server path — so the server-rendered markup *is* your no-WebGPU
fallback, and it should be designed, not empty.

```tsx
"use client";
import { effect, frame, init, surface } from "vgpu";
import shaderSource from "./hero.wgsl";      // the prepared shader, not a string

// Keep the vgpu work in a plain function — easier to test than a hook.
export async function render(canvas: HTMLCanvasElement) {
  const gpu = await init();
  const output = surface(gpu, canvas, { dpr: 1 });
  const shader = effect(gpu, shaderSource);
  shader.set({ uniforms: { resolution: output.size } });
  frame(gpu, (f) => f.pass(output, shader));
  return () => gpu.dispose();          // ⚠️ always return the teardown
}
```

Two contract points from this repo, not from vgpu:

- **`gpu.dispose()` on unmount is not optional.** A GPU device leaked across a client-side navigation
  is a device the next page also pays for.
- **The reduced-motion path is yours to write** — see `SKILL.md`. `advance(0)` freezes the clock while
  frames still render, which keeps the composition and drops the motion.

## Error table (the ones that come from the wiring, not the shader)

| Error | Meaning | Fix |
|---|---|---|
| `VGPU-WGSL-PKG-NOTFOUND` | a WGSL package import is in neither `node_modules` | install it, or fix the specifier |
| `VGPU-WGSL-RUNTIME-IMPORT` | the bundler ran the loader synchronously while the `.wgsl` has top-level imports | let the loader use async mode (webpack/Turbopack/Vite all do by default) |
| `VGPU-RESOLVE-MODULE-BINDING` | an imported `.wgsl` module declares `@group`/`@binding` | keep resources in the **entry** shader; modules export only structs and functions |
| `VGPU-SHADER-SOURCE-UNPREPARED` | a raw string, or a shader cached by an older loader | import the `.wgsl` file, or `prepareShader()`; after an upgrade use `wgslTurbopackRule()` or clear `.next/cache` once |
| `VGPU-ASYNC-FRAME-CALLBACK` | the callback of `frame` / `frameLoop` is async | await before the loop; the callback must be synchronous |
| `VGPU-R1-BINDING-NEVER-SET` | a binding declared in WGSL was never `set()` | set every declared binding |

The shader-side diagnostics are a much longer list and vgpu publishes them as a self-correction map:
`vgpu docs cat shader-fix-its`.

## Testing

```ts
// One deterministic frame — never assert inside requestAnimationFrame.
const gpu = await init();
const out = surface(gpu, canvas, { dpr: 1, autoResize: false });
frame(gpu, (f) => f.pass({ target: out, clear: [0, 0, 0, 1] }, (p) => p.draw(fx)));
const pixels = await out.read();
```

- Fixed `dpr` / `autoResize: false` / explicit `size` — a snapshot at a floating DPR is not a snapshot.
- `vgpu/mock` for the wiring only: it does not run the shader and reads back zeros. `vgpu/node` for anything
  that asserts a value or a pixel.
- `@vgpu/render/perf` exports **`pixelDiff`**, which is the comparison a snapshot test wants.

### CI on Linux — the trap

```bash
npm i -g agent-browser@latest
apt-get install -y libvulkan1 mesa-vulkan-drivers xvfb xauth
agent-browser doctor --webgpu --headed
```

⚠️ **`--webgpu` is mandatory** (plain headless Chrome does not expose WebGPU and *"can silently produce
a black canvas"*), and on Linux **`--headed` is mandatory too**: headless captures the canvas as black,
an upstream limitation. If `DISPLAY` is absent, Xvfb covers it.

SwiftShader needs no GPU and no `/dev/dri`, but it is slow — the guide says to wait **~6 seconds and
two `requestAnimationFrame` calls** before capturing heavy previews. A screenshot taken too early is a
passing test of a black frame, which is exactly the failure this whole setup exists to catch.
