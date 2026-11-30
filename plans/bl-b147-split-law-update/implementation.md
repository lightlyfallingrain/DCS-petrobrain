### Implementation Summary

`[[BL-B147]]`: `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`'s mode-1 `law_update` was
at 171–176/200 of Lua 5.1's hard local-per-function limit (Performance Reviewer's change request,
`plans/flight-lift-vector/performance-batch-2026-11-30-flp.md`). A purely mechanical, line-exact
split moved four candidate sub-computations — matching the performance report's own list — into
four new `local function` helpers defined before `law_update`, each keeping its source text
byte-for-byte: only the function boundary, parameter list and return values changed. `next_state`
and `state` are passed by reference, so each helper mutates `next_state` fields directly, exactly
the way `law_update`'s pre-existing helpers (`law_terrain_w_floor`, `law_turn_rate_at_bank`)
already read `state`/`measured`/`profile` and either return values or write `next_state`.

Mechanically verified rather than hand-transcribed: a Python script (`split_law_update.py`, kept in
this session's scratchpad, not committed) sliced the four exact line ranges out of the original
file and spliced in the new function headers/returns/call sites, asserting each anchor line's text
before cutting. The resulting `git diff` showed the LCS aligning every moved body line as unchanged
context — confirming byte-identical content, not just visual similarity.

### Files Changed
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — `law_update` split into
  `law_pedal_margin` (the pedal-ceiling/margin block, lines 1443–1508 of the pre-split file),
  `law_heading_shaper` (heading/turn-rate shaper, 1510–1679), `law_altitude_shaper`
  (altitude/terrain/floor-protection, 1697–2239), `law_speed_shaper` (speed shaper + its two
  speed-up triggers, 2241–2339). Plus the one permitted behaviour change: `ias_kmh` guarded with
  `law_is_finite` before `alt_accel_cap`/`alt_accel_cap_routine` are derived from the gain
  schedule (the security ride-along, `security-batch-2026-11-30-flp.md`).
- `aircraft-layer/tests/test_flight_control_law.py` — two new test classes (below).
- `body-layer/ROADMAP/BL-B147.md` — marked done, locals before/after recorded.

### Non-obvious choices
- **Return-list size.** Each helper's return list was derived by enumerating every local the
  extracted block defines, then grepping the REST of `law_update` for each name to see which ones
  cross the new function boundary (used after the block ends) versus stay purely internal to the
  block (e.g. `pedal_law_last`/`pedal_ceiling_for_last` in `law_pedal_margin`, `break_floor`/
  `ground_asl`/`goal_asl`/`w_floor`/`climb_pedal_scale` in `law_altitude_shaper`). `law_altitude_
  shaper` returns 13 values and `law_heading_shaper` returns 2 (`r_d`, `break_rate_ceiling`) —
  asymmetric on purpose, reflecting how many of each block's own computations the rest of the
  function actually still reads.
- **Split point order is unchanged from the source.** The four helpers are called in exactly the
  order their bodies used to run inline (`law_pedal_margin` → `law_heading_shaper` → the (untouched,
  still-inline) yaw damper → `law_altitude_shaper` → `law_speed_shaper` → the rest of `law_update`,
  also still inline), so no reordering risk was introduced — every data dependency (e.g.
  `law_heading_shaper` needs `pedal_margin_frac` from `law_pedal_margin`; `law_speed_shaper` needs
  `a_ref_h`/`f_eff`/`collective_was_capped` from `law_altitude_shaper`) was already satisfied by
  the original top-to-bottom order.
- **Collective_was_capped/collective_was_floored** are computed *inside* `law_altitude_shaper`
  (they were already computed there in the pre-split source, interleaved with the floor/terrain
  logic) but are also read later by `law_speed_shaper` and by code still inline in `law_update`
  (the vff gate) — both had to join the altitude helper's return list even though their own
  computation has nothing to do with "altitude" by name.
- **Golden test design.** Rather than a hand-constructed set of expectations, the golden test
  (`TestBlB147SplitIsBehaviourPreserving`) runs the SAME multi-manoeuvre driver (level cruise →
  climb → descent → speed change → break → speed-down toward hover, 450 frames at 0.05 s) against
  both the current module source and `git show 64ae8c01…:…/flight_control.lua` (the pre-split
  commit), captured once at write time as a literal tuple of 15 sampled frame snapshots (every
  30th frame) — chosen because running the comparison live via `git show` at every test run would
  make the test depend on that commit remaining reachable forever; recording it once removes that
  dependency while still being a direct product of the base commit, not a hand-typed value.
  Each snapshot dumps the **entire** `next_state` table (every key, sorted) plus `law_outputs`'s
  four axis values — not a hand-picked subset — so a drift in any field, trace-relevant or not,
  is caught.
- **Why this also proves the trace line is unchanged** (the task's second requirement):
  `format_trace_line` is not exported, so it cannot be called from this test harness at all (same
  limitation `test_flight_control_law.py`'s own IIFE-based `_run` has for every non-exported
  local). Instead of forking a second, heavier harness (`test_flight_control_lua.py`'s DCS-mock
  infrastructure) just to call it, I relied on a provable structural fact: `git diff` on this
  change shows `format_trace_line` and its one call site completely untouched — every line
  `format_trace_line` reads off its `law` argument (`l.phi_d`, `l.dbg_r_d`, `l.w_ref`,
  `l.pedal_total`, `l.terrain_binding`, …) is already covered by the golden test's full
  `next_state` dump. A trace line built from an identical `next_state`, by an identical
  (unmodified) formatter, is itself identical — stated and falsifiable in the test's own
  docstring, not asserted blindly.
- **The security guard's own test does NOT reuse the golden scenario** — the golden scenario's
  every `ias_mps` value comes from the toy plant's own finite arithmetic, so the guard never fires
  inside it (confirmed: a perturbation that reverted the guard produced byte-identical golden
  output, i.e. would have been a silent, undetected regression test — this project's "a
  counterfactual is evidence only if you ran it" rule). `TestIasKmhFiniteGuard` is a separate,
  minimal `law_update` call with `measured.ias_mps = 0.0/0.0` and a huge altitude error, asserting
  the resulting `w_ref` stays finite and bounded by the gentle-schedule cap — verified to actually
  distinguish guarded from unguarded code (0.015 vs. 0.4467... on the same input) before being
  committed.
- **Perturbation sensitivity, checked by hand before trusting the golden test:** two of my first
  three deliberate perturbations (swapping `pedal_near_ceiling`/`pedal_capped_low_speed`, and
  swapping `a_ref_h`/`f_eff` at the `law_speed_shaper` call site) produced **zero** diff against
  the golden recording — not because the test is tautological, but because this particular
  450-frame scenario never drives `pedal_near_ceiling` true (the shipped profile's pedal-ceiling
  margins are generous enough that neither speed-up trigger ever engages in a cruise/climb/
  descent/speed-change/break/hover sequence with no pedal-authority stress). A third perturbation
  (flipping the sign of the heading-error term inside `law_heading_shaper`, which the break segment
  unconditionally exercises) did diverge, confirming the harness is sensitive where the scenario
  actually reaches the code. Flagged here rather than silently treated as full coverage — the
  pedal-ceiling ease/speed-up paths inside `law_altitude_shaper`/`law_speed_shaper` have unit-level
  coverage already (`TestPedalCeilingEase` et al., pre-existing, untouched by this split) but are
  not independently exercised by this golden scenario.

### Tests Added
- `TestBlB147SplitIsBehaviourPreserving::test_golden_scenario_matches_the_pre_split_recording` —
  the bit-identical-behaviour golden test described above.
- `TestIasKmhFiniteGuard::test_non_finite_ias_keeps_the_vertical_demand_at_the_gentle_default_cap`
  — the finite-guard regression test for the one permitted behaviour change.

### Checks
(aircraft-layer/ is the only subproject touched)
- `ruff format --check`: pass (one file reformatted, then re-checked clean)
- `ruff check`: pass (only the known pre-existing `EXE001` in
  `research/2026-10-06-unit-id-join-reduce.py` remains, per the task's own instruction to ignore it)
- `cd aircraft-layer && mypy src`: pass, no issues (no `src/` files touched by this change)
- `luac5.1 -p` on every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua` file: pass
- `luac5.1 -l` `GETGLOBAL` scan on `flight_control.lua`: clean — no new global lookups introduced
  by the four new helpers (confirms Lua's no-hoisting rule is respected: every helper is a `local
  function` defined, in order, before `law_update` uses it)
- `pytest tests -q -n auto`: **1461 passed** (1459 base + 2 new)

### Locals, before/after (`luac5.1 -l -l`'s own header line, parameters included)
- `law_update`: **176 → 132**
- `law_pedal_margin` (new): 12
- `law_heading_shaper` (new): 23
- `law_altitude_shaper` (new): 49
- `law_speed_shaper` (new): 21

### Notable Discoveries
- The performance report's own 171–176 count and `luac5.1 -l -l`'s 176 differ slightly from a
  naive "count `local` statements" tally (which gives 166 body statements + 5 params = 171) — the
  gap is accounted for by the two `for k, v in pairs(state) do … end` loop variables and similar
  implicit locals the bytecode header counts that a textual grep does not. Using `luac5.1 -l -l`'s
  own header line throughout (rather than re-deriving a count) avoids re-introducing that
  ambiguity in this report.
- No cross-key coupling or ordering invariant was introduced by this split — it carries zero new
  tuning constants, so the tuning-mechanism section of `CLAUDE.md` does not apply here.
