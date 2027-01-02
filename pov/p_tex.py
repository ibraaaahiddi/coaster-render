"""Procedural numpy textures (generated once inside Blender, packed into the blend).

Every generator returns a float32 array shaped (h, w, 4) in 0..1 with row 0 = bottom
(Blender image convention: pixels start at the bottom-left, equirect spheres map
v=0 to the south pole).
"""
import numpy as np


def _grid(w, h, gw, gh, rng):
    """Periodic (in x) smooth value noise on a (h, w) grid from a random control grid."""
    r = rng.random((gh, gw)).astype(np.float32)
    xs = np.linspace(0.0, gw, w, endpoint=False, dtype=np.float32)
    ys = np.linspace(0.0, gh, h, endpoint=False, dtype=np.float32)
    x0 = np.floor(xs).astype(np.int32)
    y0 = np.floor(ys).astype(np.int32)
    fx = xs - x0
    fy = ys - y0
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    x0 %= gw
    x1 = (x0 + 1) % gw
    y0 %= gh
    y1 = (y0 + 1) % gh
    a = r[y0][:, x0]
    b = r[y0][:, x1]
    c = r[y1][:, x0]
    d = r[y1][:, x1]
    top = a + (b - a) * fx[None, :]
    bot = c + (d - c) * fx[None, :]
    return top + (bot - top) * fy[:, None]


