"""Engine (999 cc inline-four with ShiftCam head), titanium exhaust, radiator,
oil cooler, 525 chain and front sprocket."""
import math

import bmesh
import numpy as np
from mathutils import Vector

from lib import geom as G
from bike import dims as D
from bike import wheels as W
from bike.chassis import bolt, V

PERP = np.array([math.cos(D.CYL_TILT), 0.0, -math.sin(D.CYL_TILT)])  # forward, normal to cylinders


def cyl_point(along, fwd, y=0.0):
    p = D.CRANK + along * D.CYL_DIR + fwd * PERP
    return np.array([p[0], y, p[2]])


def oriented_box(name, center, size, x_axis, z_axis, mat, bev=0.004):
    b = G.box(name, size, mat=mat, bev=bev)
    G.transform_mesh(b, G.frame_matrix(center, x_axis, z_axis))
    return b


def engine(M):
    parts = []
    # crankcase (side profile extruded across, rounded edges)
    case = [(1.005, 0.36), (1.00, 0.24), (0.955, 0.175), (0.78, 0.165), (0.66, 0.185), (0.615, 0.26),
            (0.62, 0.40), (0.67, 0.50), (0.76, 0.53), (0.90, 0.50), (0.97, 0.44)]
    cc = G.polyline_extrude("Crankcase", case, 0.31, M["engine"], plane="XZ", bev=None)
    G.bevel(cc, 0.018, 4, 30)
    G.weighted_normals(cc)
    parts.append(cc)
    # oil sump with fins
    sump = [(0.97, 0.20), (0.93, 0.150), (0.76, 0.145), (0.70, 0.17), (0.72, 0.21)]
    sp = G.polyline_extrude("OilSump", sump, 0.22, M["engine_grey"], plane="XZ", bev=0.01)
    parts.append(sp)
    for k in range(5):
        y = -0.08 + k * 0.04
        fin = [(0.94, 0.16), (0.92, 0.140), (0.78, 0.137), (0.75, 0.15)]
        parts.append(G.polyline_extrude("SumpFin", fin, 0.004, M["engine_grey"], plane="XZ", y0=y, bev=0.0015))
    # cylinder block, head and cam cover (tilted forward)
    blk = oriented_box("CylinderBlock", cyl_point(0.18, 0.0), (0.16, 0.36, 0.14), D.CYL_DIR * 0 + PERP, D.CYL_DIR,
                       M["engine"], 0.01)
    parts.append(blk)
    head = oriented_box("CylinderHead", cyl_point(0.305, 0.0), (0.175, 0.37, 0.10), PERP, D.CYL_DIR,
                        M["engine_grey"], 0.012)
    parts.append(head)
    cover = oriented_box("CamCover", cyl_point(0.375, -0.005), (0.15, 0.33, 0.05), PERP, D.CYL_DIR,
                         M["engine"], 0.018)
    parts.append(cover)
    # cooling fins / ribs across the block front
    for k in range(6):
        r = oriented_box("BlockRib", cyl_point(0.12 + k * 0.022, 0.082), (0.006, 0.34, 0.012), PERP, D.CYL_DIR,
                         M["engine"], 0.002)
        parts.append(r)
    # spark plug coil caps (4) on the cam cover
    for y in (-0.135, -0.045, 0.045, 0.135):
        c = G.cylinder("CoilCap", 0.014, 0.02, axis="Z", segs=16, mat=M["plastic_black"])
        G.transform_mesh(c, V(D.CYL_DIR).to_track_quat("Z", "Y").to_matrix().to_4x4())
        c.location = V(cyl_point(0.405, -0.01, y))
        parts.append(c)
    # side covers
    covers = [
        ("ClutchCover", (0.715, -0.168, 0.355), 0.088, 0.036, "engine"),
        ("ClutchCoverInner", (0.715, -0.188, 0.355), 0.058, 0.012, "engine_grey"),
        ("AlternatorCover", (0.835, 0.163, 0.365), 0.080, 0.034, "engine"),
        ("AlternatorCap", (0.835, 0.182, 0.365), 0.050, 0.010, "engine_grey"),
        ("PulseCover", (0.905, -0.165, 0.30), 0.045, 0.024, "engine"),
        ("SprocketCoverBase", (0.66, 0.158, 0.38), 0.06, 0.012, "engine"),
    ]
    for name, loc, r, w, m in covers:
        c = G.cylinder(name, r, w, loc=loc, axis="Y", segs=48, mat=M[m], bev=0.006)
        parts.append(c)
        n = 8 if r > 0.06 else 6
        for k in range(n):
            a = 2 * math.pi * k / n
            yb = loc[1] + math.copysign(w / 2 + 0.002, loc[1])
            parts.append(bolt("CoverBolt", (loc[0] + (r - 0.008) * math.cos(a), yb, loc[2] + (r - 0.008) * math.sin(a)),
                              (0, math.copysign(1, loc[1]), 0), M, r=0.0038, length=0.006, mat="alu_polished"))
    # oil filter (front, angled), oil filler, water pump
    of = G.cylinder("OilFilter", 0.034, 0.07, axis="Z", segs=32, mat=M["alu_black"], bev=0.004)
    G.transform_mesh(of, V((0.7, 0, -0.7)).to_track_quat("Z", "Y").to_matrix().to_4x4())
    of.location = (1.005, -0.06, 0.22)
    parts.append(of)
    wp = G.cylinder("WaterPump", 0.04, 0.03, loc=(0.78, 0.17, 0.24), axis="Y", segs=32, mat=M["engine"], bev=0.004)
    parts.append(wp)
    # throttle bodies / intake trumpets (partially visible below tank)
    for y in (-0.135, -0.045, 0.045, 0.135):
        tb = G.cylinder("ThrottleBody", 0.024, 0.07, axis="Z", segs=20, mat=M["alu"])
        d = V(-PERP * 0.6 + D.CYL_DIR * 0.8).normalized()
        G.transform_mesh(tb, d.to_track_quat("Z", "Y").to_matrix().to_4x4())
        tb.location = V(cyl_point(0.33, -0.12, y))
        parts.append(tb)
    # airbox (under the tank) - simple black housing
    ab = [(1.08, 0.72), (0.98, 0.79), (0.74, 0.79), (0.68, 0.70), (0.78, 0.62), (1.02, 0.62)]
    parts.append(G.polyline_extrude("Airbox", ab, 0.26, M["plastic_black"], plane="XZ", bev=0.02))
    # ram-air duct from nose to airbox through the headstock
    parts.append(G.sweep("RamAirDuct", [(1.43, 0, 0.70), (1.32, 0, 0.74), (1.20, 0, 0.78), (1.08, 0, 0.76)],
                         lambda t: (0.055 - 0.02 * t, 0.035, 2.6), M["plastic_black"], n_path=16))
    return parts


