"""Shared constants, hill profile geometry and pure timing curves for film #5
("Why a Coaster's First Hill Is Always the Tallest" - why-coasters-first-hill-is-tallest).

Pure Python (no bpy), so it is imported by the Blender modules (h_track / h_scene /
build_scene) and by plain-Python sanity scripts alike.

Hill-local coordinates (frame E = Translation((LX, LY, LZ))):
    x lateral (+ = right; the S4-S7 cameras sit on the +x side), y = forward along the
    layout, z = height of the rail-top plane (strip footing at z = 0).
Car frame at profile arc length s:  Translation((0, y, h)) @ Rotation(theta, X)
    (local y = tangent (0, cos th, sin th), local z = up-inward normal (0, -sin th, cos th)).

The layout is a classic chain-lift out-and-back over three hills (profile built from short
lines and circular arcs; arc element "arc" turns by a degrees with radius b):
    lift foot (0,0) -> lift hill 30 m -> drop -> hill 2 (21 m) -> hill 3 (14 m) -> brake run
Physics (one coasting train, no lift on the drops):
    v(s)^2 = V_CREST^2 + 2 g (H1 - h(s)) - 2 DRAG_C (s - S_C1)      (rolling drag, c = 0.60 m/s^2)
    after the brake start: constant deceleration BRAKE_A until the train stops.
The ghost hill (S4/S5) is a second profile from P1 to E9 whose crest is as high as hill 1
(30 m): a train released at the crest-1 speed stalls 3.8 m below that ghost crest and rolls
back.  Ride time tau = seconds since the train passes the crest of hill 1 (C1).
"""
import bisect
import math

FPS = 30
DURATION = 30.8
TOTAL_FRAMES = 924
END_CARD_T = 29.88

CUTS = [
    (0, 101, "S1"),      # hook     lift hill climb, 3/4 establishing
    (101, 223, "S2"),    # charge   2D blueprint profile (composer) - raw is a placeholder hold
    (223, 334, "S3"),    # speed    POV over the crest and down the first drop
    (334, 476, "S4"),    # turn     ghost hill 2 raised to 30 m: the train stalls, rolls back
    (476, 608, "S5"),    # fix      ghost shrinks to the real 21 m hill: the train clears it
    (608, 760, "S6"),    # payoff   3/4 aerial: gold staircase over the summits, ONE CHARGE
    (760, 879, "S7"),    # reframe  wide crane pull-back, train stops on the brake run
    (879, 924, "S8"),    # end card composer dims the S7 shot, "One hill. / One charge."
]


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


# ---------------------------------------------------------------------------
# small math helpers
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def lerp(a, b, t):
    return a + (b - a) * t


def seg(t, a, b):
    if b == a:
        return 1.0 if t >= b else 0.0
    return clamp((t - a) / float(b - a))


def smoothstep(a, b, x):
    x = clamp((x - a) / float(b - a)) if b != a else float(x >= b)
    return x * x * (3.0 - 2.0 * x)


def smootherstep(a, b, x):
    x = clamp((x - a) / float(b - a)) if b != a else float(x >= b)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def ease_in(x):
    x = clamp(x)
    return x * x


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) * (1.0 - x)


