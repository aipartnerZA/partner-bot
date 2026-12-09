import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { BoxGeometry, BufferAttribute, Group, Mesh } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { runCharacterCheck } from '../tools/check-character.mjs';
import { validateGlb, validatePng } from '../tools/character-assets.mjs';
import { createBoundsSampler } from '../tools/character-bounds.mjs';

const studio = fileURLToPath(new URL('../', import.meta.url));
const executablePath = process.env.CHROMIUM_PATH;
let fixture;

before(async () => {
  fixture = await mkdtemp(`${studio}tests/.character-check-`);
  await Promise.all(['index.html', 'catalogue.js', 'preview.js', 'preview.css', 'studio.js']
    .map(file => cp(`${studio}${file}`, `${fixture}/${file}`)));
  for (const id of ['kiln', 'spool']) await mkdir(`${fixture}/projects/${id}/assets`, { recursive: true });
  await writeFile(`${fixture}/projects/spool/character.js`, 'export const createCharacter = null;');
});

after(async () => {
  if (fixture) await rm(fixture, { recursive: true, force: true });
});

function check(options = {}) {
  return runCharacterCheck('kiln', { root: fixture, executablePath, ...options });
}

function entry(source) {
  return writeFile(`${fixture}/projects/kiln/character.js`, source);
}

test('preflight rejects unknown and missing packages', async () => {
  await assert.rejects(runCharacterCheck('../kiln'), /Unknown character ID/);
  await assert.rejects(runCharacterCheck('cairn', { root: fixture }), /Missing project package: cairn/);
});

test('preflight rejects missing assets and a malformed disposable package', async () => {
  await assert.rejects(check(), /Missing project entry/);
  await entry('export const createCharacter = null;');
  await assert.rejects(check(), /Kiln is pending/);
  await entry('export async function createCharacter() { return {}; }');
  await assert.rejects(check(), /Missing GLB/);

  await writeFile(`${fixture}/projects/kiln/assets/kiln.glb`, 'not a GLB');
  const malformed = await check().then(() => assert.fail('Malformed GLB passed'), error => error);
  assert.match(malformed.message, /Invalid GLB: header/);
  console.log(`Disposable package verdict: ${malformed.message}`);
});

function fixtureBox() {
  return new BoxGeometry(.9, .9, .9).translate(0, .45, 0).toNonIndexed();
}

function glb(json = {}, position = fixtureBox().attributes.position.array, morph = new Float32Array(position.length)) {
  const normal = fixtureBox().attributes.normal.array;
  const bin = Buffer.concat([position, morph, normal].map(array =>
    Buffer.from(array.buffer, array.byteOffset, array.byteLength)));
  const data = Buffer.from(JSON.stringify({
    asset: { version: '2.0' }, scene: 0, scenes: [{ nodes: [0] }], nodes: [{ mesh: 0 }],
    meshes: [{ primitives: [{ attributes: { POSITION: 0, NORMAL: 2 }, targets: [{ POSITION: 1 }], material: 0 }] }],
    materials: [{
      // Leave headroom for warm and white emission under the studio's Neutral tone mapping.
      pbrMetallicRoughness: { baseColorFactor: [.10, .14, .20, 1], metallicFactor: 0, roughnessFactor: 1 },
      emissiveFactor: [.8, .3, .05], doubleSided: true,
    }],
    accessors: [
      { bufferView: 0, componentType: 5126, count: position.length / 3, type: 'VEC3', min: [-.45, 0, -.45], max: [.45, .9, .45] },
      { bufferView: 1, componentType: 5126, count: morph.length / 3, type: 'VEC3', min: [0, 0, 0], max: [0, Math.max(...morph), 0] },
      { bufferView: 2, componentType: 5126, count: normal.length / 3, type: 'VEC3' },
    ],
    buffers: [{ byteLength: bin.length }],
    bufferViews: [
      { buffer: 0, byteLength: position.byteLength },
      { buffer: 0, byteOffset: position.byteLength, byteLength: morph.byteLength },
      { buffer: 0, byteOffset: position.byteLength + morph.byteLength, byteLength: normal.byteLength },
    ],
    ...json,
  }));
  const pad = Buffer.alloc((4 - data.length % 4) % 4, 32);
  const prefix = Buffer.alloc(20);
  prefix.write('glTF');
  prefix.writeUInt32LE(2, 4);
  prefix.writeUInt32LE(prefix.length + data.length + pad.length + 8 + bin.length, 8);
  prefix.writeUInt32LE(data.length + pad.length, 12);
  prefix.write('JSON', 16);
  const binHeader = Buffer.alloc(8);
  binHeader.writeUInt32LE(bin.length);
  binHeader.writeUInt32LE(0x004e4942, 4);
  return Buffer.concat([prefix, data, pad, binHeader, bin]);
}

