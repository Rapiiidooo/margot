// The walk: each stop of the page is a place to stand around the scene. It holds while it is read, and scrolling flies to the next.
import { $, root, narrow, stops, measure, where, dial, frames, bring, leave, release, fit, ordinary, TOP, SCATTER, PLACE, TASKS, MORE } from './page.js';
import { Stage, hive, colours, clamp, mix, step, DIST } from './scene.js';

const drawn = (width, height, draw) => { const c = document.createElement('canvas'); c.width = width; c.height = height; draw(c.getContext('2d')); return c; };
const between = (a, b, e) => Object.fromEntries(Object.keys(a).map((key) => [key, Array.isArray(a[key]) ? a[key].map((x, i) => mix(x, b[key][i], e)) : mix(a[key], b[key], e)]));
const smoother = (t) => t * t * t * (t * (t * 6 - 15) + 10);

export async function walk() {
  const canvas = $('scene'), small = narrow.matches;
  const stage = new Stage(canvas, { max: small ? 460 : 960, dpr: Math.min(devicePixelRatio, 2) });
  const mark = hive(1200), logo = stage.texture(mark.canvas), blank = stage.texture(drawn(2, 2, (c) => { c.fillStyle = '#19191b'; c.fillRect(0, 0, 2, 2); }));

  // The pictures, once around the work: the logo, four views of Margot, those of the last sentences where there is room for them, and the logo again.
  const views = [...document.querySelectorAll(small ? '.picture .frame' : '.picture .frame, #more .frame')].map((box, i) => {
    const near = box.querySelector('.near'), spot = document.createElement('div');
    spot.className = 'spot';
    near.append(spot);
    return { k: i + 1, at: TASKS + i, box, near, spot, tell: box.parentNode.querySelector('.tell'), facts: [...box.parentNode.querySelectorAll('.facts li')], side: 0, map: blank, bright: () => 0.2 };
  });
  const LAST = views.length + 1, ROUND = Math.PI * 2;
  const AZIMUTH = [0, 1.15, 2.2, 3.3, 4.35, ...Array.from({ length: LAST - 5 }, (_, i) => mix(4.35, ROUND, (i + 1) / (LAST - 4))), ROUND];
  const ELEVATION = [0, 0.12, -0.16, 0.14, -0.1, 0.1, -0.08, 0.12, -0.1, 0.08, -0.12, 0.06].slice(0, LAST).concat(0);

  // The words of a title have depths of their own, and letters that turn with the eye: they line up when the picture does.
  let chance = 7;
  const rnd = () => { chance = (chance * 16807) % 2147483647; return chance / 2147483647; };
  const titles = [...document.querySelectorAll('.words')];
  for (const title of titles) {
    title.setAttribute('aria-label', title.innerText.replace(/\s+/g, ' '));
    title.replaceChildren(...[...title.childNodes].flatMap((node) => (node.nodeType === Node.TEXT_NODE ? node.data.split(' ').flatMap((word) => {
      const one = document.createElement('span');
      Object.assign(one, { textContent: word, ariaHidden: 'true' });
      one.style.setProperty('--deep', ((rnd() < 0.5 ? -1 : 1) * (0.35 + 0.65 * rnd())).toFixed(2));
      return [one, ' '];
    }) : [node])));
  }
  // Between two stops, the lines of a title part like the planes they are, one to each side, and their words with them.
  function part(title) {
    const words = [...title.querySelectorAll('span')].map((one) => ({ one, at: one.getBoundingClientRect() })), rows = [...new Set(words.map(({ at }) => Math.round(at.top)))];
    const middle = (Math.min(...words.map(({ at }) => at.left)) + Math.max(...words.map(({ at }) => at.right))) / 2;
    for (const { one, at } of words) {
      const row = rows.indexOf(Math.round(at.top));
      // A letter seen from the side is narrower: each word keeps the room it takes from the front.
      one.style.width = `${(at.width / parseFloat(getComputedStyle(one).fontSize)).toFixed(4)}em`;
      one.style.setProperty('--dx', row % 2 ? 190 : -190);
      one.style.setProperty('--sx', ((at.left + at.width / 2 - middle) * 0.45).toFixed(1));
      one.style.setProperty('--dy', ((row - (rows.length - 1) / 2) * 60).toFixed(1));
    }
  }

  // Four tasks of the board, which start where they were, then stay on a fragment until it finds its place.
  const holder = document.createElement('div');
  Object.assign(holder, { id: 'tokens', ariaHidden: 'true' });
  const tokens = [...document.querySelectorAll('.bits li')].map((bit, i) => {
    const slot = bit.querySelector('.token'), card = slot.cloneNode(true), land = (small ? slot.dataset.landSmall : slot.dataset.land)?.split(' ').map((x) => x / 100);
    holder.append(card);
    return { bit, slot, card, land, wish: (small ? [0, 0.33, 0.66, 1] : [0.62, 1, 0.34, 0])[i] };
  });
  document.body.append(holder);


  let w = 0, h = 0, focal = 1, poses = [];
  let aloft = 1, crowded = false;  // The size of these cards among the fragments, and whether two of them have to leave.
  const inPin = (node) => { const a = node.getBoundingClientRect(), b = node.closest('.pin').getBoundingClientRect(); return { x: a.left - b.left + a.width / 2, y: a.top - b.top + a.height / 2, w: a.width, h: a.height }; };
  function cut(k) {
    const world = (px) => (px * DIST) / focal, own = { azimuth: AZIMUTH[k], elevation: ELEVATION[k] }, view = views[k - 1];
    if (!view) {
      const width = world(inPin((k ? stops.at(-1) : stops[TOP]).node.querySelector('.mark')).w);
      return stage.cut(k, { ...own, width, height: width, map: logo, size: width * (small ? 0.036 : 0.033), keep: mark.touches(width), light: (x, y, c) => 0.45 + c * 0.55, dust: 0.3 });
    }
    const at = inPin(view.box), width = world(at.w), height = world(at.h);
    // Nearly as many hexagons as there are: a few stay around.
    const size = Math.sqrt((width * height) / (stage.max * 0.84 * 1.5 * Math.sqrt(3)));
    return stage.cut(k, { ...own, width, height, map: view.map, size, light: (x, y, c) => clamp(0.1 + view.bright(x / width + 0.5, 0.5 - y / height) * 0.55 + (c > 0.86 ? 0.35 : 0)), dust: 0.1 });
  }
  function layout() {
    root.classList.add('measured');
    w = canvas.clientWidth; h = canvas.clientHeight;
    focal = 1.5 * h;
    stage.resize(w, h);
    if (!small) root.style.setProperty('--zoom', clamp(w / 1290, 1.12, 2).toFixed(3));
    aloft = small ? 0.6 : 0.8 * clamp(w / 1440, 1, 1.8);
    measure();
    titles.forEach(part);
    for (const view of views) {
      // On a phone, what comes near takes the whole width of the page.
      view.side = small ? Math.max(0, (inPin(view.box.parentNode).w - 2 * parseFloat(getComputedStyle(view.box.parentNode).paddingLeft) - view.box.clientWidth) / 2) : 0;
      view.box.style.setProperty('--side', `${view.side}px`);
      view.told = '';
    }
    for (let k = 0; k <= LAST; k++) cut(k);
    const tall = h > w, back = stage.pictures[1].back;
    const free = { roll: 0, target: [0, 0, 0], x: w / 2, y: h / 2, tails: 0.42, rays: 0, fog: 0.045, near: 7, dim: 1, loose: 1, shade: 0, words: [0, h / 2, 1, h / 2], soft: 90 };
    // The fragments go out as they come near words.
    const under = (node, shade, soft, more = 0) => { const at = inPin(node); return { shade, soft, words: [at.x, at.y, at.w / 2 + more, at.h / 2 + more] }; };
    const stand = (k, node, more) => { const at = inPin(node); return { ...free, phase: k, azimuth: AZIMUTH[k], elevation: ELEVATION[k], radius: DIST, x: at.x, y: at.y, loose: 0, ...more }; };
    const facing = (k, { node }) => stand(k, node.querySelector('.mark'), { loose: 1, fog: 0.018, ...under(node.querySelector('.said'), 1, tall ? 40 : 60) });
    const among = { ...free, phase: 1, azimuth: AZIMUTH[1] - 0.95, elevation: 0.3, radius: tall ? 10 : 8.4, x: w * 0.52, tails: 0.42, loose: 0.6, ...under(stops[SCATTER].node.querySelector('h2'), 0.86, tall ? 90 : 260, -20) };
    const beside = { ...free, phase: 1, azimuth: AZIMUTH[1] - Math.PI / 2, elevation: 0.2, radius: tall ? 46 : 27, target: back.toArray().map((x) => x * (tall ? 3 : -0.5)), roll: tall ? Math.PI / 2 : 0, y: h * 0.4, tails: 0, rays: 0.4, fog: 0.012, near: 16, loose: 0.35 };
    // On a phone, the rays meet right above the title.
    if (tall) { const { y, h: high } = inPin(stops[PLACE].node.querySelector('.said')); stage.aim({ ...beside, focal }); beside.y += y - high / 2 - 50 - stage.spot(stage.pictures[1].eye.toArray()).y; }
    const adrift = { ...free, phase: 4.52, azimuth: 5.1, elevation: 0.2, radius: 15, tails: 0.35, fog: 0.05, dim: 0.27, loose: 0.6 };
    // One place for a stop, or two when the eye moves while it is read.
    poses = [
      [facing(0, stops[TOP])],
      [among, { ...among, azimuth: among.azimuth + 0.42, elevation: 0.12, radius: among.radius * 0.93 }],
      [beside, { ...beside, azimuth: beside.azimuth + 0.1, elevation: 0.13, rays: 0.55 }],
      ...views.map(({ k, box, tell }) => [stand(k, box, tell && under(tell, 1, 110, 24))]),
      ...(small ? [[adrift, { ...adrift, phase: 4.6, azimuth: 5.6, elevation: -0.1, radius: 13 }]] : []),
      [facing(LAST, stops.at(-1))],
    ];
    const { cell, way, matrix: { elements: e }, width, height } = stage.pictures[1], board = inPin(views[0].box), design = parseFloat(small ? views[0].box.dataset.sizeSmall : views[0].box.dataset.size);
    const taken = [];
    stage.aim({ ...poses[PLACE][0], focal });
    const apex = stage.spot(stage.pictures[1].eye.toArray());
    // No fragment is nearer to the light than this. Those that land choose first: the others leave where there is no room for four.
    const nearest = (0.47 * DIST * focal) / beside.radius;
    crowded = tall && apex.y - nearest < 305;
    for (const one of [...tokens].sort((a, b) => !a.land - !b.land)) {
      const { slot, card, land, wish } = one, wide = land ? land[2] * design : 270;
      slot.style.width = card.style.width = `${wide}px`;
      const at = inPin(slot), high = card.offsetHeight, W = wide * aloft, H = high * aloft;
      one.start = { x: at.x - at.w / 2, y: at.y - at.h / 2, s: at.w / wide };
      one.end = land && { x: board.x + (land[0] - 0.5) * board.w, y: board.y + (land[1] - 0.5) * board.h, s: board.w / design };
      // It waits on a fragment that draws it, so that both line up at once: the one that is nearest to its turn along the rays, and clear of the others.
      const [x, y] = land ? [land[0] + land[2] / 2 - 0.5, 0.5 - land[1] - land[3] / 2] : [0, 0], [a, b] = land ? [land[2] * 0.45, 0.05] : [0.5, 0.5];
      const turn = tall ? mix(100 + H / 2, apex.y - Math.max(44 + H / 2, nearest), wish) : mix(20 + W / 2, apex.x - 70 - W / 2, wish);
      let least = Infinity, spot;
      for (let j = 0; j < way.count; j++) {
        const off = Math.hypot(Math.max(0, Math.abs(cell.getZ(j) / width - x) - a), Math.max(0, Math.abs(cell.getW(j) / height - y) - b)) * 4;
        if (off > least || way.getX(j) > 2.3) continue;
        const p = [cell.getZ(j), cell.getW(j), -DIST].map((v) => v * way.getX(j)), point = [0, 1, 2].map((k) => e[k] * p[0] + e[4 + k] * p[1] + e[8 + k] * p[2] + e[12 + k]), to = stage.spot(point);
        const out = to.x < W / 2 + 12 || to.x > w - W / 2 - 12 || to.y < H / 2 + 90, clash = taken.some((o) => Math.abs(o.x - to.x) < (o.W + W) / 2 + 24 * aloft && Math.abs(o.y - to.y) < (o.H + H) / 2 + 14 * aloft);
        const cost = off + (out ? 3 : 0) + (clash ? 3 : 0) + (Math.abs(tall ? to.y - turn : to.x - turn) / (tall ? h : w)) * 5;
        if (cost < least) { least = cost; spot = { x: to.x, y: to.y, W, H }; one.point = point; }
      }
      taken.push(spot);
      one.half = [wide / 2, high / 2];
    }
    root.classList.remove('measured');
  }

  // How close the eye passes to the middle of the fragments on its way out of each stop.
  const DIP = [0.12, 0, 0, 0.42, 0.42, 0.36, 0.16];
  function pose(at, read) {
    const i = Math.min(Math.floor(at), stops.length - 1), p = at - i, own = poses[i];
    if (p < 0.0005) return between(own[0], own.at(-1), read);
    const a = own.at(-1), b = poses[i + 1][0], e = smoother(p), s = between(a, b, e);
    s.radius *= 1 - (DIP[i] ?? 0.12) * Math.sin(Math.PI * e);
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

  // A picture that has lined up: its image takes the place of the scene, and the page itself that of the image.
  // The eye then comes near what is being said, as near as the page itself, and goes back before it leaves.
  function show(view, here, read) {
    const { box, near, spot, facts, side } = view, used = box.classList.contains('used'), n = facts.length;
    const k = here && !used && read > 0.05 && read < 0.96 ? Math.min(n - 1, Math.floor(((read - 0.05) / 0.91) * n)) : -1, lit = k >= 0 ? k : read > 0.5 ? n - 1 : 0;
    if (view.told === `${here} ${used} ${k} ${lit}`) return;
    view.told = `${here} ${used} ${k} ${lit}`;
    box.classList.toggle('here', here);
    if (!here) release(box);
    facts.forEach((fact, i) => fact.classList.toggle('on', i === lit));
    const { on, onSmall, near: close, nearSmall } = facts[k]?.dataset ?? {}, part = (small ? onSmall : on)?.split(' ').map(Number), to = (small ? nearSmall ?? onSmall : close ?? on)?.split(' ').map((x) => x / 100);
    const W = box.clientWidth, H = box.clientHeight, wide = W + 2 * side;
    let s = 1, x = 0, y = 0;
    if (to) {
      s = clamp(Math.min((0.96 * wide) / (to[2] * W), 0.94 / to[3]), 1, (1.12 * parseFloat(small ? box.dataset.sizeSmall : box.dataset.size)) / W);
      x = s * W >= wide ? clamp(W / 2 - (to[0] + to[2] / 2) * W * s, W + side - W * s, -side) : (W - W * s) / 2;
      y = clamp(H / 2 - (to[1] + to[3] / 2) * H * s, H - H * s, 0);
    }
    near.style.transform = to ? `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) scale(${s.toFixed(4)})` : '';
    near.style.setProperty('--s', s.toFixed(3));
    box.classList.toggle('close', s > 1.02);
    spot.hidden = !part;
    if (part) Object.assign(spot.style, { left: `${part[0]}%`, top: `${part[1]}%`, width: `${part[2]}%`, height: `${part[3]}%` });
  }

  let still = false;
  const holds = document.querySelectorAll('.hold');
  for (const one of holds) one.onclick = () => {
    still = !still;
    for (const each of holds) { each.setAttribute('aria-pressed', still); each.textContent = still ? 'Move again' : 'Hold still'; }
    if (still) for (const box of frames.keys()) leave(box);
  };

  const HINT = $('hint').textContent, ARRIVES = 3200, LATE = 0.042, sharp = stage.dpr;
  // When each of the four comes, and how far it has slid.
  const BIT = (k) => 0.02 + k * 0.17, slide = (k, u) => (small ? (1 - step(BIT(k), BIT(k) + 0.2, u)) * (k % 2 ? 60 : -60) : (BIT(k) + 0.2 - u) * [200, 320, 260, -260][k]);
  // Near enough is there: a picture a hair from whole would only look broken.
  const snap = (x, from) => x * step(0, from, Math.abs(x)), whole = ({ x, y }) => { const k = step(0.03, 0.3, Math.hypot(x, y)); return [x * k, y * k]; };
  let t = 0, seen = -1, clock = 0, before = 0, held = 0, from = 0, pace = 0.016, slow = 0, first = 0, steady = false, gone = false;
  function frame(now) {
    if (gone) return;
    requestAnimationFrame(frame);
    const dt = Math.min(0.05, (now - before) / 1000);
    before = now;
    if (document.hidden || !root.classList.contains('live')) return;
    if (!still) clock += dt;
    const { at, read } = where(scrollY), far = Math.abs(at - t), INSTALL = stops.length - 1;
    t = far < 0.0004 ? at : t + (at - t) * (1 - Math.exp(-dt * (far > 1.5 ? 3.4 : 6.5)));
    const settled = t === at, close = Math.round(t);

    dial(t);
    stops.forEach(({ node }, k) => {
      if (Math.abs(t - k) > 2.6 && Math.abs(seen - k) > 2.6) return;
      node.style.setProperty('--off', (t - k).toFixed(4)); node.style.setProperty('--far', Math.abs(t - k).toFixed(4));
    });
    if (!small) $('more').style.setProperty('--out', Math.max(0, MORE - t, t - INSTALL + 1).toFixed(3));
    seen = t;
    holder.classList.toggle('landed', settled && at >= TASKS);
    for (const view of views) {
      const here = settled && view.at === at;
      show(view, here, at >= view.at + 1 ? 1 : at >= view.at ? read : 0);
      if (here && !still && held && now - held > 500) bring(view.box);
      if (Math.abs(t - view.at) > 2.2) leave(view.box);
    }
    // While an image stands in for the scene, nothing is drawn behind it.
    if (settled && views.some((view) => view.at === at)) { if (held && now - held > 250) return; held ||= now; } else held = 0;

    from ||= now;
    const arrival = t < 0.5 ? snap((1 - clamp((now - from) / ARRIVES)) ** 3, 0.22) : 0, s = pose(t, read), [x, y] = aim(clock, poses[close <= SCATTER ? TOP : INSTALL][0]);
    if (!still) { const ease = 1 - Math.exp(-dt * 4); eye.x += (x - eye.x) * ease; eye.y += (y - eye.y) * ease; }
    const down = Math.max(0, scrollY - stops[INSTALL].from);  // The last chapter may be taller than the window: its mark goes up with it.
    s.y -= down; s.words[1] -= down;
    const [ex, ey] = whole(eye);
    s.azimuth += ex * 0.3 * s.loose - arrival * 1.1;
    s.elevation += ey * -0.2 * s.loose + arrival * 0.35;
    s.radius *= 1 + arrival * 0.5;
    const off = stage.show({ ...s, focal, time: clock });
    root.classList.add('drawn');

    const hint = off < 0.012 && aims() && !arrival ? 'There. That is the place.' : HINT;
    if ($('hint').textContent !== hint) $('hint').textContent = hint;
    for (const k of [TOP, INSTALL]) { stops[k].node.style.setProperty('--px', (ex - arrival * 1.5).toFixed(3)); stops[k].node.style.setProperty('--py', ey.toFixed(3)); }
    const u = t < SCATTER ? (t - SCATTER) * 0.8 : t > SCATTER ? 1 + (t - SCATTER) * 0.8 : read;
    tokens.forEach(({ bit }, k) => {
      bit.style.setProperty('--o', (step(BIT(k), BIT(k) + 0.12, u) * (1 - step(1.02, 1.16, u))).toFixed(3));
      bit.style.setProperty('--slide', slide(k, u).toFixed(1));
    });
    const apex = stage.spot(stage.pictures[1].eye.toArray()), shown = t > SCATTER + 0.25 && t < TASKS && apex.ahead;
    $('eye').style.cssText = shown ? `opacity: ${(step(SCATTER + 0.3, PLACE, t) * step(1.2, 6, apex.far)).toFixed(3)}; transform: translate(${apex.x.toFixed(1)}px, ${apex.y.toFixed(1)}px) scale(${clamp(27 / apex.far, 0.6, 6).toFixed(3)})` : 'opacity: 0';
    const top = t < SCATTER ? Math.max(0, stops[SCATTER].from - scrollY) : Math.min(0, stops[SCATTER].to - scrollY);
    tokens.forEach((one, k) => {
      const out = step(SCATTER + 0.08 + k * 0.05, SCATTER + 0.62 + k * 0.05, t), back = one.end ? step(TASKS - 0.7 + k * 0.03, TASKS - 0.03, t) : 0;
      const o = (t <= SCATTER ? step(BIT(k), BIT(k) + 0.12, u) : t > TASKS ? 0 : 1) * (one.end ? 1 : 1 - (crowded ? step(SCATTER + 0.3, SCATTER + 0.7, t) : step(TASKS - 0.7, TASKS - 0.4, t)));
      one.card.style.opacity = o.toFixed(3);
      if (!o) return;
      const { start, end, half } = one, spot = stage.spot(one.point), there = { x: spot.x - half[0] * aloft, y: spot.y - half[1] * aloft, s: aloft };
      let at = between({ ...start, x: start.x + slide(k, u), y: start.y + top }, there, out);
      if (back) at = between(at, end, back);
      one.card.style.transform = `translate(${at.x.toFixed(1)}px, ${at.y.toFixed(1)}px) scale(${at.s.toFixed(4)})`;
      one.card.style.setProperty('--lit', back.toFixed(3));
    });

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
      const { node } = stops[close];
      root.classList.remove('live');
      ordinary();
      return node.scrollIntoView({ behavior: 'instant' });
    }
    stage.resize(w, h);
  }

  await document.fonts.ready;
  layout();
  let wide = innerWidth;
  // The other layout has other stops and other pictures.
  narrow.addEventListener('change', () => { if (gone) return; history.scrollRestoration = 'manual'; history.replaceState({ at: stops[Math.round(t)].node.closest('section').id }, ''); location.reload(); });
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
    const { box } = view, source = box.dataset.picture ?? (small ? box.querySelector('source').srcset : box.querySelector('img').src);
    const image = await fetch(source).then((r) => r.blob()).then(createImageBitmap);
    // These corners are round on the page, so they are in the scene.
    const radius = view.tell && (18 * image.width) / box.clientWidth;
    view.map = stage.texture(radius ? drawn(image.width, image.height, (c) => { c.fillStyle = '#090909'; c.fillRect(0, 0, image.width, image.height); c.beginPath(); c.roundRect(0, 0, image.width, image.height, radius); c.clip(); c.drawImage(image, 0, 0); }) : image);
    view.bright = colours(image);
    cut(view.k);
    if (view.k === 4) root.classList.add('ready');
  }
}
