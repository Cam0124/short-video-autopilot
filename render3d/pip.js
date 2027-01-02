// Pip the chick: a plush toy with a face that shows what Pip feels.
import * as THREE from 'three';
import { fur } from './look.js';
import { mesh, mat, raw, at } from './props.js';

const lerp = THREE.MathUtils.lerp, clamp = THREE.MathUtils.clamp;

// open: eyelids, big: eye size, smile: eyes closed in joy, brow and worry: height and tilt of the brows (worry below 0 is anger),
// beak: how far open, wing: raised, flap: beating, hop: jumping, lean: forward, tilt: head to one side, shake: trembling, squash: crouching,
// sweat and tear: drops, up: looking at the sky
const REST = { open: 1, big: 1, smile: 0, brow: 0, worry: 0, beak: 0.12, wing: 0.12, flap: 0, hop: 0.22, lean: 0, tilt: 0, shake: 0, squash: 0, sweat: 0, tear: 0, up: 0, run: 0 };
export const MOODS = {
  calm: {},
  happy: { smile: 1, brow: 0.5, beak: 0.75, wing: 1.2, flap: 0.8, hop: 0.36 },
  shocked: { big: 1.24, brow: 1.15, worry: 0.15, beak: 1, wing: 1.5, flap: 0.15, hop: 0, lean: -0.16, squash: -0.09 },
  scared: { big: 1.14, brow: 0.7, worry: 1, beak: 0.4, wing: 0.75, flap: 0.12, hop: 0, lean: -0.06, shake: 1, squash: 0.1, sweat: 1 },
  sad: { open: 0.7, brow: 0.15, worry: 1.1, beak: 0.06, wing: 0, hop: 0, lean: 0.17, tilt: 0.1, squash: 0.06, tear: 1 },
  angry: { open: 0.74, brow: -0.5, worry: -1.2, beak: 0.35, wing: 0.55, flap: 0.1, hop: 0.07, lean: 0.12, shake: 0.35, squash: 0.03 },
  curious: { big: 1.07, brow: 0.6, beak: 0.1, wing: 0.1, hop: 0, lean: 0.1, tilt: 0.24 },
  amazed: { big: 1.18, brow: 1, beak: 0.65, wing: 0.5, hop: 0, lean: -0.2, up: 1 },
  asleep: { open: 0, big: 0.92, brow: -0.2, worry: 0.3, beak: 0.2, wing: 0, hop: 0, lean: 0.16, tilt: 0.16, squash: 0.17 },
  running: { big: 1.12, brow: 0.6, worry: 0.5, beak: 0.7, wing: 0.95, flap: 0.7, hop: 0, lean: 0.24, run: 1 },
};

