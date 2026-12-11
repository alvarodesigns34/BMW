// Lap timing with sector validation and track-limits / crash invalidation.

export class LapTimer {
  constructor(track) {
    this.track = track;
    const T = track;
    this.sStart = T.s[T.startIndex];
    // sector 1 starts at the line; sectors 2 and 3 at the exported split points
    this.sectorS = [0, ...T.sectors.slice(1).map((i) => (T.s[i] - this.sStart + T.length) % T.length)].sort((a, b) => a - b);
    this.reset();
  }

  reset() {
    this.lap = 0;                // completed laps
    this.lapTime = 0;
    this.running = false;
    this.best = null;
    this.last = null;
    this.bestSectors = [null, null, null];
    this.sectorTimes = [null, null, null];
    this.lastSectorTimes = [null, null, null];
    this.sector = 0;
    this.sectorStart = 0;
    this.valid = true;
    this.offTime = 0;
    this.prevProgress = null;
    this.events = [];
  }

  progress(s) {
    const T = this.track;
    return ((s - this.sStart) % T.length + T.length) % T.length;
  }

  /** Call every physics step. */
  update(bike, dt) {
    const T = this.track;
    const prog = this.progress(bike.proj.s);
    const prev = this.prevProgress;
    this.prevProgress = prog;
    if (this.running) this.lapTime += dt;
    if (prev == null) return;
    // crossing the start/finish line forwards
    if (prev > T.length - 60 && prog < 60 && bike.v > 0) {
      if (this.running && this.sector === 2) this._finishLap();
      else if (!this.running) this._startLap();
      else this._startLap(true);
      return;
    }
    // crossing it backwards: restart the attempt
    if (prev < 60 && prog > T.length - 60) { this.running = false; return; }
    if (!this.running) return;
    // sector boundaries
    const next = this.sector + 1;
    if (next < 3 && prev < this.sectorS[next] && prog >= this.sectorS[next] && prog - prev < 50) {
      this._closeSector();
      this.sector = next;
    }
    // track limits: all of the bike beyond the kerb for more than 1 s, or a crash
    const hw = T.w[bike.proj.i] / 2;
    const off = Math.abs(bike.proj.d) > hw + 1.2 && bike.surface !== 'pitlane';
    this.offTime = off ? this.offTime + dt : 0;
    if (this.valid && (this.offTime > 1.0 || bike.crashed)) {
      this.valid = false;
      this.events.push({ type: 'invalid', reason: bike.crashed ? 'caída' : 'límites de pista', t: this.lapTime });
    }
  }

  _closeSector() {
    const t = this.lapTime - this.sectorStart;
    this.sectorTimes[this.sector] = t;
    this.sectorStart = this.lapTime;
    if (this.valid && (this.bestSectors[this.sector] == null || t < this.bestSectors[this.sector])) this.bestSectors[this.sector] = t;
  }

  _startLap(aborted = false) {
    this.running = true;
    this.lapTime = 0;
    this.sector = 0;
    this.sectorStart = 0;
    this.sectorTimes = [null, null, null];
    this.valid = true;
    this.offTime = 0;
    if (aborted) this.events.push({ type: 'abort' });
  }

  _finishLap() {
    this._closeSector();
    const t = this.lapTime;
    this.lap += 1;
    this.last = { time: t, valid: this.valid };
    this.lastSectorTimes = this.sectorTimes.slice();
    let best = false;
    if (this.valid && (this.best == null || t < this.best)) { this.best = t; best = true; }
    this.events.push({ type: 'lap', time: t, valid: this.valid, best });
    this._startLap();
  }

  /** The bike was reset: the current lap is no longer valid. */
  invalidate(reason = 'reinicio') {
    if (this.running && this.valid) {
      this.valid = false;
      this.events.push({ type: 'invalid', reason, t: this.lapTime });
    }
  }
}

export function formatTime(t) {
  if (t == null || !isFinite(t)) return '--:--.---';
  const m = Math.floor(t / 60);
  const s = t - m * 60;
  return `${m}:${s.toFixed(3).padStart(6, '0')}`;
}
