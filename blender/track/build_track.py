"""Build the complete 'Circuito Sierra Azul' venue in Blender.

Usage:  python blender/track/build_track.py [out.blend]

Everything is generated from track/layout.py so geometry and physics agree.
Repeated props (tyre walls, posts, trees, billboards, stands, lights ...) are
linked duplicates parented to one empty per prop type, which the glTF
exporter writes as EXT_mesh_gpu_instancing (one draw call per prop type).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector, kdtree  # noqa: E402

from lib import geom as G, mats  # noqa: E402
from lib.textures import spectral_noise  # noqa: E402
from track import layout  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RNG = np.random.default_rng(2025)


# =========================================================================== data
class Track:
    def __init__(self):
        d = layout.build()
        self.d = d
        self.x = np.array(d["x"]); self.y = np.array(d["y"]); self.z = np.array(d["z"])
        self.w = np.array(d["width"]); self.bank = np.radians(np.array(d["bank"]))
        self.curv = np.array(d["curv"])
        self.kerb = np.array(d["kerb"], bool); self.gravel = np.array(d["gravel"], bool)
        self.bl = np.array(d["barrier_l"]); self.br = np.array(d["barrier_r"])
        self.n = len(self.x)
        tx = np.roll(self.x, -1) - np.roll(self.x, 1)
        ty = np.roll(self.y, -1) - np.roll(self.y, 1)
        l = np.hypot(tx, ty)
        self.tx, self.ty = tx / l, ty / l
        self.nx, self.ny = -self.ty, self.tx          # left normal
        self.s = np.arange(self.n) * d["step"]
        kd = kdtree.KDTree(self.n)
        for i in range(self.n):
            kd.insert((self.x[i], self.y[i], 0.0), i)
        kd.balance()
        self.kd = kd

    def h(self, i, d):
        """Surface height: banking only across the carriageway (+3 m), flat beyond."""
        lim = self.w[i] / 2 + 3.0
        return self.z[i] + math.tan(self.bank[i]) * float(np.clip(d, -lim, lim))

    def p(self, i, d, dz=0.0):
        return (self.x[i] + self.nx[i] * d, self.y[i] + self.ny[i] * d, self.h(i, d) + dz)

    def heading(self, i):
        return math.atan2(self.ty[i], self.tx[i])

    def nearest(self, x, y):
        co, i, dist = self.kd.find((x, y, 0.0))
        return i, dist


def runs(mask):
    """Contiguous True runs in a periodic boolean mask -> list of index lists."""
    n = len(mask)
    if mask.all():
        return [list(range(n))]
    start = int(np.argmin(mask))  # begin on a False sample so runs do not wrap
    out, cur = [], []
    for k in range(n + 1):
        i = (start + k) % n
        if mask[i] and k < n:
            cur.append(i)
        elif cur:
            out.append(cur)
            cur = []
    return out


def ribbon(T, name, idx, offsets, mat, closed=False, dz=None, uv=None, mat_idx=None, colors=None, mats_list=None):
    """Ribbon along samples idx with lateral offsets (list of callables or floats)."""
    verts, uvs, cols = [], [], []
    nl = len(offsets)
    for k, i in enumerate(idx):
        for j, off in enumerate(offsets):
            d = off(i) if callable(off) else off
            z_add = dz[j](i) if (dz is not None and callable(dz[j])) else (dz[j] if dz is not None else 0.0)
            verts.append(T.p(i, d, z_add))
            if uv:
                uvs.append(uv(i, k, j, d))
            if colors:
                cols.append(colors(i, d))
    faces, f_mat = [], []
    nseg = len(idx) if closed else len(idx) - 1
    for k in range(nseg):
        k2 = (k + 1) % len(idx)
        for j in range(nl - 1):
            faces.append((k * nl + j, k2 * nl + j, k2 * nl + j + 1, k * nl + j + 1))
            if mat_idx:
                f_mat.append(mat_idx(idx[k], j))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uv:
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                uvl.data[li].uv = uvs[vi]
    if colors:
        ca = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                ca.data[li].color = cols[vi]
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    G.link(ob)
    if mats_list:
        for m in mats_list:
            me.materials.append(m)
        for poly, mi in zip(me.polygons, f_mat):
            poly.material_index = mi
    elif mat is not None:
        me.materials.append(mat)
    G._fix_normals(ob)
    # ensure normals point up
    if me.polygons[0].normal.z < 0:
        for p in me.polygons:
            p.flip()
    return ob


# =========================================================================== materials
def track_materials():
    L = {}
    asp = mats.new("Asphalt", (0.5, 0.5, 0.5), 0.0, 0.85)
    t = mats.tex(asp, "asphalt_albedo.jpg", "Base Color", scale=(1, 1))
    # vertex colour multiply (rubbered racing line / edge dirt)
    nt = asp.node_tree
    ca = nt.nodes.new("ShaderNodeVertexColor")
    ca.layer_name = "Col"
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(t.outputs["Color"], mix.inputs["A"])
    nt.links.new(ca.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    mats.tex(asp, "asphalt_normal.jpg", "Normal", non_color=True)
    mats.tex(asp, "asphalt_rough.jpg", "Roughness", non_color=True)
    L["asphalt"] = asp
    ro = mats.new("Asphalt_Runoff", (0.62, 0.62, 0.62), 0.0, 0.9)
    mats.tex(ro, "asphalt_albedo.jpg", "Base Color")
    mats.tex(ro, "asphalt_normal.jpg", "Normal", non_color=True)
    L["runoff"] = ro
    L["paint"] = mats.new("Paint_White_Line", (0.85, 0.85, 0.84), 0.0, 0.6)
    mats.tex(L["paint"], "paint_albedo.jpg", "Base Color")
    L["paint_green"] = mats.new("Paint_Green_Runoff", (0.05, 0.28, 0.12), 0.0, 0.75)
    L["paint_blue"] = mats.new("Paint_Blue_Runoff", (0.02, 0.15, 0.45), 0.0, 0.7)
    k = mats.new("Kerb", (1, 1, 1), 0.0, 0.55)
    mats.tex(k, "kerb_albedo.jpg", "Base Color")
    L["kerb"] = k
    gv = mats.new("Gravel", (1, 1, 1), 0.0, 0.95)
    mats.tex(gv, "gravel_albedo.jpg", "Base Color")
    mats.tex(gv, "gravel_normal.jpg", "Normal", non_color=True)
    L["gravel"] = gv
    gr = mats.new("Grass", (1, 1, 1), 0.0, 0.95)
    mats.tex(gr, "grass_albedo.jpg", "Base Color")
    mats.tex(gr, "grass_normal.jpg", "Normal", non_color=True)
    L["grass"] = gr
    cc = mats.new("Concrete", (1, 1, 1), 0.0, 0.8)
    mats.tex(cc, "concrete_albedo.jpg", "Base Color")
    mats.tex(cc, "concrete_normal.jpg", "Normal", non_color=True)
    L["concrete"] = cc
    L["steel"] = mats.new("Galvanised_Steel", (0.62, 0.63, 0.64), 1.0, 0.38)
    L["steel_paint"] = mats.new("Painted_Steel_Grey", (0.35, 0.36, 0.38), 0.6, 0.45)
    L["tyre"] = mats.new("Tyre_Wall_Rubber", (0.03, 0.03, 0.03), 0.0, 0.8)
    L["belt_blue"] = mats.new("Tyre_Belt_Blue", (0.02, 0.12, 0.45), 0.0, 0.6)
    L["belt_red"] = mats.new("Tyre_Belt_Red", (0.5, 0.03, 0.03), 0.0, 0.6)
    fe = mats.new("Catch_Fence", (0.6, 0.6, 0.6), 1.0, 0.45)
    mats.tex(fe, "fence.png", "Base Color", scale=(1, 1), alpha_socket=True)
    L["fence"] = fe
    bb = mats.new("Billboards", (1, 1, 1), 0.0, 0.45)
    mats.tex(bb, "billboards.jpg", "Base Color")
    L["billboard"] = bb
    cr = mats.new("Crowd", (1, 1, 1), 0.0, 0.9)
    mats.tex(cr, "crowd.jpg", "Base Color")
    L["crowd"] = cr
    pf = mats.new("Pit_Facade", (1, 1, 1), 0.0, 0.4)
    mats.tex(pf, "pit_facade.jpg", "Base Color")
    L["facade"] = pf
    L["glass"] = mats.new("Building_Glass", (0.10, 0.14, 0.18), 0.6, 0.06)
    L["white_struct"] = mats.new("White_Structure", (0.82, 0.83, 0.85), 0.0, 0.5)
    L["roof"] = mats.new("Roof_Metal", (0.45, 0.47, 0.5), 0.8, 0.5)
    L["seat_blue"] = mats.new("Seats_Blue", (0.02, 0.18, 0.5), 0.0, 0.5)
    for nm, key in (("Tree_Conifer", "tree_conifer.png"), ("Tree_Broadleaf", "tree_broadleaf.png")):
        m = mats.new(nm, (1, 1, 1), 0.0, 0.85)
        mats.tex(m, key, "Base Color", alpha_socket=True)
        L[nm] = m
    mt = mats.new("Mountains", (1, 1, 1), 0.0, 1.0)
    mats.tex(mt, "mountains.png", "Base Color", alpha_socket=True)
    L["mountains"] = mt
    L["truck_white"] = mats.new("Truck_White", (0.85, 0.86, 0.88), 0.2, 0.3, coat=0.5)
    L["truck_blue"] = mats.new("Truck_Blue", (0.0, 0.18, 0.5), 0.2, 0.3, coat=0.5)
    L["truck_red"] = mats.new("Truck_Red", (0.55, 0.03, 0.03), 0.2, 0.3, coat=0.5)
    L["truck_black"] = mats.new("Truck_Black", (0.02, 0.02, 0.025), 0.2, 0.3, coat=0.5)
    L["lamp"] = mats.new("Floodlight_Lens", (0.9, 0.9, 0.85), 0.0, 0.1, emission=(1.0, 0.95, 0.85),
                         emission_strength=0.6)
    L["red_light"] = mats.new("Start_Light", (0.3, 0.0, 0.0), 0.0, 0.2, emission=(1.0, 0.05, 0.02),
                              emission_strength=0.0)
    L["board_black"] = mats.new("Board_Black", (0.03, 0.03, 0.035), 0.0, 0.5)
    return L


# =========================================================================== surfaces
def build_surfaces(T, L):
    objs = []
    n = T.n
    allidx = list(range(n))
    # racing line estimate (towards the inside of corners) for rubber darkening
    rl = np.clip(-np.sign(T.curv) * np.minimum(np.abs(T.curv) * 1500, 1.0), -1, 1)
    rl = np.convolve(np.concatenate([rl[-40:], rl, rl[:40]]), np.ones(41) / 41, "same")[40:-40]
    noise = spectral_noise(256, 1.5, fmin=3, seed=5)[0]

    def asph_col(i, d):
        w = T.w[i] / 2
        line = -rl[i] * (w - 2.0)   # inside of corner: left when turning left (curv>0)
        g = math.exp(-((d - line) / 1.6) ** 2)
        edge = max(0.0, (abs(d) - (w - 1.2)) / 1.2)
        v = 1.0 - 0.22 * g + 0.10 * edge + 0.05 * (noise[int(i * 0.5) % 256] - 0.5)
        v = float(np.clip(v, 0.6, 1.15)) / 1.15
        return (v, v, v, 1.0)

    offs = [lambda i, f=f: (f - 0.5) * T.w[i] for f in np.linspace(0, 1, 11)]
    objs.append(ribbon(T, "Track_Asphalt", allidx, offs, L["asphalt"], closed=True,
                       uv=lambda i, k, j, d: (d / 5.0, T.s[i] / 5.0), colors=asph_col))
    # edge lines (both sides) and start/finish line
    for side in (1, -1):
        objs.append(ribbon(T, "Track_EdgeLine%s" % ("L" if side > 0 else "R"), allidx,
                           [lambda i, s=side: s * (T.w[i] / 2 - 0.32), lambda i, s=side: s * (T.w[i] / 2 - 0.12)],
                           L["paint"], closed=True, dz=[0.004, 0.004],
                           uv=lambda i, k, j, d: (j, T.s[i] / 6.0)))
    st = T.d["start_index"]
    objs.append(ribbon(T, "Track_StartLine", [st, st + 1],
                       [lambda i: -T.w[i] / 2 + 0.3, lambda i: T.w[i] / 2 - 0.3], L["paint"],
                       dz=[0.005, 0.005], uv=lambda i, k, j, d: (j, k)))
    # starting grid boxes (3-2-3 superbike style rows behind the line)
    grid_objs = []
    for row in range(8):
        i = (st - 6 - row * 5) % n
        for slot in range(3):
            d = (slot - 1) * T.w[i] * 0.28 + (0.9 if row % 2 else -0.9)
            for (a, b) in ((-0.9, 0.9),):
                grid_objs.append(ribbon(T, "Grid_%d_%d" % (row, slot), [i, (i + 1) % n],
                                        [d + a, d + b], L["paint"], dz=[0.005, 0.005],
                                        uv=lambda i, k, j, d: (j, k)))
    objs += grid_objs
    # kerbs: raised red/white profile on both sides of flagged corners
    for run in runs(T.kerb):
        idx = run
        for side in (1, -1):
            prof = [(0.0, 0.0), (0.25, 0.03), (0.55, 0.05), (0.85, 0.035), (1.15, 0.008)]
            offs = [lambda i, a=a, s=side: s * (T.w[i] / 2 - 0.05 + a) for a, _ in prof]
            dzs = [h + 0.006 for _, h in prof]
            objs.append(ribbon(T, "Kerb", idx, offs, L["kerb"], dz=dzs,
                               uv=lambda i, k, j, d: (T.s[i] / 2.0, j / 4.0)))
    # run-off: gravel on the outside of tight corners, paved elsewhere
    for side in (1, -1):
        def mi(i, j, s=side):
            outside = (T.curv[i] > 0 and s < 0) or (T.curv[i] < 0 and s > 0)
            return 1 if (T.gravel[i] and outside) else 0
        offs = [lambda i, a=a, s=side: s * (T.w[i] / 2 + a) for a in (0.0, 1.2, 3.0, 6.0, 10.0, layout.RUNOFF)]
        objs.append(ribbon(T, "Runoff%s" % ("L" if side > 0 else "R"), allidx, offs, None, closed=True,
                           dz=[-0.01] * 6, uv=lambda i, k, j, d: (d / 4.0, T.s[i] / 4.0),
                           mat_idx=mi, mats_list=[L["runoff"], L["gravel"]]))
        # painted run-off band (green/blue) next to the kerb on paved sections
        objs.append(ribbon(T, "RunoffPaint%s" % ("L" if side > 0 else "R"), allidx,
                           [lambda i, s=side: s * (T.w[i] / 2 + 1.25), lambda i, s=side: s * (T.w[i] / 2 + 3.0)],
                           None, closed=True, dz=[-0.005, -0.005], uv=lambda i, k, j, d: (j, T.s[i] / 3.0),
                           mat_idx=lambda i, j, s=side: 1 if (T.gravel[i] and ((T.curv[i] > 0) == (s < 0))) else 0,
                           mats_list=[L["paint_green"], L["gravel"]]))
        # grass verge up to beyond the barrier, then a skirt down into the terrain
        bar = T.bl if side > 0 else T.br
        offs = [lambda i, a=a, s=side: s * (T.w[i] / 2 + layout.RUNOFF + a) for a in (0.0, 3.0, 7.0)]
        offs += [lambda i, s=side, b=bar: s * (b[i] - 2.0), lambda i, s=side, b=bar: s * (b[i] + 6.0),
                 lambda i, s=side, b=bar: s * (b[i] + 14.0)]
        objs.append(ribbon(T, "Verge%s" % ("L" if side > 0 else "R"), allidx, offs, L["grass"], closed=True,
                           dz=[-0.02, -0.02, -0.02, -0.02, -0.02, -0.35],
                           uv=lambda i, k, j, d: (d / 6.0, T.s[i] / 6.0)))
    return objs


def terrain(T, L):
    """Rolling landscape; sinks below the verges near the track, hills further out."""
    x0, x1 = T.x.min() - 900, T.x.max() + 900
    y0, y1 = T.y.min() - 900, T.y.max() + 900
    res = 24.0
    nx = int((x1 - x0) / res) + 1
    ny = int((y1 - y0) / res) + 1
    N = 256
    hills = spectral_noise(N, 2.6, fmin=1, seed=33)
    verts, uvs = [], []
    hs = np.zeros((ny, nx))
    for j in range(ny):
        for i in range(nx):
            x = x0 + i * res
            y = y0 + j * res
            k, dist = T.nearest(x, y)
            zt = T.z[k]
            hn = hills[int(j / ny * N) % N, int(i / nx * N) % N]
            far = 4.0 + 70.0 * hn ** 1.5 * min(1.0, max(0.0, (dist - 150) / 700))
            t = min(1.0, max(0.0, (dist - 70) / 220))
            t = t * t * (3 - 2 * t)
            h = (zt - 1.2) * (1 - t) + (zt - 1.2 + far) * t
            hs[j, i] = h
    for j in range(ny):
        for i in range(nx):
            verts.append((x0 + i * res, y0 + j * res, hs[j, i]))
            uvs.append(((x0 + i * res) / 12.0, (y0 + j * res) / 12.0))
    faces = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
    ob = G.mesh_obj("Terrain", verts, faces, L["grass"], uvs=uvs)
    return ob


# =========================================================================== props
def instance_group(name, mesh_ob, transforms):
    """Linked duplicates of mesh_ob under an empty (-> GPU instancing in glTF)."""
    root = G.empty(name + "_Instances", (0, 0, 0))
    mesh_ob.location = (0, 0, -1000)  # template hidden far below
    for k, (loc, rz, sc) in enumerate(transforms):
        o = bpy.data.objects.new("%s.%04d" % (name, k), mesh_ob.data)
        G.link(o)
        o.location = loc
        o.rotation_euler = (0, 0, rz)
        o.scale = (sc, sc, sc) if np.isscalar(sc) else sc
        o.parent = root
    bpy.data.objects.remove(mesh_ob)
    return root


def merge(objs, name):
    """Join a list of mesh objects into one."""
    bpy.context.view_layer.update()
    me_objs = [o for o in objs if o.type == "MESH"]
    for o in me_objs:
        if o.modifiers:
            G.apply_all(o)
    ctx = {"active_object": me_objs[0], "selected_editable_objects": me_objs, "selected_objects": me_objs}
    with bpy.context.temp_override(**ctx):
        bpy.ops.object.join()
    me_objs[0].name = name
    return me_objs[0]


def tyre_stack_mesh(L):
    parts = []
    for k in range(3):
        t = G.revolve("tyre", [(0.18, -0.13), (0.30, -0.13), (0.33, -0.08), (0.33, 0.08), (0.30, 0.13), (0.18, 0.13)],
                      12, L["tyre"], axis="Z")
        t.location = (0, 0, 0.14 + k * 0.27)
        parts.append(t)
    belt = G.box("belt", (0.04, 0.70, 0.8), loc=(-0.34, 0, 0.42), mat=L["belt_blue"])
    parts.append(belt)
    return merge(parts, "TyreStack")


def armco_post_mesh(L):
    return G.box("ArmcoPost", (0.10, 0.10, 0.95), loc=(0, 0, 0.42), mat=L["steel"])


def fence_post_mesh(L):
    return G.cylinder("FencePost", 0.05, 4.0, loc=(0, 0, 2.0), axis="Z", segs=8, mat=L["steel_paint"])


def tree_mesh(name, mat, w=1.0, h=1.0):
    verts, faces, uvs = [], [], []
    for k, a in enumerate((0.0, math.pi / 2)):
        c, s = math.cos(a) * w / 2, math.sin(a) * w / 2
        b = len(verts)
        verts += [(-c, -s, 0), (c, s, 0), (c, s, h), (-c, -s, h)]
        uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
        faces.append((b, b + 1, b + 2, b + 3))
    ob = G.mesh_obj(name, verts, faces, mat, smooth=False, uvs=uvs)
    return ob


def billboard_mesh(L, row):
    """6 x 1.1 m advertising board using one row of the 8-row atlas."""
    v0 = 1 - (row + 1) / 8.0
    v1 = 1 - row / 8.0
    verts = [(0, -3, 0.15), (0, 3, 0.15), (0, 3, 1.25), (0, -3, 1.25)]
    uvs = [(0, v0), (1, v0), (1, v1), (0, v1)]
    face = G.mesh_obj("Billboard%d" % row, verts, [(0, 1, 2, 3)], L["billboard"], smooth=False, uvs=uvs)
    back = G.box("bb_back", (0.06, 6.05, 1.15), loc=(0.035, 0, 0.7), mat=L["board_black"])
    legs = [G.box("bb_leg", (0.06, 0.08, 0.2), loc=(0.03, y, 0.1), mat=L["steel_paint"]) for y in (-2.6, 2.6)]
    return merge([face, back] + legs, "Billboard%d" % row)


def light_mast_mesh(L):
    pole = G.cylinder("pole", 0.28, 26, loc=(0, 0, 13), axis="Z", segs=10, mat=L["steel_paint"], r2=0.18)
    head = G.box("head", (0.6, 4.4, 2.6), loc=(0.2, 0, 26.6), mat=L["steel_paint"])
    lamps = []
    for r in range(3):
        for c in range(5):
            lamps.append(G.box("lamp", (0.12, 0.62, 0.62), loc=(-0.15, -1.7 + c * 0.85, 25.6 + r * 0.9),
                               mat=L["lamp"]))
    return merge([pole, head] + lamps, "LightMast")


def truck_mesh(L, mat):
    body = G.box("trailer", (13.6, 2.55, 3.2), loc=(0, 0, 2.1), mat=mat, bev=0.05)
    cab = G.box("cab", (2.4, 2.5, 2.8), loc=(8.2, 0, 1.9), mat=L["truck_white"], bev=0.1)
    wheels = [G.cylinder("w", 0.5, 2.4, loc=(x, 0, 0.5), axis="Y", segs=12, mat=L["tyre"]) for x in (-5, -3.8, 6, 8.5)]
    return merge([body, cab] + wheels, "Truck")


def grandstand_mesh(L, length=40.0, rows=14):
    parts = []
    for r in range(rows):
        z = 1.0 + r * 0.45
        y = -r * 0.85
        step = G.box("step", (length, 0.85, 0.45), loc=(0, y, z - 0.22), mat=L["concrete"])
        parts.append(step)
        seat = G.box("seat", (length, 0.40, 0.42), loc=(0, y + 0.15, z + 0.21), mat=L["seat_blue"])
        parts.append(seat)
        # crowd card (people) on each row
        crowd = G.mesh_obj("crowd", [(-length / 2, y - 0.1, z), (length / 2, y - 0.1, z),
                                     (length / 2, y - 0.1, z + 1.05), (-length / 2, y - 0.1, z + 1.05)],
                           [(0, 1, 2, 3)], L["crowd"], smooth=False,
                           uvs=[(r * 0.37 % 1, 0), (r * 0.37 % 1 + length / 12, 0), (r * 0.37 % 1 + length / 12, 1),
                                (r * 0.37 % 1, 1)])
        parts.append(crowd)
    back_h = 1.0 + rows * 0.45 + 2.5
    parts.append(G.box("back", (length, 0.3, back_h), loc=(0, -rows * 0.85 - 0.3, back_h / 2), mat=L["white_struct"]))
    parts.append(G.box("front", (length, 0.3, 1.2), loc=(0, 0.45, 0.6), mat=L["white_struct"]))
    for x in np.linspace(-length / 2 + 1, length / 2 - 1, 5):
        parts.append(G.box("col", (0.3, 0.3, back_h + 2.5), loc=(x, -rows * 0.85 - 0.2, (back_h + 2.5) / 2),
                           mat=L["steel_paint"]))
    roof = G.box("roof", (length + 1, rows * 0.85 + 4, 0.35),
                 loc=(0, -rows * 0.85 / 2 + 1.0, back_h + 2.7), mat=L["roof"], rot=(math.radians(-6), 0, 0))
    parts.append(roof)
    return merge(parts, "Grandstand")


# =========================================================================== build
def place_along(T, idx, side, offset_fn, spacing, jitter=0.0, face_track=True):
    """Transforms for props along a barrier line every `spacing` metres."""
    out = []
    acc = 0.0
    step = T.d["step"]
    for i in idx:
        acc += step
        if acc < spacing:
            continue
        acc = 0.0
        d = side * offset_fn(i)
        x, y, z = T.p(i, d)
        z = T.h(i, d)
        rz = T.heading(i) + (math.pi / 2 if side > 0 else -math.pi / 2) if face_track else T.heading(i)
        out.append(((x, y, z), rz, 1.0))
    return out


def build_barriers(T, L):
    objs, inst = [], []
    n = T.n
    allidx = list(range(n))
    straight = np.abs(T.curv) < 1 / 400.0
    pit_zone = (np.abs(T.y) < 2) & (T.x > T.d["pit"]["x0"] - 40) & (T.x < T.d["pit"]["x1"] + 40)
    for side in (1, -1):
        bar = T.bl if side > 0 else T.br
        S = "L" if side > 0 else "R"
        # Armco double W-beam rails (continuous), concrete wall along the pit straight
        for (z0, z1) in ((0.48, 0.78), (0.86, 1.10)):
            objs.append(ribbon(T, "Armco%s" % S, allidx,
                               [lambda i, b=bar, s=side: s * (b[i] - 0.05), lambda i, b=bar, s=side: s * (b[i] - 0.06)],
                               L["steel"], closed=True, dz=[z0, z1], uv=lambda i, k, j, d: (T.s[i] / 4.0, j)))
        inst.append(("ArmcoPosts" + S, armco_post_mesh(L),
                     place_along(T, allidx, side, lambda i, b=bar: b[i], 4.0)))
        # catch fence on the outside of corners
        corner = ~straight
        for run in runs(corner):
            if len(run) < 8:
                continue
            objs.append(ribbon(T, "Fence%s" % S, run,
                               [lambda i, b=bar, s=side: s * (b[i] + 0.6)] * 2, L["fence"], dz=[1.1, 4.0],
                               uv=lambda i, k, j, d: (T.s[i] / 2.5, j * 1.16)))
            inst.append(("FencePosts" + S, fence_post_mesh(L),
                         place_along(T, run, side, lambda i, b=bar: b[i] + 0.6, 6.0)))
        # tyre walls in front of the armco on the outside of gravel corners
        outside = np.array([(T.curv[i] > 0 and side < 0) or (T.curv[i] < 0 and side > 0) for i in range(n)])
        tw = T.gravel & outside
        tw_tf = []
        for run in runs(tw):
            tw_tf += place_along(T, run, side, lambda i, b=bar: b[i] - 0.45, 0.72)
        if tw_tf:
            inst.append(("TyreWall" + S, tyre_stack_mesh(L), tw_tf))
        # advertising boards behind the barrier on straights
        for row in range(8):
            tf = []
            acc = 0
            for k, i in enumerate(allidx):
                if not straight[i] or pit_zone[i]:
                    continue
                if (i // 4) % 8 != row or i % 4 != 0:
                    continue
                d = side * (bar[i] + 1.6)
                x, y, z = T.p(i, d)
                rz = T.heading(i) + (-math.pi / 2 if side > 0 else math.pi / 2)
                tf.append(((x, y, T.h(i, d)), rz, 1.0))
            if tf:
                inst.append(("Billboards%d%s" % (row, S), billboard_mesh(L, row), tf))
    # pit wall (concrete + fence) between the straight and the pit lane
    pit = T.d["pit"]
    wall = G.box("PitWall", (pit["x1"] - pit["x0"], 0.45, 1.2), loc=((pit["x0"] + pit["x1"]) / 2, pit["wall_y"], 0.6 + 0.4),
                 mat=L["concrete"])
    objs.append(wall)
    fence = G.mesh_obj("PitWallFence", [(pit["x0"], pit["wall_y"], 1.6), (pit["x1"], pit["wall_y"], 1.6),
                                        (pit["x1"], pit["wall_y"], 4.2), (pit["x0"], pit["wall_y"], 4.2)],
                       [(0, 1, 2, 3)], L["fence"], smooth=False,
                       uvs=[(0, 0), ((pit["x1"] - pit["x0"]) / 2.5, 0), ((pit["x1"] - pit["x0"]) / 2.5, 1.0), (0, 1.0)])
    objs.append(fence)
    return objs, inst


def build_pits(T, L):
    objs, inst = [], []
    pit = T.d["pit"]
    yc, w = pit["y_center"], pit["width"]
    zc = 0.45
    # pit lane surface with entry/exit tapers
    xs = np.linspace(pit["x0"] - 70, pit["x1"] + 70, 120)
    verts, faces, uvs = [], [], []
    for k, x in enumerate(xs):
        t_in = np.clip((x - (pit["x0"] - 70)) / 70, 0, 1)
        t_out = np.clip(((pit["x1"] + 70) - x) / 70, 0, 1)
        f = min(t_in, t_out)
        f = f * f * (3 - 2 * f)
        yl = 7.0 + (yc - w / 2 - 7.0) * f
        yr = 7.0 + (yc + w / 2 - 7.0) * f + 0.5
        for yy in (yl, yr):
            i, _ = T.nearest(x, 0)
            verts.append((x, yy, T.h(i, yy) - 0.005))
            uvs.append((yy / 5.0, x / 5.0))
    for k in range(len(xs) - 1):
        faces.append((2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1))
    pl = G.mesh_obj("PitLane", verts, faces, L["runoff"], uvs=uvs)
    objs.append(pl)
    # pit lane white lines
    for yy in (yc - w / 2 + 0.2, yc + w / 2 - 0.2):
        objs.append(G.box("PitLine", (pit["x1"] - pit["x0"], 0.15, 0.01), loc=((pit["x0"] + pit["x1"]) / 2, yy, zc),
                          mat=L["paint"]))
    # garage building with facade texture
    bx0, bx1 = -180.0, 220.0
    by0, by1 = yc + w / 2 + 3, yc + w / 2 + 21
    H = 12.0
    L_b = bx1 - bx0
    building = G.box("PitBuilding", (L_b, by1 - by0, H), loc=((bx0 + bx1) / 2, (by0 + by1) / 2, H / 2 + zc),
                     mat=L["white_struct"])
    objs.append(building)
    fac = G.mesh_obj("PitFacade", [(bx0, by0 - 0.05, zc), (bx1, by0 - 0.05, zc), (bx1, by0 - 0.05, zc + H),
                                   (bx0, by0 - 0.05, zc + H)], [(0, 1, 2, 3)], L["facade"], smooth=False,
                     uvs=[(0, 0), (L_b / 40.0, 0), (L_b / 40.0, 1), (0, 1)])
    objs.append(fac)
    objs.append(G.box("PitRoof", (L_b + 4, by1 - by0 + 8, 0.4), loc=((bx0 + bx1) / 2, (by0 + by1) / 2 - 3.5, zc + H + 0.3),
                      mat=L["roof"]))
    # control tower at the start line
    st = T.d["start_index"]
    tx = T.x[st] + 6
    objs.append(G.box("ControlTower", (16, 14, 26), loc=(tx, by0 + 5, 13 + zc), mat=L["white_struct"], bev=0.2))
    for k in range(3):
        objs.append(G.box("TowerGlass", (16.2, 14.2, 2.6), loc=(tx, by0 + 5, 15 + k * 3.6 + zc), mat=L["glass"]))
    objs.append(G.box("TowerSign", (14, 0.3, 2.4), loc=(tx, by0 - 2.2, 25 + zc), mat=L["board_black"]))
    # paddock: asphalt + team trucks
    pad = G.mesh_obj("Paddock", [(bx0 - 20, by1, zc - 0.01), (bx1 + 20, by1, zc - 0.01), (bx1 + 20, by1 + 70, zc - 0.01),
                                 (bx0 - 20, by1 + 70, zc - 0.01)], [(0, 1, 2, 3)], L["runoff"], smooth=False,
                     uvs=[(0, 0), (L_b / 6, 0), (L_b / 6, 12), (0, 12)])
    objs.append(pad)
    for mk, mat in (("white", L["truck_white"]), ("blue", L["truck_blue"]), ("red", L["truck_red"]),
                    ("black", L["truck_black"])):
        tf = []
        for k in range(10):
            x = bx0 + 15 + k * 38 + ["white", "blue", "red", "black"].index(mk) * 9
            tf.append(((x, by1 + 14 + (k % 2) * 28, zc), math.pi / 2 if k % 3 else 0.0, 1.0))
        inst.append(("Trucks_" + mk, truck_mesh(L, mat), tf))
    # start / finish gantry with start lights
    i = st
    hw = T.w[i] / 2 + 4
    parts = []
    for side in (1, -1):
        x, y, z = T.p(i, side * hw)
        parts.append(G.box("GantryLeg", (0.8, 0.8, 9), loc=(x, y, z + 4.5), mat=L["steel_paint"]))
    xa, ya, za = T.p(i, hw)
    xb, yb, zb = T.p(i, -hw)
    cx, cy = (xa + xb) / 2, (ya + yb) / 2
    beam = G.box("GantryBeam", (1.2, 2 * hw + 0.8, 1.6), loc=(cx, cy, za + 8.2), mat=L["steel_paint"],
                 rot=(0, 0, T.heading(i)))
    parts.append(beam)
    board = G.box("GantryBoard", (0.2, 8, 1.4), loc=(cx - 0.7, cy, za + 8.2), mat=L["board_black"],
                  rot=(0, 0, T.heading(i)))
    parts.append(board)
    objs += parts
    lights = []
    for k in range(5):
        for r in range(2):
            ly = -2.0 + k * 1.0
            lp = Vector((cx, cy, za + 7.85 + r * 0.6)) + Vector((-math.sin(T.heading(i)) * ly, math.cos(T.heading(i)) * ly, 0)) \
                + Vector((-math.cos(T.heading(i)) * 0.85, -math.sin(T.heading(i)) * 0.85, 0))
            l = G.cylinder("StartLight", 0.2, 0.1, loc=tuple(lp), axis="X", segs=16, mat=L["red_light"])
            l.rotation_euler = (0, 0, T.heading(i))
            lights.append(l)
    objs.append(merge(lights, "StartLights"))
    return objs, inst


def face_track_rz(T, i, side):
    """Yaw that turns a prop's local +Y towards the track centre line."""
    dx, dy = -side * T.nx[i], -side * T.ny[i]
    return math.atan2(-dx, dy)


