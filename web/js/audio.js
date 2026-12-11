// Procedural audio (WebAudio): inline-four engine, intake, wind, tyres,
// gear-shift and impact sounds. No recorded samples are used.
//
// Inline-four, four-stroke: 2 firing pulses per crank revolution, so the
// fundamental is rpm / 60 * 2 Hz (e.g. 14,500 rpm -> 483 Hz).

export class EngineAudio {
  constructor() {
    this.ctx = null;
    this.volume = 0.6;
    this.muted = false;
  }

  /** Must be called from a user gesture. */
  start() {
    if (this.ctx) { this.ctx.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    const ctx = this.ctx = new AC();
    this.master = ctx.createGain();
    this.master.gain.value = this.volume;
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -14; comp.ratio.value = 4;
    this.master.connect(comp).connect(ctx.destination);

    // engine: harmonic stack shaped by a waveshaper and a throttle-dependent low-pass
    this.engBus = ctx.createGain(); this.engBus.gain.value = 0.0;
    const shaper = ctx.createWaveShaper();
    shaper.curve = makeDrive(2.2);
    this.engFilter = ctx.createBiquadFilter();
    this.engFilter.type = 'lowpass'; this.engFilter.Q.value = 1.4; this.engFilter.frequency.value = 900;
    this.engBus.connect(shaper).connect(this.engFilter).connect(this.master);
    this.oscs = [];
    const parts = [
      { type: 'sawtooth', mult: 1, gain: 0.55 },
      { type: 'square', mult: 0.5, gain: 0.22 },     // crank-order rumble
      { type: 'sawtooth', mult: 2, gain: 0.22 },
      { type: 'triangle', mult: 3, gain: 0.12 },
      { type: 'sine', mult: 0.25, gain: 0.25 },      // cam-order thump
    ];
    for (const p of parts) {
      const o = ctx.createOscillator(); o.type = p.type;
      const g = ctx.createGain(); g.gain.value = p.gain;
      o.connect(g).connect(this.engBus); o.start();
      this.oscs.push({ o, mult: p.mult, g });
    }
    // firing roughness: amplitude modulation from noise
    const noise = this.noiseBuffer(2);
    // intake / airbox roar: band-passed noise following rpm
    this.intake = this.noiseSource(noise);
    this.intakeF = ctx.createBiquadFilter(); this.intakeF.type = 'bandpass'; this.intakeF.Q.value = 2.5;
    this.intakeG = ctx.createGain(); this.intakeG.gain.value = 0;
    this.intake.connect(this.intakeF).connect(this.intakeG).connect(this.master);
    // wind
    this.wind = this.noiseSource(noise);
    this.windF = ctx.createBiquadFilter(); this.windF.type = 'lowpass'; this.windF.frequency.value = 600;
    this.windG = ctx.createGain(); this.windG.gain.value = 0;
    this.wind.connect(this.windF).connect(this.windG).connect(this.master);
    // tyre scrub / skid
    this.tyre = this.noiseSource(noise);
    this.tyreF = ctx.createBiquadFilter(); this.tyreF.type = 'bandpass'; this.tyreF.frequency.value = 1300; this.tyreF.Q.value = 6;
    this.tyreG = ctx.createGain(); this.tyreG.gain.value = 0;
    this.tyre.connect(this.tyreF).connect(this.tyreG).connect(this.master);
    // surface rumble (gravel / grass / kerbs)
    this.rumble = this.noiseSource(noise);
    this.rumbleF = ctx.createBiquadFilter(); this.rumbleF.type = 'lowpass'; this.rumbleF.frequency.value = 220;
    this.rumbleG = ctx.createGain(); this.rumbleG.gain.value = 0;
    this.rumble.connect(this.rumbleF).connect(this.rumbleG).connect(this.master);
    this.noise = noise;
    this.lastLimiter = 0;
  }

  noiseBuffer(seconds) {
    const ctx = this.ctx;
    const b = ctx.createBuffer(1, ctx.sampleRate * seconds, ctx.sampleRate);
    const d = b.getChannelData(0);
    let last = 0;
    for (let i = 0; i < d.length; i++) { const w = Math.random() * 2 - 1; last = last * 0.6 + w * 0.4; d[i] = last; }
    return b;
  }

  noiseSource(buf) {
    const s = this.ctx.createBufferSource();
    s.buffer = buf; s.loop = true; s.start(0, Math.random() * 1.5);
    return s;
  }

  setVolume(v) { this.volume = v; if (this.master) this.master.gain.value = this.muted ? 0 : v; }
  setMuted(m) { this.muted = m; this.setVolume(this.volume); }
  suspend() { this.ctx?.suspend(); }
  resume() { this.ctx?.resume(); }

  update(t, bike, dt) {
    const ctx = this.ctx;
    if (!ctx || ctx.state !== 'running') return;
    const now = ctx.currentTime;
    const rpm = Math.max(900, t.rpm);
    let f = rpm / 60 * 2;
    // limiter: rapid ignition cut
    let limGain = 1;
    if (t.limiter) limGain = (Math.floor(now * 22) % 2) ? 0.35 : 1;
    const thr = bike.crashed ? 0 : bike.throttle;
    for (const s of this.oscs) s.o.frequency.setTargetAtTime(f * s.mult, now, 0.012);
    const load = 0.35 + 0.65 * thr;
    this.engBus.gain.setTargetAtTime((0.16 + 0.22 * load) * limGain * (bike.crashed ? 0.4 : 1), now, 0.02);
    this.engFilter.frequency.setTargetAtTime(500 + rpm * 0.16 * (0.5 + thr), now, 0.03);
    this.intakeF.frequency.setTargetAtTime(f * 4, now, 0.03);
    this.intakeG.gain.setTargetAtTime(0.10 * thr * Math.min(1, rpm / 9000), now, 0.04);
    const v = Math.abs(bike.v);
    this.windG.gain.setTargetAtTime(Math.min(0.55, (v / 85) ** 2 * 0.55), now, 0.1);
    this.windF.frequency.setTargetAtTime(300 + v * 18, now, 0.1);
    const scrub = Math.max(0, Math.max(t.usageF, t.usageR) - 0.92) * 4 + (bike.rearSpin > 0.1 ? bike.rearSpin : 0);
    this.tyreG.gain.setTargetAtTime(Math.min(0.25, scrub * 0.25) * Math.min(1, v / 5), now, 0.03);
    const surf = t.surface;
    const rough = surf === 'gravel' ? 0.5 : surf === 'grass' ? 0.25 : surf === 'kerb' ? 0.3 : 0;
    this.rumbleG.gain.setTargetAtTime(rough * Math.min(1, v / 15), now, 0.05);
  }

  /** Short exhaust "pop" / quickshifter cut. */
  shift(up) {
    const ctx = this.ctx;
    if (!ctx) return;
    const now = ctx.currentTime;
    const s = this.noiseSource(this.noise);
    const f = ctx.createBiquadFilter(); f.type = 'bandpass'; f.frequency.value = up ? 260 : 180; f.Q.value = 1.2;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0, now);
    g.gain.linearRampToValueAtTime(up ? 0.5 : 0.7, now + 0.006);
    g.gain.exponentialRampToValueAtTime(0.001, now + (up ? 0.09 : 0.16));
    s.connect(f).connect(g).connect(this.master);
    s.stop(now + 0.2);
  }

  impact(strength = 1) {
    const ctx = this.ctx;
    if (!ctx) return;
    const now = ctx.currentTime;
    const s = this.noiseSource(this.noise);
    const f = ctx.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = 900;
    const g = ctx.createGain();
    g.gain.setValueAtTime(Math.min(1, 0.4 + strength * 0.3), now);
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.6 + strength * 0.4);
    s.connect(f).connect(g).connect(this.master);
    s.stop(now + 1.2);
  }

  beep(freq = 880, dur = 0.18) {
    const ctx = this.ctx;
    if (!ctx) return;
    const now = ctx.currentTime;
    const o = ctx.createOscillator(); o.type = 'square'; o.frequency.value = freq;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.08, now); g.gain.exponentialRampToValueAtTime(0.001, now + dur);
    o.connect(g).connect(this.master); o.start(now); o.stop(now + dur + 0.02);
  }
}

function makeDrive(k) {
  const n = 1024, c = new Float32Array(n);
  for (let i = 0; i < n; i++) { const x = i / (n - 1) * 2 - 1; c[i] = Math.tanh(k * x) / Math.tanh(k); }
  return c;
}
