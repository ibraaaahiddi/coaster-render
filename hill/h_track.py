"""Film #5 sets: the lift-hill coaster layout in the brakes/coaster world.

Everything here is new geometry in the hill-local frame of h_common.py, placed with
E = Translation((LX, LY, LZ)) (world = E @ local):
  * rails, cream spine, ties, teal columns, chain trough: the full out-and-back profile
    (lift hill 30 m -> hill 2 21 m -> hill 3 14 m -> brake run)
  * a long mown-lawn islet under the layout so the supports stand on ground, not the lagoon
  * emissive FX: the red ghost hill 2 (a morphing tube: 30 m ghost <-> real 21 m hill) and
    the gold staircase trace over the summits (S6-S8, TRACE_SEG segments)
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

import h_common as H  # noqa: E402
import c_common as C  # noqa: E402
from c_materials import _make_fx  # noqa: E402
import c_track as CT  # noqa: E402

S = C.S
GHOST_N = 120                 # rings along the ghost hill
GHOST_K = 12                  # sides per ring
GHOST_R = 0.26                # tube radius
TRACE_R = 0.30                # gold staircase tube radius


def E_frame():
    return Matrix.Translation((H.LX, H.LY, H.LZ))


def car_frame(s):
    """Hill-local track frame at arc length s: Translation((0,y,h)) @ Rotation(theta, X)."""
    y, h, th = H.real_at(s)
    return Matrix.Translation((0.0, y, h)) @ Matrix.Rotation(th, 4, "X")


def ghost_frame(sg):
    """Car frame on the ghost hill at ghost arc length sg (behind P1: the real profile)."""
    if sg < 0.0:
        return car_frame(H.S_P1 + sg)
    y, h, th = H.ghost_at(sg)
    return Matrix.Translation((0.0, y, h)) @ Matrix.Rotation(th, 4, "X")


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def _lawn_mat():
    """Mown-lawn material for the hill islet: two-tone noise patches + fine grass bump."""
    m = bpy.data.materials.get("h_lawn")
    if m is not None:
        return m
    m = bpy.data.materials.new("h_lawn")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.16
    nz.inputs["Detail"].default_value = 5.0
    nz.inputs["Roughness"].default_value = 0.62
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e0, e1 = ramp.color_ramp.elements[0], ramp.color_ramp.elements[1]
    e0.position = 0.36
    e0.color = (C.srgb("#31602d")[0], C.srgb("#31602d")[1], C.srgb("#31602d")[2], 1.0)
    e1.position = 0.68
    e1.color = (C.srgb("#568a3c")[0], C.srgb("#568a3c")[1], C.srgb("#568a3c")[2], 1.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.94
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    except Exception:  # noqa: BLE001
        pass
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 2.4
    nz2.inputs["Detail"].default_value = 3.0
    nz2.inputs["Roughness"].default_value = 0.6
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.22
    bp.inputs["Distance"].default_value = 0.06
    nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    nt.links.new(nz2.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def ensure_mats():
    S["mats"]["h_lawn"] = _lawn_mat()
    _make_fx("h_ghost", "#ff4433", 0.0)
    _make_fx("h_trace", "#ffc63a", 0.0)


# ---------------------------------------------------------------------------
# track
# ---------------------------------------------------------------------------
def _rail_pt(side, s):
    y, h, th = H.real_at(s)
    return Vector((side * C.GAUGE_HALF, y - math.sin(th) * C.RAIL_CZ, h + math.cos(th) * C.RAIL_CZ))


def _build_rails(E, grp, M):
    n = int(H.TOT / 0.5)
    for side, nm in ((1, "right"), (-1, "left")):
        pts = [E @ _rail_pt(side, H.TOT * i / float(n)) for i in range(n + 1)]
        grp.append(CT._rail_curve_open("hill_rail_" + nm, pts, M["rail"], C.RAIL_R))


def _loft(name, rings, mat, smooth_angle, cyclic):
    k = len(rings[0])
    n = len(rings)
    verts = [tuple(p) for ring in rings for p in ring]
    faces = []
    for i in range(n if cyclic else n - 1):
        j = (i + 1) % n
        for a in range(k):
            b = (a + 1) % k
            faces.append((i * k + a, i * k + b, j * k + b, j * k + a))
    return CT.mesh_obj(name, verts, faces, mat, smooth_angle=smooth_angle)


def _build_spine(E, grp, M):
    w, zt, zb, c = C.SPINE_HALF, C.SPINE_Z1, C.SPINE_Z0, 0.045
    prof = [(w, zt - c), (w - c, zt), (-w + c, zt), (-w, zt - c),
            (-w, zb + c), (-w + c, zb), (w - c, zb), (w, zb + c)]
    rings = []
    n = int(H.TOT / 0.75)
    for i in range(n + 1):
        s = H.TOT * i / float(n)
        Mx = E @ car_frame(s)
        rings.append([tuple(Mx @ Vector((x, 0.0, z))) for x, z in prof])
    grp.append(_loft("hill_spine", rings, M["spine"], 35.0, False))


def _add_tie(verts, faces, Mx):
    CT.add_box(verts, faces, Mx, (1.46, 0.115, 0.095), center=(0.0, 0.0, -0.505))
    for side in (1, -1):
        p1 = Vector((side * 0.512, 0.0, -0.085))
        p2 = Vector((side * 0.262, 0.0, -0.438))
        d = p2 - p1
        ln = d.length
        zax = d.normalized()
        yax = Vector((0.0, 1.0, 0.0))
        xax = yax.cross(zax).normalized()
        mid = (p1 + p2) * 0.5
        Lm = Matrix(((xax.x, yax.x, zax.x, mid.x),
                     (xax.y, yax.y, zax.y, mid.y),
                     (xax.z, yax.z, zax.z, mid.z),
                     (0, 0, 0, 1)))
        CT.add_box(verts, faces, Mx @ Lm, (0.085, 0.105, ln))


def _build_ties(E, grp, M):
    verts, faces = [], []
    s = 0.6
    while s < H.TOT - 0.4:
        _add_tie(verts, faces, E @ car_frame(s))
        s += 1.24
    ob = CT.mesh_obj("hill_ties", verts, faces, M["spine"], recalc_normals=True)
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.016
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(ob)


def _column(verts, faces, Mx, top, bot, r_top=0.16, r_bot=0.22, saddle=True):
    CT.add_cyl(verts, faces, bot, top, r_bot, r_top, segs=24)
    if saddle:
        CT.add_box(verts, faces, Mx, (0.84, 0.48, 0.18), center=(0.0, 0.0, -0.70))
        CT.add_box(verts, faces, Mx, (1.36, 0.16, 0.10), center=(0.0, 0.0, -0.79))


def _build_columns(E, grp, M):
    verts, faces = [], []
    s = 2.6
    while s < H.TOT - 1.0:
        Mx = E @ car_frame(s)
        top = Mx @ Vector((0.0, 0.0, -0.74))
        bot = Vector((top.x, top.y, H.GROUND_Z))
        _column(verts, faces, Mx, top, bot)
        s += 6.2
    ob = CT.mesh_obj("hill_columns", verts, faces, M["teal"])
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.02
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(ob)


def _build_chain(E, grp, M):
    """Chain trough between the rails along the lift (flat run + curve + lift hill)."""
    pts = []
    s = 0.4
    while s <= H.S_LIFT_TOP + 0.6:
        y, h, th = H.real_at(s)
        pts.append(E @ Vector((0.0, y - math.sin(th) * (-0.30), h + math.cos(th) * (-0.30))))
        s += 0.5
    grp.append(CT._rail_curve_open("hill_chain", pts, M["graphite"], 0.085))


def _build_islet(E, grp, M):
    """Low mown-lawn island under the whole layout so the supports stand on ground."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=72, ring_count=20, radius=1.0,
                                         location=(H.LX, H.LY + H.ISLET_CY, H.ISLET_Z0))
    ob = bpy.context.object
    ob.name = "hill_islet"
    ob.scale = (H.ISLET_RX, H.ISLET_RY, H.ISLET_RZ)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ob.data.materials.append(M["h_lawn"])
    ob.data.shade_smooth()
    grp.append(ob)
    return ob