// Two 2×2 RGB PNGs with real compressed pixel data. Browser decoding checks their content.
function png(rgb) {
  const images = {
    '603020905040': 'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEUlEQVR4nGNIMFCYEODAAKEAGT4Doav7q74AAAAASUVORK5CYII=',
    '000000ffffff': 'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEklEQVR4nGNgYGD4//8/A4QCACDtBftat3keAAAAAElFTkSuQmCC',
    '000000ff0000': 'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEUlEQVR4nGNgYGD4zwAGQAoADQEB/0ktqcIAAAAASUVORK5CYII=',
  };
  return Buffer.from(images[rgb], 'base64');
}

test('checks GLB framing, embedded resources and PNG chunk integrity', async () => {
  const model = glb();
  assert.doesNotThrow(() => validateGlb(model));
  const parsed = await new GLTFLoader().parseAsync(Uint8Array.from(model).buffer, '');
  const mesh = parsed.scene.children[0];
  assert.equal(mesh.geometry.attributes.position.count, 36);
  assert.equal(mesh.geometry.attributes.normal.count, 36);
  assert.equal(mesh.morphTargetInfluences.length, 1);
  assert.equal(mesh.material.metalness, 0);
  assert.deepEqual(mesh.material.color.toArray(), [.10, .14, .20]);
  assert.throws(() => validateGlb(glb().subarray(0, -1)), /Invalid GLB: header/);
  for (const uri of ['https://example.invalid/texture.png', './texture.png', 'data:image/png;base64,AAAA']) {
    assert.throws(() => validateGlb(glb({ images: [{ uri }] })), /embedded/);
  }
  const portrait = png('603020905040');
  assert.deepEqual(validatePng(portrait, 'portrait.png'), { width: 2, height: 2 });
  const corrupt = Buffer.from(portrait);
  corrupt[47] ^= 1;
  assert.throws(() => validatePng(corrupt, 'portrait.png'), /CRC/);
  assert.throws(() => validatePng(portrait.subarray(0, -5), 'portrait.png'), /Invalid PNG/);
});

test('vertex sampler rejects moved parts and morphs that fit at rest', () => {
  const geometry = fixtureBox();
  const positions = geometry.attributes.position;
  const delta = new Float32Array(positions.array.length);
  const top = positions.array.findIndex((value, index) => index % 3 === 1 && value > .89);
  delta[top] = .2;
  geometry.morphAttributes.position = [new BufferAttribute(delta, 3)];
  geometry.morphTargetsRelative = true;
  const root = new Group();
  const mesh = new Mesh(geometry);
  root.add(mesh);
  const bounds = createBoundsSampler();
  bounds.sample(root, 'rest', true);
  mesh.position.x = .1;
  assert.throws(() => bounds.sample(root, 'translated'), /animated vertex.*outside.*cube/);
  mesh.position.x = 0;
  mesh.morphTargetInfluences[0] = 1;
  assert.throws(() => bounds.sample(root, 'morphed'), /animated vertex.*outside.*cube/);
  mesh.morphTargetInfluences[0] = .25;
  assert.ok(bounds.sample(root, 'valid morph') > .049);
  assert.equal(bounds.report().samples, 2);
});

