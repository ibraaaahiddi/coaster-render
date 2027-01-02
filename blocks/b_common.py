"""Shared constants, coaster layout geometry and pure timing curves for film #6
("How Two Coaster Trains Never Hit Each Other" - how-coaster-trains-never-collide).

Pure Python (no bpy): imported by the Blender modules (b_track / b_scene / build_scene)
and by the 2D composer (compose_frames.py) alike.

The coaster is the closed circuit of the brakes/coaster kit (CTRL copied here from
brakes/c_common.py so the composer needs no bpy):
    crest 1 (0, 0, 17.0) heading +Y -> drop to valley 1 -> banked north turn ->
    climb to crest 2 (28.5, -1.0, 17.2) heading -Y -> drop to valley 2 -> south turn ->
    west leg climbing back to crest 1.      Lap length L = 220.032 m.

Every train is a point "head" at profile arc length s(t); it occupies the trailing span
[s - TAIL, s] (TAIL = 4.6 m, the 2-car rule length).

Blocks: five block boundaries (GATES, s = 0, 50, 100, 134, 200) cut the lap into five
blocks:
    B1  0-50     crest 1 down to the north turn
    B2  50-100   north turn back up to crest 2
    B3  100-134  crest 2 down into valley 2
    B4  134-200  valley 2 round the south turn to the climb
    B5  200-220  the climb back to crest 1
A block is occupied while any part of any train is inside it.  The signal at a gate shows
occupancy of the block that starts at that gate (red = occupied, green = empty).  The
rule "one train per block, ever" is checked by validate().

Train timing (seconds of film time, t = frame / 30):
    v(s) = sqrt(VMIN^2 + K * max(0, ZTOP - z(s)))          (energy model, m/s)
    A (leader, teal)   free runner; tail clears gate 200 at T_REL_B = 16.20 s, head
                       crosses gate 0 at 20.56 s and gate 50 at 30.72 s
    B (hero, cobalt)   brakes at 11.00 s, stops 2.4 m short of gate 134 at 12.20 s
                       (head s = 131.60), holds 4.0 s, released at 16.20 s the instant
                       A's tail clears the block; accelerates 1.6 s, free again at
                       17.80 s; head crosses gate 134 at 17.39 s
    C (third, pearl)   starts at s = 19.0; brakes at 13.80 s, stops 2.4 m short of gate
                       100 at 15.00 s, released at 18.27 s (B tail clears gate 134),
                       free again at 19.87 s; brakes at 26.30 s and parks 2.4 m short
                       of gate 134 at 27.50 s (B still in the block ahead)
validate() checks t in [-1.0, 31.9] at dt = 0.01 s: zero block conflicts.
"""
import math

FPS = 30
DURATION = 30.8
TOTAL_FRAMES = 924
END_CARD_T = 29.88

CUTS = [
    (0, 101, "S1"),      # hook      low 3/4 aerial: three trains, one track, red ghost CRASH?
    (101, 223, "S2"),    # cut      2D blueprint plan view (composer) - raw is a placeholder hold
    (223, 334, "S3"),    # rule      low chase past the gold gates and their signals
    (334, 476, "S4"),    # turn      gate 134: block still full, red signal, brakes stop the hero
    (476, 608, "S5"),    # release   block empties, signal green, brakes let go (then C too)
    (608, 760, "S6"),    # payoff    3/4 aerial: the chain of permissions, five blocks in turn
    (760, 879, "S7"),    # reframe   wide crane pull-back: third train parks, waiting its turn
    (879, 924, "S8"),    # end card  composer dims S7 under "One track. / One at a time."
]


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def seg(t, a, b):
    return clamp((t - a) / (b - a)) if b != a else (1.0 if t >= b else 0.0)


# ---------------------------------------------------------------------------
# layout geometry (identical to brakes/c_common.py CTRL + _catmull_closed)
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


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _lerp3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def _catmull_closed(pts, sper=36, alpha=0.5):
    n = len(pts)
    out = []
    for i in range(n):
        P = [pts[(i + k) % n] for k in (-1, 0, 1, 2)]
        d = [max(_len(_sub(P[k + 1], P[k])), 1e-6) for k in range(3)]
        t0 = 0.0
        t1 = t0 + d[0] ** alpha
        t2 = t1 + d[1] ** alpha
        t3 = t2 + d[2] ** alpha
        for j in range(sper):
            t = t1 + (t2 - t1) * (j / float(sper))
            A1 = _add(_mul(P[0], (t1 - t) / (t1 - t0)), _mul(P[1], (t - t0) / (t1 - t0)))
            A2 = _add(_mul(P[1], (t2 - t) / (t2 - t1)), _mul(P[2], (t - t1) / (t2 - t1)))
            A3 = _add(_mul(P[2], (t3 - t) / (t3 - t2)), _mul(P[3], (t - t2) / (t3 - t2)))
            B1 = _add(_mul(A1, (t2 - t) / (t2 - t0)), _mul(A2, (t - t0) / (t2 - t0)))
            B2 = _add(_mul(A2, (t3 - t) / (t3 - t1)), _mul(A3, (t - t1) / (t3 - t1)))
            Cc = _add(_mul(B1, (t2 - t) / (t2 - t1)), _mul(B2, (t - t1) / (t2 - t1)))
            out.append(Cc)
    return out


