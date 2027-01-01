"""Track, supports, lagoon water, distant islands."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import c_common as C
from c_common import S

BOX_QUADS = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
BOX_CORNERS = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
               (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]


def recalc(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()


def mesh_obj(name, verts, faces, mats, smooth_angle=None, recalc_normals=True, collection=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if recalc_normals:
        recalc(me)
    if smooth_angle is not None:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    if not isinstance(mats, (list, tuple)):
        mats = [mats]
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def add_box(verts, faces, mat, size, center=(0.0, 0.0, 0.0), mat_index=0):
    sx, sy, sz = size
    cx, cy, cz = center
    base = len(verts)
    for ix, iy, iz in BOX_CORNERS:
        p = mat @ Vector((cx + ix * sx * 0.5, cy + iy * sy * 0.5, cz + iz * sz * 0.5))
        verts.append((p.x, p.y, p.z))
    for q in BOX_QUADS:
        faces.append((base + q[0], base + q[1], base + q[2], base + q[3]))


def add_cyl(verts, faces, p0, p1, r0, r1, segs=20):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 1e-6:
        return
    q = d.to_track_quat("Z", "Y")
    base = len(verts)
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        pa = p0 + q @ Vector((ca * r0, sa * r0, 0.0))
        pb = p1 + q @ Vector((ca * r1, sa * r1, 0.0))
        verts.append((pa.x, pa.y, pa.z))
        verts.append((pb.x, pb.y, pb.z))
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((base + 2 * i, base + 2 * j, base + 2 * j + 1, base + 2 * i + 1))


def _rail_curve(name, pts, mat, radius):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 5
    cu.resolution_u = 1
    cu.use_fill_caps = False
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1.0)
    sp.use_cyclic_u = True
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _tube_mesh(name, rings, mat, smooth_angle=50.0):
    n = len(rings)
    k = len(rings[0])
    verts = []
    for ring in rings:
        verts.extend(ring)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        for a in range(k):
            b = (a + 1) % k
            faces.append((i * k + a, i * k + b, j * k + b, j * k + a))
    return mesh_obj(name, verts, faces, mat, smooth_angle=smooth_angle)


def build_track():
    tr = C.get_track()
    M = S["mats"]
    n, ds = tr.n, tr.ds
    objs = []

    # --- rails (curves with round bevel) ---
    stride = 2
    for side, nm in ((1, "rail_right"), (-1, "rail_left")):
        pts = []
        for i in range(0, n, stride):
            pts.append(tr.rail_point(i * ds, side))
        ob = _rail_curve(nm, pts, M["rail"], C.RAIL_R)
        objs.append(ob)
        S.setdefault("groups", {}).setdefault("track", []).append(ob)

    # --- spine (chamfered box loft) ---
    w, zt, zb, c = C.SPINE_HALF, C.SPINE_Z1, C.SPINE_Z0, 0.045
    prof = [(w, zt - c), (w - c, zt), (-w + c, zt), (-w, zt - c),
            (-w, zb + c), (-w + c, zb), (w - c, zb), (w, zb + c)]
    rings = []
    for i in range(0, n, 3):
        Mx = tr.frame(i * ds)
        rings.append([tuple(Mx @ Vector((x, 0.0, z))) for x, z in prof])
    ob = _tube_mesh("track_spine", rings, M["spine"], smooth_angle=35.0)
    objs.append(ob)
    S["groups"]["track"].append(ob)

    # --- ties (below the upstop wheels) + slanted rail-to-spine arms ---
    verts, faces = [], []
    s = 0.35
    while s < tr.length:
        Mx = tr.frame(s)
        add_box(verts, faces, Mx, (1.46, 0.115, 0.095), center=(0.0, 0.0, -0.505))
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
            add_box(verts, faces, Mx @ L, (0.085, 0.105, ln))
        s += 1.25
    ob = mesh_obj("track_ties", verts, faces, M["spine"], recalc_normals=True)
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.016
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    me = ob.data
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(40))
    objs.append(ob)
    S["groups"]["track"].append(ob)

    # --- teal support columns + saddles ---
    verts, faces = [], []
    s = 1.4
    col_n = 0
    while s < tr.length - 1.0:
        Mx = tr.frame(s)
        top = Mx @ Vector((0.0, 0.0, -0.74))
        add_cyl(verts, faces, (top.x, top.y, -1.4), (top.x, top.y, top.z), 0.20, 0.15, segs=24)
        add_box(verts, faces, Mx, (0.80, 0.46, 0.17), center=(0.0, 0.0, -0.72))
        # small cross-arm braces under the spine (lateral stubs)
        add_box(verts, faces, Mx, (1.16, 0.16, 0.10), center=(0.0, 0.0, -0.80))
        col_n += 1
        s += 6.4
    ob = mesh_obj("track_columns", verts, faces, M["teal"])
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.02
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    objs.append(ob)
    S["groups"]["track"].append(ob)

    # --- lagoon water ---
    bpy.ops.mesh.primitive_plane_add(size=6000.0, location=(0.0, 0.0, 0.0))
    water = bpy.context.object
    water.name = "lagoon_water"
    water.data.name = "lagoon_water"
    water.data.materials.append(M["water"])
    S["groups"]["env"] = [water]

    # --- distant islands / headlands ---
    specs = [
        ("island_a", (380.0, 70.0), (150.0, 52.0, 25.0), 0.30),
        ("island_b", (500.0, -95.0), (215.0, 66.0, 36.0), 0.32),
        ("island_c", (330.0, -230.0), (120.0, 44.0, 17.0), 0.28),
        ("island_d", (560.0, 230.0), (190.0, 70.0, 30.0), 0.30),
        ("islet_e", (140.0, 150.0), (34.0, 22.0, 6.5), 0.25),
    ]
    for nm, (ix, iy), (sx, sy, sz), disp in specs:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=1.0,
                                             location=(ix, iy, 0.0))
        ob = bpy.context.object
        ob.name = nm
        ob.scale = (sx, sy, sz)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        tex = bpy.data.textures.new(nm + "_tex", "CLOUDS")
        tex.noise_scale = 0.45
        tex.noise_depth = 3
        dm = ob.modifiers.new("disp", "DISPLACE")
        dm.texture = tex
        dm.strength = disp
        dm.mid_level = 0.5
        dm.texture_coords = "GLOBAL"
        ob.data.materials.append(M["island"])
        ob.data.shade_smooth()
        S["groups"]["env"].append(ob)
    return objs

# ===========================================================================
# Brake run (film #2: "How a Roller Coaster Stops Without Touching Anything")
# ===========================================================================
def _rail_curve_open(name, pts, mat, radius):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 5
    cu.resolution_u = 1
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p.x, p.y, p.z, 1.0)
    sp.use_cyclic_u = False
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def add_boxes_multi(name, boxes, bevel=0.012, smooth_angle=40.0, recalc_normals=True):
    """boxes: list of (mat_key, M (4x4), size, center) -> one mesh with per-face materials."""
    verts, faces, fm, mats = [], [], [], []
    for mk, Mx, size, center in boxes:
        if mk not in mats:
            mats.append(mk)
        mi = mats.index(mk)
        n0 = len(faces)
        add_box(verts, faces, Mx, size, center=center)
        fm.extend([mi] * (len(faces) - n0))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if recalc_normals:
        recalc(me)
    for mk in mats:
        me.materials.append(S["mats"][mk])
    me.polygons.foreach_set("material_index", fm)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if bevel > 0:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(40)
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    me.update()
    return ob


def _tube_mesh_local(name, rings, mat_keys, smooth_angle=50.0):
    """Like _tube_mesh but local origin and per-face material keys
    (rings: list of ring point lists; mat_keys: list of (face_start, face_end, mat_key))."""
    n = len(rings)
    k = len(rings[0])
    verts = []
    for ring in rings:
        verts.extend([tuple(p) for p in ring])
    faces = []
    fm = []
    mats = []
    for i in range(n - 1):
        for a in range(k):
            b = (a + 1) % k
            faces.append((i * k + a, i * k + b, (i + 1) * k + b, (i + 1) * k + a))
            mk = "fx_swirl"
            for (f0, f1, key) in mat_keys:
                if f0 <= i < f1:
                    mk = key
                    break
            if mk not in mats:
                mats.append(mk)
            fm.append(mats.index(mk))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    recalc(me)
    for mk in mats:
        me.materials.append(S["mats"][mk])
    me.polygons.foreach_set("material_index", fm)
    if smooth_angle is not None:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    return me


def _tube_along(name, pts, radii, mat_key, segs=10, smooth_angle=None):
    """Round tube along a polyline (parallel-transport frames)."""
    P = [Vector(p) for p in pts]
    n = len(P)
    tangents = []
    for i in range(n):
        a = P[max(0, i - 1)]
        b = P[min(n - 1, i + 1)]
        tangents.append((b - a).normalized())
    ref = Vector((1.0, 0.0, 0.0))
    if abs(tangents[0].dot(ref)) > 0.9:
        ref = Vector((0.0, 1.0, 0.0))
    nrm = (ref - tangents[0] * ref.dot(tangents[0])).normalized()
    rings = []
    for i in range(n):
        t = tangents[i]
        nrm = (nrm - t * nrm.dot(t))
        if nrm.length < 1e-6:
            nrm = t.cross(Vector((0.0, 0.0, 1.0)))
        nrm.normalize()
        bn = t.cross(nrm).normalized()
        r = radii[i] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for a in range(segs):
            ang = 2.0 * math.pi * a / segs
            ring.append(P[i] + nrm * (r * math.cos(ang)) + bn * (r * math.sin(ang)))
        rings.append(ring)
    n_ = len(rings)
    k = segs
    verts = []
    for ring in rings:
        verts.extend([tuple(p) for p in ring])
    faces = []
    for i in range(n_ - 1):
        for a in range(k):
            b = (a + 1) % k
            faces.append((i * k + a, i * k + b, (i + 1) * k + b, (i + 1) * k + a))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    recalc(me)
    me.materials.append(S["mats"][mat_key])
    if smooth_angle is not None:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    else:
        me.shade_smooth()
    return me


def _empty_obj(name, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 0.08
    bpy.context.scene.collection.objects.link(e)
    if parent is not None:
        e.parent = parent
    e.location = loc
    e.rotation_euler = rot
    return e


def _mesh_obj_parented(name, mesh_ob, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    """Wrap an existing Mesh datablock in a new object, link it under a parent with local transform."""
    ob = bpy.data.objects.new(name, mesh_ob)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    ob.location = loc
    ob.rotation_euler = rot
    return ob


def build_brake_run():
    """Rails/spine/ties/columns of the brake run, magnet rows, caliper station, platform."""
    br = C.get_brake_run()
    M = S["mats"]
    grp = S.setdefault("groups", {}).setdefault("brake", [])

    # ---- track (open run) --------------------------------------------------
    s = C.BR_TRACK_S0
    for side, nm in ((1, "brake_rail_right"), (-1, "brake_rail_left")):
        pts = []
        while s <= C.BR_TRACK_S1 + 1e-6:
            Mx = br.frame(s)
            pts.append(Mx @ Vector((side * C.GAUGE_HALF, 0.0, C.RAIL_CZ)))
            s += 0.20
        grp.append(_rail_curve_open(nm, pts, M["rail"], C.RAIL_R))
        s = C.BR_TRACK_S0
    w, zt, zb, c = C.SPINE_HALF, C.SPINE_Z1, C.SPINE_Z0, 0.045
    prof = [(w, zt - c), (w - c, zt), (-w + c, zt), (-w, zt - c),
            (-w, zb + c), (-w + c, zb), (w - c, zb), (w, zb + c)]
    rings = []
    s = C.BR_TRACK_S0
    while s <= C.BR_TRACK_S1 + 1e-6:
        Mx = br.frame(s)
        rings.append([tuple(Mx @ Vector((x, 0.0, z))) for x, z in prof])
        s += 0.30
    sp = _tube_mesh("brake_spine", rings, M["spine"], smooth_angle=35.0)
    grp.append(sp)

    verts, faces = [], []
    s = 0.35
    while s < C.BR_TRACK_S1:
        Mx = br.frame(s)
        add_box(verts, faces, Mx, (1.46, 0.115, 0.095), center=(0.0, 0.0, -0.505))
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
            add_box(verts, faces, Mx @ L, (0.085, 0.105, ln))
        s += 1.25
    ties = mesh_obj("brake_ties", verts, faces, M["spine"])
    mod = ties.modifiers.new("bevel", "BEVEL")
    mod.width = 0.016
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    ties.data.shade_smooth()
    ties.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(ties)

    verts, faces = [], []
    s = 3.2
    while s < C.BR_TRACK_S1 - 1.0:
        Mx = br.frame(s)
        top = Mx @ Vector((0.0, 0.0, -0.74))
        add_cyl(verts, faces, (top.x, top.y, -1.6), (top.x, top.y, top.z), 0.21, 0.155, segs=24)
        add_box(verts, faces, Mx, (0.80, 0.46, 0.17), center=(0.0, 0.0, -0.72))
        add_box(verts, faces, Mx, (1.16, 0.16, 0.10), center=(0.0, 0.0, -0.80))
        s += 6.4
    cols = mesh_obj("brake_columns", verts, faces, M["teal"])
    mod = cols.modifiers.new("bevel", "BEVEL")
    mod.width = 0.02
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    cols.data.shade_smooth()
    cols.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(cols)

    # ---- magnet rows ---------------------------------------------------------
    nblk = int(round((C.MAG_S1 - C.MAG_S0) / C.MAG_PITCH))
    pitch = (C.MAG_S1 - C.MAG_S0) / nblk
    boxes = []
    for i in range(nblk):
        si = C.MAG_S0 + (i + 0.5) * pitch
        Mx = br.frame(si)
        for sx in (-1, 1):
            xrow = sx * C.MAG_X
            boxes.append(("mag_body", Mx, C.MAG_BLOCK, (xrow, 0.0, C.MAG_Z)))
            for cy in (-0.084, 0.084):
                boxes.append(("mag_nickel", Mx, C.MAG_CAP, (xrow, cy, C.MAG_Z)))
            north = ((i + (0 if sx < 0 else 1)) % 2 == 0)
            boxes.append(("mag_N" if north else "mag_S", Mx, C.MAG_BAND, (xrow, 0.0, C.MAG_Z)))
            # row pedestal strip (block underside -> carrier beam)
            boxes.append(("mag_body", Mx, (0.112, pitch + 0.004, 0.075), (xrow, 0.0, -0.300)))
        # carrier beam (graphite) resting on the ties, running under both rows
        boxes.append(("graphite", Mx, (0.470, pitch + 0.006, 0.085), (0.0, 0.0, -0.420)))
    # end brackets of the magnet section
    for se, tag in ((C.MAG_S0 - 0.10, "in"), (C.MAG_S1 + 0.10, "out")):
        Mx = br.frame(se)
        boxes.append(("gunmetal", Mx, (0.50, 0.20, 0.16), (0.0, 0.0, -0.355)))
        boxes.append(("gunmetal", Mx, (0.50, 0.06, 0.36), (0.0, 0.0, -0.275)))
    mag = add_boxes_multi("magnet_rows", boxes, bevel=0.010, smooth_angle=38.0)
    grp.append(mag)

    # ---- caliper station -----------------------------------------------------
    Mcal = br.frame(C.CAL_S)
    cal = _build_caliper(Mcal)
    grp.append(cal["static"])

    # ---- station platform + warm practical lights ----------------------------
    _build_platform(grp)
    return grp


def _build_caliper(Mcal):
    """Spring-applied fin-brake caliper at CAL_S.  Local frame = run frame at CAL_S.
    Returns {"static": ob, "pads": {"R": ob, "L": ob}, "springs": {...}, "bellows": {...}}."""
    M = S["mats"]
    plates = []
    hx0, hx1 = C.CAL_HOUSING_X0, C.CAL_HOUSING_X1
    hw = hx1 - hx0
    hxc = 0.5 * (hx0 + hx1)
    z0, z1 = -0.34, 0.10
    hz = 0.5 * (z0 + z1)
    # base plate
    plates.append(("gunmetal", Mcal, (0.94, 0.86, 0.07), (0.0, 0.0, -0.375)))
    plates.append(("cream", Mcal, (0.98, 0.04, 0.075), (0.0, 0.0, -0.375)))
    for sx in (-1, 1):
        hxc_s = sx * hxc
        plates.append(("gunmetal", Mcal, (hw, 0.52, z1 - z0), (hxc_s, 0.0, hz)))
        plates.append(("cream", Mcal, (hw + 0.02, 0.56, 0.035), (hxc_s, 0.0, z1 + 0.014)))
        plates.append(("cream", Mcal, (0.016, 0.26, 0.085), (sx * (hx1 + 0.008), 0.0, -0.03)))
        # housing base foot tying it to the base plate
        plates.append(("gunmetal", Mcal, (hw + 0.05, 0.40, 0.04), (hxc_s, 0.0, -0.325)))
        # pad window cheeks (gunmetal lips framing the pad slot facing the fin)
        for cy in (-0.285, 0.285):
            plates.append(("gunmetal", Mcal, (hw, 0.09, 0.46), (hxc_s, cy, -0.11)))
        # bellows seat / top cap
        add = []
        cap_v, cap_f = [], []
        add_cyl(cap_v, cap_f, (hxc_s, 0.0, z1 + 0.03), (hxc_s, 0.0, z1 + 0.075), 0.078, 0.070, segs=28)
        add_cyl(cap_v, cap_f, (hxc_s, 0.0, z1 + 0.075), (hxc_s, 0.0, z1 + 0.095), 0.045, 0.038, segs=24)
        seat = mesh_obj("caliper_bellows_seat_%s" % ("R" if sx > 0 else "L"),
                        [(v[0] + 0.0, v[1], v[2]) for v in cap_v], cap_f, M["alloy"], smooth_angle=45.0)
        seat.matrix_world = Mcal
        S["groups"]["brake"].append(seat)
        # bolts on the outer face
        bv, bf = [], []
        for cy in (-0.19, 0.19):
            for cz in (0.055, -0.27):
                add_cyl(bv, bf, (sx * hx1, cy, cz), (sx * (hx1 + 0.022), cy, cz), 0.016, 0.014, segs=12)
        bolt = mesh_obj("caliper_bolts_%s" % ("R" if sx > 0 else "L"), bv, bf, M["alloy"], smooth_angle=45.0)
        bolt.matrix_world = Mcal
        S["groups"]["brake"].append(bolt)
    static = add_boxes_multi("caliper_housings", plates, bevel=0.014, smooth_angle=40.0)

    out = {"static": static, "pads": {}, "springs": {}, "bellows": {}}
    for sx, tag in ((1, "R"), (-1, "L")):
        # ---- movable pad (empty at the contact plane x = sx * CAL_PAD_X_OPEN) ----
        pad_root_empty = _empty_obj("caliper_pad_%s" % tag)
        pad_root_empty.matrix_world = Mcal
        # local children built around contact plane x = sx * CAL_PAD_X_OPEN
        px = sx * C.CAL_PAD_X_OPEN
        parts = []
        parts.append(("pad_face", Matrix.Identity(4), (C.CAL_PAD_THICK, 0.34, 0.25),
                      (px + sx * 0.5 * C.CAL_PAD_THICK, 0.0, 0.0)))
        parts.append(("graphite", Matrix.Identity(4), (0.026, 0.36, 0.27),
                      (px + sx * (C.CAL_PAD_THICK + 0.013), 0.0, 0.0)))
        parts.append(("alloy", Matrix.Identity(4), (0.010, 0.385, 0.295),
                      (px + sx * (C.CAL_PAD_THICK + 0.031), 0.0, 0.0)))
        # friction grooves on the face (thin darker ridges)
        for gz in (-0.075, 0.0, 0.075):
            parts.append(("pad_face", Matrix.Identity(4), (0.004, 0.335, 0.016),
                          (px - sx * 0.001, 0.0, gz)))
        pad_ob = add_boxes_multi("caliper_pad_%s_mesh" % tag, parts, bevel=0.006, smooth_angle=40.0)
        # reparent mesh under the empty, keeping local coords
        pad_ob.parent = pad_root_empty
        pad_ob.matrix_parent_inverse = Matrix.Identity(4)
        pad_ob.location = (0.0, 0.0, C.CAL_PAD_Z)
        out["pads"][tag] = pad_root_empty

        # ---- heavy coil springs (2 per side) : anchor on the housing inner face ----
        spr_empty = _empty_obj("caliper_spring_%s" % tag)
        Mspr = Mcal @ Matrix.Translation((sx * C.CAL_SPRING_X, 0.0, C.CAL_PAD_Z))
        if sx < 0:
            Mspr = Mspr @ Matrix.Rotation(math.pi, 4, "Z")
        spr_empty.matrix_world = Mspr
        L0 = C.CAL_SPRING_LEN_OPEN
        rays_s, rings_s = 14, 8
        coils, coil_r, wire_r = 6.0, C.CAL_SPRING_R, 0.0092
        nseg = int(coils * rays_s)
        verts, faces = [], []
        # helix along local -x from 0 to -L0, then flattened end coils (two springs y = +-0.108)
        for ky, cy in enumerate((0.108, -0.108)):
            pass
        # build both springs in one mesh
        allv = []
        allf = []

        def helix(a0x, a0y, sign):
            base = len(allv)
            for i in range(nseg + 1):
                t = i / float(nseg)
                ang = 2.0 * math.pi * coils * t
                cx = a0x - t * L0
                cy = a0y + coil_r * math.cos(ang)
                cz = coil_r * math.sin(ang)
                tx = -L0
                ty = -coil_r * math.sin(ang) * 2.0 * math.pi * coils
                tz = coil_r * math.cos(ang) * 2.0 * math.pi * coils
                tl = math.sqrt(tx * tx + ty * ty + tz * tz)
                tx, ty, tz = tx / tl, ty / tl, tz / tl
                # normal roughly along the coil axis direction (x) projected
                nx, ny, nz = 1.0, 0.0, 0.0
                d = nx * tx + ny * ty + nz * tz
                nx, ny, nz = nx - d * tx, ny - d * ty, nz - d * tz
                nl = math.sqrt(nx * nx + ny * ny + nz * nz)
                nx, ny, nz = nx / nl, ny / nl, nz / nl
                bx, by, bz = ty * nz - tz * ny, tz * nx - tx * nz, tx * ny - ty * nx
                for a in range(8):
                    th = 2.0 * math.pi * a / 8
                    ca, sa = math.cos(th), math.sin(th)
                    allv.append((cx + wire_r * (ca * nx + sa * bx),
                                 cy + wire_r * (ca * ny + sa * by),
                                 cz + wire_r * (ca * nz + sa * bz)))
            for i in range(nseg):
                for a in range(8):
                    b = (a + 1) % 8
                    allf.append((base + i * 8 + a, base + i * 8 + b, base + (i + 1) * 8 + b, base + (i + 1) * 8 + a))

        helix(-0.012, 0.108, 1)
        helix(-0.012, -0.108, -1)
        me = bpy.data.meshes.new("caliper_spring_%s_mesh" % tag)
        me.from_pydata(allv, [], allf)
        me.update()
        recalc(me)
        me.materials.append(M["alloy"])
        me.shade_smooth()
        spr_ob = bpy.data.objects.new("caliper_spring_%s_mesh" % tag, me)
        bpy.context.scene.collection.objects.link(spr_ob)
        spr_ob.parent = spr_empty
        spr_ob.matrix_parent_inverse = Matrix.Identity(4)
        spr_ob.location = (0.0, 0.0, 0.0)
        out["springs"][tag] = spr_empty

        # ---- air bellows actuator on top of the housing (vertical, ribbed) ----
        bel_empty = _empty_obj("caliper_bellows_%s" % tag)
        bel_empty.matrix_world = Mcal @ Matrix.Translation((sx * hxc, 0.0, z1 + 0.095))
        H0 = C.CAL_BELLOWS_H_OPEN
        ribs = 5
        rr = []
        nring = ribs * 2 + 2
        bv2, bf2 = [], []
        ring_r = []
        for i in range(nring):
            t = i / float(nring - 1)
            r = 0.062 if (i % 2 == 0 or i in (0, nring - 1)) else 0.048
            ring_r.append((t * H0, r))
        segsd = 28
        for (zz, rr_) in ring_r:
            for a in range(segsd):
                ang = 2.0 * math.pi * a / segsd
                bv2.append((rr_ * math.cos(ang), rr_ * math.sin(ang), zz))
        for i in range(nring - 1):
            for a in range(segsd):
                b = (a + 1) % segsd
                bf2.append((i * segsd + a, i * segsd + b, (i + 1) * segsd + b, (i + 1) * segsd + a))
        bme = bpy.data.meshes.new("caliper_bellows_%s_mesh" % tag)
        bme.from_pydata(bv2, [], bf2)
        bme.update()
        recalc(bme)
        bme.materials.append(M["bellows"])
        bme.shade_smooth()
        bob = bpy.data.objects.new("caliper_bellows_%s_mesh" % tag, bme)
        bpy.context.scene.collection.objects.link(bob)
        bob.parent = bel_empty
        bob.matrix_parent_inverse = Matrix.Identity(4)
        out["bellows"][tag] = bel_empty
        # top plate of the bellows (moves with it)
        tpl = []
        tpl.append(("alloy", Matrix.Identity(4), (0.15, 0.15, 0.022), (0.0, 0.0, H0 + 0.011)))
        tp = add_boxes_multi("caliper_bellows_cap_%s" % tag, tpl, bevel=0.006, smooth_angle=40.0)
        tp.parent = bel_empty
        tp.matrix_parent_inverse = Matrix.Identity(4)
    S["caliper"] = out
    return out


def animate_caliper(frame):
    """Spring-applied fin brake: air dumps at CLAMP_START, the springs extend and push both
    pads onto the steel fin by CLAMP_FRAME.  Pure function of frame (open state at c = 0)."""
    cal = S.get("caliper")
    if not cal:
        return
    c = C.clamp_curve(frame)
    Mcal = C.get_brake_run().frame(C.CAL_S)
    dx = C.CAL_PAD_X_OPEN - C.CAL_PAD_X_CLOSED
    z_top = C.CAL_Z_TOP
    hxc = 0.5 * (C.CAL_HOUSING_X0 + C.CAL_HOUSING_X1)
    L0 = C.CAL_SPRING_LEN_OPEN
    L = L0 + (C.CAL_SPRING_LEN_CLOSED - L0) * c
    H0 = C.CAL_BELLOWS_H_OPEN
    H = H0 + (C.CAL_BELLOWS_H_CLOSED - H0) * c
    for sx, tag in ((1, "R"), (-1, "L")):
        cal["pads"][tag].matrix_world = Mcal @ Matrix.Translation((-sx * dx * c, 0.0, 0.0))
        Mspr = Mcal @ Matrix.Translation((sx * C.CAL_SPRING_X, 0.0, C.CAL_PAD_Z)) @ Matrix.Diagonal((L / L0, 1.0, 1.0, 1.0))
        if sx < 0:
            Mspr = Mspr @ Matrix.Rotation(math.pi, 4, "Z")
        cal["springs"][tag].matrix_world = Mspr
        cal["bellows"][tag].matrix_world = (Mcal @ Matrix.Translation((sx * hxc, 0.0, z_top + 0.095))
                                            @ Matrix.Diagonal((1.0, 1.0, H / H0, 1.0)))


def _build_platform(grp):
    """Simple station platform on the left side of the caliper with warm lamp posts."""
    br = C.get_brake_run()
    M = S["mats"]
    verts, faces = [], []
    lamps = []
    s = C.CAL_S - 3.6
    # deck slabs following the run
    while s < C.CAL_S + 3.8:
        Mx = br.frame(s)
        # deck: left side, top level with the caliper base (z ~ -0.42)
        add_box(verts, faces, Mx, (2.3, 1.23, 0.12), center=(-2.35, 0.0, -0.46))
        # teal edge beam
        add_box(verts, faces, Mx, (0.09, 1.22, 0.20), center=(-1.24, 0.0, -0.50))
        s += 1.2
    deck = mesh_obj("station_deck", verts, faces, M["spine"])
    mod = deck.modifiers.new("bevel", "BEVEL")
    mod.width = 0.014
    mod.segments = 2
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(40)
    deck.data.shade_smooth()
    deck.data.set_sharp_from_angle(angle=math.radians(40))
    grp.append(deck)
    # posts
    pv, pf = [], []
    lv, lf = [], []
    for sp in (C.CAL_S - 3.4, C.CAL_S - 0.4, C.CAL_S + 3.2):
        Mx = br.frame(sp)
        base = Mx @ Vector((-3.3, 0.0, -0.42))
        top = Mx @ Vector((-3.3, 0.0, -0.42 + 2.9))
        add_cyl(pv, pf, base, top, 0.055, 0.045, segs=16)
        # lamp arm + globe
        arm = Mx @ Vector((-2.95, 0.0, -0.42 + 2.86))
        add_box(pv, pf, Mx, (0.62, 0.06, 0.06), center=(-3.05, 0.0, -0.42 + 2.86))
        g = Mx @ Vector((-2.80, 0.0, -0.42 + 2.80))
        add_cyl(lv, lf, g + Vector((0, 0, -0.10)), g + Vector((0, 0, -0.24)), 0.085, 0.115, segs=20)
        lamps.append(g + Vector((0.0, 0.0, -0.22)))
    posts = mesh_obj("station_posts", pv, pf, M["teal"], smooth_angle=45.0)
    grp.append(posts)
    bulb = mesh_obj("station_lamps", lv, lf, M["lamp_warm"], smooth_angle=60.0)
    grp.append(bulb)
    # warm practical point lights
    for i, lp in enumerate(lamps):
        li = bpy.data.lights.new("station_light_%d" % i, "POINT")
        li.energy = 26.0
        li.color = (1.0, 0.72, 0.44)
        li.shadow_soft_size = 0.16
        ob = bpy.data.objects.new("station_light_%d" % i, li)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = lp
        S.setdefault("station_lights", []).append(ob)
    # side rail on the outer deck edge
    rv, rf = [], []
    for sp in (C.CAL_S - 3.4, C.CAL_S - 2.2, C.CAL_S - 1.0, C.CAL_S + 0.2, C.CAL_S + 1.4, C.CAL_S + 2.6, C.CAL_S + 3.4):
        Mx = br.frame(sp)
        add_box(rv, rf, Mx, (0.05, 0.05, 0.92), center=(-3.42, 0.0, -0.42 + 0.46))
    Mx = br.frame(C.CAL_S)
    add_box(rv, rf, Mx, (0.055, 7.1, 0.055), center=(-3.42, 0.0, -0.42 + 0.90))
    add_box(rv, rf, Mx, (0.04, 7.1, 0.04), center=(-3.42, 0.0, -0.42 + 0.50))
    rail = mesh_obj("station_rail", rv, rf, M["alloy"], smooth_angle=45.0)
    grp.append(rail)
    # warm fill for the fin-brake close-ups: a small source tucked into the dark pocket behind
    # the caliper (camera side), so the pad backs and coil springs in S16 are readable.
    li = bpy.data.lights.new("caliper_fill", "POINT")
    li.energy = 26.0
    li.color = (1.0, 0.88, 0.74)
    li.shadow_soft_size = 0.10
    ob = bpy.data.objects.new("caliper_fill", li)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = br.frame(C.CAL_S) @ Vector((-0.50, -0.54, 0.34))
    S["caliper_fill"] = ob
    return grp


# ===========================================================================
# X-ray FX: eddy-current swirls inside the copper fin + opposing gold arcs
# ===========================================================================
def build_fx():
    """FX meshes parented to empty roots (moved by c_shots to the fin centre in the run frame)."""
    M = S["mats"]
    # root empties (world matrices set every frame by c_shots)
    swirl_root = _empty_obj("fx_swirl_root")
    arc_root = _empty_obj("fx_arc_root")

    # ---- eddy swirls: 3 stations along the fin, spiral tube on each face ----
    fin_mid_z = 0.5 * (C.BFIN_ZTOP + C.BFIN_ZBOT)    # -0.14
    face_x = 0.5 * C.BFIN_T + 0.0045                 # just proud of the copper face
    for k, ky in enumerate((-0.27, 0.0, 0.27)):
        objs = []
        for sx, tag in ((1, "R"), (-1, "L")):
            # spiral in the (y, z) plane at x = sx*face_x; handedness mirrors across the fin
            turns = 2.35
            npts = 56
            pts = []
            radii = []
            for i in range(npts):
                t = i / float(npts - 1)
                ang = 2.0 * math.pi * turns * t
                r = 0.010 + (0.086 - 0.010) * t
                yy = ky + sx * r * math.cos(ang)
                zz = fin_mid_z + r * math.sin(ang)
                pts.append((sx * face_x, yy, zz))
                radii.append(0.0042 + 0.0040 * (1.0 - t))
            ob = _mesh_obj_parented("fx_swirl_%d_%s" % (k, tag),
                                    _tube_along("fx_swirl_%d_%s" % (k, tag), pts, radii, "fx_swirl", segs=8),
                                    parent=swirl_root)
            objs.append(ob)
            # bright core: short straight tube cluster at the spiral centre
            core_pts = [(sx * (face_x + 0.001), ky - 0.016, fin_mid_z), (sx * (face_x + 0.001), ky + 0.016, fin_mid_z)]
            cob = _mesh_obj_parented("fx_core_%d_%s" % (k, tag),
                                     _tube_along("fx_core_%d_%s" % (k, tag), core_pts, 0.0075, "fx_swirl_core", segs=8),
                                     parent=swirl_root)
            objs.append(cob)
        S.setdefault("fx_swirls", []).extend(objs)
    # rim glow strips on the fin edges (thin lines along the lower edge)
    for sy, tag in ((-1, "lead"), (1, "trail")):
        pass
    S["fx_swirl_root"] = swirl_root

    # ---- opposing arcs: from the fin faces out to the magnet pole faces ----
    # (built in car/fin-local coords; the fin slides between the magnet rows at z = MAG_Z)
    zc = C.MAG_Z
    for sx, tag in ((1, "R"), (-1, "L")):
        for j, ay in enumerate((-0.30, -0.15, 0.0, 0.15, 0.30)):
            # arc from fin face (x = sx*0.017) bulging forward/out to the block inner face (x = sx*(MAG_X-0.058))
            x_in = sx * (0.5 * C.BFIN_T + 0.003)
            x_out = sx * (C.MAG_X - 0.058)
            pts = []
            n = 12
            for i in range(n):
                t = i / float(n - 1)
                # quadratic bezier: start at fin face (z top-ish), control outward, end at magnet face
                p0 = Vector((x_in, ay - 0.105, zc + 0.045))
                p1 = Vector((sx * 0.5 * (abs(x_in) + abs(x_out)) + sx * 0.012, ay - 0.02, zc + 0.075))
                p2 = Vector((x_out, ay + 0.075, zc - 0.012))
                q = p0 * ((1 - t) ** 2) + p1 * (2 * t * (1 - t)) + p2 * (t * t)
                # jagged ripple
                q.x += sx * 0.0035 * math.sin(t * 9.0 + j * 1.7)
                q.z += 0.004 * math.sin(t * 7.0 + j)
                pts.append(tuple(q))
            ob = _mesh_obj_parented("fx_arc_%s_%d" % (tag, j),
                                    _tube_along("fx_arc_%s_%d" % (tag, j), pts, 0.0048, "fx_arc", segs=7),
                                    parent=arc_root)
            S.setdefault("fx_arcs", []).append(ob)
    S["fx_arc_root"] = arc_root
    return {"swirl_root": swirl_root, "arc_root": arc_root}
