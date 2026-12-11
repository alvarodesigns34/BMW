// Motorcycle dynamics: a simplified, real-time model (fixed 240 Hz step).
//
// This is NOT a validated multibody model. It combines:
//  * longitudinal dynamics with engine/gearbox/aero/rolling/grade forces,
//    static + dynamic load transfer, wheelie and stoppie pitch about the
//    contact patches, and a friction-circle tyre limit per wheel;
//  * a lean "inverted pendulum" (phi'' = (g sin phi - a_y cos phi) / h_eff)
//    driven by the steering angle through kinematic yaw
//    (psi' = v tan(delta) cos(eps) / (L cos phi));
//  * a "virtual rider" that converts the player's lean request into a
//    handlebar angle, so counter-steering emerges from the dynamics;
//  * BMW-style rider aids (DTC, wheelie control, cornering ABS) that can be
//    switched off, plus lowside/highside/barrier crashes.
// Frame: Blender world (X east, Y north, Z up); yaw psi measured from +X, CCW.
import { SPECS, TOTAL_MASS, G, overallRatio } from './specs.js';
import { Engine, Gearbox } from './engine.js';

const M = TOTAL_MASS;
const L = SPECS.wheelbase;
const A_CG = SPECS.cgFromRear;           // CoG ahead of rear axle
const B_CG = L - A_CG;                   // CoG behind front axle
const H_CG = SPECS.cgHeight;
const H_EFF = H_CG * SPECS.rollInertiaFactor;
const COS_EPS = Math.cos(SPECS.rake);
const I_PITCH_R = M * (A_CG * A_CG + H_CG * H_CG) + M * 0.30 * 0.30;
const I_PITCH_F = M * (B_CG * B_CG + H_CG * H_CG) + M * 0.30 * 0.30;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

export const DT = 1 / 240;

export class BikePhysics {
  constructor(track) {
    this.track = track;
    this.engine = new Engine();
    this.gearbox = new Gearbox();
    this.aids = { dtc: true, abs: true, wheelie: true };
    this.reset();
  }

  /** Put the bike on the centreline at sample index i (default: grid slot), stationary. */
  reset(i = null, lateral = 0) {
    const T = this.track;
    if (i == null) i = (T.startIndex - 6 + T.n) % T.n;
    const p = T.pointAt(i, lateral);
    this.x = p.x; this.y = p.y; this.z = p.z;
    this.psi = T.heading(i);
    this.v = 0;
    this.phi = 0; this.phiDot = 0;
    this.delta = 0;
    this.psiDot = 0;
    this.pitch = 0; this.pitchDot = 0;      // + = wheelie (nose up), - = stoppie
    this.susF = 0; this.susFv = 0;          // fork compression (m, from static)
    this.susR = 0; this.susRv = 0;
    this.wheelAngF = 0; this.wheelAngR = 0;
    this.rearSpin = 0;                      // rear wheel overspeed ratio (wheelspin)
    this.throttle = 0; this.brakeF = 0; this.brakeR = 0;
    this.steerIn = 0;
    this.leanTarget = 0;
    this.slide = 0;                         // accumulated tyre over-use (crash risk)
    this.crashed = false; this.crashTime = 0; this.crashReason = '';
    this.crashSpin = 0; this.crashRoll = 0;
    this.gearbox.gear = 1;
    this.engine.rpm = SPECS.idleRpm;
    this.hint = i;
    this.proj = T.project(this.x, this.y, i);
    this.surface = 'asphalt';
    this.ax = 0; this.ay = 0;
    this.absActive = false; this.tcActive = false; this.wcActive = false;
    this.collision = null;                  // {speed, time} of the last barrier hit
    this.distance = 0;
    this.nF = M * G * A_CG / L; this.nR = M * G * B_CG / L;
    this.usageF = 0; this.usageR = 0; this.usageLat = 0;
    this.time = 0;
    this.gripLean = null;
  }

  /** Reset to the nearest centreline point, facing the racing direction. */
  resetToTrack() {
    const p = this.track.project(this.x, this.y, this.hint);
    const gear = 1;
    this.reset(p.idx);
    this.gearbox.gear = gear;
  }

  shiftUp() { if (!this.crashed) this.gearbox.shift(+1, this.rearWheelRpm()); }
  shiftDown() { if (!this.crashed) this.gearbox.shift(-1, this.rearWheelRpm()); }

