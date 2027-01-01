"""Cloud post-production for film #7, "No Engine. Still Spinning." (the human-powered
mela Ferris wheel, slug why-mela-wheel-spins-no-motor).

Burns the 2D HUD over the frames of squeal/render_frames.py (1080x1920, 30 fps, 924
frames), and over the real hook clip (frames 0-59, loaded from --hookdir, no audio:
"Starting a human-powered Ferris wheel", Clement Bucco-Lechat, CC BY-SA 3.0,
Wikimedia Commons - see assets/hook/CREDIT.txt), series identity
"3D Explainers - the Gold Answer" (docs/series-identity.md).  Light overlay: no
formula chips; every beat opens on a short REAL slice, hard-cuts to the 3D model of the
same step (gold "3D" tag):

  * S1         frames 0-59 real clip, 60-119 raw 3D; banner + captions + foot chip
  * S2         real-vs-3D split board: left half the real clip playing, gold divider,
               right half the 2D blueprint side elevation (rim / 10 spokes / hub / A-frame
               legs / hanging chairs, gold operator spoke + 65 kg, live torque readout)
  * S3         real slice, then 3D with the live torque pill
  * S4         real slice, then 3D with "ONE PUSH - 0 J" vs "PUMPING - about 1.1 kJ" cards
  * S5         real slice, then 3D with the outward-push gauge (operator / rim load)
  * S6         real slice, then 3D with the torque meter and the "No engine - he is one." line
  * S7         real slice, then 3D crane pull-back
  * S8         end card "No engine." / "He is one." + "NEXT TIME: How Indians ride a bike on walls"

Geometry and timing come straight from s_common.py (pure python model, shared with the
Blender scene).  Post: the same bloom + contrast/saturation + vignette + film grain as the
studio films.

Usage:
    python squeal/compose_frames.py --src raw --out final --hookdir hookf \
        --script squeal/cloud/script.json --timing squeal/cloud/timing.json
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
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import s_common as L  # noqa: E402  (pure python: wheel model + timing curves)

FONT_CANDIDATES = [
    os.path.join(HERE, "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "brakes", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "blocks", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "loop", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "pov", "assets", "fonts", "poppins-800.ttf"),
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[0])

FPS = 30
TOTAL = 924
W, H = 1080, 1920
TAU = 6.283185307179586

CUTS = [(0, 120, "S1"), (120, 207, "S2"), (207, 321, "S3"), (321, 453, "S4"),
        (453, 648, "S5"), (648, 738, "S6"), (738, 879, "S7"), (879, 924, "S8")]

# ---- series identity "3D Explainers - the Gold Answer" ------------------------------
SERIES = "3D EXPLAINERS"
EP_TAG = "3D EXPLAINERS \u00b7 No. 07"
GOLD = (255, 198, 58)
CYAN = (143, 233, 255)
BLUE = (99, 179, 255)
RED = (255, 93, 93)
GREEN = (108, 240, 168)
WHITE = (255, 255, 255)
NAVY = (7, 18, 38)
INK = (4, 7, 15)

FOOT = "Illustrative graphics - rounded figures"
EC_FOOT = "Illustrative graphics - rounded figures"

# banner copy per beat (index == shot index): S2 is the blueprint board (no banner)
BANNER = [
    ("MELA FERRIS WHEEL \u00b7 EXPLAINED", "No engine. Still spinning.", GOLD),
    ("THE REAL ONE \u00b7 OUR 3D MODEL", "Just a frame, an axle, chairs.", CYAN),
    ("THE RULE \u00b7 OFF-CENTRE WEIGHT", "His weight is the turning force.", GOLD),
    ("THE TURN \u00b7 NOT A PUSH", "He pumps, like a swing.", GOLD),
    ("THE SQUEEZE \u00b7 PRESSED OUTWARD", "The faster it spins, the harder he grips.", GOLD),
    ("THE PAYOFF \u00b7 HUMAN TORQUE", "No engine. He is one.", GOLD),
    ("YOUR NEXT MELA", "Someone is walking it round.", GOLD),
]

END_CARD_T = 29.30                   # end card enters on the S8 cut (S8 = 879..923)
# REAL -> 3D pattern: each beat opens with REAL_IN frames of the real clip (hook offset per shot),
# then a hard cut to the 3D visualisation of the same step.
REAL_IN = 24
REAL_STARTS = {"S3": 8, "S4": 22, "S5": 34, "S6": 46, "S7": 4}
TAG_X, TAG_Y = 150, 366
TAG_YS = {"S4": 540}   # S4 cards start at y=244, so the tag sits under them
END_CARD_HOLD = END_CARD_T + 0.11
HOOK_CUT = L.HOOK_FRAMES / float(FPS)  # 2.0 s

BEATS = []


def load_beats(script_path, timing_path):
    """BEATS: per beat t0/t1, banner copy, captions [(d0, d1, markup)] from script+timing."""
    with open(script_path, "r", encoding="utf-8") as fh:
        sc = json.load(fh)
    with open(timing_path, "r", encoding="utf-8") as fh:
        tm = json.load(fh)
    out = []
    for i, b in enumerate(sc["beats"]):
        kick, main_txt, acc = BANNER[i]
        windows = tm["beats"][i]["captions"]
        caps = []
        for markup, win in zip(b["captions"], windows):
            caps.append((float(win[0]), float(win[1]), markup))
        assert len(caps) == len(b["captions"]), "caption count mismatch in beat %d" % i
        out.append({"id": "B%d" % i, "t0": float(b["start"]), "t1": float(b["end"]),
                    "kicker": kick, "main": main_txt, "accent": "#%02x%02x%02x" % acc,
                    "accent_rgb": acc, "caps": caps})
    return out


DEFAULT_SCRIPT = os.path.join(HERE, "cloud", "script.json")
DEFAULT_TIMING = os.path.join(HERE, "cloud", "timing.json")
try:
    BEATS[:] = load_beats(DEFAULT_SCRIPT, DEFAULT_TIMING)
except (OSError, ValueError, KeyError, IndexError):
    BEATS[:] = []


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError(frame)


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


def smoother(n):
    k = clamp(n)
    return k * k * k * (k * (k * 6.0 - 15.0) + 10.0)


def bounce_out(n):
    k = clamp(n)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * (k - 1.0) ** 3 + c1 * (k - 1.0) ** 2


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


def _tracked_w(text, spacing, font):
    return sum(font.getlength(c) for c in text) + spacing * max(0, len(text) - 1)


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


def _glow_stroke(ov, pts, rgb, width, glow, alpha, glow_alpha=None):
    if alpha <= 0.002 or len(pts) < 2:
        return
    m, d = _mask((W, H))
    d.line(pts, fill=255, width=width, joint="curve")
    if glow > 0:
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(glow / 2.0)), rgb,
                                 alpha * (0.9 if glow_alpha is None else glow_alpha)))
    ov.alpha_composite(_tint(m, rgb, alpha))


def _arrow_head(d, p, q, size, fill):
    """Triangle arrowhead at point q pointing along p -> q."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    nx, ny = -uy, ux
    tri = [(q[0] + ux * size * 0.55, q[1] + uy * size * 0.55),
           (q[0] - ux * size * 0.45 + nx * size * 0.5, q[1] - uy * size * 0.45 + ny * size * 0.5),
           (q[0] - ux * size * 0.45 - nx * size * 0.5, q[1] - uy * size * 0.45 - ny * size * 0.5)]
    d.polygon(tri, fill=fill)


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


