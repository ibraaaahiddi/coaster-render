"""Assemble the falling-POV scene and apply per-frame state (pure function of frame).

    p_scene.build_all(...)   -> build every set, world, sun, camera, render settings
    p_scene.apply_frame(f)   -> shot visibility, camera, world, sun, object animation
"""
import math

import bpy
from mathutils import Vector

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
def _show_arrow(arrow, vis):
    """Hide/show an arrow root AND its shaft/head children (hiding a parent empty does not hide children)."""
    for ob in arrow:
        ob.hide_render = not vis


def _orbit_cam(a_m, back, h, ahead, h2, roll, fov):
    """Orbit POV camera, defined relative to the marker azimuth a_m.
    The camera rides 'back' radians behind the marker and h above the orbit ring,
    aimed ahead of the marker and pulled h2 off the ring, with 'outward' as screen up
    (so the planet sits below the frame like a horizon, and forward is up the screen)."""
    O = S["orbit"]
    Cc = O["C"]
    cam_az = a_m + back
    pos = W2.orbit_point(Cc, W2.ORBIT_R, cam_az) + W2.orbit_out(cam_az) * h
    tgt = W2.orbit_point(Cc, W2.ORBIT_R, a_m - ahead) + W2.orbit_out(a_m - ahead) * h2
    K.set_camera_basis(pos, tgt - pos, W2.orbit_out(cam_az), roll, fov)
    return pos


def apply_s56(frame, f0, f1, shot):
    O = S["orbit"]
    Cc = O["C"]
    t = frame / float(C.FPS)
    O["earth"].rotation_euler = (0.0, 0.0, 0.95 + 0.030 * (frame - 441) / 30.0)
    O["clouds"].rotation_euler = (0.0, 0.0, 0.95 + 0.034 * (frame - 441) / 30.0)

    if shot == "S5":
        u = C.beat_u(frame, f0, f1)
        fov = C.lens_for("S5", frame, f0, f1)
        a_m = C.lerp(0.66, -0.92, C.smoothstep(0.0, 1.0, u))
        back = C.lerp(0.13, 0.085, u)
        h = C.lerp(32.0, 18.0, u)
        ahead = C.lerp(0.34, 0.30, u)
        h2 = C.lerp(-28.0, -20.0, u)
        yaw, pit = C.sway(frame, 0.5, 0.9)
        roll = 4.0 * math.sin(u * 2.6 + 0.3) + 1.2 * yaw
        _orbit_cam(a_m, back, h, ahead, h2, roll, fov + 0.6 * pit)
        # marker rides the orbit; trail follows behind it
        mp = W2.orbit_point(Cc, W2.ORBIT_R, a_m)
        O["marker"].location = mp
        O["halo"].location = mp
        a_head = min(a_m, O["A0"])
        k = (O["A0"] - a_head) / (O["A0"] - O["A1"])
        K.set_curve_reveal(O["trail"], k)
        K.set_curve_reveal(O["glow"], k)
        # trail glow is thin early, fuller as the orbit path builds
        O["glow"].data.bevel_depth = 0.70 + 0.45 * C.smoothstep(0.0, 0.8, u)
        _show_arrow(O["fwd"], False)
        _show_arrow(O["grav"], False)
        K.set_world((0.002, 0.004, 0.016), (0.010, 0.022, 0.070), 1.0, stars=1.0, star_bright=6.0)
        sd = (0.48, -0.52, 0.71)
        K.set_sun(sd, 4.2, (1.0, 0.96, 0.90), 1.0)
        return {"shot": shot, "t": t, "fov": fov}

    # ---- S6: arrows explain the orbit, then resolve into the gold path while the Earth slides
    u = C.beat_u(frame, f0, f1)
    fov = 64.0
    a_m = C.lerp(-0.92, -1.10, C.smoothstep(0.0, 1.0, u))
    kb = C.smoothstep(0.42, 1.0, u)
    back = C.lerp(0.115, 0.30, kb)
    h = C.lerp(36.0, 64.0, kb)
    ahead = C.lerp(0.45, 0.32, kb)
    h2 = C.lerp(-50.0, -20.0, kb)
    yaw, pit = C.sway(frame, 0.4, 0.6)
    roll = C.lerp(-3.0, 2.0, kb) + 1.0 * yaw
    _orbit_cam(a_m, back, h, ahead, h2, roll, fov + 0.5 * pit)
    mp = W2.orbit_point(Cc, W2.ORBIT_R, a_m)
    O["marker"].location = mp
    O["halo"].location = mp
    a_head = min(a_m, O["A0"])
    k = (O["A0"] - a_head) / (O["A0"] - O["A1"])
    # the gold path only lights up once the arrows resolve into it
    k_tr = C.smoothstep(0.46, 0.90, u)
    K.set_curve_reveal(O["trail"], k_tr)
    K.set_curve_reveal(O["glow"], k_tr)
    O["glow"].data.bevel_depth = 1.0

    # arrows: grow in (0.04..0.22), hold, shrink into the path (0.44..0.66)
    grow = C.smoothstep(0.04, 0.22, u) * (1.0 - C.smoothstep(0.44, 0.66, u))
    fwd_vis = grow > 0.01
    tan = W2.orbit_tangent(a_m)          # direction of travel (decreasing a)
    inward = -W2.orbit_out(a_m)
    _show_arrow(O["fwd"], fwd_vis)
    _show_arrow(O["grav"], fwd_vis)
    if fwd_vis:
        fl = max(8.0, 100.0 * grow)
        K.set_arrow(O["fwd"][0], mp, mp + tan * fl)
        gl = max(6.0, 46.0 * grow)
        K.set_arrow(O["grav"][0], mp, mp + inward * gl)
    K.set_world((0.002, 0.004, 0.016), (0.010, 0.022, 0.070), 1.0, stars=1.0, star_bright=6.0)
    sd = (0.48, -0.52, 0.71)
    K.set_sun(sd, 4.2, (1.0, 0.96, 0.90), 1.0)
    return {"shot": shot, "t": t, "fov": fov}


# =========================================================================== S7/S8 Moon distance
def apply_s78(frame, f0, f1, shot):
    M = S["moon"]
    E, Mo = M["E"], M["M"]
    X = C.SET_X["moon"]
    t = frame / float(C.FPS)
    M["earth"].rotation_euler = (0.0, 0.0, 0.4 + 0.02 * (frame - 705) / 30.0)
    M["moon"].rotation_euler = (0.0, 0.0, 0.55 + 0.03 * (frame - 705) / 30.0)
    M["moon"].hide_render = False

    # static diagram camera centred on the Earth (set x offset must be applied here)
    cam_pos = Vector((X, -120.0, 0.0))
    tgt = Vector((X, 0.0, 0.0))
    u = C.beat_u(frame, f0, f1)
    n = len(M["dashes"])
    u_dir, v_dir = M["dash_u"], M["dash_v"]

    if shot == "S7":
        fov = C.lens_for("S7", frame, f0, f1)
        K.set_camera(cam_pos, tgt, fov, 0.0)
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
    elif shot in ("S5", "S6"):
        info = apply_s56(frame, f0, f1, shot)
    else:
        info = apply_s78(frame, f0, f1, shot)
    info["frame"] = frame
    info["f0"] = f0
    return info