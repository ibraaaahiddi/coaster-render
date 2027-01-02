"""Film #8 model - "How Indians Ride a Bike on Walls" (the well of death, maut ka kuan).

Pure python (no bpy): imported by the Blender scene (well/build_scene.py) and by the 2D
composer (well/compose_frames.py) alike, so the physics on screen and the HUD numbers can
never disagree.

The physics
-----------
A rider laps the inside of a vertical wooden well of radius R at height z.  At speed v the
wall must supply the centripetal force:

    N = m v^2 / R                     (the wall pushes horizontally, inward)

The tyres can only hold if friction can carry the weight:

    mu N >= m g      ->      v >= v_crit = sqrt(g R / mu)

Below v_crit there is not enough normal force and the bike slides down the wall; above it,
the wall simply holds.  The rider also leans into the well by the angle that puts his weight
and the push in line through the tyres (taking moments about the contact patch):

    tan(lean from vertical) = v^2 / (g R)

so at v = v_crit he already leans 58 degrees and at 14 m/s he is almost horizontal.  That
lean is the thing everyone remembers, and it is not a stunt: it is the only attitude that
keeps the tyres loaded.

Timing (30 fps, t = frame / 30): eight beats, 30.8 s total, frames 0..923.
"""
import math

FPS = 30
DURATION = 30.8
TOTAL_FRAMES = 924
END_CARD_T = 29.30
HOOK_FRAMES = 60            # frames 0..59 = the real Kalyani photo push-in (composer)

# ---- geometry (m) -------------------------------------------------------------------
R = 5.5               # well radius (18 ft, a typical Indian well of death)
HEIGHT = 7.2          # plank wall height
WALL_T = 0.10         # plank thickness
DECK_W = 1.55         # viewing deck width outside the rim
Z_RIDE = 3.15         # height the bike rides at in the wide shots
G = 9.81
MU = 0.62             # rubber on dry hardwood planks
M_BIKE = 115.0        # bike + rider, kg
V_CRIT = math.sqrt(G * R / MU)          # ~9.33 m/s  (~34 km/h)
# the car in the real Kalyani clip is a Maruti-type small car, but our 3D model is a bike

# ---- shots ---------------------------------------------------------------------------
# (first_frame, end_frame, name, comment).  Same eight beats as the series: S2 is the
# real-vs-3D split board (composer), S8 the end card.
CUTS = [
    (0, 120, "S1"),      # hook: real photo push-in, then 3D reveal of the well
    (120, 207, "S2"),    # split: real still vs our 3D model (side cutaway)
    (207, 321, "S3"),    # the wrong guess: go too slow, the wall cannot hold, slide down
    (321, 453, "S4"),    # the rule: N = m v^2 / R, the wall presses back
    (453, 648, "S5"),    # the squeeze: faster = more push = more grip
    (648, 738, "S6"),    # the payoff: almost horizontal, no hands, the wall carries him
    (738, 879, "S7"),    # reframe: crane up out of the well over the crowd
    (879, 924, "S8"),    # end card
]

# nominal speed on the wall per shot (m/s) and the ride height, so the beats tell one story:
# S3 too slow (slides), S4 just over v_crit, S5 faster, S6 fastest.
SPEED = {"S1": 9.4, "S2": 9.4, "S3": 5.2, "S4": 9.6, "S5": 12.4, "S6": 14.2,
         "S7": 12.0, "S8": 12.0}
HEIGHT_PER_SHOT = {"S3": 2.2, "S4": 2.9, "S5": 3.4, "S6": 3.9, "S7": 3.9, "S8": 3.9}
# S5 speed ramp (m/s): continues from S4 (9.6) up to 13.8, where grip is 2.2 x weight
S5_V0, S5_V1 = 9.6, 13.8
# horizontal angle (deg) the bike rides at when each shot opens (theta: 0 = +X, 90 = far
# side as seen from the -Y cameras; the tracked in-well cameras do not care)
THETA0 = {"S1": 152.0, "S2": 88.0, "S3": 140.0, "S4": -25.0, "S5": 8.0, "S6": 25.0,
          "S7": 150.0, "S8": 150.0}
# S3: the creeping start (deg/s) and how far it slides round the wall (deg) once it lets go
S3_CREEP = 5.5
S3_SLIDE_DEG = 46.0


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def seg(t, a, b):
    return clamp((t - a) / (b - a)) if b != a else (1.0 if t >= b else 0.0)


