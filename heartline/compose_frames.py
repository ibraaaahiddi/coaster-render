"""Cloud post-production for film #7, "Why This Track Twists: the Heartline Roll".

Burns the 2D HUD over the raw Cycles frames of heartline/render_frames.py (1080x1920,
30 fps, 924 frames), series identity "3D Explainers - the Gold Answer"
(docs/series-identity.md):

  * S1         banner + captions + foot chip over the hook (train rolls upside down over
               the straight gold heartline)
  * S2         opaque 2D blueprint END VIEW board: the track cross-section (ties, spine,
               rails, cobalt car, rider, gold heart dot) rotating about the fixed heartline
               point, with live readouts "TRACK TURNED 184 deg" / "YOUR CHEST MOVED 0.0 m"
  * S3         banner + captions + gold chip "HEARTLINE - 1.2 m ABOVE THE RAILS"
  * S4         banner + captions + the red dashed HEAD ORBIT ring (r = f*R_GHOST_HEAD/10
               px around image centre, exactly the circle the ghost head dot traces) and
               the dim inner rail-orbit ring, red chip "AROUND THE RAILS"; both rings fade
               as the ghost lands upright at T_GHOST_END
  * S5         banner + captions + the SEAT PUSH dial (arrow in the rider frame from
               heartline_roll.force_components: UP -> SIDEWAYS -> INTO THE SEAT -> DOWN ->
               BACK TO UP, always ~1 g) + gold chip "1 g - DIRECTION ROTATES"
  * S6         banner + captions + gold chip "HEARTLINING"
  * S7         banner + captions + gold chip "THE TRACK SPINS - YOU DON'T"
  * S8         end card: dimmed S7 under "The track spins." / "You don't." (gold box),
               gold orbit glyph (ring + straight heartline + centre dot), wordmark
               "3D EXPLAINERS - No. 07" and the foot line

Geometry and timing come straight from h_common.py (pure python model, shared with the
Blender scene).  Post: the same bloom + contrast/saturation + vignette + film grain as the
studio films.

Usage:
    python heartline/compose_frames.py --src raw --out final --script heartline/cloud/script.json \
        --timing heartline/cloud/timing.json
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
import h_common as HL  # noqa: E402  (pure python: roll model + timing curves)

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

FOOT = "Illustrative graphics - one classic heartline roll, rounded figures"
EC_FOOT = "Illustrative graphics - one classic heartline roll, rounded figures"

# banner copy per beat (index == shot index): S2 is the blueprint board (no banner)
BANNER = [
    ("COASTER HEARTLINE ROLLS \u00b7 EXPLAINED", "Upside down. Chest straight.", GOLD),
    ("THE HEARTLINE \u00b7 A STRAIGHT LINE", "Rails twist. The chest line doesn't.", CYAN),
    ("THE HEARTLINE \u00b7 A STRAIGHT LINE", "Rails twist. The chest line doesn't.", GOLD),
    ("THE WRONG WAY \u00b7 AROUND THE RAILS", "The head swings a big circle", RED),
    ("THE RIGHT WAY \u00b7 AROUND THE HEART", "One g, direction turning", GOLD),
    ("THE PAYOFF \u00b7 HEARTLINING", "The track spins. You don't.", GOLD),
    ("YOUR NEXT RIDE", "It spins around you", GOLD),
]

END_CARD_T = HL.END_CARD_T            # 29.88
END_CARD_HOLD = END_CARD_T + 0.11    # 29.99
GHOST_END_T = HL.T_GHOST_END          # 14.046  ghost lands upright
UPSIDE_T = HL.EVENTS["T_UPSIDE_DOWN_HOOK"]   # 1.654  hook reaches 180 deg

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


def _polyline_mask(size, pts, width, fill=255):
    m, d = _mask(size)
    d.line(pts, fill=fill, width=width, joint="curve")
    return m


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


# --------------------------------------------------------------------------- end-view board (S2)
EV_CX, EV_CY = 540.0, 940.0     # the gold heartline point (fixed, dead centre of the board)
EV_SC = 175.0                   # px per metre
EV_R = HL.RAIL_RAD * EV_SC       # orbit radius of the track centre about the heartline (~224 px)
EV_TEAL = (24, 168, 156)
EV_RAIL = (232, 238, 250)
EV_CAR = (58, 104, 240)
EV_RIDER = (246, 224, 198)


def _ev_pt(lx, lz, th):
    """Track cross-section point at car-local (lx lateral, lz up) -> board pixels, relative
    to the fixed heartline (EV_CX, EV_CY).  Screen right = +y (south), screen up = +z."""
    c, sn = math.cos(th), math.sin(th)
    ax, az = HL.AX - lx, HL.AZ - lz
    dy = c * ax + sn * az
    dz = sn * ax - c * az
    return (EV_CX + dy * EV_SC, EV_CY - dz * EV_SC)


def _ev_ring(r, th):
    px, py = _ev_pt(0.0, 0.0, th)
    k = r / EV_R
    return (EV_CX + (px - EV_CX) * k, EV_CY + (py - EV_CY) * k)


def _ev_poly(d, pts, fill, outline=None, width=4):
    d.polygon(pts, fill=fill, outline=outline, width=width)


def draw_blueprint(ov, t):
    """Opaque 2D end-view board over the S2 placeholder frame (ov is an RGBA copy of bp bg)."""
    # ---- header ------------------------------------------------------------
    m, d = _mask((W, H))
    d.rounded_rectangle((56, 96, 64, 224), 4, fill=255)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(9)), CYAN, 0.9))
    ov.alpha_composite(_tint(m, CYAN, 1.0))
    d = ImageDraw.Draw(ov)
    _tracked(d, "END VIEW \u00b7 LOOKING DOWN THE TRACK", 86, 126, 2.6, _font(25), CYAN + (255,))
    title = "Built around your chest"
    ts = _fit(title, 62, 950)
    m, d = _mask((W, H))
    d.text((84, 204 + 4), title, font=_font(ts), fill=255, anchor="ls")
    _compose(ov, m, (0, 0, 0), 0.45, blur=12)
    ImageDraw.Draw(ov).text((84, 204), title, font=_font(ts), fill=(255, 255, 255, 255), anchor="ls")

    # ---- live readouts -----------------------------------------------------
    th = HL.TAU * ease_in_out(seg(t, 4.20, 6.55))
    deg = th / HL.TAU * 360.0
    d = ImageDraw.Draw(ov)
    m, d = _mask((W, H))
    d.line((540, 300, 540, 512), fill=255, width=2)
    d.line((70, 560, 1010, 560), fill=255, width=2)
    ov.alpha_composite(_tint(m, (160, 190, 235), 0.22))
    d = ImageDraw.Draw(ov)
    _tracked(d, "TRACK TURNED", 292, 332, 2.6, _font(25), CYAN + (255,), "center")
    _tracked(d, "YOUR CHEST MOVED", 788, 332, 2.6, _font(25), CYAN + (255,), "center")
    d.text((292, 452), "%d\u00b0" % int(round(deg)), font=_font(100), fill=WHITE + (255,), anchor="ms")
    d.text((788, 452), "0.0 m", font=_font(100), fill=GOLD + (255,), anchor="ms")
    _tracked(d, "the track's cross-section", 292, 514, 1.6, _font(23), (190, 214, 255, 225), "center")
    _tracked(d, "the heartline never moves", 788, 514, 1.6, _font(23), (190, 214, 255, 225), "center")

    # ---- orbit guide: dashed orbit ring, crosshair, progress arc ------------
    m, d = _mask((W, H))
    _dash_ring(d, EV_CX, EV_CY, EV_R, 22, 16, t * 36.0, 3)
    _dash_ring(d, EV_CX, EV_CY, EV_R + 46.0, 8, 12, -t * 22.0, 2)
    ov.alpha_composite(_tint(m, (160, 190, 235), 0.5))
    m, d = _mask((W, H))
    d.line((EV_CX - EV_R - 86, EV_CY, EV_CX + EV_R + 86, EV_CY), fill=255, width=2)
    d.line((EV_CX, EV_CY - EV_R - 86, EV_CX, EV_CY + EV_R + 86), fill=255, width=2)
    ov.alpha_composite(_tint(m, (160, 190, 235), 0.20))

    if th > 0.004:
        n = max(3, int(96 * th / HL.TAU) + 1)
        arc = [_ev_ring(EV_R + 46.0, th * i / float(n - 1)) for i in range(n)]
        _glow_stroke(ov, arc, GOLD, 9, 20, 0.95)
        ex, ey = arc[-1]
        m, d = _mask((W, H))
        d.ellipse((ex - 24, ey - 24, ex + 24, ey + 24), fill=255)
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(12)), GOLD, 0.9))
        m, d = _mask((W, H))
        d.ellipse((ex - 11, ey - 11, ex + 11, ey + 11), fill=255)
        ov.alpha_composite(_tint(m, GOLD, 1.0))

    # ---- rotating track cross-section + car + rider ------------------------
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    ink = INK + (255,)
    # spine (teal box, lx +-0.28, lz -0.66..-0.42)
    spine = [_ev_pt(-0.28, -0.66, th), _ev_pt(0.28, -0.66, th),
             _ev_pt(0.28, -0.42, th), _ev_pt(-0.28, -0.42, th)]
    _ev_poly(d, spine, EV_TEAL + (255,), ink, 4)
    # tie bar across the top (lx +-0.73 at lz -0.505)
    t0, t1 = _ev_pt(-0.73, -0.505, th), _ev_pt(0.73, -0.505, th)
    d.line([t0, t1], fill=ink, width=26)
    d.line([t0, t1], fill=(208, 220, 240, 255), width=16)
    # two steel rails (lx +-0.58, lz -0.075)
    for side in (1.0, -1.0):
        rx_, ry_ = _ev_pt(side * 0.58, -0.075, th)
        d.ellipse((rx_ - 17, ry_ - 17, rx_ + 17, ry_ + 17), fill=ink)
        d.ellipse((rx_ - 12, ry_ - 12, rx_ + 12, ry_ + 12), fill=EV_RAIL + (255,))
    # cobalt car tub (lx +-0.62, lz 0.08..0.88) with the seat notch
    tub = [_ev_pt(-0.62, 0.88, th), _ev_pt(0.62, 0.88, th),
           _ev_pt(0.62, 0.08, th), _ev_pt(-0.62, 0.08, th)]
    _ev_poly(d, tub, EV_CAR + (255,), ink, 5)
    hi = [_ev_pt(-0.50, 0.80, th), _ev_pt(0.50, 0.80, th)]
    d.line(hi, fill=(130, 168, 255, 255), width=5)
    # rider: torso capsule (at the left seat lx = AX, lz 0.92..1.38) + head circle
    p1, p2 = _ev_pt(HL.AX, 0.92, th), _ev_pt(HL.AX, 1.38, th)
    tw = 35
    d.line([p1, p2], fill=ink, width=2 * tw + 10)
    for p in (p1, p2):
        d.ellipse((p[0] - tw - 5, p[1] - tw - 5, p[0] + tw + 5, p[1] + tw + 5), fill=ink)
    d.line([p1, p2], fill=EV_RIDER + (255,), width=2 * tw)
    for p in (p1, p2):
        d.ellipse((p[0] - tw, p[1] - tw, p[0] + tw, p[1] + tw), fill=EV_RIDER + (255,))
    hx_, hy_ = _ev_pt(HL.HEAD[0], HL.HEAD[2], th)
    hr = 0.125 * EV_SC
    d.ellipse((hx_ - hr - 5, hy_ - hr - 5, hx_ + hr + 5, hy_ + hr + 5), fill=ink)
    d.ellipse((hx_ - hr, hy_ - hr, hx_ + hr, hy_ + hr), fill=(252, 232, 208, 255))
    _blit(ov, lay, 0, 0)

    # ---- fixed gold heartline dot on top -----------------------------------
    m, d = _mask((W, H))
    d.ellipse((EV_CX - 30, EV_CY - 30, EV_CX + 30, EV_CY + 30), fill=255)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(16)), GOLD, 0.95))
    d = ImageDraw.Draw(ov)
    d.ellipse((EV_CX - 16, EV_CY - 16, EV_CX + 16, EV_CY + 16), fill=GOLD + (255,), outline=INK + (255,), width=3)
    d.ellipse((EV_CX - 6, EV_CY - 6, EV_CX + 6, EV_CY + 6), fill=(255, 246, 214, 255))

    # ---- legend row ---------------------------------------------------------
    kl = ease_out(seg(t, 4.02, 4.30))
    if kl > 0.002:
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        m, d = _mask((W, H))
        d.ellipse((118 - 26, 1332 - 26, 118 + 26, 1332 + 26), fill=255)
        lay.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), GOLD, 0.8))
        d = ImageDraw.Draw(lay)
        d.ellipse((118 - 13, 1332 - 13, 118 + 13, 1332 + 13), fill=GOLD + (255,))
        _tracked(d, "THE HEARTLINE (FIXED)", 148, 1341, 2.0, _font(23), WHITE + (255,))
        ft = _font(23)
        tot = _tracked_w("THE TRACK (ROTATING)", 2.0, ft)
        _tracked(d, "THE TRACK (ROTATING)", 992, 1341, 2.0, ft, WHITE + (255,), "right")
        sw1 = 992 - tot - 18
        d.rounded_rectangle((sw1 - 34, 1332 - 12, sw1, 1332 + 12), 5,
                            fill=EV_TEAL + (255,), outline=WHITE + (255,), width=2)
        _blit(ov, lay, 0, 0, alpha=kl)


# --------------------------------------------------------------------------- S4 ghost orbit overlay
def _ghost_radii_px():
    fpx = 35.0 / 36.0 * 1920.0            # lens 35 mm on a 36 mm sensor, 1920 px tall
    return (fpx * HL.R_GHOST_HEAD / 10.0, fpx * HL.RAIL_RAD / 10.0)


def draw_ghost_overlay(ov, t):
    """Red dashed head-orbit ring, dim chest-orbit ring and the growing red head trail
    around image centre while the ghost rolls about the level rails."""
    if t < 10.70:
        return
    a = seg(t, 10.74, 10.98) * (1.0 - seg(t, GHOST_END_T, GHOST_END_T + 0.35))
    if a <= 0.002:
        return
    r_head, r_axis = _ghost_radii_px()
    m, d = _mask((W, H))
    _dash_ring(d, 540, 960, r_head, 30, 22, t * 46.0, 8)
    ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(10)), RED, 0.75 * a))
    m, d = _mask((W, H))
    _dash_ring(d, 540, 960, r_head, 30, 22, t * 46.0, 6)
    ov.alpha_composite(_tint(m, (255, 120, 110), 0.95 * a))
    m, d = _mask((W, H))
    _dash_ring(d, 540, 960, r_axis, 14, 16, -t * 30.0, 4)
    ov.alpha_composite(_tint(m, (255, 176, 150), 0.50 * a))
    # growing trail: the arc the head has already swept along the head ring (exact
    # projection of ghost_head(s) for the S4 take: camera 10 m ahead on the axis, lens 35,
    # head always in the plane x = axis, so the trail is an arc of the same circle)
    t0, s0, v = HL.TAKES["S4"][0]
    a0 = HL.theta(s0)
    a1 = HL.theta(s0 + v * (t - t0))
    if a1 - a0 > 0.01:
        hx_, _, hz_ = HL.HEAD
        rr = r_head / math.hypot(hx_, hz_)
        n = max(3, int(96 * (a1 - a0) / (2.0 * math.pi)) + 2)
        pts = []
        for i in range(n):
            q = a0 + (a1 - a0) * i / float(n - 1)
            # screen right = +y, screen up = +z of ghost_head: px = 540 + rr*yy, py = 960 - rr*zz
            pts.append((540.0 - rr * (hx_ * math.cos(q) + hz_ * math.sin(q)),
                        960.0 + rr * (hx_ * math.sin(q) - hz_ * math.cos(q))))
        m, d = _mask((W, H))
        d.line(pts, fill=255, width=14, joint="curve")
        ov.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(14)), RED, 0.85 * a))
        m, d = _mask((W, H))
        d.line(pts, fill=255, width=7, joint="curve")
        ov.alpha_composite(_tint(m, (255, 96, 78), 0.98 * a))
    # small centre cross marking the rail-centre axis
    m, d = _mask((W, H))
    d.line((540 - 16, 960, 540 + 16, 960), fill=255, width=3)
    d.line((540, 960 - 16, 540, 960 + 16), fill=255, width=3)
    ov.alpha_composite(_tint(m, (255, 200, 180), 0.7 * a))


# --------------------------------------------------------------------------- S5 seat-push dial
_FORCE_SHORT = {
    "UP": "UP",
    "UP + SIDEWAYS": "UP + SIDE",
    "SIDEWAYS": "SIDEWAYS",
    "SIDEWAYS + DOWN": "SIDE + DOWN",
    "INTO THE RESTRAINT": "INTO THE SEAT",
    "RESTRAINT + SIDEWAYS": "SEAT + SIDE",
    "SIDEWAYS + UP": "UP + SIDE",
}


def draw_force_dial(ov, t, s, show=1.0):
    """SEAT PUSH dial: the push from the seat in the rider's own frame, ~1 g throughout.
    The rider is seen from behind, so the push direction on screen is (-sin th, -cos th):
    it turns counter-clockwise as the car rolls - up (0 deg) -> rider's LEFT (90 deg) ->
    down into the seat (180 deg) -> rider's RIGHT (270 deg) -> up (360 deg)."""
    if show <= 0.002:
        return
    PW, PH, pad = 322, 356, 26
    layer = Image.new("RGBA", (PW + 2 * pad, PH + 2 * pad), (0, 0, 0, 0))
    m, d = _mask(layer.size)
    d.rounded_rectangle((pad, pad + 8, pad + PW, pad + PH + 8), 40, fill=255)
    _compose(layer, m, (0, 0, 0), 0.5, blur=24)
    m, d = _mask(layer.size)
    d.rounded_rectangle((pad, pad, pad + PW, pad + PH), 40, fill=255)
    layer.alpha_composite(_tint(m, (6, 14, 32), 0.80))
    m, d = _mask(layer.size)
    d.rounded_rectangle((pad + 1.5, pad + 1.5, pad + PW - 1.5, pad + PH - 1.5), 38.5, outline=255, width=3)
    layer.alpha_composite(_tint(m, (255, 255, 255), 0.16))
    d = ImageDraw.Draw(layer)
    _tracked(d, "SEAT PUSH", pad + PW / 2.0, pad + 44, 2.8, _font(23), CYAN + (255,), "center")

    cx, cy, R = pad + PW / 2.0, pad + 198.0, 92.0
    th = HL.theta(s)
    # dial ring + four tick marks (rider frame: up = toward the head, right = rider's right)
    m, d = _mask(layer.size)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=255, width=3)
    for a in (0.0, 90.0, 180.0, 270.0):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        d.line((cx + ca * (R - 14), cy + sa * (R - 14), cx + ca * (R + 2), cy + sa * (R + 2)), fill=255, width=5)
    layer.alpha_composite(_tint(m, (170, 196, 240), 0.55))
    # sweeping trail of the push (last 70 deg); rider frame on screen = (-sin q, -cos q)
    m, d = _mask(layer.size)
    pts = []
    for i in range(0, 15):
        q = th - math.radians(70.0) * (1.0 - i / 14.0)
        pts.append((cx - math.sin(q) * (R - 20.0), cy - math.cos(q) * (R - 20.0)))
    d.line(pts, fill=255, width=6, joint="curve")
    layer.alpha_composite(_tint(m, GOLD, 0.42))
    # rider pictogram, seen from behind: seat bar, shoulders, head
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((cx - 34, cy + 30, cx + 34, cy + 46), 8, fill=(70, 96, 150, 255))
    m, d = _mask(layer.size)
    d.line((cx - 30, cy + 14, cx + 30, cy + 14), fill=255, width=20)
    d.line((cx, cy + 14, cx, cy - 6), fill=255, width=22)
    layer.alpha_composite(_tint(m, (226, 232, 246), 0.92))
    m, d = _mask(layer.size)
    d.ellipse((cx - 15, cy - 34, cx + 15, cy - 4), fill=255)
    layer.alpha_composite(_tint(m, (246, 224, 198), 0.98))
    # push arrow (length 0.78 R from centre), gold; hotter as it points into the seat (th ~ 180 deg)
    hot = 0.5 + 0.5 * math.cos(th - math.pi)          # 1 at 180 deg (into the seat), 0 at 0 deg
    L = R * 0.80
    tip = (cx - math.sin(th) * L, cy - math.cos(th) * L)
    st_ = (cx - math.sin(th) * 16.0, cy - math.cos(th) * 16.0)
    col = (int(lerp(255, 255, hot)), int(lerp(198, 122, hot)), int(lerp(58, 84, hot)))
    m, d = _mask(layer.size)
    d.line([st_, tip], fill=255, width=20)
    _arrow_head(d, st_, (cx - math.sin(th) * (L + 26.0), cy - math.cos(th) * (L + 26.0)), 46.0, 255)
    layer.alpha_composite(_tint(m.filter(ImageFilter.GaussianBlur(12)), col, 0.85))
    layer.alpha_composite(_tint(m, col, 1.0))
    # label
    ImageDraw.Draw(layer).text((pad + PW / 2.0, pad + PH - 30), _FORCE_SHORT.get(HL.force_label(s), HL.force_label(s)),
                               font=_font(30), fill=WHITE + (255,), anchor="ms")
    _blit(ov, layer, 704 - pad, 292 - pad, alpha=show)


