"""Roller coaster train: two cobalt cars, empty seats, click-down lap bars, four
hero bogies with cream road / cobalt guide / yellow upstop wheels and sculta GLB parts."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import c_common as C
from c_common import S
from c_track import add_box, add_cyl, BOX_CORNERS, BOX_QUADS, recalc


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def _recalc_bm(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()


def _mesh_from_parts(name, parts, smooth_angle=None):
    """parts: list of (verts, faces, mat_key)."""
    verts, faces, mat_keys, fm = [], [], [], []
    for vs, fs, mk in parts:
        base = len(verts)
        verts.extend([tuple(v) for v in vs])
        if mk not in mat_keys:
            mat_keys.append(mk)
        mi = mat_keys.index(mk)
        for f in fs:
            faces.append(tuple(base + int(i) for i in f))
            fm.append(mi)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    for mk in mat_keys:
        me.materials.append(S["mats"][mk])
    me.polygons.foreach_set("material_index", fm)
    if smooth_angle is not None:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    me.update()
    return me


def _empty(name, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.15
    bpy.context.scene.collection.objects.link(e)
    if parent is not None:
        e.parent = parent
    e.location = loc
    e.rotation_euler = rot
    return e


def _obj(name, mesh, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    ob.location = loc
    ob.rotation_euler = rot
    ob.scale = scale
    return ob


def box_vf(size, center=(0.0, 0.0, 0.0)):
    verts, faces = [], []
    add_box(verts, faces, Matrix.Identity(4), size, center=center)
    return verts, faces


def revolve_x(profile, segs=40):
    """Closed profile loop of (x, r) traversed clockwise in the (x, r) plane -> outward normals."""
    n = len(profile)
    verts = []
    for (x, r) in profile:
        for a in range(segs):
            ang = 2.0 * math.pi * a / segs
            verts.append((x, r * math.cos(ang), r * math.sin(ang)))
    faces = []
    for j in range(n):
        j2 = (j + 1) % n
        for a in range(segs):
            a2 = (a + 1) % segs
            faces.append((j * segs + a, j * segs + a2, j2 * segs + a2, j2 * segs + a))
    return verts, faces


def capsule_x(length, radius, segs=32, cap=0.035):
    hx = length * 0.5
    r = radius
    prof = [(-hx, 0.003), (-hx + cap * 0.45, r * 0.72), (-hx + cap, r),
            (hx - cap, r), (hx - cap * 0.45, r * 0.72), (hx, 0.003)]
    return revolve_x(prof, segs)


def capped_cyl_x(r, x0, x1, segs=32):
    verts, faces = [], []
    for a in range(segs):
        ang = 2.0 * math.pi * a / segs
        y, z = r * math.cos(ang), r * math.sin(ang)
        verts.append((x0, y, z))
        verts.append((x1, y, z))
    for a in range(segs):
        b = (a + 1) % segs
        faces.append((2 * a, 2 * b, 2 * b + 1, 2 * a + 1))
    c0 = len(verts)
    verts.append((x0, 0.0, 0.0))
    c1 = len(verts)
    verts.append((x1, 0.0, 0.0))
    for a in range(segs):
        b = (a + 1) % segs
        faces.append((c0, 2 * b, 2 * a))
        faces.append((c1, 2 * a + 1, 2 * b + 1))
    return verts, faces


# ---------------------------------------------------------------------------
# sculta GLB parts
# ---------------------------------------------------------------------------
def load_glb_parts():
    existing_mats = set(bpy.data.materials)
    existing_meshes = set(bpy.data.meshes)
    bpy.ops.import_scene.gltf(filepath=C.GLB_PARTS)
    parts = {}
    wanted = ("hubCap", "yokePlate", "lapHinge")
    for ob in list(bpy.data.objects):
        if ob.type == "MESH" and ob.name.split(".")[0] in wanted:
            me = ob.data
            vs = [tuple(v.co) for v in me.vertices]
            fs = [tuple(p.vertices) for p in me.polygons]
            parts[ob.name.split(".")[0]] = (vs, fs)
    for ob in list(bpy.data.objects):
        if ob.type == "MESH" and ob.name.split(".")[0] in wanted:
            bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        if me not in existing_meshes and me.users == 0:
            bpy.data.meshes.remove(me)
    for ma in list(bpy.data.materials):
        if ma not in existing_mats and ma.users == 0:
            bpy.data.materials.remove(ma)
    missing = [w for w in wanted if w not in parts]
    if missing:
        raise RuntimeError("GLB parts missing: %s" % missing)
    return parts


def _xf(verts, scale=1.0, offset=(0.0, 0.0, 0.0), rotz=0.0):
    c, s = math.cos(rotz), math.sin(rotz)
    out = []
    for (x, y, z) in verts:
        x, y, z = x * scale, y * scale, z * scale
        if rotz:
            x, y = x * c - y * s, x * s + y * c
        out.append((x + offset[0], y + offset[1], z + offset[2]))
    return out


# ---------------------------------------------------------------------------
# Wheels
# ---------------------------------------------------------------------------
def make_wheel_mesh(name, R, width, tire_key, cap_vf, cap_scale, flip=False):
    sh = min(0.030, R * 0.17)
    rh = max(0.050, R * 0.46)
    hw = width * 0.5
    prof = [
        (-hw, R - sh), (-hw + 0.25 * sh, R - 0.36 * sh), (-hw + 0.60 * sh, R - 0.08 * sh),
        (-hw + sh, R), (hw - sh, R), (hw - 0.60 * sh, R - 0.08 * sh),
        (hw - 0.25 * sh, R - 0.36 * sh), (hw, R - sh), (hw, rh), (-hw, rh),
    ]
    tire_v, tire_f = revolve_x(prof, segs=56)
    hub_v, hub_f = capped_cyl_x(rh + 0.004, -hw - 0.005, hw + 0.006, segs=36)
    cap_v, cap_f = cap_vf
    cap_offset = hw - 0.004 + 0.013 * cap_scale
    cap_v2 = _xf(cap_v, scale=cap_scale, offset=(cap_offset, 0.0, 0.0))
    parts = [(tire_v, tire_f, tire_key), (hub_v, hub_f, "graphite"), (cap_v2, cap_f, "hub_steel")]
    if flip:
        parts = [(_xf(vs, rotz=math.pi), fs, mk) for (vs, fs, mk) in parts]
    return _mesh_from_parts(name, parts, smooth_angle=None)


# ---------------------------------------------------------------------------
# Car body shell
# ---------------------------------------------------------------------------
def _body_ring(st):
    y, w, z0, z1 = st
    zs = z1 - z0
    right = [
        (0.30 * w, z0 + 0.002), (0.58 * w, z0 + 0.007), (0.80 * w, z0 + 0.034),
        (0.935 * w, z0 + 0.105), (0.988 * w, z0 + 0.235 * zs), (1.0 * w, z0 + 0.455 * zs),
        (1.0 * w, z0 + 0.74 * zs), (0.994 * w, z0 + 0.915 * zs), (0.975 * w, z1),
    ]
    ring = [(0.0, y, z0)]
    ring += [(x, y, z) for (x, z) in right]
    ring += [(-x, y, z) for (x, z) in reversed(right)]
    return ring


def make_body_shell():
    stations = C.cr_open([list(s) for s in C.BODY_STATIONS], samples_per_seg=3)
    rings = [_body_ring(st) for st in stations]
    nR = len(rings[0])
    verts = [p for ring in rings for p in ring]
    faces = []
    for i in range(len(rings) - 1):
        for a in range(nR):
            b = (a + 1) % nR
            faces.append((i * nR + a, i * nR + b, (i + 1) * nR + b, (i + 1) * nR + a))
    faces.append(tuple(range(nR)))
    faces.append(tuple(range((len(rings) - 1) * nR, len(rings) * nR))[::-1])
    me = bpy.data.meshes.new("car_shell")
    me.from_pydata(verts, [], faces)
    me.update()
    _recalc_bm(me)
    me.shade_smooth()
    me.materials.append(S["mats"]["cobalt"])
    ob = bpy.data.objects.new("car_shell", me)
    bpy.context.scene.collection.objects.link(ob)
    sub = ob.modifiers.new("subsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    return ob


def make_stripe_mesh(name):
    stations = C.cr_open([list(s) for s in C.BODY_STATIONS], samples_per_seg=3)
    sel = [st for st in stations if st[1] > 0.585 and -1.30 <= st[0] <= 1.28]
    rings = []
    for (y, w, z0, z1) in sel:
        zs = z1 - z0
        zlo, zhi = z0 + 0.485 * zs, z0 + 0.665 * zs
        right = [(w + 0.012, y, zlo), (w + 0.012, y, zhi), (w - 0.06, y, zhi), (w - 0.06, y, zlo)]
        left = [(-x, yy, zz) for (x, yy, zz) in right]
        rings.append(right + left)
    verts = [p for r in rings for p in r]
    R = 8
    faces = []
    for i in range(len(rings) - 1):
        for a in range(R):
            b = (a + 1) % R
            faces.append((i * R + a, i * R + b, (i + 1) * R + b, (i + 1) * R + a))
    faces.append(tuple(range(R)))
    faces.append(tuple(range((len(rings) - 1) * R, len(rings) * R))[::-1])
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    _recalc_bm(me)
    me.materials.append(S["mats"]["cream"])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    bv = ob.modifiers.new("bevel", "BEVEL")
    bv.width = 0.007
    bv.segments = 2
    bv.limit_method = "ANGLE"
    bv.angle_limit = math.radians(50)
    me.shade_smooth()
    return ob


def rounded_box_mesh(name, size, mat_key, bevel, segs=3, smooth_angle=55.0):
    v, f = box_vf(size)
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.update()
    _recalc_bm(me)
    me.materials.append(S["mats"][mat_key] if isinstance(mat_key, str) else mat_key)
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if bevel > 0:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segs
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(40)
    me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    return ob


# ---------------------------------------------------------------------------
# Lap bar mesh (pivot-local, closed position)
# ---------------------------------------------------------------------------
def make_lapbar_mesh(name):
    parts = []
    ax = C.LAP_ARM_X
    yb, zb = 0.50, 0.135
    # pivot axle through both hinge lugs
    v, f = capped_cyl_x(0.042, -(ax + 0.035), ax + 0.035, segs=24)
    parts.append((v, f, "steel"))
    # side arms + pivot lugs
    for sx in (-ax, ax):
        v, f = [], []
        add_cyl(v, f, (sx, 0.0, 0.02), (sx, yb, zb), 0.026, 0.026, segs=18)
        parts.append((v, f, "graphite"))
        v, f = [], []
        add_cyl(v, f, (sx - 0.030, 0.0, 0.02), (sx + 0.030, 0.0, 0.02), 0.056, 0.056, segs=20)
        parts.append((v, f, "graphite"))
    # padded crossbar (full cockpit width)
    cv, cf = capsule_x(2.0 * ax + 0.085, 0.070, segs=36, cap=0.042)
    cv = [(x, y + yb, z + zb) for (x, y, z) in cv]
    parts.append((cv, cf, "leather"))
    # cream centre band
    bv, bf = capped_cyl_x(0.0735, -0.085, 0.085, segs=32)
    bv = [(x, y + yb, z + zb) for (x, y, z) in bv]
    parts.append((bv, bf, "seat_cream"))
    # steel end rings
    for sx in (-(ax + 0.040), ax + 0.020):
        ev, ef = capped_cyl_x(0.048, sx, sx + 0.020, segs=24)
        ev = [(x, y + yb, z + zb) for (x, y, z) in ev]
        parts.append((ev, ef, "steel"))
    return _mesh_from_parts(name, parts, smooth_angle=50.0)


# ---------------------------------------------------------------------------
# Bogies
# ---------------------------------------------------------------------------
def _bevel_box_mesh(name, size, mat_key, bevel, segs=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.update()
    _recalc_bm(me)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(48.0))
    me.materials.append(S["mats"][mat_key])
    return me


def build_bogie_template(glb):
    """Shared meshes: bolster plate, central web, inboard carrier plates, outboard
    guide-wheel fins with integrated hubs, axles and wheels."""
    T = {}
    pv, pf = glb["yokePlate"]
    T["web"] = _mesh_from_parts("bogie_web", [(pv, pf, "graphite")], smooth_angle=35.0)
    T["top_plate"] = _bevel_box_mesh("bogie_top_plate", (1.83, 0.92, 0.065), "gunmetal", 0.026, 2)
    T["bottom_plate"] = _bevel_box_mesh("bogie_bottom_plate", (0.90, 0.80, 0.06), "graphite", 0.02, 2)
    T["frame_plate"] = _bevel_box_mesh("bogie_frame_plate", (C.FRAME_T, 0.84, 0.83), "gunmetal", 0.022, 2)
    T["fin"] = _bevel_box_mesh("bogie_fin", (0.044, 0.060, 0.53), "alloy", 0.014, 2)
    # round bolster / pivot turntable
    tv, tf = [], []
    add_cyl(tv, tf, (0.0, 0.0, 0.0), (0.0, 0.0, 0.055), 0.185, 0.185, segs=32)
    add_cyl(tv, tf, (0.0, 0.0, 0.055), (0.0, 0.0, 0.070), 0.115, 0.105, segs=28)
    T["pivot"] = _mesh_from_parts("bogie_pivot", [(tv, tf, "steel")], smooth_angle=40.0)
    # axle bearing boss on the carrier plate, +X from 0..0.034
    bv, bf = [], []
    add_cyl(bv, bf, (0.0, 0.0, 0.0), (0.034, 0.0, 0.0), 0.062, 0.054, segs=24)
    T["frame_boss"] = _mesh_from_parts("bogie_frame_boss", [(bv, bf, "steel")], smooth_angle=45.0)
    # guide-wheel hub integrated with the fin, +X from 0..0.086
    hv, hf = [], []
    add_cyl(hv, hf, (0.0, 0.0, 0.0), (0.062, 0.0, 0.0), 0.054, 0.054, segs=26)
    add_cyl(hv, hf, (0.062, 0.0, 0.0), (0.078, 0.0, 0.0), 0.040, 0.036, segs=22)
    add_cyl(hv, hf, (0.078, 0.0, 0.0), (0.088, 0.0, 0.0), 0.024, 0.020, segs=18)
    T["fin_hub"] = _mesh_from_parts("bogie_fin_hub", [(hv, hf, "alloy")], smooth_angle=45.0)
    av, af = [], []
    add_cyl(av, af, (-0.642, 0.0, 0.0), (0.642, 0.0, 0.0), 0.028, 0.028, segs=20)
    T["axle_long"] = _mesh_from_parts("bogie_axle_long", [(av, af, "steel")], smooth_angle=50.0)
    av, af = [], []
    add_cyl(av, af, (0.652, 0.0, 0.0), (0.864, 0.0, 0.0), 0.026, 0.026, segs=18)
    add_cyl(av, af, (-0.864, 0.0, 0.0), (-0.652, 0.0, 0.0), 0.026, 0.026, segs=18)
    T["axle_guide"] = _mesh_from_parts("bogie_axle_guide", [(av, af, "steel")], smooth_angle=50.0)
    T["wheel"] = {}
    specs = [
        ("road", "road_R", C.ROAD_R, 0.112, "wheel_road", 1.08, False),
        ("road", "road_L", C.ROAD_R, 0.112, "wheel_road", 1.08, True),
        ("upstop", "upstop_R", C.UPSTOP_R, 0.100, "wheel_upstop", 0.88, False),
        ("upstop", "upstop_L", C.UPSTOP_R, 0.100, "wheel_upstop", 0.88, True),
        ("guide", "guide_R", C.GUIDE_R, 0.088, "wheel_guide", 0.80, False),
        ("guide", "guide_L", C.GUIDE_R, 0.088, "wheel_guide", 0.80, True),
    ]
    for _, key, R, width, mat, cs, flip in specs:
        T["wheel"][key] = make_wheel_mesh("wheel_" + key, R, width, mat, glb["hubCap"], cs, flip=flip)
    return T


def add_bogie(name, T):
    """Open coaster bogie: inboard carrier plates hold the road and upstop axles (so the
    wheel faces stay unobstructed from outside); slim outboard fins carry the guide wheels."""
    root = _empty(name)
    _obj(name + "_web", T["web"], parent=root, loc=(-0.029, 0.0, 0.012), scale=(1.0, 0.90, 0.90))
    _obj(name + "_top", T["top_plate"], parent=root, loc=(0.0, 0.0, C.TOP_PLATE_Z))
    _obj(name + "_bottom", T["bottom_plate"], parent=root, loc=(0.0, 0.0, -0.39))
    _obj(name + "_pivot", T["pivot"], parent=root, loc=(0.0, 0.0, 0.435))
    for wy in (C.WHEEL_Y, -C.WHEEL_Y):
        _obj("%s_axle_road_%+d" % (name, int(wy * 100)), T["axle_long"], parent=root, loc=(0.0, wy, C.ROAD_Z))
        _obj("%s_axle_up_%+d" % (name, int(wy * 100)), T["axle_long"], parent=root, loc=(0.0, wy, C.UPSTOP_Z))
        _obj("%s_axle_gd_%+d" % (name, int(wy * 100)), T["axle_guide"], parent=root, loc=(0.0, wy, C.GUIDE_Z))
    wheels = []
    sgn = {"r": 1.0, "l": -1.0}
    for side in ("r", "l"):
        s = sgn[side]
        sfx = "R" if side == "r" else "L"
        rot = 0.0 if s > 0 else math.pi
        _obj(name + "_frame_%s" % side, T["frame_plate"], parent=root,
             loc=(s * C.FRAME_X, 0.0, -0.015))
        for wy in (C.WHEEL_Y, -C.WHEEL_Y):
            for tag, zz in (("road", C.ROAD_Z), ("up", C.UPSTOP_Z)):
                _obj("%s_fboss_%s_%s_%+d" % (name, tag, side, int(wy * 100)), T["frame_boss"], parent=root,
                     loc=(s * (C.FRAME_X + 0.5 * C.FRAME_T), wy, zz), rot=(0.0, 0.0, rot))
            _obj("%s_fin_%s_%+d" % (name, side, int(wy * 100)), T["fin"], parent=root,
                 loc=(s * C.FIN_X, wy, 0.155))
            _obj("%s_fhub_%s_%+d" % (name, side, int(wy * 100)), T["fin_hub"], parent=root,
                 loc=(s * 0.848, wy, C.GUIDE_Z), rot=(0.0, 0.0, rot))
            wheels.append((_obj("%s_road_%s_%+d" % (name, side, int(wy * 100)), T["wheel"]["road_" + sfx], parent=root,
                               loc=(s * C.GAUGE_HALF, wy, C.ROAD_Z)), C.ROAD_R))
            wheels.append((_obj("%s_up_%s_%+d" % (name, side, int(wy * 100)), T["wheel"]["upstop_" + sfx], parent=root,
                               loc=(s * C.GAUGE_HALF, wy, C.UPSTOP_Z)), C.UPSTOP_R))
            wheels.append((_obj("%s_guide_%s_%+d" % (name, side, int(wy * 100)), T["wheel"]["guide_" + sfx], parent=root,
                               loc=(s * C.GUIDE_X, wy, C.GUIDE_Z)), C.GUIDE_R))
    return root, wheels


# ---------------------------------------------------------------------------
# Car
# ---------------------------------------------------------------------------
def add_car(prefix, glb, car1=False):
    root = _empty(prefix)
    shell = make_body_shell()
    shell.name = prefix + "_shell"
    shell.parent = root
    stripe = make_stripe_mesh(prefix + "_stripe")
    stripe.parent = root
    # chassis slab
    slab = rounded_box_mesh(prefix + "_chassis", (1.14, 2.62, 0.19), "graphite", 0.04, 2, 40.0)
    slab.parent = root
    slab.location = (0.0, 0.0, 0.532)
    # side sill strips
    for sx in (-1.0, 1.0):
        sill = rounded_box_mesh("%s_sill_%s" % (prefix, "r" if sx > 0 else "l"),
                                (0.07, 2.15, 0.10), "graphite", 0.02, 2, 40.0)
        sill.parent = root
        sill.location = (sx * 0.585, 0.0, 0.50)

    # seats
    lap_mesh = make_lapbar_mesh(prefix + "_lapbar")
    pivots = []
    up_tilt = Vector((0.0, -math.sin(math.radians(14.0)), math.cos(math.radians(14.0))))
    hv, hf = glb["lapHinge"]
    hm = _mesh_from_parts(prefix + "_hinge_mesh", [(hv, hf, "hub_steel")], smooth_angle=40.0)
    for ri, yr in enumerate(C.ROW_Y):
        for sx in (-1.0, 1.0):
            xs = sx * C.SEAT_X
            sfx = "r" if sx > 0 else "l"
            cush = rounded_box_mesh("%s_seat_%d_%s_cushion" % (prefix, ri, sfx),
                                    (0.54, 0.50, 0.15), "leather", 0.05, 3, 60.0)
            cush.parent = root
            cush.location = (xs, yr + 0.0, 0.868)
            # side bolsters on the cushion
            for bx in (-1.0, 1.0):
                bol = rounded_box_mesh("%s_seat_%d_%s_bol%d" % (prefix, ri, sfx, 0 if bx < 0 else 1),
                                       (0.085, 0.46, 0.15), "leather", 0.036, 3, 60.0)
                bol.parent = root
                bol.location = (xs + bx * 0.235, yr - 0.005, 0.900)
            pivot = Vector((xs, yr - 0.21, 0.935))
            back = rounded_box_mesh("%s_seat_%d_%s_back" % (prefix, ri, sfx),
                                    (0.50, 0.125, 0.56), "leather", 0.048, 3, 60.0)
            back.parent = root
            c = pivot + up_tilt * 0.30
            back.location = (c.x, c.y, c.z)
            back.rotation_euler = (math.radians(14.0), 0.0, 0.0)
            # backrest side bolsters
            for bx in (-1.0, 1.0):
                bbol = rounded_box_mesh("%s_seat_%d_%s_bbol%d" % (prefix, ri, sfx, 0 if bx < 0 else 1),
                                        (0.085, 0.14, 0.50), "leather", 0.036, 3, 60.0)
                bbol.parent = root
                c2 = c + Vector((bx * 0.215, 0.020, 0.0))
                bbol.location = (c2.x, c2.y, c2.z)
                bbol.rotation_euler = (math.radians(14.0), 0.0, 0.0)
            head = rounded_box_mesh("%s_seat_%d_%s_head" % (prefix, ri, sfx),
                                    (0.34, 0.115, 0.18), "leather", 0.045, 3, 60.0)
            head.parent = root
            hc = pivot + up_tilt * 0.655
            head.location = (hc.x, hc.y, hc.z)
            head.rotation_euler = (math.radians(14.0), 0.0, 0.0)
            band = rounded_box_mesh("%s_seat_%d_%s_band" % (prefix, ri, sfx),
                                    (0.44, 0.024, 0.05), "seat_cream", 0.008, 2, 60.0)
            band.parent = root
            fnormal = Vector((0.0, math.cos(math.radians(14.0)), math.sin(math.radians(14.0))))
            bc = pivot + up_tilt * 0.47 + fnormal * 0.068
            band.location = (bc.x, bc.y, bc.z)
            band.rotation_euler = (math.radians(14.0), 0.0, 0.0)
            ped = rounded_box_mesh("%s_seat_%d_%s_ped" % (prefix, ri, sfx),
                                   (0.46, 0.36, 0.15), "graphite", 0.025, 2, 45.0)
            ped.parent = root
            ped.location = (xs, yr - 0.02, 0.725)
        # lap bar row pivot
        pv = _empty("%s_lap_pivot_%d" % (prefix, ri), parent=root,
                    loc=(0.0, yr + C.LAP_PIVOT_Y, C.LAP_PIVOT_Z))
        bar = _obj("%s_lapbar_%d" % (prefix, ri), lap_mesh, parent=pv)
        pivots.append(pv)
        # sculta hinge blocks + body-side mounting pods
        for sx in (-1.0, 1.0):
            sfx = "r" if sx > 0 else "l"
            _obj("%s_hinge_%d_%s" % (prefix, ri, sfx), hm, parent=root,
                 loc=(sx * C.LAP_ARM_X, yr + C.LAP_PIVOT_Y, C.LAP_PIVOT_Z))
            pod = rounded_box_mesh("%s_lap_pod_%d_%s" % (prefix, ri, sfx),
                                   (0.15, 0.11, 0.105), "graphite", 0.022, 2, 45.0)
            pod.parent = root
            pod.location = (sx * 0.705, yr + C.LAP_PIVOT_Y, C.LAP_PIVOT_Z - 0.01)
    return root, pivots


# ---------------------------------------------------------------------------
# Brake fins (film #2): copper fin under the hero car, steel fin under the trailing
# car.  Blade hangs on the car centreline (x=0) from a cream hanger bracket bolted
# to the graphite chassis slab.  Car-local: y forward, z up (rail top = 0).
# ---------------------------------------------------------------------------
def add_brake_fin(name, parent, mat_key):
    zt, zb = C.BFIN_ZTOP, C.BFIN_ZBOT
    zc = 0.5 * (zt + zb)
    blade = rounded_box_mesh(name + "_blade", (C.BFIN_T, C.BFIN_LEN, zt - zb), mat_key, 0.013, 3, 50.0)
    blade.parent = parent
    blade.location = (0.0, 0.0, zc)
    # cream hanger bracket from the blade top up into the chassis underside (0.437)
    top = 0.445
    hb = top - zt
    hanger = rounded_box_mesh(name + "_hanger", (0.066, 0.60, hb + 0.02), "cream", 0.016, 2, 45.0)
    hanger.parent = parent
    hanger.location = (0.0, 0.0, zt - 0.01 + (hb + 0.02) * 0.5)
    # clamp cheeks gripping the blade top either side
    for sx, tag in ((1, "R"), (-1, "L")):
        cheek = rounded_box_mesh("%s_cheek_%s" % (name, tag), (0.016, 0.50, 0.085), "graphite", 0.008, 2, 45.0)
        cheek.parent = parent
        cheek.location = (sx * (0.5 * C.BFIN_T + 0.007), 0.0, zt - 0.035)
        # bolts through the hanger cheeks
        for by in (-0.20, 0.20):
            bv, bf = [], []
            add_cyl(bv, bf, (sx * 0.028, by, 0.012), (sx * 0.044, by, 0.012), 0.013, 0.011, segs=14)
            bolt = _obj("%s_bolt_%s_%d" % (name, tag, 0 if by < 0 else 1),
                        _mesh_from_parts("%s_bolt_%s_%d" % (name, tag, 0 if by < 0 else 1),
                                         [(bv, bf, "alloy")], smooth_angle=45.0),
                        parent=parent, loc=(0.0, 0.0, 0.0))
    # rounded nose/tail collars (slightly thicker end blocks for a machined look)
    for sy, tag in ((1, "nose"), (-1, "tail")):
        col = rounded_box_mesh("%s_%s" % (name, tag), (C.BFIN_T + 0.010, 0.050, zt - zb + 0.004), mat_key,
                               0.011, 2, 50.0)
        col.parent = parent
        col.location = (0.0, sy * (0.5 * C.BFIN_LEN - 0.035), zc)
    return blade


# ---------------------------------------------------------------------------
# Train assembly
# ---------------------------------------------------------------------------
def build_train():
    glb = load_glb_parts()
    S["glb"] = glb
    T = build_bogie_template(glb)
    car0, piv0 = add_car("car0", glb)
    car1, piv1 = add_car("car1", glb, car1=True)
    add_brake_fin("car0_brake_fin", car0, "copper_fin")
    add_brake_fin("car1_brake_fin", car1, "steel_fin")
    # coupler from hero car to trailing car
    coupler = rounded_box_mesh("coupler", (0.12, 0.36, 0.10), "graphite", 0.02, 2, 45.0)
    coupler.parent = car0
    coupler.location = (0.0, -1.62, 0.70)
    bogies = {}
    for nm, off in (("hf", C.BOGIE_Y), ("hr", -C.BOGIE_Y),
                    ("cf", -C.CAR_PITCH + C.BOGIE_Y), ("cr", -C.CAR_PITCH - C.BOGIE_Y)):
        root, wheels = add_bogie("bogie_" + nm, T)
        bogies["bogie_" + nm] = {"root": root, "wheels": wheels, "off": off}
    S["train"] = {
        "cars": [{"root": car0, "pivots": piv0, "off": 0.0},
                 {"root": car1, "pivots": piv1, "off": -C.CAR_PITCH}],
        "bogies": bogies,
    }
    return S["train"]
