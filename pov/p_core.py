"""Blender-side helpers for the falling-POV film: state, images, materials, meshes,
world shader (sky gradient + procedural stars), camera and Cycles setup.

Everything is deterministic: no simulation, no physics cache.  apply_frame(frame)
(p_sets.py) sets every animated value as a pure function of frame.
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector, Quaternion, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import p_common as C  # noqa: E402
import p_tex as TX  # noqa: E402

S = {"objs": {}, "mats": {}, "imgs": {}, "colls": {}}


# --------------------------------------------------------------------------- env knobs
def _env_float(name, default):
    try:
        return float(os.environ.get(name, default))
    except Exception:  # noqa: BLE001
        return float(default)


def _env_int(name, default):
    try:
        return int(float(os.environ.get(name, default)))
    except Exception:  # noqa: BLE001
        return int(default)


# --------------------------------------------------------------------------- images
def make_image(name, arr, srgb=True):
    """Create + pack a Blender image from a (h, w, 4) float array in 0..1 (row 0 = bottom)."""
    import numpy as np
    h, w = arr.shape[0], arr.shape[1]
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
    px = np.ascontiguousarray(arr.astype(np.float32)).ravel()
    img.pixels.foreach_set(px)
    img.pack()
    S["imgs"][name] = img
    return img


def generate_images():
    arrs = {
        "earth": (TX.earth_map(), True),
        "clouds": (TX.cloud_map(), True),
        "moon": (TX.moon_map(), True),
        "puff": (TX.puff_tex(), True),
        "street": (TX.street_tex(), True),
        "patchwork": (TX.patchwork_tex(), True),
        "facade": (TX.facade_tex(), True),
        "gravel": (TX.gravel_tex(), True),
    }
    for name, (arr, srgb) in arrs.items():
        make_image(name, arr, srgb=srgb)


# --------------------------------------------------------------------------- materials
def _principled(mat):
    return mat.node_tree.nodes.get("Principled BSDF")


def mat_plain(name, color, rough=0.75, metal=0.0, emit=None, emit_strength=0.0,
              spec=0.5, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = _principled(m)
    b.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for key, val in (("Specular IOR Level", spec), ("Specular", spec)):
        if key in b.inputs:
            b.inputs[key].default_value = val
            break
    if emit is not None:
        for key in ("Emission Color", "Emission"):
            if key in b.inputs:
                b.inputs[key].default_value = (emit[0], emit[1], emit[2], 1.0)
                break
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
    S["mats"][name] = m
    return m


def mat_emit(name, color, strength=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (color[0], color[1], color[2], 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    S["mats"][name] = m
    return m


def set_emit(name, strength):
    m = S["mats"].get(name)
    if m is None:
        return
    nt = m.node_tree
    em = nt.nodes.get("Emission")
    if em is not None:
        em.inputs["Strength"].default_value = float(strength)
        return
    b = _principled(m)
    if b is not None and "Emission Strength" in b.inputs:
        b.inputs["Emission Strength"].default_value = float(strength)


def mat_image(name, img, rough=0.6, emit_strength=0.0, alpha=False, spec=0.3,
              uv_map=None, interp="Linear", bump=0.0, tint=None, uv_scale=None, blend=False):
    """Principled material with an image base colour (optionally alpha + emission)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = _principled(m)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = interp
    tex.extension = "REPEAT"
    if uv_scale is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], uv_scale[2] if len(uv_scale) > 2 else 1.0)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        nt.links.new(mp.outputs[0], tex.inputs["Vector"])
    elif uv_map:
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = uv_map
        nt.links.new(uv.outputs[0], tex.inputs["Vector"])
    if blend:
        try:
            m.surface_render_method = "BLENDED"
        except Exception:  # noqa: BLE001
            pass
    if tint is not None:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    else:
        nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    for key in ("Specular IOR Level", "Specular"):
        if key in b.inputs:
            b.inputs[key].default_value = spec
            break
    if alpha:
        nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    if emit_strength > 0.0:
        for key in ("Emission Color", "Emission"):
            if key in b.inputs:
                if tint is not None:
                    nt.links.new(tex.outputs["Color"], b.inputs[key])
                else:
                    nt.links.new(tex.outputs["Color"], b.inputs[key])
                break
        b.inputs["Emission Strength"].default_value = float(emit_strength)
    if bump > 0.0:
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 60.0
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.05
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    S["mats"][name] = m
    return m


uv_map_scale = {}


