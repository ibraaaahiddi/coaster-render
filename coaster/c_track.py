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
