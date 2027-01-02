"""Assemble raw Cycles frames into 1080x1920 film frames for the falling-POV short.

Overlay (screen-anchored, same family as the other studio films):
  * navy header banner (top, ~6-16 % height) with the beat label, gold key words, pop-in
  * Poppins 800 captions, white with a heavy black outline, centred at 78 % height, 2 lines max
  * white footnote chip with a gold border at ~88 % height
  * end card at the tail of S8
  * white cut flashes on the beat cuts, hard black on the last 2 frames of S1
  * wind-streak lines on the falling beats, bloom, grain, vignette, mild contrast/saturation

Usage:
    python pov/compose_frames.py --src raw --out final --script pov/cloud/script.json --timing pov/cloud/timing.json
    ... --only 30,150,300   --start 0 --end 899   --no-fx
"""
import argparse
import glob
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    os.path.join(HERE, "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "coaster", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(os.path.dirname(HERE), "launch", "assets", "fonts", "poppins-800.ttf"),
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[0])

FPS = 30
TOTAL = 900
W, H = 1080, 1920
BASE_SIZE = 69.0
END_SIZE = 78.0
MAX_WIDTH = 980.0
CAPTION_Y = 0.78 * H
RISE = 18.0
END_LEAD = 0.80
GOLD = (255, 208, 48)
WHITE = (255, 255, 255)
NAVY = (8, 24, 58)
NAVY_DEEP = (5, 14, 36)

CUTS = [(0, 90, "S1"), (90, 216, "S2"), (216, 327, "S3"), (327, 441, "S4"),
        (441, 570, "S5"), (570, 705, "S6"), (705, 810, "S7"), (810, 900, "S8")]
S1_BLACK_F = 88
CUT_FRAMES = [90, 216, 327, 441, 570, 705, 810]

BANNERS = {
    "S1": "ROOFTOP",
    "S2": "CLOUDS [~10 KM]",
    "S3": "STRATOSPHERE",
    "S4": "~100 KM\nEDGE OF [SPACE]",
    "S5": "LOW EARTH ORBIT\n[~400 KM]",
    "S6": "[STILL FALLING]\nMOVING SIDEWAYS",
    "S7": "MOON DISTANCE\n[~384,400 KM]",
    "S8": "SPEED + PATH\n[DETERMINE WHAT HAPPENS]",
}
FOOTNOTE_SHORT = "Each height is a separate imagined drop."
BANNER_Y0 = 0.060 * H
CHIP_CY = 0.884 * H
CHIP_W = 0.80 * W
CHIP_H = 62.0


# --------------------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def smoothstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / float(b - a))
    return t * t * (3.0 - 2.0 * t)


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x, k=1.70158):
    x = clamp(x)
    return 1.0 + (k + 1.0) * (x - 1.0) ** 3 + k * (x - 1.0) ** 2


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name, f0, f1
    raise ValueError(frame)


_FONTS = {}


def _font(px):
    px = max(10, int(round(px)))
    f = _FONTS.get(px)
    if f is None:
        f = ImageFont.truetype(FONT_PATH, px)
        _FONTS[px] = f
    return f


def parse_paragraphs(text):
    """Split on newlines; each paragraph is a list of words; each word a list of (text, gold)."""
    paras = []
    for raw_para in text.replace("\\n", "\n").split("\n"):
        words, cur, gold, buf = [], [], False, ""

        def flush():
            nonlocal buf
            if buf:
                cur.append((buf, gold))
                buf = ""

        for ch in raw_para:
            if ch == "[":
                flush()
                gold = True
            elif ch == "]":
                flush()
                gold = False
            elif ch == " ":
                flush()
                if cur:
                    words.append(cur)
                    cur = []
            else:
                buf += ch
        flush()
        if cur:
            words.append(cur)
        paras.append(words)
    return paras


def _word_w(font, word):
    return sum(font.getlength(t) for t, _ in word)


def _line_w(font, line, space):
    return sum(_word_w(font, w) for w in line) + space * max(0, len(line) - 1)


def layout_rich(paras, start_size, max_lines, max_width=MAX_WIDTH, min_size=26.0):
    size = float(start_size)
    while True:
        font = _font(size)
        space = font.getlength(" ")
        lines = []
        for words in paras:
            line, lw = [], 0.0
            for w in words:
                ww = _word_w(font, w)
                if line and lw + space + ww > max_width:
                    lines.append(line)
                    line, lw = [w], ww
                else:
                    lw = ww if not line else lw + space + ww
                    line.append(w)
            if line:
                lines.append(line)
        widest = max([_line_w(font, l, space) for l in lines] or [0.0])
        if (len(lines) <= max_lines and widest <= max_width) or size <= min_size:
            return size, lines
        size -= 2.0