  /** Maximum lean the virtual rider will use on a surface of friction mu at speed v. */
  leanLimit(mu = SPECS.mu[this.surface], v = Math.abs(this.v)) {
    const grip = this.gripLean != null && mu === SPECS.mu[this.surface] ? this.gripLean : Math.atan(mu * 0.92);
    return Math.min(SPECS.maxLean, grip) * clamp((v - 1.5) / 10, 0.15, 1);
  }

  rearWheelRpm() { return Math.max(0, this.v) / (2 * Math.PI * SPECS.rRear) * 60; }

  /**
   * Advance one fixed step.
   * input: {throttle 0..1, brake 0..1 (front lever), rear 0..1 (rear pedal), steer -1..1 (+ = left)}
   */
  step(input, dt = DT) {
    this.time += dt;
    if (this.crashed) { this._crashStep(dt); return; }
    const T = this.track;

    // ---------------------------------------------------------------- rider inputs (rate limited)
    const ramp = (cur, tgt, up, down) => cur + clamp(tgt - cur, -down * dt, up * dt);
    this.throttle = ramp(this.throttle, input.throttle, 6, 10);
    this.brakeF = ramp(this.brakeF, input.brake, 5, 12);
    this.brakeR = ramp(this.brakeR, input.rear, 5, 12);
    this.steerIn = ramp(this.steerIn, input.steer, 3.2, 4.5);

    // ---------------------------------------------------------------- track / surface
    const p = T.project(this.x, this.y, this.hint);
    this.hint = p.idx; this.proj = p;
    const surf = T.surface(p);
    this.surface = surf;
    const mu = SPECS.mu[surf];
    const crr = SPECS.rolling[surf];
    const grade = T.gradeAt(p) * Math.sign(Math.cos(this.psi - Math.atan2(p.ty, p.tx)) || 1);
    // banking felt by the bike: lateral surface slope across the direction of travel
    const slope = T.slopeAt(p);
    const hdgRel = this.psi - Math.atan2(p.ty, p.tx);
    const bankAng = Math.atan(slope) * Math.cos(hdgRel);   // + raises the bike's left side

    const v = this.v;
    const vAbs = Math.abs(v);
    const gear = this.gearbox.gear;
    const ratio = overallRatio(gear);

    // ---------------------------------------------------------------- aero
    const q = 0.5 * SPECS.airDensity * v * v;
    const drag = q * SPECS.cdA * Math.sign(v);
    const down = q * SPECS.clA;

    // ---------------------------------------------------------------- lateral (lean / steer)
    const lateralAcc = this.v * this.psiDot;                 // + = towards the left
    // surface-frame lateral demand and normal acceleration on a banked road
    const aLatS = lateralAcc * Math.cos(bankAng) + G * Math.sin(bankAng);
    const gN = G * Math.cos(bankAng) - lateralAcc * Math.sin(bankAng) + down / M;
    const latUse = Math.abs(aLatS) / Math.max(0.1, mu * gN);
    this.usageLat = latUse;

    // lean request -> desired lean, limited by grip and ground clearance
    // lean the tyres can hold here (friction, banking, downforce), with a margin
    const tanGrip = 0.92 * mu * gN / G;
    this.gripLean = Math.atan(tanGrip) + bankAng * Math.sign(this.steerIn || 1) * -1;
    const leanMax = this.leanLimit(mu, vAbs);
    this.leanTarget = this.steerIn * leanMax;
    const blend = clamp((vAbs - 2.5) / 4, 0, 1);              // dynamic riding vs. walking pace

    let deltaCmd;
    if (blend > 0) {
      const wn = 5.2 - 1.6 * clamp((vAbs - 20) / 50, 0, 1);   // lean bandwidth (slower at high speed)
      const zeta = 0.95;
      const phiAccCmd = wn * wn * (this.leanTarget - this.phi) - 2 * zeta * wn * this.phiDot;
      // yaw rate that produces that lean acceleration (inverted pendulum)
      const psiDotCmd = (G * Math.sin(this.phi) - H_EFF * phiAccCmd) / (Math.max(vAbs, 0.5) * Math.cos(this.phi));
      const dynDelta = Math.atan(psiDotCmd * L * Math.cos(this.phi) / (Math.max(vAbs, 0.5) * COS_EPS));
      const lowDelta = this.steerIn * SPECS.steerLock * 0.85;
      deltaCmd = dynDelta * blend + lowDelta * (1 - blend);
    } else {
      deltaCmd = this.steerIn * SPECS.steerLock * 0.85;
    }
    deltaCmd = clamp(deltaCmd, -SPECS.steerLock, SPECS.steerLock);
    this.delta += clamp(deltaCmd - this.delta, -SPECS.steerRate * dt, SPECS.steerRate * dt);

    this.psiDot = v * Math.tan(this.delta) * COS_EPS / (L * Math.cos(this.phi));
    const aY = v * this.psiDot;
    if (blend > 0) {
      const phiAcc = (G * Math.sin(this.phi) - aY * Math.cos(this.phi)) / H_EFF - 0.6 * this.phiDot;
      this.phiDot += phiAcc * dt * blend + (1 - blend) * (Math.atan(aY / G) - this.phi) * 6 * dt - (1 - blend) * this.phiDot * 0.5;
    } else {
      // walking pace: rider balances with the feet, lean follows the turn
      this.phiDot = (Math.atan(aY / G) * 0.5 - this.phi) * 4;
    }
    this.phi += this.phiDot * dt;
    this.psi += this.psiDot * dt;

    // ---------------------------------------------------------------- engine & drive
    this.gearbox.update(dt);
    let thr = this.throttle;
    if (this.gearbox.cutTimer > 0) thr = 0;
    if (this.gearbox.blipTimer > 0) thr = Math.max(thr, 0.35);
    // wheelie control: trims throttle as the front lifts
    this.wcActive = false;
    if (this.aids.wheelie && this.pitch > 0.035) {
      const cut = clamp((this.pitch - 0.035) / 0.07, 0, 1);
      if (cut > 0.05 && thr > 0.2) this.wcActive = true;
      thr *= 1 - 0.85 * cut;
    }
    const wheelRpm = this.rearWheelRpm() * (1 + this.rearSpin);
    let crankTorque = this.engine.update(wheelRpm, ratio, thr, dt);
    if (this.gearbox.blipTimer > 0) crankTorque = Math.max(crankTorque, 0);
    let fDrive = crankTorque * ratio * SPECS.efficiency / SPECS.rRear;
    this.fDrive = fDrive;

    // ---------------------------------------------------------------- loads (static + transfer + aero)
    // longitudinal acceleration from the previous step is used for load transfer
    const transfer = M * this.ax * H_CG / L + drag * 0.70 / L;
    let nF = M * gN * A_CG / L - transfer + down * SPECS.downforceFrontShare;
    let nR = M * gN * B_CG / L + transfer + down * (1 - SPECS.downforceFrontShare);
    if (this.pitch > 0.002) { nR += nF; nF = 0; }            // wheelie: all load on the rear
    if (this.pitch < -0.002) { nF += nR; nR = 0; }           // stoppie: all load on the front
    nF = Math.max(0, nF); nR = Math.max(0, nR);
    this.nF = nF; this.nR = nR;
    const latFactor = Math.sqrt(Math.max(0, 1 - Math.min(1, latUse) ** 2));
    const availF = mu * nF * latFactor;
    const availR = mu * nR * latFactor;

    // ---------------------------------------------------------------- brakes
    const fbReq = this.brakeF * SPECS.frontBrakeMax * M * G;
    const rbReq = (this.brakeR + this.brakeF * SPECS.frontToRearLink) * SPECS.rearBrakeMax * M * G;
    let fb = fbReq, rb = rbReq;
    this.absActive = false;
    if (vAbs > 0.3) {
      if (this.aids.abs) {
        // cornering ABS: keep each tyre inside its friction circle; rear-lift mitigation
        const fLim = availF * 0.97;
        const liftLim = (M * G * B_CG / H_CG) * 0.92;      // deceleration force at which the rear lifts
        const lim = Math.min(fLim, liftLim);
        if (fb > lim) { fb = lim; this.absActive = this.brakeF > 0.05; }
        if (rb > availR * 0.95) { rb = availR * 0.95; this.absActive = this.absActive || this.brakeR > 0.05; }
      }
    } else { fb = Math.min(fb, M * G); rb = Math.min(rb, M * G); }

    // anti-hop (slipper) clutch: engine braking never exceeds 60 % of the rear grip
    if (fDrive < 0) fDrive = Math.max(fDrive, -0.6 * availR);

    // ---------------------------------------------------------------- traction (DTC)
    this.tcActive = false;
    const latOverR = fDrive > 0 ? fDrive / Math.max(1, availR) : 0;
    if (fDrive > availR) {
      if (this.aids.dtc) {
        fDrive = availR * 0.98;
        this.tcActive = this.throttle > 0.1;
        this.rearSpin += (0.06 - this.rearSpin) * Math.min(1, dt * 20);
      } else {
        // wheelspin: sliding friction only, rear steps out
        this.rearSpin = Math.min(1.2, this.rearSpin + (latOverR - 1) * dt * 6);
        fDrive = availR * 0.85;
      }
    } else {
      this.rearSpin = Math.max(0, this.rearSpin - dt * 3);
    }

    // ---------------------------------------------------------------- combined usage -> slides & crashes
    const uF = Math.hypot(latUse, nF > 1 ? fb / (mu * nF) : 0);
    const uR = Math.hypot(latUse, nR > 1 ? Math.max(rb, Math.abs(fDrive)) / (mu * nR) : 0);
    this.usageF = uF; this.usageR = uR;
    // an over-used rear tyre only throws the rider off when the bike is leaned
    const leanRisk = clamp((Math.abs(this.phi) - 0.15) / 0.45, 0, 1);
    let excess = Math.max(0, uF - 1) * 2.2 + Math.max(0, uR - 1) * 0.9 * leanRisk
      + (this.rearSpin > 0.25 ? this.rearSpin * leanRisk * 1.5 : 0);
    if (excess > 0) this.slide += excess * dt * 6; else this.slide = Math.max(0, this.slide - dt * 2);
    if (fbReq > availF * 1.02 && !this.aids.abs && vAbs > 3) {
      // locked front wheel: sliding friction, front tucks if leaned
      fb = mu * nF * 0.8;
      if (Math.abs(this.phi) > 0.12) this.slide += dt * 8;
    }
    if (rbReq > availR * 1.02 && !this.aids.abs && vAbs > 3) rb = mu * nR * 0.75;
    if (this.slide > 1) return this._crash(Math.max(0, uF - 1) >= Math.max(0, uR - 1) ? 'Caída: pérdida de agarre delantero' : 'Caída: pérdida de agarre trasero');
    if (Math.abs(this.phi) > SPECS.crashLean) return this._crash('Caída: inclinación excesiva');

    // ---------------------------------------------------------------- longitudinal
    const roll = crr * (nF + nR) * Math.sign(v);
    const gradeF = M * G * grade;
    const brakeForce = (fb + rb) * (vAbs > 0.05 ? Math.sign(v) : 0);
    const mEff = M + (SPECS.wheelInertia[0] / SPECS.rFront ** 2 + SPECS.wheelInertia[1] / SPECS.rRear ** 2)
      + (this.engine.clutchSlip < 0.5 ? SPECS.crankInertia * (ratio / SPECS.rRear) ** 2 : 0);
    let fx = fDrive - drag - roll - gradeF - brakeForce;
    let acc = fx / mEff;
    let newV = v + acc * dt;
    // brakes / rolling resistance cannot reverse the motion
    if (v > 0 && newV < 0 && fDrive <= 0) newV = 0;
    if (v <= 0 && fDrive <= 0 && Math.abs(gradeF) < (fb + rb + Math.abs(roll) + 50)) { newV = Math.max(0, newV); if (v === 0) newV = 0; }
    acc = (newV - v) / dt;
    this.v = Math.max(newV, -1);
    this.ax += (acc - this.ax) * Math.min(1, dt * 25);
    this.ay = aY;

    // ---------------------------------------------------------------- pitch (wheelie / stoppie)
    this._pitchStep(fDrive - drag * 0.6, fb, dt);
    if (this.pitch > 1.15) return this._crash('Caída: wheelie excesivo');
    if (this.pitch < -0.75) return this._crash('Caída: stoppie excesivo');

    // ---------------------------------------------------------------- suspension (visual + feel)
    this._suspension(nF, nR, dt, surf);

    // ---------------------------------------------------------------- integrate position
    const vx = this.v * Math.cos(this.psi), vy = this.v * Math.sin(this.psi);
    const nx = this.x + vx * dt, ny = this.y + vy * dt;
    this.distance += Math.abs(this.v) * dt;
    this.x = nx; this.y = ny;
    this._collide(p);
    const p2 = T.project(this.x, this.y, this.hint);
    this.hint = p2.idx; this.proj = p2;
    this.z = T.heightAt(p2);

    // wheel rotation
    this.wheelAngF += this.v / SPECS.rFront * dt * (this.pitch < -0.01 || fbReq > availF * 1.02 && !this.aids.abs ? 0 : 1);
    this.wheelAngR += this.v / SPECS.rRear * dt * (1 + this.rearSpin);
  }