def mat_sky_shell(name, color, power=2.5, strength=2.0, inner=0.0, sun_dir=(0.5, -0.3, 0.8), sun_mix=0.65):
    """Fresnel atmosphere shell: emission only near the limb (|N.I| small), fading out at the centre.
    Brightness is biased toward the sun side so the limb reads as a lit crescent."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(geo.outputs["Incoming"], dot.inputs[1])
    ab = nt.nodes.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(dot.outputs["Value"], ab.inputs[0])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(ab.outputs[0], inv.inputs[1])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.use_clamp = True
    pw.inputs[1].default_value = float(power)
    nt.links.new(inv.outputs[0], pw.inputs[0])
    # sun-side bias: dot(normal, sun_dir) mapped to (1 - sun_mix) .. 1
    sd = Vector(sun_dir).normalized()
    sdot = nt.nodes.new("ShaderNodeVectorMath")
    sdot.operation = "DOT_PRODUCT"
    nt.links.new(geo.outputs["Normal"], sdot.inputs[0])
    sdot.inputs[1].default_value = (sd.x, sd.y, sd.z)
    smr = nt.nodes.new("ShaderNodeMapRange")
    smr.inputs["From Min"].default_value = -0.6
    smr.inputs["From Max"].default_value = 0.7
    smr.inputs["To Min"].default_value = 1.0 - float(sun_mix)
    smr.inputs["To Max"].default_value = 1.0
    smr.clamp = True
    nt.links.new(sdot.outputs["Value"], smr.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.use_clamp = True
    nt.links.new(pw.outputs[0], mul.inputs[0])
    nt.links.new(smr.outputs["Result"], mul.inputs[1])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (color[0], color[1], color[2], 1.0)
    em.inputs["Strength"].default_value = float(strength)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mul.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    S["mats"][name] = m
    return m


def set_sky_shell(name, color, strength):
    m = S["mats"].get(name)
    if m is None:
        return
    for n in m.node_tree.nodes:
        if n.type == "EMISSION":
            n.inputs["Color"].default_value = (color[0], color[1], color[2], 1.0)
            n.inputs["Strength"].default_value = float(strength)
            break


# --------------------------------------------------------------------------- meshes
def _link(ob, coll):
    coll.objects.link(ob)
    return ob


def _mat(ob, mat):
    if mat is not None:
        ob.data.materials.append(mat if not isinstance(mat, str) else S["mats"][mat])
    return ob


def mesh_from_bm(name, bm, mat, coll, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    _mat(ob, mat)
    return ob


def add_box(name, center, size, mat, coll, bevel=0.0, rot_z=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", profile=0.6)
    ob = mesh_from_bm(name, bm, mat, coll)
    ob.location = center
    ob.rotation_euler = (0.0, 0.0, rot_z)
    return ob


def _sphere_uvs(bm, radius):
    """Write equirectangular UVs (u = lon, v = lat, both 0..1) onto a uvsphere bmesh.
    (bmesh's calc_uvs flag does not create a layer in this build, so we do it by hand.)"""
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        us = []
        for lp in f.loops:
            co = lp.vert.co
            u = math.atan2(co.y, co.x) / (2.0 * math.pi) + 0.5
            v = 0.5 + math.asin(max(-1.0, min(1.0, co.z / max(1e-9, radius)))) / math.pi
            us.append((u, v))
        # fix the seam: if a face spans the u wrap, push the small u values up by 1
        umin = min(u for u, _ in us)
        umax = max(u for u, _ in us)
        if umax - umin > 0.5:
            us = [(u + 1.0 if u < 0.5 else u, v) for u, v in us]
        for lp, uv in zip(f.loops, us):
            lp[uvl].uv = uv


def add_sphere(name, center, radius, mat, coll, seg=32, rings=16, scale=(1, 1, 1), smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=radius)
    _sphere_uvs(bm, radius)
    ob = mesh_from_bm(name, bm, mat, coll, smooth=smooth)
    ob.location = center
    ob.scale = scale
    return ob


def add_ico(name, center, radius, mat, coll, subdiv=2, smooth=True, scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    ob = mesh_from_bm(name, bm, mat, coll, smooth=smooth)
    ob.location = center
    ob.scale = scale
    return ob


def add_cyl(name, p0, p1, r0, r1, mat, coll, seg=20, smooth=True, caps=True):
    """Cylinder/cone between two world points."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = p1 - p0
    L = d.length
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=seg,
                          radius1=r0, radius2=r1, depth=L)
    ob = mesh_from_bm(name, bm, mat, coll, smooth=smooth)
    ob.location = (p0 + p1) * 0.5
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return ob


def add_plane_uv(name, x0, x1, y0, y1, z, mat, coll, u_repeat=1.0, v_repeat=1.0, uv_layer="UVMap"):
    """Axis-aligned quad on z with UVs (u along +x, v along +y)."""
    bm = bmesh.new()
    v = [bm.verts.new((x0, y0, z)), bm.verts.new((x1, y0, z)),
         bm.verts.new((x1, y1, z)), bm.verts.new((x0, y1, z))]
    f = bm.faces.new(v)
    uvl = bm.loops.layers.uv.new(uv_layer)
    coords = [(0, 0), (u_repeat, 0), (u_repeat, v_repeat), (0, v_repeat)]
    for loop, uv in zip(f.loops, coords):
        loop[uvl].uv = uv
    ob = mesh_from_bm(name, bm, mat, coll)
    return ob


def add_quad(name, p0, p1, p2, p3, mat, coll, uvs=((0, 0), (1, 0), (1, 1), (0, 1)), uv_layer="UVMap"):
    bm = bmesh.new()
    v = [bm.verts.new(p) for p in (p0, p1, p2, p3)]
    f = bm.faces.new(v)
    uvl = bm.loops.layers.uv.new(uv_layer)
    for loop, uv in zip(f.loops, uvs):
        loop[uvl].uv = uv
    return mesh_from_bm(name, bm, mat, coll)


def add_tube(name, pts, radius, mat, coll, seg=10, cyclic=False):
    """Polyline tube (bevel via curve object converted on the fly)."""
    cu = bpy.data.curves.new(name, type="CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = max(1, seg // 4)
    cu.resolution_u = 6
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_cyclic_u = cyclic
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    _mat(ob, mat)
    return ob


def add_arc_tube(name, center, radius, a0, a1, normal, mat, coll, tube_r=0.6, n=96,
                 x_axis=None, bevel_res=2):
    """Circular arc tube around center with angular range a0..a1 in the plane (x_axis, y_axis).
    Returns the curve object; animate by setting bevel_factor_end (0..1) with use_fill_caps."""
    center = Vector(center)
    nrm = Vector(normal).normalized()
    if x_axis is None:
        x_axis = Vector((1, 0, 0))
        if abs(nrm.x) > 0.9:
            x_axis = Vector((0, 1, 0))
    xa = (Vector(x_axis) - nrm * Vector(x_axis).dot(nrm)).normalized()
    ya = nrm.cross(xa)
    cu = bpy.data.curves.new(name, type="CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = tube_r
    cu.bevel_resolution = bevel_res
    cu.resolution_u = 8
    cu.use_fill_caps = True
    cu.bevel_factor_mapping_start = "SPLINE"
    cu.bevel_factor_mapping_end = "SPLINE"
    sp = cu.splines.new("POLY")
    sp.points.add(n - 1)
    for i in range(n):
        a = a0 + (a1 - a0) * (i / float(n - 1))
        p = center + (xa * math.cos(a) + ya * math.sin(a)) * radius
        sp.points[i].co = (p.x, p.y, p.z, 1.0)
    cu.bevel_factor_start = 0.0
    cu.bevel_factor_end = 1.0
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    _mat(ob, mat)
    return ob, xa, ya


def set_curve_reveal(ob, k):
    """Reveal 0..1 of a bevelled curve (bevel_factor_end)."""
    ob.data.bevel_factor_end = max(0.0, min(1.0, float(k)))
    ob.hide_render = k <= 0.001


def add_arrow(name, p_from, p_to, radius, mat, coll, head_len=None, head_scale=2.4, seg=16):
    """Straight arrow (cylinder shaft + cone head) from p_from to p_to. Returns (root, shaft, head)."""
    p_from = Vector(p_from)
    p_to = Vector(p_to)
    d = p_to - p_from
    L = d.length
    hl = head_len if head_len is not None else min(L * 0.45, radius * 10.0)
    hl = min(hl, L)
    root = bpy.data.objects.new(name, None)
    coll.objects.link(root)
    root.location = p_from
    root.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=radius,
                          radius2=radius, depth=max(0.001, L - hl))
    shaft = mesh_from_bm(name + "_shaft", bm, mat, coll, smooth=True)
    shaft.parent = root
    shaft.location = (0.0, 0.0, (L - hl) * 0.5)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=radius * head_scale,
                          radius2=0.0, depth=hl)
    head = mesh_from_bm(name + "_head", bm, mat, coll, smooth=True)
    head.parent = root
    head.location = (0.0, 0.0, L - hl * 0.5)
    return root, shaft, head


def set_arrow(root, p_from, p_to):
    p_from = Vector(p_from)
    p_to = Vector(p_to)
    d = p_to - p_from
    L = d.length
    root.location = p_from
    if L > 1e-5:
        root.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    root.scale = (1.0, 1.0, 1.0)


# --------------------------------------------------------------------------- world
def build_world():
    w = bpy.data.worlds.new("PovWorld")
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(bg.outputs[0], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    # sky gradient along z
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.25
    mr.inputs["From Max"].default_value = 0.95
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[1].position = 1.0
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])

    # procedural stars (Voronoi cells on the direction sphere)
    sc = nt.nodes.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    sc.inputs["Scale"].default_value = 150.0
    nt.links.new(tc.outputs["Generated"], sc.inputs[0])
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.voronoi_dimensions = "3D"
    vor.feature = "F1"
    vor.distance = "EUCLIDEAN"
    vor.inputs["Randomness"].default_value = 1.0
    nt.links.new(sc.outputs[0], vor.inputs["Vector"])
    dmr = nt.nodes.new("ShaderNodeMapRange")
    dmr.inputs["From Min"].default_value = 0.0
    dmr.inputs["From Max"].default_value = 0.085
    dmr.inputs["To Min"].default_value = 1.0
    dmr.inputs["To Max"].default_value = 0.0
    dmr.clamp = True
    nt.links.new(vor.outputs["Distance"], dmr.inputs["Value"])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 2.6
    nt.links.new(dmr.outputs["Result"], pw.inputs[0])
    # per-cell brightness: only some cells are stars
    vsep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vor.outputs["Color"], vsep.inputs[0])
    br = nt.nodes.new("ShaderNodeMapRange")
    br.inputs["From Min"].default_value = 0.55
    br.inputs["From Max"].default_value = 0.95
    br.inputs["To Min"].default_value = 0.0
    br.inputs["To Max"].default_value = 1.0
    br.clamp = True
    nt.links.new(vsep.outputs[0], br.inputs["Value"])
    mul1 = nt.nodes.new("ShaderNodeMath")
    mul1.operation = "MULTIPLY"
    nt.links.new(pw.outputs[0], mul1.inputs[0])
    nt.links.new(br.outputs["Result"], mul1.inputs[1])
    # star factor + brightness
    mfac = nt.nodes.new("ShaderNodeMath")
    mfac.operation = "MULTIPLY"
    mfac.name = "StarFactor"
    mfac.inputs[1].default_value = 0.0
    nt.links.new(mul1.outputs[0], mfac.inputs[0])
    mbri = nt.nodes.new("ShaderNodeMath")
    mbri.operation = "MULTIPLY"
    mbri.name = "StarBright"
    mbri.inputs[1].default_value = 6.0
    nt.links.new(mfac.outputs[0], mbri.inputs[0])

    add = nt.nodes.new("ShaderNodeMixRGB")
    add.blend_type = "ADD"
    add.inputs["Fac"].default_value = 1.0
    nt.links.new(ramp.outputs["Color"], add.inputs["Color1"])
    nt.links.new(mbri.outputs[0], add.inputs["Color2"])
    nt.links.new(add.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0

    S["world"] = {"world": w, "bg": bg, "ramp": ramp, "star_fac": mfac, "add": add}
    S["scene"].world = w
    return w


def set_world(zenith, horizon, strength, stars=0.0, star_bright=6.0):
    W = S["world"]
    ramp = W["ramp"].color_ramp
    ramp.elements[0].color = (horizon[0], horizon[1], horizon[2], 1.0)
    ramp.elements[1].color = (zenith[0], zenith[1], zenith[2], 1.0)
    W["bg"].inputs["Strength"].default_value = float(strength)
    W["star_fac"].inputs[1].default_value = float(stars)
    W["add"].inputs["Color2"].default_value = (1, 1, 1, 1) if False else W["add"].inputs["Color2"].default_value
    for n in S["world"]["world"].node_tree.nodes:
        if n.name == "StarBright":
            n.inputs[1].default_value = float(star_bright)
            break


# --------------------------------------------------------------------------- camera
def build_camera():
    cd = bpy.data.cameras.new("PovCam")
    cd.sensor_fit = "AUTO"
    cd.sensor_width = 36.0
    cd.clip_start = 0.02
    cd.clip_end = 60000.0
    cam = bpy.data.objects.new("PovCam", cd)
    S["scene"].collection.objects.link(cam)
    S["scene"].camera = cam
    S["camera"] = cam
    return cam


def set_camera(pos, target, fov_v_deg, roll_deg=0.0):
    cam = S["camera"]
    P = Vector(pos)
    T = Vector(target)
    cam.location = P
    d = T - P
    if d.length < 1e-6:
        d = Vector((0, 0, -1))
    q = d.to_track_quat("-Z", "Y")
    if roll_deg:
        q = q @ Quaternion((0.0, 0.0, 1.0), math.radians(roll_deg))
    cam.rotation_euler = q.to_euler()
    cam.data.lens = 18.0 / math.tan(math.radians(fov_v_deg) * 0.5)
    cam.data.dof.use_dof = False


def set_camera_basis(pos, fwd, up_des, roll_deg, fov_v_deg):
    """Aim the camera with an explicit basis: forward fwd, up = up_des projected off fwd,
    then rolled about fwd by roll_deg.  Used by the orbit beats (planet below the camera)."""
    cam = S["camera"]
    P = Vector(pos)
    f = Vector(fwd).normalized()
    u = Vector(up_des)
    u = u - f * u.dot(f)
    if u.length < 1e-6:
        u = Vector((0, 0, 1)) - f * f.z
        if u.length < 1e-6:
            u = Vector((0, 1, 0)) - f * f.y
    u.normalize()
    if roll_deg:
        q = Quaternion(f, math.radians(roll_deg))
        u = (q @ u).normalized()
    r = f.cross(u)
    cam.matrix_world = Matrix(((r.x, u.x, -f.x, P.x),
                               (r.y, u.y, -f.y, P.y),
                               (r.z, u.z, -f.z, P.z),
                               (0.0, 0.0, 0.0, 1.0)))
    cam.data.lens = 18.0 / math.tan(math.radians(fov_v_deg) * 0.5)
    cam.data.dof.use_dof = False


def camera_forward_right_up():
    """World-space (forward, right, up) of the current camera (after set_camera*)."""
    cam = S["camera"]
    m = cam.matrix_world
    f = Vector((-m[0][2], -m[1][2], -m[2][2])).normalized()
    r = Vector((m[0][0], m[1][0], m[2][0])).normalized()
    u = Vector((m[0][1], m[1][1], m[2][1])).normalized()
    return f, r, u


# --------------------------------------------------------------------------- lights
def build_lights():
    sd = bpy.data.lights.new("Sun", type="SUN")
    sd.energy = 5.0
    sd.angle = math.radians(1.2)
    sd.color = (1.0, 0.97, 0.92)
    sun = bpy.data.objects.new("Sun", sd)
    S["scene"].collection.objects.link(sun)
    S["sun"] = sun
    return sun


def set_sun(direction_to_sun, energy, color=(1.0, 0.97, 0.92), angle_deg=1.2):
    """direction_to_sun = vector pointing from the scene toward the sun."""
    sun = S["sun"]
    d = Vector(direction_to_sun).normalized()
    # a sun lamp shines along its local -Z; local +Z points at the sun
    sun.rotation_euler = (-d).to_track_quat("Z", "Y").to_euler()
    sun.data.energy = float(energy)
    sun.data.color = color
    sun.data.angle = math.radians(angle_deg)


# --------------------------------------------------------------------------- render setup
def setup_render(samples=16, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    sc = S["scene"]
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = int(samples)
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = _env_float("COASTER_ADAPTIVE", 0.05)
    cy.adaptive_min_samples = _env_int("COASTER_MIN_SAMPLES", 4)
    cy.use_denoising = bool(denoise)
    if denoise:
        try:
            cy.denoiser = "OPENIMAGEDENOISE"
            cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
            cy.denoising_prefilter = os.environ.get("COASTER_PREFILTER", "FAST")
        except Exception as e:  # noqa: BLE001
            print("denoiser warn", e, flush=True)
    cy.max_bounces = _env_int("COASTER_MAX_BOUNCES", 3)
    cy.diffuse_bounces = _env_int("COASTER_DIFFUSE_BOUNCES", 1)
    cy.glossy_bounces = _env_int("COASTER_GLOSSY_BOUNCES", 1)
    cy.transmission_bounces = _env_int("COASTER_TRANSMISSION_BOUNCES", 0)
    cy.transparent_max_bounces = _env_int("COASTER_TRANSPARENT_BOUNCES", 16)
    cy.volume_bounces = 0
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 4.0
    cy.sample_clamp_direct = 0.0
    try:
        cy.use_auto_tile = False
    except Exception:  # noqa: BLE001
        pass
    cy.use_light_tree = True
    try:
        cy.use_fast_gi = False
    except Exception:  # noqa: BLE001
        pass

    sc.render.resolution_x = 1080
    sc.render.resolution_y = 1920
    sc.render.resolution_percentage = int(percent)
    sc.render.fps = C.FPS
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.compression = 15
    sc.render.film_transparent = False
    sc.render.use_persistent_data = False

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
    vs.exposure = float(exposure)
    vs.gamma = 1.0
    if threads and threads > 0:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = int(threads)
    S["samples"] = int(samples)
    return sc
