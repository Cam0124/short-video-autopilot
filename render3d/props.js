// Toy-like props built from primitives: rounded edges, smooth curves, soft shading. Every builder returns a Group whose base sits at y=0.
// Scale: 1 unit is about 1 metre; a person is ~0.7 units tall.
import * as THREE from 'three';

import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { soften, rocky, surfaced, fur, glowSprite } from './look.js';

const matCache = new Map();
let envMap = null, night = false;
export function setScene({ env, isNight }) { envMap = env; night = isNight; matCache.clear(); }

// opts.metalness makes a reflective material, everything else is soft clay
export function mat(color, opts = {}) {
  const key = color + JSON.stringify(opts);
  if (!matCache.has(key)) {
    const { metalness, roughness, flatShading = false, ground, rock, surface, pattern, color2, axis, sheen, ...rest } = opts;
    let m;
    if (metalness) m = new THREE.MeshStandardMaterial({ color, metalness, roughness: roughness ?? 0.35, envMap, envMapIntensity: 1.1, ...rest });
    else m = soften(new THREE.MeshLambertMaterial({ color, flatShading, ...rest }), { ground: ground ?? !(rest.emissive || rock), sheen: rock || rest.emissive ? 0 : sheen ?? (surface && surface !== 'paint' ? 0.35 : 1) });
    if (rock) rocky(m); else if (surface && !metalness) surfaced(m, surface, { pattern, color2, axis });
    m.userData.look = { ground: ground ?? !(rest.emissive || rock), rock, surface, own: !!pattern || !!surface && surface !== 'paint' };
    matCache.set(key, m);
  }
  return matCache.get(key);
}

// boxes get bevelled edges and coarse round shapes get enough segments to look round
function refine(geo) {
  const p = geo.parameters || {};
  if (geo.type === 'BoxGeometry') {
    const r = Math.min(0.09, Math.min(p.width, p.height, p.depth) * 0.28);
    return [new RoundedBoxGeometry(p.width, p.height, p.depth, 2, r), false];
  }
  if (geo.type === 'SphereGeometry' && p.widthSegments < 20 && p.thetaLength > 3) return [new THREE.SphereGeometry(p.radius, 20, 14), false];
  if (geo.type === 'CylinderGeometry' && p.radialSegments >= 8) return [new THREE.CylinderGeometry(p.radiusTop, p.radiusBottom, p.height, 22, 1, p.openEnded), false];
  if (geo.type === 'ConeGeometry' && p.radialSegments >= 6) return [new THREE.ConeGeometry(p.radius, p.height, 22), false];
  return [geo, ['ConeGeometry', 'DodecahedronGeometry', 'IcosahedronGeometry'].includes(geo.type)];
}

const MADE_OF = Object.fromEntries([...['#a8713f', '#7a4b2a', '#8f6038', '#b07a46', '#a07a4f', '#8b6a43', '#c79a64', '#8a4f2b', '#7b5133'].map((c) => [c, 'wood']),
  ...['#a9a39b', '#9a948c', '#cfc8bd', '#d8d2dc', '#b9b1c2', '#8a8580', '#b9b2a8'].map((c) => [c, 'stone']), ['#c4775a', 'brick'], ...['#b5533c', '#4a6cf0', '#5a9e57'].map((c) => [c, 'tiles'])]);

export function mesh(geo, color, opts = {}) {
  const made = MADE_OF[color];   // the brown and grey parts of the built-in buildings are planks and masonry
  if (made && !Object.keys(opts).length) { const { width: w, height: h, depth: d } = geo.parameters || {}; opts = { surface: made, axis: d > w && d > h ? 'z' : w > h ? 'x' : 'y' }; }
  const [g, flat] = geo.userData.raw ? [geo, false] : refine(geo);
  const m = new THREE.Mesh(g, mat(color, flat ? { flatShading: true, ...opts } : opts));
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}
export const raw = (geo) => { geo.userData.raw = true; return geo; };
// windows glow warm at night
const glass = () => (night ? ['#ffd27a', { emissive: '#ffab3d', emissiveIntensity: 0.9 }] : ['#8fdcff', { emissive: '#2a7fb0', emissiveIntensity: 0.35 }]);

export function jitter(geo, amount, rng, keepY = false) {
  const p = geo.attributes.position;
  const seen = new Map();
  for (let i = 0; i < p.count; i++) {
    const k = `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`;
    if (!seen.has(k)) seen.set(k, [(rng() - 0.5) * amount, keepY ? 0 : (rng() - 0.5) * amount, (rng() - 0.5) * amount]);
    const d = seen.get(k);
    p.setXYZ(i, p.getX(i) + d[0], p.getY(i) + d[1], p.getZ(i) + d[2]);
  }
  geo.computeVertexNormals();
  return geo;
}

export function at(obj, x, y, z) { obj.position.set(x, y, z); return obj; }

// ---------- nature ----------
// one curved palm leaf: a strip that droops towards the tip, folded along the middle
function frond(len, wide, droop) {
  const pos = [], idx = [], N = 17, spine = (u) => [u * len, 0.28 * Math.sin(u * 2.0) - droop * u * u];
  const tri = (...v) => { const k = pos.length / 3; for (const p of v) pos.push(...p); idx.push(k, k + 1, k + 2); };
  for (let i = 0; i < N; i++) {   // separate leaflets along a curved stem
    const u = 0.06 + (i / N) * 0.94, [x, y] = spine(u), [x2, y2] = spine(Math.min(1, u + 0.075)), w = wide * 1.5 * Math.sin(Math.PI * Math.min(1, 0.16 + u * 0.82));
    for (const s of [-1, 1]) { const tip = [x + w * 0.62, y - w * 0.55, s * w]; if (s > 0) tri([x, y, 0], tip, [x2, y2, 0]); else tri([x, y, 0], [x2, y2, 0], tip); }
  }
  for (let i = 0; i < 9; i++) { const [x, y] = spine(i / 9), [x2, y2] = spine((i + 1) / 9), w = 0.022 * (1 - i / 10); tri([x, y + 0.006, -w], [x, y + 0.006, w], [x2, y2 + 0.006, 0]); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
  return raw(g);
}

export function palm(rng) {
  const g = new THREE.Group();
  const bend = 0.5 + rng() * 0.6, tall = 2.5 + rng() * 0.7, pt = (u) => new THREE.Vector3(bend * u * u, tall * u, 0);
  for (let i = 0; i < 9; i++) {
    const seg = mesh(new THREE.CylinderGeometry(0.15 - i * 0.007, 0.115 - i * 0.006, tall / 9 + 0.03, 10), i % 2 ? '#b98450' : '#a06d3d');
    seg.position.copy(pt((i + 0.5) / 9)); seg.rotation.z = -Math.atan2(2 * bend * ((i + 0.5) / 9), tall); g.add(seg);
  }
  const crown = new THREE.Group(); crown.position.copy(pt(1)); crown.name = 'sway';
  // nine leaves' worth of random numbers: the scenery planted after this palm depends on how many are used
  const luck = Array.from({ length: 27 }, () => rng());
  for (let i = 0; i < 11; i++) {
    const r = (k) => luck[(i * 3 + k) % 27];
    const leaf = mesh(frond(1.35 + r(0) * 0.3, 0.24, 0.75 + r(1) * 0.45), ['#3dbb55', '#2fa04a', '#57cc5e'][i % 3], { side: THREE.DoubleSide });
    leaf.rotation.y = (i / 11) * Math.PI * 2 + r(2) * 0.2; crown.add(leaf);
  }
  for (let i = 0; i < 3; i++) crown.add(at(mesh(new THREE.SphereGeometry(0.11, 8, 6), '#7a4b2a'), Math.cos(i * 2.1) * 0.15, -0.1, Math.sin(i * 2.1) * 0.15));
  g.add(crown);
  return g;
}

export function pine(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.11, 0.16, 0.6, 8), '#86572f'), 0, 0.3, 0));
  const crown = new THREE.Group(); crown.name = 'sway'; crown.position.y = 0.5;
  const shade = ['#23805a', '#2d9966', '#3cb374', '#58c987'];
  for (let i = 0; i < 4; i++) {
    const c = raw(new THREE.ConeGeometry(0.85 - i * 0.18, 0.85, 14, 1)), p = c.attributes.position;
    for (let k = 0; k < p.count; k++) if (p.getY(k) < 0) { const a = Math.atan2(p.getZ(k), p.getX(k)); p.setY(k, p.getY(k) + Math.cos(a * 7) * 0.07); }
    crown.add(at(mesh(c, shade[i]), 0, 0.35 + i * 0.44, 0));
    // sprigs hanging over the rim and up the tier
    const R = 0.85 - i * 0.18, pos = [], nor = [], idx = [];
    for (let k = 0; k < 150; k++) {
      const u = Math.sqrt((k + 0.5) / 150), a = k * 2.39996, r = R * u, y = 0.425 - 0.85 * u, l = 0.13 + 0.05 * Math.sin(k * 3.7), w = 0.045, ca = Math.cos(a), sa = Math.sin(a), n = pos.length / 3;
      for (const [s, o, d] of [[-1, 0, 0], [1, 0, 0], [0, 1, 0]]) { pos.push(ca * (r + o * l * 0.75 + 0.015) - sa * s * w, y - o * l * 0.8 + 0.02, sa * (r + o * l * 0.75 + 0.015) + ca * s * w); nor.push(ca * 0.72, 0.69, sa * 0.72); }
      idx.push(n, n + 2, n + 1, n, n + 1, n + 2);
    }
    const sp = new THREE.BufferGeometry(); sp.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); sp.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); sp.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); sp.setIndex(idx);
    crown.add(at(mesh(raw(sp), new THREE.Color(shade[i]).lerp(new THREE.Color('#9be89a'), 0.28).getStyle()), 0, 0.35 + i * 0.44, 0));
  }
  g.add(crown);
  g.scale.setScalar(0.85 + rng() * 0.45);
  return g;
}

