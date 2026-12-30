# BL-21 stage 3: Mode 1 for the Mi-8 (plan)

Measured 2026-12-29: `aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md`. DCS
World video game add-on: the simulated Mi-8MTV2; no real hardware. Facts/gaps:
`body-layer/ROADMAP/BL-21.md`.

## Goal

Petrovich flies the Mi-8 on heading, altitude and speed as he does the Mi-24P, but like a
transport: slower, less power, careful about sinking at low speed. The Mi-24P flies exactly as
before — every change below defaults to a no-op for it. The law (`flight_law_one.lua`) stays
common ([[BL-18]]); only its values and the axis mapping are the Mi-8's.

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
   benching an open-loop hold, sanity only -- never read by the law itself.
2. **Axis mapping — affine, capture/write layer only.** `sign` is a ±1 multiplier without offset, so
   the Mi-8 collective's `command = 1 - 2 * argument` can't be expressed. Per-axis scale/offset
   (default `sign`, 0) added everywhere `SIGN` applies, bias learner and trace included;
   collective cells stay per command (`lift_cell` about 7.5, not 15).
3. **Trim jolt — learn the offset from the first writes.** The player's trim is constant within a
   flight but unknown before a write. Pitch/roll: write the captured position, take `fc_write_
   bias` from where it lands within the first 0.5 s, then the existing slow learner.
