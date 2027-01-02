"""Cloud post-production for film #8, "How Indians Ride a Bike on Walls" (the well of
death / maut ka kuan, slug how-indians-ride-a-bike-on-walls).

Burns the 2D HUD over the frames of well/render_frames.py (1080x1920, 30 fps, 924
frames) and over the real hook clip (frames 0-59, loaded from --hookdir): a night-fair
wall-of-death still, "The game of death wall in Sati Ma fair at Kalyani", Pinakpani,
CC BY-SA 4.0, Wikimedia Commons - see well/assets/hook/CREDIT.txt.

Series identity: "3D Explainers - the Gold Answer" (docs/series-identity.md).
Every beat opens on a short REAL slice, then hard-cuts to the 3D model (gold "3D" tag):

  * S1    frames 0-59 real still push-in, 60-119 the 3D well reveal
  * S2    real-vs-3D split board: left the real still, right the side cutaway
  * S3    real slice, then the too-slow bike and the "TOO SLOW" pill
  * S4    real slice, then the red guess / gold "FAST ENOUGH" cards (the gold reveal)
  * S5    real slice, then the live speed / push / grip gauge
  * S6    real slice, then the lean chip
  * S7    real slice, then the pull-out over the fair
  * S8    end card with the rehook for the next episode

Usage (inside assemble-well.yml):
    python well/compose_frames.py --src raw --out final --hookdir hookf \
        --script well/cloud/script.json --timing well/cloud/timing.json
"""
import argparse
import glob
import json
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import w_model as L  # noqa: E402

W, H = 1080, 1920
FPS = 30
TOTAL = int(L.TOTAL_FRAMES)

FONT_PATH = os.path.abspath(os.path.join(HERE, "..", "brakes", "assets", "fonts", "poppins-800.ttf"))
DEFAULT_SCRIPT = os.path.join(HERE, "cloud", "script.json")
DEFAULT_TIMING = os.path.join(HERE, "cloud", "timing.json")

WHITE = (255, 255, 255)
GOLD = (255, 198, 58)
GOLD_HI = (255, 224, 150)
CYAN = (143, 233, 255)
BLUE = (99, 179, 255)
RED = (255, 93, 93)
GREEN = (108, 240, 168)
CREAM = (246, 232, 205)
NAVY = (7, 18, 38)
INK = (4, 7, 15)

EP_TAG = "3D EXPLAINERS \u00b7 No. 08"
FOOT_FALLBACK = "Illustrative graphics - one generic well, rounded figures."

# --------------------------------------------------------------------------- timing
REAL_IN = 24                     # frames of the real clip that open each beat
REAL_STARTS = {"S3": 8, "S4": 22, "S5": 34, "S6": 46, "S7": 4}
TAG_X, TAG_Y = 150, 366
TAG_YS = {"S4": 540}
CHIME_T = 11.40                  # the gold reveal card lands here (mix.py uses it too)
END_CARD_T = float(L.END_CARD_T)  # 29.30
END_CARD_HOLD = END_CARD_T + 0.11

# banner: (tracked title, sub line, accent colour) per beat
BANNERS = [
    ("3D EXPLAINERS \u00b7 WELL OF DEATH", "Bikes ride a vertical wall.", GOLD),
    ("THE REAL ONE \u00b7 OUR 3D MODEL", "A wooden drum. A flat floor.", CYAN),
    ("THE RULE \u00b7 SPEED = PUSH", "Slow down? You slide.", GOLD),
    ("THE RULE \u00b7 N = mv\u00b2/R", "Faster = harder push.", GOLD),
    ("THE SQUEEZE \u00b7 MORE GRIP", "More speed, more bite.", GOLD),
    ("THE PAYOFF \u00b7 NO HANDS", "The wall does the holding.", GOLD),
    ("YOUR NEXT MELA", "Someone is riding the wall.", GOLD),
]
NEXT_PILL = "NEXT TIME"
NEXT_A, NEXT_B = "Why a spinning top ", "never falls over"

BEATS = []
EC_L1 = "Go faster."
EC_L2A, EC_L2B = "The wall ", "holds you."
FOOT = FOOT_FALLBACK


# --------------------------------------------------------------------------- basics
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def seg(t, a, b):
    if b <= a:
        return 1.0 if t >= b else 0.0
    return clamp((t - a) / (b - a))


def smoother(x):
    x = clamp(x)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


_FONTS = {}


def _font(size):
    key = int(round(size))
    f = _FONTS.get(key)
    if f is None:
        f = ImageFont.truetype(FONT_PATH, key)
        _FONTS[key] = f
    return f


def _tracked_w(text, track, font):
    return sum(font.getlength(ch) for ch in text) + track * max(0, len(text) - 1)


def _tracked(d, text, cx, cy, track, font, fill, anchor="center"):
    """Letter-spaced text. anchor: center | left. cy = vertical middle."""
    total = _tracked_w(text, track, font)
    x = cx - total / 2.0 if anchor == "center" else cx
    for ch in text:
        d.text((x, cy), ch, font=font, fill=fill, anchor="lm")
        x += font.getlength(ch) + track
    return total


