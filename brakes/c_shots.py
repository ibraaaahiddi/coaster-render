"""Cycles setup, golden-hour world/lights, camera and the pure apply_frame(frame)
choreography for all 18 sub-shots of the brakes film (how-roller-coasters-stop).

Shot list (CUTS in c_common.py):
  S1 opening wide   S2 "nothing touches" macro   S3 bike rig (V1)   S4 coaster road wheel
  S5 tilt under the floor   S6 fin between magnets   S7 fin along magnet channel   S8 fin leading edge
  S9 X-ray swirls ignite   S10 whirlpool (V3)   S11 X-ray arcs push back   S12 glow fades
  S13 spent wave (V4)   S14 caliper station ahead   S15 bike rig snaps (V1)   S16 fin brake clamps
  S17 pull-back system view   S18 rise to the opening lagoon wide + loop
"""
import math
import os

import bpy
from mathutils import Matrix, Quaternion, Vector

import c_common as C
from c_common import FPS, RES_X, RES_Y, S, clamp, lerp, smootherstep, smoothstep, shot_at
import c_riders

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


# S8 fill lights: the S8 camera looks into the tunnel mouth under the car where the low
# golden-hour sun cannot reach (measured: 92 % of the frame below 4 % luminance without
# help).  Two small point lights in the run frame (set per-frame in apply_frame, zero in
# every other shot) lift the copper fin and the magnet faces: a warm key on the sun side
# plus a cool sky-bounce fill on the other side, matching the rest of the under-car shots.
S8_FILL = {
    "s8_fill": ((0.10, 0.66, 0.36), 44.0, (1.0, 0.86, 0.70)),
    "s8_fill_cool": ((-0.10, 0.60, 0.20), 12.0, (0.72, 0.84, 1.0)),
}


def _s8_fill(base=None, on=False):
    """Zero the S8 fill lights, or (on=True) place + switch them on in run frame `base`."""
    L = S.get("lights", {})
    for name, (loc, energy, color) in S8_FILL.items():
        ob = L.get(name)
        if ob is None:
            continue
        if on and base is not None:
            ob.matrix_world = base @ Matrix.Translation(Vector(loc))
            ob.data.energy = energy
            ob.data.color = color
        else:
            ob.data.energy = 0.0


def build_lights():
    L = {}
    L["sun"] = _sun_lamp("sun_key", SUN_DIR, SUN_ENERGY, (1.0, 0.60, 0.32), 2.2, True)
    fill_dir = Vector((-0.55, 0.45, 0.70)).normalized()
    L["fill"] = _sun_lamp("sky_fill", fill_dir, FILL_ENERGY, (0.62, 0.78, 1.0), 40.0, False)
    for name, (loc, energy, color) in S8_FILL.items():
        li = bpy.data.lights.new(name, "POINT")
        li.energy = 0.0
        li.color = color
        li.shadow_soft_size = 0.08
        ob = bpy.data.objects.new(name, li)
        bpy.context.scene.collection.objects.link(ob)
        S["objs"][name] = ob
        L[name] = ob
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
# Ghost pad (S4): a pale holographic brake pad beside the road wheel that fades out
# ---------------------------------------------------------------------------
def build_ghost_pad():
    """Rounded box in car-local coords beside the hero car's front-right road wheel."""
    from c_train import rounded_box_mesh, _empty
    M = S["mats"]
    car0 = S["train"]["cars"][0]["root"]
    gp = rounded_box_mesh("ghost_pad_mesh", (0.050, 0.090, 0.205), "ghost_pad", 0.020, 3, 55.0)
    gp.parent = car0
    gp.location = (0.672, 0.615, 0.150)
    gp.rotation_euler = (math.radians(16.0), 0.0, 0.0)
    S["ghost_pad"] = gp
    return gp


def _set_ghost(u):
    """S4: the ghost pad backs off the wheel and dissolves to nothing."""
    M = S["mats"].get("ghost_pad")
    if M is None:
        return
    bsdf = M.node_tree.nodes.get("Principled BSDF")
    w = smootherstep(0.14, 0.86, u)
    a = 0.62 * (1.0 - w)
    bsdf.inputs["Alpha"].default_value = a
    bsdf.inputs["Emission Strength"].default_value = 2.4 * (1.0 - w)
    gp = S.get("ghost_pad")
    if gp is not None:
        gp.location = (0.672 + 0.030 * w, 0.615 - 0.070 * w, 0.150 + 0.030 * w)
        sc = 1.0 - 0.22 * w
        gp.scale = (sc, sc, sc)
        gp.hide_render = a < 0.004


