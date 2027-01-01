"""Shared constants, math helpers, track spline + state registry for the coaster film."""
import math
import os

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.environ.get("COASTER_ASSETS") or os.path.join(HERE, "assets")
GLB_PARTS = os.path.join(ASSETS, "glb", "coaster-parts.glb")

FPS = 30
DURATION = 36.0
TOTAL_FRAMES = 1080
RES_X, RES_Y = 1080, 1920

# Film #2: 18 sub-shots (handoff section 5): S3/S7/S10/S13/S15 are the example
# vignettes (bicycle brake rig, copper pipe, whirlpool basin, spent wave, bike again).
CUTS = [
    (0, 60, "S1"), (60, 126, "S2"), (126, 180, "S3"), (180, 222, "S4"),
    (222, 270, "S5"), (270, 342, "S6"), (342, 390, "S7"), (390, 414, "S8"),
    (414, 462, "S9"), (462, 504, "S10"), (504, 558, "S11"), (558, 642, "S12"),
    (642, 678, "S13"), (678, 726, "S14"), (726, 772, "S15"), (772, 852, "S16"),
    (852, 960, "S17"), (960, 1080, "S18"),
]


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    return CUTS[-1]


# ---------------------------------------------------------------------------
# Mechanism constants (metres; track frame origin = rail-top plane, z up,
# x = lateral right, y = forward)
# ---------------------------------------------------------------------------
GAUGE_HALF = 0.58          # rail centreline offset from track centre
RAIL_R = 0.075             # rail tube radius
RAIL_CZ = -0.075           # rail centre z (top at 0, bottom at -0.15)
SPINE_HALF = 0.28
SPINE_Z0, SPINE_Z1 = -0.66, -0.42

WHEEL_Y = 0.28             # fore/aft axle offset within a bogie
ROAD_R, ROAD_Z = 0.155, 0.155
UPSTOP_R, UPSTOP_Z = 0.125, -0.320
GUIDE_R, GUIDE_Z = 0.105, -0.055
GUIDE_X = 0.766            # centre of guide wheels (0.58 + 0.075 + 0.105 + 0.006)
YOKE_X = 0.905
UPSTOP_GAP = 0.045         # clearance between rail underside (-0.15) and upstop wheel top (-0.195)

BOGIE_Y = 1.02             # bogie centres fore/aft of each car centre
CAR_PITCH = 3.30           # trailing car centre offset (behind hero car)
LIFT_MAX = 0.045           # maximum lift-off (upstop wheels just kiss the rail)

# Car body stations: (y, half_width, floor_z, rim_z)
BODY_STATIONS = [
    (1.52, 0.10, 0.745, 0.80),
    (1.45, 0.38, 0.665, 0.885),
    (1.30, 0.62, 0.625, 0.965),
    (1.08, 0.75, 0.605, 1.01),
    (0.78, 0.80, 0.60, 1.045),
    (0.30, 0.815, 0.60, 1.06),
    (-0.30, 0.815, 0.60, 1.06),
    (-0.80, 0.80, 0.60, 1.05),
    (-1.15, 0.75, 0.605, 1.02),
    (-1.38, 0.60, 0.635, 0.95),
    (-1.50, 0.36, 0.69, 0.86),
    (-1.57, 0.10, 0.76, 0.80),
]
ROW_Y = (0.42, -0.36)      # seat rows (front, rear) in car-local y
SEAT_X = 0.37
LAP_PIVOT_Y = -0.26        # offset from row y
LAP_PIVOT_Z = 1.06
LAP_OPEN_DEG = 70.0
LAP_ARM_X = 0.60

# Bogie carrier geometry (track frame)
TOP_PLATE_Z = 0.405        # centre z of the top bolster plate (above road wheels)
TOP_PLATE_T = 0.07
FRAME_X = 0.425            # inboard carrier plate centre (inside the rails)
FRAME_T = 0.05
FIN_X = 0.884              # outboard guide-wheel fin centre (just outside the guide hubcap)
FIN_T = 0.048
FIN_W = 0.085



# ---------------------------------------------------------------------------
# Math helpers
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def lerp(a, b, t):
    return a + (b - a) * t


def vlerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))


def smoothstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / (b - a))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_in(x):
    x = clamp(x)
    return x * x


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 2


