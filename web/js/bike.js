// Drives the imported Blender rig from the physics state:
// yaw / lean / ground pitch on a root group, wheelie & stoppie pitch about the
// contact patches, suspension (chassis drop, fork slider, swing-arm angle),
// steering about the real steering axis, wheel spin and a live TFT dashboard.
import * as THREE from 'three';
import { SPECS } from './sim/specs.js';
import { b2t } from './scene.js';

const L = SPECS.wheelbase;
const RAKE = SPECS.rake;
const AXIS_UP = new THREE.Vector2(-Math.sin(RAKE), Math.cos(RAKE));   // steering axis in the side plane (x, y)
const SWING_PIVOT = new THREE.Vector2(0.598, 0.405);
const REAR_AXLE = new THREE.Vector2(0, SPECS.rRear);
const FRONT_AXLE = new THREE.Vector2(L, SPECS.rFront);
const SWING_LEN = SWING_PIVOT.distanceTo(REAR_AXLE);
const qTmp = new THREE.Quaternion();
const Y = new THREE.Vector3(0, 1, 0), Z = new THREE.Vector3(0, 0, 1);

export class BikeModel {
  constructor(gltf, renderer) {
    this.root = new THREE.Group();          // world position, yaw, ground pitch, lean
    this.root.rotation.order = 'YZX';
    this.pitchGroup = new THREE.Group();    // wheelie / stoppie
    this.root.add(this.pitchGroup);
    this.model = gltf.scene;
    this.pitchGroup.add(this.model);
    this.rigs = [this._rig(this.model)];
    this.lodDistance = Infinity;
    this.swingAngle0 = Math.atan2(REAR_AXLE.y - SWING_PIVOT.y, REAR_AXLE.x - SWING_PIVOT.x);
    this._materials(renderer);
  }

  _rig(scene) {
    const get = (n) => scene.getObjectByName(n);
    const n = {
      chassis: get('Chassis'), steering: get('Steering'), slider: get('ForkSlider'),
      swing: get('Swingarm'), fwheel: get('FrontWheelSpin'), rwheel: get('RearWheelSpin'),
    };
    for (const k of Object.keys(n)) {
      const o = n[k];
      if (!o) throw new Error('bike rig node missing: ' + k);
      o.userData.q0 = o.quaternion.clone();
      o.userData.p0 = o.position.clone();
    }
    return { scene, n };
  }

