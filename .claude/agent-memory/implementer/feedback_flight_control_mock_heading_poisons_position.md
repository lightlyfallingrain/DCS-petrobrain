---
name: flight-control-mock-heading-poisons-position
description: test_flight_control_lua.py's LoGetSelfData mock moves Position along heading_rad -- a NaN heading makes the mock position NaN for the whole run and (position velocity source) holds three axes; diagnose a held output by patching, not by reasoning about which read
metadata:
  type: feedback
---

`aircraft-layer/tests/test_flight_control_lua.py`'s `LoGetSelfData` mock integrates
`_mock_pos_n/_e += ias_mps * cos/sin(heading_rad) * dt`. Set `heading_rad` non-finite for even
one frame and the mock position is NaN for the rest of the run. Its profile mock flies
`velocity_source = "position"`, so `v_g`/`a_f`/`a_r` go NaN and pitch, roll and collective
targets are non-finite for the whole take. Before U44 the output hold hid that completely; a
guard test (`test_heading_comes_back_in_band_after_a_nan_heading_read_at_take`) passed with three
frozen axes, and its docstring claimed the take-frame-only NaN "isolated" the guard.

**Why:** in BL-16 U44 (2026-12-01) I first blamed the estimator's own heading read
(type-only check), wrote that into a docstring, and only found the real cause when a patch
giving the estimator's heading read `law_is_finite` changed nothing. A `BADMEAS` dump of
non-finite `measured` fields at `law_update` entry named `v_g`, and the mock's position code
explained it.

**How to apply:**
- A guard test that drives `heading_rad` non-finite must keep the mock position finite: wrap
  `LoGetSelfData` in the driver (compute with `heading_rad = 0`, then set `.Heading` back), as
  the heading test now does.
- To find what makes an output non-finite, patch (`module._run(..., patches=...)`) a dump of
  non-finite `measured` fields and `fc_law` fields at `law_update` / `write_outputs` entry, and
  test each hypothesis by patching the suspected read to `law_is_finite` and re-measuring.
  Reasoning about which read "must" be responsible was wrong once already.
- Related: [[output-hold-masks-read-guard-tests]] (U44 now releases on a held output, which
  un-masks part of that).
