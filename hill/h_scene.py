"""Scene assembly + the pure apply_frame(frame) choreography for film #5
("Why a Coaster's First Hill Is Always the Tallest" - why-coasters-first-hill-is-tallest).

Reuses the brakes/coaster world read-only (materials, cobalt train, Remy + Boss, park
skyline, golden-hour world/lights, camera helpers) and adds the hill set from h_track.py.
Shot list (CUTS in h_common.py):

  S1  hook     3/4 establishing from the sunlit +x side: the cobalt train is dragged up the
                chain lift of the 30 m first hill, which fills the frame; push-in
  S2  lift     2D blueprint board (composer) - raw is a placeholder POV hold
  S3  coast    POV at the crest: the chain lets go, the 30 m drop falls away, the track
                climbs the next hill ahead; wind streaks + chatter
  S4  stall    side view from the sunlit +x side: the red ghost raises hill 2 to 30 m, the
                train crawls up, stalls short of the ghost crest and rolls back
  S5  lower    same camera family: the ghost sinks back onto the real 21 m hill 2 and fades;
                the real train drops in and crests hill 2 with speed left
  S6  payoff   3/4 aerial along the layout: gold staircase traces out above the summits
                while the train leaves hill 2, crests hill 3 and enters the brake run
  S7  reframe  wide crane pull-back of the whole layout; the train brakes and stops
  S8  end card same camera, holds; composer dims it for the end card
"""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

import h_common as H
from h_common import clamp, lerp, seg, smootherstep
import h_track as HT

import c_common as C
S = C.S

POV_POS = (0.36, 0.50, 1.76)
POV_FOCUS = (0.30, 0.62, 1.02)


