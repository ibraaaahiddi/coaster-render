"""Hot-water-hits-ice seamless loop — native Blender/Cycles scene (cloud pipeline).

Wordless 12 s loop (360 frames @ 30 fps, 1080x1920): a perfect ice cube on a steel
tray, a copper kettle pours hot water over it (steam, violent melt, cube rounds into
a sphere), it vanishes into a puddle with a flash ring, then reverse-freezes back into
the identical perfect cube. Frame 359 flows back into frame 0.

Deterministic and chunk-safe: apply_frame(f) is a pure function of the frame number, so
any GitHub Actions chunk can render any frame subset independently (same contract as
brakes/build_scene.py).

CLI (after --):
  --frames 0,72,150,240,300,350   --percent 50 --samples 16 --out-dir out
"""
import argparse, math, os, random, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import bpy
from mathutils import Vector

FPS = 30
TOTAL = 360
RES_X, RES_Y = 1080, 1920
DUR = 12.0
CUTS = [(0, 45, "still"), (45, 120, "pour"), (120, 210, "melt"),
        (210, 255, "vanish"), (255, 315, "return"), (315, 360, "settle")]
O = {}
RNG = random.Random(1907)

def clamp01(x): return min(1.0, max(0.0, x))
def lerp(a, b, k): return a + (b - a) * k
def smooth(x):
    k = clamp01(x); return k * k * (3 - 2 * k)
def shot_at(f):
    for f0, f1, n in CUTS:
        if f0 <= f < f1: return n, f0, f1
    return CUTS[-1][2], CUTS[-1][0], CUTS[-1][1]

def melt_state(t):
    u = (t % DUR) / DUR
    melt_in = smooth((u - 0.10) / 0.38)
    freeze_back = smooth((u - 0.62) / 0.30)
    m = melt_in * (1 - freeze_back)
    pour = smooth((u - 0.07) / 0.05) * (1 - smooth((u - 0.46) / 0.06))
    vanish_pulse = max(0.0, 1 - abs(u - 0.50) / 0.045)
    appear_pulse = max(0.0, 1 - abs(u - 0.93) / 0.04)
    steam = clamp01(pour * 1.2 + m * 0.7) * (1 - smooth((u - 0.55) / 0.15))
    return dict(u=u, m=m, pour=pour, steam=steam, splash=pour * (1 - m * 0.55),
                flash=clamp01(vanish_pulse + appear_pulse * 0.7),
                freeze=smooth((u - 0.60) / 0.08) * (1 - smooth((u - 0.94) / 0.05)))

# ---------------------------------------------------------------- materials
def principled(name, color, rough=0.4, metallic=0.0, transmission=0.0, ior=1.45,
               alpha=1.0, emission=None, emission_strength=0.0, specular=0.5):
    mat = bpy.data.materials.new(name); mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    elif "Transmission" in bsdf.inputs:
        bsdf.inputs["Transmission"].default_value = transmission
    bsdf.inputs["IOR"].default_value = ior
    bsdf.inputs["Alpha"].default_value = alpha
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    if emission is not None:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        elif "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 1.0:
        mat.surface_render_method = "BLENDED" if hasattr(mat, "surface_render_method") else mat.surface_render_method
    return mat

def link(obj, mat=None, parent=None):
    bpy.context.collection.objects.link(obj)
    if mat: obj.data.materials.append(mat)
    if parent: obj.parent = parent
    return obj

def box(name, loc, dims, mat, bevel=0.0, parent=None):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.active_object; o.name = name; o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = o.modifiers.new("bev", "BEVEL"); mod.width = bevel; mod.segments = 3
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def cyl(name, loc, r1, r2, depth, mat, rot=(0, 0, 0), parent=None, verts=32):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    for p in o.data.polygons: p.use_smooth = True
    return o

