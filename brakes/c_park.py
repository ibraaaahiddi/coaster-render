"""Procedural theme-park backdrop for the brakes film (how-roller-coasters-stop).

Everything is generated from code (no downloaded assets): a park peninsula in the
south-west lagoon with a golden giga coaster, a coral family coaster on the left hill,
a turning Ferris wheel with coloured gondolas, striped big-top tents, a drop tower, a
carousel pavilion, a striped entrance gate, rows of trees and palms, bunting lines and
three drifting hot-air balloons.  All of it sits 55-150 m from the brake run so it
frames the wide shots (S1, S12, S14, S17, S18) without crowding the close-ups.

Park-anchored coordinates:
    A  = PARK_ANCHOR (front-centre of the park, at the entrance gate)
    u  = screen-right as seen from the brake run  (-0.707, +0.707)
    v  = away from the brake run                  (-0.707, -0.707)
"""
import math

import bpy
from mathutils import Matrix, Vector

import c_common as C
from c_common import S, clamp, lerp
from c_track import mesh_obj, add_box, add_cyl, recalc

PARK_ANCHOR = (-74.0, -80.0)
AX_U = (-0.70710678, 0.70710678)
AX_V = (-0.70710678, -0.70710678)


def _pw(u, v, z=0.0):
    return Vector((PARK_ANCHOR[0] + u * AX_U[0] + v * AX_V[0],
                   PARK_ANCHOR[1] + u * AX_U[1] + v * AX_V[1],
                   z))


def _mat(name, color, **kw):
    from c_materials import _make
    m = S["mats"].get(name)
    return m if m is not None else _make(name, color, **kw)


def _park_materials():
    M = S["mats"]
    _mat("park_lawn", "#4c8f3e", rough=0.86)
    _mat("park_lawn_dark", "#3a7a3a", rough=0.9)
    _mat("park_gold", "#ffb61a", rough=0.24, coat=0.7, coat_rough=0.08)
    _mat("park_coral", "#f2512e", rough=0.24, coat=0.7, coat_rough=0.08)
    _mat("park_mint", "#35c47a", rough=0.26, coat=0.6, coat_rough=0.08)
    _mat("park_sky", "#2aa7e0", rough=0.26, coat=0.6, coat_rough=0.08)
    _mat("park_pink", "#ff7fa8", rough=0.4, coat=0.3)
    _mat("park_white", "#f7efe0", rough=0.35, coat=0.4)
    _mat("park_iron", "#2a3340", rough=0.42, metal=0.5, coat=0.2)
    _mat("park_steel", "#dfe5ec", rough=0.28, metal=0.8)
    _mat("park_wood", "#b07a45", rough=0.62)
    _mat("park_trunk", "#6b4a2e", rough=0.8)
    _mat("park_leaf", "#2f7d3b", rough=0.8)
    _mat("park_leaf2", "#4aa04a", rough=0.8)
    _mat("park_palm", "#3f9b4a", rough=0.8)
    _mat("park_rock", "#6f7d6a", rough=0.9)
    _mat("park_balloon_a", "#ff5a3c", rough=0.45, coat=0.2)
    _mat("park_balloon_b", "#ffe4b0", rough=0.45, coat=0.2)
    _mat("park_balloon_c", "#2aa7e0", rough=0.45, coat=0.2)
    _mat("park_balloon_d", "#ffcf3a", rough=0.45, coat=0.2)
    _mat("park_basket", "#7a5230", rough=0.7)
    return M


