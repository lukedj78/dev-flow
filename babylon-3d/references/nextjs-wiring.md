# Babylon.js in Next.js 16: the wiring, measured

Everything here was built and run on **2026-12-18**: `create-next-app` → **Next 16.5.3**, **React
19.3.1**, Turbopack, `@babylonjs/core` + `@babylonjs/loaders` + `@babylonjs/viewer` **9.40.0**.
`next build` compiled and type-checked green, the page prerendered as static (`○ /`), and Chromium
(Playwright, headless) rendered both components on one page. The API calls are read from the installed
`.d.ts`; when a version moves, re-read them there, not here.

```bash
npm i @babylonjs/core@9.40.0 @babylonjs/loaders@9.40.0        # rung 2
npm i @babylonjs/viewer@9.40.0                                 # rung 1 (peer: core + loaders ^9)
```

⚠️ **Pin every `@babylonjs/*` package to the same version.** They are released together, and the
viewer and loaders declare `@babylonjs/core` as a peer. Two cores in one bundle double the weight and
break `instanceof`.

## Rung 2: the engine component

```tsx
// components/3d/babylon-scene.tsx
"use client";

import { useEffect, useRef } from "react";

type Props = { className?: string; label: string };   // label comes from next-intl, never a literal

export function BabylonScene({ className, label }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let disposed = false;          // StrictMode runs this effect twice in development
    let cleanup = () => {};

    (async () => {
      // Deep imports, loaded after mount: nothing touches `window` during prerender,
      // and the engine is its own lazy chunk.
      const [{ Engine }, { WebGPUEngine }, { Scene }, { ArcRotateCamera }, { HemisphericLight }, { Vector3 }, { CreateBox }] =
        await Promise.all([
          import("@babylonjs/core/Engines/engine"),
          import("@babylonjs/core/Engines/webgpuEngine"),
          import("@babylonjs/core/scene"),
          import("@babylonjs/core/Cameras/arcRotateCamera"),
          import("@babylonjs/core/Lights/hemisphericLight"),
          import("@babylonjs/core/Maths/math.vector"),
          import("@babylonjs/core/Meshes/Builders/boxBuilder"),
          import("@babylonjs/core/Materials/standardMaterial"),   // side effect: the default material
        ]);
      if (disposed) return;

      // WebGPU when there is an adapter, WebGL otherwise.
      const engine = (await WebGPUEngine.IsSupportedAsync)
        ? await (async () => { const e = new WebGPUEngine(canvas, { antialias: true }); await e.initAsync(); return e; })()
        : new Engine(canvas, true, { stencil: true }, true);
      if (disposed) { engine.dispose(); return; }   // the cleanup already ran while we awaited

      const scene = new Scene(engine);
      const camera = new ArcRotateCamera("camera", Math.PI / 4, Math.PI / 3, 6, Vector3.Zero(), scene);
      camera.attachControl(canvas, true);           // the user's own orbit is allowed under reduced motion
      new HemisphericLight("light", new Vector3(0, 1, 0), scene);
      const box = CreateBox("box", { size: 2 }, scene);

      // Reduced motion: keep rendering, stop advancing. Neither package reads this media query.
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
      scene.onBeforeRenderObservable.add(() => {
        if (!reduce.matches) box.rotation.y += engine.getDeltaTime() / 1000;
      });

      engine.runRenderLoop(() => scene.render());
      const ro = new ResizeObserver(() => engine.resize());   // the canvas, not the window
      ro.observe(canvas);
      cleanup = () => { ro.disconnect(); engine.stopRenderLoop(); scene.dispose(); engine.dispose(); };
    })();

    return () => { disposed = true; cleanup(); };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className={className}
      role="img"
      aria-label={label}
      style={{ width: "100%", height: 400, touchAction: "none" }}   // touch-action: the camera owns the gestures
    />
  );
}
```

Measured both ways. Headless Chromium has no WebGPU adapter: the console logged `No available
adapters.` and the cube rendered through the WebGL `Engine`. On a Mac (Claude desktop's Chromium 156,
adapter `apple · metal-3`, Babylon 9.40.0) the same branch logic took WebGPU: `IsSupportedAsync` true,
`initAsync` 19 ms, first frame 26 ms, `engine.isWebGPU === true`, and no request for glslang or twgsl.
Note `engine.getClassName()` answers `"AbstractEngine"` on both, so log `engine.isWebGPU` instead.

Left to the project: a poster image under the canvas until the first frame (the fallback recorded in
`meta.json#engine3d.fallback`), pausing the loop when the canvas scrolls out of view
(`IntersectionObserver` → `engine.stopRenderLoop()` / `engine.runRenderLoop()`), and the scene itself.

## Rung 1: the viewer component

```tsx
// components/3d/model-viewer.tsx
"use client";

import { useEffect, useState } from "react";

type Props = { src: string; label: string };

export function ModelViewer({ src, label }: Props) {
  const [reduce, setReduce] = useState(true);   // assume reduced until we know: no motion on first paint
  useEffect(() => {
    void import("@babylonjs/viewer");           // registers <babylon-viewer>; lazy, client-only
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduce(mq.matches);
    const on = () => setReduce(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  return (
    <babylon-viewer
      source={src}
      role="img"
      aria-label={label}
      {...(reduce ? {} : { "camera-auto-orbit": "" })}
      style={{ display: "block", width: "100%", height: 400 }}
    />
  );
}
```