def _bp_bg():
    hit = _CACHE.get("bp")
    if hit is not None:
        return hit
    base = _vgrad(W, H, [(0.0, (7, 22, 46, 255)), (0.5 * H, (10, 31, 62, 255)), (H - 1.0, (4, 11, 26, 255))])
    base.alpha_composite(_rgrad(W, H, 540, 700, 0, 800, [(0.0, (60, 130, 255, 43)), (1.0, (60, 130, 255, 0))]))
    base.alpha_composite(_rgrad(W, H, 540, 940, 0, 520, [(0.0, (255, 198, 58, 20)), (1.0, (255, 198, 58, 0))]))
    mmaj, dmaj = _mask((W, H))
    mmin, dmin = _mask((W, H))
    for x in range(30, W, 60):
        (dmaj if (x - 30) % 240 == 0 else dmin).line((x, 0, x, H), fill=255, width=2)
    for y in range(30, H, 60):
        (dmaj if (y - 30) % 240 == 0 else dmin).line((0, y, W, y), fill=255, width=2)
    base.alpha_composite(_tint(mmaj, (130, 180, 255), 0.12))
    base.alpha_composite(_tint(mmin, (130, 180, 255), 0.05))
    _CACHE["bp"] = base
    return base


def _ec_bg():
    hit = _CACHE.get("ec")
    if hit is not None:
        return hit
    base = _vgrad(W, H, [(0.0, (8, 14, 30, 238)), (0.45 * H, (16, 24, 48, 232)), (H - 1.0, (5, 7, 16, 244))])
    base.alpha_composite(_rgrad(W, H, 200, 560, 0, 760, [(0.0, (230, 120, 52, 60)), (1.0, (230, 120, 52, 0))]))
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
def draw_chip(ov, text, cx, cy, rgb, k, glow=0.0, size=34, fade=1.0):
    if k <= 0.001 or fade <= 0.002:
        return
    f = _font(size)
    w = f.getlength(text) + 56.0
    c = clamp(cx, w / 2 + 22, W - 22 - w / 2)
    yy = clamp(cy, 260, H - 300)
    s = lerp(0.82, 1.0, bounce_out(k))
    a = clamp(k * 1.9) * fade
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


# --------------------------------------------------------------------------- post
def apply_post(img, frame, strength=1.0):
    """Bloom, contrast/saturation, vignette, grain (numpy, seeded by frame)."""
    arr = np.asarray(img).astype(np.float32)
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    s = np.asarray(small).astype(np.float32)
    lum = s.max(axis=2, keepdims=True)
    glow = np.clip((lum - 176.0) / 79.0, 0.0, 1.0) * s
    g_img = Image.fromarray(np.clip(glow, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9))
    g_img = g_img.resize((W, H), Image.BILINEAR)
    g = np.asarray(g_img).astype(np.float32)
    arr = 255.0 - (255.0 - arr) * (255.0 - g * 0.55 * strength) / 255.0
    arr = (arr - 128.0) * (1.0 + 0.05 * strength) + 128.0
    l = arr.mean(axis=2, keepdims=True)
    arr = l + (arr - l) * (1.0 + 0.08 * strength)
    arr = arr * _grid()
    rng = np.random.default_rng(frame * 131 + 7)
    noise = rng.normal(0.0, 3.2 * strength, size=(H, W, 1)).astype(np.float32)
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


# --------------------------------------------------------------------------- S2 real vs 3D split
BD_SC = 48.0                                    # px per metre for the 3D half
BD_CX, BD_HUB_Y, BD_GY = 810.0, 940.0, 1240.0   # wheel centre x, hub y, ground y (right half)
BD_R = L.R * BD_SC                              # 220.8
_SPLIT_X = 540


def _split_scrim():
    hit = _CACHE.get("split_scrim")
    if hit is not None:
        return hit
    arr = np.zeros((H, _SPLIT_X, 4), dtype=np.uint8)
    y0 = 1150
    ys = np.arange(y0, H, dtype=np.float32)
    pp = (ys - y0) / float(H - 1 - y0)
    a = np.interp(pp, [0.0, 0.4, 1.0], [0.0, 0.42, 0.8])
    arr[y0:, :, 0] = 3
    arr[y0:, :, 1] = 8
    arr[y0:, :, 2] = 18
    arr[y0:, :, 3] = np.clip(a * 255.0, 0, 255).astype(np.uint8)[:, None]
    _CACHE["split_scrim"] = Image.fromarray(arr, "RGBA")
    return _CACHE["split_scrim"]


