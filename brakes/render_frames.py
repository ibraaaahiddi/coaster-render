"""Resumable local driver: render a frame range of the brakes film with Blender (Cycles, CPU).

    python coaster\\render_frames.py --frames 0-1079 --out coaster\\render\\raw
    python coaster\\render_frames.py --frames 0-1079 --chunk 8 --samples 16 --adaptive 0.04 \\
        --min-samples 4 --bounces 4,2,2,0,0 --prefilter FAST --threads 8

Environment:
    BLENDER          path to blender.exe
    COASTER_ASSETS   optional asset root override (passed through to build_scene.py)
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BLENDER = r"C:\Users\User\kaggle-video\blender\blender-4.5.9-windows-x64\blender.exe"

CUTS = [
    (0, 60, "S1"), (60, 126, "S2"), (126, 180, "S3"), (180, 222, "S4"),
    (222, 270, "S5"), (270, 342, "S6"), (342, 390, "S7"), (390, 414, "S8"),
    (414, 462, "S9"), (462, 504, "S10"), (504, 558, "S11"), (558, 642, "S12"),
    (642, 678, "S13"), (678, 726, "S14"), (726, 772, "S15"), (772, 852, "S16"),
    (852, 960, "S17"), (960, 1080, "S18"),
]


def shot_at(frame):
    for f0, f1, name in CUTS:
        if f0 <= frame < f1:
            return name
    raise ValueError("frame %d out of range 0..1079" % frame)


def parse_spec(spec):
    out = []
    for tok in spec.replace(" ", "").split(","):
        if not tok:
            continue
        if "-" in tok:
            a, b = tok.split("-", 1)
            step = 1
            if ":" in b:
                b, step = b.split(":", 1)
            out.extend(range(int(a), int(b) + 1, int(step)))
        else:
            out.append(int(tok))
    return out


def raw_name(frame):
    return "f%04d_%s.png" % (frame, shot_at(frame))


def missing_raw(frame, out_dir):
    n = raw_name(frame)
    return [] if os.path.exists(os.path.join(out_dir, n)) else [n]


def log(out_dir, msg):
    line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    with open(os.path.join(out_dir, "render.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="render_frames.py")
    ap.add_argument("--frames", default="0-1079")
    ap.add_argument("--out", default=os.path.join(HERE, "render", "raw"))
    ap.add_argument("--chunk", type=int, default=8, help="frames per Blender process")
    ap.add_argument("--percent", type=int, default=100)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--adaptive", type=float, default=0.04)
    ap.add_argument("--min-samples", type=int, default=4)
    ap.add_argument("--bounces", default="4,2,2,0,0")
    ap.add_argument("--prefilter", default="FAST")
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--blender", default=os.environ.get("BLENDER", DEFAULT_BLENDER))
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-render frames whose raw file exists")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    frames = parse_spec(args.frames)
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    todo = []
    for f in frames:
        if args.force or missing_raw(f, out_dir):
            todo.append(f)
    log(out_dir, "requested=%d todo=%d already=%d out=%s" % (len(frames), len(todo), len(frames) - len(todo), out_dir))
    if args.dry_run or not todo:
        return 0

    b = args.bounces.split(",")
    while len(b) < 5:
        b.append("0")
    env = dict(os.environ)
    env.update({
        "COASTER_ADAPTIVE": str(args.adaptive),
        "COASTER_MIN_SAMPLES": str(args.min_samples),
        "COASTER_MAX_BOUNCES": b[0], "COASTER_DIFFUSE_BOUNCES": b[1],
        "COASTER_GLOSSY_BOUNCES": b[2], "COASTER_TRANSMISSION_BOUNCES": b[3],
        "COASTER_TRANSPARENT_BOUNCES": b[4],
        "COASTER_PREFILTER": args.prefilter,
    })

    t0 = time.time()
    done = 0
    for i in range(0, len(todo), args.chunk):
        batch = todo[i:i + args.chunk]
        cmd = [args.blender, "-b", "--python-exit-code", "1", "-P", os.path.join(HERE, "build_scene.py"), "--",
               "--frames", ",".join(str(f) for f in batch), "--percent", str(args.percent),
               "--samples", str(args.samples), "--out-dir", out_dir, "--exposure", str(args.exposure),
               "--still-ext", "png"]
        if args.threads:
            cmd += ["--threads", str(args.threads)]
        if args.no_denoise:
            cmd += ["--no-denoise"]
        log(out_dir, "batch %d..%d (%d frames): %s" % (batch[0], batch[-1], len(batch), " ".join(cmd[5:])))
        tb = time.time()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True,
                             encoding="utf-8", errors="replace")
        for line in p.stdout:
            s = line.rstrip()
            if s.startswith("STILL") or "Traceback" in s or s.startswith("Error") or "SCENE BUILT" in s:
                print("   " + s, flush=True)
                if s.startswith("STILL"):
                    with open(os.path.join(out_dir, "render.log"), "a", encoding="utf-8") as f:
                        f.write(s + "\n")
        rc = p.wait()
        done += len(batch)
        log(out_dir, "batch exit=%d sec=%.1f  total %d/%d  elapsed %.0fs" % (rc, time.time() - tb, done, len(todo), time.time() - t0))
        if rc != 0:
            log(out_dir, "batch failed (rc=%d); stopping" % rc)
            return rc
    log(out_dir, "ALL DONE %d frame(s) in %.1fs" % (done, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