def _mask(size):
    m = Image.new("L", (int(size[0]), int(size[1])), 0)
    return m, ImageDraw.Draw(m)


def _tint(mask, rgb, a=1.0):
    layer = Image.new("RGBA", mask.size, (rgb[0], rgb[1], rgb[2], 0))
    if a >= 1.0:
        layer.putalpha(mask)
    else:
        layer.putalpha(mask.point(lambda v: int(v * a)))
    return layer


def _glow(layer, mask, rgb, a, blur):
    layer.alpha_composite(_tint(mask.filter(ImageFilter.GaussianBlur(blur)), rgb, a))


def _blit(ov, layer, x, y, alpha=1.0):
    if alpha >= 0.999:
        ov.alpha_composite(layer, (int(x), int(y)))
        return
    if alpha <= 0.001:
        return
    l2 = layer.copy()
    l2.putalpha(l2.getchannel("A").point(lambda v: int(v * alpha)))
    ov.alpha_composite(l2, (int(x), int(y)))


def _fit(text, size, maxw, font_fn=None):
    f = _font(size)
    if f.getlength(text) <= maxw:
        return size
    return max(12.0, math.floor(size * maxw / f.getlength(text)))


# --------------------------------------------------------------------------- captions
def parse_markup(s):
    """'No [seatbelt].' -> [(text, colour)] with [...] gold and {...} red."""
    out = []
    i = 0
    cur = ""
    col = WHITE
    while i < len(s):
        ch = s[i]
        if ch in "[{" and not (i + 1 < len(s) and s[i + 1] == ch):
            close = "]" if ch == "[" else "}"
            j = s.find(close, i + 1)
            if j > i:
                if cur:
                    out.append((cur, col))
                    cur = ""
                out.append((s[i + 1:j], GOLD if ch == "[" else RED))
                i = j + 1
                continue
        cur += ch
        i += 1
    if cur:
        out.append((cur, col))
    return out


def load_beats(script_path, timing_path):
    sc = json.load(open(script_path, "r", encoding="utf-8"))
    tm = json.load(open(timing_path, "r", encoding="utf-8"))
    beats = []
    for sb, tb in zip(sc["beats"], tm["beats"]):
        caps = []
        for s, wnd in zip(sb["captions"], tb["captions"]):
            caps.append((float(wnd[0]), float(wnd[1]), s))
        beats.append({"t0": float(sb["start"]), "t1": float(sb["end"]), "caps": caps})
    return beats, sc


CAP_Y = 1494
CAP_MAXW = 964


def active_caption(t):
    for b in BEATS:
        for (c0, c1, s) in b["caps"]:
            if c0 - 0.005 <= t < c1 - 0.001:
                return c0, c1, s
    return None


def draw_captions(ov, t):
    hit = active_caption(t)
    if hit is None:
        return
    c0, c1, markup = hit
    parts = parse_markup(markup)
    plain = "".join(p[0] for p in parts)
    size = _fit(plain, 106, CAP_MAXW)
    f = _font(size)
    stroke = max(7, int(round(size * 0.115)))
    total = sum(f.getlength(p[0]) for p in parts)
    k = seg(t, c0, c0 + 0.13)
    if k <= 0.001:
        return
    rise = (1.0 - ease_out(k)) * 22.0
    x = 540 - total / 2.0
    y = CAP_Y + rise
    m, d = _mask((W, H))
    for txt, _c in parts:
        d.text((x, y), txt, font=f, fill=255, anchor="ls", stroke_width=stroke, stroke_fill=255)
        x += f.getlength(txt)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _glow(lay, m, (0, 0, 0), 0.55, 26)
    lay.alpha_composite(_tint(m, (0, 0, 0), 0.9))
    m2, d2 = _mask((W, H))
    x = 540 - total / 2.0
    for txt, col in parts:
        d2.text((x, y), txt, font=f, fill=255, anchor="ls")
        x += f.getlength(txt)
    lay.alpha_composite(_tint(m2, WHITE, 1.0))
    # per-part colouring
    x = 540 - total / 2.0
    for txt, col in parts:
        if col != WHITE:
            mm, dd = _mask((W, H))
            dd.text((x, y), txt, font=f, fill=255, anchor="ls")
            lay.alpha_composite(_tint(mm, col, 1.0))
        x += f.getlength(txt)
    _blit(ov, lay, 0, 0, alpha=clamp(k * 1.9))


# --------------------------------------------------------------------------- banner
def draw_banner(ov, bi, t):
    if bi >= len(BANNERS):
        return
    title, sub, rgb = BANNERS[bi]
    beat = BEATS[min(bi, len(BEATS) - 1)]
    start = 0.20 if bi == 0 else beat["t0"] + 0.03
    k = seg(t, start, start + 0.30)
    if k <= 0.001:
        return
    ft = _font(25)
    fs = _font(45)
    tw = _tracked_w(title, 3.4, ft)
    sw = fs.getlength(sub)
    pad = 30
    x0 = 64
    wbox = max(tw, sw) + pad * 2 + 6
    y0 = 196
    hbox = 126
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(panel)
    d.rounded_rectangle((x0, y0, x0 + wbox, y0 + hbox), 24, fill=(5, 10, 22, 205))
    lay.alpha_composite(panel)
    # accent edge
    bar = ImageDraw.Draw(lay)
    bar.rounded_rectangle((x0, y0, x0 + 7, y0 + hbox), 4, fill=rgb + (255,))
    _tracked(bar, title, x0 + pad + 6, y0 + 40, 3.4, ft, rgb + (255,), "left")
    bar.text((x0 + pad + 6, y0 + 96), sub, font=fs, fill=WHITE + (255,), anchor="ls")
    _blit(ov, lay, 0, (1.0 - ease_out(k)) * -26.0, alpha=clamp(k * 1.6))


