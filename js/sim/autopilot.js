// Autopilot used for automated tests, the attract mode and the cinematic
// camera demo. It drives through exactly the same inputs as the player
// (throttle / brake / steer / gear shifts) — nothing is scripted.
import { G } from './specs.js';

export class Autopilot {
  constructor(track, { pace = 0.8, line = 0 } = {}) {
    this.track = track;
    this.pace = pace;               // fraction of the grip used in corners
    this.line = line;               // lateral offset preference
    this.prevErr = 0;
    this.buildProfile();
  }

  buildProfile() {
    const T = this.track, n = T.n;
    // curvature smoothed over ~20 m, then a speed limit per sample
    const k = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let o = -5; o <= 5; o++) s += T.curv[(i + o + n) % n];
      k[i] = Math.abs(s / 11);
    }
    const aLat = G * Math.tan(50 * Math.PI / 180) * this.pace;
    const vmax = new Float64Array(n);
    for (let i = 0; i < n; i++) vmax[i] = Math.min(88, Math.sqrt(aLat / Math.max(k[i], 1e-5)));
    // backward pass: braking limit
    const dec = 6.0 * this.pace + 1.0;
    for (let pass = 0; pass < 2; pass++) {
      for (let j = 2 * n - 1; j >= 0; j--) {
        const i = j % n, nx = (i + 1) % n;
        vmax[i] = Math.min(vmax[i], Math.sqrt(vmax[nx] ** 2 + 2 * dec * T.step));
      }
    }
    this.vmax = vmax;
  }

  /** Compute player-equivalent inputs for the bike. */
  control(bike, dt) {
    const T = this.track, n = T.n;
    const p = bike.proj;
    const v = Math.max(bike.v, 0);
    // lateral control: track curvature feed-forward + offset / heading feedback,
    // converted to a lean request (the physics' virtual rider does the steering)
    const ahead = Math.max(10, Math.min(120, v * 1.6));
    const tgt = T.pointAtS(p.s + ahead, this.line);
    const dx = tgt.x - bike.x, dy = tgt.y - bike.y;
    const alpha = Math.atan2(Math.sin(Math.atan2(dy, dx) - bike.psi), Math.cos(Math.atan2(dy, dx) - bike.psi));
    const ld = Math.hypot(dx, dy);
    const kappa = 2 * Math.sin(alpha) / Math.max(ld, 1);
    // damping: oppose the lean rate so the lean lag does not cause weaving
    const leanDes = Math.atan(v * v * kappa / G) - 0.25 * bike.phiDot;
    const lim = bike.leanLimit();
    let steer = lim > 1e-3 ? leanDes / lim : 0;
    if (v < 4) steer = Math.max(-1, Math.min(1, alpha * 2.5));
    steer = Math.max(-1, Math.min(1, steer));

    // speed control using the look-ahead profile
    let vt = Infinity;
    for (let o = 0; o < 10; o++) vt = Math.min(vt, this.vmax[(p.i + o) % n]);
    const err = vt - v;
    let throttle = 0, brake = 0, rear = 0;
    if (err > 1.5) throttle = 1;
    else if (err > -0.5) throttle = Math.max(0, 0.35 + err * 0.3);
    else { brake = Math.min(1, -err * 0.25); rear = brake * 0.3; }
    // do not open the throttle fully while heavily leaned
    const leanFrac = Math.abs(bike.phi) / Math.max(lim, 0.1);
    if (leanFrac > 0.75 && throttle > 0.5) throttle = 0.5;

    // gear selection
    const rpm = bike.engine.rpm;
    const gear = bike.gearbox.gear;
    let shift = 0;
    if (rpm > 14600 && gear < 6) shift = +1;
    else if (rpm < 9000 && gear > 1 && rpm * bike.gearbox.ratioOf(gear - 1) / bike.gearbox.ratioOf(gear) < 13800
      && (brake > 0 || throttle < 0.6)) shift = -1;
    else if (rpm < 6500 && gear > 1) shift = -1;
    return { throttle, brake, rear, steer, shift };
  }
}
