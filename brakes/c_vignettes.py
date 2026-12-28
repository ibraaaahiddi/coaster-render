"""Example-vignette props (owner request 27 Dec): every analogy is SHOWN on screen.

V1 bicycle brake rig (S3, S15)      - spoked alloy wheel + V-brake caliper on a cream plinth
V2 copper pipe + magnet demo (S7)   - cutaway copper tube, magnet stack gliding down
V3 whirlpool basin (S10)            - stone basin, vortex dimple + spiralling foam streaks
V4 spent-wave sandbar (S13)         - glassy wave sheet runs up a sandbar and collapses

Each builder places its set in world space and stores animation handles in
S["vig"][key]; c_shots.apply_frame() animates them as a pure function of the frame
(see animate_vignette below).  Bike and pipe plinths stand beside the brake-run
station so they stay in frame during the final pull-back (S17/S18).
"""
import math

import bpy
from mathutils import Matrix, Vector

import c_common as C
from c_common import S, clamp, lerp, smoothstep, smootherstep
from c_track import add_box, add_cyl, mesh_obj, recalc
from c_train import _mesh_from_parts, _empty, rounded_box_mesh

PI = math.pi


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def _torus_vf(R, r, seg_major=64, seg_minor=12, axis="x"):
    verts, faces = [], []
    for i in range(seg_major):
        a = 2.0 * PI * i / seg_major
        ca, sa = math.cos(a), math.sin(a)
        for j in range(seg_minor):
            b = 2.0 * PI * j / seg_minor
            rad = R + r * math.cos(b)
            ax = r * math.sin(b)
            if axis == "x":
                verts.append((ax, rad * ca, rad * sa))
            elif axis == "z":
                verts.append((rad * ca, rad * sa, ax))
            else:
                verts.append((ax, rad * sa, rad * ca))
    for i in range(seg_major):
        i2 = (i + 1) % seg_major
        for j in range(seg_minor):
            j2 = (j + 1) % seg_minor
            faces.append((i * seg_minor + j, i2 * seg_minor + j, i2 * seg_minor + j2, i * seg_minor + j2))
    return verts, faces


def _obj_mesh(name, parts, parent=None, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), smooth_angle=None):
    """parts: list of (verts, faces, mat_key) -> linked object under parent."""
    me = _mesh_from_parts(name, parts, smooth_angle=smooth_angle)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    ob.location = loc
    ob.rotation_euler = rot
    return ob


def _bar(name, p0, p1, sx, sy, mat, bevel=0.008, segs=2, parent=None, extra=0.0):
    """Rounded bar between two points (local z along p0->p1)."""
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = p1 - p0
    ob = rounded_box_mesh(name, (sx, sy, d.length + extra), mat, bevel, segs, 45.0)
    if parent is not None:
        ob.parent = parent
    ob.location = (p0 + p1) * 0.5
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return ob


def _cyl_part(parts, p0, p1, r0, r1, mat, segs=16):
    v, f = [], []
    add_cyl(v, f, p0, p1, r0, r1, segs=segs)
    parts.append((v, f, mat))


def _arc_shell(parts, z0, z1, ri, ro, a0, a1, nseg, mo, mi, mc):
    """Sector of a thick-walled tube between angles a0..a1 (solid: outer, inner, rims, cut faces)."""
    def P(r, a, z):
        return (r * math.cos(a), r * math.sin(a), z)
    ang = [a0 + (a1 - a0) * i / nseg for i in range(nseg + 1)]
    # outer wall
    v, f = [], []
    for a in ang:
        v.append(P(ro, a, z0))
        v.append(P(ro, a, z1))
    for i in range(nseg):
        f.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))
    parts.append((v, f, mo))
    # inner wall
    v, f = [], []
    for a in ang:
        v.append(P(ri, a, z0))
        v.append(P(ri, a, z1))
    for i in range(nseg):
        f.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    parts.append((v, f, mi))
    # top / bottom rims
    for zz, top in ((z0, False), (z1, True)):
        v, f = [], []
        for a in ang:
            v.append(P(ri, a, zz))
            v.append(P(ro, a, zz))
        for i in range(nseg):
            if top:
                f.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
            else:
                f.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))
        parts.append((v, f, mc))
    # radial cut faces
    if (a1 - a0) < 2.0 * PI - 1e-6:
        for k, a in enumerate((a0, a1)):
            v = [P(ri, a, z0), P(ro, a, z0), P(ro, a, z1), P(ri, a, z1)]
            f = [(0, 1, 2, 3)] if k == 0 else [(3, 2, 1, 0)]
            parts.append((v, f, mc))