  _pitchStep(fLong, fBrakeFront, dt) {
    // moment about the rear contact patch (wheelie) or the front one (stoppie)
    const th = this.pitch;
    let acc = 0;
    if (th >= 0) {
      const lx = A_CG * Math.cos(th) - H_CG * Math.sin(th);
      const hz = A_CG * Math.sin(th) + H_CG * Math.cos(th);
      const tq = fLong * hz - M * G * lx;
      acc = tq / I_PITCH_R;
      if (th <= 0 && acc < 0 && this.pitchDot <= 0) { this.pitch = 0; this.pitchDot = 0; acc = 0; }
    }
    if (th < 0 || (th === 0 && acc === 0)) {
      const a = -th;
      const lx = B_CG * Math.cos(a) - H_CG * Math.sin(a);
      const hz = B_CG * Math.sin(a) + H_CG * Math.cos(a);
      const tq = fBrakeFront * hz - M * G * lx;            // nose-down moment
      const accN = tq / I_PITCH_F;
      if (th === 0 && accN <= 0) { acc = 0; }
      else acc = -accN;
    }
    this.pitchDot += acc * dt;
    this.pitchDot *= 1 - 1.2 * dt;
    this.pitch += this.pitchDot * dt;
    if ((th > 0 && this.pitch <= 0) || (th < 0 && this.pitch >= 0)) {
      // touchdown: small bounce absorbed by the suspension
      const hit = Math.abs(this.pitchDot);
      if (th > 0) this.susFv += hit * 0.35; else this.susRv += hit * 0.35;
      this.pitch = 0; this.pitchDot = 0;
    }
  }

