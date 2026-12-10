# HQ chart layers — session handoff (2026-12-11, computer shutdown)

DCS World video game add-on. Where `feature/hq-chart-layers` stands, for the next session.

## Done on this branch
- Stage 1 `dcs-coords/` shared library — reviewed APPROVED.
- Stages 3–4 (server SheetStore + `/api/v1`, page `hq-sheets.js`, HQ marks) — reviewed APPROVED;
  its Required Fix 1 (reload refit tests) landed in `158a0f43` but **has not been re-reviewed**.
- Stage 2 chart fit: gate runs 1–3 FAIL / INCONCLUSIVE (`stage2-gate-report*.md`). Run 3: automated
  picks are off ~10–15 px; per-square fits pass that noise straight through.
- UTM zone edges written into the plan and RC-B5..B7 (zone edges per map).

## In flight when the computer went off
- **Gate run 4, U9 global projection fit** (Lambert conformal conic vs transverse Mercator + an
  affine, fitted to hundreds of graticule/grid points over the whole mosaic; held-out check
  before any navaid). The agent was asked to commit its work-in-progress and a progress note at
  `plans/hq-chart-layers/stage2-gate-run4-progress.md` on its agent branch; harvest that branch
  (`worktree-agent-adee…`) onto this branch, then re-dispatch from the progress note.
  Scratch data under `/tmp/claude-1000/...` may be gone after the reboot — regenerate.

## Still to do, in order
1. Finish gate run 4 → report numbers + picture to the user. If the held-out check fails, raise
   the fallback with the user: a click-calibration mode in the viewer.
2. 2d/2e (write the fit file) per the result and U1.
3. Reviewer on Stage 2, also covering `158a0f43`.
4. **Before merging:** merge `main` into this branch; port MI-9's MGRS → position additions
   (`world-model/src/coordinates/mgrs.py` +89 lines, `/mgrs_to_position` route and its tests, on
   `main`) into `dcs_coords`, since this branch deletes `world-model/src/coordinates/`.
5. Performance + security passes on the batch, DoD, merge, Stage 5 acceptance.
6. Remind the user: MI-9 Stage 2's "send to Petrovich" overlaps MI-B9.