def exhaust(M):
    parts = []
    ys = (0.135, 0.045, -0.045, -0.135)
    port0 = cyl_point(0.30, 0.095)
    for i, y in enumerate(ys):
        f = 0.85 - 0.1 * abs(y) / 0.135
        path = [
            (port0[0] - 0.01, y, port0[2] + 0.005),
            (port0[0] + 0.045, y * 1.02, port0[2] - 0.045),
            (1.125, y * 0.96, 0.42),
            (1.13, y * 0.88, 0.30),
            (1.09, y * 0.70, 0.205),
            (0.98, y * 0.42 - 0.015, 0.160),
            (0.88, y * 0.18 - 0.03, 0.150),
            (0.81, -0.035, 0.150),
        ]
        h = G.tube("Header%d" % (i + 1), path, 0.0185, M["titanium_heat"], res=6, bevel_res=6)
        parts.append(h)
        # flange at the exhaust port
        fl = G.cylinder("HeaderFlange%d" % i, 0.028, 0.008, axis="Z", segs=24, mat=M["steel"])
        G.transform_mesh(fl, V(PERP).to_track_quat("Z", "Y").to_matrix().to_4x4())
        fl.location = V((port0[0] - 0.005, y, port0[2]))
        parts.append(fl)
    # collector / pre-silencer box under the engine (houses the catalyst)
    parts.append(G.sweep("Collector", [(0.83, -0.035, 0.150), (0.74, -0.05, 0.150), (0.64, -0.075, 0.16),
                                       (0.56, -0.10, 0.18)],
                         lambda t: (0.06 - 0.025 * t, 0.045 - 0.018 * t, 2.4), M["titanium"], n_path=20))
    # link pipe to silencer
    link_path = [(0.57, -0.10, 0.18), (0.48, -0.13, 0.20), (0.40, -0.155, 0.235), (0.34, -0.17, 0.262)]
    parts.append(G.tube("LinkPipe", link_path, 0.025, M["titanium"]))
    # silencer: hexagon-ish section, titanium, carbon end cap, angled upwards
    a = np.array([0.36, -0.172, 0.255])
    b = np.array([0.08, -0.186, 0.40])
    d = b - a
    sil = G.sweep("Silencer", [tuple(a + d * t) for t in np.linspace(0, 1, 5)],
                  lambda t: (0.052 - 0.006 * t + 0.0 * t, 0.064 - 0.008 * t, 3.4), M["titanium"], n_path=12,
                  up_hint=(0, 0, 1), smooth_path=False)
    G.subsurf(sil, 1, 2)
    parts.append(sil)
    cap_a = b
    cap_b = b + d / np.linalg.norm(d) * 0.04
    cap = G.sweep("SilencerEndCap", [tuple(cap_a), tuple(cap_b)],
                  lambda t: (0.047 - 0.012 * t, 0.057 - 0.014 * t, 3.4), M["carbon"], n_path=6, up_hint=(0, 0, 1),
                  smooth_path=False)
    G.subsurf(cap, 1, 2)
    parts.append(cap)
    tip = G.cylinder("SilencerTip", 0.022, 0.03, axis="Z", segs=32, mat=M["titanium_heat"])
    G.transform_mesh(tip, V(d).to_track_quat("Z", "Y").to_matrix().to_4x4())
    tip.location = V(cap_b + d / np.linalg.norm(d) * 0.008)
    parts.append(tip)
    # carbon heat shield on the silencer outer face
    hs = G.sweep("SilencerHeatShield", [tuple(a + d * t + np.array([0, -0.035, 0.0])) for t in np.linspace(0.1, 0.8, 4)],
                 lambda t: (0.006, 0.045, 3.0), M["carbon"], n_path=10, up_hint=(0, 1, 0), smooth_path=False)
    G.subsurf(hs, 1, 2)
    parts.append(hs)
    # mounting strap to the subframe
    parts.append(G.tube("SilencerHanger", [(0.18, -0.15, 0.37), (0.22, -0.11, 0.50), (0.24, -0.09, 0.62)], 0.006,
                        M["alu_black"]))
    for t in (0.25, 0.65):
        ring = G.cylinder("SilencerBand", 0.067, 0.012, axis="Z", segs=32, mat=M["titanium"])
        G.transform_mesh(ring, V(d).to_track_quat("Z", "Y").to_matrix().to_4x4())
        ring.scale = (0.82, 1.0, 1.0)
        ring.location = V(a + d * t)
        parts.append(ring)
    return parts


