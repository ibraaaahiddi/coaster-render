"""Set builders part 2: planet limb (S3/S4), orbit (S5/S6) and Moon distance (S7/S8)."""
import math

import bpy
import bmesh
from mathutils import Vector, Matrix

import p_common as C
import p_core as K
from p_core import S
from p_worlds import new_coll

R = C.PLANET_R

# orbit plane: basis e1 (right) and e2 (up-and-back), normal n
ORB_E1 = Vector((1.0, 0.0, 0.0))
ORB_N = Vector((0.0, 0.30, 0.954)).normalized()          # plane normal
ORB_E2 = ORB_E1.cross(ORB_N).normalized() * -1.0          # up-ish, tilted toward the camera (-Y? no: mostly -Z)
# recompute e2 so that P(a)=C+R(cos a e1 + sin a e2) is high at a=+pi/2
ORB_E2 = ORB_N.cross(ORB_E1).normalized()
# n x e1 = (0,0.3,0.954)x(1,0,0) = (0.3*0-0.954*0, 0.954*1-0*0, 0*0-0.3*1) = (0, 0.954, -0.3)
if ORB_E2.z > 0:
    ORB_E2 = -ORB_E2
# we want +Z up: flip so e2 = (0, -0.954, 0.3) -> mostly +Z, tilted toward the camera side (-Y)
ORB_E2 = Vector((0.0, -0.954, 0.30)).normalized()


def orbit_point(center, radius, a):
    c = Vector(center)
    return c + (ORB_E1 * math.cos(a) + ORB_E2 * math.sin(a)) * radius


def orbit_tangent(a):
    """Unit tangent in the direction of decreasing a (the direction of travel)."""
    return (ORB_E1 * math.sin(a) - ORB_E2 * math.cos(a)).normalized()


def orbit_out(a):
    return (ORB_E1 * math.cos(a) + ORB_E2 * math.sin(a)).normalized()


# =========================================================================== S3/S4 planet limb
def build_planet():
    X = C.SET_X["planet"]
    coll = new_coll("set_planet")
    I = S["imgs"]

    m_earth = K.mat_image("p_earth", I["earth"], rough=0.62, spec=0.18, emit_strength=0.05)
    m_cloud = K.mat_image("p_cloud", I["clouds"], rough=0.9, alpha=True, blend=True, spec=0.02,
                          emit_strength=0.03, tint=(0.90, 0.92, 0.96))
    m_atmo = K.mat_sky_shell("p_atmo", (0.08, 0.36, 1.0), power=3.2, strength=3.0, sun_dir=(0.58, -0.20, 0.79))
    m_atmo2 = K.mat_sky_shell("p_atmo2", (0.42, 0.70, 1.0), power=5.0, strength=1.5, sun_dir=(0.58, -0.20, 0.79))
    m_sun = K.mat_emit("p_sun", (1.0, 0.86, 0.62), 60.0)
    m_halo = K.mat_emit("p_halo", (1.0, 0.72, 0.38), 2.2)

    Cc = (X, 0.0, 0.0)
    earth = K.add_sphere("p_earth", Cc, R, m_earth, coll, seg=128, rings=64)
    earth.rotation_euler = (math.radians(18.0), math.radians(-8.0), 0.0)
    clouds = K.add_sphere("p_clouds", Cc, R * 1.006, m_cloud, coll, seg=128, rings=64)
    clouds.rotation_euler = (math.radians(18.0), math.radians(-8.0), 0.0)
    atmo = K.add_sphere("p_atmo", Cc, R * 1.040, m_atmo, coll, seg=96, rings=48)
    atmo2 = K.add_sphere("p_atmo2", Cc, R * 1.014, m_atmo2, coll, seg=96, rings=48)

    sun = K.add_sphere("p_sun", (X, 0, 5000), 70.0, m_sun, coll, seg=24, rings=12)
    halo = K.add_sphere("p_halo", (X, 0, 5000), 200.0, m_halo, coll, seg=24, rings=12)
    halo.parent = None

    S["planet"] = {"coll": coll, "earth": earth, "clouds": clouds, "atmo": atmo, "atmo2": atmo2,
                   "sun": sun, "halo": halo, "C": Vector(Cc)}
    return coll


# =========================================================================== S5/S6 orbit
ORBIT_ALT = 54.0
ORBIT_R = R + ORBIT_ALT


