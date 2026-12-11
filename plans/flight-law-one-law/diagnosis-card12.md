# Diagnosis: card 12 part B, row B1 missed at 40 km/h (2026-12-11)

DCS World video game add-on; the simulated Mi-24P. Diagnosis only, no production code changed.
Branch `feature/bl-b154-one-law` at `35112bf6`. Flight: `docs/acceptance/2026-12-11-bl-b154-card12-flight.md`.
Trace: `docs/acceptance/logs-2026-12-11/b154-card12a/trace.jsonl` (9975 one-law rows, t = 21 s to 395 s).
Code lines are `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua` unless a file is named.

## In one picture

```mermaid
flowchart TD
  A["Learnt right stop is empty until the pedal<br/>has once been pinned (flight_control.lua:4002)"] --> B["Seam passes the empty value, no seed<br/>(flight_control.lua:5893)"]
  B --> C["pedal_left = nil (:327, :2503)"]
  C --> D["Pedal line: missing means 'no raise'<br/>line_ped = 0 under 60 km/h (:383-390)"]
  C --> E["Speed-up for control: missing means 'pedal is fine'<br/>trigger off (:2439)"]
  D --> F["Collective raise rate = 0 (:412-416, :2571)<br/>no exception for sink, band or floor"]
  F --> G["Collective frozen: the law only ever asked UP"]
  F --> H["'Lift available' = lift now (:2271)<br/>so lift reads short"]
  H --> I["Sharing takes 100 % of a speed change's<br/>forward acceleration (:969-970)"]
  I --> J["'speed 25' / 'speed 100' move nothing"]
  E --> K["No 'Unable to maintain hover. Speed six zero.'"]
  G --> L["Sinks 2.1 to 2.6 m/s for 220 m"]
```

One root cause (an estimate that is missing in every flight that has not pinned the pedal), read
in opposite ways by the two things built on it, plus two ranking gaps that turned it into an
unbounded descent.

## Symptom 1: `ol_ped_left` empty, pedal line at 0

**Cause.** The learnt right stop is not seeded where the one law reads it.

- `flight_control.lua:4002`: `fc_pedal_ceiling = {}`. Its comment (`:3995`) says "seeded lazily ... the
  first time either is read": every reader has to supply the seed itself.
- `flight_control.lua:5767`: it is written only by `learn_pedal_ceiling`, which runs only when
  `pedal_ceiling_gate` (`:5683`) sees the pedal within 0.05 of the stop **and** short of what the law
  asked. In a flight where the pedal never pins, it stays empty for the whole flight.
- `flight_control.lua:5893`: `measured.pedal_ceiling_positive = fc_pedal_ceiling.positive`, with the
  comment "seeded from the profile the moment the module loads, never `nil`" (`:5890`). **That comment
  is false.** Today's law adds the seed itself at `flight_control.lua:1772` to `:1779`.
- The one law does not: `:1731` (take) and `:2503` (each step) call
  `M.pedal_left(valid(measured, "pedal_ceiling_positive"), ...)`; `M.pedal_left` (`:327`) returns nil.
