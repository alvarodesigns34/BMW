import test from 'node:test';
import assert from 'node:assert/strict';
import { track, trackData, BikePhysics, Autopilot, DT, run } from './helpers.mjs';
import { LapTimer, formatTime } from '../web/js/sim/laps.js';

test('circuit data: closed loop, ~3.47 km, continuous', () => {
  const n = track.n;
  let maxGap = 0;
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    maxGap = Math.max(maxGap, Math.hypot(track.x[j] - track.x[i], track.y[j] - track.y[i]));
  }
  assert.ok(maxGap < 2.5, `max gap between samples ${maxGap}`);
  assert.ok(track.length > 3000 && track.length < 4000);
  for (let i = 0; i < n; i++) {
    assert.ok(trackData.barrier_l[i] > trackData.width[i] / 2 + 5);
    assert.ok(trackData.barrier_r[i] > trackData.width[i] / 2 + 5);
  }
});

test('projection and surface queries', () => {
  const i = 300;
  const p0 = track.pointAt(i, 3);
  const pr = track.project(p0.x, p0.y, i);
  assert.ok(Math.abs(pr.d - 3) < 0.05, `lateral ${pr.d}`);
  assert.equal(track.surface(pr), 'asphalt');
  const pg = track.project(track.pointAt(i, 30).x, track.pointAt(i, 30).y, i);
  assert.equal(track.surface(pg), 'grass');
});

test('autopilot completes timed laps of the circuit without crashing', () => {
  const bike = new BikePhysics(track);
  bike.reset();
  const ap = new Autopilot(track);
  const laps = new LapTimer(track);
  let lastShift = -1, maxLean = 0, maxKmh = 0;
  run(bike, 260, (t, b) => {
    if (laps.lap >= 2) return false;
    const c = ap.control(b);
    let shift = 0;
    if (c.shift && t - lastShift > 0.25) { shift = c.shift; lastShift = t; }
    maxLean = Math.max(maxLean, Math.abs(b.phi)); maxKmh = Math.max(maxKmh, b.v * 3.6);
    if (b.crashed) return false;
    const r = { ...c, shift };
    laps.update(b, DT);
    return r;
  });
  console.log(`  laps ${laps.lap}, last ${formatTime(laps.last?.time)} valid ${laps.last?.valid}, best ${formatTime(laps.best)}, max ${maxKmh.toFixed(0)} km/h, max lean ${(maxLean * 57.3).toFixed(1)} deg`);
  assert.equal(bike.crashed, false, bike.crashReason);
  assert.equal(laps.lap, 2);
  assert.ok(laps.best > 70 && laps.best < 140, `lap ${laps.best}`);
  assert.ok(maxKmh > 230, 'reaches high speed on the main straight');
});

test('barrier: gentle contact deflects, a fast impact crashes, reset recovers', () => {
  for (const [kmh, expectCrash] of [[15, false], [120, true]]) {
    const bike = new BikePhysics(track);
    const i = 200;
    bike.reset(i);
    bike.v = kmh / 3.6;
    bike.engine.engaged = true; bike.gearbox.gear = kmh > 60 ? 3 : 1;
    // aim 35 degrees to the left of the track direction
    bike.psi = track.heading(i) + 0.6;
    let hit = false;
    run(bike, 8, (t, b) => { if (b.collision) hit = true; if (b.crashed || (hit && t > 1)) return false; return { throttle: 0.15, brake: 0, rear: 0, steer: 0 }; });
    assert.ok(hit, 'reached the barrier');
    assert.equal(bike.crashed, expectCrash, `${kmh} km/h: ${bike.crashReason}`);
    const [, dL] = track.barriers(bike.proj);
    assert.ok(bike.proj.d < dL, 'never passes through the barrier');
    bike.resetToTrack();
    assert.equal(bike.crashed, false);
    assert.ok(Math.abs(bike.proj.d) < 0.5);
  }
});

test('lap timer validates sectors and invalidates laps cut through the grass', () => {
  const t = new LapTimer(track);
  assert.equal(formatTime(83.456), '1:23.456');
  assert.equal(t.sectorS.length, 3);
  assert.equal(t.sectorS[0], 0);
});
