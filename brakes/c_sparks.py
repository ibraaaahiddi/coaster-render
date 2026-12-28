"""Cinematic spark shower for the fin-brake clamp (S16, around CLAMP_FRAME).

The spring-loaded pads bite the moving steel fin at CLAMP_FRAME: a burst of hot
embers sprays out of the pad slot mouth, then a short trickle cools and falls.

Everything is a closed-form pure function of frame (linear drag + gravity), so
any frame can be rendered in isolation and renders stay resumable.  Embers are
unit octahedra stretched along their velocity (motion-streak look, since the
film renders without vector blur) sharing one ObjectInfo-driven emission
material (c_materials "spark").
"""
import math
import random

import bpy
from mathutils import Matrix, Vector

import c_common as C
from c_common import S

# envelope (frames)
SPARK_BITE = C.CLAMP_FRAME               # 812: pads hit the fin
SPARK_G0 = C.CLAMP_FRAME - 1             # first touch embers (811)
SPARK_F1 = C.CLAMP_FRAME + 30            # everything gone by here
SPARK_N_BURST = 40
SPARK_N_TRICKLE = 30
GRAV = -0.0058                           # units / frame^2
DRAG = 0.085                             # 1 / frame  (terminal v = GRAV / DRAG)


def _streak_mesh():
    me = bpy.data.meshes.get("spark_streak")
    if me is not None:
        return me
    v = [(0.5, 0.0, 0.0), (-0.5, 0.0, 0.0),
         (0.0, 0.5, 0.0), (0.0, -0.5, 0.0), (0.0, 0.0, 0.5), (0.0, 0.0, -0.5)]
    f = [(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2),
         (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)]
    me = bpy.data.meshes.new("spark_streak")
    me.from_pydata(v, [], f)
    me.update()
    return me


def _ember_specs():
    """Deterministic ember list: origin / velocity in caliper-local coords (x left<0)."""
    rng = random.Random(812)
    specs = []
    # burst at the bite: the pads slam shut on the fin and throw embers out of the slot
    # mouth (+y / +x / vertical spray, mapped from the S16 camera NDC so the shower reads)
    for i in range(SPARK_N_BURST):
        mouth = rng.random() < 0.65
        if mouth:      # out of the mouth, fanning across the slot and along the fin travel
            ox = rng.uniform(-0.11, 0.02)
            oy = rng.uniform(-0.21, -0.16)
            oz = rng.uniform(-0.28, -0.02)
            dx, dy, dz = rng.uniform(0.55, 1.0), rng.uniform(0.2, 0.9), rng.uniform(-0.6, 0.7)
        else:          # off the top / bottom lip of the pad slot
            ox = rng.uniform(-0.10, 0.02)
            oy = rng.uniform(-0.19, -0.05)
            top = rng.random() < 0.55
            oz = (rng.uniform(-0.03, 0.0) if top else rng.uniform(-0.29, -0.26))
            dx = rng.uniform(0.3, 0.9)
            dy = rng.uniform(-0.1, 0.5)
            dz = rng.uniform(0.4, 1.0) if top else -rng.uniform(0.4, 1.0)
        sp = rng.uniform(0.020, 0.070) * (0.55 + 0.45 * rng.random())
        d = Vector((dx, dy, dz)).normalized()
        big = rng.random() < 0.18
        specs.append({
            "fs": SPARK_G0 + (0 if rng.random() < 0.6 else 1),
            "life": rng.randint(12, 20),
            "o": Vector((ox, oy, oz)),
            "v0": d * sp,
            "w": rng.uniform(0.010, 0.014) if big else rng.uniform(0.0045, 0.0085),
            "big": big,
        })
    # trickle after the bite: fewer, falling from the contact lip, dying out fast
    for i in range(SPARK_N_TRICKLE):
        fs = SPARK_BITE + 1 + int((rng.random() ** 1.6) * 17)
        top = rng.random() < 0.35
        ox = rng.uniform(-0.09, 0.01)
        oy = rng.uniform(-0.20, -0.08)
        oz = (rng.uniform(-0.03, 0.0) if top else rng.uniform(-0.28, -0.24))
        sp = rng.uniform(0.008, 0.026)
        dx = rng.uniform(0.25, 0.8)
        dy = rng.uniform(0.05, 0.55)
        dz = rng.uniform(0.25, 0.8) if top else -rng.uniform(0.25, 0.8)
        d = Vector((dx, dy, dz)).normalized()
        big = rng.random() < 0.08
        specs.append({
            "fs": fs,
            "life": rng.randint(10, 16),
            "o": Vector((ox, oy, oz)),
            "v0": d * sp,
            "w": rng.uniform(0.009, 0.012) if big else rng.uniform(0.0040, 0.0072),
            "big": big,
        })
    return specs