// a ball of leaves: a soft core with small folded leaves standing off it, shaded as one round shape
function foliage(g, r, x, y, z, core, leaf, rng) {
  g.add(at(mesh(puff(r * 0.93, rng), core), x, y, z));
  let seed = Math.round((x * 13.1 + y * 7.7 + z * 5.3 + r) * 1e4); rng = () => { seed = (seed * 16807 + 11) % 2147483647; return Math.abs(seed) / 2147483647; };   // its own numbers, so everything else stays where it was
  const n = Math.round(190 + r * 430), v = new THREE.Vector3(), side = new THREE.Vector3(), up = new THREE.Vector3();
  for (const [part, tone] of [[0, core], [1, leaf], [2, new THREE.Color(leaf).lerp(new THREE.Color('#f4ffb0'), 0.28).getStyle()]]) {
    const pos = [], nor = [], idx = [];
    for (let i = part; i < n; i += 3) {
      const h = 1 - 2 * (i + 0.5) / n, a = i * 2.39996, q = Math.sqrt(1 - h * h), s = r * (0.11 + rng() * 0.07) + 0.022;
      v.set(Math.cos(a) * q, h, Math.sin(a) * q); side.set(rng() - 0.5, rng() - 0.5, rng() - 0.5).cross(v).normalize(); up.crossVectors(v, side).multiplyScalar(0.8).addScaledVector(v, 0.75).normalize();
      const c = v.clone().multiplyScalar(r * (0.86 + rng() * 0.1)), k = pos.length / 3;
      for (const [w, l, out] of [[0, 0, 0], [0.42, 0.75, 0.1], [0, 1.7, 0], [-0.42, 0.75, 0.1]]) { const p = c.clone().addScaledVector(side, w * s).addScaledVector(up, l * s).addScaledVector(v, out * s); pos.push(p.x, p.y, p.z); nor.push(v.x, v.y, v.z); }
      idx.push(k, k + 1, k + 2, k, k + 2, k + 3, k, k + 2, k + 1, k, k + 3, k + 2);
    }
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); geo.setIndex(idx);
    g.add(at(mesh(raw(geo), tone), x, y, z));
  }
}

function puff(r, rng) { return raw(jitterSmooth(new THREE.IcosahedronGeometry(r, 2), r * 0.1, rng)); }
function jitterSmooth(geo, amount, rng) {
  const p = geo.attributes.position, a = rng() * 9, v = new THREE.Vector3(), n = [];
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i); const u = v.clone().normalize();
    v.multiplyScalar(1 + (amount / v.length()) * Math.sin(u.x * 5 + a) * Math.cos(u.y * 4 + a * 2) * 1.4);
    p.setXYZ(i, v.x, v.y, v.z); n.push(u.x, u.y, u.z);
  }
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(n, 3));
  return geo;
}

export function tree(rng) {
  const g = new THREE.Group(), tone = [['#57c04a', '#74d65b'], ['#4bb35d', '#6fd07a'], ['#ff9fb8', '#ffbfd0']][rng() < 0.45 ? 0 : rng() < 0.75 ? 1 : 2];
  g.add(at(mesh(new THREE.CylinderGeometry(0.12, 0.2, 1.1, 10), '#8f6038'), 0, 0.55, 0));
  const crown = new THREE.Group(); crown.name = 'sway'; crown.position.y = 1.1;
  foliage(crown, 0.72, 0, 0.42, 0, tone[0], tone[1], rng);
  for (let i = 0; i < 4; i++) { const a = i * 1.57 + rng(); foliage(crown, 0.42 + rng() * 0.1, Math.cos(a) * 0.5, 0.25 + rng() * 0.35, Math.sin(a) * 0.5, tone[0], tone[1], rng); }
  foliage(crown, 0.45, 0.08, 0.95, 0, tone[0], tone[1], rng);
  if (tone[0] !== '#ff9fb8') for (let i = 0; i < 5; i++) { const a = rng() * 6.28; crown.add(at(mesh(new THREE.SphereGeometry(0.08, 8, 6), '#ff4d4d'), Math.cos(a) * 0.72, 0.2 + rng() * 0.5, Math.sin(a) * 0.72)); }
  g.add(crown);
  g.scale.setScalar(0.9 + rng() * 0.35);
  return g;
}

export function bush(rng) {
  const g = new THREE.Group();
  for (let i = 0; i < 4; i++) foliage(g, 0.26 + rng() * 0.12, (rng() - 0.5) * 0.6, 0.2, (rng() - 0.5) * 0.6, i % 2 ? '#4fb548' : '#3f9f49', i % 2 ? '#72d25c' : '#5cc257', rng);
  for (let i = 0; i < 5; i++) { const a = rng() * 6.28; g.add(at(mesh(new THREE.SphereGeometry(0.05, 6, 5), i % 2 ? '#ff7bac' : '#fff2a8'), Math.cos(a) * 0.35, 0.3 + rng() * 0.15, Math.sin(a) * 0.35)); }
  return g;
}

