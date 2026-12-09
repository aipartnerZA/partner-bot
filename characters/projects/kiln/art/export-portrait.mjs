import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { chromium } from 'playwright';
import { validatePng } from '../../../tools/character-assets.mjs';

const studioRoot = new URL('../../../', import.meta.url);
const modelPath = '/projects/kiln/assets/kiln.glb';
const sourcePaths = [modelPath, '/studio.js'];
const readSource = path => readFile(new URL(path.slice(1), studioRoot));
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const sources = new Map(await Promise.all(sourcePaths.map(async path => [path, await readSource(path)])));

const html = `<!doctype html><meta charset="utf-8"><link rel="icon" href="data:,">
<script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js","three/addons/":"/node_modules/three/examples/jsm/"}}</script>
<title>Kiln portrait export</title><body></body>`;

const server = createServer(async (request, response) => {
  const { pathname } = new URL(request.url, 'http://127.0.0.1');
  if (pathname === '/') return response.writeHead(200, { 'Content-Type': 'text/html' }).end(html);
  if (pathname === modelPath) {
    return response.writeHead(200, { 'Content-Type': 'model/gltf-binary' }).end(sources.get(pathname));
  }
  try {
    const script = sources.get(pathname) ?? (/^\/node_modules\/three\/[\w/.-]+\.js$/.test(pathname)
      ? await readSource(pathname) : null);
    if (script) return response.writeHead(200, { 'Content-Type': 'text/javascript' }).end(script);
    response.writeHead(404).end();
  } catch {
    response.writeHead(404).end();
  }
});

