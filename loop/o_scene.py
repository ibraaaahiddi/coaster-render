"""Scene assembly + the pure apply_frame(frame) choreography for film #4
("A Roller Coaster Loop Is Never a Circle" - why-coaster-loops-arent-circles).

Reuses the brakes/coaster world read-only (materials, cobalt train, Remy + Boss, park
skyline, golden-hour world/lights, camera helpers) and adds the loop set from o_track.py.
Shot list (CUTS in o_common.py):

  S1  hook      3/4 establishing view from the sunlit approach side: the cobalt train
                races toward the teardrop loop, which fills the frame against the sky
  S2  shape     2D blueprint board (composer) - raw is a placeholder POV hold
  S3  speed     POV: straight -> loop entry -> climb to 156 deg, slowing
  S4  circle    side view from the sunlit +x side: train enters, ghost circle snaps in,
                red bottom glow; composer HUD slams to 6 G
  S5  fix       POV: wide bottom (blue glow) up to the widest point, ~4 G
  S6  top       POV: far shoulder over the tight top, inverted, gold glow
  S7  reframe   crane pull-back: dashed circle draws in/out, gold teardrop traces out
  S8  end card  same crane shot, slowed; composer dims it for the end card
"""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

import o_common as O
from o_common import C, S, clamp, lerp, smootherstep
import o_track as OT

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
        print("[loop build] %-22s t=%6.1fs maxrss=%.0fMB objects=%d" % (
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
    OT.build_loop_set()
    _step("loop set")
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


def _place_train(E, s_c):
    for car in S["train"]["cars"]:
        car["root"].matrix_world = E @ OT.car_frame(s_c + car["off"])
        for pv in car["pivots"]:
            pv.rotation_euler = (0.0, 0.0, 0.0)
    for bg in S["train"]["bogies"].values():
        sp = s_c + bg["off"]
        bg["root"].matrix_world = E @ OT.car_frame(sp)
        for wob, R in bg["wheels"]:
            wob.rotation_euler = (-(sp / R % (2.0 * math.pi)), 0.0, 0.0)


def _pose_riders(frame, pov=False):
    """Same bone solve as c_riders.apply_riders with the loop-film pose curve.
    pov=True: the lens sits in the Boss's eyes, so both riders keep their hands on
    the lap bar and their heads back, out of the way of the camera."""
    import c_riders as CR
    riders = S.get("riders")
    if not riders:
        return
    lean, armraise, nod = O.rider_pose(frame)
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


def _pov_camera(frame, base, s_c, u, shot):
    """Front-row POV (lens in the right seat): gentle track chatter, the track ahead.
    The aim stays close to the tangent (about 9-16 deg down in the car frame) so the
    cowl only clips the bottom edge and the loop ahead fills the upper frame."""
    w = 0.35 + 0.65 * u
    px, py, pz = POV_POS
    if shot == "S2":
        _look_rigid(base, POV_POS, (0.22, 3.3, 1.40), 18.4, 6.3, POV_FOCUS)
        return
    if shot == "S3":
        # straight -> loop entry -> climbing the right flank: the track bends up into frame
        pos = (px + 0.004 * w * math.sin(frame * 1.9 + 0.3), py + 0.02 * u,
               pz + 0.006 * w * math.sin(frame * 2.3) + 0.004 * w * math.sin(frame * 3.5 + 0.2))
        tgt = (lerp(0.22, 0.14, u), 3.3, lerp(1.30, 1.14, u))
        _look_rigid(base, pos, tgt, lerp(18.4, 17.0, u), 6.3, POV_FOCUS,
                    roll_deg=0.7 * w * math.sin(frame * 1.55 + 0.8))
        return
    if shot == "S5":
        pos = (px + 0.004 * w * math.sin(frame * 1.85 + 0.4), py + 0.03 * u,
               pz + 0.006 * w * math.sin(frame * 2.2) + 0.004 * w * math.sin(frame * 3.4 + 0.3))
        tgt = (lerp(0.20, 0.14, u), 3.3, lerp(1.16, 1.00, u))
        _look_rigid(base, pos, tgt, lerp(18.2, 17.0, u), 6.3, POV_FOCUS,
                    roll_deg=0.7 * w * math.sin(frame * 1.6 + 0.5))
        return
    # S6: rolling over the tight top, inverted
    pos = (px + 0.003 * w * math.sin(frame * 1.7 + 0.2), py + 0.02 * u,
           pz + 0.005 * w * math.sin(frame * 2.0) + 0.003 * w * math.sin(frame * 3.2 + 0.5))
    tgt = (0.18, 3.3, lerp(0.98, 0.86, u))
    _look_rigid(base, pos, tgt, lerp(17.6, 17.0, u), 6.3, POV_FOCUS,
                roll_deg=0.45 * w * math.sin(frame * 1.4 + 0.9))


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    import c_park
    import c_shots as CS

    shot, f0, f1 = O.shot_at(frame)
    u = (frame - f0) / float(f1 - f0)
    us = smootherstep(0.0, 1.0, u)
    E = S["o_E"]
    c_park.animate(frame)

    s_c = O.train_s(frame)
    _place_train(E, s_c)
    _pose_riders(frame, pov=shot in ("S2", "S3", "S5", "S6"))

    # ---- emissive FX ------------------------------------------------
    vis, em, red, scale = O.ghost_state(frame)
    ghost = S.get("o_ghost")
    if ghost is not None:
        _show(ghost, vis > 0.5 and em > 0.01)
        ghost.scale = (scale, scale, scale)
        _set_em("o_ghost", 26.0 * em / 9.0 if em > 0 else 0.0)
        _set_em_color("o_ghost", _mix3((0.86, 0.93, 1.0), (1.0, 0.13, 0.10), red))

    p, fade = O.trace_progress(frame)
    segs = S.get("o_trace", [])
    nseg = len(segs)
    drawn = int(round(p * nseg))
    if p > 0.001 and p < 0.999:
        drawn = max(1, drawn)
    for i, ob in enumerate(segs):
        _show(ob, i < drawn and fade > 0.01)
    _set_em("o_trace", 1.7 * fade)           # AgX clips anything brighter to white; keep it gold

    gr, gb, gg = O.glow_state(frame)
    _show(S.get("o_glow_red"), gr > 0.012)
    _set_em("o_glow_red", 30.0 * gr)
    _show(S.get("o_glow_blue"), gb > 0.012)
    _set_em("o_glow_blue", 26.0 * gb)
    _show(S.get("o_glow_gold"), gg > 0.012)
    _set_em("o_glow_gold", 2.4 * gg)       # POV rides 1.5 m from the arc: keep it gold, not white

    # ---- cameras ----------------------------------------------------
    base = E @ OT.car_frame(s_c)
    if shot == "S1":
        # 3/4 establishing view from the sunlit approach side: the train slides in
        # from the lower left along the straight while the loop fills the right
        pos = (lerp(29.5, 26.0, us), lerp(-58.0, -53.0, us), lerp(11.8, 10.5, us))
        tgt = (lerp(-5.2, -4.4, us), lerp(-2.4, -1.4, us), lerp(10.8, 11.6, us))
        CS.set_camera_local(E, pos, tgt, lerp(36.0, 38.0, us), 6.3, focus_l=(0.0, 0.4, 13.0))
    elif shot in ("S2", "S3", "S5", "S6"):
        _pov_camera(frame, base, s_c, u, shot)
    elif shot == "S4":
        # side view from the sunlit +x side, slow push: the whole teardrop + its islet
        pos = (lerp(73.5, 71.8, us), lerp(3.6, 2.6, us), lerp(13.6, 13.3, us))
        tgt = (0.0, lerp(1.0, 0.6, us), 13.1)
        CS.set_camera_local(E, pos, tgt, lerp(35.0, 36.4, us), 8.0, focus_l=(0.0, 0.4, 13.0))
    else:
        # S7 / S8: high 3/4 crane pull-back from the sunlit approach side; the loop sits
        # centred at ~0.49 and pulls back to ~0.48 with the lagoon behind it
        pos = (lerp(50.0, 57.0, us), lerp(-30.0, -41.0, us), lerp(19.0, 21.5, us))
        tgt = (0.2, lerp(-1.8, -1.0, us), lerp(12.3, 12.6, us))
        CS.set_camera_local(E, pos, tgt, lerp(35.0, 30.0, us), 5.6, focus_l=(0.0, 0.3, 13.0))

    return {"t": frame / O.FPS, "shot": shot, "s": s_c}
