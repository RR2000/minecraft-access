// End-to-end flow with real browsers (CI only, never from a work PC): what a player does after the game chat.
// For Chromium and WebKit (Safari's engine): open a game link, sign in (once from the header button, once from the
// card on the page), come back to the link, confirm with the form, sign out; then an approver signs in and approves
// from the panel. Every POST goes through the browser's own form submission, so the Origin and Referer headers are
// the ones a real browser sends. Needs `python -m tests.a11y.serve --tls cert.pem key.pem` (https://localhost:8443:
// WebKit keeps Secure cookies only over https).
import { chromium, webkit } from 'playwright';
import fs from 'node:fs';

const { flow } = JSON.parse(fs.readFileSync(new URL('./urls.json', import.meta.url)));
const BASE = flow.base;
let failures = 0;

function check(ok, what) {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}`);
  if (!ok) failures += 1;
  return ok;
}

async function nextUser(sub, email, name) {
  const r = await fetch(`${flow.issuer}/_test/user?${new URLSearchParams({ sub, email, name })}`);
  if (!r.ok) throw new Error('fake IdP: ' + r.status);
}

// clicks and waits for the page that the click opens; returns its main response
async function submit(page, locator) {
  const [resp] = await Promise.all([page.waitForNavigation(), locator.click()]);
  return resp;
}

async function linkName(page, tag, link, offline) {
  const resp = await page.goto(BASE + link.path);
  check(resp.status() === 200 && new URL(page.url()).pathname === link.path, `${tag}: back on the link page`);
  const h1 = await page.locator('h1').innerText();
  check(h1.includes(link.name), `${tag}: the page is about ${link.name} (${h1})`);
  if (offline) {
    await page.fill('#password', 'a-good-password');
    await page.fill('#password2', 'a-good-password');
  }
  if (await page.locator('#who').count()) await page.fill('#who', "Raoul's friend");
  const done = await submit(page, page.getByRole('button', { name: `Link ${link.name}` }));
  check(done.status() === 200, `${tag}: confirm ${link.name} (POST answered ${done.status()})`);
  check((await page.locator('h1').innerText()).trim() === 'Request sent', `${tag}: "Request sent" page`);
}

async function run(engine, type) {
  const browser = await type.launch();
  const premium = flow.links[`${engine}-premium`];
  const offline = flow.links[`${engine}-offline`];

  // 1. a player opens the link and signs in from the header button (what people do), not from the card
  await nextUser(`player-${engine}`, `player-${engine}@example.invalid`, `Player ${engine}`);
  let ctx = await browser.newContext({ locale: 'en-US', ignoreHTTPSErrors: true });
  let page = await ctx.newPage();
  await page.goto(BASE + premium.path);
  await submit(page, page.locator('header').getByRole('link', { name: 'Sign in' }));
  if (new URL(page.url()).pathname === '/login') {
    await submit(page, page.locator('main').getByRole('link', { name: 'Sign in' }));
  }
  check(new URL(page.url()).pathname === premium.path, `${engine}: after the sign-in the browser is back on the link (${new URL(page.url()).pathname.slice(0, 20)})`);
  await linkName(page, engine, premium, false);
  // Playwright's WebKit crashes on the POST -> IdP -> app redirect chain (assertion in _onTargetCreated), so the
  // sign-out form runs in Chromium only; the link confirm above is already a form POST in WebKit
  if (engine === 'chromium') {
    const out = await submit(page, page.getByRole('button', { name: 'Sign out' }));
    check(out.status() === 200 && new URL(page.url()).pathname === '/', `${engine}: sign out, back home (${out.status()})`);
  }
  await ctx.close();

  // 2. same player, another device: the card button on the link page, offline name with a game password
  ctx = await browser.newContext({ locale: 'en-US', ignoreHTTPSErrors: true });
  page = await ctx.newPage();
  await page.goto(BASE + offline.path);
  await submit(page, page.locator('main').getByRole('link', { name: 'Sign in' }));
  check(new URL(page.url()).pathname === offline.path, `${engine}: card sign-in comes back to the link`);
  await linkName(page, `${engine} offline`, offline, true);
  await ctx.close();

  // 3. the admin approves both from the panel
  await nextUser('raoul', 'raoul@example.invalid', 'Raoul');
  ctx = await browser.newContext({ locale: 'en-US', ignoreHTTPSErrors: true });
  page = await ctx.newPage();
  await page.goto(BASE + '/login/start?next=/admin/requests');
  check(new URL(page.url()).pathname === '/admin/requests', `${engine}: admin in the requests panel`);
  for (const l of [premium, offline]) {
    const r = await submit(page, page.getByRole('button', { name: `Approve ${l.name}` }));
    check(r.status() === 200, `${engine}: approve ${l.name} (${r.status()})`);
    const row = page.locator('table tr', { hasText: l.name });
    check((await row.count()) === 1 && (await row.innerText()).includes('approved'), `${engine}: ${l.name} approved`);
  }
  await ctx.close();
  await browser.close();
}

for (const [engine, type] of [['chromium', chromium], ['webkit', webkit]]) {
  try {
    await run(engine, type);
  } catch (e) {
    check(false, `${engine}: ${e.message.split('\n')[0]}`);
  }
}
console.log(failures ? `\n${failures} checks failed` : '\nthe whole flow works');
process.exit(failures ? 1 : 0);
