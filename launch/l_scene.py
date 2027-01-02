"""Scene assembly + the pure apply_frame(frame) choreography for film #3 (launch).

Reuses the brakes/coaster world (materials, cobalt train, Remy + Boss, park skyline,
golden-hour world/lights, camera helpers) read-only and drives the launch sets from
l_track.py.  Shot list (CUTS in l_common.py):

  S1  hook        green-light gantry snaps, train fires past camera (whip-pan)
  S2  reset       paused train on the bare flat launch track, slow push-in
  S3  wave        low 3/4 tracking: stators light in sequence, crest races ahead
  S4  gap         macro hold on the drive air gap, field arcs flicker
  S5  sensors     fast low tracking, sensor pods ping (HUD in composer)
  S6  payoff 1    crane-up / pull-back, stators dim block by block behind the train
  S7  cut         hard cut, power dies: lamps/stators/signal out, exposure drops, panic
  S8  x-ray fin   blue blueprint: copper fin glides between permanent magnet rows
  S9  drag        same set, fin slowing, drag arcs fade (HUD falls in composer)
  S10 split card  left lit stators / right fin between permanent magnets
  S11 loop        match-cut to the opening gantry, re-arms red for the loop seam
"""
import math

import bpy
from mathutils import Matrix, Vector

import l_common as L
from l_common import C, S, clamp, lerp, smoothstep, smootherstep
import l_track as LT

FPS = L.FPS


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

    bpy.ops.wm.read_factory_settings(use_empty=True)
    S.clear()
    S["objs"] = {}
    S["mats"] = {}
    S["groups"] = {}

    c_materials.build_materials()
    c_train.build_train()
    c_riders.build_riders()
    c_track.build_track()
    c_park.build_park()
    LT.build_all_sets()
    c_shots.setup_scene(samples=samples, prefer_gpu=gpu, denoise=denoise)
    c_shots.build_world()
    c_shots.build_lights()
    c_shots.build_camera()

    sc = S["scene"]
    sc.render.resolution_percentage = int(percent)
    S["l_base_exposure"] = float(exposure)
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


def _pt_energy(name, energy):
    d = S.get("l_lights", {}).get(name)
    if d is not None:
        d["ob"].data.energy = float(energy)


def _place_train(s_c):
    E = S["l_E"]
    for car in S["train"]["cars"]:
        car["root"].matrix_world = E @ Matrix.Translation((0.0, s_c + car["off"], 0.0))
        for pv in car["pivots"]:
            pv.rotation_euler = (0.0, 0.0, 0.0)
    for bg in S["train"]["bogies"].values():
        sp = s_c + bg["off"]
        bg["root"].matrix_world = E @ Matrix.Translation((0.0, sp, 0.0))
        for wob, R in bg["wheels"]:
            wob.rotation_euler = (-(sp / R % (2.0 * math.pi)), 0.0, 0.0)


def _pose_riders(frame, pov=False):
    """Rider pose from L.rider_pose (same bone solve as brakes c_riders.apply_riders).
    pov=True (S5 front-seat POV): the camera sits in the Boss's eyes, so his head is kept behind
    the lens and his hands rest on the lap bar at the bottom of frame."""
    import c_riders as CR
    riders = S.get("riders")
    if not riders:
        return
    lean, armraise, nod = L.rider_pose(frame)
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