_DENSE = _catmull_closed(CTRL, 36)
_ND = len(_DENSE)
_CUM = [0.0]
for _i in range(1, _ND + 1):
    _CUM.append(_CUM[-1] + _len(_sub(_DENSE[_i % _ND], _DENSE[_i - 1])))
L = _CUM[-1]                      # 220.032 m


def at(s):
    """Rail-top centre point at arc length s (wrapped to one lap)."""
    s = s % L
    lo, hi = 0, _ND
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _CUM[mid] <= s:
            lo = mid
        else:
            hi = mid
    t = (s - _CUM[lo]) / max(1e-9, _CUM[lo + 1] - _CUM[lo])
    return _lerp3(_DENSE[lo % _ND], _DENSE[(lo + 1) % _ND], t)


def at_xy(s):
    p = at(s)
    return p[0], p[1]


def tangent(s, h=0.6):
    """Unit horizontal-ish tangent at s (finite difference of at())."""
    a = at(s + h)
    b = at(s - h)
    d = _sub(a, b)
    n = _len(d) or 1.0
    return (d[0] / n, d[1] / n, d[2] / n)


def heading_deg(s, h=0.6):
    t = tangent(s, h)
    return math.degrees(math.atan2(t[1], t[0]))


# ---------------------------------------------------------------------------
# speed model: v(s)^2 = VMIN^2 + K * max(0, ZTOP - z(s))
# ---------------------------------------------------------------------------
VMIN = 3.2
K = 1.6
ZTOP = 17.2
TAIL = 4.6


def v(s):
    return math.sqrt(VMIN * VMIN + K * max(0.0, ZTOP - at(s)[2]))


_NT = 4400
_DS = L / _NT
_TAUT = [0.0] * (_NT + 1)
for _i in range(1, _NT + 1):
    _TAUT[_i] = _TAUT[_i - 1] + _DS / v((_i - 0.5) * _DS)
TAUT = _TAUT[_NT]


def tau(s):
    """Free-ride time from s = 0 to s (wrapped to one lap), seconds."""
    s = s % L
    x = s / _DS
    i = int(x)
    f = x - i
    return _TAUT[i] + (_TAUT[min(_NT, i + 1)] - _TAUT[i]) * f


def inv(tq):
    """Arc length reached after free-ride time tq (wrapped to one lap)."""
    tq = tq % TAUT
    lo, hi = 0, _NT
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _TAUT[mid] <= tq:
            lo = mid
        else:
            hi = mid
    f = (tq - _TAUT[lo]) / max(1e-12, _TAUT[lo + 1] - _TAUT[lo])
    return (lo + f) * _DS


def free_pos(tau0, t):
    """Unwrapped arc length of a free-rolling train at time t (tau0 = tau phase)."""
    total = tau0 + t
    lap = math.floor(total / TAUT)
    return lap * L + inv(total)


def free_vel(tau0, t):
    total = tau0 + t
    return v(inv(total))


# ---------------------------------------------------------------------------
# brake / hold / release piece
# ---------------------------------------------------------------------------
def time_when(f, target, lo, hi):
    """Time at which the monotone increasing f(t) reaches target (bisection)."""
    for _ in range(60):
        mid = (lo + hi) * 0.5
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) * 0.5


def make_brake(t_stop, s_gate, gap, T_brk, T_hold, T_acc=1.6):
    """Brake-stop-hold-release piece.  From t_brk = t_stop - T_brk the train brakes with a
    quadratic ease-out and stops at s_gate - gap; it sits there for T_hold seconds, then
    leaves with a quadratic ease-in over T_acc seconds and rejoins the free energy curve.
    Returned s values are unwrapped in the current lap."""
    s_stop = s_gate - gap
    d = 0.5 * v(s_stop) * T_brk
    s_brk = s_stop - d
    for _ in range(40):
        s_brk = s_stop - d
        d = 0.5 * v(s_brk) * T_brk
    t_brk = t_stop - T_brk
    tau0 = tau(s_brk % L) - t_brk
    da = 0.5 * v(s_stop) * T_acc
    for _ in range(40):
        da = 0.5 * v(s_stop + da) * T_acc
    s_end = s_stop + da
    t_a = t_stop + T_hold + T_acc
    tau0_after = tau(s_end % L) - t_a
    return dict(t_stop=t_stop, t_brk=t_brk, s_brk=s_brk, s_stop=s_stop, s_end=s_end,
                T_brk=T_brk, T_hold=T_hold, T_acc=T_acc, t_a=t_a, tau0=tau0,
                tau0_after=tau0_after, d=0.5 * v(s_brk) * T_brk, da=da,
                t_hold_end=t_stop + T_hold)


