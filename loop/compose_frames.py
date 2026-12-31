"""Cloud post-production for film #4, "A Roller Coaster Loop Is Never a Circle".

Burns the 2D HUD over the raw Cycles frames of loop/render_frames.py (1080x1920, 30 fps, 924
frames), mirroring the overlay kit of the reference stage:

  * S1         navy header banner (kicker + main line, accent bar, pop-in) over the 3/4
               establishing shot of the train heading for the loop
  * S2         opaque 2D blueprint side view: teardrop profile, ghost circle, wide-bottom and
               tight-top radius fans, travelling dot, captions, footnote chip
  * S3         banner + captions + speed bar (fast at the bottom, slow at the top)
  * S4         banner + captions + G gauge slamming to 6.0 G (red edge pulse) + chip
  * S5         gauge settling to ~3.9 G + "WIDE BOTTOM" chip
  * S6         gauge falling to ~0.3 G + "SEAT PRESSURE - JUST HOLDING" tick + chip
  * S7         banner + captions + chip (the 3D ghost circle / gold trace live in the render)
  * S8         end card: dimmed board, dashed ring, teardrop glyph, "Not a circle." /
               "A teardrop." with the gold box wipe, channel tag and foot line

Post: the same bloom + contrast/saturation + vignette + film grain as the studio films.

Usage:
    python loop/compose_frames.py --src raw --out final --script loop/cloud/script.json \
        --timing loop/cloud/timing.json
    ... --only 30,150,300   --start 0 --end 923   --no-fx   --skip-existing
"""
import argparse
import glob
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    os.path.join(HERE, "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "pov", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "brakes", "assets", "fonts", "poppins-800.ttf"),
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[0])

FPS = 30
TOTAL = 924
W, H = 1080, 1920
TAU = 2.0 * math.pi

CUTS = [(0, 101, "S1"), (101, 223, "S2"), (223, 334, "S3"), (334, 476, "S4"),
        (476, 608, "S5"), (608, 760, "S6"), (760, 879, "S7"), (879, 924, "S8")]


def _rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


GOLD = _rgb("#ffc63a")
CYAN = _rgb("#8fe9ff")
BLUE = _rgb("#63b3ff")
RED = _rgb("#ff5d5d")
GREEN = _rgb("#6cf0a8")
WHITE = (255, 255, 255)
NAVY = _rgb("#071226")
INK = _rgb("#04070f")

FOOT = "Illustrative graphics - one generic teardrop loop, rounded figures."
EC_FOOT = "Illustrative graphics - one generic teardrop loop, rounded figures"

BEATS = [
    {"id": "approach", "t0": 0.0, "t1": 3.38, "kicker": "COASTER LOOPS · EXPLAINED",
     "main": "Heading for the loop", "accent": "#ffc63a",
     "caps": [(0.02, 0.457, "You're heading"), (0.457, 1.386, "for a [loop]."),
              (1.386, 1.818, "It isn't"), (1.818, 2.726, "a [circle].")]},
    {"id": "shape", "t0": 3.38, "t1": 7.43, "kicker": "THE SHAPE · RADIUS OF CURVATURE",
     "main": "Wide at the bottom, tight at the top", "accent": "#7fe9ff",
     "caps": [(3.4, 4.408, "It's a [teardrop]:"), (4.408, 5.468, "wide where you enter,"),
              (5.468, 6.911, "tight at the [top].")]},
    {"id": "speed", "t0": 7.43, "t1": 11.14, "kicker": "SPEED · BOTTOM vs TOP",
     "main": "Fast at the bottom, slow at the top", "accent": "#7fe9ff",
     "caps": [(7.45, 8.15, "At the bottom"), (8.15, 8.925, "you're [fastest]."),
              (8.925, 9.748, "At the top,"), (9.748, 10.718, "you're [slowest].")]},
    {"id": "circle", "t0": 11.14, "t1": 15.88, "kicker": "THE TURN · IF IT WERE A CIRCLE",
     "main": "If it were a circle: ~6 G", "accent": "#ff6b6b",
     "caps": [(11.16, 11.946, "A circle keeps"), (11.946, 12.727, "that sharp turn"),
              (12.727, 13.639, "at the bottom,"), (13.639, 14.159, "six times"),
              (14.159, 15.214, "your [weight].")]},
    {"id": "fix", "t0": 15.88, "t1": 20.27, "kicker": "THE FIX · WIDEN THE BOTTOM",
     "main": "Wide bottom: ~4 G", "accent": "#7fe9ff",
     "caps": [(15.9, 16.778, "Widen the [bottom]"), (16.778, 17.66, "instead: you get"),
              (17.66, 18.69, "a gentler turn,"), (18.69, 20.15, "about four [G's].")]},
    {"id": "top", "t0": 20.27, "t1": 25.34, "kicker": "THE TOP · TIGHT & LIGHT",
     "main": "Tight top: almost weightless", "accent": "#ffc63a",
     "caps": [(20.29, 21.492, "The top is [tight],"), (21.492, 22.297, "so you almost"),
              (22.297, 22.699, "float,"), (22.699, 23.504, "but the seat"),
              (23.504, 24.852, "still holds you.")]},
    {"id": "reframe", "t0": 25.34, "t1": 30.8, "kicker": "YOUR NEXT RIDE",
     "main": "Look for the teardrop", "accent": "#ffc63a",
     "caps": [(25.36, 26.409, "Next time a loop"), (26.409, 27.331, "fills your view,"),
              (27.331, 27.858, "look for"), (27.858, 28.922, "the [teardrop].")]},
]
for _b in BEATS:
    _b["accent_rgb"] = _rgb(_b["accent"])

END_CARD_T = 29.31
END_CARD_HOLD = 29.5

# --------------------------------------------------------------------------- loop curve
LOOP_N = 1440
LOOP_H = 26.0
_LOOP_RAW_H = 1.766662382978612
LOOP_CENTER_U = 0.0038 * LOOP_H / _LOOP_RAW_H
R_BOTTOM = 1.9 * LOOP_H / _LOOP_RAW_H
R_TOP = 0.8 * LOOP_H / _LOOP_RAW_H


def _loop_table():
    d = TAU / LOOP_N
    u = v = 0.0
    us, vs = [0.0], [0.0]
    for i in range(1, LOOP_N + 1):
        ps = (i - 1) * d
        r = 1.0 + 0.35 * math.cos(2.0 * ps) + 0.55 * math.cos(3.0 * ps)
        u += r * math.cos(ps) * d
        v += r * math.sin(ps) * d
        us.append(u)
        vs.append(v)
    s = LOOP_H / max(vs)
    return [a * s for a in us], [a * s for a in vs]


LOOP_U, LOOP_V = _loop_table()


def loop_point(psi):
    """Teardrop centreline at tangent angle psi: (u forward, v up), metres."""
    f = (((psi / TAU) % 1.0) + 1.0) % 1.0 * LOOP_N
    i = int(math.floor(f)) % LOOP_N
    k = f - math.floor(f)
    return (LOOP_U[i] * (1.0 - k) + LOOP_U[i + 1] * k,
            LOOP_V[i] * (1.0 - k) + LOOP_V[i + 1] * k)