def draw_foot_chip(ov, t, alpha=1.0):
    if alpha <= 0.001:
        return
    fs = 23
    f = _font(fs)
    txt = FOOT
    tw = f.getlength(txt)
    if tw > 900:
        fs = int(23 * 900 / tw)
        f = _font(fs)
        tw = f.getlength(txt)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    pad = 26
    x0, y0 = 540 - tw / 2.0 - pad, 1718
    d.rounded_rectangle((x0, y0, x0 + tw + pad * 2, y0 + 48), 24, fill=(4, 9, 18, 150))
    d.text((540, y0 + 34), txt, font=f, fill=(236, 243, 255, 205), anchor="ms")
    _blit(ov, lay, 0, 0, alpha=clamp(alpha))


def _split_tag(ov, text, x, y, rgb, alpha=1.0):
    if alpha <= 0.001:
        return
    f = _font(25)
    tw = _tracked_w(text, 3.2, f) + 52
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((x, y, x + tw, y + 52), 26, fill=(4, 9, 18, 175))
    d.rounded_rectangle((x, y, x + tw, y + 52), 26, outline=rgb + (215,), width=3)
    _tracked(d, text, x + tw / 2.0, y + 27, 3.2, f, rgb + (255,), "center")
    _blit(ov, lay, 0, 0, alpha=clamp(alpha))


def _cut_flash(ov, x, y, rgb, k):
    """Soft ring pulse around the tag when the 3D cut lands."""
    if k <= 0.01:
        return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    m, d = _mask((W, H))
    r = 90 + 70 * (1.0 - k)
    d.ellipse((x + 66 - r, y + 26 - r * 0.7, x + 66 + r, y + 26 + r * 0.7), outline=255,
              width=max(3, int(16 * k)))
    _glow(lay, m, rgb, 0.45 * k, 26)
    _blit(ov, lay, 0, 0)


# --------------------------------------------------------------------------- pills / cards
def draw_pill(ov, text, sub, cx, cy, rgb, k_in, k, size=44):
    if k <= 0.001:
        return
    f = _font(size)
    fs = _font(26)
    tw = max(f.getlength(text), fs.getlength(sub) if sub else 0) + 92
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    x0, y0 = cx - tw / 2.0, cy - 62
    hh = 124 if sub else 84
    d.rounded_rectangle((x0, y0, x0 + tw, y0 + hh), 40, fill=(4, 9, 18, 200))
    d.rounded_rectangle((x0, y0, x0 + tw, y0 + hh), 40, outline=rgb + (230,), width=3)
    d.text((cx, y0 + 52 if sub else y0 + 52), text, font=f, fill=rgb + (255,), anchor="ms")
    if sub:
        d.text((cx, y0 + 100), sub, font=fs, fill=(230, 240, 255, 215), anchor="ms")
    _blit(ov, lay, 0, (1.0 - ease_out(k_in)) * 24.0, alpha=clamp(k * 1.7))


def _card(ov, x0, y0, x1, y1, head, big, sub, rgb, k, glow=0.0):
    if k <= 0.001:
        return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if glow > 0.01:
        m, dm = _mask((W, H))
        dm.rounded_rectangle((x0, y0, x1, y1), 34, fill=255)
        _glow(lay, m, rgb, 0.55 * glow, 46)
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((x0, y0, x1, y1), 34, fill=(4, 9, 18, 208))
    d.rounded_rectangle((x0, y0, x1, y1), 34, outline=rgb + (int(200 * (0.6 + 0.4 * glow)),), width=3)
    cx = (x0 + x1) / 2.0
    fh = _font(25)
    _tracked(d, head, cx, y0 + 44, 3.6, fh, rgb + (255,), "center")
    fb = _font(74)
    d.text((cx, y0 + 136), big, font=fb, fill=WHITE + (255,), anchor="ms")
    fs = _font(27)
    d.text((cx, y0 + 190), sub, font=fs, fill=(226, 236, 255, 225), anchor="ms")
    _blit(ov, lay, 0, (1.0 - ease_out(k)) * 22.0, alpha=clamp(k * 1.7))