def _global_state(frame, shot):
    """World strength, sun, exposure, set visibility and the power-dependent emissives."""
    import c_shots as CS
    sc = S["scene"]
    sc.view_settings.exposure = S.get("l_base_exposure", 0.0) + L.exposure_for(frame)

    ws = L.sky_strength_for(frame)
    S["world_bg"].inputs["Strength"].default_value = CS.SKY_STRENGTH * ws
    S["world_env"].inputs["Strength"].default_value = CS.ENV_STRENGTH * ws
    se = L.sun_energy_for(frame)
    S["lights"]["sun"].data.energy = CS.SUN_ENERGY * se
    S["lights"]["fill"].data.energy = CS.FILL_ENERGY * (1.0 if ws > 0.5 else 0.25)
    if S.get("sun_disc") is not None:
        S["sun_disc"].hide_render = not (ws > 0.5)

    tag = "launch"
    if shot in ("S8", "S9"):
        tag = "xray"
    elif shot == "S10":
        tag = "split"
    LT.show_set(tag)
    return tag


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    import c_park
    import c_shots as CS

    shot, f0, f1 = L.shot_at(frame)
    u = (frame - f0) / float(f1 - f0)
    us = smootherstep(0.0, 1.0, u)

    tag = _global_state(frame, shot)
    power = L.power_level(frame)
    E = S["l_E"]
    c_park.animate(frame)

    # ------------------------------------------------------------------ x-ray / split sets
    if tag == "xray":
        Ex = S["l_EX"]
        fx = L.fin_x(frame)
        S["l_xfin"].matrix_world = Ex @ Matrix.Translation((0.0, fx, 0.0))
        # the three practicals ride with the fin so the corridor stays evenly lit
        for nm, off in (("xray_key", (1.15, 1.30, 0.75)), ("xray_rim", (-0.95, -0.90, 0.10)),
                        ("xray_fill", (0.0, 2.60, 0.55))):
            d = S["l_lights"].get(nm)
            if d is not None:
                d["ob"].location = Ex @ Vector((off[0], fx + off[1], off[2]))
        dl = L.drag_level(frame)
        _set_em("x_arc", 20.0 * dl)
        if S.get("l_xarcs") is not None:
            S["l_xarcs"].hide_render = dl < 0.01
        _set_em("x_field", 2.2 * (0.6 + 0.4 * math.sin(frame * 0.5)))
        # emanate no stator glow in this set
        for i in range(L.STATOR_N):
            _set_em("l_stator_%03d" % i, 0.0)
        _set_em("l_sig_red", 0.1)
        _set_em("l_sig_amber", 0.1)
        _set_em("l_sig_green", 0.1)
        _set_em("l_lamp_bulb", 0.0)
        _set_em("l_stator_arc", 0.0)
        _place_train(L.train_s(frame))
        _pose_riders(frame)

        if shot == "S8":
            # down the corridor from above the right-hand row: copper fin between the two magnet rows
            pos_l = (0.46 - 0.08 * us, fx + 2.05 - 0.35 * us, 0.42 - 0.06 * us)
            tgt_l = (-0.02, fx + 0.20, -0.16)
            CS.set_camera_local(Ex, pos_l, tgt_l, lerp(42.0, 46.0, us), 4.0, focus_l=(0.0, fx + 0.30, -0.15))
        else:  # S9
            pos_l = (0.36 - 0.05 * us, fx + 1.72 - 0.26 * us, 0.30 - 0.03 * us)
            tgt_l = (-0.01, fx + 0.15, -0.17)
            CS.set_camera_local(Ex, pos_l, tgt_l, lerp(46.0, 52.0, us), 3.8, focus_l=(0.0, fx + 0.20, -0.16))
        return {"t": frame / FPS, "shot": shot, "s": L.train_s(frame), "x": fx}

    if tag == "split":
        Sx = S["l_ES"]
        el, er = S["l_ESL"], S["l_ESR"]
        fs = L.split_fin_s(frame)
        S["l_sfin"].matrix_world = er @ Matrix.Translation((0.0, fs, 0.0))
        # left panel: stators chase (power on); right panel power is out
        for i in range(5):
            _set_em("l_stator_%03d" % i, 7.5 * L.split_chase(frame, i))
        for i in range(5, L.STATOR_N):
            _set_em("l_stator_%03d" % i, 0.0)
        _set_em("l_sig_green", 14.0)
        _set_em("l_sig_red", 0.1)
        _set_em("l_sig_amber", 0.1)
        _set_em("l_lamp_bulb", 8.0)
        _set_em("l_stator_arc", 0.0)
        _set_em("x_arc", 0.0)
        _set_em("x_field", 0.0)
        if S.get("l_xarcs") is not None:
            S["l_xarcs"].hide_render = True
        for i in range(6):
            _set_em("l_pod_led_%d" % i, 0.0)
        for nm in ("l_lamp_pt_1", "l_lamp_pt_3", "l_lamp_pt_5"):
            _pt_energy(nm, 160.0)
        _place_train(L.TRAIN_START_S)
        _pose_riders(frame)
        # straight-on card framing: both panels recede side by side up the frame
        wob = us - 0.5
        CS.set_camera_world(Sx @ Vector((0.10 * wob, lerp(-1.90, -1.66, us), lerp(1.05, 0.96, us))),
                            Sx @ Vector((0.0, 1.50, 0.02)), 21.0, 5.6,
                            focus=Sx @ Vector((0.0, 0.8, -0.10)))
        return {"t": frame / FPS, "shot": shot, "split": us}

    # ------------------------------------------------------------------ launch set
    s_c = L.train_s(frame)
    _place_train(s_c)
    _pose_riders(frame, pov=(shot == "S5"))

    # power-dependent practicals
    for nm, e in (("l_lamp_pt_1", 160.0), ("l_lamp_pt_3", 160.0), ("l_lamp_pt_5", 160.0)):
        _pt_energy(nm, e * power)

    # stators: wave envelope per block (group of 1 block each)
    pitch = (L.STATOR_S1 - L.STATOR_S0) / L.STATOR_N
    s4_dim = 0.28 if shot == "S4" else 1.0          # macro range: keep the caps cyan, not blown
    for i in range(L.STATOR_N):
        s_i = L.STATOR_S0 + (i + 0.5) * pitch
        _set_em("l_stator_%03d" % i, 5.0 * L.stator_level(frame, s_i) * power * s4_dim)

    # signal gantry
    st = L.signal_state(frame)
    _set_em("l_sig_red", 15.0 if st == "red" else 0.10)
    _set_em("l_sig_amber", 15.0 if st == "amber" else 0.10)
    _set_em("l_sig_green", 17.0 if st == "green" else 0.10)

    # track lamps
    _set_em("l_lamp_bulb", 10.0 * power + 0.05)

    # sensor pods (S5 only): LED pings as the magnet bar passes
    for i, sp in enumerate(S.get("l_pod_s", [])):
        if shot == "S5" and power > 0.5:
            d = (s_c + 1.0) - (sp - 0.55)
            g = math.exp(-(d / 0.42) ** 2)
            _set_em("l_pod_led_%d" % i, 18.0 * g + 0.25)
        else:
            _set_em("l_pod_led_%d" % i, 0.0)

    # S4 field arcs across the drive air gap
    arc_lvl = 0.0
    if shot == "S4":
        arc_lvl = smoothstep(0.08, 0.26, u) * (1.0 - smoothstep(0.84, 0.98, u))
        arc_lvl *= 0.72 + 0.28 * math.sin(frame * 1.15)
        arc_lvl *= power
    S["l_arcs_on"] = arc_lvl
    _set_em("l_stator_arc", 21.0 * arc_lvl)
    if S.get("l_arcs") is not None:
        S["l_arcs"].hide_render = arc_lvl < 0.01

    base = E @ Matrix.Translation((0.0, s_c, 0.0))
    cam = S["camera"]

    # ------------------------------------------------------------------ S1 hook
    if shot == "S1":
        cam_s = 13.8
        whip = smoothstep(17.0, 21.0, frame) * (1.0 - smoothstep(22.0, 27.5, frame))
        pos_w = E @ Vector((2.35 - 0.12 * whip, cam_s, 0.72 - 0.06 * whip))
        tgt_w = E @ Vector((0.0, s_c + 2.05, 0.55))
        roll = -13.0 * whip
        C_shots_set_world(pos_w, tgt_w, 24.0, 5.6, focus=E @ Vector((0.0, s_c + 1.6, 0.55)), roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "v": L.train_speed(frame)}

    # ------------------------------------------------------------------ S2 reset (paused train)
    if shot == "S2":
        pos = (lerp(-3.85, -3.25, us), lerp(4.15, 3.35, us), lerp(2.25, 1.78, us))
        tgt = (lerp(0.0, 0.0, us), lerp(0.55, 0.40, us), 0.62)
        CS.set_camera_local(base, pos, tgt, lerp(28.0, 32.0, us), 4.0, focus_l=(0.0, 0.45, 0.72))
        return {"t": frame / FPS, "shot": shot, "s": s_c}

    # ------------------------------------------------------------------ S3 wave
    if shot == "S3":
        # elevated 3/4 from behind-left: the trough ahead of the nose lights up in a wave
        ty = lerp(4.2, 9.5, us)
        pos = (-2.35, lerp(-3.60, -0.70, us), lerp(3.10, 2.70, us))
        tgt = (0.03, ty, -0.20)
        CS.set_camera_local(base, pos, tgt, 26.0, 5.6, focus_l=(0.0, ty, -0.20))
        return {"t": frame / FPS, "shot": shot, "s": s_c}

    # ------------------------------------------------------------------ S4 air-gap macro
    if shot == "S4":
        # down the 4 cm slit: camera hangs in the channel between rail and stator, under the bar
        # the mid field arc (car-local y = -0.06 .. -0.16) sits in the middle of the slot
        pos = (lerp(0.42, 0.40, us), lerp(-0.64, -0.54, us), -0.172)
        tgt = (0.04, lerp(-0.22, -0.06, us), -0.196)
        CS.set_camera_local(base, pos, tgt, lerp(46.0, 52.0, us), 5.6, focus_l=(0.045, -0.16, -0.1975))
        return {"t": frame / FPS, "shot": shot, "s": s_c}

    # ------------------------------------------------------------------ S5 sensors (rider POV, right front seat)
    if shot == "S5":
        # Front-seat POV (same seating convention as the brakes film): lap bar / nose at the bottom,
        # the lit stator wave running under the nose toward the camera.  Calm push as speed builds,
        # rail chatter grows with speed but stays small.
        push = smootherstep(0.0, 1.0, u)
        w = 0.25 + 0.75 * push
        p0, p1 = (0.37, 0.46, 1.71), (0.36, 0.51, 1.70)
        t0, t1 = (0.22, 2.70, 0.58), (0.16, 2.30, 0.44)
        pos = (lerp(p0[0], p1[0], push) + 0.0040 * w * math.sin(frame * 1.90 + 0.4),
               lerp(p0[1], p1[1], push) + 0.0015 * w * math.sin(frame * 1.30 + 1.1),
               lerp(p0[2], p1[2], push) + 0.0075 * w * math.sin(frame * 2.20)
               + 0.0050 * w * math.sin(frame * 3.40 + 0.3))
        tgt = (lerp(t0[0], t1[0], push), lerp(t0[1], t1[1], push), lerp(t0[2], t1[2], push))
        roll = lerp(0.0, -1.6, push) + 0.28 * w * math.sin(frame * 1.55 + 0.8)
        CS.set_camera_local(base, pos, tgt, lerp(18.6, 17.0, push), 6.3, focus_l=(0.30, 0.62, 1.02),
                            roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c}

    # ------------------------------------------------------------------ S6 payoff 1 (crane up / pull back)
    if shot == "S6":
        pos = (lerp(1.85, 5.20, us), lerp(2.60, -9.00, us), lerp(0.25, 5.40, smootherstep(0.0, 0.90, u)))
        tgt = (0.0, lerp(0.25, 2.20, us), lerp(0.35, 0.05, us))
        CS.set_camera_local(base, pos, tgt, lerp(30.0, 22.0, us), 4.5, focus_l=(0.0, lerp(0.3, -2.5, us), 0.30))
        return {"t": frame / FPS, "shot": shot, "s": s_c}

    # ------------------------------------------------------------------ S7 power cut
    if shot == "S7":
        # rear-left elevated 3/4: the train + riders with the glowing wake behind it (dies at the cut)
        pos = (lerp(-2.00, -1.70, us), lerp(-9.80, -9.10, us), lerp(3.50, 3.25, us))
        tgt = (0.05, lerp(-2.30, -2.00, us), 0.30)
        CS.set_camera_local(base, pos, tgt, 25.0, 4.5, focus_l=(0.0, -2.6, 0.25))
        return {"t": frame / FPS, "shot": shot, "s": s_c, "power": power}

    # ------------------------------------------------------------------ S11 loop (opening gantry frame)
    if shot == "S11":
        # eases onto the exact S1 frame-0 camera so the last frame cuts into frame 0
        w = smootherstep(0.0, 1.0, u)
        pos_w = E @ Vector((lerp(2.75, 2.35, w), lerp(14.55, 13.80, w), lerp(0.95, 0.72, w)))
        tgt_w = E @ Vector((0.0, L.TRAIN_START_S + 2.05, 0.55))
        C_shots_set_world(pos_w, tgt_w, lerp(23.0, 24.0, w), 5.6,
                          focus=E @ Vector((0.0, L.TRAIN_START_S + 1.6, 0.55)))
        return {"t": frame / FPS, "shot": shot, "s": s_c}

    return {"t": frame / FPS, "shot": shot, "s": s_c}


def C_shots_set_world(pos, target, lens, fstop=4.0, focus=None, roll=0.0):
    import c_shots as CS
    CS.set_camera_world(pos, target, lens, fstop=fstop, focus=focus, roll=roll)
