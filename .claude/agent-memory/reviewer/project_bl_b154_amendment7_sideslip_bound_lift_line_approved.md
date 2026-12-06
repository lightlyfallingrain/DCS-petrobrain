---
name: project_bl_b154_amendment7_sideslip_bound_lift_line_approved
description: BL-B154 amendment 7 (D7-1 rest-sideslip bound removed, D7-2 accel-age nose dating, D7-3 speed trail, plus the main-loop lift-per-vs-as-a-line-in-speed) reviewed clean against the plan and code -- all seven implementer claims re-derived independently, bench margin erosion at 150 km/h flagged as optional, not required.
metadata:
  type: project
---

BL-B154 amendment 7 (DCS video game add-on, Mi-24P one-law flight controller), plan section 1.17
plus the 2026-12-06 main-loop addition replacing `lift_per_vs_table` with a line in IAS
(`lift_per_vs_rotor + lift_per_vs_wing_per_kmh x IAS`, clamped). Build `7f2c2b52..5bef8a5d`.
Verdict: **APPROVED**, no required fixes.

Every implementer claim in the task brief was re-derived directly from the diff/live files rather
than trusted: `M.nose_then`'s bound (`nose_rate_max_deg_s x accel_age_s`, 0.9° at shipped values),
`M.speed_trail`'s formula, `M.lift_per_vs`'s clamp and negative-intercept comment, the 20-entry
`ONE_LAW_KEYS` whitelist, the `"2026-12-06a"` version match on both sides, the un-xfailed
`test_aa_on_the_slower_nose[200-90.0]`, and the unguarded speed-clock/trail coupling (`wait.spd`
reads `ahead_of(ref_spd.x, ias, ...)` with no trail subtracted — confirmed at
`flight_law_one.lua:1183`, matches the plan's own "None discounts an expected lag" disclosure). All
matched exactly.

**One thing worth re-flagging on a future pass, not a defect now:** the (ak) bench tests
(`test_ak_height_changes_stop_on_their_height_with_the_look_ahead`,
`test_ak_with_the_toys_loss_wrong_both_ways_at_most_2_m_past`) still pass but their margins
shrank sharply at 150 km/h once the law's lift-loss line diverged from the toy's fixed 0.5 value
(0.83 m against a 1 m bound; 1.86 m against a 2 m bound). These are toy-only sanity tests, not
flight bounds, and the implementation doc discloses the shrink honestly — so not a required fix —
but if `lift_per_vs_rotor`/`_wing_per_kmh` is ever refit, these two cases are now close enough to
flip red on a coefficient change with no real behavioural regression. Worth a one-line note in a
future pass rather than silently re-widening the test bound if that happens.

**Confirms, again:** `[[feedback_check_a_bench_metric_on_the_flight_it_describes]]`-style
verification (re-deriving fitted coefficients and bench numbers from the stated inputs, not the
implementer's summary) caught nothing wrong here, but it's exactly the discipline that would have
caught it if the fit, the clamp bounds, or the "not a physical rotor share" framing had been
misstated — all three were checked against the profile comment and the research note
independently.

See also: [[project_bl_b154_amendment6_floor_removal_and_lift_ahead_verified]],
[[project_bl_b154_amendment5_u80_wired_and_tested]], [[reference_reuse_test_harness_for_independent_digest_check]].
