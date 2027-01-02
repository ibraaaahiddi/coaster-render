"""Assemble raw Cycles stills into 1080x1920 film frames for film #3, the roller-coaster
launch short ("No Engine. No Brakes Needed?" - how-roller-coasters-launch).

Look (master-profile "quiet" overlay, same family as brakes/compose_frames.py):
  * Poppins ExtraBold captions, white fill, black outline, soft shadow, centred at 78 % height,
    max width 972 px, base 66 px / end card 69 px, 18 px rise over 0.2 s on every swap.
  * "[words]" inside a caption / stamp are drawn in gold (#ffd21a) instead of white.
  * Caption timing comes from the script JSON capAt windows (timing.json as fallback).
  * Extras for this film: the POWER ON / POWER OFF chip (top-left), the 0-80 km/h launch HUD
    (S5) and 80-20 km/h drag HUD (S9), the S1 / S6 / S8 / S10 stamps, the S2 title, the S2
    record-scratch glitch, the soft top scrims and the small "Final stop uses other brakes." note.
  * The end card (script endCard) replaces the last caption cue from DURATION - END_LEAD.

Raw stills (written by launch/build_scene.py / launch/render_frames.py):
    f0000_S1.png ... f0794_S11.png

Output: <out>/frame_%05d.jpg (30 fps, frame 0 = t 0.0 s)

Usage (system Python with Pillow):
    C:\\Python315\\python.exe launch\\compose_frames.py --src launch\\render\\raw --out launch\\render\\final
    ... --only 12,250,320,690 --script public\\film\\scripts\\how-roller-coasters-launch.json
"""
import argparse
import glob
import json
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
FONT_CANDIDATES = [
    os.path.join(HERE, "assets", "fonts", "poppins-800.ttf"),
    os.path.join(PROJ, "brakes", "assets", "fonts", "poppins-800.ttf"),
    os.path.join(PROJ, "stapler", "assets", "fonts", "poppins-800.ttf"),
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[1])
SCRIPT_PATH = os.path.join(PROJ, "public", "film", "scripts", "how-roller-coasters-launch.json")
TIMING_PATH = os.path.join(os.path.expanduser("~"), ".cache", "freecode-studio", "audio",
                           "how-roller-coasters-launch", "timing.json")

FPS = 30
TOTAL = 795
W, H = 1080, 1920
D = W / 720.0               # design (720x1280) -> output (1080x1920)
BASE_SIZE = 66.0            # captions
END_SIZE = 69.0             # end card
MAX_WIDTH = 972.0
CAPTION_Y = 0.78 * H        # 1497.6 px
RISE = 18.0
END_LEAD = 0.74             # end card starts at 26.50 - 0.74 = 25.76 s
GOLD = (255, 210, 26)
WHITE = (255, 255, 255)

CUTS = [
    (0, 29, "S1"), (29, 125, "S2"), (125, 209, "S3"), (209, 284, "S4"),
    (284, 386, "S5"), (386, 461, "S6"), (461, 500, "S7"), (500, 575, "S8"),
    (575, 648, "S9"), (648, 728, "S10"), (728, 795, "S11"),
]
CUT_F = 466                 # S7 power cut (POWER ON -> POWER OFF)
HUD_LOCK_F = 371            # S5 HUD locks on 80 km/h
HUD_S5 = (284, 386)
HUD_S9 = (575, 648)
CHIP_F0, CHIP_F1 = 125, 728

