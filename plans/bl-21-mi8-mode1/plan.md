# BL-21 stage 3: Mode 1 for the Mi-8 (plan)

Measured 2026-12-29: `aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md`.
DCS World video game add-on: the simulated Mi-8MTV2; no real hardware. Facts and gaps:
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

Evidence: the law/profile/control code, plus two throwaway bench scripts (toy plant extended with
the probe's measured response, run against the unmodified law, kept in `/tmp`, not committed).

1. **SAU attitude pull-back — no new law term.** The law closes attitude→rate→acceleration on
   *measured* `q,p,q_dot,p_dot`, not an open-loop rate model. Bench, toy fitted with measured
   `d,h` (settle-to-attitude), flown through heading hold, a 60° turn and speed/height changes at
   100/150/200 km/h: within ~1° bank overshoot of a `d=h=0` run — no hunting, no hand-backs. The
   Mi-8 profile needs only first-cut `a_p`/`a_r` cells; `d`/`h` never enter the law.
2. **Axis mapping — affine scale+offset, capture/write layer only.** `sign`/`law_dir`
   (`flight_control.lua`) are pure ±1 multipliers, no offset, so the Mi-8 collective's
   `argument = -0.5*command + 0.5` can't be expressed. Add an `offset` field (default 0); default
   `scale = sign` keeps every Mi-24P axis identical. The law already reads collective in argument-
   equivalent units (`SIGN`/`LAW_DIR` cancel), untouched; the conversion lives in
   `flight_control.lua` alone.
3. **Trim jolt — take-time capture, not a fixed seed.** `write_bias_seed` plus the online learner
   assumes one fixed, mission-long offset (pedals). The Mi-8's pitch/roll offset is the player's
   trim: constant within a flight, different flight to flight (0.046/0.008 measured; 0/0 after a
   fresh hot start) — unpredictable as a constant. Add a per-axis "capture at take" option: a
   flagged axis seeds `fc_write_bias` from the live raw argument at the take frame; the learner
   refines it as today. Default off elsewhere.
4. **Rotor RPM floor — `rpm_zero_pct = 90` for the Mi-8.** `M.line_rpm` balances collective-rate
   at `rpm_zero_pct` (a set point, not a floor), never capping collective position — matching U5.
   Bench, on the probe's collective→RPM curve (0.75→94%, 0.80→91%, 0.92→90.7% held 10 s,
   1.0→84.6%, 1 s lag): 88 (Mi-24P's) settles full collective at 85.9% (fails); 89 clears by only
   0.45 pt; **90 clears with ~2 pt margin, still reaching the sustainable 0.92 climb in 2.2 s**;
   91–92 refuse collective the rotor can carry. `k_rpm`/`t_rpm_s`/engine factor stay at the
   Mi-24P's values (Stage 4 tunable).
5. **Per-aircraft limits — `tuning.table`, keyed by aircraft type.** `flight_control_limits()` is
   one global dict, no aircraft argument; `tuning.table(key, defaults_by_entry, lo, hi)` already
   fits this shape, unused elsewhere. Add one per limit (top speed, blade stall, VRS sink/tight-
   sink), keyed by type; Mi-24P keeps its numbers as the default entry. Best-climb speed is
   already per-aircraft (`best_climb_kmh`) — only the Mi-8's value needs setting. VRS:
   `height_row`/`handback_check` key on `inp.ias_kmh`; `v_g_f`/`v_g_r` (ground speed along/across
   the nose) are already resolved there — add a Mi-8-only branch computing horizontal speed; the
   Mi-24P's path is untouched.
6. **SAU power loss — lamp arg 783, existing cause/callout path.** Best candidate:
   `lamp_AP_pitch_roll_on` (783), a per-channel ON lamp — cleaner than the IN-4 needles (122–125,
   ambiguous at zero). Native controller logic isn't readable from Lua, so **before Stage 3
   closes**, a short probe logs 783/138/122-125 for 2 s, kills the 36V inverter (542) or pulls CB
   Autopilot: Main (620) as in the lab test, logging 5 s after — 783 dropping to 0 and staying
   settles it. No new Python: `derive_cause`/`flight_authority` already speak for any cause
   outside `{release, stop, reset}`; the Mi-8 needs one new cause string (`sau_lost`) inside the
   existing, aircraft-agnostic Lua frame. If unconfirmed in time, only the handback waits — Mode 1
   itself does not.
7. **Mode 1 without a switch hold.** `mode1_switch_hold.py` self-gates on effector presence; the
   Mi-8's registry has no SAU-off buttons, so it's a no-op. Take/handback is already flag-driven
   (`flight_mode1`), not Mi-24P-named; `debug_api.lua` needs no new code. A new aircraft needs
   only additive data: `profiles/mi-8mt.lua`, `PROFILES["Mi-8MT"]`, and a **new**
   `config/sequences/mi-8mt/aircraft.toml` (directory exists, file doesn't). Exception: seats —
   `ai_pilot_seat_from_camera` discriminates by forward offset only, and the Mi-8's seats share it
   (4.0 m), differing only laterally (±0.6 m) — needs a small additive change (signed lateral
   projection, gated on an optional `boundary_lateral_m` field), tested against Mi-24P fixtures.
8. **Safe starts / must-measure / unknowable:**
   - *Safe as Mi-24P's:* law structure, write-bias shape, `sign`→affine default, `k_rpm`/
     `t_rpm_s`/engine factor, `mode1_switch_hold.py`, `commands.lua`/`flight_desired.lua`/
     `debug_api.lua`, `tuning.table`.
   - *From the findings:* per-axis sign/scale/offset, `a_p`/`a_r`/pedal/collective cells, level
     trims, `rpm_zero_pct=90`, VRS 1.5→3 m/s by horizontal speed, top speed/stall bounds, seat
     lateral offset.
   - *Unknowable before flight:* pedal near its stop at high power/hover, banked load terms,
     behaviour at 13 t (U1), whether arg 783 truly reads power loss (point-6 probe), paces/jerks/
     bandwidths beyond the Mi-24P's starting values.

**Mi-24P identity:** every change above defaults to the Mi-24P's current values (`d=h=0`,
`scale=sign`/`offset=0`, `rpm_zero_pct=88`, each table's default entry, no lateral seat field, no
take-time capture). Proof: its fixtures pass unchanged at every mechanism commit; no Mi-24P file's
values change, only `flight_control.lua`/`ai_pilot_seat_from_camera` gain optional parameters.

## Limits

Mechanisms: point 5 (`tuning.table`/VRS branch) and point 4 (`rpm_zero_pct`) above.

| Limit | Mi-8 manual | Mi-24P keeps | Mi-8 value |
| --- | --- | --- | --- |
| Top speed, under 1000 m | 250 (230 max wt) | 280 | 250 |
| Blade stall | ≤ top speed | 335 | 250 |
| Best climb speed | 120 km/h | 135 | 120 |
| Vortex ring sink | 3 m/s / 4 below 40 km/h | 2→4 m/s by IAS | 1.5→3 m/s by **horizontal** speed |
| Rotor RPM | 88% min | 88% | `rpm_zero_pct=90` |

## Stages

Mechanism and calibration are separate commits; `flight_mode1` is enabled only in Stage 3.

| Stage | Content |
| --- | --- |
| 1 — done | Measure |
| 2a mech. | Affine scale+offset in `flight_control.lua` (point 2) |
| 2b mech. | Take-time write-bias capture option (point 3) |
| 2c mech. | `tuning.table`-keyed limits; horizontal-speed VRS branch (point 5) |
| 2d mech. | SAU-loss cause string (point 6) |
| 2e mech. | Lateral seat discrimination, optional field (point 7) |
| 2f calib. | `profiles/mi-8mt.lua`, `PROFILES["Mi-8MT"]`, `aircraft.toml` (no `flight_mode1` yet), limit values, `rpm_zero_pct=90`, toy/`replay_one_law.py` Mi-8 option. Refused (`no_law`) until `one_law` exists |
| 3 | Point-6 probe; flip `flight_mode1` in both equipment lists; first debug-API flight 100-200 km/h |
| 4 | Tune from flight 3; slow flight and hover, each its own flight (U3/U6) |

## Out of scope

Mode 2 (ED's AI pilot, Mi-24P only), sling loads, weapons, engine failure, landing/take-off, real
Mi-8 radio.

## Verification

- Mi-24P flight outputs unchanged on the existing law fixtures, at every mechanism commit.
- Bench: heading hold, turn entry/exit, speed/height changes at 100/150/200 km/h, plus a hardest
  climb and pull-out where rotor never drops below 88%, on a toy fitted to the probe.
- Live: a debug flight per Stage 3 and 4, by agreement with the user.

## Risks

- **Wrong sign/offset** pushes the wrong way or scale; comes from the probe, not gauge files. First
  Stage-3 take at 500 m or higher.
- **Values belong to one weight** (11–11.4 t, U1); heavier may need retuning, deferred.
- **Pedals near their stop** in hover/high power may bind before the RPM line acts.
- **Arg 783 unconfirmed** until the point-6 probe runs; the SAU-loss handback may be late or
  missed until then. Mode 1 itself is unaffected.

## Decisions Requiring User Input

**Answered** by the user, 2026-12-29.

- **U1. Weight:** tune at the weight flown in the instant-action mission: two S-8 pods, two gun pods,
  about 1500 kg fuel, door gunner. *"Pretty normal mission weight."* From the manual's table 8.1 that is
  11.0 to 11.4 t, depending on the gun pods. A check at 13 t comes later.
- **U2. SAU:** pitch and roll stay on in Mode 1; heading and altitude off.
- **U3. First version:** forward flight first (100 to 200 km/h), slow flight and hover as the step after.
- **U4. Sink limit:** 1.5 m/s in the hover rising to 3 m/s at 50 km/h.
- **U5. Rotor RPM never below 88 %;** no cap on the collective itself.
- **U6. Slow flight in the first version:** he tries any speed, hover and slow take included, as in the
  Mi-24P; no refusal. Values below 100 km/h are untuned until the later step, so U4 and U5 must hold there.
- **U7. SAU loses power while he flies:** he hands back with a callout. How to read the loss is open.