def _split_tag(ov, text, cx, cy, rgb, k):
    if k <= 0.001:
        return
    f = _font(30)
    w = f.getlength(text) + 52.0
    h = 54.0
    lay = Image.new("RGBA", (int(w) + 40, int(h) + 40), (0, 0, 0, 0))
    m, d = _mask(lay.size)
    d.rounded_rectangle((20, 20, 20 + w, 20 + h), h / 2, fill=255)
    lay.alpha_composite(_tint(m, (6, 14, 32), 0.78))
    m, d = _mask(lay.size)
    d.rounded_rectangle((22, 22, 18 + w, 18 + h), h / 2 - 2, outline=255, width=4)
    lay.alpha_composite(_tint(m, rgb, 0.95))
    ImageDraw.Draw(lay).text((20 + w / 2.0, 20 + h / 2.0 + 1), text, font=f, fill=rgb + (255,), anchor="mm")
    _blit(ov, lay, cx - lay.width / 2.0, cy - lay.height / 2.0 + (1.0 - ease_out(clamp(k))) * 8.0,
          alpha=clamp(k * 1.8))


def _flash_fade(ov, cx, cy, rgb, k):
    """Fade the tag already drawn at (cx, cy): redraw a soft dark scrim cannot undo pixels,
    so this simply draws a shrinking accent underline instead."""
    if k <= 0.01:
        return
    d = ImageDraw.Draw(ov)
    w = 92.0 * k
    d.rounded_rectangle((cx - w / 2.0, cy + 34, cx + w / 2.0, cy + 41), 3, fill=rgb + (int(255 * k),))


def draw_board(ov, t, frame=None, hookdir=None):
    """S2: the real hook footage (left half) playing beside the live 3D model (right half)."""
    psi = L.phase(t)
    tau = L.torque(psi)

    # left half: real clip, centre-left crop, filling the panel
    if hookdir is None or frame is None:
        raise ValueError("S2 comparison needs --hookdir and the frame index")
    hidx = (frame - 120) % L.HOOK_FRAMES
    hp = hook_path(hookdir, hidx)
    if hp is None:
        raise FileNotFoundError("missing hook frame %d in %s" % (hidx, hookdir))
    hf = Image.open(hp).convert("RGB")
    if hf.size != (W, H):
        hf = hf.resize((W, H), Image.LANCZOS)
    x0 = 150
    ov.paste(hf.crop((x0, 0, x0 + _SPLIT_X, H)), (0, 0))
    _blit(ov, _split_scrim(), 0, 0)

    # gold divider
    m, d = _mask((W, H))
    d.line((540, 0, 540, H), fill=255, width=10)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), GOLD, 0.55))
    d = ImageDraw.Draw(ov)
    d.line((540, 0, 540, H), fill=GOLD + (255,), width=5)

    # right half: 3D model
    hx, hy, gy, R = BD_CX, BD_HUB_Y, BD_GY, BD_R
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.line((560, gy, 1062, gy), fill=(170, 198, 240, 255), width=4)
    for gx in range(572, 1058, 26):
        d.line((gx, gy + 4, gx - 14, gy + 22), fill=(130, 160, 205, 120), width=2)
    leg_col = (150, 190, 245, 255)
    for sx in (-1.0, 1.0):
        d.line([(hx + sx * L.LEG_HALF * BD_SC, gy - 4), (hx, hy)], fill=leg_col, width=9)
        d.rounded_rectangle((hx + sx * L.LEG_HALF * BD_SC - 17, gy - 11,
                             hx + sx * L.LEG_HALF * BD_SC + 17, gy), 4, fill=leg_col)
    zt = 2.3
    xt = L.LEG_HALF * (1.0 - zt / L.HUB_Z) * BD_SC
    d.line((hx - xt, gy - zt * BD_SC, hx + xt, gy - zt * BD_SC), fill=leg_col, width=6)
    _blit(ov, lay, 0, 0)

    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.ellipse((hx - 2.55 * BD_SC, hy - 2.55 * BD_SC, hx + 2.55 * BD_SC, hy + 2.55 * BD_SC),
              outline=(220, 152, 128, 120), width=3)
    piv = []
    for k in range(L.N_CHAIRS):
        a = TAU * k / L.N_CHAIRS - psi
        px, py = hx + R * math.cos(a), hy - R * math.sin(a)
        piv.append((px, py))
        if k != 0:
            d.line((hx + 0.44 * BD_SC * math.cos(a), hy - 0.44 * BD_SC * math.sin(a), px, py),
                   fill=(244, 228, 198, 210), width=4)
    d.ellipse((hx - R, hy - R, hx + R, hy + R), outline=(244, 228, 198, 255), width=7)
    ax_, az_ = math.cos(psi), -math.sin(psi)
    d.line((hx, hy, hx + (L.R - 0.1) * BD_SC * ax_, hy + (L.R - 0.1) * BD_SC * az_),
           fill=GOLD + (255,), width=9)
    for (px, py) in piv:
        top = py + 0.42 * BD_SC
        bot = py + L.CHAIR_HANG * BD_SC
        hw = 0.5 * L.CHAIR_W * BD_SC
        d.line((px, py, px, top), fill=(244, 228, 198, 255), width=3)
        d.rounded_rectangle((px - hw, top, px + hw, bot), 6, fill=(60, 32, 84, 235),
                            outline=(244, 228, 198, 255), width=3)
        d.line((px - hw + 3, top + 3, px + hw - 3, top + 3), fill=GOLD + (255,), width=4)
    d.ellipse((hx - 24, hy - 24, hx + 24, hy + 24), fill=GOLD + (255,), outline=INK + (255,), width=4)
    d.ellipse((hx - 9, hy - 9, hx + 9, hy + 9), fill=NAVY + (255,))
    _blit(ov, lay, 0, 0)

    # operator dot + weight arrow + 65 kg
    owx, owz = L.operator_world(psi)
    ox_, oy_ = hx + owx * BD_SC, hy - owz * BD_SC
    m, d = _mask((W, H))
    d.ellipse((ox_ - 26, oy_ - 26, ox_ + 26, oy_ + 26), fill=255)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(12)), GOLD, 0.95))
    d = ImageDraw.Draw(ov)
    d.ellipse((ox_ - 13, oy_ - 13, ox_ + 13, oy_ + 13), fill=GOLD + (255,), outline=INK + (255,), width=4)
    m, d = _mask((W, H))
    d.line((ox_, oy_ + 18, ox_, oy_ + 64), fill=255, width=6)
    _arrow_head(d, (ox_, oy_ + 18), (ox_, oy_ + 76), 22.0, 255)
    ov.alpha_composite(_tint(m, (255, 244, 210), 0.9))
    ImageDraw.Draw(ov).text((ox_ + 18, oy_ + 60), "65 kg", font=_font(22), fill=(255, 244, 210, 235), anchor="ls")

    # tags + live readout
    kt = seg(t, 4.04, 4.30)
    _split_tag(ov, "REAL", 150, 372, WHITE, kt)
    _split_tag(ov, "3D MODEL", 810, 372, GOLD, kt)
    kr = seg(t, 4.10, 4.42)
    if kr > 0.001:
        a = clamp(kr * 1.8)
        lay = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        tcol = GOLD if tau >= 0 else (196, 214, 240)
        cyv = 116
        m, d2 = _mask((W, 260))
        d2.text((810, cyv + 5), "%+.1f kN\u00b7m" % (tau / 1000.0), font=_font(80), fill=255, anchor="ms")
        _compose(lay, m, (0, 0, 0), 0.5, blur=14)
        d = ImageDraw.Draw(lay)
        d.text((810, cyv), "%+.1f kN\u00b7m" % (tau / 1000.0), font=_font(80), fill=tcol + (255,), anchor="ms")
        _tracked(d, "drives the wheel" if tau >= 0 else "resists the wheel", 810, cyv + 48, 1.8, _font(26),
                 (210, 224, 248, 240), "center")
        _blit(ov, lay, 0, 520, alpha=a)


