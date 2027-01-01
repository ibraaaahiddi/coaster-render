"""Film #7 sets: the heartline roll and its wrong-guess ghost
("Why This Track Twists: the Heartline Roll" - why-track-twists-heartline-roll).

Everything here is built from h_common.py (pure model) and the brakes/ kit helpers:

  * the heartline track: two rails, chamfered spine, ties + arms, built on the frame
    M(s) of h_common (upright entry straight, 46 m corkscrew roll around the straight
    heartline, upright exit straight), plus columns outside the roll and two goal-post
    arches framing the roll (columns inside the roll would cut through the heartline);
  * the gold heartline tube (straight emissive line through the rider's chest) and the
    gold heart dot that rides on it;
  * the ghost set (S4, first phase): level straight red rails + a red two-car ghost
    silhouette that rolls about the rail-centre line, with a white-red head dot.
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
from c_materials import _make, _make_fx  # noqa: E402
import c_track as CT  # noqa: E402

S = C.S

S_MIN = -22.0
S_MAX = 68.0


def frame_matrix(s, ghost=False):
    """4x4 world matrix of the car frame at s (real roll, or ghost roll about level rails)."""
    R, F, U = H.axes(s)
    if ghost:
        P = (s, 0.0, H.RAIL_Z)
    else:
        P = H.origin(s)
    return Matrix((
        (R[0], F[0], U[0], P[0]),
        (R[1], F[1], U[1], P[1]),
        (R[2], F[2], U[2], P[2]),
        (0.0, 0.0, 0.0, 1.0),
    ))


def ensure_mats():
    M = S["mats"]
    _make_fx("hl_gold", "#ffc63a", 0.0)
    _make_fx("hl_dot", "#ffd257", 0.0)
    _make_fx("hl_red", "#ff2a14", 0.0)
    _make_fx("hl_ghost_head", "#fff1d6", 0.0)


# ---------------------------------------------------------------------------
# heartline track
# ---------------------------------------------------------------------------
def _build_rails():
    M = S["mats"]
    objs = []
    for side, nm in ((1, "hl_rail_right"), (-1, "hl_rail_left")):
        pts = []
        s = S_MIN
        while s <= S_MAX + 1e-6:
            w = H.to_world(s, (side * C.GAUGE_HALF, 0.0, C.RAIL_CZ))
            pts.append(Vector(w))
            s += 0.25
        ob = CT._rail_curve_open(nm, pts, M["rail"], C.RAIL_R)
        objs.append(ob)
    return objs


def _build_spine():
    M = S["mats"]
    w, zt, zb, c = C.SPINE_HALF, C.SPINE_Z1, C.SPINE_Z0, 0.045
    prof = [(w, zt - c), (w - c, zt), (-w + c, zt), (-w, zt - c),
            (-w, zb + c), (-w + c, zb), (w - c, zb), (w, zb + c)]
    rings = []
    s = S_MIN + 0.5
    while s <= S_MAX - 0.5 + 1e-6:
        Mx = frame_matrix(s)
        rings.append([tuple(Mx @ Vector((x, 0.0, z))) for x, z in prof])
        s += 0.75
    return CT._tube_mesh("hl_spine", rings, M["spine"], smooth_angle=35.0)


def _build_ties():
    M = S["mats"]
    verts, faces = [], []
    s = S_MIN + 1.0
    while s < S_MAX - 0.5:
        Mx = frame_matrix(s)
        CT.add_box(verts, faces, Mx, (1.46, 0.115, 0.095), center=(0.0, 0.0, -0.505))
        for side in (1, -1):
            p1 = Vector((side * 0.512, 0.0, -0.085))
            p2 = Vector((side * 0.262, 0.0, -0.438))
            d = (p2 - p1)
            ln = d.length
            zax = d.normalized()
            yax = Vector((0.0, 1.0, 0.0))
            xax = yax.cross(zax).normalized()
            mid = (p1 + p2) * 0.5
            L = Matrix(((xax.x, yax.x, zax.x, mid.x),
                        (xax.y, yax.y, zax.y, mid.y),
                        (xax.z, yax.z, zax.z, mid.z),
                        (0, 0, 0, 1)))
            CT.add_box(verts, faces, Mx @ L, (0.085, 105.0 / 1000.0, ln))
        s += 1.25
    ob = CT.mesh_obj("hl_ties", verts, faces, M["spine"], recalc_normals=True)
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.016
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    return ob


def _build_columns():
    """Teal columns on the two straight legs + two goal-post arches framing the roll."""
    M = S["mats"]
    verts, faces = [], []
    for s in (S_MIN + 2.5, S_MIN + 9.5, S_MIN + 16.0, S_MAX - 16.0, S_MAX - 9.0, S_MAX - 2.0):
        Mx = frame_matrix(s)
        top = Mx @ Vector((0.0, 0.0, -0.74))
        CT.add_cyl(verts, faces, (top.x, top.y, -1.4), (top.x, top.y, top.z), 0.20, 0.15, segs=24)
        CT.add_box(verts, faces, Mx, (0.80, 0.46, 0.17), center=(0.0, 0.0, -0.72))
        CT.add_box(verts, faces, Mx, (1.16, 0.16, 0.10), center=(0.0, 0.0, -0.80))
    # goal-post arches at the roll entry (s = 0) and exit (s = L_ROLL)
    for sx in (0.0, H.L_ROLL):
        Mx = frame_matrix(sx)
        base_z = -(H.RAIL_Z + 1.4)
        top_z = 4.6
        h = top_z - base_z
        for lx in (-3.1, 3.1):
            CT.add_box(verts, faces, Mx, (0.36, 0.36, h), center=(lx, 0.0, base_z + h * 0.5))
            CT.add_box(verts, faces, Mx, (0.52, 0.52, 0.16), center=(lx, 0.0, 0.12))
        CT.add_box(verts, faces, Mx, (6.9, 0.40, 0.36), center=(0.0, 0.0, top_z))
        # hanger from the beam down to the spine (spine bottom ~ -0.66)
        CT.add_box(verts, faces, Mx, (0.26, 0.26, top_z + 0.66), center=(0.0, 0.0, (top_z - 0.66) * 0.5))
    ob = CT.mesh_obj("hl_columns", verts, faces, M["teal"])
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.02
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    return ob


def _sphere(name, radius, mat_key):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=14, radius=radius)
    ob = bpy.context.object
    ob.name = name
    ob.data.name = name
    ob.data.materials.append(S["mats"][mat_key])
    ob.data.shade_smooth()
    return ob


def _build_heartline():
    M = S["mats"]
    pts = []
    s = -10.0
    while s <= 58.0 + 1e-6:
        h = H.heart(s)
        pts.append(Vector(h))
        s += 0.5
    tube = CT._rail_curve_open("hl_heartline", pts, M["hl_gold"], 0.04)
    dot = _sphere("hl_chest_dot", 0.115, "hl_dot")
    gp = CT._mesh_obj_parented  # noqa: F841  (kept for parity with the kit helpers)
    S["hl_heartline"] = tube
    S["hl_dot"] = dot


def _build_ghost_set():
    """Level straight red rails + red two-car ghost silhouette + its white-red head dot."""
    M = S["mats"]
    v, f = [], []
    G = Matrix.Translation((0.0, 0.0, 0.0))
    s = -4.0
    while s <= 52.0:
        for side in (-1.0, 1.0):
            c0 = Vector((s, side * C.GAUGE_HALF, H.RAIL_Z + C.RAIL_CZ))
            c1 = Vector((s + 1.5, side * C.GAUGE_HALF, H.RAIL_Z + C.RAIL_CZ))
            CT.add_cyl(v, f, c0, c1, C.RAIL_R, C.RAIL_R, segs=12)
        CT.add_box(v, f, G, (1.46, 0.115, 0.095), center=(s, 0.0, H.RAIL_Z - 0.505))
        CT.add_box(v, f, G, (0.36, 1.5, 0.22), center=(s + 0.75, 0.0, H.RAIL_Z - 0.55))
        s += 1.5
    gtrack = CT.mesh_obj("hl_ghost_track", v, f, M["hl_red"], smooth_angle=35.0)
    # ghost train silhouette (two rigid cars, built car-local: x lateral, y fore/aft, z up
    # from the rail-top plane; the object matrix is frame_matrix(s, ghost=True) each frame)
    v, f = [], []
    I4 = Matrix.Identity(4)
    for off in (0.0, -C.CAR_PITCH):
        CT.add_box(v, f, I4, (1.30, 2.92, 0.72), center=(0.0, off, 0.66))
        CT.add_box(v, f, I4, (1.10, 2.30, 0.52), center=(0.0, off + 0.05, 1.30))
        CT.add_box(v, f, I4, (0.86, 1.70, 0.16), center=(0.0, off + 0.10, 1.64))
    gtrain = CT.mesh_obj("hl_ghost_train", v, f, M["hl_red"], smooth_angle=30.0)
    mod = gtrain.modifiers.new("bevel", "BEVEL")
    mod.width = 0.09
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(35)
    ghead = _sphere("hl_ghost_head", 0.125, "hl_ghost_head")
    gchest = _sphere("hl_ghost_chest", 0.085, "hl_red")
    S["hl_ghost"] = {"track": gtrack, "train": gtrain, "head": ghead, "chest": gchest}


def build_h_set():
    ensure_mats()
    railed = _build_rails()
    spine = _build_spine()
    ties = _build_ties()
    cols = _build_columns()
    S["hl_track"] = railed + [spine, ties, cols]
    _build_heartline()
    _build_ghost_set()
    return S["hl_track"]