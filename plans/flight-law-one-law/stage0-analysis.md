# BL-B154 Stage 0: what the measuring flight says (2026-12-04)

DCS World video game add-on; the simulated Mi-24P. Analysis only, no law code changed. Flight:
`docs/acceptance/2026-12-04-bl-b154-stage0-debug-flight.md` (today's law flying, steps and holds through the debug
API). Trace: `docs/acceptance/logs-2026-12-04/bl-b154-stage0-debug-trace.jsonl` in the repo root (51,885 steps,
0 to 1972 s). Signs as logged: stick + = aft, roll + = right, pedals + = right, collective + = down; "lift" below is
the collective turned round (+ = up, −1 to +1).

Every number is marked **measured** (this flight), **plan** (`plan.md`) or **first cut**.

## Verdict

**Go to build Stage 1. Not yet go to fly it: one short flight is still owed.**

*(Later the same day: that flight was flown. The complete verdict is in "Flight 2" at the end of this file:
**Stage 0 is a go on every criterion.** The table and diagram below are the verdict as it stood after flight 1.)*

| Go criterion (plan, section 7) | Result | Verdict |
|---|---|---|
| Written-step effect within 0.7 to 1.5 of the matrix, at 1 g | Stick 0.78 to 1.09, roll stick 0.83 to 1.00, collective 1.11 to 1.48 (three methods, table 1). **Pedals 1.3 to 2.4** | **In** for the three controls the law solves at speed. **Out** for pedals, which the law does not solve on yaw acceleration before Stage 7 |
| The same at 1.4 g | **Not flown.** Today's law upset in the 45° turn itself | **Open** |
| Total delay under 0.2 s | 0.12 to 0.15 s to half effect (fit); 0.12 to 0.19 s by the tool's rule. Longest: stick at 250 km/h, 0.19 s | **In**, thin for the stick at 250 km/h |
| Frame rate known | Law step 38 to 39 ms (26.3 steps per second, not the 30 set). Frame 6 to 7 ms (about 147 frames per second, 6 frames per law step) | **Known** |

```mermaid
flowchart LR
  A["1 g: stick, roll, lift in the window<br/>delay 0.12 to 0.19 s<br/>26 steps/s"] --> B["Build Stage 1 on the bench: go"]
  C["1.4 g half: not flown"] --> D["Short flight 2, about 500 m AGL"]
  E["Pedal effect 2 x the plan"] --> F["No effect before Stage 7<br/>correct the table"]
  D --> G["Fly Stage 1's card"]
  B --> G
```

Why the go can be split this way. Stage 1's bench work (the law, toy test (o), the U71 hand-back) flies nothing.
Stage 1's card is level holds and a 20° bank: 1.00 to 1.06 g, where the load term changes the stick's cell by 3 %.
So nothing in Stage 1's card rests on the 1.4 g half. But the plan lists the 1.4 g steps as blocking Stage 1, and
this flight's only evidence about load points the wrong way for the stick (item 1c). So the half stays open and is
flown before Stage 1's card, not waved through. **This is a decision for the user (U72 at the end).**

Three findings that change what the plan assumes:

1. **The pitch-up is tied to high collective, not only to 250 km/h and above.** It happened three times at 200 to
   275 km/h with the collective at 0.88 to 1.00. Each time 0.6 /s of forward stick did not stop it (item 5).
2. **The pedal's effect is about twice the plan's table**, and so is the collective's torque (item 1).
3. **Steady rotor RPM depends on where the collective stands, steeply above about 0.7.** In a full-collective climb at
   200 to 250 km/h the rotor already sits at 89.2 to 89.5 %, 1.2 to 1.5 % above the line's zero (item 4).

## 1. Written steps (b): effect, delay, frame rate

Block B: ±0.05 for 1 s on each control, at 150 km/h (124 to 161 s) and 250 km/h (236 to 272 s), 700 m AGL, 1.00 g,
today's law flying underneath.

**Table 1: effect per 1.0 of control, against the plan's matrix.** Three ways of reading the same pulses:
(A) the replay tool's rule (`replay_one_law.py`: mean over 0.15 to 0.45 s against the cockpit's own change);
(B) the plan's own matrix pipeline (`phys.py`: change over 5 steps, no damping term) on the whole block;
(C) a fit over each whole pulse. All **measured**; matrix values **plan** (1.7, amendment 1).

| Control | Speed | Matrix | A: tool, two steps | B: plan pipeline | C: pulse fit, two steps | Ratio to matrix (A / B / C) | In 0.7 to 1.5? |
|---|---|---|---|---|---|---|---|
| Stick, °/s² | 150 km/h | 60.1 to 60.8 | 50.5, 51.3 | 53.8 | 61.6, 66.3 | 0.84 / 0.90 / 1.02 to 1.09 | yes |
| Stick, °/s² | 250 km/h | 54.2 to 54.8 | 42.4, 48.6 | 48.0 | 58.3, 59.1 | 0.78 to 0.89 / 0.89 / 1.08 | yes |
| Roll stick, °/s² | 150 km/h | 150 to 151 | 137.4, 127.4 | 150.9 | 130.5, 141.1 | 0.84 to 0.92 / 1.00 / 0.87 to 0.93 | yes |
| Roll stick, °/s² | 250 km/h | 147 to 151 | 134.0, 125.3 | 147.9 | 121.6, 137.0 | 0.83 to 0.91 / 0.99 / 0.83 to 0.91 | yes |
| Collective, m/s² | 150 km/h | 5.5 | 6.4, 6.2 | 6.2 | 6.7, 6.8 | 1.13 to 1.17 / 1.13 / 1.22 to 1.24 | yes |
| Collective, m/s² | 250 km/h | 5.5 | 7.5, 6.1 | 7.0 | 6.5, 8.1 | 1.11 to 1.36 / 1.27 / 1.18 to 1.48 | yes, at the top |
| Pedals, °/s² | 150 km/h | 27 | 55.2, 52.6 | 52.6 | 50.0, 50.1 | 1.95 to 2.05 / 1.95 / 1.85 | **no** |
| Pedals, °/s² | 250 km/h | 21 | 45.8, 50.1 | 41.7 | 28.6, 26.4 | 2.18 to 2.38 / 1.99 / 1.26 to 1.36 | **no** (A, B) |

What follows from table 1:

- **The "law-flown gap" is settled.** The plan asked why law-flown sorties gave 46 to 57 against 65 (1.7, 1.10).
  Small written stick steps give 0.89 to 0.90 of the matrix by the plan's own pipeline. So the matrix is about 10 %
  strong for the stick on written movements. Inside the window, not at its edge.
- **The stick-position term stays out.** The stick stood at +0.16 at 150 km/h and −0.02 at 250 km/h. The plan's
  +30 per 1.0 of stick position (**plan**, 1.0, "unexplained") would make the two ratios differ by about 8 %. They
  are 0.90 and 0.89. Not seen.
- **Pedals: about twice the table.** Same sign as the plan. The pedal moves 1.0 in the cockpit per 1.0 written
  (gain 0.97 to 0.98, **measured**), so this is the aircraft's response, not a scaling of the write.
- **Other cells (B, measured, per 1.0):** stick to roll −17 and −20 °/s² (**plan** −20); pedal right to roll −40
  and −33 °/s² (**plan** 45 the other way: agrees); collective up to yaw −15 °/s² at both speeds (**plan** −8 to −5:
  again about twice); collective up to nose +3.9 and +3.3 °/s² in the first 0.18 s (**plan** 0 in the solve: small).
- **The pedal-per-collective ratio the law does use holds at 150 km/h and not at 250 km/h.** Torque over pedal
  effect is 0.29 at 150 km/h (**plan** `rho_d` 0.28) and 0.37 at 250 km/h (**plan** 0.23).

**Table 2: delay.** The written step shows in the cockpit as a smooth lag, with no dead time beyond one law step.
All **measured**.

| Control | Written to cockpit: lag time constant | Cockpit to acceleration | Total to half effect (fit) | Total by the tool's rule |
|---|---|---|---|---|
| Stick | 0.08 to 0.09 s | 0.055 to 0.065 s | 0.12 to 0.13 s | 0.15 s (150 km/h), 0.19 s (250 km/h) |
| Roll stick | 0.08 s | 0.06 to 0.095 s | 0.12 to 0.15 s | 0.12 to 0.16 s |
| Collective | 0.11 s | 0.045 to 0.065 s | 0.12 to 0.14 s | 0.12 to 0.16 s |
| Pedals | 0.21 to 0.22 s | not resolved (poor fit) | about 0.16 s | 0.08 to 0.12 s |