# --------------------------------------------------------------------------- S7 real-clip inset
def draw_real_pip(ov, frame, t, hookdir):
    """Small rounded inset of the real hook clip playing over the S7 pull-back."""
    if hookdir is None:
        return
    k_in = ease_out(seg(t, 24.80, 25.16))
    k_out = 1.0 - smoother(seg(t, 29.00, 29.28))
    a = clamp(k_in * 1.8) * k_out
    if a <= 0.002:
        return
    hidx = (frame - 738) % L.HOOK_FRAMES
    hp = hook_path(hookdir, hidx)
    if hp is None:
        return
    hf = Image.open(hp).convert("RGB")
    if hf.size != (W, H):
        hf = hf.resize((W, H), Image.LANCZOS)
    pw, ph = 318, 565
    x = int(706 + (1.0 - k_in) * 60)
    y = 344
    # crop a 9:16 window from the real frame that keeps the wheel cages in view
    cw = int(H * pw / float(ph))
    cx0 = clamp(420 - cw // 2, 0, W - cw)
    crop = hf.crop((cx0, 0, cx0 + cw, H)).resize((pw, ph), Image.LANCZOS)
    m = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, pw - 1, ph - 1), 34, fill=255)
    pad = 70
    lw, lh = pw + 2 * pad, ph + 2 * pad
    lay = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    ms, ds = _mask((lw, lh))
    ds.rounded_rectangle((pad - 6, pad - 6 + 12, pad + pw + 6, pad + ph + 18), 42, fill=255)
    _compose(lay, ms, (0, 0, 0), 0.55, blur=30)
    lay.paste(crop, (pad, pad), m)
    mr, dr = _mask((lw, lh))
    dr.rounded_rectangle((pad - 3, pad - 3, pad + pw + 2, pad + ph + 2), 37, outline=255, width=7)
    lay.alpha_composite(_tint(mr, GOLD, 0.98))
    # small gold tag bottom-left inside the inset
    tg_w, tg_h = 118.0, 46.0
    mt, dt = _mask((lw, lh))
    dt.rounded_rectangle((pad + 16, pad + ph - 16 - tg_h, pad + 16 + tg_w, pad + ph - 16), tg_h / 2, fill=255)
    lay.alpha_composite(_tint(mt, GOLD, 0.98))
    ImageDraw.Draw(lay).text((pad + 16 + tg_w / 2.0, pad + ph - 16 - tg_h / 2.0 + 1), "REAL",
                             font=_font(27), fill=NAVY + (255,), anchor="mm")
    _blit(ov, lay, x - pad, y - pad, alpha=a)


# --------------------------------------------------------------------------- S3 live torque pill
def draw_pill(ov, text, sub, cx, cy, rgb, k, alpha=1.0, size=44, w=None):
    if k <= 0.001 or alpha <= 0.002:
        return
    f = _font(size)
    fs = _font(24)
    tw = max(f.getlength(text), _tracked_w(sub, 1.6, fs))
    pw = max(w or 0, tw + 92.0)
    ph = 132.0
    px, py = int(cx - pw / 2.0), int(cy - ph / 2.0)
    lw, lh = int(pw) + 56, int(ph) + 56
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((28, 28 + 8, 28 + pw, 28 + ph + 8), 34, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=22)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((28, 28, 28 + pw, 28 + ph), 34, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.82))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((28 + 2, 28 + 2, 28 + pw - 2, 28 + ph - 2), 32, outline=255, width=3)
    layer.alpha_composite(_tint(m, rgb, 0.85))
    d = ImageDraw.Draw(layer)
    d.text((28 + pw / 2.0, 28 + 68), text, font=f, fill=rgb + (255,), anchor="mm")
    _tracked(d, sub, 28 + pw / 2.0, 28 + 112, 1.6, fs, (210, 224, 248, 235), "center")
    rise = (1.0 - ease_out(clamp(k))) * 10.0
    _blit(ov, layer, px - 28, py - 28 + rise, alpha=clamp(k * 1.8) * alpha)


