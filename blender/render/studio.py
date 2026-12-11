"""Photographic studio scene + the six presentation renders (Cycles).

Usage:
    python blender/render/studio.py [--quality preview|final] [--views a,b,...] [--out DIR]

Views: front34, rear34, side, front_close, engine, studio
"""
import argparse
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

from lib import geom as G  # noqa: E402
from bike import build_bike  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def cyclorama():
    """Seamless studio cove: floor curving up into a back wall."""
    pts = []
    R = 3.0
    for x in np.linspace(-14, 6, 30):
        pts.append((x, 0.0))
    for a in np.linspace(0, math.pi / 2, 24)[1:]:
        pts.append((6 + R * math.sin(a), R - R * math.cos(a)))
    for z in np.linspace(R, 14, 10)[1:]:
        pts.append((6 + R, z))
    P = np.array([[[-y, x, z] for (x, z) in pts] for y in np.linspace(-14, 14, 30)])
    # rotate so the wall is behind the bike for the default camera (wall at -Y side)
    ob = G.surface("Cyclorama", P, None)
    m = bpy.data.materials.new("Studio_Cove")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.06, 0.062, 0.066, 1)
    b.inputs["Roughness"].default_value = 0.42
    b.inputs["Specular IOR Level"].default_value = 0.35
    ob.data.materials.append(m)
    G.subsurf(ob, 1, 2)
    return ob


def area(name, loc, target, size, energy, color=(1, 1, 1), shape="RECTANGLE", size_y=None, spread=180):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = shape
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ld.energy = energy
    ld.color = color
    ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


def lighting():
    area("Key_Softbox", (1.6, 2.2, 3.2), (0.7, 0, 0.6), 2.4, 260, (1.0, 0.98, 0.95), size_y=1.4)
    area("Top_Strip", (0.7, 0.0, 3.4), (0.7, 0, 0.6), 3.2, 150, (1.0, 1.0, 1.0), size_y=0.5)
    area("Rim_Left", (-1.6, 2.6, 1.5), (0.7, 0, 0.7), 2.0, 200, (0.92, 0.96, 1.0), size_y=0.35)
    area("Rim_Right", (-1.2, -2.8, 1.6), (0.7, 0, 0.7), 2.0, 180, (0.92, 0.96, 1.0), size_y=0.35)
    area("Front_Fill", (4.0, -1.5, 1.2), (0.7, 0, 0.6), 1.6, 90, (1.0, 0.97, 0.92))
    area("Kicker_Low", (2.5, 1.0, 0.25), (0.8, 0, 0.4), 1.2, 30, (1.0, 1.0, 1.0))
    w = bpy.data.worlds.new("StudioWorld")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    # subtle gradient sky so chrome & paint pick up soft reflections
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.45
    ramp.color_ramp.elements[0].color = (0.02, 0.02, 0.022, 1)
    ramp.color_ramp.elements[1].position = 0.9
    ramp.color_ramp.elements[1].color = (0.28, 0.29, 0.31, 1)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1
    mr.inputs["From Max"].default_value = 1
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.5


def render_settings(quality):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    final = quality == "final"
    sc.cycles.samples = 128 if final else 24
    sc.cycles.adaptive_threshold = 0.015 if final else 0.05
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 10
    sc.cycles.glossy_bounces = 6
    sc.cycles.transmission_bounces = 8
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.blur_glossy = 0.5
    sc.render.resolution_x = 1920 if final else 960
    sc.render.resolution_y = 1080 if final else 540
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.0
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "8"


def camera(name, loc, target, lens, fstop=None, focus=None):
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.02
    if fstop:
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
        cd.dof.focus_distance = focus if focus else d.length
    return cam


VIEWS = {
    # name: (location, target, focal length, f-stop)
    "front34": ((3.25, 2.05, 1.05), (0.72, 0.0, 0.58), 70, 8.0),
    "rear34": ((-2.1, -2.35, 1.25), (0.62, 0.0, 0.58), 65, 8.0),
    "side": ((0.66, 6.2, 0.62), (0.66, 0.0, 0.60), 85, None),
    "front_close": ((2.35, 0.55, 0.95), (1.42, 0.02, 0.80), 85, 4.0),
    "engine": ((1.45, -1.15, 0.55), (0.82, -0.12, 0.38), 60, 5.6),
    "studio": ((4.6, 3.6, 2.1), (0.68, 0.0, 0.45), 50, 11.0),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quality", default="preview")
    ap.add_argument("--views", default=",".join(VIEWS))
    ap.add_argument("--out", default=os.path.join(ROOT, "renders"))
    ap.add_argument("--save-only", action="store_true", help="set up the studio and save the .blend without rendering")
    ap.add_argument("--steer", type=float, default=0.0, help="steering angle (deg) for presentation")
    args = ap.parse_args([a for a in sys.argv[1:]])
    build_bike.build_full()
    bike = bpy.data.objects["BMW_M1000RR"]
    if args.steer:
        bpy.data.objects["Steering"].rotation_euler.rotate_axis("Z", math.radians(args.steer))
    cyclorama()
    lighting()
    render_settings(args.quality)
    os.makedirs(args.out, exist_ok=True)
    for v in args.views.split(","):
        loc, tgt, lens, fstop = VIEWS[v]
        cam = camera("Cam_" + v, loc, tgt, lens, fstop)
        bpy.context.scene.camera = cam
        t = time.time()
        bpy.context.scene.render.filepath = os.path.join(args.out, "%s.png" % v)
        if args.save_only:
            continue
        bpy.ops.render.render(write_still=True)
        print("rendered %s in %.0fs" % (v, time.time() - t))
    if args.quality == "final" or args.save_only:
        os.makedirs(os.path.join(ROOT, "assets", "blend"), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "assets", "blend", "studio_presentation.blend"),
                                    compress=True)


if __name__ == "__main__":
    main()
