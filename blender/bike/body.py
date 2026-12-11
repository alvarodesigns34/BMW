"""Bodywork: front fairing panels, windscreen, headlights, M Winglets,
tank, seat, tail, belly pan, mirrors, number-plate holder and conformal decals.

Each bodywork assembly is a parametric surface S(x, theta): at station x the
cross-section is a superellipse with independent upper/lower half heights,
exponents and tapers, all interpolated smoothly (PCHIP) between key stations.
Individual panels are rectangular (x, theta) windows of that surface, so
adjacent panels are perfectly continuous and separated by realistic gaps.
"""
import math

import bpy
import numpy as np
from mathutils import Vector

from lib import geom as G
from bike import dims as D


class Shell:
    def __init__(self, keys):
        self.keys = keys  # dict param -> list[(x, value)]

    def p(self, name, x):
        return G.interp_keys(self.keys[name], x)

    def point(self, x, th):
        x = np.asarray(x, float)
        th = np.asarray(th, float)
        zc, bt, bb, a = self.p("zc", x), self.p("bt", x), self.p("bb", x), self.p("a", x)
        nt, nb = self.p("nt", x), self.p("nb", x)
        tt, tb = self.p("tt", x), self.p("tb", x)
        s, c = np.sin(th), np.cos(th)
        n = np.where(c >= 0, nt, nb)
        y0 = np.sign(s) * np.abs(s) ** (2.0 / n)
        z0 = np.sign(c) * np.abs(c) ** (2.0 / n)
        top = z0 >= 0
        z = np.where(top, zc + z0 * bt, zc + z0 * bb)
        yscale = np.where(top, 1 - tt * z0, 1 - tb * (-z0))
        y = a * y0 * yscale
        if "dy" in self.keys:
            y = y + self.p("dy", x)
        return np.stack([x * np.ones_like(th), y, z], -1)

    def th_for_z(self, x, z, lo=0.0, hi=math.pi, side=1):
        """theta in [lo, hi] (z decreasing with theta) where the section reaches height z."""
        a, b = lo, hi
        for _ in range(40):
            m = 0.5 * (a + b)
            zm = self.point(np.array([x]), np.array([m]))[0][2]
            if zm > z:
                a = m
            else:
                b = m
        return 0.5 * (a + b)

    def grid_th(self, th0, th1, x_lo, x_hi, nx=40, nth=30):
        """Panel grid whose x extent depends on theta (diagonal panel edges)."""
        ths = np.linspace(th0, th1, nth)
        P = np.zeros((nx, nth, 3))
        for j, th in enumerate(ths):
            lo = x_lo(th) if callable(x_lo) else x_lo
            hi = x_hi(th) if callable(x_hi) else x_hi
            xs = np.linspace(lo, hi, nx)
            P[:, j] = self.point(xs, np.full(nx, th))
        return P

    def grid(self, x0, x1, th_lo, th_hi, nx=40, nth=30, offset=0.0):
        """Panel grid. th_lo / th_hi may be callables of x."""
        xs = np.linspace(x0, x1, nx)
        P = np.zeros((nx, nth, 3))
        for i, x in enumerate(xs):
            lo = th_lo(x) if callable(th_lo) else th_lo
            hi = th_hi(x) if callable(th_hi) else th_hi
            ths = np.linspace(lo, hi, nth)
            P[i] = self.point(np.full(nth, x), ths)
        if offset:
            P = P + offset * normals(P)
        return P


def normals(P):
    du = np.gradient(P, axis=1)
    dv = np.gradient(P, axis=0)
    n = np.cross(dv, du)
    n /= np.linalg.norm(n, axis=2)[..., None] + 1e-12
    # orient outward: away from local centre line (y=0, z mid)
    centre = P.mean(axis=(0, 1))
    out = P - np.array([P[..., 0].mean(), 0, centre[2]])
    out[..., 0] = 0
    flip = np.sum(n * out, axis=2) < 0
    n[flip] *= -1
    return n


