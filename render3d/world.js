// The floating-island world. Built from a JSON spec; renderAt(t) is a pure function of time,
// so every frame can be rendered independently and the result is deterministic.
import * as THREE from 'three';
import * as P from './props.js';

const W = 1080, H = 1920;

function rngFrom(seed) {
  let a = seed >>> 0;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const ease = (x) => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
const easeOut = (x) => 1 - Math.pow(1 - x, 3);
function elastic(x) { if (x <= 0) return 0; if (x >= 1) return 1; return Math.pow(2, -10 * x) * Math.sin((x * 10 - 0.75) * (2 * Math.PI) / 3) + 1; }

const SKIES = {
  day: { top: '#3d8bff', horizon: '#bfe6ff', sun: 2.6, hemi: 1.1, sunColor: '#fff4e0', fog: '#cfeaff' },
  sunset: { top: '#2f4f9e', horizon: '#ffb37a', sun: 2.2, hemi: 0.9, sunColor: '#ffc38a', fog: '#f7c7a0' },
  night: { top: '#070b24', horizon: '#2c3170', sun: 0.6, hemi: 0.45, sunColor: '#9fb3ff', fog: '#1a1f4a' },
  storm: { top: '#2a2f3a', horizon: '#6b7280', sun: 0.7, hemi: 0.6, sunColor: '#c8d0e0', fog: '#5a6070' },
};

export class World {
  constructor(spec) {
    this.spec = spec;
    this.rng = rngFrom(spec.seed || 1);
    const w = spec.world || {};
    this.R = 6 + 5 * (w.size || 1);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    const k = spec.scale || 1;
    this.renderer.setSize(Math.round(W * k / 2) * 2, Math.round(H * k / 2) * 2);
    this.renderer.setPixelRatio(1);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    document.body.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(42, W / H, 0.1, 900);
    this.sky = SKIES[w.time_of_day] || SKIES.day;
    this.byId = {};
    this.animated = [];
    this.buildSky();
    this.buildLights();
    this.buildIsland();
    // buildings with fixed spots (kept between episodes) are reserved before decor is scattered
    const fixed = [...(w.buildings || []), ...(spec.events || []).filter((e) => e.type === 'build' && e.building).map((e) => e.building)];
    for (const b of fixed) if (b.x !== undefined) this.occupied.push([b.x, b.z, P.radiusOf(b)]);
    this.buildDecor();
    this.buildBuildings(w.buildings || []);
    this.buildPeople(w.people || 0);
    this.buildCharacters();
    this.buildRival();
    this.buildEvents(spec.events || []);
  }

  // ---------------- environment ----------------
  buildSky() {
    const geo = new THREE.SphereGeometry(500, 32, 16);
    this.skyUniforms = { top: { value: new THREE.Color(this.sky.top) }, horizon: { value: new THREE.Color(this.sky.horizon) } };
    const m = new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, uniforms: this.skyUniforms,
      vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
      fragmentShader: 'uniform vec3 top; uniform vec3 horizon; varying vec3 vP; void main(){ float h = clamp(vP.y*1.6+0.25,0.0,1.0); gl_FragColor = vec4(mix(horizon, top, h),1.0); }',
    });
    this.skyMesh = new THREE.Mesh(geo, m);
    this.scene.add(this.skyMesh);
    this.scene.fog = new THREE.Fog(this.sky.fog, 60, 260);

    // cloud sea below and a few puffs around
    this.clouds = new THREE.Group();
    const cm = P.mat('#ffffff', { roughness: 1 });
    for (let i = 0; i < 70; i++) {
      const a = this.rng() * Math.PI * 2, d = 18 + this.rng() * 140;
      const puff = new THREE.Group();
      const n = 3 + Math.floor(this.rng() * 4);
      for (let k = 0; k < n; k++) {
        const s = new THREE.Mesh(P.jitter(new THREE.IcosahedronGeometry(2 + this.rng() * 3, 1), 0.6, this.rng), cm);
        s.position.set((this.rng() - 0.5) * 7, (this.rng() - 0.5) * 1.5, (this.rng() - 0.5) * 4);
        s.scale.y = 0.55; puff.add(s);
      }
      const y = i < 50 ? -16 - this.rng() * 14 : 6 + this.rng() * 18;
      puff.position.set(Math.cos(a) * d, y, Math.sin(a) * d);
      puff.userData.drift = 0.3 + this.rng() * 0.6;
      this.clouds.add(puff);
    }
    this.scene.add(this.clouds);
  }

  buildLights() {
    this.hemi = new THREE.HemisphereLight('#ffffff', '#6b8f5a', this.sky.hemi);
    this.scene.add(this.hemi);
    this.sun = new THREE.DirectionalLight(this.sky.sunColor, this.sky.sun);
    this.sun.position.set(18, 30, 14);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    const s = this.R * 1.6;
    Object.assign(this.sun.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: 1, far: 90 });
    this.sun.shadow.bias = -0.0005;
    this.scene.add(this.sun);
    this.ambient = new THREE.AmbientLight('#ffffff', 0.15);
    this.scene.add(this.ambient);
  }

  buildIsland() {
    const R = this.R, rng = this.rng;
    this.island = new THREE.Group();
    const top = new THREE.Mesh(P.jitter(new THREE.CylinderGeometry(R, R * 0.97, 0.8, 44, 1), 0.35, rng, true), P.mat('#69c04a'));
    top.position.y = -0.4; top.receiveShadow = true; this.island.add(top);
    const lip = new THREE.Mesh(P.jitter(new THREE.CylinderGeometry(R * 0.985, R * 0.92, 1.6, 30, 1), 0.4, rng, true), P.mat('#8a5a3c'));
    lip.position.y = -1.6; lip.castShadow = true; this.island.add(lip);
    const under = new THREE.Mesh(P.jitter(new THREE.ConeGeometry(R * 0.93, R * 1.25, 16, 5), R * 0.12, rng), P.mat('#8d8177'));
    under.rotation.x = Math.PI; under.position.y = -2.4 - R * 0.62; under.castShadow = true; this.island.add(under);
    for (let i = 0; i < 14; i++) {
      const a = rng() * Math.PI * 2, d = R * (0.3 + rng() * 0.5);
      const r = new THREE.Mesh(P.jitter(new THREE.DodecahedronGeometry(0.4 + rng() * 0.9, 0), 0.3, rng), P.mat(rng() > 0.5 ? '#7a6e65' : '#9a8f85'));
      r.position.set(Math.cos(a) * d, -3 - rng() * R * 0.9, Math.sin(a) * d); this.island.add(r);
    }
    // hanging roots / vines
    for (let i = 0; i < 18; i++) {
      const a = rng() * Math.PI * 2, len = 1 + rng() * 3;
      const v = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.02, len, 4), P.mat('#4f8a3a'));
      v.position.set(Math.cos(a) * R * 0.97, -1.5 - len / 2, Math.sin(a) * R * 0.97); this.island.add(v);
    }
    // path ring
    const path = new THREE.Mesh(new THREE.RingGeometry(1.6, 2.3, 32), P.mat('#d9c28f'));
    path.rotation.x = -Math.PI / 2; path.position.y = 0.012; path.receiveShadow = true; this.island.add(path);
    this.scene.add(this.island);
    this.occupied = [[0, 0, 2.3]];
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
    this.island.add(g);
    return g;
  }

  buildDecor() {
    const n = Math.floor(this.R * 1.2);
    this.decor = [];
    for (let i = 0; i < n; i++) {
      const r = this.rng(), type = r < 0.35 ? 'palm' : r < 0.5 ? 'pine' : r < 0.72 ? 'bush' : r < 0.88 ? 'rock' : 'flowers';
      const g = this.addProp(type);
      if (type === 'palm' || type === 'pine') this.decor.push(g);
    }
    // grass tufts, instanced
    const tuft = new THREE.ConeGeometry(0.06, 0.25, 3);
    const inst = new THREE.InstancedMesh(tuft, P.mat('#4fa83a'), 260);
    const m = new THREE.Matrix4();
    for (let i = 0; i < 260; i++) {
      const a = this.rng() * Math.PI * 2, d = Math.sqrt(this.rng()) * (this.R - 0.5);
      m.makeTranslation(Math.cos(a) * d, 0.1, Math.sin(a) * d); inst.setMatrixAt(i, m);
    }
    inst.receiveShadow = true; this.island.add(inst);
  }

  buildBuildings(list) {
    for (const b of list) {
      const g = this.addProp(b.type, b);
      this.byId[b.id] = g;
    }
  }

  buildPeople(count) {
    count = Math.min(count, 420);
    this.peopleCount = count;
    if (!count) return;
    const bodyGeo = new THREE.CapsuleGeometry(0.13, 0.26, 3, 8);
    const headGeo = new THREE.SphereGeometry(0.12, 10, 8);
    this.bodies = new THREE.InstancedMesh(bodyGeo, new THREE.MeshStandardMaterial({ roughness: 0.8 }), count);
    this.heads = new THREE.InstancedMesh(headGeo, new THREE.MeshStandardMaterial({ roughness: 0.7 }), count);
    this.bodies.castShadow = this.heads.castShadow = true;
    const shirts = ['#e63946', '#3e7cc9', '#ffd23f', '#5a9e57', '#f4a259', '#9b5de5', '#ffffff', '#2ec4b6', '#ff6b9a'];
    const skins = ['#f1c27d', '#e0ac69', '#c68642', '#8d5524', '#ffdbac'];
    const c = new THREE.Color();
    this.people = [];
    for (let i = 0; i < count; i++) {
      let x = 0, z = 0;
      for (let k = 0; k < 40; k++) {
        const a = this.rng() * Math.PI * 2, d = 1.0 + Math.pow(this.rng(), 1.5) * (this.R - 1.6);
        x = Math.cos(a) * d; z = Math.sin(a) * d;
        if (this.occupied.slice(1).every(([ox, oz, or]) => Math.hypot(x - ox, z - oz) > or + 0.15)) break;
      }
      this.people.push({ x, z, phase: this.rng() * 6.28, speed: 2 + this.rng() * 3, jump: this.rng() });
      this.bodies.setColorAt(i, c.set(shirts[i % shirts.length]));
      this.heads.setColorAt(i, c.set(skins[Math.floor(this.rng() * skins.length)]));
    }
    this.island.add(this.bodies, this.heads);
    this.crowdCenter = new THREE.Vector3(0, 0.5, 0);
  }

  buildCharacters() {
    this.pip = P.chick();
    this.pip.position.set(1.2, 0, 2.6);
    this.pip.scale.setScalar(1.15);
    this.island.add(this.pip);
    this.crows = [];
    for (let i = 0; i < 5; i++) { const cr = P.crow(); cr.visible = false; this.scene.add(cr); this.crows.push(cr); }
  }

  buildRival() {
    // gloomy neighbour island on the horizon
    const g = new THREE.Group();
    const top = new THREE.Mesh(P.jitter(new THREE.CylinderGeometry(7, 6.5, 1, 18), 0.4, this.rng, true), P.mat('#3d4a3a'));
    g.add(top);
    const under = new THREE.Mesh(P.jitter(new THREE.ConeGeometry(6.4, 9, 10, 3), 1.2, this.rng), P.mat('#3b3640'));
    under.rotation.x = Math.PI; under.position.y = -5; g.add(under);
    for (let i = 0; i < 6; i++) {
      const sp = new THREE.Mesh(new THREE.ConeGeometry(0.6 + this.rng() * 0.5, 4 + this.rng() * 5, 6), P.mat('#2a2633'));
      const a = this.rng() * 6.28, d = this.rng() * 4.5; sp.position.set(Math.cos(a) * d, 2.5, Math.sin(a) * d); g.add(sp);
    }
    g.position.set(-70, 4, -85);
    this.rival = g;
    this.scene.add(g);
    // a couple of friendly small islands for depth
    for (let i = 0; i < 3; i++) {
      const s = new THREE.Group();
      s.add(new THREE.Mesh(P.jitter(new THREE.CylinderGeometry(3, 2.8, 0.6, 14), 0.2, this.rng, true), P.mat('#69c04a')));
      const u = new THREE.Mesh(P.jitter(new THREE.ConeGeometry(2.8, 4, 8, 2), 0.6, this.rng), P.mat('#8d8177')); u.rotation.x = Math.PI; u.position.y = -2.3; s.add(u);
      const p = P.palm(this.rng); p.position.y = 0.3; s.add(p);
      const a = 0.6 + i * 1.7; s.position.set(Math.cos(a) * 75, -2 + i * 3, Math.sin(a) * 75);
      this.scene.add(s);
    }
  }

  // ---------------- events ----------------
  buildEvents(events) {
    this.events = events.map((e) => ({ ...e }));
    for (const e of this.events) {
      if (e.type === 'build' && e.building) {
        e.obj = this.addProp(e.building.type, e.building);
        this.byId[e.building.id] = e.obj;
        e.obj.visible = false;
        e.baseScale = e.obj.scale.x;
        e.dust = this.makeBurst('#d9c9b0', 18, 0.18);
        e.dust.position.copy(e.obj.position); this.island.add(e.dust);
      }
      if (e.type === 'remove' && this.byId[e.id]) e.obj = this.byId[e.id];
      if (e.type === 'coins') { e.burst = this.makeBurst('#ffcc33', 40, 0.16, true); this.island.add(e.burst); e.burst.position.set(e.x || 0, 0.5, e.z || 0); }
      if (e.type === 'fireworks') {
        e.bursts = [];
        for (let k = 0; k < 4; k++) {
          const b = this.makeBurst(['#ff4d6d', '#ffe14d', '#4dd2ff', '#4dff88'][k], 50, 0.12);
          b.position.set((this.rng() - 0.5) * this.R * 1.6, 10 + this.rng() * 6, (this.rng() - 0.5) * this.R * 1.6);
          b.material = b.material.clone(); b.material.emissive = new THREE.Color(['#ff4d6d', '#ffe14d', '#4dd2ff', '#4dff88'][k]); b.material.emissiveIntensity = 2;
          this.scene.add(b); e.bursts.push(b);
        }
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
        const n = 900, pos = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) { pos[i * 3] = (this.rng() - 0.5) * 50; pos[i * 3 + 1] = this.rng() * 30; pos[i * 3 + 2] = (this.rng() - 0.5) * 50; }
        const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
        e.rain = new THREE.Points(geo, new THREE.PointsMaterial({ color: '#cfe3ff', size: 0.12, transparent: true, opacity: 0.8 }));
        e.rainBase = pos.slice(); e.rain.visible = false; this.scene.add(e.rain);
      }
    }
  }

  makeBurst(color, n, size, coins = false) {
    const geo = coins ? new THREE.CylinderGeometry(size, size, size * 0.3, 10) : new THREE.IcosahedronGeometry(size, 0);
    const m = new THREE.InstancedMesh(geo, P.mat(color, coins ? { metalness: 0.7, roughness: 0.3, emissive: '#5a3a00' } : {}), n);
    m.userData.v = [];
    for (let i = 0; i < n; i++) {
      const a = this.rng() * 6.28, up = coins ? 5 + this.rng() * 4 : 1 + this.rng() * 2, out = coins ? 1 + this.rng() * 2 : 1.5 + this.rng() * 2.5;
      m.userData.v.push([Math.cos(a) * out, up, Math.sin(a) * out, this.rng() * 6]);
    }
    m.visible = false; m.castShadow = true;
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

  animate(t) {
    const storm = this.storminess(t);
    // sky + light blend towards storm
    const st = SKIES.storm;
    this.skyUniforms.top.value.set(this.sky.top).lerp(new THREE.Color(st.top), storm);
    this.skyUniforms.horizon.value.set(this.sky.horizon).lerp(new THREE.Color(st.horizon), storm);
    this.scene.fog.color.set(this.sky.fog).lerp(new THREE.Color(st.fog), storm);
    let flash = 0;
    if (storm > 0.5) { const k = Math.floor(t * 3); const r = rngFrom(k * 7919)(); if (r > 0.82) flash = Math.max(0, 1 - ((t * 3) % 1) * 4) * 2.5; }
    this.sun.intensity = THREE.MathUtils.lerp(this.sky.sun, st.sun, storm);
    this.hemi.intensity = THREE.MathUtils.lerp(this.sky.hemi, st.hemi, storm) + flash;

    this.clouds.children.forEach((c, i) => { c.position.x += 0; c.rotation.y = t * 0.01 * c.userData.drift; c.position.y += Math.sin(t * 0.3 + i) * 0.003; });
    this.clouds.rotation.y = t * 0.004;

    for (const o of this.animated) {
      if (o.name === 'spin') o.rotation.z = t * 1.6;
      else if (o.name === 'spinY') o.rotation.y = t * 1.6;
      else if (o.name === 'swing') o.rotation.z = Math.sin(t * 2.2 + o.id) * 0.12;
      else if (o.name === 'bob') o.position.y = o.userData.y + Math.sin(t * 2.5 + o.id) * 0.12;
      else if (o.name === 'flag') o.rotation.y = Math.sin(t * 4 + o.id) * 0.25;
      else if (o.name === 'sway') { o.rotation.z = Math.sin(t * 1.3 + o.id) * (0.05 + storm * 0.18); o.rotation.x = Math.cos(t * 1.1 + o.id) * (0.03 + storm * 0.12); }
      else if (o.name === 'flicker') o.scale.set(1 + Math.sin(t * 17) * 0.1, 1 + Math.sin(t * 13 + 1) * 0.2, 1 + Math.cos(t * 11) * 0.1);
    }

    // crowd: idle bounce, cheer jumps
    let cheer = 0;
    for (const e of this.events) if (e.type === 'cheer' || e.type === 'build' || e.type === 'coins' || e.type === 'fireworks') {
      const d = t - e.t; if (d > 0 && d < 2.2) cheer = Math.max(cheer, 1 - d / 2.2);
    }
    if (this.bodies) {
      const m = new THREE.Matrix4(), q = new THREE.Quaternion(), one = new THREE.Vector3(1, 1, 1), p = new THREE.Vector3();
      this.people.forEach((pp, i) => {
        const hop = Math.max(0, Math.sin(t * pp.speed * 2 + pp.phase)) * (0.04 + cheer * 0.5 * (pp.jump > 0.3 ? 1 : 0.3));
        const sway = Math.sin(t * pp.speed + pp.phase) * 0.06;
        const facing = Math.atan2(-pp.x, -pp.z) + sway;
        q.setFromEuler(new THREE.Euler(0, facing, sway * 0.5));
        p.set(pp.x, 0.27 + hop, pp.z); m.compose(p, q, one); this.bodies.setMatrixAt(i, m);
        p.set(pp.x, 0.62 + hop, pp.z); m.compose(p, q, one); this.heads.setMatrixAt(i, m);
      });
      this.bodies.instanceMatrix.needsUpdate = this.heads.instanceMatrix.needsUpdate = true;
    }

    // Pip hops around near the plaza
    const hop = Math.abs(Math.sin(t * 3.2)) * 0.35;
    this.pip.position.set(1.2 + Math.sin(t * 0.4) * 0.8, hop, 2.6 + Math.cos(t * 0.4) * 0.5);
    this.pip.rotation.y = Math.sin(t * 0.4 + 1.2) * 0.8;
    this.pip.children.forEach((c) => { if (c.name === 'wing') c.rotation.z = Math.sin(t * 14) * 0.4 * (cheer + 0.2) * Math.sign(c.position.x); });

    // events
    for (const e of this.events) {
      const d = t - e.t;
      if (e.type === 'build') {
        e.obj.visible = d >= 0;
        if (d >= 0) e.obj.scale.setScalar(e.baseScale * Math.max(0.01, elastic(clamp(d / 1.1, 0, 1))));
        this.updateBurst(e.dust, d, 1.4, 1.5);
      } else if (e.type === 'remove' && e.obj) {
        if (d >= 0) { const k = clamp(1 - d / 0.6, 0, 1); e.obj.scale.setScalar(Math.max(0.001, k)); e.obj.visible = k > 0.01; }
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
        const on = this.storminess(t) > 0.05; e.rain.visible = on;
        if (on) {
          const pos = e.rain.geometry.attributes.position, base = e.rainBase;
          const cx = this.camera.position.x, cz = this.camera.position.z;
          for (let i = 0; i < pos.count; i++) {
            pos.setXYZ(i, base[i * 3] + cx * 0.6, ((base[i * 3 + 1] - t * 22) % 30 + 30) % 30 - 6, base[i * 3 + 2] + cz * 0.6);
          }
          pos.needsUpdate = true;
        }
      } else if (e.type === 'crow_flyby') {
        this.crows.forEach((cr, k) => {
          const dd = d - k * 0.25; cr.visible = dd >= 0 && dd < 5;
          if (!cr.visible) return;
          const u = dd / 5;
          const from = this.rival.position, to = new THREE.Vector3(30, 8, 30);
          cr.position.lerpVectors(from, to, u).add(new THREE.Vector3(Math.sin(k * 2) * 3, Math.sin(dd * 2 + k) * 1.5 + 4, Math.cos(k * 2) * 3));
          cr.lookAt(to);
          cr.children.forEach((c) => { if (c.name === 'wingL') c.rotation.z = Math.sin(dd * 16) * 0.7; if (c.name === 'wingR') c.rotation.z = -Math.sin(dd * 16) * 0.7; });
          cr.scale.setScalar(2.2);
        });
      }
    }
  }

  // ---------------- cameras ----------------
  targetPos(name) {
    if (!name || name === 'island') return new THREE.Vector3(0, 1, 0);
    if (name === 'pip') return this.pip.position.clone().add(new THREE.Vector3(0, 0.8, 0));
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

  placeCamera(t) {
    const s = this.shotAt(t);
    const u = clamp((t - s.start) / Math.max(0.01, s.end - s.start), 0, 1);
    const e = ease(u), R = this.R;
    const target = this.targetPos(s.target);
    const seed = (s.start * 13.37) % 6.28;
    const cam = this.camera;
    let look = target.clone();
    switch (s.camera) {
      case 'flyin': {
        const a = seed + e * 0.5, d = THREE.MathUtils.lerp(R * 6, R * 2.2, easeOut(u)), h = THREE.MathUtils.lerp(R * 2.4, R * 0.9, easeOut(u));
        cam.position.set(Math.cos(a) * d, h, Math.sin(a) * d); look = new THREE.Vector3(0, -1, 0); cam.fov = 42; break;
      }
      case 'topdown': {
        const a = seed + e * 0.6; cam.position.set(Math.cos(a) * 1.5, R * 2.8, Math.sin(a) * 1.5); look = new THREE.Vector3(0, 0, 0); cam.fov = 50; break;
      }
      case 'closeup': case 'push': {
        const size = this.targetSize(s.target);
        const a = this.outward(target, seed) + (s.camera === 'closeup' ? (e - 0.5) * 0.8 : 0.25);
        const base = size * 1.9 + 2;
        const d = s.camera === 'push' ? THREE.MathUtils.lerp(base * 1.6, base, easeOut(u)) : base;
        cam.position.set(target.x + Math.cos(a) * d, target.y + size * 0.35 + 1.2, target.z + Math.sin(a) * d); cam.fov = 40; break;
      }
      case 'pip': {
        target.copy(this.targetPos('pip'));
        const a = this.pip.rotation.y + 0.2;
        const d = THREE.MathUtils.lerp(4.6, 3.6, e);
        cam.position.set(target.x + Math.sin(a) * d, target.y + 1.3, target.z + Math.cos(a) * d); look = target.clone().add(new THREE.Vector3(0, 0.5, 0)); cam.fov = 40; break;
      }
      case 'crowd': {
        // low shot past a few villagers toward the village square
        const a = seed + e * 0.3;
        const d = this.peopleCount > 30 ? R * 0.75 : 5.5;
        cam.position.set(Math.cos(a) * d, 1.5, Math.sin(a) * d); look = new THREE.Vector3(0, 0.7, 0); cam.fov = 46; break;
      }
      case 'under': {
        const a = seed + e * 0.5; cam.position.set(Math.cos(a) * R * 3.2, -R * 1.1, Math.sin(a) * R * 3.2); look = new THREE.Vector3(0, -R * 0.2, 0); cam.fov = 48; break;
      }
      case 'rival': {
        const dir = this.rival.position.clone().setY(0).normalize();
        cam.position.copy(dir.clone().multiplyScalar(R * 1.08)).add(new THREE.Vector3(0, 2.6 + e * 0.6, 0));
        look = this.rival.position.clone(); cam.fov = THREE.MathUtils.lerp(30, 22, e); break;
      }
      case 'pan': {
        const a = seed, side = new THREE.Vector3(-Math.sin(a), 0, Math.cos(a));
        cam.position.set(target.x + Math.cos(a) * 7, target.y + 2.5, target.z + Math.sin(a) * 7).addScaledVector(side, (e - 0.5) * 6); cam.fov = 40; break;
      }
      case 'sky': {
        cam.position.set(Math.cos(seed) * R * 1.3, 2, Math.sin(seed) * R * 1.3); look = new THREE.Vector3(0, THREE.MathUtils.lerp(4, 14, e), 0); cam.fov = 55; break;
      }
      default: { // establish: wide slow orbit
        const a = seed + e * 0.45, d = R * 2.6;
        cam.position.set(Math.cos(a) * d, R * 1.25, Math.sin(a) * d); look = new THREE.Vector3(0, -R * 0.15, 0); cam.fov = 44;
      }
    }
    // a touch of handheld drift
    cam.position.x += Math.sin(t * 1.7) * 0.05; cam.position.y += Math.sin(t * 2.3) * 0.04;
    cam.updateProjectionMatrix();
    cam.lookAt(look);
    this.clearView(cam.position, look);
  }

  // hide trees that would block the shot (between the camera and what it looks at, or right at the lens)
  clearView(from, to) {
    const seg = to.clone().sub(from), len2 = seg.lengthSq();
    const p = new THREE.Vector3();
    for (const g of this.decor) {
      let block = false;
      for (const y of [0.4, 1.6, 2.8]) {  // trunk, middle and canopy of the tree
        p.set(g.position.x, y, g.position.z);
        const u = clamp(p.clone().sub(from).dot(seg) / len2, 0, 1);
        const dist = p.distanceTo(from.clone().addScaledVector(seg, u));
        if ((u > 0 && u < 0.95 && dist < 1.9) || p.distanceTo(from) < 3.2) block = true;
      }
      g.visible = !block;
    }
  }

  renderAt(t) {
    this.animate(t);
    this.placeCamera(t);
    this.renderer.render(this.scene, this.camera);
    return this.renderer.domElement.toDataURL('image/jpeg', 0.9);
  }
}
