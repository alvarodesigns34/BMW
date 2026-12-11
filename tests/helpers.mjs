import { readFileSync } from 'node:fs';
import { Track } from '../web/js/sim/track.js';
import { BikePhysics, DT } from '../web/js/sim/physics.js';
import { Autopilot } from '../web/js/sim/autopilot.js';

export const trackData = JSON.parse(readFileSync(new URL('../web/assets/track.json', import.meta.url)));
export const track = new Track(trackData);

/** Straight-line test strip: a closed 40 km rectangle-free loop (huge circle). */
export function straightTrack() {
  const R = 40000, n = 20000;
  const d = { name: 'strip', length: 2 * Math.PI * R, step: 2 * Math.PI * R / n, x: [], y: [], z: [], width: [], bank: [],
    curv: [], kerb: [], gravel: [], barrier_l: [], barrier_r: [], runoff: 14, start_index: 10,
    pit: { y_center: 1e6, x0: 1e9, x1: 1e9 + 1, width: 10, wall_y: 1e6 }, sectors: [0, 5000, 10000] };
  for (let i = 0; i < n; i++) {
    const a = i / n * 2 * Math.PI;
    d.x.push(R * Math.sin(a)); d.y.push(R - R * Math.cos(a)); d.z.push(0);
    d.width.push(600); d.bank.push(0); d.curv.push(1 / R); d.kerb.push(0); d.gravel.push(0);
    d.barrier_l.push(900); d.barrier_r.push(900);
  }
  return new Track(d);
}

export { BikePhysics, DT, Autopilot };

export function run(bike, seconds, inputFn) {
  const steps = Math.round(seconds / DT);
  for (let k = 0; k < steps; k++) {
    const t = k * DT;
    const inp = inputFn(t, bike);
    if (inp === false) return t;
    if (inp.shift > 0) bike.shiftUp();
    if (inp.shift < 0) bike.shiftDown();
    bike.step(inp);
  }
  return seconds;
}

/** Simple rider: full throttle, shift at 14,800 rpm, keep the bike straight via the autopilot. */
export function dragRace(track, untilKmh = 400, maxTime = 60) {
  const bike = new BikePhysics(track);
  bike.reset(track.startIndex);
  const ap = new Autopilot(track);
  let lastShift = -1;
  const marks = {};
  const t = run(bike, maxTime, (t, b) => {
    const c = ap.control(b);
    const kmh = b.v * 3.6;
    for (const m of [100, 200, 300]) if (kmh >= m && marks[m] == null) marks[m] = t;
    if (kmh >= untilKmh) return false;
    let shift = 0;
    if (b.engine.rpm > 14800 && t - lastShift > 0.3) { shift = 1; lastShift = t; }
    return { throttle: 1, brake: 0, rear: 0, steer: c.steer, shift };
  });
  return { bike, t, marks };
}
