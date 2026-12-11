"""Circuito Sierra Azul - an original, fictional circuit layout.

Single source of truth for the track. Both the Blender geometry generator
and the web simulator's physics (via the exported track.json) use the same
centre-line samples, so the visual and the drivable surface match exactly.

Blender coordinates: X east, Y north, Z up (metres). The circuit runs
clockwise; the main straight runs east along Y = 0.
"""
import json
import math
import os

import numpy as np

# Control points: (x, y, elevation, width, bank_deg).  bank > 0 raises the
# left edge (for a clockwise circuit the right side is the inside of most
# corners, so right-hand corners use negative bank to tilt into the turn).
CTRL = [
    (-330, 0, 0.0, 14, 0),      # start / finish straight (east)
    (-100, 0, 0.4, 14, 0),
    (150, 0, 0.8, 14, 0),
    (380, 0, 0.5, 14, 0),
    (500, -8, 0.0, 13, 0),       # braking zone T1
    (560, -55, -0.6, 13, -3),    # T1 right hairpin
    (548, -128, -0.8, 13, -4),
    (490, -158, -0.5, 13, -2),
    (400, -150, 0.5, 12, 0),     # short straight west
    (320, -150, 2.0, 12, 0),
    (255, -178, 3.5, 12, 2),     # T2 left
    (205, -240, 5.5, 12, 0),
    (140, -285, 7.0, 12, -2),    # T3 right
    (60, -285, 8.0, 12, 0),
    (-10, -320, 9.5, 12, 2),     # T4 left
    (-110, -360, 11.5, 12, 0),
    (-230, -380, 13.5, 12, -2),  # T5 long right sweeper
    (-350, -365, 15.0, 12, -3),
    (-450, -315, 15.5, 12, -3),
    (-515, -240, 14.0, 12, -1),  # crest then downhill back straight
    (-545, -170, 11.0, 12, 0),
    (-560, -110, 7.0, 12, 0),
    (-545, -62, 4.0, 12, 2),     # chicane left
    (-565, -20, 2.5, 12, -2),    # chicane right
    (-530, 15, 1.0, 13, -4),     # final right onto the straight
    (-460, 18, 0.3, 14, -2),
]

SCALE = 1.3         # plan-view scale applied to the control points
SAMPLE_STEP = 2.0   # metres between centre-line samples
RUNOFF = 14.0       # nominal paved/gravel run-off beyond each edge
BARRIER = 26.0      # default barrier offset from the track edge


def _catmull_closed(P, n_per):
    P = np.asarray(P, float)
    n = len(P)
    out = []
    for i in range(n):
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        for k in range(n_per):
            u = k / n_per
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u ** 2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    return np.array(out)


