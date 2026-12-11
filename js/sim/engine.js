// Engine torque model and sequential gearbox with quickshifter / auto-blipper.
import { SPECS, overallRatio } from './specs.js';

const curve = SPECS.torqueCurve;

/** Full-throttle torque (Nm) at rpm, monotone cubic interpolation of the curve. */
export function fullTorque(rpm) {
  if (rpm <= curve[0][0]) return curve[0][1] * Math.max(0, rpm / curve[0][0]);
  if (rpm >= curve[curve.length - 1][0]) return 0;
  let i = 0;
  while (curve[i + 1][0] < rpm) i++;
  const [x0, y0] = curve[i];
  const [x1, y1] = curve[i + 1];
  const t = (rpm - x0) / (x1 - x0);
  const s = t * t * (3 - 2 * t);
  return y0 + (y1 - y0) * (0.5 * t + 0.5 * s);
}

export function powerKW(rpm, throttle = 1) {
  return fullTorque(rpm) * throttle * rpm * 2 * Math.PI / 60 / 1000;
}

export class Gearbox {
  constructor() {
    this.gear = 1;
    this.cutTimer = 0;      // torque interruption during an up-shift
    this.blipTimer = 0;     // throttle blip during a down-shift
    this.lastShift = '';
  }

  ratio() { return overallRatio(this.gear); }
  ratioOf(g) { return overallRatio(g); }

  /** Attempt a shift; returns true if accepted. wheelRpmPerRatio = wheel rpm. */
  shift(dir, wheelRpm) {
    const target = this.gear + dir;
    if (target < 1 || target > SPECS.gears.length) { this.lastShift = 'limit'; return false; }
    if (dir < 0) {
      // ECU refuses a down-shift that would over-rev the engine
      const newRpm = wheelRpm * overallRatio(target);
      if (newRpm > SPECS.redline + 300) { this.lastShift = 'denied'; return false; }
      this.blipTimer = 0.09;
    } else {
      this.cutTimer = SPECS.shiftCutTime;
    }
    this.gear = target;
    this.lastShift = dir > 0 ? 'up' : 'down';
    return true;
  }

  update(dt) {
    this.cutTimer = Math.max(0, this.cutTimer - dt);
    this.blipTimer = Math.max(0, this.blipTimer - dt);
  }
}

/**
 * Engine state: computes rpm from road speed through the clutch and the
 * crankshaft torque delivered for a throttle position.
 */
export class Engine {
  constructor() {
    this.rpm = SPECS.idleRpm;
    this.limiter = false;
    this.clutchSlip = 0;
    this.engaged = false;
  }

  /**
   * @param {number} wheelRpm rear wheel rpm
   * @param {number} ratio overall ratio of the selected gear
   * @param {number} throttle 0..1 (after electronic aids)
   * @param {number} dt
   * @returns crankshaft torque (Nm) transmitted to the gearbox
   */
  update(wheelRpm, ratio, throttle, dt) {
    const locked = wheelRpm * ratio;
    // automatic launch clutch (the real bike uses a conventional clutch; the
    // game handles it for the player): slips until the locked rpm reaches the
    // launch rpm, disengages below ~1,800 rpm to avoid stalling.
    const launchRpm = SPECS.idleRpm + 600 + throttle * 6200;
    if (this.engaged && locked < 1800) this.engaged = false;
    if (!this.engaged && locked >= Math.max(2200, launchRpm * 0.97)) this.engaged = true;
    let rpm;
    if (this.engaged) {
      rpm = Math.max(locked, SPECS.idleRpm * 0.9);
      this.clutchSlip = 0;
    } else {
      // slipping: engine speed follows the launch rpm, clutch progressively bites
      const target = Math.max(locked, launchRpm);
      rpm = this.rpm + (target - this.rpm) * Math.min(1, dt * 10);
      this.clutchSlip = 1 - Math.min(1, locked / Math.max(rpm, 1));
    }
    this.rpm = rpm;
    this.limiter = rpm >= SPECS.redline;
    let torque = fullTorque(rpm) * throttle;
    if (this.limiter) torque = Math.min(torque, 0);
    // closed-throttle engine braking, proportional to rpm
    const drag = SPECS.engineBrakeNm * (1 - throttle) * Math.min(1, Math.max(0, (rpm - 1500) / 12000));
    if (!this.engaged) return throttle > 0.02 ? torque : 0;   // no engine braking through an open clutch
    return torque - drag;
  }
}
