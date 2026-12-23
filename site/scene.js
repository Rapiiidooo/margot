// The anamorphosis behind the page: pictures cut into hexagons, three by three as in Margot's logo, each at a depth of its own.
// A fragment is moved along the ray that goes from one eye through it, and grows as it goes away, so that this eye alone sees the picture whole.
import {
  AddEquation, BufferAttribute, CanvasTexture, Color, CustomBlending, DoubleSide, GLSL3, InstancedBufferAttribute, InstancedBufferGeometry, LinearMipmapLinearFilter,
  LinearSRGBColorSpace, Matrix4, Mesh, NoColorSpace, OneFactor, OneMinusSrcAlphaFactor, PerspectiveCamera, Quaternion, Scene, ShaderMaterial, Texture, Vector2, Vector3, Vector4, WebGLRenderer,
} from './vendor/three.js';

export const DIST = 10;  // From an eye to the plane of its picture, in the units of the scene.
const SQ3 = Math.sqrt(3);
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const mix = (a, b, t) => a + (b - a) * t;
export const step = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const seeded = (seed) => () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };

// The logo, as logo.svg draws it, in a square of 24.
export const HIVE = 'M12 4.18L15.55 6.23L15.55 10.33L12 12.38L8.45 10.33L8.45 6.23ZM7.7 11.62L11.25 13.67L11.25 17.77L7.7 19.82L4.15 17.77L4.15 13.67ZM16.3 11.62L19.85 13.67L19.85 17.77L16.3 19.82L12.75 17.77L12.75 13.67Z';
const HIVE_BOX = [3.2, 17.6];  // Where it starts in that square, and its size.

// A hexagon of radius 1, point up: its front, a bevel, its side and its back. Its corners go from sharp, which leave no gap, to round.
function plate(seg = 3, corner = 0.22, bevel = 0.055) {
  const inner = 1 - corner / Math.cos(Math.PI / 6);
  const rim = [];
  for (let i = 0; i < 6; i++) for (let j = 0; j <= seg; j++) {
    const a = Math.PI / 2 - (i * Math.PI) / 3, off = Math.PI / 6 - (j / seg) * (Math.PI / 3);
    const [cx, cy] = [inner * Math.cos(a), inner * Math.sin(a)], d = [Math.cos(a + off), Math.sin(a + off)];
    const reach = corner / Math.cos(Math.PI / 6 - Math.abs(off));
    rim.push({ round: [cx + d[0] * corner, cy + d[1] * corner], sharp: [cx + d[0] * reach, cy + d[1] * reach], d });
  }
  const g = { round: [], sharp: [], deep: [], normal: [], part: [], index: [] };
  const add = ({ round, sharp }, scale, deep, normal, part) => {
    g.round.push(round[0] * scale, round[1] * scale); g.sharp.push(sharp[0] * scale, sharp[1] * scale);
    g.deep.push(deep); g.normal.push(...normal); g.part.push(part);
    return g.deep.length - 1;
  };
  const ring = (scale, deep, normal, part) => rim.map((p) => add(p, scale, deep, normal(p.d), part));
  const zero = { round: [0, 0], sharp: [0, 0] };
  const middle = add(zero, 0, 0, [0, 0, 1], 0), front = ring(1 - bevel, 0, () => [0, 0, 1], 0);
  const slope = [ring(1 - bevel, 0, ([x, y]) => [x * 0.6, y * 0.6, 0.8], 1), ring(1, 0.22, ([x, y]) => [x * 0.8, y * 0.8, 0.6], 1)];
  const side = [ring(1, 0.22, ([x, y]) => [x, y, 0], 2), ring(0.985, 1, ([x, y]) => [x, y, 0], 2)];
  const back = ring(0.985, 1, () => [0, 0, -1], 3), end = add(zero, 0, 1, [0, 0, -1], 3);
  for (let i = 0, n = rim.length; i < n; i++) {
    const j = (i + 1) % n;
    g.index.push(middle, front[j], front[i], end, back[i], back[j]);
    for (const [a, b] of [slope, side]) g.index.push(a[i], a[j], b[i], b[i], a[j], b[j]);
  }
  return g;
}
// The light of a fragment: a tube open at both ends.
function tube(steps) {
  const g = { round: [], sharp: [], deep: [], normal: [], part: [], index: [] };
  for (let s = 0; s <= steps; s++) for (let i = 0; i < 6; i++) {
    const a = Math.PI / 2 - (i * Math.PI) / 3, p = [Math.cos(a), Math.sin(a)];
    g.round.push(...p); g.sharp.push(...p); g.deep.push(s / steps); g.normal.push(...p, 0); g.part.push(4);
    if (s < steps) { const [b, c] = [s * 6 + i, s * 6 + ((i + 1) % 6)]; g.index.push(b, c, b + 6, b + 6, c, c + 6); }
  }
  return g;
}

