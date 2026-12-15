---
name: hq-chart-layers-stage2-5-navaid-gate
description: Stage 2.5 (build-fit/navaid-gate) is built and checked but never run against the real DCS install -- no real calibration survey existed in any reachable state dir during this session, so the actual gate session, candidate-set confirmation and live PUT are still pending a real user session.
metadata:
  type: project
---

Stage 2.5 of `plans/hq-chart-layers/plan.md` (the runtime fit + navaid gate, U15/U19/U20) landed on
`feature-hq-chart-layers`/worktree `agent-a3aab546f23df05b0`, 2026-12-12: `paper_sheets.
build_runtime_pieces`, `chartfit.PolyPiece`/`split_segment`, the navaid-gate click schema and page
UI, `tools/navaid_beacons.py`, and `fit_chart.py`'s new `build-fit`/`navaid-gate` subcommands plus
`server.py`'s `PUT /api/v1/fits/<terrain>/<tier>` route. Full detail:
`plans/hq-chart-layers/implementation.md`'s "Stage 2.5" section.

**What is NOT done, and why:** no real per-cell calibration results existed in any reachable
`state/` directory during this session (checked the main checkout's `raster-chart-viewer/state/`
and the scratchpad's cached runs) -- Stage 2.4b's real survey/fit presumably ran on a different
machine or session not available here. So `build-fit`/`navaid-gate` were verified with a scratch
smoke test against a synthetic `RasterChartViewerServer` (never committed), not against the real
Syria chart. **The actual gate session -- opening the page, tapping real navaid rings -- has not
happened and cannot be fabricated** (root `CLAUDE.md`/role rules: never fabricate taps for a real
gate).

**The navaid candidate set is deliberately not curated.** `navaid-gate --push` reads every
gate-candidate navaid live from the installed `beacons.lua` (72 for Syria, confirmed directly
against the real install, far more than the ~10-12 found by the earlier by-eye crop review in
`stage2-gate-run4-progress.md`) and pushes a ring for each one the candidate fit covers -- no
hand-picked subset, no committed list. This was a considered departure from the plan's own wording
("review NDB/AIRPORT_HOMER candidates via crops... to spread the gate set"): the live gate session
itself, on the real chart, is a strictly better review than a crop read by an agent standing in for
the user's own eyes. Whether the U6/U7 bar (>= 12 navaids on >= 4 sheets) actually clears is
unverified until a real session runs.

**Next session picking this up should:** run `fit_chart.py calibrate` (once or `--watch`) against
the real server if no current results exist, then `build-fit`, then `navaid-gate --push`, open the
page with `?navaid_gate=1`, tap what's findable, then `navaid-gate --report` -- and restart the
server afterward (U17: a new fit only takes effect on restart).
