"""Cycles setup, golden-hour world/lights, camera and the pure apply_frame(frame) choreography
for all 14 sub-shots of the coaster film."""
import math
import os

import bpy
from mathutils import Quaternion, Vector

import c_common as C
from c_common import FPS, RES_X, RES_Y, S, clamp, lerp, smootherstep, smoothstep, shot_at

# ---------------------------------------------------------------------------
# Sun direction: low golden-hour sun in the east-south-east
# ---------------------------------------------------------------------------
SUN_DIR = Vector((0.84, -0.40, 0.165)).normalized()
SUN_ELEV_DEG = math.degrees(math.asin(SUN_DIR.z))
SUN_AZ_DEG = math.degrees(math.atan2(SUN_DIR.x, SUN_DIR.y))   # clockwise from +Y toward +X
SKY_STRENGTH = 1.0
ENV_STRENGTH = 0.72
SUN_ENERGY = 4.6
FILL_ENERGY = 0.38


# ---------------------------------------------------------------------------
# Cycles + colour management
# ---------------------------------------------------------------------------
def setup_scene(samples=32, prefer_gpu=False, denoise=True):
    sc = bpy.context.scene
    S["scene"] = sc
    sc.render.engine = "CYCLES"
    sc.render.resolution_x = RES_X
    sc.render.resolution_y = RES_Y
    sc.render.resolution_percentage = 100
    sc.render.fps = FPS
    sc.render.fps_base = 1.0
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.image_settings.compression = 20
    sc.render.film_transparent = False
    sc.render.use_file_extension = True
    sc.render.use_motion_blur = False

    cy = sc.cycles
    cy.device = "CPU"
    if prefer_gpu:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for dt in ("OPTIX", "CUDA"):
                try:
                    prefs.compute_device_type = dt
                    prefs.get_devices()
                    devs = [(d.name, d.type, d.use) for d in prefs.devices]
                    print("CYCLES DEVICES", dt, devs, flush=True)
                    if any(d.type == dt for d in prefs.devices):
                        for d in prefs.devices:
                            d.use = d.type == dt
                        cy.device = "GPU"
                        break
                except Exception as e:  # noqa: BLE001
                    print("GPU setup fail", dt, e, flush=True)
        except Exception as e:  # noqa: BLE001
            print("GPU prefs fail", e, flush=True)
    else:
        print("CYCLES DEVICE CPU", flush=True)

    cy.samples = samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.04
    cy.adaptive_min_samples = max(4, samples // 4)
    cy.use_denoising = denoise
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
        cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cy.denoising_prefilter = "FAST"
    except Exception as e:  # noqa: BLE001
        print("denoiser warn", e)
    cy.max_bounces = 4
    cy.diffuse_bounces = 2
    cy.glossy_bounces = 2
    cy.transmission_bounces = 0
    cy.transparent_max_bounces = 0

    def _env_int(name, default):
        v = os.environ.get(name, "")
        try:
            return int(v) if v != "" else default
        except ValueError:
            return default

    def _env_float(name, default):
        v = os.environ.get(name, "")
        try:
            return float(v) if v != "" else default
        except ValueError:
            return default

    cy.adaptive_threshold = _env_float("COASTER_ADAPTIVE", cy.adaptive_threshold)
    cy.adaptive_min_samples = _env_int("COASTER_MIN_SAMPLES", cy.adaptive_min_samples)
    cy.max_bounces = _env_int("COASTER_MAX_BOUNCES", cy.max_bounces)
    cy.diffuse_bounces = _env_int("COASTER_DIFFUSE_BOUNCES", cy.diffuse_bounces)
    cy.glossy_bounces = _env_int("COASTER_GLOSSY_BOUNCES", cy.glossy_bounces)
    cy.transmission_bounces = _env_int("COASTER_TRANSMISSION_BOUNCES", cy.transmission_bounces)
    cy.transparent_max_bounces = _env_int("COASTER_TRANSPARENT_BOUNCES", cy.transparent_max_bounces)
    if os.environ.get("COASTER_PREFILTER", ""):
        try:
            cy.denoising_prefilter = os.environ["COASTER_PREFILTER"]
        except Exception as e:  # noqa: BLE001
            print("prefilter warn", e)
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    cy.sample_clamp_direct = 0.0
    cy.use_light_tree = True
    try:
        cy.use_auto_tile = False
    except Exception:  # noqa: BLE001
        pass

    vs = sc.view_settings
    vs.view_transform = "AgX"
    look_ok = None
    for cand in ("AgX - Medium High Contrast", "AgX - Base Contrast", "Medium High Contrast", "None"):
        try:
            vs.look = cand
            look_ok = cand
            break
        except Exception:  # noqa: BLE001
            continue
    print("VIEW:", vs.view_transform, "LOOK:", look_ok, flush=True)
    vs.exposure = 0.0
    vs.gamma = 1.0
    S["samples"] = samples
    return sc


# ---------------------------------------------------------------------------
# World + lights + sun disc
# ---------------------------------------------------------------------------
def _ramp(nt, stops, interp="EASE"):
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


def build_world():
    """Art-directed golden-hour lagoon sky.

    Camera + glossy rays see a saturated elevation gradient (gold horizon -> peach -> azure ->
    deep blue) with a warm solar halo; diffuse rays see a soft blue/warm ambient dome.
    """
    sc = S["scene"]
    w = bpy.data.worlds.new("World")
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

    # --- visible sky gradient ---
    sky_ramp = _ramp(nt, [
        (0.000, (0.010, 0.040, 0.060)),   # nadir
        (0.430, (0.020, 0.085, 0.105)),   # just below horizon
        (0.497, (0.95, 0.42, 0.16)),      # low warm band
        (0.501, (1.00, 0.46, 0.17)),      # horizon gold-orange
        (0.507, (1.00, 0.58, 0.26)),      # gold
        (0.518, (1.00, 0.70, 0.45)),      # warm peach
        (0.532, (0.93, 0.72, 0.66)),      # pale peach
        (0.550, (0.55, 0.68, 0.93)),      # pale azure
        (0.585, (0.28, 0.52, 0.93)),      # azure
        (0.660, (0.10, 0.33, 0.84)),      # blue
        (0.790, (0.045, 0.19, 0.62)),     # upper blue
        (1.000, (0.015, 0.07, 0.30)),     # zenith
    ], interp="LINEAR")
    links.new(mr.outputs["Result"], sky_ramp.inputs["Fac"])

    # low sunlit cloud streaks near the horizon
    csc = nodes.new("ShaderNodeVectorMath")
    csc.operation = "MULTIPLY"
    links.new(dirv, csc.inputs[0])
    csc.inputs[1].default_value = (1.7, 1.7, 8.5)
    cn = nodes.new("ShaderNodeTexNoise")
    cn.inputs["Scale"].default_value = 2.3
    cn.inputs["Detail"].default_value = 5.0
    cn.inputs["Roughness"].default_value = 0.62
    cn.inputs["Distortion"].default_value = 0.35
    links.new(csc.outputs[0], cn.inputs["Vector"])
    cloud_ramp = _ramp(nt, [(0.52, (0, 0, 0)), (0.72, (1, 1, 1))], interp="EASE")
    links.new(cn.outputs["Fac"], cloud_ramp.inputs["Fac"])
    elev_ramp = _ramp(nt, [(0.498, (0, 0, 0)), (0.506, (1, 1, 1)), (0.625, (1, 1, 1)), (0.745, (0, 0, 0))])
    links.new(mr.outputs["Result"], elev_ramp.inputs["Fac"])
    cmask = nodes.new("ShaderNodeMath")
    cmask.operation = "MULTIPLY"
    links.new(cloud_ramp.outputs["Color"], cmask.inputs[0])
    links.new(elev_ramp.outputs["Color"], cmask.inputs[1])
    cstr = nodes.new("ShaderNodeMath")
    cstr.operation = "MULTIPLY"
    links.new(cmask.outputs[0], cstr.inputs[0])
    cstr.inputs[1].default_value = 0.78
    cloud_col = nodes.new("ShaderNodeRGB")
    cloud_col.outputs[0].default_value = (1.0, 0.84, 0.72, 1.0)
    sky_mix = nodes.new("ShaderNodeMixRGB")
    sky_mix.blend_type = "MIX"
    links.new(cstr.outputs[0], sky_mix.inputs["Fac"])
    links.new(sky_ramp.outputs["Color"], sky_mix.inputs["Color1"])
    links.new(cloud_col.outputs[0], sky_mix.inputs["Color2"])

    # sun halo: broad warm glow + tight core, centred on SUN_DIR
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
        sc = nodes.new("ShaderNodeVectorMath")
        sc.operation = "SCALE"
        links.new(rgb.outputs[0], sc.inputs[0])
        links.new(ml.outputs[0], sc.inputs["Scale"])
        return sc

    glow1 = _scaled((1.00, 0.48, 0.17), 7.0, 0.55)
    glow2 = _scaled((1.00, 0.72, 0.42), 180.0, 2.6)
    glow3 = _scaled((1.00, 0.86, 0.66), 1600.0, 14.0)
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

    # --- ambient dome for diffuse bounces ---
    env_ramp = _ramp(nt, [
        (0.000, (0.030, 0.060, 0.070)),
        (0.480, (0.060, 0.090, 0.110)),
        (0.520, (0.90, 0.62, 0.40)),
        (0.590, (0.52, 0.64, 0.86)),
        (0.750, (0.26, 0.42, 0.78)),
        (1.000, (0.14, 0.26, 0.60)),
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

    # visible sun disc, far along SUN_DIR from crest 1
    tr = C.get_track()
    crest = tr.pos(tr.lm["crest1"])
    sun_pos = crest + SUN_DIR * 1100.0
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=11.0, location=sun_pos)
    disc = bpy.context.object
    disc.name = "sun_disc"
    disc.data.materials.append(S["mats"]["sun"])
    for attr in ("visible_shadow",):
        try:
            setattr(disc, attr, False)
        except Exception:  # noqa: BLE001
            pass
    try:
        disc.visible_diffuse = False
        disc.visible_glossy = False
    except Exception:  # noqa: BLE001
        pass
    S["sun_disc"] = disc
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


def build_lights():
    L = {}
    L["sun"] = _sun_lamp("sun_key", SUN_DIR, SUN_ENERGY, (1.0, 0.60, 0.32), 2.2, True)
    fill_dir = Vector((-0.55, 0.45, 0.70)).normalized()
    L["fill"] = _sun_lamp("sky_fill", fill_dir, FILL_ENERGY, (0.62, 0.78, 1.0), 40.0, False)
    S["lights"] = L
    return L


def build_camera():
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    S["scene"].camera = cam
    S["camera"] = cam
    S["objs"]["Camera"] = cam
    cam_data.sensor_fit = "AUTO"
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.02
    cam_data.clip_end = 9000.0
    cam_data.dof.use_dof = True
    return cam


def set_camera_world(pos, target, lens, fstop=4.0, focus=None, roll=0.0):
    cam = S["camera"]
    P = Vector(pos)
    T = Vector(target)
    cam.location = P
    d = T - P
    q = d.to_track_quat("-Z", "Y")
    if roll:
        q = q @ Quaternion((0.0, 0.0, 1.0), math.radians(roll))
    cam.rotation_euler = q.to_euler()
    cam.data.lens = lens
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = fstop
    F = Vector(focus) if focus is not None else T
    cam.data.dof.focus_distance = max(0.02, (F - P).length)
    cam.data.shift_x = 0.0
    cam.data.shift_y = 0.0


def set_camera_local(base, pos_l, tgt_l, lens, fstop=4.0, focus_l=None, roll=0.0):
    cam = S["camera"]
    P = base @ Vector(pos_l)
    T = base @ Vector(tgt_l)
    cam.location = P
    d = T - P
    # P and T are already world-space, so the view direction needs no extra base rotation.
    q = d.to_track_quat("-Z", "Y")
    if roll:
        q = q @ Quaternion((0.0, 0.0, 1.0), math.radians(roll))
    cam.rotation_euler = q.to_euler()
    cam.data.lens = lens
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = fstop
    if focus_l is not None:
        F = base @ Vector(focus_l)
        cam.data.dof.focus_distance = max(0.02, (F - P).length)
    else:
        cam.data.dof.focus_distance = max(0.02, (T - P).length)
    cam.data.shift_x = 0.0
    cam.data.shift_y = 0.0


# ---------------------------------------------------------------------------
# Train placement
# ---------------------------------------------------------------------------
def _place_train(s_c, lift_amp, gate):
    tr = C.get_track()
    for car in S["train"]["cars"]:
        sp = s_c + car["off"]
        car["root"].matrix_world = tr.frame(sp, lift_amp * gate(sp))
    for bg in S["train"]["bogies"].values():
        sp = s_c + bg["off"]
        bg["root"].matrix_world = tr.frame(sp, lift_amp * gate(sp))
        for wob, R in bg["wheels"]:
            wob.rotation_euler = ((-(sp / R)) % (2.0 * math.pi), 0.0, 0.0)


def lap_angle_deg(frame):
    """Lap bars are parked closed except in S3, where they slam shut on "lap bar"."""
    if frame < 128:
        return C.LAP_OPEN_DEG
    if frame < 180:
        return C.LAP_OPEN_DEG
    if frame < 187:
        p = smootherstep(180, 187, frame)
        return C.LAP_OPEN_DEG * (1.0 - p)
    k = frame - 187
    return -7.0 * math.exp(-k / 5.0) * math.sin(k * 1.2)


def _set_lapbars(frame):
    shot = shot_at(frame)[0]
    if shot == "S3":
        ang_deg = lap_angle_deg(frame)
    else:
        ang_deg = 0.0
    ang = math.radians(ang_deg)
    for car in S["train"]["cars"]:
        for pv in car["pivots"]:
            pv.rotation_euler = (ang, 0.0, 0.0)


def _lerp3(a, b, t):
    return (lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t))


# ---------------------------------------------------------------------------
# Frame state (pure function of frame)
# ---------------------------------------------------------------------------
def _frame_pos(M, local):
    return M @ Vector(local)


def apply_frame(frame):
    tr = C.get_track()
    shot, f0, f1 = shot_at(frame)
    u = (frame - f0) / float(f1 - f0)
    c1, c2 = tr.lm["crest1"], tr.lm["crest2"]
    tm, t2 = tr.lm["turn_mid"], tr.lm["turn2_mid"]
    LMAX = C.LIFT_MAX
    us = smootherstep(0.0, 1.0, u)

    _set_lapbars(frame)

    def gate_one(sp):
        return 1.0

    # ------------------------------------------------------------------ S1
    if shot == "S1":
        s_c = c1 + lerp(-5.2, 4.2, u)
        lift_amp = 0.032 * smootherstep(0.20, 0.98, u)
        ref = c1

        def gate(sp):
            return smoothstep(ref - 1.0, ref + 1.9, sp)

        _place_train(s_c, lift_amp, gate)
        lc = lift_amp * gate(s_c)
        crest = tr.frame(c1, 0.0)
        pos = _lerp3((4.55, 6.45, 0.96), (3.98, 5.62, 0.78), us)
        # pan with the mid-point of the two-car train (crest-local coordinates)
        tw = tr.pos(s_c - 1.3) + Vector((0.0, 0.0, 0.35))
        tgt = crest.inverted() @ tw
        tgt = Vector((tgt.x, tgt.y - 0.25, tgt.z + 0.10))
        set_camera_world(_frame_pos(crest, pos), _frame_pos(crest, tgt), lerp(31.5, 34.0, us), 7.0)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": lc}

    # ------------------------------------------------------------------ S2
    if shot == "S2":
        s_c = c1 + lerp(4.4, 11.4, u)
        if frame < 73:
            lift_amp = 0.032 + (LMAX - 0.032) * smootherstep(60, 73, frame)
        else:
            k = frame - 73
            lift_amp = LMAX - 0.0035 * math.exp(-k / 5.0) * math.sin(k * 0.7)
            lift_amp *= (1.0 - smootherstep(84, 114, frame))
        _place_train(s_c, lift_amp, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((2.22, 2.04, -0.40), (2.06, 1.88, -0.32), us)
        tgt = _lerp3((0.57, 1.27, -0.21), (0.57, 1.25, -0.20), us)
        roll = 0.0
        k = frame - 73
        if 0 <= k < 26:
            dec = math.exp(-k / 5.5)
            pos = (pos[0] + 0.022 * dec * math.sin(k * 2.6),
                   pos[1] + 0.013 * dec * math.cos(k * 2.1),
                   pos[2] + 0.026 * dec * math.sin(k * 2.9 + 0.6))
            roll += 1.0 * dec * math.sin(k * 2.3)
        set_camera_local(base, pos, tgt, lerp(46.0, 50.0, us), 4.5, roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": lift_amp}

    # ------------------------------------------------------------------ S3
    if shot == "S3":
        s_c = c1 + lerp(2.5, 11.0, u)
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((1.80, 2.70, 2.42), (1.55, 2.34, 2.14), us)
        tgt = _lerp3((0.0, 0.44, 1.24), (0.02, 0.50, 1.22), us)
        roll = 0.0
        k = frame - 187
        if 0 <= k < 20:
            dec = math.exp(-k / 4.5)
            pos = (pos[0] + 0.010 * dec * math.sin(k * 2.7),
                   pos[1] + 0.006 * dec * math.cos(k * 2.2),
                   pos[2] + 0.012 * dec * math.sin(k * 3.0 + 0.5))
            roll += 0.8 * dec * math.sin(k * 2.4)
        set_camera_local(base, pos, tgt, lerp(36.0, 42.0, us), 4.0, roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S4
    if shot == "S4":
        s_c = c1 + lerp(11.5, 19.5, u)
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        K0p, K1p, K2p = (-0.36, 1.84, 1.64), (1.95, 1.95, 1.28), (2.58, 2.36, 0.04)
        K0t, K1t, K2t = (0.04, 0.33, 1.16), (0.40, 0.80, 0.52), (0.50, 1.05, -0.04)
        if u < 0.42:
            w = smootherstep(0.0, 0.42, u)
            pos = _lerp3(K0p, K1p, w)
            tgt = _lerp3(K0t, K1t, w)
        else:
            w = smootherstep(0.42, 1.0, u)
            pos = _lerp3(K1p, K2p, w)
            tgt = _lerp3(K1t, K2t, w)
        lens = lerp(23.0, 37.0, smootherstep(0.30, 1.0, u))
        set_camera_local(base, pos, tgt, lens, 5.6)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S5
    if shot == "S5":
        s_c = c1 + lerp(20.5, 27.5, u)
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((4.20, 2.40, 1.05), (3.70, -0.30, 0.55), us)
        tgt = _lerp3((0.15, 0.65, 0.25), (0.20, 0.65, 0.15), us)
        set_camera_local(base, pos, tgt, 30.0, 5.6)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S6
    if shot == "S6":
        s_c = lerp(37.5, 46.5, smootherstep(0, 1, u))
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        w = smootherstep(0.0, 1.0, u)
        pos = _lerp3((3.10, 2.55, 0.98), (2.50, 2.02, 0.30), w)
        tgt = _lerp3((0.10, 0.85, 0.42), (0.45, 1.14, 0.03), w)
        set_camera_local(base, pos, tgt, lerp(30.0, 38.0, w), 5.0)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S7
    if shot == "S7":
        s_c = lerp(47.0, 55.5, u)
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((2.72, 2.10, 0.36), (2.82, 1.18, 0.22), us)
        tgt = _lerp3((0.48, 1.14, -0.02), (0.52, 1.05, -0.03), us)
        roll = lerp(5.0, -3.0, us)
        set_camera_local(base, pos, tgt, 36.0, 5.6, roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S8
    if shot == "S8":
        s_c = lerp(c2 - 12.5, c2 - 5.0, u)
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((2.55, 1.52, 0.56), (2.30, 1.36, 0.42), us)
        tgt = _lerp3((0.58, 1.24, 0.13), (0.58, 1.22, 0.11), us)
        set_camera_local(base, pos, tgt, 50.0, 4.5)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S9
    if shot == "S9":
        s_c = lerp(t2 - 6.5, t2 + 6.5, u)
        _place_train(s_c, 0.0, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((2.48, 1.85, 0.08), (2.22, 1.48, -0.04), us)
        tgt = _lerp3((0.70, 1.22, -0.06), (0.70, 1.20, -0.06), us)
        set_camera_local(base, pos, tgt, 50.0, 4.5)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}

    # ------------------------------------------------------------------ S10
    if shot == "S10":
        s_c = lerp(c2 - 2.7, c2 + 0.8, u)
        lift_amp = LMAX * smootherstep(0.05, 0.92, u)

        def gate(sp):
            return smoothstep(c2 - 1.8, c2 + 1.4, sp)

        _place_train(s_c, lift_amp, gate)
        base = tr.frame(s_c, 0.0)
        lift_f = lift_amp * gate(s_c + C.BOGIE_Y)
        pos = _lerp3((2.52, 1.84, 0.50), (2.34, 1.70, 0.44), us)
        tgt = (0.58, 1.27, 0.10 + 0.60 * lift_f)
        roll = lerp(2.0, -1.5, us)
        set_camera_local(base, pos, tgt, lerp(52.0, 60.0, us), 4.8, roll=roll,
                         focus_l=(0.58, 1.30, 0.155 + 0.50 * lift_f))
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": lift_f}

    # ------------------------------------------------------------------ S11
    if shot == "S11":
        s_c = lerp(c2 + 0.9, c2 + 3.6, u)
        _place_train(s_c, LMAX, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((4.05, 1.80, 0.92), (3.75, 1.20, 0.78), us)
        tgt = _lerp3((0.00, 0.10, 0.58), (0.00, 0.00, 0.55), us)
        roll = lerp(-4.0, -7.0, us)
        set_camera_local(base, pos, tgt, 31.0, 6.3, roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": LMAX}

    # ------------------------------------------------------------------ S12
    if shot == "S12":
        s_c = lerp(c2 + 3.6, c2 + 6.6, u)
        lift_amp = LMAX * (0.72 + 0.27 * smootherstep(0, 1, u))
        _place_train(s_c, lift_amp, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((3.05, 2.42, 0.14), (2.85, 2.10, 0.04), us)
        tgt = (0.15, 0.60, 0.42 + 0.5 * lift_amp)
        set_camera_local(base, pos, tgt, lerp(30.0, 31.0, us), 5.6, roll=lerp(-4.0, -1.0, us))
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": lift_amp}

    # ------------------------------------------------------------------ S13
    if shot == "S13":
        s_c = lerp(c2 + 7.0, c2 + 10.6, u)
        if frame < 906:
            lift_amp = 0.0446 + (LMAX - 0.0446) * smoothstep(882, 906, frame)
        else:
            k = frame - 906
            lift_amp = LMAX - 0.0025 * math.exp(-k / 4.0) * abs(math.sin(k * 1.9))
        _place_train(s_c, lift_amp, gate_one)
        base = tr.frame(s_c, 0.0)
        pos = _lerp3((2.25, 2.35, -0.44), (2.02, 2.12, -0.38), us)
        tgt = (0.57, 1.27, -0.215)
        roll = 0.0
        k = frame - 906
        if 0 <= k < 32:
            dec = math.exp(-k / 5.0)
            pos = (pos[0] + 0.024 * dec * math.sin(k * 2.4),
                   pos[1] + 0.014 * dec * math.cos(k * 2.0),
                   pos[2] + 0.028 * dec * math.sin(k * 2.7 + 0.8))
            roll += 1.3 * dec * math.sin(k * 2.2)
        set_camera_local(base, pos, tgt, lerp(50.0, 56.0, us), 5.0, roll=roll)
        return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": lift_amp}

    # ------------------------------------------------------------------ S14
    s_c = c1 - 1.6 + 20.6 * (u ** 1.6)
    _place_train(s_c, 0.0, gate_one)
    crest = tr.frame(c1, 0.0)
    pos = _lerp3((4.55, 6.45, 0.96), (4.08, 5.80, 0.80), us)
    tw = tr.pos(s_c - 1.2) + Vector((0.0, 0.0, 0.25))
    tgt_train = crest.inverted() @ tw
    tgt_train = Vector((tgt_train.x, tgt_train.y - 0.25, tgt_train.z + 0.08))
    tgt_fixed = Vector((0.0, 3.0, -1.5))
    wb = smootherstep(0.25, 0.85, u)
    tgt = _lerp3(tuple(tgt_train), tuple(tgt_fixed), wb)
    set_camera_world(_frame_pos(crest, pos), _frame_pos(crest, tgt), 31.5, 7.5)
    return {"t": frame / FPS, "shot": shot, "s": s_c, "lift": 0.0}
