"""Launch film sets (new geometry; brakes/coaster modules are reused read-only).

Run-local coordinates everywhere: x lateral (+ = right), y forward (along the track), z up
with the rail tops on z = 0.  Every builder takes a frame E (local -> world).

  * launch set   E_L  : level straight launch track, stator trough (LSM stators), start-light
                        gantry, sensor pods, track lamps, train magnet bars.
  * x-ray set    E_X  : dark blueprint cutaway - two rows of permanent magnets + copper fin
                        (S8/S9).
  * split stage  E_S  : S10 payoff card - left = lit stators (power), right = fin between
                        permanent magnets (no power).
"""
import math

import bpy
from mathutils import Matrix, Vector

import l_common as L
from l_common import C, S
import c_track as CT
from c_materials import _make, _make_fx

# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def E_frame(x, y, z, rz_deg=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(rz_deg), 4, "Z")


def _at(E, s):
    return E @ Matrix.Translation((0.0, s, 0.0))


def _pt(name, loc, energy, color, radius=0.25):
    li = bpy.data.lights.new(name, "POINT")
    li.energy = float(energy)
    li.color = color
    li.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, li)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    S["objs"][name] = ob
    S.setdefault("l_lights", {})[name] = {"ob": ob, "energy": float(energy), "color": color}
    return ob


def _grp(ob):
    S.setdefault("groups", {}).setdefault("launch", []).append(ob)
    return ob


# ---------------------------------------------------------------------------
# materials
# ---------------------------------------------------------------------------
def ensure_mats():
    M = S["mats"]
    M["l_core"] = _make("l_core", "#2b3038", rough=0.42, metal=0.72, coat=0.15, coat_rough=0.1)
    M["l_bar_steel"] = _make("l_bar_steel", "#3a4150", rough=0.34, metal=0.8, coat=0.2, coat_rough=0.1)
    for i in range(L.STATOR_N):
        M["l_stator_%03d" % i] = _make("l_stator_%03d" % i, "#b86a3c", rough=0.34, metal=0.55,
                                       coat=0.15, coat_rough=0.1, emission="#22d4ff",
                                       emission_strength=0.0)
    M["l_sig_red"] = _make("l_sig_red", "#3a0906", rough=0.25, emission="#ff2a1a", emission_strength=14.0)
    M["l_sig_amber"] = _make("l_sig_amber", "#3a2606", rough=0.25, emission="#ffb020", emission_strength=0.0)
    M["l_sig_green"] = _make("l_sig_green", "#063a12", rough=0.25, emission="#38ff6e", emission_strength=0.0)
    M["l_sig_body"] = _make("l_sig_body", "#14171d", rough=0.5, coat=0.2)
    M["l_lamp_bulb"] = _make("l_lamp_bulb", "#4a4438", rough=0.3, emission="#ffd08a", emission_strength=10.0)
    M["l_pole"] = _make("l_pole", "#0f5e6b", rough=0.34, metal=0.3, coat=0.3, coat_rough=0.1)
    for i in range(6):
        M["l_pod_led_%d" % i] = _make("l_pod_led_%d" % i, "#0d3038", rough=0.3, emission="#8ff2ff",
                                      emission_strength=0.0)
    M["l_stator_arc"] = _make_fx("l_stator_arc", "#eaffff", 0.0)
    # x-ray + split stage
    M["x_arc"] = _make_fx("x_arc", "#ff8a1e", 0.0)
    M["x_field"] = _make_fx("x_field", "#3fd8ff", 0.0)
    M["s_divider"] = _make("s_divider", "#04060b", rough=0.7)
    M["s_bg"] = _make("s_bg", "#081326", rough=0.85)
    M["s_floor"] = _make("s_floor", "#0a1628", rough=0.55, metal=0.2, coat=0.3, coat_rough=0.15)
    return M


