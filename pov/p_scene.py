"""Assemble the falling-POV scene and apply per-frame state (pure function of frame).

    p_scene.build_all(...)   -> build every set, world, sun, camera, render settings
    p_scene.apply_frame(f)   -> shot visibility, camera, world, sun, object animation
"""
import math

import bpy
from mathutils import Vector, Quaternion

import p_common as C
import p_core as K
from p_core import S
import p_worlds as W1
import p_worlds2 as W2

R = C.PLANET_R
D2R = math.pi / 180.0

SET_COLL = {"S1": "set_roof", "S2": "set_clouds", "S3": "set_planet", "S4": "set_planet",
            "S5": "set_orbit", "S6": "set_orbit", "S7": "set_moon", "S8": "set_moon"}


# =========================================================================== build
def build_all(samples=16, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S["objs"] = {}
    S["mats"] = {}
    S["imgs"] = {}
    S["colls"] = {}
    sc = bpy.context.scene
    S["scene"] = sc
    sc.render.fps = C.FPS
    sc.frame_start = 0
    sc.frame_end = C.TOTAL_FRAMES - 1

    K.generate_images()
    W1.build_roof()
    W1.build_clouds()
    W2.build_planet()
    W2.build_orbit()
    W2.build_moon()
    # deterministic base orientations for the rotating globes
    for key in ("planet", "orbit"):
        S[key]["earth"].rotation_mode = "XYZ"
        S[key]["clouds"].rotation_mode = "XYZ"
    S["moon"]["earth"].rotation_mode = "XYZ"
    S["moon"]["moon"].rotation_mode = "XYZ"

    K.build_world()
    K.build_lights()
    K.build_camera()
    W1.build_pov_body()
    K.setup_render(samples=samples, percent=percent, gpu=gpu, denoise=denoise,
                   exposure=exposure, threads=threads)
    return S


# =========================================================================== S1 rooftop
def apply_s1(frame, f0, f1):
    X = C.SET_X["roof"]
    t = frame / float(C.FPS)
    pose = C.s1_pose(frame)
    fov = C.lens_for("S1", frame, f0, f1)
    lean, plunge = pose["lean"], pose["plunge"]

    camx = X + C.lerp(-0.09, 0.05, C.smoothstep(0.0, 0.65, lean)) + 0.012 * math.sin(t * 1.7)
    pos = Vector((camx, pose["y"], pose["z"]))
    tilt = (pose["tilt"] + 0.3 * math.sin(t * 3.1)) * D2R
    yaw = -0.035 * math.sin(t * 1.3 + 0.4) + 0.03 * lean
    dirv = Vector((math.sin(yaw) * math.cos(tilt), -math.cos(yaw) * math.cos(tilt), -math.sin(tilt)))
    K.set_camera(pos, pos + dirv * 10.0, fov, pose["roll"])

    K.set_world((0.40, 0.46, 0.62), (0.95, 0.84, 0.70), 0.95, stars=0.0)
    K.set_sun((-0.50, -0.42, 0.74), 10.5, (1.0, 0.70, 0.42), 1.3)

    # ---- trainer toe nudges the pebble over the lip
    nudge = C.smoothstep(5.0, 12.0, frame) - C.smoothstep(15.0, 27.0, frame)
    S["r_foot"].location = (0.0, -0.055 * nudge, 0.014 * nudge)
    S["r_foot"].rotation_euler = (0.0, 0.0, 0.0)

    peb = S["r_pebble"]
    if frame < C.S1_PEBBLE_F:
        slide = C.smoothstep(9.0, 14.0, frame)
        peb.location = (X - 0.035, 0.032 - 0.034 * slide, 0.268)
        peb.rotation_euler = (0.0, 0.0, 0.3 * slide)
    else:
        dt = (frame - C.S1_PEBBLE_F) / float(C.FPS)
        peb.location = (X - 0.035 - 0.25 * dt, -0.002 - 0.95 * dt, 0.268 - 4.905 * dt * dt)
        peb.rotation_euler = (dt * 15.0, dt * 9.0, 0.3 + dt * 11.0)

    # ---- pigeon bursts past the lens
    P = S["r_pigeon"]
    pg = P["root"]
    home = Vector((X - 0.60, 0.24, 0.275))
    u = C.clamp((frame - 4.0) / 20.0)
    e = 1.0 - (1.0 - u) ** 2.4
    pg.location = home + Vector((1.15 * e, 0.70 * e, 1.15 * e)) + Vector((0.02 * math.sin(t * 9.0) * e, 0.0, 0.03 * math.sin(t * 7.0) * e))
    pg.rotation_euler = (-52.0 * D2R * e, 0.0, -38.0 * D2R * e)
    flapbase = C.lerp(-1.15, 0.12 + 0.95 * math.sin(frame * 1.95), C.smoothstep(0.0, 0.10, u))
    for pv, sgn in P["wings"]:
        pv.rotation_euler = (0.0, -sgn * flapbase, 0.0)

    # ---- gloved hand slides onto the coping and grips
    H = S["r_hand"]
    hand = H["root"]
    park = Vector(S["r_hand_park"])
    k = 1.0 - (1.0 - C.smoothstep(18.0, 36.0, frame)) ** 3
    hand.location = park * (1.0 - k)
    grip = C.smoothstep(34.0, 44.0, frame)
    curl = 0.30 * grip + 0.055 * math.sin(t * 5.2) * grip + 0.10 * plunge
    H["fingers"].rotation_euler = (curl, 0.0, 0.0)
    flut = (0.25 + 0.9 * plunge) * (0.5 + 0.5 * math.sin(t * 11.0))
    H["band"].scale = (1.0 + 0.05 * flut, 1.0 + 0.05 * flut, 1.0 + 0.9 * flut)

    return {"shot": "S1", "t": t, "fov": fov, "black": frame >= C.S1_BLACK_F}


# =========================================================================== POV body (S2-S4)
def _mix(a, b, k):
    return a + (b - a) * k


def apply_body(frame, shot, f0, f1):
    """Pose the camera-attached arms.
    S2: out-of-control tumble at the start (hands grab at the air), then the arms fight out
        into the skydiver arch and lock in.
    S3: locked arch, hands spread in the thinning air, wind tremble; the arms are pushed back.
    S4: the air is gone - the tremble dies and the arms slowly float up and out of frame."""
    B = S.get("pov_body")
    if not B:
        return
    t = frame / float(C.FPS)
    u = C.beat_u(frame, f0, f1)
    for side, sg in (("L", 1.0), ("R", -1.0)):
        arm = B[side]["root"]
        if shot == "S2":
            tumble = 1.0 - C.smoothstep(0.26, 0.60, u)
            ph = 0.0 if side == "L" else 2.3
            # arch: arms wide, palms down, fingers forward-out
            ax, ay, az = 0.205 * sg, -0.320, -0.580
            arx, ary, arz = 0.26, 0.55 * sg, 0.58 * sg
            # flail: hands clawing toward the frame, fingers up, shaking
            fxp = -0.105 * sg + 0.045 * sg * math.sin(t * 6.6 + ph)
            fyp = -0.235 + 0.050 * math.sin(t * 8.1 + 1.1 + ph)
            fzp = -0.505 + 0.030 * math.sin(t * 7.3 + ph)
            frx = 0.62 + 0.34 * math.sin(t * 7.1 + ph)
            fry = -0.18 * sg + 0.30 * sg * math.sin(t * 5.6 + 0.7 + ph)
            frz = 0.18 * math.sin(t * 6.2 + ph)
            k = 1.0 - tumble
            loc = (_mix(fxp, ax, k), _mix(fyp, ay, k), _mix(fzp, az, k))
            rot = (_mix(frx, arx, k), _mix(fry, ary, k), _mix(frz, arz, k))
            if tumble > 0.01:
                rot = (rot[0] + 0.05 * tumble * math.sin(t * 17.0 + ph), rot[1], rot[2])
        elif shot == "S3":
            back = C.smoothstep(0.0, 1.0, u)
            tr = 1.0 - 0.45 * back
            x = (0.215 + 0.020 * back) * sg + 0.010 * sg * tr * math.sin(t * 10.6 + (0.0 if side == "L" else 1.4))
            y = -0.318 + 0.010 * tr * math.sin(t * 12.9 + (0.5 if side == "L" else 2.0))
            z = _mix(-0.575, -0.680, back)
            loc = (x, y, z)
            rot = (0.26 + 0.055 * tr * math.sin(t * 14.8 + (0.0 if side == "L" else 1.0)),
                   0.58 * sg + 0.05 * back * sg * math.sin(t * 9.3 + 0.4),
                   0.60 * sg + 0.07 * tr * math.sin(t * 11.7 + (0.9 if side == "L" else 2.4)))
        else:  # S4: vacuum float
            fl = C.smoothstep(0.05, 0.62, u)
            e = fl * fl * (3.0 - 2.0 * fl)
            x = (0.235 + 0.075 * e) * sg
            y = _mix(-0.328, 0.150, e) + 0.018 * e * math.sin(t * 1.9 + (0.0 if side == "L" else 1.3))
            z = _mix(-0.680, -0.640, e)
            loc = (x, y, z)
            rot = (_mix(0.26, 0.78, e), _mix(0.63 * sg, 0.30 * sg, e), _mix(0.60 * sg, 0.12 * sg, e))
        arm.location = loc
        arm.rotation_euler = rot


# =========================================================================== S2 clouds
def apply_s2(frame, f0, f1):
    X = C.SET_X["clouds"]
    t = frame / float(C.FPS)
    pose = C.s2_pose(frame)
    fov = C.lens_for("S2", frame, f0, f1)
    yaw, pit = C.sway(frame, 1.3, 1.4)
    pos = Vector((X + pose["x"], pose["y"], pose["z"]))
    tilt = (pose["tilt"] + 0.55 * pit) * D2R
    ya = yaw * D2R
    dirv = Vector((math.sin(ya) * math.cos(tilt), -math.cos(ya) * math.cos(tilt), -math.sin(tilt)))
    K.set_camera(pos, pos + dirv * 60.0, fov, pose["roll"] + 0.5 * yaw)

    K.set_world((0.10, 0.30, 0.80), (0.42, 0.64, 0.95), 0.9, stars=0.0)
    K.set_sun((-0.42, -0.50, 0.76), 4.8, (1.0, 0.82, 0.62), 1.4)

    for ob in S["clouds"]["puffs"]:
        d = pos - ob.location
        if d.length > 1e-4:
            ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    apply_body(frame, "S2", f0, f1)
    return {"shot": "S2", "t": t, "fov": fov}


# =========================================================================== S3/S4 planet limb
def _planet_cam(frame, f0, f1, alt, phi, limb_rel, roll):
    P = S["planet"]
    Cc = P["C"]
    fov = C.lens_for("S3" if f0 == 216 else "S4", frame, f0, f1)
    alpha = math.asin(R / (R + alt)) / D2R
    pitch = (alpha + limb_rel) * D2R
    up = Vector((math.sin(phi), -math.cos(phi), 0.0))
    fwd = Vector((math.cos(phi), math.sin(phi), 0.0))
    pos = Cc + up * (R + alt)
    dirv = fwd * math.cos(pitch) - up * math.sin(pitch)
    yaw, pit = C.sway(frame, 0.35, 2.2)
    side = up.cross(fwd)
    dirv = (dirv + side * (yaw * D2R * 0.5) + up * (pit * D2R * 0.4)).normalized()
    K.set_camera(pos, pos + dirv * 200.0, fov, roll)
    return fov, pos, dirv


def _place_sun_sphere(sun_dir, dist=5200.0):
    P = S["planet"]
    base = P["C"] + Vector(sun_dir).normalized() * dist
    P["sun"].location = base
    P["halo"].location = base


def apply_s34(frame, f0, f1, shot):
    P = S["planet"]
    u = C.beat_u(frame, f0, f1)
    t = frame / float(C.FPS)
    # globe spin (continuous across the S3/S4 cut)
    spin = 0.22 + 0.42 * (frame - 216) / 225.0
    for key in ("earth", "clouds"):
        P[key].rotation_euler = (0.0, 0.0, spin)

    if shot == "S3":
        alt = C.lerp(72.0, 36.0, C.smootherstep(0.0, 1.0, u))
        phi = C.lerp(-0.62, 0.42, C.smootherstep(0.0, 1.0, u))
        limb_rel = C.lerp(-15.0, -20.0, C.smoothstep(0.0, 1.0, u))
        roll = 3.2 * math.sin(u * 2.4) + 1.6 + 1.6 * math.sin(t * 8.3) * (1.0 - 0.5 * u)
        fov, pos, dirv = _planet_cam(frame, f0, f1, alt, phi, limb_rel, roll)
        K.set_world((0.010, 0.028, 0.11), (0.11, 0.27, 0.68), 1.0, stars=0.35, star_bright=2.4)
        sd = (0.58, -0.20, 0.79)
        K.set_sun(sd, 4.2, (1.0, 0.94, 0.84), 1.2)
        _place_sun_sphere(sd)
    else:
        alt = C.lerp(150.0, 98.0, 1.0 - (1.0 - u) ** 2.4)
        phi = C.lerp(-0.34, 0.58, 1.0 - (1.0 - u) ** 2.6)
        limb_rel = C.lerp(-13.0, -23.0, C.smoothstep(0.0, 0.85, u))
        roll = -2.4 * math.sin(u * 1.9) + 1.0 + 2.2 * (1.0 - C.smoothstep(0.0, 0.38, u)) * math.sin(t * 9.7)
        fov, pos, dirv = _planet_cam(frame, f0, f1, alt, phi, limb_rel, roll)
        K.set_world((0.002, 0.004, 0.018), (0.012, 0.030, 0.10), 1.0, stars=0.95, star_bright=5.5)
        sd = (0.62, -0.18, 0.76)
        K.set_sun(sd, 4.4, (1.0, 0.95, 0.88), 1.0)
        _place_sun_sphere(sd)
    apply_body(frame, shot, f0, f1)
    return {"shot": shot, "t": t, "fov": fov}


# =========================================================================== S5/S6 orbit
# The owner's steer: these beats must feel like the NEXT, BIGGER FALLS (no air, nothing
# to stop you), with the orbit path only resolving at the end of each beat.  So the
# camera is first-person throughout: it dives at the planet, pulls out skating over a
# gold path that shoots out ahead of it, and (S6) falls again, flips over to show the
# sideways motion, then pulls back to reveal the path wrapping all the way around Earth.
def _show_arrow(arrow, vis):
    """Hide/show an arrow root AND its shaft/head children (hiding a parent empty does not hide children)."""
    for ob in arrow:
        ob.hide_render = not vis


def _orbit_env():
    K.set_world((0.002, 0.004, 0.016), (0.010, 0.022, 0.070), 1.0, stars=1.0, star_bright=6.0)
    sd = (0.48, -0.52, 0.71)
    K.set_sun(sd, 4.2, (1.0, 0.96, 0.90), 1.0)
    return sd


def _ring_cam(a, r_abs, theta_deg, roll, fov, yaw_deg=0.0, pitch_deg=0.0):
    """First-person camera at azimuth a on the orbit ring, radius r_abs from the planet
    centre.  The view axis is tilted theta_deg off nadir toward the direction of travel:
    theta 12 = looking down at the whole planet from far above, theta 55 = diving with the
    surface filling the frame, theta 70-78 = level, limb as the horizon.  'Ahead' (travel)
    is up the frame, so the ground streams down toward the lens."""
    O = S["orbit"]
    Cc = O["C"]
    out = W2.orbit_out(a)
    tan = W2.orbit_tangent(a)
    pos = Cc + out * r_abs
    th = math.radians(theta_deg + pitch_deg)
    fwd = (-out * math.cos(th) + tan * math.sin(th))
    if yaw_deg:
        ya = math.radians(yaw_deg)
        fwd = fwd * math.cos(ya) + out.cross(tan) * math.sin(ya)
    fwd.normalize()
    up_des = out * math.sin(th) + tan * math.cos(th)
    K.set_camera_basis(pos, fwd, up_des, roll, fov)
    return pos, out, tan


def _set_trail(a_head, trail_r=1.25, glow_r=2.6):
    O = S["orbit"]
    k = C.clamp((O["A0"] - a_head) / (O["A0"] - O["A1"]))
    K.set_curve_reveal(O["trail"], k)
    K.set_curve_reveal(O["glow"], k)
    O["trail"].data.bevel_depth = trail_r
    O["glow"].data.bevel_depth = glow_r
    return k


S5_FALL_U = 0.66                 # dive ends, the path pulls you out
S5_A = (0.36, -0.34)             # camera azimuth: start -> end
S5_R = (2600.0, 716.0)           # radius from the planet centre: far above -> over the ring
S6_A = (-0.34, -1.16)


def _orbit_overview(a, r_abs, psi_deg, spin_deg=0.0):
    """Diagram-free 3D overview: camera lifted psi_deg above the orbit plane, looking
    down at the planet (so the gold ring reads as an ellipse around it).  Returns the
    position, forward and up vectors in world space."""
    O = S["orbit"]
    Cc = O["C"]
    out = W2.orbit_out(a)
    N = W2.ORB_N
    ps = math.radians(psi_deg)
    pos = Cc + (out * math.cos(ps) + N * math.sin(ps)) * r_abs
    fwd = (Cc - pos).normalized()
    up_des = (-out * math.sin(ps) + N * math.cos(ps)).normalized()
    if spin_deg:
        up_des = Quaternion(fwd, math.radians(spin_deg)) @ up_des
    return pos, fwd, up_des


def _pov_vectors(a, r_abs, theta_deg, yaw_deg=0.0, pitch_deg=0.0):
    O = S["orbit"]
    Cc = O["C"]
    out = W2.orbit_out(a)
    tan = W2.orbit_tangent(a)
    pos = Cc + out * r_abs
    th = math.radians(theta_deg + pitch_deg)
    fwd = (-out * math.cos(th) + tan * math.sin(th))
    if yaw_deg:
        ya = math.radians(yaw_deg)
        fwd = fwd * math.cos(ya) + out.cross(tan) * math.sin(ya)
    fwd.normalize()
    up_des = out * math.sin(th) + tan * math.cos(th)
    return pos, fwd, up_des


def _set_ring(vis, hi=0.0):
    """Show the full orbit ring; hi 0..1 swaps to the brighter material and thickens it."""
    O = S["orbit"]
    O["ring"].hide_render = not vis
    if vis:
        O["ring"].data.bevel_depth = 0.55 + 1.0 * hi
        mat = O["ring_hi"] if hi > 0.5 else O["ring_lo"]
        if O["ring"].data.materials[0] != mat:
            O["ring"].data.materials[0] = mat


def apply_s5(frame, f0, f1, u):
    O = S["orbit"]
    t = frame / float(C.FPS)
    fl = C.clamp(u / S5_FALL_U)                      # 0..1 across the dive
    kc = C.smoothstep(S5_FALL_U, 1.0, u)             # pull-out
    # free fall: distance fallen grows with the square of time, so the planet swells slowly
    # and then rushes up into the frame
    r_abs = S5_R[1] + (S5_R[0] - S5_R[1]) * (1.0 - fl ** 2.0) + 44.0 * kc
    a = S5_A[0] + (S5_A[1] - S5_A[0]) * (0.30 * fl ** 1.5 + 0.70 * C.smoothstep(0.45, 1.0, u))
    theta = C.lerp(12.0, 54.0, fl ** 1.2) + 2.0 * kc
    fov = C.lens_for("S5", frame, f0, f1)
    yaw, pit = C.sway(frame, 0.5, 0.9)
    # speed shake builds with the fall and eases off as the dive flares out into the path
    sh = (fl ** 2) * (1.0 - 0.6 * kc)
    roll = 2.0 * math.sin(u * 4.2 + 0.3) * (1.0 - 0.45 * kc) + 1.1 * yaw + 1.5 * sh * math.sin(t * 31.0)
    yaw_off = C.lerp(2.0, 15.0, C.smoothstep(0.30, 0.80, u))   # trail slides off to one side
    pos, fwd, up_des = _pov_vectors(a, r_abs, theta, yaw_off + 1.6 * yaw + 2.6 * sh * math.sin(t * 23.0 + 0.4),
                                    0.7 * pit + 2.0 * sh * math.sin(t * 27.0))
    # the gold path shoots out ahead of you as the dive bends into an orbit
    span = C.lerp(0.0, 1.95, C.smoothstep(0.50, 1.0, u))
    _set_trail(a - span, trail_r=0.95, glow_r=1.5 + 0.5 * kc)
    if kc > 0.0:
        # ease up and back above the orbit plane so the path ahead reads as a curve
        # sweeping around the planet instead of a line seen end-on
        p_o, f_o, u_o = _orbit_overview(a - span + 0.42, 1560.0, 33.0, 6.0 * kc)
        pos = pos.lerp(p_o, kc)
        fwd = fwd.lerp(f_o, kc).normalized()
        up_des = up_des.lerp(u_o, kc)
    K.set_camera_basis(pos, fwd, up_des, roll, fov + 0.5 * pit)
    O["marker"].hide_render = True
    O["halo"].hide_render = True
    _show_arrow(O["fwd"], False)
    _show_arrow(O["grav"], False)
    _set_ring(u >= 0.70, 0.0)
    O["earth"].rotation_euler = (0.0, 0.0, 0.95 + 0.030 * (frame - 441) / 30.0)
    O["clouds"].rotation_euler = (0.0, 0.0, 0.95 + 0.034 * (frame - 441) / 30.0)
    _orbit_env()
    return {"shot": "S5", "t": t, "fov": fov}


# S6 timeline (u): 0-0.30 still falling (tip back into the dive); 0.24-0.72 the sideways
# bank (ground slides across the frame, green 'sideways' + orange 'falling' arrows on the
# path ahead of you); 0.62-1.0 pull-out, rising above the orbit plane so the gold path
# reads as a ring wrapped around the Earth.
def apply_s6(frame, f0, f1, u):
    O = S["orbit"]
    t = frame / float(C.FPS)
    O["earth"].rotation_euler = (0.0, 0.0, 0.95 + 0.030 * (frame - 441) / 30.0)
    O["clouds"].rotation_euler = (0.0, 0.0, 0.95 + 0.034 * (frame - 441) / 30.0)

    # azimuth: skimming forward, sprinting through the bank, easing in the pull-out
    a = S6_A[0] + (S6_A[1] - S6_A[0]) * (0.22 * u + 0.48 * C.smoothstep(0.22, 0.72, u)
                                         + 0.30 * C.smoothstep(0.62, 1.0, u))
    kd = C.smoothstep(0.0, 0.30, u)                 # tip back into the dive
    kb = C.smoothstep(0.24, 0.72, u)                # bank over (sideways)
    kp = C.smoothstep(0.62, 1.0, u)                 # pull out and up (overview)
    fov = C.lens_for("S6", frame, f0, f1)
    yaw, pit = C.sway(frame, 0.4, 0.6)
    roll = C.lerp(-52.0 * kb, 0.0, kp) + 1.4 * yaw + 2.5 * kd * (1.0 - kb) * math.sin(t * 29.0)

    # POV pose (in-plane, skating over the path)
    r_pov = 760.0 - 46.0 * kd * (1.0 - 0.35 * kb) + 26.0 * kb
    th_pov = 57.0 - 22.0 * kd + 14.0 * kb
    yaw_pov = 15.0 * (1.0 - kb) - 9.0 * kb + 3.0 * kb * (1.0 - kp) * math.sin(t * 19.0 + 0.7)
    p0, f0v, u0 = _pov_vectors(a, r_pov, th_pov, yaw_pov + 1.2 * yaw, 0.6 * pit)
    # overview pose (lifted above the orbit plane, looking back at the planet so the whole
    # gold trail and the dim ring wrap around it)
    p1, f1v, u1 = _orbit_overview(a + 1.05, 1780.0, 40.0, 0.0)
    pos = p0.lerp(p1, kp)
    fwd = f0v.lerp(f1v, kp).normalized()
    up_des = u0.lerp(u1, kp)
    K.set_camera_basis(pos, fwd, up_des, roll, fov + 0.5 * pit)

    # gold path keeps filling in ahead of you, wrapping around the planet
    span = C.lerp(1.95, 2.7, C.smoothstep(0.30, 1.0, u))
    _set_trail(a - span, trail_r=0.95, glow_r=2.0)
    # the two motions are drawn on the path just ahead of you: green along the path
    # (sideways) and orange straight down at the planet (falling)
    O["marker"].hide_render = True
    O["halo"].hide_render = True
    a_h = a - 0.52
    mp = W2.orbit_point(O["C"], W2.ORBIT_R, a_h)
    grow = C.smoothstep(0.26, 0.46, u) * (1.0 - C.smoothstep(0.66, 0.86, u))
    vis = grow > 0.01
    _show_arrow(O["fwd"], vis)
    _show_arrow(O["grav"], vis)
    if vis:
        tan = W2.orbit_tangent(a_h)
        inward = -W2.orbit_out(a_h)
        fl = max(8.0, 120.0 * grow)
        K.set_arrow(O["fwd"][0], mp, mp + tan * fl)
        gl = max(6.0, 62.0 * grow)
        K.set_arrow(O["grav"][0], mp, mp + inward * gl)
    # the full ring completes the picture in the overview
    _set_ring(u >= 0.80, C.smoothstep(0.84, 1.0, u))
    _orbit_env()
    return {"shot": "S6", "t": t, "fov": fov}


# =========================================================================== S7/S8 Moon distance
def apply_s78(frame, f0, f1, shot):
    M = S["moon"]
    E, Mo = M["E"], M["M"]
    X = C.SET_X["moon"]
    t = frame / float(C.FPS)
    M["earth"].rotation_euler = (0.0, 0.0, 0.4 + 0.02 * (frame - 705) / 30.0)
    M["moon"].rotation_euler = (0.0, 0.0, 0.55 + 0.03 * (frame - 705) / 30.0)
    M["moon"].hide_render = False

    # S7 opens tight on the Earth and yanks back to the diagram framing (which is also
    # S8's camera, so the cut between them is seamless); S8 eases in a little further.
    u = C.beat_u(frame, f0, f1)
    n = len(M["dashes"])
    u_dir, v_dir = M["dash_u"], M["dash_v"]

    if shot == "S7":
        fov = C.lens_for("S7", frame, f0, f1)
        kb = C.ease_out(C.clamp(u / 0.55)) if hasattr(C, "ease_out") else (1.0 - (1.0 - C.clamp(u / 0.55)) ** 2.2)
        dist = C.lerp(27.0, 120.0, kb)
        swayx = 16.0 * (1.0 - kb)
        cam_pos = Vector((X + 3.0 * swayx, -dist, 2.0 * swayx))
        tgt = Vector((X, 0.0, 0.0))
        K.set_camera(cam_pos, tgt, fov, C.lerp(-9.0, 0.0, kb))
        # Moon slides in from the upper right, easing to rest
        slide = 1.0 - C.smoothstep(0.0, 0.46, u)
        e_in = slide * slide
        M["moon"].location = Mo + Vector((14.0 * e_in, 0.0, 16.0 * e_in))
        # dashed orbit ring draws outward from the Moon on both sides
        kr = C.smoothstep(0.24, 0.86, u)
        a_moon = math.atan2((Mo - E).dot(v_dir), (Mo - E).dot(u_dir))
        half = kr * math.pi * 0.96
        for i, ob in enumerate(M["dashes"]):
            ang = 2.0 * math.pi * (i + 0.5) / n
            da = abs(math.atan2(math.sin(ang - a_moon), math.cos(ang - a_moon)))
            ob.hide_render = not ((da < half) and (da > 0.045))
        for key in ("slow", "orb", "fast"):
            K.set_curve_reveal(M["paths"][key]["ob"], 0.0)
    else:
        fov = 40.0
        dist = 120.0 - 9.0 * C.smoothstep(0.0, 1.0, u)
        cam_pos = Vector((X, -dist, 0.0))
        tgt = Vector((X, 0.0, 0.0))
        K.set_camera(cam_pos, tgt, fov, 0.0)
        M["moon"].location = Mo
        for ob in M["dashes"]:
            ob.hide_render = True
        r_slow = C.smoothstep(0.03, 0.28, u)
        r_orb = C.smoothstep(0.25, 0.58, u)
        r_fast = C.smoothstep(0.48, 0.78, u)
        for key, r in (("slow", r_slow), ("orb", r_orb), ("fast", r_fast)):
            K.set_curve_reveal(M["paths"][key]["ob"], r)

    K.set_world((0.002, 0.004, 0.016), (0.008, 0.018, 0.060), 1.0, stars=1.0, star_bright=6.5)
    K.set_sun((-0.62, -0.42, 0.66), 5.2, (1.0, 0.97, 0.93), 0.9)
    return {"shot": shot, "t": t, "fov": fov}


# =========================================================================== apply
def apply_frame(frame):
    frame = int(frame)
    shot, f0, f1 = C.shot_at(frame)
    active = SET_COLL[shot]
    for name, coll in S["colls"].items():
        if name == "pov_body":
            coll.hide_render = shot not in ("S2", "S3", "S4")
        else:
            coll.hide_render = (name != active)
    if shot == "S1":
        info = apply_s1(frame, f0, f1)
    elif shot == "S2":
        info = apply_s2(frame, f0, f1)
    elif shot in ("S3", "S4"):
        info = apply_s34(frame, f0, f1, shot)
    elif shot == "S5":
        info = apply_s5(frame, f0, f1, C.beat_u(frame, f0, f1))
    elif shot == "S6":
        info = apply_s6(frame, f0, f1, C.beat_u(frame, f0, f1))
    else:
        info = apply_s78(frame, f0, f1, shot)
    info["frame"] = frame
    info["f0"] = f0
    return info