export function lamp() {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.09, 0.12, 0.12, 10), '#4a4f63'), 0, 0.06, 0));
  g.add(at(mesh(new THREE.CylinderGeometry(0.035, 0.045, 1.2, 8), '#5b6178'), 0, 0.65, 0));
  g.add(at(mesh(new THREE.SphereGeometry(0.13, 10, 8), '#fff0b8', { emissive: '#ffcb57', emissiveIntensity: night ? 1.6 : 0.5 }), 0, 1.32, 0));
  g.add(at(mesh(new THREE.ConeGeometry(0.15, 0.12, 8), '#4a4f63'), 0, 1.46, 0));
  if (night) g.add(at(glowSprite('#ffb84d', 2.2, 0.55), 0, 1.32, 0));
  return g;
}

// merged vertex-coloured geometry for things drawn by the hundred
export function tinted(parts) {
  return mergeGeometries(parts.map(([geo, color, limb]) => {
    const g = geo.index ? geo.toNonIndexed() : geo, c = new THREE.Color(color), n = g.attributes.position.count, a = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) a.set([c.r, c.g, c.b], i * 3);
    g.setAttribute('color', new THREE.BufferAttribute(a, 3)); if (limb !== undefined) g.setAttribute('limb', new THREE.BufferAttribute(new Float32Array(n).fill(limb), 1)); if (g.attributes.uv) g.deleteAttribute('uv');
    return g;
  }));
}

export function rock(rng) {
  const r = mesh(jitter(new THREE.DodecahedronGeometry(0.35 + rng() * 0.3, 0), 0.15, rng), rng() > 0.5 ? '#9a9490' : '#85807b');
  r.position.y = 0.2; r.scale.y = 0.7;
  const g = new THREE.Group(); g.add(r); return g;
}

export function flowers(rng) {
  const g = new THREE.Group();
  const colors = ['#ff6b9a', '#ffd23f', '#ffffff', '#b28dff', '#ff8c42'];
  for (let i = 0; i < 9; i++) {
    const x = (rng() - 0.5) * 1.4, z = (rng() - 0.5) * 1.4;
    const h = 0.24 + (i % 4) * 0.04, color = colors[i % colors.length], head = new THREE.Group(); head.position.set(x, h, z); head.rotation.set(0.35 * Math.sin(i * 2.1), i, 0.35 * Math.cos(i * 1.7)); g.add(head);
    g.add(at(mesh(raw(new THREE.CylinderGeometry(0.012, 0.016, h, 6)), '#3d9142', { ground: false }), x, h / 2, z));
    for (const k of [-1, 1]) { const leaf = at(mesh(raw(new THREE.SphereGeometry(0.06, 8, 6).scale(0.35, 1.6, 0.18)), '#55b84a', { ground: false }), x + k * 0.035, 0.1, z); leaf.rotation.z = -k * 0.6; g.add(leaf); }
    if (i % 3) {   // a daisy
      for (let k = 0; k < 8; k++) { const a = k * 0.7854, petal = at(mesh(raw(new THREE.SphereGeometry(0.05, 10, 6).scale(1.15, 0.3, 0.62)), color, { ground: false }), Math.cos(a) * 0.066, 0.005, Math.sin(a) * 0.066); petal.rotation.set(0, -a, 0.25, 'YXZ'); head.add(petal); }
      head.add(at(mesh(raw(new THREE.SphereGeometry(0.036, 10, 8).scale(1, 0.7, 1)), color === '#ffd23f' ? '#a8642a' : '#ffcf3a', { ground: false }), 0, 0.018, 0));
    } else {   // a tulip
      for (let k = 0; k < 5; k++) { const a = k * 1.2566, petal = at(mesh(raw(new THREE.SphereGeometry(0.05, 10, 8).scale(0.42, 1.35, 0.8)), color, { ground: false }), Math.cos(a) * 0.036, 0.045, Math.sin(a) * 0.036); petal.rotation.set(0, -a, 0.12, 'YXZ'); head.add(petal); }
    }
  }
  return g;
}

// ---------- buildings ----------
// a pitched roof with overhang: a triangle extruded along z
function gable(w, h, d) {
  const sh = new THREE.Shape(); sh.moveTo(-w / 2, 0); sh.lineTo(0, h); sh.lineTo(w / 2, 0); sh.closePath();
  return raw(new THREE.ExtrudeGeometry(sh, { depth: d - 0.08, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.04, bevelSegments: 2 }).translate(0, 0, -(d - 0.08) / 2));
}

export function house(rng, roof = null) {
  const g = new THREE.Group();
  const walls = ['#fff1d6', '#fff8ea', '#ffe3c2', '#ffd9cf'][Math.floor(rng() * 4)];
  roof = roof || ['#f0544f', '#3f8be0', '#f5923e', '#8a5fd6'][Math.floor(rng() * 4)];
  g.add(at(mesh(new THREE.BoxGeometry(1.55, 0.16, 1.35), '#b9b2a8'), 0, 0.08, 0));
  g.add(at(mesh(new THREE.BoxGeometry(1.4, 1.0, 1.2), walls), 0, 0.62, 0));
  for (const x of [-0.68, 0.68]) for (const z of [-0.58, 0.58]) g.add(at(mesh(new THREE.BoxGeometry(0.12, 1.02, 0.12), '#a8713f'), x, 0.62, z));
  g.add(at(mesh(gable(1.34, 0.72, 1.18), walls), 0, 1.1, 0));
  for (const s of [-1, 1]) {   // two tiled roof slabs
    for (let k = 0; k < 3; k++) {
      const tile = mesh(new THREE.BoxGeometry(0.44, 0.1, 1.62), k % 2 ? roof : new THREE.Color(roof).multiplyScalar(0.86).getStyle(), { surface: 'tiles', axis: 'x' });
      const u = (k + 0.5) / 3; tile.position.set(s * (0.05 + u * 0.88), 1.9 - u * 0.92, 0); tile.rotation.z = -s * 0.74; g.add(tile);
    }
  }
  g.add(at(mesh(new THREE.BoxGeometry(0.16, 0.12, 1.66), '#fff4dd'), 0, 1.97, 0));
  g.add(at(mesh(new THREE.BoxGeometry(0.42, 0.68, 0.08), '#fff4dd'), 0, 0.48, 0.61));
  g.add(at(mesh(new THREE.BoxGeometry(0.32, 0.6, 0.08), '#8a4f2b'), 0, 0.45, 0.64));
  g.add(at(mesh(new THREE.SphereGeometry(0.03, 6, 5), '#ffd23f'), 0.1, 0.45, 0.7));
  for (const x of [-0.46, 0.46]) {
    g.add(at(mesh(new THREE.BoxGeometry(0.34, 0.36, 0.06), '#fff4dd'), x, 0.75, 0.61));
    g.add(at(mesh(new THREE.BoxGeometry(0.25, 0.27, 0.06), ...glass()), x, 0.75, 0.635));
    g.add(at(mesh(new THREE.BoxGeometry(0.36, 0.1, 0.14), '#a8713f'), x, 0.52, 0.67));
    for (let i = 0; i < 3; i++) g.add(at(mesh(new THREE.SphereGeometry(0.05, 6, 5), ['#ff5c8a', '#ffd23f', '#ff8c42'][i]), x - 0.1 + i * 0.1, 0.6, 0.69));
  }
  g.add(at(mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.05, 10), ...glass()), 0, 1.42, 0.62)).children.at(-1).rotation.x = Math.PI / 2;
  g.add(at(mesh(new THREE.BoxGeometry(0.24, 0.6, 0.24), '#c4775a'), 0.42, 1.85, -0.25));
  g.add(at(mesh(new THREE.BoxGeometry(0.3, 0.1, 0.3), '#9c5a42'), 0.42, 2.16, -0.25));
  return g;
}

