# BL-16 mode 1 card: sortie-12 design batch (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; everything here is the simulated Mi-24P.

Published card (sortie 14): https://claude.ai/artifact/6xnoFn2Ud4N6PtXSwTWCnG (version 1). This file is the
source. Flown after the full Fable law review (`plans/flight-lift-vector/review-2026-12-01-mode1-full-law.md`)
and its fix round.

**Branch:** `feature/bl16-lift-vector-law`, tip `277c9141` or later (card version 2: adds U42–U44).
`git checkout feature/bl16-lift-vector-law && git pull`. Redeploy as usual. Restart DCS, the
collector and body-layer. Both debug flags on. Air start, straight and level. SAU per the built
M4 sequence.

**After the law review, watch for** (review's re-review flight-risk table):
- **Take over if** he sinks and the collective won't come up, above 60 km/h. A wrong "pedal at its
  stop" belief is a possible cause of BL-B148. The learner is fixed (finding 1a); gating the ease to
  slow speed (1b) is the user's call, pending. After the flight read `fc_pedal_ceiling_positive`:
  `null` or ~0.68 is healthy.
- **Known gap, block H (finding 2, not fixed):** "altitude 100" up a real slope can sag 20–30 m AGL.
  Protection at 50 m intact.
- **Known, ≤ 50 m (finding 6, not fixed):** firmer flare in the last 10–15 m; a slow 2–3 m sag at
  the goal that recovers.
- **Block E changed (finding 3):** one nose-up movement to ~12° on 250 → 150, no second hump;
  150 → 250 nose down ~13°. Below ~80 km/h speed changes start gentler.
- **U42:** the collective hold-back for "pedal at its stop" acts only below 60 km/h. Still take over
  if he sinks above 60 km/h and the collective won't come up.
- **U43:** the sink limit ramps 8 m/s at 80 km/h → 4 m/s at 50 km/h; no step when slowing in a descent.
- **U44:** a control value bad for over 1 s hands back with "You have controls!". Report any
  unexpected hand-back.

**What changed** (plan `plans/flight-lift-vector/plan.md`, "Sortie 12 design batch"):
- **Descent and climb rate (item 1):** routine sink about 8 m/s, never past 10. Routine climb about
  8 m/s. The lever stays at 25 % or above in a routine descent. The descent slows in the last ~35 m
  above the 50 m floor.
- **Climb and speed together (item 2):** in routine flight he climbs and accelerates at the same
  time. If the power runs out, each gets the same share. Speed now gives way for height only for
  terrain or floor protection, or in a break.
- **Pitch when slowing (item 3):** the nose comes up over about a second, not 0.4 s. The stick trim
  winds up less.
- **Pedal at the level-off (item 4):** more pedal comes off with the collective above level trim
  (0.6 per unit instead of 0.35).
- **Speed on the number (item 5):** IAS should settle on the commanded speed, not ~10 km/h under.
- **Terrain, the 10 % rule (item 6):** with an AGL goal, once settled he flies level and lets the
  height above ground drift up to 10 %. Past that, or for a rise ahead that would take him past it,
  he follows the ground again. At 50 m and below, ground avoidance ignores bumps under 10 % of the
  floor clearance (5 m at 50 m).

**Pass line:** height within 10 % of the set AGL, temporarily, floors included.

**Fly blocks A–G and I over flat ground or water. Fly block H last.**

| block | do | expect | record |
|---|---|---|---|
| A | At ~200 km/h: "altitude 300", then "altitude 100". Repeat at ~250 and ~120 | Sink about 8 m/s, never past 10. Lever near 35 %, never below 25 %. Level-off within ±10 m, no second correction | Peak sink; lowest lever; overshoot |
| A2 | At ~200 km/h from 300: "altitude 50", then "altitude 30" | The descent slows in the last ~35 m. Never more than 10 % under the set height | Lowest AGL; any "floor" feel at the end |
| B | At ~200 km/h: "altitude 100", then "altitude 500" | Climb about 8 m/s. Collective off the stop. Level-off within 10 % | Climb rate; lever |
| C | At ~150 km/h, "altitude 500" from 300, and during the climb "speed 250" | Accelerates while climbing. Nose stays down. No long pause. Both reached | Time to 250; climb rate meanwhile; any nose nodding |
| C2 | At ~130 km/h, "altitude 300" from 500, and during the descent "speed 200" | Accelerates through the descent. Sink under 10 m/s | Peak sink; time to 200 |
| D | **At ≥ 600 m AGL:** climbing to 800 at ~170, near the top "altitude 600" | Tops out and comes down at about 8 m/s. No push-over, no bank. Hand on the controls | Any upset at all |
| E | 250 → 150, then 150 → 250, then 200 → 130 | Nose comes up over about a second, overshoot a few degrees at most. 150 → 250 as on sortie 12 | Peak pitch on 250 → 150 |
| F | At ~150 and ~200 km/h: climb 200 m and level off | Heading within ±3°, bank within ±5° at the level-off. If the nose now swings **left**, the new pedal slope is too much | Heading swing and its direction |
| G | Hold "speed 130", "speed 200", "speed 250" for 40 s each | IAS on the number, ±3 km/h | IAS after 40 s, each |
| I | One right and one left break at ~225 km/h, height to spare | As sortie 11: one slow nose dip, no wobble. Note any new yaw | Breaks unchanged? |
| H | "Altitude 100" over rolling ground; toward a clear rise; over falling ground; then "altitude 40" over gentle relief | Level over gentle relief (AGL 90–110). Leaves level flight for the rise in good time. Descends after the fall. At 40, small bumps ignored | AGL range; when he left level flight for the rise; lowest AGL over it |
| M1 | No flying. The trace is re-run through the settled-sample regression | Sizes the stick and both pedal slopes | — |
| M2/U40 | **Optional, a separate sortie.** The collective-step calibration (below) at ~150, ~200 and ~250 km/h | He steps the collective ±0.3 from trim with height and speed goals held | Just bring the trace |

**Collective-step calibration (U40, testing aid).** Create an empty file
`Saved Games\DCS\Scripts\aircraft_layer_collective_step.flag` before the mission. It is used up when
the module loads: it is renamed to `...flag.used`, so the next mission runs normally. With it, every
take that session runs one sequence, once he has held the height and speed goals for 10 s at or above
300 m AGL. The collective goes +0.3 from trim for 12 s, back to trim for 12 s, −0.3 for 12 s, back for
12 s. Speed, heading, pitch and pedals fly normally; height wanders by about 100 m each way. It stops for
good if he gets below 200 m AGL or sinks past 10 m/s, and on any break or terrain/floor protection.
Air start at ≥ 400 m AGL. Hand on the collective. Re-take at each speed.

**Trace fields to read** (end of each line): `alt_goal_m`, `speed_goal`, `shortfall` and
`shortfall_src` (1 RPM ease, 2 blade stall, 4 engine schedule, 8 travel stop), `ped_ff`/`ped_ball_i`
(the feed-forward should carry at least two thirds of the pedal change at a level-off), `routine_v`,
`w_target`, `power_limited`, `accel_scale`, `sink_wall`, `uc_floor`, `stick_ff_dropped`,
`speed_i_rate`, `tf_mode` and `tf_offset`, and `cal_phase` for the calibration.

**If a block misbehaves, one value in `Petrobrain/flight_profile.lua` turns that item off:**
- terrain rule: `terrain_follow_deadband_frac = 0`;
- low-level bumps: `floor_relief_deadband_frac = 0`;
- pedal slope: `k_pedal_from_collective_rate_fast_up = 0.35`;
- speed integral: `k_speed_i = 0`;
- slower nose-up: `goal_jerk_nose_up_mps3 = 5.0`.

The climb/speed balance has no off value. Its softening knob is `routine_balance_min_span_mps` (larger
is softer). Use it if the nose nods every few seconds in block C.

**Seen in the toy plant, worth watching for** (`implementation-s12-design-batch.md`):
- **A2:** in the last metre at a goal equal to the floor, floor protection can still fire. After it,
  the height can creep a metre or two below the goal.
- **H, the rise:** today's ground following may start the climb late. The toy plant dipped to ~72 m
  over a 30 m rise with "altitude 100", with or without the new rule.
- **H, level flight:** if he settles onto level flight right over a crest or dip, the opposite dip or
  crest can take him past 10 %. He then follows the ground for a while.
- **Leaving level flight:** he corrects the drift like an ordinary 10 m height change.

**Bring back:** both logs, plus one line per block. Anything that surprises you is worth more than
anything on this list.
