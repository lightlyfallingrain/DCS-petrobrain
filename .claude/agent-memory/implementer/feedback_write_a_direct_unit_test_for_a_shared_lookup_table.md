---
name: feedback_write_a_direct_unit_test_for_a_shared_lookup_table
description: A table keyed by a small enum (Side/direction) with an asymmetry between keys needs a test that calls the consuming function directly for every key, not only end-to-end scenario tests -- degenerate inputs (degree-0 curves) can make the e2e tests blind to the exact bug
type: feedback
---

`paper_sheets._RULED_SURFACE_PARAMS` (raster-chart-viewer, hq-chart-layers Stage 2.4b) maps each
of the 4 `Side` values (south/east/north/west) to which two perpendicular sides' corner values
`_predict_side` should interpolate between, and at which of *those* sides' own parameters. It had
two bugs, found in two separate passes: wrong `t` values (fixed before this session), then —
**even after that fix** — the wrong *argument order* for west/east specifically, because
`GridEdge.ends()` runs north-to-south for a meridian edge, so west/east's own `t` runs opposite to
`v`, while south/north's `t` runs the same direction as `u`. The fix needed south/north's corner
order (west-then-east) *reversed* to north-then-south for west/east.

**Why the existing end-to-end tests (`test_fit_cells_seam_cell_uses_own_side`,
`test_fit_cells_missing_side_needs_click_then_good_after_anchor`) never caught the second bug:**
both scenarios happened to produce degree-0 `EdgeCurve`s (too few samples for a higher-degree fit),
and a degree-0 curve's `offset_at(t)` ignores `t` entirely — so a wrong argument order, which only
changes *which t value* is read, is invisible through those tests no matter how carefully their
assertions are written. A prior comment above the table had claimed one of those tests *would*
catch a shared-formula bug; it did not, and was wrong on both counts (it also described a bug this
session had already fixed differently) — corrected in the same commit that fixed the table.

**The test that actually caught it**: `test_predict_side_reads_each_perpendiculars_own_t_correctly`,
which calls `_predict_side(side, curves)` directly for each of the four sides with curves built to
have **non-trivial, direction-sensitive** values at different `t` (not degree-0), and compares
against `curves[side].offset_at(t)` at several `t` values. Confirmed red under both the
fully-broken table and an intermediate half-fixed table, green only after the full fix.

**How to apply:** when a function's correctness depends on a small lookup table keyed by a
direction/side/axis enum, and that table has an asymmetry between keys (not all keys follow the
same rule), write a test that calls the function directly for every key with inputs rich enough to
be sensitive to the exact thing that could be wrong (here: non-degenerate curves where argument
order changes the answer) — do not rely on end-to-end scenario tests to exercise it, and do not
assume an existing scenario test already covers it without checking what degenerate shape its own
fixture data happens to produce.
