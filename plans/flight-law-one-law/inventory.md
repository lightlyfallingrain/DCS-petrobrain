# BL-B154: the flight law today, rule by rule, and what one law would need

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its controls
and its flight law are simulated; nothing here touches real hardware.

**A working paper for a conversation. Inventory and analysis only: no design is chosen, nothing is
planned, no code is changed.** Entry: `body-layer/ROADMAP/BL-B154.md`. The user's words:
`docs/acceptance/2026-12-03-sortie-feedback.md`, "Simple break, and what the law must be", and a
second message the same day quoted in section 4.

Code read: `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` and `flight_profile.lua` at
`3835b2e5` (BL-B150 Stage 1 in, Stage 2 taken out). Logs read (root checkout, read-only):
`body-layer/logs/telemetry-axis-and-breaks/` (the hand-flown reference flights) and
`docs/acceptance/logs-2026-12-01/` (sorties 14 and 15). Every number below is marked **measured**
(read from a log by a script kept outside the repository), **inferred** (reasoned from a measured
number) or **unknown**.

## The short version

| | |
|---|---|
| Rules, guards, gates and special cases outside the core law | **114** |
| Of those, existing because the law itself misbehaved in a flight or review | **55** |
| Class (e), patches and anti-windup | **25**, as many as the aircraft limits (25) |
| Share of flight time the law runs with none of six logged special cases on | **38 to 68 %** (sorties 14 and 15, measured) |
| Rules acting in the sortie 15 fast break, entry to recovery | **25** |
| Is the user's description a known family? | Yes: incremental (sensor-based) control, with an effect matrix. Section 4 |
| Does that family alone prevent sortie 15? | **Not shown.** A replay puts the stick on its stop 0.6 to 0.9 s sooner, with the nose still rising 18 °/s. Section 4 |

## 1. What the law is today

Three reference shapers (heading, height, speed) turn a goal into a wanted rate. From those the law
builds one wanted acceleration in three parts: forward, sideways, up. That is the lift vector. After
that point the four controls go four different ways.

```mermaid
flowchart LR
  G["Goals<br/>heading, height, speed"] --> S["Three shapers<br/>wanted rate of each"]
  PR["Protection<br/>floor, terrain ahead"] --> S
  S --> A["Wanted acceleration<br/>forward, sideways, up<br/>= the lift vector"]
  A --> DIR["Direction<br/>bank and nose targets"]
  A --> LEN["Length<br/>3 % nudge only"]
  DIR --> CYC["Cyclic<br/>angle error, angle rate, trim"]
  LEN --> COL["Collective"]
  S --> COL
  BRK["Break hold<br/>set position"] --> COL
  GRD["Rate guards<br/>RPM, engines, stops"] --> COL
  COL -->|"rate of collective"| CYC
  COL -->|"rate of collective"| PED["Pedals<br/>slip ball, yaw rate"]
  CYC --> OUT["Four control positions"]
  COL --> OUT
  PED --> OUT
  T["Telemetry<br/>velocity, rates, angles, ball"] --> S
  T --> A
  T --> CYC
  T --> PED
```

| Control | Computed from | Lift vector in it? |
|---|---|---|
| Cyclic, fore and aft | Nose target = tilt for the wanted forward acceleration + a slow trim on the forward acceleration error + a speed integral. Stick = trim + 0.03 per degree of nose error − 0.01 per °/s of nose rate + the counter for a collective raise | **Direction: yes.** The stick itself works on angles, not on acceleration |
| Cyclic, left and right | Bank target = tilt for the wanted sideways acceleration (turn rate × speed) + a slow trim. Stick = trim + 0.03 per degree − 0.01 per °/s | **Direction: yes.** Same remark |
| Collective | Sum of: lift length × 0.05; an integrator on the up-acceleration error; a feed-forward from the wanted climb rate; less collective when slowing; in a break, a set position held. Then nine rate guards in a fixed order | **Length: barely.** One of five sources, and the smallest |
| Pedals | Slip ball (integral and proportional), a yaw damper, a yaw-rate integral near hover, and three feed-forwards (collective rate, slowing, turn entry) | **No.** The pedals never see the lift vector |

Three facts about where the lift vector stops:

- **The length term is 3 % of what the aircraft does.** `k_lift_ff` gives 0.05 of collective per g of
  lift. The reference flights give 0.5 to 0.6 g per 1.0 of collective (measured, section 4), so 1 g
  needs about 1.7 to 2.0. The collective is really driven by the integrator and the climb-rate
  feed-forward.
- **The cyclic's inner loop is about half as strong as the aircraft's response allows.** Tied to the
  measured pitch response (57 to 68 °/s² per 1.0 of stick) the same loop would be 0.05 to 0.09 per
  degree and 0.0175 per °/s (inferred; today 0.03 and 0.01).
- **Limits and shortages are counted in collective rate, not in lift.** "Shortfall" is the collective
  rate the guards refused. Speed, bank and the vertical reference each react to it by a rule of
  their own (section 3).

## 2. The rule inventory

Not counted: the core in section 1 (three shapers, the acceleration, the tilt targets, the angle
loops, the collective integrator, the ball loop), and the collective-step calibration (a testing
aid).

Classes: **a** aircraft limit or controllability; **b** terrain and floor protection; **c** shaping
of the required change; **d** compensating for a coupling between controls; **e** patch for a
behaviour the law itself produced (anti-windup included, marked "aw"); **f** state and lifecycle.

"Born" = Y when the rule exists because a flight or review showed the law misbehaving, whatever its
class.

### Heading and roll (19)

