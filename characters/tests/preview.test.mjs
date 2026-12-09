import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { readFile, readdir } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { after, before, test } from 'node:test';
import { chromium } from 'playwright';

const root = fileURLToPath(new URL('../', import.meta.url));
const names = ['Kiln', 'Spool', 'Pleat', 'Brine', 'Selvedge', 'Tally', 'Rook', 'Orrery', 'Sorrel', 'Cairn'];
const ids = names.map(name => name.toLowerCase());
let base, browser, server;

before(async () => {
  server = spawn('python3', ['-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', root], { stdio: ['ignore', 'pipe', 'ignore'] });
  const [address] = await once(server.stdout, 'data', { signal: AbortSignal.timeout(5000) });
  const port = /port (\d+)/.exec(address.toString())?.[1];
  assert.ok(port, 'Preview test server must advertise a port');
  base = `http://127.0.0.1:${port}`;
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
});

after(async () => {
  try { await browser?.close(); }
  finally { server?.kill(); }
});

async function state(page, expected) {
  await page.waitForFunction(value => document.querySelector('#status')?.dataset.state === value, expected, { timeout: 5000 });
}

const fixture = `
  import { BoxGeometry, Mesh, MeshStandardMaterial } from 'three';
  export async function createCharacter() {
    const root = new Mesh(new BoxGeometry(.9,.9,.9), new MeshStandardMaterial({color:0xc9966d}));
    root.position.y = .45;
    return {root, update(frame) {
      window.testFrame = frame;
      root.rotation.y = frame.gaze.x * .2;
      root.material.emissiveIntensity = frame.lamp.intensity;
    }, dispose() {
      window.testDisposed = (window.testDisposed || 0) + 1;
      root.geometry.dispose(); root.material.dispose();
    }};
  }
`;

// Disposable browser fixtures preserve test expectations as real projects land.
async function stubEntries(page, special = {}) {
  await page.route('**/projects/*/character.js', route => {
    const id = new URL(route.request().url()).pathname.split('/')[2];
    return route.fulfill({ contentType: 'text/javascript', body: special[id] ?? 'export const createCharacter = null;' });
  });
}

test('the roster matches the ten design sheets and entry files', async () => {
  const { catalogue } = await import('../catalogue.js');
  assert.deepEqual(catalogue.map(entry => entry.id), ids);
  assert.deepEqual(catalogue.map(entry => entry.name), names);
  assert.deepEqual((await readdir(`${root}/projects`)).sort(), [...ids].sort());
  for (const [index, id] of ids.entries()) {
    const spec = await readFile(`${root}/projects/${id}/SPEC.md`, 'utf8');
    assert.ok(spec.startsWith(`# ${String(index + 1).padStart(2, '0')} · ${names[index]}\n`));
    await readFile(`${root}/projects/${id}/character.js`, 'utf8');
  }
});

test('switches all ten entries with a clear pending state and no overflow', async () => {
  const page = await browser.newPage({ viewport: { width: 390, height: 800 } });
  try {
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await stubEntries(page);
    await page.goto(`${base}/index.html`);
    await state(page, 'pending');
    const picker = page.getByLabel('Character', { exact: true });
    assert.deepEqual(await picker.locator('option').allTextContents(), names);
    for (const [index, id] of ids.entries()) {
      await picker.selectOption(id);
      await state(page, 'pending');
      assert.match(await page.locator('#status').innerText(), new RegExp(`${names[index]}.*not built yet`, 'i'));
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
});

test('renders a module locally, drives gestures and light, and recovers from a bad entry', async () => {
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 } });
  try {
    const errors = [];
    const offOrigin = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => { if (!request.url().startsWith(base)) offOrigin.push(request.url()); });
    await stubEntries(page, { kiln: fixture, spool: 'throw new Error("test load failure");', pleat: fixture });
    await page.goto(`${base}/index.html`);
    await state(page, 'ready');
    const canvas = page.locator('canvas');
    const box = await canvas.boundingBox();
    assert.ok(box.width > 256 && box.height > 256);
    assert.ok(await canvas.evaluate(element => element.getContext('webgl2') && !element.getContext('webgl2').isContextLost()));
    await page.getByLabel('Lamp intensity').focus();
    await page.getByLabel('Lamp intensity').press('End');
    await page.waitForFunction(() => window.testFrame?.lamp.intensity === 1);
    await page.getByRole('button', { name: 'Blink', exact: true }).click();
    await page.waitForFunction(() => window.testFrame?.blinkRevision === 1);
    await page.getByRole('button', { name: 'Acknowledge' }).click();
    await page.waitForFunction(() => window.testFrame?.acknowledgeRevision === 1);
    await page.getByLabel('Gaze').selectOption('right');
    await page.waitForFunction(() => window.testFrame?.gaze.x === 1);
    await page.getByRole('button', { name: 'Test pulse' }).click();
    await page.waitForFunction(() => window.testFrame?.lamp.intensity > 0 && window.testFrame?.lamp.intensity < 1);
    await page.getByLabel('Reduced motion').check();
    await page.waitForFunction(() => window.testFrame?.reducedMotion && window.testFrame.lamp.intensity === 1);
    await page.getByLabel('Character', { exact: true }).selectOption('spool');
    await state(page, 'error');
    assert.equal(await page.evaluate(() => window.testDisposed), 1);
    assert.equal(await canvas.isVisible(), false, 'Do not show the previous render for a broken character');
    await page.getByLabel('Character', { exact: true }).selectOption('pleat');
    await state(page, 'ready');
    assert.equal(await page.locator('canvas').count(), 1);
    assert.deepEqual(offOrigin, []);
    assert.deepEqual(errors, []);
    if (process.env.PREVIEW_SCREENSHOT) await page.screenshot({ path: process.env.PREVIEW_SCREENSHOT });
  } finally { await page.close(); }
});

test('opening the file directly shows the local-server instruction', async () => {
  const page = await browser.newPage();
  try {
    await page.goto(pathToFileURL(`${root}/index.html`).href);
    assert.equal(await page.getByText('file://', { exact: true }).isVisible(), true);
    assert.equal(await page.getByLabel('Character', { exact: true }).isEnabled(), false);
  } finally { await page.close(); }
});
