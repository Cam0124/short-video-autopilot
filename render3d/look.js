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
const NOISE = `
        float h3(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.55); }
        float n3(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
          return mix(mix(mix(h3(i), h3(i + vec3(1, 0, 0)), f.x), mix(h3(i + vec3(0, 1, 0)), h3(i + vec3(1, 1, 0)), f.x), f.y),
            mix(mix(h3(i + vec3(0, 0, 1)), h3(i + vec3(1, 0, 1)), f.x), mix(h3(i + vec3(0, 1, 1)), h3(i + 1.0), f.x), f.y), f.z); }`;

// `crowd` poses villagers on the GPU: vertices tagged with `limb` are arms (-1, 1), the open mouth (2), the smile (3, a frown when the arms value is a little below 0), the eyes (4, they blink, and close when it is near -1) or a hairstyle
// (10 and up) or clothes (30: everything but the dress, 31 to 33: that outfit), and each villager's `pose` holds arms raised (0 to 1), arm swing and
// the hairstyle plus ten times the outfit.
export function soften(m, { ground = true, wind = false, crowd = false, rim = true, sheen = 1 } = {}) {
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
        ${crowd ? `float style = mod(pose.z, 10.0), outfit = floor(pose.z * 0.1);
        if (limb > 29.0) { if (limb < 30.5 ? abs(outfit - 1.0) < 0.5 : abs(outfit - limb + 30.0) > 0.5) transformed = vec3(0.0, 0.3, 0.0); }
        else if (limb > 9.0) { if (abs(limb - 10.0 - style) > 0.5) transformed = vec3(0.0, 0.5, 0.0); }
        else if (limb > 3.5) { float lid = fract(uTime * 0.37 + float(gl_InstanceID) * 0.618), open = 1.0 - 0.9 * smoothstep(0.0, 0.015, lid) * (1.0 - smoothstep(0.035, 0.055, lid)); transformed.y = 0.518 + (transformed.y - 0.518) * min(open, 1.0 - 0.88 * smoothstep(0.45, 0.85, -pose.x)); }
        else if (limb > 2.5) { if (pose.x > 0.35) transformed = vec3(0.0, 0.5, 0.0); else if (pose.x < -0.05 && pose.x > -0.4) transformed.y = 0.872 - transformed.y; }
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
        ${wind || !sheen ? '' : `
        #if NUM_DIR_LIGHTS > 0
        { // a soft highlight where the sun hits, like vinyl toys; none in the shade
          vec3 sunC = directionalLights[0].color, one = vec3(1.0);
          float lit = dot(reflectedLight.directDiffuse, one) / max(1e-4, dot(diffuseColor.rgb, one) * dot(sunC, one) * 0.1061);
          float hd = saturate(dot(normal, normalize(directionalLights[0].direction + normalize(vViewPosition))));
          outgoingLight += sunC * (pow(hd, 60.0) * 0.085 + pow(hd, 12.0) * 0.018) * smoothstep(0.02, 0.4, lit) * ${sheen.toFixed(2)};
        }
        #endif`}
        float rimK = pow(1.0 - saturate(dot(normal, normalize(vViewPosition))), 3.0);
        ${wind || !rim ? '' : 'outgoingLight += uRim * rimK * (diffuseColor.rgb + 0.12) * 0.75;'}
        ${ground ? 'outgoingLight *= mix(0.66, 1.0, smoothstep(-0.05, 0.55, vWY));' : ''}
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `soft${ground ? 1 : 0}${wind ? 1 : 0}${crowd ? 1 : 0}${rim ? 1 : 0}${sheen}`;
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

// What things are made of, painted from the position on the part (`p`, in metres) so nothing needs a texture file.
// Each returns the colour multiplier in `tone` and a height in `bump`; `q` is the position on the face you look at.
const SURFACES = {
  paint: 'tone = vec3(0.93 + 0.13 * n3(p * 2.3)); bump = n3(p * 9.0) * 0.004;',
  wood: `float along = q.y, across = q.x, plank = floor(across / 0.24), seam = abs(fract(across / 0.24) - 0.5) * 2.0;
    float ring = n3(vec3(across * 9.0 + plank * 7.0, along * 0.9, plank)), fibre = n3(vec3(across * 46.0, along * 2.2, plank * 3.0));
    float line = 0.5 + 0.5 * sin(across * 60.0 + ring * 13.0), gap = smoothstep(1.0, 0.9, seam);
    tone = vec3(0.86, 0.83, 0.8) * (0.84 + 0.2 * h3(vec3(plank, 3.0, 1.0)) + 0.16 * line + 0.18 * fibre) * mix(0.42, 1.0, gap); bump = (line * 0.006 + fibre * 0.004) * gap + gap * 0.018;`,
  brick: `float row = floor(q.y / 0.17), sx = q.x / 0.36 + mod(row, 2.0) * 0.5; vec2 c = vec2(fract(sx), fract(q.y / 0.17)), id = vec2(floor(sx), row);
    float e = min(min(c.x, 1.0 - c.x) * 0.36, min(c.y, 1.0 - c.y) * 0.17), in_ = smoothstep(0.006, 0.02, e);
    tone = mix(vec3(1.32, 1.3, 1.26), vec3(0.78 + 0.34 * h3(vec3(id, 1.0))) * (0.9 + 0.2 * n3(p * 14.0)), in_); bump = in_ * 0.02 + n3(p * 24.0) * 0.004;`,
  stone: `vec2 g = q / vec2(0.46, 0.32); g.x += 0.5 * mod(floor(g.y), 2.0); vec2 id = floor(g), f = fract(g); float a = 9.0, b = 9.0; vec2 who = id;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 o = vec2(float(x), float(y)), h = vec2(h3(vec3(id + o, 1.0)), h3(vec3(id + o, 2.0))) * 0.5 + 0.25; float r = length(o + h - f); if (r < a) { b = a; a = r; who = id + o; } else if (r < b) b = r; }
    float in_ = smoothstep(0.03, 0.16, b - a); tone = vec3(0.8 + 0.34 * h3(vec3(who, 5.0))) * (0.88 + 0.24 * n3(p * 11.0)) * mix(0.58, 1.0, in_); bump = in_ * 0.026 + n3(p * 18.0) * 0.006;`,
  tiles: `float row = floor(q.y / 0.19), cx = fract(q.x / 0.26 + mod(row, 2.0) * 0.5) - 0.5, cy = fract(q.y / 0.19);   // round roof tiles, each row over the one below
    float lip = cy - 1.6 * cx * cx; vec2 id = vec2(floor(q.x / 0.26 + mod(row, 2.0) * 0.5), row); if (lip < 0.0) { row -= 1.0; id = vec2(floor(q.x / 0.26 + mod(row, 2.0) * 0.5), row); lip += 1.0; }
    tone = vec3(0.84 + 0.26 * h3(vec3(id, 4.0))) * mix(1.08, 0.62, smoothstep(0.62, 1.0, lip)); bump = (1.0 - lip) * 0.035;`,
  cloth: `vec2 k = q * 34.0; float weave = 0.5 + 0.5 * sin(k.x * 3.1416) * sin(k.y * 3.1416), fold = n3(vec3(q * 2.4, 1.0)); tone = vec3(0.86 + 0.16 * weave + 0.12 * fold); bump = weave * 0.005 + fold * 0.03;`,
};
// a second colour laid over the first, for candy stripes, polka dots, checks and swirls
const PATTERNS = {
  stripes: 'smoothstep(-0.5, 0.5, sin(p.y * 15.7) / max(0.02, fwidth(p.y) * 15.7))',
  swirl: 'smoothstep(-0.5, 0.5, sin(p.y * 9.0 + atan(p.z, p.x) * 3.0) / max(0.02, fwidth(p.y) * 9.0))',
  dots: 'smoothstep(0.02, -0.02, length(fract(vec2(q.x / 0.34 + 0.5 * mod(floor(q.y / 0.3), 2.0), q.y / 0.3)) - 0.5) - 0.27)',
  checks: 'step(0.5, fract((floor(q.x / 0.24) + floor(q.y / 0.24)) * 0.5))',
};
export function surfaced(m, surface = 'paint', { pattern, color2, axis = 'y' } = {}) {
  const base = m.onBeforeCompile, second = new THREE.Color(color2 || '#ffffff');
  // the grain runs along the longest side of the part
  const face = { y: 'an.x > an.y && an.x > an.z ? p.zy : an.y > an.z ? p.xz : p.xy', x: 'an.y > an.z && an.y > an.x ? p.zx : an.z > an.x ? p.yx : p.zy', z: 'an.x > an.y && an.x > an.z ? p.yz : an.y > an.z ? p.xz : p.xy' }[axis];
  m.onBeforeCompile = (sh, r) => {
    base(sh, r); if (pattern) sh.uniforms.second = { value: second };
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vPart, vPartN;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvPart = position; vPartN = normal;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
        varying vec3 vPart, vPartN; uniform vec3 second; ${NOISE}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        vec3 p = vPart, an = abs(vPartN), tone = vec3(1.0); vec2 q = ${face}; float bump = 0.0, near = smoothstep(0.045, 0.008, length(fwidth(p)));
        { ${SURFACES[surface]} }
        ${pattern ? `diffuseColor.rgb = mix(diffuseColor.rgb, second, ${PATTERNS[pattern]});` : ''}
        diffuseColor.rgb *= mix(vec3(0.97), tone, ${surface === 'paint' ? '1.0' : 'max(0.35, near)'}); bump *= near;`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        { vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition), r1 = cross(sy, normal), r2 = cross(normal, sx); float det = dot(sx, r1);
          normal = normalize(abs(det) * normal - sign(det) * (dFdx(bump) * r1 + dFdy(bump) * r2)); }`);
  };
  const key = m.customProgramCacheKey(); m.customProgramCacheKey = () => `${key}-${surface}-${pattern || ''}-${axis}`;
  return m;
}

// layered rock: strata and stains worked out from the position, so big cliffs don't look like flat paper
export function rocky(m) {
  const base = m.onBeforeCompile;
  m.onBeforeCompile = (sh, r) => {
    base(sh, r);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vRock;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvRock = position;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
        varying vec3 vRock; ${NOISE}`)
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

// The painted clouds are worked out once and kept as coverage and brightness, round the whole horizon: doing it for every
// pixel of every frame would cost a third of the render. Colours come later, so they still follow the light and the storm.
const SKY_LOW = 0.7;   // the picture reaches from this far below the horizon to straight up
const SKY_PAINT = `uniform vec3 sunDir; uniform int pass; varying vec2 vUv; ${NOISE}
  vec2 bank(float k, float az, float h){   // piled-up clouds standing on the horizon
    float f = 5.0 + k * 3.0; vec3 q = vec3(cos(az), sin(az), 0.0) * f * 0.55 + vec3(0.0, k * 9.0, k * 5.0);
    float hill = n3(q) * 0.7 + n3(q * 2.6) * 0.3, puff = abs(n3(vec3(q.xy * 5.0, h * 26.0)) - 0.5) * 2.0;
    float topY = (hill - 0.36) * (0.2 - k * 0.075) * 1.9 + puff * 0.022 - k * 0.03;
    return vec2(smoothstep(0.0, 0.006, topY - h) * smoothstep(-0.1 - k * 0.04, 0.02 - k * 0.03, h), clamp(0.85 - (topY - h) * (7.0 + k * 3.0) + puff * 0.35, 0.0, 1.0));
  }
  void main(){
    float az = (vUv.x - 0.5) * 6.2831853, h = vUv.y * (1.0 + ${SKY_LOW}) - ${SKY_LOW}, flat_ = sqrt(max(0.0, 1.0 - h * h)); vec2 out_ = vec2(cos(az), sin(az)) * flat_; vec4 o = vec4(0.0);
    if (pass == 0) {
      if (h < 0.03) {   // a sea of clouds below, running out to the horizon
        vec2 w = out_ / (0.05 - min(h, 0.0)) * 0.75;
        float a = n3(vec3(w, 1.0)) * 0.6 + n3(vec3(w * 2.3, 4.0)) * 0.28 + n3(vec3(w * 5.1, 7.0)) * 0.12, b = n3(vec3(w + sunDir.xz * 0.3, 1.0)) * 0.6 + n3(vec3(w * 2.3 + sunDir.xz * 0.3, 4.0)) * 0.28 + 0.06;
        o.xy = vec2(smoothstep(0.34, 0.6, a), clamp(0.55 + (a - b) * 2.6, 0.0, 1.0));
      }
      if (h > 0.02) {   // high wisps on a flat layer, stretched by the wind, lit on the side of the sun
        vec3 q = vec3(out_ / (h + 0.22) * vec2(1.5, 2.6), 0.0); q.xy += (n3(q * 0.9) - 0.5) * 1.3;
        float a = n3(q * 1.3) * 0.56 + n3(q * 3.1) * 0.28 + n3(q * vec3(9.0, 5.0, 1.0)) * 0.16, b = n3((q + vec3(sunDir.xz * 0.28, 0.0)) * 1.3) * 0.66 + 0.17;
        o.zw = vec2(smoothstep(0.47, 0.78, a) * smoothstep(0.02, 0.2, h), clamp(0.72 + (a - b) * 2.4, 0.0, 1.0));
      }
    } else if (h < 0.4) { if (pass == 1) o = vec4(bank(0.0, az, h), bank(1.0, az, h)); else o.xy = bank(2.0, az, h); }
    gl_FragColor = o;
  }`;
export function paintSky(renderer, material, sunDir) {
  const paint = new THREE.ShaderMaterial({ uniforms: { sunDir: { value: sunDir }, pass: { value: 0 } }, depthTest: false, depthWrite: false, toneMapped: false, blending: THREE.NoBlending,
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }', fragmentShader: SKY_PAINT });
  const scene = new THREE.Scene(), quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), paint); quad.frustumCulled = false; scene.add(quad);
  const before = renderer.getRenderTarget();
  ['veils', 'banks', 'nearBank'].forEach((name, i) => {
    const rt = new THREE.WebGLRenderTarget(6144, 2048, { depthBuffer: false, wrapS: THREE.RepeatWrapping });
    paint.uniforms.pass.value = i; renderer.setRenderTarget(rt); renderer.render(scene, new THREE.Camera()); material.uniforms[name].value = rt.texture;
  });
  renderer.setRenderTarget(before); paint.dispose(); quad.geometry.dispose();
}

export function skyMaterial() {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, toneMapped: false,
    uniforms: { top: { value: new THREE.Color() }, mid: { value: new THREE.Color() }, horizon: { value: new THREE.Color() },
      glow: { value: new THREE.Color() }, sunDir: { value: new THREE.Vector3(0, 1, 0) }, stars: { value: 0 }, flash: { value: 0 },
      light: { value: new THREE.Color() }, dark: { value: new THREE.Color() }, drift: { value: 0 }, veils: { value: null }, banks: { value: null }, nearBank: { value: null } },
    vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader: `uniform vec3 top, mid, horizon, glow, sunDir, light, dark; uniform float stars, flash, drift; uniform sampler2D veils, banks, nearBank; varying vec3 vP;
      float hash(vec3 p){ return fract(sin(dot(p, vec3(12.99,78.23,37.72)))*43758.5453); }
      void main(){
        vec3 d = normalize(vP);
        float h = d.y;
        vec3 c = mix(horizon, mid, smoothstep(-0.12, 0.26, h));
        c = mix(c, top, smoothstep(0.2, 0.85, h));
        float s = max(dot(d, sunDir), 0.0);
        c += glow * (pow(s, 6.0) * 0.16 + pow(s, 60.0) * 0.35);
        c = mix(c, vec3(1.0, 0.99, 0.94), smoothstep(0.9975, 0.9985, s));
        vec2 at = vec2(atan(d.z, d.x) / 6.2831853 + 0.5 + drift, (h + ${SKY_LOW}) / (1.0 + ${SKY_LOW}));
        vec4 v = texture2D(veils, at);
        if (h > 0.02) c = mix(c, mix(dark, light, v.w) + glow * pow(s, 8.0) * 0.2, v.z * 0.72);
        if (h < 0.03) { vec3 sea = mix(mix(horizon, mid, 0.55), mix(dark, light, v.y), v.x); c = mix(c, mix(sea, horizon, smoothstep(-0.42, -0.02, h) * 0.55), smoothstep(0.03, -0.03, h) * 0.9); }
        if (h < 0.4) {   // the far banks are paler
          vec4 b = texture2D(banks, at); vec2 n = texture2D(nearBank, at).xy; vec3 low = mix(dark, horizon, 0.35), sun = glow * pow(s, 5.0) * 0.12;
          c = mix(c, mix(mix(low, light, b.y) + sun, horizon, 0.62), b.x); c = mix(c, mix(mix(low, light, b.w) + sun, horizon, 0.42), b.z); c = mix(c, mix(mix(low, light, n.y) + sun, horizon, 0.22), n.x);
        }
        if (stars > 0.0 && h > 0.0) {
          vec3 g = d * 90.0; vec3 id = floor(g); float r = hash(id);
          float st = step(0.985, r) * smoothstep(0.32, 0.05, length(fract(g) - 0.5));
          c += st * stars * smoothstep(0.05, 0.4, h) * (1.0 - v.z);
        }
        c = mix(c, vec3(0.93, 0.94, 1.0), flash * 0.55);
        gl_FragColor = vec4(c, 1.0);
        #include <colorspace_fragment>
      }`,
  });
}

// Clouds: lumpy balls with soft white tops, tinted undersides, a bright edge towards the sun, fading into the horizon.
export function cloudMaterial() {
  return new THREE.ShaderMaterial({
    toneMapped: false,
    uniforms: { light: { value: new THREE.Color() }, dark: { value: new THREE.Color() }, far: { value: new THREE.Color() },
      sunDir: { value: new THREE.Vector3(0, 1, 0) }, flash: { value: 0 } },
    // the light is worked out per corner; only the wisps are per pixel, because clouds fill much of the frame
    vertexShader: `uniform vec3 light, dark, far, sunDir; uniform float flash; varying vec3 vC, vD, vQ; ${NOISE}
      float lump(vec3 p){ return abs(n3(p * 2.6) - 0.5) * 2.0; }   // rounded bumps with creases between them
      void main(){ mat4 mm = modelMatrix * instanceMatrix; vec3 seed = instanceMatrix[3].xyz * 0.37, e = normalize(cross(normal, vec3(0.31, 0.9, 0.2))), f = cross(normal, e);
        float a = lump(position + seed), g1 = lump(position + e * 0.12 + seed) - a, g2 = lump(position + f * 0.12 + seed) - a;
        vec3 bent = normalize(normal - (e * g1 + f * g2) * 0.85), n = normalize(mat3(mm) * (bent / vec3(1.0, 0.6, 1.0)));
        vec4 mv = viewMatrix * mm * vec4(position * (0.93 + a * 0.2), 1.0); gl_Position = projectionMatrix * mv;
        float k = smoothstep(-0.45, 1.12, n.y * 0.75 + dot(n, sunDir) * 0.45);
        vC = mix(mix(mix(dark, light, k), far, smoothstep(45.0, 190.0, -mv.z) * 0.85), vec3(1.0), flash * 0.35);
        vD = (dark - light) * 0.34 * (1.0 - smoothstep(30.0, 110.0, -mv.z)); vQ = (instanceMatrix * vec4(position, 1.0)).xyz; }`,
    fragmentShader: `varying vec3 vC, vD, vQ; ${NOISE}
      void main(){ float w = n3(vQ * 0.9) * 0.6 + n3(vQ * 2.3) * 0.4; gl_FragColor = vec4(vC + vD * (w * 1.6 - 0.62), 1.0);
        #include <colorspace_fragment>
      }`,
  });
}

// uv.y runs along the flow; `foam` adds white at both ends (waterfall lip and bottom)
export function waterMaterial({ speed = 0.5, stripes = 6, foam = 0, fade = 0, pond = 0 } = {}) {
  return new THREE.ShaderMaterial({
    transparent: true, side: THREE.DoubleSide, toneMapped: false, depthWrite: fade === 0,
    uniforms: { time: U.time, tint: WATER_TINT, speed: { value: speed }, stripes: { value: stripes }, foam: { value: foam }, fade: { value: fade }, pond: { value: pond } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader: `uniform float time, speed, stripes, foam, fade, pond; uniform vec3 tint; varying vec2 vUv;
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
        float alpha = 1.0;
        if (foam > 0.5) {   // falling water: long strands that break up into foam on the way down, with torn edges
          float y = vUv.y * vUv.y * 0.6 + vUv.y, down = y - time * speed * 0.42;
          float strand = vn(vec2(vUv.x * 15.0, down * 2.6)) * 0.6 + vn(vec2(vUv.x * 34.0 + 9.0, down * 5.5)) * 0.4;
          float clump = vn(vec2(vUv.x * 5.0 + 3.0, down * 7.0)), side = abs(vUv.x - 0.5) * 2.0;
          c = mix(vec3(0.16, 0.6, 0.9), vec3(0.5, 0.88, 1.0), strand);
          white = smoothstep(0.6 - vUv.y * 0.34, 0.86 - vUv.y * 0.3, strand * 0.72 + clump * 0.42);
          white = max(white, smoothstep(0.62, 0.95, side + strand * 0.3 - 0.12) * 0.85); white = max(white, smoothstep(0.07, 0.0, vUv.y) * 0.8);
          alpha = smoothstep(1.0, 0.82, side + (strand - 0.4) * 0.34 * smoothstep(0.0, 0.2, vUv.y));
        }
        if (pond > 0.5) {   // deeper in the middle, rings spreading from the stream, foam along the bank
          vec2 q = (vUv - 0.5) * 2.0; float r = length(q), a = atan(q.y, q.x), ring = sin(r * 26.0 - time * 1.5 + w * 3.0);
          c = mix(vec3(0.05, 0.42, 0.74), vec3(0.42, 0.9, 0.95), smoothstep(0.25, 1.0, r + (w - 0.5) * 0.2)) + ring * 0.025;
          white = max(smoothstep(0.7, 0.8, w * 0.55 + w2 * 0.5) * 0.55, smoothstep(0.88, 0.93, r + (vn(vec2(a * 5.0, time * 0.5)) - 0.5) * 0.09));
        }
        c = mix(c, vec3(0.95,1.0,1.0), white * 0.85) * tint;
        gl_FragColor = vec4(c, alpha * mix(1.0, 1.0 - smoothstep(0.55, 1.0, vUv.y), fade));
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