# --------------------------------------------------------------------------- S4 cards + chips
def _card(ov, x0, y0, x1, y1, head, big, sub, rgb, k, dim=1.0, strike=0.0):
    if k <= 0.001:
        return
    cw, ch = x1 - x0, y1 - y0
    layer = Image.new("RGBA", (cw + 48, ch + 48), (0, 0, 0, 0))
    m, d = _mask(layer.size)
    d.rounded_rectangle((24, 24 + 8, 24 + cw, 24 + ch + 8), 34, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=22)
    m, d = _mask(layer.size)
    d.rounded_rectangle((24, 24, 24 + cw, 24 + ch), 34, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.84))
    m, d = _mask(layer.size)
    d.rounded_rectangle((26, 26, 24 + cw - 2, 24 + ch - 2), 32, outline=255, width=4)
    layer.alpha_composite(_tint(m, rgb, 0.95))
    d = ImageDraw.Draw(layer)
    _tracked(d, head, 24 + 34, 24 + 52, 2.6, _font(26), rgb + (255,))
    d.text((24 + cw / 2.0, 24 + 132), big, font=_font(84), fill=WHITE + (255,), anchor="mm")
    d.text((24 + cw / 2.0, 24 + 212), sub, font=_font(27), fill=(210, 224, 248, 235), anchor="mm")
    if strike > 0.01:
        m, d = _mask(layer.size)
        sw = int((cw - 90) * strike)
        d.line((24 + 45, 24 + 132, 24 + 45 + sw, 24 + 132), fill=255, width=12)
        layer.alpha_composite(_tint(m, RED, 0.95))
    _blit(ov, layer, x0 - 24, y0 - 24, alpha=clamp(k * 1.8) * dim)


def draw_s4(ov, t):
    tau = L.torque(L.phase(t))
    # red wrong-guess card arrives on "just pushes it", is struck once the gold card lands
    k_red = seg(t, 11.52, 11.82)
    dim_red = 1.0 - 0.45 * smoother(seg(t, 12.42, 12.72))
    strike = ease_out(seg(t, 12.42, 12.72))
    _card(ov, 56, 244, 528, 246 + 246, "ONE PUSH", "0 J", "net work per turn", RED, k_red, dim_red, strike)
    k_gold = seg(t, 12.42, 12.74)
    _card(ov, 552, 244, 1024, 246 + 246, "PUMPING", "~ 1.1 kJ", "net work per turn", GOLD, k_gold, 1.0, 0.0)


# --------------------------------------------------------------------------- S5 outward gauge
def _gbar(d, x0, x1, cy, fill, rgb, h=34):
    r = h / 2.0
    d.rounded_rectangle((x0, cy - r, x1, cy + r), r, fill=(34, 52, 88, 255), outline=(150, 180, 230, 120), width=2)
    if fill > 0.002:
        xe = max(x0 + h, x0 + (x1 - x0) * clamp(fill))
        d.rounded_rectangle((x0, cy - r, xe, cy + r), r, fill=rgb + (255,))


def draw_gauge(ov, t, show=1.0):
    if show <= 0.002:
        return
    om = L.omega(t)
    r = L.op_radius(L.phase(t))
    g_op = L.outward_g(om, r)
    g_rim = L.rim_g(om)
    v = L.rim_speed(om)
    rpm = om * 60.0 / TAU
    PW, PH = 940, 252
    layer = Image.new("RGBA", (PW + 72, PH + 72), (0, 0, 0, 0))
    m, d = _mask(layer.size)
    d.rounded_rectangle((36, 36 + 8, 36 + PW, 36 + PH + 8), 40, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=24)
    m, d = _mask(layer.size)
    d.rounded_rectangle((36, 36, 36 + PW, 36 + PH), 40, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.82))
    m, d = _mask(layer.size)
    d.rounded_rectangle((37.5, 37.5, 36 + PW - 1.5, 36 + PH - 1.5), 38.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.16))
    d = ImageDraw.Draw(layer)
    ox = 36
    _tracked(d, "PRESSED OUTWARD", ox + 44, ox + 52, 2.8, _font(24), CYAN + (255,))
    _tracked(d, "%.0f rpm \u00b7 rim %.1f m/s" % (rpm, v), ox + PW - 44, ox + 52, 1.8, _font(24),
             (210, 224, 248, 235), "right")
    bx0, bx1 = ox + 290, ox + PW - 206
    # row 1: operator (own scale: 0 .. 1.6 g)
    cy1 = ox + 116
    d.text((ox + 44, cy1 + 10), "OPERATOR", font=_font(28), fill=WHITE + (255,), anchor="ls")
    _gbar(d, bx0, bx1, cy1, (g_op / 1.6) * ease_out(seg(t, 16.06, 16.72)), GOLD)
    for gv in (0.5, 1.0, 1.5):
        xt = bx0 + (bx1 - bx0) * gv / 1.6
        d.line((xt, cy1 + 22, xt, cy1 + 30), fill=(170, 196, 240, 200), width=3)
    d.text((ox + PW - 44, cy1 + 18), "%.1f g" % g_op, font=_font(54), fill=GOLD + (255,), anchor="rs")
    # row 2: rim (0 .. 4 g)
    cy2 = ox + 190
    d.text((ox + 44, cy2 + 10), "RIM LOAD", font=_font(28), fill=WHITE + (255,), anchor="ls")
    _gbar(d, bx0, bx1, cy2, (g_rim / 4.0) * ease_out(seg(t, 16.16, 16.82)), BLUE)
    for gv in (1.0, 2.0, 3.0):
        xt = bx0 + (bx1 - bx0) * gv / 4.0
        d.line((xt, cy2 + 22, xt, cy2 + 30), fill=(170, 196, 240, 200), width=3)
    d.text((ox + PW - 44, cy2 + 18), "%.1f g" % g_rim, font=_font(54), fill=BLUE + (255,), anchor="rs")
    _blit(ov, layer, 70 - 36, 1016 - 36, alpha=show)


