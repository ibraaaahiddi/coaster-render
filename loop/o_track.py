"""Film #4 sets: the teardrop-loop track in the brakes/coaster world.

Everything here is new geometry in the loop-local frame of o_common.py, placed with
E = Translation((LX, LY, LZ)) (world = E @ local):
  * rails, cream spine, ties, teal columns: the closed loop (psi 0..2*pi) + the level
    approach (y -48..0) and exit (y 0..+34) straights tangent to it at the base
  * a flat lawn islet under the loop so the supports stand on ground, not the lagoon
  * emissive FX: the dashed perfect-circle ghost (S4/S7), the 110-segment gold teardrop
    trace (S7/S8) and the bottom / top glow arcs (red, blue, gold)
"""
import math

import bpy
from mathutils import Matrix, Vector

import o_common as O
from o_common import C, S
import c_track as CT
from c_materials import _make_fx

TAU = 2.0 * math.pi
_DPSI = TAU / O.LOOP_N
_UP = Vector((0.0, 0.0, 1.0))
# gold trace: a halo that hugs the outside of the loop (0.95 m out along the loop's
# outward normal, 0.70 m toward the S7 camera side) so it reads as a clean outline
# around the teardrop instead of hiding under the cream spine
TRACE_D = 0.95
TRACE_X = 0.70


def _trace_pt(psi):
    return _loop_rail_pt(psi, 0.0) + Vector((TRACE_X, TRACE_D * math.sin(psi), -TRACE_D * math.cos(psi)))


def E_frame():
    return Matrix.Translation((O.LX, O.LY, O.LZ))


def car_frame(s):
    """Loop-local track frame at arc length s: Translation((0,u,v)) @ Rotation(psi, X)."""
    u, v, psi = O.ride_at(s)
    return Matrix.Translation((0.0, u, v)) @ Matrix.Rotation(psi, 4, "X")


def _uv(psi):
    return O.loop_uv(psi % TAU)


def _loop_rail_pt(psi, side):
    u, v = _uv(psi)
    return Vector((side * C.GAUGE_HALF, u - math.sin(psi) * C.RAIL_CZ, v + math.cos(psi) * C.RAIL_CZ))


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def _lawn_mat():
    """Mown-lawn material for the loop islet: two-tone noise patches + fine grass bump."""
    import c_common as C0
    m = bpy.data.materials.get("o_lawn")
    if m is not None:
        return m
    m = bpy.data.materials.new("o_lawn")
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
    e0.color = (C0.srgb("#31602d")[0], C0.srgb("#31602d")[1], C0.srgb("#31602d")[2], 1.0)
    e1.position = 0.68
    e1.color = (C0.srgb("#568a3c")[0], C0.srgb("#568a3c")[1], C0.srgb("#568a3c")[2], 1.0)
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
    S["mats"]["o_lawn"] = _lawn_mat()
    _make_fx("o_ghost", "#e8f1ff", 0.0)
    _make_fx("o_glow_red", "#ff3030", 0.0)
    _make_fx("o_glow_blue", "#3fa4ff", 0.0)
    _make_fx("o_glow_gold", "#ffc63a", 0.0)
    _make_fx("o_trace", "#ffc63a", 0.0)
    _make_fx("o_trace_core", "#fff3d0", 0.0)


# ---------------------------------------------------------------------------
# track
# ---------------------------------------------------------------------------
def _build_rails(E, grp, M):
    for side, nm in ((1, "right"), (-1, "left")):
        pts = [E @ _loop_rail_pt(i * _DPSI, side) for i in range(0, O.LOOP_N, 4)]
        grp.append(CT._rail_curve("loop_rail_" + nm, pts, M["rail"], C.RAIL_R))
        pts = []
        y = -O.APPROACH_LEN
        while y <= O.EXIT_LEN + 1e-6:
            pts.append(E @ Vector((side * C.GAUGE_HALF, y, C.RAIL_CZ)))
            y += 0.5
        grp.append(CT._rail_curve_open("loop_straight_" + nm, pts, M["rail"], C.RAIL_R))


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
    for i in range(0, O.LOOP_N, 3):
        Mx = E @ car_frame(O.LOOP_S[i])
        rings.append([tuple(Mx @ Vector((x, 0.0, z))) for x, z in prof])
    grp.append(_loft("loop_spine", rings, M["spine"], 35.0, True))

    rings = []
    y = -O.APPROACH_LEN
    while y <= O.EXIT_LEN + 1e-6:
        Mx = E @ Matrix.Translation((0.0, y, 0.0))
        rings.append([tuple(Mx @ Vector((x, 0.0, z))) for x, z in prof])
        y += 1.5
    grp.append(_loft("loop_straight_spine", rings, M["spine"], 35.0, False))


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
    while s < O.LOOP_LEN - 0.4:
        _add_tie(verts, faces, E @ car_frame(s))
        s += 1.24
    y = -O.APPROACH_LEN + 0.5
    while y <= O.EXIT_LEN + 1e-6:
        if abs(y) > 0.35:
            _add_tie(verts, faces, E @ Matrix.Translation((0.0, y, 0.0)))
        y += 1.24
    ob = CT.mesh_obj("loop_ties", verts, faces, M["spine"], recalc_normals=True)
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
    zb = O.GROUND_Z - O.LZ                      # loop-local z of the column feet
    # level straights
    y = -44.6
    while y < O.EXIT_LEN - 1.0:
        if abs(y) > 2.5:
            Mx = E @ Matrix.Translation((0.0, y, 0.0))
            _column(verts, faces, Mx, Mx @ Vector((0.0, 0.0, -0.74)), E @ Vector((0.0, y, zb)))
        y += 6.2
    # loop flanks (never inside the loop opening in the side view)
    for deg in (16.0, 36.0, 56.0, 304.0, 324.0, 344.0):
        psi = math.radians(deg)
        s = O.loop_s(psi)
        Mx = E @ car_frame(s)
        top = Mx @ Vector((0.0, 0.0, -0.70))
        bot = Vector((top.x, top.y, O.GROUND_Z))
        _column(verts, faces, Mx, top, bot)
    ob = CT.mesh_obj("loop_columns", verts, faces, M["teal"])
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.02
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(ob)


