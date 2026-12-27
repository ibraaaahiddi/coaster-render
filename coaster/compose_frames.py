"""Assemble raw Cycles stills into 1080x1920 film frames with the quiet caption overlay
and the S13 upstop / patent labels.

Mirrors stapler/compose_frames.py (master profile, no boxes / no scrim):
Poppins ExtraBold, pure white fill, black outline, soft shadow, centred at 78 % height,
max width 648/720 of the frame, base 44 px and end card 46 px in 720x1280 design units,
12 px rise over 0.2 s on every caption swap, end card from DURATION - 1.45 s.

Raw stills (written by coaster/build_scene.py / render_frames.py):
    f0000_S1.png ... f1079_S14.png

Output: <out>/frame_%05d.jpg (30 fps, frame 0 = t 0.0 s)

Usage (system Python with Pillow):
    C:\\Python315\\python.exe coaster\\compose_frames.py --src coaster\\render\\raw --out coaster\\render\\final
    ... --only 0,72,940,1060 --out coaster\\stills\\test_cap
"""
import argparse
import json
import math
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
FONT_CANDIDATES = [
    os.path.join(HERE, "assets", "fonts", "poppins-800.ttf"),
    os.path.join(PROJ, "stapler", "assets", "fonts", "poppins-800.ttf"),
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[-1])
SCRIPT_PATH = os.path.join(PROJ, "public", "film", "scripts", "why-roller-coasters-cant-fall-off.json")
TIMING_PATH = os.path.join(os.path.expanduser("~"), ".cache", "freecode-studio", "audio",
                           "why-roller-coasters-cant-fall-off", "timing.json")

FPS = 30
TOTAL = 1080
W, H = 1080, 1920
D = W / 720.0               # design (720x1280) -> output (1080x1920)
BASE_SIZE = 44.0 * D        # 66 px
END_SIZE = 46.0 * D         # 69 px
MAX_WIDTH = 648.0 * D       # 972 px
CAPTION_Y = 0.78 * H        # 1497.6 px
RISE = 12.0 * D             # 18 px
END_LEAD = 1.45             # end card starts at DURATION - 1.45 s (34.55 s)

CUTS = [
    (0, 60, "S1"), (60, 120, "S2"), (120, 192, "S3"), (192, 264, "S4"),
    (264, 336, "S5"), (336, 420, "S6"), (420, 504, "S7"), (504, 600, "S8"),
    (600, 696, "S9"), (696, 756, "S10"), (756, 816, "S11"), (816, 882, "S12"),
    (882, 984, "S13"), (984, 1080, "S14"),
]

# S13 labels: (start_frame, end_frame_exclusive, text, colour, y)
# Drawn top-left over the under-rail catch shot; end with the S13 cut.
LABELS = [
    (908, 984, "UPSTOP WHEELS", (255, 210, 26), 176),
    (954, 984, "JOHN MILLER / 1919 PATENT", (255, 255, 255), 250),
]
# soft top gradient scrim so the S13 labels stay legible over the busy macro background
SCRIM_F0, SCRIM_F1 = 898, 984
SCRIM_ALPHA = 0.68
SCRIM_EXTENT = 0.30        # fraction of frame height
SCRIM_FADE = 16            # frames to ease the scrim in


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
    return []


def load_raw(src, frame):
    paths = raw_paths(src, frame)
    if not paths:
        return None
    return Image.open(paths[0]).convert("RGB")


