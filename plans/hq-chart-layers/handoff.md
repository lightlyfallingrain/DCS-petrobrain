# HQ chart layers — session handoff (2026-12-11, computer shutdown)

DCS World video game add-on. Where `feature/hq-chart-layers` stands, for the next session.

## Done on this branch
- Stage 1 `dcs-coords/` shared library — reviewed APPROVED.
- Stages 3–4 (server SheetStore + `/api/v1`, page `hq-sheets.js`, HQ marks) — reviewed APPROVED;
  its Required Fix 1 (reload refit tests) landed in `158a0f43` but **has not been re-reviewed**.
- Stage 2 chart fit: gate runs 1–3 FAIL / INCONCLUSIVE (`stage2-gate-report*.md`). Run 3: automated
  picks are off ~10–15 px; per-square fits pass that noise straight through.
- UTM zone edges written into the plan and RC-B5..B7 (zone edges per map).

## Gate run 4 (U9), stopped for the shutdown — harvested as `e1082a82`
U9's single global projection **fails**: the 32m mosaic is stitched from separately placed ~2°
paper sheets, and graticule lines jog up to 46 px (~1.5 km) at the seams. Best held-out: TM
lon0 39.1° median 286 m / max 10.6 km; LCC worse. Details, regeneration commands and the navaid
symbol inventory (~10–12 candidates; the >=12 on >=4 sheets bar is tight):
`stage2-gate-run4-progress.md`. New projection code in `chartfit_solve.py` has **no tests yet**.

**Decision for the user (asked 2026-12-11, not answered yet):** (a) per-sheet placement from the
measured seams, controlled by 1' graticule ticks and 10 km grid ticks; (b) the click-calibration
fallback; (c) a coarser bar. Main loop's recommendation: (b), possibly seeded by (a).

## Still to do, in order
1. Finish gate run 4 → report numbers + picture to the user. If the held-out check fails, raise
   the fallback with the user: a click-calibration mode in the viewer.
2. 2d/2e (write the fit file) per the result and U1.
3. Reviewer on Stage 2, also covering `158a0f43`.
4. **Before merging:** merge `main` into this branch; port MI-9's MGRS → position additions
   (`world-model/src/coordinates/mgrs.py` +89 lines, `/mgrs_to_position` route and its tests, on
   `main`) into `dcs_coords`, since this branch deletes `world-model/src/coordinates/`.
5. Performance + security passes on the batch, DoD, merge, Stage 5 acceptance.
6. Remind the user: MI-9 Stage 2's "send to Petrovich" overlaps MI-B10.
