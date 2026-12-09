import { Color, DirectionalLight, MathUtils, NeutralToneMapping, OrthographicCamera,
  PMREMGenerator, Scene, Vector3, WebGLRenderer } from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const angles = { front: [0, 0], studio: [14, 8], inspect: [25, 12], side: [90, 0], top: [0, 90] };
const aim = new Vector3(0, .49, 0);

export function createStudio(viewport) {
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-label', 'Selected character');
  const context = canvas.getContext('webgl2', { antialias: true });
  if (!context) throw new Error('WebGL 2 is not available in this browser.');
  const renderer = new WebGLRenderer({ canvas, context });
  renderer.toneMapping = NeutralToneMapping;
  const scene = new Scene();
  scene.background = new Color(0xd9d8d2);
  const room = new RoomEnvironment();
  const generator = new PMREMGenerator(renderer);
  let environment;
  try { environment = generator.fromScene(room, .04); }
  catch (error) { renderer.dispose(); throw error; }
  finally { room.dispose(); generator.dispose(); }
  scene.environment = environment.texture;
  scene.environmentIntensity = .55;
  for (const [strength, position] of [[2.1, [-3, 5, 4]], [.7, [4, 2, 4]], [.9, [3, 3, -4]]]) {
    const light = new DirectionalLight(0xffffff, strength);
    light.position.set(...position);
    scene.add(light);
  }
  const camera = new OrthographicCamera(-.65, .65, .65, -.65, .1, 20);
  const fit = () => {
    const width = viewport.clientWidth, height = viewport.clientHeight;
    if (width < 1 || height < 1) return;
    camera.left = -.65 * width / height;
    camera.right = .65 * width / height;
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height, false);
  };
  const resize = new ResizeObserver(fit);
  resize.observe(viewport);
  viewport.append(canvas);
  fit();
  return {
    scene, canvas,
    render(view) {
      const [yaw, elevation] = angles[view].map(MathUtils.degToRad);
      camera.position.set(3 * Math.sin(yaw) * Math.cos(elevation), 3 * Math.sin(elevation), 3 * Math.cos(yaw) * Math.cos(elevation)).add(aim);
      camera.up.set(0, view === 'top' ? 0 : 1, view === 'top' ? -1 : 0);
      camera.lookAt(aim);
      renderer.render(scene, camera);
    },
    dispose() { resize.disconnect(); environment.dispose(); renderer.dispose(); canvas.remove(); },
  };
}