# ---------------------------------------------------------------------------
# emissive FX
# ---------------------------------------------------------------------------
def _build_ghost(E, grp, M):
    """Ghost hill 2 as a morphing tube: m = 1 the 30 m red ghost, m = 0 the real 21 m hill.
    Ring frame: x (lateral) and N = (0, -ty, th) in the y-h plane.  update_ghost(m) rewrites
    the vertex coordinates (called from h_scene.apply_frame)."""
    us = [i / float(GHOST_N) for i in range(GHOST_N + 1)]
    verts = [(0.0, 0.0, 0.0)] * ((GHOST_N + 1) * GHOST_K)
    faces = []
    for i in range(GHOST_N):
        for a in range(GHOST_K):
            b = (a + 1) % GHOST_K
            faces.append((i * GHOST_K + a, i * GHOST_K + b, (i + 1) * GHOST_K + b, (i + 1) * GHOST_K + a))
    ob = CT.mesh_obj("h_ghost", verts, faces, M["h_ghost"], smooth_angle=60.0)
    ob.hide_render = True
    grp.append(ob)
    S["h_ghost"] = {"ob": ob, "us": us, "eo": E}
    S["h_ghost_norms"] = _ghost_frames(us)
    update_ghost(1.0)


def _ghost_frames(us):
    """Per-station (centre y, centre h, normal (ny, nh)) on the raised ghost curve."""
    out = []
    for u in us:
        y, h, th = H.ghost_at(u * H.GL)
        out.append((y, h, -math.sin(th), math.cos(th)))
    return out


