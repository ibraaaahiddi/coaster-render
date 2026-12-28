"""Rider integration for film #2 (how-roller-coasters-stop).

Imports brakes/assets/person/remy.fbx (left seat) and the-boss.fbx (right seat),
scales each to adult height, seats them in the hero car's front row with hands
resting on the lap-bar crossbar and feet on the pedal box, and drives per-frame
pose-bone emotion (lean, arms-up thrill, head nods) so they read as real coaster
riders through the brake run.

All animation is a pure function of frame (deterministic), matching the film's
apply_frame convention.  No keyframes are authored - pose bones are overwritten
each frame, so renders are resumable and scrub-safe.
"""
import math
import os

import bpy
from mathutils import Vector

import c_common as C
from c_common import FPS, S

HERE = os.path.dirname(os.path.abspath(__file__))
# repo-local copies first (cloud-safe: the render repo carries brakes/assets/person),
# public assets dir as fallback for local dev runs without the copies.
RIDER_DIR = os.environ.get("BRAKES_RIDER_DIR") or os.path.join(HERE, "assets", "person")
if not os.path.isdir(RIDER_DIR):
    RIDER_DIR = os.path.abspath(os.path.join(HERE, "..", "public", "assets", "person"))

# Seated solves (solved offline by coordinate descent against the car-local rig;
# see the IK run notes): hips on the seat cushion, wrists on top of the lap-bar
# crossbar (car-local y 0.575, z 1.262), ankles over the pedal box (y ~0.50, z ~0.86).
# Armature matrices are car-local (the armature is parented to the hero car root).
RIDER_SPECS = {
    "remy": {
        "fbx": "remy.fbx", "height": 1.66,
        "arm_loc": (-0.3702, 0.2162, 0.0175),
        "arm": {  # (ArmX, ArmZ, ForeX, ForeZ) magnitudes; the right side mirrors Z
            "L": (0.030, 1.110, 0.270, 0.970),
            "R": (0.090, 1.170, 0.170, 0.870),
        },
        "leg": {"L": (2.640, -2.312), "R": (2.640, -2.256)},   # (UpLegX, LegX)
    },
    "boss": {
        "fbx": "the-boss.fbx", "height": 1.88,
        "arm_loc": (0.3700, 0.2103, 0.0266),
        "arm": {
            "L": (0.500, 0.940, -0.180, 1.210),
            "R": (0.500, 0.940, -0.180, 1.210),
        },
        "leg": {"L": (2.520, -2.304), "R": (2.520, -2.304)},
    },
}

# Arms-up "thrill" pose (blended in when arm_raise -> 1): arm lifted overhead +
# elbows softly bent.  Bone axes are identical on both Mixamo rigs.
UP_ARM_X, UP_ARM_Z, UP_FORE_X, UP_FORE_Z = -1.30, 0.08, -0.10, 0.22


def import_rider(name, fbx_name, target_h):
    """Import one FBX freshly, drop its action, scale to target height, face +Y (car
    forward), return the armature created by THIS import (not any earlier one)."""
    before = set(o.name for o in bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(RIDER_DIR, fbx_name))
    fresh = [o for o in bpy.data.objects if o.name not in before]
    arms = [o for o in fresh if o.type == "ARMATURE"]
    if not arms:
        raise RuntimeError("no armature imported from %s" % fbx_name)
    arm = arms[0]
    arm.name = name
    if arm.animation_data:
        arm.animation_data_clear()
    # Mixamo rigs: +90 X stands them up facing -Y; a further 180 Z turns them to +Y.
    arm.rotation_euler = (math.radians(90.0), 0.0, math.radians(180.0))
    bpy.context.view_layer.update()
    # Native height from the evaluated skinned mesh bounds (bones alone under-report).
    dg = bpy.context.evaluated_depsgraph_get()
    zs = []
    for k in fresh:
        if k.type != "MESH":
            continue
        ke = k.evaluated_get(dg)
        for c in ke.bound_box:
            zs.append((ke.matrix_world @ Vector(c)).z)
    native_h = max(zs) - min(zs)
    # the importer already set armature scale 0.01 -> multiply, never overwrite
    nat = arm.scale.x
    s = nat * target_h / max(native_h, 1e-6)
    arm.scale = (s, s, s)
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    bpy.context.view_layer.update()
    print("RIDER %s imported scale=%.4f (native %.2f m -> %.2f m)" % (name, s, native_h, target_h), flush=True)
    return arm


def build_riders():
    """Import remy (left seat) and boss (right seat), parent to the hero car root and
    place them in the car-local seated solves.  Called once from build_all."""
    import c_train  # noqa: F401  (ensure S["train"] exists)
    car0 = S["train"]["cars"][0]["root"]
    riders = {}
    for tag in ("remy", "boss"):
        spec = RIDER_SPECS[tag]
        arm = import_rider(tag, spec["fbx"], spec["height"])
        arm.parent = car0
        arm.location = Vector(spec["arm_loc"])
        arm.rotation_euler = (math.radians(90.0), 0.0, math.radians(180.0))
        riders[tag] = arm
    S["riders"] = riders
    return riders


