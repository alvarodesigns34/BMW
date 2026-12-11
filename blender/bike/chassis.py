"""Chassis: aluminium bridge frame, subframe, swingarm, USD fork, triple clamps,
radial M brake calipers, rear shock & linkage, rearsets, side stand."""
import math

import numpy as np
from mathutils import Matrix, Vector

from lib import geom as G
from bike import dims as D


def V(a):
    return Vector((float(a[0]), float(a[1]), float(a[2])))


def bolt(name, loc, direction, M, r=0.005, length=0.012, mat="steel_dark"):
    """Hex socket bolt head oriented along direction."""
    b = G.cylinder(name, r, length, axis="Z", segs=6, mat=M[mat])
    rot = Vector(direction).normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    G.transform_mesh(b, rot)
    b.location = loc
    return b


# --------------------------------------------------------------------------- frame
def frame(M):
    parts = []
    head_c = D.on_axis(0.565)
    for side in (1, -1):
        path = [
            (head_c[0] - 0.02, side * 0.045, head_c[2] + 0.01),
            (1.11, side * 0.125, 0.765),
            (0.98, side * 0.165, 0.70),
            (0.82, side * 0.168, 0.645),
            (0.69, side * 0.160, 0.610),
            (0.640, side * 0.150, 0.540),
            (0.625, side * 0.145, 0.440),
        ]

        def sec(t):
            h = 0.046 - 0.014 * t + 0.02 * max(0, t - 0.8)
            return (0.017, h, 4.0)

        sp = G.sweep("FrameSpar%s" % ("L" if side > 0 else "R"), path, sec, M["alu"], n_path=36,
                     up_hint=(0, 1, 0))
        G.subsurf(sp, 1, 2)
        parts.append(sp)
        # pivot plate (cast section around swingarm pivot)
        plate = [(0.69, 0.60), (0.58, 0.58), (0.54, 0.46), (0.545, 0.33), (0.62, 0.30), (0.70, 0.38),
                 (0.70, 0.52)]
        pl = G.polyline_extrude("FramePivotPlate%s" % ("L" if side > 0 else "R"), plate, 0.026,
                                M["alu"], plane="XZ", y0=side * 0.142, bev=0.006)
        parts.append(pl)
        # pivot bolt head & cap
        parts.append(G.cylinder("PivotCap%s" % side, 0.022, 0.01,
                                loc=(D.SWINGARM_PIVOT[0], side * 0.16, D.SWINGARM_PIVOT[2]), axis="Y",
                                segs=32, mat=M["alu_black"], bev=0.002))
        # engine hanger bolts
        for (x, z) in ((0.98, 0.67), (0.67, 0.56), (0.60, 0.33)):
            parts.append(bolt("FrameBolt", (x, side * 0.186 if x > 0.9 else side * 0.158, z),
                              (0, side, 0), M, r=0.008, length=0.008))
    # headstock
    hs = G.cylinder("Headstock", 0.032, 0.15, axis="Z", segs=32, mat=M["alu"])
    G.transform_mesh(hs, V(D.AXIS_DIR).to_track_quat("Z", "Y").to_matrix().to_4x4())
    hs.location = V(head_c)
    G.bevel(hs, 0.004, 2)
    parts.append(hs)
    # upper cross member behind the airbox & lower cross member
    parts.append(G.cylinder("FrameCross", 0.018, 0.30, loc=(0.66, 0, 0.60), axis="Y", segs=24,
                            mat=M["alu"]))
    parts.append(G.cylinder("FrameCrossLow", 0.016, 0.28, loc=(0.60, 0, 0.32), axis="Y", segs=24,
                            mat=M["alu"]))
    return parts


def subframe(M):
    parts = []
    for side in (1, -1):
        up = [(0.66, side * 0.125, 0.64), (0.40, side * 0.10, 0.79), (0.05, side * 0.07, 0.88),
              (-0.12, side * 0.055, 0.92)]
        lo = [(0.60, side * 0.13, 0.50), (0.35, side * 0.105, 0.70), (0.10, side * 0.075, 0.84)]
        parts.append(G.tube("SubframeUpper%s" % side, up, 0.012, M["alu_black"]))
        parts.append(G.tube("SubframeLower%s" % side, lo, 0.010, M["alu_black"]))
    parts.append(G.cylinder("SubframeCross", 0.009, 0.13, loc=(0.18, 0, 0.84), axis="Y",
                            mat=M["alu_black"]))
    return parts


