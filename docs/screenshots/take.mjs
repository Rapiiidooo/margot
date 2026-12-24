// Takes the README's screenshots again, on a made-up workspace that this script serves itself: no agent, no repository, nothing of yours.
//   node docs/screenshots/take.mjs [name ...]
// It drives a Chromium browser with Playwright, which Margot does not need otherwise: PLAYWRIGHT names a folder that has it
// in its node_modules, and BROWSER the browser to open when Playwright has none of its own.
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CI, LINES, SETUP, WS, picture, state, terminal } from './acme.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const HOME = join(HERE, '..', '..');
const { chromium } = createRequire(join(process.env.PLAYWRIGHT || HOME, 'package.json'))('playwright');
// The page and what it asks for.
const TYPES = { 'xterm.css': 'text/css', 'xterm.js': 'text/javascript', 'addon-fit.js': 'text/javascript', 'addon-unicode11.js': 'text/javascript' };
const PAGE = readFileSync(join(HOME, 'index.html'), 'utf8').replace('/*WORKSPACE*/ null', () => JSON.stringify(WS).replaceAll('</', '<\\/'));
let loaded = false;
const server = createServer((asked, answer) => {
  const path = asked.url.slice(1).replace(/^acme\//, '');
  const send = (type, body) => { answer.writeHead(200, { 'Content-Type': type }); answer.end(body); };
  if (TYPES[path]) return send(TYPES[path], readFileSync(join(HOME, 'vendor', path)));
  if (path === 'logo.svg') return send('image/svg+xml', readFileSync(join(HOME, 'logo.svg')));
  if (path.startsWith('file/')) return send('image/svg+xml', picture(LINES[path.slice(5)]));
  if (path === 'ci.json') return send('application/json', JSON.stringify(CI));
  if (path === 'setup.json') return send('application/json', JSON.stringify(SETUP));
  if (asked.method === 'POST' && path === 'screen') {
    let body = '';
    asked.on('data', (part) => { body += part; });
    // The answer stays open, as an agent's does.
    asked.on('end', () => { answer.writeHead(200, { 'Content-Type': 'application/octet-stream', 'X-Screen': 'made-up', 'X-Screen-From': '0' }); answer.write(terminal(JSON.parse(body))); });
    return undefined;
  }
  if (asked.method === 'POST' || path === 'state.json') return send('application/json', JSON.stringify(state(loaded)));
  return send('text/html; charset=utf-8', PAGE);
});

// Each screenshot: its window, its view, what is in it and what is done before it is taken.
const SHOTS = {
  agent: { height: 880, act: (page) => page.click('.column.wip .card').then(() => page.waitForTimeout(1500)) },
  ci: { view: 'ci', height: 1180 },
  media: { view: 'media', height: 860 },
  launch: { height: 860, clip: { x: 0, y: 0, width: 800, height: 620 }, act: (page) => page.click('#apps .agent-row:has-text("API")') },
  models: { height: 860, loaded: true, clip: { x: 1024, y: 0, width: 576, height: 485 }, act: (page) => page.click('#pace') },
  phone: { phone: true, height: 780 },
  'phone-agent': { phone: true, height: 780, act: (page) => page.click('.column.wip .card').then(() => page.waitForTimeout(1500)) },
  releases: { view: 'releases', height: 1160, act: (page) => page.click('[data-id=api]') },
  setup: { height: 1240, loaded: true, act: (page) => page.evaluate(() => openSetup()).then(() => page.waitForTimeout(600)) },
  tasks: { height: 860, loaded: true },
  wide: { view: 'releases', width: 2560, height: 1120, scale: 1 },
  workspaces: { height: 860, clip: { x: 0, y: 0, width: 590, height: 320 }, act: (page) => page.click('#workspace') },
  computers: {
    height: 860, clip: { x: 0, y: 0, width: 590, height: 470 },
    act: async (page) => {
      await page.evaluate(() => {
        WS.computer = 'mac';
        now.all = [...now.all, { id: 'server.api', name: 'API', icon: 'server', color: '#7c6cf0', on: 'server' }, { id: 'server.nightly', name: 'Nightly jobs', icon: 'hammer', color: '#2f9e8f', on: 'server' }];
        now.waiting['server.api'] = 2;
        relisted();
      });
      await page.click('#workspace');
    },
  },
};

await new Promise((ready) => server.listen(0, '127.0.0.1', ready));
const base = `http://localhost:${server.address().port}/acme`;
const browser = await chromium.launch({ executablePath: process.env.BROWSER || undefined });
for (const name of process.argv.length > 2 ? process.argv.slice(2) : Object.keys(SHOTS)) {
  const { phone = false, view = 'tasks', width = phone ? 390 : 1600, height, scale = 2, clip, act } = SHOTS[name];
  loaded = !!SHOTS[name].loaded;
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale, colorScheme: 'dark', locale: 'en-US', isMobile: phone, hasTouch: phone });
  await page.addInitScript(() => localStorage.setItem('margot:setup', '1'));
  await page.goto(`${base}/${view}`);
  await page.waitForFunction(() => !document.getElementById('board').hasAttribute('aria-busy') && document.querySelector('#ci .ended, #tasks .card:not(.ghost)'));
  await page.waitForTimeout(700);
  await act?.(page);
  if (!phone) await page.mouse.move(width - 1, height - 1);
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(HERE, `${name}.png`), clip });
  console.log(`${name}.png`);
  await page.close();
}
await browser.close();
server.closeAllConnections();
server.close();