# ---------------------------------------------------------------------------
# low-level mesh helpers (single mesh, per-face materials)
# ---------------------------------------------------------------------------
class _Builder:
    """Accumulates boxes / cylinders / ellipsoids / triangles with per-face materials."""

    def __init__(self):
        self.verts, self.faces, self.fm, self.mats = [], [], [], []

    def _mi(self, mk):
        if mk not in self.mats:
            self.mats.append(mk)
        return self.mats.index(mk)

    def box(self, mk, size, center, M=None):
        mi = self._mi(mk)
        n0 = len(self.faces)
        add_box(self.verts, self.faces, M or Matrix.Identity(4), size, center=center)
        self.fm.extend([mi] * (len(self.faces) - n0))

    def cyl(self, mk, p0, p1, r0, r1=None, segs=10, caps=True):
        p0, p1 = Vector(p0), Vector(p1)
        if r1 is None:
            r1 = r0
        mi = self._mi(mk)
        d = p1 - p0
        if d.length < 1e-6:
            return
        q = d.to_track_quat("Z", "Y")
        b = len(self.verts)
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            ca, sa = math.cos(a), math.sin(a)
            pa = p0 + q @ Vector((ca * r0, sa * r0, 0.0))
            pb = p1 + q @ Vector((ca * r1, sa * r1, 0.0))
            self.verts.append((pa.x, pa.y, pa.z))
            self.verts.append((pb.x, pb.y, pb.z))
        for i in range(segs):
            j = (i + 1) % segs
            self.faces.append((b + 2 * i, b + 2 * j, b + 2 * j + 1, b + 2 * i + 1))
            self.fm.append(mi)
        if caps:
            c0 = len(self.verts)
            self.verts.append(tuple(p0))
            c1 = len(self.verts)
            self.verts.append(tuple(p1))
            for i in range(segs):
                j = (i + 1) % segs
                self.faces.append((c0, b + 2 * j, b + 2 * i))
                self.fm.append(mi)
                self.faces.append((c1, b + 2 * i + 1, b + 2 * j + 1))
                self.fm.append(mi)

    def ellipsoid(self, mk, center, radii, segs=10, rings=6):
        mi = self._mi(mk)
        cx, cy, cz = center
        rx, ry, rz = radii
        b = len(self.verts)
        self.verts.append((cx, cy, cz + rz))
        for ir in range(1, rings):
            th = math.pi * ir / rings
            for i in range(segs):
                ph = 2.0 * math.pi * i / segs
                self.verts.append((cx + rx * math.sin(th) * math.cos(ph),
                                   cy + ry * math.sin(th) * math.sin(ph),
                                   cz + rz * math.cos(th)))
        bot = b + 1 + (rings - 1) * segs
        self.verts.append((cx, cy, cz - rz))

        def vid(ir, i):
            return b + 1 + (ir - 1) * segs + (i % segs)

        for i in range(segs):
            self.faces.append((b, vid(1, i), vid(1, i + 1)))
            self.fm.append(mi)
        for ir in range(1, rings - 1):
            for i in range(segs):
                self.faces.append((vid(ir, i), vid(ir + 1, i), vid(ir + 1, i + 1), vid(ir, i + 1)))
                self.fm.append(mi)
        for i in range(segs):
            self.faces.append((bot, vid(rings - 1, i + 1), vid(rings - 1, i)))
            self.fm.append(mi)

    def tri(self, mk, a, b, c):
        mi = self._mi(mk)
        n0 = len(self.verts)
        self.verts.extend([tuple(a), tuple(b), tuple(c)])
        self.faces.append((n0, n0 + 1, n0 + 2))
        self.fm.append(mi)

    def quad(self, mk, a, b, c, d):
        mi = self._mi(mk)
        n0 = len(self.verts)
        self.verts.extend([tuple(a), tuple(b), tuple(c), tuple(d)])
        self.faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
        self.fm.append(mi)

    def to_obj(self, name, smooth_angle=None, bevel=0.0):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.verts, [], self.faces)
        me.update()
        recalc(me)
        for mk in self.mats:
            me.materials.append(S["mats"][mk])
        me.polygons.foreach_set("material_index", self.fm)
        if smooth_angle is not None:
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(smooth_angle))
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        if bevel > 0.0:
            mod = ob.modifiers.new("bevel", "BEVEL")
            mod.width = bevel
            mod.segments = 2
            mod.limit_method = "ANGLE"
            mod.angle_limit = math.radians(40)
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(smooth_angle or 40.0))
        me.update()
        return ob

# ---------------------------------------------------------------------------
# terrain: low park peninsula + two hills
# ---------------------------------------------------------------------------
def _dome(b, mk, u, v, rx, ry, top_h, nseg=36, nring=6, wob=0.0, seed=0.0, skirt=0.9, curve=0.62):
    c = _pw(u, v, 0.0)

    def pt(a, rr, z):
        w = 1.0 + wob * (math.sin(3.0 * a + seed) + 0.55 * math.sin(5.0 * a + 2.3 * seed))
        cu = math.cos(a) * rx * rr * w
        cv = math.sin(a) * ry * rr * w
        return (c.x + cu * AX_U[0] + cv * AX_V[0], c.y + cu * AX_U[1] + cv * AX_V[1], z)

    mi = b._mi(mk)
    b.verts.append((c.x, c.y, top_h))
    ring0 = len(b.verts)
    for k in range(1, nring + 1):
        t = k / float(nring)
        rr = t ** curve
        z = top_h * (1.0 - t * t) ** 0.72
        for i in range(nseg):
            b.verts.append(pt(2.0 * math.pi * i / nseg, rr, z))
    skirt0 = len(b.verts)
    for i in range(nseg):
        b.verts.append(pt(2.0 * math.pi * i / nseg, 1.035, -skirt))

    def vid(k, i):
        return ring0 + (k - 1) * nseg + (i % nseg)

    for i in range(nseg):
        b.faces.append((0, vid(1, i), vid(1, i + 1)))
        b.fm.append(mi)
    for k in range(1, nring):
        for i in range(nseg):
            b.faces.append((vid(k, i), vid(k + 1, i), vid(k + 1, i + 1), vid(k, i + 1)))
            b.fm.append(mi)
    for i in range(nseg):
        b.faces.append((vid(nring, i), skirt0 + i, skirt0 + (i + 1) % nseg, vid(nring, i + 1)))
        b.fm.append(mi)


# ---------------------------------------------------------------------------
# coasters (tube rails + spine + ties + columns)
# ---------------------------------------------------------------------------
def _catmull(pts, n=12):
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(n):
            t = j / float(n)
            out.append(0.5 * ((2.0 * p1) + (-p0 + p2) * t + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t * t
                              + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t * t * t))
    out.append(pts[-1])
    return out


