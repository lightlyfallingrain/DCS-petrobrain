# BL-21 stage 3: Mode 1 for the Mi-8 (plan)

Measured 2026-12-29: `aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md`.
DCS World video game add-on: the simulated Mi-8MTV2; no real hardware. Facts/gaps:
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
   first-cut `a_p`/`a_r` cells. Superseded for forward flight by point 9's move-and-hold cyclic,
   which *does* fly pitch/roll open-loop between corrections and so needs the toy's own
   settle-to-attitude stand-in (`d`,`h`) wherever it benches holding an attitude.
2. **Axis mapping — affine, capture/write layer only.** `sign` is a ±1 multiplier without offset, so
   the Mi-8 collective's `command = 1 - 2 * argument` can't be expressed. Per-axis scale and
   offset (default `sign`, 0) added at every place that applies `SIGN`, the bias learner and
   trace included; collective cells stay per command (`lift_cell` about 7.5, not 15).
3. **Trim jolt — learn the offset from the first writes.** The player's own trim offset is
   constant within a flight but unknown before a write. Pitch and roll: write the captured
   position, take `fc_write_bias` from where it lands within the first 0.5 s, then the existing
   slow learner. Off by default.
4. **Rotor RPM floor — `rpm_zero_pct = 90` for the Mi-8.** `M.line_rpm` balances collective-rate
   at `rpm_zero_pct` (a set point, not a floor), never capping collective position — matching U5;
   88 (Mi-24P's) fails on the probe's own collective→RPM curve, 90 clears with margin.
   `k_rpm`/`t_rpm_s`/engine factor stay at the Mi-24P's values (Stage 4 tunable).
5. **Per-aircraft limits — `tuning.table`, keyed by aircraft type.** `flight_control_limits()` was
   one global dict; `tuning.table(key, defaults_by_entry, lo, hi)` now keys top speed, blade
   stall, VRS sink and (this stage) turn bank limit per type, Mi-24P as the default entry. VRS
   keys on the lower of horizontal ground speed and horizontal airspeed (a tailwind must not
   loosen it).
6. **SAU power loss — lamp arg 783, existing cause/callout path.** `lamp_AP_pitch_roll_on` (783,
   0..1, ED's `lamps.lua`) is lit exactly when SAU pitch and bank are on; a short dark debounce
   (~0.5 s) before handback covers a flicker. `sau_lost` added to `flight_desired.lua`'s
   `HANDBACK_REASONS` allowlist, else it collapses to `release`. Mi-8-only; a take refuses the
   same way if the SAU is already off.
7. **Mode 1 without a switch hold.** `mode1_switch_hold.py` self-gates on effector presence, a
   no-op for the Mi-8's registry (no SAU-off buttons). A new aircraft needs only additive data:
   `profiles/mi-8mt.lua`, `PROFILES["Mi-8MT"]`, `config/sequences/mi-8mt/aircraft.toml`.
   Exception: seats -- `ai_pilot_seat_from_camera` discriminates by forward offset only, and the
   Mi-8's seats share it, differing only laterally -- needs a small additive change (signed
   lateral projection, an optional field), tested against Mi-24P fixtures.
8. **Safe starts / must-measure / unknowable:** law structure, write-bias shape, `sign`→affine
   default, `k_rpm`/`t_rpm_s`/engine factor, `mode1_switch_hold.py` stay Mi-24P-safe; per-axis
   sign/scale/offset, `a_p`/`a_r`/pedal/collective cells, level trims, `rpm_zero_pct=90`, VRS,
   speed/stall bounds and seat lateral offset come from the findings; pedal near its stop at high
   power/hover, banked load terms, behaviour at 13 t (U1), and paces/jerks/bandwidths beyond the
   Mi-24P's starting values stay unknowable before flight.
9. **Move-and-hold cyclic (Stage 3) — a separate, Mi-8-only cyclic mode, not a new law term.**
   Flown normally the pilot holds the cyclic still once SAU has settled, and moves it only to
   correct; `M.cyclic_goal`/`M.cyclic_hold_step` (`flight_law_one.lua`) reproduce that: wanted
   bank from heading error plus a lead on the bank-implied turn rate, wanted nose from speed
   error plus a lead on measured acceleration around a slowly filtered level attitude, both
   clamped by the Mi-8's own 30 deg bank limit and a nose ceiling (values: implementation.md).
   Per axis: one move through the measured per-speed gain table, then hold and relearn the
   settled attitude as "wanted", moving again only once the gap exceeds a band for a still time,
   or a much larger gap after a shorter wait. `M.solve`'s fixed-control pass pins the cyclic
   exactly at the planned command regardless of collective, so the collective solves alone with
   the cyclic's own move folded in. Debug switch `cyclic_hold` (1 default for the Mi-8, 0 = the
   continuous law above); `nx.cyc` resyncs to the true stick every step so a switch never jumps
   it. Gated off (continuous law flies instead) whenever the aircraft or the commanded goal is
   below the measured 100-200 km/h range -- that zone has no SAU-settle data and, bench-found, a
   goal landing there makes move-and-hold's own large, sustained correction overshoot before it
   can relearn.