def pos(b, t):
    """Unwrapped arc length of a train following brake piece b at time t."""
    if t <= b["t_brk"]:
        return free_pos(b["tau0"], t)
    if t <= b["t_stop"]:
        u = (t - b["t_brk"]) / b["T_brk"]
        return b["s_stop"] - b["d"] * (1.0 - u) * (1.0 - u)
    if t <= b["t_hold_end"]:
        return b["s_stop"]
    if t <= b["t_a"]:
        u = (t - b["t_hold_end"]) / b["T_acc"]
        return b["s_stop"] + b["da"] * u * u
    return free_pos(b["tau0_after"], t)


# ---------------------------------------------------------------------------
# blocks and gates
# ---------------------------------------------------------------------------
GATES = [0.0, 50.0, 100.0, 134.0, 200.0]
NBLK = len(GATES)
BLOCK_NAMES = ("B1", "B2", "B3", "B4", "B5")


def block_bounds(k):
    """(s0, s1) of block k (0..NBLK-1) in one lap; block B5 ends at L."""
    k %= NBLK
    return GATES[k], (GATES[k + 1] if k + 1 < NBLK else L)


def block_len(k):
    a, b = block_bounds(k)
    return b - a


def block_mid(k):
    a, b = block_bounds(k)
    return 0.5 * (a + b)


# ---------------------------------------------------------------------------
# the three trains (film time t)
# ---------------------------------------------------------------------------
GAP_STOP = 2.4
T_BRK = 1.2
T_ACC = 1.6
HOLD_B = 4.0
T_REL_B = 16.2
T_BRK_B = 11.0
T_STOP_B = 12.2
T_BRK_C1 = 13.8
T_STOP_C1 = 15.0
T_BRK_C2 = 26.3
T_STOP_C2 = 27.5
S_C0 = 19.0

# A (leader, teal): free runner.  tail clears gate 200 at T_REL_B
TAU0_A = tau((GATES[4] + TAIL) % L) - T_REL_B

# B (hero, cobalt): stops 2.4 m short of gate 134 at 12.20 s, holds 4.0 s, released 16.20 s
BRK_B = make_brake(T_STOP_B, 134.0, GAP_STOP, T_BRK, HOLD_B, T_ACC)
BRK_B["t_brk"] = T_BRK_B


def pos_A(t):
    return free_pos(TAU0_A, t)


def pos_B(t):
    return pos(BRK_B, t)


# C (third, pearl): two stops - gate 100 (15.00 s, released 18.27 s) and gate 134 (27.50 s)
TAU0_C = tau(S_C0)
BRK_C1 = make_brake(T_STOP_C1, 100.0, GAP_STOP, T_BRK, 1.0, T_ACC)      # hold filled in below
BRK_C1["tau0"] = TAU0_C
T_REL_C = time_when(pos_B, 134.0 + TAIL, 16.5, 22.0)                    # 18.27 s
BRK_C1 = make_brake(T_STOP_C1, 100.0, GAP_STOP, T_BRK, T_REL_C - T_STOP_C1, T_ACC)
BRK_C1["tau0"] = TAU0_C
BRK_C2 = make_brake(T_STOP_C2, 134.0, GAP_STOP, T_BRK, 60.0, T_ACC)
BRK_C2["tau0"] = BRK_C1["tau0_after"]
BRK_C2["t_brk"] = T_BRK_C2


def pos_C(t):
    if t <= BRK_C2["t_brk"]:
        return pos(BRK_C1, t)
    return pos(BRK_C2, t)


TRAINS = (("A", pos_A), ("B", pos_B), ("C", pos_C))
TRAIN_NAMES = ("A", "B", "C")
TRAIN_ROLE = {"A": "leader", "B": "hero", "C": "third"}
TRAIN_COLOR = {"A": "teal", "B": "cobalt", "C": "pearl"}

# ---------------------------------------------------------------------------
# crossings / events (absolute unwrapped s targets)
# ---------------------------------------------------------------------------
T_HIT_G3 = time_when(pos_B, 134.0, 17.0, 18.5)              # B head crosses gate 134 (17.39)
T_A_X_G5 = time_when(pos_A, 200.0, 10.0, 20.0)              # A head enters block B5 (15.13)
T_A_X_G0 = time_when(pos_A, L, 16.5, 25.0)                  # A head crosses gate 0 (20.56)
T_A_X_G1 = time_when(pos_A, L + 50.0, 25.0, 35.0)           # A head crosses gate 50 (30.72)

