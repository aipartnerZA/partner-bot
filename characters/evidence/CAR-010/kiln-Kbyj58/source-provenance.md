# Kiln

Kiln's [design sheet](SPEC.md) governs the model. The porcelain hood rolls into two unequal clay wells. The eyes are convex ceramic beads with pupils built into their vertex colours. Each bead sits behind a separate ceramic lid. A rounded terracotta foot reaches the floor. The lower-left chip cuts into the porcelain, with fine crazing around its edge. The back has one broad, oblique thumb impression.

## Rebuild the model

Run from the repository root with Node 20+ and the studio's existing Three.js dependencies.

```sh
node characters/projects/kiln/art/export-kiln.mjs
```

Edit the dimensions, outlines, relief and materials in [kiln-model.mjs](art/kiln-model.mjs). [surfaces.mjs](art/surfaces.mjs) builds the indexed grids and joins the opening contours. The [exporter](art/export-kiln.mjs) writes [assets/kiln.glb](assets/kiln.glb) using the pinned Three.js r187 glTF exporter. The GLB embeds its only texture, a generated 32 × 1 emissive falloff ramp for the clay reveal. The model, materials and ramp are original project work, distributed under the repository's [Apache-2.0 licence](../../../LICENSE).

## Pivots and optical channels

The `Kiln` root is at floor centre `(0, 0, 0)` with +Y up and +Z forward. Left and right are from the viewer's position.

| Node | Parent | Local translation (X, Y, Z) | Model handoff |
| --- | --- | --- | --- |
| `EyePivot_L` | `Face` | `(-0.162, 0.587, 0.346)` | Bead-centre pivot. Rest pitch −0.170 and yaw −0.077 rad. |
| `EyePivot_R` | `Face` | `(0.149, 0.578, 0.347)` | Bead-centre pivot. Rest pitch −0.190 and yaw −0.049 rad. |
| `EyeLid_L` | `Face` | `(-0.166, 0.616, 0.389)` | Translate along local +Y to open and −Y to close. |
| `EyeLid_R` | `Face` | `(0.148, 0.595, 0.390)` | Same travel axis, with the lower resting edge. |
| `Lamp` | `Face` | `(0.239582740, 0.291, 0.439001339)` | Mouth-centred optical frame. |
| `LampPlug` | `Lamp` | `(0, 0, -0.035)` | Primary emitter. The frosted face rises 0.0034 above its seat. |
| `LampReflectBevel` | `Lamp` | `(0, 0, 0)` | Separate clay reveal material. Its mask increases toward the plug. |

Both optical surfaces export unlit. Their node extras give the rig sweep an apricot starting tint (`#FFAE68`) and relative emission weights of 1.00 and 0.28. The porcelain rim has its own glaze material.

## Model sweep verification

```sh
KILN_EVIDENCE=1 node characters/evidence/CAR-010/model-sweep-witness.mjs
```

The witness validates the embedded GLB, loads it with Three.js and renders it under the shared studio lighting in headless Chromium. The exported model has **15,844 indexed triangles** across **12 mesh primitives** and measures **0.943037 × 0.900000 × 0.914064** at rest. The shell's four rims mate to the wells, lamp reveal and chip bed. Ray probes confirm a 0.04351-deep rear depression and 0.01583 of chip relief relative to nearby glaze. [Verification output](../../evidence/CAR-010/model-sweep-verification.txt)

Static model views are [front](../../evidence/CAR-010/model-sweep-front.png), [studio](../../evidence/CAR-010/model-sweep-studio.png), [inspection](../../evidence/CAR-010/model-sweep-inspect.png), [rear](../../evidence/CAR-010/model-sweep-rear.png) and [lamp sample](../../evidence/CAR-010/model-sweep-lamp.png). The last view is a static model-only check, not the calibrated runtime.

## Rig, portrait and review

The local studio loads [the factory](character.js), which drives Kiln's gaze, blinks, acknowledgement and lamp from the host clock. It keeps the body planted and each instance independent. The calibrated peak gains are 0.850 for the plug and 0.238 for the bevel. The compact portrait uses a separate face-on pose and a pixel-registered greyscale lamp mask.

From the repository root, rebuild the compact PNGs from the current GLB and run the browser gate:

```sh
CHROMIUM_PATH=/usr/local/bin/chromium node characters/projects/kiln/art/export-portrait.mjs
CHROMIUM_PATH=/usr/local/bin/chromium npm --prefix characters test
CHROMIUM_PATH=/usr/local/bin/chromium npm --prefix characters run check:character -- kiln
```

See the final [studio frame](../../evidence/CAR-010/kiln-BRyM5g/studio.png), [peak lamp frame](../../evidence/CAR-010/kiln-BRyM5g/default-peak.png), [32 px comparison](../../evidence/CAR-010/portrait-compact-32-comparison.png) and [machine report](../../evidence/CAR-010/kiln-BRyM5g/report.json). The local snapshot is ready for visual review; this is not approval or publication. The desktop browser result does not establish Pi or Android performance.
