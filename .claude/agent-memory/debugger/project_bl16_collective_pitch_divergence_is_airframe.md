---
name: bl16-collective-pitch-divergence-is-airframe
description: BL-16 mode 1 -- a pitch-up after a collective raise at speed is the DCS Mi-24P's own divergent response (hand-flown stick-held probe, s9-ref t=110.5, -3 to +47 deg in 3 s); sort protective raises by the collective they END at and by engine RPM before blaming a law term, and check the hand-flown references for the same upset first.
metadata:
  type: project
---

BL-B150 (2026-12-03, `plans/flight-lift-vector/debug-2026-12-03-fast-break.md`): the fast-break
pitch-up to +48 deg was read as a law fault (a dropped stick feed-forward). The user's own
hand-flown probe already held the answer: collective to full at 227 km/h with the stick held gives
the same +47 deg with no law running. The dropped term was worth 0.07-0.10 of stick in a raise
that beat the whole stick.

**Why:** the reference logs were being read for "what the pilot does", not for "what the aircraft
does when nobody counters". The second reading is the open-loop experiment a diagnosis needs.

**How to apply:**
- Before ranking law terms for any attitude upset, look in `logs-2026-11-30/s9-ref-*` and
  `reference_log_player_flight_*` for the same upset flown by hand. `a1100` stick, `a1102`
  collective; split sessions where t goes backwards (sessions 0 and 1 are the same flight).
- Table every protective raise by: IAS, collective at the END of the raise, `eng40*110`,
  `shortfall`, stick at onset, stick 1 s later. Outcome followed end level x speed, not the size or
  rate of the raise. A raise ending near 0.3 was calm at 250 km/h; 0.96 gave +13.5 deg at 211 and
  +48 at 244.
- First raises in a break are trimmed by the engine schedule (engines 88-92 % after the collective
  drop); second raises are not (>= 93.7 %). This also explains each left/right difference so far
  ([[bl16-left-right-difference-was-engine-rpm]]).
- The pitch output is exactly `t_p + k_theta*(theta_d - pitch) - k_q*thetadot`, clamped. Recompute
  it from the trace before suspecting a rate limit or a hidden term.
- A fitted linear pitch model (stick, collective, angle of attack, rate) did not transfer between
  windows (R2 0.4-0.6). Do not build "what if" claims on one.
- The sortie-12 toy plant's pitch is `q_gain * (stick - stick_per_uc * collective)`: no angle of
  attack, no divergence, no bank sink. It cannot reproduce or rank this defect.
- Trace columns printed side by side are easy to misread: `stick_ff_dropped`, `floor_binding` and
  `one_way` are three adjacent booleans. Print them with names.
