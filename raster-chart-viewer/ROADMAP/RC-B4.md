# RC-B4 — Drawing overlay redraw cost: double redraw per frame, no cache of finished strokes

- [ ] **RC-B4 — The [[RC-2]] overlay redraws every stroke on every pan or zoom frame, and does it
  twice a frame. Fix this if a heavy drawing feels janky on the tablet.** #status/open
  Filed 2026-12-08 from the RC-2 performance review (`plans/rc2-chart-drawing/performance-review.md`).
  Verdict there was APPROVED — MONITOR, so neither point is a required fix.

  1. **Two redraws per frame. Fixed 2026-12-08** in `feature/rc3-chart-measuring` (RC-3 stage 1),
     touching the shared redraw anyway while wiring the ruler's own viewport handlers: the
     `animation` registration was dropped, leaving only `update-viewport` (which already fires on
     every tick `animation` would have).
  2. **No cache of finished strokes.** `redraw()` transforms and strokes every point of every
     stroke on each frame. The review's stress case, 200 strokes of 300 points each, may come
     close to a 16 ms frame on a mid-range tablet. This is estimated, not profiled. The mitigation
     is to draw finished strokes into an offscreen canvas when a stroke ends, on undo and on clear.
     The hot path then copies that bitmap and draws only the stroke in progress. One complication:
     the screen width is fixed in chart pixels, so the cached bitmap needs re-rendering on zoom.

  **When to act:** if the user reports lag while panning a heavy drawing, or as part of
  [[RC-B3]]'s rendering work. The first point could reasonably be fixed whenever `drawing.js` is
  next touched.
