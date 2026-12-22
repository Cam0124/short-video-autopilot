// Low-poly props built from primitives. Every builder returns a Group whose base sits at y=0.
// Scale: 1 unit is about 1 metre; a person is ~0.7 units tall.
import * as THREE from 'three';

const matCache = new Map();
export function mat(color, opts = {}) {
  const key = color + JSON.stringify(opts);
  if (!matCache.has(key)) {
    matCache.set(key, new THREE.MeshStandardMaterial({ color, flatShading: true, roughness: 0.85, metalness: 0, ...opts }));
  }
  return matCache.get(key);
}

export function mesh(geo, color, opts) {
  const m = new THREE.Mesh(geo, mat(color, opts));
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}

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

function at(obj, x, y, z) { obj.position.set(x, y, z); return obj; }

// ---------- nature ----------
export function palm(rng) {
  const g = new THREE.Group();
  let x = 0, y = 0, lean = 0.12 + rng() * 0.15;
  for (let i = 0; i < 6; i++) {
    const seg = mesh(new THREE.CylinderGeometry(0.11 - i * 0.008, 0.13 - i * 0.008, 0.5, 6), i % 2 ? '#a0703c' : '#8b5e34');
    seg.position.set(x, y + 0.25, 0); seg.rotation.z = -lean * i * 0.4; g.add(seg);
    y += 0.47; x += lean * 0.18 * i;
  }
  const crown = new THREE.Group(); crown.position.set(x, y, 0); crown.name = 'sway';
  for (let i = 0; i < 7; i++) {
    const leaf = mesh(new THREE.ConeGeometry(0.22, 1.5, 4), i % 2 ? '#3fa34d' : '#2f8a3e');
    leaf.scale.set(1, 1, 0.25);
    leaf.rotation.z = Math.PI / 2 + 0.5; leaf.position.x = 0.6;
    const arm = new THREE.Group(); arm.rotation.y = (i / 7) * Math.PI * 2; arm.add(leaf); crown.add(arm);
  }
  for (let i = 0; i < 3; i++) crown.add(at(mesh(new THREE.SphereGeometry(0.09, 6, 5), '#6b4423'), Math.cos(i * 2) * 0.12, -0.1, Math.sin(i * 2) * 0.12));
  g.add(crown);
  return g;
}

export function pine(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.CylinderGeometry(0.1, 0.13, 0.5, 6), '#6b4423'), 0, 0.25, 0));
  const shade = ['#2e7d4f', '#358f5a', '#3f9e63'];
  for (let i = 0; i < 3; i++) g.add(at(mesh(new THREE.ConeGeometry(0.75 - i * 0.18, 0.9, 7), shade[i]), 0, 0.75 + i * 0.5, 0));
  g.scale.setScalar(0.85 + rng() * 0.5);
  return g;
}

export function bush(rng) {
  const g = new THREE.Group();
  for (let i = 0; i < 3; i++) g.add(at(mesh(jitter(new THREE.IcosahedronGeometry(0.28 + rng() * 0.12, 0), 0.08, rng), i ? '#4caf50' : '#3d9142'), (rng() - 0.5) * 0.4, 0.22, (rng() - 0.5) * 0.4));
  return g;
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
    g.add(at(mesh(new THREE.CylinderGeometry(0.015, 0.015, 0.25, 3), '#3d9142'), x, 0.12, z));
    g.add(at(mesh(new THREE.IcosahedronGeometry(0.07, 0), colors[i % colors.length]), x, 0.27, z));
  }
  return g;
}

// ---------- buildings ----------
export function house(rng, roof = null) {
  const g = new THREE.Group();
  const walls = ['#f3e2c7', '#fff4e0', '#e8d5b5', '#f6d7c3'][Math.floor(rng() * 4)];
  roof = roof || ['#d9534f', '#3e7cc9', '#e0883a', '#5a9e57'][Math.floor(rng() * 4)];
  g.add(at(mesh(new THREE.BoxGeometry(1.4, 1.0, 1.2), walls), 0, 0.5, 0));
  const r = mesh(new THREE.ConeGeometry(1.15, 0.8, 4), roof); r.rotation.y = Math.PI / 4; r.position.y = 1.4; r.scale.set(1.05, 1, 0.92); g.add(r);
  g.add(at(mesh(new THREE.BoxGeometry(0.32, 0.55, 0.05), '#7a4b2a'), 0, 0.28, 0.61));
  for (const x of [-0.42, 0.42]) g.add(at(mesh(new THREE.BoxGeometry(0.26, 0.26, 0.05), '#6ec6ff', { emissive: '#1c4b6b' }), x, 0.6, 0.61));
  g.add(at(mesh(new THREE.BoxGeometry(0.2, 0.5, 0.2), '#8a8580'), 0.4, 1.6, -0.2));
  return g;
}

