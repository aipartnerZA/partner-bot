import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, realpath, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from 'playwright';
import { catalogue } from '../catalogue.js';
import { artSources, localFile, localPath, packageFile, validateGlb, validatePng } from './character-assets.mjs';

const studioRoot = fileURLToPath(new URL('..', import.meta.url));
const browserTools = new Map([
  ['/__character-check.mjs', 'character-browser.mjs'],
  ['/__character-bounds.mjs', 'character-bounds.mjs'],
]);
const chromiumArgs = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'];
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.glb': 'model/gltf-binary', '.png': 'image/png', '.json': 'application/json',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.wasm': 'application/wasm' };
const previewFiles = new Set(['/index.html', '/preview.js', '/preview.css', '/catalogue.js', '/studio.js']);
const otherPaths = /^\/(?:projects\/[a-z0-9-]+|node_modules\/three)\/(?:[\w.-]+\/)*[\w.-]+$/;

async function serve(root) {
  const dependencies = await realpath(`${studioRoot}/node_modules/three`);
  const html = (await localFile(root, `${root}/index.html`)).toString();
  const importMap = html.match(/<script type="importmap">([\s\S]*?)<\/script>/)?.[0];
  if (!importMap) throw new Error('Preview import map is missing');
  const server = createServer(async (request, response) => {
    try {
      const path = new URL(request.url, 'http://localhost').pathname;
      if (request.method !== 'GET') throw new Error('Unsupported method');
      if (path === '/__character-check.html') {
        response.writeHead(200, { 'Content-Type': mime['.html'] });
        response.end(`<!doctype html><meta charset="utf-8"><link rel="icon" href="data:,">${importMap}<body></body>`);
        return;
      }
      let bytes;
      if (browserTools.has(path)) {
        bytes = await localFile(fileURLToPath(new URL('./', import.meta.url)),
          fileURLToPath(new URL(browserTools.get(path), import.meta.url)));
      } else {
        if (!previewFiles.has(path) && !otherPaths.test(path)) throw new Error('File not served');
        const type = mime[extname(path)];
        if (!type) throw new Error('Unsupported file type');
        const inThree = path.startsWith('/node_modules/three/');
        const directory = inThree ? dependencies : root;
        const name = inThree ? path.slice('/node_modules/three'.length) : path;
        bytes = await localFile(directory, `${directory}${name}`);
      }
      response.writeHead(200, { 'Content-Type': mime[extname(path)], 'Cache-Control': 'no-store' });
      response.end(bytes);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  return { base: `http://127.0.0.1:${server.address().port}`, close: () => new Promise(resolve => server.close(resolve)) };
}

async function probeExport(page, entry, displayName) {
  const kind = await page.evaluate(async path => {
    const { createCharacter } = await import(path);
    if (createCharacter === null) return 'pending';
    return Object.prototype.toString.call(createCharacter);
  }, entry);
  if (kind === 'pending') throw new Error(`${displayName} is pending (createCharacter = null)`);
  if (kind !== '[object AsyncFunction]') throw new Error('createCharacter export must be an async factory');
}

async function browserStage(label, run, timeout = 15000) {
  let timer;
  try {
    return await Promise.race([
      run(),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(`${label} timed out after ${timeout / 1000}s`)), timeout);
      }),
    ]);
  } finally { clearTimeout(timer); }
}

async function assertPreviewState(page, name, allowed) {
  await page.waitForFunction(({ name, allowed }) => {
    const status = document.querySelector('#status');
    return status?.textContent.startsWith(`${name} · `) && [...allowed, 'error'].includes(status.dataset.state);
  }, { name, allowed }, { timeout: 10000 });
  const status = page.locator('#status');
  const state = await status.getAttribute('data-state');
  if (allowed.includes(state)) return state;
  throw new Error(`Preview failed: ${await status.innerText()}`);
}

async function previewFrame(page) {
  const canvas = page.locator('#viewport canvas');
  const webgl = await canvas.evaluate(element => {
    const gl = element.getContext('webgl2');
    return gl && !gl.isContextLost() && gl.drawingBufferWidth >= 256 && gl.drawingBufferHeight >= 256;
  });
  if (!webgl) throw new Error('Preview has missing, lost or undersized WebGL 2 output');
  const png = await canvas.screenshot();
  const pixels = await page.evaluate(async base64 => {
    const { imagePixels, foregroundPixels } = await import('/__character-check.mjs');
    return foregroundPixels(await imagePixels(`data:image/png;base64,${base64}`));
  }, png.toString('base64'));
  if (pixels < 100) throw new Error('Preview frame has no visible character pixels');
  return { png, pixels };
}