const PLACE = /* glsl */ `
  uniform mat4 uFrom, uTo;
  uniform float uSizeFrom, uSizeTo, uDist, uFly, uTime, uWind, uGap, uRound;
  uniform vec2 uExtFrom, uExtTo;
  in vec2 aRound, aSharp;
  in float aDeep, aPart;
  in vec3 aNormal;
  in vec4 aCellFrom, aCellTo, aWayFrom, aWayTo;  // The centres of the hexagon and of its fragment; the depth, the light and two chances.

  mat3 spin(vec3 a, float angle) {
    float s = sin(angle), c = cos(angle), o = 1. - c;
    return mat3(o*a.x*a.x+c, o*a.x*a.y+a.z*s, o*a.z*a.x-a.y*s, o*a.x*a.y-a.z*s, o*a.y*a.y+c, o*a.y*a.z+a.x*s, o*a.z*a.x+a.y*s, o*a.y*a.z-a.x*s, o*a.z*a.z+c);
  }
  // A fragment floats along its ray: its eye sees nothing of it.
  float depth(vec4 way) { return way.x * (1. + .04 * sin(uTime * (.2 + way.w * .35) + way.z * 6.2832)); }
  void place(mat4 eye, vec4 cell, vec4 way, float size, vec2 xy, float along, mat3 turn, out vec3 middle, out vec3 arm, out vec2 q) {
    vec2 local = cell.xy + xy * size - cell.zw;
    q = cell.zw + local;
    float k = depth(way);
    middle = (eye * vec4(vec3(cell.zw, -uDist) * k, 1.)).xyz;
    arm = mat3(eye) * turn * (vec3(local * k, 0.) + along * vec3(q / uDist, -1.));
  }
  // One that comes close to the eye gets smaller, so that it does not shut the view.
  float room(vec3 middle) { return smoothstep(.7, 3.6, distance(cameraPosition, middle)); }
  float ease(float t) { return t * t * t * (t * (t * 6. - 15.) + 10.); }
  // Each one leaves in its turn, turns over once on its way, and lands before the eye does.
  float flight() { return ease(clamp(uFly * 1.65 - aWayFrom.w * .65, 0., 1.)); }
  mat3 turning(float e) { return spin(normalize(vec3(aWayFrom.z - .5, aWayFrom.w - .5, (fract(aWayFrom.z * 7.31) - .5) * .4) + 1e-4), e * 6.2832); }
  vec3 gust(float e) { return sin(3.14159 * e) * uWind * vec3(sin(aWayFrom.z * 43.), sin(aWayFrom.w * 71.), sin(aWayFrom.z * 97. + 2.)); }
  // One on its way burns more.
  float glow(float e) { return min(1., mix(aWayFrom.y, aWayTo.y, e) + .4 * sin(3.14159 * e) * step(.05, aWayFrom.y + aWayTo.y)); }
  // The logo's gradient, from the top left to the bottom right of the picture.
  float tone(float e) { vec2 m = mix(aCellFrom.zw / uExtFrom, aCellTo.zw / uExtTo, e); return clamp(.5 + (m.x - m.y) * .55 + (aWayFrom.z - .5) * .14, 0., 1.); }
`;
const SHADE = /* glsl */ `
  precision highp float;
  uniform vec3 uWarm, uCool, uPage;
  uniform float uFog, uNear, uDim, uShade, uSoft;
  uniform vec4 uShadeAt;  // The box where words stand on the screen, in pixels: its centre and half its size.
  float clear() { return 1. - uShade * (1. - smoothstep(0., 1., length(max(abs(gl_FragCoord.xy - uShadeAt.xy) - uShadeAt.zw, 0.)) / uSoft)); }
  vec3 tint(float g) { return mix(uWarm, uCool, g); }
  float veil(vec3 world) { return exp(-max(0., distance(cameraPosition, world) - uNear) * uFog); }
  float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453) - .5; }
`;
const PLATE_VERTEX = /* glsl */ `
  ${PLACE}
  uniform float uThick;
  out vec2 vFrom, vTo;
  out vec3 vWorld, vNormal;
  out float vPart, vDeep, vFly, vTone, vLight;
  void main() {
    float e = flight();
    mat3 turn = turning(e);
    vec2 xy = mix(aSharp, aRound, uRound) * uGap, qa, qb;
    vec3 a, b, armA, armB;
    place(uFrom, aCellFrom, aWayFrom, uSizeFrom, xy, aDeep * uThick, turn, a, armA, qa);
    place(uTo, aCellTo, aWayTo, uSizeTo, xy, aDeep * uThick, turn, b, armB, qb);
    vec3 middle = mix(a, b, e) + gust(e);
    vWorld = middle + mix(armA, armB, e) * room(middle);
    vFrom = vec2(.5 + qa.x / uExtFrom.x, .5 - qa.y / uExtFrom.y); vTo = vec2(.5 + qb.x / uExtTo.x, .5 - qb.y / uExtTo.y);
    vNormal = mix(mat3(uFrom) * turn * aNormal, mat3(uTo) * turn * aNormal, e);
    vPart = aPart; vDeep = aDeep; vFly = e; vTone = tone(e); vLight = glow(e);
    gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.);
  }
`;
const PLATE_FRAGMENT = /* glsl */ `
  ${SHADE}
  uniform sampler2D uMapFrom, uMapTo;
  uniform float uEdge, uLock;
  in vec2 vFrom, vTo;
  in vec3 vWorld, vNormal;
  in float vPart, vDeep, vFly, vTone, vLight;
  out vec4 color;
  // Past its edge, a picture is the page.
  vec3 look(sampler2D map, vec2 at) {
    vec2 room = min(at, 1. - at) / max(fwidth(at), vec2(1e-6));
    return mix(uPage, texture(map, at, -.7).rgb, clamp(min(room.x, room.y) + .5, 0., 1.));
  }
  void main() {
    vec3 face = mix(look(uMapFrom, vFrom), look(uMapTo, vTo), step(.5, vFly));
    vec3 light = tint(vTone), eye = normalize(cameraPosition - vWorld), n = normalize(vNormal);
    float facing = abs(dot(eye, n)), power = mix(.16, 1., vLight) * uDim;
    vec3 c;
    if (vPart < .5) c = face * mix(1., uDim, uEdge) + light * uEdge * uDim * (.05 + .9 * pow(1. - facing, 4.));
    else if (vPart < 1.5) c = mix(face, light * power * (.55 + .9 * pow(max(0., dot(n, normalize(vec3(-.4, .8, .45)))), 3.)), max(uEdge * .92, uLock));
    else if (vPart < 2.5) c = mix(face, light * power * mix(1.1, .22, vDeep), uEdge);
    else c = vec3(.043) + light * power * .1;
    c = mix(uPage, c, mix(1., veil(vWorld), uEdge));
    c = mix(uPage, c + grain(gl_FragCoord.xy) * .01 * uEdge, clear());
    color = vec4(c, 1.);
  }
`;
const TUBE_VERTEX = /* glsl */ `
  ${PLACE}
  uniform float uLength, uToEye;
  out float vDeep, vTone, vLight;
  out vec3 vWorld;
  void main() {
    float e = flight();
    mat3 turn = turning(e);
    vec2 xy = aSharp * .96 * uGap, qa, qb;
    vec3 a, b, armA, armB;
    float along = uToEye > .5 ? 0. : aDeep * uLength;
    place(uFrom, aCellFrom, aWayFrom, uSizeFrom, xy, along * aWayFrom.y, turn, a, armA, qa);
    place(uTo, aCellTo, aWayTo, uSizeTo, xy, along * aWayTo.y, turn, b, armB, qb);
    vec3 middle = mix(a, b, e) + gust(e);
    vWorld = middle + mix(armA, armB, e) * room(middle);
    if (uToEye > .5) vWorld = mix(vWorld, mix(uFrom[3].xyz, uTo[3].xyz, e), aDeep);
    vDeep = aDeep; vTone = tone(e); vLight = glow(e);
    gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.);
  }
`;
const TUBE_FRAGMENT = /* glsl */ `
  ${SHADE}
  uniform float uGlow, uToEye;
  in float vDeep, vTone, vLight;
  in vec3 vWorld;
  out vec4 color;
  void main() {
    float fade = uToEye > .5 ? smoothstep(0., .06, vDeep) * mix(.3, 1., vDeep * vDeep) : pow(1. - vDeep, 2.4);
    float a = fade * uGlow * uDim * (uToEye > .5 ? .35 + vLight * .65 : vLight * vLight) * veil(vWorld) * clear() * smoothstep(.4, 3.5, distance(cameraPosition, vWorld));
    // Laid over rather than added up, many of them reach the colour of the logo and no further.
    color = vec4(tint(vTone) * a * 1.06, a);
  }
`;

