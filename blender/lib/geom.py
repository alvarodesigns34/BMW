"""Geometry helpers for procedural hard-surface modelling with bpy.

Conventions for the motorcycle:  X forward, Y left, Z up, metres.
Rear axle at X=0, ground at Z=0, bike centre plane Y=0.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


# Tessellation quality: "render" for Cycles stills, "web" for the real-time export.
QUALITY = "render"


# --------------------------------------------------------------------------- scene utils
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.curves,
                 bpy.data.objects, bpy.data.collections, bpy.data.node_groups):
        for b in list(coll):
            try:
                coll.remove(b)
            except Exception:
                pass


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    p = parent or bpy.context.scene.collection
    if c.name not in [ch.name for ch in p.children]:
        p.children.link(c)
    return c


_ACTIVE_COLL = [None]


def set_collection(c):
    _ACTIVE_COLL[0] = c


def link(obj, coll=None):
    coll = coll or _ACTIVE_COLL[0] or bpy.context.scene.collection
    coll.objects.link(obj)
    return obj


def mesh_obj(name, verts, faces, mat=None, smooth=True, coll=None, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate(clean_customdata=False)
    if uvs is not None:
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                uvl.data[li].uv = uvs[vi]
    if smooth:
        me.shade_smooth()
    me.update()
    ob = bpy.data.objects.new(name, me)
    if mat is not None:
        assign(ob, mat)
    link(ob, coll)
    return ob


def assign(ob, *mats):
    ob.data.materials.clear()
    for m in mats:
        ob.data.materials.append(m)
    return ob


def set_origin(ob, point):
    """Move object origin to `point` (world) without moving geometry."""
    point = Vector(point)
    mw = ob.matrix_world.copy()
    local = mw.inverted() @ point
    ob.data.transform(Matrix.Translation(-local))
    ob.matrix_world = mw @ Matrix.Translation(local)


def parent(child, par, keep=True, update=True):
    # matrix_world of freshly created/moved objects is stale until the
    # depsgraph is evaluated, so refresh before reading it.
    if update:
        bpy.context.view_layer.update()
    mw = child.matrix_world.copy()
    child.parent = par
    if keep:
        child.matrix_world = mw


def empty(name, loc=(0, 0, 0), coll=None, size=0.1):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = size
    e.location = loc
    link(e, coll)
    return e


# --------------------------------------------------------------------------- modifiers
def subsurf(ob, view=1, render=2):
    m = ob.modifiers.new("Subsurf", "SUBSURF")
    m.levels = view
    m.render_levels = render if QUALITY == "render" else view
    m.quality = 3
    return m


def bevel(ob, width=0.002, segments=2, angle=35, harden=False, clamp=True):
    m = ob.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angle)
    m.harden_normals = harden
    m.use_clamp_overlap = clamp
    return m


def solidify(ob, thick=0.003, offset=-1.0, even=True, rim=True):
    m = ob.modifiers.new("Solidify", "SOLIDIFY")
    m.thickness = thick
    m.offset = offset
    m.use_even_offset = even
    m.use_rim = rim
    return m


def weighted_normals(ob):
    m = ob.modifiers.new("WNormal", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    return m


def mirror_y(ob):
    m = ob.modifiers.new("MirrorY", "MIRROR")
    m.use_axis = (False, True, False)
    m.use_clipping = True
    m.merge_threshold = 0.0005
    return m


def apply_all(ob):
    """Apply all modifiers (used before export of heavy pieces)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    bpy.data.meshes.remove(old)