def build_orbit():
    X = C.SET_X["orbit"]
    coll = new_coll("set_orbit")
    I = S["imgs"]

    m_earth = K.mat_image("o_earth", I["earth"], rough=0.62, spec=0.18, emit_strength=0.05)
    m_cloud = K.mat_image("o_cloud", I["clouds"], rough=0.9, alpha=True, blend=True, spec=0.02,
                          emit_strength=0.03, tint=(0.90, 0.92, 0.96))
    m_atmo = K.mat_sky_shell("o_atmo", (0.06, 0.30, 1.0), power=3.2, strength=3.0, sun_dir=(0.48, -0.52, 0.71))
    m_atmo2 = K.mat_sky_shell("o_atmo2", (0.30, 0.58, 1.0), power=5.0, strength=1.2, sun_dir=(0.48, -0.52, 0.71))
    m_gold = K.mat_emit("o_gold", (1.0, 0.50, 0.05), 2.6)
    m_trail = K.mat_emit("o_trail", (1.0, 0.56, 0.08), 2.0)
    m_dim = K.mat_emit("o_dim", (0.40, 0.48, 0.70), 0.35)
    m_marker = K.mat_emit("o_marker", (0.85, 0.98, 1.0), 5.5)
    m_mark_halo = K.mat_sky_shell("o_markhalo", (0.30, 0.80, 1.0), power=2.6, strength=3.0, sun_dir=(0.48, -0.52, 0.71), sun_mix=0.0)
    m_green = K.mat_emit("o_green", (0.04, 0.88, 0.24), 1.30)
    m_orange = K.mat_emit("o_orange", (1.0, 0.24, 0.03), 1.35)

    Cc = Vector((X, 0.0, 0.0))
    earth = K.add_sphere("o_earth", Cc, R, m_earth, coll, seg=128, rings=64)
    earth.rotation_euler = (math.radians(14.0), math.radians(-10.0), 0.0)
    clouds = K.add_sphere("o_clouds", Cc, R * 1.006, m_cloud, coll, seg=128, rings=64)
    clouds.rotation_euler = (math.radians(14.0), math.radians(-10.0), 0.0)
    atmo = K.add_sphere("o_atmo", Cc, R * 1.040, m_atmo, coll, seg=96, rings=48)
    atmo2 = K.add_sphere("o_atmo2", Cc, R * 1.014, m_atmo2, coll, seg=96, rings=48)

    # orbit ring: dim full ring + bright trail revealed up to the marker
    A0, A1 = 1.05, -2.75
    m_ringb = K.mat_emit("o_ringb", (0.36, 0.56, 1.0), 1.5)
    ring, _, _ = K.add_arc_tube("o_ring", Cc, ORBIT_R, -math.pi, math.pi, ORB_N, m_dim, coll, tube_r=0.50, n=240)
    ring.data.bevel_depth = 0.50
    trail, _, _ = K.add_arc_tube("o_trail", Cc, ORBIT_R, A0, A1, ORB_N, m_trail, coll, tube_r=0.55, n=200)
    glow, _, _ = K.add_arc_tube("o_glow", Cc, ORBIT_R, A0, A1, ORB_N, m_gold, coll, tube_r=0.90, n=200)

    # marker ("you")
    marker = K.add_sphere("o_marker", (0, 0, 0), 6.0, m_marker, coll, seg=24, rings=12)
    halo = K.add_sphere("o_markhalo", (0, 0, 0), 11.0, m_mark_halo, coll, seg=24, rings=12)

    # arrows: green forward (tangent) + orange gravity (toward the planet centre)
    fwd = K.add_arrow("o_fwd", (0, 0, 0), (0, 0, 100.0), 2.0, m_green, coll, head_len=24.0, head_scale=2.6, seg=16)
    grav = K.add_arrow("o_grav", (0, 0, 0), (0, 0, 46.0), 2.0, m_orange, coll, head_len=17.0, head_scale=2.6, seg=16)
    for root, _, _ in (fwd, grav):
        root.hide_render = True

    S["orbit"] = {"coll": coll, "earth": earth, "clouds": clouds, "atmo": atmo, "atmo2": atmo2,
                  "ring": ring, "ring_hi": m_ringb, "ring_lo": m_dim, "trail": trail, "glow": glow, "marker": marker, "halo": halo,
                  "fwd": fwd, "grav": grav, "C": Cc, "A0": A0, "A1": A1}
    return coll


