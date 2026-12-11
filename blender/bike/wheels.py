"""Wheels: M carbon wheels, sport tyres, floating brake discs, sprockets."""
import math

import bmesh
import bpy
import numpy as np

from lib import geom as G
from bike import dims as D


def boolean_diff(target, cutter, solver="MANIFOLD"):
    m = target.modifiers.new("Bool", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.object = cutter
    try:
        m.solver = solver
    except TypeError:
        m.solver = "EXACT"
    G.apply_all(target)
    me = cutter.data
    bpy.data.objects.remove(cutter)
    bpy.data.meshes.remove(me)


def hole_cutter(name, positions, r, depth, axis="Y", segs=16):
    """Single mesh of many cylinders, used as boolean cutter."""
    verts, faces = [], []
    for (px, py, pz) in positions:
        base = len(verts)
        for k in range(segs):
            a = 2 * math.pi * k / segs
            c, s = math.cos(a) * r, math.sin(a) * r
            for h in (-depth / 2, depth / 2):
                if axis == "Y":
                    verts.append((px + c, py + h, pz + s))
        for k in range(segs):
            k2 = (k + 1) % segs
            faces.append((base + 2 * k, base + 2 * k2, base + 2 * k2 + 1, base + 2 * k + 1))
        faces.append(tuple(base + 2 * k for k in range(segs))[::-1])
        faces.append(tuple(base + 2 * k + 1 for k in range(segs)))
    ob = G.mesh_obj(name, verts, faces, None, smooth=False)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


# --------------------------------------------------------------------------- tyre
def tyre(name, R, W, rim_w, M, segs=128):
    rb = D.RIM_R
    h = R - rb
    r_mid = rb + 0.42 * h
    # sidewall (bead -> widest point), smooth outward bulge
    side = []
    for t in np.linspace(0, 1, 7):
        r = rb + (r_mid - rb) * t
        a = rim_w / 2 + 0.004 + (W / 2 - rim_w / 2 - 0.004) * math.sin(t * math.pi / 2) ** 0.8
        side.append((r, a))
    # crown: superellipse quarter from widest point to centre line (round sport profile)
    crown = []
    n = 2.15
    for t in np.linspace(0, 1, 22):
        th = t * math.pi / 2
        a = (W / 2) * math.cos(th) ** (2 / n)
        r = r_mid + (R - r_mid) * math.sin(th) ** (2 / n)
        crown.append((r, a))
    crown_full = [(r, -a) for r, a in crown] + [(r, a) for r, a in crown[::-1][1:]]
    tread = G.revolve(name + "_Tread", crown_full, segs, M["tire"], axis="Y", uv_scale=1.0)
    sw_l = G.revolve(name + "_SidewallL", side, segs, M["sidewall"], axis="Y", uv_scale=4.0)
    sw_r = G.revolve(name + "_SidewallR", [(r, -a) for r, a in side], segs, M["sidewall"], axis="Y",
                     uv_scale=4.0)
    for ob in (sw_l, sw_r):
        # sidewall UV: u around, v radial -> map lettering band
        pass
    return [tread, sw_l, sw_r]


# --------------------------------------------------------------------------- carbon rim
def rim(name, rim_w, M, hub_w, n_spokes=5, segs=128, offset=0.0, spoke_twist=0.0):
    rb = D.RIM_R
    w = rim_w / 2
    prof = [
        (rb - 0.030, -w + 0.006), (rb - 0.004, -w - 0.001), (rb + 0.013, -w - 0.003),
        (rb + 0.016, -w + 0.002), (rb + 0.010, -w + 0.006), (rb + 0.001, -w + 0.009),
        (rb - 0.002, -w + 0.022), (rb - 0.022, -w * 0.30), (rb - 0.024, 0.0),
        (rb - 0.022, w * 0.30), (rb - 0.002, w - 0.022), (rb + 0.001, w - 0.009),
        (rb + 0.010, w - 0.006), (rb + 0.016, w - 0.002), (rb + 0.013, w + 0.003),
        (rb - 0.004, w + 0.001), (rb - 0.030, w - 0.006), (rb - 0.040, w * 0.4),
        (rb - 0.042, 0.0), (rb - 0.040, -w * 0.4), (rb - 0.030, -w + 0.006),
    ]
    rim_ob = G.revolve(name + "_Rim", prof, segs, M["carbon"], axis="Y", uv_scale=12)
    G.subsurf(rim_ob, 1, 2)
    parts = [rim_ob]
    # hub
    hr = 0.052
    hub_prof = [(0.016, -hub_w / 2), (0.034, -hub_w / 2), (0.040, -hub_w / 2 + 0.006),
                (hr, -hub_w * 0.22), (hr + 0.004, 0.0), (hr, hub_w * 0.22),
                (0.040, hub_w / 2 - 0.006), (0.034, hub_w / 2), (0.016, hub_w / 2),
                (0.016, -hub_w / 2)]
    hub = G.revolve(name + "_Hub", hub_prof, 64, M["carbon"], axis="Y", uv_scale=4)
    G.subsurf(hub, 1, 2)
    parts.append(hub)
    bearing = G.revolve(name + "_HubAlu", [(0.010, -hub_w / 2 - 0.004), (0.020, -hub_w / 2 - 0.004),
                                           (0.020, hub_w / 2 + 0.004), (0.010, hub_w / 2 + 0.004)],
                        48, M["alu_polished"], axis="Y")
    parts.append(bearing)
    # spokes: lofted, slightly swept, widening into the rim with fillets
    r0, r1 = hr - 0.004, rb - 0.036
    nv, nu = 14, 16
    for k in range(n_spokes):
        base_ang = 2 * math.pi * k / n_spokes
        P = np.zeros((nv, nu, 3))
        for j in range(nv):
            t = j / (nv - 1)
            r = r0 + (r1 - r0) * t
            ang = base_ang + spoke_twist * t ** 1.5
            width = 0.040 - 0.016 * math.sin(t * math.pi) ** 0.6 + 0.030 * t ** 6
            thick = 0.034 - 0.012 * t + 0.010 * t ** 6
            for i in range(nu):
                th = 2 * math.pi * i / nu
                yv, zv = G.superellipse(np.array([th]), thick / 2, width / 2, 2.6)
                # local: radial dir (cos,sin) in XZ plane, tangential (-sin, cos)
                ca, sa = math.cos(ang), math.sin(ang)
                x = ca * r - sa * zv[0]
                z = sa * r + ca * zv[0]
                P[j, i] = (x, yv[0] + offset, z)
        sp = G.surface(name + "_Spoke%d" % k, P, M["carbon"], wrap_u=True, uv=True)
        G.subsurf(sp, 1, 2)
        parts.append(sp)
    # valve stem
    vs = G.cylinder(name + "_Valve", 0.004, 0.03, loc=(0, 0, rb - 0.04), axis="Z", mat=M["alu_black"])
    vs.rotation_euler = (0.0, math.radians(30), 0.0)
    parts.append(vs)
    # M tricolour pin-stripe on rim edge (left side), painted
    for i, key in enumerate(("paint_mblue", "paint_black", "paint_mred")):
        pass
    return parts


# --------------------------------------------------------------------------- discs
def floating_disc(name, R_out, R_in, y, M, holes=True, n_bob=10, carrier_r=None, thick=0.0055):
    w = thick
    ring = G.revolve(name + "_Rotor",
                     [(R_in, y - w / 2), (R_out - 0.001, y - w / 2), (R_out, y - w / 2 + 0.001),
                      (R_out, y + w / 2 - 0.001), (R_out - 0.001, y + w / 2), (R_in, y + w / 2),
                      (R_in, y - w / 2)], 128, M["steel"], axis="Y", smooth=False, uv_scale=1)
    G.smooth_by_angle(ring, 30)
    if holes:
        pos = []
        rows = [(R_in + (R_out - R_in) * f) for f in (0.30, 0.52, 0.74)]
        n_per = 24
        for k in range(n_per):
            for ri, rr in enumerate(rows):
                a = 2 * math.pi * (k + ri * 0.33) / n_per
                pos.append((rr * math.cos(a), y, rr * math.sin(a)))
        cut = hole_cutter(name + "_holes", pos, 0.0034, w * 3)
        boolean_diff(ring, cut)
    parts = [ring]
    # carrier / spider
    cr = carrier_r or R_in + 0.006
    spider_pts = []
    n_arms = n_bob // 2 if n_bob >= 8 else n_bob
    nseg = 180
    for k in range(nseg):
        a = 2 * math.pi * k / nseg
        lobe = 0.5 + 0.5 * math.cos(a * n_bob - math.pi)  # arms aligned with bobbins
        r = 0.050 + (cr + 0.004 - 0.050) * lobe ** 4
        r = max(r, 0.056)
        spider_pts.append((r * math.cos(a), r * math.sin(a)))
    sp = G.polyline_extrude(name + "_Carrier", spider_pts, 0.006, M["alu_black"], plane="XZ", y0=y,
                            bev=0.0012)
    parts.append(sp)
    # bobbins
    for k in range(n_bob):
        a = 2 * math.pi * k / n_bob + math.pi / n_bob
        rr = R_in + 0.001
        b = G.cylinder(name + "_Bobbin%d" % k, 0.0065, w + 0.006,
                       loc=(rr * math.cos(a), y, rr * math.sin(a)), axis="Y", segs=20,
                       mat=M["alu_polished"])
        parts.append(b)
    # disc bolts
    for k in range(6):
        a = 2 * math.pi * k / 6
        rr = 0.045
        b = G.cylinder(name + "_Bolt%d" % k, 0.0045, 0.006,
                       loc=(rr * math.cos(a), y + math.copysign(0.004, y), rr * math.sin(a)),
                       axis="Y", segs=6, mat=M["steel_dark"])
        parts.append(b)
    return parts


def solid_disc(name, R_out, R_in, y, M, thick=0.005):
    ring = G.revolve(name + "_Rotor",
                     [(R_in, y - thick / 2), (R_out, y - thick / 2), (R_out, y + thick / 2),
                      (R_in, y + thick / 2), (R_in, y - thick / 2)], 96, M["steel"], axis="Y",
                     smooth=False)
    G.smooth_by_angle(ring, 30)
    pos = []
    for k in range(18):
        a = 2 * math.pi * k / 18
        for rr in (R_in + (R_out - R_in) * 0.38, R_in + (R_out - R_in) * 0.7):
            a2 = a + (0.17 if rr > R_in + (R_out - R_in) * 0.5 else 0)
            pos.append((rr * math.cos(a2), y, rr * math.sin(a2)))
    boolean_diff(ring, hole_cutter(name + "_holes", pos, 0.003, thick * 3))
    hub = G.revolve(name + "_Hat", [(0.03, y - 0.004), (R_in + 0.004, y - 0.004),
                                    (R_in + 0.004, y + 0.004), (0.03, y + 0.004), (0.03, y - 0.004)],
                    48, M["alu_black"], axis="Y", smooth=False)
    return [ring, hub]


# --------------------------------------------------------------------------- sprocket
def sprocket(name, teeth, y, M, mat_key="alu_black", width=0.006, spokes=0, inner=0.03):
    p = D.CHAIN_PITCH
    R = D.sprocket_radius(teeth)
    roller = 0.0102 / 2
    pts = []
    per = 12
    for k in range(teeth):
        for j in range(per):
            a = 2 * math.pi * (k + j / per) / teeth
            ph = j / per  # 0 = between rollers (tooth tip), 0.5 = roller seat
            seat = math.cos(ph * 2 * math.pi)
            r = R + 0.0055 * seat - (0.0 if seat > 0 else 0.0)
            r = R - roller + 0.0002 + (0.0085 * max(seat, 0) ** 0.7) if seat > 0 else R - roller * (0.6 + 0.4 * -seat)
            pts.append((r * math.cos(a), r * math.sin(a)))
    sp = G.polyline_extrude(name, pts, width, M[mat_key], plane="XZ", y0=y)
    G.smooth_by_angle(sp, 30)
    parts = [sp]
    if spokes:
        # lightening windows (rear sprocket)
        cut_pts = []
        verts, faces = [], []
        for k in range(spokes):
            a0 = 2 * math.pi * k / spokes + 0.12
            a1 = 2 * math.pi * (k + 1) / spokes - 0.12
            outline = []
            for t in np.linspace(a0, a1, 10):
                outline.append((math.cos(t) * (R - 0.022), math.sin(t) * (R - 0.022)))
            for t in np.linspace(a1, a0, 10):
                ri = inner + 0.026
                outline.append((math.cos(t) * ri, math.sin(t) * ri))
            cut = G.polyline_extrude(name + "_win%d" % k, outline, width * 3, None, plane="XZ", y0=y)
            boolean_diff(sp, cut)
    hole = hole_cutter(name + "_bore", [(0, y, 0)], inner, width * 3, segs=48)
    boolean_diff(sp, hole)
    return parts


# --------------------------------------------------------------------------- assemblies
def front_wheel(M):
    parts = []
    parts += tyre("FrontTyre", D.R_FRONT, D.FRONT_TYRE_W, D.FRONT_RIM_W, M)
    parts += rim("FrontWheel", D.FRONT_RIM_W, M, hub_w=0.13, n_spokes=5, spoke_twist=0.10)
    for side in (1, -1):
        parts += floating_disc("FrontDisc%s" % ("L" if side > 0 else "R"), D.FRONT_DISC_R, 0.118,
                               side * 0.069, M)
    axle = G.cylinder("FrontAxle", 0.0125, 0.25, axis="Y", mat=M["alu_polished"], segs=24)
    parts.append(axle)
    for side in (1, -1):
        nut = G.cylinder("FrontAxleCap%d" % side, 0.016, 0.012, loc=(0, side * 0.131, 0), axis="Y",
                         segs=6, mat=M["alu_black"], bev=0.001)
        parts.append(nut)
    return parts


def rear_wheel(M):
    parts = []
    parts += tyre("RearTyre", D.R_REAR, D.REAR_TYRE_W, D.REAR_RIM_W, M)
    parts += rim("RearWheel", D.REAR_RIM_W, M, hub_w=0.16, n_spokes=5, spoke_twist=-0.12)
    parts += solid_disc("RearDisc", D.REAR_DISC_R, 0.070, -0.085, M)
    parts += sprocket("RearSprocket", D.REAR_SPROCKET_T, D.REAR_SPROCKET_Y, M, "alu_polished",
                      spokes=6, inner=0.045)
    carrier = G.revolve("SprocketCarrier", [(0.03, 0.06), (0.06, 0.06), (0.06, 0.095), (0.03, 0.095),
                                            (0.03, 0.06)], 48, M["alu_black"], axis="Y", smooth=False)
    parts.append(carrier)
    for k in range(6):
        a = 2 * math.pi * k / 6
        parts.append(G.cylinder("SprocketNut%d" % k, 0.006, 0.008,
                                loc=(0.052 * math.cos(a), D.REAR_SPROCKET_Y + 0.006, 0.052 * math.sin(a)),
                                axis="Y", segs=6, mat=M["steel_dark"]))
    axle = G.cylinder("RearAxle", 0.0125, 0.30, axis="Y", mat=M["alu_polished"], segs=24)
    parts.append(axle)
    for side in (1, -1):
        parts.append(G.cylinder("RearAxleNut%d" % side, 0.019, 0.014, loc=(0, side * 0.152, 0), axis="Y",
                                segs=6, mat=M["alu_black"], bev=0.001))
    return parts