def update_ghost(m):
    data = S.get("h_ghost")
    if data is None:
        return
    ob = data["ob"]
    me = ob.data
    E = data["eo"]
    us = data["us"]
    norms = S["h_ghost_norms"]
    lut = [(2.0 * math.pi * a) / GHOST_K for a in range(GHOST_K)]
    co = []
    for i, u in enumerate(us):
        y, h = H.ghost_profile_point(u, m)
        _, _, ny, nh = norms[i]
        wy = H.LY + y
        wh = H.LZ + h
        for ang in lut:
            ca, sa = math.cos(ang), math.sin(ang)
            co.append(H.LX + GHOST_R * ca)
            co.append(wy + GHOST_R * sa * ny)
            co.append(wh + GHOST_R * sa * nh)
    me.vertices.foreach_set("co", co)
    me.update()


def _build_trace(E, grp, M):
    segs = []
    n = H.TRACE_SEG
    for k in range(n):
        u0 = k / float(n)
        u1 = min(1.0, (k + 1) / float(n) + 0.35 / H.STAIR_LEN)
        pts = [E @ Vector((0.0, y, h)) for (y, h) in H.stair_pts(u0, u1)]
        ob = CT._rail_curve_open("h_trace_%03d" % k, pts, M["h_trace"], TRACE_R)
        ob.hide_render = True
        grp.append(ob)
        segs.append(ob)
    S["h_trace"] = segs


def build_hill_set():
    ensure_mats()
    E = E_frame()
    S["h_E"] = E
    grp = S.setdefault("groups", {}).setdefault("hill", [])
    M = S["mats"]
    _build_rails(E, grp, M)
    _build_spine(E, grp, M)
    _build_ties(E, grp, M)
    _build_columns(E, grp, M)
    _build_chain(E, grp, M)
    _build_islet(E, grp, M)
    _build_ghost(E, grp, M)
    _build_trace(E, grp, M)
    return E
