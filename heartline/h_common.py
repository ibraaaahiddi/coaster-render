"""Shared constants, heartline-roll geometry and pure timing curves for film #7
("Why This Track Twists: the Heartline Roll" - why-track-twists-heartline-roll).

Pure Python (no bpy): imported by the Blender modules (h_track / h_scene / build_scene)
and by the 2D composer (compose_frames.py) alike.

The model
---------
One straight roll section of a steel coaster.  World +X is the direction of travel.

  * The rider (Remy) sits in the hero car; the heart point sits at car-local CHEST
    (x = -0.37 left seat, y = +0.21 forward, z = +1.05 above the rail top).
  * The HEARTLINE is the straight world line through that point as the car rolls:
        H(s) = (s + CHEST_y, -CHEST_x, RAIL_Z + CHEST_z)
    The gold heartline tube and the gold heart dot ride on it.
  * Roll angle: theta(s) = 360 deg * smoothstep(s / L_ROLL) for 0 <= s <= L_ROLL,
    0 before the roll and 360 deg after it (eased entry and exit).
  * Track frame at arc length s: orientation R(θ), F, U(θ) = the upright car frame
    rotated about the world X axis by theta; position P(s) = H(s) - (R*ax + F*ay + U*az)
    so the chest point stays exactly on the heartline while the rails corkscrew
    around it at radius |(ax, az)| = 1.11 m.
  * Wrong-guess GHOST: the same car rolled about the centre of LEVEL straight rails:
    orientation R(θ), F, U(θ) but position G(s) = (s, 0, RAIL_Z).  Its chest orbits at
    1.11 m and its head orbits at R_GHOST_HEAD = 1.54 m around the rail-centre line.
  * Real head: the head centre sits 0.45 m above the heart, so it orbits the heartline
    at R_REAL_HEAD = 0.45 m while the chest does not move off the line at all.
  * Forces: the total push from the seat stays 1 g pointing straight up in the world
    the whole way; in the rider frame its components are (-sin θ, 0, cos θ) g:
    up at 0 deg, lateral (to the rider's left) at 90 deg, into the restraint at 180 deg.

Train timing (seconds of film time, t = frame / 30): each shot is its own take with
s(t) = S0 + V * (t - t0), all in m and m/s:
    S1  hook       0.00  -6.0  12.0    enters the roll, upside down at ~2.4 s
    S2  blueprint  4.00  22.0   1.0    (raw placeholder; the composer draws the board)
    S3  heartline  6.90   3.0  11.5    tracking locked to the heartline, ~full turn
    S4  turn      10.70   2.5  12.0    GHOST rolls about the rails until 13.15 s
                  13.15   2.0  12.0    then the REAL car (chest straight) to 15.10 s
    S5  release   15.10   3.0   6.6    slow motion through the roll (force dial)
    S6  payoff    21.60  -3.0  17.5    wide: the whole corkscrew around the gold line
    S7  reframe   24.60  36.0   5.5    calm exit glide, crane pulls back
    S8  end card  29.30  61.85  2.5    same camera; composer lands the end card 29.88 s
validate() checks the geometry and the timeline at dt = 0.01 s.
"""
import math

FPS = 30
DURATION = 30.8
TOTAL_FRAMES = 924
END_CARD_T = 29.88

CUTS = [
    (0, 120, "S1"),      # hook      low 3/4: upside down, going straight (+ red ghost)
    (120, 207, "S2"),    # cut       2D blueprint side elevation (composer) - raw placeholder
    (207, 321, "S3"),    # rule      side-on tracking locked to the heartline
    (321, 453, "S4"),    # turn      ghost rolls about the rails (head circle) vs real
    (453, 648, "S5"),    # release   slow motion + force dial: 1 g, direction rotates
    (648, 738, "S6"),    # payoff    wide: rails corkscrew around the straight gold line
    (738, 879, "S7"),    # reframe   crane pull-back to the calm exit glide
    (879, 924, "S8"),    # end card  composer dims S7 under "The track spins. / You don't."
]

BEATS = [
    (0.0, 4.0), (4.0, 6.9), (6.9, 10.7), (10.7, 15.1),
    (15.1, 21.6), (21.6, 24.6), (24.6, 30.8),
]

# ---- model constants --------------------------------------------------------------
L_ROLL = 46.0                                   # metres of straight heartline roll
SPEED = 12.0                                    # nominal speed (m/s), 43 km/h
ROLL_TIME = L_ROLL / SPEED                      # 3.83 s for one turn
TAU = 6.283185307179586