| ID | Rule | What it does | Brought by | Reads → overrides | Class | Born |
|---|---|---|---|---|---|---|
| H1 | Turn-rate ceiling | Rate never above what the bank limit gives at this speed | original plan | speed, bank limit → rate reference | c | N |
| H2 | Roll-in limit | Rate builds over `t_roll` 2 s, at most 6 °/s² | original plan | → rate reference | c | N |
| H3 | Gain schedule by speed | All three shapers' acceleration caps × 0.3 at hover to 1.0 at 150 km/h | LV-3 B | IAS → all shapers | c | N |
| H4 | Inherited rate | A rate above the ceiling at take is not cut | sortie 11-24, "first goes level" | → H1 | f | Y |
| H5 | Held bank | A take in a turn holds that bank, no heading goal | LV-1 amendment A | → heading shaper | f | Y |
| H6 | Held bank ends slow | At 25 km/h and below the bank is let go | LV-3 F, U15 | hover blend → H5 | f | N |
| H7 | Turn mode | "Turn left" runs a rate; "level off" stops and takes the heading reached | original plan | → heading goal | f | N |
| H8 | Turn mode near hover | Its rate fades to the hover yaw cap | LV-3 review (102 °/s at 2 m/s) | hover blend → H7 | e | Y |
| H9 | Break bandwidth | A break uses a faster shaper (1.0 against 0.3) | LV-2 review, cap never reached | break → shaper | c | Y |
| H10 | Break rate ceiling | Smaller of 40 °/s and the rate at 40° bank | LV-2 amendment B | break → H1 | c | N |
| H11 | Hover blend, heading | Bandwidth and rate cap fade to hover values, 80 to 25 km/h | LV-3 C | ground speed → shaper | c | N |
| H12 | Hover turn by pedal margin | Hover turn rate × remaining pedal, never under 30 % | low-speed yaw, U25 | pedal margin → H11 | a | N |
| H13 | Drift hold | Near hover the sideways demand comes from sideways ground speed | LV-3 B | hover blend → sideways acceleration | c | N |
| H14 | Tilt floor | The tilt formulas never divide by less than 0.7 g | sortie 12 cause B (3.5× amplified) | up acceleration → both tilts | e | Y |
| H15 | Turn gives | Bank target shrinks when the shortfall is large, at most to 30 % | original plan, section G | shortfall → bank | a | N |
| H16 | Break bank ease | Bank eases with the sink being arrested, not under the normal bank's share | sortie 11-28, BE6 | sink, release → bank | b | Y |
| H17 | Bank target bound | Bank target within limit + 8° | sortie 12 cause B (−67°) | → bank target | a | Y |
| H18 | Bank trim hold (aw) | Trim stops while bank is over 10° off its target, bound ±8° | original; split per axis BL-B146 | → trim | e | N |
| H19 | Roll stick anti-windup (aw) | Stick trim stops when the whole output is on a stop | LV-2 rework F | → stick trim | e | Y |

### Speed and pitch (22)

| ID | Rule | What it does | Brought by | Reads → overrides | Class | Born |
|---|---|---|---|---|---|---|
| P1 | Speed braking ceiling | Reference rate never above what can still be braked | re-fly 11-25, hunting | speed error → reference rate | e | Y |
| P2 | Acceleration limit | Reference rate within `max_accel` | original plan | → reference rate | c | N |
| P3 | Power balance | Out of power in routine flight: acceleration gets a share, climb the rest; eases in from collective 0.8 | sortie 12 item 2; sortie 14 U46 | collective, shortfall time, climb got → acceleration | a | Y |
| P4 | Balance bypass | P5 and P6 switch the balance off | sortie 12 | P5, P6 → P3 | a | N |
| P5 | No height: speed up | Pedal near its stop, climb wanted, near the floor: speed reference at least 60 km/h | low-speed yaw C | pedal margin, height → speed reference | a | N |
| P6 | Cannot hold: speed up | Sinking, collective full, pedal on the stop: same | sortie 3 | sink, pedal → speed reference | a | Y |
| P7 | Speed yields | On a shortfall under protection or in a break: speed reference drops, at most 50 km/h, not under 100 | M3 D, R1; narrowed sortie 12 | shortfall → speed reference | b | Y |
| P8 | Nose-back give | Same cases: nose trim moves back with the shortfall | original G, narrowed sortie 12 | shortfall → nose trim | b | N |
| P9 | Break shortfall scale | In a break the shortfall counts only as height runs out | LV-2 C, "too much pull back" | release → P8, H15 | e | Y |
| P10 | Forward jerk ramp | Wanted acceleration changes at most 0.5 (hover) to 5 m/s³ | LV-3 G; bypass removed sortie 11 (16° step) | → nose target | c | Y |
| P11 | Slower nose-up | Toward less acceleration the ramp is 1.5 m/s³ | sortie 12 U36 | → nose target | c | Y |
| P12 | Speed means two things | IAS above 80 km/h, ground speed under 25, blended between | LV-3 U12 | → speed error | c | N |
| P13 | Nose trim hold (aw) | Trim stops while the nose is over 10° off target, bound ±15° | original; per axis BL-B146 | → nose trim | e | Y |
| P14 | Speed integral | A slow integral of speed error into the nose trim | sortie 12 item 5 | speed error → nose trim | c | Y |
| P15 | Speed integral freezes (aw) | Off while the reference moves, speed yields, balance below 1, a break, or the nose target is on its limit | sortie 12 item 5 | four flags → P14 | e | N |
| P16 | Nose target limit | −15° to +15° on the sum | user, "−15 is about the max" | → nose target | a | N |
| P17 | Pitch stick anti-windup (aw) | Stick trim stops when the whole output is on a stop | sortie 11-28 (nose to −52°) | → stick trim | e | Y |
| P18 | Trim error clamp | Stick trim integrates at most 3° of nose error | sortie 12 cause C | → stick trim | e | Y |
| P19 | Raise counter | A collective raise puts in forward stick by speed: part stays, part fades in 3 s | BL-B150 Stage 1, sortie 15 | wanted collective rate → stick | d | Y |
| P20 | Lowering | No stick with a lowering; its trim arrives afterwards | reference flights 12-03 | → stick trim | d | Y |
| P21 | Counter bounds (aw) | Lead and owed trim are bounded | BL-B150 Stage 1 | → P19, P20 | e | N |
| P22 | Slowing takes collective off | Less collective for a wanted deceleration, capped, fades near hover | user 11-20; reworked 11-27 (100 m lost) | wanted deceleration → collective | d | Y |

### Height and collective (48)