# --------------------------------------------------------------------------- math helpers
def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else (hi if x > hi else x)


def lerp(a, b, k):
    return a + (b - a) * k


def seg(t, a, b):
    return clamp((t - a) / max(1e-6, b - a))


def ease_out(n):
    return 1.0 - (1.0 - clamp(n)) ** 3


def ease_in_out(n):
    k = clamp(n)
    return 4.0 * k * k * k if k < 0.5 else 1.0 - ((-2.0 * k + 2.0) ** 3) / 2.0


def ease_out_quint(n):
    return 1.0 - (1.0 - clamp(n)) ** 5


def smoother(n):
    k = clamp(n)
    return k * k * k * (k * (k * 6.0 - 15.0) + 10.0)


def bounce_out(n):
    k = clamp(n)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * (k - 1.0) ** 3 + c1 * (k - 1.0) ** 2


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError(frame)


def beat_at(t):
    bi = len(BEATS) - 1
    for i, b in enumerate(BEATS):
        if b["t0"] <= t < b["t1"]:
            bi = i
            break
    return bi


# --------------------------------------------------------------------------- text helpers
_FONTS = {}


def _font(px):
    px = max(8, int(round(px)))
    f = _FONTS.get(px)
    if f is None:
        f = ImageFont.truetype(FONT_PATH, px)
        _FONTS[px] = f
    return f


def _fit(text, max_size, max_w):
    size = float(max_size)
    w = _font(size).getlength(text)
    if w > max_w:
        size = max(28.0, math.floor((size * max_w) / w))
    return size


def _tracked(d, text, x, y, spacing, font, fill, align="left"):
    ws = [font.getlength(c) for c in text]
    total = sum(ws) + spacing * max(0, len(text) - 1)
    cx = x - total / 2.0 if align == "center" else (x - total if align == "right" else x)
    for ch, w in zip(text, ws):
        d.text((cx, y), ch, font=font, fill=fill, anchor="ls")
        cx += w + spacing
    return total


def _parse_runs(raw_word):
    """'[circle].' -> [('circle', True), ('.', False)]"""
    runs, gold, buf = [], False, ""
    for ch in raw_word:
        if ch == "[":
            if buf:
                runs.append((buf, gold))
                buf = ""
            gold = True
        elif ch == "]":
            if buf:
                runs.append((buf, gold))
                buf = ""
            gold = False
        else:
            buf += ch
    if buf:
        runs.append((buf, gold))
    return runs


# --------------------------------------------------------------------------- layer helpers
def _tint(mask, rgb, alpha=1.0):
    lay = Image.new("RGBA", mask.size, (int(rgb[0]), int(rgb[1]), int(rgb[2]), 0))
    lay.putalpha(mask if alpha >= 0.999 else mask.point(lambda v: int(round(v * alpha))))
    return lay


def _with_alpha(layer, a):
    if a >= 0.999:
        return layer
    out = layer.copy()
    out.putalpha(out.getchannel("A").point(lambda v: int(round(v * a))))
    return out


def _blit(dst, src, x, y, alpha=1.0):
    """Alpha-composite src RGBA onto dst RGBA at integer (x, y), clipping to dst."""
    if alpha <= 0.002:
        return
    if alpha < 0.999:
        src = _with_alpha(src, alpha)
    x = int(round(x))
    y = int(round(y))
    sx0 = max(0, -x)
    sy0 = max(0, -y)
    dx0 = max(0, x)
    dy0 = max(0, y)
    w = min(src.width - sx0, dst.width - dx0)
    h = min(src.height - sy0, dst.height - dy0)
    if w <= 0 or h <= 0:
        return
    dst.alpha_composite(src, dest=(dx0, dy0), source=(sx0, sy0, sx0 + w, sy0 + h))


def _mask(size):
    m = Image.new("L", size, 0)
    return m, ImageDraw.Draw(m)


def _compose(dst, mask, rgb, alpha=1.0, blur=0.0, ox=0, oy=0, grip=1.0):
    """Composite a tinted (optionally blurred) mask onto dst. Returns dst."""
    m = mask
    if blur > 0:
        m = m.filter(ImageFilter.GaussianBlur(blur / grip))
    _blit(dst, _tint(m, rgb, alpha), ox, oy)
    return dst


def _vgrad(w, h, stops):
    """Vertical gradient RGBA (w x h). stops: [(y_px, (r, g, b, a)), ...] sorted by y."""
    ys = np.arange(h, dtype=np.float32)
    ps = [s[0] for s in stops]
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    row = np.stack([np.interp(ys, ps, cols[:, c]) for c in range(4)], axis=1)
    arr = np.broadcast_to(row[:, None, :], (h, w, 4)).astype(np.uint8).copy()
    return Image.fromarray(arr, "RGBA")


def _rgrad(w, h, cx, cy, r0, r1, stops):
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    g = np.clip((r - r0) / max(1e-6, (r1 - r0)), 0.0, 1.0)
    ps = [s[0] for s in stops]
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    arr = np.stack([np.interp(g, ps, cols[:, c]) for c in range(4)], axis=2).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def _dashed(d, pts, sx, sy, width, on, off, shift=0.0, fill=255):
    """Stroke a polyline (sx, sy px per unit) with a dash pattern; shift in px along the path."""
    period = float(on + off)
    s = 0.0
    run = []
    for i in range(len(pts) - 1):
        x0, y0 = pts[i][0] * sx[0] + sx[1], pts[i][1] * sy[0] + sy[1]
        x1, y1 = pts[i + 1][0] * sx[0] + sx[1], pts[i + 1][1] * sy[0] + sy[1]
        ln = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(math.ceil(ln / 3.0)))
        for k in range(n):
            a = s + ln * k / n
            b = s + ln * (k + 1) / n
            pa = ((a - shift) % period) < on
            pb = ((b - shift) % period) < on
            xa, ya = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
            xb, yb = x0 + (x1 - x0) * (k + 1) / n, y0 + (y1 - y0) * (k + 1) / n
            if pa and pb:
                if not run:
                    run = [(xa, ya)]
                run.append((xb, yb))
            elif pa and not pb:
                # dash ends inside this sub-segment: cut at the dash boundary
                cut = on - ((a - shift) % period)
                f = cut / max(1e-6, b - a)
                if not run:
                    run = [(xa, ya)]
                run.append((xa + (xb - xa) * f, ya + (yb - ya) * f))
                if len(run) > 1:
                    d.line(run, fill=fill, width=width, joint="curve")
                run = []
            elif (not pa) and pb:
                cut = period - ((a - shift) % period) - on
                cut = (period - ((a - shift) % period)) - on
                f = cut / max(1e-6, b - a)
                run = [(xa + (xb - xa) * f, ya + (yb - ya) * f), (xb, yb)]
            else:
                if len(run) > 1:
                    d.line(run, fill=fill, width=width, joint="curve")
                run = []
        s += ln
    if len(run) > 1:
        d.line(run, fill=fill, width=width, joint="curve")


