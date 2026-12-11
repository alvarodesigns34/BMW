import test from 'node:test';
import assert from 'node:assert/strict';
import { SPECS, overallRatio } from '../web/js/sim/specs.js';
import { fullTorque, powerKW } from '../web/js/sim/engine.js';
import { straightTrack, track, BikePhysics, Autopilot, DT, run, dragRace } from './helpers.mjs';

test('engine curve passes through the published peak torque and power', () => {
  assert.ok(Math.abs(fullTorque(11000) - 113) < 0.5, 'peak torque 113 Nm @ 11,000');
  const p = powerKW(14500);
  assert.ok(Math.abs(p - 156) < 2, `power at 14,500 rpm = ${p.toFixed(1)} kW`);
  let maxT = 0, maxRpm = 0;
  for (let r = 3000; r <= 15100; r += 50) if (fullTorque(r) > maxT) { maxT = fullTorque(r); maxRpm = r; }
  assert.ok(Math.abs(maxRpm - 11000) <= 300, `torque peak at ${maxRpm}`);
});

test('gearing: first gear tops out near 157 km/h at the limiter', () => {
  const v = SPECS.redline / overallRatio(1) / 60 * 2 * Math.PI * SPECS.rRear * 3.6;
  assert.ok(v > 150 && v < 165, `1st gear max ${v.toFixed(1)} km/h`);
});

test('top speed in 6th within 300-318 km/h (BMW: 314 km/h)', () => {
  const T = straightTrack();
  const { bike } = dragRace(T, 400, 90);
  const kmh = bike.v * 3.6;
  console.log(`  top speed ${kmh.toFixed(1)} km/h, gear ${bike.gearbox.gear}, rpm ${bike.engine.rpm.toFixed(0)}`);
  assert.ok(kmh > 300 && kmh < 318, `top speed ${kmh.toFixed(1)}`);
  assert.equal(bike.gearbox.gear, 6);
  assert.equal(bike.crashed, false);
});

test('0-100 km/h around 3 s and 0-200 under 7 s (wheelie control on)', () => {
  const T = straightTrack();
  const { marks, bike } = dragRace(T, 210, 20);
  console.log(`  0-100 ${marks[100].toFixed(2)} s, 0-200 ${marks[200].toFixed(2)} s`);
  assert.ok(marks[100] > 2.6 && marks[100] < 3.6, `0-100 in ${marks[100]}`);
  assert.ok(marks[200] < 7.5, `0-200 in ${marks[200]}`);
  assert.equal(bike.crashed, false);
});

test('braking 100-0 km/h with ABS: 33-45 m, no crash', () => {
  const T = straightTrack();
  const { bike } = dragRace(T, 100, 20);
  const ap = new Autopilot(T);
  const d0 = bike.distance;
  run(bike, 10, (t, b) => (b.v <= 0.01 ? false : { throttle: 0, brake: 1, rear: 0.5, steer: ap.control(b).steer }));
  const dist = bike.distance - d0;
  console.log(`  100-0 in ${dist.toFixed(1)} m`);
  assert.ok(dist > 30 && dist < 46, `stopping distance ${dist}`);
  assert.equal(bike.crashed, false);
});

test('steady cornering: lean matches atan(v^2 / (g R)) and counter-steer appears', () => {
  const T = straightTrack();
  const bike = new BikePhysics(T);
  bike.reset(T.startIndex);
  const ap = new Autopilot(T);
  // accelerate to ~90 km/h in 3rd
  let lastShift = -1;
  run(bike, 15, (t, b) => {
    if (b.v * 3.6 > 90) return false;
    let shift = 0;
    if (b.engine.rpm > 11000 && b.gearbox.gear < 3 && t - lastShift > 0.3) { shift = 1; lastShift = t; }
    return { throttle: 0.8, brake: 0, rear: 0, steer: ap.control(b).steer, shift };
  });
  // hold speed, request a left lean: the first handlebar input must be to the right (negative)
  let minDelta = 0, maxDelta = 0;
  run(bike, 0.12, (t, b) => { minDelta = Math.min(minDelta, b.delta); return { throttle: 0.3, brake: 0, rear: 0, steer: 0.6 }; });
  assert.ok(minDelta < -0.002, `counter-steer, min delta ${minDelta}`);
  run(bike, 4, (t, b) => { maxDelta = Math.max(maxDelta, b.delta); return { throttle: 0.33, brake: 0, rear: 0, steer: 0.6 }; });
  const R = bike.v / bike.psiDot;
  const leanTheory = Math.atan(bike.v * bike.v / (9.81 * R));
  console.log(`  v ${(bike.v * 3.6).toFixed(0)} km/h R ${R.toFixed(1)} m lean ${(bike.phi * 57.3).toFixed(1)} deg theory ${(leanTheory * 57.3).toFixed(1)}`);
  assert.ok(Math.abs(bike.phi - leanTheory) < 0.04);
  assert.ok(maxDelta > 0, 'steady state steer into the turn');
  assert.equal(bike.crashed, false);
});

test('wheelie control limits the wheelie; without it a full-throttle 1st gear launch loops', () => {
  const T = straightTrack();
  for (const wc of [true, false]) {
    const bike = new BikePhysics(T);
    bike.reset(T.startIndex);
    bike.aids.wheelie = wc;
    let maxPitch = 0;
    run(bike, 4, (t, b) => { maxPitch = Math.max(maxPitch, b.pitch); if (b.crashed) return false; return { throttle: 1, brake: 0, rear: 0, steer: 0 }; });
    console.log(`  wheelie control ${wc}: max pitch ${(maxPitch * 57.3).toFixed(1)} deg crashed ${bike.crashed}`);
    if (wc) { assert.ok(maxPitch < 0.25); assert.equal(bike.crashed, false); }
    else assert.ok(maxPitch > 0.3);
  }
});

test('grabbing the front brake while leaned without ABS causes a crash; with ABS it does not', () => {
  for (const abs of [true, false]) {
    const T = straightTrack();
    const bike = new BikePhysics(T);
    bike.reset(T.startIndex);
    bike.aids.abs = abs;
    let lastShift = -1;
    run(bike, 15, (t, b) => {
      if (b.v * 3.6 > 100) return false;
      let shift = 0;
      if (b.engine.rpm > 12000 && t - lastShift > 0.3) { shift = 1; lastShift = t; }
      return { throttle: 0.9, brake: 0, rear: 0, steer: 0, shift };
    });
    run(bike, 3, () => ({ throttle: 0.35, brake: 0, rear: 0, steer: 0.9 }));
    run(bike, 3, (t, b) => (b.crashed || b.v < 0.1 ? false : { throttle: 0, brake: 1, rear: 0, steer: 0.9 }));
    console.log(`  ABS ${abs}: crashed ${bike.crashed} (${bike.crashReason})`);
    assert.equal(bike.crashed, !abs);
  }
});

test('reset puts the bike back on the track, stationary and upright', () => {
  const bike = new BikePhysics(track);
  bike.x += 30; bike.v = 20; bike.phi = 0.5; bike.crashed = true;
  bike.resetToTrack();
  assert.equal(bike.v, 0); assert.equal(bike.phi, 0); assert.equal(bike.crashed, false);
  assert.ok(Math.abs(bike.proj.d) < 0.5);
});