| ID | Rule | What it does | Brought by | Reads → overrides | Class | Born |
|---|---|---|---|---|---|---|
| V1 | One floor | 50 m, or the AGL goal if lower | M3 A | → goal, V12 | b | N |
| V2 | Barometric goal floored | A barometric goal never puts him under the floor | M3 A | → goal | b | N |
| V3 | Break floor | In a break: entry height −100 m, not under V1 | Decision 29, M3 | → goal, V12 | b | N |
| V4 | Break release | How much a break may sink: height left over 30 m or 4 s of sink, × height at entry | LV-2 rework D.1, U32 | height, sink → V32, V38, P9, H16 | b | Y |
| V5 | Hold or follow | Within 10 % of an AGL goal he flies level over a frozen ground height; five ways out, one way in | sortie 12 item 6 | AGL, ground ahead → height reference | c | N |
| V6 | Routine rate band | Climb and sink at most 8 m/s | sortie 12 item 1 | → climb reference | c | Y |
| V7 | Slower near the floor | Sink reference shrinks close above the floor | sortie 12 item 1 | height → V6 | b | N |
| V8 | Sink ramp | 4 m/s at 50 km/h rising to 8 at 80 | U43 | IAS → V6 | a | N |
| V9 | Early climb | Adds the ground's rise rate over the next 4 s on the track | sortie 14 design pass (72 m at "100") | terrain grid → climb reference | b | Y |
| V10 | Faster at speed | Vertical acceleration cap 1.0 rising to 2.0 at 200 km/h, routine only | U31 | IAS → shaper | c | N |
| V11 | Terrain ahead | Climb rate needed to clear each point by the floor; ignores relief under 10 % | M3 B, U21 revised, U38 | terrain grid → vertical demand | b | N |
| V12 | Floor protection | Sinking and the stopping distance exceeds the height left: asks the acceleration needed | sortie 11-28 | sink, height → vertical demand | b | Y |
| V13 | Floor dip | Outside a break the line is 5 % under the floor | sortie 14, U48 | → V12 | e | Y |
| V14 | Protection only raises | Never lowers the demand | sortie 12 cause A, sortie 14 | → V11, V12 | e | Y |
| V15 | Terrain trigger | Two-part test for when V11 takes over | sortie 12 cause A; amendment 12-01 (52 edges) | caps, band → V11 | e | Y |
| V16 | Protective bounds | 5 m/s² and 12 m/s at most | sortie 11-29 (1458 m/s², 59 m/s) | → V11, V12 | a | Y |
| V17 | Protection ends hold | A binding leaves V5's hold | sortie 12 item 6 | → V5 | f | N |
| V18 | Pedal ease | Pedal near its stop, climb wanted, under 60 km/h, height to spare: demand −0.5 m/s² | low-speed yaw B, U42 | pedal margin → vertical demand | a | N |
| V19 | Climb by pedal margin | A commanded climb under 60 km/h shrinks inside the last 10 % of pedal | sortie 3 | pedal margin → vertical demand | a | Y |
| V20 | Climb-commanded flag | Marks a commanded climb in progress | sortie 3 defect 1 | goal → V19, V30, V5 | f | Y |
| V21 | Vertical braking ceiling | As P1, for the climb reference | sortie 8; sortie 14 obs 1 | height error → climb reference | e | Y |
| V22 | Band hands back real acceleration | When V6 clamps, the demand is what the reference really did | sortie 12; review 12-01 (120 m/s²) | → vertical demand | e | Y |
| V23 | Ease down | After a terrain climb, sink at most 10 m/s until back in band | M3 C, U20 | → climb reference | c | N |
| V24 | Vortex-ring cap | Under 50 km/h sink at most 4 m/s; 2 m/s near 0 | Decision 31; sortie 3 | IAS → climb reference | a | N |
| V25 | Sink wall | Sinking 2 m/s past the limit: collective no lower, plus an upward demand | sortie 12 item 1 | measured sink → collective | e | Y |
| V26 | Routine collective floor | Collective not under −0.5 in routine flight | sortie 12 item 1 | → collective | a | Y |
| V27 | Power governor | Out of power: climb reference at most 2 m/s above the climb achieved, not under 0 | M3 C; sortie 12 issue 6 | shortfall, collective → climb reference | a | Y |
| V28 | Governor in a break | Same bound while the break holds the collective | sortie 14 fix 3b (+6 while sinking 9) | break → climb reference | e | Y |
| V29 | Governor, low side (aw) | Collective on its floor: reference at most 2 m/s under the sink achieved | M3 C | → climb reference | e | N |
| V30 | Height reference follows (aw) | Under protection or pedal ease the height reference is the measured height | M3 C; sortie 3 (99 to 23 m) | → height reference | e | Y |
| V31 | Vertical jerk ramp | Near hover the demand ramps; not at speed, not under protection | LV-3 G, U27 | → vertical demand | c | N |
| V32 | Break may sink | Vertical demand fades with V4 | LV-2 rework D.2 | V4 → vertical demand | c | Y |
| V33 | Vertical demand bound | −0.3 g to +1 g | sortie 12 cause B (−6.5 m/s²) | → vertical demand | a | Y |
| V34 | Climb feed-forward | Collective per m/s of wanted climb, more for up than down, at most 0.8 /s | "fly it like the pilot" D | climb reference → collective | c | N |
| V35 | Its gate (aw) | Off outside routine, in a break, out of power, on the floor | same | four flags → V34 | e | N |
| V36 | Its re-base | Across a protection it restarts from its target | sortie 14 item 2a (stuck at 47 m) | → V34 | e | Y |
| V37 | Break drop | Collective lowered 0.55, half of that at 110 km/h | LV-2 rework D.3 | entry speed → V38 | c | N |
| V38 | Set and hold | The break sets the collective once and holds it | "fly it like the pilot" A, sortie 6 ringing | entry collective → collective | c | Y |
| V39 | Hold yields | Hold weight 0 under floor, terrain or pedal ease | same | → V38 | b | N |
| V40 | Hold lowering bound | Back to the hold at most 0.8 /s | sortie 14 fix 3a (0.96 to 0 in one step) | → collective | e | Y |
| V41 | One-way window | After roll-in until the break ends the collective is not lowered | "fly it like the pilot" A; sortie 14 item 3, U50 | break → collective | c | Y |
| V42 | Lowering bound | From 150 km/h never lowered faster than 0.8 /s | BL-B150 Stage 1 | IAS → collective | d | Y |
| V43 | Rotor RPM ease | Under 88 % rotor: collective eases at 0.3 /s | user 11-25 | rotor RPM → collective | a | N |
| V44 | Blade-stall cap | Within 20 km/h of the limit speed: no raise | Decision 30 | IAS → collective | a | N |
| V45 | Engine schedule | Engines under 93 %: raise rate tapers, down to 0.2 /s at 74 % | LV-1 C | engine RPM → collective | a | N |
| V46 | Collective anti-windup (aw) | Stops at the travel stops; integrator backed out of the result | original H | → collective | e | N |
| V47 | Raise lag | Above 100 km/h a raise goes in through a lag (0.4 s at 200) so the stick leads | BL-B150 Stage 1 | IAS → collective | d | Y |
| V48 | Out of power, four ways | "Shortfall" last step; shortfall lasting 1 s; collective at 0.999; collective past 0.8 | M3; sortie 12; sortie 14 | → P3, P7, P8, H15, V27, V35 | a | N |

### Yaw and pedals (13)

