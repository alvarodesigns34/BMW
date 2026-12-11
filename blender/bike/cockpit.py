"""Cockpit: clip-on handlebars, grips, levers, master cylinders, switchgear,
steering damper, brake lines (steering group) and the 6.5" TFT dashboard
(fixed to the fairing stay)."""
import math

import numpy as np

from lib import geom as G
from bike import dims as D
from bike.chassis import V, bolt


def handlebars(M):
    parts = []
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        clamp_c = D.on_fork(D.UPPER_CLAMP_T - 0.045, side)
        # clip-on clamp ring around the fork tube
        ring = G.cylinder("ClipOnClamp" + s, 0.033, 0.032, axis="Z", segs=32, mat=M["alu_black"], bev=0.002)
        G.transform_mesh(ring, V(D.AXIS_DIR).to_track_quat("Z", "X").to_matrix().to_4x4())
        ring.location = V(clamp_c)
        parts.append(ring)
        # bar: goes outward, back and down
        start = clamp_c + np.array([-0.01, side * 0.03, 0.0])
        end = start + np.array([-0.075, side * 0.215, -0.035])
        parts.append(G.tube("ClipOnBar" + s, [tuple(start), tuple(end)], 0.011, M["alu_black"]))
        d = (end - start) / np.linalg.norm(end - start)
        # grip (rubber, ribbed) on the outer 125 mm
        g0 = start + d * 0.085
        g1 = end
        rot = V(d).to_track_quat("Z", "X").to_matrix().to_4x4()
        prof = []
        Lg = float(np.linalg.norm(g1 - g0))
        for k in range(25):
            t = k / 24
            r = 0.0165 + 0.0012 * math.sin(t * math.pi * 12) ** 2 + 0.001 * (1 - t)
            prof.append((r, t * Lg))
        prof = [(0.0, 0.0)] + prof + [(0.0, Lg)]
        grip = G.revolve("Grip" + s, prof, 32, M["rubber"], axis="Z")
        G.transform_mesh(grip, rot)
        grip.location = V(g0)
        parts.append(grip)
        # bar-end weight
        be = G.cylinder("BarEnd" + s, 0.017, 0.025, axis="Z", segs=24, mat=M["alu_polished"], bev=0.002)
        G.transform_mesh(be, rot)
        be.location = V(end + d * 0.012)
        parts.append(be)
        # switch housing
        sw = G.box("SwitchGear" + s, (0.05, 0.045, 0.05), mat=M["plastic_black"], bev=0.008)
        G.transform_mesh(sw, G.frame_matrix(start + d * 0.065, np.array([1, 0, 0.2]), np.array([0, 0, 1])))
        parts.append(sw)
        # lever (brake right, clutch left): forged, ahead of the grip
        piv = start + d * 0.07 + np.array([0.04, 0, 0.005])
        tip = piv + d * 0.17 + np.array([0.015, 0, -0.02])
        lev = G.sweep("Lever" + s, [tuple(piv), tuple((piv + tip) / 2 + np.array([0.012, 0, 0])), tuple(tip)],
                      lambda t: (0.006 - 0.0015 * t, 0.009 - 0.002 * t, 3.0), M["alu_black"], n_path=12,
                      up_hint=(0, 0, 1))
        parts.append(lev)
        # master cylinder / clutch perch
        mc = G.cylinder("MasterCyl" + s, 0.013, 0.06, axis="Z", segs=24, mat=M["alu_black"], bev=0.002)
        G.transform_mesh(mc, V((1, 0, 0.0)).to_track_quat("Z", "X").to_matrix().to_4x4())
        mc.location = V(piv + np.array([-0.012, 0, 0.002]))
        parts.append(mc)
        if side < 0:
            # brake fluid reservoir (smoked cup) + hose, brake lever guard
            res = G.cylinder("BrakeReservoir", 0.017, 0.04, axis="Z", segs=24, mat=M["lens_red"], bev=0.003)
            res.location = V(start + np.array([0.02, -0.06, 0.07]))
            parts.append(res)
            parts.append(G.tube("ReservoirHose", [tuple(start + np.array([0.02, -0.06, 0.05])),
                                                  tuple(piv + np.array([0.0, 0, 0.02]))], 0.0035, M["rubber"]))
            parts.append(G.tube("LeverGuard", [tuple(end + d * 0.01 + np.array([0.0, 0, 0])),
                                               tuple(end + d * 0.015 + np.array([0.08, 0, 0.0])),
                                               tuple(end + d * 0.0 + np.array([0.13, 0.0, -0.01]))], 0.006,
                                M["alu_polished"]))
            # throttle housing
            th = G.cylinder("ThrottleHousing", 0.021, 0.03, axis="Z", segs=24, mat=M["plastic_black"])
            G.transform_mesh(th, rot)
            th.location = V(g0 - d * 0.012)
            parts.append(th)
        # brake / clutch lines
        if side < 0:
            for k, ss in enumerate((1, -1)):
                path = [tuple(piv + np.array([-0.02, 0, -0.02])),
                        tuple(D.on_fork(D.UPPER_CLAMP_T - 0.06, 0) + np.array([0.06, 0, -0.02])),
                        tuple(D.on_fork(D.LOWER_CLAMP_T - 0.03, ss) + np.array([0.05, -ss * 0.035 + ss * 0.02, 0])),
                        tuple(D.on_fork(0.30, ss) + np.array([-0.04, ss * 0.0, 0])),
                        tuple(D.on_fork(0.12, ss) + np.array([-0.075, -ss * 0.008, 0.02]))]
                parts.append(G.tube("BrakeLine%d" % k, path, 0.004, M["steel_dark"]))
        else:
            parts.append(G.tube("ClutchCable", [tuple(piv + np.array([-0.02, 0, -0.02])), (1.10, 0.16, 0.80),
                                                (0.95, 0.19, 0.62), (0.78, 0.19, 0.50)], 0.004, M["rubber"]))
    # steering damper (transverse, under the top clamp, front)
    sd_c = D.on_axis(D.UPPER_CLAMP_T - 0.03) + 0.06 * D.AXIS_NRM
    parts.append(G.cylinder("SteeringDamper", 0.012, 0.13, loc=tuple(sd_c), axis="Y", segs=24,
                            mat=M["alu_gold"], bev=0.002))
    parts.append(G.cylinder("SteeringDamperRod", 0.004, 0.17, loc=tuple(sd_c), axis="Y", segs=12, mat=M["chrome"]))
    return parts