# --------------------------------------------------------------------------- S6 torque meter
def draw_torque_meter(ov, t, show=1.0):
    if show <= 0.002:
        return
    psi = L.phase(t)
    tau = L.torque(psi)
    tmax = L.M_OP * L.G * L.R_MAX          # 1817 N m
    PW, PH = 940, 258
    layer = Image.new("RGBA", (PW + 72, PH + 72), (0, 0, 0, 0))
    m, d = _mask(layer.size)
    d.rounded_rectangle((36, 36 + 8, 36 + PW, 36 + PH + 8), 40, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=24)
    m, d = _mask(layer.size)
    d.rounded_rectangle((36, 36, 36 + PW, 36 + PH), 40, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.82))
    m, d = _mask(layer.size)
    d.rounded_rectangle((37.5, 37.5, 36 + PW - 1.5, 36 + PH - 1.5), 38.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.16))
    d = ImageDraw.Draw(layer)
    ox = 36
    _tracked(d, "TORQUE ON THE AXLE", ox + 44, ox + 52, 2.8, _font(24), CYAN + (255,))
    x0, x1 = ox + 70, ox + PW - 70
    cx = (x0 + x1) / 2.0
    cy = ox + 120
    # axis with tick marks
    d.rounded_rectangle((x0, cy - 5, x1, cy + 5), 5, fill=(34, 52, 88, 255))
    for i in range(-4, 5):
        xt = cx + (x1 - cx) * i / 4.0
        d.line((xt, cy - 24, xt, cy + 24), fill=(150, 180, 230, 160), width=3)
    d.line((cx, cy - 34, cx, cy + 34), fill=(220, 232, 252, 235), width=4)
    # filled bar from zero to the live torque, gold when driving (right), pale blue when resisting
    k = clamp(abs(tau) / tmax)
    xe = cx + (x1 - cx) * (tau / tmax)
    col = GOLD if tau >= 0 else (150, 190, 245)
    if abs(xe - cx) > 4:
        xa, xb = min(cx, xe), max(cx, xe)
        m, d2 = _mask(layer.size)
        d2.rounded_rectangle((xa, cy - 15, xb, cy + 15), 15, fill=255)
        layer.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), col, 0.75))
        layer.alpha_composite(_tint(m, col, 1.0))
    # needle
    m, d2 = _mask(layer.size)
    d2.line((cx, cy - 40, xe, cy - 40), fill=255, width=6)
    d2.polygon([(xe, cy - 28), (xe - 16, cy - 52), (xe + 16, cy - 52)], fill=255)
    layer.alpha_composite(_tint(m, WHITE, 0.95))
    d = ImageDraw.Draw(layer)
    d.text((x0, cy + 66), "resists", font=_font(24), fill=(170, 196, 240, 230), anchor="ls")
    d.text((x1, cy + 66), "drives", font=_font(24), fill=GOLD + (235,), anchor="rs")
    d.text((cx, cy + 78), "%+.2f kN\u00b7m" % (tau / 1000.0), font=_font(50), fill=WHITE + (255,), anchor="ms")
    # net-positive arrow along the bottom
    ny = ox + PH - 24
    m, d2 = _mask(layer.size)
    d2.line((x0 + 24, ny, x1 - 64, ny), fill=255, width=10)
    _arrow_head(d2, (x0 + 24, ny), (x1 - 20, ny), 36.0, 255)
    layer.alpha_composite(_tint(m, GOLD, 0.95))
    _blit(ov, layer, 70 - 36, 1030 - 36, alpha=show)


# --------------------------------------------------------------------------- end card (S8)
EC_L1 = "No engine."
EC_L2A = "He "
EC_L2B = "is one."


def _wheel_glyph():
    """Cached gold wheel glyph: rim ring, 10 spokes, operator spoke with the rider dot at
    mid-radius near 3 o'clock (so the dot's own mask sits on top of the spoke)."""
    hit = _CACHE.get("wheel_glyph")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    cx, cy, r = 540, 496, 88
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=12)
    for k in range(L.N_CHAIRS):
        a = TAU * k / L.N_CHAIRS
        d.line((cx + 0.16 * r * math.cos(a), cy - 0.16 * r * math.sin(a),
                cx + (r - 4) * math.cos(a), cy - (r - 4) * math.sin(a)), fill=255, width=6)
    # operator spoke (local angle 0 at 3 o'clock)
    d.line((cx, cy, cx + r, cy), fill=255, width=12)
    # A-frame legs
    d.line((cx - 66, cy + 118, cx, cy), fill=255, width=9)
    d.line((cx + 66, cy + 118, cx, cy), fill=255, width=9)
    d.line((cx - 92, cy + 118, cx + 92, cy + 118), fill=255, width=9)
    _CACHE["wheel_glyph"] = m
    return m


def _wheel_dot_mask():
    hit = _CACHE.get("wheel_op_dot")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    cx, cy = 540, 496
    ox = cx + 0.52 * 88
    d.ellipse((ox - 19, cy - 19, ox + 19, cy + 19), fill=255)
    d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=255)
    _CACHE["wheel_op_dot"] = m
    return m