# ---------------------------------------------------------------------------
# V1 - bicycle brake rig
# ---------------------------------------------------------------------------
BIKE_AXLE_Z = 0.385
PAD_X_OPEN = 0.036           # pad friction face |x| when open (rim face at 0.0125)
PAD_X_CLOSED = 0.0125
PAD_TRAVEL = PAD_X_OPEN - PAD_X_CLOSED


def build_bike_rig():
    M = S["mats"]
    br = C.get_brake_run()
    O = br.frame(C.VIG_BIKE_S) @ Vector((C.VIG_BIKE_X, 0.0, -0.52))
    root = _empty("bike_root")
    root.location = O
    # ---- plinth --------------------------------------------------------------
    parts = []
    _cyl_part(parts, (0, 0, -9.0), (0, 0, -0.05), 0.42, 0.47, "basin_stone", 56)
    _cyl_part(parts, (0, 0, -0.05), (0, 0, 0.0), 0.55, 0.55, "basin_stone", 72)
    _cyl_part(parts, (0, 0, 0.0), (0, 0, 0.004), 0.53, 0.53, "basin_stone", 72)
    tv, tf = _torus_vf(0.480, 0.0075, 72, 10, "z")
    parts.append(([(x, y, z + 0.004) for x, y, z in tv], tf, "brass"))
    _obj_mesh("bike_plinth", parts, parent=root, smooth_angle=50.0)

    # ---- wheel ---------------------------------------------------------------
    wheel = _empty("bike_wheel", parent=root, loc=(0.0, 0.0, BIKE_AXLE_Z))
    wp = []
    v, f = _torus_vf(0.330, 0.0175, 96, 14, "x")
    wp.append((v, f, "tyre"))
    v, f = _torus_vf(0.296, 0.0125, 96, 12, "x")
    wp.append((v, f, "alloy"))
    v, f = _torus_vf(0.276, 0.0055, 96, 8, "x")
    wp.append((v, f, "alloy"))
    spokes_v, spokes_f = [], []
    for k in range(28):
        a = 2.0 * PI * k / 28.0
        sgn = 1.0 if (k % 2 == 0) else -1.0
        hx = sgn * 0.030
        ang_h = a + sgn * 0.22
        p0 = Vector((hx, 0.026 * math.cos(ang_h), 0.026 * math.sin(ang_h)))
        p1 = Vector((sgn * 0.003, 0.294 * math.cos(a), 0.294 * math.sin(a)))
        add_cyl(spokes_v, spokes_f, p0, p1, 0.0014, 0.0014, segs=5)
    wp.append((spokes_v, spokes_f, "alloy"))
    hv, hf = [], []
    add_cyl(hv, hf, (-0.052, 0, 0), (0.052, 0, 0), 0.024, 0.024, segs=28)
    for sx in (-1, 1):
        add_cyl(hv, hf, (sx * 0.024, 0, 0), (sx * 0.033, 0, 0), 0.036, 0.036, segs=28)
    wp.append((hv, hf, "alloy"))
    av, af = [], []
    add_cyl(av, af, (-0.088, 0, 0), (0.088, 0, 0), 0.0065, 0.0065, segs=12)
    wp.append((av, af, "steel"))
    _obj_mesh("bike_wheel_mesh", wp, parent=wheel, smooth_angle=50.0)

    # ---- fork + post + crown -------------------------------------------------
    for sx, tag in ((1, "R"), (-1, "L")):
        b = rounded_box_mesh("bike_blade_%s" % tag, (0.020, 0.044, 0.500), "cream", 0.008, 2, 45.0)
        b.parent = root
        b.location = (sx * 0.062, 0.010, 0.635)
        dv, df = [], []
        add_cyl(dv, df, (sx * 0.052, 0.0, BIKE_AXLE_Z), (sx * 0.076, 0.0, BIKE_AXLE_Z), 0.024, 0.024, segs=18)
        _obj_mesh("bike_dropout_%s" % tag, [(dv, df, "alloy")], parent=root, smooth_angle=45.0)
    crown = rounded_box_mesh("bike_crown", (0.205, 0.078, 0.052), "cream", 0.014, 2, 45.0)
    crown.parent = root
    crown.location = (0.0, 0.010, 0.888)
    cv, cf = [], []
    add_cyl(cv, cf, (0, 0.010, 0.905), (0, 0.010, 0.975), 0.019, 0.019, segs=20)
    _obj_mesh("bike_steerer", [(cv, cf, "alloy")], parent=root, smooth_angle=45.0)
    steerer_top = rounded_box_mesh("bike_steerer_cap", (0.050, 0.050, 0.026), "graphite", 0.008, 2, 45.0)
    steerer_top.parent = root
    steerer_top.location = (0.0, 0.010, 0.985)
    _bar("bike_post", (0.0, 0.34, -0.02), (0.0, 0.035, 0.855), 0.075, 0.075, "teal", 0.016, 2, parent=root)

    # ---- V-brake caliper (arms static, pads move) ----------------------------
    for sx, tag in ((1, "R"), (-1, "L")):
        bv, bf = [], []
        add_cyl(bv, bf, (sx * 0.060, 0.010, 0.852), (sx * 0.112, 0.010, 0.852), 0.014, 0.014, segs=16)
        _obj_mesh("bike_boss_%s" % tag, [(bv, bf, "alloy")], parent=root, smooth_angle=45.0)
        _bar("bike_arm_%s" % tag, (sx * 0.096, 0.010, 0.852), (sx * 0.054, 0.0, 0.690),
             0.017, 0.028, "alloy", 0.007, 2, parent=root, extra=0.02)
    spv, spf = _torus_vf(0.024, 0.0038, 28, 8, "y")
    _obj_mesh("bike_return_spring", [(spv, spf, "alloy")], parent=root, loc=(0.0, 0.043, 0.838), smooth_angle=45.0)
    # cable stub from the caliper pinch bolt up to the steerer
    _bar("bike_cable", (0.0, 0.010, 0.978), (0.0, -0.035, 1.085), 0.0055, 0.0055, "graphite", 0.002, 1, parent=root)

    # ---- moving pads ----------------------------------------------------------
    pads = {}
    for sx, tag in ((1, "R"), (-1, "L")):
        e = _empty("bike_pad_%s" % tag)
        e.location = O
        px = sx * PAD_X_OPEN
        pp = []
        pp.append((*_box_vf_local((0.020, 0.052, 0.032), (px + sx * 0.010, 0.0, 0.662)), "pad_rubber"))
        pp.append((*_box_vf_local((0.009, 0.064, 0.046), (px + sx * 0.0245, 0.0, 0.662)), "alloy"))
        v, f = [], []
        add_cyl(v, f, (px + sx * 0.028, 0.0, 0.662), (px + sx * 0.046, 0.0, 0.662), 0.009, 0.008, segs=14)
        pp.append((v, f, "alloy"))
        _obj_mesh("bike_pad_%s_mesh" % tag, pp, parent=e, smooth_angle=45.0)
        pads[tag] = e
    S.setdefault("vig", {})["bike"] = {"origin": O, "root": root, "wheel": wheel,
                                       "pad_R": pads["R"], "pad_L": pads["L"]}
    return S["vig"]["bike"]


