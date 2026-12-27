// The lens: renders the scene once, then adds contact shading in corners and under things (ambient occlusion).
// Everything stays sharp on purpose: there is no background blur.
import * as THREE from 'three';

const QUAD = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
const PACK = `
  vec2 pack16(float v){ v = clamp(v, 0.0, 0.99999) * 255.0; float hi = floor(v); return vec2(hi / 255.0, fract(v)); }
  float unpack16(vec2 p){ return (floor(p.x * 255.0 + 0.5) + p.y) / 255.0; }`;
const FAR = 260;   // depth is kept as sqrt(distance / FAR): fine steps up close, coarse ones far away
const TAPS = 9;

export class Lens {
  constructor(renderer, w, h) {
    this.renderer = renderer;
    const half = [Math.ceil(w / 2), Math.ceil(h / 2)], px = new THREE.Vector2(1 / half[0], 1 / half[1]);
    const depth = new THREE.DepthTexture(w, h, THREE.UnsignedIntType);
    this.full = new THREE.WebGLRenderTarget(w, h, { samples: 4, depthTexture: depth, colorSpace: THREE.SRGBColorSpace });
    this.full.texture.internalFormat = 'RGBA8';
    this.full.isXRRenderTarget = true;   // makes three tone map and encode into it exactly as it does for the screen
    const target = () => new THREE.WebGLRenderTarget(half[0], half[1], { depthBuffer: false });
    this.shade = target(); this.smooth = target();
    this.smooth.texture.minFilter = this.smooth.texture.magFilter = THREE.LinearFilter;
    const pass = (uniforms, fragmentShader) => new THREE.ShaderMaterial({ uniforms, vertexShader: QUAD, fragmentShader, depthTest: false, depthWrite: false, toneMapped: false });
    const cam = { near: { value: 0.1 }, far: { value: 900 }, ray: { value: new THREE.Vector2() }, shift: { value: new THREE.Vector2() } };
    this.cam = cam;
    const DEPTH = 'uniform sampler2D depth; uniform float near, far; float dist(vec2 uv){ float d = texture2D(depth, uv).x; return near * far / (far - d * (far - near)); }';

    this.shadePass = pass({ depth: { value: depth }, px: { value: px }, reach: { value: 0.5 }, ...cam }, `
      ${DEPTH} ${PACK} uniform vec2 px, ray, shift; uniform float reach; varying vec2 vUv;
      vec3 at(vec2 uv){ float z = dist(uv); return vec3((uv * 2.0 - 1.0 + shift) * ray * z, z); }
      void main(){
        vec3 p = at(vUv); float ao = 1.0;
        if (p.z < 90.0) {
          vec3 l = p - at(vUv - vec2(px.x, 0.0)), r = at(vUv + vec2(px.x, 0.0)) - p, d = p - at(vUv - vec2(0.0, px.y)), u = at(vUv + vec2(0.0, px.y)) - p;
          vec3 n = normalize(cross(abs(l.z) < abs(r.z) ? l : r, abs(d.z) < abs(u.z) ? d : u)); if (n.z > 0.0) n = -n;
          float R = reach * (1.0 + p.z * 0.035), s = 0.5 * R / (p.z * ray.x);
          vec2 g = mod(floor(gl_FragCoord.xy), 4.0); float turn = (g.x * 4.0 + mod(g.y * 2.0 + floor(g.x * 0.5), 4.0)) / 16.0, sum = 0.0;
          for (int i = 0; i < ${TAPS}; i++) {
            float k = (float(i) + turn * 0.9 + 0.1) / ${TAPS}.0, a = float(i) * 2.39996 + turn * 6.2832;
            vec2 q = vUv + vec2(cos(a), sin(a) * ray.x / ray.y) * s * k;
            vec3 v = at(q) - p; float len = length(v) + 1e-4;
            sum += max(0.0, dot(v, n) / len - 0.12) * smoothstep(1.0, 0.3, len / R);
          }
          ao = clamp(1.0 - sum * 2.3 / ${TAPS}.0, 0.0, 1.0); ao = mix(ao, 1.0, smoothstep(55.0, 90.0, p.z));
        }
        gl_FragColor = vec4(ao, 0.0, pack16(sqrt(p.z / ${FAR}.0)));
      }`);
    // evens out the 4x4 sampling pattern without smearing shade across edges
    this.smoothPass = pass({ src: { value: this.shade.texture }, px: { value: px } }, `
      uniform sampler2D src; uniform vec2 px; varying vec2 vUv; ${PACK}
      void main(){
        vec4 c = texture2D(src, vUv); float z = unpack16(c.ba), sum = 0.0, w = 0.0;
        for (int y = -2; y < 2; y++) for (int x = -2; x < 2; x++) {
          vec4 s = texture2D(src, vUv + vec2(float(x) + 0.0, float(y) + 0.0) * px); float k = max(0.02, 1.0 - abs(unpack16(s.ba) - z) * 160.0);
          sum += s.r * k; w += k;
        }
        gl_FragColor = vec4(sum / w, c.gba);
      }`);
    this.finalPass = pass({ src: { value: this.full.texture }, info: { value: this.smooth.texture }, tint: { value: new THREE.Color() } }, `
      uniform sampler2D src, info; uniform vec3 tint; varying vec2 vUv;
      void main(){
        vec3 c = texture2D(src, vUv).rgb;
        float ao = texture2D(info, vUv).r;
        gl_FragColor = vec4(c * mix(tint, vec3(1.0), ao), 1.0);
      }`);
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)); this.quad.frustumCulled = false;
    this.stage = new THREE.Scene(); this.stage.add(this.quad); this.eye = new THREE.Camera();
  }

  draw(pass, to) { this.quad.material = pass; this.renderer.setRenderTarget(to); this.renderer.render(this.stage, this.eye); }

  // reach: how far contact shade spreads; tint: its colour
  render(scene, camera, { reach, tint }) {
    const t = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    this.cam.near.value = camera.near; this.cam.far.value = camera.far; this.cam.ray.value.set(t * camera.aspect, t); this.cam.shift.value.set(camera.projectionMatrix.elements[8], camera.projectionMatrix.elements[9]);
    this.shadePass.uniforms.reach.value = reach; this.finalPass.uniforms.tint.value.set(tint);
    this.renderer.setRenderTarget(this.full); this.renderer.render(scene, camera);
    this.draw(this.shadePass, this.shade); this.draw(this.smoothPass, this.smooth);
    this.draw(this.finalPass, null);
  }
}
