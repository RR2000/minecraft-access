// Accessibility check (CI only, never from a work PC): axe-core on every page, light and dark, phone and desktop,
// plus "no horizontal scroll" and "every page has one h1". Screenshots go to tests/a11y/report (CI artifact).
// Needs tests/a11y/serve.py running on http://localhost:8000.
import { chromium } from 'playwright';
import AxeBuilder from '@axe-core/playwright';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';

const BASE = 'http://localhost:8000';
const urls = JSON.parse(fs.readFileSync(new URL('./urls.json', import.meta.url)));
const out = new URL('./report/', import.meta.url);
fs.mkdirSync(out, { recursive: true });

const views = [
  { name: 'phone', viewport: { width: 375, height: 800 } },
  { name: 'desktop', viewport: { width: 1280, height: 900 } },
];
const schemes = ['light', 'dark'];
let failures = 0;

async function check(page, path, tag) {
  const resp = await page.goto(BASE + path, { waitUntil: 'networkidle' });
  if (!resp) throw new Error('no response for ' + path);
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  const layout = await page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    h1: document.querySelectorAll('h1').length,
  }));
  const file = `${tag}-${path.replace(/[^a-z0-9]+/gi, '_').slice(0, 40) || 'home'}.png`;
  await page.screenshot({ path: fileURLToPath(new URL(file, out)), fullPage: true });
  const problems = results.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join(' | ')}`);
  if (layout.overflow > 1) problems.push(`horizontal scroll of ${layout.overflow}px`);
  if (layout.h1 !== 1) problems.push(`${layout.h1} h1 elements`);
  console.log(`${problems.length ? 'FAIL' : 'ok  '} ${tag} ${path}${problems.length ? '\n     ' + problems.join('\n     ') : ''}`);
  failures += problems.length ? 1 : 0;
}

const browser = await chromium.launch();
for (const v of views) {
  for (const scheme of schemes) {
    const tag = `${v.name}-${scheme}`;
    const anon = await browser.newContext({ viewport: v.viewport, colorScheme: scheme, locale: 'en-US' });
    const p1 = await anon.newPage();
    for (const path of urls.public) await check(p1, path, tag);
    await anon.close();

    const ctx = await browser.newContext({ viewport: v.viewport, colorScheme: scheme, locale: 'en-US' });
    const p2 = await ctx.newPage();
    // the fake IdP signs in the demo admin at once
    await p2.goto(BASE + '/login/start?next=/account', { waitUntil: 'networkidle' });
    if (!p2.url().endsWith('/account')) throw new Error('sign-in failed: ' + p2.url());
    for (const path of urls.signed_in) await check(p2, path, tag);
    await check(p2, urls.link, tag);
    // the Italian translation too
    await p2.goto(BASE + '/lang/it?next=/account');
    await check(p2, '/account', tag + '-it');
    await check(p2, '/', tag + '-it');
    await check(p2, '/admin/', tag + '-it');
    await check(p2, '/worlds/tbilisi/settings', tag + '-it');
    await p2.goto(BASE + '/lang/en?next=/');
    await ctx.close();
  }
}
// the narrowest phone (320 px), light and dark: no horizontal scroll on the pages with the most content
for (const scheme of schemes) {
  const ctx = await browser.newContext({ viewport: { width: 320, height: 700 }, colorScheme: scheme, locale: 'en-US' });
  const p = await ctx.newPage();
  await p.goto(BASE + '/login/start?next=/account', { waitUntil: 'networkidle' });
  for (const path of urls.narrow) await check(p, path, `narrow-${scheme}`);
  await ctx.close();
}
await browser.close();
console.log(failures ? `\n${failures} pages with problems` : '\nall pages ok');
process.exit(failures ? 1 : 0);
