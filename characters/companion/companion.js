import * as THREE from '../node_modules/three/build/three.module.js';
import { createStarterCompanion } from './starter-companion.js';

const stage = document.querySelector('.companion-stage');
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const canvas = document.createElement('canvas');
canvas.setAttribute('aria-hidden', 'true');

// Leave the actual companion portrait in place if live 3D isn't available.
const context = canvas.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'low-power' });
if (context) start(context);

function start(context) {
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true }); }
  catch (error) { console.warn('Could not start the 3D companion; using its portrait.', error); return; }

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 30);
  // Keep the camera on the face's centreline; the slight elevation shows the floor glow.
  camera.position.set(0, 2.95, 8);
  camera.lookAt(0, 1.12, 0);
  const companion = createStarterCompanion();
  scene.add(companion.root, companion.environment);
  stage.append(canvas);

  let frame = 0, time = 0, last = null, drawable = false, contextLost = false;
  const gaze = { gazeX: 0, gazeY: 0 };
  const resize = new ResizeObserver(() => {
    const { clientWidth: width, clientHeight: height } = stage;
    drawable = width > 0 && height > 0;
    if (!drawable || contextLost) return;
    const aspect = width / height;
    // Width reserves the mitts and gaze sweep. Height reserves hover and excited hops.
    const halfHeight = Math.max(1.57, 1.82 / aspect);
    camera.left = -halfHeight * aspect;
    camera.right = halfHeight * aspect;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.updateProjectionMatrix();
    renderer.setDrawingBufferSize(width, height, Math.min(1.5, devicePixelRatio));
    schedule();
  });
  resize.observe(stage);

  stage.addEventListener('pointermove', event => {
    if (motion.matches || event.pointerType === 'touch') return;
    const box = stage.getBoundingClientRect();
    gaze.gazeX = 2 * (event.clientX - box.left) / box.width - 1;
    gaze.gazeY = 2 * (event.clientY - box.top) / box.height - 1;
  });
  stage.addEventListener('pointerleave', () => { gaze.gazeX = gaze.gazeY = 0; });
  motion.addEventListener('change', schedule);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) pause();
    else schedule();
  });
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    contextLost = true;
    pause();
    delete stage.dataset.render;
  });
  canvas.addEventListener('webglcontextrestored', () => {
    contextLost = false;
    // Recompute the buffer even if the stage resized while the context was lost.
    resize.unobserve(stage);
    resize.observe(stage);
  });

  function pause() {
    cancelAnimationFrame(frame);
    frame = 0;
    last = null;
  }

  function schedule() {
    if (!frame && drawable && !contextLost && !document.hidden) frame = requestAnimationFrame(draw);
  }

  function draw(now) {
    frame = 0;
    if (!drawable || contextLost || document.hidden) return;
    if (last !== null && !motion.matches) time += Math.min(.05, (now - last) / 1000);
    last = motion.matches ? null : now;
    companion.update(time, { ...gaze, reducedMotion: motion.matches });
    renderer.render(scene, camera);
    if (stage.dataset.render !== 'live') stage.dataset.render = 'live';
    if (!motion.matches) schedule();
  }
}
