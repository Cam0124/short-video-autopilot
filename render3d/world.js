// The floating-island world. Built from a JSON spec; renderAt(t) is a pure function of time,
// so every frame can be rendered independently and the result is deterministic.
import * as THREE from 'three';
import * as P from './props.js';
import { U, rocky, smokeMaterial, SKIES, WATER_TINT, soften, reflectionScene, paintSky, skyMaterial, cloudMaterial, waterMaterial, glowSprite } from './look.js';
import { buildPip, posePip } from './pip.js';
import { Lens } from './post.js';
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js';

const W = 1080, H = 1920;
const ACTS = ['float', 'shake', 'spin', 'hop', 'grow', 'shrink', 'glow'];   // what a building does in a shot
const CLOSE = ['closeup', 'push', 'pan', 'meet'];   // shots of one building
const PEOPLE = { sleep: 'asleep', run: 'running', dance: 'happy', stare: 'amazed' };   // what everyone does in a shot, and Pip's face for it

// how everyone takes an event: a first reaction, then the one that stays, in seconds
const FEELS = {
  build: [['shocked', 1.2], ['happy', 1.8]], join: [['happy', 3]], cheer: [['happy', 2.6]], coins: [['happy', 2.4]], fireworks: [['amazed', 1], ['happy', 2]],
  fire: [['shocked', 1.1], ['happy', 1.4]], lost: [['shocked', 1.2], ['amazed', 1.8]], remove: [['shocked', 1.5], ['sad', 2.2]],
  attack: [['scared', 3.8]], crumble: [['shocked', 0.7], ['scared', 2.4]], crow_flyby: [['amazed', 1.2], ['scared', 2.6]], shield: [['amazed', 1.6], ['happy', 1.4]], visitor: [['curious', 3]],
};