| ID | Rule | What it does | Brought by | Reads → overrides | Class | Born |
|---|---|---|---|---|---|---|
| Y1 | Ball fades near hover | Slip-ball share goes to 0 under 25 km/h | LV-3 D | hover blend → pedals | c | N |
| Y2 | Ball by load | Ball counts fully from 0.7 g, not at all under 0.5 g | sortie 12 issue 6 (+0.40 pedal at 0.03 g) | load factor → pedals | e | Y |
| Y3 | Yaw damper | Pedal against yaw the bank does not explain, at most 0.25 | LV-3 D | yaw rate, bank → pedals | d | N |
| Y4 | Hover yaw rate | Near hover the pedals fly a yaw rate | LV-3 D | hover blend → pedals | c | N |
| Y5 | Hold the nose while slowing | The same integral also under 100 to 130 km/h while holding a heading | "fly it like the pilot" C(b) | IAS, heading held → pedals | d | Y |
| Y6 | Collective to pedal | Pedal per collective: 0.35 under collective 0, 0.6 above, 0.6 at hover | LV-1 D; sortie 12 cause E | collective rate → pedals | d | Y |
| Y7 | Slowing to pedal | Pedal with a falling speed only | "fly it like the pilot" C(a) | speed change → pedals | d | N |
| Y8 | Pedal bound at the stop | Integrator bounded at the learnt reachable pedal | low-speed yaw; sortie 7 | learnt stop → pedals | a | Y |
| Y9 | Pedal stop learner | Learns where the pedal stops going | low-speed yaw A | cockpit pedal → Y8, Y13 | a | N |
| Y10 | Turn-entry pedal | A small pedal with the turn rate | original F | turn rate → pedals | d | N |
| Y11 | Hover pedal band | In a commanded hover turn pedal stays within ±0.3 of the steady value | LV-3 E, user; corrected 11-28 | → pedals | a | Y |
| Y12 | Hover pedal reference | Tracks, then freezes during a turn | LV-3 E | → Y11 | f | N |
| Y13 | Pedal margin flags | Margin left, near the stop, low speed | low-speed yaw; sortie 7 (55 % read as 7 %) | → H12, V18, V19, P5, P6 | a | Y |

### Output and lifecycle (12)

| ID | Rule | What it does | Brought by | Reads → overrides | Class | Born |
|---|---|---|---|---|---|---|
| O1 | Output rate limit | No control moves faster than 4.0 /s | mode 1 M1 | → all four | a | N |
| O2 | Bad value hold | A non-finite output repeats the last; released after 1 s | BL-B135/137 | → all four | f | N |
| O3 | Wobble | ±0.001 so the game keeps the override | M0 probes | → all four | f | N |
| O4 | Envelope check | Dead or non-finite telemetry hands back | mode 1 M1 | → mode | f | N |
| O5 | Rates | Law at 30 Hz, write every frame | user 11-20 | | f | N |
| O6 | Take | Starts from the controls as they are, goal at the stopping height | Decisions 21, 24 | | f | N |
| O7 | Break end | Heading reached: break fields cleared, height reached becomes the goal | Decisions 27, 29 revised | → goal, V3, V38, V41 | f | Y |
| O8 | Break entry capture | Height, speed, collective at entry | LV-2 rework | → V3, V37, V38 | f | N |
| O9 | Write-bias learner | Learns the offset between written and shown control (pedal 0.32) | sortie 11-24 | → outputs | f | N |
| O10 | Non-finite inputs | About 15 places where a bad reading takes the cautious branch | security passes | | f | Y |
| O11 | In-band clearing | In band clears V20 and V23 | M3; sortie 3 | | f | N |
| O12 | Collective-enabled gate | Collective terms off when the collective is not written | sortie 11-20 | → P19, Y6 | f | N |

### Count

| Class | Count | Of which born from a defect |
|---|---|---|
| a, aircraft limit or controllability | 25 | 11 |
| b, terrain and floor protection | 12 | 5 |
| c, shaping of the required change | 24 | 8 |
| d, compensating a coupling | 10 | 7 |
| e, patch for the law's own behaviour | 25 (10 are anti-windup) | 19 |
| f, state and lifecycle | 18 | 5 |
| **Total** | **114** | **55** |

Being honest about (e): it is as large as the aircraft limits, and "born" runs through every class. The limits
that carry a sortie's name (V16, V33, H17, V26) are bounds on values the law produced, not on
values the aircraft imposed. Counting those as patches too, about half of everything outside the
core exists to correct the law. Only 25 rules are what the user's three-part picture calls "rules
that guard against exceeding the aircraft limitations" and 12 "rules that guard against flying into
terrain".

## 3. Interactions

### What switches what

| Switch | Derived from | Rules it turns on or off |
|---|---|---|
| "Protection is on" (floor, terrain, pedal ease) | V11, V12, V18 | V5, V6, V21, V25, V26, V27, V30, V31, V34, V36, V38, V41, P3, P7, P8 (15) |
| "In a break" | heading goal with a rate | H9, H10, H16, V3, V4, V5, V9, V13, V28, V32, V34, V37, V38, V41, P7, P9, P15, Y5 (18) |
| "Out of power" (four definitions, V48) | collective and guards | P3, P7, P8, H15, V27, V35, P15 (7) |
| "Pedal near its stop" | Y9, Y13 | H12, V18, V19, V30, P4, P5, P6 (7) |
| Hover blend, 25 to 80 km/h | ground speed | H6, H8, H11, H13, P10, P12, P22, V31, Y1, Y4, Y5, Y6 (12) |

Speeds at which something changes, low to high: 25 (hover blend, tight sink cap), 50 (sink cap), 60
(pedal rules), 80 (blend ends, sink ramp ends), 100 (speed-give floor, raise lag starts, yaw hold),
110 (break drop), 130 (yaw hold ends), 150 (gain schedule full, lowering bound), 200 (vertical cap,
raise lag full), 220 (break drop full), 250 (counter table ends), limit − 20 (blade stall). Twelve
steps on one axis, each added on its own.

How often the plain law flies (measured, six logged flags: routine, no shortfall, balance at 1,
speed integral running, climb feed-forward open, not out of power):

| Flight | Mode 1 time | Plain | Speed integral frozen | Shortfall | Out of power |
|---|---|---|---|---|---|
| 14a, no breaks | 200 s | 68 % | 20 % | 13 % | 13 % |
| 14b, no breaks | 63 s | 38 % | 55 % | 5 % | 5 % |
| 14c, breaks | 100 s | 56 % | 44 % | 13 % | 7 % |
| 15a, breaks | 238 s | 39 % | 61 % | 24 % | 22 % |

### Sortie 15, left fast break, worked through

Times from `s15a` (measured). The diagnosis is `plans/flight-lift-vector/debug-2026-12-03-fast-break.md`;
this table adds which rule acts at each step.

