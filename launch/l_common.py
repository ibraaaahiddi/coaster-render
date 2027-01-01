"""Shared constants and pure timing curves for film #3 ("No Engine. No Brakes Needed?").

No bpy here: imported both inside Blender (l_track / l_scene / build_scene) and by the
plain-Python frame driver (render_frames.py).  Brakes modules are reused read-only: their
directory is put on sys.path and c_common is imported as C (S = C.S is the shared state).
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
# Film clock (script v4.1, 26.5 s, 30 fps, 795 frames)
# ---------------------------------------------------------------------------
FPS = 30
DURATION = 26.5
TOTAL_FRAMES = 795
END_CAPTION_T = 26.15

BEAT_NAMES = ["hook", "reset", "wave", "gap", "sensors", "payoff1", "cut", "xray", "drag", "payoff2", "loop"]
BEATS = [
    (0.00, 0.95),    # B0  No engine.
    (0.95, 4.15),    # B1  No chain. How it stops is crazier — stay for it.
    (4.15, 6.95),    # B2  The track switches on, magnets firing in a wave.
    (6.95, 9.45),    # B3  Nothing touches you — you cross an empty gap.
    (9.45, 12.85),   # B4  Sensors time it to you: eighty kilometres an hour, two seconds.
    (12.85, 15.35),  # B5  The motor isn't your train — it's the track.
    (15.35, 16.65),  # B6  Now cut the power.
    (16.65, 19.15),  # B7  Permanent magnets still drag on a metal fin.
    (19.15, 21.60),  # B8  The faster you go, the harder they pull.
    (21.60, 24.2667),  # B9  Power launches you; physics slows you down.  (calm-voice rebalance)
    (24.2667, 26.50),  # B10 Which would you trust — launch or brake?
]

CUTS = [
    (0, 29, "S1"), (29, 125, "S2"), (125, 209, "S3"), (209, 284, "S4"),
    (284, 386, "S5"), (386, 461, "S6"), (461, 500, "S7"), (500, 575, "S8"),
    (575, 648, "S9"), (648, 728, "S10"), (728, 795, "S11"),
]


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError("frame %d out of range 0..%d" % (frame, TOTAL_FRAMES - 1))


# ---------------------------------------------------------------------------
# World placement (run-local coords: x lateral, y forward, z up; rails on z = 0)
# ---------------------------------------------------------------------------
LX, LY, LZ = -20.0, -96.0, 2.4       # launch run origin: straight, level, along +Y
LAUNCH_LEN = 112.0
STATOR_S0, STATOR_S1, STATOR_PITCH = 2.0, 92.0, 0.62
STATOR_N = int(round((STATOR_S1 - STATOR_S0) / STATOR_PITCH))
NGROUP = 8
GAP_TOP = -0.2175                    # stator pole-cap top (run-local z)
BAR_BOT = -0.1775                    # train magnet-bar tile bottom (car-local = run-local)
GANTRY_S = 11.2
TRAIN_START_S = 8.0

XRAY_X, XRAY_Y, XRAY_Z = 200.0, 0.0, 30.0
XRAY_MAG_S0, XRAY_MAG_S1 = 4.0, 25.2
XRAY_PITCH = C.MAG_PITCH
XRAY_NBLK = int(round((XRAY_MAG_S1 - XRAY_MAG_S0) / XRAY_PITCH))

SPLIT_X, SPLIT_Y, SPLIT_Z = 400.0, 0.0, 20.0
SPLIT_PANEL_LEN = 3.3

GREEN_F = 1        # S1: signal snaps red -> green (frame 0 red, frames >= 1 green)
LAUNCH_F = 2       # S1: train release
CUT_F = 466        # S7: power dies (5 frames into the shot)
LOOP_F = 728       # S11 starts (match-cut to the opening gantry frame)
S10_F = 648        # S10 split-payoff stage starts (B9 window opens)
S9_F = 575         # S9 x-ray drag shot starts


# ---------------------------------------------------------------------------
# Launch train (arc length s of the hero car centre along the launch run)
# ---------------------------------------------------------------------------
S1_ACC = 21.0      # m/s^2 cinematic launch acceleration


def train_s(frame):
    """Hero car centre s on the launch run, pure function of frame."""
    if frame < 29:                                   # S1 launch
        f = max(0, frame - LAUNCH_F)
        t = f / float(FPS)
        return TRAIN_START_S + 0.5 * S1_ACC * t * t
    if frame < 125:                                  # S2 reset: paused
        return TRAIN_START_S
    if frame < 209:                                  # S3 wave: easing forward
        u = (frame - 125) / 84.0
        return TRAIN_START_S + 12.0 * (u ** 1.8)
    if frame < 284:                                  # S4 gap macro: slow creep
        u = (frame - 209) / 75.0
        return 20.0 + 2.4 * u
    if frame < 386:                                  # S5 sensors: 0 -> 80 km/h
        u = (frame - 284) / 102.0
        return 22.4 + 33.0 * (u ** 1.9)
    if frame < 461:                                  # S6 payoff 1: high speed
        u = (frame - 386) / 75.0
        return 55.4 + 30.0 * u
    if frame < 500:                                  # S7 power cut: keeps rolling
        u = min(1.0, (frame - 461) / 39.0)
        return 85.4 + 8.0 * u
    if frame >= LOOP_F:                              # S11 loop: back on the start line
        return TRAIN_START_S
    return 93.4


def train_speed(frame):
    return (train_s(frame + 1) - train_s(frame - 1)) * 0.5 * FPS if frame > 0 else 0.0


# ---------------------------------------------------------------------------
# Stator wave (LSM "track switches on")
# ---------------------------------------------------------------------------
def wave_crest_s(frame):
    """Arc length of the travelling wave crest (stators behind it are lit)."""
    if frame < 125 or frame >= CUT_F:
        return -1e9
    if frame < 209:                                  # S3: starts at the nose, zips ahead
        u = (frame - 125) / 84.0
        return 11.0 + 27.0 * u
    s = train_s(frame)
    if frame < 284:                                  # S4: crest sits under the magnet bar
        return s + 1.6
    if frame < 386:                                  # S5: band runs a little further ahead (POV sees it come at the nose)
        return s + 5.4
    return s - 4.6                                   # S6/S7: trailing wake just behind the tail


def stator_level(frame, s_i):
    """Emission envelope 0..1 for a stator at arc length s_i."""
    if frame < 125 or frame >= CUT_F:
        return 0.0
    crest = wave_crest_s(frame)
    x = crest - s_i
    if x <= 0.0:
        return 0.0
    if frame < 209:
        tail = 9.0
    elif frame < 284:
        tail = 4.2                                    # S4: a few lit pads under the bar
    elif frame < 386:
        tail = 6.0
    elif frame < 461:
        tail = lerp(7.0, 3.0, (frame - 386) / 75.0)   # S6: wake shrinks block by block
    else:
        tail = 3.0                                    # S7: wake stays lit until the cut
    lvl = (1.0 - math.exp(-x / 0.7)) * math.exp(-x / tail)
    lvl *= 0.92 + 0.08 * math.sin(frame * 2.1 + s_i * 3.3)
    return max(0.0, min(1.0, lvl))


def power_level(frame):
    """1 while the power is on, 0 after the S7 cut (one beat, no fade), back on for the loop."""
    return 1.0 if (frame < CUT_F or frame >= LOOP_F) else 0.0


def signal_state(frame):
    """'red' | 'amber' | 'green' for the start-light gantry.

    S1: red on frame 0, amber on frame 1, green from LAUNCH_F on.  S11 holds green (the
    opening frame of the loop) and re-arms to red in its last frames so the loop seam
    "snaps" green again on frame 0."""
    if frame >= LOOP_F:
        return "red" if frame >= TOTAL_FRAMES - 5 else "green"
    if frame < GREEN_F:
        return "red"
    if frame < LAUNCH_F:
        return "amber"
    return "green"


def exposure_for(frame):
    """View exposure (stops): S7 dims after the power cut; S8/S9 x-ray is its own dark set."""
    if frame >= CUT_F and frame < 500:
        return -1.35 * min(1.0, (frame - CUT_F + 1) / 3.0)
    return 0.0


def sun_energy_for(frame):
    if 500 <= frame < S10_F:
        return 0.22
    return 1.0


def sky_strength_for(frame):
    """Multiplier on the golden-hour world (1 = normal, x-ray shots go dark)."""
    if 500 <= frame < S10_F:
        return 0.10
    if S10_F <= frame < LOOP_F:
        return 0.28
    return 1.0


# ---------------------------------------------------------------------------
# HUD speed (km/h primary, mph secondary) - driven in compose_frames.py
# ---------------------------------------------------------------------------
HUD_LOCK_F = 371    # S5: 80 km/h locks on "two seconds"


def hud_kmh(frame):
    """0..80 during S5 (locks at HUD_LOCK_F), 80..20 during S9; None when hidden."""
    if 284 <= frame < 386:
        k = clamp((frame - 284) / float(HUD_LOCK_F - 284))
        return 80.0 * (k ** 1.15)
    if S9_F <= frame < S10_F:
        u = (frame - S9_F) / float(S10_F - S9_F)
        return 80.0 - 60.0 * smootherstep(0.02, 0.94, u)
    return None


def hud_mph(kmh):
    return kmh * 0.621371


# ---------------------------------------------------------------------------
# Brake x-ray set (S8/S9): fin arc-length position along the permanent magnet rows
# ---------------------------------------------------------------------------
def _ease_u(u, p):
    a = 0.06 ** p
    return ((u + 0.06) ** p - a) / ((1.06 ** p) - a)


def fin_x(frame):
    if frame < 500:
        return XRAY_MAG_S0 + 0.8
    if frame < 575:                                  # S8: glides in fast, already easing
        u = (frame - 500) / 75.0
        return 4.8 + 13.5 * _ease_u(u, 0.62)
    u = min(1.0, (frame - S9_F) / float(S10_F - S9_F))
    return 18.3 + 4.6 * (1.0 - (1.0 - u) ** 1.9)


def fin_speed(frame):
    return abs(fin_x(frame + 1) - fin_x(frame - 1)) * 0.5 * FPS


def drag_level(frame):
    """S9 drag-arc brightness: full at speed, fading as the fin slows."""
    if frame < S9_F or frame >= S10_F:
        return 0.0
    return clamp(fin_speed(frame) / 5.5, 0.0, 1.0) ** 0.8


# ---------------------------------------------------------------------------
# Split payoff stage (S10)
# ---------------------------------------------------------------------------
def split_u(frame):
    return clamp((frame - S10_F) / float(LOOP_F - S10_F))


def split_fin_s(frame):
    """Fin position along the right panel's magnet rows (0.45 .. 2.75)."""
    u = split_u(frame)
    return 0.45 + 2.30 * u


