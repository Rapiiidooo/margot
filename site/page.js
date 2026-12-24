// The page without its scene: where the visitor is, what the bar says of them, and the page of Margot alive in its frames.
// walk.js adds the scene. Without WebGL, or for a visitor who asked for less motion, the chapters follow one another and it is never asked for.
export const $ = (id) => document.getElementById(id);
export const root = document.documentElement;
export const narrow = matchMedia('(max-width: 860px)');
const chapters = [...document.querySelectorAll('main > section')];
export const [TOP, SCATTER, PLACE, TASKS, , , , MORE] = chapters.keys();
const REST = 0.4;  // The share of its turn that a sentence of the last list stays.

// Where the page may stop: its chapters, and each sentence of the last list where the scene draws its picture.
export let stops = [];
export function measure() {
  stops = chapters.flatMap((node) => {
    const { scrollMarginTop, scrollMarginBottom } = getComputedStyle(node), before = -parseFloat(scrollMarginTop), after = -parseFloat(scrollMarginBottom);
    const from = node.getBoundingClientRect().top + scrollY + before, to = Math.max(from, from + node.offsetHeight - before - after - innerHeight);
    if (node.id !== 'more' || narrow.matches || !root.classList.contains('live')) return [{ node, from, to }];
    const lines = [...node.querySelectorAll('ol > li')], turn = (to - from) / (lines.length - 1 + REST);
    return lines.map((line, i) => ({ node: line, from: from + i * turn, to: from + (i + REST) * turn }));
  });
}
measure();

