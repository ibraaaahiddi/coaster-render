"""CALM-narration variant of scripts/crew/audio.py for film #3 (how-roller-coasters-launch).
Identical music bed / Foley / SFX / loudness master; only the narration fitting differs:
natural Fish take at rate 0, pitch eased (asetrate + atempo pair), then the smallest extra
atempo that still fits the beat window (cap +10 %), captions follow the spoken windows.

Original header follows.

Soundtrack builder for generated explainer scripts.

    python audio.py <script.json> <out.wav> <out.mp3> <workdir>

Synthesises each beat's narration with edge-tts (cached in <workdir>/phrases),
tightens beat transitions to avoid dead air, mixes a mood-matched stereo music
bed (four distinct progressions/timbres), subtle stereo ambience, restrained
transition SFX, and a topic Foley layer: keyword-picked beds (hum/water/rail/
tap/electric/room) plus beat-synced accent cues derived from beat motif and
wording (tap/spark/drop/clack/swell, capped at 12). Masters to YouTube's target
loudness (-14 LUFS, -1.0 dBTP) via two-pass ffmpeg EBU R128 loudnorm.

Opt-in "remake" mix (script.audio.mix = "remake"): each beat is read at the rate
that fills its window (rate derived from a measured natural take of the line, not
a words/sec guess), the voice gets broadcast EQ (90 Hz high-pass, 260 Hz dip,
presence + air lift), the bed / cut SFX / Foley sit ~6-10 dB higher with lighter
ducking, extra word-timed accent cues fire when the narrator names the thing
(zip, ping, spark, clink, tap), and the stereo image is widened 1.7x. Both styles
also export voice-timed caption windows to <workdir>/timing.json (and
$AUDIO_TIMING_OUT) - `remake_cues`, `rate_for`, `voice_eq`, `caption_spans` are
pure helpers so the selftests can probe them.

Optional narration engines: script.audio.provider = "elevenlabs" | "fish"
(default "edge", unchanged). Credentials/model/voice come from the process env or
the PC's existing Jarvis voice.env (read at runtime, never logged); optional
script.audio.voiceId overrides the configured voice. Cloud takes are rate-fitted
with ffmpeg atempo and then go through the same EQ, cues and loudness master.

Optional script.audio.musicGain scales the music bed only (default 1.0).

Output: 48 kHz stereo (2ch) WAV + 192 kbps stereo MP3.
"""
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import wave

import numpy as np

SR = 48000
TARGET_LUFS = -14.0
TARGET_TP = -1.0
TARGET_LRA = 7.0
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")