- `M.line_ped` (`:383` to `:390`): with pedal left missing the line is 0, plus the fade
  (0 at 60 km/h, full pace at 80 km/h). This is the plan as written (D14-7: "Missing pedal position
  or stop: the line is 0 under 60 km/h (no raise)"). The plan assumed "missing" was a rare fault; D14-10
  says "the law's stop seed is the stops-off value". In the build it is the normal state.

So: not learnt (correctly, nothing was pinned), the trace is wired correctly, and no stop is wrong.
The seed never reaches the one law.

**Evidence.** `ol_ped_left` None on 9975 of 9975 rows; `p_ceil+` None on every row.
`ol_lim` = `ped` from t = 168.4 s (IAS crossing 80.0 km/h), not only from 220 s. On the 60 km/h leg
(206 s to 282 s) `ol_line_ped` equals `(IAS − 60) ÷ 20 × 0.4 /s` to four places (IAS 60.144 km/h:
0.0029 /s; 60.324 km/h: 0.0065 /s; under 60 km/h: 0.0), which is the fade alone on a line of 0.

**The pedal was further from its stop than the flight note says.** `out_pedals` +0.40 and +0.52 include
a write bias of 0.328 (`bias_pedals`). In the law's own domain, the one the stop is in, the pedal was
0.07 at 60 km/h and 0.19 at 40 km/h (`ck_y`, arg 1103). With the seed (0.678) pedal left would have
read 0.61 and 0.49, the line 0.4 /s (full pace), and nothing in this flight would have been limited.

**Why zero room and not none.** A deliberate plan choice copied from `line_left` ("as `line_left` does
for a missing `left`"). For control left that is right: it is an aircraft limit and a missing reading
is a real fault. For the pedal it broke "a need must be real": an unknown stop was treated as a pedal
on its stop.

**Fix direction.** Give the seed at the seam (`flight_control.lua:5893`, the same `or
profile.pedal_ceiling_seed_positive` the gate uses at `:5684`), so the comment becomes true and both
laws read one value. Separately decide what a truly missing estimate means, and make the line and the
trigger agree (symptom 4).

## Symptom 2: collective frozen, sink never bounded

**Why frozen, not merely bounded.** It was only bounded from raising; the law never asked it down.
`M.collective_rates` (`:412` to `:416`) takes the lowest of the lines as the raise rate: 0.0.
The output stage (`:2570`, `:2571`) allows `prev − down × dt` to `prev + 0 × dt`. The wanted vertical
acceleration was upward on every step, so every step was clipped to "no movement".

- 2513 rows from 294 s to 390 s: one value of `out_collective`, `ol_up` = 0.0 on all, `ol_a_u` above 0
  on all (0.05 m/s² at 300 s, 9.81 m/s² from 372 s, the cap of `a_u_d_up_max_g`).
- The constant starts at 290.8 s: the last movement was a lowering at 288 s to 291 s while he was
  climbing through the goal with the nose 7.8° up, slowing from 58 to 42 km/h. Then IAS fell under
  60 km/h, the fade reached 0, and the collective stayed at a value that could not hold 41 km/h.

**Why `sink_room` did nothing.** It is not a sink bound. It only scales the pedal line's own
*lowering* (`:388` to `:390`, when the line is negative). It can stop the line pushing down; it cannot
ask for a raise. With the line at 0 it is never used. The height plan's sink bound (`height_row`'s
`v_lo`) bounds the *plan's* rate, not the aircraft's. The aircraft's sink is bounded only by the
wanted acceleration raising the collective, and that is the path the line closed.

**The ranking gap.** The pedal line sits in the same `min` as control left, rotor RPM and blade stall
(`:412`), and nothing outranks it:

- not the height band (he left it at 450 m, t = 321 s),
- not the sink bound by speed,
- **not the floor**: `a_need` binding only changes `a_u` (`:2249` to `:2253`); the raise rate stays 0
  (`:2571`). `floor_binding` and `terrain_binding` were false on every row (500 m over the sea), but
  the code path shows he would have flown into the ground the same way. Only the hand-back at
  6 m/s of sink under 40 km/h (`:1393`) would have ended it, and he sank 2.6 m/s at 41 km/h.

A real pedal limit is controllability (first rank). The lowering side was built with a band gate and
a sink gate; the "no raise" side has neither, on the assumption that the speed-up (D14-8) is the way
out. With the trigger off (symptom 4) there was no way out.

**Fix direction.** (1) the seed, which removes this flight's case. (2) For the real pedal-out case, the
"no raise" must not be able to stand alone: while the line refuses a raise and the sink is past the
sink bound by speed, or the height is under its band and sinking, or the floor's need binds, either
the speed-up fires at once or the raise is released. Which of the two is a design decision for the
Architect (the user's answers 3 and 4 point at the speed-up; the floor case argues for releasing the
raise as well, since a protective need for lift at the floor is real and speed takes 12 s).

## Symptom 3: "speed 25" and "speed 100" did not move the nose or the speed

Two mechanisms, both visible in the trace.

**(a) The sharing took all of the forward acceleration.** "Lift available" is computed from the raise
rate (`:2271`, `M.collective_ceiling`, `:423`): with the raise at 0 the ceiling is the collective now,
so lift available equals the present load (`ol_n_av` 0.999). Any upward vertical ask then reads as
"lift short" (`ol_n_star` 2.00 against 0.999), `M.share_lift` (`:917`) goes to its limit
(`ol_share` 1.0), and `slack_targets` gives a speed change in progress a slack of 1 (`:969`, `:970`):
its whole forward acceleration is given away. `ol_slack_f` 1.0 and `ol_a_f` −0.0 on every row from
372 s to 392 s; nose asked 3.4° to 3.5° throughout.

The implementer met exactly this on the bench (`implementation-stage1.md`, "Built differently": "the
sharing took all of the forward ask ... at rest, sinking, for good") and closed it only for the law's
own speed-up (`:961` to `:963`, `pedal_binding and a_f > 0`). A speed the player commands is not
covered.

**(b) The speed plan's clock stopped and could not restart on the reversed goal.** The plan waits when
it is 3.0 m/s (`lead_speed_mps`) ahead of the aircraft *the way it is going* (`:2037`, `ahead_of`
`:516`). After "speed 25" the plan ran from 11.11 m/s down to 8.35 m/s; the aircraft stayed at
11.3 m/s (mechanism (a)); `ol_wait_spd` fell 1.0, 0.40, 0.04, 0.0 by 380 s. With the clock at 0,
`M.advance_reference` (`:469`) leaves the plan's rate as it was: still negative. "Speed 100" then
changed the goal to 27.78 m/s, but "the way it is going" is read from that frozen negative rate, so the
plan still counts as 3.0 m/s ahead and waits for good: `ol_ref_spd` 8.3515 m/s on every row from 381 s
to 392 s. The speed correction kept pulling toward 8.35 m/s (the sign of `ol_a_f` stays negative under
a goal of 100 km/h).

The height plan had this defect and has its release (D9-7, `:2146` to `:2148`: no waiting while the
plan's rate points away from its goal, and only with the ground grid on). The speed plan and the
heading plan have none.

**The same happened earlier and went unnoticed:** "speed 40" at 229 s was not flown for 55 s. The plan
stopped at 13.51 m/s (`ol_wait_spd` 0.0 from 240 s to 280 s) with the aircraft at 60 km/h, until the
collective had crept up enough (see symptom 5) for the lift to stop reading short at about 284 s.

**Fix direction.** (a) goes with the pedal fix in this flight; for the real pedal-out case, a forward
acceleration that speeds him up toward 60 km/h or more should keep its share whoever asked for it (the
existing rule at `:961`, without the `pedal_binding` condition, while the pedal line is the limit).
(b) is a separate latent defect: give the speed plan (and check the heading plan) the release the
height plan has, without the ground-grid condition.

## Symptom 4: the speed-up for control did not fire

**Cause.** `step_yaw_out` (`:2439`, `:2440`) requires `nx.ped_left ~= nil and nx.ped_left <= 0.05`
before any of its three clauses is read. With pedal left missing the whole trigger is off. This is the
plan as written ("a missing ... pedal reading makes its own clause false, never true").

**Evidence.** `ol_yaw_out` 0.0 on every row; `pedal_binding` false on every row. Clause (b) (height
under its band and sinking) was true from about 321 s (450 m, the bottom of the band) to the hand-back: about 70 s.

**The contradiction.** One missing value, two opposite readings:

| reader | reads "missing" as | effect |
|---|---|---|
| pedal line (`:383`) | no pedal left | collective may not rise |
| speed-up trigger (`:2439`) | pedal is fine | no speed-up, nothing said |

Either reading alone is safe. Together they are the one combination with no exit.

**Fix direction.** After the seed fix the value is not missing in flight. Still make the two agree, so
a future missing value cannot rebuild the trap: either both read "unknown" as "no limit" (no line, no
trigger), or both as "no pedal" (line at 0 **and** the trigger's pedal condition true).

## Symptom 5: the slow creep at 60 km/h

**Yes, the same mechanism.** At 60 km/h the IAS sat on the bottom edge of the fade (59.1 to 60.4 km/h
over the leg), so the raise rate was 0.0 to 0.008 /s. `ol_lim` = `ped` on 2001 of 2001 rows of the leg.
He sank 0.3 to 0.5 m/s from 509 m to 484 m with the collective at −0.196; when IAS drifted to
60.1 to 60.3 km/h (260 s to 280 s) the collective rose at about 0.005 /s to −0.306, the height came
back, and that is also what released the stalled "speed 40". The 80 km/h rest was clean only because
IAS 80.05 km/h is just over the fade's top.

## Why the bench tests and the toy missed it

- **The toy always knows the stop.** `aircraft-layer/tests/one_law_toy.lua:687`:
  `m.pedal_ceiling_positive = p.slow.stop` on every step. Every bench test (ck) to (cw) flies with a
  pedal estimate. (ck)'s bench flies exactly this flight's case (120 km/h to a goal of 40 km/h) and
  passes for that reason.
- **Every direct test supplies 0.678** (`test_flight_law_one_lua.py:6907`, `:6958`, `:7091`, `:7342`),
  the value the seam was assumed to deliver.
- **(ct) tests the stop missing, but for 2 s at most, and asserts the fault as correct**: commands
  finite, no hand-back, "the speed-up does not fire" (`:7255` to `:7290`). It does not look at height.
- **No test drives the seam.** `test_flight_control_one_law_seam.py` never touches
  `pedal_ceiling_positive`; nothing builds `measured` from a fresh `fc_pedal_ceiling = {}` and hands
  it to the one law. The false comment at `flight_control.lua:5890` was what stood in for that test.
- **The toy cannot show a deadlock of this shape as long as the trigger works**: (cs) and the
  `sink_room` counterfactual test the pedal line and the speed-up together, never the line without
  the trigger.

## Tests that would have caught it

1. **Seam test:** through `flight_control.lua`'s real path with the ceiling never learnt, the one law
   at 40 km/h: `ped_left` is a number (seed less pedal) and `ol_lim` is not `ped`.
2. **Toy, stop unknown for the whole run:** the rest ladder 150, 100, 80, 60, 40, 0 km/h with
   `pedal_ceiling_positive` nil throughout: height inside 10 % at every rest. (Fails today at 60 km/h.)
3. **No-exit property:** for the pedal line at 0 with the height under its band and sinking (pedal
   known on its stop, and pedal unknown): within `yaw_out_s` plus a margin either the collective
   rises or the speed-up has fired. Also with the floor's need binding.
4. **Player's speed-up with the pedal line closed:** "speed 100" from 40 km/h with the raise at 0: the
   nose goes down and the speed rises (catches 3a).
5. **Goal reversed while the plan waits:** speed plan stopped 3 m/s ahead going down, goal set above:
   the plan moves toward the new goal within 1 s (catches 3b); the same for heading.
6. **Change (ct)'s assertion** once the meaning of "missing" is decided: it currently pins the
   trigger-off half of the trap.

## Not diagnosed, seen in passing

Heading held 356° against a goal of 0° through the whole slow end (`ol_ref_hdg` 0.0, `psi` 356.1°,
`ol_psi_s` 351.95°, `ol_beta_rest` 18.8°, `ol_yaw_star` +2.4 °/s asked and not flown). Row B1 allows 2°.
It may be the steered heading's sideslip offset not fading with λ as D14-5 says, or the hover pedal
term starved; it needs its own look and is not part of the descent.