def panel(name, shell, mat, x0, x1, th_lo, th_hi, nx=40, nth=30, thick=0.0025, mirror=False, sub=(1, 2),
          offset=0.0, P=None):
    if P is None:
        P = shell.grid(x0, x1, th_lo, th_hi, nx, nth, offset)
    ob = G.surface(name, P, mat)
    if thick:
        G.solidify(ob, thick, -1.0)
    if mirror:
        m = ob.modifiers.new("MirrorY", "MIRROR")
        m.use_axis = (False, True, False)
        ob.modifiers.move(len(ob.modifiers) - 1, 0)
    if sub:
        G.subsurf(ob, *sub)
    return ob


def decal(name, shell, mat, x0, x1, th0, th1, nx=24, nth=16, mirror=True, flip_u=False):
    """Conformal decal: shell patch lifted 0.5 mm, UVs 0..1 over the patch."""
    P = shell.grid(x0, x1, th0, th1, nx, nth, offset=0.0)
    n = normals(P)
    P = P + n * 0.0032
    nv, nu, _ = P.shape
    verts = P.reshape(-1, 3)
    faces = G.grid_faces(nu, nv)
    uvs = []
    for j in range(nv):
        for i in range(nu):
            u = j / (nv - 1)
            v = 1 - i / (nu - 1)
            uvs.append((1 - u if flip_u else u, v))
    ob = G.mesh_obj(name, verts, faces, mat, uvs=uvs)
    if mirror:
        m = ob.modifiers.new("MirrorY", "MIRROR")
        m.use_axis = (False, True, False)
        m.use_mirror_u = True
    return ob


# --------------------------------------------------------------------------- shells
FAIRING = Shell({
    #        nose tip (beak) ................................... rear of side panel (under the tank)
    "zc": [(1.54, 0.800), (1.50, 0.790), (1.45, 0.772), (1.38, 0.745), (1.28, 0.705), (1.18, 0.670),
           (1.08, 0.640), (0.98, 0.622), (0.88, 0.625), (0.80, 0.640)],
    "bt": [(1.54, 0.030), (1.50, 0.085), (1.45, 0.140), (1.38, 0.200), (1.28, 0.262), (1.18, 0.296),
           (1.08, 0.300), (0.98, 0.290), (0.88, 0.245), (0.80, 0.200)],
    "bb": [(1.54, 0.045), (1.50, 0.110), (1.45, 0.180), (1.38, 0.262), (1.28, 0.340), (1.18, 0.375),
           (1.08, 0.370), (0.98, 0.355), (0.88, 0.330), (0.80, 0.300)],
    "a": [(1.54, 0.050), (1.50, 0.100), (1.45, 0.145), (1.38, 0.185), (1.28, 0.218), (1.18, 0.232),
          (1.08, 0.232), (0.98, 0.225), (0.88, 0.214), (0.80, 0.200)],
    "nt": [(1.54, 2.0), (1.45, 2.3), (1.28, 2.6), (0.80, 3.0)],
    "nb": [(1.54, 2.2), (1.45, 2.6), (1.28, 3.0), (0.80, 3.4)],
    "tt": [(1.54, 0.50), (1.45, 0.55), (1.28, 0.50), (1.08, 0.40), (0.80, 0.30)],
    "tb": [(1.54, 0.10), (1.28, 0.02), (0.80, 0.10)],
})

SCREEN = Shell({
    "zc": [(1.425, 0.905), (1.36, 0.935), (1.28, 0.985), (1.20, 1.045), (1.155, 1.075)],
    "bt": [(1.425, 0.035), (1.36, 0.065), (1.28, 0.090), (1.20, 0.110), (1.155, 0.112)],
    "bb": [(1.425, 0.05), (1.155, 0.05)],
    "a": [(1.425, 0.120), (1.36, 0.150), (1.28, 0.168), (1.20, 0.172), (1.155, 0.165)],
    "nt": [(1.425, 2.2), (1.155, 2.4)],
    "nb": [(1.425, 2.0), (1.155, 2.0)],
    "tt": [(1.425, 0.2), (1.155, 0.2)],
    "tb": [(1.425, 0.0), (1.155, 0.0)],
})

