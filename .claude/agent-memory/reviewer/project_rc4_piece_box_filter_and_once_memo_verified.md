---
name: project-rc4-piece-box-filter-and-once-memo-verified
description: RC-B11/perf-batch-2 fixes (chartfit's near-pieces box filter, graticule's RememberingSource/_once) reviewed APPROVED by mutation, not just reading
metadata:
  type: project
---

`feature/hq-chart-layers`, commits `88dfc46d`/`a48d404b`, answering
`plans/hq-chart-layers/performance-batch-2.md` and `security-batch-2.md` ([[RC-B11]]).
Full account: `plans/hq-chart-layers/review-batch-2-fixes.md`. APPROVED, no required fixes.

**Why a box-bound pre-filter on a `Piece` list is provably safe, not just "probably fine":**
`chartfit.ChartFit.split_segment`'s new `near` list filters `self.pieces` to those whose
`x_min/x_max/z_min/z_max` box touches the segment's own box, before the expensive
`contains_xz` scan. This can never wrongly exclude a piece because every `Piece`'s box is defined
to be a superset of its own `contains_xz` region (`AffinePiece`: box *is* the region;
`PolyPiece`: box is `region`'s own bounding box, stated in its docstring) — so if a point is
*inside* a piece, that point is necessarily inside the piece's box too, and every sample point on
a segment is inside the segment's own box by construction. Checked this doesn't just hold for
axis-aligned regions by constructing a rotated-diamond `PolyPiece` (corners forming a diamond
inside a much larger square bbox) and confirming `split_segment`/`xz_to_px` still resolve a point
near the box's corner (but inside the true diamond) correctly. **Pattern for next time:** when a
review needs to judge "does a bounding-box pre-filter ever wrongly exclude a candidate", check
whether the box is defined as the exact superset of the real test (here: yes, by each `Piece`
class's own invariant) — if so, the filter is correct by construction and no exhaustive geometric
test matrix is needed, just one rotated/adversarial-shape sanity check to confirm the invariant
actually holds in the implementation, not only in the docstring's claim.

**Why `_once`-over-the-primitive beat the performance review's own suggested cache key:** the
review suggested memoizing `cell_fits` per-cell on `(model, edge-states)` and flagged its own
"judgment call" risk (picking a key precise enough that a real change is never missed). The
Implementer instead memoized two levels lower — `graticule.line_hits`/`read_ticks` directly, via
`RememberingSource` wrapping the `PixelSource` and an `_once` decorator keying on the function's
own explicit args. Since those two functions are pure functions of exactly their arguments (no
hidden state), this sidesteps the key-completeness judgment call entirely — the key *is* "what the
result depends on" by construction, rather than an abstraction (`model`+`edge-states`) that would
need separately arguing is complete. **Pattern for next time:** when a reviewed fix follows a
different design than the review suggested, check whether it's lower/more-primitive rather than
differently-shaped — a cache moved to the actual pure-computation boundary is often strictly safer
than one built on a hand-constructed equivalence key over derived state, and is worth recognising
as *better*, not just *different*, before asking for the originally-suggested shape.

**Mutation checks that actually ran** (not just read): broke the `near` filter's margin (tightened
by 3 m) — `test_split_segment_matches_a_scan_of_every_piece` went red (`8 <= 1` assertion).
Dropped `FIT_PIECES_MAX` check — `test_load_fit_rejects_more_pieces_than_any_chart_has` went red.
Collapsed `_once`'s key to just the function name — `test_a_second_reading_remembers_and_agrees`
went red. All three fixes are load-bearing, not decorative.

**Gap left as optional, not required:** `line_hits`'s memoized return value is a mutable
`list[LineHit]`; no current caller mutates it in place (checked every call site), but nothing
structurally prevents a future one from corrupting the shared cache entry — `SideRead.points` in
the same file already uses `tuple` for exactly this reason, `line_hits` does not.
