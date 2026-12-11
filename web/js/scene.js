// Renderer, sky, lighting, environment and asset loading.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { Sky } from 'three/addons/objects/Sky.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

export const QUALITY = {
  low: { pixelRatio: 0.75, shadow: 1024, shadowFar: 30, aniso: 2, bloom: false, trees: 0.35, antialias: false },
  medium: { pixelRatio: 1.0, shadow: 2048, shadowFar: 45, aniso: 4, bloom: true, trees: 0.7, antialias: true },
  high: { pixelRatio: Math.min(2, window.devicePixelRatio || 1), shadow: 4096, shadowFar: 60, aniso: 8, bloom: true, trees: 1, antialias: true },
};

/** Blender (x east, y north, z up) -> three (x, y up, z = -north). */
export function b2t(x, y, z, out = new THREE.Vector3()) { return out.set(x, z, -y); }

// Radial speed blur centred slightly above the middle of the screen (where the
// road vanishes). Strength is driven by speed; the centre stays sharp.
const SpeedBlurShader = {
  uniforms: {
    tDiffuse: { value: null },
    strength: { value: 0 },
    center: { value: new THREE.Vector2(0.5, 0.55) },
  },
  vertexShader: /* glsl */`
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */`
    uniform sampler2D tDiffuse; uniform float strength; uniform vec2 center;
    varying vec2 vUv;
    void main() {
      vec2 dir = vUv - center;
      float d = length(dir);
      float k = strength * smoothstep(0.12, 0.75, d);
      vec4 acc = vec4(0.0);
      const int N = 10;
      for (int i = 0; i < N; i++) {
        float t = float(i) / float(N - 1);
        acc += texture2D(tDiffuse, vUv - dir * k * t);
      }
      gl_FragColor = acc / float(N);
    }`,
};

export class World {
  constructor(canvas, qualityName = 'high') {
    this.canvas = canvas;
    this.qualityName = qualityName;
    this.q = QUALITY[qualityName];
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: this.q.antialias, powerPreference: 'high-performance' });
    const r = this.renderer;
    r.setPixelRatio(this.q.pixelRatio);
    r.setSize(window.innerWidth, window.innerHeight, false);
    r.outputColorSpace = THREE.SRGBColorSpace;
    r.toneMapping = THREE.ACESFilmicToneMapping;
    r.toneMappingExposure = 0.95;
    r.shadowMap.enabled = true;
    r.shadowMap.type = THREE.PCFShadowMap;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(62, window.innerWidth / window.innerHeight, 0.05, 9000);
    this.scene.add(this.camera);

    this._sky();
    this._lights();
    this._post();
    this.stats = { drawCalls: 0, triangles: 0 };
    window.addEventListener('resize', () => this.resize());
  }

  _sky() {
    const sky = new Sky();
    sky.scale.setScalar(8000);
    const u = sky.material.uniforms;
    u.turbidity.value = 4.5;
    u.rayleigh.value = 1.4;
    u.mieCoefficient.value = 0.004;
    u.mieDirectionalG.value = 0.82;
    // late-afternoon sun, south-west, 32 degrees high
    const elev = THREE.MathUtils.degToRad(32), azim = THREE.MathUtils.degToRad(215);
    this.sunDir = new THREE.Vector3().setFromSphericalCoords(1, Math.PI / 2 - elev, azim);
    u.sunPosition.value.copy(this.sunDir);
    this.sky = sky;
    this.scene.add(sky);
    // image-based lighting from the same sky
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    const envScene = new THREE.Scene();
    const sky2 = new Sky(); sky2.scale.setScalar(1000);
    Object.assign(sky2.material.uniforms.turbidity, { value: 4.5 });
    sky2.material.uniforms.rayleigh.value = 1.4;
    sky2.material.uniforms.mieCoefficient.value = 0.004;
    sky2.material.uniforms.mieDirectionalG.value = 0.82;
    sky2.material.uniforms.sunPosition.value.copy(this.sunDir);
    envScene.add(sky2);
    // a dark ground disc so reflections show tarmac below the horizon
    const ground = new THREE.Mesh(new THREE.CircleGeometry(900, 32), new THREE.MeshBasicMaterial({ color: 0x3a3c38 }));
    ground.rotation.x = -Math.PI / 2; ground.position.y = -2;
    envScene.add(ground);
    this.envMap = pmrem.fromScene(envScene, 0.02).texture;
    this.scene.environment = this.envMap;
    this.scene.environmentIntensity = 0.42;
    pmrem.dispose();
    const fogCol = new THREE.Color(0xb9c8d6);
    this.scene.fog = new THREE.Fog(fogCol, 280, 4200);
  }

  _lights() {
    const sun = new THREE.DirectionalLight(0xfff0d8, 4.2);
    sun.castShadow = true;
    sun.shadow.mapSize.set(this.q.shadow, this.q.shadow);
    const s = this.q.shadowFar / 2;
    Object.assign(sun.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: 1, far: 400 });
    sun.shadow.bias = -0.0003;
    sun.shadow.normalBias = 0.025;
    this.sun = sun;
    this.scene.add(sun, sun.target);
    const hemi = new THREE.HemisphereLight(0xcfe0f5, 0x4a4637, 0.18);
    this.scene.add(hemi);
  }

  _post() {
    const r = this.renderer;
    const size = r.getDrawingBufferSize(new THREE.Vector2());
    const rt = new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples: this.q.antialias ? 4 : 0 });
    this.composer = new EffectComposer(r, rt);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloom = new UnrealBloomPass(new THREE.Vector2(size.x / 2, size.y / 2), 0.35, 0.45, 2.6);
    this.bloom.enabled = this.q.bloom;
    this.composer.addPass(this.bloom);
    this.blur = new ShaderPass(SpeedBlurShader);
    this.composer.addPass(this.blur);
    this.composer.addPass(new OutputPass());
    this.blurEnabled = true;
  }

  setQuality(name) {
    this.qualityName = name;
    this.q = QUALITY[name];
    this.renderer.setPixelRatio(this.q.pixelRatio);
    this.sun.shadow.mapSize.set(this.q.shadow, this.q.shadow);
    this.sun.shadow.map?.dispose(); this.sun.shadow.map = null;
    const s = this.q.shadowFar / 2;
    Object.assign(this.sun.shadow.camera, { left: -s, right: s, top: s, bottom: -s });
    this.sun.shadow.camera.updateProjectionMatrix();
    this.bloom.enabled = this.q.bloom && this.bloomWanted !== false;
    if (this.trees) for (const t of this.trees) t.count = Math.floor(t.userData.fullCount * this.q.trees);
    this.resize();
  }

  resize() {
    const w = window.innerWidth, h = window.innerHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h, false);
    this.composer.setPixelRatio(this.renderer.getPixelRatio());
    this.composer.setSize(w, h);
  }

  /** Keep the shadow frustum centred on the bike. */
  followShadow(target) {
    const d = this.sunDir;
    this.sun.position.set(target.x + d.x * 150, target.y + d.y * 150, target.z + d.z * 150);
    this.sun.target.position.copy(target);
    // snap to shadow texels to avoid shimmering
    this.sun.target.updateMatrixWorld();
  }

  render(speedBlur) {
    this.renderer.info.autoReset = false;
    this.renderer.info.reset();
    this.blur.uniforms.strength.value = this.blurEnabled ? speedBlur : 0;
    this.blur.enabled = this.blurEnabled && speedBlur > 0.002;
    this.composer.render();
    const info = this.renderer.info.render;
    this.stats.drawCalls = info.calls;
    this.stats.triangles = info.triangles;
  }

  async load(url, onProgress) {
    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    return new Promise((resolve, reject) => loader.load(url, resolve, (e) => onProgress?.(e), reject));
  }

  /** Tune the imported circuit materials for real-time use. */
  prepareCircuit(gltf) {
    const aniso = Math.min(this.q.aniso, this.renderer.capabilities.getMaxAnisotropy());
    this.trees = [];
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      const m = o.material;
      const name = m.name || '';
      for (const key of ['map', 'normalMap', 'roughnessMap', 'metalnessMap']) if (m[key]) m[key].anisotropy = aniso;
      const ground = /Asphalt|Grass|Gravel|Kerb|Paint|Concrete|Runoff/.test(name);
      o.receiveShadow = true;
      o.castShadow = !ground && !/Tree|Mountains|Crowd/.test(name);
      if (/Tree|Crowd/.test(name)) {
        m.transparent = false; m.alphaTest = 0.5; m.side = THREE.DoubleSide; m.depthWrite = true;
        o.castShadow = false;
        if (o.isInstancedMesh && /Tree/.test(name)) { o.userData.fullCount = o.count; this.trees.push(o); o.count = Math.floor(o.count * this.q.trees); }
      }
      if (/Catch_Fence/.test(name)) { m.transparent = false; m.alphaTest = 0.35; m.side = THREE.DoubleSide; o.castShadow = false; }
      if (/Mountains/.test(name)) { m.transparent = true; m.depthWrite = false; o.castShadow = false; o.receiveShadow = false; m.fog = true; o.renderOrder = -1; }
      if (/Asphalt$/.test(name) || name === 'Asphalt') { m.envMapIntensity = 0.6; }
      if (/Grass/.test(name)) { m.envMapIntensity = 0.5; }
      if (/Start_Light/.test(name)) { this.startLightMat = m; m.emissive = new THREE.Color(0x000000); }
      if (o.isInstancedMesh) o.frustumCulled = false;
    });
    this.scene.add(gltf.scene);
    this.circuit = gltf.scene;
  }

  setStartLights(n) {
    // gantry lights: emissive red while counting down
    const m = this.startLightMat;
    if (!m) return;
    if (n > 0) { m.emissive.setRGB(1, 0.05, 0.02); m.emissiveIntensity = 1.5 + n; }
    else { m.emissive.setRGB(0, 0, 0); m.emissiveIntensity = 0; }
  }
}