# ---------------------------------------------------------------------------
# Brake-run placement helpers
# ---------------------------------------------------------------------------
def _br():
    return C.get_brake_run()


def _place_train(s_c, rock=0.0):
    """Cars ride the brake run at s_c (+car offset); a rock angle (rad, about the lateral
    axis) tilts the car bodies for the after-clamp rock.  Bogies always stay on the rails."""
    br = _br()
    for car in S["train"]["cars"]:
        sp = s_c + car["off"]
        M = br.frame(sp)
        if rock:
            M = M @ Matrix.Rotation(rock, 4, "X")
        car["root"].matrix_world = M
        for pv in car["pivots"]:
            pv.rotation_euler = (0.0, 0.0, 0.0)
    for bg in S["train"]["bogies"].values():
        sp = s_c + bg["off"]
        bg["root"].matrix_world = br.frame(sp)
        for wob, R in bg["wheels"]:
            wob.rotation_euler = ((-(sp / R)) % (2.0 * math.pi), 0.0, 0.0)


def _set_em(mat_name, strength):
    m = S["mats"].get(mat_name)
    if m is None:
        return
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Emission Strength"].default_value = float(strength)


def _place_fx(frame, s_c):
    """Eddy swirls + opposing arcs ride the hero copper fin (fin centre = car frame)."""
    br = _br()
    base = br.frame(s_c)
    lvl = C.fx_swirl_level(frame)
    grow = C.fx_swirl_grow(frame)
    arc = C.fx_arc_level(frame)
    sw = S.get("fx_swirl_root")
    ar = S.get("fx_arc_root")
    zc = 0.5 * (C.BFIN_ZTOP + C.BFIN_ZBOT)
    if sw is not None:
        g = clamp(grow, 0.001, 1.06) if lvl > 0.0 else 0.001
        piv = Matrix.Translation((0.0, 0.0, zc))
        sw.matrix_world = base @ piv @ Matrix.Diagonal((g, g, g, 1.0)) @ piv.inverted()
    if ar is not None:
        sc = 1.0 if arc > 0.002 else 0.001
        ar.matrix_world = base @ Matrix.Diagonal((sc, sc, sc, 1.0))
    _set_em("fx_swirl", 11.0 * lvl)
    _set_em("fx_swirl_core", 18.0 * lvl)
    _set_em("fx_arc", 8.5 * arc * (0.84 + 0.16 * math.sin(frame * 0.85)))


def _rock_angle(frame):
    """After the clamp (f812) the empty car pitches forward once and settles."""
    if frame < C.CLAMP_FRAME:
        return 0.0
    k = frame - C.CLAMP_FRAME
    ph = 2.0 * math.pi * k / 21.0
    return math.radians(-2.4) * math.exp(-k / 8.5) * math.sin(ph)


def _lerp3(a, b, t):
    return (lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t))


def _frame_pos(M, local):
    return M @ Vector(local)


# ---------------------------------------------------------------------------
# S1 POV hook - camera in the Boss's eyes (car-local coords), pure function of frame
# ---------------------------------------------------------------------------
S1_POV_POS0, S1_POV_POS1 = (0.37, 0.455, 1.70), (0.37, 0.475, 1.67)
S1_POV_TGT0, S1_POV_TGT1 = (0.20, 4.2, 0.86), (0.21, 4.2, 0.80)
S1_POV_FOCUS = (0.30, 0.62, 1.02)        # the nose / lap bar tops