export class Stage {
  constructor(canvas, { max, dpr }) {
    this.max = max;
    this.renderer = new WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance', failIfMajorPerformanceCaveat: true });
    this.renderer.outputColorSpace = LinearSRGBColorSpace;  // Colours go through as they are, so that a picture keeps those of its image.
    this.renderer.setClearColor(new Color().setRGB(9 / 255, 9 / 255, 9 / 255, LinearSRGBColorSpace), 1);
    this.dpr = dpr;
    this.scene = new Scene();
    this.camera = new PerspectiveCamera(40, 1, 0.08, 160);
    const u = (value) => ({ value }), raw = (hex) => new Color((hex >> 16) / 255, ((hex >> 8) & 255) / 255, (hex & 255) / 255);
    this.uniforms = {
      uFrom: u(new Matrix4()), uTo: u(new Matrix4()), uSizeFrom: u(1), uSizeTo: u(1), uExtFrom: u(new Vector2(1, 1)), uExtTo: u(new Vector2(1, 1)), uMapFrom: u(null), uMapTo: u(null),
      uDist: u(DIST), uFly: u(0), uTime: u(0), uWind: u(1), uGap: u(1), uRound: u(1), uThick: u(0.1), uEdge: u(1), uLock: u(0),
      uWarm: u(raw(0xff9a5a)), uCool: u(raw(0xe5487f)), uPage: u(raw(0x090909)), uFog: u(0.05), uNear: u(6), uDim: u(1), uShade: u(0), uShadeAt: u(new Vector4(0, 0, 1, 1)), uSoft: u(1),
    };
    const build = (parts) => {
      const g = new InstancedBufferGeometry();
      const set = (name, list, size) => g.setAttribute(name, new BufferAttribute(new Float32Array(list), size));
      set('position', new Array(parts.deep.length * 3).fill(0), 3);
      set('aRound', parts.round, 2); set('aSharp', parts.sharp, 2); set('aDeep', parts.deep, 1); set('aNormal', parts.normal, 3); set('aPart', parts.part, 1);
      g.setIndex(parts.index);
      g.instanceCount = max;
      return g;
    };
    const mesh = (parts, vertexShader, fragmentShader, own = {}, more = {}) => {
      const one = new Mesh(build(parts), new ShaderMaterial({ glslVersion: GLSL3, vertexShader, fragmentShader, uniforms: { ...this.uniforms, ...own }, side: DoubleSide, ...more }));
      one.frustumCulled = false;
      this.scene.add(one);
      return one;
    };
    const over = { transparent: true, depthWrite: false, blending: CustomBlending, blendEquation: AddEquation, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor };
    this.plates = mesh(plate(), PLATE_VERTEX, PLATE_FRAGMENT);
    this.tails = mesh(tube(5), TUBE_VERTEX, TUBE_FRAGMENT, { uLength: u(5), uGlow: u(0.5), uToEye: u(0) }, over);
    this.rays = mesh(tube(4), TUBE_VERTEX, TUBE_FRAGMENT, { uLength: u(1), uGlow: u(0), uToEye: u(1) }, over);
    this.tails.renderOrder = 1; this.rays.renderOrder = 2;
    this.pictures = [];
  }