def rd(path):
    raw = subprocess.check_output([FFMPEG, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"])
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def place_stereo(buf, x, t, g=1.0, pan=0.0):
    """Place a mono signal `x` into stereo buffer `buf` (shape [N, 2]) with constant-power pan in [-1, 1]."""
    i = int(t * SR)
    if i >= buf.shape[0]:
        return
    if i < 0:
        x = x[-i:]
        i = 0
    j = min(buf.shape[0], i + len(x))
    if j <= i:
        return
    angle = (max(-1.0, min(1.0, pan)) + 1.0) * (np.pi / 4.0)
    seg = x[: j - i] * g
    buf[i:j, 0] += seg * np.cos(angle)
    buf[i:j, 1] += seg * np.sin(angle)


def bp(x, lo, hi):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= (1 / (1 + (f / hi) ** 6)) * (1 - 1 / (1 + (f / lo) ** 6))
    return np.fft.irfft(X, len(x))


def rate_for(natural, target):
    """edge-tts rate (%) that stretches or squeezes a natural delivery to `target` seconds.
    The narrator speaks ~3.4-3.6 words/s at +0%, so the rate is derived from a measured
    take instead of a words-per-second guess; clamped so the voice never sounds sped up
    or dragged."""
    if natural <= 0 or target <= 0:
        return 0
    return int(max(-28, min(12, round((natural / target - 1.0) * 100))))


def voice_eq(x):
    """Broadcast voice shaping: trim rumble below ~90 Hz, take out low-mid boxiness around
    260 Hz, lift presence (~3 kHz) and add air above ~7.5 kHz."""
    n = len(x)
    X = np.fft.rfft(x)
    f = np.maximum(np.fft.rfftfreq(n, 1.0 / SR), 1.0)
    g = f ** 2 / (f ** 2 + 90.0 ** 2)
    g *= 1.0 - 0.18 * np.exp(-0.5 * (np.log2(f / 260.0) / 0.75) ** 2)
    g *= 10 ** ((3.8 / 20.0) / (1.0 + (3000.0 / f) ** 2))
    g *= 10 ** ((2.6 / 20.0) / (1.0 + (7500.0 / f) ** 4))
    return np.fft.irfft(X * g, n)


def caption_spans(caps, start, dur):
    """Absolute [[t0, t1], ...] for each caption chunk inside the spoken segment `[start, start+dur]`,
    split by spoken word share with a little extra weight after a full stop or comma pause."""
    weights = []
    for c in caps:
        text = re.sub(r"[\[\]]", "", str(c.get("text", "") if isinstance(c, dict) else c)).strip()
        w = float(max(1, len(text.split())))
        if re.search(r"[.?!:;]\s*$", text):
            w += 1.3
        elif re.search(r"[,;]\s*$", text):
            w += 0.5
        weights.append(w)
    total = sum(weights) or 1.0
    out, acc = [], 0.0
    for w in weights:
        a = start + dur * acc / total
        acc += w
        out.append([round(a, 3), round(start + dur * acc / total, 3)])
    return out


# word -> physical sound for the "remake" mix (heard when the narrator names the thing)
REMAKE_CUES = (
    ("clink", ("spoon", "metal", "steel", "silver", "coin"), 0.30, 0.3),
    ("ping", ("chip", "pinpoints", "reading", "sensor", "sensors", "controller", "processor", "detects"), 0.28, -0.25),
    ("zip", ("charge", "ions", "ion", "conduct", "conducts", "conductive", "steals", "current", "electron", "electrons", "battery", "charges"), 0.24, 0.25),
    ("spark", ("capacitor", "capacitors", "electric", "field", "fields", "voltage", "spark"), 0.24, -0.3),
    ("tap", ("tap", "taps", "tapped", "touch", "touches", "touched", "finger", "glass"), 0.30, 0.2),
    ("zip", ("zip", "zipped", "zips", "teeth", "tooth", "slider"), 0.26, 0.2),
    ("clink", ("brass", "diamond", "wedge", "pin", "pins", "hook", "hooks"), 0.24, -0.2),
    ("tap", ("tab", "lift", "lifts", "drops", "rises"), 0.28, 0.15),
    ("rip", ("velcro", "rip", "rips", "snap", "snaps", "snapping", "squash"), 0.26, 0.1),
    # pull-cord starter (recoil): the cup's notches clacking over the pawls, and the rope whir
    ("clack", ("clack", "clacks", "clacking", "kick", "kicks", "knock", "knocks", "notch", "notches", "cup"), 0.30, 0.1),
    ("whir", ("pawls", "pawl", "centrifugal", "spins", "spinning", "pulley", "rope", "cord"), 0.22, 0.2),
    # soda can: the crack of the score and the pressure hiss
    ("pop", ("crack", "cracks", "pop", "pops", "score", "lid", "ring"), 0.30, -0.1),
    ("hiss", ("hiss", "hisses", "gas", "escapes", "pressure", "fizz"), 0.34, 0.15),
)

# per-theme additions/overrides for the remake cues: a theme can add its own word -> sound pairs and
# drop generic pairs whose keywords happen to appear in a different topic (e.g. "teeth" of a gear is
# not a zip). Additive: themes not listed here behave exactly as before.
REMAKE_THEME_SKIP = {
    "doorcloser": ("zip", "rip"),
    # atm film: the diverter flap "snaps" as a steel clack, not a velcro rip
    "atm": ("rip",),
    # click pen: the cam's "teeth" are a crown, not a zip fastener
    "clickpen": ("zip",),
}
REMAKE_THEME_CUES = {
    # shop door closer: the latch snapping home, and the tick of the two regulating screws
    "doorcloser": (
        ("clack", ("latch", "latches", "latched"), 0.28, 0.15),
        ("clink", ("pinion", "screw", "screws", "spindle"), 0.22, -0.15),
    ),
    # click pen: the dry button click whenever the narration says click / press / button, the
    # cam's toothed collar ticking over, and a little ratchet flutter as the cam turns a notch
    "clickpen": (
        ("tap", ("click", "clicks", "clicked", "press", "presses", "pressed", "button"), 0.28, 0.15),
        ("clack", ("cam", "teeth", "tooth", "crown", "crowns"), 0.20, -0.15),
        ("whir", ("turn", "turns", "turned", "turnstile"), 0.18, 0.12),
    ),
    # car differential: a soft rolling whir on spin/roll words, a light steel clink when the
    # narration names the gears, axle or carrier
    "differential": (
        ("whir", ("spin", "spins", "spinning", "rolls", "rolling"), 0.15, 0.10),
        ("clink", ("gears", "gear", "axle", "carrier", "spider"), 0.14, -0.12),
    ),
    # atm film: the pause-and-click tap on "clicks", a soft motor whir on roller/wheel
    # words, foil-crisp paper flutter on bills, and the flap's steel clack on "snaps"
    "atm": (
        ("tap", ("clicks", "click", "clicking"), 0.26, 0.10),
        ("whir", ("roller", "rollers", "wheel", "wheels", "spins"), 0.18, 0.08),
        ("clack", ("snaps", "snap", "flap", "switch"), 0.26, -0.10),
        ("tap", ("beam", "sound"), 0.16, -0.20),
    ),
}


def remake_cues(script, beats, voice_spans):
    """Word-timed accent cues for the remake mix: each kind fires once per beat where the
    narrator first says its keyword (computed from the word's share of the spoken segment).
    Returns [(time, kind, gain, pan)] capped at 14."""
    out = []
    for i, beat in enumerate(beats):
        start, end = float(beat["start"]), float(beat["end"])
        v0, v1 = voice_spans[i] if i < len(voice_spans) else (start, end)
        spoken = max(0.3, v1 - v0)
        words = re.split(r"[\s]+", re.sub(r"[\[\]]", "", (beat.get("say") or beat.get("line") or "")).replace("-", " ").strip())
        tokens = [re.sub(r"[^a-z]", "", w.lower()) for w in words if w]
        if not tokens:
            continue
        pan = 0.3 if i % 2 else -0.3
        theme_key = str(script.get("theme", "")).lower()
        theme_skip = REMAKE_THEME_SKIP.get(theme_key, ())
        for kind, kws, gain, bias in REMAKE_CUES + REMAKE_THEME_CUES.get(theme_key, ()):
            if kind in theme_skip:
                continue
            hit = next((k for k, tok in enumerate(tokens) if tok in kws), None)
            if hit is None:
                continue
            t = v0 + spoken * (hit / max(1, len(tokens)))
            if 0.08 < t < float(script["duration"]) - 0.35 and not any(abs(t - ot) < 0.24 for ot, _, _, _ in out):
                out.append((round(t, 3), kind, gain, pan + bias * 0.5))
    return sorted(out, key=lambda c: c[0])[:14]


MOOD_WORDS = {
    # Crisp minor-9th synth pulse (batteries, electronics, physics)
    "tech": ("battery", "batteries", "chip", "chips", "gpu", "circuit", "circuits", "electric", "electricity", "electron", "electrons",
             "electronics", "atom", "atoms", "laser", "quantum", "volt", "volts", "voltage", "magnet", "magnets", "magnetic",
             "touchscreen", "touchscreens", "touch", "capacitor", "capacitors", "electrode", "electrodes", "screen", "screens",
             "phone", "phones", "sensor", "sensors", "silicon", "transistor", "robot", "robotics", "digital", "antenna", "radar", "motor"),
    # Warm major-7th suspended wonder (space, nature, fireflies, oceans)
    "wonder": ("firefly", "fireflies", "space", "orbit", "orbits", "gravity", "star", "stars", "planet", "planets", "whale", "whales",
               "ocean", "oceans", "nature", "bio", "light", "lights", "glow", "glows", "sky", "aurora", "nebula", "universe",
               "bioluminescence", "moon", "sun", "clouds"),
    # Driving Dorian engineering pulse (trains, dams, locks, engines)
    "mechanical": ("train", "trains", "rail", "rails", "railway", "lock", "locks", "dam", "dams", "engine", "engines", "bridge", "bridges",
                   "turbine", "turbines", "gear", "gears", "valve", "valves", "canal", "canals", "steel", "wheel", "wheels",
                   "piston", "crane", "pump", "pumps"),
    # Bright curious Lydian marimba feel (microwave, ice, everyday science)
    "curious": ("microwave", "microwaves", "ice", "water", "kitchen", "food", "heat", "heater", "everyday", "glass", "soap", "coffee",
                "siphon", "siphons", "float", "floats", "ship", "ships", "boat", "boats", "bubble", "bubbles", "rain", "steam"),
}


def pick_mood(script):
    """Select one of four distinct music moods from explicit config or topic/theme keywords.
    Whole-word matching keeps 'device' from reading as ice and 'highlight' as light;
    beat wording is only consulted when the metadata names no mood keywords."""
    explicit = (script.get("audio", {}) or {}).get("mood")
    if explicit in MOODS:
        return explicit
    core = " ".join([
        str(script.get("theme", "")),
        str(script.get("id", "")).replace("-", " "),
        str(script.get("topic", "")),
        str(script.get("kicker", "")),
    ]).lower()
    for name in ("tech", "wonder", "mechanical", "curious"):
        if _has(core, MOOD_WORDS[name]):
            return name
    words = core + " " + " ".join(_beat_text(b) for b in script.get("beats", [])).lower()
    for name in ("tech", "wonder", "mechanical", "curious"):
        if _has(words, MOOD_WORDS[name]):
            return name
    # deterministic fallback by script id
    keys = list(MOODS.keys())
    return keys[int(hashlib.sha256(str(script.get("id", "default")).encode()).hexdigest()[:8], 16) % len(keys)]


MOODS = {
    # Crisp minor-9th synth pulse (batteries, electronics, physics)
    "tech": {
        "bpm_base": 112,
        "chords": [
            ([220.0, 261.63, 329.63, 392.0], 55.0),     # Am7
            ([174.61, 220.0, 261.63, 329.63], 43.65),   # Fmaj7
            ([196.0, 246.94, 293.66, 392.0], 49.0),     # G6
            ([164.81, 196.0, 246.94, 293.66], 41.20),   # Em7
        ],
        "seq": [(0, 1, -0.35), (2, 1, 0.3), (3, 1, -0.2), (1, 2, 0.4), (2, 1, -0.4), (0, 2, 0.25), (3, 1, -0.15), (1, 1, 0.35)],
        "decay": 0.13,
        "pad_gain": 0.08,
        "shaker_gain": 0.065,
    },
    # Warm major-7th suspended wonder (space, nature, fireflies, oceans)
    "wonder": {
        "bpm_base": 96,
        "chords": [
            ([196.0, 246.94, 293.66, 369.99], 49.0),    # Gmaj7
            ([164.81, 196.0, 246.94, 329.63], 41.20),   # Em9
            ([130.81, 164.81, 196.0, 246.94], 65.41),   # Cmaj7
            ([146.83, 185.0, 220.0, 293.66], 73.42),    # Dadd9
        ],
        "seq": [(0, 1, -0.45), (3, 1, 0.45), (1, 1, -0.25), (2, 2, 0.3), (0, 2, -0.35), (2, 1, 0.25), (1, 1, 0.0), (3, 1, -0.3)],
        "decay": 0.28,
        "pad_gain": 0.14,
        "shaker_gain": 0.03,
    },
    # Driving Dorian engineering pulse (trains, dams, locks, engines)
    "mechanical": {
        "bpm_base": 118,
        "chords": [
            ([146.83, 174.61, 220.0, 261.63], 73.42),   # Dm7
            ([196.0, 246.94, 293.66, 329.63], 49.0),    # G13
            ([164.81, 196.0, 246.94, 329.63], 41.20),   # Em7
            ([146.83, 174.61, 220.0, 293.66], 73.42),   # Dm
        ],
        "seq": [(0, 1, -0.2), (0, 2, 0.25), (2, 1, -0.35), (3, 1, 0.3), (1, 1, -0.25), (2, 2, 0.4), (0, 1, 0.15), (3, 1, -0.3)],
        "decay": 0.10,
        "pad_gain": 0.06,
        "shaker_gain": 0.085,
    },
    # Bright curious Lydian marimba feel (microwave, ice, everyday science)
    "curious": {
        "bpm_base": 108,
        "chords": [
            ([174.61, 220.0, 261.63, 329.63], 43.65),   # Fmaj7
            ([196.0, 246.94, 293.66, 349.23], 49.0),    # G6
            ([220.0, 261.63, 329.63, 392.0], 55.0),     # Am7
            ([130.81, 164.81, 196.0, 261.63], 65.41),   # C
        ],
        "seq": [(0, 1, -0.4), (2, 1, 0.4), (1, 2, -0.2), (3, 1, 0.35), (0, 2, -0.3), (1, 1, 0.25), (2, 2, -0.15), (3, 1, 0.4)],
        "decay": 0.17,
        "pad_gain": 0.09,
        "shaker_gain": 0.055,
    },
}


def _has(hay, words):
    """Whole-word keyword match so 'ion' never fires on 'explanation'."""
    return any(re.search(r"(?:^|[^a-z])" + re.escape(w) + r"(?:[^a-z]|$)", hay) for w in words)


FOLEY_WORDS = {
    # click pen film (theme "clickpen"): a quiet desk room tone; the pen clicks come from the
    # word-timed accent cues above, so the match on the core metadata also keeps "teeth" from
    # being read as a zipper
    "clickpen": ("clickpen", "click pen", "click pens", "pen", "pens"),
    "zipper": ("zipper", "zip", "zipped", "zips", "teeth", "tooth"),
    "velcro": ("velcro", "hook-and-loop", "hooks", "loops"),
    "recoil": ("recoil", "pull-cord", "pull cord", "starter", "flywheel", "pulley", "pawls"),
    "can": ("soda", "soda can", "beverage can", "stay-on tab"),
    "fireworks": ("firework", "fireworks", "firework shell", "time fuse", "lift charge", "burst charge"),
    "led": ("led", "leds", "phosphor"),
    # rear-window defroster / radio antenna film (theme "defrost"): heater-grid hum + cold air + frost crackle
    "defrost": ("defrost", "defroster", "rear window", "antenna"),
    # shop door closer film (theme "doorcloser"): hydraulic hush + soft latch ticks
    "door": ("doorcloser", "door closer", "shop door", "shop doors", "door", "doors"),
    "heart": ("defibrillator", "defibrillators", "heart", "cardiac", "heartbeat"),
    "hum": ("microwave", "oven", "heater", "furnace", "boil", "steam", "kettle"),
    "water": ("water", "canal", "lock", "dam", "river", "flow", "wave", "ocean", "whale", "siphon", "pipe", "liquid", "float", "ice", "ship"),
    # car differential film (theme "differential"): low garage room tone + rolling hum, matched on
    # the core metadata so beat words like "track" / "wheel" / "ice" never pull in rail or water foley
    "differential": ("differential", "differentials", "axle"),
    # atm film (theme "atm"): quiet vault-room air + a low roller hum, matched on the
    # core metadata so beat words like "cards" / "switch" never pull in rail or water foley
    "atm": ("how-atms-count-cash", "atm", "atms", "cash machine"),
    "rail": ("train", "rail", "railway", "track", "wheel", "tram"),
    "tap": ("touch", "screen", "touchscreen", "phone", "tap", "capacitor", "glass", "keyboard", "button"),
    "electric": ("battery", "batteries", "electric", "electricity", "circuit", "volt", "voltage", "current", "charge", "charger", "magnet", "magnetic", "ion", "ions", "electron", "electrons", "lithium"),
}


def _beat_text(beat):
    """Plain text of a beat (captions may be strings or {text: ...} objects)."""
    parts = [str(beat.get("say", ""))]
    for c in beat.get("captions") or []:
        parts.append(str(c.get("text", "")) if isinstance(c, dict) else str(c))
    return " ".join(parts)


def pick_foley(script):
    """Restrained topic foley beds picked from the script's id/topic/theme/kicker keywords.
    Beat text is only used as a fallback when the core metadata names no topic."""
    core = " ".join([
        str(script.get("id", "")),
        str(script.get("topic", "")),
        str(script.get("theme", "")),
        str(script.get("kicker", "")),
    ]).lower()
    full = (core + " " + " ".join(_beat_text(b) for b in script.get("beats", []))).lower()
    kinds = []
    for hay in (core, full):
        for kind, words in FOLEY_WORDS.items():
            if kind not in kinds and _has(hay, words):
                kinds.append(kind)
        if kinds:
            break
    if not kinds:
        kinds.append("room")
    return kinds[:2]


CUE_WORDS = {
    "tap": ("touch", "touchscreen", "screen", "tap", "phone", "glass"),
    "spark": ("battery", "batteries", "charge", "charger", "discharge", "pulse", "spark", "circuit", "electric", "electricity", "electron", "electrons", "lightning"),
    "drop": ("water", "canal", "lock", "dam", "river", "flow", "wave", "siphon", "liquid", "whale", "ship", "ice", "float", "drip"),
    "clack": ("train", "rail", "railway", "track", "wheel", "tram"),
}


def foley_cues(script, beats):
    """Beat-synced accent cues (restrained, max 12) derived from beat motif + wording.
    Returns [(time, kind, gain, pan)]; timing is deterministic for a given script."""
    core = " ".join(str(script.get(k, "")) for k in ("id", "topic", "theme", "kicker")).lower()
    cues = []
    for i, beat in enumerate(beats):
        start, end = float(beat["start"]), float(beat["end"])
        window = max(0.4, end - start)
        motif = str(beat.get("motif", "")).lower()
        local = (motif + " " + _beat_text(beat)).lower()
        hay = core + " " + local
        pan = -0.35 if i % 2 else 0.35
        at = start + min(0.45, max(0.12, window * 0.1))
        if _has(hay, CUE_WORDS["tap"]):
            cues.append((at, "tap", 0.5, pan))
        if _has(hay, CUE_WORDS["spark"]) and (motif in ("pulse", "burst", "spark") or _has(local, ("spark", "discharge", "pulse", "burst", "flash", "strike", "shock", "lightning"))):
            cues.append((start + min(0.7, max(0.2, window * 0.32)), "spark", 0.46, -pan))
        water_topic = _has(core, CUE_WORDS["drop"]) or _has(local, ("water", "river", "ocean", "rain", "drip", "splash", "siphon"))
        if water_topic and (_has(hay, CUE_WORDS["drop"]) or motif in ("flow", "float", "sink", "wave")):
            cues.append((start + min(0.6, max(0.18, window * 0.24)), "drop", 0.46, pan * 0.8))
        if _has(hay, CUE_WORDS["clack"]):
            cues.append((at, "clack", 0.46, pan))
            cues.append((at + 0.22, "clack", 0.34, -pan))
        if motif in ("burst", "spark") and not _has(hay, CUE_WORDS["spark"]):
            cues.append((start + 0.35, "swell", 0.4, 0.0))
    if _has(core, ("firework", "fireworks")):
        # fireworks: soft far-off booms on the beats that show a break, a short fuse fizz on the cord
        if motif == "hook":
            cues.append((start + 0.10, "boom", 0.5, 0.0))
        elif motif == "fuse":
            cues.append((start + 0.45, "fizz", 0.42, 0.0))
        elif motif == "burst":
            cues.append((start + 0.16, "boom", 0.48, 0.0))
        elif motif == "payoff":
            cues.append((start + 0.14, "boom", 0.42, 0.0))
            cues.append((start + 2.52, "boom", 0.5, 0.0))
            cues.append((start + 3.40, "boom", 0.4, 0.0))
    if _has(core, ("led", "leds", "phosphor")):
        # LED: a soft warm glow swell as the lamp lights, as the phosphor pile catches, and as blue + yellow mix to white
        for beat in beats:
            bstart = float(beat["start"])
            bmotif = str(beat.get("motif", "")).lower()
            if bmotif == "hook":
                cues.append((bstart + 0.12, "glow", 0.46, 0.0))
            elif bmotif == "coat":
                cues.append((bstart + 0.5, "glow", 0.3, -0.2))
                cues.append((bstart + 1.25, "glow", 0.38, 0.2))
            elif bmotif == "mix":
                cues.append((bstart + 1.3, "glow", 0.42, 0.0))
            elif bmotif == "payoff":
                cues.append((bstart + 0.16, "glow", 0.44, 0.0))
    if _has(core, ("defibrillator", "defibrillators", "heart", "cardiac")):
        # defibrillator: the pads fire (hook + shock beat), a wasted fizz on the flatline,
        # and the clean monitor pulse as the SA node takes over (node + payoff)
        for beat in beats:
            bstart = float(beat["start"])
            bmotif = str(beat.get("motif", "")).lower()
            if bmotif == "hook":
                cues.append((bstart + 1.12, "shock", 0.46, 0.0))
            elif bmotif == "shock":
                cues.append((bstart + 0.9, "shock", 0.52, 0.0))
            elif bmotif == "flat":
                cues.append((bstart + 2.3, "spark", 0.2, 0.0))
            elif bmotif == "node":
                for k, off in enumerate((0.5, 1.6, 2.7)):
                    cues.append((bstart + off, "pulse", 0.36, -0.12 if k % 2 else 0.12))
            elif bmotif == "payoff":
                for k, off in enumerate((0.15, 1.1, 2.05, 3.0)):
                    cues.append((bstart + off, "pulse", 0.34, 0.12 if k % 2 else -0.12))
    if _has(core, ("defrost", "defroster", "rear window", "antenna")):
        # rear-window defroster: radio static tickles the hook ("radio antenna") and the listening/signal
        # beats, a dry scratch on "scratch one", a soft pass-by as the filter splits heat from music,
        # a relay click when the timer cuts the heater, and a warm two-note chime as the music comes back
        for beat in beats:
            bstart = float(beat["start"])
            bmotif = str(beat.get("motif", "")).lower()
            if bmotif == "hook":
                cues.append((bstart + 2.30, "tune", 0.40, 0.0))
            elif bmotif == "parallel":
                cues.append((bstart + 2.45, "scratch", 0.30, -0.2))
            elif bmotif == "listen":
                cues.append((bstart + 3.15, "tune", 0.40, 0.0))
            elif bmotif == "signal":
                cues.append((bstart + 0.55, "tune", 0.34, -0.15))
            elif bmotif == "filter":
                cues.append((bstart + 2.05, "swell", 0.30, 0.0))
            elif bmotif == "timer":
                cues.append((bstart + 1.15, "relay", 0.42, 0.0))
            elif bmotif == "payoff":
                cues.append((bstart + 0.20, "chime", 0.40, 0.0))
                cues.append((bstart + 3.05, "chime", 0.36, 0.0))
    # keep the layer restrained: dedupe near-identical cues and cap the count
    out = []
    for t, kind, gain, pan in sorted(cues, key=lambda c: c[0]):
        if 0.05 < t < float(script["duration"]) - 0.3 and not any(abs(t - ot) < 0.28 for ot, _, _, _ in out):
            out.append((round(t, 3), kind, gain, pan))
    return out[:12]


async def synth(text, voice, rate, pitch, mp3, wav):
    """edge-tts -> mp3 -> gently trimmed 48 kHz wav; returns duration in seconds."""
    import edge_tts

    for attempt in range(4):
        try:
            if os.path.exists(mp3):
                os.remove(mp3)
            com = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz")
            # a stalled websocket can hang save() forever; bound each attempt so the retry loop runs
            await asyncio.wait_for(com.save(mp3), timeout=25)
            if os.path.exists(mp3) and os.path.getsize(mp3) > 1200:
                break
        except Exception as exc:  # network hiccup / timeout -> retry
            print(f"tts retry {attempt}: {type(exc).__name__}: {exc}", file=sys.stderr)
            await asyncio.sleep(1.5 + attempt)
    else:
        raise SystemExit(f"edge-tts failed for: {text[:60]}")
    # keep short natural intra-sentence pauses (0.14s) while stripping dead head/tail silence
    subprocess.run(
        [
            FFMPEG, "-v", "error", "-y", "-i", mp3,
            "-af", "silenceremove=start_periods=1:start_threshold=-42dB:stop_periods=-1:stop_duration=0.14:stop_threshold=-44dB",
            "-ar", str(SR), "-ac", "1", wav,
        ],
        check=True,
    )
    return len(rd(wav)) / SR


VOICE_ENV = os.environ.get("VOICE_ENV_FILE", r"C:\Users\User\.jarvis\secrets\voice.env")


def load_voice_cfg():
    """Credentials for the optional cloud TTS engines (elevenlabs / fish): process env first,
    then the PC's existing Jarvis voice.env. Values are never logged."""
    cfg = {}
    try:
        if os.path.exists(VOICE_ENV):
            with open(VOICE_ENV, encoding="utf-8", errors="replace") as fh:
                for line in fh.read().splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, _, v = line.partition("=")
                    cfg[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    for k in ("FISH_API_KEY", "FISH_MODEL", "FISH_VOICE_ID", "ELEVENLABS_API_KEY", "ELEVENLABS_MODEL", "ELEVENLABS_VOICE_ID"):
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    return {k: v for k, v in cfg.items() if v}


def tts_provider(provider, text, voice_id=None):
    """Natural-speed narration from a cloud engine (elevenlabs / fish) -> mp3 bytes.
    voice_id overrides ELEVENLABS_VOICE_ID / FISH_VOICE_ID when set."""
    import urllib.request

    cfg = load_voice_cfg()
    if provider == "elevenlabs":
        key = cfg.get("ELEVENLABS_API_KEY")
        vid = voice_id or cfg.get("ELEVENLABS_VOICE_ID", "")
        if not key or not vid:
            raise RuntimeError("ElevenLabs is not configured (ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID)")
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128"
        headers = {"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"}
        payload = {"text": text, "model_id": cfg.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")}
    elif provider == "fish":
        key = cfg.get("FISH_API_KEY")
        if not key:
            raise RuntimeError("Fish Audio is not configured (FISH_API_KEY)")
        url = "https://api.fish.audio/v1/tts"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "model": cfg.get("FISH_MODEL", "s2.1-pro-free")}
        payload = {"text": text, "reference_id": voice_id or cfg.get("FISH_VOICE_ID", ""), "format": "mp3", "mp3_bitrate": 128, "normalize": True, "latency": "normal"}
    else:
        raise RuntimeError(f"unknown TTS provider: {provider}")
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            if len(body) > 1200:
                return body
            last = f"empty response ({len(body)} bytes)"
        except Exception as exc:  # network hiccup -> retry
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(1.5 + attempt)
    raise SystemExit(f"{provider} TTS failed for: {text[:60]} ({last})")


def synth_provider(provider, text, voice_id, rate, mp3, wav):
    """Cloud TTS -> mp3 -> rate-matched (ffmpeg atempo) trimmed 48 kHz wav; returns duration in seconds."""
    body = tts_provider(provider, text, voice_id)
    with open(mp3, "wb") as fh:
        fh.write(body)
    tempo = max(0.5, min(2.0, 1.0 + rate / 100.0))
    af = "silenceremove=start_periods=1:start_threshold=-42dB:stop_periods=-1:stop_duration=0.14:stop_threshold=-44dB"
    if abs(tempo - 1.0) > 0.01:
        af = f"atempo={tempo:.4f}," + af
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mp3, "-af", af, "-ar", str(SR), "-ac", "1", wav], check=True)
    return len(rd(wav)) / SR


def write_stereo_wav(path, stereo):
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def loudnorm_master(raw_wav, out_wav, out_mp3):
    """Two-pass EBU R128 mastering to -14 LUFS / -1.0 dBTP via ffmpeg loudnorm."""
    measure = subprocess.run(
        [
            FFMPEG, "-hide_banner", "-i", raw_wav,
            "-af", f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}:print_format=json",
            "-f", "null", os.devnull,
        ],
        capture_output=True, text=True, check=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", measure.stderr, re.S)
    if m:
        stats = json.loads(m.group(0))
        af = (
            f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}"
            f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
            f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
            f":offset={stats['target_offset']}:linear=true"
        )
        measured_i = stats.get("output_i")
        measured_tp = stats.get("output_tp")
    else:
        af = f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}"
        measured_i = None
        measured_tp = None
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", raw_wav, "-af", af, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", out_wav], check=True)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", out_wav, "-ar", str(SR), "-ac", "2", "-codec:a", "libmp3lame", "-b:a", "192k", out_mp3], check=True)
    return measured_i, measured_tp