TANK = Shell({
    "zc": [(1.16, 0.83), (1.00, 0.84), (0.80, 0.83), (0.62, 0.80)],
    "bt": [(1.16, 0.135), (1.08, 0.18), (0.96, 0.197), (0.85, 0.185), (0.74, 0.14), (0.66, 0.095),
           (0.62, 0.08)],
    "bb": [(1.16, 0.14), (0.62, 0.13)],
    "a": [(1.16, 0.135), (1.08, 0.175), (0.98, 0.192), (0.88, 0.188), (0.78, 0.165), (0.70, 0.145),
          (0.62, 0.13)],
    "nt": [(1.16, 2.3), (0.95, 2.6), (0.62, 2.8)],
    "nb": [(1.16, 3.0), (0.62, 3.0)],
    "tt": [(1.16, 0.25), (0.95, 0.30), (0.62, 0.25)],
    "tb": [(1.16, 0.0), (0.62, 0.0)],
})

SEAT = Shell({
    "zc": [(0.68, 0.825), (0.55, 0.828), (0.42, 0.840), (0.35, 0.855)],
    "bt": [(0.68, 0.035), (0.60, 0.040), (0.50, 0.037), (0.42, 0.038), (0.35, 0.03)],
    "bb": [(0.68, 0.03), (0.35, 0.03)],
    "a": [(0.68, 0.115), (0.58, 0.130), (0.48, 0.135), (0.40, 0.125), (0.35, 0.11)],
    "nt": [(0.68, 3.2), (0.35, 3.0)],
    "nb": [(0.68, 3.0), (0.35, 3.0)],
    "tt": [(0.68, 0.15), (0.35, 0.15)],
    "tb": [(0.68, 0.0), (0.35, 0.0)],
})

TAIL = Shell({
    "zc": [(0.66, 0.735), (0.50, 0.775), (0.36, 0.815), (0.20, 0.865), (0.05, 0.915), (-0.08, 0.955),
           (-0.18, 0.985), (-0.245, 1.0)],
    "bt": [(0.66, 0.085), (0.50, 0.072), (0.36, 0.062), (0.20, 0.07), (0.05, 0.078), (-0.08, 0.064),
           (-0.18, 0.042), (-0.245, 0.018)],
    "bb": [(0.66, 0.10), (0.50, 0.085), (0.36, 0.075), (0.20, 0.065), (0.05, 0.055), (-0.08, 0.045),
           (-0.18, 0.032), (-0.245, 0.015)],
    "a": [(0.66, 0.150), (0.50, 0.150), (0.36, 0.140), (0.20, 0.125), (0.05, 0.105), (-0.08, 0.080),
          (-0.18, 0.052), (-0.245, 0.022)],
    "nt": [(0.66, 2.8), (0.20, 2.6), (-0.245, 2.2)],
    "nb": [(0.66, 3.2), (-0.245, 2.4)],
    "tt": [(0.66, 0.25), (0.20, 0.32), (-0.245, 0.3)],
    "tb": [(0.66, 0.2), (-0.245, 0.2)],
})

BELLY = Shell({
    "zc": [(1.12, 0.30), (0.98, 0.27), (0.80, 0.26), (0.62, 0.27), (0.54, 0.29)],
    "bt": [(1.12, 0.2), (0.54, 0.2)],
    "bb": [(1.12, 0.15), (1.04, 0.135), (0.90, 0.13), (0.72, 0.125), (0.62, 0.13), (0.54, 0.13)],
    "a": [(1.12, 0.205), (1.00, 0.215), (0.86, 0.205), (0.70, 0.18), (0.54, 0.15)],
    "nt": [(1.12, 3.0), (0.54, 3.0)],
    "nb": [(1.12, 3.4), (0.54, 3.0)],
    "tt": [(1.12, 0.0), (0.54, 0.0)],
    "tb": [(1.12, 0.25), (0.54, 0.25)],
})

GAP = 0.004  # panel gap (rad / m)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def side_top(x):
    """Upper edge (theta) of the main side panel (below the upper flank)."""
    return 2.0 + 0.0 * x


WHEEL_CLEAR = 0.355   # fairing keeps this radius from the front axle (tyre 0.300 + travel margin)


def z_clear(x):
    dx = x - D.A_FRONT[0]
    if abs(dx) >= WHEEL_CLEAR:
        return -1.0
    return D.A_FRONT[2] + math.sqrt(WHEEL_CLEAR ** 2 - dx ** 2)