// The page's own links move it, and its address stays bare: one that names a chapter goes there, then loses it.
function go(id, how) {
  const to = $(id);
  if (!to) return;
  to.scrollIntoView(how);
  to.tabIndex = -1;  // The keyboard goes on from there.
  to.focus({ preventScroll: true });
}
function arrive() {
  const id = location.hash.slice(1) || history.state?.at;
  if (location.hash || history.state) history.replaceState(null, '', location.pathname + location.search);
  if (id) go(id, { behavior: 'instant' });
}
arrive();
addEventListener('hashchange', arrive);
addEventListener('load', () => { history.scrollRestoration = 'auto'; });
document.addEventListener('click', (e) => {
  const link = e.target.closest('a[href^="#"]');
  if (!link || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  go(link.hash.slice(1));
});

// A whole number while a stop holds, with the share of it that has gone by.
export function where(y) {
  const i = Math.max(0, stops.findLastIndex((one) => y >= one.from - 1));
  const { from, to } = stops[i], next = stops[i + 1];
  if (y <= to || !next) return { at: i, read: to > from ? Math.min(1, Math.max(0, (y - from) / (to - from))) : 0 };
  return { at: i + Math.min(1, (y - to) / Math.max(1, next.from - to)), read: 1 };
}

// The hexagon around the logo, whose corners are the places to stand.
const corners = [...document.querySelectorAll('.bar li a')];
let corner = -1;
export function dial(at) {
  const last = stops.length - 1, walked = at < TASKS ? at / TASKS : at <= MORE ? at - TASKS + 1 : 5 + (at - MORE) / (last - MORE), now = Math.min(6, Math.floor(walked + 0.02)) % 6;
  document.querySelector('.bar nav').style.setProperty('--at', walked.toFixed(3));
  corners.forEach((one, i) => one.parentNode.classList.toggle('passed', i < walked));
  root.classList.toggle('told', walked > 0.95);
  if (now === corner) return;
  corner = now;
  corners.forEach((one, i) => (i === now ? one.setAttribute('aria-current', 'location') : one.removeAttribute('aria-current')));
  named();
}
const named = (one = corners[corner]) => { $('stand').textContent = one === corners[0] ? '' : one.textContent; };
for (const one of corners) {
  one.onpointerenter = one.onfocus = () => named(one);
  one.onpointerleave = one.onblur = () => named();
}

// The visitor's own state, told as Margot tells an agent's.
const born = performance.now();
let touched = born, mood = 'Reading', since = born;
for (const act of ['scroll', 'pointermove', 'keydown', 'pointerdown']) addEventListener(act, () => { touched = performance.now(); }, { passive: true });
const spell = (ms) => { const s = Math.floor(ms / 1000); return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m`; };
setInterval(() => {
  const now = performance.now(), feel = where(scrollY).at > stops.length - 1.3 ? 'Needs you' : now - touched > 20000 ? 'Idle' : 'Reading';
  if (feel !== mood) { since = feel === 'Idle' ? touched : now; mood = feel; }
  document.querySelector('.you').dataset.mood = $('mood').textContent = mood;
  $('who').textContent = mood === 'Needs you' ? 'Install Margot' : 'Your visit';
  $('spent').textContent = spell(now - (mood === 'Reading' ? born : since));
  $('needs').textContent = mood === 'Needs you' && now - since > 1000 ? spell(now - since) : 'now';
}, 1000);

for (const copy of document.querySelectorAll('.copy')) copy.onclick = async () => {
  await navigator.clipboard.writeText(copy.previousElementSibling.textContent);
  copy.textContent = 'Copied';
  setTimeout(() => { copy.textContent = 'Copy'; }, 2000);
};

// Margot's page itself, over the picture of it. It takes the pointer once the visitor asks for it, as it would hold their scrolling.
export const frames = new Map([...document.querySelectorAll('.frame[data-live]')].map((box) => [box, null]));
const asked = ({ dataset: { live, liveSmall, size, sizeSmall } }) => (narrow.matches ? [liveSmall, sizeSmall] : [live, size]);
const USE = 'This is the real page. Use it', LEAST = 0.88;
export function fit(box) {
  const page = frames.get(box);
  if (!page) return;
  // At rest it is as small as its picture. In use it takes the room around, at a size to be read, and lays itself out for it.
  const used = box.classList.contains('used'), side = used ? parseFloat(box.style.getPropertyValue('--side')) || 0 : 0;
  const wide = box.clientWidth + 2 * side, k = Math.max(wide / parseFloat(asked(box)[1]), used ? LEAST : 0);
  Object.assign(page.style, { left: `${-side}px`, width: `${wide / k}px`, height: `${box.clientHeight / k}px`, transform: `scale(${k})` });
}
// The page is laid out again behind its picture, which stands for it meanwhile.
function lay(box) {
  box.classList.add('turning');
  setTimeout(() => { fit(box); box.classList.remove('turning'); }, 220);
}
export function bring(box) {
  if (!frames.has(box) || frames.get(box)) return;
  const page = document.createElement('iframe');
  Object.assign(page, { src: `live/index.html${asked(box)[0]}`, title: 'The page of Margot, on a made-up workspace', tabIndex: -1 });
  page.onload = () => setTimeout(() => box.classList.add('alive'), 1300);  // It draws its board and its terminal first.
  frames.set(box, page);
  box.querySelector('.near').append(page);
  fit(box);
}
export function release(box) {
  if (!box.classList.contains('used')) return;
  box.classList.remove('used');
  box.querySelector('.hand button').textContent = USE;
  frames.get(box).tabIndex = -1;
  lay(box);
}
export function leave(box) {
  if (!frames.get(box)) return;
  release(box);
  frames.get(box).remove();
  frames.set(box, null);
  box.classList.remove('alive');
}
for (const box of frames.keys()) {
  const hand = document.createElement('div'), use = document.createElement('button'), hint = document.createElement('p');
  hand.className = 'hand';
  Object.assign(use, { type: 'button', textContent: USE });
  hint.textContent = box.dataset.try;
  use.onclick = () => {
    if (box.classList.contains('used')) return release(box);
    bring(box);
    box.classList.add('used');
    use.textContent = 'Done';
    lay(box);
    frames.get(box).tabIndex = 0;
    frames.get(box).focus({ preventScroll: true });
  };
  hand.append(use, hint);
  box.append(hand);
}

export function ordinary() {
  const look = () => { measure(); dial(where(scrollY).at); };
  addEventListener('scroll', look, { passive: true });
  addEventListener('resize', () => { look(); for (const box of frames.keys()) fit(box); });
  look();
}

if (root.classList.contains('live')) import('./walk.js').then(({ walk }) => walk()).catch((e) => { root.classList.remove('live'); console.warn('The scene did not start: the page goes on without it.', e); ordinary(); });
else ordinary();