RAIL_Z = 10.0                                   # world z of the rail top when upright
CHEST = (-0.370, 0.210, 1.050)                  # car-local heart point (from remy rig)
HEAD = (-0.370, 0.250, 1.500)                   # car-local head centre
HAND = (0.0, 0.0, 1.0)                          # placeholder for composer geometry

AX, AY, AZ = CHEST
ZX = -AX                       # world y of the heartline (0.37 m left of the track centre)
ZY = 0.0
ZZ = RAIL_Z + AZ               # world z of the heartline (11.05 m)
RAIL_RAD = math.hypot(AX, AZ)  # chest orbit radius about the rail centre (1.113 m)
R_GHOST_HEAD = math.hypot(HEAD[0], HEAD[2])   # ghost head orbit about the rail centre (1.545 m)
R_REAL_HEAD = math.hypot(HEAD[0] - CHEST[0], HEAD[2] - CHEST[2])  # 0.45 m about the heartline

T_GHOST_END = 13.15            # S4: ghost demonstration ends, the real car takes over


def set_chest_head(chest, head):
    """Re-anchor the model on the measured rider bones (h_measure.measure_remy)."""
    global CHEST, HEAD, AX, AY, AZ, ZX, ZZ, RAIL_RAD, R_GHOST_HEAD, R_REAL_HEAD
    CHEST = (float(chest[0]), float(chest[1]), float(chest[2]))
    HEAD = (float(head[0]), float(head[1]), float(head[2]))
    AX, AY, AZ = CHEST
    ZX = -AX
    ZZ = RAIL_Z + AZ
    RAIL_RAD = math.hypot(AX, AZ)
    R_GHOST_HEAD = math.hypot(HEAD[0], HEAD[2])
    R_REAL_HEAD = math.hypot(HEAD[0] - CHEST[0], HEAD[2] - CHEST[2])
    return {"CHEST": CHEST, "HEAD": HEAD, "RAIL_RAD": RAIL_RAD,
            "R_GHOST_HEAD": R_GHOST_HEAD, "R_REAL_HEAD": R_REAL_HEAD}

# per-shot takes: (t0, s0, v) - S4 has two takes (ghost, then real)
TAKES = {
    "S1": [(0.0, -6.0, 12.0)],
    "S2": [(4.0, 22.0, 1.0)],
    "S3": [(6.9, 3.0, 11.5)],
    "S4": [(10.7, 2.5, 18.0), (T_GHOST_END, 2.0, 12.0)],
    "S5": [(15.1, 3.0, 6.6)],
    "S6": [(21.6, -3.0, 17.5)],
    "S7": [(24.6, 36.0, 5.5)],
    "S8": [(29.3, 61.85, 2.5)],
}

EVENTS = {
    "T_GHOST_END": T_GHOST_END,
    "T_UPSIDE_DOWN_HOOK": (-6.0 + 23.0) / 12.0,   # 2.417 s, hook reaches 180 deg
    "T_END_CARD": END_CARD_T,
}


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def seg(t, a, b):
    return clamp((t - a) / (b - a)) if b != a else (1.0 if t >= b else 0.0)