def _build_islet(E, grp, M):
    """Low mown-lawn island under the loop so the supports stand on ground; kept tight
    (x +-24, y -60..+52) so the lagoon shows around it from the side and crane shots."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=20, radius=1.0,
                                         location=(O.LX, O.LY - 4.0, O.ISLET_Z0))
    ob = bpy.context.object
    ob.name = "loop_islet"
    ob.scale = (24.0, 56.0, O.ISLET_H)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ob.data.materials.append(M["o_lawn"])
    ob.data.shade_smooth()
    grp.append(ob)
    return ob


# ---------------------------------------------------------------------------
# emissive FX
# ---------------------------------------------------------------------------
def _build_ghost(grp, M):
    """Dashed-look perfect circle through the loop bottom and top (R = LOOP_H / 2)."""
    R = O.LOOP_H * 0.5
    n = 96
    pts = [Vector((0.0, R * math.sin(TAU * k / n), -R * math.cos(TAU * k / n))) for k in range(n)]
    ob = CT._rail_curve("o_ghost", pts, M["o_ghost"], 0.17)
    ob.location = (O.LX, O.LY + 0.045, O.LZ + R)
    ob.hide_render = True
    grp.append(ob)
    S["o_ghost"] = ob


def _build_trace(E, grp, M):
    segs = []
    n = O.TRACE_SEG
    for k in range(n):
        i0 = int(round(k * O.LOOP_N / float(n)))
        i1 = min(O.LOOP_N, int(round((k + 1) * O.LOOP_N / float(n))) + 2)
        pts = [E @ _trace_pt(min(j, O.LOOP_N) * _DPSI) for j in range(i0, i1 + 1, 2)]
        if len(pts) < 2:
            continue
        ob = CT._rail_curve_open("o_trace_%03d" % k, pts, M["o_trace"], 0.24)
        ob.hide_render = True
        grp.append(ob)
        segs.append(ob)
    S["o_trace"] = segs


def _arc_pts(E, a0, a1, lift=0.16, n=36):
    pts = []
    for k in range(n + 1):
        psi = a0 + (a1 - a0) * k / float(n)
        u, v = _uv(psi)
        pts.append(E @ Vector((0.0, u, v + lift)))
    return pts


def _build_glows(E, grp, M):
    red = CT._rail_curve_open("o_glow_red", _arc_pts(E, -0.56, 0.56, 0.17, 30), M["o_glow_red"], 0.15)
    blue = CT._rail_curve_open("o_glow_blue", _arc_pts(E, -0.60, 0.60, 0.22, 30), M["o_glow_blue"], 0.21)
    # the top arc is seen from 1.5 m away in the S6 POV: short, thin and lifted clear of the spine
    gold = CT._rail_curve_open("o_glow_gold", _arc_pts(E, math.pi - 0.45, math.pi + 0.45, 0.30, 30), M["o_glow_gold"], 0.085)
    for ob in (red, blue, gold):
        ob.hide_render = True
        grp.append(ob)
    S["o_glow_red"] = red
    S["o_glow_blue"] = blue
    S["o_glow_gold"] = gold


def build_loop_set():
    ensure_mats()
    E = E_frame()
    S["o_E"] = E
    grp = S.setdefault("groups", {}).setdefault("loop", [])
    M = S["mats"]
    _build_rails(E, grp, M)
    _build_spine(E, grp, M)
    _build_ties(E, grp, M)
    _build_columns(E, grp, M)
    _build_islet(E, grp, M)
    _build_ghost(grp, M)
    _build_trace(E, grp, M)
    _build_glows(E, grp, M)
    ensure_mats()
    return E