def th_bottom(shell, x, th_max, th_min):
    """Lowest theta allowed at station x: th_max, or less where the wheel arc intrudes."""
    zc = z_clear(x)
    if zc < 0:
        return th_max
    t = shell.th_for_z(x, zc, 0.0, math.pi)
    return float(np.clip(t, th_min, th_max))


def bodywork(M):
    parts = []
    W, BK = M["paint_white"], M["plastic_black"]
    # nose (wraps across the top centre), headlights sit on it
    nose = panel("FairingNose", FAIRING, W, 1.36, 1.54, -2.0, 2.0, nx=30, nth=44)
    parts.append(nose)
    # upper flanks below the screen (left + mirrored)
    flank = FAIRING.grid_th(0.92, 2.0, lambda th: 1.19 - 0.39 * ((th - 0.92) / 1.08) ** 0.7, 1.36 - GAP,
                           nx=34, nth=18)
    parts.append(panel("FairingUpperFlank", FAIRING, W, 0, 0, 0, 0, mirror=True, P=flank))
    # main side panels (carry winglets + M livery)
    # rear edge runs diagonally: from under the tank (x 0.80) down/forward to x 1.04 at the bottom
    def side_bottom(x):
        diag = side_top(x) + GAP + 0.03 + max(0.0, (x - 0.80) / 0.24) ** 0.8 * 0.78
        return max(side_top(x) + GAP + 0.03, min(th_bottom(FAIRING, x, 2.78, side_top(x) + 0.08), diag))
    parts.append(panel("FairingSidePanel", FAIRING, W, 0.80, 1.40, lambda x: side_top(x) + GAP,
                       side_bottom, nx=56, nth=22, mirror=True))
    # chin / lower intake lip (black); open underneath where the wheel moves
    parts.append(panel("FairingChin", FAIRING, M["plastic_gloss"], 1.36, 1.53, 2.0 + GAP,
                       lambda x: th_bottom(FAIRING, x, 2 * math.pi - 2.0 - GAP, 2.06),
                       nx=18, nth=12, mirror=True))
    # lower side panel / belly transitions (black)
    parts.append(panel("FairingLowerSide", FAIRING, M["paint_black"], 0.94, 1.22, 2.78 + GAP,
                       lambda x: th_bottom(FAIRING, x, 3.05, 2.80), nx=30, nth=6, mirror=True))
    # inner black panel closing the area under the seat (battery / electronics cover)
    inner = [(0.62, 0.60), (0.42, 0.77), (0.10, 0.865), (0.02, 0.84), (0.30, 0.70), (0.52, 0.52)]
    parts.append(G.polyline_extrude("UnderSeatCover", inner, 0.20, BK, plane="XZ", bev=0.01))
    # inner fairing (behind screen, matt black), visible from the rider's seat
    parts.append(panel("FairingInner", FAIRING, BK, 1.15, 1.37, -0.92, 0.92, nx=16, nth=20, offset=-0.012,
                       thick=0.0))
    # windscreen
    scr = panel("Windscreen", SCREEN, M["screen"], 1.155, 1.43, -1.05, 1.05, nx=26, nth=26, thick=0.003)
    parts.append(scr)
    # screen rubber edge trim
    edge = SCREEN.grid(1.155, 1.43, 1.05, 1.05, 26, 1)[:, 0, :]
    parts.append(G.tube("WindscreenTrimL", edge.tolist(), 0.0025, M["rubber"]))
    edge2 = edge.copy()
    edge2[:, 1] *= -1
    parts.append(G.tube("WindscreenTrimR", edge2.tolist(), 0.0025, M["rubber"]))
    # tank: painted top, black knee-grip sides, carbon front cover
    parts.append(panel("TankTop", TANK, W, 0.64, 1.15, -1.22, 1.22, nx=40, nth=30))
    parts.append(panel("TankSide", TANK, M["plastic_black"], 0.64, 1.12, 1.22 + GAP, 2.05, nx=36, nth=10,
                       mirror=True))
    # seat (alcantara) with base
    seat = panel("Seat", SEAT, M["seat"], 0.355, 0.68, -1.75, 1.75, nx=24, nth=30, thick=0.01)
    parts.append(seat)
    # tail: white side panels, white solo-seat cover (hump), black underside
    parts.append(panel("TailSide", TAIL, W, -0.24, 0.62, 0.62, 2.35, nx=44, nth=18, mirror=True))
    parts.append(panel("TailHump", TAIL, W, -0.245, 0.345, -0.62 + GAP, 0.62 - GAP, nx=30, nth=14))
    parts.append(panel("TailUnder", TAIL, BK, -0.20, 0.60, 2.35 + GAP, 2 * math.pi - 2.35 - GAP, nx=24, nth=12))
    # belly pan (carbon)
    parts.append(panel("BellyPan", BELLY, M["carbon"], 0.56, 1.11, 2.05, 2 * math.pi - 2.05, nx=30, nth=28))
    parts += decals(M)
    parts += headlights(M, nose)
    parts += winglets(M)
    parts += mirrors(M)
    parts += tail_details(M)
    return parts


