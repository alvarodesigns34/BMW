// HTML/canvas HUD: tachometer, speed, gear, lap timing, sectors, delta,
// minimap, rider-aid lights, lean meter and optional telemetry.
import { formatTime } from './sim/laps.js';
import { SPECS } from './sim/specs.js';
import { powerKW } from './sim/engine.js';

const $ = (id) => document.getElementById(id);
const SURF = { asphalt: 'Asfalto', kerb: 'Piano', runoff: 'Escapatoria', gravel: 'Grava', grass: 'Hierba', pitlane: 'Pit lane' };

export class HUD {
  constructor(track) {
    this.track = track;
    this.el = $('hud');
    this.tacho = $('tacho').getContext('2d');
    this.mini = $('minimap').getContext('2d');
    this.tele = $('tele-graph').getContext('2d');
    this.teleOn = false;
    this.history = [];
    this.toastTimer = 0;
    this.fps = 60;
    this._fpsAcc = 0; this._fpsN = 0;
    this.lastGear = 1;
    this._prepMinimap();
    this.leanDot = document.createElement('i');
    $('h-lean').appendChild(this.leanDot);
    this.bestTrace = null;    // [progress -> time] of the best lap, for the live delta
    this.curTrace = [];
  }

  show(v) { this.el.classList.toggle('hidden', !v); }
  toggleTelemetry() { this.teleOn = !this.teleOn; $('telemetry').classList.toggle('hidden', !this.teleOn); }

  _prepMinimap() {
    const T = this.track;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (let i = 0; i < T.n; i++) { x0 = Math.min(x0, T.x[i]); x1 = Math.max(x1, T.x[i]); y0 = Math.min(y0, T.y[i]); y1 = Math.max(y1, T.y[i]); }
    const size = 220, pad = 16;
    const sc = (size - 2 * pad) / Math.max(x1 - x0, y1 - y0);
    const ox = pad + ((size - 2 * pad) - (x1 - x0) * sc) / 2, oy = pad + ((size - 2 * pad) - (y1 - y0) * sc) / 2;
    this.map = (x, y) => [ox + (x - x0) * sc, size - (oy + (y - y0) * sc)];
    // pre-render the track outline
    const c = document.createElement('canvas'); c.width = c.height = size;
    const g = c.getContext('2d');
    g.lineJoin = 'round';
    const path = () => { g.beginPath(); for (let i = 0; i <= T.n; i++) { const [px, py] = this.map(T.x[i % T.n], T.y[i % T.n]); i ? g.lineTo(px, py) : g.moveTo(px, py); } };
    path(); g.strokeStyle = 'rgba(0,0,0,0.6)'; g.lineWidth = 7; g.stroke();
    path(); g.strokeStyle = '#dfe5ea'; g.lineWidth = 3.2; g.stroke();
    // start line
    const st = T.startIndex;
    const [sx, sy] = this.map(T.x[st], T.y[st]);
    g.fillStyle = '#e4002b'; g.fillRect(sx - 1.5, sy - 6, 3, 12);
    // sector marks
    for (const si of T.sectors.slice(1)) { const [qx, qy] = this.map(T.x[si], T.y[si]); g.fillStyle = '#ffd23f'; g.beginPath(); g.arc(qx, qy, 3, 0, 7); g.fill(); }
    this.mapBg = c;
  }

  toast(text, sub = '', time = 2.2) {
    const t = $('toast');
    t.innerHTML = text + (sub ? `<small>${sub}</small>` : '');
    t.classList.add('show');
    this.toastTimer = time;
  }

  setCameraLabel(name) {
    const el = $('cam-label');
    el.textContent = 'Cámara: ' + name;
    el.style.opacity = 1;
    clearTimeout(this._camT);
    this._camT = setTimeout(() => { el.style.opacity = 0.0; }, 2200);
  }

  startLights(n) {
    const el = $('lights');
    el.classList.toggle('hidden', n < 0);
    [...el.children].forEach((d, i) => d.classList.toggle('on', i < n));
  }