def _dash_ring(d, cx, cy, r, on, off, shift, width, fill=255):
    period = float(on + off)
    circ = TAU * r
    n = max(60, int(circ / 3.0))
    for k in range(n):
        a0 = circ * k / n
        a1 = circ * (k + 1) / n
        pa = ((a0 - shift) % period) < on
        pb = ((a1 - shift) % period) < on
        if pa and pb:
            t0 = TAU * k / n
            t1 = TAU * (k + 1) / n
            d.line([(cx + r * math.cos(t0), cy + r * math.sin(t0)),
                    (cx + r * math.cos(t1), cy + r * math.sin(t1))], fill=fill, width=width)


def _polyline_mask(size, pts, width, fill=255):
    m, d = _mask(size)
    d.line(pts, fill=fill, width=width, joint="curve")
    return m


# --------------------------------------------------------------------------- cached full-frame art
_CACHE = {}


def _scrim():
    hit = _CACHE.get("scrim")
    if hit is not None:
        return hit
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    y0 = 1180
    ys = np.arange(y0, H, dtype=np.float32)
    p = (ys - y0) / float(H - 1 - y0)
    a = np.interp(p, [0.0, 0.36, 0.7, 1.0], [0.0, 0.38, 0.8, 0.94])
    arr[y0:, :, 0] = 3
    arr[y0:, :, 1] = 8
    arr[y0:, :, 2] = 18
    arr[y0:, :, 3] = np.clip(a * 255.0, 0, 255).astype(np.uint8)[:, None]
    _CACHE["scrim"] = Image.fromarray(arr, "RGBA")
    return _CACHE["scrim"]


def _edge_mask():
    hit = _CACHE.get("edge")
    if hit is not None:
        return hit
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W / 2.0, H * 0.46
    r = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
    r0, r1 = H * 0.28, H * 0.72
    g = (r - r0) / (r1 - r0)
    a = np.clip((g - 0.62) / 0.38, 0.0, 1.0)
    del ys, xs, r, g
    _CACHE["edge"] = Image.fromarray((a * 255.0).astype(np.uint8), "L")
    return _CACHE["edge"]


def _bp_bg():
    hit = _CACHE.get("bp")
    if hit is not None:
        return hit
    base = _vgrad(W, H, [(0.0, (7, 22, 46, 255)), (0.5 * H, (10, 31, 62, 255)), (H - 1.0, (4, 11, 26, 255))])
    base.alpha_composite(_rgrad(W, H, 540, 640, 0, 800, [(0.0, (60, 130, 255, 43)), (1.0, (60, 130, 255, 0))]))
    base.alpha_composite(_rgrad(W, H, 540, 1030, 0, 560, [(0.0, (255, 198, 58, 23)), (1.0, (255, 198, 58, 0))]))
    mmaj, dmaj = _mask((W, H))
    mmin, dmin = _mask((W, H))
    for x in range(30, W, 60):
        (dmaj if (x - 30) % 240 == 0 else dmin).line((x, 0, x, H), fill=255, width=2 if (x - 30) % 240 == 0 else 2)
    for y in range(30, H, 60):
        (dmaj if (y - 30) % 240 == 0 else dmin).line((0, y, W, y), fill=255, width=2 if (y - 30) % 240 == 0 else 2)
    base.alpha_composite(_tint(mmaj, (130, 180, 255), 0.12))
    base.alpha_composite(_tint(mmin, (130, 180, 255), 0.05))
    _CACHE["bp"] = base
    return base


def _ec_bg():
    hit = _CACHE.get("ec")
    if hit is not None:
        return hit
    base = _vgrad(W, H, [(0.0, (5, 11, 26, 238)), (0.45 * H, (9, 20, 44, 232)), (H - 1.0, (3, 7, 18, 244))])
    base.alpha_composite(_rgrad(W, H, 200, 560, 0, 760, [(0.0, (52, 110, 230, 51)), (1.0, (52, 110, 230, 0))]))
    base.alpha_composite(_rgrad(W, H, 880, 1060, 0, 640, [(0.0, (255, 180, 90, 33)), (1.0, (255, 180, 90, 0))]))
    _CACHE["ec"] = base
    return base


# --------------------------------------------------------------------------- banner
def _banner_layer(bi):
    key = ("banner", bi)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    beat = BEATS[bi]
    acc = beat["accent_rgb"]
    bx0, by0, bw, bh = 16, 16, 1048, 280
    x, y, w, h, r = 46 - bx0, 72 - by0, 988, 148, 32
    layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    # drop shadow
    m, d = _mask((bw, bh))
    d.rounded_rectangle((x, y + 12, x + w, y + h + 12), r, fill=255)
    _compose(layer, m, (0, 0, 0), 0.55, blur=34)
    # body gradient
    gn = _vgrad(bw, bh, [(float(y), (18, 36, 72, 240)), (float(y + h), (6, 13, 30, 240))])
    m, d = _mask((bw, bh))
    d.rounded_rectangle((x, y, x + w, y + h), r, fill=255)
    gn.putalpha(ImageChops.multiply(gn.getchannel("A"), m))
    layer.alpha_composite(gn)
    # hairline
    m, d = _mask((bw, bh))
    d.rounded_rectangle((x + 1, y + 1, x + w - 1, y + h - 1), r - 1, outline=255, width=2)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.15))
    # accent bar with glow
    m, d = _mask((bw, bh))
    d.rounded_rectangle((x + 20, y + 30, x + 28, y + 118), 4, fill=255)
    _compose(layer, m, acc, 0.9, blur=16)
    layer.alpha_composite(_tint(m, acc, 1.0))
    # kicker
    d = ImageDraw.Draw(layer)
    _tracked(d, beat["kicker"], x + 46, y + 54, 2.6, _font(24), acc + (255,))
    # main line
    size = _fit(beat["main"], 56, w - 86)
    fm = _font(size)
    m, d = _mask((bw, bh))
    d.text((x + 44, y + 116 + 3), beat["main"], font=fm, fill=255, anchor="ls")
    _compose(layer, m, (0, 0, 0), 0.35, blur=10)
    ImageDraw.Draw(layer).text((x + 44, y + 116), beat["main"], font=fm, fill=(255, 255, 255, 255), anchor="ls")
    out = (layer, bx0, by0)
    _CACHE[key] = out
    return out


def draw_banner(ov, bi, t):
    beat = BEATS[bi]
    start = 0.2 if bi == 0 else beat["t0"] + 0.03
    k = seg(t, start, start + 0.3)
    if k <= 0.001:
        return
    e = ease_out(k)
    layer, bx0, by0 = _banner_layer(bi)
    _blit(ov, layer, bx0, by0 - (1.0 - e) * (148 + 80), alpha=clamp(k * 1.6))


# --------------------------------------------------------------------------- captions
CAP_Y = 1494.0
CAP_MAXW = 964.0


def find_cap(t):
    for beat in BEATS:
        caps = beat["caps"]
        for i, (d0, d1, text) in enumerate(caps):
            end = caps[i + 1][0] if i + 1 < len(caps) else d1
            if d0 <= t < end:
                return d0, text
    return None


