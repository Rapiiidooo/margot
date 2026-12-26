// Builds live/, the real page of Margot running inside the site on the made-up workspace of the README's screenshots.
//   node site/make.mjs            builds it: index.html is taken as it is, so the site shows the Margot of the same commit
//   node site/make.mjs pictures   also takes the pictures of img/ again, with Playwright and a browser, as docs/screenshots/take.mjs does, and cwebp
import { spawn } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { dirname, extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as acme from '../docs/screenshots/acme.mjs';

const SITE = dirname(fileURLToPath(import.meta.url));
const HOME = join(SITE, '..');
const LIVE = join(SITE, 'live');

let page = readFileSync(join(HOME, 'index.html'), 'utf8');
// An edit of the page that moves one of these stops the build, rather than the live page.
const swap = (was, now) => {
  if (page.split(was).length !== 2) throw new Error(`index.html has ${page.split(was).length - 1} times: ${was}`);
  page = page.replace(was, () => now);
};
swap('/*WORKSPACE*/ null', 'standIn.WS');
swap('document.cookie = `workspace=${WS.id}; path=/; max-age=31536000; SameSite=Strict`;\n', '');
swap('url(`/file/${one.id}`)', 'standIn.file(one.id)');
swap('<link rel="icon" href="/logo.svg">\n<link rel="apple-touch-icon" href="/icon.png">\n', '<meta name="robots" content="noindex">\n');
swap("{ rel: 'manifest', href: '/manifest.json', crossOrigin: 'use-credentials' }", '{}');
swap('href="/xterm.css"', 'href="xterm.css"');
swap('<script src="/xterm.js"></script>', '<script src="stand-in.js"></script>\n<script src="xterm.js"></script>');
swap('src="/addon-fit.js"', 'src="addon-fit.js"');
swap('src="/addon-unicode11.js"', 'src="addon-unicode11.js"');

const data = readFileSync(join(HOME, 'docs/screenshots/acme.mjs'), 'utf8').replace(/^export /gm, '');
rmSync(LIVE, { recursive: true, force: true });
mkdirSync(LIVE);
writeFileSync(join(LIVE, 'index.html'), page);
writeFileSync(join(LIVE, 'stand-in.js'), `const acme = (() => {\n${data}\nreturn { ${Object.keys(acme).join(', ')} };\n})();\n${readFileSync(join(SITE, 'stand-in.js'), 'utf8')}`);
for (const name of ['xterm.css', 'xterm.js', 'addon-fit.js', 'addon-unicode11.js']) copyFileSync(join(HOME, 'vendor', name), join(LIVE, name));
for (const name of ['logo.svg', 'icon.png']) copyFileSync(join(HOME, name), join(LIVE, name));
console.log(`${LIVE} is built.`);

// The same agent, on a computer and in front of it on a phone, then on the phone alone.
const DEVICE = 'body { margin: 0; background: #090909 } div { position: absolute; box-sizing: border-box; border: 1px solid #3a3a40; background: #000 } img { display: block; width: 100%; height: 100% }';
const DESK = (screen, phone) => `<!doctype html><style>${DEVICE}
  .screen { left: 20px; top: 230px; width: 700px; height: 447px; padding: 11px; border-radius: 22px 22px 0 0 } .screen img { border-radius: 11px }
  .base { left: 0; top: 676px; width: 740px; height: 16px; border-radius: 3px 3px 16px 16px; background: #1d1d20 }
  .phone { right: 0; top: 0; width: 371px; height: 722px; padding: 9px; border-radius: 51px; box-shadow: 0 0 50px 24px rgb(9 9 9 / .8) } .phone img { border-radius: 42px }
</style><div class="screen"><img src="${screen}"></div><div class="base"></div><div class="phone"><img src="${phone}"></div>`;
const HAND = (phone) => `<!doctype html><style>${DEVICE} div { inset: 0; padding: 9px; border-radius: 56px } img { border-radius: 46px }</style><div><img src="${phone}"></div>`;
// The pictures that the fragments of the scene draw: the same page, at the size its frame has in the site.
const PICTURES = {
  tasks: { width: 1600, height: 880, at: '?agent=a1' },
  releases: { width: 1120, height: 820, at: '?view=releases' },
  ci: { width: 1120, height: 820, at: '?view=ci' },
  phone: { width: 980, height: 722, around: DESK, of: [{ width: 1000, height: 625, at: '?agent=a1', scale: 1.352 }, { width: 390, height: 780, at: '?agent=a1', phone: true, scale: 1.8 }] },
  own: { width: 1440, height: 560, at: '?agent=own', part: '#panel' },
  local: { width: 1100, height: 1300, at: '', act: 'openSetup()', part: '#setup-tools + .setup-head, #setup-local', room: 18 },
  'tasks-small': { width: 390, height: 560, at: '', phone: true, scale: 3 },
  'releases-small': { width: 390, height: 560, at: '?view=releases', phone: true, scale: 3 },
  'ci-small': { width: 390, height: 560, at: '?view=ci', phone: true, scale: 3 },
  'phone-small': { width: 410, height: 800, around: HAND, of: [{ width: 390, height: 780, at: '?agent=a1', phone: true }] },
};
const SHOTS = { dictation: [], models: [], workspaces: [], media: ['-crop', '0', '0', '1720', '1138', '-resize', '1360', '900'] };  // The README's own, which docs/screenshots/take.mjs takes.
if (process.argv[2] === 'pictures') {
  const { chromium } = createRequire(join(process.env.PLAYWRIGHT || HOME, 'package.json'))('playwright');
  const webp = (png, name, ...how) => new Promise((done, fail) => { const run = spawn('cwebp', ['-quiet', ...how, '-o', join(SITE, 'img', `${name}.webp`), '--', '-'], { stdio: ['pipe', 'inherit', 'inherit'] }); run.on('error', fail); run.on('close', (code) => (code ? fail(new Error(`cwebp left ${name} with ${code}`)) : done())); run.stdin.end(png); });
  const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
  const server = createServer((asked, answer) => {
    const path = asked.url.split('?')[0];
    const body = existsSync(join(SITE, path)) ? readFileSync(join(SITE, path)) : null;
    answer.writeHead(body === null ? 404 : 200, { 'Content-Type': TYPES[extname(path)] || 'text/html' });
    answer.end(body);
  });
  await new Promise((ready) => server.listen(0, '127.0.0.1', ready));
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ executablePath: process.env.BROWSER || undefined, args: ['--ignore-gpu-blocklist'] });
  mkdirSync(join(SITE, 'img'), { recursive: true });
  await Promise.all(Object.entries(SHOTS).map(([name, how]) => webp(readFileSync(join(HOME, 'docs/screenshots', `${name}.png`)), name, '-q', '86', ...how)));
  const shoot = async ({ width, height, at, around, of, phone = false, scale = 2, act, part, room = 0 }) => {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale, colorScheme: 'dark', locale: 'en-US', isMobile: phone, hasTouch: phone });
    if (of) await page.setContent(around(...(await Promise.all(of.map(shoot))).map((png) => `data:image/png;base64,${png.toString('base64')}`)));
    else await page.goto(`${base}/live/index.html${at}`).then(() => page.waitForTimeout(2500));
    if (act) { await page.evaluate(act); await page.waitForTimeout(700); }
    const box = part && await page.evaluate(([part, room]) => { const all = [...document.querySelectorAll(part)].map((one) => one.getBoundingClientRect()), x = Math.min(...all.map((one) => one.left)) - room, y = Math.min(...all.map((one) => one.top)) - room; return { x, y, width: Math.max(...all.map((one) => one.right)) + room - x, height: Math.max(...all.map((one) => one.bottom)) + room - y }; }, [part, room]);
    const png = await page.screenshot({ clip: box });
    await page.close();
    return png;
  };
  await Promise.all(Object.entries(PICTURES).map(async ([name, how]) => {
    // These flat colours weigh less without a loss than with one. A rounded frame leaves its corners clear.
    await webp(await shoot(how), name, '-lossless', '-z', '9', '-blend_alpha', '0x090909');
    console.log(`img/${name}.webp`);
  }));
  {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, reducedMotion: 'reduce' });
    await page.goto(`${base}/index.html`);
    await webp(await page.locator('.files').screenshot(), 'files', '-lossless', '-z', '9');
    await page.close();
  }
  // What the site shows where its scene does not run, and the card that a link to it unfolds: the scene itself, without the words.
  const STILLS = {
    top: { at: '#top', pointer: [1420, 140], clip: { x: 700, y: 50, width: 740, height: 800 } },
    scatter: { at: '#scatter', clip: { x: 0, y: 50, width: 1440, height: 800 } },
    place: { at: '#place', clip: { x: 0, y: 50, width: 1440, height: 800 } },
    card: { at: '#top', width: 1200, height: 630, pointer: [1190, 90], words: true },
  };
  await Promise.all(Object.entries(STILLS).map(async ([name, { at, pointer = [1, 1], clip, width = 1440, height = 900, words }]) => {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: words ? 1 : 2 });
    await page.goto(`${base}/index.html${at}`);
    await page.addStyleTag({ content: words ? '.bar, .hint, .acts, .free, .lead { visibility: hidden }' : 'main, .bar, #tokens { visibility: hidden }' });
    await page.waitForFunction(() => document.documentElement.classList.contains('ready'));
    await page.waitForTimeout(3600);
    if (words || at === '#top') { await page.mouse.move(...pointer); await page.waitForTimeout(1800); }
    if (words) await page.screenshot({ path: join(SITE, 'img', 'card.jpg'), type: 'jpeg', quality: 88 });
    else await webp(await page.screenshot({ clip }), `still-${name}`, '-q', '82', '-resize', String(Math.round(clip.width * 1.5)), '0');
    await page.close();
  }));
  await browser.close();
  server.closeAllConnections();
  server.close();
}