def main():
    script_path, out_wav, out_mp3, workdir = sys.argv[1:5]
    with open(script_path, encoding="utf-8") as fh:
        script = json.load(fh)
    dur = float(script["duration"])
    N = int(SR * dur)
    beats = sorted(script["beats"], key=lambda b: b["start"])
    voice_name = (script.get("audio", {}) or {}).get("voice") or script.get("voice") or "en-US-AndrewNeural"
    mood_name = pick_mood(script)
    mood = MOODS[mood_name]
    phrase_dir = os.path.join(workdir, "phrases")
    os.makedirs(phrase_dir, exist_ok=True)
    rng = np.random.default_rng(int(hashlib.sha256(str(script.get("id", "x")).encode()).hexdigest()[:8], 16) % (2**31))

    # ---------------- narration (mono stem placed dead center, tight inter-beat pacing)
    # "classic" mix keeps the original pacing; "remake" fills each beat window at the
    # narrator's natural pace (measured, not guessed), shapes the voice for broadcast,
    # and exports caption timings that match where the words actually land.
    style = str((script.get("audio", {}) or {}).get("mix") or "classic").lower()
    remake = style == "remake"
    # narration engine: "edge" (default, unchanged), "elevenlabs" or "fish" (configured on this PC)
    provider = str((script.get("audio", {}) or {}).get("provider") or "edge").lower()
    if provider == "edge-tts":
        provider = "edge"
    if provider not in ("edge", "elevenlabs", "fish"):
        raise SystemExit(f"unknown script.audio.provider: {provider}")
    voice_id = (script.get("audio", {}) or {}).get("voiceId")
    voice_mono = np.zeros(N)
    voice_spans = []
    prev_end = 0.0
    for i, beat in enumerate(beats):
        window = beat["end"] - beat["start"]
        say = beat.get("say") or beat.get("line") or ""
        words = len(say.split())

        def voice_for(r):
            if provider == "edge":
                key = hashlib.md5(f"{voice_name}|{r}|{say}".encode()).hexdigest()[:16]
            else:
                key = hashlib.md5(f"{provider}|{voice_id or ''}|{r}|{say}".encode()).hexdigest()[:16]
            mp3 = os.path.join(phrase_dir, f"{key}.mp3")
            wavf = os.path.join(phrase_dir, f"{key}.wav")
            if not os.path.exists(wavf) or os.path.getsize(wavf) < 1000:
                if provider == "edge":
                    dd = asyncio.run(synth(say, voice_name, r, int(beat.get("pitch", 2)), mp3, wavf))
                else:
                    dd = synth_provider(provider, say, voice_id, r, mp3, wavf)
            else:
                dd = len(rd(wavf)) / SR
            return wavf, dd

        if remake:
            # CALM fit (launch film #3, owner direction "let it be calmer"): the natural take at
            # rate 0, pitch eased by an asetrate + atempo pair (duration restored), then only the
            # smallest extra atempo that still fits the beat window - never above calmCap (+10 %).
            acfg = script.get("audio", {}) or {}
            lead = float(acfg.get("lead", 0.02 if i == 0 else 0.05))
            tail = float(acfg.get("tail", 0.05))
            pitch = float(acfg.get("calmPitch", 0.955))          # 0.955 = -0.80 semitone
            cap = float(acfg.get("calmCap", 10.0))
            nat_wav, d0 = voice_for(0)
            avail = max(0.3, window - lead - tail)
            tempo = max(1.0, d0 / avail)
            capped = tempo > 1.0 + cap / 100.0 + 1e-9
            tempo = min(tempo, 1.0 + cap / 100.0)
            ckey = hashlib.md5(f"calm|{pitch:.4f}|{tempo:.4f}|{say}".encode()).hexdigest()[:16]
            wav = os.path.join(phrase_dir, f"calm_{ckey}.wav")
            if not os.path.exists(wav) or os.path.getsize(wav) < 1000:
                af = f"asetrate={SR}*{pitch:.4f},aresample={SR},atempo={1.0 / pitch:.5f}"
                if tempo > 1.0005:
                    af += f",atempo={tempo:.5f}"
                subprocess.run([FFMPEG, "-v", "error", "-y", "-i", nat_wav, "-af", af, "-ac", "1",
                                "-ar", str(SR), "-c:a", "pcm_s16le", wav], check=True)
            d = len(rd(wav)) / SR
            rate = int(round((tempo - 1.0) * 100))
            print(f"    calm fit: natural {d0:.2f}s, tempo {rate:+d}%{' (CAPPED - overruns window)' if capped else ''}, "
                  f"speech {d:.2f}s in {avail:.2f}s avail", file=sys.stderr)
        else:
            # aim slightly brisker than conversational so beats leave <0.25s tail gap
            rate = int(max(4, min(28, round(words / max(window - 0.25, 0.9) / 2.65 * 100 - 100 + 8))))
            d = 0.0
            wav = None
            for bump in range(4):
                r = min(32, rate + bump * 7)
                wav, d = voice_for(r)
                if d <= window - 0.12:
                    break
        v = rd(wav)
        if remake:
            v = voice_eq(v)
        active = np.abs(v) > 0.015
        if active.sum() > 100:
            rms = np.sqrt(np.mean(v[active] ** 2)) + 1e-9
            v = v * (0.115 / rms)
            pk = np.max(np.abs(v))
            if pk > 0.85:
                v *= 0.85 / pk
            if remake:
                # start just after the cut and let the sentence breathe through the beat
                start = beat["start"] + lead
                if i > 0 and start < prev_end + 0.06:
                    start = prev_end + 0.06
                overflow = (start + d) - (beat["end"] - 0.03)
                if overflow > 0.0:
                    start = max(beat["start"] + 0.01, start - min(overflow + 0.01, 0.12))
            else:
                # keep a crisp 0.05-0.10s onset without leaving >0.35s dead air after previous beat
                target_start = beat["start"] + (0.04 if i == 0 else 0.06)
                if i > 0 and target_start - prev_end > 0.32:
                    start = max(prev_end + 0.12, target_start - 0.22)
                else:
                    start = max(prev_end + 0.05 if i > 0 else 0.02, target_start)
                overflow = (start + d) - beat["end"]
                if overflow > 0.08:
                    start = max(prev_end + 0.04 if i > 0 else 0.0, start - min(overflow, 0.2))
            j = min(N, int(start * SR) + len(v))
            si = int(start * SR)
            if j > si:
                voice_mono[si:j] += v[: j - si]
            prev_end = min(dur, start + d)
            voice_spans.append((start, min(dur, start + d)))
        else:
            voice_spans.append((beat["start"], min(dur, beat["start"] + d)))
        print(f"beat {i + 1}/{len(beats)} [{mood_name}/{style}/{provider}] voice {d:.2f}s / {window:.2f}s window rate {rate:+d}%", file=sys.stderr)

    # caption timings follow the spoken words (word share of the spoken segment, plus a
    # beat of extra weight after a full stop) so captions swap when the narrator reaches them
    timing = {
        "id": script.get("id"),
        "duration": dur,
        "mix": style,
        "beats": [
            {
                "index": i,
                "start": beat["start"],
                "end": beat["end"],
                "voice": [round(voice_spans[i][0], 3), round(voice_spans[i][1], 3)],
                "captions": caption_spans(
                    beat.get("captions") or [beat.get("say", "")],
                    voice_spans[i][0],
                    max(0.2, voice_spans[i][1] - voice_spans[i][0]),
                ),
            }
            for i, beat in enumerate(beats)
        ],
    }
    os.makedirs(workdir, exist_ok=True)
    with open(os.path.join(workdir, "timing.json"), "w", encoding="utf-8") as fh:
        json.dump(timing, fh, indent=2)
    if os.environ.get("AUDIO_TIMING_OUT"):
        os.makedirs(os.path.dirname(os.path.abspath(os.environ["AUDIO_TIMING_OUT"])), exist_ok=True)
        with open(os.environ["AUDIO_TIMING_OUT"], "w", encoding="utf-8") as fh:
            json.dump(timing, fh, indent=2)

    voice = np.zeros((N, 2))
    vpk = np.max(np.abs(voice_mono)) + 1e-9
    v_norm = np.tanh(voice_mono / vpk * 1.45) / np.tanh(1.45) * 0.84
    place_stereo(voice, v_norm, 0.0, g=1.0, pan=0.0)

    # ---------------- mood-matched stereo music bed
    bpm = mood["bpm_base"] + (int(hashlib.sha256(str(script["id"]).encode()).hexdigest()[:8], 16) % 7 - 3)
    beat_len = 60.0 / bpm
    bar = beat_len * 4.0
    chords = mood["chords"]
    seq = mood["seq"]
    decay = mood["decay"]

    def pluck(freq, d=0.55):
        n = int(SR * d)
        t = np.arange(n) / SR
        y = (
            np.sin(2 * np.pi * freq * t) * np.exp(-t / decay)
            + 0.30 * np.sin(2 * np.pi * freq * 2.005 * t) * np.exp(-t / (decay * 0.42))
            + 0.08 * np.sin(2 * np.pi * freq * 4.0 * t) * np.exp(-t / (decay * 0.2))
        )
        return y * np.minimum(t / 0.004, 1.0)

    def pad(freq, d):
        n = int(SR * d)
        t = np.arange(n) / SR
        env = np.minimum(t / 0.35, 1.0) * np.minimum((d - t) / 0.45, 1.0)
        return np.sin(2 * np.pi * freq * t) * np.clip(env, 0.0, 1.0)

    def bass(freq, d=0.9):
        n = int(SR * d)
        t = np.arange(n) / SR
        return (np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * freq * 2 * t)) * np.minimum(t / 0.012, 1.0) * np.exp(-t / 0.38)

    def shaker(d=0.065):
        n = int(SR * d)
        t = np.arange(n) / SR
        return bp(rng.standard_normal(n), 5500, 11500) * np.exp(-t / 0.016)

    mus = np.zeros((N, 2))
    for b in range(int(np.ceil(dur / bar)) + 1):
        t0 = b * bar
        notes, root = chords[b % len(chords)]
        # stereo detuned warm pad layer
        if mood["pad_gain"] > 0:
            for ni, nf in enumerate(notes[:3]):
                pan = -0.55 + 0.55 * ni
                place_stereo(mus, pad(nf * 0.999, bar + 0.15), t0, mood["pad_gain"], pan)
                place_stereo(mus, pad(nf * 1.001, bar + 0.15), t0, mood["pad_gain"], -pan)
        for k, (idx, octv, pan) in enumerate(seq):
            note_f = notes[idx % len(notes)] * octv
            place_stereo(mus, pluck(note_f), t0 + k * beat_len / 2.0, 0.26 if k % 2 == 0 else 0.18, pan)
        place_stereo(mus, bass(root), t0, 0.46, 0.0)
        place_stereo(mus, bass(root * 1.5, 0.42), t0 + 2.5 * beat_len, 0.22, 0.0)
        for k in range(8):
            place_stereo(mus, shaker(), t0 + k * beat_len / 2.0, mood["shaker_gain"] * (1.0 if k % 2 else 0.5), 0.38 if k % 2 else -0.38)
    # remake: a fuller bed (audible, not buried) that ducks ~7 dB under speech instead of ~12
    mus *= 0.36 * (1.7 if remake else 1.0)

    # smooth side-chain ducking under speech (keeps music clearly tucked beneath voice)
    env = np.abs(v_norm)
    env = np.convolve(env, np.ones(int(0.08 * SR)) / int(0.08 * SR), "same")
    env = np.convolve(env, np.ones(int(0.20 * SR)) / int(0.20 * SR), "same")
    duck = 1.0 - (0.56 if remake else 0.74) * np.clip(env / 0.045, 0.0, 1.0)
    mus *= duck[:, None]

    # ---------------- subtle stereo ambience + restrained transition SFX
    amb = np.zeros((N, 2))
    tt = np.arange(N) / SR
    l_air = bp(rng.standard_normal(N), 220, 2400) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 4.8)) * 0.032
    r_air = bp(rng.standard_normal(N), 220, 2400) * (0.6 + 0.4 * np.cos(2 * np.pi * tt / 5.3)) * 0.032
    amb[:, 0] += l_air
    amb[:, 1] += r_air

    ev = np.zeros((N, 2))

    def soft_whoosh(d=0.38, lo=420, hi=3600):
        n = int(SR * d)
        t = np.arange(n) / SR
        return bp(rng.standard_normal(n), lo, hi) * np.exp(-((t - 0.52 * d) / (0.26 * d)) ** 2)

    def sub_thump(d=0.45, f0=86, f1=44):
        n = int(SR * d)
        t = np.arange(n) / SR
        ph = 2 * np.pi * (f0 * t + (f1 - f0) * t * t / (2 * d))
        return np.sin(ph) * np.exp(-t / (d * 0.30)) * np.minimum(t / 0.012, 1.0)

    def soft_tick(freq=740, d=0.045):
        n = int(SR * d)
        t = np.arange(n) / SR
        return np.sin(2 * np.pi * freq * t) * np.exp(-t / 0.012) * np.minimum(t / 0.002, 1.0)

    for i, beat in enumerate(beats):
        if i > 0:
            pan = -0.35 if i % 2 else 0.35
            place_stereo(ev, soft_whoosh(), beat["start"] - 0.14, 0.22, pan)
            place_stereo(ev, sub_thump(), beat["start"], 0.18, 0.0)
        caps = beat.get("captions") or []
        if len(caps) > 1:
            share = (beat["end"] - beat["start"]) / len(caps)
            for k in range(1, len(caps)):
                place_stereo(ev, soft_tick(700 + 80 * (k % 2)), beat["start"] + k * share - 0.02, 0.08, 0.2 if k % 2 else -0.2)
    # opening whoosh + soft landing thump
    place_stereo(ev, soft_whoosh(0.42, 320, 3400), 0.01, 0.22, 0.0)
    place_stereo(ev, sub_thump(0.65, 92, 42), 0.0, 0.24, 0.0)

    # ---------------- topic foley layer (restrained, synthesized per topic keywords)
    fol = np.zeros((N, 2))
    foley_kinds = pick_foley(script)
    for kind in foley_kinds:
        env_bed = np.minimum(tt / 0.3, 1.0) * np.minimum((dur - tt) / 0.4, 1.0)
        if kind == "zipper":
            # brass teeth chattering past the slider: fine metallic ticks ~16 per second
            n_c = int(0.03 * SR)
            tc = np.arange(n_c) / SR
            tick = bp(rng.standard_normal(n_c), 1500, 6500) * np.exp(-tc / 0.007) * np.minimum(tc / 0.001, 1.0)
            tz = 0.3
            while tz < dur - 0.3:
                place_stereo(fol, tick, tz, 0.05 * (0.7 + 0.3 * float(rng.random())), -0.3 + 0.6 * float(rng.random()))
                tz += 0.062
        elif kind == "velcro":
            # hook-and-loop rip: bright crackle of pops in short bursts (~24 pops/s)
            n_c = int(0.022 * SR)
            tc = np.arange(n_c) / SR
            pop = bp(rng.standard_normal(n_c), 1900, 6200) * np.exp(-tc / 0.0045) * np.minimum(tc / 0.0008, 1.0)
            tv = 0.35
            burst_phase = 0.0
            while tv < dur - 0.35:
                burst_phase = (tv - 0.35) % 1.9
                env = 0.55 + 0.45 * np.sin(np.pi * burst_phase / 1.9)
                place_stereo(fol, pop, tv, 0.035 * env * (0.65 + 0.35 * float(rng.random())), -0.28 + 0.56 * float(rng.random()))
                tv += 0.043
        elif kind == "recoil":
            # pull-cord starter: a faint pawl-over-notch tick wheel, slow and dry (tucked well under voice)
            n_c = int(0.03 * SR)
            tc = np.arange(n_c) / SR
            tick = bp(rng.standard_normal(n_c), 1400, 5200) * np.exp(-tc / 0.006) * np.minimum(tc / 0.001, 1.0)
            tick += 0.5 * np.sin(2 * np.pi * 620 * tc) * np.exp(-tc / 0.008)
            tv = 0.38
            k = 0
            while tv < dur - 0.35:
                place_stereo(fol, tick, tv, 0.030 * (0.65 + 0.35 * float(rng.random())), -0.22 + 0.44 * (k % 2))
                tv += 0.085
                k += 1
        elif kind == "can":
            # soda can: a thin pressurised-air shimmer that swells and fades like a far-off fizz
            air = bp(rng.standard_normal(N), 3200, 9500) * (0.55 + 0.45 * np.sin(2 * np.pi * tt / 2.7)) * env_bed
            place_stereo(fol, air, 0.0, 0.018, -0.3)
            place_stereo(fol, bp(rng.standard_normal(N), 3600, 10000) * (0.55 + 0.45 * np.cos(2 * np.pi * tt / 3.1 + 0.8)) * env_bed, 0.0, 0.018, 0.3)
        elif kind == "led":
            # lit LED on the bench: a faint warm 100/200 Hz ribbon with a soft high sheen, tucked well under the voice
            humd = 0.5 * np.sin(2 * np.pi * 100.0 * tt) + 0.22 * np.sin(2 * np.pi * 200.0 * tt + 0.4) + 0.1 * np.sin(2 * np.pi * 300.0 * tt + 1.0)
            humd = humd * (0.7 + 0.3 * np.sin(2 * np.pi * 0.8 * tt)) * env_bed
            place_stereo(fol, humd, 0.0, 0.012, 0.0)
            place_stereo(fol, bp(rng.standard_normal(N), 5200, 11000) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 2.6)) * env_bed, 0.0, 0.006, -0.3)
            place_stereo(fol, bp(rng.standard_normal(N), 5600, 11500) * (0.6 + 0.4 * np.cos(2 * np.pi * tt / 3.2 + 0.5)) * env_bed, 0.0, 0.006, 0.3)
        elif kind == "fireworks":
            # night launch field: soft low breeze with a faint far-off sizzle hanging in the air
            place_stereo(fol, bp(rng.standard_normal(N), 90, 680) * (0.65 + 0.35 * np.sin(2 * np.pi * tt / 4.3)) * env_bed, 0.0, 0.045, -0.3)
            place_stereo(fol, bp(rng.standard_normal(N), 110, 780) * (0.65 + 0.35 * np.cos(2 * np.pi * tt / 5.1 + 0.6)) * env_bed, 0.0, 0.045, 0.3)
            siz = bp(rng.standard_normal(N), 3800, 9200) * (0.5 + 0.5 * np.sin(2 * np.pi * tt / 1.3)) * env_bed
            place_stereo(fol, siz, 0.0, 0.007, 0.0)
        elif kind == "heart":
            # ward room tone: a soft far-off "lub-dub" pulse bed under a faint room air, well under the voice
            n_b = int(0.34 * SR)
            tb = np.arange(n_b) / SR
            lub = np.sin(2 * np.pi * (62 - 18 * tb / 0.34) * tb) * np.exp(-tb / 0.075) * np.minimum(tb / 0.006, 1.0)
            dub = np.sin(2 * np.pi * (80 - 24 * tb / 0.34) * tb) * np.exp(-tb / 0.055) * np.minimum(tb / 0.005, 1.0)
            tbp = 0.45
            while tbp < dur - 0.5:
                place_stereo(fol, lub, tbp, 0.045, 0.0)
                place_stereo(fol, dub, tbp + 0.24, 0.030, 0.0)
                tbp += 0.92
            place_stereo(fol, bp(rng.standard_normal(N), 240, 1900) * (0.7 + 0.3 * np.sin(2 * np.pi * tt / 5.2)) * env_bed, 0.0, 0.012, -0.25)
            place_stereo(fol, bp(rng.standard_normal(N), 260, 2100) * (0.7 + 0.3 * np.cos(2 * np.pi * tt / 5.9 + 0.5)) * env_bed, 0.0, 0.012, 0.25)
        elif kind == "defrost":
            # cold-morning rear window: a faint heater-grid hum (100/200 Hz) under a whisper of cold air,
            # with sparse frost crackles ticking as the glass warms
            grid_hum = (0.5 * np.sin(2 * np.pi * 100.0 * tt) + 0.24 * np.sin(2 * np.pi * 200.0 * tt + 0.4)
                        + 0.08 * np.sin(2 * np.pi * 300.0 * tt + 1.0)) * (0.72 + 0.28 * np.sin(2 * np.pi * 0.9 * tt)) * env_bed
            place_stereo(fol, grid_hum, 0.0, 0.013, 0.0)
            place_stereo(fol, bp(rng.standard_normal(N), 420, 2600) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 4.1)) * env_bed, 0.0, 0.010, -0.3)
            place_stereo(fol, bp(rng.standard_normal(N), 460, 2800) * (0.6 + 0.4 * np.cos(2 * np.pi * tt / 4.7 + 0.7)) * env_bed, 0.0, 0.010, 0.3)
            n_f = int(0.012 * SR)
            tf_ = np.arange(n_f) / SR
            fpop = bp(rng.standard_normal(n_f), 2600, 9000) * np.exp(-tf_ / 0.0022) * np.minimum(tf_ / 0.0004, 1.0)
            tc_ = 0.42
            while tc_ < dur - 0.4:
                place_stereo(fol, fpop, tc_, 0.016 * (0.5 + 0.5 * float(rng.random())), -0.45 + 0.9 * float(rng.random()))
                tc_ += 0.16 + 0.5 * float(rng.random())
        elif kind == "hum":
            wob = 1.0 + 0.04 * np.sin(2 * np.pi * 5.2 * tt)
            bed = 0.5 * np.sin(2 * np.pi * 58.0 * tt) + 0.28 * np.sin(2 * np.pi * 116.0 * tt + 0.4) + 0.12 * np.sin(2 * np.pi * 174.0 * tt + 1.1)
            bed = (bed + 0.3 * bp(rng.standard_normal(N), 160, 900)) * wob * env_bed
            place_stereo(fol, bed, 0.0, 0.022, 0.0)
        elif kind == "water":
            n = bp(rng.standard_normal(N), 260, 2600) * (0.55 + 0.45 * np.sin(2 * np.pi * tt / 3.4)) * env_bed
            place_stereo(fol, n, 0.0, 0.05, -0.45)
            place_stereo(fol, bp(rng.standard_normal(N), 280, 2800) * (0.55 + 0.45 * np.sin(2 * np.pi * tt / 3.9 + 1.4)) * env_bed, 0.0, 0.05, 0.45)
        elif kind == "rail":
            step = beat_len * 2.0
            tclk = 0.35
            k = 0
            n_c = int(0.09 * SR)
            while tclk < dur - 0.3:
                for off, g in ((0.0, 1.0), (0.11, 0.72)):
                    tc = np.arange(n_c) / SR
                    clk = bp(rng.standard_normal(n_c), 180, 900) * np.exp(-tc / 0.016) + 0.5 * sub_thump(0.16, 120, 60)[:n_c]
                    place_stereo(fol, clk * np.minimum(tc / 0.002, 1.0), tclk + off, 0.07 * g, -0.25 + 0.5 * (k % 2))
                tclk += step
                k += 1
        elif kind == "tap":
            ttap = 0.4
            k = 0
            n_t = int(0.05 * SR)
            t_t = np.arange(n_t) / SR
            tap = np.sin(2 * np.pi * (1500 - 700 * t_t / 0.05) * t_t) * np.exp(-t_t / 0.010) * np.minimum(t_t / 0.0015, 1.0)
            while ttap < dur - 0.2:
                place_stereo(fol, tap, ttap, 0.045, 0.35 if k % 2 else -0.35)
                ttap += beat_len * 2.0
                k += 1
        elif kind == "electric":
            buzz = (0.45 * np.sin(2 * np.pi * 100 * tt) + 0.22 * np.sin(2 * np.pi * 200 * tt + 0.3)) * (0.65 + 0.35 * np.sin(2 * np.pi * 7.5 * tt))
            crack = np.zeros(N)
            idx = rng.integers(0, N, 26)
            crack[idx] = rng.uniform(-1, 1, 26)
            crack = bp(crack, 1800, 7000) * 0.6
            place_stereo(fol, (buzz + crack) * env_bed, 0.0, 0.02, 0.0)
        elif kind == "door":
            # shop door closer: a soft hydraulic hush of oil metering through the valve, slow and even,
            # with a faint mechanical latch tick far apart (tucked well under the voice)
            place_stereo(fol, bp(rng.standard_normal(N), 240, 1500) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 3.6)) * env_bed, 0.0, 0.022, -0.25)
            place_stereo(fol, bp(rng.standard_normal(N), 260, 1700) * (0.6 + 0.4 * np.cos(2 * np.pi * tt / 4.2 + 0.5)) * env_bed, 0.0, 0.022, 0.25)
            n_l = int(0.05 * SR)
            tl = np.arange(n_l) / SR
            latch = bp(rng.standard_normal(n_l), 900, 4200) * np.exp(-tl / 0.008) + 0.6 * np.sin(2 * np.pi * (720 - 260 * tl / 0.05) * tl) * np.exp(-tl / 0.012)
            latch *= np.minimum(tl / 0.001, 1.0)
            ts_ = 1.05
            while ts_ < dur - 0.4:
                place_stereo(fol, latch, ts_, 0.030, -0.15 + 0.3 * float(rng.random()))
                ts_ += 2.15
        elif kind == "clickpen":
            # desk room tone only: a soft, slightly dry air under the voice (tucked well under it)
            place_stereo(fol, bp(rng.standard_normal(N), 220, 2000) * (0.72 + 0.28 * np.sin(2 * np.pi * tt / 5.9)) * env_bed, 0.0, 0.022, -0.22)
            place_stereo(fol, bp(rng.standard_normal(N), 240, 2200) * (0.72 + 0.28 * np.cos(2 * np.pi * tt / 6.4 + 0.4)) * env_bed, 0.0, 0.022, 0.22)
        elif kind == "differential":
            # garage floor: a low rolling hum (tyres whirring on a far road) under quiet room air
            roll = (0.5 * np.sin(2 * np.pi * 64.0 * tt) + 0.22 * np.sin(2 * np.pi * 128.0 * tt + 0.5)) * (0.72 + 0.28 * np.sin(2 * np.pi * 0.7 * tt)) * env_bed
            place_stereo(fol, roll, 0.0, 0.020, 0.0)
            place_stereo(fol, bp(rng.standard_normal(N), 180, 1500) * (0.7 + 0.3 * np.sin(2 * np.pi * tt / 4.6)) * env_bed, 0.0, 0.020, -0.24)
            place_stereo(fol, bp(rng.standard_normal(N), 240, 1700) * (0.7 + 0.3 * np.cos(2 * np.pi * tt / 5.3 + 0.5)) * env_bed, 0.0, 0.020, 0.24)
            whir = bp(rng.standard_normal(N), 320, 900) * (0.55 + 0.45 * np.sin(2 * np.pi * 8.5 * tt)) * env_bed
            place_stereo(fol, whir, 0.0, 0.010, 0.0)
        elif kind == "atm":
            # vault-room air + low dispenser roller hum under the voice (tucked well under it)
            roll = (0.5 * np.sin(2 * np.pi * 58.0 * tt) + 0.2 * np.sin(2 * np.pi * 116.0 * tt + 0.4)) * (0.72 + 0.28 * np.sin(2 * np.pi * 0.6 * tt)) * env_bed
            place_stereo(fol, roll, 0.0, 0.018, 0.0)
            place_stereo(fol, bp(rng.standard_normal(N), 200, 1600) * (0.7 + 0.3 * np.sin(2 * np.pi * tt / 5.2)) * env_bed, 0.0, 0.020, -0.22)
            place_stereo(fol, bp(rng.standard_normal(N), 260, 1800) * (0.7 + 0.3 * np.cos(2 * np.pi * tt / 5.8 + 0.35)) * env_bed, 0.0, 0.020, 0.22)
            whir = bp(rng.standard_normal(N), 300, 850) * (0.55 + 0.45 * np.sin(2 * np.pi * 7.5 * tt)) * env_bed
            place_stereo(fol, whir, 0.0, 0.009, 0.0)
        elif kind == "room":
            place_stereo(fol, bp(rng.standard_normal(N), 180, 1800) * (0.7 + 0.3 * np.sin(2 * np.pi * tt / 5.5)) * env_bed, 0.0, 0.03, -0.2)
            place_stereo(fol, bp(rng.standard_normal(N), 200, 2000) * (0.7 + 0.3 * np.cos(2 * np.pi * tt / 6.1)) * env_bed, 0.0, 0.03, 0.2)

    # ---------------- beat-synced accent cues (short, quiet, topic-flavoured)
    cue_list = foley_cues(script, beats)
    for ct, ckind, cgain, cpan in cue_list:
        g = cgain / 0.5
        if ckind == "tap":
            n_c = int(0.075 * SR)
            tc = np.arange(n_c) / SR
            cue = np.sin(2 * np.pi * (1900 - 950 * tc / 0.075) * tc) * np.exp(-tc / 0.012)
            cue += 0.4 * bp(rng.standard_normal(n_c), 1800, 6500) * np.exp(-tc / 0.006)
            cue *= np.minimum(tc / 0.0012, 1.0)
            place_stereo(fol, cue, ct, 0.12 * g, cpan)
        elif ckind == "spark":
            n_c = int(0.14 * SR)
            tc = np.arange(n_c) / SR
            crack = bp(rng.standard_normal(n_c), 2200, 9000) * np.exp(-tc / 0.024) * (0.55 + 0.45 * np.sin(2 * np.pi * 95 * tc))
            zipf = np.sin(2 * np.pi * (2400 - 1500 * tc / 0.14) * tc) * np.exp(-tc / 0.018) * 0.45
            cue = (crack + zipf) * np.minimum(tc / 0.002, 1.0)
            place_stereo(fol, cue, ct, 0.14 * g, cpan)
        elif ckind == "drop":
            n_c = int(0.13 * SR)
            tc = np.arange(n_c) / SR
            cue = np.sin(2 * np.pi * (480 + 620 * tc / 0.13) * tc) * np.exp(-tc / 0.028) * np.minimum(tc / 0.004, 1.0)
            cue += 0.25 * bp(rng.standard_normal(n_c), 900, 4200) * np.exp(-tc / 0.03)
            place_stereo(fol, cue, ct, 0.13 * g, cpan)
        elif ckind == "clack":
            n_c = int(0.15 * SR)
            tc = np.arange(n_c) / SR
            cue = bp(rng.standard_normal(n_c), 160, 1100) * np.exp(-tc / 0.02)
            cue += 0.7 * np.sin(2 * np.pi * (112 - 48 * tc / 0.15) * tc) * np.exp(-tc / 0.05)
            cue *= np.minimum(tc / 0.002, 1.0)
            place_stereo(fol, cue, ct, 0.14 * g, cpan)
        elif ckind == "swell":
            place_stereo(fol, soft_whoosh(0.32, 380, 3200), ct - 0.16, 0.16 * g, cpan)
        elif ckind == "glow":
            # LED lamp catching: a soft warm swell — a rising triad with an airy shimmer on top
            n_c = int(0.62 * SR)
            tc = np.arange(n_c) / SR
            env_g = np.minimum(tc / 0.10, 1.0) * np.exp(-np.maximum(tc - 0.14, 0) / 0.19)
            sw = (0.55 * np.sin(2 * np.pi * 330.0 * tc) + 0.36 * np.sin(2 * np.pi * 494.0 * tc + 0.3)
                  + 0.28 * np.sin(2 * np.pi * 660.0 * tc + 0.7) + 0.12 * np.sin(2 * np.pi * 990.0 * tc + 1.1))
            air = 0.35 * bp(rng.standard_normal(n_c), 2600, 7800)
            cue = (sw + air) * env_g
            place_stereo(fol, cue, ct, 0.10 * g, cpan)
        elif ckind == "shock":
            # defibrillator discharge: a capacitor thump with a bright crackling arc on top
            n_c = int(0.52 * SR)
            tc = np.arange(n_c) / SR
            f = 150.0 * np.exp(-tc / 0.055) + 46.0
            thump = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tc / 0.12)
            crack = bp(rng.standard_normal(n_c), 1500, 9500) * np.exp(-tc / 0.032) * (0.6 + 0.4 * np.sin(2 * np.pi * 120 * tc))
            buzz = bp(rng.standard_normal(n_c), 700, 3600) * np.exp(-tc / 0.085) * (0.5 + 0.5 * np.sin(2 * np.pi * 170 * tc))
            cue = (0.9 * thump + 0.42 * crack + 0.18 * buzz) * np.minimum(tc / 0.0015, 1.0)
            place_stereo(fol, cue, ct, 0.17 * g, cpan)
        elif ckind == "pulse":
            # patient monitor: a short clean QRS beep
            n_c = int(0.17 * SR)
            tc = np.arange(n_c) / SR
            envp = np.minimum(tc / 0.004, 1.0) * np.exp(-np.maximum(tc - 0.07, 0) / 0.024) * (tc < 0.16)
            beep = (np.sin(2 * np.pi * 880 * tc) + 0.22 * np.sin(2 * np.pi * 1760 * tc)) * envp
            place_stereo(fol, beep, ct, 0.05 * g, cpan)
        elif ckind == "boom":
            # far-off firework break: a round low thump, a short airy crack and a soft rumble tail
            n_c = int(1.15 * SR)
            tc = np.arange(n_c) / SR
            f = 46.0 + 64.0 * np.exp(-tc / 0.5)
            thump = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tc / 0.24)
            crack = bp(rng.standard_normal(n_c), 520, 4200) * np.exp(-tc / 0.036)
            rumble = bp(rng.standard_normal(n_c), 55, 260) * np.exp(-tc / 0.36)
            cue = (0.9 * thump + 0.5 * crack + 0.75 * rumble) * np.minimum(tc / 0.004, 1.0)
            place_stereo(fol, cue, ct, 0.17 * g, cpan)
        elif ckind == "fizz":
            # burning time-fuse: a thin dry sizzle with fine spits
            n_c = int(0.95 * SR)
            tc = np.arange(n_c) / SR
            envf = np.minimum(tc / 0.06, 1.0) * np.minimum((0.95 - tc) / 0.35, 1.0)
            sp = np.zeros(n_c)
            for _ in range(34):
                i0 = int(rng.uniform(0.0, 0.86) * SR)
                nn = min(int(0.012 * SR), n_c - i0)
                ts = np.arange(nn) / SR
                sp[i0:i0 + nn] += rng.uniform(0.3, 1.0) * bp(rng.standard_normal(nn), 2400, 8000) * np.exp(-ts / 0.003)
            cue = (bp(rng.standard_normal(n_c), 3600, 9500) * (0.6 + 0.4 * np.sin(2 * np.pi * 13 * tc)) + 0.9 * sp) * envf
            place_stereo(fol, cue, ct, 0.085 * g, cpan)
        elif ckind == "tune":
            # car radio catching a station: a short burst of band-limited static resolving into a soft tone
            n_c = int(0.42 * SR)
            tc = np.arange(n_c) / SR
            envt = np.minimum(tc / 0.02, 1.0) * np.exp(-np.maximum(tc - 0.10, 0) / 0.11)
            stat = bp(rng.standard_normal(n_c), 1300, 5200) * (0.55 + 0.45 * np.sin(2 * np.pi * 37 * tc)) * (tc < 0.24)
            tone = (np.sin(2 * np.pi * 523.25 * tc) + 0.35 * np.sin(2 * np.pi * 659.25 * tc + 0.4)) * np.minimum(tc / 0.03, 1.0) * np.exp(-np.maximum(tc - 0.14, 0) / 0.12)
            place_stereo(fol, 0.62 * stat * envt + 0.34 * tone, ct, 0.10 * g, cpan)
        elif ckind == "scratch":
            # a fingernail dragging across cold glass: a dry, thin, bright scrape with a tiny tick at the start
            n_c = int(0.22 * SR)
            tc = np.arange(n_c) / SR
            envc = np.minimum(tc / 0.012, 1.0) * np.exp(-np.maximum(tc - 0.05, 0) / 0.045)
            scrape = bp(rng.standard_normal(n_c), 3200, 9800) * (0.6 + 0.4 * np.sin(2 * np.pi * 140 * tc)) * envc
            tick = np.sin(2 * np.pi * 4200 * tc) * np.exp(-tc / 0.006) * 0.5
            place_stereo(fol, scrape + tick, ct, 0.085 * g, cpan)
        elif ckind == "relay":
            # a small electromechanical relay: a tight pre-click, a 45 ms armature clack, and a low thunk as the contact lands
            n_c = int(0.30 * SR)
            tc = np.arange(n_c) / SR
            cue = np.zeros(n_c)
            for off, gg, fr in ((0.0, 0.7, 2600.0), (0.045, 1.0, 1700.0)):
                tp_ = tc - off
                m = tp_ >= 0
                cl = (0.6 * np.sin(2 * np.pi * fr * tp_) + 0.4 * np.sin(2 * np.pi * fr * 1.87 * tp_)) * np.exp(-np.maximum(tp_, 0) / 0.011)
                cl += 0.6 * bp(rng.standard_normal(n_c), 1100, 6000) * np.exp(-np.maximum(tp_, 0) / 0.004)
                cue += gg * cl * m
            cue += 0.8 * np.sin(2 * np.pi * (150 - 90 * tc / 0.30) * tc) * np.exp(-tc / 0.035) * (tc >= 0.045)
            cue *= np.minimum(tc / 0.001, 1.0)
            place_stereo(fol, cue, ct, 0.12 * g, cpan)
        elif ckind == "chime":
            # the music coming back through the rear glass: a soft two-note electric-piano dyad
            n_c = int(1.10 * SR)
            tc = np.arange(n_c) / SR
            cue = np.zeros(n_c)
            for off, fr, gg in ((0.0, 523.25, 1.0), (0.0, 659.25, 0.55), (0.16, 783.99, 0.8), (0.16, 1046.5, 0.3)):
                tp_ = tc - off
                m = tp_ >= 0
                note = (np.sin(2 * np.pi * fr * tp_) + 0.28 * np.sin(2 * np.pi * fr * 2.0 * tp_) * np.exp(-tp_ / 0.12)
                        + 0.10 * np.sin(2 * np.pi * fr * 3.01 * tp_)) * np.exp(-tp_ / 0.36) * np.minimum(tp_ / 0.006, 1.0)
                cue += gg * note * m
            place_stereo(fol, cue, ct, 0.075 * g, cpan)

    # ---------------- remake: cut whooshes/hits punch at the mix level, word-timed accents
    if remake:
        ev *= 1.9
        fol *= 2.0
        extra = remake_cues(script, beats, voice_spans)
        for ct, ckind, cgain, cpan in extra:
            g = cgain / 0.5
            if ckind == "tap":
                n_c = int(0.075 * SR)
                tc = np.arange(n_c) / SR
                cue = np.sin(2 * np.pi * (1900 - 950 * tc / 0.075) * tc) * np.exp(-tc / 0.012)
                cue += 0.4 * bp(rng.standard_normal(n_c), 1800, 6500) * np.exp(-tc / 0.006)
                cue *= np.minimum(tc / 0.0012, 1.0)
                place_stereo(fol, cue, ct, 0.16 * g, cpan)
            elif ckind == "zip":
                n_c = int(0.24 * SR)
                tc = np.arange(n_c) / SR
                sweep = 320.0 + (1500.0 * (tc / 0.24) ** 1.6)
                cue = np.sin(2 * np.pi * np.cumsum(sweep) / SR) * np.exp(-tc / 0.085) * 0.8
                cue += 0.35 * bp(rng.standard_normal(n_c), 1400, 5200) * np.exp(-tc / 0.05)
                cue *= np.minimum(tc / 0.004, 1.0)
                place_stereo(fol, cue, ct, 0.15 * g, cpan)
            elif ckind == "rip":
                # short rising "rrrrip": crackle train whose pops speed up, then a snap at the end
                n_c = int(0.42 * SR)
                tc = np.arange(n_c) / SR
                cue = np.zeros(n_c)
                tp = 0.0
                while tp < 0.36:
                    i0 = int(tp * SR)
                    nn = int(0.02 * SR)
                    tt_ = np.arange(nn) / SR
                    pp = bp(rng.standard_normal(nn), 2000, 6400) * np.exp(-tt_ / 0.004) * np.minimum(tt_ / 0.0008, 1.0)
                    m = min(nn, n_c - i0)
                    if m > 0:
                        cue[i0:i0 + m] += pp[:m] * (0.35 + 0.65 * tp / 0.36) * 0.9
                    tp += max(0.012, 0.034 * (1.0 - 0.55 * tp / 0.36))
                snap = bp(rng.standard_normal(n_c), 900, 4200) * np.exp(-np.maximum(tc - 0.36, 0) / 0.018) * (tc >= 0.36)
                cue = (cue + 0.9 * snap) * np.minimum(tc / 0.004, 1.0)
                place_stereo(fol, cue, ct, 0.15 * g, cpan)
            elif ckind == "ping":
                n_c = int(0.30 * SR)
                tc = np.arange(n_c) / SR
                cue = (np.sin(2 * np.pi * 2093 * tc) * np.exp(-tc / 0.07) + 0.45 * np.sin(2 * np.pi * 3136 * tc) * np.exp(-tc / 0.045)
                       + 0.2 * np.sin(2 * np.pi * 4186 * tc) * np.exp(-tc / 0.03))
                cue *= np.minimum(tc / 0.002, 1.0)
                place_stereo(fol, cue, ct, 0.12 * g, cpan)
            elif ckind == "spark":
                n_c = int(0.14 * SR)
                tc = np.arange(n_c) / SR
                crack = bp(rng.standard_normal(n_c), 2200, 9000) * np.exp(-tc / 0.024) * (0.55 + 0.45 * np.sin(2 * np.pi * 95 * tc))
                zipf = np.sin(2 * np.pi * (2400 - 1500 * tc / 0.14) * tc) * np.exp(-tc / 0.018) * 0.45
                cue = (crack + zipf) * np.minimum(tc / 0.002, 1.0)
                place_stereo(fol, cue, ct, 0.16 * g, cpan)
            elif ckind == "clink":
                n_c = int(0.34 * SR)
                tc = np.arange(n_c) / SR
                cue = np.zeros(n_c)
                for fi, ai, di in ((2310.0, 1.0, 0.11), (3670.0, 0.6, 0.075), (5480.0, 0.38, 0.05), (7120.0, 0.22, 0.035)):
                    cue += ai * np.sin(2 * np.pi * fi * tc) * np.exp(-tc / di)
                cue += 0.3 * bp(rng.standard_normal(n_c), 2500, 9000) * np.exp(-tc / 0.004)
                cue *= np.minimum(tc / 0.001, 1.0)
                place_stereo(fol, cue, ct, 0.11 * g, cpan)
            elif ckind == "clack":
                # pawl tip dropping over a cup notch: two dry metallic clicks 90 ms apart
                n_c = int(0.30 * SR)
                tc = np.arange(n_c) / SR
                cue = np.zeros(n_c)
                for off, gg, fr in ((0.0, 1.0, 1750.0), (0.09, 0.7, 1520.0)):
                    tp_ = tc - off
                    m = tp_ >= 0
                    cl = (0.7 * np.sin(2 * np.pi * fr * tp_) + 0.35 * np.sin(2 * np.pi * fr * 2.31 * tp_)) * np.exp(-np.maximum(tp_, 0) / 0.014)
                    cl += 0.55 * bp(rng.standard_normal(n_c), 900, 5200) * np.exp(-np.maximum(tp_, 0) / 0.005)
                    cue += gg * cl * m
                cue *= np.minimum(tc / 0.0012, 1.0)
                place_stereo(fol, cue, ct, 0.12 * g, cpan)
            elif ckind == "whir":
                # short rope-zip / pulley whirr: a rising comb buzz with ratchet flutter
                n_c = int(0.30 * SR)
                tc = np.arange(n_c) / SR
                sweep = 180.0 + 520.0 * (tc / 0.30) ** 1.3
                cue = np.sin(2 * np.pi * np.cumsum(sweep) / SR) * (0.6 + 0.4 * np.sin(2 * np.pi * 46 * tc))
                cue += 0.5 * bp(rng.standard_normal(n_c), 700, 3600) * (0.5 + 0.5 * np.sin(2 * np.pi * 46 * tc))
                cue *= np.exp(-((tc - 0.12) / 0.11) ** 2)
                place_stereo(fol, cue, ct, 0.10 * g, cpan)
            elif ckind == "pop":
                # the scored lid cracking under the nose: a tiny bright snap then a low "pff"
                n_c = int(0.22 * SR)
                tc = np.arange(n_c) / SR
                snap = bp(rng.standard_normal(n_c), 1700, 7500) * np.exp(-tc / 0.006)
                body = np.sin(2 * np.pi * (420 - 220 * tc / 0.22) * tc) * np.exp(-tc / 0.030)
                cue = (0.85 * snap + 0.55 * body + 0.2 * bp(rng.standard_normal(n_c), 500, 2400) * np.exp(-tc / 0.06))
                cue *= np.minimum(tc / 0.0012, 1.0)
                place_stereo(fol, cue, ct, 0.14 * g, cpan)
            elif ckind == "hiss":
                # gas venting through the cracked score: bright noise with a fast attack and a soft tail
                n_c = int(0.75 * SR)
                tc = np.arange(n_c) / SR
                envh = np.minimum(tc / 0.035, 1.0) * np.exp(-np.maximum(tc - 0.10, 0) / 0.20)
                cue = bp(rng.standard_normal(n_c), 3000, 10500) * envh
                cue += 0.22 * bp(rng.standard_normal(n_c), 900, 2600) * envh
                place_stereo(fol, cue, ct, 0.16 * g, cpan)

    # ---------------- mix + fade + two-pass EBU R128 mastering
    mg = {"mus": 0.90, "amb": 0.90, "ev": 0.95, "fol": 1.25} if remake else {"mus": 0.65, "amb": 0.65, "ev": 0.55, "fol": 0.85}
    # optional script.audio.musicGain scales the music bed only (default 1.0 = unchanged)
    music_gain = max(0.0, min(2.0, float((script.get("audio", {}) or {}).get("musicGain", 1.0))))
    mg["mus"] *= music_gain
    mix = voice * 1.0 + mus * mg["mus"] + amb * mg["amb"] + ev * mg["ev"] + fol * mg["fol"]
    if remake:
        # widen the bed and effects (voice is centred, so mid is untouched)
        mid = (mix[:, 0] + mix[:, 1]) * 0.5
        side = (mix[:, 0] - mix[:, 1]) * 0.5 * 1.7
        mix[:, 0] = mid + side
        mix[:, 1] = mid - side
    fi = int(0.08 * SR)
    mix[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    fo = int(0.28 * SR)
    mix[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    pk = np.max(np.abs(mix)) + 1e-9
    if pk > 0.96:
        mix *= 0.96 / pk

    os.makedirs(os.path.dirname(out_wav), exist_ok=True)
    os.makedirs(os.path.dirname(out_mp3), exist_ok=True)
    raw_wav = os.path.join(workdir, "raw_mix.wav")
    write_stereo_wav(raw_wav, mix)
    measured_i, measured_tp = loudnorm_master(raw_wav, out_wav, out_mp3)
    try:
        os.remove(raw_wav)
    except OSError:
        pass

    rms_db = lambda x: round(float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)), 1)
    extra_kinds = sorted(set(k for _, k, _, _ in extra)) if remake else []
    print(json.dumps({
        "duration": dur,
        "channels": 2,
        "mix": style,
        "provider": provider,
        "mode": "calm",
        "mood": mood_name,
        "bpm": bpm,
        "lufs": float(measured_i) if measured_i not in (None, "-inf", "inf") else TARGET_LUFS,
        "true_peak_db": float(measured_tp) if measured_tp not in (None, "-inf", "inf") else TARGET_TP,
        "peak_db": round(float(20 * np.log10(np.max(np.abs(mix)) + 1e-9)), 2),
        "voice_db": rms_db(voice),
        "music_db": rms_db(mus * mg["mus"]),
        "music_gain": music_gain,
        "sfx_db": rms_db(ev * mg["ev"]),
        "foley": foley_kinds,
        "foley_cues": len(cue_list) + (len(extra) if remake else 0),
        "foley_cue_kinds": sorted(set(k for _, k, _, _ in cue_list) | set(extra_kinds)),
        "foley_db": rms_db(fol * mg["fol"]),
        "voice_spans": [[round(a, 2), round(b, 2)] for a, b in voice_spans],
    }))


if __name__ == "__main__":
    main()
