# coaster-render

Blender 4.5 (Cycles CPU) render sources, caption script/timing, caption font and soundtrack for two
portrait explainer films.

## Film #1 - "why-roller-coasters-cant-fall-off" (coaster/)
- render.yml: splits a frame spec into chunks (matrix, up to 20 parallel jobs) and uploads
  frames-<label>-<idx> artifacts.
- assemble.yml: downloads the frame artifacts of the render run(s), composes captions + S13 labels,
  encodes the H.264/AAC master + poster and uploads film-<label> and qa-<label> artifacts.

## Film #2 - "how-roller-coasters-stop" (brakes/, label: brakes)
- render-brakes.yml: same chunked Cycles render for brakes/build_scene.py (track, magnets, caliper,
  riders, vignettes, park backdrop, clamp sparks).
- assemble-brakes.yml: runs brakes/compose_frames.py (captions, S13 labels, warm S1/S18 memory look,
  end card), muxes brakes/cloud/soundtrack.mp3 and uploads film-brakes (how-roller-coasters-stop.mp4
  + poster jpg) and qa-brakes artifacts.
- Inputs: brakes/cloud/{script.json,timing.json,soundtrack.mp3}; assets in brakes/assets/{glb,fonts,person}.