# ---------------------------------------------------------------------------
# launch set: rails / ties / columns / stators
# ---------------------------------------------------------------------------
def build_track_piece(E, s0, s1, prefix, columns=True, light_rails=True):
    """Rails, ties (+ arms), optional columns and the flat trough (no spine, no chain)."""
    M = S["mats"]
    grp = S.setdefault("groups", {}).setdefault("launch", [])

    for side, nm in ((1, "rail_right"), (-1, "rail_left")):
        pts = []
        s = s0
        while s <= s1 + 1e-6:
            pts.append(E @ Vector((side * C.GAUGE_HALF, s, C.RAIL_CZ)))
            s += 0.20
        grp.append(CT._rail_curve_open(prefix + nm, pts, M["rail"], C.RAIL_R))

    verts, faces = [], []
    s = s0 + 0.35
    while s < s1:
        Mx = _at(E, s)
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
            Lm = Matrix(((xax.x, yax.x, zax.x, mid.x),
                         (xax.y, yax.y, zax.y, mid.y),
                         (xax.z, yax.z, zax.z, mid.z),
                         (0, 0, 0, 1)))
            CT.add_box(verts, faces, Mx @ Lm, (0.085, 0.105, ln))
        s += 1.24
    ties = CT.mesh_obj(prefix + "ties", verts, faces, M["spine"], recalc_normals=True)
    mod = ties.modifiers.new("bevel", "BEVEL")
    mod.width = 0.016
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ties.data.shade_smooth()
    ties.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(ties)

    if columns:
        verts, faces = [], []
        s = s0 + 3.0
        zb = -(L.LZ + 1.6)
        while s < s1 - 1.0:
            p0 = E @ Vector((0.0, s, zb))
            p1 = E @ Vector((0.0, s, -0.74))
            CT.add_cyl(verts, faces, (p0.x, p0.y, p0.z), (p1.x, p1.y, p1.z), 0.22, 0.16, segs=24)
            Mx = _at(E, s)
            CT.add_box(verts, faces, Mx, (0.84, 0.48, 0.18), center=(0.0, 0.0, -0.70))
            CT.add_box(verts, faces, Mx, (1.36, 0.16, 0.10), center=(0.0, 0.0, -0.79))
            s += 6.2
        cols = CT.mesh_obj(prefix + "columns", verts, faces, M["teal"])
        mod = cols.modifiers.new("bevel", "BEVEL")
        mod.width = 0.02
        mod.segments = 2
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(40)
        cols.data.shade_smooth()
        cols.data.set_sharp_from_angle(angle=math.radians(40))
        grp.append(cols)


def build_stators(E, s0, s1, name, first_index=0):
    """Stator blocks between the rails: dark steel core + per-group emissive copper pole cap."""
    n = int(round((s1 - s0) / L.STATOR_PITCH))
    pitch = (s1 - s0) / n
    boxes = []
    for i in range(n):
        s_i = s0 + (i + 0.5) * pitch
        Mx = _at(E, s_i)
        g = (first_index + i) % L.STATOR_N
        # core: sits on the tie top (-0.4575), 0.20 tall -> top -0.2575
        boxes.append(("l_core", Mx, (0.46, pitch - 0.075, 0.20), (0.0, 0.0, -0.3575)))
        # copper pole cap -> top at GAP_TOP (-0.2175)
        boxes.append(("l_stator_%03d" % g, Mx, (0.44, pitch - 0.10, 0.040), (0.0, 0.0, -0.2375)))
        # two thin coil side cheeks (dark) so the cap reads as a coil window
        for sx in (-1, 1):
            boxes.append(("l_core", Mx, (0.03, pitch - 0.10, 0.034), (sx * 0.205, 0.0, -0.240)))
    ob = CT.add_boxes_multi(name, boxes, bevel=0.007, smooth_angle=38.0)
    S.setdefault("groups", {}).setdefault("launch", []).append(ob)
    return ob