def draw_captions(ov, t):
    hit = find_cap(t)
    if hit is None:
        return
    d0, text = hit
    raw = text.split(" ")
    words = [_parse_runs(w) for w in raw]
    plains = ["".join(r[0] for r in w) for w in words]
    size = 64.0
    while True:
        f = _font(size)
        sp = f.getlength(" ")
        widths = [f.getlength(w) for w in plains]
        total = sum(widths) + sp * max(0, len(plains) - 1)
        if total <= CAP_MAXW or size <= 40.0:
            break
        size = max(40.0, size * CAP_MAXW / total)
    f = _font(size)
    rise = (1.0 - ease_out(clamp((t - d0) / 0.07))) * 10.0
    y = CAP_Y + rise
    xs = []
    cx = (W - total) / 2.0
    for w in widths:
        xs.append(cx)
        cx += w + sp
    y0, y1 = int(CAP_Y - 110), int(CAP_Y + 80)
    lh = y1 - y0
    base = y - y0
    sw = 8
    layer = Image.new("RGBA", (W, lh), (0, 0, 0, 0))
    # shadow
    m, d = _mask((W, lh))
    for w, x in zip(plains, xs):
        d.text((x, base + 6), w, font=f, fill=255, anchor="ls", stroke_width=sw, stroke_fill=255)
    _compose(layer, m, (0, 0, 0), 0.55, blur=16)
    # ink outline
    m, d = _mask((W, lh))
    for w, x in zip(plains, xs):
        d.text((x, base), w, font=f, fill=255, anchor="ls", stroke_width=sw + 1, stroke_fill=255)
    layer.alpha_composite(_tint(m, INK, 1.0))
    # fills
    d = ImageDraw.Draw(layer)
    for runs, x in zip(words, xs):
        xx = x
        for txt, gold in runs:
            d.text((xx, base), txt, font=f, fill=(GOLD if gold else WHITE) + (255,), anchor="ls")
            xx += f.getlength(txt)
    _blit(ov, layer, 0, y0)


# --------------------------------------------------------------------------- footnote chip
def draw_foot_chip(ov, t, alpha):
    if alpha <= 0.001:
        return
    size = 26.0
    f = _font(size)
    tw = f.getlength(FOOT)
    if tw + 84 > 1000:
        size = math.floor((26.0 * (1000 - 84)) / tw)
        f = _font(size)
        tw = f.getlength(FOOT)
    w = tw + 76.0
    h = 64.0
    ox, oy, lw, lh = 12, 1546, W - 24, 190
    cx, cy = 540 - ox, 1672 - oy
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((cx - w / 2, cy - h / 2 + 8, cx + w / 2, cy + h / 2 + 8), h / 2, fill=255)
    _compose(layer, m, (0, 0, 0), 0.45, blur=22)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), h / 2, fill=255)
    layer.alpha_composite(_tint(m, (252, 252, 254), 0.98))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((cx - w / 2 + 2.5, cy - h / 2 + 2.5, cx + w / 2 - 2.5, cy + h / 2 - 2.5),
                        h / 2 - 2.5, outline=255, width=5)
    layer.alpha_composite(_tint(m, GOLD, 1.0))
    ImageDraw.Draw(layer).text((cx, cy + 1), FOOT, font=f, fill=NAVY + (255,), anchor="mm")
    _blit(ov, layer, ox, oy, alpha=alpha)


# --------------------------------------------------------------------------- chips
def draw_chip(ov, text, cx, cy, rgb, k, glow=0.0, size=34):
    if k <= 0.001:
        return
    f = _font(size)
    w = f.getlength(text) + 56.0
    c = clamp(cx, w / 2 + 22, W - 22 - w / 2)
    yy = clamp(cy, 260, H - 300)
    s = lerp(0.82, 1.0, bounce_out(k))
    a = clamp(k * 1.9)
    rise = (1.0 - ease_out(k)) * 8.0
    h = size + 34.0
    r = h / 2.0
    pad = 70
    lw, lh = int(math.ceil(w)) + 2 * pad, int(math.ceil(h)) + 2 * pad
    lx, ly = pad + w / 2.0, pad + h / 2.0
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((lx - w / 2, ly - h / 2, lx + w / 2, ly + h / 2), r, fill=255)
    _compose(layer, m, rgb, 0.95, blur=24 + 14 * glow)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.97))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((lx - w / 2 + 2.5, ly - h / 2 + 2.5, lx + w / 2 - 2.5, ly + h / 2 - 2.5),
                        r - 2.5, outline=255, width=5)
    layer.alpha_composite(_tint(m, rgb, 1.0))
    ImageDraw.Draw(layer).text((lx, ly + 2), text, font=f, fill=NAVY + (255,), anchor="mm")
    if abs(s - 1.0) > 1e-3:
        layer = layer.resize((max(1, int(round(lw * s))), max(1, int(round(lh * s)))), Image.LANCZOS)
    _blit(ov, layer, c - layer.width / 2.0, (yy + rise) - layer.height / 2.0, alpha=a)


# --------------------------------------------------------------------------- speed bar (S3)
def draw_speed_bar(ov, t):
    a = seg(t, 7.44, 7.6) * (1.0 - seg(t, 11.04, 11.13))
    if a <= 0.002:
        return
    speed = clamp(lerp(1.0, 0.33, ease_in_out(seg(t, 7.46, 10.95)))
                  + 0.012 * math.sin(t * 9.3) * (1.0 - seg(t, 7.5, 9.5)))
    ox, oy, lw, lh = 872, 396, W - 872, 880
    x, y, w, h, r = 916 - ox, 430 - oy, 120, 800, 32
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((x, y + 10, x + w, y + h + 10), r, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=26)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((x, y, x + w, y + h), r, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.84))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((x + 1, y + 1, x + w - 1, y + h - 1), r - 1, outline=255, width=2)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.16))
    _tracked(ImageDraw.Draw(layer), "SPEED", x + w / 2, y + 48, 3.0, _font(22), CYAN + (255,), "center")
    bx, bw, byT, byB = x + 28, 64, y + 86, y + h - 36
    m, d = _mask((lw, lh))
    d.rounded_rectangle((bx, byT, bx + bw, byB), 22, fill=255)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.09))
    fh = (byB - byT) * speed
    top = byB - fh
    m, d = _mask((lw, lh))
    d.rounded_rectangle((bx, top, bx + bw, byB), 22, fill=255)
    _compose(layer, m, (120, 210, 255), 0.8, blur=22)
    gn = _vgrad(lw, lh, [(float(top), (255, 255, 255, 255)),
                         (float(lerp(top, byB, 0.45)), (159, 230, 255, 255)),
                         (float(byB), (63, 155, 232, 255))])
    gn.putalpha(ImageChops.multiply(gn.getchannel("A"), m))
    layer.alpha_composite(gn)
    m, d = _mask((lw, lh))
    for i in range(5):
        ty = byB - (byB - byT) * i / 4.0
        d.line((x + w - 22, ty, x + w - 12, ty), fill=255, width=2)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.45))
    _blit(ov, layer, ox, oy, alpha=a)


# --------------------------------------------------------------------------- G gauge (S4-S6)
def gauge_color(v):
    if v >= 5.0:
        return RED
    if v >= 3.5:
        return GOLD
    if v >= 1.2:
        return GREEN
    return CYAN