def draw_chip(ov, text, sub, cx, cy, rgb, k, size=52, glow=0.0):
    if k <= 0.001:
        return
    f = _font(size)
    fs = _font(25)
    tw = max(f.getlength(text), fs.getlength(sub)) + 96
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x0, y0 = cx - tw / 2.0, cy - 74
    if glow > 0.01:
        m, dm = _mask((W, H))
        dm.rounded_rectangle((x0, y0, x0 + tw, y0 + 148), 48, fill=255)
        _glow(lay, m, rgb, 0.45 * glow, 44)
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((x0, y0, x0 + tw, y0 + 148), 48, fill=(4, 9, 18, 205))
    d.rounded_rectangle((x0, y0, x0 + tw, y0 + 148), 48, outline=rgb + (220,), width=3)
    d.text((cx, y0 + 62), text, font=f, fill=WHITE + (255,), anchor="ms")
    d.text((cx, y0 + 118), sub, font=fs, fill=rgb + (240,), anchor="ms")
    _blit(ov, lay, 0, (1.0 - ease_out(k)) * 20.0, alpha=clamp(k * 1.7))


# --------------------------------------------------------------------------- live gauge (S5)
def draw_gauge(ov, t, k):
    if k <= 0.001:
        return
    v = L.speed_at(t)
    kmh = v * 3.6
    nk = L.normal_force(v) / 1000.0
    grip = L.friction_capacity(v)
    rows = [("SPEED", "%.0f km/h" % kmh, kmh / 60.0, GOLD),
            ("PUSH  N", "%.2f kN" % nk, nk / 5.0, CYAN),
            ("GRIP", "%.2f \u00d7 weight" % grip, grip / 3.0, GREEN if grip > 1.0 else RED)]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    x0, x1 = 104, 976
    y0 = 906
    d.rounded_rectangle((x0, y0, x1, y0 + 434), 30, fill=(4, 9, 18, 200))
    d.rounded_rectangle((x0, y0, x1, y0 + 434), 30, outline=(150, 180, 240, 90), width=2)
    for i, (label, val, frac, rgb) in enumerate(rows):
        ry = y0 + 66 + i * 128
        f = _font(24)
        _tracked(d, label, x0 + 44, ry - 22, 3.0, f, (200, 216, 246, 230), "left")
        d.text((x1 - 44, ry - 14), val, font=_font(44), fill=rgb + (255,), anchor="rs")
        bx0, bx1 = x0 + 44, x1 - 44
        d.rounded_rectangle((bx0, ry + 26, bx1, ry + 44), 9, fill=(255, 255, 255, 34))
        w = (bx1 - bx0) * clamp(frac)
        if w > 4:
            d.rounded_rectangle((bx0, ry + 26, bx0 + w, ry + 44), 9, fill=rgb + (235,))
    _blit(ov, lay, 0, (1.0 - ease_out(k)) * 24.0, alpha=clamp(k * 1.8))


# --------------------------------------------------------------------------- split board (S2)
_BOARD = {}


def _board_bg():
    hit = _BOARD.get("bg")
    if hit is not None:
        return hit
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr[:, :, 0] = (8 + 12 * ys).astype(np.uint8)
    arr[:, :, 1] = (15 + 18 * ys).astype(np.uint8)
    arr[:, :, 2] = (32 + 34 * ys).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    d = ImageDraw.Draw(img)
    for x in range(0, W, 60):
        d.line((x, 0, x, H), fill=(120, 160, 230, 16), width=1)
    for y in range(0, H, 60):
        d.line((0, y, W, y), fill=(120, 160, 230, 16), width=1)
    _BOARD["bg"] = img
    return img


def _rounded_mask(size, radius):
    key = ("rm", int(size[0]), int(size[1]), radius)
    hit = _BOARD.get(key)
    if hit is not None:
        return hit
    m, d = _mask(size)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius, fill=255)
    _BOARD[key] = m
    return m


def _cover(img, w, h, zoom=1.0, cx=0.5, cy=0.5):
    iw, ih = img.size
    s = max(w / float(iw), h / float(ih)) * zoom
    nw, nh = max(w, int(round(iw * s))), max(h, int(round(ih * s)))
    im = img.resize((nw, nh), Image.LANCZOS)
    left = int((nw - w) * cx)
    top = int((nh - h) * cy)
    return im.crop((left, top, left + w, top + h))


def _arrow(d, p, q, rgb, width=6, head=20):
    d.line((p[0], p[1], q[0], q[1]), fill=rgb, width=width)
    dx, dy = q[0] - p[0], q[1] - p[1]
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    nx, ny = -uy, ux
    d.polygon([(q[0] + ux * head * 0.55, q[1] + uy * head * 0.55),
               (q[0] - ux * head * 0.45 + nx * head * 0.52, q[1] - uy * head * 0.45 + ny * head * 0.52),
               (q[0] - ux * head * 0.45 - nx * head * 0.52, q[1] - uy * head * 0.45 - ny * head * 0.52)],
              fill=rgb)