def split_chase(frame, i, n=5):
    """Left panel: stators flash in a fast chase (power is on)."""
    f = frame - S10_F
    ph = (f / 4.4 - i * 0.85) % n
    return max(0.0, 1.0 - ph / 2.6) ** 1.2


# ---------------------------------------------------------------------------
# Riders: (lean, arm_raise, head_nod) targets per shot
# ---------------------------------------------------------------------------
def rider_pose(frame):
    if frame < 29:                                   # S1 launch
        if frame <= LAUNCH_F:
            return 0.05, 0.05, 0.0
        w = smootherstep(LAUNCH_F, LAUNCH_F + 7, frame)
        return lerp(0.05, -0.10, w), lerp(0.05, 0.92, w), lerp(0.0, 0.10, w)
    if frame < 125:                                  # S2 paused -> hands up, enjoying
        w = smootherstep(60, 112, frame)
        return lerp(0.06, 0.12, w), lerp(0.70, 0.55, w), lerp(0.02, 0.06, w)
    if frame < 209:                                  # S3 wave: leaning forward watching
        w = smootherstep(125, 208, frame)
        return lerp(0.14, 0.24, w), lerp(0.55, 0.35, w), lerp(0.06, 0.12, w)
    if frame < 284:                                  # S4 gap
        return 0.26, 0.30, 0.14
    if frame < 386:                                  # S5 speed
        w = smootherstep(284, 385, frame)
        return lerp(0.26, 0.30, w), lerp(0.35, 0.78, w), lerp(0.12, 0.06, w)
    if frame < 461:                                  # S6 payoff 1
        w = smootherstep(386, 460, frame)
        return lerp(0.30, 0.24, w), lerp(0.80, 0.92, w), lerp(0.06, 0.02, w)
    if frame < 500:                                  # S7 power cut: panic
        if frame < CUT_F:
            return 0.24, 0.90, 0.02
        k = (frame - CUT_F) / 34.0
        wob = 0.06 * math.sin((frame - CUT_F) * 0.85)
        return -0.14 - 0.04 * k, 0.96, -0.16 + wob
    if frame < LOOP_F:                               # x-ray / split: off-camera
        return 0.10, 0.60, 0.02
    # S11 loop: frame 794 must equal frame 0 pose
    if frame >= TOTAL_FRAMES - 8:
        return 0.05, 0.05, 0.0
    return 0.10, 0.30, 0.03


def is_loop_frame(frame):
    """S11: the tail of the shot holds the exact opening S1 state for a clean loop."""
    return frame >= LOOP_F
