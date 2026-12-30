# BL-21 stage 3: Mode 1 for the Mi-8 (plan)

Measured 2026-12-29: `aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md`. DCS
World video game add-on: the simulated Mi-8MTV2; no real hardware. Facts/gaps:
`body-layer/ROADMAP/BL-21.md`.

## Goal

Petrovich flies the Mi-8 on heading, altitude and speed as he does the Mi-24P, but like a
transport: slower, less power, careful about sinking at low speed. The Mi-24P flies exactly as
before -- every change below defaults to a no-op for it. The law (`flight_law_one.lua`) stays
common ([[BL-18]]); only values and axis mapping are the Mi-8's.

## What decides what

```mermaid
flowchart LR
  P["1 Probe<br/>ground + air"] --> V["2 Mi-8 values<br/>bench"]
  P --> M["2 Axis mapping"]
  L["2 Limits per aircraft"] --> F
  V --> F["3 First flight<br/>debug API"]
  M --> F
  F --> T["4 Tune, then<br/>low speed and hover"]
```

## Settled design

Evidence: the code, plus two throwaway bench scripts (extended toy plant, unmodified law).

1. **SAU attitude pull-back — no new law term.** The law closes attitude→rate→acceleration on
   *measured* `q,p,q_dot,p_dot`, not an open-loop rate model; the Mi-8 profile needs only
   first-cut `a_p`/`a_r` cells. The toy's own settle-to-attitude stand-in (`d`,`h`) remains for
   benching an open-loop hold.
2. **Axis mapping — affine, capture/write layer only.** `sign` is a ±1 multiplier without offset, so
   the Mi-8 collective's `command = 1 - 2 * argument` can't be expressed. Per-axis scale/offset
   (default `sign`, 0) added everywhere `SIGN` applies; collective cells stay per command
   (`lift_cell` about 7.5, not 15).
3. **Trim jolt — learn the offset from the first writes.** The player's trim is constant within a
   flight but unknown before a write. Pitch/roll: write the captured position until point 10's
   estimate is ready, never the slow learner.
