// Each chapter of the page is a place to stand around the scene: it holds while it is read, and scrolling goes from one to the next.
// Without WebGL, or for a visitor who asked for less motion, the chapters follow one another and the scene never starts.
const $ = (id) => document.getElementById(id);
const root = document.documentElement;
const narrow = matchMedia('(max-width: 860px)');
const chapters = ['top', 'scatter', 'place', 'tasks', 'releases', 'ci', 'phone', 'more', 'install'].map($);
const [TOP, SCATTER, PLACE, TASKS, , , , MORE, INSTALL] = chapters.keys();

// Where the page is: a whole number while a chapter holds, with the share of it that has gone by.
let marks = [];
function measure() {
  marks = chapters.map((one) => { const from = one.getBoundingClientRect().top + scrollY; return { from, to: Math.max(from, from + one.offsetHeight - innerHeight) }; });
}
function where(y) {
  const i = Math.max(0, marks.findLastIndex((one) => y >= one.from - 1));
  const { from, to } = marks[i], next = marks[i + 1];
  if (y <= to || !next) return { at: i, read: to > from ? Math.min(1, Math.max(0, (y - from) / (to - from))) : 0 };
  return { at: i + Math.min(1, (y - to) / Math.max(1, next.from - to)), read: 1 };
}

// The hexagon around the logo, whose corners are the places to stand.
const corners = [...document.querySelectorAll('.bar li a')];
let corner = -1;
function dial(at) {
  const walked = at < TASKS ? at / TASKS : at - TASKS + 1, now = Math.min(6, Math.floor(walked + 0.02)) % 6;
  document.querySelector('.bar nav').style.setProperty('--at', walked.toFixed(3));
  corners.forEach((one, i) => one.parentNode.classList.toggle('passed', i < walked));
  if (now === corner) return;
  corner = now;
  corners.forEach((one, i) => (i === now ? one.setAttribute('aria-current', 'location') : one.removeAttribute('aria-current')));
  $('stand').textContent = now ? corners[now].textContent : '';
}