export function farm(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(2.4, 0.12, 1.8), '#7b5133'), 0, 0.06, 0));
  for (let r = 0; r < 4; r++) for (let c = 0; c < 6; c++) {
    const x = -1.0 + c * 0.4, z = -0.65 + r * 0.43, carrot = r % 2;
    g.add(at(mesh(new THREE.SphereGeometry(0.15, 8, 6), '#8f5f3b'), x, 0.1, z));
    if (carrot) g.add(at(mesh(new THREE.ConeGeometry(0.1, 0.22, 8), '#ff8c2e'), x, 0.24, z)).children.at(-1).rotation.x = Math.PI;
    else g.add(at(mesh(new THREE.SphereGeometry(0.14, 8, 6), '#8fdc55'), x, 0.24, z));
    for (let k = 0; k < 3; k++) { const l = mesh(new THREE.ConeGeometry(0.045, 0.26, 4), '#4fbf4a'); l.position.set(x + Math.cos(k * 2.1) * 0.05, 0.42, z + Math.sin(k * 2.1) * 0.05); l.rotation.set(Math.sin(k * 2.1) * 0.5, 0, -Math.cos(k * 2.1) * 0.5); g.add(l); }
  }
  for (const x of [-1.25, 1.25]) g.add(at(mesh(new THREE.BoxGeometry(0.06, 0.4, 1.9), '#a07a4f'), x, 0.2, 0));
  return g;
}

export function windmill(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.45, 0.7, 2.4, 8), '#f1e6d2'), 0, 1.2, 0));
  g.add(at(mesh(new THREE.ConeGeometry(0.6, 0.6, 8), '#b5533c'), 0, 2.7, 0));
  const hub = new THREE.Group(); hub.position.set(0, 2.3, 0.62); hub.name = 'spin';
  for (let i = 0; i < 4; i++) {
    const blade = mesh(new THREE.BoxGeometry(0.22, 1.5, 0.04), '#fff7e8');
    blade.position.y = 0.8; const arm = new THREE.Group(); arm.rotation.z = i * Math.PI / 2; arm.add(blade); hub.add(arm);
  }
  hub.add(mesh(new THREE.SphereGeometry(0.12, 6, 5), '#6b4423'));
  g.add(hub);
  return g;
}

export function tower(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.6, 0.7, 3, 8), '#a9a39b'), 0, 1.5, 0));
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2;
    g.add(at(mesh(new THREE.BoxGeometry(0.25, 0.3, 0.25), '#9a948c'), Math.cos(a) * 0.62, 3.15, Math.sin(a) * 0.62));
  }
  g.add(at(mesh(new THREE.CylinderGeometry(0.03, 0.03, 1.2, 4), '#5a4030'), 0, 3.6, 0));
  const flag = mesh(new THREE.BoxGeometry(0.55, 0.32, 0.02), '#e63946'); flag.position.set(0.28, 4.0, 0); flag.name = 'flag'; g.add(flag);
  return g;
}

export function market(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(1.6, 0.6, 0.8), '#b07a46'), 0, 0.3, 0));
  for (const x of [-0.75, 0.75]) for (const z of [-0.35, 0.35]) g.add(at(mesh(new THREE.CylinderGeometry(0.04, 0.04, 1.3, 4), '#7a4b2a'), x, 0.65, z));
  for (let i = 0; i < 5; i++) g.add(at(mesh(new THREE.BoxGeometry(0.34, 0.06, 1.0), i % 2 ? '#ffffff' : '#e63946'), -0.68 + i * 0.34, 1.35, 0));
  const goods = ['#ff8c42', '#ffd23f', '#8bc34a', '#e63946'];
  for (let i = 0; i < 6; i++) g.add(at(mesh(new THREE.SphereGeometry(0.1, 6, 5), goods[i % 4]), -0.6 + i * 0.24, 0.68, 0.1));
  return g;
}

export function well(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.5, 0.55, 0.5, 10), '#9a948c'), 0, 0.25, 0));
  g.add(at(mesh(new THREE.CylinderGeometry(0.4, 0.4, 0.05, 10), '#3a7bd5', { emissive: '#0b2a55' }), 0, 0.46, 0));
  for (const x of [-0.45, 0.45]) g.add(at(mesh(new THREE.BoxGeometry(0.08, 1.0, 0.08), '#7a4b2a'), x, 0.85, 0));
  const r = mesh(new THREE.ConeGeometry(0.75, 0.45, 4), '#b5533c'); r.rotation.y = Math.PI / 4; r.position.y = 1.5; g.add(r);
  return g;
}

export function lighthouse(rng) {
  const g = new THREE.Group();
  for (let i = 0; i < 5; i++) g.add(at(mesh(new THREE.CylinderGeometry(0.5 - i * 0.05, 0.55 - i * 0.05, 0.7, 10), i % 2 ? '#e63946' : '#fff6ea', { surface: 'brick' }), 0, 0.35 + i * 0.7, 0));
  const iron = '#3a4258', plain = { surface: 'paint', ground: false }, rail = (r, y, w) => { const t = mesh(raw(new THREE.TorusGeometry(r, w, 8, 30)), iron, plain); t.rotation.x = Math.PI / 2; t.position.y = y; g.add(t); };
  g.add(at(mesh(new THREE.CylinderGeometry(0.68, 0.74, 0.22, 20), '#9a948c'), 0, 0.11, 0));
  g.add(at(mesh(new THREE.CylinderGeometry(0.56, 0.42, 0.14, 20), iron, plain), 0, 3.5, 0)); rail(0.54, 3.86, 0.018); rail(0.54, 3.72, 0.012);
  for (let i = 0; i < 12; i++) g.add(at(mesh(raw(new THREE.CylinderGeometry(0.014, 0.014, 0.32, 6)), iron, plain), Math.cos(i * 0.5236) * 0.54, 3.71, Math.sin(i * 0.5236) * 0.54));
  g.add(at(mesh(new THREE.CylinderGeometry(0.27, 0.27, 0.5, 16), '#fff3b0', { emissive: '#ffcc33', emissiveIntensity: 1.2 }), 0, 3.82, 0));
  for (let i = 0; i < 8; i++) g.add(at(mesh(raw(new THREE.CylinderGeometry(0.02, 0.02, 0.52, 6)), iron, plain), Math.cos(i * 0.7854) * 0.31, 3.82, Math.sin(i * 0.7854) * 0.31));
  g.add(at(mesh(raw(new THREE.LatheGeometry([[0.47, 0], [0.4, 0.1], [0.2, 0.32], [0.07, 0.44], [0.001, 0.46]].map(([a, b]) => new THREE.Vector2(a, b)), 26)), '#c8323f', plain), 0, 4.07, 0));
  g.add(at(mesh(new THREE.SphereGeometry(0.075, 12, 10), '#ffd23f', { metalness: 0.6, roughness: 0.3 }), 0, 4.58, 0));
  g.add(at(mesh(new THREE.BoxGeometry(0.44, 0.72, 0.12), '#fff4dd', plain), 0, 0.5, 0.52)); g.add(at(mesh(new THREE.BoxGeometry(0.32, 0.6, 0.12), '#8a4f2b', { surface: 'wood', axis: 'y' }), 0, 0.46, 0.56));
  g.add(at(mesh(new THREE.SphereGeometry(0.03, 8, 6), '#ffd23f'), 0.1, 0.46, 0.64));
  for (const [y, z] of [[1.75, 0.45], [2.75, 0.36]]) { const f = mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.08, 20), '#fff4dd', plain); f.rotation.x = Math.PI / 2 - 0.07; f.position.set(0, y, z); g.add(f); const w = mesh(new THREE.CylinderGeometry(0.105, 0.105, 0.1, 20), ...glass()); w.rotation.x = Math.PI / 2 - 0.07; w.position.set(0, y, z + 0.01); g.add(w); }
  return g;
}