def draw_end_card(ov, t):
    T = END_CARD_T
    k = smoother(seg(t, T, END_CARD_HOLD))
    if k <= 0.001:
        return
    _blit(ov, _ec_bg(), 0, 0, alpha=k)
    # faint dashed ring behind the type
    m, d = _mask((W, H))
    _dash_ring(d, 540, 1010, 430, 10, 18, t * 20.0, 2, fill=255)
    _blit(ov, _tint(m, (165, 195, 255), 0.11), 0, 0, alpha=k)
    # gold wheel glyph above the type
    gm = _wheel_glyph()
    dm = _wheel_dot_mask()
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lay.alpha_composite(_tint(gm.filter(ImageFilter.GaussianBlur(13)), GOLD, 0.95))
    lay.alpha_composite(_tint(gm, GOLD, 0.95))
    lay.alpha_composite(_tint(dm.filter(ImageFilter.GaussianBlur(10)), (255, 242, 200), 0.9))
    lay.alpha_composite(_tint(dm, (255, 244, 206), 1.0))
    _blit(ov, lay, 0, 0, alpha=k)

    # wordmark kicker
    k1 = seg(t, T + 0.02, T + 0.20)
    if k1 > 0.001:
        m, d = _mask((W, 120))
        _tracked(d, EP_TAG, 540, 60, 7.0, _font(28), 255, "center")
        _blit(ov, _tint(m, GOLD, 0.95), 0, 820 - 60, alpha=clamp(k1))

    # line 1: "No engine."
    k2 = seg(t, T + 0.04, T + 0.24)
    if k2 > 0.001:
        s1 = _fit(EC_L1, 112, 950)
        f1 = _font(s1)
        oy = 850
        m, d = _mask((W, 260))
        d.text((540, 948 - oy + 8), EC_L1, font=f1, fill=255, anchor="ms")
        layer = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
        _compose(layer, m, (0, 0, 0), 0.5, blur=22)
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k2)) * 26.0, alpha=clamp(k2 * 1.8))

    # line 2: "He is one." with the gold box wiping in behind "is one."
    k3 = seg(t, T + 0.12, T + 0.32)
    if k3 > 0.001:
        s2 = 112.0
        wa, wb, pad = _font(s2).getlength(EC_L2A), _font(s2).getlength(EC_L2B), 30.0
        if wa + wb + pad * 2 > 990:
            s2 = math.floor((s2 * 990) / (wa + wb + pad * 2))
            wa, wb = _font(s2).getlength(EC_L2A), _font(s2).getlength(EC_L2B)
        f2 = _font(s2)
        x0 = 540 - (wa + wb + pad * 2) / 2.0
        y2 = 1092.0
        box_x = x0 + wa - 4.0
        box_w = wb + pad * 2 + 8.0
        box_h = s2 * 1.32
        box_y = y2 - s2 * 0.99
        wipe = ease_out(seg(t, T + 0.20, T + 0.45))
        oy = 930
        lw, lh = W, 250
        layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        by = box_y - oy
        if wipe > 0.001:
            m, d = _mask((lw, lh))
            d.rounded_rectangle((box_x, by, box_x + box_w * wipe, by + box_h), 30, fill=255)
            _compose(layer, m, (255, 180, 60), 0.55, blur=34)
            layer.alpha_composite(_tint(m, GOLD, 1.0))
        m, d = _mask((lw, lh))
        tb = y2 - oy
        d.text((x0, tb + 7), EC_L2A, font=f2, fill=255, anchor="ls")
        kt2 = seg(t, T + 0.26, T + 0.42)
        if kt2 > 0.001:
            d.text((x0 + wa + pad, tb + 7), EC_L2B, font=f2, fill=255, anchor="ls")
        _compose(layer, m, (0, 0, 0), 0.5, blur=20)
        m, d = _mask((lw, lh))
        d.text((x0, tb), EC_L2A, font=f2, fill=255, anchor="ls")
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        if kt2 > 0.001:
            m, d = _mask((lw, lh))
            d.text((x0 + wa + pad, tb), EC_L2B, font=f2, fill=255, anchor="ls")
            layer.alpha_composite(_tint(m, NAVY, clamp(kt2 * 1.6)))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k3)) * 30.0, alpha=clamp(k3 * 1.8))

    # rehook: next episode promise
    k5 = seg(t, T + 0.36, T + 0.58)
    if k5 > 0.001:
        a5 = clamp(k5 * 1.8) * k
        rise = (1.0 - ease_out(k5)) * 18.0
        lw, lh = W, 300
        oy = 1190
        lay = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        # gold pill "NEXT TIME"
        fk = _font(28)
        kw = _tracked_w("NEXT TIME", 3.0, fk) + 64.0
        kh = 54.0
        kx, ky = 540 - kw / 2.0, 34.0
        mk, dk = _mask((lw, lh))
        dk.rounded_rectangle((kx, ky, kx + kw, ky + kh), kh / 2, fill=255)
        lay.alpha_composite(_tint(mk.filter(ImageFilter.GaussianBlur(12)), (255, 180, 60), 0.55))
        lay.alpha_composite(_tint(mk, GOLD, 1.0))
        dl = ImageDraw.Draw(lay)
        _tracked(dl, "NEXT TIME", 540, ky + kh / 2.0 + 10, 3.0, fk, NAVY + (255,), "center")
        # two-tone line
        p1, p2 = "How Indians ride a ", "bike on walls"
        size = 56.0
        f = _font(size)
        wt = f.getlength(p1) + f.getlength(p2)
        if wt > 980:
            size = math.floor(size * 980 / wt)
            f = _font(size)
            wt = f.getlength(p1) + f.getlength(p2)
        xs = 540 - wt / 2.0
        by = 206.0
        m, d = _mask((lw, lh))
        d.text((xs, by + 5), p1 + p2, font=f, fill=255, anchor="ls")
        _compose(lay, m, (0, 0, 0), 0.5, blur=16)
        dl = ImageDraw.Draw(lay)
        dl.text((xs, by), p1, font=f, fill=WHITE + (255,), anchor="ls")
        dl.text((xs + f.getlength(p1), by), p2, font=f, fill=GOLD + (255,), anchor="ls")
        _blit(ov, lay, 0, oy + rise, alpha=a5)

    # foot line
    k4 = seg(t, T + 0.32, T + 0.60)
    if k4 > 0.001:
        fs = 24.0
        fw = _font(fs).getlength(EC_FOOT)
        if fw > 1000:
            fs = math.floor((24.0 * 1000) / fw)
        m, d = _mask((W, 80))
        d.text((540, 56), EC_FOOT, font=_font(fs), fill=255, anchor="ms")
        _blit(ov, _tint(m, WHITE, 0.55), 0, 1742 - 56, alpha=clamp(k4))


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