// The visitor's own state, told as Margot tells an agent's.
const born = performance.now();
let touched = born, mood = 'Reading', since = born;
for (const act of ['scroll', 'pointermove', 'keydown', 'pointerdown']) addEventListener(act, () => { touched = performance.now(); }, { passive: true });
const spell = (ms) => { const s = Math.floor(ms / 1000); return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m`; };
setInterval(() => {
  const now = performance.now(), feel = where(scrollY).at > INSTALL - 0.3 ? 'Needs you' : now - touched > 20000 ? 'Idle' : 'Reading';
  if (feel !== mood) { since = feel === 'Idle' ? touched : now; mood = feel; }
  document.querySelector('.you').dataset.mood = $('mood').textContent = mood;
  $('who').textContent = mood === 'Needs you' ? 'Install Margot' : 'Your visit';
  $('spent').textContent = spell(now - (mood === 'Reading' ? born : since));
  $('needs').textContent = mood === 'Needs you' && now - since > 1000 ? spell(now - since) : 'now';
}, 1000);

$('copy').onclick = async () => {
  await navigator.clipboard.writeText(document.querySelector('.code code').textContent);
  $('copy').textContent = 'Copied';
  setTimeout(() => { $('copy').textContent = 'Copy'; }, 2000);
};

// Margot's page itself, over the picture of it. It takes the pointer once the visitor asks for it, as it would hold their scrolling.
const frames = new Map([...document.querySelectorAll('.frame[data-live]')].map((box) => [box, null]));
const asked = ({ dataset: { live, liveSmall, size, sizeSmall } }) => (narrow.matches ? [liveSmall, sizeSmall] : [live, size]);
function fit(box) {
  const page = frames.get(box);
  if (!page) return;
  const [width, height] = asked(box)[1].split(' ').map(Number);
  Object.assign(page.style, { width: `${width}px`, height: `${height}px`, transform: `scale(${box.clientWidth / width})` });
}
function bring(box) {
  if (!frames.has(box) || frames.get(box)) return;
  const page = document.createElement('iframe');
  Object.assign(page, { src: `live/index.html${asked(box)[0]}`, title: 'The page of Margot, on a made-up workspace', tabIndex: -1 });
  page.onload = () => setTimeout(() => box.classList.add('alive'), 1300);  // It draws its board and its terminal first.
  frames.set(box, page);
  box.append(page);
  fit(box);
}
const USE = 'This is the real page. Use it';
function release(box) {
  if (!box.classList.contains('used')) return;
  box.classList.remove('used');
  box.querySelector('.use').textContent = USE;
  frames.get(box).tabIndex = -1;
}
function leave(box) {
  if (!frames.get(box)) return;
  release(box);
  frames.get(box).remove();
  frames.set(box, null);
  box.classList.remove('alive');
}
for (const box of frames.keys()) {
  const use = document.createElement('button');
  Object.assign(use, { type: 'button', className: 'use', textContent: USE });
  use.onclick = () => { if (box.classList.contains('used')) return release(box); bring(box); box.classList.add('used'); use.textContent = 'Done'; frames.get(box).tabIndex = 0; frames.get(box).focus({ preventScroll: true }); };
  box.append(use);
}

if (root.classList.contains('live')) walk().catch((e) => { root.classList.remove('live'); console.warn('The scene did not start: the page goes on without it.', e); ordinary(); });
else ordinary();

function ordinary() {
  const look = () => { measure(); dial(where(scrollY).at); };
  addEventListener('scroll', look, { passive: true });
  addEventListener('resize', () => { look(); for (const box of frames.keys()) fit(box); });
  look();
}

async function walk() {
  const { Stage, hive, colours, clamp, mix, step, DIST } = await import('./scene.js');
  const canvas = $('scene'), small = narrow.matches;
  const stage = new Stage(canvas, { max: small ? 460 : 960, dpr: Math.min(devicePixelRatio, 2) });

  // The pictures in the order the page meets them: the logo, four views of Margot, and the logo again once around.
  const AZIMUTH = [0, 1.15, 2.2, 3.3, 4.35, Math.PI * 2], ELEVATION = [0, 0.12, -0.16, 0.14, -0.1, 0];
  const mark = hive(1200), logo = stage.texture(mark.canvas);
  const blank = (() => { const c = document.createElement('canvas'); c.width = c.height = 2; const x = c.getContext('2d'); x.fillStyle = '#19191b'; x.fillRect(0, 0, 2, 2); return stage.texture(c); })();
  const views = ['tasks', 'releases', 'ci', 'phone'].map((id, i) => {
    const glass = document.createElement('div'), spot = document.createElement('div'), box = $(id).querySelector('.frame');
    glass.className = 'glass'; spot.className = 'spot';
    glass.append(spot); box.append(glass);
    return { k: i + 1, at: chapters.indexOf($(id)), box, spot, facts: [...$(id).querySelectorAll('.facts li')], fact: -1, map: blank, bright: () => 0.2 };
  });

  // The words of a title have depths of their own, and letters that turn with the eye: they line up when the picture does.
  let chance = 7;
  const rnd = () => { chance = (chance * 16807) % 2147483647; return chance / 2147483647; };
  for (const title of document.querySelectorAll('.words')) {
    title.setAttribute('aria-label', title.textContent);
    title.replaceChildren(...title.textContent.split(' ').flatMap((word) => {
      const one = document.createElement('span'), depth = (rnd() < 0.5 ? -1 : 1) * (0.35 + 0.65 * rnd());
      Object.assign(one, { textContent: word, ariaHidden: 'true' });
      one.style.cssText = `--dx: ${Math.round(depth * 300)}; --dy: ${Math.round(depth * -70)}; --fade: ${(1.7 + rnd()).toFixed(2)}`;
      return [one, ' '];
    }));
  }

  let w = 0, h = 0, focal = 1, poses = [];
  const inPin = (node) => { const a = node.getBoundingClientRect(), b = node.closest('.pin').getBoundingClientRect(); return { x: a.left - b.left + a.width / 2, y: a.top - b.top + a.height / 2, w: a.width, h: a.height }; };
  const part = (k, selector) => chapters[k].querySelector(selector);
  function cut(k) {
    const world = (px) => (px * DIST) / focal, own = { azimuth: AZIMUTH[k], elevation: ELEVATION[k] }, view = views[k - 1];
    if (!view) {
      const width = world(inPin(part(k ? INSTALL : TOP, '.mark')).w);
      return stage.cut(k, { ...own, width, height: width, map: logo, size: width * (small ? 0.036 : 0.033), keep: mark.touches(width), light: (x, y, c) => 0.45 + c * 0.55, dust: 0.3 });
    }
    const at = inPin(view.box), width = world(at.w), height = world(at.h);
    // Nearly as many hexagons as there are: a few stay around.
    const size = Math.sqrt((width * height) / (stage.max * 0.84 * 1.5 * Math.sqrt(3)));
    return stage.cut(k, { ...own, width, height, map: view.map, size, light: (x, y, c) => clamp(0.1 + view.bright(x / width + 0.5, 0.5 - y / height) * 0.55 + (c > 0.86 ? 0.35 : 0)), dust: 0.1 });
  }
  function layout() {
    w = canvas.clientWidth; h = canvas.clientHeight;
    focal = 1.5 * h;
    stage.resize(w, h);
    measure();
    for (let k = 0; k < 6; k++) cut(k);
    const tall = h > w, back = stage.pictures[1].back;
    const free = { roll: 0, target: [0, 0, 0], x: w / 2, y: h / 2, tails: 0.55, rays: 0, fog: 0.045, near: 7, dim: 1, loose: 1, shade: 0, words: [0, h / 2, 1, h / 2], soft: 90 };
    // The fragments go out as they come near words.
    const under = (node, shade, soft, more = 0) => { const at = inPin(node); return { shade, soft, words: [at.x, at.y, at.w / 2 + more, at.h / 2 + more] }; };
    const stand = (k, node, more) => { const at = inPin(node); return { ...free, phase: k, azimuth: AZIMUTH[k], elevation: ELEVATION[k], radius: DIST, x: at.x, y: at.y, loose: 0, ...more }; };
    const facing = (k, chapter) => stand(k, part(chapter, '.mark'), { loose: 1, ...under(part(chapter, '.said'), 1, tall ? 40 : 60) });
    const among = { ...free, phase: 1, azimuth: AZIMUTH[1] - 0.95, elevation: 0.3, radius: tall ? 10 : 8.4, x: w * 0.52, tails: 0.6, dim: 0.85, loose: 0.6, ...under(part(SCATTER, 'h2'), 0.86, tall ? 120 : 260, -20) };
    const beside = { ...free, phase: 1, azimuth: AZIMUTH[1] - Math.PI / 2, elevation: 0.2, radius: tall ? 34 : 27, target: back.toArray().map((x) => x * (tall ? 3 : -0.5)), roll: tall ? Math.PI / 2 : 0, y: h * (tall ? 0.36 : 0.4), tails: 0.3, rays: 0.05, fog: 0.012, near: 16, loose: 0.35 };
    const adrift = { ...free, phase: 4.52, azimuth: 5.1, elevation: 0.2, radius: 15, tails: 0.35, fog: 0.05, dim: 0.27, loose: 0.6 };
    // One place for a chapter, or two when the eye moves while it is read.
    poses = [
      [facing(0, TOP)],
      [among, { ...among, azimuth: among.azimuth + 0.42, elevation: 0.12, radius: among.radius * 0.93 }],
      [beside, { ...beside, azimuth: beside.azimuth + 0.1, elevation: 0.13, rays: 0.075 }],
      ...views.map(({ k, box }) => [stand(k, box)]),
      [adrift, { ...adrift, phase: 4.6, azimuth: 5.6, elevation: -0.1, radius: 13 }],
      [facing(5, INSTALL)],
    ];
  }

  const between = (a, b, e) => Object.fromEntries(Object.keys(a).map((key) => [key, Array.isArray(a[key]) ? a[key].map((x, i) => mix(x, b[key][i], e)) : mix(a[key], b[key], e)]));
  const smoother = (t) => t * t * t * (t * (t * 6 - 15) + 10);
  // How close the eye passes to the middle of the fragments on its way out of each chapter.
  const DIP = [0.12, 0, 0, 0.42, 0.42, 0.36, 0.1, 0.2];
  function pose(at, read) {
    const i = Math.min(Math.floor(at), chapters.length - 1), p = at - i, own = poses[i];
    if (p < 0.0005) return between(own[0], own.at(-1), read);
    const a = own.at(-1), b = poses[i + 1][0], e = smoother(p), s = between(a, b, e);
    s.radius *= 1 - DIP[i] * Math.sin(Math.PI * e);
    s.phase = mix(a.phase, b.phase, clamp(p / 0.88));  // The fragments are there before the eye.
    return s;
  }

  // The pointer moves the eye. Without one, it goes for a walk and comes back.
  const eye = { x: 0, y: 0, px: 0, py: 0, last: -1e9 };
  addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') Object.assign(eye, { px: e.clientX, py: e.clientY, last: performance.now() }); }, { passive: true });
  const aims = () => performance.now() - eye.last < 6000;
  function aim(time, focus) {
    if (aims()) {
      const dx = (eye.px - focus.x) / (w * 0.55), dy = (eye.py - focus.y) / (h * 0.75), d = Math.hypot(dx, dy), q = d ? Math.max(0, d - 0.1) / d : 0;
      return [clamp(dx * q, -1, 1), clamp(dy * q, -1, 1)];
    }
    const turn = 11, k = Math.floor(time / turn), away = clamp((time / turn - k - 0.42) / 0.58), s = Math.sin(Math.PI * away) ** 2 * 0.62, a = k * 2.4 + 0.6;
    return [Math.cos(a) * s, Math.sin(a) * s * 0.7];
  }

  // A picture that has lined up: its image takes the place of the scene, the page itself that of the image, and a frame follows what is read.
  function show(view, here, read) {
    view.box.classList.toggle('here', here);
    if (!here) release(view.box);
    const k = Math.min(view.facts.length - 1, Math.floor(read * view.facts.length * 0.999));
    if (k === view.fact) return;
    view.fact = k;
    view.facts.forEach((fact, i) => fact.classList.toggle('on', i === k));
    const on = view.facts[k].dataset[narrow.matches ? 'onSmall' : 'on']?.split(' ');
    view.spot.hidden = !on;
    if (on) Object.assign(view.spot.style, { left: `${on[0]}%`, top: `${on[1]}%`, width: `${on[2]}%`, height: `${on[3]}%` });
  }

  // The sentences that finish the name: the one at its height is lit.
  const lines = [...document.querySelectorAll('.more li')];
  function light() {
    const middle = innerHeight / 2, far = lines.map((one) => { const { top, bottom } = one.getBoundingClientRect(); return Math.max(0, top - middle, middle - bottom); }), least = far.indexOf(Math.min(...far));
    lines.forEach((one, i) => one.classList.toggle('on', i === least));
  }

  let still = false;
  const holds = document.querySelectorAll('.hold');
  for (const one of holds) one.onclick = () => {
    still = !still;
    for (const each of holds) { each.setAttribute('aria-pressed', still); each.textContent = still ? 'Move again' : 'Hold still'; }
    if (still) for (const box of frames.keys()) leave(box);
  };

  const HINT = $('hint').textContent, ARRIVES = 3200, bits = [...document.querySelectorAll('.bits li')];
  const LATE = 0.042, sharp = stage.dpr;
  let t = 0, seen = -1, clock = 0, before = 0, held = 0, from = 0, pace = 0.016, slow = 0, first = 0, steady = false, gone = false;
  function frame(now) {
    if (gone) return;
    requestAnimationFrame(frame);
    const dt = Math.min(0.05, (now - before) / 1000);
    before = now;
    if (document.hidden || !root.classList.contains('live')) return;
    if (!still) clock += dt;
    const { at, read } = where(scrollY), far = Math.abs(at - t);
    t = far < 0.0004 ? at : t + (at - t) * (1 - Math.exp(-dt * (far > 1.5 ? 3.4 : 6.5)));
    const settled = t === at, near = Math.round(t);

    dial(t);
    if (near === MORE) light();
    chapters.forEach((one, k) => {
      if (k === MORE || Math.abs(t - k) > 1.1 && Math.abs(seen - k) > 1.1) return;
      one.style.setProperty('--off', (t - k).toFixed(4)); one.style.setProperty('--far', Math.abs(t - k).toFixed(4));
    });
    seen = t;
    for (const view of views) {
      const here = settled && view.at === at;
      show(view, here, at >= view.at + 1 ? 1 : at >= view.at ? read : 0);
      if (here && !still && held && now - held > 500) bring(view.box);
      if (Math.abs(t - view.at) > 2.2) leave(view.box);
    }
    // While an image stands in for the scene, nothing is drawn behind it.
    if (settled && views.some((view) => view.at === at)) { if (held && now - held > 250) return; held ||= now; } else held = 0;

    from ||= now;
    const arrival = t < 0.5 ? (1 - clamp((now - from) / ARRIVES)) ** 3 : 0, s = pose(t, read), [x, y] = aim(clock, poses[near <= SCATTER ? TOP : INSTALL][0]);
    if (!still) { const ease = 1 - Math.exp(-dt * 4); eye.x += (x - eye.x) * ease; eye.y += (y - eye.y) * ease; }
    const down = Math.max(0, scrollY - marks[INSTALL].from);  // The last chapter may be taller than the window: its mark goes up with it.
    s.y -= down; s.words[1] -= down;
    s.azimuth += eye.x * 0.3 * s.loose - arrival * 1.1;
    s.elevation += eye.y * -0.2 * s.loose + arrival * 0.35;
    s.radius *= 1 + arrival * 0.5;
    const off = stage.show({ ...s, focal, time: clock });
    root.classList.add('drawn');

    const hint = off < 0.012 && aims() && !arrival ? 'There. That is the place.' : HINT;
    if ($('hint').textContent !== hint) $('hint').textContent = hint;
    for (const k of [TOP, INSTALL]) { chapters[k].style.setProperty('--px', (eye.x - arrival * 1.5).toFixed(3)); chapters[k].style.setProperty('--py', eye.y.toFixed(3)); }
    const u = t < SCATTER ? (t - SCATTER) * 0.8 : t > SCATTER ? 1 + (t - SCATTER) * 0.8 : read;
    bits.forEach((one, k) => {
      const start = 0.06 + k * 0.2;
      one.style.setProperty('--o', (step(start, start + 0.1, u) * (1 - step(1.02, 1.16, u))).toFixed(3));
      one.style.setProperty('--slide', ((start + 0.2 - u) * [260, 420, 340, 520][k] * (small ? 0.4 : 1)).toFixed(1));
    });
    const apex = stage.spot(stage.pictures[1].eye.toArray()), shown = t > SCATTER + 0.25 && t < TASKS && apex.ahead;
    $('eye').style.cssText = shown ? `opacity: ${(step(SCATTER + 0.3, PLACE, t) * step(1.2, 6, apex.far)).toFixed(3)}; transform: translate(${apex.x.toFixed(1)}px, ${apex.y.toFixed(1)}px) scale(${clamp(27 / apex.far, 0.6, 6).toFixed(3)})` : 'opacity: 0';

    // A computer that cannot keep up draws fewer pixels, then gets the ordinary page.
    pace += (dt - pace) * 0.06;
    slow = pace > 0.024 ? slow + 1 : 0;
    if (steady || slow < 40) return;
    slow = 0;
    if (first && pace > first * 0.85 && pace < LATE) { stage.dpr = sharp; steady = true; }  // A phone that saves its battery is no faster for them.
    else if (stage.dpr > 1) { first ||= pace; stage.dpr = Math.max(1, stage.dpr - 0.5); }
    else if (pace < LATE) steady = true;
    else {
      gone = true;
      root.classList.remove('live');
      ordinary();
      return chapters[near].scrollIntoView({ behavior: 'instant' });
    }
    stage.resize(w, h);
  }

  await document.fonts.ready;
  // A letter seen from the side is narrower: each word keeps the room it takes from the front.
  for (const word of document.querySelectorAll('.words span')) {
    word.style.fontVariationSettings = 'normal';
    word.style.width = `${(word.getBoundingClientRect().width / parseFloat(getComputedStyle(word).fontSize)).toFixed(4)}em`;
    word.style.fontVariationSettings = '';
  }
  layout();
  let wide = innerWidth;
  addEventListener('resize', () => {
    if (gone) return;
    // A phone lying down has no room for the walk.
    const room = innerHeight > 480, back = room && !root.classList.contains('live');
    root.classList.toggle('live', room);
    if (!room) return measure();
    // A phone's browser hides its own bar while it scrolls: only a new width asks for a new cut.
    if (small && innerWidth === wide && !back) return measure();
    wide = innerWidth;
    layout();
    for (const box of frames.keys()) fit(box);
  });
  t = where(scrollY).at;
  requestAnimationFrame((now) => { before = now; frame(now); });

  for (const view of views) {
    const image = await fetch(narrow.matches ? view.box.querySelector('source').srcset : view.box.querySelector('img').src).then((r) => r.blob()).then(createImageBitmap);
    Object.assign(view, { map: stage.texture(image), bright: colours(image) });
    cut(view.k);
  }
  root.classList.add('ready');
}