  update(dt, bike, laps, aids, worldStats) {
    const t = bike.telemetry();
    // fps (smoothed over half a second)
    this._fpsAcc += dt; this._fpsN++;
    if (this._fpsAcc > 0.5) { this.fps = this._fpsN / this._fpsAcc; this._fpsAcc = 0; this._fpsN = 0; }
    $('h-speed').textContent = Math.round(t.speedKmh);
    const gearEl = $('h-gear');
    gearEl.textContent = t.gear;
    gearEl.classList.toggle('shift', t.rpm > 14300);
    this._tacho(t);
    $('h-lap').textContent = laps.lap + (laps.running ? 1 : 0);
    $('h-time').textContent = laps.running ? formatTime(laps.lapTime) : '--:--.---';
    $('h-time').style.color = laps.running && !laps.valid ? '#ff6060' : '';
    $('h-best').textContent = formatTime(laps.best);
    $('h-last').textContent = laps.last ? formatTime(laps.last.time) : '--:--.---';
    // sectors
    const secEls = $('h-sectors').children;
    for (let k = 0; k < 3; k++) {
      const el = secEls[k];
      el.className = '';
      if (!laps.running) continue;
      if (k < laps.sector) {
        const st = laps.sectorTimes[k];
        el.className = st != null && laps.bestSectors[k] != null && st <= laps.bestSectors[k] + 1e-6 ? 'best' : 'done';
      } else if (k === laps.sector) el.className = 'cur';
    }
    this._delta(laps, bike);
    // aids
    const flag = (id, active, enabled) => { const e = $(id); e.classList.toggle('on', active); e.classList.toggle('off', !enabled); };
    flag('a-abs', t.abs, aids.abs); flag('a-dtc', t.dtc, aids.dtc); flag('a-wc', t.wheelie, aids.wheelie); flag('a-lim', t.limiter, true);
    // lean meter
    const lean = t.leanDeg;
    $('h-lean').firstChild.textContent = `${Math.abs(lean).toFixed(0)}°`;
    this.leanDot.style.left = `${50 - Math.max(-1, Math.min(1, lean / 60)) * 50}%`;
    this._minimap(bike);
    if (this.teleOn) this._telemetry(t, bike, worldStats);
    if (this.toastTimer > 0) { this.toastTimer -= dt; if (this.toastTimer <= 0) $('toast').classList.remove('show'); }
  }

  _tacho(t) {
    const g = this.tacho, W = 440, H = 250;
    g.clearRect(0, 0, W, H);
    const cx = 220, cy = 236, R = 200;
    const a0 = Math.PI * 1.02, a1 = Math.PI * 1.98;
    const ang = (rpm) => a0 + (a1 - a0) * Math.min(1, rpm / 16000);
    g.lineCap = 'butt';
    g.lineWidth = 16;
    g.strokeStyle = 'rgba(255,255,255,0.12)';
    g.beginPath(); g.arc(cx, cy, R, a0, a1); g.stroke();
    g.strokeStyle = 'rgba(228,0,43,0.45)';
    g.beginPath(); g.arc(cx, cy, R, ang(14500), a1); g.stroke();
    const grad = g.createLinearGradient(0, 0, W, 0);
    grad.addColorStop(0, '#2fa8e0'); grad.addColorStop(0.6, '#1f3a8a'); grad.addColorStop(1, '#e4002b');
    g.strokeStyle = t.rpm > 14300 ? '#ff2a2a' : grad;
    g.beginPath(); g.arc(cx, cy, R, a0, ang(t.rpm)); g.stroke();
    g.fillStyle = '#c9d1d9'; g.font = '600 15px Arial'; g.textAlign = 'center';
    for (let k = 0; k <= 16; k += 2) {
      const a = ang(k * 1000);
      g.fillText(String(k), cx + Math.cos(a) * (R - 30), cy + Math.sin(a) * (R - 30) + 5);
      g.strokeStyle = 'rgba(255,255,255,0.6)'; g.lineWidth = 2;
      g.beginPath(); g.moveTo(cx + Math.cos(a) * (R + 10), cy + Math.sin(a) * (R + 10)); g.lineTo(cx + Math.cos(a) * (R + 18), cy + Math.sin(a) * (R + 18)); g.stroke();
    }
  }

