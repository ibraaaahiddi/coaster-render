"""Scene assembly + the pure apply_frame(frame) choreography for film #7
("No Engine. Still Spinning." - the human-powered mela Ferris wheel).

Reuses the brakes/ kit read-only: golden-hour world / lights / camera helpers
(c_shots), materials (c_materials) and the kit track only so build_world() has its
sun-disc anchor (the kit circuit + lagoon are hidden; the fairground is s_track.py).

The model lives in s_common.py: wheel angle psi(t) continuous across cuts, operator
radius r(psi), torque, chairs' pendulum sway.

Shot list (CUTS in s_common.py):
  S1  hook       frames 0-59 are the real clip (composer); 60-119 = 3D reveal: wide 3/4
                 push-in on the whole mela wheel (operator starts at 3 o'clock, psi = 0)
  S2  cut        placeholder side elevation (the composer lays the blueprint board over it)
  S3  rule       side-on, whole wheel: his off-centre weight = torque
  S4  turn       closer side-on: pumping in and out along the spoke, like a swing
  S5  release    medium close: he is pressed outward v^2/r while the loaded wheel whirls
  S6  payoff     low 3/4 hero: human torque
  S7  reframe    crane pull-back over the whole fairground
  S8  end card   same camera, holds (composer dims it)
"""
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

import s_common as L
from s_common import clamp, lerp, seg
import s_track as ST

import c_common as C
S = C.S


def _smooth(u):
    u = clamp(u)
    return u * u * (3.0 - 2.0 * u)


def _lerp3(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


def _hide_group(name):
    for ob in S["groups"].get(name, []):
        ob.hide_render = True
        ob.hide_viewport = True


# ---------------------------------------------------------------------------
# scene build
# ---------------------------------------------------------------------------
def build_all(samples=16, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    import resource
    import c_materials
    import c_shots
    import c_track

    t0 = time.perf_counter()

    def _step(label):
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        print("[squeal build] %-20s t=%6.1fs maxrss=%.0fMB objects=%d" % (
            label, time.perf_counter() - t0, rss, len(bpy.data.objects)), flush=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    S.clear()
    S["objs"] = {}
    S["mats"] = {}
    S["groups"] = {}

    c_materials.build_materials()
    _step("materials")
    c_track.build_track()
    _step("kit track")
    # the kit circuit + lagoon are not part of this film (only the sun-disc anchor needs them)
    _hide_group("track")
    _hide_group("env")
    ST.build_fair()
    _step("fairground")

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
# cameras
# ---------------------------------------------------------------------------
HUB = (0.0, 0.0, L.HUB_Z)


def _op_w(psi):
    """Operator position in world coordinates (x, z); y = 0 in the wheel plane."""
    r = L.op_radius(psi)
    return (r * math.cos(psi), L.HUB_Z - r * math.sin(psi))


def _shot_camera(shot, frame, f0, f1, t):
    import c_shots as CS
    u = (frame - f0) / float(f1 - f0)
    us = _smooth(u)
    uo = 1.0 - (1.0 - clamp(u)) ** 2          # brisk ease-out for push-ins / orbits
    if shot == "S1":
        # 3D reveal: low 3/4 from the right, brisk push-in toward the wheel
        pos = _lerp3((8.4, -17.6, 2.5), (5.2, -13.2, 3.1), uo)
        tgt = (0.3, 0.0, 6.35)
        CS.set_camera_world(pos, tgt, 26.0, 6.4, focus=HUB)
    elif shot == "S2":
        pos = (0.0, -16.0, 6.0)
        tgt = (0.0, 0.0, 6.3)
        CS.set_camera_world(pos, tgt, 30.0, 8.0, focus=HUB)
    elif shot == "S3":
        # rule: sweep arc across the front from low left to right, whole wheel in view
        pos = _lerp3((-6.8, -13.2, 3.6), (2.6, -11.6, 3.8), us)
        tgt = (0.0, 0.0, 6.35)
        CS.set_camera_world(pos, tgt, 27.0, 6.4, focus=HUB)
    elif shot == "S4":
        # turn: tighter tracking shot - the camera follows the pumping operator along the spoke
        ox, oz = _op_w(L.phase(t))
        fx = 0.60 * ox
        fz = 0.60 * (oz - L.HUB_Z)
        pos = (fx - 1.5 - 0.5 * us, -7.7 + 0.5 * us, 6.3 + fz + 0.25 * us)
        tgt = (fx, 0.0, 6.35 + fz)
        CS.set_camera_world(pos, tgt, 29.0, 5.6, focus=(fx, 0.0, 6.3 + fz))
    elif shot == "S5":
        # release: wide low shot at rim level - loaded chairs swing past the lens
        pos = _lerp3((-2.9, -7.4, 2.3), (2.7, -7.0, 2.8), us)
        tgt = (0.1, 0.0, 6.55)
        CS.set_camera_world(pos, tgt, 24.0, 4.0, focus=HUB)
    elif shot == "S6":
        # payoff: low hero 3/4 from the right, pushing in under the rim
        pos = _lerp3((7.3, -10.7, 1.9), (5.7, -9.4, 2.2), us)
        tgt = (0.5, 0.0, 6.55)
        CS.set_camera_world(pos, tgt, 24.0, 5.6, focus=HUB)
    elif shot == "S7":
        # reframe: crane boom starting beside the wheel and pulling up and back over the mela
        pos = _lerp3((4.8, -8.2, 2.4), (9.6, -24.5, 7.4), us)
        tgt = _lerp3((0.2, 0.0, 6.35), (0.4, 0.0, 5.3), us)
        CS.set_camera_world(pos, tgt, 26.0, 8.0, focus=HUB)
    else:
        # S8: hold the S7 end with a tiny drift
        pos = _lerp3((9.6, -24.5, 7.4), (9.8, -25.0, 7.5), us)
        tgt = (0.4, 0.0, 5.3)
        CS.set_camera_world(pos, tgt, 26.0, 8.0, focus=HUB)
    return pos, tgt


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    shot, f0, f1 = L.shot_at(frame)
    t = frame / float(L.FPS)
    psi = L.phase(t)
    r = L.op_radius(psi)

    S["fair_wheel_root"].rotation_euler = (0.0, psi, 0.0)
    S["fair_tread"].location = (r, 0.0, 0.0)
    S["fair_op"]["root"].location = (r, 0.0, ST.OP_ROOT_Z)
    for k, ch in enumerate(S["fair_chairs"]):
        ch.rotation_euler = (0.0, L.chair_sway(t, k) - psi, 0.0)

    # gentle bulb pulse on the string lights
    pulse = 0.88 + 0.12 * math.sin(t * 2.6)
    m = S["mats"].get("fair_bulb_fx")
    if m is not None:
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Emission Strength"].default_value = 9.0 * pulse

    bpy.context.view_layer.update()
    _shot_camera(shot, frame, f0, f1, t)
    return {"t": t, "shot": shot, "psi": math.degrees(psi) % 360.0, "omega": L.OMEGA[shot],
            "r": r, "torque": L.torque(psi)}