def smooth_by_angle(ob, angle=40):
    """Mark sharp edges above angle; keeps shading crisp on hard surfaces."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a = e.link_faces[0].normal.angle(e.link_faces[1].normal, 0)
            e.smooth = a < math.radians(angle)
        else:
            e.smooth = True
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()


# --------------------------------------------------------------------------- primitives
def grid_faces(nu, nv, wrap_u=False, wrap_v=False):
    faces = []
    cu = nu if wrap_u else nu - 1
    cv = nv if wrap_v else nv - 1
    for j in range(cv):
        for i in range(cu):
            a = j * nu + i
            b = j * nu + (i + 1) % nu
            c = ((j + 1) % nv) * nu + (i + 1) % nu
            d = ((j + 1) % nv) * nu + i
            faces.append((a, b, c, d))
    return faces


def surface(name, P, mat=None, wrap_u=False, wrap_v=False, flip=False, coll=None, uv=True):
    """P: array (nv, nu, 3) -> quad mesh with UVs."""
    P = np.asarray(P, float)
    nv, nu, _ = P.shape
    verts = P.reshape(-1, 3)
    faces = grid_faces(nu, nv, wrap_u, wrap_v)
    if flip:
        faces = [f[::-1] for f in faces]
    uvs = None
    if uv and not wrap_u and not wrap_v:
        # arc-length based UVs (metres) keep texel density consistent
        du = np.linalg.norm(np.diff(P, axis=1), axis=2)
        dv = np.linalg.norm(np.diff(P, axis=0), axis=2)
        U = np.concatenate([np.zeros((nv, 1)), np.cumsum(du, 1)], 1)
        V = np.concatenate([np.zeros((1, nu)), np.cumsum(dv, 0)], 0)
        uvs = np.stack([U, V], -1).reshape(-1, 2)
    elif uv:
        uu, vv = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv))
        uvs = np.stack([uu, vv], -1).reshape(-1, 2)
    return mesh_obj(name, verts, faces, mat, coll=coll, uvs=uvs)


def revolve(name, profile, segs=64, mat=None, axis="Y", center=(0, 0, 0), cap=False,
            coll=None, angle=2 * math.pi, smooth=True, uv_scale=1.0):
    """Revolve a (radius, axial) profile around an axis. Profile ordered."""
    prof = np.asarray(profile, float)
    n = len(prof)
    if QUALITY == "web" and segs > 48:
        segs = max(48, segs * 5 // 8)
    full = abs(angle - 2 * math.pi) < 1e-6
    ns = segs + 1  # seam ring duplicated so UVs are continuous; welded below
    verts = []
    uvs = []
    plen = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(prof, axis=0), axis=1))])
    for s in range(ns):
        t = angle * s / segs
        c, si = math.cos(t), math.sin(t)
        for k, (r, a) in enumerate(prof):
            if axis == "Y":
                v = (r * c, a, r * si)
            elif axis == "X":
                v = (a, r * c, r * si)
            else:
                v = (r * c, r * si, a)
            verts.append((v[0] + center[0], v[1] + center[1], v[2] + center[2]))
            uvs.append((s / segs * uv_scale, plen[k] / max(plen[-1], 1e-9)))
    faces = []
    for s in range(segs):
        s2 = s + 1
        for k in range(n - 1):
            f = (s * n + k, s * n + k + 1, s2 * n + k + 1, s2 * n + k)
            # drop degenerate quads on the axis (r == 0 on both rings)
            if prof[k][0] == 0 and prof[k + 1][0] == 0:
                continue
            faces.append(f)
    ob = mesh_obj(name, verts, faces, mat, smooth=smooth, coll=coll, uvs=uvs)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(ob.data)
    bm.free()
    if smooth:
        ob.data.shade_smooth()
    # Flip if normals face inward (profile direction dependent)
    _fix_normals(ob)
    return ob


def _fix_normals(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def _uv_cylindrical(ob, axis, center):
    me = ob.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        us = []
        for li, vi in zip(poly.loop_indices, poly.vertices):
            v = me.vertices[vi].co
            if axis == "Y":
                a = math.atan2(v.z - center[2], v.x - center[0]); h = v.y
            elif axis == "X":
                a = math.atan2(v.z - center[2], v.y - center[1]); h = v.x
            else:
                a = math.atan2(v.y - center[1], v.x - center[0]); h = v.z
            us.append([a / (2 * math.pi) + 0.5, h])
        # fix seam wrap within polygon
        mx = max(u[0] for u in us)
        for u in us:
            if mx - u[0] > 0.5:
                u[0] += 1.0
        for li, u in zip(poly.loop_indices, us):
            uvl.data[li].uv = u


def box(name, size, loc=(0, 0, 0), mat=None, coll=None, bev=None, rot=None):
    sx, sy, sz = [s / 2 for s in size]
    v = [(-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
         (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = mesh_obj(name, v, f, mat, smooth=False, coll=coll)
    _uv_box(ob)
    ob.location = loc
    if rot:
        ob.rotation_euler = rot
    if bev:
        bevel(ob, bev, 3, 30)
        weighted_normals(ob)
    return ob


def _uv_box(ob):
    me = ob.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li, vi in zip(poly.loop_indices, poly.vertices):
            co = me.vertices[vi].co
            uv = [co[i] for i in range(3) if i != ax]
            uvl.data[li].uv = uv


def cylinder(name, r, length, loc=(0, 0, 0), axis="Y", segs=32, mat=None, coll=None,
             bev=None, r2=None):
    """Capped cylinder (optionally conical with r2)."""
    r2 = r if r2 is None else r2
    h = length / 2
    prof = [(0, -h), (r, -h), (r2, h), (0, h)]
    ob = revolve(name, prof, segs, mat, axis=axis, coll=coll, smooth=False)
    ob.location = loc
    smooth_by_angle(ob, 35)
    if bev:
        bevel(ob, bev, 2, 30)
    return ob


def tube(name, pts, radius, mat=None, coll=None, res=4, bevel_res=8, radii=None, cyclic=False):
    """Swept circular tube along a smooth (NURBS/poly) path; converted to mesh."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = res
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS" if len(pts) > 2 else "POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1)
        if radii is not None:
            sp.points[i].radius = radii[i] / radius
    if len(pts) > 2:
        sp.order_u = min(4, len(pts))
        sp.use_endpoint_u = True
    sp.use_cyclic_u = cyclic
    ob = bpy.data.objects.new(name, cu)
    link(ob, coll)
    me = to_mesh(ob)
    if mat is not None:
        assign(me, mat)
    return me