# --------------------------------------------------------------------------- end card (S8)
EC_L1 = "The track spins."
EC_L2A = "You "
EC_L2B = "don't."


def _orbit_glyph():
    """Cached gold orbit glyph: a ring (the roll), straight heartline through it, centre dot."""
    hit = _CACHE.get("orbit_glyph")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    cx, cy, r = 540, 496, 86
    d.line((cx - 172, cy, cx + 172, cy), fill=255, width=11)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=11)
    # spin arrowhead on top of the ring, pointing right (clockwise)
    d.polygon([(cx + 20, cy - r - 24), (cx + 26, cy - r + 24), (cx + 72, cy - r)], fill=255)
    _CACHE["orbit_glyph"] = m
    hit = m
    return hit


def _centre_dot_mask():
    hit = _CACHE.get("orbit_dot")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    d.ellipse((540 - 17, 496 - 17, 540 + 17, 496 + 17), fill=255)
    _CACHE["orbit_dot"] = m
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
    # gold orbit glyph above the type
    gm = _orbit_glyph()
    dm = _centre_dot_mask()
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

    # line 1: "The track spins."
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

    # line 2: "You don't." with the gold box wiping in behind "don't."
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

    # ---- S2: opaque 2D end-view board replaces the 3D frame -----------------
    if shot == "S2":
        ov = _bp_bg().copy()
        draw_blueprint(ov, t)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 3.9, 4.32))
        return ov.convert("RGB")

    if fx:
        img = apply_post(img, frame)

    ov = img.convert("RGBA")
    _blit(ov, _scrim(), 0, 0)

    if t < END_CARD_T:
        if shot == "S3":
            draw_chip(ov, "HEARTLINE \u00b7 1.2 m ABOVE THE RAILS", 540, 1264, GOLD,
                      seg(t, 7.35, 7.70), 0.5, 34)
        elif shot == "S4":
            draw_ghost_overlay(ov, t)
            draw_chip(ov, "AROUND THE RAILS", 540, 1300, RED, seg(t, 10.84, 11.16), 0.8, 40)
        elif shot == "S5":
            s5, _g5 = HL.take_at("S5", t)
            draw_force_dial(ov, t, s5, smoother(seg(t, 15.22, 15.62)) * (1.0 - smoother(seg(t, 21.28, 21.60))))
            draw_chip(ov, "1 g \u00b7 DIRECTION ROTATES", 540, 1300, GOLD, seg(t, 18.95, 19.30), 0.5, 36)
        elif shot == "S6":
            draw_chip(ov, "HEARTLINING", 540, 1272, GOLD, seg(t, 21.95, 22.30), 0.8, 44)
        elif shot == "S7":
            draw_chip(ov, "THE TRACK SPINS \u00b7 YOU DON'T", 540, 1278, GOLD, seg(t, 27.52, 27.87), 0.5, 36)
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