  _suspension(nF, nR, dt, surf) {
    const kF = (M * G * A_CG / L) / SPECS.staticSag;         // linear rate giving the static sag
    const kR = (M * G * B_CG / L) / SPECS.staticSag;
    const mUnsF = 40, mUnsR = 55;                             // effective sprung mass per end [est]
    const cF = 2 * SPECS.suspDamping * Math.sqrt(kF * mUnsF);
    const cR = 2 * SPECS.suspDamping * Math.sqrt(kR * mUnsR);
    const bump = (surf === 'gravel' ? 0.012 : surf === 'grass' ? 0.008 : surf === 'kerb' ? 0.004 : 0.0004);
    const n1 = Math.sin(this.distance * 7.3) * Math.sin(this.distance * 2.1 + 1.3);
    const n2 = Math.sin(this.distance * 6.1 + 0.7) * Math.sin(this.distance * 1.7);
    const roadF = bump * n1 * Math.min(1, Math.abs(this.v) / 5);
    const roadR = bump * n2 * Math.min(1, Math.abs(this.v) / 5);
    const tgtF = (nF - M * G * A_CG / L) / kF;               // compression relative to static
    const tgtR = (nR - M * G * B_CG / L) / kR;
    const aF = (kF * (tgtF + roadF - this.susF) - cF * this.susFv) / mUnsF;
    const aR = (kR * (tgtR + roadR - this.susR) - cR * this.susRv) / mUnsR;
    this.susFv += aF * dt; this.susRv += aR * dt;
    this.susF += this.susFv * dt; this.susR += this.susRv * dt;
    const sagF = SPECS.staticSag, sagR = SPECS.staticSag;
    this.susF = clamp(this.susF, -sagF, SPECS.frontTravel - sagF);
    this.susR = clamp(this.susR, -sagR, SPECS.rearTravel - sagR);
  }

