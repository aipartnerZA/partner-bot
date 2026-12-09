import { catalogue, loadCharacter } from './catalogue.js';

const ui = Object.fromEntries(['character', 'camera', 'gaze', 'lamp', 'lamp-value', 'pulse', 'blink', 'acknowledge', 'reduced', 'status', 'viewport', 'controls']
  .map(id => [id, document.getElementById(id)]));
const gazes = { centre: [0, 0], left: [-1, 0], right: [1, 0], up: [0, 1], down: [0, -1] };
const motion = matchMedia('(prefers-reduced-motion: reduce)');
let studio, mounted, request, frameId, previous, selected, pulseStart;
let blinkRevision = 0, acknowledgeRevision = 0, lampRevision = 0, lampStarted = 0;
const seconds = () => performance.now() / 1000;

function show(state, text) {
  ui.status.dataset.state = state;
  ui.status.textContent = text;
  ui.controls.disabled = state !== 'ready';
}
function stop() {
  if (frameId !== undefined) cancelAnimationFrame(frameId);
  frameId = previous = undefined;
}
function dispose(character) {
  try { character?.dispose?.(); }
  catch (error) { console.error(error); }
}
function unmount() {
  stop();
  if (!mounted) return;
  studio.scene.remove(mounted.root);
  dispose(mounted);
  mounted = undefined;
  studio.canvas.hidden = true;
}
function fail(error) {
  console.error(error);
  unmount();
  show('error', `${selected.name} · ${error.message || 'Preview failed.'} See the browser console.`);
}
function start() {
  if (mounted && !document.hidden && frameId === undefined) frameId = requestAnimationFrame(tick);
}
function tick(timestamp) {
  frameId = undefined;
  if (document.hidden || !mounted) return;
  const time = timestamp / 1000;
  const resumed = previous === undefined;
  const deltaSeconds = resumed ? 0 : Math.min(.05, Math.max(0, time - previous));
  previous = time;
  const steadyEquivalent = Number(ui.lamp.value) / 100;
  const reducedMotion = ui.reduced.checked;
  let intensity = steadyEquivalent;
  if (pulseStart !== undefined && !reducedMotion) {
    const t = Math.max(0, time - pulseStart);
    if (t < 1.6) intensity = Math.min(1, t / .6, (1.6 - t) / .6);
    else { pulseStart = undefined; lampRevision++; lampStarted = time; }
  }
  const [x, y] = gazes[ui.gaze.value];
  try {
    mounted.update({ elapsedSeconds: time, deltaSeconds, resumed, reducedMotion, gaze: { x, y }, blinkRevision, acknowledgeRevision,
      lamp: { intensity, steadyEquivalent, revision: lampRevision, startedAtSeconds: lampStarted } });
    studio.render(ui.camera.value);
    if (ui.status.dataset.state !== 'ready') show('ready', `${selected.name} · Preview loaded`);
    start();
  } catch (error) { fail(error); }
}

async function selectCharacter() {
  request?.abort();
  const selectedRequest = new AbortController();
  request = selectedRequest;
  unmount();
  pulseStart = undefined;
  lampStarted = seconds();
  lampRevision++;
  selected = catalogue.find(entry => entry.id === ui.character.value);
  const { id, name } = selected;
  show('loading', `${name} · Loading…`);
  let character;
  try {
    const { createCharacter } = await loadCharacter(id);
    if (selectedRequest.signal.aborted) return;
    if (createCharacter === null) { show('pending', `${name} · Not built yet`); return; }
    if (typeof createCharacter !== 'function') throw new Error('Missing createCharacter factory.');
    if (!studio) {
      const { createStudio } = await import('./studio.js');
      if (selectedRequest.signal.aborted) return;
      studio = createStudio(ui.viewport);
      studio.canvas.hidden = true;
      studio.canvas.addEventListener('webglcontextlost', event => {
        event.preventDefault();
        request.abort();
        fail(new Error('WebGL context lost. Reload to retry.'));
        studio.dispose();
        studio = undefined;
      });
    }
    character = await createCharacter({ instanceId: `preview:${id}`, signal: selectedRequest.signal });
    if (selectedRequest.signal.aborted) { dispose(character); return; }
    if (!character?.root?.isObject3D || typeof character.update !== 'function' || typeof character.dispose !== 'function') {
      throw new Error('Factory must return a Three.js root, update and dispose.');
    }
    studio.scene.add(character.root);
    mounted = character;
    studio.canvas.hidden = false;
    start();
  } catch (error) {
    dispose(character);
    if (!selectedRequest.signal.aborted) fail(error);
  }
}

for (const { id, name } of catalogue) ui.character.add(new Option(name, id));
ui.character.disabled = false;
ui.reduced.checked = motion.matches;
ui.character.addEventListener('change', selectCharacter);
ui.blink.addEventListener('click', () => { blinkRevision++; });
ui.acknowledge.addEventListener('click', () => { acknowledgeRevision++; });
function steady() {
  pulseStart = undefined;
  lampStarted = seconds();
  lampRevision++;
}
ui.lamp.addEventListener('input', () => {
  ui['lamp-value'].value = `${ui.lamp.value}%`;
  steady();
});
ui.pulse.addEventListener('click', () => {
  pulseStart = lampStarted = seconds();
  lampRevision++;
});
function setMotion() {
  if (ui.reduced.checked) steady();
  ui.pulse.disabled = ui.blink.disabled = ui.acknowledge.disabled = ui.reduced.checked;
}
ui.reduced.addEventListener('change', setMotion);
motion.addEventListener('change', event => { ui.reduced.checked = event.matches; setMotion(); });
document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); else start(); });
setMotion();
selectCharacter();