def sph(name, loc, r, mat, parent=None, seg=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=max(8, seg // 2), radius=r, location=loc)
    o = bpy.context.active_object; o.name = name
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    for p in o.data.polygons: p.use_smooth = True
    return o

def torus(name, loc, major, minor, mat, rot=(0, 0, 0), parent=None):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor,
                                     major_segments=48, minor_segments=12, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def empty(name, loc, parent=None):
    o = bpy.data.objects.new(name, None); o.location = loc
    bpy.context.collection.objects.link(o)
    if parent: o.parent = parent
    return o

def look_at(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

# ---------------------------------------------------------------- scene
def build_all(samples=32, percent=100, denoise=True, exposure=0.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    O.clear(); O["scene"] = sc
    sc.render.engine = "CYCLES"
    sc.render.resolution_x, sc.render.resolution_y = RES_X, RES_Y
    sc.render.resolution_percentage = int(percent)
    sc.render.fps = FPS; sc.render.fps_base = 1.0
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.film_transparent = False
    sc.render.use_motion_blur = False
    cy = sc.cycles
    cy.device = "CPU"; cy.samples = int(samples)
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = float(os.environ.get("ICE_ADAPTIVE", 0.03))
    cy.adaptive_min_samples = int(os.environ.get("ICE_MIN_SAMPLES", 8))
    cy.use_denoising = bool(denoise)
    try:
        cy.denoiser = "OPENIMAGEDENOISE"; cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cy.denoising_prefilter = os.environ.get("ICE_PREFILTER", "FAST")
    except Exception as e:
        print("denoiser warn", e)
    cy.max_bounces = int(os.environ.get("ICE_MAX_BOUNCES", 8))
    cy.diffuse_bounces = 3; cy.glossy_bounces = 4
    cy.transmission_bounces = int(os.environ.get("ICE_TRANSMISSION_BOUNCES", 6))
    cy.transparent_max_bounces = 4
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    try: cy.use_light_tree = True
    except Exception: pass
    vs = sc.view_settings; vs.view_transform = "AgX"; vs.look = "AgX - Medium High Contrast"
    vs.exposure = float(exposure); vs.gamma = 1.0

    # world: deep blue gradient backdrop
    world = bpy.data.worlds.new("W"); sc.world = world; world.use_nodes = True
    nt = world.node_tree; bg = nt.nodes["Background"]
    tex = nt.nodes.new("ShaderNodeTexGradient"); tex.gradient_type = "LINEAR"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (0.008, 0.03, 0.055, 1)
    ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = (0.03, 0.13, 0.22, 1)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coord.outputs["Generated"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.85

    # ---- materials
    M = {}
    M["bench"] = principled("bench", (0.16, 0.10, 0.06), rough=0.75)
    M["wall"] = principled("wall", (0.02, 0.07, 0.11), rough=0.9)
    M["steel"] = principled("steel", (0.45, 0.48, 0.52), rough=0.32, metallic=0.9)
    M["steel_dark"] = principled("steel_dark", (0.16, 0.18, 0.21), rough=0.45, metallic=0.85)
    M["copper"] = principled("copper", (0.72, 0.33, 0.12), rough=0.28, metallic=1.0)
    M["ice"] = principled("ice", (0.75, 0.90, 1.0), rough=0.12, transmission=1.0, ior=1.31, specular=0.6)
    M["ice_core"] = principled("ice_core", (0.85, 0.95, 1.0), rough=0.4, alpha=0.55)
    M["water"] = principled("water", (0.10, 0.45, 0.62), rough=0.06, transmission=0.65, ior=1.33, specular=0.7)
    M["stream"] = principled("stream", (0.75, 0.92, 1.0), rough=0.1, transmission=0.8, ior=1.33, alpha=0.85, emission=(0.5, 0.8, 1.0), emission_strength=0.25)
    M["steam"] = principled("steam", (0.95, 0.97, 1.0), rough=1.0, alpha=0.32)
    M["drop"] = principled("drop", (0.75, 0.92, 1.0), rough=0.1, transmission=0.7, alpha=0.9)
    M["spark"] = principled("spark", (1, 1, 1), rough=0.3, emission=(0.8, 0.95, 1.0), emission_strength=6.0)
    M["flash"] = principled("flash", (0.6, 0.85, 1.0), rough=0.3, alpha=0.8, emission=(0.55, 0.85, 1.0), emission_strength=4.0)
    M["halo"] = principled("halo", (0.55, 0.85, 1.0), rough=0.2, alpha=0.45, emission=(0.45, 0.8, 1.0), emission_strength=1.6)
    M["frost"] = principled("frost", (1, 1, 1), rough=0.6, alpha=0.6, emission=(0.9, 0.95, 1.0), emission_strength=0.35)
    O["M"] = M

    # ---- set: bench + back wall + tray
    box("bench", (0, 1.2, -0.09), (14, 10, 0.18), M["bench"])
    box("wall", (0, 4.6, 3.2), (16, 0.2, 7.5), M["wall"])
    O["tray"] = box("tray", (0, 0, 0.035), (2.1, 1.5, 0.07), M["steel"], bevel=0.03)
    lip = torus("trayLip", (0, 0, 0.075), 0.72, 0.02, M["steel_dark"]); lip.scale = (1.35, 1.0, 1.0); O["trayLip"] = lip
    p = cyl("puddle", (0, 0, 0.085), 0.62, 0.68, 0.035, M["water"], verts=48)
    p.scale = (1.3, 1.0, 1.0); O["puddle"] = p

    # ---- ice cube group (cube + core + frost bubbles + melt sphere)
    grp = empty("cubeGroup", (0, 0, 0.07)); O["cubeGroup"] = grp
    S = 0.85
    cube = box("cubeOuter", (0, 0, S / 2), (S, S, S), M["ice"], bevel=0.09, parent=grp)
    core = box("cubeCore", (0, 0, S / 2), (S * 0.62,) * 3, M["ice_core"], bevel=0.12, parent=grp)
    O["cube"], O["core"] = cube, core
    bubbles = []
    for i in range(7):
        b = sph("frost%d" % i, ((RNG.random() - 0.5) * 0.5, (RNG.random() - 0.5) * 0.5, 0.15 + RNG.random() * 0.5),
                0.02 + RNG.random() * 0.03, M["frost"], parent=grp, seg=10)
        bubbles.append(b)
    O["bubbles"] = bubbles
    sphere_o = sph("cubeSphere", (0, 0, S * 0.52), S * 0.52, M["ice"], parent=grp)
    O["sphere"] = sphere_o

    # ---- kettle on a pivot (tilts to pour)
    piv = empty("kettlePivot", (-1.15, 0.25, 1.55)); O["kettlePivot"] = piv
    ket = empty("kettle", (0, 0, 0), parent=piv)
    cyl("kBody", (0, 0, 0.10), 0.38, 0.30, 0.62, M["copper"], parent=ket)
    cyl("kLid", (0, 0, 0.46), 0.26, 0.16, 0.12, M["copper"], parent=ket)
    sph("kKnob", (0, 0, 0.56), 0.055, M["steel_dark"], parent=ket, seg=16)
    cyl("kSpout", (0.42, 0, 0.28), 0.085, 0.045, 0.50, M["copper"], rot=(0, math.radians(50), 0), parent=ket)
    torus("kHandle", (0, 0, 0.42), 0.30, 0.03, M["steel_dark"], rot=(math.radians(90), 0, 0), parent=ket)
    cyl("kBase", (0, 0, -0.20), 0.39, 0.39, 0.07, M["steel_dark"], parent=ket)
    O["spoutTip"] = empty("spoutTip", (0.66, 0, 0.44), parent=ket)

    # ---- pour stream (unit cylinder, aligned per frame)
    st_obj = cyl("stream", (0, 0, 1), 0.045, 0.028, 1.0, M["stream"], verts=16)
    O["stream"] = st_obj
    O["splash"] = cyl("splash", (0, 0, 0.62), 0.02, 0.34, 0.22, M["stream"], verts=24)

    # ---- particles: steam puffs, droplets, sparks (deterministic per frame)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.11, location=(0, 0, -5))
    puff_mesh = bpy.context.active_object.data
    O["steam"] = []
    for i in range(36):
        o = bpy.data.objects.new("steam%d" % i, puff_mesh); bpy.context.collection.objects.link(o)
        o.data.materials.append(M["steam"]) if not o.data.materials else None
        O["steam"].append(o)
    O["steamSeed"] = [(RNG.random() * math.tau, RNG.random() * 0.35, RNG.random(), 0.25 + RNG.random() * 0.4, (RNG.random() - 0.5) * 0.3) for _ in range(36)]
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.028, location=(0, 0, -5))
    drop_mesh = bpy.context.active_object.data
    O["drops"] = []
    for i in range(60):
        o = bpy.data.objects.new("drop%d" % i, drop_mesh); bpy.context.collection.objects.link(o)
        O["drops"].append(o)
    drop_mesh.materials.append(M["drop"])
    O["dropSeed"] = [(RNG.random() * math.tau, 0.8 + RNG.random() * 1.1, RNG.random()) for _ in range(60)]
    spark_o = sph("sparkProto", (0, 0, -5), 0.035, M["spark"], seg=8); O["sparkProto"] = spark_o
    O["sparks"] = []
    for i in range(22):
        o = spark_o.copy(); bpy.context.collection.objects.link(o); O["sparks"].append(o)
    O["sparkSeed"] = [(RNG.random() * math.tau, 0.2 + RNG.random() * 0.9, 1.2 + RNG.random() * 1.4, RNG.random()) for _ in range(22)]

    # ---- flash ring + freeze halo
    O["flash"] = torus("flashRing", (0, 0, 0.3), 0.5, 0.035, M["flash"])
    O["halo"] = torus("halo", (0, 0, 0.12), 0.72, 0.05, M["halo"])

    # ---- lights
    def area(name, loc, energy, size, color):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.shape = "RECTANGLE"
        ld.size = size; ld.size_y = size * 1.4; ld.color = color
        o = bpy.data.objects.new(name, ld); o.location = loc; bpy.context.collection.objects.link(o); return o
    key = area("key", (-3.2, -3.4, 4.6), 900, 3.0, (1.0, 0.93, 0.82)); look_at(key, (0, 0, 0.5))
    fill = area("fill", (3.4, -2.8, 2.2), 260, 2.5, (0.75, 0.87, 1.0)); look_at(fill, (0, 0, 0.5))
    rim_d = bpy.data.lights.new("rim", "POINT"); rim_d.energy = 60; rim_d.color = (0.55, 0.8, 1.0)
    rim = bpy.data.objects.new("rim", rim_d); rim.location = (1.8, 2.4, 2.6); bpy.context.collection.objects.link(rim)
    lamp_d = bpy.data.lights.new("practical", "POINT"); lamp_d.energy = 22; lamp_d.color = (1.0, 0.72, 0.45)
    lamp = bpy.data.objects.new("practical", lamp_d); lamp.location = (-2.6, 1.6, 1.7); bpy.context.collection.objects.link(lamp)
    O["freezeLight"] = lamp_d

    # ---- camera
    cd = bpy.data.cameras.new("cam"); cd.lens = 42; cd.clip_end = 100
    cam = bpy.data.objects.new("cam", cd); bpy.context.collection.objects.link(cam)
    sc.camera = cam; O["cam"] = cam
    print("SCENE BUILT objects=%d" % len(bpy.data.objects), flush=True)
    return O

# ---------------------------------------------------------------- cameras (Blender: x right, y away, z up)
SHOTS = {
    "still":  dict(f0=0,   f1=45,  a0=20,  a1=8,   r0=4.4, r1=4.1, h0=2.0, h1=1.85, t=(0, 0, 0.55), t1=(0, 0, 0.60), fov0=44, fov1=42),
    "pour":   dict(f0=45,  f1=120, a0=-38, a1=-22, r0=4.0, r1=3.6, h0=2.1, h1=1.9,  t=(-0.2, 0.05, 0.85), t1=(0, 0, 0.75), fov0=44, fov1=41),
    "melt":   dict(f0=120, f1=210, a0=-30, a1=8,   r0=3.3, r1=2.8, h0=1.9, h1=1.7,  t=(0, 0, 0.55), t1=(0, 0, 0.45), fov0=43, fov1=39),
    "vanish": dict(f0=210, f1=255, a0=10,  a1=5,   r0=2.9, r1=2.6, h0=1.7, h1=1.55, t=(0, 0, 0.45), t1=(0, 0, 0.40), fov0=42, fov1=38),
    "return": dict(f0=255, f1=315, a0=14,  a1=9,   r0=3.1, r1=2.8, h0=1.6, h1=1.75, t=(0, 0, 0.50), t1=(0, 0, 0.55), fov0=40, fov1=42),
    "settle": dict(f0=315, f1=360, a0=16,  a1=20,  r0=4.0, r1=4.4, h0=1.9, h1=2.0,  t=(0, 0, 0.55), t1=(0, 0, 0.55), fov0=42, fov1=44),
}
def apply_camera(frame):
    name, f0, f1 = shot_at(frame)
    s = SHOTS[name]; k = smooth((frame - f0) / max(1, (f1 - f0)))
    ang = math.radians(lerp(s["a0"], s["a1"], k))
    r = lerp(s["r0"], s["r1"], k); h = lerp(s["h0"], s["h1"], k)
    tgt = tuple(lerp(s["t"][i], s["t1"][i], k) for i in range(3))
    drift = 0.02 * math.sin(frame * 0.11)
    cam = O["cam"]
    cam.location = (tgt[0] + r * math.sin(ang), tgt[1] - r * math.cos(ang), h + drift)
    look_at(cam, tgt)
    fov = lerp(s["fov0"], s["fov1"], k)
    cam.data.lens = 36.0 / (2 * math.tan(math.radians(fov) / 2)) * (RES_X / 1080.0) * (36.0 / 36.0)
    # lens from vertical fov: fov_y -> lens = 18 / tan(fov/2) for 24mm sensor height? use sensor fit AUTO approx
    cam.data.lens = 12.0 / math.tan(math.radians(fov) / 2)
    return name

# ---------------------------------------------------------------- per-frame state
def apply_frame(frame):
    t = frame / FPS
    st = melt_state(t); m = st["m"]; pour = st["pour"]
    name = apply_camera(frame)
    grp = O["cubeGroup"]; cube = O["cube"]; core = O["core"]; sph_o = O["sphere"]
    gone = smooth((m - 0.82) / 0.18)
    shrink = max(0.001, 1 - m * 0.78)
    round_k = smooth(m / 0.55)
    flicker = 1 + 0.02 * math.sin(t * 23) * pour
    cube.scale = (shrink * flicker, shrink, shrink * (1 - m * 0.18))
    core.scale = (shrink,) * 3
    sph_scale = max(0.001, shrink * (1 + round_k * 0.12))
    sph_o.scale = (sph_scale,) * 3
    sph_o.location.z = max(0.06, 0.85 * 0.52 * sph_scale)
    cube.hide_render = round_k >= 0.98 or gone >= 0.999
    core.hide_render = cube.hide_render
    for b in O["bubbles"]: b.hide_render = cube.hide_render
    sph_o.hide_render = round_k <= 0.02 or gone >= 0.999
    grp.rotation_euler.z = t * 0.12 + round_k * t * 0.9 * (0.4 + pour)
    grp.location.z = 0.07 - m * 0.05
    grp.hide_render = gone >= 0.999

    pud = O["puddle"]
    pud.hide_render = m <= 0.02
    pr = lerp(0.25, 1.45, smooth(m))
    pud.scale = (1.3 * pr, pr, 1.0); pud.location.z = 0.085 + m * 0.012

    piv = O["kettlePivot"]
    piv.rotation_euler.y = 0.62 * pour + 0.03 * math.sin(t * 3.1) * pour
    piv.rotation_euler.z = 0.15 * math.sin(t * 0.7)
    piv.location.z = 1.55 + 0.05 * math.sin(t * 1.3) * (1 - pour)
    bpy.context.view_layer.update()
    tip = O["spoutTip"].matrix_world.translation.copy()
    hit_z = max(0.35, grp.location.z + 0.85 * shrink * (1 - round_k * 0.35))
    hit = Vector((tip.x * 0.08, tip.y * 0.08, hit_z))
    stream = O["stream"]; stream.hide_render = pour <= 0.03
    if not stream.hide_render:
        mid = (tip + hit) / 2; d = tip - hit; length = d.length
        stream.location = mid
        stream.scale = (max(0.4, pour), max(0.4, pour), max(0.05, length))
        stream.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    splash = O["splash"]; splash.hide_render = st["splash"] <= 0.03
    splash.location = (0, 0, hit_z); splash.scale = (0.7 + st["splash"] * 0.5 + 0.08 * math.sin(t * 17),) * 3

    for o, sd in zip(O["steam"], O["steamSeed"]):
        a, rr, hh, sp, drift = sd
        ph = (t * sp + hh * 2.7) % 1.0
        o.hide_render = st["steam"] <= 0.02
        o.location = (math.cos(a + t * 0.4) * rr * (0.5 + ph) + drift * ph,
                      math.sin(a + t * 0.4) * rr * (0.5 + ph), 0.55 + ph * 1.5)
        s = (0.4 + ph * 1.3) * clamp01(st["steam"] * 2)
        o.scale = (s, s, s * 0.75)
    for o, (a, sp, hh) in zip(O["drops"], O["dropSeed"]):
        ph = (t * sp + hh * 3.1) % 1.0; rad = ph * (0.35 + hh * 0.3)
        o.hide_render = st["splash"] <= 0.03
        o.location = (math.cos(a) * rad, math.sin(a) * rad, hit_z + math.sin(ph * math.pi) * (0.3 + hh * 0.35))
    fl = O["flash"]; fl.hide_render = st["flash"] <= 0.03
    fl.scale = (1 + (1 - st["flash"]) * 1.6,) * 3; fl.location.z = 0.3 + st["flash"] * 0.25
    for o, (a, el, sp, hh) in zip(O["sparks"], O["sparkSeed"]):
        ph = clamp01(st["flash"] * (0.6 + hh * 0.6)); rad = ph * sp * 0.55
        o.hide_render = st["flash"] <= 0.03
        o.location = (math.cos(a) * rad, math.sin(a) * rad, 0.45 + math.sin(el) * rad * 0.7)
    halo = O["halo"]; halo.hide_render = st["freeze"] <= 0.03
    hs = 1 + 0.12 * math.sin(t * 5) * st["freeze"]; halo.scale = (hs, hs, 1)
    O["freezeLight"].energy = 22 + 55 * st["freeze"]
    O["sparkProto"].hide_render = True
    bpy.context.view_layer.update()
    return name

def render_frame(frame, out_dir, ext="png"):
    name = apply_frame(int(frame))
    os.makedirs(out_dir, exist_ok=True)
    sc = O["scene"]
    path = os.path.join(out_dir, "f%04d_%s.%s" % (int(frame), name, ext))
    sc.render.filepath = path
    sc.render.image_settings.file_format = "PNG" if ext == "png" else "JPEG"
    if ext != "png": sc.render.image_settings.quality = 92
    t0 = time.perf_counter(); bpy.ops.render.render(write_still=True)
    print("STILL frame=%d shot=%s sec=%.1f %s" % (frame, name, time.perf_counter() - t0, path), flush=True)
    return path

def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=""); ap.add_argument("--times", default="")
    ap.add_argument("--percent", type=int, default=100); ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--out-dir", default=os.path.join(HERE, "out")); ap.add_argument("--prefix", default="")
    ap.add_argument("--no-denoise", action="store_true"); ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--still-ext", default="png"); ap.add_argument("--save-blend", default="")
    args = ap.parse_args(argv)
    frames = []
    if args.frames: frames += [int(round(float(x))) for x in args.frames.replace(" ", "").split(",") if x]
    if args.times: frames += [int(round(float(x) * FPS)) for x in args.times.replace(" ", "").split(",") if x]
    build_all(samples=args.samples, percent=args.percent, denoise=not args.no_denoise, exposure=args.exposure)
    if args.save_blend: bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))
    for f in frames: render_frame(f, args.out_dir, args.still_ext)
    print("ALL DONE", flush=True)

if __name__ == "__main__":
    main()