| t | What happens | Rules acting |
|---|---|---|
| 169.0 | Break called at 247 km/h, 309 m | O8, H9, H10 |
| 169 to 171 | Collective lowered 0.26 → −0.19 with the roll-in; bank to 53° | V37, V38 |
| 171.0 | One-way window opens | V41 |
| 171 to 173 | Sink builds to 13 m/s; the break allows it | V4, V32 |
| 173.2 | Floor protection fires on the entry −100 m line, 281 m above real ground | V3, V12, V39 |
| 173.2 to 174.3 | Raise 1 to 0.35; engines at 91 %, so the raise is slowed; bank eased to 30° | V45, H16, V16 |
| 174.5 | Released. Collective held at 0.35. Bank target back to 41°, then 48° | V41, H16 |
| 174.5 to 178 | Nose swings +3° to −12°; sink back to 9 to 10 m/s | (pitch loop alone) |
| 178.0 | Protection fires again. Engines now at 94.6 %: nothing slows the raise | V12, V45 (silent) |
| 178 to 179.5 | Raise 2, 0.35 → 0.96, asking 5.3 m/s². Stick aft +0.2 at the start | V12, V16, pitch loop |
| 179.2 | Stick crosses zero; nose already rising 11 °/s | pitch loop |
| 179.5 | Protection lets go. Collective held at 0.96 | V41 |
| 180.5 | Stick on its forward stop; nose +16.6°, rising 18 °/s; nose target −9° to −15° | P16, P17 |
| 181.3 | Heading reached: break ends, goal becomes 221 m | O7 |
| 181.3 to 183.6 | Collective cut 0.96 → −0.26, fastest 1.27 /s; stick still full forward | V34, V35, V33 |
| 182.5 | Nose +48°, 165 km/h | |
| 185.3 | Nose −42°, 138 km/h | |
| 185.5 to 187 | Out of power; acceleration share 0.2; speed integral frozen | V48, P3, P15 |
| 187 to 193 | Collective 1.0 → rotor RPM ease takes it to 0.33 → back to 1.0 | V43, V45, V27 |
| 201 | Lowest height 151 m against a goal of 221 m; nose target −15° for 13 s | P16, P3 |

Twenty-five rules act between entry and recovery. None of them is wrong for the purpose it was written for. Three points
where two rules meet and nobody owns the result:

1. **V41 holds what V12 raised.** The one-way window was extended to the break's end (sortie 14) so
   the hold would not undo a protective raise. In sortie 15 the same extension keeps 0.96 of
   collective while the stick is on its stop.
