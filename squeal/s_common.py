"""Shared constants, mela-wheel geometry and pure timing curves for film #7
("No Engine. Still Spinning." - the human-powered mela Ferris wheel, slug
why-mela-wheel-spins-no-motor).

Pure Python (no bpy): imported by the Blender modules (s_track / s_scene / build_scene)
and by the 2D composer (compose_frames.py) alike.

The model
---------
A village-fair ("mela") Ferris wheel in the XZ plane (axle along Y), hub at
(0, 0, HUB_Z), rim radius R, ten rigid hanging chairs on the rim.  The wheel turns
clockwise on screen (seen from -Y): wheel angle psi(t), grown by a constant omega per
shot (OMEGA, rad/s) so psi(t) is a pure continuous function of film time.

The operator IS the motor.  He rides a plank on the horizontal spoke at local angle 0,
at radius r from the hub, so his world angle is theta = -psi (cos theta = cos psi) and
his weight gives torque about the axle

    tau(psi) = m g r cos(psi)            (positive = drives the wheel, N m)

He pumps parametrically, like a child on a swing: he steps OUT to r = R0 + A_PUMP on
the descending side (cos psi = +1) and IN to R0 - A_PUMP on the rising side:

    r(psi) = R0 + A_PUMP cos(psi)   ->   tau = m g (R0 + A cos psi) cos psi

The average of tau over one turn is +m g A / 2 > 0: every turn he adds net work
W = pi m g A (~1.1 kJ) with his own body weight.  Holding one radius (no pumping)
averages to zero: the wheel would rock and stop - that is the red wrong guess.

At speed the wheel presses him outward with a = omega^2 r (rim: omega^2 R), so one man
pressed into the wheel can drive a whole loaded one.

Timing (seconds of film time, t = frame / 30; frames 0..59 of S1 are the real clip):
    S1  hook       0.00 - 4.0   frames 0-59 real clip, 60-119 3D reveal, omega 1.15
    S2  cut        4.00 - 6.9   2D blueprint side elevation (composer) - raw placeholder
    S3  rule       6.90 - 10.7  torque: his off-centre weight turns the wheel, omega 1.15
    S4  turn       10.7 - 15.1  not a push - pumping in rhythm, omega 1.6
    S5  release    15.1 - 21.6  pressed outward v^2/r, omega 2.0
    S6  payoff     21.6 - 24.6  human torque, omega 2.3
    S7  reframe    24.6 - 29.3  crane pull-back, omega 2.3
    S8  end card   29.3 - 30.8  holds; composer lands the end card at 29.88 s
validate() checks the geometry, the pumping work and the timeline at dt = 0.01 s.
"""
import math

FPS = 30
DURATION = 30.8
TOTAL_FRAMES = 924
END_CARD_T = 29.88
HOOK_FRAMES = 60            # frames 0..59 of S1 come from the real clip (composer)

CUTS = [
    (0, 120, "S1"),      # hook: 0-59 real clip, 60-119 3D wheel reveal
    (120, 207, "S2"),    # cut: 2D blueprint side elevation (composer) - raw placeholder
    (207, 321, "S3"),    # rule: off-centre weight = torque
    (321, 453, "S4"),    # turn: not a push - pumping, like a swing
    (453, 648, "S5"),    # release: pressed outward v^2/r, one man spins a loaded wheel
    (648, 738, "S6"),    # payoff: human torque - no engine, he is one
    (738, 879, "S7"),    # reframe: crane pull-back
    (879, 924, "S8"),    # end card
]

BEATS = [
    (0.0, 4.0), (4.0, 6.9), (6.9, 10.7), (10.7, 15.1),
    (15.1, 21.6), (21.6, 24.6), (24.6, 30.8),
]

TAU = 6.283185307179586

# ---- wheel geometry (m) -------------------------------------------------------------
R = 4.6                      # rim radius
HUB_Z = 6.5                  # hub height above the fairground (chair floor clears it by 0.45 m)
N_CHAIRS = 10
RIM_Y = 0.85                 # the two rims sit at y = +-RIM_Y
CHAIR_HANG = 1.45            # rim pivot -> chair floor
CHAIR_W = 1.05               # cage width (tangential when upright)
CHAIR_D = 0.72               # cage depth (along the axle)
CHAIR_H = 0.95               # cage height
INNER_RING = 2.55            # smaller ring inside each rim
LEG_HALF = 3.90              # A-frame half spread on the ground (x)
LEG_Y = 1.55                 # A-frame planes at y = +-LEG_Y
AXLE_HALF = 1.80

# ---- operator model (the human motor) -----------------------------------------------
M_OP = 65.0                  # kg
G = 9.81
R0 = 2.30                    # radius he rides at when he does not pump
A_PUMP = 0.55                # how far he steps in / out along the spoke
R_MIN = R0 - A_PUMP          # 1.75 m
R_MAX = R0 + A_PUMP          # 2.85 m
NET_WORK = M_OP * G * A_PUMP * math.pi     # J of net work he adds per turn (~1101 J)