def fbm(w, h, gw, gh, octaves=5, seed=0, gain=0.5, lac=2.0):
    """Fractal noise in [0, 1] (mean ~0.5), periodic in x."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    for o in range(octaves):
        n = _grid(w, h, max(2, int(round(gw * (lac ** o)))), max(2, int(round(gh * (lac ** o)))), rng)
        out += n * amp
        norm += amp
        amp *= gain
    return out / norm


def _mix(a, b, t):
    return a + (b - a) * t[..., None]


def _ramp(t, stops):
    """Piecewise-linear colour ramp: stops = [(t, (r,g,b)), ...] sorted by t."""
    out = np.empty(t.shape + (3,), dtype=np.float32)
    ts = [s[0] for s in stops]
    cols = [np.array(s[1], dtype=np.float32) for s in stops]
    out[:] = cols[0]
    for i in range(len(stops) - 1):
        t0, t1 = ts[i], ts[i + 1]
        k = np.clip((t - t0) / max(1e-6, t1 - t0), 0.0, 1.0)[..., None]
        m = ((t >= t0) & (t <= t1))[..., None] if i < len(stops) - 2 else (t >= t0)[..., None]
        seg = cols[i] * (1 - k) + cols[i + 1] * k
        out = np.where(m, seg, out)
    return out


def _rgba(rgb):
    h, w, _ = rgb.shape
    out = np.empty((h, w, 4), dtype=np.float32)
    out[..., :3] = np.clip(rgb, 0.0, 1.0)
    out[..., 3] = 1.0
    return out


# --------------------------------------------------------------------------- Earth day map
def earth_map(w=2048, h=1024, seed=11):
    lat = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]          # -1 south .. +1 north
    # continents: low-frequency fbm, with latitude bias (more land in the north, ocean at the south)
    n1 = fbm(w, h, 7, 4, 6, seed)
    n2 = fbm(w, h, 3, 2, 3, seed + 5)
    land = n1 * 0.72 + n2 * 0.28
    bias = 0.035 * np.cos(lat * 2.2) + 0.03 * lat
    land = land + bias - 0.50
    land_mask = np.clip((land + 0.015) / 0.03, 0.0, 1.0)        # sharp coast
    shallow = np.clip(1.0 - np.abs(land + 0.015) / 0.075, 0.0, 1.0) * (1.0 - land_mask)

    ocean_deep = np.array([0.012, 0.075, 0.26], dtype=np.float32)
    ocean_mid = np.array([0.02, 0.14, 0.42], dtype=np.float32)
    ocean_light = np.array([0.08, 0.38, 0.55], dtype=np.float32)
    od = fbm(w, h, 5, 3, 4, seed + 9)
    ocean = ocean_deep + (ocean_mid - ocean_deep) * np.clip(od * 1.4 - 0.2, 0, 1)[..., None]
    ocean = ocean + (ocean_light - ocean) * np.clip(shallow * 1.1, 0, 1)[..., None]

    bio = fbm(w, h, 12, 7, 5, seed + 21)
    land_col = _ramp(bio, [
        (0.00, (0.05, 0.17, 0.06)),
        (0.40, (0.12, 0.30, 0.10)),
        (0.55, (0.33, 0.36, 0.16)),
        (0.70, (0.52, 0.42, 0.25)),
        (1.00, (0.60, 0.52, 0.36)),
    ])
    # dry desert belt near |lat| ~ 0.25-0.38
    dry = np.exp(-((np.abs(lat) - 0.30) / 0.10) ** 2) * np.clip(bio * 1.5 - 0.45, 0, 1)
    land_col = land_col + (np.array([0.66, 0.52, 0.32], dtype=np.float32) - land_col) * np.clip(dry * 0.8, 0, 1)[..., None]

    rgb = ocean + (land_col - ocean) * land_mask[..., None]

    # ice caps
    ice = np.clip((np.abs(lat) - 0.80) / 0.10, 0.0, 1.0) + np.clip((np.abs(lat) - 0.72) / 0.05, 0, 1) * (fbm(w, h, 14, 6, 3, seed + 33) - 0.5) * 0.8
    ice = np.clip(ice, 0.0, 1.0)
    rgb = rgb + (np.array([0.90, 0.94, 0.98], dtype=np.float32) - rgb) * ice[..., None]

    # permanently white cloud swirls baked in lightly so the day map never looks bare
    cl = cloud_alpha(w, h, seed + 41) * 0.42
    rgb = rgb + (np.array([0.92, 0.95, 1.0], dtype=np.float32) - rgb) * cl[..., None]
    rgb *= (0.86 + 0.24 * np.clip(fbm(w, h, 20, 10, 3, seed + 51) * 1.3 - 0.15, 0, 1))[..., None]
    return _rgba(rgb)


def cloud_alpha(w=2048, h=1024, seed=41):
    """Swirled white cloud coverage 0..1 (periodic in x)."""
    lat = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    # anisotropic: sample noise stretched along longitude (swirls)
    a = fbm(w, h, 5, 7, 6, seed, gain=0.55)
    b = fbm(w, h, 11, 13, 5, seed + 7, gain=0.55)
    n = a * 0.66 + b * 0.34
    # banding: heavy at the equator (ITCZ), lighter in the subtropics
    band = 0.50 + 0.05 * np.cos(lat * np.pi * 3.0) - 0.04 * np.exp(-((np.abs(lat) - 0.42) / 0.12) ** 2)
    d = np.abs(n - band)
    alpha = np.clip(1.0 - d / 0.085, 0.0, 1.0)
    alpha = alpha * alpha * (3.0 - 2.0 * alpha)
    return np.clip(alpha * 0.92, 0.0, 1.0).astype(np.float32)


def cloud_map(w=2048, h=1024, seed=41):
    a = cloud_alpha(w, h, seed)
    rgb = np.empty((h, w, 3), dtype=np.float32)
    shade = 0.86 + 0.14 * fbm(w, h, 9, 9, 4, seed + 3)
    rgb[..., 0] = 0.97 * shade
    rgb[..., 1] = 0.98 * shade
    rgb[..., 2] = 1.0 * shade
    out = _rgba(rgb)
    out[..., 3] = a
    return out


# --------------------------------------------------------------------------- Moon
def moon_map(w=1024, h=512, seed=77):
    rng = np.random.default_rng(seed)
    base = 0.58 + 0.16 * (fbm(w, h, 6, 3, 5, seed) - 0.5) + 0.08 * (fbm(w, h, 24, 12, 4, seed + 2) - 0.5)
    rgb = np.empty((h, w, 3), dtype=np.float32)
    tone = np.clip(base, 0.25, 0.85)
    # maria (dark basalt seas): large smooth low-frequency blobs
    mar = fbm(w, h, 4, 2, 4, seed + 13)
    maria = np.clip((mar - 0.56) / 0.10, 0.0, 1.0)
    tone = tone * (1.0 - 0.34 * maria)
    # craters: bright rim + shadowed bowl
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for i in range(170):
        cx = rng.uniform(0, w)
        cy = rng.uniform(0.08 * h, 0.92 * h)
        r = 2.0 + 20.0 * (rng.random() ** 2.4)
        x0 = int(max(0, cx - r - 2)); x1 = int(min(w, cx + r + 3))
        y0 = int(max(0, cy - r - 2)); y1 = int(min(h, cy + r + 3))
        if x1 <= x0 or y1 <= y0:
            continue
        sx = xx[y0:y1, x0:x1] - cx
        sy = yy[y0:y1, x0:x1] - cy
        d = np.sqrt(sx * sx + sy * sy) / r
        light = np.clip((-sx * 0.5 - sy * 0.7) / r, -1, 1)       # NW lit, SE shadowed
        inside = d < 1.0
        rim = np.exp(-((d - 1.0) / 0.14) ** 2) * (0.5 + 0.5 * light)
        bowl = np.where(inside, -0.16 + 0.16 * light * (d ** 0.8), 0.0) * (1.0 - 0.55 * d * d)
        k = np.clip((1.25 - d) / 0.25, 0.0, 1.0)
        tone[y0:y1, x0:x1] += (rim * 0.22 + bowl * 0.9) * k
    tone = np.clip(tone, 0.10, 1.0)
    rgb[..., 0] = tone * 1.00
    rgb[..., 1] = tone * 1.00
    rgb[..., 2] = tone * 1.03
    return _rgba(rgb)


# --------------------------------------------------------------------------- cloud puff billboard
def puff_tex(size=256, seed=5):
    """Soft round cloud puff RGBA (white RGB, alpha falloff + noise raggedness)."""
    n = fbm(size, size, 4, 4, 4, seed)
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    cx = (x / (size - 1)) * 2.0 - 1.0
    cy = (y / (size - 1)) * 2.0 - 1.0
    r = np.sqrt(cx * cx + cy * cy)
    # flat-bottomed puff: squash the lower half slightly
    r = np.where(cy < 0, np.sqrt(cx * cx + (cy * 1.25) ** 2), r)
    edge = 1.0 - r + (n - 0.5) * 0.42
    a = np.clip(edge / 0.62, 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)
    # top lit brighter than the belly (shading baked in)
    shade = 0.80 + 0.20 * np.clip(0.5 + cy * 0.9, 0.0, 1.0) + 0.06 * (n - 0.5)
    rgb = np.stack([np.clip(shade * 1.0, 0, 1), np.clip(shade * 1.0, 0, 1), np.clip(shade * 1.02, 0, 1)], axis=-1)
    out = np.empty((size, size, 4), dtype=np.float32)
    out[..., :3] = rgb
    out[..., 3] = a
    return out


# --------------------------------------------------------------------------- city street / patchwork ground
def street_tex(w=1024, h=1024, seed=3):
    """Top-down street block texture: our sidewalk + asphalt road + markings + far sidewalk.
    Covers x in [-20, 20] m and y in [-46, 0] m (v=1 at the building line y=0)."""
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / (w - 1.0)               # 0..1 across x (-20..20 m)
    v = yy / (h - 1.0)               # 0..1 along y (0 = far -46 m, 1 = our building line y=0)
    # layout in metres: our sidewalk y in [-1.7, 0] -> v in [0.963, 1]; road y in [-14.3, -1.7] -> v [0.689, 0.963]
    # far sidewalk y in [-17, -14.3] -> v [0.630, 0.689]; far plaza beyond
    concrete = 0.50 + 0.06 * (fbm(w, h, 40, 40, 3, seed) - 0.5)
    asphalt = 0.115 + 0.07 * (fbm(w, h, 60, 60, 4, seed + 1) - 0.5) + 0.015 * (fbm(w, h, 200, 200, 2, seed + 2) - 0.5)
    rgb[..., 0] = asphalt; rgb[..., 1] = asphalt; rgb[..., 2] = asphalt * 1.12
    sidewalk = np.stack([concrete * 1.02, concrete * 1.0, concrete * 0.96], axis=-1)
    our_sw = (v > 0.963)
    far_sw = (v > 0.630) & (v < 0.689)
    rgb = np.where((our_sw | far_sw)[..., None], sidewalk, rgb)
    # kerb line
    kerb = ((np.abs(v - 0.963) < 0.004) | (np.abs(v - 0.689) < 0.004) | (np.abs(v - 0.630) < 0.004))
    rgb = np.where(kerb[..., None], np.array([0.30, 0.30, 0.31], dtype=np.float32), rgb)
    # centre dashes (double yellow) at v = 0.826
    cy = 0.826
    dash = (np.abs(v - cy) < 0.0022) & ((np.floor(u * 26.0) % 2) == 0)
    dash2 = (np.abs(v - cy - 0.006) < 0.0022)
    yellow = np.array([0.85, 0.66, 0.10], dtype=np.float32)
    rgb = np.where((dash | dash2)[..., None], yellow, rgb)
    # lane dashes at v = 0.745 and 0.905
    for ly in (0.745, 0.905):
        ld = (np.abs(v - ly) < 0.0017) & ((np.floor(u * 30.0) % 3) != 0)
        rgb = np.where(ld[..., None], np.array([0.82, 0.82, 0.80], dtype=np.float32), rgb)
    # crosswalk across the road near the left edge (u in [0.04, 0.16]): zebra stripes along y
    zebra = (u > 0.035) & (u < 0.155) & (v > 0.700) & (v < 0.952) & ((np.floor(u * 150.0) % 2) == 0)
    rgb = np.where(zebra[..., None], np.array([0.78, 0.78, 0.76], dtype=np.float32), rgb)
    # sidewalk seams
    seam = (np.abs((u * 10.0) % 1.0 - 0.5) > 0.492) | (np.abs((v * 28.0) % 1.0 - 0.5) > 0.494)
    hs = np.stack([concrete * 0.80, concrete * 0.80, concrete * 0.78], axis=-1)
    rgb = np.where((seam & (our_sw | far_sw))[..., None], hs, rgb)
    return _rgba(rgb)


def patchwork_tex(w=1024, h=1024, seed=19):
    """Aerial farmland / town patchwork seen through the cloud hole far below."""
    rng = np.random.default_rng(seed)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    n = 9
    xs = np.linspace(0, 1, w, dtype=np.float32)
    ys = np.linspace(0, 1, h, dtype=np.float32)
    xi = np.minimum(np.floor(xs * n).astype(int), n - 1)
    yi = np.minimum(np.floor(ys * n).astype(int), n - 1)
    cols = np.array([
        [0.27, 0.40, 0.16], [0.36, 0.47, 0.19], [0.52, 0.50, 0.26], [0.62, 0.56, 0.34],
        [0.20, 0.33, 0.13], [0.42, 0.52, 0.24], [0.66, 0.60, 0.42], [0.30, 0.42, 0.22],
    ], dtype=np.float32)
    pick = rng.integers(0, len(cols), size=(n, n))
    rgb = cols[pick[yi][:, xi]]
    grain = fbm(w, h, 64, 64, 3, seed + 1) - 0.5
    rgb = rgb * (1.0 + 0.20 * grain[..., None])
    # roads between a few fields
    fx = (xs * n) % 1.0
    fy = (ys * n) % 1.0
    road = (np.abs(fx - 0.02) < 0.028)[None, :] | (np.abs(fy - 0.02) < 0.028)[:, None]
    rgb = np.where(road[..., None], np.array([0.42, 0.42, 0.44], dtype=np.float32), rgb)
    # a little town blob near the centre
    cx = xs[None, :] - 0.52
    cy = ys[:, None] - 0.48
    town = np.exp(-(cx * cx + cy * cy) / 0.0012)
    town_n = (fbm(w, h, 90, 90, 2, seed + 4) > 0.52).astype(np.float32)
    rgb = rgb + (np.array([0.62, 0.60, 0.58], dtype=np.float32) - rgb) * np.clip(town * town_n * 1.6, 0, 1)[..., None]
    return _rgba(rgb)


# --------------------------------------------------------------------------- facade tile (8 windows x 8 floors per tile)
def facade_tex(w=512, h=512, seed=31):
    rng = np.random.default_rng(seed)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:] = np.array([0.46, 0.47, 0.49], dtype=np.float32)     # concrete frame
    cw, ch = w // 8, h // 8
    for iy in range(8):
        for ix in range(8):
            x0, x1 = ix * cw, (ix + 1) * cw
            y0, y1 = iy * ch, (iy + 1) * ch
            # window glass inset
            gx0, gx1 = x0 + 7, x1 - 7
            gy0, gy1 = y0 + 10, y1 - 13
            tone = 0.30 + 0.22 * rng.random()
            tint = np.array([0.55 + 0.3 * rng.random(), 0.70 + 0.25 * rng.random(), 1.0], dtype=np.float32)
            glass = np.array([tone * tint[0] * 0.78, tone * tint[1] * 0.98, tone * tint[2] * 1.42], dtype=np.float32)
            # sky reflection gradient inside the glass (brighter top)
            gy = np.linspace(0.0, 1.0, gy1 - gy0, dtype=np.float32)[:, None]
            shade = 0.72 + 0.75 * gy
            if rng.random() < 0.22:
                shade = 1.0 + 1.6 * gy * (0.6 + 0.4 * rng.random())    # bright sky glint
            rgb[gy0:gy1, gx0:gx1] = glass[None, None, :] * shade[..., None]
            # mullion
            mx = (gx0 + gx1) // 2
            rgb[gy0:gy1, mx - 1:mx + 1] = np.array([0.30, 0.31, 0.33], dtype=np.float32)
            # floor slab line below the window
            rgb[y0:y0 + 4, x0:x1] = np.array([0.34, 0.35, 0.37], dtype=np.float32)
            # occasional AC unit under a window
            if rng.random() < 0.10:
                rgb[y1 - 12:y1 - 4, x0 + 12:x0 + 30] = np.array([0.62, 0.62, 0.60], dtype=np.float32)
    n = fbm(w, h, 24, 24, 3, seed + 3)[..., None] - 0.5
    rgb = np.clip(rgb + n * 0.05, 0.0, 1.0)
    return _rgba(rgb)


# --------------------------------------------------------------------------- roof concrete / gravel
def gravel_tex(w=512, h=512, seed=23):
    base = 0.30 + 0.10 * (fbm(w, h, 6, 6, 4, seed) - 0.5)
    speck = fbm(w, h, 160, 160, 2, seed + 1) - 0.5
    fine = fbm(w, h, 300, 300, 1, seed + 2) - 0.5
    g = base + speck * 0.22 + fine * 0.10
    rgb = np.stack([g * 1.02, g * 1.0, g * 0.98], axis=-1)
    # slab seams every 1/3 tile
    for k in range(1, 3):
        i = int(k * w / 3)
        rgb[i - 1:i + 1, :, :] *= 0.72
        rgb[:, i - 1:i + 1, :] *= 0.72
    return _rgba(np.clip(rgb, 0, 1))
