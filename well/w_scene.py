"""Film #8 scene assembly + the pure apply_frame(frame) choreography for
"How Indians Ride a Bike on Walls" (the well of death / maut ka kuan).

Reuses the brakes/ kit read-only for CyClES setup / camera helpers (c_shots.setup_scene,
build_camera, set_camera_world).  Own daylight world + lights (bright azure sky with
procedural cumulus, warm sun, cool sky fill).  Sets + bike are built in w_track.py, the
model lives in w_model.py.

Shot list (CUTS in w_model.py):
  S1  hook       0-59 are the real Kalyani photo (composer), 60-119 = 3D reveal: elevated
                 3/4 push-in on the sunlit well, bike riding the far wall
  S2  cut        placeholder wide (the composer lays the real-vs-3D split board over it)
  S3  rule       elevated camera over the near rim: the bike slows (5.2 m/s) and slides
                 down the planks to the floor
  S4  turn       in-well tracking camera on the bike at 9.6 m/s: N = m v^2 / R
  S5  squeeze    tracking camera, the bike ramps 9.6 -> 13.8 m/s while the lean deepens
  S6  payoff     low hero camera inside the well looking up: no hands, 75 deg lean
  S7  reframe    crane from inside the well up and out over the rim and the fairground
  S8  end card   same external view, holds (composer dims it + draws the end card)
"""
import math
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector

import w_model as L
from w_model import clamp, lerp, seg, smoother
import w_track as WT

import c_common as C

S = C.S
TAU = 2.0 * math.pi

# sun: elevation ~47 deg, from the -Y/-X side so it lights the far (camera-facing) wall
SUN_DIR = Vector((-0.40, -0.55, 0.73)).normalized()
SKY_STRENGTH = 1.0
ENV_STRENGTH = 0.85
SUN_ENERGY = 4.4
FILL_ENERGY = 0.55
DEFAULT_EXPOSURE = 0.30

# which way the bike travels round the wall in each shot (+1 = increasing theta, CCW from above)
TRAVEL_SIGN = {"S1": -1.0, "S2": -1.0, "S3": -1.0, "S4": 1.0, "S5": 1.0, "S6": 1.0, "S7": 1.0, "S8": 1.0}

# in-well tracking cameras for S4/S5/S6: (radius from axis, height z, lead angle rad, lens, fstop)
TRACK_CAM = {
    "S4": (1.00, 2.60, 0.50, 20.0, 4.0),
    "S5": (1.60, 2.00, 0.38, 22.0, 4.0),
    "S6": (3.00, 0.60, 0.42, 19.0, 4.0),
}


def _lerp3(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)


def _ramp(nt, stops, interp="LINEAR"):
    n = nt.nodes.new("ShaderNodeValToRGB")
    cr = n.color_ramp
    cr.interpolation = interp
    while len(cr.elements) > 1:
        cr.elements.remove(cr.elements[-1])
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = (*stops[0][1], 1.0)
    for pos, col in stops[1:]:
        e = cr.elements.new(pos)
        e.color = (*col, 1.0)
    return n