**Mi-24P identity:** every change above defaults to the Mi-24P's current values (`d=h=0`,
`scale=sign`/`offset=0`, `rpm_zero_pct=88`, each table's default entry, no lateral seat field, no
first-write learning, `cyclic_hold=0`). Proof: its fixtures pass unchanged at every mechanism
commit; no Mi-24P file's values change, only `flight_control.lua`/`ai_pilot_seat_from_camera`
gain optional parameters.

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
| 3 mech. — done | Move-and-hold cyclic (point 9); `flight_mode1` flip and first debug-API flight still ahead |
| 4 | Tune from the Stage 3 flight; slow flight and hover, each its own flight (U3/U6) |

## Out of scope

Mode 2 (ED's AI pilot, Mi-24P only), sling loads, weapons, engine failure, landing/take-off, real
Mi-8 radio.

## Verification

- Mi-24P flight outputs unchanged on the existing law fixtures, at every mechanism commit.
- Bench: heading hold, turn entry/exit, speed/height changes at 100/150/200 km/h, plus a hardest
  climb and pull-out where rotor never drops below 88%, on a toy fitted to the SAU-on flights
  (RPM curve from one flight), plus slowing to a hover in descent and a full-demand hover climb (U6).
- Bench, point 9 (`test_mi8_bench_lua.py`): turns, speed/height steps, combined, a 60 s drift
  hold, a light disturbance, a mid-flight `cyclic_hold` switch, real stick stillness -- against
  the user's own flown bench figures, not a second invented target.
- Live: a debug flight per Stage 3 and 4, by agreement with the user.

## Risks

- **Wrong sign/offset** pushes the wrong way or scale; comes from the probe, not gauge files.
- **Values belong to one weight** (11-11.4 t, U1); heavier may need retuning, deferred.
- **Pedals near their stop** in hover/high power may bind before the RPM line acts.

## Decisions Requiring User Input

**Answered** by the user, 2026-12-29.

- **U1. Weight:** tune at the weight flown in the instant-action mission (two S-8 pods, two gun
  pods, ~1500 kg fuel, door gunner), 11.0-11.4 t per the manual's table 8.1. A check at 13 t
  comes later.
- **U2. SAU:** pitch and roll stay on in Mode 1; heading and altitude off.
- **U3. First version:** forward flight first (100 to 200 km/h), slow flight and hover as the step after.
- **U4. Sink limit:** 1.5 m/s in the hover rising to 3 m/s at 50 km/h.
- **U5. Rotor RPM never below 88 %;** no cap on the collective itself.
- **U6. Slow flight in the first version:** he tries any speed, hover and slow take included, as in the
  Mi-24P; no refusal. Values below 100 km/h are untuned until the later step, so U4 and U5 must hold there.
- **U7. SAU loses power while he flies:** he hands back with a callout. How to read the loss is open.