  _collide(pPrev) {
    const T = this.track;
    const p = T.project(this.x, this.y, this.hint);
    const [dR, dL] = T.barriers(p);
    const margin = 0.55;
    let normal = null, over = 0;
    if (p.d > dL - margin) { normal = [-p.nx, -p.ny]; over = p.d - (dL - margin); }
    else if (p.d < dR + margin) { normal = [p.nx, p.ny]; over = (dR + margin) - p.d; }
    // pit wall and pit building along the main straight
    if (!normal && T.isMainStraight(p)) {
      const x = this.x, pit = T.pit;
      const wall = pit.wall_y, half = 0.225 + margin;
      const prevD = pPrev.d;
      if (x > pit.x0 && x < pit.x1) {
        if (prevD <= wall && p.d > wall - half) { normal = [0, -1]; over = p.d - (wall - half); }
        else if (prevD > wall && p.d < wall + half) { normal = [0, 1]; over = (wall + half) - p.d; }
      }
      const front = pit.y_center + pit.width / 2 + 0.5;       // garages / tower front face
      if (!normal && x > -185 && x < 225 && p.d > front - margin) { normal = [0, -1]; over = p.d - (front - margin); }
    }
    if (!normal) return;
    // velocity decomposition
    const vx = this.v * Math.cos(this.psi), vy = this.v * Math.sin(this.psi);
    const vn = vx * normal[0] + vy * normal[1];               // < 0 = moving into the barrier
    this.x += normal[0] * over; this.y += normal[1] * over;
    if (vn < 0) {
      const impact = -vn;
      this.collision = { speed: impact, time: this.time };
      if (impact > 6) return this._crash('Impacto contra la barrera');
      const e = 0.25;
      const nvx = vx - (1 + e) * vn * normal[0], nvy = vy - (1 + e) * vn * normal[1];
      const sp = Math.hypot(nvx, nvy) * 0.85;
      const newPsi = Math.atan2(nvy, nvx);
      // keep facing roughly forward: deflect heading, scrub speed
      const dpsi = Math.atan2(Math.sin(newPsi - this.psi), Math.cos(newPsi - this.psi));
      this.psi += clamp(dpsi, -0.6, 0.6);
      this.v = sp * Math.cos(dpsi);
      this.phiDot *= 0.3;
    }
  }