# --------------------------------------------------------------------------- swingarm
def swingarm(M):
    """Built in world space; caller parents to a pivot empty."""
    parts = []
    piv = D.SWINGARM_PIVOT
    ax = D.A_REAR
    for side in (1, -1):
        y0, y1 = side * 0.125, side * 0.135
        path = [(piv[0] + 0.02, y0, piv[2]), (piv[0] - 0.12, y0 + side * 0.01, piv[2] - 0.012),
                (0.25, y1, 0.36), (ax[0] + 0.035, y1, ax[2] + 0.004)]

        def sec(t, side=side):
            h = 0.058 - 0.026 * t
            w = 0.024 - 0.004 * t
            return (w, h, 3.2)

        arm = G.sweep("SwingarmArm%s" % ("L" if side > 0 else "R"), path, sec, M["alu"], n_path=30)
        G.subsurf(arm, 1, 2)
        parts.append(arm)
        # chain adjuster block + axle plate
        blk = G.box("SwingarmAdjuster%s" % side, (0.07, 0.014, 0.04), loc=(0.012, side * 0.152, ax[2]),
                    mat=M["alu_black"], bev=0.003)
        parts.append(blk)
        parts.append(bolt("AdjBolt%s" % side, (-0.03, side * 0.152, ax[2]), (-1, 0, 0), M, r=0.005,
                          length=0.02, mat="steel"))
    # right-hand underbrace (banana style lower truss)
    brace = [(piv[0] - 0.05, -0.128, piv[2] - 0.05), (0.38, -0.132, 0.28), (0.16, -0.135, 0.30),
             (0.05, -0.135, 0.315)]
    parts.append(G.sweep("SwingarmBrace", brace, lambda t: (0.016, 0.022 - 0.006 * t, 3.0), M["alu"],
                         n_path=24))
    # pivot tube and cross members
    parts.append(G.cylinder("SwingarmPivotTube", 0.028, 0.27, loc=tuple(piv), axis="Y", segs=32,
                            mat=M["alu"]))
    parts.append(G.sweep("SwingarmCross", [(piv[0] - 0.10, 0.12, piv[2] - 0.02), (piv[0] - 0.10, 0, piv[2] - 0.035),
                                           (piv[0] - 0.10, -0.12, piv[2] - 0.02)],
                         lambda t: (0.035, 0.022, 3.0), M["alu"], n_path=12, up_hint=(1, 0, 0)))
    # linkage rocker under the swingarm (full floater pro)
    parts.append(G.box("ShockLinkRocker", (0.07, 0.05, 0.03), loc=(0.47, 0, 0.30), mat=M["alu_black"],
                       bev=0.004))
    # chain guide / slider (on the left arm)
    parts.append(G.box("ChainSlider", (0.16, 0.012, 0.016), loc=(0.50, 0.112, 0.40), mat=M["plastic_black"],
                       bev=0.004, rot=(0, math.radians(-8), 0)))
    # carbon chain guard (upper) on left
    cg = [(0.48, 0.47), (0.12, 0.43), (0.08, 0.455), (0.46, 0.50)]
    parts.append(G.polyline_extrude("ChainGuard", cg, 0.004, M["carbon"], plane="XZ", y0=0.112, bev=0.0015))
    # rear hugger (carbon) above the tyre
    hug = []
    for a in np.linspace(math.radians(40), math.radians(115), 20):
        hug.append([math.cos(a) * (D.R_REAR + 0.03), math.sin(a) * (D.R_REAR + 0.03) + ax[2]])
    P = np.array([[[x, y, z] for y in np.linspace(-0.11, 0.11, 8)] for x, z in hug])
    hg = G.surface("RearHugger", P, M["carbon"])
    G.solidify(hg, 0.003)
    G.subsurf(hg, 1, 2)
    parts.append(hg)
    # rear brake caliper (2-piston) under the right arm, with hanger
    c = G.box("RearCaliper", (0.07, 0.03, 0.04), loc=(0.06, -0.085, ax[2] - 0.085), mat=M["alu_blue"],
              bev=0.006, rot=(0, math.radians(-30), 0))
    parts.append(c)
    parts.append(G.box("RearCaliperHanger", (0.13, 0.008, 0.028), loc=(0.09, -0.107, ax[2] - 0.04),
                       mat=M["alu_black"], bev=0.003, rot=(0, math.radians(-35), 0)))
    return parts