def _coaster(b, uvz_pts, mk_track, mk_support, mk_tie="park_white", gauge=0.62, spine_drop=1.15,
             col_step=5, sub=12, r_rail=0.17, r_spine=0.30, col_r=0.34, start_skip=0, end_skip=0):
    world = [_pw(u, v, z) for (u, v, z) in uvz_pts]
    pts = _catmull(world, sub)
    up = Vector((0.0, 0.0, 1.0))
    n = len(pts)
    frames = []
    for i, p in enumerate(pts):
        a = pts[max(0, i - 2)]
        c = pts[min(n - 1, i + 2)]
        t = (c - a)
        if t.length < 1e-6:
            t = Vector((1, 0, 0))
        t.normalize()
        side = t.cross(up)
        if side.length < 1e-4:
            side = Vector((1, 0, 0))
        side.normalize()
        lift = side.cross(t).normalized()
        frames.append((p, t, side, lift))
    for i in range(n - 1):
        p0, _, s0, l0 = frames[i]
        p1, _, s1, l1 = frames[i + 1]
        for sgn in (-1.0, 1.0):
            b.cyl(mk_track, p0 + s0 * (sgn * gauge), p1 + s1 * (sgn * gauge), r_rail, segs=7, caps=False)
        b.cyl(mk_support, p0 - l0 * spine_drop * 0.5, p1 - l1 * spine_drop * 0.5,
              r_spine, segs=8, caps=False)
        if i % 2 == 0:
            b.cyl(mk_tie, p0 + s0 * (gauge + 0.08), p0 - s0 * (gauge + 0.08), 0.075, segs=5, caps=False)
            b.cyl(mk_tie, p0 + s0 * (gauge + 0.02) - l0 * spine_drop * 0.5, p0 - s0 * (gauge + 0.02) - l0 * spine_drop * 0.5,
                  0.07, segs=5, caps=False)
    cols = []
    for i in range(start_skip, n - end_skip):
        if (i - start_skip) % col_step != 0:
            continue
        p = frames[i][0]
        top = Vector((p.x, p.y, p.z - spine_drop - 0.1))
        if top.z < 1.6:
            continue
        b.cyl(mk_support, (p.x, p.y, -0.8), tuple(top), col_r, col_r * 0.78, segs=10, caps=False)
        b.box(mk_support, (1.5, 1.5, 0.7), (p.x, p.y, -0.25))
        cols.append(top)
    # diagonal ties between neighbouring columns (keeps the structure readable at distance)
    for k in range(0, len(cols) - 1, 2):
        a, c = cols[k], cols[k + 1]
        if abs(a.z - c.z) < 14.0:
            b.cyl(mk_support, tuple(a - Vector((0, 0, 0.6))), tuple(c - Vector((0, 0, 1.2))), 0.13, segs=6, caps=False)
    return pts


# ---------------------------------------------------------------------------
# Ferris wheel
# ---------------------------------------------------------------------------
def _build_ferris(b, u, v, R, hub_z, ngon=16):
    M = S["mats"]
    hub = _pw(u, v, hub_z)
    two_pi = 2.0 * math.pi
    # static supports (world coords)
    for sv in (-1.0, 1.0):
        foot_u = 7.0
        base_l = _pw(u - foot_u, v + sv * 3.4, -0.4)
        base_r = _pw(u + foot_u, v + sv * 3.4, -0.4)
        top = _pw(u, v + sv * 2.1, hub_z)
        b.cyl("park_white", tuple(base_l), tuple(top), 0.55, 0.36, segs=10, caps=False)
        b.cyl("park_white", tuple(base_r), tuple(top), 0.55, 0.36, segs=10, caps=False)
        mid = _pw(u, v + sv * 3.1, hub_z * 0.5)
        b.cyl("park_white", tuple(_pw(u - foot_u * 0.5, v + sv * 2.75, hub_z * 0.5)), tuple(mid), 0.22, segs=7, caps=False)
        b.cyl("park_white", tuple(_pw(u + foot_u * 0.5, v + sv * 2.75, hub_z * 0.5)), tuple(mid), 0.22, segs=7, caps=False)
        b.box("park_white", (2.2, 1.4, 1.4), tuple(_pw(u - foot_u, v + sv * 3.4, 0.2)))
        b.box("park_white", (2.2, 1.4, 1.4), tuple(_pw(u + foot_u, v + sv * 3.4, 0.2)))
    b.cyl("park_steel", tuple(_pw(u, v - 2.4, hub_z)), tuple(_pw(u, v + 2.4, hub_z)), 0.85, segs=16)
    b.box("park_wood", (17.0, 7.0, 1.0), tuple(_pw(u, v, 0.5)))
    b.box("park_white", (17.4, 0.3, 0.35), tuple(_pw(u, v - 3.5, 1.15)))
    b.box("park_coral", (17.4, 0.3, 0.35), tuple(_pw(u, v + 3.5, 1.15)))
    # wheel mesh in local frame: local X = AX_U, Y = AX_V, Z = up  (spin about local Y)
    E = bpy.data.objects.new("ferris_root", None)
    E.empty_display_size = 1.0
    bpy.context.scene.collection.objects.link(E)
    E.location = hub
    E.rotation_euler = (Matrix(((AX_U[0], AX_V[0], 0.0),
                                (AX_U[1], AX_V[1], 0.0),
                                (0.0, 0.0, 1.0)))).to_euler()

    wb = _Builder()
    nseg = 40
    for y in (-1.25, 1.25):
        for i in range(nseg):
            a0 = two_pi * i / nseg
            a1 = two_pi * (i + 1) / nseg
            wb.cyl("park_white", (R * math.cos(a0), y, R * math.sin(a0)),
                   (R * math.cos(a1), y, R * math.sin(a1)), 0.30, segs=6, caps=False)
        for k in range(ngon):
            a = two_pi * k / ngon
            wb.cyl("park_steel", (0.0, y, 0.0), (R * math.cos(a), y, R * math.sin(a)), 0.10, segs=5, caps=False)
    for k in range(ngon):
        a = two_pi * k / ngon
        wb.cyl("park_steel", (R * math.cos(a), -1.25, R * math.sin(a)), (R * math.cos(a), 1.25, R * math.sin(a)),
               0.09, segs=5, caps=False)
    wb.cyl("park_coral", (0.0, -1.9, 0.0), (0.0, 1.9, 0.0), 1.05, 0.85, segs=14)
    wheel = wb.to_obj("ferris_wheel", smooth_angle=60.0)
    wheel.parent = E

    # gondolas: separate objects kept upright + placed each frame
    gondolas = []
    cols = ["park_coral", "park_gold", "park_mint", "park_sky", "park_pink", "park_white"]
    for k in range(ngon):
        gb = _Builder()
        mk = cols[k % len(cols)]
        gb.ellipsoid(mk, (0.0, 0.0, -1.55), (1.15, 1.05, 1.15), segs=10, rings=6)
        gb.cyl("park_white", (0.0, 0.0, -2.45), (0.0, 0.0, -2.75), 0.95, 0.55, segs=10)
        gb.cyl("park_iron", (0.0, 0.0, 0.0), (0.0, 0.0, -0.55), 0.09, segs=5)
        gb.cyl("park_steel", (0.0, 0.0, -0.55), (0.0, 0.0, -0.90), 0.42, 0.26, segs=8)
        g = gb.to_obj("ferris_gondola_%02d" % k, smooth_angle=50.0)
        gondolas.append(g)
    S.setdefault("park", {})["ferris"] = {"hub": hub, "R": R, "E": E, "wheel": wheel,
                                         "gondolas": gondolas, "phase": 0.35}
    return E