export function buildPip() {
  const g = new THREE.Group(), body = new THREE.Group(), soft = { ground: false }; g.add(body);
  const parts = { body, eyes: [], joys: [], brows: [], wings: [], drops: [], feet: [] };
  g.userData.parts = parts;
  // no fur over the eyes, the beak and the scarf (in the body's own coordinates)
  const FACE = [[-0.17, 0.81, 0.36, 0.115], [0.17, 0.81, 0.36, 0.115], [0, 0.7, 0.42, 0.1], [-0.3, 0.68, 0.36, 0.07], [0.3, 0.68, 0.36, 0.07]];
  const furry = (geo, color, to, look) => { const m = mesh(raw(geo), color, soft), f = fur(geo, color, look); m.add(f); to.add(m); return m; };
  // one pear-shaped body
  const prof = []; for (let i = 0; i <= 26; i++) { const u = i / 26, y = u * 1.18; prof.push(new THREE.Vector2(Math.max(0.0001, Math.sqrt(Math.sin(Math.PI * Math.min(1, u * 0.985 + 0.012))) * (0.5 - u * 0.12)), y)); }
  at(furry(new THREE.LatheGeometry(prof, 36), '#ffa21f', body, { length: 0.05, trim: [...FACE, [0, 0.54, 0, 0.52, 7]] }), 0, 0.08, 0);
  at(furry(new THREE.SphereGeometry(0.34, 26, 18).scale(1, 1.05, 0.55), '#ffdc9a', body, { length: 0.045, trim: [[0, 0.22, 0, 0.42, 4.4], [0.24, 0.0, 0.1, 0.13, 0.5]] }), 0, 0.42, 0.3);
  for (const x of [-0.17, 0.17]) {
    const eye = new THREE.Group(); eye.position.set(x, 0.9, 0.365); eye.rotation.y = x * 1.6;
    const ball = mesh(new THREE.SphereGeometry(0.1, 20, 16), '#1a1420', soft); ball.scale.set(0.95, 1.2, 0.55); eye.add(ball);
    eye.add(at(mesh(new THREE.SphereGeometry(0.036, 12, 10), '#ffffff', { emissive: '#ffffff' }), 0.028, 0.048, 0.047), at(mesh(new THREE.SphereGeometry(0.017, 10, 8), '#ffffff', { emissive: '#ffffff' }), -0.032, -0.042, 0.052));
    body.add(eye); parts.eyes.push(eye);
    // the same eye squeezed shut in a happy arc
    const joy = mesh(raw(new THREE.TorusGeometry(0.085, 0.021, 10, 20, Math.PI * 0.86).rotateZ(Math.PI * 0.07)), '#1a1420', soft); joy.position.set(x, 0.865, 0.41); joy.rotation.y = x * 1.6; joy.visible = false; body.add(joy); parts.joys.push(joy);
    const brow = mesh(raw(new THREE.CapsuleGeometry(0.02, 0.105, 4, 10).rotateZ(Math.PI / 2)), '#8a3d08', soft); brow.userData.x = x; brow.castShadow = false; body.add(brow); parts.brows.push(brow);
    const cheek = mesh(new THREE.SphereGeometry(0.075, 14, 10), '#ff7a6b', soft); cheek.scale.set(1, 0.65, 0.4); cheek.position.set(x * 1.75, 0.76, 0.365); cheek.rotation.y = x * 2.6; body.add(cheek);
  }
  const beak = new THREE.Group(); beak.position.set(0, 0.79, 0.43); body.add(beak); parts.beak = beak;
  const top = mesh(raw(new THREE.ConeGeometry(0.095, 0.19, 18)), '#ffd84a', soft); top.rotation.x = Math.PI / 2; top.scale.set(1.2, 1, 0.62); top.position.set(0, 0.018, 0.055); beak.add(top);
  const jaw = new THREE.Group(); jaw.position.set(0, -0.012, -0.03); beak.add(jaw); parts.jaw = jaw;
  const low = mesh(raw(new THREE.ConeGeometry(0.08, 0.16, 18)), '#f0a52a', soft); low.rotation.x = Math.PI / 2; low.scale.set(1.05, 1, 0.42); low.position.set(0, -0.015, 0.075); jaw.add(low);
  const mouth = mesh(new THREE.SphereGeometry(0.075, 16, 12), '#7a1f2e', soft); mouth.position.set(0, -0.03, 0.012); beak.add(mouth); parts.mouth = mouth;
  const tongue = mesh(new THREE.SphereGeometry(0.036, 12, 8), '#ff7d86', soft); tongue.scale.set(1, 0.5, 1.2); tongue.position.set(0, 0.012, 0.075); jaw.add(tongue);
  for (let i = 0; i < 3; i++) { const t = furry(new THREE.SphereGeometry(0.06, 12, 10).scale(0.7, 2.1, 0.7), '#ff8d1a', body, { length: 0.03, layers: 7 }); t.position.set((i - 1) * 0.07, 1.3 - Math.abs(i - 1) * 0.03, -0.02); t.rotation.z = -(i - 1) * 0.5; }
  // a chunky knitted scarf
  const knit = new THREE.TorusGeometry(0.41, 0.088, 16, 132), p = knit.attributes.position, n = knit.attributes.normal;
  for (let i = 0; i < p.count; i++) { const u = Math.floor(i / 133), v = i % 133, d = 0.011 * Math.sin(v * 1.2 + u * 0.8); p.setXYZ(i, p.getX(i) + n.getX(i) * d, p.getY(i) + n.getY(i) * d, p.getZ(i) + n.getZ(i) * d); }
  knit.computeVertexNormals();
  const scarf = mesh(raw(knit), '#2f7fe8', soft); scarf.rotation.x = Math.PI / 2; scarf.position.y = 0.62; scarf.scale.set(1, 1, 0.95); body.add(scarf);
  const tail = new THREE.Group(); tail.position.set(0.24, 0.6, 0.41); parts.tail = tail;
  tail.add(at(mesh(new THREE.BoxGeometry(0.16, 0.34, 0.06), '#2f7fe8', soft), 0, -0.15, 0), at(mesh(new THREE.BoxGeometry(0.166, 0.05, 0.066), '#ffffff', soft), 0, -0.21, 0), at(mesh(new THREE.BoxGeometry(0.166, 0.03, 0.066), '#ffffff', soft), 0, -0.28, 0));
  for (let i = 0; i < 4; i++) tail.add(at(mesh(new THREE.CylinderGeometry(0.013, 0.017, 0.07, 6), '#ffffff', soft), -0.06 + i * 0.04, -0.345, 0));
  body.add(tail);
  for (const s of [-1, 1]) { const w = new THREE.Group(); w.position.set(s * 0.44, 0.58, 0); w.userData.side = s; furry(new THREE.SphereGeometry(0.2, 18, 14).scale(0.42, 1.15, 0.85), '#f58a18', w, { length: 0.042 }).position.set(s * 0.04, -0.16, 0); body.add(w); parts.wings.push(w); }
  for (const x of [-0.17, 0.17]) {
    const foot = new THREE.Group(); g.add(foot); parts.feet.push(foot);
    const f = mesh(new THREE.SphereGeometry(0.11, 14, 10), '#ff7a1a', soft); f.scale.set(1, 0.45, 1.3); f.position.set(x, 0.045, 0.1); foot.add(f);
    for (const k of [-1, 0, 1]) { const toe = mesh(new THREE.SphereGeometry(0.042, 10, 8), '#ff7a1a', soft); toe.scale.set(0.9, 0.7, 1.4); toe.position.set(x + k * 0.065, 0.032, 0.235 - Math.abs(k) * 0.02); foot.add(toe); }
  }
  for (let i = 0; i < 5; i++) { const d = mesh(new THREE.SphereGeometry(0.03, 10, 8), '#8fdcff', { emissive: '#4fb4ff', emissiveIntensity: 0.5 }); d.scale.y = 1.5; d.visible = false; body.add(d); parts.drops.push(d); }
  return g;
}