def _box_vf_local(size, center):
    v, f = [], []
    add_box(v, f, Matrix.Identity(4), size, center=center)
    return v, f


# ---------------------------------------------------------------------------
# V2 - copper pipe + magnet demo
# ---------------------------------------------------------------------------
PIPE_WIN_Z0, PIPE_WIN_Z1 = 0.47, 1.03
PIPE_Z0, PIPE_Z1 = 0.15, 1.36
PIPE_RO, PIPE_RI = 0.094, 0.080
PIPE_CUT_HALF = math.radians(46.0)
PIPE_CAM_DIR = math.atan2(0.52, -0.85)       # cutaway faces the camera (NW side)


def build_copper_pipe():
    br = C.get_brake_run()
    O = br.frame(C.VIG_PIPE_S) @ Vector((C.VIG_PIPE_X, 0.0, -0.62))
    root = _empty("pipe_root")
    root.location = O
    parts = []
    # pedestal column out of the lagoon + graphite cap
    _cyl_part(parts, (0, 0, -9.0), (0, 0, -0.02), 0.10, 0.13, "basin_stone", 36)
    _cyl_part(parts, (0, 0, -0.02), (0, 0, 0.03), 0.20, 0.20, "basin_stone", 48)
    _cyl_part(parts, (0, 0, 0.03), (0, 0, 0.11), 0.155, 0.140, "graphite", 40)
    _cyl_part(parts, (0, 0, 0.11), (0, 0, 0.14), 0.118, 0.118, "brass", 40)
    _obj_mesh("pipe_pedestal", parts, parent=root, smooth_angle=48.0)
    # brass clamp collar on the tube above the pedestal
    cv, cf = _torus_vf(0.097, 0.011, 48, 10, "z")
    _obj_mesh("pipe_collar", [(cv, cf, "brass")], parent=root, loc=(0, 0, PIPE_Z0 + 0.05), smooth_angle=45.0)

    # copper tube: full rings below/above the window + cut-away sector in the window
    tp = []
    a_c = PIPE_CAM_DIR
    aw0 = a_c + PIPE_CUT_HALF
    aw1 = a_c + 2.0 * PI - PIPE_CUT_HALF
    _arc_shell(tp, PIPE_Z0, PIPE_WIN_Z0, PIPE_RI, PIPE_RO, 0.0, 2.0 * PI, 56, "copper_fin", "pipe_inner", "copper_fin")
    _arc_shell(tp, PIPE_WIN_Z1, PIPE_Z1, PIPE_RI, PIPE_RO, 0.0, 2.0 * PI, 56, "copper_fin", "pipe_inner", "copper_fin")
    _arc_shell(tp, PIPE_WIN_Z0, PIPE_WIN_Z1, PIPE_RI, PIPE_RO, aw0, aw1, 36, "copper_fin", "pipe_inner", "copper_fin")
    # thin brass end lips
    for zz in (PIPE_Z0, PIPE_Z1, PIPE_WIN_Z0, PIPE_WIN_Z1):
        lv, lf = _torus_vf(PIPE_RO + 0.002, 0.006, 56, 8, "z")
        tp.append(([(x, y, z + zz) for x, y, z in lv], lf, "brass"))
    _obj_mesh("pipe_tube", tp, parent=root, smooth_angle=40.0)

    # magnet stack (animatable empty at origin, mesh in local coords)
    mag = _empty("pipe_magnet")
    mag.location = O
    mp = []
    L = 0.175
    add_cyl_res = []
    mv, mf = [], []
    add_cyl(mv, mf, (0, 0, -L * 0.5), (0, 0, L * 0.5), 0.036, 0.036, segs=40)
    mp.append((mv, mf, "mag_nickel"))
    for zc, mkey in ((-L * 0.5 + 0.006, "mag_S"), (L * 0.5 - 0.006, "mag_N")):
        bv, bf = [], []
        add_cyl(bv, bf, (0, 0, zc - 0.011), (0, 0, zc + 0.011), 0.0372, 0.0372, segs=40)
        mp.append((bv, bf, mkey))
    # chamfer caps
    for zs in (-1.0, 1.0):
        cv2, cf2 = [], []
        add_cyl(cv2, cf2, (0, 0, zs * (L * 0.5 - 0.004)), (0, 0, zs * (L * 0.5 + 0.008)), 0.034, 0.026, segs=40)
        mp.append((cv2, cf2, "mag_nickel"))
    _obj_mesh("pipe_magnet_mesh", mp, parent=mag, smooth_angle=50.0)

    # faint cyan eddy halo rings around the magnet (move + pulse with it)
    halo = _empty("pipe_halo")
    halo.location = O
    hp = []
    for zz, rr in ((-0.060, 0.068), (0.0, 0.071), (0.060, 0.068)):
        v, f = _torus_vf(rr, 0.0038, 40, 7, "z")
        hp.append(([(x, y, z + zz) for x, y, z in v], f, "fx_halo"))
    _obj_mesh("pipe_halo_mesh", hp, parent=halo, smooth_angle=50.0)

    S.setdefault("vig", {})["pipe"] = {"origin": O, "root": root, "magnet": mag, "halo": halo,
                                       "z_top": PIPE_WIN_Z1 - 0.12, "z_bot": PIPE_WIN_Z0 + 0.12}
    return S["vig"]["pipe"]