def hook_path(hookdir, frame):
    if not hookdir:
        return None
    for pat in ("frame_%05d.png", "frame_%05d.jpg", "hook_%05d.png", "hook_%05d.jpg"):
        p = os.path.join(hookdir, pat % frame)
        if os.path.exists(p):
            return p
    return None


def compose_frame(frame, src, hookdir=None, fx=True):
    shot, f0, f1 = shot_at(frame)
    t = frame / float(FPS)
    bi = min(6, int(shot[1:]) - 1)

    # ---- REAL -> 3D: the beat opens on the actual clip, then cuts to 3D ----------
    if shot in REAL_STARTS and frame < f0 + REAL_IN:
        hidx = (REAL_STARTS[shot] + (frame - f0)) % L.HOOK_FRAMES
        path = hook_path(hookdir, hidx)
        if path is None:
            raise FileNotFoundError("missing hook frame %d in %s" % (hidx, hookdir))
        img = Image.open(path).convert("RGB")
        if img.size != (W, H):
            img = img.resize((W, H), Image.LANCZOS)
        if fx:
            img = apply_post(img, frame, strength=0.75)
        ov = img.convert("RGBA")
        _blit(ov, _scrim(), 0, 0)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, 1.0)
        draw_banner(ov, bi, t)
        _split_tag(ov, "REAL", TAG_X, TAG_Y, WHITE, 1.0)
        return ov.convert("RGB")

    # ---- S2: real-vs-3D split replaces the 3D frame -----------------------------
    if shot == "S2":
        ov = _bp_bg().copy()
        draw_board(ov, t, frame=frame, hookdir=hookdir)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 3.92, 4.34))
        return ov.convert("RGB")

    if frame < L.HOOK_FRAMES:
        path = hook_path(hookdir, frame)
        if path is None:
            raise FileNotFoundError("missing hook frame %d in %s" % (frame, hookdir))
        img = Image.open(path).convert("RGB")
        if img.size != (W, H):
            img = img.resize((W, H), Image.LANCZOS)
        if fx:
            img = apply_post(img, frame, strength=0.6)
        ov = img.convert("RGBA")
        _blit(ov, _scrim(), 0, 0)
        draw_captions(ov, t)
        draw_banner(ov, bi, t)
        draw_foot_chip(ov, t, seg(t, 2.05, 2.45))
        return ov.convert("RGB")

    path = raw_paths(src, frame)
    if path is None:
        raise FileNotFoundError("missing raw frame %d in %s" % (frame, src))
    img = Image.open(path).convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)

    if fx:
        img = apply_post(img, frame)

    ov = img.convert("RGBA")
    _blit(ov, _scrim(), 0, 0)

    if t < END_CARD_T:
        if shot == "S3":
            tau = L.torque(L.phase(t))
            draw_pill(ov, "%+.2f kN\u00b7m" % (tau / 1000.0),
                      "drives the wheel" if tau >= 0 else "resists the wheel",
                      540, 1146, GOLD if tau >= 0 else (170, 200, 245),
                      seg(t, 7.80, 8.08), smoother(seg(t, 7.80, 8.08)) * (1.0 - smoother(seg(t, 10.48, 10.70))), 44)
        elif shot == "S4":
            draw_s4(ov, t)
        elif shot == "S5":
            draw_gauge(ov, t, smoother(seg(t, 15.94, 16.28)) * (1.0 - smoother(seg(t, 21.24, 21.58))))
        elif shot == "S6":
            draw_torque_meter(ov, t, smoother(seg(t, 22.30, 22.60)) * (1.0 - smoother(seg(t, 24.32, 24.58))))
        elif shot == "S7":
            pass
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 2.05, 2.45) if shot == "S1" else 1.0)
        draw_banner(ov, bi, t)
        # "3D" tag flash when the cut from the real clip lands
        if shot == "S1":
            dk = 1.0 - seg(t, 2.0, 2.85)
            if dk > 0.01:
                _split_tag(ov, "3D", TAG_X, TAG_Y, GOLD, 1.0)
                _flash_fade(ov, TAG_X, TAG_Y, GOLD, dk)
        elif shot in REAL_STARTS and frame >= f0 + REAL_IN:
            _split_tag(ov, "3D", TAG_X, TAG_YS.get(shot, TAG_Y), GOLD, 1.0)
    else:
        draw_end_card(ov, t)
        draw_captions(ov, t)
    return ov.convert("RGB")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="compose_frames.py")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--hookdir", default="")
    ap.add_argument("--script", default=DEFAULT_SCRIPT)
    ap.add_argument("--timing", default=DEFAULT_TIMING)
    ap.add_argument("--only", default="")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=TOTAL - 1)
    ap.add_argument("--quality", type=int, default=93)
    ap.add_argument("--no-fx", action="store_true")
    ap.add_argument("--skip-existing", action="store_true")
    args = ap.parse_args(argv)

    BEATS[:] = load_beats(args.script, args.timing)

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
        img = compose_frame(f, args.src, hookdir=args.hookdir or None, fx=not args.no_fx)
        img.save(outp, quality=args.quality, subsampling=1)
        done += 1
        if done % 50 == 0:
            print("composed %d/%d (frame %d)" % (done, len(frames), f), flush=True)
    print("COMPOSE DONE %d frame(s) -> %s" % (done, args.out), flush=True)


if __name__ == "__main__":
    main()