def ease_in_out(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def ease_out_back(x, k=1.70158):
    x = clamp(x)
    return 1.0 + (k + 1.0) * (x - 1.0) ** 3 + k * (x - 1.0) ** 2


# ---------------------------------------------------------------------------
# World placement
# ---------------------------------------------------------------------------
LX, LY, LZ = 60.0, 0.0, 3.0            # hill set origin
GROUND_Z = -1.75                        # column feet (inside the lawn islet / lagoon)
ISLET_CY, ISLET_Z0 = 35.0, -2.2         # lawn islet centre y, centre z (track y -56..126)
ISLET_RX, ISLET_RY, ISLET_RZ = 24.0, 104.0, 3.3  # covers y -69..139; crown z = 1.1

# ---------------------------------------------------------------------------
# Real profile
# ---------------------------------------------------------------------------
DS = 0.10
ELEMS = [
    ("line", 0.0, 14.0), ("arc", 45.0, 12.0),      # lift: flat run, curve, 45 deg climb
    ("line", 45.0, 35.60),                           # lift hill (chain)
    ("arc", -107.0, 4.5),                            # tight crest of hill 1 (30 deg beyond level)
    ("line", -62.0, 21.86),                          # first drop
    ("arc", 94.0, 10.0),                             # wide valley 1 -> leaves at +32 deg (P1)
    ("line", 32.0, 30.05),                           # hill 2 rise
    ("arc", -84.0, 3.6),                             # crest of hill 2 (21 m)
    ("line", -52.0, 12.74),                          # drop 2
    ("arc", 80.0, 8.0),                              # valley 2 -> leaves at +28 deg (E9)
    ("line", 28.0, 13.07),                           # hill 3 rise
    ("arc", -74.0, 3.2),                             # crest of hill 3 (14 m)
    ("line", -46.0, 10.28),                          # drop 3
    ("arc", 46.0, 7.0),                              # valley 3: levels out at the brake run
    ("line", 0.0, 26.8),                             # brake run
]


def _integrate(elems, y, h, th, s, ds=DS):
    out = [(s, y, h, th)]
    marks = []
    for kind, a, b in elems:
        if kind == "line":
            tht = math.radians(a)
            length = b
            n = max(1, int(round(length / ds)))
            dy = math.cos(tht) * length / n
            dh = math.sin(tht) * length / n
            for _ in range(n):
                y += dy
                h += dh
                s += length / n
                th = tht
                out.append((s, y, h, th))
        else:
            dth = math.radians(a)
            R = b
            length = abs(dth) * R
            n = max(1, int(round(length / ds)))
            for _ in range(n):
                th += dth / n
                y += math.cos(th) * length / n
                h += math.sin(th) * length / n
                s += length / n
                out.append((s, y, h, th))
        marks.append((s, y, h, th))
    return out, marks


def _extrema(points):
    """Local crests / valleys of the profile: heading crosses zero and keeps going."""
    crests, valleys = [], []
    n = len(points)
    look = 20                                   # 2 m at DS = 0.10
    for i in range(1, n):
        t0, t1 = points[i - 1][3], points[i][3]
        j = min(n - 1, i + look)
        if t0 > 0.0 >= t1:
            if min(p[3] for p in points[i:j + 1]) <= -math.radians(10.0):
                f = t0 / (t0 - t1)
                crests.append(points[i - 1][0] + (points[i][0] - points[i - 1][0]) * f)
        elif t0 < 0.0 <= t1:
            if max(p[3] for p in points[i:j + 1]) >= math.radians(10.0):
                f = (-t0) / (t1 - t0)
                valleys.append(points[i - 1][0] + (points[i][0] - points[i - 1][0]) * f)
    return crests, valleys


_REAL, _RMARKS = _integrate(ELEMS, -56.0, 0.0, 0.0, 0.0)
_SREAL = [p[0] for p in _REAL]
TOT = _SREAL[-1]
S_LIFT_TOP = _RMARKS[2][0]                      # top of the straight lift line (crest arc start)
S_P1 = _RMARKS[5][0]                             # end of valley arc 1 (ghost hill 2 starts)
S_E9 = _RMARKS[9][0]                             # end of valley arc 2 (ghost hill 2 rejoins)
S_BRAKE0 = _RMARKS[13][0]                        # start of the level brake run
_CRESTS, _VALLEYS = _extrema(_REAL)
S_C1, S_C2, S_C3 = _CRESTS[0], _CRESTS[1], _CRESTS[2]
S_V1, S_V2 = _VALLEYS[0], _VALLEYS[1]
S_BRAKE_END = TOT


def real_at(s):
    """(y, h, theta) on the real profile at arc length s (clamped)."""
    s = max(0.0, min(TOT - 1e-9, s))
    i = min(bisect.bisect_right(_SREAL, s) - 1, len(_REAL) - 2)
    a = _REAL[i]
    b = _REAL[i + 1]
    f = (s - a[0]) / max(1e-12, b[0] - a[0])
    return (a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, a[3] + (b[3] - a[3]) * f)


# ---------------------------------------------------------------------------
# Physics
# ---------------------------------------------------------------------------
G = 9.81
V_CREST = 3.5                 # speed as the train goes over hill 1 (just enough to crest it)
V_LIFT = 3.5                  # chain lift speed
DRAG_C = 0.60                 # rolling + air drag as an effective deceleration (m/s^2)
H1 = real_at(S_C1)[1]         # 30.0 m
DATUM_H = 3.44                # brake-run level
BRAKE_LEN = 26.75             # braking distance on the brake run
Y_C1 = real_at(S_C1)[0]
Y_C2 = real_at(S_C2)[0]
Y_C3 = real_at(S_C3)[0]
Y_BRAKE0 = real_at(S_BRAKE0)[0]
Y_END = real_at(TOT - 1e-6)[0]
H_C2 = real_at(S_C2)[1]
H_C3 = real_at(S_C3)[1]


def _v_free(s):
    return math.sqrt(max(0.0, V_CREST * V_CREST + 2.0 * G * (H1 - real_at(s)[1]) - 2.0 * DRAG_C * (s - S_C1)))


V_BRAKE = _v_free(S_BRAKE0)                 # 19.26 m/s entering the brake run
BRAKE_A = V_BRAKE * V_BRAKE / (2.0 * BRAKE_LEN)
STOP_S = S_BRAKE0 + BRAKE_LEN
E1 = V_CREST * V_CREST * 0.5 + G * (H1 - DATUM_H)   # 266.7 J/kg = 100 % at C1


def v_real(s):
    """Train speed on the real profile at arc length s (0 once stopped on the brake run)."""
    if s <= S_BRAKE0:
        if s < S_C1:
            return V_LIFT if s < S_LIFT_TOP else max(V_CREST, _v_free(s))
        return _v_free(s)
    d = s - S_BRAKE0
    if d >= BRAKE_LEN:
        return 0.0
    return math.sqrt(max(0.0, V_BRAKE * V_BRAKE - 2.0 * BRAKE_A * d))


def energy_pct(s):
    """Share of the crest-1 energy left at s (0..100); potential is measured from DATUM_H."""
    v = v_real(s)
    return 100.0 * (0.5 * v * v + G * (real_at(s)[1] - DATUM_H)) / E1


# ride time tau = seconds since the hero car passes C1 (negative on the lift)
def _tau_table():
    i0 = min(range(len(_REAL)), key=lambda i: abs(_REAL[i][0] - S_C1))
    i1 = min(range(len(_REAL)), key=lambda i: abs(_REAL[i][0] - S_BRAKE0))
    xs = [_REAL[i][0] for i in range(i0, i1 + 1)]
    ts = [0.0] * len(xs)
    t = 0.0
    for k in range(1, len(xs)):
        v0 = _v_free(max(S_C1, xs[k - 1]))
        v1 = _v_free(xs[k])
        t += 2.0 * (xs[k] - xs[k - 1]) / (v0 + v1)      # exact for constant acceleration
        ts[k] = t
    return xs, ts


_TS, _TT = _tau_table()
TAU_BRAKE0 = _TT[-1]
T_STOP = V_BRAKE / BRAKE_A
TAU_STOP = TAU_BRAKE0 + T_STOP


def tau_real(s):
    """Ride time at arc length s on the real profile (lift: before C1)."""
    if s <= S_C1:
        return (s - S_C1) / V_LIFT
    if s <= S_BRAKE0:
        i = min(max(bisect.bisect_right(_TS, s) - 1, 0), len(_TS) - 2)
        f = (s - _TS[i]) / max(1e-12, _TS[i + 1] - _TS[i])
        return _TT[i] + (_TT[i + 1] - _TT[i]) * f
    d = min(BRAKE_LEN, s - S_BRAKE0)
    return TAU_BRAKE0 + (V_BRAKE - math.sqrt(max(0.0, V_BRAKE * V_BRAKE - 2.0 * BRAKE_A * d))) / BRAKE_A


def s_at_tau(tau):
    """Hero-car arc length on the real profile at ride time tau (clamped at the stop)."""
    if tau <= 0.0:
        return S_C1
    if tau >= TAU_STOP:
        return STOP_S
    if tau <= TAU_BRAKE0:
        i = min(max(bisect.bisect_right(_TT, tau) - 1, 0), len(_TT) - 2)
        f = (tau - _TT[i]) / max(1e-12, _TT[i + 1] - _TT[i])
        return _TS[i] + (_TS[i + 1] - _TS[i]) * f
    u = tau - TAU_BRAKE0
    d = V_BRAKE * u - 0.5 * BRAKE_A * u * u
    return min(STOP_S, S_BRAKE0 + d)


TAU_P1 = tau_real(S_P1)          # 3.39
TAU_V1 = tau_real(S_V1)          # 3.13
TAU_C2 = tau_real(S_C2)          # 5.46
TAU_C3 = tau_real(S_C3)
TAU_V2 = tau_real(S_V2)


# ---------------------------------------------------------------------------
# Ghost hill 2: from P1 (heading +32 deg) up a 48 deg rise, crest at 30 m, down -64 deg,
# rejoining the real profile at E9 (heading +28 deg).
# ---------------------------------------------------------------------------
GH_RLEAD, GH_A, GH_RC, GH_B, GH_RL = 10.0, 48.0, 4.0, 64.0, 10.0
GH_PEAK_H = 30.0


def _ghost_fit():
    a, b, th0 = math.radians(GH_A), math.radians(GH_B), math.radians(32.0)
    p1y, p1h, _ = _RMARKS[5][1:]
    e9y, e9h, _ = _RMARKS[9][1:]
    y = p1y + GH_RLEAD * (math.sin(a) - math.sin(th0))
    h = p1h + GH_RLEAD * (math.cos(th0) - math.cos(a))
    h0 = GH_PEAK_H - GH_RC * (1.0 - math.cos(a))
    L1 = (h0 - h) / math.sin(a)
    y0 = y + L1 * math.cos(a)
    y1 = y0 + GH_RC * (math.sin(a) + math.sin(b))
    h1 = h0 + GH_RC * (math.cos(b) - math.cos(a))
    c28, s28 = math.cos(math.radians(28.0)), math.sin(math.radians(28.0))
    A11, A12, B1 = math.sin(b), -(math.cos(b) - c28), h1 - e9h
    A21, A22, B2 = math.cos(b), s28 + math.sin(b), e9y - y1
    det = A11 * A22 - A12 * A21
    L2 = (B1 * A22 - A12 * B2) / det
    Rv = (A11 * B2 - B1 * A21) / det
    return [("arc", GH_A - 32.0, GH_RLEAD), ("line", GH_A, L1), ("arc", -(GH_A + GH_B), GH_RC),
            ("line", -GH_B, L2), ("arc", GH_B + 28.0, Rv)]


_GHOST, _GMARKS = _integrate(_ghost_fit(), _RMARKS[5][1], _RMARKS[5][2], math.radians(32.0), 0.0)
_SG = [p[0] for p in _GHOST]
GL = _SG[-1]                                      # 72.33 m


def ghost_at(sg):
    """(y, h, theta) on the raised ghost hill at ghost arc length sg in [0, GL]."""
    sg = max(0.0, min(GL - 1e-9, sg))
    i = min(bisect.bisect_right(_SG, sg) - 1, len(_GHOST) - 2)
    a = _GHOST[i]
    b = _GHOST[i + 1]
    f = (sg - a[0]) / max(1e-12, b[0] - a[0])
    return (a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, a[3] + (b[3] - a[3]) * f)


def hlim(s):
    """Height the train can still reach at profile position s (zero kinetic energy)."""
    return V_CREST * V_CREST / (2.0 * G) + H1 - (DRAG_C / G) * (s - S_C1)


def v_ghost(sg):
    return math.sqrt(max(0.0, V_CREST * V_CREST + 2.0 * G * (H1 - ghost_at(sg)[1]) - 2.0 * DRAG_C * (S_P1 + sg - S_C1)))


def _find_stall():
    lo, hi = 0.0, GL
    prev = ghost_at(0.0)[1] - hlim(S_P1)
    if prev >= 0:
        return 0.0
    sg = 0.0
    while sg < GL:
        sg += 0.01
        d = ghost_at(sg)[1] - hlim(S_P1 + sg)
        if d >= 0.0:
            lo, hi = sg - 0.01, sg
            break
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if ghost_at(mid)[1] - hlim(S_P1 + mid) >= 0.0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


SG_STALL = _find_stall()                          # 29.48 m (y 43.18, h 26.19)


def _ghost_tau_table():
    xs = [p[0] for p in _GHOST if p[0] < SG_STALL]
    xs.append(SG_STALL)
    ts = [0.0] * len(xs)
    t = 0.0
    for k in range(1, len(xs)):
        v0 = v_ghost(xs[k - 1])
        v1 = v_ghost(xs[k]) if xs[k] < SG_STALL else 0.0
        t += 2.0 * (xs[k] - xs[k - 1]) / (v0 + v1)      # exact for constant acceleration
        ts[k] = t
    return xs, ts


_GS, _GT = _ghost_tau_table()
T_STALL_GH = _GT[-1]                              # 2.75 s from P1 to the stall point
TAU_STALL = TAU_P1 + T_STALL_GH                   # 6.14
SG_PEAK = None
for _i in range(1, len(_GHOST)):
    if _GHOST[_i - 1][3] > 0.0 >= _GHOST[_i][3]:
        _f = _GHOST[_i - 1][3] / (_GHOST[_i - 1][3] - _GHOST[_i][3])
        SG_PEAK = _GHOST[_i - 1][0] + (_GHOST[_i][0] - _GHOST[_i - 1][0]) * _f
        break


def sg_at_ghost_tau(tau):
    """Ghost arc length at ride time tau while climbing from P1 (tau in [TAU_P1, TAU_STALL])."""
    tau = clamp(tau, 0.0, T_STALL_GH)
    i = min(max(bisect.bisect_right(_GT, tau) - 1, 0), len(_GT) - 2)
    f = (tau - _GT[i]) / max(1e-12, _GT[i + 1] - _GT[i])
    return _GS[i] + (_GS[i + 1] - _GS[i]) * f


def ghost_s_at_tau(tau):
    """Ghost arc length at ride time tau: climb to the stall, then the rollback."""
    if tau <= TAU_STALL:
        return sg_at_ghost_tau(tau - TAU_P1)
    tau_m = 2.0 * TAU_STALL - tau                 # mirror: rolling back with the same speed curve
    if tau_m <= TAU_P1:
        return 0.0
    return sg_at_ghost_tau(tau_m - TAU_P1)


def ghost_profile_point(u, m=1.0):
    """Blend between the real profile (m=0) and the raised ghost hill (m=1) at u in [0,1]."""
    yr, hr, _ = real_at(S_P1 + u * (S_E9 - S_P1))
    yg, hg, _ = ghost_at(u * GL)
    return (yr + (yg - yr) * m, hr + (hg - hr) * m)


# ---------------------------------------------------------------------------
# Train choreography (hero-car position; pure function of frame)
# ---------------------------------------------------------------------------
S1_S0 = 28.0                     # S1: hero car on the lift, climbs 3.5 m/s (12.6 km/h)
S2_S = 45.0                      # S2: placeholder hold (the blueprint board covers the frame)
S3_S0 = 57.5                     # S3: POV starts on the lift 5.06 m below the crest
S7_TAU0 = 10.19                  # S7: crane pull-back starts 0.87 s into the brake run
GHOST_RISE = 0.32                # S4: seconds for the raised hill 2 to snap up
GHOST_SHRINK = 1.15              # S5: seconds for it to sink back onto the real hill 2


def train_state(frame):
    """(kind, s) for the hero car.
    kind == 'real'  -> s is arc length on the real profile.
    kind == 'ghost' -> s is ghost arc length sg (sg < 0 means behind P1 on the real track)."""
    shot, f0, f1 = shot_at(frame)
    tl = (frame - f0) / float(FPS)
    if shot == "S1":
        return "real", S1_S0 + V_LIFT * tl
    if shot == "S2":
        return "real", S2_S
    if shot == "S3":
        tc = (S_C1 - S3_S0) / V_LIFT
        if tl < tc:
            return "real", S3_S0 + V_LIFT * tl
        return "real", s_at_tau(tl - tc)
    if shot == "S4":
        return "ghost", ghost_s_at_tau(TAU_P1 + tl)
    if shot == "S5":
        return "real", s_at_tau(TAU_V1 + tl)
    if shot == "S6":
        return "real", s_at_tau(TAU_C2 + tl)
    if shot == "S7":
        return "real", s_at_tau(S7_TAU0 + tl)
    return "real", STOP_S


def train_s(frame):
    return train_state(frame)[1]


def speed_ms(frame):
    """Hero-car speed in m/s at frame (the S3-S6 gauge reads this in km/h)."""
    kind, s = train_state(frame)
    if kind == "ghost":
        if s < 0.0:
            return v_real(S_P1 + s)
        if TAU_P1 + (frame - 334) / float(FPS) >= TAU_STALL:
            return -v_ghost(s) if 0.0 < s < SG_STALL else 0.0
        return v_ghost(s)
    return v_real(s)


def speed_kmh(frame):
    return abs(speed_ms(frame)) * 3.6


def stall_frame():
    return 334.0 + (TAU_STALL - TAU_P1) * FPS     # ~416.5


# ---------------------------------------------------------------------------
# Riders: (lean, arm_raise, head_nod) - POV shots force a fixed pose in h_scene
# ---------------------------------------------------------------------------
def rider_pose(frame):
    shot = shot_at(frame)[0]
    if shot in ("S3", "S2"):
        return 0.04, 0.20, 0.02
    return 0.10, 0.93, 0.06


# ---------------------------------------------------------------------------
# FX states
# ---------------------------------------------------------------------------
def ghost_state(frame):
    """Raised ghost hill 2: (morph m 0..1, emission strength, red 0..1).
    m == 1 is the 30 m ghost, 0 the real 21 m hill 2.  em == 0 hides it."""
    shot, f0, f1 = shot_at(frame)
    tl = (frame - f0) / float(FPS)
    if shot == "S4":
        t_stall = TAU_STALL - TAU_P1               # 2.75 s
        m = ease_out_back(clamp(tl / GHOST_RISE), 1.15) if tl > 0.0 else 0.0
        red = seg(tl, 0.02, 0.22)
        out = 1.0 - seg(tl, 4.50, 4.70)
        if tl < t_stall:
            em = 10.0 * seg(tl, 0.0, 0.10)
        else:
            dt = tl - t_stall
            em = max(30.0 * math.exp(-dt / 0.30), 12.0 + 4.0 * math.sin(dt * 9.0))
        return m, em * out, red
    if shot == "S5":
        k = clamp(tl / GHOST_SHRINK)
        m = 1.0 - ease_in_out(k)
        em = (12.0 + 4.0 * math.sin(tl * 9.0)) * (1.0 - k)
        if k >= 1.0:
            return 0.0, 0.0, 1.0
        return m, em, 1.0
    return 0.0, 0.0, 1.0


# gold staircase over the summits: treads hover 2.6 m above each crest, risers drop at the
# crests (and at the brake run) so the steps follow 30 -> 21 -> 14 -> brake level
STAIR = [
    (Y_C1 - 4.0, H1 + 2.6), (Y_C2, H1 + 2.6),
    (Y_C2, H_C2 + 2.6), (Y_C3, H_C2 + 2.6),
    (Y_C3, H_C3 + 2.6), (Y_BRAKE0, H_C3 + 2.6),
    (Y_BRAKE0, DATUM_H + 2.6), (Y_END, DATUM_H + 2.6),
]


def _stair_tables():
    pts = []
    cum = [0.0]
    for k in range(len(STAIR) - 1):
        y0, h0 = STAIR[k]
        y1, h1 = STAIR[k + 1]
        L = math.hypot(y1 - y0, h1 - h0)
        n = max(1, int(math.ceil(L / 0.5)))
        for i in range(n):
            f = i / float(n)
            p = (y0 + (y1 - y0) * f, h0 + (h1 - h0) * f)
            if pts:
                cum.append(cum[-1] + math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]))
            pts.append(p)
    pts.append(STAIR[-1])
    cum.append(cum[-1] + math.hypot(STAIR[-1][0] - pts[-2][0], STAIR[-1][1] - pts[-2][1]))
    return pts, cum