def build_grandstands(T, L):
    inst = []
    tf = []
    # main straight (south side = right of travel, facing north towards the track)
    for x in np.arange(-260, 300, 42):
        i, _ = T.nearest(x, 0)
        y = T.y[i] - (T.br[i] + 5)
        tf.append(((x, y, T.h(i, -T.br[i])), face_track_rz(T, i, -1), 1.0))
    # outside of T1 and of the final corner
    for i in (int(T.n * 0.115), int(T.n * 0.13), int(T.n * 0.945)):
        side = -1 if T.curv[i] > 0 else 1
        bar = T.bl[i] if side > 0 else T.br[i]
        x, y, z = T.p(i, side * (bar + 8))
        tf.append(((x, y, T.h(i, side * bar)), face_track_rz(T, i, side), 1.0))
    inst.append(("Grandstands", grandstand_mesh(L), tf))
    return inst


def build_lights_and_landmarks(T, L):
    objs, inst = [], []
    # floodlight masts every ~140 m behind the barriers
    tf = []
    for i in range(0, T.n, 70):
        side = 1 if (i // 70) % 2 else -1
        bar = T.bl[i] if side > 0 else T.br[i]
        x, y, z = T.p(i, side * (bar + 9))
        tf.append(((x, y, T.h(i, side * bar)), T.heading(i) + (math.pi / 2 if side > 0 else -math.pi / 2), 1.0))
    inst.append(("LightMasts", light_mast_mesh(L), tf))
    # pedestrian bridge over the track (landmark) in the esses
    i = int(T.n * 0.40)
    hw = T.w[i] / 2 + 6
    for side in (1, -1):
        x, y, z = T.p(i, side * hw)
        objs.append(G.box("BridgePier", (1.2, 1.2, 7.5), loc=(x, y, z + 3.75), mat=L["concrete"]))
    xa, ya, za = T.p(i, hw)
    xb, yb, zb = T.p(i, -hw)
    deck = G.box("BridgeDeck", (3.0, 2 * hw + 2, 1.2), loc=((xa + xb) / 2, (ya + yb) / 2, max(za, zb) + 7.8),
                 mat=L["white_struct"], rot=(0, 0, T.heading(i)))
    objs.append(deck)
    sign = G.mesh_obj("BridgeSign", [(0, -hw, 0), (0, hw, 0), (0, hw, 1.2), (0, -hw, 1.2)], [(0, 1, 2, 3)],
                      L["billboard"], smooth=False, uvs=[(0, 1 / 8.0), (1, 1 / 8.0), (1, 2 / 8.0), (0, 2 / 8.0)])
    sign.location = ((xa + xb) / 2 - math.cos(T.heading(i)) * 1.55, (ya + yb) / 2 - math.sin(T.heading(i)) * 1.55,
                     max(za, zb) + 7.2)
    sign.rotation_euler = (0, 0, T.heading(i) + math.pi)
    objs.append(sign)
    # marshal posts
    tf = []
    for i in range(40, T.n, 120):
        side = -1 if (i // 120) % 2 else 1
        bar = T.bl[i] if side > 0 else T.br[i]
        x, y, z = T.p(i, side * (bar + 3))
        tf.append(((x, y, T.h(i, side * bar)), T.heading(i), 1.0))
    post = merge([G.box("mp", (2.2, 2.2, 2.4), loc=(0, 0, 1.2), mat=L["white_struct"]),
                  G.box("mpr", (2.6, 2.6, 0.2), loc=(0, 0, 2.5), mat=L["truck_red"])], "MarshalPost")
    inst.append(("MarshalPosts", post, tf))
    # braking marker boards before T1 and the hairpin/chicane
    return objs, inst


def build_vegetation(T, L):
    inst = []
    pit = T.d["pit"]
    tf_c, tf_b = [], []
    x0, x1 = T.x.min() - 700, T.x.max() + 700
    y0, y1 = T.y.min() - 700, T.y.max() + 700
    tries = 0
    while (len(tf_c) + len(tf_b)) < 3800 and tries < 60000:
        tries += 1
        x = RNG.uniform(x0, x1)
        y = RNG.uniform(y0, y1)
        i, dist = T.nearest(x, y)
        bar = max(T.bl[i], T.br[i])
        if dist < bar + 22:
            continue
        if pit["x0"] - 120 < x < pit["x1"] + 120 and -60 < y < 160:
            continue
        # cluster trees into woodland patches
        if RNG.random() < 0.35 and dist < 180:  # thinner near the circuit
            continue
        zt = T.z[i] - 1.2
        sc = RNG.uniform(0.75, 1.35)
        if RNG.random() < 0.6:
            tf_c.append(((x, y, zt), RNG.uniform(0, math.pi), sc))
        else:
            tf_b.append(((x, y, zt), RNG.uniform(0, math.pi), sc))
    inst.append(("TreesConifer", tree_mesh("TreeConifer", L["Tree_Conifer"], 7.0, 14.0), tf_c))
    inst.append(("TreesBroadleaf", tree_mesh("TreeBroadleaf", L["Tree_Broadleaf"], 10.0, 11.0), tf_b))
    return inst


def mountains_ring(T, L):
    cx, cy = (T.x.min() + T.x.max()) / 2, (T.y.min() + T.y.max()) / 2
    R = 3800.0
    n = 64
    verts, faces, uvs = [], [], []
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        for h, v in ((-40.0, 0.0), (520.0, 1.0)):
            verts.append((cx + R * math.cos(a), cy + R * math.sin(a), h))
            uvs.append((k / n * 4.0, v))
    for k in range(n):
        faces.append((2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1))
    ob = G.mesh_obj("MountainsRing", verts, faces, L["mountains"], smooth=False, uvs=uvs)
    return ob


def build():
    G.clear_scene()
    T = Track()
    L = track_materials()
    top = G.collection("Circuit")
    colls = {}
    for nm in ("Surfaces", "Barriers", "Pits", "Grandstands", "Landmarks", "Vegetation", "Terrain"):
        colls[nm] = G.collection(nm, top)
    G.set_collection(colls["Surfaces"])
    build_surfaces(T, L)
    G.set_collection(colls["Terrain"])
    terrain(T, L)
    mountains_ring(T, L)
    G.set_collection(colls["Barriers"])
    objs, inst = build_barriers(T, L)
    for name, mesh, tf in inst:
        instance_group(name, mesh, tf)
    G.set_collection(colls["Pits"])
    objs, inst = build_pits(T, L)
    for name, mesh, tf in inst:
        instance_group(name, mesh, tf)
    G.set_collection(colls["Grandstands"])
    for name, mesh, tf in build_grandstands(T, L):
        instance_group(name, mesh, tf)
    G.set_collection(colls["Landmarks"])
    objs, inst = build_lights_and_landmarks(T, L)
    for name, mesh, tf in inst:
        instance_group(name, mesh, tf)
    G.set_collection(colls["Vegetation"])
    for name, mesh, tf in build_vegetation(T, L):
        instance_group(name, mesh, tf)
    print("track objects:", len(bpy.data.objects))
    return T


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets", "blend", "circuit_sierra_azul.blend")
    build()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("saved", out)
