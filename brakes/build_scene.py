"""Build the brakes film Cycles scene and render stills / arbitrary frames.

Run with Blender 4.5.x in background mode:

    blender.exe -b --python-exit-code 1 -P coaster/build_scene.py -- \
        --frames 0,72,450,940,1060 --percent 35 --samples 12 --out-dir coaster/stills/v1

Options after the `--` separator:
  --frames a,b,c     frame numbers at 30 fps (0..1079)
  --times x,y        times in seconds (alternative to --frames)
  --percent N        resolution percentage of 1080x1920 (default 100)
  --samples N        Cycles samples (default 64)
  --out-dir DIR      output folder (default coaster/stills)
  --prefix STR       output filename prefix (default none)
  --gpu              prefer OptiX/CUDA GPU (default CPU)
  --no-denoise       disable OpenImageDenoise
  --exposure EV      view exposure offset in stops (default 0.0)
  --threads N        CPU render threads (default: Blender auto)
  --save-blend PATH  save a .blend after building the scene
  --still-ext png|jpg  output format for stills (default png)
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bpy  # noqa: E402

import c_common  # noqa: E402
from c_common import FPS, S, shot_at  # noqa: E402

DEFAULT_OUT = os.path.join(HERE, "stills")


def build_all(samples=64, percent=100, gpu=False, denoise=True, exposure=0.0, threads=0):
    """Reset to an empty scene and build materials, train, track, environment, lights, camera."""
    import c_materials
    import c_park
    import c_shots
    import c_track
    import c_train
    import c_vignettes
    import c_riders

    t0 = time.perf_counter()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S.clear()
    S["objs"] = {}
    S["mats"] = {}
    S["groups"] = {}

    c_materials.build_materials()
    # Train is built before the track because GLB import/cleanup happens there and the
    # importer needs a clean object list; track geometry is added afterwards.
    c_train.build_train()
    c_riders.build_riders()            # Remy + Boss seated in the hero car front row
    c_track.build_track()                 # film #1 lagoon circuit + water + islands (backdrop)
    c_track.build_brake_run()             # brake run, magnet rows, caliper station, platform
    c_track.build_fx()                    # eddy swirls + opposing arcs (driven by c_shots)
    import c_sparks
    c_sparks.build_sparks()               # clamp spark shower + bite flash (S16)
    c_vignettes.build_vignettes()         # bike rig, copper pipe, whirlpool basin, sandbar wave
    c_park.build_park()                   # theme-park skyline backdrop (coasters, ferris wheel, tents...)
    c_shots.build_ghost_pad()             # S4 ghosted pad
    c_shots.setup_scene(samples=samples, prefer_gpu=gpu, denoise=denoise)
    c_shots.build_world()
    c_shots.build_lights()
    c_shots.build_camera()

    sc = S["scene"]
    sc.render.resolution_percentage = int(percent)
    sc.view_settings.exposure = float(exposure)
    if threads and threads > 0:
        sc.render.threads_mode = "FIXED"
        sc.render.threads = int(threads)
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
    """Apply the deterministic frame state and render one still. Returns list of paths."""
    import c_shots

    frame = int(frame)
    shot, f0, f1 = shot_at(frame)
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    sc = S["scene"]

    info = c_shots.apply_frame(frame)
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
    ap.add_argument("--samples", type=int, default=64)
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