_BAND = {}


def text_band(text, size_hint, max_lines=2, y_centre=CAPTION_Y, outline_k=0.17,
              shadow_alpha=0.45, shadow_off=0.06, line_h=1.14, max_width=MAX_WIDTH):
    """Full-width RGBA strip with rich text centred at (W/2, y_centre). Returns (layer, y0, anchor)."""
    key = (text, round(size_hint, 1), max_lines, round(y_centre, 1), outline_k, shadow_alpha,
           shadow_off, line_h, round(max_width, 0))
    hit = _BAND.get(key)
    if hit is not None:
        return hit
    paras = parse_paragraphs(text)
    size, lines = layout_rich(paras, size_hint, max_lines, max_width=max_width)
    font = _font(size)
    space = font.getlength(" ")
    ascent, descent = font.getmetrics()
    lh = size * line_h
    n = len(lines)
    ycs = [y_centre - n * lh / 2.0 + lh / 2.0 + i * lh for i in range(n)]
    pad = int(round(size * 0.95))
    y0 = max(0, int(math.floor(y_centre - n * lh / 2.0 - pad)))
    y1 = min(H, int(math.ceil(y_centre + n * lh / 2.0 + pad)))
    bh = max(1, y1 - y0)
    sw = max(1, int(round(size * outline_k / 2.0)))
    placed = []
    for line, yc in zip(lines, ycs):
        total = _line_w(font, line, space)
        x = W / 2.0 - total / 2.0
        base = yc + (ascent - descent) / 2.0 - y0
        for w in line:
            placed.append((x, base, w))
            x += _word_w(font, w) + space
    sh = Image.new("L", (W, bh), 0)
    sd = ImageDraw.Draw(sh)
    soff = size * shadow_off
    for x, base, w in placed:
        xx = x
        for txt, _g in w:
            sd.text((xx, base + soff), txt, font=font, fill=255, anchor="ls", stroke_width=sw, stroke_fill=255)
            xx += font.getlength(txt)
    sh = sh.filter(ImageFilter.GaussianBlur(size * 0.09))
    layer = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
    layer.putalpha(sh.point(lambda v: int(round(v * shadow_alpha))))
    d = ImageDraw.Draw(layer)
    for x, base, w in placed:
        xx = x
        for txt, _g in w:
            d.text((xx, base), txt, font=font, fill=(0, 0, 0, 255), anchor="ls",
                   stroke_width=sw, stroke_fill=(0, 0, 0, 235))
            xx += font.getlength(txt)
    for x, base, w in placed:
        xx = x
        for txt, g in w:
            d.text((xx, base), txt, font=font, fill=(GOLD if g else WHITE) + (255,), anchor="ls")
            xx += font.getlength(txt)
    out = (layer, y0, y_centre, size, lines)
    if len(_BAND) > 40:
        _BAND.clear()
    _BAND[key] = out
    return out


def _paste(out, layer, y0, anchor_y, alpha=1.0, scale=1.0, dy=0.0):
    if alpha <= 0.002:
        return out
    if alpha < 0.999:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v, a=alpha: int(round(v * a))))
    if abs(scale - 1.0) > 1e-3:
        sw_ = max(1, int(round(layer.width * scale)))
        sh_ = max(1, int(round(layer.height * scale)))
        big = layer.resize((sw_, sh_), Image.LANCZOS)
        cy_local = (anchor_y - y0) * scale
        out.paste(big, (int(round(W / 2.0 - sw_ / 2.0)), int(round(anchor_y - cy_local))), big)
    else:
        out.paste(layer, (0, int(round(y0 + dy))), layer)
    return out


