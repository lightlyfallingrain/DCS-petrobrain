---
name: flight-control-break-entry-h-m-capture-timing
description: flight_control.lua's break_entry_h_m (and break_entry_ias_kmh) is captured BY law_apply_goal from state.h_ref/state.measured_ias_kmh at the instant the break goal is applied -- a manual pre-set on the state table is silently overwritten, so shape the test's margin through measured.h_m/alt_m instead
metadata:
  type: feedback
---

`law_apply_goal`'s `goal.heading_deg` branch (when `goal.turn_rate_deg_s` is present, i.e. a
break) sets `next_state.break_entry_h_m = state.h_ref` (and, since the LV-2 rework, `break_entry_
ias_kmh = state.measured_ias_kmh`) unconditionally -- it does NOT read or preserve whatever the
caller may have set on `state.break_entry_h_m` beforehand. A test that does
`state.break_entry_h_m = 200.0` and then calls `law_apply_goal({heading_deg=..., turn_rate_deg_s=
...})` gets that manual value silently discarded and replaced with `state.h_ref` (which, right
after `law_init_at_take` with no seed, equals `measured.h_m` itself) -- cost this session five
separate test scenarios reading `break_release = 1.0` when a smaller margin was intended, because
`break_floor = max(f_eff, break_entry_h_m - break_max_height_loss_m)` silently used the CURRENT
height as the entry height, not the manually-set one.

**Fix / how to apply**: a single-`law_update`-call scenario cannot decouple "entry height" from
"current height" (they are the same value, by construction, the instant the break goal is
applied) -- shape the desired MARGIN through `measured.h_m` and `alt_m` instead. Pick `alt_m`
(e.g. 300.0) comfortably above `limits.floor_agl_m` so `f_eff = min(floor_agl_m, alt_m) =
floor_agl_m` is the binding term of `break_floor` (not the entry-height-loss budget), then set
`measured.h_m = floor_agl_m + desired_margin_m` -- `break_floor` collapses to exactly
`floor_agl_m`, and `height_margin_m = measured.h_m - break_floor = desired_margin_m` exactly. Only
reach for a multi-frame scenario (take at one height, update at another) when you genuinely need
`entry_h_m - break_max_height_loss_m` to be the binding term instead.

**Also check the sign of `measured.w_mps`**: sink is NEGATIVE in this codebase's convention
(`sink_being_arrested_mps = math.max(0.0, -measured.w_mps)`); a test meaning "sinking" that passes
a positive `w_mps` silently produces a climb-direction value (`max(0, -positive) = 0`), which reads
as "no sink at all" rather than erroring -- caught only by printing the intermediate value, not by
the assertion failing for an obviously-wrong reason.