def _s1_pov(frame):
    """(pos, tgt, lens, fstop, focus_l, roll) in car-local for the S1 rider-POV shot."""
    import c_common as CC
    f = float(frame)
    push = smootherstep(0.0, 1.0, clamp(f / 59.0, 0.0, 1.0))
    pos = _lerp3(S1_POV_POS0, S1_POV_POS1, push)
    tgt = _lerp3(S1_POV_TGT0, S1_POV_TGT1, push)
    lens = lerp(18.0, 16.6, push)
    roll = lerp(0.0, -1.4, push)
    # rail chatter: high-frequency body vibration, strong on the approach, easing as the car slows
    w = clamp(CC.hero_speed(max(1.0, f)) / CC.HERO_V0, 0.0, 1.2)
    pos = (pos[0] + 0.0045 * w * math.sin(f * 2.35 + 0.4),
           pos[1] + 0.0015 * w * math.sin(f * 1.7 + 1.1),
           pos[2] + 0.0075 * w * math.sin(f * 2.75) + 0.006 * w * math.sin(f * 5.1 + 0.3))
    roll += 0.55 * w * math.sin(f * 2.1 + 0.8)
    return pos, tgt, lens, 6.3, S1_POV_FOCUS, roll


def _orbit(rad, az_deg, z, cy=0.0):
    a = math.radians(az_deg)
    return (rad * math.cos(a), rad * math.sin(a) + cy, z)


