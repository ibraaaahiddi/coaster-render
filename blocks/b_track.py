"""Film #6 sets: block-section wayfinding on the brakes/coaster circuit
("How Two Coaster Trains Never Hit Each Other" - how-coaster-trains-never-collide).

New geometry only (the track, trains, park and world come from the brakes/ kit read-only):
  * five gold portals at the block gates (GATES = 0, 50, 100, 134, 200 m): two square posts,
    a crossbeam and a graphite signal head with a red lamp above a green lamp on both faces.
    Each gate has its own emissive lamp materials (blk_s{k}_red / blk_s{k}_green) so
b_scene can light them independently.
  * five per-block glow ropes (blk_glow_k): thin emissive tubes floating beside the track
    (lateral +1.08 m, +0.30 m up) over each block, coloured per occupancy: red = block
    occupied, green = block clear.  Off in S1/S2/S8.
  * the red ghost train (blk_ghost): two glowing car blocks sitting on crest 2 in front of
    the hero train during the hook (S1) - the crash the block system prevents.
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

import b_common as B  # noqa: E402
import c_common as C  # noqa: E402
from c_materials import _make, _make_fx  # noqa: E402
import c_track as CT  # noqa: E402

S = C.S

# portal dimensions (metres, gate frame: x = horizontal right, y = horizontal forward, z = up)
POST_X = 2.75          # post centre offset from the track centreline
POST_W = 0.34          # square post side
BEAM_Z = 4.56          # crossbeam centre above rail top
BEAM_H = 0.34
HEAD_Z = 5.34          # signal head centre above rail top
HEAD_W = 0.80          # across the track
HEAD_D = 0.46          # along the track
HEAD_H = 1.62
LAMP_Z = 0.42          # lamp offset above/below the head centre
LAMP_R = 0.24
GLOW_LAT = 1.08        # block rope sideset from the centreline
GLOW_UP = 0.34


def gate_frame(g):
    """World matrix at gate arc length g: origin on the rail-top centreline, x = horizontal
    right (T_h x Z), y = horizontal forward, z = world up.  Bank is ignored so the posts
    stand vertical even where the track is banked."""
    tr = C.get_track()
    M = tr.frame(g)
    P = M.translation.copy()
    T = M.col[1].xyz
    th = Vector((T.x, T.y, 0.0))
    if th.length < 1e-6:
        th = Vector((0.0, 1.0, 0.0))
    th.normalize()
    r = th.cross(Vector((0.0, 0.0, 1.0)))
    r.normalize()
    return Matrix((
        (r.x, th.x, 0.0, P.x),
        (r.y, th.y, 0.0, P.y),
        (r.z, th.z, 1.0, P.z),
        (0.0, 0.0, 0.0, 1.0),
    ))


def ensure_mats():
    M = S["mats"]
    M["blk_gold"] = _make("blk_gold", "#e2a52a", rough=0.26, metal=0.85, coat=0.45, coat_rough=0.08)
    M["blk_steel_flat"] = _make("blk_steel_flat", "#1b1f27", rough=0.42, metal=0.35, coat=0.2, coat_rough=0.15)
    for k in range(B.NBLK):
        _make_fx("blk_s%d_red" % k, "#ff2414", 0.0)
        _make_fx("blk_s%d_green" % k, "#14ff6e", 0.0)
        _make_fx("blk_glow_%d" % k, "#ff3a1c", 0.0)
    _make_fx("blk_ghost", "#ff2a14", 0.0)


# ---------------------------------------------------------------------------
# portals
# ---------------------------------------------------------------------------
def _build_gate(grp, k, g):
    M = S["mats"]
    G = gate_frame(g)
    pz = G.translation.z
    foot = -min(pz + 0.8, 26.0)
    top = BEAM_Z + BEAM_H * 0.5 + 0.06

    # gold posts + crossbeam (+ a thin cap rail over the beam)
    v, f = [], []
    h = top - foot
    for sx in (-1.0, 1.0):
        CT.add_box(v, f, G, (POST_W, POST_W, h), center=(sx * POST_X, 0.0, foot + h * 0.5))
        CT.add_box(v, f, G, (POST_W + 0.14, POST_W + 0.14, 0.16), center=(sx * POST_X, 0.0, top - 0.06))
        CT.add_box(v, f, G, (POST_W + 0.16, POST_W + 0.16, 0.22), center=(sx * POST_X, 0.0, 0.14))
    CT.add_box(v, f, G, (2.0 * POST_X + POST_W + 0.10, 0.36, BEAM_H), center=(0.0, 0.0, BEAM_Z))
    CT.add_box(v, f, G, (2.0 * POST_X + POST_W + 0.24, 0.30, 0.09), center=(0.0, 0.0, BEAM_Z + BEAM_H * 0.5 + 0.03))
    ob = CT.mesh_obj("blk_gate_%d" % k, v, f, M["blk_gold"], smooth_angle=40.0)
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.03
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    grp.append(ob)
    gold = ob

    # graphite signal head
    v, f = [], []
    CT.add_box(v, f, G, (HEAD_W, HEAD_D, HEAD_H), center=(0.0, 0.0, HEAD_Z))
    CT.add_box(v, f, G, (HEAD_W + 0.10, HEAD_D + 0.06, 0.08), center=(0.0, 0.0, HEAD_Z + HEAD_H * 0.5 + 0.02))
    CT.add_box(v, f, G, (HEAD_W + 0.10, HEAD_D + 0.06, 0.08), center=(0.0, 0.0, HEAD_Z - HEAD_H * 0.5 - 0.02))
    CT.add_box(v, f, G, (0.16, 0.16, 0.34), center=(0.0, 0.0, HEAD_Z + HEAD_H * 0.5 + 0.2))
    head = CT.mesh_obj("blk_head_%d" % k, v, f, M["blk_steel_flat"], smooth_angle=40.0)
    mod = head.modifiers.new("bevel", "BEVEL")
    mod.width = 0.028
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    grp.append(head)

    # lamps: red above, green below, on both faces (front = -y, back = +y)
    lamps = {}
    for cname, dz, mk in (("red", LAMP_Z, "blk_s%d_red" % k), ("green", -LAMP_Z, "blk_s%d_green" % k)):
        v, f = [], []
        for sy in (-1.0, 1.0):
            y0 = sy * (HEAD_D * 0.5 - 0.03)
            y1 = sy * (HEAD_D * 0.5 + 0.055)
            a = G @ Vector((0.0, y0, HEAD_Z + dz))
            b = G @ Vector((0.0, y1, HEAD_Z + dz))
            CT.add_cyl(v, f, a, b, LAMP_R, LAMP_R * 0.94, segs=28)
            # visor ring behind the lens
            c = G @ Vector((0.0, sy * (HEAD_D * 0.5 + 0.004), HEAD_Z + dz))
            d = G @ Vector((0.0, sy * (HEAD_D * 0.5 + 0.03), HEAD_Z + dz))
            CT.add_cyl(v, f, c, d, LAMP_R + 0.045, LAMP_R + 0.045, segs=28)
        ob = CT.mesh_obj("blk_lamp_%s_%d" % (cname, k), v, f, M[mk], smooth_angle=50.0)
        grp.append(ob)
        lamps[cname] = ob
    return {"k": k, "g": g, "frame": G, "lamps": lamps, "gold": gold, "head": head}


def _build_gates():
    grp = S.setdefault("groups", {}).setdefault("blocks", [])
    out = []
    for k, g in enumerate(B.GATES):
        out.append(_build_gate(grp, k, g))
    S["b_gates"] = out
    return out


# ---------------------------------------------------------------------------
# per-block glow ropes
# ---------------------------------------------------------------------------
def _build_glows():
    grp = S.setdefault("groups", {}).setdefault("blocks", [])
    tr = C.get_track()
    z = Vector((0.0, 0.0, 1.0))
    out = []
    for k in range(B.NBLK):
        s0, s1 = B.block_bounds(k)
        n = max(8, int((s1 - s0) / 0.45))
        pts = []
        for i in range(n + 1):
            s = s0 + (s1 - s0) * i / float(n)
            M = tr.frame(s)
            P = M.translation + M.col[0].xyz * GLOW_LAT + z * GLOW_UP
            pts.append(P)
        ob = CT._rail_curve_open("blk_glow_%d" % k, pts, S["mats"]["blk_glow_%d" % k], 0.085)
        ob.hide_render = True
        grp.append(ob)
        out.append(ob)
    S["b_glow"] = out
    return out


# ---------------------------------------------------------------------------
# ghost train (S1): two glowing car blocks parked on crest 2
# ---------------------------------------------------------------------------
GHOST_S = 104.4


def _build_ghost():
    grp = S.setdefault("groups", {}).setdefault("blocks", [])
    tr = C.get_track()
    v, f = [], []
    for off in (0.0, -C.CAR_PITCH):
        # boxes are built straight in the track frame: x = right, y = forward along the track,
        # z = track normal (up), so the ghost reads as a two-car train silhouette
        F = tr.frame(GHOST_S + off)
        CT.add_box(v, f, F, (1.30, 2.92, 0.72), center=(0.0, 0.0, 0.66))
        CT.add_box(v, f, F, (1.10, 2.30, 0.52), center=(0.0, 0.05, 1.30))
        CT.add_box(v, f, F, (0.86, 1.70, 0.16), center=(0.0, 0.10, 1.64))
    ob = CT.mesh_obj("blk_ghost", v, f, S["mats"]["blk_ghost"], smooth_angle=30.0)
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.09
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(35)
    ob.hide_render = True
    grp.append(ob)
    S["b_ghost"] = ob
    return ob


def build_blocks_set():
    ensure_mats()
    C.get_track()            # c_track.build_track() must have run first
    _build_gates()
    _build_glows()
    _build_ghost()
    return S["groups"]["blocks"]