# --------------------------------------------------------------------------- banner
def _banner_layer(label, size_hint, max_lines=2, pop=1.0):
    """Navy rounded banner with the rich label, centred horizontally, top at BANNER_Y0.
    Returns (layer, x0, y0).  pop = 0..1 scales the banner about its centre."""
    paras = parse_paragraphs(label)
    size, lines = layout_rich(paras, size_hint, max_lines, max_width=W * 0.80, min_size=40.0)
    font = _font(size)
    space = font.getlength(" ")
    ascent, descent = font.getmetrics()
    lh = size * 1.10
    text_w = max(_line_w(font, l, space) for l in lines)
    pad_x, pad_y = 46.0, 30.0
    bw = min(W - 40, text_w + 2 * pad_x)
    bh = len(lines) * lh + 2 * pad_y
    layer = Image.new("RGBA", (int(bw), int(bh)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rad = min(34, bh / 2.0 - 1)
    # soft drop shadow
    sh = Image.new("RGBA", (int(bw) + 40, int(bh) + 40), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((20, 24, 20 + bw, 24 + bh), rad, fill=(0, 0, 0, 120))
    sh = sh.filter(ImageFilter.GaussianBlur(9))
    base = Image.new("RGBA", sh.size, (0, 0, 0, 0))
    base.paste(sh, (0, 0))
    d2 = ImageDraw.Draw(base)
    d2.rounded_rectangle((20, 20, 20 + bw, 20 + bh), rad, fill=NAVY + (238,), outline=GOLD + (210,), width=4)
    for i, line in enumerate(lines):
        lw = _line_w(font, line, space)
        x = 20 + (bw - lw) / 2.0
        yc = 20 + pad_y + lh * (i + 0.5)
        base_y = yc + (ascent - descent) / 2.0
        for w in line:
            xx = x
            for txt, g in w:
                d2.text((xx + 2, base_y + 3), txt, font=font, fill=(0, 0, 0, 150), anchor="ls")
                d2.text((xx, base_y), txt, font=font, fill=(GOLD if g else WHITE) + (255,), anchor="ls")
                xx += font.getlength(txt)
            x += _word_w(font, w) + space
    full = base
    if abs(pop - 1.0) > 1e-3:
        full = base.resize((max(1, int(base.width * pop)), max(1, int(base.height * pop))), Image.LANCZOS)
    x0 = int(round((W - full.width) / 2.0))
    y0 = int(round(BANNER_Y0 + (bh + 40) / 2.0 * (1.0 - pop)))
    return full, x0, y0


def apply_banner(img, frame, shot, f0, alpha=1.0):
    label = BANNERS.get(shot)
    if not label:
        return
    if shot == "S8":
        alpha *= 1.0 - smoothstep(870, 880, frame)
    if alpha <= 0.01:
        return
    two = "\n" in label
    size_hint = 62.0 if two else 78.0
    pop = ease_out_back((frame - f0 + 1) / 7.0, 1.4)
    layer, x0, y0 = _banner_layer(label, size_hint, 2, pop=0.72 + 0.28 * pop)
    if alpha < 0.999:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v, a=alpha: int(round(v * a))))
    img.paste(layer, (x0, y0), layer)


def apply_chip(img, alpha=1.0):
    if alpha <= 0.01:
        return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, x1 = W / 2 - CHIP_W / 2, W / 2 + CHIP_W / 2
    y0, y1 = CHIP_CY - CHIP_H / 2, CHIP_CY + CHIP_H / 2
    d.rounded_rectangle((x0, y0, x1, y1), CHIP_H / 2, fill=(248, 249, 252, 242), outline=GOLD + (255,), width=5)
    size = 30.0
    text = FOOTNOTE_SHORT
    while size > 18 and _font(size).getlength(text) > CHIP_W - 70:
        size -= 1.0
    f = _font(size)
    asc, desc = f.getmetrics()
    d.text((W / 2, CHIP_CY + (asc - desc) / 2 - 3), text, font=f, fill=NAVY + (255,), anchor="ms")
    if alpha < 0.999:
        layer.putalpha(layer.getchannel("A").point(lambda v, a=alpha: int(round(v * a))))
    img.paste(layer, (0, 0), layer)


# --------------------------------------------------------------------------- captions
class Captions:
    def __init__(self, script_path, timing_path=None):
        with open(script_path, "r", encoding="utf-8") as fh:
            self.script = json.load(fh)
        self.timing = None
        if timing_path and os.path.exists(timing_path):
            try:
                with open(timing_path, "r", encoding="utf-8") as fh:
                    self.timing = json.load(fh)
            except (OSError, ValueError):
                self.timing = None
        self.duration = float(self.script.get("duration", 30.0))
        self.end_start = self.duration - END_LEAD
        self.beats = sorted(self.script["beats"], key=lambda b: b["start"])
        self.end_text = self.script.get("endCard", "Speed + path decide where you go.")

    def state(self, t):
        if t >= self.end_start - 1e-9:
            # the end card lockup draws the statement itself; no caption under it (no ghost text)
            return {"text": "", "rise": 0.0, "end": True}
        idx = 0
        for i, b in enumerate(self.beats):
            if b["start"] <= t < b["end"]:
                idx = i
                break
        else:
            if t >= self.beats[-1]["start"]:
                idx = len(self.beats) - 1
        beat = self.beats[idx]
        caps = beat.get("captions") or [beat.get("say", "")]
        wins = beat.get("capAt")
        if not wins and self.timing is not None:
            try:
                wins = self.timing["beats"][idx].get("captions")
            except (KeyError, IndexError, TypeError):
                wins = None
        if not wins or len(wins) != len(caps):
            wins = None
        if wins:
            k = 0
            for j, w in enumerate(wins):
                if t >= float(w[0]) - 1e-6:
                    k = j
            cap_start = float(wins[k][0])
            if idx == 0 and k == 0:
                cap_start = 0.0
        else:
            share = (beat["end"] - beat["start"]) / max(1, len(caps))
            k = min(len(caps) - 1, max(0, int((t - beat["start"]) / share)))
            cap_start = beat["start"] + k * share
        rise = (1.0 - ease_out((t - cap_start) / 0.2)) * RISE
        return {"text": caps[k], "rise": rise, "end": False}

    def apply(self, img, t):
        st = self.state(t)
        if not st["text"]:
            return
        hint = END_SIZE if st["end"] else BASE_SIZE
        layer, y0, ay, _size, _lines = text_band(st["text"], hint, 2, CAPTION_Y)
        _paste(img, layer, y0, ay, dy=st["rise"], alpha=0.0 if False else 1.0)


def apply_end_card(img, t, cap):
    """Dim the frame and draw the end card lockup (big two-line statement + channel tag)."""
    k = smoothstep(cap.end_start, cap.end_start + 0.28, t)
    if k <= 0.001:
        return
    a = 0.62 * k
    nav = Image.new("RGBA", (W, H), NAVY_DEEP + (int(255 * a),))
    img.alpha_composite(nav) if img.mode == "RGBA" else img.paste(nav, (0, 0), nav)
    e = ease_out((t - cap.end_start) / 0.32)
    layer, y0, ay, _s, _l = text_band(cap.end_text, END_SIZE, 2, 0.47 * H)
    _paste(img, layer, y0, ay, alpha=min(1.0, 0.15 + 0.85 * e), dy=(1.0 - e) * 26.0)
    # channel tag under the statement
    tag_layer = Image.new("RGBA", (W, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(tag_layer)
    f = _font(34)
    tag = "HOW IT ACTUALLY WORKS"
    tw = sum(f.getlength(c) for c in tag) + 6 * len(tag)
    x = W / 2 - tw / 2
    for ch in tag:
        d.text((x + 3, 84), ch, font=f, fill=(0, 0, 0, 160), anchor="ls")
        d.text((x, 80), ch, font=f, fill=GOLD + (255,), anchor="ls")
        x += f.getlength(ch) + 6
    d.rounded_rectangle((W / 2 - 60, 112, W / 2 + 60, 118), 3, fill=GOLD + (255,))
    alpha = min(1.0, 0.2 + 0.8 * e)
    tag_layer.putalpha(tag_layer.getchannel("A").point(lambda v: int(round(v * alpha))))
    img.paste(tag_layer, (0, int(0.565 * H)), tag_layer)


# --------------------------------------------------------------------------- fx
def wind_speed(frame, shot, f0, f1):
    if shot == "S1":
        return smoothstep(56, 76, frame) * 0.9
    if shot == "S2":
        return 0.45 + 0.55 * (frame - f0) / float(f1 - f0)
    if shot == "S3":
        return 0.62
    if shot == "S4":
        return 0.92 - 0.42 * (frame - f0) / float(f1 - f0)
    if shot == "S5":
        return 0.34 - 0.20 * (frame - f0) / float(f1 - f0)
    if shot == "S6":
        return 0.14 * (1.0 - (frame - f0) / float(f1 - f0))
    return 0.0


def apply_wind(img, frame, shot, f0, f1):
    speed = wind_speed(frame, shot, f0, f1)
    if speed <= 0.02:
        return
    rng = np.random.default_rng(1000 + frame * 7919)
    sw, sh = W // 2, H // 2
    layer = Image.new("L", (sw, sh), 0)
    d = ImageDraw.Draw(layer)
    cx, cy = 0.5 * sw, 0.42 * sh
    n = int(20 + 14 * speed)
    for _ in range(n):
        a = rng.random() * 2.0 * math.pi
        r0 = (0.16 + 0.55 * rng.random()) * sh
        ln = (0.10 + 0.30 * rng.random()) * (0.6 + 0.8 * speed) * sh
        v = int(40 + 150 * rng.random() * speed)
        wdt = 1 if rng.random() < 0.65 else 2
        x0, y0 = cx + math.cos(a) * r0, cy + math.sin(a) * r0
        x1, y1 = cx + math.cos(a) * (r0 + ln), cy + math.sin(a) * (r0 + ln)
        d.line((x0, y0, x1, y1), fill=v, width=wdt)
    layer = layer.filter(ImageFilter.GaussianBlur(1.3)).resize((W, H), Image.BILINEAR)
    arr = np.asarray(img).astype(np.float32)
    m = np.asarray(layer).astype(np.float32)[..., None] / 255.0
    arr = arr + (255.0 - arr) * m * 0.55
    img.paste(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)))


def apply_cut_flash(img, frame):
    for c in CUT_FRAMES:
        d = frame - c
        if d in (0, 1):
            a = (0.80, 0.30)[d]
            white = Image.new("RGB", (W, H), (255, 255, 255))
            img.paste(Image.blend(img, white, a))
            return


def apply_post(img, frame):
    """Bloom, contrast/saturation, vignette, grain (numpy, seeded by frame)."""
    arr = np.asarray(img).astype(np.float32)
    # bloom: soft glow from bright pixels
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    s = np.asarray(small).astype(np.float32)
    lum = s.max(axis=2, keepdims=True)
    glow = np.clip((lum - 176.0) / 79.0, 0.0, 1.0) * s
    g_img = Image.fromarray(np.clip(glow, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9))
    g_img = g_img.resize((W, H), Image.BILINEAR)
    g = np.asarray(g_img).astype(np.float32)
    arr = 255.0 - (255.0 - arr) * (255.0 - g * 0.55) / 255.0
    # contrast + saturation
    arr = (arr - 128.0) * 1.05 + 128.0
    l = arr.mean(axis=2, keepdims=True)
    arr = l + (arr - l) * 1.08
    # vignette
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rx = (xx - W / 2) / (W / 2)
    ry = (yy - H / 2) / (H / 2)
    r = np.sqrt(rx * rx + ry * ry) / 1.4142
    vig = 1.0 - 0.34 * np.clip((r - 0.35) / 0.65, 0.0, 1.0) ** 1.6
    arr = arr * vig[..., None]
    # grain
    rng = np.random.default_rng(frame * 131 + 7)
    noise = rng.normal(0.0, 3.2, size=(H, W, 1)).astype(np.float32)
    arr = arr + noise
    img.paste(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)))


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