def build_gantry(E):
    """Start-light gantry at GANTRY_S: two posts, cross beam, signal head with 3 lenses."""
    M = S["mats"]
    grp = S.setdefault("groups", {}).setdefault("launch", [])
    sg = L.GANTRY_S
    boxes = []
    for sx in (-1, 1):
        boxes.append(("l_pole", E, (0.13, 0.13, 3.9), (sx * 1.62, sg, 1.25)))
        boxes.append(("l_pole", E, (0.34, 0.34, 0.10), (sx * 1.62, sg, -0.44)))
        # diagonal brace to the cross beam
        boxes.append(("l_pole", E, (0.07, 0.07, 0.86), (sx * 1.38, sg, 2.78)))
    boxes.append(("l_pole", E, (3.42, 0.16, 0.22), (0.0, sg, 3.16)))
    boxes.append(("l_sig_body", E, (0.56, 0.26, 1.06), (0.0, sg, 2.55)))
    boxes.append(("l_sig_body", E, (0.16, 0.12, 0.12), (0.0, sg, 3.04)))
    ob = CT.add_boxes_multi("launch_gantry", boxes, bevel=0.012, smooth_angle=38.0)
    grp.append(ob)
    # three lenses facing +Y (towards the S1 camera)
    for nm, mat, z in (("sig_red", "l_sig_red", 2.80), ("sig_amber", "l_sig_amber", 2.55),
                       ("sig_green", "l_sig_green", 2.30)):
        verts, faces = [], []
        p0 = E @ Vector((0.0, sg + 0.125, z))
        p1 = E @ Vector((0.0, sg + 0.185, z))
        CT.add_cyl(verts, faces, p0, p1, 0.115, 0.105, segs=24)
        # visor hood
        CT.add_box(verts, faces, E, (0.30, 0.10, 0.035), center=(0.0, sg + 0.185, z + 0.135))
        lens = CT.mesh_obj("launch_" + nm, verts, faces, M[mat])
        grp.append(lens)


def build_lamps(E):
    """Track lamp posts along the launch run (emissive heads + three warm point lights)."""
    M = S["mats"]
    grp = S.setdefault("groups", {}).setdefault("launch", [])
    ss = [4.5, 18.5, 32.5, 46.5, 60.5, 74.5, 88.5]
    vp, fp = [], []
    vh, fh = [], []
    zb = -(L.LZ + 1.6)
    for k, s in enumerate(ss):
        side = 1 if k % 2 == 0 else -1
        x = side * 2.15
        p0 = E @ Vector((x, s, zb))
        p1 = E @ Vector((x, s, 2.52))
        CT.add_cyl(vp, fp, p0, p1, 0.065, 0.05, segs=14)
        Mx = _at(E, s)
        CT.add_box(vp, fp, Mx, (0.62, 0.07, 0.07), center=(x - side * 0.29, 0.0, 2.52))
        CT.add_box(vp, fp, Mx, (0.20, 0.20, 0.12), center=(x, 0.0, 2.50))
        CT.add_box(vh, fh, Mx, (0.30, 0.22, 0.055), center=(x - side * 0.50, 0.0, 2.47))
    posts = CT.mesh_obj("launch_lamp_posts", vp, fp, M["l_pole"])
    grp.append(posts)
    heads = CT.mesh_obj("launch_lamp_heads", vh, fh, M["l_lamp_bulb"])
    grp.append(heads)
    # practical warm lights at three of the lamps
    S["l_lamp_pts"] = []
    for k in (1, 3, 5):
        side = 1 if k % 2 == 0 else -1
        pos = E @ Vector((side * 2.15 - side * 0.50, ss[k], 2.30))
        S["l_lamp_pts"].append(_pt("l_lamp_pt_%d" % k, pos, 160.0, (1.0, 0.74, 0.46), 0.22))


def build_pods(E):
    """Sensor pods on select ties (S5): body + per-pod emissive LED dome."""
    M = S["mats"]
    grp = S.setdefault("groups", {}).setdefault("launch", [])
    ss = [23.4, 27.0, 30.6, 34.2, 37.8, 41.4]
    S["l_pod_s"] = ss
    boxes = []
    for i, s in enumerate(ss):
        Mx = _at(E, s)
        x = -0.41
        boxes.append(("gunmetal", Mx, (0.12, 0.22, 0.11), (x, 0.0, -0.402)))
        boxes.append(("l_pod_led_%d" % i, Mx, (0.075, 0.13, 0.05), (x, 0.0, -0.330)))
        boxes.append(("l_core", Mx, (0.16, 0.26, 0.03), (x, 0.0, -0.450)))
    ob = CT.add_boxes_multi("launch_pods", boxes, bevel=0.008, smooth_angle=38.0)
    grp.append(ob)
    return ob