# ---------------------------------------------------------------------------
# big-top tents, drop tower, carousel, entrance gate
# ---------------------------------------------------------------------------
def _tent(b, u, v, R, wall_h, roof_h, mkA, mkB, nseg=20, flag_mk=None):
    c = _pw(u, v, 0.0)
    mi_a, mi_b = b._mi(mkA), b._mi(mkB)

    def P(a, r, z):
        return (c.x + math.cos(a) * r, c.y + math.sin(a) * r, z)

    rings = [(R, wall_h), (R * 0.94, wall_h + roof_h * 0.24), (R * 0.72, wall_h + roof_h * 0.58),
             (R * 0.38, wall_h + roof_h * 0.86)]
    base = len(b.verts)
    for rr, zz in rings:
        for i in range(nseg):
            b.verts.append(P(2.0 * math.pi * i / nseg, rr, zz))
    apex = len(b.verts)
    b.verts.append((c.x, c.y, wall_h + roof_h))

    def vid(k, i):
        return base + k * nseg + (i % nseg)

    for k in range(len(rings) - 1):
        for i in range(nseg):
            b.faces.append((vid(k, i), vid(k, i + 1), vid(k + 1, i + 1), vid(k + 1, i)))
            b.fm.append(mi_a if i % 2 == 0 else mi_b)
    for i in range(nseg):
        b.faces.append((vid(len(rings) - 1, i), vid(len(rings) - 1, i + 1), apex))
        b.fm.append(mi_a if i % 2 == 0 else mi_b)
    # wall band
    w0 = len(b.verts)
    for i in range(nseg):
        a = 2.0 * math.pi * i / nseg
        b.verts.append(P(a, R * 1.01, wall_h))
    for i in range(nseg):
        a = 2.0 * math.pi * i / nseg
        b.verts.append(P(a, R * 1.03, -0.5))
    for i in range(nseg):
        j = (i + 1) % nseg
        b.faces.append((w0 + i, w0 + j, w0 + nseg + j, w0 + nseg + i))
        b.fm.append(mi_a if i % 2 == 0 else mi_b)
    # flag pole + pennant
    fmk = flag_mk or mkA
    b.cyl("park_steel", (c.x, c.y, wall_h + roof_h - 0.1), (c.x, c.y, wall_h + roof_h + 1.9), 0.07, segs=5)
    b.tri(fmk, (c.x, c.y, wall_h + roof_h + 1.9), (c.x + 1.1 * AX_U[0], c.y + 1.1 * AX_U[1], wall_h + roof_h + 1.55),
          (c.x, c.y, wall_h + roof_h + 1.25))


def _drop_tower(b, u, v, H=38.0):
    c = _pw(u, v, 0.0)
    b.box("park_white", (7.5, 7.5, 1.0), (c.x, c.y, 0.4))
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        b.cyl("park_white", (c.x + sx * 1.35, c.y + sy * 1.35, 0.8), (c.x + sx * 0.80, c.y + sy * 0.80, H),
              0.46, 0.36, segs=8, caps=False)
    for z in (7.0, 14.0, 21.0, 28.0, 35.0):
        k = 1.35 - 0.55 * z / H
        b.cyl("park_white", (c.x - k, c.y - k, z), (c.x + k, c.y - k, z), 0.22, segs=5, caps=False)
        b.cyl("park_white", (c.x - k, c.y + k, z), (c.x + k, c.y + k, z), 0.22, segs=5, caps=False)
    # crown
    b.cyl("park_coral", (c.x, c.y, H), (c.x, c.y, H + 2.6), 3.6, 2.0, segs=14)
    b.cyl("park_gold", (c.x, c.y, H + 2.6), (c.x, c.y, H + 6.2), 2.0, 0.15, segs=14)
    # gondola ring
    zg = H * 0.64
    for i in range(14):
        a = 2.0 * math.pi * i / 14
        p = (c.x + 4.3 * math.cos(a), c.y + 4.3 * math.sin(a), zg)
        b.box(["park_coral", "park_gold", "park_white"][i % 3], (1.6, 1.25, 2.0), p)
    for i in range(14):
        a0 = 2.0 * math.pi * i / 14
        a1 = 2.0 * math.pi * (i + 1) / 14
        b.cyl("park_steel", (c.x + 4.3 * math.cos(a0), c.y + 4.3 * math.sin(a0), zg + 1.15),
              (c.x + 4.3 * math.cos(a1), c.y + 4.3 * math.sin(a1), zg + 1.15), 0.16, segs=5, caps=False)