# ---------------------------------------------------------------------------
# Frame state (pure function of frame)
# ---------------------------------------------------------------------------
def apply_frame(frame):
    import c_vignettes

    br = _br()
    shot, f0, f1 = shot_at(frame)
    u = (frame - f0) / float(f1 - f0)
    us = smootherstep(0.0, 1.0, u)
    fade = 1.0 - smootherstep(0.0, 1.0, u)

    s_c = C.hero_s(frame)
    _place_train(s_c, rock=_rock_angle(frame))
    _place_fx(frame, s_c)
    import c_track
    c_track.animate_caliper(frame)
    import c_sparks
    c_sparks.animate(frame)
    c_riders.apply_riders(frame, S["train"])
    _set_ghost(0.0)
    c_vignettes.animate(frame, shot, f0, f1)
    import c_park
    c_park.animate(frame)
    _s8_fill()                          # S8 fill lights are off unless the S8 block turns them on

    info = {"t": frame / FPS, "shot": shot, "s": s_c, "v": C.hero_speed(frame)}
    focus_fin = (0.02, 0.0, -0.175)

    # ------------------------------------------------------------------ S1 rider-POV hook (Boss's eyes)
    if shot == "S1":
        # First-person from the Boss's seat (right front row): both hands gripping the lap bar at
        # the bottom of frame, the cobalt nose ahead, the brake run and magnet rows running out to
        # the golden horizon.  Hold the "breath" briefly, then push in as the car rolls for the
        # magnets; rail chatter scales with speed.  The warm "memory" grade + fade-in is added in
        # compose_frames.py for frames < S1_END; S18 lands on this exact frame-0 pose (loop).
        base = br.frame(s_c)
        pos, tgt, lens, fstop, focus_l, roll = _s1_pov(frame)
        set_camera_local(base, pos, tgt, lens, fstop, focus_l=focus_l, roll=roll)
        return info

    # ------------------------------------------------------------------ S2 "Nothing touches" macro
    if shot == "S2":
        base = br.frame(s_c)
        uh = smootherstep(0.0, 0.84, u) if u < 0.84 else 1.0      # drift, then hold the gap
        pos = _lerp3((1.50, 0.60, 0.14), (1.36, 0.08, 0.05), uh)
        tgt = _lerp3((0.03, 0.10, -0.195), (0.03, -0.07, -0.190), uh)
        set_camera_local(base, pos, tgt, lerp(38.0, 42.0, uh), 3.6, focus_l=focus_fin)
        return info

    # ------------------------------------------------------------------ S3 bike rig (V1)
    if shot == "S3":
        O = S["vig"]["bike"]["origin"]
        pos = _lerp3((-1.62, 0.74, 0.92), (-1.36, 0.52, 0.83), us)
        tgt = _lerp3((0.0, 0.0, 0.70), (0.0, 0.0, 0.64), us)
        set_camera_world(O + Vector(pos), O + Vector(tgt), lerp(43.0, 48.0, us), 3.2,
                         focus=O + Vector((0.03, 0.0, 0.662)))
        return info

    # ------------------------------------------------------------------ S4 coaster road wheel
    if shot == "S4":
        base = br.frame(s_c)
        pos = _lerp3((1.42, 1.04, 0.36), (1.28, 0.94, 0.29), us)
        tgt = _lerp3((0.62, 0.80, 0.175), (0.585, 0.765, 0.165), us)
        set_camera_local(base, pos, tgt, lerp(42.0, 47.0, us), 3.4, focus_l=(0.60, 0.74, 0.155))
        _set_ghost(u)
        return info

    # ------------------------------------------------------------------ S5 tilt under the floor
    if shot == "S5":
        base = br.frame(s_c)
        w = smootherstep(0.04, 0.96, u)
        pos = _lerp3((1.98, 0.96, 0.74), (1.40, 0.64, -0.10), w)
        tgt = _lerp3((0.58, 0.80, 0.24), (0.02, 0.02, -0.19), w)
        foc = _lerp3((0.58, 0.74, 0.16), (0.02, 0.0, -0.18), w)
        set_camera_local(base, pos, tgt, lerp(33.0, 38.0, w), 4.0, focus_l=foc)
        return info

    # ------------------------------------------------------------------ S6 fin slices between magnets
    if shot == "S6":
        base = br.frame(s_c)
        pos = _lerp3((1.02, 1.32, 0.09), (0.84, 1.06, -0.01), us)
        tgt = _lerp3((0.03, 0.02, -0.190), (0.0, 0.10, -0.195), us)
        set_camera_local(base, pos, tgt, lerp(33.0, 36.0, us), 3.8, focus_l=(0.0, 0.10, -0.18),
                         roll=lerp(2.0, -1.5, us))
        return info

    # ------------------------------------------------------------------ S7 fin glides along the magnet channel
    # (replaces the retired copper-pipe demo): starts on the cobalt flank and bogie over the
    # magnet row, eases in and down onto the copper fin hanging between the magnet blocks.
    if shot == "S7":
        base = br.frame(s_c)
        w = smootherstep(0.0, 1.0, us)
        pos = _orbit(lerp(2.02, 1.70, w), lerp(32.0, 16.0, w), lerp(0.52, 0.34, w), cy=lerp(0.0, 0.12, w))
        tgt = _lerp3((0.02, 0.02, -0.12), (0.02, 0.14, -0.16), w)
        foc = _lerp3((0.02, 0.0, -0.13), (0.02, 0.12, -0.165), w)
        set_camera_local(base, pos, tgt, lerp(30.0, 34.0, w), lerp(5.6, 4.2, w), focus_l=foc,
                         roll=lerp(1.2, -0.8, w))
        return info

    # ------------------------------------------------------------------ S8 fin leading edge
    if shot == "S8":
        base = br.frame(s_c)
        # three-quarter macro from ahead-right, just in front of the front bogie: the copper
        # fin's leading edge dives into the tunnel mouth between the two magnet rows
        pos = _lerp3((0.03, 0.54, 0.35), (-0.02, 0.50, 0.28), us)
        tgt = _lerp3((0.0, 0.40, -0.17), (0.0, 0.42, -0.17), us)
        set_camera_local(base, pos, tgt, lerp(30.0, 36.0, us), 4.0, focus_l=(0.0, 0.44, -0.16),
                         roll=lerp(-2.0, 2.0, us))
        _s8_fill(base, on=True)         # warm key + cool sky-bounce so the fin & magnets read
        return info

    # ------------------------------------------------------------------ S9 X-ray swirls ignite
    if shot == "S9":
        base = br.frame(s_c)
        pos = _orbit(1.42, lerp(26.0, -14.0, us), lerp(0.30, 0.18, us), cy=0.14)
        set_camera_local(base, pos, (0.02, 0.0, -0.145), 40.0, 4.5, focus_l=(0.02, 0.0, -0.14))
        return info

    # ------------------------------------------------------------------ S10 whirlpool basin (V3)
    if shot == "S10":
        root = Vector(C.VIG_WHIRL)
        az = lerp(148.0, 196.0, us)
        rad = lerp(2.42, 2.24, us)
        pos = root + Vector(_orbit(rad, az, lerp(1.86, 1.62, us)))
        tgt = root + Vector((0.0, 0.0, 0.40))
        set_camera_world(pos, tgt, lerp(36.0, 38.0, us), 4.0, focus=root + Vector((0.0, 0.0, 0.46)))
        return info

    # ------------------------------------------------------------------ S11 arcs push back
    if shot == "S11":
        base = br.frame(s_c)
        rad = lerp(1.74, 1.55, us)
        pos = _orbit(rad, lerp(32.0, 4.0, us), lerp(0.64, 0.44, us), cy=0.10)
        set_camera_local(base, pos, (0.0, 0.02, -0.16), lerp(38.0, 36.0, us), 4.8,
                         focus_l=(0.0, 0.0, -0.15))
        return info

    # ------------------------------------------------------------------ S12 glow fades
    if shot == "S12":
        base = br.frame(s_c)
        w = smootherstep(0.0, 1.0, u)
        rad = lerp(1.50, 1.80, w)
        pos = _orbit(rad, lerp(6.0, 24.0, w), lerp(0.36, 0.58, w), cy=0.08)
        tgt = (0.0, 0.05 * w, -0.17)
        set_camera_local(base, pos, tgt, lerp(40.0, 35.0, w), 4.4, focus_l=focus_fin)
        return info

    # ------------------------------------------------------------------ S13 spent wave (V4)
    if shot == "S13":
        root = Vector(C.VIG_WAVE)
        pos = root + Vector(_lerp3((-2.80, 2.25, 0.74), (-2.42, 1.12, 0.58), us))
        tgt = root + Vector(_lerp3((0.12, 0.30, 0.28), (0.05, -0.05, 0.34), us))
        set_camera_world(pos, tgt, lerp(37.0, 42.0, us), 4.2, focus=root + Vector((0.0, 0.15, 0.38)))
        return info

    # ------------------------------------------------------------------ S14 caliper station ahead
    if shot == "S14":
        # camera rides the run just behind the trailing car, low on the right, looking at the caliper
        s_cam = s_c - 5.5
        camM = br.frame(s_cam)
        pos = _lerp3((1.34, 0.28, 0.12), (1.14, 0.24, 0.04), us)
        fy = C.CAL_S - s_cam
        set_camera_local(camM, pos, (0.10, fy - 0.28, -0.10), lerp(26.0, 29.0, us), 4.5,
                         focus_l=(0.05, fy, -0.12))
        return info

    # ------------------------------------------------------------------ S15 bike rig snaps (V1)
    if shot == "S15":
        O = S["vig"]["bike"]["origin"]
        pos = _lerp3((-1.38, 0.60, 0.86), (-1.20, 0.42, 0.76), us)
        tgt = _lerp3((0.0, 0.0, 0.68), (0.0, 0.0, 0.65), us)
        k = frame - C.S15_SNAP
        roll = 0.0
        if k >= 0:
            dec = math.exp(-k / 3.2)
            pos = (pos[0] + 0.010 * dec * math.sin(k * 2.6),
                   pos[1] + 0.020 * dec * math.sin(k * 2.2 + 0.4),
                   pos[2] + 0.024 * dec * math.sin(k * 2.9 + 0.7))
            roll = 1.6 * dec * math.sin(k * 2.1)
        set_camera_world(O + Vector(pos), O + Vector(tgt), lerp(46.0, 52.0, us), 3.0,
                         focus=O + Vector((0.03, 0.0, 0.662)), roll=roll)
        return info

    # ------------------------------------------------------------------ S16 fin brake clamps
    if shot == "S16":
        # camera anchored to the caliper frame (run frame at CAL_S); the trailing steel fin arrives
        calM = br.frame(C.CAL_S)
        # the trailing fin centre relative to the caliper: (s_c - CAR_PITCH) - CAL_S -> in y
        dy = (s_c - C.CAR_PITCH) - C.CAL_S           # -0.53 .. -0.03 (fin slides 0.5 m through the caliper)
        w = smootherstep(0.0, 0.62, u)
        # camera sits in the pocket between the trailing car's rear bogie and the caliper, on the
        # LEFT (station-lamp) side, looking across the open spring channel: steel fin + hanger
        # slide in from the left, the spring-backed pad closes on the fin at CLAMP_FRAME.
        # (ray-probed: rear bogie sweeps in behind the camera, never across the view.)
        # ray-probed variants: V3 spring/pad hero, V6 blade-forward, V7 between the two
        # V11 (ray-probed 77->100 % target: fin blade ~42 %, pad ~31 %, hanger ~15 %, springs ~9 %):
        # eye-level with the pad slot in the pocket behind the caliper, on the station-lamp side.
        pos = _lerp3((-0.26, -0.70, 0.04), (-0.22, -0.52, 0.03), w)
        tgt = _lerp3((0.03, -0.30, -0.13), (0.03, -0.04, -0.15), w)
        lens = lerp(28.0, 36.0, w)
        roll = 0.0
        k = frame - C.CLAMP_FRAME
        if k >= 0:
            dec = math.exp(-k / 3.0)
            pos = (pos[0] + 0.012 * dec * math.sin(k * 2.9),
                   pos[1] + 0.010 * dec * math.cos(k * 2.5),
                   pos[2] + 0.016 * dec * math.sin(k * 3.1 + 0.5))
            roll = 1.3 * dec * math.sin(k * 2.4)
        set_camera_local(calM, pos, tgt, lens, 4.5, focus_l=(-0.02, -0.16, -0.145), roll=roll)
        return info

    # ------------------------------------------------------------------ S17 pull-back system view
    if shot == "S17":
        # camera anchored to the run, pulling back along it from beside the caliper
        s_cam = lerp(C.CAL_S + 0.2, C.CAL_S - 7.4, us)
        camM = br.frame(s_cam)
        pos = _lerp3((1.55, 0.15, 0.34), (2.85, 0.20, 1.02), us)
        tgtW = br.pos(lerp(C.CAL_S - 0.5, C.CAL_S + 0.4, us)) + Vector((0.0, 0.0, -0.12))
        tgt_l = camM.inverted() @ tgtW
        set_camera_local(camM, pos, tuple(tgt_l), lerp(33.0, 30.0, us), 5.0,
                         focus_l=(0.0, lerp(0.3, 7.6, us), -0.15))
        return info

    # ------------------------------------------------------------------ S18 rise to the park wide, then dive into the POV
    # Camera pulls back along the run to the park-skyline wide, then in the last beat swoops
    # down into the Boss's seat and lands on the exact S1 frame-0 POV pose (seamless loop
    # straight back into the hook).
    s_cam = lerp(C.STOP_S_HERO + 1.8, C.hero_s(0), us)
    camM = br.frame(s_cam)
    bulge = math.sin(math.pi * us)
    pos = (lerp(2.95, 5.25, us) + 0.55 * bulge,
           lerp(2.25, 4.45, us) + 0.35 * bulge,
           lerp(1.00, 1.55, us) + 0.95 * bulge)
    tgt = _lerp3((0.0, 0.25, 0.18), (0.05, -0.55, 0.36), us)
    lens = lerp(31.0, 27.0, us)
    roll = lerp(0.2, -1.5, us)
    d = smootherstep(0.64, 1.0, u)
    if d <= 0.0:
        set_camera_local(camM, pos, tgt, lens, 6.3, roll=roll)
        return info
    posW = camM @ Vector(pos)
    tgtW = camM @ Vector(tgt)
    carM = br.frame(C.hero_s(frame))
    ci = carM.inverted()
    pv, tv, lv, fv, focv, rlv = _s1_pov(0.0)
    # Dive in the hero-car frame: fly from the wide camera position up to an overhead waypoint
    # above and ahead of the right seat, then drop in FRONT of the seat onto the exact S1
    # frame-0 POV pose.  (A straight position lerp flew along seat height and clipped through
    # the Boss's hat, giving black frames 1075-1077.)
    P0 = ci @ posW
    T0 = ci @ tgtW
    PV, TV, FV = Vector(pv), Vector(tv), Vector(focv)
    W = Vector((pv[0] - 0.18, pv[1] + 0.55, pv[2] + 0.62))     # overhead, ahead of the hat
    if d < 0.78:
        e = smootherstep(0.0, 0.78, d)
        pc = P0.lerp(W, e)
        tc = T0.lerp(TV, smootherstep(0.0, 0.86, d))
        fc = tc
    else:
        e = smootherstep(0.78, 1.0, d)
        pc = W.lerp(PV, e)
        tc = TV
        fc = TV.lerp(FV, e)
    set_camera_world(carM @ pc, carM @ tc, lerp(lens, lv, d), fv, focus=carM @ fc,
                     roll=lerp(roll, rlv, d))
    return info