def decal_sized(name, shell, mat, x_c, th_c, width, height, mirror=True, flip_u=True, nx=12, nth=12):
    """Decal centred at (x_c, th_c) whose true size on the surface is width x height (m)."""
    lo, hi = 0.001, 1.5
    for _ in range(40):
        m = 0.5 * (lo + hi)
        p0 = shell.point(np.array([x_c]), np.array([th_c - m]))[0]
        p1 = shell.point(np.array([x_c]), np.array([th_c + m]))[0]
        if np.linalg.norm(p1 - p0) > height:
            hi = m
        else:
            lo = m
    half = 0.5 * (lo + hi)
    return decal(name, shell, mat, x_c - width / 2, x_c + width / 2, th_c - half, th_c + half, nx=nx, nth=nth,
                 mirror=mirror, flip_u=flip_u)


def decals(M):
    parts = []
    # M tricolour stripes sweeping along the lower side panel
    parts.append(decal("Decal_MStripes_Side", FAIRING, M["decal_mstripes"], 0.95, 1.22, 2.22, 2.55, nx=30, nth=10,
                       flip_u=True))
    # stripes continuing along the tail
    parts.append(decal("Decal_MStripes_Tail", TAIL, M["decal_mstripes"], -0.18, 0.40, 1.55, 2.05, nx=30, nth=10,
                       flip_u=True))
    # roundel on upper flank, logo on tail
    parts.append(decal_sized("Decal_Roundel", FAIRING, M["decal_roundel"], 1.25, 1.50, 0.062, 0.062))
    parts.append(decal("Decal_MLogo_Tail", TAIL, M["decal_mlogo"], 0.06, 0.26, 1.02, 1.42, nx=16, nth=10,
                       flip_u=True))
    parts.append(decal_sized("Decal_Roundel_Nose", FAIRING, M["decal_roundel"], 1.50, 0.0, 0.034, 0.034,
                             mirror=False, flip_u=True))
    return parts


def _ray(ob, origin, direction):
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(ob, dg)
    hit, nrm, idx, dist = tree.ray_cast(Vector(origin), Vector(direction).normalized(), 1.0)
    return hit, nrm


def _outline(hw, hh, n, k=48):
    out = []
    for i in range(k):
        th = 2 * math.pi * i / k
        yv, zv = G.superellipse(np.array([th]), hw, hh, n)
        out.append((zv[0], yv[0]))
    return out


def _prism(name, outline, z0, z1, Mx):
    """Closed prism (outline in local XY) between local z0..z1, transformed by Mx."""
    k = len(outline)
    verts = [(a, b, z0) for a, b in outline] + [(a, b, z1) for a, b in outline]
    faces = [tuple(range(k))[::-1], tuple(range(k, 2 * k))]
    for i in range(k):
        j = (i + 1) % k
        faces.append((i, j, k + j, k + i))
    ob = G.mesh_obj(name, verts, faces, None, smooth=False)
    G._fix_normals(ob)
    G.transform_mesh(ob, Mx)
    return ob