def draw_board(ov, t, frame, hookdir):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)

    # ---- labels -------------------------------------------------------------
    fl = _font(23)
    _tracked(d, "THE REAL ONE", 288, 268, 3.4, fl, CREAM + (235,), "center")
    _tracked(d, "OUR 3D MODEL", 800, 268, 3.4, fl, CREAM + (235,), "center")

    # ---- left panel: the real still ----------------------------------------
    p0, p1 = (56, 306), (520, 1392)
    pw, ph = p1[0] - p0[0], p1[1] - p0[1]
    path = hook_path(hookdir, frame % 60)
    if path:
        src = Image.open(path).convert("RGB")
        zoom = 1.0 + 0.06 * seg(t, 4.0, 6.9)
        plate = _cover(src, pw, ph, zoom=zoom, cx=0.5, cy=0.5 - 0.03 * seg(t, 4.0, 6.9)).convert("RGBA")
        plate.putalpha(_rounded_mask((pw, ph), 26))
        lay.alpha_composite(plate, p0)
        d.rounded_rectangle((p0[0], p0[1], p1[0], p1[1]), 26, outline=(255, 240, 205, 120), width=3)

    # ---- divider -----------------------------------------------------------
    for y in range(306, 1444, 28):
        d.line((552, y, 552, y + 14), fill=(255, 214, 120, 150), width=4)

    # ---- right panel: side cutaway -----------------------------------------
    q0, q1 = (584, 306), (1024, 1392)
    d.rounded_rectangle((q0[0], q0[1], q1[0], q1[1]), 26, fill=(6, 12, 26, 205))
    d.rounded_rectangle((q0[0], q0[1], q1[0], q1[1]), 26, outline=(150, 180, 240, 95), width=2)

    gx0, gx1 = 604, 1004
    floor_y = 1300
    wall_l, wall_r = 664, 906
    wall_top = 560
    ink = (238, 236, 226, 255)
    dim = (150, 170, 205, 220)

    # floor + walls
    d.line((gx0, floor_y, gx1, floor_y), fill=ink, width=7)
    d.line((wall_l, floor_y, wall_l, wall_top), fill=ink, width=7)
    d.line((wall_r, floor_y, wall_r, wall_top), fill=ink, width=7)
    # plank hatching
    for y in range(wall_top + 10, floor_y - 4, 26):
        d.line((wall_l, y, wall_r, y), fill=(150, 170, 205, 55), width=1)
    # rim caps
    d.arc((wall_l - 14, wall_top - 30, wall_r + 14, wall_top + 30), 180, 360, fill=ink, width=6)

    # the bike on the right wall (side elevation)
    cy = 900
    bx = wall_r - 26
    for wy in (cy + 46, cy - 46):
        d.ellipse((bx - 20, wy - 20, bx + 20, wy + 20), outline=ink, width=5)
    d.line((bx, cy + 46, bx - 24, cy), fill=ink, width=5)
    d.line((bx, cy - 46, bx - 24, cy), fill=ink, width=5)
    d.line((bx - 24, cy, bx - 24, cy - 24), fill=ink, width=4)
    # rider: leaning into the well
    hx, hy = bx - 58, cy - 34
    d.ellipse((hx - 15, hy - 15, hx + 15, hy + 15), outline=GOLD, width=5)
    d.line((hx + 8, hy + 12, bx - 26, cy + 6), fill=GOLD, width=7)
    d.line((hx + 2, hy + 16, hx - 6, cy + 12), fill=GOLD, width=6)
    d.line((hx, hy + 4, hx + 34, hy - 6), fill=GOLD, width=6)

    # force arrows
    _arrow(d, (wall_r + 8, cy), (wall_r - 74, cy), (255, 198, 58, 255), 7, 20)
    _arrow(d, (bx - 6, cy + 90), (bx - 6, cy + 168), (255, 120, 120, 240), 6, 18)
    _arrow(d, (bx + 2, cy - 96), (bx + 2, cy - 176), (143, 233, 255, 240), 6, 18)

    # radius line
    d.line((wall_l, floor_y - 60, wall_l + 4, floor_y - 60), fill=dim, width=3)
    d.line((wall_l, floor_y - 46, wall_l, floor_y - 74), fill=dim, width=3)
    fd = _font(21)
    d.text((wall_l + 150, floor_y - 60), "R 5.5 m", font=fd, fill=dim, anchor="mm")
    d.text((wall_l + 74, floor_y + 34), "plank wall", font=fd, fill=dim, anchor="lm")
    d.text((gx1 - 4, floor_y + 34), "flat floor", font=fd, fill=dim, anchor="rm")
    d.text((bx - 40, cy + 186), "weight", font=fd, fill=(255, 150, 150, 235), anchor="mm")
    d.text((bx + 16, cy - 196), "speed", font=fd, fill=(150, 235, 255, 235), anchor="mm")
    d.text((wall_r - 44, cy - 96), "N", font=_font(30), fill=GOLD + (255,), anchor="mm")

    # centre mark + radius arc
    d.ellipse((wall_l + 108, floor_y - 60 - 4, wall_l + 108 + 8, floor_y - 60 + 4), fill=dim)
    d.arc((wall_l, floor_y - 300, wall_r, floor_y + 200), 236, 270, fill=(255, 198, 58, 140), width=3)

    _blit(ov, lay, 0, 0)


# --------------------------------------------------------------------------- post
_POST = {}


