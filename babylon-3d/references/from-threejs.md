# Bringing a Three.js model or animation into Babylon

For a model, a clip or a whole player written for Three.js that has to run in a Babylon scene. It is
not a guide to writing Three.js. Measured on **2026-12-23** with `three` 0.188.0 and `@babylonjs/*`
9.40.0, by rendering the same scene in both engines in headless Chromium (WebGL, SwiftShader) and
comparing pixels. The worked case is ui-agent's exercise viewer
([PR 317](https://github.com/lukedj78/ui-agent/pull/317), `blocks/exercise-view-01/`), a port of
[TalktoFit 3D Exercises](https://github.com/cihataykas/talktofit-3d-exercises) (MIT).

## First: what do you actually have?

| You have | Do | Don't |
|---|---|---|
| A **GLB/glTF** that Three.js loads | Load the same file (`<babylon-viewer>`, or `@babylonjs/loaders/glTF`). Skeleton, weights, clips and PBR materials come with it | Rebuild meshes or bones by hand |
| A scene, `SkinnedMesh` or `AnimationClip` **built in Three.js code** | Export it once with Three's `GLTFExporter` (`binary: true`, `animations: [clip]`), commit the GLB, drop `three` | Ship both engines to convert at runtime |
| A **custom format or player** (own binary, CPU skinning, blends no mixer does) | Port the maths to a module that imports **neither engine**, feed the result to a Babylon mesh | Translate class by class, `THREE.X` → `BABYLON.X` |

`GLTFExporter` does not carry `ShaderMaterial` (it warns), nor what an `onBeforeCompile` patch adds: list
those before exporting and rebuild them in Babylon (§ Materials).

Check the licence before porting code: a port is a derived work, so an MIT notice travels with the file.

## Axes: choose one mirror, in one place

Three.js is right-handed, y up; Babylon is left-handed, y up. Units are metres in both by convention, so
scale stays 1 unless the source says otherwise: measure the bounding box, a person is about 1.7 high.

**When the whole scene comes from Three.js, `scene.useRightHandedSystem = true`** right after
`new Scene(engine)`, before anything is loaded. Positions, camera and light directions keep their Three.js
numbers. Measured on an exported skinned clip: **0 pixels** of silhouette different.

**In a scene that is already left-handed** (a shared viewer or studio), mirror once and leave the data alone:

| Route | A Three.js point `(x, y, z)` lands at | So cameras, targets, lights and picked points use |
|---|---|---|
| Raw arrays under your own `TransformNode` with `scaling.z = -1` | `(x, y, -z)` | `z` negated |
| A GLB loaded by Babylon (`__root__`: half turn about y **and** `scaling.z = -1`) | `(-x, y, z)` | `x` negated |

⚠️ **The two are not the same mirror.** With the camera converted for the wrong one, the model still renders,
well lit and seen from another side; 11,751 pixels of silhouette were different and nothing failed. Don't
mix the two routes in one scene without converting one of them.

Everything parented under the mirrored node (equipment in a hand, a floor decal) keeps its original
position and quaternion. Never negate `z` in the vertex data *and* mirror the node.

**Camera.** `fov` is vertical in both: degrees in Three.js, **radians** in Babylon. For an `ArcRotateCamera`,
with `d` = position − target already converted by the table: `radius = |d|`, `alpha = atan2(d.z, d.x)`,
`beta = acos(d.y / radius)`. Set the target first: `setTarget` recomputes the other three.

## Front faces: the black model

A mesh built from Three.js arrays renders **black** by default: Babylon's default front face is the
other winding, so you see the unlit inside through a culled outside. A closed shape keeps its exact
silhouette, which makes it look like a lighting bug. It isn't:

```ts
import { Material } from "@babylonjs/core/Materials/material";

mesh.sideOrientation = scene.useRightHandedSystem
  ? Material.CounterClockWiseSideOrientation
  : Material.ClockWiseSideOrientation;        // with the mirrored parent above; the glTF loader does the same
```

`backFaceCulling = false` also hides the symptom when you supply the normals, at the price of drawing both
sides. Keep it for surfaces that are really open, or were `DoubleSide` in the source.

## Maths: what carries over and what doesn't

| Three.js | Babylon | Carries over? |
|---|---|---|
| `matrix.elements` (16 numbers) | `Matrix.FromArray(elements)` | **Same numbers**, same transform |
| `m.multiply(n)` (apply `n`, then `m`) | `N.multiply(M)` | **Order reversed** |
| `a.multiply(b)` on quaternions, `(x, y, z, w)` | `a.multiply(b)` | Same order, same components |
| `Euler(x, y, z)`, default order `XYZ` | `rotation` / `FromEulerAngles` is `YXZ` | **No**: convert to a quaternion in Three.js terms, set `rotationQuaternion` |
| `Matrix4.set(…)` and most pose files (3×4) are **row by row** | `Matrix` stores a translation at 12, 13, 14 | Transpose, or keep your own row-major maths |

A node with a `rotationQuaternion` ignores `rotation`. A loaded GLB sets it on its nodes, so writing
`rotation.y` on one does nothing.

## Skeleton, weights and clips

- **Through a GLB there is nothing to port.** The skinned clip above matched at a mid-pose, 4 influences per
  vertex, skinned on the GPU.
- **Time becomes frames.** Three.js tracks are in seconds; the loader makes `AnimationGroup`s at 60 frames a
  second (`targetFps`), so a 1 s clip runs 0 → 60 and `mixer.setTime(t)` is `group.goToFrame(t * 60)`.
- **Dual quaternions and custom blends need the CPU.** Babylon's stock skinning is linear, like Three.js's
  and glTF's (no dual-quaternion path found in core 9.40.0). A rig that relies on them, usually for
  shoulders and elbows, loses volume if you turn it into plain bones.

### Custom poses: port the maths, not the scene

The exercise files hold poses as 3×4 row-major matrices per joint, blended along a path and skinned on the
CPU, dual quaternions for the arms and linear for the rest. What made that port safe:

- **One module with no engine in it** (`exercise-skin.ts`): bytes in, `points` and `normals` out. It runs in
  Node, so it can be compared with the original number by number (§ Prove it).
- **Read the format's conventions from its document, then from its reader**: row or column order, the units,
  which way the body looks, which side is `L`, whether weights are already multiplied into the bind
  positions, whether `v` counts from the top.
- **Blend a joint about its pivot**: slerp the rotation, lerp where the pivot goes, derive the translation.
  Lerping two matrices makes a limb thinner halfway.
- **Skin the welded vertices, draw the split ones.** UV seams duplicate vertices (22,310 → 41,040 here).
  Pose and compute normals on the welded skin, then copy through the `weld` map: less work, no seam in the light.

Feeding a Babylon mesh:

```ts
// true = updatable. Without it updateVerticesData does nothing, and says nothing.
mesh.setVerticesData(VertexBuffer.PositionKind, positions, true);
mesh.setVerticesData(VertexBuffer.NormalKind, normals, true);
mesh.setIndices(indices);
// The engine cannot see the pose: give it the room of the whole movement (Three's frustumCulled = false).
mesh.setBoundingInfo(new BoundingInfo(new Vector3(...low), new Vector3(...high)));
mesh.alwaysSelectAsActiveMesh = true;
// each new pose
mesh.updateVerticesData(VertexBuffer.PositionKind, positions);
mesh.updateVerticesData(VertexBuffer.NormalKind, normals);
```

Three.js geometry `groups` become `SubMesh`es with a `MultiMaterial`. After a pick, `hit.faceId * 3` is
the offset in the indices, so the same group counts tell which part was touched.

## Materials and light

| Three.js | Babylon | Measured |
|---|---|---|
| `MeshStandardMaterial` | `PBRMaterial` with `metallic` and `roughness` both set | A GLB does it for you: mean difference 2.6 of 255 |
| `color: 0xcad5e1` (read as sRGB) | `Color3.FromHexString("#cad5e1").toLinearSpace(true)` | Without the conversion it is washed out; without `true` it is an approximation (0.599 for 0.591) |
| `texture.flipY = false` | `new Texture(url, scene, noMipmap, invertY = false)` | Both default to **flipped**; glTF and most custom rigs want `false` |
| `DirectionalLight`, intensity `i`, at `position` | `intensity = i`, **direction** = target − position | Same number. A factor of π burns it to white |
| `HemisphereLight`, intensity `i` | `HemisphericLight`, `intensity = i / Math.PI`, `specular` black | Same number: 176 for 107. Divided: 104 |
| `NeutralToneMapping` | `TONEMAPPING_KHR_PBR_NEUTRAL` | Mean difference 3.3 |
| `ACESFilmicToneMapping`, exposure `e` | `TONEMAPPING_ACES`, `exposure = e / 0.6` | Three.js divides by 0.6 inside. Mean difference 37.6 without, 3.2 with |
| `onBeforeCompile` patch | Vertex colours if they can say it, else a `MaterialPluginBase` | See below |

The viewer patched the shader to mix a muscle's colour into the skin. The port writes vertex colours instead,
which **multiply** the texture and don't mix with it: it works because that skin is mid-grey and the colour is
written at twice its strength. On a coloured texture it would not.

Match the source with its own light first, and only then restyle. Changed together, a wrong normal and an
art choice look the same.

## On a phone

GPU-skinned GLBs need nothing beyond `SKILL.md`. **CPU skinning does.** One pose of the exercise body
(22,310 skinned vertices, normals, copy to 41,040 drawn), JavaScript only, in Chromium:

| CPU | Median | p95 |
|---|---|---|
| As is | 3.1 ms | 3.6 ms |
| 4× throttled | 12.4 ms | 14.4 ms |
| 6× throttled | 16.9 ms | 20.4 ms |

This is throttling on a cloud machine, **not a phone**: `[VERIFY]` on a real mid-range one. At 6× a pose alone
is longer than a 60 Hz frame, so:

- **Pose only when the clip's frame changes.** A 30 fps clip on a 60 Hz screen needs half the poses; the camera
  still moves at full rate.
- Reuse the typed arrays. Clamp the time step (1/12 s), so a tab that comes back doesn't jump.
- Share what clips have in common: here 130 KB per clip, and one 1.3 MB rig for many.
- If it is still too slow, move skinning to the GPU or a worker before cutting vertices.

## Prove it is the same

"It looks right" missed every trap on this page. Two checks, cheapest first:

1. **Numbers, for ported maths.** A throwaway script imports the original module and the port, runs every clip,
   every form and half-blends at several frames, and reports the farthest vertex. The exercise viewer:
   **58 clips, 3,252 poses, worst distance 0.0003 mm**. Put the original in a scratch folder, not in the
   app's dependencies; keep in the repo the tests that need only the port (finite, feet on the floor,
   the pose moves).
2. **Pixels, for axes, faces, textures and light.** Render one still in each engine: same size, transparent
   background, same camera, one directional light, no environment, no tone mapping. Compare the silhouette
   first (alpha), then the colour inside it.
   - Use an **asymmetric** pose and a texture with a letter on it: a mirrored body or a flipped texture is
     invisible on a symmetric one.
   - Silhouette different: axes or camera. Same silhouette and black: front faces. Letter upside down:
     `invertY`. Evenly brighter or darker: a row of the light table.

## Error table

| Symptom | Cause | Fix |
|---|---|---|
| Model all black, outline right | Winding against Babylon's default | `mesh.sideOrientation` |
| Seen from behind or the side, left and right swapped | Camera converted for the other mirror | The axes table; `-z` for your node, `-x` for a loaded GLB |
| Limbs fly off, or a child turns about the wrong point | Matrix product in Three.js order | Reverse it |
| Slightly wrong turns, right on a single axis | Euler order | Quaternions |
| The body never moves, no error | Vertex data not updatable | Third argument `true` |
| The body disappears near the edge of the view | Bounding box of the first pose | `setBoundingInfo` with the room of the movement |
| Arms thin at mid-blend | Matrices blended linearly | Slerp about the pivot |
| First frames dark, in automatic pictures above all | The environment light has not been read yet (seen on the exercise viewer, whose light comes from a probe) | Wait for `scene.whenReadyAsync()` and draw some frames before the picture |
| Pale colours | Hex colour not made linear | `toLinearSpace(true)` |
