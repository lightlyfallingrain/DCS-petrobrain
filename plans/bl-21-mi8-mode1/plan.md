# BL-21 stage 3: Mode 1 for the Mi-8 (plan)

Measured 2026-12-29:
`aircraft-layer/research/2026-12-29-bl21-mi8-mode1-probe-findings.md`.
DCS World video game add-on: the simulated Mi-8MTV2; no real hardware. Facts and gaps: `body-layer/ROADMAP/BL-21.md`.

## Goal

Petrovich flies the Mi-8 on heading, altitude and speed as he does the Mi-24P, but like a transport:
slower, less power, and careful about sinking at low speed. The Mi-24P flies exactly as before.

The law (`flight_law_one.lua`) stays common ([[BL-18]]). Only its values and the axis mapping are the
Mi-8's.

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

## Stages

1. **Measure.** `aircraft-layer/dcs-export/Export.probe-mi8-mode1.lua`. Ground, hot start (without
   hydraulic pressure the controls do not move): which way and how far each command moves its control, and the camera position in both seats. Air: level trim at 60,
   100, 150, 200 and 230 km/h; small nudges of each control at 100, 150 and 200; climb, descent,
   hover, and a sink near the hover. Result goes to `aircraft-layer/research/`.
2. **Build, Mode 1 still off.**
   - `profiles/mi-8mt.lua` with `mode1_axes`, and `PROFILES["Mi-8MT"]` in `flight_profile.lua`.
   - Speed, stall and VRS limits per aircraft (below).
   - The toy plant and `replay_one_law.py` take the aircraft; both name the Mi-24P today.
   - Until its `one_law` block exists a take is refused (`no_law`), while the flight trace records.
3. **First flight with the debug API** (`debug-flight` skill), in forward flight at 100 to 200 km/h:
   take, hold, turns, height and speed changes. `flight_mode1` goes into both equipment lists here.
4. **Tune, then slow flight and hover.** Each its own flight.

Stage 2 of BL-21 (triggers) is not needed for the measuring flight. The debug API can say "you have
controls" for flight 3. Whichever comes first creates `profiles/mi-8mt.lua`.

## Where the Mi-8's values come from

| Values | Source |
| --- | --- |
| `cmd` 2001, 2002, 2003, 2087 | Known: the generic DCS commands, as in the player's saved Mi-8 bindings |
| Control args 180, 181, 266, 191 | Known. One set for both seats. The collective reads 0 to 1; the Mi-24P's reads −1 to 1 |
| Rotor and engine args and scale | Known: 42, 40, 41, 0 to 110 %, as on the Mi-24P |
| `sign`, `law_dir`, scale, write offset | Measured: signs as on the Mi-24P, collective `command = 1 - 2 * argument`, write offset 0 on pedals and collective, the trim on pitch and roll |
| Effect of each control (`a_p`, `b_p`, `a_r`, `b_r`, `lift_cell`, cross cells) | Probe nudges; the load terms need a banked flight later |
| Trim by speed, sideslip at rest, pedal per collective | Probe trims |
| Rotor and engine RPM lines, power left in a climb | Probe climb |
| Paces, jerks, bandwidths, estimator windows | Start from the Mi-24P's, then flight |

The collective's 0 to 1 scale is not covered by today's `sign`, which only turns an axis round. The
mapping needs a scale and an offset per axis, neutral for the Mi-24P.

## Limits

The manual (`Mi-8MTV2/Doc`, sections 2.2, 3.1, 3.3, 10.9 and table 8.9) against today's values:

| Limit | Mi-8 manual | Today, for every aircraft |
| --- | --- | --- |
| Top speed, below 1000 m | 250 km/h normal weight, 230 at maximum | 280 (`MAX_IAS_KMH`) |
| Blade stall line | none given; stay at or under the top speed | 335 (`RETREATING_BLADE_STALL_IAS_KMH`) |
| Best climb speed | 120 km/h | 135 (`best_climb_kmh`, Mi-24P profile) |
| Climb rate near the ground | 9 m/s normal weight, 7 at maximum | 8 routine |
| Vortex ring | sink over 3 m/s straight down, or over 4 m/s below 40 km/h; getting out costs 50 to 200 m | 2 m/s at 0 rising to 4 m/s at 50 km/h |
| Rotor RPM | 88 % at least, 30 s | 88 % |

- The first two and the VRS limits are sent by body-layer and are the same for every aircraft. The
  Mi-8 needs its own, still inside the bounded tuning mechanism. Unset, an aircraft keeps today's.
- The VRS limit starts lower than the Mi-24P's, because the user says the Mi-8 is more prone to it.
  Measured: past about 6 m/s near the hover the sink ran away to 39 m/s and cost about 370 m. First
  values: 1.5 m/s at the hover, 3 m/s at 50 km/h, by horizontal speed: in a fast sink the airspeed is
  mostly downward and would loosen the limit.
- **Rotor RPM never below 88 %; the collective itself is not capped** (user, 2026-12-29: *"there may be
  situations where it's needed"*). Full collective stays available while the rotor holds. Measured: at
  full collective the rotor fell to 85 % and the generators tripped, which also takes the SAU.
  The law has this line already (`k_rpm`, `rpm_zero_pct`, `t_rpm_s`), but it balances at 88 % and can
  dip under. The Mi-8's `rpm_zero_pct` sits higher, first value 90 %, set on the bench so that the
  lowest RPM of any manoeuvre stays at 88 % or more.
- A speed goal above the Mi-8's top speed is held to it, as on the Mi-24P.

## Autopilot

Unlike the Mi-24P ([[BL-B183]]), the Mi-8's SAU pitch and roll stay **on** while Petrovich flies: they
are always on in normal flight and the panel has no OFF button (user, 2026-12-29). The SAU damps and
holds attitude, and moving the stick moves the attitude it holds. Measured with it on: a held stick
settles at about 4° per 0.05 instead of turning on at a steady rate, which the law does not expect.
Heading and altitude channels stay off.

**Open design question for the architect:** the law needs a term for this pull back to the held
attitude, neutral (0) for the Mi-24P, or proof on the bench that its estimator absorbs it. The bench
toy gets the measured `a`, `d`, `h` first, so the choice is tested and not argued.

Pitch and roll writes also land off by the player's trim. `write_bias_seed` covers only the pedals
today; the Mi-8 needs it for pitch and roll.

## Out of scope

Mode 2 (ED's AI pilot is Mi-24P only), sling loads, weapons, engine failure, landing and take-off,
real Mi-8 radio.

## Verification

- Mi-24P flight outputs unchanged on the existing law fixtures.
- The law bench passes on a toy fitted to the probe, with the Mi-8's values. It includes a hardest climb
  and a hard pull-out in which the rotor never goes below 88 %.
- Live: a debug flight per stage 3 and 4, by agreement with the user.

## Risks

- **A wrong sign makes the law push the wrong way.** The first guess for the Mi-24P's pedals was
  wrong. Signs come from the probe, not from the gauge files; the first take is at 500 m or higher.
- **The values belong to one weight.** A loaded Mi-8 has much less power. See U1.
- **Pedals near their stop in the hover,** as on the Mi-24P: the manual calls for full right pedal at
  full power. Forward flight comes first for that reason.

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
