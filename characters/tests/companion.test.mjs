import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const root = fileURLToPath(new URL('../', import.meta.url));
const evidence = process.env.COMPANION_SCREENSHOTS;
let browser, server, url;
before(async () => {
  const liveUrl = process.env.COMPANION_URL;
  const webroot = process.env.COMPANION_WEB_ROOT;
  assert.ok(!(liveUrl && webroot), 'Choose a live URL or a staged web root, not both');
  if (liveUrl) url = new URL(liveUrl).href;
  else {
    server = spawn('python3', ['-u', '-m', 'http.server', '0', '--bind', '127.0.0.1', '--directory', webroot || root], { stdio: ['ignore', 'pipe', 'ignore'] });
    const [line] = await once(server.stdout, 'data', { signal: AbortSignal.timeout(5000) });
    const port = /port (\d+)/.exec(line)?.[1];
    assert.ok(port);
    url = `http://127.0.0.1:${port}/${webroot ? '' : 'companion/'}`;
  }
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  if (evidence) await mkdir(evidence, { recursive: true });
});
after(async () => {
  try { await browser?.close(); }
  finally { server?.kill(); }
});

async function open(page) {
  const response = await page.goto(url);
  assert.equal(response?.status(), 200, 'starter companion must have its own page');
}

async function live(page) {
  await page.locator('[data-render="live"] canvas').waitFor({ timeout: 5000 });
}

// Measure the shell's bright cyan pixels from the composited frame, not the cleared GL buffer.
async function paintedShell(page) {
  const canvas = page.locator('.companion-stage canvas');
  const png = (await canvas.screenshot()).toString('base64');
  return page.evaluate(async source => {
    const image = new Image();
    image.src = `data:image/png;base64,${source}`;
    await image.decode();
    const canvas = document.createElement('canvas');
    const { width: w, height: h } = image;
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(image, 0, 0);
    const { data } = ctx.getImageData(0, 0, w, h);
    let left = w, right = 0, top = h, bottom = 0, count = 0, scarf = 0, visor = 0;
    for (let y = 0, k = 0; y < h; y++) for (let x = 0; x < w; x++, k += 4) {
      if (data[k] > 90 && data[k] - data[k+1] > 55 && data[k+1] > data[k+2]) scarf++;
      if (data[k] < 42 && data[k+1] > data[k] && data[k+2] < 80) visor++;
      if (data[k] < 165 && data[k + 1] - data[k] > 52 && data[k + 2] - data[k] > 52) {
        left = Math.min(x, left); right = Math.max(x, right);
        top = Math.min(y, top); bottom = Math.max(y, bottom); count++;
      }
    }
    return { w, h, left, right, top, bottom, count, scarf, visor };
  }, png);
}

const screens = [
  [1440, 900, 'desktop'], [820, 1024, 'tablet'], [390, 844, 'phone'],
  [320, 568, 'compact'], [844, 390, 'landscape'],
];

test('paints one large companion with no controls across viewport sizes and live resize', async () => {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
  try {
    const errors = [], badRequests = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
    page.on('request', request => { if (!request.url().startsWith(new URL(url).origin)) badRequests.push(request.url()); });
    page.on('response', response => { if (!response.ok()) badRequests.push(`${response.status()} ${response.url()}`); });
    await open(page);
    await live(page);
    await page.getByRole('heading', { name: 'Partner Bot' }).waitFor();
    assert.equal(await page.locator('.companion-header p').innerText(), 'Companion preview');
    assert.equal(await page.locator('button, input, select, textarea, [contenteditable], [tabindex]').count(), 0);
    for (const [width, height, label] of screens) {
      await page.setViewportSize({ width, height });
      await page.waitForFunction(() => {
        const canvas = document.querySelector('.companion-stage canvas');
        return Math.abs(canvas.width / canvas.height - canvas.clientWidth / canvas.clientHeight) < .012;
      });
      const shell = await paintedShell(page);
      const shortEdge = Math.min(shell.w, shell.h);
      assert.ok(shell.scarf < shortEdge ** 2 * .001 && shell.visor < shortEdge ** 2 * .005, `${label}: no scarf or visor (${JSON.stringify(shell)})`);
      assert.ok(shell.count > shortEdge ** 2 * .09, `${label}: shell is visible (${JSON.stringify(shell)})`);
      assert.ok(shell.right - shell.left > shortEdge * .45, `${label}: shell is prominent (${JSON.stringify(shell)})`);
      assert.ok(shell.left > 6 && shell.right < shell.w - 7 && shell.top > 6 && shell.bottom < shell.h - 7, `${label}: shell is fully framed (${JSON.stringify(shell)})`);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight), true, label);
      if (evidence) await page.screenshot({ path: join(evidence, `${label}.png`) });
    }
    assert.deepEqual(badRequests, []);
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
});