# stamps: (start, end, text, size_px, centre_y_px, style)
STAMPS = [
    (0, 29, "NO [ENGINE].", 116.0, 0.270 * H, "slam"),
    (34, 125, "HOW IT STARTS\u2026\nAND HOW IT STOPS", 74.0, 0.138 * H, "fade"),
    (386, 461, "THE MOTOR IS\nTHE [TRACK].", 94.0, 0.200 * H, "slam"),
    (500, 575, "NO ELECTRICITY.\nSTILL [SLOWING].", 82.0, 0.200 * H, "rise"),
    (648, 728, "LAUNCH NEEDS [POWER].\nTHE BRAKE [DOESN'T].", 84.0, 0.175 * H, "slam"),
]
NOTE = (648, 795, "Final stop uses other brakes.", 34.0, 0.868 * H)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def smoothstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / float(b - a))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / float(b - a))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def hud_kmh(frame):
    """Mirror of launch/l_common.hud_kmh: 0..80 during S5 (locks at HUD_LOCK_F), 80..20 S9."""
    if HUD_S5[0] <= frame < HUD_S5[1]:
        k = clamp((frame - HUD_S5[0]) / float(HUD_LOCK_F - HUD_S5[0]))
        return 80.0 * (k ** 1.15)
    if HUD_S9[0] <= frame < HUD_S9[1]:
        u = (frame - HUD_S9[0]) / float(HUD_S9[1] - HUD_S9[0])
        return 80.0 - 60.0 * smootherstep(0.02, 0.94, u)
    return None


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name
    return CUTS[-1][2]


def raw_paths(src, frame):
    shot = shot_at(frame)
    for ext in ("png", "jpg", "jpeg"):
        p = os.path.join(src, "f%04d_%s.%s" % (frame, shot, ext))
        if os.path.exists(p):
            return [p]
    hits = []
    for ext in ("png", "jpg", "jpeg"):
        hits += glob.glob(os.path.join(src, "f%04d_*.%s" % (frame, ext)))
    return sorted(hits)[:1]


def load_raw(src, frame):
    paths = raw_paths(src, frame)
    if not paths:
        return None
    img = Image.open(paths[0]).convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    return img


_FONTS = {}


def _font(px):
    px = max(10, int(round(px)))
    f = _FONTS.get(px)
    if f is None:
        f = ImageFont.truetype(FONT_PATH, px)
        _FONTS[px] = f
    return f


# ---------------------------------------------------------------------------
# rich text: "an [empty gap]." -> words of (text, gold) segments
# ---------------------------------------------------------------------------
def parse_paragraphs(text):
    """Split on newlines; each paragraph is a list of words, each word a list of
    (segment_text, is_gold) runs.  "[" ... "]" toggles gold."""
    paras = []
    for raw_para in text.replace("\\n", "\n").split("\n"):
        words, cur, gold, buf = [], [], False, ""

        def flush_buf():
            nonlocal buf
            if buf:
                cur.append((buf, gold))
                buf = ""

        for ch in raw_para:
            if ch == "[":
                flush_buf()
                gold = True
            elif ch == "]":
                flush_buf()
                gold = False
            elif ch == " ":
                flush_buf()
                if cur:
                    words.append(cur)
                    cur = []
            else:
                buf += ch
        flush_buf()
        if cur:
            words.append(cur)
        paras.append(words)
    return paras


def _word_width(font, word):
    return sum(font.getlength(t) for t, _ in word)


def _line_width(font, line, space):
    return sum(_word_width(font, w) for w in line) + space * max(0, len(line) - 1)


def layout_rich(paras, start_size, max_lines, min_size=30.0):
    """Shrink from start_size (step 3 px) until every paragraph fits max_lines total and
    no line exceeds MAX_WIDTH. Returns (size, lines) where lines is a list of word lists."""
    size = float(start_size)
    lines = []
    while True:
        font = _font(size)
        space = font.getlength(" ")
        lines = []
        for words in paras:
            line, lw = [], 0.0
            for w in words:
                ww = _word_width(font, w)
                if line and lw + space + ww > MAX_WIDTH:
                    lines.append(line)
                    line, lw = [w], ww
                else:
                    lw = ww if not line else lw + space + ww
                    line.append(w)
            if line:
                lines.append(line)
        widest = max([_line_width(font, l, space) for l in lines] or [0.0])
        if (len(lines) <= max_lines and widest <= MAX_WIDTH) or size <= min_size:
            return size, lines
        size -= 3.0


_BAND_CACHE = {}