  resize(w, h) {
    Object.assign(this, { w, h });
    this.renderer.setPixelRatio(this.dpr);
    this.renderer.setSize(w, h, false);
  }

  // Cuts a picture for the eye that stands at `azimuth` and `elevation`. `keep` says which hexagons it needs, `light` how bright one burns.
  cut(i, { azimuth, elevation, width, height, map, size, keep = () => true, light, dust = 0.2, seed = 11 + i }) {
    const rnd = seeded(seed * 7919);
    const at = (q, r) => [SQ3 * size * (q + r / 2), -1.5 * size * r];
    const rows = Math.ceil(height / 2 / (1.5 * size)) + 1, cols = Math.ceil(width / 2 / (SQ3 * size)) + 1;
    const groups = new Map();
    for (let r = -rows; r <= rows; r++) for (let c = -cols; c <= cols; c++) {
      const q = c - Math.floor(r / 2), [x, y] = at(q, r);
      if (Math.abs(x) > width / 2 + size * 0.86 || Math.abs(y) > height / 2 + size || !keep(x, y, size)) continue;
      // Three hexagons that touch, one over two, tile the plane: this one is the top, the left or the right of its fragment.
      const top = [[q, r], [q + 1, r - 1], [q, r - 1]][(((q - r) % 3) + 3) % 3];
      if (!groups.has(`${top}`)) groups.set(`${top}`, { top, own: [] });
      groups.get(`${top}`).own.push([x, y]);
    }
    const list = [];
    const add = (own, center, depth, bright) => { const [a, b, order] = [rnd(), rnd(), center[0] / width + rnd() * 0.5]; for (const cell of own) list.push({ order, cell: [...cell, ...center], way: [depth, bright, a, b] }); };
    for (const { top, own } of groups.values()) {
      const [x, y] = at(...top), center = [x, y - size], chance = rnd();
      add(own, center, rnd() < 0.5 ? mix(0.45, 1, rnd() ** 0.8) : mix(1, 2.2, rnd() ** 1.3), light(...center, chance));
    }
    if (list.length > this.max) list.length = this.max;
    // The others wait far away, dark, around the picture.
    while (list.length < this.max) {
      const a = rnd() * Math.PI * 2, far = (0.55 + rnd() * 1.5) * Math.max(width, height), center = [Math.cos(a) * far, Math.sin(a) * far * 0.8];
      const own = [[0, size], [-SQ3 / 2 * size, -size / 2], [SQ3 / 2 * size, -size / 2]].slice(0, this.max - list.length).map(([x, y]) => [center[0] + x, center[1] + y]);
      add(own, center, rnd() < dust ? mix(0.8, 3, rnd()) : mix(4, 8, rnd()), 0.02);
    }
    list.sort((a, b) => a.order - b.order);
    const cell = new Float32Array(this.max * 4), way = new Float32Array(this.max * 4);
    list.forEach((one, j) => { cell.set(one.cell, j * 4); way.set(one.way, j * 4); });
    const back = new Vector3(Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), Math.cos(azimuth) * Math.cos(elevation));
    const right = new Vector3(0, 1, 0).cross(back).normalize(), up = back.clone().cross(right), eye = back.clone().multiplyScalar(DIST);
    this.pictures[i] = { azimuth, elevation, size, width, height, map, eye, back, matrix: new Matrix4().makeBasis(right, up, back).setPosition(eye), cell: new InstancedBufferAttribute(cell, 4), way: new InstancedBufferAttribute(way, 4) };
    this.pair = '';
  }

  // Draws one moment. `phase` goes from one picture to the next, and the eye is set by angles around `target`.
  show({ phase, azimuth, elevation, radius, target = [0, 0, 0], roll = 0, focal, x, y, tails = 0.5, rays = 0, fog = 0.05, near = 6, dim = 1, shade = 0, words = [0, 0, 1, 1], soft = 60, time = 0 }) {
    const i = Math.min(Math.floor(phase), this.pictures.length - 2), fly = phase - i, u = this.uniforms;
    const [A, B] = [this.pictures[i], this.pictures[i + 1]];
    if (this.pair !== `${i}`) {
      this.pair = `${i}`;
      for (const { geometry: g } of [this.plates, this.tails, this.rays]) { g.setAttribute('aCellFrom', A.cell); g.setAttribute('aWayFrom', A.way); g.setAttribute('aCellTo', B.cell); g.setAttribute('aWayTo', B.way); }
      u.uFrom.value = A.matrix; u.uTo.value = B.matrix; u.uSizeFrom.value = A.size; u.uSizeTo.value = B.size;
      u.uExtFrom.value.set(A.width, A.height); u.uExtTo.value.set(B.width, B.height);
    }
    u.uMapFrom.value = A.map; u.uMapTo.value = B.map;
    const { camera, w, h } = this;
    camera.position.set(target[0] + Math.sin(azimuth) * Math.cos(elevation) * radius, target[1] + Math.sin(elevation) * radius, target[2] + Math.cos(azimuth) * Math.cos(elevation) * radius);
    camera.up.set(0, 1, 0);
    camera.lookAt(...target);
    if (roll) camera.rotateZ(roll);
    camera.fov = (2 * Math.atan(h / 2 / focal) * 180) / Math.PI;
    camera.aspect = w / h;
    camera.setViewOffset(w, h, w / 2 - x, h / 2 - y, w, h);
    camera.updateMatrixWorld();
    // How far this eye is from the one that sees the picture whole: all the light comes from there.
    const off = Math.min(fly < 0.001 ? A.eye.distanceTo(camera.position) : 9, fly > 0.999 ? B.eye.distanceTo(camera.position) : 9) / DIST;
    const edge = step(0.002, 0.1, off), round = step(0.006, 0.16, off);
    Object.entries({ uFly: fly, uTime: time, uEdge: edge, uLock: edge * (1 - edge) * 2.2, uRound: round, uGap: mix(1.035, 0.945, round), uFog: fog, uNear: near, uDim: mix(1, dim, edge), uShade: shade }).forEach(([name, value]) => { u[name].value = value; });
    u.uShadeAt.value.set(words[0], h - words[1], words[2], words[3]).multiplyScalar(this.dpr);
    u.uSoft.value = soft * this.dpr;
    this.tails.material.uniforms.uGlow.value = tails * step(0, 0.05, off);
    this.rays.material.uniforms.uGlow.value = rays;
    this.rays.visible = rays > 0.001;
    this.renderer.render(this.scene, camera);
    return off;
  }

  // Where a point of the scene is on the screen, in pixels, and how far.
  spot(point) {
    const p = new Vector3(...point), far = p.distanceTo(this.camera.position);
    p.project(this.camera);
    return { x: ((p.x + 1) / 2) * this.w, y: ((1 - p.y) / 2) * this.h, far, ahead: p.z < 1 };
  }

  texture(source) {
    const t = source instanceof HTMLCanvasElement ? new CanvasTexture(source) : new Texture(source);
    Object.assign(t, { colorSpace: NoColorSpace, flipY: false, anisotropy: 8, generateMipmaps: true, minFilter: LinearMipmapLinearFilter, needsUpdate: true });
    this.renderer.initTexture(t);
    return t;
  }
}

