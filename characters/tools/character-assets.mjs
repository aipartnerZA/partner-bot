import { readFile, readdir, realpath, stat } from 'node:fs/promises';
import { isAbsolute, relative, sep } from 'node:path';

export async function localPath(root, file) {
  const resolved = await realpath(file);
  const path = relative(root, resolved);
  if (path === '..' || path.startsWith(`..${sep}`) || isAbsolute(path)) {
    throw new Error('Asset path leaves its local directory');
  }
  return resolved;
}

export async function localFile(root, file) {
  const resolved = await localPath(root, file);
  if (!(await stat(resolved)).isFile()) throw new Error('Expected a regular file');
  return readFile(resolved);
}

export async function packageFile(project, path, label) {
  try {
    return await localFile(project, `${project}/${path}`);
  } catch (error) {
    if (error.code === 'ENOENT') throw new Error(`Missing ${label}: ${path}`);
    throw new Error(`Invalid ${label}: ${path} (${error.message})`);
  }
}

export async function artSources(project) {
  const art = await localPath(project, `${project}/art`).catch(error => {
    throw new Error(error.code === 'ENOENT' ? 'Missing editable art/ sources' : `Invalid art/ sources: ${error.message}`);
  });
  const files = [];
  async function visit(directory) {
    for (const entry of await readdir(directory, { withFileTypes: true })) {
      const path = `${directory}/${entry.name}`;
      if (entry.isDirectory()) await visit(path);
      else if (entry.isFile() && !entry.name.startsWith('.') && (await stat(path)).size > 0) {
        files.push(relative(project, path).split(sep).join('/'));
      }
    }
  }
  await visit(art);
  if (files.length === 0) throw new Error('Missing editable art/ sources');
  return files.sort();
}

function check(condition, message) {
  if (!condition) throw new Error(message);
}

const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);

function checkEmbedded(value) {
  if (!value || typeof value !== 'object') return;
  check(!Object.hasOwn(value, 'uri'), 'Invalid GLB: resources must be embedded in the BIN chunk (no URI)');
  for (const [key, child] of Object.entries(value)) {
    if (key !== 'extras') checkEmbedded(child);
  }
}

export function validateGlb(bytes) {
  check(bytes.length >= 28 && bytes.toString('ascii', 0, 4) === 'glTF' &&
    bytes.readUInt32LE(4) === 2 && bytes.readUInt32LE(8) === bytes.length, 'Invalid GLB: header, version or length');
  const chunks = [];
  for (let offset = 12; offset < bytes.length;) {
    check(offset + 8 <= bytes.length, 'Invalid GLB: truncated chunk header');
    const size = bytes.readUInt32LE(offset);
    const type = bytes.readUInt32LE(offset + 4);
    check(size % 4 === 0 && size <= bytes.length - offset - 8, 'Invalid GLB: chunk length or alignment');
    chunks.push({ type, data: bytes.subarray(offset + 8, offset + 8 + size) });
    offset += 8 + size;
  }
  const [jsonChunk, binChunk] = chunks;
  check(jsonChunk.type === 0x4e4f534a && binChunk?.type === 0x004e4942 &&
    chunks.slice(2).every(({ type }) => ![0x4e4f534a, 0x004e4942].includes(type)),
  'Invalid GLB: expected one JSON chunk and one embedded BIN chunk');
  let gltf;
  try { gltf = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(jsonChunk.data)); }
  catch { throw new Error('Invalid GLB: malformed UTF-8 JSON chunk'); }

  check(isObject(gltf) && gltf.asset?.version === '2.0', 'Invalid GLB: expected a glTF 2.0 asset');
  checkEmbedded(gltf);
  const { buffers, bufferViews, images = [], scenes, scene = 0 } = gltf;
  check(Array.isArray(buffers) && buffers.length === 1 && isObject(buffers[0]),
    'Invalid GLB: expected one embedded buffer');
  const bufferLength = buffers[0].byteLength;
  check(Number.isInteger(bufferLength) && bufferLength > 0 &&
    bufferLength <= binChunk.data.length && binChunk.data.length - bufferLength <= 3,
  'Invalid GLB: embedded buffer length disagrees with BIN chunk');
  check(Array.isArray(bufferViews) && bufferViews.length > 0, 'Invalid GLB: missing buffer views');
  for (const view of bufferViews) {
    const offset = view?.byteOffset ?? 0;
    check(view?.buffer === 0 && Number.isInteger(offset) && offset >= 0 &&
      Number.isInteger(view.byteLength) && view.byteLength > 0 && offset + view.byteLength <= bufferLength,
    'Invalid GLB: buffer view lies outside the embedded buffer');
  }
  check(Array.isArray(images) && images.every(image => Number.isInteger(image?.bufferView) &&
    bufferViews[image.bufferView] && typeof image.mimeType === 'string'),
  'Invalid GLB: images need embedded buffer views and MIME types');
  check(Array.isArray(scenes) && Number.isInteger(scene) && isObject(scenes[scene]) &&
    Array.isArray(scenes[scene].nodes) && scenes[scene].nodes.length > 0,
  'Invalid GLB: missing default scene with nodes');
  return gltf;
}

const crcTable = Uint32Array.from({ length: 256 }, (_, byte) => {
  for (let bit = 0; bit < 8; bit++) byte = (byte >>> 1) ^ (byte & 1 ? 0xedb88320 : 0);
  return byte;
});
const pngSignature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);

export function validatePng(bytes, label) {
  const require = (condition, message) => check(condition, `Invalid PNG ${label}: ${message}`);
  require(bytes.subarray(0, 8).equals(pngSignature), 'signature');
  let dimensions;
  let imageData = false;
  for (let offset = 8; offset < bytes.length;) {
    require(offset + 12 <= bytes.length, 'truncated chunk');
    const length = bytes.readUInt32BE(offset);
    require(length <= bytes.length - offset - 12, 'truncated chunk data');
    const end = offset + 8 + length;
    const type = bytes.toString('latin1', offset + 4, offset + 8);
    require(/^[A-Za-z]{4}$/.test(type), 'chunk type');
    let crc = 0xffffffff;
    for (let index = offset + 4; index < end; index++) crc = (crc >>> 8) ^ crcTable[(crc ^ bytes[index]) & 255];
    require(((~crc) >>> 0) === bytes.readUInt32BE(end), `CRC mismatch in ${type}`);
    if (!dimensions) require(type === 'IHDR', 'missing first IHDR chunk');
    if (type === 'IHDR') {
      require(!dimensions && length === 13, 'invalid IHDR chunk');
      const width = bytes.readUInt32BE(offset + 8);
      const height = bytes.readUInt32BE(offset + 12);
      require(width > 0 && height > 0 && width * height <= 16_777_216, 'unsupported image dimensions');
      dimensions = { width, height };
    }
    if (type === 'IDAT' && length > 0) imageData = true;
    if (type === 'IEND') {
      require(imageData && length === 0 && end + 4 === bytes.length, 'incomplete image or trailing data');
      return dimensions;
    }
    offset = end + 4;
  }
  throw new Error(`Invalid PNG ${label}: missing IEND chunk`);
}