def text_band(text, size_hint, max_lines=2, y_centre=CAPTION_Y, outline_k=0.19,
              shadow_alpha=0.42, shadow_off=0.06, line_h=1.16):
    """Full-width RGBA band (strip) with the rich text centred at (W/2, y_centre).
    Returns (layer, y0, anchor_y).  Heavy black outline + soft blurred shadow, gold runs
    for [bracketed] words.  Cached by arguments."""
    key = (text, round(size_hint, 2), max_lines, round(y_centre, 2), outline_k, shadow_alpha, shadow_off, line_h)
    hit = _BAND_CACHE.get(key)
    if hit is not None:
        return hit
    paras = parse_paragraphs(text)
    size, lines = layout_rich(paras, size_hint, max_lines)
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

    # place every word: (x, baseline_local, word)
    placed = []
    for line, yc in zip(lines, ycs):
        total = _line_width(font, line, space)
        x = W / 2.0 - total / 2.0
        base = yc + (ascent - descent) / 2.0 - y0
        for w in line:
            placed.append((x, base, w))
            x += _word_width(font, w) + space

    # soft shadow
    sh = Image.new("L", (W, bh), 0)
    sd = ImageDraw.Draw(sh)
    soff = size * shadow_off
    for x, base, w in placed:
        xx = x
        for txt, _g in w:
            sd.text((xx, base + soff), txt, font=font, fill=255, anchor="ls",
                    stroke_width=sw, stroke_fill=255)
            xx += font.getlength(txt)
    sh = sh.filter(ImageFilter.GaussianBlur(size * 0.16 / 2.0))
    layer = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
    layer.putalpha(sh.point(lambda v: int(round(v * shadow_alpha))))
    d = ImageDraw.Draw(layer)
    # outline pass (all segments), then fill pass so fills stay clean across runs
    for x, base, w in placed:
        xx = x
        for txt, _g in w:
            d.text((xx, base), txt, font=font, fill=(0, 0, 0, 255), anchor="ls",
                   stroke_width=sw, stroke_fill=(0, 0, 0, 240))
            xx += font.getlength(txt)
    for x, base, w in placed:
        xx = x
        for txt, g in w:
            col = GOLD if g else WHITE
            d.text((xx, base), txt, font=font, fill=col + (255,), anchor="ls")
            xx += font.getlength(txt)
    out = (layer, y0, y_centre)
    if len(_BAND_CACHE) > 24:
        _BAND_CACHE.clear()
    _BAND_CACHE[key] = out
    return out


def _paste(out, layer, y0, anchor_y, alpha=1.0, scale=1.0, dx=0.0, dy=0.0):
    """Paste a full-width band layer; optional alpha, scale about (W/2, anchor_y), offset."""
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
        px = int(round(W / 2.0 - sw_ / 2.0 + dx))
        py = int(round(anchor_y + dy - cy_local))
        out.paste(big, (px, py), big)
    else:
        out.paste(layer, (int(round(dx)), int(round(y0 + dy))), layer)
    return out


# ---------------------------------------------------------------------------
# captions + end card
# ---------------------------------------------------------------------------
class Captions:
    def __init__(self, script_path=SCRIPT_PATH, timing_path=TIMING_PATH):
        with open(script_path, "r", encoding="utf-8") as fh:
            self.script = json.load(fh)
        self.timing = None
        try:
            with open(timing_path, "r", encoding="utf-8") as fh:
                self.timing = json.load(fh)
        except (OSError, ValueError):
            pass
        self.duration = float(self.script.get("duration") or (self.timing or {}).get("duration", 26.5))
        self.end_start = self.duration - END_LEAD
        self.beats = sorted(self.script["beats"], key=lambda b: b["start"])
        self.end_text = self.script.get("endCard", "Now you know.")

    def state(self, t):
        """Caption state at time t (seconds): dict(text, rise, end, idx, k) or None."""
        if t >= self.end_start - 1e-9:
            e = ease_out((t - self.end_start) / 0.3)
            return {"text": self.end_text, "rise": (1.0 - e) * RISE, "end": True, "idx": len(self.beats) - 1, "k": 9}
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
            wins = []
        if wins:
            k = 0
            for j, w in enumerate(wins):
                if t >= float(w[0]) - 1e-6:
                    k = j
            cap_start = float(wins[k][0])
            if idx == 0 and k == 0:
                cap_start = 0.0          # hook caption is on screen at t = 0.0
        else:
            share = (beat["end"] - beat["start"]) / max(1, len(caps))
            k = min(len(caps) - 1, max(0, int((t - beat["start"]) / share)))
            cap_start = beat["start"] + k * share
        local = t - cap_start
        rise = (1.0 - ease_out(local / 0.2)) * RISE
        return {"text": caps[k], "rise": rise, "end": False, "idx": idx, "k": k}

    def apply(self, img, t):
        st = self.state(t)
        if st is None or not st["text"]:
            return img
        hint = END_SIZE if st["end"] else BASE_SIZE
        layer, y0, ay = text_band(st["text"], hint, 2, CAPTION_Y)
        return _paste(img, layer, y0, ay, dy=st["rise"])


