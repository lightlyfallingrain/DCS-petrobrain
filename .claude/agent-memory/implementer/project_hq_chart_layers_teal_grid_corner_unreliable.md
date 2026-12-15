---
name: project_hq_chart_layers_teal_grid_corner_unreliable
description: Stage 2c gate run 2 (U8 grid-square method) found the printed teal UTM grid can be reliably absent in one axis over a wide area; a local affine's own corner residual (expected "tens of metres") is a near-free tell that a locator found the wrong corners
metadata:
  type: project
---

`plans/hq-chart-layers/plan.md` Stage 2c, run 2 (2026-12-10): U8's method fits one local affine per
navaid from its own printed 10km UTM square's 4 corners, instead of gate run 1's single global
affine over the whole ~1000km mosaic. The math (`chartfit_solve.fit_local_grid_square`) and the
orchestration (`fit_chart.py local-gate`) both work and are tested — but run for real against the
installed Syria chart, the automated corner locator (`refine_centroid`/`is_teal_grid`, the same
method `fit_chart.py refine` already uses elsewhere) proved unreliable enough that the run's own
gate numbers (median 1373.6m, max 10790.1m) could not be reported as a real finding.

**The tell, not an assumption:** every surviving navaid's own corner residual (the local affine's
fit error at the 4 points it was built from) came out 300-2150 m. The method's own plan description
says this residual "should be tens of metres" for a correctly-identified square — two orders of
magnitude off is itself strong evidence the 4 points fed to the fit were not actually 4 corners of
one square (most likely one landed on a neighbouring grid line or an unrelated teal-ish chart
feature), not evidence DCS and the chart disagree by kilometres.

**Diagnosed directly, not inferred:** a 1800x1800px crop centred on GAZIANTEP's own confirmed disc
anchor showed one strong horizontal teal band (~29% width coverage, clearly a real grid line) and
*no* vertical band above ~5% coverage anywhere in the same crop. `refine_centroid`'s weighted
centroid over all classified pixels in a window will happily average in whatever teal-ish content
is nearby (a stream, vegetation, a label box edge) when the true grid line in that axis is too
eroded/thin to dominate — and returns a confident-looking number regardless, with no signal that
anything went wrong.

**Why:** DXT5 block compression erases thin single-pixel lines unevenly — gate run 1 already found
scattered holes in the graticule; this is the same mechanism but found to wipe out an entire axis
over an area wider than a single corner's search window, specific to this one location (ALEPPO's
own corners were found cleanly at a 90-150px window; GAZIANTEP's were not findable even at 900px).

**How to apply:** before trusting any automated chart-pixel locator's output on this project's real
DCS chart imagery, check whether the fit/search the locator feeds into reports its *own* residual at
the points it found (`fit_local_grid_square`'s corner residual is this project's existing example).
A residual far larger than the method's own stated expectation is a cheap, near-free signal to
distrust the result rather than report it — this is what caught the problem here before a bogus
"FAIL by 1300m" was written up as a geodesy finding. Full report:
`plans/hq-chart-layers/stage2-gate-report-run2.md`.
