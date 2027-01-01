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


## Film #5 in this repo - "why-coaster-loops-arent-circles" (loop/, label: loop; 924 frames, 30.8 s)
- render-loop.yml: chunked Cycles (CPU) render for loop/build_scene.py (default frames 0-923).
  loop/o_scene.py builds the world (teardrop loop, islet, park, lights, emissive FX) and reuses the
  brakes/ kit read-only (c_common, c_track, c_train, c_riders, c_park, c_materials, c_shots) plus
  brakes/assets; loop/o_track.py holds the loop curve and set pieces, loop/o_common.py the
  choreography and 8-shot camera list.
- assemble-loop.yml: runs loop/compose_frames.py (kicker banner, Poppins captions with gold
  [highlights], footnote chip, speed bar, G gauge, S2 blueprint, S4 analytic loop outline + slam,
  end card; the ghost circle, trace and glows are rendered in Cycles), muxes
  loop/cloud/soundtrack.mp3 (narration + synth bed) and uploads film-loop
  (why-coaster-loops-arent-circles.mp4 + poster jpg) and qa-loop artifacts.
- Inputs: loop/cloud/{script.json,timing.json,soundtrack.mp3}; loop/assets/fonts/poppins-800.ttf.
- Shots (30 fps): S1 0-100 POV approach, S2 101-222 blueprint, S3 223-333 POV into the loop,
  S4 334-475 side view (circle ghost vs teardrop), S5 476-607 POV wide bottom, S6 608-759 POV tight
  top, S7 760-878 crane, S8 879-923 end card ("Not a circle. / A teardrop.").

## Hot-water-hits-ice loop (icecube/, label: loopice)
- render-hotice.yml: chunked Cycles render for icecube/build_scene.py (360 frames @ 30 fps, 1080x1920).
- assemble-hotice.yml: renumbers frames, muxes icecube/cloud/soundtrack.mp3, encodes the loop master + poster.