4. **Rotor RPM floor — `rpm_zero_pct = 90` for the Mi-8.** `M.line_rpm` balances collective-rate
   at `rpm_zero_pct` (a set point, not a floor), never capping collective position — matching U5;
   88 (Mi-24P's) fails on the probe's own collective→RPM curve, 90 clears with margin. `k_rpm`/
   `t_rpm_s`/engine factor stay at the Mi-24P's values.
5. **Per-aircraft limits — `tuning.table`, keyed by aircraft type.** `flight_control_limits()` was
   one global dict; `tuning.table(key, defaults_by_entry, lo, hi)` now keys top speed, blade
   stall, VRS sink and turn bank limit per type, Mi-24P as the default entry. VRS keys on the
   lower of horizontal ground speed and airspeed (a tailwind must not loosen it).
6. **SAU power loss — lamp arg 783, existing cause/callout path.** `lamp_AP_pitch_roll_on` (783,
   0..1, ED's `lamps.lua`) is lit exactly when SAU pitch and bank are on; a short dark debounce
   (~0.5 s) before handback covers a flicker. `sau_lost` added to `flight_desired.lua`'s
   `HANDBACK_REASONS`, else it collapses to `release`. Mi-8-only; a take refuses the same way if
   the SAU is already off.
7. **Mode 1 without a switch hold.** `mode1_switch_hold.py` self-gates on effector presence, a
   no-op for the Mi-8's registry (no SAU-off buttons). A new aircraft needs only additive data:
   `profiles/mi-8mt.lua`, `PROFILES["Mi-8MT"]`, `config/sequences/mi-8mt/aircraft.toml`. Exception:
   seats -- `ai_pilot_seat_from_camera` discriminates by forward offset only, and the Mi-8's seats
   share it, differing only laterally -- needs a small additive change (signed lateral
   projection, optional field), tested against Mi-24P fixtures.
8. **Safe starts / must-measure / unknowable:** law structure, write-bias shape, `sign`→affine
   default, `k_rpm`/`t_rpm_s`/engine factor, `mode1_switch_hold.py` stay Mi-24P-safe; per-axis
   sign/scale/offset, `a_p`/`a_r`/pedal/collective cells, level trims, `rpm_zero_pct=90`, VRS,
   speed/stall bounds and seat lateral offset come from the findings; pedal near its stop,
   banked load terms, 13 t (U1), and paces/jerks/bandwidths beyond the Mi-24P's stay unknowable
   before flight.
9. **Continuous law only — move-and-hold cyclic removed (Stage 3 review).** Stage 3 flew the
   move-and-hold cyclic above alongside the continuous law (`cyclic_hold` 0); after four debug
   flights of each (`docs/acceptance/2026-12-30-mi8-mode1-second-flight.md`) the owner chose the
   continuous law -- the first flight's circling was a stick-reading/trim fault, since fixed, not
   the law. `M.cyclic_goal`/`M.cyclic_hold_step`, the Mi-8's own `cyc_*`/`band_*`/`still_*`/
   `settle_*`/`cyclic_big_band_mult` profile keys, their `ONE_LAW_KEYS` entries/trace fields and
   their own tests are removed; the Mi-8 flies exactly the Mi-24P's law, values only. Every
   removed branch was reachable only through those now-gone keys, so code at `158027108` with
   `one_law.cyclic_hold = 0` is bit-identical here (spot-checked: turns, speed/height changes,
   100-200 km/h, real trim). Turn bank lowered 30 -> 22 (point 6's `MAX_TURN_BANK_DEG_BY_TYPE`;
   owner: "Mi-8 could aim for 20-25 degree bank," flown at 22 with a 23.5 deg peak).
10. **Take guard (Stage 3 review) — an implausible fast-axis trim hands back before it commits.**
    Third mission: a rate-limited stick over a long mechanical distance broke `fast_write_bias`'s
    exponential-settle assumption; the fit answered -0.356 on both axes (every real trim flown
    stayed <= 0.27), writes landing 0.80/0.48 off command, nose to 26 deg before the law's own
    hand-back caught it 3 s later. `command_for` hands back at once (`handback_trim`, added to
    `flight_desired.lua`'s `HANDBACK_REASONS`) the frame a pinned fast axis resolves past
    `write_bias_fast_plausible_bound` (0.3) -- never committed, pin never unlocks, so the write
    that frame (and every one since the take) is still exactly the capture: jolt-free by
    construction. Unreachable on the Mi-24P (no `write_bias_fast_axes` table, `pinned` always
    false).

**Mi-24P identity:** every change above defaults to the Mi-24P's current values (`d=h=0`,
`scale=sign`/`offset=0`, `rpm_zero_pct=88`, each table's default entry, no lateral seat field, no
first-write learning, no `write_bias_fast_axes`). Proof: its fixtures pass unchanged at every
mechanism commit; no Mi-24P file's values change.

## Limits

Mechanisms: points 4 and 5.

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
| 2f calib. | `profiles/mi-8mt.lua`, `PROFILES["Mi-8MT"]`, `aircraft.toml` (no `flight_mode1` yet), limit values, `rpm_zero_pct=90`, toy (`d`, `h`, RPM curve)/`replay_one_law.py` Mi-8 option, bench tests of point 1 and 4. Refused (`no_law`) until `one_law` exists |
| 3 mech. — done | Move-and-hold cyclic (point 9, since removed) |
| 3 review mech. — done | Continuous law only; take guard (points 9-10) |
| 3 review calib. — done | Turn bank 30 -> 22 (point 9) |
| 4 | Slow flight and hover, each its own flight (U3/U6) |

## Out of scope

Mode 2 (ED's AI pilot, Mi-24P only), sling loads, weapons, engine failure, landing/take-off, real
Mi-8 radio.

## Verification

- Mi-24P flight outputs unchanged on the existing law fixtures, at every mechanism commit.
- Bench: heading hold, turn entry/exit, speed/height changes at 100/150/200 km/h, a hardest climb
  and pull-out with rotor never below 88%, on a toy fitted to the SAU-on flights (RPM curve from
  one flight), plus a hover descent and a full-demand hover climb (U6).
- Bench, points 9-10 (`test_mi8_bench_lua.py`): 30/90 deg turns, +-50 km/h, +-50 m, a drift hold,
  a light disturbance, against the acceptance document's own flown figures, not an invented
  target; reported, not tuned, where the bench disagrees. The take guard and a real trim's
  convergence: `test_flight_control_lua.py`'s `TestFastWriteBiasTrim` plus `test_flight_control_
  mi8_write_bias_closed_loop_lua.py` (full output stage).
- Live: a debug flight per Stage 3 and 4, by agreement. Done for Stage 3 review (four flights,
  2026-12-30, "the last two flight behaved very well"); a further flight before Stage 4 is open,
  asked of the owner but not yet answered.

## Risks

- **Wrong sign/offset** pushes the wrong way or scale; from the probe, not gauge files.
- **Values belong to one weight** (11-11.4 t, U1); heavier may need retuning.
- **Pedals near their stop** in hover/high power may bind before the RPM line acts.

## Decisions Requiring User Input

**Answered** by the user, 2026-12-29.

- **U1. Weight:** instant-action mission loadout, 11.0-11.4 t (manual table 8.1). 13 t later.
- **U2. SAU:** pitch and roll stay on in Mode 1; heading and altitude off.
- **U3. First version:** forward flight first (100-200 km/h), slow flight and hover as the step after.
- **U4. Sink limit:** 1.5 m/s in the hover rising to 3 m/s at 50 km/h.
- **U5. Rotor RPM never below 88 %;** no cap on the collective itself.
- **U6. Slow flight in the first version:** any speed, hover and slow take, as the Mi-24P; no
  refusal. Below 100 km/h is untuned, so U4/U5 must hold there.
- **U7. SAU loses power while he flies:** he hands back with a callout. How to read the loss is open.