def ease_in_out(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def srgb(hex_color):
    """sRGB hex string -> linear RGB tuple."""
    h = hex_color.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple((c / 12.92) if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals)


def cr_open(points, samples_per_seg=12):
    """Open Catmull-Rom through points (lists of floats), endpoints clamped."""
    n = len(points)
    ext = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(1, n):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for j in range(samples_per_seg):
            t = j / samples_per_seg
            t2, t3 = t * t, t * t * t
            out.append([0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                               (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                               (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                        for k in range(len(p1))])
    out.append(list(points[-1]))
    return out


# ---------------------------------------------------------------------------
# Track layout: closed clockwise circuit (travel +Y on the west leg, right-hand
# banked turn at the north end, travel -Y on the east leg, right-hand turn at
# the south end).  Crest 1 top at (0, 0, 17) heading +Y.
# ---------------------------------------------------------------------------
CTRL = [
    (0.0, 0.0, 17.0),      # 0  crest 1 top (start, s = 0)
    (0.0, 9.0, 10.6),      # 1  steep drop after crest 1
    (0.0, 18.5, 5.0),      # 2
    (0.5, 26.5, 4.2),      # 3  valley approach
    (2.6, 34.0, 4.6),      # 4  turn-in
    (7.6, 41.3, 5.5),      # 5
    (14.0, 43.6, 6.1),     # 6  banked turn (north point)
    (20.6, 41.0, 6.3),     # 7
    (25.8, 34.6, 6.5),     # 8
    (28.3, 26.0, 6.7),     # 9
    (28.5, 16.5, 8.0),     # 10
    (28.5, 7.5, 13.0),     # 11
    (28.5, -1.0, 17.2),    # 12 crest 2 top heading -Y
    (28.5, -9.5, 12.2),    # 13 drop after crest 2
    (27.6, -18.5, 6.4),    # 14
    (25.6, -26.5, 4.5),    # 15 valley
    (22.8, -35.0, 4.8),    # 16 turn-in south
    (19.8, -42.6, 5.4),    # 17
    (14.0, -47.6, 5.9),    # 18 south point
    (7.9, -45.9, 5.9),     # 19
    (2.2, -41.0, 5.9),     # 20
    (-0.6, -33.5, 6.1),    # 21 west point of south turn, heading +Y
    (-0.4, -24.5, 8.8),    # 22
    (-0.1, -13.5, 13.6),   # 23 climb back to crest 1
]


def _catmull_closed(pts, sper=36, alpha=0.5):
    n = len(pts)
    out = []
    for i in range(n):
        P = [Vector(pts[(i + k) % n]) for k in (-1, 0, 1, 2)]
        d = [max((P[k + 1] - P[k]).length, 1e-6) for k in range(3)]

        def tj(ti, dk):
            return ti + dk ** alpha

        t0 = 0.0
        t1 = tj(t0, d[0])
        t2 = tj(t1, d[1])
        t3 = tj(t2, d[2])
        for j in range(sper):
            t = t1 + (t2 - t1) * (j / sper)
            A1 = P[0] * ((t1 - t) / (t1 - t0)) + P[1] * ((t - t0) / (t1 - t0))
            A2 = P[1] * ((t2 - t) / (t2 - t1)) + P[2] * ((t - t1) / (t2 - t1))
            A3 = P[2] * ((t3 - t) / (t3 - t2)) + P[3] * ((t - t2) / (t3 - t2))
            B1 = A1 * ((t2 - t) / (t2 - t0)) + A2 * ((t - t0) / (t2 - t0))
            B2 = A2 * ((t3 - t) / (t3 - t1)) + A3 * ((t - t1) / (t3 - t1))
            C = B1 * ((t2 - t) / (t2 - t1)) + B2 * ((t - t1) / (t2 - t1))
            out.append(C)
    return out


class Track:
    """Arc-length parameterised closed centreline with banked frames."""

    def __init__(self, ds=0.12, speed=13.5, max_bank_deg=40.0):
        dense = _catmull_closed(CTRL, 36)
        # cumulative length
        cum = [0.0]
        for i in range(1, len(dense) + 1):
            cum.append(cum[-1] + (dense[i % len(dense)] - dense[i - 1]).length)
        total = cum[-1]
        n = int(round(total / ds))
        self.n = n
        self.length = n * ds
        ds = self.length / n
        self.ds = ds
        P = []
        seg = 0
        for i in range(n):
            target = i * ds
            while cum[seg + 1] < target:
                seg += 1
            t = (target - cum[seg]) / max(1e-9, cum[seg + 1] - cum[seg])
            P.append(dense[seg % len(dense)].lerp(dense[(seg + 1) % len(dense)], t))
        T = []
        for i in range(n):
            T.append((P[(i + 1) % n] - P[(i - 1) % n]).normalized())
        Z = Vector((0.0, 0.0, 1.0))
        R0, U0, kappa = [], [], []
        for i in range(n):
            r = T[i].cross(Z)
            if r.length < 1e-6:
                r = Vector((1.0, 0.0, 0.0))
            r.normalize()
            R0.append(r)
            U0.append(r.cross(T[i]).normalized())
            dT = (T[(i + 1) % n] - T[(i - 1) % n]) / (2.0 * ds)
            kappa.append(dT.dot(r))
        # bank angle from lateral curvature, smoothed
        bank = [math.atan2(speed * speed * k, 9.81) for k in kappa]
        mb = math.radians(max_bank_deg)
        bank = [max(-mb, min(mb, b)) for b in bank]
        # cyclic box smoothing (3 passes)
        w = max(1, int(round(1.6 / ds)))
        for _ in range(4):
            nb = []
            for i in range(n):
                s = 0.0
                for k in range(-w, w + 1):
                    s += bank[(i + k) % n]
                nb.append(s / (2 * w + 1))
            bank = nb
        R, U = [], []
        for i in range(n):
            c, s = math.cos(bank[i]), math.sin(bank[i])
            R.append((R0[i] * c - U0[i] * s).normalized())
            U.append((U0[i] * c + R0[i] * s).normalized())
        self.P, self.T, self.R, self.U, self.bank = P, T, R, U, bank
        self._landmarks()

    def _landmarks(self):
        n, ds = self.n, self.ds
        z = [p.z for p in self.P]
        bank = self.bank
        # crest 1: max z within +-12 m of s=0
        def s_of(i):
            return i * ds

        def idx_range(a, b):
            return [i % n for i in range(int(round(a / ds)), int(round(b / ds)) + 1)]

        c1 = max(idx_range(-10.0, 12.0), key=lambda i: z[i])
        rest = [i for i in range(n) if not (-14.0 <= ((s_of(i) + self.length / 2) % self.length - self.length / 2) <= 16.0)]
        c2 = max(rest, key=lambda i: z[i])
        lm = {"crest1": s_of(c1), "crest2": s_of(c2)}
        # north turn mid = max bank in the first half after crest1 (s 25..65)
        north = [i for i in idx_range(c1 * ds + 20, c1 * ds + 62) if True]
        north_idx = [((c1 + int(round(k / ds))) % n) for k in range(22, 62)]
        mid_n = max(north_idx, key=lambda i: bank[i])
        lm["turn_mid"] = s_of(mid_n)
        lm["bank_max"] = math.degrees(bank[mid_n])
        # valley 1 (min z between crest1 and turn mid)
        v1_idx = [((c1 + int(round(k / ds))) % n) for k in range(8, 34)]
        lm["valley1"] = s_of(min(v1_idx, key=lambda i: z[i]))
        # between crest2 and crest1: valley 2 & south turn mid (indices follow travel direction)
        d_c2_to_c1 = (lm["crest1"] - lm["crest2"]) % self.length
        ks2 = list(range(0, int(d_c2_to_c1 / ds)))
        k_v2 = min(ks2, key=lambda k: z[(c2 + k) % n])
        k_t2 = max(ks2, key=lambda k: bank[(c2 + k) % n])
        lm["valley2"] = s_of((c2 + k_v2) % n)
        lm["turn2_mid"] = s_of((c2 + k_t2) % n)
        lm["z"] = {k: self.P[int(round(lm[k] / ds)) % n].z for k in ("crest1", "crest2", "valley1", "valley2")}
        self.lm = lm

    def srel(self, a, b):
        """Signed shortest arc distance from b to a (a - b wrapped to [-L/2, L/2])."""
        L = self.length
        return ((a - b + L / 2) % L) - L / 2

    def frame(self, s, lift=0.0):
        L, n, ds = self.length, self.n, self.ds
        x = (s % L) / ds
        i = int(math.floor(x)) % n
        j = (i + 1) % n
        t = x - math.floor(x)
        P = self.P[i].lerp(self.P[j], t)
        T = self.T[i].lerp(self.T[j], t).normalized()
        R = self.R[i].lerp(self.R[j], t)
        R = (R - T * R.dot(T)).normalized()
        U = R.cross(T).normalized()
        if lift:
            P = P + U * lift
        return Matrix((
            (R.x, T.x, U.x, P.x),
            (R.y, T.y, U.y, P.y),
            (R.z, T.z, U.z, P.z),
            (0.0, 0.0, 0.0, 1.0),
        ))
        # note: columns are R, T, U

    def pos(self, s):
        return self.frame(s).translation.copy()

    def rail_point(self, s, side, lift=0.0, tube_r=RAIL_R):
        """World point on a rail centreline (side=-1 left, +1 right)."""
        M = self.frame(s, lift)
        R = M.col[0].xyz
        U = M.col[2].xyz
        return M.translation + R * (side * GAUGE_HALF) + U * RAIL_CZ


S = {}
TRACK = None


def get_track():
    global TRACK
    if TRACK is None:
        TRACK = Track()
    return TRACK


# ---------------------------------------------------------------------------
# Brake-run set (film #2: "How a Roller Coaster Stops Without Touching Anything")
# A separate gentle downhill sweeping run over the lagoon, west of the film #1
# circuit.  Arc-length parameter s (metres) from the start of the run; all brake
# hardware is placed in the run's track frame (origin on the rail-top plane,
# x = lateral right, y = forward, z = up).
# ---------------------------------------------------------------------------
BR_CTRL = [
    (-30.0, -50.0, 14.6),
    (-30.4, -42.0, 14.0),
    (-31.0, -33.5, 13.2),
    (-32.2, -25.0, 12.3),
    (-34.0, -16.5, 11.3),
    (-36.2, -8.0, 10.3),
    (-38.6, 0.5, 9.3),
    (-41.2, 9.0, 8.4),
    (-44.0, 17.5, 7.6),
    (-47.0, 26.0, 7.0),
    (-50.2, 34.5, 6.5),
    (-53.6, 43.0, 6.1),
    (-57.2, 51.5, 5.8),
]
BR_TRACK_S0, BR_TRACK_S1 = 0.0, 66.0     # rails / spine / ties / columns built over this span

# magnet section (two rows of blocks straddling the fin; 0.4667 m pitch -> 45 blocks a row)
MAG_S0, MAG_S1 = 13.0, 37.0
MAG_PITCH = 0.4667
MAG_X = 0.175                            # row centre |x| (fin face 0.016, block half 0.056 -> 10.3 cm air gap)
MAG_Z = -0.200                           # block centre z (fin spans z -0.33..0.05 across the blocks)
MAG_BLOCK = (0.112, 0.200, 0.125)        # graphite body (x, y, z)
MAG_CAP = (0.124, 0.032, 0.135)          # nickel end caps
MAG_BAND = (0.121, 0.050, 0.131)         # polarity band (red = N, blue = S)
MAG_H = 0.320                            # magnet stack height above the tie top (z -0.4575 .. -0.1375)

# brake fins (car-local, hanging on the car centreline near the car centre, between the bogies)
BFIN_LEN = 0.88
BFIN_T = 0.032                           # fin thickness
BFIN_ZTOP = 0.050                        # top of the fin blade (bracket rises to the chassis 0.437)
BFIN_ZBOT = -0.330                       # 0.38 m tall fin
BFIN_WIN_Z = -0.240                      # magnet window centre (about MAG_Z, a little above)
FIN_CAR_COPPER = 0                       # hero (leading) car carries the copper fin
FIN_CAR_STEEL = 1                        # trailing car carries the steel fin (reaches the caliper)

# caliper station (fin brakes) - spring-applied, air-released
CAL_S = 38.9                             # caliper centre along the run (past the magnet rows, which end ~37.25)
CAL_PAD_X_OPEN = 0.112                   # pad face |x| when open (bellows pressurised)
CAL_PAD_X_CLOSED = 0.016                 # pad face |x| when clamped on the 32 mm steel fin
CAL_PAD_THICK = 0.012                    # friction face layer
CAL_PAD_BACK = 0.046                     # pad back (alloy backing) offset behind the face
CAL_PAD_H = 0.270                        # pad height (z)
CAL_PAD_LEN = 0.360                      # pad length (y)
CAL_PAD_Z = -0.145                       # pad centre z
CAL_HOUSING_X0 = 0.315                   # housing inner face |x|
CAL_HOUSING_X1 = 0.425                   # housing outer face |x|
CAL_Z_TOP = 0.100                        # housing top
CAL_SPRING_X = 0.315                     # spring seat on the housing inner face |x|
CAL_SPRING_R = 0.034
CAL_SPRING_LEN_OPEN = CAL_SPRING_X - (CAL_PAD_X_OPEN + CAL_PAD_BACK)      # 0.157
CAL_SPRING_LEN_CLOSED = CAL_SPRING_X - (CAL_PAD_X_CLOSED + CAL_PAD_BACK)  # 0.253
CAL_BELLOWS_H_OPEN = 0.170               # bellows height, pressurised (pads open)
CAL_BELLOWS_H_CLOSED = 0.095             # bellows height, air dumped (pads clamped)

# where the train is held: hero car centre, trailing car centre (steel fin = CAL_S)
STOP_S_HERO = CAL_S + CAR_PITCH - 0.03   # 39.47
STOP_S_TRAIL = CAL_S
COPPER_CLEAR_S = STOP_S_HERO             # copper fin centre when stopped (1.03 m past the last magnet)

# clamp timing: air dumps at CLAMP_START, pads hit the steel fin at CLAMP_FRAME
CLAMP_FRAME = 812                        # S16
CLAMP_START = 806

# X-ray FX envelope (frames)
FX_IGNITE0, FX_IGNITE1 = 420, 452        # S9: swirls ignite in the copper
FX_BRIGHT0, FX_BRIGHT1 = 498, 524        # S11: swirls brighten, arcs appear
ARC_ON0, ARC_ON1 = 506, 528
FX_FADE0, FX_FADE1 = 560, 610            # S12: swirls shrink + dim to nothing
ARC_OFF0, ARC_OFF1 = 562, 594
ARC_TAIL = 540                           # S14/S16+: arcs fully off

# example-vignette stages (world coords unless noted; brake plinths hang off the run frame)
VIG_BIKE_S, VIG_BIKE_X = 38.1, -6.6      # bicycle brake rig plinth, left of the station platform
VIG_PIPE_S, VIG_PIPE_X = 25.0, 5.2       # copper pipe demo plinth, right of the magnet run
VIG_WHIRL = (26.0, 132.0, 0.0)           # whirlpool basin sandbar centre (x, y, z)
VIG_WAVE = (-24.0, 138.0, 0.0)           # spent-wave sandbar centre (x, y, z)

# bicycle rig wheel spin (deg/frame)
BIKE_SPIN_S3 = 24.0                      # ~2 rev/s in the first bike shot
BIKE_SPIN_S15 = 22.0                     # snapped dead at S15_SNAP
S15_SNAP = 742                           # pads hit the rim (local frame of S15)


class BrakeRun:
    """Open, gently descending sweeping brake run over the lagoon (arc-length frames)."""

    def __init__(self, ds=0.10):
        dense = cr_open([list(p) for p in BR_CTRL], samples_per_seg=24)
        cum = [0.0]
        for i in range(len(dense) - 1):
            cum.append(cum[-1] + (Vector(dense[i + 1]) - Vector(dense[i])).length)
        total = cum[-1]
        n = int(total / ds)
        self.n = n
        self.length = total
        self.ds = total / n
        P = []
        seg = 0
        for i in range(n + 1):
            target = min(i * self.ds, total)
            while seg < len(dense) - 2 and cum[seg + 1] < target:
                seg += 1
            t = (target - cum[seg]) / max(1e-9, cum[seg + 1] - cum[seg])
            P.append(Vector(dense[seg]).lerp(Vector(dense[seg + 1]), t))
        T, R, U = [], [], []
        Z = Vector((0.0, 0.0, 1.0))
        for i in range(n + 1):
            a = P[max(0, i - 1)]
            b = P[min(n, i + 1)]
            t = (b - a).normalized()
            r = t.cross(Z)
            if r.length < 1e-6:
                r = Vector((1.0, 0.0, 0.0))
            r.normalize()
            T.append(t)
            R.append(r)
            U.append(r.cross(t).normalized())
        self.P, self.T, self.R, self.U = P, T, R, U

    def frame(self, s, lift=0.0):
        s = max(0.0, min(self.length - 1e-4, s))
        x = s / self.ds
        i = min(self.n - 1, int(math.floor(x)))
        t = x - i
        P = self.P[i].lerp(self.P[i + 1], t)
        T = self.T[i].lerp(self.T[i + 1], t).normalized()
        R = self.R[i].lerp(self.R[i + 1], t)
        R = (R - T * R.dot(T)).normalized()
        U = R.cross(T).normalized()
        if lift:
            P = P + U * lift
        return Matrix((
            (R.x, T.x, U.x, P.x),
            (R.y, T.y, U.y, P.y),
            (R.z, T.z, U.z, P.z),
            (0.0, 0.0, 0.0, 1.0),
        ))

    def pos(self, s):
        return self.frame(s).translation.copy()


BRAKE_RUN = None


def get_brake_run():
    global BRAKE_RUN
    if BRAKE_RUN is None:
        BRAKE_RUN = BrakeRun()
    return BRAKE_RUN


def clamp_curve(frame):
    """0 = pads open, 1 = clamped. 6-frame close ending at CLAMP_FRAME, tiny bounce after."""
    if frame < CLAMP_START:
        return 0.0
    if frame < CLAMP_FRAME:
        t = (frame - CLAMP_START) / float(CLAMP_FRAME - CLAMP_START)
        return t * t * (0.4 + 0.6 * t)          # accelerating squeeze
    k = frame - CLAMP_FRAME
    v = 1.0 - 0.040 * math.exp(-k / 2.4) * abs(math.sin(k * 0.9))
    return clamp(v, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Hero car travel along the brake run (metres, pure function of frame)
#   S1 fast approach (0.15 m/frame) -> magnet entry at the S1 cut -> exponential
#   magnetic decay (drag ~ speed) -> linear clamp stop between CLAMP_START and
#   CLAMP_FRAME -> held at STOP_S_HERO for the rest of the film.
# ---------------------------------------------------------------------------
HERO_V0, HERO_V60, HERO_V126, HERO_V806 = 0.150, 0.060, 0.050, 0.0180
HERO_K = 0.0015
HERO_S = None


def _build_hero_s():
    s = 0.0
    tab = []
    for f in range(0, TOTAL_FRAMES + 3):
        tab.append(s)
        if f < 60:
            v = lerp(HERO_V0, HERO_V60, f / 60.0)
        elif f < 126:
            v = lerp(HERO_V60, HERO_V126, (f - 60) / 66.0)
        elif f < CLAMP_START:
            v = HERO_V126 * math.exp(-HERO_K * (f - 126))
        elif f < CLAMP_FRAME:
            v = HERO_V806 * (1.0 - (f - CLAMP_START) / float(CLAMP_FRAME - CLAMP_START))
        else:
            v = 0.0
        s += v
    off = STOP_S_HERO - tab[CLAMP_FRAME]
    return [t + off for t in tab]


def hero_s(frame):
    """Hero car centre arc-length position on the brake run at a (fractional) frame."""
    global HERO_S
    if HERO_S is None:
        HERO_S = _build_hero_s()
    f = int(clamp(frame, 0, TOTAL_FRAMES + 1))
    fr = clamp(frame - f, 0.0, 1.0)
    return HERO_S[f] + (HERO_S[f + 1] - HERO_S[f]) * fr


S_HERO_START = hero_s(0)


def hero_speed(frame):
    """Metres per frame (central difference of hero_s)."""
    return hero_s(frame + 0.5) - hero_s(frame - 0.5)


def fx_swirl_level(frame):
    """Eddy-swirl intensity 0..1 over the film (ignite S9, bright S11, fade S12)."""
    if frame < FX_IGNITE0:
        return 0.0
    if frame < FX_IGNITE1:
        a = smoothstep(FX_IGNITE0, FX_IGNITE1, frame)
    else:
        a = 1.0
    b = smoothstep(FX_BRIGHT0, FX_BRIGHT1, frame)
    c = 1.0 - smootherstep(FX_FADE0, FX_FADE1, frame)
    return clamp(a * (0.72 + 0.28 * b) * c, 0.0, 1.0)


def fx_swirl_grow(frame):
    """Swirl size factor: spirals unfurl on ignite, shrink in S12."""
    if frame < FX_IGNITE0:
        return 0.0
    g_in = smoothstep(FX_IGNITE0, FX_IGNITE1 + 8, frame)
    g_out = 1.0 - smootherstep(FX_FADE0 + 8, FX_FADE1, frame)
    return clamp(0.25 + 0.75 * g_in * (0.30 + 0.70 * g_out), 0.0, 1.0)


def fx_arc_level(frame):
    """Opposing magnetic arc intensity 0..1 (on through S11, guttering out in S12)."""
    if frame < ARC_ON0:
        return 0.0
    on = smoothstep(ARC_ON0, ARC_ON1, frame)
    off = 1.0 - smootherstep(ARC_OFF0, ARC_OFF1, frame)
    gutter = 1.0
    if ARC_OFF0 <= frame < ARC_OFF1:
        gutter = 0.72 + 0.28 * math.cos((frame - ARC_OFF0) * 1.15)
    return clamp(on * off * gutter, 0.0, 1.0)
