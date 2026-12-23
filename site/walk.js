// The walk: each stop of the page is a place to stand around the scene. It holds while it is read, and scrolling flies to the next.
import { $, root, narrow, stops, measure, where, dial, frames, bring, leave, release, fit, ordinary, TOP, SCATTER, PLACE, TASKS, MORE } from './page.js';
import { Stage, hive, colours, clamp, mix, step, DIST } from './scene.js';

const drawn = (width, height, draw) => { const c = document.createElement('canvas'); c.width = width; c.height = height; draw(c.getContext('2d')); return c; };
const between = (a, b, e) => Object.fromEntries(Object.keys(a).map((key) => [key, Array.isArray(a[key]) ? a[key].map((x, i) => mix(x, b[key][i], e)) : mix(a[key], b[key], e)]));
const smoother = (t) => t * t * t * (t * (t * 6 - 15) + 10);
// What goes where it is told as a thing that has weight: it starts as gently as it stops.
const weigh = (...at) => ({ at, by: at.map(() => 0) });
function glide({ at, by }, to, pull, dt) {
  const e = Math.exp(-pull * dt);
  to.forEach((goal, i) => { const x = at[i] - goal, c = (by[i] + pull * x) * dt; at[i] = goal + (x + c) * e; by[i] = (by[i] - pull * c) * e; });
}

// Every passage has a way of its own, after what it leads to. `rank` and what starts with a u are for the fragments (scene.js), `walk` is how far the eye goes around the work,
// `dip`, `lift` and `roll` how it moves meanwhile, `words` where the words of a title go, and `go` where the rest of the text does.
const far = (x, y) => Math.hypot(x, y * 0.6), around = ({ x, y }, turn) => { const a = turn * Math.PI / 180; return [x * (Math.cos(a) - 1) - y * Math.sin(a), x * Math.sin(a) + y * (Math.cos(a) - 1), turn]; };
const WAYS = {
  // The logo bursts towards the visitor: everything stands somewhere.
  burst: { rank: far, out: [0, 0, 1.1, 4.6], in: [0, 0, 0, 1.4], uSpread: 0.35, uTumble: 1, uWind: 0.9, walk: 1.15, lift: 0.12, dip: 0.12, go: [0, 120], words: (w, f) => [w.x * 1.3 * f, w.y * 2.6 * f, (w.chance - 0.5) * 60 * f, 1 + 0.9 * f] },
  // Nothing moves but the eye, which steps aside, then goes to the one place.
  aside: { go: [-170, 0], words: (w, f, way) => [(w.x * 0.7 - way * 230) * f, 0, 0, 1] },
  gather: { go: [0, -110], turn: 1, words: (w, f) => [(w.x * 0.9 + (w.row % 2 ? 240 : -240)) * f, w.y * 0.8 * f, 0, 1] },
  // A release goes down the line: each row leaves to the right, and the next comes from the left.
  rails: { rank: (x, y) => { const row = Math.sin(Math.floor((y + 0.5) * 13) * 12.9898) * 43758.5453; return (row - Math.floor(row)) * 1.1 - x * 0.5; }, out: [1.9, 0, 0, 0], in: [-1.9, 0, 0, 0], uCut: 1, uSpread: 1.1, uShrink: 0.3, go: [260, 0], words: (w, f, way) => [way * (430 + 170 * (w.row % 2)) * f, 0, 0, 1] },
  // A hand goes round, and turns over what it passes.
  clock: { rank: (x, y) => (Math.atan2(x, y * 0.7) + Math.PI * 2) % (Math.PI * 2), uCut: 1, uFlip: 1, uHinge: 2, uSpread: 2.4, go: [0, 110], words: (w, f, way) => [...around(w, way * 75 * f), 1] },
  // From the desk to the hand through a tunnel that is theirs alone.
  tunnel: { rank: (x, y, chance) => chance, uTube: 1, uSpread: 0.3, go: [0, -110], words: (w, f) => [(w.toX - w.x) * f * f * 1.6, (w.toY - w.y) * f * f * 1.6, 0, Math.max(0.1, 1 - 1.6 * f)] },
  // A voice.
  wave: { rank: (x) => x, uCut: 1, uFlip: 1, uHinge: 1, uSpread: 1.5, uLift: 1.4, uRipple: 1.5, go: [0, 60], words: (w, f) => [0, Math.sin(w.i * 1.7 + f * 5) * 80 * f, 0, 1] },
  // What is left goes down, and the week fills up again.
  fall: { rank: (x, y, chance) => y + chance * 0.25, out: [0, -1.4, 0, 0], in: [0, 1.4, 0, 0], uCut: 1, uSpread: 1.2, uTumble: 1 },
  // Everything comes home.
  home: { rank: (x, y) => -far(x, y), knot: [0, 0, 0, 0.98], uTumble: 1, uSpread: 0.35, uShrink: 0.4, walk: 1.2, lift: 0.14, dip: 0.2 },
  // A shutter, for what is shown.
  iris: { rank: far, uCut: 1, uShrink: 1, uSpread: 1.7 },
  // Two halves that part.
  curtain: { rank: (x) => -Math.abs(x), uSides: 0.7, uCut: 1, uShrink: 0.9, uSpread: 0.3 },
  // It changes itself, one piece here, another there.
  mosaic: { rank: (x, y) => Math.floor((y + 0.5) * 16) + x, uCut: 1, uFlip: 1, uHinge: 3, uChance: 1, uSpread: 2 },
  // Nothing leaves: it goes under, and comes up again.
  tide: { rank: (x, y) => y, uCut: 1, uLift: -1.6, uShrink: 0.25, uSpread: 1.6 },
  // All of it goes back to where it came from.
  vortex: { rank: (x, y) => -far(x, y), out: [0, 0, 0, 0.8], in: [0, 0, 0, 0.8], uTwist: 9, uSpread: 0.8, uWind: 0.4, walk: 0.9, dip: -0.25, roll: 0.9, go: [0, -110], words: (w, f, way) => [...around(w, -way * 130 * f), 1 - 0.5 * f] },
};