# =========================================================================== S7/S8 Moon distance
def build_moon():
    """S7/S8 orbital diagram: Earth, the Moon on a dashed orbit ring, three launch paths.
    Layout lives in the XZ plane (y = 0) and is framed by a static camera at y = -120.
    Screen span at the plane (fov 40): 49 wide x 87 tall, centred on the Earth."""
    X = C.SET_X["moon"]
    coll = new_coll("set_moon")
    I = S["imgs"]

    m_earth = K.mat_image("m_earth", I["earth"], rough=0.60, spec=0.18, emit_strength=0.06)
    m_atmo = K.mat_sky_shell("m_atmo", (0.18, 0.50, 1.0), power=2.6, strength=4.0, sun_dir=(-0.62, -0.42, 0.66))
    m_moon = K.mat_image("m_moon", I["moon"], rough=0.95, spec=0.06, emit_strength=0.13)
    m_dash = K.mat_emit("m_dash", (0.60, 0.80, 1.0), 1.15)
    m_red = K.mat_emit("m_red", (1.0, 0.14, 0.06), 1.9)
    m_green = K.mat_emit("m_green", (0.12, 0.88, 0.34), 1.7)
    m_cyan = K.mat_emit("m_cyan", (0.10, 0.66, 1.0), 1.9)

    E = Vector((X, 0.0, 0.0))
    ER, MR = 5.6, 1.7
    RING = 20.0
    u_dir = Vector((0.60, 0.0, 0.80)).normalized()
    v_dir = Vector((-u_dir.z, 0.0, u_dir.x)).normalized()
    M = E + u_dir * RING

    earth = K.add_sphere("m_earth", E, ER, m_earth, coll, seg=96, rings=48)
    atmo = K.add_sphere("m_atmo", E, ER * 1.09, m_atmo, coll, seg=72, rings=36)
    moon = K.add_sphere("m_moon", M, MR, m_moon, coll, seg=64, rings=32)

    # dashed orbit ring around the Earth, passing through the Moon
    dash_objs = []
    DASH_N = 48
    for i in range(DASH_N):
        ang = 2.0 * math.pi * (i + 0.5) / DASH_N
        pos = E + (u_dir * math.cos(ang) + v_dir * math.sin(ang)) * RING
        tan = (-u_dir * math.sin(ang) + v_dir * math.cos(ang)).normalized()
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector((1.30, 0.20, 0.20)), verts=bm.verts)
        ob = K.mesh_from_bm("m_dash_%02d" % i, bm, m_dash, coll)
        ob.location = pos
        ob.rotation_euler = tan.to_track_quat("X", "Z").to_euler()
        ob.hide_render = True
        dash_objs.append(ob)

    # three paths from one common launch point P0 (lower right of the Earth), moving counter-
    # clockwise: "too slow" spirals into the Earth, "just right" closes a circle, "too fast"
    # opens out and escapes to the right.
    e1 = Vector((0.80, 0.0, -0.60)).normalized()          # radial from Earth to P0 (lower right)
    n_pl = Vector((0.0, -1.0, 0.0))
    launch = n_pl.cross(e1).normalized()                  # up-right tangent at P0
    RR = ER * 2.3
    P0 = E + e1 * RR
    paths = {}

    def path_pt(theta, r):
        return E + (e1 * math.cos(theta) + launch * math.sin(theta)) * r

    slow_pts = [P0]
    for k in range(1, 17):
        t = k / 16.0
        slow_pts.append(path_pt(t * 1.75, C.lerp(RR, ER * 1.02, t ** 1.35)))
    orb_pts = [path_pt(2.0 * math.pi * k / 60.0, RR) for k in range(61)]
    fast_pts = [P0]
    for k in range(1, 17):
        t = k / 16.0
        fast_pts.append(path_pt(t * 0.95, RR * (1.0 + 0.75 * t ** 1.5)))

    for key, pts, mat, tr in (("slow", slow_pts, m_red, 0.36), ("orb", orb_pts, m_green, 0.36),
                              ("fast", fast_pts, m_cyan, 0.36)):
        ob = K.add_tube("m_path_" + key, [tuple(p) for p in pts], tr, mat, coll, seg=10)
        ob.data.use_fill_caps = True
        ob.data.bevel_factor_start = 0.0
        ob.data.bevel_factor_end = 0.0
        ob.data.bevel_factor_mapping_start = "SPLINE"
        ob.data.bevel_factor_mapping_end = "SPLINE"
        ob.hide_render = True
        paths[key] = {"ob": ob, "pts": pts}

    S["moon"] = {"coll": coll, "earth": earth, "atmo": atmo, "moon": moon, "E": E, "M": M,
                 "ER": ER, "MR": MR, "RING": RING, "dashes": dash_objs, "paths": paths,
                 "dash_u": u_dir, "dash_v": v_dir, "P0": P0}
    return coll