def build_stator_arcs():
    """A few thin field arcs across the drive air gap, riding with the hero car (S4)."""
    M = S["mats"]
    grp = S.setdefault("groups", {}).setdefault("launch", [])
    verts, faces = [], []
    z0, z1 = L.GAP_TOP + 0.004, L.BAR_BOT - 0.004
    for k, y in enumerate((-0.52, -0.06, 0.42)):
        for j in range(7):
            a = j / 7.0
            b = (j + 1) / 7.0
            def pt(t):
                zz = C.lerp(z0, z1, t)
                yy = y + 0.10 * math.sin(math.pi * t) * (1 if k % 2 == 0 else -1)
                xx = 0.09 * math.sin(math.pi * t) * (1 if k == 1 else -1)
                return (xx, yy, zz)
            CT.add_cyl(verts, faces, pt(a), pt(b), 0.008, 0.008, segs=6)
    ob = CT.mesh_obj("launch_stator_arcs", verts, faces, M["l_stator_arc"])
    car0 = S["train"]["cars"][0]["root"]
    ob.parent = car0
    grp.append(ob)
    S["l_arcs"] = ob
    return ob


def build_train_bars():
    """Magnet bars (the moving half of the linear motor) under both cars."""
    grp = S.setdefault("groups", {}).setdefault("launch", [])
    for ci, car in enumerate(S["train"]["cars"]):
        boxes = []
        I = Matrix.Identity(4)
        boxes.append(("l_bar_steel", I, (0.40, 2.00, 0.051), (0.0, 0.0, -0.1405)))
        for k in range(10):
            y = -0.90 + 0.10 + k * 0.20
            boxes.append(("mag_N" if k % 2 == 0 else "mag_S", I, (0.30, 0.168, 0.012),
                          (0.0, y, -0.1715)))
        for sx in (-0.13, 0.13):
            for sy in (-0.72, 0.72):
                boxes.append(("alloy", I, (0.06, 0.10, 0.30), (sx, sy, -0.01)))
        ob = CT.add_boxes_multi("launch_bar_car%d" % ci, boxes, bevel=0.008, smooth_angle=38.0)
        ob.parent = car["root"]
        grp.append(ob)


def build_launch_set():
    E = E_frame(L.LX, L.LY, L.LZ)
    S["l_E"] = E
    build_track_piece(E, 0.0, L.LAUNCH_LEN, "launch_")
    build_stators(E, L.STATOR_S0, L.STATOR_S1, "launch_stators")
    build_gantry(E)
    build_lamps(E)
    build_pods(E)
    build_train_bars()
    # the train hangs its brake fins only in the x-ray set
    for ob in bpy.data.objects:
        if ob.name.endswith("_brake_fin"):
            ob.hide_render = True
    return E


# ---------------------------------------------------------------------------
# x-ray brake set (S8/S9)
# ---------------------------------------------------------------------------
def _magnet_rows(E, s0, s1, name, with_base=True, base_w=1.30, base_ext=0.8):
    M = S["mats"]
    nblk = int(round((s1 - s0) / L.XRAY_PITCH))
    pitch = (s1 - s0) / nblk
    boxes = []
    for i in range(nblk):
        si = s0 + (i + 0.5) * pitch
        Mx = _at(E, si)
        for sx in (-1, 1):
            xrow = sx * C.MAG_X
            boxes.append(("mag_body", Mx, C.MAG_BLOCK, (xrow, 0.0, C.MAG_Z)))
            for cy in (-0.084, 0.084):
                boxes.append(("mag_nickel", Mx, C.MAG_CAP, (xrow, cy, C.MAG_Z)))
            north = ((i + (0 if sx < 0 else 1)) % 2 == 0)
            boxes.append(("mag_N" if north else "mag_S", Mx, C.MAG_BAND, (xrow, 0.0, C.MAG_Z)))
            boxes.append(("mag_body", Mx, (0.112, pitch + 0.004, 0.075), (xrow, 0.0, -0.300)))
        boxes.append(("graphite", Mx, (0.470, pitch + 0.006, 0.085), (0.0, 0.0, -0.420)))
    for se in (s0 - 0.10, s1 + 0.10):
        Mx = _at(E, se)
        boxes.append(("gunmetal", Mx, (0.50, 0.20, 0.16), (0.0, 0.0, -0.355)))
        boxes.append(("gunmetal", Mx, (0.50, 0.06, 0.36), (0.0, 0.0, -0.275)))
    if with_base:
        Mx = _at(E, 0.5 * (s0 + s1))
        boxes.append(("graphite", Mx, (base_w, (s1 - s0) + 2.0 * base_ext, 0.10), (0.0, 0.0, -0.52)))
    ob = CT.add_boxes_multi(name, boxes, bevel=0.010, smooth_angle=38.0)
    S.setdefault("groups", {}).setdefault("launch", []).append(ob)
    return ob