  /** Low-detail copy of the same rig, shown beyond `distance` metres from the camera. */
  addLOD(gltf, distance) {
    const scene = gltf.scene;
    scene.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; if (o.material.transmission > 0) { o.material.transmission = 0; o.material.transparent = true; o.material.opacity = 0.4; o.material.depthWrite = false; } } });
    this.pitchGroup.add(scene);
    this.rigs.push(this._rig(scene));
    this.lodDistance = distance;
    scene.visible = false;
  }

  /** Pick the detail level for the current camera. */
  setCameraDistance(d) {
    if (this.rigs.length < 2) return;
    const far = d > this.lodDistance;
    this.rigs[0].scene.visible = !far;
    this.rigs[1].scene.visible = far;
    this.lodActive = far;
  }

  _materials(renderer) {
    const aniso = renderer.capabilities.getMaxAnisotropy();
    this.model.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true; o.receiveShadow = true;
      const m = o.material;
      for (const key of ['map', 'normalMap', 'roughnessMap']) if (m[key]) m[key].anisotropy = Math.min(8, aniso);
      // screen-space transmission would re-render the whole scene: use alpha blending instead
      if (m.transmission > 0) {
        m.transmission = 0; m.transparent = true; m.opacity = /Windscreen/.test(m.name) ? 0.42 : 0.25;
        m.depthWrite = false; o.castShadow = false;
      }
      if (/Decal/.test(m.name)) { m.transparent = false; m.alphaTest = 0.5; m.polygonOffset = true; m.polygonOffsetFactor = -2; o.castShadow = false; }
      if (/LED|Lens_Red/.test(m.name)) { m.emissiveIntensity = Math.max(m.emissiveIntensity || 1, 2); }
      if (/LED_Red/.test(m.name)) this.brakeLightMat = m;
      if (m.name === 'TFT_Screen') this._tft(m);
    });
  }

  _tft(m) {
    const c = document.createElement('canvas');
    c.width = 512; c.height = 256;
    this.tftCanvas = c;
    this.tftCtx = c.getContext('2d');
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.flipY = true;    // the screen's UVs were authored with V pointing up
    tex.anisotropy = 4;
    m.map = tex; m.emissiveMap = tex; m.emissive = new THREE.Color(0xffffff); m.emissiveIntensity = 1.1;
    m.color = new THREE.Color(0x000000); m.roughness = 0.15; m.metalness = 0;
    this.tftTex = tex;
    this.tftTimer = 0;
  }

  /** Draw the dashboard (BMW-style TFT layout, own design). */
  drawTFT(t, laps) {
    const g = this.tftCtx;
    if (!g) return;
    const W = 512, H = 256;
    g.fillStyle = '#05070a'; g.fillRect(0, 0, W, H);
    // rev bar
    const frac = Math.min(1, t.rpm / 15000);
    const n = 30;
    for (let i = 0; i < n; i++) {
      const f = i / n;
      const on = f < frac;
      g.fillStyle = on ? (f > 0.93 ? '#ff2a2a' : f > 0.8 ? '#ffb020' : '#e8eef4') : '#1b2229';
      const h = 10 + f * 26;
      g.fillRect(16 + i * 16, 52 - h, 12, h);
    }
    g.fillStyle = '#7c8894'; g.font = '600 13px Arial';
    for (let k = 0; k <= 15; k += 3) g.fillText(String(k), 16 + (k / 15) * 480 - 3, 68);
    // speed
    g.fillStyle = '#ffffff'; g.font = 'italic 800 96px Arial'; g.textAlign = 'right';
    g.fillText(Math.round(t.speedKmh), 330, 170);
    g.font = '600 18px Arial'; g.fillStyle = '#9aa7b3'; g.fillText('km/h', 330, 194);
    // gear
    g.textAlign = 'center'; g.font = '800 92px Arial';
    g.fillStyle = t.rpm > 14300 ? '#ff2a2a' : '#ffffff';
    g.fillText(String(t.gear), 430, 170);
    g.fillStyle = '#2fa8e0'; g.fillRect(380, 182, 100, 4);
    // lap info
    g.textAlign = 'left'; g.font = '600 18px monospace'; g.fillStyle = '#cfd7df';
    g.fillText('LAP ' + (laps.lap + 1), 20, 120);
    g.fillText(fmt(laps.running ? laps.lapTime : null), 20, 146);
    g.fillStyle = '#8f9aa5'; g.font = '600 15px monospace';
    g.fillText('BEST ' + fmt(laps.best), 20, 172);
    // footer: riding mode + aids
    g.fillStyle = '#e4002b'; g.fillRect(0, 222, W, 34);
    g.fillStyle = '#fff'; g.font = '700 18px Arial';
    g.fillText('RACE PRO', 16, 246);
    g.textAlign = 'right';
    g.fillText(`${t.abs ? 'ABS ' : ''}${t.dtc ? 'DTC ' : ''}LEAN ${Math.abs(t.leanDeg).toFixed(0)}°`, W - 16, 246);
    this.tftTex.needsUpdate = true;
  }

  /**
   * @param bike  BikePhysics instance
   * @param track Track
   */
  update(bike, track, dt) {
    const T = track;
    // ground contact points (rear at the origin, front one wheelbase ahead)
    const fx = bike.x + Math.cos(bike.psi) * L, fy = bike.y + Math.sin(bike.psi) * L;
    const pf = T.project(fx, fy, bike.hint);
    const hR = bike.z, hF = T.heightAt(pf);
    const groundPitch = Math.atan2(hF - hR, L);
    b2t(bike.x, bike.y, hR, this.root.position);
    // a crashed bike lies on its side: lift the pivot so the fairing rests on the ground
    const lie = Math.max(0, Math.abs(bike.phi) - 1.0);
    this.root.position.y += lie * 0.55;
    this.root.rotation.set(-bike.phi, bike.psi, groundPitch);

    // wheelie about the rear contact, stoppie about the front contact
    const th = bike.pitch;
    this.pitchGroup.rotation.z = th;
    if (th < 0) {
      this.pitchGroup.position.set(L - L * Math.cos(th), -L * Math.sin(th), 0);
    } else this.pitchGroup.position.set(0, 0, 0);

    // ---- suspension
    const susF = bike.crashed ? 0 : bike.susF, susR = bike.crashed ? 0 : bike.susR;
    const dropF = susF * Math.cos(RAKE);
    const dropR = susR * 0.55;
    const cTh = -Math.atan2(dropF - dropR, L);
    const c = Math.cos(cTh), s = Math.sin(cTh);
    const xf = (v) => new THREE.Vector2(v.x * c - v.y * s, v.x * s + v.y * c - dropR);
    // swing-arm: rear axle back on the ground
    const P = xf(SWING_PIVOT);
    const dy = THREE.MathUtils.clamp(SPECS.rRear - P.y, -SWING_LEN * 0.95, SWING_LEN * 0.95);
    const alpha = Math.atan2(dy, -Math.sqrt(SWING_LEN * SWING_LEN - dy * dy));
    // fork slider: front axle back on the ground (move along the steering axis)
    const A = xf(FRONT_AXLE);
    const uy = AXIS_UP.x * s + AXIS_UP.y * c;
    const sl = THREE.MathUtils.clamp((SPECS.rFront - A.y) / uy, -0.03, 0.12);
    for (const rig of this.rigs) {
      if (!rig.scene.visible) continue;
      const { chassis, steering, slider, swing, fwheel, rwheel } = rig.n;
      chassis.position.set(0, -dropR, 0);
      chassis.quaternion.setFromAxisAngle(Z, cTh);
      swing.quaternion.copy(swing.userData.q0).multiply(qTmp.setFromAxisAngle(Z, alpha - cTh - this.swingAngle0));
      slider.position.copy(slider.userData.p0).addScaledVector(Y, sl);
      steering.quaternion.copy(steering.userData.q0).multiply(qTmp.setFromAxisAngle(Y, bike.crashed ? 0.3 : bike.delta));
      fwheel.quaternion.copy(fwheel.userData.q0).multiply(qTmp.setFromAxisAngle(Z, -bike.wheelAngF));
      rwheel.quaternion.copy(rwheel.userData.q0).multiply(qTmp.setFromAxisAngle(Z, -bike.wheelAngR));
    }

    if (this.brakeLightMat) this.brakeLightMat.emissiveIntensity = (bike.brakeF > 0.05 || bike.brakeR > 0.05) ? 9 : 2;
  }

  /** Point in world space on the bike (bike-local metres: x fwd, y up, z right). */
  localToWorld(x, y, z, out = new THREE.Vector3()) {
    out.set(x, y, z);
    return this.pitchGroup.localToWorld(out);
  }
}

function fmt(t) {
  if (t == null) return '--:--.---';
  const m = Math.floor(t / 60);
  return `${m}:${(t - m * 60).toFixed(3).padStart(6, '0')}`;
}