def ease_out(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _mask_to_rgba(mask, colour):
    """Convert an L mask into an RGBA layer of the given colour plus alpha."""
    layer = Image.new("RGBA", mask.size, (colour[0], colour[1], colour[2], 0))
    layer.putalpha(mask)
    return layer


class Captions:
    def __init__(self, script_path=SCRIPT_PATH, timing_path=TIMING_PATH):
        with open(script_path, "r", encoding="utf-8") as f:
            self.script = json.load(f)
        with open(timing_path, "r", encoding="utf-8") as f:
            self.timing = json.load(f)
        self.duration = float(self.timing.get("duration", 36.0))
        self.end_start = self.duration - END_LEAD
        self.beats = self.timing["beats"]
        self._band_cache = {}
        self._font_cache = {}
        self._label_cache = {}

    def font(self, px):
        px = max(12, int(round(px)))
        f = self._font_cache.get(px)
        if f is None:
            f = ImageFont.truetype(FONT_PATH, px)
            self._font_cache[px] = f
        return f

    def state(self, t):
        """Caption state at time t (seconds): dict(text, rise, end) or None."""
        if t >= self.end_start:
            e = ease_out((t - self.end_start) / 0.3)
            return {"text": self.script.get("endCard", "Now you know."), "rise": (1.0 - e) * RISE, "end": True}
        idx = 0
        for i, b in enumerate(self.beats):
            if b["start"] <= t < b["end"]:
                idx = i
                break
        else:
            idx = len(self.beats) - 1 if t >= self.beats[-1]["start"] else 0
        beat = self.beats[idx]
        caps = self.script["beats"][idx].get("captions") or [self.script["beats"][idx].get("say", "")]
        wins = beat.get("captions") or []
        if wins and len(wins) == len(caps):
            k = 0
            for j, w in enumerate(wins):
                if t >= w[0]:
                    k = j
            cap_start = wins[k][0]
            if idx == 0 and k == 0:
                cap_start = 0.0          # hook caption is on screen at t = 0.0
        else:
            share = (beat["end"] - beat["start"]) / max(1, len(caps))
            k = min(len(caps) - 1, max(0, int((t - beat["start"]) / share)))
            cap_start = beat["start"] + k * share
        local = t - cap_start
        rise = (1.0 - ease_out(local / 0.2)) * RISE
        return {"text": caps[k], "rise": rise, "end": False}

    def layout(self, text, start_size, max_lines=2):
        cleaned = re.sub(r"[\[\]]", "", text)
        paras = re.split(r"\\n|\n", cleaned)
        size = float(start_size)
        lines = []
        for _ in range(16):
            font = self.font(size)
            lines = []
            for para in paras:
                line = ""
                for word in para.strip().split():
                    test = (line + " " + word) if line else word
                    if line and font.getlength(test) > MAX_WIDTH:
                        lines.append(line)
                        line = word
                    else:
                        line = test
                if line:
                    lines.append(line)
            widest = max([font.getlength(l) for l in lines] or [0.0])
            if len(lines) <= max_lines and widest <= MAX_WIDTH:
                break
            size -= 3.0
            if size <= 36.0:
                break
        return size, lines

    def band(self, text, end=False):
        key = (text, bool(end))
        hit = self._band_cache.get(key)
        if hit is not None:
            return hit
        size, lines = self.layout(text, END_SIZE if end else BASE_SIZE)
        font = self.font(size)
        lh = size * 1.16
        ys = [CAPTION_Y - len(lines) * lh / 2.0 + lh / 2.0 + i * lh for i in range(len(lines))]
        pad = int(round(size * 0.9))
        y0 = max(0, int(math.floor(CAPTION_Y - len(lines) * lh / 2.0 - pad)))
        y1 = min(H, int(math.ceil(CAPTION_Y + len(lines) * lh / 2.0 + pad)))
        bh = y1 - y0
        sw = max(1, int(round(size * 0.17 / 2.0)))
        sh = Image.new("L", (W, bh), 0)
        sd = ImageDraw.Draw(sh)
        off = size * 0.06
        for line, y in zip(lines, ys):
            sd.text((W / 2.0, y + off - y0), line, font=font, fill=255, anchor="mm",
                    stroke_width=sw, stroke_fill=255)
        sh = sh.filter(ImageFilter.GaussianBlur(size * 0.16 / 2.0))
        layer = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
        layer.putalpha(sh.point(lambda v: int(round(v * 0.42))))
        d = ImageDraw.Draw(layer)
        for line, y in zip(lines, ys):
            d.text((W / 2.0, y - y0), line, font=font, fill=(255, 255, 255, 255), anchor="mm",
                   stroke_width=sw, stroke_fill=(0, 0, 0, 240))
        out = (layer, y0)
        if len(self._band_cache) > 6:
            self._band_cache.clear()
        self._band_cache[key] = out
        return out

    def apply(self, img, t):
        st = self.state(t)
        if st is None:
            return img
        layer, y0 = self.band(st["text"], st["end"])
        dy = int(round(st["rise"]))
        out = img.copy()
        iw, ih = img.size
        if (iw, ih) != (W, H):
            sx, sy = iw / float(W), ih / float(H)
            layer = layer.resize((max(1, int(round(layer.width * sx))), max(1, int(round(layer.height * sy)))),
                                 Image.LANCZOS)
            out.paste(layer, (0, int(round(y0 * sy)) + int(round(dy * sy))), layer)
            return out
        out.paste(layer, (0, y0 + dy), layer)
        return out


# ---------------------------------------------------------------------------
# S13 labels (outline-only, top-left, tracked uppercase Poppins)
# ---------------------------------------------------------------------------
def _spaced_text(draw, xy, text, font, tracking, fill, stroke_width=0, stroke_fill=None):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill, anchor="ls",
                  stroke_width=stroke_width, stroke_fill=stroke_fill)
        x += font.getlength(ch) + tracking