def _carousel(b, u, v, R=6.8):
    c = _pw(u, v, 0.0)
    nseg = 24
    b.cyl("park_white", (c.x, c.y, 0.1), (c.x, c.y, 1.0), R, R, segs=28)
    b.cyl("park_gold", (c.x, c.y, 1.0), (c.x, c.y, 5.4), 1.05, 0.9, segs=14)
    b.cyl("park_gold", (c.x, c.y, 8.6), (c.x, c.y, 9.6), 0.16, 0.05, segs=8)
    b.ellipsoid("park_gold", (c.x, c.y, 8.55), (0.55, 0.55, 0.55), segs=10, rings=6)
    # striped roof
    base = len(b.verts)
    rr = [(R * 1.08, 5.25), (R * 0.86, 6.3), (R * 0.52, 7.35)]
    for r_, z_ in rr:
        for i in range(nseg):
            a = 2.0 * math.pi * i / nseg
            b.verts.append((c.x + r_ * math.cos(a), c.y + r_ * math.sin(a), z_))
    apex = len(b.verts)
    b.verts.append((c.x, c.y, 8.25))
    mi_a, mi_b = b._mi("park_sky"), b._mi("park_white")

    def vid(k, i):
        return base + k * nseg + (i % nseg)

    for k in range(len(rr) - 1):
        for i in range(nseg):
            b.faces.append((vid(k, i), vid(k, i + 1), vid(k + 1, i + 1), vid(k + 1, i)))
            b.fm.append(mi_a if i % 2 == 0 else mi_b)
    for i in range(nseg):
        b.faces.append((vid(len(rr) - 1, i), vid(len(rr) - 1, i + 1), apex))
        b.fm.append(mi_a if i % 2 == 0 else mi_b)
    # underside of the canopy (so it is not hollow from low cameras)
    under = len(b.verts)
    for i in range(nseg):
        a = 2.0 * math.pi * i / nseg
        b.verts.append((c.x + R * 1.06 * math.cos(a), c.y + R * 1.06 * math.sin(a), 5.2))
    b.verts.append((c.x, c.y, 6.0))
    for i in range(nseg):
        b.faces.append((under + nseg, under + (i + 1) % nseg, under + i))
        b.fm.append(mi_b)
    # poles + little horses
    for i in range(12):
        a = 2.0 * math.pi * (i + 0.5) / 12
        px, py = c.x + R * 0.78 * math.cos(a), c.y + R * 0.78 * math.sin(a)
        b.cyl("park_gold", (px, py, 1.0), (px, py, 5.25), 0.08, segs=5, caps=False)
        zh = 2.5 + 0.4 * math.sin(i * 1.7)
        mk = ["park_coral", "park_white", "park_gold", "park_mint"][i % 4]
        tx, ty = -math.sin(a), math.cos(a)
        b.box(mk, (1.25, 0.36, 0.5), (px, py, zh))
        b.box(mk, (0.34, 0.3, 0.7), (px + tx * 0.55, py + ty * 0.55, zh + 0.38))
        b.box("park_gold", (0.5, 0.4, 0.22), (px, py, zh + 0.32))


def _bunting(b, pA, pB, sag, nflag=11, fw=0.34, fh=0.78):
    cols = ["park_coral", "park_gold", "park_sky", "park_mint", "park_pink", "park_white"]
    A, B = Vector(pA), Vector(pB)
    d = B - A
    L = Vector((d.x, d.y, 0.0))
    if L.length < 1e-5:
        return
    L.normalize()
    n = 24
    prev = None
    for i in range(n + 1):
        t = i / float(n)
        p = A + d * t
        p.z -= sag * 4.0 * t * (1.0 - t)
        if prev is not None:
            b.cyl("park_iron", tuple(prev), tuple(p), 0.035, segs=4, caps=False)
        prev = p
    for k in range(nflag):
        t = (k + 0.5) / nflag
        p = A + d * t
        p.z -= sag * 4.0 * t * (1.0 - t) + 0.02
        b.tri(cols[k % len(cols)], tuple(p - L * fw), tuple(p + L * fw), tuple(p - Vector((0, 0, fh))))


def _lamp_post(b, p, h=5.2):
    p = Vector(p)
    b.cyl("park_iron", tuple(p), (p.x, p.y, p.z + h), 0.10, 0.07, segs=6)
    b.ellipsoid("lamp_warm", (p.x, p.y, p.z + h + 0.28), (0.34, 0.34, 0.38), segs=8, rings=5)
    b.cyl("park_iron", (p.x, p.y, p.z + h - 0.05), (p.x, p.y, p.z + h + 0.04), 0.2, 0.12, segs=6)
# ---------------------------------------------------------------------------
# vegetation
# ---------------------------------------------------------------------------
def _tree(b, u, v, z0, h, r, leaf="park_leaf"):
    c = _pw(u, v, 0.0)
    b.cyl("park_trunk", (c.x, c.y, z0 - 0.3), (c.x, c.y, z0 + h * 0.55), 0.20 * r, 0.14 * r, segs=6, caps=False)
    b.ellipsoid(leaf, (c.x, c.y, z0 + h * 0.70), (r, r, h * 0.42), segs=9, rings=5)
    b.ellipsoid(leaf, (c.x + 0.55 * r * AX_U[0], c.y + 0.55 * r * AX_U[1], z0 + h * 0.52),
                (r * 0.62, r * 0.62, h * 0.28), segs=8, rings=4)


