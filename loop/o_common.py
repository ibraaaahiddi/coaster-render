"""Shared constants, teardrop-loop geometry and pure timing curves for film #4
("A Roller Coaster Loop Is Never a Circle" - why-coaster-loops-arent-circles).

No bpy at module import time beyond the brakes kit: imported inside Blender
(o_track / o_scene / build_scene) and by the plain-Python frame driver
(render_frames.py, which duplicates TOTAL_FRAMES / CUTS).  Brakes modules are
reused read-only via their directory on sys.path (c_common as C, S = C.S).

Loop-local coordinates (frame E_L = Translation((LX, LY, LZ))):
    x lateral (+ = right), y = u forward, z = v up from the rail-top plane.
The teardrop is the closed curve
    (u, v)(psi) = scale * integral_0^psi R(t) (cos t, sin t) dt,
    R(t) = 1 + 0.35 cos 2t + 0.55 cos 3t,
scaled so the top is at v = LOOP_H = 26 m.  It leaves (0, 0) heading +u, climbs the
+u side, crosses the top inverted at (0.09, 26), comes down the -u side and returns
to (0, 0) heading +u (so the entry and exit straights are collinear along y at v = 0).
Car frame on the loop at angle psi:  Translation((0, u, v)) @ Rotation(psi, X)
    (local y = tangent T = (0, cos psi, sin psi), local z = inward normal U = (0, -sin psi, cos psi)).
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BRAKES = os.path.join(ROOT, "brakes")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if BRAKES not in sys.path:
    sys.path.append(BRAKES)

import c_common as C  # noqa: E402
from c_common import clamp, lerp, smoothstep, smootherstep, ease_in, ease_out, ease_in_out  # noqa: E402,F401

S = C.S

# ---------------------------------------------------------------------------
# Film clock (script v1, 30.8 s, 30 fps, 924 frames)
# ---------------------------------------------------------------------------
FPS = 30
DURATION = 30.8
TOTAL_FRAMES = 924
END_CARD_T = 29.31

CUTS = [
    (0, 101, "S1"),      # hook      POV approach along the straight, the teardrop ahead
    (101, 223, "S2"),    # shape     2D blueprint board (composer) - raw is a placeholder sky
    (223, 334, "S3"),    # speed     POV: straight -> bottom -> climb, slowing
    (334, 476, "S4"),    # circle    side view from the park, ghost circle + red bottom glow
    (476, 608, "S5"),    # fix       POV: wide bottom (blue glow) up to the widest point
    (608, 760, "S6"),    # top       POV: tight top, inverted, slow
    (760, 879, "S7"),    # reframe   crane pull-back, dashed circle + gold teardrop trace
    (879, 924, "S8"),    # end card  composer dims the S7 crane shot
]


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


# ---------------------------------------------------------------------------
# World placement
# ---------------------------------------------------------------------------
LX, LY, LZ = 60.0, 0.0, 3.0          # loop set origin (bottom of the loop, rail-top plane)
GROUND_Z = -1.75                      # column feet (hidden inside the lawn islet / lagoon)
ISLET_Z0, ISLET_H = -2.2, 3.3         # lawn islet under the loop: centre z, half-height (crown z=1.1)
APPROACH_LEN = 48.0                   # straight approach: y from -APPROACH_LEN to 0
EXIT_LEN = 34.0                       # straight exit: y from 0 to +EXIT_LEN

# ---------------------------------------------------------------------------
# Teardrop curve (closed; psi 0..2*pi)
# ---------------------------------------------------------------------------
LOOP_N = 1440
_DPSI = 2.0 * math.pi / LOOP_N
_RAW_U = [0.0] * (LOOP_N + 1)
_RAW_V = [0.0] * (LOOP_N + 1)
_RAW_S = [0.0] * (LOOP_N + 1)
_x = _y = 0.0
for _i in range(1, LOOP_N + 1):
    _ps = (_i - 1) * _DPSI
    _r = 1.0 + 0.35 * math.cos(2.0 * _ps) + 0.55 * math.cos(3.0 * _ps)
    _x += _r * math.cos(_ps) * _DPSI
    _y += _r * math.sin(_ps) * _DPSI
    _RAW_U[_i] = _x
    _RAW_V[_i] = _y
    _RAW_S[_i] = _RAW_S[_i - 1] + _r * _DPSI

LOOP_SCALE = 26.0 / max(_RAW_V)   # the curve closes at v = 0; its top is at psi = pi (max(_RAW_V))
LOOP_H = 26.0
LOOP_U = [u * LOOP_SCALE for u in _RAW_U]
LOOP_V = [v * LOOP_SCALE for v in _RAW_V]
LOOP_S = [s * LOOP_SCALE for s in _RAW_S]
LOOP_LEN = LOOP_S[LOOP_N]
LOOP_W = max(LOOP_U) - min(LOOP_U)
R_BOTTOM = 27.96                     # radius of curvature at psi = 0 (R(0) * scale)
R_TOP = 11.77                        # radius of curvature at psi = pi
R_ENTRY = R_BOTTOM


def loop_uv(psi):
    """(u, v) on the teardrop for psi in [0, 2*pi] (linear interpolation of the table)."""
    f = clamp(psi / (2.0 * math.pi), 0.0, 1.0) * LOOP_N
    i = min(LOOP_N - 1, int(f))
    t = f - i
    return (LOOP_U[i] + (LOOP_U[i + 1] - LOOP_U[i]) * t,
            LOOP_V[i] + (LOOP_V[i + 1] - LOOP_V[i]) * t)


def loop_s(psi):
    """Arc length from the loop entry to angle psi."""
    f = clamp(psi / (2.0 * math.pi), 0.0, 1.0) * LOOP_N
    i = min(LOOP_N - 1, int(f))
    t = f - i
    return LOOP_S[i] + (LOOP_S[i + 1] - LOOP_S[i]) * t


def psi_of_s(s):
    """Inverse of loop_s: angle psi at arc length s in [0, LOOP_LEN]."""
    if s <= 0.0:
        return 0.0
    if s >= LOOP_LEN:
        return 2.0 * math.pi
    lo, hi = 0, LOOP_N
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if LOOP_S[mid] <= s:
            lo = mid
        else:
            hi = mid
    t = (s - LOOP_S[lo]) / max(1e-9, LOOP_S[lo + 1] - LOOP_S[lo])
    return (lo + t) * _DPSI


def ride_at(s):
    """(u, v, psi) for arc length s along the full ride path: approach (s<0), loop, exit."""
    if s < 0.0:
        return s, 0.0, 0.0
    if s <= LOOP_LEN:
        psi = psi_of_s(s)
        u, v = loop_uv(psi)
        return u, v, psi
    return s - LOOP_LEN, 0.0, 0.0


def loop_frame_pts(side=0.0, lift=0.0):
    """List of (x, y, z) along the full loop rail at lateral offset side / vertical lift."""
    pts = []
    for i in range(0, LOOP_N + 1, 4):
        pts.append((side, LOOP_U[i], LOOP_V[i] + lift))
    return pts


# ---------------------------------------------------------------------------
# Train choreography (hero car centre s along the ride path; pure function of frame)
# ---------------------------------------------------------------------------
S1_S0, S1_S1 = -30.6, -10.5              # S1: establishing shot, train on the approach
S3_F_BOT = 246                        # S3: reaches the loop entry (s = 0) on this frame
S3_S0 = -15.0
S3_PSI1 = 2.72                        # S3 ends at 156 deg (climbing the far shoulder)
S5_PSI0, S5_PSI1 = 0.28, 1.32
S6_PSI0, S6_PSI1 = 2.72, 3.22
S7_PSI0, S7_PSI1 = 3.22, 4.37


def train_s(frame):
    shot, f0, f1 = shot_at(frame)
    u = (frame - f0) / float(f1 - f0)
    if shot == "S1":
        k = 0.35 * u + 0.65 * u * u
        return lerp(S1_S0, S1_S1, k)
    if shot == "S2":
        return -30.0
    if shot == "S3":
        if frame < S3_F_BOT:
            k = (frame - 223) / float(S3_F_BOT - 223)
            return lerp(S3_S0, 0.0, k)
        k = (frame - S3_F_BOT) / float(334 - S3_F_BOT)
        psi = S3_PSI1 * (1.0 - (1.0 - k) ** 2.3)
        return loop_s(psi)
    if shot == "S4":
        t = frame / float(FPS)
        psi = -0.30 + 1.05 * ease_out(clamp((t - 11.2) / 1.25))
        if psi < 0.0:
            return psi * R_ENTRY
        return loop_s(psi)
    if shot == "S5":
        return loop_s(lerp(S5_PSI0, S5_PSI1, ease_in_out(u)))
    if shot == "S6":
        return loop_s(lerp(S6_PSI0, S6_PSI1, ease_in_out(u)))
    # S7 / S8: continues over the top and down the far side (slow crane shot)
    k = clamp((frame - 760) / float(924 - 760))
    psi = S7_PSI0 + (S7_PSI1 - S7_PSI0) * (1.0 - (1.0 - k) ** 1.5)
    return loop_s(psi)


def train_speed(frame, h=0.5):
    return (train_s(frame + h) - train_s(frame - h)) / (2.0 * h) * FPS


# ---------------------------------------------------------------------------
# Riders: (lean, arm_raise, head_nod) - POV shots force a fixed pose in o_scene
# ---------------------------------------------------------------------------
def rider_pose(frame):
    shot = shot_at(frame)[0]
    if shot == "S4":
        return 0.10, 0.92, 0.06
    if shot in ("S7", "S8"):
        return 0.08, 0.95, 0.04
    return 0.04, 0.20, 0.02


# ---------------------------------------------------------------------------
# Overlay effect levels (the emissive tubes in o_scene; gauges live in the composer)
# ---------------------------------------------------------------------------
HIT_T = 11.62                         # S4: the red "hit" when the gauge slams to 6 G
SNAP_A, SNAP_B = 11.26, 11.36         # S4: ghost circle snaps on


def seg(t, a, b):
    if b == a:
        return 1.0 if t >= b else 0.0
    return clamp((t - a) / float(b - a))


def ghost_state(frame):
    """Dashed perfect-circle ghost: (visible_frac, emission, red 0..1, scale)."""
    shot = shot_at(frame)[0]
    t = frame / float(FPS)
    if shot == "S4":
        a = seg(t, 11.24, 11.30) * (1.0 - seg(t, 15.62, 15.88))
        if a <= 0.002:
            return 0.0, 0.0, 0.0, 1.0
        snap = ease_out_back(clamp((t - SNAP_A) / (SNAP_B - SNAP_A)), 1.6) if t >= SNAP_A else 0.0
        scale = lerp(1.22, 1.0, snap) if t >= SNAP_A else 1.22
        pre = seg(t, 11.24, 11.36)
        hit = seg(t, HIT_T, HIT_T + 0.10)
        red = max(hit, 0.0)
        em = lerp(3.0, 9.0, pre) * a
        if t >= HIT_T:
            em = (9.0 + 12.0 * math.exp(-(t - HIT_T) / 0.45)) * a
        return 1.0, em, red, scale
    if shot in ("S7", "S8"):
        a = seg(t, 25.5, 26.05) * (1.0 - seg(t, 26.95, 27.65))
        if a <= 0.002:
            return 0.0, 0.0, 0.0, 1.0
        return 1.0, 7.5 * a, 0.0, 0.96
    return 0.0, 0.0, 0.0, 1.0


def ease_out_back(x, k=1.70158):
    x = clamp(x)
    return 1.0 + (k + 1.0) * (x - 1.0) ** 3 + k * (x - 1.0) ** 2


def trace_progress(frame):
    """Gold teardrop trace (S7/S8): number of segments drawn out of TRACE_SEG, and fade."""
    t = frame / float(FPS)
    p = ease_in_out(seg(t, 25.6, 27.15))
    fade = 1.0 - smootherstep(END_CARD_T - 0.05, END_CARD_T + 0.25, t)
    return p, fade


TRACE_SEG = 110


def glow_state(frame):
    """Bottom / top loop glow tubes: (red, blue, gold) emission 0..1 levels."""
    shot = shot_at(frame)[0]
    t = frame / float(FPS)
    red = blue = gold = 0.0
    if shot == "S4":
        amt = seg(t, 11.24, 11.50) * (1.0 - seg(t, 15.55, 15.86))
        hit = math.exp(-(t - HIT_T) / 0.32) if t >= HIT_T else 0.0
        sal = 0.55 * seg(t, 11.3, 11.6) if t < HIT_T else clamp(0.5 + 0.5 * hit + 0.12 * math.sin((t - 12.1) * 5.4))
        red = amt * sal
    elif shot == "S5":
        blue = seg(t, 15.9, 16.35) * (1.0 - seg(t, 19.85, 20.25))
    elif shot == "S6":
        gold = seg(t, 20.3, 20.75) * (1.0 - seg(t, 24.95, 25.3))
    return red, blue, gold