const factory = `
  import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
  export async function createCharacter() {
    const { scene: root } = await new GLTFLoader().loadAsync(new URL('./assets/kiln.glb', import.meta.url).href);
    const mesh = root.children[0];
    const material = mesh.material;
    const defaultTint = material.emissive.clone();
    let blink = 0, ack = 0, started = -10, kind;
    return { root, update(frame) {
      if (frame.resumed || frame.reducedMotion) {
        blink = frame.blinkRevision; ack = frame.acknowledgeRevision; started = -10;
      } else if (blink !== frame.blinkRevision || ack !== frame.acknowledgeRevision) {
        if (frame.elapsedSeconds - started > .5) {
          started = frame.elapsedSeconds; kind = blink !== frame.blinkRevision ? 'blink' : 'ack';
        }
        blink = frame.blinkRevision; ack = frame.acknowledgeRevision;
      }
      const t = frame.elapsedSeconds - started;
      const gesture = t >= 0 && t < .5 ? Math.sin(t / .5 * Math.PI) : 0;
      mesh.position.set(.015 * frame.gaze.x, 0, 0);
      mesh.rotation.y = .04 * frame.gaze.x;
      mesh.scale.y = 1 - gesture * (kind === 'blink' ? .16 : .28) + .04 * frame.gaze.y;
      mesh.morphTargetInfluences[0] = gesture;
      material.emissiveIntensity = .75 * (frame.reducedMotion ? frame.lamp.steadyEquivalent : frame.lamp.intensity);
      if (frame.lamp.tint === undefined) material.emissive.copy(defaultTint);
      else material.emissive.set(frame.lamp.tint);
    }, dispose() {
      mesh.geometry.dispose();
      material.dispose();
    }};
  }
`;

async function buildFixture({ model = glb(), mask = png('000000ffffff'), source = factory } = {}) {
  const project = `${fixture}/projects/kiln`;
  await entry(source);
  await writeFile(`${project}/assets/kiln.glb`, model);
  await writeFile(`${project}/assets/portrait.png`, png('603020905040'));
  await writeFile(`${project}/assets/lamp-mask.png`, mask);
  await writeFile(`${project}/README.md`, '# Fixture\nProvenance and licence: generated test data.\nExport: run character-check.test.mjs.\n');
  await mkdir(`${project}/art`, { recursive: true });
  await writeFile(`${project}/art/source.txt`, 'Generated from test geometry.');
}

test('the disposable GLB renders and remounts in the real preview and emits review evidence', { timeout: 90000 }, async () => {
  await buildFixture();
  const result = await check({ evidenceRoot: `${fixture}/evidence` });
  assert.equal(result.preview.switchedBack, true);
  assert.ok(result.preview.foregroundPixels > 100);
  assert.ok(result.frames.bounds.samples > 100);
  assert.ok(result.frames.performance.front.triangles > 0);
  assert.equal(result.frames.isolation, true);
  const files = await readdir(result.evidenceDir);
  for (const name of ['report.json', 'front.png', 'studio.png', 'inspection.png', 'maximum-gesture.png',
    'portrait-32-half.png', 'portrait-64-off.png', 'portrait-256-peak.png', 'neutral-white-midpoint.png', 'greyscale-peak.png']) {
    assert.ok(files.includes(name), name);
  }
  assert.match(await readFile(`${result.evidenceDir}/report.json`, 'utf8'), /visual review/i);
});

test('fails a decoded colour mask, invalid factory result, and an animated morph escaping the cube', { timeout: 90000 }, async () => {
  await buildFixture({ source: 'export const createCharacter = 42;' });
  await assert.rejects(check(), /createCharacter export must be an async factory/);
  await buildFixture({ mask: png('000000ff0000') });
  await assert.rejects(check(), /mask.*greyscale/i);
  await buildFixture({ source: 'export async function createCharacter() { return {}; }' });
  await assert.rejects(check(), /Factory must return/);
  const position = fixtureBox().attributes.position.array;
  const morph = new Float32Array(position.length);
  morph[position.findIndex((value, index) => index % 3 === 1 && value > .89)] = .45;
  await buildFixture({ model: glb({}, position, morph) });
  await assert.rejects(check(), /blink at .*animated vertex.*outside the unit cube/i);
});
