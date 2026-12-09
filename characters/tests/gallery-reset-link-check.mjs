// Witness a freshly issued owner link over HTTPS without consuming it.
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const lines = readFileSync(process.argv[2], 'utf8').trim().split('\n');
const path = 'https://aipartner.co.za/bot/gallery-setup';
assert.ok(lines[0].startsWith(`${path}#`) && /^[a-f0-9]{48}$/.test(new URL(lines[0]).hash.slice(1)), 'Malformed issued link');
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || '/usr/local/bin/chromium' });
try {
  const page = await browser.newPage();
  const response = await page.goto(lines[0], { waitUntil: 'domcontentloaded', timeout: 12000 });
  assert.equal(response.status(), 200);
  assert.match(response.headers()['cache-control'], /no-store/);
  assert.equal(page.url(), path);
  assert.ok(await page.locator('#setup-form').isVisible());
  const [post] = await Promise.all([
    page.waitForResponse(r => r.url() === path && r.request().method() === 'POST', { timeout: 10000 }),
    page.locator('#setup-form').evaluate(form => {
      // A deliberately incomplete native submission proves the real form's origin and token.
      form.noValidate = true;
      form.addEventListener('formdata', event => {
        event.formData.set('password', 'short');
        event.formData.set('confirm', 'not-a-match');
      }, { once: true });
      form.requestSubmit();
    }),
  ]);
  assert.equal(post.status(), 400);
  await page.getByRole('heading', { name: 'Check both password fields' }).waitFor({ timeout: 5000 });
  console.log('HTTPS Chromium: form shown, fragment cleared, owner link accepted up to password validation; not used.');
} catch (error) {
  if (error instanceof assert.AssertionError) console.error(error.message);
  else console.error(`${error.name}: reset witness could not finish`);
  process.exitCode = 1;
} finally { await browser.close(); }
