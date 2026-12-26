// The shared "look": soft clay materials with a rim light, ground contact shading, water, clouds, sky and glow sprites.
import * as THREE from 'three';

// Soft shadows cost most of the frame in software rendering: swap three's 1-sample "basic" lookup
// for a 4-sample smooth one (its own soft mode takes 16).
THREE.ShaderChunk.shadowmap_pars_fragment = THREE.ShaderChunk.shadowmap_pars_fragment.replace(
  /shadow = texture2DCompare\( shadowMap, shadowCoord\.xy, shadowCoord\.z \);/, `
    vec2 sp = shadowCoord.xy * shadowMapSize - 0.5, sf = fract( sp ), st = ( floor( sp ) + 0.5 ) / shadowMapSize, sx = vec2( 1.0 / shadowMapSize.x, 0.0 );
    sf = smoothstep( 0.0, 1.0, sf );
    shadow = mix( mix( texture2DCompare( shadowMap, st, shadowCoord.z ), texture2DCompare( shadowMap, st + sx.xy, shadowCoord.z ), sf.x ),
      mix( texture2DCompare( shadowMap, st + sx.yx, shadowCoord.z ), texture2DCompare( shadowMap, st + sx.xx, shadowCoord.z ), sf.x ), sf.y );`);

export const U = {               // uniforms every material shares; World.animate() updates them
  time: { value: 0 },
  wind: { value: 1 },
  rim: { value: new THREE.Color('#9fd4ff') },
};

// Lambert is about twice as fast as Standard in software rendering; the rim light and
// contact shading below give back the depth it lacks.
// `crowd` poses villagers on the GPU: vertices tagged with `limb` are arms (-1, 1), the open mouth (2), the smile (3, a frown when the arms value is below 0) or a hairstyle
// (10 and up), and each villager's `pose` holds arms raised (0 to 1), arm swing and which hairstyle they wear.
export function soften(m, { ground = true, wind = false, crowd = false, rim = true } = {}) {
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uRim = U.rim; sh.uniforms.uTime = U.time; sh.uniforms.uWind = U.wind;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying float vWY; uniform float uTime; uniform float uWind;' + (crowd ? '\nattribute float limb; attribute vec3 pose;' : ''))
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        ${wind ? `#ifdef USE_INSTANCING
          vec2 at = instanceMatrix[3].xz; float k = position.y * position.y;
          transformed.x += sin(uTime * 2.1 + at.x * 0.8 + at.y * 0.5) * 0.5 * k * uWind;
          transformed.z += cos(uTime * 1.7 + at.x * 0.6) * 0.3 * k * uWind;
        #endif` : ''}
        ${crowd ? `if (limb > 9.0) { if (abs(limb - 10.0 - pose.z) > 0.5) transformed = vec3(0.0, 0.5, 0.0); }
        else if (limb > 2.5) { if (pose.x > 0.35) transformed = vec3(0.0, 0.5, 0.0); else if (pose.x < -0.05) transformed.y = 0.872 - transformed.y; }
        else if (limb > 1.5) transformed.y = 0.437 + (transformed.y - 0.437) * 1.25 * smoothstep(0.25, 0.55, pose.x);
        else if (abs(limb) > 0.5) {
          vec3 sh = vec3(limb * 0.1, 0.335, 0.0), v = (transformed - sh) * (1.0 + 0.35 * max(pose.x, 0.0));
          float a = limb * max(pose.x, 0.0) * 1.85, b = limb * pose.y;
          v.xy = mat2(cos(a), sin(a), -sin(a), cos(a)) * v.xy; v.yz = mat2(cos(b), sin(b), -sin(b), cos(b)) * v.yz;
          transformed = sh + v;
        }` : ''}`)
      .replace('#include <project_vertex>', `#include <project_vertex>
        vec4 wPos = vec4(transformed, 1.0);
        #ifdef USE_INSTANCING
          wPos = instanceMatrix * wPos;
        #endif
        vWY = (modelMatrix * wPos).y;`);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float vWY; uniform vec3 uRim;')
      .replace('#include <normal_fragment_begin>', `#include <normal_fragment_begin>
        ${wind ? 'normal = normalize(vNormal);' : ''}`)
      .replace('#include <opaque_fragment>', `
        float rimK = pow(1.0 - saturate(dot(normal, normalize(vViewPosition))), 3.0);
        ${wind || !rim ? '' : 'outgoingLight += uRim * rimK * (diffuseColor.rgb + 0.12) * 0.75;'}
        ${ground ? 'outgoingLight *= mix(0.66, 1.0, smoothstep(-0.05, 0.55, vWY));' : ''}
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `soft${ground ? 1 : 0}${wind ? 1 : 0}${crowd ? 1 : 0}`;
  return m;
}

