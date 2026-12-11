// Five camera modes plus an orbit camera for the start screen.
import * as THREE from 'three';
import { b2t } from './scene.js';

export const CAMERA_MODES = [
  { id: 'chase', name: 'Persecución' },
  { id: 'close', name: 'Persecución cercana' },
  { id: 'helmet', name: 'Primera persona (casco)' },
  { id: 'dash', name: 'Cockpit / tablero' },
  { id: 'cinema', name: 'Cinemática (TV)' },
];

const v1 = new THREE.Vector3(), v2 = new THREE.Vector3(), v3 = new THREE.Vector3();
const up = new THREE.Vector3(0, 1, 0);

export class CameraRig {
  constructor(camera, track) {
    this.cam = camera;
    this.track = track;
    this.mode = 0;
    this.pos = new THREE.Vector3();
    this.look = new THREE.Vector3();
    this.roll = 0;
    this.fovBase = 62;
    this.shake = 0;
    this.cinema = { idx: -1, pos: new THREE.Vector3(), timer: 0 };
    this.orbitT = 0;
    this.blend = 1;                 // 0..1 transition from the previous camera pose
    this.fromPos = new THREE.Vector3(); this.fromLook = new THREE.Vector3();
    this.lookBack = false;
    this.first = true;
  }

  next() { this.setMode((this.mode + 1) % CAMERA_MODES.length); }

  setMode(m) {
    this.fromPos.copy(this.cam.position);
    this.fromLook.copy(this.look);
    this.mode = m;
    this.blendTime = 0.6;
    this.blend = (CAMERA_MODES[m].id === 'cinema') ? 1 : 0;
    this.cinema.idx = -1;
    this.first = this.blend === 1;
  }

  get name() { return CAMERA_MODES[this.mode].name; }

  /** Smooth transition from the current pose (used after the menu orbit). */
  transitionFromCurrent(time = 1.6) {
    this.fromPos.copy(this.cam.position);
    this.fromLook.copy(this.look);
    this.blend = 0;
    this.blendTime = time;
  }

  update(dt, bike, model) {
    const id = CAMERA_MODES[this.mode].id;
    const v = Math.max(0, bike.v);
    const kmh = v * 3.6;
    const yaw = bike.psi;
    const fwd = v1.set(Math.cos(yaw), 0, -Math.sin(yaw));    // three-space forward (horizontal)
    const bikePos = model.root.position;
    let fov = this.fovBase + Math.min(14, kmh / 300 * 14);
    let rollFollow = 0;
    const targetPos = v2, targetLook = v3;
    const back = this.lookBack ? -1 : 1;

    if (id === 'chase' || id === 'close') {
      const dist = id === 'chase' ? 4.3 : 2.6;
      const height = id === 'chase' ? 1.5 : 1.12;
      // follow the travel direction with some lag
      this.chaseYaw = this.chaseYaw == null ? yaw : lerpAngle(this.chaseYaw, yaw, 1 - Math.exp(-dt * (id === 'chase' ? 4 : 6)));
      const cf = new THREE.Vector3(Math.cos(this.chaseYaw), 0, -Math.sin(this.chaseYaw));
      targetPos.copy(bikePos).addScaledVector(cf, -dist * back);
      targetPos.y += height + Math.max(0, bike.pitch) * 0.6;
      // keep the camera above the ground
      targetLook.copy(bikePos).addScaledVector(cf, 3.2 * back);
      targetLook.y += id === 'chase' ? 0.95 : 0.85;
      rollFollow = id === 'chase' ? 0.12 : 0.3;
      if (id === 'close') fov -= 4;
    } else if (id === 'helmet' || id === 'dash') {
      // rider's eyes over the tank (tucked) / just behind the TFT
      const p = id === 'helmet' ? [0.60, 1.22, 0] : [0.97, 1.115, 0];
      model.localToWorld(p[0], p[1], p[2], targetPos);
      const ahead = id === 'helmet' ? [10.0 * back, 0.95, 0] : [9.0 * back, 0.62, 0];
      model.localToWorld(ahead[0] + p[0], ahead[1], ahead[2], targetLook);
      rollFollow = id === 'helmet' ? 0.75 : 1.0;
      fov = (id === 'helmet' ? 74 : 68) + Math.min(10, kmh / 300 * 10);
      this.blend = 1;    // rigid mount
    } else if (id === 'cinema') {
      this._cinema(dt, bike, bikePos, targetPos, targetLook);
      fov = this.cinema.fov;
      rollFollow = 0;
      this.blend = 1;
    }

    // smoothing (chase cameras): critically damped follow
    if (id === 'chase' || id === 'close') {
      if (this.first) { this.pos.copy(targetPos); this.first = false; }
      const k = 1 - Math.exp(-dt * (id === 'chase' ? 9 : 14));
      this.pos.lerp(targetPos, k);
      const gy = this._groundY(this.pos) + 0.35;
      if (this.pos.y < gy) this.pos.y = gy;
      this.look.copy(targetLook);
    } else {
      this.pos.copy(targetPos);
      this.look.copy(targetLook);
    }

    // transition blend from the previous pose
    let p = this.pos, l = this.look;
    if (this.blend < 1) {
      this.blend = Math.min(1, this.blend + dt / (this.blendTime || 0.6));
      const e = this.blend * this.blend * (3 - 2 * this.blend);
      p = v2.copy(this.fromPos).lerp(this.pos, e);
      l = v3.copy(this.fromLook).lerp(this.look, e);
    }

    // speed / surface shake
    const rough = bike.surface === 'gravel' ? 0.03 : bike.surface === 'grass' ? 0.02 : bike.surface === 'kerb' ? 0.008 : 0.0015;
    const amp = rough * Math.min(1, v / 25) + (kmh > 200 ? (kmh - 200) / 120 * 0.004 : 0);
    const t = performance.now() / 1000;
    const shakeVec = new THREE.Vector3(Math.sin(t * 37.1) * amp, Math.sin(t * 43.7 + 1) * amp, Math.sin(t * 29.3 + 2) * amp);

    this.cam.position.copy(p).add(shakeVec);
    this.cam.up.copy(up);
    this.cam.lookAt(l);
    this.roll = lerp(this.roll, -bike.phi * rollFollow, 1 - Math.exp(-dt * 12));
    this.cam.rotateZ(this.roll);
    this.cam.fov = lerp(this.cam.fov, fov, 1 - Math.exp(-dt * 4));
    this.cam.updateProjectionMatrix();
  }