# ---------------------------------------------------------------------------
# Emotion curve: pure function of frame.  (lean, arm_raise, head_pitch)
# Story: gripping the bar on the brake run (POV hook + wide) -> magnet run thrill
# with hands up -> relaxing as the car slows -> calm, hands back on the bar at the
# clamp and the stop.
# ---------------------------------------------------------------------------
def _smoothstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _lerp(a, b, t):
    return a + (b - a) * t


def emotion_params(frame):
    # keyed targets (frame, lean, arm_raise, head_nod) with smooth interpolation
    keys = [
        (0,    0.04, 0.00, -0.02),   # S1 hook/wide: braced, gripping, looking ahead
        (60,   0.10, 0.00,  0.00),
        (150,  0.16, 0.10,  0.04),   # S4-S5 braking begins under the magnets
        (270,  0.30, 0.95,  0.10),   # S6-S8 magnet run peak: leaning in, hands up
        (414,  0.26, 0.90,  0.08),   # S9-S11 X-ray
        (558,  0.16, 0.75,  0.04),   # S12 slowing
        (642,  0.06, 0.20,  0.00),   # S13-S14 spent wave: hands coming down
        (700,  0.02, 0.00,  0.00),   # S15 clamp: back on the bar
        (852,  0.00, 0.00,  0.00),   # S17 stopped: upright, catching breath
        (952,  0.00, 0.00,  0.00),
        (974,  0.08, 0.94,  0.08),   # S18 pull-back: BOTH throw their arms up - we made it
        (998,  0.08, 0.96,  0.06),   # hold the cheer over the park skyline
        (1024, 0.03, 0.10,  0.00),   # settle, hands drop back to the bar for the dive
        (1042, 0.04, 0.00, -0.02),   # exact S1 frame-0 POV pose (loop)
        (1080, 0.04, 0.00, -0.02),
    ]
    lean = armr = nod = 0.0
    for i in range(len(keys) - 1):
        f0, l0, a0, n0 = keys[i]
        f1, l1, a1, n1 = keys[i + 1]
        if f0 <= frame <= f1:
            u = (frame - f0) / float(f1 - f0)
            u = u * u * (3.0 - 2.0 * u)
            lean = _lerp(l0, l1, u)
            armr = _lerp(a0, a1, u)
            nod = _lerp(n0, n1, u)
            break
    else:
        lean, armr, nod = keys[-1][1:]
    breath = 0.012 * math.sin(frame * 0.19)
    return lean + breath, armr, nod + breath * 0.5


def _set(arm, bone, x, y, z):
    pb = arm.pose.bones.get(bone)
    if pb is not None:
        pb.rotation_euler = (x, y, z)


def apply_riders(frame, train=None):
    """Pose both riders for `frame`.  Called from c_shots.apply_frame each frame."""
    riders = S.get("riders")
    if not riders:
        return
    lean, armraise, nod = emotion_params(frame)
    for tag in ("remy", "boss"):
        arm = riders[tag]
        spec = RIDER_SPECS[tag]
        # --- legs (static seated solve)
        for side in ("L", "R"):
            sx = "Left" if side == "L" else "Right"
            up, leg = spec["leg"][side]
            _set(arm, "mixamorig:%sUpLeg" % sx, up, 0.0, 0.0)
            _set(arm, "mixamorig:%sLeg" % sx, leg, 0.0, 0.0)
            _set(arm, "mixamorig:%sFoot" % sx, 0.18, 0.0, 0.0)
        # --- arms: blend bar grip -> arms-up thrill
        e = max(0.0, min(1.0, armraise))
        e = e * e * (3.0 - 2.0 * e)
        for side, sgn in (("L", 1.0), ("R", -1.0)):
            sx = "Left" if side == "L" else "Right"
            ax, az, fx, fz = spec["arm"][side]
            _set(arm, "mixamorig:%sArm" % sx,
                 _lerp(ax, UP_ARM_X, e), 0.0, sgn * _lerp(az, UP_ARM_Z, e))
            _set(arm, "mixamorig:%sForeArm" % sx,
                 _lerp(fx, UP_FORE_X, e), 0.0, sgn * _lerp(fz, UP_FORE_Z, e))
        # --- spine + head
        _set(arm, "mixamorig:Spine",  lean * 0.5, 0.0, 0.0)
        _set(arm, "mixamorig:Spine1", lean * 0.5, 0.0, 0.0)
        _set(arm, "mixamorig:Spine2", lean * 0.4, 0.0, 0.0)
        _set(arm, "mixamorig:Head",   nod, 0.0, 0.0)
        _set(arm, "mixamorig:Neck",   -nod * 0.4, 0.0, 0.0)
    bpy.context.view_layer.update()