// Plush fur: thin shells around a shape, each showing only the strands that reach that high.
// `trim` lists spots [x, y, z, radius, height stretch] where it is cut short, so it never grows over a face or a scarf.
export function fur(geometry, color, { length = 0.05, layers = 10, density = 66, trim = [] } = {}) {
  const m = soften(new THREE.MeshLambertMaterial({ color }), { ground: false, rim: false }), base = m.onBeforeCompile;
  m.onBeforeCompile = (sh, r) => {
    base(sh, r);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vRoot; varying float vUp;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vUp = (float(gl_InstanceID) + 1.0) / ${layers}.0; vRoot = position; float grow = 1.0;
        ${trim.map(([x, y, z, r, k = 1]) => `grow *= smoothstep(${(r * 0.9).toFixed(4)}, ${(r * 1.35).toFixed(4)}, length((position - vec3(${x.toFixed(4)}, ${y.toFixed(4)}, ${z.toFixed(4)})) * vec3(1.0, ${k.toFixed(4)}, 1.0)));`).join('\n')}
        transformed += normalize(normal) * vUp * (grow * ${length.toFixed(4)} + 0.0005); transformed.y -= grow * vUp * vUp * ${(length * 0.45).toFixed(4)};`);
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
        varying vec3 vRoot; varying float vUp;
        float strand(vec3 p){ return fract(sin(dot(p, vec3(12.99, 78.23, 37.72))) * 43758.55); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec3 cell = mat3(0.36, 0.48, -0.8, -0.8, 0.6, 0.0, 0.48, 0.64, 0.6) * vRoot * ${density.toFixed(1)}; float tall = strand(floor(cell));
        if (length(fract(cell) - 0.5) > 0.78 * (1.0 - vUp * (0.55 + 0.6 * tall))) discard;
        diffuseColor.rgb *= mix(vec3(0.98, 0.84, 0.62), vec3(1.1, 1.13, 1.05), vUp) * (0.92 + 0.16 * tall);`);
  };
  m.customProgramCacheKey = () => `fur${length}${layers}${density}${trim}`;
  const shells = new THREE.InstancedMesh(geometry, m, layers), one = new THREE.Matrix4();
  for (let i = 0; i < layers; i++) shells.setMatrixAt(i, one);
  shells.receiveShadow = true; shells.castShadow = false; shells.frustumCulled = false;
  return shells;
}