def _fin_geo(name):
    """Copper fin + slim hanger, local coords (fin centre at origin; fin plate in the y-z plane)."""
    I = Matrix.Identity(4)
    boxes = [
        ("copper_fin", I, (0.032, 0.90, 0.38), (0.0, 0.0, -0.14)),
        ("alloy", I, (0.046, 0.06, 0.40), (0.0, 0.45, -0.14)),
        ("alloy", I, (0.046, 0.06, 0.40), (0.0, -0.45, -0.14)),
        ("alloy", I, (0.05, 0.16, 0.20), (0.0, 0.0, 0.125)),
        ("gunmetal", I, (0.09, 0.34, 0.055), (0.0, 0.0, 0.245)),
    ]
    ob = CT.add_boxes_multi(name, boxes, bevel=0.008, smooth_angle=38.0)
    S.setdefault("groups", {}).setdefault("launch", []).append(ob)
    return ob


def build_xray_set():
    Ex = E_frame(L.XRAY_X, L.XRAY_Y, L.XRAY_Z)
    S["l_EX"] = Ex
    _magnet_rows(Ex, L.XRAY_MAG_S0, L.XRAY_MAG_S1, "xray_magnets", with_base=True)
    fin = _fin_geo("xray_fin")
    S["l_xfin"] = fin
    # drag arcs (S9): trailing arcs peeling back off the fin faces, parented to the fin
    verts, faces = [], []
    for sgn in (-1, 1):
        pts = []
        for j in range(6):
            a = j / 5.0
            pts.append((sgn * (0.022 + 0.10 * a), -0.20 - 0.62 * a * a, -0.02 - 0.10 * a + 0.06 * math.sin(math.pi * a)))
        for j in range(5):
            CT.add_cyl(verts, faces, pts[j], pts[j + 1], 0.017 - 0.0018 * j, 0.015 - 0.0018 * j, segs=8)
    arcs = CT.mesh_obj("xray_arcs", verts, faces, S["mats"]["x_arc"])
    arcs.parent = fin
    S.setdefault("groups", {}).setdefault("launch", []).append(arcs)
    S["l_xarcs"] = arcs

    # practical lights for the dark blueprint set; they ride with the fin (see l_scene)
    S["l_xray_lights"] = [
        _pt("xray_key", Ex @ Vector((1.15, L.fin_x(500) + 1.3, 0.75)), 380.0, (0.72, 0.90, 1.0), 0.35),
        _pt("xray_rim", Ex @ Vector((-0.95, L.fin_x(500) - 0.9, 0.10)), 240.0, (1.0, 0.62, 0.34), 0.3),
        _pt("xray_fill", Ex @ Vector((0.0, L.fin_x(500) + 2.6, 0.55)), 110.0, (0.55, 0.78, 1.0), 0.45),
    ]
    return Ex