export function statue(rng) {
  const g = new THREE.Group();
  const gold = { metalness: 0.6, roughness: 0.35 };
  g.add(at(mesh(new THREE.BoxGeometry(1, 0.7, 1), '#cfc8bd'), 0, 0.35, 0));
  g.add(at(mesh(new THREE.SphereGeometry(0.45, 10, 8), '#f4b400', gold), 0, 1.15, 0));
  g.add(at(mesh(new THREE.SphereGeometry(0.28, 10, 8), '#f4b400', gold), 0, 1.75, 0));
  g.add(at(mesh(new THREE.ConeGeometry(0.1, 0.25, 4), '#f4b400', gold), 0.25, 1.7, 0.1));
  return g;
}

export function castle(rng) {
  const g = new THREE.Group(), stone = '#d8d2dc', dark = '#b9b1c2';
  g.add(at(mesh(new THREE.BoxGeometry(2.5, 0.25, 2.5), dark), 0, 0.12, 0));
  g.add(at(mesh(new THREE.BoxGeometry(2.2, 1.7, 2.2), stone), 0, 1, 0));
  for (let i = 0; i < 5; i++) for (const z of [-1.02, 1.02]) g.add(at(mesh(new THREE.BoxGeometry(0.24, 0.3, 0.2), stone), -0.7 + i * 0.35, 1.95, z));
  for (const [x, z] of [[-1.1, -1.1], [1.1, -1.1], [-1.1, 1.1], [1.1, 1.1]]) {
    g.add(at(mesh(new THREE.CylinderGeometry(0.42, 0.5, 2.6, 8), stone), x, 1.3, z));
    g.add(at(mesh(new THREE.CylinderGeometry(0.54, 0.44, 0.3, 8), dark), x, 2.65, z));
    g.add(at(mesh(new THREE.ConeGeometry(0.62, 1.1, 8), '#4a6cf0'), x, 3.35, z));
    g.add(at(mesh(new THREE.SphereGeometry(0.09, 8, 6), '#ffd23f'), x, 3.93, z));
    g.add(at(mesh(new THREE.CapsuleGeometry(0.08, 0.18, 4, 10), ...glass()), x * 1.02, 1.95, z + Math.sign(z) * 0.42));
  }
  g.add(at(mesh(new THREE.CylinderGeometry(0.55, 0.6, 1.8, 10), stone), 0, 2.7, -0.2));
  g.add(at(mesh(new THREE.ConeGeometry(0.75, 1.2, 10), '#4a6cf0'), 0, 4.2, -0.2));
  g.add(at(mesh(new THREE.CapsuleGeometry(0.1, 0.2, 4, 10), ...glass()), 0, 2.95, 0.37));
  g.add(at(mesh(new THREE.CapsuleGeometry(0.4, 0.55, 6, 16), dark), 0, 0.55, 0.98));
  g.add(at(mesh(new THREE.CapsuleGeometry(0.31, 0.5, 6, 16), '#8a4f2b'), 0, 0.5, 1.1));
  for (const x of [-0.72, 0.72]) g.add(at(mesh(new THREE.BoxGeometry(0.3, 0.75, 0.05), '#ff4d6d'), x, 1.15, 1.12));
  g.add(at(mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.8, 6), '#8f6038'), 0, 5.1, -0.2));
  const flag = mesh(new THREE.BoxGeometry(0.55, 0.32, 0.03), '#ffd23f'); flag.position.set(0.29, 5.3, -0.2); flag.name = 'flag'; g.add(flag);
  return g;
}

export function rocket(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.55, 0.6, 3.6, 12), '#f5f5f5'), 0, 2.2, 0));
  g.add(at(mesh(new THREE.ConeGeometry(0.55, 1.2, 12), '#e63946'), 0, 4.6, 0));
  for (let i = 0; i < 3; i++) {
    const fin = mesh(new THREE.BoxGeometry(0.08, 1.0, 0.7), '#e63946');
    const a = (i / 3) * Math.PI * 2; fin.position.set(Math.cos(a) * 0.6, 0.8, Math.sin(a) * 0.6); fin.rotation.y = -a; g.add(fin);
  }
  for (let i = 0; i < 3; i++) g.add(at(mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.05, 10), ...glass()), 0, 2.4 + i * 0.6, 0.58)).rotation.x = Math.PI / 2;
  g.add(at(mesh(new THREE.CylinderGeometry(1.1, 1.2, 0.3, 12), '#8a8580'), 0, 0.15, 0));
  return g;
}

export function tent(rng) {
  const g = new THREE.Group(), c = rng() > 0.5 ? ['#ff9f45', '#fff1d6'] : ['#3fb6a8', '#fff1d6'];
  for (let i = 0; i < 5; i++) { const seg = mesh(gable(1.5, 1.15, 0.34), c[i % 2]); seg.position.z = -0.64 + i * 0.32; g.add(seg); }
  g.add(at(mesh(gable(0.62, 0.8, 0.1), '#4a2f22'), 0, 0, 0.79));
  for (const z of [-0.85, 0.85]) g.add(at(mesh(new THREE.CylinderGeometry(0.035, 0.035, 1.4, 6), '#8f6038'), 0, 0.7, z));
  const flag = mesh(new THREE.BoxGeometry(0.34, 0.2, 0.02), '#ff4d6d'); flag.position.set(0.19, 1.42, 0.85); flag.name = 'flag'; g.add(flag);
  g.add(at(mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.5, 10), '#ff6b8a'), 0.62, 0.1, 1.05)).children.at(-1).rotation.z = Math.PI / 2;
  return g;
}

export function campfire(rng) {
  const g = new THREE.Group();
  for (let i = 0; i < 8; i++) { const a = i / 8 * Math.PI * 2; g.add(at(mesh(jitter(new THREE.DodecahedronGeometry(0.14, 0), 0.05, rng), i % 2 ? '#a7a2a8' : '#8d8890'), Math.cos(a) * 0.42, 0.08, Math.sin(a) * 0.42)); }
  for (let i = 0; i < 4; i++) { const l = mesh(new THREE.CylinderGeometry(0.055, 0.065, 0.62, 8), '#8f5f38'); l.position.set(Math.cos(i * 1.57) * 0.13, 0.22, Math.sin(i * 1.57) * 0.13); l.rotation.set(Math.sin(i * 1.57) * -0.75, 0, Math.cos(i * 1.57) * 0.75); g.add(l); }
  const fire = new THREE.Group(); fire.name = 'flicker'; fire.position.y = 0.18;
  for (const [r, h, c] of [[0.24, 0.75, '#ff6a1a'], [0.17, 0.55, '#ffa726'], [0.1, 0.34, '#fff0a0']]) fire.add(at(mesh(new THREE.ConeGeometry(r, h, 10), c, { emissive: c, emissiveIntensity: 0.9 }), 0, h / 2, 0.04 * (0.75 - h)));
  fire.children.forEach((f) => { f.castShadow = false; });
  g.add(fire);
  g.add(at(glowSprite('#ff8a2a', 3.0, night ? 0.75 : 0.4), 0, 0.5, 0));
  return g;
}