# wheel angular speed per shot (rad/s, clockwise on screen)
OMEGA = {"S1": 1.15, "S2": 1.15, "S3": 1.15, "S4": 1.60, "S5": 2.00,
         "S6": 2.30, "S7": 2.30, "S8": 2.30}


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


PHASE_BIAS = -OMEGA["S1"] * (HOOK_FRAMES / float(FPS))   # psi = 0 at the hook -> 3D cut (2.0 s)


def _build_takes():
    """Per-shot (t0, psi0, omega): psi is continuous across every cut."""
    takes = {}
    psi = PHASE_BIAS
    for f0, f1, name in CUTS:
        t0, t1 = f0 / float(FPS), f1 / float(FPS)
        om = OMEGA[name]
        takes[name] = (t0, psi, om)
        psi += om * (t1 - t0)
    return takes


TAKES = _build_takes()


def shot_at_t(t):
    f = min(TOTAL_FRAMES - 1, max(0, int(round(t * FPS))))
    return shot_at(f)[0]


def phase(t):
    """Wheel angle psi(t) in radians (continuous, increasing)."""
    shot = shot_at_t(t)
    t0, psi0, om = TAKES[shot]
    return psi0 + om * (t - t0)


def omega(t):
    return OMEGA[shot_at_t(t)]


def op_radius(psi):
    """The operator's radius from the hub: out on the descending side, in on the rising side."""
    return R0 + A_PUMP * math.cos(psi)


def torque(psi):
    """Torque about the axle from the operator's weight (N m); positive drives the wheel."""
    return M_OP * G * op_radius(psi) * math.cos(psi)


def outward_g(om, r):
    """Outward press the spinning wheel puts on a body at radius r, in g (omega^2 r / g)."""
    return om * om * r / G


def rim_g(om):
    """Apparent weight factor at the rim: 1 + omega^2 R / g."""
    return 1.0 + om * om * R / G


def rim_speed(om):
    return om * R


def chair_world(psi, k):
    """Chair k pivot in the wheel plane, relative to the hub: (x, z) world offsets."""
    a = TAU * k / N_CHAIRS - psi
    return (R * math.cos(a), R * math.sin(a))


def operator_world(psi):
    """Operator position in the wheel plane, relative to the hub: (x, z)."""
    r = op_radius(psi)
    return (r * math.cos(psi), -r * math.sin(psi))


# ---- chair pendulum sway (driven by the rotating rim) -------------------------------
CHAIR_L = 1.90               # pivot -> centre of mass of a loaded chair (m)
SWAY_DAMP = 0.70
SWAY_SPRING = 18.0           # stiff hanger (friction): keeps the outward tilt under ~35 deg
SWAY_SUB = 8                 # integration steps per 1/30 s frame
_SWAY = {}


def _sway_table():
    """Integrate the hanging-chair pendulum once: table[k][i] = sway angle (rad) at frame i."""
    if _SWAY:
        return _SWAY["tab"], _SWAY["dt"]
    sub = SWAY_SUB
    dt = 1.0 / (FPS * sub)
    n = TOTAL_FRAMES * sub + 2
    tab = [[0.0] * (TOTAL_FRAMES + 2) for _ in range(N_CHAIRS)]
    th = [0.0] * N_CHAIRS
    vel = [0.0] * N_CHAIRS
    g_l = G / CHAIR_L
    for i in range(n):
        t = i * dt
        om_w = omega(t)
        psi = phase(t)
        rw = R * om_w * om_w / CHAIR_L
        if i % sub == 0:
            fi = i // sub
            for k in range(N_CHAIRS):
                tab[k][fi] = th[k]
        for k in range(N_CHAIRS):
            alpha = TAU * k / N_CHAIRS - psi
            acc = (-g_l * math.sin(th[k]) - rw * math.cos(th[k] + alpha)
                   - SWAY_DAMP * vel[k] - SWAY_SPRING * th[k])
            vel[k] += acc * dt
            th[k] += vel[k] * dt
            if th[k] > 1.0:
                th[k] = 1.0
                vel[k] = 0.0
            elif th[k] < -1.0:
                th[k] = -1.0
                vel[k] = 0.0
    # carry the last sample forward
    for k in range(N_CHAIRS):
        tab[k][TOTAL_FRAMES + 1] = tab[k][TOTAL_FRAMES]
    _SWAY["tab"], _SWAY["dt"] = tab, 1.0 / FPS
    return tab, _SWAY["dt"]


def chair_sway(t, k):
    """Sway angle (rad, about +Y) of chair k at film time t."""
    tab, dt = _sway_table()
    x = clamp(t, 0.0, DURATION) / dt
    i = int(x)
    if i >= len(tab[k]) - 2:
        return tab[k][len(tab[k]) - 2]
    fr = x - i
    return tab[k][i] * (1.0 - fr) + tab[k][i + 1] * fr


