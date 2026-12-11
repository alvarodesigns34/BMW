"""Build the complete BMW M 1000 RR in Blender and save it as a .blend file.

Usage:
    python blender/bike/build_bike.py [output.blend]

Object hierarchy (moving parts have origins on their real pivots):
    BMW_M1000RR                (root, ground under rear axle)
      Chassis                  (sprung mass)
        Steering               (origin on steering axis, local Z = axis)
          ForkSlider           (translates along local Z = suspension travel)
            FrontWheelSpin     (origin on front axle, spins about Y)
        Swingarm               (origin on swingarm pivot, rotates about Y)
          RearWheelSpin        (origin on rear axle, spins about Y)
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

from lib import geom as G, mats  # noqa: E402
from bike import body, chassis, cockpit, dims as D, engine, wheels  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def group(name, parent_coll, objs, par_empty):
    coll = G.collection(name, parent_coll)
    bpy.context.view_layer.update()
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
        if par_empty is not None:
            G.parent(o, par_empty, update=False)
    return coll


def pivot(name, loc, coll, parent=None, z_axis=None, x_axis=None):
    e = G.empty(name, (0, 0, 0), coll, size=0.08)
    if z_axis is not None:
        m = G.frame_matrix(loc, x_axis, z_axis)
        e.matrix_world = m
    else:
        e.location = loc
    if parent is not None:
        G.parent(e, parent)
    return e


def build():
    t0 = time.time()
    G.clear_scene()
    M = mats.library()
    top = G.collection("BMW_M1000RR")
    rigc = G.collection("Rig", top)
    G.set_collection(rigc)

    root = G.empty("BMW_M1000RR", (0, 0, 0), rigc, size=0.3)
    chassis_e = pivot("Chassis", (0, 0, 0), rigc, root)
    steer_o = D.on_axis(0.0)
    steering = pivot("Steering", tuple(D.STEER_P0), rigc, chassis_e, z_axis=D.AXIS_DIR, x_axis=D.AXIS_NRM)
    slider = pivot("ForkSlider", tuple(D.STEER_P0), rigc, steering, z_axis=D.AXIS_DIR, x_axis=D.AXIS_NRM)
    fwheel = pivot("FrontWheelSpin", tuple(D.A_FRONT), rigc, slider)
    swing = pivot("Swingarm", tuple(D.SWINGARM_PIVOT), rigc, chassis_e)
    rwheel = pivot("RearWheelSpin", tuple(D.A_REAR), rigc, swing)

    G.set_collection(top)
    # ---- build subsystems
    fw = wheels.front_wheel(M)
    for o in fw:
        o.location = Vector(o.location) + Vector(D.A_FRONT)
    group("FrontWheel", top, fw, fwheel)
    rw = wheels.rear_wheel(M)
    for o in rw:
        o.location = Vector(o.location) + Vector(D.A_REAR)
    group("RearWheel", top, rw, rwheel)

    group("Frame", top, chassis.frame(M) + chassis.subframe(M), chassis_e)
    drive = engine.chain(M)
    group("Swingarm", top, chassis.swingarm(M) + drive[:1], swing)
    group("Drive", top, drive[1:], chassis_e)
    group("RearShock", top, chassis.rear_shock(M), chassis_e)
    group("ForkUpper", top, chassis.fork_upper(M) + cockpit.handlebars(M), steering)
    group("ForkLower", top, chassis.fork_lower(M), slider)
    group("Rearsets", top, chassis.rearsets(M), chassis_e)
    eng = engine.engine(M)
    group("Engine", top, eng, chassis_e)
    group("Exhaust", top, engine.exhaust(M), chassis_e)
    group("Cooling", top, engine.radiator(M), chassis_e)
    group("Bodywork", top, body.bodywork(M), chassis_e)
    group("Cockpit", top, cockpit.dashboard(M), chassis_e)
    print("bike built in %.1fs, objects: %d" % (time.time() - t0, len(bpy.data.objects)))
    return M


def build_full():
    """Build including the drive sprocket (separate call so chain is built once)."""
    M = build()
    return M


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets", "blend", "bmw_m1000rr.blend")
    build_full()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("saved", out)