test('rests straight on, tracks the pointer, and recentres after it leaves', async () => {
  const page = await browser.newPage({ viewport: { width: 900, height: 720 } });
  try {
    await open(page);
    await live(page);
    const modulePath = process.env.COMPANION_URL || process.env.COMPANION_WEB_ROOT
      ? 'vendor/three.module.js' : '../node_modules/three/build/three.module.js';
    await page.evaluate(async path => {
      const { Object3D } = await import(new URL(path, document.baseURI).href);
      const samples = window.companionIdleSamples = [];
      // Sample the real renderer without adding a debug API to the shipped page.
      Object3D.prototype.onBeforeRender = function (_renderer, _scene, camera) {
        if (this.name !== 'shell') return;
        const { x: pitch, y: yaw, z: roll } = this.parent.rotation;
        const sample = { cameraX: camera.position.x, pitch, yaw, roll };
        window.companionPoseSample = sample;
        if (samples.length < 8) samples.push(sample);
      };
    }, modulePath);
    await page.waitForFunction(() => window.companionIdleSamples.length === 8, null, { timeout: 5000 });
    const idle = await page.evaluate(() => window.companionIdleSamples);
    for (const sample of idle) {
      assert.ok(Math.max(...Object.values(sample).map(Math.abs)) < .001, `idle pose must face forward: ${JSON.stringify(sample)}`);
    }
    const { x, y, width, height } = await page.locator('.companion-stage').boundingBox();
    await page.mouse.move(x + width * .9, y + height / 2);
    await page.waitForFunction(() => window.companionPoseSample.yaw > .12, null, { timeout: 5000 });
    if (evidence) await page.screenshot({ path: join(evidence, 'gaze-right.png') });
    await page.mouse.move(x + width * .1, y + height / 2);
    await page.waitForFunction(() => window.companionPoseSample.yaw < -.12, null, { timeout: 5000 });
    await page.mouse.move(x + width / 2, y / 2);
    await page.waitForFunction(() => Math.abs(window.companionPoseSample.yaw) < .003, null, { timeout: 5000 });
  } finally { await page.close(); }
});

test('keeps cream-to-aqua eyes on the original curved cyan shell', async () => {
  const page = await browser.newPage({ reducedMotion: 'reduce' });
  try {
    await open(page);
    const appearance = await page.evaluate(async () => {
      const { createStarterCompanion } = await import(new URL('starter-companion.js', document.baseURI));
      const bot = createStarterCompanion();
      bot.update(0, { reducedMotion: true });
      const face = bot.root.getObjectByName('face');
      const rig = face.parent;
      const parts = rig.children.map(part => part.name);
      const zs = face.geometry.attributes.position;
      const depths = Array.from({ length: zs.count }, (_, i) => zs.getZ(i));
      const eyeCanvas = face.material.map.image;
      const { data } = eyeCanvas.getContext('2d').getImageData(0, 0, eyeCanvas.width, eyeCanvas.height);
      let cream = 0, aqua = 0;
      for (let i = 0; i < data.length; i += 4) {
        const [r, g, b, a] = data.subarray(i, i + 4);
        if (a < 245) continue;
        if (r > 232 && g > 215 && g - b > 20) cream++;
        if (r < 178 && g - r > 38 && b - r > 35) aqua++;
      }
      const result = { parts, depth: Math.max(...depths) - Math.min(...depths), cream, aqua };
      bot.dispose();
      return result;
    });
    assert.ok(appearance.cream > 80 && appearance.aqua > 80, `retain both eye colours: ${JSON.stringify(appearance)}`);
    assert.ok(appearance.depth > .08, 'face follows the original curved shell');
    assert.equal(appearance.parts.some(name => /^(receiver|visor|scarf|beak)/.test(name)), false);
  } finally { await page.close(); }
});