async function checkPreview(page, base, target, modelPath, model) {
  const switchTo = catalogue.find(entry => entry.id !== target.id);
  const modelBodies = [];
  page.on('response', response => {
    if (response.url() === base + modelPath && response.ok()) {
      // Start reading at receipt; DevTools may discard the body during later WebGL work.
      modelBodies.push(response.body().catch(error => error));
    }
  });
  await page.goto(`${base}/index.html`, { waitUntil: 'domcontentloaded' });
  const picker = page.locator('#character');
  if (target.id !== catalogue[0].id) await picker.selectOption(target.id);
  await assertPreviewState(page, target.name, ['ready']);
  if (modelBodies.length === 0) throw new Error('Preview did not fetch the required local GLB');
  const served = await modelBodies[0];
  if (served instanceof Error) throw served;
  if (!served.equals(model)) throw new Error('Preview GLB did not match the validated file');
  const first = await previewFrame(page);

  await picker.selectOption(switchTo.id);
  const otherState = await assertPreviewState(page, switchTo.name, ['pending', 'ready']);
  if (otherState === 'pending' && await page.locator('#viewport canvas').isVisible()) {
    throw new Error('Preview kept stale character pixels after switching to a pending entry');
  }
  if (otherState === 'ready') await previewFrame(page);
  await picker.selectOption(target.id);
  await assertPreviewState(page, target.name, ['ready']);
  const remount = await previewFrame(page);
  return { first, remount, switchedVia: { id: switchTo.id, state: otherState }, switchedBack: true };
}

function watchLocalRequests(context, base) {
  const errors = [];
  context.on('page', page => {
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  });
  return {
    errors,
    async install() {
      await context.route('**/*', async route => {
        const { protocol, origin } = new URL(route.request().url());
        if (origin === base || protocol === 'blob:' || protocol === 'data:') return route.continue();
        errors.push(`Non-local resource requested: ${route.request().url()}`);
        return route.abort();
      });
      await context.routeWebSocket('**/*', async socket => {
        errors.push('Unexpected WebSocket in character package');
        await socket.close();
      });
    },
  };
}

async function saveEvidence(evidenceRoot, id, report, images, provenance) {
  await mkdir(evidenceRoot, { recursive: true });
  const directory = await mkdtemp(`${evidenceRoot}/${id}-`);
  for (const [name, bytes] of Object.entries(images)) await writeFile(`${directory}/${name}.png`, bytes);
  await writeFile(`${directory}/source-provenance.md`, provenance);
  // Write the machine verdict last so an interrupted capture cannot leave a successful report.
  await writeFile(`${directory}/report.json`, JSON.stringify(report, null, 2) + '\n');
  return directory;
}