Measured: with Playwright's `reducedMotion: "reduce"` the element has no `camera-auto-orbit`; without
it, it does. The element is defined (`customElements.get("babylon-viewer")`) after the dynamic import,
and the server sends it as an unknown, empty element, so there is no hydration mismatch.

Attributes the 9.40.0 element observes (read from `lib/full/index.js`): `source`, `animation-auto-play`,
`animation-speed`, `selected-animation`, `camera-auto-orbit`, `camera-auto-orbit-delay`,
`camera-auto-orbit-speed`, `cameras-as-hotspots`, `clear-color`, `environment-intensity`,
`environment-lighting`, `environment-rotation`, `environment-skybox`, `skybox-blur`, `hotspot`,
`hotspots`, `material-variant`, `render-when-idle`, `reset-mode`, `shadow-quality`, `tone-mapping`,
`use-open-pbr`. Their meanings are in the viewer docs (`features/featuresDeepDive/babylonViewer.md`).
`render-when-idle` defaults to off, so the viewer draws only when its state changes. Leave it off.

`<babylon-viewer-annotation>` places DOM children at a hotspot's screen position. Build their content
from shadcn primitives like any other UI (golden rule ③).

### The JSX typings the package doesn't ship

`@babylonjs/viewer` registers the element but declares no React intrinsic element, so `tsc` refuses
`<babylon-viewer>`. Add only the attributes you use:

```ts
// types/babylon-viewer.d.ts
import type { DetailedHTMLProps, HTMLAttributes } from "react";

type BabylonViewerAttributes = DetailedHTMLProps<HTMLAttributes<HTMLElement>, HTMLElement> & {
  source?: string;
  "camera-auto-orbit"?: "" | boolean;
  "animation-auto-play"?: "" | boolean;
  "environment-lighting"?: string;
  "render-when-idle"?: "" | boolean;
};

declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "babylon-viewer": BabylonViewerAttributes;
    }
  }
}
```

## Unit-testing the scene with `NullEngine`

```ts
// lib/3d/scene.test.ts
import { describe, expect, it } from "vitest";
import { NullEngine } from "@babylonjs/core/Engines/nullEngine";
import { Scene } from "@babylonjs/core/scene";
import { ArcRotateCamera } from "@babylonjs/core/Cameras/arcRotateCamera";
import { Vector3 } from "@babylonjs/core/Maths/math.vector";
import { CreateBox } from "@babylonjs/core/Meshes/Builders/boxBuilder";

describe("product scene", () => {
  it("builds the part at the configured size", () => {
    const engine = new NullEngine();
    const scene = new Scene(engine);
    new ArcRotateCamera("camera", 0, 1, 5, Vector3.Zero(), scene);
    const part = CreateBox("part", { size: 2 }, scene);
    scene.render();
    expect(scene.getMeshByName("part")).toBe(part);
    expect(part.getBoundingInfo().boundingBox.extendSizeWorld.x).toBeCloseTo(1);
    scene.dispose();
    engine.dispose();
  });
});
```

Passed on vitest 5.1.2 / Node 22.23.5. Keep the scene-building code in a function that takes a `Scene`,
so the component and the test call the same code. In a plain Node ESM script (no bundler, no vitest)
the deep paths need their `.js` extension (`@babylonjs/core/scene.js`): the package has no `exports`
map.

## Bundle weight: measured, same scene

esbuild, `--bundle --minify --format=esm --splitting`, all output JS gzipped at level 9:

| Import style | gzipped |
|---|---|
| `import { Engine, Scene, … } from "@babylonjs/core"` (barrel) | **1,736 KB** |
| `import … from "@babylonjs/core/pure"` (side-effect-free barrel) | **748 KB** |
| Deep imports + the `Materials/standardMaterial` side effect | **368 KB** |
| `import "@babylonjs/viewer"` (all chunks; **328 KB** minified initial, the rest lazy) | 1,353 KB |

The `pure` barrel re-exports classes without their augmentations (`Engines/engine.js` is
`engine.pure.js` plus twenty side-effect imports), so code that works with deep imports can fail at
runtime on it. Use it only after reading which augmentations your scene needs.

## Error table

| Symptom | Cause | Fix |
|---|---|---|
| `TypeError: scene.enablePhysics is not a function` (or any method the editor autocompletes) | The augmentation module was never imported | Import its side effect, e.g. `@babylonjs/core/Physics/physicsEngineComponent`; `es6Support.md` lists them |
| A console error inviting you to import another module | Babylon detected the missing dependency | Import exactly the module it names |
| A GLB loads as nothing, no error | No loader registered | `import "@babylonjs/loaders/glTF"` (rung 2); the viewer registers its own |
| `window is not defined` at build | A Babylon module imported at the top of a server-rendered file | Load it with `import()` inside `useEffect` in a `"use client"` component |
| `Property 'babylon-viewer' does not exist on type 'JSX.IntrinsicElements'` | No typings for the custom element | `types/babylon-viewer.d.ts` above |
| An engine that is never disposed after a hot reload in development | StrictMode's second mount, async engine creation, no `disposed` flag | The flag and the late `engine.dispose()` above |
| Bundle analysis shows all of `@babylonjs/core` | One barrel import anywhere, often a type import written without `import type` | Deep imports everywhere; `import type` for types |