export function crate(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), '#b07a46'), 0, 0.3, 0));
  for (const y of [0.05, 0.55]) g.add(at(mesh(new THREE.BoxGeometry(0.62, 0.06, 0.62), '#7a4b2a'), 0, y, 0));
  return g;
}

export function fountain(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.9, 1.0, 0.35, 14), '#cfc8bd'), 0, 0.17, 0));
  g.add(at(mesh(new THREE.CylinderGeometry(0.8, 0.8, 0.05, 14), '#4aa3ff', { emissive: '#0b3a6b' }), 0, 0.34, 0));
  g.add(at(mesh(new THREE.CylinderGeometry(0.12, 0.18, 0.9, 8), '#cfc8bd'), 0, 0.7, 0));
  g.add(at(mesh(new THREE.SphereGeometry(0.22, 8, 6), '#7fc8ff', { emissive: '#1c6bb0', transparent: true, opacity: 0.85 }), 0, 1.2, 0));
  return g;
}

export function dock(rng) {
  const g = new THREE.Group();
  for (let i = 0; i < 6; i++) g.add(at(mesh(new THREE.BoxGeometry(0.9, 0.08, 0.32), i % 2 ? '#a07a4f' : '#8b6a43'), 0, 0.05, i * 0.34));
  return g;
}

export function blimp(rng) {
  const g = new THREE.Group();
  // a patched-up cloth balloon in coloured gores, with ribs, fins, a cabin with lit windows and a turning propeller
  const paint = { surface: 'paint', ground: false }, tone = ['#ff7a45', '#fff1d6', '#3fb6a8', '#fff1d6'];
  for (let i = 0; i < 12; i++) { const m = mesh(raw(new THREE.SphereGeometry(1, 5, 30, (i / 12) * Math.PI * 2, Math.PI / 6).rotateZ(Math.PI / 2).scale(2.2, 0.95, 0.95)), tone[i % 4], { surface: 'cloth', axis: 'x', ground: false }); m.position.y = 2.2; g.add(m); }
  for (const x of [-1.35, -0.45, 0.45, 1.35]) { const r = 0.955 * Math.sqrt(1 - (x / 2.2) ** 2), t = mesh(raw(new THREE.TorusGeometry(r, 0.026, 8, 44)), '#8a5a34', paint); t.rotation.y = Math.PI / 2; t.position.set(x, 2.2, 0); g.add(t); }
  for (const a of [0, 1, 2, 3]) { const f = mesh(raw(new THREE.ExtrudeGeometry(new THREE.Shape([[0, 0], [0.75, 0], [0.12, 0.62], [-0.12, 0.62]].map(([x, y]) => new THREE.Vector2(x, y))), { depth: 0.05, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.02, bevelSegments: 2 }).translate(0, 0.42, -0.025).rotateX(a * Math.PI / 2)), '#e63946', paint); f.position.set(-2.0, 2.2, 0); g.add(f); }
  g.add(at(mesh(new THREE.SphereGeometry(0.12, 12, 10), '#ffd23f', { metalness: 0.6, roughness: 0.3 }), 2.2, 2.2, 0));
  g.add(at(mesh(new THREE.BoxGeometry(1.5, 0.5, 0.62), '#7a4b2a', { surface: 'wood', axis: 'x', ground: false }), 0, 0.95, 0)); g.add(at(mesh(new THREE.BoxGeometry(1.62, 0.09, 0.74), '#ffd98a', paint), 0, 1.24, 0)); g.add(at(mesh(new THREE.BoxGeometry(1.2, 0.12, 0.44), '#4a2f22', paint), 0, 0.67, 0));
  for (const z of [-0.33, 0.33]) for (let i = 0; i < 4; i++) { g.add(at(mesh(new THREE.BoxGeometry(0.28, 0.27, 0.03), '#fff1d6', paint), -0.54 + i * 0.36, 0.98, z)); g.add(at(mesh(new THREE.BoxGeometry(0.2, 0.19, 0.05), '#ffe08a', { emissive: '#ffb52e', emissiveIntensity: 0.7 }), -0.54 + i * 0.36, 0.98, z)); }
  for (const x of [-0.6, 0.6]) for (const z of [-0.28, 0.28]) { const r = mesh(raw(new THREE.CylinderGeometry(0.018, 0.018, 0.5, 6)), '#4a2f22', paint); r.position.set(x, 1.45, z * 1.15); r.rotation.x = z * 0.7; g.add(r); }
  for (const s of [-1, 1]) { const b = mesh(new THREE.SphereGeometry(0.13, 12, 10), '#c79a64', { surface: 'cloth' }); b.scale.y = 1.25; b.position.set(s * 0.62, 0.72, 0.42); g.add(b); }
  const prop = new THREE.Group(); prop.name = 'spinX'; prop.position.set(-0.95, 0.95, 0);
  for (let i = 0; i < 3; i++) { const b = mesh(raw(new THREE.SphereGeometry(0.2, 12, 8).scale(0.12, 1.1, 0.34).translate(0, 0.21, 0).rotateX(i * 2.094)), '#ffd23f', paint); prop.add(b); }
  prop.add(mesh(new THREE.SphereGeometry(0.07, 10, 8), '#e63946')); g.add(prop);
  return g;
}

export function sign(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(0.08, 1, 0.08), '#7a4b2a'), 0, 0.5, 0));
  g.add(at(mesh(new THREE.BoxGeometry(0.8, 0.45, 0.06), '#c79a64'), 0, 0.95, 0));
  return g;
}

export function wall(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(1.6, 0.9, 0.4), '#a9a39b'), 0, 0.45, 0));
  for (let i = 0; i < 4; i++) g.add(at(mesh(new THREE.BoxGeometry(0.25, 0.25, 0.42), '#9a948c'), -0.6 + i * 0.4, 1.0, 0));
  return g;
}

export function mine(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(jitter(new THREE.DodecahedronGeometry(1.1, 0), 0.25, rng), '#85807b'), 0, 0.6, 0));
  g.add(at(mesh(new THREE.BoxGeometry(0.7, 0.8, 0.3), '#1b1b1b'), 0, 0.4, 0.85));
  for (const x of [-0.4, 0.4]) g.add(at(mesh(new THREE.BoxGeometry(0.1, 0.9, 0.1), '#7a4b2a'), x, 0.45, 0.95));
  g.add(at(mesh(new THREE.BoxGeometry(0.95, 0.1, 0.12), '#7a4b2a'), 0, 0.92, 0.95));
  return g;
}

export function treehouse(rng) {
  const g = pine(rng);
  g.add(at(mesh(new THREE.BoxGeometry(1.0, 0.7, 1.0), '#b07a46'), 0, 1.3, 0));
  const r = mesh(new THREE.ConeGeometry(0.85, 0.5, 4), '#5a9e57'); r.rotation.y = Math.PI / 4; r.position.y = 1.9; g.add(r);
  return g;
}