export function farm(rng) {
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(2.4, 0.12, 1.8), '#7b5133'), 0, 0.06, 0));
  for (let r = 0; r < 4; r++) for (let c = 0; c < 6; c++) {
    const crop = mesh(new THREE.ConeGeometry(0.12, 0.35, 5), r % 2 ? '#8bc34a' : '#c0d84a');
    crop.position.set(-1.0 + c * 0.4, 0.3, -0.65 + r * 0.43); g.add(crop);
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
  for (let i = 0; i < 5; i++) g.add(at(mesh(new THREE.CylinderGeometry(0.5 - i * 0.05, 0.55 - i * 0.05, 0.7, 10), i % 2 ? '#e63946' : '#ffffff'), 0, 0.35 + i * 0.7, 0));
  g.add(at(mesh(new THREE.CylinderGeometry(0.35, 0.35, 0.5, 8), '#fff3b0', { emissive: '#ffcc33', emissiveIntensity: 1.2 }), 0, 3.75, 0));
  g.add(at(mesh(new THREE.ConeGeometry(0.45, 0.5, 8), '#333333'), 0, 4.25, 0));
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
  const g = new THREE.Group();
  g.add(at(mesh(new THREE.BoxGeometry(2.2, 2, 2.2), '#b8b2a8'), 0, 1, 0));
  for (const [x, z] of [[-1.1, -1.1], [1.1, -1.1], [-1.1, 1.1], [1.1, 1.1]]) {
    g.add(at(mesh(new THREE.CylinderGeometry(0.45, 0.5, 2.8, 8), '#a9a39b'), x, 1.4, z));
    g.add(at(mesh(new THREE.ConeGeometry(0.6, 0.9, 8), '#3e5cb8'), x, 3.25, z));
  }
  g.add(at(mesh(new THREE.BoxGeometry(0.6, 0.9, 0.05), '#6b4423'), 0, 0.45, 1.11));
  const flag = mesh(new THREE.BoxGeometry(0.6, 0.35, 0.02), '#ffd23f'); flag.position.set(0.3, 2.7, 0); flag.name = 'flag'; g.add(flag);
  g.add(at(mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.9, 4), '#5a4030'), 0, 2.45, 0));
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
  for (let i = 0; i < 3; i++) g.add(at(mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.05, 10), '#6ec6ff', { emissive: '#1c4b6b' }), 0, 2.4 + i * 0.6, 0.58)).rotation.x = Math.PI / 2;
  g.add(at(mesh(new THREE.CylinderGeometry(1.1, 1.2, 0.3, 12), '#8a8580'), 0, 0.15, 0));
  return g;
}

export function tent(rng) {
  const g = new THREE.Group();
  const t = mesh(new THREE.ConeGeometry(0.9, 1.1, 4), rng() > 0.5 ? '#f4a259' : '#5b8e7d'); t.rotation.y = Math.PI / 4; t.position.y = 0.55; g.add(t);
  g.add(at(mesh(new THREE.BoxGeometry(0.3, 0.5, 0.05), '#3b2a1a'), 0, 0.25, 0.5));
  return g;
}

export function campfire(rng) {
  const g = new THREE.Group();
  for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2; g.add(at(mesh(new THREE.DodecahedronGeometry(0.12, 0), '#85807b'), Math.cos(a) * 0.35, 0.08, Math.sin(a) * 0.35)); }
  for (let i = 0; i < 3; i++) { const l = mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.6, 5), '#6b4423'); l.rotation.z = Math.PI / 2; l.rotation.y = i; l.position.y = 0.1; g.add(l); }
  const fire = mesh(new THREE.ConeGeometry(0.2, 0.5, 6), '#ff8c1a', { emissive: '#ff5500', emissiveIntensity: 1.5 }); fire.position.y = 0.35; fire.name = 'flicker'; g.add(fire);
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
  const body = mesh(new THREE.SphereGeometry(1, 12, 8), '#f4a259'); body.scale.set(2.2, 0.9, 0.9); body.position.y = 2.2; g.add(body);
  for (let i = 0; i < 4; i++) g.add(at(mesh(new THREE.BoxGeometry(0.15, 0.95, 0.95), i % 2 ? '#e63946' : '#ffd23f'), -1.3 + i * 0.85, 2.2, 0));
  g.add(at(mesh(new THREE.BoxGeometry(1.2, 0.4, 0.5), '#7a4b2a'), 0, 1.1, 0));
  g.add(at(mesh(new THREE.BoxGeometry(0.6, 0.6, 0.06), '#e63946'), -2.1, 2.4, 0));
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
  palm: [palm, 0.6], pine: [pine, 0.6], bush: [bush, 0.4], rock: [rock, 0.5], flowers: [flowers, 0.7],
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
  sphere: () => new THREE.SphereGeometry(0.5, 14, 10),
  cylinder: () => new THREE.CylinderGeometry(0.5, 0.5, 1, 14),
  cone: () => new THREE.ConeGeometry(0.5, 1, 14),
  pyramid: () => new THREE.ConeGeometry(Math.SQRT1_2, 1, 4).rotateY(Math.PI / 4),
  capsule: () => new THREE.CapsuleGeometry(0.25, 0.5, 5, 12).scale(2, 1, 2),
  dome: () => new THREE.SphereGeometry(0.5, 14, 7, 0, Math.PI * 2, 0, Math.PI / 2).translate(0, -0.25, 0).scale(1, 2, 1),
  torus: () => new THREE.TorusGeometry(0.36, 0.14, 8, 20).scale(1, 1, 1 / 0.28),
  ring: () => new THREE.TorusGeometry(0.36, 0.14, 8, 20).rotateX(Math.PI / 2).scale(1, 1 / 0.28, 1),
};
const FINISH = {
  matte: () => ({}),
  shiny: () => ({ metalness: 0.55, roughness: 0.3 }),
  glow: (c) => ({ emissive: c, emissiveIntensity: 0.9 }),
  glass: () => ({ transparent: true, opacity: 0.6, roughness: 0.15 }),
};
const MOTION = { spin: 'spinY', sway: 'swing', bob: 'bob' };
const rad = (d) => ((d || 0) * Math.PI) / 180;