def gauge_at(t):
    if t < 11.24 or t > 25.34:
        return None
    show = smoother(seg(t, 11.24, 11.42)) * (1.0 - smoother(seg(t, 25.0, 25.3)))
    value, slam, flash, red = 0.0, 0.0, 0.0, 0.0
    if t < 15.88:
        value = 6.0 * ease_out_quint(seg(t, 11.32, 11.62))
        slam = math.exp(-(t - 11.62) / 0.4) if t >= 11.62 else 0.0
        flash = math.exp(-(t - 11.62) / 1.1) if t >= 11.62 else 0.0
        red = (0.42 + 0.5 * math.exp(-(t - 11.62) / 0.55)) if t >= 11.62 else 0.0
        if t > 12.3:
            red = 0.36 + 0.08 * math.sin((t - 12.3) * 5.2)
    elif t < 20.27:
        k = seg(t, 16.12, 17.5)
        e = ease_out(k)
        value = 6.0 - 2.0 * e - 0.16 * math.sin(math.pi * k) * (1.0 - k)
        flash = 0.55 * math.exp(-(t - 16.3) / 0.8) * (1.0 - k)
        red = 0.24 * max(0.0, 1.0 - k * 1.6)
    else:
        value = lerp(3.92, 0.34, ease_in_out(seg(t, 20.34, 21.7)))
        flash = 0.0
    return show, max(0.02, value), slam, flash, red


def draw_gauge(ov, t):
    gs = gauge_at(t)
    if gs is None:
        return
    show, value, slam, flash, red = gs
    if show <= 0.002:
        return
    col = gauge_color(value)
    ox, oy, lw, lh = 800, 340, W - 800, 950
    px, py, pw, ph, pr = 884 - ox, 392 - oy, 146, 836, 34
    lx, ly = px + pw / 2.0, py + ph / 2.0
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    hot = flash > 0.02
    # panel + shadow
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px, py + 10, px + pw, py + ph + 10), pr, fill=255)
    _compose(layer, m, col if hot else (0, 0, 0), 0.5, blur=40 if hot else 26)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px, py, px + pw, py + ph), pr, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.86))
    # outline
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px + 1.5, py + 1.5, px + pw - 1.5, py + ph - 1.5), pr - 1.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, col if hot else (255, 255, 255), (0.55 + 0.45 * flash) if hot else 0.16))
    # title
    _tracked(ImageDraw.Draw(layer), "G-FORCE", px + pw / 2, py + 46, 2.6, _font(21), col + (255,), "center")
    # big number
    num = "%.1f" % value
    fs, gsz, gap = 76.0, 40.0, 6.0
    nw = _font(fs).getlength(num)
    gw = _font(gsz).getlength("G")
    avail = pw - 24
    if nw + gap + gw > avail:
        s = avail / (nw + gap + gw)
        fs = math.floor(fs * s)
        gsz = math.floor(gsz * s)
        nw = _font(fs).getlength(num)
        gw = _font(gsz).getlength("G")
    nx = px + (pw - (nw + gap + gw)) / 2.0
    m, d = _mask((lw, lh))
    d.text((nx, py + 140), num, font=_font(fs), fill=255, anchor="ls")
    d.text((nx + nw + gap, py + 140), "G", font=_font(gsz), fill=255, anchor="ls")
    _compose(layer, m, col, 0.9, blur=10 + 26 * flash)
    layer.alpha_composite(_tint(m, col, 1.0))
    # bar
    bx, bw, byT, byB = px + 34, 38, py + 196, py + 776

    def yof(v):
        return byB - (clamp(v, 0.0, 8.0) / 8.0) * (byB - byT)

    m, d = _mask((lw, lh))
    d.rounded_rectangle((bx, byT, bx + bw, byB), 19, fill=255)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.09))
    # danger zone above 5 G
    m, d = _mask((lw, lh))
    d.rounded_rectangle((bx, byT, bx + bw, yof(5.0)), 19, fill=255)
    d.rectangle((bx, yof(5.0) - 20, bx + bw, yof(5.0)), fill=255)
    dg = _vgrad(lw, lh, [(float(byT), (255, 93, 93, 0.30 * 255)), (float(yof(5.0)), (255, 93, 93, 0.04 * 255))])
    dg.putalpha(ImageChops.multiply(dg.getchannel("A"), m))
    layer.alpha_composite(dg)
    # ticks + labels
    d = ImageDraw.Draw(layer)
    for g in range(9):
        ty = yof(g)
        major = g % 2 == 0
        tc = RED if g == 6 else (GOLD if g == 4 else None)
        tcol = (tc + (255,)) if tc else (255, 255, 255, 115)
        tw_ = 4 if g in (4, 6) else 2
        d.line((bx + bw + 8, ty, bx + bw + (26 if g in (4, 6) else 18), ty), fill=tcol, width=tw_)
        if major:
            fsz = 28 if g in (4, 6) else 23
            lcol = (tc + (255,)) if tc else (255, 255, 255, 199)
            d.text((bx + bw + 32, ty + 1), str(g), font=_font(fsz), fill=lcol, anchor="lm")
    # fill + pointer
    top = yof(value)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((bx, top, bx + bw, byB), 19, fill=255)
    _compose(layer, m, col, 0.9, blur=20 + 22 * clamp(slam))
    gn = _vgrad(lw, lh, [(float(top), col + (255,)), (float(byB), col + (102,))])
    gn.putalpha(ImageChops.multiply(gn.getchannel("A"), m))
    layer.alpha_composite(gn)
    ImageDraw.Draw(layer).polygon([(bx - 8, top), (bx - 26, top - 11), (bx - 26, top + 11)], fill=(255, 255, 255, 255))
    sx = math.sin((t - 11.62) * 95.0) * 9.0 * slam
    sy = math.cos((t - 11.62) * 80.0) * 5.0 * slam
    _blit(ov, layer, ox + sx, oy + sy, alpha=show)
    # red edge pulse while pegged
    if red > 0.004:
        _blit(ov, _tint(_edge_mask(), (255, 40, 40), clamp(red) * 0.72), 0, 0)


# --------------------------------------------------------------------------- pressure tick (S6)
def draw_pressure_tick(ov, t):
    a = seg(t, 23.3, 23.55) * (1.0 - seg(t, 24.95, 25.2))
    if a <= 0.002:
        return
    pulse = 0.5 + 0.5 * math.sin((t - 23.3) * 6.4)
    text = "SEAT PRESSURE · JUST HOLDING"
    f = _font(27)
    tw = f.getlength(text)
    w, h = tw + 96.0, 62.0
    ox, oy, lw, lh = 180, 1540, 720, 132
    cx, cy = 540 - ox, 1606 - oy
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    # dot glow
    m, d = _mask((lw, lh))
    rr = 8.0 + 2.0 * pulse
    d.ellipse((cx - w / 2 + 36 - rr, cy - rr, cx - w / 2 + 36 + rr, cy + rr), fill=255)
    _compose(layer, m, GREEN, 0.9, blur=16 + 14 * pulse)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), h / 2, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.84))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((cx - w / 2 + 1.5, cy - h / 2 + 1.5, cx + w / 2 - 1.5, cy + h / 2 - 1.5),
                        h / 2 - 1.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, GREEN, 0.45 + 0.4 * pulse))
    d = ImageDraw.Draw(layer)
    d.ellipse((cx - w / 2 + 36 - rr, cy - rr, cx - w / 2 + 36 + rr, cy + rr), fill=GREEN + (255,))
    d.text((cx - w / 2 + 58, cy + 1), text, font=f, fill=(234, 255, 242, 255), anchor="lm")
    _blit(ov, layer, ox, oy, alpha=a)