// footprint radius for placement
export const CATALOG = {
  house: [house, 1.0], farm: [farm, 1.5], windmill: [windmill, 0.9], tower: [tower, 0.8], market: [market, 0.9],
  well: [well, 0.7], lighthouse: [lighthouse, 0.7], statue: [statue, 0.7], castle: [castle, 1.7], rocket: [rocket, 1.2],
  tent: [tent, 0.8], campfire: [campfire, 0.5], crate: [crate, 0.4], fountain: [fountain, 1.0], dock: [dock, 0.6],
  blimp: [blimp, 2.0], sign: [sign, 0.4], wall: [wall, 0.9], mine: [mine, 1.1], treehouse: [treehouse, 0.9],
  palm: [palm, 0.6], pine: [pine, 0.6], tree: [tree, 0.7], lamp: [lamp, 0.2], bush: [bush, 0.4], rock: [rock, 0.5], flowers: [flowers, 0.7],
};

// ---------- custom builds ----------
// A blueprint is {size, parts: [{shape, color, x, y, z, w, h, d, rx, ry, rz, finish, motion}]}, see autopilot/designer.py.
// [footprint radius, tallest height] per size class
const CUSTOM_SIZES = { small: [0.9, 2.2], medium: [1.3, 3.4], large: [1.9, 5.2] };

export function radiusOf(b) {
  if (b.blueprint) return (CUSTOM_SIZES[b.blueprint.size] || CUSTOM_SIZES.medium)[0];
  return (CATALOG[b.type] || [null, 0.6])[1];
}

// unit-sized geometry (1 x 1 x 1, centred), stretched to w, h, d
const UNIT = {
  box: () => new THREE.BoxGeometry(1, 1, 1),
  sphere: () => new THREE.SphereGeometry(0.5, 24, 16),
  cylinder: () => new THREE.CylinderGeometry(0.5, 0.5, 1, 26),
  cone: () => new THREE.ConeGeometry(0.5, 1, 26),
  pyramid: () => new THREE.ConeGeometry(Math.SQRT1_2, 1, 4).rotateY(Math.PI / 4),
  capsule: () => new THREE.CapsuleGeometry(0.25, 0.5, 8, 20).scale(2, 1, 2),
  dome: () => new THREE.SphereGeometry(0.5, 24, 10, 0, Math.PI * 2, 0, Math.PI / 2).translate(0, -0.25, 0).scale(1, 2, 1),
  torus: () => new THREE.TorusGeometry(0.36, 0.14, 12, 30).scale(1, 1, 1 / 0.28),
  ring: () => new THREE.TorusGeometry(0.36, 0.14, 12, 30).rotateX(Math.PI / 2).scale(1, 1 / 0.28, 1),
};
const FINISH = {
  matte: () => ({ ground: false, surface: 'paint' }),
  // greys become chrome, colours stay glossy paint
  shiny: (c) => { const { s } = new THREE.Color(c).getHSL({}); return s < 0.25 ? { metalness: 0.95, roughness: 0.16 } : { metalness: 0.62, roughness: 0.24 }; },
  glow: (c) => ({ emissive: c, emissiveIntensity: 0.9 }),
  glass: () => ({ transparent: true, opacity: 0.6, roughness: 0.15 }),
};
for (const s of ['wood', 'brick', 'stone', 'cloth', 'tiles']) FINISH[s] = () => ({ ground: false, surface: s });
FINISH.fur = () => ({ ground: false });
const PATTERN = ['stripes', 'swirl', 'dots', 'checks'];
const MOTION = { spin: 'spinY', sway: 'swing', bob: 'bob' };
const rad = (d) => ((d || 0) * Math.PI) / 180;

// Which bigger part each part belongs to (-1: none), so that a face stays on its head: a small part sitting in or on a bigger one
// goes wherever that one goes, and bobbing parts that touch are one thing. `still` parts drop a bob of their own.
export function partsOnParts(parts) {
  const size = parts.map((p) => p.w * p.h * p.d), axes = [['x', 'w'], ['y', 'h'], ['z', 'd']], tall = Math.max(...parts.map((p) => p.y + p.h / 2)), pad = tall * 0.025;
  const within = (a, b) => axes.every(([k, s]) => Math.abs(a[k] - b[k]) <= b[s] / 2 + pad), touch = (a, b) => axes.every(([k, s]) => Math.abs(a[k] - b[k]) <= (a[s] + b[s]) / 2 + pad * 0.4);
  const best = (i, ok) => parts.reduce((h, _, j) => (j !== i && ok(j) && (h < 0 || size[j] < size[h]) ? j : h), -1);
  const on = parts.map((p, i) => best(i, (j) => size[j] > size[i] * 3 && parts[j].finish !== 'glass' && within(p, parts[j])));
  const still = parts.map((p, i) => on[i] >= 0 && (p.motion === 'bob' || p.motion === parts[on[i]].motion));
  parts.forEach((p, i) => {
    if (p.motion !== 'bob' || on[i] >= 0) return;
    const j = best(i, (k) => parts[k].motion === 'bob' && on[k] < 0 && (size[k] > size[i] || (size[k] === size[i] && k < i)) && touch(p, parts[k]));
    if (j >= 0) { on[i] = j; still[i] = true; }
  });
  return { on, still };
}

export function custom(bp) {
  const inner = new THREE.Group(), unit = Math.max(...bp.parts.map((p) => p.y + p.h / 2)) / (CUSTOM_SIZES[bp.size] || CUSTOM_SIZES.medium)[1];   // how much bigger it was drawn than it will stand
  const { on, still } = partsOnParts(bp.parts), holders = [];
  let furry = 0;
  for (const [i, p] of bp.parts.entries()) {
    const box = !UNIT[p.shape] || p.shape === 'box';
    const look = (FINISH[p.finish] || FINISH.matte)(p.color);
    if (look.surface) look.axis = p.d > p.w * 1.2 && p.d > p.h * 1.2 ? 'z' : p.w > p.h * 1.2 ? 'x' : 'y';
    if (look.surface === 'paint') look.axis = 'y';
    if (look.surface && PATTERN.includes(p.pattern)) { look.pattern = p.pattern; look.color2 = p.color2 || '#ffffff'; }
    // sized in the shape itself, so surfaces keep their scale on stretched parts
    const m = mesh(box ? new THREE.BoxGeometry(p.w, p.h, p.d) : raw(UNIT[p.shape]().scale(p.w, p.h, p.d)), p.color, look);
    if (p.finish === 'fur' && furry++ < 6) m.add(fur(m.geometry, p.color, { length: 0.1 * unit, density: 34 / unit, layers: 11 }));
    m.rotation.set(rad(p.rx), rad(p.ry), rad(p.rz));
    const holder = new THREE.Group();
    holder.position.set(p.x, p.y, p.z);
    if (on[i] >= 0) { const h = bp.parts[on[i]]; holder.position.sub(new THREE.Vector3(h.x, h.y, h.z)); }
    holder.userData.y = holder.position.y; holder.userData.phase = i * 2.1;
    if (MOTION[p.motion] && !still[i]) holder.name = MOTION[p.motion];
    holder.add(m); holders.push(holder);
  }
  holders.forEach((h, i) => (on[i] >= 0 ? holders[on[i]] : inner).add(h));
  // stand it on the ground, centre it and scale it to its size class
  const [radius, tall] = CUSTOM_SIZES[bp.size] || CUSTOM_SIZES.medium;
  const box = new THREE.Box3().setFromObject(inner, true), size = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3());
  const k = Math.min((radius * 2) / Math.max(size.x, size.z), tall / size.y);
  inner.scale.setScalar(k);
  inner.position.set(-mid.x * k, -box.min.y * k, -mid.z * k);
  const g = new THREE.Group(); g.add(inner);
  return g;
}