// The mood is a function of time; averaging it over the last moments makes one face melt into the next.
function feel(moodAt, t) {
  const out = {}, N = 24; for (const k in REST) out[k] = 0;
  for (let i = 0; i < N; i++) { const m = { ...REST, ...(MOODS[moodAt(t - i * 0.0125)] || {}) }, w = (1 - Math.cos(((i + 0.5) / N) * 2 * Math.PI)) / N; for (const k in out) out[k] += m[k] * w; }   // starts and ends gently
  return out;
}

// poses Pip for time t; returns how far Pip looks up, for the camera side to add
export function posePip(g, t, moodAt, excited = 0) {
  const f = feel(moodAt, t), { body, eyes, joys, brows, wings, drops, jaw, mouth, tail, feet } = g.userData.parts, walk = g.userData.walk || 0, teeter = g.userData.teeter || 0;
  const ph = (t * 1.55) % 1, air = Math.sin(Math.PI * clamp((ph - 0.18) / 0.64, 0, 1)), calm = clamp(f.hop / 0.2, 0, 1);
  const land = ph < 0.18 ? -0.16 * Math.sin((ph / 0.18) * Math.PI) : ph > 0.82 ? -0.2 * Math.sin(((ph - 0.82) / 0.18) * Math.PI) : 0.07 * air;
  const sq = 1 + land * calm + Math.sin(t * 3.1) * 0.012 * (1 - calm) - f.squash;
  g.position.y = air * (f.hop + excited * 0.08) * Math.min(1, calm + excited) + Math.abs(Math.sin(t * 12)) * 0.09 * f.run;
  body.scale.set(1 / Math.sqrt(sq), sq, 1 / Math.sqrt(sq));
  body.rotation.set(f.lean - f.up * 0.12, Math.sin(t * 38) * 0.03 * f.shake, Math.sin(t * 1.55 * Math.PI) * 0.05 * calm + f.tilt * clamp(Math.sin(t * 0.7 + 1) * 3, -1, 1) + Math.sin(t * 41) * 0.012 * f.shake + Math.sin(t * 12) * 0.13 * f.run);
  body.position.x = Math.sin(t * 44) * 0.012 * f.shake;
  // feet step when Pip runs, shuffle when Pip wanders without hopping, and scramble for a hold when the ground tips
  const shuffle = Math.max(0.3 * walk * (1 - calm) * (1 - f.run), 0.55 * teeter), pace = t * (teeter > 0.3 ? 15 : 7.5), reach = f.run > 0.01 ? f.run : shuffle, beat = f.run > 0.01 ? t * 12 : pace;
  feet.forEach((o, i) => { const q = beat + i * Math.PI; o.position.set(0, Math.max(0, Math.sin(q)) * 0.13 * reach, Math.cos(q) * 0.15 * reach); o.rotation.x = Math.max(0, Math.sin(q)) * 0.5 * reach; });
  body.rotation.z += Math.sin(beat) * 0.07 * shuffle; body.rotation.x += Math.sin(t * 5.3) * 0.07 * teeter;
  const blink = (t + 0.4) % 2.7 < 0.13 && f.big < 1.1 ? 0.08 : 1, joy = f.smile > 0.5;
  for (const e of eyes) { e.visible = !joy; e.scale.set(f.big, f.big * Math.max(0.08, f.open * blink) * clamp(1 - f.smile * 1.9, 0.05, 1), f.big); e.rotation.x = -0.3 * f.up; }
  for (const j of joys) { j.visible = joy; j.scale.y = clamp(f.smile * 2 - 1, 0.1, 1); }   // the lids meet before the happy arc opens
  for (const b of brows) {
    const x = b.userData.x, side = Math.sign(x);
    b.position.set(x * (1 - 0.1 * Math.max(0, -f.worry)), 1.065 + f.brow * 0.045 + (f.big - 1) * 0.1 - (1 - f.open) * 0.06, 0.345 - f.brow * 0.012);
    b.rotation.set(-0.35, x * 1.5, -side * f.worry * 0.42);
  }
  const talk = f.beak * (joy ? 0.75 + 0.25 * Math.sin(t * 11) : 1);
  jaw.rotation.x = talk * 0.95; mouth.scale.set(1, 0.15 + talk * 0.95, 0.6); mouth.position.y = -0.02 - talk * 0.02;
  for (const w of wings) w.rotation.z = w.userData.side * (0.12 + f.wing + air * 0.45 * calm + Math.max(0, Math.sin(t * 22)) * 0.8 * f.flap + teeter * (0.75 + 0.55 * Math.sin(t * 13 + w.userData.side * 1.3)));
  tail.rotation.set(-0.16 + Math.sin(t * 4.5) * 0.11 * (0.3 + calm) - g.position.y * 0.9, 0, Math.sin(t * 5) * 0.18);
  drops.forEach((d, i) => {
    const wet = clamp((Math.max(f.tear, f.sweat) - 0.25) / 0.5, 0, 1);
    if (f.tear > 0.25 && i < 2) {   // a tear runs down each cheek in turn
      const u = (t * 0.75 + i * 0.5) % 1; d.visible = true; d.position.set((i ? 1 : -1) * (0.2 + u * 0.06), 0.83 - u * 0.3, 0.44 + Math.sin(u * 3) * 0.03); const k = wet * Math.min(1, u * 5, (1 - u) * 6); d.scale.set(k, k * 1.5, k);
    } else if (f.sweat > 0.25) {
      const u = (t * 1.5 + i * 0.2) % 1, a = -1.1 + i * 0.55; d.visible = true; d.position.set(Math.sin(a) * (0.36 + u * 0.4), 1.12 + Math.sin(u * 2.6) * 0.3 - u * 0.1, 0.1 + Math.cos(a) * 0.12); d.scale.setScalar(wet * Math.min(1, u * 8, (1 - u) * 3));
    } else d.visible = false;
  });
  return f;
}