def to_mesh(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    new = bpy.data.objects.new(ob.name, me)
    for c in ob.users_collection:
        c.objects.link(new)
    new.matrix_world = ob.matrix_world
    data = ob.data
    bpy.data.objects.remove(ob)
    if isinstance(data, bpy.types.Curve):
        bpy.data.curves.remove(data)
    new.name = new.name.split(".")[0] if new.name.endswith(".001") else new.name
    for p in me.polygons:
        p.use_smooth = True
    return new


def polyline_extrude(name, outline, depth, mat=None, coll=None, plane="XZ", y0=0.0, bev=None):
    """Extrude a 2D outline (list of (a,b)) through `depth` along the normal of plane.

    plane XZ: outline in (x,z), extruded along Y from y0-depth/2 to y0+depth/2.
    """
    n = len(outline)
    verts = []
    for side in (-0.5, 0.5):
        for a, b in outline:
            if plane == "XZ":
                verts.append((a, y0 + side * depth, b))
            elif plane == "XY":
                verts.append((a, b, y0 + side * depth))
            else:  # YZ
                verts.append((y0 + side * depth, a, b))
    faces = [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    if plane == "XZ":
        faces = [f[::-1] for f in faces]
    ob = mesh_obj(name, verts, faces, mat, smooth=False, coll=coll)
    _uv_box(ob)
    if bev:
        bevel(ob, bev, 2, 30)
        weighted_normals(ob)
    return ob


def sweep(name, path, section, mat=None, n_path=40, n_sec=24, up_hint=(0, 1, 0), caps=True,
          coll=None, smooth_path=True):
    """Sweep a varying superellipse section along a path.

    section(t) -> (half_w, half_h, exponent[, dy, dz]) in the local frame where
    w is measured along `up_hint` projected perpendicular to the path and h
    along the remaining normal.
    """
    pts = catmull(path, n_path) if smooth_path else np.asarray(path, float)
    n_path = len(pts)
    T = np.gradient(pts, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    up = np.array(up_hint, float)
    rings = []
    for k in range(n_path):
        t = k / (n_path - 1)
        s = section(t)
        hw, hh, ex = s[0], s[1], s[2]
        dz_off = s[3] if len(s) > 3 else 0.0
        side = up - T[k] * np.dot(up, T[k])
        if np.linalg.norm(side) < 1e-6:
            side = np.cross(T[k], [0, 0, 1])
        side /= np.linalg.norm(side)
        nrm = np.cross(T[k], side)
        ring = []
        for i in range(n_sec):
            th = 2 * math.pi * i / n_sec
            yv, zv = superellipse(np.array([th]), hw, hh, ex)
            ring.append(pts[k] + side * yv[0] + nrm * (zv[0] + dz_off))
        rings.append(ring)
    P = np.array(rings)
    verts = P.reshape(-1, 3).tolist()
    faces = grid_faces(n_sec, n_path, wrap_u=True)
    if caps:
        c0 = len(verts)
        verts.append(P[0].mean(0).tolist())
        verts.append(P[-1].mean(0).tolist())
        for i in range(n_sec):
            j = (i + 1) % n_sec
            faces.append((c0, j, i))
            faces.append((c0 + 1, (n_path - 1) * n_sec + i, (n_path - 1) * n_sec + j))
    ob = mesh_obj(name, verts, faces, mat, coll=coll)
    _fix_normals(ob)
    _uv_box(ob)
    return ob


def transform_mesh(ob, M):
    ob.data.transform(M)
    ob.data.update()


def frame_matrix(origin, x_axis, z_axis):
    """4x4 matrix from origin, X axis and (approximate) Z axis."""
    x = Vector(x_axis).normalized()
    z = Vector(z_axis)
    y = z.cross(x).normalized()
    z = x.cross(y).normalized()
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = Vector(origin)
    return m


# --------------------------------------------------------------------------- curves / maths
def catmull(points, n_out):
    """Centripetal-ish Catmull-Rom through points -> n_out samples (open)."""
    P = np.asarray(points, float)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    seg = len(P) - 3
    out = []
    for k in range(n_out):
        t = k / (n_out - 1) * seg
        i = min(int(t), seg - 1)
        u = t - i
        p0, p1, p2, p3 = P[i], P[i + 1], P[i + 2], P[i + 3]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u ** 2
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3))
    return np.array(out)


def interp_keys(keys, x):
    """Smooth (monotone cubic) interpolation of a list of (x, value) keys."""
    from math import isclose
    xs = np.array([k[0] for k in keys], float)
    ys = np.array([k[1] for k in keys], float)
    order = np.argsort(xs)
    xs, ys = xs[order], ys[order]
    x = np.clip(x, xs[0], xs[-1])
    # PCHIP
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.zeros_like(ys)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0
        else:
            w1 = 2 * h[i] + h[i - 1]
            w2 = h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
    t = (x - xs[i]) / h[i]
    h00 = 2 * t ** 3 - 3 * t ** 2 + 1
    h10 = t ** 3 - 2 * t ** 2 + t
    h01 = -2 * t ** 3 + 3 * t ** 2
    h11 = t ** 3 - t ** 2
    return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]


def superellipse(theta, a, b, n):
    """Point on superellipse; theta 0 = +Z (top), increasing toward +Y (left)."""
    s, c = np.sin(theta), np.cos(theta)
    y = a * np.sign(s) * np.abs(s) ** (2.0 / n)
    z = b * np.sign(c) * np.abs(c) ** (2.0 / n)
    return y, z


def rot_x(v, a):
    c, s = math.cos(a), math.sin(a)
    return np.array([v[0], c * v[1] - s * v[2], s * v[1] + c * v[2]])


def look_rot(direction, up=(0, 0, 1)):
    """Rotation matrix whose +Z axis points along direction."""
    d = Vector(direction).normalized()
    return d.to_track_quat("Z", "Y").to_matrix().to_4x4()