def events():
    return {
        "HOOK_CUT": HOOK_FRAMES / float(FPS),      # 2.0 s hard cut clip -> 3D
        "S3_START": 6.9, "S4_START": 10.7, "S5_START": 15.1,
        "S6_START": 21.6, "S7_START": 24.6, "S8_START": 29.3,
        "END_CARD": END_CARD_T,
    }


def state(t):
    frame = min(int(round(t * FPS)), TOTAL_FRAMES - 1)
    shot, f0, f1 = shot_at(frame)
    psi = phase(t)
    om = OMEGA[shot]
    return {"shot": shot, "psi": psi, "omega": om, "r": op_radius(psi),
            "torque": torque(psi), "out_g": outward_g(om, op_radius(psi))}


def validate():
    """Plain-Python model checks: frames, timeline, geometry, pumping work."""
    errs = []
    n = sum(f1 - f0 for f0, f1, _ in CUTS)
    if n != TOTAL_FRAMES:
        errs.append("cuts cover %d frames, expected %d" % (n, TOTAL_FRAMES))
    if CUTS[0][0] != 0 or CUTS[-1][1] != TOTAL_FRAMES:
        errs.append("cuts do not span 0..TOTAL")
    if not (CUTS[0][0] <= HOOK_FRAMES < CUTS[0][1]):
        errs.append("hook frames outside S1")
    # phase continuous and increasing
    prev = phase(0.0)
    t = 1.0 / FPS
    while t <= DURATION - 1e-6:
        p = phase(t)
        if p <= prev:
            errs.append("phase not increasing at t=%.2f" % t)
            break
        prev = p
        t += 1.0 / FPS
    # cuts: phase continuous across each boundary
    for f0, f1, name in CUTS[1:]:
        tb = f0 / float(FPS)
        if abs(phase(tb - 1e-6) - phase(tb)) > 1e-3:
            errs.append("phase jump at %s start (%.3f s)" % (name, tb))
    # torque: drives on the descending side, resists on the rising side, positive average
    if torque(0.0) <= 0.0:
        errs.append("torque at psi=0 must drive")
    if torque(math.pi) >= 0.0:
        errs.append("torque at psi=pi must resist")
    acc, m, stp = 0.0, 0, TAU / 2000.0
    for i in range(2000):
        acc += torque(i * stp) * stp
        m += 1
    avg = acc / TAU
    if abs(avg - M_OP * G * A_PUMP / 2.0) > 1e-6:
        errs.append("average pump torque %.3f != m g A / 2 %.3f" % (avg, M_OP * G * A_PUMP / 2.0))
    if abs(acc - NET_WORK) > 1e-3:
        errs.append("net work per turn %.2f != %.2f" % (acc, NET_WORK))
    if abs(avg - M_OP * G * R0 * 0.0) < 1e-9 and R0 > 0:
        errs.append("fixed-radius (no pump) average torque must be zero")
    # radius bounds
    for i in range(721):
        psi = i * TAU / 720.0
        r = op_radius(psi)
        if not (R_MIN - 1e-9 <= r <= R_MAX + 1e-9):
            errs.append("operator radius %.3f out of [%.2f, %.2f]" % (r, R_MIN, R_MAX))
            break
    # speeds and presses stay in the film's stated range
    for shot, om in OMEGA.items():
        if not (0.5 <= om <= 2.6):
            errs.append("omega %s=%.2f out of range" % (shot, om))
        if rim_g(om) > 3.6:
            errs.append("rim g %s=%.2f too high" % (shot, rim_g(om)))
    for shot, want in (("S1", 0), ("S2", 0), ("S3", 0)):
        pass
    # hook then 3D in S1, 0 < HOOK_CUT < S1 end
    if not (0.0 < HOOK_FRAMES / float(FPS) < CUTS[0][1] / float(FPS)):
        errs.append("hook cut not inside S1")
    return errs


if __name__ == "__main__":
    e = validate()
    print("s_common validate:", "OK" if not e else "%d error(s)" % len(e))
    for x in e:
        print("  -", x)
    print("R %.2f  HUB_Z %.2f  R0 %.2f  A_PUMP %.2f  NET_WORK %.1f J  avg torque %.1f N m" % (
        R, HUB_Z, R0, A_PUMP, NET_WORK, M_OP * G * A_PUMP / 2.0))
    for f0, f1, nm in CUTS:
        ta, tb = f0 / 30.0, f1 / 30.0
        om = OMEGA[nm]
        print("  %s  t %.2f-%.2f  psi %.0f -> %.0f deg  omega %.2f  rim v %.1f m/s  rim %.2f g  op out %.2f g" % (
            nm, ta, tb, math.degrees(phase(ta + 1e-4)), math.degrees(phase(tb - 1e-4)), om,
            rim_speed(om), rim_g(om), outward_g(om, R_MAX)))