  _groundY(p) {
    const pr = this.track.project(p.x, -p.z, null);
    return this.track.heightAt(pr);
  }

  /** Trackside "TV" cameras placed beyond the barriers ahead of the bike. */
  _cinema(dt, bike, bikePos, outPos, outLook) {
    const T = this.track, c = this.cinema;
    const ahead = 70 + Math.max(0, bike.v) * 1.2;
    const dist = c.idx < 0 ? Infinity : bikePos.distanceTo(c.pos);
    const behind = c.idx >= 0 && T.ds(bike.proj.s, T.s[c.idx]) < -25;
    if (c.idx < 0 || dist > 230 || behind) {
      // new camera position ahead, alternating sides, in the run-off area
      // inside the barrier (never on the pit-building side of the main straight)
      const s = bike.proj.s + ahead;
      const p = T.pointAtS(s, 0);
      const i = p.i;
      c.side = c.side === 1 ? -1 : 1;
      const mainStraight = Math.abs(T.y[i]) < 2 && Math.abs(T.tx[i]) > 0.99;
      if (mainStraight) c.side = -1;
      const lim = c.side > 0 ? T.bl[i] : T.br[i];
      const off = c.side * Math.min(lim - 2.5, T.w[i] / 2 + T.runoff + 4);
      const q = T.pointAt(i, off);
      b2t(q.x, q.y, T.z[i] + 2.2 + Math.random() * 3.5, c.pos);
      c.idx = i;
      c.look = bikePos.clone();
    }
    outPos.copy(c.pos);
    // smoothly track the bike (operator panning)
    c.look.lerp(new THREE.Vector3(bikePos.x, bikePos.y + 0.8, bikePos.z), 1 - Math.exp(-dt * 10));
    outLook.copy(c.look);
    // zoom to keep the bike ~ the same size in frame
    const d = c.pos.distanceTo(bikePos);
    c.fov = THREE.MathUtils.clamp(2 * Math.atan(5.5 / d) * 180 / Math.PI, 5, 60);
  }

  /** Slow orbit around the parked bike (start screen / pause). */
  orbit(dt, model) {
    this.orbitT += dt * 0.12;
    const c = model.root.position;
    const yaw = model.root.rotation.y;
    const a = yaw + 0.75 + Math.sin(this.orbitT) * 0.55;
    const r = 3.9 + Math.sin(this.orbitT * 0.7) * 0.5;
    this.cam.position.set(c.x + Math.cos(a) * r, c.y + 1.0 + Math.sin(this.orbitT * 0.5) * 0.25, c.z - Math.sin(a) * r);
    this.look.set(c.x + Math.cos(yaw) * 0.75, c.y + 0.62, c.z - Math.sin(yaw) * 0.75);
    // keep the bike on the right third of the frame (menu on the left)
    this.cam.up.set(0, 1, 0);
    this.cam.lookAt(this.look);
    this.cam.rotateY(0.28);
    this.cam.fov = 40;
    this.cam.updateProjectionMatrix();
    this.pos.copy(this.cam.position);
    this.first = true;
    this.chaseYaw = null;
  }
}

function lerp(a, b, t) { return a + (b - a) * t; }
function lerpAngle(a, b, t) {
  const d = Math.atan2(Math.sin(b - a), Math.cos(b - a));
  return a + d * t;
}