EVENTS = dict(
    T_BRK_B=T_BRK_B, T_STOP_B=T_STOP_B, T_REL_B=T_REL_B, T_END_B=BRK_B["t_a"],
    T_HIT_G3=T_HIT_G3,
    T_BRK_C1=T_BRK_C1, T_STOP_C1=T_STOP_C1, T_REL_C=T_REL_C, T_END_C1=BRK_C1["t_a"],
    T_BRK_C2=T_BRK_C2, T_STOP_C2=T_STOP_C2,
    T_A_X_G5=T_A_X_G5, T_A_X_G0=T_A_X_G0, T_A_X_G1=T_A_X_G1,
)


def crossing_time(f, target, lo, hi):
    return time_when(f, target, lo, hi)


# ---------------------------------------------------------------------------
# block occupancy, signals, validation
# ---------------------------------------------------------------------------
def block_index(x):
    """Unwrapped block index (lap * NBLK + k) of arc length x (may exceed one lap)."""
    m = math.floor(x / L)
    r = x - m * L
    k = NBLK - 1
    for i in range(NBLK):
        if r < GATES[i] - 1e-9:
            k = i - 1
            break
    return m * NBLK + k


def blocks_span(lo, hi):
    """Set of unwrapped block indices touched by the span [lo, hi] (lo <= hi)."""
    if hi < lo:
        hi = lo
    k0 = block_index(lo + 1e-7)
    k1 = block_index(hi - 1e-9)
    return set(range(k0, k1 + 1))


def train_at(name, t):
    """Head arc length (unwrapped) of train name at time t."""
    return {"A": pos_A, "B": pos_B, "C": pos_C}[name](t)


def occupancy(t, named=False):
    """Blocks occupied at time t.  named=False: {k: [names]}; named=True: same, keyed
    by unwrapped block index (so lap N is distinguishable)."""
    occ = {}
    for name, f in TRAINS:
        h = f(t)
        for kk in blocks_span(h - TAIL, h):
            key = kk if named else kk % NBLK
            occ.setdefault(key, []).append(name)
    return occ


def signals(t):
    """Signal states at the five gates: list of bools, True = red (block occupied)."""
    occ = occupancy(t, named=False)
    return tuple(bool(occ.get(k)) for k in range(NBLK))


def block_holders(t):
    """Per block k: tuple of the train names occupying it (empty tuple = clear)."""
    occ = occupancy(t, named=False)
    return tuple(tuple(occ.get(k, ())) for k in range(NBLK))


def validate(t0=-1.0, t1=31.9, dt=0.01):
    """Return the list of block conflicts (empty = every train alone in its blocks)."""
    bad = []
    n = int(round((t1 - t0) / dt))
    for i in range(n + 1):
        t = t0 + i * dt
        occ = occupancy(t, named=False)
        for k in sorted(occ):
            if len(occ[k]) > 1:
                bad.append((round(t, 3), k, tuple(occ[k])))
    return bad


def signal_intervals(t0=0.0, t1=31.0, dt=0.01):
    """Edge times where each gate signal flips: {k: [(t, state), ...]}."""
    out = {k: [] for k in range(NBLK)}
    prev = None
    n = int(round((t1 - t0) / dt))
    for i in range(n + 1):
        t = t0 + i * dt
        st = signals(t)
        if prev is not None and st != prev:
            for k in range(NBLK):
                if st[k] != prev[k]:
                    out[k].append((round(t, 2), "red" if st[k] else "green"))
        prev = st
    return out


if __name__ == "__main__":
    print("L=%.3f TAUT=%.3f  TAU0_A=%.3f  T_REL_C=%.2f  T_HIT_G3=%.2f" % (L, TAUT, TAU0_A, T_REL_C, T_HIT_G3))
    print("B :", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in BRK_B.items()})
    print("C1:", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in BRK_C1.items()})
    print("C2:", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in BRK_C2.items()})
    print("EVENTS:", {k: round(v, 2) for k, v in EVENTS.items()})
    for t in (0.0, 7.43, 11.0, 11.14, 12.2, 13.8, 15.0, 15.88, 16.2, 17.39, 17.8, 18.27, 20.27, 25.34, 26.3, 27.5, 30.8):
        print("t=%5.2f  A=%6.2f B=%6.2f C=%6.2f  signals=%s" % (t, pos_A(t) % L, pos_B(t) % L, pos_C(t) % L, "".join("R" if s else "g" for s in signals(t))))
    bad = validate()
    print("conflicts:", len(bad), bad[:3])
    for k, iv in signal_intervals().items():
        print("  gate %-5s signal %s: %s" % (GATES[k], BLOCK_NAMES[k], iv))
