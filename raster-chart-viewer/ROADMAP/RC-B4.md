# RC-B4 — Cache finished drawing strokes

- [x] **RC-B4 — Reuse finished drawing strokes between viewport redraws.**

  RC-3 removed the duplicate animation redraw. The drawing overlay now reuses
  padded layer bitmaps during pans within the cached bounds and during in-progress
  strokes. Zoom, resize, pixel density changes and stroke edits rebuild affected
  bitmaps. Large views and layers beyond the bitmap budget use direct replay.
