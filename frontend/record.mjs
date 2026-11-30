// Drive the Angular app in a browser against a local backend and record what the
// page shows and which API calls it makes. Writes raw observations only.
//
// The app hard-codes https://api.realworld.show. Nothing may reach it: Chromium
// cannot resolve any host but localhost, API calls are answered by this script
// from the local backend, and every other outside request is aborted.
import { chromium } from 'playwright';
import { randomBytes } from 'node:crypto';
import { writeFileSync } from 'node:fs';

const APP = 'http://localhost:4200';
const API = 'https://api.realworld.show/api';
const BACKENDS = { gin: 'http://rw-gin:8080/api', nitro: 'http://rw-nitro:3000/api' };

async function call(base, method, path, token, body) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = 'Token ' + token;
  const response = await fetch(base + path, { method, headers, body: body && JSON.stringify(body) });
  const text = await response.text();
  return { status: response.status, body: text ? JSON.parse(text) : null, text };
}

async function world(base) {
  const nonce = randomBytes(5).toString('hex');
  const tokens = {};
  for (const who of ['ann', 'bob', 'cat']) {
    const user = { username: who + nonce, email: who + nonce + '@example.com', password: randomBytes(12).toString('hex') };
    const r = await call(base, 'POST', '/users', null, { user });
    if (r.status > 201) throw new Error('register ' + r.status);
    tokens[who] = r.body.user.token;
  }
  const r = await call(base, 'POST', '/articles', tokens.ann, { article: { title: 'title-a1 ' + nonce, description: 'd', body: 'b' } });
  if (r.status > 201) throw new Error('article ' + r.status);
  return { nonce, tokens, slug: r.body.article.slug };
}

// Backend state, read directly (not through the browser).
async function snapshot(base, w) {
  const anonymous = await call(base, 'GET', '/articles/' + w.slug);
  const favorited = [];
  for (const [who, token] of Object.entries(w.tokens)) {
    const r = await call(base, 'GET', '/articles/' + w.slug, token);
    if (r.body.article.favorited) favorited.push(who);
  }
  return { count: anonymous.body.article.favoritesCount, favorited, anonymousSees: anonymous.body.article.favorited };
}

async function open(browser, base, w, viewer, events) {
  const context = await browser.newContext();
  if (viewer) await context.addInitScript(t => window.localStorage.setItem('jwtToken', t), w.tokens[viewer]);
  // fault applies to the first favorite call only
  const gate = { held: false, waiting: [], chain: Promise.resolve(), fault: null, key: null, page: null };
  await context.route('**/*', async route => {
    const request = route.request();
    const url = request.url();
    if (url.startsWith(APP)) return route.continue();
    if (!url.startsWith(API)) { events.push({ kind: 'blocked', url }); return route.abort(); }
    const path = url.slice(API.length);
    const method = request.method();
    const cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' };
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
    const token = (request.headers().authorization || '').replace(/^Token /, '');
    const toggles = path.endsWith('/favorite');
    const key = gate.key; // the click that caused this request: assigned by the recorder
    let fault = null;
    if (toggles) {
      [fault, gate.fault] = [gate.fault, null];
      events.push({ kind: 'request', key, method, path, fault });
      await gate.page.waitForTimeout(300);
      events.push({ kind: 'ui', at: 'sent', ...(await look(gate.page)) });
      if (gate.held) await new Promise(release => gate.waiting.push(release));
    }
    // Forward favorite calls one at a time, so the backend history is sequential.
    const forward = async () => {
      const serve = async () => {
        const before = toggles ? await snapshot(base, w) : null;
        const r = await call(base, method, path, token || null, request.postDataJSON() ?? undefined);
        if (toggles) {
          const after = await snapshot(base, w);
          const a = r.body?.article;
          events.push({ kind: 'served', key, method, path, viewer, status: r.status, before, after,
            reply: a ? { title: a.title, author: a.author.username, count: a.favoritesCount, favorited: a.favorited } : null });
        }
        return r;
      };
      const delivered = how => toggles && events.push({ kind: 'delivered', key, how });
      if (fault === 'neverSent') { delivered('connection dropped'); return route.abort(); }
      if (fault === 'serverError') {
        delivered('500');
        return route.fulfill({ status: 500, headers: { ...cors, 'content-type': 'application/json' }, body: '{}' });
      }
      let r = await serve();
      if (fault === 'redelivered') r = await serve();
      if (fault === 'noReply') return; // the route is left open
      if (fault === 'lostReply') { delivered('connection dropped'); return route.abort(); }
      delivered(String(r.status));
      await route.fulfill({ status: r.status, headers: { ...cors, 'content-type': 'application/json' }, body: r.text });
    };
    if (!toggles) return forward();
    gate.chain = gate.chain.then(forward);
    return gate.chain;
  });
  const page = await context.newPage();
  gate.page = page;
  return { context, page, gate };
}

async function look(page) {
  const buttons = await page.locator('app-favorite-button button').evaluateAll(found => found.map(b => ({
    text: b.textContent.replace(/\s+/g, ' ').trim(),
    filled: b.classList.contains('btn-primary'),
    disabledClass: b.classList.contains('disabled'),
    disabledAttribute: b.disabled,
  })));
  const errors = await page.locator('.error-messages li').allTextContents();
  return { path: new URL(page.url()).pathname, buttons, errors };
}

const pause = page => page.waitForTimeout(1200);
function click(events, gate) {
  gate.key = 'r' + (events.filter(e => e.kind === 'click').length + 1);
  events.push({ kind: 'click', key: gate.key });
}