# ---------------------------------------------------------------------------
# V3 - whirlpool basin on a sandbar
# ---------------------------------------------------------------------------
BASIN_R_OUT, BASIN_R_IN, BASIN_H = 0.66, 0.50, 0.185
BASIN_WATER_Z = 0.140


def _sandbar(name, centre, r_top, r_base, top_h, seed=0):
    """Low sandbar mound rising out of the lagoon (displaced lathe with flat-ish top)."""
    cx, cy, _ = centre
    rings, segs = 22, 64
    rings_z = []
    for i in range(rings + 1):
        t = i / float(rings)
        r = r_base * (1.0 - t) ** 1.25 + r_top * (1.0 - (1.0 - t) ** 1.25) if False else None
    # radius profile: r_base at water -> r_top at top, smooth dome
    pts = []
    for i in range(rings + 1):
        t = i / float(rings)
        r = r_base + (r_top - r_base) * (t ** 0.55)
        z = top_h * math.sin(min(1.0, t * 1.12) * PI * 0.5) ** 1.15
        pts.append((r, z))
    verts, faces = [], []
    for (r, z) in pts:
        for a in range(segs):
            ang = 2.0 * PI * a / segs
            rr = r * (1.0 + 0.035 * math.sin(3.0 * ang + seed) + 0.02 * math.sin(5.0 * ang + 2 * seed))
            verts.append((rr * math.cos(ang), rr * math.sin(ang), z - 0.02))
    for i in range(rings):
        for a in range(segs):
            b = (a + 1) % segs
            faces.append((i * segs + a, i * segs + b, (i + 1) * segs + b, (i + 1) * segs + a))
    # centre cap
    cidx = len(verts)
    verts.append((0.0, 0.0, top_h - 0.02 + 0.004))
    for a in range(segs):
        b = (a + 1) % segs
        faces.append((rings * segs + a, rings * segs + b, cidx))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    recalc(me)
    me.shade_smooth()
    me.materials.append(S["mats"]["sand"])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = (cx, cy, 0.0)
    return ob