def radiator(M):
    parts = []
    c = np.array([1.145, 0.0, 0.575])
    up = np.array([-0.17, 0.0, 0.985])  # leans back ~10 deg
    up /= np.linalg.norm(up)
    fwd = np.array([up[2], 0.0, -up[0]])
    core = oriented_box("RadiatorCore", c, (0.035, 0.34, 0.36), fwd, up, M["radiator"], 0.003)
    parts.append(core)
    # aluminium tanks left & right
    for side in (1, -1):
        parts.append(oriented_box("RadiatorTank", c + np.array([0, side * 0.185, 0]), (0.045, 0.03, 0.38), fwd, up,
                                  M["alu"], 0.006))
    # protective grille slats on the front face
    verts, faces = [], []
    for k in range(28):
        z = -0.17 + k * 0.0126
        o = c + up * z + fwd * 0.021
        for (dy, dz) in ((-0.165, -0.002), (0.165, -0.002), (0.165, 0.002), (-0.165, 0.002)):
            p = o + np.array([0, dy, 0]) + up * dz
            verts.append(p)
        b = len(verts) - 4
        faces.append((b, b + 1, b + 2, b + 3))
    g = G.mesh_obj("RadiatorFins", verts, faces, M["alu_black"], smooth=False)
    G.solidify(g, 0.003, 0)
    parts.append(g)
    # oil cooler below
    oc = oriented_box("OilCooler", c - up * 0.26 + fwd * 0.03, (0.03, 0.26, 0.07), fwd, up, M["radiator"], 0.003)
    parts.append(oc)
    # coolant hoses
    parts.append(G.tube("CoolantHoseL", [(1.12, 0.18, 0.70), (1.06, 0.17, 0.66), (0.98, 0.16, 0.60)], 0.014,
                        M["rubber"]))
    parts.append(G.tube("CoolantHoseR", [(1.15, -0.18, 0.42), (1.08, -0.17, 0.33), (0.96, -0.14, 0.30)], 0.014,
                        M["rubber"]))
    parts.append(G.tube("OilLine", [(1.17, 0.12, 0.29), (1.08, 0.10, 0.22), (1.0, 0.08, 0.20)], 0.007,
                        M["rubber"]))
    return parts