def _vignette():
    hit = _POST.get("vig")
    if hit is not None:
        return hit
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W / 2.0) / (W / 2.0)
    ny = (yy - H / 2.0) / (H / 2.0)
    r = np.sqrt(nx * nx * 0.82 + ny * ny * 0.55)
    v = 1.0 - 0.32 * np.clip(r, 0.0, 1.35) ** 2.4
    v = np.clip(v, 0.55, 1.0)[..., None]
    _POST["vig"] = v.astype(np.float32)
    return _POST["vig"]


def _grain(frame, strength):
    rng = np.random.default_rng(1000 + (frame * 7919) % 99991)
    small = rng.standard_normal((H // 4, W // 4)).astype(np.float32)
    g = np.asarray(Image.fromarray(np.clip(small * 40 + 128, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR),
                   dtype=np.float32)
    return ((g - 128.0) / 128.0)[..., None] * (0.030 * strength)


def apply_post(img, frame, strength=1.0):
    a = np.asarray(img, dtype=np.float32) / 255.0
    # bloom: bright pass, blurred, screen blend
    b = np.clip((a.max(axis=2) - 0.70) / 0.30, 0.0, 1.0) ** 1.35
    if float(b.max()) > 0.0:
        bright = np.clip(a * b[..., None], 0.0, 1.0)
        im = Image.fromarray((bright * 255.0).astype(np.uint8)).resize((W // 3, H // 3), Image.BILINEAR)
        im = im.filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BILINEAR)
        bl = (np.asarray(im, dtype=np.float32) / 255.0) * (0.38 * strength)
        a = 1.0 - (1.0 - a) * (1.0 - bl)
    # saturation
    luma = (a[:, :, 0] * 0.2126 + a[:, :, 1] * 0.7152 + a[:, :, 2] * 0.0722)[..., None]
    a = luma + (a - luma) * (1.0 + 0.16 * strength)
    # contrast around 0.42
    a = (a - 0.42) * (1.0 + 0.085 * strength) + 0.42
    # split tone: cool shadows, warm highlights
    sh = np.clip((0.42 - luma) / 0.42, 0.0, 1.0)
    hi = np.clip((luma - 0.55) / 0.45, 0.0, 1.0)
    a += sh * np.array([0.004, 0.010, 0.030], dtype=np.float32) * strength
    a += hi * np.array([0.030, 0.014, -0.004], dtype=np.float32) * strength
    a *= _vignette()
    a += _grain(frame, strength)
    return Image.fromarray(np.clip(a * 255.0, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------- end card
_EC = {}


def _ec_bg():
    hit = _EC.get("bg")
    if hit is not None:
        return hit
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    arr[:, :, 0] = (6 + 16 * yy).astype(np.uint8)
    arr[:, :, 1] = (11 + 24 * yy).astype(np.uint8)
    arr[:, :, 2] = (26 + 40 * yy).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    # faint horizon glow behind the type
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((90, 560, 990, 1420), fill=(255, 190, 90, 26))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(120)))
    _EC["bg"] = img
    return img


def _well_glyph():
    """The drum seen in perspective with one bike stuck to the inner wall."""
    hit = _EC.get("glyph")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    cx, cy = 540, 606
    rx, ry, hh = 214, 88, 120
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=255, width=9)
    d.arc((cx - rx, cy - ry + hh, cx + rx, cy + ry + hh), 0, 180, fill=255, width=9)
    d.line((cx - rx, cy, cx - rx, cy + hh), fill=255, width=9)
    d.line((cx + rx, cy, cx + rx, cy + hh), fill=255, width=9)
    d.ellipse((cx - rx + 34, cy - ry + 22, cx + rx - 34, cy + ry - 22), outline=255, width=5)
    _EC["glyph"] = m
    return m


def _bike_dot_mask():
    hit = _EC.get("dot")
    if hit is not None:
        return hit
    m, d = _mask((W, H))
    cx, cy = 540, 606
    a = math.radians(214.0)
    px, py = cx + 180 * math.cos(a), cy + 71 * math.sin(a)
    d.ellipse((px - 20, py - 20, px + 20, py + 20), fill=255)
    _EC["dot"] = m
    return m


def draw_end_card(ov, t):
    T = END_CARD_T
    k = smoother(seg(t, T, END_CARD_HOLD))
    if k <= 0.001:
        return
    _blit(ov, _ec_bg(), 0, 0, alpha=k)
    m, d = _mask((W, H))
    for i in range(84):
        a0 = i * (360.0 / 84) + t * 14.0
        d.arc((540 - 300, 606 - 300, 540 + 300, 606 + 300), a0, a0 + 2.2, fill=255, width=3)
    _blit(ov, _tint(m, (165, 195, 255), 0.10), 0, 0, alpha=k)

    gm = _well_glyph()
    dm = _bike_dot_mask()
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lay.alpha_composite(_tint(gm.filter(ImageFilter.GaussianBlur(14)), (255, 190, 90), 0.85))
    lay.alpha_composite(_tint(gm, GOLD, 0.95))
    lay.alpha_composite(_tint(dm.filter(ImageFilter.GaussianBlur(11)), (255, 240, 190), 0.9))
    lay.alpha_composite(_tint(dm, (255, 246, 214), 1.0))
    _blit(ov, lay, 0, 0, alpha=k)

    k1 = seg(t, T + 0.02, T + 0.20)
    if k1 > 0.001:
        m, d = _mask((W, 120))
        _tracked(d, EP_TAG, 540, 60, 7.0, _font(27), 255, "center")
        _blit(ov, _tint(m, GOLD, 0.95), 0, 856 - 60, alpha=clamp(k1))

    k2 = seg(t, T + 0.04, T + 0.24)
    if k2 > 0.001:
        s1 = _fit(EC_L1, 104, 940)
        f1 = _font(s1)
        oy = 864
        m, d = _mask((W, 260))
        d.text((540, 962 - oy), EC_L1, font=f1, fill=255, anchor="ms")
        layer = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
        _glow(layer, m, (0, 0, 0), 0.5, 22)
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k2)) * 26.0, alpha=clamp(k2 * 1.8))

    k3 = seg(t, T + 0.12, T + 0.32)
    if k3 > 0.001:
        s2 = 108.0
        wa, wb, pad = _font(s2).getlength(EC_L2A), _font(s2).getlength(EC_L2B), 30.0
        if wa + wb + pad * 2 > 960:
            s2 = math.floor(s2 * 960 / (wa + wb + pad * 2))
            wa, wb = _font(s2).getlength(EC_L2A), _font(s2).getlength(EC_L2B)
        f2 = _font(s2)
        x0 = 540 - (wa + wb + pad * 2) / 2.0
        y2 = 1106.0
        box_x = x0 + wa - 4.0
        box_w = wb + pad * 2 + 8.0
        box_h = s2 * 1.32
        box_y = y2 - s2 * 0.99
        wipe = ease_out(seg(t, T + 0.20, T + 0.45))
        oy = 990
        lw, lh = W, 260
        layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        by = box_y - oy
        if wipe > 0.001:
            m, d = _mask((lw, lh))
            d.rounded_rectangle((box_x, by, box_x + box_w * wipe, by + box_h), 28, fill=255)
            _glow(layer, m, (255, 175, 55), 0.5, 36)
            layer.alpha_composite(_tint(m, GOLD, 1.0))
        m, d = _mask((lw, lh))
        tb = y2 - oy
        d.text((x0, tb + 7), EC_L2A, font=f2, fill=255, anchor="ls")
        kt2 = seg(t, T + 0.26, T + 0.42)
        if kt2 > 0.001:
            d.text((x0 + wa + pad, tb + 7), EC_L2B, font=f2, fill=255, anchor="ls")
        _glow(layer, m, (0, 0, 0), 0.45, 20)
        m, d = _mask((lw, lh))
        d.text((x0, tb), EC_L2A, font=f2, fill=255, anchor="ls")
        layer.alpha_composite(_tint(m, WHITE, 1.0))
        if kt2 > 0.001:
            m, d = _mask((lw, lh))
            d.text((x0 + wa + pad, tb), EC_L2B, font=f2, fill=255, anchor="ls")
            layer.alpha_composite(_tint(m, NAVY, clamp(kt2 * 1.6)))
        _blit(ov, layer, 0, oy + (1.0 - ease_out(k3)) * 30.0, alpha=clamp(k3 * 1.8))

    k5 = seg(t, T + 0.36, T + 0.58)
    if k5 > 0.001:
        a5 = clamp(k5 * 1.8) * k
        rise = (1.0 - ease_out(k5)) * 18.0
        lw, lh = W, 320
        oy = 1200
        lay = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        fk = _font(27)
        kw = _tracked_w(NEXT_PILL, 3.0, fk) + 62.0
        kh = 52.0
        kx, ky = 540 - kw / 2.0, 30.0
        mk, dk = _mask((lw, lh))
        dk.rounded_rectangle((kx, ky, kx + kw, ky + kh), kh / 2, fill=255)
        lay.alpha_composite(_tint(mk.filter(ImageFilter.GaussianBlur(12)), (255, 180, 60), 0.55))
        lay.alpha_composite(_tint(mk, GOLD, 1.0))
        dl = ImageDraw.Draw(lay)
        _tracked(dl, NEXT_PILL, 540, ky + kh / 2.0 + 9, 3.0, fk, NAVY + (255,), "center")
        p1, p2 = NEXT_A, NEXT_B
        size = 54.0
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
        _glow(lay, m, (0, 0, 0), 0.5, 16)
        dl = ImageDraw.Draw(lay)
        dl.text((xs, by), p1, font=f, fill=WHITE + (255,), anchor="ls")
        dl.text((xs + f.getlength(p1), by), p2, font=f, fill=GOLD + (255,), anchor="ls")
        _blit(ov, lay, 0, oy + rise, alpha=a5)

    k4 = seg(t, T + 0.32, T + 0.60)
    if k4 > 0.001:
        fs = 24.0
        fw = _font(fs).getlength(FOOT)
        if fw > 990:
            fs = math.floor(24.0 * 990 / fw)
        m, d = _mask((W, 80))
        d.text((540, 56), FOOT, font=_font(fs), fill=255, anchor="ms")
        _blit(ov, _tint(m, WHITE, 0.5), 0, 1768 - 56, alpha=clamp(k4))


