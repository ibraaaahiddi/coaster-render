"""Scene assembly + the pure apply_frame(frame) choreography for film #7
("Why This Track Twists: the Heartline Roll" - why-track-twists-heartline-roll).

Reuses the brakes/coaster kit read-only: materials, the cobalt two-car train, Remy
(the right-hand rider is hidden), the lagoon water + islands, the park skyline and the
golden-hour world / lights / camera helpers.  The brakes kit circuit track is hidden and
the heartline track from h_track.py takes its place: a 46 m corkscrew around the straight
gold heartline, with the gold chest dot riding the line.

The rider model is anchored on Remy's own rig: h_measure.measure_remy() reads the seated
Spine2 (chest) and Head bones in car-local coordinates and H.set_chest_head() re-anchors
the whole model (heartline, roll frame, ghost, radii) on those measured points.

Shot list (CUTS in h_common.py):
  S1  hook       elevated 3/4 from the sunlit side, tracking the train: it rolls upside
                 down over the straight gold heartline at 1.65 s (chest dot glued to the
                 line); park skyline (ferris, giga, drop tower, gate) sits above the roll.
                 The camera sits ~8 m off the track and ~1.9 m above the heartline so the
                 spine that orbits the heartline passes under the train, never in front
                 of the lens; lens 24 keeps the whole two-car train in frame all 4 s
  S2  cut        2D end-view blueprint (composer) - raw is a placeholder aerial hold
  S3  rule       side-on tracking locked to the heartline: rails + car corkscrew around the
                 straight gold line while the chest dot stays dead centre
  S4  turn       GHOST, whole shot (10.7-15.1 s): red ghost train (open tub + backrest +
                 torso, glowing chest dot and white-hot head sphere) rolls about the centre
                 of LEVEL red rails (rails only - no ties/spine to block the lens); camera
                 sits on the roll axis 10 m ahead, so the head orbit projects as a true
                 circle around image centre.  The ghost lands upright at
                 T_GHOST_END = 14.046 s and glides on upright to the cut
  S5  release    slow-motion rider close-up, side-on locked to the heart: the car turns and
                 the seat's push rotates (force dial in composer), body barely moves
  S6  payoff     high 3/4 from the north-east, wide: the whole corkscrew spiralling around
                 the straight gold line, park skyline behind the far end
  S7  reframe    3/4 front tracking from the north-east on the calm exit glide
  S8  end card   same camera, holds; composer dims it for the end card
"""
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

import h_common as H
from h_common import clamp, lerp, seg
import h_track as HT
import h_measure

import c_common as C
S = C.S

# AgX-safe emission colours/strengths (the earlier 2.6-5.0 gold clipped to white)
GOLD_C = (1.0, 0.62, 0.09)
DOT_C = (1.0, 0.70, 0.13)
RED_C = (0.95, 0.09, 0.04)
GHOST_C = (1.0, 0.14, 0.06)
GHOST_CHEST_C = (1.0, 0.36, 0.10)
WHEAD_C = (1.0, 0.93, 0.82)


def _lerp3(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


def _smooth(u):
    u = clamp(u)
    return u * u * (3.0 - 2.0 * u)


def _descendants(ob):
    out = [ob]
    for ch in ob.children:
        out.extend(_descendants(ch))
    return out


def _show(ob, on):
    if ob is None:
        return
    ob.hide_render = not on
    ob.hide_viewport = not on


def _show_list(objs, on):
    for ob in objs:
        _show(ob, on)


def _set_em(mat_name, strength):
    m = S["mats"].get(mat_name)
    if m is None:
        return
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Emission Strength"].default_value = float(strength)


def _set_em_color(mat_name, rgb):
    m = S["mats"].get(mat_name)
    if m is None:
        return
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Emission Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)


