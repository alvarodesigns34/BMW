// Track model shared by physics and rendering. Works on the centreline
// samples exported by blender/track/layout.py (Blender frame: X east, Y north,
// Z up). All queries here use the Blender frame; the renderer converts with
// (x, y, z)_three = (x, z, -y).

export class Track {
  constructor(data) {
    this.d = data;
    this.n = data.x.length;
    this.length = data.length;
    this.step = data.step;
    const n = this.n;
    this.x = Float64Array.from(data.x);
    this.y = Float64Array.from(data.y);
    this.z = Float64Array.from(data.z);
    this.w = Float64Array.from(data.width);
    this.bankTan = Float64Array.from(data.bank, (b) => Math.tan(b * Math.PI / 180));
    this.curv = Float64Array.from(data.curv);
    this.kerb = Uint8Array.from(data.kerb);
    this.gravel = Uint8Array.from(data.gravel);
    this.bl = Float64Array.from(data.barrier_l);
    this.br = Float64Array.from(data.barrier_r);
    this.runoff = data.runoff;
    this.pit = data.pit;
    this.startIndex = data.start_index;
    this.sectors = data.sectors;
    // tangents / left normals and cumulative distance
    this.tx = new Float64Array(n); this.ty = new Float64Array(n);
    this.s = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const a = (i - 1 + n) % n, b = (i + 1) % n;
      const dx = this.x[b] - this.x[a], dy = this.y[b] - this.y[a];
      const l = Math.hypot(dx, dy) || 1;
      this.tx[i] = dx / l; this.ty[i] = dy / l;
      if (i > 0) this.s[i] = this.s[i - 1] + Math.hypot(this.x[i] - this.x[i - 1], this.y[i] - this.y[i - 1]);
    }
    // uniform grid for nearest-sample lookup
    this.cell = 40;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < n; i++) {
      x0 = Math.min(x0, this.x[i]); y0 = Math.min(y0, this.y[i]);
      x1 = Math.max(x1, this.x[i]); y1 = Math.max(y1, this.y[i]);
    }
    this.gx0 = x0 - 200; this.gy0 = y0 - 200;
    this.gnx = Math.ceil((x1 - x0 + 400) / this.cell) + 1;
    this.gny = Math.ceil((y1 - y0 + 400) / this.cell) + 1;
    this.grid = new Map();
    for (let i = 0; i < n; i++) {
      const k = this._key(this.x[i], this.y[i]);
      if (!this.grid.has(k)) this.grid.set(k, []);
      this.grid.get(k).push(i);
    }
  }

  _key(x, y) {
    const cx = Math.floor((x - this.gx0) / this.cell), cy = Math.floor((y - this.gy0) / this.cell);
    return cy * this.gnx + cx;
  }

  /** Nearest sample index by brute-force over neighbouring grid cells (radius r cells). */
  nearestIndex(x, y) {
    const cx = Math.floor((x - this.gx0) / this.cell), cy = Math.floor((y - this.gy0) / this.cell);
    let best = -1, bd = Infinity;
    for (let r = 1; r <= 4 && best < 0; r++) {
      for (let j = cy - r; j <= cy + r; j++) {
        for (let i = cx - r; i <= cx + r; i++) {
          const arr = this.grid.get(j * this.gnx + i);
          if (!arr) continue;
          for (const k of arr) {
            const d = (this.x[k] - x) ** 2 + (this.y[k] - y) ** 2;
            if (d < bd) { bd = d; best = k; }
          }
        }
      }
    }
    if (best < 0) { // far away: global search
      for (let k = 0; k < this.n; k++) {
        const d = (this.x[k] - x) ** 2 + (this.y[k] - y) ** 2;
        if (d < bd) { bd = d; best = k; }
      }
    }
    return best;
  }

  /** Local search around a previous index (fast path while driving). */
  trackIndex(x, y, hint) {
    if (hint == null || hint < 0) return this.nearestIndex(x, y);
    let best = hint, bd = Infinity;
    for (let o = -12; o <= 12; o++) {
      const k = (hint + o + this.n) % this.n;
      const d = (this.x[k] - x) ** 2 + (this.y[k] - y) ** 2;
      if (d < bd) { bd = d; best = k; }
    }
    if (bd > 60 * 60) return this.nearestIndex(x, y);
    return best;
  }

  /**
   * Project (x, y) onto the centreline near sample hint.
   * Returns {i, t, s, d, tx, ty} with t in [0,1) between samples i and i+1,
   * s = distance along the lap, d = signed lateral offset (+ left).
   */
  project(x, y, hint) {
    const n = this.n;
    const i0 = this.trackIndex(x, y, hint);
    // pick the segment (i0-1,i0) or (i0,i0+1) the point falls on
    let i = i0;
    const ax = this.x[i0], ay = this.y[i0];
    const dot = (x - ax) * this.tx[i0] + (y - ay) * this.ty[i0];
    if (dot < 0) i = (i0 - 1 + n) % n;
    const j = (i + 1) % n;
    const sx = this.x[j] - this.x[i], sy = this.y[j] - this.y[i];
    const sl2 = sx * sx + sy * sy || 1;
    let t = ((x - this.x[i]) * sx + (y - this.y[i]) * sy) / sl2;
    t = Math.min(1, Math.max(0, t));
    const px = this.x[i] + sx * t, py = this.y[i] + sy * t;
    const tx = this.tx[i] * (1 - t) + this.tx[j] * t, ty = this.ty[i] * (1 - t) + this.ty[j] * t;
    const tl = Math.hypot(tx, ty) || 1;
    const nx = -ty / tl, ny = tx / tl;
    const d = (x - px) * nx + (y - py) * ny;
    const segLen = Math.sqrt(sl2);
    const s = j === 0 ? this.s[i] + segLen * t : this.s[i] + (this.s[j] - this.s[i]) * t;
    return { i, j, t, s, d, tx: tx / tl, ty: ty / tl, nx, ny, idx: i0 };
  }

  lerp(arr, p) { return arr[p.i] * (1 - p.t) + arr[p.j] * p.t; }

  /** Surface height at lateral offset d (banking only across carriageway + 3 m). */
  heightAt(p) {
    const w = this.lerp(this.w, p);
    const lim = w / 2 + 3;
    const dd = Math.min(lim, Math.max(-lim, p.d));
    return this.lerp(this.z, p) + this.lerp(this.bankTan, p) * dd;
  }

  /** Lateral slope dh/dd of the surface (for the ground normal). */
  slopeAt(p) {
    const w = this.lerp(this.w, p);
    return Math.abs(p.d) < w / 2 + 3 ? this.lerp(this.bankTan, p) : 0;
  }

  /** Longitudinal grade dz/ds. */
  gradeAt(p) {
    const n = this.n;
    const a = (p.i - 2 + n) % n, b = (p.i + 2) % n;
    const ds = 4 * this.step;
    return (this.z[b] - this.z[a]) / ds;
  }

  /** Surface kind at projection p. */
  surface(p) {
    const k = p.t < 0.5 ? p.i : p.j;
    const hw = this.w[k] / 2;
    const ad = Math.abs(p.d);
    if (this.inPitLane(p)) return 'pitlane';
    if (ad <= hw) return 'asphalt';
    if (this.kerb[k] && ad <= hw + 1.15) return 'kerb';
    if (ad <= hw + this.runoff) {
      const outside = (this.curv[k] > 0 && p.d < 0) || (this.curv[k] < 0 && p.d > 0);
      if (this.gravel[k] && outside && ad > hw + 1.2) return 'gravel';
      return 'runoff';
    }
    return 'grass';
  }

  /** Is the projected point on the pit-lane surface (north of the main straight)? */
  inPitLane(p) {
    const pit = this.pit;
    if (!this.isMainStraight(p)) return false;
    const x = this.lerp(this.x, p);
    const yl = this.pitLaneEdges(x);
    if (!yl) return false;
    const y = p.d; // main straight runs east along y = 0, left normal = +y
    return y >= yl[0] && y <= yl[1];
  }

  isMainStraight(p) {
    return Math.abs(this.lerp(this.y, p)) < 2 && Math.abs(p.tx) > 0.99;
  }

  /** Pit lane lateral extent at x (mirrors build_pits in build_track.py). */
  pitLaneEdges(x) {
    const pit = this.pit;
    const a = pit.x0 - 70, b = pit.x1 + 70;
    if (x < a || x > b) return null;
    let f = Math.min(Math.min(1, (x - a) / 70), Math.min(1, (b - x) / 70));
    f = f * f * (3 - 2 * f);
    const yc = pit.y_center, w = pit.width;
    return [7.0 + (yc - w / 2 - 7.0) * f, 7.0 + (yc + w / 2 - 7.0) * f + 0.5];
  }

  /** Lateral limits (barriers) at p: returns [right (negative), left (positive)]. */
  barriers(p) {
    return [-this.lerp(this.br, p), this.lerp(this.bl, p)];
  }

  /** World position of a point at lateral offset d from sample i. */
  pointAt(i, d) {
    const nx = -this.ty[i], ny = this.tx[i];
    const x = this.x[i] + nx * d, y = this.y[i] + ny * d;
    const z = this.z[i] + this.bankTan[i] * Math.max(-this.w[i] / 2 - 3, Math.min(this.w[i] / 2 + 3, d));
    return { x, y, z };
  }

  /** Point at lap distance s (interpolated) and lateral offset d. */
  pointAtS(s, d = 0) {
    s = ((s % this.length) + this.length) % this.length;
    // binary search over cumulative distance
    let lo = 0, hi = this.n - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (this.s[m] <= s) lo = m; else hi = m; }
    const i = s >= this.s[this.n - 1] ? this.n - 1 : lo;
    const j = (i + 1) % this.n;
    const segEnd = j === 0 ? this.length : this.s[j];
    const t = Math.min(1, Math.max(0, (s - this.s[i]) / Math.max(1e-6, segEnd - this.s[i])));
    const a = this.pointAt(i, d), b = this.pointAt(j, d);
    return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t, i, t };
  }

  heading(i) { return Math.atan2(this.ty[i], this.tx[i]); }

  /** Signed distance from s_a forward to s_b around the lap. */
  ds(sa, sb) {
    let d = sb - sa;
    if (d > this.length / 2) d -= this.length;
    if (d < -this.length / 2) d += this.length;
    return d;
  }
}