// layered rock: strata and stains worked out from the position, so big cliffs don't look like flat paper
export function rocky(m) {
  const base = m.onBeforeCompile;
  m.onBeforeCompile = (sh, r) => {
    base(sh, r);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vRock;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvRock = position;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
        varying vec3 vRock;
        float h3(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.55); }
        float n3(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
          return mix(mix(mix(h3(i), h3(i + vec3(1, 0, 0)), f.x), mix(h3(i + vec3(0, 1, 0)), h3(i + vec3(1, 1, 0)), f.x), f.y),
            mix(mix(h3(i + vec3(0, 0, 1)), h3(i + vec3(1, 0, 1)), f.x), mix(h3(i + vec3(0, 1, 1)), h3(i + 1.0), f.x), f.y), f.z); }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        float big = n3(vRock * 0.45), fine = n3(vRock * vec3(1.6, 5.0, 1.6)), layer = smoothstep(0.35, 0.65, n3(vec3(vRock.x * 0.12, vRock.y * 1.5 + big * 1.6, vRock.z * 0.12)));
        diffuseColor.rgb *= 0.72 + 0.26 * big + 0.24 * fine + 0.22 * layer;`);
  };
  const key = m.customProgramCacheKey(); m.customProgramCacheKey = () => `rock${key}`;
  return m;
}

// a puff of dust: a ball that is thick in the middle and fades out to nothing at its edge
export function smokeMaterial(color) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, toneMapped: false, uniforms: { color: { value: new THREE.Color(color) }, dark: { value: new THREE.Color(color).multiplyScalar(0.72) }, fade: { value: 1 } },
    vertexShader: `varying vec3 vN, vV; varying float vUp;
      void main(){ mat4 mv = modelViewMatrix * instanceMatrix; vec4 p = mv * vec4(position, 1.0); vN = mat3(mv) * normal; vV = -p.xyz; vUp = normal.y; gl_Position = projectionMatrix * p; }`,
    fragmentShader: `uniform vec3 color, dark; uniform float fade; varying vec3 vN, vV; varying float vUp;
      void main(){ float k = max(0.0, dot(normalize(vN), normalize(vV))); gl_FragColor = vec4(mix(dark, color, 0.5 + 0.5 * vUp), k * k * k * 0.8 * fade);
        #include <colorspace_fragment>
      }`,
  });
}

export const SKIES = {
  day: { top: '#1670e0', mid: '#55b4ff', horizon: '#8fd0ff', sun: 3.9, sunColor: '#ffeccb', hemi: 1.75, sky: '#cfe8ff', bounce: '#a7c27a',
    shade: '#3c4a78', rim: '#bfe4ff', cloud: '#f2f8ff', cloudDark: '#6ea6ee', glow: '#fff3cf', stars: 0, sunDir: [0.55, 0.72, 0.42] },
  sunset: { top: '#4b3fa8', mid: '#ff8d8f', horizon: '#ffd98c', sun: 3.7, sunColor: '#ffcf9c', hemi: 1.55, sky: '#ffdce6', bounce: '#b48a72',
    shade: '#6a3558', rim: '#ffb59a', cloud: '#ffe3c9', cloudDark: '#c07fb0', glow: '#ffe09a', stars: 0.25, sunDir: [0.72, 0.42, 0.45] },
  night: { top: '#0e1650', mid: '#3346a6', horizon: '#8d86e0', sun: 2.5, sunColor: '#cfd6ff', hemi: 1.5, sky: '#a3a4f7', bounce: '#5f5f8c', lamp: 14,
    shade: '#1c1f52', rim: '#9db8ff', cloud: '#a9b4f2', cloudDark: '#3b438f', glow: '#e6ecff', stars: 1, sunDir: [-0.45, 0.72, 0.5] },
  // dark and purple with a burning horizon, and one warm light that still picks out the island
  storm: { top: '#151a4a', mid: '#4a3f94', horizon: '#c877ac', sun: 3.3, sunColor: '#ffd9b0', hemi: 1.2, sky: '#a9a6ff', bounce: '#6d5f8c',
    shade: '#2a1f52', rim: '#c7a8ff', lamp: 8, cloud: '#8f86c9', cloudDark: '#2c2a66', glow: '#ff9d7a', stars: 0, sunDir: [0.62, 0.55, 0.42] },
};

// what metal reflects: a small sky with a bright horizon, dark ground and two studio lights, so foil and gold read as metal
export function reflectionScene(sky) {
  const s = new THREE.Scene();
  s.add(new THREE.Mesh(new THREE.SphereGeometry(20, 32, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, uniforms: { top: { value: new THREE.Color(sky.top) }, mid: { value: new THREE.Color(sky.mid) }, low: { value: new THREE.Color(sky.bounce) } },
    vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform vec3 top, mid, low; varying vec3 vP;
      void main(){ float h = normalize(vP).y;
        vec3 c = h > 0.0 ? mix(vec3(1.5), mix(mid * 1.3, top * 0.9, smoothstep(0.25, 0.8, h)), smoothstep(0.02, 0.3, h)) : mix(vec3(0.75), mix(low, vec3(0.6), 0.6) * 0.55, smoothstep(0.0, -0.55, h));
        gl_FragColor = vec4(c, 1.0); }`,
  })));
  for (const [x, y, z, w, h] of [[9, 9, 7, 5, 9], [-10, 7, 5, 2.5, 8], [2, 8, -11, 6, 4]]) {
    const l = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(sky.sunColor).multiplyScalar(sky.stars === 1 ? 3 : 7), side: THREE.DoubleSide }));
    l.position.set(x, y, z); l.lookAt(0, 0, 0); s.add(l);
  }
  return s;
}

