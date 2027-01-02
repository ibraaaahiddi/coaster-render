"""Shared constants + pure timing curves for the falling-POV film
("Falling POV: from a rooftop to the Moon's distance", 30 s, 30 fps, 900 frames).

No bpy here: imported inside Blender (p_scene / build_scene) and by the plain-Python
driver (render_frames.py) and the overlay composer (compose_frames.py).

Beat table (script beats):
  S1 0-90     rooftop           0.0-3.0 s
  S2 90-216   clouds ~10 km     3.0-7.2 s
  S3 216-327  stratosphere      7.2-10.9 s
  S4 327-441  edge of space     10.9-14.7 s
  S5 441-570  LEO ~400 km       14.7-19.0 s
  S6 570-705  orbit explained   19.0-23.5 s
  S7 705-810  Moon distance     23.5-27.0 s
  S8 810-900  paths / end card  27.0-30.0 s

Set X offsets (world units): every set lives far apart on +X; the camera is teleported
into the active set each frame, so only one set is ever in view.
"""
import math

FPS = 30
DURATION = 30.0
TOTAL_FRAMES = 900

CUTS = [
    (0, 90, "S1"), (90, 216, "S2"), (216, 327, "S3"), (327, 441, "S4"),
    (441, 570, "S5"), (570, 705, "S6"), (705, 810, "S7"), (810, 900, "S8"),
]
# hard cut to black at the end of S1 (the black IS the payoff; hold 2 frames, no fade)
S1_BLACK_F = 88            # frames 88, 89 are fully black (renderer still renders them)

SET_X = {"roof": 0.0, "clouds": 500.0, "planet": 1000.0, "orbit": 1500.0, "moon": 2000.0}

# planet geometry shared by S3/S4 (planet), S5/S6 (orbit) and S7/S8 (moon)
PLANET_R = 600.0


def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / float(b - a))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / float(b - a))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_in(x):
    x = clamp(x)
    return x * x


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out(x):
    x = clamp(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def ease_out_back(x, k=1.70158):
    x = clamp(x)
    return 1.0 + (k + 1.0) * (x - 1.0) ** 3 + k * (x - 1.0) ** 2


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


# ---------------------------------------------------------------------------
# Beat-local helpers (u = 0..1 inside the beat)
# ---------------------------------------------------------------------------
def beat_u(frame, f0, f1):
    return clamp((frame - f0) / float(f1 - f0))


# ---------------------------------------------------------------------------
# S1 hand-held sway: gentle breathing drift; zero in the diagram beats (S7/S8)
# ---------------------------------------------------------------------------
def sway(frame, amp_deg=0.6, seed=0.0):
    """Small yaw/pitch drift (degrees) for the POV fall beats."""
    t = frame / float(FPS)
    return (amp_deg * math.sin(t * 1.9 + seed) + 0.4 * amp_deg * math.sin(t * 4.3 + 1.7 + seed),
            amp_deg * math.sin(t * 2.6 + 0.7 + seed) + 0.4 * amp_deg * math.sin(t * 5.1 + seed))


# ---------------------------------------------------------------------------
# FOV breathing ("lens" in degrees, vertical; 9:16 frame -> long side is vertical)
# ---------------------------------------------------------------------------
def lens_for(shot, frame, f0, f1):
    u = beat_u(frame, f0, f1)
    if shot == "S1":
        return lerp(70.0, 74.0, smoothstep(0.0, 0.75, u))     # widens as you tip over
    if shot == "S2":
        return lerp(72.0, 62.0, smoothstep(0.2, 1.0, u))     # push-in as you fall
    if shot == "S3":
        return lerp(64.0, 68.0, u)
    if shot == "S4":
        return lerp(72.0, 64.0, smoothstep(0.1, 0.7, u))     # rushes in, then holds
    if shot == "S5":
        # widens through the dive, then settles as the dive flares out onto the path
        return lerp(lerp(64.0, 76.0, smoothstep(0.0, 0.62, u)), 62.0, smoothstep(0.64, 1.0, u))
    if shot == "S6":
        return lerp(lerp(66.0, 72.0, smoothstep(0.0, 45.0 / 100.0, u)), 68.0, smoothstep(0.62, 1.0, u))
    if shot == "S7":
        return lerp(38.0, 40.0, u)
    return 40.0


# ---------------------------------------------------------------------------
# S1 — rooftop: tip over, plunge, cut to black
# ---------------------------------------------------------------------------
S1_LEAN_F0, S1_LEAN_F1 = 26, 52       # body leans out over the parapet
S1_PLUNGE_F = 58                      # tip forward into the drop
S1_PEBBLE_F = 14                      # toe nudges the pebble off the edge


def s1_pose(frame):
    """Returns dict: cam_y (distance back from wall face; negative = out over the street),
    cam_z (above roof), tilt_deg (below horizontal), roll_deg, fov."""
    t = frame / float(FPS)
    lean = smootherstep(S1_LEAN_F0, S1_LEAN_F1, frame)
    plunge = clamp((frame - S1_PLUNGE_F) / float(88 - S1_PLUNGE_F))
    # standing 0.55 m back from the parapet, eye 1.62; lean brings the head out to y=-0.35
    y = lerp(0.70, 0.26, lean)
    z = 1.62 - 0.12 * lean
    tilt = lerp(63.0, 79.0, smoothstep(0.0, 0.55, lean))
    # plunge: drop past the wall, facade rushing upward past the lens
    z -= 9.0 * (plunge ** 2.2)
    y -= 1.6 * (plunge ** 1.8)
    tilt += 7.0 * plunge
    roll = 1.3 * math.sin(t * 2.3) + 2.0 * plunge * math.sin(plunge * 9.0)
    # breathing sway (~0.5 deg)
    tilt += 0.35 * math.sin(t * 3.1)
    roll += 0.3 * math.sin(t * 2.2 + 0.8)
    return {"y": y, "z": z, "tilt": tilt, "roll": roll, "plunge": plunge, "lean": lean}


# ---------------------------------------------------------------------------
# S2 — clouds: fall through the hole in the deck
# ---------------------------------------------------------------------------
def s2_pose(frame):
    u = beat_u(frame, 90, 216)
    t = frame / float(FPS)
    # mood: 0..0.26s the body is still tumbling out of the first plunge; by ~0.6 the
    # skydiver has arched and locked into a steady belly-down fall.
    tumble = 1.0 - smoothstep(0.26, 0.60, u)
    # accelerating drop toward the hole: 118 above the deck -> 7 (just above the cloud tops)
    z = lerp(118.0, 7.0, clamp(u) ** 1.28)
    x = 5.0 * math.sin(u * 2.0 + 0.3) * (1.0 - 0.55 * u)
    y = 6.0 * math.cos(u * 1.5) * (1.0 - 0.55 * u)
    tilt = lerp(54.0, 80.0, smoothstep(0.0, 0.95, u))
    tilt += 7.5 * tumble * math.sin(t * 4.6 + 0.8)
    roll = tumble * (13.0 * math.sin(t * 3.6 + 0.4) + 0.9 * math.sin(t * 12.0))
    roll += (1.0 - tumble) * (2.6 * math.sin(t * 1.7) + 0.7 * math.sin(t * 9.0))
    return {"x": x, "y": y, "z": z, "tilt": tilt, "roll": roll, "tumble": tumble}


# ---------------------------------------------------------------------------
# Orbit (S5/S6) camera path helpers
# ---------------------------------------------------------------------------
def orbit_angle(frame, f0, f1, a0=-2.55, a1=-0.30):
    u = beat_u(frame, f0, f1)
    return lerp(a0, a1, smoothstep(0.0, 1.0, u))