def _palm(b, u, v, z0, h, lean_u=0.0):
    c = _pw(u, v, 0.0)
    segs = 5
    prev = Vector((c.x, c.y, z0 - 0.3))
    for k in range(1, segs + 1):
        t = k / float(segs)
        p = Vector((c.x + AX_U[0] * lean_u * t * t, c.y + AX_U[1] * lean_u * t * t, z0 + h * t))
        b.cyl("park_trunk", tuple(prev), tuple(p), lerp(0.32, 0.17, (k - 1) / float(segs)),
              lerp(0.32, 0.17, t), segs=6, caps=False)
        prev = p
    crown = prev
    for i in range(9):
        a = 2.0 * math.pi * i / 9.0 + 0.3
        d = Vector((math.cos(a), math.sin(a), 0.0))
        L = 1.55 + 0.25 * math.sin(i * 2.1)
        mid = crown + d * (L * 0.55) + Vector((0.0, 0.0, 0.34))
        tip = crown + d * L + Vector((0.0, 0.0, -0.60))
        side = Vector((-d.y, d.x, 0.0)) * 0.27
        b.quad("park_palm", tuple(crown + side * 0.2), tuple(mid + side), tuple(mid - side), tuple(crown - side * 0.2))
        b.tri("park_palm", tuple(mid + side), tuple(tip), tuple(mid - side))
    b.ellipsoid("park_trunk", (crown.x, crown.y, crown.z - 0.18), (0.28, 0.28, 0.22), segs=6, rings=4)


# ---------------------------------------------------------------------------
# hot-air balloons (returned as objects so c_park.animate can bob them)
# ---------------------------------------------------------------------------
def _balloon(mkA, mkB, u, v, z, R):
    gb = _Builder()
    nseg, nring = 16, 8
    mi_a, mi_b = gb._mi(mkA), gb._mi(mkB)
    th0, th1 = 0.10, 0.86 * math.pi

    def P(th, a, rr_mult=1.0):
        r = R * (math.sin(th) ** 0.88) * (1.0 - 0.10 * math.cos(th)) * rr_mult
        return (r * math.cos(a), r * math.sin(a), R * 1.06 * math.cos(th))

    top = len(gb.verts)
    gb.verts.append((0.0, 0.0, R * 1.06))
    ring0 = len(gb.verts)
    for k in range(nring):
        th = lerp(th0, th1, k / float(nring - 1))
        for i in range(nseg):
            gb.verts.append(P(th, 2.0 * math.pi * i / nseg))

    def vid(k, i):
        return ring0 + k * nseg + (i % nseg)

    for i in range(nseg):
        gb.faces.append((top, vid(0, i), vid(0, i + 1)))
        gb.fm.append(mi_a if i % 2 == 0 else mi_b)
    for k in range(nring - 1):
        for i in range(nseg):
            gb.faces.append((vid(k, i), vid(k + 1, i), vid(k + 1, i + 1), vid(k, i + 1)))
            gb.fm.append(mi_a if i % 2 == 0 else mi_b)
    zb = R * 1.06 * math.cos(th1)
    rb = R * (math.sin(th1) ** 0.88) * (1.0 - 0.10 * math.cos(th1))
    # neck ring closing the envelope
    gb.cyl("park_coral", (0.0, 0.0, zb), (0.0, 0.0, zb + 0.05), rb, rb, segs=nseg, caps=True)
    # basket + ropes
    zbk = zb - 2.6
    gb.box("park_basket", (0.95, 0.95, 0.9), (0.0, 0.0, zbk))
    gb.box("park_trunk", (1.05, 1.05, 0.14), (0.0, 0.0, zbk + 0.5))
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        gb.cyl("park_iron", (sx * 0.42, sy * 0.42, zbk + 0.45), (sx * rb * 0.8, sy * rb * 0.8, zb),
               0.025, segs=4, caps=False)
    ob = gb.to_obj("balloon_%s_%s" % (mkA[-1], mkB[-1]), smooth_angle=60.0)
    base = _pw(u, v, z)
    ob.location = base
    return ob, base


# ---------------------------------------------------------------------------
# entrance gate + sign lettering
# ---------------------------------------------------------------------------
def _gate(b):
    for sgn in (-1, 1):
        for k in range(6):
            mk = "park_coral" if k % 2 == 0 else "park_white"
            b.box(mk, (2.5, 2.5, 1.55), tuple(_pw(sgn * 8.6, 0.0, 0.55 + k * 1.55)))
        b.box("park_white", (3.1, 3.1, 0.4), tuple(_pw(sgn * 8.6, 0.0, 9.45)))
        b.ellipsoid("park_gold", tuple(_pw(sgn * 8.6, 0.0, 10.4)), (0.85, 0.85, 0.85), segs=10, rings=6)
    b.box("park_white", (19.6, 1.7, 2.0), tuple(_pw(0.0, 0.0, 8.55)))
    b.box("park_coral", (20.4, 1.95, 0.38), tuple(_pw(0.0, 0.0, 9.62)))
    b.box("park_gold", (20.4, 1.95, 0.38), tuple(_pw(0.0, 0.0, 7.5)))
    # wing walls
    for sgn in (-1, 1):
        b.box("park_white", (10.0, 0.7, 2.3), tuple(_pw(sgn * 19.5, 0.0, 1.15)))
        b.box("park_coral", (10.2, 0.85, 0.28), tuple(_pw(sgn * 19.5, 0.0, 2.4)))
        for k in range(3):
            px, py, pz = _pw(sgn * (24.0 + k * 6.0), 2.0, 0.0)
            b.cyl("park_white", (px, py, pz - 0.4), (px, py, pz + 6.4), 0.14, 0.10, segs=6)
            b.ellipsoid("park_gold", (px, py, pz + 6.6), (0.28, 0.28, 0.28), segs=7, rings=4)
    # text
    try:
        cu = bpy.data.curves.new("park_sign_text", "FONT")
        cu.body = "LAGOON PARK"
        cu.size = 2.05
        cu.extrude = 0.16
        cu.align_x = "CENTER"
        cu.align_y = "CENTER"
        cu.space_character = 1.08
        ob = bpy.data.objects.new("park_sign_text", cu)
        bpy.context.scene.collection.objects.link(ob)
        p = _pw(0.0, -0.98, 8.56)
        ob.location = p
        X = Vector((AX_U[0], AX_U[1], 0.0))
        Y = Vector((0.0, 0.0, 1.0))
        Z = Vector((-AX_V[0], -AX_V[1], 0.0))
        ob.rotation_euler = Matrix(((X.x, Y.x, Z.x), (X.y, Y.y, Z.y), (X.z, Y.z, Z.z))).to_euler()
        cu.materials.append(S["mats"]["park_coral"])
        S["park"]["sign_text"] = ob
    except Exception as exc:  # noqa: BLE001
        print("park sign text skipped:", exc, flush=True)