# --------------------------------------------------------------------------- blueprint (S2)
BP_SPX = 700.0 / LOOP_H
BP_GX0 = 540.0
BP_GY0 = 1380.0


def _bp_xy(u, v):
    return BP_GX0 + u * BP_SPX, BP_GY0 - v * BP_SPX


def _arc_pts(a0, a1, n):
    return [_bp_xy(*loop_point(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def _bp_glow_stroke(ov, pts, rgb, width, glow, alpha, dash=None, shift=0.0, glow_alpha=None):
    if alpha <= 0.002:
        return
    m, d = _mask((W, H))
    if dash:
        _dashed(d, pts, (1.0, 0.0), (1.0, 0.0), width, dash[0], dash[1], shift=shift, fill=255)
    else:
        d.line(pts, fill=255, width=width, joint="curve")
    if glow > 0:
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(glow / 2.0)), rgb,
                                 alpha * (0.9 if glow_alpha is None else glow_alpha)))
    ov.alpha_composite(_tint(m, rgb, alpha))


def _fan(ov, cx, cy, R, a_mid, half, rgb_in, rgb_out, stroke, alpha, dash, shift, t):
    """Radial fan of radius R centred (cx, cy) around angle a_mid (PIL angles: clockwise, y down)."""
    if half <= 0.001 or alpha <= 0.002:
        return
    m, d = _mask((W, H))
    d.pieslice((cx - R, cy - R, cx + R, cy + R), math.degrees(a_mid - half), math.degrees(a_mid + half), fill=255)
    fan = _rgrad(W, H, cx, cy, R * 0.5, R, [(0.0, rgb_in + (int(0.03 * 255),)), (1.0, rgb_out + (int(0.3 * 255),))])
    fan.putalpha(ImageChops.multiply(fan.getchannel("A"), m))
    if alpha < 0.999:
        fan = _with_alpha(fan, alpha)
    ov.alpha_composite(fan)
    # arc stroke with glow
    n = 48
    pts = [(cx + R * math.cos(a_mid - half + 2 * half * i / n), cy + R * math.sin(a_mid - half + 2 * half * i / n))
           for i in range(n + 1)]
    _bp_glow_stroke(ov, pts, stroke, 6, 24, alpha, glow_alpha=1.0)
    # centre dot
    m, d = _mask((W, H))
    d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=255)
    ov.alpha_composite(_tint(m, stroke, alpha))
    # dashed radius line
    if abs(a_mid - math.pi / 2) < 0.1:
        e = (cx + R * math.sin(half), cy + R * math.cos(half))
    else:
        e = (cx + R * math.sin(half), cy - R * math.cos(half))
    m, d = _mask((W, H))
    _dashed(d, [(cx, cy), e], (1.0, 0.0), (1.0, 0.0), 4, dash[0], dash[1], shift=shift, fill=255)
    ov.alpha_composite(_tint(m, rgb_out, 0.92 * alpha))


def draw_blueprint(ov, t):
    """Opaque 2D side-cutaway board over the S2 placeholder frame (ov is an RGBA copy of bp bg)."""
    # header
    m, d = _mask((W, H))
    d.rounded_rectangle((56, 96, 64, 224), 4, fill=255)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(9)), CYAN, 0.9))
    ov.alpha_composite(_tint(m, CYAN, 1.0))
    d = ImageDraw.Draw(ov)
    _tracked(d, "SIDE VIEW · ONE GENERIC TEARDROP LOOP", 86, 126, 2.6, _font(25), CYAN + (255,))
    title = "Wide bottom, tight top"
    ts = _fit(title, 62, 950)
    m, d = _mask((W, H))
    d.text((84, 204 + 4), title, font=_font(ts), fill=255, anchor="ls")
    _compose(ov, m, (0, 0, 0), 0.45, blur=12)
    ImageDraw.Draw(ov).text((84, 204), title, font=_font(ts), fill=(255, 255, 255, 255), anchor="ls")

    # ghost circle (perfect circle with the same height)
    kg = seg(t, 3.95, 4.4)
    if kg > 0.001:
        cx, cy = _bp_xy(LOOP_CENTER_U, LOOP_H / 2.0)
        R = (LOOP_H / 2.0) * BP_SPX
        m, d = _mask((W, H))
        _dash_ring(d, cx, cy, R, 20, 18, t * 34.0, 5, fill=255)
        a = 0.62 * kg
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(7)), WHITE, 0.7 * a))
        ov.alpha_composite(_tint(m, WHITE, a))

    # bottom fan: big radius, wide sweep
    kb = seg(t, 4.26, 4.74)
    if kb > 0.001:
        Rb = R_BOTTOM * BP_SPX
        cxB, cyB = _bp_xy(0.0, R_BOTTOM)
        _fan(ov, cxB, cyB, Rb, math.pi / 2.0, math.radians(13) * ease_out(kb), (99, 179, 255), (99, 179, 255),
             CYAN, clamp(kb * 1.4), (16, 14), t * 46.0, t)

    # top fan: tight radius, narrow sweep
    kt = seg(t, 5.36, 5.84)
    if kt > 0.001:
        Rt = R_TOP * BP_SPX
        cxT, cyT = _bp_xy(0.0, LOOP_H - R_TOP)
        _fan(ov, cxT, cyT, Rt, -math.pi / 2.0, math.radians(38) * ease_out(kt), (255, 198, 58), (255, 198, 58),
             GOLD, clamp(kt * 1.4), (14, 12), -t * 46.0, t)

    # teardrop profile
    _bp_glow_stroke(ov, _arc_pts(0.0, TAU, 180), (238, 246, 255), 10, 28, 1.0, glow_alpha=0.95)
    if kb > 0.001:
        _bp_glow_stroke(ov, _arc_pts(-0.36, 0.36, 30), CYAN, 11, 30, clamp(kb * 1.5), glow_alpha=1.0)
    if kt > 0.001:
        _bp_glow_stroke(ov, _arc_pts(math.pi - 0.66, math.pi + 0.66, 44), GOLD, 11, 30, clamp(kt * 1.5), glow_alpha=1.0)

    # labels ("~" stands in for the approx sign, which the subset Poppins lacks)
    draw_chip(ov, "WIDE BOTTOM · R ~ 28 m", 540, 1204, BLUE, seg(t, 4.5, 4.85), 0.5, 33)
    draw_chip(ov, "TIGHT TOP · R ~ 12 m", 540, 604, GOLD, seg(t, 5.6, 5.95), 0.5, 33)

    # travelling dot: one lap in 3.5 s
    lap = clamp((t - 3.62) / 3.5)
    if 0.0 < lap < 1.0:
        psi_d = TAU * ease_in_out(lap)
        m, d = _mask((W, H))
        for k in range(11, 0, -1):
            qx, qy = _bp_xy(*loop_point(psi_d - k * 0.05))
            rr = 15.0 - k * 0.75
            d.ellipse((qx - rr, qy - rr, qx + rr, qy + rr), fill=int(255 * (1.0 - k / 12.0) * 0.75))
        qx, qy = _bp_xy(*loop_point(psi_d))
        d.ellipse((qx - 19, qy - 19, qx + 19, qy + 19), fill=255)
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(17)), GOLD, 0.9))
        ov.alpha_composite(_tint(m, GOLD, 1.0))
        m, d = _mask((W, H))
        d.ellipse((qx - 19, qy - 19, qx + 19, qy + 19), fill=255)
        ov.alpha_composite(_tint(m, (255, 233, 168), 1.0))
        m, d = _mask((W, H))
        d.ellipse((qx - 8, qy - 8, qx + 8, qy + 8), fill=255)
        ov.alpha_composite(_tint(m, WHITE, 1.0))