4. **Rotor RPM floor — `rpm_zero_pct = 90` for the Mi-8.** `M.line_rpm` balances collective-rate
   at `rpm_zero_pct` (a set point, not a floor), never capping collective position — matching U5;
   88 (Mi-24P's) fails on the probe's own collective→RPM curve, 90 clears with margin.
5. **Per-aircraft limits — `tuning.table`, keyed by aircraft type.** `flight_control_limits()` was
   one global dict; `tuning.table(key, defaults_by_entry, lo, hi)` now keys top speed, blade
   stall, VRS sink and turn bank limit per type, Mi-24P the default entry. VRS keys on the lower
   of horizontal ground speed and airspeed (a tailwind must not loosen it).
6. **SAU power loss — lamp arg 783, existing cause/callout path.** `lamp_AP_pitch_roll_on` (783,
   0..1, ED's `lamps.lua`) is lit when SAU pitch and bank are on; a short dark debounce (~0.5 s)
   before handback covers a flicker. `sau_lost` added to `HANDBACK_REASONS`. Mi-8-only; a take
   refuses the same way if the SAU is already off.
7. **Mode 1 without a switch hold.** `mode1_switch_hold.py` self-gates on effector presence, a
   no-op for the Mi-8's registry (no SAU-off buttons). A new aircraft needs only additive data:
   `profiles/mi-8mt.lua`, `PROFILES["Mi-8MT"]`, `config/sequences/mi-8mt/aircraft.toml`. Exception:
   seats -- `ai_pilot_seat_from_camera` discriminates by forward offset only, and the Mi-8's seats
   share it, differing only laterally -- needs a small additive change (signed lateral
   projection), tested against Mi-24P fixtures.
8. **Safe starts / must-measure / unknowable:** law structure, write-bias shape, `sign`→affine
   default, `k_rpm`/`t_rpm_s`/engine factor, `mode1_switch_hold.py` stay Mi-24P-safe; per-axis
   sign/scale/offset, `a_p`/`a_r`/pedal/collective cells, level trims, `rpm_zero_pct=90`, VRS,
   speed/stall bounds and seat lateral offset come from the findings; pedal near its stop, banked
   load terms, 13 t (U1), paces/jerks/bandwidths beyond the Mi-24P's are unknowable before flight.
9. **Continuous law only (Stage 3 review).** Stage 3 flew both laws (`cyclic_hold` 0); after four
   debug flights of each the owner chose the continuous law -- the first flight's circling was a
   stick-reading/trim fault, since fixed, not the law. `M.cyclic_goal`/`M.cyclic_hold_step`, the
   Mi-8's own `cyc_*`/`band_*`/`still_*`/`settle_*`/`cyclic_big_band_mult` keys and their
   `ONE_LAW_KEYS`/trace fields are removed; the Mi-8 flies exactly the Mi-24P's law, values only --
   bit-identical to code at `158027108` with `one_law.cyclic_hold = 0`. Turn bank lowered 30 -> 22
   (point 6's `MAX_TURN_BANK_DEG_BY_TYPE`; owner: 20-25 deg; flown at 22, 23.5 deg peak).
10. **Take guard — a direct, continuous trim estimate (Stage 3 third review).** A `write_bias_
    fast_axes` member keeps a lag filter of the written command (`FAST_BIAS_TAU_S` 0.1 s, both
    real flights' fit) from the take's capture; its gap from the measured argument, divided by the
    lag's own convergence factor, is the trim directly, tracked every frame, so a later re-trim is
    absorbed, never refit. The write stays pinned at capture for a fixed `write_bias_fast_hold_s`
    (0.2 s), then follows the estimate. Hands back (`handback_trim`) only once the estimate
    exceeds `write_bias_bound` (0.5); a long, non-trim, rate-limited stick still hands back, just
    later and with a bounded jolt (see Verification). Unreachable on the Mi-24P.

**Mi-24P identity:** every change above defaults to the Mi-24P's current values (`d=h=0`,
`scale=sign`/`offset=0`, `rpm_zero_pct=88`, each table's default entry, no lateral seat, no
`write_bias_fast_axes`). Proof: fixtures pass unchanged at every mechanism commit; no Mi-24P
file's values change.

## Limits

Points 4/5.

| Limit | Mi-8 manual | Mi-24P keeps | Mi-8 value |
| --- | --- | --- | --- |
| Top speed, under 1000 m | 250 (230 max wt) | 280 | 250 |
| Blade stall | ≤ top speed | 335 | 250 |
| Best climb speed | 120 km/h | 135 | 120 |
| Vortex ring sink | 3 m/s / 4 below 40 km/h | 2→4 m/s by IAS | 1.5→3 m/s by **horizontal** speed |
| Rotor RPM | 88% min | 88% | `rpm_zero_pct=90` |

## Stages

Mechanism and calibration are separate commits.

| Stage | Content |
| --- | --- |
| 1 — done | Measure |
| 2a mech. | Affine scale+offset in `flight_control.lua` (point 2) |
| 2b mech. | First-write bias learning option (point 3) |
| 2c mech. | `tuning.table`-keyed limits; horizontal-speed VRS branch (point 5) |
| 2d mech. | SAU-loss cause string (point 6) |
| 2e mech. | Lateral seat discrimination, optional field (point 7) |
| 2f calib. | Mi-8 profile/toml, limit values, `rpm_zero_pct=90`, toy/`replay_one_law.py` Mi-8 option, bench tests of points 1/4. Refused (`no_law`) until `one_law` exists |
| 3 mech. — done | Move-and-hold cyclic (point 9, since removed) |
| 3 review mech. — done | Continuous law only; take guard (points 9-10) |
| 3 review calib. — done | Turn bank 30 -> 22 (point 9) |
| 3 2nd review mech. — done | Point 10, first correction (since replaced) |
| 3 3rd review mech. — implemented, unreviewed | Point 10, direct trim estimate |
| 4 | Slow flight and hover, each its own flight (U3/U6) |

## Out of scope

Mode 2 (ED's AI pilot, Mi-24P only), sling loads, weapons, engine failure, landing/take-off, real
Mi-8 radio.

## Verification

- Mi-24P flight outputs unchanged on the existing law fixtures, at every mechanism commit.
- Bench: heading hold, turn entry/exit, speed/height changes at 100/150/200 km/h, a hardest climb
  and pull-out with rotor never below 88%, on a toy fitted to the SAU-on flights, plus a hover
  descent and a full-demand hover climb (U6).
- Bench, points 9-10 (`test_mi8_bench_lua.py`): 30/90 deg turns, +-50 km/h, +-50 m, a drift hold,
  a light disturbance, against the acceptance document's figures. Take guard: `TestFastWriteBias
  Trim` (synthetic: plant-lag mismatch, irregular frames, a stale/quantized reading, a bench
  proving the estimate does not feed back on itself), `test_flight_control_mi8_write_bias_closed_
  loop_lua.py` (trims 0/0.1/0.27/0.46 both signs over 20 s, the bad and a plausible rate-limited
  take), `test_flight_control_mi8_trim_reset_lua.py` (steps 0.05-0.46 both signs/axes, level and
  banked, absorbed over 20 s; one past the bound still hands back). Replayed against both real
  traces (private, uncommitted): within 0.05 of settled at release and 0.03 from 1 s on for every
  good take but trim-flight 1's own roll (-0.461, the largest flown: 0.04-0.065 off at release
  under take-time uncertainty, within 0.006 by 1 s); the bad take refused within 0.37 s; no good
  take hands back. The rate-limited-long-distance case now commits briefly before handing back
  (within 0.5 s, jolt up to 0.227) -- the accepted trade for dropping the settle-rate guard.
- Live: a debug flight per Stage 3 and 4, by agreement. Done for Stage 3 review (four flights,
  2026-12-30, "the last two flight behaved very well"); the third review has none yet. A further
  flight before Stage 4 is open.

## Risks

- **Wrong sign/offset** pushes the wrong way; from the probe, not gauge files.
- **Values belong to one weight** (11-11.4 t); heavier needs retuning.
- **Pedals near their stop** in hover may bind before the RPM line acts.

## Decisions Requiring User Input

**Answered** by the user, 2026-12-29.

- **U1. Weight:** instant-action loadout, 11.0-11.4 t. 13 t later.
- **U2. SAU:** pitch/roll stay on in Mode 1; heading/altitude off.
- **U3. First version:** forward flight first (100-200 km/h), slow flight/hover after.
- **U4. Sink limit:** 1.5 m/s in the hover rising to 3 m/s at 50 km/h.
- **U5. Rotor RPM never below 88 %;** no cap on collective itself.
- **U6. Slow flight in the first version:** any speed, hover/slow take, as the Mi-24P; no refusal.
  Below 100 km/h is untuned, so U4/U5 must hold there.
- **U7. SAU loses power while he flies:** hands back with a callout. How to read the loss is open.