export async function walk() {
  const canvas = $('scene'), small = narrow.matches;
  const stage = new Stage(canvas, { max: small ? 460 : 960, dpr: Math.min(devicePixelRatio, 2) });
  const mark = hive(1200), logo = stage.texture(mark.canvas), blank = stage.texture(drawn(2, 2, (c) => { c.fillStyle = '#19191b'; c.fillRect(0, 0, 2, 2); }));

  // The pictures, once around the work: the logo, four views of Margot, those of the last sentences where there is room for them, and the logo again.
  const views = [...document.querySelectorAll(small ? '.picture .frame' : '.picture .frame, #more .frame')].map((box, i) => {
    const near = box.querySelector('.near'), spot = document.createElement('div');
    spot.className = 'spot';
    near.append(spot);
    return { k: i + 1, at: TASKS + i, box, near, spot, tell: box.parentNode.querySelector('.tell'), facts: [...box.parentNode.querySelectorAll('.facts li')], side: 0, aim: [1, 0, 0], rim: parseFloat(getComputedStyle(near.parentNode).borderRadius), map: blank, bright: () => 0.2 };
  });
  const LAST = views.length + 1;
  // From a stop to the next, then from a picture to the next: the second and the third passages keep the same one.
  const passages = ['burst', 'aside', 'gather', 'rails', 'clock', 'tunnel', ...(small ? ['vortex'] : ['wave', 'fall', 'home', 'iris', 'curtain', 'mosaic', 'tide']), 'vortex'].map((name) => WAYS[name]);
  const ways = passages.filter((way) => way.uSpread).slice(0, LAST);
  stage.ways = ways.map(({ walk, dip, lift, roll, go, words, turn, ...own }) => own);
  const AZIMUTH = [0], ELEVATION = [0];
  ways.forEach(({ walk = 0, lift }, i) => { AZIMUTH.push(AZIMUTH[i] + walk); ELEVATION.push(i === LAST - 1 ? 0 : lift ?? ELEVATION[i]); });

  // The words of a title have depths of their own, and letters that turn with the eye: they line up when the picture does.
  let chance = 7;
  const rnd = () => { chance = (chance * 16807) % 2147483647; return chance / 2147483647; };
  const titles = [...document.querySelectorAll('.words')];
  for (const title of titles) {
    title.setAttribute('aria-label', title.innerText.replace(/\s+/g, ' '));
    title.replaceChildren(...[...title.childNodes].flatMap((node) => (node.nodeType === Node.TEXT_NODE ? node.data.split(' ').flatMap((word) => {
      const one = document.createElement('span');
      Object.assign(one, { textContent: word, ariaHidden: 'true' });
      Object.assign(one.dataset, { deep: ((rnd() < 0.5 ? -1 : 1) * (0.35 + 0.65 * rnd())).toFixed(2), chance: rnd().toFixed(2) });
      return [one, ' '];
    }) : [node])));
  }
  function part(title) {
    const words = [...title.querySelectorAll('span')], boxes = words.map((one) => one.getBoundingClientRect()), rows = [...new Set(boxes.map(({ top }) => Math.round(top)))], pin = title.closest('.pin').getBoundingClientRect();
    const x = (Math.min(...boxes.map(({ left }) => left)) + Math.max(...boxes.map(({ right }) => right))) / 2, y = (Math.min(...boxes.map(({ top }) => top)) + Math.max(...boxes.map(({ bottom }) => bottom))) / 2;
    title.words = words.map((one, i) => {
      const at = boxes[i];
      // A letter seen from the side is narrower: each word keeps the room it takes from the front.
      one.style.width = `${(at.width / parseFloat(getComputedStyle(one).fontSize)).toFixed(4)}em`;
      return { one, i, row: rows.indexOf(Math.round(at.top)), deep: +one.dataset.deep, chance: +one.dataset.chance, x: at.left + at.width / 2 - x, y: at.top + at.height / 2 - y, toX: pin.left + pin.width / 2 - x, toY: pin.top + pin.height / 2 - y };
    });
  }
  // The words of a title on their way: `off` is how far the walk is past it, and the eye turns their letters.
  function speak(title, k, off, x = 0, y = 0) {
    const way = passages[off < 0 ? k - 1 : k] ?? WAYS.gather, f = Math.abs(off), told = `${off.toFixed(4)} ${x.toFixed(3)} ${y.toFixed(3)}`;
    if (title.told === told) return;
    title.told = told;
    title.style.opacity = Math.max(0, 1 - f * 2.1).toFixed(3);
    if (f > 0.5) return;
    for (const w of title.words) {
      const [dx, dy, turn, size] = f ? way.words(w, f, Math.sign(off)) : [0, 0, 0, 1];
      w.one.style.transform = f || x || y ? `translate(${(dx + x * w.deep * 7).toFixed(1)}px, ${(dy + y * w.deep * 5).toFixed(1)}px) rotate(${turn.toFixed(2)}deg) scale(${size.toFixed(3)})` : '';
      w.one.style.fontVariationSettings = `"XROT" ${(x * 24 + (way.turn ? off * 90 : 0)).toFixed(1)}, "YROT" ${(y * 20).toFixed(1)}`;
    }
  }

  // Four tasks of the board, which start where they were, then stay on a fragment until it finds its place.
  const holder = document.createElement('div');
  Object.assign(holder, { id: 'tokens', ariaHidden: 'true' });
  const tokens = [...document.querySelectorAll('.bits li')].map((bit, i) => {
    const slot = bit.querySelector('.token'), card = slot.cloneNode(true), land = (small ? slot.dataset.landSmall : slot.dataset.land)?.split(' ').map((x) => x / 100);
    holder.append(card);
    return { bit, slot, card, land, wish: (small ? [0, 0.33, 0.66, 1] : [0.62, 1, 0.34, 0])[i], said: weigh(0), seen: weigh(0), docked: true };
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
      const { x, y, w: W, h: H } = inPin(view.box);
      view.place = { x: x - W / 2, y: y - H / 2, glass: [x, y, W / 2 + view.side, H / 2] };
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
      ...views.map(({ k, box, tell }) => [stand(k, box, tell && under(tell, 1, 36))]),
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

  const reads = Array.from({ length: stops.length }, () => weigh(0));  // How much of each stop has been read, as the eye follows it.
  const pose = (at) => {
    const own = (k) => between(poses[k][0], poses[k].at(-1), reads[k].at[0]), i = Math.min(Math.floor(at), stops.length - 1), p = at - i;
    if (p < 0.0005) return own(i);
    const a = own(i), b = own(i + 1), e = smoother(p), s = between(a, b, e);
    s.radius *= 1 - (passages[i].dip ?? 0) * Math.sin(Math.PI * e);
    s.roll += (passages[i].roll ?? 0) * Math.sin(Math.PI * e);
    s.phase = mix(a.phase, b.phase, clamp(p / 0.88));  // The fragments are there before the eye.
    return s;
  };

  // The pointer moves the eye. Without one, it goes for a walk and comes back.
  const eye = { ...weigh(0, 0), px: 0, py: 0, last: -1e9 };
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

  // What is said now, what of the picture shows it, and where the view goes for it: as near as the page itself. It goes back before it leaves.
  const turn = ([s, x, y]) => `translate(${x.toFixed(2)}px, ${y.toFixed(2)}px) scale(${s.toFixed(4)})`;
  function show(view, there, read, said) {
    const { box, near, spot, facts, side } = view, used = box.classList.contains('used'), n = facts.length;
    const k = there && !used && said > 0 && said < 1 ? Math.floor(said * n) : -1, lit = k >= 0 ? k : read > 0.5 ? n - 1 : 0;
    if (view.told === `${there} ${used} ${k} ${lit}`) return;
    view.told = `${there} ${used} ${k} ${lit}`;
    facts.forEach((fact, i) => fact.classList.toggle('on', i === lit));
    const { on, onSmall, near: close, nearSmall } = facts[k]?.dataset ?? {}, part = (small ? onSmall : on)?.split(' ').map(Number), to = (small ? nearSmall ?? onSmall : close ?? on)?.split(' ').map((x) => x / 100);
    const W = box.clientWidth, H = box.clientHeight, wide = W + 2 * side;
    view.aim = [1, 0, 0];
    if (to) {
      const s = clamp(Math.min((0.96 * wide) / (to[2] * W), 0.94 / to[3]), 1, (1.12 * parseFloat(small ? box.dataset.sizeSmall : box.dataset.size)) / W);
      view.aim = [s, s * W >= wide ? clamp(W / 2 - (to[0] + to[2] / 2) * W * s, W + side - W * s, -side) : (W - W * s) / 2, clamp(H / 2 - (to[1] + to[3] / 2) * H * s, H - H * s, 0)];
    }
    box.classList.toggle('close', view.aim[0] > 1.02);
    if (part) {
      // One that was out comes in where it is, rather than from where it was.
      if (!spot.classList.contains('lit')) spot.style.transition = 'none';
      Object.assign(spot.style, { left: `${part[0]}%`, top: `${part[1]}%`, width: `${part[2]}%`, height: `${part[3]}%` });
      near.style.setProperty('--s', view.aim[0].toFixed(3));
      spot.offsetWidth;
      spot.style.transition = '';
    }
    spot.classList.toggle('lit', Boolean(part));
  }

  // The view that comes near: how large, and from where in the frame. The scene draws every motion, and the page itself shows over it once nothing moves.
  const lens = { ...weigh(1, 0, 0), view: null, clip: weigh(0) };
  function look(there, dt) {
    const near = (to) => Math.abs(lens.at[0] - to[0]) < 0.001 && Math.hypot(lens.at[1] - to[1], lens.at[2] - to[2]) < 0.4 && Math.hypot(...lens.by) < 4;
    if (there && lens.view !== there && near([1, 0, 0])) Object.assign(lens, weigh(1, 0, 0), { view: there });
    const to = there && lens.view === there ? there.aim : [1, 0, 0], rests = near(to);
    if (rests) Object.assign(lens, weigh(...to)); else glide(lens, to, 6.5, dt);
    if (there && lens.view === there) lens.clip = weigh(1); else glide(lens.clip, [0], 8, dt);
    if (lens.view) Object.assign(lens.view.near.style, { transform: turn(lens.at), willChange: rests ? '' : 'transform' });
    return rests && lens.view === there;
  }

  let still = false;
  const holds = document.querySelectorAll('.hold');
  for (const one of holds) one.onclick = () => {
    still = !still;
    for (const each of holds) { each.setAttribute('aria-pressed', still); each.textContent = still ? 'Move again' : 'Hold still'; }
    if (still) for (const box of frames.keys()) leave(box);
  };

  // The browser moves the page a moment before this code knows: within EDGE pixels of the ends of its hold, the page itself waits for a rest.
  const HINT = $('hint').textContent, ARRIVES = 3200, LATE = 0.042, EDGE = 160, sharp = stage.dpr;
  // When each of the four comes, and how far it has slid.
  const BIT = (k) => 0.02 + k * 0.17, slide = (k, u, said) => (small ? (1 - said) * (k % 2 ? 40 : -40) : (BIT(k) + 0.2 - u) * [200, 320, 260, -260][k]);
  // Near enough is there: a picture a hair from whole would only look broken.
  const snap = (x, from) => x * step(0, from, Math.abs(x)), whole = ([x, y]) => { const k = step(0.03, 0.3, Math.hypot(x, y)); return [x * k, y * k]; };
  const walked = weigh(0);
  let t = 0, seen = -1, clock = 0, before = 0, was = -1, moved = 0, idle = 0, from = 0, pace = 0.016, slow = 0, first = 0, steady = false, gone = false;
  function frame(now) {
    if (gone) return;
    requestAnimationFrame(frame);
    const dt = Math.min(0.05, (now - before) / 1000);
    before = now;
    if (document.hidden || !root.classList.contains('live')) return;
    if (!still) clock += dt;
    let { at, read } = where(scrollY);
    // The page in use keeps its stop a little longer: a wheel that goes past its end is no way to leave it.
    const kept = views.find(({ box }) => box.classList.contains('used')), INSTALL = stops.length - 1;
    if (kept && at !== kept.at && scrollY > stops[kept.at].from - 200 && scrollY < stops[kept.at].to + 200) { read = at < kept.at ? 0 : 1; at = kept.at; }
    glide(walked, [at], 8, dt);
    if (Math.abs(walked.at[0] - at) < 0.002 && Math.abs(walked.by[0]) < 0.02) Object.assign(walked, weigh(at));
    t = walked.at[0];
    reads.forEach((one, k) => glide(one, [at > k ? 1 : at === k ? read : 0], 6, dt));
    const settled = t === at, close = Math.round(t);

    dial(t);
    stops.forEach(({ node }, k) => {
      if (Math.abs(t - k) > 2.6 && Math.abs(seen - k) > 2.6) return;
      node.style.setProperty('--off', (t - k).toFixed(4)); node.style.setProperty('--far', Math.abs(t - k).toFixed(4));
      const [gx, gy] = passages[t < k ? k - 1 : k]?.go ?? [0, -110];
      node.style.setProperty('--gx', gx); node.style.setProperty('--gy', gy);
      const title = node.querySelector(':scope > .pin .words');
      if (title) speak(title, k, t - k, ...(k === TOP || k === INSTALL ? whole(eye.at) : []));
    });
    const chapter = stops[close].node.closest('.stop');
    if (!chapter.classList.contains('now')) { document.querySelector('.stop.now')?.classList.remove('now'); chapter.classList.add('now'); }
    if (!small) $('more').style.setProperty('--out', Math.max(0, MORE - t, t - INSTALL + 1).toFixed(3));
    seen = t;
    if (scrollY !== was) { was = scrollY; moved = now; }
    const there = settled ? views.find((view) => view.at === at) : undefined;
    // What a picture shows is said between its two ends, so that the view has gone back when the page moves on.
    const { from: head, to: foot } = stops[Math.floor(at)], said = (scrollY - head - EDGE * 0.7) / (foot - head - EDGE * 1.7);
    for (const view of views) {
      show(view, view === there, at >= view.at + 1 ? 1 : at >= view.at ? read : 0, said);
      if (Math.abs(t - view.at) > 2.2) leave(view.box);
    }
    const rests = look(there, dt) && there, inside = there && scrollY > head + EDGE && scrollY < foot - EDGE;
    for (const view of views) {
      if (view !== there) release(view.box);
      view.box.classList.toggle('here', view === rests && (inside || now - moved > 180 || view.box.classList.contains('used')));
    }
    idle = rests ? idle || now : 0;
    // The page itself takes a moment to start: it waits for a visitor who has stopped.
    if (rests && !still && Math.min(now - moved, now - idle) > 800) bring(rests.box);
    // A picture that has lined up is drawn, and nothing in it moves.
    if (rests && now - idle > 250 && tokens.every(({ seen: { at: [o] } }) => o < 0.002)) return;

    from ||= now;
    const arrival = t < 0.5 ? snap((1 - clamp((now - from) / ARRIVES)) ** 3, 0.22) : 0, s = pose(t), [x, y] = aim(clock, poses[close <= SCATTER ? TOP : INSTALL][0]);
    if (!still) glide(eye, [x, y], 3.6, dt);
    const down = Math.max(0, scrollY - stops[INSTALL].from);  // The last chapter may be taller than the window: its mark goes up with it.
    s.y -= down; s.words[1] -= down;
    const [ex, ey] = whole(eye.at), [z, zx, zy] = lens.at, place = lens.view?.place ?? { x: 0, y: 0 }, through = ({ x, y, ...more }, k = 1) => ({ ...more, x: place.x + zx + (x - place.x) * z, y: place.y + zy + (y - place.y) * z, s: k * z });
    s.azimuth += ex * 0.3 * s.loose - arrival * 1.1;
    s.elevation += ey * -0.2 * s.loose + arrival * 0.35;
    s.radius *= 1 + arrival * 0.5;
    const off = stage.show({ ...through(s), focal: focal * z, time: clock, clip: lens.clip.at[0], glass: place.glass, rim: lens.view?.rim });
    root.classList.add('drawn');

    const hint = off < 0.012 && aims() && !arrival ? 'There. That is the place.' : HINT;
    if ($('hint').textContent !== hint) $('hint').textContent = hint;
    const u = reads[SCATTER].at[0] + (t - SCATTER) * 0.8;
    const apex = stage.spot(stage.pictures[1].eye.toArray());
    $('eye').style.cssText = t > SCATTER + 0.25 && t < TASKS && apex.ahead ? `opacity: ${(step(SCATTER + 0.3, PLACE, t) * step(1.2, 6, apex.far)).toFixed(3)}; transform: translate(${apex.x.toFixed(1)}px, ${apex.y.toFixed(1)}px) scale(${clamp(27 / apex.far, 0.6, 6).toFixed(3)})` : 'opacity: 0';
    // Each card stands in its sentence until the page goes on, then leaves it, and is in the board's hands once it has landed.
    tokens.forEach((one, k) => {
      const { bit, card, said, seen: visible, start, end, half } = one, on = u > BIT(k) && u < 1.04;
      glide(said, [on ? 1 : 0], 8, dt);
      if (t > SCATTER) one.docked = false;
      else if (said.at[0] > 0.97 || visible.at[0] < 0.03) one.docked = true;
      if (one.docked) visible.at[0] = said.at[0];
      else glide(visible, [(t > SCATTER ? t < (end ? TASKS - 0.02 : crowded ? SCATTER + 0.4 : TASKS - 0.6) : on) ? 1 : 0], 8, dt);
      bit.style.setProperty('--o', said.at[0].toFixed(3));
      bit.style.setProperty('--slide', slide(k, u, said.at[0]).toFixed(1));
      bit.classList.toggle('empty', !one.docked);
      const o = one.docked ? 0 : visible.at[0];
      card.style.opacity = o.toFixed(3);
      if (o < 0.002) return;
      const out = step(SCATTER + 0.02 + k * 0.05, SCATTER + 0.6 + k * 0.05, t), back = end ? step(TASKS - 0.7 + k * 0.03, TASKS - 0.03, t) : 0, spot = stage.spot(one.point);
      let at = between({ ...start, x: start.x + slide(k, u, said.at[0]), y: start.y }, { x: spot.x - half[0] * aloft, y: spot.y - half[1] * aloft, s: aloft }, out);
      if (back) at = between(at, lens.view === views[0] ? through(end, end.s) : end, back);
      card.style.transform = `translate(${at.x.toFixed(1)}px, ${at.y.toFixed(1)}px) scale(${at.s.toFixed(4)})`;
      card.style.setProperty('--lit', back.toFixed(3));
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
    idle = 0;
    for (const box of frames.keys()) fit(box);
  });
  canvas.addEventListener('webglcontextrestored', () => { idle = 0; });
  Object.assign(walked, weigh(where(scrollY).at));
  reads.forEach((one, k) => { one.at[0] = walked.at[0] > k ? 1 : 0; });
  requestAnimationFrame((now) => { before = now; frame(now); });

  for (const view of views) {
    const { box } = view, source = box.dataset.picture ?? (small ? box.querySelector('source').srcset : box.querySelector('img').src);
    const image = await fetch(source).then((r) => r.blob()).then(createImageBitmap);
    // These corners are round on the page, so they are in the scene.
    const radius = view.tell && (18 * image.width) / box.clientWidth;
    view.map = stage.texture(radius ? drawn(image.width, image.height, (c) => { c.fillStyle = '#090909'; c.fillRect(0, 0, image.width, image.height); c.beginPath(); c.roundRect(0, 0, image.width, image.height, radius); c.clip(); c.drawImage(image, 0, 0); }) : image);
    view.bright = colours(image);
    cut(view.k);
    idle = 0;
    if (view.k === 4) root.classList.add('ready');
  }
}