# ---------------------------------------------------------------------------
# park-wide animation (pure function of frame)
# ---------------------------------------------------------------------------
_GONDOLA_EULER = None


def animate(frame):
    pk = S.get("park")
    if not pk:
        return
    global _GONDOLA_EULER
    fe = pk.get("ferris")
    if fe:
        if _GONDOLA_EULER is None:
            _GONDOLA_EULER = Matrix(((AX_U[0], AX_V[0], 0.0),
                                     (AX_U[1], AX_V[1], 0.0),
                                     (0.0, 0.0, 1.0))).to_euler()
        R = fe["R"]
        hub = fe["hub"]
        ng = len(fe["gondolas"])
        ph = fe["phase"] + frame * (2.0 * math.pi / (30.0 * 26.0))
        for k, g in enumerate(fe["gondolas"]):
            a = ph + 2.0 * math.pi * k / ng
            g.location = (hub.x + R * math.cos(a) * AX_U[0], hub.y + R * math.cos(a) * AX_U[1],
                          hub.z + R * math.sin(a))
            g.rotation_euler = _GONDOLA_EULER
    for (ob, base, phase, amp) in pk.get("balloons", []):
        ob.location = (base.x + 0.9 * math.sin(frame * 0.035 + phase),
                       base.y + 0.5 * math.cos(frame * 0.028 + phase),
                       base.z + amp * math.sin(frame * 0.11 + phase * 1.7))