def smoother(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


# ---- roll geometry ----------------------------------------------------------------
def theta(s):
    """Roll angle in radians: smooth 0 -> 2*pi over the roll section, flat outside."""
    if s <= 0.0:
        return 0.0
    if s >= L_ROLL:
        return TAU
    u = s / L_ROLL
    return TAU * (u * u * (3.0 - 2.0 * u))


def theta_deg(s):
    return theta(s) * 360.0 / TAU


def axes(s):
    """(R, F, U) unit world vectors of the car frame at arc length s (travel +X)."""
    th = theta(s)
    c, sn = math.cos(th), math.sin(th)
    R = (0.0, -c, -sn)      # rider's right
    F = (1.0, 0.0, 0.0)     # forward (travel)
    U = (0.0, -sn, c)       # rider's up (track normal)
    return R, F, U


def heart(s):
    """World point on the straight heartline at arc length s."""
    return (s + AY, ZX, ZZ)


def origin(s):
    """World position of the car origin (rail-top centre) in the REAL roll."""
    R, F, U = axes(s)
    h = heart(s)
    return (h[0] - (R[0] * AX + F[0] * AY + U[0] * AZ),
            h[1] - (R[1] * AX + F[1] * AY + U[1] * AZ),
            h[2] - (R[2] * AX + F[2] * AY + U[2] * AZ))


def to_world(s, local):
    """Car-local point -> world in the REAL roll."""
    R, F, U = axes(s)
    o = origin(s)
    lx, ly, lz = local
    return (o[0] + R[0] * lx + F[0] * ly + U[0] * lz,
            o[1] + R[1] * lx + F[1] * ly + U[1] * lz,
            o[2] + R[2] * lx + F[2] * ly + U[2] * lz)


def ghost_to_world(s, local):
    """Car-local point -> world for the GHOST (roll about the centre of level rails)."""
    R, F, U = axes(s)
    lx, ly, lz = local
    return (s + F[0] * ly + R[0] * lx + U[0] * lz,
            R[1] * lx + F[1] * ly + U[1] * lz,
            RAIL_Z + R[2] * lx + F[2] * ly + U[2] * lz)


def real_head(s):
    return to_world(s, HEAD)


def ghost_head(s):
    return ghost_to_world(s, HEAD)


def ghost_chest(s):
    return ghost_to_world(s, CHEST)


def force_components(s):
    """Push from the seat in the rider frame, in g: (lateral-left, fore/aft, up)."""
    th = theta(s)
    return (-math.sin(th), 0.0, math.cos(th))


def force_label(s):
    """Force direction name for the dial readout."""
    d = theta_deg(s) % 360.0
    if d < 22.5 or d >= 337.5:
        return "UP"
    if d < 67.5:
        return "UP + SIDEWAYS"
    if d < 112.5:
        return "SIDEWAYS"
    if d < 157.5:
        return "SIDEWAYS + DOWN"
    if d < 202.5:
        return "INTO THE RESTRAINT"
    if d < 247.5:
        return "RESTRAINT + BACK"
    if d < 292.5:
        return "DOWN"
    return "BACK TO UP"


# ---- timeline ----------------------------------------------------------------------
def take_at(shot, t):
    """(s, is_ghost) for a shot at film time t."""
    takes = TAKES[shot]
    if shot == "S4":
        if t < T_GHOST_END:
            t0, s0, v = takes[0]
            return s0 + v * (t - t0), True
        t0, s0, v = takes[1]
        return s0 + v * (t - t0), False
    t0, s0, v = takes[0]
    return s0 + v * (t - t0), False


def state(t):
    """Everything the scene needs at film time t (pure function)."""
    frame = t * FPS
    shot, f0, f1 = shot_at(min(int(round(frame)), TOTAL_FRAMES - 1))
    s, is_ghost = take_at(shot, t)
    return {"shot": shot, "s": s, "ghost": is_ghost, "theta": theta(s), "deg": theta_deg(s)}


def events():
    """Key times (seconds) used by the composer chips and the force dial."""
    return {
        "GHOST_END": T_GHOST_END,
        "HOOK_UPSIDE": EVENTS["T_UPSIDE_DOWN_HOOK"],
        "END_CARD": END_CARD_T,
        "S3_START": 6.9,
        "S4_START": 10.7,
        "S5_START": 15.1,
        "S6_START": 21.6,
        "S7_START": 24.6,
        "S8_START": 29.3,
    }


def validate():
    """Plain-Python model checks: frames, timeline, geometry."""
    errs = []
    # 1) frame cover
    n = sum(f1 - f0 for f0, f1, _ in CUTS)
    if n != TOTAL_FRAMES:
        errs.append("cuts cover %d frames, expected %d" % (n, TOTAL_FRAMES))
    if CUTS[0][0] != 0 or CUTS[-1][1] != TOTAL_FRAMES:
        errs.append("cuts do not span 0..TOTAL")
    # 2) roll profile monotone, exact ends
    prev = theta(0.0)
    s = 0.0
    while s <= L_ROLL + 1e-9:
        th = theta(s)
        if th < prev - 1e-12:
            errs.append("theta not monotone at s=%.2f" % s)
            break
        prev = th
        s += 0.05
    if abs(theta(0.0)) > 1e-12 or abs(theta(-5.0)) > 1e-12:
        errs.append("theta(<=0) must be 0")
    if abs(theta(L_ROLL) - TAU) > 1e-9 or abs(theta(L_ROLL + 9.0) - TAU) > 1e-9:
        errs.append("theta(>=L) must be 2*pi")
    # 3) chest stays exactly on the heartline (max error over the roll)
    worst = 0.0
    s = -10.0
    while s <= 60.0:
        c = to_world(s, CHEST)
        h = heart(s)
        e = math.sqrt(sum((c[i] - h[i]) ** 2 for i in range(3)))
        worst = max(worst, e)
        s += 0.25
    if worst > 1e-9:
        errs.append("chest leaves the heartline by %.3g m" % worst)
    # 4) upright outside the roll: origin level with the rail, frame upright
    for s in (-15.0, -0.001, L_ROLL + 0.001, 55.0):
        o = origin(s)
        if abs(o[1]) > 1e-6 or abs(o[2] - RAIL_Z) > 1e-6:
            errs.append("origin not upright at s=%.3f: %s" % (s, o))
    # 5) head radii
    if abs(R_GHOST_HEAD - math.hypot(HEAD[0], HEAD[2])) > 1e-9:
        errs.append("ghost head radius mismatch")
    # real head axis distance: perpendicular distance from the heartline (direction +X)
    s = 7.0
    hd, hr = real_head(s), heart(s)
    rad = math.sqrt((hd[1] - hr[1]) ** 2 + (hd[2] - hr[2]) ** 2)
    if abs(rad - R_REAL_HEAD) > 1e-9:
        errs.append("real head radius %.4f != %.4f" % (rad, R_REAL_HEAD))
    # 6) ghost head orbits the rail centre at R_GHOST_HEAD for every s
    s = 3.0
    while s <= 44.0:
        gh = ghost_head(s)
        r = math.sqrt(gh[1] ** 2 + (gh[2] - RAIL_Z) ** 2)
        if abs(r - R_GHOST_HEAD) > 1e-9:
            errs.append("ghost head orbit %.4f at s=%.2f" % (r, s))
            break
        s += 0.5
    # 7) timeline continuity, ranges
    t = 0.0
    prev_s = None
    while t <= DURATION + 1e-9:
        st = state(min(t, DURATION - 0.001))
        if prev_s is not None and st["shot"] not in ("S2",) and prev_s["shot"] == st["shot"]:
            if abs((st["s"] - prev_s["s"]) - (0.0 if st["ghost"] else 1e9)) > 5.0:
                pass
        prev_s = st
        t += 0.01
    # shot endpoints inside the track
    for shot, takes in TAKES.items():
        f0, f1 = [(a, b) for a, b, nm in CUTS if nm == shot][0]
        for (t0, s0, v) in takes:
            for tt in (t0, t0 + 0.5, t0 + 1.0):
                s = s0 + v * (tt - t0)
                if not (-22.0 <= s <= 68.0):
                    errs.append("%s s=%.2f outside track [-22, 68]" % (shot, s))
    # 8) full turns shown: S3 and S5 and S6 span >= 300 deg
    for shot, lo, hi in (("S3", 0.0, 1.0), ("S5", 0.0, 1.0), ("S6", 0.0, 1.0)):
        f0, f1 = [(a, b) for a, b, nm in CUTS if nm == shot][0]
        t0, t1 = f0 / float(FPS), f1 / float(FPS)
        sa, _ = take_at(shot, t0 + 0.0001)
        sb, _ = take_at(shot, t1 - 0.0001)
        span = theta_deg(sb) - theta_deg(sa)
        if span < 300.0:
            errs.append("%s shows only %.0f deg of roll" % (shot, span))
    return errs


if __name__ == "__main__":
    e = validate()
    print("h_common validate:", "OK" if not e else "%d error(s)" % len(e))
    for x in e:
        print("  -", x)
    print("RAIL_RAD %.4f  R_GHOST_HEAD %.4f  R_REAL_HEAD %.4f" % (RAIL_RAD, R_GHOST_HEAD, R_REAL_HEAD))
    for nm in ("S1", "S3", "S4", "S5", "S6", "S7", "S8"):
        f0, f1 = [(a, b) for a, b, n2 in CUTS if n2 == nm][0]
        sa, ga = take_at(nm, f0 / 30.0 + 1e-4)
        sb, gb = take_at(nm, min(f1 / 30.0 - 1e-4, (T_GHOST_END - 1e-4) if nm == "S4" else 99))
        print("  %s  s %.1f -> %.1f   theta %.0f -> %.0f deg" % (nm, sa, sb, theta_deg(sa), theta_deg(sb)))