def dashboard(M):
    parts = []
    c = np.array([1.205, 0.0, 0.985])
    face = np.array([-0.62, 0.0, 0.78])  # faces the rider (back & up)
    face /= np.linalg.norm(face)
    up = np.array([0.78, 0.0, 0.62])
    housing = G.box("DashHousing", (0.17, 0.11, 0.03), mat=M["plastic_black"], bev=0.01)
    # local: X = lateral width -> use Y world; build frame where local Z = face normal
    Mx = G.frame_matrix(c, np.array([0, 1.0, 0]), face)
    G.transform_mesh(housing, Mx)
    parts.append(housing)
    scr = G.box("DashScreen", (0.148, 0.092, 0.002), mat=M["dash"])
    # UV: box projection already maps a face; remap screen UV to 0..1 on the front face
    me = scr.data
    uvl = me.uv_layers[0]
    for poly in me.polygons:
        for li, vi in zip(poly.loop_indices, poly.vertices):
            co = me.vertices[vi].co
            uvl.data[li].uv = (0.5 - co.x / 0.148, 0.5 + co.y / 0.092)
    G.transform_mesh(scr, Mx @ G.Matrix.Translation((0, 0, 0.0155)))
    parts.append(scr)
    # visor over the screen
    visor = G.box("DashVisor", (0.172, 0.012, 0.03), mat=M["plastic_black"], bev=0.004)
    G.transform_mesh(visor, Mx @ G.Matrix.Translation((0, 0.055, 0.02)))
    parts.append(visor)
    # stay bracket
    parts.append(G.tube("DashStay", [(1.25, 0, 0.95), (1.32, 0, 0.90), (1.37, 0, 0.84)], 0.006, M["alu_black"]))
    return parts