# --------------------------------------------------------------------------- shock
def rear_shock(M):
    parts = []
    top = np.array([0.60, 0.0, 0.64])
    bot = np.array([0.50, 0.0, 0.33])
    d = top - bot
    L = np.linalg.norm(d)
    rot = V(d / L).to_track_quat("Z", "Y").to_matrix().to_4x4()

    def place(ob, t):
        G.transform_mesh(ob, rot)
        ob.location = V(bot + d * t)
        return ob

    body = G.cylinder("ShockBody", 0.022, L * 0.55, axis="Z", segs=32, mat=M["alu_black"], bev=0.002)
    parts.append(place(body, 0.66))
    rod = G.cylinder("ShockRod", 0.008, L * 0.4, axis="Z", segs=16, mat=M["chrome"])
    parts.append(place(rod, 0.25))
    # coil spring
    pts = []
    turns = 7
    zc0, zc1 = 0.08 * L, 0.62 * L
    for i in range(turns * 24 + 1):
        a = 2 * math.pi * i / 24
        z = zc0 + (zc1 - zc0) * i / (turns * 24)
        pts.append((0.031 * math.cos(a), 0.031 * math.sin(a), z))
    spring = G.tube("ShockSpring", pts, 0.0055, M["alu_gold"], res=1, bevel_res=4)
    G.transform_mesh(spring, rot)
    spring.location = V(bot)
    parts.append(spring)
    reservoir = G.cylinder("ShockReservoir", 0.016, 0.08, axis="Z", segs=24, mat=M["alu_blue"], bev=0.002)
    parts.append(place(reservoir, 0.85))
    reservoir.location.y = 0.045
    for t in (0.0, 1.0):
        eye = G.cylinder("ShockEye", 0.013, 0.03, axis="Y", segs=20, mat=M["alu_black"])
        eye.location = V(bot + d * t)
        parts.append(eye)
    return parts


# --------------------------------------------------------------------------- fork (steering group)
def fork_upper(M):
    """Outer tubes, clamps, caps: rotate with steering, fixed in suspension."""
    parts = []
    rot = V(D.AXIS_DIR).to_track_quat("Z", "X").to_matrix().to_4x4()
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        t0, t1 = 0.235, D.FORK_TOP_T
        prof = [(0.0, 0.0), (0.0262, 0.0), (0.0275, 0.01), (0.0282, 0.10), (0.0282, t1 - t0 - 0.03),
                (0.0262, t1 - t0 - 0.01), (0.0262, t1 - t0), (0.0, t1 - t0)]
        tube = G.revolve("ForkOuter" + s, prof, 48, M["alu_black"], axis="Z")
        G.smooth_by_angle(tube, 40)
        G.transform_mesh(tube, rot)
        tube.location = V(D.on_fork(t0, side))
        parts.append(tube)
        # gold-anodised preload/damping adjusters on fork cap
        cap = G.cylinder("ForkCap" + s, 0.017, 0.016, axis="Z", segs=6, mat=M["alu_gold"], bev=0.0015)
        G.transform_mesh(cap, rot)
        cap.location = V(D.on_fork(t1 + 0.006, side))
        parts.append(cap)
        adj = G.cylinder("ForkAdjuster" + s, 0.007, 0.012, axis="Z", segs=16,
                         mat=M["alu_blue"] if side > 0 else M["alu_red"])
        G.transform_mesh(adj, rot)
        adj.location = V(D.on_fork(t1 + 0.018, side))
        parts.append(adj)
        # wear ring / dust seal at the bottom of the outer tube
        seal = G.cylinder("ForkSeal" + s, 0.0285, 0.012, axis="Z", segs=40, mat=M["rubber"])
        G.transform_mesh(seal, rot)
        seal.location = V(D.on_fork(t0 + 0.006, side))
        parts.append(seal)
    # triple clamps: plates perpendicular to steering axis
    for name, t, thick in (("LowerTripleClamp", D.LOWER_CLAMP_T, 0.030), ("UpperTripleClamp", D.UPPER_CLAMP_T, 0.020)):
        # outline in local (forward, lateral) coords: clamp bosses around both
        # tubes, joined by a rear bulge around the steering stem
        stem = -D.FORK_OFFSET  # stem position along forward axis relative to tubes
        left = [(0.036 * math.cos(a), D.FORK_Y + 0.036 * math.sin(a)) for a in np.linspace(-0.0, math.pi, 14)]
        right = [(0.036 * math.cos(a), -D.FORK_Y + 0.036 * math.sin(a)) for a in np.linspace(math.pi, 2 * math.pi, 14)]
        outline = [(0.036, -D.FORK_Y)] + [(0.030, 0.0)] + left + [(stem - 0.04, 0.045), (stem - 0.048, 0.0),
                                                                   (stem - 0.04, -0.045)] + right
        # dedupe consecutive near points
        clean = []
        for p in outline:
            if not clean or (abs(p[0] - clean[-1][0]) + abs(p[1] - clean[-1][1])) > 1e-4:
                clean.append(p)
        if abs(clean[0][0] - clean[-1][0]) + abs(clean[0][1] - clean[-1][1]) < 1e-4:
            clean.pop()
        plate = G.polyline_extrude(name, clean, thick, M["alu_black"] if "Lower" in name else M["alu"],
                                   plane="XY", bev=0.003)
        # local X = forward normal of axis, Y = lateral, Z = axis
        Mx = G.frame_matrix(D.A_FRONT + t * D.AXIS_DIR, D.AXIS_NRM, D.AXIS_DIR)
        G.transform_mesh(plate, Mx)
        parts.append(plate)
    # steering stem nut on top clamp
    nut = G.cylinder("StemNut", 0.019, 0.012, axis="Z", segs=6, mat=M["alu_polished"], bev=0.001)
    G.transform_mesh(nut, rot)
    nut.location = V(D.STEER_P0 + (D.UPPER_CLAMP_T + 0.016 + 0.0) * D.AXIS_DIR)
    parts.append(nut)
    # pinch bolts on clamps
    for side in (1, -1):
        for t in (D.LOWER_CLAMP_T, D.UPPER_CLAMP_T):
            p = D.on_fork(t, side) - 0.038 * D.AXIS_NRM
            parts.append(bolt("ClampBolt", tuple(p + np.array([0, side * 0.03, 0])), (0, side, 0), M, r=0.004,
                              length=0.01, mat="alu_polished"))
    return parts


