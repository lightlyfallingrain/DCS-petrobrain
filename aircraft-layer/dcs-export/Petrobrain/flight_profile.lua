--[[
Petrobrain / flight_profile -- BL-16 lift-vector law
(`plans/flight-lift-vector/plan.md`): one per-aircraft profile table
holding every loop gain, time constant and estimator window
`flight_control.lua`'s law reads, so a user can retune flying behaviour
by editing data in one place rather than a module-level `local` buried
in the law's own code. `AC-B12` (`plans/ac-b12-export-modules/plan.md`):
one of the `dofile`-loaded module chunks `Export.lua` composes, loaded
BEFORE `flight_control` (it reads `flight_profile.ACTIVE` at call time).

**Stage LV-1** (`plans/flight-lift-vector/plan.md`, "The law, in
words" B-I, the ordinary chain in G): the law now steers a desired 3D
acceleration -- cyclic tilts the lift vector (feed-forward plus a slow
trim learnt from the estimator's own measured acceleration), collective
sets its length (feed-forward from the lift length the desired
acceleration needs, plus an integrator on vertical-acceleration error),
and the pedals fly the slip ball, always (U5 reverted: no deliberate
extra pedal in a turn or break). Every gain below that LV-0 moved
verbatim and LV-1 does not touch is unchanged; the fields LV-1 replaces
or adds are marked below. **No floor, no hand-back** (U1/U8, user:
"remove the limit. Any speed. What does not work, I will bring back and
we fix."): the only thing that protects low speed is the gain schedule
`G(V)` (`schedule_gain_min`/`schedule_full_speed_kmh`) and the envelope
guards that were already here.

**Not yet added** (first needed by LV-2/LV-3, per the plan's own
staging): the break/low-slow-RPM chains in G (height-gives-first order,
the recovery re-seating), the hover regime (`λ` blend, ground-speed
reference, the pedal yaw loop). Adding unused data now risks guessing
ahead of what those stages actually need.

Behaviour-affecting (every field here changes what Petrovich does), but
this subproject has no `tuning.py`-equivalent loader (root `CLAUDE.md`:
"outside body-layer the loader does not exist yet") -- would want the
X-T26 mechanism if one existed here. `lo`/`hi` bounds are not enforced
on this table at all (unlike `flight_control.lua`'s own `fc_limits`,
which IS wire-received and bounds-checked, `FC_LIMIT_BOUNDS`) -- this
is Lua-edited data, the same trust level every loop constant in this
codebase has had until now.

**Selection**: `M.ACTIVE = M.PROFILES["Mi-24P"]`. Selecting by
`LoGetSelfData().Name` is a one-line change once a second profile
exists (plan, "Affected Modules") -- not built now, since there is only
one aircraft.
--]]

local M = {}

M.PROFILES = {}

M.PROFILES["Mi-24P"] = {
    -- ---- Moved from `flight_control.lua`'s own module-level locals
    -- (LV-0), still read by LV-1's shapers (section B, "kept").

    -- Critically-damped-or-overdamped factor for every position/rate
    -- shaper (`a_ref = omega^2*err - 2*zeta*omega*v_ref`) -- zeta>=1 is
    -- what the plan's own formula requires for "no overshoot". Kept at
    -- exactly 1 (critically damped), a judgement call, not a
    -- measurement.
    law_zeta = 1.0,

    -- Shaper bandwidths (rad/s) -- how fast each reference chases its
    -- own goal, before any rate/accel ceiling (itself now scaled by
    -- `schedule_gain_min`/`schedule_full_speed_kmh` below, LV-1
    -- section B) clips it. Owed by M0-E (the deliberate step-response
    -- probe, never flown).
    omega_heading = 0.3,
    omega_alt = 0.5,
    -- LV-1 amendment (2026-11-25, fifth re-fly, `plans/flight-lift-
    -- vector/debug-2026-11-25.md`): raised 0.15 -> 0.5. The fourth
    -- re-fly's own raised caps/gains (B/C/D above) never ran into their
    -- own ceilings because the SPEED SHAPER itself was the bottleneck:
    -- at 0.15 rad/s this critically-damped filter's own acceleration
    -- demand never approached `speed_accel_cap_mps2`, so `a_f_d` only
    -- ever reached ~0.6-1.6 m/s^2 against a 1.9 cap, and settled over
    -- ~22-50 s against the user's own ~20 s figure. 0.5 rad/s lets the
    -- demand saturate the cap within ~1-2 s and hold it through the
    -- cruise, matching the user's own description ("pitch down... in
    -- 1-2s. Keep flying... until speed about 230, then start settling
    -- for 250"). Toy-plant measurement (debug report): settle time
    -- 150->250 drops from ~32-40 s to ~18-28 s depending on the plant's
    -- own pitch-to-accel gain, with no added hunting -- made safe by
    -- `law_update`'s new `dv_ref` braking-distance ceiling (step 1,
    -- speed), without which this same raise causes overshoot/chatter.
    omega_speed = 0.5,

    -- Heading/turn channel's own accel limit is derived from this
    -- roll-in time (`r_max / T_ROLL`) rather than declared directly, so
    -- a tighter/looser `max_turn_bank_deg` (body-layer tunable, on the
    -- wire) does not need a matching accel-limit edit here. Owed by
    -- M0-E.
    t_roll = 2.0,
    heading_accel_cap_deg_s2 = 6.0,
    -- How hard the law pulls the real heading back onto its own
    -- reference path (`r_d = r_ref + k_psi*wrap(psi_ref - psi)`), in
    -- deg/s commanded per degree of drift. Owed by M0-E.
    k_heading_track = 0.3,

    -- Altitude/speed channel accel limits, before the commanded `max_
    -- accel_mps2` ceiling (body-layer tunable; the altitude side's own
    -- `max_climb_vs_mps` ceiling was REMOVED by M3's power governor,
    -- below) clips the resulting rate, and before LV-1's own `schedule_
    -- gain_min`/`schedule_full_speed_kmh` scale them by speed. Owed by
    -- M0-E.
    alt_accel_cap_mps2 = 1.0,
    -- LV-1 amendment (2026-11-24, fourth re-fly, Q2 "brisk"/E14): raised
    -- 0.5 -> 1.9 -- the user's own acceleration (150->250 km/h in ~20 s,
    -- sustained 1.6-1.9 m/s^2) against `MAX_ACCEL_MPS2` (body-layer,
    -- raised alongside this one so the dv_ref clamp does not sit below
    -- this cap). Reached in full only at/above `schedule_full_speed_
    -- kmh` (150), per the existing gain schedule above -- unchanged at
    -- low speed. Lowered 1.9 -> 1.4 with `MAX_ACCEL_MPS2` by U47
    -- (2026-12-01, sortie 14, user: "as recommeded"): level at 150-200
    -- km/h the aircraft delivered about 1.3 m/s^2 near full collective,
    -- and 1.9-2.0 held the nose at -11 to -15 deg. It caps the
    -- deceleration too. Role: this cap sets how fast the asked-for
    -- acceleration builds and how it approaches the target speed; the wire
    -- `max_accel_mps2` (body-layer `MAX_ACCEL_MPS2`) is the acceleration
    -- ceiling itself and dominates. Same figure by convention, not enforced.
    speed_accel_cap_mps2 = 1.4,

    -- Feedback gains (`a_u,d = w_ref_dot + k_w*(w_ref-w) + k_h*(h_ref-h)`,
    -- `a_f,d = dV_ref_dot + k_v*(V_ref-V)`, section C). Owed by M0-E.
    k_vs_error = 0.3,
    k_alt_error = 0.05,
    -- LV-1 amendment (2026-11-25, second iteration on the fifth re-fly,
    -- `plans/flight-lift-vector/debug-2026-11-25.md`): raised 0.2 ->
    -- 0.3 alongside `c_theta` below -- `omega_speed` alone (first
    -- iteration) got the realistic-gain toy plant to ~28-30 s, still
    -- short of the user's own ~20 s ("much too long," said twice). This
    -- term is what pushes `a_f_d`/pitch past the pure kinematic tilt
    -- while the real aircraft lags `v_ref` (the drag-compensation
    -- mechanism, not a separate fix) -- raising it directly shortens
    -- the time-to-target as well as closing the delivered-accel gap.
    k_speed_error = 0.3,

    -- ---- LV-1 (`plans/flight-lift-vector/plan.md`, "The law, in
    -- words" B): the gain schedule `G(V)` -- "about 0.3 at hover, 1.0
    -- from 150 km/h" (first cut; LV-0's card measures the real noise
    -- floor, not this schedule). `schedule_gain_min` is `G` at/below
    -- 0 km/h IAS; `G` rises linearly to 1.0 at `schedule_full_speed_
    -- kmh` and stays there above it. Multiplies the three accel caps
    -- above (`heading_accel_cap_deg_s2`/`alt_accel_cap_mps2`/`speed_
    -- accel_cap_mps2`) every frame -- "defined down to 0... gentlest
    -- value at the low end" (U1/U8: no hand-back, so the schedule is
    -- the only thing that makes LV-1 gentle below 50 km/h).
    schedule_gain_min = 0.3,
    schedule_full_speed_kmh = 150.0,

    -- ---- LV-1 (section D, "Lift-vector direction"): the cyclic's
    -- feed-forward-plus-trim split. `c_theta` is the fraction of the
    -- kinematic fore/aft tilt the feed-forward itself supplies (<=1
    -- per the plan -- "the disc tilt the fuselage needs to balance
    -- drag is unknown, so it is left to theta_i"); the remainder is
    -- learnt by the slow trim loop below. `k_phi_trim`/`k_theta_trim`
    -- give the trim loops a time constant of several seconds -- at
    -- least 3x slower than the estimator lag (~0.2 s) plus the
    -- attitude response, the plan's own stability argument (the toy
    -- plant checks this separation with the plant's gains deliberately
    -- wrong). First cut, owed by a flight.
    -- LV-1 amendment (2026-11-24, fourth re-fly, Finding 4b/Q2): raised
    -- 0.5 -> 0.85, toward the full kinematic tilt -- the user's own
    -- figure ("about atan(a/g), slightly more": ~12 deg of nose-down
    -- for 1.9 m/s^2, against atan(1.9/9.81) ~= 10.9 deg). Leaves theta_i
    -- a smaller but still real residual to learn (the fuselage-trim
    -- unknown, above), rather than reintroducing a model of it -- what
    -- changes is the onset (fast), not the several-second trim time
    -- constant below (unchanged, decision 5/"feedback, not a model").
    -- Raised again 0.85 -> 0.9 (2026-11-25, second iteration on the
    -- fifth re-fly): toy-plant sweep against the corrected plant model
    -- (acceleration proportional to pitch *past the level-flight trim*,
    -- not past zero pitch -- the first iteration's plant implicitly
    -- assumed zero pitch gives zero accel, which is wrong) found
    -- 0.9 + `k_speed_error` 0.3 lands 150<->250 km/h at ~20-22 s on
    -- both of the user's own plant-gain figures (0.17/deg hand-flown,
    -- 0.20/deg Petrovich's own delivery), reaching -14 deg within ~1 s.
    c_theta = 0.90,
    k_phi_trim = 0.02,
    k_theta_trim = 0.02,
    -- Anti-windup bound (section H): while the measured attitude is
    -- further than this from its own target (last frame's `phi_d`/
    -- `theta_d`), the trim loop is not following and holds rather than
    -- integrating a trajectory error that is really an attitude-loop
    -- lag.
    trim_hold_attitude_err_deg = 10.0,
    -- Anti-windup bound (section H): `phi_i` stops integrating in the
    -- direction that would push it past this magnitude. Deliberately
    -- tight -- `phi_i` is a secondary trim correction on top of the
    -- kinematic feed-forward `phi_ff`, never the primary driver of a
    -- real turn (a break's own 60-80 deg bank comes from `phi_ff`,
    -- which is not bounded at all). A wide bound lets a transient
    -- (e.g. an unpark mid-turn rolling back to level, where the
    -- measured acceleration lags the desired one for the whole
    -- roll-out) integrate a one-sided bias that never unwinds on its
    -- own once the aircraft settles -- confirmed with the toy plant,
    -- which could not converge within band at `60.0` and does at
    -- `8.0`. There is no longer a standing bank limit to check this
    -- against instead (F-M1).
    phi_i_bound_deg = 8.0,

    -- ---- LV-1 (section G, "Priority under limits", the ordinary
    -- chain): while the lift length is capped (collective saturated,
    -- RPM-floored or blade-stall-margined -- the same `collective_
    -- limited` flag E already computed), the shortfall is handed down
    -- speed, then turn rate, then height (U3). `k_theta_speed_give` is
    -- the extra nose-up rate per unit of capped collective rate
    -- (replaces `K_TILT_FROM_AZ_SATURATED`, "today's idea, now one
    -- entry in a chain"); `speed_give_capacity` is how much shortfall
    -- the pitch channel absorbs alone before turn rate also gives;
    -- `k_phi_give`/`phi_ff_min_scale` shrink the bank feed-forward
    -- once it does. Height gives last, by construction -- nothing
    -- here forces it, the vertical integrator (E) simply stops
    -- tracking once collective cannot rise further. First cut, owed by
    -- the LV-1/LV-2 cards.
    k_theta_speed_give = 0.5,
    speed_give_capacity = 0.05,
    k_phi_give = 4.0,
    phi_ff_min_scale = 0.3,
    -- Sortie 2026-11-20, user, verbatim (section G): "Slowing down is
    -- always pitch back and also less collective" -- a rule for the
    -- speed channel generally, not only while the lift length is
    -- capped: whenever the speed shaper is asking to decelerate
    -- (`a_f,d < 0`), the collective feed-forward is nudged down by this
    -- gain times the (capped) deceleration demand, on top of (never
    -- instead of) the ordinary vertical-error term.
    -- Debug-2026-11-27 (`plans/flight-lift-vector/debug-2026-11-27.md`,
    -- sixth re-fly, "deceleration leads to descent... should maintain
    -- altitude"): this used to bias the collective *rate* (`c_dot_
    -- nominal`), so it integrated into `u_c_i` for as long as a
    -- deceleration lasted -- several seconds -- and drove `u_c` to
    -- -1.00 while the vertical loop was asking to climb, losing ~100 m.
    -- It is now a bounded, value-level feed-forward nudge alongside
    -- `u_c_ff` (recomputed fresh every frame from the current
    -- deceleration demand, capped by `collective_speed_give_max_a_f_d_
    -- mps2` below, never integrated) -- the vertical loop's `e_u`
    -- integrator can still fully override it, the same way it already
    -- overrides `u_c_ff` itself.
    k_collective_speed_give = 0.1,
    -- The `|a_f_d|` this nudge reads is clamped to this before the gain
    -- above is applied, so a transient feedback spike in `a_f_d`
    -- (observed up to ~3.7 m/s^2 against the 1.9 cap, from `k_speed_
    -- error`'s own push) cannot drive the nudge past
    -- `k_collective_speed_give * collective_speed_give_max_a_f_d_mps2`
    -- (0.1 * 3.0 = 0.30 of collective travel, well short of saturating
    -- `u_c`). First cut, owed by the re-fly.
    --
    -- Round 2 (debug-2026-11-27.md), answering `aircraft-layer/
    -- research/2026-11-27-mi24p-rotor-engine-limits.md`'s own open
    -- question (rotor read 100-101% with collective pinned full down
    -- during the pre-fix sixth re-fly decel): this bound is also why no
    -- separate high-rotor-RPM guard is added here. The old unbounded
    -- rate bias pinned `u_c` at -1.00 (full down -- minimum blade
    -- loading, maximum rotor-overspeed risk); the shipped-gain toy
    -- plant for the same 273->108 km/h decel now bottoms at `u_c` ~0.11,
    -- nowhere near the floor, because this nudge can no longer exceed
    -- its own bound above. The mechanism that drove the rotor-RPM
    -- excursion (collective pinned at its floor) is the same mechanism
    -- Round 1 already bounded -- not a separate, unaddressed path.
    collective_speed_give_max_a_f_d_mps2 = 3.0,

    -- ---- LV-2 amendment (`plans/flight-lift-vector/plan.md`, "LV-2
    -- amendment (2026-11-27)", sections B/C/D): a break-specific bank/
    -- rate cap. The three below are all a break has of its own (BL-B150,
    -- 2026-12-03, user: "A break is not really a different rule set, it's
    -- just a faster turn with acceleration when needed"). Lua-edited
    -- data like every other field in this table (module docstring: no
    -- `lo`/`hi` bounds enforced here), never on the wire.
    --
    -- Shaper bandwidth for a break's heading-rate step (B) -- fix pass
    -- after `review-lv2.md` required fix 1. The break's own bank/rate
    -- cap (`break_max_bank_deg`, below) was built correctly but, as
    -- first shipped, reused the *ordinary* `omega_heading` (0.3) for
    -- the closed-loop shaper feeding it -- a critically-damped 2nd-
    -- order step response peaks at `err*omega/e`, independent of speed
    -- and of any ceiling above that peak, so a bare 90 deg break error
    -- only ever drove the rate to ~9.95 deg/s regardless of
    -- `break_max_bank_deg`, never reaching the cap. `break_omega_
    -- heading` is a second, break-only bandwidth so the cap has
    -- something to actually cap. `zeta` (`law_zeta`, below) is shared
    -- and unchanged, so the SHAPER's own reference (`r_ref`/`psi_ref`)
    -- is still critically damped -- zero overshoot by construction,
    -- confirmed numerically for a bare 90 deg and 180 deg step at this
    -- bandwidth, independent of the cap. First cut **1.0 rad/s**: its
    -- own natural peak rate for a 90 deg error (`90*1.0/e` ~= 33.1
    -- deg/s) exceeds every card speed's bank-derived cap (~14-29 deg/s,
    -- see `break_max_bank_deg` below), so the cap binds at (120 km/h,
    -- ~97%) to fully (180/250 km/h) rather than being inert, and the
    -- pre-existing 40 deg/s override ceiling (`BREAK_TURN_RATE_DEG_S`)
    -- binds the same way below ~88 km/h where the bank cap does not.
    -- Ordinary (non-break) heading flight is untouched -- `omega_
    -- heading` is read unchanged whenever `state.rate_override_deg_s`
    -- is nil.
    --
    -- **Known residual, measured not assumed** (fix-pass toy-plant run
    -- through the REAL heading error, with the toy plant's own first-
    -- order bank lag -- `TestBreakTurnChannel`'s/`TestLV2BreakTurnRate
    -- AndOvershoot`'s own closed loop, not this comment's idealized
    -- `r_ref`/`psi_ref` math above): the real (lagged) heading
    -- overshoots the break's own target by ~5.4-5.5 deg at 120/180/250
    -- km/h for a 90 deg break (single overshoot-and-settle, not
    -- sustained ringing -- at most 2 zero-crossings of the error, never
    -- more), growing to ~7-10 deg for a 180 deg break-away, because the
    -- aircraft's own bank cannot reverse instantly once the shaper
    -- starts decelerating. This is a property of flying the turn
    -- *faster* (any `break_omega_heading` above ~0.5 shows it, growing
    -- with the bandwidth), not a defect this amendment's zeta=1 shaper
    -- introduces -- the ordinary (slow) case never showed it only
    -- because it never turns fast enough to expose it. Not fixed here
    -- (would need a lookahead/anticipation term, out of this fix
    -- pass's scope); flagged on the LV-2 card's own "roll-out on the
    -- break heading" watch line for a live read against this measured
    -- figure.
    break_omega_heading = 1.0,
    -- Bank cap for a break's heading-rate step (B) -- reuses `law_turn_
    -- rate_at_bank`, the same function the ordinary continuous-turn
    -- branch already calls with `limits.max_turn_bank_deg`, with this
    -- break-specific angle instead; the break's own `BREAK_TURN_RATE_
    -- DEG_S` (40 deg/s, `body-layer/config/rules/flight.lua`) stays the
    -- *ceiling* this caps, never replaced.
    --
    -- LV-2 rework (2026-11-28, `plans/flight-lift-vector/plan.md`,
    -- "LV-2 rework amendment", section B) -- **60 -> 30 deg**, SUPERSEDING
    -- the earlier LV-2 amendment's 60 deg (2.0 G) design: the first
    -- LV-2 card flew and failed (`docs/acceptance/2026-11-28-sortie-
    -- feedback.md`) -- roll-in overshot to 66 deg, the vertical loop
    -- demanded full collective to hold altitude at that bank, full
    -- collective pitched the nose to +19 deg against full forward
    -- cyclic, and the pitch integrator wound to -1 under the saturation
    -- once bank came off. The user's own answer (2026-11-28 re-explore)
    -- is 30 deg "for now" -- at 30 deg the coordinated-turn lift length
    -- is `1/cos(30) ~= 1.15`, nowhere near 2.0 G, so holding altitude
    -- never demands the collective jump that pitched the nose into the
    -- sky. `break_max_bank_deg` is not scaled by margin or anything
    -- else -- the bank target is whatever this is set to whenever a
    -- break is active, full stop (BE7); what eases it when it
    -- genuinely must is the ordinary `phi_scale` in
    -- `flight_control.lua`'s own `law_update`, not this cap.
    --
    -- Raised 30 -> 40 (debug 2026-11-29, `plans/flight-lift-vector/
    -- debug-2026-11-29.md`, defect 5; user, verbatim, 2026-11-29: "BTW
    -- 40 degree bank in break turn is better than 30" -- the flown
    -- left break peaked at 40 against this 30 deg target, and the
    -- user preferred what was actually flown). At 40 deg the
    -- coordinated-turn lift length is `1/cos(40) ~= 1.31` (~1.3 G),
    -- still well short of the 66 deg overshoot (`1/cos(66) ~= 2.46`)
    -- that caused the 2026-11-28 full-collective/nose-pitch failure
    -- this constant was first lowered to fix.
    break_max_bank_deg = 40.0,
    -- The speed goal a break sets when his own is lower, km/h; a goal of this
    -- or more is left alone (`law_break_goal`). User, 2026-12-03: "build break
    -- as a level turn with 40 deg bank and acceleration to 200 km/h"; range
    -- 100-280. 0 = off: the speed goal stands.
    break_speed_goal_kmh = 200.0,

    -- ---- LV-1 (section E, "Lift-vector length"): feed-forward from
    -- the lift length the desired acceleration needs, plus an
    -- integrator on vertical-acceleration error (replaces the old `a_z`
    -- feedback-only `K_COLLECTIVE` loop). `k_lift_ff` (K_L) is
    -- deliberately small -- "a nudge, not a model": too small is a
    -- slower settle (the integrator supplies the rest), too large is a
    -- balloon. The LV-1 card's `K_L = 0` row flies the integrator
    -- alone, for comparison. `k_collective` (K_c) is reused from LV-0 --
    -- same field, new role (the vertical-accel-error integrator gain,
    -- section E, rather than the old `a_z`-feedback-error gain it
    -- replaced).
    k_lift_ff = 0.05,
    k_collective = 0.08,
    -- Pedal/blade-stall collective-rate caps, unchanged from LV-0 --
    -- still the thresholds `collective_limited`'s own flag (E, G) is
    -- computed against. **`pedal_near_limit_margin`/`collective_rate_
    -- cap_near_pedal_limit` are REMOVED** (not widened) by the low-
    -- speed yaw authority amendment (2026-11-28) -- the margin-based,
    -- rate-cap-only near-pedal-limit guard they fed is superseded
    -- entirely by the pedal-ceiling ease below, same posture as the
    -- 2026-11-25 rotor-RPM-warning fix superseding its own margin-
    -- based freeze-only guard.
    retreating_blade_stall_margin_kmh = 20.0,
    -- Debug-2026-11-27, round 2 (`plans/flight-lift-vector/debug-2026-
    -- 11-27.md`): this zero freeze is *why* the sixth re-fly's own
    -- 273->108 km/h decel still loses ~19 m in the toy plant with
    -- Round 1's fix and the shipped gains both active -- not the speed-
    -- give nudge Round 1 bounded. While IAS sits at/above `retreating_
    -- blade_stall_ias_kmh - retreating_blade_stall_margin_kmh` (315 km/h
    -- as of round 3's V_NE-based threshold correction, was 230 km/h
    -- against the old, too-low 250 km/h limit), no collective increase
    -- is allowed at all, so the vertical loop's own climb demand cannot
    -- act until IAS drops below that line -- Decision 30's own stated
    -- posture for this guard class (`plans/flight-control/plan.md`):
    -- "the aircraft may still, worst case, lose more than 100 m ... not
    -- a defect to engineer away." Left at 0.0, not widened. **Citation
    -- corrected, round 3**: `aircraft-layer/research/2026-11-27-mi24p-
    -- rotor-engine-limits.md`'s "High side, new" paragraph says the
    -- opposite of what this comment used to claim -- raising collective
    -- near this envelope edge LOWERS rotor RPM (helps the overspeed
    -- case), the SAME direction the altitude-hold fix already pulls;
    -- the note never says raising collective is "the wrong direction."
    -- No high-side rotor-overspeed guard is built from this (out of
    -- scope for round 3, noted for LV-2) -- this field stays 0.0 purely
    -- on Decision 30's own accepted-loss posture above, not on a claim
    -- about which direction collective should move.
    collective_rate_cap_near_blade_stall = 0.0,

    -- LV-1 amendment (2026-11-25, rotor-RPM warning, superseding the
    -- margin-based `rotor_rpm_near_floor_margin_pct`/`collective_rate_
    -- cap_near_rpm_floor` freeze-only guard this replaces outright):
    -- the real Mi-24 gives the human pilot an audio warning as rotor
    -- RPM nears the limit, cueing them to ease the collective -- user,
    -- verbatim, "Petrovich won't get that audio cue, so we'll use the
    -- rotor RPM reading instead." Below this threshold Petrovich eases
    -- collective (never just holds), so rotor is meant to never reach
    -- `limits.rotor_rpm_floor_pct` (85%, the generator-trip floor) at
    -- all. First cut, tunable -- the real audio-warning threshold is
    -- unknown; 88% leaves a 3-point margin above the 85% floor for the
    -- ease to arrest the droop, informed by the RPM calibration
    -- flight's own worst case (a hand-flown full-collective rise over
    -- ~3 s took rotor to 85.4%, right at the floor).
    rotor_rpm_warning_pct = 88.0,
    -- Negative: an active decrease, not a freeze (`math.min(u_c_rate,
    -- this)` below the warning, applied unconditionally -- freezing at
    -- 0 would never recover lost RPM, only stop losing more). First
    -- cut, tunable -- owed by a flight with the warning actually
    -- engaged (the one flight that reached 85.4% flew before this
    -- guard existed).
    collective_ease_rate_near_rpm_warning = -0.3,

    -- LV-1 amendment (2026-11-24, fourth re-fly, section C/Q1): the
    -- engine-RPM-gated collective-rate schedule -- independent of the
    -- rotor-RPM warning above (engine RPM here, rotor RPM there, per
    -- the user's own 2026-11-25 "not engine RPM for this"). At/above
    -- this engine RPM, a collective increase is capped only by the
    -- existing physical/pedal-margin caps. Set to the user's own level-cruise
    -- reading, not the acceleration one: "in level flight, 170 km/h --
    -- engine RPM steady at ~93%... fast acceleration -- engine RPM
    -- ~98-100%... fast descent at collective full down -- engine RPM
    -- ~74%" (`docs/acceptance/2026-11-24-sortie-feedback.md`) -- the
    -- plan's own correction box names ~93% ("normal cruise output") as
    -- the "-> fast" threshold, not the ~98-100% reading from an
    -- acceleration already under way; **review-lv1-amendment.md,
    -- required fix 2** caught the first cut (97.0) sitting above
    -- ordinary level cruise, which would have tapered every normal
    -- level-flight collective increase to ~83% of nominal the moment
    -- U9 turns this schedule on. Only a further *increase* is ever
    -- gated (decreases, i.e. spooling down, are never the hazard).
    spooled_rpm_pct = 93.0,
    -- The other end of the taper -- the user's own "fast descent at
    -- collective full down" reading ("engine RPM ~74%"), the fully-
    -- spooled-down reference state. Below this, the increase rate
    -- tapers no further than `collective_rate_gentle_min_per_s`.
    engine_rpm_gentle_floor_pct = 74.0,
    -- The gentle minimum collective-increase rate (per second of the
    -- [-1, 1] axis) the taper above reaches at `engine_rpm_gentle_
    -- floor_pct` -- consistent with the user's own "~5 seconds" figure
    -- for a full collective swing starting from a spooled-down state
    -- (1.0 / 5.0 s ~= 0.2/s).
    collective_rate_gentle_min_per_s = 0.2,

    -- Inner tilt loop (section D, kept): `u = T + k_theta*(target-
    -- measured) - k_q*(Euler pitch rate)`, `T` integrating `k_theta_i*
    -- (target-measured)`; same form for roll with `k_phi`/`k_phi_i`/
    -- `k_p`. **LV-1 damps on Euler rates** (`est_euler_rates`, LV-0),
    -- not the body rates `q`/`p` read directly off the gyro -- "What
    -- reading the code turned up": a steady turn's own body pitch rate
    -- `q = psi_dot*sin(phi)` is not zero, so damping on it fights every
    -- coordinated turn. Units unchanged: axis command per degree of
    -- attitude error, and axis command per deg/s of Euler rate. Owed
    -- by M0-E -- the step response this loop closes on was never
    -- measured.
    theta_min_deg = -15.0,
    theta_max_deg = 15.0,
    k_theta = 0.03,
    k_theta_i = 0.015,
    k_q = 0.01,
    k_phi = 0.03,
    k_phi_i = 0.015,
    k_p = 0.01,

    -- ---- LV-1 (section F, "Pedals: fly the slip ball, always"): one
    -- integrator, one target, the ball's own centre -- never a heading
    -- or yaw-rate loop in forward flight (finding 2), and no deliberate
    -- extra pedal in a turn or break (U5 reverted). `k_ball_pedal`
    -- (K_beta) is the ball-centring integrator gain; `k_pedal_from_
    -- collective_rate` (reused from LV-0, unchanged role) is the
    -- torque feed-forward, `rotor_dir` giving its sign ("more
    -- collective -> more right pedal on the Mi-24P" -- user, 2026-11-20
    -- -- is `rotor_dir = +1`); `k_turn_coord_pedal` is a feed-forward
    -- nudge toward the turn at turn entry (same formula LV-0 had,
    -- reframed per F: its only job is to help the ball-centring
    -- integrator catch up, not to hold a deliberate ball offset --
    -- `K_BREAK_PEDAL_BIAS` and its own unwind bookkeeping are gone
    -- entirely, U5).
    --
    -- **Sign convention: positive pedal command = RIGHT pedal.** The
    -- first 2026-11-24 debug pass flipped all three gains to "positive
    -- = left"; the re-fly the same day showed that flip was wrong
    -- (user: "the pedal write is definetely reversed now, so apparently
    -- it was not before" -- the trace drove the command to -0.83 while
    -- the user saw heavy LEFT pedal), so it is reverted here
    -- (`plans/flight-lift-vector/debug-2026-11-24b.md`). The left pedal
    -- the first pass blamed on this loop came from the take itself: the
    -- pedal moves left at the instant of the take, before the law has
    -- changed its output (same debug report, question 1).
    k_ball_pedal = 0.3,
    -- LV-1 amendment (2026-11-24, fourth re-fly, section D/Q5): a
    -- proportional term on top of the integral one above -- the
    -- measured row-4 climb needed a pedal response the pure integrator
    -- could not give fast enough (ball grew to 0.12 over ~15 s before
    -- the integrator caught up). Same order of magnitude as the
    -- integral gain, first cut; added at `law_outputs` only (never
    -- integrated), mirroring `turn_coord_pedal`'s own "position overlay,
    -- recomputed fresh, never itself integrated" shape -- bit-exact at
    -- take is kept by backing its take-instant value out of `t_y`'s own
    -- seed, the same way `u_c_i` backs `u_c_ff` out of the captured
    -- collective.
    k_ball_pedal_p = 0.3,
    -- LV-1 amendment (2026-11-24, fourth re-fly, section D/Q5): raised
    -- 0.25 -> 0.6, the measured ~0.6-per-unit-collective-rate the row-4
    -- climb needed, pending the arg-42/-845 calibration row (U9).
    --
    -- "Fly it like the pilot" (2026-11-30), section B -- role narrowed
    -- to the HOVER end of the lambda blend only (`k_pedal_from_
    -- collective_rate_fast`, below, is the forward-flight end); unchanged
    -- value, LV-1's own evidence. Sortie 10's hover turns hold the
    -- collective (no slow-down exercises this coefficient directly), so
    -- it stands on sortie-7's reading alone.
    k_pedal_from_collective_rate = 0.6,
    -- "Fly it like the pilot" (2026-11-30), section B -- the forward-
    -- flight end of the lambda blend (`k_ped(lambda) = lambda*this +
    -- (1-lambda)*k_pedal_from_collective_rate`), replacing the removed
    -- `collective_coupling_slow_kmh`/`_fast_kmh` breakpoints with the
    -- existing lambda blend. Sortie 9: 0.35-0.36 at 205-240 km/h; sortie
    -- 10: 0.32-0.39 at 193-213 km/h and a regression coefficient of
    -- 0.354 (R^2 0.91) over the whole 214->10 km/h slow-down. Range
    -- 0.2-0.6.
    k_pedal_from_collective_rate_fast = 0.35,
    -- Sortie 12 design batch, item 4 (cause E, U39): the forward-flight
    -- pedal per unit collective ABOVE the knee; `k_pedal_from_collective_
    -- rate_fast` above stays the slope below it. Too little gives the right
    -- yaw at a climb level-off (sortie 12, 13); too much swings the nose
    -- LEFT there -- then fall back toward the pilot's own 0.39 (research
    -- note section 2). Sortie 12's settled-sample regression: 0.53-0.65
    -- above collective 0 (5374 samples). Medium confidence; 0.35 = off
    -- (one slope, the law before this batch). Range 0.3-0.7.
    k_pedal_from_collective_rate_fast_up = 0.6,
    -- Where the two slopes meet, in `u_c`: the regression's split point,
    -- and level trim at 150-200 km/h. At 250 km/h trim is +0.2 and there
    -- is no data above it, so a speed-scheduled knee would be a guess.
    pedal_collective_knee_u_c = 0.0,
    -- "Fly it like the pilot" (2026-11-30), section C(a) -- the speed-
    -- driven anti-torque pedal feed-forward (U30, answered by
    -- measurement): sortie 10's regression over its 214->10 km/h
    -- slow-down, `pedal_law = 0.354*u_c - 0.00228*vg_kmh + 0.280`
    -- (R^2 0.91) -- +0.23 right pedal per 100 km/h lost, independent of
    -- collective. Same direction as collective-up (less speed, more
    -- right pedal). 0 = off (reverts to LV-3's "no speed-scheduled pedal
    -- trim" if the user prefers that after reviewing the diagrams).
    -- Range 0-0.005.
    k_pedal_from_speed = 0.0023,
    -- The lever is countered with stick, in all flight (BL-B150 Stage 1,
    -- `plans/flight-lift-vector/plan.md`; user 2026-12-03: "changes in
    -- collective always need corrective adjustmens in cyclic pitch control
    -- (and pedals). The amount changes with speed"). Forward stick per 1.0
    -- of lever RAISED, at each IAS knot, linear between, flat outside; the
    -- same in a bank or a climb. `_total` at 50-250 is measured (reference
    -- flight 2026-12-03, "forward stick to cancel", one step per cell); the
    -- 0 km/h row is a first cut and 300 is held flat at 0.29. `_stay` is
    -- the part that stays in the stick trim: sortie 12's passed 0.1 at 200
    -- and above, about half the measured ratio below (first cut). The rest
    -- (`_total` minus `_stay`) is a lead that fades (`stick_lead_fade_s`).
    -- Too large pushes the nose down on a raise, too small lets it rise.
    -- Range 0-0.4 each, `_stay` at most `_total`; all zeros = off.
    stick_counter_kmh = { 0.0, 50.0, 100.0, 150.0, 200.0, 250.0 },
    stick_counter_total = { 0.05, 0.09, 0.10, 0.16, 0.22, 0.29 },
    stick_counter_stay = { 0.03, 0.05, 0.06, 0.08, 0.10, 0.13 },
    -- Time constant, s, of the lead's fade, and of the trim a LOWERING
    -- leaves behind coming in. First cut: sortie 12a's trim took a surplus
    -- out "within 4 s", the measured kick develops over 1.5 s. Range 1-6;
    -- 0 = no lead, and a lowering's trim at once.
    stick_lead_fade_s = 3.0,
    -- The lever follows a RAISE through this lag, s, so the stick leads it:
    -- full at `_full_kmh` and above, 0 at `_zero_kmh` and below, linear
    -- between. First cut, under the measured 0.5-1 s because it delays a
    -- protective raise too (0.4 s at 13 m/s of sink is about 5 m). Range
    -- 0-0.8; 0 = off.
    collective_raise_smooth_s = 0.4,
    collective_raise_smooth_zero_kmh = 100.0,
    collective_raise_smooth_full_kmh = 200.0,
    -- At this IAS and above the lever never falls faster than
    -- `collective_ff_rate_max_per_s`, outside the rank-1 guards. Measured
    -- (reference flight): where a lowering starts to pitch the nose up.
    -- Range 100-250; 10000 = off.
    collective_lower_bound_kmh = 150.0,
    rotor_dir = 1.0,
    k_turn_coord_pedal = 0.02,
    -- LV-3 amendment, U13 (2026-11-28, user, verbatim: "why is there a
    -- limit? We should allow full range."): the old `+0.5` right cap
    -- was a software limit the main loop and architect derived from
    -- the user's 2026-10-26 remark that at slow speed "there's not much
    -- right rudder left for additional right yaw" -- a description of
    -- the AIRCRAFT's own margin, never a request to cap the command.
    -- Full axis range now; the near-right-stop collective-rate guard
    -- (`pedal_near_limit_margin`/`collective_rate_cap_near_pedal_limit`,
    -- below) stays, now measured against the real stop.
    pedal_limit_positive = 1.0,
    pedal_limit_negative = -1.0,

    -- ---- "Fly it like the pilot" (2026-11-30), section C(b) -- widens
    -- the existing hover yaw-rate integral's own weight so it also
    -- holds the nose while slowing in forward flight (not only at
    -- hover): `w_yaw = (1-lambda) + lambda*band(IAS)*holding`.
    -- `yaw_hold_full_kmh` is the user's own band top (100 km/h); `_off_
    -- kmh` is a first cut, sized by the toy-plant replay and the card.
    yaw_hold_full_kmh = 100.0,
    yaw_hold_off_kmh = 130.0,

    -- ---- "Fly it like the pilot" (2026-11-30), section D -- the
    -- vertical feed-forward (kick, then settle): `vff_target =
    -- lambda*(k_w(w_ref)*w_ref + k_vff_a*a_u_goal_s)`. `k_vff_climb`/
    -- `k_vff_descent` fit sortie 10's T+12:15 climb and T+12:55 descent
    -- at ~204 km/h (steady collective per m/s of vertical speed, each
    -- direction separately -- climbing and descending need different
    -- power). Range 0-0.15.
    k_vff_climb = 0.09,
    k_vff_descent = 0.036,
    -- The ~1 s lag of vertical speed behind collective, covered by a
    -- feed-forward on the goal acceleration itself -- sortie 10 fit.
    -- Range 0-0.2.
    k_vff_a = 0.09,
    -- Clamp on the feed-forward target -- sortie 10's largest held climb
    -- offset (~0.8-0.9) and its descent offset (-0.42 at -11.7 m/s);
    -- `vff_min` is above the measured descent figure (half of full
    -- travel up), not tight to it.
    vff_max = 1.0,
    vff_min = -0.5,
    -- The follower's own rate limit toward `vff_target` -- sortie 10's
    -- fastest measured kick, 0.81/s. Since BL-B150 Stage 1 it also caps
    -- how fast the collective is lowered from `collective_lower_bound_kmh`
    -- up, so tuning one tunes the other.
    collective_ff_rate_max_per_s = 0.8,
    -- The vertical reference's own acceleration cap at speed (U31,
    -- answered yes): reached at `alt_accel_cap_fast_kmh` (200, the
    -- user's normal-speed band), blended in linearly from `schedule_
    -- full_speed_kmh` (150, where the existing gain schedule already
    -- reaches 1.0). Sortie 10 measured 2.5-2.7 m/s^2 entering a climb
    -- and 1.4-2.8 m/s^2 levelling off at ~204 km/h. Scoped to the
    -- ROUTINE shaper/braking-ceiling only (`alt_accel_cap_routine` in
    -- `flight_control.lua`) -- `floor_binding`/`terrain_binding`'s own
    -- trigger formulas keep reading the unscheduled `alt_accel_cap_
    -- mps2` (plan-check resolution, 2026-11-30: a routine-comfort
    -- schedule must never move a protective trigger's own threshold).
    alt_accel_cap_fast_mps2 = 2.0,
    alt_accel_cap_fast_kmh = 200.0,

    -- ---- LV-3 amendment (`plans/flight-lift-vector/plan.md`, "LV-3
    -- amendment (2026-11-27)"): the hover/low-speed regime. `lambda`
    -- (section A) blends every channel from the pure forward law
    -- (lambda = 1, at/above `lambda_forward_kmh`) to the hover law
    -- (lambda = 0, at/below `lambda_hover_kmh`), from horizontal ground
    -- speed (U12: the full vector length, sideways component
    -- included).
    lambda_hover_kmh = 25.0,
    lambda_forward_kmh = 80.0,

    -- Section D: the all-speed yaw damper on unexplained yaw (`e =
    -- psi_dot - psi_dot_exp`), plus the hover yaw-rate integral's own
    -- gain. `k_yaw_damp` -- the runaway's own 2-4 deg/s of unexplained
    -- yaw asks 0.06-0.12 right pedal where the ball gave zero; at hover
    -- an 8 deg/s rate error asks 0.24, inside the cap and the band.
    k_yaw_damp = 0.03,
    -- Bounds the damper's own output -- a break roll-in's bank leading
    -- yaw by ~10 deg/s would otherwise ask 0.3.
    yaw_damp_max = 0.25,
    -- Keeps `g*tan(phi)/V` finite near hover, where the damper's own
    -- forward-flight weight (lambda) is ~0 anyway.
    yaw_damp_v_floor_mps = 5.0,
    -- Hover yaw-rate integral gain -- 1 deg/s of steady yaw-rate error
    -- moves the trim 0.03/s, the same order as the ball integral.
    k_yaw_rate_i = 0.03,

    -- Section C: the hover heading shaper -- calm, no more than 10 s
    -- for a 45 deg change (finding 3: 0.7 rad/s with an 8 deg/s rate cap
    -- and the hover accel cap reaches within 2 deg in ~9.7 s, zero
    -- overshoot).
    hover_omega_heading = 0.7,
    hover_yaw_rate_max_deg_s = 8.0,

    -- Section B: the drift hold -- lateral cyclic against sideways
    -- ground speed near hover (crosswind countering). 1 m/s sideways
    -- asks 0.3 m/s^2, about 1.7 deg of bank.
    k_drift_hold = 0.3,
    -- Section B: the speed-band floor -- lets "speed 0" be in band
    -- (finding 7: `in_band_speed` can never be true at a speed goal of
    -- 0 with a pure fractional band).
    speed_band_min_mps = 1.0,

    -- Section E: the hover pedal band, in the command domain (-1..1),
    -- binding only while a commanded heading change runs (corrected
    -- 2026-11-28). `hover_pedal_band` at hover, widening to `hover_
    -- pedal_band_forward` (never binds) at `lambda_forward_kmh`.
    hover_pedal_band = 0.3,
    hover_pedal_band_forward = 2.0,

    -- Section G: low-speed gentleness -- the goal-driven acceleration
    -- (never the feedback) is slewed below `lambda_forward_kmh`, jerk
    -- `goal_jerk_hover_mps3` at hover widening to `goal_jerk_edge_mps3`
    -- at the edge (no slew at lambda = 1). First cut: 0.5 m/s^3 at
    -- hover is about 2.6 deg/s of goal-driven pitch change.
    goal_jerk_hover_mps3 = 0.5,
    goal_jerk_edge_mps3 = 5.0,

    -- ---- Write bias (output stage, `plans/flight-lift-vector/debug-
    -- 2026-11-24c.md`, finding 1): in flight the pedal write lands a
    -- near-constant offset away from the command -- `arg 1103 ~= 0.32 -
    -- command` at every take of the 2026-11-24 data flight, both seats,
    -- 40-61 m/s, collective 0.26-1.0 (0 on the ground, M0-B; ~0.16 on
    -- probe v2). Cause in DCS unknown. `flight_control.lua` writes
    -- `intended + bias` (command domain, positive = right pedal) so the
    -- pedal sits where the law means it: the seed makes the first frame
    -- of a take bumpless; the bias is then learnt online from
    -- `written - measured` while the write is steady, and kept across
    -- takes for the mission. Only axes listed in `write_bias_seed`
    -- take part; pitch, roll and collective follow their commands with
    -- no offset in the same data, so they are not listed.
    write_bias_seed = { pedals = 0.32 },
    write_bias_bound = 0.5,       -- |bias| never exceeds this
    write_bias_tau_s = 3.0,       -- learning time constant
    write_bias_settle_s = 1.0,    -- write steady this long before learning (pedal 98% settled, M0-B)
    write_bias_settle_band = 0.02, -- "steady" = within this of where it settled
    -- An axis whose law target has been non-finite this long, s, in a
    -- row (the write holds its last value meanwhile) hands the controls
    -- back, cause `output_hold` (U44, user 2026-12-01: "agreed" to the
    -- re-review's "about a second"). First cut: no known path reaches
    -- it, so no flight sets the number. Shorter releases on a glitch,
    -- longer flies a frozen axis while the status says active.
    output_hold_release_s = 1.0,

    -- Below this residual turn rate (deg/s), a turn-mode roll-out
    -- counts as "settled" and the law switches internally to heading
    -- mode, holding the heading the roll-out stopped at; also the
    -- threshold below which the turn-entry pedal nudge (F) is zero
    -- rather than a vanishing non-zero value.
    turn_settle_deg_s = 0.3,

    -- ---- Estimator (LV-0). Nothing here changed by LV-1.

    -- Estimator and law update rate (plan, "Update rate, not every
    -- frame", user 2026-11-20 verbatim: "I'd say 30Hz would be plenty").
    -- First cut; LV-0's card measures whether this is too fast/slow for
    -- the noise floor. **Both the estimator's own `LoGet*` reads
    -- (`est_due`) and `law_update` itself (`law_due`) are gated to this
    -- rate, from LV-1 on (review-lv1.md, required fix 1)** -- on
    -- different frames from each other, never the same one; `law_
    -- outputs` still runs and writes every frame.
    law_hz = 30.0,

    -- Which raw telemetry source the estimator differentiates/averages
    -- for world-frame velocity -- `"position"` (least-squares slope of
    -- `LoGetSelfData().Position`) or `"vector"` (running average of
    -- `LoGetVectorVelocity`). `"vector"` for LV-1 on (decided from the
    -- LV-0 sortie trace, main loop, `docs/acceptance/
    -- 2026-11-23-sortie-feedback.md`, "Row (e) answered": same axes and
    -- signs as the position slope across every row the card flew,
    -- including sideslip, with the only offsets (~0.2-0.4 m/s) in the
    -- two steep turns -- the position slope's own centre-of-window lag,
    -- which `LoGetVectorVelocity` does not carry). `"position"` stays
    -- selectable (plan, section A).
    velocity_source = "vector",

    -- Running-average window lengths (seconds), chosen as multiples of
    -- the blade-pass period so vibration falls in the average's null
    -- (plan, section A) -- first cut; LV-0's trace measures the real
    -- spectrum before LV-1 relies on them.
    w_v_s = 0.1,
    w_a_s = 0.2,
    w_a2_s = 0.1,
    -- Ball running-average window -- same order of magnitude as the
    -- acceleration window (`w_a_s`), since the ball's own update rate
    -- is in the same ballpark as the control args (~25 Hz) and the
    -- same vibration-averaging reasoning applies; no separate
    -- measurement exists yet (plan Risks: "the ball arg's own update
    -- rate is unknown").
    w_b = 0.2,

    -- Slip-ball calibration (2026-11-20 calibration flight,
    -- `aircraft-layer/research/2026-11-20-slip-ball-recon.md`): centred
    -- reads about +0.03, usable range is roughly +-0.5 (full pedal
    -- reached -0.38/+0.51), not +-1.
    ball_centre = 0.03,
    ball_usable_range = 0.5,

    -- ---- BL-16 M3 (`plans/flight-lift-vector/plan.md`, "M3
    -- amendment"): the terrain look-ahead's own loop constants (never
    -- wire-carried -- the grid geometry/floor are body-layer's `tuning.
    -- py` job; these are how the law reacts to what it is handed).

    -- How far ahead of arrival the climb is established (B): `w_i =
    -- (R_i - A) / max(d_i/V_f - terrain_lead_s, terrain_tau_min_s)`.
    -- Judgement call -- the time to set up a climb at the accel cap.
    terrain_lead_s = 2.0,
    -- Bounds `w_i` for a point almost reached (division-by-near-zero
    -- guard, the project's own convention) -- judgement call.
    terrain_tau_min_s = 1.0,
    -- Below this ground speed along the nose, nothing ahead is urgent
    -- (E8: hover/pedal-turn must not pump height) -- ~11 km/h,
    -- judgement call.
    terrain_min_speed_mps = 3.0,
    -- A grid older than this (model time since receipt of its own
    -- `seq`) gives no demand -- judgement call, the plan's own "~1-3 s
    -- old when the law first uses it" latency plus margin.
    terrain_max_age_s = 5.0,
    -- Kill switch (E): `false` flies the floor beneath with no
    -- look-ahead, if the data path misbehaves on the card.
    terrain_lookahead_enabled = true,
    -- Power governor (C, replaces the removed `max_climb_vs_mps`
    -- ceiling): while the lift length is capped, `w_ref` is held
    -- within this many m/s of measured `w` -- the reference then
    -- tracks what the aircraft can actually do. Judgement call, first
    -- cut.
    w_ref_lead_max_mps = 2.0,
    -- Absolute lower bound the speed give never crosses, whatever the
    -- commanded speed (R1-a, main-loop assumption, stated to the user):
    -- below roughly the minimum-power speed slowing further costs climb
    -- rather than giving it. A commanded speed at or below this gives
    -- no speed at all -- height gives instead.
    speed_give_floor_kmh = 100.0,
    -- How far speed gives below the COMMANDED speed before a climb
    -- simply goes slower instead (D/R1-a, user, verbatim, 2026-11-28:
    -- "Trade speed for lift when necessary, but slowing to 100 km/h is
    -- overkill. Instead slow down enough to get lift, but speed delta
    -- should typically not exceed 50 km/h"). "Typically" = a tunable
    -- default, not a hard law; the absolute `speed_give_floor_kmh`
    -- above still bounds it from below.
    speed_give_max_delta_kmh = 50.0,
    -- Ease-down cap on the return after a terrain-driven climb (C, U20
    -- answered, verbatim: "put it at most 10. Slow speed limits
    -- apply" -- Decision 31's VRS guard, below 50 km/h, is unaffected
    -- and still caps the descent tighter, at 4 m/s, when it binds).
    terrain_ease_down_mps = 10.0,

    -- Debug 2026-11-29 (`plans/flight-lift-vector/debug-2026-11-29.md`,
    -- defect 2; widened by the user the same day into the standing
    -- "sane values, always" rule, root `CLAUDE.md`): "needed means
    -- needed" (`floor_binding`/`terrain_binding`, above) bypasses the
    -- ORDINARY comfort cap (`alt_accel_cap_mps2`) once genuinely
    -- binding, but a protective demand must still be bounded by what
    -- the Mi-24P's collective/rotor system can plausibly produce --
    -- the sortie's own 1458 m/s^2 and 59-89 m/s are not that. First
    -- cut, same posture as every other judgement-call constant in
    -- this table -- the card is where this gets checked against real
    -- collective authority.
    --
    -- Reuses the measured value of the superseded (never-shipped)
    -- `floor_binding_accel_cap_mps2` -- 5x the ordinary comfort cap,
    -- which the architect's own toy-plant probe showed closes both
    -- the -8 and -10 m/s established-sink cases to <0.5 m residual.
    protective_accel_cap_mps2 = 5.0,
    -- A belt-and-suspenders bound on the reference itself (`w_ref`),
    -- not only on the acceleration that drives it -- a sustained
    -- protective demand could otherwise still integrate past a sane
    -- vertical speed even under the accel cap above. Judgement call:
    -- a notch above `terrain_ease_down_mps` (10.0), which is this
    -- law's own existing idea of "fast but sane" for the opposite
    -- (descending) direction.
    protective_w_cap_mps = 12.0,

    -- ---- Debug 2026-11-30 (sortie 12, causes A/B, `plans/flight-lift-
    -- vector/debug-2026-11-30-s12.md`, "Fix pass (A+B)"; "sane values,
    -- always") -- bounds on the vertical acceleration demand `a_u_d`
    -- itself, as fractions of g, whatever branch produced it.
    --
    -- Downward: no branch, routine or protective, needs a large
    -- negative vertical acceleration. Sortie 12 reached -6.5 m/s^2,
    -- which dumped the collective and (through the tilt feed-forward's
    -- `1/(g + a_u_d)`) pushed the nose over and banked 67 deg. First
    -- cut, the diagnosis's own number: 0.3 g. The tilt feed-forward's
    -- own denominator floor (`TILT_FF_MIN_UP_G`, `flight_control.lua`)
    -- is the matching 0.7 g.
    a_u_d_down_max_g = 0.3,
    -- Upward: 1 g, i.e. 2 g of lift asked of the rotor at most. First
    -- cut -- a ceiling, not a tuning value: above every `a_u_d` flown
    -- in sorties 11-12 (max 7.3 m/s^2) and above `protective_accel_
    -- cap_mps2` (5.0) plus its feedback terms, so no floor or terrain
    -- arrest is weakened by it.
    a_u_d_up_max_g = 1.0,
    -- The slip ball's pedal share (P and I) is weighted by MEASURED
    -- load factor: none at or below `ball_load_zero_g`, whole at or
    -- above `ball_load_full_g`, linear between. The ball is lateral
    -- over normal specific force, so unloaded it saturates and means
    -- nothing (sortie 12: 0.99 at 0.03 g, +0.40 right pedal into a
    -- right yaw). First cut: zero at 0.5 g is the diagnosis's number;
    -- full at 0.7 g is chosen so ordinary flight is untouched (sortie
    -- 12 parts a/b, no upset: load factor never below 0.68).
    ball_load_zero_g = 0.5,
    ball_load_full_g = 0.7,

    -- ---- Sortie 12 design batch (2026-11-30, `plans/flight-lift-
    -- vector/plan.md`, "Sortie 12 design batch", item 1) -- the ROUTINE
    -- vertical rate band. "Routine" = no floor, terrain or pedal
    -- binding; every one of these yields to a protective binding
    -- and to the rank-1 collective guards.
    --
    -- Routine sink target, m/s, from `routine_descent_full_ias_kmh` up
    -- (below it the U43 ramp, and below 50 km/h the VRS caps, rule). User, verbatim: "8 m/s in general
    -- unless slow speed regime rules override it." Range 2-10; never
    -- above `routine_descent_rate_max_mps`.
    routine_descent_rate_mps = 8.0,
    -- Hard ceiling on the measured routine sink, m/s. User, verbatim:
    -- "Definately not more than 10 m/s." Past it the collective may not
    -- go lower and the sink wall (`k_sink_ceiling`) pulls back up.
    routine_descent_rate_max_mps = 10.0,
    -- IAS, km/h, at which the routine sink limit reaches
    -- `routine_descent_rate_mps`; from the VRS threshold (50 km/h,
    -- 4 m/s) it rises linearly to here instead of stepping at 50 (U43,
    -- user 2026-12-01: "ramp, please"). The 80 is the user's sortie-8
    -- line: "80 km/h is not hover speed, not vortex ring territory yet
    -- either". Off: at or below the VRS threshold (the old step).
    routine_descent_full_ias_kmh = 80.0,
    -- The sink wall's gain, per second: 2 m/s of sink past the ceiling
    -- asks for 2 m/s^2 up. First cut; range 0-2. The law clamps the
    -- wall's own contribution at 0.3 g (step 1's `a_u_d` bound).
    k_sink_ceiling = 1.0,
    -- Lowest collective lever in a routine descent, in `u_c` (-1 = lever
    -- fully down, so -0.5 = 25 % lever). User: "I fly about 8-10 m/s at
    -- 200 km/h. That's about 30% of collective" (= -0.4), plus 0.1 of
    -- room for the feedback (debug-2026-11-30-s12.md); U35. Rank-1
    -- guards (rotor RPM) still lower through it.
    routine_collective_min = -0.5,
    -- Routine climb target, m/s, at every speed. Sortie 10: 8.5-10.5 m/s
    -- at ~200 km/h with the lever at 80-90 %; user, 2026-12-01: "I
    -- climbed at 8-10 m/s at ~220 km/h." A target below the maximum
    -- leaves power for an acceleration. First cut (U34).
    routine_climb_rate_mps = 8.0,
    -- Near the floor the routine descent slows so the floor trigger
    -- (stopping at `alt_accel_cap_mps2`) never calls it too fast: the
    -- sink stays under sqrt(2 * this * alt_accel_cap * height above the
    -- floor). First cut, 10 % inside the trigger's own test; range
    -- 0.5-1.0. Binds only within about 36 m of the floor.
    floor_approach_cap_frac = 0.9,

    -- ---- Sortie 12 design batch, item 2 -- climb and speed change
    -- together. User, verbatim: "In normal flight law, both. It's a
    -- balance of course ... Max is not the point, balance is and
    -- reaching derired values." Speed now yields for a climb only under
    -- floor or terrain protection.
    --
    -- "Out of power" in routine flight: the collective on its stop, or a
    -- shortfall lasting this long, s. A shorter engine-schedule shortfall
    -- while the engines spool is not "out of power". Diagnosis first cut;
    -- sortie 12c's spool-up shortfalls lasted under 1 s at a time.
    power_limited_persist_s = 1.0,
    -- When out of power in routine flight, the acceleration is allowed
    -- the same share of its own rate as the climb is getting of the
    -- climb wanted -- this leans it: above 0.5 favours speed, below
    -- favours climb. First cut, an even split (U33); range 0.2-0.8.
    routine_power_share_accel = 0.5,
    -- The acceleration never drops below this share of its rate while
    -- out of power ("neither goes to zero"): 0.2 of 1.4 m/s^2 (U47) is
    -- under 2 deg of nose. First cut; range 0-1.
    routine_accel_min_share = 0.2,
    -- The smallest climb-rate span the share is measured against, m/s:
    -- larger makes the balance softer. First cut, half the climb target.
    -- The first knob if the nose nods in a power-limited climb.
    routine_balance_min_span_mps = 4.0,
    -- Sortie 14 fix 2 (U46, user 2026-12-01: "as recommeded"): the
    -- collective position as `u_c` (arg 1102, -1 lever down .. +1 lever
    -- up; 0.8 is about 90 % lever) from which the share above starts to
    -- ease in, reaching it in full on the stop. Lower is smoother and
    -- slower to speed; 1.0 is the old on/off switch at the stop, which
    -- cycled the nose about every 5 s in a level acceleration (s14b).
    -- Source: the pilot "climbed 8.5-10.5 m/s at about 200 km/h with the
    -- collective at 0.8-0.9, not on the stop" (plan, item 2; that figure
    -- is `u_c`, sortie-10 climb at +0.93). First cut;
    -- range 0.5-0.95, the law holds it to 0.5 and above.
    routine_power_soft_collective = 0.8,

    -- ---- Sortie 12 design batch, items 3 and 5 -- pitch on a speed
    -- change. User: 250 -> 150 "initial pitch up is too strong";
    -- 150 -> 250 "OK".
    --
    -- The stick trim integrator sees at most this much nose error, deg:
    -- the stick's proportional term still sees all of it, but the trim
    -- stops charging on a target far ahead (sortie 12a: 0.3 of surplus
    -- trim = ~10 deg of overshoot). Diagnosis first cut; range 1-10.
    pitch_i_err_clamp_deg = 3.0,
    -- How fast the asked-for acceleration may swing toward LESS
    -- acceleration (nose coming up), m/s^3; toward more (nose going down)
    -- keeps `goal_jerk_edge_mps3`. 1.5 brought a 1.9 m/s^2 deceleration in
    -- over ~1.3 s (it took 0.4 s on sortie 12); the pilot's pitch changes
    -- take seconds (research note section 7). U36. Since U47 the
    -- reference's own jerk is bounded by `speed_accel_cap_mps2` (1.4), so
    -- at the shipped values this limit does not bind: only a value below
    -- about 1.4 acts (review-2026-12-01-s14-fix2, defect 1). Range 0.3-5,
    -- any value at or above `speed_accel_cap_mps2` = off.
    goal_jerk_nose_up_mps3 = 1.5,
    -- A real integral on the speed error (IAS above hover speed), deg/s
    -- of nose trim per m/s: about 10 s against the proportional term's
    -- 1.58 deg per m/s. The law used to settle ~10 km/h short (sortie 12:
    -- 240 IAS at "speed 250"). Range 0-0.5; 0 = off.
    k_speed_i = 0.15,
    -- The speed error the integral sees is clamped to this, m/s. First
    -- cut: the size of the offset seen (about 10 km/h).
    speed_i_err_clamp_mps = 3.0,
    -- The integral holds while the speed reference itself moves faster
    -- than this, m/s^2. First cut: about a tenth of the acceleration cap.
    speed_i_dv_ref_max_mps2 = 0.2,

    -- ---- Sortie 12 design batch, item 6 -- terrain following, the 10 %
    -- rule (U37). User, verbatim: "If terrain elevation change affects
    -- desired AGL by <=10%, ignore it. When the effect passes 10%, then
    -- climb/descend to match the desired alt."
    --
    -- With an AGL goal, once settled he flies LEVEL over a frozen ground
    -- datum and lets the AGL drift up to this fraction of the set AGL
    -- before following the ground again (or sooner, for a rise ahead that
    -- would take him past it). 0 = off: always follow the ground, the law
    -- before this batch. Range 0-0.2.
    terrain_follow_deadband_frac = 0.10,
    -- Level flight resumes only once back within this fraction of the
    -- deadband (0.3 x 10 % = 3 % of the set AGL), so the mode cannot
    -- enter and leave on the same number. First cut; range 0.1-0.8.
    terrain_follow_release_frac = 0.3,
    -- ...and only while his vertical speed is under this, m/s ("HOLD
    -- begins only once he has settled"). First cut, not a plan number:
    -- without it the toy plant entered HOLD at 3.6 m/s of sink on its way
    -- through the band and left it again 3 s later. Range 0.5-3.
    terrain_follow_settle_mps = 1.0,
    -- Ground avoidance ignores a point ahead standing no more than this
    -- fraction of the floor clearance above the ground beneath (5 m at
    -- 50 m); once it fires it still clears the point by the full
    -- clearance. User: "10% also for the floor, temporarily" (U38). 0 =
    -- off: any relief at all fires it, as flown on the M3 card.
    floor_relief_deadband_frac = 0.10,
    -- Sortie 14 design pass, U48 (user, 2026-12-01: "OK for U48-50"):
    -- floor protection takes over only this fraction of
    -- the floor below it (47.5 m at 50 m), or sooner for a sink too fast
    -- to stop by then; the normal law still holds the floor itself.
    -- Larger lets a gust dip further before protection steps in (toy
    -- plant, 6 m/s gust: lowest 46.4 m at 0.05). 0 = off: any sink below
    -- the floor calls protection (toy plant: 37 short episodes in ten
    -- minutes at "altitude 50", none at 0.05). The law holds it to 0-0.1
    -- ("10% also for the floor, temporarily", U38).
    floor_dip_tolerance_frac = 0.05,

    -- ---- Sortie 14 design pass (2026-12-01), item 1 -- the just-in-time
    -- terrain climb. With an AGL goal and not in level-hold, the routine
    -- law climbs at the ground's own rise rate, read over this many
    -- seconds of flight ahead on the track, so the collective comes in
    -- before the foot of a slope and eases before the crest. Longer starts
    -- earlier and smooths more. First cut 2 x `terrain_lead_s`, so the
    -- window's mean lead is the collective's ~2 s lag (sortie-10 traces);
    -- the toy plant, with ~1 s of lag, prefers 2. Range 2-6; 0 = off, no
    -- routine early climb at all (feedback and ground avoidance only).
    terrain_follow_window_s = 4.0,
    -- Only grid points within this distance of the track count for it, m.
    -- U49 (user, 2026-12-01: "OK for U48-50"): the track only, so he does
    -- not climb for a valley's higher flank. Half the grid's 200 m column
    -- spacing; ground avoidance still watches the full width. Range 0-200.
    terrain_follow_half_width_m = 100.0,

    -- ---- Low-speed yaw authority amendment (2026-11-28,
    -- `plans/flight-lift-vector/plan.md`, "Low-speed yaw authority
    -- amendment") -- the live-corrected pedal ceiling (section A), the
    -- ease that replaces the removed near-pedal-limit guard (section
    -- B), the speed-up fallback (section C), and the hover-turn rate
    -- scaling (section C, E8). Every field here is new.

    -- Seed for the right/left pedal ceiling, in the physical/post-bias
    -- command domain (measured off the arg, same domain `p_meas`
    -- lives in) -- the stops-OFF right-pedal pin two independent probe
    -- runs measured (`aircraft-layer/research/2026-11-28-mi24p-pedal-
    -- stops.md`), flat with airspeed 14-140 km/h. Petrovich already
    -- always flies with the stops off (the sortie-feedback "stops
    -- decision 2"), so this is the seed, corrected live from the
    -- observed pin thereafter (section A).
    pedal_ceiling_seed_positive = 0.678,
    -- **Unmeasured** -- no stops-off LEFT-pedal probe run exists; a
    -- symmetric guess from the right-side number (Risk, named in the
    -- plan). The live learner self-corrects on the first flight that
    -- genuinely pins left.
    pedal_ceiling_seed_negative = -0.678,
    -- Shared by the near-ceiling ease trigger (B), the "at the stop"
    -- ceiling-vs-bias-learner gate (A), and E8's turn-rate scaling --
    -- one number, not several independently-tuned ones.
    pedal_ceiling_margin = 0.05,
    -- Slower than `write_bias_tau_s` (3.0) -- a wrong ceiling
    -- correction is higher-stakes than a wrong bias (it changes when
    -- Petrovich eases collective or gives up a hover turn's rate).
    pedal_ceiling_tau_s = 5.0,
    -- A learned ceiling this low would mean almost no pedal travel --
    -- treat as implausible, cap the damage.
    pedal_ceiling_bound_lo = 0.3,
    -- Never learn past the write/axis end itself.
    pedal_ceiling_bound_hi = 1.0,
    -- The ease's own vertical-channel acceleration demand (section B)
    -- -- first cut: a gentle, steady descent demand, smaller than
    -- `alt_accel_cap`'s own schedule-ignorant ceiling. A dedicated
    -- constant rather than reusing `collective_ease_rate_near_rpm_
    -- warning`'s literal value (U23): that one acts on `u_c_rate` (a
    -- lever rate), this one on `a_ref_h` (a vertical acceleration
    -- reference) -- two different physical quantities, so sharing one
    -- number across them would be a coincidence, not a real shared
    -- mechanism.
    pedal_ceiling_ease_accel_mps2 = 0.5,
    -- How close to `F_eff` counts as "no height to spare" before
    -- easing hands off to speeding up (section C).
    pedal_no_height_margin_m = 5.0,
    -- The speed the pedal-ceiling speed-up fallback (E7) climbs
    -- toward -- the pilot's own trim: right-pedal need is roughly half
    -- the hover value by 50-70 km/h (`aircraft-layer/research/
    -- 2026-11-28-mi24p-hand-flown-trim-and-transitions.md`). U24
    -- (user, verbatim, 2026-11-28): "60 for now".
    pedal_recovery_speed_kmh = 60.0,
    -- E8: a commanded hover turn never slows to a full stop purely
    -- from pedal margin, only down to this fraction of its nominal
    -- rate. U25 (user, verbatim, 2026-11-28): "ship now".
    pedal_turn_rate_floor_frac = 0.3,

    -- ---- Debug 2026-11-29 (sortie-3 batch, `plans/flight-lift-vector/
    -- debug-2026-11-29-s3.md`, item 1/2) -- the commanded-climb-only
    -- pedal-margin limit no longer bites linearly from zero pedal; it
    -- is 1.0 (no reduction) until the margin enters this band near the
    -- stop, then ramps to 0 exactly at the stop. User, verbatim: "2 -
    -- accepted" (answering the main loop's own recommendation of
    -- "within ~0.1 of it"). First cut, the card is where this gets
    -- checked against a real, flown climb into the ceiling.
    pedal_climb_margin_band_frac = 0.1,
    -- Item 2 ("speed up ... at any height"): the speed-up trigger's own
    -- "truly pinned" threshold -- deliberately tighter than the climb
    -- band above (this is the last-resort case, not the graded taper),
    -- so the speed-up only fires once there is genuinely nothing left
    -- to give. First cut, unmeasured against a real flight.
    pedal_truly_pinned_margin_frac = 0.02,

    -- ---- BL-B154, the one law (`plans/flight-law-one-law/plan.md`,
    -- section 5, "New constants", with the values of 1.13 in force).
    -- Read by the estimator's added signals (`flight_signals.lua`), the
    -- law selection at a take and the one law (`flight_law_one.lua`);
    -- today's law reads none of it. The one law also reads existing
    -- fields above where the plan says "existing" (the generator's caps,
    -- `k_*_error`, `omega_*`, the routine rates and floor, the ball and
    -- yaw-damping pedal gains). Each would want the X-T26 tuning
    -- mechanism if this subproject grew one.
    one_law = {
        -- Steps in the common box filter (plan 1.1: angular acceleration,
        -- lift-row acceleration, control positions, angle of attack, rotor
        -- and engine RPM): 0.115 s at the measured 0.038 s law step (1.13).
        -- Source: measured noise. Range 2 to 6.
        filter_n = 3,
        -- Control-to-acceleration lag, in estimator steps: each filtered
        -- control position is taken this many steps back, so it describes
        -- the same instant as the acceleration it is compared with (plan
        -- 1.1, "filtered alike"). Measured in Stage 0 (1.13): cockpit to
        -- acceleration 0.055 to 0.10 s for the stick (2 steps of 0.038 s),
        -- 0.01 to 0.065 s for lift (1), 0.06 to 0.095 s for the roll stick
        -- (2, a first cut). Pedals 0 (not solved at speed before Stage 7).
        -- Range 0 to 4.
        lag_steps = { pitch = 2, roll = 2, collective = 1, pedals = 0 },
        -- Steps in the load factor's box: 0.27 s at the measured 0.038 s
        -- law step (plan 1.1, 1.13).
        load_box_n = 7,
        -- The rotor RPM's rate is its change over this window, after the
        -- box (plan 1.11, amendment 2: 0.4 s, 12 steps). First cut. Range
        -- 0.2 to 0.6 s.
        rpm_rate_window_s = 0.4,
        -- Bound on that rate, % per second either way: the measured range
        -- (hand-flown 0.1th to 99.9th percentile, -4.5 to +5.7). Fixed.
        rpm_rate_bound_pct_s = 5.0,
        -- Below this IAS at a take today's law flies even with the one-law
        -- flag file present (user, U66/A4). Since amendment 14 (1.25 D14-1)
        -- the take seam is its one reader with `slow` on: it stays 100 until
        -- card 12 part B has its go, then becomes 0, and the name goes with
        -- the seam in Stage 8. With `slow` off it is still the lowest speed
        -- goal the one law flies and the climb's open end's foot (the law of
        -- 1.23). In flight 0 or 100 (`min_take_ias_kmh`).
        min_take_ias_kmh = 100.0,

        -- ---- Stage 1: the law (plan section 1, values of 1.13). A
        -- control's "/s" is cockpit units per second on its -1..+1 scale.

        -- Longest step time counted in a pace: a pace is a rate, and the
        -- movement allowed in a step is the rate times the step's own time,
        -- taken as at most this (1.13). First cut: the 95th percentile step
        -- is 0.040 s, the longest met 0.202 s. Range 0.04 to 0.1 s.
        step_dt_max_s = 0.05,

        -- Effect matrix (1.7, amendment 1; 1.13: checked on written steps,
        -- 0.78 to 1.24 of the stick cell, 0.69 to 1.06 of the roll cell).
        -- Stick to nose: k_V * (a_p + b_p * load), deg/s^2 per 1.0 (hand-
        -- flown fit, b_p +-5). Each +-30 %.
        a_p = 29.0,
        b_p = 30.0,
        -- Roll stick to bank: a_r + b_r * load, deg/s^2 per 1.0 (b_r +-20).
        a_r = 60.0,
        b_r = 92.0,
        -- The fall of the stick's effect with speed (the stub wings carrying
        -- load, inferred), km/h -> factor, held at the ends.
        k_v_table = { { 50.0, 1.07 }, { 100.0, 1.05 }, { 150.0, 1.02 },
            { 200.0, 0.99 }, { 250.0, 0.92 }, { 275.0, 0.89 } },
        -- The load enters a cell bounded to this range, g: the range the fit
        -- covers (1.7). Fixed.
        load_min_g = 0.5,
        load_max_g = 2.0,
        -- Cross cells, deg/s^2 per 1.0 (measured only, 1.7): roll stick to
        -- nose, stick to bank, left pedal to bank (left pedal rolls right;
        -- Stage 0 measured -40 and -33 for right pedal).
        pitch_from_roll_stick = -4.0,
        roll_from_stick = -20.0,
        roll_from_pedal_left = 45.0,
        -- Stick aft to upward acceleration, m/s^2 per 1.0 per km/h: turning
        -- the nose turns the speed vector (0.9 at 50 to 2.9 at 250, 1.7).
        lift_from_stick_per_kmh = 0.012,
        -- Collective to upward acceleration, m/s^2 per 1.0 in level flight,
        -- times cos(bank) * cos(nose), the product not under
        -- `lift_cos_min` (1.13: 6.2 to 7.0 level, 4.5 to 4.6 in a 43.6 deg
        -- bank). First cut inside +-30 %; range 5.0 to 8.0, floor fixed.
        lift_cell = 6.5,
        lift_cos_min = 0.5,
        -- Gain per solved row (1.7): pitch, roll, lift. First cut; the toy
        -- window is 0.7 to 1.5 of the true effect. Range 0.3 to 1.5.
        w_pitch = 1.0,
        w_roll = 0.7,
        w_lift = 0.5,
        -- The lift row asks, on top of the wanted upward acceleration, for
        -- the lift the vertical speed is about to take (1.16 (4), D6-3):
        -- the factor is 1 + min(scale x loss x `lift_ahead_s`,
        -- `lift_ahead_max`), 1.21 at 200 km/h. The loss is m/s^2 of upward
        -- acceleration per m/s of vertical speed, a straight line in IAS
        -- (km/h): rotor + wing_per_kmh x IAS (Part 2, main-loop addition
        -- 2026-12-06; the wing's share grows about with speed,
        -- `research/2026-12-06-mi24-wing-lift-share.md`). Both fitted by
        -- least squares to the replay tool's per-change fits of cards 2 to
        -- 4, every height change of 30 m or more (22: 3 at 150 km/h, 13 at
        -- 200, 6 at 250): 0.345 at 150, 0.53 at 200, 0.715 at 250 (measured
        -- means 0.39, 0.51, 0.73); residual 0.11 rms, 0.28 at most (a
        -- collective-limited climb at 250). The fitted value at 0 km/h is
        -- negative, so `rotor` is the line's offset over 150 to 250 km/h,
        -- not a rotor share by itself. Bounded to `lift_per_vs_min` ..
        -- `lift_per_vs_max`, fixed: the measured fits' range, 0.31 to 0.97,
        -- rounded out (the line meets 0.3 at about 140 km/h and 1.0 at
        -- about 330). Above 250 km/h nothing is measured. Until then it was
        -- a table of 0.50 at every speed, 200 km/h measured on cards 1 and 2,
        -- 2026-12-05 (0.50, 0.50, 0.54; plan 1.16 (2)). `lift_ahead_s` is
        -- the time the lift loop takes to answer (bench, 1.16 (4): 0.2 s
        -- leaves 1.5 m past, 0.4 s 0.3 m, 0.8 s over-delivers 1.13 to 1.17;
        -- range 0 to 0.8 s). `lift_per_vs_scale` range 0 to 2; 0 is off and
        -- flies as card 2 did. `lift_ahead_max` is a bound, fixed: the row
        -- never asks more than 1.5 x the wanted acceleration.
        lift_per_vs_rotor = -0.21,
        lift_per_vs_wing_per_kmh = 0.0037,
        lift_per_vs_min = 0.3,
        lift_per_vs_max = 1.0,
        lift_per_vs_scale = 1.0,
        lift_ahead_s = 0.4,
        lift_ahead_max = 0.5,

        -- Wanted turning (1.6): attitude to wanted rate (/s) and rate to
        -- wanted angular acceleration (/s), the second for roll only. First
        -- cuts; ranges 0.5 to 2 and 2 to 6.
        k_att = 1.0,
        k_rate = 4.0,
        -- Pitch's own rate gain, /s (1.14 (1)), measured in flight
        -- 2026-12-05 at 200 km/h: 4.0 circled the stick +-0.25 at 1.1 Hz,
        -- 2.5 +-0.05 at 1.3 Hz, 1.5 +-0.001 ("about still, acceptable").
        -- Range 1.0 to 2.5; raised only in flight (the toy is more
        -- forgiving than the aircraft).
        k_rate_pitch = 1.5,
        -- The nose is never asked to move faster than this, deg/s (user,
        -- U68: "6 deg/s - OK"; range 4 to 10), and the asked rate changes by
        -- at most `nose_accel_max_deg_s2` (measured: his nose changes peaking
        -- at 4 to 8 deg/s; range 5 to 15).
        nose_rate_max_deg_s = 6.0,
        nose_accel_max_deg_s2 = 8.0,
        -- The bank: at most 20 deg/s (U64, accepted; range 10 to 40),
        -- changing by at most 25 deg/s^2 (measured lower quartile 24.3 of
        -- his bank changes peaking at 12 to 25 deg/s; range 15 to 50).
        roll_rate_max_deg_s = 20.0,
        roll_accel_max_deg_s2 = 25.0,
        -- Bound on the correction asked of the nose and the bank, deg/s^2
        -- (first cuts from his 90th percentiles; ranges 10 to 40, 30 to
        -- 100). Larger than the asked bounds on purpose: an unasked nose
        -- rate of 18 deg/s is met with up to 20 deg/s^2.
        corr_max_pitch_deg_s2 = 20.0,
        corr_max_roll_deg_s2 = 60.0,
        -- Nose limits, ordinary flight and break (user, U64: "Nose between
        -- +-20 deg"). Today's law keeps its own +-15.
        nose_min_deg = -20.0,
        nose_max_deg = 20.0,
        -- The load the direction lines divide by is floored here, g
        -- (existing H14, `TILT_FF_MIN_UP_G` in `flight_control.lua`).
        tilt_floor_g = 0.7,
        -- How old the measured forward acceleration is, s: the wanted nose
        -- is counted from the nose of that moment (1.17 (3), D7-2). Measured
        -- 0.16, 0.16 and 0.11 s on cards 2 to 4 (`bench/accel_age_fit.py`);
        -- the estimator's 0.1 s mean and 0.2 s slope windows give 0.15 s by
        -- themselves. The shift is bounded to `nose_rate_max_deg_s` x this
        -- (0.9 deg). Range 0 to 0.4 s; 0 is the law of 1.16.
        accel_age_s = 0.15,

        -- The generator (1.2, 1.11, 1.12). Jerk of the height reference,
        -- m/s^3: the lift cell x 0.2 /s, so a routine height change alone
        -- moves the collective at about 0.2 /s under the 0.4 /s top (1.12;
        -- kept at 1.1 by 1.13). Range 0.6 to 2.2.
        jerk_height_mps3 = 1.1,
        -- The speed reference's change of acceleration, m/s^3: g x the nose
        -- rate (9.81 x 6 deg/s, 1.11). Its own change, m/s^4, g x the nose
        -- rate's change (9.81 x 8 deg/s^2): the plan names no value for it;
        -- derived the same way (implementation-stage1.md).
        jerk_speed_mps3 = 1.0,
        snap_speed_mps4 = 1.37,
        -- The speed reference's top acceleration, m/s^2: the one law's own
        -- copy of today's `speed_accel_cap_mps2` (1.4, which today's law
        -- keeps; U71), lowered by U80 (user, 2026-12-05, "as recommended"):
        -- a routine speed change puts the nose at most 10 deg below the
        -- horizon. Card 1's 1.4 asked 1.7 to 2.1 m/s^2 with the correction,
        -- the nose 14 deg down. Set on the toy (1.15 (7)), 200 to 250 km/h,
        -- lowest nose: 0.9 gives -9.7 deg, 0.8 gives -8.9 (wanted -8.9), 0.7
        -- gives -8.4. At 1.4 the toy reads -13.8 where card 1 flew -14.3
        -- (its nose 0.8 deg past the wanted -13.5), so 0.8 keeps about 1 deg
        -- for that; 18 s to within 1 km/h (U80's recommendation: "about 20
        -- s"). Range 0.5 to 1.4.
        speed_accel_cap_mps2 = 0.8,
        -- How long the aircraft is expected to trail an accelerating speed
        -- plan, s: the speed correction reads the plan this much x its
        -- acceleration behind (1.17 (3), D7-3). 1 / `k_att`, the time the
        -- nose takes to answer (as D5-2 uses for the bank); flown, 2.6 km/h
        -- behind at 0.8 to 1.0 m/s^2 is 0.75 to 0.9 s. Bench (toy, 150 ->
        -- 250 km/h): the early nod 1.44 deg as built, 0.17 deg with this and
        -- `accel_age_s` 0.15 s. Range 0 to 2 s; 0 is the law of 1.16.
        speed_trail_s = 1.0,
        -- Sideways jerk of the turn reference, m/s^3: g x the bank rate
        -- (9.81 x 20 deg/s, 1.11); divided by the speed for the heading.
        jerk_turn_mps3 = 3.4,
        -- The generator brakes by its own stop distance (1.14 (1)); this is
        -- the share of its own time `T_g` it keeps for the end (near the
        -- goal the rate is the distance left / (share x T_g)). Flown
        -- 2026-12-05; first cut, bench: 4 overshoots nothing and is slow, 2
        -- goes 0.7 deg past a 90 deg break. Range 1 to 4.
        gen_end_share = 2.0,
        -- How far a reference may run ahead of the aircraft, the way it is
        -- going, before its clock stops (1.2, 1.14 (3)): speed m/s, heading
        -- deg (on the steered heading). First cuts.
        lead_speed_mps = 3.0,
        lead_heading_deg = 5.0,
        -- The same for height, m (1.16 (4), D6-2: on the height itself, not
        -- the climb rate). First cut, bench: 3, 5 and 8 m arrive within 0.2 s
        -- of each other; 5 m is clear of the 1.4 to 2.1 m an ordinary change
        -- trails by, and is the user's +-10 % at the 50 m floor. Range 2 to
        -- 10 m.
        lead_height_m = 5.0,
        -- Every reference waits by slowing its own clock, never by taking
        -- the aircraft's value or rate (1.14 (3), D4-1; speed and height too,
        -- user 2026-12-05: "Everything really, should use look ahead
        -- logic"): whole until it is this share of its lead in front, stopped
        -- at the lead. One value for all three (1.14 sized it on heading
        -- only). First cut, bench: a break's roll-in to 40 deg takes 3.46 s
        -- at 200 km/h (5.09 s at 0.5). Range 0.5 to 0.9.
        lead_wait_from = 0.8,
        -- The steered heading (1.14 (3), D4-2): nose heading + sideslip -
        -- sideslip at rest. The sideslip enters bounded to `beta_max_deg`
        -- (card 4, 2026-12-06: the largest measured 16.2 deg, a 30 deg turn
        -- at 150 km/h; 1.17 (3), D7-1; it was 15 from the largest measured
        -- 10.2 deg); a bound on the input, not on what he flies. The
        -- sideslip at rest has no bound of its own (D7-1: it rests at 7.3
        -- deg at 150 km/h, 1.7 at 200, 0 at 250; the old 3 deg, from the
        -- measured +1.9 to +2.0 deg at 200 km/h and -0.5 to 0 at 250, held
        -- the nose 4 deg short at 150). It is a function of speed plus a
        -- trim (1.18 (3), D8-1, D8-2): `beta_rest_a` / V^2 + `beta_rest_b`
        -- deg, V the IAS in km/h taken inside `beta_rest_v_lo_kmh` ..
        -- `beta_rest_v_hi_kmh`, so +7.08 to -1.80 deg; the trim follows the
        -- bounded sideslip less the function with `beta_rest_tau_s` (first
        -- cut, range 3 to 10 s) only at rest. Fit (1.18 (2), 2026-12-06): 68
        -- holds on cards 2 to 6, least squares on the mean per speed
        -- (255 400, -4.27, rounded); 0.21 deg rms, 0.60 at most; 6.99 deg
        -- measured at 150, 1.89 at 200, -0.07 at 250 km/h. 150 km/h is the
        -- lowest speed with a hold (below it the 150 value holds and the trim
        -- learns the rest, Stage 7); 320 km/h a first cut above any card, so
        -- 250 to 320 km/h is the curve carried on, unflown. One aircraft, one
        -- weight, calm air: `a` and `b` are one fit and change together, and
        -- not in flight (a change steps the steered heading by its size).
        -- Both at 0, after a take at rest, is the law of 1.17 (a take with
        -- the ball out then starts the trim at 0, D8-3). A missing sideslip keeps the last
        -- offset `beta_hold_s`, then fades it at `beta_fade_deg_s` (first
        -- cuts).
        beta_max_deg = 20.0,
        beta_rest_tau_s = 5.0,
        beta_rest_a = 256000.0,
        beta_rest_b = -4.3,
        beta_rest_v_lo_kmh = 150.0,
        beta_rest_v_hi_kmh = 320.0,
        beta_hold_s = 0.5,
        beta_fade_deg_s = 2.0,
        -- Pace of asked changes (1.2): clamp(left / left_pace, pace_min, 1),
        -- falling at most `pace_fall_per_s` and recovering at most
        -- `pace_recover_per_s`. First cuts; ranges 0.1 to 1, 0.4 to 0.8, 1
        -- to 5 and 0.1 to 2 per second. `left_pace` 0 switches it off.
        pace_min = 0.3,
        left_pace = 0.6,
        pace_fall_per_s = 2.0,
        pace_recover_per_s = 0.5,
        -- Sharing when lift is short (1.4): a held value gives within this
        -- share of its goal (user, 2026-11-30 and 12-04: 10 %); a slack
        -- value moves at most `slack_rate_per_s` (first cut, 1 to 5).
        deviation_frac = 0.10,
        slack_rate_per_s = 2.0,

        -- Control left (1.8): the stop time, and the line on the collective
        -- clamp(k_left * (left - left_zero), -c_pace, +c_pace): the full pace
        -- with 0.6 or more left, no rise at 0.4, the full pace down at 0.2.
        -- Replayed over eight sorties; ranges 0.5 to 1.0 s, 0.3 to 0.5,
        -- 1.33 to 4.0 /s. `k_left` 0 switches the line off.
        t_stop_s = 0.7,
        left_zero = 0.4,
        k_left = 2.0,
        -- Row weights at a stop are 1 / max(left, this) (first cut: a
        -- divisor needs a floor; range 0.05 to 0.2).
        left_weight_floor = 0.1,

        -- The collective's pace both ways, /s (user: "5s is better"; range
        -- 0.2 to 0.6); the stick and roll stick move at most 1.5 /s and the
        -- pedals 0.8 /s (the pilot's 99.9th percentiles; ranges 1.0 to 2.0
        -- and 0.5 to 1.0).
        c_pace = 0.4,
        stick_rate_max = 1.5,
        pedal_rate_max = 0.8,
        -- Rotor RPM line (1.11, 1.12): clamp(k_rpm * (rpm 1 s ahead -
        -- rpm_zero), -c_pace, +c_pace): full pace with the RPM 1 s ahead at
        -- 89 % or more, no rise at 88 %, down at the full pace at 87 %.
        -- `rpm_zero_pct` is today's `rotor_rpm_warning_pct` (88 %, the
        -- documented minimum). Ranges 0.2 to 0.8 /s per %, 0.5 to 1.0 s.
        k_rpm = 0.4,
        rpm_zero_pct = 88.0,
        t_rpm_s = 1.0,
        -- Engine factor on the rotor line's raise side (U70, 1.12; f_max 2
        -- confirmed at 78 % engine RPM in Stage 0, 1.13): 1 at `eng_ref_pct`
        -- and above, `f_max` at eng_ref - eng_span * (f_max - 1) and below.
        -- The lower engine's RPM is bounded to 60..100 % first. Ranges 84 to
        -- 90 %, 1.5 to 5 %, 2 to 3.
        eng_ref_pct = 86.0,
        eng_span_pct = 2.5,
        f_max = 2.0,
        eng_min_pct = 60.0,
        eng_max_pct = 100.0,
        -- Blade stall line (section 3, 1.12): clamp(k_stall * (V_stall_line
        -- - IAS), -c_pace, +c_pace), V_stall_line the limit speed less
        -- `retreating_blade_stall_margin_kmh` (315 km/h). First cut, not
        -- replayable; range 0.01 to 0.04 /s per km/h.
        k_stall = 0.02,
        -- Horizon of a closing line in "lift available" (1.11), s. First
        -- cut, range 0.5 to 2.
        t_av_s = 1.0,

        -- What a collective movement is expected to do (1.7a, 1.13). Forward
        -- stick per 1.0 of raise from level, by km/h (reference flights;
        -- 275 km/h measured in Stage 0), held at the ends.
        rho_s_table = { { 50.0, 0.09 }, { 100.0, 0.10 }, { 150.0, 0.16 },
            { 200.0, 0.22 }, { 250.0, 0.29 }, { 275.0, 0.37 } },
        -- Right pedal per 1.0 of raise, by km/h, with the pedals on the
        -- sideslip (`slip_pedals` 1). 50 and 100 km/h the pilot's own ratios
        -- (Stage 7); 150 to 250 km/h 0.45 (1.20 (3), D10-4): measured at rest
        -- on card 8, 2026-12-07, 0.46, 0.47 and 0.43, one value within their
        -- scatter. Inside `expect_share` 0.5. Range 0.25 to 0.5.
        rho_d_table = { { 50.0, 0.37 }, { 100.0, 0.21 }, { 150.0, 0.45 },
            { 200.0, 0.45 }, { 250.0, 0.45 } },
        -- The same with `slip_pedals` 0, the law before amendment 10: 200
        -- and 250 km/h fitted on card 1, 2026-12-05 (1.15 (4), D5-4: 0.40
        -- and 0.50, were 0.24 and 0.23; the steady turns gave 0.36 and
        -- 0.59); 150 km/h the pilot's 0.28. At 250 it equals `expect_share`.
        rho_d_table_ball = { { 50.0, 0.37 }, { 100.0, 0.21 }, { 150.0, 0.28 },
            { 200.0, 0.40 }, { 250.0, 0.50 } },
        -- Scale on that expected pedal (1.14 (3), D4-3; found in flight:
        -- 1.13 measured the torque over the pedal's effect at 0.29 to 0.39
        -- against the table's 0.23 to 0.28). Range 0.5 to 2.0; the pedal
        -- is still at most `expect_share` of the collective's movement.
        rho_d_scale = 1.0,
        -- The pedals' pace toward a centred ball, /s per 1.0 of ball: the
        -- one law's own copy of today's `k_ball_pedal` (same value), so a
        -- change here leaves today's law alone (1.14 (3), D4-3; found in
        -- flight).
        k_ball_pedal = 0.3,
        -- The pedals close on the sideslip off rest, in degrees (1.20 (3),
        -- D10-4, D10-5, D10-7; U96 (a), the nose holds its heading). The
        -- switch: 1 on; 0 the yaw of the law before amendment 10, bit for
        -- bit (`rho_d_table_ball`, the pedals toward a centred ball, D5-3's
        -- gate as it was), so card 9 rows 1 and 2 fly "as built, then
        -- amended" with one in-flight key.
        slip_pedals = 1,
        -- Right pedal /s per deg of sideslip off rest: what `k_ball_pedal`
        -- is at 250 km/h (0.3 x 0.039 of ball per deg, measured), now the
        -- same at every speed. And right pedal per deg as a position, its
        -- change the movement (first cut; bench `yaw_collective.py`: 0.008
        -- to 0.03 all within 2.5 deg of nose movement). Both found in flight
        -- as yaw's numbers always were (D4-3). Ranges 0 to 0.03; both 0 is
        -- the ball loop as built. The sideslip off rest enters bounded to
        -- `beta_max_deg`, so the position is at most 0.30 of pedal and the
        -- rate at most 0.24 /s, inside the pedals' own 0.8 /s.
        k_slip_pedal = 0.012,
        k_slip_pedal_p = 0.015,
        -- The ball teaches the sideslip at rest in level flight only
        -- (D10-7): the height plan's rate and the vertical speed both under
        -- this, m/s (first cut, range 0.5 to 3), and the collective within
        -- `beta_rest_c_still` of its lagged value (the plan's 0.01; first
        -- cut, range 0.005 to 0.05). With `slip_pedals` 0 neither is read.
        -- The plan's third condition (live readings) is D10-6, parked
        -- (U94, 2026-12-07: "this is probably a Windows thing that Player
        -- needs to handle, not Petrovich").
        beta_rest_vs_mps = 1.0,
        beta_rest_c_still = 0.01,
        -- In that level flight the ball teaches the trim from its offset in
        -- degrees (1.20 (8), D10-8; read only with `slip_pedals` 1): ball per
        -- degree of sideslip = `ball_per_deg_k` x V^2, V the IAS in km/h
        -- inside `beta_rest_v_lo_kmh`..`beta_rest_v_hi_kmh`. Measured 0.0082,
        -- 0.022 and 0.039 at 150, 200 and 250 km/h (1.20 (2b), 1.15), least
        -- squares through the origin; range 3e-7 to 1.2e-6. A wrong value
        -- changes how fast the trim learns, not where it ends (8b). 0 is the
        -- learner of amendment 10 (the ball within `beta_rest_ball`).
        ball_per_deg_k = 5.8e-7,
        -- The trim moves at most this, deg/s (first cut, toy: 4.3 deg learnt
        -- in 13.2 s; range 0.1 to 1.5; a large value is no bound).
        beta_rest_rate_deg_s = 0.5,
        -- The ball teaches only while its reading changed within this, s:
        -- measured on cards 1 to 8b, a live ball never stood still longer
        -- than 0.47 s and the shortest frozen window was 1.2 s. Range 0.5 to
        -- 1.0; 0 is no check.
        beta_rest_ball_live_s = 0.6,
        -- The pedal a turn needs (1.15 (4), D5-1): right pedal per deg/s of
        -- the turn rate the bank will give, by km/h. 200 and 250 measured on
        -- card 1, 2026-12-05 (0.044, 0.055: the fitted nose; the steady turns
        -- gave 0.038, 0.052); 50, 150 and 300 the same line through them,
        -- inferred. Read `turn_ped_lead_s` ahead along the law's own wanted
        -- roll rate (the nose answers a pedal in 0.5 to 0.67 s, measured;
        -- range 0 to 1.5 s). `turn_ped_scale` on it (range 0.5 to 1.5; 0 is
        -- off and flies as card 1 did); never beyond `turn_ped_max` (a
        -- bound: 40 deg of bank at 250 km/h asks 0.37).
        k_turn_table = { { 50.0, 0.011 }, { 150.0, 0.033 }, { 200.0, 0.044 },
            { 250.0, 0.055 }, { 300.0, 0.066 } },
        turn_ped_lead_s = 0.5,
        turn_ped_scale = 1.0,
        turn_ped_max = 0.5,
        -- The bank leaves a turn with the heading plan (1.15 (4), D5-2): the
        -- share of the plan's own change of turn rate put into the wanted
        -- roll rate, toward less bank only. 1.0 asks for the bank the plan
        -- wants 1 / `k_att` = 1 s ahead, the lag card 1 measured. Range 0 to
        -- 1.5; 0 is off.
        bank_lead_share = 1.0,
        -- The sideslip at rest is learnt only with the ball within this of
        -- its centre (1.15 (4), D5-3): about 0.5 deg of sideslip at 200 km/h
        -- and 0.3 deg at 250 (measured 0.022 and 0.039 of ball per deg).
        -- With D10-8 on (above) it is read only at the take (D8-3).
        -- Range 0.005 to 0.05.
        beta_rest_ball = 0.01,
        -- Angle of attack in level flight, deg, by km/h (150 and up measured
        -- in both Stage 0 flights; it belongs to that load-out).
        alpha_level_table = { { 50.0, -5.0 }, { 100.0, -3.0 }, { 150.0, -0.7 },
            { 200.0, -2.3 }, { 250.0, -4.5 }, { 275.0, -6.9 } },
        -- State factor f = clamp(1 + (alpha_level - alpha_h) / alpha_span,
        -- f_state_min, f_state_max) (1.13, first cuts; ranges 3 to 8 deg,
        -- top 1 to 2).
        alpha_span_deg = 4.5,
        f_state_min = -0.5,
        f_state_max = 1.5,
        -- The angle of attack enters bounded to +-15 deg, and the lift
        -- change still on its way moves it by at most +-6 deg (1.7a).
        alpha_bound_deg = 15.0,
        alpha_h_bound_deg = 6.0,
        -- A lowering's share of a raise's expected stick (a measured
        -- asymmetry, no physics behind it); the lag of the expected stick
        -- behind the collective, s (supported in flight 2); the look-ahead
        -- of the lift change, s. Ranges 0 to 1, 0 to 0.5 s, 0.5 to 2 s.
        d_down = 0.35,
        tau_c_s = 0.25,
        t_h_s = 1.0,
        -- The expected stick and pedal are each at most this share of the
        -- collective's movement (the existing range of the counter tables).
        expect_share = 0.5,
        -- Written command to cockpit for the stick, s (Stage 0 table 2:
        -- 0.08 to 0.09 s). The expected stick is kept on top of the cockpit
        -- reading until the cockpit can show it: this, plus the stick's lag
        -- steps and half the box (implementation-stage1.md).
        stick_cockpit_lag_s = 0.09,
        -- Left pedal per km/h of speed reference change: 0.0018 at 100 km/h
        -- and below to 0.0004 at 200 and above (measured trim pedal by
        -- speed, 1.7a); bounded with the collective's share plus
        -- `k_dv_bound_per_kmh` per km/h. Range 0 to 0.003.
        k_dv_table = { { 100.0, 0.0018 }, { 200.0, 0.0004 } },
        k_dv_bound_per_kmh = 0.002,

        -- Hand-back (section 3, U71, U73): any one of these hands back at
        -- once with the existing urgent line; no recovery is attempted. Nose
        -- beyond +-30 deg, bank beyond 60 deg, under 40 km/h and sinking
        -- faster than 6 m/s, each for one step; a yaw rate beyond 40 deg/s
        -- either way for 2.0 s without a break (first cuts; ranges 30 to
        -- 60 deg/s and 1 to 3 s).
        handback_nose_deg = 30.0,
        handback_bank_deg = 60.0,
        handback_vrs_ias_kmh = 40.0,
        handback_vrs_sink_mps = 6.0,
        handback_yaw_rate_deg_s = 40.0,
        handback_yaw_rate_s = 2.0,

        -- Ground ahead and radar-altitude following as inputs (plan 1.19,
        -- amendment 9). The switch: 1 on, 0 the law as built (the floor
        -- under him only, bit for bit; the plan clock of 1.16 as it was).
        ground_ahead = 1,
        -- The ground line's climb (D9-2), as a share of
        -- `routine_climb_rate_mps`: a hill enters the line its height / (this
        -- x 8 m/s) seconds away. First cut 0.5 (4 m/s, unhurried); 1.0 is the
        -- latest climb the plan can fly. Range 0.25 to 1.0.
        ground_rise_share = 0.5,
        -- How far ahead the line's own rate is read for the plan (D9-4), s; a
        -- fall is never read more than 1 s ahead. Bench, the 30 m rise at
        -- "altitude 100": 91 m lowest at 0.5 s, 1 s and 2 s, 89 m at 4 s,
        -- 84 m with the rate not read at all. First cut. Range 0.5 to 4 s.
        ground_rate_ahead_s = 1.0,
        -- Each point's time is taken this much early for the floor's need
        -- ahead and the speed the ground allows (D9-5, D9-6), s, times the
        -- engine factor: half the 1.25 s a raise of 0.5 takes at 0.4 /s, the
        -- mean lateness of the lift. First cut. Range 0 to 2 s; 0 asks at the
        -- point's own time.
        ground_need_lag_s = 0.6,
        -- The best-climb speed, km/h (plan 1.22 D12-8, amendment 12a; the
        -- user, 2026-12-08: "The root cause seems to be max climb at 100
        -- km/h. Solution: speed 130-140 km/h."). The one value three things
        -- read: the speed the ground may take the speed goal flown down to
        -- (D9-6, D12-9: a goal at or under it is never slowed for ground),
        -- the speed a slower goal is lifted to while the ground asks for a
        -- climb (D12-10), and the speed from which the climb's performance
        -- end is fully open (D12-11). Measured, card 9c ("altitude 900" from
        -- 300 m, collective free): 100 km/h three break-offs with the right
        -- pedal on its stop; 140 km/h 12.3 m/s at its peak, collective never
        -- at its top, pedal 0.64 at most. Today's law keeps its own
        -- `speed_give_floor_kmh` 100. Range 100 to 280 km/h (100 with both
        -- switches below 0 is the law of 1.21); in flight 120 to 150.
        best_climb_kmh = 135.0,
        -- D12-10: the lift is full when the ground asks this much more than
        -- `routine_climb_rate_mps` at the commanded speed, m/s (10 m/s at the
        -- shipped 8). First cut; a smaller span lifts sooner. Range 0.5 to 4.
        lift_span_mps = 2.0,
        -- The switches of amendment 12a (D12-12): `speed_lift` (D12-10, a
        -- goal under `best_climb_kmh` lifted toward it while the ground asks)
        -- and `climb_by_speed` (D12-11, the climb's performance end opening
        -- from 0 at `min_take_ias_kmh` to 1 at `best_climb_kmh`). 1 on, 0 off;
        -- each alone is flyable.
        speed_lift = 1,
        climb_by_speed = 1,

        -- Ground that needs it is flown toward the performance end, a blend
        -- by its own driver, not a mode (plan 1.20 (3), D10-0 to D10-3;
        -- U97, 2026-12-07: "Terrain avoidance is allowed to use full
        -- performance when needed. When safe, come back the the earlier
        -- style."). The switch: 1 on; 0 the law of 1.19, bit for bit.
        ground_perf = 1,
        -- D10-1: the height plan's climb bound for ground is the climb the
        -- ground ahead needs, at least `routine_climb_rate_mps`, bounded
        -- by the collective's own lines and the height clock; this is NOT a
        -- performance limit (U95, 2026-12-07: "I'd allow whatever climb the
        -- aircraft can deliver"). It is a sane-values ceiling on a quotient
        -- whose divisor can reach `terrain_tau_min_s` (a wall 1 s ahead asks
        -- tens of m/s): 25 m/s is above the most both sources of climb could
        -- give together, the collective at its top (10.1 to 10.6 m/s
        -- measured, card 8b, 201 to 202 km/h steady, plan 1.20 (1)) plus
        -- slowing at `perf_slow_accel_mps2` from 280 km/h (77.8 x 1.5 /
        -- 9.81 = 11.9 m/s), 22.5 m/s; card 8b's
        -- largest flown climb was 12.4 m/s. Range 15 to 30 m/s.
        climb_sane_max_mps = 25.0,
        -- D10-2: slowing for ground, m/s^2: (speed flown - speed goal flown)
        -- / `ground_slow_time_s`, between `speed_accel_cap_mps2` (the
        -- routine end) and this (the performance end), while D9-6 holds the
        -- speed goal flown under the commanded one and under the speed
        -- flown. First cut (U95: "other values ok as first values"): twice
        -- the routine, about 9 deg of nose above level. Bench
        -- (`ground_perf.py`): 1.2, 1.5, 2.5 all 48 m lowest. Range 0.8 to
        -- 2.5. The time: first cut, 1000 m of look-ahead is 14 s at 250
        -- km/h; bench 5, 10, 20 s all 48 m lowest. Range 5 to 20 s.
        perf_slow_accel_mps2 = 1.5,
        ground_slow_time_s = 10.0,

        -- Slow flight and hover (plan 1.25, amendment 14, Stage 7): today's
        -- law's slow-flight content, each piece blended by the estimator's
        -- lambda (25 to 80 km/h of forward ground speed). The switch: 1 on;
        -- 0 is the law of 1.23, the speed goal bounded at
        -- `min_take_ias_kmh` again, bit for bit.
        slow = 1,
        -- The climb's performance end is shut under this IAS and opens to
        -- `best_climb_kmh` (D14-1, D12-11's ramp under its own name).
        -- Measured, card 9c: break-offs at 100 km/h with the collective at
        -- its top. Range 80 to 135 km/h.
        climb_open_lo_kmh = 100.0,
        -- The heading plan's acceleration and jerk at hover (D14-5), deg/s^2
        -- and deg/s^3, blended by lambda with the forward ones: 45 deg in
        -- about 8.6 s at `hover_yaw_rate_max_deg_s` 8 (reckoned; OL11: inside
        -- 10 s). First cuts. Ranges 2 to 8 and 4 to 16.
        hover_yaw_accel_deg_s2 = 4.0,
        hover_yaw_jerk_deg_s3 = 8.0,
        -- The drift hold's ask is bounded to what this much bank gives
        -- (D14-4), deg: 0.86 m/s^2, three times what 1 m/s of drift asks at
        -- `k_drift_hold` 0.3, so a bad ground speed cannot ask a large bank
        -- near the ground. First cut. Range 3 to 10.
        drift_bank_max_deg = 5.0,
        -- The pedal line (D14-7, the parked D12-1 for slow flight only): the
        -- collective may rise at this many /s per 1.0 of right pedal left
        -- over `pedal_ceiling_margin` (0.27 /s in the measured hover, 0.118
        -- left, stops off), not at all at the margin. First cut. Range 2 to 8.
        k_ped = 4.0,
        -- The pedal line fades out from `pedal_recovery_speed_kmh` (60) to
        -- this IAS, km/h; silent from here up. First cut (lambda's upper
        -- end). Range 70 to 100.
        ped_fade_to_kmh = 80.0,
        -- The pedal line's lowering stops this far, m/s, before the sink
        -- reaches its bound by speed (U105, "keep the descend rate within
        -- limit"; main-loop note of 2026-12-11). First cut. Range 0.2 to 1.
        ped_sink_fade_mps = 0.5,
        -- The speed-up for control (D14-8; answers 3, 4, a, b; U104): the
        -- seconds its condition must hold without a break, the degrees the
        -- nose must be left of the heading plan (card 10's 5 deg), and the
        -- speed plan's bound while it runs, m/s^2, not scheduled down
        -- (measured: the user's own departures, nose 9 to 10 deg down, 8 to
        -- 14 s to 80 km/h; g x tan 10 deg). First cuts. Ranges 0.5 to 2 s, 3
        -- to 10 deg, 1.0 to 2.5 m/s^2.
        yaw_out_s = 1.0,
        yaw_out_heading_deg = 5.0,
        yaw_up_accel_mps2 = 1.7,
        -- Amendment 15 (plan 1.26 D15-2): with the pedal short and the
        -- height under its band and sinking, the sink past its bound by
        -- speed, or the floor binding, the speed-up fires after this many
        -- seconds, not `yaw_out_s`: "at once", less a flicker of one or two
        -- samples (the law steps about 27 times a second, measured). Shorter
        -- may fire on a gust. First cut. Range 0 to 1.0 s.
        yaw_out_fast_s = 0.2,
        -- D15-3 (U107, the recommended answer): while the floor's or the
        -- ground's need binds, the pedal line closes at this much right pedal
        -- left instead of `pedal_ceiling_margin` 0.05, so the floor may spend
        -- the pedal's last 0.05 (about 0.13 of collective, 0.7 m/s^2 of lift,
        -- reckoned) and never more: 0 is the stop itself. 0.05 is "no
        -- release". Range 0 to 0.05.
        ped_margin_floor = 0.0,
        -- D15-6 (U108, the recommended answer): 1 holds one sideslip at rest,
        -- lambda x the learnt one, for the steered heading, the pedals and
        -- the drift hold, so the nose rests on the heading at every speed
        -- under 80 km/h; 0 is the law of amendment 14 (the learnt rest
        -- everywhere: 4 deg to 4.5 deg off at 60 and 40 km/h on card 12).
        slip_rest_blend = 1,
        -- Testing aid only, never set here (card 12): the law reads the
        -- right pedal's stop this much nearer than learnt, 0 to 0.15, so the
        -- pedal line and the speed-up can be provoked with real pedal still
        -- in hand. Set in flight; a take sets it back to 0.
        ped_stop_test = 0.0,
        -- Amendment 16 (plan 1.27 D16-6, breaks): the break's own clearance,
        -- loss, arrest and spare switch. "Height to spare" (`M.break_spare`)
        -- is a pure read of how much height a break may still give before it
        -- must stop sinking, bounded below by the nearer of these two lines.
        --
        -- The firm line under a break, m above ground, never above the
        -- height he had: the user, verbatim (2026-12-14): "keep 100 m as the
        -- ground clearance in a break to avoid potential buildings and
        -- such". Range 50 to 200 (U111, under about 110 m: 10 % under the
        -- height he had, never under the ordinary 50 m floor).
        break_clear_agl_m = 100.0,
        -- How far a break may let the height fall before the spare is gone,
        -- m: the user, verbatim: "about 100 m". Range 50 to 200.
        break_loss_max_m = 100.0,
        -- The arrest a break's height-giving is measured by stopping
        -- against, m/s^2: the arrest the pilot flew on the same sink
        -- (measured, hand-flown, explore notes of 2026-12-03). Too large and
        -- the bank gives late (the firm line does the stopping instead); too
        -- small and the bank gives early. Range 0.5 to 3.0.
        break_arrest_mps2 = 1.7,
        -- Testing aid (the bench difference, D16-0 vs D16-2 to D16-4): 1 is
        -- the spare as built by this amendment; 0 is the break exactly as it
        -- flew before it (height never given). Range 0 to 1.
        break_spare = 1.0,
        -- Testing aid only, never set here: the collective's top is read
        -- this much lower by its own lines (0 off), the same shape as
        -- `ped_stop_test` for the pedal, so a power shortage can be
        -- provoked in calm air without weight or density altitude. Range 0
        -- to 0.4. A take sets it back to 0.
        lift_short_test = 0.0,
    },
}

M.ACTIVE = M.PROFILES["Mi-24P"]

return M
