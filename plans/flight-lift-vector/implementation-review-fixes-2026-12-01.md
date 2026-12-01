# Implementation — review fixes, 2026-12-01 (BL-16, mode 1 law)

Petrobrain is a hobby add-on for the DCS World video game; everything here is the simulated
Mi-24P in that game.

Input: `review-2026-12-01-mode1-full-law.md`. Branch `feature/bl16-lift-vector-law`, base
`50d5804e`. All numbers are from the sortie-12 toy plant (`_S12_PLANT_LUA`, shipped profile)
unless stated: direction and rough size, not DCS numbers.

### Implementation Summary

| finding | result | commit |
|---|---|---|
| 4 — rate band raw `error/dt` | **fixed** | `54209b72` |
| 5 — HOLD ignores `asl_valid` | **fixed** | `cf2674ac` |
| 7 — non-finite reads reach an axis | **fixed** | `7c6686cf` |
| 1a — ceiling learner without evidence of a pin | **fixed** | `c52439ce` |
| 6 — floor branch: `max` + established-sink trigger | **stopped, reverted** — the fix shape regresses a real sink at the floor | — |
| 2 — routine terrain look-ahead from rise alone | **stopped, not built** — needs a design choice the review does not settle | — |
| 3 — nose feed-forward on `dv_ref` | **fixed** (one sensitivity value retouched) | `f677bce6` |
| 1b, Q2 | not touched (user decisions) | — |

### Per finding

**4 — rate band.** `a_ref_final` in the band clamp is now clamped to ±`alt_accel_cap_routine`;
the reference still snaps to the band. Take while sinking 12 m/s: `a_u_goal_s` 120 → 2 m/s²,
`dbg_a_u_d` 9.81 (the +1 g clamp) → 5.19. Golden unchanged.

**5 — HOLD and `asl_valid`.** `law_terrain_follow` leaves HOLD, and the FOLLOW → HOLD entry
refuses, when `measured.asl_valid == false`. `== false`, not `not`: `read_measured` always sets
the flag, and test fixtures without it keep their behaviour. HOLD at 100 m over 300 m ground,
ASL failing 5 s: max height 133.4 → 100.0 m, max `u_c` 1.0 → 0.0. New entry test shown red
(300 of 600 steps in HOLD) with the entry guard removed.

**7 — non-finite reads.** Enumerated the containing unit, `read_measured`, rather than only the
three reads named: pitch (no check), `w_mps` and `h_m` (NaN only) as named, plus true airspeed,
ASL (`asl_valid`), heading, position x/z, the three angular rates and `bank_valid` (finite, not
only "a number"). A non-finite radar altitude now falls to the AGL read before 0. The rotor and
engine RPM readers gained an inline `math.huge` check (they sit above `law_is_finite`; Lua has
no hoisting, so calling it there would compile to a nil global). `write_outputs` holds the
previous written value for a non-finite target (no previous: the axis is not written). New
tests: 9 read cases (pitch, `w`, `h`; NaN and ±inf) and one output-stage test via a source
patch. Against the pre-fix law 8 of 9 read cases and the output test fail; `vs_mps` NaN was
already guarded.

**1a — pedal-ceiling learner.** `pedal_ceiling_gate` takes the law's intended pedal
(`command.pedals` before the bias is added, law domain like `p_meas`) and learns only when the
pedal is short of it, outward, by more than `write_bias_settle_band` (0.02). Steady unpinned
pedal 0.64/0.60/0.56, 30 s each, no stop: belief 0.560 → never learnt (seed 0.678). A real stop
at 0.5 with a −0.52 seed: identical learning curve before and after (−0.5128, −0.5047, …,
−0.5001 at 5 s intervals). The demonstration test now reads a `null` status field as "never
learnt = the seed". Pruned one stale claim in the gate's comment (that `law_update`'s triggers
add the write bias back in; reversed 2026-11-30).

**6 — floor branch. Stopped and reverted.** Built as specified, measured, and it fails the
brief's own condition ("floor protection still catches a real sink"):

| scenario (descent 300 → goal, then hold) | before | (a) `max` only | (a) + (b) 0.5 m/s, as specified | (a) + (b) with hysteresis¹ |
|---|---|---|---|---|
| steady hold "altitude 50", 200 km/h, 10 min: `floor_binding` steps / toggles | 50.6 % / 615 | 9.7 % / 153 | — / 10 380 | 0 % / 0 |
| same, lowest height | 47.4 m | 47.4 m | **−280 m (ground)** | 49.97 m |
| at the goal, −3 m/s disturbance for 5 s: lowest / 25 s later | 46.5 / 49.6 m | 46.4 / 46.4 m | — | **27.9 m** / 37.9 m |
| same, −1 m/s / −6 m/s: height 25 s later | 50.2 / 48.1 m | 49.7 / 47.8 m | — | 50.1 / 50.8 m |