test('renders local Nunito and prevents selecting the wordmark with a drag', async () => {
  const page = await browser.newPage({ reducedMotion: 'reduce' });
  try {
    const fontResponse = page.waitForResponse(response => response.request().resourceType() === 'font', { timeout: 5000 });
    await open(page);
    const font = await fontResponse;
    assert.equal(font.ok(), true);
    assert.equal(new URL(font.url()).origin, new URL(url).origin);
    assert.match(new URL(font.url()).pathname, /\/fonts\/nunito-latin-v32\.woff2$/);
    const typography = await page.evaluate(async () => {
      await document.fonts.ready;
      return {
        loaded: [...document.fonts].some(face => face.family === 'Nunito' && face.status === 'loaded'),
        family: getComputedStyle(document.querySelector('h1')).fontFamily,
        weights: [document.querySelector('h1'), document.body, document.querySelector('.companion-header p')].map(el => getComputedStyle(el).fontWeight),
        selection: getComputedStyle(document.documentElement).userSelect,
      };
    });
    assert.equal(typography.loaded, true);
    assert.match(typography.family, /^Nunito,/);
    assert.deepEqual(typography.weights, ['1000', '400', '300']);
    assert.equal(typography.selection, 'none');

    const wordmark = page.getByRole('heading', { name: 'Partner Bot' });
    const { x, y, width, height } = await wordmark.boundingBox();
    const middle = y + height / 2;
    await page.mouse.move(x + 2, middle);
    await page.mouse.down();
    await page.mouse.move(x + width - 2, middle, { steps: 8 });
    await page.mouse.up();
    assert.equal(await page.evaluate(() => window.getSelection().toString()), '');
  } finally { await page.close(); }
});

test('keeps the actual companion visible without JavaScript or WebGL', async () => {
  for (const javaScriptEnabled of [true, false]) {
    const page = await browser.newPage({ javaScriptEnabled });
    try {
      if (javaScriptEnabled) await page.addInitScript(() => {
        const getContext = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function (type, ...args) {
          return type === 'webgl2' ? null : getContext.call(this, type, ...args);
        };
      });
      await open(page);
      await page.locator('.companion-stage img').waitFor({ timeout: 5000 });
      await page.waitForFunction(() => document.querySelector('.companion-stage img').naturalWidth > 0);
      assert.equal(await page.locator('[data-render="live"]').count(), 0);
    } finally { await page.close(); }
  }
});

test('renders each expression and lighting preset independently with pulse, flash and reduced motion', async () => {
  const page = await browser.newPage();
  try {
    await open(page);
    const result = await page.evaluate(async () => {
      const { createStarterCompanion, expressionNames, lightingNames } = await import(new URL('starter-companion.js', document.baseURI).href);
      const a = createStarterCompanion(), b = createStarterCompanion();
      const shell = c => c.root.getObjectByName('shell');
      const face = c => c.root.getObjectByName('face').material.map.image.toDataURL();
      const brightness = c => shell(c).material.emissive.r + shell(c).material.emissive.g + shell(c).material.emissive.b;
      const lighting = c => c.environment.getObjectByName('fill-a').color.getHexString() + ':' + c.environment.getObjectByName('fill-b').color.getHexString();
      a.update(0); b.update(0);
      const original = face(b);
      const expressions = expressionNames.map((name, i) => {
        a.setExpression(name);
        a.update(2 + i * 2, { reducedMotion: true });
        return face(a);
      });
      const themes = lightingNames.map((name, i) => {
        a.setLighting(name);
        a.update(12 + i * 2, { reducedMotion: true });
        return lighting(a);
      });
      a.setTint('#ed5944'); a.setGlow(2); a.setPulse(true);
      a.update(27); a.update(28);
      const pulseA = brightness(a);
      a.update(28.33);
      const pulseB = brightness(a);
      a.setPulse(false); a.update(30);
      const before = brightness(a);
      a.flash(); a.update(30.1);
      const during = brightness(a);
      a.update(32);
      const after = brightness(a);
      a.setPulse(true); a.flash(); a.update(33, { reducedMotion: true });
      const still = [brightness(a), a.root.getObjectByName('body').position.y, face(a)];
      a.update(36, { reducedMotion: true, gazeX: 1 });
      const result = { expressionNames, lightingNames, expressions: new Set(expressions).size, themes: new Set(themes).size,
        isolated: face(b) === original && shell(a).material.color.getHexString() !== shell(b).material.color.getHexString(),
        pulse: Math.abs(pulseA - pulseB), before, during, after,
        still: JSON.stringify(still) === JSON.stringify([brightness(a), a.root.getObjectByName('body').position.y, face(a)]) };
      a.dispose(); b.dispose();
      return result;
    });
    assert.deepEqual(result.expressionNames, ['neutral', 'excited', 'concentrating', 'sad']);
    assert.deepEqual(result.lightingNames, ['Studio', 'Ocean', 'Sunset', 'Neon', 'Mint', 'Ultra', 'Alarm']);
    assert.equal(result.expressions, 4);
    assert.equal(result.themes, 7);
    assert.ok(result.isolated);
    assert.ok(result.pulse > .03, JSON.stringify(result));
    assert.ok(result.during > result.before + .15 && result.after < result.during - .15, JSON.stringify(result));
    assert.ok(result.still);
  } finally { await page.close(); }
});