# ---------------------------------------------------------------------------
# build everything
# ---------------------------------------------------------------------------
def build_park():
    _park_materials()
    grp = S.setdefault("groups", {}).setdefault("park", [])
    pk = S.setdefault("park", {})
    pk["balloons"] = []
    b = _Builder()

    # ---- land --------------------------------------------------------------
    _dome(b, "park_lawn", 4.0, 46.0, 96.0, 56.0, 2.4, nseg=48, nring=6, wob=0.05, seed=1.2)
    _dome(b, "park_lawn_dark", -66.0, 42.0, 44.0, 28.0, 8.0, nseg=30, nring=6, wob=0.08, seed=3.1)
    _dome(b, "park_rock", 68.0, 66.0, 46.0, 34.0, 22.0, nseg=30, nring=6, wob=0.09, seed=5.3)
    _dome(b, "park_rock", 40.0, 82.0, 30.0, 24.0, 15.0, nseg=26, nring=5, wob=0.08, seed=7.7)
    _dome(b, "park_lawn_dark", -98.0, 84.0, 34.0, 26.0, 12.0, nseg=26, nring=5, wob=0.08, seed=9.4)

    # ---- entrance gate + sign ------------------------------------------------
    _gate(b)

    # ---- giga coaster (gold track, teal supports) ---------------------------
    giga = [
        (-64, 34, 2.2), (-56, 33, 10.0), (-49, 32, 24.0), (-43, 31, 38.0), (-38, 31, 45.0),
        (-34, 30, 42.0), (-28, 29, 29.0), (-22, 28, 14.0), (-17, 27, 4.5),
        (-10, 26, 11.5), (-3, 25, 19.5), (4, 24, 12.0), (10, 23, 4.5),
        (17, 22, 10.0), (23, 21, 16.0), (29, 20, 9.5), (34, 19, 4.5),
        (40, 18, 8.0), (46, 18, 12.0), (50, 21, 10.0), (48, 25, 6.5), (42, 27, 4.2),
        (33, 27, 3.2), (22, 27, 2.8), (10, 27, 2.6), (-2, 27, 2.6), (-14, 28, 2.6),
        (-28, 30, 2.6), (-42, 32, 2.6), (-56, 33, 2.4),
    ]
    _coaster(b, giga, "park_gold", "teal", col_step=6, sub=10)

    # ---- family coaster on the left hill (coral track, cream supports) ------
    fam = [
        (-102, 46, 11.0), (-94, 46, 12.0), (-86, 47, 17.5), (-80, 48, 13.0), (-75, 49, 10.5),
        (-68, 50, 15.5), (-62, 51, 19.0), (-56, 52, 14.0), (-50, 52, 11.5),
        (-45, 50, 15.0), (-41, 46, 13.0), (-40, 42, 10.5), (-46, 39, 10.0), (-56, 38, 10.0),
        (-68, 38, 10.0), (-80, 38, 10.0), (-92, 39, 10.0), (-101, 41, 10.6),
    ]
    _coaster(b, fam, "rail", "cream", col_step=5, sub=9, gauge=0.55, spine_drop=0.95,
             r_rail=0.15, r_spine=0.24, col_r=0.28)

    # ---- big top tents -------------------------------------------------------
    _tent(b, -6.0, 12.0, 6.4, 3.6, 6.2, "park_coral", "park_white")
    _tent(b, 13.0, 16.5, 5.2, 3.0, 5.0, "park_sky", "park_white")
    _tent(b, -24.0, 18.0, 4.6, 2.8, 4.4, "park_gold", "park_white")
    _tent(b, 30.0, 12.0, 4.4, 2.7, 4.2, "park_pink", "park_white")
    _tent(b, 6.0, 30.0, 5.6, 3.2, 5.4, "park_mint", "park_white")

    # ---- carousel + drop tower ----------------------------------------------
    _carousel(b, -21.0, 8.0, 6.4)
    _drop_tower(b, 24.0, 46.0, 38.0)

    # ---- promenade: lamp posts, flag poles, bunting ---------------------------
    poles = []
    for k in range(-5, 6):
        uu = k * 6.2
        px, py, pz = _pw(uu, 3.2, 1.6)
        b.cyl("park_white", (px, py, pz - 1.2), (px, py, pz + 6.4), 0.13, 0.09, segs=6)
        b.ellipsoid("park_gold", (px, py, pz + 6.6), (0.26, 0.26, 0.26), segs=7, rings=4)
        poles.append(Vector((px, py, pz + 6.2)))
    for k in range(len(poles) - 1):
        _bunting(b, poles[k], poles[k + 1], 1.25, nflag=8)
    for uu in (-30.0, -15.0, 15.0, 30.0):
        px, py, pz = _pw(uu, 1.2, 1.4)
        _lamp_post(b, (px, py, pz), 4.6)
    # bunting from the gate towers to the first poles
    for sgn in (-1, 1):
        a = _pw(sgn * 8.9, 0.0, 9.6)
        px, py, pz = _pw(sgn * 31.0, 3.2, 7.9)
        _bunting(b, a, (px, py, pz), 1.8, nflag=13)

    # ---- trees + palms (front shore, behind tents, on hills) -------------
    import random as _rnd
    rng = _rnd.Random(7)
    trees = [
        (-40, 6, 5.2, 2.3, "park_leaf"), (-34, 8, 6.0, 2.6, "park_leaf2"), (-28, 5, 4.6, 2.0, "park_leaf"),
        (24, 5, 5.4, 2.4, "park_leaf2"), (36, 6, 5.0, 2.2, "park_leaf"), (44, 9, 6.2, 2.7, "park_leaf"),
        (50, 14, 5.6, 2.4, "park_leaf2"), (-46, 14, 6.6, 2.8, "park_leaf"), (-36, 20, 5.8, 2.5, "park_leaf2"),
        (-58, 18, 6.8, 2.9, "park_leaf"), (-64, 26, 6.0, 2.6, "park_leaf2"), (40, 22, 5.6, 2.4, "park_leaf"),
        (24, 34, 6.4, 2.8, "park_leaf"), (-14, 34, 6.6, 2.8, "park_leaf2"), (2, 22, 5.0, 2.2, "park_leaf"),
        (-12, 24, 5.4, 2.3, "park_leaf2"), (16, 26, 5.2, 2.2, "park_leaf"),
    ]
    for (uu, vv, hh, rr, lk) in trees:
        _tree(b, uu, vv, 2.2, hh, rr, lk)
    # trees on the left hill flank and behind the coaster
    for k in range(14):
        uu = -110.0 + k * 5.0 + rng.uniform(-1.5, 1.5)
        vv = 66.0 + rng.uniform(-5.0, 8.0)
        _tree(b, uu, vv, 6.0, 6.0 + rng.uniform(0.0, 3.0), 2.6 + rng.uniform(-0.4, 0.6),
              "park_leaf" if k % 2 else "park_leaf2")
    for k in range(8):
        _tree(b, -24.0 + k * 6.5, 38.0 + rng.uniform(-2.0, 3.0), 2.2, 6.0 + rng.uniform(0.0, 2.5), 2.6 + rng.uniform(0.0, 0.5),
              "park_leaf" if k % 2 else "park_leaf2")
    # palms along the shore
    for (uu, vv, hh, ln) in ((-48, 3.5, 7.2, 1.2), (-42, 2.0, 6.4, -0.8), (-27, 1.5, 6.8, 0.9), (20, 2.0, 7.0, -0.9),
                             (25, 3.4, 6.2, 0.7), (41, 2.6, 7.4, 1.0), (46, 4.2, 6.6, -0.6), (9, 5.2, 6.2, 0.8),
                             (-15, 4.6, 6.6, -0.7), (-33, 11.0, 7.0, 0.6), (34, 8.0, 6.4, -0.8)):
        _palm(b, uu, vv, 1.8, hh, ln)

    ob = b.to_obj("park_statics", smooth_angle=42.0)
    grp.append(ob)

    # ---- Ferris wheel (own root + separate gondolas) -------------------------
    _build_ferris(b, -37.0, 13.5, 15.0, 18.0, ngon=16)

    # ---- hot-air balloons ----------------------------------------------------
    for (mkA, mkB, uu, vv, zz, R) in (
            ("park_balloon_a", "park_balloon_b", -76.0, 40.0, 66.0, 6.4),
            ("park_balloon_c", "park_balloon_b", 34.0, 70.0, 82.0, 7.2),
            ("park_balloon_d", "park_balloon_a", 80.0, 26.0, 60.0, 5.8),
            ("park_balloon_c", "park_balloon_d", -112.0, 86.0, 72.0, 6.0)):
        ob, base = _balloon(mkA, mkB, uu, vv, zz, R)
        pk["balloons"].append((ob, base, rng.uniform(0.0, 6.28), 0.9 + 0.3 * R / 6.4))
    return grp
