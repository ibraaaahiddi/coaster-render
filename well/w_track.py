"""Film #8 sets: the well of death (maut ka kuan) on a sunlit Indian fairground.

Everything is built from w_model.py (pure model) and the brakes/ kit helpers (read-only):

  * the fairground: dusty earth plane, far hazy hills, big-top tents, stalls, trees, lamp
    posts and colour pennant strings;
  * the well itself: 72 vertical wooden planks (alternating tones, slight jitter) forming
    the vertical drum of radius R, steel hoops, a timber rim cap, a plank viewing deck
    (R+0.1 .. R+1.6) with steel railing posts/rails, support posts, the red central pole
    with lamp arms, the dusty flat floor disk and a ladder;
  * the crowd: static fair-goers on the deck (some pointing down) and on the ground;
  * the motorbike + rider as separate rigid meshes under the root empty `well_bike_root`
    (local frame: +X forward, +Y left, +Z up, wheels on z = 0):
      - `well_bike_body`  frame, tank, seat, fork, bars, engine, exhaust, rider torso,
                           head, helmet, legs;
      - `well_wheel_f` / `well_wheel_r`  separate objects with the origin on the axle
        (w_scene spins them about local Y by distance / wheel radius);
      - `well_arm_l` / `well_arm_r`  hands-on-bars arms (hidden in the no-hands beat);
      - `well_arm_wave`  right arm raised and waving (shown only in the no-hands beat).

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

import w_model as L  # noqa: E402
import c_common as C  # noqa: E402
from c_materials import _make, _make_fx  # noqa: E402
import c_park as CP  # noqa: E402
from c_park import _Builder  # noqa: E402

S = C.S
TAU = 2.0 * math.pi
PLANK_N = 72
WHEEL_R = 0.31


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def _ground_mat():
    m = bpy.data.materials.get("well_ground")
    if m is not None:
        return m
    m = bpy.data.materials.new("well_ground")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.03
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.62
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    e0, e1 = ramp.color_ramp.elements[0], ramp.color_ramp.elements[1]
    e0.position = 0.36
    e0.color = (*C.srgb("#8a6742"), 1.0)
    e1.position = 0.72
    e1.color = (*C.srgb("#cfae76"), 1.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.94
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.2
    except Exception:  # noqa: BLE001
        pass
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 0.9
    nz2.inputs["Detail"].default_value = 4.0
    nz2.inputs["Roughness"].default_value = 0.6
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.3
    bp.inputs["Distance"].default_value = 0.08
    nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    nt.links.new(nz2.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def ensure_mats():
    M = S["mats"]
    CP._park_materials()
    # well timber
    _make("well_plank_a", "#8a6a44", rough=0.74, bump_scale=7.0, bump_strength=0.35)
    _make("well_plank_b", "#795b39", rough=0.78, bump_scale=7.0, bump_strength=0.35)
    _make("well_plank_c", "#9c7a50", rough=0.72, bump_scale=7.0, bump_strength=0.35)
    _make("well_rim", "#5d4630", rough=0.66)
    _make("well_deck", "#6f5537", rough=0.74, bump_scale=6.0, bump_strength=0.3)
    _make("well_hoop", "#3b4149", rough=0.42, metal=0.75, coat=0.15)
    _make("well_rail", "#2b6cb0", rough=0.34, metal=0.35, coat=0.4, coat_rough=0.08)
    _make("well_post", "#38404a", rough=0.45, metal=0.6)
    _make("well_pole", "#b8322a", rough=0.36, coat=0.4, coat_rough=0.1)
    _make("well_bulb", "#fff2cc", rough=0.3, emission="#ffd27a", emission_strength=9.0)
    _make("well_dust", "#b08c58", rough=0.95, bump_scale=1.4, bump_strength=0.25)
    _make("well_hill", "#5f7f72", rough=0.95)
    _make("well_flag_a", "#f25a2e", rough=0.5)
    _make("well_flag_b", "#ffd23c", rough=0.5)
    _make("well_flag_c", "#2aa7e0", rough=0.5)
    # bike + rider
    _make("well_paint", "#d3212d", rough=0.22, coat=0.85, coat_rough=0.05)
    _make("well_tyre", "#141414", rough=0.86)
    _make("well_alloy", "#b9c0ca", rough=0.3, metal=0.85)
    _make("well_spoke", "#8e96a3", rough=0.32, metal=0.8)
    _make("well_chrome", "#e8ecf2", rough=0.14, metal=1.0)
    _make("well_engine", "#2b2f36", rough=0.46, metal=0.55)
    _make("well_leather", "#161616", rough=0.72)
    _make("well_headlight", "#fff6dc", rough=0.2, emission="#fff0c0", emission_strength=3.0)
    _make("well_tail", "#e02424", rough=0.3, emission="#ff2a2a", emission_strength=4.0)
    _make("well_jersey", "#f7f3e8", rough=0.62)
    _make("well_jersey2", "#ff8a1c", rough=0.62)
    _make("well_trousers", "#22314d", rough=0.68)
    _make("well_skin", "#9c6440", rough=0.55)
    _make("well_glove", "#1e2228", rough=0.6)
    _make("well_helmet", "#f7f2e6", rough=0.22, coat=0.7, coat_rough=0.06)
    _make("well_stripe", "#e0301e", rough=0.24, coat=0.7, coat_rough=0.06)
    _make("well_visor", "#1a1d22", rough=0.1, coat=1.0, coat_rough=0.03)
    # crowd
    _make("well_skin_a", "#b97a50", rough=0.55)
    _make("well_skin_b", "#8f5a38", rough=0.55)
    _make("well_skin_c", "#d39a6e", rough=0.55)
    _make("well_hair", "#1b1715", rough=0.6)
    _make("well_saree_a", "#e04a8a", rough=0.6)
    _make("well_saree_b", "#f2c230", rough=0.6)
    _make("well_saree_c", "#2f9bd6", rough=0.6)
    _make("well_saree_d", "#4fae58", rough=0.6)
    _make("well_saree_e", "#f5efe2", rough=0.6)
    _make("well_saree_f", "#ff7a2e", rough=0.6)
    _make("well_saree_g", "#7c4fc4", rough=0.6)
    _make("well_ground", _ground_mat())
    return M


# ---------------------------------------------------------------------------
# mesh helpers
# ---------------------------------------------------------------------------
def _ring_curve(name, pts, mat, radius):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 3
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


def _new_empty(name, parent=None, loc=(0.0, 0.0, 0.0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.25
    bpy.context.scene.collection.objects.link(e)
    if parent is not None:
        e.parent = parent
    e.location = loc
    return e


def _rot2(dx, dy, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    return dx * ca - dy * sa, dx * sa + dy * ca


# ---------------------------------------------------------------------------
# fairground dressing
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
        b.tri("park_coral", (cx, cy, wall_h + roof_h + 1.1), (cx + 0.55, cy, wall_h + roof_h + 0.86),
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
    b.ellipsoid("well_bulb", (cx + arm_dir[0] * (arm_len + 0.08), cy + arm_dir[1] * (arm_len + 0.08), h - 0.22),
                (0.16, 0.16, 0.19), segs=10, rings=6)


def _pennants(b, p0, p1, sag, n=16, size=0.34, z_drop=0.0):
    cols = ("well_flag_a", "well_flag_b", "well_flag_c", "well_flag_b")
    for i in range(n + 1):
        t = i / float(n)
        x = p0[0] + (p1[0] - p0[0]) * t
        y = p0[1] + (p1[1] - p0[1]) * t
        z = p0[2] + (p1[2] - p0[2]) * t - sag * math.sin(math.pi * t)
        if i < n:
            t2 = (i + 1) / float(n)
            x2 = p0[0] + (p1[0] - p0[0]) * t2
            y2 = p0[1] + (p1[1] - p0[1]) * t2
            z2 = p0[2] + (p1[2] - p0[2]) * t2 - sag * math.sin(math.pi * t2)
            b.cyl("park_iron", (x, y, z), (x2, y2, z2), 0.018, 0.018, segs=4, caps=False)
            xm, ym, zm = 0.5 * (x + x2), 0.5 * (y + y2), 0.5 * (z + z2) - size
            b.tri(cols[i % len(cols)], (x, y, z), (x2, y2, z2), (xm, ym, zm))


def _stander(b, cx, cy, z0, s, shirt, skin, trousers="well_trousers", pose=0, ang=0.0, sari=False):
    """Static fair-goer at (cx, cy, z0). Local +X is 'forward' rotated by ang."""
    def P(dx, dy, dz):
        rx, ry = _rot2(dx * s, dy * s, ang)
        return (cx + rx, cy + ry, z0 + dz * s)

    if sari:
        # long skirt cone + blouse + head with dupatta hint
        b.cyl(shirt, P(0, 0, 0.0), P(0, 0, 0.95), 0.20, 0.13, segs=10)
        b.ellipsoid(shirt, P(0, 0, 1.16), (0.19 * s, 0.14 * s, 0.26 * s), segs=9, rings=6)
    else:
        b.cyl(trousers, P(-0.10, 0.0, 0.86), P(-0.10, 0.0, 0.0), 0.085, 0.075, segs=7)
        b.cyl(trousers, P(0.10, 0.0, 0.86), P(0.10, 0.0, 0.0), 0.085, 0.075, segs=7)
        b.ellipsoid(shirt, P(0, 0, 1.18), (0.21 * s, 0.15 * s, 0.34 * s), segs=9, rings=6)
    b.ellipsoid(skin, P(0, 0, 1.60), (0.105 * s, 0.10 * s, 0.125 * s), segs=9, rings=6)
    b.ellipsoid("well_hair", P(-0.01, 0, 1.66), (0.108 * s, 0.103 * s, 0.085 * s), segs=9, rings=5)
    if pose == 0:
        b.cyl(shirt, P(-0.20, 0, 1.40), P(-0.26, 0, 0.92), 0.055 * s, 0.048 * s, segs=6)
        b.cyl(shirt, P(0.20, 0, 1.40), P(0.26, 0, 0.92), 0.055 * s, 0.048 * s, segs=6)
    else:
        # one arm raised, pointing down at the bike
        b.cyl(shirt, P(-0.20, 0, 1.40), P(-0.26, 0, 0.92), 0.055 * s, 0.048 * s, segs=6)
        b.cyl(shirt, P(0.20, 0, 1.40), P(0.34, 0, 1.78), 0.055 * s, 0.046 * s, segs=6)
        b.ellipsoid(skin, P(0.36, 0, 1.84), (0.055 * s, 0.055 * s, 0.06 * s), segs=7, rings=5)


# ---------------------------------------------------------------------------
# the well
# ---------------------------------------------------------------------------
def _arc_fender(b, mk, axle, r0, r1, a0, a1, n, y_half):
    for k in range(n):
        t0 = math.radians(a0 + (a1 - a0) * k / n)
        t1 = math.radians(a0 + (a1 - a0) * (k + 1) / n)

        def p(a, rr, yy):
            return (axle[0] + rr * math.cos(a), yy, axle[2] + rr * math.sin(a))

        b.quad(mk, p(t0, r1, -y_half), p(t0, r1, y_half), p(t1, r1, y_half), p(t1, r1, -y_half))
        b.quad(mk, p(t0, r0, -y_half), p(t1, r0, -y_half), p(t1, r1, -y_half), p(t0, r1, -y_half))
        b.quad(mk, p(t0, r0, y_half), p(t1, r0, y_half), p(t1, r1, y_half), p(t0, r1, y_half))
        b.quad(mk, p(t0, r0, -y_half), p(t0, r0, y_half), p(t1, r0, y_half), p(t1, r0, -y_half))


def _build_well_shell():
    b = _Builder()
    R, H, T = L.R, L.HEIGHT, L.WALL_T
    rw = R + T * 0.5
    pitch = TAU / PLANK_N
    w = 2.0 * rw * math.sin(pitch * 0.5) - 0.010
    tones = ("well_plank_a", "well_plank_b", "well_plank_c", "well_plank_a", "well_plank_b")
    for i in range(PLANK_N):
        a = pitch * (i + 0.5)
        j = 0.5 * math.sin(i * 12.9898) + 0.5 * math.sin(i * 78.233)
        rr = rw + 0.007 * j
        hh = H + 0.03 + 0.06 * (0.5 + 0.5 * math.sin(i * 3.7))
        mk = tones[(i * 3 + int(7.0 * abs(j))) % len(tones)]
        M = Matrix.Translation((rr * math.cos(a), rr * math.sin(a), hh * 0.5)) @ Matrix.Rotation(a, 4, "Z")
        b.box(mk, (T, w, hh), (0.0, 0.0, 0.0), M)
    # rim cap boxes (timber) on top of the planks
    for i in range(PLANK_N):
        a = pitch * (i + 0.5)
        M = Matrix.Translation(((R + 0.04) * math.cos(a), (R + 0.04) * math.sin(a), H + 0.05)) @ Matrix.Rotation(a, 4, "Z")
        b.box("well_rim", (0.26, w + 0.02, 0.10), (0.0, 0.0, 0.0), M)
    # viewing deck planks (radial boards), 72 around
    deck_mid = R + 0.10 + L.DECK_W * 0.5
    for i in range(PLANK_N):
        a = pitch * (i + 0.5)
        M = (Matrix.Translation((deck_mid * math.cos(a), deck_mid * math.sin(a), H + 0.10))
             @ Matrix.Rotation(a, 4, "Z"))
        b.box("well_deck", (L.DECK_W, w - 0.03, 0.07), (0.0, 0.0, 0.0), M)
    # railing posts (outer edge) every 5 planks
    r_out = R + 0.10 + L.DECK_W - 0.06
    for i in range(0, PLANK_N, 5):
        a = pitch * (i + 0.5)
        b.cyl("well_rail", (r_out * math.cos(a), r_out * math.sin(a), H + 0.10),
              (r_out * math.cos(a), r_out * math.sin(a), H + 1.12), 0.032, 0.032, segs=6)
    # support posts under the deck every 6 planks
    r_sup = R + 0.10 + L.DECK_W - 0.16
    for i in range(0, PLANK_N, 6):
        a = pitch * (i + 2.5)
        b.cyl("well_post", (r_sup * math.cos(a), r_sup * math.sin(a), 0.0),
              (r_sup * math.cos(a), r_sup * math.sin(a), H + 0.06), 0.075, 0.065, segs=8)
        # diagonal brace
        a2 = pitch * (i + 8.5)
        b.cyl("well_post", (r_sup * math.cos(a), r_sup * math.sin(a), H - 1.6),
              (r_sup * 0.985 * math.cos(a2), r_sup * 0.985 * math.sin(a2), H + 0.04), 0.04, 0.04, segs=6)
    # central pole + collar + lamp arms
    pc = (0.0, 0.0)
    b.cyl("well_pole", (pc[0], pc[1], 0.0), (pc[0], pc[1], 9.4), 0.115, 0.10, segs=14)
    b.cyl("well_hoop", (pc[0], pc[1], 8.55), (pc[0], pc[1], 8.72), 0.15, 0.15, segs=12)
    b.cyl("well_hoop", (pc[0], pc[1], 0.0), (pc[0], pc[1], 0.35), 0.22, 0.19, segs=12)
    for k in range(4):
        a = TAU * k / 4 + 0.4
        ex, ey = 1.15 * math.cos(a), 1.15 * math.sin(a)
        b.cyl("well_post", (0.0, 0.0, 8.62), (ex, ey, 8.90), 0.035, 0.03, segs=6)
        b.ellipsoid("well_bulb", (ex * 1.04, ey * 1.04, 8.78), (0.17, 0.17, 0.12), segs=10, rings=6)
    # ladder against the inner wall near angle 200 deg
    al = math.radians(205.0)
    for side in (-0.24, 0.24):
        dx, dy = -math.sin(al) * side, math.cos(al) * side
        b.cyl("well_rail", (math.cos(al) * R + dx * 0.0 + dx, math.sin(al) * R + dy, 0.0),
              (math.cos(al) * R + dx, math.sin(al) * R + dy, H + 0.1), 0.03, 0.03, segs=6)
    for k in range(12):
        z = 0.5 + 0.58 * k
        dx0, dy0 = -math.sin(al) * 0.24, math.cos(al) * 0.24
        b.cyl("well_rail", (math.cos(al) * R - dx0, math.sin(al) * R - dy0, z),
              (math.cos(al) * R + dx0, math.sin(al) * R + dy0, z), 0.022, 0.022, segs=5)
    # floor disk (dusty earth, slightly raised) and a low kerb ring
    b.cyl("well_dust", (0.0, 0.0, 0.0), (0.0, 0.0, 0.09), R + 0.12, R + 0.12, segs=64)
    shell = b.to_obj("well_shell", smooth_angle=38.0)

    # steel hoops (curves) around the outside of the planks
    hoops = []
    for k, z in enumerate((0.55, 2.45, 4.35, 6.25, H - 0.08)):
        pts = [(rw + T * 0.5 + 0.03) * math.cos(TAU * i / 96), (rw + T * 0.5 + 0.03) * math.sin(TAU * i / 96), z]
        pts = [(p[0], p[1], p[2]) for p in pts]
        hoops.append(_ring_curve("well_hoop_%d" % k, pts, S["mats"]["well_hoop"], 0.055))
    # railing rails (top + mid)
    rails = []
    for k, z in enumerate((H + 1.08, H + 0.66)):
        pts = [(r_out * math.cos(TAU * i / 96), r_out * math.sin(TAU * i / 96), z) for i in range(96)]
        rails.append(_ring_curve("well_rail_%d" % k, pts, S["mats"]["well_rail"], 0.034))
    return shell, hoops, rails


def _build_ground():
    M = S["mats"]
    bpy.ops.mesh.primitive_plane_add(size=2600.0, location=(0.0, 0.0, 0.0))
    g = bpy.context.object
    g.name = "well_ground_plane"
    g.data.name = "well_ground_plane"
    g.data.materials.append(M["well_ground"])

    b = _Builder()
    for (ang, rad, hx, hy, hz) in ((0.2, 290, 150, 100, 17), (1.1, 330, 170, 120, 24), (2.0, 300, 150, 110, 16),
                                   (2.9, 300, 160, 110, 19), (3.8, 330, 170, 120, 22), (4.7, 290, 140, 100, 14),
                                   (5.5, 280, 130, 90, 12), (5.9, 260, 110, 80, 10)):
        cx, cy = math.cos(ang) * rad, math.sin(ang) * rad
        b.ellipsoid("well_hill", (cx, cy, -hz * 0.28), (hx, hy, hz), segs=16, rings=5)
    # tents / stalls / trees / lamps around the well (cameras mainly look from -Y and from inside)
    _tent(b, -13.0, 16.5, 5.0, 2.5, 3.4, "park_coral", "park_white")
    _tent(b, 15.0, 13.5, 4.2, 2.2, 3.0, "park_sky", "park_white")
    _tent(b, -19.5, 6.0, 4.4, 2.3, 3.1, "park_gold", "park_coral")
    _tent(b, 21.0, 3.0, 4.6, 2.3, 3.2, "park_mint", "park_white")
    _tent(b, 2.0, 22.0, 4.8, 2.4, 3.2, "park_pink", "park_white")
    _tent(b, -24.0, -3.0, 4.4, 2.2, 3.0, "park_gold", "park_white")
    _stall(b, -11.5, -6.0, 3.6, 2.2, 2.5, "park_coral", "park_white")
    _stall(b, 11.8, -5.6, 3.6, 2.2, 2.5, "park_gold", "fair_plum")
    _stall(b, 13.5, 8.2, 3.2, 2.0, 2.4, "park_mint", "park_white")
    _stall(b, -13.0, 8.8, 3.2, 2.0, 2.4, "park_sky", "park_white")
    for (cx, cy, h, r, mk) in ((-20, -8, 8.0, 3.0, "park_leaf"), (22, -9, 8.6, 3.2, "park_leaf2"),
                               (-16, 13, 7.2, 2.7, "park_leaf2"), (16, 18, 7.6, 2.9, "park_leaf"),
                               (-30, 14, 9.0, 3.5, "park_leaf"), (31, 14, 9.6, 3.7, "park_leaf2"),
                               (-6, 27, 8.2, 3.1, "park_leaf"), (9, 28, 8.6, 3.3, "park_leaf2"),
                               (-34, -4, 8.4, 3.3, "park_leaf2"), (35, -3, 8.8, 3.4, "park_leaf")):
        _tree(b, cx, cy, h, r, mk)
    lamps = [(-10.5, -3.5, 0.7, 0.35), (10.5, -3.5, -0.7, 0.35), (-11.5, 4.5, 0.6, -0.4),
             (11.5, 4.5, -0.6, -0.4), (-6.0, 10.5, 0.4, -0.5), (6.0, 10.5, -0.4, -0.5)]
    for (cx, cy, dx, dy) in lamps:
        _lamp_post(b, cx, cy, 5.6, (dx, dy), 0.9)
    # pennant strings between the lamp posts
    _pennants(b, (-10.5, -3.5, 5.45), (-6.0, 10.5, 5.45), 1.0, n=10)
    _pennants(b, (-6.0, 10.5, 5.45), (6.0, 10.5, 5.45), 1.3, n=16)
    _pennants(b, (6.0, 10.5, 5.45), (10.5, -3.5, 5.45), 1.0, n=10)
    # ground crowd, outside the support posts (radius >= 8.4)
    shirts = ["well_saree_a", "well_saree_b", "well_saree_c", "well_saree_d", "well_saree_e",
              "well_saree_f", "well_saree_g"]
    skins = ["well_skin_a", "well_skin_b", "well_skin_c"]
    gpos = [(8.9, 250, 0), (9.4, 262, 1), (8.8, 275, 0), (9.6, 288, 0), (9.0, 300, 1), (9.8, 312, 0),
            (9.1, 330, 0), (9.5, 20, 1), (9.0, 40, 0), (9.7, 120, 0), (9.2, 150, 1), (9.9, 175, 0),
            (8.7, 200, 0), (9.3, 225, 1), (10.6, 268, 0), (10.4, 296, 0), (10.8, 322, 1), (10.3, 60, 0)]
    for k, (rr, deg, pose) in enumerate(gpos):
        a = math.radians(deg)
        _stander(b, rr * math.cos(a), rr * math.sin(a), 0.0, 0.92 + 0.07 * ((k * 5) % 3),
                 shirts[k % len(shirts)], skins[k % 3], pose=pose, ang=a + math.pi,
                 sari=(k % 3 != 1))
    # deck crowd: inside the railing at radius R + 0.75 .. R + 1.15, at deck height
    deck_z = L.HEIGHT + 0.135
    dz = [(150, 1), (165, 0), (180, 0), (195, 1), (210, 2), (225, 0), (240, 1), (300, 0), (315, 1),
          (330, 0), (345, 1), (0, 1), (15, 0), (30, 0), (45, 1), (60, 1), (75, 0), (90, 0), (105, 1),
          (120, 1), (135, 0), (255, 0), (270, 1), (285, 0)]
    for k, (deg, pose) in enumerate(dz):
        a = math.radians(deg + 3.0 * math.sin(k * 1.7))
        rr = L.R + 0.80 + 0.30 * (0.5 + 0.5 * math.sin(k * 2.3))
        _stander(b, rr * math.cos(a), rr * math.sin(a), deck_z, 0.74 + 0.06 * ((k * 7) % 3),
                 shirts[(k * 3) % len(shirts)], skins[(k * 2) % 3], pose=pose, ang=a + math.pi,
                 sari=(k % 3 != 0))
    gr = b.to_obj("well_dressing", smooth_angle=55.0)
    return gr


# ---------------------------------------------------------------------------
# the bike + rider (rigid pieces, local frame: +X forward, +Y left, +Z up)
# ---------------------------------------------------------------------------
def _build_wheel_obj(name, axle):
    b = _Builder()
    r = WHEEL_R
    b.cyl("well_tyre", (0.0, -0.055, 0.0), (0.0, 0.055, 0.0), r, r, segs=30)
    b.cyl("well_tyre", (0.0, -0.062, 0.0), (0.0, 0.062, 0.0), r * 0.46, r * 0.46, segs=20)
    for k in range(3):
        ang = math.pi * k / 3.0
        b.box("well_spoke", (2.0 * (r - 0.045), 0.055, 0.032), (0.0, 0.0, 0.0), Matrix.Rotation(ang, 4, "Y"))
    b.cyl("well_chrome", (0.0, -0.085, 0.0), (0.0, 0.085, 0.0), 0.055, 0.055, segs=14)
    ob = b.to_obj(name, smooth_angle=40.0)
    ob.location = axle
    return ob


def _make_arm(name, side, raised=False):
    b = _Builder()
    sy = side
    if not raised:
        sh = Vector((0.00, 0.215 * sy, 1.40))
        el = Vector((0.20, 0.30 * sy, 1.22))
        ha = Vector((0.48, 0.31 * sy, 1.065))
    else:
        sh = Vector((-0.01, 0.215 * sy, 1.42))
        el = Vector((0.05, 0.43 * sy, 1.64))
        ha = Vector((0.02, 0.48 * sy, 1.93))
    b.cyl("well_jersey", sh, el, 0.064, 0.052, segs=10)
    b.cyl("well_skin", el, ha, 0.048, 0.040, segs=10)
    b.ellipsoid("well_glove", ha, (0.055, 0.055, 0.06), segs=8, rings=5)
    return b.to_obj(name, smooth_angle=50.0)


def _build_bike():
    b = _Builder()
    FA = (0.67, 0.0, WHEEL_R)
    RA = (-0.63, 0.0, WHEEL_R)
    # engine + fins
    b.box("well_engine", (0.46, 0.28, 0.30), (0.02, 0.0, 0.47))
    b.cyl("well_engine", (0.20, -0.15, 0.60), (0.20, 0.15, 0.60), 0.105, 0.105, segs=12)
    for k in range(4):
        b.box("well_alloy", (0.25, 0.33, 0.018), (0.20, 0.0, 0.50 + 0.05 * k))
    # frame spines
    b.cyl("well_engine", (0.44, 0.0, 0.86), (0.14, 0.0, 0.56), 0.032, 0.032, segs=8)
    b.cyl("well_engine", (-0.14, 0.0, 0.84), (-0.52, 0.0, 0.82), 0.030, 0.030, segs=8)
    b.cyl("well_engine", (0.14, 0.0, 0.56), (-0.10, 0.0, 0.42), 0.030, 0.030, segs=8)
    # tank
    b.ellipsoid("well_paint", (0.22, 0.0, 0.80), (0.30, 0.165, 0.135), segs=18, rings=10)
    b.ellipsoid("well_jersey", (0.22, 0.0, 0.805), (0.17, 0.172, 0.10), segs=14, rings=8)  # white side flash
    b.ellipsoid("well_paint", (0.22, 0.0, 0.81), (0.30, 0.045, 0.139), segs=14, rings=8)   # red stripe on top
    # seat + tail
    b.box("well_leather", (0.58, 0.26, 0.075), (-0.24, 0.0, 0.835))
    b.box("well_paint", (0.26, 0.22, 0.10), (-0.585, 0.0, 0.845))
    b.box("well_tail", (0.04, 0.14, 0.055), (-0.725, 0.0, 0.865))
    b.box("well_helmet", (0.025, 0.17, 0.12), (-0.745, 0.0, 0.74))
    _arc_fender(b, "well_paint", RA, 0.345, 0.375, 32.0, 148.0, 5, 0.095)
    _arc_fender(b, "well_paint", FA, 0.340, 0.360, 38.0, 132.0, 4, 0.075)
    # swingarm + shocks
    for sy in (-1, 1):
        b.cyl("well_engine", (-0.10, 0.125 * sy, 0.40), (RA[0], 0.10 * sy, RA[2]), 0.032, 0.030, segs=8)
        b.cyl("well_chrome", (-0.50, 0.135 * sy, 0.34), (-0.40, 0.135 * sy, 0.80), 0.028, 0.028, segs=8)
    # front fork
    for sy in (-1, 1):
        b.cyl("well_chrome", (FA[0], 0.095 * sy, FA[2]), (0.50, 0.095 * sy, 1.00), 0.024, 0.024, segs=8)
        b.cyl("well_alloy", (FA[0], 0.095 * sy, FA[2]), (0.61, 0.095 * sy, 0.60), 0.038, 0.036, segs=10)
    b.box("well_engine", (0.11, 0.27, 0.05), (0.505, 0.0, 0.99))
    b.box("well_engine", (0.10, 0.25, 0.045), (0.53, 0.0, 0.86))
    # handlebar + grips
    b.cyl("well_engine", (0.50, -0.37, 1.03), (0.50, 0.37, 1.03), 0.020, 0.020, segs=8)
    b.cyl("well_leather", (0.50, -0.385, 1.03), (0.50, -0.25, 1.03), 0.032, 0.032, segs=8)
    b.cyl("well_leather", (0.50, 0.25, 1.03), (0.50, 0.385, 1.03), 0.032, 0.032, segs=8)
    # headlight
    b.ellipsoid("well_chrome", (0.525, 0.0, 0.935), (0.075, 0.115, 0.115), segs=14, rings=8)
    b.ellipsoid("well_headlight", (0.575, 0.0, 0.935), (0.06, 0.098, 0.098), segs=14, rings=8)
    # exhaust
    b.cyl("well_chrome", (0.06, 0.165, 0.40), (-0.30, 0.19, 0.36), 0.036, 0.036, segs=10)
    b.cyl("well_chrome", (-0.30, 0.19, 0.36), (-0.94, 0.21, 0.44), 0.058, 0.052, segs=12)
    # foot pegs
    b.cyl("well_engine", (-0.14, -0.25, 0.34), (-0.14, 0.25, 0.34), 0.020, 0.020, segs=8)
    # gear/brake levers
    b.cyl("well_engine", (0.50, -0.25, 1.03), (0.60, -0.30, 1.015), 0.012, 0.012, segs=6)
    b.cyl("well_engine", (0.50, 0.25, 1.03), (0.60, 0.30, 1.015), 0.012, 0.012, segs=6)

    # ---- rider (seated, torso leaning toward the bars) ----
    b.ellipsoid("well_trousers", (-0.22, 0.0, 0.92), (0.17, 0.195, 0.135), segs=14, rings=8)
    b.ellipsoid("well_jersey", (-0.13, 0.0, 1.07), (0.165, 0.205, 0.21), segs=14, rings=9)
    b.ellipsoid("well_jersey", (-0.03, 0.0, 1.30), (0.16, 0.22, 0.22), segs=14, rings=9)
    b.ellipsoid("well_jersey2", (-0.03, 0.0, 1.30), (0.165, 0.075, 0.225), segs=12, rings=8)   # orange stripe
    b.ellipsoid("well_jersey", (0.00, 0.0, 1.42), (0.13, 0.245, 0.105), segs=12, rings=7)      # shoulders
    b.cyl("well_skin", (-0.01, 0.0, 1.44), (0.02, 0.0, 1.56), 0.055, 0.05, segs=10)
    # head + helmet
    b.ellipsoid("well_skin", (0.03, 0.0, 1.63), (0.105, 0.098, 0.12), segs=14, rings=9)
    b.ellipsoid("well_helmet", (0.02, 0.0, 1.675), (0.148, 0.138, 0.132), segs=18, rings=10)
    b.ellipsoid("well_stripe", (0.02, 0.0, 1.69), (0.15, 0.052, 0.13), segs=14, rings=8)
    b.ellipsoid("well_helmet", (0.105, 0.0, 1.605), (0.075, 0.112, 0.072), segs=14, rings=8)   # chin bar
    b.ellipsoid("well_visor", (0.118, 0.0, 1.665), (0.055, 0.105, 0.058), segs=14, rings=8)
    # legs
    for sy in (-1, 1):
        b.cyl("well_trousers", (-0.20, 0.14 * sy, 0.93), (0.10, 0.215 * sy, 0.74), 0.088, 0.068, segs=10)
        b.cyl("well_trousers", (0.10, 0.215 * sy, 0.74), (-0.05, 0.235 * sy, 0.40), 0.064, 0.050, segs=10)
        b.ellipsoid("well_leather", (-0.015, 0.235 * sy, 0.345), (0.13, 0.055, 0.06), segs=10, rings=6)
        b.ellipsoid("well_stripe", (0.10, 0.215 * sy, 0.74), (0.07, 0.07, 0.07), segs=8, rings=5)  # knee pad
    body = b.to_obj("well_bike_body", smooth_angle=50.0)
    body.location = (0.0, 0.0, 0.0)

    root = _new_empty("well_bike_root")
    body.parent = root
    wf = _build_wheel_obj("well_wheel_f", FA)
    wf.parent = root
    wr = _build_wheel_obj("well_wheel_r", RA)
    wr.parent = root
    al = _make_arm("well_arm_l", -1.0, raised=False)
    al.parent = root
    ar = _make_arm("well_arm_r", 1.0, raised=False)
    ar.parent = root
    aw = _make_arm("well_arm_wave", 1.0, raised=True)
    aw.parent = root
    aw.hide_render = True
    aw.hide_viewport = True
    S["objs"]["well_bike_root"] = root
    S["objs"]["well_bike_body"] = body
    S["objs"]["well_wheel_f"] = wf
    S["objs"]["well_wheel_r"] = wr
    S["objs"]["well_arm_l"] = al
    S["objs"]["well_arm_r"] = ar
    S["objs"]["well_arm_wave"] = aw
    return root


def build_well():
    ensure_mats()
    _build_ground()
    _build_well_shell()
    _build_bike()
    return S