async function renderPortrait(modelPath) {
  const { Color, MeshBasicMaterial, ShaderMaterial, REVISION } = await import('three');
  const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
  const { createStudio } = await import('/studio.js');
  const require = (condition, message) => { if (!condition) throw new Error(message); };
  const canvas2d = (width, height = width) => {
    const canvas = document.createElement('canvas');
    Object.assign(canvas, { width, height });
    return canvas.getContext('2d', { willReadFrequently: true });
  };
  const namedMesh = name => {
    const mesh = root.getObjectByName(name);
    require(mesh?.isMesh && !Array.isArray(mesh.material), `Missing Kiln mesh or material: ${name}`);
    return mesh;
  };

  const { scene: root } = await new GLTFLoader().loadAsync(modelPath);
  const lid = namedMesh('EyeLid_R');
  const lidLift = .012;
  lid.position.y += lidLift;
  namedMesh('LocalizedGlazeCrazing').visible = false;
  namedMesh('ExposedClayChip').material = new MeshBasicMaterial({ color: 0x784931, toneMapped: false });

  const plug = namedMesh('LampPlug');
  const bevel = namedMesh('LampReflectBevel');
  const tint = new Color(plug.userData.defaultTint);
  const ramp = bevel.material.emissiveMap;
  require(ramp && plug.userData.relativeEmission === 1 && bevel.userData.relativeEmission > 0 &&
    bevel.userData.relativeEmission < 1, 'Missing or invalid Kiln lamp channels');
  root.traverse(mesh => {
    if (mesh.isMesh && mesh.material.emissive) mesh.material.emissive.setScalar(0);
  });

  const viewport = document.createElement('div');
  const renderSize = 1128;
  Object.assign(viewport.style, { width: `${renderSize}px`, height: `${renderSize}px` });
  document.body.append(viewport);
  const studio = createStudio(viewport);
  studio.scene.background = null;
  studio.scene.add(root);
  const webgl = studio.canvas.getContext('webgl2');
  require(studio.canvas.width === renderSize && studio.canvas.height === renderSize &&
    webgl.getContextAttributes().alpha, 'Unexpected studio framebuffer');
  const rendererInfo = webgl.getExtension('WEBGL_debug_renderer_info');
  const renderer = webgl.getParameter(rendererInfo?.UNMASKED_RENDERER_WEBGL ?? webgl.RENDERER);

  // Select the 1.18-unit square around the silhouette centre from the 1.30-unit studio view.
  // Capture immediately after each draw, before WebGL discards its default framebuffer.
  const size = 256;
  const crop = [52, 87, 1024, 1024];
  const capture = () => {
    const ctx = canvas2d(size);
    ctx.imageSmoothingQuality = 'high';
    studio.render('front');
    ctx.drawImage(studio.canvas, ...crop, 0, 0, size, size);
    return ctx;
  };
  const portrait = capture();

  // Keep depth and the silhouette in the mask pass. Store scalar weights in the PNG
  // directly, so the shader omits display colour conversion and tone mapping.
  const peakWeight = .80;
  const maskMaterials = new Set();
  root.traverse(mesh => {
    if (!mesh.isMesh) return;
    const weight = mesh === plug || mesh === bevel ? peakWeight * mesh.userData.relativeEmission : 0;
    mesh.material = new ShaderMaterial({
      side: mesh.material.side,
      defines: mesh === bevel ? { USE_RAMP: 1 } : {},
      uniforms: { weight: { value: weight }, ramp: { value: ramp } },
      vertexShader: `varying vec2 rampUv;
        void main() {
          rampUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `varying vec2 rampUv;
        uniform float weight;
        uniform sampler2D ramp;
        void main() {
          float grey = weight;
          #ifdef USE_RAMP
            grey *= texture2D(ramp, rampUv).r;
          #endif
          gl_FragColor = vec4(vec3(grey), 1.0);
        }`,
    });
    maskMaterials.add(mesh.material);
  });
  const mask = capture();
  const glError = webgl.getError();
  studio.dispose();
  maskMaterials.forEach(material => material.dispose());
  require(glError === webgl.NO_ERROR, `WebGL error ${glError}`);

  const pngs = { 'portrait.png': portrait.canvas.toDataURL(), 'lamp-mask.png': mask.canvas.toDataURL() };
  const decodePng = async png => {
    const bitmap = await createImageBitmap(await (await fetch(png)).blob(), { colorSpaceConversion: 'none' });
    try {
      require(bitmap.width === size && bitmap.height === size, 'Unexpected PNG dimensions');
      const ctx = canvas2d(size);
      ctx.drawImage(bitmap, 0, 0);
      return ctx.getImageData(0, 0, size, size);
    } finally { bitmap.close(); }
  };
  const [base, emission] = await Promise.all(Object.values(pngs).map(decodePng));
  const bounds = () => [size, size, 0, 0];
  const extend = (box, x, y) => {
    box[0] = Math.min(box[0], x);
    box[1] = Math.min(box[1], y);
    box[2] = Math.max(box[2], x);
    box[3] = Math.max(box[3], y);
  };
  const silhouette = bounds(), lamp = bounds();
  let active = 0, partialAlpha = 0, maxWeight = 0;
  for (let i = 0; i < base.data.length; i += 4) {
    const alpha = base.data[i + 3];
    const [grey, green, blue, maskAlpha] = emission.data.subarray(i, i + 4);
    require(maskAlpha === alpha, `Alpha differs at pixel ${i / 4}`);
    require(grey === green && green === blue, `Mask chroma at pixel ${i / 4}`);
    const x = (i / 4) % size, y = Math.floor(i / 4 / size);
    if (alpha > 0) extend(silhouette, x, y);
    if (alpha > 0 && alpha < 255) partialAlpha++;
    if (grey === 0) continue;
    require(alpha === 255, 'Lamp mask reaches the silhouette edge');
    active++;
    maxWeight = Math.max(maxWeight, grey);
    extend(lamp, x, y);
  }
  require(silhouette[0] > 0 && silhouette[1] > 0 && silhouette[2] < size - 1 &&
    silhouette[3] < size - 1 && partialAlpha > 0, 'Expected a padded, antialiased silhouette');
  require(active > 0 && maxWeight === Math.round(255 * peakWeight) && lamp[0] > size / 2 &&
    lamp[1] > size / 2, 'Expected an active mask over the lower-right spyhole');

  const toLinear = value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
  const toSrgb = value => value <= .0031308 ? 12.92 * value : 1.055 * value ** (1 / 2.4) - .055;
  const composite = (intensity, colour = tint.toArray(), greyscale = false) => {
    const pixels = new ImageData(base.data.slice(), size, size);
    const data = pixels.data;
    for (let i = 0; i < data.length; i += 4) {
      const gain = intensity * emission.data[i] / 255;
      if (gain === 0 && !greyscale) continue;
      const rgb = colour.map((component, channel) => Math.min(1, toLinear(data[i + channel] / 255) + gain * component));
      if (greyscale) rgb.fill(.2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]);
      rgb.forEach((value, channel) => { data[i + channel] = 255 * toSrgb(value); });
    }
    const ctx = canvas2d(size);
    ctx.putImageData(pixels, 0, 0);
    return ctx.canvas;
  };
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  require(reduce, 'Chromium reduced-motion emulation did not take effect');
  const staticIntensity = (instantaneous, steady) => reduce ? steady : instantaneous;
  const still = composite(staticIntensity(.1, .6));
  require(still.toDataURL() === composite(staticIntensity(.9, .6)).toDataURL(), 'Reduced-motion image varied with pulse');
  const frames = [composite(0), composite(.5), composite(1), still, composite(1, [1, 1, 1]),
    composite(0, undefined, true), composite(1, undefined, true)];
  require(new Set(frames.map(frame => frame.toDataURL())).size === frames.length, 'Comparison frames must differ');
  for (const px of [256, 64, 32]) {
    const comparison = canvas2d(px * frames.length, px * 2);
    comparison.imageSmoothingQuality = 'high';
    for (const [row, background] of ['#edece7', '#272522'].entries()) {
      comparison.fillStyle = background;
      comparison.fillRect(0, row * px, comparison.canvas.width, px);
      frames.forEach((frame, index) => comparison.drawImage(frame, index * px, row * px, px, px));
    }
    pngs[`portrait-compact-${px}-comparison.png`] = comparison.canvas.toDataURL();
  }
  const thumb = canvas2d(32);
  thumb.imageSmoothingQuality = 'high';
  thumb.drawImage(portrait.canvas, 0, 0, 32, 32);
  pngs['portrait-compact-32-off.png'] = thumb.canvas.toDataURL();
  return { pngs, checks: { threeRevision: REVISION, renderer, renderSize, crop, lidLift, silhouette,
    lamp, active, partialAlpha, maxWeight, matchingAlphaBytes: size ** 2, reducedMotionIntensity: .6 } };
}

await new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', resolve);
});

let browser;
try {
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH || '/usr/local/bin/chromium',
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  });
  const page = await browser.newPage({ deviceScaleFactor: 1, reducedMotion: 'reduce' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  const { pngs, checks } = await page.evaluate(renderPortrait, modelPath);
  assert.deepEqual(errors, []);
  console.log(`Node ${process.version}; Chromium ${browser.version()}`);
  for (const [path, bytes] of sources) {
    assert.ok(bytes.equals(await readSource(path)), `${path} changed during the render; rerun export-portrait.mjs`);
    console.log(`${hash(bytes)}  characters${path}`);
  }
  console.log(JSON.stringify(checks, null, 2));
  const outputs = Object.entries(pngs).map(([name, png]) => {
    const bytes = Buffer.from(png.split(',')[1], 'base64');
    const dimensions = validatePng(bytes, name);
    const directory = name.startsWith('portrait-compact-') ? 'evidence/CAR-010/' : 'projects/kiln/assets/';
    return { path: directory + name, bytes, dimensions };
  });
  for (const { path, bytes, dimensions } of outputs) {
    await writeFile(new URL(path, studioRoot), bytes);
    console.log(`${hash(bytes)}  characters/${path} (${dimensions.width}x${dimensions.height})`);
  }
} finally {
  try { await browser?.close(); }
  finally { await new Promise(resolve => server.close(resolve)); }
}
