"""Build the launch film (film #3) Cycles scene and render stills / arbitrary frames.

Run with Blender 4.5.x in background mode:

    blender.exe -b --python-exit-code 1 -P loop/build_scene.py -- \
        --frames 0,28,466,530,680,790 --percent 30 --samples 12 --out-dir <dir>

Options after the `--` separator:
  --frames a,b,c     frame numbers at 30 fps (0..923)
  --times x,y        times in seconds (alternative to --frames)
  --percent N        resolution percentage of 1080x1920 (default 100)
  --samples N        Cycles samples (default 16)
  --out-dir DIR      output folder (default launch/stills; keep stills out of the repo)
  --prefix STR       output filename prefix (default none)
  --gpu              prefer OptiX/CUDA GPU (default CPU)
  --no-denoise       disable OpenImageDenoise
  --exposure EV      view exposure offset in stops (default 0.0)
  --threads N        CPU render threads (default: Blender auto)
  --save-blend PATH  save a .blend after building the scene
  --still-ext png|jpg  output format for stills (default png)
"""
import argparse
import faulthandler
import os
import sys
import time

# line-buffered stdout so CI logs show progress up to a hard crash (block buffering hides it)
try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:  # noqa: BLE001
    pass
faulthandler.enable()

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bpy  # noqa: E402

import o_common as L  # noqa: E402
from o_common import FPS, S  # noqa: E402

DEFAULT_OUT = os.path.join(HERE, "stills")


def build_all(samples=16, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    import o_scene
    t0 = time.perf_counter()
    o_scene.build_all(samples=samples, percent=percent, gpu=gpu, denoise=denoise,
                      exposure=exposure, threads=threads)
    print("SCENE BUILT in %.2fs objects=%d materials=%d" % (
        time.perf_counter() - t0, len(bpy.data.objects), len(bpy.data.materials)), flush=True)
    return S


def _frame_list(args):
    frames = []
    if args.frames:
        for tok in args.frames.replace(" ", "").split(","):
            if tok:
                frames.append(int(round(float(tok))))
    if args.times:
        for tok in args.times.replace(" ", "").split(","):
            if tok:
                frames.append(int(round(float(tok) * FPS)))
    return frames


def render_frame(frame, out_dir=DEFAULT_OUT, prefix="", ext="png"):
    import o_scene
    frame = int(frame)
    shot, f0, f1 = L.shot_at(frame)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    sc = S["scene"]
    info = o_scene.apply_frame(frame)
    name = "%sf%04d_%s.%s" % (prefix, frame, shot, ext)
    path = os.path.join(out_dir, name)
    sc.render.filepath = path
    if ext.lower() in ("jpg", "jpeg"):
        sc.render.image_settings.file_format = "JPEG"
        sc.render.image_settings.quality = 92
    elif ext.lower() == "png":
        sc.render.image_settings.file_format = "PNG"
    t0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    dt = time.perf_counter() - t0
    print("STILL frame=%d shot=%s t=%.3f res=%dx%d@%d%% samples=%d sec=%.1f file=%s" % (
        frame, shot, info["t"], sc.render.resolution_x, sc.render.resolution_y,
        sc.render.resolution_percentage, sc.cycles.samples, dt, path), flush=True)
    return [path]


def main(argv=None):
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else (argv or [])
    ap = argparse.ArgumentParser(prog="build_scene.py")
    ap.add_argument("--frames", default="")
    ap.add_argument("--times", default="")
    ap.add_argument("--percent", type=int, default=100)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    ap.add_argument("--prefix", default="")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--save-blend", default="")
    ap.add_argument("--still-ext", default="png")
    args = ap.parse_args(argv)

    frames = _frame_list(args)
    if not frames:
        print("no frames requested (use --frames or --times)", flush=True)
        return
    for f in frames:
        L.shot_at(f)   # fail fast on out-of-range frames

    build_all(samples=args.samples, percent=args.percent, gpu=args.gpu,
              denoise=not args.no_denoise, exposure=args.exposure, threads=args.threads)
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))
        print("SAVED BLEND", os.path.abspath(args.save_blend), flush=True)

    t_all = time.perf_counter()
    for f in frames:
        render_frame(f, out_dir=args.out_dir, prefix=args.prefix, ext=args.still_ext)
    print("ALL DONE %d frame(s) in %.1fs" % (len(frames), time.perf_counter() - t_all), flush=True)


if __name__ == "__main__":
    main()