# ---------------------------------------------------------------------------
# daylight world: azure gradient + procedural cumulus + sun glow; soft blue ambient dome
# ---------------------------------------------------------------------------
def build_day_world():
    sc = S["scene"]
    w = bpy.data.worlds.new("WellWorld")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new("ShaderNodeOutputWorld")
    tc = nodes.new("ShaderNodeTexCoord")
    dirv = tc.outputs["Generated"]
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(dirv, sep.inputs["Vector"])
    mr = nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -1.0
    mr.inputs["From Max"].default_value = 1.0
    links.new(sep.outputs["Z"], mr.inputs["Value"])

    # visible sky: pale warm haze at horizon -> bright azure -> deep blue zenith
    sky_ramp = _ramp(nt, [
        (0.000, (0.10, 0.16, 0.22)),
        (0.470, (0.30, 0.44, 0.56)),
        (0.498, (0.74, 0.86, 0.95)),
        (0.503, (0.78, 0.90, 0.98)),
        (0.520, (0.48, 0.72, 0.98)),
        (0.570, (0.20, 0.50, 0.95)),
        (0.680, (0.07, 0.30, 0.84)),
        (0.820, (0.035, 0.17, 0.62)),
        (1.000, (0.015, 0.07, 0.34)),
    ])
    links.new(mr.outputs["Result"], sky_ramp.inputs["Fac"])

    # cumulus clouds: project the view direction onto a flat cloud deck (x/(z+e), y/(z+e))
    zc = nodes.new("ShaderNodeMath")
    zc.operation = "MAXIMUM"
    links.new(sep.outputs["Z"], zc.inputs[0])
    zc.inputs[1].default_value = 0.06
    px = nodes.new("ShaderNodeMath")
    px.operation = "DIVIDE"
    links.new(sep.outputs["X"], px.inputs[0])
    links.new(zc.outputs[0], px.inputs[1])
    py = nodes.new("ShaderNodeMath")
    py.operation = "DIVIDE"
    links.new(sep.outputs["Y"], py.inputs[0])
    links.new(zc.outputs[0], py.inputs[1])
    comb = nodes.new("ShaderNodeCombineXYZ")
    links.new(px.outputs[0], comb.inputs["X"])
    links.new(py.outputs[0], comb.inputs["Y"])
    comb.inputs["Z"].default_value = 0.0
    cn = nodes.new("ShaderNodeTexNoise")
    cn.inputs["Scale"].default_value = 0.62
    cn.inputs["Detail"].default_value = 7.0
    cn.inputs["Roughness"].default_value = 0.58
    cn.inputs["Distortion"].default_value = 0.45
    links.new(comb.outputs[0], cn.inputs["Vector"])
    cloud_ramp = _ramp(nt, [(0.50, (0, 0, 0)), (0.60, (0.55, 0.55, 0.55)), (0.70, (1, 1, 1))], interp="EASE")
    links.new(cn.outputs["Fac"], cloud_ramp.inputs["Fac"])
    # clouds only above the horizon, fading out at the zenith and in the lowest few degrees
    elev_mask = _ramp(nt, [(0.497, (0, 0, 0)), (0.512, (1, 1, 1)), (0.80, (1, 1, 1)), (0.93, (0.35, 0.35, 0.35))])
    links.new(mr.outputs["Result"], elev_mask.inputs["Fac"])
    cmask = nodes.new("ShaderNodeMath")
    cmask.operation = "MULTIPLY"
    links.new(cloud_ramp.outputs["Color"], cmask.inputs[0])
    links.new(elev_mask.outputs["Color"], cmask.inputs[1])
    # shade the cloud undersides with the noise's own lower band
    cshade = nodes.new("ShaderNodeValToRGB")
    cshade.color_ramp.elements[0].position = 0.50
    cshade.color_ramp.elements[0].color = (0.70, 0.77, 0.86, 1.0)
    cshade.color_ramp.elements[1].position = 0.78
    cshade.color_ramp.elements[1].color = (1.0, 0.99, 0.96, 1.0)
    links.new(cn.outputs["Fac"], cshade.inputs["Fac"])
    sky_mix = nodes.new("ShaderNodeMixRGB")
    sky_mix.blend_type = "MIX"
    links.new(cmask.outputs[0], sky_mix.inputs["Fac"])
    links.new(sky_ramp.outputs["Color"], sky_mix.inputs["Color1"])
    links.new(cshade.outputs["Color"], sky_mix.inputs["Color2"])

    # sun glow around SUN_DIR
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    links.new(dirv, dot.inputs[0])
    dot.inputs[1].default_value = (SUN_DIR.x, SUN_DIR.y, SUN_DIR.z)

    def _scaled(col, power, scale):
        pw = nodes.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = power
        links.new(dot.outputs["Value"], pw.inputs[0])
        ml = nodes.new("ShaderNodeMath")
        ml.operation = "MULTIPLY"
        ml.inputs[1].default_value = scale
        links.new(pw.outputs[0], ml.inputs[0])
        rgb = nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (*col, 1.0)
        scl = nodes.new("ShaderNodeVectorMath")
        scl.operation = "SCALE"
        links.new(rgb.outputs[0], scl.inputs[0])
        links.new(ml.outputs[0], scl.inputs["Scale"])
        return scl

    glow1 = _scaled((1.00, 0.86, 0.62), 6.0, 0.35)
    glow2 = _scaled((1.00, 0.94, 0.80), 160.0, 1.8)
    glow3 = _scaled((1.00, 0.98, 0.92), 1500.0, 12.0)
    acc = nodes.new("ShaderNodeVectorMath")
    acc.operation = "ADD"
    links.new(sky_mix.outputs["Color"], acc.inputs[0])
    links.new(glow1.outputs[0], acc.inputs[1])
    acc2 = nodes.new("ShaderNodeVectorMath")
    acc2.operation = "ADD"
    links.new(acc.outputs[0], acc2.inputs[0])
    links.new(glow2.outputs[0], acc2.inputs[1])
    acc3 = nodes.new("ShaderNodeVectorMath")
    acc3.operation = "ADD"
    links.new(acc2.outputs[0], acc3.inputs[0])
    links.new(glow3.outputs[0], acc3.inputs[1])

    bg_vis = nodes.new("ShaderNodeBackground")
    bg_vis.inputs["Strength"].default_value = SKY_STRENGTH
    links.new(acc3.outputs[0], bg_vis.inputs["Color"])

    # ambient dome for diffuse bounces: bright blue sky + warm ground bounce
    env_ramp = _ramp(nt, [
        (0.000, (0.30, 0.22, 0.14)),
        (0.470, (0.42, 0.34, 0.24)),
        (0.505, (0.86, 0.84, 0.76)),
        (0.560, (0.56, 0.72, 0.92)),
        (0.750, (0.36, 0.56, 0.90)),
        (1.000, (0.24, 0.42, 0.82)),
    ])
    links.new(mr.outputs["Result"], env_ramp.inputs["Fac"])
    bg_env = nodes.new("ShaderNodeBackground")
    bg_env.inputs["Strength"].default_value = ENV_STRENGTH
    links.new(env_ramp.outputs["Color"], bg_env.inputs["Color"])

    lp = nodes.new("ShaderNodeLightPath")
    mx = nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
    links.new(lp.outputs["Is Glossy Ray"], mx.inputs[1])
    mix = nodes.new("ShaderNodeMixShader")
    links.new(mx.outputs[0], mix.inputs["Fac"])
    links.new(bg_env.outputs["Background"], mix.inputs[1])
    links.new(bg_vis.outputs["Background"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    S["world_bg"] = bg_vis
    S["world_env"] = bg_env
    return w


def _sun_lamp(name, direction_to_sun, energy, color, angle_deg, cast_shadow=True):
    li = bpy.data.lights.new(name, "SUN")
    li.energy = energy
    li.color = color
    li.angle = math.radians(angle_deg)
    try:
        li.cycles.cast_shadow = bool(cast_shadow)
    except Exception:  # noqa: BLE001
        pass
    ob = bpy.data.objects.new(name, li)
    bpy.context.scene.collection.objects.link(ob)
    d = Vector(direction_to_sun).normalized()
    ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    S["objs"][name] = ob
    return ob


def build_day_lights():
    Lg = {}
    Lg["sun"] = _sun_lamp("sun_key", SUN_DIR, SUN_ENERGY, (1.0, 0.96, 0.88), 1.4, True)
    fill_dir = Vector((0.42, 0.50, 0.76)).normalized()
    Lg["fill"] = _sun_lamp("sky_fill", fill_dir, FILL_ENERGY, (0.72, 0.84, 1.0), 40.0, False)
    S["lights"] = Lg
    return Lg


# ---------------------------------------------------------------------------
# scene build
# ---------------------------------------------------------------------------
def build_all(samples=16, percent=100, gpu=False, denoise=True, exposure=None, threads=0):
    import resource
    import c_shots

    t0 = time.perf_counter()

    def _step(label):
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        print("[well build] %-20s t=%6.1fs maxrss=%.0fMB objects=%d" % (
            label, time.perf_counter() - t0, rss, len(bpy.data.objects)), flush=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    S.clear()
    S["objs"] = {}
    S["mats"] = {}
    S["groups"] = {}

    WT.build_well()
    _step("well + bike")

    c_shots.setup_scene(samples=samples, prefer_gpu=gpu, denoise=denoise)
    _step("setup_scene")
    build_day_world()
    _step("world")
    build_day_lights()
    _step("lights")
    c_shots.build_camera()
    _step("camera")

    sc = S["scene"]
    sc.render.resolution_percentage = int(percent)
    sc.view_settings.exposure = float(DEFAULT_EXPOSURE if exposure is None else exposure)
    if threads and threads > 0:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = int(threads)
    return S


# ---------------------------------------------------------------------------
# bike placement (pure)
# ---------------------------------------------------------------------------
def bike_pose(t):
    """World contact point + orthonormal axes of the bike at time t.

    Returns (C, fwd, left, up, theta, lean_deg, v).
    """
    v = L.speed_at(t)
    a = L.theta(t)
    shot = L.shot_time(t)[0]
    c, _ = L.contact(t)
    n = Vector((-math.cos(a), -math.sin(a), 0.0))            # inward wall normal
    beta = math.radians(L.lean_deg(v))
    up = (math.cos(beta) * Vector((0.0, 0.0, 1.0)) + math.sin(beta) * n).normalized()
    sgn = TRAVEL_SIGN[shot]
    fwd = (sgn * Vector((-math.sin(a), math.cos(a), 0.0))).normalized()
    # keep the frame orthonormal: remove any fwd component along up (should already be 0)
    fwd = (fwd - up * fwd.dot(up)).normalized()
    left = up.cross(fwd).normalized()
    C0 = Vector(c) + n * 0.012
    return C0, fwd, left, up, a, L.lean_deg(v), v


def _distance_travelled(t):
    """Arc length along the wall since the start of the current shot (m), signed."""
    shot, f0, f1, u = L.shot_time(t)
    t0 = f0 / float(L.FPS)
    if t <= t0:
        return 0.0
    n = 10
    h = (t - t0) / n
    acc = 0.0
    for k in range(n):
        tk = t0 + (k + 0.5) * h
        acc += L.speed_at(tk) * h
    return acc * TRAVEL_SIGN[shot]


# exposed for the composer's sanity tests (pure, no bpy needed at import time)
def preview_pose(t):
    """Lighter pure-python copy used by phone-side checks (no mathutils)."""
    v = L.speed_at(t)
    a = L.theta(t)
    beta = math.radians(L.lean_deg(v))
    c, _ = L.contact(t)
    nx, ny = -math.cos(a), -math.sin(a)
    upx, upy, upz = math.sin(beta) * nx, math.sin(beta) * ny, math.cos(beta)
    return c, (upx, upy, upz), a, L.lean_deg(v), v


# ---------------------------------------------------------------------------
# cameras
# ---------------------------------------------------------------------------
def _shot_camera(shot, frame, f0, f1, t, C0, fwd, left, up, a):
    import c_shots as CS
    u = (frame - f0) / float(max(1, f1 - f0 - 1))
    us = smoother(clamp(u))
    uo = 1.0 - (1.0 - clamp(u)) ** 2
    centre = Vector((0.0, 0.0, 0.0))
    mid = C0 + up * 1.0
    if shot == "S1":
        pos = _lerp3((10.8, -15.8, 11.8), (7.4, -12.6, 10.2), uo)
        tgt = (0.0, 0.4, 3.4)
        CS.set_camera_world(pos, tgt, 24.0, 5.6, focus=(0.0, 2.0, 3.6))
    elif shot == "S2":
        pos = (0.0, -16.5, 6.5)
        tgt = (0.0, 0.0, 3.6)
        CS.set_camera_world(pos, tgt, 28.0, 8.0, focus=(0.0, 0.0, 3.6))
    elif shot == "S3":
        pos = _lerp3((1.8, -7.9, 12.4), (1.2, -7.6, 12.0), us)
        tgt = (0.2, 1.8, 2.9)
        CS.set_camera_world(pos, tgt, 26.0, 5.6, focus=C0)
    elif shot in TRACK_CAM:
        rc, zc, lead, lens, fstop = TRACK_CAM[shot]
        ang = a + lead
        pos = (rc * math.cos(ang), rc * math.sin(ang), zc)
        tgt = (mid.x - 0.25 * up.x, mid.y - 0.25 * up.y, mid.z - 0.25 * up.z)
        CS.set_camera_world(pos, tgt, lens, fstop, focus=mid)
    elif shot == "S7":
        k = us
        # start inside the well near the bike, crane up and out over the rim to the fairground
        ang0 = 150.0 + 25.0 * u
        pin = Vector((1.5 * math.cos(math.radians(ang0)), 1.5 * math.sin(math.radians(ang0)),
                      3.4 + 1.6 * clamp(u * 2.0)))
        pout = Vector((3.2, -14.5, 14.2))
        P = pin.lerp(pout, k)
        tg0 = Vector((0.0, 0.0, 4.2))
        tg1 = Vector((0.0, 0.6, 3.4))
        tgt = tg0.lerp(tg1, k)
        pos = (P.x, P.y, P.z)
        tgt = (tgt.x, tgt.y, tgt.z)
        CS.set_camera_world(pos, tgt, 24.0, 6.4, focus=(0.0, 1.5, 3.6))
    else:
        # S8: hold the S7 end with a tiny drift
        pos = _lerp3((3.2, -14.5, 14.2), (3.3, -14.8, 14.4), us)
        tgt = (0.0, 0.6, 3.4)
        CS.set_camera_world(pos, tgt, 24.0, 6.4, focus=(0.0, 1.5, 3.6))
    return pos, tgt


# ---------------------------------------------------------------------------
# apply_frame
# ---------------------------------------------------------------------------
def apply_frame(frame):
    shot, f0, f1 = L.shot_at(frame)
    t = frame / float(L.FPS)

    C0, fwd, left, up, a, lean, v = bike_pose(t)
    R = Matrix(((fwd.x, left.x, up.x, 0.0),
                (fwd.y, left.y, up.y, 0.0),
                (fwd.z, left.z, up.z, 0.0),
                (0.0, 0.0, 0.0, 1.0)))
    R.translation = C0
    root = S["objs"]["well_bike_root"]
    root.matrix_world = R

    # wheels: spin by distance / radius about local Y
    spin = _distance_travelled(t) / WT.WHEEL_R
    S["objs"]["well_wheel_f"].rotation_euler = (0.0, spin, 0.0)
    S["objs"]["well_wheel_r"].rotation_euler = (0.0, spin, 0.0)

    # no-hands beat (S6): hide the gripping arms, show the waving arm
    no_hands = (shot == "S6")
    for name in ("well_arm_l", "well_arm_r"):
        ob = S["objs"][name]
        ob.hide_render = no_hands
        ob.hide_viewport = no_hands
    aw = S["objs"]["well_arm_wave"]
    aw.hide_render = not no_hands
    aw.hide_viewport = not no_hands
    if no_hands:
        wave = 0.35 * math.sin(t * 9.0)
        aw.rotation_euler = (0.0, 0.0, 0.0)
        # gentle wave of the raised forearm about the shoulder line
        aw.rotation_euler = (wave, 0.0, 0.0)

    bpy.context.view_layer.update()
    _shot_camera(shot, frame, f0, f1, t, C0, fwd, left, up, a)
    return {"t": t, "shot": shot, "theta": math.degrees(a) % 360.0, "z": C0.z, "v": v,
            "lean": lean, "no_hands": no_hands}