# ---------------------------------------------------------------------------
# scene build
# ---------------------------------------------------------------------------
def build_all(samples=16, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    import c_materials
    import c_park
    import c_riders
    import c_shots
    import c_track
    import c_train

    import resource
    import time
    t0 = time.perf_counter()

    def _step(label):
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        print("[hill build] %-22s t=%6.1fs maxrss=%.0fMB objects=%d" % (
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
    c_track.build_track()
    _step("track")
    c_park.build_park()
    _step("park")
    HT.build_hill_set()
    _step("hill set")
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
    for ob in bpy.data.objects:
        if ob.name.endswith("_brake_fin"):
            ob.hide_render = True
    return S


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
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


def _mix3(a, b, t):
    t = clamp(t)
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _show(ob, on):
    if ob is None:
        return
    ob.hide_render = not on
    ob.hide_viewport = not on


def _lerp3(a, b, k):
    return (lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k))


def _train_frame(kind, sp):
    """Hill-local car frame at arc length sp (hero-car offset already applied)."""
    if kind == "ghost":
        return HT.ghost_frame(sp)
    return HT.car_frame(clamp(sp, 0.0, H.TOT - 1e-3))


def _train_point(kind, sp):
    """(0, y, h) hill-local point of the train frame at sp (for camera focus)."""
    if kind == "ghost" and sp >= 0.0:
        y, h, _ = H.ghost_at(clamp(sp, 0.0, H.GL))
    else:
        s_real = sp if kind == "real" else H.S_P1 + sp
        y, h, _ = H.real_at(clamp(s_real, 0.0, H.TOT - 1e-3))
    return (0.0, y, h)


def _place_train(E, kind, s_c):
    for car in S["train"]["cars"]:
        sp = s_c + car["off"]
        car["root"].matrix_world = E @ _train_frame(kind, sp)
        for pv in car["pivots"]:
            pv.rotation_euler = (0.0, 0.0, 0.0)
    for bg in S["train"]["bogies"].values():
        sp = s_c + bg["off"]
        bg["root"].matrix_world = E @ _train_frame(kind, sp)
        for wob, R in bg["wheels"]:
            wob.rotation_euler = (-(sp / R % (2.0 * math.pi)), 0.0, 0.0)


def _pose_riders(frame, pov=False):
    """Same bone solve as c_riders.apply_riders with the hill-film pose curve (H.rider_pose).
    pov=True: the lens sits in the Boss's eyes, so both riders keep their hands on the
    lap bar and their heads back, out of the way of the camera."""
    import c_riders as CR
    riders = S.get("riders")
    if not riders:
        return
    lean, armraise, nod = H.rider_pose(frame)
    if pov:
        lean, armraise, nod = -0.04, 0.10, -0.02
    for tag in ("remy", "boss"):
        arm = riders[tag]
        spec = CR.RIDER_SPECS[tag]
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
    bpy.context.view_layer.update()


def _look_rigid(base, pos_l, tgt_l, lens, fstop=6.3, focus_l=None, roll_deg=0.0):
    """Camera bolted to the car frame: the image rolls with the car (true front-row POV)."""
    cam = S["camera"]
    P = base @ Vector(pos_l)
    T = base @ Vector(tgt_l)
    fwd = (T - P).normalized()
    R3 = base.to_3x3()
    upv = (R3 @ Vector((0.0, 0.0, 1.0))).normalized()
    right = fwd.cross(upv)
    if right.length < 1e-4:
        right = R3 @ Vector((1.0, 0.0, 0.0))
    right.normalize()
    up = right.cross(fwd).normalized()
    if roll_deg:
        q = Quaternion(fwd, math.radians(roll_deg))
        right = q @ right
        up = q @ up
    cam.matrix_world = Matrix(((right.x, up.x, -fwd.x, P.x),
                               (right.y, up.y, -fwd.y, P.y),
                               (right.z, up.z, -fwd.z, P.z),
                               (0.0, 0.0, 0.0, 1.0)))
    cam.data.lens = lens
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = fstop
    F = base @ Vector(focus_l) if focus_l is not None else T
    cam.data.dof.focus_distance = max(0.02, (F - P).length)
    cam.data.shift_x = 0.0
    cam.data.shift_y = 0.0


def _pov_camera(frame, E, base, s_c, u, shot):
    """S2: placeholder POV hold (the composer's blueprint board covers the frame).
    S3: crest-and-drop POV - a world-up eye riding the track, aimed along the drop with
    hill 2's crest in the upper frame, so the horizon stays in shot as the car pitches over."""
    if shot == "S2":
        _look_rigid(base, POV_POS, (0.22, 3.3, 1.40), 18.4, 6.3, POV_FOCUS)
        return
    import c_shots as CS
    # eye 2.4 m AHEAD of the train along the track (clear of the car body and the front
    # rider, which otherwise occlude the view once the track pitches over the drop)
    yp, hp, thp = H.real_at(clamp(s_c + 2.4, 0.0, H.TOT - 1e-3))
    ya, ha, _ = H.real_at(clamp(s_c + 10.5, 0.0, H.TOT - 1e-3))
    w = 0.35 + 0.65 * u
    # offset along the track NORMAL (not world up): on the -62 deg drop a vertical
    # offset would shrink to ~0.8 m perpendicular and bury the eye inside the car
    dn = 1.85 + 0.02 * w * math.sin(frame * 2.3)
    pos = (0.30 + 0.03 * w * math.sin(frame * 1.9 + 0.4),
           yp - math.sin(thp) * dn,
           hp + math.cos(thp) * dn)
    tgt = (0.0,
           0.72 * ya + 0.28 * H.Y_C2,
           0.72 * (ha + 1.2) + 0.28 * (H.H_C2 + 2.5))
    CS.set_camera_local(E, pos, tgt, lerp(18.4, 17.2, u), 6.3, focus_l=(0.0, ya, ha))


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    import c_park
    import c_shots as CS

    shot, f0, f1 = H.shot_at(frame)
    tl = (frame - f0) / float(H.FPS)
    u = (frame - f0) / float(f1 - f0)
    us = smootherstep(0.0, 1.0, u)
    E = S["h_E"]
    c_park.animate(frame)

    kind, s_c = H.train_state(frame)
    _place_train(E, kind, s_c)
    _pose_riders(frame, pov=shot in ("S2", "S3"))

    # ---- emissive FX ------------------------------------------------------
    m, em, red = H.ghost_state(frame)
    gh = S.get("h_ghost")
    if gh is not None:
        HT.update_ghost(clamp(m, 0.0, 1.15))
        _show(gh["ob"], em > 0.01)
        _set_em("h_ghost", em if em > 0.0 else 0.0)
        _set_em_color("h_ghost", _mix3((0.86, 0.93, 1.0), (1.0, 0.14, 0.10), red))

    p, fade = H.trace_progress(frame)
    segs = S.get("h_trace", [])
    nseg = len(segs)
    drawn = int(round(p * nseg))
    if 0.001 < p < 0.999:
        drawn = max(1, drawn)
    for i, ob in enumerate(segs):
        _show(ob, i < drawn and fade > 0.01)
    _set_em("h_trace", 0.85 * fade)          # AgX clips anything brighter to cream; keep it gold

    # ---- cameras ----------------------------------------------------------
    base = E @ HT.car_frame(clamp(s_c if kind == "real" else H.S_P1 + min(s_c, 0.0), 0.0, H.TOT - 1e-3))
    fcar = _train_point(kind, s_c)
    if shot == "S1":
        # 3/4 establishing from the sunlit +x side: the lift hill fills the upper frame,
        # slow push-in while the train climbs
        pos = _lerp3((32.0, 27.0, 11.0), (28.0, 24.0, 11.5), us)
        tgt = _lerp3((0.0, -12.0, 15.0), (0.0, -9.0, 17.0), us)
        CS.set_camera_local(E, pos, tgt, lerp(26.0, 27.5, us), 8.0, focus_l=fcar)
    elif shot in ("S2", "S3"):
        _pov_camera(frame, E, base, s_c, u, shot)
    elif shot == "S4":
        # side 3/4 of hills 1 -> 2: the red ghost snaps hill 2 up to 30 m; re-frame toward
        # the ghost peak during the rise, then a slow push-in to the stall
        k = smootherstep(0.0, 1.0, seg(tl, 0.04, 0.62))
        pos = _lerp3((62.0, 2.0, 19.0), (61.2, 3.0, 19.0), k)
        tgt = _lerp3((0.0, 24.0, 16.0), (0.0, 36.5, 18.6), k)
        CS.set_camera_local(E, pos, tgt, lerp(22.5, 24.5, k), 8.0, focus_l=fcar)
    elif shot == "S5":
        # same camera family on the real 21 m hill 2: the ghost sinks back and fades
        pos = _lerp3((60.0, 34.0, 18.0), (58.2, 35.8, 17.6), us)
        tgt = _lerp3((5.0, 40.0, 15.0), (4.2, 42.0, 15.4), us)
        CS.set_camera_local(E, pos, tgt, lerp(24.0, 25.0, us), 8.0, focus_l=fcar)
    elif shot == "S6":
        # 3/4 aerial along the layout: the staircase traces over the summits
        pos = _lerp3((40.0, 0.0, 52.0), (38.0, 2.0, 51.0), us)
        tgt = _lerp3((0.0, 38.0, 13.0), (0.0, 40.0, 13.0), us)
        CS.set_camera_local(E, pos, tgt, lerp(20.5, 21.5, us), 9.0, focus_l=(0.0, 50.0, 10.0))
    else:
        # S7 / S8: wide crane pull-back from the sunlit +x side, then hold
        k = smootherstep(0.0, 1.0, seg((frame - 760) / float(H.FPS), 0.0, 2.85))
        pos = _lerp3((88.0, 14.0, 40.0), (104.0, 16.0, 48.0), k)
        tgt = _lerp3((0.0, 42.0, 4.0), (0.0, 40.0, 5.0), k)
        CS.set_camera_local(E, pos, tgt, lerp(23.0, 24.0, k), 10.0, focus_l=(0.0, 60.0, 10.0))

    return {"t": frame / float(H.FPS), "shot": shot, "s": s_c, "kind": kind}