def fork_lower(M):
    """Stanchions, axle feet, caliper mounts, calipers, fender: move with suspension."""
    parts = []
    rot = V(D.AXIS_DIR).to_track_quat("Z", "X").to_matrix().to_4x4()
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        st = G.cylinder("ForkStanchion" + s, 0.0225, 0.27, axis="Z", segs=40, mat=M["fork_dlc"])
        G.transform_mesh(st, rot)
        st.location = V(D.on_fork(0.175, side))
        parts.append(st)
        # axle foot: machined block with radial caliper lugs behind the leg
        foot = G.sweep("ForkFoot" + s, [tuple(D.on_fork(-0.03, side)), tuple(D.on_fork(0.03, side)),
                                        tuple(D.on_fork(0.07, side))],
                       lambda t: (0.026 - 0.003 * t, 0.029 - 0.004 * t, 3.0), M["alu_black"], n_path=10,
                       up_hint=(0, 1, 0))
        G.subsurf(foot, 1, 2)
        parts.append(foot)
        # caliper (radial monoblock, M blue) sits behind the fork leg on the disc
        ang = math.radians(168)  # measured from +X around Y (in XZ plane), i.e. behind axle, slightly up
        rc = 0.138
        y_disc = side * 0.069
        arc = []
        for k, a in enumerate(np.linspace(ang - 0.42, ang + 0.42, 9)):
            arc.append((D.A_FRONT[0] + rc * math.cos(a), y_disc + side * 0.004, D.A_FRONT[2] + rc * math.sin(a)))
        cal = G.sweep("FrontCaliper" + s, arc, lambda t: (0.036, 0.030 + 0.004 * math.sin(t * math.pi), 4.0),
                      M["alu_blue"], n_path=18, up_hint=(0, 1, 0))
        G.subsurf(cal, 1, 2)
        parts.append(cal)
        # pads visible inside slot
        pad = G.sweep("BrakePad" + s, arc[2:7], lambda t: (0.008, 0.022, 4.0), M["brake_pad"], n_path=8,
                      up_hint=(0, 1, 0))
        pad.location.y = 0
        parts.append(pad)
        # radial mount lugs + bolts (bolts point along radial direction)
        for da in (-0.33, 0.33):
            a = ang + da
            pin = np.array([D.A_FRONT[0] + (rc + 0.032) * math.cos(a), side * 0.09,
                            D.A_FRONT[2] + (rc + 0.032) * math.sin(a)])
            lug = G.sweep("CaliperLug", [tuple(D.on_fork(0.02, side) + np.array([0, -side * 0.01, 0])), tuple(pin)],
                          lambda t: (0.008, 0.011, 3.0), M["alu_black"], n_path=4, up_hint=(0, 1, 0),
                          smooth_path=False)
            parts.append(lug)
            parts.append(bolt("CaliperBolt", tuple(pin), (math.cos(a), 0, math.sin(a)), M, r=0.0055, length=0.016,
                              mat="alu_polished"))
        # M logo plate on caliper (white 'M' printed) -> small decal quad
        # brake line banjo
        parts.append(G.cylinder("Banjo" + s, 0.007, 0.012,
                                loc=(arc[-1][0], side * 0.098, arc[-1][2] + 0.012), axis="Y", segs=6,
                                mat=M["alu_polished"]))
        # axle pinch bolts
        for dz in (-0.012, 0.012):
            p = D.on_fork(dz, side) - 0.03 * D.AXIS_NRM
            parts.append(bolt("AxleClampBolt", tuple(p + np.array([0, side * 0.012, 0])), (-1, 0, 0), M, r=0.004,
                              length=0.012, mat="steel"))
    # front fender (carbon) bolted to the fork feet
    fend = []
    R = D.R_FRONT + 0.028
    for a in np.linspace(math.radians(30), math.radians(150), 26):
        fend.append((D.A_FRONT[0] + R * math.cos(a) * 1.0, D.A_FRONT[2] + R * math.sin(a)))
    P = []
    for (x, z) in fend:
        row = []
        for y in np.linspace(-0.085, 0.085, 10):
            dz = -0.02 * (abs(y) / 0.085) ** 3
            row.append((x, y, z + dz))
        P.append(row)
    fe = G.surface("FrontFender", P, M["carbon"])
    G.solidify(fe, 0.003)
    G.subsurf(fe, 1, 2)
    parts.append(fe)
    return parts