def _boolean(target, cutter):
    m = target.modifiers.new("Cut", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.object = cutter
    m.solver = "EXACT"
    G.apply_all(target)
    me = cutter.data
    bpy.data.objects.remove(cutter)
    bpy.data.meshes.remove(me)


LAMP_HW, LAMP_HH, LAMP_N = 0.064, 0.032, 3.2


def headlights(M, nose):
    """Twin LED headlights set into openings cut in the nose, plus ram-air intake."""
    parts = []
    # bake the nose (mirror/solidify/subsurf) at render density, then cut the openings
    for md in nose.modifiers:
        if md.type == "SUBSURF":
            md.levels = 2 if G.QUALITY == "render" else 1
    G.apply_all(nose)
    frames = []
    for side in (1, -1):
        fwd = np.array([0.90, side * 0.36, 0.16])
        fwd /= np.linalg.norm(fwd)
        inside = np.array([1.30, side * 0.025, 0.785])
        hit, n = _ray(nose, inside, fwd)
        if hit is None:
            raise RuntimeError("headlight ray missed the nose")
        n = Vector(n)
        if n.dot(Vector(fwd)) < 0:
            n = -n
        axis = (n * 0.5 + Vector(fwd) * 0.5).normalized()
        Mx = G.frame_matrix(hit, Vector((0, 0, 1)) - axis * axis.z, axis)
        frames.append((side, Mx))
        _boolean(nose, _prism("LampCut", _outline(LAMP_HW, LAMP_HH, LAMP_N), -0.08, 0.08, Mx))
    # ram-air intake opening between the lamps
    hit, n = _ray(nose, (1.30, 0.0, 0.762), (1, 0, 0))
    ram_M = None
    if hit is not None:
        ram_M = G.frame_matrix(hit, Vector((0, 0, 1)), Vector((1, 0, 0.12)).normalized())
        _boolean(nose, _prism("RamCut", _outline(0.034, 0.020, 3.0), -0.08, 0.08, ram_M))
        mouth = _prism("RamAirMouth", _outline(0.036, 0.022, 3.0), -0.06, -0.004, ram_M)
        G.assign(mouth, M["plastic_black"])
        parts.append(mouth)
        grille = _prism("RamAirGrille", _outline(0.033, 0.019, 3.0), -0.012, -0.010, ram_M)
        G.assign(grille, M["alu_black"])
        parts.append(grille)
    G.smooth_by_angle(nose, 50)
    for side, Mx in frames:
        s = "L" if side > 0 else "R"
        # housing: gloss black dish recessed 30 mm behind the opening
        ring_n = 48
        verts, faces = [], []
        for k, (sc, depth) in enumerate(((1.02, 0.004), (1.0, -0.004), (0.94, -0.012), (0.78, -0.026), (0.0, -0.03))):
            for i in range(ring_n):
                th = 2 * math.pi * i / ring_n
                yv, zv = G.superellipse(np.array([th]), LAMP_HW * sc, LAMP_HH * sc, LAMP_N)
                verts.append((zv[0], yv[0], depth))
        for k in range(4):
            for i in range(ring_n):
                j = (i + 1) % ring_n
                faces.append((k * ring_n + i, k * ring_n + j, (k + 1) * ring_n + j, (k + 1) * ring_n + i))
        hb = G.mesh_obj("HeadlightHousing" + s, verts, faces, M["plastic_gloss"])
        G.transform_mesh(hb, Mx)
        parts.append(hb)
        # two projector modules (low / high beam) with LED emitters and chrome reflector rings
        for j, dy in enumerate((-0.026, 0.020)):
            o = G.Matrix.Translation((0.0, -side * dy, -0.022))
            refl = G.revolve("HeadlightReflector%s%d" % (s, j),
                             [(0.0, -0.004), (0.010, -0.002), (0.019, 0.006), (0.021, 0.010)], 32, M["reflector"],
                             axis="Z")
            G.transform_mesh(refl, Mx @ o)
            parts.append(refl)
            pl = G.revolve("HeadlightProjectorLens%s%d" % (s, j),
                           [(0.0, 0.016), (0.007, 0.0145), (0.012, 0.011), (0.0135, 0.008)], 32, M["glass"],
                           axis="Z")
            G.transform_mesh(pl, Mx @ o)
            parts.append(pl)
            led = G.cylinder("HeadlightLED%s%d" % (s, j), 0.006, 0.002, axis="Z", segs=16, mat=M["led_white"])
            G.transform_mesh(led, Mx @ o @ G.Matrix.Translation((0, 0, 0.002)))
            parts.append(led)
        # DRL light guide following the upper/outer contour of the opening
        drl = []
        for th in np.linspace(-0.55, 2.35, 28):
            yv, zv = G.superellipse(np.array([th]), LAMP_HW * 0.90, LAMP_HH * 0.80, LAMP_N)
            drl.append(Mx @ Vector((zv[0], side * yv[0], -0.008)))
        parts.append(G.tube("HeadlightDRL" + s, [tuple(v) for v in drl], 0.0030, M["led_drl"]))
        # outer clear lens, slightly domed, flush with the fairing surface
        lv, lf = [], []
        nr = 8
        for k in range(nr + 1):
            sc = 1 - k / nr
            dome = 0.006 * (1 - sc ** 2)
            for i in range(ring_n):
                th = 2 * math.pi * i / ring_n
                yv, zv = G.superellipse(np.array([th]), LAMP_HW * max(sc, 0.001), LAMP_HH * max(sc, 0.001), LAMP_N)
                lv.append((zv[0], yv[0], -0.001 + dome))
        for k in range(nr):
            for i in range(ring_n):
                j = (i + 1) % ring_n
                lf.append((k * ring_n + i, (k + 1) * ring_n + i, (k + 1) * ring_n + j, k * ring_n + j))
        lens = G.mesh_obj("HeadlightLens" + s, lv, lf, M["glass"])
        G.transform_mesh(lens, Mx)
        parts.append(lens)
    return parts


def winglet_element(name, span_pts, chord, thick, camber, M, n_c=24):
    """Inverted cambered airfoil extruded along span points (list of (x,y,z) leading-edge)."""
    rings = []
    for (lx, ly, lz) in span_pts:
        ring = []
        for i in range(n_c):
            t = i / n_c
            ang = 2 * math.pi * t
            xc = 0.5 - 0.5 * math.cos(ang)  # 0..1..0 along chord
            upper = ang < math.pi
            th = 5 * thick * (0.2969 * math.sqrt(max(xc, 0)) - 0.126 * xc - 0.3516 * xc ** 2
                              + 0.2843 * xc ** 3 - 0.1036 * xc ** 4)
            cz = -camber * 4 * xc * (1 - xc)  # inverted camber -> downforce
            z = cz + (th if upper else -th)
            ring.append((lx - xc * chord, ly, lz + z * chord))
        rings.append(ring)
    P = np.array(rings)
    ob = G.surface(name, P, M["carbon"], wrap_u=True)
    G._fix_normals(ob)
    G.subsurf(ob, 1, 2)
    return ob


def winglets(M):
    """M Winglets (carbon): two stacked cambered elements with anhedral tips joined by a slim fence."""
    parts = []
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        for k, (z, x_le, chord) in enumerate(((0.775, 1.355, 0.135), (0.715, 1.335, 0.120))):
            root = FAIRING.point(np.array([x_le - chord * 0.5]), np.array([side * math.acos(
                np.clip((z - 0.70) / 0.30, -1, 1))]))[0]
            y_root = abs(root[1]) - 0.01
            pts = []
            for t in np.linspace(0, 1, 9):
                y = y_root + (0.335 - y_root) * min(t / 0.8, 1.0)
                droop = 0.0 if t < 0.65 else 0.05 * ((t - 0.65) / 0.35) ** 1.6  # anhedral tip
                pts.append((x_le - 0.035 * t, side * (y + 0.012 * max(0, t - 0.8) / 0.2), z - 0.01 * t - droop))
            el = winglet_element("Winglet%s%d" % (s, k), pts, chord * (1 - 0.0), 0.11, 0.06, M)
            parts.append(el)
        # slim curved tip fence tying both elements together (box-wing layout)
        fe = G.sweep("WingletFence" + s, [(1.295, side * 0.347, 0.735), (1.292, side * 0.352, 0.70),
                                          (1.285, side * 0.346, 0.66)],
                     lambda t: (0.003, 0.050 - 0.012 * t, 2.2), M["carbon"], n_path=10, up_hint=(0, 1, 0))
        G.subsurf(fe, 1, 2)
        parts.append(fe)
    return parts


def mirrors(M):
    parts = []
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        base = np.array([1.262, side * 0.215, 0.955])
        head = np.array([1.245, side * 0.300, 1.000])
        parts.append(G.sweep("MirrorStalk" + s, [tuple(base), tuple((base + head) / 2 + np.array([0, 0, 0.012])),
                                                 tuple(head)],
                             lambda t: (0.008, 0.011 - 0.003 * t, 2.6), M["plastic_gloss"], n_path=8,
                             up_hint=(1, 0, 0)))
        # teardrop housing
        def sec(t, side=side):
            w = 0.066 * math.sin(math.pi * min(1, 0.15 + 0.85 * t)) ** 0.6
            return (0.036 * (0.4 + 0.6 * math.sin(math.pi * (0.1 + 0.9 * t)) ** 0.5), max(w / 2, 0.004), 2.6)
        hp = [(head[0] + 0.05, head[1], head[2] + 0.005), (head[0] - 0.01, head[1] + side * 0.035, head[2] + 0.01),
              (head[0] - 0.03, head[1] + side * 0.075, head[2] + 0.012)]
        housing = G.sweep("MirrorHousing" + s, hp, lambda t: (0.032 * (0.5 + 0.5 * math.sin(math.pi * (0.15 + 0.7 * t))),
                                                              0.022 * (0.5 + 0.5 * math.sin(math.pi * (0.15 + 0.7 * t))),
                                                              2.4), M["plastic_gloss"], n_path=16, up_hint=(1, 0, 0))
        G.subsurf(housing, 1, 2)
        parts.append(housing)
        mg = G.box("MirrorGlass" + s, (0.003, 0.09, 0.04), loc=(head[0] - 0.035, head[1] + side * 0.035, head[2] + 0.01),
                   mat=M["mirror"])
        parts.append(mg)
        ind = G.box("MirrorIndicator" + s, (0.004, 0.05, 0.006),
                    loc=(head[0] + 0.012, head[1] + side * 0.04, head[2] + 0.003), mat=M["led_amber"])
        parts.append(ind)
    return parts


def tail_details(M):
    parts = []
    # licence plate hanger (black) from tail underside, with plate and LED rear lights/indicators
    arm = [(0.05, 0.0, 0.89), (-0.08, 0.0, 0.88), (-0.20, 0.0, 0.80), (-0.27, 0.0, 0.70)]
    parts.append(G.sweep("PlateHanger", arm, lambda t: (0.055 - 0.02 * t, 0.012, 3.0), M["plastic_black"],
                         n_path=16, up_hint=(0, 1, 0)))
    plate = G.box("NumberPlate", (0.003, 0.18, 0.12), loc=(-0.285, 0, 0.63), mat=M["alu"],
                  rot=(0, math.radians(-12), 0))
    parts.append(plate)
    for side in (1, -1):
        stalk = [(-0.255, side * 0.03, 0.725), (-0.26, side * 0.08, 0.735), (-0.265, side * 0.11, 0.735)]
        parts.append(G.tube("IndicatorStalk%d" % side, stalk, 0.0045, M["plastic_black"]))
        body = G.cylinder("RearLight%d" % side, 0.013, 0.035, loc=(-0.272, side * 0.125, 0.735), axis="X", segs=20,
                          mat=M["plastic_black"])
        parts.append(body)
        lens = G.cylinder("RearLightLens%d" % side, 0.0115, 0.003, loc=(-0.291, side * 0.125, 0.735), axis="X",
                          segs=20, mat=M["led_red"])
        parts.append(lens)
    # small rear reflector & plate light
    parts.append(G.box("RearReflector", (0.004, 0.05, 0.012), loc=(-0.262, 0, 0.705), mat=M["lens_red"]))
    # tail tip LED strip (brake light integrated in the tail tip vent)
    parts.append(G.box("TailBrakeLight", (0.006, 0.05, 0.010), loc=(-0.246, 0, 0.993), mat=M["led_red"]))
    return parts