def smoother(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def shot_bounds(shot):
    for f0, f1, name in CUTS:
        if name == shot:
            return f0, f1
    raise KeyError(shot)


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


def shot_time(t):
    """(shot, f0, f1, u) with u = 0..1 progress through the shot at time t (s)."""
    f = int(round(clamp(t * FPS, 0, TOTAL_FRAMES - 1)))
    shot, f0, f1 = shot_at(f)
    t0, t1 = f0 / float(FPS), f1 / float(FPS)
    return shot, f0, f1, clamp((t - t0) / (t1 - t0))


def slide_start_time(shot="S3"):
    """When the too-slow bike in S3 has lost the wall and starts to slide down."""
    f0, f1, _ = [c for c in CUTS if c[2] == shot][0]
    return f0 / float(FPS) + 0.55 * (f1 - f0) / float(FPS)


def speed(shot):
    return SPEED[shot]


def omega(shot):
    return SPEED[shot] / R


def normal_force(v, m=M_BIKE):
    """N = m v^2 / R - the push the wall has to give (N)."""
    return m * v * v / R


def friction_capacity(v):
    """mu N / (m g) - 1.0 means the tyres are exactly at the limit."""
    return MU * normal_force(v) / (M_BIKE * G)


def lean_deg(v):
    """Angle from vertical the rider leans into the well (deg): tan = v^2 / (g R)."""
    return math.degrees(math.atan2(v * v, G * R))


def speed_at(t):
    """Instantaneous speed (m/s) at time t (s)."""
    shot, f0, f1, u = shot_time(t)
    if shot == "S3":
        ts = slide_start_time("S3")
        if t <= ts:
            return 5.2
        k = smoother(seg(t, ts, f1 / float(FPS)))
        return lerp(5.2, 2.4, k)
    if shot == "S5":
        k = smoother(seg(t, 15.1, 21.6))
        return lerp(S5_V0, S5_V1, k)
    return SPEED[shot]


def _theta(t):
    """Bike angle around the wall (rad) - continuous inside a shot, jumps at cuts."""
    shot, f0, f1, u = shot_time(t)
    t0, t1 = f0 / float(FPS), f1 / float(FPS)
    a0 = math.radians(THETA0[shot])
    if shot == "S1":
        # 3D reveal (frames 60..119): slow trot along the far wall
        k = seg(t, 2.0, 4.0)
        return a0 - math.radians(62.0) * k
    if shot == "S2":
        return a0 - math.radians(30.0) * u
    if shot == "S3":
        ts = slide_start_time("S3")
        k1 = seg(t, t0, ts)
        k2 = smoother(seg(t, ts, t1))
        return a0 - math.radians(S3_CREEP * (t - t0)) - math.radians(S3_SLIDE_DEG) * k2
    if shot == "S5":
        # integral of the linear-in-smoother ramp
        dur = t1 - t0
        return a0 + (dur / R) * (S5_V0 * u + (S5_V1 - S5_V0) * _smooth_int(u))
    return a0 + omega(shot) * (t - t0)


def _smooth_int(u):
    """Integral from 0 to u of smoother(x) dx = u^3 - u^4 / 2."""
    u = clamp(u)
    return u * u * u - 0.5 * u * u * u * u


def theta(t):
    """Bike angle around the wall (rad): 0 = +X, pi/2 = +Y (the far side from -Y cameras)."""
    return _theta(t)


def phase(t):
    """Alias kept for the composer (angle travelled, radians)."""
    return _theta(t)


def ride_height(t):
    """S3 slides down the wall; every other beat rides at its own height."""
    shot, f0, f1, u = shot_time(t)
    if shot == "S3":
        ts = slide_start_time("S3")
        k = smoother(seg(t, ts, f1 / float(FPS)))
        return lerp(2.45, 0.55, k)
    if shot == "S2":
        return Z_RIDE
    return HEIGHT_PER_SHOT.get(shot, Z_RIDE)


def contact(t):
    """Contact point of the tyres on the wall (x, y, z) and the angle (rad)."""
    a = _theta(t)
    return (R * math.cos(a), R * math.sin(a), ride_height(t)), a


def validate():
    """Sanity checks on the numbers the film states on screen."""
    assert 9.0 < V_CRIT < 9.7, V_CRIT
    assert friction_capacity(V_CRIT) > 0.95
    assert friction_capacity(SPEED["S3"]) < 0.5          # S3 really is too slow
    assert friction_capacity(SPEED["S6"]) > 2.0          # S6 is comfortably gripped
    assert 70.0 < lean_deg(SPEED["S6"]) < 82.0           # near horizontal at speed
    assert CUTS[-1][1] == TOTAL_FRAMES
    # the smooth ramp integral is exact: derivative at u = 1 equals 1, at 0 equals 0
    assert abs(_smooth_int(1.0) - 0.5) < 1e-9, _smooth_int(1.0)
    return True


if __name__ == "__main__":
    validate()
    print("v_crit %.2f m/s (%.1f km/h)  N(v_crit) %.0f N  lean(S6) %.1f deg" % (
        V_CRIT, V_CRIT * 3.6, normal_force(V_CRIT), lean_deg(SPEED["S6"])))
    for tt in (0.0, 2.5, 3.9, 5.0, 7.5, 9.3, 10.4, 11.0, 14.9, 16.0, 21.5, 22.5, 25.0, 29.0):
        c, a = contact(tt)
        print("t=%5.2f shot=%s v=%5.2f z=%4.2f theta=%6.1f deg  grip=%.2f" % (
            tt, shot_time(tt)[0], speed_at(tt), ride_height(tt), math.degrees(a) % 360.0,
            friction_capacity(speed_at(tt))))
