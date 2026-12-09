// Explicit operator smoke test; not part of the local test glob.
// Starts enrollment only when the gallery has no owner credential.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { chmodSync, chownSync, existsSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';
import { catalogue } from '../catalogue.js';

const base = 'https://aipartner.co.za';
const gallery = `${base}/bot/gallery/`;
const setup = `${base}/bot/gallery-setup`;
const authFile = '/var/lib/partner-bot-gallery-auth/access.htpasswd';
const pending = '# setup pending\n';
const password = randomBytes(30).toString('hex');
const auth = (value) => `Basic ${Buffer.from(`wes:${value}`).toString('base64')}`;
const css = `${gallery}preview.css`;
const entries = ['index.html', 'preview.js', 'preview.css', 'catalogue.js', 'studio.js',
  'node_modules/three/build/three.module.js', 'node_modules/three/build/three.core.js',
  'node_modules/three/examples/jsm/environments/RoomEnvironment.js',
  ...catalogue.map(({ id }) => `projects/${id}/character.js`)];
const digest = value => createHash('sha256').update(value).digest('hex');
const get = (url, password) => fetch(url, { signal: AbortSignal.timeout(12000), redirect: 'manual',
  headers: password ? { Authorization: auth(password) } : {} });
const deploy = path => new URL(`../../deploy/${path}`, import.meta.url).pathname;
const fixtureOnly = readFileSync(authFile, 'utf8') === pending;
assert.ok(fixtureOnly, 'Not pending: will not change an existing account');
let browser;
let started = false;
let phase = 'preflight';
try {
  const bare = await get(gallery.slice(0, -1));
  assert.equal(bare.status, 308);
  assert.equal(new URL(bare.headers.get('location'), base).href, gallery);
  for (const path of [gallery, css, `${gallery}projects/kiln/character.js`]) {
    assert.equal((await get(path)).status, 401);
    assert.equal((await get(path, 'deliberately-incorrect-test-value')).status, 401);
  }
  assert.equal((await get(setup)).status, 404);
  console.log('Bare 308; anonymous/wrong 401 on HTML, CSS and character module; setup 404 when closed');
  phase = 'start enrollment';
  const url = execFileSync('bash', [deploy('start-gallery-enrollment.sh')], { encoding: 'utf8' }).split('\n')[0];
  started = true;
  const token = new URL(url).hash.slice(1);
  const post = (origin, key) => fetch(setup, { method: 'POST', signal: AbortSignal.timeout(12000),
    headers: { Origin: origin, 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ token: key, password, confirm: password }) });
  assert.equal((await post('https://example.invalid', token)).status, 403);
  assert.equal((await post(base, 'a'.repeat(48))).status, 404);
  assert.equal(readFileSync(authFile, 'utf8'), pending);
  phase = 'browser enrollment';
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || '/usr/local/bin/chromium', args: ['--no-sandbox'] });
  const enrollment = await browser.newPage();
  assert.equal((await enrollment.goto(url, { waitUntil: 'domcontentloaded', timeout: 15000 })).status(), 200);
  assert.equal(await enrollment.locator('#setup-form').isVisible(), true);
  assert.equal(new URL(enrollment.url()).hash, '');
  await enrollment.locator('#password').fill(password);
  await enrollment.locator('#confirm').fill(password);
  const [saved] = await Promise.all([enrollment.waitForResponse(r => r.url() === setup && r.request().method() === 'POST', { timeout: 15000 }), enrollment.locator('button[type=submit]').click()]);
  assert.equal(saved.status(), 200);
  await enrollment.getByRole('heading', { name: 'Password set' }).waitFor({ timeout: 5000 });
  await enrollment.close();
  await new Promise(resolve => setTimeout(resolve, 750));
  assert.equal((await post(base, token)).status, 404);
  console.log('One-shot browser enrollment 200; foreign Origin 403, wrong token 404, replay 404');
  phase = 'HTTPS asset matching';
  const home = await get(gallery, password);
  assert.equal(home.status, 200);
  assert.match(home.headers.get('cache-control'), /private, no-store/);
  assert.match(home.headers.get('x-robots-tag'), /noindex/);
  assert.match(home.headers.get('content-security-policy'), /sha256-/);
  for (const path of entries) {
    const res = path === 'index.html' ? home : await get(gallery + path, password);
    assert.equal(res.status, 200, path);
    if (path.endsWith('.js')) assert.match(res.headers.get('content-type'), /javascript/, path);
    const served = digest(Buffer.from(await res.arrayBuffer()));
    assert.equal(served, digest(readFileSync(new URL(`../${path}`, import.meta.url))), path);
    if (path === 'index.html') console.log(`Live index SHA-256 ${served}`);
  }
  for (const path of ['projects/kiln/SPEC.md', 'README.md', 'tests/preview.test.mjs', 'node_modules/playwright/index.js']) {
    assert.equal((await get(gallery + path, password)).status, 404, path);
  }
  console.log(`${entries.length} byte-matched assets, no source specs, tests or Playwright published`);
  phase = 'browser gallery';
  for (const width of [390, 1360]) {
    const page = await browser.newPage({ viewport: { width, height: 900 }, httpCredentials: { username: 'wes', password, origin: base } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.name));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text().split('\n')[0]); });
    page.on('response', r => { if (r.status() >= 400) errors.push(`${r.status()} ${new URL(r.url()).pathname}`); });
    assert.equal((await page.goto(gallery, { waitUntil: 'domcontentloaded', timeout: 15000 })).status(), 200);
    await page.locator('#status[data-state="pending"]').waitFor({ timeout: 10000 });
    assert.equal(await page.locator('#character option').count(), catalogue.length);
    for (const { id, name } of catalogue) {
      await page.locator('#character').selectOption(id);
      await page.waitForFunction(n => {
        const status = document.querySelector('#status[data-state="pending"]');
        return status?.textContent.includes(n) && status.textContent.includes('Not built yet');
      }, name, { timeout: 5000 });
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    // Allow final module/CSP messages to reach the diagnostic listeners.
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`Chromium ${width}px: switched all ${catalogue.length} pending entries, no errors or overflow`);
  }
} catch (error) {
  console.error(`Gallery check failed in ${phase}: ${error.name}${error instanceof assert.AssertionError ? ` ${error.message}` : ''}`);
  process.exitCode = 1;
} finally {
  if (started) {
    if (existsSync('/run/partner-bot-gallery-setup/available')) {
      execFileSync('systemctl', ['stop', 'partner-bot-gallery-setup.service'], { stdio: 'ignore' });
    }
    const current = readFileSync(authFile, 'utf8');
    if (current !== pending) {
      execFileSync('htpasswd', ['-vi', authFile, 'wes'], { input: `${password}\n`, stdio: ['pipe', 'ignore', 'ignore'] });
      const { uid, gid } = statSync(authFile);
      const temp = `${authFile}.fixture-cleanup`;
      writeFileSync(temp, pending, { mode: 0o600, flag: 'wx' });
      chownSync(temp, uid, gid);
      chmodSync(temp, 0o600);
      renameSync(temp, authFile);
    }
  }
  await browser?.close();
}
if (!process.exitCode) {
  assert.equal((await get(gallery, password)).status, 401);
  assert.equal((await get(setup)).status, 404);
  console.log('Throwaway password revoked (401); setup closed (404)');
}
