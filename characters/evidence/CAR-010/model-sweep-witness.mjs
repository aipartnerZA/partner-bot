import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { resolve, sep } from 'node:path';
import { pathToFileURL } from 'node:url';

const studio = resolve('characters');
const imported = (path) => import(pathToFileURL(resolve(studio, path)));
const { chromium } = await imported('node_modules/playwright/index.mjs');
const { validateGlb } = await imported('tools/character-assets.mjs');
const path = 'projects/kiln/assets/kiln.glb';
const bytes = await readFile(resolve(studio, path));
const gltf = validateGlb(bytes);
const binStart = 28 + bytes.readUInt32LE(12);
assert.equal(gltf.images.length, 1);
const image = gltf.bufferViews[gltf.images[0].bufferView];
const imageOffset = binStart + (image.byteOffset ?? 0);
const png = bytes.subarray(imageOffset, imageOffset + image.byteLength);
assert.deepEqual(png.subarray(0, 8), Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [32, 1]);
assert.equal(gltf.animations?.length ?? 0, 0);
assert.equal(gltf.skins?.length ?? 0, 0);

const html = `<!doctype html><meta charset="utf-8"><link rel="icon" href="data:,">
<script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js","three/addons/":"/node_modules/three/examples/jsm/"}}</script>
<body style="margin:0"><div id="viewport" style="width:620px;height:620px"></div></body>`;
const server = createServer(async (request, response) => {
  const url = new URL(request.url, 'http://127.0.0.1').pathname;
  if (url === '/') return response.writeHead(200, { 'Content-Type': 'text/html' }).end(html);
  const file = resolve(studio, '.' + url);
  try {
    if (!file.startsWith(studio + sep) || !['/studio.js', '/' + path].includes(url) &&
      !url.startsWith('/node_modules/three/')) throw new Error('local witness path');
    response.writeHead(200, { 'Content-Type': url.endsWith('.glb') ? 'model/gltf-binary' : 'text/javascript' })
      .end(await readFile(file));
  } catch {
    if (!response.headersSent) response.writeHead(404);
    response.end();
  }
});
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
  const page = await browser.newPage({ viewport: { width: 620, height: 620 } });
  const errors = [];
  page.on('pageerror', error => errors.push(String(error)));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  const report = await page.evaluate(async path => {
    const { Box3, Raycaster, Vector3 } = await import('three');
    const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
    const { createStudio } = await import('/studio.js');
    const asset = await new GLTFLoader().loadAsync('/' + path);
    const root = asset.scene.children[0];
    const studio = createStudio(document.querySelector('#viewport'));
    studio.scene.add(root);
    root.updateMatrixWorld(true);

    const box = new Box3();
    const vertex = new Vector3();
    const meshTriangles = {};
    let triangles = 0;
    let degenerate = 0;
    const a = new Vector3(), b = new Vector3(), c = new Vector3();
    root.traverse(node => {
      if (!node.isMesh) return;
      const { index, attributes: { position, normal } } = node.geometry;
      if (index.count % 3 || normal.count !== position.count) throw new Error(node.name + ' invalid geometry');
      meshTriangles[node.name] = index.count / 3;
      triangles += index.count / 3;
      for (let i = 0; i < index.count; i += 3) {
        for (const [offset, v] of [[0, a], [1, b], [2, c]]) {
          const id = index.getX(i + offset);
          if (id >= position.count) throw new Error(node.name + ' invalid index');
          v.fromBufferAttribute(position, id).applyMatrix4(node.matrixWorld);
          if (!v.toArray().every(Number.isFinite)) throw new Error(node.name + ' invalid position');
          box.expandByPoint(v);
        }
        if (b.sub(a).cross(c.sub(a)).lengthSq() < 1e-18) degenerate++;
      }
    });
    const named = (name) => root.getObjectByName(name);
    const channels = {};
    for (const name of ['Kiln', 'EyePivot_L', 'EyePivot_R', 'EyeLid_L', 'EyeLid_R', 'Lamp', 'LampPlug', 'LampReflectBevel']) {
      const node = named(name);
      if (!node) throw new Error('Missing channel ' + name);
      channels[name] = { parent: node.parent.name, translation: node.position.toArray(),
        world: node.getWorldPosition(vertex).toArray(), rotation: node.quaternion.toArray() };
    }

    const front = new Raycaster(new Vector3(), new Vector3(0, 0, -1));
    const rear = new Raycaster(new Vector3(), new Vector3(0, 0, 1));
    const probe = (ray, x, y, nodes) => {
      ray.ray.origin.set(x, y, ray === front ? 1 : -1);
      const hit = ray.intersectObjects(nodes, false)[0];
      return hit && [hit.object.name, hit.point.z];
    };
    function boundaryEdges(mesh) {
      const { index, attributes: { position } } = mesh.geometry;
      const counts = new Map();
      const key = (id) => positionVector.fromBufferAttribute(position, id).applyMatrix4(mesh.matrixWorld)
        .toArray().map(x => x.toFixed(5)).join(',');
      const positionVector = new Vector3();
      for (let i = 0; i < index.count; i += 3) {
        for (let k = 0; k < 3; k++) {
          const edge = [key(index.getX(i + k)), key(index.getX(i + (k + 1) % 3))].sort().join(';');
          counts.set(edge, (counts.get(edge) ?? 0) + 1);
        }
      }
      if ([...counts.values()].some(count => count > 2)) throw new Error(mesh.name + ' has a nonmanifold edge');
      return [...counts].filter(([, count]) => count === 1).map(([edge]) => edge);
    }
    const shell = named('PorcelainShell');
    const eyes = [named('EyeWell_L'), named('EyeWell_R')];
    const bevel = named('LampReflectBevel');
    const plug = named('LampPlug');
    const chip = named('ExposedClayChip');
    const unmatchedShellEdges = new Set(boundaryEdges(shell));
    const matchingRimEdges = {};
    for (const mesh of [...eyes, bevel, chip]) {
      matchingRimEdges[mesh.name] = boundaryEdges(mesh).filter(edge => unmatchedShellEdges.delete(edge)).length;
    }
    const bevelEdges = new Set(boundaryEdges(bevel));
    const matchingPlugEdges = boundaryEdges(plug).filter(edge => bevelEdges.has(edge)).length;
    const probes = {
      leftEmptyWell: probe(front, -.163, .590, [shell, ...eyes]),
      rightEmptyWell: probe(front, .149, .583, [shell, ...eyes]),
      leftBead: probe(front, -.163, .590, [shell, ...eyes, named('CeramicBead_L'), named('EyeLid_L')]),
      rightBead: probe(front, .149, .583, [shell, ...eyes, named('CeramicBead_R'), named('EyeLid_R')]),
      rightLid: probe(front, .149, .608, [shell, ...eyes, named('CeramicBead_R'), named('EyeLid_R')]),
      lampPlug: probe(front, .240, .291, [shell, bevel, plug]),
      lampBevel: probe(front, .240, .350, [shell, bevel, plug]),
      lampAdjacentPorcelain: probe(front, .345, .291, [shell, bevel, plug]),
      chip: probe(front, -.268, .197, [shell, chip]),
      adjacentPorcelain: probe(front, -.328, .197, [shell, chip]),
      hood: probe(front, -.166, .699, [shell]),
      rearThumb: probe(rear, -.043, .485, [shell]),
      rearFlat: probe(rear, .279, .485, [shell]),
    };
    const canvas = studio.canvas;
    const gl = canvas.getContext('webgl2');
    if (!gl || gl.isContextLost()) throw new Error('No live WebGL 2 context');
    window.drawKiln = (view, rotation = 0, intensity = 0) => {
      root.rotation.y = rotation;
      for (const mesh of [plug, bevel]) {
        mesh.material.emissive.set(mesh.userData.defaultTint);
        mesh.material.emissiveIntensity = intensity * mesh.userData.relativeEmission;
      }
      studio.render(view);
    };
    return {
      min: box.min.toArray(), max: box.max.toArray(), size: box.getSize(vertex).toArray(),
      triangles, meshTriangles, degenerate, channels, probes, matchingRimEdges, matchingPlugEdges,
      unmatchedShellEdges: unmatchedShellEdges.size,
      embeddedMask: [bevel.material.emissiveMap.image.width, bevel.material.emissiveMap.image.height],
      offState: [plug.material.emissive.getHex(), bevel.material.emissive.getHex()],
      renderer: gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info')?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER),
    };
  }, path);
  console.log(JSON.stringify({ chromium: browser.version(), ...report }, null, 2));
  assert.deepEqual(report.embeddedMask, [32, 1]);
  assert.deepEqual(report.offState, [0, 0]);
  assert.equal(report.degenerate, 0);
  assert.equal(report.unmatchedShellEdges, 0);
  assert.deepEqual(report.matchingRimEdges, { EyeWell_L: 32, EyeWell_R: 32, LampReflectBevel: 24, ExposedClayChip: 13 });
  assert.equal(report.matchingPlugEdges, 24);
  assert.ok(report.min[0] >= -.5 && report.min[1] === 0 && report.min[2] >= -.5 &&
    report.max[0] <= .5 && report.max[1] <= 1 && report.max[2] <= .5);
  assert.deepEqual(report.channels.Kiln.translation, [0, 0, 0]);
  assert.equal(report.channels.EyePivot_L.parent, 'Face');
  assert.equal(report.channels.EyePivot_R.parent, 'Face');
  assert.equal(report.channels.EyeLid_L.parent, 'Face');
  assert.equal(report.channels.EyeLid_R.parent, 'Face');
  assert.ok(report.channels.EyeLid_L.translation[1] > report.channels.EyeLid_R.translation[1]);
  assert.equal(report.channels.LampPlug.parent, 'Lamp');
  assert.equal(report.channels.LampReflectBevel.parent, 'Lamp');
  assert.deepEqual(report.channels.LampPlug.translation, [0, 0, -.035]);
  for (const [name, mesh] of Object.entries({
    leftEmptyWell: 'EyeWell_L', rightEmptyWell: 'EyeWell_R', leftBead: 'CeramicBead_L',
    rightBead: 'CeramicBead_R', rightLid: 'EyeLid_R', lampPlug: 'LampPlug',
    lampBevel: 'LampReflectBevel', lampAdjacentPorcelain: 'PorcelainShell', chip: 'ExposedClayChip',
  })) assert.equal(report.probes[name]?.[0], mesh, name);
  assert.ok(report.probes.rearThumb[1] - report.probes.rearFlat[1] > .035);
  assert.ok(report.probes.adjacentPorcelain[1] - report.probes.chip[1] > .010);
  const frames = {};
  for (const [label, view, rotation, intensity] of [
    ['front', 'front', 0, 0], ['studio', 'studio', 0, 0], ['inspect', 'inspect', 0, 0],
    ['rear', 'inspect', Math.PI, 0], ['lamp', 'studio', 0, .75],
  ]) {
    await page.evaluate(args => window.drawKiln(...args), [view, rotation, intensity]);
    frames[label] = await page.locator('canvas').screenshot();
  }
  assert.deepEqual(errors, []);
  assert.ok(!frames.studio.equals(frames.lamp), 'lamp must visibly change the frame');
  if (process.env.KILN_EVIDENCE === '1') {
    for (const [name, png] of Object.entries(frames)) {
      await writeFile(resolve(studio, 'evidence/CAR-010', `model-sweep-${name}.png`), png);
    }
  }
  console.log('PASS: embedded GLB, real WebGL render, mesh, channels and geometry probes');
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