def compose_frame(frame, src, caps, fx=True):
    shot, f0, f1 = shot_at(frame)
    t = frame / float(FPS)
    path = raw_paths(src, frame)
    if path is None:
        raise FileNotFoundError("missing raw frame %d in %s" % (frame, src))
    img = Image.open(path).convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)

    if shot == "S1" and frame >= S1_BLACK_F:
        return Image.new("RGB", (W, H), (0, 0, 0))

    if fx:
        apply_wind(img, frame, shot, f0, f1)
        apply_cut_flash(img, frame)
        apply_post(img, frame)

    # overlay
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ov.paste(img, (0, 0))
    end_k = smoothstep(caps.end_start, caps.end_start + 0.28, t)
    apply_banner(ov, frame, shot, f0, alpha=1.0 - smoothstep(caps.end_start - 0.05, caps.end_start + 0.1, t))
    chip_a = 1.0 - smoothstep(caps.end_start - 0.05, caps.end_start + 0.1, t)
    apply_chip(ov, alpha=chip_a)
    caps.apply(ov, t)
    apply_end_card(ov, t, caps)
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

    os.makedirs(args.out, exist_ok=True)
    caps = Captions(args.script, args.timing)
    if args.only:
        frames = [int(x) for x in args.only.replace(" ", "").split(",") if x]
    else:
        frames = list(range(args.start, args.end + 1))
    done = 0
    for f in frames:
        outp = os.path.join(args.out, "frame_%05d.jpg" % f)
        if args.skip_existing and os.path.exists(outp):
            continue
        img = compose_frame(f, args.src, caps, fx=not args.no_fx)
        img.save(outp, quality=args.quality, subsampling=1)
        done += 1
        if done % 50 == 0:
            print("composed %d/%d (frame %d)" % (done, len(frames), f), flush=True)
    print("COMPOSE DONE %d frame(s) -> %s" % (done, args.out), flush=True)


if __name__ == "__main__":
    main()