# ---------------------------------------------------------------------------
# scene build
# ---------------------------------------------------------------------------
def build_all(samples=16, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    import resource
    import c_materials
    import c_park
    import c_riders
    import c_shots
    import c_track
    import c_train

    t0 = time.perf_counter()

    def _step(label):
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        print("[heartline build] %-20s t=%6.1fs maxrss=%.0fMB objects=%d" % (
            label, time.perf_counter() - t0, rss, len(bpy.data.objects)), flush=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    S.clear()
    S["objs"] = {}
    S["mats"] = {}
    S["groups"] = {}

    c_materials.build_materials()
    _step("materials")
    c_train.build_train()
    _step("train")
    c_riders.build_riders()
    _step("riders")

    chest, head, _info = h_measure.measure_remy()
    anch = H.set_chest_head(chest, head)
    print("[heartline] anchor CHEST=(%.3f, %.3f, %.3f) HEAD=(%.3f, %.3f, %.3f) "
          "RAIL_RAD=%.4f R_GHOST_HEAD=%.4f R_REAL_HEAD=%.4f" % (
              anch["CHEST"][0], anch["CHEST"][1], anch["CHEST"][2],
              anch["HEAD"][0], anch["HEAD"][1], anch["HEAD"][2],
              anch["RAIL_RAD"], anch["R_GHOST_HEAD"], anch["R_REAL_HEAD"]), flush=True)

    c_track.build_track()
    _step("kit track")
    # the kit circuit track is replaced by the heartline roll; keep the lagoon + islands
    for ob in S["groups"].get("track", []):
        _show(ob, False)
    c_park.build_park()
    _step("park")
    HT.build_h_set()
    _step("heartline set")

    # keep only Remy; the right-hand rider (the boss) is hidden for this film
    for ob in _descendants(S["riders"]["boss"]):
        _show(ob, False)
    for ob in bpy.data.objects:
        if "_brake_fin" in ob.name:
            _show(ob, False)
    real = []
    for car in S["train"]["cars"]:
        real += _descendants(car["root"])
    for bg in S["train"]["bogies"].values():
        real += _descendants(bg["root"])
    S["hl_real_objs"] = real

    c_shots.setup_scene(samples=samples, prefer_gpu=gpu, denoise=denoise)
    _step("setup_scene")
    c_shots.build_world()
    _step("world")
    c_shots.build_lights()
    _step("lights")
    c_shots.build_camera()
    _step("camera")

    sc = S["scene"]
    sc.render.resolution_percentage = int(percent)
    sc.view_settings.exposure = float(exposure)
    if threads and threads > 0:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = int(threads)
    return S


# ---------------------------------------------------------------------------
# placement
# ---------------------------------------------------------------------------
def _place_train(s):
    for car in S["train"]["cars"]:
        car["root"].matrix_world = HT.frame_matrix(s + car["off"])
        for pv in car["pivots"]:
            pv.rotation_euler = (0.0, 0.0, 0.0)
    for bg in S["train"]["bogies"].values():
        sb = s + bg["off"]
        bg["root"].matrix_world = HT.frame_matrix(sb)
        for wob, R in bg["wheels"]:
            wob.rotation_euler = (-(sb / R % H.TAU), 0.0, 0.0)


def _place_ghost(s):
    g = S["hl_ghost"]
    g["train"].matrix_world = HT.frame_matrix(s, ghost=True)
    g["head"].location = Vector(H.ghost_head(s))
    g["chest"].location = Vector(H.ghost_chest(s))


def _pose_remy(armraise, lean, nod):
    import c_riders as CR
    spec = CR.RIDER_SPECS["remy"]
    arm = S["riders"]["remy"]
    for side in ("L", "R"):
        sx = "Left" if side == "L" else "Right"
        up, leg = spec["leg"][side]
        CR._set(arm, "mixamorig:%sUpLeg" % sx, up, 0.0, 0.0)
        CR._set(arm, "mixamorig:%sLeg" % sx, leg, 0.0, 0.0)
        CR._set(arm, "mixamorig:%sFoot" % sx, 0.18, 0.0, 0.0)
    e = clamp(armraise)
    e = e * e * (3.0 - 2.0 * e)
    for side, sgn in (("L", 1.0), ("R", -1.0)):
        sx = "Left" if side == "L" else "Right"
        ax, az, fx, fz = spec["arm"][side]
        CR._set(arm, "mixamorig:%sArm" % sx, lerp(ax, CR.UP_ARM_X, e), 0.0, sgn * lerp(az, CR.UP_ARM_Z, e))
        CR._set(arm, "mixamorig:%sForeArm" % sx, lerp(fx, CR.UP_FORE_X, e), 0.0,
                sgn * lerp(fz, CR.UP_FORE_Z, e))
    CR._set(arm, "mixamorig:Spine", lean * 0.5, 0.0, 0.0)
    CR._set(arm, "mixamorig:Spine1", lean * 0.5, 0.0, 0.0)
    CR._set(arm, "mixamorig:Spine2", lean * 0.4, 0.0, 0.0)
    CR._set(arm, "mixamorig:Head", nod, 0.0, 0.0)
    CR._set(arm, "mixamorig:Neck", -nod * 0.4, 0.0, 0.0)


def _rider_pose(shot, t, s):
    """(armraise, lean, nod) for Remy: gripping and calm through the roll, thrill in the wide."""
    nod = 0.03 * math.sin(t * 1.9)
    if shot == "S1":
        return 0.0, 0.05, nod
    if shot == "S3":
        return 0.0, 0.03, nod
    if shot == "S4":
        return 0.0, 0.03, nod
    if shot == "S5":
        return 0.0, 0.03 + 0.02 * math.sin(t * 2.2), nod
    if shot == "S6":
        return 0.88, 0.10, nod + 0.06
    if shot == "S7":
        k = _smooth((t - 24.6) / 3.5)
        return lerp(0.80, 0.30, k), lerp(0.08, 0.03, k), nod
    return 0.28, 0.02, nod


# ---------------------------------------------------------------------------
# cameras
# ---------------------------------------------------------------------------
def _shot_camera(shot, frame, f0, f1, t, s, ghost):
    import c_shots as CS
    u = (frame - f0) / float(f1 - f0)
    us = _smooth(u)
    hx = H.heart(s)[0]
    hc = (hx, H.ZX, H.ZZ)
    if shot == "S1":
        # elevated 3/4 from the sunlit side, travelling just ahead of the train; lens 24,
        # the two-car train stays in frame all shot (x ~60..1040, y ~760..1300), the park
        # skyline sits on the horizon at y ~400-450 and the orbiting spine passes under
        # / over the train ~6.5 m from the lens instead of filling the frame
        pos = _lerp3((hx + 1.8, 8.6, 13.0), (hx + 0.8, 8.2, 13.3), us)
        tgt = (hx - 1.5, H.ZX, H.ZZ + 0.1)
        CS.set_camera_world(pos, tgt, 24.0, 5.6, focus=hc)
    elif shot == "S2":
        # placeholder aerial hold (the composer lays the blueprint board over it)
        pos = _lerp3((50.0, -20.0, 24.0), (47.0, -20.0, 22.5), us)
        tgt = (21.0, 0.4, 10.4)
        CS.set_camera_world(pos, tgt, 26.0, 8.0, focus=tgt)
    elif shot == "S3":
        # side-on, tracking locked to the heartline: the corkscrew turns around the gold line
        pos = (hx + 1.2, H.ZX - 10.8, H.ZZ + 0.85)
        tgt = (hx + 0.4, H.ZX, H.ZZ - 0.05)
        CS.set_camera_world(pos, tgt, 35.0, 5.6, focus=hc)
    elif shot == "S4":
        # GHOST for the whole shot: the camera sits on the roll axis ahead of the ghost, so
        # the head orbit projects as a true circle about image centre (540, 960):
        # head ring radius = 1866.67 * R_GHOST_HEAD / 10 = ~295 px, chest ~239 px
        # (the composer draws those rings + the growing red head trail on top)
        D = 10.0
        ax_x = s + H.HEAD[1]
        pos = (ax_x + D, 0.0, H.RAIL_Z)
        tgt = (ax_x, 0.0, H.RAIL_Z)
        CS.set_camera_world(pos, tgt, 35.0, 8.0, focus=tgt)
    elif shot == "S5":
        # slow-motion rider close-up, side-on locked to the heart; the hero car fills the frame
        pos = (hx, H.ZX - 6.6, H.ZZ + 0.6)
        tgt = (hx, H.ZX, H.ZZ + 0.25)
        CS.set_camera_world(pos, tgt, 34.0, 4.5, focus=hc)
    elif shot == "S6":
        # high 3/4 from the north-east, wide (lens 21): the whole corkscrew around the gold
        # line, running s0 (809, 905) -> s46 (58, 1074), park skyline behind the far end
        pos = _lerp3((60.0, 22.0, 16.0), (58.6, 21.4, 15.7), us)
        tgt = (27.0, 0.0, 10.2)
        CS.set_camera_world(pos, tgt, 21.0, 8.0, focus=hc)
    else:
        # S7 / S8: 3/4 front tracking from the north-east looking south-west; crane drifts
        # back through S7 and holds in S8
        k = us if shot == "S7" else 1.0
        pos = _lerp3((hx + 7.5, 8.0, 13.2), (hx + 9.5, 11.0, 13.8), k)
        tgt = (hx + 0.2, H.ZX, H.ZZ + 0.1)
        CS.set_camera_world(pos, tgt, 34.0, 5.6, focus=hc)
    return pos, tgt


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    import c_park
    shot, f0, f1 = H.shot_at(frame)
    t = frame / float(H.FPS)
    c_park.animate(frame)
    s, ghost = H.take_at(shot, t)
    ghost_phase = bool(ghost) and shot == "S4"

    _place_train(s)
    _place_ghost(s)
    if ghost_phase:
        _show_list(S["hl_real_objs"], False)
        _show_list(S["hl_track"], False)
        _show(S["hl_heartline"], False)
        _show(S["hl_dot"], False)
    else:
        _show_list(S["hl_real_objs"], True)
        _show_list(S["hl_track"], True)
        _show(S["hl_heartline"], True)
        _show(S["hl_dot"], True)
        S["hl_dot"].location = Vector(H.heart(s))

    g = S["hl_ghost"]
    _show(g["track"], ghost_phase)
    _show(g["train"], ghost_phase)
    _show(g["head"], ghost_phase)
    _show(g["chest"], ghost_phase)

    pulse = 0.86 + 0.14 * math.sin(t * 4.2)
    if ghost_phase:
        gp = 0.82 + 0.18 * math.sin(t * 20.0)
        _set_em_color("hl_red", RED_C)
        _set_em("hl_red", 0.5)                      # ghost track: dim red
        _set_em_color("hl_ghost", GHOST_C)
        _set_em("hl_ghost", 1.1 * gp)               # ghost train body
        _set_em_color("hl_ghost_chest", GHOST_CHEST_C)
        _set_em("hl_ghost_chest", 1.6 * gp)         # ghost chest dot (warm orange)
        _set_em_color("hl_ghost_head", WHEAD_C)
        _set_em("hl_ghost_head", 2.6 * gp)          # ghost head dot (warm white)
    else:
        _set_em_color("hl_gold", GOLD_C)
        _set_em("hl_gold", 0.95 * pulse)            # gold heartline
        _set_em_color("hl_dot", DOT_C)
        _set_em("hl_dot", 2.2 * pulse)              # gold heart dot

    ar, lean, nod = _rider_pose(shot, t, s)
    _pose_remy(ar, lean, nod)
    bpy.context.view_layer.update()

    _shot_camera(shot, frame, f0, f1, t, s, ghost_phase)
    return {"t": t, "shot": shot, "s": s, "ghost": ghost_phase,
            "deg": H.theta_deg(s), "force": H.force_label(s)}