# --------------------------------------------------------------------------- pipeline
def raw_paths(src, frame):
    shot = L.shot_at(frame)[0]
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


def _load_hook(hookdir, idx, fx, strength):
    path = hook_path(hookdir, idx)
    if path is None:
        raise FileNotFoundError("missing hook frame %d in %s" % (idx, hookdir))
    img = Image.open(path).convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    if fx:
        img = apply_post(img, idx, strength=strength)
    return img


def compose_frame(frame, src, hookdir=None, fx=True):
    shot, f0, f1 = L.shot_at(frame)
    t = frame / float(FPS)
    bi = min(len(BANNERS) - 1, int(shot[1:]) - 1)

    # ---- the beat opens on the real clip ------------------------------------
    if shot in REAL_STARTS and frame < f0 + REAL_IN:
        hidx = (REAL_STARTS[shot] + (frame - f0)) % int(L.HOOK_FRAMES)
        img = _load_hook(hookdir, hidx, fx, 0.72)
        ov = img.convert("RGBA")
        _blit(ov, _scrim(), 0, 0)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, 1.0)
        draw_banner(ov, bi, t)
        _split_tag(ov, "REAL", TAG_X, TAG_Y, WHITE, 1.0)
        return ov.convert("RGB")

    # ---- S2: real-vs-3D split board ----------------------------------------
    if shot == "S2":
        ov = _board_bg().copy()
        draw_board(ov, t, frame=frame, hookdir=hookdir)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 4.05, 4.45))
        return ov.convert("RGB")

    # ---- the hook itself ----------------------------------------------------
    if frame < int(L.HOOK_FRAMES):
        img = _load_hook(hookdir, frame, fx, 0.62)
        ov = img.convert("RGBA")
        _blit(ov, _scrim(), 0, 0)
        draw_captions(ov, t)
        draw_banner(ov, 0, t)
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
            k = smoother(seg(t, 8.62, 8.94)) * (1.0 - smoother(seg(t, 10.44, 10.72)))
            draw_pill(ov, "TOO SLOW", "the wall lets go", 540, 1122, RED, seg(t, 8.62, 8.94), k, 46)
        elif shot == "S4":
            kr = smoother(seg(t, 11.02, 11.30)) * (1.0 - smoother(seg(t, 15.02, 15.24)))
            kg = smoother(seg(t, CHIME_T, CHIME_T + 0.30)) * (1.0 - smoother(seg(t, 15.02, 15.24)))
            _card(ov, 80, 838, 1000, 1086, "TOO SLOW", "19 km/h",
                  "N = 0.6 kN    \u00b7    grip 0.3 \u00d7 weight", RED, kr)
            _card(ov, 80, 1116, 1000, 1364, "FAST ENOUGH", "35 km/h",
                  "N = 1.9 kN    \u00b7    grip 1.1 \u00d7 weight", GOLD, kg, glow=kg)
        elif shot == "S5":
            draw_gauge(ov, t, smoother(seg(t, 15.60, 15.96)) * (1.0 - smoother(seg(t, 21.20, 21.52))))
        elif shot == "S6":
            k = smoother(seg(t, 22.24, 22.56)) * (1.0 - smoother(seg(t, 24.30, 24.58)))
            draw_chip(ov, "LEAN 75\u00b0", "from vertical", 540, 1146, GOLD, k, 62, glow=k)
        draw_captions(ov, t)
        draw_foot_chip(ov, t, seg(t, 2.05, 2.45) if shot == "S1" else 1.0)
        draw_banner(ov, bi, t)
        if shot == "S1":
            dk = 1.0 - seg(t, 2.0, 2.85)
            if dk > 0.01:
                _split_tag(ov, "3D", TAG_X, TAG_Y, GOLD, 1.0)
                _cut_flash(ov, TAG_X, TAG_Y, GOLD, dk)
        elif shot in REAL_STARTS and frame >= f0 + REAL_IN:
            _split_tag(ov, "3D", TAG_X, TAG_YS.get(shot, TAG_Y), GOLD, 1.0)
    else:
        draw_end_card(ov, t)
        draw_captions(ov, t)
    return ov.convert("RGB")


_SC = {}


def _scrim():
    hit = _SC.get("scrim")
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
    _SC["scrim"] = Image.fromarray(arr, "RGBA")
    return _SC["scrim"]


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

    global BEATS, EC_L1, EC_L2A, EC_L2B, FOOT
    BEATS, sc = load_beats(args.script, args.timing)
    ec = (sc.get("endCard") or "Go faster.\nThe wall holds you.").split("\n")
    EC_L1 = ec[0].strip().rstrip(".")
    EC_L1 = (sc.get("endCard") or EC_L1).split("\n")[0].strip()
    if len(ec) > 1:
        l2 = ec[1].strip()
        toks = l2.split(" ")
        cut = max(1, len(toks) - 2)
        EC_L2A = " ".join(toks[:cut]) + " "
        EC_L2B = " ".join(toks[cut:])
    FOOT = sc.get("footnote") or FOOT_FALLBACK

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