def build_sparks():
    """Create the ember objects, the contact-glow slab and the bite flash light."""
    M = S["mats"]
    me = _streak_mesh()
    mat = M["spark"]
    embers = []
    objs = []
    if len(me.materials) == 0:
        me.materials.append(mat)
    for i, sp in enumerate(_ember_specs()):
        ob = bpy.data.objects.new("spark_e%02d" % i, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.hide_render = True
        ob.color = (0.0, 0.0, 0.0, 1.0)
        sp["ob"] = ob
        embers.append(sp)
        objs.append(ob)

    # contact glow: a thin hot slab sitting in the mouth of the pad slot (left side)
    gsz = bpy.data.meshes.new("spark_glow")
    sv = [(0.5, 0.0, 0.0), (-0.5, 0.0, 0.0),
          (0.0, 0.5, 0.0), (0.0, -0.5, 0.0), (0.0, 0.0, 0.5), (0.0, 0.0, -0.5)]
    sf = [(0, 2, 4), (0, 4, 3), (0, 3, 5), (0, 5, 2),
          (1, 4, 2), (1, 3, 4), (1, 5, 3), (1, 2, 5)]
    gsz.from_pydata(sv, [], sf)
    gsz.update()
    gsz.materials.append(mat)
    glow = bpy.data.objects.new("spark_glow", gsz)
    bpy.context.scene.collection.objects.link(glow)
    glow.hide_render = True
    glow.color = (0.0, 0.0, 0.0, 1.0)

    # warm point-light flash at the bite
    li = bpy.data.lights.new("spark_flash", "POINT")
    li.energy = 0.0
    li.color = (1.0, 0.55, 0.22)
    li.shadow_soft_size = 0.035
    lo = bpy.data.objects.new("spark_flash", li)
    bpy.context.scene.collection.objects.link(lo)
    calM = C.get_brake_run().frame(C.CAL_S)
    lo.matrix_world = calM @ Matrix.Translation((-0.17, -0.19, -0.12))
    try:
        li.cycles.cast_shadow = True
    except Exception:  # noqa: BLE001
        pass

    S["sparks"] = {"embers": embers, "glow": glow, "flash": lo, "objs": objs}
    print("SPARKS built: %d embers" % len(embers), flush=True)
    return S["sparks"]


def _heat(a):
    """Ember colour * brightness for normalised age a in [0, 1]."""
    if a < 0.35:
        u = a / 0.35
        col = (1.0, 0.56 - 0.20 * u, 0.16 - 0.09 * u)      # hot amber -> orange
    elif a < 0.75:
        u = (a - 0.35) / 0.40
        col = (1.0, 0.36 - 0.20 * u, 0.07 - 0.04 * u)      # orange -> red-orange
    else:
        u = (a - 0.75) / 0.25
        col = (1.0 - 0.25 * u, 0.16 - 0.10 * u, 0.03 - 0.022 * u)   # cooling red
    bright = 4.2 * (1.0 - a) ** 1.1 + 0.55
    return col, bright


def _flight(e, k):
    """Closed-form position + velocity of ember e at k frames after spawn (drag + gravity)."""
    d = DRAG
    ex = math.exp(-d * k)
    vg = Vector((0.0, 0.0, GRAV / d))
    v0 = e["v0"]
    p = e["o"] + (v0 - vg) * ((1.0 - ex) / d) + vg * k
    v = v0 * ex + vg * (1.0 - ex)
    return p, v


def animate(frame):
    """Pose every ember, the contact glow and the flash for `frame` (pure function)."""
    sp = S.get("sparks")
    if not sp:
        return
    active = 0
    if SPARK_G0 <= frame <= SPARK_F1:
        calM = C.get_brake_run().frame(C.CAL_S)
        for e in sp["embers"]:
            ob = e["ob"]
            k = frame - e["fs"]
            if k < 0 or k > e["life"]:
                if not ob.hide_render:
                    ob.hide_render = True
                continue
            active += 1
            p, v = _flight(e, float(k))
            spd = v.length
            a = k / float(e["life"])
            col, bright = _heat(a)
            w = e["w"] * (1.0 - 0.50 * a)
            length = max(w * 1.5, spd * 0.90)
            ob.hide_render = False
            ob.color = (col[0] * bright, col[1] * bright, col[2] * bright, 1.0)
            q = v.to_track_quat("X", "Z") if spd > 1e-6 else None
            R = q.to_matrix().to_4x4() if q is not None else Matrix.Identity(4)
            ob.matrix_world = calM @ Matrix.Translation(p) @ R @ Matrix.Diagonal((length, w, w, 1.0))
        # contact glow slab: white-hot for 3 frames, then cools fast
        kk = frame - SPARK_G0
        glow = sp["glow"]
        if 0 <= kk <= 7:
            gb = 7.0 * math.exp(-kk / 1.8) + 0.8
            glow.hide_render = False
            glow.color = (1.0 * gb, 0.50 * gb, 0.15 * gb, 1.0)
            # vertical hot bar right in the slot mouth, hugging the fin's leading edge
            sx = 0.040 + 0.016 * math.exp(-kk / 2.0)
            glow.matrix_world = (calM @ Matrix.Translation((0.004, -0.205, C.CAL_PAD_Z))
                                 @ Matrix.Diagonal((sx, 0.012, 0.132 + 0.016 * math.exp(-kk / 1.5), 1.0)))
        else:
            if not glow.hide_render:
                glow.hide_render = True
        # flash light pulse
        li = sp["flash"].data
        if kk >= 0:
            li.energy = 14.0 * math.exp(-kk / 2.3)
        else:
            li.energy = 0.0
    else:
        for e in sp["embers"]:
            if not e["ob"].hide_render:
                e["ob"].hide_render = True
        if not sp["glow"].hide_render:
            sp["glow"].hide_render = True
        sp["flash"].data.energy = 0.0
    S["sparks"]["active"] = active
