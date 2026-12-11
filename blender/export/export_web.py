"""Export the Blender-built motorcycle and circuit for the real-time web experience.

Usage:  python blender/export/export_web.py [bike|track|all]

Outputs (web/assets/):
    bike.glb    articulated motorcycle (Chassis, Steering, ForkSlider, Swingarm,
                FrontWheelSpin, RearWheelSpin nodes keep their pivots)
    circuit.glb full venue, repeated props as EXT_mesh_gpu_instancing
    track.json  centre-line samples used by the physics engine
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import bpy  # noqa: E402

from lib import geom as G  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "build", "raw")          # optimised by tools/optimize_assets.sh
WEB = os.path.join(ROOT, "web", "assets")

PIVOTS = ("Chassis", "Steering", "ForkSlider", "Swingarm", "FrontWheelSpin", "RearWheelSpin")


def join_children(empty, name):
    kids = [o for o in empty.children if o.type == "MESH"]
    if not kids:
        return None
    for o in kids:
        if o.modifiers:
            G.apply_all(o)
    bpy.context.view_layer.update()
    ctx = {"active_object": kids[0], "selected_editable_objects": kids, "selected_objects": kids}
    with bpy.context.temp_override(**ctx):
        bpy.ops.object.join()
    kids[0].name = name
    return kids[0]


def export_glb(path, **extra):
    opts = dict(
        filepath=path, export_format="GLB", use_selection=False, export_apply=True, export_yup=True,
        export_texcoords=True, export_normals=True, export_tangents=False, export_materials="EXPORT",
        export_image_format="AUTO", export_cameras=False, export_lights=False, export_extras=True,
        export_draco_mesh_compression_enable=False, export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14, export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=12,
    )
    opts.update(extra)
    try:
        bpy.ops.export_scene.gltf(**opts)
    except TypeError as e:
        print("exporter option fallback:", e)
        for k in list(opts):
            if k.startswith("export_draco"):
                opts.pop(k)
        bpy.ops.export_scene.gltf(**opts)
    print("exported", path, "%.1f MB" % (os.path.getsize(path) / 1e6))


def export_bike():
    from bike import build_bike
    G.QUALITY = "web"   # lighter tessellation for real-time use
    build_bike.build_full()
    # the studio-only objects are not part of the bike
    for nm in PIVOTS:
        e = bpy.data.objects[nm]
        join_children(e, nm + "_Mesh")
    # lower subdivision density for real-time use was applied via viewport levels
    tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    print("bike triangles:", tris)
    export_glb(os.path.join(OUT, "bike.glb"))


def export_track():
    from track import build_track, layout
    build_track.build()
    export_glb(os.path.join(OUT, "circuit.glb"), export_gpu_instances=True)
    data = layout.build()
    with open(os.path.join(WEB, "track.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print("track.json samples:", len(data["x"]))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(WEB, exist_ok=True)
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("bike", "all"):
        export_bike()
    if what in ("track", "all"):
        export_track()