  _delta(laps, bike) {
    const el = $('h-delta');
    if (!laps.running) { el.textContent = ''; this.curTrace = []; return; }
    const prog = laps.progress(bike.proj.s);
    const bin = Math.floor(prog / 10);
    if (this.curTrace.length <= bin) this.curTrace[bin] = laps.lapTime;
    if (this.bestTrace && this.bestTrace[bin] != null && laps.lapTime > 1) {
      const d = laps.lapTime - this.bestTrace[bin];
      el.textContent = (d >= 0 ? '+' : '−') + Math.abs(d).toFixed(2);
      el.className = 'delta ' + (d >= 0 ? 'up' : 'down');
    } else el.textContent = '';
  }

  /** Called on lap completion. */
  lapDone(ev) {
    if (ev.best) this.bestTrace = this.curTrace.slice();
    this.curTrace = [];
  }

  _minimap(bike) {
    const g = this.mini;
    g.clearRect(0, 0, 220, 220);
    g.drawImage(this.mapBg, 0, 0);
    const [px, py] = this.map(bike.x, bike.y);
    g.save();
    g.translate(px, py); g.rotate(-bike.psi);
    g.fillStyle = '#2fa8e0'; g.strokeStyle = '#fff'; g.lineWidth = 1.5;
    g.beginPath(); g.moveTo(8, 0); g.lineTo(-5, 5); g.lineTo(-2, 0); g.lineTo(-5, -5); g.closePath(); g.fill(); g.stroke();
    g.restore();
  }

  _telemetry(t, bike, ws) {
    $('t-power').textContent = `${(powerKW(t.rpm, bike.throttle) * (bike.engine.engaged ? 1 : 0.5)).toFixed(0)} kW`;
    $('t-force').textContent = `${Math.round(bike.fDrive || 0)} N`;
    $('t-ax').textContent = `${t.axG.toFixed(2)} g`;
    $('t-ay').textContent = `${t.ayG.toFixed(2)} g`;
    $('t-load').textContent = `${Math.round(t.nF / 9.81)} / ${Math.round(t.nR / 9.81)} kg`;
    $('t-grip').textContent = `D ${(t.usageF * 100).toFixed(0)}% · T ${(t.usageR * 100).toFixed(0)}%`;
    $('t-steer').textContent = `${t.steerDeg.toFixed(1)}°`;
    $('t-surf').textContent = SURF[t.surface] || t.surface;
    $('t-fps').textContent = `${this.fps.toFixed(0)} · ${ws.drawCalls} dc · ${(ws.triangles / 1e6).toFixed(2)} M tri`;
    // rolling graph: throttle (green), brake (red), speed (white)
    this.history.push([bike.throttle, Math.max(bike.brakeF, bike.brakeR), t.speedKmh / 320, t.leanDeg / 60]);
    if (this.history.length > 360) this.history.shift();
    const g = this.tele, W = 360, H = 120;
    g.clearRect(0, 0, W, H);
    g.fillStyle = 'rgba(255,255,255,0.05)'; g.fillRect(0, 0, W, H);
    const line = (k, col, mid = false) => {
      g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath();
      this.history.forEach((h, i) => { const y = mid ? H / 2 - h[k] * H / 2 : H - h[k] * (H - 4) - 2; i ? g.lineTo(i, y) : g.moveTo(i, y); });
      g.stroke();
    };
    line(0, '#36d27a'); line(1, '#ff5050'); line(2, '#ffffff'); line(3, '#2fa8e0', true);
  }
}

export { SPECS };