export function skyMaterial() {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, toneMapped: false,
    uniforms: { top: { value: new THREE.Color() }, mid: { value: new THREE.Color() }, horizon: { value: new THREE.Color() },
      glow: { value: new THREE.Color() }, sunDir: { value: new THREE.Vector3(0, 1, 0) }, stars: { value: 0 }, flash: { value: 0 } },
    vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader: `uniform vec3 top, mid, horizon, glow, sunDir; uniform float stars, flash; varying vec3 vP;
      float hash(vec3 p){ return fract(sin(dot(p, vec3(12.99,78.23,37.72)))*43758.5453); }
      void main(){
        vec3 d = normalize(vP);
        float h = d.y;
        vec3 c = mix(horizon, mid, smoothstep(-0.12, 0.26, h));
        c = mix(c, top, smoothstep(0.2, 0.85, h));
        float s = max(dot(d, sunDir), 0.0);
        c += glow * (pow(s, 6.0) * 0.16 + pow(s, 60.0) * 0.35);
        c = mix(c, vec3(1.0, 0.99, 0.94), smoothstep(0.9975, 0.9985, s));
        if (stars > 0.0 && h > 0.0) {
          vec3 g = d * 90.0; vec3 id = floor(g); float r = hash(id);
          float st = step(0.985, r) * smoothstep(0.32, 0.05, length(fract(g) - 0.5));
          c += st * stars * smoothstep(0.05, 0.4, h);
        }
        c = mix(c, vec3(0.93, 0.94, 1.0), flash * 0.55);
        gl_FragColor = vec4(c, 1.0);
        #include <colorspace_fragment>
      }`,
  });
}

// Clouds are shaded from their normal only: soft white tops, tinted undersides, fading into the horizon.
export function cloudMaterial() {
  return new THREE.ShaderMaterial({
    toneMapped: false,
    uniforms: { light: { value: new THREE.Color() }, dark: { value: new THREE.Color() }, far: { value: new THREE.Color() },
      sunDir: { value: new THREE.Vector3(0, 1, 0) }, flash: { value: 0 } },
    // worked out per corner, not per pixel: the shading is soft anyway and clouds fill much of the frame
    vertexShader: `uniform vec3 light, dark, far, sunDir; uniform float flash; varying vec3 vC;
      void main(){ mat4 mm = modelMatrix * instanceMatrix; vec3 n = normalize(mat3(mm) * (normal / vec3(1.0, 0.6, 1.0)));
        vec4 mv = viewMatrix * mm * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
        float k = smoothstep(-0.45, 1.12, n.y * 0.75 + dot(n, sunDir) * 0.45);
        vC = mix(mix(mix(dark, light, k), far, smoothstep(45.0, 190.0, -mv.z) * 0.85), vec3(1.0), flash * 0.35); }`,
    fragmentShader: `varying vec3 vC;
      void main(){ gl_FragColor = vec4(vC, 1.0);
        #include <colorspace_fragment>
      }`,
  });
}

// uv.y runs along the flow; `foam` adds white at both ends (waterfall lip and bottom)
export function waterMaterial({ speed = 0.5, stripes = 6, foam = 0, fade = 0 } = {}) {
  return new THREE.ShaderMaterial({
    transparent: true, side: THREE.DoubleSide, toneMapped: false, depthWrite: fade === 0,
    uniforms: { time: U.time, tint: WATER_TINT, speed: { value: speed }, stripes: { value: stripes }, foam: { value: foam }, fade: { value: fade } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader: `uniform float time, speed, stripes, foam, fade; uniform vec3 tint; varying vec2 vUv;
      float n1(float x){ return fract(sin(x*127.1)*43758.5); }
      float vn(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f);
        float a=n1(i.x+i.y*57.0), b=n1(i.x+1.0+i.y*57.0), c=n1(i.x+(i.y+1.0)*57.0), d=n1(i.x+1.0+(i.y+1.0)*57.0);
        return mix(mix(a,b,f.x),mix(c,d,f.x),f.y); }
      void main(){
        float w = vn(vec2(vUv.x*stripes, vUv.y*stripes*0.6 - time*speed*4.0));
        float w2 = vn(vec2(vUv.x*stripes*2.3+5.0, vUv.y*stripes*1.1 - time*speed*6.0));
        vec3 c = mix(vec3(0.10,0.55,0.86), vec3(0.32,0.80,0.96), w);
        float white = smoothstep(0.62, 0.78, w*0.6 + w2*0.5);
        white = max(white, foam * smoothstep(0.35, 0.95, abs(vUv.x-0.5)*2.0) * 0.6);
        c = mix(c, vec3(0.95,1.0,1.0), white * 0.85) * tint;
        gl_FragColor = vec4(c, mix(1.0, 1.0 - smoothstep(0.55, 1.0, vUv.y), fade));
        #include <colorspace_fragment>
      }`,
  });
}
export const WATER_TINT = { value: new THREE.Color('#ffffff') };

let glowTex = null;
export function glowSprite(color, size, opacity = 0.7) {
  if (!glowTex) {
    const c = document.createElement('canvas'); c.width = c.height = 64;
    const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.35, 'rgba(255,255,255,0.35)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = g; x.fillRect(0, 0, 64, 64); glowTex = new THREE.CanvasTexture(c);
  }
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false }));
  s.scale.setScalar(size);
  return s;
}
