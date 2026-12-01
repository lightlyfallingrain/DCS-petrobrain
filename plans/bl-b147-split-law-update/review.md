### Review Summary

`[[BL-B147]]`: mechanical, behaviour-preserving split of mode 1's `law_update`
(`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`) into four `local function` helpers
(`law_pedal_margin`, `law_heading_shaper`, `law_altitude_shaper`, `law_speed_shaper`), plus one
permitted behaviour change: a `law_is_finite` guard on `ias_kmh` before `alt_accel_cap` and
`alt_accel_cap_routine` are derived (the security ride-along from
`security-batch-2026-11-30-flp.md`).

Verified independently rather than taking the implementer's report on trust:

- **Bit-identical bodies.** Extracted the pre-split `law_update` body (commit `64ae8c01`, confirmed
  identical to the review range's base `22a386d3` for this file — zero-line diff) and diffed each
  of the four helper bodies against the implementer's own stated source-line ranges
  (1443–1508/1510–1679/1697–2239/2241–2339). All four `diff -u` runs returned clean. I then removed
  the two new call-site blocks and the two new guard-comment blocks from the post-split
  `law_update`, reverted the `law_is_finite(ias_kmh) and` prefix on the two guarded conditions, and
  diffed the result against the pre-split body with the four moved ranges excised — also a clean
  diff. Together this proves the split moved exactly four byte-identical blocks and changed nothing
  else, mechanically, not by trusting the implementer's described method.
- **Dataflow.** For every value each helper returns, grepped its uses in `law_update`'s own body
  and the other three helpers: all 6 `law_pedal_margin` returns, both `law_heading_shaper` returns,
  all 13 `law_altitude_shaper` returns, and the one `law_speed_shaper` return are read somewhere
  downstream — none dropped, none shadowed. Call-site argument order matches each helper's
  parameter list positionally.
- **Ordering/upvalues.** `next_state` is passed by reference into each helper in the same
  call order the original inline code ran in (pedal margin → heading shaper → [yaw damper, still
  inline] → altitude shaper → speed shaper → rest of `law_update`, unchanged from source). `luac5.1
  -l -p`'s `GETGLOBAL` count is identical before and after (488/488) — no accidental global capture,
  confirming every helper is a `local function` defined and ordered correctly ahead of its use (Lua
  5.1 has no hoisting).
- **`format_trace_line` untouched.** Grepped the diff directly — zero hits on `format_trace_line`,
  confirming the implementer's claim rather than taking the "confirmed by diff" sentence at face
  value.
- **Locals.** `luac5.1 -l -l` on both the pre- and post-split files: `law_update` 176→132;
  `law_pedal_margin` 12, `law_heading_shaper` 23, `law_altitude_shaper` 49, `law_speed_shaper` 21 —
  matches the roadmap/implementation report exactly, re-derived independently, not re-quoted.
- **Mutation-tested the golden test's own flagged coverage gap** (see below) rather than accepting
  the implementer's "unit-level coverage already exists" claim by reading alone.
- **Checks**: `ruff format --check` clean, `ruff check` clean (only the pre-existing, explicitly
  exempted `research/2026-10-06-unit-id-join-reduce.py` `EXE001`), `cd aircraft-layer && mypy src`
  clean, `luac5.1 -p` clean on every `dcs-export`/`dcs-export/Petrobrain` file, full `pytest tests -q
  -n auto` → **1461 passed**, matching the expected count. Only `aircraft-layer/` is touched by code
  (the `body-layer/ROADMAP/BL-B147.md` and `plans/` changes are docs/roadmap-only).

### Required Fixes

None.

### Optional Refinements

- **The golden test's own flagged coverage gap is real but is already closed by the pre-existing
  unit suite — worth recording in the implementation report rather than leaving it as an open
  "flagged here" note.** The implementer correctly found and disclosed that the 450-frame golden
  scenario never drives the pedal-ceiling speed-up triggers, and that two of three deliberate
  perturbations (swapping `pedal_near_ceiling`/`pedal_capped_low_speed` at the `law_altitude_shaper`
  call site; swapping `a_ref_h`/`f_eff` at the `law_speed_shaper` call site) produced zero diff
  against the golden recording. Rather than trust the implementer's claim that pre-existing
  unit-level tests cover this ("`TestPedalCeilingEase` et al.") by reading alone, I reproduced both
  perturbations directly against the real file and ran the **full** `test_flight_control_law.py`
  suite (not just the golden test):
  - Swapping `a_ref_h`/`f_eff` at the `law_speed_shaper` call site → 3 failures in
    `TestPedalCeilingSpeedUp` (`test_pushes_v_ref_toward_recovery_speed_with_no_height_to_spare`,
    `test_pedal_capped_low_speed_speeds_up_even_though_floor_is_binding`,
    `test_capped_with_no_height_to_spare_speeds_up_with_no_collective_rise`).
  - Swapping `pedal_near_ceiling`/`pedal_capped_low_speed` at the `law_altitude_shaper` call site →
    1 failure in `TestPedalCeilingEase.test_eases_when_near_the_ceiling_and_still_climbing`.

  Both perturbations are caught, because every one of those pre-existing unit tests calls the
  public, post-split `flight_control.law_update(...)` directly — the production entry point now
  routes through the new helpers, so a swapped-argument regression on this exact pair of variables
  is caught by the existing suite even though the golden scenario itself never exercises that path.
  No new test is required. The one thing worth doing (optional, not blocking): add a one-line note
  to `implementation.md`'s "Perturbation sensitivity" paragraph recording that the two null-diff
  perturbations were independently confirmed caught by `TestPedalCeilingSpeedUp`/
  `TestPedalCeilingEase` when run against the full suite, so a future reader doesn't have to redo
  the mutation to be sure the gap is closed.
- `body-layer/ROADMAP/BL-B147.md` marks the item `#status/done` with "→ Reviewer next" while review
  was still pending — consistent with how other mechanical-split tickets in this roadmap are
  written (done-at-implementation, reviewed after), not a defect, just noting it reads oddly in
  isolation.

### Verdict

APPROVED

### Review Confidence

Full read. Diffed the moved blocks byte-for-byte against the pre-split source (not just git's
default diff), independently re-derived the `luac5.1 -l -l` locals counts and the `GETGLOBAL` count,
grepped every return value's downstream use, mutation-tested the golden test's own disclosed
coverage gap against the full test suite (not just the golden test), and ran the complete
format/lint/type/Lua-syntax/test sequence myself rather than re-quoting the implementation report's
numbers.