const SCENARIOS = {
  async toggle(browser, base, w, events) {
    const { page, gate } = await open(browser, base, w, 'bob', events);
    await page.goto(`${APP}/article/${w.slug}`);
    await page.locator('app-favorite-button button').first().waitFor();
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)) });
    for (const at of ['after-first-click', 'after-second-click']) {
      click(events, gate);
      await page.locator('app-favorite-button button').first().click();
      await pause(page);
      events.push({ kind: 'ui', at, ...(await look(page)) });
    }
  },
  async anonymousClick(browser, base, w, events) {
    const { page, gate } = await open(browser, base, w, null, events);
    await page.goto(`${APP}/article/${w.slug}`);
    await page.locator('app-favorite-button button').first().waitFor();
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)) });
    click(events, gate);
    await page.locator('app-favorite-button button').first().click();
    await pause(page);
    events.push({ kind: 'ui', at: 'after-click', ...(await look(page)) });
  },
  async anonymousReadsFavorited(browser, base, w, events) {
    await call(base, 'POST', `/articles/${w.slug}/favorite`, w.tokens.cat);
    const { page } = await open(browser, base, w, null, events);
    await page.goto(`${APP}/article/${w.slug}`);
    await page.locator('app-favorite-button button').first().waitFor();
    await pause(page);
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)), backend: await snapshot(base, w) });
  },
  async author(browser, base, w, events) {
    const { page } = await open(browser, base, w, 'ann', events);
    await page.goto(`${APP}/article/${w.slug}`);
    await page.locator('text=Delete Article').first().waitFor();
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)) });
  },
  async countMovedElsewhere(browser, base, w, events) {
    const { page, gate } = await open(browser, base, w, 'bob', events);
    await page.goto(`${APP}/article/${w.slug}`);
    await page.locator('app-favorite-button button').first().waitFor();
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)) });
    await call(base, 'POST', `/articles/${w.slug}/favorite`, w.tokens.cat);
    click(events, gate);
    await page.locator('app-favorite-button button').first().click();
    await page.waitForTimeout(1200);
    events.push({ kind: 'ui', at: 'after-click', ...(await look(page)), backend: await snapshot(base, w) });
  },
  async doubleClick(browser, base, w, events) {
    const { page, gate } = await open(browser, base, w, 'bob', events);
    await page.goto(`${APP}/article/${w.slug}`);
    const button = page.locator('app-favorite-button button').first();
    await button.waitFor();
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)) });
    gate.held = true;
    for (const at of ['pending-after-first-click', 'pending-after-second-click']) {
      click(events, gate);
      await button.click();
      await pause(page);
      events.push({ kind: 'ui', at, ...(await look(page)) });
    }
    gate.held = false;
    for (const at of ['after-first-response', 'after-second-response']) {
      gate.waiting.shift()?.(); // a fixed page sends only one
      await page.waitForTimeout(1500);
      events.push({ kind: 'ui', at, ...(await look(page)) });
    }
    events.push({ kind: 'ui', at: 'settled', ...(await look(page)), backend: await snapshot(base, w) });
    await page.reload();
    await button.waitFor();
    await pause(page);
    events.push({ kind: 'ui', at: 'reloaded', ...(await look(page)) });
  },
};

for (const fault of ['lostReply', 'neverSent', 'serverError', 'noReply', 'redelivered']) {
  SCENARIOS[fault] = async (browser, base, w, events) => {
    const { page, gate } = await open(browser, base, w, 'bob', events);
    await page.goto(`${APP}/article/${w.slug}`);
    const button = page.locator('app-favorite-button button').first();
    await button.waitFor();
    events.push({ kind: 'ui', at: 'loaded', ...(await look(page)) });
    gate.fault = fault;
    click(events, gate);
    await button.click();
    await page.waitForTimeout(2000);
    events.push({ kind: 'ui', at: 'after', ...(await look(page)), backend: await snapshot(base, w) });
  };
}

const browser = await chromium.launch({ args: ['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost'] });
const runs = [];
for (const [backend, base] of Object.entries(BACKENDS)) {
  for (const [scenario, drive] of Object.entries(SCENARIOS)) {
    const events = [];
    const w = await world(base);
    try {
      await drive(browser, base, w, events);
      runs.push({ backend, scenario, nonce: w.nonce, slug: w.slug, events });
    } catch (error) {
      runs.push({ backend, scenario, nonce: w.nonce, slug: w.slug, events, error: String(error).slice(0, 600) });
    }
    for (const context of browser.contexts()) await context.close();
  }
}
await browser.close();
writeFileSync('/out/' + (process.env.OUT || 'frontend-raw.json'), JSON.stringify(runs, null, 1) + '\n');
for (const run of runs) {
  console.log(`== ${run.backend} ${run.scenario}${run.error ? ' ERROR ' + run.error : ''}`);
  for (const e of run.events) {
    if (e.kind === 'ui') console.log('  ui', e.at, e.path.startsWith('/article') ? '/article' : e.path,
      JSON.stringify(e.buttons.slice(0, 1).map(b => [b.text, b.filled ? 'filled' : 'outline', b.disabledClass ? 'disabled-class' : ''])),
      'buttons=' + e.buttons.length, e.backend ? 'backend=' + JSON.stringify(e.backend) : '');
    if (e.kind === 'served') console.log('  api', e.method, e.status, 'reply=' + JSON.stringify(e.reply), 'backend count', e.before.count, '->', e.after.count);
    if (e.kind === 'request') console.log('  sent', e.method);
  }
  console.log('  blocked hosts:', [...new Set(run.events.filter(e => e.kind === 'blocked').map(e => new URL(e.url).host))].join(' '));
}