# ---------------------------------------------------------------------------
# overlays (glitch, scrims, stage, stamps, note, HUD, chip)
# ---------------------------------------------------------------------------
def _top_scrim_layer(alpha, extent, solid=0.0):
    col = Image.new("L", (1, H), 0)
    px = col.load()
    for y in range(H):
        yn = (y + 0.5) / float(H)
        if yn >= extent:
            v = 0.0
        elif yn <= solid:
            v = alpha
        else:
            v = alpha * (1.0 - smoothstep(solid, extent, yn))
        px[0, y] = int(round(255.0 * v))
    mask = col.resize((W, H), Image.BILINEAR)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    base = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    return Image.composite(base, layer, mask)


def _draw_tracked(d, x, y, text, font, tracking, fill, stroke_width=0, stroke_fill=None):
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill, anchor="ls", stroke_width=stroke_width,
               stroke_fill=stroke_fill)
        x += font.getlength(ch) + tracking
    return x


def _tracked_width(text, font, tracking):
    return sum(font.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


HUD_Y0 = 188
HUD_H = 330


class Overlays:
    def __init__(self):
        self._scrims = {}
        self._chips = {}
        self._end_fade = None

    # ---- static layers -----------------------------------------------------
    def scrim(self, alpha, extent, solid=0.0):
        key = (round(alpha, 3), round(extent, 3), round(solid, 3))
        hit = self._scrims.get(key)
        if hit is None:
            hit = _top_scrim_layer(alpha, extent, solid)
            self._scrims[key] = hit
        return hit

    def chip(self, on):
        hit = self._chips.get(on)
        if hit is not None:
            return hit
        strip_y0, strip_h = 26, 124
        text = "POWER ON" if on else "POWER OFF"
        col = (96, 232, 128, 255) if on else (255, 86, 72, 255)
        font = _font(31)
        tracking = 2.0
        tw = _tracked_width(text, font, tracking)
        x0, yl, h = 40, 12, 62
        w = int(round(30 + 18 + 14 + tw + 28))
        layer = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle((x0, yl, x0 + w, yl + h), radius=20, fill=(8, 10, 14, 165),
                            outline=(255, 255, 255, 52), width=2)
        cx, cy = x0 + 32, yl + h / 2.0
        d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=col)
        _draw_tracked(d, cx + 9 + 14, cy + 11.0, text, font, tracking, (255, 255, 255, 242))
        hit = (layer, strip_y0)
        self._chips[on] = hit
        return hit

    # ---- glitch (S2 record scratch, ~5 frames from f29) --------------------
    def glitch(self, img, frame):
        idx = frame - 29
        if idx < 0 or idx > 4:
            return img
        k = [1.0, 0.82, 0.62, 0.42, 0.22][idx]
        rnd = random.Random(4200 + frame)
        out = img.copy()
        # horizontal band shear / torn bands
        y = 0
        while y < H:
            bh = min(H - y, rnd.randint(int(24 + 36 * k), int(96 + 150 * k)))
            roll = rnd.random()
            if roll < 0.60:
                dx = int(rnd.uniform(-1.0, 1.0) * (70 + 190 * k))
                src_y = y if roll < 0.44 else min(H - bh, max(0, y + rnd.randint(-260, 260)))
                if dx:
                    band = img.crop((0, src_y, W, src_y + bh))
                    out.paste(band, (dx, y))
                    if dx > 0:
                        out.paste(img.crop((W - dx, src_y, W, src_y + bh)), (0, y))
                    else:
                        out.paste(img.crop((0, src_y, -dx, src_y + bh)), (W + dx, y))
            y += bh
        dr = ImageDraw.Draw(out, "RGBA")
        # white streaks
        for _ in range(int(3 + 5 * k)):
            sy = rnd.randint(0, H - 12)
            sh = rnd.randint(2, int(4 + 10 * k))
            x0 = rnd.randint(0, int(W * 0.72))
            x1 = min(W, x0 + rnd.randint(80, int(180 + 640 * k)))
            dr.rectangle((x0, sy, x1, sy + sh), fill=(255, 255, 255, int(150 + 95 * k)))
        # dark torn bands
        for _ in range(int(1 + 2 * k)):
            sy = rnd.randint(0, H - 60)
            sh = rnd.randint(6, int(14 + 34 * k))
            dr.rectangle((0, sy, W, sy + sh), fill=(6, 7, 10, int(90 + 120 * k)))
        # a couple of thin cyan / red scan tears
        for col, _n in (((120, 235, 255), 2), ((255, 90, 80), 1)):
            sy = rnd.randint(0, H - 8)
            dr.rectangle((0, sy, W, sy + rnd.randint(2, 5)), fill=col + (int(70 + 90 * k),))
        # exposure kick on the hit frames
        if idx == 0:
            out = Image.blend(out, Image.new("RGB", (W, H), (255, 255, 255)), 0.16)
        elif idx == 1:
            out = Image.blend(out, Image.new("RGB", (W, H), (0, 0, 0)), 0.14)
        return out

    # ---- HUD ---------------------------------------------------------------
    def hud(self, img, frame):
        kmh = hud_kmh(frame)
        if kmh is None:
            return img
        mph = kmh * 0.621371
        num = "%d" % int(round(kmh))
        strip_y0, strip_h = HUD_Y0, HUD_H
        layer = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        fn = _font(150)
        fu = _font(40)
        fm = _font(44)
        an, dn = fn.getmetrics()
        y_num = 300
        base_n = (y_num - strip_y0) + (an - dn) / 2.0
        wn = fn.getlength(num)
        track = 2.0
        wk = _tracked_width("KM/H", fu, track)
        gap = 14.0
        total = wn + gap + wk
        xn = W / 2.0 - total / 2.0 + wn
        # speed bar (above the stroke pass so text stays crisp)
        frac = clamp(kmh / 80.0)
        bar_x0, bar_x1 = W / 2.0 - 190, W / 2.0 + 190
        by = (y_num + 160) - strip_y0
        d.rounded_rectangle((bar_x0, by - 7, bar_x1, by + 7), radius=7, fill=(8, 10, 14, 165),
                            outline=(0, 0, 0, 170), width=2)
        if frac > 0.0:
            fx1 = bar_x0 + max(8.0, (bar_x1 - bar_x0 - 4.0) * frac) + 2.0
            d.rounded_rectangle((bar_x0 + 2, by - 5, min(bar_x1 - 2, fx1), by + 5), radius=5,
                                fill=GOLD + (255,))
        # number
        d.text((xn, base_n), num, font=fn, fill=(0, 0, 0, 255), anchor="rs", stroke_width=10,
               stroke_fill=(0, 0, 0, 235))
        d.text((xn, base_n), num, font=fn, fill=(255, 255, 255, 255), anchor="rs")
        # KM/H gold, baseline-aligned to the number
        _draw_tracked(d, xn + gap, base_n - 8, "KM/H", fu, track, GOLD + (255,), stroke_width=5,
                      stroke_fill=(0, 0, 0, 235))
        # MPH line beneath
        am, dm = fm.getmetrics()
        base_m = (y_num + 112 - strip_y0) + (am - dm) / 2.0
        mtxt = "%d MPH" % int(round(mph))
        d.text((W / 2.0, base_m), mtxt, font=fm, fill=(0, 0, 0, 255), anchor="ms", stroke_width=6,
               stroke_fill=(0, 0, 0, 235))
        d.text((W / 2.0, base_m), mtxt, font=fm, fill=(255, 255, 255, 250), anchor="ms")
        # lock pop on 80 km/h
        scale = 1.0
        if HUD_S5[0] <= frame < HUD_S5[1] and frame >= HUD_LOCK_F:
            scale = 1.0 + 0.10 * (1.0 - ease_out((frame - HUD_LOCK_F) / 5.0))
        if abs(scale - 1.0) > 1e-3:
            sw_ = int(round(W * scale))
            sh_ = int(round(strip_h * scale))
            big = layer.resize((sw_, sh_), Image.LANCZOS)
            cy_local = (y_num - strip_y0) * scale
            img.paste(big, (int(round(W / 2.0 - sw_ / 2.0)), int(round(y_num - cy_local))), big)
        else:
            img.paste(layer, (0, strip_y0), layer)
        return img

    # ---- main --------------------------------------------------------------
    def apply(self, img, frame):
        # 1) glitch on the S2 hit
        if 29 <= frame <= 33:
            img = self.glitch(img, frame)
        # 2) soft top scrims (S8 stamp, HUD in S5 / S9)
        if 500 <= frame < 575:
            f = ease_out((frame - 500 + 1) / 9.0)
            img = Image.alpha_composite(img.convert("RGBA"), self._scaled(self.scrim(0.50, 0.36), f)).convert("RGB")
        if HUD_S5[0] <= frame < HUD_S5[1]:
            f = min(1.0, (frame - HUD_S5[0] + 1) / 8.0) * min(1.0, (HUD_S5[1] - frame) / 6.0)
            img = Image.alpha_composite(img.convert("RGBA"), self._scaled(self.scrim(0.26, 0.31), clamp(f))).convert("RGB")
        if HUD_S9[0] <= frame < HUD_S9[1]:
            f = min(1.0, (frame - HUD_S9[0] + 1) / 6.0) * min(1.0, (HUD_S9[1] - frame) / 6.0)
            img = Image.alpha_composite(img.convert("RGBA"), self._scaled(self.scrim(0.26, 0.31), clamp(f))).convert("RGB")
        # 3) S10 dark top stage (stamp backdrop), hard end on the S11 cut
        if 648 <= frame < 728:
            f = ease_out((frame - 648 + 1) / 6.0)
            img = Image.alpha_composite(img.convert("RGBA"), self._scaled(self.scrim(0.66, 0.345, 0.265), f)).convert("RGB")
        # 4) stamps
        for f0, f1, text, size, yc, style in STAMPS:
            if not (f0 <= frame < f1):
                continue
            layer, y0, ay = text_band(text, size, 2 if "\n" in text else 1, yc, outline_k=0.24,
                                      shadow_alpha=0.55, shadow_off=0.07, line_h=1.10)
            local = frame - f0
            if style == "slam":
                # slam amplitude shrinks for wide stamps so the first frame never clips at the edges
                ml = 2 if "\n" in text else 1
                sz, lns = layout_rich(parse_paragraphs(text), size, ml)
                fnt = _font(sz)
                widest = max([_line_width(fnt, l, fnt.getlength(" ")) for l in lns] or [1.0])
                amp = clamp(W * 0.985 / widest - 1.0, 0.06, 0.38)
                s = 1.0 + amp * (1.0 - ease_out(local / 4.5))
                a = clamp((local + 1) / 2.0)
                dy = 0.0
                # tiny landing jar after the slam
                if 2 <= local <= 5:
                    dy = (-1 if local in (2, 4) else 1) * (3.0 if local in (2, 4) else 2.0) * (1.0 - (local - 2) / 4.0)
                img = _paste(img, layer, y0, ay, alpha=a, scale=s, dy=dy)
            elif style == "rise":
                e = ease_out((local + 1) / 9.0)
                img = _paste(img, layer, y0, ay, alpha=clamp((local + 1) / 6.0), dy=(1.0 - e) * 26.0)
            else:  # fade
                e = ease_out((local + 1) / 8.0)
                img = _paste(img, layer, y0, ay, alpha=clamp((local + 1) / 7.0), dy=(1.0 - e) * 12.0)
        # 5) small note (S10 through S11 end)
        n0, n1, ntext, nsize, nyc = NOTE
        if n0 <= frame < n1:
            layer, y0, ay = text_band(ntext, nsize, 1, nyc, outline_k=0.22, shadow_alpha=0.55, shadow_off=0.05)
            a = clamp((frame - n0 + 1) / 8.0) * 0.94
            img = _paste(img, layer, y0, ay, alpha=a)
        # 6) HUD
        img = self.hud(img, frame)
        # 7) power chip
        if CHIP_F0 <= frame < CHIP_F1:
            on = frame < CUT_F
            layer, y0 = self.chip(on)
            if on:
                a = clamp((frame - CHIP_F0 + 1) / 5.0)
                img = _paste(img, layer, y0, y0 + layer.height / 2.0, alpha=a)
            else:
                a = clamp((frame - CUT_F + 1) / 3.0)
                pulse = 0.62 + 0.38 * (0.5 + 0.5 * math.cos(2.0 * math.pi * (frame - CUT_F) / 15.0))
                img = _paste(img, layer, y0, y0 + layer.height / 2.0, alpha=a * pulse)
        return img

    @staticmethod
    def _scaled(layer, f):
        if f >= 0.999:
            return layer
        if f <= 0.001:
            return Image.new("RGBA", layer.size, (0, 0, 0, 0))
        out = layer.copy()
        out.putalpha(layer.getchannel("A").point(lambda v, f=f: int(round(v * f))))
        return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(prog="compose_frames.py")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=TOTAL)
    ap.add_argument("--only", default="", help="comma separated frame numbers (spot checks)")
    ap.add_argument("--quality", type=int, default=96)
    ap.add_argument("--png", action="store_true")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--no-overlays", action="store_true")
    ap.add_argument("--show-state", action="store_true")
    ap.add_argument("--script", default=SCRIPT_PATH, help="script JSON (captions + endCard)")
    ap.add_argument("--timing", default=TIMING_PATH, help="timing.json from the audio build")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    caps = None if args.no_captions else Captions(args.script, args.timing)
    overlays = None if args.no_overlays else Overlays()
    if args.only:
        frames = [int(x) for x in args.only.replace(" ", "").split(",") if x]
    else:
        frames = list(range(args.start, args.end))

    missing = []
    done = 0
    for f in frames:
        img = load_raw(args.src, f)
        if img is None:
            missing.append(f)
            continue
        t = f / float(FPS)
        if overlays is not None:
            img = overlays.apply(img, f)
        if caps is not None:
            img = caps.apply(img, t)
            if args.show_state:
                st = caps.state(t)
                kmh = hud_kmh(f)
                print("f%04d t=%.2f %s cap=%r rise=%4.1f end=%s hud=%s chip=%s" % (
                    f, t, shot_at(f), st["text"], st["rise"], st["end"],
                    ("%.1f" % kmh) if kmh is not None else "-",
                    ("ON" if f < CUT_F else "OFF") if CHIP_F0 <= f < CHIP_F1 else "-"))
        if args.png:
            img.save(os.path.join(args.out, "frame_%05d.png" % f), optimize=False, compress_level=3)
        else:
            img.save(os.path.join(args.out, "frame_%05d.jpg" % f), quality=args.quality, subsampling=0, optimize=True)
        done += 1
        if done % 50 == 0:
            print("composed %d/%d" % (done, len(frames)), flush=True)
    print("composed %d frame(s); missing %d%s" % (
        done, len(missing), (": " + ",".join(str(x) for x in missing[:40])) if missing else ""), flush=True)
    return 0 if not missing else 2


if __name__ == "__main__":
    sys.exit(main())