def _spaced_width(text, font, tracking):
    return sum(font.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


def label_layer(text, colour, y, size=46.0):
    """Full-frame RGBA layer for one label, baseline-left at x=88, y (design output px)."""
    font = ImageFont.truetype(FONT_PATH, int(round(size)))
    tracking = 3.0
    x = 88.0
    # bounds for the band
    tw = _spaced_width(text, font, tracking)
    pad = int(round(size * 1.1))
    y0 = max(0, int(y - size * 1.25))
    y1 = min(H, int(y + size * 0.7))
    bh = y1 - y0
    # shadow
    sh = Image.new("L", (W, bh), 0)
    sd = ImageDraw.Draw(sh)
    _spaced_text(sd, (x, y + size * 0.07 - y0), text, font, tracking, 255,
                 stroke_width=max(1, int(round(size * 0.09))), stroke_fill=255)
    sh = sh.filter(ImageFilter.GaussianBlur(size * 0.10))
    layer = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
    layer.putalpha(sh.point(lambda v: int(round(v * 0.45))))
    d = ImageDraw.Draw(layer)
    sw = max(1, int(round(size * 0.09)))
    _spaced_text(d, (x, y - y0), text, font, tracking, colour + (255,), stroke_width=sw, stroke_fill=(0, 0, 0, 235))
    # small accent tick to the left of the label
    tick_x = 64.0
    d.rounded_rectangle((tick_x, y - size * 0.72 - y0, tick_x + 9.0, y + size * 0.06 - y0), radius=4.0,
                        fill=(255, 210, 26, 255) if colour != (255, 210, 26) else (255, 255, 255, 255))
    return layer, y0, tw


def _smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / float(b - a)))
    return t * t * (3.0 - 2.0 * t)


class Labels:
    def __init__(self, labels=None):
        self.labels = LABELS if labels is None else labels
        self._cache = {}
        self._scrim = {}

    def scrim_layer(self, iw, ih):
        """Full-frame RGBA black scrim fading from the top edge downwards."""
        key = (iw, ih)
        hit = self._scrim.get(key)
        if hit is not None:
            return hit
        col = Image.new("L", (1, ih), 0)
        ymax = SCRIM_EXTENT * ih
        px = col.load()
        for y in range(ih):
            v = 0.0 if y >= ymax else SCRIM_ALPHA * (1.0 - _smoothstep(0.0, ymax, float(y)))
            px[0, y] = int(round(255.0 * v))
        layer = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        mask = col.resize((iw, ih), Image.BILINEAR)
        base = Image.new("RGBA", (iw, ih), (0, 0, 0, 255))
        layer = Image.composite(base, layer, mask)
        self._scrim[key] = layer
        return layer

    def apply(self, img, frame):
        iw, ih = img.size
        out = img
        if SCRIM_F0 <= frame < SCRIM_F1:
            f = ease_out((frame - SCRIM_F0) / float(SCRIM_FADE))
            layer = self.scrim_layer(iw, ih)
            if f < 0.999:
                a = layer.getchannel("A").point(lambda v, f=f: int(round(v * f)))
                layer = layer.copy()
                layer.putalpha(a)
            out = out.convert("RGBA")
            out.alpha_composite(layer)
            out = out.convert("RGB")
        active = [(i, lab) for i, lab in enumerate(self.labels) if lab[0] <= frame < lab[1]]
        if not active:
            return out
        out = out.copy()
        sx, sy = iw / float(W), ih / float(H)
        for i, (f0, f1, text, colour, y) in active:
            if i not in self._cache:
                self._cache[i] = label_layer(text, colour, y)
            layer, y0, tw = self._cache[i]
            local = (frame - f0) / float(FPS)
            e = ease_out(local / 0.24)
            dy = (1.0 - e) * 16.0
            alpha = min(1.0, local / 0.16) if local > 0 else 0.0
            if alpha < 0.999:
                a = layer.getchannel("A").point(lambda v, a=alpha: int(round(v * a)))
                layer = layer.copy()
                layer.putalpha(a)
            if (iw, ih) != (W, H):
                lw = max(1, int(round(layer.width * sx)))
                lh = max(1, int(round(layer.height * sy)))
                lay = layer.resize((lw, lh), Image.LANCZOS)
                out.paste(lay, (0, int(round(y0 * sy)) + int(round(dy * sy))), lay)
            else:
                out.paste(layer, (0, y0 + int(round(dy))), layer)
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
    ap.add_argument("--no-labels", action="store_true")
    ap.add_argument("--show-state", action="store_true")
    ap.add_argument("--script", default=SCRIPT_PATH, help="script JSON (captions + endCard)")
    ap.add_argument("--timing", default=TIMING_PATH, help="timing.json from the audio build")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    caps = Captions(args.script, args.timing) if not args.no_captions else None
    labels = None if args.no_labels else Labels()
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
        if labels is not None:
            img = labels.apply(img, f)
        if caps is not None:
            img = caps.apply(img, t)
            if args.show_state:
                st = caps.state(t)
                print("f%04d t=%.2f rise=%4.1f end=%s text=%r" % (f, t, st["rise"], st["end"], st["text"]))
        if args.png:
            path = os.path.join(args.out, "frame_%05d.png" % f)
            img.save(path, optimize=False, compress_level=3)
        else:
            path = os.path.join(args.out, "frame_%05d.jpg" % f)
            img.save(path, quality=args.quality, subsampling=0, optimize=True)
        done += 1
        if done % 50 == 0:
            print("composed %d/%d" % (done, len(frames)), flush=True)
    print("composed %d frame(s); missing %d%s" % (
        done, len(missing), (": " + ",".join(str(x) for x in missing[:40])) if missing else ""), flush=True)
    return 0 if not missing else 2


if __name__ == "__main__":
    sys.exit(main())