- The tool's rule works on the boxed acceleration (itself about 0.05 s late) and has a resolution of one step
  (0.038 s). The debug API's step shows in the trace (`dbg_off`) one row before the written command changes; that
  row is taken out here. Counted from the `dbg_off` row the same rule reads 0.15 to 0.23 s, which is 0.038 s long.
  The replay tool itself was not run: it reads the step aid's fields (`sa_axis`, `sa_off`), and this flight's steps
  came through the debug API. Its rule was copied into the analysis script.
- The pedal's lag of 0.21 to 0.22 s agrees with the plan's 0.25 s (**plan**, M0-B).

**Table 3: timing.** All **measured**, whole flight.

| Quantity | Value | The plan assumed |
|---|---|---|
| Law step | median 39 ms, 95th percentile 40 ms; 26.3 steps per second | 30 set, 27 to 28 achieved |
| Law steps over 100 ms | 0.013 % of steps; longest 202 ms | not known |
| Frame time | median 7 ms, 95th percentile 8 ms, longest 194 ms | not known |
| Frames per law step | 6 (mean 5.5); frame rate median 147 per second, 5th percentile 125 per second | not known |

So the angular rows *could* run every frame (the plan's fallback if the delay were over 0.2 s). It is not needed.

**Lag alignment (plan: 2 / 1 / 0 steps for stick / lift / roll, yaw).** With the aircraft's own damping in the fit
the best lag is **2 steps for the stick** (confirmed), **1 step for lift** (confirmed), **2 to 3 steps for the roll
stick** (**plan** 0: not confirmed). Without a damping term every control fits best at 0 steps, which is how the
plan's scan gave 0 for roll. Roll has strong damping (−2.2 to −3.3 per second, **measured**), so the two readings
differ most there.

**1c. What the missing 1.4 g half leaves open.** The plan sizes the cyclic cells by load (stick 44 to 89 °/s² from
0.5 to 2 g) and says: if written movements do not show it, `b_p` and `b_r` go to zero. No written step was flown
above 1.03 g. As a stand-in, the plan's pipeline was run on everything today's law flew in this flight, by load
(120 km/h and above, angle of attack within ±15°):

| Load | Stick, °/s² per 1.0 (measured) | Matrix (plan) | Ratio | Roll stick, °/s² (measured) | Matrix (plan) | Ratio |
|---|---|---|---|---|---|---|
| 0.95 to 1.05 g | 57.0 | 57.5 | 0.99 | 147 | 152 | 0.97 |
| 1.05 to 1.20 g | 67.4 | 61.4 | 1.10 | 206 | 163 | 1.26 |
| 1.20 to 1.40 g | 46.3 | 65.1 | 0.71 | 241 | 179 | 1.35 |
| 1.40 to 2.00 g | 23.1 | 71.6 | **0.32** | 234 | 197 | 1.18 |

- Roll: the load term shows (+155 per g against the plan's +92).
- Stick: it does **not** show: −23 ± 23 per g against the plan's +30 (bootstrap over 29 one-minute blocks).
- **This is weak evidence and it is contaminated.** Nearly all of this flight's time above 1.2 g is hand-back
  jolts and the pitch-ups, where the airframe's own nose-up grows while the stick goes forward. That makes the
  stick look weak. It cannot stand in for clean steps in a steady turn. But it is the only evidence here, and it
  does not support giving the 1.4 g half a pass.

## 2. Collective raises of 0.3 at 250 and 275 km/h (a)

Raise over 0.25 s, held 3.3 s, 700 m AGL, level. All **measured**.

| Run | Lift | Stick | Nose acceleration, peak | Pitch rate after 1 / 2 / 3 s | Nose after 3 s | What it did |
|---|---|---|---|---|---|---|
| 250 km/h, stick held (510.8 s) | 0.25 to 0.55 | held | +3.3 °/s² at 0.73 s (11 °/s² per 1.0) | +1.6 / +2.8 / +3.6 °/s | +7.1° | Kept rising slowly: pitch rate doubling in 2.7 s |
| 250 km/h, law countering (587.9 s) | 0.38 to 0.68 | 0.12 forward (0.41 per 1.0) | +4.2 °/s² at 0.65 s | +2.0 / −0.3 / −1.9 °/s | +0.9° | Held: the nose moved 2.1° and came back in 3.2 s |
| 275 km/h, stick held (653.8 s) | 0.62 to 0.92 | held | +6.9 °/s² at 0.62 s (23 °/s² per 1.0) | +4.1 / +7.3 / +15.9 °/s | +17.8° | **Diverged** |

**The divergence at 275 km/h, in numbers (measured).** Pitch rate 2.5 °/s at 0.72 s after the raise began, 5 °/s at
1.25 s, 10 °/s at 2.52 s, 20 °/s at 3.22 s, 40 °/s at 3.96 s. From 2.1 s on it doubles every **0.72 s** (growth by
a factor e in 1.04 s). Peak **+47 °/s**, nose +67°, load 2.16 g, angle of attack −7° to +50°. After the hold
today's law went to the forward stop: pitch rate −48 °/s, nose −51°, 274 to 144 km/h, rotor 83.0 to 105.5 %.

Against what the plan assumes:

| The plan says | Measured | Reading |
|---|---|---|
| Raise, stick held: nose up 0.3 to 0.5 s after the collective, peak +5 to +11 °/s² (1.7a) | Onset 0.3 to 0.4 s, peak at 0.6 to 0.7 s; +3.3 °/s² at 250 km/h and +6.9 °/s² at 275 km/h for a raise of 0.3 | Timing agrees; `tau_c` 0.25 s stands. At 275 km/h with the collective at 0.92 the size is twice that at 250 km/h |
| Forward stick 0.29 per 1.0 of raise at 250 km/h (`rho_s`) | Today's law held it with 0.41 per 1.0 (it started 0.4 s late and also had to stop the rate) | Right size at 250 km/h |
| No `rho_s` above 250 km/h (table ends at 250) | The peak at 275 km/h is worth 0.31 to 0.43 of stick per 1.0 | The expectation needs a 275 km/h point, about 0.35 to 0.4 (**first cut**) |
| Growth time about 0.65 s at 240 km/h and 0.96 collective, inferred (1.10); the toy holds 0.4 s | Growth by e in 1.04 s, doubling 0.72 s, at 275 to 255 km/h and 0.92 collective, level | **Milder than the toy's case.** The first 2 s are slow: an early stick has time |
| "Does a prompt stick hold a raise?" | At 250 km/h: yes. **At 275 km/h: not flown with the stick countering** | Open; flight 2 |
| Raises while sinking (the sortie 15 case) | **Not flown** | Open; flight 2 |

## 3. Lowerings of 0.3 and 0.6, stick held (d)

Lowering over 0.25 s, held 3.3 s, stick, roll stick and pedals held. All **measured**. "Per 1.0" is in the plan's
sense: positive when a raise would lift the nose (so a lowering that drops the nose reads positive).

| Run | AGL | Climb before | Angle of attack before, and after 3 s | Nose acceleration, peak | Mean 0.4 to 1.4 s, per 1.0 | Pitch rate after 1 / 2 / 3 s | Nose after 3 s |
|---|---|---|---|---|---|---|---|
| 150 km/h level −0.3 (1246 s) | 689 m | 0 m/s | 0° to +2.8° | −0.7 °/s² at 0.81 s | +1.6 °/s² | −0.3 / −0.7 / −1.2 °/s | −1.5° |
| 150 km/h level −0.3 (1309 s) | 684 m | +0.3 m/s | −1.4° to +2.5° | −0.7 °/s² at 0.69 s | +1.3 °/s² | −0.2 / −0.3 / −0.3 °/s | −0.5° |
| 150 km/h level −0.6 (1266 s) | 698 m | −0.2 m/s | −0.6° to +9.0° | +2.1 °/s² at 0.38 s | −0.4 °/s² | +0.7 / 0.0 / −1.0 °/s | +0.7° |
| 150 km/h level −0.6 (1348 s) | 684 m | +0.1 m/s | −1.0° to +7.7° | +1.8 °/s² at 0.38 s | −0.1 °/s² | +0.5 / −0.1 / −0.9 °/s | +0.1° |
| 200 km/h level −0.3 (821 s) | 700 m | 0 m/s | −2.1° to +1.1° | +1.4 °/s² at 0.37 s | −0.3 °/s² | +0.5 / −0.2 / −0.9 °/s | −0.2° |
| 200 km/h level −0.6 (840 s) | 704 m | −0.1 m/s | −2.4° to +7.9° | +4.5 °/s² at 0.44 s | −3.2 °/s² | +2.3 / +1.8 / −0.1 °/s | +4.7° |
| 250 km/h level −0.3 (472 s) | 701 m | −0.7 m/s | −4.4° to −2.9° | +1.3 °/s² at 0.31 s | +1.3 °/s² | +0.2 / −0.9 / −1.9 °/s | −1.7° |
| 250 km/h level −0.6 (1832 s) | 493 m | −0.9 m/s | −4.7° to +4.5° | +6.0 °/s² at 0.45 s | −3.3 °/s² | +3.1 / +1.8 / +0.2 °/s | +5.1° |
| 150 km/h climb −0.3 (1393 s) | 727 m | +8.9 m/s | −10.9° to −13.7° | −2.9 °/s² at 0.69 s | +7.5 °/s² | −2.1 / −3.7 / −4.5 °/s | −9.5° |
| 200 km/h climb −0.3 (1689 s) | 541 m | +7.0 m/s | −11.2° to −10.8° | −3.4 °/s² at 0.70 s | +9.5 °/s² | −1.0 / −2.3 / −2.3 °/s | −2.4° |
| 200 km/h climb −0.6 (1744 s) | 526 m | +7.4 m/s | −11.0° to −11.3° | −4.1 °/s² at 0.77 s | +5.3 °/s² | −1.0 / −2.9 / −3.4 °/s | −9.1° |
| 250 km/h climb −0.3 (1870 s) | 517 m | +5.0 m/s | −11.4° to −10.7° | −1.9 °/s² mean | +7.3 °/s² | +0.1 / −0.7 / −0.7 °/s | −4.1° |
| 250 km/h climb −0.6 (1926 s) | 529 m | +4.6 m/s | −11.1° to −10.9° | −4.7 °/s² at 0.71 s | +6.0 °/s² | −1.5 / −3.5 / −3.5 °/s | −7.6° |
| *150 km/h climb −0.6 (1433 s), 1022 m: does not count* | | +8.2 m/s | −10.1° to −9.7° | −4.3 °/s² at 0.85 s | +6.2 °/s² | −2.5 / −5.6 / −6.8 °/s | −11.0° |

The run that does not count shows the same as the five that do, so it need not be re-flown.

**The airframe's part.**

- **From level, 0.3: almost nothing.** Peak under 1.5 °/s², nose within −1.7° to −0.2° after 3 s.
- **From level, 0.6: the nose comes up, early, and stops by itself.** Peak +2.0 / +4.5 / +6.0 °/s² at 150 / 200 /
  250 km/h (**plan**: +2.5 / +4.3 / +7.0: agrees). It peaks at 0.4 s (**plan**: 0.5 to 1.5 s later: earlier than
  that). The pitch rate tops out at +0.7 / +2.5 / +3.1 °/s after 1 to 1.5 s and is back near zero after 3 s, while
  the angle of attack has swung +8° to +10°.
- **So the nose-up is not driven by the angle of attack rising.** The plan's candidate was
  `M_air * (alpha_h − alpha_hat)` with about +1 °/s² per degree. With the controls still, the fits give the
  opposite sign: **−0.3 to −1.1 °/s² per degree** in the 0.6 lowerings (R² 0.89 to 0.99), with damping −0.1 to −1.5
  per second. At low collective the airframe is stable in angle of attack. The nose-up comes with the collective
  movement itself and fades as the angle of attack rises.
- **Out of a climb: the nose goes down**, in all five: +5.3 to +9.5 °/s² per 1.0, median +7.3 (**plan**: median
  8.8, hand-flown 2 to 8.5: agrees).

**Does the airframe's part enter the expectation? No.** Not as `M_air * (alpha_h − alpha_hat)`: the sign is
wrong at low collective, and at high collective the same airframe diverges (item 2). One number cannot be both.
The plan's fallback stands: for a large lowering from level the law watches and corrects.

**`d_down` (0.35, plan, first cut): stands.** The expectation's own formula (1.7a), with 0.35 in it, was run for
three of the climb runs:

| Run | Expected stick (plan's formula) | Worth | Measured mean nose acceleration |
|---|---|---|---|
| 150 km/h climb −0.3 | 0.034 aft | +2.0 °/s² | −2.3 °/s² |
| 200 km/h climb −0.3 | 0.040 aft | +2.4 °/s² | −2.6 °/s² |
| 250 km/h climb −0.6 | 0.074 aft | +4.0 °/s² | −3.6 °/s² |

Right sign, within about 20 % in size. What this flight cannot give is a raise at the same climb state to divide
by (the collective was already at 0.76 to 0.99).

**One wrong-signed case, small.** For 0.6 from level at 250 km/h the formula gives 0.027 aft (+1.5 °/s²) while the
airframe is giving +6.0 °/s² nose-up. The measured correction has to take out 7.5 °/s², about 0.14 of stick,
within 0.4 s. `tau_c` and `T_h` cannot be sized separately from this flight; the timing (peaks at 0.4 to 0.8 s)
agrees with them.

**Yaw (measured):** a lowering turns the nose right by +1.0 to +3.9 °/s after 2 s, a raise left by −0.9 to −1.9 °/s.
Sign as the plan has it.

## 4. Rotor RPM (f), (g)

All **measured**. A raise of 0.4 each time. (f): 200 km/h, level, engines at 93 %. (g): after 10 s at lift −0.65,
sinking 11 m/s at 210 km/h, engines at 79 %, rotor at 97.7 %.

| Raise | Lift | Pace | Engines before | Rotor before | Rotor lowest (droop) | Lowest at | Fastest fall | Engines rise at most |
|---|---|---|---|---|---|---|---|---|
| (f) in 4 s | 0.10 to 0.50 | 0.1 /s | 93.1 % | 95.94 % | 95.11 % (−0.83 %) | 5.6 s | −0.25 %/s | +0.8 %/s |
| (f) in 2 s | 0.06 to 0.46 | 0.2 /s | 92.7 % | 96.01 % | 95.14 % (−0.87 %) | 3.8 s | −0.36 %/s | +1.4 %/s |
| (f) in 1 s | 0.08 to 0.49 | 0.4 /s | 93.0 % | 95.97 % | 94.87 % (−1.10 %) | 3.3 s | −0.60 %/s | +2.1 %/s |
| (g) in 4 s | −0.65 to −0.25 | 0.1 /s | 78.8 % | 97.71 % | 96.64 % (−1.06 %) | 6.3 s | −0.35 %/s | +5.0 %/s |
| (g) in 2 s | −0.65 to −0.25 | 0.2 /s | 79.4 % | 97.60 % | 96.74 % (−0.86 %) | 4.3 s | −0.32 %/s | +5.5 %/s |
| (g) in 1 s | −0.65 to −0.25 | 0.4 /s | 79.1 % | 97.65 % | 96.58 % (−1.07 %) | 2.8 s | −0.50 %/s | +6.4 %/s |
| (a) 250 km/h in 0.25 s | 0.25 to 0.55 | 1.2 /s | 94.5 % | 95.42 % | 94.60 % (−0.82 %) | 2.6 s | −0.61 %/s | |
| (a) 250 km/h in 0.25 s | 0.38 to 0.68 | 1.2 /s | 95.4 % | 95.29 % | 93.82 % (−1.47 %) | 3.2 s | −0.82 %/s | |
| (a) 275 km/h in 0.25 s | 0.62 to 0.92 | 1.2 /s | 97.2 % | 94.57 % | 92.58 % (−2.00 %) | 2.9 s | −1.16 %/s | |

**Size against pace: separated.** Four times the pace makes the droop 0.27 % deeper (0.83 to 1.10 %) and the fall
2.4 times faster (−0.25 to −0.60 %/s). The depth follows the size and **where the collective ends up**: 2.1 to
2.7 % per 1.0 ending at 0.5; 4.9 % per 1.0 ending at 0.68; 6.6 % per 1.0 ending at 0.92.

**Steady rotor RPM by collective (level or steady climb, engines up, measured):**

| Lift | 0.03 to 0.11 | 0.25 to 0.37 | 0.61 | 0.81 (150 km/h climb) | 0.83 (200 km/h climb) | 0.90 (250 km/h climb) |
|---|---|---|---|---|---|---|
| Rotor | 95.9 to 96.4 % | 95.3 to 95.4 % | 94.6 % | 94.0 % | 89.5 % | 89.2 % |

So the plan's "+16 % per 1.0" (amendment 2 risk) looks like the slope of the top end: 94.6 % at 0.61 (level,
275 km/h) to 89.2 % at 0.90 (climb, 250 km/h) is about 18 % per 1.0. Below 0.6 it is about 2.5 % per 1.0. The
150 km/h climb (94.0 % at 0.81) does not fit one curve with the other two, so speed or power is in it as well.

**Sizes.**

| Constant | Plan's first value | What this flight says | Proposal |
|---|---|---|---|
| `T_rpm` (look-ahead) | 1.0 s | Predicting the RPM ahead from its rate, while it moves faster than 0.5 %/s: error 0.36 % at 0.5 s (0.81 % with no look-ahead), 0.94 % at 1.0 s (1.53 %), 2.56 % at 2.0 s (2.58 %: no use). The lowest RPM comes 2.6 to 3.3 s after a quick raise | Keep 1.0 s. It is the top of the useful range, not the middle. Range 0.5 to 1.0 s, not to 2.0 s |
| `rpm_rate` noise (plan: "not measured separately") | | 0.01 to 0.08 %/s in quiet flight. At the bound of ±5 %/s for 5.9 s of the flight, all in upsets | Risk closed: at `k_rpm` 0.4 /s per % and 1.0 s that is at most 0.03 /s of collective pace |
| `k_rpm`, `rpm_zero` | 0.4 /s per %, 88 % | Not sized: no planned raise came within 4 % of 88 %. But in a climb at 200 to 250 km/h the rotor rests at 89.2 to 89.5 % with the collective at 0.83 to 0.90, and with today's law at full collective it fell to 87.8 to 88.0 % three times (rotor under 88 % for 18 s of the flight, upsets included; under 90 % for 93 s) | Keep. Expect the line to be what sets the top of the collective (about 0.85 to 0.95) in every full-power climb at 200 to 250 km/h. That is the design, but it is routine, not rare |
| Engine factor `eng_ref` 86 %, `eng_span` 2.5 %, `f_max` 2 | plan: the same raise costs 3.5 times more rotor RPM under 82 % engine RPM | **Not seen in (g): 0.86 to 1.07 % with the engines at 79 %, against 0.83 to 1.10 % with them at 93 %.** The engines came up at 5.0 to 6.4 %/s and passed 86 % before the end of the 4 s and 2 s raises, and 0.6 s after the end of the 1 s raise | Keep the first values; **not sized** |

**What this flight cannot size.** The (g) raises ended at lift −0.25, still sinking 6 to 9 m/s, where the rotor is
driven by the air and the engines carry little. There the factor would have halved the pace for no rotor cost.
Whether the same holds for a raise that ends at high power is not shown. The hand-backs after some holds did raise
quickly to full collective from engines at 88 to 90 % and the rotor went to 87.1 to 88.4 %, against 89.2 to 90.1 %
for full raises with the engines up. That is the plan's direction, 1 to 2 % deep, but those are tool artefacts,
not planned items, and are not used as a size.

## 5. The upsets, as evidence

Today's law was flying each time. **Measured.**

| | 45° turn at 200 km/h (320.6 s) | Raise at 275 km/h, stick held (653.8 s) | Hand-back at 258 km/h (1930.3 s) |
|---|---|---|---|
| How it began | Bank asked to 49°, reached 57° at a roll rate of 33 °/s; nose fell to −8°; the law pulled 0.21 aft and raised the collective 0.11 to 0.86 in 4.5 s | Collective 0.62 to 0.92, stick held 4 s | Nose at −19° sinking 8 m/s; collective back at 1.00; stick jumped to 0.42 aft (the tool's hand-back) |
| Collective, load when the pitch rate passed 15 °/s | 0.88, 1.57 g, bank 53° | 0.92, 1.57 g | 1.00, 1.21 g |
| Stick from then to the forward stop | 1.10 in 1.84 s (0.60 /s) | 0.90 (after the hold) | 1.30 in 2.06 s (0.63 /s) |
| Pitch rate meanwhile | 15 to 21 °/s: **still rising** | | 16 to 18 °/s: **not falling** |
| Stick used per degree of angle of attack, rate not falling | 0.039 per degree | | 0.044 per degree |
| Nose past +20° / +30° after the start | 6.1 s / 6.8 s | 3.5 s / 3.8 s | 2.6 s / 3.1 s |
| Stick already on the stop at +30°? | yes, for 0.5 s | no (held) | yes, for 0.4 s |
| Peaks | pitch rate +26 °/s, nose +40° then −30°, sideslip 39°, 202 to 88 km/h | +47 °/s, +67° then −51°, 274 to 144 km/h | +28 °/s, +76° then −40°, 259 to 13 km/h |

What they mean for the plan's assumptions:

- **The fast instability (1.10) is a high-collective thing.** The plan frames it as "at 250 and above". It appeared
  at 200 km/h in a turn. In all three the collective was at 0.88 to 1.00 and the load at 1.2 to 1.6 g. The stick
  per degree of angle of attack, 0.039 to 0.044, matches the plan's 0.036 from sortie 15. With the collective under
  0.6 the same airframe is stable (item 3).
- **Authority is there early and gone late**, as the plan says (need 3). Past about 20° of angle of attack the
  whole forward travel did not stop the nose. At 6 to 10 °/s of pitch rate the stick was still at +0.2 to −0.08.
- **Nose limits of ±20° and 6 °/s bound what is asked, not what happens.** The airframe went to 26 to 47 °/s and
  +40° to +76° with the target at −1.5° to −15°. Today's law has the same kind of limit (±15°) and it did nothing
  here. In the new law the prevention has to be the parts that act on the collective and the stick early (the
  expected stick with a raise, the pace, the control-left line), not the limits.
- **The roll rate limit matters to the turn.** Today's law rolled in at 33 °/s and overshot its own 49° by 8°.
  The plan's 20 °/s is slower; whether that removes the overshoot is not shown.
- **A 45° turn at 200 km/h needs the collective near the top.** It reached 0.86 before the pitch-up, with the bank
  at 53° to 57°. A steady 1.4 g at 200 km/h sits in the regime of the first bullet.
- **U71 hand-back (nose beyond ±30°, bank beyond 60°, or under 40 km/h sinking faster than 6 m/s).**
  - In the two law-flown pitch-ups the nose threshold is crossed 0.4 to 0.5 s **after** the stick reached the
    stop, with the nose still rising at 16 to 20 °/s. The player would be handed +30° and rising.
  - The bank reached 57.2°: under the 60° threshold.
  - **The state that ended the flight crosses none of the thresholds.** From 1944 s to the end (28 s): nose −4° to
    −20°, bank −10° to +14°, 4 to 23 km/h, sinking 0.6 to 4.6 m/s. It was a **yaw spin at 56 to 81 °/s to the
    left**, with full right pedal written, the collective at 0.72 to 1.00, and 81 m lost. (The new law would have
    handed back earlier, at +30° nose. The gap is in the list of thresholds.)

## 6. What a second, short flight must still fly

About 500 m AGL, calm air, through the debug API, a guard on every item.

| # | Item | How | Why |
|---|---|---|---|
| 1 | **(c) Stick and roll-stick steps of ±0.05 at 1.3 to 1.4 g**, two pairs each | Steady 40° to 45° turn at **150 km/h**, not 200 km/h, bank reached slowly (10 °/s or less), collective kept under about 0.8. A descending turn is acceptable: the load is logged. Guard: out at a pitch rate over 8 °/s or lift over 0.85 | The open half of the go. At 150 km/h the turn needs less collective, which keeps it out of the pitch-up regime that ended the first try |
| 2 | **(a) Raise of 0.3 at 270 to 280 km/h with the stick going forward with it** | Collective +0.3 over 0.75 s (0.4 /s, the plan's pace) and stick 0.10 forward over the same time, both held 3 s. Guard: collective back down at a pitch rate over 8 °/s | "Does a prompt stick hold a raise" at 275 km/h. Tests the expected stick directly (0.35 per 1.0) and gives `rho_s` its missing 275 km/h point |
| 3 | **(a) Raise of 0.3 while sinking 5 m/s at 250 km/h**, stick held | Start from lift about 0.1, end under 0.5. Same guard | The sortie 15 state, asked for by the card, not flown. Ending under 0.5 keeps it out of the divergent regime |
| 4 | **(g) again, ending at power** | Lift −0.65 for 10 s (engines under 82 %), then raise to +0.35 at 0.4 /s; repeat at 0.2 /s. Then the same raise after only 2 s at −0.65 (engines still at 88 %) | Sizes the engine factor, which the first (g) could not: the same raise, to real power, at two engine RPM |
| 5 | (e) Level leg at 200 km/h in a set wind of 10 m/s | Needs the wind set in the mission; one leg into it, one across | Whether the angle of attack is against the air. Blocks nothing; can wait for any later flight in wind |

Not needed again: (b) at 1 g, the pedal steps (Stage 7 has its own flight), (d), (f), the 1433 s run.

## Proposed plan changes (for the architect pass; `plan.md` is not amended here)

1. **Stage 0 verdict, section 7.** Record: at 1 g in for stick, roll stick and collective; pedals out and not used
   before Stage 7; delay in; frame rate known; 1.4 g open, flown in flight 2 before Stage 1's card.
2. **Step rate.** 26.3 steps per second, not 27 to 28 (1.1). Every constant given in steps is 15 % longer in time
   than written: `filter_n` 3 spans 0.115 s, a lag of 2 steps is 0.077 s. Say them in seconds or re-derive.
3. **Stick cells (1.7).** Written steps give 0.89 to 0.90 of the matrix. Either leave it (inside the window) or
   scale `a_p` and `b_p` by 0.9. Close the "law-flown gap" risk either way.
4. **Lift cell.** 6.2 m/s² at 150 km/h and 7.0 m/s² at 250 km/h per 1.0 against 5.5 (also 0.63 g per 1.0 in the
   raises). Propose 6.5 m/s² (**first cut**), inside the stated ±30 %.
5. **Pedal table and torque.** About twice the values at 150 and 250 km/h (pedal 53 and 42 °/s², torque 15 °/s²).
   Mark the table "hand-flown; written steps give about 2 x; to Stage 7's reference flight". `rho_d` at 250 km/h:
   0.37 measured against 0.23.
6. **Roll lag alignment.** 2 steps fits better than 0 once damping is in the fit. To be tried in the replay and
   the toy before Stage 1 flies; not a flight item.
7. **Stick-position term (1.0).** Not seen on written steps. Close it: it stays out.
8. **1.7a, the airframe's part.** Record that `M_air * (alpha_h − alpha_hat)` does not enter: the sign is negative
   at low collective and the nose-up of a large lowering comes with the movement itself (peak at 0.4 s). `d_down`
   0.35 stands. Add a `rho_s` point at 275 km/h after flight 2.
9. **1.10, the instability.** Reword "at 250 and above" to "at high collective, about 0.85 and above, from 200 km/h
   up, under load". Record the measured growth (doubling 0.72 s at 275 km/h, 0.92 collective, level).
10. **Rotor RPM (1.11, 1.12, Risks).** Droop depth follows size and end position, the fall rate follows pace;
    `T_rpm` range 0.5 to 1.0 s; `rpm_rate` noise 0.01 to 0.08 %/s; the steady RPM table; the engine factor not
    sized and to flight 2 item 4.
11. **Replay tool.** It reads only the step aid's `sa_axis` and `sa_off`; this flight's steps came through the
    debug API (`dbg_axis`, `dbg_off`), so the tool reports no steps for it. Teach it both, and date a step from the
    row where the written command changes: `dbg_off` leads that by one row (0.038 s). Whether `sa_off` leads the
    same way is not checked.
12. **Card (c), section 7.** 150 km/h and a slow roll-in, as in flight 2 item 1.

## Decisions Requiring User Input

**Answered 2026-12-04 (user, verbatim):** *"as recommended."* So: U72 yes (Stage 1 may be built now; flight 2
is flown before Stage 1's card); U73 yes (U71's hand-back list gains "yaw rate beyond 40 °/s for 2 s", first cut);
U74 no new rule (Stage 1's toy test (o) replays the three pitch-ups first).

- **U72: May Stage 1 be built now, with flight 2 flown before Stage 1's card?** recommend: yes; why: the bench
  work flies nothing and the card stays at 1.00 to 1.06 g, but the plan names the 1.4 g steps as blocking Stage 1
  and the only load evidence in this flight does not support waving them through.
- **U73: Should U71's hand-back list gain a yaw-rate threshold?** recommend: yes, as a first cut "yaw rate beyond
  40 °/s for 2 s"; why: the state that ended this flight (yaw spin at 56 to 81 °/s, nose and bank inside limits,
  sink under 6 m/s) crosses none of the three thresholds.
- **U74: Should the control-left line, or the pace, treat the collective above about 0.85 at 200 km/h and above
  as its own input?** recommend: no new rule; first let Stage 1's toy test (o) replay the three pitch-ups of
  item 5 beside sortie 15; why: one law, and the plan's existing parts are meant to cover it. This is a question
  about evidence for the architect pass, not a redesign.

## Where the numbers come from

Scripts (git-ignored): `body-layer/logs/telemetry-analysis-scripts/stage0/` — `load.py` (trace to arrays),
`steps.py` (table 1 A, tables 2 and 3), `plan_pipeline.py` (table 1 B and the other cells), `fit_steps.py`
(table 1 C, lags), `lagscan.py` (lag alignment), `load_term.py` (1c), `coll_steps.py` (items 2 and 3), `rpm.py`
(item 4), `upsets.py` (item 5), `peek.py` (prints a slice).

---

# Flight 2 (2026-12-04): the open half, and three things flight 1 left unanswered

DCS World video game add-on; the simulated Mi-24P. Analysis only, no law code changed. Flight:
`docs/acceptance/2026-12-04-bl-b154-stage0-flight2.md` (today's law flying, items of section 6 above flown through
the debug API). Trace: `docs/acceptance/logs-2026-12-04/bl-b154-stage0-flight2/trace.jsonl` in the repo root
(19,492 steps, 0 to 747 s). Signs and marks as above: **measured** is this flight unless it says flight 1.
Only each movement and its hold are measured. The debug hold's hand-back is not.

## F2 verdict

**Stage 0 is a go. Every criterion is in. Stage 1's card may be flown once Stage 1 is built and its bench gate
(toy test (o)) passes.**

| Go criterion (plan, section 7) | Flight 1 | Flight 2 | Verdict |
|---|---|---|---|
| Written-step effect within 0.7 to 1.5 of the matrix, at 1 g | Stick 0.78 to 1.09, roll stick 0.83 to 1.00, collective 1.11 to 1.48 | | **In** |
| The same at 1.4 g | not flown | Stick **0.83 to 1.24**, roll stick **0.69 to 1.06** (four of five readings 0.80 to 1.06), at 1.37 to 1.43 g (table F1) | **In.** The load term is supported on written steps |
| Total delay under 0.2 s | 0.12 to 0.19 s | 0.11 to 0.19 s; the stick again the longest, 0.19 s by the tool's rule | **In**, thin for the stick |
| Frame rate known | 26.3 steps per second, frame 6 to 7 ms | 26.1 steps per second, frame 6 ms, longest step 65 ms | **Known** |
| Pedals | 1.3 to 2.4 of the table | 1.6 to 2.2 | **Out**, as before. Not solved on yaw acceleration before Stage 7 |

```mermaid
flowchart LR
  A["1 g: in<br/>flight 1"] --> G["Stage 0: go"]
  B["1.4 g: in<br/>stick 0.83 to 1.24<br/>roll 0.69 to 1.06"] --> G
  C["Delay 0.11 to 0.19 s<br/>26 steps per second"] --> G
  G --> S1["Build Stage 1"]
  S1 --> T["Bench gate: toy test (o)<br/>three pitch-ups first (U74)"]
  T --> K["Fly Stage 1's card"]
  P["Pedal effect 2 x the table"] -.-> S7["Stage 7's own flight"]
```

The four answers, in one line each:

1. **1.4 g: in.** The stick turns the nose 28 to 50 % harder at 1.4 g than at 1 g (**plan**: 21 %). The load term stays.
2. **A forward stick that goes in with the raise holds the nose at 275 km/h.** 0.33 of stick per 1.0 of collective
   kept the nose within 0.9° for 3.8 s. The same raise with the stick held reached +47 °/s (flight 1). What it
   needed was 0.34 to 0.40 per 1.0 (**plan**, first cut after flight 1: 0.35).
3. **While sinking 5.5 m/s the same raise puts the nose down, and only while the collective moves.** After the
   movement the nose rate stays where it is, although the angle of attack changes by 5°. So the angle of attack
   decides the sign of what a raise does. It is not a force of its own afterwards.
4. **The engine factor's level is right, and it works.** From 78 % engine RPM the same raise costs 2.4 to 3 times
   more rotor RPM than from 88 %. At half the pace (0.2 /s, the plan's starting pace) the rotor falls no faster
   than with the engines up. No number is changed.

## F1. Written steps in a steady turn at 1.4 g (item 1)

Eight steps of ±0.05 for 1 s, 167 to 209 s. Left turn, bank 42° to 45°, **1.33 to 1.45 g**, 142 to 152 km/h,
500 m AGL, lift 0.62 to 0.84, rotor 94.9 to 95.6 %. Today's law flying underneath. All **measured**; matrix values
**plan** (1.7).

**Table F1: effect per 1.0 of control at 1.4 g.** The same three readings as table 1. (C) here is flight 1's own
(C): the fit of the boxed acceleration on the cockpit position over each pulse, lag scanned, no damping term.

| Control | Load | Matrix with the load term (plan) | Fixed 1 g cell (plan) | A: tool, two steps | B: plan pipeline | C: pulse fit, two steps | Ratio to the matrix with load (A / B / C) | In 0.7 to 1.5? |
|---|---|---|---|---|---|---|---|---|
| Stick, °/s² | 1.40, 1.43 g | 72.8, 73.6 | 60.4 | 69.3, 60.8 | 80.9 | 79.2, 91.0 | 0.95, 0.83 / 1.11 / 1.09, 1.24 | yes |
| Roll stick, °/s² | 1.37, 1.41 g | 186, 189 | 152 | 151.5, 160.9 | 199.2 | 148.6, 130.9 | 0.81, 0.85 / 1.06 / 0.80, **0.69** | yes; one of five at the lower edge |
| Collective, m/s² | 1.36, 1.40 g | 5.5 | 5.5 | 4.6, 4.5 | 3.9 | 4.1, 2.6 | 0.83, 0.81 / 0.72 / 0.75, **0.47** | see below |
| Pedals, °/s² | 1.38 g | 27 | 27 | 58.4, 44.6 | 58.9 | 54.8, 51.9 | 2.15, 1.63 / 2.16 / 2.0, 1.9 | **no**, as at 1 g |

**Does the load term show on written steps? Yes.** Same method, 1 g (flight 1, 150 km/h) against 1.4 g:

| | A: tool | B: plan pipeline | C: pulse fit | The plan's load term predicts |
|---|---|---|---|---|
| Stick | 50.9 to 65.1 °/s²: **+28 %** | 53.8 to 80.9: **+50 %** | 64.0 to 85.1: **+33 %** | 60.4 to 73.2: +21 % |
| Roll stick | 132 to 156 °/s²: **+18 %** | 151 to 199: **+32 %** | 136 to 140: +3 % | 152 to 188: +24 % |

- **The stick's load term is supported, and is if anything larger than the plan's.** +34 to +65 °/s² per g by
  method, against `b_p` 30 (**plan**). `b_p` and `b_r` stay. The plan's fallback ("if written movements do not
  show it, `b_p` and `b_r` go to zero") is closed: they show it.
- **Flight 1's contrary stand-in (1c) is withdrawn.** It read −23 per g from hand-back jolts and pitch-ups, and
  said itself that it was contaminated. Clean steps in a steady turn give the opposite sign.
- **Against the fixed 1 g cell the stick would read 1.01 to 1.51.** So without the load term the stick is at the
  top edge of the window at 1.4 g. With it, 0.83 to 1.24.
- **The collective's lift effect is smaller in the turn because the lift vector is banked.** 6.3 m/s² per 1.0 at
  1 g (flight 1, 150 km/h) times the cosine of 43.6° is 4.6 m/s². Measured: 4.5 and 4.6 (A). So the cell itself
  has not changed. The matrix's lift row is upward acceleration in the world, and the plan's 5.5 has no bank in it.
  One (C) reading, 2.6, is outside the window; A and B are in. **Proposal:** the lift cell becomes
  `6.5 * cos(bank) * cos(nose)` (6.5 **first cut**, flight 1; the cosines are geometry). At 40° of bank in a
  break that is 0.77 of the level value.
- **One more reading of the stick, as a risk, not as a verdict.** A fit *with* the airframe's damping in it gives
  the stick 110 to 117 °/s² per 1.0 at 1.4 g with damping −1.2 to −1.6 per second, against 72 with −0.8 per second
  at 1 g by the same fit (R² 0.97 to 0.99). That is 1.5 to 1.6 of the matrix at 1.4 g, and 1.2 at 1 g. The law has
  no damping term: it compares the acceleration it measures 0.1 to 0.2 s later, which is what A and B read. But
  the first instant of a stick movement may be this much stronger than the cell. The bench gate takes it as a
  case (toy test (o): the true effect 1.6 times the assumed).

**Other cells at 1.4 g (B, measured, per 1.0; the plan's value after it):** stick to roll −7 °/s² (**plan** −20);
roll stick to nose +10 °/s² (**plan** −4); pedal right to roll −48 °/s² (**plan** 45 the other way: agrees);
collective up to yaw −23 °/s² (**plan** −8; flight 1 at 1 g −15); **collective up to nose +9.5 °/s² in the first
0.19 s** (**plan** 0 in the solve; flight 1 at 1 g +3.3 to +3.9). The last one is the high-collective theme again:
the collective stood at 0.64 to 0.72 under 1.4 g.

**Pedal with the collective.** Torque over pedal effect here is 0.39 (150 km/h, 1.4 g). Flight 1: 0.29 at
150 km/h and 0.37 at 250 km/h, both at 1 g. **Plan** `rho_d`: 0.28 and 0.23.

**Table F2: delay at 1.4 g.** All **measured**.

| Control | Written to cockpit: lag time constant | Cockpit to acceleration | Total to half effect (fit) | Total by the tool's rule |
|---|---|---|---|---|
| Stick | 0.08 s | 0.09 to 0.10 s | 0.15 s | **0.19 s** |
| Roll stick | 0.08 to 0.09 s | 0.06 s | 0.12 s | 0.15 to 0.16 s |
| Collective | 0.10 to 0.12 s | 0.01 to 0.03 s | 0.09 s | 0.12 to 0.15 s |
| Pedals | 0.23 to 0.24 s | not resolved | 0.16 s | 0.11 s |

Lag alignment: the stick's cockpit-to-acceleration delay is 0.09 to 0.10 s here (2 to 3 steps of 0.038 s), the
roll stick's 0.06 s (1 to 2 steps). **Plan**: 2 steps and 0. So the roll row's 0 is again not confirmed.

**Timing (measured, whole flight):** law step median 38 ms, 95th percentile 40 ms, longest 65 ms: 26.1 steps per
second. Frame 6 ms (median), longest 46 ms. 6.0 frames per law step.

## F2. Raise of 0.3 at 275 km/h with the stick going forward with it (items 2 and 2b)

Level at 273 km/h, 700 m AGL, 0.99 to 1.00 g, angle of attack −6.7° and −7.0°, rotor 94.6 %. Collective up 0.30,
stick forward 0.10 over the same time, then all four controls held. All **measured**.

| Run | Lift | Stick forward | Nose acceleration | Pitch rate after 1 / 2 / 3 s | Nose after 1 / 2 / 3 s | Angle of attack | Load |
|---|---|---|---|---|---|---|---|
| Flight 1, stick held (653.8 s) | 0.62 to 0.92 over 0.25 s | none | +6.9 °/s² at 0.62 s | +4.1 / +7.3 / +15.9 °/s | +17.8° at 3 s | −7° to +50° | to 2.16 g |
| 2: over 0.25 s, held 2.8 s (319.1 s) | 0.56 to 0.86 | 0.101 (0.33 per 1.0) | −2.0 °/s² at 0.32 s, then +1.3 at 0.74 s | 0.0 / +0.5 / (+0.6 at 2.5 s) | −0.3° / +0.1° / (+0.4° at 2.5 s) | −7.1° to −7.7° | 1.04 to 1.11 g |
| 2b: over 0.75 s, held 3.8 s (698.7 s) | 0.58 to 0.88 | 0.101 (0.34 per 1.0) | −1.0 °/s² at 0.38 s, then +1.1 at 1.22 s | −0.4 / +0.4 / +0.6 °/s | −0.1° / +0.2° / +0.9° | −7.1° to −7.9° | 1.05 to 1.10 g |

**"Does a prompt stick hold a raise at 275 km/h?" Yes.** The collective ended at 0.86 to 0.88, where flight 1
diverged. With the stick going in, the angle of attack never moved more than 1° and the divergence never began.

**What stick holds it (applied stick, corrected by the nose acceleration that was left over, per 1.0 of raise):**

| Time after the raise began | Run 2 | Run 2b |
|---|---|---|
| 0.2 to 0.7 s | 0.31 | 0.29 (the collective is still moving) |
| 0.7 to 1.2 s | 0.40 | 0.38 |
| 1.2 to 2.0 s | 0.36 | 0.39 |
| 2.0 s to the end | 0.34 | 0.35 |

- **`rho_s` at 275 km/h: 0.37 per 1.0** (**measured**, middle of 0.34 to 0.40; flight 1's first cut was 0.35 to 0.4).
  The run's own 0.33 was a little short, not "slightly much": the nose was creeping up at +0.6 °/s at the end of
  both runs. (The first reading in the flight notes saw the −4.3 °/s of 2b; that is after the hold ended.)
- **The stick must not lead the collective.** With stick and collective moving together the nose first dipped
  (−2.0 and −1.0 °/s², −0.5 °/s of pitch rate at 0.3 to 0.4 s) and only then got the nose-up it was there to
  meet. That is the plan's `tau_c` (0.25 s, **first cut**), seen: the nose answers the collective 0.3 to 0.4 s
  late, so the expected stick is timed to that. `tau_c` stands.
- **The plan's state factor would have given 0.28 to 0.29, about a fifth short.** Its `alpha_level` table has
  −8.8° at 273 km/h; this aircraft flew level there at −6.7° to −7.0°. The table is 2° too low at every speed in
  this mission:

  | Speed | 150 km/h | 200 km/h | 250 km/h | 275 km/h |
  |---|---|---|---|---|
  | `alpha_level`, **plan** (reference flights) | −2.5° | −4.5° | −6.5° | −8.8° (−9.5° at 280) |
  | Level flight, **measured** (flights 1 and 2) | 0° to −1.4° | −2.1° to −2.5° | −4.4° to −4.7° | −6.6° to −7.1° |

  A fifth of the expected stick is 0.02 of stick for a raise of 0.3, about 1 °/s² of nose: the measured correction
  takes that out in a step or two. So it is a size to correct, not a danger. **Proposal:** the table takes this
  mission's values (−0.7° / −2.3° / −4.5° / −6.9°). The level angle of attack moves with weight and load-out; the
  cards are flown in the same mission.
- **Yaw:** the raise turned the nose left by 1.5 °/s at 1 s with the pedals held, fading to 0.4 to 0.6 °/s. Small.
- **Rotor:** 94.6 % to 92.8 % in 3 s (−1.8 %, 6 % per 1.0), ending at 0.88. As flight 1 (6.6 % per 1.0 ending at 0.92).

## F3. Raise of 0.3 while sinking 5.5 m/s at 250 km/h, stick held (item 3)

252 km/h, 650 m AGL, sinking 5.5 m/s, nose −2.7°, **angle of attack +1.5°** (the speed vector comes from below
the nose), 0.98 g. Lift −0.15 to +0.15 over 0.25 s, all controls held 3.3 s. All **measured**.

| Time after the raise began | 0.2 s | 0.4 s | 0.6 s | 1.0 s | 2.0 s | 3.0 s |
|---|---|---|---|---|---|---|
| Nose acceleration | −1.7 °/s² | **−3.0 °/s²** | −0.9 °/s² | −0.4 °/s² | −0.1 °/s² | −0.2 °/s² |
| Pitch rate (change) | −0.3 °/s | −0.9 °/s | −1.1 °/s | −1.3 °/s | −1.3 °/s | −1.5 °/s |
| Angle of attack | +1.5° | +1.2° | +0.7° | −0.3° | −2.1° | −3.2° |
| Load | 1.00 g | 1.13 g | 1.19 g | 1.15 g | 1.03 g | 0.95 g |

```mermaid
flowchart LR
  subgraph L["From level, angle of attack -4.5 deg (flight 1)"]
    L1["Raise 0.3"] --> L2["Nose UP<br/>+3.3 deg/s2 at 0.7 s<br/>and it keeps building"]
  end
  subgraph S["Sinking, angle of attack +1.5 deg (flight 2)"]
    S1["Raise 0.3"] --> S2["Nose DOWN<br/>-3.0 deg/s2 at 0.4 s<br/>only while the collective moves"]
    S2 --> S3["Then nothing more:<br/>the rate stays, the angle of attack<br/>changes 5 deg, no push either way"]
  end
```

What it says about the angle-of-attack part:

- **The sign of a raise's nose effect follows the angle of attack, as the plan's 1.7a has it.** Speed vector from
  above the nose: nose up. From below: nose down. The plan's table row "raise while sinking: less, to none, to a
  little aft" is the right row.
- **It is a kick with the movement, not a force that stays.** The nose-down came in the 0.4 s the lift was
  changing (load 0.98 to 1.19 g). After that the nose rate held −1.3 to −1.5 °/s for 2.5 s while the angle of
  attack went from +0.7° to −3.4°. With the controls still, the airframe's own part there is **−0.05 °/s² per
  degree** (R² 0.13): nothing. So `M_air * (alpha_h − alpha_hat)` stays out, for the third time: stable at low
  collective in a lowering (flight 1), neutral here at lift +0.15, divergent at 0.9 (flight 1).
- **The sign turns earlier than the plan has it.** The plan's `alpha_0` is +2° (**first cut**): at +1.5° it expects
  almost nothing (0.02 forward per 1.0). Measured: 0.14 **aft** per 1.0 in the first 0.7 s, then none. That is
  about half the level amount, the other way. One run puts the turn-round between −0.5° and +0.9°.
  **Proposal:** the turn-round at about 0° at 250 km/h (**first cut**; the 294 events of 1.0 put it between −1°
  and +3°). The plan's amendment 3 writes it as 4.5° above the level angle of attack of each speed
  (`alpha_span`), because a fixed 0° beside the measured level table would divide by 0.7° at 150 km/h.
- **The miss is small either way.** 0.14 per 1.0 is 0.04 of stick for this raise, 2 °/s² for half a second. The
  measured correction handles it. This is tuning of the expectation, not a gap in the law.
- **No divergence.** The collective ended at +0.15. Nothing here speaks to a raise while sinking that ends above
  0.85 (the sortie 15 state). That stays what the bench gate and the expected stick are for.

## F4. The engine factor (item 4)

200 to 210 km/h, sinking 9 to 11 m/s at the raise. Lift −0.65 to +0.35 (1.0 raised), then held 2 s. All **measured**.

| Run | Engines at the raise | Pace | Rotor at the raise | Rotor lowest in the raise and hold | Drop | Fastest fall | Engines pass 83.5 % / 86 % / 90 % | Engines' fastest rise |
|---|---|---|---|---|---|---|---|---|
| 4a (469.4 s) | **78.4 %** | 0.4 /s | 97.7 % | 93.6 %, **still falling 1.0 %/s** at the end | 4.2 % and more | **−1.47 %/s** at 3.4 s | 1.3 / 1.7 / 2.9 s | 6.3 %/s |
| 4b (542.2 s) | **78.5 %** | 0.2 /s | 97.7 % | 95.2 %, still falling 0.3 %/s | 2.5 % | **−0.59 %/s** at 5.9 s | 1.5 / 1.9 / 3.4 s | 6.3 %/s |
| 4c (610.6 s) | **88.2 %** | 0.4 /s | 96.7 % | 95.0 % at 4.2 s, then rising | 1.7 % | **−0.78 %/s** at 3.3 s | above from the start / 1.5 s | 2.0 %/s |

```mermaid
flowchart TD
  A["Same raise, 1.0 at 0.4 per second"] --> B["Engines at 88 %<br/>rotor falls 1.7 %<br/>0.78 % per second at worst"]
  A --> C["Engines at 78 %<br/>rotor falls 4.2 % and more<br/>1.47 % per second at worst"]
  D["Engines at 78 %, half the pace<br/>0.2 per second"] --> E["rotor falls 2.5 %<br/>0.59 % per second at worst"]
  C --> F["2.4 to 3 times the cost by depth<br/>1.9 times by fall rate"]
  E --> G["At half the pace the rotor falls<br/>no faster than with the engines up"]
```

**Sizes.**

| Constant | Plan's first value | What flight 2 says | Proposal |
|---|---|---|---|
| `f_max` | 2 (user: *"use 0.2/s as starting value"*) | The same raise costs **2.4 to 3 times** more rotor RPM by depth and **1.9 times** by fall rate from 78 % than from 88 %. At 0.2 /s (factor 2) the fall rate is 0.59 %/s, under the 0.78 %/s of the engines-up raise at 0.4 /s. That is exactly what the factor is defined to do (1.12: "the rotor RPM is expected to fall no faster than it would with the engines up") | **Keep 2.** Confirmed at 78 % |
| `eng_ref` | 86 % | Cannot be told from 88 %: 4c started at 88.2 % and is the base case. No raise was begun between 80 % and 88 % | **Keep 86 %**; not sized closer |
| `eng_span` | 2.5 % (factor 2 at 83.5 % and below) | The engines leave the factor's range early, whatever the pace: past 83.5 % at 1.3 to 1.5 s and past 86 % at 1.7 to 1.9 s, at **6.3 %/s** behind both the 0.4 /s and the 0.2 /s raise. So the factor shapes the first 1.5 s of a raise from spooled-down engines and frees the rest | **Keep 2.5 %** |
| `T_rpm` | 1.0 s | In these raises, predicting the rotor 1.0 s ahead from its rate is wrong by 0.14 to 0.34 % (0.35 to 1.0 % with no look-ahead); 0.5 s ahead by 0.05 to 0.12 % | **Keep 1.0 s** |
| `k_rpm`, `rpm_zero` | 0.4 /s per %, 88 % | Not reached: the rotor was never under 92.8 % in a measured part of this flight | **Keep**; not sized |

- **The plan asked whether the engines spool as fast behind a slower raise. Yes:** 6.3 %/s at both paces
  (**plan**, 1.12: "not known"). From 78.5 % to 86 % takes 1.7 to 1.9 s (**plan**: about 1.3 s).
- **The deepest part of the droop comes after the factor has let go.** In 4a the rotor fell fastest at 3.4 s, with
  the engines at 90 to 91 % and the raise already finished. With the plan's values the factor is 1 there. What
  watches that part is the rotor line's own 1 s look-ahead, not the engine factor.
- **Wider values were replayed and are not proposed.** Reaching to 90 % (`eng_ref` 90 %, `eng_span` 4 %) or 92 %
  (6 %) would cover that later part. But in the eight passed sorties the engines sit under 90 % for 5 to 24 % of
  mode-1 time and under 92 % for 14 to 59 %: such a line is under the full pace for 8 to 28 % (90 %) or 16 to 61 %
  (92 %) of the time and withholds up to 0.19 (s12c) and 0.41 (s15a) of collective that was flown. With the plan's
  values and `f_max` 2: under the pace 0.0 to 21.4 %, withholding 0.12 in s12c and 0.02 in s15a, nothing in five
  others. (s12b's 0.57 is the rotor line itself, the same with any factor.) And the rotor did not need it: its
  lowest here was 93.6 %, 5.6 % above the line's zero.
- **What a 1.0 raise costs in time with the plan's values:** about 3.3 s where 2.5 s was flown (0.70 raised after
  2.5 s; **inferred**, with the engines spooling as they did). Today's spool rule under the same 0.4 /s pace: 2.5 s.
- **Not flown: a raise from spooled-down engines to full collective.** These ended at +0.35 by design. The steady
  rotor RPM at 0.83 to 0.90 is 89.2 to 89.5 % (flight 1), so a full raise ends near the rotor line. Stage 4's card
  has that case; the rotor line is what is there for it.

## F5. Today's law in the roll-in to the turn (for the record)

Two "turn left" commands at 150 km/h, today's law, no debug hold. **Measured.**

| | Normal settings (88 s) | Slowed for the measurement (148 s) |
|---|---|---|
| Settings | `heading_accel_cap_deg_s2` 6, `t_roll` 2 | `heading_accel_cap_deg_s2` 2, `t_roll` 6 |
| Roll rate at most | **31 °/s** | 12.5 °/s |
| Bank asked / reached | 49°, then 46° / **56.7°** (10.5° past what was then asked) | 43.4° / 46.3° (3.8° past) |
| Collective | 0.08 to 0.79 in 3 s, fastest 0.35 /s | 0.05 to 0.81, fastest 0.17 /s |
| Load, pitch rate, nose | 1.67 g, **+19.9 °/s**, −9.2° | 1.47 g, +10.9 °/s, −7.7° |
| What happened | stopped by hand at 93 s, on the way to flight 1's upset | steady turn, held 50 s |

- Flight 1's 45° turn upset at 200 km/h began the same way (33 °/s, 57°). So it is the roll-in of today's law,
  not the speed, and it reproduces at 150 km/h.
- **For the new law:** its bank rate is at most 20 °/s, building at 25 °/s² (**plan**), between the two columns.
  Whether that leaves an overshoot is not shown by either. The bench gets a roll-in case and the turn and break
  cards read the bank overshoot.
- **For any later measuring flight with today's law:** a steady turn needs the two slowed settings.

## F6. What is still not measured

| Item | Blocks |
|---|---|
| The wind leg (flight 1 (e), flight 2 item 5): whether the angle of attack is against the air | Nothing. Cards are flown in calm air until it is |
| A raise from spooled-down engines to full collective | Nothing before Stage 4's card |
| A raise while sinking that ends above 0.85 (the sortie 15 state) with the stick countering | Not to be flown on purpose. Bench gate (o) |
| The pedal's effect, properly | Stage 7's reference flight |
| A held stick beyond 3.8 s at 275 km/h | Nothing: the law corrects every step |

## F7. The twelve proposed plan changes, as they stand after flight 2

| # | Proposal after flight 1 | After flight 2 |
|---|---|---|
| 1 | Stage 0 verdict: 1.4 g open | **Go on every criterion** |
| 2 | 26.3 steps per second; say constants in seconds | Stands (26.1 in flight 2) |
| 3 | Stick cells: leave, or scale by 0.9 | **Leave.** 0.83 to 1.24 at 1.4 g, 0.78 to 1.09 at 1 g: scaling down would push the 1.4 g readings up |
| 4 | Lift cell 6.5 m/s² | **6.5 times the cosines of bank and nose** (F1) |
| 5 | Pedal table and torque about 2 x | Stands (1.6 to 2.2 at 1.4 g; torque −23 °/s²) |
| 6 | Roll lag 2 steps, to be tried on the bench | Stands (0.06 s, 1 to 2 steps) |
| 7 | Stick-position term stays out | Stands |
| 8 | `M_air` stays out; `d_down` stands; add `rho_s` at 275 km/h | Stands. **`rho_s` 0.37 at 275 km/h; `alpha_level` table from this mission; the turn-round at about 0° at 250 km/h** (F2, F3) |
| 9 | The instability is a high-collective thing | Stands. New: a stick that goes in with the raise prevents it at 275 km/h and 0.88 collective |
| 10 | Rotor RPM sizes; engine factor not sized | **Engine factor confirmed at its first values** (F4) |
| 11 | Replay tool reads the debug API's steps | Stands |
| 12 | Card (c) at 150 km/h with a slow roll-in | Done; the two settings are recorded (F5) |

New with flight 2: the bench gate takes two more cases (the stick's true effect 1.6 times the assumed; a roll-in
to 40° of bank), and the load term's fallback is closed.

## Where the flight 2 numbers come from

Scripts (git-ignored), beside flight 1's in `body-layer/logs/telemetry-analysis-scripts/stage0/`: `load2.py`
(flight 2's trace to arrays, cache `stage0-f2.npz`), `f2_steps.py` (tables F1 and F2), `f2_fitc.py` (the damped
fit on both flights, like for like), `f2_coll.py` (F2, F3, F4, F5), `f2_factor_replay.py` (the wider engine-factor
values on the eight sorties; needs `ld.py`, copied from `b154amend2a/`).
