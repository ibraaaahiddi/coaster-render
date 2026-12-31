"""Scene assembly + the pure apply_frame(frame) choreography for film #6
("How Two Coaster Trains Never Hit Each Other" - how-coaster-trains-never-collide).

Reuses the brakes/coaster world read-only (materials, cobalt hero train, Remy + Boss,
park skyline, golden-hour world/lights, camera helpers) and adds the block sets from
b_track.py: five gold gate portals with red/green signal lamps, five per-block glow
ropes and the red ghost train.  Two more trains (A teal leader, C pearl third) are
recursive clones of the kit train so three trains run the same circuit.

Shot list (CUTS in b_common.py):
  S1  hook      low 3/4 aerial from the sunlit east: three trains, one track; a red ghost
                train appears on crest 2 in the path of the hero train (CRASH? in composer)
  S2  cut       2D blueprint plan view (composer) - raw is a placeholder aerial hold
  S3  rule      low chase on the sunlit east side of the hero train down the crest-2 drop:
                gold portals + signal lamps ahead, glow ropes beside the track, leader ahead
  S4  turn      side 3/4 of gate 134: block ahead still full (red lamp), the hero brakes and
                stops 2.4 m short of the gate; leader A climbs the far leg in the background
  S5  release   wider two-gate view: the tail of A clears crest 1 -> gate 134 flips green and
                the hero is released; then its tail clears gate 134 and gate 100 releases C
  S6  payoff    3/4 aerial: all three trains cascade through their blocks
  S7  reframe   wide crane pull-back: the third train brakes and parks at gate 134, waiting
  S8  end card  same camera, holds; composer dims it for the end card
"""
import math

import bpy
from mathutils import Matrix, Vector

import b_common as B
from b_common import clamp, lerp, seg
import b_track as BT

import c_common as C
S = C.S

FLEET = {}
_POS = {"A": B.pos_A, "B": B.pos_B, "C": B.pos_C}


def smootherstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / float(b - a))
    return t * t * (3.0 - 2.0 * t)


