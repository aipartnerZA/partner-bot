import { mkdir, writeFile } from 'node:fs/promises';
import { deflateSync } from 'node:zlib';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { buildKiln } from './kiln-model.mjs';

// GLTFExporter uses browser image APIs for its single generated RGBA depth ramp.
function pngChunk(type, data) {
  const payload = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  let crc = -1;
  for (const byte of payload) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  const chunk = Buffer.alloc(payload.length + 8);
  chunk.writeUInt32BE(data.length);
  payload.copy(chunk, 4);
  chunk.writeUInt32BE((crc ^ -1) >>> 0, payload.length + 4);
  return chunk;
}
globalThis.ImageData = class {
  constructor(data, width, height) {
    Object.assign(this, { data, width, height });
  }
};
globalThis.OffscreenCanvas = class {
  getContext() {
    return { putImageData: image => { this.image = image; } };
  }

  async convertToBlob({ type }) {
    if (type !== 'image/png') throw new Error(`Unexpected Kiln texture type: ${type}`);
    const { data, width, height } = this.image;
    const header = Buffer.alloc(13);
    header.writeUInt32BE(width, 0);
    header.writeUInt32BE(height, 4);
    header.set([8, 6], 8); // Eight bits per channel, RGBA.
    const pixels = Buffer.alloc((width * 4 + 1) * height);
    for (let y = 0; y < height; y++) pixels.set(data.subarray(y * width * 4, (y + 1) * width * 4), y * (width * 4 + 1) + 1);
    const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
    return new Blob([signature, pngChunk('IHDR', header), pngChunk('IDAT', deflateSync(pixels)),
      pngChunk('IEND', Buffer.alloc(0))], { type });
  }
};
globalThis.FileReader = class {
  readAsArrayBuffer(blob) {
    blob.arrayBuffer().then(buffer => {
      this.result = buffer;
      this.onloadend();
    });
  }
};

const kiln = buildKiln();
const bytes = await new GLTFExporter().parseAsync(kiln, { binary: true, trs: true });
const directory = new URL('../assets/', import.meta.url);
await mkdir(directory, { recursive: true });
await writeFile(new URL('kiln.glb', directory), Buffer.from(bytes));
console.log(`Exported assets/kiln.glb (${bytes.byteLength} bytes)`);
