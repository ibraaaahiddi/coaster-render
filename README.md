# coaster-render

Blender 4.5 (Cycles CPU) render sources, caption script/timing, caption font and soundtrack for the
portrait explainer film "why-roller-coasters-cant-fall-off".

- render.yml: splits a frame spec into chunks (matrix, up to 20 parallel jobs) and uploads
  frames-<label>-<idx> artifacts.
- assemble.yml: downloads the frame artifacts of the render run(s), composes captions + S13 labels,
  encodes the H.264/AAC master + poster and uploads film-<label> and qa-<label> artifacts.