  _crash(reason) {
    this.crashed = true;
    this.crashReason = reason;
    this.crashTime = 0;
    this.crashSpin = (Math.random() - 0.5) * 3;
    this.crashRoll = Math.sign(this.phi || (Math.random() - 0.5)) * 1;
    this.throttle = 0;
    this.engine.rpm = SPECS.idleRpm;
  }

  _crashStep(dt) {
    const T = this.track;
    this.crashTime += dt;
    const p = T.project(this.x, this.y, this.hint);
    this.hint = p.idx; this.proj = p;
    const surf = T.surface(p);
    this.surface = surf;
    const decel = (surf === 'gravel' ? 7.5 : surf === 'grass' ? 5 : 4.2);
    this.v = Math.max(0, this.v - decel * dt);
    this.x += this.v * Math.cos(this.psi) * dt;
    this.y += this.v * Math.sin(this.psi) * dt;
    this._collide(p);
    this.psi += this.crashSpin * dt * Math.min(1, this.v / 10);
    this.phi += (this.crashRoll * 1.45 - this.phi) * Math.min(1, dt * 6);
    this.pitch *= 1 - dt * 4;
    const p2 = T.project(this.x, this.y, this.hint);
    this.z = T.heightAt(p2);
    this.engine.rpm += (SPECS.idleRpm - this.engine.rpm) * dt * 3;
    this.ax = 0; this.ay = 0;
  }

  /** Compact state for HUD, cameras and audio. */
  telemetry() {
    return {
      speedKmh: Math.abs(this.v) * 3.6,
      rpm: this.engine.rpm,
      gear: this.gearbox.gear,
      throttle: this.throttle, brakeF: this.brakeF, brakeR: this.brakeR,
      leanDeg: this.phi * 180 / Math.PI,
      steerDeg: this.delta * 180 / Math.PI,
      pitchDeg: this.pitch * 180 / Math.PI,
      axG: this.ax / G, ayG: this.ay / G,
      abs: this.absActive, dtc: this.tcActive, wheelie: this.wcActive,
      limiter: this.engine.limiter,
      surface: this.surface,
      crashed: this.crashed,
      nF: this.nF, nR: this.nR,
      usageF: this.usageF, usageR: this.usageR,
    };
  }
}