// Merges the parts of a model that share a look into one mesh per rigid (separately animated) section: clay parts into
// a vertex-coloured one, metal and glowing parts per material.
export function compact(root) {
  const sections = [root]; root.traverse((o) => { if (o !== root && o.name) sections.push(o); });
  root.updateMatrixWorld(true);
  for (const sec of sections) {
    const inv = sec.matrixWorld.clone().invert(), buckets = new Map();
    const walk = (o) => {
      for (const c of [...o.children]) {
        if (c.name) continue;
        const m = c.material;
        if (c.isInstancedMesh || m?.userData?.look?.own) continue;   // fur and patterned parts keep their own material
        if (c.isMesh && m.isMeshLambertMaterial && !m.transparent && !m.vertexColors && m.emissive.getHex() === 0 && !c.children.length) {
          const key = `${m.flatShading}|${m.side}|${m.customProgramCacheKey()}`;
          if (!buckets.has(key)) buckets.set(key, []); buckets.get(key).push(c);
        } else if (c.isMesh && !c.isInstancedMesh && !m.isShaderMaterial && !m.transparent && !m.vertexColors && !m.map && !c.children.length) {
          if (!buckets.has(m)) buckets.set(m, []); buckets.get(m).push(c);
        } else walk(c);
      }
    };
    walk(sec);
    for (const [key, list] of buckets) {
      if (list.length < 2) continue;
      const [flat, side, prog] = typeof key === 'string' ? key.split('|') : [], geo = tinted(list.map((c) => {
        const g = c.geometry.clone(); g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inv, c.matrixWorld));
        for (const n of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(n)) g.deleteAttribute(n);
        return [g, c.material.color];
      }));
      const m = new THREE.Mesh(geo, typeof key !== 'string' ? key : mat('#ffffff', { vertexColors: true, flatShading: flat === 'true', side: Number(side), ...(prog.startsWith('rock') ? { rock: true } : { ground: prog[4] === '1', ...(prog.endsWith('-paint--y') ? { surface: 'paint' } : {}) }) }));
      m.castShadow = list.some((c) => c.castShadow); m.receiveShadow = true;
      list.forEach((c) => c.removeFromParent()); sec.add(m);
    }
  }
}

export function build(type, rng, blueprint) {
  if (blueprint) return custom(blueprint);
  const entry = CATALOG[type] || CATALOG.crate;
  return entry[0](rng);
}

// ---------- characters ----------
// big, ragged and cross: they have to read as a threat in a wide shot
export function crow() {
  const g = new THREE.Group(), c = { ground: false }, dark = '#2b2550', mid = '#463d78', blue = '#5a55a8';
  // a feather lies along +x: round at the tip, thin, with a slight curl
  const feather = (len, wide) => { const f = new THREE.SphereGeometry(0.5, 10, 6), p = f.attributes.position; for (let i = 0; i < p.count; i++) { const u = p.getX(i) + 0.5; p.setXYZ(i, u * len, p.getY(i) * 0.05 - u * u * len * 0.1, p.getZ(i) * wide * (0.62 + 0.6 * u)); } f.computeVertexNormals(); return raw(f); };
  const b = mesh(raw(new THREE.SphereGeometry(0.27, 22, 16)), dark, c); b.scale.set(0.95, 0.85, 1.45); g.add(b);
  const chest = mesh(raw(new THREE.SphereGeometry(0.2, 18, 12)), mid, c); chest.scale.set(1, 0.9, 1.25); chest.position.set(0, -0.055, 0.14); g.add(chest);
  g.add(at(mesh(raw(new THREE.SphereGeometry(0.21, 20, 14)), mid, c), 0, 0.15, 0.36));
  // rows of short feathers over the back and neck
  for (let r = 0; r < 4; r++) for (let i = -2; i <= 2; i++) { const f = mesh(feather(0.2, 0.15), (r + i) & 1 ? mid : blue, c), a = i * 0.42; f.position.set(Math.sin(a) * 0.235, Math.cos(a) * 0.215 - r * 0.012, 0.16 - r * 0.13); f.rotation.set(0, Math.PI / 2, 0); f.rotation.order = 'ZYX'; f.rotation.z = -a; f.rotation.x = 0; g.add(f); }
  const top = mesh(raw(new THREE.ConeGeometry(0.088, 0.36, 14)), '#ffab2e', c); top.rotation.x = Math.PI / 2 + 0.16; top.position.set(0, 0.125, 0.67); g.add(top);
  const low = mesh(raw(new THREE.ConeGeometry(0.06, 0.24, 12)), '#d9741a', c); low.rotation.x = Math.PI / 2 + 0.3; low.position.set(0, 0.065, 0.61); g.add(low);
  for (const x of [-1, 1]) {
    g.add(at(mesh(raw(new THREE.SphereGeometry(0.066, 14, 10)), '#ffe14a', { emissive: '#ffb51f', emissiveIntensity: 0.9 }), x * 0.108, 0.2, 0.505));
    g.add(at(mesh(raw(new THREE.SphereGeometry(0.03, 10, 8)), '#1a1030', c), x * 0.112, 0.2, 0.556));
    const brow = mesh(new THREE.BoxGeometry(0.17, 0.05, 0.08), dark, c); brow.position.set(x * 0.1, 0.268, 0.525); brow.rotation.z = x * 0.5; g.add(brow);
  }
  for (let i = -1; i <= 1; i++) { const tuft = mesh(raw(new THREE.ConeGeometry(0.045, 0.22, 8)), dark, c); tuft.position.set(i * 0.07, 0.36, 0.26); tuft.rotation.set(-0.7, 0, -i * 0.4); g.add(tuft); }
  for (let i = -2; i <= 2; i++) { const t = mesh(feather(0.62 - Math.abs(i) * 0.06, 0.17), i & 1 ? mid : dark, c); t.position.set(i * 0.045, 0.03 - Math.abs(i) * 0.012, -0.28); t.rotation.y = Math.PI / 2 - i * 0.2; g.add(t); }
  for (const s of [-1, 1]) {
    const pivot = new THREE.Group(); pivot.name = s < 0 ? 'wingL' : 'wingR';
    const wing = (len, wide, x, y, z, fan, color) => { const f = mesh(feather(len, wide), color, c); f.position.set(s * x, y, z); f.rotation.y = s > 0 ? fan : Math.PI - fan; pivot.add(f); };
    const arm = mesh(raw(new THREE.CapsuleGeometry(0.055, 0.5, 5, 12)), dark, c); arm.rotation.z = Math.PI / 2; arm.rotation.y = -s * 0.1; arm.position.set(s * 0.42, 0.03, 0.22); pivot.add(arm);
    // long flight feathers fanned out from the wrist, shorter ones towards the body, a second row on top
    for (let i = 0; i < 6; i++) wing(0.72 - i * 0.035, 0.17, 0.62 - i * 0.02, -i * 0.006, 0.2 - i * 0.035, 0.02 + i * 0.24, i & 1 ? mid : dark);
    for (let i = 0; i < 5; i++) wing(0.52, 0.18, 0.56 - i * 0.1, -0.02, 0.14, 1.32 + i * 0.06, i & 1 ? dark : mid);
    for (let i = 0; i < 6; i++) wing(0.27, 0.15, 0.68 - i * 0.1, 0.03, 0.2, 0.75 + i * 0.13, i & 1 ? blue : mid);
    g.add(pivot);
  }
  compact(g);
  return g;
}