export async function runCharacterCheck(id, {
  root = studioRoot, evidenceRoot, executablePath = process.env.CHROMIUM_PATH, onPass = () => {},
} = {}) {
  const target = catalogue.find(entry => entry.id === id);
  if (!target) throw new Error('Unknown character ID. Choose one ID from the studio catalogue.');
  root = await realpath(root);
  const project = await localPath(root, `${root}/projects/${id}`).catch(error => {
    if (error.code === 'ENOENT') throw new Error(`Missing project package: ${id}`);
    throw error;
  });
  const projectUrl = `/projects/${id}`;
  const entry = await packageFile(project, 'character.js', 'project entry');

  // Recognise the repository's canonical pending sentinel without executing any package code in Node.
  // Other forms of a pending export are still rejected by probeExport in the browser.
  if (/^(?:\s|\/\/[^\r\n]*(?:\r?\n|$))*export\s+const\s+createCharacter\s*=\s*null\s*;?\s*$/.test(entry.toString())) {
    throw new Error(`${target.name} is pending (createCharacter = null)`);
  }
  const modelName = `assets/${id}.glb`;
  const model = await packageFile(project, modelName, 'GLB');
  validateGlb(model);
  const portrait = await packageFile(project, 'assets/portrait.png', 'portrait');
  const mask = await packageFile(project, 'assets/lamp-mask.png', 'lamp mask');
  const size = validatePng(portrait, 'portrait.png');
  const maskSize = validatePng(mask, 'lamp-mask.png');
  if (size.width !== maskSize.width || size.height !== maskSize.height) {
    throw new Error('Portrait and lamp mask must have exactly the same dimensions');
  }
  const provenance = await packageFile(project, 'README.md', 'project export and provenance README');
  if (!provenance.toString().trim()) throw new Error('Empty project export and provenance README');
  const sources = await artSources(project);
  onPass('embedded GLB, PNG framing, and source package files');

  const server = await serve(root).catch(error => {
    throw new Error(`Browser gate blocked while starting the loopback preview: ${error.message}`, { cause: error });
  });
  let browser;
  try {
    browser = await chromium.launch({ executablePath, args: chromiumArgs, timeout: 10000 });
    const context = await browser.newContext({ viewport: { width: 1200, height: 900 },
      deviceScaleFactor: 1, reducedMotion: 'no-preference', serviceWorkers: 'block' });
    const monitor = watchLocalRequests(context, server.base);
    await monitor.install();
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    await page.goto(`${server.base}/__character-check.html`);
    await browserStage('Factory import', () => probeExport(page, `${projectUrl}/character.js`, target.name));
    onPass('local async factory export');

    const assets = await browserStage('Asset decoding and clip sampling', () => page.evaluate(async ({ projectUrl, modelName }) => {
      const { checkDecodedAssets } = await import('/__character-check.mjs');
      return checkDecodedAssets(projectUrl, modelName);
    }, { projectUrl, modelName }), 45000);
    onPass('browser-decoded GLB, portrait and registered greyscale mask');

    const previewPage = await context.newPage();
    const preview = await browserStage('Preview render and switching', () =>
      checkPreview(previewPage, server.base, target, `${projectUrl}/${modelName}`, model), 45000);
    onPass('visible real-GLB preview frames and picker remount');
    await previewPage.close();

    const frames = await browserStage('Frame, state and evidence capture', () => page.evaluate(async id => {
      const { checkFrames } = await import('/__character-check.mjs');
      return checkFrames(id);
    }, id), 90000);
    if (monitor.errors.length > 0) throw new Error(`Browser errors: ${monitor.errors.join(' | ')}`);
    const { images, ...frameReport } = frames;
    onPass('sampled animation, light, reduced-motion, resume and two-instance checks');

    const command = `npm --prefix characters run check:character -- ${id}`;
    const report = {
      id, verdict: 'machine checks passed; Wes visual review required', executedAt: new Date().toISOString(),
      command, tools: { node: process.version, browser: browser.version(), chromiumArgs }, assets, sources,
      sha256: Object.fromEntries(Object.entries({ 'character.js': entry, [modelName]: model,
        'assets/portrait.png': portrait, 'assets/lamp-mask.png': mask, 'README.md': provenance })
        .map(([name, data]) => [name, createHash('sha256').update(data).digest('hex')])),
      preview: { foregroundPixels: preview.first.pixels, remountForegroundPixels: preview.remount.pixels,
        switchedVia: preview.switchedVia, switchedBack: preview.switchedBack },
      frames: frameReport,
      review: 'Check recognisability, art fidelity, registration, lamp shaping, motion, and export/licence claims in source-provenance.md.',
    };
    const checkpoint = `CAR-${String((catalogue.indexOf(target) + 1) * 10).padStart(3, '0')}`;
    const directory = await saveEvidence(evidenceRoot ?? `${root}/evidence/${checkpoint}`, id, report, {
      ...Object.fromEntries(Object.entries(images).map(([name, data]) => [name, Buffer.from(data.split(',')[1], 'base64')])),
      'preview-first': preview.first.png, 'preview-remount': preview.remount.png,
    }, provenance);
    return { ...report, evidenceDir: directory };
  } finally {
    try { await browser?.close(); }
    finally { await server.close(); }
  }
}

async function main() {
  const ids = process.argv.slice(2);
  let lastCheck;
  try {
    if (ids.length !== 1) throw new Error('Usage: npm --prefix characters run check:character -- <id>');
    const result = await runCharacterCheck(ids[0], { onPass: stage => { lastCheck = stage; console.log(`PASS ${stage}`); } });
    console.log(`PASS ${result.id} machine gate. Evidence: ${resolve(result.evidenceDir)}. Wes visual review required.`);
  } catch (error) {
    console.error(`FAIL ${ids[0] ?? 'character'}: ${error.message.split('\n')[0]}`);
    console.error(`NOT RUN or incomplete: remaining mandatory checks and evidence after ${lastCheck ?? 'preflight'} (including browser render and state evidence if not reached).`);
    process.exitCode = 1;
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) await main();
