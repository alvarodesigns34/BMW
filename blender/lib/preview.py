"""Fast Cycles preview renders used for iterative visual inspection."""
import math

import bpy
from mathutils import Vector


def setup(samples=24, res=(960, 600), engine="CYCLES"):
    sc = bpy.context.scene
    sc.render.engine = engine
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 6
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    if sc.world is None:
        sc.world = bpy.data.worlds.new("World")
    w = sc.world
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.55, 0.6, 0.68, 1)
    bg.inputs["Strength"].default_value = 0.6
    if "PreviewSun" not in bpy.data.objects:
        sun = bpy.data.lights.new("PreviewSun", "SUN")
        sun.energy = 3.5
        sun.angle = math.radians(8)
        so = bpy.data.objects.new("PreviewSun", sun)
        so.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
        sc.collection.objects.link(so)
        key = bpy.data.lights.new("PreviewKey", "AREA")
        key.energy = 400
        key.size = 2.0
        ko = bpy.data.objects.new("PreviewKey", key)
        ko.location = (2.5, 2.5, 2.5)
        ko.rotation_euler = (math.radians(55), 0, math.radians(135))
        sc.collection.objects.link(ko)
    if "PreviewFloor" not in bpy.data.objects:
        me = bpy.data.meshes.new("PreviewFloor")
        s = 20
        me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
        fl = bpy.data.objects.new("PreviewFloor", me)
        m = bpy.data.materials.new("PreviewFloorMat")
        m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.35, 0.35, 0.36, 1)
        m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
        me.materials.append(m)
        sc.collection.objects.link(fl)


def camera(loc, target, lens=50, ortho=None, name="PreviewCam"):
    sc = bpy.context.scene
    cam = bpy.data.objects.get(name)
    if cam is None:
        cd = bpy.data.cameras.new(name)
        cam = bpy.data.objects.new(name, cd)
        sc.collection.objects.link(cam)
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = ortho
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens
    cam.data.clip_start = 0.01
    sc.camera = cam
    return cam


def render(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