¹ Hysteresis, a choice I added: the 0.5 m/s applies to entering; once bound it stays until the
sink is gone. Without it the trigger chatters exactly at 0.5 m/s and the aircraft is lost.

Mechanism (traced): while the floor binds, `h_ref` follows measured but `w_ref` integrates the
floor's demand with no tie to the aircraft. It winds to 6–8 m/s while the aircraft sinks at
0.5. On the step it releases, the routine shaper brakes that `w_ref` (`a_u_goal_s` +1.3 → −2.0
in one step) and the vertical feed-forward follower's drop is added to `u_c_i` (its rise during
the floor step was not: the gate is closed then). The collective ratchets down at each hand-back.
This is the implementer's open item 1 ("the floor branch snaps `h_ref` but not `w_ref`"); the
trigger threshold makes each floor episode longer and so worsens it. `max` alone also slows
recovery (it lets `a_ref_h` wind `w_ref` too).

Tried in scratch, not committed: while the floor binds, integrate `w_ref` from measured `w`
(as `h_ref` already follows measured `h`). In the toy plant it fixes every row (0 toggles; −3
m/s disturbance lowest 48.8 m, 49.7 m after). But it breaks two existing tests:
`TestLV2ReworkRealAircraftNeverCrossesTheFloor::test_a_low_margin_entry_with_no_sink_yet_never_crosses_the_floor`
and `…developed_sink_at_a_low_margin_entry…[-6.0-3.0]`, the break-floor arrests. That is
a design pass, not a fix. **Recommendation:** treat finding 6 as "the floor's `w_ref`
wind-up and hand-back", give it one design pass (where `w_ref` lives while protection binds, and
what the routine shaper inherits on release), then add the threshold. It is inside the 10 % line
today (lowest 47.4 m at "altitude 50"). Leave it for this sortie.

**2 — routine terrain following. Stopped; nothing committed.** The review's fix shape ("the
terrain's rise alone, over the same tau, as a rate added to the shaper") leaves three choices
open, and two prototypes show they decide the outcome:

| "altitude 100", 200 km/h, 30 m rise | now | prototype A: rise-only floor, `max`, gate removed | prototype B: rise-only feed-forward **added** to the shaper (state split) |
|---|---|---|---|
| over 300 m (10 %): lowest / highest | 72.9 / 106.0 | 98.5 / **161.6** | 95.7 / **126.0** |
| over 600 m (5 %) | 78.9 / 105.4 | 98.0 / 156.8 | 96.9 / 118.8 |
| over 1200 m (2.5 %) | 89.1 / 103.6 | 98.1 / 146.2 | 98.4 / 110.7 |
| descent 200 → 100 over a steady 5 % upslope, height after 120 s | 84.7 | **585** (climbs) | 120.8 |

- A (the shape closest to the current code): no dip, but `h_ref` still follows measured while
  binding, so the goal is lost and the anticipatory rate climbs him far past it.
- B (the shape the review's words describe): world `w_ref` = AGL shaper rate + `w_tf`, a new
  state term slewed at the comfort cap toward the rise rate (rise only, 0 in HOLD); the shaper
  damps, and `h_ref` integrates, the AGL part only. The dip is fixed, but the crest overshoots
  11–26 % and a descent over an upslope stops 21 % high. The cause is the rate itself:
  `(t − ground) / max(d/v − terrain_lead_s, terrain_tau_min_s)` reads a point 100 m ahead with
  τ = 1 s, so it asks for many times the ground's real rise rate (v × slope).

**Choices the review does not settle:** (1) `max` or add; (2) the `h_ref` frame (snap to
measured, or integrate the AGL rate); (3) which rise rate: the look-ahead's anticipatory
`(t − g)/τ`, or the ground's rise rate at the aircraft (v × slope ahead) with a short lead; (4)
rises only, or falls too. **Recommendation:** B's structure (add, AGL frame), with the
feed-forward being the ground's rise rate under and just ahead of the aircraft (slope between
now and ~1–2 s ahead × ground speed), not the look-ahead's `(t − g)/τ`. Leave protection's
look-ahead as it is. Rises only, to match today. Needs its own design pass and plan-aligner check.
The pilot should fly it as the known gap the review describes (block H: AGL sagging 20–30 m on
the upslope).

**3 — nose feed-forward.** `a_f_goal_s` slews toward `next_state.dv_ref`. Toy plant, shipped
profile, `max_accel_mps2` 2.0:

| | 250 → 150 before | after | 150 → 250 before | after |
|---|---|---|---|---|
| steps with feed-forward opposing the reference | 185 | 0 | 185 | 0 |
| largest \|IAS − `v_ref`\| | 25.7 km/h | 9.5 | 25.3 | 8.9 |
| peak `theta_d` (nose-up / nose-down) | 11.4° | 12.2° | −11.0° | −12.8° |
| height range, goal 300 | 297.0–321.5 | 295.7–324.8 | 279.4–310.0 | 278.4–315.1 |

Item 3, item 5 and the 150 → 250 / 250 → 150 behaviour tests pass unchanged. One retouch: the
items 3+5 off-switch test's sensitivity value for `goal_jerk_nose_up_mps3`, 1.5 → 0.3, because
on `dv_ref` the ramp's goal is already jerk-limited by the speed shaper (under 0.5 m/s³ in that
hand-profile scenario). Not reverted: this is a probe value, not a behaviour threshold.

### Files Changed

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — findings 4, 5, 7, 1a, 3.
- `aircraft-layer/tests/test_flight_control_law_review_2026_12_01.py` — markers removed for
  1a, 3, 4, 5; new tests for 5 (entry) and 7 (reads, output stage).
- `aircraft-layer/tests/test_flight_control_law.py` — golden and three off-switch digests
  re-recorded for finding 3; one sensitivity value retouched (above).

### Tests Added

- `test_a_failed_asl_read_refuses_entry_to_hold` — entry half of finding 5; red with the guard removed.
- `test_a_non_finite_read_never_reaches_an_axis` ×9 — pitch/`w`/`h`, NaN and ±inf.
- `test_a_non_finite_law_output_holds_the_previous_write` — output stage.

### Re-recordings

Each recording matched at the commit before; the fix named is the only change altering it.

- Golden (BL-B147), finding 3: 6 of 15 samples, from sample 9 (after the 150 → 80 km/h goal).
  Keys: `a_f_goal_s`, `dbg_a_f_d`, `theta_d`, `theta_i`, `t_p`, `out_pitch` (6); `u_c_i` (5);
  `dbg_ped_ff`, `dbg_stick_ff_rate`, `dbg_u_c_hold`, `dbg_u_c_rate`, `out_collective`,
  `out_pedals`, `pedal_hover_ref`, `pedal_total`, `t_y`, `u_c` (1). Findings 4, 5, 7, 1a: golden
  unchanged.
- Off-switch digests, finding 3: items 3+5, item 4, item 6. U38's is unchanged (no speed change).

### Checks (aircraft-layer)

- `ruff format --check`, `ruff check`: pass (the known `research/2026-10-06-unit-id-join-reduce.py`
  finding aside; tests and src clean).
- `mypy src`: pass.
- `luac5.1 -p` on every `dcs-export` Lua file: pass. The `GETGLOBAL` list of `flight_control.lua`
  is identical to the base's.
- `pytest tests -q -n auto`: 1560 passed, 2 xfailed (1b, non-strict; finding 2, strict).
- Lua locals (`luac5.1 -l -l`), before → after: `law_update` 141 → 141, `law_altitude_shaper`
  67 → 67, `law_terrain_follow` 6 → 6, `read_measured` 29 → 29, `write_outputs` 15 → 15 (upvalues
  7 → 8, `law_is_finite`), `pedal_ceiling_gate` 8 → 10, `run_active_frame` 28 (38 upvalues) unchanged.

### Notable Discoveries

- **Collective ratchet at a flickering gate.** The vertical feed-forward follower (`u_c_vff`)
  always tracks; its change is added to `u_c_i` only while the gate is open. A gate that flips at
  step rate (floor protection on and off) adds only the steps on one side — in finding 6's trace
  only the drops. Any future binding that toggles at step rate can ratchet the collective.
- **U36's nose-up limit now binds only marginally** in the shipped speed changes (`dv_ref`'s
  own jerk is 1.9 m/s³ against the 1.5 limit). The speed shaper now sets the nose-up onset.
- **The pedal-ceiling gate cannot learn a stop far below its belief.** It needs the pedal within
  `pedal_ceiling_margin` (0.05) of the belief first. A stop at 0.5 with the shipped 0.678 seed
  is never learnt, before and after 1a (measured). Pre-existing, unchanged.
- **`read_estimator_raw`** keeps type-only checks on its own reads (angular rates, position).
  Outside finding 7's unit; it feeds the law's estimated accelerations and rates. Worth a pass.
- `test_a_sustained_pin_corrects_the_wrong_seed` would pass with no learning at all if the
  status field were the seed: its seed (−0.52) is already within its 0.05 tolerance of the
  stop. It passes here because the field is non-null only once something is learnt.
