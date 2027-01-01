"""Film #7 sets: the human-powered mela Ferris wheel (fairground at golden hour).

Everything here is built from s_common.py (pure model) and the brakes/ kit helpers:

  * the fairground ground: dusty earth plane, far low hills, big-top tents, stalls, trees,
    lamp posts, a sagging string of warm bulbs behind the wheel and two warm point lamps;
  * the static A-frame + axle (y = +-LEG_Y planes) and base pad;
  * the rotating wheel empty `fair_wheel` at the hub (0, 0, HUB_Z): rims, inner rings,
    10 spokes per side, cross rods, gold hub drum, gold top arch, and the central
    operator spoke with its sliding tread (fair_tread, moved along the spoke each frame);
  * 10 hanging chair cages (fair_chair_00..09): each is an empty at its rim pivot
    (child of the wheel) holding the cage mesh + two seated rider mannequins; the
    scene counter-rotates the empty by -psi + sway each frame so the chair hangs
    upright with a pendulum sway;
  * the operator: a boxy articulated mannequin built from separate segment meshes
    (root, torso, head, upper arm, forearm, hand, thigh, shin, foot).  Each frame
    s_scene places them with a two-bone IK onto the tread / spoke.

All meshes are procedural primitives (no external assets).
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
BRAKES = os.path.join(os.path.dirname(HERE), "brakes")
if BRAKES not in sys.path:
    sys.path.append(BRAKES)

import s_common as L  # noqa: E402
import c_common as C  # noqa: E402
from c_materials import _make, _make_fx  # noqa: E402
import c_track as CT  # noqa: E402
import c_park as CP  # noqa: E402

S = C.S
TAU = 2.0 * math.pi

SHIRT_MKS = ["fair_shirt_0", "fair_shirt_1", "fair_shirt_2", "fair_shirt_3", "fair_shirt_4", "fair_shirt_5"]
SKIN_MKS = ["fair_skin_a", "fair_skin_b", "fair_skin_c"]


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def _ground_mat():
    m = bpy.data.materials.get("fair_ground")
    if m is not None:
        return m
    m = bpy.data.materials.new("fair_ground")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.035
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.62
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e0, e1 = ramp.color_ramp.elements[0], ramp.color_ramp.elements[1]
    e0.position = 0.38
    e0.color = (C.srgb("#6f5234")[0], C.srgb("#6f5234")[1], C.srgb("#6f5234")[2], 1.0)
    e1.position = 0.70
    e1.color = (C.srgb("#b18652")[0], C.srgb("#b18652")[1], C.srgb("#b18652")[2], 1.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.93
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22
    except Exception:  # noqa: BLE001
        pass
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 1.1
    nz2.inputs["Detail"].default_value = 4.0
    nz2.inputs["Roughness"].default_value = 0.6
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.35
    bp.inputs["Distance"].default_value = 0.08
    nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    nt.links.new(nz2.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def ensure_mats():
    M = S["mats"]
    CP._park_materials()
    _make("fair_cream", "#f2e4c6", rough=0.30, coat=0.5, coat_rough=0.08)
    _make("fair_red", "#d83a1c", rough=0.28, coat=0.5, coat_rough=0.08)
    _make("fair_gold", "#f0a91e", rough=0.22, metal=0.55, coat=0.5, coat_rough=0.06)
    _make("fair_steel", "#c9d0d8", rough=0.26, metal=0.8, coat=0.2, coat_rough=0.08)
    _make("fair_legs", "#23456c", rough=0.34, metal=0.25, coat=0.3, coat_rough=0.1)
    _make("fair_plum", "#7c2f92", rough=0.36, coat=0.3, coat_rough=0.1)
    _make("fair_plum_dark", "#451a58", rough=0.5)
    _make("fair_wood", "#b07a45", rough=0.6)
    _make("fair_wood_dark", "#7d5630", rough=0.66)
    _make("fair_hill", "#243a4e", rough=0.95)
    _make("fair_bulb", "#fff0c8", rough=0.3, emission="#ffc06a", emission_strength=10.0)
    _make_fx("fair_bulb_fx", "#ffcf7a", 9.0)
    _make("fair_skin_a", "#b97a50", rough=0.55)
    _make("fair_skin_b", "#8f5a38", rough=0.55)
    _make("fair_skin_c", "#d39a6e", rough=0.55)
    _make("fair_hair", "#1b1715", rough=0.6)
    _make("fair_shirt_0", "#2f9bd6", rough=0.68)
    _make("fair_shirt_1", "#e0563a", rough=0.68)
    _make("fair_shirt_2", "#4fae58", rough=0.68)
    _make("fair_shirt_3", "#e6c23a", rough=0.68)
    _make("fair_shirt_4", "#d95fa0", rough=0.68)
    _make("fair_shirt_5", "#f0e8d8", rough=0.68)
    _make("fair_trousers", "#2e3a52", rough=0.7)
    _make("fair_trousers2", "#5b4636", rough=0.7)
    _make("fair_op_top", "#ff8a1c", rough=0.55)
    _make("fair_op_bottom", "#f2ead8", rough=0.62)
    _make("fair_tread_mk", "#c98a4a", rough=0.5, coat=0.2)
    M["fair_ground"] = _ground_mat()
    return M


# ---------------------------------------------------------------------------
# mesh helpers
# ---------------------------------------------------------------------------
def _ring_curve(name, pts, mat, radius):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.resolution_u = 1
    cu.use_fill_caps = False
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_cyclic_u = True
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _open_curve(name, pts, mat, radius):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    cu.resolution_u = 1
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_cyclic_u = False
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _new_empty(name, parent=None, loc=(0.0, 0.0, 0.0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.3
    bpy.context.scene.collection.objects.link(e)
    if parent is not None:
        e.parent = parent
    e.location = loc
    return e


# ---------------------------------------------------------------------------
# fairground dressing (own set: no c_park.build_park)
# ---------------------------------------------------------------------------
def _tent(b, cx, cy, R, wall_h, roof_h, mkA, mkB, nseg=18, flag=True):
    base = len(b.verts)
    rings = [(R, wall_h), (R * 0.94, wall_h + roof_h * 0.24), (R * 0.72, wall_h + roof_h * 0.58),
             (R * 0.38, wall_h + roof_h * 0.86)]
    for rr, zz in rings:
        for i in range(nseg):
            a = TAU * i / nseg
            b.verts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr, zz))
    apex = len(b.verts)
    b.verts.append((cx, cy, wall_h + roof_h))

    def vid(k, i):
        return base + k * nseg + (i % nseg)

    for k in range(len(rings) - 1):
        for i in range(nseg):
            b.faces.append((vid(k, i), vid(k, i + 1), vid(k + 1, i + 1), vid(k + 1, i)))
            b.fm.append(b._mi(mkA if i % 2 == 0 else mkB))
    for i in range(nseg):
        b.faces.append((vid(len(rings) - 1, i), vid(len(rings) - 1, i + 1), apex))
        b.fm.append(b._mi(mkA if i % 2 == 0 else mkB))
    # wall band (slightly flared) and dark doorway on the side facing the wheel (toward origin)
    w0 = len(b.verts)
    for i in range(nseg):
        a = TAU * i / nseg
        b.verts.append((cx + math.cos(a) * R * 1.02, cy + math.sin(a) * R * 1.02, wall_h))
    for i in range(nseg):
        a = TAU * i / nseg
        b.verts.append((cx + math.cos(a) * R * 1.06, cy + math.sin(a) * R * 1.06, 0.0))
    for i in range(nseg):
        j = (i + 1) % nseg
        b.faces.append((w0 + i, w0 + j, w0 + nseg + j, w0 + nseg + i))
        b.fm.append(b._mi(mkB if i % 2 == 0 else mkA))
    if flag:
        b.cyl("park_white", (cx, cy, wall_h + roof_h), (cx, cy, wall_h + roof_h + 1.1), 0.04, 0.025, segs=6)
        b.tri("fair_red", (cx, cy, wall_h + roof_h + 1.1), (cx + 0.55, cy, wall_h + roof_h + 0.86),
              (cx, cy, wall_h + roof_h + 0.62))


def _stall(b, cx, cy, w, d, h, mk_roof_a, mk_roof_b):
    b.box("park_wood", (w, d, 1.0), (cx, cy, 0.5))
    b.box("park_wood", (w * 0.92, 0.12, 1.0), (cx, cy - d * 0.5, 1.5))
    b.box("park_wood", (w * 0.92, 0.12, 1.0), (cx, cy + d * 0.5, 1.5))
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.cyl("park_iron", (cx + sx * w * 0.46, cy + sy * d * 0.46, 0.0),
                  (cx + sx * w * 0.46, cy + sy * d * 0.46, h), 0.05, 0.045, segs=6)
    n = 6
    for i in range(n):
        x0 = cx - w * 0.56 + (2 * w * 0.56) * i / n
        x1 = cx - w * 0.56 + (2 * w * 0.56) * (i + 1) / n
        b.quad(mk_roof_a if i % 2 == 0 else mk_roof_b, (x0, cy - d * 0.62, h - 0.25), (x1, cy - d * 0.62, h - 0.25),
               (x1, cy + d * 0.62, h + 0.35), (x0, cy + d * 0.62, h + 0.35))


def _tree(b, cx, cy, h, r, mk_leaf="park_leaf"):
    b.cyl("park_trunk", (cx, cy, 0.0), (cx, cy, h * 0.55), 0.22, 0.15, segs=7)
    b.ellipsoid(mk_leaf, (cx, cy, h * 0.72), (r, r, h * 0.30), segs=10, rings=6)
    b.ellipsoid(mk_leaf, (cx + r * 0.3, cy + 0.2, h * 0.60), (r * 0.7, r * 0.7, h * 0.22), segs=9, rings=5)


def _lamp_post(b, cx, cy, h, arm_dir=(0.0, 0.0), arm_len=0.0):
    b.cyl("park_iron", (cx, cy, 0.0), (cx, cy, h), 0.075, 0.055, segs=8)
    b.cyl("park_iron", (cx, cy, h - 0.05), (cx + arm_dir[0] * arm_len, cy + arm_dir[1] * arm_len, h - 0.05),
          0.04, 0.04, segs=6)
    b.ellipsoid("fair_bulb", (cx + arm_dir[0] * (arm_len + 0.08), cy + arm_dir[1] * (arm_len + 0.08), h - 0.22),
                (0.16, 0.16, 0.19), segs=10, rings=6)


def _bulb_string(b, p0, p1, sag, n=22, r=0.085):
    for i in range(n + 1):
        t = i / float(n)
        x = p0[0] + (p1[0] - p0[0]) * t
        y = p0[1] + (p1[1] - p0[1]) * t
        z = p0[2] + (p1[2] - p0[2]) * t - sag * math.sin(math.pi * t)
        if i % 2 == 0:
            b.ellipsoid("fair_bulb_fx", (x, y, z - 0.10), (r, r, r * 1.15), segs=8, rings=5)
        if i < n:
            t2 = (i + 1) / float(n)
            x2 = p0[0] + (p1[0] - p0[0]) * t2
            y2 = p0[1] + (p1[1] - p0[1]) * t2
            z2 = p0[2] + (p1[2] - p0[2]) * t2 - sag * math.sin(math.pi * t2)
            b.cyl("park_iron", (x, y, z), (x2, y2, z2), 0.022, 0.022, segs=4, caps=False)


def _stander(b, cx, cy, face_deg, shirt_mk, skin_mk, scale=1.0, pose=0):
    """A simple standing fair-goer (static)."""
    s = scale
    z0 = 0.0
    b.cyl("fair_trousers", (cx - 0.10 * s, cy, z0), (cx - 0.10 * s, cy, z0 + 0.86 * s), 0.085 * s, 0.075 * s, segs=7)
    b.cyl("fair_trousers", (cx + 0.10 * s, cy, z0), (cx + 0.10 * s, cy, z0 + 0.86 * s), 0.085 * s, 0.075 * s, segs=7)
    b.ellipsoid(shirt_mk, (cx, cy, z0 + 1.18 * s), (0.21 * s, 0.15 * s, 0.34 * s), segs=9, rings=6)
    b.ellipsoid(skin_mk, (cx, cy, z0 + 1.60 * s), (0.105 * s, 0.10 * s, 0.125 * s), segs=9, rings=6)
    b.ellipsoid("fair_hair", (cx, cy, z0 + 1.66 * s), (0.108 * s, 0.103 * s, 0.085 * s), segs=9, rings=5)
    if pose == 0:
        b.cyl(shirt_mk, (cx - 0.20 * s, cy, z0 + 1.40 * s), (cx - 0.26 * s, cy, z0 + 0.92 * s), 0.055 * s, 0.048 * s, segs=6)
        b.cyl(shirt_mk, (cx + 0.20 * s, cy, z0 + 1.40 * s), (cx + 0.26 * s, cy, z0 + 0.92 * s), 0.055 * s, 0.048 * s, segs=6)
    else:
        # arm raised (pointing at the wheel)
        b.cyl(shirt_mk, (cx - 0.20 * s, cy, z0 + 1.40 * s), (cx - 0.30 * s, cy, z0 + 0.92 * s), 0.055 * s, 0.048 * s, segs=6)
        b.cyl(shirt_mk, (cx + 0.20 * s, cy, z0 + 1.40 * s), (cx + 0.34 * s, cy, z0 + 1.78 * s), 0.055 * s, 0.046 * s, segs=6)
        b.ellipsoid(skin_mk, (cx + 0.36 * s, cy, z0 + 1.84 * s), (0.055 * s, 0.055 * s, 0.06 * s), segs=7, rings=5)


def _build_fairground():
    M = S["mats"]
    # ground plane
    bpy.ops.mesh.primitive_plane_add(size=2400.0, location=(0.0, 0.0, 0.0))
    g = bpy.context.object
    g.name = "fair_ground_plane"
    g.data.name = "fair_ground_plane"
    g.data.materials.append(M["fair_ground"])

    b = CP._Builder()
    # far hills (dark silhouettes on the horizon)
    for (ang, rad, hx, hy, hz) in ((0.2, 260, 130, 90, 16), (1.1, 300, 150, 110, 22), (2.0, 280, 140, 100, 14),
                                   (2.9, 280, 150, 100, 18), (3.8, 300, 160, 110, 20), (4.7, 270, 130, 95, 13),
                                   (5.5, 250, 120, 85, 11), (5.9, 240, 100, 70, 9)):
        cx, cy = math.cos(ang) * rad, math.sin(ang) * rad
        b.ellipsoid("fair_hill", (cx, cy, -hz * 0.25), (hx, hy, hz), segs=16, rings=5)
    # tents (behind / beside the wheel; cameras sit on the -Y side)
    _tent(b, -2.0, 18.5, 5.2, 2.5, 3.4, "park_coral", "park_white")
    _tent(b, 16.5, 11.0, 4.0, 2.2, 2.9, "park_sky", "park_white")
    _tent(b, -17.5, 10.0, 4.3, 2.3, 3.1, "park_gold", "park_coral")
    _tent(b, 24.0, 19.0, 4.6, 2.3, 3.2, "park_mint", "park_white")
    _tent(b, -25.0, 18.0, 4.8, 2.4, 3.2, "park_pink", "park_white")
    # stalls closer in, on both sides
    _stall(b, -11.5, 4.2, 3.6, 2.2, 2.5, "park_coral", "park_white")
    _stall(b, 11.8, 4.6, 3.6, 2.2, 2.5, "park_gold", "fair_plum")
    _stall(b, 9.6, 12.0, 3.2, 2.0, 2.4, "park_mint", "park_white")
    _stall(b, -9.8, 11.6, 3.2, 2.0, 2.4, "park_sky", "park_white")
    # trees around the rim of the maidan
    for (cx, cy, h, r, mk) in ((-22, 3, 7.5, 2.8, "park_leaf"), (22, 1, 8.0, 3.0, "park_leaf2"),
                               (-14, 16, 6.8, 2.6, "park_leaf2"), (13, 20, 7.2, 2.8, "park_leaf"),
                               (-30, 22, 8.5, 3.4, "park_leaf"), (31, 24, 9.0, 3.6, "park_leaf2"),
                               (-5, 27, 7.8, 3.0, "park_leaf"), (8, 29, 8.2, 3.2, "park_leaf2"),
                               (-35, 8, 8.0, 3.2, "park_leaf2"), (36, 10, 8.4, 3.4, "park_leaf")):
        _tree(b, cx, cy, h, r, mk)
    # lamp posts around the wheel
    for (cx, cy, dx, dy) in ((-9.5, -3.5, 0.6, 0.35), (9.5, -3.5, -0.6, 0.35), (-12.5, 4.5, 0.6, -0.3),
                             (12.5, 4.5, -0.6, -0.3), (-8.0, 9.5, 0.4, -0.5), (8.0, 9.5, -0.4, -0.5)):
        _lamp_post(b, cx, cy, 5.4, (dx, dy), 0.9)
    # bulb strings behind the wheel
    _bulb_string(b, (-12.5, 4.5, 5.0), (-8.0, 9.5, 5.0), 0.9, n=8)
    _bulb_string(b, (-8.0, 9.5, 5.0), (8.0, 9.5, 5.0), 1.3, n=24)
    _bulb_string(b, (8.0, 9.5, 5.0), (12.5, 4.5, 5.0), 0.9, n=8)
    # fair-goers watching (static, outside the wheel footprint)
    goers = [(-6.6, -5.2, 0, "fair_shirt_0", "fair_skin_a", 0.98, 0),
             (-5.4, -5.9, 0, "fair_shirt_3", "fair_skin_b", 0.92, 1),
             (5.9, -5.4, 0, "fair_shirt_1", "fair_skin_c", 1.0, 0),
             (6.8, -4.6, 0, "fair_shirt_5", "fair_skin_a", 0.9, 0),
             (-7.6, 2.4, 0, "fair_shirt_2", "fair_skin_b", 0.96, 1),
             (7.8, 2.8, 0, "fair_shirt_4", "fair_skin_c", 0.94, 0),
             (-4.8, 6.6, 0, "fair_shirt_1", "fair_skin_a", 0.92, 0),
             (5.2, 6.8, 0, "fair_shirt_3", "fair_skin_b", 0.98, 0),
             (0.6, -7.2, 0, "fair_shirt_0", "fair_skin_c", 0.9, 1)]
    for (cx, cy, f, mk, sk, sc, pose) in goers:
        _stander(b, cx, cy, f, mk, sk, sc, pose)
    # base pad under the wheel
    b.box("fair_wood_dark", (8.8, 4.4, 0.10), (0.0, 0.0, 0.05))
    b.box("park_wood", (9.0, 0.30, 0.16), (0.0, -2.2, 0.08))
    b.box("park_wood", (9.0, 0.30, 0.16), (0.0, 2.2, 0.08))
    fg = b.to_obj("fair_dressing", smooth_angle=55.0)
    S["fair_dressing"] = fg

    # two warm point lamps just in front of the wheel
    for nm, loc, energy in (("fair_lamp_l", (-8.5, -4.0, 4.6), 700.0), ("fair_lamp_r", (8.5, -4.0, 4.6), 700.0)):
        li = bpy.data.lights.new(nm, "POINT")
        li.energy = energy
        li.color = (1.0, 0.66, 0.38)
        li.shadow_soft_size = 0.35
        ob = bpy.data.objects.new(nm, li)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = loc
        S["objs"][nm] = ob


# ---------------------------------------------------------------------------
# static wheel frame
# ---------------------------------------------------------------------------
def _build_frame():
    b = CP._Builder()
    for sy in (L.LEG_Y, -L.LEG_Y):
        for sx in (-1.0, 1.0):
            foot = Vector((sx * L.LEG_HALF, sy, 0.12))
            top = Vector((0.0, sy, L.HUB_Z))
            b.cyl("fair_legs", tuple(foot), tuple(top), 0.15, 0.10, segs=12)
            b.box("fair_legs", (0.72, 0.52, 0.20), (foot.x, sy, 0.10))
            # tie beam at z = 2.3 between the two legs of this plane
            zt = 2.3
            xt = L.LEG_HALF * (1.0 - zt / L.HUB_Z)
            if sx < 0:
                b.cyl("fair_legs", (-xt, sy, zt), (xt, sy, zt), 0.075, 0.075, segs=8)
        # bearing block at the hub on this plane
        b.box("fair_legs", (0.70, 0.36, 0.70), (0.0, sy, L.HUB_Z))
    # cross braces between the two leg planes (left / right side)
    for sx in (-1.0, 1.0):
        zt = 2.3
        xt = sx * L.LEG_HALF * (1.0 - zt / L.HUB_Z)
        b.cyl("fair_legs", (xt, -L.LEG_Y, zt), (xt, L.LEG_Y, zt), 0.06, 0.06, segs=8)
    # axle through the legs
    b.cyl("fair_steel", (0.0, -L.AXLE_HALF, L.HUB_Z), (0.0, L.AXLE_HALF, L.HUB_Z), 0.17, 0.17, segs=18)
    ob = b.to_obj("fair_frame", smooth_angle=50.0)
    S["fair_frame"] = ob
    return ob


# ---------------------------------------------------------------------------
# rotating wheel
# ---------------------------------------------------------------------------
def _build_wheel():
    M = S["mats"]
    root = _new_empty("fair_wheel", None, (0.0, 0.0, L.HUB_Z))
    S["fair_wheel_root"] = root
    wb = CP._Builder()

    # rims + inner rings as closed curves (wheel-local coordinates)
    for sy in (L.RIM_Y, -L.RIM_Y):
        n = 88
        pts = [(L.R * math.cos(TAU * i / n), sy, L.R * math.sin(TAU * i / n)) for i in range(n)]
        ring = _ring_curve("fair_rim", pts, M["fair_cream"], 0.105)
        ring.parent = root
        pi = [(L.INNER_RING * math.cos(TAU * i / n), sy * 0.80, L.INNER_RING * math.sin(TAU * i / n)) for i in range(n)]
        ring2 = _ring_curve("fair_inner_ring", pi, M["fair_red"], 0.055)
        ring2.parent = root
        # spokes on this side
        for k in range(L.N_CHAIRS):
            a = TAU * k / L.N_CHAIRS
            ca, sa = math.cos(a), math.sin(a)
            wb.cyl("fair_cream", (0.44 * ca, sy, 0.44 * sa), ((L.R - 0.08) * ca, sy, (L.R - 0.08) * sa),
                   0.055, 0.042, segs=8, caps=False)
            # small strut to the inner ring between spokes (decorative X look skipped)
    # cross rods at the chair pivots (rim radius) and inner ring
    for k in range(L.N_CHAIRS):
        a = TAU * k / L.N_CHAIRS
        ca, sa = math.cos(a), math.sin(a)
        wb.cyl("fair_red", ((L.R - 0.02) * ca, -L.RIM_Y, (L.R - 0.02) * sa),
               ((L.R - 0.02) * ca, L.RIM_Y, (L.R - 0.02) * sa), 0.045, 0.045, segs=8)
        if k % 2 == 0:
            wb.cyl("fair_red", (L.INNER_RING * ca, -L.RIM_Y * 0.80, L.INNER_RING * sa),
                   (L.INNER_RING * ca, L.RIM_Y * 0.80, L.INNER_RING * sa), 0.035, 0.035, segs=8)
    # the operator's central spoke along local +X (he rides / grips this one)
    wb.cyl("fair_red", (0.44, 0.0, 0.0), (L.R - 0.12, 0.0, 0.0), 0.075, 0.058, segs=12)
    # gold hub drum
    wb.cyl("fair_gold", (0.0, -0.95, 0.0), (0.0, 0.95, 0.0), 0.46, 0.46, segs=22)
    wb.cyl("fair_cream", (0.0, -1.02, 0.0), (0.0, -0.90, 0.0), 0.56, 0.56, segs=22)
    wb.cyl("fair_cream", (0.0, 0.90, 0.0), (0.0, 1.02, 0.0), 0.56, 0.56, segs=22)
    # gold arch ornament over the top connecting the two rims
    prev = None
    for i in range(15):
        t = i / 14.0
        y = L.RIM_Y + (-2.0 * L.RIM_Y) * t
        z = L.R + 0.85 * math.sin(math.pi * t) + 0.05
        p = (0.0, y, z)
        if prev is not None:
            wb.cyl("fair_gold", prev, p, 0.055, 0.055, segs=8)
        prev = p
    wb.ellipsoid("fair_gold", (0.0, 0.0, L.R + 0.98), (0.17, 0.17, 0.20), segs=12, rings=7)
    wheel = wb.to_obj("fair_wheel_mesh", smooth_angle=50.0)
    wheel.parent = root
    S["fair_wheel_mesh"] = wheel

    # sliding tread on the operator spoke (child of the wheel; moved along local X each frame)
    tb = CP._Builder()
    tb.cyl("fair_tread_mk", (0.0, -0.31, 0.0), (0.0, 0.31, 0.0), 0.07, 0.07, segs=10)
    tb.box("fair_tread_mk", (1.30, 0.46, 0.055), (0.0, 0.0, 0.050))
    tb.box("fair_tread_mk", (1.30, 0.05, 0.13), (0.0, -0.235, 0.06))
    tb.box("fair_tread_mk", (1.30, 0.05, 0.13), (0.0, 0.235, 0.06))
    tread = tb.to_obj("fair_tread", smooth_angle=40.0)
    tread.parent = root
    tread.location = (L.R0, 0.0, 0.0)
    S["fair_tread"] = tread
    return root


# ---------------------------------------------------------------------------
# chairs + riders
# ---------------------------------------------------------------------------
CHAIR_FLOOR = -L.CHAIR_HANG          # -1.45
SEAT_H = 0.47
SEAT_Z = CHAIR_FLOOR + SEAT_H        # -0.98


def _chair_mesh(k):
    b = CP._Builder()
    # hanger links from the pivot down to the cage roof
    for sy in (-0.26, 0.26):
        b.box("fair_cream", (0.07, 0.055, 0.42), (0.0, sy, -0.21))
    b.cyl("fair_cream", (0.0, -0.30, -0.40), (0.0, 0.30, -0.40), 0.035, 0.035, segs=7)
    # corner posts
    for sx in (-0.47, 0.47):
        for sy in (-0.33, 0.33):
            b.box("fair_cream", (0.065, 0.065, 0.93), (sx, sy, CHAIR_FLOOR + 0.50))
    # floor + roof
    b.box("fair_plum_dark", (1.00, 0.70, 0.06), (0.0, 0.0, CHAIR_FLOOR + 0.03))
    b.box("fair_red", (1.08, 0.78, 0.07), (0.0, 0.0, CHAIR_FLOOR + 0.98))
    b.box("fair_gold", (1.14, 0.84, 0.035), (0.0, 0.0, CHAIR_FLOOR + 1.035))
    # back panel (-X side) and lower side panels (y = +-0.33)
    b.box("fair_plum", (0.05, 0.68, 0.88), (-0.50, 0.0, CHAIR_FLOOR + 0.50))
    for sy in (-0.34, 0.34):
        b.box("fair_plum", (0.92, 0.045, 0.55), (0.0, sy, CHAIR_FLOOR + 0.33))
        b.box("fair_gold", (0.96, 0.055, 0.045), (0.0, sy, CHAIR_FLOOR + 0.62))
    # bench + backrest cushion
    b.box("fair_plum_dark", (0.46, 0.66, 0.07), (-0.14, 0.0, SEAT_Z - 0.035))
    b.box("fair_plum_dark", (0.06, 0.66, 0.42), (-0.44, 0.0, SEAT_Z + 0.24))
    # front safety bar (the "holding" riders grip this)
    b.cyl("fair_gold", (0.40, -0.32, CHAIR_FLOOR + 0.60), (0.40, 0.32, CHAIR_FLOOR + 0.60), 0.032, 0.032, segs=8)
    for sy in (-0.31, 0.31):
        b.cyl("fair_gold", (0.40, sy, CHAIR_FLOOR + 0.06), (0.40, sy, CHAIR_FLOOR + 0.60), 0.026, 0.026, segs=6)
    # side grab rails (upper)
    for sy in (-0.335, 0.335):
        b.cyl("fair_cream", (-0.30, sy, CHAIR_FLOOR + 0.86), (0.42, sy, CHAIR_FLOOR + 0.86), 0.028, 0.028, segs=6)
    return b


def _seat_rider(b, y0, shirt_mk, skin_mk, trousers_mk, pose):
    """Seated rider in chair-local coordinates (seat top at SEAT_Z, facing +X)."""
    zs = SEAT_Z
    lean = 0.0 if pose == 0 else 0.06
    # legs (thigh horizontal forward, shin down)
    for sy in (y0 - 0.115, y0 + 0.115):
        b.cyl(trousers_mk, (-0.10, sy, zs + 0.10), (0.24, sy, zs + 0.10), 0.085, 0.072, segs=8)
        b.cyl(trousers_mk, (0.24, sy, zs + 0.08), (0.27, sy, CHAIR_FLOOR + 0.06), 0.068, 0.060, segs=8)
        b.box("fair_hair", (0.20, 0.10, 0.07), (0.31, sy, CHAIR_FLOOR + 0.045))
    # torso
    tx = -0.14 - lean
    b.box(shirt_mk, (0.27, 0.34, 0.50), (tx, y0, zs + 0.32))
    # neck + head
    b.cyl(skin_mk, (tx + 0.01, y0, zs + 0.56), (tx + 0.02, y0, zs + 0.63), 0.055, 0.055, segs=7)
    hx = tx + 0.04 + lean * 0.8
    b.ellipsoid(skin_mk, (hx, y0, zs + 0.76), (0.115, 0.105, 0.13), segs=10, rings=7)
    b.ellipsoid("fair_hair", (hx - 0.025, y0, zs + 0.82), (0.12, 0.11, 0.095), segs=10, rings=6)
    # arms
    for sy, sgn in ((y0 - 0.17, -1.0), (y0 + 0.17, 1.0)):
        sh = (tx + 0.0, sy, zs + 0.52)
        if pose == 0:
            el = (tx + 0.16, sy + sgn * 0.06, zs + 0.34)
            hd = (0.38, sy + sgn * 0.02, CHAIR_FLOOR + 0.62)
        else:
            el = (tx + 0.12, sy + sgn * 0.10, zs + 0.30)
            hd = (0.36, sy + sgn * 0.06, CHAIR_FLOOR + 0.60)
        b.cyl(shirt_mk, sh, el, 0.055, 0.048, segs=7)
        b.cyl(skin_mk, el, hd, 0.045, 0.040, segs=7)
        b.ellipsoid(skin_mk, hd, (0.05, 0.045, 0.05), segs=7, rings=5)


def _build_chairs():
    root = S["fair_wheel_root"]
    chairs = []
    for k in range(L.N_CHAIRS):
        a = TAU * k / L.N_CHAIRS
        piv = (L.R * math.cos(a), 0.0, L.R * math.sin(a))
        empty = _new_empty("fair_chair_%02d" % k, root, piv)
        cb = _chair_mesh(k)
        # two riders (different palettes per chair)
        _seat_rider(cb, -0.165, SHIRT_MKS[k % len(SHIRT_MKS)], SKIN_MKS[k % 3],
                    "fair_trousers" if k % 2 == 0 else "fair_trousers2", 0 if k % 3 != 1 else 1)
        _seat_rider(cb, 0.165, SHIRT_MKS[(k + 3) % len(SHIRT_MKS)], SKIN_MKS[(k + 1) % 3],
                    "fair_trousers2" if k % 2 == 0 else "fair_trousers", 1 if k % 2 == 0 else 0)
        mesh = cb.to_obj("fair_chair_mesh_%02d" % k, smooth_angle=50.0)
        mesh.parent = empty
        chairs.append(empty)
    S["fair_chairs"] = chairs
    return chairs

# ---------------------------------------------------------------------------
# operator mannequin: a climber stretched along the spoke, rigid in the wheel frame
# (root local frame: +X outward along the spoke, +Y axle, +Z = wheel-local z above the
# spoke; feet on the tread at the root, hands gripping the spoke 1.05 m toward the hub)
# ---------------------------------------------------------------------------
OP_ROOT_Z = 0.055


def _build_operator():
    top, bottom, skin = "fair_op_top", "fair_op_bottom", "fair_skin_b"
    root = _new_empty("fair_op_root", S["fair_wheel_root"], (L.R0, 0.0, OP_ROOT_Z))

    # one mesh for all the rigid parts in root-local coordinates
    b = CP._Builder()
    # feet on the tread
    b.box("fair_hair", (0.24, 0.11, 0.085), (0.10, 0.13, 0.0))
    b.box("fair_hair", (0.24, 0.11, 0.085), (-0.06, -0.13, 0.0))
    # shins + thighs
    for sy, fx in ((0.13, 0.06), (-0.13, -0.10)):
        b.cyl(bottom, (fx, sy, 0.03), (-0.38, sy, 0.19), 0.068, 0.078, segs=9)
        b.ellipsoid(bottom, (-0.38, sy, 0.19), (0.085, 0.085, 0.085), segs=9, rings=6)
        b.cyl(bottom, (-0.38, sy, 0.19), (-0.82, sy * 0.8, 0.18), 0.088, 0.095, segs=9)
    # pelvis
    b.box(bottom, (0.28, 0.36, 0.24), (-0.88, 0.0, 0.18))
    # torso + shoulders
    b.box(top, (0.54, 0.40, 0.27), (-1.16, 0.0, 0.215))
    b.box(top, (0.14, 0.52, 0.25), (-1.40, 0.0, 0.225))
    # neck + head + hair
    b.cyl(skin, (-1.46, 0.0, 0.23), (-1.54, 0.0, 0.25), 0.056, 0.056, segs=8)
    b.ellipsoid(skin, (-1.64, 0.0, 0.28), (0.13, 0.115, 0.135), segs=12, rings=8)
    b.ellipsoid("fair_hair", (-1.67, 0.0, 0.345), (0.128, 0.118, 0.095), segs=12, rings=6)
    # arms: shoulders -> elbows (slightly raised) -> hands gripping the spoke
    for sy in (0.22, -0.22):
        b.ellipsoid(top, (-1.40, sy, 0.21), (0.085, 0.085, 0.085), segs=9, rings=6)
        b.cyl(top, (-1.40, sy, 0.21), (-1.27, sy * 1.18, 0.075), 0.062, 0.055, segs=9)
        b.ellipsoid(skin, (-1.27, sy * 1.18, 0.075), (0.058, 0.058, 0.058), segs=9, rings=6)
        b.cyl(skin, (-1.27, sy * 1.18, 0.075), (-1.04, sy * 0.45, 0.085), 0.052, 0.046, segs=9)
        b.ellipsoid(skin, (-1.02, sy * 0.42, 0.085), (0.065, 0.055, 0.055), segs=9, rings=6)
    body = b.to_obj("fair_op_body", smooth_angle=50.0)
    body.parent = root
    S["fair_op"] = {"root": root, "body": body}
    return S["fair_op"]


# ---------------------------------------------------------------------------
# build everything
# ---------------------------------------------------------------------------
def build_fair():
    ensure_mats()
    _build_fairground()
    _build_frame()
    _build_wheel()
    _build_chairs()
    _build_operator()
    return S