_STAIR_PTS, _STAIR_CUM = _stair_tables()
STAIR_LEN = _STAIR_CUM[-1]
_STAIR_CORNERS = [0.0]
for _k in range(len(STAIR) - 1):
    _STAIR_CORNERS.append(_STAIR_CORNERS[-1] + math.hypot(STAIR[_k + 1][0] - STAIR[_k][0],
                                                           STAIR[_k + 1][1] - STAIR[_k][1]))
TRACE_SEG = 96


def stair_at(u):
    """(y, h) on the gold staircase at normalised length u in [0, 1]."""
    L = clamp(u) * STAIR_LEN
    i = min(max(bisect.bisect_right(_STAIR_CUM, L) - 1, 0), len(_STAIR_PTS) - 2)
    f = (L - _STAIR_CUM[i]) / max(1e-12, _STAIR_CUM[i + 1] - _STAIR_CUM[i])
    a = _STAIR_PTS[i]
    b = _STAIR_PTS[i + 1]
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)


def stair_pts(u0, u1, step=0.6):
    """Points (y, h) along the staircase from normalised u0 to u1; corners are kept exact."""
    L0, L1 = clamp(u0) * STAIR_LEN, clamp(u1) * STAIR_LEN
    n = max(1, int(math.ceil(abs(L1 - L0) / step)))
    ls = [L0 + (L1 - L0) * i / float(n) for i in range(n + 1)]
    ls += [lc for lc in _STAIR_CORNERS if L0 < lc < L1]
    ls.sort()
    out = []
    for L in ls:
        p = stair_at(L / STAIR_LEN)
        if not out or abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) > 1e-6:
            out.append(p)
    return out


def trace_progress(frame):
    """Gold staircase (S6-S8): fraction drawn out of TRACE_SEG, and fade."""
    t = frame / float(FPS)
    p = ease_in_out(seg(t, 20.50, 24.70))
    fade = 1.0 - smootherstep(END_CARD_T - 0.05, END_CARD_T + 0.25, t)
    return p, fade