def chain(M):
    """525 chain wrapped around both sprockets (single merged mesh)."""
    fs = D.FRONT_SPROCKET
    rf = D.sprocket_radius(D.FRONT_SPROCKET_T)
    rr = D.sprocket_radius(D.REAR_SPROCKET_T)
    c1 = np.array([fs[0], fs[2]])
    c2 = np.array([D.A_REAR[0], D.A_REAR[2]])
    dvec = c1 - c2
    L = np.linalg.norm(dvec)
    u = dvec / L
    nrm = np.array([-u[1], u[0]])
    # external tangent angle
    beta = math.asin((rr - rf) / L)
    # tangent points (upper and lower runs)
    def rotv(v, a):
        return np.array([v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a)])
    n_up = rotv(nrm, -beta)
    n_lo = rotv(-nrm, beta)
    path = []
    # rear arc (from lower tangent around back to upper tangent), front arc likewise
    a_up = math.atan2(n_up[1], n_up[0])
    a_lo = math.atan2(n_lo[1], n_lo[0])
    # upper run: rear -> front
    p_r_up = c2 + rr * n_up
    p_f_up = c1 + rf * n_up
    p_f_lo = c1 + rf * n_lo
    p_r_lo = c2 + rr * n_lo

    def arc(c, r, a0, a1, n):
        return [c + r * np.array([math.cos(a), math.sin(a)]) for a in np.linspace(a0, a1, n)]

    pts = []
    pts += [p_r_up + (p_f_up - p_r_up) * t for t in np.linspace(0, 1, 40)][:-1]
    a1 = a_lo if a_lo < a_up else a_lo - 2 * math.pi
    pts += arc(c1, rf, a_up, a1, 16)[:-1]
    pts += [p_f_lo + (p_r_lo - p_f_lo) * t for t in np.linspace(0, 1, 40)][:-1]
    # rear arc wraps around the back of the sprocket (through 180 deg)
    pts += arc(c2, rr, a_lo, a_up - 2 * math.pi, 40)[:-1]
    pts = np.array(pts)
    seg = np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    n_links = int(round(total / D.CHAIN_PITCH))
    pitch = total / n_links
    verts, faces = [], []
    y0 = D.REAR_SPROCKET_Y

    def sample(s):
        s %= total
        i = np.searchsorted(cum, s) - 1
        i = max(0, min(i, len(pts) - 1))
        t = (s - cum[i]) / max(seg[i], 1e-9)
        a = pts[i]
        b = pts[(i + 1) % len(pts)]
        return a + (b - a) * t

    def add_box(center2, direction2, length, height, y_c, width, normal_side):
        d = direction2 / np.linalg.norm(direction2)
        n = np.array([-d[1], d[0]])
        base = len(verts)
        for sy in (-width / 2, width / 2):
            for sl in (-length / 2, length / 2):
                for sh in (-height / 2, height / 2):
                    p2 = center2 + d * sl + n * sh
                    verts.append((p2[0], y_c + sy, p2[1]))
        # 8 verts: index = iy*4 + il*2 + ih
        f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        for q in f:
            faces.append(tuple(base + k for k in q))

    for k in range(n_links):
        a = sample(k * pitch)
        b = sample((k + 1) * pitch)
        mid = (a + b) / 2
        dirv = b - a
        outer = k % 2 == 0
        off = 0.0105 if outer else 0.0075
        for s in (-1, 1):
            add_box(mid, dirv, pitch + 0.006, 0.0135 if outer else 0.012, y0 + s * off, 0.0016, s)
        # roller
        base = len(verts)
        rs = 8
        for s in (-1, 1):
            for j in range(rs):
                ang = 2 * math.pi * j / rs
                verts.append((a[0] + 0.0051 * math.cos(ang), y0 + s * 0.0065, a[1] + 0.0051 * math.sin(ang)))
        for j in range(rs):
            j2 = (j + 1) % rs
            faces.append((base + j, base + j2, base + rs + j2, base + rs + j))
    ch = G.mesh_obj("Chain", verts, faces, M["gold_chain"], smooth=False)
    bm = bmesh.new()
    bm.from_mesh(ch.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ch.data)
    bm.free()
    parts = [ch]
    fsp = W.sprocket("FrontSprocket", D.FRONT_SPROCKET_T, 0.0, M, "steel_dark", width=0.008, inner=0.012)
    for p in fsp:
        p.location = V((fs[0], fs[1], fs[2]))
    parts += fsp
    # sprocket cover (carbon)
    cov = []
    for a in np.linspace(math.radians(-70), math.radians(200), 24):
        cov.append((fs[0] + 0.075 * math.cos(a), fs[2] + 0.07 * math.sin(a)))
    cov.append((fs[0] - 0.08, fs[2] - 0.04))
    parts.append(G.polyline_extrude("SprocketCover", cov, 0.005, M["carbon"], plane="XZ", y0=0.125, bev=0.002))
    return parts