def build_whirlpool():
    M = S["mats"]
    cx, cy, _ = C.VIG_WHIRL
    root = _empty("whirl_root")
    root.location = (cx, cy, 0.0)
    top_h = 0.36
    _sandbar("whirl_sandbar", C.VIG_WHIRL, 5.6, 9.5, top_h, seed=1.3)
    # wet darker band just above the waterline
    wv, wf = [], []
    rings, segs = 4, 64
    for i in range(rings + 1):
        t = i / float(rings)
        r = 9.5 + (5.6 - 9.5) * (t ** 0.55) * 0.36
        z = top_h * math.sin(min(1.0, (t * 0.36) * 1.12) * PI * 0.5) ** 1.15 * 0.52 + 0.03
        for a in range(segs):
            ang = 2.0 * PI * a / segs
            rr = r * (1.0 + 0.035 * math.sin(3.0 * ang + 1.3) + 0.02 * math.sin(5.0 * ang + 2.6)) + 0.012
            wv.append((rr * math.cos(ang), rr * math.sin(ang), z))
    for i in range(rings):
        for a in range(segs):
            b = (a + 1) % segs
            wf.append((i * segs + a, i * segs + b, (i + 1) * segs + b, (i + 1) * segs + a))
    _obj_mesh("whirl_wet_band", [(wv, wf, "sand_wet")], parent=root, loc=(0, 0, 0), smooth_angle=60.0)

    zb = top_h - 0.03
    # stone basin ring (outer wall, rim, inner wall)
    bp = []
    _arc_shell(bp, zb, zb + BASIN_H, BASIN_R_IN + 0.035, BASIN_R_OUT, 0.0, 2.0 * PI, 72,
               "basin_stone", "basin_stone", "basin_stone")
    # rim lip torus
    rv, rf = _torus_vf(0.5 * (BASIN_R_IN + 0.035 + BASIN_R_OUT), 0.038, 72, 12, "z")
    bp.append(([(x, y, z + zb + BASIN_H - 0.004) for x, y, z in rv], rf, "basin_stone"))
    # floor disc under the water
    fv, ff = [], []
    add_cyl(fv, ff, (0, 0, zb + 0.01), (0, 0, zb + 0.06), BASIN_R_IN + 0.05, BASIN_R_IN + 0.05, segs=72)
    bp.append((fv, ff, "basin_stone"))
    _obj_mesh("whirl_basin", bp, parent=root, smooth_angle=50.0)

    # vortex water surface (lathe with a central dimple), parented to a rotating root
    vw = _empty("whirl_water", parent=root, loc=(0.0, 0.0, 0.0))
    prof = []
    n_r = 26
    r_in = 0.048
    for i in range(n_r + 1):
        t = i / float(n_r)
        r = r_in + (BASIN_R_IN + 0.02 - r_in) * t
        depth = 0.125 * math.exp(-((t) / 0.20) ** 2)
        z = zb + 0.165 - depth - 0.012 * t
        prof.append((r, z))
    segs = 64
    verts, faces = [], []
    for (r, z) in prof:
        for a in range(segs):
            ang = 2.0 * PI * a / segs
            verts.append((r * math.cos(ang), r * math.sin(ang), z))
    for i in range(n_r):
        for a in range(segs):
            b = (a + 1) % segs
            faces.append((i * segs + a, i * segs + b, (i + 1) * segs + b, (i + 1) * segs + a))
    # dimple tip
    tip = len(verts)
    verts.append((0.0, 0.0, zb + 0.165 - 0.150))
    for a in range(segs):
        b = (a + 1) % segs
        faces.append((a, b, tip))
    wm = bpy.data.meshes.new("whirl_water_mesh")
    wm.from_pydata(verts, [], faces)
    wm.update()
    recalc(wm)
    wm.shade_smooth()
    wm.materials.append(M["vortex_water"])
    wob = bpy.data.objects.new("whirl_water_mesh", wm)
    bpy.context.scene.collection.objects.link(wob)
    wob.parent = vw
    S["objs"]["whirl_water_mesh"] = wob

    # foam streaks spiralling into the dimple (rotate faster than the dimple)
    foam = _empty("whirl_foam", parent=root, loc=(0.0, 0.0, 0.0))
    fp = []
    for k in range(7):
        a0 = 2.0 * PI * k / 7.0
        pts, radii = [], []
        n = 26
        for i in range(n):
            t = i / float(n - 1)
            r = lerp(BASIN_R_IN - 0.04, 0.075, t ** 0.85)
            depth = 0.125 * math.exp(-((r / BASIN_R_IN) / 0.20) ** 2)
            z = zb + 0.165 - depth - 0.012 * (r / BASIN_R_IN) * (BASIN_R_IN / (BASIN_R_IN + 0.02)) + 0.010 + 0.004 * (1 - t)
            ang = a0 + 2.6 * t
            pts.append((r * math.cos(ang), r * math.sin(ang), z))
            radii.append(0.0035 + 0.020 * (1.0 - t) ** 1.3 * (0.55 + 0.45 * math.sin(t * 9.0 + k) ** 2))
        # ribbon-ish flat strands: build as small quads facing up
        for i in range(n - 1):
            p = Vector(pts[i])
            q = Vector(pts[i + 1])
            d = (q - p)
            side = Vector((-d.y, d.x, 0.0))
            if side.length > 1e-6:
                side.normalize()
            w0, w1 = radii[i], radii[i + 1]
            base = len(fp)
            v = [tuple(p - side * w0), tuple(p + side * w0), tuple(q + side * w1), tuple(q - side * w1)]
            fp.append((v, [(0, 1, 2, 3)], "foam_cream"))
    # merge foam quads into one mesh
    allv, allf = [], []
    for (v, f, mk) in fp:
        b = len(allv)
        allv.extend(v)
        for q in f:
            allf.append(tuple(b + i for i in q))
    fme = bpy.data.meshes.new("whirl_foam_mesh")
    fme.from_pydata(allv, [], allf)
    fme.update()
    recalc(fme)
    fme.materials.append(M["foam_cream"])
    fob = bpy.data.objects.new("whirl_foam_mesh", fme)
    bpy.context.scene.collection.objects.link(fob)
    fob.parent = foam
    # a few floating foam flecks
    S.setdefault("vig", {})["whirl"] = {"origin": Vector((cx, cy, zb)), "root": root,
                                        "water": wob, "foam": fob}
    return S["vig"]["whirl"]