def smooth01(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def _lerp3(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


# ---------------------------------------------------------------------------
# scene build
# ---------------------------------------------------------------------------
def _clone_rec(ob, prefix, mapping):
    new = ob.copy()
    new.name = prefix + "_" + ob.name
    bpy.context.scene.collection.objects.link(new)
    mapping[ob] = new
    for ch in list(ob.children):
        nc = _clone_rec(ch, prefix, mapping)
        nc.parent = new
    return new


def _recolor(new_ob, swaps):
    me = new_ob.data
    if me is None or not hasattr(me, "materials") or len(me.materials) == 0:
        return
    if not any((m is not None and m.name in swaps) for m in me.materials):
        return
    me2 = me.copy()
    for i, m in enumerate(list(me2.materials)):
        if m is not None and m.name in swaps:
            me2.materials[i] = swaps[m.name]
    new_ob.data = me2


def _make_fleet():
    """Clone the kit train (hero B) into train A and train C with their own shells."""
    import c_materials
    m_shell_a = c_materials._make("blk_shell_teal", "#0e9a8b", rough=0.12, coat=1.0, coat_rough=0.02,
                                  bump_scale=30.0, bump_strength=0.015)
    m_shell_c = c_materials._make("blk_shell_pearl", "#e9edf4", rough=0.14, coat=0.95, coat_rough=0.03,
                                  bump_scale=30.0, bump_strength=0.012)
    m_stripe_c = c_materials._make("blk_stripe_navy", "#123a8c", rough=0.16, coat=0.85, coat_rough=0.04)
    cobalt = S["mats"]["cobalt"].name
    cream = S["mats"]["cream"].name
    overrides = {
        "A": {cobalt: m_shell_a},
        "C": {cobalt: m_shell_c, cream: m_stripe_c},
    }
    FLEET["B"] = {"cars": S["train"]["cars"], "bogies": list(S["train"]["bogies"].values()),
                  "riders": dict(S.get("riders") or {})}
    for name in ("A", "C"):
        prefix = "tr" + name
        mapping = {}
        roots = []
        for car in S["train"]["cars"]:
            roots.append(_clone_rec(car["root"], prefix, mapping))
        broots = []
        for bg in S["train"]["bogies"].values():
            broots.append(_clone_rec(bg["root"], prefix, mapping))
        for o, n in mapping.items():
            if n.type == "MESH":
                for md in n.modifiers:
                    if md.type == "ARMATURE" and md.object in mapping:
                        md.object = mapping[md.object]
                _recolor(n, overrides[name])
        cars = []
        for car, nr in zip(S["train"]["cars"], roots):
            pivots = [o for o in nr.children if o.type == "EMPTY" and "_lap_pivot_" in o.name]
            cars.append({"root": nr, "pivots": pivots, "off": car["off"]})
        bogies = []
        for bg, nr in zip(S["train"]["bogies"].values(), broots):
            wheels = [o for o in nr.children if "_wobble" in o.name]
            bogies.append({"root": nr, "wheels": wheels, "off": bg["off"]})
        riders = {}
        for tag, arm in (S.get("riders") or {}).items():
            if arm in mapping:
                riders[tag] = mapping[arm]
        FLEET[name] = {"cars": cars, "bogies": bogies, "riders": riders}
    return FLEET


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
        print("[blocks build] %-22s t=%6.1fs maxrss=%.0fMB objects=%d" % (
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
    BT.build_blocks_set()
    _step("blocks set")
    _make_fleet()
    _step("fleet")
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
        if "_brake_fin" in ob.name:
            ob.hide_render = True
            ob.hide_viewport = True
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


def _show(ob, on):
    if ob is None:
        return
    ob.hide_render = not on
    ob.hide_viewport = not on


# ---------------------------------------------------------------------------
# fleet placement
# ---------------------------------------------------------------------------
def _place_fleet(t):
    tr = C.get_track()
    for name in ("A", "B", "C"):
        fl = FLEET[name]
        h = _POS[name](t)
        for car in fl["cars"]:
            s = h + car["off"]
            M = tr.frame(s)
            mw = M.to_quaternion().to_matrix().to_4x4()
            mw.translation = M.translation
            car["root"].matrix_world = mw
            for pv in car["pivots"]:
                pv.rotation_euler = (0.0, 0.0, 0.0)
        for bg in fl["bogies"]:
            s = h + bg["off"]
            M = tr.frame(s)
            mw = M.to_quaternion().to_matrix().to_4x4()
            mw.translation = M.translation
            bg["root"].matrix_world = mw
            for wob, R in bg["wheels"]:
                wob.rotation_euler = (-(s / R % (2.0 * math.pi)), 0.0, 0.0)


def _pose_one(arm, tag, lean, armraise, nod):
    import c_riders as CR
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


def _pose_riders(t, shot):
    """Arms up while rolling, hands back on the bar when stopped; lean under braking."""
    for name in ("A", "B", "C"):
        fl = FLEET.get(name)
        if not fl or not fl.get("riders"):
            continue
        f = _POS[name]
        v = (f(t + 0.05) - f(t - 0.05)) / 0.10
        a = (f(t + 0.25) - 2.0 * f(t) + f(t - 0.25)) / 0.0625
        armraise = smootherstep(2.4, 5.4, v)
        lean = 0.05 + 0.08 * smooth01((v - 2.0) / 8.0) + 0.26 * clamp(-a / 3.2)
        nod = 0.035 * math.sin(t * 1.7 + (0.0 if name == "B" else 1.3))
        for tag, arm in fl["riders"].items():
            ar = armraise * (0.92 if tag == "boss" else 1.0)
            _pose_one(arm, tag, lean, ar, nod)
    bpy.context.view_layer.update()


# ---------------------------------------------------------------------------
# cameras (locked with the 2D projection previewer, see docs/film6-block-sections.md)
# ---------------------------------------------------------------------------
def _hor_right(s):
    tg = B.tangent(s, 0.4)
    n = math.hypot(tg[0], tg[1]) or 1.0
    tx, ty = tg[0] / n, tg[1] / n
    return (-ty, tx, 0.0)        # horizontal right of travel = T_h x Z


def _shot_camera(shot, frame, f0, f1, t):
    """World-space (pos, tgt) for the current shot; applies the camera via c_shots."""
    import c_shots as CS
    u = (frame - f0) / float(f1 - f0)
    us = smootherstep(0.0, 1.0, u)
    sb = B.pos_B(t) % B.L
    if shot == "S1":
        pos = _lerp3((40.0, 31.0, 14.0), (37.0, 27.5, 11.5), us)
        tgt = _lerp3((23.5, 5.0, 6.9), (23.0, 5.8, 8.2), us)
        CS.set_camera_world(pos, tgt, lerp(19.0, 20.0, us), 8.0, focus=B.at(sb))
    elif shot == "S2":
        pos = _lerp3((56.0, -2.0, 30.0), (52.0, -4.0, 27.0), us)
        tgt = (14.0, -4.0, 6.0)
        CS.set_camera_world(pos, tgt, 24.0, 8.0, focus=(14.0, -4.0, 6.0))
    elif shot == "S3":
        s_cam = sb - 6.0
        p = B.at(s_cam)
        r = _hor_right(s_cam)
        pos = (p[0] + 3.2 * r[0], p[1] + 3.2 * r[1], p[2] + 3.2)
        q = B.at(sb + 8.5)
        tgt = (q[0], q[1], q[2] + 1.6)
        CS.set_camera_world(pos, tgt, 26.0, 5.6, focus=B.at(sb + 2.0))
    elif shot == "S4":
        pos = _lerp3((51.0, -31.0, 11.0), (47.5, -29.0, 9.8), us)
        tgt = _lerp3((26.0, -20.0, 6.6), (27.0, -22.0, 6.2), us)
        CS.set_camera_world(pos, tgt, lerp(28.0, 32.0, us), 8.0, focus=B.at(sb))
    elif shot == "S5":
        # two keys: gate 134 first (B released at 16.2), then gate 100 (C released at 18.27)
        k = smootherstep(16.85, 17.75, t)
        pos = _lerp3((47.5, -31.0, 11.5), (48.0, 7.0, 16.5), k)
        tgt = _lerp3((26.6, -26.0, 6.8), (28.3, 3.5, 14.6), k)
        CS.set_camera_world(pos, tgt, 25.0, 8.0, focus=B.at(sb) if k < 0.5 else B.at(97.6))
    elif shot == "S6":
        # near-vertical blueprint-come-alive look: the loop as an upright oval, all three trains
        pos = _lerp3((24.0, -58.0, 74.0), (20.0, -54.0, 68.0), us)
        tgt = _lerp3((13.0, -4.0, 4.0), (13.0, -5.0, 4.0), us)
        CS.set_camera_world(pos, tgt, 24.0, 11.0, focus=(13.0, -5.0, 5.0))
    else:
        # S7 / S8: closer crane pull-back (0 - 2.8 s of S7), then hold on C at gate 134
        k = smootherstep(0.0, 1.0, (t - 760.0 / 30.0) / 2.8)
        pos = _lerp3((48.0, -32.0, 11.0), (62.0, -37.0, 22.0), k)
        tgt = _lerp3((27.0, -20.0, 7.6), (20.0, -12.0, 6.0), k)
        CS.set_camera_world(pos, tgt, lerp(25.0, 27.0, k), 11.0, focus=(22.0, -14.0, 6.5))
    return pos, tgt


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    import c_park
    shot, f0, f1 = B.shot_at(frame)
    t = frame / float(B.FPS)
    c_park.animate(frame)
    _place_fleet(t)
    _pose_riders(t, shot)

    # ---- signals + block glow ropes --------------------------------------
    sig = B.signals(t)
    for k, gate in enumerate(S.get("b_gates", [])):
        red = sig[k]
        _set_em("blk_s%d_red" % k, 4.5 if red else 0.03)
        _set_em("blk_s%d_green" % k, 0.03 if red else 3.4)
    ropes_on = 223 <= frame < 879
    occ = B.block_holders(t)
    for k, ob in enumerate(S.get("b_glow", [])):
        _show(ob, ropes_on)
        if ropes_on:
            if occ[k]:
                _set_em_color("blk_glow_%d" % k, (1.0, 0.13, 0.06))
                _set_em("blk_glow_%d" % k, 1.1)
            else:
                _set_em_color("blk_glow_%d" % k, (0.10, 1.0, 0.42))
                _set_em("blk_glow_%d" % k, 0.95)
    # ---- red ghost train (S1 hook) ----------------------------------------
    gh = S.get("b_ghost")
    if gh is not None:
        k_in = seg(t, 1.35, 1.62)
        k_out = 1.0 - seg(t, 3.06, 3.34)
        g_on = (shot == "S1") and (k_in * k_out > 0.005)
        _show(gh, g_on)
        if g_on:
            pulse = 0.78 + 0.22 * math.sin(t * 22.0)
            _set_em_color("blk_ghost", (1.0, 0.08, 0.03))
            _set_em("blk_ghost", 1.25 * pulse * k_in * k_out)
    # ---- camera -----------------------------------------------------------
    _shot_camera(shot, frame, f0, f1, t)
    return {"t": t, "shot": shot, "s_A": B.pos_A(t), "s_B": B.pos_B(t), "s_C": B.pos_C(t)}
