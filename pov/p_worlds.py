"""Set builders for the falling-POV film, part 1: rooftop (S1) and cloud deck (S2)."""
import math

import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

import p_common as C
import p_core as K
from p_core import S


def new_coll(name):
    coll = bpy.data.collections.new(name)
    S["scene"].collection.children.link(coll)
    S["colls"][name] = coll
    return coll


def add_building(name, x0, x1, y0, y1, z0, z1, mat, coll, k=1.0 / 24.0):
    """Box whose four walls have UVs in metres * k (u along the wall, v = z*k)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    vs = [bm.verts.new((x, y, z0)) for x, y in corners] + [bm.verts.new((x, y, z1)) for x, y in corners]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    for a, b, c, d in faces:
        f = bm.faces.new((vs[a], vs[b], vs[c], vs[d]))
        pa, pb, pc, pd = [Vector(vs[i].co) for i in (a, b, c, d)]
        w = (pb - pa).length
        uv = [(0, 0), (w * k, 0), (w * k, (z1 - z0) * k), (0, (z1 - z0) * k)]
        for loop, t in zip(f.loops, uv):
            loop[uvl].uv = t
    ob = K.mesh_from_bm(name, bm, mat, coll)
    return ob


def _parent(ob, root):
    ob.parent = root
    return ob


# =========================================================================== S1  ROOFTOP
def build_roof():
    X = C.SET_X["roof"]
    coll = new_coll("set_roof")
    I = S["imgs"]

    m_roof = K.mat_image("r_roof", I["gravel"], rough=0.92, spec=0.25, tint=(1.12, 1.04, 0.90), uv_scale=(7, 7, 7))
    m_cop = K.mat_image("r_coping", I["gravel"], rough=0.82, spec=0.35, tint=(1.35, 1.33, 1.30), uv_scale=(8, 8, 8))
    m_fac = K.mat_image("r_facade", I["facade"], rough=0.42, spec=0.5, tint=(1.10, 1.02, 0.90))
    m_street = K.mat_image("r_street", I["street"], rough=0.85, spec=0.2)
    m_ground = K.mat_image("r_ground", I["patchwork"], rough=0.9, spec=0.1, tint=(0.66, 0.60, 0.50))
    m_walk = K.mat_plain("r_walk", (0.44, 0.44, 0.43), rough=0.85)
    m_edge = K.mat_plain("r_edge", (0.52, 0.52, 0.50), rough=0.8)
    m_metal = K.mat_plain("r_metal", (0.30, 0.32, 0.35), rough=0.45, metal=0.6)
    m_dark = K.mat_plain("r_dark", (0.06, 0.065, 0.075), rough=0.6)
    m_sole = K.mat_plain("r_sole", (0.82, 0.82, 0.80), rough=0.55)
    m_shoe = K.mat_plain("r_shoe", (0.88, 0.88, 0.86), rough=0.6)
    m_shoe_acc = K.mat_plain("r_shoe_acc", (0.10, 0.11, 0.14), rough=0.55)
    m_jeans = K.mat_plain("r_jeans", (0.08, 0.12, 0.24), rough=0.9)
    m_sock = K.mat_plain("r_sock", (0.80, 0.80, 0.78), rough=0.9)
    m_rock = K.mat_plain("r_rock", (0.55, 0.54, 0.52), rough=0.9)
    m_glove = K.mat_plain("r_glove", (0.055, 0.06, 0.075), rough=0.55)
    m_glove_tip = K.mat_plain("r_glovetip", (0.95, 0.48, 0.08), rough=0.6)
    m_sleeve = K.mat_plain("r_sleeve", (0.05, 0.09, 0.20), rough=0.85)
    m_band = K.mat_plain("r_band", (0.95, 0.62, 0.10), rough=0.7)
    m_pigeon = K.mat_plain("r_pigeon", (0.30, 0.34, 0.42), rough=0.75)
    m_pig_head = K.mat_plain("r_pighead", (0.16, 0.20, 0.28), rough=0.7)
    m_wing = K.mat_plain("r_wing", (0.52, 0.56, 0.64), rough=0.75)
    m_beak = K.mat_plain("r_beak", (0.90, 0.52, 0.16), rough=0.6)
    car_cols = {
        "taxi": K.mat_plain("r_taxi", (0.98, 0.72, 0.05), rough=0.3, spec=0.6),
        "white": K.mat_plain("r_carw", (0.85, 0.86, 0.88), rough=0.3, spec=0.6),
        "red": K.mat_plain("r_carr", (0.62, 0.07, 0.06), rough=0.3, spec=0.6),
        "blue": K.mat_plain("r_carb", (0.08, 0.18, 0.44), rough=0.3, spec=0.6),
        "silver": K.mat_plain("r_cars", (0.50, 0.52, 0.55), rough=0.3, spec=0.6),
        "glass": K.mat_plain("r_carg", (0.04, 0.06, 0.10), rough=0.12, spec=0.8),
    }

    # ---- building body + roof + curb (the ledge the hand grips)
    add_building("r_facade", X - 17.0, X + 17.0, 0.0, 0.7, -110.0, 0.0, m_fac, coll)
    K.add_box("r_slab", (X, 14.0, -0.3), (34.0, 28.0, 0.6), m_roof, coll)
    K.add_box("r_curb", (X, 0.20, 0.11), (34.0, 0.40, 0.22), m_cop, coll, bevel=0.03)
    K.add_box("r_curb_lip", (X, 0.025, 0.215), (34.0, 0.06, 0.022), m_edge, coll, bevel=0.008)

    # ---- street level
    K.add_plane_uv("r_street", X - 20.0, X + 20.0, -46.0, 0.0, -110.0, m_street, coll)
    K.add_plane_uv("r_ground_far", X - 520.0, X + 520.0, -620.0, 420.0, -111.0, m_ground, coll,
                   u_repeat=46.0, v_repeat=46.0)
    K.add_box("r_walk", (X, -0.86, -110.25), (40.0, 1.72, 0.30), m_walk, coll)
    K.add_box("r_walk_far", (X, -15.65, -110.25), (96.0, 2.70, 0.30), m_walk, coll)
    K.add_box("r_kerb", (X, -1.72, -110.14), (40.0, 0.06, 0.26), m_edge, coll)

    # ---- neighbour buildings (city canyon), with roofs + a few roof boxes
    NB = [
        # flanks of our own block (tall canyon walls at the frame edges)
        (-42, -22, -34, 10, -26), (22, 42, -34, 10, -14), (-66, -45, -40, 2, -30), (45, 66, -42, 0, -34),
        # across the street: kept low so the road, cars and far ground read from the ledge
        (-18, 16, -60, -36, -98), (18, 42, -68, -38, -92), (-42, -20, -72, -40, -96),
        (-26, 10, -100, -72, -97), (12, 44, -104, -76, -99), (-56, -28, -110, -78, -95),
        (46, 76, -104, -72, -96), (-20, 18, -140, -110, -98), (24, 58, -146, -110, -95),
        (-62, -26, -148, -116, -96), (60, 94, -146, -108, -94), (-94, -66, -108, -70, -95),
        # distant mid-rises for the far skyline
        (-40, -6, -190, -150, -58), (8, 44, -196, -150, -50), (48, 86, -186, -146, -62),
        (-88, -50, -196, -152, -64), (-6, 30, -256, -212, -70), (40, 80, -262, -214, -66),
        (-70, -30, -270, -222, -72), (86, 124, -240, -196, -70), (-130, -92, -180, -130, -65),
        (100, 140, -130, -86, -70),
    ]
    for i, (x0, x1, y0, y1, top) in enumerate(NB):
        add_building("r_nb_%02d" % i, X + x0, X + x1, y0, y1, -111.0, top, m_fac, coll)
        K.add_box("r_nb_roof_%02d" % i, (X + (x0 + x1) * 0.5, (y0 + y1) * 0.5, top + 0.25),
                  (x1 - x0 + 0.4, y1 - y0 + 0.4, 0.5), m_walk if i % 3 else m_dark, coll)
        if i < 10:
            cx = X + x0 + (x1 - x0) * 0.35
            K.add_box("r_nb_hvac_%02d" % i, (cx, y0 + (y1 - y0) * 0.4, top + 0.5 + 1.1),
                      (3.2, 2.4, 2.2), m_metal, coll)
            K.add_box("r_nb_hvac2_%02d" % i, (X + x0 + (x1 - x0) * 0.7, y0 + (y1 - y0) * 0.7, top + 0.5 + 0.8),
                      (2.0, 2.0, 1.6), m_metal, coll)

    # ---- cars on the road (heading +x on the near lanes, -x on the far lanes)
    cars = [
        (6.5, -3.3, 0.0, "taxi", True), (-9.5, -3.2, 0.0, "white", False), (-2.2, -6.1, 0.0, "taxi", True),
        (12.8, -6.3, 0.0, "blue", False), (-15.2, -3.4, 0.0, "silver", False),
        (3.0, -9.9, math.pi, "red", False), (-6.0, -12.9, math.pi, "taxi", True), (10.5, -12.8, math.pi, "white", False),
        (-12.5, -9.8, math.pi, "blue", False), (17.0, -12.9, math.pi, "silver", False), (1.0, -12.9, math.pi, "taxi", True),
        (-17.4, -9.8, math.pi, "white", False),
    ]
    for i, (cx, cy, rot, col, taxi) in enumerate(cars):
        root = bpy.data.objects.new("r_car_%02d" % i, None)
        coll.objects.link(root)
        root.location = (X + cx, cy, -110.0)
        root.rotation_euler = (0.0, 0.0, rot)
        body = K.add_box("r_car_body_%02d" % i, (0, 0, 0.62), (4.5, 1.82, 0.86), car_cols[col], coll, bevel=0.14)
        cabin = K.add_box("r_car_cab_%02d" % i, (-0.15, 0, 1.24), (2.3, 1.62, 0.62), car_cols["glass"], coll, bevel=0.16)
        roof = K.add_box("r_car_roof_%02d" % i, (-0.15, 0, 1.57), (1.9, 1.5, 0.08), car_cols[col], coll, bevel=0.03)
        _parent(body, root); _parent(cabin, root); _parent(roof, root)
        if taxi:
            sign = K.add_box("r_car_sign_%02d" % i, (-0.1, 0, 1.68), (0.55, 0.28, 0.16), car_cols["white"], coll, bevel=0.04)
            _parent(sign, root)

    # a few street trees + lamp posts on the far sidewalk
    m_tree = K.mat_plain("r_tree", (0.12, 0.26, 0.10), rough=0.9)
    m_trunk = K.mat_plain("r_trunk", (0.20, 0.14, 0.09), rough=0.9)
    for i, tx in enumerate((-13.0, -3.0, 6.0, 15.0)):
        K.add_ico("r_tree_%d" % i, (X + tx, -16.2, -105.2), 2.6, m_tree, coll, subdiv=2, scale=(1.0, 1.0, 0.85))
        K.add_cyl("r_trunk_%d" % i, (X + tx, -16.2, -110.0), (X + tx, -16.2, -106.2), 0.22, 0.16, m_trunk, coll, seg=8)

    # ---- rooftop props near the ledge
    K.add_box("r_hvac", (X - 2.6, 1.9, 0.48), (1.5, 1.15, 0.96), m_metal, coll, bevel=0.05)
    K.add_cyl("r_hvac_fan", (X - 2.6, 1.9, 0.96), (X - 2.6, 1.9, 1.10), 0.42, 0.42, m_dark, coll, seg=24)
    K.add_cyl("r_vent", (X + 3.1, 2.7, 0.0), (X + 3.1, 2.7, 0.85), 0.26, 0.26, m_metal, coll, seg=18)
    K.add_cyl("r_vent_cap", (X + 3.1, 2.7, 0.85), (X + 3.1, 2.7, 0.95), 0.36, 0.20, m_metal, coll, seg=18)

    # ---- the POV body: trainer on the ledge + jeans leg (nudges the pebble)
    foot = bpy.data.objects.new("r_foot", None)
    coll.objects.link(foot)
    foot.location = (0.0, 0.0, 0.0)
    parts = []
    parts.append(K.add_box("r_sole", (X - 0.13, 0.30, 0.245), (0.115, 0.37, 0.05), m_sole, coll, bevel=0.02, rot_z=-0.10))
    parts.append(K.add_sphere("r_upper", (X - 0.135, 0.30, 0.30), 1.0, m_shoe, coll, seg=24, rings=12,
                              scale=(0.108, 0.31, 0.078)))
    parts.append(K.add_sphere("r_toecap", (X - 0.122, 0.075, 0.288), 1.0, m_shoe_acc, coll, seg=20, rings=10,
                              scale=(0.098, 0.105, 0.060)))
    parts.append(K.add_sphere("r_heel", (X - 0.14, 0.56, 0.31), 1.0, m_shoe_acc, coll, seg=20, rings=10,
                              scale=(0.10, 0.08, 0.075)))
    for k in range(3):
        parts.append(K.add_box("r_lace_%d" % k, (X - 0.13, 0.26 + 0.075 * k, 0.358 - 0.006 * k),
                               (0.085, 0.022, 0.018), m_shoe_acc, coll, bevel=0.006))
    parts.append(K.add_cyl("r_sock", (X - 0.14, 0.54, 0.32), (X - 0.14, 0.58, 0.48), 0.085, 0.085, m_sock, coll, seg=18))
    parts.append(K.add_cyl("r_jeans", (X - 0.14, 0.57, 0.45), (X - 0.142, 0.595, 0.515), 0.098, 0.100, m_jeans, coll, seg=20))
    for p in parts:
        _parent(p, foot)
    S["r_foot"] = foot

    # pebble
    peb = K.add_ico("r_pebble", (X - 0.035, 0.032, 0.268), 0.05, m_rock, coll, subdiv=1, smooth=False,
                    scale=(1.0, 0.9, 0.72))
    S["r_pebble"] = peb

    # ---- pigeon (root + parts)
    pg = bpy.data.objects.new("r_pigeon", None)
    coll.objects.link(pg)
    pg.location = (X - 0.60, 0.24, 0.275)
    body = K.add_sphere("r_pg_body", (0, 0, 0), 1.0, m_pigeon, coll, seg=20, rings=10, scale=(0.085, 0.15, 0.075))
    neck = K.add_sphere("r_pg_neck", (0, 0.10, 0.05), 0.045, m_pig_head, coll, seg=16, rings=8, scale=(1, 1.2, 1.1))
    head = K.add_sphere("r_pg_head", (0, 0.145, 0.085), 0.04, m_pig_head, coll, seg=16, rings=8)
    beak = K.add_cyl("r_pg_beak", (0, 0.175, 0.083), (0, 0.225, 0.078), 0.014, 0.003, m_beak, coll, seg=8)
    tail = K.add_box("r_pg_tail", (0, -0.17, 0.012), (0.075, 0.17, 0.016), m_pig_head, coll, bevel=0.005)
    for p in (body, neck, head, beak, tail):
        _parent(p, pg)
    wings = []
    for sgn, nm in ((1.0, "L"), (-1.0, "R")):
        pv = bpy.data.objects.new("r_pg_wing_%s" % nm, None)
        coll.objects.link(pv)
        pv.parent = pg
        pv.location = (sgn * 0.045, 0.02, 0.045)
        w = K.add_box("r_pg_wingmesh_%s" % nm, (sgn * 0.17, -0.02, 0.0), (0.30, 0.15, 0.014), m_wing, coll, bevel=0.006)
        _parent(w, pv)
        wings.append((pv, sgn))
    S["r_pigeon"] = {"root": pg, "wings": wings}

    # ---- gloved hand gripping the coping (slides in during the lean, fingers flex)
    # root stays at the origin: parts are modelled in absolute set coords, and the root is
    # only ever translated by a delta (parked off-frame -> in place).
    hand = bpy.data.objects.new("r_hand", None)
    coll.objects.link(hand)
    HX = X + 0.28
    parts = []
    parts.append(K.add_box("r_palm", (HX, 0.155, 0.252), (0.105, 0.13, 0.05), m_glove, coll, bevel=0.016))
    fgr = bpy.data.objects.new("r_fingers", None)
    coll.objects.link(fgr)
    fgr.parent = hand
    fgr.location = (HX, 0.095, 0.255)          # hinge at the knuckles
    inv = Matrix.Translation(fgr.location).inverted()
    for k in range(4):
        fx = HX + 0.039 - 0.026 * k
        seg1 = K.add_cyl("r_fg1_%d" % k, (fx, 0.090, 0.254), (fx, 0.012, 0.250), 0.0135, 0.0125, m_glove, coll, seg=10)
        seg2 = K.add_cyl("r_fg2_%d" % k, (fx, 0.012, 0.250), (fx, -0.010, 0.196), 0.0125, 0.011, m_glove, coll, seg=10)
        tip = K.add_sphere("r_fgt_%d" % k, (fx, -0.012, 0.190), 0.0125, m_glove_tip, coll, seg=10, rings=6)
        for o in (seg1, seg2, tip):
            o.parent = fgr
            o.matrix_parent_inverse = inv
    parts.append(K.add_cyl("r_thumb", (HX - 0.058, 0.190, 0.262), (HX - 0.066, 0.100, 0.252), 0.015, 0.013, m_glove, coll, seg=10))
    parts.append(K.add_cyl("r_wrist", (HX, 0.215, 0.256), (HX + 0.10, 0.56, 0.34), 0.050, 0.062, m_glove, coll, seg=16))
    parts.append(K.add_cyl("r_arm", (HX + 0.10, 0.56, 0.34), (HX + 0.36, 1.30, 0.60), 0.066, 0.088, m_sleeve, coll, seg=18))
    parts.append(K.add_cyl("r_band", (HX + 0.115, 0.61, 0.36), (HX + 0.135, 0.665, 0.372), 0.070, 0.070, m_band, coll, seg=18))
    for o in parts:
        o.parent = hand
    S["r_hand"] = {"root": hand, "fingers": fgr, "band": parts[-1]}
    S["r_hand_park"] = (-1.6, 1.4, 1.6)
    S["roof_coll"] = coll
    return coll


# =========================================================================== S2  POV body (camera-attached arms)
def build_pov_body():
    """Camera-attached POV arms (gloved hands + navy sleeves) for the falling beats S2-S4.
    Modelled in camera-local space: the wrist empty is the origin, fingers point -Z (forward),
    the sleeve runs back/down (+Z) toward the shoulder.  p_scene.apply_body() poses the wrists
    every frame so the arms can flail, arch out, buffet and finally float away in vacuum."""
    cam = S["camera"]
    coll = new_coll("pov_body")
    m_glove = K.mat_plain("pb_glove", (0.045, 0.050, 0.065), rough=0.5, spec=0.5)
    m_tip = K.mat_plain("pb_tip", (0.95, 0.48, 0.08), rough=0.55)
    m_sleeve = K.mat_plain("pb_sleeve", (0.045, 0.075, 0.17), rough=0.85)
    m_cuff = K.mat_plain("pb_cuff", (0.95, 0.62, 0.10), rough=0.7)
    arms = {}
    for side, sg in (("L", 1.0), ("R", -1.0)):
        root = bpy.data.objects.new("pb_arm_%s" % side, None)
        coll.objects.link(root)
        root.empty_display_size = 0.02
        parts = []
        # palm (thin along Y = camera up), fingers along -Z
        parts.append(K.add_box("pb_palm_%s" % side, (0, 0, -0.072), (0.086, 0.030, 0.088), m_glove, coll, bevel=0.011))
        parts.append(K.add_sphere("pb_knuck_%s" % side, (0, 0.006, -0.110), 1.0, m_glove, coll, seg=14, rings=8,
                                  scale=(0.044, 0.015, 0.014)))
        for k in range(4):
            fx = (-0.031 + 0.0206 * k) * sg
            ln = (0.068, 0.080, 0.078, 0.062)[k]
            p0 = (fx, 0.002, -0.114)
            p1 = (fx + (k - 1.5) * 0.0075 * sg, -0.012, -0.114 - ln)
            parts.append(K.add_cyl("pb_f%d_%s" % (k, side), p0, p1, 0.0105, 0.0092, m_glove, coll, seg=10))
            parts.append(K.add_sphere("pb_ft%d_%s" % (k, side), p1, 0.0104, m_tip, coll, seg=10, rings=6))
        tp0 = (0.040 * sg, -0.004, -0.045)
        tp1 = (0.086 * sg, -0.014, -0.098)
        parts.append(K.add_cyl("pb_th_%s" % side, tp0, tp1, 0.0135, 0.011, m_glove, coll, seg=10))
        parts.append(K.add_sphere("pb_tht_%s" % side, tp1, 0.0115, m_tip, coll, seg=10, rings=6))
        parts.append(K.add_cyl("pb_cuff_%s" % side, (0, 0.001, -0.016), (0, 0.004, 0.030), 0.046, 0.048, m_cuff, coll, seg=18))
        slv = K.add_cyl("pb_slv_%s" % side, (0, 0.004, 0.024), (0.11 * sg, -0.26, 0.80), 0.047, 0.095, m_sleeve, coll, seg=18)
        parts.append(slv)
        parts.append(K.add_sphere("pb_elb_%s" % side, (0, 0.002, 0.020), 1.0, m_sleeve, coll, seg=16, rings=10,
                                  scale=(0.050, 0.050, 0.040)))
        for o in parts:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)
        root.parent = cam
        root.matrix_parent_inverse = Matrix.Identity(4)
        root.location = (0.0, 0.0, 0.0)
        arms[side] = {"root": root, "sleeve": slv}
    S["pov_body"] = arms
    return coll


# =========================================================================== S2  CLOUD DECK
def _puff_mesh():
    me = bpy.data.meshes.new("puff_plane")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            loop[uvl].uv = (co.x + 0.5, co.y + 0.5)
    bm.to_mesh(me)
    bm.free()
    return me


def build_clouds():
    X = C.SET_X["clouds"]
    coll = new_coll("set_clouds")
    I = S["imgs"]

    m_puff = K.mat_image("c_puff", I["puff"], rough=0.95, alpha=True, blend=True, spec=0.02,
                         emit_strength=0.30, tint=(1.0, 0.97, 0.92))
    b = K._principled(m_puff)
    if "Emission Strength" in b.inputs:
        b.inputs["Emission Strength"].default_value = 0.30
    m_ground = K.mat_image("c_ground", I["patchwork"], rough=0.95, spec=0.05, uv_scale=(9, 9, 9))
    b = K._principled(m_ground)
    if "Emission Strength" in b.inputs:
        b.inputs["Emission Strength"].default_value = 0.10

    me = _puff_mesh()
    puffs = []

    def puff(px, py, pz, size, rot=0.0, sq=1.0, warm=0.0):
        ob = bpy.data.objects.new("c_puff_%02d" % len(puffs), me)
        coll.objects.link(ob)
        ob.data.materials.append(m_puff) if len(ob.data.materials) == 0 else None
        ob.location = (X + px, py, pz)
        ob.rotation_euler = (0.0, 0.0, rot)
        ob.scale = (size, size * sq, 1.0)
        puffs.append(ob)
        return ob

    # NOTE: the shared mesh can hold only one material slot -> assign on first use
    me.materials.append(m_puff)

    # deck ring around the hole (hole radius ~13 units at the origin of the fall axis)
    ring_defs = []
    n_ring = 30
    for i in range(n_ring):
        a = 2.0 * math.pi * (i + 0.37) / n_ring
        rr = 26.0 + 14.0 * ((i * 37) % 11) / 11.0
        ring_defs.append((math.cos(a) * rr + 4.0, math.sin(a) * rr + 2.0, -2.0 + 6.0 * (((i * 53) % 7) / 7.0) - 3.0,
                          34.0 + 22.0 * (((i * 29) % 13) / 13.0)))
    # second ring further out (fills the frame and keeps the horizon white)
    for i in range(26):
        a = 2.0 * math.pi * (i + 0.11) / 26.0
        rr = 52.0 + 30.0 * ((i * 41) % 9) / 9.0
        ring_defs.append((math.cos(a) * rr + 4.0, math.sin(a) * rr + 2.0, -6.0 + 10.0 * (((i * 23) % 5) / 5.0),
                          46.0 + 30.0 * (((i * 17) % 7) / 7.0)))
    # puffs hanging above the deck near the fall line: they rush past the lens as we drop
    rush_defs = [
        (10.0, 6.0, 104.0, 7.0), (-12.0, 4.0, 88.0, 7.5), (7.0, -9.0, 74.0, 6.0), (-8.0, -7.0, 62.0, 7.0),
        (11.0, 5.0, 50.0, 6.5), (-6.0, 8.0, 40.0, 5.5), (5.0, -8.0, 31.0, 5.0), (-10.0, -3.0, 24.0, 5.5),
        (9.0, 4.0, 18.0, 5.0), (-5.0, 7.0, 13.0, 5.0), (8.0, -6.0, 26.0, 6.0), (-9.0, 2.0, 36.0, 7.0),
        (4.0, -9.0, 46.0, 7.5), (-7.0, 4.0, 56.0, 8.0), (12.0, 0.0, 70.0, 6.5), (-2.0, -12.0, 58.0, 6.0),
        # cloud tops closing the hole directly below the fall line (the last frames rush into them)
        (3.0, 2.0, -0.5, 9.5), (-4.5, -3.0, 0.5, 8.5), (1.0, -5.0, 1.0, 7.5), (-1.5, 5.5, 0.0, 8.0),
        (6.0, -1.0, 2.0, 7.0), (-7.0, 1.0, 1.5, 7.0),
    ]
    for i, (px, py, pz, sz) in enumerate(ring_defs):
        puff(px, py, pz, sz, rot=0.3 * i, sq=0.72)
    for i, (px, py, pz, sz) in enumerate(rush_defs):
        puff(px, py, pz, sz, rot=0.5 * i, sq=0.85)

    K.add_plane_uv("c_ground", X - 4000.0, X + 4000.0, -4000.0, 4000.0, -820.0, m_ground, coll)
    # thin sky-coloured haze sheet between the fall line and the distant ground (aerial perspective:
    # softens the patchwork into milky blue instead of a hard speckled slab)
    m_haze = bpy.data.materials.new("c_haze")
    m_haze.use_nodes = True
    hb = K._principled(m_haze)
    hb.inputs["Base Color"].default_value = (0.62, 0.74, 0.90, 1.0)
    hb.inputs["Roughness"].default_value = 1.0
    if "Emission Color" in hb.inputs:
        hb.inputs["Emission Color"].default_value = (0.55, 0.70, 0.90, 1.0)
        hb.inputs["Emission Strength"].default_value = 0.55
    if "Alpha" in hb.inputs:
        hb.inputs["Alpha"].default_value = 0.38
    m_haze.blend_method = "BLEND"
    try:
        m_haze.surface_render_method = "BLENDED"
    except Exception:
        pass
    K.add_plane_uv("c_haze", X - 4000.0, X + 4000.0, -4000.0, 4000.0, -520.0, m_haze, coll)

    # low sun glow disc behind the deck (golden haze in the upper frame)
    m_sunglow = K.mat_emit("c_sunglow", (1.0, 0.55, 0.18), 3.2)
    glow = K.add_sphere("c_glow", (X - 210.0, -560.0, -330.0), 28.0, m_sunglow, coll, seg=24, rings=12)

    S["clouds"] = {"coll": coll, "puffs": puffs}
    return coll