def build():
    C = np.array(CTRL, float)
    C[:, :2] *= SCALE
    dense = _catmull_closed(C, 200)
    # resample uniformly by arc length (xy)
    seg = np.linalg.norm(np.diff(np.vstack([dense[:, :2], dense[:1, :2]]), axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    length = cum[-1]
    n = int(round(length / SAMPLE_STEP))
    s = np.linspace(0, length, n, endpoint=False)
    res = np.zeros((n, dense.shape[1]))
    for j in range(dense.shape[1]):
        col = np.concatenate([dense[:, j], dense[:1, j]])
        res[:, j] = np.interp(s, cum, col)
    x, y, z, w, bank = res.T
    # smooth elevation / bank / width a little (periodic moving average)
    def smooth(a, k):
        ker = np.ones(k) / k
        ap = np.concatenate([a[-k:], a, a[:k]])
        return np.convolve(ap, ker, mode="same")[k:-k]
    z = smooth(z, 15)
    bank = smooth(bank, 21)
    w = smooth(w, 11)
    # tangents, normals (left), curvature
    dx = np.gradient(np.concatenate([x[-1:], x, x[:1]]))[1:-1]
    dy = np.gradient(np.concatenate([y[-1:], y, y[:1]]))[1:-1]
    tl = np.hypot(dx, dy)
    tx, ty = dx / tl, dy / tl
    nx, ny = -ty, tx  # left normal
    hdg = np.arctan2(ty, tx)
    k = 3  # heading change over +-k samples (periodic, wrap-safe)
    dh = (np.roll(hdg, -k) - np.roll(hdg, k) + np.pi) % (2 * np.pi) - np.pi
    curv = dh / (2 * k * SAMPLE_STEP)  # 1/m, positive = turning left
    curv = smooth(curv, 5)
    # kerbs where the corner is tight enough (inside + outside)
    kerb_in = np.abs(curv) > 1 / 220.0
    kerb_in = smooth(kerb_in.astype(float), 7) > 0.3
    # gravel traps on the outside of tight corners, paved run-off elsewhere
    gravel = (np.abs(curv) > 1 / 110.0)
    gravel = smooth(gravel.astype(float), 31) > 0.05
    # barrier offsets from centre-line (left / right)
    bl = np.full(n, BARRIER) + w / 2
    br = np.full(n, BARRIER) + w / 2
    # wider on the outside of corners (outside = right when curv > 0 (left turn))
    extra = np.clip(np.abs(curv) * 1800, 0, 22)
    bl += np.where(curv < 0, extra, 0)
    br += np.where(curv > 0, extra, 0)
    # main straight: pit lane on the north (left) side between x=-260..300
    pit = (np.abs(y) < 1.5) & (x > -320 * SCALE) & (x < 360 * SCALE)
    bl = np.where(pit, w / 2 + 34.0, bl)
    br = np.where(pit, w / 2 + 16.0, br)
    bl = smooth(bl, 15)
    br = smooth(br, 15)
    data = {
        "name": "Circuito Sierra Azul",
        "length": float(length),
        "step": SAMPLE_STEP,
        "x": x.round(3).tolist(), "y": y.round(3).tolist(), "z": z.round(3).tolist(),
        "width": w.round(3).tolist(), "bank": bank.round(3).tolist(),
        "curv": curv.round(5).tolist(),
        "kerb": kerb_in.astype(int).tolist(), "gravel": gravel.astype(int).tolist(),
        "barrier_l": bl.round(2).tolist(), "barrier_r": br.round(2).tolist(),
        "runoff": RUNOFF,
        "pit": {"y_center": 24.0, "x0": -300.0 * SCALE, "x1": 340.0 * SCALE, "width": 10.0, "wall_y": 11.5},
        "start_index": 40,
        "sectors": [0, int(n * 0.33), int(n * 0.66)],
    }
    return data


def surface_height(data, i, d):
    """Ground height at sample i, lateral offset d (left positive)."""
    return data["z"][i] + d * math.tan(math.radians(data["bank"][i]))


def write(path):
    data = build()
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    return data


if __name__ == "__main__":
    d = build()
    curv = np.array(d["curv"])
    print("length %.0f m, samples %d" % (d["length"], len(d["x"])))
    print("min radius %.1f m" % (1 / np.abs(curv).max()))
    print("elevation range %.1f..%.1f m" % (min(d["z"]), max(d["z"])))
    # quick plot
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1400, 900), (30, 30, 30))
        dr = ImageDraw.Draw(im)
        X = np.array(d["x"]); Y = np.array(d["y"])
        sx = lambda v: (v + 800) * 0.8
        sy = lambda v: 450 - (v + 200) * 0.8
        for i in range(len(X)):
            j = (i + 1) % len(X)
            col = (220, 60, 60) if d["kerb"][i] else (200, 200, 200)
            if d["gravel"][i]:
                col = (210, 180, 120)
            dr.line([(sx(X[i]), sy(Y[i])), (sx(X[j]), sy(Y[j]))], fill=col, width=4)
        dr.ellipse([sx(X[40]) - 6, sy(Y[40]) - 6, sx(X[40]) + 6, sy(Y[40]) + 6], fill=(0, 160, 255))
        im.save(os.environ.get("TRACK_PLOT", "/tmp/track_plot.png"))
    except Exception as e:
        print(e)
