// Review the exact staged release and gallery CSP without changing Wes's login.
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile, readdir, realpath } from 'node:fs/promises';
import { extname, resolve, sep } from 'node:path';
import { chromium } from 'playwright';
import { catalogue } from '../catalogue.js';

const root = await realpath(process.argv[2]);
const pathPrefix = '/bot/gallery/';
const config = await readFile(new URL('../../deploy/nginx-character-gallery.conf', import.meta.url), 'utf8');
const csp = config.match(/add_header Content-Security-Policy "([^\"]+)"/)?.[1];
assert.ok(csp);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png' };
const model = 'projects/kiln/assets/kiln.glb';
const server = createServer(async (req, res) => {
  try {
    assert.ok(req.url.startsWith(pathPrefix));
    const path = await realpath(resolve(root, req.url.slice(pathPrefix.length) || 'index.html'));
    assert.ok(path.startsWith(root + sep));
    const bytes = await readFile(path);
    res.writeHead(200, { 'Content-Type': types[extname(path)] || 'application/octet-stream',
      'Content-Security-Policy': csp, 'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store' });
    res.end(bytes);
  } catch { res.writeHead(404).end(); }
});
await new Promise((done, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', done); });
let browser;
try {
  const files = await readdir(root, { recursive: true, withFileTypes: true });
  const regular = files.filter(item => !item.isDirectory());
  assert.ok(regular.every(item => item.isFile()));
  for (const { name, parentPath } of regular) {
    const subpath = `${parentPath}/${name}`.slice(root.length + 1);
    assert.ok(!/(^|\/)(art|tests|tools|evidence|playwright)(\/|$)|\.md$/.test(subpath), subpath);
    assert.ok((await readFile(resolve(root, subpath))).equals(await readFile(new URL(`../${subpath}`, import.meta.url))), subpath);
  }
  console.log(`${regular.length} installed files match the source; no design, tests, tools or editable art.`);
  const base = `http://127.0.0.1:${server.address().port}${pathPrefix}`;
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || '/usr/local/bin/chromium',
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const width of [390, 1360]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    const errors = [], loaded = new Set();
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    page.on('response', response => {
      const url = response.url();
      const localBlob = url.startsWith(`blob:${new URL(base).origin}/`);
      if (response.status() >= 400 || (!url.startsWith(base) && !localBlob)) errors.push(`${response.status()} ${url}`);
      else if (url.startsWith(base)) loaded.add(url.slice(base.length));
    });
    await page.goto(base, { waitUntil: 'domcontentloaded', timeout: 15000 });
    const picker = page.locator('#character');
    await page.locator('#status[data-state="ready"]').waitFor({ timeout: 15000 });
    assert.equal(await picker.locator('option').count(), 10);
    for (const { id, name } of catalogue) {
      await picker.selectOption(id);
      const selector = id === 'kiln' ? '#status[data-state="ready"]' : '#status[data-state="pending"]';
      await page.locator(selector).filter({ hasText: name }).waitFor({ timeout: 8000 });
    }
    await picker.selectOption('kiln');
    await page.locator('#status[data-state="ready"]').waitFor({ timeout: 15000 });
    const canvas = page.locator('#viewport canvas');
    assert.ok(await canvas.evaluate(el => el.width > 0 && el.height > 0 && el.getContext('webgl2')?.isContextLost() === false));
    const before = await canvas.screenshot();
    await page.locator('#camera').selectOption('side');
    const after = await canvas.screenshot();
    assert.ok(!before.equals(after), 'camera selection must change the painted frame');
    await page.locator('#blink').click();
    await page.locator('#lamp').focus();
    await page.locator('#lamp').press('End');
    assert.equal(await page.locator('#lamp-value').textContent(), '100%');
    assert.ok(await page.evaluate(w => document.documentElement.scrollWidth <= w, width));
    assert.ok(loaded.has(model), 'Kiln must request the GLB through the gallery path');
    assert.ok(loaded.has('node_modules/three/examples/jsm/utils/SkeletonUtils.js'));
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`Chromium ${width}px: Kiln rendered under the gallery CSP, camera/blink/lamp interactive, nine pending entries; no errors.`);
  }
} finally {
  await browser?.close();
  await new Promise(done => server.close(done));
}