# --------------------------------------------------------------------------- S4 loop outline (side camera)
_S4_PTS = [loop_point(TAU * i / 240.0) for i in range(241)]


def draw_s4_outline(ov, t, frame, f0, f1):
    a = 0.5 * (1.0 - seg(t, 15.6, 15.88))
    if a <= 0.002:
        return
    us = smoother(clamp((frame - f0) / float(f1 - f0)))
    px, py, pz = lerp(73.5, 71.8, us), lerp(3.6, 2.6, us), lerp(13.6, 13.3, us)
    tx, ty, tz = 0.0, lerp(1.0, 0.6, us), 13.1
    fx, fy, fz = tx - px, ty - py, tz - pz
    ln = math.sqrt(fx * fx + fy * fy + fz * fz)
    fx, fy, fz = fx / ln, fy / ln, fz / ln
    # right = fwd x world_up(0, 0, 1)
    rx, ry, rz = fy, -fx, 0.0
    ln = math.sqrt(rx * rx + ry * ry + rz * rz)
    rx, ry, rz = rx / ln, ry / ln, rz / ln
    # up = right x fwd
    ux, uy, uz = ry * fz - rz * fy, rz * fx - rx * fz, rx * fy - ry * fx
    lens = lerp(35.0, 36.4, us)
    tv = 18.0 / lens
    th = tv * (W / float(H))
    pts = []
    for (uu, vv) in _S4_PTS:
        qx, qy, qz = -px, uu - py, vv - pz
        xc = qx * rx + qy * ry + qz * rz
        yc = qx * ux + qy * uy + qz * uz
        zc = qx * fx + qy * fy + qz * fz
        if zc < 0.5:
            continue
        pts.append((W / 2.0 + (xc / zc) / th * (W / 2.0), H / 2.0 - (yc / zc) / tv * (H / 2.0)))
    m = _polyline_mask((W, H), pts, 6)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(7)), WHITE, 0.7 * a))
    ov.alpha_composite(_tint(m, WHITE, a))


# --------------------------------------------------------------------------- end card (S8)
def draw_end_card(ov, t):
    k = smoother(seg(t, END_CARD_T, END_CARD_HOLD))
    if k <= 0.001:
        return
    _blit(ov, _ec_bg(), 0, 0, alpha=k)
    # faint dashed ring behind the type
    m, d = _mask((W, H))
    _dash_ring(d, 540, 1010, 430, 10, 18, t * 20.0, 2, fill=255)
    _blit(ov, _tint(m, (165, 195, 255), 0.11), 0, 0, alpha=k)
    # little teardrop glyph above the type
    m, d = _mask((W, H))
    s = BP_SPX * 0.62
    pts = [(540 + loop_point(TAU * i / 160.0)[0] * s, 452 - loop_point(TAU * i / 160.0)[1] * s) for i in range(161)]
    d.line(pts, fill=255, width=10, joint="curve")
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lay.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(13)), GOLD, 0.95))
    lay.alpha_composite(_tint(m, GOLD, 0.95))
    _blit(ov, lay, 0, 0, alpha=k)

    # brand kicker
    k1 = seg(t, END_CARD_T + 0.02, END_CARD_T + 0.34)
    if k1 > 0.001:
        m, d = _mask((W, 120))
        _tracked(d, "HOW IT ACTUALLY WORKS", 540, 60, 7.0, _font(28), 255, "center")
        _blit(ov, _tint(m, GOLD, 0.95), 0, 820 - 60, alpha=clamp(k1))

    # line 1: "Not a circle."
    k2 = seg(t, END_CARD_T + 0.1, END_CARD_T + 0.42)
    if k2 > 0.001:
        s1 = _fit("Not a circle.", 112, 950)
        f1 = _font(s1)
        oy = 850
        m, d = _mask((W, 260))
        d.text((540, 948 - oy + 8), "Not a circle.", font=f1, fill=255, anchor="ms")
        layer = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
        _compose(layer, m, (0, 0, 0), 0.5, blur=22)
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k2)) * 26.0, alpha=clamp(k2 * 1.8))

    # line 2: "A teardrop." with the gold box wiping in behind "teardrop."
    k3 = seg(t, END_CARD_T + 0.26, END_CARD_T + 0.58)
    if k3 > 0.001:
        s2 = 112.0
        wa, wb, pad = _font(s2).getlength("A "), _font(s2).getlength("teardrop."), 30.0
        if wa + wb + pad * 2 > 990:
            s2 = math.floor((s2 * 990) / (wa + wb + pad * 2))
            wa, wb = _font(s2).getlength("A "), _font(s2).getlength("teardrop.")
        f2 = _font(s2)
        x0 = 540 - (wa + wb + pad * 2) / 2.0
        y2 = 1092.0
        box_x = x0 + wa - 4.0
        box_w = wb + pad * 2 + 8.0
        box_h = s2 * 1.32
        box_y = y2 - s2 * 0.99
        wipe = ease_out(seg(t, END_CARD_T + 0.38, END_CARD_T + 0.8))
        oy = 930
        lw, lh = W, 250
        layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        by = box_y - oy
        if wipe > 0.001:
            m, d = _mask((lw, lh))
            d.rounded_rectangle((box_x, by, box_x + box_w * wipe, by + box_h), 30, fill=255)
            _compose(layer, m, (255, 180, 60), 0.55, blur=34)
            layer.alpha_composite(_tint(m, GOLD, 1.0))
        # "A" + "teardrop." shadows
        m, d = _mask((lw, lh))
        tb = y2 - oy
        d.text((x0, tb + 7), "A", font=f2, fill=255, anchor="ls")
        kt2 = seg(t, END_CARD_T + 0.5, END_CARD_T + 0.76)
        if kt2 > 0.001:
            d.text((x0 + wa + pad, tb + 7), "teardrop.", font=f2, fill=255, anchor="ls")
        _compose(layer, m, (0, 0, 0), 0.5, blur=20)
        m, d = _mask((lw, lh))
        d.text((x0, tb), "A", font=f2, fill=255, anchor="ls")
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        if kt2 > 0.001:
            m, d = _mask((lw, lh))
            d.text((x0 + wa + pad, tb), "teardrop.", font=f2, fill=255, anchor="ls")
            layer.alpha_composite(_tint(m, NAVY, clamp(kt2 * 1.6)))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k3)) * 30.0, alpha=clamp(k3 * 1.8))

    # foot line
    k4 = seg(t, END_CARD_T + 0.55, END_CARD_T + 0.9)
    if k4 > 0.001:
        fs = 24.0
        fw = _font(fs).getlength(EC_FOOT)
        if fw > 1000:
            fs = math.floor((24.0 * 1000) / fw)
        m, d = _mask((W, 80))
        d.text((540, 56), EC_FOOT, font=_font(fs), fill=255, anchor="ms")
        _blit(ov, _tint(m, WHITE, 0.55), 0, 1742 - 56, alpha=clamp(k4))