function rngFrom(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const at = P.at;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const ease = (x) => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
const easeOut = (x) => 1 - Math.pow(1 - x, 3);
function elastic(x) { if (x <= 0) return 0; if (x >= 1) return 1; return Math.pow(2, -10 * x) * Math.sin((x * 10 - 0.75) * (2 * Math.PI) / 3) + 1; }

const UP = new THREE.Vector3(0, 1, 0), LEFT = new THREE.Vector3(1, 0, 0), AHEAD = new THREE.Vector3(0, 0, 1), Q = new THREE.Quaternion();
const smooth = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
// bounces to rest, for parts landing on each other
function bounce(x) { if (x >= 1) return 1; if (x < 0.55) return (x / 0.55) ** 2; if (x < 0.82) return 1 - 0.09 * (1 - ((x - 0.685) / 0.135) ** 2); return 1 - 0.025 * (1 - ((x - 0.91) / 0.09) ** 2); }

export class World {
  constructor(spec) {
    this.spec = spec;
    this.rng = rngFrom(spec.seed || 1);
    this.stage = 0.9;   // the angle wide shots are taken from, facing the sunlit side
    const w = spec.world || {};
    this.R = 6 + 5 * (w.size || 1);
    this.renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
    const k = spec.scale || 1;
    this.renderer.setSize(Math.round(W * k / 2) * 2, Math.round(H * k / 2) * 2);
    this.renderer.setPixelRatio(1);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.BasicShadowMap;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.toneMappingExposure = 1.0;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    // nearest first, the lawn last: pixels hidden behind something are then never shaded
    this.renderer.setOpaqueSort((a, b) => a.groupOrder - b.groupOrder || a.renderOrder - b.renderOrder || a.z - b.z || a.id - b.id);

    this.lens = new Lens(this.renderer, this.renderer.domElement.width, this.renderer.domElement.height);
    this.overlay = new THREE.Scene();   // name tags: drawn on top, always sharp

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(42, W / H, 0.1, 900);
    this.sky = SKIES[w.time_of_day] || SKIES.day;
    const pm = new THREE.PMREMGenerator(this.renderer);
    P.setScene({ env: pm.fromScene(reflectionScene(this.sky), 0.01).texture, isNight: w.time_of_day === 'night' });
    this.byId = {};
    this.animated = [];
    this.hidden = []; this.away = new Set();   // out of the picture for one frame, and for one shot
    this.acted = [];
    this.lamps = [];
    this.buildSky();
    this.buildLights();
    this.occupied = [[0, 0, 2.3]];
    this.water = w.water === undefined || w.water === null ? null : w.water;   // direction of the pond and waterfall
    // buildings with fixed spots (kept between episodes) are reserved before decor is scattered
    const fixed = [...(w.buildings || []), ...(spec.events || []).filter((e) => e.type === 'build' && e.building).map((e) => e.building)];
    for (const b of fixed) if (b.x !== undefined) this.occupied.push([b.x, b.z, P.radiusOf(b)]);
    this.buildIsland();
    this.buildDecor();
    this.buildBuildings(w.buildings || []);
    this.buildPeople(w.people || 0, w.named || []);
    this.buildCharacters();
    this.buildRival();
    this.buildAir();
    // merge what never moves inside each model: far fewer draw calls, same picture
    for (const g of [...this.decor, ...Object.values(this.byId), ...this.balloons, this.rival, ...this.islets, ...this.lamps, this.scenery]) P.compact(g);
    const takes = {}, first = Math.round((spec.duration || 0) * 997);
    for (const s of spec.shots || []) { s.take = first + (takes[s.camera] ?? 0); takes[s.camera] = (takes[s.camera] ?? 0) + 1; }   // so no two shots of a kind move alike
    this.buildEvents(spec.events || []);
    this.buildLabels(fixed);
    this.renderer.shadowMap.autoUpdate = false;
  }

  // ---------------- environment ----------------
  buildSky() {
    this.heaven = new THREE.Group(); this.scene.add(this.heaven);   // everything that isn't the island: it moves when the island tips, sinks or climbs
    this.skyMat = skyMaterial();
    this.skyMesh = new THREE.Mesh(new THREE.SphereGeometry(500, 48, 24), this.skyMat);
    this.skyMesh.renderOrder = 100;   // drawn after everything solid, so hidden sky costs nothing
    this.heaven.add(this.skyMesh);
    this.scene.fog = new THREE.Fog(this.sky.horizon, 70, 330);

    // one instanced mesh holds every cloud: a thick sea below the island plus puffs in the sky
    this.cloudMat = cloudMaterial();
    const blobs = [];
    const add = (cx, cy, cz, size, flat) => {
      const n = 5 + Math.floor(this.rng() * 4);
      for (let k = 0; k < n; k++) {
        const u = (k / (n - 1) - 0.5) * 2, r = size * (0.62 - Math.abs(u) * 0.3 + this.rng() * 0.18);
        blobs.push([cx + u * size * 1.35, cy + (this.rng() - 0.3) * size * 0.22, cz + (this.rng() - 0.5) * size * 0.9, r, flat]);
      }
    };
    const floor = -this.R * 1.9;
    for (let i = 0; i < 75; i++) {
      const a = this.rng() * 6.283, d = 8 + Math.pow(this.rng(), 0.8) * 190;
      add(Math.cos(a) * d, floor - this.rng() * 5 - d * 0.04, Math.sin(a) * d, 7.5 + this.rng() * 6 + d * 0.06, 0.6);
    }
    for (let i = 0; i < 20; i++) {
      const a = this.rng() * 6.283, d = 38 + this.rng() * 110;
      add(Math.cos(a) * d, 2 + this.rng() * 34, Math.sin(a) * d, 3.5 + this.rng() * 5, 0.72);
    }
    for (let i = 0; i < 7; i++) {
      const a = i * 0.9 + this.rng(), d = this.R * 1.55 + this.rng() * 5;
      add(Math.cos(a) * d, -this.R * 0.55 - this.rng() * 5, Math.sin(a) * d, 1.4 + this.rng() * 1.2, 0.72);
    }
    this.clouds = new THREE.InstancedMesh(mergeVertices(new THREE.IcosahedronGeometry(1, 4).deleteAttribute('uv')), this.cloudMat, blobs.length);
    this.blobs = blobs.map(([x, y, z, r, f]) => ({ at: new THREE.Vector3(x, y, z), r, m: new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion(), new THREE.Vector3(r, r * f, r)) }));
    this.clouds.renderOrder = 90;
    this.clouds.frustumCulled = false;
    this.heaven.add(this.clouds);
    // small clouds that rush past when the island climbs or sinks
    const roll = rngFrom(77);
    this.stream = Array.from({ length: 11 }, (_, i) => {
      const m = new THREE.InstancedMesh(this.clouds.geometry, this.cloudMat, 5), size = 0.7 + roll() * 0.9, a = (i + roll() * 0.6) / 11 * 6.283, d = this.R * (1.5 + roll() * 0.9);
      for (let k = 0; k < 5; k++) { const u = k / 2 - 1, q = size * (0.66 - Math.abs(u) * 0.28 + roll() * 0.14); m.setMatrixAt(k, new THREE.Matrix4().compose(new THREE.Vector3(u * size * 1.25, (roll() - 0.3) * size * 0.2, (roll() - 0.5) * size * 0.7), new THREE.Quaternion(), new THREE.Vector3(q, q * 0.72, q))); }
      m.userData = { a, d, at: roll() * 40 }; m.visible = false; m.frustumCulled = false; m.renderOrder = 89; this.scene.add(m); return m;
    });
  }

  buildLights() {
    this.hemi = new THREE.HemisphereLight(this.sky.sky, this.sky.bounce, this.sky.hemi);
    this.scene.add(this.hemi);
    this.sun = new THREE.DirectionalLight(this.sky.sunColor, this.sky.sun);
    this.sunDir = new THREE.Vector3(...this.sky.sunDir).normalize();
    paintSky(this.renderer, this.skyMat, this.sunDir);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.radius = 2.5;
    this.sun.shadow.bias = -0.0004; this.sun.shadow.normalBias = 0.03;
    this.scene.add(this.sun, this.sun.target);
    U.rim.value.set(this.sky.rim);
    // after dark the lamps light up the square, so faces stay warm
    if (this.sky.lamp) { const l = new THREE.PointLight('#ffb870', this.sky.lamp, 11, 1.6); this.lampLight = l; this.scene.add(l); }
  }

  // tight shadows for close shots, the whole island for wide ones
  aimSun(center, half) {
    this.sun.target.position.copy(center);
    this.sun.position.copy(center).addScaledVector(this.sunDir, 45);
    const c = this.sun.shadow.camera;
    if (c.right !== half) { Object.assign(c, { left: -half, right: half, top: half, bottom: -half, near: 1, far: 100 }); c.updateProjectionMatrix(); }
  }

  // the coastline: distance from the centre to the edge at an angle
  edge(a) { return this.R * (1.07 + 0.04 * Math.sin(a * 3 + 0.7) + 0.028 * Math.sin(a * 5 + 2.1) + 0.014 * Math.sin(a * 11 + 4)); }

  buildIsland() {
    const R = this.R, rng = this.rng;
    this.island = new THREE.Group();
    this.scene.add(this.island);
    const TAU = Math.PI * 2, SEG = 120;

    // grass top: flat in the middle, rolling over at the edge
    const pos = [0, 0, 0], idx = [], uv = [0.5, 0.5], E = R * 1.25;
    const rings = [0.2, 0.4, 0.6, 0.78, 0.9, 0.96, 0.99, 1.005], drop = [0, 0, 0, 0, -0.01, -0.05, -0.13, -0.27];
    rings.forEach((k, r) => {
      for (let i = 0; i < SEG; i++) {
        const a = (i / SEG) * TAU, d = this.edge(a) * k, x = Math.cos(a) * d, z = Math.sin(a) * d;
        pos.push(x, drop[r], z); uv.push(x / (2 * E) + 0.5, z / (2 * E) + 0.5);
        const n = 1 + r * SEG + i, n2 = 1 + r * SEG + ((i + 1) % SEG);
        if (r === 0) idx.push(0, n2, n); else idx.push(n - SEG, n2, n, n - SEG, n2 - SEG, n2);
      }
    });
    const top = new THREE.BufferGeometry();
    top.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); top.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); top.setIndex(idx); top.computeVertexNormals();
    const grass = new THREE.Mesh(top, soften(new THREE.MeshLambertMaterial({ map: this.paintGround(E) }), { ground: false }));
    grass.receiveShadow = true; grass.renderOrder = 50; this.island.add(grass);

    // cliff: a scalloped grass lip, banded soil, then rock tapering to a point
    const bands = [[0.0, 1.005, '#63bf45'], [0.35, 1.02, '#4fa63c'], [0.55, 0.985, '#4fa63c'], [0.56, 0.955, '#a86d45'], [1.25, 0.95, '#96603d'], [1.3, 0.93, '#c08a58'], [1.75, 0.92, '#b07b4d'],
      [1.85, 0.9, '#8a5a3f'], [2.6, 0.84, '#7d5140'], [2.75, 0.86, '#a39aa6'], [R * 0.45, 0.72, '#b0a5ba'], [R * 0.68, 0.52, '#a497b0'], [R * 0.92, 0.33, '#9789a6'], [R * 1.15, 0.15, '#897b9c'], [R * 1.36, 0.02, '#7b6d92']];
    const cp = [], cc = [], ci = [], col = new THREE.Color(), CS = 72;
    const wall = (y) => { let k = 0.02; for (let i = 1; i < bands.length; i++) if (bands[i][0] >= y) { const [y0, k0] = bands[i - 1], [y1, k1] = bands[i]; k = k0 + (k1 - k0) * ((y - y0) / (y1 - y0 || 1)); break; } return k; };
    const SOIL = 10;   // the rows above are grass and soil; the rock below is one chunky, faceted shape
    bands.slice(0, SOIL).forEach(([y, k, c], b) => {
      for (let i = 0; i <= CS; i++) {
        const a = ((i % CS) / CS) * TAU, rough = b < 3 ? 0 : 0.03 + b * 0.006;
        const nz = Math.sin(a * 9 + b * 1.7) * 0.5 + Math.sin(a * 17 + b * 2.9) * 0.3 + Math.sin(a * 4 + b) * 0.5;
        const d = this.edge(a) * (k + nz * rough * k);
        let yy = -0.2 - y;
        if (b === 1 || b === 2) yy -= 0.22 * Math.abs(Math.sin(a * 14 + Math.sin(a * 5) * 1.5)) + 0.12 * Math.sin(a * 6);
        cp.push(Math.cos(a) * d, yy, Math.sin(a) * d);
        col.set(c).multiplyScalar(0.94 + 0.1 * Math.sin(a * 13 + b * 5)); cc.push(col.r, col.g, col.b);
        if (b && i < CS) { const n = b * (CS + 1) + i, u = n - CS - 1; ci.push(u, u + 1, n, u + 1, n + 1, n); }
      }
    });
    const cg = new THREE.BufferGeometry();
    cg.setAttribute('position', new THREE.Float32BufferAttribute(cp, 3)); cg.setAttribute('color', new THREE.Float32BufferAttribute(cc, 3)); cg.setIndex(ci); cg.computeVertexNormals();
    const cliff = new THREE.Mesh(cg, rocky(soften(new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true, side: THREE.DoubleSide, emissive: '#6a6c9c', emissiveIntensity: 0.36 }), { ground: false })));
    cliff.receiveShadow = true; cliff.renderOrder = 51; this.island.add(cliff);

    const y0 = bands[SOIL - 1][0] - 0.25, y1 = R * 1.36, chunk = rngFrom(31), rg = new THREE.CylinderGeometry(1, 1, 1, 26, 9, true), rp = rg.attributes.position, done = new Map();
    for (let i = 0; i < rp.count; i++) {
      const a = Math.atan2(rp.getZ(i), rp.getX(i)), row = Math.round((0.5 - rp.getY(i)) * 9), key = `${row},${Math.round(((a + 6.2832) % 6.2832) * 100)}`;
      if (!done.has(key)) {
        const u = row / 9, aa = a + (chunk() - 0.5) * 0.2, y = y0 + (y1 - y0) * (u + (row && row < 9 ? (chunk() - 0.5) * 0.09 : 0)), d = this.edge(aa) * wall(Math.min(y, y1)) * (row ? 1 + (chunk() - 0.5) * 0.3 : 1);
        done.set(key, [Math.cos(aa) * d, -0.2 - y, Math.sin(aa) * d]);
      }
      rp.setXYZ(i, ...done.get(key));
    }
    const rockWall = new THREE.Mesh(rg, P.mat('#a89cb6', { rock: true, flatShading: true, side: THREE.DoubleSide, emissive: '#7f78bd', emissiveIntensity: 0.62 }));
    rockWall.receiveShadow = true; rockWall.renderOrder = 51; this.island.add(rockWall);

    // loose rocks drifting below, glowing crystals in the cliff, vines over the edge
    this.floaters = [];
    this.scenery = new THREE.Group(); this.island.add(this.scenery);   // never moves, so it gets merged
    for (let i = 0; i < 9; i++) {
      const a = rng() * TAU, d = R * (0.55 + rng() * 0.6);
      const r = P.mesh(P.jitter(new THREE.DodecahedronGeometry(0.35 + rng() * 0.7, 0), 0.2, rng), rng() > 0.5 ? '#918796' : '#a39aa6', { ground: false });
      r.position.set(Math.cos(a) * d, -R * (0.75 + rng() * 0.6), Math.sin(a) * d); r.userData.y = r.position.y; this.floaters.push(r); this.island.add(r);
    }
    // boulders and stone teeth stuck in the cliff, with moss on the upper ones
    const own = rngFrom(41);
    const stone = ['#a49bb0', '#93889f', '#b5aabf', '#86799a'].map((c) => P.mat(c, { rock: true, flatShading: true, emissive: '#7f78bd', emissiveIntensity: 0.55 }));
    for (let i = 0; i < 70; i++) {
      const a = own() * TAU, y = R * (0.2 + 0.85 * own()), size = 0.45 + own() * 0.95, teeth = i % 3 === 0;
      const geo = P.jitter(teeth ? new THREE.ConeGeometry(size * 0.55, size * 3, 6, 3) : new THREE.DodecahedronGeometry(size, 0), size * 0.3, own); if (teeth) geo.rotateX(Math.PI);
      const s = new THREE.Mesh(geo, stone[i % 4]), d = this.edge(a) * wall(y) * 0.9; s.castShadow = s.receiveShadow = true;
      s.position.set(Math.cos(a) * d, -y - (teeth ? size : 0), Math.sin(a) * d); s.rotation.y = own() * 6; this.scenery.add(s);
      if (y < R * 0.45 && !teeth) { const m = P.mesh(P.raw(new THREE.SphereGeometry(size * 0.8, 12, 8)), i % 2 ? '#5bb04c' : '#7cc95a', { ground: false }); m.scale.y = 0.4; m.position.copy(s.position); m.position.y += size * 0.62; this.scenery.add(m); }
    }
    for (let i = 0; i < 7; i++) {
      const a = (i / 7) * TAU + rng() * 0.5, y = R * (0.42 + rng() * 0.35), d = this.edge(a) * (y < R * 0.6 ? 0.66 : 0.48), c = ['#5ff2ff', '#c58bff', '#7dffc4'][i % 3];
      const g = new THREE.Group();
      for (let k = 0; k < 4; k++) {
        const s = P.mesh(new THREE.ConeGeometry(0.27, 1.5 + rng() * 0.9, 5), c, { emissive: c, emissiveIntensity: 0.55, flatShading: true });
        s.position.set((k - 1.5) * 0.28, 0.6, 0); s.rotation.z = -(k - 1.5) * 0.35; g.add(s);
      }
      g.position.set(Math.cos(a) * d, -y, Math.sin(a) * d); g.quaternion.setFromUnitVectors(UP, new THREE.Vector3(Math.cos(a), -0.35, Math.sin(a)).normalize());
      const gl = glowSprite(c, 2.6, 0.45); gl.position.y = 0.6; g.add(gl); this.scenery.add(g);
    }
    for (let i = 0; i < 20; i++) {
      const a = rng() * TAU, n = 3 + Math.floor(rng() * 6), e = this.edge(a) * 1.02;
      for (let k = 0; k < n; k++) {
        const l = new THREE.Mesh(new THREE.SphereGeometry(0.11, 8, 6), P.mat(k % 2 ? '#4fb04a' : '#74cf57', { ground: false })); l.scale.set(1, 0.7, 1);
        l.position.set(Math.cos(a) * e + Math.sin(k * 2) * 0.05, -0.7 - k * 0.2, Math.sin(a) * e + Math.cos(k * 2) * 0.05); this.scenery.add(l);
      }
    }
    this.dressEdge(wall);
    if (this.water !== null) this.buildWater();
    for (let i = 0; i < 4; i++) {
      const a = i * Math.PI / 2 + 0.4, l = P.lamp(); this.lamps.push(l); l.position.set(Math.cos(a) * 2.55, 0, Math.sin(a) * 2.55); this.island.add(l);
    }
  }

  // grass hanging over the rim, and stones and roots showing in the soil under it
  dressEdge(wall) {
    const rng = rngFrom(53), TAU = Math.PI * 2, pos = [], nor = [], col = [], idx = [], c = new THREE.Color(), tones = ['#4fae3e', '#6cc94b', '#8bdc5a', '#3f9a3c'];
    for (let i = 0; i < 4200; i++) {
      const a = (i / 4200) * TAU + rng() * 0.004, e = this.edge(a), out = [Math.cos(a), Math.sin(a)], side = [-out[1], out[0]], clump = 0.5 + 0.5 * Math.sin(a * 23 + Math.sin(a * 7) * 2);
      const len = (0.35 + rng() * 0.45) * (0.55 + clump * 0.8), w = 0.05 + rng() * 0.035, lean = (rng() - 0.5) * 0.35, start = rng() * 0.09, n = pos.length / 3; c.set(tones[i % 4]);
      for (let k = 0; k < 4; k++) {   // each blade starts on the lawn, bends over the rim and hangs down
        const u = k / 3, low = i % 5 < 3, r = low ? e * 1.022 + 0.04 + 0.1 * Math.sin(u * 2.2) : e * (0.992 - start * 0.12) + 0.2 * Math.sin(u * 1.9), y = (low ? -0.24 - start * 2.5 : -0.13) + 0.05 * Math.sin(u * 3) - len * u * (low ? 1.1 : u * 1.15), ww = w * [0.22, 1, 0.72, 0.05][k], s = lean * u * len;
        for (const q of [-1, 1]) { pos.push(out[0] * r + side[0] * (s + q * ww), y, out[1] * r + side[1] * (s + q * ww)); nor.push(out[0] * 0.6, 0.8, out[1] * 0.6); const l = 0.62 + u * 0.46; col.push(c.r * l, c.g * l, c.b * l); }
        if (k) { const m = n + k * 2; idx.push(m - 2, m, m - 1, m - 1, m, m + 1); }
      }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setIndex(idx);
    const fringe = new THREE.Mesh(g, soften(new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }), { ground: false, sheen: 0 })); fringe.receiveShadow = true; fringe.renderOrder = 49; this.island.add(fringe);
    const parts = new THREE.Group(), put = (geo, color, a, y, d, opt = { ground: false }) => { const m = P.mesh(P.raw(geo), color, opt); m.position.set(Math.cos(a) * d, y, Math.sin(a) * d); m.rotation.y = -a; parts.add(m); return m; };
    for (let i = 0; i < 90; i++) {
      const a = rng() * TAU, y = 0.75 + rng() * 1.75, s = 0.08 + rng() * rng() * 0.3;
      put(P.jitter(new THREE.DodecahedronGeometry(s, 0), s * 0.35, rng), ['#d9c3a5', '#b59a86', '#a493a8', '#e6d6bd'][i % 4], a, -0.2 - y, this.edge(a) * wall(y) * 0.995).scale.x = 0.7;
    }
    for (let i = 0; i < 34; i++) {
      const a = rng() * TAU, e = this.edge(a), y = 0.5 + rng() * 0.5, len = 0.8 + rng() * 1.5, sway = (rng() - 0.5) * 0.9, pts = [];
      for (let k = 0; k <= 5; k++) { const u = k / 5, yy = y + len * u; pts.push(new THREE.Vector3(e * wall(Math.min(yy, 2.6)) + 0.03 + 0.12 * Math.sin(u * 5 + i), -0.2 - yy, sway * u + 0.09 * Math.sin(u * 9 + i))); }
      put(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 14, 0.028 + rng() * 0.035, 6), i % 2 ? '#7c4f36' : '#97694a', a, 0, 0);
    }
    this.scenery.add(parts);
  }

  // the pond, its stream to the edge and the waterfall into the clouds
  buildWater() {
    const a = this.water, c = Math.cos(a), s = Math.sin(a), e = this.edge(a), pd = 4.5;
    const flow = new THREE.Group(); flow.rotation.y = -a; this.scenery.add(flow);  // +x is the flow direction
    const pond = new THREE.Mesh(new THREE.CircleGeometry(1.25, 40), waterMaterial({ speed: 0.06, stripes: 5, pond: 1 }));
    pond.rotation.x = -Math.PI / 2; pond.position.set(pd, 0.035, 0); flow.add(pond);
    const strip = (pts, w0, w1, opt) => {
      const p = [], u = [], ix = [];
      pts.forEach(([x, y], i) => {
        const k = i / (pts.length - 1), w = w0 + (w1 - w0) * k, bend = Math.sin(k * 3) * 0.12 * (opt.foam ? 0 : 1);
        p.push(x, y, -w / 2 + bend, x, y, w / 2 + bend); u.push(0, k, 1, k);
        if (i) { const n = i * 2; ix.push(n - 2, n - 1, n, n - 1, n + 1, n); }
      });
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(u, 2)); g.setIndex(ix);
      const m = new THREE.Mesh(g, waterMaterial(opt)); flow.add(m); return m;
    };
    const run = []; for (let i = 0; i <= 10; i++) run.push([pd + 1.1 + ((e * 0.975 - pd - 1.1) * i) / 10, 0.04]);
    strip(run, 0.75, 0.95, { speed: 0.3, stripes: 4 });
    const H = this.R * 1.75, fall = [];
    for (let i = 0; i <= 16; i++) { const k = i / 16; fall.push([e * 0.975 + 0.75 * Math.sqrt(k) + 0.1, 0.04 - H * k * k * 0.6 - H * k * 0.4]); }
    strip(fall, 0.95, 1.9, { speed: 0.9, stripes: 5, foam: 1, fade: 1 });
    for (let i = 0; i < 15; i++) {
      const t = (i / 15) * 6.283; if (Math.abs(t) < 0.45 || Math.abs(t - 6.283) < 0.45) continue;
      const r = P.mesh(P.jitter(new THREE.DodecahedronGeometry(0.17 + this.rng() * 0.12, 0), 0.06, this.rng), i % 2 ? '#b5afb8' : '#9d96a3');
      r.position.set(pd + Math.cos(t) * 1.34, 0.05, Math.sin(t) * 1.34); r.scale.y = 0.7; flow.add(r);
    }
    for (let i = 0; i < 4; i++) {
      const t = 1.2 + i * 1.25, l = P.mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.025, 14), '#52b752'); l.position.set(pd + Math.cos(t) * 0.8, 0.055, Math.sin(t) * 0.8); flow.add(l);
      if (i % 2) { const f = P.mesh(new THREE.SphereGeometry(0.08, 8, 6), '#ff9ccf'); f.position.set(pd + Math.cos(t) * 0.8, 0.12, Math.sin(t) * 0.8); flow.add(f); }
    }
    this.spray = [];
    for (let i = 0; i < 12; i++) { const g = glowSprite('#ffffff', 1.5, 0.35); g.userData = { x: e + 1, k: i / 12, z: (this.rng() - 0.5) * 1.6, h: H * 0.72 }; flow.add(g); this.spray.push(g); }
    for (let d = pd - 0.6; d < e; d += 0.8) this.occupied.push([c * d, s * d, d < pd + 1.3 ? 1.5 : 0.7]);
    this.pondAt = new THREE.Vector3(c * pd, 0, s * pd);
  }

  // paints the lawn: soft patches, clover, a cobbled plaza and worn paths to every building
  paintGround(E) {
    const S = 2048, cv = document.createElement('canvas'); cv.width = cv.height = S;
    const g = cv.getContext('2d'), k = S / (2 * E), X = (v) => (v + E) * k, rng = rngFrom(77);
    g.fillStyle = '#6cc94b'; g.fillRect(0, 0, S, S);
    const blot = (x, y, r, c) => { const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, c); gr.addColorStop(1, c.replace(/[\d.]+\)$/, '0)')); g.fillStyle = gr; g.fillRect(x - r, y - r, r * 2, r * 2); };
    for (let i = 0; i < 150; i++) blot(rng() * S, rng() * S, 60 + rng() * 170, ['rgba(140,222,84,0.55)', 'rgba(66,168,66,0.5)', 'rgba(178,232,96,0.4)', 'rgba(52,160,86,0.35)'][i % 4]);
    g.lineCap = 'round';
    for (let i = 0; i < 9000; i++) {
      const x = rng() * S, y = rng() * S, l = 5 + rng() * 9; g.strokeStyle = ['rgba(48,142,52,0.35)', 'rgba(190,240,120,0.4)', 'rgba(94,196,70,0.5)'][i % 3]; g.lineWidth = 2 + rng() * 2;
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + (rng() - 0.5) * 6, y - l); g.stroke();
    }
    // sandy paths with flat stones laid in them; all the sand goes down first so crossings look like one path
    const path = (x0, z0, x1, z1, stones) => {
      const mx = (x0 + x1) / 2 + (z1 - z0) * 0.14, mz = (z0 + z1) / 2 - (x1 - x0) * 0.14;
      if (stones) {
        const L = Math.hypot(x1 - x0, z1 - z0), n = Math.round(L / 0.36);
        for (let i = 0; i < n; i++) for (const q of [-1, 1]) {
          const u = (i + 0.5 + q * 0.22) / n, v = 1 - u, dx = 2 * v * (mx - x0) + 2 * u * (x1 - mx), dz = 2 * v * (mz - z0) + 2 * u * (z1 - mz), dl = Math.hypot(dx, dz) || 1, o = q * 0.18 + (rng() - 0.5) * 0.07;
          const x = v * v * x0 + 2 * u * v * mx + u * u * x1 - (dz / dl) * o, z = v * v * z0 + 2 * u * v * mz + u * u * z1 + (dx / dl) * o, rx = (0.13 + rng() * 0.035) * k, ry = (0.125 + rng() * 0.03) * k, tone = ['#f1dcb4', '#e2c79a', '#f7e8cb', '#d5b98f'][Math.floor(rng() * 4)];
          const pts = []; for (let j = 0; j < 7; j++) { const b = (j / 7) * 6.283, r = 0.86 + rng() * 0.26; pts.push([Math.cos(b) * rx * r, Math.sin(b) * ry * r]); }
          const blob = (dy, c, s) => { g.fillStyle = c; g.beginPath(); for (let j = 0; j <= 7; j++) { const p = pts[j % 7], p2 = pts[(j + 1) % 7], ax = (p[0] + p2[0]) / 2 * s, ay = (p[1] + p2[1]) / 2 * s + dy; if (j) g.quadraticCurveTo(p[0] * s, p[1] * s + dy, ax, ay); else g.moveTo(ax, ay); } g.fill(); };
          g.save(); g.translate(X(x), X(z)); g.rotate(Math.atan2(dz, dx)); blob(3, 'rgba(110,74,42,0.55)', 1.08); blob(0, tone, 1); blob(-1.5, 'rgba(255,250,232,0.4)', 0.66); g.restore();
        }
        return;
      }
      for (const [w, c] of [[1.04, 'rgba(70,140,50,0.5)'], [0.86, '#b98a52'], [0.76, '#cda06a']]) {
        g.strokeStyle = c; g.lineWidth = w * k; g.beginPath(); g.moveTo(X(x0), X(z0)); g.quadraticCurveTo(X(mx), X(mz), X(x1), X(z1)); g.stroke();
      }
      for (let i = 0; i < 20; i++) { const u = rng(), v = 1 - u, x = v * v * x0 + 2 * u * v * mx + u * u * x1, z = v * v * z0 + 2 * u * v * mz + u * u * z1;
        g.fillStyle = i % 2 ? 'rgba(180,136,84,0.7)' : 'rgba(250,226,176,0.8)'; g.beginPath(); g.ellipse(X(x + (rng() - 0.5) * 0.5), X(z + (rng() - 0.5) * 0.5), 5 + rng() * 6, 4 + rng() * 4, rng() * 3, 0, 7); g.fill(); }
    };
    for (const stones of [false, true]) for (const b of this.spec.world?.buildings || []) if (b.x !== undefined) { const d = Math.hypot(b.x, b.z) || 1; path((b.x / d) * 1.9, (b.z / d) * 1.9, b.x * (1 - 0.35 / d), b.z * (1 - 0.35 / d), stones); }
    // round cobbled plaza
    const disc = (r, c) => { g.fillStyle = c; g.beginPath(); g.arc(X(0), X(0), r * k, 0, 7); g.fill(); };
    disc(2.5, 'rgba(70,140,50,0.55)'); disc(2.38, '#b98f5c'); disc(2.28, '#cfa874');
    for (let ring = 0; ring < 7; ring++) {
      const r = 0.16 + ring * 0.32, n = Math.max(1, Math.round((r * 6.283) / 0.36));
      for (let i = 0; i < n; i++) {
        const a = (i / n) * 6.283 + ring * 0.4, c = ['#f4deb4', '#ead0a0', '#f9e9c8', '#dfc190'][Math.floor(rng() * 4)];
        g.save(); g.translate(X(Math.cos(a) * r), X(Math.sin(a) * r)); g.rotate(a); g.fillStyle = 'rgba(120,84,50,0.45)'; g.beginPath(); g.roundRect(-0.135 * k, -0.15 * k + 3, 0.28 * k, 0.31 * k, 9); g.fill();
        g.fillStyle = c; g.beginPath(); g.roundRect(-0.135 * k, -0.155 * k, 0.27 * k, 0.3 * k, 9); g.fill(); g.restore();
      }
    }
    if (this.water !== null) {  // sandy shore
      const c = Math.cos(this.water), s = Math.sin(this.water);
      for (const [w, col] of [[0.32, 'rgba(60,140,50,0.45)'], [0.2, '#efd79c']]) {
        g.fillStyle = col; g.beginPath(); g.arc(X(c * 4.5), X(s * 4.5), (1.3 + w) * k, 0, 7); g.fill();
        g.strokeStyle = col; g.lineWidth = (0.95 + w * 1.6) * k; g.beginPath(); g.moveTo(X(c * 5), X(s * 5)); g.lineTo(X(c * E), X(s * E)); g.stroke();
      }
    }
    // soft contact shadow under everything that has a fixed spot
    for (const b of this.spec.world?.buildings || []) if (b.x !== undefined) blot(X(b.x), X(b.z), (P.radiusOf(b) + 0.55) * k, 'rgba(28,70,40,0.6)');
    const t = new THREE.CanvasTexture(cv); t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 2;
    return t;
  }

  place(radius, preferred) {
    const R = this.R - radius - 0.4;
    if (preferred) return preferred;
    for (let tries = 0; tries < 300; tries++) {
      const a = this.rng() * Math.PI * 2, d = Math.sqrt(this.rng()) * R;
      const x = Math.cos(a) * d, z = Math.sin(a) * d;
      if (this.occupied.every(([ox, oz, or]) => Math.hypot(x - ox, z - oz) > or + radius + 0.3)) {
        this.occupied.push([x, z, radius]); return [x, z];
      }
    }
    return [0, 0];
  }

  addProp(type, opts = {}) {
    const g = P.build(type, this.rng, opts.blueprint);
    const radius = P.radiusOf({ type, blueprint: opts.blueprint });
    const [x, z] = this.place(radius, opts.x !== undefined ? [opts.x, opts.z] : null);
    g.position.set(x, 0, z);
    g.rotation.y = opts.rot !== undefined ? opts.rot : Math.atan2(-x, -z) + Math.PI + (this.rng() - 0.5) * 0.5;
    g.traverse((o) => { if (o.name) this.animated.push(o); });
    g.userData.base = g.scale.x;
    this.island.add(g);
    return g;
  }

  buildDecor() {
    const n = Math.floor(this.R * 1.6);
    this.decor = [];
    for (let i = 0; i < n; i++) {
      const r = this.rng(), type = r < 0.26 ? 'palm' : r < 0.42 ? 'tree' : r < 0.55 ? 'pine' : r < 0.72 ? 'bush' : r < 0.88 ? 'rock' : 'flowers';
      const g = this.addProp(type);
      g.userData.low = type === 'rock' || type === 'bush'; if (type !== 'flowers') this.decor.push(g); else P.compact(g);
    }
    // grass clumps and wildflowers, instanced and swaying in the wind
    this.meadow = [];
    const blades = [];
    // each blade bends outwards, dark at the root and light at the tip
    const shadeAt = [0.5, 0.86, 1.14, 1.32];
    for (let i = 0; i < 9; i++) {
      const a = i * 2.39996, r = 0.012 + 0.017 * Math.sqrt(i) * 2, h = 0.15 + ((i * 7) % 5) * 0.028, lean = 0.05 + ((i * 3) % 4) * 0.028, dx = Math.cos(a), dz = Math.sin(a), pos = [], col = [], idx = [];
      for (let k = 0; k <= 3; k++) {
        const u = k / 3, w = 0.0155 * (1 - u * u * 0.96), x = dx * (r + lean * u * u), z = dz * (r + lean * u * u), y = h * (u - 0.16 * u * u);
        pos.push(x - dz * w, y, z + dx * w, x + dz * w, y, z - dx * w); for (let q = 0; q < 6; q++) col.push(shadeAt[k]);
        if (k) { const n = k * 2; idx.push(n - 2, n - 1, n, n - 1, n + 1, n); }
      }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
      g.setAttribute('normal', new THREE.Float32BufferAttribute(pos.map((_, q) => (q % 3 === 1 ? 1 : 0)), 3)); g.setIndex(idx); blades.push(g.toNonIndexed());
    }
    const scatter = (geo, mat, count, sizes, colors) => {
      const inst = new THREE.InstancedMesh(geo, mat, count), m = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
      let put = 0;
      for (let i = 0; i < count * 3 && put < count; i++) {
        const a = this.rng() * 6.283, d = Math.sqrt(this.rng()) * this.edge(a) * 0.985, x = Math.cos(a) * d, z = Math.sin(a) * d;
        if (d < 2.6 || Math.hypot(x - 1.2, z - 2.6) < 1.2 || this.occupied.some(([ox, oz, or]) => Math.hypot(x - ox, z - oz) < or * 0.8)) continue;
        const k = sizes[0] + this.rng() * sizes[1];
        inst.setMatrixAt(put, m.compose(new THREE.Vector3(x, 0, z), q.setFromAxisAngle(UP, this.rng() * 6), new THREE.Vector3(k, k, k)));
        inst.setColorAt(put++, c.set(colors[Math.floor(this.rng() * colors.length)]));
      }
      // kept as a list too, so each frame draws only the ones in view
      const spots = Array.from({ length: put }, (_, i) => { const mm = new THREE.Matrix4(), cc = new THREE.Color(); inst.getMatrixAt(i, mm); inst.getColorAt(i, cc); return { m: mm, c: cc, at: new THREE.Vector3().setFromMatrixPosition(mm) }; });
      inst.count = put; inst.frustumCulled = false; inst.receiveShadow = true; this.island.add(inst); this.meadow.push({ inst, spots });
    };
    const wind = { ground: false, wind: true };
    scatter(mergeGeometries(blades), soften(new THREE.MeshLambertMaterial({ side: THREE.DoubleSide, vertexColors: true }), wind), 6500, [0.7, 0.75], ['#5fc04a', '#84d957', '#4cae49', '#a5e36a']);
    const petals = [[new THREE.CylinderGeometry(0.012, 0.014, 0.2, 4).translate(0, 0.1, 0), '#3f9a42'], [new THREE.SphereGeometry(0.035, 6, 5).translate(0, 0.22, 0), '#ffd23f']];
    for (let i = 0; i < 5; i++) petals.push([new THREE.SphereGeometry(0.04, 6, 4).scale(1, 0.5, 1).translate(Math.cos(i * 1.257) * 0.055, 0.215, Math.sin(i * 1.257) * 0.055), '#ffffff']);
    scatter(P.tinted(petals), soften(new THREE.MeshLambertMaterial({ vertexColors: true }), wind), 420, [0.75, 0.75], ['#ffffff', '#ff8fbf', '#ffe07a', '#c9a2ff', '#ff9d7a']);
  }

  buildBuildings(list) {
    for (const b of list) {
      const g = this.addProp(b.type, b);
      this.byId[b.id] = g;
    }
  }

  // named: [{name, new}], one villager each; the new ones arrive with the join event
  buildPeople(count, named) {
    count = Math.max(Math.min(count, 420), named.length);
    const joining = (this.spec.events || []).find((e) => e.type === 'join'), row = named.filter((n) => n.new).slice(0, 8).length;
    this.peopleCount = count;
    if (!count) return;
    // little round people: tinted shirt, skin, hair, plus shared eyes and shoes
    const sph = (r, x, y, z, sx = 1, sy = 1, sz = 1) => new THREE.SphereGeometry(r, 12, 9).scale(sx, sy, sz).translate(x, y, z);
    const W0 = '#ffffff', people = (parts) => P.tinted(parts.map(([g, c, limb]) => [g, c, limb || 0]));
    this.limbs = new THREE.InstancedBufferAttribute(new Float32Array(count * 3), 3);
    // the third value is the part's `limb` tag, see soften()
    const layers = {
      shirt: people([[new THREE.CylinderGeometry(0.092, 0.132, 0.17, 18).translate(0, 0.265, 0), W0], [sph(0.133, 0, 0.18, 0, 1, 0.34, 1), W0], [new THREE.CylinderGeometry(0.115, 0.178, 0.15, 20).translate(0, 0.155, 0), W0, 31], [sph(0.092, 0, 0.35, 0, 1, 0.6, 1), W0],
        [new THREE.CapsuleGeometry(0.036, 0.13, 3, 8).rotateZ(0.5).translate(0.145, 0.27, 0), W0, 1], [new THREE.CapsuleGeometry(0.036, 0.13, 3, 8).rotateZ(-0.5).translate(-0.145, 0.27, 0), W0, -1]]),
      skin: people([[sph(0.165, 0, 0.51, 0, 1, 0.95, 0.96), W0], [sph(0.038, 0.185, 0.2, 0), W0, 1], [sph(0.038, -0.185, 0.2, 0), W0, -1], [sph(0.019, 0, 0.488, 0.16), W0], [sph(0.036, 0.163, 0.5, 0.0, 0.6, 1, 0.8), W0], [sph(0.036, -0.163, 0.5, 0.0, 0.6, 1, 0.8), W0],
        [new THREE.CylinderGeometry(0.036, 0.036, 0.12, 10).translate(0.062, 0.09, 0), W0, 31], [new THREE.CylinderGeometry(0.036, 0.036, 0.12, 10).translate(-0.062, 0.09, 0), W0, 31]]),
      hair: people([[new THREE.SphereGeometry(0.176, 22, 12, 0, 6.283, 0, 1.45).rotateX(-0.48).translate(0, 0.525, -0.012), W0],
        // a parted fringe and a few loose locks
        ...[[-0.105, 0.625, 0.094, 0.5, 0.5], [-0.045, 0.648, 0.118, 0.62, 0.22], [0.035, 0.645, 0.12, 0.6, -0.35], [0.1, 0.622, 0.098, 0.52, -0.62], [-0.15, 0.575, 0.045, 0.5, 0.25], [0.15, 0.575, 0.045, 0.5, -0.25]].map(([x, y, z, k, r]) => [new THREE.SphereGeometry(0.072, 12, 9).scale(0.72, k * 1.25, 0.55).rotateZ(r).rotateX(-0.25).translate(x, y, z), W0]), [sph(0.055, 0, 0.69, -0.03), W0, 10],
        [sph(0.15, 0, 0.45, -0.075, 1.12, 1.35, 0.75), W0, 11], [sph(0.07, 0.185, 0.56, -0.02), W0, 12], [sph(0.07, -0.185, 0.56, -0.02), W0, 12],
        ...[-1, 0, 1].map((k) => [new THREE.ConeGeometry(0.06, 0.17, 7).rotateZ(-k * 0.5).translate(k * 0.075, 0.73, 0), W0, 14])]),
      face: people([[sph(0.024, 0.062, 0.52, 0.146, 1, 1.35, 0.6), '#1d1626', 4], [sph(0.024, -0.062, 0.52, 0.146, 1, 1.35, 0.6), '#1d1626', 4],
        [sph(0.026, 0.103, 0.475, 0.125, 1, 0.6, 0.5), '#ff8f8a'], [sph(0.026, -0.103, 0.475, 0.125, 1, 0.6, 0.5), '#ff8f8a'],
        [sph(0.055, 0.065, 0.045, 0.02, 1, 0.75, 1.35), '#5a3b2e'], [sph(0.055, -0.065, 0.045, 0.02, 1, 0.75, 1.35), '#5a3b2e'],
        [sph(0.0095, 0.07, 0.534, 0.16), '#ffffff', 4], [sph(0.0095, -0.054, 0.534, 0.16), '#ffffff', 4],
        [new THREE.CapsuleGeometry(0.0062, 0.03, 3, 6).rotateZ(1.42).translate(0.064, 0.573, 0.15), '#4a2a20'], [new THREE.CapsuleGeometry(0.0062, 0.03, 3, 6).rotateZ(-1.42).translate(-0.064, 0.573, 0.15), '#4a2a20'],
        // clothes: collar and buttons, a dress with a trim, a striped shirt, dungarees
        [new THREE.TorusGeometry(0.082, 0.017, 7, 20).rotateX(1.571).translate(0, 0.352, 0.004), '#fff6e6', 31], [new THREE.TorusGeometry(0.172, 0.0115, 6, 26).rotateX(1.571).translate(0, 0.09, 0), '#fff6e6', 31], [new THREE.TorusGeometry(0.118, 0.012, 6, 22).rotateX(1.571).translate(0, 0.226, 0), '#fff6e6', 31],
        ...[0.215, 0.262, 0.309].map((y) => [new THREE.CylinderGeometry(0.0935 + (0.35 - y) * 0.236, 0.0935 + (0.372 - y) * 0.236, 0.021, 20).translate(0, y, 0), '#fff6e6', 32]),
        [new THREE.CylinderGeometry(0.107, 0.137, 0.115, 20, 1, false, -0.72, 1.44).translate(0, 0.24, 0.003), '#3f63b8', 33], ...[-1, 1].flatMap((k) => [[new THREE.CapsuleGeometry(0.0135, 0.075, 3, 6).rotateX(-0.32).rotateZ(-k * 0.12).translate(k * 0.056, 0.325, 0.09), '#3f63b8', 33], [sph(0.012, k * 0.054, 0.288, 0.118, 1, 1, 0.6), '#ffd23f', 33]]), [sph(0.034, 0, 0.437, 0.146, 1.05, 1, 0.5), '#6b1a2c', 2], [sph(0.02, 0, 0.42, 0.158, 1.1, 0.6, 0.45), '#ff7d86', 2],
        [new THREE.TorusGeometry(0.034, 0.0075, 5, 10, Math.PI).rotateZ(Math.PI).translate(0, 0.453, 0.153), '#5a2230', 3],
        // a straw hat for some of them
        [new THREE.CylinderGeometry(0.27, 0.28, 0.022, 20).translate(0, 0.615, -0.01), '#f4d079', 13], [new THREE.CylinderGeometry(0.125, 0.165, 0.13, 16).translate(0, 0.685, -0.01), '#f4d079', 13], [new THREE.CylinderGeometry(0.166, 0.17, 0.04, 16).translate(0, 0.645, -0.01), '#e8505b', 13]]),
      pants: people([[new THREE.CylinderGeometry(0.128, 0.118, 0.055, 18).translate(0, 0.152, 0), W0, 30], [new THREE.CylinderGeometry(0.056, 0.054, 0.1, 12).translate(0.062, 0.095, 0), W0, 30], [new THREE.CylinderGeometry(0.056, 0.054, 0.1, 12).translate(-0.062, 0.095, 0), W0, 30]]),
    };
    this.crowd = Object.entries(layers).map(([name, geo]) => {
      geo.setAttribute('pose', this.limbs);
      const m = new THREE.InstancedMesh(geo, soften(new THREE.MeshLambertMaterial({ vertexColors: name === 'face' }), { ground: false, crowd: true }), count);
      m.castShadow = name !== 'face'; m.frustumCulled = false; m.name = `crowd-${name}`; this.island.add(m); return m;
    });
    const shirts = ['#ff4d5e', '#3f8bf0', '#ffcf3a', '#3fc27a', '#ff9440', '#a66bf0', '#fff3e0', '#24c4c0', '#ff74ab'];
    const skins = ['#ffd0a3', '#f0b27e', '#c98654', '#8f5a35', '#ffe0c2'], hairs = ['#4a2c1a', '#2a1d22', '#c9762f', '#f2c14e', '#7a4a2a', '#e8505b', '#4f7fe0'];
    const c = new THREE.Color();
    this.people = [];
    for (let i = 0; i < count; i++) {
      const loop = 0.25 + this.rng() * 0.55;
      let x = 0, z = 0;
      for (let k = 0; k < 60; k++) {
        const a = this.rng() * Math.PI * 2, d = 0.9 + Math.pow(this.rng(), 1.4) * (this.R - 1.9) * (named[i] && named.length < 30 ? 0.55 : 1);
        x = Math.cos(a) * d; z = Math.sin(a) * d;
        if (this.occupied.slice(1).every(([ox, oz, or]) => Math.hypot(x - ox, z - oz) > or + loop + 0.1) && Math.hypot(x - 1.2, z - 2.6) > 1.5) break;
      }
      const who = named[i] || {}, joinAt = who.new && joining ? joining.t + Math.min(i, 8) * 0.22 : undefined;
      let r1 = loop;
      if (joinAt !== undefined && i < 8) {
        // new villagers line up in the square, facing the welcome shot
        const back = i >= 4 ? 1 : 0, inRow = back ? row - 4 : Math.min(row, 4), side = ((i % 4) - (inRow - 1) / 2) * 0.72 + back * 0.36, out = 3.0 - back * 1.0;
        x = Math.cos(this.stage) * out - Math.sin(this.stage) * side; z = Math.sin(this.stage) * out + Math.cos(this.stage) * side; r1 = 0.04;
      }
      const hue = who.name ? [...who.name].reduce((h, ch) => (h * 31 + ch.codePointAt(0)) >>> 0, 7) : i;   // the same person always looks the same
      this.people.push({ x, z, loop: r1, name: who.name, joinAt, lift: joinAt !== undefined && i % 2 ? 0.26 : 0, phase: this.rng() * 6.28, dir: this.rng() < 0.5 ? -1 : 1, speed: 0.45 + this.rng() * 0.35, jump: this.rng(), size: 0.92 + this.rng() * 0.28 });
      const outfit = who.name ? (hue >>> 15) % 4 : (i * 7) % 4;
      this.limbs.setZ(i, (who.name ? (hue >>> 12) % 5 : i % 5) + 10 * outfit);
      this.crowd[4].setColorAt(i, c.set(outfit === 3 ? '#3f63b8' : ['#3b4a7a', '#7a5238', '#e8e0d0', '#4f8a6a', '#c65a4a'][(hue >>> 3) % 5]));
      this.crowd[0].setColorAt(i, c.set(shirts[hue % shirts.length])); this.crowd[1].setColorAt(i, c.set(skins[who.name ? (hue >>> 4) % skins.length : Math.floor(this.rng() * skins.length)]));
      this.crowd[2].setColorAt(i, c.set(hairs[who.name ? (hue >>> 8) % hairs.length : Math.floor(this.rng() * hairs.length)]));
    }
  }

  // name tags over villagers, and over buildings that were a viewer's idea
  buildLabels(buildings) {
    this.tags = [];
    this.people.forEach((pp) => { if (pp.name) this.tags.push({ sprite: this.makeTag(pp.name, pp.joinAt !== undefined), person: pp }); });
    for (const b of buildings) if (b.by && this.byId[b.id]) this.tags.push({ sprite: this.makeTag(`${b.by}'s idea`, true), building: b.id });
  }

  makeTag(text, bright) {
    const c = document.createElement('canvas'), x = c.getContext('2d'), font = '56px "Lilita One", "Inter", "Noto Sans", sans-serif';
    x.font = font; c.width = Math.ceil(x.measureText(text).width) + 60; c.height = 96;
    x.font = font; x.textAlign = 'center'; x.textBaseline = 'middle';
    x.fillStyle = bright ? '#ffd83d' : '#ffffff'; x.beginPath(); x.roundRect(4, 4, c.width - 8, 74, 37); x.fill();
    x.beginPath(); x.moveTo(c.width / 2 - 13, 76); x.lineTo(c.width / 2 + 13, 76); x.lineTo(c.width / 2, 94); x.fill();
    x.fillStyle = '#2a1f45'; x.fillText(text, c.width / 2, 43);
    const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, transparent: true, fog: false, toneMapped: false, depthWrite: false, depthTest: false }));
    s.center.set(0.5, 0); s.userData.aspect = c.width / c.height; s.visible = false; s.renderOrder = 5; this.overlay.add(s); return s;
  }

  // Tags keep a readable size on screen. Which ones show is decided at each cut (new villagers first, then the nearest), so they don't flicker.
  placeTags(t, shot, cut) {
    const cam = this.camera, v = new THREE.Vector3(), box = new THREE.Box3(), perPixel = 2 * Math.tan(THREE.MathUtils.degToRad(cam.fov / 2)) / H;
    cam.updateMatrixWorld();
    const close = !['flyin', 'establish', 'topdown', 'under', 'sky', 'rival'].includes(shot.camera), px = close ? 66 : 46;
    const put = (g) => {
      if (g.person) { if (!g.person.at || this.blocking.has(this.people.indexOf(g.person)) || (g.person.joinAt !== undefined && t < g.person.joinAt + 0.15)) return false; v.copy(g.person.at); }
      else { const o = this.byId[g.building]; if (!o.visible) return false; box.setFromObject(o); box.getCenter(v); v.y = box.max.y + 0.15; }
      this.island.localToWorld(v);
      let h = px * perPixel * Math.max(1, -v.clone().applyMatrix4(cam.matrixWorldInverse).z);
      if (shot.camera === 'sky') { h *= smooth((cam.position.y - 0.8) / 1.8); if (h <= 0) return false; }   // not while the edge still hides everyone
      g.sprite.position.copy(v); g.sprite.scale.set(h * g.sprite.userData.aspect, h, 1);
      const s = v.clone().project(cam), top = 1 - 2 * 440 / H;
      if (g.building && s.y > top) { s.y = top; g.sprite.position.copy(s.clone().unproject(cam)); }   // taller than the frame: hang the tag below the stats
      if (g.person && shot.camera === 'crowd') {   // near the side of the picture the tag waits at the edge until its owner has left
        const room = 1 - (px * g.sprite.userData.aspect + 30) / W, x = Math.abs(s.x), to = x <= room ? x : x <= 1 ? room : room + x - 1;
        if (to !== x) { s.x = Math.sign(s.x) * to; g.sprite.position.copy(s.clone().unproject(cam)); }
      }
      g.sx = (s.x + 1) * W / 2; g.sy = (1 - s.y) * H / 2; g.depth = s.z; return s.z < 1;
    };
    const late = this.tags.some((g) => g.person && g.person.joinAt !== undefined && !g.shown && t >= g.person.joinAt + 0.15);
    if (cut || late) {
      // the camera travels past the crowd, so names are picked for the middle of the shot, not for its first frame
      const mid = shot.camera === 'crowd' && !this.joinIn(shot), was = [cam.position.clone(), cam.quaternion.clone(), cam.fov], over = new Set(), face = {};
      const see = (q) => { this.aim(shot.start + (shot.end - shot.start) * q, shot); cam.updateProjectionMatrix(); cam.updateMatrixWorld(); };
      const mark = () => {   // no name over Pip's eyes
        const eyes = this.pip.position.clone().setY(this.pip.position.y + 0.92); this.island.localToWorld(eyes).project(cam); face.x = (eyes.x + 1) * W / 2; face.y = (1 - eyes.y) * H / 2;
        for (const g of this.tags) if (g.person && put(g) && Math.abs(g.sx - face.x) < px * g.sprite.userData.aspect / 2 + 150 && Math.abs(g.sy - face.y) < 130) over.add(g);
      };
      if (mid) for (const q of [0.05, 0.3, 0.7, 0.95, 0.5]) { see(q); mark(); } else mark();
      const kept = [], rank = (g) => (g.person ? (g.person.joinAt !== undefined ? 0 : 2) : 1);
      // villagers standing behind the subject get no tag, or it would float in front of it
      const subject = shot.camera === 'pip' ? this.pip : close && this.byId[shot.target], cover = [1e9, -1e9];
      if (subject) {
        box.setFromObject(subject);
        for (let i = 0; i < 8; i++) { const c = new THREE.Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(cam); cover[0] = Math.min(cover[0], (c.x + 1) * W / 2); cover[1] = Math.max(cover[1], (c.x + 1) * W / 2); }
      }
      const edge = (g) => px * g.sprite.userData.aspect / 2, clear = (g) => g.building || g.sx + edge(g) < cover[0] || g.sx - edge(g) > cover[1];
      const ok = this.tags.filter((g) => { g.shown = false; return shot.camera !== 'under' && !this.opens(shot) && !(shot.camera === 'chase' && g.person !== this.running?.[0]) && put(g) && (g.building === undefined || (close && g.building === shot.target)) && clear(g) && !((mid || shot.camera === 'chase') && over.has(g)) && g.sx > edge(g) + 12 && g.sx < W - 12 - edge(g) && g.sy > 370 && g.sy < H - 160; });
      ok.sort((a, b) => rank(a) - rank(b) || a.depth - b.depth);
      for (const g of ok) {
        const half = px * g.sprite.userData.aspect / 2;
        if (kept.length < 14 && kept.every((k) => Math.abs(k.sx - g.sx) > half + k.half + (close ? 8 : 40) || Math.abs(k.sy - g.sy) > px + (close ? 6 : 26))) { g.half = half; g.shown = true; kept.push(g); }
      }
      if (mid) { cam.position.copy(was[0]); cam.quaternion.copy(was[1]); cam.fov = was[2]; cam.updateProjectionMatrix(); cam.updateMatrixWorld(); }
    }
    for (const g of this.tags) g.sprite.visible = g.shown && put(g);
  }

  buildCharacters() {
    this.pip = buildPip();
    this.pip.position.set(1.2, 0, 2.6);
    this.pip.scale.setScalar(0.92);
    this.island.add(this.pip);
    this.crows = [];
    for (let i = 0; i < 10; i++) { const cr = P.crow(); cr.visible = false; this.scene.add(cr); this.crows.push(cr); }
  }

  buildRival() {
    // the crows' island on the horizon: a crooked castle in a dead forest, lit from inside, with a giant crow on top
    const g = new THREE.Group(), rng = rngFrom(23), wallOf = { ground: false, surface: 'stone', emissive: '#7a55c8', emissiveIntensity: 0.16 }, tiled = { ...wallOf, surface: 'tiles' }, lit = { ground: false, emissive: '#7a55c8', emissiveIntensity: 0.16 }, rock = { rock: true, flatShading: true, emissive: '#5b49a0', emissiveIntensity: 0.3 };
    const put = (geo, color, x, y, z, opt = lit) => { const m = P.mesh(geo, color, opt); m.position.set(x, y, z); g.add(m); return m; };
    put(P.raw(P.jitter(new THREE.CylinderGeometry(7.2, 6.6, 1.1, 26), 0.5, rng, true)), '#6b5f96', 0, 0, 0, rock);
    put(P.raw(P.jitter(new THREE.CylinderGeometry(6.7, 6.9, 0.3, 26), 0.3, rng, true)), '#5d6a6e', 0, 0.6, 0);
    const under = put(P.raw(P.jitter(new THREE.ConeGeometry(6.5, 10, 16, 5), 1.5, rng)), '#7a6ca8', 0, -5.4, 0, rock); under.rotation.x = Math.PI;
    for (let i = 0; i < 16; i++) { const a = rng() * 6.28, d = 1.5 + rng() * 4.4, h = 1.6 + rng() * 2.4, m = put(P.raw(P.jitter(new THREE.ConeGeometry(0.5 + rng() * 0.4, h, 6, 2), 0.2, rng)), i % 2 ? '#6d609c' : '#85779f', Math.cos(a) * d, -1.0 - (6.2 - d) * 1.2, Math.sin(a) * d, rock); m.rotation.x = Math.PI; }
    const glow = (c, k = 1.1) => ({ emissive: c, emissiveIntensity: k }), windowAt = (x, y, z, w = 0.34, h = 0.62) => put(P.raw(new THREE.CapsuleGeometry(w / 2, h - w, 4, 10).scale(1, 1, 0.4)), '#ffb347', x, y, z, glow('#ff9a2e'));
    // towers lean a little, get wider at the top and end in bent hats
    const tower = (x, z, r, h, lean, eyes) => {
      const t = new THREE.Group(); t.position.set(x, 0.6, z); t.rotation.z = lean; g.add(t);
      const add = (geo, c, y, opt = lit, dx = 0, dz = 0) => { const m = P.mesh(geo, c, opt); m.position.set(dx, y, dz); t.add(m); return m; };
      add(P.raw(P.jitter(new THREE.CylinderGeometry(r * 0.86, r * 1.12, h, 20, 6), r * 0.07, rng, true)), '#7566a3', h / 2, wallOf);
      add(P.raw(new THREE.CylinderGeometry(r * 1.2, r * 0.9, r * 0.7, 20)), '#8576b3', h + r * 0.3, wallOf);
      for (let i = 0; i < 9; i++) { const a = (i / 9) * 6.283; add(new THREE.BoxGeometry(r * 0.36, r * 0.42, r * 0.3), '#8a7ab8', h + r * 0.85, lit, Math.cos(a) * r * 1.06, Math.sin(a) * r * 1.06).rotation.y = -a; }
      const hat = [[1.12, 0], [0.62, 0.9], [0.3, 1.75], [0.02, 2.7]].map(([q, y]) => new THREE.Vector2(q * r, y * r));
      const roof = add(P.raw(new THREE.LatheGeometry(hat, 24)), '#cf4f82', h + r * 0.7, tiled); const p = roof.geometry.attributes.position; for (let i = 0; i < p.count; i++) { const y = p.getY(i) / (2.7 * r); p.setX(i, p.getX(i) + y * y * r * 0.7 * (lean > 0 ? -1 : 1)); } roof.geometry.computeVertexNormals();
      for (let i = 0; i < (eyes ? 0 : 3); i++) add(P.raw(new THREE.CapsuleGeometry(r * 0.15, r * 0.32, 4, 10).scale(1, 1, 0.5)), '#ffb347', h * (0.35 + i * 0.22), glow('#ff9a2e'), (i % 2 ? 1 : -1) * r * 0.32, r * (0.98 - i * 0.03));
    };
    tower(0, -0.6, 1.75, 5.6, 0, true); tower(-3.1, 0.3, 0.95, 3.9, 0.1); tower(3.2, 0.1, 1.05, 4.6, -0.09); tower(-1.9, -2.6, 0.8, 6.2, 0.05); tower(2.1, -2.8, 0.75, 5.4, -0.04);
    for (const x of [-0.72, 0.72]) { const e = put(new THREE.SphereGeometry(0.5, 16, 12), '#e8ff6a', x, 4.9, 1.0, glow('#c6ff3d')); e.scale.set(1, 0.72, 0.4); e.rotation.z = Math.sign(x) * 0.42; const q = put(new THREE.SphereGeometry(0.17, 10, 8), '#1a1030', x * 0.86, 4.84, 1.18, { ground: false }); q.scale.set(0.7, 1.5, 0.5); }
    // gate shaped like a beak, with a wall on both sides
    put(P.raw(new THREE.ConeGeometry(0.95, 1.5, 4).rotateY(Math.PI / 4).scale(1, 1, 0.5)), '#ff9d2e', 0, 3.2, 1.35).rotation.x = 2.5;
    put(new THREE.BoxGeometry(1.25, 1.7, 0.5), '#2a1f4a', 0, 1.4, 1.3); windowAt(0, 1.3, 1.5, 0.75, 1.3);
    for (const s of [-1, 1]) for (let i = 0; i < 4; i++) { const h = 1.1 + (i % 2) * 0.35; put(new THREE.BoxGeometry(0.75, h, 0.5), i % 2 ? '#6f6199' : '#7f70ab', s * (1.15 + i * 0.78), 0.6 + h / 2, 2.2 - i * 0.16, wallOf).rotation.y = -s * 0.12; }
    // dead trees, crystals, nests and torches
    const branch = (o, len, w, depth) => { const b = P.mesh(P.raw(new THREE.CylinderGeometry(w * 0.6, w, len, 6).translate(0, len / 2, 0)), '#584a78', lit); o.add(b); if (depth) for (const k of [-1, 1]) { const n = new THREE.Group(); n.position.y = len * (0.72 + rng() * 0.25); n.rotation.set((rng() - 0.5) * 0.9, 0, k * (0.5 + rng() * 0.5)); o.add(n); branch(n, len * 0.68, w * 0.6, depth - 1); } };
    for (const [x, z, k] of [[-5.3, 1.6, 1.3], [5.4, 1.4, 1.45], [-4.4, 3.6, 0.9], [4.2, 3.7, 1.0], [0.9, 5.2, 0.7], [-5.6, -1.6, 1.5], [5.7, -1.9, 1.3]]) { const t = new THREE.Group(); t.position.set(x, 0.6, z); t.rotation.y = rng() * 6; branch(t, k, 0.16 * k, 3); g.add(t); }
    for (let i = 0; i < 9; i++) { const a = 0.35 + (i / 8) * 2.45, d = 5.4 + rng() * 0.8, c = i % 2 ? '#c069ff' : '#ff5fc4', m = put(new THREE.ConeGeometry(0.22, 1.1 + rng() * 0.7, 5), c, Math.cos(a) * d, 1.0, Math.sin(a) * d, { ...glow(c, 0.8), flatShading: true }); m.rotation.z = (rng() - 0.5) * 0.7; }
    for (const [x, z] of [[-2.6, 4.1], [2.7, 4.3]]) {
      const nest = put(P.raw(P.jitter(new THREE.TorusGeometry(0.55, 0.24, 6, 14).rotateX(Math.PI / 2), 0.14, rng)), '#8a6a58', x, 0.95, z); nest.castShadow = false;
      for (const k of [-1, 0, 1]) put(new THREE.SphereGeometry(0.24, 12, 10), '#c9b8ff', x + k * 0.27, 1.12, z + (k ? 0 : 0.2)).scale.y = 1.3;
    }
    for (const x of [-1.05, 1.05]) { put(new THREE.CylinderGeometry(0.06, 0.08, 1.5, 6), '#584a78', x, 1.35, 3.1); put(P.raw(new THREE.ConeGeometry(0.2, 0.6, 8)), '#ffb52e', x, 2.35, 3.1, glow('#ff8a1e', 1.4)); const f = glowSprite('#ff9a3c', 2.6, 0.6); f.position.set(x, 2.35, 3.3); g.add(f); }
    // their king keeps watch from the highest tower
    const king = P.crow(); king.name = 'bob'; king.scale.setScalar(2.3); king.position.set(0, 9.9, -0.3); king.userData.y = 9.9; king.rotation.x = -0.75;
    for (let i = 0; i < 5; i++) king.add(at(P.mesh(P.raw(new THREE.ConeGeometry(0.045, 0.2, 6)), '#ffd23f', glow('#c98a00', 0.5)), Math.cos(i * 1.257) * 0.12, 0.42, 0.42 + Math.sin(i * 1.257) * 0.12));
    king.children.forEach((c) => { if (c.name === 'wingL') c.rotation.z = 0.35; if (c.name === 'wingR') c.rotation.z = -0.35; }); g.add(king); this.animated.push(king);
    const gl = glowSprite('#b04dff', 26, 0.5); gl.position.set(0, 3, -6); g.add(gl);
    const mist = glowSprite('#c79bff', 15, 0.28); mist.position.set(0, 0.4, 5.5); mist.scale.y = 4; g.add(mist);
    g.rotation.y = Math.atan2(70, 85);
    g.position.set(-74, -12, -90);
    this.rival = g;
    this.heaven.add(g);
    this.islets = [];
    // a couple of friendly small islands for depth
    for (let i = 0; i < 3; i++) {
      const s = new THREE.Group();
      s.add(new THREE.Mesh(P.jitter(new THREE.CylinderGeometry(3, 2.8, 0.6, 14), 0.2, this.rng, true), P.mat('#6cc94b', { ground: false })));
      const u = new THREE.Mesh(P.jitter(new THREE.ConeGeometry(2.8, 4, 8, 2), 0.6, this.rng), P.mat('#918796', { ground: false, flatShading: true })); u.rotation.x = Math.PI; u.position.y = -2.3; s.add(u);
      const p = P.palm(this.rng); p.position.y = 0.3; s.add(p);
      const a = 0.6 + i * 1.35; s.position.set(Math.cos(a) * 75, -2 + i * 3, Math.sin(a) * 75);
      this.heaven.add(s); this.islets.push(s);
    }
  }

  // things that keep the sky alive: balloons, seabirds, fireflies, and a trader blimp on request
  buildAir() {
    this.balloons = [];
    [['#ff5a6e', '#fff1d6', 1.1, 34, 9], ['#3f8bf0', '#ffd23f', 3.6, 48, 15], ['#a66bf0', '#fff1d6', 5.2, 42, 5]].forEach(([c1, c2, a, d, y]) => {
      const g = new THREE.Group(), o = { ground: false };
      for (let i = 0; i < 12; i++) { const m = new THREE.Mesh(new THREE.SphereGeometry(2, 4, 16, (i / 12) * 6.283, 6.283 / 12), P.mat(i % 2 ? c1 : c2, o)); m.scale.y = 1.15; g.add(m); }
      const b = P.mesh(new THREE.BoxGeometry(0.8, 0.6, 0.8), '#a8713f', o); b.position.y = -3.4; g.add(b);
      for (const x of [-0.35, 0.35]) for (const z of [-0.35, 0.35]) { const r = P.mesh(new THREE.CylinderGeometry(0.03, 0.03, 1.7, 4), '#6b4423', o); r.position.set(x, -2.4, z); g.add(r); }
      g.userData = { a, d, y }; this.heaven.add(g); this.balloons.push(g);
    });
    this.fireflies = [];
    // fireflies after dark, pollen in the sun
    const dim = this.sky === SKIES.day; this.moteLight = dim ? 0.55 : 1;
    if (this.sky !== SKIES.storm) for (let i = 0; i < (dim ? 46 : 34); i++) {
      const s = glowSprite(dim ? '#fffbe2' : '#fff08a', dim ? 0.13 : 0.32, 0.9); s.userData = { x: (this.rng() - 0.5) * this.R * 1.7, z: (this.rng() - 0.5) * this.R * 1.7, y: 0.5 + this.rng() * 1.8, p: this.rng() * 6.28 };
      this.scene.add(s); this.fireflies.push(s);
    }
    this.trader = P.build('blimp', this.rng); this.trader.visible = false; this.trader.scale.setScalar(1.05); this.scene.add(this.trader);
  }

  cullMeadow() {
    const cam = this.camera, v = new THREE.Vector3(), small = new THREE.Matrix4(), pv = new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    for (const { inst, spots } of this.meadow) {
      let n = 0;
      for (const s of spots) {
        v.copy(s.at).applyMatrix4(cam.matrixWorldInverse); const near = -v.z; if (near < -0.5) continue;
        v.copy(s.at).applyMatrix4(pv); const room = 1 + 0.6 / Math.max(0.3, near) * 2.6;
        if (near > 0.5 && (Math.abs(v.x) > room || Math.abs(v.y) > room)) continue;
        if (near < 1.3) continue;   // a blade right at the lens is only a green smear, so it shrinks away as the camera comes near
        const k = smooth((near - 1.3) / 0.8);
        inst.setMatrixAt(n, k < 1 ? small.copy(s.m).scale(v.setScalar(k)) : s.m); inst.setColorAt(n++, s.c);
      }
      inst.count = n; inst.instanceMatrix.needsUpdate = true; if (n) inst.instanceColor.needsUpdate = true;
    }
  }

  // only the clouds in view, nearest first, so the ones behind are skipped early
  sortClouds() {
    const cam = this.camera; cam.updateMatrixWorld(); this.clouds.updateMatrixWorld();
    const f = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)), ball = new THREE.Sphere();
    const seen = [];
    for (const b of this.blobs) { ball.center.copy(b.at).applyMatrix4(this.clouds.matrixWorld); ball.radius = b.r; if (f.intersectsSphere(ball)) { b.d = ball.center.distanceTo(cam.position) - b.r; seen.push(b); } }
    seen.sort((a, b) => a.d - b.d).forEach((b, i) => this.clouds.setMatrixAt(i, b.m));
    this.clouds.count = seen.length; this.clouds.instanceMatrix.needsUpdate = true;
  }

  // ---------------- events ----------------
  // wraps each part of a model so it can drop in on its own, lowest parts first
  splitParts(obj) {
    const host = obj.children.length === 1 && obj.children[0].children.length > 2 ? obj.children[0] : obj, box = new THREE.Box3();
    const parts = [...host.children].filter((c) => !c.isSprite).map((c) => {
      box.setFromObject(c); const mid = box.getCenter(new THREE.Vector3()), low = box.min.y;
      const w = new THREE.Group(); host.add(w); w.add(c); return { w, low, mid: host.worldToLocal(mid.clone()) };
    }).sort((a, b) => a.low - b.low);
    parts.forEach((p, i) => { p.delay = (i / Math.max(1, parts.length)) * 0.85; });
    return parts;
  }

  assemble(parts, d) {
    for (const p of parts) {
      const k = clamp((d - p.delay) / 0.42, 0, 1), s = d < p.delay ? 0 : Math.min(1, 0.25 + k * 1.6);
      p.w.visible = s > 0;
      const y = (1 - bounce(k)) * 2.6;
      p.w.scale.setScalar(Math.max(0.001, s)); p.w.position.set(p.mid.x * (1 - s), p.mid.y * (1 - s) + y, p.mid.z * (1 - s));
    }
  }

  buildEvents(events) {
    this.events = events.map((e) => ({ ...e }));
    for (const e of this.events) {
      if (e.type === 'build' && e.building) {
        e.obj = this.addProp(e.building.type, e.building);
        this.byId[e.building.id] = e.obj;
        e.obj.visible = false;
        e.baseScale = e.obj.scale.x;
        this.island.updateMatrixWorld(true);
        e.parts = this.splitParts(e.obj);
        e.dust = this.makePuffs(e.obj.position, P.radiusOf(e.building) + 0.3, 34, '#fff3dc');
        e.stars = this.makeBurst('#ffe14d', 26, 0.09, false, true); e.stars.position.copy(e.obj.position).setY(0.8); this.island.add(e.stars);
      }
      if (e.type === 'remove' && this.byId[e.id]) { e.obj = this.byId[e.id]; e.dust = this.makePuffs(e.obj.position, 1.1, 18, '#d8d2e2'); }
      if (e.type === 'coins' && e.lost) {   // coins that slip away: they lift off one by one, spin and drift up out of sight
        const at = this.byId[e.id]?.position || new THREE.Vector3(), r = this.byId[e.id] ? 1.6 : 1.5;
        e.drift = this.makeBurst('#ffc21f', 34, 0.17, true); this.island.add(e.drift);
        e.drift.userData.v = Array.from({ length: 34 }, () => { const a = this.rng() * 6.28, d = r * (0.35 + this.rng() * 0.65); return { x: at.x + Math.cos(a) * d, z: at.z + Math.sin(a) * d, wait: this.rng() * 1.3, up: 1.1 + this.rng() * 0.8, p: this.rng() * 6.28 }; });
      } else if (e.type === 'coins') { e.burst = this.makeBurst('#ffc21f', 60, 0.17, true); this.island.add(e.burst); e.burst.position.set(e.x || 0, 0.5, e.z || 0); }
      if (e.type === 'fireworks') {
        e.bursts = [];
        for (let k = 0; k < 4; k++) {
          const b = this.makeBurst(['#ff4d6d', '#ffe14d', '#4dd2ff', '#4dff88'][k], 50, 0.12);
          b.position.set((this.rng() - 0.5) * this.R * 1.6, 10 + this.rng() * 6, (this.rng() - 0.5) * this.R * 1.6);
          b.material = b.material.clone(); b.material.emissive = new THREE.Color(['#ff4d6d', '#ffe14d', '#4dd2ff', '#4dff88'][k]); b.material.emissiveIntensity = 2;
          this.scene.add(b); e.bursts.push(b);
        }
      }
      if (e.type === 'attack') {
        // each dive ends in a burst beside a building, on the side the camera sees
        const spots = Object.values(this.byId).filter((o) => o.visible).map((o) => o.position).slice(-3);
        while (spots.length < 3) spots.push(new THREE.Vector3(Math.cos(this.stage + spots.length - 1) * this.R * 0.55, 0, Math.sin(this.stage + spots.length - 1) * this.R * 0.55));
        e.hits = spots.map((p, k) => {
          const at = p.clone().setY(0).add(new THREE.Vector3(Math.cos(this.stage) * 1.2, 0, Math.sin(this.stage) * 1.2));
          const burst = this.makeBurst('#ff8a3d', 26, 0.13, false, true); burst.position.copy(at).setY(0.4); this.island.add(burst);
          return { at, burst, dust: this.makePuffs(at, 0.5, 18, '#ffd9b0'), t: 0.9 + k * 0.8 };
        });
      }
      if (e.type === 'fire' && this.byId[e.id]) {
        // the build charges up, then shoots: a beam, a ball or a burst of sparks
        const c = e.color || '#ff4fd8', glow = (color, opacity) => new THREE.MeshBasicMaterial({ color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, fog: false });
        const rod = (r, color, o) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 1, 14, 1, true).translate(0, 0.5, 0), glow(color, o)); m.frustumCulled = false; m.visible = false; this.scene.add(m); return m; };
        e.beam = e.style === 'beam' ? [rod(0.07, '#ffffff', 1), rod(0.16, c, 0.75), rod(0.34, c, 0.28)] : [];
        e.flare = [glowSprite(c, 1, 1), glowSprite('#ffffff', 1, 0.9), glowSprite(c, 1, 0.9)]; for (const g of e.flare) { g.visible = false; this.scene.add(g); }
        e.sparks = this.makeBurst(c, 46, 0.075, false, true); e.gold = this.makeBurst('#ffe14d', 40, 0.06, false, true); this.scene.add(e.sparks, e.gold);
        e.smoke = this.makePuffs(new THREE.Vector3(), 0.25, 14, '#fff3e6'); this.scene.add(e.smoke);
        if (e.style === 'shot') { e.ball = P.mesh(new THREE.SphereGeometry(0.2, 18, 12), c, { emissive: c, emissiveIntensity: 0.5 }); e.ball.visible = false; this.scene.add(e.ball); }
        if (e.hit === 'crow') { e.crow = P.crow(); e.crow.visible = false; this.scene.add(e.crow); }
      }
      if (e.type === 'shield') {
        e.dome = new THREE.Mesh(new THREE.SphereGeometry(this.R * 1.12, 48, 20, 0, 6.2832, 0, Math.PI / 2), new THREE.ShaderMaterial({
          transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: { k: { value: 0 }, time: { value: 0 } },
          vertexShader: 'varying vec3 n; varying vec3 v; varying float h; void main(){ vec4 p = modelViewMatrix * vec4(position, 1.0); n = normalize(normalMatrix * normal); v = normalize(-p.xyz); h = normalize(position).y; gl_Position = projectionMatrix * p; }',
          fragmentShader: 'uniform float k; uniform float time; varying vec3 n; varying vec3 v; varying float h; void main(){ float rim = pow(1.0 - abs(dot(normalize(n), normalize(v))), 2.2); float wave = smoothstep(0.06, 0.0, abs(h - fract(time * 0.7))); gl_FragColor = vec4(mix(vec3(1.0, 0.72, 0.16), vec3(1.0, 0.95, 0.7), wave), clamp(0.13 + rim * 0.75 + wave * 0.4, 0.0, 0.85) * k); }',
        }));
        e.dome.visible = false; e.dome.frustumCulled = false; this.island.add(e.dome);
      }
      if (e.type === 'crumble') {
        e.chunks = [];
        const a0 = e.angle !== undefined ? e.angle : this.rng() * 6.28;
        for (let k = 0; k < 9; k++) {
          const ch = new THREE.Mesh(P.jitter(new THREE.DodecahedronGeometry(0.3 + this.rng() * 0.5, 0), 0.2, this.rng), P.mat(k % 3 ? '#8d8177' : '#69c04a'));
          const a = a0 + (this.rng() - 0.5) * 0.6;
          ch.userData = { x: Math.cos(a) * this.R * 0.95, z: Math.sin(a) * this.R * 0.95, vx: Math.cos(a) * (0.5 + this.rng()), vz: Math.sin(a) * (0.5 + this.rng()), delay: this.rng() * 0.8, spin: this.rng() * 4 };
          ch.visible = false; this.island.add(ch); e.chunks.push(ch);
        }
      }
      if (e.type === 'storm') {
        const n = 700;   // short slanted streaks
        e.drops = Array.from({ length: n }, () => { const a = this.rng() * 6.283, d = 2.8 + 8 * Math.sqrt(this.rng()); return [Math.cos(a) * d, this.rng() * 26, Math.sin(a) * d]; });
        e.rain = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.006, 0.011, 0.8, 4).rotateZ(-0.1), new THREE.MeshBasicMaterial({ color: '#eaf2ff', transparent: true, opacity: 0.42, toneMapped: false }), n);
        e.rain.frustumCulled = false; e.rain.visible = false; this.overlay.add(e.rain);   // close to the lens
        e.bolts = [0, 1, 2].map((k) => {
          const g = new THREE.Group(), m = new THREE.MeshBasicMaterial({ color: '#fffbe0', toneMapped: false, fog: false });
          let p = new THREE.Vector3(0, 26, 0);
          for (let q = 0; q < 9; q++) {
            const to = new THREE.Vector3(p.x + (this.rng() - 0.5) * 5, p.y - 3.6, p.z + (this.rng() - 0.5) * 3), len = p.distanceTo(to);
            const seg = new THREE.Mesh(new THREE.CylinderGeometry(0.2 - q * 0.012, 0.17 - q * 0.012, len * 1.05, 5), m); seg.position.copy(p).lerp(to, 0.5); seg.quaternion.setFromUnitVectors(UP, p.clone().sub(to).normalize()); g.add(seg); p = to;
          }
          const gl = glowSprite('#c9b8ff', 34, 0.6); gl.position.y = 10; g.add(gl);
          g.visible = false; this.scene.add(g); return g;
        });
      }
    }
  }

  makePuffs(at, radius, n, color) {
    const m = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.3, 2), smokeMaterial(color), n);
    m.userData.p = Array.from({ length: n }, (_, i) => [(i / n) * 6.283 + this.rng() * 0.3, radius * (0.8 + this.rng() * 0.3), 0.25 + this.rng() * 1.0, (0.45 + this.rng() * 0.9) * Math.min(1, 0.45 + radius * 0.3)]);
    m.position.copy(at); m.visible = false; m.frustumCulled = false; this.island.add(m); return m;
  }

  updatePuffs(m, d, life = 1.1) {
    m.visible = d >= 0 && d < life; if (!m.visible) return;
    const u = d / life, M = new THREE.Matrix4(), q = new THREE.Quaternion();
    m.material.uniforms.fade.value = clamp((1 - u) * 2, 0, 1);
    m.userData.p.forEach(([a, r, up, s], i) => {
      const out = r + easeOut(u) * 0.9, k = s * 1.5 * (0.45 + 0.75 * easeOut(u));
      m.setMatrixAt(i, M.compose(new THREE.Vector3(Math.cos(a) * out, 0.15 + easeOut(u) * up, Math.sin(a) * out), q, new THREE.Vector3(k, k, k)));
    });
    m.instanceMatrix.needsUpdate = true;
  }

  makeBurst(color, n, size, coins = false, glow = false) {
    const geo = coins ? new THREE.CylinderGeometry(size, size, size * 0.3, 18) : new THREE.IcosahedronGeometry(size, 0);
    const m = new THREE.InstancedMesh(geo, P.mat(color, coins ? { metalness: 0.6, roughness: 0.28, emissive: '#8a5200' } : glow ? { emissive: color, emissiveIntensity: 1 } : {}), n);
    m.userData.v = [];
    for (let i = 0; i < n; i++) {
      const a = this.rng() * 6.28, up = coins ? 5 + this.rng() * 4 : 1 + this.rng() * 2, out = coins ? 1 + this.rng() * 2 : 1.5 + this.rng() * 2.5;
      m.userData.v.push([Math.cos(a) * out, up, Math.sin(a) * out, this.rng() * 6]);
    }
    m.visible = false; m.castShadow = !glow; m.frustumCulled = false;
    return m;
  }

  updateBurst(b, dt, life, gravity = 9) {
    if (dt < 0 || dt > life) { b.visible = false; return; }
    b.visible = true;
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
    const fade = 1 - dt / life;
    b.userData.v.forEach(([vx, vy, vz, r], i) => {
      p.set(vx * dt, Math.max(-20, vy * dt - 0.5 * gravity * dt * dt), vz * dt);
      q.setFromEuler(new THREE.Euler(r + dt * 6, r * 2 + dt * 4, 0));
      s.setScalar(0.3 + fade * 0.9);
      m.compose(p, q, s); b.setMatrixAt(i, m);
    });
    b.instanceMatrix.needsUpdate = true;
  }

  // ---------------- per-frame ----------------
  storminess(t) {
    let s = 0;
    for (const e of this.events) if (e.type === 'storm') {
      const d = e.dur || 6;
      s = Math.max(s, clamp((t - e.t) / 1.2, 0, 1) * clamp((e.t + d - t) / 1.2, 0, 1));
    }
    return s;
  }

  // What Pip and the villagers feel at time t: first what is happening right now, then what the script says about the shot.
  moodAt(t) {
    const act = PEOPLE[this.shotAt(t).act]; if (act) return act;
    let mood = null, latest = -1e9;
    for (const e of this.events) {
      const d = t - e.t, feel = FEELS[e.type === 'coins' && e.lost ? 'lost' : e.type]; if (!feel || d < 0 || e.t < latest) continue;
      let at = 0; for (const [name, dur] of feel) { if (d < at + dur) { mood = name; latest = e.t; break; } at += dur; }
    }
    return mood || this.shotAt(t).mood || (this.storminess(t) > 0.4 ? 'scared' : 'calm');
  }

  animate(t) {
    for (const o of this.hidden) o.visible = true;
    this.hidden = [];
    for (const o of this.acted) o.scale.setScalar(o.userData.base);
    this.acted = [];
    for (const o of this.moved || []) { o.position.y = o.userData.rest.y; o.position.x = o.userData.rest.x; o.rotation.y = o.userData.rest.turn; o.rotation.z = 0; }
    this.moved = [];
    const storm = this.storminess(t);
    U.time.value = t; U.wind.value = 0.35 + storm * 0.8;
    // sky + light blend towards storm
    const st = SKIES.storm, sky = this.sky, mix = (a, b) => new THREE.Color(a).lerp(new THREE.Color(b), storm);
    let flash = 0, bolt = -1;
    if (storm > 0.5) { const k = Math.floor(t * 1.6), r = rngFrom(k * 7919)(); if (r > 0.5) { const u = (t * 1.6) % 1; flash = Math.max(0, 1 - u * 4) + (u > 0.3 && u < 0.4 ? 0.5 : 0); if (u < 0.42) bolt = k; } }
    const su = this.skyMat.uniforms, cu = this.cloudMat.uniforms;
    su.top.value = mix(sky.top, st.top); su.mid.value = mix(sky.mid, st.mid); su.horizon.value = mix(sky.horizon, st.horizon); su.glow.value = mix(sky.glow, st.glow);
    su.sunDir.value.copy(this.sunDir); su.stars.value = sky.stars * (1 - storm); su.flash.value = flash;
    cu.light.value = mix(sky.cloud, st.cloud); cu.dark.value = mix(sky.cloudDark, st.cloudDark); cu.far.value = mix(sky.horizon, st.horizon); cu.sunDir.value.copy(this.sunDir); cu.flash.value = flash;
    su.light.value = cu.light.value; su.dark.value = cu.dark.value; su.drift.value = -t * 0.0005;
    this.scene.fog.color.copy(su.horizon.value);
    WATER_TINT.value = mix(sky === SKIES.night ? '#8f9ff0' : sky === SKIES.sunset ? '#ffd9d0' : '#ffffff', '#b9c3e6');
    this.sun.intensity = THREE.MathUtils.lerp(sky.sun, st.sun, storm); this.sun.color.copy(mix(sky.sunColor, st.sunColor));
    this.hemi.intensity = THREE.MathUtils.lerp(sky.hemi, st.hemi, storm) + flash * 1.6; this.hemi.color.copy(mix(sky.sky, st.sky));
    this.clouds.rotation.y = t * 0.006 * (1 + storm);
    this.floaters.forEach((r, i) => { r.position.y = r.userData.y + Math.sin(t * 0.9 + i * 2) * 0.25; r.rotation.y = t * 0.15 + i; });
    if (this.spray) for (const g of this.spray) { const u = (g.userData.k + t * 0.35) % 1; g.position.set(g.userData.x + u * 0.6, -g.userData.h * (0.55 + u * 0.55), g.userData.z * (1 + u)); g.scale.setScalar(1.2 + u * 2.4); g.material.opacity = 0.32 * Math.sin(Math.PI * u); }
    this.balloons.forEach((g, i) => { const { a, d, y } = g.userData, k = a + t * 0.006; g.position.set(Math.cos(k) * d, y + Math.sin(t * 0.5 + i * 2) * 0.8, Math.sin(k) * d); g.rotation.y = t * 0.08; });
    for (const f of this.fireflies) { const { x, y, z, p } = f.userData; f.position.set(x + Math.sin(t * 0.7 + p) * 0.8, y + Math.sin(t * 1.3 + p * 2) * 0.35, z + Math.cos(t * 0.6 + p) * 0.8); f.material.opacity = this.moteLight * (0.35 + 0.55 * Math.max(0, Math.sin(t * 2.2 + p * 3))); }

    for (const o of this.animated) {
      if (o.name === 'spin') o.rotation.z = t * 1.6;
      else if (o.name === 'spinY') o.rotation.y = t * 1.6;
      else if (o.name === 'spinX') o.rotation.x = t * 13;
      else if (o.name === 'swing') o.rotation.z = Math.sin(t * 2.2 + o.id) * 0.12;
      else if (o.name === 'bob') o.position.y = o.userData.y + Math.sin(t * 2.5 + (o.userData.phase ?? o.id)) * 0.12;
      else if (o.name === 'flag') o.rotation.y = Math.sin(t * 4 + o.id) * 0.25;
      else if (o.name === 'sway') { o.rotation.z = Math.sin(t * 1.3 + o.id) * (0.05 + storm * 0.18); o.rotation.x = Math.cos(t * 1.1 + o.id) * (0.03 + storm * 0.12); }
      else if (o.name === 'flicker') o.scale.set(1 + Math.sin(t * 17) * 0.08, 1 + Math.sin(t * 13 + 1) * 0.16, 1 + Math.cos(t * 11) * 0.08);
    }

    // crowd: idle bounce, cheer jumps
    const { cheer, panic, low, fright, sleep, stare } = this.crowdFeel(t), W = this.walked(t);
    this.runAlong(t);
    const filmed = this.shotAt(t).camera === 'crowd', toStage = Math.atan2(Math.cos(this.stage), Math.sin(this.stage));
    if (this.crowd) {
      const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e3 = new THREE.Euler(), sc = new THREE.Vector3(), p = new THREE.Vector3();
      this.people.forEach((pp, i) => {
        // stroll around a small loop; stop and jump when there is something to cheer for
        const a = pp.phase + W * pp.speed * pp.dir / Math.max(0.35, pp.loop), step = (pp.spot ? t : W) * 9 + pp.phase * 3;
        const hop = Math.abs(Math.sin(t * 7 + pp.phase)) * 0.45 * cheer * (pp.jump > 0.25 ? 1 : 0.35);
        const at = pp.spot, x = at ? at.x : pp.x + Math.cos(a) * pp.loop, z = at ? at.z : pp.z + Math.sin(a) * pp.loop, walk = 1 - Math.min(1, cheer * 1.5);
        // cheering or filmed up close, they turn to the audience
        const along = Math.atan2(-Math.sin(a) * pp.dir, Math.cos(a) * pp.dir), toUs = toStage + Math.sin(pp.phase * 5) * 0.7, arc = Math.atan2(Math.sin(toUs - along), Math.cos(toUs - along));
        const face = at ? at.face + Math.sin(t * 0.9 + pp.phase) * 0.3 : along + arc * (filmed ? 1 : smooth(clamp(cheer / 0.4, 0, 1)));
        const squash = 1 + (0.18 * clamp(hop / 0.1, 0, 1) - 0.1) * cheer;
        q.setFromEuler(e3.set(low * 0.16 - fright * 0.07, face + Math.sin(t * 13 + pp.phase * 4) * 0.5 * panic + fright * Math.sin(t * 32 + pp.phase * 9) * 0.035, Math.sin(step) * (at ? 0.045 + 0.065 * panic : 0.11) * walk));
        if (sleep || stare) { const drop = smooth(clamp(sleep * 1.5 - pp.jump * 0.5, 0, 1)); if (stare) q.multiply(Q.setFromAxisAngle(LEFT, -0.3 * stare)); if (drop) q.multiply(Q.setFromAxisAngle(AHEAD, 1.42 * drop * pp.dir)); pp.down = drop; } else pp.down = 0;   // they nod off one after the other, or look up
        const wave = Math.max(fright * (0.5 + 0.2 * pp.jump), at && pp.jump > 0.55 ? 0.75 * (1 - panic) * (1 - low) * (1 - fright) : 0);   // some wave at the camera
        this.limbs.setXY(i, -0.2 * low - pp.down + (1 - pp.down) * clamp(Math.max(cheer * 1.6 * (pp.jump > 0.25 ? 1 : 0.5), panic, wave) + Math.sin(t * 15 + pp.phase * 5) * 0.12 * Math.max(cheer, panic, wave), 0, 1), Math.sin(step) * 0.7 * walk * (at ? 0.25 : 1));
        p.set(x, Math.abs(Math.sin(step)) * (0.035 + panic * 0.07) * walk * (1 - pp.down) + hop + 0.15 * pp.down, z); sc.set(pp.size / Math.sqrt(squash), pp.size * squash, pp.size / Math.sqrt(squash));
        if (pp.joinAt !== undefined) {   // new villagers drop in from the sky and pop to full size
          const k = clamp((t - pp.joinAt) / 0.5, 0, 1); p.y += (1 - bounce(k)) * 3; sc.multiplyScalar(t < pp.joinAt ? 0.0001 : 0.4 + 0.6 * k);
        }
        if (pp.name) pp.at = (pp.at || new THREE.Vector3()).set(p.x, p.y + (0.82 - 0.42 * pp.down) * pp.size + pp.lift, p.z);
        m.compose(p, q, sc); for (const layer of this.crowd) layer.setMatrixAt(i, m);
      });
      for (const layer of this.crowd) layer.instanceMatrix.needsUpdate = true;
      this.limbs.needsUpdate = true;
    }

    // Pip wanders near the plaza; the face and the body show the mood
    this.pip.position.set(1.2 + Math.sin(t * 0.4) * 0.6, 0, 2.6 + Math.cos(t * 0.4) * 0.4);
    this.pip.rotation.set(0, 0.45 + Math.sin(t * 0.55) * 0.55, 0);
    if (this.pipSpot) { this.pip.position.x = this.pipSpot.x; this.pip.position.z = this.pipSpot.z; this.pip.rotation.y = this.pipSpot.face + Math.sin(t * 0.8) * (this.pipSpot.away ? 0.1 : 0.25) + (this.pipSpot.away || 0) * (this.pipSpot.away ? 1 - smooth((t - this.pipSpot.from) / 0.45) : 0); }
    if (this.pipRun) { this.pip.position.x = this.pipRun.x; this.pip.position.z = this.pipRun.z; this.pip.rotation.y = this.pipRun.face; }
    this.pip.userData.walk = this.pipSpot || this.pipRun ? 0 : 1; this.pip.userData.teeter = clamp(Math.abs(this.footing(t).tip) / 0.16, 0, 1);
    const from = this.shotAt(t).start; posePip(this.pip, t, (q) => this.moodAt(Math.max(q, from)), cheer);   // a cut shows the new face at once

    // events
    for (const cr of this.crows) cr.visible = false;
    for (const e of this.events) {
      const d = t - e.t;
      if (e.type === 'build') {
        e.obj.visible = d >= 0;
        if (d >= 0) {
          this.assemble(e.parts, d);
          const w = d - 1.27, pulse = w > 0 && w < 0.7 ? Math.sin(w * 18) * Math.exp(-w * 6) * 0.13 : 0;   // a happy wobble once it's finished
          e.obj.scale.set(e.baseScale * (1 - pulse * 0.6), e.baseScale * (1 + pulse), e.baseScale * (1 - pulse * 0.6));
        }
        this.updatePuffs(e.dust, d < 1.1 ? d : d - 1.2);
        this.updateBurst(e.stars, d - 1.25, 1.1, 5);
      } else if (e.type === 'remove' && e.obj) {
        if (d >= 0) { const k = clamp(1 - d / 0.6, 0, 1); e.obj.scale.setScalar(Math.max(0.001, k)); e.obj.visible = k > 0.01; }
        this.updatePuffs(e.dust, d - 0.25, 1.3);
      } else if (e.type === 'coins' && e.drift) {
        e.drift.visible = d >= 0 && d < 4.5;
        if (e.drift.visible) {
          const M = new THREE.Matrix4(), q = new THREE.Quaternion(), eu = new THREE.Euler(), far = ['flyin', 'establish', 'topdown', 'sky', 'under', 'rival'].includes(this.shotAt(t).camera) ? 2.6 : 1;   // big enough to see from afar
          e.drift.userData.v.forEach((c, i) => {
            const u = Math.max(0, d - c.wait), y = 0.25 + (c.up * u + 0.55 * u * u) * Math.sqrt(far), k = Math.min(1, d / 0.25, (4.5 - d) / 0.6) * 1.15 * far;
            M.compose(new THREE.Vector3(c.x + Math.sin(u * 2.2 + c.p) * 0.3 * Math.min(1, u), y, c.z + Math.cos(u * 1.9 + c.p) * 0.3 * Math.min(1, u)), q.setFromEuler(eu.set(1.35 + Math.sin(u * 3 + c.p) * 0.5, 0, u * 3 + c.p)), new THREE.Vector3(k, k, k));
            e.drift.setMatrixAt(i, M);
          });
          e.drift.instanceMatrix.needsUpdate = true;
        }
      } else if (e.type === 'coins') {
        this.updateBurst(e.burst, d, 2.4, 9);
      } else if (e.type === 'fireworks') {
        e.bursts.forEach((b, k) => this.updateBurst(b, d - k * 0.45, 2.0, 2));
      } else if (e.type === 'crumble') {
        for (const ch of e.chunks) {
          const u = ch.userData, dd = d - u.delay;
          ch.visible = dd >= 0 && dd < 4;
          if (ch.visible) { ch.position.set(u.x + u.vx * dd, -0.5 - 0.5 * 9 * dd * dd, u.z + u.vz * dd); ch.rotation.set(dd * u.spin, dd * u.spin * 0.7, 0); }
        }
      } else if (e.type === 'storm' && e.rain) {
        const on = d > -1 && storm > 0.05 && t < e.t + (e.dur || 6) + 0.5; e.rain.visible = on;
        e.bolts.forEach((b, k) => { b.visible = on && bolt >= 0 && bolt % 3 === k; if (b.visible) { const f = new THREE.Vector3(); this.camera.getWorldDirection(f).setY(0).normalize(); b.position.copy(this.camera.position).addScaledVector(f, 75).add(new THREE.Vector3(-f.z, 0, f.x).multiplyScalar((k - 1) * 11)).setY(-2); } });
        if (on) {
          const M = new THREE.Matrix4(), c = this.camera.position;
          e.drops.forEach(([x, y, z], i) => { const h = (((y - t * 24) % 26) + 26) % 26 - 13; e.rain.setMatrixAt(i, M.makeTranslation(c.x + x, c.y + h, c.z + z)); });
          e.rain.instanceMatrix.needsUpdate = true;
        }
      } else if (e.type === 'attack') {
        for (const h of e.hits) { this.updateBurst(h.burst, d - h.t, 0.9, 7); this.updatePuffs(h.dust, d - h.t, 1.0); }
        if (d >= 0 && d < 3.6) this.crows.forEach((cr, k) => {
          // dive from high up to a hit, then climb away
          const h = e.hits[k % 3], wave = Math.floor(k / 3), u = (d - h.t + 0.9 - wave * 0.2) / 1.7; if (u < 0 || u >= 1) return;
          cr.visible = true;
          const a = this.stage + (k - 4.5) * 0.3, off = (wave - 1.5) * 0.9 + 0.45, at = (q) => { const w = q * 2 - 1; return new THREE.Vector3(h.at.x + Math.cos(a) * -w * 9 + off, 1.1 + wave * 0.35 + w * w * 8, h.at.z + Math.sin(a) * -w * 9); };
          cr.position.copy(at(u)); cr.lookAt(at(u + 0.03));
          const f = Math.sin(d * 19 + k); cr.children.forEach((c) => { if (c.name === 'wingL') c.rotation.z = f * 0.6; if (c.name === 'wingR') c.rotation.z = -f * 0.6; });
          cr.scale.setScalar(1.9 * smooth(clamp(Math.min(u, 1 - u) / 0.14, 0, 1)));   // grows out of the distance
        });
      } else if (e.type === 'shield') {
        const k = clamp(d / 0.5, 0, 1) * clamp((4 - d) / 0.8, 0, 1); e.dome.visible = k > 0;
        if (k > 0) { e.dome.material.uniforms.k.value = k; e.dome.material.uniforms.time.value = d; e.dome.scale.setScalar(0.6 + 0.4 * easeOut(clamp(d / 0.6, 0, 1))); }
      } else if (e.type === 'visitor') {
        // a trader blimp glides past the island
        const u = d / 6; this.trader.visible = u >= 0 && u < 1;
        if (this.trader.visible) { const a = -0.9 + u * 1.9 + this.stage, r = this.R * 0.7; this.trader.position.set(Math.cos(a) * r, 5.0 + Math.sin(t * 1.4) * 0.25, Math.sin(a) * r); this.trader.rotation.set(0, -a - Math.PI / 2, Math.sin(t) * 0.05); this.trader.scale.setScalar(1.05 * smooth(clamp(Math.min(d, 6 - d) / 0.7, 0, 1))); }
      } else if (e.type === 'crow_flyby') {
        // the flock swoops around the island, close enough to see in any shot
        this.crows.forEach((cr, k) => {
          const dd = d - k * 0.16; if (dd < 0 || dd >= 4.6) return;
          cr.visible = true;
          const at = (q) => { const a = this.stage - 1.1 + q * 0.62 + k * 0.3, r = this.R * (0.62 + 0.22 * Math.sin(q * 0.9 + k * 1.3)) + 14 * Math.max(0, 0.5 - q) + 16 * Math.max(0, q - 4); return new THREE.Vector3(Math.cos(a) * r, 3.6 + (k % 3) * 0.7 + Math.sin(q * 1.7 + k) * 0.8 + Math.max(0, q - 4) * 6, Math.sin(a) * r); };
          cr.position.copy(at(dd)); cr.lookAt(at(dd + 0.08));
          const f = Math.sin(dd * 15 + k); cr.children.forEach((c) => { if (c.name === 'wingL') c.rotation.z = f * 0.75; if (c.name === 'wingR') c.rotation.z = -f * 0.75; });
          cr.scale.setScalar(2 * smooth(clamp(Math.min(dd, 4.6 - dd) / 0.4, 0, 1)));
        });
      }
    }
  }

  // ---------------- cameras ----------------
  targetPos(name) {
    if (!name || name === 'island') return new THREE.Vector3(0, 1, 0);
    if (name === 'pip') return this.pip.position.clone().setY(0).add(new THREE.Vector3(0, 0.8, 0));
    if (name === 'crowd') return new THREE.Vector3(0, 0.6, 0);
    if (name === 'rival') return this.rival.position.clone();
    if (name === 'edge') return new THREE.Vector3(this.R * 0.9, 0, 0);
    if (name === 'sky') return new THREE.Vector3(0, 12, 0);
    const o = this.byId[name];
    if (o) {
      const box = new THREE.Box3().setFromObject(o);
      if (!box.isEmpty()) return box.getCenter(new THREE.Vector3());
      return o.position.clone().add(new THREE.Vector3(0, 1.2, 0));
    }
    return new THREE.Vector3(0, 1, 0);
  }

  // how flat a building is: 0 for a cube or a tower, near 1 for a field. Flat ones are filmed from higher up.
  flatness(name) {
    const o = this.byId[name]; if (!o) return 0;
    this.spanOf(o); const { x, y, z } = o.userData.span; return clamp(1 - y / Math.max(x, z) * 1.25, 0, 1);
  }

  targetSize(name) {
    const o = this.byId[name];
    if (!o) return 2;
    const was = o.scale.x; o.scale.setScalar(Math.max(was, 1));
    const size = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3());
    o.scale.setScalar(was);
    return Math.max(size.x, size.y, size.z, 1);
  }

  // direction from island centre to a target, so close-ups shoot from outside, not through other props
  outward(target, seed) {
    const v = new THREE.Vector3(target.x, 0, target.z);
    if (v.length() < 0.5) v.set(Math.cos(seed), 0, Math.sin(seed));
    return Math.atan2(v.z, v.x);
  }

  shotAt(t) {
    const shots = this.spec.shots || [];
    for (const s of shots) if (t >= s.start && t < s.end) return s;
    return shots[shots.length - 1] || { start: 0, end: 1e9, camera: 'establish' };
  }

  // half the width of a building, measured once at full size
  spanOf(o) {
    if (!o.userData.span) {
      const was = o.scale.x; o.scale.setScalar(Math.max(was, 1));
      o.userData.span = new THREE.Box3().setFromObject(o).getSize(new THREE.Vector3()); o.scale.setScalar(was);
    }
    return (o.userData.span.x + o.userData.span.z) / 4;
  }

  // how much of the frame a big building fills behind the subject: 0 is open sky, 1 is a wall
  backdrop(from, to, target) {
    const f = new THREE.Vector2(to.x - from.x, to.z - from.z).normalize();
    let most = 0;
    for (const [id, o] of Object.entries(this.byId)) {
      if (id === target || !o.visible) continue;
      const r = this.spanOf(o), y = o.userData.span.y, dx = o.position.x - from.x, dz = o.position.z - from.z;
      const ahead = dx * f.x + dz * f.y, side = dx * -f.y + dz * f.x;
      if (ahead < 0.5) continue;
      const seen = ahead * 0.21;   // half the width of the picture at that distance
      const wide = Math.max(0, Math.min(side + r, seen) - Math.max(side - r, -seen)) / (2 * seen);
      most = Math.max(most, wide * Math.min(1, y / (ahead * 0.75)));
    }
    return most;
  }

  // the angle with the least building in the background, close to the preferred one
  openAngle(preferred, offsets, cost) {
    return offsets.map((o) => preferred + o).reduce((best, a) => { const c = cost(a) + 0.08 * Math.abs(a - preferred); return c < best.c ? { a, c } : best; }, { a: preferred, c: Infinity }).a;
  }

  // for a shot of the villagers, some of them (named ones first) and Pip gather in front of the camera
  gather(t, s) {
    for (const pp of this.people || []) pp.spot = null;
    this.pipSpot = this.pipRun = null; this.running = null; this.runDir = undefined;
    if (s.camera === 'chase') {
      this.runDir = Math.sin(s.start * 7.1) > 0 ? 1 : -1;
      this.running = (this.people || []).filter((pp) => pp.joinAt === undefined || pp.joinAt < s.start - 1).sort((p, q) => (q.name ? 1 : 0) - (p.name ? 1 : 0)).slice(0, 7); return;
    }
    if (s.camera === 'meet' && this.byId[s.target]) {
      this.meetShot = null; this.pose(t, s);
      const o = this.byId[s.target], a = this.side, r = this.spanOf(o);
      const spot = (side) => ({ x: o.position.x + Math.cos(a) * (r + 0.75) - Math.sin(a) * side * Math.min(1.15, r * 0.45 + 0.35), z: o.position.z + Math.sin(a) * (r + 0.75) + Math.cos(a) * side * Math.min(1.15, r * 0.45 + 0.35), side });
      const room = (p) => Math.min(1, ...this.occupied.slice(1).filter(([x, z]) => Math.hypot(x - o.position.x, z - o.position.z) > 0.3).map(([x, z, q]) => Math.hypot(p.x - x, p.z - z) - q));
      const turn = Math.sin(s.start * 7.1) > 0 ? 1 : -1, best = [spot(turn), spot(-turn)].reduce((p, q) => (room(q) > room(p) + 0.1 ? q : p));
      this.meetShot = s; this.meetSide = best.side;
      const us = Math.atan2(Math.cos(a), Math.sin(a)), it = Math.atan2(o.position.x - best.x, o.position.z - best.z), arc = Math.atan2(Math.sin(it - us), Math.cos(it - us));
      this.pipSpot = { x: best.x, z: best.z, face: us, away: Math.sign(arc) * 1.15, from: s.start + (s.end - s.start) * 0.42 }; return;
    }
    if (!this.crowd || s.camera !== 'crowd' || this.joinIn(s)) return;
    this.pose(t, s);
    const a = this.crowdSide + this.crowdTurn * 0.17, face = Math.atan2(Math.cos(a), Math.sin(a)), spots = [];
    const spot = (out, side) => ({ x: Math.cos(a) * out - Math.sin(a) * side, z: Math.sin(a) * out + Math.cos(a) * side, face, out, side });
    for (const [out, n, gap] of [[1.5, 3, 0.62], [0.75, 4, 0.6], [-0.25, 4, 0.72], [-1.1, 5, 0.68]]) for (const i of [1, 0, 2, 3, 4].filter((q) => q < n)) spots.push(spot(out + (i % 2) * 0.16, (i - (n - 1) / 2) * gap));
    const pip = spot(1.05, 0.06); for (let i = spots.length - 1; i >= 0; i--) if (Math.hypot(spots[i].x - pip.x, spots[i].z - pip.z) < 0.68 || spots[i].out > pip.out && Math.abs(spots[i].side - pip.side) < 0.45) spots.splice(i, 1);
    const ready = this.people.filter((pp) => pp.joinAt === undefined || pp.joinAt < s.start - 1);
    ready.sort((p, q) => (q.name ? 1 : 0) - (p.name ? 1 : 0)).slice(0, spots.length).forEach((pp, i) => { pp.spot = spots[i]; });
    this.pipSpot = pip;
  }

  // where Pip is on the lap around the square, and the villagers strung out behind
  runAngle(t, s, dir) { return this.stage + Math.sin(s.start * 13.37) * 2 + dir * (t - s.start) * 0.75; }
  runAlong(t) {
    const s = this.shotAt(t); if (!this.running || s.camera !== 'chase') return;
    const on = (back, r) => { const a = this.runAngle(t, s, this.runDir) - this.runDir * back; return { x: Math.cos(a) * r, z: Math.sin(a) * r, face: Math.atan2(-Math.sin(a) * this.runDir, Math.cos(a) * this.runDir) }; };
    this.pipRun = on(0, 1.95);
    this.running.forEach((pp, i) => { pp.spot = on(0.42 + i * 0.2 + 0.03 * Math.sin(t * 2.1 + i * 2), i % 2 ? 1.62 : 2.22); });
  }

  joinIn(s) { return this.events.find((ev) => ev.type === 'join' && ev.t >= s.start - 0.1 && ev.t < s.end); }

  // villagers who would stand at the lens or in front of the subject at any point of this shot
  crowdBlocking(s) {
    const out = new Set(), last = Math.max(s.start, s.end - 0.05);
    if (!this.crowd || ![...CLOSE, 'pip', 'crowd', 'chase'].includes(s.camera)) return out;
    for (let i = 0; i <= 6; i++) {
      const t = s.start + (last - s.start) * i / 6;
      const { look } = this.pose(t, s), c = this.camera.position, dx = look.x - c.x, dz = look.z - c.z, len = Math.hypot(dx, dz) || 1;
      const subject = s.camera === 'pip' ? len : s.camera === 'crowd' ? 0 : len * 0.75;
      this.people.forEach((pp, i) => {
        if (pp.spot) return;
        if (s.camera === 'chase') { if (Math.hypot(pp.x, pp.z) < 2.9 + pp.loop) out.add(i); return; }
        if (pp.joinAt !== undefined && pp.joinAt >= s.start - 0.1 && pp.joinAt < s.end) return;
        const x = pp.x - c.x, z = pp.z - c.z, ahead = (x * dx + z * dz) / len, side = Math.abs(x * -dz + z * dx) / len;
        if (Math.hypot(x, z) - pp.loop < 2.4 || (ahead > 0 && ahead < subject && side - pp.loop < 0.75)) out.add(i);
      });
    }
    return out;
  }

  // which side to film a building from: outside looking in, turned a little if another big one would fill the background
  sideFor(s, target, seed, d) {
    if (s !== this.sideShot) {
      this.sideShot = s;
      this.side = this.openAngle(this.outward(target, seed), [0, 0.35, -0.35, 0.7, -0.7, 1, -1], (a) => this.backdrop(new THREE.Vector3(target.x + Math.cos(a) * d, 1, target.z + Math.sin(a) * d), target, s.target) + 0.2 * this.lost(new THREE.Vector3(target.x + Math.cos(a) * d, 1.2, target.z + Math.sin(a) * d), target));
    }
    return this.side;
  }

  // The island against the sky at time t: how far it tips (radians), how far it has climbed (negative: sunk). Shots carry it as `ground`.
  footing(t) {
    const g = this.shotAt(t).ground; let tip = 0, climb = 0;
    if (g && g.kind) {
      const q = t - g.t + (g.t <= 0 ? 0.55 : 0), side = Math.sin(g.t * 5.7 + 1) > 0 ? 1 : -1;   // the opening starts in the middle of it
      if (g.kind === 'tip') tip = side * 0.21 * (1 - Math.exp(-q * 2.4)) * (1 + 0.2 * Math.sin(q * 2.9));
      else { climb = (g.kind === 'rise' ? 1 : -1) * 3.2 * (q - (1 - Math.exp(-q * 3)) / 3); tip = g.kind === 'sink' ? side * (0.06 * (1 - Math.exp(-q * 2)) + 0.035 * Math.sin(q * 3.7)) : 0.018 * Math.sin(q * 2.2); }
    }
    for (const e of this.events) if (e.type === 'crumble' || e.type === 'attack') { const d = t - e.t; if (d > 0 && d < 3) tip += 0.07 * Math.sin(d * 6.5) * Math.exp(-d * 1.7); }   // it lurches
    return { tip, climb };
  }

  opens(s) { return s.start <= 0 && (s.camera === 'pip' || CLOSE.includes(s.camera) && !!this.byId[s.target]); }

  // Moves the camera for shot s at time t; returns where it looks and what the shadows should cover. The very first shot is one
  // long move that shows the whole island in the sky as well as who is in trouble.
  pose(t, s) {
    const p = this.framing(t, s); if (!this.opens(s)) return p;
    const cam = this.camera, R = this.R, T = t - s.start, D = s.end - s.start, lerp = THREE.MathUtils.lerp, turn = Math.sin(s.take * 2.3) > 0 ? 1 : -1;
    const inward = s.take % 3 === 0, k = inward ? ease(clamp((T + 0.45) / 1.5, 0, 1)) : 1 - ease(clamp((T - 0.55) / Math.min(1.5, D * 0.5), 0, 1));   // 1 is close
    const dx = cam.position.x - p.look.x, dz = cam.position.z - p.look.z, a = Math.atan2(dz, dx) + turn * (1 - k) * 0.75 + (inward ? 0 : turn * T * 0.11), near = inward ? 1 : s.camera === 'pip' ? lerp(0.56, 0.8, clamp(T / 0.8, 0, 1)) : lerp(0.88, 1, clamp(T / 0.8, 0, 1));
    const far = R * (4.15 - T * 0.12), d = lerp(far, Math.hypot(dx, dz) * near, Math.pow(k, 0.8)), up = lerp(R * 1.3, p.look.y + (cam.position.y - p.look.y) * near, k);
    p.look.lerp(new THREE.Vector3(0, -R * 0.12, 0), 1 - k); cam.position.set(p.look.x + Math.cos(a) * d, up, p.look.z + Math.sin(a) * d);
    cam.fov = lerp(46, cam.fov, k); p.half = lerp(R * 1.35, p.half, k); p.focus = p.focus.clone().lerp(new THREE.Vector3(0, 0, 0), 1 - k); p.lift = lerp(0.09, p.lift, k);
    return p;
  }

  framing(t, s) {
    const T = t - s.start, u = clamp(T / Math.max(0.01, s.end - s.start), 0, 1);
    // g is under way from the first frame and still moving at the cut; e starts and stops gently; snap rushes in and settles
    const e = smooth(u), g = u * (1.55 - 0.55 * u), snap = (after, speed = 9) => (T < after ? 0 : 1 - Math.exp(-(T - after) * speed) * (1 + (T - after) * speed));
    const R = this.R, lerp = THREE.MathUtils.lerp, take = s.take || 0;
    const target = this.targetPos(s.target);
    // wide shots stay on the sunny side; each one starts from its own angle
    const seed = this.stage + Math.sin(s.start * 13.37) * 0.9, turn = Math.sin(s.start * 7.1) > 0 ? 1 : -1;
    const cam = this.camera;
    let joinShot = false, roll = 0;
    let look = target.clone(), half = 9, lift = 0.09, focus = target.clone();
    const orbit = (a, d, h) => cam.position.set(Math.cos(a) * d, h, Math.sin(a) * d);
    const wide = () => { half = R * 1.35; focus = new THREE.Vector3(0, 0, 0); };
    switch (s.camera) {
      case 'flyin': {   // swoops in low and banks into the turn
        const k = easeOut(u); orbit(seed + turn * (1.5 - k * 1.3), lerp(R * 5.4, R * 2.7, k), lerp(R * 0.5, R * 1.3, smooth(k)));
        look = new THREE.Vector3(0, lerp(-3, 0, k), 0); cam.fov = lerp(56, 42, k); roll = -turn * 0.16 * (1 - k); wide(); break;
      }
      case 'topdown': {   // a corkscrew, down toward the square or up away from it
        const k = take % 2 ? g : 1 - g; orbit(seed + turn * (g - 0.5) * 1.1, lerp(R * 1.5, R * 0.95, k), lerp(R * 2.5, R * 1.45, k)); look = new THREE.Vector3(0, 0, 0); cam.fov = 44; roll = turn * (0.5 - g) * 0.22; wide(); break;
      }
      case 'closeup': case 'push': {
        const size = this.targetSize(s.target), flat = this.flatness(s.target), base = size * 1.65 + 2.1, side = this.sideFor(s, target, seed, base);
        let a, d, h;
        if (s.camera === 'push') {   // comes down out of the air in a curve and lands in front of it
          const k = 1 - Math.pow(1 - clamp(T / Math.min(1.5, (s.end - s.start) * 0.8), 0, 1), 3); a = side + turn * (lerp(1.0, 0.28, k) - 0.1 * u); d = base * (lerp(1.75, 1.0, k) - 0.05 * u); h = lerp(2.6 + size * 0.5, 0.8, k); roll = turn * 0.1 * (1 - k);
        } else if (take % 3 === 0) { a = side + turn * (0.5 - g * 0.85); d = base * lerp(1.05, 0.9, g); h = lerp(0.5, 0.95, g); }   // around it
        else if (take % 3 === 1) { a = side + turn * (0.32 - g * 0.3); d = base * lerp(1.12, 0.94, g); h = lerp(-0.15, 1.9 + size * 0.2, g); look.y += size * lerp(-0.12, 0.05, g); }   // up along it
        else { a = side + turn * (0.3 - g * 0.22); d = base * (1.22 - 0.27 * snap(0.12, 8) - 0.07 * u); h = 0.7; roll = turn * 0.05 * (1 - snap(0.12, 8)); }   // jumps in
        cam.position.set(target.x + Math.cos(a) * d, Math.max(0.55, target.y + size * 0.28 + h + size * 0.75 * flat), target.z + Math.sin(a) * d); cam.fov = 40; half = size + 6;
        if (this.fireIn(s)) { cam.position.x += Math.cos(a) * size * 0.7; cam.position.z += Math.sin(a) * size * 0.7; look.y += size * 0.3; look.lerp(this.tipAt(s.target, look.y), 0.75); }   // room above and beside it for the shot
        break;
      }
      case 'meet': {   // Pip next to a building, looking up at it and then at us
        const size = this.targetSize(s.target), base = size * 1.35 + 3, a = this.sideFor(s, target, seed, base) + (s === this.meetShot ? this.meetSide : turn) * lerp(-0.08, 0.2, g), d = base * lerp(1.2, 0.97, g);
        cam.position.set(target.x + Math.cos(a) * d, lerp(0.75, 1.5, g) + size * 0.12 + size * 0.5 * this.flatness(s.target), target.z + Math.sin(a) * d); cam.fov = 40; half = size + 6;
        look.y = Math.max(0.9, target.y * 0.9); break;
      }
      case 'chase': {   // everyone runs around the square and the camera runs ahead of them, leaning into the bend
        const dir = this.runDir ?? turn, a = this.runAngle(t, s, dir) + dir * lerp(1.33, 1.2, g), d = 3.2 - 0.2 * Math.sin(T * 1.9);
        cam.position.set(Math.cos(a) * d, 0.85 + 0.25 * g + Math.abs(Math.sin(T * 6)) * 0.035, Math.sin(a) * d); const b = this.runAngle(t, s, dir) - dir * 0.08; look = new THREE.Vector3(Math.cos(b) * 1.8, 0.78, Math.sin(b) * 1.8); cam.fov = 47; roll = dir * (0.06 + 0.025 * Math.sin(T * 2.6)); half = 7; focus = new THREE.Vector3(0, 0, 0); break;
      }
      case 'pip': {
        const stand = new THREE.Vector3(this.pip.position.x, 0.5, this.pip.position.z);
        // film from whichever side has nothing standing in front of the lens
        const room = (q) => Math.min(3, ...this.occupied.slice(1).flatMap(([x, z, r]) => [1.6, 2.6, 3.6, 4.6, 5.4].map((d1) => Math.hypot(stand.x + Math.sin(q) * d1 - x, stand.z + Math.cos(q) * d1 - z) - r)));
        if (s !== this.pipShot) {
          this.pipShot = s;
          this.pipSide = this.openAngle(0.45, [0.3, -0.3, 0.9, -0.9, 1.5, -1.5, 2.1, -2.1], (q) =>
            Math.max(0, 1.5 - room(q)) * 2 + this.backdrop(new THREE.Vector3(stand.x + Math.sin(q) * 4.4, 1, stand.z + Math.cos(q) * 4.4), stand) + 0.15 * this.lost(new THREE.Vector3(stand.x + Math.sin(q) * 4.4, 1, stand.z + Math.cos(q) * 4.4), stand));
        }
        const side = this.pipSide, mood = s.mood || '';
        let off = turn * lerp(0.26, -0.16, g), d = lerp(4.9, 3.6, g), h = lerp(1.15, 0.85, g); cam.fov = 36;
        if (s.react) { d = lerp(3.95, 3.5, u) ; cam.fov = lerp(47, 36, snap(0.04, 13)); off = turn * lerp(0.12, -0.04, g); h = 0.95; roll = turn * 0.05 * (1 - snap(0.04, 13)); }   // snaps in on the reaction
        else if (mood === 'scared' && take % 2 === 0) { const w = lerp(3.3, 7.2, g); d = w; cam.fov = 2 * THREE.MathUtils.radToDeg(Math.atan(4.1 * Math.tan(THREE.MathUtils.degToRad(18)) / w)); h = 0.95; off = turn * 0.1; }   // the world closes in while Pip stays the same size
        else if (mood === 'shocked') { d = lerp(4.3, 3.9, u); cam.fov = lerp(46, 33, snap(0.15, 11)); off = turn * lerp(0.2, 0.02, g); }
        else if (mood === 'amazed' || mood === 'curious') { h = lerp(0.3, 1.25, g); d = lerp(3.7, 4.3, g); off = turn * lerp(0.35, -0.1, g); }   // up from the grass
        else if (take % 2) { off = turn * lerp(0.62, -0.42, g); d = lerp(4.5, 3.9, g); h = lerp(0.7, 1.15, g); }   // half way around
        this.pip.rotation.y = side + off * 0.55 + Math.sin(t * 0.9) * 0.24;
        const a = side + off;
        cam.position.set(stand.x + Math.sin(a) * d, h, stand.z + Math.cos(a) * d); look = stand.clone().add(new THREE.Vector3(0, 0.2, 0)); half = 6; focus = stand; lift = 0.1; break;
      }
      case 'crowd': {
        if (this.joinIn(s)) {   // over the village and down, face to face with the newest villagers
          const k = easeOut(clamp(T / 1.6, 0, 1)); orbit(this.stage + turn * (lerp(0.4, 0.06, k) - 0.06 * u), lerp(10.4, 8.5, k) - 0.4 * u, lerp(4.6, 1.75, k)); look = new THREE.Vector3(Math.cos(this.stage) * 2.7, 0.7, Math.sin(this.stage) * 2.7); cam.fov = 44; joinShot = true; half = 7; focus = look.clone(); break;
        }
        // low shot past a few villagers toward the village square
        const crane = take % 2 === 1, k = easeOut(clamp(T / 1.5, 0, 1)), far = crane ? lerp(7.2, 5.2, k) - 0.3 * u : lerp(5.6, 4.9, g);
        if (s !== this.crowdShot) {
          this.crowdShot = s; this.crowdTurn = turn;
          const from = (a) => new THREE.Vector3(Math.cos(a) * 5.2, 1, Math.sin(a) * 5.2), square = new THREE.Vector3(0, 1, 0);
          this.crowdSide = this.openAngle(seed, [0, 0.4, -0.4, 0.8, -0.8, 1.2, -1.2, 1.6, -1.6], (a) => Math.max(...[-0.1, 0.2, 0.45].map((q) => this.backdrop(from(a + turn * q), square))));
        }
        orbit(this.crowdSide + turn * (crane ? lerp(0.42, 0.14, k) : lerp(-0.05, 0.4, g)), far, crane ? lerp(3.5, 1.05, k) : lerp(0.85, 1.25, g)); look = new THREE.Vector3(0, 0.75, 0); cam.fov = 40; half = 8; focus = new THREE.Vector3(0, 0, 0); break;
      }
      case 'under': {   // along the rock and up toward the edge
        const a = (this.water ?? seed) + turn * lerp(0.95, 0.15, g); orbit(a, R * lerp(3.1, 2.6, g), lerp(-R * 1.05, R * 0.05, g)); look = new THREE.Vector3(0, -R * 0.3, 0); cam.fov = 48; roll = turn * lerp(0.1, 0, g); wide(); break;
      }
      case 'rival': {
        const dir = this.rival.position.clone().setY(0).normalize();
        cam.position.copy(dir.clone().multiplyScalar(R * 1.2)).add(new THREE.Vector3(dir.z * turn * (g - 0.5) * 5, 3.2 + g * 1.2, -dir.x * turn * (g - 0.5) * 5));
        look = this.rival.position.clone(); cam.fov = lerp(25, 14, g); wide(); break;
      }
      case 'pan': {
        const size = s.target ? this.targetSize(s.target) : 3, d = size * 1.6 + 3, a = this.sideFor(s, target, seed, d), side = new THREE.Vector3(-Math.sin(a), 0, Math.cos(a));
        cam.position.set(target.x + Math.cos(a) * d, target.y + lerp(0.8, 1.4, g) + size * 0.25 + size * 0.75 * this.flatness(s.target), target.z + Math.sin(a) * d).addScaledVector(side, turn * (g - 0.5) * (4.2 + size * 0.5)); cam.fov = 42; half = size + 7;
        if (this.fireIn(s)) { cam.position.x += Math.cos(a) * size * 0.7; cam.position.z += Math.sin(a) * size * 0.7; look.y += size * 0.3; look.lerp(this.tipAt(s.target, look.y), 0.75); }
        break;
      }
      case 'sky': {
        // from below the edge up over it: the island against a big sky
        const k = 1 - Math.pow(1 - u, 1.7); orbit(seed + turn * lerp(-0.45, 0.25, g), R * lerp(2.5, 2.05, k), lerp(-R * 0.3, R * 0.5, k)); look = new THREE.Vector3(0, lerp(0.4, 3.6, smooth(k)), 0); cam.fov = 50; wide(); break;
      }
      default: {   // establish: the whole island, each time from another kind of flight
        const v = take % 3;
        if (v === 0) { orbit(seed + turn * (g - 0.5) * 0.95, lerp(R * 3.0, R * 2.45, g), R * lerp(1.4, 0.85, g)); roll = turn * 0.05 * (1 - g); }
        else if (v === 1) orbit(seed + turn * (0.3 - g * 0.55), lerp(R * 1.9, R * 2.9, g), R * lerp(0.6, 1.3, g));   // pulls away
        else { orbit(seed + turn * (0.5 - g * 0.6), lerp(R * 3.1, R * 2.4, g), R * lerp(0.05, 1.15, smooth(g))); roll = -turn * 0.07 * (1 - g); }   // up over the edge
        look = new THREE.Vector3(0, -0.3, 0); cam.fov = 42; wide();
      }
    }
    return { look, half, lift, focus, joinShot, roll };
  }

  // Points the camera for time t: the move of the shot, a hand that is never quite still, and the island's own tilt. The island stays
  // put and the sky turns around it, so nothing on the island has to know.
  aim(t, s) {
    const cam = this.camera, p = this.pose(t, s), { look } = p, far = cam.position.distanceTo(look);
    const sway = (k) => Math.sin(t * 1.13 + k * 2.1) * 0.5 + Math.sin(t * 2.37 + k * 4.7) * 0.32 + Math.sin(t * 4.9 + k * 1.3) * 0.13, tense = s.mood === 'scared' || s.mood === 'shocked' ? 1.9 : 1;
    cam.position.y += sway(1) * 0.012 * Math.min(far, 9) * 0.6; look.x += sway(2) * 0.007 * far * tense; look.y += sway(3) * 0.006 * far * tense;
    // a thump when a building lands or the ground breaks
    let shake = 0;
    for (const ev of this.events) { const d = t - ev.t - (ev.type === 'build' ? 1.2 : 0), len = ev.type === 'crumble' ? 1.6 : 0.4; if ((ev.type === 'build' || ev.type === 'crumble' || ev.type === 'remove') && d > 0 && d < len) shake = Math.max(shake, 1 - d / len); }
    for (const ev of this.events) if (ev.type === 'attack') for (const h of ev.hits) { const d = t - ev.t - h.t; if (d > 0 && d < 0.4) shake = Math.max(shake, 1 - d / 0.4); }
    for (const ev of this.events) if (ev.type === 'fire') { const d = t - ev.t - 0.4; if (d > 0 && d < 0.35) shake = Math.max(shake, 0.8 * (1 - d / 0.35)); }
    const amp = shake * 0.012 * far;
    look.x += Math.sin(t * 61) * amp; look.y += Math.sin(t * 73 + 1) * amp;
    cam.fov *= 1 - 0.035 * shake;
    // shift the picture up so the subject sits between the stats and the captions
    cam.setViewOffset(W, H, 0, H * p.lift * -1 + H * 0.13, W, H);
    cam.lookAt(look); cam.rotateZ((p.roll || 0) + sway(5) * 0.006 * tense + Math.sin(t * 53) * shake * 0.008);
    const { tip, climb } = this.footing(t), axis = look.clone().sub(cam.position).setY(0).normalize(), turn = new THREE.Quaternion().setFromAxisAngle(axis, tip);
    const pivot = look.clone().setY(Math.min(look.y, 0));   // the ground under the subject stays where it is
    cam.position.sub(pivot).applyQuaternion(turn).add(pivot); cam.quaternion.premultiply(turn);
    return { ...p, tip, climb, turn, pivot };
  }

  // the sky, the clouds and everyone's balance follow the tilt
  lean({ pivot, tip, climb, turn }) {
    const cam = this.camera, drop = Math.sign(climb) * Math.min(11, Math.abs(climb));
    this.heaven.quaternion.copy(turn); this.heaven.position.copy(pivot).sub(pivot.clone().applyQuaternion(turn)); this.heaven.position.y -= drop; this.heaven.updateMatrixWorld(true);
    for (const m of this.stream) {
      m.visible = Math.abs(climb) > 0.02; if (!m.visible) continue;
      const { a, d, at } = m.userData, span = 34, y = (((at - climb * 2.6) % span) + span) % span - 15, x = Math.cos(a) * d, z = Math.sin(a) * d;
      const out = Math.hypot(x - cam.position.x, z - cam.position.z), gone = smooth(Math.min(y + 15, span - 15 - y) / 5) * smooth((out - 4) / 4) * smooth(Math.abs(climb) / 0.4);
      m.position.set(x, y, z); m.scale.setScalar(Math.max(0.001, gone));
    }
    if (Math.abs(tip) < 0.002) return;
    const upright = new THREE.Quaternion().slerp(turn, 0.75), m = new THREE.Matrix4(), q = new THREE.Matrix4().makeRotationFromQuaternion(upright), v = new THREE.Vector3();
    this.pip.quaternion.premultiply(upright);
    if (this.crowd) for (const layer of this.crowd) for (let i = 0; i < this.people.length; i++) { layer.getMatrixAt(i, m); v.setFromMatrixPosition(m); m.premultiply(q).setPosition(v); layer.setMatrixAt(i, m); }
  }

  placeCamera(t) {
    const s = this.shotAt(t), R = this.R, cam = this.camera;
    if (s !== this.lastShot) { this.blocking = this.crowdBlocking(s); this.clearShot(s); }
    const aimed = this.aim(t, s), { look, half, focus } = aimed;
    this.lean(aimed);
    this.wideShot = half >= R; this.reach = THREE.MathUtils.lerp(0.42, 0.9, this.opens(s) ? smooth((half - 9) / (R * 1.3 - 9)) : this.wideShot ? 1 : 0);
    if (this.blocking.size) { const none = new THREE.Matrix4().makeScale(0, 0, 0); for (const i of this.blocking) for (const layer of this.crowd) layer.setMatrixAt(i, none); }
    // shadows refresh on every second frame and at each cut
    if (Math.round(t * (this.spec.fps || 30)) % 2 === 0 || s !== this.lastShot || Math.abs(t - (this.lastT ?? -9)) > 0.05) { this.aimSun(focus, half); this.renderer.shadowMap.needsUpdate = true; }
    const cut = s !== this.lastShot;
    this.lastShot = s; this.lastT = t;
    for (const g of this.decor) g.visible = !this.away.has(g);
    for (const l of this.lamps) l.visible = !this.away.has(l);
    for (const o of Object.values(this.byId)) if (this.away.has(o) && o.visible) { o.visible = false; this.hidden.push(o); }
    this.pip.visible = !this.away.has(this.pip);
    if (s.camera === 'topdown') this.trader.visible = false;   // it would cover the island
    for (const ev of this.events) if (ev.stars && ev.building.id !== s.target && half < R) { ev.stars.visible = false; ev.dust.visible = false; }
    this.act(t, s);
    // in close shots the lamp light comes from beside the camera, so faces are lit and not only backs
    if (this.lampLight) { if (half < R) this.lampLight.position.lerpVectors(look, cam.position, 0.55).add(new THREE.Vector3(0.8, 1.3, 0)); else this.lampLight.position.set(0, 2.6, 0); }
    this.sortClouds(); this.cullMeadow();
    this.placeTags(t, s, cut);
  }

  tipAt(id, y) { const o = this.byId[id]; o.userData.tip = o.userData.tip || this.tipOf(o); return o.userData.tip.clone().setY(y); }

  // the middle of a build's topmost bit, which is where its nozzle, lamp or lid usually is
  tipOf(o) {
    const v = new THREE.Vector3(), pts = []; o.updateWorldMatrix(true, true);
    o.traverse((m) => { if (!m.isMesh || !m.visible) return; const p = m.geometry.attributes.position; for (let i = 0; i < p.count; i += 2) pts.push(v.fromBufferAttribute(p, i).applyMatrix4(m.matrixWorld).clone()); });
    const top = pts.reduce((a, p) => Math.max(a, p.y), -1e9), low = pts.reduce((a, p) => Math.min(a, p.y), 1e9), tip = pts.filter((p) => p.y > top - (top - low) * 0.12);
    return tip.reduce((a, p) => a.add(p), new THREE.Vector3()).divideScalar(tip.length);
  }

  fireIn(s) { return this.events.find((ev) => ev.type === 'fire' && ev.flare && ev.id === s.target && ev.t >= s.start - 1 && ev.t < s.end); }

  // Builds react: a bounce when the camera cuts to one, and a squash and kick when it fires. Runs after the camera is placed,
  // so the framing never wobbles with them.
  act(t, s) {
    this.play(t, s);
    const cam = this.camera, squash = (o, k) => { const b = o.userData.base ?? (o.userData.base = o.scale.x); o.scale.set(b * (1 - k * 0.5), b * (1 + k), b * (1 - k * 0.5)); this.acted.push(o); };
    const o = this.byId[s.target], d = t - s.start - 0.08;
    const busy = this.events.some((e) => (e.type === 'build' && e.building?.id === s.target && t < e.t + 2.2) || (e.type === 'remove' && e.id === s.target) || (e.type === 'fire' && e.id === s.target));
    if (o && !busy && !ACTS.includes(s.act) && CLOSE.includes(s.camera) && d > 0 && d < 0.8) squash(o, Math.sin(d * 17) * Math.exp(-d * 5.5) * 0.12);
    for (const e of this.events) if (e.type === 'fire' && e.flare) {
      const q = t - e.t, from = this.byId[e.id], on = q >= 0 && q < 2.2 && from.visible, CHARGE = 0.4;
      for (const m of [...e.beam, ...e.flare]) m.visible = false;
      if (e.ball) e.ball.visible = false; if (e.crow) e.crow.visible = false;
      this.updateBurst(e.sparks, -1, 1); this.updateBurst(e.gold, -1, 1); this.updatePuffs(e.smoke, -1);
      if (!on) { e.aim = null; continue; }
      if (!e.aim) {   // aims into the free sky beside the build, as seen from this shot
        const right = new THREE.Vector3(1, 0, 0).applyQuaternion(cam.quaternion);
        const muzzle = this.tipOf(from), lean = muzzle.clone().sub(from.position).dot(right), side = lean > 0 ? 1 : -1;   // the way it points
        const reach = Math.max(1.5, cam.position.distanceTo(muzzle) * 0.27);
        const at = muzzle.clone().project(cam), room = (0.68 - side * at.x) * cam.position.distanceTo(muzzle) * Math.tan(THREE.MathUtils.degToRad(cam.fov / 2)) * cam.aspect;   // to stay inside the picture
        e.aim = { muzzle, end: muzzle.clone().addScaledVector(right, side * Math.min(reach * 0.55, room)).add(new THREE.Vector3(0, reach * 0.46, 0)), right, side, reach };
      }
      const { muzzle, end, right, side, reach } = e.aim, fire = q - CHARGE, travel = e.style === 'shot' ? 0.32 : 0.05, hit = fire - travel;
      const kick = fire < 0 ? -0.13 * easeOut(q / CHARGE) : Math.sin(fire * 15) * Math.exp(-fire * 5) * 0.2;
      squash(from, kick + (fire > 0 && fire < 0.95 && e.beam.length ? Math.sin(t * 55) * 0.012 : 0));
      const [ball, core, far] = e.flare, grow = fire < 0 ? q / CHARGE : Math.max(0, 1 - fire / 0.9);
      ball.visible = core.visible = grow > 0; ball.position.copy(muzzle); core.position.copy(muzzle);
      ball.scale.setScalar((0.6 + reach * 0.75) * grow * (1 + 0.12 * Math.sin(t * 47))); core.scale.setScalar(reach * 0.35 * grow);
      if (fire >= 0) {
        const wide = Math.min(1, fire / 0.06) * clamp((0.95 - fire) / 0.2, 0, 1), to = end.clone().addScaledVector(right, side * Math.sin(fire * 5) * 0.12), dir = to.clone().sub(muzzle);
        for (const [i, m] of e.beam.entries()) {
          m.visible = wide > 0; m.position.copy(muzzle); m.quaternion.setFromUnitVectors(UP, dir.clone().normalize());
          const w = wide * reach * 0.42 * (1 + 0.16 * Math.sin(t * 61 + i * 2)); m.scale.set(w, dir.length() * (e.hit ? 1 : 6), w);   // with nothing to hit it runs on into the sky
        }
        if (e.ball && hit < 0) { const u = fire / travel; e.ball.visible = true; e.ball.position.copy(muzzle).lerp(end, u); e.ball.position.y += Math.sin(u * Math.PI) * reach * 0.15; e.ball.scale.setScalar(reach * 0.5); }
        if (e.style !== 'beam') { e.smoke.position.copy(muzzle).addScaledVector(UP, -0.15); this.updatePuffs(e.smoke, fire, 0.9); }
        const mark = e.style === 'burst' ? muzzle : end;
        if (e.style !== 'beam' || e.hit) {
          e.sparks.position.copy(mark); e.gold.position.copy(mark); this.updateBurst(e.sparks, hit, 1.2, 3); this.updateBurst(e.gold, hit - 0.04, 1.4, 3);
          far.visible = hit > 0 && hit < 0.5; far.position.copy(mark); far.scale.setScalar(reach * 1.5 * (1 - clamp(hit / 0.5, 0, 1)));
        }
      }
      if (e.crow && hit < 0.06) {   // the victim flaps in, right into it
        const u = clamp((q + 0.05) / (CHARGE + travel + 0.1), 0, 1); e.crow.visible = true;
        e.crow.position.copy(end).addScaledVector(right, side * (1 - u) * reach * 0.6).addScaledVector(UP, (1 - u) * reach * 0.35); e.crow.lookAt(muzzle); e.crow.scale.setScalar(reach * 0.36);
        const f = Math.sin(t * 22); e.crow.children.forEach((c) => { if (c.name === 'wingL') c.rotation.z = f * 0.7; if (c.name === 'wingR') c.rotation.z = -f * 0.7; });
      }
    }
  }

  // What the building in the picture does because the story says so: it floats, shakes, spins, hops, grows, shrinks or glows.
  play(t, s) {
    const o = this.byId[s.target], built = this.events.find((e) => e.type === 'build' && e.building.id === s.target), d = t - Math.max(s.start, built ? built.t + 1.95 : 0), k = smooth(d / 0.55), aura = this.aura || (this.aura = [glowSprite('#ffe48a', 1, 1), glowSprite('#ffffff', 1, 1), ...Array.from({ length: 12 }, () => glowSprite('#fff0a8', 1, 1))]);
    if (!aura[0].parent) for (const g of aura) this.scene.add(g);
    for (const g of aura) g.visible = false;
    this.dream(t, s);
    if (!o || !ACTS.includes(s.act) || !o.visible || d <= 0 || this.fireIn(s)) return;
    const size = this.targetSize(s.target), scale = (k1) => { const b = o.userData.base ?? (o.userData.base = o.scale.x); o.scale.setScalar(b * k1); this.acted.push(o); };
    o.userData.rest = { x: o.position.x, y: o.position.y, turn: o.rotation.y }; this.moved.push(o);
    if (s.act === 'float') { o.position.y += k * size * (0.2 + 0.03 * Math.sin(d * 2.4)); o.rotation.z = k * 0.07 * Math.sin(d * 1.7); o.rotation.y += k * 0.16 * Math.sin(d * 0.9); }
    if (s.act === 'shake') { o.position.x += k * Math.sin(t * 47) * 0.028 * size * 0.5; o.rotation.z = k * Math.sin(t * 39) * 0.022; }
    if (s.act === 'spin') o.rotation.y += 2.6 * (d < 0.55 ? 0.55 * (d / 0.55) ** 2 / 2 : d - 0.275);
    if (s.act === 'hop') { const u = (d * 1.9) % 1, air = Math.sin(Math.PI * clamp((u - 0.14) / 0.72, 0, 1)), b = o.userData.base ?? (o.userData.base = o.scale.x), sq = 0.1 * k * (air > 0 ? air * 0.7 : -Math.sin(Math.PI * (u < 0.14 ? u : 1 - u) / 0.14)); o.position.y += k * air * size * 0.16; o.scale.set(b * (1 - sq / 2), b * (1 + sq), b * (1 - sq / 2)); this.acted.push(o); }
    if (s.act === 'grow') scale(1 + 0.3 * elastic(clamp((d - 0.25) / 1.1, 0, 1)));
    if (s.act === 'shrink') scale(1 - 0.52 * elastic(clamp((d - 0.25) / 1.1, 0, 1)));
    if (s.act === 'glow') {
      const mid = this.targetPos(s.target), back = mid.clone().sub(this.camera.position).normalize(), beat = k * (0.85 + 0.15 * Math.sin(t * 5));
      aura[0].visible = aura[1].visible = true;
      aura[0].position.copy(mid).addScaledVector(back, size * 0.7); aura[0].scale.setScalar(size * 2.1 * beat); aura[0].material.opacity = 0.5 * beat;
      aura[1].position.copy(mid).addScaledVector(back, -size * 0.6); aura[1].scale.setScalar(size * 1.5 * beat); aura[1].material.opacity = 0.16 * beat;
      for (let i = 0; i < 12; i++) { const g = aura[i + 2], u = (t * 0.45 + i * 0.618) % 1, a = i * 2.4; g.visible = true; g.position.set(o.position.x + Math.cos(a) * size * 0.55, u * size * 1.15, o.position.z + Math.sin(a) * size * 0.55); g.scale.setScalar(0.32 * k * Math.sin(Math.PI * u)); }
    }
  }

  // Zs rise from whoever sleeps
  dream(t, s) {
    if (!this.zs) {
      const c = document.createElement('canvas'); c.width = c.height = 96; const x = c.getContext('2d'); x.font = '84px "Lilita One", sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.lineWidth = 12; x.lineJoin = 'round'; x.strokeStyle = '#2a1f45'; x.strokeText('Z', 48, 52); x.fillStyle = '#ffffff'; x.fillText('Z', 48, 52);
      const map = new THREE.CanvasTexture(c); map.colorSpace = THREE.SRGBColorSpace;
      this.zs = [0, 1, 2].map(() => { const z = new THREE.Sprite(new THREE.SpriteMaterial({ map, transparent: true, fog: false, toneMapped: false, depthWrite: false, depthTest: false })); z.renderOrder = 6; this.overlay.add(z); return z; });
    }
    const on = s.act === 'sleep' && this.pip.visible, right = new THREE.Vector3(1, 0, 0).applyQuaternion(this.camera.quaternion);
    this.zs.forEach((z, i) => { const q = (t - s.start) * 0.55 - i / 3, u = q % 1; z.visible = on && !this.wideShot && q > 0; if (!z.visible) return; z.position.copy(this.pip.position).addScaledVector(right, 0.3 + u * 0.35 + 0.06 * Math.sin(u * 9)).setY(1.15 + u * 0.75); z.scale.setScalar(0.14 + u * 0.16); z.material.opacity = Math.min(1, u * 6, (1 - u) * 4); });
  }

  // Does this tree, bush or rock stand between the camera and what it looks at, or right at the lens?
  inWay(g, from, to, row = false, pip = null) {   // row: new villagers stand side by side, so clear a wider strip
    const seg = to.clone().sub(from), len2 = seg.lengthSq(), p = new THREE.Vector3(), low = g.userData.low;
    if (pip && Math.hypot(g.position.x - pip.x, g.position.z - pip.z) < 1.15) return true;
    for (const y of low ? [0.3] : [0.4, 1.6, 2.8]) {   // trunk, middle and canopy of the tree
      p.set(g.position.x, y, g.position.z);
      const u = clamp(p.clone().sub(from).dot(seg) / len2, 0, 1), dist = p.distanceTo(from.clone().addScaledVector(seg, u));
      if ((u > 0 && (row || u < 0.95) && dist < (row ? 2.3 : low ? 1.1 : 1.6)) || p.distanceTo(from) < (low ? 2 : 3.2)) return true;
    }
    return false;
  }

  // Everything that has to step aside for a shot is chosen once, for the whole path of the camera, so nothing vanishes or pops
  // up while you watch. Wide shots hide nothing.
  clearShot(s) {
    const away = this.away = new Set(), last = Math.max(s.start, s.end - 0.02), builds = Object.entries(this.byId), c = new THREE.Vector3(), q = new THREE.Vector3(), N = s.start <= 0 ? 30 : 12;
    for (let i = 0; i <= N; i++) {
      const { look, half, joinShot } = this.pose(s.start + (last - s.start) * (i / N), s), cam = this.camera.position, wide = half >= this.R, line = new THREE.Line3(cam.clone(), look);
      const near = CLOSE.includes(s.camera) ? Math.max(4, cam.distanceTo(look) * 0.8 + 0.4) : 4;
      if (s.camera !== 'pip' && (joinShot || !this.pipSpot && !this.pipRun && cam.distanceTo(this.pip.position) < near)) away.add(this.pip);
      if (wide) continue;
      const pal = s.camera === 'meet' && this.pipSpot ? new THREE.Vector3(this.pipSpot.x, 0.6, this.pipSpot.z) : null;
      for (const g of this.decor) if (!away.has(g) && (this.inWay(g, cam, look, joinShot, pal || (s.camera === 'pip' ? this.pip.position : null)) || pal && this.inWay(g, cam, pal))) away.add(g);
      const fx = look.x - cam.x, fz = look.z - cam.z, len = Math.hypot(fx, fz) || 1;
      for (const [id, o] of builds) {   // a building at the lens or in front of the subject would fill the frame
        if (id === s.target || away.has(o)) continue;
        c.copy(o.position).setY(0.7); line.closestPointToPoint(c, true, q);
        const ox = c.x - cam.x, oz = c.z - cam.z, ahead = (ox * fx + oz * fz) / len, side = Math.abs(ox * -fz + oz * fx) / len, r = this.spanOf(o);
        const front = s.target && s.camera !== 'crowd' && ahead > -r && ahead < len * 0.85 && side - r < Math.max(0, ahead) * 0.3 + 0.3;
        if (front || q.distanceTo(c) < Math.max(1.35, r + 0.35) && q.distanceTo(look) > Math.max(0.6, r * 0.6)) away.add(o);
      }
      for (const l of this.lamps) {   // nothing small right in front of the lens either
        c.copy(l.position).setY(look.y); line.closestPointToPoint(c, true, q);
        const clear = Math.hypot(l.position.x - cam.x, l.position.z - cam.z) > 3 && ((s.camera === 'crowd' && l.position.x * cam.x + l.position.z * cam.z < 0) || Math.hypot(q.x - c.x, q.z - c.z) > 0.8 || q.distanceTo(look) < 0.6);
        if (!clear) away.add(l);
      }
    }
  }

  // how many trees a camera at this spot would have to do without: angles that keep the scenery win
  lost(from, to) { return this.decor.reduce((n, g) => n + (this.inWay(g, from, to) ? 1 : 0), 0); }

  // The mood of the crowd as amounts that rise and fall smoothly: cheer (0 to 1), panic, sadness and fright.
  crowdFeel(t) {
    let cheer = 0, panic = 0, sleep = 0, stare = 0;
    const act = this.shotAt(t).act, since = smooth((t - this.shotAt(t).start) / 0.5);
    if (act === 'dance') cheer = 0.85 * since; if (act === 'run') panic = 1; if (act === 'sleep') sleep = clamp((t - this.shotAt(t).start) / 0.9, 0, 1); if (act === 'stare') stare = since;
    const swell = (d, len) => clamp(d / 0.2, 0, 1) * (1 - d / len);
    for (const e of this.events) {
      const d = t - e.t; if (d <= 0) continue;
      if ((e.type === 'cheer' || e.type === 'build' || (e.type === 'coins' && !e.lost) || e.type === 'fireworks' || e.type === 'fire') && d < 2.2) cheer = Math.max(cheer, swell(d, 2.2));
      if (e.type === 'join' && d < 3) cheer = Math.max(cheer, 0.55 * clamp(d / 0.2, 0, 1) * clamp((3 - d) / 0.5, 0, 1));
      if (e.type === 'attack') panic = Math.max(panic, clamp(d / 0.3, 0, 1) * clamp((4 - d) / 0.6, 0, 1));
    }
    const calm = (1 - clamp(cheer * 4, 0, 1)) * (1 - panic), N = 24, from = this.shotAt(t).start; let low = 0, fright = 0;
    for (let i = 0; i < N; i++) { const m = this.moodAt(Math.max(t - i * 0.0125, from)); if (m === 'sad') low += 1 / N; if (m === 'scared' || m === 'shocked') fright += 1 / N; }
    return { cheer, panic, low: low * calm, fright: fright * calm, sleep, stare };
  }

  // How long the villagers have been walking by time t: they stand still while they cheer, so their feet never slide.
  walked(t) {
    const step = 1 / 60;
    if (!this.walkTable) { this.walkTable = [0]; for (let i = 0; i * step < (this.spec.duration || 60) + 2; i++) this.walkTable.push(this.walkTable[i] + step * (1 - Math.min(1, this.crowdFeel(i * step).cheer * 1.5))); }
    const k = clamp(t / step, 0, this.walkTable.length - 2), i = Math.floor(k); return this.walkTable[i] + (this.walkTable[i + 1] - this.walkTable[i]) * (k - i);
  }

  renderAt(t) {
    this.animate(t);
    if (this.shotAt(t) !== this.lastShot) { this.gather(t, this.shotAt(t)); this.animate(t); }
    this.placeCamera(t);
    this.lens.render(this.scene, this.camera, { reach: this.reach, tint: this.sky.shade });
    this.renderer.autoClear = false; this.renderer.render(this.overlay, this.camera); this.renderer.autoClear = true;
    return this.renderer.domElement.toDataURL('image/jpeg', 0.93);
  }
}