// The logo as a picture, on the page's own colour, and which hexagons of a cut touch it.
export function hive(pixels) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = pixels;
  const c = canvas.getContext('2d'), path = new Path2D(HIVE), k = pixels / (HIVE_BOX[1] * 1.04), from = HIVE_BOX[0] - HIVE_BOX[1] * 0.02;
  c.fillStyle = '#090909';
  c.fillRect(0, 0, pixels, pixels);
  c.setTransform(k, 0, 0, k, -from * k, -from * k);
  const g = c.createLinearGradient(4, 4, 20, 20);
  g.addColorStop(0, '#ff9a5a'); g.addColorStop(1, '#e5487f');
  Object.assign(c, { fillStyle: g, strokeStyle: g, lineWidth: 1.4, lineJoin: 'round' });
  c.fill(path); c.stroke(path);
  const inside = (x, y) => c.isPointInPath(path, x, y) || c.isPointInStroke(path, x, y);
  const touches = (width) => (x, y, size) => {
    const at = (dx, dy) => inside((0.5 + (x + dx) / width) * pixels, (0.5 - (y + dy) / width) * pixels);
    if (at(0, 0)) return true;
    for (let i = 0; i < 12; i++) { const a = (i * Math.PI) / 6; if (at(Math.cos(a) * size * 0.8, Math.sin(a) * size * 0.8)) return true; }
    return false;
  };
  return { canvas, touches };
}
// How much colour there is around a point of an image, from 0 to 1: what the page colours is what burns.
export function colours(image, size = 160) {
  const canvas = document.createElement('canvas'), h = Math.round((size * image.height) / image.width);
  canvas.width = size; canvas.height = h;
  const c = canvas.getContext('2d', { willReadFrequently: true });
  c.drawImage(image, 0, 0, size, h);
  const { data } = c.getImageData(0, 0, size, h);
  return (u, v) => {
    let most = 0;
    for (let y = -2; y <= 2; y++) for (let x = -2; x <= 2; x++) {
      const i = 4 * (clamp(Math.round(v * h) + y, 0, h - 1) * size + clamp(Math.round(u * size) + x, 0, size - 1));
      most = Math.max(most, Math.max(data[i], data[i + 1], data[i + 2]) - Math.min(data[i], data[i + 1], data[i + 2]));
    }
    return clamp(most / 110);
  };
}