# ---------------------------------------------------------------------------
# split payoff stage (S10)
# ---------------------------------------------------------------------------
def build_split_set():
    """S10 payoff card: two parallel panels receding along +Y, left = launch (power on),
    right = brake (fin between permanent magnets, no power), with a thin divider between."""
    Sx = E_frame(L.SPLIT_X, L.SPLIT_Y, L.SPLIT_Z)
    S["l_ES"] = Sx
    el = E_frame(L.SPLIT_X - 1.0, L.SPLIT_Y, L.SPLIT_Z)
    er = E_frame(L.SPLIT_X + 1.0, L.SPLIT_Y, L.SPLIT_Z)
    S["l_ESL"], S["l_ESR"] = el, er
    grp = S.setdefault("groups", {}).setdefault("launch", [])

    # ---- left panel: lit launch stators (power on) ----
    build_track_piece(el, 0.0, L.SPLIT_PANEL_LEN, "split_", columns=False)
    build_stators(el, 0.06, L.SPLIT_PANEL_LEN - 0.06, "split_stators")
    boxes = [("graphite", el, (1.24, L.SPLIT_PANEL_LEN + 0.2, 0.10), (0.0, 0.5 * L.SPLIT_PANEL_LEN, -0.56))]
    slab = CT.add_boxes_multi("split_slab", boxes, bevel=0.008, smooth_angle=38.0)
    grp.append(slab)

    # ---- right panel: fin gliding between permanent magnets (no power) ----
    _magnet_rows(er, 0.08, L.SPLIT_PANEL_LEN - 0.06, "split_magnets", with_base=True,
                 base_w=1.16, base_ext=0.35)
    fin = _fin_geo("split_fin")
    S["l_sfin"] = fin

    # ---- divider + backdrop + floor ----
    boxes = [("s_divider", Sx, (0.07, 3.7, 1.5), (0.0, 1.55, 0.20))]
    div = CT.add_boxes_multi("split_divider", boxes, bevel=0.0, smooth_angle=38.0)
    grp.append(div)
    boxes = [("s_bg", Sx, (9.0, 0.12, 9.0), (0.0, 4.7, 1.6)),
             ("s_floor", Sx, (9.0, 10.0, 0.10), (0.0, 1.3, -0.66))]
    bg = CT.add_boxes_multi("split_backdrop", boxes, bevel=0.0, smooth_angle=38.0)
    grp.append(bg)

    S["l_split_lights"] = [
        _pt("split_key_l", Sx @ Vector((-2.1, -0.9, 1.7)), 520.0, (1.0, 0.86, 0.66), 0.45),
        _pt("split_key_r", Sx @ Vector((2.1, -0.9, 1.7)), 420.0, (0.72, 0.9, 1.0), 0.45),
        _pt("split_top", Sx @ Vector((0.0, 2.2, 2.5)), 55.0, (1.0, 1.0, 1.0), 0.55),
    ]
    return Sx


def build_all_sets():
    ensure_mats()
    build_launch_set()
    build_stator_arcs()
    build_xray_set()
    build_split_set()
    # hide the x-ray + split stages until their shots (apply_frame toggles them)
    _show(["xray_", "split_"], False)
    _show(["launch_", "car0_launch_bar", "car1_launch_bar"], True)
    return S


def _show(prefixes, on):
    """render-visibility toggle for the active set (keeps Cycles light per frame)."""
    for ob in bpy.data.objects:
        if any(ob.name.startswith(p) for p in prefixes):
            ob.hide_render = not on
            ob.hide_viewport = not on


def show_set(tag):
    """tag: 'launch' | 'xray' | 'split'."""
    launch_names = ("launch_", "car0_launch_bar", "car1_launch_bar")
    for ob in bpy.data.objects:
        n = ob.name
        if n.endswith("_brake_fin") or n in ("l_stator_arcs",):
            continue
        is_launch = n.startswith(launch_names)
        is_xray = n.startswith("xray_")
        is_split = n.startswith("split_")
        if not (is_launch or is_xray or is_split):
            continue
        vis = (tag == "launch" and is_launch) or (tag == "xray" and is_xray) or (tag == "split" and is_split)
        if is_launch and n in ("launch_stator_arcs",):
            vis = (tag == "launch")
        ob.hide_render = not vis
        ob.hide_viewport = not vis
    # arcs + xray fin stay hidden unless their set is active
    for key, tags in (("l_arcs", ("launch",)), ("l_xfin", ("xray",)), ("l_xarcs", ("xray",)),
                      ("l_sfin", ("split",))):
        ob = S.get(key)
        if ob is not None:
            vis = tag in tags
            if key == "l_arcs":
                vis = vis and (S.get("l_arcs_on", 0.0) > 0.0)
            ob.hide_render = not vis
            ob.hide_viewport = not vis
    for nm in ("xray_key", "xray_rim", "xray_fill"):
        ob = S["objs"].get(nm)
        if ob is not None:
            ob.hide_render = tag != "xray"
    for nm in ("split_key_l", "split_key_r", "split_top"):
        ob = S["objs"].get(nm)
        if ob is not None:
            ob.hide_render = tag != "split"
