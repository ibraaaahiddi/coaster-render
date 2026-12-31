"""Cloud post-production for film #6, "How Two Coaster Trains Never Hit Each Other".

Burns the 2D HUD over the raw Cycles frames of blocks/render_frames.py (1080x1920, 30 fps,
924 frames), series identity "3D Explainers - the Gold Answer" (docs/series-identity.md):

  * S1         banner + red "CRASH?" chip + red edge flash over the hook aerial (three
               trains, one track, a red ghost train on crest 2)
  * S2         opaque 2D blueprint PLAN VIEW: the closed circuit drawn live, cut into five
               blocks B1..B5 (red = occupied, green = clear), gold gate markers with live
               signal lamps, and the three trains moving as coloured tail spans
  * S3         banner + captions + the vertical 5-lamp SIGNALS panel + chip "5 BLOCKS - 5 SIGNALS"
  * S4         banner + captions + SIGNALS panel + white hit flash + red chip "BLOCK FULL - STOP"
  * S5         banner + captions + SIGNALS panel + green chips "BLOCK CLEAR - GO" then
               "NEXT TRAIN: GO" as the two gates flip green
  * S6         banner + captions + SIGNALS panel + gold chip "ONE BLOCK - ONE TRAIN"
  * S7         banner + captions + SIGNALS panel + gold chip "IT'S WAITING ITS TURN"
  * S8         end card: dimmed S7 under "One track." / "One at a time." (gold box), chain
               glyph, wordmark "3D EXPLAINERS - No. 06" and the foot line

Signal lamps, block colours and chip timings come straight from b_common.py / timing.json.
Post: the same bloom + contrast/saturation + vignette + film grain as the studio films.

Usage:
    python blocks/compose_frames.py --src raw --out final --script blocks/cloud/script.json \
        --timing blocks/cloud/timing.json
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
import b_common as B  # noqa: E402  (pure python: layout + timing curves)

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
EP_TAG = "3D EXPLAINERS \u00b7 No. 06"
GOLD = (255, 198, 58)
CYAN = (143, 233, 255)
BLUE = (99, 179, 255)
RED = (255, 93, 93)
GREEN = (108, 240, 168)
WHITE = (255, 255, 255)
NAVY = (7, 18, 38)
INK = (4, 7, 15)

FOOT = "Illustrative graphics - one classic block-section coaster, rounded figures."
EC_FOOT = "Illustrative graphics - one classic block-section coaster, rounded figures"

# banner copy per beat (index == shot index): S2 is the blueprint board (no banner)
BANNER = [
    ("COASTER BLOCK SECTIONS \u00b7 EXPLAINED", "Three trains. One track.", GOLD),
    ("THE TRACK \u00b7 CUT INTO BLOCKS", "Five blocks, five signals", CYAN),
    ("THE RULE \u00b7 ONE TRAIN PER BLOCK", "One train per block, ever", CYAN),
    ("THE BLOCK AHEAD \u00b7 STILL FULL", "Red signal: it brakes", RED),
    ("THE BLOCK EMPTIES \u00b7 GO", "Green signal: brakes let go", CYAN),
    ("THE PAYOFF \u00b7 A CHAIN OF PERMISSIONS", "Passed train to train", GOLD),
    ("YOUR NEXT RIDE", "It is waiting its turn", GOLD),
]

END_CARD_T = B.END_CARD_T          # 29.88 (narration ends 29.84)
END_CARD_HOLD = END_CARD_T + 0.11  # 29.99

# event times from the timing model (seconds of film time)
STOP_T = B.EVENTS["T_STOP_B"]      # 12.20  hero train stops at gate 134
REL_T = B.EVENTS["T_REL_B"]        # 16.20  gate 134 turns green, hero released
REL2_T = B.EVENTS["T_REL_C"]       # 18.27  gate 100 turns green, third train released
PARK_T = B.EVENTS["T_STOP_C2"]     # 27.50  third train parks at gate 134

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


# --------------------------------------------------------------------------- plan view (S2 blueprint)
PL_SX = 11.4             # px per metre (uniform scale, north up)
PL_CX = 13.9             # world x at screen centre
PL_YT = 43.6             # world y at the top of the plan
PL_PY0 = 345.0           # px of PL_YT
PL_NS = 720              # samples over one lap
PL_INK = (255, 70, 60)   # block occupied
PL_FREE = (60, 230, 140) # block clear
PL_TRAIN = {"A": (22, 170, 155), "B": (70, 120, 255), "C": (236, 240, 247)}
PL_LABELS = {
    0: (322, 606, "right"),
    1: (750, 508, "left"),
    2: (760, 942, "left"),
    3: (544, 1262, "center"),
    4: (326, 956, "right"),
}


def _pl_xy(x, y):
    return 540.0 + (x - PL_CX) * PL_SX, PL_PY0 + (PL_YT - y) * PL_SX


def _pl(s):
    p = B.at(s)
    return _pl_xy(p[0], p[1])


def _plan_poly():
    hit = _CACHE.get("plan_poly")
    if hit is None:
        hit = [_pl(B.L * i / float(PL_NS)) for i in range(PL_NS + 1)]
        _CACHE["plan_poly"] = hit
    return hit


def _plan_span(s0, s1, n=48):
    return [_pl(s0 + (s1 - s0) * i / float(n)) for i in range(n + 1)]


def _rev_t(s):
    """Time the bright circuit line reaches arc length s."""
    return 3.42 + 0.63 * (s / B.L)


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


def _pl_dot(ov, x, y, r, rgb, alpha):
    m, d = _mask((W, H))
    d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    ov.alpha_composite(_tint(m, rgb, alpha))


def draw_blueprint(ov, t):
    """Opaque 2D plan-view board over the S2 placeholder frame (ov is an RGBA copy of bp bg)."""
    # header
    m, d = _mask((W, H))
    d.rounded_rectangle((56, 96, 64, 224), 4, fill=255)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(9)), CYAN, 0.9))
    ov.alpha_composite(_tint(m, CYAN, 1.0))
    d = ImageDraw.Draw(ov)
    _tracked(d, "PLAN VIEW \u00b7 THE TRACK, CUT INTO BLOCKS", 86, 126, 2.6, _font(25), CYAN + (255,))
    title = "Five blocks, five signals"
    ts = _fit(title, 62, 950)
    m, d = _mask((W, H))
    d.text((84, 204 + 4), title, font=_font(ts), fill=255, anchor="ls")
    _compose(ov, m, (0, 0, 0), 0.45, blur=12)
    ImageDraw.Draw(ov).text((84, 204), title, font=_font(ts), fill=(255, 255, 255, 255), anchor="ls")

    # legend row: the three trains + the rule
    ka = ease_out(seg(t, 3.50, 3.80))
    if ka > 0.002:
        lx = 92.0
        lf = _font(22)
        for name in ("A", "B", "C"):
            _pl_dot(ov, lx + 12, 274, 12, PL_TRAIN[name], ka)
            _tracked(ImageDraw.Draw(ov), "TRAIN " + name, lx + 34, 283, 2.0, lf, (225, 236, 255, int(235 * ka)))
            lx += 176.0
        _tracked(ImageDraw.Draw(ov), "ONE BLOCK = ONE TRAIN", 992, 283, 2.2, _font(22), GOLD + (int(255 * ka),), "right")

    # faint full circuit, then the bright line revealed from crest 1 round the lap
    poly = _plan_poly()
    _glow_stroke(ov, poly, (150, 190, 235), 5, 0, 0.26)
    kp = ease_out(seg(t, 3.42, 4.05))
    if kp > 0.002:
        n = max(2, int(round(PL_NS * kp)))
        _glow_stroke(ov, poly[:n + 1], (238, 246, 255), 8, 24, 1.0, glow_alpha=0.9)

    # block bands (red = occupied, green = clear), labels and travel arrows
    occ = B.occupancy(t)
    for k in range(B.NBLK):
        s0, s1 = B.block_bounds(k)
        kb = ease_out(seg(t, _rev_t(s1) + 0.02, _rev_t(s1) + 0.34))
        if kb <= 0.002:
            continue
        span = _plan_span(s0, s1, 40)
        col = PL_INK if occ.get(k) else PL_FREE
        m, d = _mask((W, H))
        d.line(span, fill=255, width=18, joint="curve")
        ov.alpha_composite(_tint(m, col, 0.24 * kb))
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(11)), col, 0.72 * kb))
        m, d = _mask((W, H))
        d.line(span, fill=255, width=6, joint="curve")
        ov.alpha_composite(_tint(m, col, 0.96 * kb))
        if kb > 0.55:
            kl = clamp((kb - 0.55) / 0.45)
            sm = s0 + (s1 - s0) * 0.5
            _arrow_head(ImageDraw.Draw(ov), _pl(sm - 1.2), _pl(sm + 1.0), 24.0,
                        (255, 255, 255, int(235 * kl)))
            lxp, lyp, align = PL_LABELS[k]
            d = ImageDraw.Draw(ov)
            fb = _font(56)
            fb_s = "B%d" % (k + 1)
            dist = "%d m" % int(round(s1 - s0))
            if align == "center":
                d.text((lxp, lyp), fb_s, font=fb, fill=(255, 255, 255, int(255 * kl)), anchor="ms")
                _tracked(d, dist, lxp, lyp + 34, 2.0, _font(23), (190, 214, 255, int(225 * kl)), "center")
            elif align == "right":
                d.text((lxp, lyp), fb_s, font=fb, fill=(255, 255, 255, int(255 * kl)), anchor="rs")
                _tracked(d, dist, lxp, lyp + 34, 2.0, _font(23), (190, 214, 255, int(225 * kl)), "right")
            else:
                d.text((lxp, lyp), fb_s, font=fb, fill=(255, 255, 255, int(255 * kl)), anchor="ls")
                _tracked(d, dist, lxp + 2, lyp + 34, 2.0, _font(23), (190, 214, 255, int(225 * kl)), "left")

    # gold gate markers + live signal lamp on the outside of the loop
    sig = B.signals(t)
    ccx, ccy = 543.0, 860.0
    for k, g in enumerate(B.GATES):
        kg = ease_out(seg(t, _rev_t(g) + 0.02, _rev_t(g) + 0.30))
        if kg <= 0.002:
            continue
        gx, gy = _pl(g)
        r = 12.0 * lerp(0.6, 1.0, bounce_out(kg))
        dia = [(gx, gy - r), (gx + r, gy), (gx, gy + r), (gx - r, gy)]
        m, d = _mask((W, H))
        d.polygon(dia, fill=255)
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), GOLD, 0.9 * kg))
        ov.alpha_composite(_tint(m, GOLD, clamp(kg * 1.4)))
        m, d = _mask((W, H))
        d.polygon([(gx, gy - r + 4.5), (gx + r - 4.5, gy), (gx, gy + r - 4.5), (gx - r + 4.5, gy)],
                  outline=255, width=3)
        ov.alpha_composite(_tint(m, NAVY, 0.85 * kg))
        vx, vy = gx - ccx, gy - ccy
        vn = math.hypot(vx, vy) or 1.0
        qx, qy = gx + vx / vn * 32.0, gy + vy / vn * 32.0
        col = (255, 62, 48) if sig[k] else (50, 255, 134)
        m, d = _mask((W, H))
        d.ellipse((qx - 11, qy - 11, qx + 11, qy + 11), fill=255)
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), col, 0.9 * kg))
        ov.alpha_composite(_tint(m, col, kg))

    # the three trains: lit tail span [s - TAIL, s] with a white head dot
    kt = seg(t, 3.95, 4.25)
    if kt > 0.002:
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for name, fn in B.TRAINS:
            h = fn(t)
            span = _plan_span(h - B.TAIL, h, 18)
            col = PL_TRAIN[name]
            m, d = _mask((W, H))
            d.line(span, fill=255, width=17, joint="curve")
            lay.alpha_composite(_tint(m, INK, 0.9))
            m, d = _mask((W, H))
            d.line(span, fill=255, width=10, joint="curve")
            lay.alpha_composite(_tint(m, col, 1.0))
            hx, hy = span[-1]
            m, d = _mask((W, H))
            d.ellipse((hx - 8, hy - 8, hx + 8, hy + 8), fill=255)
            lay.alpha_composite(_tint(m, INK, 0.9))
            m, d = _mask((W, H))
            d.ellipse((hx - 5, hy - 5, hx + 5, hy + 5), fill=255)
            lay.alpha_composite(_tint(m, WHITE, 1.0))
        _blit(ov, lay, 0, 0, alpha=kt)


# --------------------------------------------------------------------------- signal panel (S3-S7)
def _flip_age(k, t, cur, max_back=0.7, step=0.02):
    """Seconds since signal k last flipped away from cur (99 if no recent flip)."""
    n = int(max_back / step)
    tt = t
    for i in range(1, n + 1):
        tt -= step
        if tt < 0.0:
            break
        if B.signals(tt)[k] != cur:
            return i * step
    return 99.0


def draw_signal_panel(ov, frame, t):
    """Vertical 5-lamp SIGNALS panel on the right edge (B1 top .. B5 bottom).
    Reads b_common.signals(t); a lamp flashes and pings a ring when its block flips."""
    show = smoother(seg(frame, 223, 229)) * (1.0 - smoother(seg(t, 29.30, 29.86)))
    if show <= 0.002:
        return
    sig = B.signals(t)
    ox, oy, lw, lh = 796, 340, W - 796, 990
    px, py, pw, ph, pr = 858 - ox, 392 - oy, 170, 812, 34
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))

    # shadow + body + hairline
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px, py + 10, px + pw, py + ph + 10), pr, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=26)
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px, py, px + pw, py + ph), pr, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.86))
    m, d = _mask((lw, lh))
    d.rounded_rectangle((px + 1.5, py + 1.5, px + pw - 1.5, py + ph - 1.5), pr - 1.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.16))

    # title + divider
    _tracked(ImageDraw.Draw(layer), "SIGNALS", px + pw / 2.0, py + 46, 2.8, _font(21), CYAN + (255,), "center")
    d = ImageDraw.Draw(layer)
    d.line((px + 24, py + 68, px + pw - 24, py + 68), fill=(255, 255, 255, 40), width=2)

    ry0 = py + 78.0
    rh = (ph - 78.0 - 14.0) / 5.0
    for k in range(5):
        cy = ry0 + rh * (k + 0.5)
        red = sig[k]
        col = (255, 58, 44) if red else (46, 255, 128)
        bright = (255, 148, 132) if red else (168, 255, 200)
        age = _flip_age(k, t, red)
        flash = math.exp(-age / 0.30) if age < 0.7 else 0.0
        if k > 0:
            dy = ry0 + rh * k
            ImageDraw.Draw(layer).line((px + 22, dy, px + pw - 22, dy), fill=(255, 255, 255, 20), width=2)
        d = ImageDraw.Draw(layer)
        d.text((px + 24, cy + 11), "B%d" % (k + 1), font=_font(31), fill=(232, 240, 255, 238), anchor="ls")
        cx = px + 114.0
        R = 33.0
        m, d = _mask((lw, lh))
        d.ellipse((cx - R - 4, cy - R - 4, cx + R + 4, cy + R + 4), fill=255)
        _compose(layer, m, col, 0.72 + 0.28 * flash, blur=20 + 16 * flash)
        m, d = _mask((lw, lh))
        d.ellipse((cx - R - 7, cy - R - 7, cx + R + 7, cy + R + 7), outline=255, width=3)
        layer.alpha_composite(_tint(m, (255, 255, 255), 0.13))
        m, d = _mask((lw, lh))
        d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=255)
        layer.alpha_composite(_tint(m, col, 1.0))
        m, d = _mask((lw, lh))
        d.ellipse((cx - R * 0.60, cy - R * 0.60, cx + R * 0.60, cy + R * 0.60), fill=255)
        layer.alpha_composite(_tint(m, bright, 0.95))
        m, d = _mask((lw, lh))
        d.ellipse((cx - R * 0.52, cy - R * 0.56, cx - R * 0.16, cy - R * 0.20), fill=255)
        layer.alpha_composite(_tint(m, WHITE, 0.55))
        if flash > 0.04:
            rr = R + 10.0 + (1.0 - flash) * 34.0
            m, d = _mask((lw, lh))
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=255, width=4)
            layer.alpha_composite(_tint(m, col, clamp(flash * 1.2)))

    _blit(ov, layer, ox, oy, alpha=show)


# --------------------------------------------------------------------------- end card (S8)
EC_L1 = "One track."
EC_L2A = "One "
EC_L2B = "at a time."


def _chain_glyph():
    """Cached gold chain-link glyph (three interlocking links), mask at (W, H)."""
    hit = _CACHE.get("chain_glyph")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    d.rounded_rectangle((430 - 78, 496 - 36, 430 + 78, 496 + 36), 36, outline=255, width=11)
    d.rounded_rectangle((650 - 78, 496 - 36, 650 + 78, 496 + 36), 36, outline=255, width=11)
    d.rounded_rectangle((540 - 36, 496 - 78, 540 + 36, 496 + 78), 36, outline=255, width=11)
    _CACHE["chain_glyph"] = m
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
    # gold chain glyph above the type
    gm = _chain_glyph()
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lay.alpha_composite(_tint(gm.filter(ImageFilter.GaussianBlur(13)), GOLD, 0.95))
    lay.alpha_composite(_tint(gm, GOLD, 0.95))
    _blit(ov, lay, 0, 0, alpha=k)

    # wordmark kicker
    k1 = seg(t, T + 0.02, T + 0.20)
    if k1 > 0.001:
        m, d = _mask((W, 120))
        _tracked(d, EP_TAG, 540, 60, 7.0, _font(28), 255, "center")
        _blit(ov, _tint(m, GOLD, 0.95), 0, 820 - 60, alpha=clamp(k1))

    # line 1: "One track."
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

    # line 2: "One at a time." with the gold box wiping in behind "at a time."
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

    # ---- S2: opaque 2D plan-view board replaces the 3D frame -----------------
    if bi == 1:
        ov = _bp_bg().copy()
        draw_blueprint(ov, t)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 3.9, 4.32))
        return ov.convert("RGB")

    if fx:
        img = apply_post(img, frame)
        # white hit flash when the brakes stop the hero train (S4)
        if bi == 3 and t >= STOP_T:
            fl = math.exp(-(t - STOP_T) / 0.13)
            if fl > 0.004:
                arr = np.asarray(img).astype(np.float32)
                s = 0.5 * fl
                tint = np.array([255.0, 240.0, 228.0], dtype=np.float32)
                arr = arr + (tint - arr) * s
                img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    ov = img.convert("RGBA")
    _blit(ov, _scrim(), 0, 0)

    if t < END_CARD_T:
        if 2 <= bi <= 6:
            draw_signal_panel(ov, frame, t)
        if bi == 0:
            # S1 hook: red CRASH? chip + red edge flash when the ghost train appears
            fl = math.exp(-(t - 2.12) / 0.45) if t >= 2.12 else 0.0
            if fl > 0.004:
                _blit(ov, _tint(_edge_mask(), RED, clamp(0.5 * fl)), 0, 0)
            draw_chip(ov, "CRASH?", 540, 1258, RED, seg(t, 2.05, 2.36), 0.85 + 0.3 * fl, 46)
        elif bi == 2:
            draw_chip(ov, "5 BLOCKS \u00b7 5 SIGNALS", 540, 1246, GOLD, seg(t, 7.62, 7.95), 0.5, 34)
        elif bi == 3:
            fl = math.exp(-(t - STOP_T) / 0.5) if t >= STOP_T else 0.0
            draw_chip(ov, "BLOCK FULL \u00b7 STOP", 540, 1252, RED, seg(t, STOP_T, STOP_T + 0.32),
                      0.8 + 0.3 * fl, 36)
        elif bi == 4:
            draw_chip(ov, "BLOCK CLEAR \u00b7 GO", 540, 1252, GREEN, seg(t, REL_T, REL_T + 0.32), 0.8, 36)
            if t >= REL2_T + 0.10:
                draw_chip(ov, "NEXT TRAIN: GO", 540, 1252, GREEN,
                          seg(t, REL2_T + 0.10, REL2_T + 0.42), 0.7, 36)
        elif bi == 5:
            draw_chip(ov, "ONE BLOCK \u00b7 ONE TRAIN", 540, 1246, GOLD, seg(t, 20.55, 20.90), 0.5, 34)
        elif bi == 6:
            draw_chip(ov, "IT'S WAITING ITS TURN", 540, 1252, GOLD, seg(t, PARK_T + 0.05, PARK_T + 0.40), 0.5, 34)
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