# --------------------------------------------------------------------------- rearsets & stand
def rearsets(M):
    parts = []
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        plate = [(0.60, 0.50), (0.53, 0.50), (0.44, 0.40), (0.42, 0.36), (0.47, 0.35), (0.57, 0.43)]
        parts.append(G.polyline_extrude("RearsetPlate" + s, plate, 0.008, M["alu_polished"], plane="XZ",
                                        y0=side * 0.168, bev=0.002))
        peg = G.cylinder("Footpeg" + s, 0.011, 0.075, loc=(0.445, side * 0.212, 0.38), axis="Y", segs=12,
                         mat=M["alu_black"])
        parts.append(peg)
        # knurl rings on peg
        for k in range(5):
            parts.append(G.cylinder("PegKnurl", 0.0125, 0.004, loc=(0.445, side * (0.19 + k * 0.01), 0.38),
                                    axis="Y", segs=10, mat=M["alu_black"]))
        # lever: gear (left) / brake (right), pointing forward from pivot
        lever = [(0.455, side * 0.195, 0.395), (0.52, side * 0.20, 0.36), (0.585, side * 0.205, 0.355)]
        parts.append(G.tube("Lever" + s, lever, 0.0055, M["alu_polished"], radii=[0.007, 0.005, 0.005]))
        parts.append(G.cylinder("LeverTip" + s, 0.008, 0.03, loc=(0.585, side * 0.215, 0.355), axis="Y",
                                segs=12, mat=M["alu_black"]))
    # quickshifter linkage rod on the left
    parts.append(G.tube("ShiftRod", [(0.56, 0.19, 0.38), (0.63, 0.16, 0.42), (0.67, 0.135, 0.44)], 0.004,
                        M["steel"]))
    # rear brake master cylinder on the right
    parts.append(G.cylinder("RearMaster", 0.009, 0.055, loc=(0.50, -0.185, 0.43), axis="Z", segs=16,
                            mat=M["alu_black"]))
    # side stand (folded) on the left
    parts.append(G.tube("SideStand", [(0.62, 0.15, 0.30), (0.45, 0.165, 0.30), (0.30, 0.17, 0.315)], 0.009,
                        M["alu_black"]))
    return parts