export function custom(bp) {
  const inner = new THREE.Group();
  for (const p of bp.parts) {
    const m = mesh((UNIT[p.shape] || UNIT.box)(), p.color, (FINISH[p.finish] || FINISH.matte)(p.color));
    m.scale.set(p.w, p.h, p.d);
    m.rotation.set(rad(p.rx), rad(p.ry), rad(p.rz));
    const holder = new THREE.Group();
    holder.position.set(p.x, p.y, p.z);
    holder.userData.y = p.y;
    if (MOTION[p.motion]) holder.name = MOTION[p.motion];
    holder.add(m); inner.add(holder);
  }
  // stand it on the ground, centre it and scale it to its size class
  const [radius, tall] = CUSTOM_SIZES[bp.size] || CUSTOM_SIZES.medium;
  const box = new THREE.Box3().setFromObject(inner, true), size = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3());
  const k = Math.min((radius * 2) / Math.max(size.x, size.z), tall / size.y);
  inner.scale.setScalar(k);
  inner.position.set(-mid.x * k, -box.min.y * k, -mid.z * k);
  const g = new THREE.Group(); g.add(inner);
  return g;
}

export function build(type, rng, blueprint) {
  if (blueprint) return custom(blueprint);
  const entry = CATALOG[type] || CATALOG.crate;
  return entry[0](rng);
}

// ---------- characters ----------
export function chick() {
  const g = new THREE.Group();
  const body = mesh(new THREE.SphereGeometry(0.42, 14, 10), '#ff9a2e'); body.position.y = 0.45; body.scale.set(1, 0.95, 1); g.add(body);
  g.add(at(mesh(new THREE.SphereGeometry(0.3, 12, 9), '#ffab45'), 0, 0.92, 0.05));
  const beak = mesh(new THREE.ConeGeometry(0.08, 0.2, 5), '#ffd23f'); beak.rotation.x = Math.PI / 2; beak.position.set(0, 0.9, 0.36); g.add(beak);
  for (const x of [-0.12, 0.12]) {
    g.add(at(mesh(new THREE.SphereGeometry(0.06, 8, 6), '#1b1b1b'), x, 1.0, 0.27));
    g.add(at(mesh(new THREE.SphereGeometry(0.02, 6, 4), '#ffffff', { emissive: '#ffffff' }), x + 0.02, 1.02, 0.32));
  }
  const scarf = mesh(new THREE.TorusGeometry(0.27, 0.07, 6, 14), '#3e7cc9'); scarf.rotation.x = Math.PI / 2; scarf.position.y = 0.7; g.add(scarf);
  g.add(at(mesh(new THREE.BoxGeometry(0.12, 0.3, 0.05), '#3e7cc9'), 0.15, 0.55, 0.25));
  for (const x of [-0.15, 0.15]) g.add(at(mesh(new THREE.BoxGeometry(0.1, 0.06, 0.16), '#ff8c1a'), x, 0.03, 0.05));
  for (const s of [-1, 1]) { const w = mesh(new THREE.SphereGeometry(0.15, 8, 6), '#f08a1f'); w.scale.set(0.5, 1, 1); w.position.set(s * 0.42, 0.5, 0); w.name = 'wing'; g.add(w); }
  return g;
}

export function crow() {
  const g = new THREE.Group();
  const b = mesh(new THREE.SphereGeometry(0.25, 8, 6), '#1d1d24'); b.scale.set(0.8, 0.7, 1.4); g.add(b);
  g.add(at(mesh(new THREE.SphereGeometry(0.16, 8, 6), '#1d1d24'), 0, 0.12, 0.33));
  const beak = mesh(new THREE.ConeGeometry(0.05, 0.18, 4), '#555'); beak.rotation.x = Math.PI / 2; beak.position.set(0, 0.1, 0.52); g.add(beak);
  for (const s of [-1, 1]) {
    const wing = mesh(new THREE.BoxGeometry(0.7, 0.04, 0.3), '#2a2a33'); wing.position.x = s * 0.4;
    const pivot = new THREE.Group(); pivot.add(wing); pivot.name = s < 0 ? 'wingL' : 'wingR'; g.add(pivot);
  }
  return g;
}
