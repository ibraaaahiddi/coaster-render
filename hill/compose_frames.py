"""Cloud post-production for film #5, "Why a Coaster's First Hill Is Always the Tallest".

Burns the 2D HUD over the raw Cycles frames of hill/render_frames.py (1080x1920, 30 fps,
924 frames), series identity "3D Explainers - the Gold Answer" (docs/series-identity.md):

  * S1         navy header banner (kicker + main line, accent bar, pop-in) over the 3/4
               establishing shot of the train climbing the lift hill
  * S2         opaque 2D blueprint side view (height exaggerated): the whole profile, three
               summits with 30 / 21 / 14 m bars, a train dot climbing the lift, and an
               ENERGY / ONE CHARGE bar filling to 100 % as it reaches the first crest
  * S3         banner + captions + SPEED gauge (km/h) sweeping up through the first drop
  * S4         banner + captions + SPEED gauge falling to 0 with a red STALLED flash + chip
  * S5         banner + captions + SPEED gauge: slow over hill 2, rising into the valley + chip
  * S6         banner + captions + SPEED gauge + chip "ONE CHARGE" (staircase lives in 3D)
  * S7         banner + captions + chip "THE FIRST HILL IS THE BATTERY"
  * S8         end card: dimmed S7 under "One hill." / "One charge." (gold box), staircase
               glyph, wordmark "3D EXPLAINERS - No. 05" and the foot line

Gauge and caption timing come straight from h_common.py (speed_kmh / timing.json).
Post: the same bloom + contrast/saturation + vignette + film grain as the studio films.

Usage:
    python hill/compose_frames.py --src raw --out final --script hill/cloud/script.json \
        --timing hill/cloud/timing.json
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
import h_common as L  # noqa: E402  (pure python: profile + timing curves)

FONT_CANDIDATES = [
    os.path.join(HERE, "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "loop", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "pov", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "brakes", "assets", "fonts", "poppins-800.ttf"),
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[0])

FPS = 30
TOTAL = 924
W, H = 1080, 1920
TAU = 6.283185307179586

CUTS = [(0, 101, "S1"), (101, 223, "S2"), (223, 334, "S3"), (334, 476, "S4"),
        (476, 608, "S5"), (608, 760, "S6"), (760, 879, "S7"), (879, 924, "S8")]

# ---- series identity "3D Explainers - the Gold Answer" ------------------------------
SERIES = "3D EXPLAINERS"
EP_TAG = "3D EXPLAINERS \u00b7 No. 05"
GOLD = (255, 198, 58)
CYAN = (143, 233, 255)
BLUE = (99, 179, 255)
RED = (255, 93, 93)
GREEN = (108, 240, 168)
WHITE = (255, 255, 255)
NAVY = (7, 18, 38)
INK = (4, 7, 15)

FOOT = "Illustrative graphics - one classic chain-lift coaster, rounded figures."
EC_FOOT = "Illustrative graphics - one classic chain-lift coaster, rounded figures"

# banner copy per beat (index == shot index): S2 is the blueprint board (no banner)
BANNER = [
    ("COASTER LIFT HILLS \u00b7 EXPLAINED", "Up the first hill", GOLD),
    ("THE LIFT \u00b7 LOADING THE CHARGE", "The lift loads it with height", CYAN),
    ("COASTING \u00b7 WHERE THE CHARGE GOES", "Friction and air spend it", CYAN),
    ("THE TURN \u00b7 SAME HEIGHT, NO CHARGE LEFT", "Just as tall: it stalls", RED),
    ("THE FIX \u00b7 A LITTLE LOWER, EVERY TIME", "A little lower: it clears", CYAN),
    ("THE PAYOFF \u00b7 ONE CHARGE, SPENT SLOWLY", "The first hill is a battery", GOLD),
    ("YOUR NEXT RIDE", "It's charging the battery", GOLD),
]

END_CARD_T = L.END_CARD_T          # 29.88 (narration ends 29.85)
END_CARD_HOLD = END_CARD_T + 0.11  # 29.99

STALL_T = L.stall_frame() / float(FPS)   # 13.867 s: the ghost train stops short of the crest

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


# --------------------------------------------------------------------------- hill profile (S2 blueprint)
BP_X0 = 120.0            # px of the profile point y = -56 (track start)
BP_HX = 4.5              # px per metre along the layout  (y -56..126 -> x 120..939)
BP_GY0 = 1236.0          # px of h = 0 (water level)
BP_VY = 22.0             # px per metre of height (30 m -> 660 px; vertical scale exaggerated)


def _bp_yx(y, h):
    return BP_X0 + (y + 56.0) * BP_HX, BP_GY0 - h * BP_VY


def _hill_profile_pts(s0=0.0, s1=None, n=520):
    s1 = L.TOT if s1 is None else s1
    pts = []
    for i in range(n + 1):
        s = s0 + (s1 - s0) * i / float(n)
        y, h, _ = L.real_at(s)
        pts.append(_bp_yx(y, h))
    return pts


def _glow_stroke(ov, pts, rgb, width, glow, alpha, glow_alpha=None):
    if alpha <= 0.002 or len(pts) < 2:
        return
    m, d = _mask((W, H))
    d.line(pts, fill=255, width=width, joint="curve")
    if glow > 0:
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(glow / 2.0)), rgb,
                                 alpha * (0.9 if glow_alpha is None else glow_alpha)))
    ov.alpha_composite(_tint(m, rgb, alpha))


def draw_blueprint(ov, t):
    """Opaque 2D side-profile board over the S2 placeholder frame (ov is an RGBA copy of bp bg)."""
    # header
    m, d = _mask((W, H))
    d.rounded_rectangle((56, 96, 64, 224), 4, fill=255)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(9)), CYAN, 0.9))
    ov.alpha_composite(_tint(m, CYAN, 1.0))
    d = ImageDraw.Draw(ov)
    _tracked(d, "SIDE VIEW \u00b7 HEIGHT EXAGGERATED", 86, 126, 2.6, _font(25), CYAN + (255,))
    title = "The lift loads it with height"
    ts = _fit(title, 62, 950)
    m, d = _mask((W, H))
    d.text((84, 204 + 4), title, font=_font(ts), fill=255, anchor="ls")
    _compose(ov, m, (0, 0, 0), 0.45, blur=12)
    ImageDraw.Draw(ov).text((84, 204), title, font=_font(ts), fill=(255, 255, 255, 255), anchor="ls")

    # water-level datum (h = 0) and the three crest datums
    m, d = _mask((W, H))
    _dashed(d, [(90.0, BP_GY0), (1000.0, BP_GY0)], (1.0, 0.0), (1.0, 0.0), 3, 16, 12, fill=255)
    ov.alpha_composite(_tint(m, (150, 195, 255), 0.34))
    d = ImageDraw.Draw(ov)
    _tracked(d, "WATER LEVEL", 96, BP_GY0 + 34, 2.2, _font(20), (150, 195, 255, 190))

    # faint full profile, then the bright profile revealed left -> right
    full = _hill_profile_pts()
    _glow_stroke(ov, full, (150, 190, 235), 5, 0, 0.30)
    kp = ease_out(seg(t, 3.42, 4.10))
    if kp > 0.002:
        n = max(2, int(round(kp * 140)))
        _glow_stroke(ov, _hill_profile_pts(0.0, L.TOT * kp, n), (238, 246, 255), 8, 24, 1.0, glow_alpha=0.9)

    # three height bars: 30 m -> 21 m -> 14 m
    bars = [
        (L.Y_C1, L.H1, "30 m", "FIRST HILL", 4.10, 4.50, GOLD),
        (L.Y_C2, L.H_C2, "21 m", "HILL 2", 4.72, 5.12, (255, 226, 160)),
        (L.Y_C3, L.H_C3, "14 m", "HILL 3", 5.42, 5.82, (255, 226, 160)),
    ]
    for (yc, hc, big, small, ta, tb, col) in bars:
        kb = ease_out(seg(t, ta, tb))
        if kb <= 0.002:
            continue
        bx, by_top = _bp_yx(yc, hc)
        y_top = BP_GY0 - (BP_GY0 - by_top) * kb
        bw = 13.0
        m, d = _mask((W, H))
        d.rounded_rectangle((bx - bw / 2, y_top, bx + bw / 2, BP_GY0 - 2), 6, fill=255)
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(11)), GOLD if col == GOLD else (255, 220, 150), 0.85 * kb))
        gn = _vgrad(W, H, [(float(by_top), (255, 244, 214, 255)), (float(BP_GY0), col + (255,))])
        gn.putalpha(ImageChops.multiply(gn.getchannel("A"), m))
        ov.alpha_composite(_with_alpha(gn, clamp(kb * 1.3)))
        if kb > 0.55:
            la = clamp((kb - 0.55) / 0.45)
            d = ImageDraw.Draw(ov)
            fbig = _font(48)
            d.text((bx + 22, by_top + 12), big, font=fbig, fill=(255, 255, 255, int(255 * la)), anchor="ls")
            _tracked(d, small, bx + 24, by_top + 46, 2.2, _font(20), col + (int(255 * la),))

    # travelling train dot climbing the lift, filling the ENERGY bar
    kd = ease_in_out(seg(t, 3.60, 6.80))
    s_dot = lerp(14.0, L.S_C1, kd)
    yd, hd, _ = L.real_at(s_dot)
    qx, qy = _bp_yx(yd, hd)
    if t >= 3.48:
        m, d = _mask((W, H))
        for k in range(9, 0, -1):
            sy, sh, _ = L.real_at(max(0.0, s_dot - k * 0.9))
            tx, ty = _bp_yx(sy, sh)
            rr = 13.0 - k * 0.9
            d.ellipse((tx - rr, ty - rr, tx + rr, ty + rr), fill=int(255 * (1.0 - k / 10.0) * 0.7))
        d.ellipse((qx - 17, qy - 17, qx + 17, qy + 17), fill=255)
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(15)), GOLD, 0.9))
        ov.alpha_composite(_tint(m, GOLD, 1.0))
        m, d = _mask((W, H))
        d.ellipse((qx - 17, qy - 17, qx + 17, qy + 17), fill=255)
        ov.alpha_composite(_tint(m, (255, 233, 168), 1.0))
        m, d = _mask((W, H))
        d.ellipse((qx - 7, qy - 7, qx + 7, qy + 7), fill=255)
        ov.alpha_composite(_tint(m, WHITE, 1.0))

    # ENERGY / ONE CHARGE bar
    pct = clamp(L.energy_pct(s_dot) / 100.0)
    ba = seg(t, 3.5, 3.8)
    if ba > 0.002:
        byc, bh = 1340.0, 46.0
        d = ImageDraw.Draw(ov)
        lab = "ENERGY \u00b7 ONE CHARGE"
        lf, lsp = _font(24), 1.9
        lw_ = sum(lf.getlength(c) for c in lab) + lsp * (len(lab) - 1)
        _tracked(d, lab, 120, byc + 10, lsp, lf, GOLD + (int(255 * ba),))
        bx0, bx1 = 120.0 + lw_ + 30.0, 950.0
        # track
        m, d = _mask((W, H))
        d.rounded_rectangle((bx0, byc - bh / 2, bx1, byc + bh / 2), bh / 2, fill=255)
        ov.alpha_composite(_tint(m, (255, 255, 255), 0.10 * ba))
        m2, d = _mask((W, H))
        d.rounded_rectangle((bx0 + 2, byc - bh / 2 + 2, bx1 - 2, byc + bh / 2 - 2), bh / 2 - 2,
                            outline=255, width=3)
        ov.alpha_composite(_tint(m2, (200, 220, 255), 0.28 * ba))
        # fill
        fw = (bx1 - bx0 - 8.0) * pct
        if fw > 6.0:
            fx1 = bx0 + 4.0 + fw
            mf, d = _mask((W, H))
            d.rounded_rectangle((bx0 + 4, byc - bh / 2 + 4, fx1, byc + bh / 2 - 4), (bh / 2 - 4), fill=255)
            pulse = 0.5 + 0.5 * math.sin((t - 6.8) * 11.0) if pct >= 0.995 else 0.0
            ov.alpha_composite(_tint(mf.filter(ImageFilter.GaussianBlur(16 + 10 * pulse)), GOLD, (0.75 + 0.25 * pulse) * ba))
            gn = _vgrad(W, H, [(float(byc - bh / 2), (255, 246, 214, 255)), (float(byc + bh / 2), GOLD + (255,))])
            gn.putalpha(ImageChops.multiply(gn.getchannel("A"), mf))
            ov.alpha_composite(_with_alpha(gn, ba))
        d = ImageDraw.Draw(ov)
        num = "%d %%" % int(round(pct * 100.0))
        d.text((bx1, byc - bh / 2 - 16), num, font=_font(40), fill=(255, 255, 255, int(255 * ba)), anchor="rs")


# --------------------------------------------------------------------------- SPEED gauge (S3-S6)
def draw_speed_gauge(ov, frame, t):
    """Vertical SPEED panel in km/h (0..80), right edge. Reads h_common.speed_kmh(frame).
    S4 past the stall frame: the title flips to a red STALLED, the panel shakes, red edge pulse."""
    shot = shot_at(frame)[0]
    bi = int(shot[1:]) - 1
    if bi < 2 or bi > 5:
        return
    show = smoother(seg(frame, 223, 229)) * (1.0 - smoother(seg(frame, 752, 759)))
    if show <= 0.002:
        return
    v = clamp(L.speed_kmh(frame), 0.0, 80.0)
    stall = (shot == "S4") and (t >= STALL_T)
    dt = t - STALL_T
    flash = math.exp(-dt / 0.45) if stall else 0.0
    col = RED if stall else CYAN
    ox, oy, lw, lh = 800, 340, W - 800, 950
    px, py, pw, ph, pr = 884 - ox, 392 - oy, 146, 836, 34
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    hot = flash > 0.02
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px, py + 10, px + pw, py + ph + 10), pr, fill=255)
    _compose(layer, m, col if hot else (0, 0, 0), 0.5, blur=40 if hot else 26)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px, py, px + pw, py + ph), pr, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.86))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px + 1.5, py + 1.5, px + pw - 1.5, py + ph - 1.5), pr - 1.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, col if hot else (255, 255, 255), (0.55 + 0.45 * flash) if hot else 0.16))
    # title
    if stall:
        _tracked(ImageDraw.Draw(layer), "STALLED", px + pw / 2, py + 46, 1.8, _font(20), col + (255,), "center")
    else:
        _tracked(ImageDraw.Draw(layer), "SPEED", px + pw / 2, py + 46, 2.6, _font(21), CYAN + (255,), "center")
    # big number + unit
    num = "%d" % int(round(v))
    fs, gsz, gap = 70.0, 22.0, 5.0
    nw = _font(fs).getlength(num)
    gw = _font(gsz).getlength("km/h")
    avail = pw - 22
    if nw + gap + gw > avail:
        k = avail / (nw + gap + gw)
        fs, gsz = math.floor(fs * k), math.floor(gsz * k)
        nw, gw = _font(fs).getlength(num), _font(gsz).getlength("km/h")
    nx = px + (pw - (nw + gap + gw)) / 2.0
    m, d = _mask((lw, lh))
    d.text((nx, py + 136), num, font=_font(fs), fill=255, anchor="ls")
    d.text((nx + nw + gap, py + 136), "km/h", font=_font(gsz), fill=255, anchor="ls")
    _compose(layer, m, col, 0.9, blur=10 + 26 * flash)
    layer.alpha_composite(_tint(m, col, 1.0))
    # bar
    bx, bw, byT, byB = px + 32, 38, py + 190, py + 786

    def yof(val):
        return byB - (clamp(val, 0.0, 80.0) / 80.0) * (byB - byT)

    m, d = _mask((lw, lh))
    d.rounded_rectangle((bx, byT, bx + bw, byB), 19, fill=255)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.09))
    d = ImageDraw.Draw(layer)
    for kmh in range(0, 81, 10):
        ty = yof(kmh)
        major = kmh % 20 == 0
        tc = GOLD if kmh == 80 else None
        tcol = (tc + (255,)) if tc else (255, 255, 255, 120 if major else 70)
        d.line((bx + bw + 8, ty, bx + bw + (24 if major else 17), ty), fill=tcol, width=4 if kmh == 80 else 2)
        if major:
            d.text((bx + bw + 30, ty + 1), str(kmh), font=_font(23),
                   fill=(tc + (255,)) if tc else (255, 255, 255, 199), anchor="lm")
    top = yof(v)
    if v > 0.4:
        m, d = _mask((lw, lh))
        d.rounded_rectangle((bx, top, bx + bw, byB), 19, fill=255)
        _compose(layer, m, col, 0.9, blur=20 + 22 * clamp(flash))
        gn = _vgrad(lw, lh, [(float(top), col + (255,)), (float(byB), col + (102,))])
        gn.putalpha(ImageChops.multiply(gn.getchannel("A"), m))
        layer.alpha_composite(gn)
    ImageDraw.Draw(layer).polygon([(bx - 8, top), (bx - 26, top - 11), (bx - 26, top + 11)],
                                  fill=(255, 255, 255, 255))
    sx = math.sin((t - STALL_T) * 95.0) * 10.0 * flash
    sy = math.cos((t - STALL_T) * 80.0) * 6.0 * flash
    _blit(ov, layer, ox + sx, oy + sy, alpha=show)
    if flash > 0.004:
        _blit(ov, _tint(_edge_mask(), (255, 40, 40), clamp(0.62 * flash + 0.10 * (1.0 - seg(t, STALL_T, STALL_T + 1.2)))), 0, 0)


# --------------------------------------------------------------------------- end card (S8)
def _stair_glyph():
    """Cached gold staircase glyph (5 steps rising left -> right), mask at (W, H)."""
    hit = _CACHE.get("stair_glyph")
    if hit is not None:
        return hit
    pts = [(340, 566), (416, 566), (416, 522), (492, 522), (492, 478), (568, 478),
           (568, 434), (644, 434), (644, 396), (716, 396)]
    m = _polyline_mask((W, H), pts, 11)
    _CACHE["stair_glyph"] = m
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
    # gold staircase glyph above the type
    gm = _stair_glyph()
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lay.alpha_composite(_tint(gm.filter(ImageFilter.GaussianBlur(13)), GOLD, 0.95))
    lay.alpha_composite(_tint(gm, GOLD, 0.95))
    m, d = _mask((W, H))
    d.ellipse((316, 380, 348, 412), fill=255)
    lay.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), WHITE, 0.9))
    lay.alpha_composite(_tint(m, WHITE, 1.0))
    _blit(ov, lay, 0, 0, alpha=k)

    # wordmark kicker
    k1 = seg(t, T + 0.02, T + 0.20)
    if k1 > 0.001:
        m, d = _mask((W, 120))
        _tracked(d, EP_TAG, 540, 60, 7.0, _font(28), 255, "center")
        _blit(ov, _tint(m, GOLD, 0.95), 0, 820 - 60, alpha=clamp(k1))

    # line 1: "One hill."
    k2 = seg(t, T + 0.04, T + 0.24)
    if k2 > 0.001:
        s1 = _fit("One hill.", 112, 950)
        f1 = _font(s1)
        oy = 850
        m, d = _mask((W, 260))
        d.text((540, 948 - oy + 8), "One hill.", font=f1, fill=255, anchor="ms")
        layer = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
        _compose(layer, m, (0, 0, 0), 0.5, blur=22)
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k2)) * 26.0, alpha=clamp(k2 * 1.8))

    # line 2: "One charge." with the gold box wiping in behind "charge."
    k3 = seg(t, T + 0.12, T + 0.32)
    if k3 > 0.001:
        s2 = 112.0
        wa, wb, pad = _font(s2).getlength("One "), _font(s2).getlength("charge."), 30.0
        if wa + wb + pad * 2 > 990:
            s2 = math.floor((s2 * 990) / (wa + wb + pad * 2))
            wa, wb = _font(s2).getlength("One "), _font(s2).getlength("charge.")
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
        d.text((x0, tb + 7), "One", font=f2, fill=255, anchor="ls")
        kt2 = seg(t, T + 0.26, T + 0.42)
        if kt2 > 0.001:
            d.text((x0 + wa + pad, tb + 7), "charge.", font=f2, fill=255, anchor="ls")
        _compose(layer, m, (0, 0, 0), 0.5, blur=20)
        m, d = _mask((lw, lh))
        d.text((x0, tb), "One", font=f2, fill=255, anchor="ls")
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        if kt2 > 0.001:
            m, d = _mask((lw, lh))
            d.text((x0 + wa + pad, tb), "charge.", font=f2, fill=255, anchor="ls")
            layer.alpha_composite(_tint(m, NAVY, clamp(kt2 * 1.6)))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k3)) * 30.0, alpha=clamp(k3 * 1.8))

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
def compose_frame(frame, src, fx=True):
    shot, f0, f1 = shot_at(frame)
    t = frame / float(FPS)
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
        # white hit flash on the S4 stall (additive)
        if bi == 3 and t >= STALL_T:
            fl = math.exp(-(t - STALL_T) / 0.13)
            if fl > 0.004:
                arr = np.asarray(img).astype(np.float32)
                s = 0.5 * fl
                tint = np.array([255.0, 236.0, 225.0], dtype=np.float32)
                arr = arr + (tint - arr) * s
                img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    ov = img.convert("RGBA")
    _blit(ov, _scrim(), 0, 0)

    if t < END_CARD_T:
        if 2 <= bi <= 5:
            draw_speed_gauge(ov, frame, t)
        if bi == 3:
            fl = math.exp(-(t - STALL_T) / 0.5) if t >= STALL_T else 0.0
            draw_chip(ov, "SAME HEIGHT, STALLS", 336, 1262, RED, seg(t, 11.66, 12.0),
                      0.8 + 0.3 * fl, 36)
        elif bi == 4:
            draw_chip(ov, "A LITTLE LOWER \u00b7 CLEARS IT", 540, 1262, CYAN, seg(t, 16.2, 16.55), 0.5, 36)
        elif bi == 5:
            draw_chip(ov, "ONE CHARGE", 540, 1246, GOLD, seg(t, 20.72, 21.06), 0.5, 36)
        elif bi == 6:
            draw_chip(ov, "THE FIRST HILL IS THE BATTERY", 540, 1252, GOLD, seg(t, 25.62, 25.96), 0.5, 34)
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
        img = compose_frame(f, args.src, fx=not args.no_fx)
        img.save(outp, quality=args.quality, subsampling=1)
        done += 1
        if done % 50 == 0:
            print("composed %d/%d (frame %d)" % (done, len(frames), f), flush=True)
    print("COMPOSE DONE %d frame(s) -> %s" % (done, args.out), flush=True)


if __name__ == "__main__":
    main()