# ---------------------------------------------------------------------------
# V4 - spent-wave sandbar (glassy wave sheet that runs up the sand and collapses)
# ---------------------------------------------------------------------------
def _wave_mesh(name, n_y=34, n_x=22, width=3.4, length=2.6, crest=0.60):
    """Wave sheet in local coords: x across, y = travel direction (+y up the beach), z up.
    Returns (ob, grid) where grid[i][j] = (x, y, z) base positions are recomputed per frame."""
    verts, faces = [], []
    segs = 56
    for i in range(segs + 1):
        s = i / float(segs)                     # along the wave (across x)
        x = (s - 0.5) * width
        for j in range(5):                      # 5 rows across the sheet thickness (only front surface needed)
            pass
    # single-sided curved sheet with 34 x 22 verts
    for iy in range(n_y):
        for ix in range(n_x):
            verts.append((0.0, 0.0, 0.0))
    def idx(iy, ix):
        return iy * n_x + ix
    for iy in range(n_y - 1):
        for ix in range(n_x - 1):
            faces.append((idx(iy, ix), idx(iy, ix + 1), idx(iy + 1, ix + 1), idx(iy + 1, ix)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob["n_y"], ob["n_x"] = n_y, n_x
    return ob


def build_wave():
    M = S["mats"]
    cx, cy, _ = C.VIG_WAVE
    root = _empty("wave_root")
    root.location = (cx, cy, 0.0)
    top_h = 0.30
    _sandbar("wave_sandbar", C.VIG_WAVE, 3.6, 9.0, top_h, seed=2.4)
    # wet sand tongue where the swash runs (darker glossy band on the beach face)
    wv, wf = [], []
    add_cyl(wv, wf, (0, 0.6, top_h - 0.12), (0, 0.6, top_h - 0.065), 3.5, 3.3, segs=48)
    _obj_mesh("wave_wet_patch", [(wv, wf, "sand_wet")], parent=root, smooth_angle=60.0)

    sea = _wave_mesh("wave_sheet", 40, 26, 3.6, 2.9, 0.62)
    sea.data.materials.append(M["wave_water"])
    sea.parent = root
    # two foam lips: the curling crest lip and the front swash fringe
    lip = _wave_mesh("wave_foam_lip", 18, 5, 3.6, 0.25, 0.05)
    lip.data.materials.append(M["foam_cream"])
    lip.parent = root
    fringe = _wave_mesh("wave_foam_fringe", 16, 5, 3.3, 0.5, 0.05)
    fringe.data.materials.append(M["foam_cream"])
    fringe.parent = root
    S.setdefault("vig", {})["wave"] = {"origin": Vector((cx, cy, 0.0)), "root": root,
                                       "sea": sea, "lip": lip, "fringe": fringe}
    return S["vig"]["wave"]


def build_vignettes():
    build_bike_rig()
    # V2 copper-pipe demo retired: owner dropped the "magnet in a copper pipe" analogy (27 Dec)
    build_whirlpool()
    build_wave()
    return S["vig"]


# ---------------------------------------------------------------------------
# Animation (pure function of frame)
# ---------------------------------------------------------------------------
def _set_grid(ob, coords, n_y, n_x):
    """coords: list of (x,y,z) of length n_y*n_x (row-major iy, ix)."""
    me = ob.data
    flat = []
    for p in coords:
        flat.extend((p[0], p[1], p[2]))
    me.vertices.foreach_set("co", flat)
    me.update()


_BIKE_TAB = None


def bike_angle(frame):
    """Cumulative wheel rotation in degrees (S3 fast spin, idle between, S15 spin-down)."""
    global _BIKE_TAB
    if _BIKE_TAB is None:
        tab = [0.0]
        a = 0.0
        for f in range(0, C.TOTAL_FRAMES + 1):
            if f < 180:
                v = C.BIKE_SPIN_S3 * (1.0 - 0.30 * smoothstep(164, 180, f))
            elif f < 726:
                v = 0.0
            elif f < C.S15_SNAP:
                v = C.BIKE_SPIN_S15
            else:
                v = C.BIKE_SPIN_S15 * (1.0 - smoothstep(0.0, 7.0, f - C.S15_SNAP))
            a += v
            tab.append(a)
        _BIKE_TAB = tab
    return _BIKE_TAB[int(clamp(frame, 0, C.TOTAL_FRAMES))]


def bike_pad_close(frame):
    """0 = pads open, 1 = pads on the rim (S3 gentle kiss, S15 snap + small recoil)."""
    if 126 <= frame < 180:
        return 0.86 * smootherstep(148, 172, frame)
    if 726 <= frame < 772:
        t = clamp((frame - (C.S15_SNAP - 7)) / 7.0)
        c = t * t * (0.35 + 0.65 * t) if t < 1.0 else 1.0
        if frame >= C.S15_SNAP:
            k = frame - C.S15_SNAP
            c = 1.0 + 0.07 * math.exp(-k / 4.0) * math.cos(k * 1.3)
        return c
    return 0.0


def animate(frame, shot, f0, f1):
    V = S.get("vig") or {}
    u = (frame - f0) / float(f1 - f0)
    # ---- V1 bike -------------------------------------------------------------
    bk = V.get("bike")
    if bk is not None:
        ang = bike_angle(frame)
        if shot == "S15" and frame >= C.S15_SNAP + 6:
            k = frame - (C.S15_SNAP + 6)
            ang += -1.8 * math.exp(-k / 5.0) * math.sin(k * 2.0)
        bk["wheel"].rotation_euler = (math.radians(ang), 0.0, 0.0)
        c = clamp(bike_pad_close(frame), 0.0, 1.03)
        d = PAD_TRAVEL * c
        O = bk["origin"]
        for sx, key in ((1, "pad_R"), (-1, "pad_L")):
            bk[key].location = (O.x - sx * d, O.y, O.z)

    # ---- V2 copper pipe --------------------------------------------------------
    pp = V.get("pipe")
    if pp is not None and shot == "S7":
        O = pp["origin"]
        z0, z1 = pp["z_top"], pp["z_bot"]
        t = smootherstep(0.0, 0.92, u)
        z = lerp(z0, z1, t)
        wob = 1.0
        pp["magnet"].location = (O.x + 0.0035 * math.sin(frame * 0.42) * wob,
                                 O.y + 0.0030 * math.cos(frame * 0.33) * wob,
                                 O.z + z)
        pp["magnet"].rotation_euler = (math.radians(2.0 * math.sin(frame * 0.5)),
                                       math.radians(2.2 * math.cos(frame * 0.37)), 0.0)
        pp["halo"].location = (O.x + 0.0035 * math.sin(frame * 0.42),
                               O.y + 0.0030 * math.cos(frame * 0.33),
                               O.z + z)
        pp["halo"].rotation_euler = (0.0, 0.0, frame * 0.16)

    # ---- V3 whirlpool ------------------------------------------------------------
    wh = V.get("whirl")
    if wh is not None:
        wh["water"].rotation_euler = (0.0, 0.0, frame * 0.115)
        wh["foam"].rotation_euler = (0.0, 0.0, frame * 0.235)

    # ---- V4 wave -------------------------------------------------------------------
    wv = V.get("wave")
    if wv is not None:
        # u in 0..1 across S13 (36 frames): rise+curl 0-0.40, crash/thin 0.40-0.66, slide back spent
        top_h = 0.30                                   # matches build_wave() sandbar
        rise = smootherstep(0.0, 0.40, u)
        crash = smootherstep(0.36, 0.68, u)
        back = smootherstep(0.66, 1.0, u)
        base_y = lerp(-2.25, -1.15, rise) - 0.25 * back        # shoreline position of the toe
        crest_h = lerp(0.20, 0.64, smoothstep(0.05, 0.42, u)) * (1.0 - 0.72 * crash)
        curl = smoothstep(0.22, 0.48, u) * (1.0 - 0.85 * crash)
        length = lerp(1.55, 1.05, crash) + 0.25 * back
        n_y, n_x = 40, 26
        coords = []
        for iy in range(n_y):
            v = iy / float(n_y - 1)                         # 0 = front toe (up the beach), 1 = back (seaward)
            # y runs from toe (base_y + 0.5) back toward -y
            yb = base_y + 0.75 - v * length
            for ix in range(n_x):
                s = ix / float(n_x - 1)
                x = (s - 0.5) * 3.6
                edge = math.sin(PI * clamp(s)) ** 0.35          # sides taper into the sea
                # profile across v: toe flat at sand, rising to crest near v ~ 0.30..0.38, then back slope
                vc = 0.36 - 0.10 * curl
                crest_prof = math.exp(-((v - vc) / 0.16) ** 2)
                sea_tail = smoothstep(0.38, 1.0, v) * (0.22 + 0.10 * back)
                h = crest_h * crest_prof * (0.55 + 0.45 * edge)
                h += 0.30 * smoothstep(0.30, 0.86, v) * (1.0 - 0.25 * crash)   # body of the swell behind
                h *= (0.35 + 0.65 * edge)
                # curling lip throws forward (+y) as it breaks
                lurch = 0.34 * curl * crest_prof
                # sand contact: toe sits on the sand surface (approx top_h sine profile)
                rr = math.sqrt(x * x + (0.75 - v * 1.4 + 0.6) ** 2)
                sand = 0.0
                if abs(x) < 3.4 and abs(v * length + yb - base_y) < 2.2:
                    t_r = clamp(1.0 - clamp((abs(x) + (v * length) * 0.55) / 4.2, 0.0, 1.0))
                    sand = 0.30 * math.sin(min(1.0, (1.0 - t_r) * 0.0 + 0.5) * PI * 0.5)
                z = lerp(-0.05, sand + 0.02, smoothstep(0.0, 0.12, v)) + h - 0.02
                yy = yb + lurch
                coords.append((x, yy, z))
        _set_grid(wv["sea"], coords, n_y, n_x)
        # foam lip along the crest
        n_y, n_x = 18, 5
        coords = []
        for iy in range(n_y):
            vc_i = iy / float(n_y - 1)
            # crest arc position (v ~ 0.30..0.38)
            for ix in range(n_x):
                s = (ix / float(n_x - 1) - 0.5)
                x = s * 3.56
                v = (0.36 - 0.10 * curl) - 0.06 + 0.14 * vc_i
                yb = base_y + 0.75 - v * length + 0.34 * curl * 0.92
                edge = math.sin(PI * clamp(ix / float(n_x - 1))) ** 0.35
                h = crest_h * 0.98 * (0.55 + 0.45 * edge) + 0.30 * smoothstep(0.30, 0.86, v)
                z = lerp(-0.05, 0.02, smoothstep(0.0, 0.12, v)) + h * (0.35 + 0.65 * edge) + 0.028 * (0.5 - abs(s) * 0.6)
                # after the crash the lip thins and slumps
                z = lerp(z, 0.03 + 0.02 * edge, crash * 0.85)
                coords.append((x, yb + 0.10 * (vc_i - 0.5) * (1.0 - crash) + 0.30 * crash * 0, z))
        _set_grid(wv["lip"], coords, n_y, n_x)
        # swash fringe: thin foam line sliding up the sand, then sliding back
        n_y, n_x = 16, 5
        coords = []
        toe_y = base_y + 0.80 + 0.30 * rise - 0.42 * back
        for iy in range(n_y):
            v = iy / float(n_y - 1)
            for ix in range(n_x):
                s = ix / float(n_x - 1)
                x = (s - 0.5) * 3.5 * (0.86 + 0.14 * (1.0 - back))
                edge = math.sin(PI * clamp(s)) ** 0.4
                yy = toe_y - 0.10 * v * (1.1 - 0.5 * back)
                # sand surface height approximation along the tongue
                zs = top_h * (0.72 + 0.28 * math.cos(v * 2.2 - 0.6)) * (0.55 + 0.45 * edge)
                zs = lerp(0.0, max(0.0, zs), smoothstep(0.0, 0.25, rise))
                coords.append((x, yy, zs + 0.022 + 0.014 * edge * (0.4 + 0.6 * (1.0 - back))))
        _set_grid(wv["fringe"], coords, n_y, n_x)