# --------------------------------------------------------------------------- post
def apply_post(img, frame):
    """Bloom, contrast/saturation, vignette, grain (numpy, seeded by frame)."""
    arr = np.asarray(img).astype(np.float32)
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    s = np.asarray(small).astype(np.float32)
    lum = s.max(axis=2, keepdims=True)
    glow = np.clip((lum - 176.0) / 79.0, 0.0, 1.0) * s
    g_img = Image.fromarray(np.clip(glow, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9))
    g_img = g_img.resize((W, H), Image.BILINEAR)
    g = np.asarray(g_img).astype(np.float32)
    arr = 255.0 - (255.0 - arr) * (255.0 - g * 0.55) / 255.0
    arr = (arr - 128.0) * 1.05 + 128.0
    l = arr.mean(axis=2, keepdims=True)
    arr = l + (arr - l) * 1.08
    arr = arr * _grid()
    rng = np.random.default_rng(frame * 131 + 7)
    noise = rng.normal(0.0, 3.2, size=(H, W, 1)).astype(np.float32)
    arr = arr + noise
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


_VIG = {}


def _grid():
    if "g" not in _VIG:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        rx = (xx - W / 2.0) / (W / 2.0)
        ry = (yy - H / 2.0) / (H / 2.0)
        r = np.sqrt(rx * rx + ry * ry) / 1.4142
        _VIG["g"] = (1.0 - 0.34 * np.clip((r - 0.35) / 0.65, 0.0, 1.0) ** 1.6)[..., None].astype(np.float32)
        del yy, xx, rx, ry, r
    return _VIG["g"]


# --------------------------------------------------------------------------- pipeline
def raw_paths(src, frame):
    shot = shot_at(frame)[0]
    for ext in ("png", "jpg", "jpeg"):
        p = os.path.join(src, "f%04d_%s.%s" % (frame, shot, ext))
        if os.path.exists(p):
            return p
    hits = []
    for ext in ("png", "jpg", "jpeg"):
        hits += glob.glob(os.path.join(src, "f%04d_*.%s" % (frame, ext)))
    return sorted(hits)[0] if hits else None


def compose_frame(frame, src, fx=True):
    shot, f0, f1 = shot_at(frame)
    t = frame / float(FPS)
    # the HUD beat follows the render cut (time-based beats are within 13 ms of the cuts,
    # so a time lookup would flash the previous beat's banner on the first frame of a shot)
    bi = min(6, int(shot[1:]) - 1)
    path = raw_paths(src, frame)
    if path is None:
        raise FileNotFoundError("missing raw frame %d in %s" % (frame, src))
    img = Image.open(path).convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)

    # ---- S2: opaque 2D blueprint board replaces the 3D frame -----------------
    if bi == 1:
        ov = _bp_bg().copy()
        draw_blueprint(ov, t)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 3.9, 4.32))
        return ov.convert("RGB")

    if fx:
        img = apply_post(img, frame)
        # white hit flash on the S4 slam (additive)
        if bi == 3 and t >= 11.62:
            fl = math.exp(-(t - 11.62) / 0.13)
            if fl > 0.004:
                arr = np.asarray(img).astype(np.float32)
                s = 0.5 * fl
                tint = np.array([255.0, 240.0, 225.0], dtype=np.float32)
                arr = arr + (tint - arr) * s
                img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    ov = img.convert("RGBA")
    _blit(ov, _scrim(), 0, 0)

    if t < END_CARD_T:
        if 2 <= bi <= 5:
            draw_gauge(ov, t)
        if bi == 2:
            draw_speed_bar(ov, t)
        if bi == 5:
            draw_pressure_tick(ov, t)
        if bi == 3:
            draw_s4_outline(ov, t, frame, f0, f1)
        gs = gauge_at(t)
        if bi == 3:
            draw_chip(ov, "PERFECT CIRCLE", 336, 1262, RED, seg(t, 11.66, 12.0),
                      0.8 + 0.3 * (gs[3] if gs else 0.0), 36)
        elif bi == 4:
            draw_chip(ov, "WIDE BOTTOM", 330, 1262, CYAN, seg(t, 16.2, 16.55), 0.5, 36)
        elif bi == 5:
            draw_chip(ov, "ALMOST WEIGHTLESS", 540, 1246, GOLD, seg(t, 21.95, 22.3), 0.5, 34)
        elif bi == 6:
            draw_chip(ov, "THE TEARDROP LOOP", 540, 1252, GOLD, seg(t, 26.2, 26.55), 0.5, 34)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 0.4, 0.9))
        draw_banner(ov, bi, t)
    else:
        draw_end_card(ov, t)
        draw_captions(ov, t)
    return ov.convert("RGB")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="compose_frames.py")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--script", default=os.path.join(HERE, "cloud", "script.json"))
    ap.add_argument("--timing", default=os.path.join(HERE, "cloud", "timing.json"))
    ap.add_argument("--only", default="")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=TOTAL - 1)
    ap.add_argument("--quality", type=int, default=93)
    ap.add_argument("--no-fx", action="store_true")
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args(argv)

    if args.timing and os.path.exists(args.timing):
        try:
            with open(args.timing, "r", encoding="utf-8") as fh:
                tm = json.load(fh)
            if tm.get("endCardT") is not None:
                globals()["END_CARD_T"] = float(tm["endCardT"])
        except (OSError, ValueError):
            pass

    os.makedirs(args.out, exist_ok=True)
    if args.only:
        frames = [int(x) for x in args.only.replace(" ", "").split(",") if x]
    else:
        frames = list(range(args.start, args.end + 1))
    done = 0
    for f in frames:
        outp = os.path.join(args.out, "frame_%05d.jpg" % f)
        if args.skip_existing and os.path.exists(outp):
            continue
        img = compose_frame(f, args.src, fx=not args.no_fx)
        img.save(outp, quality=args.quality, subsampling=1)
        done += 1
        if done % 50 == 0:
            print("composed %d/%d (frame %d)" % (done, len(frames), f), flush=True)
    print("COMPOSE DONE %d frame(s) -> %s" % (done, args.out), flush=True)


if __name__ == "__main__":
    main()