2. **V45 decided the size of each raise by accident.** The engine schedule is an engine limit. In
   practice it is what kept the first raises small (engines spooled down by V38's lowering) and let
   the second go to the stop.
3. **H16 gives the bank back.** Bank eases while protection works, returns when it stops, and the
   returning bank makes the sink that fires protection again.

### Trouble already had

| Sortie or pass | Pair or chain | What happened |
|---|---|---|
| 11-29, twice | A goal read as terrain → protective demand with no bound | The collective flipped, control lost. Source of "sane values, always" |
| Sortie 3 | V19 on every upward demand + V30 | A hold sank through the floor at 30 km/h; height reference followed it from 99 to 23 m |
| Sortie 6 | Break drop tied to V4 every step | Collective rang through the turn. Brought V38 |
| Sortie 7 | Y13 with the write bias counted twice | 55 % pedal margin read as 7 %; pedal ease on with nothing wrong |
| BL-B146 | H18 and P13 as one gate | Bank error froze the nose trim; pitch swung ±10° in right breaks |
| Sortie 11 | Routine look-ahead ahead of V21; P10 bypassed at speed | Overshoot; a 10 to 16° nose step in one frame |
| Sortie 12 | V10 raised one cap; V15 compared across two caps | A floor became a pull-down. Then H14 amplified, H17 was missing (−67°), Y2 was missing (+0.4 pedal), V27 followed the fall. One change, five patches |
| Sortie 14 | V41 closing at roll-out against V12; V28 missing; V35 across bindings; P3 stepping at the stop | 0.96 → 0 in one step; reference at +6 while sinking 9; stuck at 47 m holding "50" |
| BL-B150 Stage 2 | A nose-up bound "in all flight" + P19 | Active in 4 to 9 % of routine flight, cut the stick that stops a falling nose. Taken out |

### Trouble that could come (inferred)

- **Anything that changes engine spool changes protection** (V45 with V12, V38).
- **Four meanings of "out of power"** feed seven rules. Near collective 0.8 to 1.0 they disagree.
- **The speed integral is frozen 20 to 61 % of the time** (P15). Held speed depends on which gates are open.
- **V34's gate edges land in the collective integrator.** Each new gate condition is a new small step.
- **P19 with any stronger pitch loop.** The counter and a loop that reacts to nose acceleration would both push for the same raise.
- **Twelve speed thresholds.** A speed change between 100 and 150 km/h crosses four.

## 4. How the user's description maps

The user, 2026-12-03:

> Instead of rules like how much to pitch or how fast, it should come from the required change in speed, alt, heading and the rate of change. Any change is S-curve, both absolute value change and rate change. From this we get how the lift vector and yaw force need to change and from that we get to control axis change. Again, we rarely know exact values of anything else than the desired speed, alt, heading, but we can control the deltas and read the current telemetry.

And, the same day (the first line quotes the main loop):

> "Incremental control is sensitive to delay and noisy signals, and the nose diverges with aft stick at 250 and above." / We also know what tends to happen when an axis value changes and what it needs for a balancing correction on the other axises. That must be part of the control law. And that too, does come from the lift vector direction, length and the gyroscopic forces caused by the rotor disc. The more blade angle, the more rotational torque it creates requiring tail rotor (pedals) to counteract it. This should not need extra logic, it comes straight from physics and therefore can be proactively adjusted early instead of just reacting to it late.

| Step in the user's words | Today | In the description |
|---|---|---|
| Required change, S-curved in value and rate | Three second-order shapers, plus P1, P10, P11, V21, V6, V31, H2, H3 to make them behave as S-curves | One S-curve generator per goal with its own value, rate and acceleration bounds |
| → change of the lift vector and yaw force | Wanted acceleration exists; yaw has no counterpart | Wanted change = wanted acceleration − measured acceleration, three parts; plus wanted yaw acceleration − measured |
| → delta on each control | Absolute positions: trim + gain × angle error + feed-forwards + integrators | Delta = effect matrix inverted × wanted change, all four together |
| corrected by telemetry | Angle and rate feedback; slow trims on acceleration error | The measured acceleration is the feedback, every step |
| protections as inputs | They enter as a vertical demand, and also flip 15 other rules | They enter only as a demand or a bound on the wanted change |

**Is this a known family? Yes.** It is incremental, sensor-based control. The best-known form is
incremental nonlinear dynamic inversion: each step, new control = present control + (wanted
acceleration − measured acceleration) ÷ control effectiveness. The lift-vector step is the same
method one level out, as flown on multirotors: change of thrust vector = mass × (wanted − measured
acceleration). The user's second message adds what the method calls the control effectiveness
matrix with its off-diagonal cells filled in, so that a collective delta arrives with its pedal and
stick deltas as one solution.

**Where it differs from the textbook, and where the user's caution is right:**

| Textbook assumes | Here |
|---|---|
| Angular acceleration measured or cleanly derived | Body rates are exported raw and are very clean (below). **Measured** |
| Fast loop, 100 Hz or more, fast actuators | Law at 30 Hz, 27 to 28 Hz achieved. Command to cockpit control 0.08 to 0.11 s. **Measured** |
| Acceleration signal and control position filtered alike | Linear acceleration today passes three averaging windows (about 0.2 s, inferred); rates pass none. Must be made equal |
| The control's effect dominates over one step | Holds for pitch to 250 km/h, fails at 300 (below). **Measured** |
| Reaction only | The user asks for anticipation through the matrix. That is the standard off-diagonal use. What it cannot anticipate is listed below |

### The effect matrix from the reference flights

Change of acceleration within 0.18 s of a control change, per 1.0 of control (cockpit units, full
travel is 2.0), all hand-flown data with bank under 45° pooled by speed. Pitch + = nose up, roll + =
right, yaw + = right; pedal + = left. R² is how much of the change the four controls explain.

| Speed | Response | Stick aft | Stick right | Collective up | Pedal left | R² |
|---|---|---|---|---|---|---|
| 50 | pitch °/s² | **+68** | −3 | +8 | +1 | 0.87 |
| | roll °/s² | −19 | **+147** | +3 | +32 | 0.46 |
| | yaw °/s² | +3 | +7 | −13 | **−43** | 0.40 |
| | lift g | +0.11 | 0.00 | **+0.52** | +0.18 | 0.52 |
| 100 | pitch | **+68** | −5 | +13 | +2 | 0.79 |
| | roll | −11 | **+159** | +16 | +43 | 0.48 |
| | yaw | +3 | +8 | −7 | **−28** | 0.20 |
| | lift | +0.14 | −0.02 | **+0.51** | +0.23 | 0.43 |
| 150 | pitch | **+67** | −6 | +6 | −3 | 0.81 |
| | roll | −13 | **+160** | +2 | +49 | 0.45 |
| | yaw | +2 | +10 | −7 | **−23** | 0.17 |
| | lift | +0.20 | +0.05 | **+0.60** | +0.34 | 0.48 |
| 200 | pitch | **+62** | −4 | +8 | +3 | 0.78 |
| | roll | −33 | **+134** | 0 | +43 | 0.44 |
| | yaw | +6 | +10 | −5 | **−14** | 0.16 |
| | lift | +0.25 | +0.08 | **+0.55** | +0.23 | 0.43 |
| 250 | pitch | **+63** | −7 | +6 | +1 | 0.75 |
| | roll | −26 | **+155** | −1 | +37 | 0.52 |
| | yaw | +4 | +3 | −3 | **−18** | 0.08 |
| | lift | +0.29 | +0.11 | **+0.50** | +0.25 | 0.41 |
| 300 | all | | | | | 0.01 to 0.04: **not usable** |

**Corrected 2026-12-04 (architect pass, `plan.md` section 6):** the 300 row is wrong. Those flights have a median IAS of
273 to 276 km/h, and three of the four files fit as well as 250 (R² 0.65 to 0.73, stick 57 to 65). The pooled 0.01 came
from a handful of samples above 1000 °/s² in one file. Statements below that the one-step effect "fails at 300" are
superseded by this; the original row stays as the record.

Each cell, with its time shape (shapes from `reference-flight-2026-12-03.md`):

| Cell | Status | Size | Time shape | Fixed sign? |
|---|---|---|---|---|
| Stick aft → pitch | measured | 62 to 68, flat from 50 to 250 | At once. Then nose-up **diverges** at 250 and above; nose-down settles | Yes |
| Stick right → roll | measured | 134 to 160, flat | At once, steady after about 1 s | Yes |
| Collective → lift | measured | 0.50 to 0.60 g, flat | At once | Yes |
| Pedal → yaw | measured | −43 at 50 falling to −14 to −18 at 200 and above | At once; steady rate falls further (43 °/s at 50, 7 to 10 at 300) | Yes |
| Collective → yaw | measured sign, size weak | −13 at 50 to −3 at 250. Balancing pedal 0.2 to 0.3 right per 1.0 raised | At once, and stays | Yes |
| Pedal → roll | measured at first, then reverses | +32 to +49: left pedal rolls right | At once; **reversed by 2 to 3 s** at most speeds | **No**, over time |
| Stick aft → roll | measured sign | −11 to −33: aft stick rolls left (right at 50, high angle of attack) | At once | Yes from 100 |
| Stick aft → lift | measured | +0.11 at 50 rising to +0.29 at 250 | Builds over 1 to 2 s to 0.5 to 3.3 g per 1.0 | Yes |
| Collective up → pitch | weak at first, large later | +6 to +13 in the first 0.2 s. Balancing stick 0.09 to 0.19 at once; 0.09 to 0.29 at 1.5 s | A kick, then from about 3 s a divergence at 250 (to 23 °/s, hands still) | Raise: yes |
| Collective down → pitch | weak | Steps disagree in sign | From level at 150 and above: nose **up** for 2 to 3 s, then back. From a steep climb: none | **No** |
| Collective → roll | weak | −1 to +16 at once | Nothing at first, then left, −12 to −13 °/s per 1.0 after 3 s | Late sign: yes |
| Stick right → pitch | weak | −3 to −7: right drops the nose | Within 1 to 2 s, 3 to 14 °/s per 1.0 | Yes, small |
| Stick → yaw, pedal → pitch | weak | under 10 | | Not established |
| Pedal → lift | weak, likely an artefact | +0.18 to +0.34 | The pilot moves pedal with collective; the fit cannot separate them | Unknown |
| Everything under 50, above 280, in banks over 45°, sinking nose-low at 250 | **unmeasured** | | | |

Two things the table says by itself:

- **The four main cells do not need a speed schedule**, except pedal → yaw. Stick, roll stick and
  collective have the same first effect from 50 to 250 km/h. What changes with speed is what the
  airframe then does with it.
- **Balancing pedal for a collective change is 0.2 to 0.3 per 1.0.** Today's Y6 uses 0.35 and 0.6 in
  its own units. The two are not the same quantity (Y6 was fitted to the pilot's lasting trim), so
  this is a difference to look at, not a finding that Y6 is wrong.

### What the physics gives, and what only a flight gives

| Effect | Physics gives | A flight has to give |
|---|---|---|
| Collective → torque → yaw | Sign, and that it grows with blade angle and power, at once | Size by speed (measured: 0.2 to 0.3 pedal per 1.0) |
| Collective → lift length | Sign, at once | Size (measured: 0.5 to 0.6 g per 1.0); the ceiling from power and RPM |
| Cyclic → disc tilt → pitch and roll | Sign, at once | Size (measured, flat with speed) |
| Rotor as a gyroscope: pitch and roll mix | That aft stick brings some roll | Which way and how much (measured: left, 0.08 to 0.2 of roll stick to cancel) |
| Tail rotor above the centre of gravity: pedal → roll | First sign | The reversal after 2 to 3 s comes from sideslip, a state, not from the pedal |
| Collective at speed → nose | That the disc blows back and the nose rises with a raise | That a lowering from level also lifts the nose for 2 to 3 s, and from a climb does not. And the size of the divergence |
| Nose-up at 250 and above | That a rotor is unstable in angle of attack at speed | How fast: about 2 s to multiply by 2.7 at 250, about 0.8 s at 300 (inferred from two held steps) |
| Retreating blade, vortex ring, RPM droop | That they exist and roughly where | The numbers; none is visible in the trace today |

### Which rules the matrix would replace, and where anticipation runs out

| Would be absorbed into the matrix | Why |
|---|---|
| Y6 collective → pedal | The collective → yaw cell |
| P19 raise counter, V47 raise lag | The collective → pitch cell; with all deltas solved together nothing has to be delayed so that another leads |
| P22 slowing takes collective off | The stick → lift cell |
| Y10 turn-entry pedal, part of Y3 | Roll and yaw cells |

| Anticipation cannot cover | Why | What covers it |
|---|---|---|
| The developed pitch-up at speed | It grows from the aircraft's state after the control has stopped moving | Measured nose acceleration, each step; a bound on nose-up rate as a limit |
| Collective lowering → nose | No fixed sign (P20 exists because of this) | Feedback only |
| Pedal → roll after 2 s | Reverses with sideslip | Feedback only |
| Y7 slowing → pedal, Y5 | Speed is a state, not a control | Feedback, or a separate trim-by-speed table |
| Engine spool, RPM droop | Seconds long, depend on history | Limits as inputs (section 5) |
| A control on its stop | The solved delta cannot be applied | Priority among the wanted changes |

### What it needs

| Need | Have | Status |
|---|---|---|
| Effectiveness, sign and size | The table above | Main cells measured 50 to 250. Not under 50, not above 280, not in the sortie 15 condition |
| Body rates | `LoGetAngularVelocity`, raw. Noise in quiet flight 0.06 / 0.13 / 0.06 °/s (pitch, roll, yaw) | measured |
| Angular acceleration | One-step difference of the rates: noise 0.3 / 1.0 / 0.45 °/s². A 0.05 stick delta is 3 °/s² in pitch | measured; quiet segments only, so vibration at speed is undercounted |
| Linear acceleration | Raw velocity difference: 0.19 m/s² noise. `LoGetAccelerationUnits`: 0.016 g, trace only today | measured. The user rejected "felt load" as a loop input on 2026-11-20; the velocity difference is clean enough without it |
| Control positions actually reached | Cockpit arguments, read each frame | have |
| Delay, command → cockpit control | 2 to 3 samples, 0.08 to 0.11 s (sortie 15, best-fit lag) | measured; includes one law step |
| Delay, cockpit control → acceleration | At most 2 samples, 0.07 s | measured as an upper bound only: the pilot's inputs take 0.45 s to go in |
| Law rate | 30 Hz set, 27 to 28 Hz achieved | measured |
| Game frame rate | Not in the trace | unknown from logs |
| Behaviour at a stop | Read the position reached; the part not obtained is known at once | by design, not built |

Delay against the unstable nose: about 0.15 to 0.2 s of loop delay against a divergence that takes
2 s at 250 and 0.8 s at 300. Workable at 250, thin at 300 (inferred). It agrees with the user's own
cap of 280.

### What it does not remove

- **The couplings.** They are still there; the matrix anticipates the ones with a fixed sign and
  feedback catches the rest one step late.
- **The power limit.** Level flight at 280 to 290 takes 0.9 to 1.0 of collective and leaves nothing.
- **Rotor RPM droop and engine spool.** In sortie 15 the collective went 1.0 → 0.33 → 1.0 between
  the stop and the RPM ease (measured, t = 187 to 193).
- **Vortex ring and retreating blade.** Limits on the wanted change, as now.
- **The unstable nose-up at 250 and above.** Forward stick has about half the steady effect of aft
  stick there (26 to 29 against 57 to 66 °/s per 1.0).
- **Stick authority in the sortie 15 condition. Unknown.** Replaying the flown trajectory through a
  pitch loop with gains tied to the measured effectiveness: the stick crosses zero at the same
  moment as it did (179.16 against 179.19 s) and reaches its stop 0.6 to 0.9 s sooner, at nose +1°
  to +8° in place of +17°, with the nose still rising 18 °/s and the collective at 0.96 to 1.0
  (measured replay, timing only: the aircraft would not have flown the same path). So a stronger or
  incremental stick alone is **not shown** to hold a full raise at 244 km/h. What all three logged
  recoveries had in common was the collective coming down.

That last point is where "one law" earns its keep or does not: the wanted lift and the wanted nose
moment have to be solved together, with the nose first when both cannot be had.

## 5. A first sort (first sort only, to be argued)

| Becomes | Rules | Count |
|---|---|---|
| **Stays a rule: a limit the law is given** (a number and a direction, nothing else) | V24, V8, V43, V44, V45, P16, H17, V33, V16, V26, O1, Y8, Y9, Y11, Y13, plus the 280 km/h cap not yet built | 15 |
| **Stays a rule: lifecycle** | H4 to H7, O2 to O12, V17, V20, Y12 | 18 |
| **Becomes an input to the required change** (a height or climb rate the S-curve must respect) | V1, V2, V3, V7, V9, V11, V12, V23, V5, V6, V10 | 11 |
| **Becomes the S-curve generator's own parameters** | H1, H2, H3, H9, H10, H11, P2, P10, P11, P12, V31, H13, Y1, Y4 | 14 |
| **Becomes priority at a stop** (who gets the control when not all can) | H15, H12, P3 to P8, V18, V19, V27, V48, V39, H16 | 14 |
| **Absorbed by the effect matrix** | Y6, P19, V47, P22, Y10, Y3 | 6 |
| **Should disappear if the structure removes its cause** (each needs a test that says so) | all 25 of class e, plus V32, V37, V38, V41, V4, V34, P14, Y5, Y7, V42, P20 | 36 |

Open in that sort, on purpose:

- **The break (V4, V32, V37, V38, V41).** The user's simple break is "a level turn with 40° bank and
  acceleration to 200 km/h; bank gives first". If that is all a break is, five rules go. The other
  agent's work on `plans/flight-lift-vector/plan.md` decides it.
- **P14, Y5, Y7.** Whether a delta law holds speed and heading without a separate slow integral is
  a thing to prove, not to assume.
- **Hover.** Twelve rules hang on the 25 to 80 km/h blend. Nothing in the logs read here covers under 50.

## 6. What must be measured or proven first

| Question | Answer from existing logs | Status |
|---|---|---|
| Are the rate signals clean enough? | Yes in quiet flight: section 4 | measured |
| Is the main effectiveness known? | Yes, 50 to 250 km/h, and it is flat with speed | measured |
| Is the delay small enough? | About 0.15 to 0.2 s in all against 2 s at 250 | measured parts, inferred sum |
| Does the control's effect dominate one step? | Pitch: yes to 250 (R² 0.75 to 0.87). Roll, yaw, lift: about half the change in 0.18 s is the airframe's own. 300: no | measured |
| Would stronger stick have held sortie 15? | Not shown: section 4 | measured replay, outcome unknown |
| Cross cells of the matrix | Signs for seven cells; two cells with no fixed sign | measured, section 4 |

Not answerable from logs:

| Gap | What would close it |
|---|---|
| Effectiveness and noise under 50 km/h | A hover and slow-flight reference flight, same recipe |
| The matrix while sinking nose-low at 250 | The flight the diagnosis already asked for: collective steps of 0.3 at 250 and 270 to 280, level and sinking, stick held and stick countering |
| Delay from a written command to the cockpit control, cleanly | A step written by the law (the calibration aid exists for the collective) |
| Game frame rate during mode 1 | One trace field |
| Whether a matrix fitted on pooled data holds one step ahead on a flight it was not fitted on | Off-line: fit on four speeds, test on the fifth. Cheap, not done here |
| Vibration at speed in the rate signal | The same noise measure without the "quiet" filter |
| Rotor RPM calibration | Marked "unconfirmed, owed by the next flight" in the code |
| Blade stall, anything the game shows | Listed in the diagnosis, section 6 |

A limit on off-line proof: an earlier fitted pitch model did not carry from one window to another
(R² 0.4 to 0.6, diagnosis). The incremental fit here does (0.75 to 0.87) because it asks only about
one step. So the logs can check **one step ahead** (does the solved delta produce the wanted
change?). They cannot simulate ten seconds of a new law. The toy plant has no angle-of-attack
divergence and the user has said it stays simple.

## 7. Ways to get there

| | A. One piece at a time, in place | B. A second law beside the first | C. Tidy first, same control form |
|---|---|---|---|
| What | Replace one axis or rule group inside `law_update`, behind a profile switch, the rest flying as now. Likely order: roll, pedals with the collective → yaw cell, pitch, collective last | New law in its own file, sharing the estimator, goals, limits table, terrain helpers and output stage. Selected in the profile, as `velocity_source` is | Keep positions and gains. Merge the four "out of power" into one, make protection one input, replace the shapers and their eight helpers by one S-curve generator |
| Costs | Many small stages, each with its own card. Every stage must keep the 60-odd gates of the untouched part consistent | One large first build before anything flies. Two laws to keep passing for a while | Smallest. No new measurement needed |
| Risk to flights already passed | **Highest per stage.** Mixed forms meet inside one function: P19 and a new pitch loop would both answer a raise. `law_update` is at 162 of 200 Lua locals | **None while switched off.** All of it when switched on, at once | Every flown behaviour is touched, for no change in kind |
| Removes the interaction problem | Only at the end | From its first flight, for what it covers | Partly: the switches of section 3, not the positions-and-patches form |
| Off-line proof | Bit-for-bit digest with the switch off (existing practice). One-step check of the replaced axis on the logs | One-step check of all four deltas on every reference flight and sortie. Whole-sortie replay of what it would have asked, beside what was asked | Digest tests; toy plant |
| First flight | Roll axis in ordinary turns | Level flight, then one goal at a time, the first law one switch away | The existing cards |

A leaning, marked as such and not a recommendation the brief asked for: **B, brought up in A's
order.** The trouble is in how the rules meet inside one function, and A keeps that function for
the whole journey. C is useful only as B's first chapter (the limits table and the single
"protection demand" are needed by B anyway). What would change this: if the 250 km/h collective-step
flight shows the stick cannot hold a raise even when prompt, the first job is the priority between
lift and nose, and that can be built in the present law first.

## 8. Questions for the user

About the aircraft and the flying.

1. **When you raise the collective at 250 km/h, do you push the stick because you know the nose
   will come up, or because you see it start?** The reference flights show your stick moving 0.5 to
   1 s before the collective, once. If it is knowledge, what tells you how much?
2. **You wrote that the balancing corrections "come straight from physics". For lowering the
   collective at speed your own flights show the nose going up from level flight and not from a
   climb.** When you lower it, what do you do with the stick, and do you wait to see which way the
   nose goes?
3. **When you cannot have everything, what do you give up, in order?** Full collective and still
   sinking; stick near its stop and the nose still moving; pedal on its stop. For the break you
   said bank gives first. Is that the order everywhere: bank, then speed, then height? And does the
   nose always come before the climb?
4. **What tells you, at 250 and above, that it is about to get away from you?** Nose rate, G in the
   seat, the stick's position, a vibration, a sound? Whatever it is becomes a limit the law is
   given.
5. **How long does an ordinary change take when you fly it without hurry?** 150 to 250 km/h; a 90°
   turn at 200; up 100 m. And is it the same shape each time: ease in, steady, ease out?
6. **A turn, a climb and an acceleration asked together: do you start all three at once, or one
   after another?** And at 250, where the power is nearly used?
7. **Below 50 km/h, is it the same flying with smaller numbers, or a different way of flying?**
   Pedal turns, drift, the collective working against the pedals. All the reference flights start
   at 50.
8. **Is there anything Petrovich does in ordinary flight now that feels right and that you would
   not want to lose?**
