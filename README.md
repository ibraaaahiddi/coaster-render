# coaster-render

Blender 4.5 (Cycles CPU) render sources, caption script/timing, caption font and soundtrack for three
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

## Film #3 - "how-roller-coasters-launch" (launch/, label: launch; 795 frames, 26.5 s)
- render-launch.yml: same chunked Cycles render for launch/build_scene.py (default frames 0-794).
  launch/l_common.py reuses the brakes/ modules in this repo (c_common, c_track, c_train, c_riders,
  c_park, c_sparks, ...) and the same assets under brakes/assets.
- assemble-launch.yml: runs launch/compose_frames.py (Poppins captions with gold [highlights], launch
  0-80 km/h HUD in S5 and drag 80-20 km/h HUD in S9, POWER ON/OFF chip, S1/S6/S8/S10 stamps, S2
  glitch + title, "Final stop uses other brakes." note, end card), muxes
  launch/cloud/soundtrack.mp3 and uploads film-launch (how-roller-coasters-launch.mp4 + poster jpg)
  and qa-launch artifacts.
- Inputs: launch/cloud/{script.json,timing.json,soundtrack.mp3}; launch/audio_calm.py is the calm
  narration soundtrack builder (Fish Audio, calm fit, music bed + Foley + loudness master).

## Film #4 - "falling-pov-rooftop-to-moon" (pov/, label: pov; 900 frames, 30.0 s, no music)
- render-pov.yml: chunked Cycles (CPU) render for pov/build_scene.py (pov/p_*.py scene modules;
  S1 rooftop, S2 clouds, S3/S4 planet limb, S5/S6 orbit, S7/S8 Moon-distance diagram).
- assemble-pov.yml: runs pov/compose_frames.py (navy header banner, Poppins captions with gold
  [highlights], footnote chip, cut flashes, wind streaks, bloom/grain/vignette, end card), muxes
  pov/cloud/soundtrack.mp3 (narration + sfx, no music) and uploads film-pov
  (falling-pov-rooftop-to-moon.mp4 + poster jpg) and qa-pov artifacts.
- Inputs: pov/cloud/{script.json,timing.json,soundtrack.mp3}; pov/assets/fonts/poppins-800.ttf.

