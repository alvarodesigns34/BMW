// BMW M 1000 RR (MY2025) parameters used by the simulation.
//
// [BMW]  published BMW Motorrad technical data (see docs/REFERENCE.md)
// [calc] derived from published data
// [est]  engineering estimate, calibrated against published performance
//        (top speed, gearing); BMW publishes no figure for these.

export const SPECS = Object.freeze({
  // ---------------------------------------------------------------- mass & geometry
  massBike: 194,            // kg, DIN unladen, 90% fuel  [BMW ~194 kg]
  massRider: 75,            // kg, rider with leathers     [est]
  wheelbase: 1.457,         // m  [BMW]
  rake: 23.9 * Math.PI / 180, // rad from vertical (steering head angle 66.1 deg) [BMW]
  trail: 0.0998,            // m  [BMW]
  cgFromRear: 0.70,         // m, CoG ahead of rear axle (48 % front load, bike + tucked rider) [est]
  cgHeight: 0.62,           // m, combined CoG height [est]
  rollInertiaFactor: 1.25,  // effective pendulum length factor (I_xx about contact line / m h^2) [est]
  rFront: 0.2999,           // m, 120/70 ZR17 [calc]
  rRear: 0.3259,            // m, 200/55 ZR17 [calc]

  // ---------------------------------------------------------------- engine
  // 999 cc inline-four, bore x stroke 80 x 49.7 mm [BMW]
  displacement: 999,
  peakPowerKW: 156,         // kW at 14,500 rpm (212 hp, BMW NZ/EU data; UK lists 160 kW) [BMW]
  peakPowerRpm: 14500,
  peakTorqueNm: 113,        // Nm at 11,000 rpm [BMW]
  peakTorqueRpm: 11000,
  idleRpm: 1250,
  redline: 15100,           // rpm, limiter [BMW: max. engine speed]
  // torque curve (rpm, Nm), shaped through the published peak torque and peak power points
  torqueCurve: [
    [1000, 38], [3000, 62], [5000, 78], [7000, 92], [8500, 101], [9500, 107], [11000, 113],
    [12500, 110.5], [13500, 106.5], [14500, 102.7], [15100, 96], [15600, 60],
  ],
  engineBrakeNm: 26,        // closed-throttle drag at high rpm (BMW engine-brake control) [est]
  crankInertia: 0.035,      // kg m^2, crank + clutch + gearbox reflected to the crank [est]
  wheelInertia: [0.45, 0.80], // kg m^2 front / rear wheel incl. discs and sprocket [est]

  // ---------------------------------------------------------------- transmission [BMW]
  primary: 1.652,
  gears: [2.647, 2.091, 1.727, 1.500, 1.360, 1.261],
  final: 46 / 17,           // 2.706, chain 17/46
  efficiency: 0.92,         // [est] primary + gearbox + chain
  shiftCutTime: 0.055,      // s, Shift Assistant Pro torque interruption [est]

  // ---------------------------------------------------------------- aero
  airDensity: 1.2,
  cdA: 0.35,                // m^2 with tucked rider, calibrated to the 314 km/h top speed [est]
  // M Winglets: 30 kg (66.1 lb) downforce at 300 km/h [BMW press data] -> ClA = 0.0706 m^2
  clA: 0.0706,
  downforceFrontShare: 0.75,

  // ---------------------------------------------------------------- tyres / surfaces
  mu: {                     // peak friction coefficient by surface [est]
    asphalt: 1.35, kerb: 1.15, runoff: 1.10, pitlane: 1.20, gravel: 0.45, grass: 0.55,
  },
  rolling: {                // rolling resistance coefficient [est]
    asphalt: 0.014, kerb: 0.02, runoff: 0.016, pitlane: 0.015, gravel: 0.30, grass: 0.09,
  },
  maxLean: 58 * Math.PI / 180,      // fairing / peg ground-clearance contact begins [est]
  crashLean: 64 * Math.PI / 180,

  // ---------------------------------------------------------------- brakes
  frontBrakeMax: 1.45,      // x m g achievable force at full lever (M brakes, twin 320 mm) [est]
  rearBrakeMax: 0.55,       // x m g [est]
  frontToRearLink: 0.12,    // partial-integral share of the hand lever on the rear [est]

  // ---------------------------------------------------------------- suspension
  frontTravel: 0.120,       // m [BMW 2021 data]
  rearTravel: 0.117,        // m [BMW 2021 data]
  staticSag: 0.032,         // m [est]
  suspDamping: 0.55,        // damping ratio [est]

  // ---------------------------------------------------------------- steering
  steerLock: 28 * Math.PI / 180,  // [est]
  steerRate: 3.0,           // rad/s maximum rider steering rate [est]
});

export const TOTAL_MASS = SPECS.massBike + SPECS.massRider;
export const G = 9.81;

export function overallRatio(gear) {
  if (gear < 1) return 0;
  return SPECS.primary * SPECS.gears[gear - 1] * SPECS.final;
}
