# Partner Bot character studio

A local art review page for Partner Bot’s ten original companions, not the product or a progress tracker. [Character design specification](../docs/specifications/Partner-Bot-Character-Spec.md) governs the art. [Character checkpoints](../CHARACTER-CHECKPOINTS.md) govern implementation and acceptance.

## Open the preview

From the repo root, with Node 20+ and npm, and Python 3 installed:

```sh
npm --prefix characters ci
python3 -m http.server 8787 --bind 127.0.0.1 --directory characters
```

Open http://127.0.0.1:8787/index.html. The browser needs loopback HTTP for module and model imports; double-clicking `index.html` shows the launch instructions instead. If the checkout stays on the VPS, run the server there and use `ssh -N -L 8787:127.0.0.1:8787 <your-vps-ssh-host>` from your own machine before opening the same URL. Stop the server with Ctrl+C. Serve only `characters/`, not the repo root; do not expose the development server publicly. No CDN, API, database, frontend build or credentials.

Use the picker to switch between all ten. An unbuilt entry says **Not built yet**. Loading and runtime errors are separate from that state. Refresh after editing a project. A character with a working factory renders in the same viewport; the camera, lamp intensity, test pulse, blink, acknowledgement, gaze and reduced-motion controls are for art review, not product status. A mock used by tests is never a selectable character in this page.

The hosted copy is a deliberately published snapshot, not a view of this working tree. See the [gallery runbook](../docs/specifications/character-gallery.md) for authorized updates. Local work and tests do not publish automatically.

## One project per character

Each `projects/<id>/` has a `SPEC.md` and a `character.js` entry. Stable IDs are `kiln`, `spool`, `pleat`, `brine`, `selvedge`, `tally`, `rook`, `orrery`, `sorrel`, `cairn`; define display names in `catalogue.js` and don't rename IDs on approval. A project can organise its own editable source and exporters under `art/`. Deliver these files when built:

| Path relative to `projects/<id>/` | Responsibility |
| --- | --- |
| `character.js` | Entry point and character-specific rig/material control or imports. `createCharacter = null` means pending. |
| `assets/<id>.glb` | Self-contained GLB with embedded textures, a floor-centred root (+Y up, +Z front), physical pivots and named lamp channels. Assets are local. |
| `assets/portrait.png`, `assets/lamp-mask.png` | Unlit compact portrait and pixel-registered greyscale mask. Same framing and padding. |
| `art/` and `README.md` | Editable model/textures and reproducible export command, tools, provenance/licences, performance measurements and review notes. |

Keep assets, gaze, animation, materials, optical calibration and character-specific contact details inside their projects. The host owns the renderer, camera, shared studio reflection/lighting and tone mapping; do not add a private render loop, camera, global exposure change or light per bot. If a design needs custom light shaping, model it using its material, masks, reflected component and contact patch within the shared setup. Pilot Kiln calibrates the initial shared rig; validate it against light and dark materials before collection acceptance. Keep GLB/assets portable; project modules do not depend on the preview UI or any bot backend. Import Three.js as `three` or `three/addons/...` and resolve assets with `new URL('./assets/...', import.meta.url)`.

### Factory contract

Export `async function createCharacter({ instanceId, signal })` from the project entry. Return `{ root, update(frame), dispose() }`. `root` is a Three.js `Object3D` at floor centre; `update` is synchronous and runs only while the host ticks; `dispose` releases instance-owned resources and is safe after removal. Keep mutable materials/mixer/pose state private to each factory result, even if geometry and textures are shared. Treat `signal` as an advisory `AbortSignal`: cancel work when possible, clean up failed/aborted construction, and don't attach anything to the page yourself. The preview discards and disposes stale results even if their loader cannot abort.

`frame` contains:

- `elapsedSeconds`: monotonic host clock; `deltaSeconds`: capped at 0.05; `resumed`: true on the first visible frame after a mount/return. On resume apply the latest values, settle and synchronise revision counters without replaying stale gestures.
- `gaze: { x, y }`: both in −1…1, positive x toward viewer's right and positive y up. `blinkRevision` and `acknowledgeRevision`: incrementing tokens, one action per new token; coalesce repeated triggers in flight.
- `reducedMotion`: use an attentive pose, no idle/gesture/travel animation; use the host's `steadyEquivalent`.
- `lamp: { intensity, steadyEquivalent, revision, startedAtSeconds, tint?, travelPhase? }`: intensities and optional phase are 0…1; tint is an optional sRGB CSS hex colour. Times use the same host clock. Use the current input rather than starting a pulse yourself. An omitted phase uses the fixed display pose. Calibrate local gain from the sheet; zero renders the unlit material. The UI test pulse is 600 ms rise, 400 ms hold, 600 ms fall, and does not represent an actual bot state.

Production web/Android reuse the presentation convention later, after separate approval. The studio itself remains static and outside the dashboard; no native packaging or product bot state is claimed here.

## Test the studio

```sh
npm --prefix characters ci
npm --prefix characters exec -- playwright install chromium
npm --prefix characters test
```

The test runner supports `CHROMIUM_PATH=/path/to/chromium` to use an existing browser. The browser tests exercise the real preview including WebGL via a disposable test fixture, not the ten unbuilt models. The art and real asset tests are tracked in the separate ledger.
