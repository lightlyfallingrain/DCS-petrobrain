# BL-B154: one flight law for mode 1 (plan)

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its controls and
its flight law are simulated game systems; nothing here touches real hardware.

Architect pass, 2026-12-04, on `feature/bl-b154-one-law` at `0533f111`. Design and plan only; no product code.
Specification: the user's words in `docs/acceptance/2026-12-03-sortie-feedback.md` from "Step back" to the end;
`explore-notes.md`; `alignment.md` (OL1 to OL22, findings 1 to 7, "Settled by the user"). Analysis: `inventory.md`.
Every number is marked **measured** (read from a log by a scratch script, this pass or the inventory),
**inferred**, **first cut** (no measurement yet), or **existing** (already in `flight_profile.lua`).

**Amendment 1, 2026-12-04** (architect pass on `feature/bl-b154-one-law` at `9907eace`, before the plan check). The
user answered the first diagrams with a physics clarification (*"How the lift vector turns the airframe"* and *"Speed
vector is attached to CG"*, both verbatim in the feedback file), and two places in the design missed earlier words.
What changed, and where:

| Change | Where | The user's words it answers |
|---|---|---|
| The effect matrix is built from the physics structure, with measured sizes filled in, and is no longer a fixed table | new 1.0; 1.7 rewritten | *"the lift vector law must control the lift vector in order to conrol the forces it effects on the airframe and the airframe pivots around its CG"* |
| A collective movement in **either** direction is met by stick and pedals moving with it by what is expected in the present state, then corrected from what is measured | new 1.7a; section 4 rows; Diagram 2 | *"I correct simultanously with cyclic and pedals by what I expect is needed. Then I observe and correct"*; *"raising collective as well"* |
| Control left changes the collective ceiling, the pace and the shares continuously; the 0.5 and 0.3 steps are gone | 1.2, 1.8; Diagram 3 | *"within them, things are fluid and changing"* |
| A fixed order of rows at a stop becomes weights by control left | 1.8 | *"The axis ... most in danger of becoming out of control is priority. What is in control/stable gives."* |

Superseded text stays in place, marked **Superseded 2026-12-04**. Superseded diagrams are in the appendix at the end.
The log checks behind the amendment are in section 6, "Amendment 1: what the log check showed". U63 to U67 are
unchanged and still open; the amendment adds no decision.

**Amendment 1a, 2026-12-04** (same pass, at the main loop's follow-up). Three entries that section 8 had flagged and
left are settled, because they are the same kind of thing: the pedal's expectation against speed (1.7a), the rotor RPM
and blade stall ceilings as lines in the same form as control left (section 3, Diagram 4), and control left with no
sign test, using the law's own wanted rate (1.8). `d_down` stays a measured asymmetry and the constants table says so.

**Amendment 2, 2026-12-04** (architect pass on `feature/bl-b154-one-law` at `f9199cab`). The user answered Diagram 2 and
U63 to U67 (verbatim in the feedback file, "Gradual collective, rotor RPM" and "Gradual on every axis; U63 to U67").
What changed, and where:

| Change | Where | The user's words it answers |
|---|---|---|
| The collective moves at one gradual pace, 0.2 /s, up and down. No faster lowering when the stick runs out | new 1.11; 1.8; section 3; Diagrams 2, 3, 4 | *"Petrobrain should aim for gradual collective movements"*; *"lowering gradual as well. Let's not yet add the protective exception, only if flights show we need it"* |
| The rotor RPM line reads where the RPM will be in 1 s, not only where it is. A second line of the same form on the high side (101 %) bounds the lowering | 1.11; section 3 | *"collective is not bound by cyclic only, but also by the engines capability to maintain rotor RPM"*; *"The RPM limit looks ahead." -> OK* |
| Rotor RPM calibration is confirmed (gauge % = argument 42 x 110, 2026-11-25). Every "unconfirmed" is gone, and Stage 0 corrects the stale code comment | section 3; section 7 | *"this was measured during BL-16, there's supposed to be a note written down about that"* |
| Every control and every wanted rate has a stated bound with its unit and source. No path moves a control by more than 0.05 of its scale in one step | 1.11, "Every bound in one table"; 1.2, 1.4, 1.6, 1.8 | *"All the axises should really move gradually, that is what the S-curves are about. Some can be faster that others, but instantanous large changes are unrealistic and would cause jerky flight behaviour."* |
| Nose limits −20° to +20°. Wanted nose rate at most 6 °/s (first cut, pending the user's word), changing by at most 8 °/s² | 1.6; 1.11; section 3 | *"Nose between +-20 deg. For nose movement 10 deg/s is a lot ... a correction then is fighting a lot of momentum"* |
| U63, U65, U66, U67 answered yes; U64 answered except the nose rate. New: U68 (the nose rate), U69, U70 | Decisions | *"as recommended"* |

Where the user's words pull against an earlier decision is listed in 1.11, not chosen silently. Superseded text stays in
place, marked **Superseded 2026-12-04 (amendment 2)**. The log checks are in section 6, "Amendment 2: what the log check
showed". **Units:** for a control, "/s" is cockpit units per second on the control's −1 to +1 scale (full travel is 2.0),
so 0.2 /s is a tenth of the full travel per second.

**Amendment 2c, 2026-12-04** (main loop). The user: *"The abnormal case - instead of planning options for recovery,
let's plan how not to end up in abnormal case. Recovery from abnormal situations is out of scope."* and then *"in
abnormal attitude, VRS, hand back control immediately and say it aloud"* (verbatim in the feedback file, "Prevent, do
not recover" and "Abnormal attitude or VRS: hand back").

| Change | Where |
|---|---|
| The plan prevents; it does not recover. Stage 1's go/no-go is on prevention (a sortie 15-like raise never reaches the abnormal state); the lowering half of the control-left line stays as the end of one continuous line, with no tests, replays or decisions built around it as a rescue | section 7, Stage 1; section 3 |
| **In an abnormal attitude or in vortex ring state the new law hands back control at once and says so aloud**, with the existing urgent hand-back line ("You have controls!", `body-layer/src/belief/flight_authority.py`), and makes no recovery. The thresholds are U71 (first cuts below) | section 3, new row; Decisions (U71); Stage 1 card |

**Amendment 2b, 2026-12-04** (main loop, on `feature/bl-b154-one-law` at `563f1e0a`, after the plan check). The user
answered amendment 2a's two questions (verbatim in the feedback file, "Engine factor start, top pace use"):

| Change | Where | The user's words it answers |
|---|---|---|
| With the engines spooled down a raise starts at **0.2 /s**, not 0.1 /s, and the allowed pace rises to 0.4 /s as engine RPM comes up to 86 %. `f_max` 4 → **2**: the factor is 1 at 86 % engine RPM and above and 2 at 83.5 % and below. A first value; the flight shows how it works | 1.12 formula; constants; bounds table; section 4 row; test (r); Risks | *"use 0.2/s as starting value, test flight shows how it works. As engine RPM spools up, faster rate is allowed."* |
| Every collective movement may use the 0.4 /s top pace; the shaping asks only what a change needs. This confirms 1.12 as written: there is no pace below 0.4 /s anywhere as a rule; the 0.2 /s of an ordinary height change is what its S-curve asks, not a limit | 1.12 (no text change) | *"everything free to use 0.4/s, but only us what is needed, not all changes need max rate"* |
| The plan check's question (the backstop lowering at 0.4 /s, not 0.8 /s): toy test (o) with the backstop in it is a **stated go/no-go before Stage 1 flies** (main loop's recommendation; the user did not object) | section 7, Stage 1 | plan check, `alignment.md` 2026-12-04 |

**Amendment 2a, 2026-12-04** (architect pass on `feature/bl-b154-one-law` at `93abe34d`). The user answered amendment
2's questions (verbatim in the feedback file: "Overspeed, nose rate, flying questions", "Collective pace 5 s, U69, U70,
diagrams OK", "Cyclic pace"). What changed, and where:

| Change | Where | The user's words it answers |
|---|---|---|
| The collective's top pace is 0.4 /s, stop to stop in 5 s, up and down (was 0.2 /s, 10 s). An ordinary height change still asks about 0.2 /s; the top pace is for several demands at once and for a climb the ground needs | new 1.12; 1.8; sections 3, 4, 5, 6, 7; Diagrams 2, 4 | *"small corrections and gradual changes, 0.2/s sounds reasonable"*; *"10s for 100% does sound very slow though. 5s is better."* |
| No rotor RPM line on the high side. Amendment 2's 101 % line is withdrawn everywhere | 1.12; 1.4; sections 3, 4, 5, 6, 7; Diagrams 2, 4 | *"no, not a problem in DCS simulation."* |
| The rotor RPM line takes engine RPM as an input: a raise is counted for more as engine RPM falls below 86 % (up to 4 times at 78.5 % and below). The engines' spool line is withdrawn from the new law; this replaces it | 1.12; sections 3, 4, 5, 6; Diagram 4 | *"no special rule, let the rotor RPM law handle. Rotor RPM rule must take the engine RPM value as input ... a collective increase would have a far greater affect on rotor RPM than when engine RPM is normal/high."* |
| Stick and pedals: a change he asks for moves them gradually (about 0.75 s), a correction is small and immediate. No limit on how fast the stick itself may start moving; 1.5 /s and 0.8 /s stay as the fastest | 1.12; sections 5, 6 | *"I typically do many fast and small corrections while larges movemnts are more gradual."* |
| U68 (nose rate 6 °/s), U69 (same pace for ground), U70 (no special rule) answered. Nothing is open | Decisions | *"6 deg/s - OK"*; *"U69 - see above"*; *"U70 - no special rule"* |
| Recorded: the lowering feel matches; all four axes are linear in the user's DCS setup; the reference flights were in snowfall at −10 °C and are taken as valid | 1.12 | *"lowering feel - that is acceptable"*; *"all linear in my setup"*; *"Presume data is valid for normal flight."* |
| Diagrams approved (*"Diagrams OK"*). Diagrams 2 and 4 carry small edits for the three changes above | Part 1; appendix note | |

Every number sized off 0.2 /s is re-derived in 1.12, old beside new. Superseded text stays in place, marked
**Superseded 2026-12-04 (amendment 2a)** or **Withdrawn 2026-12-04 (amendment 2a)**. Where an answer pulls against an
earlier decision, 1.12 says so. The log checks are in section 6, "Amendment 2a: what the log check showed".

**Amendment 3, 2026-12-04** (architect pass on `feature/bl-b154-one-law` at `e171a8fc`). Stage 0 is flown, twice, and
analysed (`stage0-analysis.md`; the flights are `docs/acceptance/2026-12-04-bl-b154-stage0-debug-flight.md` and
`docs/acceptance/2026-12-04-bl-b154-stage0-flight2.md`). The user answered U72 to U74 with *"as recommended."* and,
asked whether the second flight or the build should come first, *"flight available, proceed"*. **Stage 0 is a go on
every criterion. Stage 1 may be built as this amendment leaves it.** What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **Stage 0's verdict: go.** Written steps are inside 0.7 to 1.5 of the matrix at 1 g and at 1.4 g for stick, roll stick and collective; delay 0.11 to 0.19 s; 26 law steps per second | new 1.13; section 7, Stage 0 row and "Measured first"; Diagram 6 | measured, both flights |
| The load term on the cyclic cells stays (`b_p`, `b_r`). The stick cells are not rescaled. The "law-flown gap" is closed | 1.13; 1.7; Risks | measured: the stick is 28 to 50 % stronger at 1.4 g than at 1 g |
| The lift cell is 6.5 m/s² per 1.0 times the cosines of bank and nose (was a fixed 5.5) | 1.13; 1.7; constants | measured: 6.2 to 7.0 at 1 g level, 4.5 to 4.6 in a 43.6° bank |
| The stick that goes with a raise: `rho_s` gets a 275 km/h point, **0.37**; the level angle of attack table is this aircraft's as flown; the nose effect turns round 4.5° above the level angle (`alpha_span`, replacing `alpha_0` +2°); the state factor's top 1.5 (was 2). The airframe's own nose moment stays out, for good | 1.13; 1.7a; constants; Diagram 2 | measured: a stick going in with the raise held the nose at 275 km/h; the same raise while sinking put the nose down |
| The instability is a **high-collective** thing (0.85 and above, under load, from 200 km/h up), not a speed. Measured growth recorded | 1.13; 1.10 | measured: three pitch-ups, flight 1 |
| The engine factor keeps its first values (86 %, 2.5 %, 2). Confirmed at 78 % engine RPM | 1.13; 1.12; Risks; U75 | measured, flight 2; the user: *"use 0.2/s as starting value, test flight shows how it works"* |
| The law step is 0.038 s, not 1/30 s. Every pace is a rate times the step's own time; every window is said in seconds | 1.13; 1.1; 1.11; constants | measured |
| **Hand-back also on yaw rate beyond 40 °/s for 2 s** (U73, first cut) | section 3; U71's list; Co-moving Fields; tests | the user: *"as recommended."* |
| **No new rule for high collective** (U74). Stage 1's bench gate, toy test (o), replays the three measured pitch-ups first, and takes two more cases | section 6, tests (o4) to (o6); section 7, Stage 1 | the user: *"as recommended."* |
| **Stage 1 may be built** (U72). The flight it was waiting on is flown | section 7; Decisions | the user: *"as recommended."* |
| The pedal's effect and the collective's torque are about twice the table. Marked; not used on yaw acceleration before Stage 7 | 1.13; 1.7; constants | measured, both flights |
| Today's law overshoots its own bank in a turn roll-in (31 °/s: 10.5° past). Recorded; the new law's roll-in gets a bench case and a card reading | 1.13; section 6, test (u); section 7 | measured, flight 2 |
| The replay tool reads the debug API's steps as well as the step aid's | section 6; section 7 | flight 1's steps were invisible to it |
| New: **U75** (the engine factor after the flight) | Decisions | |

Superseded text stays in place, marked **Superseded 2026-12-04 (amendment 3)**. The numbers in force are in 1.13.
Scripts and tables behind them: `stage0-analysis.md`, sections 1 to 6 (flight 1) and F1 to F7 (flight 2).

**Amendment 4, 2026-12-05** (architect pass on `feature/bl-b154-one-law` at `b6bbdeb2`). The law has flown once
(`docs/acceptance/2026-12-05-bl-b154-values-flight.md`; flown from `test/bl-b154-flight-values` at `9a455e51`, the
bench candidates of `bench-stage1-remedies.md` switchable in flight). Design only; no law code is changed by this
pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| Pitch rate gain **1.5 /s**, its own number (`k_rate_pitch`); roll keeps 4.0 /s | new 1.14 (1); 1.6; constants | measured in flight: 4.0 /s circles the stick ±0.25 at 1.1 Hz, 2.5 /s ±0.05 at 1.3 Hz, 1.5 /s ±0.001. The user: *"about still, acceptable."* |
| The floor's bound may ask downward (`a_lo`) | 1.14 (1); 1.3; section 3 | the plan's `max(a_u*, a_need)` never stopped a climb (bench); flown: a 3.4 m/s climb at the take was level in about 4 s, 100 m up and down within 5 m |
| The generator brakes by its own stop distance | 1.14 (1); 1.2 | flown both ways on one turn: the square-root line swung ±35° with a 28 s period |
| **A reference waits by slowing its own clock, and never takes the aircraft's rate** (D4-1) | 1.14 (2a), (3); 1.2; Diagram 8 | measured: every step of 20° to 25° in the wanted bank, and the 43° past the goal, is the lead bound handing the reference the nose's rate |
| **The bank steers the speed vector's heading; the pedals bring the nose to it** (D4-2) | 1.14 (2b), (3); 1.3; Diagram 8 | measured: the nose is 4° to 10° off the speed vector in a turn and answers the bank 2 to 3 s late; the user's physics of 1.0 |
| Yaw's two numbers are found in flight, not designed here (D4-3) | 1.14 (2c), (3) | the toy has no yaw; the ball stayed 0.1 to 0.3 out through each turn |
| The trace carries the references (D4-4) | 1.14 (3) | this diagnosis had to infer them |
| Bench tests re-based on 1.5 /s; new tests (y) to (ac) | 1.14 (1); section 6 | bench at 1.5 /s: every case that passed at 2.5 /s passes |
| **The SAU as a stabiliser is a named later stage (6a), not built now** | 1.14 (5); section 7; Diagram 6 | the user: *"First priority is to get the Mode 1 fying to work."* |
| The hand-back at the end of the flight: no change | 1.14 (6) | the user: *"I was not paying attention and had my joystick in a bad position, that caused it. No need for actions."* |
| New: **U76** (the ordinary turn's bank limit), **U77** (what counts as on heading), **U78** (where the SAU stage sits) | Decisions | |

Superseded text stays in place, marked **Superseded 2026-12-05 (amendment 4)**. The numbers in force are in 1.14.
`bench-stage1-remedies.md` stays as the record of the bench pass; where it and 1.14 differ (the pitch gain: 2.5 /s
there, 1.5 /s here), 1.14 is in force.

**Amendment 5, 2026-12-05** (architect pass on `feature/bl-b154-one-law` at `a621321a`). Card 1 is flown
(`docs/acceptance/2026-12-05-bl-b154-card1-flight.md`; over the sea at 500 m, calm, all SAU channels off, bank limit
30°). The user (verbatim): *"5 deg overshoot is not bad, but it does cause a little bit of oscillation back and forth
before stabilizing. Acceptable, but I'd prefer S-curve without oscillation for all the alt,speed,heading goals."*
Design only; no law code is changed by this pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **The pedals move with the turn the bank is about to give** (D5-1): an expected pedal, 0.044 per °/s of turn rate at 200 km/h and 0.055 at 250 km/h, read 0.5 s ahead along the law's own wanted roll rate | new 1.15 (2), (4); 1.7; Diagram 9 | measured: in a 30° banked turn the pedals stood 0.26 right of level and came off only at 0.025 /s after the roll-out, so the nose ran 6.3° to 9.6° past. Bench (a nose the pedals move, fitted to this flight within 0.5°): 4.6° to 9.1° past becomes 0.7° to 3.7° |
| **The bank moves with the heading plan's own change on the way out of a turn** (D5-2) | 1.15 (2), (4); 1.6; Diagram 9 | measured: the heading plan ended 0.3° past, the direction of flight 2.3° to 3.5° past, because the bank trailed the wanted bank by 7.5° (about 1 s) all through the roll-out. Bench: 1.3° to 2.8° past becomes 0.1° to 0.4° |
| **The sideslip at rest is learnt only with the nose at rest** (D5-3) | 1.15 (4); 1.14 (3) D4-2 | measured: it moved from 2.0° to −0.1° and up to 2.8° in the 20 s after a roll-out, following the nose's swing |
| **Right pedal with a raise: 0.40 per 1.0 at 200 km/h, 0.50 at 250 km/h** (D5-4; were 0.24 and 0.23) | 1.15 (4); 1.7a; constants | fitted on this flight (0.40, 0.50), and the 200 to 250 km/h speed change swung the nose 4.4° off with the collective going to its stop |
| **The lift row gives 0.74 of the upward acceleration it asks for; found before anything is added** (D5-5) | 1.15 (3), (4) | measured on the 27 m climb: achieved = 0.74 × asked, 0.23 s later; that alone puts the aircraft 1.9 m past a height plan that ended 0.3 m past |
| **The speed plan eases before the collective runs out** (D5-6), behind a bench gate | 1.15 (3), (4) | measured, both flights: 200 to 250 km/h puts the collective on its stop, the sharing takes the whole acceleration away within 0.9 s and gives it back, twice: nose −14°, −4°, −14°, −7° in 10 s. The speed itself ends 0.5 km/h past |
| **"200 km/h hunts, 250 km/h holds" is not a speed difference** | 1.15 (1) | measured: the 200 km/h window began 12 s after a 27 m climb; held 40 s after any change, 200 km/h reads bank sd 0.26° and 250 km/h 0.15° |
| The seven places that follow behind: which are converted now, which later | 1.15 (5) | the user's look-ahead principle; three more places found in this pass |
| What "S-curve without oscillation" means in numbers: **U79**. The nose-down for a speed-up: **U80** | Decisions | |
| New tests (ad) to (ai); the toy gets a nose the pedals move | section 6 | |

Superseded text stays in place, marked **Superseded 2026-12-05 (amendment 5)**. The numbers in force are in 1.15.
Bench scripts kept from this pass: `bench/pedal_lead.lua`, `bench/yaw_fit.py`, `bench/height_lag.py`, and the
candidate as a diff, `bench/candidate-amendment5.diff` (a sketch for the build, not the implementation).

**Amendment 6, 2026-12-05** (architect pass on `feature/bl-b154-one-law` at `fb011bc8`). Card 2 is flown
(`docs/acceptance/2026-12-05-bl-b154-card2-flight.md`; the law of 1.15 at `3d53c1ef`, over the sea at 500 m, calm,
all SAU channels off, bank limit 30°). Turns, holds and speed changes met the go. The two 100 m height changes did
not: 3.7 m and 2.8 m past against 2 m. The user (verbatim, in full in the flight file): *"1 - yes. 2 - no, DCS does
not simulate rotor overpeed adverce effects. ... 3 - yes. If the aircraft lags behind the S-curve, do not overcorrect,
instead shift the S-curve end time forward so that it matches what the aircraft is giving. ... This must not cause lazy
changes where reaching a goal is overly slow, but aligning the curve to what the aircraft cna actually provide,
dynamically in the air."* Design only; no law code is changed by this pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **The lift row's shortfall is found: the aircraft loses 0.50 m/s² of upward acceleration for every 1 m/s of vertical speed, and the toy had no such loss.** With it, the toy repeats the flight: 0.81 of the asked acceleration (flown 0.78), 3.0 m past (flown 3.7 m) | new 1.16 (1), (2); 1.15 D5-5 | measured, three height changes on two flights: 0.50, 0.50, 0.54 m/s² per m/s. Bench: the law as built on the toy with that loss |
| **Both overruns happen while the plan brakes**, with the aircraft's vertical speed 0.6 to 0.7 m/s above the plan's for 13 s. A waiting plan cannot cure that part; an aircraft that gives the braking it is asked can | 1.16 (1) | measured: the aircraft gains 7.8 m (climb) and 9.3 m (descent) on the plan during the brake |
| **The lift row counts the lift the vertical speed is about to take** (D6-3): it asks for the wanted upward acceleration times 1.2 at 200 km/h | 1.16 (4); 1.7; constants | bench: delivery 0.97 to 1.00, 0.2 to 0.3 m past; still inside 2 m if the true loss is 0.3 or 0.7 m/s² per m/s |
| **The height plan waits on height, 5 m, as the speed and heading plans already wait on their own value** (D6-2). It waited on the climb rate with a 2 m/s lead, which is why it never slowed, and which can stop it for good | 1.16 (1), (3); 1.14 (3) D4-1; Diagram 10 | measured: the climb rate was never more than 1.1 m/s (climb) and 1.4 m/s (descent) behind; the clock starts to slow at 1.6 m/s. Bench: a climb the collective cannot give stops 39 m to 57 m short for good with the clock on the rate, and arrives 0.1 m to 0.4 m past with it on the height |
| **No fixed collective floor in the one law** (D6-1). Today's law keeps it (U71) | 1.16 (5); 1.8, 1.11, 1.12 | the user: *"1 - yes"*. Card 2: the −0.5 floor gave 6.1 to 7.0 m/s against the plan's 7.8 m/s for 5.9 s |
| **No rotor overspeed guard** | 1.16 (5) | the user: *"2 - no ... Keeping it a little bit simpler."* It agrees with 1.12's withdrawal of the 101 % line |
| **Nothing is learnt in flight.** The re-timing is the clock, each step; the lift loss is a measured per-aircraft value | 1.16 (3), (6); U82 | the user, 2026-12-04: *"keep the per aircraft values. drop the idea about learing during flight and the aircraft memory."* |
| "Not lazy" as numbers: **U81**. No learning: **U82**. A sink line at 10 m/s: **U83**. A climb at 250 km/h that the collective cannot give: **U84**. The routine sink rate: **U85** | Decisions | |
| New tests (aj) to (ao); the toy loses lift to its vertical speed by default; three existing bench cases are re-based | 1.16 (7); section 6 | the 318 one-law bench cases were run on the candidate: 306 pass, 9 xfail as before, 3 move |
| The next card: height changes at 200 and at 250 km/h (at 200 km/h with the new term off and on), and turns at both speeds | 1.16 (8); section 7 | |

Superseded text stays in place, marked **Superseded 2026-12-05 (amendment 6)**. The numbers in force are in 1.16.
Bench scripts kept from this pass: `bench/lift_per_vs_fit.py`, `bench/height_retime.lua`, and the candidate as a
diff, `bench/candidate-amendment6.diff` (a sketch for the build, not the implementation).

**Amendment 7, 2026-12-06** (architect pass on `feature/bl-b154-one-law` at `7bf8f7b3`). Cards 3 and 4 are flown
(`docs/acceptance/2026-12-06-bl-b154-card3-flight.md`, `docs/acceptance/2026-12-06-bl-b154-card4-flight.md`; the
law of 1.16 at `34494f00`, over the sea at 500 m, calm, SAU off, bank limit 30°). Height changes met their go at
150, 200 and 250 km/h. Two things did not: the nose rests 4.3° short of the heading at 150 km/h, and the
150 → 250 km/h speed-up turns the nose three times. Both are narrow. Design only; no law code is changed by this
pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **The sideslip at rest has no bound of its own** (D7-1). It was held to ±3°; it is now bounded only by the sideslip it follows, and that bound goes from 15° to 20° | new 1.17 (1), (3); 1.14 (3) D4-2; Co-moving Fields | measured: at 150 km/h the aircraft rests at 7.0° to 7.3° of sideslip, the learnt value stood at exactly 3.000° through every hold, and the nose 4.1° to 4.4° short. The learning gate was open 83 % to 100 % of every hold, so the bound alone binds. The user: *"a fixed limit like this will sometimes be appropriate and sometimes cause unwanted behaviour"* |
| **The early nod is not new and not a 150 km/h thing.** Cards 2 and 3 flew the same 2.1° nod on 200 → 250 km/h; the count read it as one turn there because the acceleration ended before the nose had to go on down | 1.17 (2) | measured, four speed-ups on three cards: 2.15°, 2.15°, 2.12°, 2.16° |
| **The speed correction reads the plan where the aircraft is expected to be** (D7-3): 1.0 s behind an accelerating plan | 1.17 (2), (3); 1.3 | measured: the plan's speed runs 2.6 km/h ahead in the first 2.4 s, the correction asks 1.01 m/s² where the plan asks 0.80 m/s², and takes it back once the aircraft has caught up. Bench: 1.15° of the toy's 1.44° nod |
| **The wanted nose is counted from the nose of the acceleration's own moment** (D7-2): the forward acceleration the law reads is 0.15 s old | 1.17 (2), (3); 1.5 | measured: 0.16 s, 0.16 s and 0.11 s on three speed-ups; with the nose moving 2.8 °/s that carries the wanted nose 0.45° too far. Bench: 0.45° of the toy's nod |
| Not the cause: the sharing, the collective's stop, the speed clock, the expected stick | 1.17 (2) | measured: the share is 0, the clock 1.000, the collective at most 0.65, the expected stick under 0.001 through both speed-ups |
| A gentler start of the speed plan, and the plan's acceleration read ahead: tried on the bench, not chosen | 1.17 (2) | bench, against 1.44° as built: the gentler start leaves 0.81° to 1.76° and at its best is 1.0 s slower; the plan read ahead leaves 1.33° to 1.53° |
| New tests (ap) to (as); nothing in the existing bench moves | 1.17 (4); section 6 | the 347 one-law bench cases were run on the candidate: 338 pass, 9 xfail as before |
| After a speed change the nose comes onto the heading over about 15 to 20 s: **U86** | Decisions | |
| The next card: 150 km/h turns, 150 → 250 → 150 km/h, and the three takes Stage 1 still owes | 1.17 (5); section 7 | |

Superseded text stays in place, marked **Superseded 2026-12-06 (amendment 7)**. The numbers in force are in 1.17.
Bench scripts kept from this pass: `bench/speed_nod.lua`, `bench/rest_sideslip.lua`, `bench/accel_age_fit.py`, and
the candidate as a diff, `bench/candidate-amendment7.diff` (a sketch for the build, not the implementation).

**Amendment 8, 2026-12-06** (architect pass on `feature/bl-b154-one-law` at `9452a3e9`). Cards 5 and 6 are flown
(`docs/acceptance/2026-12-06-bl-b154-card5-flight.md`, `docs/acceptance/2026-12-06-bl-b154-card6-flight.md`; the
law of 1.17 at `0280ba54`, over the sea at 500 m, calm, SAU off, bank limit 30°). Stage 3's go is met except for
one thing: a 90° turn that ends during 150 → 250 km/h leaves the nose 8.5° and 9.6° past the goal for 30 to
40 s. It is the same cause as card 5's nose 6° off after slowing to 150 km/h. The user (verbatim): *"Yes, I agree
to functions. You are welcome to use mathematical functions to calculate values, of anything really. Function
over time or speed or any other value that produces some other value to use for control law. Highly
recommended."* Narrow. Design only; no law code is changed by this pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **The sideslip at rest is a function of speed, 256 000 / V² − 4.3° (V in km/h, taken inside 150 to 320 km/h), plus a learnt trim** (D8-1) | new 1.18 (2), (3); 1.14 (3) D4-2; 1.17 (3) D7-1 | measured, 68 holds on five cards: 6.99° at 150, 5.83° at 161, 1.89° at 200, −0.07° at 250 km/h; the function is within 0.21° rms and 0.60° at most. The form is the tail rotor's side thrust over the dynamic pressure, less the fin's share |
| **The learning trims what the function leaves** (D8-2): same gate (D5-3), same 5 s, no bound of its own. What a speed change carries is the trim (−0.6° to +0.3° on the flown holds), not the 7° | 1.18 (3); Co-moving Fields | replay over the flown traces: card 6's 8.1° to 8.6° for 28 to 31 s becomes 1.0° to 1.3° for 0 to 5 s; card 5's 6.1° to 6.9° after slowing becomes 1.0° to 1.9° |
| **At a take the function gives the sideslip at rest, unless the aircraft is at rest on that step** (D8-3; **U87**) | 1.18 (3); Co-moving Fields | measured, six level takes: the sideslip at the take was up to 12.1° from where the aircraft then rested, and the function within 0.6° of it. Bench: the nose back on the take's heading in 12 s where it took 44 s |
| Below 150 km/h the function holds its 150 km/h value (7.08°) and the trim learns the rest, as today. Stage 7's | 1.18 (2) | the fitted forms give 11° to 19° at 120 km/h; nothing is flown at rest there |
| Not built: a trim that fades with the speed; no learning during a speed change; another time constant | 1.18 (3) | replayed on five cards: none gains |
| Not this cause: card 5's 90° left turn at 150 km/h, 4.4° past | 1.18 (1) | measured: the learnt value was right; the sideslip swings 14.9° → 3.4° on the roll-out with the speed sagged to 136 km/h |
| Read, not designed on: the collective moves the sideslip at rest too (about 1.8° per 1.0 at 200 km/h) | 1.18 (2) | measured on the speed changes; its sign is not understood |
| New tests (at) to (aw); the toy's pedal-moved nose may rest at a sideslip that follows its speed, and may start with the ball out | 1.18 (6); section 6 | the existing bench cases were not run on the candidate in this pass; the build runs them first |
| What a take with the ball out should do: **U87** | Decisions | |
| The next card: card 6's rows 1 and 4 again, 250 → 150 km/h with the heading held, a hand-flown take at 150 km/h, a 90° left turn at 150 km/h | 1.18 (7); section 7 | |

Superseded text stays in place, marked **Superseded 2026-12-06 (amendment 8)**. The numbers in force are in 1.18.
Kept from this pass: `bench/rest_sideslip_fit.py` (the holds, the fit and the replay over the traces),
`bench/rest_sideslip_speed.lua`, and the candidate as a diff, `bench/candidate-amendment8.diff` (a sketch for the
build, not the implementation).

**Amendment 9, 2026-12-06** (architect pass on `feature/bl-b154-one-law` at `018961ca`). Stages 0 to 3 are flown
and meet their go. This is **Stage 4, ground**: ground ahead and radar altitude following as inputs to the one
law. Until now its only ground input was the floor under him (`a_need` from the present sink at the present
height); `tf_mode`, `terrain_binding` and `terrain_return` were constants. Design only; no law code is changed by
this pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **One ground line from the terrain points ahead** (D9-2): the lowest height of the ground under his track, now, from which an unhurried climb (4 m/s) still passes over every point ahead. One function, both ways: it rises before a hill and falls only once the ground under him has fallen | new 1.19 (3); section 3; Diagram 11 | bench, the 30 m rise sortie 14 flew at "altitude 100": 75 m lowest with no look-ahead (flown: 72 m), 91 m with the line. The form is today's `law_terrain_w_floor` geometry solved for height, not for a rate |
| **Ahead means along the direction of flight, not the nose** (D9-1) | 1.19 (3) | at 150 km/h he rests at 7° of sideslip (1.18): 1000 m ahead the nose line is 122 m beside the track, outside the 100 m the routine look-ahead reads |
| **With a height above ground set, the height plan flies sea-level height toward "ground line + set height"**, with the line's own rate read 1 s ahead (D9-4). Radar altitude enters as the ground under him. A barometric goal is bounded below by the line plus the floor | 1.19 (3); 1.2, 1.3; Diagram 11 | *"It only changes the goal the height S-curve is already following"* (section 3). Bench: reading the rate ahead is 91 m against 84 m lowest on the 30 m rise |
| **The 10 % rule is one test on the ground line** (D9-3): level over a frozen ground height while the line stays within 10 % of the set height; hold and follow differ only in the goal | 1.19 (3); Co-moving Fields | the user, 2026-11-30: *"If terrain elevation change affects desired AGL by <=10%, ignore it"*. No frame switch is left, so today's bumpless shift is not needed |
| **The floor's need looks ahead** (D9-5): the upward acceleration that puts him on the floor line over each point ahead when he gets there, beside the need from the present sink. Counted 0.6 s early for the collective's pace, and by the engine factor more with the engines spooled down | 1.19 (3); section 3; 1.15 (5) rows 5 and 6 | bench, a 60 m ridge at 250 km/h and "altitude 50": 4 m lowest with the law as built, 47 m with the need ahead. U69 and U70 stand: the same 0.4 /s, no special rule |
| **The speed the ground allows** (D9-6): when the line ahead is steeper than his climb at the speed flown, the speed goal flown comes down to the speed at which the climb follows it. **Corrected 2026-12-07 (card 9):** the set height's line never asks for more height over the ground ahead than he has over the ground under him, so a goal above him is not ground (*Superseded*: ~~the set height itself as the clearance~~, which slowed every commanded climb to 100 km/h over the sea). **As answered a third time (2026-12-08, amendment 12a, 1.22 (8) D12-9):** never below 135 km/h, the best-climb speed (`one_law.best_climb_kmh`), for the set height and the floor alike; a goal at or under 135 km/h is not slowed for ground. *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*, the 100 km/h in the sentence that follows: **As answered (U90, U91, answered again 2026-12-07):** never below 100 km/h, for the set height and the floor alike; a goal at or under 100 km/h is not slowed. *Superseded 2026-12-07 (U90, U91 answered again)*: ~~never below 140 km/h, for the set height and the floor alike; a goal at or under 140 km/h is not slowed~~. *Superseded 2026-12-07 (U90, U91)*: ~~by at most 50 km/h for the set height; as far as 100 km/h for the floor~~ | 1.19 (3); 1.4; **U90**, **U91** | the user, 2026-11-28: *"Trade speed for lift when necessary ... slow down enough to get lift, but speed delta should typically not exceed 50 km/h"*. Measured: 6.2 m/s of climb at 250 km/h (card 3), so he cannot follow ground steeper than 9 % there. Bench, a 15 % flank at 250 km/h: into the ground with no give, 26 m with the give capped at 50 km/h, 47 m without the cap. Re-run as answered (2026-12-07, 100 km/h): 46.6 m, slowest 191.5 km/h; a 25 % flank at "altitude 50" 46 / 46 / 33 m at 150 / 200 / 250 km/h, slowest 116 / 115 / 100 km/h (*Superseded 2026-12-07 (U90, U91 answered again)*: ~~at 140 km/h it ended in the ground at every speed~~) |
| **A plan whose own rate points away from its goal does not wait** (D9-7). The height clock of 1.16 took its direction from the plan's rate alone | 1.19 (2), (3); 1.16 (4) D6-2 | bench, real ground at "altitude 50": a plan stopped while sinking, under an aircraft the floor's need holds up, never ran again (135 s more than 10 % low, 16 m lowest); with the line, 1 s and 42 m |
| **The recorded terrain profiles amendment 2a asked to replay do not exist.** Only four traces carry a height above ground, and each flew 3 m to 7 m of relief | 1.19 (1), (5) | measured, every trace in `docs/acceptance/logs-2026-11-24` to `-12-01`. Replaced by toy profiles, the world model's ground along card 8's legs, and card 8's own first leg once the trace carries the ground's height |
| Today's three rate helpers (`law_terrain_w_floor`, `law_terrain_rise_rate`, `law_terrain_follow`) are not called by the one law. The relay, its parsing, its projection and every existing terrain number are shared as they are | 1.19 (4); section 5 | they hand rates to a law that adds rates; the one law needs one line its plan follows |
| Gone in the one law: the terrain trigger (V15), the ease-down after a terrain climb (V23), `terrain_return` | 1.19 (4) | the need is computed every step and is continuous; the plan's own 8 m/s bounds the way down |
| New tests (ax) to (be); the toy plant gets ground under it | 1.19 (5); section 6 | |
| New: **U88** (the design, Diagram 11), **U89** (the floor ahead protects 45 m), **U90**, **U91** (speed for ground), **U92** (2 km of look-ahead for the mountain legs), **U93** (ground he cannot out-climb) | Decisions | |
| Card 8, on real ground south and east of Polis | 1.19 (6); section 7 | the world model's ground on three headings from the start point |

Superseded text stays in place, marked **Superseded 2026-12-06 (amendment 9)**. The numbers in force are in 1.19.
Kept from this pass: `bench/ground_line.py` (the candidate functions, the toy profiles and the world-model
profiles; a plan-level bench, not the law).

**Amendment 10, 2026-12-07** (architect pass on `feature/bl-b154-one-law` at `5c7dc821`). Card 8 is flown, twice
(`docs/acceptance/2026-12-07-bl-b154-card8-flight.md`; the law of 1.19 at `ab1b3e95`, real ground off Polis).
Rows 1 to 3 met their go. Two things did not: on steep ground at 250 km/h the aircraft fell behind ground it
could have climbed (13 m lowest on a crest), and at 150 km/h the nose swung 13° to 20° inside 10 s with the
collective moving. The user (verbatim): *"approved."* (the main loop's proposal: the climb asked grows with what
the ground needs, and slowing for ground gets its own firmer pace); *"with collective changes nose swang
left/right sometimes quite a lot. That needs fixing. A few degrees is ok, here there were large swings."*;
*"avoiding terrain that is not within Petroviches capabilities remains Player's responsibility. We do need that
fix you proposed, though."*; and, during this pass: *"one idea: with smooth/normal/performance tule, terrain
avoidance would fly performance"*. Design only; no law code is changed by this pass. What changed, and where:

| Change | Where | What decides it |
|---|---|---|
| **Ground that needs it is flown at the performance end, as a blend, not a mode** (D10-0). Two values get a routine end and a performance end; the ground ahead moves each between its ends by its own function. Over flat ground and for a commanded change both sit at the routine end | new 1.20 (3); Diagram 12 | the user: *"terrain avoidance would fly performance"*; *"functions ... Highly recommended"*; *"a goal is not terrain"* |
| **The height plan's climb bound is what the ground ahead needs, at least 8 m/s, with no performance top** (D10-1; U95: *"I'd allow whatever climb the aircraft can deliver"*; only a sane-values ceiling of 25 m/s on the quotient, above anything the Mi-24P can climb; *Superseded 2026-12-07 (U95)*: ~~between 8 m/s and 12 m/s~~). The aircraft gives what its power has: the collective's lines bound it and the plan's clock (D6-2) keeps the plan within 5 m of what the aircraft gives | 1.20 (1), (3); 1.19 D9-4 | measured, card 8b: the plan's rate stood at 8.00 m/s for 35 s while the ground line ran up to 151 m above the plan (the goal 211 m) and the aircraft climbed 10 to 12.4 m/s; the plan then pulled him down at 2.9 m/s² each time the floor's need let go. Bench, the recorded ground: into the ground as built, 45 m with this alone |
| **Slowing for ground has its own pace, between 0.8 and 1.5 m/s², by how far the speed flown is above the speed the ground allows** (D10-2). The return is at the routine 0.8 m/s² | 1.20 (1), (3); 1.19 D9-6 | measured: the speed allowed fell 231 → 12 km/h in 30 s and the speed flown came down 250 → 203 km/h. Slowing from 250 to 157 km/h is worth 149 m of height; to 203 km/h, 84 m |
| **A deceleration the ground asks for is not taken away when lift is short** (D10-3). It is what lends the height | 1.20 (1), (3); 1.4; 1.19 (2) | measured, card 8b from t 318 s: with the collective at its top and the floor's need bound, the sharing took the whole wanted deceleration (share 1.0, wanted 0.000 m/s²) and the speed stood at 203 km/h for the last 11 s. 1.19 (2) named this gap and D9-6 did not close it |
| **The nose swings have two causes.** (1) **Every cockpit reading stood still** for 9.5 s and for 27 s (and for 77 s over the sea): the ball, the four control positions, rotor and engine RPM, to the last digit, while the aircraft moved. The pedals kept moving toward a ball that no longer read anything: 0.18 and 0.17 of pedal, 22° and 19° of nose. (2) With the readings live, the pedal that goes with a raise at 150 km/h is 0.28 where the aircraft needs 0.40 to 0.46, the ball loop is weakest there, and the sideslip at which the ball centres moves 7° per 1.0 of collective | 1.20 (2) | measured, card 8: seventeen swings of 4° to 9° off rest with the readings live, all at 150 km/h; one of 4.7° at 200 km/h |
| **The pedals close on the sideslip off rest, in degrees, not on the ball** (D10-5). The same firmness at every speed, from a reading that did not stand still. The ball still teaches the sideslip at rest, in level flight only (D10-7) | 1.20 (3); 1.14 (3) D4-3; 1.18 D8-2 | bench (a nose fitted to card 8): 5.0° to 5.6° off rest as built (flown 7.7° to 7.9°), 0.8° to 1.8° with this and D10-4 |
| **Right pedal with a raise: 0.45 per 1.0 at 150, 200 and 250 km/h** (D10-4; were 0.28, 0.40, 0.50) | 1.20 (3); 1.15 D5-4 | measured at rest on card 8: 0.46 at 150, 0.47 at 200, 0.43 at 250 km/h |
| **A reading that stands still is not a reading** (D10-6): the law notices it within 0.3 s, flies the controls from its own last commands, does not read the ball, and bounds the collective while it cannot see the rotor RPM. What he does when it lasts is **U94**. *Parked 2026-12-07 (U94, later the same day: "this is probably a Windows thing that Player needs to handle, not Petrovich"): not built in this amendment* | 1.20 (2), (3); section 3; Co-moving Fields | the rotor RPM line, a first-rank limit, read a 27 s old value through collective movements of 0.26 |
| New tests (bf) to (bn); the toy's ground gets a recorded profile and a speed that lends height; the toy's nose rests at a sideslip that moves with the collective | 1.20 (5); section 6 | |
| New: **U94** (readings that stand still), **U95** (the two performance values), **U96** (nose steady or ball centred in a climb), **U97** (the parked flight modes) | Decisions | |
| Card 9: the nose at 150 km/h, card 8's rows 10 and 11 again, a climb at full collective by speed | 1.20 (6); section 7 | |
| **The link to body-layer silent for more than 5 s hands back** (D11-1), for either law. With the link down he cannot be heard saying so | new 1.21 | the user: *"if connection to body layer is lost (for more than ~5 s), hand back immediately."* Card 8 flight 1 flew on unseen after Windows lost its network |
| *Parked 2026-12-08 (amendment 12a; the user: "Then maybe neither protection law is needed."; "proposal 1 and 2 accepted"): not built, kept for a later card.* **Amendment 12: the pedals' remaining travel bounds the collective** (D12-1), and **the rotor line's take-back becomes a step of 20 % of travel with checks at 1, 2 and 3 s, a slow give-back that stops where the rotor holds 89 %, and a too-high mark that lives for the present climb** (D12-2 to D12-6) | new 1.22; 1.8 (`left_yaw`); 1.11, 1.12 (the rotor line) | measured, card 9c at 100 km/h: the rotor line took back 0, 9 % and 11 % of the travel in the three break-offs; the control-left line took 41 % to 45 %, after the pedal had been on its stop for 10 s with the rotor at 88 % and the nose had gone 47° to 57° off. The user: *"I'd lower it by about 20% then recheck if RPM recovers"*; *"raise gradually to find sustainable collective value"*; *"clear that value once the current climb ends"* |
| *Parked 2026-12-08 (amendment 12a) with D12-1 to D12-7; `bench/rotor_steps.py` is kept.* New tests (bp) to (bw); the toy gets a pedal that can run out and a rotor that sags; `bench/rotor_steps.py`; card 10; new **U98** to **U100** | 1.22 (5), (6); Decisions | |
| **Amendment 12a (2026-12-08): full climbs are flown at the best-climb speed, 135 km/h, one value** (`one_law.best_climb_kmh`, D12-8). The ground's slow-down stops there, not at 100 km/h (D12-9; U90, U91 answered a third time) | 1.22 (8); 1.19 D9-6; Diagram 13 | the user: *"The root cause seems to be max climb at 100 km/h. Solution: speed 130-140 km/h. Then maybe neither protection law is needed."*; *"proposal 1 and 2 accepted / option A"*. Measured, card 9c: 100 km/h three break-offs; 140 km/h 12.3 m/s at its peak, collective never at its top, pedal 0.64 at most; 200 km/h 10.8 m/s; 250 km/h 7.3 m/s |
| **A speed floor from the ground** (D12-10, option A): with a commanded speed under 135 km/h, the speed goal flown rises toward 135 km/h by how far the climb the ground asks at the commanded speed is above the routine 8 m/s, and returns when the ground stops asking. The mirror of D9-6; the two cannot meet (each ends at 135 km/h). A commanded climb never lifts the speed | 1.22 (8); Diagram 13 | option A. Reckoned: 100 to 135 km/h at the routine 0.8 m/s² takes about 13 s and costs 32 m of height |
| **The performance end of the climb opens with speed** (D12-11): at 100 km/h the height plan asks no more than the routine 8 m/s for ground, at 135 km/h and above what the ground needs (D10-1, unchanged there) | 1.22 (8); 1.20 D10-1 | *"The root cause seems to be max climb at 100 km/h"*. Without it the plan asks the full climb before the speed has arrived |
| **What the 135 km/h bound costs**: ground of about 30 % stays inside him, 35 % does not | 1.22 (8); **U102** | bench (`bench/floor_135.py`, 10 m/s at every speed): 30 % flank 43 m to 44 m lowest with the bound at 135 km/h (44 m to 47 m at 100 km/h); 35 % flank into the ground at 135 km/h (45 m at 100 km/h, on a climb the real aircraft does not hold there) |
| New tests (bx) to (cd); `bench/floor_135.py`; card 10 rewritten; **U98** to **U100** answered; new **U101**, **U102** | 1.22 (11), (12); Decisions | |

Superseded text stays in place, marked **Superseded 2026-12-07 (amendment 10)**. The numbers in force are in 1.20.
Kept from this pass: `bench/ground_perf.py` (the recorded ground of both flights, as built against D10-1 to
D10-3) and `bench/yaw_collective.py` (the nose fitted to card 8, the law's pedals on it). Both are plan-level
benches, not the law and not the toy.

**Amendment 10a, 2026-12-07** (architect pass at `98b108cc`; design only). Found in the build: with the pedals on
the sideslip (D10-5) the trim of the sideslip at rest learnt nothing, because it learnt only with the ball
centred and a wrong trim now keeps the ball off centre; the ball then stays off centre in level flight, which
U96 (a) accepted only in a climb or a descent. **D10-8, new 1.20 (8):** in level flight the ball's offset is
turned into degrees by a function of speed (`5.8e-7 × V²` ball per degree) and the trim follows the sideslip at
which the ball would be centred, at no more than 0.5 °/s, and only while the ball's reading is live. Nothing is
learnt in a climb, a descent or a turn (D10-7's gate, unchanged). Tests (ap) and (aq) pass on the scratch
candidate; new tests (bo); card 9 gains read-outs, no new flying. No new decision for the user.

**Amendment 13, 2026-12-08** (architect pass at `a97bf591`; design only). Card 10 is flown and amendment 12a
accepted (*"1 - stop here, let's say it's done. / 2 - note and go to stage 6"*). This is **Stage 6, 250 to
280 km/h**. What the pass found, and where:

| Finding or change | Where | What decides it |
|---|---|---|
| **The 280 km/h bound is already built, in one place, for every source of a speed goal**, a take at 290 km/h and the ground's speed lift included. The blade-stall line is built and does nothing inside the bound, as designed. Values above 250 km/h exist as the tables and functions carried on | new 1.23 (1) | read in `flight_law_one.lua` at `a97bf591`; bench: a take at 290 km/h is at 281 km/h after 5.7 s, the nose 4.6° up at most |
| **The one law has never flown above 251 km/h.** All of Stage 6 is unflown | 1.23 (1) | cards 1 to 10 |
| **A small build** (D13-1, D13-2): the take stores the bounded goal (today the state keeps 290 km/h while he flies 280 km/h), one function holds the bound, the trace prints the speed goal flown. And the tests the bound never had | 1.23 (3), (4) | no test sets a goal or takes above 280 km/h |
| **A raise at 270 km/h is not Stage 0's raise at 275 km/h**: the stick goes in with the collective (flight 2's prevention), the nose is answered in under 0.2 s, the pace is bounded, nobody holds a control still. Bench: the nose moves 1.3°, control left 0.78 at its lowest | 1.23 (2) | flight 1: 47 °/s with the stick held; flight 2: within 0.9° with 0.33 of stick per 1.0 |
| **On the bench the lowering runs the stick shorter than the raise**, more with speed: control left 0.66 at 250 km/h, 0.57 at 270 km/h, 0.53 at 280 km/h | 1.23 (2), (6) | bench; never read in flight |
| Not built: the blade-stall line reading the speed ahead (nothing inside the bound reaches 295 km/h) | 1.23 (3); 1.15 (5) row 2 | bench: 280.9 km/h the highest |
| New tests (ce) to (cj); `bench/stage6_toy.lua`; card 11; new **U103** (does he say the speed on a take above 280 km/h) | 1.23 (4), (5); Decisions | |

**Amendment 14, 2026-12-11** (architect pass at `7ca423f4`; design only). **Stage 7, slow flight and hover**,
from the explore answers of 2026-12-11 (*"The older law (on 'main' branch) did hover and slow speed behaviour
well. Use that as reference."*). What the pass found, and where:

| Finding or change | Where | What decides it |
|---|---|---|
| **The one law flies slow flight and hover with today's law's content, each piece behind the same λ (25 to 80 km/h of forward ground speed).** No second law, no blend of two laws' outputs, no hover mode | new 1.25 (1); Diagrams 14, 15 | the user's direction; read in `flight_control.lua` and `flight_law_one.lua` at `7ca423f4` |
| **The yaw row and `left_yaw` promised for Stage 7 are not built** (Decision REVISED): today's hover yaw loop is carried as pedal movements. A yaw row only if card 12 shows the loop too slow | 1.25 (1); 1.7, 1.8 | no pedal effect measured under 150 km/h; today's loop passed in flight |
| **`min_take_ias_kmh` meant three things.** The speed goal's lower bound becomes 0 km/h; the climb-by-speed ramp keeps 100 to 135 km/h under its own name; the take seam keeps the constant until card 12 part B has its go | 1.25 (3) D14-1 | read: `flight_control.lua:5961`, `flight_law_one.lua:656`, `:699` |
| **Right pedal left becomes a line on the collective's raise under 60 km/h, fading out by 80 km/h** (the parked D12-1, for slow flight only) | 1.25 (3) D14-7 | today's law grades a hover climb by pedal left; hover pedal left is 0.118 with the stops off (measured) |
| **Pedal out: the speed goal becomes 60 km/h, straight ahead, said aloud.** Today's law cannot do this in a commanded hover (its speed-up never passes the commanded speed) | 1.25 (3) D14-8; Diagram 16 | the user's answers 3, 4, a, b |
| **The adjustable pedal stops are already switched off at every take and on at every hand-back** by body-layer's sequences. One test and one card row are added | 1.25 (3) D14-10; Diagram 17 | read: `controls-to-petrovich.md:22`, `controls-to-player.md:19` |
| **As built, the heading plan's jerk at rest would be 195 °/s³** (a division by a speed floored at 1 m/s). Closed by the blend | 1.25 (3) D14-5 | read: `heading_row` |
| **The hover-command questions of 2026-11-29, read off today's law:** mode 1 has no hover words at all; four questions have no answer there and stay with `[[BL-B144]]` | 1.25 (5) | read: `rules/actions.py:310` |
| New tests (ck) to (cw); the toy gets a ground speed, a tail and a pedal stop; card 12 revised as a comparison of the two laws; new **U104** to **U106** | 1.25 (6), (7), (11); Decisions | |

**Amendment 15, 2026-12-11** (architect pass at `9e751bcd`; design only, a fix amendment). Card 12 part B
missed row B1 at 40 km/h: he sank 220 m at 2.1 to 2.6 m/s with the collective still
(`docs/acceptance/2026-12-11-bl-b154-card12-flight.md`, `diagnosis-card12.md`). What the pass found, and where:

| Finding or change | Where | What decides it |
|---|---|---|
| **The learnt right pedal stop is empty until the pedal has once been pinned, and the one law read "empty" as "pedal on its stop".** The seam now gives the stops-off seed (0.678), as today's law does for itself; a stop the law still cannot read means "no pedal content", for the line, the trigger and the hover turn alike | new 1.26 (2) D15-1 | read: `flight_control.lua:5893`, `:1772`; trace: `ol_ped_left` empty on 9975 of 9975 rows |
| **A pedal "no raise" never stands alone.** With the line refusing a raise and the sink past its bound by speed, the height under its 10 % band and sinking, or the floor binding, the speed-up for control fires within 0.2 s (the nose clause keeps 1.0 s) | 1.26 (2) D15-2; Diagram 18 | the user's answers 3 and 4; "Sane values, always" |
| **The raise is not released for height or sink.** For the floor it is a question: **U107** | 1.26 (2) D15-3; Decisions | the user's ranking; their words of 2026-11-28 |
| **Any speed-up keeps its forward share while the pedal line is the limit**, the player's included | 1.26 (2) D15-4 | trace: `ol_slack_f` 1.0 and `ol_a_f` 0 under "speed 100" |
| **The speed plan and the heading plan do not wait while their own rate points away from the goal** (the height plan's release, D9-7) | 1.26 (2) D15-5 | trace: `ol_ref_spd` 8.35 m/s for 11 s under a goal of 27.8 m/s |
| **The heading stood 4° to 4.5° left of its goal at 60 and 40 km/h because two pedal integrators balanced each other**: the sideslip at rest stayed at its 80 km/h value (18.8°) while the drift hold took the real sideslip to 2.4°. One function, `λ × sideslip at rest`, read by the steered heading, the pedals and the drift hold | 1.26 (2) D15-6 | trace: the balance closes to three digits at both speeds |
| New tests (cx) to (dd); the toy can fly with no learnt stop; card 12 gains read-outs, rows unchanged; new **U107**, **U108** | 1.26 (4), (5), (8) | |

**Amendment 16, 2026-12-14** (architect pass at `937f55ef`; design only). **Stage 5, breaks**, from the
user's four answers of 2026-12-14 (`explore-stage5.md`). Card 12 closed Stage 7. What the pass found, and
where:

| Finding or change | Where | What decides it |
|---|---|---|
| **The one law already flies a break as targets** (the simple break is shared code): 40° of bank, the break pace, 200 km/h, level. Stage 5 is four changes to those targets and to the break's row of the slack table, not a new mechanism | new 1.27 (1); Diagrams 19, 20 | read: `flight_control.lua:1112`; `flight_law_one.lua:1005`, `:1437`, `:1519`, `:2478` |
| **When power runs short the height gives first, then the bank; the speed is not given** (Decision REVISED, of U65's "bank first"). One pure function, "height to spare" from 0 to 1, sets the break's slack row; there is no step between height giving and bank giving | 1.27 (3) D16-2, D16-3; Diagram 21 | answer 1 |
| **A break's speed goal is the set speed goal, raised to 200 km/h if lower, at most 280 km/h** (U110, 2026-12-14: *"keep the current set speed goal"*; with no set goal, the larger of 200 km/h and his speed now) | 1.27 (3) D16-1 | answer 2 |
| **Both floors hold.** In a break the floor in force is 100 m above ground (called lower: 10 % under the height he had), never under the ordinary floor. It is the existing floor input, not a break rule. The strict xfail at 60 m is today's law's and goes with it; the one law has its own test with no xfail | 1.27 (3) D16-4; Diagram 22 | answer 3 |
| **At the end he holds the height he has** (Decision REVISED, of U62's "goals stand", for the height): as built he would climb back to the entry height. The speed goal stands | 1.27 (3) D16-5 | answer 4 |
| The bench enters the regime of 1.13 on purpose before the card ((o4) P1 again at 200, 250 and 280 km/h) | 1.27 (5) (dm) | amendment 3; 1.13 |
| New tests (de) to (do); the toy gets a collective top; card 13; new **U109** to **U114** | 1.27 (5), (6), (10); Decisions | |

**Amendment 17, 2026-12-15** (architect pass at `1317907a`; design only). **Stage 8, removal**, at the user's
word (*"1 - yes, on to stage 8"*). Cards 12 and 13 closed Stages 7 and 5; Stage 6a was not triggered. What the
pass found, and where:

| Finding or change | Where | What decides it |
|---|---|---|
| **The one law flies every take; there is no flag file and no second law.** A take with no law to fly it is refused through the existing refusal, with nothing new to hear | 1.28 (2), (3); Diagram 25 | OL22; section 5 |
| **Today's law is 30 functions and about 2950 of `flight_control.lua`'s 6966 lines** (the plan said about 1200), and 86 of the profile's 154 top-level values. What stays is the frame loop, take and hand-back, the estimator, goals, the pedal-stop and write-bias learners and the output stage | 1.28 (1) | counted this pass |
| **Existing tests must be rewritten, not only deleted.** 356 tests fly today's law and go. About 120 tests of the shared code run with today's law flying underneath and are re-seated on the one law | 1.28 (1), (5) | escalation rule |
| The bench gate is the one law's own control writes through the whole frame loop, recorded before the first deletion and bit for bit after every commit | 1.28 (5) | the seam's digest, turned round |
| `min_take_ias_kmh` goes, and the `slow` switch has to go with it (its off form is "the one law does not fly under 100 km/h") | 1.28 (2) | 1.25 D14-1 |
| **The count of values goes up, not down**: about 160 when this began, about 220 after the removal. The 114 rules are what is redone | 1.28 (2), (7) | counted this pass |
| Card 14 is short: the take with no flag file, the three things that must be kept, and the rows no card has flown on the one law | 1.28 (6) | OL21 as the user narrowed it |
| New **U115** to **U118** | 1.28 (9); Decisions | |

---

## Part 1: for the pilot

### Goal

Petrovich flies with one law: from the speed, height and heading you asked for he works out how the lift
vector and the yaw force must change, and moves all four controls together by small corrections against what
the aircraft is actually doing; limits and ground are numbers that law is given, not separate rules.

### What changes in how he flies

Today he computes where each control should *be*, from angles and slow trims, and about a hundred side rules
catch what that gets wrong. In the new law he computes how much each control should *move*, every step, from
the difference between the acceleration he wants and the acceleration he measures. A collective movement is
solved together with the stick and pedal movement that balances it. Nothing is remembered from one
manoeuvre to the next: where the controls rest is simply where they are when nothing needs to change.

### What you will notice

- **Collective, stick and pedals move together, both ways.** On a raise the stick goes forward and the right pedal
  goes in with it, not after the nose has started. On a lowering the left pedal goes with it, and the stick moves
  by what is expected in that state: a little aft out of a climb, almost nothing from level at first, then forward
  as the sink builds. After that he corrects from what the nose actually does. *(Amendment 1. Superseded
  2026-12-04: "On a lowering the pedals go with it and the stick follows the nose within a tenth of a second.")*
- **The collective moves gradually, up and down (amendments 2 and 2a).** At most 0.4 /s: stop to stop in 5 s, a
  raise of 0.5 in about 1.3 s. An ordinary height change asks about 0.2 /s; the top pace is reached when several
  things ask at once or the ground needs a climb. In the reference flights 89 % of your 265 raises and 97 % of your
  265 lowerings peak at or under 0.4 /s (measured). A raise slows while the rotor RPM is heading for 88 %, before
  the RPM gets there. With the engines spooled down (after a descent with the collective low) a raise starts more
  slowly: about a third of the pace at 80 % engine RPM, the full pace again as the engines come up through 86 %.
  There is no faster lowering when the stick runs out, and no limit for the rotor running fast.
  *(Superseded 2026-12-04 (amendment 2a): "At most 0.2 /s, a tenth of its full travel per second: from a cruise
  setting to full takes about 2 to 3 s", "71 % of your 265 raises and 78 % of your 265 lowerings peak at or under
  0.2 /s", and "a lowering slows as the RPM heads for 101 %".)*
- **The nose moves calmly (amendment 2).** Within −20° to +20°, never asked to move faster than 6 °/s (U68,
  accepted), and that rate builds and fades at 8 °/s²: a 10° change takes about 3 s, and stopping it takes 0.75 s and
  about 2°. A nose that moves when it was not asked to is still corrected quickly.
- **Stick and pedals: small corrections quick, larger movements slower (amendment 2a).** A change he asks for moves
  the stick over about 0.75 s: a 10° nose change is about 0.14 of stick, fastest near 0.5 /s. Your own stick
  movements of 0.1 to 0.2 last 0.84 s and peak at 0.39 /s (measured). A correction of what the nose does unasked is
  small and immediate. Nothing delays the start of a stick movement, because at 250 km/h that delay is what the nose
  cannot afford. 1.5 /s (stick) and 0.8 /s (pedals) stay as the fastest he ever moves them, your own fastest.
- **A firmer stick when the aircraft is loaded.** The same stick movement turns the nose harder at 1.5 g than at
  1 g (measured, below), so in a pull or a steep turn his stick movements are smaller for the same correction.
- **No nose kick on a raise at 250.** In sortie 15 the stick sat 0.15 to 0.2 aft of where it needed to be for the
  first 0.8 s of the raise (measured). That lag is what the new law removes.
- **Quiet hands in steady flight.** The controls should be nearly still when level, with small quick corrections.
- **Changes start and end softly, all at once.** "Altitude 300, speed 250, heading 090" is one blended manoeuvre.
  A new command mid-change continues from what he is doing, with no step.
- **When power runs short he gives a little of what is steady.** Holding 250 and climbing, speed may sag up to
  10 % (25 km/h) and comes back. Heading hold does not give.
- **When controls run short the collective rises more slowly, stops, then comes down, with no step between.** The
  less stick and pedal he has left to stop what is going wrong, the slower the collective may rise; with less
  still it comes down. You would see a raise ease off, not a pause and not a kick. *(Amendment 1. Superseded
  2026-12-04: "the collective stops rising, then comes down. You would see a raise pause or ease".)*
- **Ground avoidance looks the same as an ordinary climb, just prompter.** Nothing else changes character while it works.
- **Nothing new to hear.**
- **What may be worse at first:** height and speed holds may be a little looser than today until the values are
  tuned from flights; the pedals at speed are the least changed part and the right yaw at level-off may persist
  until Stage 2.
- **What will be slower than today (amendments 2 and 2a).** Today's law moved the collective up faster than
  0.4 /s for 0 to 2.7 % of the time in the logged sorties and down faster than 0.4 /s for 0 to 2.6 %, and the nose
  faster than 6 °/s for 0 to 12 % (measured). So a climb, a level-off and a speed change each begin more gently, and
  150 to 250 km/h takes about 22 s where it took about 20 s (inferred: the nose takes about 3 s to come down 10°
  where it took about 1.5 s; the collective's pace does not enter this number). A climb that the ground needs builds
  at the same collective pace (U69, answered), and after a descent with the engines spooled down it starts more
  slowly than today's law starts it (1.12). *(Superseded 2026-12-04 (amendment 2a): "faster than 0.25 /s for 0 to
  7 % of the time".)*

### What you must do

**Amendment 17, 2026-12-15 (Stage 8, removal), in place of the items below:**

1. Look at **Diagrams 23 to 25** (1.28 (3)) and answer **U115** to **U118** (1.28 (9)). The build's first
   three commits do not wait for them.
2. Then the build (1.28 (5)), its review and the plan check, and **card 14** (1.28 (6)), branch
   `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root. **Delete
   `Saved Games\DCS\Scripts\aircraft_layer_one_law.flag` before the mission**: the card shows it is no longer
   needed.
3. Row 6 is yours (the AI wheel, then unpark in a turn). No seat change while he flies (`[[BL-B160]]`).
4. After card 14: Performance, Security and DoD once for the whole change, then the merge to `main`.

**Amendment 16, 2026-12-14 (Stage 5, breaks), below, is done:**

1. Look at **Diagrams 19 to 22** (1.27 (2)) and answer **U109** to **U114** (1.27 (10)). The build does not
   wait for U109 to U112: each is one value or one line.
2. Then the build (1.27 (3)), its review and the plan check, and **card 13** (1.27 (6)), branch
   `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root, mission started with the
   flag file.
3. Rows 8 and 9 are yours: the low breaks with a hand near the controls, and three breaks of your own from
   the front seat.

**Amendment 15, 2026-12-11 (the fix after card 12's first flight), before item 2 below:**

1. ~~Answer **U107**~~ answered 2026-12-14: both yes, as built. (At the floor with the pedal on its stop: may the collective rise at all?) and **U108**
   (between 25 and 80 km/h, may he move a little sideways of the nose, as he does at 80 to 100 km/h?). The
   build does not wait for either: U107 is one value, and U108 is judged on the card (1.26 (8)).
2. Then card 12 again from the start, unchanged rows, part A first: 1.26 (5).

**Amendment 14, 2026-12-11 (Stage 7), in place of the items below:**

1. ~~Look at **Diagrams 14 to 17** (1.25 (2)) and answer **U104**, **U105** and **U106**.~~ Answered 2026-12-11.
2. Then the build (1.25 (3)), its review and the plan check, and **card 12** (1.25 (7)), branch
   `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root. Two mission starts: part A
   without the flag file (today's law, the reference), part B with it.
3. Row B8 is yours: judge his hover from the front seat, a hover at about 30 m radar height, and one
   barometric height. Keep a hand near the controls on row B6.

**Amendment 13, 2026-12-08 (Stage 6), in place of the items below:**

1. ~~Answer **U103**.~~ Answered yes, 2026-12-11.
2. Then a small build (1.23 (3)), its review and the plan check, and **card 11** (1.23 (5)), branch
   `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root. Flown at 700 m over the sea.
   On row 3 (the raise at 270 km/h) keep a hand near the collective: if the nose passes 15° up and is still
   rising, take the controls and lower the collective first.
3. Row 6 is yours to set up: fly level at 285 to 295 km/h for 3 s, then hand over.

**Amendment 12a, 2026-12-08, in place of the items below:**

1. Look at **Diagram 13** and answer **U101** and **U102**.
2. Then the build, its review and the plan check, and **card 10** (1.22 (12)), branch
   `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root. Rows 1 and 2 fly a commanded
   100 km/h into rising ground; keep a hand near the controls on row 2.
3. Ground steeper than about 30 % is yours to avoid: 135 km/h with the collective at its top is all he has.

**Amendment 10, 2026-12-07, in place of the items below:**

1. Look at **Diagram 12** and answer **U94 to U97**. U94 needs your memory of the flight: were you on the F10
   map or an outside view around the time you said "turn west"?
2. Nothing is built until the diagram is accepted. Then the build, its review and the plan check, and **card 9**
   flies from the same start off Polis (`feature/bl-b154-one-law`): first a short probe over the bay where you
   open the map on purpose, then the nose at 150 km/h, then card 8's steep rows again. 1.20 (6) has the card.
3. On the steep rows keep a hand near the controls, as on card 8. Ground he cannot climb at 100 km/h with the
   collective at its top is yours to avoid.

*(Superseded 2026-12-07 (amendment 10): the items of amendment 9 below, which are done.)*

**Amendment 9, 2026-12-06, in place of the items below:**

1. Look at **Diagram 11** (ground ahead into the law) and answer **U88 to U93**. U90 and U91 decide whether he
   slows for ground; U92 is one tuning value of yours; U93 is what he does when the ground beats him.
2. Nothing is built until the diagram is accepted. Then Stage 4 is built, reviewed, the plan is checked (per
   amendment and whole plan), and **card 8** flies from your start point off Polis: the sea first, then the hills
   to the south, the ridge to the south-east, and last, optionally, the mountain side. 1.19 (6) has the card.
3. On the hill and ridge legs keep a hand near the controls. Below about 40 m above ground with the ground still
   rising, take over; nothing in this stage speaks a warning (U93).

**Amendment 8, 2026-12-06 (done: card 7 flown), in place of the items below:**

1. ~~Answer U87~~ answered 2026-12-06: *"U87 - A"* (a planned heading change straight away puts the nose back on the take's heading).
2. **Nothing to fly now.** 1.18 is built and reviewed first.
3. **Then card 7**, from the branch the card will name (1.18 (7)). The main loop flies card 6's two turns with
   a speed-up again, a slow-down from 250 to 150 km/h on one heading, and a 90° left turn at 150 km/h. **You
   fly one state by hand and say when you are there**: level at 150 km/h; the main loop takes it.

*What cards 5 and 6 found, for the pilot.* Changes together work: each starts on its own command, the climb
slows the speed-up and does not stop it, full collective comes gradually. One thing is left. The aircraft flies
7° sideways at 150 km/h, 2° at 200 km/h and straight at 250 km/h, and he knew that only as one number he had
learnt at rest. So after a speed change he held the heading with the old number: the nose 6° off after slowing
down, 8° to 10° past after a turn that ended during a speed-up, creeping in over half a minute. Now he knows
the curve, and learns only the small remainder.

**Amendment 7, 2026-12-06, in place of the items below:**

1. **Answer U86** (one question, below).
2. **Nothing to fly now.** The three changes of 1.17 are built and reviewed first.
3. **Then card 5**, from the branch the card will name (1.17 (5)). The main loop flies the turns and the speed
   changes. **You fly three states by hand and say when you are there**, and the main loop takes each: level at
   150 km/h, level at 250 km/h, and a steady 20° bank at 200 km/h.

*What cards 3 and 4 found, for the pilot.* Height changes are done: 100 m in 19 s to 20 s, at most 1.3 m past,
at every speed flown. Two things are left. At 150 km/h he stops a turn with the nose 4° short of the heading:
the aircraft flies 7° sideways there, and he was only allowed to learn 3° of it. And at the start of every
speed-up the nose dips 2° too far and comes back: he chases a plan that started faster than a nose can.

**Amendment 5, 2026-12-05 (superseded by amendment 7's items above):**

1. ~~Answer U79 and U80~~ answered 2026-12-05, both as recommended.
2. ~~Look at Diagram 9~~ accepted 2026-12-05.
3. **Nothing to fly now.** The changes of 1.15 are built and reviewed first.
4. **Then card 1 again**, from the branch the card will name: the same turns (20°, 30° and 90° at 200 and at
   250 km/h, each way, SAU off, calm, over the sea, bank limit 30°), and this time also 500 m to 600 m and back
   and 200 to 250 km/h and back, because height and speed changes were not flown on a card yet.

*What card 1 found, for the pilot.* The turns are close: the old law went 43° past on a 90° turn that morning,
the new one 8°. The 8° is all pedals. In the turn he holds about a quarter of the pedal travel to the right
(0.26), found by watching the ball. When he rolls out he keeps holding it and only lets it off as the ball
drifts, over about 10 s, so the nose carries on past the heading and swings back. A pilot takes the pedal off
with the bank. Now he does: the pedal that belongs to a turn rate is known (measured on this flight), and it
goes in and comes out with the bank, half a second ahead of it. Two smaller things ride along. The bank came
off about a second behind its own plan, which put the direction of flight 2° to 3° past; it now moves with the
plan. And a 50 km/h speed-up at 250 km/h nodded the nose twice (−14°, −4°, −14°, −7°) with the collective
going to its stop and back; the speed plan now eases off before the collective runs out. The "hunting" hold at
200 km/h was not a hold: the reading began 12 s after a climb. Left alone for 40 s, 200 km/h holds as tightly
as 250 km/h.

**Amendment 4, 2026-12-05 (superseded 2026-12-05 by amendment 5; flown as card 1), in place of the items below:**

1. **Answer U76 to U78** (below). The recommended answers are what the plan has; none of them holds up the build.
2. **Nothing to fly now.** The heading changes of 1.14 are built and reviewed first.
3. **Then one flight**, from the branch the card will name: hold and take as card 1 has it, then heading changes
   of 20°, 30° and 90° at 200 and at 250 km/h, each way, **all SAU channels off**, calm air, the Stage 0 mission.
   Two pedal numbers are tried in flight on that card, the way the pitch gain was.

*What the first flight found, for the pilot.* Holding is good: with the pitch gain at 1.5 /s the stick is still
and height changes end within 5 m. The turns went past their heading (43° on a 90° turn at 200 km/h, 12° to 13°
on 20° and 30° turns at 250 km/h) for two reasons that are the law's, not the aircraft's. First, a safety on the
heading plan (it may not run more than 5° ahead of the nose) was built so that it copied the nose's own turn
rate; when the nose swung past the heading, the plan was carried along and the law rolled back into the turn.
Second, the law steered by the nose, and in a turn the nose trails the direction of flight by 4° to 10° and
answers the bank 2 to 3 s late, so the law was always steering on old news. Now it steers the direction of
flight and lets the pedals bring the nose round (Diagram 8). What will still show: the nose passing the heading
by about 5° for a few seconds after a roll-out, until the pedal numbers are found.

**Amendment 3, 2026-12-04, in place of the three items below:**

1. ~~Answer U75~~ answered 2026-12-04: *"U75 - yes"*; the worst pitch-up case: *"use the bench"*.
2. **Nothing to fly now.** The measuring flight is flown, twice, and it is a go (1.13). Stage 1 is built next, on
   the bench. Its card comes to you only after the bench gate passes (the three pitch-ups of the first measuring
   flight, replayed on the toy). If the gate does not pass, that comes to you first.
3. Then one short card per stage, as before, in the mission the measuring flights used. `main` keeps flying
   today's law unless you put the flag file in place before the flight.

*What the measuring flights found, for the pilot:* your physics held up. The stick does turn the nose harder
under load (28 to 50 % at 1.4 g). A raise lifts the nose with the speed vector from above and drops it with the
speed vector from below. A stick that goes forward with the raise holds the nose at 275 km/h where a held stick
lost it. And the pitch-up belongs to **high collective under load** (0.85 and above, from 200 km/h up), not to
250 km/h as such.

*(Superseded 2026-12-04 (amendment 3), items 1 to 3 as they stood:)*

1. Nothing to answer: U63 to U70 are answered (below). Diagrams 2 and 4 carry small edits for amendment 2a (the
   pace, no high-side line, engine RPM in the rotor RPM line). *(Superseded 2026-12-04 (amendment 2a): "Answer U68 to U70".)*
2. Fly one measurement flight before the new law flies at all (Stage 0, about 25 minutes with the amendment 1 and 2 additions, hands on the controls
   plus a short written-step run). It decides three numbers the logs cannot give.
3. Then one short card per stage. `main` keeps flying today's law unless you put a flag file in place before the flight.

### Diagram 1: the law in one picture

*From what you asked for to four control movements, with the aircraft's own motion fed back at every step.*

```mermaid
flowchart TD
  CMD["Your commands<br/>speed, height, heading"] --> SC["Smooth change<br/>one S-curve per goal<br/>value, rate, acceleration"]
  LIM["Limits and ground<br/>numbers only"] --> SC
  LIM --> SHARE
  SC --> WANT["Wanted acceleration<br/>forward, sideways, up"]
  WANT --> SHARE["If lift is short<br/>what is steady gives"]
  SHARE --> DIR["Lift direction<br/>nose and bank to aim for"]
  SHARE --> LEN["Lift length<br/>up acceleration"]
  DIR --> ANG["Wanted turning<br/>of nose, bank, yaw"]
  ANG --> SOLVE["Solve all four<br/>control movements together"]
  LEN --> SOLVE
  LIM --> SOLVE
  SOLVE --> OUT["Stick, roll stick,<br/>collective, pedals<br/>each moved a little<br/>never faster than its pace"]
  OUT --> AC["Aircraft"]
  AC --> TEL["Measured<br/>accelerations, rates,<br/>control positions"]
  TEL --> WANT
  TEL --> ANG
  TEL --> SOLVE
  TEL --> LEFT["Control left<br/>on each axis"]
  LEFT --> SOLVE
  LEFT --> SC
```

### Diagram 2: a collective movement at 250, either way, step by step

*Amendments 1 and 2. The stick and pedal go with the collective by what is expected in the present state, up or down;
then the law watches and corrects. The collective moves at a gradual pace, 0.4 /s at most, in both directions. A raise
slows when the rotor RPM is heading for its limit or the stick is running out, with no step, and starts more slowly
with the engines spooled down. (The version reviewed on 2026-12-04, with "plenty of stick left, the collective is
free", is in the appendix. Amendment 2a edited this one in place: 0.2 became 0.4 per second, the engine RPM lines
came in, the 101 percent line went out. Amendment 3 edited it in place again, from Stage 0's flights: two notes came
in, the raise at 275 km/h and the raise while sinking, and "0.1 s later" became the measured 0.11 to 0.19 s.)*

```mermaid
sequenceDiagram
  participant G as Goal
  participant L as Law
  participant C as Controls
  participant A as Aircraft
  G->>L: more lift wanted, or less
  L->>L: read the state, speed, load, angle of attack, climb or sink, rotor RPM and where it is heading, engine RPM
  L->>L: expect what this collective movement does to nose and yaw in this state
  L->>C: collective moves a little, at most 0.4 per second, stick and pedal move with it by what is expected
  Note over L,C: raise from level at 250 km/h, stick forward about 0.29 of it, right pedal 0.23 of it
  Note over L,C: raise from level at 275 km/h, stick forward about 0.37 of it, measured
  Note over L,C: raise while sinking, no stick or a little aft, the nose goes down there, measured
  Note over L,C: lowering out of a climb, stick a little aft, left pedal 0.23 of it
  Note over L,C: lowering from level, pedal with it, stick forward as the sink builds
  C->>A: all three move in the same step
  A-->>L: nose acceleration, lift, yaw, rotor RPM, 0.11 to 0.19 s later, measured
  L->>L: nose not doing what was expected? correct the stick now, quickly, never in one jump
  L->>L: where will the rotor RPM be in 1 s? how much stick is left to stop the nose?
  L->>C: next small movement
  Note over L,C: rotor RPM steady and plenty of stick left, the collective moves at up to 0.4 per second
  Note over L,C: rotor RPM heading for 88 percent, the raise slows before the RPM gets there
  Note over L,C: engines spooled down, the raise starts more slowly and frees as they come up
  Note over L,C: less stick left, the raise slows in proportion
  Note over L,C: less still, the collective comes down, at the same gradual pace
```

### Diagram 3: what gives when something runs out

*Amendment 1. Two different shortages. Short of lift: what is steady lends up to 10 %. Short of control: one dial, not
two thresholds. As control left falls, the collective's rise slows to nothing and turns into a lowering, the pace of
changes eases, and the axis with least left gets the largest share of the controls. Amendment 2: "up" is at the normal
pace, never "freely", and the lowering is at the same pace (the box read "up freely with plenty left"). Amendment 2a:
that pace is 0.4 /s at most (was 0.2 /s); the boxes carry no number and are unchanged.*

```mermaid
flowchart TD
  S["Each step"] --> M["Control left on each axis<br/>how fast it is going wrong<br/>against how much stick or pedal<br/>is left to stop it"]
  M --> DIAL["One dial, least left of the three"]
  DIAL --> CEIL["Collective may move<br/>up at its normal pace with plenty left<br/>slower with less<br/>down with little, at the same pace"]
  DIAL --> PACE["Pace of the changes asked for<br/>full with plenty left<br/>eases in proportion"]
  M --> SHARE["Share of the controls at a stop<br/>the axis with least left<br/>weighs most"]
  CEIL --> Q2{"Enough lift under the ceiling<br/>for everything asked?"}
  Q2 -->|yes| ALL["All changes proceed<br/>at their pace"]
  Q2 -->|no| Q3{"Is the ground the reason?"}
  Q3 -->|yes| GRD["Height keeps its demand<br/>bank eases, speed lends up to 10 %"]
  Q3 -->|no| RTN["Held values lend up to 10 %<br/>changes in progress slow together<br/>heading hold does not give"]
  ALL --> BACK["Everything comes back by itself<br/>as control left returns"]
  GRD --> BACK
  RTN --> BACK
  PACE --> BACK
  SHARE --> BACK
```

### Diagram 7: the physics the law is built from

*Amendment 1. Two equations joined by the lift vector. The force at the CG changes the speed vector. The lift
vector's moment about the CG turns the airframe. The direction of the speed vector against the airframe is what
the airframe's own forces depend on. Boxes marked "form" are where physics gives the shape of the law; boxes marked
"measured only" are where it does not.*

```mermaid
flowchart TD
  CYC["Cyclic<br/>direction of the lift vector"] --> LV["Lift vector<br/>at the rotor disc<br/>length and direction"]
  COL["Collective<br/>length of the lift vector"] --> LV
  COL --> TQ["Rotor torque<br/>grows with collective<br/>form"]
  PED["Pedals<br/>tail rotor force"] --> ARM["Tail rotor on its arm<br/>about the CG<br/>form"]
  LV --> FRC["Force at the CG<br/>lift plus weight plus airframe<br/>form"]
  FRC --> SPD["Speed vector<br/>attached to the CG<br/>changes by force over mass"]
  LV --> MOM["Turning about the CG<br/>length times how far the lift<br/>points off the CG<br/>form"]
  CYC --> HUB["Rotor hub part<br/>does not need lift<br/>measured only"]
  MOM --> TURN["Nose and bank acceleration"]
  HUB --> TURN
  TQ --> YAW["Yaw acceleration"]
  ARM --> YAW
  SPD --> AOA["Angle of the speed vector<br/>against the airframe<br/>angle of attack, sideslip"]
  AOA --> AIR["Airframe's own part<br/>stub wings, tail, fin, fuselage<br/>measured only"]
  AOA --> MOM
  AIR --> TURN
  AIR --> YAW
  AIR --> FRC
  TURN --> ATT["Airframe attitude<br/>pivots about the CG"]
  YAW --> ATT
  ATT --> LV
  ATT --> AOA
```

### Diagram 4: where protections enter

*Every protection hands the law a number: a bound on a change, a ceiling on the collective, or a climb that is needed. None of them moves a control itself. Amendment 1a: the collective ceiling's rate is the smallest of four lines, each in proportion to its own margin, with no threshold in any. Amendment 2: no line allows more than the collective's pace; the rotor RPM line reads where the RPM will be in 1 s. Amendment 2a: the pace is 0.4 /s at most; the rotor RPM line counts a raise for more when the engines are spooled down, which replaces the separate engines line, so there are three lines; the high-side line is withdrawn. (Superseded 2026-12-04 (amendment 2a): "the normal pace of 0.2 /s", "a line on the high side of the rotor RPM bounds the lowering", and the boxes "Engines spooling" and "Rotor RPM, high side".)*

```mermaid
flowchart LR
  subgraph B1["Bounds on the smooth change"]
    P1["Speed never aimed above 280"]
    P2["Sink rate by speed, vortex ring"]
    P3["Climb and sink 8 m/s"]
    P4["Nose and bank limits<br/>nose within 20 degrees<br/>6 degrees per second"]
    P5["Height goal from radar altitude following"]
  end
  subgraph B2["A climb that is needed"]
    P6["Floor"]
    P7["Ground ahead"]
  end
  subgraph B3["Collective, how fast it may move"]
    P0["Pace, up and down<br/>at most 0.4 per second<br/>stop to stop in 5 s"]
    P8["Rotor RPM<br/>where it will be in 1 s<br/>against 88 %<br/>a raise counts for more<br/>with engines spooled down"]
    P10["Blade stall speed margin<br/>rate in proportion"]
    P11["Control left on nose, bank, yaw<br/>rate in proportion"]
  end
  B1 --> SC["Smooth change"]
  B2 --> WANT["Wanted up acceleration<br/>the larger of routine and needed"]
  B3 --> SOLVE["Solve"]
  SC --> WANT --> SOLVE
```

### Diagram 5: how the two laws share the aircraft

*One switch, read before the flight. Everything around the law is shared, so take and hand-back are the same code for both.*

```mermaid
flowchart TD
  FLAG["Flag file present<br/>before the mission starts?"] -->|no| OLD["Today's law<br/>default on main"]
  FLAG -->|yes| NEW["New law<br/>its own file"]
  subgraph SH["Shared, unchanged"]
    EST["Telemetry and estimator"]
    GOAL["Goals and commands"]
    LIMS["Limits"]
    TER["Terrain data and helpers"]
    TAKE["Take, hand-back, park, SAU"]
    OUTS["Output stage<br/>rate limit, bad-value hold, write"]
  end
  EST --> OLD
  EST --> NEW
  GOAL --> OLD
  GOAL --> NEW
  LIMS --> OLD
  LIMS --> NEW
  TER --> OLD
  TER --> NEW
  TAKE --> OLD
  TAKE --> NEW
  OLD --> OUTS
  NEW --> OUTS
```

### Diagram 6: stage order

*Each box is one build, one card, one go or no-go. `main` flies today's law until the last box. Amendment 3: box 0
is done and a go; a bench gate stands between building Stage 1 and flying it (it was in the text since amendment
2b and is now drawn), and it is run again before cards 3 and 5.*

```mermaid
flowchart LR
  S0["0 Measure<br/>two flights flown<br/>GO, 2026-12-04"] --> B1["Build 1,<br/>then bench gate:<br/>three measured pitch-ups<br/>on the toy"]
  B1 -->|pass| S1["1 Hold level,<br/>take, hand back"]
  B1 -.->|"no pass: back to you<br/>before anything flies"| USER["Your decision"]
  S1 --> S2["2 One change at a time<br/>150 to 250"]
  S2 --> S3["3 Changes together,<br/>power short"]
  S3 --> S4["4 Ground: floor,<br/>ground ahead,<br/>radar altitude"]
  S4 --> S5["5 Breaks"]
  S5 --> S6["6 250 to 280,<br/>the 280 cap"]
  S6 --> S7["7 Slow flight<br/>and hover"]
  S6 -.->|"only if a swing at rest<br/>is still there (amendment 4)"| S6A["6a SAU as stabiliser"]
  S7 --> S8["8 Old law removed,<br/>new is the default"]
  S2 -.->|"no-go: stay with today's law,<br/>tidy it instead"| ALT["Cheaper path C"]
```

### Diagram 8: how a heading change is steered (amendment 4)

**Reviewed 2026-12-05 (user, verbatim):** *"diagram accepted"*.

```mermaid
flowchart LR
  G["Heading goal<br/>(the nose's heading)"] --> GEN["Heading plan:<br/>S-curve, brakes by its<br/>own stop distance"]
  GEN --> W{"Plan more than 4°<br/>ahead of the aircraft?"}
  W -->|"yes: the plan's clock slows,<br/>stopped at 5°. It never<br/>copies the aircraft's rate"| GEN
  W -->|"no"| PSI["Wanted turn rate =<br/>plan's rate + 0.3 /s x<br/>(plan - steered heading)"]
  PSI --> BANK["Wanted bank<br/>(lift vector sideways)"]
  BANK --> ROLL["Roll stick"]
  ROLL --> VEC["Direction of flight turns<br/>(at once, with the bank)"]
  VEC --> NOSE["Nose follows 2 to 3 s later<br/>(4° to 10° behind in a turn)"]
  PED["Pedals: ball to centre,<br/>pedal with the collective"] --> NOSE
  VEC ==>|"now: nose heading + sideslip,<br/>less the sideslip at rest"| PSI
  NOSE -.->|"as flown 2026-12-05:<br/>nose heading alone"| PSI
```

*Who owns what: the heading plan owns where the heading should be now; the bank owns the direction of flight;
the pedals own the nose. At rest the steered heading is the nose's heading, so "heading 141" still means the
nose. As flown, the dotted line closed the loop on the late nose, and the diamond copied the nose's rate into the
plan (1.14).*

**Amendment 5:** the PED box above ("ball to centre, pedal with the collective") is what flew on card 1. Diagram 9
adds what was missing from it.

### Diagram 9: the roll-out, and who looks ahead (amendment 5)

```mermaid
flowchart LR
  PLAN["Heading plan<br/>(S-curve: where the heading<br/>should be, how fast it turns,<br/>how fast that is changing)"]
  PLAN -->|"turn rate wanted"| WB["Wanted bank"]
  PLAN ==>|"NEW: how fast the turn rate<br/>is changing, on the way out"| RR["Wanted roll rate"]
  WB --> RR
  RR --> ROLL["Roll stick"]
  ROLL --> BANK["Bank"]
  BANK --> VEC["Direction of flight turns"]
  RR ==>|"NEW: where the bank will be<br/>in 0.5 s"| EXP["Expected pedal<br/>= pedal per turn rate<br/>x the turn that bank gives"]
  BANK ==> EXP
  EXP ==> PED["Pedals"]
  BALL["Ball off centre<br/>(slow, 0.3 /s)"] --> PED
  COLL["Collective moved<br/>(NEW size: 0.40 to 0.50<br/>right per 1.0 raise)"] --> PED
  PED --> NOSE["Nose"]
  VEC -.->|"through the fin,<br/>about 1.5 s late"| NOSE
```

*Thick arrows are new. Who owns what: the heading plan owns the turn and how it ends; the bank owns the
direction of flight and now leaves the turn with the plan, not a second after it; the pedals own the nose and
now take their pedal off with the bank, not after the ball has moved. The ball still has the last word (the
target is still a centred ball, your "Just fly the slip ball"), but it is left with the small remainder.*

```mermaid
flowchart TB
  subgraph FLOWN["Card 1, 90° turn at 200 km/h (measured)"]
    A1["Roll-out begins<br/>pedals 0.26 right of level"] --> A2["Bank 30° to 0° in 5 s<br/>pedals still 0.13 to 0.25 right"]
    A2 --> A3["Nose keeps turning 1.5 to 2.6 °/s<br/>with the wings level"]
    A3 --> A4["Nose 7.9° past, back through<br/>the heading, 3.3° the other side"]
  end
  subgraph NOW["Amendment 5 (bench)"]
    B1["Roll-out begins<br/>pedals 0.26 right of level"] --> B2["Pedal comes off with the bank,<br/>0.5 s ahead of it"]
    B2 --> B3["Nose stops with the<br/>direction of flight"]
    B3 --> B4["Nose under 1° past (bench),<br/>no swing back"]
  end
```

### Diagram 10: a height change, and what the plan does when the aircraft is behind (amendment 6)

```mermaid
flowchart LR
  GOAL["Height goal"] --> PLAN["Height plan<br/>(S-curve: height, climb rate,<br/>how fast that changes;<br/>at most 8 m/s up or down)"]
  GAP["How far the plan is<br/>ahead of the aircraft, m"] ==>|"NEW: under 4 m, full speed;<br/>at 5 m the plan stands still"| CLK["The plan's clock"]
  CLK ==> PLAN
  PLAN -->|"acceleration planned"| WANT["Wanted upward<br/>acceleration"]
  PLAN -->|"small corrections:<br/>rate and height error"| WANT
  WANT ==>|"NEW: plus the lift the<br/>vertical speed will take<br/>(x 1.2 at 200 km/h)"| ROW["Lift row"]
  ROW --> COLL["Collective<br/>at most 0.4 /s;<br/>its stops, the stick left<br/>and the rotor RPM bound it.<br/>REMOVED: the fixed -0.5 floor"]
  COLL --> AC["Aircraft:<br/>lift from the collective<br/>LESS 0.5 m/s2 for every<br/>1 m/s of vertical speed"]
  AC --> H["Height, vertical speed"]
  H --> GAP
  PLAN --> GAP
  H -->|"measured"| WANT
```

*Thick arrows are new. Who owns what: the plan owns the shape of the change and never takes a value from the
aircraft; the clock owns how fast the plan runs, and slows only while the plan is in front of the aircraft; the
lift row owns the collective and now moves it for the lift the climb or descent itself costs, before that loss
shows. Speed and heading already wait this way (3 m/s and 5° in front); height now does too.*

```mermaid
flowchart TB
  subgraph FLOWN["Card 2, 500 m to 600 m at 200 km/h (measured)"]
    A1["Climb builds: he gets 0.78<br/>of the acceleration asked"] --> A2["4.5 m behind the plan;<br/>climbs 8.3 m/s to catch up<br/>(plan 7.9 m/s)"]
    A2 --> A3["Plan brakes for 13 s; his climb<br/>rate stays 0.6 m/s above it"]
    A3 --> A4["3.7 m past, then back"]
  end
  subgraph NOW["Amendment 6 (bench)"]
    B1["Collective moves for the lift<br/>the climb will cost"] --> B2["1.4 m behind the plan,<br/>no catching up"]
    B2 --> B3["He brakes with the plan"]
    B3 --> B4["0.3 m past, inside 2 m<br/>for good after 19.5 s"]
  end
  subgraph SHORT["When the collective cannot give the plan's climb (bench)"]
    C1["He climbs at what he has,<br/>4.95 m/s of the plan's 8 m/s"] --> C2["Plan runs at 0.6 of its speed,<br/>4.6 m in front of him"]
    C2 --> C3["Arrives 0.1 m past after 27.6 s<br/>(a plan drawn for 4.95 m/s: 25.2 s)"]
  end
```

**What you will notice (amendment 6).** A height change should stop on its height without the 3 m to 4 m beyond it.
In a descent the collective goes as low as 8 m/s needs (about −0.6 to −0.7 at 200 km/h, where the floor held it at
−0.5), still at no more than 0.4 /s. Where he cannot give the planned climb or descent, he flies what he has and
arrives later, without speeding up at the end to make good the time.

### Diagram 11: ground ahead into the law (amendment 9)

*Where the ground comes from, what is made of it, and where each result enters. Thick arrows are new. Nothing
here moves a control: the ground changes a goal, a bound on the wanted climb, and the speed flown.*

```mermaid
flowchart TB
  subgraph SRC["Where the ground comes from (unchanged)"]
    BODY["Body layer<br/>lays a grid ahead of the nose<br/>every second: 1 km long,<br/>200 m rows, 200 m each side"]
    DCS["DCS, in the mission<br/>ground height at each point"]
    RELAY["Relay to the aircraft script<br/>points in world coordinates,<br/>1 to 3 s old, dropped after 5 s"]
    RADAR["Radar altitude and<br/>sea-level height, every step:<br/>the ground under him now"]
    BODY --> DCS --> RELAY
  end
  RELAY ==>|"NEW: laid along the<br/>direction of flight,<br/>not the nose"| LINE
  RADAR ==> LINE
  LINE["GROUND LINE (one function)<br/>the lowest ground height now from<br/>which a 4 m/s climb still passes<br/>over every point ahead on his track"]
  RELAY ==> FLOORL["FLOOR LINE AHEAD<br/>every point of the grid, all its width,<br/>plus the floor less 10 %<br/>(45 m at a 50 m floor)"]
  RADAR ==> FLOORL

  LINE ==> RULE{"Within 10 % of the<br/>set height above ground?"}
  RULE ==>|"yes: hold"| FROZEN["Ground height frozen:<br/>he flies level"]
  RULE ==>|"no: follow"| MOVING["Ground height = the line,<br/>with its rate 1 s ahead"]
  FROZEN ==> GOAL["Height goal =<br/>ground height + set height"]
  MOVING ==> GOAL
  GOAL ==> PLAN["Height plan (Diagram 10)<br/>S-curve, at most 8 m/s,<br/>its clock, the lift look-ahead"]

  FLOORL ==> NEED["NEED: the upward acceleration<br/>that puts him on the floor line<br/>over each point when he gets there,<br/>or stops the present sink at the floor.<br/>At most 5 m/s2. Counted earlier<br/>with the engines spooled down"]
  PLAN --> WANT["Wanted upward acceleration<br/>the larger of plan and need"]
  NEED ==> WANT
  WANT --> ROW["Lift row and collective<br/>at most 0.4 per second;<br/>rotor RPM, engine RPM and<br/>control left bound it (rank 1)"]

  LINE ==> SPD["SPEED THE GROUND ALLOWS<br/>the speed at which an 8 m/s climb<br/>follows the steepest line ahead"]
  FLOORL ==> SPD
  SPD ==>|"never under 135 km/h (best-climb speed),<br/>set height and floor alike<br/>(U90, U91; amendment 12a)"| SGOAL["Speed goal flown"]
  SGOAL --> SPLAN["Speed plan (S-curve)<br/>the nose comes up,<br/>speed is lent for height,<br/>and returns after the crest"]
```

*The edge label above carries the user's answer (U90, U91, 2026-12-07). *Superseded 2026-12-07 (U90, U91)*: it read "for the set height: by at most 50 km/h / for the floor: not under 100 km/h".* *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9): it read "never under 100 km/h, set height and floor alike (U90, U91)". Diagram 13 has the bound from below.*

*Who owns what: the body layer owns where the grid lies; DCS owns the heights; the aircraft script owns every
decision, each step, from where he is now, so the relay's age only shortens how far he sees. The ground line
owns the routine: following the ground at the set height. The floor line owns the protection, and reads the real
ground and his real height, never the plan. The collective's limits stay above both.*

```mermaid
flowchart LR
  subgraph TODAY["The one law as built, 60 m ridge, 250 km/h, 'altitude 50' (bench)"]
    T1["Sees only the ground<br/>under him"] --> T2["Radar height falls,<br/>he follows behind"]
    T2 --> T3["4 m above the ridge"]
  end
  subgraph NEW["Amendment 9 (bench)"]
    N1["Ridge enters the grid<br/>about 13 s ahead"] --> N2["Goal rises before the foot;<br/>collective comes in at its pace"]
    N2 --> N3["47 m over the ridge;<br/>the floor's need bound for 4 s"]
    N3 --> N4["Over the crest he is up to 84 m,<br/>then down at 8 m/s at most"]
  end
  subgraph STEEP["Ground steeper than his climb: 15 % flank, 250 km/h (bench)"]
    S1["Climb at 250 km/h: 6.2 m/s<br/>(card 3). The flank needs 10 m/s"] --> S2["Speed goal flown comes down<br/>toward 190 km/h"]
    S2 --> S3["47 m lowest at 'altitude 50';<br/>250 km/h returns after the top"]
  end
```

**What you will notice (amendment 9).** With a height above ground set, he starts up before the foot of a hill
and comes down after its crest, not before it. Over rolling ground that moves his height by less than 10 % he
flies level, as today. After a crest he is high for a while (25 m to 50 m in the bench): the ground falls away
faster than his 8 m/s. On ground steeper than his climb he slows, never under 135 km/h (*Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*: ~~100 km/h~~), to keep the set height
and the floor alike (as answered, U90 and U91, answered again 2026-12-07; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~never under 140 km/h~~; *Superseded 2026-12-07 (U90, U91)*: ~~by up to 50 km/h to keep the set height and further
(never under 100 km/h) to keep the floor~~), and takes the speed back afterwards. Ground steeper than about
29 % he cannot out-climb at 100 km/h (8 m/s; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~about 20 % at 140 km/h~~); there the pilot takes over (U93). *Amendment 12a (2026-12-08): the bound is 135 km/h, where his measured climb (12.3 m/s at its peak, card 9c) follows about 33 % and the routine 8 m/s follows 21 %; ground steeper than about 30 % is the pilot's (U102).* The collective never
moves faster than 0.4 per second for ground either (U69), so a ridge that shows late at 250 km/h is met with the
nose and the speed as well as the collective. At "altitude 50" over real hills the set height and the floor
line are 5 m apart, so the floor's need will often be what is flying him; the card reads how often.

### Diagram 12: ground that asks for performance, and the nose with the collective (amendment 10)

*Thick arrows are new. Left to right in the first picture: the same ground line and floor line as Diagram 11;
what is new is that the ground's own steepness sets how hard the height plan may climb and how firmly the speed
comes down, each between a routine end and a performance end. Nothing here moves a control.*

```mermaid
flowchart TB
  GRID["Ground ahead on his track<br/>(Diagram 11, unchanged)"]
  GRID ==> NEEDC["CLIMB THE GROUND NEEDS<br/>steepest rise from the ground under him<br/>to a point ahead, taken 2 s early<br/>0 over flat or falling ground"]
  GRID --> ALLOW["SPEED THE GROUND ALLOWS<br/>(Diagram 11)<br/>never under 135 km/h<br/>(amendment 12a; was 100 km/h)"]

  subgraph ENDS["Two values, each with two ends"]
    CL["Climb the height plan may ask<br/>routine 8 m/s ... what the ground needs<br/>(no performance top, U95;<br/>sane-values ceiling 25 m/s)"]
    SL["Pace of slowing for ground<br/>routine 0.8 m/s2 ... performance 1.5 m/s2"]
  end
  NEEDC ==>|"the need itself,<br/>held between the two ends"| CL
  ALLOW ==>|"how far the speed flown is above it,<br/>over 10 s, held between the two ends"| SL

  CL ==> PLAN["Height plan (S-curve)<br/>toward ground line + set height"]
  PLAN --> CLOCK["Its clock (Diagram 10):<br/>never more than 5 m ahead<br/>of what the aircraft gives"]
  CLOCK --> LIFT["Lift row and collective<br/>0.4 per second at most;<br/>rotor RPM, engine RPM, control left<br/>bound it FIRST (rank 1)"]
  SL ==> SPLAN["Speed plan (S-curve)<br/>down toward the speed allowed"]
  SPLAN ==> NOSE["Nose comes up:<br/>speed turns into height"]
  SHARE["Lift short<br/>(collective at its top)"] ==>|"NEW: a slowing the ground asked for<br/>is NOT taken away"| SPLAN
  SHARE -->|"as before: a turn and a speed-up give"| GIVE["Turn, speed-up"]
  NOSE --> BACK["After the crest: the speed allowed rises,<br/>the speed returns at the routine 0.8 m/s2,<br/>the height comes back out of the descent"]
```

*Who owns what: the ground owns how much of the performance end is used, each step, from where he is. The
collective's lines own how much climb the aircraft really gives; the plan never asks the collective past them.
The player owns ground beyond that (U93): slowed to 100 km/h at full collective is all Petrovich has.*

*Superseded 2026-12-08 (amendment 12a, 1.22 (8)): "slowed to 100 km/h at full collective". All Petrovich has is 135 km/h at full collective; under 135 km/h the climb's performance end is not fully open (D12-11, Diagram 13).*

*Superseded 2026-12-07 (U95), in the picture above: the box read "routine 8 m/s ... performance 12 m/s". The
climb's performance end is whatever the aircraft delivers; 25 m/s (`climb_sane_max_mps`) bounds only the
quotient, as a sane value. In the picture below, "up to 12 m/s" is the bench run at that first cut; with the
ceiling at 25 m/s the bench reads the same 48 m lowest (table in (5)).*

```mermaid
flowchart LR
  subgraph ASFLOWN["Card 8b row 10 as flown: 250 km/h, 'altitude 60', ground rising 20 %"]
    A1["Plan's climb held at 8 m/s<br/>ground line up to 151 m above it"] --> A2["Aircraft out-climbs its plan (12 m/s);<br/>the plan pulls him down,<br/>the floor pushes him up"]
    A2 --> A3["Speed comes down at 0.8 m/s2:<br/>250 to 203 km/h in 30 s"]
    A3 --> A4["Collective at its top:<br/>the slowing is taken away,<br/>203 km/h for the last 11 s"]
    A4 --> A5["13 m over the crest"]
  end
  subgraph NEW10["Amendment 10 on the same ground (bench)"]
    B1["Plan climbs with the ground,<br/>up to 12 m/s"] --> B2["Speed comes down at up to 1.5 m/s2,<br/>to 157 km/h: 149 m of height lent"]
    B2 --> B3["48 m lowest;<br/>the floor's need bound 7 s"]
  end
```

*The nose and the collective. Today the pedals follow the ball; card 8 showed the ball standing still, and at
150 km/h a ball that centres at a different sideslip for every collective position.*

```mermaid
flowchart TB
  subgraph CAUSE["Why the nose swung (card 8, 150 km/h)"]
    C1["Cockpit readings stood still<br/>(9.5 s and 27 s): ball, control<br/>positions, rotor and engine RPM"] --> C2["Pedals kept moving toward<br/>a ball that read nothing:<br/>22 deg and 19 deg of nose"]
    C3["Raise at 150 km/h: 0.28 of pedal<br/>per 1.0, the aircraft needs 0.45"] --> C5["4 deg to 9 deg off rest,<br/>seventeen times"]
    C4["Ball loop weakest at 150 km/h;<br/>the ball centres at a sideslip that<br/>moves 7 deg per 1.0 of collective"] --> C5
  end
  subgraph FIX["Amendment 10"]
    F1["Sideslip off rest, in degrees<br/>(read from the flight model,<br/>it did not stand still)"] ==> F2["PEDALS: toward zero sideslip off rest,<br/>same firmness at every speed"]
    F3["Collective movement"] ==>|"0.45 of right pedal per 1.0,<br/>150 to 250 km/h"| F2
    F4["Turn, yaw damping (unchanged)"] --> F2
    F5["Ball"] ==>|"only in level flight,<br/>collective still, readings live:<br/>slowly trims the sideslip at rest"| F1
    F6["Every cockpit reading unchanged<br/>for 0.3 s while he moves controls"] ==> F7["READINGS STAND STILL:<br/>controls flown from his own last commands,<br/>ball not read, collective bounded (U94)"]
  end
```

**What you will notice (amendment 10).** On ground that rises faster than his routine 8 m/s he now climbs as
hard as the collective gives, and the speed comes down sooner and more firmly (up to 1.5 m/s², about 5 km/h each
second; the nose about 9° above its level attitude), as far as 100 km/h. It is your own technique: collective
toward its top and held, height by the nose. Over the crest he is high and slow for a while; the speed comes
back at the usual pace as the ground falls away. Over flat ground, over rolling ground inside the 10 % rule and
for a height or speed you command, nothing changes: a goal is not terrain. Ground he cannot climb at 100 km/h
with the collective at its top is still yours to avoid (U93). *(Amendment 12a, 2026-12-08: at 135 km/h, not 100 km/h; about 30 %, U102.)* At 150 km/h the nose should stay within a few
degrees of its heading while the collective works over hills; the ball may sit a little off centre during a
climb or a descent and comes back in level flight, within about half a minute (U96; 1.20 (8)). If you look at the map or an outside view and the
cockpit readings stop, he should hold the nose as before (U94 asks what else he should do then).

**What you will notice (amendment 11).** If the link between the Windows side and body-layer drops for about
5 s while he has the controls, they come back to you **with no spoken warning**: the "You have controls!" line
is body-layer's and cannot reach you over a dead link. You feel it as the controls going to wherever your own
hands have them. The reason ("link lost") is in the Windows trace and in the status once the link returns (1.21).

### Diagram 13: one best-climb speed, two bounds on the speed goal, and the climb by speed (amendment 12a)

```mermaid
flowchart TB
  BEST(["BEST-CLIMB SPEED 135 km/h<br/>one value, measured on card 9c<br/>(100 km/h: break-offs; 140 km/h: 12.3 m/s, clean)"])
  GRID["Ground ahead on his track<br/>(Diagram 11, unchanged)"]

  GRID ==> ALLOW["SPEED THE GROUND ALLOWS<br/>(Diagram 11, unchanged)"]
  GRID ==> ASK["CLIMB THE GROUND ASKS<br/>AT THE SPEED YOU SET<br/>0 over flat or falling ground;<br/>never reads a height you command"]

  ALLOW ==>|"you set MORE than 135 km/h:<br/>down toward 135 km/h, never under it<br/>(was 100 km/h)"| SG["Speed goal flown"]
  ASK ==>|"you set LESS than 135 km/h:<br/>up toward 135 km/h, never over it,<br/>by how far the ask is above the routine 8 m/s<br/>(all the way at 10 m/s)"| SG
  BEST -.- ALLOW
  BEST -.- ASK

  SG --> SPLAN["Speed plan (S-curve)<br/>speed-up and return at the routine 0.8 m/s2<br/>100 to 135 km/h: about 13 s, 32 m of height"]
  SPLAN --> FLOWN["Speed flown"]
  FLOWN ==>|"0 at 100 km/h ... 1 at 135 km/h"| OPEN["How much of the climb's<br/>performance end is open"]
  BEST -.- OPEN
  OPEN ==> CL["Climb the height plan may ask for ground<br/>100 km/h: the routine 8 m/s<br/>135 km/h and above: what the ground needs (Diagram 12)"]
  ASK -->|"ground stops asking:<br/>both fall back the same step"| CL
```

*Who owns what: you own the speed; the ground may move the speed goal toward 135 km/h from either side and never
across it. The ground owns how much climb is asked; the speed flown owns how much of it the plan may ask under
135 km/h. Nothing is stored: every arrow is computed afresh each step. Parked, not in the picture: the pedal
line and the stepped rotor rule of amendment 12.*

**What you will notice (amendment 12a, 2026-12-08; in place of the amendment 12 note below, which is parked).**
Your decision, as planned: *"The root cause seems to be max climb at 100 km/h. Solution: speed 130-140 km/h.
Then maybe neither protection law is needed."* One number, 135 km/h, the best-climb speed (1.22 (8)):

- **Slowing for steep ground stops at 135 km/h**, not 100 km/h.
- **If you set less than 135 km/h and the ground ahead asks for more than the routine 8 m/s climb at your
  speed, he speeds up toward 135 km/h** (about 13 s from 100 km/h, nose a few degrees down), climbs there, and
  comes back to your speed once the ground stops asking. A height or a speed you command never does this:
  "altitude 900" at 100 km/h over flat ground is flown at 100 km/h and 8 m/s, as today.
- **Under 135 km/h the full climb is not asked**: at 100 km/h the height plan asks the routine 8 m/s for ground,
  and the rest opens as the speed arrives.
- **Neither protection of amendment 12 is built** (the pedal bound, the stepped rotor rule). Both are kept in
  1.22 (3) and (4) for a later card.

Two things to know before you accept the picture. What the speed-up buys is the nose, not a steeper path: 8 m/s
at 100 km/h follows 29 % of slope, and your measured 12.3 m/s at 140 km/h follows 33 % at its peak; getting to
135 km/h spends about 32 m of height (U101). And the bound at 135 km/h gives up the steepest ground: on the
bench a 30 % flank still passes (43 m to 44 m lowest) and a 35 % flank does not, where the 100 km/h bound passed
it on a climb the aircraft turned out not to hold (U102). That ground was already yours (U93).

**What you will notice (amendment 12).** *Parked 2026-12-08 (amendment 12a): the first two sentences stand as the finding; nothing from "Now the collective stops rising" onward is built.* The three break-offs in the 100 km/h climb were not the rotor protection: the right pedal was on its stop, the nose went up to 57° off and he slid sideways, and the collective came down because the roll stick was running out (1.22 (1)). Now the collective stops rising when the right pedal is nearly used up and eases down if it reaches the stop, so at 100 km/h he climbs with the collective a little under its top, slower than 12 m/s, nose held. At 140 km/h and above nothing changes. Separately, when the rotor sags under 88 % he now does what you described: the collective comes down by 20 % of its travel in about a second, he watches the rotor for 3 s (1 s: no longer falling; 2 s: still not falling; 3 s: rising or recovered), takes another 20 % if a check fails, and then brings the collective back slowly (about 2 % of travel a second, slower near the value that made it sag) until the rotor settles at 89 %. That value is forgotten when the climb is over (3 m/s or less). A rotor that keeps falling whatever he lowers is an engine out, and that is not handled. In ordinary flight the rotor sits at 88.5 % to 89.6 % with the collective at its top and none of this happens.

### Diagrams 14 to 17: slow flight and hover (amendment 14)

They are in 1.25 (2), "Design Overview (diagrams)": the speed regimes and what λ hands over; who owns what
near hover; the right pedal running out; the adjustable pedal stops at take and hand-back.

### Diagrams 19 to 22: breaks (amendment 16)

They are in 1.27 (2), "Design Overview (diagrams)": a break through the law and who owns what; one break
from call to hold; what gives when the power runs short; the lines in height for three breaks. (Diagram 18,
the pedal line and its exits, is in 1.26 (2).)

### Decisions Requiring User Input

**Amendment 17, 2026-12-15 (answered 2026-12-15): U115 to U118**, written out in 1.28 (9) and in Part 2's Decisions.

**Amendment 17 answered 2026-12-15 (user, verbatim):** *"U115 - skip completely. I will fly test and come back
with observations. / U116 - yes, remove / U117 - agreed / U118 - approved / go ahead"*. So: **no card 14**; the
user flies the merged law himself and brings observations back as flight feedback (captured, then explored).
U116 as recommended (the three body-layer values go in this stage). U117 as recommended (the stage switches stay;
`slow` goes; filed as `[[BL-B162]]`). U118: Diagrams 23 to 25 are the design. Section 1.28 (6) (card 14) is
superseded by U115 and is not flown.

**Amendment 16, 2026-12-14 (answered 2026-12-14): U109 to U114**, written out in 1.27 (10) and in Part 2's Decisions.

**Amendment 15 answered 2026-12-14 (user, verbatim):** *"U107 - yes / U108 - yes. Needs flight testing."* So U107 as recommended (the pedal's last 0.05, `ped_margin_floor` 0.0, as built); U108 as recommended (`slip_rest_blend` 1, as built), proven on card 12 (A1 against B1).

**Amendment 15, 2026-12-11 (answered 2026-12-14, above): U107 and U108**, written out in 1.26 (8) and in Part 2's Decisions.

**Amendment 14 answered 2026-12-11 (user, verbatim):** *"U104 - keep 60 / U105 - yes, but keep the descend rate
within limit / U106 - ok"*. So: after a speed-up for control he holds 60 km/h until the player gives a speed
(D14-8 as recommended); with the right pedal on its stop and height in hand he lowers the collective inside the
10 % band while speeding up, and the sink stays inside the sink bound by speed (D14-7: the lowering is bounded
by the existing sink bound, card 12 row B6's "sink never over 2.5 m/s" is that bound at hover); the hover words
stay "Unable, not ready." in mode 1 and come with `[[BL-B144]]`. (Main-loop note.)

**U103 answered 2026-12-11 (user, verbatim):** *"U103 - yes"*. So D13-3 and test (cj) are built: on a take more
than 5 km/h above the 280 km/h bound he says *"Speed two eight zero."* once.

**Amendment 12a answered 2026-12-08 (user, verbatim):** *"U101 - keep option A, no need to compare / U102 - yes /
The goal here is to avoid the rotor RPM drop. Very steep terrain avoidance remains Players responsibility."* So:
option A is built as designed and card 10 row 2 is flown once; ground steeper than about 30 % at the 135 km/h
bound is the player's (with U93). The purpose of amendment 12a, in the user's words: to avoid the rotor RPM drop
(the 100 km/h corner), not to clear steeper ground. (Main-loop note.)

**Plan check of 12a, two concerns settled by the main loop from the user's words (2026-12-08):**
- *U95/U97 narrowed below 135 km/h.* "Whatever climb the aircraft can deliver" (U95) assumed the collective's
  first-rank lines bound it in time; card 9c showed they did not at 100 km/h (the pedal ran out first). So,
  from the user's *"The root cause seems to be max climb at 100 km/h"* and *"The goal here is to avoid the rotor RPM
  drop"*: the routine height plan's climb for ground has no performance top **at 135 km/h and above**; under it,
  D12-11 opens it with speed. U95/U97 stand above 135 km/h. The floor's own protective need (D9-5) is unchanged.
- *The protective need can still reach the collective's top under 135 km/h* (D9-5 is not bounded by D12-11). The
  user parked the protections (*"maybe neither protection law is needed"*). **Card 10 row 2 decides**: if the nose
  leaves its heading by more than 5° with the pedal on its stop there, D12-1 (the pedal line) is taken up as the
  next amendment, not "a later card". Stage 7's `left_yaw` is for slow flight and hover and is not counted on here.
(Main-loop note.)

**Amendment 10 answered 2026-12-07 (user, verbatim):** *"U94 - map for a moment, mostly in cockpit. I did see
significant nose swings sitting in cockpit at pilots seat, just observing. / U95 - I'd allow whatever climb the
aircraft can deliver. other values ok as first values. / U96 - A / U97 - yes. Terrain avoidance is allowed to use
full performance when needed. When safe, come back the the earlier style."* So (main loop's reading, written here
from the answer):
- **U94:** the freeze is **not** explained by the map: the readings stood still for up to 77 s while the user was
  mostly in the cockpit, and the large swings were seen from the pilot's seat. The cause is investigated before
  D10-6 is built (investigator pass, Risks). D10-6's question (fly on bounded, or hand back) is not answered by
  this; it waits on the cause.
- **U95:** the climb's performance end is **whatever the aircraft delivers**: no fixed 12 m/s top on the height
  plan for ground; the collective's own lines (rotor RPM, engine RPM, control left) and the height clock bound it.
  Any number left in that place is a sane-values ceiling above what the Mi-24P can climb, named as such, not a
  performance limit. 1.5 m/s² slowing and the other values stand as first values.
- **U94, later the same day (user, verbatim):** *"Update issue: might be a windows thing. Screen saver. Be looking
  at another window."* then *"Let's not pay much attention to that now, this is probably a Windows thing that
  Player needs to handle, not Petrovich."* So keeping DCS in front and the screen saver off is the player's job.
  Main loop's reading for the build: D10-6 is **not built** in this amendment (parked, with the investigator's
  note); D10-5 already takes the pedals off the ball, the reading that froze, so the large swings' mechanism goes
  with it. D10-7 keeps its "readings live" condition only if it costs nothing extra; otherwise level flight and
  the collective at rest suffice.
- **U96:** (a), the nose holds its heading; the ball may sit off centre in a climb or descent.
- **U97:** yes; and the user adds that terrain avoidance may use full performance when needed and, when safe,
  comes back to the earlier style: the blend returns to the routine end as the ground's need falls.

*Superseded by the answer above:* **Amendment 10, 2026-12-07 (open): U94 to U97**, in Part 2's list: what he does when the cockpit readings stand
still (and whether you were on the map), the two performance values, nose steady or ball centred in a climb,
and how this sits with the parked flight modes. Diagram 12 is for review before the build.

**Amendment 9 answered 2026-12-06 (user, verbatim):** *"U88 - I see no obvious issues, diagram OK / U89 - OK /
U90 - I found data that 140 km/h is max climb speed. OK to slow to that temporarily when necessary. / U91 - see
U90 / U92 - OK / U93 - OK"*. So: Diagram 11 accepted; U89, U92, U93 as recommended; **U90 and U91 changed**: on
ground steeper than his climb, to keep the set height and to keep the floor alike, the speed goal flown may come
down temporarily **as far as 140 km/h (the best-climb speed the user found), never below it**; the 50 km/h and
100 km/h numbers are superseded (and a speed already under 140 km/h is not slowed for ground). D9-6 is built with
140 km/h as its one lower bound, as a function of the geometry ahead as before. The bench numbers that used 50 and
100 km/h are re-run in the build.

**U90/U91 answered a third time 2026-12-08 (user, verbatim), after card 9c showed three break-offs in a full
climb at 100 km/h (the right pedal on its stop, 1.22 (1)):** *"The root cause seems to be max climb at 100 km/h.
Solution: speed 130-140 km/h. Then maybe neither protection law is needed."*; and to the main loop's proposals:
*"proposal 1 and 2 accepted / option A"*. So D9-6's one lower bound becomes **135 km/h**, the best-climb speed
(`one_law.best_climb_kmh`, 1.22 (8) D12-8 and D12-9), for the set height and the floor alike; a speed goal at or
under 135 km/h is not slowed for ground, and one under it is lifted toward it when the ground asks for more than
the routine climb (option A, D12-10). *Superseded 2026-12-08: the 100 km/h bound of the next paragraph and
everywhere it was carried (marked in place). The 2026-12-06 answer named 140 km/h for the same reason; the bench
that turned it down then had an 8 m/s climb at every speed, before amendment 10 let the ground ask for more.*

**U90/U91 answered again 2026-12-07 (user, verbatim), after the build showed that at 140 km/h the steady climb follows
ground only up to 20.6 % and asked whether a slower speed gives the steeper climb path:** *"OK to slow down to 100
km/h for terrain clearance. Below that lift is increasingly used to maintain altitude and climb rate decreases."*
So D9-6's one lower bound becomes **100 km/h**, for the set height and the floor alike (the main loop reads "terrain
clearance" as both, since the 140 km/h answer made them one rule); a speed goal already at or under 100 km/h is not
slowed for ground. 100 km/h equals `min_take_ias_kmh`, so the bound stays at or above it. *Superseded 2026-12-07:
the 140 km/h bound above and everywhere it was carried.* Note for the bench and the toy: they hold the climb rate
the same at every speed, so slowing toward 100 km/h shows only the steeper path, not the climb rate the user says
starts falling below 100 km/h.

**The user's idea, recorded (not designed):** *"you mentioned ground line and floor line. A 3D track would
actually be a really good goal representation for the flight law. I'm not sure if it's practical, though."* A
goal as a 3D track (position and height over the ground along a path, with the speed along it) rather than
separate heading, height and speed goals. For a later design pass: whether the heading, height and speed plans can
be read as one track's three projections, and what that buys over today's three S-curves.

**Amendment 9 (as written before the answers; written out with their reasons in Part 2):** U88 (is Diagram 11 the design); U89 (the floor
ahead protects 45 m at a 50 m floor, with no trigger; today's law, once it fires, climbs for the full 50 m);
U90 (he slows by up to 50 km/h to keep the set height on steep ground); U91 (to keep the floor he slows as far
as 100 km/h, past your "typically 50"); U92 (2 km of look-ahead for the mountain legs, your tuning value);
U93 (ground he cannot out-climb even slowed: he flies what he has and says nothing new, for now). Recommended:
yes to all six.

**Amendment 8 (answered 2026-12-06, user verbatim: *"U87 - A"*; D8-3 is built as written; written out with its reasons in Part 2):** U87 (when he takes the aircraft with the ball
out, he flies a small heading change in the first 10 s or so to put the nose back on the heading it had, where
today the nose drifts 8° to 12° off and creeps back over 30 to 65 s; agreed?).

**Amendment 7 (answered 2026-12-06; verbatim in Part 2; amendment 8 replaces the creep with a function):** U86 (after a speed change at low speed the nose
comes onto the heading over about 15 to 20 s, where today it stays 4° off for good; accept that for now, and add
a per-speed table of the sideslip at rest only if the next card shows it bothers?).

**Amendment 6 (answered 2026-12-05, user verbatim: *"diagram accepted. Questions - as recommended."*; Diagram 10 accepted; written out with their reasons in Part 2):** U81 (is "not lazy" this: 100 m at
200 km/h inside 2 m for good within 22 s when he can give the planned rate, and otherwise no more than 3 s after
a plan drawn for the rate he gave?), U82 (nothing learnt in flight: the plan waits step by step and the lift
loss is a measured value; agreed?), U83 (a sink line at your 10 m/s: not now?), U84 (a climb at 250 km/h the
collective cannot give is flown slower at the held speed, for now?), U85 (the routine descent stays 8 m/s, with
the collective wherever that needs it?).

**Amendment 5 (answered 2026-12-05, user verbatim: *"Diagram accepted. U79, U80 as recommended"*; Diagram 9
accepted; written out with their reasons in Part 2):** U79 (is "no oscillation" this: past the goal at
most once, by at most 2° of nose, 2 m or 2 % of a height change, 3 km/h of speed, and never back through it by
more than 0.5°, 1 m, 1 km/h?), U80 (a routine speed-up asks the nose 14° down today; cap it at 10°?).

**Amendment 4 (answered 2026-12-05: U76 yes, U77 yes for the nose only (crosswind), U78 yes; verbatim in Part 2):** U76 (your
tuning file allows 45° of bank in an ordinary turn; fly the next card at 30°?), U77 (on heading means: direction
of flight within 3°, nose within 5° and inside 2° ten seconds after the roll-out?), U78 (the SAU stage after the
250 to 280 stage, and only if a swing is still there?).

**Amendment 3 (answered below; written out with its reasons in Part 2, "Decisions Requiring User Input"):**

**Answered 2026-12-04 (user, verbatim):** *"U75 - yes"* and, on the plan check's carried question (the sortie-15-magnitude raise checked on the bench only, before Stage 1 flies): *"The worst pitch-up case - use the bench"*. So the engine factor stays as 1.13 has it, and that case is checked by toy test (o4) only; it is not flown on purpose.


- **U75: The engine factor, now that the flight has shown how it works: keep it as it is (a raise starts at
  0.2 /s with the engines at 83.5 % and below, and has the full 0.4 /s from 86 %)?** recommend: yes, keep; why:
  at half the pace the rotor fell no faster from 78 % engine RPM (0.59 %/s) than at the full pace from 88 %
  (0.78 %/s); at the full pace from 78 % it fell at 1.47 %/s.

**Amendment 3 (answered 2026-12-04, *"as recommended."*):** U72 (Stage 1 may be built), U73 (hand-back also on a
yaw rate beyond 40 °/s for 2 s), U74 (no new rule for high collective; the bench gate replays the three
pitch-ups first).

**Amendment 2c (answered):**

- **U71 (answered 2026-12-04, *"U71 - OK"*: as recommended; today's law is left as it is, *"today's law - leave it as it
  is"*, so the hand-back is the new law's only): When is it abnormal, so that he hands back?** recommend, as first cuts, tunable: **abnormal attitude** = nose
  beyond −30° or +30° (10° past the law's ±20°), or bank beyond 60° (20° past the 40° break limit); **vortex ring** =
  under 40 km/h indicated and sinking faster than 6 m/s (1.5 times the law's own 4 m/s sink bound at 50 km/h). Any one
  of them, for one step, hands back at once with "You have controls!". why: well past anything the law asks, so it
  never fires in flight the law is flying normally; near enough that he is not still holding the controls deep in an
  upset. The law's own bounds keep him from asking for any of these states (prevention); this is only for when he ends
  up there anyway. **Amendment 3 (U73, answered 2026-12-04, *"as recommended."*):** the list gains a fourth, **a yaw
  rate beyond 40 °/s for 2 s** (first cut): the state that ended the first Stage 0 flight was a yaw spin at 56 to
  81 °/s that crossed none of the other three (1.13).

**Answered 2026-12-04 (user, verbatim):** *"U63 - as recommended"*; *"U64 - Nose between +-20 deg. For nose movement 10
deg/s is a lot, it's just 3 s to move 30 deg and a correction then is fighting a lot of momentum. I'm not sure if 5 deg/s
is too slow. Look at the logs and suggest a value. Bank limits ok."*; *"U65 - as recommended"*; *"U66 - as
recommended"*; *"U67 - as recommended"*. So: U63 yes (two laws, flag file); U64 nose −20° to +20°, bank limits as
proposed (20 °/s, 40° in a break), nose rate asked back as U68; U65 yes (bank gives first in a break); U66 yes (below
100 km/h today's law, a speed command under 100 km/h flown as 100 km/h with "unable"); U67 yes (measurement flight first).

**U66 narrowed 2026-12-05 (user, verbatim):** *"\"the \"unable\" line for a speed below 100 km/h.\" -> ignore, this is
just temporary until we build flying slower that 100 km/h"*. So the spoken "unable" is **not built**: a speed under
100 km/h on the new law is flown as 100 km/h silently until the slow-flight stage. `fc_law_kind` is not added for it.
The rest of U66 (a take below 100 km/h uses today's law) stands.

**Answered 2026-12-04 (user, verbatim):** U68: *"6 deg/s - OK"*. U69: *"U69 - see above"*, the "above" being
*"collective pace: - in normal flight small corrections and gradual changes, 0.2/s sounds reasonable. However if/when
there is need for a quick response, I may move the collective 100% in about 2s. But that is rare and should not be part
of Petrovich normal flight. 10s for 100% does sound very slow though. 5s is better."* U70: *"U70 - no special rule, let
the rotor RPM law handle. Rotor RPM rule must take the engine RPM value as input, since that directly influences how
much torque is applied to the rotor disc. If engine RPM is low, then rotor RPM protection needs to predict that a
collective increase would have a far greater affect on rotor RPM than when engine RPM is normal/high."* So: U68 yes
(nose rate at most 6 °/s; the 8 °/s² was not objected to and stays a first cut); U69 the same pace for a climb the
ground needs, now 0.4 /s at most, with no faster exception (the 2 s full-travel move is the pilot's, not Petrovich's
normal flight); U70 no separate rule for spooled-down engines, and the rotor RPM line takes engine RPM as an input
(1.12). The same message: *"Diagrams OK."* Nothing is open.

**Asked by amendment 2, answered above** (the 0.2 /s in U69 and U70 is the pace as it stood when they were asked):

- **U68: Nose rate: he never asks the nose to move faster than 6 °/s, and that rate changes by at most 8 °/s²?**
  recommend: yes as first cuts, both tunable; why: your own nose changes of 5° to 10° peak at 4.9 °/s (median) and of
  10° to 20° at 8.2 °/s; stopping from 6 °/s takes 0.75 s and 2.25°, where from 10 °/s it takes 1.25 s and 6.25°. A
  10° change takes about 3 s, a 30° change about 6 s. 5 °/s would make 150 to 250 km/h about 1 s slower still.
- **U69: When the ground needs a climb, does the collective keep the same gradual pace (0.2 /s), or may it rise faster
  there?** recommend: the same pace for now; why: you said no protective exception yet for the lowering, and the same
  reasoning holds for the raise (the rotor RPM is what a fast raise costs). It pulls against your earlier *"as quick
  as he can keep in hand"* for ground close: at 0.2 /s a raise of 0.5 takes 2.5 s, where it took 0.6 s. The look-ahead
  for ground sees a hill seconds early, and Stage 4's card shows whether it is early enough.
- **U70: With the engines spooled down after a descent, should a raise be slower than the normal 0.2 /s?** recommend:
  no; why: 0.2 /s was the slowest pace of today's spooled-down rule (at 74 % engine RPM), so every raise is now as
  gentle as that one was, and the rotor RPM look-ahead reads directly what spooled-down engines do to the rotor.
  It pulls against *"slower when the engines are spooled down"* (2026-11-24) only in that there is no longer a
  difference between the two.

*Text of U63 to U67 as asked:*

- **U63: Build the new law beside today's, chosen by a flag file you place before a flight, with today's law the
  default on `main` until every stage has passed, and today's law and its tests deleted at the end?** recommend:
  yes; why: it lets each card fly the whole new law in a small part of the flying, and nothing reaches you unasked.
- **U64: Limits for ordinary flight: nose within −15° to +15°; he never asks the nose to move faster than about
  10 °/s or the bank faster than about 20 °/s; in a break the same nose limits with 40° of bank?** recommend: yes as
  first cuts; why: 10 °/s is just above the calm nose rates in passed flights (9 °/s measured) and well under the
  18 °/s of the upset; you have given no number for these yet (alignment W3).
- **U65: In a break, when power runs short: bank eases first and the acceleration to 200 keeps going (as you first
  said), or both ease together?** recommend: bank first; why: below 200 the speed is the thing in danger, and a
  flatter turn costs less lift. This is the re-examination you asked for on 2026-12-04.
- **U66: Until the slow-flight stage, with the new law chosen: a take below 100 km/h is flown by today's law for that
  whole take, and "speed" below 100 while on the new law is flown as 100 with "unable"?** recommend: yes; why: the new
  law has no slow-flight content before Stage 7, and the two laws must never swap in the air.
- **U67: Fly the measurement flight (Stage 0) before any new-law flying?** recommend: yes; why: three things the
  logs cannot show decide whether the design holds at 250 and above (below, "What the logs cannot show").

---

## Part 2: the design

### Value against effort (step 1a)

- **The challenge.** A second complete law (about 1500 to 2000 Lua lines with tests), an estimator extension, a
  replay harness, eight stages and seven flight cards. The method is sensitive to loop delay and to how well the
  control effect is known (toy check below: clean between 0.7 and 1.5 of the true effect, a slow wobble or a fast
  buzz outside it).
- **Why the value is smaller than it looks, right now.** Ordinary flight passes today and the simple break has
  already removed about twenty of the rules that made sortie 15. The open flying defects are few (fast break
  not yet re-flown, right-break wobble, right yaw at level-off). The new law does not mainly buy better flying
  next week. It buys predictability and a law where the next wish (hover commands `[[BL-B144]]`, rates as goals,
  another helicopter) is a target and a table, not another rule.
- **Cheaper alternatives.** (C) Tidy today's law in place: one meaning of "out of power", protection as one input,
  one S-curve generator. And one fix this pass's log check points at directly: today's pitch loop is slow and
  lightly damped (natural frequency 1.4 rad/s, damping 0.23, inferred from `k_theta` 0.03, `k_q` 0.01 and the
  measured 65 °/s² per 1.0 of stick) and its stick was 0.15 to 0.2 behind for 0.8 s of the sortie 15 raise
  (measured). Raising `k_q` and strengthening the raise counter is days of work. (A) Replace one axis at a time
  inside today's law: rejected by the goal check (finding 3) because two forms meet inside one function.
- **Advice.** The user has set this direction in words and has started the workflow, so it is built, and built
  fully. The plan keeps two cheap exits: after Stage 0 (the measurement flight) and after Stage 2. Either no-go
  falls back to path C, and the estimator signals, harness and measurements carry over.

### What reading the code and memory turned up (steps 2, 3a)

- **The seam already exists.** `flight_control.lua` drives the law through three pure functions over a state table:
  `law_init_at_take`, `law_update` (30 Hz), `law_outputs` (every frame). A second law is a second set of those three.
- **The simple break is merged.** V3, V4, V32, V37 to V41, H16, P9, O7 and O8 of the inventory are already gone
  (`grep` for `one_way`, `break_hold`, `break_release`: 0 hits). A break today is `state.rate_override_deg_s ~= nil`.
- **Existing constants that govern what this plan designs** (grepped in `flight_profile.lua`): `omega_heading` 0.3,
  `omega_alt` 0.5, `omega_speed` 0.5, `law_zeta`, `t_roll` 2.0, `heading_accel_cap_deg_s2` 6.0,
  `alt_accel_cap_mps2` 1.0 (`_fast` 2.0 at 200), `speed_accel_cap_mps2` 1.4, `goal_jerk_*` (0.5, 5, nose-up 1.5),
  `schedule_gain_min` 0.3 to `schedule_full_speed_kmh` 150, `theta_min/max_deg` ±15, `break_max_bank_deg` 40,
  `break_omega_heading` 1.0, `break_speed_goal_kmh` 200, `routine_climb/descent_rate_mps` 8,
  `routine_descent_rate_max_mps` 10, `routine_collective_min` −0.5, `protective_accel_cap_mps2` 5,
  `protective_w_cap_mps` 12, `a_u_d_up/down_max_g`, `w_ref_lead_max_mps` 2, `rotor_rpm_warning_pct` 88,
  `collective_ease_rate_near_rpm_warning` −0.3, `spooled_rpm_pct` 93, `engine_rpm_gentle_floor_pct` 74,
  `collective_rate_gentle_min_per_s` 0.2, `retreating_blade_stall_margin_kmh` 20, `collective_ff_rate_max_per_s` 0.8,
  `stick_counter_*` tables, `k_pedal_from_collective_rate*`, `lambda_hover_kmh` 25, `lambda_forward_kmh` 80,
  `hover_yaw_rate_max_deg_s` 8, `floor_dip_tolerance_frac` 0.05, `terrain_follow_*`, `speed_give_max_delta_kmh` 50,
  `law_hz` 30, estimator windows `w_v_s` 0.1, `w_a_s` 0.2, `w_a2_s` 0.1; module `OUTPUT_RATE_LIMIT_PER_S` 4.0;
  `fc_limits.max_ias_kmh` 280, `floor_agl_m` 50. The new law **reuses these values** wherever the table below
  says "existing"; it adds a matrix, a pace pair and the control-left values (amendment 1: a line, not thresholds).
- **Memory.** "A limiter is silent only if replayed" (architect): applied below, and it changed the design (the
  first danger measure tried bound in passed flights; the one adopted does not). "Body rates against Euler rates
  in turns" (architect): the solve works in body rates with the turn kinematics written out. "`law_clamp` passes
  NaN" (security, `[[AC-B24]]`): the new file does not use `law_clamp` for a boundary value.
- **Lua limits.** Main chunk of `flight_control.lua` 175 of 200 locals, `law_update` 147 of 200, 27 of 60 upvalues
  (`[[BL-B151]]`).

### 1. The law's form

Notation: `f, r, u` forward, right, up in the level heading frame; `θ, φ, ψ` nose, bank, heading; `p, q, r_b` body
roll, pitch, yaw rate; controls `s` (stick, + aft), `l` (roll stick, + right), `c` (collective, + up), `d` (pedal,
+ left), cockpit units −1 to +1. A hat is a measured value after the common filter. A star is a wanted value.

**1.0 The physics, as structure (amendment 1, 2026-12-04)**

The user's words, which this section turns into equations: the lift vector acts at the rotor disc; the airframe
*"hangs from"* it; the CG *"is the pivot point around which all the forces affect"*; *"Wherever lift vector is
pointing and how long it is, causes momentum on the aircraft frame with CG as pivot point"*; the rotor's torque acts
about the CG and the tail rotor, *"far back"*, counters it; *"The airframe does induce drag and other aerodynaical
forces. The Hind does have stub wings"*; and *"Speed vector is attached to CG"*.

Read as two equations joined by the lift vector `L` (length `n` in g, direction set by the cyclic):

```
force, at the CG (changes the speed vector):     m * dv/dt   = L + weight + F_air(alpha, beta, V)
turning, about the CG (pivots the airframe):     I * domega/dt = r_hub x L  +  M_hub(cyclic)  +  Q(collective)
                                                                + r_tail x T_tail(pedal)  +  M_air(alpha, beta, V, omega)
```

`r_hub` is the arm from the CG up to the disc; `alpha`, `beta` are the angle of attack and sideslip: the direction of
the speed vector against the airframe. The two equations are separate. `L` is in both: its components move the
speed vector, and its length times how far it points off the CG turns the airframe. The speed vector in turn sets
`alpha` and `beta`, which is what the airframe's own force and moment depend on.

**Where the physics gives the form, and what the logs say of each term**

| Term | Form from the structure | Measured (this pass, hand-flown below 300 unless said) | Status |
|---|---|---|---|
| Cyclic to nose and bank: the lift part, `r_hub x L` | proportional to the lift's length: `b * n` | Stick: +30 °/s² per 1.0 for each g (±5, block bootstrap over 56 manoeuvre minutes, 5.6 sd), present at every speed (20 to 48 per g), in all three phases of the minute, for fore and aft movements, and with speed, collective position, stick position, angle of attack and pitch rate in the same fit. Roll stick: +92 per g (±20, 4.5 sd). Held-out R² 0.725 to 0.749 (pitch), 0.544 to 0.558 (roll) | **supported** |
| Cyclic to nose and bank: the hub part, `M_hub` | none: the blades' hinges turn the hub without any lift. A constant `a` | Stick 29, roll stick 60 (what is left at zero lift). About half of the stick's effect at 1 g | **measured only** |
| Stub wings | they carry part of the load at speed, so the rotor's lift is less than the measured load | The stick's effect at 1 g falls with speed: 69.5 / 68.3 / 66.4 / 64.1 / 59.8 / 57.7 at 50 / 100 / 150 / 200 / 250 / 275, and the per-g part falls from 41 to 20 | **inferred** to be the wings; a speed factor `k_V`, measured |
| Collective to lift | proportional: `L` longer | 5.5 m/s² per 1.0 (5.1 to 6.0), both directions (0.63 and 0.70 g per 1.0 in the 250 steps) | **supported** |
| Lift direction to forward and sideways force | `g * n * tilt` | already the form of 1.5 | by construction |
| Stick to lift | turning the nose turns the speed vector's angle: grows with speed | 0.9 m/s² per 1.0 at 50 to 2.9 at 250 | **supported** |
| Collective to yaw: torque `Q` | proportional to collective, same size both ways, opposite sign | The clean steps: yaw rate after 2 s −18.5 and +17.4 °/s (50), −7.1 and +5.9 (100), −6.8 and +4.7 (150), −4.3 and +4.7 (200), −2.6 and +3.3 (250) for a raise and a lowering | **supported** |
| Pedal to yaw: tail rotor on its arm | proportional | −47 at 50 falling to −18 to −21 at 200 and above | form supported; the fall with speed is the fin, **measured only** |
| Collective to nose: `r_hub x dL`, the lift lengthening while it points off the CG | lift change times off-CG pointing | See below: **refuted** with the stick position as the measure of pointing, **supported in sign and order, not in size** with the angle of attack as the measure | mixed |
| Airframe's own nose moment, `M_air(alpha)` | none | Sortie 15: 2.3 °/s² per degree at 240 and 0.96 collective. With the controls still: +1.0 ± 0.4 at 250 for angles of attack −8 to −2, −1.1 ± 0.5 at 275 below −8, within one sd of zero everywhere else | **inconclusive** |
| Stick position itself | none | The stick's effect also grows with how far aft the stick stands: +30 per 1.0 of stick position (6 sd) | **measured, unexplained** (control gearing, or the disc's own tilt); kept out of the first cut, to Stage 0 |

**The collective's nose effect, in detail.** What "length times off-CG pointing" predicts depends on what tells the
law where the lift points.

- *The stick position as the measure*: **refuted**. A collective-times-stick-position term adds 0.002 to the
  held-out R², and the collective's nose effect binned by stick position is not monotonic (12.6, −4.9, 11.6, 7.2,
  6.3 from forward to aft). Physics agrees that this should fail: in steady flight the airframe is in balance, so
  the lift passes close to the CG wherever the stick happens to stand.
- *One step ahead*: nothing to find. In the 0.18 s after a collective movement the nose effect is −6 to +10 °/s² per
  1.0 with no pattern. In the clean steps the load changes with the collective at once and the nose follows 0.3 to
  0.5 s later. So this cell is not a first effect: it is what develops, and it belongs to the expectation (1.7a).
- *The angle of attack as the measure*: **supported in sign and order.** 294 collective movements of 0.15 or more
  at 120 km/h and above (hand-flown and law-flown together), nose acceleration 0.4 to 1.4 s later with the stick's
  own effect taken out, per 1.0 of collective in the direction of a raise: **+10.4, +9.3, +6.3, +4.5, +6.6, −4.9**
  for angles of attack under −10, −10 to −7, −7 to −4, −4 to −1, −1 to +3, over +3. Raises alone: +11.6, +20.6,
  +12.3, +7.7, +6.7, −7.3. Lowerings alone: +10.4, +7.5, +2.6, +1.1, −1.3, −2.3. The more the speed vector comes
  from above the nose (climb, nose-low cruise), the more a longer lift lifts the nose; with the speed vector from
  below (sink) the sign turns. **Not supported in size**: predicting single events with it gives a leave-one-out
  R² of 0.0 for the hand-flown set and 0.16 to 0.32 for the law-flown set, and a lowering has about a third of a
  raise's effect at the same angle.

**What "Speed vector is attached to CG" changes, and what the design uses of it**

- *Used.* The force equation is the law's outer part (1.3 to 1.5): wanted acceleration of the speed vector, measured
  acceleration of the speed vector, and the lift direction and length that close the difference. The airframe's
  drag and the wings' lift are in the measured acceleration, so they are corrected without being modelled.
- *Used.* The turning equation is the solve (1.7), now with the lift's length in the cyclic cells.
- *Used, new.* The angle of the speed vector against the airframe is the state the collective's expectation depends
  on (1.7a), and the measure the airframe's own part would use.
- *Not used.* A model of the wings, tail and fuselage. They enter through `k_V`, the pedal table, the measured
  acceleration, and (inconclusive, not in the first cut) `M_air`.
- *What the design needs to know, and does not.* **Which point the game's velocity refers to: unknown.** The export
  gives one velocity and no reference point. What can be said from the logs: the exported angle of attack equals
  the nose angle minus the flight-path angle of the exported velocity (bank-corrected) with correlation 0.9987,
  mean difference −0.05°, sd 0.32° over 72 000 samples, and a fitted pitch-rate arm of 0.0 m (−0.1 to +0.6 by
  speed band). So the angle of attack and the velocity are taken at the same point, and that angle is the
  speed vector against the airframe as the user describes it. Whether the point is the CG cannot be told from one
  point. It matters little for the force equation: at the 18 °/s of the sortie 15 upset and an arm of about 2.5 m
  the difference is under 1 m/s in 65. **Whether the angular rates add a velocity at the rotor hub in the game:
  unknown, and not needed.** In a real rotor that is the source of its damping; the law takes damping from the
  measured rates.
- *Is the exported angle of attack usable for the airframe part?* **Yes as a signal** (it is finite, smooth and
  consistent with the velocity; in the 50 km/h flights it already swings to +28°, being the direction of a small
  vector, so its weight goes to zero toward hover with the existing `λ` blend). **Not yet as a model**: the airframe's response
  to it is the inconclusive row above. **With wind: unknown** whether it is measured against the air or the
  ground; the reference flights cannot tell (Stage 0 adds one leg in a set wind).

**1.1 Signals: what is read, how often, how late**

| Signal | From | Rate | Filter | Noise after filter | Delay |
|---|---|---|---|---|---|
| Body rates `p, q, r_b` | `LoGetAngularVelocity`, raw | each law step (30 Hz set, 27 to 28 achieved, **measured**) | none | 0.06 / 0.13 / 0.06 °/s (**measured**, quiet flight) | |
| Angular acceleration | difference of the rates over `N = 3` steps (0.1 s) | 30 Hz | box, `N = 3` | 0.05 to 0.17 pitch, 0.13 to 0.65 roll, 0.09 to 0.14 yaw °/s² at 50 to 275 IAS, all samples with still controls (**measured**) | 0.05 s |
| Velocity, world | `LoGetVectorVelocity` | 30 Hz | existing `w_v_s` | | |
| Linear acceleration `â_f, â_r, â_u` | difference of velocity | 30 Hz | outer stage: existing windows (about 0.2 s); lift row: `N = 3` | 0.03 to 0.04 m/s² (`N = 3`, **measured**) | 0.05 to 0.1 s |
| Attitude | `LoGetADIPitchBankYaw` | 30 Hz | none; mean over the outer window where the outer stage adds to it | | |
| Control positions `ŝ, l̂, ĉ, d̂` | cockpit arguments 1100 to 1103 | 30 Hz | **the same box, `N = 3`, shifted by the control-to-acceleration lag** | | written command to cockpit 0.08 to 0.11 s (**measured**, includes one law step); cockpit to acceleration 0 to 2 steps (**measured**: best fit at lag 2 for pitch, lag 0 for roll and yaw) |
| IAS, heights, ball, rotor and engine RPM | as today | 30 Hz | as today | | |
| Load `n̂` (amendment 1) | body-up acceleration, already traced as `au_y` | 30 Hz | box, 7 steps (0.23 s) | | used only to scale the cyclic cells; bounded to 0.5 to 2.0 g |
| Angle of attack `α̂` (amendment 1) | `LoGetAngleOfAttack`, already read and traced | 30 Hz | box, `N = 3` | agrees with the velocity vector within 0.32° sd (**measured**, 1.0) | used only in the collective's expectation (1.7a); bounded to −15° to +15° |

"Filtered alike" is the rule that makes an incremental law stable: the acceleration it compares against and the
control position it adds to must describe the same instant. Both pass the same box of the same length, and the
control position is delayed by the measured lag (first cut: 2 steps pitch, 1 step lift, 0 roll and yaw; confirmed
by Stage 0's written steps). The **non-finite rule**: each of these is checked with `law_is_finite` where the
estimator stores it. A non-finite value makes that signal "missing" for the step: the row that needs it solves
zero movement (the control stays where it is), and the existing output hold (`output_hold_release_s`, 1 s) hands
back if it lasts. It never becomes a default that reads as plausible. **Amendment 1:** a non-finite load makes both
cyclic rows solve zero movement for the step (the cell cannot be sized, and 1 g is not assumed in its place). A
non-finite angle of attack sets the collective's expected nose effect to zero for the step (the expectation is
missing; the measured correction of 1.7 still runs).

**Amendment 3, 2026-12-04 (Stage 0, measured; 1.13).** The law step is **0.038 s** (26.1 to 26.3 per second), so the
table's "30 Hz" reads 26 per second and its windows are 0.115 s (3 steps) and 0.27 s (the load's 7 steps); the
rotor RPM's rate is counted in time already (0.4 s, which is 11 steps here, not 12). Written command to cockpit: a lag of 0.08 to 0.12 s for stick, roll stick and
collective and 0.21 to 0.24 s for the pedals, with no dead time beyond one step. Cockpit to acceleration: stick
0.055 to 0.10 s, roll stick 0.06 to 0.095 s, collective 0.01 to 0.065 s. **Lag alignment: 2 steps pitch, 1 step
lift, 2 steps roll (first cut; superseded: "0 roll").** Frame time 6 to 7 ms, so the angular rows could run every
frame; with the total delay at 0.11 to 0.19 s that fallback is **not taken**.

**1.2 The smooth change (one generator, used three times)**

For each goal `x ∈ {speed, height, heading}` the generator holds `(x_ref, v_ref, a_ref)` and each step moves them
toward the goal under four bounds: value, rate `v_max`, acceleration `a_max`, jerk `j_max`.

```
v_des = clamp( sign(e) * sqrt(2 * a_max * |e|),  -v_max, +v_max ) + goal_rate      e = x_goal - x_ref
a_des = clamp( (v_des - v_ref) / T_a,  -a_max, +a_max )
a_ref += clamp( a_des - a_ref,  -j_max*dt*pace, +j_max*dt*pace )
v_ref += a_ref * dt * pace ;   x_ref += v_ref * dt * pace
```

- `T_a` is one time constant per goal, `1 / omega` of the existing `omega_speed`, `omega_alt`, `omega_heading`
  (the break row uses `break_omega_heading`).
- The square-root term is the braking profile: the reference is never asked to go faster than it can still stop.
- `goal_rate` lets a moving goal be followed (radar altitude following hands a height goal and its rise rate).
- **Pace (amendment 1, 2026-12-04).** `pace` is a number from `pace_min` to 1 with no threshold in it:
  `pace = clamp( left / left_pace, pace_min, 1 )`, with `left` the control left of 1.8 and `left_pace` 0.6 (**first
  cut, replayed**: in the passed sorties `left` (nearer stop, amendment 1a) is under 0.6 for 0 to 2.9 % of the time and never under 0.55
  outside one break, so the pace stays above 0.9 there). The less control is left, the slower the changes asked
  for, in proportion. "Not following" (the aircraft moving away from the reference, or faster than it; never merely
  "not there yet") is already inside `left`, because `left` counts the unwanted rate against the stick that would
  stop it. Pace falls at once and recovers at `pace_recover_per_s`. *(Amendment 2, 2026-12-04: "at once" is superseded. Pace
  falls by at most `pace_fall_per_s`, 2.0 per second, so the asked rate never steps; 1.11.)* Pace scales only the *change asked for*. The
  correction of unwanted movement (1.3) and a climb that is needed (section 3) are never scaled.
  *Superseded 2026-12-04: "Two things lower it, down to `pace_min`: (a) the aircraft is not following ...; (b)
  control left on any axis is under the hold threshold (1.8)."*
- **Lead bound.** `x_ref` and `v_ref` may run ahead of the measured value by at most a set amount per goal. A
  reference that cannot be followed waits. This one property replaces six of today's rules (section 2).
- **Two paces.** Normal and break are two rows of `(v_max, a_max, j_max)`. The low-speed schedule
  (`schedule_gain_min` to `schedule_full_speed_kmh`) scales `a_max` and `j_max` as today: gentler when slow.
- **At a take** `(x_ref, v_ref, a_ref)` start at the measured value, rate and acceleration, so the flight state is
  held. **A new command** changes `x_goal` only; the three reference values carry on.

**Amendment 4, 2026-12-05 (1.14).** Two things in 1.2 are replaced. (a) The braking line: `v_des` is the largest
rate from which the generator itself can still stop in the distance left, and `T_g` (the time its jerk needs to
build its deceleration) takes the place of `T_a`. (b) The lead bound for heading: the reference waits by slowing
its own clock (`wait`, multiplying the step's time beside `pace`), only when it is ahead of the aircraft the way it
is going, and nothing of the reference is set from a measurement after the take. *Superseded 2026-12-05
(amendment 4): the first line of the formula above; "`T_a` is one time constant per goal ..."; and, for heading,
"`x_ref` and `v_ref` may run ahead of the measured value by at most a set amount" as it was built (the value
moved to the measured one plus the lead, the rate set to the measured rate). Speed and height keep that form for
now (Risks).*

**1.3 Wanted acceleration (the lift vector that is asked for)**

```
a_f* = a_ref(speed)        + k_v * (v_ref(speed) - V)
a_u* = a_ref(height)       + k_w * (v_ref(height) - w) + k_h * (x_ref(height) - h)
a_r* = V * psi_dot*        psi_dot* = v_ref(heading) + k_psi * (x_ref(heading) - psi)      (forward flight)
a_u* = max( a_u*, a_need )                                                                (section 3)
```

The `k` terms are the correction of unwanted movement: fast, never pace-scaled. There is no integral term: an error
that persists keeps a non-zero wanted acceleration, and the control keeps moving until it is gone.

**Amendment 4, 2026-12-05 (1.14).** (a) In the third line `psi` is the steered heading `psi_s` (the nose's heading
plus the sideslip, less the sideslip at rest) and `v_ref(heading)` is multiplied by `wait`. (b) The fourth line is
`a_u* = max(a_u*, a_lo)`, `a_lo = a_need − a_free × max(0, 1 − a_need / a_ref)`: with no need the bound is the
existing downward limit, from a need of 1.0 m/s² up it is the need. *Superseded 2026-12-05 (amendment 4):
`a_u* = max( a_u*, a_need )`, which could never ask downward.*

**1.4 Sharing when lift is short**

Lift needed, in g: `n* = sqrt( (g + a_u*)² + a_f*² + a_r*² ) / g`. Lift available: `n_av = n̂ + G_lift * (c_ceiling − ĉ) / g`
with `c_ceiling` from section 3. If `n* ≤ n_av` nothing happens. Otherwise the shortage is taken from the three
wanted accelerations in proportion to each one's **slack**, a number from 0 to 1:

| What is asked | Slack |
|---|---|
| A change in progress, normal pace | 1 (they slow together: this is "pace slows when not following", applied to all three) |
| A held speed or held height | the unused share of its 10 % (`deviation_frac`, 0.10, the user's number): 1 when on the value, 0 when 10 % off |
| A held heading | 0 (*"Heading I'd like to keep quite stable"*) |
| A turn in progress (bank) | 1 in ordinary flight; in a break 1 (U65: bank gives first) |
| Break acceleration toward 200 | 0 while under 200 (U65) |
| `a_need` (floor, ground ahead) | 0, and everything else has slack 1 while it binds |

A held speed lending to a climb is `a_f*` going negative within its slack: the nose comes up a little, speed sags at
most 10 %, and the `k_v` term brings it back when lift returns. The slack table is the "when" of the law and is
kept in one function, apart from the actions.

**Amendment 2, 2026-12-04.** (a) `c_ceiling` is defined in 1.11 ("What lift available means"): the collective's
gradual pace is not a shortage, a limit is. (b) A slack value that changes with the state (a change ends and becomes
a hold; `a_need` starts to bind; a break begins) moves to its new value at no more than 2.0 per second
(`slack_rate_per_s`, first cut), so the shares never step. (c) The same table is used in mirror when the collective
cannot come *down* as far as asked (the rotor RPM high side, 1.11): the excess lift is taken from the wanted
accelerations by the same slack. *(Withdrawn 2026-12-04 (amendment 2a), item (c) only: the high-side line is gone, so
nothing but the pace bounds a lowering and (c) has no case. (a) now points at 1.12 for the pace; the definition of
`c_ceiling` is unchanged.)*

**Amendment 16, 2026-12-14 (1.27 (3) D16-3).** *Superseded, for a break only: the rows "A turn in progress
(bank) ... in a break 1 (U65: bank gives first)" and "Break acceleration toward 200: 0 while under 200".* In
a break the bank's slack is `1 − spare`, the height's upward correction `spare + (1 − spare) ×` its
ordinary value, and the speed's 0 throughout, with `spare` the height to spare of D16-2 (0 to 1). The
`a_need` row is unchanged.

**1.5 Direction and length**

```
theta* = theta_bar - (a_f* - â_f) / (g * n̂)        bounded to the nose limits
phi*   = phi_bar   + (a_r* - â_r) / (g * n̂)        bounded to the bank limit in force
```

`theta_bar, phi_bar` are the attitude averaged over the same window as `â_f, â_r`. The denominator is floored at
0.7 g (**existing**, H14). These two lines are how the trim attitude for the present weight, speed and wind is
found: it is whatever attitude gives the wanted acceleration, with no stored trim. Lift length is `a_u*` itself
and goes to the solve as the fourth row.

**1.6 Wanted turning**

Attitude targets become wanted Euler rates, bounded by the rate limits of U64, then body rates with the turn
kinematics (so a steady turn is not fought), then wanted angular acceleration:

```
theta_dot* = clamp( K_att * (theta* - theta), ±nose_rate_max )      phi_dot* likewise with roll_rate_max
q*   = theta_dot* cos(phi) + psi_dot* sin(phi) cos(theta)
p*   = phi_dot* - psi_dot* sin(theta)
r_b* = psi_dot* cos(phi) cos(theta) - theta_dot* sin(phi)
omega_dot* = K_rate * (omega* - omega)          bounded per axis
```

First cuts `K_att` 1.0 /s and `K_rate` 4.0 /s (natural frequency 2 rad/s, damping 1; today's loop is 1.4 and 0.23).

**Amendment 2, 2026-12-04.** The rate limits and "bounded per axis" get their numbers, and the wanted rate gets an
acceleration bound, so that what is *asked* of the nose and bank is an S and a correction never has much momentum to
fight (U64, U68):

```
theta_dot_des = clamp( K_att * (theta* - theta), -nose_rate_max, +nose_rate_max )         nose_rate_max 6 deg/s
theta_dot*   += clamp( theta_dot_des - theta_dot*, -nose_accel_max*dt, +nose_accel_max*dt )   nose_accel_max 8 deg/s2
phi_dot* likewise with roll_rate_max 20 deg/s and roll_accel_max 25 deg/s2
omega_dot*    = clamp( K_rate * (omega* - omega), -corr_max, +corr_max )        corr_max 20 deg/s2 pitch, 60 deg/s2 roll
```

`theta_dot*` and `phi_dot*` are now carried in the law state (Co-moving Fields). The first two lines bound the change
that is asked for. The last line is the correction of what the nose is doing against what was asked, and keeps its
larger bound: a nose running at 18 °/s unasked is still met with up to 20 °/s². Sizes and sources: 1.11.
**Amendment 2a:** U68 is answered, 6 °/s stands. What these two kinds of bound make of the stick's own movement, set
beside the pilot's, is in 1.12 ("Stick and pedal pace").
*Superseded 2026-12-04 (amendment 2): `nose_rate_max` 10 °/s; nose limits −15° to +15°.*

**Amendment 4, 2026-12-05 (1.14).** `K_rate` is two numbers: **1.5 /s for pitch** (`k_rate_pitch`, measured in
flight) and 4.0 /s for roll (unchanged). The pitch loop's natural frequency is then 1.2 rad/s. *Superseded
2026-12-05 (amendment 4): "`K_rate` 4.0 /s" for pitch.*

**Amendment 5, 2026-12-05 (1.15).** The wanted roll rate is `k_att` × the bank's error **plus the bank's lead**
(D5-2): the heading plan's own change of turn rate, as a roll rate, only toward less bank. The 20 °/s and
25 °/s² bounds are unchanged. The wanted nose rate is not changed (1.15 (5), row 10).

**1.7 The solve**

Four wanted values `ν* = (q̇*, ṗ*, ṙ_b*, a_u*)`, four measured `ν̂`, four controls `û = (ŝ, l̂, ĉ, d̂)`:

```
delta_u = W * G(V)^-1 * (nu* - nu_hat)          u_cmd = u_hat + delta_u
```

**Amendment 1, 2026-12-04: `G` is built each step from the structure of 1.0, not read from a fixed table.**
`delta_u = W * G(state)^-1 * (nu* - nu_hat) + delta_u_expected`, with `delta_u_expected` from 1.7a.

| Row | Stick aft | Roll right | Collective up | Pedal left |
|---|---|---|---|---|
| Pitch °/s² | **`k_V * (a_p + b_p * n̂)`**: hub part `a_p` 29, lift part `b_p` 30 per g; 59 at 1 g, 44 at 0.5 g, 89 at 2 g, times `k_V` | −4 | 0 in the solve; what develops is the expectation (1.7a) | 0 |
| Roll °/s² | −20 (−15 to −38) | **`a_r + b_r * n̂`**: hub part `a_r` 60, lift part `b_r` 92 per g; 152 at 1 g | 0 | +45 |
| Yaw °/s² | 0 | +8 | torque: −8 (−14 at 50 to −5 at 250), the same both ways | tail rotor on its arm, less what the fin takes over: **−47 at 50, −31 at 100, −27 at 150, −18 at 200, −21 at 250** |
| Up m/s² | `0.012 * V` (0.9 at 50 to 2.9 at 250): turning the nose turns the speed vector's angle | 0 | **+5.5** (5.1 to 6.0): the lift's length | 0 |

- **What comes from the structure:** the lift part of both cyclic cells (proportional to the lift's length), the
  torque's sign and symmetry, the pedal as an arm, the collective as length, the stick-to-lift cell growing with speed.
- **What is only measured:** the hub parts `a_p`, `a_r` (about half of the cyclic's effect at 1 g); `k_V`, the
  fall of the stick's effect with speed, 1.07 / 1.05 / 1.02 / 0.99 / 0.92 / 0.89 at 50 / 100 / 150 / 200 / 250 / 275
  (inferred: the stub wings carrying load); the pedal's fall with speed (the fin); the cross cells −4, −20, +45, +8.
- **Bounds (sane values).** `n̂` is bounded to 0.5 to 2.0 g before it enters a cell, so the stick cell stays between
  44 and 89 times `k_V` and the roll cell between 106 and 244. Source of the bound: the range the fit was made over
  (0.3 to 2.5 g, thin outside 0.5 to 2). A non-finite `n̂`: 1.1.
- **Why it matters for stability, not only for neatness.** The toy check (section 6) is clean when the assumed
  effect is within 0.7 to 1.5 of the truth. A fixed 65 against a true 44 at 0.5 g is 1.48, and against 89 at 2 g
  is 0.73: both at the edge. In the sortie 15 upset the load was 1.6 to 1.7 g.
- **Not in the first cut:** the stick-position term (+30 per 1.0 of stick position, unexplained) and the airframe's
  own nose moment (inconclusive). Both stay in what the measured acceleration corrects. Stage 0 decides whether
  either earns a cell.
- **Does load explain the law-flown gap (46 to 57 against 65)? Mostly not.** With the load term, the law-flown
  sorties give 50 to 61 at 1 g (68 in one), against 64 for hand-flown data through the same pipeline. Restricted
  to 0.9 to 1.1 g: 56.6 law-flown against 64 to 66 hand-flown at the same speeds. A gap of 10 to 13 % remains.
  Small movements are **refuted** as the cause: the hand-flown effect is 66.6 / 64.9 / 65.8 / 64.5 for stick
  movements of 0.01 to 0.02 / 0.02 to 0.04 / 0.04 to 0.08 / 0.08 to 0.2. The load term itself shows in five of
  seven law-flown sorties (+12 to +54 per g; −14 and +1 in the other two). Stage 0's written steps still settle it.
- **Amendment 3, 2026-12-04: settled (1.13).** Written steps read 0.78 to 1.09 of the stick's cell at 1 g and
  0.83 to 1.24 at 1.4 g: the matrix is about 10 % strong for the stick on small written movements at 1 g, inside
  the window. The load term shows on written steps and stays. **The lift cell is `6.5 * cos(bank) * cos(nose)`**
  (superseded 2026-12-04 (amendment 3): the fixed "+5.5" in the table above). The pedal column and the torque
  cell are marked "hand-flown; written steps give about twice" and wait for Stage 7. The stick-position term
  and the airframe's own nose moment stay out, closed.

*Superseded 2026-12-04 (the fixed table, kept for the record; its main cells are the 1 g values of the table above):*

`G` is the effect matrix, per 1.0 of control (**measured**, hand-flown, `N = 3` causal filter, this pass; the
inventory's table agrees):

| Row | Stick aft | Roll right | Collective up | Pedal left | Held-out check, 50 to 250 |
|---|---|---|---|---|---|
| Pitch °/s² | **+65** (64 to 70) | −4 | +8 first; see below | 0 | effect right within 0.93 to 1.05 |
| Roll °/s² | −20 (−15 to −38) | **+160** (145 to 173) | 0 | +45 | 0.88 to 1.07 |
| Yaw °/s² | 0 | +8 | −8 (−14 at 50 to −5 at 250) | **−47 at 50, −31 at 100, −27 at 150, −18 at 200, −21 at 250** | 0.59 to 1.65: needs the speed table |
| Up m/s² | +2 (0.9 at 50 to 2.9 at 250) | 0 | **+5.5** (5.1 to 6.0) | 0 | 0.88 to 1.11 |

- One table by speed for the pedal cell and the stick-to-lift cell; the other main cells are one number.
- **The collective column carries the balance, not only the first effect.** Its pitch and yaw cells are set so that
  the solved movement gives the cancelling ratios from the reference flights: forward stick 0.09 / 0.10 / 0.16 /
  0.22 / 0.29 per 1.0 of collective at 50 / 100 / 150 / 200 / 250, right pedal 0.37 / 0.21 / 0.28 / 0.24 / 0.23
  (**measured**, `reference-flight-2026-12-03.md`). For a raise both apply. **For a lowering the pedal ratio applies
  and the stick ratio is zero**: the reference flights show the nose going up from level and not from a climb, so
  there is no known direction to lead with; the measured nose acceleration moves the stick one step later.
- The pedal-to-lift cell in the fits (+1.5 to +3.3) is an artefact (the pilot moves pedal with collective) and is zero.
- `W` is a gain per row, first cut 1.0 pitch, 0.7 roll, 0.5 lift. In forward flight the yaw row is not solved on yaw
  acceleration at all (below).

*(End of the superseded table and its notes. Of them, the pedal-to-lift artefact and `W` stand unchanged. "For a
lowering the pedal ratio applies and the stick ratio is zero" is replaced by 1.7a.)*

**1.7a What a collective movement is expected to do, in the present state (amendment 1, 2026-12-04)**

The user: *"I correct simultanously with cyclic and pedals by what I expect is needed. Then I observe and correct by
how I see the aircraft behave"*, for a lowering and *"raising collective as well"*. So every collective movement, up
or down, carries a stick and a pedal movement sized by what is expected, and the measured acceleration then
corrects it at full strength *(amendment 2: full gain, inside the movement bound of each control, 1.11: quick, never
one large jump)*. The expectation is a starting amount, never a rule: a wrong expectation is seen in
the next measured step and taken out.

```
x_c       follows the collective with a lag tau_c           (the nose answers 0.3 to 0.5 s after the collective)
alpha_h   = alpha_hat - 57.3 * G_lift * (c_hat - x_c) * T_h / V      (where the speed vector will be once the lift change has acted)
f         = clamp( (alpha_0 - alpha_h) / (alpha_0 - alpha_level(V)), -0.5, 2 )
stick  :  delta_s_expected = - rho_s(V) * f * d * delta_x_c          (d = 1 for a raise, d_down for a lowering)
pedal  :  delta_d_expected = - rho_d(V) * delta_c  +  k_dV(V) * delta_v_ref    (both ways, no lag; second term: amendment 1a)
```

- `rho_s(V)`, forward stick per 1.0 of raise from level flight: 0.09 / 0.10 / 0.16 / 0.22 / 0.29 at 50 / 100 / 150 /
  200 / 250 (**measured**, reference flights). `rho_d(V)`, right pedal per 1.0 of raise: 0.37 / 0.21 / 0.28 / 0.24 /
  0.23 (**measured**).
- `f` is the state. It is 1 in level flight at that speed, where `rho_s` was measured. It grows when the speed
  vector comes from further above the nose (a climb), falls to zero as the speed vector comes level with
  `alpha_0`, and turns negative in a sink. `alpha_0` +2° (**first cut**, from where the sign turns in the 294
  events of 1.0). `alpha_level(V)` −5 / −3 / −2.5 / −4.5 / −6.5 / −9.5° at 50 to 280 (**measured**, the angle of attack
  before each clean step).
- `d_down` 0.35 (**first cut**: a lowering has 0.14 to 0.9 of a raise's effect at the same angle of attack, about a
  third in the middle bins). It multiplies a movement, so nothing steps where the collective turns round.
- `tau_c` 0.25 s (**first cut**: the measured 0.4 s onset less the loop's own 0.15 s), so the stick's effect arrives
  when the nose would have started. From the seat the three controls move together. Without the lag the stick
  would push the nose down for 0.3 s before there is anything to counter, and the correction would take the lead
  out again.
- `T_h` 1.0 s (**first cut**). `alpha_h` uses only the lift change still on its way, bounded to ±6°.
- **Bounds.** The expected movement is bounded to 0.5 of the collective's movement on either control (the existing
  range of the counter tables) and passes the same per-step bound as every solved movement.
- **Amendment 3, 2026-12-04 (Stage 0, measured; the table in 1.13 is in force).** In the block above the line
  for `f` reads `f = clamp( 1 + (alpha_level(V) − alpha_h) / alpha_span, -0.5, 1.5 )` with `alpha_span` 4.5°.
  `rho_s` has a 275 km/h point, 0.37. `alpha_level(V)` is −5 / −3 / −0.7 / −2.3 / −4.5 / −6.9° at 50 / 100 / 150 /
  200 / 250 / 275 km/h. `tau_c` 0.25 s is supported in flight. `G_lift` in `alpha_h` is the lift cell of 1.13.
  *Superseded 2026-12-04 (amendment 3): `alpha_0` and the line with it; the level table of the second bullet;
  the bounds −0.5 to 2.*

- **Pedal against speed (amendment 1a, 2026-12-04).** Slowing down needs right pedal and speeding up left, and the
  pilot knows it before the ball shows it. `delta_v_ref` is the step of the speed reference of 1.2, so the pedal moves
  with the speed change he is making, by the trim he would end at. `k_dV(V)` is the slope of the **measured trim pedal
  by speed**: 1100 steady level windows of the reference flights (controls still, rates under 2 °/s, ball within 0.3)
  give `pedal = −0.057 + 0.00107 * V − 0.55 * collective` (R² 0.89, V in km/h, + left). By band: **0.0018 per km/h**
  from 40 to 160 and **0.0004 per km/h** from 125 to 300. So `k_dV` is 0.0018 at 100 and below, falling in a straight
  line to 0.0004 at 200 and above (**measured**; today's `k_pedal_from_speed` 0.0023 from sortie 10's slow-down to
  10 km/h agrees with the low end). It is an expectation like the others: it moves the pedal with the change, and the
  ball then corrects it. It is not a trim table that the pedal is driven to. Bounded with `rho_d` to 0.5 of the
  collective's movement plus 0.002 per km/h of reference change. Near hover it fades with the existing `λ` blend,
  where the yaw row is solved on heading. *(Superseded 2026-12-04: Y7, "covered by the ball movement, to be shown
  in Stage 2".)*

**What this gives, state by state**

| Collective movement | Stick with it | Pedal with it | Then |
|---|---|---|---|
| Raise from level at 250 | forward 0.29 per 1.0 | right 0.23 per 1.0 | corrected from the measured nose |
| Raise in a climb (speed vector from above) | forward, up to twice that | right | same |
| Raise while sinking (speed vector from below) | less, to none, to a little aft | right | same |
| Lowering out of a climb at 200 | aft about 0.10 to 0.13 per 1.0 | left 0.24 per 1.0 | same |
| A small lowering from level | aft about 0.05 to 0.10 per 1.0 | left | same |
| A large lowering from level (a sink will follow) | almost none at first; forward as the measured angle of attack rises | left | the nose-up that comes with the sink is the airframe's own part, taken from the measured acceleration |

**Checked on the logs**

| Case | What the logs show | What the expectation does |
|---|---|---|
| Clean raises, stick held, 50 to 280 | nose up at every speed, 0.3 to 0.5 s after the collective; peak +5 to +11 °/s² | right sign and size at every speed (it is where `rho_s` was measured) |
| Lowerings out of a climb, law-flown, 120 km/h and above (23) | nose **down** in 21 of 23; median −8.8 °/s² per 1.0, quartiles −12.1 and −5.2. Hand-flown: −2 to −8.5 at all six speeds | aft stick 0.10 to 0.13 per 1.0, worth 6 to 8 °/s²: right sign, right size |
| The sortie 15 lowering out of a climb (29.8 s, 193 km/h, climbing 5.5 m/s, −0.51 of collective) | nose rate changed by +0.9 °/s²: none, as the user says | 0.03 aft in all: within what the correction handles |
| Lowerings while sinking (11) | nose up, median +10.7 | forward stick: right sign |
| Clean large lowerings from level, stick held, 150 to 280 | nose **up** 0.5 to 1.5 s later, peak +2.5 / +4.3 / +7.0 / +8.0 °/s² at 150 / 200 / 250 / 280, as the user says; at 100 none, at 50 nose down | almost none at first, forward only as the angle of attack rises. **Not anticipated**: the measured nose leads here, one loop late |

**What the logs cannot support.** The nose-up after a large lowering from level fits the airframe's own part (the
speed vector swinging below the nose: 8 to 12° within 2 s in those steps, at about 1 °/s² per degree), and that
part is the inconclusive row of 1.0. So it is **not** written into the expectation as a number. First cut, keeping
the user's words as far as the logs allow: stick and pedals move with every collective movement in both
directions by what is expected in the state; where the expectation is not supported (the airframe's part) the
law watches and corrects, as he does. Stage 0 measures the missing part (stick-held lowerings from level and from
a climb at 150, 200, 250); if it is steady enough it enters as `M_air * (alpha_h - alpha_hat)` in the same line.

**Existing constants that already govern this** (grepped in `flight_profile.lua`, step 3a): `stick_counter_kmh` and
`stick_counter_total` are `rho_s` (the same reference-flight numbers, reused). `stick_counter_stay` and
`stick_lead_fade_s` (3.0 s) split today's counter into a part that stays and a lead that fades; the new law needs
neither, because nothing stays unless the measured aircraft keeps asking for it. `collective_raise_smooth_s` (0.4 s,
with a comment *"under the measured 0.5-1 s"*) is today's answer to the same delay `tau_c` answers, from the other
side: today the collective waits so the stick can lead; here the stick's expected movement is timed and the
collective does not wait. `k_pedal_from_collective_rate*` (0.35 to 0.6) are today's `rho_d`; the measured table
replaces them. `k_pedal_from_speed` (0.0023 per km/h, sortie 10) is an expectation of the pedal against speed and is
listed under "what else was checked" (section 8). No existing constant governs the angle of attack or scales a
gain by load, apart from the ball's validity (`ball_load_zero_g` 0.5, `ball_load_full_g` 0.7), which is unrelated.

**The other direction** (*"pitch up/down for deceleration/acceleration moves the collective at the same time by an
appropriate amount"*): already in the structure. The stick-to-lift cell is solved in the same step, and the lift
length wanted for a tilted lift vector is the `n*` of 1.4, so the collective moves with the nose and the bank.

**Pedals.** In forward flight the pedal's first effect explains only 5 to 23 % of the change in yaw acceleration
(**measured**), and a full yaw row would move the pedals five to eight times more than the pilot does (**measured**,
section 6). So the pedal movement at speed is: the expected movement with the collective (1.7a; "the balance movement from the collective column" before amendment 1), plus a slow
movement toward a centred ball, plus damping of yaw the bank does not explain. That is today's pedal content
written as movements. Near hover (Stage 7) the yaw row is solved like the others, on yaw rate toward the heading
reference, blended by the existing `λ` (25 to 80 km/h). *Decision REVISED 2026-12-11 (amendment 14, 1.25 (1)): the yaw
row is not built in Stage 7; today's hover yaw loop is carried as pedal movements at weight (1 − λ). The
sentence stays as written.*

**Amendment 5, 2026-12-05 (1.15).** The pedal movement at speed gains a fourth part, **the pedal that goes with
the turn the bank is about to give** (D5-1; today's `k_turn_coord_pedal` at its measured size), and the expected
movement with the collective takes measured values at 200 and 250 km/h (D5-4). *Superseded 2026-12-05
(amendment 5): "That is today's pedal content written as movements" as the whole list.*

**1.8 Bounds, and what happens at a stop**

Each control has a lower and upper bound for the step: its travel stop; for the pedals the learnt reachable stop
(Y8, Y9, kept); for the collective the ceiling of section 3 and the routine floor (`routine_collective_min`; *superseded
2026-12-05 (amendment 6): no routine floor in the one law, 1.16 D6-1*); and a
per-step movement bound for all four (first cuts below; the output stage's 4.0 /s stays behind it).
**Amendment 2, 2026-12-04:** the movement bounds are 1.5 /s for stick and roll stick, 0.8 /s for the pedals and
0.4 /s for the collective (amendment 2a, 1.12; superseded 2026-12-04: "0.2 /s for the collective (1.11)"). The
collective's bounds for the step are `up_rate` and `down_rate` of 1.12 (superseded: "of 1.11"); there is no stored
ceiling.

1. Solve all four. 2. Clamp each to its bounds. 3. If one clamped, fix it at its bound and solve the remaining rows
again for the free controls. At most three passes of a 4 by 4 elimination.

**Which rows are kept when not all can be met (amendment 1, 2026-12-04).** The three turning rows (pitch, roll,
yaw) come before the lift row: that is rank 1 of "Sane values, always" (controllability before a protective need
before the routine profile), and it stays a fixed rank. *Among* the three turning rows there is no fixed order:
each is weighted by `1 / max(left_i, 0.1)`, so the axis with the least control left to stop what it is doing gets
the largest share of the free controls, and an axis that is steady gives. The weights move smoothly with
`left_i`; nothing switches. That is *"The axis (or other value) that is most in danger of becoming out of control
is priority. What is in control/stable gives."* *Superseded 2026-12-04: "keeping rows in this order when not all
can be met: pitch, roll, yaw, lift".*

**Control left, and the collective ceiling from it.** For pitch, roll and (near hover) yaw:

```
need_i = û_i - (nu_hat_i / G_ii)  -  (omega_i - omega_i*) / (G_ii * T_stop)
left_i = 1 - |need_i|                                   (distance from need_i to the nearer stop; 1.0 = half the travel)
```

**Amendment 1a, 2026-12-04: no sign test in it.** The first version counted a rate as unwanted when it moved away
from the target (in full, or not at all, as the error passed zero) and measured to the stop "on the correcting
side". Both were tests with an edge. What a smooth version needs is the rate that is *wanted*, and that is the
law's own: `omega_i*` of 1.6, the body rate the law is asking for this step. So the unwanted rate is simply
`omega_i − omega_i*`, with its sign, and `left` is measured to whichever stop `need` is nearer. Nothing switches.
`omega_i*` is carried in the law state and written to the trace, so every later replay has it.
**The sign test survives in one place only: the replay over today's logs**, which have no wanted rate. Every
replay figure in this plan is labelled as using it. The nearer-stop form *was* replayed (section 6): it gives the
same result as the side test in all eight sorties. *(Superseded 2026-12-04: `unwanted_rate_i`, "movement away from
the target", and "the stop on the correcting side".)*

`need` is the control position that would hold the present unwanted acceleration at zero and stop the present
unwanted rate within `T_stop`. "Unwanted" is movement away from the target. This is the confirmed reading of *"most
in danger"*: how fast it is going wrong against how much control is left to stop it (*"yes you read it correcly"*).
`G_ii` is the cell of 1.7 at the present load, so a loaded aircraft is credited with the firmer stick it has.

**Amendment 1, 2026-12-04: one continuous dial, no thresholds and no separate guard.** With
`left = min(left_pitch, left_roll, left_yaw)`:

*Decision REVISED 2026-12-11 (amendment 14, 1.25 (1), D14-7): `left_yaw` is not built in Stage 7 (no yaw cell
exists); under 60 km/h the pedals' remaining travel bounds the collective through its own line. The line
above stays as written.*

```
collective ceiling rate = clamp( k_left * (left - left_zero),  -0.8, +0.8 )  per second
pace                    = clamp( left / left_pace, pace_min, 1 )                         (1.2)
row weights at a stop   = 1 / max(left_i, 0.1)                                           (above)
```

- `left_zero` 0.4, `k_left` 2.67 /s, `T_stop` 0.7 s (**first cuts, replayed**). So the collective is free to rise at
  the full 0.8 /s (**existing** bound) with 0.7 or more left, may rise in proportion less down to nothing at 0.4,
  and below that the ceiling comes down, in proportion more, to the full 0.8 /s at 0.1. One straight line; the only
  corners are the two ends, which are the existing rate bound.
- It is the same quantity the pace and the shares read, so there is one measure of "in hand" in the law and no
  second mechanism watching the first.
- That is *"if/when rate of change exceeds what cyclic/pedals can compensate, collective must come down"*, as a ceiling
  of the same kind as the rotor RPM ceiling, and it is what makes the user's pitch-up mechanism part of the law:
  *"Lowering collective makes the lift vector short and therefore the resulting forces from incorrectly aligned
  lift vector are diminished."*

**Amendment 2, 2026-12-04: the same line, inside the collective's gradual pace.**

```
line_left = clamp( k_left * (left - left_zero),  -0.2, +0.2 )  per second        k_left 1.0 /s, left_zero 0.4
```

The collective keeps its normal pace of 0.2 /s with 0.6 or more left, rises in proportion less down to nothing at
0.4, and comes down below that, in proportion more, to the full 0.2 /s at 0.2 left. *Superseded 2026-12-04
(amendment 2): the bounds −0.8 and +0.8 /s, `k_left` 2.67 /s, "free to rise at the full 0.8 /s with 0.7 or more
left", "to the full 0.8 /s at 0.1".* The user: *"lowering gradual as well. Let's not yet add the protective exception,
only if flights show we need it."* Replayed (section 6): this line is below its top for **0.00 %** of s11, s12a,
s12b, s14a, s14b and s14c. Keeping the old "free at 0.7" with the new bound (`k_left` 0.67 /s) would bind 1.27 % of
s12b and withhold 0.11 of collective there: not taken. In sortie 15 the line slows the raise from 179.34 s and
lowers from 179.57 s, as before. What changes is the size: see "Sortie 15 in the new form" in section 3.

**Amendment 2a, 2026-12-04: the same line inside a pace of 0.4 /s.**

```
line_left = clamp( k_left * (left - left_zero),  -0.4, +0.4 )  per second        k_left 2.0 /s, left_zero 0.4
```

The three points on `left` do not move: the full pace (0.4 /s) with 0.6 or more left, no rise at 0.4, the full 0.4 /s
down at 0.2 left. Only the rates between them double. *Superseded 2026-12-04 (amendment 2a): the bounds −0.2 and
+0.2 /s and `k_left` 1.0 /s.* **Replayed** (section 6, amendment 2a; replay only, away-from-target test): the line is
under its top for 0.0 to 2.9 % of mode-1 time in s11, s12a, s12b, s14a, s14b and s14c, and the flown collective rose
faster than it allows for **0.00 %** of each of them. (Amendment 2's "below its top for 0.00 %" meant this second
figure; `left` itself is under 0.6 for up to 2.9 %, as 1.2 already says.) It asks the collective down for 0.37 % of
s14c (the same break episode as before) and for 0.00 % of the other five. Normal pace from 0.7 left (`k_left`
1.33 /s) would put the line under its top for 20 % of s14a and 8 % of s12b: not taken. In sortie 15 it slows the
raise from 179.31 s and lowers from 179.57 s, as before; the size is in 1.12.

**Replayed over the logs** (section 6; load-scaled cells, `T_stop` 0.7 s; **replay only: the unwanted rate by the away-from-target test, because today's logs carry no wanted rate**): the flown collective rose faster than
this ceiling allows for **0.00 %** of s11, s12a, s12b, s14a and s14b; for 0.11 % of s14c (one moment in a break,
0.01 of collective withheld, and the ceiling eases down for 0.3 s there: the same episode the stepped form held
in). In sortie 15 the ceiling slows the raise from 179.3 s (0.39 /s allowed at 179.34, where the flight was still raising at 0.2 to 0.3 /s),
stops it at 179.55 s and is coming down from 179.57 s: **1.85 s before the cut that was flown** and 0.15 s before
the stepped form began to lower. One second later (180.5 s) it has the collective at 0.35 where the stepped form
had 0.62 and the flight had 0.96. It is still a backstop: the collective was already at 0.90 when it first bound.

*Superseded 2026-12-04 (the stepped form):* `left > 0.5`: the collective may rise. `0.3 < left ≤ 0.5`: the
collective may not rise; pace drops. `left ≤ 0.3`: the ceiling comes down at `k_ease * (0.3 − left)`, at most
0.8 /s. With `T_stop` 1.0 s. Replayed: never under 0.5 in s11, s12a, s12b, s14a, s14b; once for 0.6 s in a break
in s14c; in sortie 15 it holds the raise at 179.5 s and starts lowering at 179.7 s, 1.8 s before the cut that
was flown.

**1.9 What is integrated, and the resting trim**

Nothing in the law is an integrator except the three references. The controls themselves are the memory:
`u_cmd = û + Δu`, with `û` read from the cockpit. At rest `ν* = ν̂`, so `Δu = 0` and the controls stay where they
are: that position is the trim for the present weight, speed, wind and temperature. A control on its stop reads as
on its stop, so nothing winds up behind it. The two things still learnt about the game stay in the output stage:
the pedal's reachable stops and the written-against-shown offset.

**1.10 The fast instability at 250 and above: what it needs, and whether this meets it**

*Amendment 3, 2026-12-04: read the heading as "the fast instability at high collective under load". Stage 0 met
it three times, at 200, 258 and 275 km/h, each with the collective at 0.88 to 1.00 and 1.2 to 1.6 g; measured
growth, and the flight in which a stick going in with the raise prevented it, are in 1.13. The four needs below
stand. Need (1): the delay is measured, 0.11 to 0.19 s. Need (2): the effect is measured inside the window at
1 g and 1.4 g, and the unexplained gap is closed. Need (3) is now seen in flight at 275 km/h.*

What it is, from the sortie 15 trace (**measured**, this pass): the stick that would have held the nose still moved
from +0.05 to −0.9 as the angle of attack went from −4° to +21°, about 0.036 of stick per degree. That is a
divergence with a growth time of about 0.65 s at 240 km/h and 0.96 collective (**inferred**; the inventory's 2 s is
for hands-off at a lower collective).

What it needs: (1) the nose acceleration seen and answered within about 0.2 s; (2) the stick's effect known within
about 0.7 to 1.5 of the truth; (3) the angle of attack never allowed to build, because the authority is there early
and gone late; (4) a backstop that takes lift off when the stick is running out.

Whether the design meets it:

| Need | Status |
|---|---|
| (1) delay | Total about 0.15 to 0.2 s (**measured parts**). On a delayed, unstable toy axis the pitch row holds a growth time of 0.4 s with 0.10 s of transport delay, and wobbles or diverges at 0.15 s with the effect under-estimated by half (**toy, sanity only**). Meets it with a margin of about 1.5. Thin, not comfortable **Amendment 2:** the stick now moves at most 1.5 /s, so a correction of 0.15 takes 0.1 s where the plan assumed one step. Against the divergence measured in sortie 15 (0.036 of stick per degree of angle of attack; 0.36 /s of stick at a nose rate of 10 °/s, 0.65 /s at 18 °/s) the bound leaves a factor of 2.3 at the worst rate flown. The toy check is to be re-run with the bound in it (section 6, test (o)) |
| (2) effect | Hand-flown: within ±7 % from 50 to 250, and 57 to 65 at 273 to 276 IAS (**measured**; see the correction in section 6). Law-flown sorties fit 46 to 57 against 65 (Euler rate, small inputs): a 12 to 30 % gap **not explained**. Stage 0's written steps settle it. **Amendment 1:** the effect is now sized by load (44 to 89 from 0.5 to 2 g), which keeps the assumed effect inside the window in a pull or an unloading; load explains only a small part of the law-flown gap, 10 to 13 % remains at 1 g (1.7) |
| (3) early authority | Forward and aft stick have the same first effect, 60 to 70 both ways, to 275 IAS (**measured**). The "half effect forward" in the reference note is the steady nose rate, not the control power. In sortie 15, 0.7 to 1.0 of forward travel was unused until the nose had passed −3° (**measured**) |
| (4) backstop | Control left, above. Silent in passed flights, 1.8 s earlier than the flown cut in sortie 15 (**measured replay**). By itself late: at 179.5 s the collective was already at 0.93. It is a backstop, not the prevention. **Amendment 1:** the continuous form binds at 179.3 s (collective 0.90), lowers from 179.57 s, 1.85 s before the flown cut; silent in the five passed sorties. Still a backstop **Amendment 2:** the lowering is at 0.2 /s, not 0.8 /s. What it loses as a backstop the gradual raise gives back earlier: with the 0.2 /s pace alone the collective would have stood at 0.57 at 179.12 s (0.84 flown) and 0.62 at 179.57 s (0.94 flown), and at 0.46 at 180.50 s where the amendment 1 form had 0.35 and the flight 0.96 (open loop, replay only) **Amendment 2a:** at 0.4 /s the gradual raise no longer does that work. The flown raise was itself about 0.4 /s, so with the pace alone the collective stands at 0.79 at 179.12 s (0.85 flown) and 0.95 at 179.58 s (0.95 flown). The line then lowers it at 0.4 /s: 0.76 at 180.00 s, 0.56 at 180.50 s, 0.36 at 181.00 s (flown 0.96 throughout). So the backstop is between amendment 1's and amendment 2's in strength, and need (3), the stick that goes with the raise, is again what has to prevent the upset (1.12) |

Plainly: the logs show the upset began as a lagging stick with authority to spare, and that is what this form
removes. They do not show that the new law holds a full raise at 245 km/h while sinking in a bank, because the
aircraft would not fly the same path.

**What the logs cannot show:** the closed loop (anything after the first 0.2 s); the delay and gain for small, fast
*written* movements (the pedal's own lag is 0.25 s, **existing** M0-B); the frame rate in mode 1 and what a slow
frame does to the delay; vibration in the body rates above what the hand-flown flights met; the matrix while
sinking nose-low at 250 with high collective (sortie 15 is the only sample, flown by today's law); anything above
276 IAS, below 50 km/h, or in banks over 45°.

**1.11 Gradual on every axis (amendment 2, 2026-12-04)**

**Superseded in part, 2026-12-04 (amendment 2a); 1.12 has the numbers in force.** In this section: the collective's
pace 0.2 /s and every line bound of −0.2 to +0.2 /s now read 0.4 /s; `k_rpm` 0.2 /s per % reads 0.4 /s per % with the
engine factor; `k_left` 1.0 /s reads 2.0 /s; `k_stall` 0.01 reads 0.02 /s per km/h; the high-side line
(`line_rpm_high`, `k_rpm_hi`, `rpm_top`, `down_rate` as a line) is **withdrawn**; the engines' spool line
(`line_engines`) is **withdrawn**; "Every bound in one table" is replaced as a whole by the table in 1.12; U68 to U70
are answered. Unchanged and in force: the look-ahead (`T_rpm` 1.0 s, `rpm_rate`), `rpm_zero` 88 % and its reason, the
non-finite rule for the rotor RPM, "What lift available means", the nose and bank bounds, the stick and pedal top
rates, and the height reference's jerk of 1.1 m/s³ (for the reason given in 1.12).

The user: *"rapid collective increases lead to rapid rise of rotor blade load, that leads to drag on the blades slowing
down the rotor -> rotor RPM limit. So, collective is not bound by cyclic only, but also by the engines capability to
maintain rotor RPM. Petrobrain should aim for gradual collective movements, we're building for normal flight, hard
manouvres are left for the player to fly."* And: *"All the axises should really move gradually, that is what the
S-curves are about. Some can be faster that others, but instantanous large changes are unrealistic and would cause
jerky flight behaviour."*

Units in this section: a control's "/s" is cockpit units per second on its −1 to +1 scale (full travel 2.0). One law
step is 1/30 s.

**The collective's pace.** One number, `c_pace` 0.2 /s, for every collective movement, up and down, whatever asks for
it (a routine change, a needed climb, a ceiling coming down). It is a tenth of the full travel per second: stop to
stop in 10 s, a raise of 0.5 in 2.5 s, 0.0067 per law step. Source: accepted by the user (*"Normal raise pace: about
0.2 /s" - OK*); measured: of 265 pilot raises 71 % peak at or under 0.20 /s and 79 % at or under 0.25 /s (median
0.11 /s), and of 265 lowerings 78 % and 86 % (median 0.11 /s). Range 0.1 to 0.4 /s.

```
up_rate    = min( c_pace, line_left, line_rpm_low, line_stall, line_engines )     per second; each line bounded to -c_pace .. +c_pace
down_rate  = min( c_pace, line_rpm_high )                                         per second; positive: it may lower at that rate
each step:   -down_rate * dt  <=  delta_c  <=  up_rate * dt
```

*(Superseded 2026-12-04 (amendment 2a), the block above: `c_pace` is 0.4 /s; `line_rpm_low` becomes `line_rpm` with the
engine factor; `line_engines` and `line_rpm_high` are withdrawn; `down_rate` is `c_pace`. The block in force is in 1.12.)*

A negative `up_rate` means the collective must come down by at least that much; a negative `down_rate` means it must
come up. If both ask at once (the stick running out while the rotor overspeeds), the upper bound wins:
controllability is rank 1. *(Withdrawn 2026-12-04 (amendment 2a): `down_rate` can no longer be negative, so the two
never meet.)* The routine floor (`routine_collective_min`, −0.5, **existing**) and the travel stops
stay. *(Superseded 2026-12-05 (amendment 6): the one law has no routine floor, 1.16 D6-1; the travel stops stay.)* The trace names which line is the smallest on each side.

**The rotor RPM line looks ahead.** The amendment 1a line read only the RPM's level, so a raise could pull several
percent before it reacted. Now it reads where the RPM will be:

```
rpm_ahead    = rpm + T_rpm * rpm_rate                                T_rpm 1.0 s; rpm_rate bounded to -5 .. +5 % per second
line_rpm_low = clamp( k_rpm * (rpm_ahead - rpm_zero),  -0.2, +0.2 )  per second       k_rpm 0.2 /s per %, rpm_zero 88 %
```

- Still one straight line in the margin, the same form as the other ceiling lines, no threshold: normal pace with
  `rpm_ahead` at 89 % or more, in proportion less down to no rise at 88 %, coming down in proportion below, at the
  full 0.2 /s from 87 %. With the RPM steady this is the amendment 1a line. With the RPM falling at 2 % per second
  the raise begins to slow at an actual 91 % and stops at an actual 90 %.
- `rpm_rate` is the change of the rotor RPM over 0.4 s (12 law steps) after the common 3-step box, computed in the
  shared estimator. Its bound of 5 % per second is the measured range (0.1th to 99.9th percentile of the hand-flown
  flights: −4.5 to +5.7 % per second).
- **Sizes, measured** (`rpm.py` and this pass): the pilot's raises that peak at or under 0.25 /s make the RPM fall
  at 0.5 to 0.8 % per second (median) and 1.6 to 2.4 % per second in the worst tenth; faster raises 1.7 to 2.0 % per
  second (median). So at the normal pace the look-ahead moves the reading by about 1 %, and by 2.4 % in the worst
  tenth. `T_rpm` 1.0 s and `k_rpm` 0.2 /s per % are **first cuts, replayed** (section 6): in the eight law-flown
  sorties the line is below its top for 0.0 to 4.3 % of mode-1 time and asks the collective down for 0.0 to 2.6 %.
  Range `T_rpm` 0.5 to 2.0 s, `k_rpm` 0.1 to 0.4 /s per %.
- **`rpm_zero` stays at 88 %.** The research note's references are references, not hard rules: 95 % ± 2 % normal,
  never under 92 % at high speed, 88 % for at most 30 s. At sustained full collective in the passed sorties the
  rotor sits at 88.9 to 89.2 % (**measured**, s14a, s14b, s14c). A line with its zero at 90 % would ask the
  collective down for 6 to 15 % of mode-1 time in every sortie but one, and 92 % is under for 24 % of the hand-flown
  time. Either would take away *"Full collective as near as rotor RPM limit allows"*. 88 % is the documented
  minimum, and the look-ahead is what keeps the RPM from being pulled through it.
- **Non-finite or invalid RPM** (`rotor_rpm_valid` false, or `math.isfinite` fails where the estimator stores it):
  both RPM lines give 0, so the collective does not move for that step, and the existing output hold hands back if
  it lasts. The 90 % stand-in value of `read_rotor_rpm_pct` is never used as a reading. A valid level with a rate
  that is not yet available (the first 0.4 s of samples) uses the level alone, and the trace says so.

**Withdrawn 2026-12-04 (amendment 2a), this paragraph, its formula and its replay.** The user: *"no, not a problem in
DCS simulation."* The measurements below stay as a record of what the logs show; no line is built from them.

**Rotor RPM, high side: a line of the same form on the lowering.** Asked: does a gradual lowering need an overspeed
line? **Yes, and not because of the pace.** In the pilot's 265 lowerings the RPM rise follows the *size* of the
lowering (+13.6 % per 1.0 lowered) and the rate adds nothing (the two are confounded, as for raises); 6 ended above
100 % and 5 above 101 %, all five at 0.25 /s or slower. In sortie 12b the rotor read over 101 % for 6.1 % of mode-1
time (highest 103.1 %) in a deceleration with the collective near its lower end; BL-16 saw 100 to 101 % the same way.
So a slow lowering reaches it too.

```
line_rpm_high = clamp( k_rpm_hi * (rpm_top - rpm_ahead),  -0.2, +0.2 )  per second     k_rpm_hi 0.2 /s per %, rpm_top 101 %
```

Normal lowering pace with `rpm_ahead` at 100 % or less, in proportion slower to no lowering at 101 %, and above that
the collective comes up, to the full 0.2 /s at 102 %. `rpm_top` 101 % is the documented maximum (for 20 s, a
reference). `k_rpm_hi` is a **first cut**, the mirror of the low side. **Replayed:** below its top for 0.00 % of
s12a, s14a, s14b, s14c, 0.4 % of s11 and s12c, 1.0 % of s15a, and 8.4 % of s12b (the deceleration it is for); 0.5 % of
the hand-flown time. When it binds, lift cannot come off as fast as asked: the deceleration or the descent in
progress eases by its slack (1.4, amendment 2 (c)), which is the user's own point that raising the collective and
holding height pull the same way there.

**What "lift available" means, now that the collective is always paced.** 1.4 needs `c_ceiling`. The gradual pace is
"not there yet", never a shortage; a limit is a shortage. So, with no stored ceiling:

```
c_ceiling = c_hat + (1 - c_hat) * up_rate / c_pace        up_rate >= 0      all lines free: the travel stop
c_ceiling = c_hat + up_rate * T_av                        up_rate <  0      T_av 1.0 s
```

Continuous where `up_rate` passes zero. With every line free, lift is short only when full collective is not
enough, as before. As a line closes, the lift counted as available shrinks in proportion. **First cut.**

**The references must not ask faster than the controls deliver.** Each goal's `j_max` is at most what the control
behind it gives at its pace, or the reference runs ahead and waits on the lead bound: height `G_lift * c_pace` =
5.5 m/s² per 1.0 x 0.2 /s = **1.1 m/s³**; speed `g * nose_rate_max` = 9.81 m/s² x 6 °/s = **1.0 m/s³**; turn
`g * roll_rate_max` = **3.4 m/s³** sideways. The existing value is used where it is smaller (0.5 m/s³ near hover).
*Superseded 2026-12-04 (amendment 2): the existing 5 m/s³ (`goal_jerk_edge_mps3`) and 1.5 m/s³
(`goal_jerk_nose_up_mps3`) as the new law's rows at speed.* The break row's x 3.3 applies to `a_max`; its `j_max`
is under the same caps. The acceleration caps are unchanged (1.0 m/s², 2.0 m/s² from 200 km/h, 1.4 m/s², 6 °/s²).

**Nose and bank (U64, U68).** Nose limits −20° to +20°, in ordinary flight and in a break (the user's number).
Bank limits as proposed and accepted: 20° in a turn, 40° in a break, wanted bank rate at most 20 °/s. The nose rate,
from the logs as asked (`noserate.py`, 341 nose changes, and this pass):

| Nose change | Peak rate, median (90th) | Peak nose acceleration, median (90th) | Time to peak rate | Duration |
|---|---|---|---|---|
| 5° to 10° (141) | 4.9 (7.9) °/s | 8.5 (17.6) °/s² | 0.9 s | 2.1 s |
| 10° to 20° (94) | 8.2 (13.3) °/s | 13.5 (23.5) °/s² | 1.2 s | 2.8 s |
| 20° to 40° (62) | 10.3 (17.0) °/s | 17.2 (31.6) °/s² | 1.6 s | 4.2 s |
| 40° to 90° (36) | 20.4 (29.6) °/s | 28.7 (68.1) °/s² | 2.6 s | 4.9 s |

The flights include axis tests and recoveries, so the two lower rows are not normal flight.

- `nose_rate_max` **6 °/s** (**accepted by the user, 2026-12-04**: *"6 deg/s - OK"*; range 4 to 10 °/s; superseded
  2026-12-04 (amendment 2a): "first cut, pending the user's word, U68"): between the medians of his small and middle
  nose changes.
- `nose_accel_max` **8 °/s²** (**measured**: in his 145 nose changes that peak at 4 to 8 °/s the peak nose
  acceleration has a median of 8.9 °/s², quartiles 7.2 and 12.2; range 5 to 15 °/s²). This is the number that answers
  *"a correction then is fighting a lot of momentum"*: stopping or reversing the asked rate from 6 °/s takes 0.75 s and
  2.25° of nose. From 10 °/s at the same acceleration it takes 1.25 s and 6.25°. A 10° change takes about 2.8 s to
  within 1° (0.75 s to reach 6 °/s, then `K_att` brings it in without overshoot, slowing at no more than 6 °/s²); a
  30° change about 6.2 s.
- No separate bound on how fast the nose acceleration itself changes: the stick's movement bound is that bound
  (1.5 /s x 59 °/s² per 1.0 at 1 g = 88 °/s³).
- `roll_accel_max` **25 °/s²** (**measured**: his 90 bank changes peaking at 12 to 25 °/s have a lower quartile of
  24.3 and a median of 29.8 °/s²; range 15 to 50 °/s²): 20 °/s is reached in 0.8 s.
- `corr_max` 20 °/s² pitch, 60 °/s² roll (**first cuts**: his 90th percentiles are 17.6 to 23.5 and 57 to 60 °/s²,
  and the pitch value is above the 10 to 13 °/s² the sortie 15 disturbance reached). Range 10 to 40, 30 to 100.
- Today's law keeps its own −15° to +15° (`theta_min_deg`, `theta_max_deg`, **existing**); the new values live in
  the `one_law` block.

**Every bound in one table.** Asked of every path: can it give a large change in one step?
*(Superseded 2026-12-04 (amendment 2a) as a whole: the table in force is in 1.12. This one stays as the record.)*

| What moves | Bound | Per law step | Source | Was |
|---|---|---|---|---|
| Collective, any cause | 0.2 /s | 0.0067 | user, 2026-12-04; measured (above) | 0.8 /s (**existing** `collective_ff_rate_max_per_s`) |
| Collective lines: control left, rotor RPM low, blade stall | −0.2 to +0.2 /s each | | the pace | −0.8 to +0.8; −0.3 to +0.8; −0.3 to +0.8 /s |
| Engines' spool line | 0.2 /s at 74 % engine RPM to free at 93 % (**existing**, unchanged) | | it can no longer bind: its lowest value is the pace (U70) | the same line under a 0.8 /s top |
| Stick, roll stick | 1.5 /s | 0.05 | **measured**: the pilot's 99.9th percentile over 0.2 s is 1.48 /s (stick); roll stick 1.02 /s at the 99th and 2.04 /s at the 99.9th | 2.0 /s |
| Pedals | 0.8 /s | 0.027 | **measured**: 99.9th percentile 0.78 /s | 2.0 /s |
| Output stage, shared with today's law | 4.0 /s (**existing** `OUTPUT_RATE_LIMIT_PER_S`) | 0.13 | unchanged; behind the bounds above, so the new law never reaches it (a test says so) | same |
| Wanted nose rate | 6 °/s | | first cut, U68 | 10 °/s |
| Change of the wanted nose rate | 8 °/s² | 0.27 °/s | measured | none |
| Wanted bank rate | 20 °/s | | U64, accepted | same |
| Change of the wanted bank rate | 25 °/s² | 0.83 °/s | measured | none |
| Correction asked, nose / bank | 20 / 60 °/s² | | first cut | "bounded per axis", no number |
| Wanted yaw rate near hover | 8 °/s (**existing** `hover_yaw_rate_max_deg_s`) | | Stage 7 sizes the rest | same |
| References: rate and acceleration | 8 m/s climb and sink; 1.0 m/s² (2.0 m/s² from 200 km/h); 1.4 m/s²; 6 °/s² (**existing**) | | existing | same |
| References: jerk, height / speed / turn | 1.1 / 1.0 / 3.4 m/s³, or the existing value where smaller | | derived from the control paces (above) | 5 m/s³ at speed |
| Pace of changes (1.2) | falls at most 2.0 per second, recovers 0.5 per second | 0.067 | first cut: in sortie 15 `left` fell 0.28 in 0.45 s, a pace change of 0.8 per second | fell at once |
| Slack values (1.4) | 2.0 per second | 0.067 | first cut | switched with the state |
| Expected stick and pedal with the collective (1.7a) | at most 0.5 of the collective's movement: 0.1 /s | 0.0033 | derived | the same share of 0.8 /s |
| Expected pedal with the speed reference (1.7a) | 0.002 per km/h x 5 km/h per second = 0.01 /s | 0.0003 | derived (1.4 m/s² is 5 km/h per second) | same |
| A climb that is needed (`a_need`) | asked up to 5 m/s² (**existing**); delivered at the collective's pace, 1.1 m/s² more each second | | derived; U69 | delivered at 0.8 /s |
| Row weights, lift shares, lines | continuous in `left`, rotor RPM, speed | | by construction; the "no step" sweeps of section 6 | same |
| A limit that changes with the state (bank 20° to 40° and back at a break; the pace row) | the target moves; the wanted rate still passes its rate and acceleration bounds | | by construction | the rate bound only |
| A new command | changes `x_goal` only; the three reference values carry on | | 1.2 | same |

So the largest movement any path can ask in one step is 0.05 of a stick, 0.027 of the pedals and 0.0067 of the
collective. "At full strength" (1.7a, Diagram 2) means full gain inside these bounds.

**Existing constants that already govern this** (grepped in `flight_profile.lua` and `flight_control.lua`, step 3a):
`collective_ff_rate_max_per_s` 0.8, `collective_rate_gentle_min_per_s` 0.2, `spooled_rpm_pct` 93,
`engine_rpm_gentle_floor_pct` 74, `rotor_rpm_warning_pct` 88, `collective_ease_rate_near_rpm_warning` −0.3,
`limits.rotor_rpm_floor_pct` 85, `collective_rate_cap_near_blade_stall` 0.0, `theta_min_deg` / `theta_max_deg` ±15,
`goal_jerk_hover_mps3` 0.5, `goal_jerk_edge_mps3` 5.0, `goal_jerk_nose_up_mps3` 1.5, `heading_accel_cap_deg_s2` 6.0,
`OUTPUT_RATE_LIMIT_PER_S` 4.0, `collective_raise_smooth_s` 0.4. No existing constant bounds a nose rate, a bank
rate, a stick or pedal rate below the output stage, or the rotor RPM's high side (`flight_profile.lua` says of the
high side *"No high-side rotor-overspeed guard is built"*).

**Where the user's words pull against an earlier decision** (said here, not chosen silently)
*(Amendment 2a: the rows for U69, U70 and the backstop are answered or re-sized in the table of the same name in 1.12.)*

| Earlier | Now | What the plan does |
|---|---|---|
| Ground close: *"as quick as he can keep in hand"*, no easing (A2, 2026-12-04) | *"gradual collective movements"*; no protective exception yet for the lowering | The same 0.2 /s for a needed climb. "In hand" now includes the rotor. A needed climb is still exempt from the pace of changes (1.2), and the nose target may come up within its limits, which lends speed for height. **U69** |
| *"slower when the engines are spooled down"* (2026-11-24); sortie 15: "what shaped that raise was the engines' spool ramp, and that stays exactly as it is" | every raise at 0.2 /s, which was that rule's slowest pace | The spool line stays in the code path unchanged and can no longer bind. The rotor RPM look-ahead reads what spooled-down engines do. **U70** |
| *"Fast rate means a fast correction is needed"*; "corrected at full strength" (amendment 1) | *"instantanous large changes are unrealistic"* | Read together: the correction keeps full gain and its own larger acceleration bound (20 °/s²); every control still has a movement bound. The stick's 1.5 /s is his own fastest. Not a decision |
| *"if/when rate of change exceeds what cyclic/pedals can compensate, collective must come down"*, built as a lowering at up to 0.8 /s | *"lowering gradual as well. Let's not yet add the protective exception"* | Lowering at 0.2 /s. The backstop is weaker in rate and the raise it backs is slower; the replay is in section 3. If a flight shows it is needed, the exception is one number (the lower bound of `line_left`) |
| U64's first cut of 10 °/s was "just above the calm nose rates in passed flights (9 °/s measured)" | 6 °/s | Petrovich's nose will move more slowly than today's law does in flights that passed (it exceeded 6 °/s for 0 to 12 % of mode-1 time). Said in Part 1; Stage 2's "100 km/h in about 20 s" becomes about 22 s |
| *"All at once. Full collective as near as rotor RPM limit allows"* | confirmed (Q2: *"yes"*): all three changes together, full collective reached gradually | unchanged in 1.4; the collective gets there at 0.2 /s |

**1.12 Amendment 2a (2026-12-04): pace at 5 s, engine RPM in the rotor RPM line, no high side, stick and pedal pace**

Units as in 1.11: a control's "/s" is cockpit units per second on its −1 to +1 scale (full travel 2.0); one law step
is 1/30 s; rotor and engine RPM are gauge percent (argument x 110).

**The collective's pace.** The user: *"in normal flight small corrections and gradual changes, 0.2/s sounds reasonable.
However if/when there is need for a quick response, I may move the collective 100% in about 2s. But that is rare and
should not be part of Petrovich normal flight. 10s for 100% does sound very slow though. 5s is better."* So `c_pace`
is **0.4 /s**: stop to stop in 5 s, a raise of 0.5 in 1.25 s, 0.0133 per law step, both ways. His own 2 s move
(1.0 /s) is not built. Measured: 89 % of his 265 raises and 97 % of his 265 lowerings peak at or under 0.4 /s (83 %
and 92 % at or under 0.3 /s; 71 % and 78 % at or under 0.2 /s). Range 0.2 to 0.6 /s.

```
line_left  = clamp( k_left  * (left - left_zero),     -c_pace, +c_pace )     k_left 2.0 /s, left_zero 0.4                  (1.8)
line_stall = clamp( k_stall * (V_stall_line - IAS),   -c_pace, +c_pace )     k_stall 0.02 /s per km/h, V_stall_line 315 km/h (section 3)
line_rpm   = the rotor RPM line with the engine factor, below
up_rate    = min( c_pace, line_left, line_rpm, line_stall )        per second
down_rate  = c_pace                                                per second
each step:   -down_rate * dt  <=  delta_c  <=  up_rate * dt         at most 0.0133 per step
```

Three lines, not five. A negative `up_rate` still means the collective must come down by at least that much. The
routine floor (`routine_collective_min`, −0.5, **existing**) and the travel stops stay. The trace names the smallest line.
*(Superseded 2026-12-05 (amendment 6): the one law has no routine floor, 1.16 D6-1; the travel stops stay.)*

**Small changes stay at about 0.2 /s; 0.4 /s is the top.** This is how his two numbers are both kept, without a new
mechanism. The height reference's jerk stays **1.1 m/s³**, which is the lift cell (5.5 m/s² per 1.0) times 0.2 /s: a
routine height change by itself moves the collective at about 0.2 /s. Its acceleration cap (1.0 m/s², 2.0 m/s² from
200 km/h, **existing**) is 0.18 to 0.36 of collective, reached in 0.9 to 1.8 s. The collective goes faster than
0.2 /s, up to the pace of 0.4 /s, only when demands add: a bank going in while climbing (a 40° bank needs 1.31 g,
0.55 of collective, and at 20 °/s of bank rate that alone is 0.27 /s), the correction terms of 1.3 on top of a change,
a climb the ground needs (`a_need`), or a line that asks the collective down. Had the jerk been doubled with the pace
(2.2 m/s³), every small height correction would open at the full 0.4 /s, which is the opposite of what he said. The
references still never ask faster than the controls deliver (0.2 /s asked, 0.4 /s available), so test (p) stands.
*(Not taken: a bound on how fast the collective's rate may change. From +0.4 /s to −0.4 /s it would add up to 2 s to
the lowering that control left asks for.)*

**The rotor RPM line takes engine RPM as an input (U70).** The user: *"Rotor RPM rule must take the engine RPM value as
input, since that directly influences how much torque is applied to the rotor disc. If engine RPM is low, then rotor
RPM protection needs to predict that a collective increase would have a far greater affect on rotor RPM than when
engine RPM is normal/high."*

```
rpm_ahead     = rpm + T_rpm * rpm_rate                                        T_rpm 1.0 s; rpm_rate bounded to -5 .. +5 % per second (1.11, unchanged)
line          = clamp( k_rpm * (rpm_ahead - rpm_zero),  -c_pace, +c_pace )    k_rpm 0.4 /s per %, rpm_zero 88 %
engine_factor = 1 + clamp( (eng_ref - eng) / eng_span,  0,  f_max - 1 )       eng_ref 86 %, eng_span 2.5 %, f_max 2 (amendment 2b; was 4)
line_rpm      = line / engine_factor        while line > 0     (a raise is allowed)
line_rpm      = line                        while line <= 0    (no raise, or the collective must come down)
```

- **What it says.** `engine_factor` is how many times more rotor RPM the same collective increase costs at this
  engine RPM than with the engines up. The raise allowed per second is divided by it, so the rotor RPM is expected to
  fall no faster than it would with the engines up. 1 at 86 % engine RPM and above; 2 at 83.5 % and below (0.2 /s at
  most; amendment 2b). *Superseded 2026-12-04 (amendment 2b): "3 at 81 % (0.13 /s); 4 at 78.5 % and below (0.1 /s)".*
- **No threshold, no step.** The factor is one straight line in engine RPM between 86 % and 83.5 % (amendment 2b; was 78.5 %), the rotor line is
  the straight line of 1.11, and the two halves of `line_rpm` meet at zero. The engines never slow a lowering.
- **It frees itself.** As the collective comes up the engines spool up and the factor falls back to 1. In the 17
  law-flown raises begun under 86 % engine RPM the engines rose at 2.1 to 11.4 % per second at their fastest
  (median 5.9, **measured**), so 78.5 % to 86 % takes about 1.3 s.
- **Why the whole raise side is divided, not only the slope.** A form that only made the line steeper was replayed and
  does nothing: when the engines are spooled down the rotor is running fast (96 to 102 % before those raises), the
  margin to 88 % is 8 to 14 %, and a slope-only factor leaves the full pace until the rotor RPM is already falling.
  That is a rule that reacts, where he asked for one that predicts.
- **`k_rpm` 0.4 /s per %** keeps the three points of amendment 2: full pace with the rotor RPM 1 s ahead at 89 % or
  more, no rise at 88 %, the full 0.4 /s down at 87 %. Keeping the old slope (0.2 /s per %, full pace only from 90 %)
  puts the line under its top for 6 to 15 % of mode-1 time in seven of eight sorties, because the rotor sits at 89
  to 90 % at sustained high collective: not taken.
- **`eng`** is the lower of the two engines (arguments 40 and 41, x 110, calibrated 2026-11-25; **existing**
  `read_engine_rpm_pct`), through the common 3-step box, bounded to 60 to 100 % before the factor is formed.
- **Non-finite or invalid engine RPM** (`engine_rpm_valid` false, or `law_is_finite` fails where the estimator stores
  it): the factor is missing, so the raise side of `line_rpm` gives 0 for that step. The collective does not rise; a
  lowering is not affected; the trace says so; the existing output hold hands back if it lasts. The 100 % stand-in
  that `read_engine_rpm_pct` returns when a read fails is never used as a reading (today's law does use it; the new
  one must not). A rotor RPM that is itself invalid is handled as in 1.11.
- **One engine out** reads as the lower engine far under 83.5 %: the factor is 2 and a raise is at most 0.2 /s
  (amendment 2b; was "under 78.5 %: the factor is 4 and a raise is at most 0.1 /s"). That
  is a sane value, not a design for single-engine flight, which is out of scope.

**What the logs say about engine RPM and droop** (section 6, amendment 2a; `e1.py`, `e2.py`, `r2.py`):

| Engine RPM before the raise | Hand-flown, raises of 0.15 to 0.6 begun under −0.3 collective: rotor droop per 1.0 raised | Law-flown, all raises (flown with today's slower raise below 93 %) |
|---|---|---|
| 86 % and above | 6.4 % (15 raises) | 4.5 to 5.4 % (78 raises) |
| 84 to 86 % | 7.4 % (9) | 2.0 % (3) |
| 82 to 84 % (80 to 84 % law-flown) | 12.6 % (5) | 7.0 % (8) |
| under 82 % (under 80 % law-flown) | 22.6 % (3) | 7.5 % (6) |

- **The direction is supported in both sets**: the lower the engine RPM when the raise begins, the more rotor RPM the
  same raise costs. Hand-flown the ratio is 1 : 1.15 : 2 : 3.5, which is what `eng_ref` 86 % and `eng_span` 2.5 %
  reproduce (1.4, 2.2, 3.2 at the bin centres).
- **The size is a first cut.** It rests on 32 matched hand-flown raises, 8 of them under 84 %. A straight fit over
  all 265 raises finds no engine term (bootstrap interval −0.46 to +0.44 % per 1.0 per % of engine): the effect sits
  at the low end, where the engines were for 1.7 % of the hand-flown time (under 82 %). Engine RPM before a raise
  also goes with the collective position before it (correlation 0.85), so the two cannot be told apart in these
  flights. `f_max` 4 because no raise was logged from under 76.9 % hand-flown; the line is not extended past the data.
  *Superseded 2026-12-04 (amendment 2b): `f_max` is 2, the user's starting value (*"use 0.2/s as starting value, test
  flight shows how it works"*); the measured ratio above is what the flight checks it against.*
- **Law-flown, the ratio is smaller (about 1.5)**, and those raises were already slowed by today's spool rule (median
  pace 0.16 /s under 80 %). That is consistent with slowing the raise being what helps; it is not proof.
- **Replayed on the eight sorties** (`k_rpm` 0.4 /s per %, with the factor): the line is under the full pace for
  0.0 % (s14a), 2.7 % (s12a), 3.7 % (s15a), 3.9 % (s14c), 6.6 % (s14b), 7.1 % (s11), 12.9 % (s12c) and 21.4 % (s12b)
  of mode-1 time, most of it with the collective not rising. The flown collective rose faster than it allows for
  0.00 % of s12a, s14a, s14b, s14c; 0.05 % of s15a; 0.62 % of s11 (0.06 of collective withheld in the longest
  episode); 1.45 % of s12c (0.25 withheld); 1.76 % of s12b (0.57 withheld). The s12b episode is the rotor line
  itself, with or without the factor: a 13 s raise from −0.99 to +0.71 out of a descent that took the rotor from
  102.1 % to 87.5 %. The s11 and s12c figures are the factor: **it is stricter than today's spool rule in flights
  that passed**.
- **Against today's rule, in numbers.** Today's law allows 0.2 /s at 74 % engine RPM, 0.4 /s at 80.3 %, 0.58 /s at
  86 % (**existing**). The new line allows 0.2 /s at 83.5 % and below, rising to 0.4 /s at 86 % (amendment 2b; amendment 2a's line,
  kept below as the stricter case: 0.1 /s at 78.5 % and below, 0.12 /s at 80 %, 0.2 /s at 83.5 %, 0.4 /s at 86 %). Starting a raise at 74 % with the engines spooling at 5 % per second, the collective gains about 0.35 to
  0.4 in the first 2.4 s, where today's rule gives about 0.75 and the plain pace 0.96 (**inferred**; whether the
  engines spool as fast behind a slower raise is not known). This is the cost of the answer and it falls on the
  pull-out from a descent: see the conflict table and Risks.
- **"Lift available"** (1.11, unchanged form) uses `up_rate`, so with the engines spooled down the lift counted as
  available shrinks by the same factor and 1.4 shares it out: the nose target comes up and speed lends for height
  while the collective follows. Spooled-down engines are a limit, hence a shortage, not "not there yet".

**The engines' spool line is withdrawn from the new law (U70).** `line_engines` (0.2 /s at 74 % to free at 93 %,
**existing** in today's law) is not carried over. With the pace at 0.4 /s it would have bound again below 80.3 %
engine RPM (amendment 2's "can no longer bind" was true only at 0.2 /s), and it would then be the "special rule" he
declined. The engine factor is the same physics as an input to the rotor RPM line. Today's law keeps its own rule
unchanged until Stage 8.

**The rotor RPM high side is withdrawn.** The user: *"no, not a problem in DCS simulation."* Gone: `line_rpm_high`,
`k_rpm_hi`, `rpm_top`, `down_rate` as a line, 1.4 (c), the section 4 row, test (l) and the 97 to 104 % sweep in test
(j), Stage 0's deceleration item, Diagram 4's box and Diagram 2's note. The measurements (rotor over 101 % for 6.1 %
of s12b, highest 103.1 %) stay in section 6 as a record. `flight_profile.lua`'s own *"No high-side rotor-overspeed
guard is built"* is therefore still true of both laws.

**Re-derived from the pace, old beside new**

| What | Amendment 2 (0.2 /s) | Amendment 2a (0.4 /s) | How |
|---|---|---|---|
| Collective pace, both ways | 0.2 /s, stop to stop in 10 s | **0.4 /s, stop to stop in 5 s** | user, 2026-12-04 |
| Per law step | 0.0067 | **0.0133** | 0.4 /s ÷ 30 |
| A raise of 0.5 | 2.5 s | **1.25 s** (0.6 s in today's law) | |
| Control-left line | `k_left` 1.0 /s, −0.2 to +0.2 /s | **`k_left` 2.0 /s, −0.4 to +0.4 /s**; same points 0.6 / 0.4 / 0.2 left | replayed |
| Rotor RPM line | `k_rpm` 0.2 /s per %, −0.2 to +0.2 /s | **`k_rpm` 0.4 /s per %, −0.4 to +0.4 /s**, raise side ÷ engine factor; same points 89 / 88 / 87 % | replayed |
| Rotor RPM high side | `k_rpm_hi` 0.2 /s per %, 101 % | **withdrawn** | user |
| Engines' spool line | kept, unable to bind | **withdrawn**; engine factor 1 to 4 from 86 % down to 78.5 % | user; measured direction, first-cut size |
| Blade stall line | `k_stall` 0.01 /s per km/h, −0.2 to +0.2 /s | **`k_stall` 0.02 /s per km/h, −0.4 to +0.4 /s**; same points 295 / 315 / 335 km/h | first cut, not replayable |
| Expected stick and pedal with the collective (1.7a) | at most 0.1 /s, 0.0033 per step | **at most 0.2 /s, 0.0067 per step** | half the collective's movement |
| With each step of collective at 250 km/h from level | 0.002 forward stick, 0.0015 right pedal | **0.004 forward stick, 0.003 right pedal** | 0.29 and 0.23 of 0.0133 |
| A climb the ground needs (`a_need`) | delivered at 1.1 m/s² more each second | **2.2 m/s² more each second**, less with the engines spooled down | lift cell x pace |
| Height reference jerk | 1.1 m/s³ | **1.1 m/s³, kept**: now the routine 0.2 /s under a 0.4 /s top | above |
| Speed and turn reference jerk | 1.0 and 3.4 m/s³ | **unchanged**: they come from the nose rate (6 °/s) and the bank rate (20 °/s) | |
| 150 to 250 km/h | about 22 s | **about 22 s, unchanged**: it is set by the nose (about 3 s to come down 10°), not by the collective | inferred |
| Today's law faster than the pace | over 0.25 /s for 0 to 7 % of mode-1 time | **up over 0.4 /s for 0.0 to 2.7 %** (s15a 2.7 %, s14c 1.5 %, s11 0.2 %, the others 0.0 %); **down over 0.4 /s for 0.0 to 2.6 %** | measured |
| Largest movement in one step, any path | 0.05 stick, 0.027 pedals, 0.0067 collective | 0.05 stick, 0.027 pedals, **0.0133 collective** | |
| Sortie 15, pace alone (open loop) | 0.43 at 178.43 s, 0.57 at 179.12 s, 0.66 at 179.58 s | **0.51, 0.79, 0.95** (flown 0.57, 0.85, 0.95) | replayed |
| Sortie 15, pace and control left | 0.62 at 179.58 s, 0.46 at 180.50 s, 0.36 at 181.00 s | **0.89, 0.56, 0.36** (flown 0.95, 0.96, 0.96; amendment 1 form 0.93, 0.35, −0.05) | replayed |

(Amendment 2 wrote "0.62 at 179.57 s" for the pace alone; that figure is with the control-left line, and the pace alone
gives 0.66. Corrected here.)

**Sortie 15 at this pace.** The raise that was flown ran at about 0.4 /s (0.57 at 178.43 s to 0.85 at 179.12 s), so the
new pace by itself would have changed it very little. Amendment 2's finding that "the gradual raise does most of what
the fast protective lowering did" **no longer holds** and is withdrawn. What is left is what the plan had before
amendment 2: the stick that goes forward with the raise and answers the nose within 0.1 s (1.10, need (3): 0.7 to 1.0
of forward travel was unused while the nose went), and the control-left line as the backstop, slowing from 179.31 s
and lowering from 179.57 s at 0.4 /s. In that event the engines were at 91.8 to 97.3 % and the rotor never under
91.9 %, so neither the engine factor nor the rotor line acts. Open loop, as always: the aircraft would not have flown
the same path.

**Stick and pedal pace.** The user: *"For cyclic change rate, I cannot give a definitive value. Investigate the logs
for how I move the cyclic during normal flight. I typically do many fast and small corrections while larges movemnts
are more gradual."* Measured by the main loop (`stickpace.py`, reference flights, a movement is a run in one
direction of 0.005 or more; reproduced in this pass; the flights include axis tests and recoveries, so the largest
bin is not all normal flight):

| Movement size | Stick: duration, peak rate (median) | Roll stick | Pedals |
|---|---|---|---|
| 0.005 to 0.02 | 0.37 s, 0.07 /s | 0.51 s, 0.06 /s | 0.69 s, 0.04 /s |
| 0.02 to 0.05 | 0.50 s, 0.15 /s | 0.70 s, 0.14 /s | 0.96 s, 0.11 /s |
| 0.05 to 0.1 | 0.66 s, 0.26 /s | 0.81 s, 0.26 /s | 1.18 s, 0.20 /s |
| 0.1 to 0.2 | 0.84 s, 0.39 /s (90th: 0.66 /s) | 0.92 s, 0.41 /s (0.64 /s) | 1.46 s, 0.28 /s |
| 0.2 to 0.4 | 0.95 s, 0.68 /s | 1.18 s, 0.64 /s | 2.05 s, 0.40 /s |
| 0.4 and more | 1.15 s, 1.16 /s (90th: 1.85 /s) | 1.26 s, 1.31 /s | 2.68 s, 0.67 /s |

58 % of his 3997 stick movements are under 0.05. A movement 50 times larger takes 3 times as long: small ones are
quick, large ones take about a second. That is what he says.

- **Where the shaping goes: on what is asked, not on the stick.** The law already has the two kinds he describes.
  (1) A change that is *asked for* reaches the stick through the asked rate, which builds at 8 °/s² for the nose and
  25 °/s² for the bank (1.6), and through `K_rate`, which lets the stick follow with a time constant of 0.25 s. So a
  10° nose change moves the stick by about 0.14 (8 °/s² ÷ 59 °/s² per 1.0 at 1 g), most of it in 0.5 s and all of it
  in about 0.75 s, fastest at 0.54 /s at the start. A bank change moves the roll stick by about 0.16, fastest at
  0.66 /s (**derived**). Both sit between the median and the 90th percentile of his own movements of that size
  (0.84 s and 0.39 to 0.66 /s; 0.92 s and 0.41 to 0.64 /s). (2) A *correction* of what the aircraft does unasked is
  `K_rate` times the rate error: a nose rate 1 °/s off asks 4 °/s², which is 0.07 of stick, and it goes in at once.
  Small because the error is small, quick because nothing shapes it. A large fast stick movement happens only when
  something large is going wrong, and then it must be fast.
- **No bound on how fast the stick's own rate may change.** A stick held to about 1.0 /s² (which would reproduce his
  durations: 0.03 in 0.35 s, 0.15 in 0.77 s, 0.3 in 1.1 s) needs 0.36 s to reach the 0.36 /s that the sortie 15
  divergence called for at a nose rate of 10 °/s, and 0.77 s for a correction of 0.15, against a growth time of
  0.65 s (1.10, **inferred**). The delay margin there is about 1.5 before any of this. So the stick and pedals keep
  only their top rates.
- **The flat top rates stay**: 1.5 /s for stick and roll stick, 0.8 /s for the pedals (amendment 2, his 99.9th
  percentiles over 0.2 s). They are the fastest he ever moves them, not the pace of an ordinary movement; the table
  above is what an ordinary movement should look like.
- **Pedals.** What is asked of them is already slow: 0.23 of the collective's movement (at most 0.09 /s) and 0.01 /s
  with a speed change (1.7a). Their corrections are the ball and the yaw row, inside 0.8 /s. Unchanged.
- **Checked, not bounded.** The replay tool reports the new law's own stick, roll-stick and pedal movements by size,
  in the same run definition, beside the table above (section 6, test (t)), and the Stage 2 card reads it. **The
  remedy if a flight shows asked changes moving the stick more briskly than he does** is one number per axis, a bound
  on how fast the asked acceleration may change (16 °/s³ for the nose, 50 °/s³ for the bank would cap the stick at
  0.27 /s and the roll stick at 0.33 /s for an asked change). Not taken now: it adds about 0.5 s to stopping an asked
  nose rate (1.25 s and about 4° from 6 °/s, where U68's reasoning rests on 0.75 s and 2.25°), and the derived
  movement is already inside his range.

**Where the answers pull against an earlier decision** (said here, not chosen silently)

| Earlier | Now | What the plan does |
|---|---|---|
| *"Normal raise pace: about 0.2 /s" - OK* (2026-12-04, amendment 2) | *"10s for 100% does sound very slow though. 5s is better."* | Both kept: 0.4 /s is the top, and a routine height change still asks about 0.2 /s through its jerk. Not a conflict once 0.2 /s is read as the pace of a small change |
| Ground close: *"as quick as he can keep in hand"*, no easing (A2, 2026-12-04) | U69: the same pace, no faster exception; the 2 s move is *"rare and should not be part of Petrovich normal flight"* | A needed climb is delivered at 0.4 /s at most (2.2 m/s² more each second; a raise of 0.5 in 1.25 s where today's law takes 0.6 s). It is still exempt from the pace of changes (1.2), and the nose target comes up within its limits. Stage 4 replays the recorded terrain profiles with this pace before its card |
| *"slower when the engines are spooled down"* (2026-11-24), built as the spool rule; amendment 2: the rule "stays in the code path unchanged and can no longer bind" | U70: *"no special rule, let the rotor RPM law handle"*, with engine RPM as an input | The spool line is withdrawn from the new law and the engine factor does its work inside the rotor RPM line. The intent of 2026-11-24 is kept; the mechanism is the one he now names |
| Ground close, again | the engine factor makes a raise out of a descent start at 0.1 to 0.2 /s, slower than today's rule (0.2 to 0.58 /s) | **The two answers pull against each other in one case: a pull-out from a descent with the engines spooled down and ground ahead.** The plan follows the later and more specific words (the rotor RPM line, rank 1 of "Sane values, always": aircraft limits before a protective need). What answers first there is the nose (speed lent for height) and the look-ahead's seconds of warning. Stage 0 (g) measures the factor before anything flies on it; Stage 4's card has the case |
| Amendment 2: "the gradual raise does most of what the fast protective lowering did" (sortie 15) | at 0.4 /s the flown raise is barely slowed | Withdrawn as a finding. The backstop lowers at 0.4 /s (amendment 1: 0.8 /s; amendment 2: 0.2 /s). *"Let's not yet add the protective exception, only if flights show we need it"* still stands; the exception is still one number |
| Amendment 2: a line on the rotor RPM's high side, "needed" on the evidence of s12b | *"no, not a problem in DCS simulation."* | Withdrawn. The plan's "Yes" was a reading of the logs; whether it matters in the game is his to say |
| *"Fast rate means a fast correction is needed"*; amendment 2's 1.5 /s and 0.8 /s | *"many fast and small corrections while larges movemnts are more gradual"* | No conflict: asked changes are gradual by the bounds on what is asked, corrections are quick and small, the top rates stay |

**Recorded answers that change no number.** *"lowering feel - that is acceptable"*: the nose dipping slightly on a
lowering out of a climb, and coming up from level after 0.5 to 1.5 s (1.7a), matches what he expects. *"pitch, bank,
pedals and collective are all linear in my setup"*: the cockpit arguments and his hand movements are in the same
scale, so no curve is undone anywhere in the fits or the bounds. *"it was snowfall, -10 deg C ... Presume data is valid
for normal flight"*: the reference flights are used as they are; a cell that turns out to depend on temperature is a
tuning matter for a later flight, and the constants' ranges (±30 %) cover it.

**Every bound in one table (amendment 2a; replaces the table in 1.11)**

| What moves | Bound | Per law step | Source |
|---|---|---|---|
| Collective, any cause | 0.4 /s, up and down | 0.0133 | user, 2026-12-04 (5 s stop to stop); measured: 89 % of his raises and 97 % of his lowerings at or under it |
| Collective in a routine height change | about 0.2 /s | 0.0067 | the height reference's jerk, 1.1 m/s³; user: *"0.2/s sounds reasonable"* |
| Collective lines: control left, rotor RPM, blade stall | −0.4 to +0.4 /s each | | the pace |
| Rotor RPM line, raise side, engines spooled down | 0.4 /s ÷ engine factor: 0.2 /s at 83.5 % engine RPM and below (amendment 2b; was 0.1 /s at 78.5 % and below) | 0.0067 | user (U70); measured direction, first-cut size |
| Stick, roll stick | 1.5 /s at most; no bound on the change of rate | 0.05 | measured: his 99.9th percentile over 0.2 s is 1.48 /s (stick); roll stick 1.02 /s at the 99th, 2.04 /s at the 99.9th |
| Pedals | 0.8 /s at most | 0.027 | measured: 99.9th percentile 0.78 /s |
| Stick for an asked nose change of 10° at 1 g | about 0.14, fastest 0.54 /s, over about 0.75 s | 0.018 | derived (8 °/s² and `K_rate` 4 /s); his own: 0.84 s, 0.39 /s median, 0.66 /s 90th |
| Roll stick for an asked bank change at 1 g | about 0.16, fastest 0.66 /s, over about 0.75 s | 0.022 | derived (25 °/s²); his own: 0.92 s, 0.41 /s median, 0.64 /s 90th |
| Output stage, shared with today's law | 4.0 /s (**existing** `OUTPUT_RATE_LIMIT_PER_S`) | 0.13 | unchanged; never reached by the new law (test (j)) |
| Wanted nose rate | 6 °/s | | user, 2026-12-04 (U68) |
| Change of the wanted nose rate | 8 °/s² | 0.27 °/s | measured; first cut, not objected to |
| Wanted bank rate | 20 °/s | | U64, accepted |
| Change of the wanted bank rate | 25 °/s² | 0.83 °/s | measured |
| Correction asked, nose / bank | 20 / 60 °/s² | | first cut |
| Wanted yaw rate near hover | 8 °/s (**existing** `hover_yaw_rate_max_deg_s`) | | Stage 7 sizes the rest |
| References: rate and acceleration | 8 m/s climb and sink; 1.0 m/s² (2.0 m/s² from 200 km/h); 1.4 m/s²; 6 °/s² (**existing**) | | existing |
| References: jerk, height / speed / turn | 1.1 / 1.0 / 3.4 m/s³, or the existing value where smaller | | derived: lift cell x 0.2 /s; g x nose rate; g x bank rate |
| Pace of changes (1.2) | falls at most 2.0 per second, recovers 0.5 per second | 0.067 | first cut |
| Slack values (1.4) | 2.0 per second | 0.067 | first cut |
| Expected stick and pedal with the collective (1.7a) | at most 0.5 of the collective's movement: 0.2 /s | 0.0067 | derived |
| Expected pedal with the speed reference (1.7a) | 0.002 per km/h x 5 km/h per second = 0.01 /s | 0.0003 | derived |
| A climb that is needed (`a_need`) | asked up to 5 m/s² (**existing**); delivered at the collective's pace, 2.2 m/s² more each second, less with the engines spooled down | | derived; U69, U70 |
| Row weights, lift shares, lines, engine factor | continuous in `left`, rotor RPM, engine RPM, speed | | by construction; the "no step" sweeps of section 6 |
| A limit that changes with the state (bank 20° to 40° and back at a break; the pace row) | the target moves; the wanted rate still passes its rate and acceleration bounds | | by construction |
| A new command | changes `x_goal` only; the three reference values carry on | | 1.2 |

**Existing constants that govern this, checked again for amendment 2a** (grep of `flight_profile.lua` and
`flight_control.lua`, step 3a): the list in 1.11 stands. For the engine factor: `spooled_rpm_pct` 93,
`engine_rpm_gentle_floor_pct` 74 and `collective_rate_gentle_min_per_s` 0.2 are today's spool rule and are not read by
the new law; `ENGINE_RPM_ARG_PILOT_L` / `_R` (40, 41), `ENGINE_RPM_ARG_SCALE_MAX_PCT` 110 and `read_engine_rpm_pct`
(the lower of the two, with `engine_rpm_valid`) are shared and are what the new law reads. No existing constant
bounds a stick or pedal acceleration.

**1.13 Amendment 3 (2026-12-04): what Stage 0 measured, and the numbers in force for Stage 1**

Source for every "measured" here: `stage0-analysis.md` (flight 1: sections 1 to 5; flight 2: F1 to F5). Units as
before: a control's "/s" is cockpit units per second on its −1 to +1 scale; "lift" is the collective, + up.

**Stage 0's verdict: go.**

| Go criterion (section 7) | Measured | Verdict |
|---|---|---|
| Written-step effect within 0.7 to 1.5 of the matrix at 1 g | stick 0.78 to 1.09; roll stick 0.83 to 1.00; collective 1.11 to 1.48 (150 and 250 km/h) | in |
| The same at 1.4 g | stick 0.83 to 1.24; roll stick 0.69 to 1.06, four of five readings 0.80 to 1.06 (150 km/h, 43° bank, 1.37 to 1.43 g) | in |
| Total delay under 0.2 s | 0.11 to 0.19 s; the stick is the longest, 0.19 s by the replay tool's rule at 250 km/h and at 1.4 g | in, thin for the stick |
| Frame rate known | 26.1 to 26.3 law steps per second (0.038 s); frame 6 to 7 ms, 6 frames per law step | known |

Pedals are outside (1.3 to 2.4 of the table) and are not solved on yaw acceleration before Stage 7. That was the
plan already (1.7, "Pedals").

**The law step is 0.038 s (measured), not 1/30 s.** `law_hz` 30 is the setting; 26 per second is what the game
delivers. Two rules follow, and they replace every "per law step" figure and every "one law step is 1/30 s" above:

- **A pace is a rate. The movement allowed in a step is the rate times that step's own time** (`law_dt`, which
  `flight_control.lua` already hands to `update`), with the time taken as at most 0.05 s (**first cut**: the 95th
  percentile is 0.040 s, the longest step met 0.202 s; a long step must not buy a large movement). So in an
  ordinary step: collective 0.0152, stick 0.057, pedals 0.030, expected stick or pedal 0.0076. In the longest
  step counted: 0.020, 0.075, 0.040.
- **A window is a time.** In steps of 0.038 s: the common box 3 steps = 0.115 s (unchanged, `filter_n` 3); the
  load's box 7 steps = 0.27 s. These stay as they are; the plan's "0.1 s" and "0.23 s" for them are superseded
  by these times. The rotor RPM's rate is already declared in time (`rpm_rate_window_s` 0.4 s, read in
  `flight_profile.lua` at `e171a8fc`): 11 steps here, not the "12 steps" written beside it.
- *Superseded 2026-12-04 (amendment 3): "30 Hz set, 27 to 28 achieved" (1.1); "One law step is 1/30 s" (1.11,
  1.12); the "Per law step" columns of both bound tables; "0.05 sticks, 0.027 pedals, 0.0133 collective" in test
  (j), which now reads rate times step time.*

**The effect matrix (1.7), as it stands.**

| Cell | Was | Now | Why |
|---|---|---|---|
| Stick to nose: `k_V * (a_p + b_p * n̂)` | `a_p` 29, `b_p` 30 per g | **unchanged** | Written steps read 0.78 to 1.09 of it at 1 g and 0.83 to 1.24 at 1.4 g. Scaling it down by 0.9 (considered after flight 1) would push the 1.4 g readings up. Not taken |
| Roll stick to bank: `a_r + b_r * n̂` | `a_r` 60, `b_r` 92 per g | **unchanged** | 0.83 to 1.00 at 1 g, 0.69 to 1.06 at 1.4 g |
| The load term (`b_p`, `b_r`) | "if written movements do not show it, both go to zero" | **kept; the fallback is closed** | 1 g against 1.4 g, same method: stick +28 %, +50 %, +33 % (the term predicts +21 %); roll stick +18 %, +32 %, +3 % (+24 %) |
| Collective to lift | +5.5 m/s² per 1.0, fixed | **`6.5 * cos(bank) * cos(nose)`**, the cosine product not under 0.5 | 6.2 to 7.0 at 1 g level (measured); 4.5 to 4.6 in a 43.6° bank, which is 6.3 times the cosine. The row is upward acceleration in the world, and the lift vector is banked: the user's physics (1.0), not a new term. At 40° of bank in a break the cell is 0.77 of level. 6.5 is a **first cut** inside the stated ±30 % |
| Pedal to yaw; collective to yaw (torque) | −47 to −21; −14 to −5 | **unchanged in the table, marked "hand-flown; written steps give about twice"** | Pedal 45 to 58 °/s² at 150 km/h and 42 to 50 at 250 km/h; torque −15 at 1 g, −23 at 1.4 g. Neither is used on yaw acceleration before Stage 7, whose reference flight re-measures both |
| `rho_d`, pedal with the collective | 0.28 at 150 km/h, 0.23 at 250 km/h | **unchanged** (the pilot's own ratios) | Torque over pedal effect, measured: 0.29 (150 km/h), 0.37 (250 km/h), 0.39 (150 km/h at 1.4 g). Up to 0.16 short per 1.0 at 250 km/h: the ball's movement takes it; Stage 2's card reads the ball on a raise. **Superseded 2026-12-05 (amendment 5, D5-4): 0.40 at 200 km/h and 0.50 at 250 km/h, fitted on card 1; 150 km/h and below unchanged** |
| Collective to nose, first effect | 0 in the solve | **unchanged** | +3.3 to +3.9 °/s² per 1.0 in the first 0.18 s at 1 g; **+9.5 at 1.4 g with the collective at 0.64 to 0.72**. Small at 1 g. The larger value is the high-collective theme of 1.10; it belongs to the expectation and the correction |
| Stick position term (1.0, "measured, unexplained") | out of the first cut, to Stage 0 | **out; closed** | The stick stood at +0.16 and −0.02 for the two 1 g blocks; the ratios are 0.90 and 0.89 |
| Lag alignment pitch / lift / roll, yaw | 2 / 1 / 0 steps | **2 / 1 / 2 steps** (roll: **first cut**) | Stick 0.055 to 0.10 s and lift 0.01 to 0.065 s agree with 2 and 1. Roll stick 0.06 to 0.095 s in both flights: 1.5 to 2.5 steps, not 0. The replay tool prints the fit's remainder at 0, 1, 2 and 3 steps on both Stage 0 traces and the build takes the smallest; range 0 to 4 |

- *Superseded 2026-12-04 (amendment 3): the fixed +5.5 lift cell; "lag 0 for roll"; "Stage 0 decides whether
  either earns a cell" (neither does).*
- **What uses the lift cell elsewhere.** "Lift available" (1.4) and `alpha_h` (1.7a) use the cell of the present
  bank and nose. The height reference's jerk **stays 1.1 m/s³** (not re-derived to 1.3): a routine height change
  then asks 0.17 /s of collective, still "about 0.2 /s". A climb the ground needs is delivered at up to
  2.6 m/s² more each second in level flight (was 2.2).
- **One reading held as a risk.** A fit with the airframe's damping in it gives the stick 110 to 117 °/s² at 1.4 g
  and 72 at 1 g (1.5 to 1.6 and 1.2 of the cell). The law has no damping term and compares what it measures 0.1
  to 0.2 s later, which is what the readings above are. But the first instant of a stick movement may be that much
  stronger than the cell, so the bench gate takes it as a case (test (o5)).

**The stick that goes with a collective movement (1.7a), as it stands.**

| Constant | Was | Now | Why |
|---|---|---|---|
| `rho_s(V)`, forward stick per 1.0 of raise from level | 0.09 / 0.10 / 0.16 / 0.22 / 0.29 at 50 / 100 / 150 / 200 / 250 km/h | the same, and **0.37 at 275 km/h**; held at 0.37 above | Flight 2: 0.33 per 1.0 going in with a raise of 0.3 held the nose within 0.9° for 3.8 s at 273 km/h with the collective ending at 0.88. What it needed was 0.34 to 0.40. With the stick held the same raise reached +47 °/s (flight 1) |
| `alpha_level(V)`, the angle of attack in level flight | −5 / −3 / −2.5 / −4.5 / −6.5 / −9.5° at 50 to 280 km/h | −5 / −3 (not re-measured) / **−0.7 / −2.3 / −4.5 / −6.9°** at 150 / 200 / 250 / 275 km/h; held above | This aircraft, as flown in both Stage 0 flights, sits 2° higher than the reference flights at every speed. With the old table the state factor at 275 km/h is 0.82, not 1, and the expected stick a fifth short |
| Where a raise's nose effect turns round | `alpha_0` +2°, one angle for every speed: `f = (alpha_0 − alpha_h) / (alpha_0 − alpha_level(V))` | **`alpha_span` 4.5°** above the level angle of that speed (**first cut**): `f = 1 + (alpha_level(V) − alpha_h) / alpha_span` | Flight 2: sinking 5.5 m/s at 252 km/h with the angle of attack at +1.5°, a raise put the nose **down** (−3.0 °/s² at 0.4 s, 0.14 of aft stick per 1.0 for the first 0.7 s). That run puts the turn-round at −0.5° to +0.9°, which is 4 to 5.4° above the level −4.5°; the 294 events of 1.0 put it between −1° and +3°. **Why the form changes:** with the measured level table the old line divides by `alpha_0 − alpha_level`, which at 150 km/h would be 0.7°, so 1° of angle of attack would swing `f` over its whole range. The new line is the same one at 250 km/h and has the same slope at every speed (0.22 per degree; the angle of attack's noise is 0.32°). It is still 1 in level flight at every speed, where `rho_s` was measured |
| Bounds of the state factor `f` | −0.5 to 2 | **−0.5 to 1.5** (**first cut**) | `f` reaches its top in any steady climb. At 1.5 the expected aft stick on the three measured lowerings out of a climb is worth 1.5 / 2.1 / 5.0 °/s² against 2.3 / 2.6 / 3.6 measured (flight 1). No raise in a climb is measured |
| `tau_c`, the lag of the expected stick behind the collective | 0.25 s (first cut) | **0.25 s, supported** | Flight 2: with stick and collective moved together the nose first dipped (−1.0 to −2.0 °/s² at 0.3 to 0.4 s), then met the nose-up at 0.7 to 1.2 s. The nose answers the collective 0.3 to 0.4 s late |
| `d_down` | 0.35 | **0.35** | Right sign and within 20 to 40 % on the measured lowerings out of a climb |
| The airframe's own nose moment, `M_air * (alpha_h − alpha_hat)` | "if it is steady enough it enters" | **out; closed** | Three collective positions, three answers: stable at low collective (−0.3 to −1.1 °/s² per degree), nothing at +0.15 (−0.05), divergent at 0.9. One number cannot be all three. The law watches and corrects |

- **What the state table of 1.7a reads now:** raise from level at 275 km/h, forward 0.37 per 1.0; raise in a
  climb, forward up to 1.5 times the level amount; raise while sinking, none when the angle of attack is 4.5°
  above its level value (0° at 250 km/h), aft beyond that, up to half the level amount.
- **All of these are sizes of the expectation, not of the law.** A fifth of the expected stick on a raise of 0.3
  is 0.02 of stick, about 1 °/s² of nose. The correction takes that out in a step or two. They are set so that
  the case that matters, a raise at high collective, starts right.
- **The level angle of attack moves with weight and load-out.** Stage 1's and Stage 2's cards are flown in the
  mission the Stage 0 flights used. If a card in another load-out shows the nose dipping or lifting on every
  raise by the same amount, this table is the first place to look.
- *Superseded 2026-12-04 (amendment 3): `alpha_0` +2° and the line `f = (alpha_0 − alpha_h) / (alpha_0 −
  alpha_level(V))`; `alpha_level` −2.5 / −4.5 / −6.5 / −9.5°; `f` bounded to
  −0.5 to 2 ("Raise in a climb: forward, up to twice that"); "Stage 0 measures the missing part ... if it is
  steady enough it enters as `M_air * (alpha_h - alpha_hat)`".*

**The instability (1.10), as measured.**

- **It is tied to high collective under load, not to 250 km/h.** Three pitch-ups in flight 1, at 200, 258 and
  275 km/h, each with the collective at 0.88 to 1.00 and 1.2 to 1.6 g. Each time 0.6 /s of forward stick did not
  stop it once it ran. With the collective under 0.6 the same airframe is stable or neutral in angle of attack.
- **Growth, measured:** raise from 0.62 to 0.92 at 275 km/h, level, stick held: pitch rate 2.5 °/s at 0.7 s,
  5 °/s at 1.25 s, 10 °/s at 2.5 s, then doubling every **0.72 s** (growth by e in 1.04 s). The first 2 s are slow.
  Sortie 15's inferred 0.65 s (at 0.96 collective, sinking) is the harsher case and stays the toy's.
- **Stick used per degree of angle of attack once it runs:** 0.039 to 0.044 (sortie 15: 0.036). Past about 20° of
  angle of attack the whole forward travel did not stop the nose.
- **Prevention works where it was tried.** A stick going in with the raise kept the angle of attack within 1° at
  275 km/h and 0.88 collective (flight 2). That is need (3) of 1.10, seen in flight.
- **A steady 1.4 g at 200 km/h needs the collective near the top** (0.86 in flight 1's turn). So a 40° break at
  200 km/h and above is inside this regime by its nature. Stage 5's card is where that is flown; the bench gate
  has the case first (test (o4)).
- **U74, answered: no new rule.** The collective above 0.85 is not made an input of its own. The parts the plan
  has (the expected stick with the collective, the pace, the control-left line) are what must cover it, and
  test (o4) is where that is shown before anything flies.
- *Superseded 2026-12-04 (amendment 3): the heading "The fast instability at 250 and above" reads "at high
  collective under load"; in the table of 1.10, need (2)'s "a 12 to 30 % gap not explained" is closed (written
  steps are 0.78 to 1.24 of the matrix).*

**The engine factor (1.12): first values kept.** From a descent at lift −0.65, a raise of 1.0 to lift +0.35,
flown three times (flight 2, F4):

| Engines at the raise | Pace | Rotor RPM lost | Fastest fall | Lowest rotor RPM |
|---|---|---|---|---|
| 88.2 % | 0.4 /s | 1.7 % | 0.78 %/s | 95.0 % |
| 78.4 % | 0.4 /s | 4.2 % and still falling | 1.47 %/s | 93.6 % |
| 78.5 % | 0.2 /s | 2.5 % | 0.59 %/s | 95.2 % |

- **`f_max` 2 is confirmed at 78 %:** the same raise costs 2.4 to 3 times more rotor RPM by depth, 1.9 times by
  fall rate. At half the pace the rotor falls no faster than with the engines up, which is what the factor is for.
- **`eng_ref` 86 % and `eng_span` 2.5 % stay; neither is sized closer.** No raise was begun between 80 % and 88 %.
- **The engines spool at 6.3 %/s behind a 0.2 /s raise and behind a 0.4 /s raise alike** (was "not known"), and
  pass 86 % after 1.7 to 1.9 s (was "about 1.3 s"). So the factor shapes the first 1.5 s and then lets go. With
  it, a raise of 1.0 takes about 3.3 s where 2.5 s was flown (**inferred**).
- **The deepest part of the droop comes after that**, 3.4 to 4.5 s in, with the engines at 90 to 92 %. The rotor
  line's own 1 s look-ahead is what watches it. Wider factor values that would reach it (`eng_ref` 90 % or 92 %)
  were replayed on the eight sorties: under the full pace for 8 to 61 % of mode-1 time, withholding up to 0.19
  and 0.41 of collective that was flown and passed. Not taken; the rotor's lowest here was 5.6 % above the line.
- **`T_rpm` 1.0 s stays** (the prediction is wrong by 0.14 to 0.34 % in these raises, 0.35 to 1.0 % without it);
  its range is 0.5 to 1.0 s, not to 2.0 s (flight 1: at 2.0 s it is no better than none). `k_rpm` and `rpm_zero`
  were not reached by any planned raise and stay.
- **The rotor's droop follows the size of a raise and where the collective ends; the fall rate follows the
  pace** (flight 1 (f): four times the pace, 0.27 % deeper, 2.4 times faster). **Steady rotor RPM by collective**
  (measured): 95.9 to 96.4 % at 0.03 to 0.11; 95.3 to 95.4 % at 0.25 to 0.37; 94.6 % at 0.61; 89.2 to 89.5 % at
  0.83 to 0.90 in a climb at 200 to 250 km/h. So in a full-power climb at 200 to 250 km/h the rotor line is what
  sets the top of the collective, routinely. That is the design; it is said here so that it is not read as a
  fault on a card.
- **`rpm_rate`'s noise** is 0.01 to 0.08 %/s in quiet flight (measured). At `k_rpm` 0.4 /s per % and 1.0 s that is
  at most 0.03 /s of collective pace.

**Hand-back, with U73 (section 3, U71).** The list is now four, any one of them:

```
nose beyond -30 or +30 deg                          for one step
bank beyond 60 deg                                  for one step
under 40 km/h indicated and sinking faster than 6 m/s   for one step
yaw rate beyond 40 deg/s, either way                for 2.0 s without a break          (U73, first cut)
```

- **Why the fourth.** Flight 1 ended in a yaw spin at 56 to 81 °/s with the nose, the bank and the sink all
  inside the first three. The yaw rate is the body yaw rate the law already reads. The 2.0 s is counted in
  time, not steps: it grows by the step's time while the rate is beyond 40 °/s and returns to zero the step it
  is not.
- **Replayed, all four:** silent in s11, s12a, s12b, s14a, s14b and s14c (yaw rate at most 13 °/s there; the
  heading rate stands in for the yaw rate in sorties flown before Stage 0), and in all of flight 2. They fire only
  in s12c's and s15a's losses of control and in flight 1's upsets. In flight 1's last upset the nose threshold is
  crossed at 1933 s and the yaw one would be at 1943 s.
- **Non-finite yaw rate:** the signal is missing for the step (1.1). The count neither grows nor returns to
  zero; the existing output hold hands back if it lasts.
- **Known, and left as it is (U74):** in the two law-flown pitch-ups the nose threshold is crossed 0.4 to 0.5 s
  after the stick reached its stop, with the nose still rising at 16 to 20 °/s. The player is handed +30° and
  rising. The answer is prevention, not an earlier threshold.
- New constants: `handback_yaw_rate_deg_s` 40 (range 30 to 60), `handback_yaw_rate_s` 2.0 (range 1 to 3).
  **Existing constants checked** (`flight_profile.lua`, `flight_control.lua`): `hover_yaw_rate_max_deg_s` 8 is
  the wanted yaw rate near hover, a fifth of this; `check_envelope` releases today's law on the rotor floor,
  blade stall, vortex ring and a bad value, and has no attitude or yaw-rate cause. No existing constant governs this.

**Today's law in a turn roll-in (measured, flight 2), and what it means here.** "Turn left" at 150 km/h with
today's settings rolled at 31 °/s, went 10.5° past the bank it was then asking (56.7°), took the collective from
0.08 to 0.79 in 3 s and reached 1.67 g and +20 °/s of pitch rate before it was stopped by hand. Slowed to 12.5 °/s
it went 3.8° past and held a steady turn. Flight 1's upset at 200 km/h began the same way. Today's law is left as
it is (the user, amendment 2c). The new law's bank rate is at most 20 °/s building at 25 °/s², between the two; it
is not shown that this leaves no overshoot. So: test (u) on the bench, and the turn and break cards read the bank
overshoot. The one-number remedy, if a card shows it, is `roll_rate_max`.

**Not measured, and what waits on it:** the wind leg (nothing; cards in calm air until it is flown); a raise
from spooled-down engines to full collective (Stage 4's card); the pedal's effect, properly (Stage 7).

**1.14 Amendment 4 (2026-12-05): what the first flight of the law showed, and what changes**

The flight: `docs/acceptance/2026-12-05-bl-b154-values-flight.md` (the user's words, the readings, the SAU table).
What flew: `test/bl-b154-flight-values` at `9a455e51` (the bench candidates of `bench-stage1-remedies.md`, each
switchable in flight). Trace: recorder session `b154-values`, 55 852 rows at 26 per second. Mission air was calm
(the ground track and the nose's heading plus the exported sideslip agree within 3° through every turn read).
Everything "measured" below is read from that trace by a scratch script; everything "bench" is the toy, sanity
only. The bench scripts kept from this pass are `bench/turns.lua` and `bench/heading_candidate.py`.

**(1) Adopted from the flight: three changes that flew, with the values that flew**

| What | Before | Now | What decides it |
|---|---|---|---|
| Pitch rate gain, `one_law.k_rate_pitch` (new; pitch line of 1.6 only) | 4.0 /s, shared with roll | **1.5 /s**; range 1.0 to 2.5 /s | **measured in flight**, hold at 200 km/h and 500 m, 15 s each: 4.0 /s, the stick circles ±0.25 at 1.13 Hz (nose rate sd 1.24 °/s); 2.5 /s, ±0.05 at 1.33 Hz (0.21 °/s), the user: *"cyclic keeps moving in a circular fashion \*constantly\*, not good"*; 1.5 /s, ±0.001 (0.01 °/s), the user: *"about still, acceptable."* Held at 250 km/h too (±0.001, nose rate sd 0.04 °/s). Written steps of 0.05 flown at 1.5 /s at 200 and at 250 km/h without an upset |
| Roll rate gain, `one_law.k_rate` | 4.0 /s | **4.0 /s, unchanged**, roll only | measured: with the wanted bank moving steadily at 8.5 °/s the bank follows 3.4° to 4.5° behind (0.4 to 0.5 s). The 7° the bank went past in the roll-in is a step of the wanted bank, not the roll loop; (2) below |
| The floor's bound on the wanted upward acceleration (1.3, section 3) | `a_u* = max(a_u*, a_need)` | `a_u* = max(a_u*, a_lo)`, `a_lo = a_need − a_free × max(0, 1 − a_need / a_ref)`, `a_free` = `a_u_d_down_max_g` × g (2.9 m/s², existing), `a_ref` = `alt_accel_cap_mps2` (1.0 m/s², existing). "Binds" means `a_lo > a_u*` | the plan's line could never ask downward (bench: a 100 m climb still climbing 8.1 m/s after 60 s). **Flown:** a take at 166 km/h and 323 m while climbing 3.4 m/s was level in about 4 s; 500 m to 600 m and back peaked at 605 m and bottomed at 496 m. No new constant |
| The generator's braking line (1.2) | `v_des = sign(e) × sqrt(2 × a_max × |e|)`, lag `T_a = 1 / omega` | the stop distance the generator itself needs: `a_b(v) = min(a_max, sqrt(j_max × v))`, `d(v) = v² / (2 × a_b) + v × (K × T_g + a_b / (2 × j_max))`, `v_des` the largest rate up to `v_max` with `d(v) ≤ |e|`, `T_g = a_b(v_max) / j_max` in place of `T_a`. `K` = `one_law.gen_end_share` **2.0** (first cut, range 1 to 4) | **flown both ways on one heading change of 90° at 200 km/h:** the square-root line went 29° past and then swung ±35° with a period of about 28 s, the bank reaching 43.7°; switched to the stop distance at t 519.6 s, in the same swing, it was inside ±5° by t 550 s. The heights above are this generator. A row with `j_max` zero or non-finite moves nothing (the reference holds) |

- *Superseded 2026-12-05 (amendment 4): the first line of 1.2's formula and "`T_a` is one time constant per goal";
  `a_u* = max(a_u*, a_need)` in 1.3 and section 3; "`K_rate` 4.0 /s" for pitch in 1.6 (it stands for roll).*
- The in-flight switch `gen_stop_distance` is not carried over: the square-root line is gone, not kept as an option.
- **What the bench says at 1.5 /s** (the flown law, `bench/remedies_grid.lua` and `bench/margins.lua`): every case
  that passed at 2.5 /s passes at 1.5 /s. Better: the harsher inferred growth (0.65 s) after a 5 °/s kick is now
  held (2.5 /s handed back at 5.6 s); (o5) at 0.7 in the climb reads 0.00 °/s on the grid at both gains (the test branch's own test read 0.507 °/s
  against its 0.5 °/s limit with 2.5 /s, so the two measures differ; the implementer re-reads it at 1.5 /s); the stick's true effect may be 0.60 to 1.90 times the cell on a
  neutral nose (0.60 to 1.70 at 2.5 /s) and 0.80 to 1.80 on the measured 1.04 s growth (0.90 to 1.60). Worse: a
  5 °/s kick on a neutral nose moves the nose 2.7° and is quiet after 5.9 s (2.2° and 4.1 s at 2.5 /s); in the
  break case (o4) P1 the nose ranges −3.5° to −0.8° (−2.8° to −1.3°). Still not held: a growth of 0.40 s on the
  measured delay path (hand-back at 6.7 s), which is faster than anything measured (1.04 s) or inferred (0.65 s).
- **So the bench tests are re-based on 1.5 /s:** the profile's default is 1.5 /s; the three strict xfails ((o1),
  (o5) at 1.6 twice) become plain passes; the test branch's extra xfail ((o5) at 0.7, climb) is re-read at 1.5 /s and comes back to the plan if it
  still does not pass;
  the 0.65 s growth with a 5 °/s kick becomes a pass that is asserted; the 0.40 s case stays a recorded reading.
- **The toy was more forgiving than the aircraft, and the plan now says so.** At 2.5 /s the toy is quiet (nose
  rate swing 0.01 to 0.02 °/s on the measured delay path) and the aircraft circled at 1.3 Hz. A swing at 1.1 to
  1.3 Hz is what a delay of about 0.2 s around a rate loop gives, so the loop in the air has more gain or more
  delay than the toy's, by a factor of at least 1.7 (2.5 over 1.5). It is not known which. The written steps
  flown at 1.5 /s (t 305.8 to 348.1 s at 200 km/h, t 1112.6 to 1155.2 s at 250 km/h) are in the trace for the
  replay tool to fit; test (ac) of section 6 turns the answer into a bench case. Until then **a bench pass on the
  pitch loop is necessary and not sufficient**, and a gain is only raised in flight.

**(2) The turns: what the trace shows**

Three things, in the order they matter. The first two are the law's; the third is why they bite.

*(a) The lead bound hands the reference the aircraft's own turn rate, in both directions.* 1.2's "a reference
that cannot be followed waits" was built as: more than 5° apart, put the reference 5° from the nose **and set its
rate to the measured rate**. The wanted turn rate is then the measured rate plus or minus 0.3 /s × 5° = 1.5 °/s,
whatever the generator had planned. Every step of the wanted bank in the flight is that line switching on:

| Turn | Moment | Wanted turn rate, °/s | Wanted bank, ° | Measured nose rate, and the check |
|---|---|---|---|---|
| 30° at 250 km/h, roll-in | t 1167.67 to 1168.09 s | 5.00 → 1.44 | 37.4 → 12.1 | 0.1 °/s; 0.1 + 1.5 = 1.6 |
| the same turn, nose 5.7° past the goal | t 1179.07 to 1179.49 s | −0.65 → +2.27 | −4.0 → +16.6 | 3.83 °/s; 3.83 − 1.5 = 2.33 |
| 90° at 200 km/h, nose 0.5° before the goal | t 374.69 to 375.00 s | 1.88 → 6.34 | 12.0 → 36.8 | 7.8 °/s; 7.8 − 1.5 = 6.3 |
| 20° at 250 km/h, roll-in; then 4.6° past | t 1417.0 to 1417.6 s; t 1425.0 to 1425.6 s | 3.76 → 2.15; −0.23 → +2.11 | 28.8 → 17.5; 0.1 → 16.5 | 0.7 °/s; 3.63 °/s |

  - *The 90° turn's 43°.* The generator began to brake at the right place (t 372.4 s, 19° before the goal, at
    6.7 °/s) and the bank came off from 36° to 20°. At the goal the nose was still turning at 7.8 °/s (why: (c)).
    It got 5° ahead of the reference, the bound gave the reference the nose's 7.8 °/s, and for the next 3.4 s the
    law asked for the nose's own rate less 1.5 °/s: 36° to 38° of bank again, through another 43°. The reference
    did not run past the goal by its own plan; it was carried past it.
  - *The roll-in's 7°.* The wanted bank dropped 25° in one step while the bank was rising at 19 °/s. Stopping
    19 °/s at the 25 °/s² bound takes 7.2°. The bank peaked 34.9° against a wanted 25.6°.
  - A step of 20° to 25° in the wanted bank is itself outside "nothing jumps" (1.11) and "sane values, always".

*(b) The heading loop is closed on the nose, and the nose does not sit on the speed vector while it turns.* The
bank turns the speed vector at once; the nose comes after it, through the fin and the pedals.

| Reading | 90° at 200 km/h | 30° at 250 km/h | 20° at 250 km/h |
|---|---|---|---|
| Roll-in: how far the nose had moved when the bank was already at 24° to 32° | +1.9° (bank 32°, 3.0 s in) | −0.6°, the wrong way (bank 32°, 2.6 s in) | +0.4° (bank 24°, 2.5 s in) |
| Sideslip in the turn (speed vector right of the nose) | 7.3° to 10.2° at 6.2 °/s | 3.4° to 5.8° at 3.3 °/s | 4.0° to 4.4° at 3.2 °/s |
| Roll-out: nose rate while the bank fell | 6.8 → 8.4 °/s, bank 36° → 15° | 3.6 → 4.2 °/s, bank 26° → 6° | 3.5 → 3.7 °/s, bank 23° → 3° |
| Sideslip after the roll-out (nose on the far side) | −7.5° | −5.1° | −4.1° |
| Where the speed vector was when the nose reached the goal | 2.5° past | 1.9° past | 2.7° past |
| Furthest past the goal: nose; speed vector | 43.3°; 37.5° | 12.8°; 7.9° | 12.1°; 8.2° |

  The slow swing afterwards is the same loop at rest: at 250 km/h the heading swings ±2° to ±4° about the goal with a
  period of 15.3 s, the bank ±5° to ±8°, the sideslip ±1.4° to ±1.9°, each swing 22 % smaller than the last. The
  nose's rate peaks 2.3 s after the bank's. A heading held through the bank on a signal that answers 2 to 3 s
  late is lightly damped at 0.3 /s; that is the ±3° to ±5° hunting, with no generator and no lead bound in it.

*(c) Why the nose was so far off the speed vector: the collective was on its stop in every turn, and the pedals
were behind it.* The tuning file in use sets the ordinary turn's bank limit to 45° (`MAX_TURN_BANK_DEG`; the
default is 20°), so a heading change asks for whatever the lift can give.

| Reading | 90° at 200 km/h | 30° at 250 km/h |
|---|---|---|
| Collective (lift terms) | +1.00 for about 8 s | +1.00 for about 3 s, then 0.93 to 1.00 |
| Rotor RPM, before and lowest | 95.9 %, 89.6 % | 95.4 %, 89.3 % (the limiter went from pace to the rpm line) |
| Bank held, load | 34° to 38°, 1.20 to 1.24 g | 21° to 26° after sharing, 1.08 to 1.13 g |
| Speed, height | 200 → 217 km/h, −5.9 m | 250 → 256.6 km/h, −6.4 m |
| Ball, pedals | 0.10 to 0.22 out, pedals 0.14 → 0.76 | 0.08 to 0.32 out, pedals 0.22 → 0.63 |

  - By the user's rule (*"100% is ok as long as it does not lead to other problems like rotor RPM dropping too
    low, or the other axises going out of control"*, *"89% rotor RPM is fine"*) the collective and the rotor are
    inside what is allowed. The axis that was not in hand is yaw: the ball stayed 0.1 to 0.3 out for the whole of
    each turn, the pedals still moving right when the turn ended.
  - At 250 km/h a collective 0.72 higher gave about 0.1 g, not the 0.43 g the lift cell of 1.13 predicts for a small
    movement: with the rotor 6 % slower a full raise gives little. This aircraft, as loaded, holds about 25° of
    bank level at 250 km/h. Recorded; the sharing of 1.4 handled it (share 0.2 to 0.5) and is not changed.
  - After the 20° turn the pedals stood at 0.42 to 0.37 with the collective back where it began (0.21 before the
    turn). The ball's movement takes that off at about 0.03 /s, so about 6 s: that is the nose on the far side.

*What it is not.* Not the roll gain ((1), row 2). Not the heading row's `a_max` or `j_max`: the reference alone
ends a 90° change 0.2° past (bench) and began braking in flight where it should. Not the generator.

**(3) The changes**

*D4-1. A reference waits by slowing its own clock. It never takes a value from the aircraft after the take.*

```
dir      = sign(v_ref)                         (sign(e + goal_rate) while v_ref is zero)
ahead    = wrap(x_ref - psi_s) * dir           how far the reference is in front, the way it is going
wait     = clamp( (lead - ahead) / ((1 - wait_from) * lead), 0, 1 )
generator step of 1.2 with  dt * pace * wait
psi_dot* = v_ref * wait + k_psi * wrap(x_ref - psi_s)
```

  - `lead` is `lead_heading_deg`, 5° (existing). `one_law.lead_wait_from` **0.8** (new; first cut, bench; range
    0.5 to 0.9): the clock is whole until the reference is 4° in front and stopped at 5°. `wait` multiplies the
    step's time exactly as `pace` already does, so this is the existing mechanism with one more factor, and the
    reference's value, rate and acceleration are all continuous. Nothing is stored (Co-moving Fields).
  - **One-sided by construction.** With the aircraft in front of the reference, `ahead` is negative, `wait` is 1
    and the reference carries on to its goal and stops there; the `k_psi` term then pulls the aircraft back, as
    far as the bank limit allows. A nose swinging past the goal can no longer move the reference.
  - Cost, bench: a break's roll-in to 40° takes 3.46 s at 200 km/h (3.31 s before) and 4.52 s at 150 km/h
    (5.40 s). At `wait_from` 0.5 they were 5.09 s and 6.65 s, which is why 0.8.
  - `lead_bound_value` is no longer called for heading. **Speed and height keep theirs for now** (not flown as a
    fault: both heights ended within 5 m). They have the same property and it is a named risk with a bench case.

*D4-2. The bank steers the speed vector's heading; the pedals bring the nose to it.* This is 1.0's own physics
(*"Speed vector is attached to CG"*; the lift vector turns the speed vector, the airframe pivots about the CG):
the heading row had been reading the airframe.

```
beta       = clamp( sideslip, -15 deg, +15 deg )      exported sideslip, + with the speed vector right of the nose
psi_s      = psi + beta - beta_rest                   the steered heading; read wherever 1.2 and 1.3 read psi
beta_rest -> beta with 5 s, only while |v_ref| < 0.3 deg/s and |bank| < 5 deg; bounded to +-3 deg
at a take:  beta_rest = clamp(beta, -3, +3),  x_ref = psi_s
```

  - `beta_rest` is the sideslip this aircraft rests at (measured: +1.9° to +2.0° level at 200 km/h with the ball
    0.03 out, −0.5° to 0° at 250 km/h). Without it the nose would rest that far off the commanded heading. It
    follows only at rest (`turn_settle_deg_s` 0.3 °/s and `takeover_level_bank_deg` 5°, both existing), so it is a
    resting trim in the sense of 1.9 and holds its value through a turn. With it `psi_s` equals the nose's heading
    whenever the aircraft is at rest, so **the goal is still the nose's heading** and a take changes nothing.
    **Amendment 5 (1.15, D5-3):** "at rest" also needs the nose's own turn rate under 0.3 °/s and the ball
    within 0.01 of its centre; card 1 showed it following the nose's swing after a roll-out.
  - The in-band flag, the status line, the spoken readback and the yaw damping keep reading the nose.
  - **Non-finite.** The sideslip is a new input, checked with `math.isfinite()` where `read_measured` hands it
    over. Missing or non-finite: the last `beta − beta_rest` is kept for up to 0.5 s, then goes to zero at
    2 °/s (so `psi_s` becomes the nose's heading, which is what flew, without a step), and `beta_rest` is not
    updated. It is never read as "no sideslip".
  - Sign and source, checked on the trace: the nose's heading plus the exported sideslip is the ground track
    within 0° to 3° through all three turns. **In wind it is not known** whether the exported sideslip is against
    the air (the wind leg of Stage 0 was not flown); cards stay in calm air until it is, as 1.13 already has it.
  - New constants (`one_law`): `beta_max_deg` 15° (a bound, from the largest measured 10.2°), `beta_rest_max_deg`
    3° (from the measured 2.0°), `beta_rest_tau_s` 5 s (first cut, range 3 to 10 s), `beta_hold_s` 0.5 s and
    `beta_fade_deg_s` 2 °/s (first cuts). Outside body-layer, so declared as ordinary profile values; they would
    want the tuning mechanism (root `CLAUDE.md`). **Superseded 2026-12-06 (amendment 7, 1.17 D7-1):** the ±3°
    bound on `beta_rest` here and in the block above is gone, `beta_rest_max_deg` is removed and `beta_max_deg`
    is 20°; card 4 flew a rest sideslip of 7.3° at 150 km/h. **Superseded 2026-12-06 (amendment 8, 1.18 D8-1 to D8-3):**
    `beta_rest` is no longer one learnt number: it is a function of speed plus a learnt trim, and a take with the
    ball out starts from the function, so "a take changes nothing" holds on the take's step only. Grep for an existing constant governing sideslip or a steered
    heading in `flight_profile.lua` and `flight_law_one.lua`: none.

*(Amendment 5, 1.15: card 1 tried the ball's pace at 0.3, 0.6 and 1.0 /s and it is not the lever; the pedals
get the turn's own pedal, D5-1, and measured values with the collective, D5-4. `rho_d_scale` was not tried.)*

*(Decision REVISED 2026-12-07 (amendment 10, 1.20 D10-5): the pedals close on the sideslip off rest in degrees; the ball is the fallback and the teacher of the sideslip at rest. The original stays below.)* *D4-3. Yaw is not redesigned here; its two numbers are found in flight, as the pitch gain was.* The pedal
content of 1.7 stands (expected pedal with the collective, a slow movement to a centred ball, damping). What the
flight says is that it is too slow in a turn at high collective. The toy has no yaw, so the bench cannot size it.
The new law gets its own copy of the ball's pace, `one_law.k_ball_pedal` **0.3 /s** (today's `k_ball_pedal`,
unchanged in value; its own name so that today's law, which shares `main`, is not moved; it goes with today's
law at Stage 8), and a scale on the expected pedal, `one_law.rho_d_scale` **1.0** (range 0.5 to 2.0; 1.13
measured the torque over the pedal's effect at 0.29 to 0.39 against a table of 0.23 to 0.28). Both are on the
in-flight values list. The next card reads the ball and the sideslip in a held turn at each setting.

*D4-4. The trace carries the references.* This diagnosis had to infer the heading reference from the wanted
turn rate. New fields: `ol_ref_hdg`, `ol_ref_hdg_v`, `ol_psi_s`, `ol_wait`, `ol_beta_rest`, `ol_ref_spd`,
`ol_ref_h_v`.

**What the bench shows for D4-1 and D4-2** (`bench/turns.lua`; the toy with a nose added on top: the sideslip
goes to 2° + 1.3 s × the turn rate + 7° per 1.0 of collective moved in the last 4 s, with a 0.7 s lag; fitted
by eye to this flight and nothing else; bank limit 40°). Furthest the nose goes past the goal, and the largest
change of the wanted bank in one law step:

| Turn | As flown | D4-1 alone | D4-1 and D4-2 |
|---|---|---|---|
| 90° at 200 km/h | 17.9°, step 30.7° | 9.4°, step 4.8° | **3.1°, step 2.3°** |
| 30° at 200 km/h | 5.4°, step 24.8° | 6.8°, step 3.2° | **1.9°, step 0.8°** |
| 30° at 250 km/h | 4.7°, step 29.3° | 6.7°, step 3.9° | **1.9°, step 1.0°** |
| 20° at 250 km/h | 2.9°, step 20.6° | 5.0°, step 2.0° | **1.3°, step 0.7°** |
| 90° at 150 km/h | 29.3°, step 29.9° | 13.9°, step 5.0° | **4.4°, step 3.8°** |
| A slower nose (2.5 s, lag 1.5 s, 15° per 1.0): 90° at 200; 30° at 250 km/h | 30.9°, then swinging −8.6° to +3.7° for good; 16.3° | 19.0°; 10.8° | **6.7°; 2.3°** |

  - The toy reproduces the kind of fault (steps of 20° to 30° in the wanted bank, tens of degrees past, and with
    the slower nose the swing that does not die) and not its size. With both changes the nose is inside 2° for
    good 9 to 22 s after the command (15 to 39 s as flown). D4-1 alone removes the steps and does not cure the
    overshoot: the loop is still closed on the late nose. Both are needed.
  - **What the bench cannot show:** the nose on the far side after the roll-out (4° to 7.5° in flight) comes from
    the pedals, which the toy does not have. Expect the nose to pass the heading by about that much, briefly,
    until D4-3's numbers are found, while the speed vector stops on it.
  - Height in these runs stays within −2.4 m to +2.0 m.

**(4) Stage 1 after this amendment, and the go for its card**

Stage 1's build continues with (1) and (3), then the Reviewer, then its card. The card is Stage 1's (hold and
take) with Stage 2's heading changes read as well, because they have now been flown once: 20°, 30° and 90° at
200 and at 250 km/h, each way, all SAU channels off. **Go for the heading part:** the wanted bank never changes
by more than 3° in one law step; the bank goes at most 3° past the wanted bank (test (u)'s number); the speed
vector's heading goes at most 3° past the goal; the nose at most 5° past, and inside 2° from 10 s after the
roll-out; no swing larger than ±1° after 20 s. The nose's 5° is the one number here that waits on D4-3 and on
U77. **Amendment 5:** flown as card 1 (nose 5.4° to 9.6° past; 1.15 (2)). The go for the next card is 1.15 (6),
pending U79.

**(5) The SAU as a stabiliser: a named later stage, not built now**

The user, after the channel test (verbatim, in the flight file): *"The real use case for SAU in Mode 1 is
satabilization of current attitude, removal of the pilot induced oscillation. But for that to work, the controls
must we fairly static ... when changing attitude deliberately, either the trimmer must be kept pressed, or the
channel swithced off. When desired attitude/heading is reached and is fairly stable, then SAU can stabilize it
(if the contorl axises are fairly stable so that SAU and the law do not fight each other)."* and *"First
priority is to get the Mode 1 fying to work."* Also: *"H channel is for holding a \*heading\*, cannot be used in
turns."* and *"note that each channel tries to stabilize to the setting it was at when turned on."*

Measured in the channel test (250 km/h, 500 m; B off throughout): K alone cut a 20° turn's overshoot from 12.1°
to 4.0° and made the hold worse (bank sd 3.67° against 0.33° with everything off, stick fast part 0.009 against
0.001). K with T while the law moved the stick fought it (stick fast part 0.18 to 0.28, roll rate sd 5.5 °/s).
So with the law's present gains a channel that is on is a different aircraft, and not a quieter one.

**Stage 6a, "SAU as stabiliser"**, after Stage 6 and before Stage 7, behind its own explore with the user. It is
built only if a card still shows a swing at rest once D4-1 to D4-3 have flown. The rule it starts from is the
user's: a channel is on only while the law holds a reached, settled attitude; while the law changes attitude on
purpose the trimmer is held or the channel is off; H is for a held heading only; a channel holds what it had at
switch-on. Open questions it must answer first (an investigator pass on the SAU's internals belongs here):

1. Which channels: K and T at rest, H at rest on a held heading, B never? (B was off in every reading.)
2. Can the law hold the trimmer through the cockpit command path, or only switch channels (device 10, commands
   3001 to 3015 were used in the test)? Which is gentler at the moment of switching?
3. What "settled" is, as numbers: reference at rest, rates under what, stick fast part under what, for how long.
   And what ends it: a new command, a break, a protection, a hand-back.
4. What the law's stick loop must be while a channel is on (K alone made the hold worse): written steps with
   each channel on give the effect the law would have to be sized for.
5. How much stick the SAU can move, and whether the law's cockpit readings show the SAU's part.
6. In which state the channels are left at a hand-back: as the pilot had them at the take?

**(6) The hand-back at the end of the flight (t 2133 s)**

The user (verbatim): *"I was not paying attention and had my joystick in a bad position, that caused it. No need
for actions."* The trace agrees: in the row after "You have controls" the roll stick reads 0.305 where the law
had held 0.004, and the bank follows it to 41° in 2.2 s; the pitch stick moves 2.2 s later. Nothing in the law
moved. **No change.**

**1.15 Amendment 5 (2026-12-05): what card 1 showed, and what changes**

The flight: `docs/acceptance/2026-12-05-bl-b154-card1-flight.md` (the user's words, the main loop's readings).
What flew: `feature/bl-b154-one-law` at `de21c267`, the law of 1.14. Trace: recorder session `b154-card1`; the
file holds two missions and **only the rows after the last time reset are read** (47 556 rows, t 0 to 1821 s,
26 per second). Calm air, over the sea (500 m AGL = 500 m MSL), all SAU channels off, bank limit 30° (U76).
Everything "measured" is read from that trace by a scratch script; "bench" is the toy, sanity only. The user's
specification for this amendment (verbatim): *"5 deg overshoot is not bad, but it does cause a little bit of
oscillation back and forth before stabilizing. Acceptable, but I'd prefer S-curve without oscillation for all
the alt,speed,heading goals."* And the standing principle (verbatim, in Decisions): *"Everything really, should
use look ahead logic ... anticipating what is going to happen and reacting early."*

The main loop's reading of the trace was checked row by row. It holds, with one correction ((1) below: the
200 km/h "hold" was not a hold) and three additions it did not have ((2) the bank's part, (3) the lift row and
the speed change).

**(1) The 200 km/h hold against the 250 km/h hold: not a speed difference**

| Window | What came before it | Bank sd, ° | Nose off the heading, ° | Sideslip at rest learnt, ° |
|---|---|---|---|---|
| 200 km/h, t 45 to 92 s (from the level-off on; the card's own 30 s window, bank sd 2.9° and −3.5° to +5.2°, began earlier still, inside the climb) | take at t 18 s, heading 3° changed at t 27 s, climb 473 m to 500 m ending t 46 s | 1.32 | −2.5 to +3.2 | 0.0 to 2.5 |
| 200 km/h, t 180 to 210 s | 40 s after a 30° turn | 0.26 | −0.3 to +0.6 | 1.9 to 2.3 |
| 200 km/h, t 330 to 360 s | 55 s after a 90° turn | 0.30 | −0.4 to +0.8 | 1.7 to 2.1 |
| 250 km/h, t 680 to 706 s (the card's "hold") | 34 s after the speed change | 0.15 | −0.3 to +0.1 | −0.1 to 0.0 |
| 250 km/h, t 780 to 805 s | 24 s after a 30° turn | 1.41 | −1.4 to +2.2 | −0.8 to +0.2 |
| 250 km/h, t 900 to 930 s | 31 s after a 90° turn | 1.72 | −1.6 to +2.6 | −1.0 to +0.4 |

  - Left alone for 40 s, both speeds hold inside ±0.8° with the bank still within 0.3°. Inside 30 s of any
    change, both swing. The card compared a window that began during a level-off with one that began 34 s
    after a change.
  - **The swing itself is real and is the same thing at both speeds.** After the take the nose read 107.5°,
    110.9°, 109.6°, 110.2° against 110° at t 55, 67, 78 and 89 s: one swing every 22 s, each 0.34 to 0.48 of
    the one before. In it the pedals trail the nose by a quarter of a swing (they are furthest left, 0.070, at
    t 53 s, with the nose already 2.1° left of the heading and still going), because they move only at
    0.3 /s × the ball; and the sideslip at rest follows the swing (0.0° to 2.5°), which moves the steered
    heading and so the bank (±2.7°).
  - **What sets it off** is a pedal that arrives late: after a turn ((2)), and with a collective movement. The
    27 m climb raised the collective 0.32; the pedal that needs is 0.13 ((4), D5-4) and the expected pedal put
    in 0.077 (0.24 per 1.0); the ball found the rest over 10 s.
  - So item (1) is not a separate fault. D5-1, D5-3 and D5-4 are its cure, and the card reads a hold only from
    40 s after the last change.

**(2) The turns: what the trace shows**

Furthest past the goal, each turn of the card (the heading plan; the direction of flight, which is the nose's
heading plus the sideslip less the sideslip at rest before the turn, and agrees with the ground track within
0.3°; the nose), and the nose's largest error from 10 s and from 20 s after the roll-out:

| Turn | km/h | Ball pace, /s | Plan, ° | Direction of flight, ° | Nose, ° | From 10 s; from 20 s, ° |
|---|---|---|---|---|---|---|
| 110° → 130° | 200 | 0.3 | 0.3 | 2.5 | 6.8 | 3.3; 1.4 |
| 130° → 100° | 200 | 0.3 | 0.3 | 2.7 | 5.6 | 2.5; 1.3 |
| 100° → 190° | 200 | 0.3 | 0.4 | 2.3 | 7.9 | 3.3; 1.5 |
| 190° → 100° | 200 | 0.3 | 0.4 | 2.9 | 7.7 | 3.1; 1.8 |
| 100° → 190° | 200 | 0.6 | 0.4 | 2.4 | 6.4 | 3.7; 2.2 |
| 190° → 100° | 200 | 0.6 | 0.4 | 3.5 | 7.0 | 3.4; 2.0 |
| 100° → 190° | 200 | 1.0 | 0.4 | 3.3 | 9.6 | 4.5; 3.7 |
| 190° → 100° | 200 | 1.0 | 0.4 | 2.7 | 6.5 | 4.5; 4.5 |
| 100° → 120° | 250 | 0.3 | 0.3 | 3.4 | 8.3 | 2.5; 1.2 |
| 120° → 90° | 250 | 0.3 | 0.3 | 3.0 | 5.4 | 2.3; 1.4 |
| 90° → 180° | 250 | 0.3 | 0.3 | 3.0 | 6.6 | 1.8; 0.9 |
| 180° → 90° | 250 | 0.3 | 0.3 | 3.1 | 6.3 | 2.6; 1.6 |

  The plan is a clean S (0.3° to 0.4° past). Two things are added on top of it, and they are separate.

*(a) The pedals hold the turn's pedal through the roll-out: 3° to 6° of the nose's overshoot.* The 90° turn
100° → 190° at 200 km/h (pedals + right; "level" is the 0.098 they held before the turn):

| t, s | Bank, ° | Pedals right of level | Nose's turn rate, °/s | Turn rate that bank gives, °/s | Ball |
|---|---|---|---|---|---|
| 225.4 (in the turn) | 30.1 | 0.26 | 6.1 | 5.8 | 0.014 |
| 228.4 | 26.8 | 0.25 | 5.1 | 5.1 | 0.028 |
| 229.4 | 20.0 | 0.22 | 4.5 | 3.6 | 0.024 |
| 230.5 | 12.4 | 0.18 | 3.6 | 2.2 | 0.002 |
| 231.5 | 5.9 | 0.15 | 2.6 | 1.0 | −0.031 |
| 232.5 | 1.2 | 0.13 | 1.5 | 0.2 | −0.060 |
| 233.5 | −2.0 | 0.11 | 0.5 | −0.4 | −0.078 |
| 238.7 | −3.4 | 0.01 | −1.6 | −0.6 | −0.041 |

  - In the turn the pedals stand 0.26 right of level with the ball centred and the sideslip at its resting
    value (1.9°). That pedal belongs to the turn: the fin resists the nose's turning, and the pedal holds the
    nose round with the direction of flight. Turning left at the same bank the pedals stand 0.17 **left** of
    level (the turn at t 275 s), with the collective 0.13 and 0.16 above level.
  - Nothing in the law knows that. The pedals got there through the ball over 8 s, and they leave the same way:
    0.25 to 0.01 in 10 s, 0.025 /s, while the bank is gone in 5 s. With the wings level the nose is still
    turning 1.5 °/s. The damping of yaw the bank does not explain (0.03 per °/s) asks 0.045 at most here.
  - The ball's pace is not the lever, as flown: 0.3, 0.6 and 1.0 /s gave 7.9° / 7.7°, 6.4° / 7.0° and
    9.6° / 6.5°, and the settling got worse with each (table). A faster follower still follows.

*(b) The bank trails its own wanted value by about 1 s on the way out: 2.3° to 3.5° of direction of flight.*
The wanted bank comes down at about 7.5 °/s through the roll-out (30° at t 227.4 s, 0° at t 231.7 s) and the
bank is asked to follow at `k_att` 1.0 /s × the difference, so it is 7.5° behind all the way (20.0° against
12.2° at t 229.4 s; 12.4° against 5.6° at t 230.5 s). 7.5° of bank is 1.4 °/s of turn for about 4 s, less what
the heading correction takes back. The plan knows how fast its turn rate is falling; the roll loop is not told.
This is one more place that follows behind ((5), row 9).

*(c) The sideslip at rest is learnt during the swing.* It follows whenever the plan is at rest and the bank is
under 5°. After this roll-out it went 1.98° → 0.55° in 2 s (t 232.5 to 234.5 s, the sideslip then −3.9°, the nose on
the far side), on to −0.07° and up to 2.82° by t 251 s. The steered heading read 3.4° past where the direction of
flight was 2.3° past. 1.14's Risks named this; here it is measured.

*What the pedal for a turn is, measured.* Two ways, which agree:

| | 200 km/h | 250 km/h |
|---|---|---|
| Steady 30° turns each way, solved for pedal per °/s and pedal per 1.0 of collective | 0.038 per °/s; 0.36 per 1.0 | 0.052 per °/s; 0.59 per 1.0 |
| A nose model fitted by replaying the measured track, pedals and collective and comparing the nose (`bench/yaw_fit.py`) | 0.043 per °/s; 0.40 per 1.0 | 0.057 per °/s; 0.50 per 1.0 |
| The fit: how hard the fin resists a turn rate; how hard sideslip pulls the nose; pedal effect | 1.5 /s; 1.0 °/s² per °; 35 °/s² per 1.0 | 2.0 /s; 1.0 °/s² per °; 35 °/s² per 1.0 |
| How well the fitted nose follows the aircraft's (rms): fitted part; held-out part | 0.34° over 320 s; 0.48° over 144 s | 0.46° over 170 s; 0.34° over 72 s |

  - The nose answers a pedal in 0.5 to 0.67 s (1 over the fin's 1.5 to 2.0 /s). With the pedals still it would
    sit 1.5 to 2.0 s × the turn rate behind the direction of flight (1.14's bench stand-in had 1.3 s).
  - The fit's pedal effect (35 °/s² per 1.0) is under Stage 0's written steps (42 to 58 °/s² per 1.0). It is a
    fit of a whole flight with the law in the loop, good for the ratios above and for a bench; it does not
    replace 1.13's cells.
  - Pedal per turn rate rises with speed, 0.00022 per °/s per km/h through both points (0.044 at 200 km/h,
    0.055 at 250 km/h).

**(3) Speed and height: do their S-curves arrive without a swing?**

*Speed, 200 → 250 km/h (t 646 to 700 s).* The speed is clean: 250.5 km/h at the most (0.5 km/h past) and no
return below. What swings is everything else:

| t, s | Asked forward acceleration, m/s² | Share taken away | Wanted nose, ° | Nose, ° | Collective | Rotor RPM, % |
|---|---|---|---|---|---|---|
| 649.4 | 1.72 | 0 | −13.3 | −13.4 | 0.86 | 94.3 |
| 650.3 | 0.00 | 1.0 | −3.0 | −14.1 | 0.99 | 92.7 |
| 652.0 | 0.00 | 1.0 | −4.0 | −7.3 | 0.75 | 88.9 |
| 653.3 | 2.13 | 0 | −14.0 | −4.3 | 0.48 | 89.3 |
| 655.0 | 1.73 | 0 | −14.1 | −10.3 | 0.78 | 93.0 |
| 656.3 | 0.00 | 1.0 | −3.7 | −14.1 | 1.00 | 93.0 |
| 659.3 | 0.47 | 0 | −7.3 | −6.6 | 0.67 | 90.4 |

  - The plan asks 1.7 to 2.1 m/s², which is the nose 14° down and, at this speed, all the collective there is.
    When the collective reaches its stop the sharing of 1.4 takes the **whole** forward acceleration away inside
    0.9 s (the wanted nose goes from −13.3° to −3.0°), the nose comes up, the collective comes off, the lift is
    there again, and the acceleration is handed back whole. Twice. Height 500 m → 488.2 m → 502.6 m, heading
    4.4° off, rotor RPM 88.6 % at the lowest.
  - The values flight did the same at 1500 m (nose −14.2°, −4.2°, −13.0°, −7.7°), so it is the law at this
    speed, not the altitude.
  - This is the sharing acting **at** the stop. Nothing eases the speed plan while the stop is coming. One
    more place that follows behind ((5), row 11).

*Height, 473 m → 500 m at 200 km/h (t 30 to 58 s).* The plan ended 0.32 m past; the aircraft 1.91 m past, then
came back without crossing (inside 0.5 m by t 57 s). In the values flight (the law before 1.14's build): 100 m
up went 5.1 m past, 100 m down 3.5 m past and then 1.5 m the other side.

  - **The lift row gets 0.74 of what it asks.** Over that climb the upward acceleration the aircraft made (the
    slope of its vertical speed) is 0.74 × the acceleration the law asked for (`ol_a_u`), 0.23 s later, with
    0.030 m/s² of scatter: asked 1.73 gives 1.11, asked −0.45 gives −0.29, for seconds on end. The estimator's
    own signal is right (0.99 × the true slope), so it is not a measuring error.
  - That alone is the overshoot (`bench/height_lag.py`): the plan as flown, replayed with 0.74 of the asked
    acceleration arriving 0.23 s late, peaks 1.86 m past and follows the aircraft within 0.20 m; with all of it
    arriving, 0.38 m past.
  - **Where the 0.26 goes is not known.** A plant with lift lost to the climb rate and a slow collective loop
    was tried and does not fit (0.75 m against 0.20 m). So nothing is designed on it here ((4), D5-5).
    *Superseded 2026-12-05 (amendment 6): it is the lift the aircraft loses to its own vertical speed, 0.50 m/s²
    per m/s, which the toy did not have; 1.16 (2).*

**(4) The changes**

*D5-1. The pedals move with the turn the bank is about to give.* The pedal that holds the nose round with the
direction of flight is known per turn rate, and the turn rate follows from the bank. So the pedals take the
pedal for the bank the aircraft will have half a second from now, at the roll rate the law is itself asking:

```
phi_ahead = clamp( phi + turn_ped_lead_s * phi_dot*, -40 deg, +40 deg )     phi_dot* = the law's wanted roll rate (1.6)
turn_ped  = clamp( turn_ped_scale * k_turn(V) * g * tan(phi_ahead) / V_t, -turn_ped_max, +turn_ped_max )
pedals move this step by ( turn_ped - turn_ped of the last step ), to the right for a right turn
```

  - It is a position; only its change moves the pedals, as the yaw damping already works (1.7, "Pedals").
    At a take it starts at its present value with the roll rate zero, so a take in a bank moves nothing.
  - **This is today's law's `k_turn_coord_pedal` (0.02 per °/s of wanted turn rate, `flight_profile.lua`),
    brought into the one law** with its measured size and read from the bank, not a new idea. Step 3a, grepped:
    no other constant in `flight_profile.lua` or `flight_law_one.lua` governs a pedal for a turn. The note in
    `notes/feedback-control-law-design.md` (a position, not a second accumulator: the accumulator saturated)
    is why it is a position here.
  - **The target is still a centred ball.** The user's *"revert my idea about extra pedal. Just fly the slip
    ball."* (U5 of `plans/flight-lift-vector/plan.md`) withdrew a ball held off centre on purpose. This holds
    nothing off centre: it is the pedal a centred ball needs in a turn, put in when the turn starts and taken
    out when it ends. The ball's own slow movement stays and takes the remainder.
  - Why the bank and not the plan's turn rate: the direction of flight turns with the bank the aircraft has,
    which runs up to 1 s behind the plan and is cut when the lift is shared. The nose should stop with the
    direction of flight, so the pedal follows the bank, and looks ahead along the roll rate the law has already
    decided. `g × tan(bank) / V_t` is the existing `turn_rate_at_bank`, the same expression the yaw damping uses.
  - Numbers. `k_turn_table` (per °/s, by km/h): 50: 0.011, 150: 0.033, 200: **0.044**, 250: **0.055**, 300:
    0.066; 200 and 250 measured ((2)), the rest the same line and **inferred**. `turn_ped_lead_s` **0.5 s**
    (the nose answers a pedal in 0.5 to 0.67 s, measured; range 0 to 1.5 s). `turn_ped_scale` **1.0** (range
    0.5 to 1.5; 0 is off and flies as card 1 did). `turn_ped_max` **0.5** (a bound: 40° of bank at 250 km/h
    asks 0.37). The pedals' 0.8 /s bound stays on top; the bench's fastest is 0.20 /s.
  - **Missing signals.** No new value crosses the process boundary. With the bank or the speed missing or
    non-finite the term keeps its last value and moves nothing; it is never read as wings level.

*D5-2. The bank leaves a turn with the heading plan, not a second after it.*

```
lead      = bank_lead_share * (V_t / g) * cos(phi)^2 * a_ref * wait * share     deg/s
            a_ref = the heading plan's own acceleration (1.2); wait = its clock (D4-1);
            share = what the lift sharing left of the turn (1.4)
lead      = 0 where it would add bank ( lead * phi > 0 )
phi_dot*  = clamp( k_att * (phi* - phi) + lead, -20 deg/s, +20 deg/s ), then the 25 deg/s^2 bound as before
```

  - `(V_t / g) × cos²(bank)` turns a change of turn rate into the change of bank that goes with it. Nothing
    measured is differentiated: `a_ref` is the generator's own, smooth by its jerk bound.
  - `bank_lead_share` **1.0** (range 0 to 1.5; 0 is off). With 1.0 the bank is asked for what the plan wants
    `1 / k_att` = 1 s ahead, which is the lag measured in (2)(b).
  - **Only toward less bank.** On the bench the same lead toward more bank took the bank 3.4° to 4.1° past its
    limit and changed no result, so it is not used there; the roll-in keeps D4-1's waiting clock.
  - The roll rate and its acceleration keep their bounds, so nothing can move faster than before.

*D5-3. The sideslip at rest is learnt only with the nose at rest.* 1.14's condition (heading plan under
0.3 °/s, bank under 5°) gains two: the nose's own turn rate under 0.3 °/s (`turn_settle_deg_s`, existing) and
the ball within `beta_rest_ball` **0.01** of its centre (new; about 0.5° of sideslip at 200 km/h and 0.3° at
250 km/h, from the measured 0.022 and 0.039 of ball per degree; range 0.005 to 0.05). The ball's centre is the
pedals' own target, so at rest both hold. A missing ball or turn rate is not "at rest": the value holds.
*Superseded 2026-12-05 (amendment 5): in 1.14 (3) D4-2, "It follows only at rest (`turn_settle_deg_s` 0.3 °/s
and `takeover_level_bank_deg` 5°, both existing)" as the whole condition.*

*(Superseded 2026-12-07 (amendment 10, 1.20 D10-4): 0.45 at 150, 200 and 250 km/h, measured at rest on card 8.)* *D5-4. Right pedal with a raise, as measured.* `rho_d_table` at 200 km/h **0.40** (was 0.24) and at 250 km/h
**0.50** (was 0.23); 150 km/h and below unchanged (not flown). Sources: the fit of (2) (0.40, 0.50), the
steady turns (0.36, 0.59), 1.13's written steps (0.29 to 0.39 at 150 to 250 km/h). `rho_d_scale` stays 1.0 and
on the in-flight list. At 250 km/h the value equals `expect_share` (0.5), the most the expected pedal may be
of a collective movement; it is not raised. *Superseded 2026-12-05 (amendment 5): "200.0, 0.24" and
"250.0, 0.23" in the pilot's own ratios of 1.7a.*

*D5-5. The lift row's shortfall is found before anything is designed on it.* The build's first step, on the
bench, with no change to the law:
  1. The same reading on the toy: a 27 m and a 100 m climb at 200 km/h, achieved upward acceleration against
     `ol_a_u`. The toy's lift answers the collective directly, so a reading under 0.9 there is the law's own
     arithmetic. First suspects, both read in the code and neither proven: `w_lift` 0.5 multiplies the lift
     row's target (`e = w_lift × (a_u* − a_u)`), so each step closes half; and the collective's base for the
     step is the cockpit reading, 0.1 to 0.2 s old.
  2. If the toy reads 0.95 or more, the shortfall is the aircraft's and the remedy needs its own design pass
     with this measurement; it is **not** tuned in this build.
  3. If the toy reads under 0.9, fix what it shows, and the toy must then read 0.95 to 1.05 (test (ag)).
  Either way the replay tool prints this ratio for every height change in a trace, and the next card reads it.

*D5-6. The speed plan eases while the collective runs out, not after.* The sharing of 1.4 stays as it is, as
the last line. In front of it, the speed plan's clock (D4-1's `wait`) takes one more input, the lift left:

```
lift_left = n_av - n*            in g, from the last step (both exist: 1.4)
lift_wait = clamp( lift_left / lift_wait_span_g, 0, 1 )          1 when n_av is missing
wait_spd  = min( wait_spd, lift_wait )
```

  - `lift_wait_span_g` **0.3 g** (first cut; range 0.05 to 0.5): on card 1 the lift left fell from 0.335 g to
    0.016 g in the 1.3 s before the stop, so the easing starts about 1.2 s ahead of where the sharing cut in.
  - Same form as control left slowing the pace (1.8): an input, continuous, no case. Step 3a: `pace_*`,
    `line_left` and `slack_rate_per_s` are the nearest existing constants; none reads the lift left.
  - Only the speed plan. A climb on the stop held 6.5 to 6.7 m/s for 6 s without a swing (values flight).
  - **Bench gate, because the toy as it stands will not show the fault.** The toy's lift does not fall with
    the rotor RPM; the aircraft's does (1.14: 0.72 more collective gave about 0.1 g at 250 km/h). The toy gets
    that as an option, from 1.14's number. **If the toy as built then nods the nose twice on 200 → 250 km/h
    as the aircraft did, D5-6 is built and must pass (ai). If the toy cannot be made to show it, D5-6 is not
    built on a guess: it comes back with the numbers.**

*D5-7. The trace.* New fields: `ol_turn_ped` (the turn's pedal), `ol_phi_lead` (°/s), `ol_lift_wait`. The
in-flight list gains `turn_ped_scale`, `turn_ped_lead_s`, `bank_lead_share`, `beta_rest_ball`,
`lift_wait_span_g`, each bounded to its range above. The new constants are in `flight_profile.lua`'s `one_law`
block, outside body-layer, so they are ordinary profile values; they would want the tuning mechanism (root
`CLAUDE.md`).

**What the bench shows** (`bench/pedal_lead.lua`: the toy with the fitted nose of (2) on top, moved by the
pedals the law writes, the ball from the sideslip; bank limit 30°; nine turns). Furthest the nose goes past
the goal / its largest error from 10 s after the roll-out / swings over 0.3° after the roll-out:

| Turn | Card 1, nose past | As built | D5-1 | + D5-2 | + D5-3 | + D5-4 |
|---|---|---|---|---|---|---|
| 90° right, 200 km/h | 7.9° | 8.6° / 3.4° / 2 | 3.0° / 0.4° / 1 | 0.8° / 0.4° / 1 | 0.8° / 0.2° / 0 | **0.1° / 0.1° / 0** |
| 90° left, 200 km/h | 7.7° | 6.6° / 1.6° / 2 | 1.0° / 0.5° / 0 | 0.4° / 0.4° / 1 | 0.1° / 0.1° / 0 | **0.1° / 0.1° / 0** |
| 30°, 200 km/h | 5.6° | 6.4° / 3.3° / 2 | 2.6° / 0.3° / 1 | 0.7° / 0.3° / 2 | 0.7° / 0.2° / 1 | **0.1° / 0.1° / 0** |
| 20°, 200 km/h | 6.8° | 4.6° / 2.4° / 2 | 2.0° / 0.2° / 0 | 0.4° / 0.2° / 1 | 0.4° / 0.2° / 1 | **0.2° / 0.1° / 0** |
| 90° right, 250 km/h | 6.6° | 6.9° / 3.7° / 4 | 3.0° / 0.8° / 1 | 1.1° / 0.6° / 1 | 1.1° / 0.4° / 1 | **0.6° / 0.2° / 0** |
| 90° left, 250 km/h | 6.3° | 4.7° / 2.6° / 3 | 0.7° / 0.5° / 0 | 0.4° / 0.4° / 1 | 0.2° / 0.2° / 0 | **0.1° / 0.1° / 0** |
| 30°, 250 km/h | 5.4° | 8.4° / 4.7° / 4 | 3.3° / 1.1° / 1 | 1.6° / 1.0° / 1 | 1.6° / 0.5° / 1 | **0.9° / 0.3° / 0** |
| 20°, 250 km/h | 8.3° | 6.5° / 4.1° / 4 | 2.6° / 0.8° / 1 | 1.2° / 0.7° / 2 | 1.2° / 0.3° / 2 | **0.7° / 0.2° / 1** |
| 90°, 150 km/h (nose inferred) | not flown | 9.1° / 3.0° / 1 | 3.7° / 0.3° / 0 | 0.6° / 0.3° / 2 | 0.6° / 0.3° / 2 | **0.2° / 0.3° / 0** |

  - **The bench as built is the flight in kind and about in size** (4.6° to 9.1° against 5.4° to 8.3°; from
    10 s 1.6° to 4.7° against 1.8° to 3.3°; the pedals 0.35 from level against 0.26). That is what makes the
    other columns worth reading. It is fitted to one flight at two speeds and 30° of bank.
  - The direction of flight: 1.3° to 2.8° past as built and with D5-1, 0.1° to 0.4° from D5-2 on. Largest bank
    30.0° to 30.9° in every column (30.3° to 30.9° as built). Pedals at most 0.20 /s, at most 0.40 from where
    they started. Height within −1.3 m to +1.3 m.
  - The look-ahead's 0.5 s buys little on the bench: with 0 s D5-1 alone reads 0.9° to 4.2° (0.7° to 3.7° with
    0.5 s), and with everything on 1.5 s reads 0.1° to 1.6° against 0.1° to 0.9°. The expected pedal is what does the work; the 0.5 s stays as the
    measured answer time, adjustable in flight.
  - **If the fit is wrong.** Pedal per turn rate 32 % low or high (0.00015 or 0.00029 per °/s per km/h):
    0.9° to 2.3° and 0.1° to 0.3° past. The aircraft's pedal 29 % weaker and the sideslip's pull 40 % weaker
    than fitted: up to 3.3° past, at most 3 swings. The pedal 43 % stronger and the fin 25 % to 67 % stiffer: up
    to 3.6° past (150 km/h), 1.1° at 200 km/h. Worse than fitted, and still under half of card 1.
  - A nose put 3° off at rest: back inside 0.6° from 10 s with one or two swings (0.9° to 1.0° and two or
    three as built).
  - **What the bench does not have.** In flight a faster ball pace did not help; on the bench it helps a
    little (8.6° → 6.5° → 6.2°), so the bench is kinder to the ball than the aircraft is. The side force of a
    sideslip on the direction of flight is not modelled. Wind is not modelled. Expect more than the bold
    column in flight; the card's go is U79's numbers, not the bench's.
  - D5-5 and D5-6 have no bench result here: D5-5 is a finding to be traced, D5-6 waits on its gate.

**(5) The places that follow behind: now or later**

The seven of `implementation-stage1.md` ("Places in the law that follow behind"), and four more found in this
pass.

| # | Place | Now or later | How, or why not now |
|---|---|---|---|
| 1 | Pace is set from control left measured now | later | no fault flown: control left was never under 0.84 on card 1. It comes with the first card that runs the stick short (Stage 3) |
| 2 | The blade-stall line reads the present IAS | later | the line is at 335 km/h and the cap at 280 km/h; nothing reaches it. With Stage 5 (250 to 280 km/h): read the speed plan's value a few seconds ahead. *1.23 (3), 2026-12-08: looked at with that stage (now Stage 6) and not built; it stays "later" until a card shows 295 km/h with the one law flying* |
| 3 | Pedals in a turn move only on the ball | **now** | D5-1 |
| 4 | The expected stick counts the collective from the cockpit reading, through a lag | later, with D5-6's bench | the nod of (3) may have a part of this in it; the bench that reproduces the nod shows whether it does. If so: count from the collective just written |
| 5 | The floor's need is the present sink at the present height | later | Stage 4 (ground ahead) is this, already staged. **Amendment 9: converted, 1.19 D9-5 (the need from the floor line ahead)** |
| 6 | The engine factor reads the present engine RPM | later | Stage 4's card (a raise from spooled-down engines) measures it; not flown since 1.12. **Amendment 9: for ground its cost is paid ahead (1.19 D9-5: the need is asked earlier by the factor); card 8 row 9 measures the raise** |
| 7 | The sideslip at rest follows the measured sideslip | **now** | D5-3: only with the nose at rest. It stays a resting trim; a trim cannot look ahead |
| 8 (new) | Pedal with the collective was half of what a raise needs | **now** | D5-4 |
| 9 (new) | The bank follows its wanted value through `k_att` alone | **now**, out of a turn | D5-2. Into a turn: not now, it buys nothing on the bench |
| 10 (new) | The nose follows its wanted value through `k_att` alone, the same way | later | the speed ended 0.5 km/h past, so nothing is flown as a fault. If a card shows a speed going past its goal, the same line as D5-2 with the speed plan's own change of acceleration |
| 11 (new) | The sharing acts when the collective is on its stop | **now, behind its bench gate** | D5-6 |

**(6) The go for the next card** (in place of 1.14 (4)'s numbers once U79 is answered; the recommended answer
is what is written here). Each turn of the card, read from the trace: the nose at most 2° past the goal; inside
1° from 10 s after the roll-out; after going past, back through the goal by at most 0.5°. The wanted bank never
more than 3° in one law step and the bank at most 3° past the wanted bank (unchanged). A hold is read from
40 s after the last change: bank sd under 0.5°, nose inside ±1°. Height changes of 100 m: at most 2 m past, back
through by at most 1 m, and the achieved-over-asked ratio of D5-5 printed. Speed changes of 50 km/h: at most
3 km/h past, back through by at most 1 km/h, and the nose reversing by more than 2° at most once on the way.
*Superseded 2026-12-05 (amendment 5), pending U79: in 1.14 (4), "the nose at most 5° past, and inside 2° from
10 s after the roll-out; no swing larger than ±1° after 20 s".*

**(7) U80, wired into the build (main-loop addition, 2026-12-05, after the plan check found it unwired; not the
architect's text).** U80 was answered "as recommended": a routine speed change puts the nose at most 10° below
the horizon. The one law reads the shared `speed_accel_cap_mps2` (1.4 m/s²), which today's law also reads. The
user's direction for today's law stands (U71: *"today's law - leave it as it is"*), and D4-3 already gave the one
law its own copies of shared values for the same reason. So:
- add `one_law.speed_accel_cap_mps2` in the one law's own profile table, set so the speed plan's acceleration
  plus the speed correction keeps the nose inside 10° below the horizon (about 0.9 m/s²; the build sets the value
  on the toy and states it), bounded and debug-API settable like the other `one_law` values;
- the one law reads its own copy; `flight_control.lua`'s `speed_accel_cap_mps2` and today's law are unchanged;
- a toy test: a 200 to 250 km/h speed-up at 250 km/h never asks the nose more than 10° down;
- the next card's speed changes also print the lowest nose angle reached (go: not below −10°).
D5-6 stays behind its bench gate as written; this cap comes first and may make D5-6 unnecessary.

**1.16 Amendment 6 (2026-12-05): what card 2 showed on height, and what changes**

The flight: `docs/acceptance/2026-12-05-bl-b154-card2-flight.md` (the user's words, the main loop's readings).
What flew: `feature/bl-b154-one-law` at `3d53c1ef`, the law of 1.15. Trace: recorder session `b154-card2`, one
mission, 30 472 rows, t 0 to 1182 s, 26 per second (no time reset in it; card 1's file is read after its last
reset, the second mission only). Calm air, over the sea (500 m AGL = 500 m MSL), all SAU channels off, bank limit
30°, 200 km/h for both height changes. Everything "measured" is read from the trace by a scratch script; "bench"
is the toy, sanity only. The user's direction for this amendment is in the header above and, in full, in the
flight file. The framing the main loop offered and the user accepted for (1) and (3): **limits on goals (how fast
a goal may change), margins on controls (no fixed control positions).**

**(1) The two overruns: what the trace shows**

| Reading | 500 m → 600 m (from t 394.9 s) | 600 m → 500 m (from t 468.1 s) |
|---|---|---|
| The plan itself, furthest past the goal | 0.44 m | 0.44 m |
| The aircraft, furthest past | **3.66 m** | **2.83 m** |
| Achieved over asked upward acceleration | 0.78, 0.27 s later | 0.69, 0.08 s later |
| Furthest the plan ran ahead of the aircraft | 4.5 m (t 402.4 s) | 9.4 m (t 479.7 s) |
| Largest the plan's vertical speed was ahead of the aircraft's | 1.10 m/s (t 398.3 s) | 1.36 m/s (t 475.5 s) |
| When the plan began to brake: the aircraft's place and vertical speed | 4.1 m behind; 8.28 m/s against the plan's 7.88 m/s | 8.1 m behind; 6.76 m/s against 7.88 m/s |
| While the plan braked (12.9 s): the aircraft's vertical speed over the plan's | 0.60 m/s on average, 0.90 m/s at most | 0.72 m/s on average, 1.38 m/s at most |
| So the aircraft gained on the plan, during the brake | 7.8 m | 9.3 m |
| Collective (+ up), and its fastest movement | −0.04 to +0.75; 0.24 /s | **−0.50 for 5.9 s**; 0.26 /s |
| Rotor RPM | 95.5 % → 92.2 % | 95.6 % → 96.6 % |

  - **The overrun is made in the brake, both times.** Each change starts its brake behind the plan and ends past
    it. Behind by 4.1 m and then 7.8 m gained is 3.7 m past; behind by 8.1 m and 9.3 m gained is, with the plan's
    own 0.4 m and the correction's pull, 2.8 m past.
  - **Why the aircraft keeps too much vertical speed in the brake.** The plan asks for a deceleration of about
    1 m/s². The aircraft gives 0.78 of what is asked. The law makes up the rest only through its correction on
    the rate, 0.3 /s (`k_vs_error`, existing), and that term needs the aircraft to be too fast before it asks for
    anything: 1 m/s² × (1 / 0.78 − 1) / 0.3 /s = 0.94 m/s. Measured: 0.60 to 0.90 m/s. The same sum gives the
    4 m it falls behind while the climb builds.
  - **The catching up makes it a little worse, as the user said it would.** The 4.5 m behind asks, through the
    correction on height (0.05 /s², `k_alt_error`), for more climb: 8.28 to 8.35 m/s where the plan has 7.88 m/s.
    The aircraft arrives at the brake too fast as well as under-braked.
  - **The descent's floor.** The collective sat on −0.50 for 5.9 s while the plan asked 7.8 m/s and the aircraft
    sank 6.1 to 7.0 m/s. That put it 8 m to 9 m behind, which hid part of the brake's overrun; it did not cause it.
    On the bench without the floor the same descent goes 2.8 m past.

*Why the height clock never slowed (D4-1, `ol_wait_h` 1.0 for the whole flight).* It was built on the climb
rate, not on the height: 1.14 kept "the quantity its lead has always bounded", `lead_height_rate_mps` 2 m/s, the
old `w_ref_lead_max_mps`. With `lead_wait_from` 0.8 it starts to slow when the plan's vertical speed is 1.6 m/s
ahead of the aircraft's and stops at 2.0 m/s. The largest on card 2 was 1.10 m/s and 1.36 m/s. The 4.5 m and
9.4 m of height it was ahead by are not a thing that clock reads.

*And that clock has a fault of its own, found on the bench.* Once the plan's vertical speed is 2 m/s ahead, the
clock stops; a stopped plan keeps its vertical speed; the aircraft, flying to a plan that no longer moves,
levels off; the 2 m/s never closes. On the toy a 100 m climb the collective cannot give stops **39 m to 57 m
short and stays there** (90 s), and so does a descent on the old floor where the floor gives 4.6 m/s (41 m short). A clock on
the value cannot do this: an aircraft flying to a stopped plan closes the gap, and the clock runs again. Card 2
was 0.24 m/s from the start of that (1.36 against 1.6 m/s).

**(2) The lift row's shortfall: what it is**

*The aircraft loses lift to its own vertical speed, and the toy did not.* Fitted on each height change:
upward acceleration = lift cell × collective moved − `z_w` × vertical speed (`bench/lift_per_vs_fit.py`).

| Height change | Lift cell, m/s² per 1.0 | `z_w`, m/s² lost per m/s | As collective per m/s | Fit, rms |
|---|---|---|---|---|
| Card 2, 500 m → 600 m, 200 km/h | 6.03 | **0.50** | 0.083 | 0.17 m/s² |
| Card 2, 600 m → 500 m, 200 km/h | 6.84 | **0.50** | 0.073 | 0.16 m/s² |
| Card 1 (second mission), 473 m → 500 m, 200 km/h | 5.30 | **0.54** | 0.102 | 0.18 m/s² |

  - The steady readings agree: a held climb of 7.9 m/s stands with the collective 0.72 above level (0.091 per
    m/s, the rotor at 92.4 %); the floor's −0.50 gave 6.1 m/s rising to 7.0 m/s (0.07 to 0.08 per m/s).
  - It is the rotor's own resistance to moving up or down through the air: climbing, the air comes at the disc
    from above and each blade bites less. The toy's lift was the collective and nothing else, so a held climb on
    the toy needed the collective back where it started.
  - **Why that reads as a share of what is asked.** The lift row moves the collective from its cockpit reading
    by half of what the present acceleration error needs (`w_lift` 0.5). It learns of a loss only once the loss
    is in the measured acceleration. While the vertical speed changes at `a`, the loss grows at 0.5 × `a` per
    second, and a loop that closes its error in about 0.4 s is always about 0.5 × 0.4 = 0.2 of `a` behind. So it
    delivers about 0.8, at any size of `a`, up or down, with a short lag. That is the signature 1.15 (3) measured.

*The bench with that one term added to the toy* (`bench/height_retime.lua`; the law as built, no change):

| | Flight | Toy, no loss (before) | Toy, 0.3 /s | **Toy, 0.5 /s** | Toy, 0.7 /s |
|---|---|---|---|---|---|
| 100 m up: achieved over asked | 0.78 at 0.27 s | 0.98 at 0.38 s | 0.88 at 0.34 s | **0.81 at 0.30 s** | 0.76 at 0.30 s |
| 100 m up: past; furthest behind | 3.66 m; 4.5 m | 0.15 m; 1.5 m | 1.85 m; 2.7 m | **3.00 m; 3.8 m** | 4.15 m; 5.0 m |
| 100 m down: achieved over asked | 0.69 at 0.08 s | 0.99 at 0.34 s | 0.89 at 0.30 s | **0.59 at 0.00 s** | clock stopped |
| 100 m down: past; furthest behind; collective | 2.83 m; 9.4 m; on −0.50 | 0.17 m; 1.4 m; −0.34 | 1.73 m; 2.4 m; on −0.50 | **2.45 m; 13.3 m; on −0.50** | 41 m short for good |
| 27 m up: achieved over asked; past | 0.74 at 0.23 s; 1.91 m (card 1) | 0.96; 0.44 m | 0.86; 1.01 m | **0.80; 1.36 m** | 0.75; 1.69 m |
| Height clock slowed | never | never | never | **never** | stopped for good (down) |

  - **How much of the shortfall is left.** With the loss at the fitted 0.5 /s the toy reads 0.81 where the
    aircraft read 0.78 (and 0.80 against card 1's 0.74), with the lag within 0.07 s. What is left is 0.03 to
    0.06. One number for the lift cell (the three fits give 5.3 to 6.8) and the rotor RPM's dip in the climb
    (95.5 % to 92.2 %) are both of that size; they are not separated here. The descent's 0.69 is the same loss
    plus 5.9 s on the floor (the toy: 0.59, its floor giving 6.5 m/s).
  - **This corrects 1.15 (3)**, "a plant with lift lost to the climb rate and a slow collective loop was tried
    and does not fit". That attempt replayed the height against an assumed loop and is not on file; this one
    fits the acceleration against the collective and the vertical speed directly, on three changes, and then
    flies the unchanged law on the toy. *Superseded 2026-12-05 (amendment 6): in 1.15 (3), "**Where the 0.26 goes
    is not known.**" and the sentence after it; in the build notes, "the 0.26 is something that takes
    acceleration away fast".* The build's reading that it is not the law's arithmetic stands: the same law on a
    toy with no loss delivers 0.98.
  - Step 3a, the existing constants for the same thing: today's law has `k_vff_climb` 0.09 and `k_vff_descent`
    0.036 (collective per m/s of wanted vertical speed, fitted on sortie 10). Times the lift cell they are 0.59
    and 0.23 m/s² per m/s; card 2 reads 0.50 both ways at 200 km/h. They belong to today's law, which is not
    moved (U71), so the one law gets its own value. The descent value differing by a factor of two between
    sortie 10 and card 2 is the user's point: it depends on the speed.

**(3) Is the user's (3) D4-1 working properly, or something more?**

Both, and they are two different halves of a change.

| Half of the change | What goes wrong | What cures it | Is it D4-1? |
|---|---|---|---|
| The plan is in front of the aircraft (the start; a climb or descent the collective cannot give) | the law asks for more to catch up; the aircraft arrives fast | the plan waits: it runs slower, so its end moves later | **yes: D4-1, made to read the height (D6-2)** |
| The aircraft is in front of a braking plan (the end) | it keeps 0.6 to 0.9 m/s too much and goes past | the aircraft gives the braking it is asked for (D6-3) | **no.** A clock can only slow a plan. Slowing a plan the aircraft is already overtaking makes the gap larger |

  - *"Shift the S-curve end time forward so that it matches what the aircraft is giving ... dynamically in the
    air"* is the first row, and it needs nothing learnt and nothing stored. While the plan is 4 m to 5 m in
    front, its clock runs at the share of its speed the aircraft is giving: on the bench, climbing 4.95 m/s
    against a plan of 8 m/s, the clock settles at about 0.6 and the rest of the S, its brake included, is
    flown at the aircraft's pace. When the aircraft closes up, the clock is whole again.
  - **Re-timing from a learnt rate is not built.** "What the collective delivers at this speed, learnt in
    flight" would be a number kept from one change for the next. The user dropped learning in flight on
    2026-12-04 (*"keep the per aircraft values. drop the idea about learing during flight and the aircraft
    memory."*), and his (3) asks for the re-timing *"dynamically in the air"*, which the clock is. What a learnt
    rate would add over the clock is small on the bench: the waited plan arrives 0.9 to 2.4 s after a plan drawn
    for the achieved rate from the start ((6)). U82 asks.
  - **Heading and speed.** Their clocks already read their own value (5° and 3 m/s in front), and card 2 met
    its go on both: the heading clock slowed in 1.45 % of the steps, the speed clock in none. Neither is
    changed. After D6-2 all three plans wait the same way, on the thing they plan.

**(4) The changes**

*D6-1. No fixed collective floor in the one law.* The solver's lower collective bound is the travel stop and the
pace, nothing else:

```
lo_c = max( -1, c_prev - down_rate * dt )            was: max( -1, min(c_prev, routine_collective_min), ... )
```

  - `routine_collective_min` (−0.5) stays in `flight_profile.lua` for today's law, untouched (U71: *"today's law
    - leave it as it is"*). The one law no longer reads it. What keeps the descent in hand is in (5).
  - *Superseded 2026-12-05 (amendment 6): "the routine floor (`routine_collective_min`)" in 1.8; "The routine
    floor (`routine_collective_min`, −0.5, **existing**) and the travel stops stay" in 1.11 and 1.12. The travel
    stops stay.*
  - **No rotor overspeed guard is added** (the user: *"DCS does not simulate rotor overpeed adverce effects.
    Therefore we do not need to guard against it. Keeping it a little bit simpler."*). 1.12 had already
    withdrawn the 101 % line on the same grounds. Card 2's highest was 96.6 %.

*D6-2. The height plan waits on height.* *(Amendment 9, 1.19 D9-7: and it does not wait while its own rate
points away from its goal. The rest of D6-2 stands.)*

```
dir     = sign(v_ref_h)                       (sign(goal - x_ref_h) while v_ref_h is zero)
gap_h   = ( x_ref_h - h ) * dir               m; h in the plan's own frame (AGL or barometric)
wait_h  = clamp( (lead_height_m - gap_h) / ((1 - lead_wait_from) * lead_height_m), 0, 1 )
```

  - This is `wait_factor`, the function the speed and heading plans already use, given the height in place of
    the vertical speed. One-sided as before: with the aircraft in front, `gap_h` is negative and the clock is
    whole. Nothing is stored and nothing is taken from the aircraft into the plan.
  - `one_law.lead_height_m` **5 m** (new; first cut, bench; range 2 to 10 m). With `lead_wait_from` 0.8
    (existing) the plan runs whole until it is 4 m in front and stands still at 5 m. On the bench 3 m, 5 m and
    8 m arrive within 0.2 s of each other and differ only in how far behind the aircraft flies; 5 m is clear of
    the 1.4 m to 2.1 m an ordinary change trails by, and is the user's ±10 % at the 50 m floor. Step 3a: no
    existing constant bounds how far a height plan may lead in metres. `lead_height_rate_mps` leaves the
    `one_law` table. *Superseded 2026-12-05 (amendment 6): "height on its rate" in the build of D4-1; "lead
    bounds ... height rate ... 2 m/s" in section 5's table, for the one law.*
  - **The correction on the rate is not slowed with the clock.** It still compares the aircraft with the plan's
    own vertical speed, so with the plan waiting it keeps asking for all the aircraft has. Tried the other way
    on the bench (compare with the plan's speed times the clock): the same climb took 32.1 s, not 27.6 s, and
    40.7 s, not 34.1 s, and went no less far past. Not adopted: it is the lazy version.
  - **Non-finite.** No value crosses the process boundary. A height that is missing, NaN or infinite gives
    `wait_h` 1 (the existing `wait_factor` path: nothing to wait for) and drops the height term from the wanted
    acceleration, as today; it is never read as "on the plan" by way of a stand-in height.

*D6-3. The lift row counts the lift the vertical speed is about to take.*

```
z_w     = lift_per_vs_scale * lift_per_vs(V)                     m/s^2 lost per m/s; a table by km/h
ahead   = min( z_w * lift_ahead_s, 0.5 )
e_lift  = w_lift * ( a_u* * (1 + ahead) - a_u )                  was: w_lift * ( a_u* - a_u )
```

  - In words: the vertical speed will change by `a_u*` × `lift_ahead_s` over the time the lift loop needs to
    answer, and that much more vertical speed will cost `z_w` times as much lift. The row asks for it now. It is
    the user's look-ahead rule (*"anticipating what is going to happen and reacting early"*) and amendment 1's
    *"by what I expect is needed. Then I observe and correct"*, applied to the one control that was still only
    correcting. In a held climb or descent `a_u*` is zero and the term is zero: it adds nothing at rest and
    holds nothing off its value.
  - `a_u*` is the wanted upward acceleration the row already has (after the sharing and the floor's bound).
    Nothing measured is differentiated and nothing is stored.
  - `one_law.lift_per_vs_table` (m/s² per m/s, by km/h): 150: 0.50, **200: 0.50 measured ((2))**, 250: 0.50,
    300: 0.50; all but 200 km/h **inferred**, and the next card measures 250 km/h. Under 100 km/h it is Stage
    7's. `one_law.lift_ahead_s` **0.4 s** (bench: 0.2 s leaves 1.5 m past, 0.4 s 0.3 m, 0.5 s 0.04 m with a
    delivery of 1.01 to 1.04, 0.8 s over-delivers at 1.13 to 1.17; range 0 to 0.8 s). `one_law.lift_per_vs_scale`
    **1.0** (range 0 to 2; 0 is off and flies as card 2 did). The product is bounded at 0.5, so the row never
    asks more than 1.5 times the wanted acceleration; the wanted acceleration keeps its own bounds (−0.3 g,
    +1.0 g) and the collective its pace.
  - At 200 km/h the factor is 1 + 0.50 × 0.4 = 1.2. It is, in effect, one over the 0.8 the aircraft delivered,
    reached from the measured loss and the loop's answer time and not set as a ratio.
  - **Missing signals.** With the speed missing or non-finite the table cannot be read and `ahead` is zero: the
    row is card 2's row. Never a stand-in speed.

*D6-4. The toy loses lift to its vertical speed.* `one_law_toy.lua` gets `lift_per_vs` (m/s² per m/s), **0.5 by
default**, taken off the upward acceleration times the vertical speed. One term, from the flight; nothing else
in the toy is fitted to it. The user's rule for the toy stands (a simple sanity model, not a match for DCS):
this is the one piece of physics without which the toy passed a height change the aircraft failed, twice.

*D6-5. The trace, the replay tool, the in-flight list.* Trace: `ol_gap_h` (m, how far the plan is in front) and
`ol_lift_ahead` (the factor less 1). `ONE_LAW_KEYS` gains `lead_height_m` 2 to 10, `lift_per_vs_scale` 0 to 2,
`lift_ahead_s` 0 to 0.8, each refused outside its range and when non-finite, by the existing check. The replay
tool prints, per height change: the fit of (2) (lift cell, `z_w`); the lowest collective and its fastest
movement; the largest vertical speed; when the height was inside 2 m for good; the lowest value of the clock;
and, where the clock slowed, the time the plan's own generator needs with its top rate set to the largest
vertical speed the aircraft held ((6)). The new constants are in `flight_profile.lua`'s `one_law` block,
outside body-layer, so they are ordinary profile values; they would want the tuning mechanism (root `CLAUDE.md`).
`EXPORT_SCRIPT_VERSION` moves on, as in the last two builds.

**What the bench shows** (`bench/height_retime.lua`; the toy with D6-4 at 0.5 /s unless said; 200 km/h, level
collective 0.0 as flown):

| Case | Law as built | D6-1 alone | D6-1 and D6-3 | D6-1, D6-2, D6-3 |
|---|---|---|---|---|
| 100 m up: past / achieved over asked / inside 2 m for good | 3.00 m / 0.81 / 27.8 s | the same | 0.31 m / 0.97 / 19.5 s | **0.31 m / 0.97 / 19.5 s** |
| 100 m down | 2.45 m / 0.59 / 30.7 s (floor) | 2.78 m / 0.83 / 27.5 s | 0.18 m / 1.00 / 19.7 s | **0.18 m / 1.00 / 19.7 s** |
| 27 m up; 27 m down | 1.36 m / 0.80 | | 0.45 m; 0.46 m / 0.96; 0.98 | **the same; 10.9 s** |
| Height clock in these | never slowed | never | never | **never (1.00 throughout)** |
| 100 m up from a collective of 0.55 (the stop gives 4.95 m/s) | stops 39 m short for good | the same | stops 41 m short for good | **0.10 m past; 27.6 s; clock 0.60** |

  - With the true loss other than the 0.5 /s assumed, the whole candidate, 100 m up / down: 0.3 /s: 0.05 m /
    0.06 m past, delivery 1.05 to 1.07; 0.7 /s: 1.23 m / 1.01 m, 0.91 to 0.94; 0.9 /s: 1.52 m / 1.58 m, the
    collective reaching a stop both ways and the clock down to 0.83; no loss at all (the toy before): 0.08 m,
    delivery 1.18, inside 2 m after 23.1 s. Inside the 2 m go from 0 to 0.9 /s.
  - At 150 km/h and at 250 km/h (the toy's loss the same 0.5 /s, which is not measured there): 0.02 m to 0.42 m
    past, delivery 0.92 to 1.02, 100 m inside 2 m for good after 19.8 s to 20.6 s, 300 m after 44.8 s to 45.8 s.
  - **Turns and speed changes are not moved.** The 318 bench cases of `test_flight_law_one_lua.py` were run on
    the candidate with the toy's loss on: 306 pass and the same 9 are xfail. All 36 turns of (ad), the bank's
    lead, the turn's pedal and U80's nose bound pass unchanged. The three that move are in (7).
  - **What the bench does not have.** The toy's loss is one number at every speed and both ways. The rotor
    RPM's dip in a climb is not in its lift. Its level collective at 250 km/h is a guess. Expect more than the
    bold column in flight; the card's go is (8)'s numbers.

**(5) The floor gone: what stops "collective to minimum for seconds" coming back**

Sortie 12 (2026-11-30): the collective dropped to its bottom stop for several seconds, the sink went past
10 m/s, and arresting it overshot badly. The user then: *"In normal flight descend rate should be capped to
something sensible that can be easily recovered from. Definately not more than 10 m/s."* The floor at −0.5 was
built from his *"about 30% of collective"*. On card 2 that position gave 6.1 to 7.0 m/s, not 8 to 10 m/s; his
answer: *"-> speed dependent. This is again why I resist fixed numeric limits."*

What bounds a descent in the one law, with no control position in the list:

| Bound | Kind | Size | Source |
|---|---|---|---|
| The plan's vertical speed downward | a limit on the goal | 8 m/s from 80 km/h up, less below (the vortex-ring ramp) | existing `routine_descent_rate_mps`, the user's *"8 m/s in general"* |
| How fast that builds | a limit on the goal | 2.0 m/s² and 1.1 m/s³ at 200 km/h | existing `alt_accel_cap_fast_mps2`, `jerk_height_mps3` |
| The wanted downward acceleration | a limit on the goal | 0.3 g | existing `a_u_d_down_max_g` |
| The collective's pace | a margin on the control | 0.4 /s, both ways | existing `c_pace`, the user's 5 s stop to stop |
| The plan waits when the aircraft is 4 m to 5 m behind it | D6-2 | | new |
| The collective is moved for the sink the plan asks, as it builds | D6-3 | | new |

On the bench (toy 0.5 /s, and 0.3 /s in brackets):

| Case | Lowest collective | Fastest movement | Largest sink |
|---|---|---|---|
| 100 m down | −0.70 (−0.56) | 0.34 /s | 8.09 m/s |
| 300 m down | −0.70 (−0.56) | 0.34 /s | 8.09 m/s |
| "Down 100 m" given in a climb of 8 m/s (sortie 12's reversal) | −0.66 (−0.53) | 0.40 /s | 7.7 m/s |
| A take 60 m above the goal, already sinking 6 m/s | −0.59 (−0.46) | 0.40 /s | 6.2 m/s (6.7 m/s) |
| A take sinking 12 m/s, told to hold | −0.51 up to +0.56 | 0.40 /s | 12 m/s at the take, arrested; no hand-back |

  - So at 200 km/h a planned 8 m/s descent is expected to put the collective at about −0.6 to −0.7, held, and
    reached at 0.3 /s. That is 15 % to 20 % of the travel where the user's own figure was 30 %; U85 asks about
    the rate, since the position is now whatever the rate needs.
  - **If the bottom stop is reached** (a speed where the loss is nearer 0.9 /s: on the bench both stops are
    reached for a moment at 0.9 /s), the stop binds, the aircraft sinks at what that gives, and the plan waits
    (D6-2). The collective then does stand on its stop, but the sink is still at most the plan's 8 m/s, which is
    what made sortie 12 a lurch. The card reads the lowest collective at each speed.
  - **A sink line at the user's 10 m/s** (the wanted downward acceleration shrinking to nothing as the measured
    sink reaches 10 m/s, in the form of the floor's bound) was put on the bench: it changes nothing in any case
    above, because the sink never passes 8.1 m/s once the law is flying. It is not built. U83 asks; the
    candidate's diff has it for the day a card shows a sink past the plan's.
  - Vortex ring: the plan's sink bound by speed below 80 km/h and the hand-back under 40 km/h with 6 m/s of
    sink are unchanged. No card here goes below 150 km/h.

**(6) "Not lazy", in numbers**

| Case | Reading | Bench | Go for the test and the card |
|---|---|---|---|
| He can give the plan's rate: 100 m at 200 km/h, up or down | inside 2 m of the goal for good | 19.5 s and 19.7 s (the plan flown on a toy with no loss at all: 19.5 s) | **at most 22 s**, and the height clock at 1.00 throughout |
| The same, 27 m | | 10.9 s | at most 13 s |
| He cannot (the collective on a stop): 100 m with 4.95 m/s, 3.57 m/s available | against a plan drawn for that rate from the start | 27.6 s against 25.2 s; 34.1 s against 31.9 s | **at most 3 s later** than the plan drawn for the rate he gave |
| The same, on the old floor (6.5 m/s, 4.65 m/s) | | 22.7 s against 21.6 s; 27.2 s against 26.3 s | |
| 300 m at 275 km/h from a collective of 0.62 (3.8 m/s available) | | 82.8 s against 83.1 s | |
| Any change | the clock never stays at zero | lowest 0.42 | the clock is above 0.3 whenever the aircraft is moving toward the goal |

  - Card 2 flew its two changes to *first* inside 2 m in 18.4 s and 20.4 s and then went past; the 22 s is "for
    good", with nothing past 2 m after it.
  - Speed and heading keep their own goes (1.15 (6)): 50 km/h in about 18 s to 19 s as flown, and the turns.
    Their clocks are not changed, so nothing here can slow them.
  - The 2.4 s is what waiting costs over knowing the rate beforehand: the aircraft flies 4.6 m behind a plan
    that is being slowed, and closes that at the end. It is the price of learning nothing ((3), U82).

**(7) Tests**

New, section 6's list continued:

- **(aj)** the counterfactual: on the toy with its loss at 0.5 /s and `lift_per_vs_scale` 0, a 100 m climb at
  200 km/h delivers under 0.85 of what is asked and goes more than 2.5 m past (bench 0.81, 3.00 m; flown 0.78,
  3.66 m). With the toy's loss at 0, the same law reads 0.95 to 1.05 (what (ag) asserted).
- **(ak)** height changes with D6-3: 27 m and 100 m, up and down, at 150, 200 and 250 km/h: delivery 0.90 to
  1.10; at most 1 m past; back through by at most 0.5 m; 100 m inside 2 m for good in at most 22 s; the clock
  1.00 throughout; the collective never faster than 0.4 /s. With the toy's loss at 0.3 and at 0.7 /s: at most
  2 m past. Recorded, not asserted: 0 and 0.9 /s.
- **(al)** the plan waits and still arrives: 100 m up from a collective of 0.55 with the toy's loss at 0.5 and
  0.7 /s: at most 1 m past; inside 2 m for good no more than 3 s after the same change with
  `routine_climb_rate_mps` set to the rate held (bench 2.4 s and 2.2 s); the clock never under 0.3. And the
  fault of (1): a plan standing still 5 m in front of a level aircraft runs again as soon as the aircraft has
  closed the gap to under 5 m (the clock on the rate never did).
- **(am)** the floor gone: 100 m and 300 m down at 200 km/h: collective never under −0.85, never faster than
  0.4 /s, sink never over 8.5 m/s; "down 100 m" from a climb of 8 m/s the same; a take sinking 12 m/s holds
  without a hand-back. `routine_collective_min` set to −0.2 in the profile changes no write of the one law,
  step for step; today's law's pinned digest is unchanged.
- **(an)** the height clock by itself: 1 at 4 m in front, 0 at 5 m, 1 with the aircraft in front; 1 with the
  height missing, NaN or infinite; unchanged across a change of frame (AGL to barometric and back) with the
  same gap; `lead_height_m` changed in a hold moves no control.
- **(ao)** the lift row's look-ahead by itself: `lift_per_vs_scale` 0 writes, step for step over a 100 m climb,
  what the law without the term writes; the factor is 1.2 at 200 km/h and never over 1.5 at any setting in
  range; zero in a held climb; with the speed missing, NaN or infinite it is zero and the row still corrects;
  a scale changed in a hold moves no control.
- The replay tool: the fit of (2) on a synthetic climb with a known loss; the "plan drawn for the rate held"
  time against a hand-run generator; card 2's trace as a smoke run, reading 0.50, 0.50 and the two overruns.

Existing tests that move on the candidate (each forced, nothing loosened):

| Test | On the candidate | What it becomes |
|---|---|---|
| (ag) `test_ag_the_lift_row_delivers_what_it_asks_on_the_toy[100]` | 0.71: it starts at a collective of 0.4, and with the toy's loss an 8 m/s climb needs 0.7 more than level, past the stop | starts at the flown level collective (0.0 at 200 km/h); folded into (ak) |
| `test_a_reference_too_far_ahead_stops_its_clock_and_asks_only_the_correction[height]` | fails: it puts the plan's vertical speed ahead, which the clock no longer reads | rewritten on the height, as its speed and heading cases are |
| (o5) `test_o5_a_weaker_true_stick_holds_without_a_wobble[climb]` | 0.72 °/s in its last 5 s: the 300 m climb at 275 km/h from 0.62 now runs on the stop at 3.8 m/s and takes 82.9 s, so the 60 s window is mid-climb | run for 90 s (reads 0.02 °/s); the test's own comment names this window problem |

**(8) The next card (card 3)**

Branch and flag as card 2. Over the sea, 500 m, calm, all SAU channels off, bank limit 30°, air start, the
debug API flying it. Each goal sent, then held 45 s; a hold is read from 40 s after the last change.

| # | What | Why |
|---|---|---|
| 1 | Take at 200 km/h, hold | the base |
| 2 | `lift_per_vs_scale` 0, then 500 m → 600 m → 500 m | the new term off, with D6-1 and D6-2 in: what the clock and the missing floor do alone |
| 3 | `lift_per_vs_scale` 1, then 500 m → 600 m → 500 m | the change itself, beside 2 |
| 4 | 500 m → 530 m → 500 m | a small change |
| 5 | 500 m → 800 m → 500 m | a long steady part: the lowest collective, the sink held |
| 6 | 200 → 250 km/h, hold | card 2's speed change again |
| 7 | 500 m → 600 m → 500 m at 250 km/h | the loss at 250 km/h; whether the collective runs out going up (U84) |
| 8 | 500 m → 530 m → 500 m at 250 km/h | |
| 9 | Turns at 250 km/h: 30° each way, 90° each way | nothing regressed |
| 10 | 250 → 200 km/h, then 90° each way at 200 km/h | the same |

**Go.** Height: at most 2 m past (2 % of the change if that is more), back through by at most 1 m (U79,
unchanged); 100 m inside 2 m for good in at most 22 s where the clock stayed at 1.00, and otherwise at most 3 s
after the plan drawn for the rate he held (U81); achieved over asked 0.9 to 1.1 with the term on; sink never
over 8.5 m/s; the collective never faster than 0.4 /s. Row 2 is a comparison and has no go of its own. Turns,
holds and speed changes: 1.15 (6), as card 2 met them. **Read, no go:** the fitted loss at 200 and at 250 km/h
(it sets the table's 250 km/h value); the lowest collective in each descent; the lowest rotor RPM in each
climb; how low the clock went on row 7.

**1.17 Amendment 7 (2026-12-06): what card 4 showed on heading at 150 km/h and on the speed-up, and what changes**

The flights: `docs/acceptance/2026-12-06-bl-b154-card4-flight.md` (the user's words, the main loop's readings) and
`docs/acceptance/2026-12-06-bl-b154-card3-flight.md`. What flew: `feature/bl-b154-one-law` at `34494f00`, the law
of 1.16. Trace: recorder session `b154-card4`, one mission, 54 603 rows, no time reset; cards 2 and 3's traces
beside it for the speed-ups. "Measured" is read from a trace by a scratch script; "bench" is the toy, sanity only.
The user's standing direction for (1): *"a fixed limit like this will sometimes be appropriate and sometimes
cause unwanted behaviour"*; *"instead of fixed limits on anything I'd prefer smooth controlling towards set
goals"*; and U77, on heading means the nose.

**(1) The nose 4° short at 150 km/h: the bound binds, the gate does not**

| Reading, at rest | 150 km/h | 200 km/h | 250 km/h |
|---|---|---|---|
| Sideslip the aircraft rests at | 6.9° to 7.3° | 1.7° | −0.05° |
| Sideslip at rest as learnt (`ol_beta_rest`) | **3.000°**, every hold | 1.7° | −0.05° |
| Nose against the goal heading | **4.1° to 4.4° short** | on it | on it |
| Steered heading against the goal | on it | on it | on it |
| Ball | 0.029 to 0.032 | 0.029 to 0.031 | 0.029 to 0.031 |
| Learning gate open, share of each 20 s of hold | 0.83 to 1.00 | 1.00 | 1.00 |

  - **The ball's 0.03 is its centre** (`ball_centre` 0.03, existing; the pedals hold it there). So the gate of
    D5-3 (nose under 0.3 °/s, ball within 0.01 of the centre) is open through every hold at 150 km/h. The brief
    asked whether the gate or the bound binds: **only the bound.** The value went −3.0° → +3.0° in the first
    minute after the take (it follows) and then stood on the bound at every hold at 150 km/h.
  - The sideslip at rest is a steep function of speed at the low end: 7.3° at 150 km/h against 1.7° at 200 km/h.
    The ±3° was sized on 200 and 250 km/h alone (1.14 (3)).
  - It also follows the speed during a change: on 150 → 250 km/h the gate opened 15 s into the change and the
    value was at 0.0° on arrival, the nose on the heading. On 250 → 150 km/h the ball sat 0.012 to 0.017 off
    its centre, the gate stayed shut for most of the change, and the value arrived at 2.6°.
  - Seen beside it, read only: the largest sideslip of the flight was **16.2°** (a 30° banked left turn, the
    speed sagging from 150 to 134 km/h), past `beta_max_deg` 15°. And the speed in a 90° turn at 150 km/h went
    134 km/h one way and 158 km/h the other. The next card reads both; nothing is designed on them here.

**(2) The early nod: the same on every speed-up flown, and what it is made of**

| Speed-up | Nose lowest | Then back to | Nod | Plan's speed ahead, most | Asked acceleration, most | Flown acceleration, most |
|---|---|---|---|---|---|---|
| Card 4, 150 → 250 km/h, t 576.8 s | −7.35° at 3.9 s | −5.20° at 7.2 s | **2.15°** | 2.60 km/h at 2.4 s | 1.01 m/s² at 2.6 s | 1.13 m/s² at 4.4 s |
| Card 4, 150 → 250 km/h, t 795.8 s | −7.42° at 3.9 s | −5.27° at 7.3 s | **2.15°** | 2.59 km/h at 2.3 s | 1.01 m/s² at 2.5 s | 1.13 m/s² at 4.1 s |
| Card 3, 200 → 250 km/h | −9.70° at 4.1 s | −7.58° at 7.3 s | **2.12°** | 2.70 km/h at 2.5 s | 1.02 m/s² at 2.7 s | 1.18 m/s² at 4.4 s |
| Card 2, 200 → 250 km/h | −9.70° at 5.0 s | −7.54° at 8.2 s | **2.16°** | 2.72 km/h at 3.4 s | 1.02 m/s² at 3.4 s | 1.19 m/s² at 5.3 s |

  - **It was always there.** U79 counts turns of more than 2°. On 200 → 250 km/h the acceleration lasts 16 s and
    the nose, after the nod, has 1.4° further down to go: the count reads one turn. On 150 → 250 km/h it lasts
    35 s, the level nose goes from −0.3° to −4.5° as the speed rises, so the nose goes on down to −8.9°: the
    same nod now reads as three turns. That long way down is the plan, not a fault.
  - **Not the cause** (measured through both of card 4's speed-ups): the sharing (share 0.000), the speed clock
    (1.000 throughout), the collective's stop (highest 0.65, pace at most 0.2 /s), the expected stick with the
    collective (under 0.001). D5-6 stays unbuilt.
  - **The wanted nose itself nods**, and the nose follows it within 0.4°. The wanted nose is the present nose
    plus the change that gives the missing acceleration (1.5), and the asked acceleration is the plan's plus
    0.3 /s times how far the speed is behind the plan (1.3). Three parts:

| Part | Flown, of 2.15° | Toy, of 1.44° | What it is |
|---|---|---|---|
| The correction on the plan's head start | about 1.2° | 1.15° | The plan reaches 0.80 m/s² in about 1.3 s. A nose bounded to 6 °/s and 8 °/s² needs about 3 s. In between the plan's speed gets 2.6 km/h ahead; the correction adds 0.21 m/s² (1.2° of nose) to catch that up, and takes it away again once it is caught |
| The acceleration is older than the nose | about 0.45° | 0.45° | The forward acceleration the law reads is 0.11 s to 0.16 s old (estimator windows; fitted, `bench/accel_age_fit.py`). The wanted change is added to the nose of this step, which has moved 2.8 °/s × 0.16 s further since |
| The nose passing its wanted value | about 0.4° | the rest | Pitch rate gain 1.5 /s on an attitude gain of 1.0 /s (1.14 (1): the flight set 1.5 /s; not touched) |

  - Bench (`bench/speed_nod.lua`; the toy as built nods 1.44° on 150 → 250 km/h and 1.36° on 200 → 250 km/h, so
    it shows the kind at two thirds of the size):

| On the toy, 150 → 250 km/h | Early nod | Past the goal | Inside 1 km/h from |
|---|---|---|---|
| As built | 1.44° | 1.64 km/h | 39.6 s |
| A gentler start alone, `jerk_speed_mps3` 0.5 / 0.3 / 0.2 m/s³ (not chosen) | 1.76° / 1.38° / 0.81° | 1.95 / 1.80 / 1.45 km/h | 39.4 / 39.8 / 40.6 s |
| The plan's acceleration read 0.5 / 1.0 / 1.5 s ahead (not chosen) | 1.33° / 1.53° / 1.53° | 0.72 / 0.00 / 0.00 km/h | 35.6 / 35.8 / 40.1 s |
| D7-2 alone, 0.114 s (the toy's own age) | 0.99° | 1.80 km/h | 40.2 s |
| D7-3 alone, 1.0 s | 0.55° | 0.06 km/h | 37.0 s |
| **D7-2 and D7-3** | **0.24°** | **0.26 km/h** | **36.9 s** |
| the same with D7-2 at 0 / 0.25 / 0.4 s | 0.55° / 0.05° / 0.01° | 0.06 / 0.50 / 0.73 km/h | 37.0 / 36.9 / 36.9 s |
| the same with D7-3 at 0.5 / 0.75 / 1.5 / 2.0 s | 0.59° / 0.40° / 0.01° / 0.00° | 0.95 / 0.58 / 0.00 / 0.00 km/h | 36.2 / 36.5 / 38.0 / 39.1 s |

    The other changes (200 → 250, 150 → 200, 250 → 150, 250 → 200 km/h) read 0.08° to 0.24° of nod, 0.26 to
    0.32 km/h past and 2.7 s sooner inside 1 km/h than as built. Nothing gets slower.
  - Read, not designed on: the aircraft gives **0.138 m/s² per degree** of nose on a speed-up and **0.087 m/s²
    per degree** on a slow-down, where the law counts 0.171 (g). So the law asks too little nose each step and
    gets there in more steps; that is slower, not a nod, and the slow-downs flew one turn. The toy gives 0.171.

**(3) What changes**

*D7-1. The sideslip at rest has no bound of its own.* While the gate of D5-3 is open, the measured sideslip
**is** the sideslip at rest; the gate is what keeps a wrong value out, and a bound on top of it can only be right
at some speeds.

```
beta       = clamp( sideslip, -20 deg, +20 deg )      was 15 deg
beta_rest -> beta with 5 s, only while the gate of D5-3 is open        no other bound
at a take:  beta_rest = beta
```

  - `beta_rest_max_deg` is removed (profile, law, the take, the in-flight list never had it). The value is a
    slow copy of a bounded input, so it cannot leave ±20°.
  - **Superseded 2026-12-06 (amendment 8, 1.18):** the two lines "`beta_rest -> beta` with 5 s" and "at a
    take: `beta_rest = beta`" above. What follows the sideslip through the gate is the trim on top of a
    function of speed (D8-1, D8-2), and the take is D8-3. "No other bound" stands.
  - `beta_max_deg` **20°** (was 15°, "from the largest measured 10.2°"; card 4 measured 16.2°). It stays a
    bound on an input, which is what sane values asks of one; it is not a limit on what he flies.
  - Not chosen: bounding it at 15° by a second constant (the same number twice), and a bound that follows the
    speed (a table that has to be right at every speed, weight and wind to never bind; the gate already is).
  - *Superseded 2026-12-06 (amendment 7): in 1.14 (3) D4-2, "bounded to +-3 deg", "`beta_rest = clamp(beta, -3,
    +3)`", "`beta_max_deg` 15°" and "`beta_rest_max_deg` 3° (from the measured 2.0°)"; in Co-moving Fields,
    "`clamp(sideslip, ±3°)`" and "inside ±3°".*
  - Bench (`bench/rest_sideslip.lua`; the toy's pedal-moved nose resting at 7.3°): a 30° turn at 150 km/h ends
    with the nose 4.30° short as built and 0.00° with D7-1, inside 1° from 9.1 s. At rests of 1.7° and 0.0°
    nothing changes. A value that starts wrong by 4.3° / 7.3° / 4.7° is inside 1° for good after 16.9 / 24.6 /
    18.0 s (flown: 4.6° learnt in about 17 s, t 140 to 160 s). That time is U86.
  - **Below 150 km/h (Stage 7; not now).** The sideslip at rest grows fast as the speed falls and stops meaning
    anything near the hover, where the exported sideslip is the direction of a small speed. Stage 7 has to decide
    how the steered heading of D4-2 hands over to the nose's heading as the speed goes; the ±20° on the input is
    the only thing that holds until then, and it is not a design for slow flight. The one law takes no take under
    100 km/h (`min_take_ias_kmh`, existing) and no card flies under 150 km/h before Stage 7. If a card between
    now and then goes to 120 km/h, it reads the sideslip and the nose there first.

*D7-2. The wanted nose is counted from the nose of the acceleration's own moment.*

```
theta_then = theta - clamp( q x accel_age_s, +-(nose_rate_max x accel_age_s) )
theta*     = theta_then - (a_f* - a_f) / (g x n)            was: theta - ...
```

  - `accel_age_s` **0.15 s** (new; measured 0.16 s, 0.16 s, 0.11 s; the estimator's 0.1 s mean and 0.2 s slope
    give 0.15 s by themselves; range 0 to 0.4 s; 0 is the law as built). `q` is the measured pitch rate,
    existing and already checked; missing means no shift. The shift is bounded to what the largest asked nose
    rate gives (6 °/s × 0.15 s = 0.9°), so an upset's pitch rate cannot move the wanted nose by more. (The
    candidate diff was benched without this bound and without the trace field; the build adds both.)
  - Pitch only. The bank's side of 1.5 already reads a bank averaged over 0.1 s (`phi_bar`), 0.1 s younger than
    its acceleration; no fault has flown there (turns met their go) and it is not changed.
  - Step 3a: `w_v_s` 0.1 s, `w_a_s` 0.2 s (the windows whose age this is), `lift_ahead_s` 0.4 s and the control
    positions' lag shift in `flight_signals.lua` are the existing constants of this kind. None dates the
    acceleration against the attitude.

*D7-3. The speed correction reads the plan where the aircraft is expected to be.*

```
a_plan = ref_spd.v x wait_spd                                 as built
a_f*   = a_plan + k_speed_error x ( ref_spd.x - speed_trail_s x a_plan - v )
```

  - An aircraft following an accelerating plan through a nose that takes time is behind it in speed by the
    acceleration times that time. That much is expected and is not an error to chase. It is the user's rule of
    amendment 6 on the speed axis: *"If the aircraft lags behind the S-curve, do not overcorrect"*; and it is
    not lazy, because the plan's own acceleration is still asked in full (bench: 2.7 s sooner inside 1 km/h).
  - `speed_trail_s` **1.0 s** (new; 1 / `k_att`, the time the nose takes to answer, the number D5-2 already
    uses for the bank; flown: 2.6 km/h behind at 0.8 to 1.0 m/s² is 0.75 s to 0.9 s with the correction already
    pulling; range 0 to 2 s; 0 is the law as built). The term is at most 2 s × 1.4 m/s² = 2.8 m/s and is zero
    in a hold and at the goal, where the plan's acceleration is zero, so the held speed and the end are closed
    on the plan as before.
  - Not chosen: a gentler start (it has to go to 0.2 m/s³ to help and is then slower) and the plan read ahead
    (it steps the asked acceleration at the start, and the nose's own limits then make the nod).
  - Step 3a: `k_speed_error` 0.3 /s, `lead_speed_mps` 3 m/s (the speed clock waits from 2.4 m/s behind; the nod
    is made at 0.7 m/s and the clock is not for routine lag), `jerk_speed_mps3`, `speed_accel_cap_mps2`. None
    discounts an expected lag.
  - The height row has the same shape (the plan's vertical speed against the aircraft's). It met its go on
    cards 3 and 4 and is not changed.

*D7-4. The trace and the in-flight list.* New field `ol_spd_trail` (m/s, the expected lag taken off). The
in-flight list gains `accel_age_s` (0 to 0.4) and `speed_trail_s` (0 to 2), set only in a hold. The replay tool
prints, per speed change, the early nod (the first turning point of the nose in the first 12 s and how far it
comes back) beside the lowest nose. Outside body-layer, so ordinary profile values; they would want the tuning
mechanism (root `CLAUDE.md`). No new value crosses the process boundary except the two in-flight keys, which the
debug API already checks finite and bounds.

```mermaid
flowchart LR
    P["speed plan<br/>speed, acceleration"] -->|acceleration| S(("+"))
    P -->|"speed, less 1.0 s x acceleration<br/>(D7-3: where he is expected to be)"| E(("−"))
    V["measured speed"] --> E
    E -->|"x 0.3 /s"| S
    S -->|wanted forward acceleration| D["wanted nose =<br/>nose 0.15 s ago (D7-2)<br/>+ change for the missing acceleration"]
    A["measured forward acceleration<br/>(0.15 s old)"] --> D
    Q["measured pitch rate"] --> D
```

**(4) Tests** (section 6; the toy, sanity only)

- **(ap)** the nose at 150 km/h on a toy resting at 7.3° of sideslip (the pedal-moved nose): a 30° turn each
  way ends with the nose within 0.5° of the goal and the learnt value within 0.2° of 7.3°; at rests of 1.7° and
  0.0° the result is what it was. Bench: 0.00°.
- **(aq)** a sideslip at rest that starts 4.3° and 7.3° wrong is inside 1° of the goal for good within 30 s,
  and never moves while the gate is shut (nose rate over 0.3 °/s, or the ball off centre). Bench: 16.9 s, 24.6 s.
- **(ar)** the early nod: on 150 → 250, 200 → 250 and 150 → 200 km/h the nose comes back by at most 0.5° after
  its first turning point, the speed goes at most 1 km/h past, and it is inside 1 km/h no later than the law as
  built. The counterfactual, in the same test: with both values at 0 the nod is over 1.2°. Bench: 0.17° to 0.24°.
- **(as)** each by itself: with `accel_age_s` 0 and `speed_trail_s` 0 the law writes, step for step, what it
  wrote before; in a hold `ol_spd_trail` is 0; a pitch rate of 30 °/s moves the wanted nose by no more than
  0.9°; a missing pitch rate moves it by nothing.
- The 347 existing one-law cases were run on the candidate with both values on: 338 pass, 9 xfail as before.
  Nothing is re-based.

**(5) The next card (card 5), and its go.** Calm, over the sea, 500 m, SAU off, bank limit 30°, each goal held
45 s. The main loop flies rows 1 to 6; rows 7 to 9 are the takes Stage 1 still owes, where the user flies the
state by hand and the main loop takes.

| # | What | Why |
|---|---|---|
| 1 | Take at 150 km/h (main loop's), hold 60 s | the sideslip at rest learnt past 3° |
| 2 | 150 km/h: heading 30° right, back, 90° right, back, 90° left, back | D7-1 |
| 3 | 150 → 250 km/h, hold; 250 → 150 km/h, hold | D7-2, D7-3; and the nose's heading after each (U86) |
| 4 | `accel_age_s` 0 and `speed_trail_s` 0, then 150 → 250 → 150 km/h | the off side, beside 3, as card 3 did for the lift term |
| 5 | both back on; 150 → 200 km/h, 200 → 250 km/h | card 2 and 3's change again |
| 6 | 250 km/h: 500 → 600 → 500 m; 90° each way | nothing regressed |
| 7 | **User flies level at 150 km/h, says so; take; hold 60 s; hand back** | owed by Stage 1 |
| 8 | **User flies level at 250 km/h; take; hold 60 s; hand back** | owed by Stage 1 |
| 9 | **User flies a steady 20° bank at 200 km/h; take; hold 30 s; hand back** | owed by Stage 1; reads the bank's overshoot at the take |

**Go.** Turns at 150 km/h: the nose at most 2° past, inside 1° from 10 s after the roll-out (1.15 (6),
unchanged; card 4 read 4.1° to 4.4° short). Speed changes: at most 3 km/h past and 1 km/h back (unchanged), the
nose turning by more than 2° at most once (U79, unchanged), and the early nod at most 1° (new; flown 2.15°).
Takes: Stage 1's go as written (held within 10 %, any wobble dies out, nothing jumps at the take or the
hand-back). Row 4 is a comparison and has no go of its own. **Read, no go:** how long after each speed change
the nose is inside 1° of the heading (U86); the largest sideslip and the speed's sag in the 90° turns at
150 km/h; the acceleration's age and the acceleration per degree of nose from the replay tool; the bank's
overshoot on row 9.

**1.18 Amendment 8 (2026-12-06): the sideslip at rest is a function of speed, and the learning trims it**

The flights: `docs/acceptance/2026-12-06-bl-b154-card5-flight.md` and
`docs/acceptance/2026-12-06-bl-b154-card6-flight.md` (the user's words, the main loop's readings). What flew:
`feature/bl-b154-one-law` at `0280ba54`, the law of 1.17. Traces: recorder sessions `b154-card2` to
`b154-card6`, each cut at its last time reset. "Measured" is read from a trace by `bench/rest_sideslip_fit.py`;
"replay" is that script's open-loop replay of the rule over the flown traces; "bench" is the toy, sanity only.
The user's direction (verbatim, 2026-12-06): *"Yes, I agree to functions. You are welcome to use mathematical
functions to calculate values, of anything really. Function over time or speed or any other value that
produces some other value to use for control law. Highly recommended."* On the lift loss: *"That too is
really a function of speed, not a table."* On a per-speed table for this value (U86): *"Don't build the
table."*

**(1) The cause: one learnt number for a value that moves 7° with the speed**

  - The steered heading is nose + sideslip − sideslip at rest (D4-2). The sideslip at rest is learnt only at
    rest (D5-3) and has had no bound since D7-1. So after a speed change it holds the old speed's value until
    it has been at rest long enough to learn the new one, and the nose stands that far off the heading while
    the law, steering the steered heading, sees no error.
  - Card 6, rows 1 and 4 (a 90° turn ending during 150 → 250 km/h): at the roll-out the learnt value is 7.4°
    and 7.1°, the aircraft's sideslip −1.1° to 0°, the bank level, the heading reference on the goal. The nose
    is 8.5° and 9.6° past and comes in over 30 to 40 s as the value is relearnt.
  - Card 5: after 250 → 150 km/h the nose is 4° off at arrival, 6.2° at +5 s, inside 1° from about +28 s,
    three times alike. The user's condition on U86 (*"as long as the heading first stabilizes close to the
    goal"*) is not met.
  - **Not this cause, and not changed here:** card 5's 90° left turn at 150 km/h (4.4° past). The learnt value
    was right there (6.81° against 6.8° to 6.9° measured). The speed sagged to 136 km/h in the turn, the
    sideslip stood at 14.9° at the start of the roll-out, came through its rest and on down to 3.4° and back
    within 10 s; the nose followed it. That is the nose's own swing on the way out of a slow left turn (the
    pedal's turn value at 150 km/h is inferred, not fitted, 1.15 D5-1), and the user accepted the miss (*"none of them are
    very important as long as the goal is reached"*). Card 7 reads it again.

**(2) The function and its fit**

Form, from the forces (inferred): with the ball centred there is no side force left over, so the tail rotor's
side thrust is carried by the fuselage flying a little sideways. The fuselage's side force per degree grows
with the dynamic pressure, so the sideslip is the tail rotor's thrust over V². The fin is set to take part of
the torque, and its share also grows with V², which leaves a constant. With the torque nearly the same from
150 to 250 km/h (the collective at rest reads within 0.2 of the same there), that is

```
beta_fn(V) = a / V^2 + b        V = indicated airspeed, km/h, taken inside 150 to 320 km/h
a = 256 000 deg (km/h)^2        b = -4.3 deg
```

Measured: 68 holds on five cards (the law flying, the gate of D5-3 open, forward acceleration under 0.15 m/s²,
vertical speed under 1 m/s, 25 s or more, the first 10 s dropped), one mean per hold:

| Speed | Holds | Sideslip at rest, per hold | The function | Measured less the function |
|---|---|---|---|---|
| 150 km/h | 15 | 6.5° to 7.3° (mean 6.99°) | 7.08° | −0.09° (−0.51° to +0.26°) |
| 161 km/h | 1 | 5.83° | 5.62° | +0.20° |
| 200 km/h | 24 | 1.5° to 2.0° (mean 1.89°) | 2.10° | −0.21° (−0.60° to −0.05°) |
| 250 km/h | 28 | −0.15° to +0.01° (mean −0.07°) | −0.20° | +0.13° (+0.05° to +0.22°) |

  - **Residual:** 0.21° rms over the 68 holds, largest 0.60°. The same aircraft at the same speed reads up to
    0.8° apart from hold to hold at 150 km/h and 0.5° at 200 km/h, so the function is as close as one hold is
    to the next.
  - Fitted by least squares on the mean of each speed flown (a 255 400, b −4.27; rounded). Other forms, same
    fit: a/V + b 0.37° rms and 0.87° largest; a/V³ + b 0.19° and 0.66°; a/V⁴ + b 0.30° and 0.78°; a straight
    line 0.76° and 1.46°. The V² form is the one the forces give and is within 0.02° of the best.
  - A check the fit did not use: at 220 km/h the sideslip read 0.33° on the way up (collective 0.45 higher than
    a hold's) and 1.93° on the way down (0.42 lower); taken to a hold's collective between them, about 1.2°.
    The function gives 0.99°.
  - **Bound.** The speed is taken inside 150 to 320 km/h, so the function gives +7.08° to −1.80° and nothing
    else. 150 km/h is the lowest speed with a hold in the fit. 320 km/h is a first cut above any speed a card
    flies; 250 to 320 km/h is the fitted curve carried on (280 km/h: −1.0°), unflown, and the 280 km/h stage
    reads it. The value changes by at most 0.15° per km/h (at 150 km/h), so a speed that jumps 5 km/h moves it
    0.8°.
  - **Below 150 km/h (Stage 7; not now): the function holds its 150 km/h value, 7.08°, and the trim learns the
    rest, which is what the law does today at every speed.** The forms above give 11° to 19° at 120 km/h, so
    none of them is to be trusted there, and near the hover a sideslip is the direction of a small speed
    (1.17 (3), D7-1's last point). Card 4's left turn sagged to 134 km/h in the turn; the function holds 7.08°
    through that, as the learnt value did.
  - **Missing or non-finite speed:** the function gives no value (never zero, never the value of a stand-in
    speed); the last good value is held and nothing is learnt (D8-2). Checked with `math.isfinite()` where the
    function reads the speed, as `lift_per_vs` does.
  - **Read, not designed on: the collective moves it too.** At 200 to 220 km/h the sideslip at rest falls about
    1.8° for 1.0 more collective (0.93° against 1.61° at 200 km/h with the collective 0.4 higher; the 220 km/h
    pair above), and 0.2° to 0.6° per 1.0 at 250 km/h. A raise for more torque should ask for more tail rotor and
    so more sideslip by the forces above; it reads the other way, so this part is not understood. It is why the
    replay still shows the nose 0.8° to 1.4° off around 200 km/h in the middle of a speed-up. If card 7 shows
    it matters it is a second term of the same function, and a new amendment.
  - Step 3a: `rho_d_table` and `k_turn_table` (pedal against speed), `lift_per_vs` (the existing function of
    speed, and the pattern this follows), `beta_max_deg`, `beta_rest_tau_s`, `beta_rest_ball`, `beta_hold_s`,
    `beta_fade_deg_s`. None gives the sideslip against speed. The toy's `YAW_FIT` rests (2.0°, 2.0°, 0.0°) are
    amendment 5's and stay as the existing cases' values.

**(3) What changes**

*D8-1. The sideslip at rest is the function of speed plus a trim.*

```
beta_fn    = a / V^2 + b,  V inside 150 to 320 km/h        held at its last value while the speed is missing
beta_rest  = beta_fn + beta_trim                            read wherever D4-2 reads beta_rest
```

*(Amendment 10, 1.20 D10-7: the gate gains level flight, the collective at rest and live readings.)* *(Decision REVISED 2026-12-07 (amendment 10a, 1.20 (8) D10-8): with the pedals on the sideslip the trim follows the ball-centred sideslip, from the ball's offset in degrees; the ball's own condition leaves the gate.)* *D8-2. The learning trims what the function leaves.* The gate of D5-3 and its 5 s are unchanged; what follows
the measured sideslip through the gate is the trim, not the whole value:

```
beta_trim -> (beta - beta_fn) with beta_rest_tau_s 5 s, only while the gate of D5-3 is open and the speed is good
```

  - At rest the sum is the measured sideslip exactly, as today, so a hold ends with the nose on the heading
    whatever the function's error is at that speed, weight or day (U77: on heading means the nose).
  - **What is carried from 150 to 250 km/h is the trim, not the 7°.** On the 68 holds the trim would stand at
    −0.6° to +0.3°. Carried to another speed it is wrong by at most the difference of two such numbers, and is
    relearnt at rest in the same 5 s.
  - **No bound of its own** (D7-1 stands, and the user's *"a fixed limit like this will sometimes be
    appropriate and sometimes cause unwanted behaviour"*). The trim is a slow copy of a bounded input less a
    bounded function, so it cannot leave ±27.1°.
  - **The gate does not change.** It still opens in the middle of a speed change when the nose is still and the
    ball centred, and the trim then takes what the collective adds at that moment (0.3° to 1.2°). Not learning
    while the speed plan moves was replayed and is worse (card 5: 73 s with the difference over 1° against
    59 s; card 6: 88 s against 76 s), because the nose is then off during the change.
  - **`beta_rest_tau_s` stays 5 s.** Replayed at 3 s, 5 s and 10 s: card 5 reads 56 s, 59 s and 66 s over 1°, card 6
    66 s, 76 s and 79 s; a small gain at 3 s, not taken blind. It is already on the in-flight list (3 to 10 s).
  - **Not built: a trim that fades as the speed leaves where it was learnt.** Replayed with the trim shrinking
    over 25, 50 and 100 km/h of planned speed change: card 5 reads 75 s, 69 s and 62 s over 1° against 59 s
    carried; nothing gains. It would matter only for a trim of several degrees, which D8-3 keeps from arising
    at a take, and which otherwise means the function is wrong for the aircraft (bench, below: 2.3°, gone about 10 s after arrival).
  - No new value on the in-flight list: changing `a` or `b` in flight steps the steered heading by the change.

*D8-3. At a take the function gives the sideslip at rest, unless the aircraft is at rest.* (**U87**; this is
what the plan builds unless the user answers otherwise.)

```
at a take, gate of D5-3 true on that step (ball centred, nose still, bank under 5 deg), or no good speed:
    beta_trim = beta - beta_fn          the take measures; the steered heading is the nose's; nothing moves
at a take otherwise:
    beta_trim = 0                       the function alone
either way:  ref_hdg.x = psi + beta - beta_rest (the steered heading);  heading goal = the nose's heading, as today
```

  - Measured, six level takes on five cards: the sideslip at the take was +2.2°, −1.8°, **−12.1°**, **−7.4°**,
    −1.7° and 0.0° away from the function, with the ball up to 0.09 off its centre; hand-flown, the ball is
    usually out. After relearning, every one of them rested within 0.6° of the function. So at a take the
    function is the better reading of where the aircraft rests, and the measured sideslip is mostly how far
    the pedals were out.
  - As built, the take calls the pedals' error "at rest": the nose then goes 8.5° (card 5, take 1) to 12°
    (card 4) off the heading as the pedals centre the ball, and comes back over 30 to 65 s as the value is
    relearnt.
  - With D8-3 the steered heading starts where it is (no control moves on the take's step), the goal stays the
    nose's heading at the take, and the heading plan flies the difference as a small ordinary change. Bench: a
    take at 150 km/h with −5° of sideslip is inside 1° of the take's heading for good after 11.8 s (44.2 s as
    built), with 15.2° of bank on the way (4.1° as built); with +5.4° at 200 km/h, 6.0 s and 5.9° of bank
    (19.1 s and 2.0°); with −1.9° at 250 km/h, never outside 1° and 3.9° of bank (15.6 s and 1.0°).
  - Below 150 km/h with the ball out the function is the held 7.08° and may be several degrees wrong; the plan
    then flies a change that is off by that much and the trim learns the rest, no worse than today.
  - A take into a held bank (5° or more) starts the trim at 0; nothing reads the heading plan there, and the
    trim is learnt at the first rest.

*D8-4. The trace, the replay tool, the toy.* New trace field `ol_beta_trim` (deg; `ol_beta_rest` stays the
sum). The replay tool prints, per speed change and per roll-out, the nose's largest distance from the heading
reference once the reference is at rest and the bank under 5°, and how long it is outside 1°; and per hold the
trim. The toy's pedal-moved nose takes an optional sideslip at rest that follows its speed (`yaw.rest_of`) and
an optional sideslip at the start with the pedals out to match (`yaw.beta0`); both off by default, so no
existing case moves because of the toy. Four new profile values (`one_law`): `beta_rest_a` 256 000,
`beta_rest_b` −4.3, `beta_rest_v_lo_kmh` 150, `beta_rest_v_hi_kmh` 320. Outside body-layer, so ordinary
profile values; they would want the tuning mechanism (root `CLAUDE.md`). No new value crosses the process
boundary.

```mermaid
flowchart LR
    V["indicated airspeed<br/>(inside 150 to 320 km/h)"] --> F["function<br/>256 000 / V² − 4.3°"]
    B["measured sideslip<br/>(inside ±20°)"] --> G{"gate of D5-3:<br/>ball centred, nose still,<br/>plan at rest, bank under 5°"}
    F --> G
    G -->|"open: follow (sideslip − function), 5 s"| T["trim"]
    G -->|"shut: hold"| T
    F --> S(("+"))
    T --> S
    S --> R["sideslip at rest"]
    B --> H["steered heading =<br/>nose + sideslip − sideslip at rest"]
    R --> H
```

  - *Superseded 2026-12-06 (amendment 8): in 1.17 (3) D7-1, "`beta_rest -> beta` with 5 s" and "at a take:
    `beta_rest = beta`"; in 1.14 (3) D4-2, "`beta_rest` is the sideslip this aircraft rests at" as one learnt
    number, and "a take changes nothing" for a take with the ball out; in Co-moving Fields, amendment 7's three
    `beta_rest` rows; in Risks (amendment 7), "A table of the sideslip at rest by speed would start the value
    right; it is not built now" (no table; a function).*

**(4) What the flown traces say the rule would have held** (replay; the sideslip at rest held, less the
sideslip, which is the nose's distance from the goal with the steered heading on its reference; level, heading
plan at rest):

| Flown | As flown: largest, outside 1° for | The rule: largest, outside 1° for |
|---|---|---|
| Card 6 row 1, after the roll-out | 8.6°, 28 s | 1.3°, 5 s |
| Card 6 row 4, after the roll-out | 8.1°, 31 s | 1.0°, 0 s |
| Card 5, 250 → 150 km/h, three times, from 10 s before arrival | 6.1° to 6.9°, 28 to 33 s | 1.0° to 1.9°, 0 to 18 s |
| Card 5, 150 → 250 km/h, twice, the whole change | 5.2°, 32 to 34 s | 1.0° to 1.4°, 8 to 9 s |
| Card 5, 150 → 200 km/h; 200 → 250 km/h | 5.1°, 30 s; 1.3°, 17 s | 1.1°, 5 s; 0.5°, 0 s |
| Whole cards 4 / 5 / 6, seconds over 2° | 495 / 178 / 129 s | 71 / 14 / 15 s |
| Whole cards 2 / 3 (200 and 250 km/h only), seconds over 2° | 11 / 19 s | 7 / 15 s |

  - The replay keeps the takes as flown, so card 4's 71 s is its take (−12.1°); D8-3 is the bench's.
  - What is left after the function is the sideslip's own movement at the end of a change or a roll-out (it
    reads 1° to 1.7° above its rest for about 5 s on arriving at 150 km/h, the ball 0.02 off its centre) and
    the collective's part of (2).

Bench (`bench/rest_sideslip_speed.lua` on `bench/candidate-amendment8.diff`; the toy's pedal-moved nose resting
where the function says, unless stated):

| On the toy | As built: nose off most, outside 1° until | D8: nose off most, outside 1° until |
|---|---|---|
| 150 → 250 km/h, heading held | 3.62°, 38.3 s | 0.74°, never |
| 250 → 150 km/h, heading held | 4.21°, 55.7 s | 1.13°, a moment at arrival |
| 200 → 250, 150 → 200, 250 → 200 km/h | 1.09° to 3.62°, 19.0 to 27.7 s | 0.51° to 0.73°, never |
| 90° right with 150 → 250 km/h (card 6 row 4 in kind) | 6.51°, 30.9 s after the plan stops | 0.78°, never |
| 90° left with 150 → 250 km/h | 7.09°, 21.7 s after | 1.64°, 6.6 s after |
| Holds at 150, 200, 250 km/h; a 30° turn at 150 and at 250 km/h | 0.00°; 0.35°, 0.28° | the same |
| True rest 1.3 × the function: 250 → 150; 150 → 250 km/h | | 2.34°, gone about 10 s after arrival; 1.66° |
| True rest 0.7 × the function, or the function ± 1.5° | | 0.34° to 1.13° |
| A take at rest on an aircraft resting 1.5° off the function | | 0.00° (the take measures) |

  - The existing one-law bench cases were **not** run on the candidate in this pass (it would have meant
    changing law files in the tree, which this pass does not do). The build runs them first. Expected to move:
    the cases that write `st.beta_rest` directly (they must write the trim), and
    `test_a_take_starts_the_sideslip_at_rest_at_the_sideslip`, which holds only for a take at rest under D8-3.

**(5) Wind (calm-air cards only; unverified)**

  - The function reads indicated airspeed and gives a sideslip against the air. If the exported sideslip is
    against the air, as its calm-air match to the ground track within 0° to 3° suggests but does not show, wind
    changes nothing: the aircraft rests at the same sideslip at the same airspeed, and the steered heading
    stays the direction of flight through the air (U77: *"with cross wind the actual velocity vector may not
    have the same heading"*).
  - If it turns out to be against the ground, the trim learns the drift on top of the function, as D7-1's risk
    already says, and the nose still ends on the heading. But the drift angle falls as the speed rises (a
    10 m/s crosswind is 13.9° at 150 km/h and 8.3° at 250 km/h), so a speed change would again leave the nose
    that difference off until the trim is relearnt, and a drift past the input's ±20° would be cut. The
    function cannot know the wind. Cards stay in calm air until Stage 0's wind leg is flown.

**(6) Tests** (section 6; the toy, sanity only)

- **(at)** the function by itself: 7.08°, 2.10° and −0.20° at 150, 200 and 250 km/h; 7.08° at any speed under
  150 km/h and −1.80° at any over 320 km/h; for a speed of 0, negative, or 10⁹ km/h it stays inside −1.80° to
  +7.08°; a missing, NaN or infinite speed gives no value, the last value is held, the trim does not move, and
  the sum does not step when the speed comes back.
- **(au)** a speed change with the heading held, on a toy whose sideslip at rest follows the function:
  150 → 250, 250 → 150, 200 → 250, 150 → 200 and 250 → 200 km/h, the nose never more than 2° off the heading
  and inside 1° from 10 s after arrival; a 90° turn each way together with 150 → 250 km/h, the nose at most 2°
  past and inside 1° from 10 s after the plan stops. The counterfactual, in the same test: with `beta_rest_a`
  and `beta_rest_b` at 0 the nose is more than 3° off after the speed changes from 150 km/h and more than 5°
  past after the turn. Bench: 0.51° to 1.13° and 0.78° to 1.64°; 3.6° to 4.2° and 6.5° to 7.1° without.
- **(av)** the trim: on a toy resting at 1.3 × and 0.7 × the function and at the function ± 1.5°, a hold ends
  with the nose within 0.5° of the heading and the trim at the difference; after 250 → 150 and 150 → 250 km/h
  the nose is at most 3° off and inside 1° from 15 s after arrival; the trim does not move while the gate is
  shut (nose over 0.3 °/s, ball off its centre, plan moving, bank 5° or more); `ol_beta_rest` equals the
  function plus `ol_beta_trim` on every step. Bench: 2.34° and about 10 s at worst.
- **(aw)** the take: with the ball centred and the nose still the take measures (trim = sideslip − function),
  the heading reference is the nose's heading and no control moves, also on a toy resting 1.5° off the
  function; with −5° of sideslip at 150 km/h and +5.4° at 200 km/h (the ball out) the trim starts at 0, the
  reference starts at the steered heading, the take's step moves no control, the nose is inside 1° of the
  take's heading for good within 15 s and the bank stays under 20°; the counterfactual with the take measuring
  is outside 1° past 40 s at 150 km/h. A take into a 20° bank holds the bank as before. Bench: 11.8 s and
  15.2°; 6.0 s and 5.9°; 44.2 s.
- With `beta_rest_a` and `beta_rest_b` at 0 and a take at rest, the law writes, step for step, what it wrote
  before (the function is then zero and the trim is the whole value).
- (ap), (aq), (ah), (aa) and the take cases are run again; a case that moves comes back with its numbers,
  untuned.

**(7) The next card (card 7), and its go.** Calm, over the sea, 500 m, SAU off, bank limit 30°, each goal held
60 s. The main loop flies rows 1 to 6; in row 7 the user flies the state by hand and the main loop takes.

| # | What | Why |
|---|---|---|
| 1 | Take at 150 km/h, heading 100 (main loop's), hold 60 s | the trim at a take and in a hold |
| 2 | Card 6 row 1 again: "altitude 700", "speed 250", "heading 190", 2 s apart; hold 60 s | D8-1: the turn that ends during a speed-up |
| 3 | Back to 500 m, 150 km/h, heading 100, together; hold 60 s | the same on the way down and slower |
| 4 | Card 6 row 4 again: 90° right, climb to 800 m and 250 km/h, all at once; hold 60 s | D8-1 at full collective |
| 5 | 500 m, 250 km/h, heading 100, hold; then **250 → 150 km/h with the heading held**; hold 60 s | U86's condition: the heading first settles close to the goal |
| 6 | 150 km/h: 90° left, hold 45 s; 90° right back, hold 45 s | card 5's 4.4° past: read (not this amendment's cause) |
| 7 | **User flies level at 150 km/h, says so; take; hold 60 s; hand back** | D8-3, U87; the ball and the sideslip at the take are read |

**Go.** Rows 2 and 4: after the roll-out the nose at most 2° past the goal and inside 1° from 10 s after it
(1.15 (6), unchanged; card 6 read 8.5° and 9.6°, inside 1° after 30 to 40 s). Rows 3 and 5: from arrival at
150 km/h the nose never more than 2° off the heading and inside 1° from 10 s after arrival (card 5 read 6.2°
and about 28 s); this is U86's *"first stabilizes close to the goal"* as a number. Through every speed change
with the heading held, the nose at most 2° off. Row 7 with D8-3: no control jumps at the take, the nose inside
2° of the take's heading from 15 s after it, speed and height held as Stage 1's go has them. Height and speed
in rows 2 to 4: read against Stage 3's go as card 6 did (2.2 m to 3.3 m past, the nose to −10.6°; small, not
this amendment's). **Read, no go:** row 6's turn; `ol_beta_trim` in every hold (expected inside ±0.6°); the
sideslip against the function in the middle of each speed change, with the collective (the second term, if
any); the largest bank in the first 15 s after the take in row 7.

**1.19 Amendment 9 (2026-12-06): Stage 4, ground ahead and radar altitude following as inputs**

Architect pass on `feature/bl-b154-one-law` at `018961ca`. Design only. Numbers are marked **measured** (a
flown trace or card), **bench** (`bench/ground_line.py`, a plan-level model: the one law's generator, clock and
floor functions ported, an aircraft that is a point whose lift moves at the collective's pace, loses 0.5 m/s²
per m/s of vertical speed and tops out at 8 m/s of climb at 200 km/h and below and 6.2 m/s at 250 km/h),
**world model** (the SRTM grid in the world-model store, 500 m samples: external data, not DCS's own ground),
**existing** (already in `flight_profile.lua` or body-layer's tuning) or **first cut**. The bench sizes things:
how early, how low, how fast. It does not show how the aircraft handles.

**(1) What reading the code, the logs and the memory turned up (steps 2, 3, 3a)**

- **Where today's terrain comes from: DCS itself, not the world model.** Body-layer composes a grid ahead of the
  nose each poll (`belief/terrain_ahead.py`: 1000 m long, rows every 200 m, columns at 0 and ±200 m, plus the
  point beneath; all four are the user's numbers, tunable in `tuning.toml`). The Hook answers each point with
  `land.getHeight`. The newest answered grid rides the `flight_lease` to `flight_control.lua`
  (`parse_terrain_relay`, at most 32 points, finite and bounded), which projects it every law step against the
  present position into `measured.terrain` = `{distance along the nose, ground height, offset to the side}` and
  drops it after 5 s. The one law is handed the same `measured`. So the source is DCS-authoritative, already on
  the wire, and already re-projected each step (age shortens the reach, it does not bend the geometry). All of
  it is reused as it is. No investigator pass was needed: nothing here depends on an unverified DCS fact.
- **The one law reads none of it.** `flight_law_one.lua`: `tf_mode = "follow"`, `terrain_binding = false`,
  `terrain_return = false` at the take and never written again; the only ground input is `M.floor_need(h, w)`
  (follow-behind row 5 of 1.15).
- **Today's law makes three things of the grid**, each a rate: `law_terrain_rise_rate` (the ground's mean rise
  over the next 4 s on the track, rises only, added to the climb reference); `law_terrain_w_floor` (the climb
  rate that clears each point by the floor, `(T + c − height) / max(d/V − 2 s, 1 s)`, behind a two-part
  trigger); `law_terrain_follow` (the 10 % hold, with a frozen ground height and a shift of the reference when
  the measurement frame changes).
- **Existing numbers, by grep of `flight_profile.lua`, `flight_control.lua` and `body-layer/config/defaults.toml`
  for every `terrain_`, `floor_`, `protective_`, `speed_give_` and `ground` name.** Reused unchanged:
  `terrain_lead_s` 2.0 s, `terrain_tau_min_s` 1.0 s, `terrain_min_speed_mps` 3 m/s, `terrain_max_age_s` 5 s,
  `terrain_follow_half_width_m` 100 m, `terrain_follow_deadband_frac` 0.10, `terrain_follow_release_frac` 0.3,
  `terrain_follow_settle_mps` 1.0 m/s, `floor_relief_deadband_frac` 0.10, `floor_dip_tolerance_frac` 0.05,
  `protective_accel_cap_mps2` 5 m/s², `protective_w_cap_mps` 12 m/s, `speed_give_max_delta_kmh` 50 km/h,
  `speed_give_floor_kmh` 100 km/h (*Superseded 2026-12-07 (U90, U91)*: the one law reads neither; it has its own
  `one_law.speed_give_floor_kmh` 100 km/h, below (*Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h~~; *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*: the one law's bound is `one_law.best_climb_kmh` 135 km/h and `one_law.speed_give_floor_kmh` is gone), and no delta cap; today's law keeps both), `limits.floor_agl_m` 50 m, and body-layer's `TERRAIN_LOOKAHEAD_M` 1000 m,
  `TERRAIN_STEP_M` 200 m, `TERRAIN_HALF_WIDTH_M` 200 m. **Not used by the one law:**
  `terrain_follow_window_s` 4.0 s (bench: reading the line's rate 1 s or 2 s ahead gives 91 m lowest on the
  30 m rise, 4 s gives 89 m) and `terrain_ease_down_mps` 10 m/s (the plan's own 8 m/s bounds the way down).
  Three new numbers govern nothing an existing one does; they are in (3).
- **Memory (all roles searched).** "Relay facts, not control quantities, across latency" (architect): kept, the
  points stay world-frame facts. "A deadband on a trigger is not a deadband on the loop" (architect): every
  reader of the height signal is listed in Co-moving Fields, and the routine band is checked against the
  protective line in (2). "A routine tolerance riding onto a protective never" (plan-aligner): the floor line's
  10 % is asked as U89, not assumed. "Mutually exclusive routine and protective flags" (plan-aligner, the cause A
  shape): here the two never share a formula; (3) states it in one place.
- **The recorded terrain profiles do not exist** (**measured**). Stage 4's row says "the recorded terrain
  profiles are replayed". Every flight trace in `docs/acceptance/logs-2026-11-24` to `logs-2026-12-01` was read:
  only s14a, s14b, s14c and s15a carry a height above ground, and their ground has 7 m, 3 m, 6 m and 7 m of
  relief over 3.7 km to 14.9 km. The sortie that passed the slope rows (2026-12-01 evening) left no trace on
  disk. (5) says what replaces the replay.
- **Sizing, from numbers on file, not reasoned.** Climb the collective gives: 8.0 m/s at 200 km/h, 6.2 m/s at
  250 km/h (**measured**, card 3). So the steepest ground he can follow by lift alone is 14 % at 200 km/h and
  9 % at 250 km/h, and 19 % at 150 km/h if the 8 m/s holds there. The ground on card 8's legs has stretches of
  15 % (south) and 30 % (south-east and east) over 500 m (**world model**; DCS's own ground is sharper). So
  speed for ground is not an extra: without it the mountain legs cannot be flown at all.

**(2) Three places where the law as built and this stage meet badly, found on the bench**

- **Speed is not lent for height by the sharing.** 1.4 says a held speed lends up to 10 % when lift is short,
  and section 4 says "the nose target comes up" for a hill. `M.share_lift` scales a wanted acceleration toward
  zero and no further; a held speed has no wanted acceleration to give. So with the collective at its top the
  one law has nothing more to answer rising ground with. Bench, 15 % flank at 250 km/h, "altitude 50": into the
  ground. D9-6 is the answer, and it is the user's own rule of 2026-11-28. *Decision REVISED 2026-12-07
  (amendment 10, 1.20 D10-3): card 8b showed the sharing taking the deceleration D9-6 asks for (share 1.0 from
  t 318 s); D9-6 with D10-3 is the answer.*
- **The height clock can stop for good once the goal moves and the floor's need holds the aircraft up.** D6-2's
  clock takes "ahead" from the sign of the plan's own rate. A plan stopped while sinking keeps that sign with
  the clock at zero. If the floor's need then holds the aircraft above it, the aircraft never comes within 5 m
  and the plan never runs, while the ground rises past it. Bench, the world model's ground on heading 105,
  "altitude 50", 150 km/h: more than 10 % low for 135 s, 16 m lowest, the need bound for 376 s. It could not
  happen over the sea at 500 m, where cards 1 to 7 flew. The same shape as 1.16's finding ("a clock must read
  the value its plan moves"), one level further: **a clock must not wait on a plan that has to turn round.**
  D9-7.
- **At "altitude 50" the routine band and the protective line are the same height.** The 10 % rule lets the
  height drift to 45 m; the floor line ahead (10 % under the floor, U38) is 45 m. Tried on the bench: keeping
  the hold band 2.5 m off the floor line made rolling ±4 m ground switch between hold and follow 21 times in
  8 km and changed nothing on real ground. **Not built.** The two numbers stay the user's, the floor's need
  takes over inside the last metres as designed, and card 8 reads how often it binds at "altitude 50".

**(3) The design: seven decisions**

*One sentence each, then the form. The functions are pure; none stores anything except where the Co-moving
Fields table says so.*

**D9-1 Ahead is along the direction of flight.** Each point of `measured.terrain` is turned by the angle between
the nose and the steered heading (`psi_s − psi`, the sideslip the law already carries): `d' = d·cos + s·sin`,
`s' = s·cos − d·sin`. A point counts for the routine line when `|s'| ≤ terrain_follow_half_width_m` (100 m,
**existing**) and `d' > 0`; the floor line reads every point with `d' > 0`, the grid's whole width (as today).
The grid itself stays laid along the nose by body-layer: at 7° of sideslip its ±200 m covers the track out to
1000 m. *In a turn the track bends away from a straight grid: at 30° of bank and 200 km/h it leaves the ±200 m
after about 470 m. Not changed here; Risks.*
*As built 2026-12-07 (implementation record, Deviations 1; Reviewer agreed): the angle is the measured
sideslip, not `psi_s − psi`. In the code `psi_s − psi` is the sideslip less the sideslip at rest, about 0 at rest,
so it would not turn the 7° at 150 km/h this item exists for. Calm air only: a following wind would need the
ground track.*

**D9-2 The ground line.** `M.ground_line(points, g0, v, shift, cfg)`, with `g0` the ground under him
(`asl − radar height`, this step), `v` the ground speed along the track, `points` the track's points:

```
E(shift) = max( ground under the track at v·shift,
                max over points with tau_i > 0 of  T_i − v_rise × max(tau_i − terrain_lead_s, 0) )
tau_i  = d_i / v − shift
v_rise = ground_rise_share × routine_climb_rate_mps        (0.5 × 8 = 4 m/s, first cut)
```

It is the lowest ground height from which a climb at `v_rise`, begun now, is over each point 2 s before he gets
there. On flat ground it is the ground under him. A hill enters it when the hill is `height / 4 m/s` seconds
away or enters the grid, whichever is later; on ground steeper than `v_rise / v` the far point binds and the line
runs ahead of the ground. It falls only when the ground under him falls and nothing ahead holds it up, so he
never descends toward a crest. It is the geometry of `law_terrain_w_floor` (`(T + c − height) / (d/V − lead)`)
solved for the height instead of the rate, which is what lets one function serve the rise and the fall. With no
usable grid it is `g0` alone: plain radar-altitude following.

**D9-3 The 10 % rule, on the line.** With a height above ground set (`alt_goal_ref == "agl"`), `band =
terrain_follow_deadband_frac × alt_goal_m` (10 %, **existing**):

- *hold*: the ground height `D` is frozen. He stays in hold while `|E(0) − D| ≤ band`. Because `E` already
  contains the rise ahead, this one test is "the height above ground has drifted past 10 %" and "a rise ahead
  would take it there" together.
- *follow*: `D = E(0)` each step. He returns to hold when the plan has arrived and the ground is quiet:
  `|goal − plan| ≤ terrain_follow_release_frac × band`, the plan's rate and the line's rate both under
  `terrain_follow_settle_mps`, and `E` 1 s ahead within the release band of `E(0)`. Then `D` freezes at `E(0)`,
  so the goal does not move at the change.
- Leaving hold moves the goal by up to the band at once. It is a goal of the S-curve, so nothing steps
  (*"A goal changes; the S-curve does the rest"*). A new height command leaves hold (shared `law_apply_goal`,
  unchanged). A bound floor need leaves hold (V17). A barometric goal, a band of 0, or no ground line: always
  follow.

**D9-4 The height plan flies sea-level height when there is a ground line.** With an AGL goal, a valid
sea-level height and a valid radar height, `ref_h` is kept in sea-level height (the existing frame
re-expression does the change, once, at the first step that has both) and:

```
goal      = D + alt_goal_m
goal_rate = clamp( (E(ground_rate_ahead_s) − E(0)) / ground_rate_ahead_s, −sink, +climb )   in follow, 0 in hold
            a fall is read no further than 1 s ahead, whatever ground_rate_ahead_s is: he does not start down before a crest
row       = the height row with v_hi − max(goal_rate, 0) and v_lo − min(goal_rate, 0)
ref_h     = advance_reference(ref_h, goal − ref_h.x, goal_rate, row, dt, pace × wait.h, k_end)
```

`ground_rate_ahead_s` 1.0 s (**first cut**; bench, the 30 m rise: 91 m lowest at 1 s and at 2 s, 89 m at 4 s, 84 m with the rate not read ahead). The
narrowed row keeps the plan's own rate plus the ground's inside the 8 m/s both ways; `advance_reference` is not
changed. *Superseded 2026-12-07 (amendment 10, 1.20 D10-1), upward only: the upper bound of the row and of
`goal_rate` is the climb the ground needs, between 8 m/s and 12 m/s; the sink side keeps 8 m/s.* The corrections close on sea-level height, which is smooth where the radar height steps (a cliff edge
is an 80 m step in the radar height and a moved goal here; bench, an 80 m cliff: the goal moves once and the
plan sinks at its own 8 m/s). What
the pilot commanded keeps its own frame: `height_goal_frame` and `height_meas` stay the AGL goal and the radar
height, so the held-height slack (10 % of the *set height above ground*) and `in_band_altitude` read what they
read today. A barometric goal is flown as today with one bound: `goal = max(goal, E_floor + floor)` (V2), where
`E_floor` is the same function over the grid's whole width with `v_rise` = the full 8 m/s.
**Non-finite or missing:** a point with a non-finite `d`, `T` or offset makes the grid missing for that step; a
missing or non-finite sea-level height, radar height or ground speed, or a speed under `terrain_min_speed_mps`,
gives no ground line and the plan flies the AGL frame against the radar height as built. Never a stand-in value.
D6-2's clock and D6-3's lift look-ahead act on this plan unchanged, with D9-7.

**D9-5 The floor's need looks ahead.** `a_need = min( protective_accel_cap_mps2, max( need_now, need_ahead ) )`:

```
need_now   = M.floor_need(h, w, floor line)                       as built (1.14): w² / (2 × height left), when sinking
need_ahead = max over every point ahead of  2 × (T_i + floor × (1 − floor_relief_deadband_frac) − asl − w × tau_i) / tau_i²
tau_i      = max( d_i / v − ground_need_lag_s × engine_factor, terrain_tau_min_s )
```

`need_ahead` is the upward acceleration which, held from now, puts him on the floor line over the point when he
gets there (*"the climb rate that clears each point ahead, as an upward acceleration toward it"*, section 3).
It is zero while his present height and climb already carry him over, so flat ground and a climb the plan is
already flying ask nothing: **a need is real or it is zero**, and it never reads the goal or the plan. It then
enters exactly where the floor's need enters today (`a_lo = M.floor_bound(a_need)`, `a_u* = max(a_u*, a_lo)`,
slack 0 for height and 1 for the rest while it binds). No need is asked while he is climbing faster than
`protective_w_cap_mps` (12 m/s, **existing**). `terrain_binding` is "the need ahead is the larger and binds";
`floor_binding` keeps its meaning.

*How it meets the collective's pace and the engine factor (U69, U70).* The need is an input; the collective
answers it at 0.4 /s at most, and more slowly through the rotor RPM line with the engines spooled down. Nothing
is exempted. What changes is **when it is asked**: `ground_need_lag_s` 0.6 s (**first cut**: half the 1.25 s a
raise of 0.5 takes, the mean lateness of the lift) is taken off each point's time, times the engine factor (1
to 2), so with the engines at 83.5 % and below the same hill is asked for 0.6 s earlier still. This is
follow-behind row 6 turned round for ground: the engine factor is read now, and its cost is paid ahead. Bench,
a 60 m ridge at 250 km/h and "altitude 50": 47 m lowest; with the raise at half pace, 41 m. A 150 m ridge:
41 m, and 40 m at half pace. With 2000 m of look-ahead: 48 m (U92).

*Routine and protective never share a formula* (the cause A shape, stated once): the routine side is D9-2 to
D9-4, read from the track only, and changes a goal. The protective side is D9-5, read from the whole grid and
his real height, and changes the bound on the wanted climb. The only place they meet is `max(a_u*, a_lo)`.

**D9-6 The speed the ground allows.** `M.speed_allowed(points, asl, v, clearance, cfg)`:

**Corrected 2026-12-07 (card 9's finding; `debug-card9-climb-slows.md`; in force, export `2026-12-07e`).** The
set-height line's clearance is the set height less 10 %, **but never more than the height he has over the ground
under him**:

```
v_allowed(set height) uses  clearance = min( set height less 10 %,  asl − ground under him )
v_allowed(floor)      unchanged:  clearance = floor in force less 10 %
```

So while he is under the set height, `T_i + clearance − asl` is `T_i − ground under him`: the ground's own rise,
and nothing of the goal. Over flat ground it is 0 and there is no bound, whatever the goal. At or above the set
height the line is the one below, unchanged. *Superseded 2026-12-07 (card 9)*: ~~`v_allowed(set height less 10 %)`
with the set height itself as the clearance~~, which read a goal above him as ground to climb ("altitude 900" from
300 m over the sea at 250 km/h: `ol_v_allow` 1.07 m/s, the speed goal flown 100 km/h for 60 s). The formula block
below is kept as written; its first argument of the inner `min` is the superseded one.

**As answered a third time (2026-12-08, amendment 12a, 1.22 (8) D12-9; in force):**

```
speed goal flown = min( speed goal,
                        max( min( v_allowed(set height), v_allowed(floor less 10 %) ),
                             best_climb_kmh ) )               best_climb_kmh = 135 km/h  (was speed_give_floor_kmh, 100)
```

`gamma` and `v_allowed` are unchanged, and so is the set height's clearance (the card 9 correction above). The
one lower bound is `one_law.best_climb_kmh`, the value D12-10 and D12-11 also read (1.22 (8) D12-8). A speed goal
at or under 135 km/h is not slowed for ground; one under it may be lifted toward it (D12-10). *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*: the
block that follows, with its 100 km/h, and the sentence *"100 km/h is `min_take_ias_kmh` ... never under the
take speed"* (the bound is now 35 km/h above the take speed).

**As answered (U90 and U91, answered again 2026-12-07; the bound below is 100 km/h, *Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h~~, kept in the text for the record; written in 2026-12-07 by the main loop from the user's answer, in force):**

```
gamma     = max over points ahead of  (T_i + clearance − asl) / max( d_i − v × lag, v × terrain_tau_min_s )
v_allowed = routine_climb_rate_mps / gamma          (no bound when gamma ≤ 0)
speed goal flown = min( speed goal,
                        max( min( v_allowed(set height less 10 %), v_allowed(floor less 10 %) ),
                             speed_give_floor_kmh ) )          speed_give_floor_kmh = 100 km/h  (was 140)
```

One lower bound for both: the speed goal flown comes down no further than 100 km/h (*"OK to slow down to 100 km/h for
terrain clearance. Below that lift is increasingly used to maintain altitude and climb rate decreases."*, 2026-12-07;
*Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h, the best-climb speed the user found (*"I found data that 140 km/h is max climb speed. OK to slow to that temporarily when necessary."*, 2026-12-06)~~). 100 km/h is `min_take_ias_kmh`, the lowest speed goal the one law flies, so a speed goal flown is never under the take speed. A speed
goal already at or under 100 km/h is not slowed for ground (the outer `min` returns it). There is no delta cap:
`speed_give_max_delta_kmh` is gone. The set-height line uses the track points, the floor line all points, as
before; with a barometric goal only the floor's line applies. The bench numbers below that name 50 km/h or 100 km/h
are re-run with 100 km/h in the build (first with 140 km/h; the 100 km/h re-run of 2026-12-07 is the second table of (5)). *Superseded 2026-12-07 (U90, U91): the formula and the two bounds that
follow.*

```
gamma     = max over points ahead of  (T_i + clearance − asl) / max( d_i − v × lag, v × terrain_tau_min_s )
v_allowed = routine_climb_rate_mps / gamma          (no bound when gamma ≤ 0)
speed goal flown = min( speed goal,
                        max( v_allowed(set height less 10 %), speed goal − speed_give_max_delta_kmh, speed_give_floor_kmh ),
                        max( v_allowed(floor less 10 %),                                             speed_give_floor_kmh ) )
```

`gamma` is the steepest line from where he is to the line over a point ahead; `v_allowed` is the speed at which
the plan's own climb rate follows it. It enters where the 280 km/h cap enters, as a bound on the speed goal
flown, so the speed S-curve does the slowing and the return, at the one law's own 0.8 m/s² (*Superseded 2026-12-07 (amendment 10, 1.20 D10-2), for the slowing only: its pace is 0.8 to 1.5 m/s² by how far the speed flown is above the speed allowed; the return keeps 0.8 m/s²*). Slowing is also what
lends speed for height: 0.8 m/s² at 250 km/h is worth 5.7 m/s of climb while it lasts. It is a function of the
geometry only, so it cannot hunt against the climb it causes. *Superseded 2026-12-07 (U90, U91)*, from here to the end of the
paragraph's bounds: the first bound is the user's *"typically not
exceed 50 km/h"*, for the set height (track points). The second, for the floor (all points), goes as far as
100 km/h (U91): bench, 15 % flank at 250 km/h and "altitude 50": 26 m lowest and 66 s under the floor line
with the give capped at 50 km/h, 47 m and 0.5 s without the cap; a 25 % flank with the cap ends in the ground.
With a barometric goal only the floor's bound applies. *"A goal is not terrain"* is kept: nothing here reads a
goal as ground; real ground bounds a goal, as 280 km/h does.

**D9-7 A plan whose own rate points away from its goal does not wait.** In `step_references`, for height:
`wait.h = 1` whenever `ref_h.v × (goal − ref_h.x) < 0`; otherwise D6-2 as built. One line. A reversed command
already flies this way in effect (card 6 row 2), and a plan moving toward its goal is untouched, so cards 3 to
7's height changes are unchanged; test (bc) pins that on the existing bench. Speed and heading clocks are not
changed here: neither has a moving goal with a protective need behind it.

**New values** (`flight_profile.lua`, `one_law` block; aircraft-layer has no tuning loader, so they are declared
there with a range and would want the X-T26 mechanism): `ground_rise_share` 0.5 (0.25 to 1.0);
`ground_rate_ahead_s` 1.0 s (0.5 to 4); `ground_need_lag_s` 0.6 s (0 to 2). Each is settable through the debug
API's in-flight list, and each has an off value: share 1.0 is the latest climb the plan can fly; rate-ahead at
its floor is the bench's "rate not read ahead" within 1 m; lag 0 asks at the point's own time. *Measured
2026-12-07 in the build: not so for the rate ahead. At its floor, 0.5 s, the bench reads 91.3 m on the 30 m rise,
the same as 1 s; "not read ahead" (84 m) is the line's rate not read at all, which no value of this one gives.*
`one_law.ground_ahead` (true; false = the law as built, floor under him only, bit for bit) is the stage's
switch. **As answered a third time (2026-12-08, amendment 12a, 1.22 (8) D12-8):** `one_law.best_climb_kmh` 135 km/h takes the place of `one_law.speed_give_floor_kmh`, which leaves the one law's block (today's law keeps its own top-level `speed_give_floor_kmh` 100 km/h). *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*, from here to the end of the paragraph: **As answered (U90, U91, answered again 2026-12-07):** `one_law.speed_give_floor_kmh` 100 km/h (the user's answer, *Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h, the best-climb speed~~; range 100 to 280 km/h, 280 = `limits.max_ias_kmh` never slows, the build's off value for test
(bb)'s counterfactual), D9-6's one lower bound, the one law's own copy so today's law keeps its
100 km/h; there is no `one_law.speed_give_max_delta_kmh`.

**(4) What changes against today's terrain code, and why (do not reinvent the wheel)**

| Today | One law | Why |
|---|---|---|
| The grid, the Hook's heights, the relay, `parse_terrain_relay`, the projection, the 5 s age | **shared, unchanged** | they are facts and plumbing; both laws need the same |
| Every terrain and floor number of (1) | **shared, unchanged** | the user's numbers and flown first cuts |
| `law_terrain_rise_rate`: the mean rise over 4 s, as a rate added to the climb reference, rises only | **not called.** D9-2 and D9-4 | a rate added to a reference is today's law's shape; the one law's plan wants a goal and the goal's rate, both ways |
| `law_terrain_w_floor` behind the two-part trigger (V15) | **not called.** D9-5 | the same geometry as an acceleration that is zero until real, so there is no trigger and no edge |
| `law_terrain_follow`: hold, the frozen ground height, the shift of the reference at the frame change | **not called.** D9-3; `tf_mode` and `ground_ref_asl` keep their names and meaning | the plan flies sea-level height in both modes, so there is no frame change to make bumpless |
| The ease-down after a terrain climb (V23, `terrain_return`) | **gone**; `terrain_return` stays false | the plan's sink bound is 8 m/s |
| Speed gives only while protection binds, by a gain on the shortfall | D9-6, a function of the geometry | no shortfall gain to tune; nothing switches on |

**Decision REVISED (section 5, "Shared, by reference, not copied").** It listed the three helpers as shared.
They are not called by the one law; the relay, the projection and the numbers are. The original sentence stays
in place with a pointer here. Section 2's "the hold-or-follow mode stays a small state machine inside the
terrain helper" stands in meaning (two states, it changes a goal and never a control) and moves into
`flight_law_one.lua`.

**(5) Proof without flying**

*The toy plant gets ground under it* (`tests/one_law_toy.lua`): a ground profile by distance, the radar height
as sea-level height less the ground, and a `measured.terrain` built the way `run_active_frame` builds it, from
a grid laid every 1 s along the nose at the position 1.5 s earlier. Off by default: the existing cases are
unchanged. New tests, real Lua on the toy unless said:

- **(ax)** the functions alone: the ground line on flat ground is the ground under him; a hill enters it at
  `height / v_rise` seconds; it never falls while a point ahead holds it; `need_ahead` is zero on flat ground and
  on a climb that already clears, and at most 5 m/s²; `speed_allowed` has no bound on flat ground; every one of
  them with a non-finite point, speed or height returns "missing", never a number. Sweeping a hill's distance
  from 1000 m to 0 moves each output by no more than a set small amount per metre (no edge).
- **(ay)** the 30 m rise of sortie 14 at "altitude 100", 200 km/h. Counterfactual first, `ground_ahead` off:
  the lowest height above ground must be under 80 m (flown 72 m, bench 75 m), or the toy is not showing the
  fault and the build stops. On: at least 88 m, never over 111 m, the collective rising before the ground under
  him does.
- **(az)** the 10 % rule: rolling ±4 m ground at "altitude 100": hold throughout, no switch, the collective
  still within 0.02; an 80 m cliff down: the goal moves once, nothing steps, the plan's sink at most 8 m/s.
  At "altitude 50": the number of switches and of need bindings is printed, not judged.
- **(ba)** ridges at "altitude 50" and "altitude 100", 150, 200 and 250 km/h, 60 m and 150 m: never more
  than 10 m under the floor line (bench: 39.6 m at the worst, engines spooled, 250 km/h, 150 m ridge), the
  collective never faster than 0.4 /s, the rotor RPM never under 88 %. The same with the raise at half pace
  (engine RPM held at 78.5 %, amendment 2a's case): the need is asked earlier and the lowest height is within
  8 m of the full-pace case (bench: 5.7 m lower on the 60 m ridge, 1.4 m on the 150 m ridge, both at 250 km/h).
- **(bb)** *(Amendment 12a, 2026-12-08, 1.22 (11): every "100 km/h" in this test reads 135 km/h, `best_climb_kmh`; the 20 % flank case reads "reaches 135 km/h exactly and stops there"; the counterfactual value 280 km/h is set with `speed_lift` 0. Re-pinned by name, with the new readings reported.)* steep ground: a 15 % flank at 250 km/h and "altitude 50" with D9-6 off must go under 20 m
  (counterfactual; bench: into the ground); with it on, never under 40 m (bench 47 m), the speed never under 100 km/h (as answered, U90 and U91, *Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h~~; bench
  191.5 km/h, the bound not reached), and 250 km/h back within 60 s of the top (first cut; the bench did not read it). At "altitude 100"
  the speed never under 100 km/h either (bench 191.7 km/h, 89.2 m lowest); a goal of 100 km/h or less is never
  slowed (*Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h~~); on a 20 % flank the speed goal flown reaches 100 km/h exactly and stops there. *Superseded 2026-12-07 (U90, U91)*: ~~the speed never under 100 km/h; at "altitude 100" the speed gives at most 50 km/h until
  the floor line asks~~.
- **(bc)** D9-7: every existing height case of (aj) to (ao) and (y) run with the line in: no result moves. A
  plan stopped while sinking under an aircraft held 10 m above it, with the goal then set above both: the plan
  runs within one step.
- **(bd)** the whole one-law bench with `ground_ahead` on over flat ground (the sea): a case that moves comes
  back with its numbers. With it off: the digest of the law as built, bit for bit.
- **(be)** `replay_one_law.py` reads the trace's new ground field and replays a recorded leg through the three
  functions, printing the line, the mode, the need and the speed allowed beside what was flown.

*In place of amendment 2a's replay of recorded profiles, which do not exist:* (i) the toy profiles above, with
the 0.4 /s pace and with the raise at half pace; (ii) `bench/ground_line.py store`, the world model's ground
along card 8's three legs, as a plan-level reading before the card (table below); (iii) card 8's first leg,
recorded with the ground's height in the trace, becomes the recorded profile for test (be) and for every later
change to this stage.

Bench, plan level, lowest and highest height above ground (the full table is the script's output). *Superseded 2026-12-07 (U90, U91)*: this first table is D9-6 as first written (50 km/h delta, 100 km/h floor); the re-run as answered follows it.

| Case | Lowest | Highest | Time more than 10 % low | Slowest |
|---|---|---|---|---|
| 30 m rise, "altitude 100", 200 km/h: no look-ahead / the line | 75 m / 91 m | 100 m / 101 m | 8.0 s / 0 s | 200 km/h |
| Rolling ±4 m, "altitude 100" | 96 m | 104 m | 0 s, no switch | 200 km/h |
| 60 m ridge, "altitude 50": 150 / 200 / 250 km/h | 49 / 44 / 47 m | 84 / 76 / 84 m | 0 / 0.2 / 0 s | no give |
| 60 m ridge, "altitude 50", 250 km/h, the law as built | 4 m | 81 m | 7.9 s | 250 km/h |
| 150 m ridge, "altitude 50": 150 / 200 / 250 km/h | 48 / 43 / 41 m | 101 / 104 / 194 m | 0 / 0.4 / 1.1 s | 150 / 200 / 224 km/h |
| 150 m ridge, "altitude 50", 250 km/h: 2000 m of look-ahead | 48 m | 145 m | 0 s | 250 km/h |
| 15 % flank, 6 km, "altitude 50", 250 km/h: no give / capped 50 / D9-6 | ground / 26 m / 47 m | | 121 / 59 / 0 s | 250 / 200 / 191 km/h |
| 15 % flank, "altitude 100", 250 km/h: floor give only / D9-6 | 49 m / 69 m | 127 m | 104 s / 61 s | 192 / 200 km/h |
| 25 % flank, "altitude 50": 150 / 200 / 250 km/h | 46 / 46 / 33 m | 125 / 116 / 100 m | 0 / 0 / 82 s | 116 / 115 / 100 km/h |
| World model, heading 180 (15 %), "altitude 100": 150 / 200 / 250 km/h | 74 / 88 / 89 m | 142 / 156 / 183 m | 16 / 2 / 2 s | 122 / 200 / 236 km/h |
| World model, heading 120 (31 %), "altitude 100": 150 / 200 / 250 km/h | 48 / 90 / 47 m | 221 / 180 / 203 m | 21 / 0 / 70 s | 112 / 150 / 189 km/h |
| World model, heading 105 (30 %), "altitude 100": 150 / 200 / 250 km/h | 84 / 42 / 25 m | 203 / 217 / 223 m | 14 / 27 / 46 s | 126 / 111 / 173 km/h |
| World model, heading 105, "altitude 100", 250 km/h, 2000 m of look-ahead | 76 m | 245 m | 8 s | 202 km/h |
| World model, heading 105, "altitude 50", 150 km/h: clock as 1.16 / D9-7 | 16 m / 42 m | 148 / 152 m | 135 s / 0.9 s | 100 / 124 km/h |

**As answered at 140 km/h (U90, U91; user, 2026-12-06; carried here 2026-12-07 by the build). *Superseded 2026-12-07 (U90, U91 answered again)* by the 100 km/h table below:** the same bench re-run 2026-12-07 with D9-6 as answered (one
140 km/h lower bound for both lines; `bench/ground_line.py`, `answered=True`, its default now; `toy` and `store 180 120
105`). Rows that do not slow (no give, or slowest at or above 140 km/h before) read as in the first table; the rows
where the speed gave are these:

| Case | Lowest | Highest | Time more than 10 % low | Slowest |
|---|---|---|---|---|
| 15 % flank, 6 km, "altitude 50", 250 km/h: no give / D9-6 as answered | ground / 46.6 m | 81.6 m | 121 / 0 s | 250 / 191.5 km/h |
| 15 % flank, "altitude 100", 250 km/h: floor give only / D9-6 as answered | 49.4 m / 89.2 m | 127.1 m | 103.5 s / 0.4 s | 192.1 / 191.7 km/h |
| 25 % flank, "altitude 50": 150 / 200 / 250 km/h | ground (−58 / −83 / −50 m) | 125 / 116 / 100 m | 74 / 91 / 87 s | 140 / 140 / 140 km/h |
| 25 % flank, "altitude 100": 150 / 200 / 250 km/h | ground (−15 / −35 / −50 m) | 168 / 166 / 150 m | 76 / 90 / 112 s | 140 / 140 / 140 km/h |
| 150 m ridge, "altitude 50": 150 / 200 / 250 km/h (unchanged: slowest 224 km/h) | 48 / 43 / 41 m | 101 / 104 / 194 m | 0 / 0.4 / 1.1 s | 150 / 200 / 224 km/h |
| World model, heading 180 (15 %), "altitude 100": 150 / 200 / 250 km/h | 74 / 88 / 89 m | 142 / 156 / 183 m | 18 / 2 / 2 s | 140 / 200 / 236 km/h |
| World model, heading 180, "altitude 50": 150 / 200 / 250 km/h | 45 / 45 / 45 m | 94 / 129 / 158 m | 0.3 / 0.1 / 0 s | 150 / 200 / 233 km/h |
| World model, heading 120 (31 %), "altitude 100": 150 / 200 / 250 km/h | 47 / 90 / 47 m | 221 / 180 / 196 m | 36 / 0.1 / 64 s | 140 / 143 / 146 km/h |
| World model, heading 120, "altitude 50": 150 / 200 / 250 km/h | 17 / 42 / 39 m | 162 / 186 / 193 m | 22 / 0.7 / 6.6 s | 140 / 142 / 172 km/h |
| World model, heading 120, "altitude 50", 250 km/h, 2000 m of look-ahead | 41 m | 204 m | 2.8 s | 217 km/h |
| World model, heading 105 (30 %), "altitude 100": 150 / 200 / 250 km/h | 72 / 25 / 26 m | 196 / 217 / 222 m | 18 / 26 / 45 s | 140 / 140 / 165 km/h |
| World model, heading 105, "altitude 100", 250 km/h, 2000 m of look-ahead | 77 m | 245 m | 7.8 s | 200 km/h |
| World model, heading 105, "altitude 50": 150 / 200 / 250 km/h | 23 / 10 / 5 m | 151 / 176 / 228 m | 6.7 / 13 / 16 s | 140 / 140 / 172 km/h |
| World model, heading 105, "altitude 50", 150 km/h: clock as 1.16 / D9-7 | ground (−33 m) / 23 m | 148 / 151 m | 128 s / 6.7 s | 140 / 140 km/h |

*Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*: *the bound is 135 km/h. The table below is kept for the record; `bench/ground_line.py` is re-run in the build with 135 km/h (1.22 (11) step (a)) and `bench/floor_135.py` has the amendment 10 aircraft at both bounds (1.22 (8)).* **As answered (U90, U91, answered again 2026-12-07): one 100 km/h lower bound.** The same bench re-run 2026-12-07
with `GIVE_FLOOR_ANSWERED` 100 km/h (`bench/ground_line.py`, `toy` and `store 180 120 105` over
`syria-full.sqlite`). Rows that do not slow read as in the first table; the rows where the speed gave are these. The
toy and the bench hold the climb rate the same at every speed (8 m/s), so these rows show the steeper path only,
not the climb rate the user says falls below 100 km/h:

| Case | Lowest | Highest | Time more than 10 % low | Slowest |
|---|---|---|---|---|
| 15 % flank, 6 km, "altitude 50", 250 km/h: no give / D9-6 as answered | ground / 46.6 m | 81.6 m | 121 / 0 s | 250 / 191.5 km/h |
| 15 % flank, "altitude 100", 250 km/h: floor give only / D9-6 as answered | 49.4 m / 89.2 m | 127.1 m | 103.5 s / 0.4 s | 192.1 / 191.7 km/h |
| 25 % flank, "altitude 50": 150 / 200 / 250 km/h | 46 / 46 / 33 m | 125 / 116 / 100 m | 0 / 0 / 82 s | 116 / 115 / 100 km/h |
| 25 % flank, "altitude 100": 150 / 200 / 250 km/h | 92 / 92 / 42 m | 168 / 166 / 150 m | 0 / 0 / 111 s | 116 / 115 / 100 km/h |
| 150 m ridge, "altitude 50": 150 / 200 / 250 km/h (unchanged: slowest 224 km/h) | 48 / 43 / 41 m | 101 / 104 / 194 m | 0 / 0.4 / 1.1 s | 150 / 200 / 224 km/h |
| World model, heading 180 (15 %), "altitude 100": 150 / 200 / 250 km/h | 74 / 88 / 89 m | 142 / 156 / 183 m | 16 / 1.8 / 2.0 s | 122 / 200 / 236 km/h |
| World model, heading 180, "altitude 50": 150 / 200 / 250 km/h | 45 / 45 / 45 m | 94 / 129 / 158 m | 0.3 / 0.1 / 0 s | 150 / 200 / 233 km/h |
| World model, heading 120 (31 %), "altitude 100": 150 / 200 / 250 km/h | 48 / 90 / 47 m | 221 / 180 / 196 m | 21 / 0.1 / 64 s | 112 / 142 / 146 km/h |
| World model, heading 120, "altitude 50": 150 / 200 / 250 km/h | 41 / 42 / 39 m | 160 / 186 / 193 m | 4.1 / 0.7 / 6.6 s | 115 / 138 / 172 km/h |
| World model, heading 105 (30 %), "altitude 100": 150 / 200 / 250 km/h | 84 / 49 / 26 m | 203 / 217 / 222 m | 14 / 28 / 45 s | 126 / 101 / 165 km/h |
| World model, heading 105, "altitude 50": 150 / 200 / 250 km/h | 42 / 37 / 5 m | 152 / 176 / 228 m | 0.9 / 4.8 / 16 s | 124 / 114 / 172 km/h |
| World model, heading 105, "altitude 50", 150 km/h: clock as 1.16 / D9-7 | 16 m / 42 m | 148 / 152 m | 135 / 0.9 s | 100 / 124 km/h |

*What the second answer moved (read against the 140 km/h table, not designed on):* the 25 % flank is climbed again
at 150 and 200 km/h (46 m where 140 km/h ended in the ground), the world model's leg E at "altitude 50" reads 41 m
at 150 km/h (140 km/h: 17 m), and leg M at "altitude 50" reads 42 / 37 m at 150 / 200 km/h (140 km/h: 23 / 10 m). Ground steeper
than about 29 % (8 m/s at 100 km/h) is still ground he cannot out-climb: the 30 % stretches of leg M, and the 25 %
flank at 250 km/h, which starts at the bound and ends 33 m lowest. U93 stays as it was.

**As answered a third time (2026-12-08, amendment 12a, 1.22 D12-9): one 135 km/h lower bound.** The same bench
re-run by the build with `GIVE_FLOOR_ANSWERED` 135 km/h (`bench/ground_line.py`, now its default;
`BENCH_BOUND_KMH=100` re-runs the table above; `toy` and `store 180 120 105` over `syria-full.sqlite`). **This
bench's aircraft climbs 8 m/s at every speed up to 200 km/h and models neither D12-10 nor D12-11**, so it shows
only the steeper path a higher bound leaves him, not the extra climb card 9c measured at 140 km/h (12.3 m/s at
its peak); `bench/floor_135.py` (10 m/s) is the kinder model. Rows that do not move read as the 100 km/h table;
the rows that move:

| Case | Lowest (100 → 135 km/h) | Time more than 10 % low | Slowest |
|---|---|---|---|
| 25 % flank, "altitude 50": 150 / 200 / 250 km/h | 46 / 46 / 33 m → **-34 / -58 / -31 m** | 68 / 89 / 86 s | 135 km/h |
| 25 % flank, "altitude 100": 150 / 200 / 250 km/h | 92 / 92 / 42 m → **10 / -11 / -31 m** | 70 / 88 / 112 s | 135 km/h |
| World model, heading 180 (leg S), "altitude 100", 150 km/h | 74.2 → 74.1 m | 16.8 s | 135 km/h |
| World model, heading 120 (leg E), "altitude 100", 150 km/h | 47.8 → 47.1 m | 31.4 s | 135 km/h |
| World model, heading 120 (leg E), "altitude 50", 150 km/h | 40.7 → **23.2 m** | 18.4 s | 135 km/h |
| World model, heading 105 (leg M), "altitude 100", 150 / 200 km/h | 84 / 49 → 79 / **29 m** | 16 / 27 s | 135 km/h |
| World model, heading 105 (leg M), "altitude 50", 150 / 200 km/h | 42 / 37 → **30 / 17 m** | 4.6 / 12 s | 135 km/h |

**Under their go at 135 km/h, reported before card 10 (1.22 (11) step (a)), not re-pinned:** every row in bold.
On this bench a 25 % flank (8 m/s at 135 km/h is 21 %) is lost at every speed, and the world model's legs E and M
at "altitude 50" go under 40 m (23 m, 30 m, 17 m) and leg M at "altitude 100", 200 km/h, to 29 m. Card 10 flies
leg E at a commanded 100 km/h in row 2, which D9-6 never slows, so that row is not one of these; its row 3 (leg
E from 250 km/h) reads 38.9 m lowest at "altitude 50" on this bench at both bounds, the same as before the
amendment (slowest 172 km/h, the bound not reached). (Build, 2026-12-08.)

*What the 140 km/h answer moved (Superseded 2026-12-07 (U90, U91 answered again); read, not designed on):* on the 15 % flank the set height now holds (89 m where the
50 km/h cap left 69 m). Ground steeper than about 20 % (8 m/s at 140 km/h is 20.6 %) is now ground he cannot
out-climb: the 25 % flank ends in the ground at every speed where 100 km/h left 33 m to 46 m, and the world
model's legs E and M at "altitude 50" read 5 m to 23 m lowest where they read 42 m. That is U93's case (he flies
what he has, says nothing new, the pilot takes over); card 8 rows 7, 10 and 11 below carry it.

Read with care: the 25 % flank at 250 km/h and the 30 % stretches are ground he cannot out-climb at any speed
(8 m/s at 100 km/h is 29 %); U93. **As answered at 140 km/h, *Superseded 2026-12-07 (U90, U91 answered again)*:** ~~at 140 km/h, 8 m/s is 20.6 %,
so the 25 % flank at every speed is ground he cannot out-climb too~~; at 100 km/h only the 25 % flank at 250 km/h and the 30 % stretches are. After a crest he is 25 m to 100 m high for a while, because the ground falls
faster than 8 m/s; the user: overshoots that reach the goal are acceptable.

**(6) Card 8, and its go**

Mission: Syria map, air start at the user's point **N35°02'38" E32°24'30"** (just off Polis, Cyprus), 300 m,
200 km/h, calm, SAU off, bank limit 30°, the one-law flag in place. Three legs, each from a fresh start; flown
by the main loop through the debug API with its guard on every row, the user flying the take state and keeping
a hand near the controls. `main` is the branch to fly once Stage 4 has merged; until then
`feature/bl-b154-one-law`. The ground below is the **world model's** (500 m samples), a guide to where things
are; the go is judged on the ground the trace records.

| Leg | Heading | Ground along it (distance from the start: ground height) |
|---|---|---|
| S, small hills | 180° | 1 km 23 m · 3 km 94 m · 4 km 111 m · 5 km 209 m · 6 km 324 m · 8 km 422 m · 9 km 516 m · 11 km 571 m · **13 km 630 m, the top** · 16 km 570 m · 18 km 422 m · 20 km 246 m. Steepest 500 m: 15 % (4 km to 6 km) |
| E, the first ridge | 120° | 3 km 42 m · 5 km 76 m · 6 km 203 m · 7 km 371 m · **8 km 424 m, the first ridge** (350 m up in 3 km, 31 % at its steepest) · 9 km 340 m · 12 km 574 m · 15 km 365 m · 20 km 839 m |
| M, the mountain side | 105° | 5 km 116 m · 10 km 435 m · 12 km 351 m · 15 km 652 m · 18 km 803 m · 21 km 1044 m · 25 km 1255 m. Stretches of 30 % |

| Row | Where and how | Go |
|---|---|---|
| 1 Floor | Leg S start, turned out over the bay (heading 000°), 200 km/h: "altitude 50" from 300 m | lowest height above ground at least 47.5 m; inside 47.5 m to 52.5 m from 10 s after arriving; the floor's need not bound |
| 2 A height change near the floor (the plan check's carried item) | over the bay: "altitude 80", then "altitude 50" | at most 2 m past each; never under 47.5 m; the largest gap between plan and aircraft printed (the 5 m clock lead at a 50 m floor) |
| 3 "Altitude 50" held | over the bay, 2 min | 47.5 m to 52.5 m throughout; the ground line equal to the ground under him; no hold-follow switch; need 0 |
| 4 The 10 % rule and the early climb | leg S, heading 180°, 150 km/h, "altitude 100", coast to the top at 13 km | 90 m to 110 m, outside it for no more than 10 s at a time and never under 80 m; on the 4 km to 6 km slope the collective starts up before the ground under him does; hold over the first 3 km. The bench reads 74 m lowest and 16 s low in all on this leg, with the speed giving to about 120 km/h (as answered, 100 km/h, 2026-12-07: to 122 km/h, 74 m and 16 s; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~as answered at 140 km/h: to 140 km/h, 74 m and 18 s~~; *Superseded 2026-12-07 (U90, U91)*), so a miss of the 80 m here is expected to be the 4 km to 6 km slope and is a finding to bring back, not a surprise |
| 5 Over the top and down | leg S on, 13 km to 20 km | never under 90 m; the sink at most 8.5 m/s; back inside 110 m within 30 s of the ground levelling |
| 6 The same hill at 200 km/h | turn back at 20 km, heading 000°, "altitude 100", 200 km/h | never under 80 m; outside 90 m to 110 m no more than 10 s at a time going up |
| 7 Look-ahead, "altitude 50" | leg E, heading 120°, 150 km/h, "altitude 50", to the first ridge at 8 km | never under 45 m for more than 3 s, never under 40 m (the bench reads 41 m lowest and 4 s under 45 m in all on this leg, so this row is expected to be close; as answered at 100 km/h, 2026-12-07: 40.7 m lowest, 4.1 s more than 10 % low, the speed giving to 115 km/h, so the go of 40 m is expected to be met by a hair and the hand is kept ready, U93; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~as answered at 140 km/h the bench read 17 m lowest on this leg, the 31 % stretch past 20 %, so this row was expected to miss~~; the go is not changed. The bench holds the climb rate at every speed: these numbers show the steeper path only); the collective never faster than 0.4 /s; how long the floor's need was bound, printed |
| 8 Late ridge | leg E again at 200 km/h, "altitude 50", flown 20° left of the leg to 5 km, then heading 140° so the ridge shows late | never under 40 m; the nose never asked faster than 6 °/s; the speed may give; 200 km/h back within 60 s of the crest |
| 9 Engines spooled down toward rising ground (amendment 2a's row) | leg E from 400 m: "altitude 50" given at 2 km, so about 40 s of descent with the collective low ends on the 6 km slope | never under 40 m; rotor RPM never under 88 %; the collective's raise at 0.2 /s while engine RPM is under 83.5 %; lowest engine RPM and the raise's pace printed (follow-behind row 6) |
| 10 Vignette A | leg E at 250 km/h, 60 m, a 10° banked turn toward the 6 km slope after a descent | never under 40 m (bench, ridges at 250 km/h with the raise at half pace: 40 m to 41 m with 1000 m of look-ahead, 48 m with 2000 m, so this row is flown with U92's value); the bank eases; the speed never under 100 km/h (as answered, U90 and U91, answered again 2026-12-07; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~never under 140 km/h~~; *Superseded 2026-12-07 (U90, U91)*: ~~the speed down by 50 km/h at most unless the floor line asks more~~); heading and 250 km/h back after the crest; nothing spoken, no kick (collective at most 0.4 /s, nose at most 6 °/s) |
| 11 The mountain side (optional, last, hand on the controls) | leg M, heading 105°, 150 km/h, "altitude 100", to 20 km. With U92: look-ahead 2000 m | never under 45 m; the speed never under 100 km/h (as answered, U90 and U91, answered again 2026-12-07; bench at 150 km/h on this leg: 84 m at "altitude 100", the speed giving to 126 km/h; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~never under 140 km/h; bench 72 m~~); where the ground beats him, the user takes over and the trace shows how early the need and the speed function saw it |

Every row prints: lowest and highest height above ground, seconds more than 10 % low, seconds the floor's need
was bound and its largest value, the slowest speed, the number of hold-follow switches, the fastest collective
movement, the lowest rotor RPM. A row fails outright on: a collective movement faster than 0.4 /s; control
left under 0.4; a step in the goal the S-curve did not smooth (the wanted upward acceleration changing by more
than 2.2 m/s² in one second with no need bound).

**1.20 Amendment 10 (2026-12-07): ground that asks for the performance end, and the nose with the collective**

Architect pass on `feature/bl-b154-one-law` at `5c7dc821`. Design only. Numbers are marked **measured** (the two
card 8 traces, read by scratch scripts: `logs-2026-12-07/b154-card8` and `b154-card8b`), **bench**
(`bench/ground_perf.py`, `bench/yaw_collective.py`; plan-level models, see (5) for what each can and cannot
show), **existing** or **first cut**. Speeds are indicated airspeed.

**(1) Ground: what the trace shows (card 8b row 10, t 292 to 329 s; "altitude 60", 250 km/h)**

The ground rose 471 → 888 m in 37 s. Three things, each measured, none of them the protective side failing:

| What | Measured | What it did |
|---|---|---|
| The height plan's climb is bounded by `routine_climb_rate_mps` | `ol_ref_h_v` 7.95 to 8.00 m/s from t 294 to 329 s; the ground line up to 151 m above the plan, the goal 211 m | the plan could not follow the ground. The aircraft out-climbed its own plan (10 to 12.4 m/s, on the speed it was losing), so the plan asked for **less** lift: −2.9 m/s² (the full downward bound) each time the floor's need let go, and the floor's need then pushed back at 5 m/s². The collective went from its top down to 0.42 and back to its top inside 25 s |
| The speed the ground allows is approached at the routine 0.8 m/s² | `ol_v_allow` 231 → 12 km/h; the speed flown 250 → 203 km/h in 26 s | 84 m of height lent where slowing to 157 km/h would have lent 149 m; and he arrived on the steepest part at 203 km/h, where 20 % of slope is 11 m/s of ground |
| With the collective at its top and the floor's need bound, the sharing takes the wanted deceleration | from t 318 s: `ol_share` 1.000, `ol_a_f` 0.000 m/s², the speed clock down to 0.03; 203 → 201 km/h in 11 s; nose −0.9° | the one thing that still lent height stopped at the moment nothing else was left. 1.19 (2) named it (*"Speed is not lent for height by the sharing"*) and gave D9-6 as the answer; D9-6 sets the speed goal, and the sharing then takes the acceleration toward it |

Also **measured** in those last seconds, and used in (5): with the collective at its top and the speed steady at
201 to 202 km/h he climbs 10.1 to 10.6 m/s at 89.8 % rotor RPM. The 8.0 m/s the plan and the bench carried for
200 km/h was the plan's own bound, never the aircraft's. At 250 km/h card 3's 6.2 m/s stands.

Card 8's last 20 s (t 1709 to 1729 s) are the same first row with power spare: plan at 7.99 m/s, lift needed
0.99 to 1.12 of 1.05 to 1.26 available, the ground rising up to 13 m/s under him.

**(2) The nose: what the trace shows (card 8, 150 km/h, heading plan at rest, bank under 10°)**

*Checked against the brief's suggestion first (the pedal per raise, the sideslip terms, the learnt trim, the turn
pedal, bank): three of them are in it, and the largest swings are none of them.*

**(2a) Every cockpit reading stood still, four times.** From t 1063.5 to 1073.2 s and from 1094.9 to 1122.1 s
(and 204.5 to 281.2 s over the sea, and 1162.3 to 1164.5 s) these trace fields did not change in the last digit:
the ball, the four control positions (`ck_*`, `a1100` to `a1103`), rotor RPM (`rot42`), engine RPM (`eng40`,
`eng41`). The readings that come from the flight model went on moving: heading, sideslip, angle of attack,
speeds, heights, accelerations. While the one law flies, no control position stands still for 0.25 s anywhere
else in 1700 s but once (1.4 s at t 1214.6 s). **What the law did with them:**

| Reading | Stood at | What followed |
|---|---|---|
| The ball | 0.125 (centre is 0.03), then 0.052 | `k_ball_pedal` asked the pedals right at 0.029 /s and 0.007 /s for as long as it stood: 0.35 → 0.53 and 0.23 → 0.40. The sideslip went from +4.5° to −7.6° off rest while it stood (−11.4° before the pedals came back) and from −0.2° to −13.3° (−14.0° at most); the nose 171.5° → 193.7° and 179.2° → 198.7°; then back at 2 °/s when the ball moved again. **These are the two large swings** |
| The four control positions | their last values | the solve adds each step's change to the position it reads, so with a still reading it became "the same position plus this step's correction": no build-up. It flew, by luck of the form |
| Rotor RPM, engine RPM | 94.6 %, then 95.2 % | the rotor RPM line and the engine factor read a value up to 27 s old through collective movements of 0.26. **A first-rank limit was blind**; nothing went wrong only because the collective stayed under 0.5 |
| The sideslip at rest's trim | −2.11° to −2.29° through both windows | not moved while the ball stood off centre (the gate was shut); +2.2° by t 1328 s from another cause (see 2c) |

*Why they stood still is not established.* All of them are read from the cockpit's own drawn instruments
(`GetDevice(0):get_argument_value`); the others come from the flight model. The windows fit the user looking
away from the cockpit (the F10 map to steer the route; *"turn west"* was said at t 1137 s), which would stop the
cockpit being drawn. **Inferred, not verified**; U94 asks, and card 9 row 0 tests it on purpose. The design in
(3) does not depend on the reason. No investigator pass was run: the question needs DCS running on the user's
machine, and nothing below rests on the answer.

**(2b) With the readings live: seventeen swings of 4° to 9° off rest, all at 150 km/h** (one of 4.7° at
200 km/h in card 8b). Each follows a collective movement of 0.6 to 1.3 inside 10 s. Three measured causes:

- **The pedal that goes with a raise is too small at 150 km/h.** At rest (turn rate under 0.4 °/s, bank under
  3°, sideslip within 1.5° of rest, ball near centre; 12 412 rows at 150 km/h, 11 467 at 200, 1 396 at 250) the
  pedals stand at 0.46, 0.47 and 0.43 per 1.0 of collective. `rho_d_table` has 0.28, 0.40 and 0.50. The
  fitted nose of (5) gives 0.40 at 150 km/h. So a raise of 0.7 leaves about 0.1 of pedal to find, and 1.0 of
  pedal is about 50° of sideslip at rest there (**bench fit**; about 50° to 60° from the two still-ball windows).
- **The ball loop is weakest where the pedal table is most wrong.** The ball moves 0.0082 to 0.011 per degree at
  150 km/h, 0.022 at 200 and 0.039 at 250 (**measured**; it goes with the dynamic pressure). `k_ball_pedal`
  0.3 /s per 1.0 of ball is therefore 0.003 /s of pedal per degree at 150 km/h against 0.012 at 250: 7° off
  rest is corrected at 0.02 /s, and 0.1 of pedal takes 5 s.
- **The ball does not centre at one sideslip.** On the yaw-quiet rows at 150 km/h the ball is
  `0.0082 × sideslip + 0.058 × collective − 0.020`: it centres at 6.1° less 7.1° per 1.0 of collective. At
  200 km/h the same reads −2.2° per 1.0; at 250 km/h nothing. (1.18 (2) read 1.8° per 1.0 at 200 km/h and left
  it.) So pedals that follow the ball **must** move the nose by several degrees whenever the collective moves
  at 150 km/h, even with a perfect pedal table. The cause in the aircraft is not established (the side force
  of the rotor and the tail with power is the likely one); the law needs only the measured fact.

**(2c) The sideslip at rest's trim was learnt in climbs.** D5-3's gate asks for the nose and the ball at rest
and the wings level; it does not ask for level flight. At t 1328 s the trim stood at +2.2° (sideslip at rest
9.3°, the function gives 7.1°), learnt in a climb with the ball centred at that climb's sideslip. The steered
heading then carries 2° to 4° of error into the next level stretch.

**Not a cause:** the turn's pedal (under 0.05 throughout), the bank (it follows the swing, 2° to 9°, it does not
lead it), the heading plan (at rest), the speed (41.2 to 42.7 m/s).

**(3) What changes: eight decisions**

**D10-0 Ground that needs it is flown at the performance end; a blend, not a mode.** The user's idea (*"with
smooth/normal/performance tule, terrain avoidance would fly performance"*) is taken as the shape of D10-1 and
D10-2: two values each get a routine end (what is in force today) and a performance end, and the ground ahead
places each between its ends by a function of its own physical driver. There is no flag, no state and no
switch: over flat ground both functions return the routine end, and every step recomputes them. How this sits
against the parked flight modes is in (7) and U97.

```
climb_sane_max_mps    25.0 m/s      a sane-values ceiling on the climb the ground needs (U95), not an end
perf_slow_accel_mps2   1.5 m/s2     the performance end of the pace of slowing for ground
```

*Superseded 2026-12-07 (U95): `perf_climb_rate_mps 12.0 m/s, the performance end of the climb the height plan
may ask`. The climb has no performance end in the profile: it is the ground's need, and what the aircraft
gives is bounded by the collective's lines and the height clock.*

**D10-1 The climb the height plan may ask is the climb the ground needs.** `M.ground_climb(points, g0, v, cfg)`,
with the track's points of D9-1, `g0` the ground under him and `v` the ground speed along the track:

```
w_g   = max over points with T_i > g0 of  (T_i − g0) / max( d_i / v − terrain_lead_s, terrain_tau_min_s )
climb = clamp( w_g, routine_climb_rate_mps, climb_sane_max_mps )          8 m/s ... the need (25 m/s ceiling)
```

*Superseded 2026-12-07 (U95): `climb = clamp( w_g, routine_climb_rate_mps, perf_climb_rate_mps )  8 m/s ...
12 m/s`. As built, `M.ground_climb(points, g0, v, profile)` (the profile, for `terrain_lead_s` and
`terrain_tau_min_s`); a non-finite input gives the routine end and no `w_g`.*

`w_g` is the climb rate that keeps his height over the ground while it rises to each point ahead, taken 2 s
early: on a steady slope it is the slope times his speed, a little more for the nearest points. It reads the
ground only, never the goal or the plan, so a commanded climb over flat ground still has 8 m/s (*"a goal is not
terrain"*). In D9-4, `climb` takes the place of `routine_climb_rate_mps` in the height row's upper rate and in
the bound on `goal_rate`; the sink side keeps 8 m/s. Nothing else in D9-2 to D9-5 or D9-7 changes.

*Up to the power available, with the limits first.* No number for the aircraft's power enters. The plan asks;
the lift row raises the collective at 0.4 /s at most; the control-left, rotor RPM (with the engine factor) and
blade stall lines bound it as they do today (rank 1); and D6-2's clock holds the plan no more than 5 m ahead of
the height the aircraft actually has, which is the user's own rule of amendment 6 (*"aligning the curve to what
the aircraft cna actually provide, dynamically in the air"*). So on ground that needs 12 m/s he flies with the
collective at what the lines allow and the plan beside him, which is the pilot's technique (*full collective
held*), and the rest of the height comes from the nose (D10-2, D10-3). *Superseded 2026-12-07 (U95): "12 m/s
is a bound for sanity, not a performance figure: it is `protective_w_cap_mps` (existing: the climb above which
the floor asks nothing), so the routine and the protective side agree on the fastest climb ever asked, and card
8b's largest climb was 12.4 m/s."* As answered (U95, *"I'd allow whatever climb the aircraft can deliver"*): no
performance top. The one number left, `climb_sane_max_mps` 25 m/s, is a sane-values ceiling on the quotient
(its divisor reaches `terrain_tau_min_s`, so a wall 1 s ahead asks tens of m/s): above the most both sources of
climb could give together, the collective at its top (10.1 to 10.6 m/s, (1)) plus slowing at 1.5 m/s² from
280 km/h (11.9 m/s), 22.5 m/s. It binds on real ground (bench and toy: card 8b's row reaches it), where it only
stops the plan's rate, never what the collective may do. Not an in-flight value.

**D10-2 Slowing for ground has its own pace.** In `step_references`, for the speed plan, while D9-6 holds the
speed goal flown under the commanded one **and** under the speed flown:

```
slow = clamp( (v − speed goal flown) / ground_slow_time_s, speed_accel_cap_mps2, perf_slow_accel_mps2 )   0.8 ... 1.5 m/s2
```

`slow` is the speed plan's largest deceleration for that step; its jerk and snap (1.0 m/s³, 1.37 m/s⁴) and its
clock are unchanged, so it is still an S-curve and still waits for the aircraft. `ground_slow_time_s` 10 s
(**first cut**: 1000 m of look-ahead is 14 s at 250 km/h). It starts early because D9-6 already reads the
look-ahead: the pace reaches its performance end as soon as the speed allowed is 15 m/s under the speed flown
(card 8b: at t 300 s, 29 s before the crest, where the flight was still at 0.8 m/s²). 1.5 m/s² is about 9° of
nose above the level attitude (+1° at 250 km/h, +8° at 150 km/h), inside the ±20° and the 6 °/s. **The lower
bound stays 100 km/h** (U90, U91). *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*: *135 km/h, `best_climb_kmh`.* Speeding up, and slowing for a command, keep 0.8 m/s² (U80).

*How slowing lends height, and how it returns.* While he slows at `a`, the speed lost is height gained at
`v × a / g`: 10.6 m/s of climb at 250 km/h and 1.5 m/s², 6.4 m/s at 150 km/h. Afterwards the same climb rate
follows a steeper line because he is slower. Over the crest D9-6's bound lifts by itself (the steepest line
ahead no longer rises), the speed goal flown returns to the commanded speed, and the speed plan speeds up at the
routine 0.8 m/s², nose at most 10° down (U80). That takes height back (`v × a / g` again, 4 to 5 m/s), which is
where the height he is carrying over the crest goes: he is 25 m to 100 m high there, the ground falling faster
than 8 m/s (1.19 (5); *overshoots that reach the goal are acceptable*). If the ground rises again before the
speed is back, the bound returns first, since it reads the look-ahead every step. No rule is added for the
return.

**D10-3 A deceleration the ground asks for is not taken away when lift is short.** In the slack table
(`slack_targets`): while D10-2's condition holds and the wanted forward acceleration is negative, the forward
slack is 0. The turn and an upward acceleration keep their rows; a speed-up still gives everything (it costs
height). One row. The sharing's sum is unchanged, so with the collective at its lines the lift row is simply not
met in full, as designed (*"What is in control/stable gives"*), while the nose keeps coming up. This is 1.4's
"a held speed lends" made true for ground. *Decision REVISED (1.19 (2), first bullet): D9-6 alone is not the
answer; D9-6 with D10-3 is.*

**D10-4 Right pedal with a raise: 0.45 per 1.0 from 150 to 250 km/h.** `rho_d_table` at 150, 200 and 250 km/h
becomes 0.45 (were 0.28, 0.40, 0.50). One value because the three measured ones are one value within their
scatter (0.46, 0.47, 0.43). 50 and 100 km/h keep the pilot's own ratios (Stage 7). It stays inside
`expect_share` 0.5. A lag of the pedal behind the collective (the torque's own, 0.5 s in the fit) was tried on
the bench and gains nothing: not built.

**D10-5 The pedals close on the sideslip off rest, in degrees.** In `step_pedal_pre`, with `off` the sideslip
(inside `beta_max_deg`) less the sideslip at rest, the value the steered heading already uses (`beta_off`):

```
slip_p          = k_slip_pedal_p × off                         a position, stored like the turn's pedal
pedals (right) += dt × k_slip_pedal × off + (slip_p − its last value)
the ball's term  = as built, only when the sideslip is missing and the ball is live
```

`k_slip_pedal` 0.012 /s per degree: what `k_ball_pedal` already is at 250 km/h (0.3 × 0.039), now the same at
every speed. `k_slip_pedal_p` 0.015 per degree (**first cut**; bench). Both are found in flight as yaw's numbers
always were (D4-3), and both are on the in-flight list; both 0 is the law as built. It is D4-2's own sentence
(*"the pedals bring the nose to it"*) with a reading in degrees: the nose is brought to the direction of flight
less the sideslip at rest, so with the direction of flight held by the bank the nose holds its heading, whatever
the collective does. The ball keeps one job (D10-7). The yaw damping, the turn's pedal (D5-1) and the speed
term are unchanged. *Decision REVISED (1.14 (3) D4-3): the pedals' signal is the sideslip off rest; the ball is
its fallback.*

*Parked 2026-12-07 (U94, answered later the same day: "Let's not pay much attention to that now, this is
probably a Windows thing that Player needs to handle, not Petrovich."): D10-6 below is not built in this
amendment; D10-5 already takes the pedals off the ball, the reading that froze.*

**D10-6 A reading that stands still is not a reading.** `M.cockpit_stale(state, inp, dt)`: the four control
positions and the ball are compared with the last step's; `stale_s` counts the time all five have been equal to
the last digit and returns to 0 when any one differs. From `cockpit_stale_s` 0.3 s the cockpit readings are
**stale**, and for as long as they are:

- the solve takes each control's position from the law's own last command (the cockpit shows a written command
  0.08 to 0.09 s later, Stage 0), and the lagged collective follows the command;
- the ball is missing: no pedal from it, no trim learnt (D10-7);
- rotor and engine RPM are not known. As recommended in **U94**: the collective rises at half pace (the engine
  factor at its top, 0.2 /s) and not above `stale_collective_max` 0.8; it lowers freely. With the floor's need
  bound the cap still holds: rank 1 is above rank 2.

Missing or non-finite readings keep their own paths (`rpm_missing` and the rest); stale is a third state and is
never treated as a good reading. A false alarm costs nothing: in a still hold the commands are the positions.
`ol_stale` goes in the trace. Today's law has the same exposure and is not changed here (Risks).

*As built (D10-6 parked): D10-7's gate gains two of the three conditions below; "the readings are not stale"
would need D10-6's detection, so it is left out (the main loop's reading of U94). The collective's 0.01 is
`beta_rest_c_still`. All three of D10-4, D10-5 and D10-7 sit behind one switch, `slip_pedals` (1; 0 the yaw of
1.19, bit for bit), so card 9 rows 1 and 2 fly "as built, then amended" with one in-flight key.*

**D10-7 The ball teaches the sideslip at rest in level flight only.** D5-3's gate gains three conditions: the
readings are not stale; the height plan's rate and the vertical speed are both under `beta_rest_vs_mps`
1.0 m/s; the collective is at rest (within 0.01 of its lagged value). Otherwise the trim holds. So the trim is
what level flight shows, and in a climb or a descent the nose stays on its heading with the ball up to about
0.05 off centre (7.1° per 1.0 × 0.6 of collective × 0.0082 per degree, at 150 km/h; half that at 200 km/h,
nothing at 250 km/h). **U96** asks whether that is the right choice.

**New values** (`flight_profile.lua`, `one_law` block; declared with range and source; aircraft-layer has no
tuning loader, so they would want the X-T26 mechanism). Existing constants were searched first (`grep` of
`flight_profile.lua` and `body-layer/config/defaults.toml` for `climb`, `accel_cap`, `speed_give`, `ball`,
`pedal`, `stale`, `age`): `routine_climb_rate_mps` 8, `protective_w_cap_mps` 12, `speed_accel_cap_mps2` 0.8,
`terrain_lead_s` 2, `terrain_tau_min_s` 1, `k_ball_pedal` 0.3, `beta_max_deg` 20, `terrain_max_age_s` 5 (the
relay's age, not the cockpit's) are reused; no existing constant governs a stale cockpit reading.

| Value | First value | Range | Where the number comes from | Off |
|---|---|---|---|---|
| `ground_perf` | 1 | 0 or 1 | the switch for D10-1 to D10-3 | 0: the law of 1.19, bit for bit |
| `slip_pedals` (as built) | 1 | 0 or 1 | the switch for D10-4, D10-5, D10-7 (card 9 rows 1 and 2) | 0: the yaw of 1.19, bit for bit (`rho_d_table_ball` keeps 0.28, 0.40, 0.50) |
| `climb_sane_max_mps` (U95; as built) | 25.0 m/s | 15 to 30 | a sane-values ceiling, not a performance limit: the collective's top 10.6 m/s plus slowing at 1.5 m/s² from 280 km/h 11.9 m/s. Bench: 48 m lowest as at 12 m/s; slowest 187 km/h (157 at 12), highest 175 m (134 at 12). Not in flight | (none) |
| ~~`perf_climb_rate_mps`~~ *Superseded 2026-12-07 (U95)* | ~~12.0 m/s~~ | ~~8 to 15~~ | ~~`protective_w_cap_mps`; card 8b's largest climb 12.4 m/s. Bench: 10, 12, 15 m/s all 48 m lowest~~ | ~~8~~ |
| `perf_slow_accel_mps2` | 1.5 m/s² | 0.8 to 2.5 | first cut: twice the routine, 9° of nose. Bench: 1.2, 1.5, 2.0, 2.5 all 48 m lowest; slowest 159, 157, 156, 156 km/h | 0.8 |
| `ground_slow_time_s` | 10 s | 5 to 20 | first cut. Bench: 5, 10, 20 s all 48 m; slowest 155, 157, 162 km/h | (none; the ends bound it) |
| `rho_d_table` at 150, 200, 250 km/h | 0.45 | 0.25 to 0.5 | measured at rest on card 8: 0.46, 0.47, 0.43 | 0.28, 0.40, 0.50 |
| `k_slip_pedal` | 0.012 /s per deg | 0 to 0.03 | `k_ball_pedal` × the ball per degree at 250 km/h | 0 (with the next: the ball as built) |
| `k_slip_pedal_p` | 0.015 per deg | 0 to 0.03 | first cut; bench 0.008 to 0.03 all inside 2.5° of nose movement | 0 |
| `cockpit_stale_s` *(parked with D10-6, U94; not in the profile)* | 0.3 s | 0.2 to 1.0 | measured: no control reading stood still 0.25 s outside the windows | 1.0 is the slowest |
| `stale_collective_max` *(parked with D10-6, U94; not in the profile)* | 0.8 | 0.6 to 1.0 | first cut: card 8b, rotor 89.5 % with the collective at 1.0, 91 % to 93.5 % at 0.85 | 1.0 |
| `beta_rest_vs_mps` | 1.0 m/s | 0.5 to 3 | first cut | (a large value: the gate of 1.18) |
| `beta_rest_c_still` (as built) | 0.01 | 0.005 to 0.05 | D10-7's "within 0.01 of its lagged value" | (a large value) |

Sane values: every new output is bounded where it is made. `climb` and `slow` are clamped between two profile
numbers; the sideslip enters inside ±20°, so `slip_p` is at most 0.30 of pedal and the integral at most
0.24 /s, inside the pedals' own 0.8 /s and their stops; a non-finite ground point, speed or height gives "no
ground line" as in D9-4 and with it the routine ends; a non-finite sideslip gives no movement from D10-5 and
the stored `slip_p` holds. No value is parsed from outside the process by this amendment. *As built: `climb`'s
upper number is the sane-values ceiling `climb_sane_max_mps` (U95), and the sideslip off rest is bounded again
to ±20° after the sideslip at rest is taken off (the sideslip at rest can itself be up to 27°, the function plus
a trim learnt within ±20°), so the 0.30 and 0.24 /s above hold.*

**(4) What is not changed, and why**

- **D9-6's function** (`v_allowed = routine_climb_rate_mps / gamma`). With the aircraft giving 10 m/s at
  200 km/h and 6.2 m/s at 250 km/h, 8 m/s is late at 250 km/h and early at 200 km/h. A climb available as a
  function of speed belongs there, and nothing below 200 km/h is measured (the user: best climb at 140 km/h,
  falling under 100 km/h). Card 9 row 3 measures it; the function follows that, not this pass.
- **The collective's pace, 0.4 /s** (U69), and every line on it.
- **The floor's need** (D9-5). It worked as designed; it was fighting the plan, and D10-1 removes the fight.
- **Height by the stick directly.** The lift row's stick cell stays at its tiny weight: the nose is asked
  through the speed plan, where its bounds and its S-curve already are. A second path from height to the stick
  would be a rule beside the law.
- **Warning or turning away** on ground beyond him: U93 stands, and the user restated it.

**(5) Proof without flying**

*`bench/ground_perf.py`* reuses `ground_line.py` (amendment 9's generator, ground line, need and point aircraft)
on **DCS's own ground as recorded** under both card 8 tracks (`m_alt − m_agl` against distance, every 50 m), and
adds the three as-built facts of (1) and D10-1 to D10-3. Its aircraft climbs 10 m/s at 200 km/h and below and
6.2 m/s at 250 km/h (**measured** at those two speeds only), plus `v × a / g` while it slows. It is weaker than
the real aircraft where it matters: as built it ends in the ground on the row the flight survived at 13 m. So
it shows the fault in kind and overstates its size; the differences between rows are what it is for.

| Card 8b row 10 (recorded ground, 250 km/h, "altitude 60") | Lowest above ground | Slowest | Floor's need bound | Largest climb |
|---|---|---|---|---|
| Flown | **13 m** | 201 km/h | | 12.4 m/s |
| As built (climb 8 m/s, pace 0.8 m/s², slowing taken away) | in the ground | 236 km/h | 30 s | 8.3 m/s |
| D10-1 alone | 45 m | 170 km/h | 8 s | 12.5 m/s |
| D10-2 alone | in the ground | 223 km/h | 31 s | 8.6 m/s |
| D10-3 alone | 22 m | 167 km/h | 22 s | 12.1 m/s |
| **Amendment 10 (all three)** | **48 m** | 157 km/h | 7 s | 12.5 m/s |
| Amendment 10, 2000 m of look-ahead (U92) | 50 m | 202 km/h | 4 s | 12.5 m/s |
| Amendment 10 with the weaker aircraft of `ground_line.py` (8 m/s at 200 km/h) | 48 m | 156 km/h | 7 s | 12.5 m/s |
| The same ground at 200 km/h: as built / amendment 10 | 43 m / 55 m | 127 / 169 km/h | 12 s / 4 s | |
| The same ground at 150 km/h: as built / amendment 10 | 49 m / 49 m | 145 / 145 km/h | 3 s / 3 s | |

*Re-run 2026-12-07 at the values built (U95: the climb's ceiling 25 m/s, `ground_perf.py`'s `PERF_CLIMB`; the
table above is at the first cut, 12 m/s, which is now a row of the bench):* card 8b row 10, amendment 10,
**48.3 m** lowest, slowest 186.6 km/h, highest 175.1 m, the floor's need bound 7.0 s, largest climb 17.8 m/s (the
bench's aircraft with height lent), the climb bound at the ceiling; D10-1 alone 48.3 m, 178.5 km/h; with 2000 m
of look-ahead 49.5 m, 209.5 km/h; the same ground at 200 km/h 54.6 m, 175.0 km/h. Amendment 9's toy ground:
150 m ridge at 250 km/h 38.8 m (39.2 at 12 m/s); 15 % flank at 250 km/h 44.6 m; 25 % flank 49.4, 45.4, 43.8 m at
150, 200, 250 km/h; 35 % flank 44.8, 45.0, 44.9 m. The rest as at 12 m/s.

Read with care: D10-1 carries most of it, because a plan that keeps up stops the plan and the floor fighting and
lets the slowing run before lift is short. D10-2 alone does nothing here while the slowing is still taken away.
D10-3 does not show once D10-1 and D10-2 are in on this row; it is kept because the flight shows the mechanism
and nothing else closes it on ground the bench does not have. Card 8's last 39 s read 53 m lowest as built and
with the amendment alike (the data ends before anything is decided there).

| Amendment 9's toy ground, "altitude 50": as built / amendment 10 | Lowest | Slowest |
|---|---|---|
| Flat; rolling ±4 m; the 30 m rise; the 60 m ridge, at 150, 200 and 250 km/h | identical to the metre and the km/h | |
| 150 m ridge, 250 km/h | 41 m / 39 m | 221 / 236 km/h |
| 15 % flank, 250 km/h | 47 m / 45 m | 192 / 216 km/h |
| 25 % flank, 150 / 200 / 250 km/h | 46, 46, in the ground / 50, 45, 45 m | 116, 115, 230 / 150, 149, 147 km/h |
| 35 % flank, 150 / 200 / 250 km/h | 27 m, in the ground, in the ground / 45, 45, 46 m | 100, 147, 241 / 106, 106, 100 km/h |

Two rows read 2 m lower with the amendment (he arrives faster, having climbed more and slowed less); both are
inside the floor's own 10 %. **The 35 % row is not a promise:** the bench gives its aircraft 10 m/s at every
speed down to 100 km/h, which is not measured and which the user says falls away. Where the real limit lies is
card 9 row 3's to measure, and ground past it stays the player's (U93).

*`bench/yaw_collective.py`* fits a nose to card 8 at 150 km/h (t 800 to 960 s, pedals and collective as flown):
the sideslip off rest follows `(0.40 × collective, 0.5 s behind, + 0.07 − pedals) / 0.020` as a second-order
response (the airframe's own damping 1.5 /s, 35 °/s² per 1.0 of pedal taken from amendment 5). 0.67° rms on the
fitted stretch, 2.1° to 2.3° on two held-out stretches whose own swing is 3.1° to 4.3° rms: **it explains about
half.** The ball is the measured one of (2b), centring at a sideslip that moves with the collective. The law's
pedals are then run in closed loop on it, with the collective, the bank and the direction of flight as flown.

| 150 km/h, collective as flown (−0.7 to +0.65) | Sideslip off rest, largest | rms | Nose moves at most, in 10 s |
|---|---|---|---|
| Flown, t 800 to 1060 s / t 1180 to 1360 s | 7.9° / 7.7° | 3.2° / 3.1° | 11.3° / 13.0° |
| As built on the model | 5.6° / 5.0° | 1.9° / 2.5° | 6.2° / 5.1° |
| D10-4 alone (the model's own ratio, 0.40; the ball loop kept) | 4.1° / 5.0° | 1.5° / 2.4° | 4.7° / 6.1° |
| D10-5 alone (0.012, 0.015; pedal table as built) | 1.8° / 1.0° | 0.5° / 0.5° | 3.4° / 2.9° |
| **D10-4 and D10-5** | **1.8° / 0.8°** | 0.3° / 0.2° | **2.4° / 2.2°** |
| The same, the aircraft's ratio 0.32 or 0.48 | 1.8° / 0.8° to 1.2° | 0.3° to 0.5° | 1.9° to 3.0° |
| The same, the torque 3 s behind the collective | 2.1° / 2.3° | 0.8° to 0.9° | 3.5° / 3.7° |
| The same, 36° or 71° of sideslip per 1.0 of pedal; the airframe's damping 0.9 or 2.4 /s | 1.8° / 0.8° | 0.2° to 0.3° | 2.2° to 2.6° |
| With the two still-ball windows (t 1040 to 1135 s): flown | 14.0° | 6.7° | 19.9° |
| As built on the model, the ball standing still as flown / live | 4.8° / 4.8° | 2.3° / 2.0° | 9.5° / 7.9° |
| D10-4 and D10-5 (no ball in the loop) | 4.3° (the start) | 0.8° | 5.2° |

*Re-run 2026-12-07 with the values built (D10-4 0.45 at once, no lag; D10-5 0.012 and 0.015):* 1.8° / 0.8°
largest, 0.4° / 0.4° rms, the nose at most 2.5° / 2.4° in 10 s; with the two still-ball windows 4.3°, 0.9° rms,
5.4°. The same as the D10-4 and D10-5 row above within 0.3°.

Read with care. The model shows the fault at about two thirds of its flown size with the readings live and half
with the ball still, so the numbers with the amendment are a direction, not a forecast. The nose's movement in
the amended rows is mostly the direction of flight as flown (it wandered ±4° because the bank was chasing the
swings), which the bench cannot remove. What the bench does establish: D10-4 alone is not enough while the
pedals follow a ball that moves with the collective; D10-5 is what holds the nose; and it is not sensitive to
the fitted numbers by ±30 %. **Not on this bench: turns.** D10-5's integral is 3 to 4 times the ball's at
150 km/h, and a turn carries 10° to 16° of sideslip. Test (bl) runs amendment 5's turn bench on it before the
build is accepted.

**Tests to add** (real Lua on the toy unless said; sanity only):

- **(bf)** the functions alone: `M.ground_climb` is the routine 8 m/s on flat and on falling ground, the slope
  times the speed on a ramp (as built: at least that; the nearest point, taken 2 s early, asks more), never above
  `climb_sane_max_mps`, the sane-values ceiling (*Superseded 2026-12-07 (U95)*: ~~never above
  `perf_climb_rate_mps`~~); the slowing pace is 0.8 m/s² unless D9-6 holds
  the speed goal flown under the speed flown, and never above `perf_slow_accel_mps2`; sweeping a hill's
  distance from 1000 m to 0 moves each by no more than a set small amount per metre (no edge); a non-finite
  point, speed or height gives the routine ends, never a number of its own.
- **(bg)** the toy gets the recorded ground of card 8b row 10 and a speed that lends height when it slows.
  Counterfactual first, `ground_perf` 0: the lowest height above ground must be under 25 m (flown 13 m), or the
  toy is not showing the fault and the build stops. On: never under 40 m; never slower than 100 km/h (*amendment 12a, 2026-12-08: 135 km/h; re-run and re-pinned by name, 1.22 (11)*); the
  collective never faster than 0.4 /s; rotor RPM never under 88 %; control left never under 0.4; the nose
  inside ±20° and never asked faster than 6 °/s; the largest change of wanted upward acceleration in one second
  under 2.2 m/s² unless the need binds (the plan and the floor no longer fight).
- **(bh)** a goal is not terrain: a commanded 300 m climb and a 150 → 250 → 150 km/h speed change over flat
  ground with `ground_perf` on give the digest of `ground_perf` off. Tests (ax) to (be) over flat ground: no
  result moves. With `ground_perf` 0: the digest of the law of 1.19, bit for bit.
- **(bi)** D10-3: on a flank with the collective at its line and the floor's need bound, the wanted
  deceleration after the sharing equals the one before it; a wanted speed-up still gives all of it; a turn
  still gives.
- **(bj)** the return: after the crest of (bg) the commanded speed is back within 60 s, the speed plan never
  faster than 0.8 m/s² going up, and no descent begins before the crest.
- **(bk)** ground beyond him: a 45 % flank at 150 km/h. The speed goal flown stops at 100 km/h exactly; every
  collective line holds (rotor 88 %, control left 0.4); nothing is non-finite; the law does not hand back by
  itself. It does go under the floor: the test pins that this is flown as U93 says, not prevented.
- **(bl)** the toy's pedal-moved nose (amendment 5) gets the ball of (2b). A collective cycle of ±0.3 over 10 s
  at 150 km/h, heading held: as built the nose must move more than 4° (or the toy is not showing the fault);
  with D10-4 and D10-5 at most 3°. At 200 and 250 km/h: at most 3°, and no worse than as built. Amendment 5's
  turn cases (ad) to (ai) at 150, 200 and 250 km/h with D10-5 on: the nose no more than 1° further past the
  goal than as built, and the pedals never on a stop.
- **(bm)** *Parked 2026-12-07 with D10-6 (U94): not written.* stale readings: the cockpit readings held for 30 s through the cycle of (bl). As built the pedals
  wind by more than 0.1. With D10-6: stale within 0.4 s; no pedal movement from the ball; the nose within 3°;
  while stale the collective never above 0.8 and never rising faster than 0.2 /s; when the readings move again
  no control steps by more than 0.05. A missing or non-finite reading still takes its own path, not this one.
- **(bn)** D10-7: in a steady 5 m/s climb with the ball 0.05 off centre the trim does not move; in level flight
  it learns as in (at) to (aw), unchanged.

**(6) Card 9, and its go**

Same mission and start as card 8 (off Polis, 300 m, 200 km/h, calm, SAU off, bank limit 30°), flown by the main
loop through the debug API with its guard, the user in the cockpit. `feature/bl-b154-one-law` until the one-law
change merges. Rows 0 to 3 over the bay; 4 to 7 on card 8's legs.

| Row | Where and how | Go |
|---|---|---|
| 0 Readings that stand still (a probe, and D10-6) | level at 200 km/h, 300 m, heading held. On the main loop's word the user opens the F10 map for 20 s, returns for 20 s, an outside view for 20 s, returns. Then once more with "altitude 250" given while he is on the map | the trace shows whether and when the cockpit readings stand still (answers 2a's "why"); `ol_stale` rises within 0.4 s each time; the nose within 2° throughout; no control steps on return; while stale the collective at most 0.8 and 0.2 /s. *As built (D10-6 parked, U94): there is no `ol_stale`; if the row is flown at all it reads the cockpit readings and the nose only (the pedals no longer read the ball while the sideslip is live)* |
| 1 The nose at 150 km/h, as built | 150 km/h, heading held: "altitude 200", "altitude 300", "altitude 200", each given as the last arrives; `k_slip_pedal` and `k_slip_pedal_p` 0, `rho_d` as it was | not judged: the largest nose movement in 10 s is printed (expected 8° to 13°, as on card 8). If it is under 4°, the sea does not show the fault and row 4 is the test |
| 2 The same with the amendment | the same three commands, D10-4 and D10-5 on | **the nose never more than 3° from its heading and never moving more than 4° in 10 s** ("a few degrees"); the ball's largest offset printed (U96); pedals never on a stop |
| 2b Turns | 90° left and right at 150 km/h, 30° and 90° at 200 and 250 km/h | card 7's go, unchanged: no more than 2° past (U79), no swing back; if a turn is worse than card 7, `k_slip_pedal` is halved in flight and the row repeated |
| 3 What the collective gives, by speed (a measurement) | from 300 m: "altitude 900" at 100, 140, 200 and 250 km/h with the height row's climb set to 12 m/s by hand for this row | not judged: the steady climb rate, the collective, rotor RPM and what bounded it, printed per speed. This is the climb D9-6 and the bench should use |
| 4 Card 8's row 4 again | leg S, heading 180°, 150 km/h, "altitude 100", coast to the top | card 8's go for the height; **the nose within 4° of its heading throughout** |
| 5 Card 8's row 10 again | leg E as flown on card 8b: 250 km/h, "altitude 60", the same descent toward the slope | **never under 40 m**; the slowing at its performance pace at least 15 s before the crest; never slower than 100 km/h; collective never faster than 0.4 /s; control left never under 0.4; rotor RPM never under 88 %; 250 km/h back within 60 s of the ground levelling. Printed: the share of the performance end used (climb and pace), seconds the floor's need was bound (card 8b: collective at its top 17 s) |
| 6 The same at 200 km/h | leg E, 200 km/h, "altitude 60" | never under 45 m |
| 7 Card 8's row 11, the mountain side (optional, last, hand on the controls) | leg M, heading 105°, 150 km/h, "altitude 100", look-ahead 2000 m (U92) | never under 45 m where the ground is one he can climb at 100 km/h; where it is not, the user takes over, and the trace shows the speed at 100 km/h and the collective at its lines before he did: all Petrovich has was in use (U93) |

A row fails outright as on card 8 (a collective movement faster than 0.4 /s; control left under 0.4), and on a
nose rate asked beyond 6 °/s.

**(7) How D10-0 sits against the parked flight modes**

The parked item (smooth, normal, performance: *"how fast the transitions to set goals should"* be; margins, not
fixed limits; hover always smooth) is about **how firmly a commanded change is flown**. D10-0 does not build it
and does not pre-empt it. It introduces the one thing both need: a value with a named routine end and a named
performance end. When the flight modes are designed, a mode becomes the choice of the *routine* end for
commanded changes (smooth lower, performance at the performance end), and ground keeps doing what it does here:
moving from whatever the mode's end is toward the performance end as far as the ground needs. Two values have
ends today (the climb bound, the slowing pace); the modes item will name the others (the collective's use of
its pace, the bank, the speed-up). **U97** asks whether that reading is the user's.

**(8) Amendment 10a (2026-12-07): how the ball teaches the sideslip at rest, now that the pedals steer on the
sideslip**

Architect pass on `feature/bl-b154-one-law` at `98b108cc`. Design only; no law code is changed by this pass.
Numbers are marked **measured** (traces of cards 1 to 8b, read by the scripts named in (8f)), **toy** (a
scratch copy of the law with `bench/candidate-amendment10a.diff` applied, on `tests/one_law_toy.lua`),
**existing** or **first cut**.

**(8a) The gap, checked in the code.** `step_steered` moves the trim toward `sideslip − function` only while
`M.beta_at_rest` holds, and that asks for the ball within `beta_rest_ball` 0.01 of its centre. That rule was
right while the pedals drove the ball to its centre. With D10-5 the pedals drive the sideslip to the law's own
sideslip at rest instead, so: with the trim wrong, the ball sits off centre and the gate never opens; with the
trim right, the sideslip already is the target. Nothing is ever learnt. **Toy, as built:** a trim 4.3° wrong
ends at 3.25° against 7.3° after 70 s, the ball 0.061 off centre in level flight (at 200 km/h: 4.3° wrong ends
4.0° wrong, the ball 0.088 off). That is the ball off centre in level flight, which U96 (a) accepted only in a
climb or a descent.

**(8b) D10-8: in level flight the ball's offset, turned into degrees, says where the ball would centre; the
trim follows that.** The implementer's direction is taken. In `step_steered`, with `slip_pedals` on:

```
g         = ball_per_deg_k × V²                 ball per degree; V the IAS in km/h inside
                                                beta_rest_v_lo_kmh .. beta_rest_v_hi_kmh (150 .. 320, existing)
centred   = clamp( sideslip − (ball − ball_centre) / g , ±beta_max_deg )
                                                the sideslip at which the ball would be centred now
want      = (centred − function − trim) × dt / beta_rest_tau_s            (5 s, existing)
trim     += clamp( want , ± beta_rest_rate_deg_s × dt )
```

only while **all** of these hold (otherwise the trim holds):

| Condition | From |
|---|---|
| the nose's turn rate and the heading plan's rate under `turn_settle_deg_s` 0.3 °/s; bank under `takeover_level_bank_deg` 5° | D5-3, unchanged: no learning in a turn or a roll-out |
| the height plan's rate and the vertical speed under `beta_rest_vs_mps` 1.0 m/s; the collective within `beta_rest_c_still` 0.01 of its lagged value | D10-7, unchanged: no learning in a climb or a descent |
| sideslip, speed and ball all finite | a missing or non-finite one of them: the trim holds, as for a missing speed today |
| **the ball's reading changed within the last `beta_rest_ball_live_s` 0.6 s** | new, see (8d) |

The condition "the ball within `beta_rest_ball` of its centre" is **removed from the learner** (it is the dead
zone of (8a)); it stays for the take (D8-3, U87: a take with the ball out starts the trim at 0, unchanged) and
for `slip_pedals` 0. Sign, checked in the code: a ball above its centre asks for right pedal in the ball term
and a sideslip above rest asks for right pedal in D10-5, so a ball above its centre means the sideslip is above
the centred one, and the offset is subtracted. *Decision REVISED (1.18 (3) D8-2, 1.20 D10-7): with the pedals
on the sideslip the trim follows the ball-centred sideslip, not the sideslip flown; the gate keeps every
condition but the ball's.*

**Why this cannot fight D10-5.** They are two loops in a row, not two loops on one quantity. D10-5 moves the
**sideslip** to the sideslip at rest (pedals, within a few seconds). D10-8 moves the **sideslip at rest** to the
ball-centred sideslip, which is a fact about the aircraft and does not depend on where the pedals hold the
sideslip: if the pedals move the sideslip 1°, the ball moves `g` and `centred` stays where it was. So with `g`
exact there is no loop through the pedals at all, only a 5 s filter on a measurement. With `g` wrong by a
factor, `centred` leans toward the sideslip flown and the learning takes 5 s divided by that factor; the place
it ends is the same, because it stops only where the ball is centred. **Toy, the aircraft's ball per degree
against the law's, a trim 4.3° wrong at 150 km/h:** ×0.31: within 0.5° after 48 s; ×0.63: 23.5 s; ×0.84:
17.5 s; ×1.15 (the toy as it is): 13.2 s; ×1.84: 10.9 s; ×3.1: 14.1 s; ×5.0: 15.2 s. No swing in any of them
(the nose moves at most 1.1° inside 10 s). The rate bound is what keeps the fast end calm.

**(8c) Ball per degree as a function of speed: `g = 5.8e-7 × V²`** (V in km/h; ball per degree).

| Speed | Measured (1.20 (2b), 1.15) | The function | Residual | Re-read in this pass |
|---|---|---|---|---|
| 150 km/h | 0.0082 to 0.011 | 0.0131 | +0.0049 to +0.0021 | level, yaw-quiet rows: 0.0085 to 0.0091 (the same method). From changes over 1.5 s: 0.012 to 0.026 by card (the pedals' own side force is in it) |
| 200 km/h | 0.022 | 0.0232 | +0.0012 | from changes over 1.5 s: 0.026 |
| 250 km/h | 0.039 | 0.0363 | −0.0027 | from changes over 1.5 s: 0.041 |

One number, least squares through the origin on the three measured values. The form is the physics the plan
already names (*"it goes with the dynamic pressure"*): the ball reads side force over weight, and the
fuselage's side force per degree goes with V². A line `7.7e-7 × V² − 0.0091` meets all three points exactly
and was **not** taken: two numbers on three points, and it reads zero at 109 km/h and negative below. The
largest residual is at 150 km/h, on the side that makes `g` too large, which is the slow, calm side of (8b)
(×0.63 to ×0.84). And the residual does not move the result: **replayed over the flown traces** (cards 3 to
8b, rows inside the gate, 149 701 of them) both forms give the same trim to learn, median −0.04° at 150 km/h,
−0.50° at 200 km/h, +0.14° at 250 km/h, 80 % of rows within ±0.35° of that. The replay is valid open loop
because `centred` is the aircraft's, whatever loop flew it; what it cannot show is the closed loop, which is
the toy's job. Below 150 km/h and above 320 km/h the function holds its end value, as the sideslip function
does; below 150 km/h that makes `g` too large again (slow side).

**(8d) Sane values.**

- **A ball that stands still teaches nothing.** D10-6 is parked (U94) and stays parked. But this is the one
  place where 10a reads the ball again, and a ball frozen off centre is the worst input it could get: the
  pedals hold the sideslip at rest, the frozen offset keeps saying "further", and the trim runs away. **Toy,
  one-step loop, the ball standing 0.095 off centre for 27 s (card 8's second window):** the trim moves 0.30°
  with the check, 13.5° without it, 26.6° without it and without the rate bound. So the learner alone asks
  that the ball's reading changed within the last 0.6 s. **Measured:** in 12 534 s of one-law flight (cards 1
  to 8b) a live ball never read the same value for longer than 0.47 s; the frozen windows were 1.2 s, 2.0 s,
  9.5 s, 27 s and 77 s. A dead-steady live ball can trip the check only when it is not moving at all, which is
  when there is nothing to learn. Not live at the take until the reading first changes. This is not D10-6
  (no control position, no RPM, no collective bound): two stored numbers for one reader.
- **The trim moves at most `beta_rest_rate_deg_s` 0.5 °/s.** A learnt value has no business moving the nose's
  target faster. Toy: 4.3° learnt in 13.2 s, 7.3° in 20.1 s (without the bound 11.7 s and 14.6 s; the law of
  1.19: 16.9 s and 24.6 s).
- **`centred` is bounded to ±`beta_max_deg` 20°**, as the sideslip itself is, so the sideslip at rest stays
  inside what it could reach before.
- **Non-finite:** a non-finite ball is "not live" and teaches nothing; a non-finite speed gives no `g` and the
  trim holds; a `ball_per_deg_k` that is 0, negative or non-finite gives the learner as built (the off value).
  No value is parsed from outside the process; none of the three goes on the in-flight list (the place the
  learning ends does not depend on them).
- **No learning in a climb, a descent or a turn:** the gate's other conditions are untouched. **Toy, (bl)'s
  collective cycle at 150 km/h with card 8's ball (40 m up and back every 10 s, 80 s):** the trim does not
  move (0.00°), the nose and the ball exactly as built; with D10-7's two conditions taken out as a
  counterfactual the trim wanders −1.5° to +1.0°. So U96 (a) holds as answered: off centre in a climb or a
  descent, back to centre in level flight, and now it does come back.

| Value | First value | Range | Where the number comes from | Off |
|---|---|---|---|---|
| `ball_per_deg_k` | 5.8e-7 ball per degree per (km/h)² | 3e-7 to 1.2e-6 | measured: 0.0082, 0.022, 0.039 at 150, 200, 250 km/h, least squares through the origin | 0: the learner as built |
| `beta_rest_rate_deg_s` | 0.5 °/s | 0.1 to 1.5 | first cut; toy (above) | a large value: no bound |
| `beta_rest_ball_live_s` | 0.6 s | 0.5 to 1.0 | measured: longest live stand-still 0.47 s, shortest frozen window 1.2 s | 0: no check |

Existing constants searched first (`grep` of `flight_profile.lua` for `ball`, `beta_rest`, `stale`, `live`,
`rate_deg_s`): `beta_rest_tau_s`, `beta_rest_v_lo_kmh`, `beta_rest_v_hi_kmh`, `beta_max_deg`,
`beta_rest_vs_mps`, `beta_rest_c_still`, `turn_settle_deg_s`, `ball_centre` are reused; `beta_rest_ball`
keeps the take; no existing constant governs ball per degree, a bound on the trim's rate, or a live reading
(`cockpit_stale_s` is in the plan only, parked). aircraft-layer has no tuning loader; they are declared in the
`one_law` block with range and source, as the rest are.

State: two new fields, `ball_seen` and `ball_age`. The state is built in one place (`init_at_take`:
`ball_seen` the ball at the take, `ball_age` = `beta_rest_ball_live_s`, so not live) and copied whole by
`update`; no other construction site (`grep` of `beta_age`, which has the same life). Trace: `ol_ball_deg`,
the ball's offset in degrees while the gate is open, missing otherwise.

**(8e) Tests.** The scratch candidate against the whole bench (481 cases beside the 15 that are expected failures for other
reasons; not the repo's law): 462 pass as they are.

- **(ap), (aq): the five strict xfails pass**, untouched: the marks and `_D10_TRIM_XFAIL` come off. (ap)
  7.3°, 1.7°, 0.0°: nose on the goal, learnt 7.300, 1.700, 0.000. (aq) from 3.0° and 0.0°: nose inside 1°
  from 0 s and 3.4 s, learnt 7.300. Deleting D10-8 from the candidate is the law as built, where they fail:
  that is their mutation check.
- **Fourteen one-step cases need their inputs restated, not the law changed.** They hold every reading
  constant, so the ball reads as standing still, or they expect more than 0.5 °/s: (at) ×4, (av) ×4, (aq)
  "never moves while the gate is shut" ×4, (bn), `test_the_sideslip_at_rest_follows_only_at_rest`. Give the
  bench one helper for a live ball (the last digit alternating each step) and state the open arm's expected
  movement with the rate bound. The cases that put the ball 0.02 off centre and expect a shut gate ((ah) ×2,
  (aq) ×2, (av) ×1; (ah) passes on the candidate only because its constant ball reads as standing still) pin
  the gate of 1.19: run them with `slip_pedals` 0, where that gate still is.
  `test_bl_the_pedals_close_on_the_sideslip_off_rest_in_degrees` and
  `test_the_in_band_flag_reads_the_nose_not_the_steered_heading` hold a ball off centre for other reasons;
  with a live ball the trim would move under them, so they keep a constant ball (stale, as today) and say so.
- **New, (bo):** (1) one step with a live ball 0.02 above centre at 200 km/h moves the trim down by
  `0.02 / g × dt / 5`, and the same with the gain doubled moves it twice as far, read from `beta_trim`
  **and** from the pedal command two steps on (the lesson of this stage: a field the law computes is not a
  term that reaches the command); (2) a ball standing still 0.095 off centre moves the trim no more than
  0.31° in 27 s; (3) the toy with its ball per degree ×0.31 and ×5.0 learns 4.3° inside 50 s with no nose
  movement over 2° in 10 s; (4) the collective cycle: the trim moves less than 0.05° with the gate, more than
  0.5° with `beta_rest_vs_mps` and `beta_rest_c_still` set large; (5) a 30° turn started with the trim 3°
  wrong: the trim does not move while the bank is over 5°; (6) NaN and infinite ball and speed: the trim
  holds; (7) `ball_per_deg_k` 0 is the law as built, digest-pinned beside `slip_pedals` 0.

**(8f) Kept from this pass** (`plans/flight-law-one-law/bench/`): `candidate-amendment10a.diff` (the scratch
candidate; a sketch for the bench, not the build), `trim_from_ball.lua` (every toy number above),
`ball_per_degree.py`, `ball_live.py`, `trim_replay_rows.py` with `trim_replay.py` (the measured numbers).
The repo's own pytest bench was run on a scratch copy pointed at the candidate, never on the repo's law.

**(8g) Card 9.** No new flying; three read-outs on rows already there, and one go added to row 2:

| Row | Added |
|---|---|
| 0 (readings that stand still, if flown) | the trim moves no more than 0.3° in each window |
| 2 (the three height changes at 150 km/h) | **in each level stretch the ball is back within 0.01 of its centre inside 30 s**; the trim does not change by more than 0.1° across a climb or a descent; the trim printed per level stretch (expected −0.5° to +0.2° from the replay; over 1.5° either way is reported, not failed) |
| 2b (turns) | the trim before and after each turn, printed |

**Not decided here, and no decision needed from the user:** U96 (a) stands and is what this delivers. If the
ball off centre *in a climb* turns out to bother in the cockpit, U96 (b) is still "one function added to the
sideslip at rest", and D10-8 would then learn that function's level-flight end with no change.

**1.21 Amendment 11 (2026-12-08): the link to body-layer lost hands back** *(main loop, from the user's words;
no design choice beyond the threshold's home)*

The user, 2026-12-08: *"Additional hand back rule: if connection to body layer is lost (for more than ~5 s),
hand back immediately."*

**Why it needs code, not only the main loop.** Read in `flight_control.lua`: body-layer's `flight_lease`
arrives every poll and refreshes `fc_arm_last_t`, but that freshness gates only the arm and the take
(`arm_lease_s` 3.0 s). Once a take is active nothing reads it, so with the link gone he flies on with goals
nobody can change and a hand-back nobody can send. Card 8 flight 1 is the case: the data stopped at t 1728.8 s
with Windows' network lost, and he flew on, unseen, until the aircraft was lost. A hand-back sent from the Mac
travels the same lost link, so the rule has to live on the Windows side.

*D11-1. No lease for 5 s hands back.* While a take is active (either law), if `t - fc_arm_last_t` exceeds
`link_lost_handback_s` (default **5.0 s**, the user's "~5 s"; bounds 2.0 to 30.0 s, a settable `fc_limits`
value beside `arm_lease_s`), he hands back that frame through the existing `release_take`, with the release
reason `"link_lost"`. A take with no lease ever seen (`fc_arm_last_t` nil) counts as lost. Model time, as
`arm_lease_s` already uses. Model time keeps running in a pause (measured, `plans/aircraft-layer/implementation.md`), and so does the lease channel, so both sides of the age move together and a pause does not hand back.

- The urgent line ("You have controls!") is body-layer's and cannot be heard with the link down; the release
  reason is still set, so it is in the Windows trace and in the status once the link returns. Said here so
  nobody expects to hear it.
- Not part of the four attitude hand-backs (2.3, U71/U73); it is the take's own precondition (the lease) held
  for the whole take instead of only at its start.
- The main loop also hands back by command when the trace stops for more than 5 s on a debug flight; that is
  the belt to this rule's braces, and it does nothing when the link is what failed.

Tests: a take with the lease refreshed stays active past 5 s; the lease stopped at t hands back at t + 5 s
plus one frame, not before, with `"link_lost"`; nil lease hands back; the bound is clamped; today's law and
the one law both. Card: no flying needed; a flight that loses the link shows it.

**1.22 Amendment 12 (2026-12-08): the pedals at their stop bound the collective, and the rotor line's take-back becomes the user's stepped rule**

**Revised the same day (amendment 12a, architect pass at `25cc67fb`): the user's decision, in force, is (8) to
(13) below.** The finding of (1) and the constants of (2) stand. The two protections, (3) and (4) with their
tests (5), card (6), risks and fields (7), are **parked, not built**. The user, verbatim, on (1): *"The root
cause seems to be max climb at 100 km/h. Solution: speed 130-140 km/h. Then maybe neither protection law is
needed."*; and to the main loop's proposals: *"proposal 1 and 2 accepted / option A"*
(`docs/acceptance/2026-12-07-bl-b154-card9-flight.md`). Proposal 1: the ground's slow-down stops at 135 km/h,
not 100 km/h. Proposal 2: both protections parked. Option A: flying a commanded speed under 130 km/h when the
ground asks for a full climb, he speeds up to about 135 km/h for the climb and returns after.

Architect pass on `feature/bl-b154-one-law` at `0957c7c0`. Design only; no law code is changed by this pass.
Numbers are marked **measured** (card 9c and 9d traces, read by `bench/rotor_steps.py`), **stand-in** (the same
script's first-order rotor, closed loop), **existing**, **the user** or **first cut**. Collective positions are in
the law's own sense, +1.0 the top (the trace's `out_collective` is the inverse); "travel" is the full 2.0.

The user, 2026-12-08, on the 100 km/h break-offs of card 9c, quoting the main loop's *"The rotor protection took
collective away hard, down to about a third."*: *"that is too aggressive collective lowering. I'd lower it by
about 20% then recheck if RPM recovers. If not, another 20% down and recheck."*; then *"20% or collective travel.
check: - 1 s: RPM no longer falling - 2 s: RPM stable or rising - 3 s: RPM rising. if any of those checks fail,
lower 20% more."*; on the rotor still falling: *"if it keeps falling even with lowered collective we have an
engine out -> out of scope."*; on giving it back: *"this must be gradual. Since the used value caused RPM drop,
raise gradually to find sustainable collective value."*; on the too-high value: *"clear that value once the
current climb ends. RPM drop is speed and engine state dependent, so one value would be incorrect later."*;
*""climb ends" could be something like VSI <= +3 m/s (or some ohter value) when not in hover."*

**(1) What the trace shows: the rotor line did not take the collective away. The pedals ran out, and the
control-left line did**

The sentence the user answered was wrong, and it was the main loop's reading, not the user's. Read from the
trace (`ol_lim` names the line that bounds the collective at each step):

| Break-off (100 km/h, climbing 10 to 12 m/s, collective at its top) | Taken back by the rotor line | Taken back by the control-left line | Lowest collective | Nose off heading | Sideslip | Bank | Sink |
|---|---|---|---|---|---|---|---|
| t 160 to 182 s | 0 (it allowed a raise of 0.155 /s throughout: rotor steady at 88.39 %) | 0.89 (45 % of travel) | +0.38 | 47° | 58° | 30° | 6.2 m/s |
| t 186 to 203 s | 0.17 (9 %) | 0.82 (41 %) | +0.10 | 54° | 70° | 29° | 5.9 m/s |
| t 205 to 225 s | 0.22 (11 %) | 0.86 (43 %) | +0.15 | 57° | 63° | 31° | 9.0 m/s |

All **measured**. The rotor line never took more than 11 % of the travel; the rule the user gave takes 20 % a
step. The deep take-back was the other line, and it was right to act: by then the aircraft was out of yaw
control. The chain, first break-off:

- **t 158.8 s:** the pedal written passes 0.90 as the collective reaches its top. Rotor 89.6 % and falling.
- **t 161.6 s:** the pedal is on its stop (written 1.00; the cockpit shows 0.67, the largest it shows anywhere
  on both flights). Rotor 88.7 %. It stays on the stop for 13 s. With the rotor at 88 % the tail rotor has less
  to give, and at 100 km/h the fin carries little: the sideslip at rest was already 18°.
- **t 165.6 s:** the nose is 5° left of its heading and going. Nothing bounds the collective for it: **control
  left is measured on the stick and the roll stick only** (`control_left_all`: `min(left_pitch, left_roll)`).
  1.8 designed `left = min(left_pitch, left_roll, left_yaw)` with the yaw part "near hover", Stage 7; it is not
  built, and this is the first flight that needed it above hover.
- **t 172.0 s:** the sideslip is 37°, the law banks to hold the track (the bank steers the nose plus the
  sideslip, D4-2), the roll stick runs toward its stop, roll's control left falls under 0.4 and the control-left
  line lowers the collective at up to 0.35 /s for 5 s. That is the 0.89.
- **Why the nose rose and he sank:** he was sliding sideways (at t 199 s the ground speed was 140 km/h, 36 m/s of
  it sideways, sideslip 70°), so the speed read 125 to 138 km/h against a goal of 100. The speed plan asked for
  3 m/s² of slowing and the nose went 12° to 17° up. With the collective's ceiling coming down, lift was short
  (`ol_n_av` 0.58 to 0.9), and the sharing gave up the whole climb (`ol_a_u` 0.0, `ol_share` 1.0) and kept the
  slowing. A nose-up while flying sideways slows nothing. Both follow from the lost yaw; neither is a fault of
  its own on this evidence.
- **Why it cycled:** as the rotor came back (96 %) the pedals came off the stop, the nose swung back through its
  heading at up to 23 °/s, and the collective went straight back to its top at 0.4 /s (t 210.9 to 214.0 s: from
  +0.79 to the top in 3.1 s, the rotor line free at 88.6 % and rising). The rotor was back at 88.2 % 2.6 s later.
- **The other speeds:** at 140, 200 and 250 km/h the pedal was never above 0.59, 0.64 and 0.59, the sideslip
  never above 11°, and the rotor sat at 88.5 % to 89.6 % with the collective at its top without hunting (the
  rotor line took 0, 0.16 and 0.05 in the whole climb). Card 9d, 138 km/h: pedal 0.81 at most, rotor 89.2 %.

So this amendment has two parts. **D12-1 is what stops the break-offs. D12-2 to D12-6 are the user's rule**, on
the line it was meant for; on card 9c it would have changed the second and third break-off only at their start
and not their cause. The rule still earns its place for a reason the trace does show: today's line gives the
collective straight back at the full pace, into the same sag.

**(2) What already governs this (step 3a)**

`k_rpm` 0.4 /s per %, `rpm_zero_pct` 88 %, `t_rpm_s` 1.0 s, the engine factor on the raise side
(`eng_ref_pct`, `eng_span_pct`, `f_max`), `c_pace` 0.4 /s, `t_av_s` 1.0 s, `rpm_rate_window_s` 0.4 s,
`rpm_rate_bound_pct_s` 5 %/s, `limits.rotor_rpm_floor_pct` 85 % (the generator trip), `k_left` 2.0 /s and
`left_zero` 0.4, `pedal_rate_max` 0.8 /s, `handback_yaw_rate_deg_s` 40 °/s for 2 s (it did not fire: the nose
turned at about 23 °/s at most). Today's law has its own `rotor_rpm_warning_pct` and ease rate; untouched. No
existing constant holds a pedal bound on the collective, a step size, a check time or a give-back pace. D10-6
(cockpit readings that stand still) is parked; (4) says what the hold does with a reading that does not move.

**(3) The pedal line (D12-1)** *Parked 2026-12-08 (amendment 12a; the user: "Then maybe neither protection law is needed."; "proposal 1 and 2 accepted"): not built. The text is kept as written so a later card can take it up.*

*D12-1. The pedals' remaining travel is a line on the collective, like the three it has.* A raise needs right
pedal (D10-4: 0.45 per 1.0); with no right pedal left a raise can only turn the nose.

```
pedal_left = 1 - pedal command, on the side a raise pushes it (right)      (1.0 = half the travel)
line_ped   = clamp( k_ped * (pedal_left - ped_zero), -c_pace, +c_pace )
```

`ped_zero` **0.10**, `k_ped` **4.0 /s** (**first cuts**; ranges 0.05 to 0.2, 2 to 8): the collective is free
with the pedal at 0.80 or less, may not rise with it at 0.90, and comes down at the full 0.4 /s with it on the
stop. It is one more entry in `M.collective_rates`' lines; the smallest bounds the raise, `ol_lim` reads `ped`.
It is the plan's own `left_yaw` in the only form the law at speed can compute (the pedals are not in the solve
and have no cell at speed, 1.7); Stage 7 replaces it with the cell form when the hover law is built.

- One-sided, and said why: with the left pedal on its stop a lower collective asks for more left pedal, so that
  side gives no line.
- "Lift available" reads it through the same ceiling as the other lines; nothing else in the law knows it.
- The pedal command missing or non-finite: the line is 0 (no raise), as `line_left` does for a missing `left`.
- **Measured, open loop:** on the first break-off the line asks the collective down from t 158.8 s, 6.8 s
  before the nose was 5° off and 13.2 s before the control-left line spoke. On every other climb of cards 9c
  and 9d it is at the full pace throughout (pedal 0.81 at most). What collective it settles at, at 100 km/h, is
  **not known**: no fitted nose exists under 150 km/h. Card 10 row 1 measures it.
- At 100 km/h he will therefore climb with the collective a little under its top and slower than card 9c's
  12 m/s. That is the aircraft's climb at that speed with the nose held; 140 km/h stays the best-climb speed.

**(4) The stepped hold (D12-2 to D12-6)** *Parked 2026-12-08 (amendment 12a; the user: "Then maybe neither protection law is needed."; "proposal 1 and 2 accepted"): not built. The text is kept as written so a later card can take it up.*

```mermaid
stateDiagram-v2
  [*] --> Free
  Free --> Lowering: rotor 1 s ahead under 88 % and falling<br/>mark = collective now, hold = mark less 20 % of travel
  Lowering --> Checking: collective has reached the hold (0.4 /s, about 1 s)
  Checking --> Lowering: a check fails (1 s falling, 2 s falling,<br/>3 s neither rising nor back at 89 %)<br/>hold = hold less 20 %
  Checking --> GivingBack: all three pass
  GivingBack --> Lowering: sags again (under 88 % ahead and falling)<br/>mark = the lower of mark and collective now
  GivingBack --> Free: hold back at the top,<br/>or the collective 0.05 under the hold for 2 s
  note right of GivingBack: hold rises slowly while the rotor<br/>1 s ahead is above 89 %; slower near the mark<br/>the mark is forgotten when the climb ends<br/>(vertical speed 3 m/s or less for 2 s)
```

*D12-2. A sag orders a step, not a rate.* When the rotor RPM 1 s ahead (**existing** look-ahead) is under
`rpm_zero_pct` 88 % and the RPM is falling, the law records the collective it has as the **mark** and sets a
**hold**: a ceiling on the collective at the mark less `rpm_step` **0.4** (20 % of travel, **the user**; range
0.2 to 0.6). The hold is one more line: `line_hold = clamp((hold − collective) / step time, −c_pace, +c_pace)`,
so the collective goes to it at its own 0.4 /s (1 s for a step; *"gradual collective movements"*, U69, stands)
and `ol_lim` reads `rpm_hold`. The rotor line's raise side (the slowing toward 88 % and the engine factor) is
unchanged; its lowering side no longer moves the collective while `rpm_steps` is on. The trigger adds "and
falling" to today's zero because the rotor was **measured** steady at 88.39 % for 10 s with the collective at
its top: a level a hair over the line is not a sag.

*D12-3. The three checks, on a clock that starts when the collective has arrived.* **Measured**: after a
lowering begins the rotor stops falling in 1.3 to 1.6 s and rises after 1.6 to 1.7 s, with 8 % to 10 % of the
travel taken; so a clock started at the order would fail the first check on a rotor that is answering. From
arrival: at **1 s** and at **2 s** the RPM's rate must be at or above −`rpm_still_pct_s`; at **3 s** it must be
above +`rpm_still_pct_s`, **or** the RPM must be back at `rpm_clear_pct` or more (a recovered rotor that has
stopped rising has passed). `rpm_still_pct_s` **0.1 %/s** (**measured**: a steady rotor's rate stays inside
0.07 %/s; a recovery runs at 0.5 to 2.3 %/s), `rpm_clear_pct` **89 %** (**existing**: where today's line is at
its full pace). Any failed check lowers the hold by another `rpm_step` and the clock starts again on arrival.
Both readings of the user's words are asked as **U100**.

- A check is not judged while the RPM or its rate is missing (the existing `rpm_missing` path holds the
  collective), nor when the RPM reads bit for bit what it read when the step was ordered although the collective
  has moved by the step: a reading that stands still is not a reading (card 8), and without this a frozen
  cockpit would walk the collective to its lower stop one step every 4 s. The hold stays where it is until the
  reading moves.

*D12-4. Where the steps stop, and the first rank.* The steps stop at the collective's lower travel stop, five
steps from the top; there the hold stays and the checks stop. A rotor that keeps falling with the collective
lowered is an engine out, and that is out of scope (**the user**): no engine-out path, no added hand-back, no
spoken line. What stays is the sane-values bound on the rule's own patience: with the RPM at or under
`limits.rotor_rpm_floor_pct` + 1 % (86 %, **existing** limit, **first-cut** margin) a pending check fails at
once instead of waiting for its second. In its first second a step lowers as fast as today's line can (0.4 /s);
after that the rule is slower than the line it replaces (0.4 per 2 s at its quickest), and this bound is what
keeps that from costing the generator. Every value written stays inside the travel and the pace; the floor's
need still ranks under the rotor (limits before protection).

*D12-5. Giving it back: a slow raise that stops where the rotor holds.* After the third check the hold rises:

```
give = clamp( k_rpm * (RPM 1 s ahead - rpm_clear_pct), 0, rpm_give_per_s * near ) / engine factor
near = clamp( (mark - hold) / rpm_step, rpm_give_near, 1 )            (1 when the mark is forgotten)
```

`rpm_give_per_s` **0.04 /s** (2 % of travel a second: **first cut**, range 0.01 to 0.1), `rpm_give_near`
**0.25** (**first cut**). So one step comes back in about 24 s if the rotor allows all of it, the last tenth at
0.01 /s; and the raise stops by itself where the rotor 1 s ahead reads 89 %, 1 % clear of the trigger. That
collective is the sustainable one, found by the rotor's own reading, and it moves with speed and engine state
because nothing of it is stored. Past the mark the raise continues at the near pace for as long as the rotor
holds 89 %. A new sag while giving back (under 88 % ahead and falling) is a new step from where the collective
is, and the mark becomes the lower of the two. The hold ends when it is back at the top, or when the collective
has been 0.05 or more under it for 2 s (the law no longer wants what it bounds).

*D12-6. The mark lives for the present climb.* The mark is forgotten when the vertical speed has been at or
under `rpm_climb_end_vs_mps` **3.0 m/s** (**the user**, *"or some other value"*; range 1 to 5) for
`rpm_climb_end_s` **2.0 s** (**first cut**: a step can itself dip the climb for a moment). Forgetting the mark
changes only the give-back's pace near it; the hold, if one stands, keeps rising on the rotor's reading.
*"When not in hover"*: the one law does not fly under 100 km/h (`min_take_ias_kmh`, U66), so the condition is
always met today. When Stage 7 brings hover in, a vertical speed under 3 m/s is the normal state there and this
reading would forget the mark at once; Stage 7 gives the hover its own reading (the hold's own end, D12-5) and
this one applies above the hover blend only.

*(Parked 2026-12-08 with D12-1 to D12-6: neither switch, value, in-flight key nor trace field of this paragraph is built.)* *D12-7. Two switches.* `one_law.ped_line` (1) and `one_law.rpm_steps` (1); both 0 is the law of 1.21, digest
pinned. Each alone is flyable. In-flight keys: `ped_line`, `k_ped`, `ped_zero`, `rpm_steps`, `rpm_step`,
`rpm_give_per_s`, `rpm_climb_end_vs_mps`, each bounded in `ONE_LAW_KEYS`, a non-finite value refused there.
Trace: `ol_line_ped`, `ol_rh_hold`, `ol_rh_mark`, `ol_rh_steps`, `ol_rh_chk` (checks passed), and `ol_lim`
gains `ped` and `rpm_hold`.

**How it sits with "one law, no per-case rules" and "functions over tables".** The pedal line and the give-back
are functions of a reading. The step and its three timed checks are not: they are a small rule with a clock,
the user's own technique, taken as given. It departs from the one-law shape in that one place and nowhere else,
because it enters as a line on the collective, the same door as every protection (*"protections are inputs"*);
the height plan, the sharing and the sticks do not know it exists.

**Stand-in, closed loop** (a rotor holding 89 % at the top, 13 % per 1.0 of collective, following in 2 s; it
knows nothing of speed or the engines, so read the order of events, not the sizes):

| The rotor the engines can hold falls by | Steps | Lowest collective | Lowest rotor | After 60 s |
|---|---|---|---|---|
| 0.5 % (card 9c's steady 88.5 %) | 0 | +1.00 | 88.5 % | at the top, as flown |
| 2 % | 1 | +0.60 | 88.6 % | +0.86 at 88.8 % (89 % is held at +0.85) |
| 4 % | 1 | +0.60 | 88.2 % | +0.71 at 88.7 % (+0.69) |
| 6 % | 2 (the third check failed: steady at 88.1 %) | +0.20 | 87.5 % | +0.56 at 88.7 % (+0.54) |

The same script found two faults in the first draft of the rule, both corrected above: a sag "again" judged on
level alone stepped a rotor that was rising, and a third check that asked only for "rising" stepped a rotor
that had recovered and levelled.

**(5) Affected files, tests** *Parked 2026-12-08 (amendment 12a; the user: "Then maybe neither protection law is needed."; "proposal 1 and 2 accepted"): not built. The text is kept as written so a later card can take it up.* *The files and tests in force are in (11); the letters (bp) to (bw) stay with the parked tests.*

- `flight_law_one.lua`: `M.line_ped`; `M.rotor_hold` (one pure step function: state in, state and `line_hold`
  out); `M.collective_rates` takes both; `init_at_take` seeds the hold's fields; the trace line.
- `flight_profile.lua` (`one_law`: the constants above, each with its source); `debug_api.lua`
  (`ONE_LAW_KEYS`); `tests/one_law_toy.lua` (two options, off by default: `tail`, the pedal a collective needs
  growing as the rotor falls and with less speed, so the pedal can reach its stop; `rpm_sag`, the rotor the
  engines hold, by collective); `tests/test_flight_law_one_lua.py`; `tools/replay_one_law.py` (per climb: the
  pedal's largest value, seconds at 0.90 or more, the collective taken back by each line, steps and the hold);
  `aircraft-layer/CLAUDE.md` (an amendment 12 paragraph).
- Not touched: today's law, body-layer, the wire.

Tests, new:

- **(bp)** `line_ped`: full pace at pedal 0.80 and below, 0 at 0.90, −0.4 /s at 1.00; nothing from the left
  pedal; a missing or non-finite pedal gives 0; smooth between (no edge in a sweep of 0.001).
- **(bq)** the toy with `tail`, 100 km/h, "altitude 900" from 300 m at 12 m/s. Counterfactual first,
  `ped_line` 0: the pedal reaches its stop and the nose leaves its heading by more than 20° (or the toy is not
  showing the fault and the build stops). On: pedal never above 0.95, nose within 5°, sideslip off rest within
  5°, control left never under 0.4, no sink during the climb, the collective never faster than 0.4 /s.
- **(br)** the same climb at 140, 200 and 250 km/h with `ped_line` on gives the digest of `ped_line` off.
- **(bs)** the hold's step function alone, on scripted RPM: a sag orders one step of exactly 0.4 reached in
  1 s; the clock starts at arrival; each of the three checks failing alone orders one more step; a recovered
  and level rotor passes the third; a steady 88.4 % with no fall orders nothing.
- **(bt)** bounds: steps stop at the lower travel stop and nothing is written outside the travel or faster than
  the pace; at 86 % a pending check fails at once; RPM or its rate missing judges nothing and the collective
  holds; an RPM that reads bit for bit the same through a step judges nothing; a non-finite constant is refused.
- **(bu)** the toy with `rpm_sag`: one step, then the give-back never faster than 0.04 /s, slower within one
  step of the mark, settling where the rotor reads 89 % within 0.5 %; no second step in 60 s; the rotor never
  under 86 %. With today's line (`rpm_steps` 0) the same case must return to the top and sag again (or the toy
  is not showing what the rule is for).
- **(bv)** the mark: forgotten after 2 s at 3 m/s or less, not after 1 s; kept through a climb of 5 m/s; the
  hold outlives the mark; a take, a release and `rpm_steps` set to 0 in flight each leave no hold and no mark.
- **(bw)** both switches 0: the digest of the law of 1.21, bit for bit. Tests (bf) to (bo) with both on: no
  result moves (no case there has the pedal above 0.80 or the rotor under 88 %; if one does, it is reported,
  not re-pinned).

**(6) Card 10, and its go** *Parked 2026-12-08 (amendment 12a; the user: "Then maybe neither protection law is needed."; "proposal 1 and 2 accepted"): not built. The text is kept as written so a later card can take it up.* *Card 10 in force is (12). This one is "card 10, parked form"; a later card that takes the protections up starts from it.*

Same mission and start as card 9 row 3 (over the sea, heading 000, 300 m, calm, SAU off), flown by the main
loop through the debug API with its guard, the user in the cockpit. `feature/bl-b154-one-law`.

| Row | Where and how | Go |
|---|---|---|
| 1 The 100 km/h climb again | 100 km/h, climb set to 12 m/s by hand, "altitude 900", then back to 300 m | **the nose within 5° of its heading, no break-off, no sink before the top**; pedal never on its stop for more than 1 s; control left never under 0.4. Printed: the collective he settles at, the climb rate, the rotor, seconds the pedal line bound |
| 2 The same at 140 and 200 km/h | as card 9 row 3 | card 9c's times within 10 % (71 s and 74 s): the pedal line does not bind |
| 3 The stepped hold, provoked (a measurement) | 200 km/h, "altitude 900"; at the top of the climb the main loop sets `rpm_zero_pct` to 90 for 30 s, so the steady 88.5 % to 89.6 % counts as a sag | one step of 20 % reached in 1 s; the three checks in the trace; the give-back no faster than 2 % of travel a second and stopping by itself; no second step. The user says whether it looks like his own hand |
| 4 Routine | 150 km/h level, "altitude 600" at the routine 8 m/s, a 90° turn | nothing of this amendment in `ol_lim`; as card 9 |

Row 3 needs `rpm_zero_pct` and `rpm_clear_pct` on the in-flight list for the card (bounded 86 to 92 %); the
clear level moves with it (+1 %). A row fails outright as on card 9.

**(7) Risks** *Parked 2026-12-08 (amendment 12a; the user: "Then maybe neither protection law is needed."; "proposal 1 and 2 accepted"): not built. The text is kept as written so a later card can take it up.* *Its second risk (ground avoidance reaching 100 km/h with the performance climb) is what (8) removes; the risks in force are (13).*

- **The pedal line's numbers are first cuts with no nose model under 150 km/h behind them.** If it hunts or
  settles too low on row 1, `k_ped` and `ped_zero` are in-flight values.
- **Ground avoidance can bring him to 100 km/h with the performance climb** (U91, D10-1), which is this corner.
  The pedal line is what protects it; until card 10 row 1 is flown, the mountain rows of card 9 are flown with
  that in mind.
- **When a line lowers the collective, the sharing gives up the climb and keeps a wanted slowing.** Here that
  followed from the slide. If it shows with the nose held, it is its own item (1.4), not this one.
- **The written pedal against the shown pedal** (1.00 written, 0.67 shown, both flights): the line reads the
  written command against its own bound. If the reachable stop is ever learnt per aircraft (Y8, Y9), the line
  reads that.
- **Co-moving fields** (the hold's state is flat fields on the law state, written only by `M.rotor_hold`; the
  only construction site is `init_at_take`, `update` carries them by `copy(state)`):

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `rh_hold`, `rh_mark`, `rh_steps`, `rh_clock_s`, `rh_checks`, `rh_rpm0` | internal | take (`init_at_take`) | all nil or 0: no hold, no mark |
| the same | internal | sag ordered | `rh_mark` = collective now; `rh_hold` = mark − step, not under −1; `rh_steps` 1; `rh_clock_s` nil (not arrived); `rh_checks` 0; `rh_rpm0` = RPM now |
| `rh_clock_s` | internal | collective reaches the hold | 0, and it runs only while RPM and its rate are finite and the reading has moved from `rh_rpm0` |
| `rh_checks` | internal | a check passes | +1; at 3 the hold may rise |
| `rh_hold`, `rh_steps`, `rh_clock_s`, `rh_checks`, `rh_rpm0` | internal | a check fails, or a new sag while giving back | hold − step (not under −1), steps + 1, clock nil, checks 0, `rh_rpm0` renewed; on a new sag `rh_mark` = min(mark, collective now) |
| `rh_mark`, `rh_climb_end_s` | internal | vertical speed ≤ 3 m/s for 2 s | `rh_mark` nil; `rh_hold` and the rest untouched |
| all | internal | hold at the top, or collective 0.05 under it for 2 s | all nil or 0 together, as at take |
| all | external (`rpm_steps` set to 0 in flight) | next step | all nil or 0 together; `line_hold` absent; the rotor line's lowering side moves the collective again |
| all | internal | release, hand-back, reset | gone with `fc_law` (existing clears) |

**Second-order effect** *(of the parked part; (13) has the one in force)*. D12-1 is the at-speed half of Stage 7's `left_yaw`; Stage 7 replaces it rather than
adding beside it. The climb-by-speed function that D9-6 and the benches use gets a 100 km/h point from card 10
row 1 that is lower than card 9c's 12 m/s.

**(8) Amendment 12a: full climbs are flown at the best-climb speed (D12-8 to D12-12)**

Design only; no law code is changed by this pass. Numbers are marked **measured** (card 9c), **bench**
(`bench/floor_135.py`, run in this pass), **reckoned** (arithmetic on measured values), **existing**, **the user**
or **first cut**.

*What already governs this (step 3a).* `one_law.speed_give_floor_kmh` 100 km/h (D9-6's lower bound; today's law
has its own top-level copy, untouched), `one_law.min_take_ias_kmh` 100 km/h (the lowest speed goal the one law
flies), `routine_climb_rate_mps` 8 m/s, `climb_sane_max_mps` 25 m/s, `terrain_lead_s` 2 s, `terrain_tau_min_s`
1 s, `one_law.speed_accel_cap_mps2` 0.8 m/s² (U80), `perf_slow_accel_mps2` 1.5 m/s² and `ground_slow_time_s`
10 s (D10-2, slowing only), `M.ground_climb` (D10-1, the climb the ground needs, `ol_perf_h`), `M.speed_allowed`
and `M.speed_for_ground` (D9-6). No existing constant holds a best-climb speed, a speed bound from below, or a
bound on the climb by speed. The amendment adds one speed, one span and two switches, and reuses the rest.

*D12-8. One value: the best-climb speed.* `one_law.best_climb_kmh` **135 km/h** (**the user**: *"speed 130-140
km/h"*; **measured**, card 9c, "altitude 900" from 300 m with the collective free to its top):

| Speed | Climb | Collective | Right pedal, largest | Result |
|---|---|---|---|---|
| 100 km/h | 12.0 m/s at its peak | at its top | on its stop for 13 s | three break-offs (1) |
| 140 km/h | 12.3 m/s at its peak, 9.4 m/s mean | never at its top | 0.64 | clean, 71 s |
| 200 km/h | 10.8 m/s at its peak | at its top | 0.64 | clean |
| 250 km/h | 7.3 m/s at its peak | at its top | 0.59 | clean |

It is the only place 135 km/h is written. D12-9, D12-10 and D12-11 read it; nothing else holds a copy. Range in
the profile 100 to 280 km/h (100 km/h with both switches of D12-12 off is the law of 1.21); in flight 120 to
150 km/h.

*D12-9. The ground's slow-down stops at the best-climb speed* (proposal 1; U90 and U91 answered a third time).
D9-6 as it stands, with `best_climb_kmh` where `speed_give_floor_kmh` stood; the formula in force is in 1.19 (3).
`one_law.speed_give_floor_kmh` leaves the one law's block. A commanded speed at or under 135 km/h is not slowed
for ground. *Superseded 2026-12-08: 100 km/h as D9-6's bound, everywhere it was carried (marked in place).*

*D12-10. A speed floor from the ground: the mirror of D9-6* (option A). In `step_references`, after D9-6:

```
v_at_goal = g.v × min( 1, commanded / ias )           the ground speed he would have at the commanded speed
w_track   = the climb the ground needs (M.ground_climb's second value) over the track points,
            from the ground under him, at v_at_goal                                 (a height above ground set)
w_floor   = the same function over all points, from ( asl − floor in force less 10 % ), at v_at_goal
ask       = max( w_track, w_floor )                                                 m/s; 0 over flat or falling ground
lift      = clamp( ( ask − routine_climb_rate_mps ) / lift_span_mps, 0, 1 )
low       = min( commanded, best_climb )
speed goal flown = max( D9-6's result,  low + ( best_climb − low ) × lift )
```

`lift_span_mps` **2.0 m/s** (**first cut**; range 0.5 to 4): the floor is fully up when the ground asks 10 m/s
at the commanded speed.

- **The reading is the ground's, at the speed he was told to fly.** `ask` is D10-1's own function
  (`M.ground_climb`, no new geometry), evaluated at the commanded speed and not the speed flown. So it answers
  one question both ways: "would the ground ask more than the routine climb if I flew the speed I was given?"
  Yes lifts the speed; no, later, returns it. Because the speed he flies does not enter, the lift cannot feed
  itself (the climb the ground needs grows with speed) and cannot hunt.
- **A goal is not terrain.** Neither `w_track` nor `w_floor` reads the height goal, the plan or the vertical
  speed. "Altitude 900" from 300 m at 100 km/h over flat ground has `ask` 0 and is flown at 100 km/h.
- **It cannot fight D9-6.** D9-6 only lowers a goal that is above 135 km/h and stops at 135 km/h; the floor only
  raises a goal that is under 135 km/h and stops at 135 km/h. For a commanded speed at or above 135 km/h the
  floor's term equals 135 km/h, which D9-6's result is never under; for one under it D9-6 returns the command
  untouched. One `max` and one `min`, both ending on the same value.
- **No 130 km/h threshold.** The main loop's wording was "under 130 km/h". As a function a commanded 132 km/h is
  lifted by 3 km/h at most; no case is cut out at 130.
- **Pace: the routine speed-up, 0.8 m/s²** (U80), the speed plan's own S-curve, nose at most 10° down. D10-2's
  performance pace is for slowing only and its condition is not met (the goal flown is above the commanded
  one). **Reckoned:** 100 to 135 km/h takes about 13 s; the speed gained is worth 32 m of height, and while it
  lasts the speed-up costs 2.3 to 3.1 m/s of climb. The sharing is unchanged: with lift short a speed-up gives
  first (1.4), so near the ground the floor's need still outranks the lift.
- **What ends it: the ground stops asking.** `ask` falls under the routine climb (over the crest no point ahead
  is above the ground under him), `lift` returns to 0, the speed goal flown is the commanded speed again and the
  speed plan slows at the routine 0.8 m/s² (slowing for a command, U80). No clock, no state. The user's own
  climb-end reading (*"VSI <= +3 m/s ... when not in hover"*, held 2 s in D12-6) was considered as the end and is
  **not built here**: it would be a latch with a clock, and D12-11 already takes the full climb away the step
  the ground stops asking, about 4 s (**reckoned**) before the speed has lost its first 10 km/h. Card 10 row 1
  prints the vertical speed at the moment the speed goal starts down; if he is seen climbing harder than the
  routine while slowing through 125 km/h, the hold on the user's reading is the next step, and it is named in
  (13).
- **Missing or non-finite:** `ias` missing, not finite or not positive, `g.v` not positive, a non-finite point
  or height: `lift` is 0, the same as no ground. A non-finite `best_climb_kmh` or `lift_span_mps` is refused
  where it is set (`ONE_LAW_KEYS`), and inside the function gives `lift` 0.
- **Sane values:** the speed goal flown stays between 100 km/h and the larger of the commanded speed and
  135 km/h, inside the 280 km/h cap, and reaches the aircraft only through the speed plan's S-curve.

*D12-11. The performance end of the climb opens with speed.* In D10-1, where the plan's upper rate is set:

```
open  = clamp( ( ias − min_take_ias ) / ( best_climb − min_take_ias ), 0, 1 )     0 at 100 km/h, 1 at 135 km/h and above
climb = routine_climb_rate_mps + ( clamp( w_g, routine_climb_rate_mps, climb_sane_max_mps ) − routine_climb_rate_mps ) × open
```

At 135 km/h and above this is D10-1 as built. At 100 km/h the plan asks the routine 8 m/s for ground and no
more, which is the user's root cause taken literally (*"max climb at 100 km/h"*): the full climb is asked as the
speed arrives. Both ends are **measured** (100 km/h: break-offs with the collective at its top; 138 to 140 km/h:
none); the straight line between them is a **first cut**. `best_climb` at or under `min_take_ias`: `open` is 1
(the off form). `ias` missing or non-finite otherwise: `open` 0, the routine end, as `M.ground_climb` already
gives for a non-finite input. The floor's need (D9-5) is not bounded by `open`: it is the protective side and
moves the collective directly (rank 2), which is the remaining way to the corner and is named in (13).

*D12-12. Switches, in-flight values, trace.* `one_law.speed_lift` (1) for D12-10 and `one_law.climb_by_speed`
(1) for D12-11; each alone is flyable. Both 0 with `best_climb_kmh` 100 is the law of 1.21, digest pinned.
In-flight (`ONE_LAW_KEYS`, bounded, a non-finite value refused): `speed_lift` 0 or 1, `climb_by_speed` 0 or 1,
`best_climb_kmh` 120 to 150, `lift_span_mps` 0.5 to 4. Trace: `ol_lift_w` (`ask`, m/s), `ol_lift` (0 to 1),
`ol_open` (0 to 1); each nil with its switch off or no ground. Aircraft-layer has no tuning loader, so the values
are declared in `flight_profile.lua` with range and source and would want the X-T26 mechanism.

**How it sits with "one law, no per-case rules" and "functions over tables".** Three pure functions of readings,
no state, no clock, no mode: the ground's two speed bounds end on one value, and the climb's performance end
is a function of speed. No departure from the one-law shape. The parked part's one departure (the stepped rule's
clock) is not built.

**What this buys, and what it does not (step 1a, said plainly).**

| Speed | Climb | The steepest ground that climb follows |
|---|---|---|
| 100 km/h, routine | 8 m/s | 29 % |
| 100 km/h, collective at its top | 12 m/s (**measured**) | 43 %, **not controllable** (three break-offs) |
| 135 km/h, routine | 8 m/s | 21 % |
| 135 km/h, full climb | 12.3 m/s at its peak, 9.4 m/s mean (**measured** at 140 km/h) | 33 % at the peak, 25 % on the mean |

All **reckoned** from the measured climbs. Speeding up from 100 to 135 km/h does not make the path steeper than
the routine climb at 100 km/h already was (29 % against 25 % to 33 %), and it spends 32 m of height on the way.
What it buys is the nose: the full climb is flown where the pedal has travel left. On a steady flank the floor
of D12-10 therefore earns little; it earns its place on ground that asks for a short, hard climb (a ridge seen
late, the floor line above him), where the climb rate is what counts. That is U101.

**Bench** (`bench/floor_135.py`: amendment 10's aircraft, 10 m/s of climb at every speed up to 200 km/h, D9-6's
bound at 100 and at 135 km/h; "altitude 50"; lowest height above ground and slowest speed):

| Ground | Speed | Bound 100 km/h | Bound 135 km/h |
|---|---|---|---|
| Card 8b row 10, recorded, "altitude 60" | 250 km/h | 48 m, 187 km/h | 48 m, 187 km/h |
| 15 % flank | 150 / 200 / 250 km/h | 50 / 50 / 45 m | the same |
| 25 % flank | 150 / 200 / 250 km/h | 49 / 45 / 44 m, 150 / 150 / 153 km/h | the same |
| 30 % flank | 150 / 200 / 250 km/h | 47 / 46 / 44 m, 125 / 129 / 133 km/h | 44 / 43 / 44 m, 135 km/h |
| 35 % flank | 150 / 200 / 250 km/h | 45 / 45 / 45 m, 106 / 108 / 109 km/h | **into the ground**, 135 km/h |

Ground up to 25 % never used the speeds under 135 km/h. 30 % loses 3 m. 35 % is lost: at 100 km/h the bench
passed it on 10 m/s of climb at 106 to 109 km/h, which is the climb card 9c showed the aircraft does not hold
with the nose (1.20 (5) already called that row *"not a promise"*). The bench does not model D12-10 or D12-11.
That is U102.

**(9) Design overview**

Diagram 13 (Part 1) is the picture for review: one value, two bounds on the speed goal that end on it, and the
climb's performance end by speed.

**(10) Co-moving fields**

Step 6a's trigger does not fire: nothing in (8) is a phase, a mode or a stored field. `lift` and `open` are
recomputed every step from readings; the only field written is `speed_goal_flown_mps`, which already exists and
whose row in the Co-moving Fields table carries the new bound. The trace fields `dbg_lift_w`, `dbg_lift` and
`dbg_open` are cleared with the other ground fields at the top of `step_references` each step (the existing
clearing line), so none survives a step in which the ground or a switch is off. The parked rows (`rh_*`) are
not built.

**(11) Affected files, tests, build order**

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`: `M.speed_lift` (pure: commanded, `ask`, best-climb
  speed, span in; the floor out) and `M.climb_open` (pure); `step_references` calls both and D9-6 with
  `best_climb_kmh`; three trace fields.
- `flight_profile.lua` (`one_law`): `best_climb_kmh` 135, `lift_span_mps` 2.0, `speed_lift` 1, `climb_by_speed`
  1, each with its source in the comment; `one_law.speed_give_floor_kmh` removed (the top-level one, today's
  law's, stays).
- `debug_api.lua` (`ONE_LAW_KEYS`: the four names; `speed_give_floor_kmh` leaves the list if it is on it).
- `tests/test_flight_law_one_lua.py`; `tests/one_law_toy.lua` only if (bz) needs a steeper flank than it has.
- `tools/replay_one_law.py`: prints the three fields and, per climb, the seconds with the collective within
  0.05 of its top under 125 km/h and the pedal's largest value.
- `aircraft-layer/CLAUDE.md` (an amendment 12a paragraph). Not touched: today's law, body-layer, the wire.

Tests, new:

- **(bx)** one value: with `best_climb_kmh` 135, D9-6 never brings the speed goal under 135 km/h and does not
  slow a goal of 135 km/h or less; moving the one value to 140 moves D9-6's bound, the floor's top and `open`'s
  upper end together; no other 135 or 100 stands in for it in the one law's block.
- **(by)** `M.speed_lift` and `M.climb_open` alone: `lift` 0 at an ask of 8 m/s and below, 1 at 10 m/s and
  above, no edge in a sweep of 0.01 m/s; the floor never above 135 km/h and never under the commanded speed;
  `open` 0 at 100 km/h, 1 at 135 km/h and above; every non-finite or missing input gives `lift` 0 and the
  routine end; a non-finite constant is refused.
- **(bz)** the corner on the toy: commanded 100 km/h, "altitude 60", a flank of 33 % after 3 km of flat.
  Counterfactual first, both switches 0: the collective within 0.05 of its top for 5 s or more while under
  110 km/h (or the toy is not showing the corner and the build stops). On: the speed goal flown reaches 130 km/h
  or more on the flank; the collective within 0.05 of its top under 125 km/h for no more than 3 s in all; the
  speed-up never faster than 0.8 m/s²; back at 100 km/h (±3 km/h) within 40 s of the ground levelling; never
  under 40 m.
- **(ca)** `climb_by_speed` alone on the same ground at a commanded 100 km/h: the plan's upper rate is 8.0 m/s
  at 100 km/h and what the ground needs at 135 km/h and above; at 150, 200 and 250 km/h the digest of the
  switch off.
- **(cb)** a goal is not terrain: 100 km/h, "altitude 900" from 300 m over flat ground at the routine 8 m/s,
  and again with the routine climb set to 12 m/s: the speed goal flown is 100 km/h on every step, `lift` 0.
- **(cc)** no fight: commanded speed swept 100 to 280 km/h against the speed the ground allows (10 to 300 km/h)
  and `lift` (0 to 1): the speed goal flown is always between the commanded speed and 135 km/h; for a command at
  or above 135 km/h it equals D9-6 alone; for one at or under it D9-6 changes nothing.
- **(cd)** both switches 0 and `best_climb_kmh` 100: the digest of the law of 1.21, bit for bit. Tests (bf) to
  (bo) with the amendment on: every result that moves is listed with its old and new reading and the reason
  (a speed that went under 135 km/h before); nothing is re-pinned silently.

Re-pinned by name: (bb) and (bg) (their "100 km/h" reads 135 km/h, marked in place).
*Added 2026-12-08 (review of the build): (bk) too — its 45 % flank, climbed at 100 km/h on the toy, is lost at
135 km/h (U102 makes that ground the player's); re-pinned `flown_min` 135, `implementation-stage1.md` "What moved".*

Build order: (a) D12-8 and D12-9 with (bx); `bench/ground_line.py` (`toy` and `store 180 120 105`) and the
toy's steep cases re-run at 135 km/h, the new table written under 1.19 (5) as "as answered a third time", and
**every row that falls under its go at 135 km/h is reported to the user before card 10**, not re-pinned; (b)
D12-10 with (by), (bz), (cb), (cc); (c) D12-11 with (ca); (d) (cd), the trace, the in-flight names, the replay
tool. Then the Reviewer, then the plan check (per amendment and whole plan, with amendments 9 and 10), then
card 10.

**(12) Card 10, and its go**

Same mission and start as card 9 (off Polis, 300 m, calm, SAU off), flown by the main loop through the debug
API with its guard, the user in the cockpit, hand near the controls on rows 1 and 2. Branch
`feature/bl-b154-one-law`.

| Row | Where and how | Go |
|---|---|---|
| 0 The commanded climb at 100 km/h | over the sea, heading 000, 100 km/h, "altitude 900" from 300 m at the routine 8 m/s, then back to 300 m | **the speed 97 to 103 km/h throughout**, `ol_lift` 0 on every step; the nose within 5° of its heading; no break-off. Printed: the pedal's largest value and the collective's (the first reading of the routine climb at 100 km/h) |
| 1 The corner, on gentle ground (provoked) | leg S, heading 180°, commanded 100 km/h, "altitude 100", with `routine_climb_rate_mps` set to 4 m/s by hand so that ground of 15 % asks more than the routine at 100 km/h | the speed goal rises toward 135 km/h where `ol_lift_w` passes 4 m/s and **returns to 100 km/h after the ground stops asking**; the speed-up at 0.8 m/s² at most; the nose within 5°; never under 80 m. Printed: the vertical speed when the speed goal starts down. If `ol_lift` stays 0 on leg S (its ground does not ask 4 m/s at 100 km/h), the row is flown on leg E |
| 2 The corner, real (hand on the controls) | leg E, heading 120°, commanded 100 km/h, "altitude 60", to the first ridge; flown once, as built (*U101 answered 2026-12-08: "keep option A, no need to compare"; the `speed_lift` 0 run is dropped*) | **the nose within 5° of its heading, no break-off, no sink before the crest**; the collective within 0.05 of its top under 125 km/h for no more than 3 s; the pedal written never above 0.90 for more than 1 s; never under 40 m. Printed: the lowest height, the slowest and fastest speed, the seconds the floor's need was bound (U101) |
| 3 A performance climb from 250 km/h to the bound | leg E, 250 km/h, "altitude 60", with `routine_climb_rate_mps` set to 4 m/s by hand so that the ground asks him to slow | **the speed never under 130 km/h** (the goal flown never under 135 km/h); the slowing at its performance pace; never under 40 m; 250 km/h back within 60 s of the ground levelling |
| 4 Routine | 150 km/h level, "altitude 600" at the routine 8 m/s, a 90° turn | `ol_lift` 0 and `ol_open` 1 throughout; as card 9 |

Rows 1 and 3 need `routine_climb_rate_mps` on the in-flight list (it is, 4 to 15 m/s) and set back to 8 m/s
after each. A row fails outright as on card 9 (a collective movement faster than 0.4 /s; control left under
0.4; a nose rate asked beyond 6 °/s). Not on this card: a climb at 100 km/h with the routine climb raised to
12 m/s by hand (card 9c's row). With the protections parked nothing bounds it; it is a test setting, not flight.

**(13) Risks, and the second-order effect**

- **The floor's need can still take the collective to its top under 135 km/h.** D12-11 bounds what the plan
  asks, not the protective need (rank 2), and with lift short the sharing gives the speed-up away first. A ridge
  seen late at a commanded 100 km/h is that case, and it is the corner of (1) with nothing bounding it. Card 10
  row 2 flies it with a hand on the controls. If the nose leaves there, the answer is already written: D12-1,
  the pedal line, parked in (3).
- **The lift starts when the ground asks, not 13 s before.** On a steady flank that is near its foot, and he
  speeds up while already climbing. Counting the ask earlier by the speed-up's time was tried on paper and
  dropped: with 14 s of lead a 10 m rock 300 m ahead reads as 10 m/s. If row 2 shows the lift arriving too
  late, the lever is `lift_span_mps` (a smaller span lifts sooner), in flight.
- **The return may start while he still climbs at the routine rate.** That is the commanded-speed case of row 0
  and is meant to be fine; row 0 is its first measurement (card 9's first flight climbed 8 m/s at 100 km/h for
  about 40 s with no break-off reported, by the wrong mechanism). If row 0 shows the pedal near its stop, the routine
  climb at 100 km/h is itself too much and `open` wants a lower end; the user's climb-end reading is the hold to
  add to D12-10.
- **Ground of 30 % to 35 % is given up** (bench above; U102). U93 already makes it the player's.
- **`open` between its ends is a straight line through two measured points.** Nothing is measured between 100
  and 138 km/h.
- **The provoked rows change `routine_climb_rate_mps` in flight.** It is shared with today's law; the card sets
  it back, and a take by today's law in between would fly 4 m/s.

**Second-order effect.** Stage 7 (slow flight and hover) inherits a law that leaves 100 km/h upward when ground
asks; its own speed range starts under `min_take_ias_kmh`, where `open` is 0 by construction, so the hover law
never meets the performance end until it has its own yaw bound (D12-1's cell form). The climb-by-speed function
that D9-6 still lacks (1.20 (4)) now has its low end fixed at 135 km/h, so it is needed only from 135 to
280 km/h, where card 9c measured three points.

**1.23 Stage 6 (2026-12-08): 250 to 280 km/h (amendment 13)**

Architect pass on `feature/bl-b154-one-law` at `a97bf591`. Design and plan only; no law code is changed by this
pass. Every number is **measured** (a flight record or `stage0-analysis.md`), **read** (in the code at
`a97bf591`), **bench** (`bench/stage6_toy.lua`, the toy plant, sanity only, run in this pass on both growth
settings of test (o4)), **reckoned**, **existing** or **first cut**.

**(1) What is built, what is missing, what is unflown**

*Built (read).*

| Part of Stage 6 | Where | How it stands |
|---|---|---|
| The 280 km/h bound on the speed goal, from every source | `flight_law_one.lua` `step_references`, its first line: the stored goal is taken inside `min_take_ias_kmh` to `limits.max_ias_kmh` on every step, before anything reads it | One place, so no source goes round it: a spoken speed, "speed max", a take, the unpark seed, the break's speed goal, a goal written by the debug API. Body-layer bounds a spoken speed to 280 km/h as well (`clamp_speed`, `MAX_IAS_KMH`), and sends the limit on the wire |
| The ground's speed lift (D12-10) inside the bound | the same function | It raises a goal toward `best_climb_kmh` and no further, and that value's own range ends at 280 km/h. D9-6 only lowers. So neither can pass the bound. Test (cc) sweeps the command to 280 km/h |
| A take at 290 km/h | `init_at_take` seeds the speed plan at the speed flown and stores it as the goal; the next step's bound makes the goal flown 280 km/h | The excess goes through the speed plan's S-curve at the routine 0.8 m/s² (OL15: *"excess returns slowly and smoothly"*). **Bench:** from 290 km/h, 281 km/h after 5.7 s, nose 4.6° up at most, asked at 2.6 °/s at most, collective within 0.04 of where it was taken, height within 0.1 m, lowest speed 279.6 km/h; from 300 km/h, 9.1 s |
| The blade-stall line (V44, amendment 2a) | `M.line_stall`: `clamp(0.02 × (315 − IAS), −0.4, +0.4)` /s, one of the three lines of the collective's bound | Full pace at 295 km/h and below, no raise at 315 km/h, the full 0.4 /s down from 335 km/h. Tested as a function (swept for no step). Inside the cap it does nothing by design |
| Values above 250 km/h | `flight_profile.lua` | **Measured at 273 to 276 km/h:** the stick's effect (`k_v` 0.89), the stick with a raise (`rho_s` 0.37), the level angle of attack (−6.9°). Each is held at its 275 km/h value above. **Carried on, not measured above 250 km/h:** the pedal with a raise (0.45 per 1.0, held), the sideslip at rest (the fitted function: −0.77° at 270 km/h, −1.0° at 280 km/h), the ball per degree (V²), the lift lost to the vertical speed (the fitted line: 0.79 at 270 km/h, 0.83 at 280 km/h, bounded at 1.0), the turn's pedal (a straight line to 300 km/h) |
| The bench at speed | tests (o4) P2, (o5), (o6): a 300 m climb from level at 275 km/h on the toy with the measured pitch-up | Pass at `a97bf591` (13 cases run in this pass) |

*Missing (read).*

1. **No test holds the bound.** Nothing in `test_flight_law_one_lua.py` sets a goal above 280 km/h or takes
   above it. (cc) stops at 280 km/h. The bound works on the bench (below) and is one deleted line from gone.
2. **The stored goal is not the goal flown after a take above 280 km/h.** The state keeps 290 km/h;
   the goal flown is 280 km/h. `in_band_speed` and the status line read the stored one. At 290 km/h the 10 %
   band hides it (**bench:** `in_band_speed` true); from 312 km/h up he would never read "in band". The
   unpark seed is already bounded where it is built; the take is not.
3. **The trace does not print the speed goal flown.** Card 10 read it off the speed plan. For this card
   (a take at 290 km/h, the ground's lift at speed) the reader needs the value itself.
4. **He says nothing when he slows a take to 280 km/h.** On an unpark he says the carried speed he will fly
   when it differs (*"Speed two eight zero."*, U2 of `plans/flight-desired-state/plan.md`). On a take there is
   no line. **U103.**
5. **Today's law does not bound a take** (read: `law_init_at_take` stores the speed flown; only the unpark
   seed is bounded). It is deleted in Stage 8 and is **not changed here**; the card is flown with the one law.

*Unflown.* **The one law has never flown above 251 km/h** (cards 1 to 10; the highest hold is card 5's
251 km/h). Everything in Stage 0 at 258 to 276 km/h was hand-held controls or today's law. So unflown, all of
it: a hold at 260, 270 and 280 km/h; a raise and a lowering there; a turn there; the bound met by a command and
by a take; every "carried on" value of the table above; the level collective, the climb left and the rotor RPM
with the collective at its top at 270 km/h (at 250 km/h: 7.3 m/s, 89.5 %, card 9c).

**(2) The raise at 270 km/h: what Stage 0 found, and what the one law does differently**

**Measured, flight 1 (today's law's aircraft, the stick held by the tool):** a raise from 0.62 to 0.92 in under
1 s at 275 km/h, level. Nose rate 2.5 °/s at 0.7 s, 5 °/s at 1.25 s, 10 °/s at 2.5 s, then doubling every
0.72 s, 47 °/s and the nose at +67° as the hold ended; past about 20° of angle of attack the whole forward
stick did not stop it; 210 m lost. **Measured, flight 2:** the same raise with 0.33 of forward stick per 1.0
going in with it: the nose within 0.9° for 3.8 s at 273 km/h, the collective ending at 0.88.

| | Stage 0, flight 1 | The one law |
|---|---|---|
| The stick during the raise | held still | forward 0.37 per 1.0 of raise, 0.25 s behind the collective (`rho_s`, `tau_c`), sized by the angle of attack (1.7a): flight 2's prevention, built in |
| What answers the nose | nothing for 3 s | the pitch row reads the nose's acceleration and answers in 0.11 to 0.19 s (**measured** delay). The first 2 s of the divergence are slow (10 °/s only at 2.5 s), so it is met while 0.04 of stick per degree still holds it |
| The raise's pace | 0.3 in under 1 s | at most 0.4 /s (0.75 s for the same 0.3), and slower as control left falls under 0.6 |
| The backstop | none | the control-left line: no raise at 0.4 left, the collective comes down below it (1.8). Behind it the hand-back at a nose beyond ±30° (U71), which at this speed is late and is not the guard |
| Who moved the collective | a written movement on top of the law | the law itself, for a commanded height. No held or written control movement is flown on this card |

**Bench**, a commanded 100 m climb from level at 270 km/h: the collective goes 0.60 to its top at 0.40 /s and
stays there (4.3 m/s on the toy), the nose moves 1.3° at most at 1.1 °/s, control left 0.78 at its lowest
(harsher setting), speed 269.9 to 270.8 km/h. The same from 260 and 280 km/h: 0.82. **What the bench cannot
say** is whether the real nose at 270 km/h with the collective at its top is the toy's; (o4)'s unstable term is
flight 1's, and the regime flown clean so far is 250 km/h with the collective at its top for 98 s (card 9c).
270 km/h is 20 km/h past it. Any climb at 250 km/h and above reaches the collective's top (**measured** at
250 km/h; **bench** at 270 km/h even for 20 m), so the raise cannot be made small by asking for less height;
the card steps the speed instead (250, 260, then 270 km/h).

**The lowering is the row to watch, more than the raise (bench).** A commanded 100 m descent runs the stick
shorter than the climb at every speed, and more with speed: control left 0.78 at 200 km/h, 0.66 at 250 km/h,
0.62 at 260 km/h, 0.57 at 270 km/h, 0.53 at 280 km/h (the nose moves 6.7° at 270 km/h). Under 0.6 the
control-left line already slows the collective. The descent at 250 km/h met its go on cards 3 and 4; nobody
read control left there. Card 11 prints it at every speed and its go is the cards' standing 0.4.

**(3) What is built (D13-1 to D13-3)**

*What already governs this (step 3a).* `limits.max_ias_kmh` 280 km/h (body-layer's `MAX_IAS_KMH`, on the wire,
bounds-checked 0 to 500 km/h where it is applied), `one_law.min_take_ias_kmh` 100 km/h,
`one_law.speed_accel_cap_mps2` 0.8 m/s² (U80), `limits.speed_band_frac` 0.10, `limits.retreating_blade_stall_ias_kmh`
335 km/h, `retreating_blade_stall_margin_kmh` 20 km/h, `one_law.k_stall` 0.02 /s per km/h, `c_pace` 0.4 /s,
`beta_rest_v_hi_kmh` 320 km/h, `SPEED_STEP_KMH` 20 km/h. **No new constant is needed in the law.** D13-3 adds
one in body-layer, and no existing constant governs it.

*D13-1. One function bounds the speed goal, and the take stores what it gives.* A pure function
`M.speed_goal_bounded(stored_mps, cfg, limits)`: the stored goal inside `min_take_ias_kmh` to
`limits.max_ias_kmh`. Three readers and no other copy of the bound:

- `step_references` (as today, every step: this is what makes the bound hold for a goal applied later and
  for a limit changed in flight);
- `init_at_take`: the goal stored is the bounded one. The speed plan still starts at the speed flown, so
  nothing jumps and the excess leaves through the S-curve as it does now;
- `in_band_speed`: measured against the bounded goal. It stays the commanded goal, not the goal flown for
  ground (a speed slowed for a ridge is not "in band").

**Missing or non-finite:** a non-finite stored goal or limit gives no goal; `step_references` then flies the
speed plan's present value (no change asked) and `in_band_speed` keeps its last value. Neither is replaced by a
number that reads as a speed. A limit under `min_take_ias_kmh` cannot arrive (body-layer's range starts at
100 km/h); if it did, the limit wins. **Sane values:** the goal flown is never above the limit on any step,
whatever wrote the stored one.

*D13-2. The trace prints the speed goal flown:* `ol_goal_spd`, m/s, beside `ol_ref_spd`; nil before the
first step. The replay tool passes it through.

*D13-3 (only if U103 is answered yes). He says the speed he will hold when he takes above the bound.* In
body-layer, `decide_carried_value_speech` (the existing U2 line, same wording, not urgent, once): on the edge
into mode 1 by a take, with no speed commanded and the measured speed more than `TAKE_OVER_CAP_SAID_KMH` above
`MAX_IAS_KMH`, he says *"Speed two eight zero."* `TAKE_OVER_CAP_SAID_KMH` **5 km/h** (**first cut**, declared
through `tuning.py`, range 0 to 20 km/h: under it the difference is inside a hold's own wander and the line
would be noise). A missing or non-finite measured speed: no line. Nothing in the law reads it. Like the urgent line (amendment 11), it needs
the link to body-layer: with the link down he hands back after 5 s and says nothing. (Main-loop note, from the
plan check 2026-12-11.)

*Looked at and not built.*

- **The blade-stall line reading the speed ahead** (1.15 (5), row 2: "with the 250 to 280 km/h stage"). Inside
  the cap the line is at its full pace: it starts to slow a raise at 295 km/h, 15 km/h past the goal, and the
  bench's largest speed is 280.9 km/h. At a take above 280 km/h the speed plan runs down, so a value read
  ahead only frees the line sooner. It changes nothing that flies. It stays "later"; what takes it up is a
  card showing 295 km/h with the one law flying (card 11 prints the highest speed and the line's lowest value).
- **A slower collective for the first raise** (`c_pace` on the in-flight list). The same number paces the
  protective lowering, and the collective reaches its top either way.
- **A highest speed for a take.** A take at 320 km/h meets the blade-stall line lowering the collective while
  the plan slows him. Not a card case; it is in the risks.
- **Today's law's unbounded take** (5 above).

**(4) Tests**

- **(ce)** the bound from every source, one step each and then 60 s on the toy: a stored goal of 290 and
  320 km/h; a take at 290 km/h; the unpark seed at 320 km/h; the break's speed goal with the limit set under it;
  `speed_lift` on with a command of 100 km/h and `best_climb_kmh` at 280 km/h on ground that asks: the goal
  flown is at or under 280 km/h on every step. With the limit lowered from 280 to 260 km/h in a hold at
  280 km/h, the goal flown is 260 km/h on the next step and the speed plan gets there at 0.8 m/s², with no step
  in the plan or in a control. **Counterfactual:** with the bound's line removed from `step_references` the
  290 km/h case flies 290 km/h.
- **(cf)** a take at 290 and at 300 km/h, level, both growth settings, and at 290 km/h with the collective at
  0.90: the first written command is the captured one; the goal stored and flown is 280 km/h from the take;
  281 km/h within 8 s and 11 s; never under 277 km/h; the nose asked at no more than 6 °/s; the collective at
  no more than 0.4 /s; height within 5 m; `in_band_speed` true at the end; no hand-back. And a take at
  320 km/h, the take only, no flying: the goal stored is 280 km/h (320 km/h today).
- **(cg)** 260, 270 and 280 km/h on the toy, both growth settings: a hold of 60 s (nose within 0.2°); 100 m up
  and 100 m down; a 90° turn at 270 km/h. Control left above 0.4 throughout (**bench:** 0.53 the lowest, the
  descent at 280 km/h); the nose inside ±20°; the collective at no more than 0.4 /s; the speed within 2 km/h
  of its goal; no hand-back. The lowest control left of each case is printed, not pinned.
- **(ch)** the blade-stall line is silent inside the cap: in every case of (cf) and (cg) at or under 295 km/h
  it reads +0.4 /s and is never the smallest line; at 300 km/h it reads 0.3 /s.
- **(ci)** non-finite: a NaN and an infinite stored goal, and a NaN limit, one step each: the goal flown is the
  speed plan's present value, every output finite, `in_band_speed` unchanged.
- **(cj)** (with D13-3) the line is said once on a take at 290 km/h, not at 283 km/h, not on a take with a speed
  commanded after it, not on an unpark (which keeps its own line), not with the measured speed missing.
- The digest: with D13-1 and D13-2 in, every existing bench case reads as before (no case stores a goal above
  280 km/h); a case that moves comes back with its numbers.

Build order: D13-1 with (ce), (cf), (ci); (cg), (ch); D13-2 and the replay tool; D13-3 with (cj) if U103 says
so. The Reviewer runs on it; plan-aligner checks 1.23 against OL15 and as a whole with amendment 12a (two
bounds and a lift on one speed goal). Performance, security, DoD and the merge stay once for the whole one-law
change (user, 2026-12-04).

**(5) Card 11, and its go**

Branch `feature/bl-b154-one-law`. The mission of cards 1 to 7: air start over the sea, calm, SAU off. **Flown
at 700 m above the sea**, not 500 m (flight 1's raise at 275 km/h lost 210 m; flight 2 flew there; *"consider
730 AGL ok"*). Flown by the main loop through the debug API, the user in the cockpit. Rows in this order; each
row's printed readings are read before the next row starts.

| Row | Flown | Go |
|---|---|---|
| 0 The known case | 250 km/h, level 30 s; "altitude 800", then "altitude 700" | as cards 3 and 4. It is here for its four readings (below), the numbers rows 1 and 3 are held against |
| 1 260 km/h: a hold, then the raise | "speed 260", hold 30 s; "altitude 800", then "altitude 700" | the hold as row 2's. The raise: the nose never more than 2° from the nose asked; nose rate flown under 4 °/s; control left above 0.6 on the way up and above 0.4 on the way down. **Rows 2 and 3 are flown only if row 1 meets this** |
| 2 **Hold 270** | "speed 270", **hold 60 s** | speed within 3 km/h, height within 10 m, heading within 2°, any wobble dies out, controls nearly still. Printed: the level collective, the rotor RPM, the angle of attack against the table (−6.4° at 270 km/h), the sideslip at rest against the function (−0.8°) and the trim learnt, the ball |
| 3 **The raise at 270** (hand near the collective) | at 270 km/h: "altitude 800", hold 20 s, then "altitude 700" | **the nose never more than 2° from the nose asked** (by hand in flight 2: 0.9°); nose rate flown under 6 °/s; **control left above 0.4**; no hand-back; the speed not under 245 km/h and back at 270 km/h within 30 s of levelling; height reached and held within 10 %. Printed: the collective's highest value and the seconds at its top, the climb reached, the rotor's lowest (at its top the rotor line setting the collective is expected, as at 250 km/h) |
| 4 A turn at 270 | 90° left, hold 45 s; 90° right, hold 45 s | as 1.15 (6): after the roll-out the nose at most 2° past the goal and inside 1° from 10 s after it; the bank no more than 3° past; height within 10 % |
| 5 The bound | "speed max" from 270 km/h, hold 30 s; then "altitude 600" at 280 km/h, hold | the speed goal flown 280 km/h (`ol_goal_spd` 77.8 m/s), never above; **the speed never above 290 km/h**, the descent included; `ol_line_stall` +0.4 throughout. Printed: the highest speed, control left's lowest in the descent |
| 6 **A take at 290** (the user flies) | the user takes the controls, flies level at 285 to 295 km/h (vertical speed within 2 m/s for 3 s, collective steady), then hands over | nothing jumps at the take; the speed goal flown is 280 km/h from the first step; 280 km/h within 15 s, slowing at no more than 0.8 m/s², not under 275 km/h after; the nose asked at no more than 6 °/s; height within 10 %; with U103 yes, *"Speed two eight zero."* once |

The four readings, printed for every row: the nose's largest distance from the nose asked, the highest nose
rate flown, control left's lowest, the collective's highest.

**The guard.**

- **Order is the guard.** 250, then 260, then 270 km/h, and no row is started on a row that missed its go.
  The raise at 270 km/h comes after six other changes on the card, each read first.
- **No held or written control movement** anywhere on this card (the skill's standing hazard: no stick-held
  raise at 250 km/h or more). Every change is a spoken goal with the law on all four controls.
- **The main loop's watch on rows 1, 3 and 5,** read from the trace while the row flies: the nose more than
  5° above the nose asked, or a nose rate over 6 °/s for 0.5 s, or control left under 0.5 on a raise. On any
  of them it commands the present height (the raise ends through the law, at the law's pace), the row is over
  and the card stops there. **Reckoned** from flight 1's growth: 6 °/s is passed at about 1.5 s; 20 °/s comes
  about 1.7 s after that.
- **The user's hand.** If the nose passes 15° up and is still rising: take the controls and lower the
  collective first, then the stick (flight 1: past about 20° of angle of attack the forward stick alone did
  not stop it).
- A row fails outright as on card 9 (a collective movement faster than 0.4 /s; control left under 0.4; a nose
  rate asked beyond 6 °/s).

**What the card can change in flight:** nothing new on the list. If row 1 shows the nose hunting at 270 km/h,
`k_rate_pitch` and `w_pitch` are on it; if the ball sits out at rest, the trim learns it (D10-8) and the
reading says how far the function is off.

**(6) Risks, and the second-order effect**

- **The toy is not the aircraft at 270 km/h.** The pass of (o4) and of this bench rests on flight 1's growth
  and flight 2's prevention, one flight each. Card 11's order and watch are there because of it.
- **The lowering runs the stick shorter than the raise** (bench: 0.57 at 270 km/h, 0.53 at 280 km/h). If row 1
  or 3 reads control left under 0.5 on the way down, the descent at speed needs its own look before Stage 5's
  breaks: the collective's pace down, or the routine descent's 8 m/s at speed, as a function of speed.
- **The values carried on above 250 km/h** (pedal with a raise, sideslip at rest, lift lost to the vertical
  speed) are read on rows 1 to 3 for the first time. A function that is off shows as a steady reading, not an
  upset: the trim, the ball loop and the lift row's correction take up the rest.
- **The climb left at 270 km/h is small** (bench 4.3 m/s; at 250 km/h 7.3 m/s flown). A 100 m climb holds the
  collective at its top for about 20 s. That is the regime of 1.13 at 1 g; a turn started in it adds load, and
  the card does not fly one.
- **A take far above the bound** (315 km/h and up) meets the blade-stall line lowering the collective while
  the plan raises the nose to slow. Not flown, not benched.
- **The watch's three numbers are first cuts.** Too tight and a clean raise ends early (the row is flown
  again); too loose and the user's hand is the guard.

**Second-order effect.** Stage 5 (breaks, after Stage 7) enters 1.3 g with the collective near its top from
200 km/h up; card 11's rows 1 and 3 are its first readings of the nose with the collective at its top above
250 km/h, and row 4 its first turn there. Stage 8's removal of today's law also removes the one take that is
not bounded. Stage 6a (the SAU, U78) reads the holds of rows 1 and 2: a swing at rest at 270 km/h is its trigger.

**1.24 Stage 7 groundwork (amendment 14 draft), 2026-12-11: slow flight and hover**

DCS World video game add-on; the simulated Mi-24P. **This is not the stage design.** It prepares the explore
with the user and the first flight (card 12). Nothing here is built, no number here is in force, and the
questions in (3) are not yet `U<n>` decisions: they become numbered decisions when amendment 14 proper is written
after the explore. Sources are named so each line can be checked; "user" means verbatim words on file.

**(1) What is already known or decided**

*The bands as they stand today (all existing; nothing new).*

| Speed | Who flies it with the flag present | What "speed" and "heading" mean | Source |
|---|---|---|---|
| 100 km/h IAS and up | the one law | IAS; bank steers; pedals follow the collective, the ball and the turn, not solved on yaw | `one_law.min_take_ias_kmh` 100 km/h (`flight_profile.lua:1171`), U66, A4 |
| 80 to 100 km/h | today's law, forward form (λ = 1) | as above | `lambda_forward_kmh` 80 km/h (`flight_profile.lua:661`) |
| 25 to 80 km/h ground speed | today's law, blended | blend of IAS and ground speed, of bank and pedal for heading | LV-3 section A; U12: full ground-speed vector |
| under 25 km/h ground speed | today's law, hover form (λ = 0) | ground speed; pedal turns the nose; bank only against drift | `lambda_hover_kmh` 25 km/h; user 2026-11-19: hover is *"speed (length of speed vector) is less than 25 km/h"* |

The one law's stored speed goal is bounded below at 100 km/h (D13-1, `flight_law_one.lua:651` to `:657`) and its
climb-by-speed ramp runs from 0 at 100 km/h to 1 at 135 km/h (`:694` to `:700`). Removing `min_take_ias_kmh`
(the stage table's words) therefore re-homes both, not one constant.

*Forward references to Stage 7 in this plan (each is a promise Stage 7 has to keep or withdraw).*

| What Stage 7 owes | Where |
|---|---|
| The yaw row is solved near hover like the other rows, on yaw rate toward the heading, blended by the existing λ (25 to 80 km/h) | 1.7 "Pedals" |
| `left = min(left_pitch, left_roll, left_yaw)`: the yaw part is not built; `control_left_all` is the two sticks only | 1.8; 1.22 (t 165.6 s) |
| The pedal-stop line of amendment 12 (`ped_zero` 0.10, `k_ped` 4.0 /s) is replaced by the cell form | 1.22 |
| Parked D12-1 (pedal exhaustion at 100 to 135 km/h): plan-aligner asked whether Stage 7's `left_yaw` covers the at-speed case or it needs its own card | `alignment.md` (amendment 12a questions) |
| The sideslip at rest: flat at 7.08° below 150 km/h today; near hover the exported sideslip is only the direction of a small speed (it reads +28° at 50 km/h). How the steered heading hands over to the nose's heading | 1.17 D7-1, 1.18, 1.0 |
| The pedal's effect and the collective's torque measured properly (written steps gave about twice the hand-flown table at 150 and 250 km/h: pedal 42 to 58 °/s², torque −15 to −23 °/s² per 1.0) | 1.13; section 7 "Measured first" |
| The rotor-line mark's "when not in hover" reading (under 3 m/s for 2 s) would forget the mark at once in a hover; the hover gets its own reading | 1.22 D12-5 |
| "No height: speed up" (P5, P6) kept as a strategy: a change of the speed goal when `left_yaw` is out and there is no height. Re-explored in Stage 7 | section 2; section 4 row "Left yaw at hover" |
| Y11, the hover pedal band (±0.3, only during a commanded heading change), is re-examined | section 2 |
| P12, H13, Y1, Y4 (what speed and heading mean near hover) stay as the λ blend; row 18 of section 8 says Stage 7 re-examines the blend | sections 2, 8 |
| Vortex ring stays "a table of sink bound by speed" (already in the one law: `flight_law_one.lua:1311` to `:1322`) | section 2 |
| The "Unable" line for a speed under 100 km/h is removed again | Affected files |

*The user's words on file (verbatim; file:line).*

- Hover state and commands, `plans/flight-control/explore-notes.md:947` to `:966`: *"consider flight state as
  hover when speed (length of speed vector) is less than 25 km/h"*; translate 10 km/h; *"move up/down is not a
  2 m step in altitude, it is constant climb/descent at desired vertical speed, until "hold" command"* (2 m/s);
  *"Q1 - ground speed Q2 - "speed 0" ... Q4 - fixed spot, heading and altitude ... In hover, heading change is
  possible command and must be done with pedals to induce yaw. Bank in hover is not the way to change heading.
  The slower the flight, the more gentle inputs need to be."*
- Asymmetric yaw, `explore-notes.md:224` to `:226`: *"the hind yaws much easier to left. At hover and slow flight
  a lot of right rudder is needed. That means there's not much right rudder left for additional right yaw."*
- Pedal at its stop, `docs/acceptance/2026-11-28-sortie-feedback.md:100` to `:106`: *"2 - ease collective. That
  causes slight descent -> if there's no altitude to spare, then speeding up is the only option. left yaw can get
  out of control fast and then there's no more right pedal to do anything about it. 3 - we can turn stops off if
  it helps"*.
- Climbing in a hover, `body-layer/ROADMAP/BL-B144.md` (2026-11-29): *"Increase collective/climb slowly in
  hover. If there's enough pedal authority available, we can climb. Maybe not as fast as we'd like, but within
  limits of how much pedal authority is available."* (This was once built on every upward demand and cost the
  height hold: `2026-11-29-sortie-feedback.md:241`. The words are about climbing.)
- Air density, `aircraft-layer/research/2026-11-28-mi24p-hand-flown-trim-and-transitions.md:121`: *"For hover,
  ambient air temperature and altitude play a big role. At colder air and lower altitude, there is more control
  and right pedal is more effective. Higher up and/or hot air, the opposite."*
- Leaving the hover, `2026-11-30-sortie-feedback.md:290`: *"Acceleration from hover - this is case where
  collective is raised and therefore more torque is created. Full right pedal is often needed and must be
  available to Petrovich."*
- His own hover, `2026-11-30-sortie-feedback.md:262`: *"I normally fly with SAU on. Especially my hover is wobbly
  without SAU."* And `:280`: *"my hover data could be valueble information for what control inputs are needed to
  maintain hover, as well as how I fly the hover heading turns."*
- Speeds, `2026-11-30-sortie-feedback.md:370`: *"speeds (except hover) are IAS, not TAS or ground speed."*
  And `:131`: *"80 km/h is not hover speed, not vortex ring territory yet either."*
- Scope, `2026-11-30-sortie-feedback.md:264` with the correction below it: approaches and landings are not
  Petrovich's (*"need not"*). 100 to 200 km/h is *"when intentionally flying slower to observe what is ahead"*.
- What runs away, `2026-12-03-sortie-feedback.md:215` and `:219`: *"At low speed full collective and sinking is
  VRS and the only way out is lowering collective and accelerating. Intention here is to design Petrobrain so
  that we do not end up in VRS and recovery from it is out of scope."*; *"at hover, (left) yaw can easily run
  away and must be arrested before it does. At hover pitch and bank are stable."* And `:246`: *"Hover may need
  extra attention, we need it too."* And `:376`: *"in abnormal attitude, VRS, hand back control immediately and
  say it aloud"*.
- Flown results with today's law: `2026-11-24-sortie-feedback.md:255`, *"Around 50 km/h developed left yaw,
  which quickly got out of control. Not enough right pedal."*; `2026-11-29-sortie-feedback.md:179`, *"slow speed
  (<60km/h)descend - FAIL, descended way past vertical speed limit and entered vortex ring state"*;
  `2026-11-30-sortie-feedback.md:71`, *"Hover - FAIL. slowing to 30 km/h causes descend. When slowing down right
  pedal is added too slowly -> left yaw for a while. Pedal response seems way too slow in slow flight."*; then
  `:311` (sortie 11), *"Breaks, turns, hover, slow speed descend - PASS."*
- Stage order, 2026-12-08 (section 7): *"take slow speed flight and hover before breaks."*

*Alignment (`plans/flight-law-one-law/alignment.md`).* OL10: at rest near hover means **zero drift**, not zero
bank (Finding 5: hover and a sideways translate need bank; *"Do not bank to turn to heading"*). OL11: slow flight
is gentler at either pace (*"move calmly"*, a 45° hover turn within 10 s). Finding 4: slow flight last, because
it passes today and *"its scarce control is the pedal rather than the stick, so "direction" must include where the
nose points sideways"*. Open assumptions: one gentleness scale from hover to 150 km/h would not serve; the order
in slow flight (pedal, speed, collective) is answered as above. A4's side question, *"Is slow flight to you the
same flying with smaller movements, or another way of flying?"*, has no answer on file.

*`[[BL-B144]]` and its goal check (`plans/flight-lift-vector/alignment.md`, "Goal check, 2026-11-29, mode 1
hover commands", CONCERNS).* The why: he holds the Hind still over a spot the player chose and moves it in small
steps on the player's word (unmask, shoot and guide, mask). Expectations E1 to E13 are on file. **Eight
questions are still unanswered**; only question 1 is answered early (climb slower, never leave the spot). The
user's own 9K113 hovers were at 500 to 580 m AGL; a low hover behind a ridge is the other use. `[[BL-16]]` also
carries an unbuilt item: low and slow with the rotor RPM drooping, accelerate out of it (U17).

*What today's law does below 80 km/h (all existing constants; step 3a's grep).*

| Thing | Value | Where |
|---|---|---|
| λ blend | 25 to 80 km/h ground speed | `flight_profile.lua:660`, `:661` |
| Hover heading | 0.7 rad/s shaper, at most 8 °/s (`hover_yaw_rate_max_deg_s`) | `:683`, `:684` |
| Yaw damper at every speed | `k_yaw_damp` 0.03, at most 0.25 of pedal; hover yaw-rate integral 0.03 /s | `:668` to `:677` |
| Drift hold | `k_drift_hold` 0.3 m/s² per 1 m/s sideways (about 1.7° of bank) | `:689` |
| Hover pedal band (Y11) | ±0.3 during a commanded heading change, widening to no bound at 80 km/h | `:699`, `:700` |
| Gentleness | goal jerk 0.5 m/s³ at hover to 5 m/s³ at 80 km/h; gain schedule 0.3 at rest to 1.0 at 150 km/h | `:707`, `:708`, `:147`, `:148` |
| Pedal at its stop | ease the collective; within 5 m of the floor, speed up to 60 km/h (`pedal_recovery_speed_kmh`, user: *"60 for now"*) | `:1105`, `:1111` |
| Vortex ring | sink at most 4 m/s under 50 km/h IAS, tapering to 2 m/s under 25 km/h | `flight_control.lua:292` to `:298` |
| Hand-back | under 40 km/h IAS and sinking over 6 m/s; yaw over 40 °/s for 2 s (one law) | `flight_profile.lua:1591` to `:1594` |
| Spoken | "Unable to maintain hover.", silent above 25 km/h ground speed | `body-layer/src/belief/flight_authority.py:329` |

No existing constant governs: a spot hold, a translate, a continuous move up or down, a lower stop for a
commanded descent, a yaw cell, a pedal-left measure, or an in-ground-effect term.

*Measured already (so card 12 does not fly it again from nothing).* The user's hand-flown hover of 2026-11-28
(`aircraft-layer/research/2026-11-28-mi24p-hand-flown-trim-and-transitions.md`; about 925 m ASL, temperature
unknown, ground speed, one sortie): collective +0.50 at hover, +0.42 at 30 to 50 km/h, +0.25 at 50 to 70 km/h,
about 0 at 70 to 90 km/h; right pedal −0.56 at hover, −0.36 at 30 to 50 km/h, −0.24 at 50 to 70 km/h, about 0 by
70 to 90 km/h; nose +2° to +3.5° at hover; the right pedal's cap −0.569 with the adjustable stops on and at
least −0.676 with them off, so **0.01 to 0.04 of right pedal is left in the hover with the stops on**. Slowing
to a hover took 20 to 50 s with the nose at a median +5° to +8°; leaving it took 8 to 14 s to 80 km/h with the
nose at −9° to −10° and the pedal on its stop. Sortie 10's hover block (`2026-11-30-pilot-reference-
technique.md`, section 4) gives levels only, not gains (SAU off, *"wobbly"*). So "no flight under 50 km/h has
been measured" means: **no written steps, no effect of any control, no steady readings at stated air density,
and nothing with the debug-flight tool.** The levels exist.

*Agent memory (grep and `memory-search.py`, every role).* The λ mock trap: a test harness without `Position`
reads as hover everywhere (implementer). IAS against ground speed: a number mirrored from a sibling constant
may carry the other speed (reviewer). A wobbly hand-flown reference sizes levels and directions, not gains
(architect; the user's own rule). The pedal stops are device 19, SPUU-52 (investigator). A take-back blamed on
the rotor line was the pedals on their stop: read `ol_lim` and `out_pedals` (architect, card 9c). LV-3's
diagram was not redrawn after the user's correction (plan-aligner): amendment 14's diagrams are redrawn, not
patched.

**(2) What is not known: card 12, the reference flight (draft)**

*How it is flown.* `body-layer/tools/flight_test.py`, recorder first, over flat ground or the sea, calm air,
SAU off for the tool's rows (as on every one-law card). **Today's law flies underneath** (a take under 100 km/h
uses it even with the flag, U66), so the card measures the aircraft, not the one law. The tool flies `goal`,
`steps` and `move`; the user flies what the tool cannot (low height, sideways slides, his own transition).
Tool rows at 500 m AGL (the user's own hover height for a shot, and the height the tool's data is trusted at).
Row 0 is written down before anything moves, because of the user's words on air density.

| Row | Flown by | What is flown | What is read | What the reading decides |
|---|---|---|---|---|
| 0 Conditions | user says, trace | Outside air temperature, mission height ASL, fuel and stores, wind, adjustable stops on or off | as said | Every number below holds for these conditions only. Whether the card is flown twice (stops on, stops off) |
| 1 Rest ladder | tool, `goal --speed` | Level at 500 m AGL, one heading: 100, 80, 60, 50, 40, 25 km/h, then 0. 30 s at rest each | Collective, pedal and pedal left to the stop, nose, bank, exported sideslip, rotor RPM, ground-speed components | The expected pedal and collective as functions of speed below 150 km/h (today: flat 7.08° and the pilot's ratios at 50 and 100 km/h). The speed where the sideslip stops meaning a direction. The speed where pedal left falls under 0.2: where `left_yaw` starts to matter, and where the blend should sit |
| 2 Written steps | tool, `steps --size 0.05` | At 0, 25, 50 and 100 km/h: ±0.05 on stick, roll stick, pedals, collective, 1 s each, 4 s rest | First effect of each control on pitch, roll and yaw acceleration and on lift; the delay; the collective's torque on yaw | The yaw row's cells (pedal authority, torque) and whether "about twice the table" holds at hover. The hover cells for the stick. Whether one fitted function of speed joins these to the 150 and 250 km/h cells |
| 3 Collective at hover | tool, `move collective` | At 0 km/h: +0.05 and +0.10, ramps of 0.5 s, 2 s and 5 s, held 5 s; then the same lowered | Yaw rate before the pedal answers; pedal needed per 0.1 of collective; pedal left at the top; climb or sink reached; rotor RPM lowest | The cell form of the pedal-stop line. How fast "move up" can be at this air density (is 2 m/s inside the pedal?). The collective's pace near hover |
| 4 Pedal at hover | tool, `move pedals`; then `goal --hdg` | ±0.05 and ±0.10 held 3 s; then heading 45° right, back, 45° left, back | Yaw rate reached per pedal (the nose's own damping); left against right; pedal used in an 8 °/s turn; height and spot kept through the turn | The yaw generator's rate, acceleration and jerk. Whether 8 °/s to the right is inside the pedal. Y11's ±0.3 band: kept, resized or gone |
| 5 Slides | **user** | From a hover at 500 m AGL: slide right, left, back at about 10 km/h, 10 s each, nose held | Bank per sideways speed; pedal change; what the exported sideslip and the ground-speed components read; collective change | What replaces the sideslip near hover. The drift hold's size (0.3 m/s² per 1 m/s today). `[[BL-B144]]`'s translate |
| 6 In and out | tool, then **user** | Tool: speed 150 to 0, hold 30 s, 0 to 150 km/h, at today's law's pace. User: the same once as he flies it, SAU as he likes | Pedal and collective peaks, rotor RPM lowest, nose angles, height kept (±10 % of AGL), time taken, the speed where the pedal starts working | The handover band between the at-speed content and the hover content. The pedal for leaving the hover. Whether parked D12-1 (100 to 135 km/h) is covered by the same cell |
| 7 Low hover | **user** | A steady hover at about 10 m AGL and at about 40 m AGL, 20 s each | Collective and pedal at rest at each height | Whether ground effect is in the game's model at all, and whether the hover's expected collective and pedal left need a height term (it matters for a hover behind a ridge) |
| 8 Slow descent (only on the user's word, last, from 800 m AGL) | tool, `goal --agl` | At 0 and at 30 km/h: sink 1, 2, 3 m/s held 10 s each. Not past today's caps unless the user says so | Collective needed per sink; whether the sink grows at a held collective; vibration in the lift reading | Whether the 2 m/s and 4 m/s caps have margin or are tighter than needed. The onset itself is **not** sought: the user's rule is to stay out, and recovery is out of scope |

*Guards.* The tool's own: nose beyond ±30°, bank beyond 60°, under 300 m AGL; a manoeuvre starts only settled,
at or above 400 m AGL, collective with room both ways. **Three things in the tool do not fit a hover card and
need a testing-aid change first (light path, main loop):** its sink guard is 15 m/s, which near hover is far
inside a vortex ring (wanted: about 5 m/s under 50 km/h, first cut); it has no yaw-rate guard, and left yaw is
what runs away at hover (wanted: about 30 °/s for 1 s, first cut); and nothing ends a raise when the pedal sits
on its stop (wanted: pedal within 0.03 of the stop for 3 s ends row 3, first cut). The speed guard already
switches itself off when a manoeuvre starts under 100 km/h (`flight_test.py:429`). With the stops on, a
+0.05 right-pedal step from 0.01 to 0.04 of pedal left cannot be flown: rows 2 and 4 either step left only or
are flown with the stops off (question 8). A row that today's law cannot hold (it failed a hover on
2026-11-30 before it passed) is flown by the user by hand, and the card says so.

*What card 12 cannot give.* A second air density (one mission, one temperature): the margin to the pedal stop
is read at one point, and the design has to say what it assumes elsewhere. Wind: calm air only, as every
card so far.

**(3) Open questions for the user (for the explore; about the aircraft and the cockpit)**

1. **You are in the front seat on the sight and he is hovering. What are you watching that tells you the hover
   is good, and what movement would make you take the controls?** *Changes:* what the hover protects first
   (spot, heading or height), and how tight each is held.
2. **When you ask for a hover at 30 m behind a ridge, and at 500 m for a shot: is the height you mean above the
   ground under you, or the altitude you had? How much may it wander before it bothers you?** *Changes:* the
   height reference near hover, and whether ±10 % of AGL (3 m at 30 m) is the right tolerance low down.
3. **In wind, hovering: where does the nose go, and what do you give up when the pedals cannot hold it where
   you wanted: the heading, the spot, or the height?** *Changes:* the order when right pedal runs out with
   nothing asked of him (today: ease the collective, then speed up to 60 km/h; `[[BL-B144]]`'s question 8).
4. **How do you slow from 200 km/h to a hover: where does it start, what do the nose and the collective do,
   how long does it take, and at what speed does it begin to feel like a different way of flying?**
   *Changes:* whether slow flight is the same law with smaller movements or has its own content, where the
   handover sits (25 to 80 km/h today), and the pace of the slowing.
5. **And leaving the hover: what do you do with nose, collective and pedals, what do you accept on the way
   (height lost, the nose swinging left), and when is it over?** *Changes:* the departure's pace and what may
   give during it; whether full right pedal there is a limit he flies against or a state he must not sit in.
6. **When do you fly between 30 and 100 km/h on purpose, for how long and how high, and what should he hold
   there?** *Changes:* whether that band needs holding quality of its own or is only passed through, and which
   speeds card 12 rests at.
7. **Descending slowly or straight down from a hover: what rule do you fly, what tells you in the cockpit that
   a vortex ring is starting, and would you rather he keeps a sink number or keeps some forward speed?**
   *Changes:* vortex ring as a limit (a sink bound by speed, as now) or as a strategy (he adds speed, or
   refuses a vertical descent and says so), and whether card 12 flies row 8 at all.
8. **The nose starts going left with full right pedal. What do you do first, and does it change with height?
   Do you fly with the adjustable stops on, and should he?** *Changes:* where `left_yaw` ranks and what it
   moves, the "no height: speed up" strategy, and whether card 12 is flown stops on, off or both.
9. **You hover with the SAU on. Should he?** *Changes:* whether the SAU question (Stage 6a) comes back for the
   hover alone, and whether card 12's hand-flown rows are SAU on.
10. **What weather and loads do your missions have, and should he tell you before slowing down that a hover
    will not hold today?** *Changes:* whether he checks the margin before entering a hover or finds it on the
    way in, and what conditions card 12 is flown in.
11. **The hover words ("hold", "move left", "move up", "move down", a heading at hover): the eight questions of
    2026-11-29 are still open** (`plans/flight-lift-vector/alignment.md`, "Questions for the user" under the
    hover-commands goal check: the pedal against "move up", how low "move down" goes, whether "speed 0" pins the
    spot, which spot "hold" holds and how close, combining moves, park and unpark during a move, hover words
    above 25 km/h, a held low hover with the pedal on its stop). **Asked in the same conversation, since the
    hover he flies and the words that move it are one picture to the pilot.** *Changes:* whether Stage 7
    builds the spot hold and the vertical rate as goals from the start, or `[[BL-B144]]` adds them after.

**(4) Stage 6a: what the evidence says**

The plan builds 6a only if a card still shows a swing at rest. Card 11's two holds, read from its trace
(`docs/acceptance/logs-2026-12-11/b154-card11/trace.jsonl`, first time base; a reading, 2026-12-11):

| Hold | Heading | Bank | Roll rate | Nose | Stick, roll stick (spread) |
|---|---|---|---|---|---|
| 250 km/h, t 438 to 498 s | 314.99° to 315.01° | 0.45° to 0.50° | within ±0.04 °/s | −4.62° to −4.57° | 0.001, 0.000 |
| 270 km/h, t 641 to 701 s | 314.65° to 315.18° | 0.09° to 1.39° | −0.55 to +0.42 °/s | −6.63° to −6.08° | 0.002, 0.002 |

The swing that named the stage (1.14) was heading ±2° to ±4°, bank ±5° to ±8°, period 15.3 s at 250 km/h.
Neither hold shows it; the 270 km/h spread is a settling drift, not a cycle. After row 4's turns the nose was
within 0.2° and 0.5° of the goal 10 s after the roll-out. **So the trigger is not met at 250 to 280 km/h, and
6a is not built on this evidence.** Only card 11's holds were read for this note; the holds of cards 5 to 10
(150 to 250 km/h) were accepted on their own cards. The question does not close for the hover: the user hovers
with the SAU on, and Stage 7's first hover holds are where a swing at rest would next show (question 9). 6a
stays conditional, with that as its next trigger.

**Risks and unknowns of this groundwork.** Today's law may not hold every rest of row 1 at 500 m AGL out of
ground effect (pedal left 0.01 to 0.04 with the stops on): rows then fall to the user's hands and give levels,
not effects. Whether `steps` and `move` behave under today's law below 80 km/h is untried (the step aid says
whichever law flies; no flight has done it). Whether the exported IAS is usable under about 40 km/h is not
known; the card reads ground speed in calm air. Removing `min_take_ias_kmh` touches D13-1 and the climb-by-
speed ramp. Stage 7 is this role's step 6a shape (take, hover state, translate, move, hold: co-moving fields,
some written by the pilot's word): amendment 14 proper needs the Co-moving Fields table, built by grep.

**Second-order effect.** Card 12's yaw cells also answer the parked D12-1 at 100 to 135 km/h and replace the
pedal-stop line of amendment 12; its rest ladder gives Stage 8 the numbers to judge today's hover rows against
when the old law goes; and answers 1, 2 and 11 decide whether `[[BL-B144]]` is a separate build or part of
Stage 7.

**Explore answers, 2026-12-11 (user, verbatim; questions 1 to 4 of 1.24).**

1. *"stability in pitch, bank, yaw, alt. Ground speed 0 or whatever user set goals require."*
2. *"default: radar alt. If player specifies 'barometric' then barometric alt. -> normal altitude behaviour"*
3. *"nose to user set heading. If unable to maintain, speed up for control."*
4. *"speed up for control"*

Follow-ups (main loop asked: which way and how fast he speeds up; hovering 30 m behind a ridge; the
adjustable pedal stops), and questions 5 to 7:

- a. *"straight ahead, 60 km/h should be enough"*
- b. *"no special case"*
- c. *"I use them, Petrovich turns them off durign his control, on at hand back"* (main-loop note: whether
  anything today switches the adjustable stops is to be checked; the trace's stops-off pedal seed exists, a
  switch on take and hand-back was not found in a first grep. New requirement for Stage 7 if absent.)
- 5. *"use the older behaviour as reference. I set speed and Petrovich flies to it, whether it is in the hover
  regime or not."*
- 6. *"acceleration, use older model as reference"*
- 7. *"rarely"*

Remaining questions (descent, SAU, weather; the open hover-command questions of 2026-11-29):

- SAU: *"only if needed, try to get to it without"*
- Weather: *"ingore"*
- Descent: *"use older law as reference"*
- And, for everything slow: *"The older law (on 'main' branch) did hover and slow speed behaviour well. Use that
  as reference. That way you get many questions answered already."* (Main-loop note: so the hover-command
  questions of 2026-11-29 (move down's floor, "speed 0" holding the spot, which spot "hold" keeps, combining
  moves, park/unpark during a move, hover words above 25 km/h) are answered by what today's law does on
  `main`; amendment 14 reads them off the code and states each, and asks only where today's law has no answer.
  "Move up" with little right pedal and a held low hover at the pedal stop: speed up straight ahead to 60 km/h
  (a, 3, 4).)

**1.25 Stage 7 (2026-12-11): slow flight and hover (amendment 14)**

DCS World video game add-on; the simulated Mi-24P. Architect pass on `feature/bl-b154-one-law` at `7ca423f4`.
Design and plan only; no code is changed by this pass and nothing was run. Every number is **measured** (a
flight record or a research note), **read** (in the code at `7ca423f4`, with file:line), **reckoned** (by hand
in this pass, not benched), **existing** or **first cut**. The specification is the block "Explore answers,
2026-12-11" above; 1.24 is the groundwork. Where the two disagree with something older in this plan, the
answers win and the older text is marked below.

**(1) The decision: the one law flies slow flight and hover with today's law's content, read behind the same λ**

The user: *"The older law (on 'main' branch) did hover and slow speed behaviour well. Use that as reference."*
So Stage 7 does not design a hover. It carries today's law's slow-flight content into the one law, each piece
in the one law's own form (a goal, a plan's bound, a movement, or an input), blended by the λ today's law
already computes. Nothing is switched: every blend is a function of speed, 0 at 25 km/h and 1 at 80 km/h of
forward ground speed (**read:** `flight_control.lua:655` to `:668`, fed with `est.v_g_f` at `:5303`).

Three ways were weighed.

| Way | What it is | Verdict |
|---|---|---|
| A. Keep two laws, today's law under 100 km/h | the seam as it is, for good | **No.** The law is chosen at the take and never swapped in the air, so "speed 0" from 150 km/h is flown by the one law anyway. Stage 8 could not delete today's law. Not one law |
| B. Blend the two laws' control outputs by λ | both run, outputs mixed | **No.** Two sets of integrators and references on one aircraft; each sees the other's movement as a disturbance. Stage 8 could not delete today's law |
| **C. One law, today's slow-flight content behind λ** | below | **Recommended, and what this section plans** |

*Inherited as it is (the number, the function and the meaning; only the home changes).*

| What | Today's law (read) | In the one law |
|---|---|---|
| λ itself, 25 to 80 km/h of forward ground speed; a missing ground speed reads 1.0 (the forward form), never a hover | `flight_control.lua:655`, `:5303`; `flight_profile.lua:660`, `:661` | read from the shared estimator (`measured.lambda`); the estimator is shared code and stays after Stage 8 |
| "Speed" near hover is forward ground speed: `v_m = λ × IAS + (1 − λ) × forward ground speed`. "Speed 0" is stopped over the ground along the nose | `:2865`, `:1236`; `M.get_take_speed_kmh` `:6733` | the speed plan and its correction use `v_m` |
| No sideways drift: sideways acceleration asked = `λ × (the turn's) + (1 − λ) × (−0.3 m/s² per 1 m/s of sideways ground speed)`, about 1.7° of bank per 1 m/s | `:3105`; `k_drift_hold` 0.3 | the same sum, as the sideways part of the wanted acceleration (1.3); the bank it needs comes out of `M.direction` as at speed. OL10: at rest near hover means zero drift, not zero bank |
| Who turns the nose: the bank at speed, the pedals at hover. Expected yaw rate = `λ × (what the bank gives) + (1 − λ) × (the heading plan's rate)` | `:2936`, `:3648` | the same sum; the heading plan's rate reaches the pedals at weight `(1 − λ)` and the bank at weight λ |
| A hover turn is calm: at most 8 °/s, and slower as right pedal runs short, never under 30 % of it (2.4 °/s) | `:1979` to `:1984`; `hover_yaw_rate_max_deg_s` 8, `pedal_turn_rate_floor_frac` 0.3 | the heading plan's top rate near hover, as a function of pedal left (D14-5) |
| The hover pedal: a movement of 0.03 /s per 1 °/s of yaw-rate error, plus damping of yaw nothing explains (0.03 per °/s, at most 0.25) | `:3656` to `:3661` (`k_yaw_rate_i` 0.03); `k_yaw_damp` 0.03, `yaw_damp_max` 0.25 | the same two, written as pedal movements, at weight `(1 − λ)` (D14-6). The one law's pedals are already "today's pedal content written as movements" (1.7) |
| A take at hover holds the heading, not a bank, however much bank there is | `:1197` to `:1203` | the same rule in `init_at_take` |
| Gentler when slower: the gain schedule 0.3 at rest to 1.0 at 150 km/h | `flight_profile.lua:147`, `:148` | already in every row of the one law (`schedule`, `flight_law_one.lua:428`) |
| Sink bound by speed: 8 m/s routine from 80 km/h up, 4 m/s at 50 km/h, 2 m/s at rest | `flight_control.lua:292` to `:298`, `law_routine_rate_band` `:1622` | already in the one law's height row (`flight_law_one.lua:1311` to `:1322`). **Nothing to build** |
| Speed in band at "speed 0": the band is never under 1 m/s | `speed_band_min_mps` 1.0, `flight_profile.lua:693` | `step_bands` uses it |
| A commanded height under 50 m AGL lowers the floor to that height | `flight_control.lua:2012` to `:2014` | already so (`flight_law_one.lua:781` to `:787`) |
| "Unable to maintain hover.", once, under 25 km/h ground speed | `flight_authority.py:287` to `:330` | the same line and gate, fed by the one law's own flag (D14-8) |
| The adjustable pedal stops off while he flies, on at hand-back | body-layer sequences, (5) below | **already built; nothing new in the law** |

*Re-expressed (today's law has it as a rule or a second loop; the one law gets it as an input or a bound).*

| What | Today's law | In the one law | Why not as it is |
|---|---|---|---|
| A climb near hover limited by right pedal left | a graded cut of the climb under 60 km/h, and an "ease" of 0.5 m/s² down when the pedal is near its stop with height to spare (`:1803` to `:1829`, `:2277` to `:2291`) | **one more line on the collective's raise**, beside control left, rotor RPM and blade stall: the pedal line (D14-7). This is the parked D12-1 taken up for slow flight only | protections are inputs; a second vertical demand that overrides the first is the rule shape amendment 12a parked |
| Pedal out: speed up | two triggers pushing the speed reference to at most 60 km/h, **never above the commanded speed** (`:2747` to `:2772`: `min(speed_goal, 60 km/h)`), so in a commanded hover it does nothing | **a change of the speed goal** to 60 km/h, said aloud (D14-8) | the user's answers 3, 4, a and b are newer than the code: *"If unable to maintain, speed up for control"*, *"straight ahead, 60 km/h should be enough"*, *"no special case"*. Today's law cannot do that in a hover |
| The hover turn's second-order shaper (0.7 rad/s) | `:1971` | the heading plan's generator with hover bounds (D14-5) | the one law has one generator for every goal (1.2); the result asked is the same: 45° inside 10 s, no overshoot |
| Goal jerk 0.5 m/s³ at hover to 5 m/s³ at 80 km/h | `:3015` | the speed plan's own bounds times the gain schedule (0.3 m/s³ at rest, **reckoned**) | already gentler than today's |

*Not carried.*

- **The hover pedal band (Y11, ±0.3 during a commanded heading change;** `flight_control.lua:3871` to `:3881`**).**
  It bounded an integrator. The one law moves the pedals at no more than 0.8 /s and the turn's rate already
  falls with pedal left. Card 12 prints the pedal used in the 45° turns; if a turn uses more than 0.3 it comes
  back as a bound on the plan's rate, not on the pedal.
- **"Hold the nose while slowing" as its own band (100 to 130 km/h,** `:3640` to `:3651`**).** The one law
  has flown 100 to 135 km/h with the pedals on the sideslip (cards 9c, 10). It stays so down to 80 km/h.
- **Today's law's own speed cap of 1.4 m/s².** See D14-3: the old value is used under 80 km/h only.

***Decision REVISED 2026-12-11 (amendment 14), of 1.7 "Pedals" and 1.8:*** *"Near hover (Stage 7) the yaw row is
solved like the others"* and *"`left = min(left_pitch, left_roll, left_yaw)`"* are **not built in this stage**.
What forced it: the user's direction to use today's hover as the reference, and that no pedal effect has ever
been measured under 150 km/h (at 150 and 250 km/h the written steps gave about twice the hand-flown table, and
at speed a yaw row moved the pedals five to eight times more than the pilot). Today's yaw loop passed in flight
(sortie 11). Card 12 measures the pedal's effect and the collective's torque at 0, 50 and 100 km/h; a yaw row
is taken up only if card 12 shows the inherited loop too slow (the 2026-11-30 complaint: *"right pedal is added
too slowly"*). The original sentences stay where they are, with this pointer.

**(2) Design Overview (diagrams)**

*Diagram 14: the speed regimes, and what λ hands over.* Speeds are km/h; under 80 km/h "speed" is forward
ground speed.

```mermaid
flowchart LR
    subgraph H["0 to 25 km/h: hover content (lambda = 0)"]
        H1["speed = forward ground speed"]
        H2["pedals turn the nose, at most 8 deg/s"]
        H3["bank only against sideways drift"]
        H4["sink at most 2 to 3 m/s"]
    end
    subgraph B["25 to 80 km/h: both, mixed by lambda"]
        B1["each value = lambda x forward + (1 - lambda) x hover"]
        B2["pedal line bounds a raise, fading out 60 to 80 km/h"]
        B3["sink bound 3 to 8 m/s by speed"]
    end
    subgraph F["80 km/h and up: forward content (lambda = 1), as flown on cards 1 to 11"]
        F1["speed = IAS"]
        F2["bank turns, pedals on sideslip"]
        F3["100 to 135 km/h: climb's performance end opens"]
        F4["135 km/h: ground's speed lift ends here"]
        F5["280 km/h: top of the speed goal"]
    end
    H -->|"speed up: about 40 s to 80 km/h"| B --> F
    F -->|"slow down: same plan, same bounds"| B --> H
```

*Diagram 15: who owns what near hover.* One law, one set of plans; λ only chooses the content.

```mermaid
flowchart TD
    G["Goals from the player: speed, heading, height (radar by default, barometric if said)"]
    E["Estimator (shared): IAS, forward and sideways ground speed, lambda, yaw rate, pedal stops learnt"]
    P["Three plans, S-curved: speed in v_m, heading, height"]
    W["Wanted acceleration: forward, sideways (turn x lambda + drift hold x (1 - lambda)), up"]
    A["Wanted attitude: nose and bank"]
    S["Solve: stick, roll stick, collective (as at speed)"]
    Y["Pedal movement: forward content x lambda + hover yaw loop x (1 - lambda) + with the collective"]
    L["Collective's lines: control left, rotor RPM, blade stall, and the pedal line"]
    X["Speed-up for control: changes the speed goal to 60 km/h, says so"]
    G --> P
    E --> P
    P --> W --> A --> S
    P -->|"heading plan's rate x (1 - lambda)"| Y
    A -->|"bank's turn x lambda"| Y
    E -->|"pedal left"| L
    L -->|"bounds the raise"| S
    S -->|"collective moved"| Y
    L -->|"pedal on its stop and something getting away, 1 s"| X
    X --> G
```

*Diagram 16: the right pedal runs out.* One strategy, no special case (answers 3, 4, a, b).

```mermaid
flowchart TD
    N["Slow flight or hover, under 60 km/h. Right pedal has room."]
    C["Pedal left under 0.15: the pedal line slows any raise of the collective"]
    Z["Pedal left 0.05 or less: no raise at all"]
    Q{"For 1 s: is something he must hold getting away? Nose more than 5 deg left of its heading and still going; or height under its 10 percent band and sinking; or the floor asking for lift"}
    K["Stays: holds what the pedal allows. A commanded climb is slower or waits. Nothing said."]
    U["Speed goal becomes 60 km/h, straight ahead along the nose. Heading goal and height goal unchanged. Says: Unable to maintain hover. Speed six zero."]
    R["About 12 s later: 60 km/h. Pedal has room again, nose returns to the player's heading, height returns to its goal."]
    D["He holds 60 km/h until the player says a speed (U104)"]
    HB["Yaw beyond 40 deg/s for 2 s at any point: hand-back, urgent line (U73, existing)"]
    N --> C --> Z --> Q
    Q -->|no| K --> N
    Q -->|yes| U --> R --> D
    U -.-> HB
```

*Diagram 17: the adjustable pedal stops, at take and hand-back.* **Already built** (read, (5)); the diagram is
what exists, plus the one gap D14-10 tests.

```mermaid
sequenceDiagram
    participant P as Player
    participant L as Flight law in DCS (Lua)
    participant B as Body-layer
    participant S as Stops switch (SPUU-52 power)
    Note over S: ON, the player flies with them
    P->>B: "you have controls"
    B->>L: take
    L-->>B: mode becomes m1
    B->>S: OFF (sequence controls-to-petrovich)
    Note over L,S: right pedal reaches about 0.68 instead of 0.57. The law learns the real stop.
    P->>B: "I have controls" (or any forced hand-back)
    L-->>B: mode becomes off
    B->>S: ON (sequence controls-to-player, any cause)
    Note over P,S: the player has their stops back
    Note over L,B: gap to test: link lost over 5 s. The law hands back alone, body-layer learns it only when the link returns.
```

**(3) What is built (D14-1 to D14-12)**

*What already governs this (step 3a; grep of `aircraft-layer/dcs-export/Petrobrain/` and
`body-layer/config/defaults.toml` at `7ca423f4`).* `lambda_hover_kmh` 25, `lambda_forward_kmh` 80,
`hover_yaw_rate_max_deg_s` 8, `hover_omega_heading` 0.7, `k_yaw_rate_i` 0.03, `k_yaw_damp` 0.03,
`yaw_damp_max` 0.25, `yaw_damp_v_floor_mps` 5, `k_drift_hold` 0.3, `speed_band_min_mps` 1.0,
`pedal_ceiling_seed_positive` 0.678, `pedal_ceiling_margin` 0.05, `pedal_ceiling_tau_s` 5,
`pedal_no_height_margin_m` 5, `pedal_recovery_speed_kmh` 60, `pedal_turn_rate_floor_frac` 0.3,
`pedal_truly_pinned_margin_frac` 0.02, `pedal_ceiling_ease_accel_mps2` 0.5, `schedule_gain_min` 0.3,
`schedule_full_speed_kmh` 150, `speed_accel_cap_mps2` 1.4 (today's law) and `one_law.speed_accel_cap_mps2` 0.8,
`routine_descent_full_ias_kmh` 80, `vrs_ias_threshold_kmh` 50, `vrs_max_descent_mps` 4,
`vrs_tight_max_descent_mps` 2, the hand-back's `handback_vrs_ias_kmh` 40 with 6 m/s and `handback_yaw_rate_deg_s`
40 for 2.0 s, `one_law.min_take_ias_kmh` 100, `one_law.best_climb_kmh` 135, `takeover_level_bank_deg` 5,
body-layer `PEDAL_BINDING_SPEECH_MAX_KMH` 25, `MAX_IAS_KMH` 280, `FLOOR_AGL_M` 50. **Each is reused where
named below.** New constants are listed in D14-11; for each, no existing constant governs it.

*D14-1. `min_take_ias_kmh` stops meaning three things.* **Read:** it is the take seam
(`flight_control.lua:5961`, `:5962`), the lower bound of the speed goal (`flight_law_one.lua:656` to `:662`)
and the foot of the climb-by-speed ramp (`:699` to `:711`).

- The speed goal's lower bound becomes **0 km/h** (`M.speed_goal_bounded`: 0 to `limits.max_ias_kmh`).
  Body-layer already bounds a spoken speed to 0 to 280 km/h (`clamp_speed`). *Superseded 2026-12-11
  (amendment 14): D13-1's lower bound of 100 km/h, and U66's "a speed under 100 km/h is flown as 100 km/h".*
- The climb-by-speed ramp keeps its numbers under its own name: `one_law.climb_open_lo_kmh` **100 km/h**
  (**measured**, card 9c: break-offs at 100 km/h with the collective at its top) to `best_climb_kmh` 135 km/h.
  Under 100 km/h the climb's performance end is shut (the routine 8 m/s), as now at 100 km/h. Nothing about
  the ramp changes in flight.
- The ground's speed lift (D12-10) and the ground slow-down's foot (D9-6) keep `best_climb_kmh` 135 km/h. So a
  commanded 60 km/h into ground that asks for a full climb is lifted toward 135 km/h as a commanded 100 km/h is
  today, and a commanded hover in front of rising ground the routine climb cannot follow is lifted too. That
  is the user's *"no special case (also behind a ridge)"* read for ground: it is said in the risks.
- `min_take_ias_kmh` is left with one reader, the take seam. **It stays 100 km/h until card 12 part B has its
  go, then becomes 0** (one changed value, its own commit), and the name is deleted with the seam in Stage 8.
  It is added to the in-flight keys (testing aid) so part B can be flown before the default moves.
  *Superseded 2026-12-11: the stage table's "`min_take_ias_kmh` removed" in Stage 7.*

*D14-2. λ and the ground speeds enter the one law.* `read_inputs` gains `lam` (`measured.lambda`), `v_g_f`
and `v_g_r` (forward and sideways ground speed, m/s). **Missing or non-finite:** λ reads 1.0 and the hover
content is off (today's rule: never a hover that only looks plausible); with λ under 1 and `v_g_f` missing,
`v_m` falls back to IAS, as today's law does (`:2865`); with `v_g_r` missing the drift hold asks nothing.
Every use of λ is bounded 0 to 1 where it is read.

*D14-3. Speed.* The speed plan, its correction and `in_band_speed` use `v_m`. The plan's bound on
acceleration is `(1.4 − 0.6 × λ) m/s²` times the gain schedule: today's law's 1.4 m/s² at hover
(the user: *"acceleration, use older model as reference"*), the one law's 0.8 m/s² (U80) from 80 km/h up.
**Reckoned:** 0.42 m/s² at rest, 0.54 m/s² at 80 km/h; **0 to 80 km/h in about 40 s**, 80 km/h to a stop the
same (today's law: about 34 s; the one law unchanged would take about 60 s; the user by hand: 8 to 14 s out,
20 to 50 s in, **measured**). Card 12 reads the real times of both laws. The band's floor is
`speed_band_min_mps`. Above 80 km/h nothing changes (digest).

*D14-4. Sideways.* The sideways acceleration asked is the sum in (1). The drift hold's ask is bounded to what
5° of bank gives (0.86 m/s², **first cut**: three times what 1 m/s of drift asks), so a bad ground speed
cannot ask a large bank near the ground. The bank limit near hover is otherwise the ordinary one.

*D14-5. Heading.* Four things read λ.

- **The heading plan's bounds** (`heading_row`). Top rate: `λ × (the bank limit's turn rate) + (1 − λ) × 8 °/s
  × clamp(pedal left ÷ 0.15, 0.3, 1)`. Acceleration: `λ × (as now) + (1 − λ) × 4 °/s²`; jerk:
  `λ × (as now) + (1 − λ) × 8 °/s³` (**first cuts**, new: `hover_yaw_accel_deg_s2`, `hover_yaw_jerk_deg_s3`).
  **Reckoned:** 45° in about 8.6 s (2 s up, 3.6 s at 8 °/s, 2 s down, 0.5 s of rounding at each end), inside OL11's 10 s.
  **A fault this closes:** as built, the turn's jerk is `3.4 m/s³ ÷ speed` with the speed floored at 1 m/s,
  which at rest is 195 °/s³, and the top rate is the bank's turn rate at 1 m/s. Neither is a sane value at
  hover; both are multiplied by λ here and so are zero there.
- **The wanted yaw rate** and the expected one: the sums in (1). The heading correction at hover is on the
  nose's own heading against the plan (`k_psi`, existing).
- **The steered heading.** The sideslip's offset (1.14 D4-2) is multiplied by λ: at hover the steered heading
  is the nose's heading. The sideslip's trim learns only at λ = 1. The pedals' sideslip term (D10-5) and the
  turn's pedal (D5-1) are multiplied by λ with the rest of the forward pedal content.
- **The take** at λ = 0 holds the heading, not a bank (today's rule).

*D14-6. Pedals.* `pedal movement = λ × (the forward movements, as built) + (1 − λ) × (0.03 /s per °/s × (wanted
yaw rate − yaw rate)) + damping + the movement with the collective`. The damping (`M.yaw_damping`) compares
the yaw rate with the expected one of (1) in place of the bank's alone. The movement with the collective
(`rho_d`) is unchanged; its table's lowest point is 50 km/h (0.37 per 1.0) and is held below. Bounded by the
pedal's pace (0.8 /s) and the learnt stops, as now. **Missing yaw rate:** the hover part is 0 for the step;
if λ is under 1 and it stays missing, the pedal axis is "missing" and the existing output hold hands back.

*D14-7. The pedal line: right pedal left bounds the collective's raise.* The parked D12-1, in the form today's
law grades a climb by, for slow flight only.

```
pedal_left = (learnt right stop − right pedal now) ÷ 1.0          (of the full travel; 0.118 in the measured hover, stops off)
line_ped   = clamp( k_ped × (pedal_left − 0.05), −c_pace × hold, +c_pace )
fade       = clamp( (IAS − 60) ÷ 20, 0, 1 )                        (0 at 60 km/h, 1 at 80 km/h)
line used  = line_ped + fade × (c_pace − line_ped)                 (at 80 km/h and up: full pace, no line)
```

`k_ped` **4.0 /s** (D12-1's first cut; range 2 to 8); 0.05 is `pedal_ceiling_margin` (existing); 60 km/h is
`pedal_recovery_speed_kmh` (existing; U42: *"slow speed only suffices"*); 80 km/h a first cut (λ's upper
end). **Reckoned:** in the measured hover the collective may rise at 0.27 /s; it may not rise with 0.05 of
pedal left; about 0.18 of collective above the hover value closes the line (0.068 of pedal at 0.37 per 1.0).
`hold` is how far the height is above the bottom of its 10 % band, 0 to 1 (U105): the line may bring the
collective **down** only while the height is inside the band. `ol_lim` reads `ped`; trace `ol_line_ped`,
`ol_ped_left`. **Missing pedal position or stop:** the line is 0 under 60 km/h (no raise), as `line_left`
does for a missing `left`. *(Decision REVISED 2026-12-11, amendment 15, 1.26 (2) D15-1: the seam gives the
seed, and a stop still missing means no pedal line at all.)* One-sided: with the left pedal on its stop a lower collective asks more left pedal,
so that side gives no line. At 100 km/h and up D12-1 stays parked as the user decided (2026-12-08); this line
is silent there by its fade.

**The lowering's sink bound (U105, *"keep the descend rate within limit"*; main-loop note after the plan check of
2026-12-11, alignment Finding 1).** The downward side of `line_ped` is bounded on the result, not only gated by
the band: while `line_ped < 0`, it is scaled by `sink_room = clamp((sink_max(V) − sink_now) ÷ sink_fade, 0, 1)`,
where `sink_max(V)` is the sink bound by speed the height plan already uses (2.0 m/s at hover, the old law's `vrs_tight_max_descent_mps`; built and reviewed 2026-12-11) and `sink_fade`
**0.5 m/s** (first cut). So the lowering stops before the sink reaches the limit, whatever the pedal asks.
Built as part of D14-7, with a test: a pedal on its stop in a hover never brings a sink over `sink_max(V)` in
the toy, and with `sink_room` forced to 1 the same case passes it (counterfactual). Card 12 row B6's "sink never
over 2.0 m/s" then checks a built bound.

*D14-8. Speed up for control (answers 3, 4, a, b; U104).* **One trigger:** under 60 km/h IAS, for
`yaw_out_s` **1.0 s** (first cut, range 0.5 to 2 s) without a break: pedal left at or under 0.05 **and** one
of (a) the nose more than `yaw_out_heading_deg` **5°** (first cut; the same 5° card 10 used) left of the
heading plan and still moving away, (b) the height under its 10 % band and sinking, (c) the floor asking for
lift (`a_need` above 0) with the pedal line refusing a raise. *(Decision REVISED 2026-12-11, amendment 15,
1.26 (2) D15-2: clauses (b) and (c) and a new clause (d), the sink past its bound, fire after 0.2 s.)* A
commanded hover turn that is only slow (the
30 % rate) is not a trigger. **One action:** the stored speed goal becomes `max(goal, 60 km/h)`, once. The
heading goal and the height goal are not touched. "Straight ahead" needs no rule: speed is the forward
ground speed, so he accelerates along the nose, and the nose returns to the player's heading as the pedal
gets room. For this one change the speed plan's bound is `yaw_up_accel_mps2` **1.7 m/s²** (**measured:** the
user's own departures, nose 9° to 10° down, 8 to 14 s to 80 km/h; g × tan 10°), not scheduled down:
controllability ranks above the routine profile. **Reckoned:** 60 km/h in about 12 s, the nose asked down
about 10° at no more than 6 °/s. The floor, the ground line and the collective's other lines stay in force
throughout. The law sets `pedal_binding` for the status (the field exists in the state, `flight_law_one.lua:1480`,
never set today), and body-layer says the line: under 25 km/h ground speed *"Unable to maintain hover. Speed six
zero."*, above it *"Unable. Speed six zero."* (the existing gate and the existing carried-value line, not
urgent, once per event). The stored goal is the goal he flies and reads back; nothing hides a second speed.
**Missing:** a missing heading, height or pedal reading makes its own clause false, never true.

*D14-9. Hover stability (answer 1) and the SAU (*"only if needed, try to get to it without"*).* Nothing is
built for the SAU. Pitch and bank at hover are flown by the same solve as at speed; whether its cells hold
under 50 km/h is card 12's first question (the stick's speed table starts at 50 km/h and is held below).
A swing at rest in card 12's hover hold is Stage 6a's trigger, as 1.24 (4) says.

*D14-10. The adjustable pedal stops.* **Read: built, and nothing in the law changes.**
`body-layer/config/sequences/mi-24p/controls-to-petrovich.md:22` switches `p_spuu_power` off when the mode
becomes `m1` by any path (`flight_authority.py:360` to `:383`, fired at `body.py:6456`);
`controls-to-player.md:19` switches it on when the mode becomes `off` from any mode in which he had the
controls, **for any cause** (`flight_authority.py:339` to `:357`, `body.py:6442`); `seat-pilot.md:10` switches
it on when the player returns to the pilot seat. **Measured** (probe 2026-11-28): the right pedal's reach
goes from 0.566 to 0.678. The law's stop seed is the stops-off value (`flight_profile.lua:1074`) and the
output stage learns the real one. What D14 adds: a test that the switch goes on after a hand-back the law made
alone with the link down (the mode's edge must still be seen when the link returns), a card row that reads
the switch (arg 270) and the pedal's reach at the take and after the hand-back, and the fix if the test
fails (fire the sequence on the first good sample that shows `off` after a sample that had the controls).
Park (mode 1 to mode 2) leaves the stops off, as today: he still has the controls.

*D14-11. Constants and in-flight keys.* New in `flight_profile.lua` under `one_law` (no tuning loader in
aircraft-layer; each with source and range, as the block's other values): `climb_open_lo_kmh` 100 (80 to
135); `hover_yaw_accel_deg_s2` 4 (2 to 8); `hover_yaw_jerk_deg_s3` 8 (4 to 16); `drift_bank_max_deg` 5 (3 to
10); `k_ped` 4.0 /s (2 to 8); `ped_fade_to_kmh` 80 (70 to 100); `yaw_out_s` 1.0 s (0.5 to 2); `yaw_out_heading_deg`
5° (3 to 10); `yaw_up_accel_mps2` 1.7 (1.0 to 2.5); `slow` (1 on; 0 is the law of 1.23 with the speed goal
bounded at 100 km/h again, bit for bit, the pattern of `ground_ahead`). In-flight keys (testing aid, light
path): `min_take_ias_kmh` (0 or 100), `k_ped`, `ped_fade_to_kmh`, `yaw_out_s`, `yaw_out_heading_deg`,
`yaw_up_accel_mps2`, `hover_yaw_accel_deg_s2`, `k_yaw_rate_i`, `k_drift_hold`, and **`ped_stop_test`**
(testing aid only: the law reads the right stop this much nearer than learnt, 0 to 0.15, so card 12 can
provoke D14-7 and D14-8 with real pedal still in hand; never set outside a card). Body-layer: no new tunable
(the 25 km/h gate exists).

*D14-12. Trace.* `ol_lam`, `ol_vm` (m/s), `ol_ped_left`, `ol_line_ped`, `ol_yaw_star` (wanted yaw rate, °/s),
`ol_yaw_out` (seconds of the trigger's clock), `ol_drift` (the drift hold's ask, m/s²). The replay tool
passes them through.

*Looked at and not built.*

- **A solved yaw row and `left_yaw`** ((1), Decision REVISED).
- **A spot hold, a translate, a continuous move up or down** (`[[BL-B144]]`; (6) below, U106).
- **Anything for ground effect, air density or wind** (the user: *"ingore"*). The pedal line reads the learnt
  stop and the pedal's own position, so it follows whatever the day gives without a model of it.
- **A vortex-ring strategy.** The sink bound by speed is built; descending near hover is rare (answer 7);
  the hand-back under 40 km/h and sinking over 6 m/s stays (U71).
- **Hover as a mode or state.** There is none: no field says "in hover". λ is a number read each step.

**(4) Co-moving fields**

Stage 7 adds one place where the law changes a goal the player set (D14-8). Built from the writers of the
speed goal (`grep -n 'speed_goal_mps *=' Petrobrain/*.lua`: `flight_control.lua:1097` goal apply, `:1238` to
`:1334` today's take; `flight_law_one.lua:1469` the one law's take) and of `desired.ias_kmh`
(`flight_desired.lua:221`, `:308` to `:312`, `:354`, `:551`). **The Implementer greps both again before
building, and every `fc_law = ` site (`flight_control.lua:5422`, `:5966`, `:6016`, `:6111`), and adds any
site this table missed.**

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| law `speed_goal_mps` | external (a spoken speed, via `law_apply_goal`); internal (take; **new: speed-up for control**) | speed-up for control fires | `max(old goal, 60 km/h)`, written once; the speed plan is not rebuilt, only its goal moves |
| `desired.ias_kmh` (`flight_desired.lua`) | external (goal), internal (take, reseed) | speed-up for control fires | the same value in the same frame, so the status, the readback and an unpark carry 60 km/h, not the old goal |
| body-layer's mirrored speed goal (`FlightAuthorityState`) | mirror of the status line | next poll | reads 60 km/h; the carried-value line is said once from this edge |
| `pedal_binding` (law state, status `fc_pedal_binding`) | internal | fires; then speed at 60 km/h in band, or any new speed goal, or hand-back | true from the step it fires; false again on the first of those three; body-layer speaks on the rising edge only |
| `yaw_out` clock | internal | the trigger's condition breaks; a new speed goal; take | zero |
| law `speed_goal_mps` | external | the player says a speed during the speed-up | the player's speed, bounded 0 to 280 km/h; the 1.7 m/s² bound ends with it; if the trigger is still met after 1.0 s it fires again and says so again |
| `fc_law_kind` | internal, at take | take under 100 km/h with the flag | `one` once `min_take_ias_kmh` is 0; `rules` before. Never changes while a law state exists (unchanged rule) |
| `p_spuu_power` (cockpit switch) | body-layer sequence | mode becomes `m1`; mode becomes `off` (any cause, the link-lost return included) | off; on |
| `heading_goal_deg`, `alt_goal_m`, `alt_goal_ref` | external | speed-up for control fires | unchanged |

**(5) The hover-command questions of 2026-11-29, answered from today's law**

(`plans/flight-lift-vector/alignment.md`, "Goal check — 2026-11-29 — mode 1 hover commands", "Questions for the
user".) In mode 1 today's law has **no hover words at all**: "move left/right/forward/back", "hold" and "move
up/down" all answer *"Unable, not ready."* at any speed (`body-layer/src/rules/actions.py:310` to `:319`,
bound at `:533` to `:565`). So the code answers most of the eight by "it is not there".

| # | Question | Answer from today's law (read) | Stage 7 |
|---|---|---|---|
| 1 | "Move up" with little right pedal | no "move up". A commanded climb ("altitude …") near hover is graded by pedal left (`flight_control.lua:1803` to `:1829`). Answered early by the user: climb slower | the pedal line (D14-7). If the climb cannot be flown and the height or nose is getting away: speed up (answers 3, 4) |
| 2 | How low may "move down" go | no "move down". A commanded height is flown to any height at or above 0 m AGL, and one under 50 m lowers the floor to itself (`:2012` to `:2014`; `clamp_altitude` rejects only a negative height) | the same, with the sink bound by speed. **A lower stop for a hover descent: today's law has no answer** |
| 3 | Does "speed 0" pin the spot | no. He holds zero forward and sideways ground speed (`:2865`, `:3105`); a position is never stored. The user accepted the slow drift for that stage (LV-3 Q4) | the same: answer 1, *"Ground speed 0 or whatever user set goals require"* |
| 4 | Which spot "hold" keeps, how close | no "hold", no spot. **No answer** | not built |
| 5 | Combining moves | no moves. Speed, heading and height goals run side by side, each on its own plan (the one law's ordinary sharing) | the same. **For moves: no answer** |
| 6 | Park or unpark during a move | no moves. Park and unpark change the mode, never who flies (Decision 24); an unpark seeds the one law's goals from mode 2's | the same. **For moves: no answer** |
| 7 | Hover words above 25 km/h | *"Unable, not ready."* at every speed | unchanged |
| 8 | Held low hover, pedal on its stop, no height | today: nothing in a commanded hover (the speed-up is bounded by the commanded speed, `:2747`), and "Unable to maintain hover." | answered by the user, 2026-12-11: speed up straight ahead to 60 km/h, no special case (D14-8) |

So questions 2 (a lower stop), 4, 5 and 6 are about words mode 1 does not have. They stay with `[[BL-B144]]`
and are asked when it is planned (U106).

**(6) Tests**

On `aircraft-layer/tests/one_law_toy.lua`, which gains: a ground speed apart from IAS (so λ is driven; note
the implementer memory: a harness without `Position` reads as hover everywhere), a tail that loses its
effect under 60 km/h, a pedal with a stop that can run out, and the collective's torque. The toy stays a
sanity model (user, 2026-11-30).

- **(ck)** the bound: a stored goal of 0, 40 and 99 km/h is flown as stored; a negative, NaN or infinite goal
  as in (ci); `climb_open` reads 0 under 100 km/h and its old values from 100 to 135 km/h. **Counterfactual:**
  with the lower bound back at 100 km/h the 40 km/h case flies 100 km/h.
- **(cl)** the digest: with `slow` 0 every existing bench case is bit for bit as before; with `slow` 1 every
  case that stays at or above 80 km/h of ground speed is bit for bit as before (λ = 1 throughout).
- **(cm)** 150 km/h to "speed 0" and back to 150 km/h, level at 500 m: no step in any control or plan through
  25 and 80 km/h either way; height within 10 %; the nose asked at no more than 6 °/s; heading within 2°;
  ground speed under 1 m/s within 60 s of the command; the times printed, not pinned.
- **(cn)** a hover hold of 60 s with a steady side wind of 5 m/s in the toy: sideways ground speed under
  0.5 m/s, bank steady and under 5°, heading within 2°, height within 10 %, controls nearly still.
- **(co)** hover turns: 45° right, back, 45° left, back: within 2° inside 10 s each, no overshoot past 2°,
  no bank asked beyond what the drift hold asks, height within 10 %. With `ped_stop_test` leaving 0.06 of
  pedal: the right turn's rate is 30 % to 40 % of 8 °/s and the turn still ends.
- **(cp)** λ sweep: at each of 0, 10, 25, 40, 60, 80, 100 km/h one step from rest: every output finite, the
  heading plan's top rate under 30 °/s and its jerk under 20 °/s³ at 0 km/h (**counterfactual:** unblended
  they are 195 °/s³ and the bank's rate at 1 m/s); the steered heading equals the nose's at 0 km/h.
- **(cq)** the pedal line: 0.27 /s at 0.118 left, 0 at 0.05, negative on the stop only while the height is
  inside its band; full pace at 80 km/h whatever the pedal; 0 for a missing pedal under 60 km/h; swept for
  no step.
- **(cr)** a commanded 100 m climb in the hover with the pedal stop near: the collective rises until the line
  closes and no further, the nose stays within 5°, the climb is slower and still ends; no speed-up, nothing said.
- **(cs)** speed-up for control, each clause alone: the nose taken 6° left with the pedal on its stop for
  1.0 s; the height under its band and sinking; the floor asking with the line shut. Each: the goal becomes
  60 km/h once, `pedal_binding` true in that step, heading and height goals unchanged, 60 km/h within 15 s,
  the nose asked down at no more than 6 °/s, never under the floor line. Not fired: the same for 0.8 s; a slow
  right turn; a goal already at 80 km/h; IAS at 70 km/h. A new speed goal during it wins.
- **(ct)** missing signals: λ, each ground speed, the yaw rate, the pedal position and the learnt stop, each
  missing or NaN for one step and for 2 s: no output non-finite, no trigger fires on a missing value, λ
  missing flies the forward content.
- **(cu)** the take: at 0 km/h in a 10° bank the heading is held and no bank; at 0 and at 60 km/h nothing
  jumps; `fc_law_kind` is `one` with `min_take_ias_kmh` 0 and `rules` with 100 (`test_flight_control_one_law_seam.py`).
- **(cv)** body-layer: the line is said once on the rising edge with the new speed; the wording by ground
  speed; nothing on the falling edge; a missing ground speed says nothing.
- **(cw)** the stops (`body-layer`): mode `m1` → `off` seen across a gap of failed polls still fires
  `controls-to-player` once; `m2` → `m1` fires `controls-to-petrovich`; `m1` → `m2` fires neither.

Build order: D14-1 with (ck), (cl); D14-2 to D14-6 with (cm) to (cp), (ct), (cu); D14-7 with (cq), (cr);
D14-8 with (cs), (cv); D14-10 with (cw); D14-11, D14-12; then the replay tool. `min_take_ias_kmh` to 0 is the
last commit, after card 12 part B. The Reviewer runs on each; plan-aligner checks 1.25 against OL10, OL11
and the answers, and as a whole with amendments 12a and 13 (three things now move one speed goal: the 280 km/h
bound, the ground's lift to 135 km/h, the speed-up to 60 km/h). Performance, security, DoD and the merge stay
once for the whole one-law change (user, 2026-12-04).

**(7) Card 12 (revised; replaces the draft in 1.24 (2))**

Branch `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root. Air start, flat ground
or the sea, calm, SAU off. Flown by the main loop through the debug API (`body-layer/tools/flight_test.py`),
the user in the cockpit; the user's rows are marked. Tool rows at **500 m AGL**. Today's law already flies
this, so the card **compares**: part A is today's law, part B the one law on the same rows, and B's go is
"no worse than A on every printed number, and inside the stated bound". Weather rows are dropped (the user:
*"ingore"*).

*Part A, the reference (today's law: mission started **without** the flag file).*

| Row | Flown | Printed (these are part B's yardstick) |
|---|---|---|
| A0 | take at 150 km/h; read the stops switch (arg 270) before the take, 5 s after it, and 5 s after a hand-back; take again | switch on, off, on; the right pedal's reach each time |
| A1 Rest ladder | "speed 100", 80, 60, 40, 25, then "speed 0"; 20 s at rest each, 60 s at 0 | at each rest: collective, pedal, **pedal left**, nose, bank, the exported sideslip, IAS against ground speed, rotor RPM; in the 60 s hover: the spread of heading, height, nose, bank and ground speed, any swing and its period |
| A2 Hover turns | heading 45° right, back, 45° left, back | time to within 2°, overshoot, top yaw rate, most pedal used, height and drift during the turn |
| A3 Written steps (`steps --size 0.05`) | at 0, 50 and 100 km/h: ±0.05 on stick, roll stick, collective; pedals **left and right** (stops are off) | each control's first effect and delay; the collective's torque on yaw; the pedal's effect. These size the one law's cells under 100 km/h and say whether a yaw row is worth building later |
| A4 A climb in the hover | at 0 km/h: "altitude 600", then "altitude 500" | the collective's top, pedal left's lowest, the climb and sink reached, the nose's largest swing |
| A5 Out and in | "speed 150" from the hover; hold 20 s; "speed 0" | seconds to 80 and to 150 km/h; seconds to a stop; pedal and collective peaks; rotor RPM lowest; height kept; the nose's angles |

*Part B, the one law (mission started **with** the flag file; in-flight key `min_take_ias_kmh 0` first).*

| Row | Flown | Go |
|---|---|---|
| B0 | as A0, and a take at 0 km/h after a hand-back in the hover | nothing jumps at either take; the switch off 5 s after each take and on 5 s after each hand-back |
| B1 Rest ladder | as A1, entered from 150 km/h | at each rest: speed within 3 km/h (ground speed under 1 m/s at 0), height within 10 % of AGL, heading within 2°, controls nearly still. **The hover, 60 s: heading within 2°, bank and nose steady within 1°, height within 10 %, ground speed under 1 m/s, no swing that keeps its size** (answer 1). No step in a control through 80 and 25 km/h |
| B2 Hover turns | as A2 | each within 2° inside 10 s, no more than 2° past, no bank beyond the drift hold's, height within 10 %; pedal used printed against Y11's 0.3 |
| B3 A climb in the hover | as A4 | the nose within 5° of its heading throughout; `ol_lim` reads `ped` if the pedal comes within 0.15 of its stop; no speed-up; height reached and held within 10 % |
| B4 Out and in | as A5 | height within 10 %; heading within 5° on the way out and 2° at rest; pedal never on its stop for more than 1 s; times no more than 1.3 times part A's (**first cut**) |
| B5 The pedal line, provoked | hover; `ped_stop_test 0.08` (0.04 of pedal left); "altitude 550" | the collective does not rise past the line; the nose within 5°; nothing said. Then `ped_stop_test 0` |
| B6 Speed-up for control, provoked (hand near the controls; written for U105 as recommended) | hover at 500 m AGL; `ped_stop_test 0.12` (the pedal reads on its stop); nothing commanded | the pedal line brings the collective down, sink never over 2.0 m/s; as the height reaches the bottom of its band (450 m) the trigger fires, before 440 m: *"Unable to maintain hover. Speed six zero."*, the speed goal 60 km/h; 60 km/h within 15 s of the line; the nose asked down no more than 12° at no more than 6 °/s; height back inside 10 % within 30 s; real pedal never on its real stop. Then `ped_stop_test 0`, "speed 0". If U105 is answered "never lower", nothing fires at this height (he holds and a climb waits): the row then checks only that, and the speed-up is proven on the bench, test (cs) |
| B7 Slow descent (only on the user's word; from 800 m AGL) | at 0 and at 30 km/h: "altitude 700" | sink never over 2.5 m/s at 0 km/h and 3.5 m/s at 30 km/h (the bound by speed plus 0.5 m/s); no growth of the sink at a held collective |
| B8 **The user's rows** | (a) front seat, he hovers 60 s at 500 m AGL: is it good? (b) a hover at about 30 m radar height over flat ground, 30 s, then "heading" 45° either way; (c) "altitude 300 barometric" from the hover | the user's own judgement, in their words, written to `docs/acceptance/`; (b) height within 3 m; (c) the readback names barometric and the height is flown on it |

Printed for every row of both parts: pedal left's lowest, the largest yaw rate, the largest sink, control
left's lowest, `ol_lam`.

*Guards.* The tool's own (nose beyond ±30°, bank beyond 60°, under 300 m AGL; a manoeuvre starts only
settled, at or above 400 m AGL). **Tool additions, a testing aid (light path, main loop), needed before the
card:** (1) the sink guard follows the old law's sink limit by speed plus 2 m/s (4 m/s at hover, 6 m/s from 25 to 50 km/h, 10 m/s at 80 km/h, ramping to 15 m/s at 120 km/h; user, 2026-12-11: *"the old law had a gradual change from 8 ms/ to 5 to ~3. Check that and use the same approach."*; built, `guard_sink_mps`); (2) a yaw-rate
guard, 30 °/s for 1 s; (3) the pedal within 0.03 of its learnt stop for 3 s ends rows A4, B3 and B5;
(4) `ped_stop_test` and `min_take_ias_kmh` in the in-flight keys; (5) the rows above print pedal left.
The law's own hand-backs stay behind them (yaw 40 °/s for 2 s; under 40 km/h sinking over 6 m/s). Order is
a guard: part A whole before part B; in B, a row that misses its go ends the card. B6 is last of the tool's
rows. Row B8 (b) is the only row under 300 m AGL and is the user's to call off.

*What card 12 no longer flies (against the 1.24 draft):* the conditions and weather row, the user's
sideways slides (they sized a translate: `[[BL-B144]]`), the two-height ground-effect row (weather and
density are ignored; B8 (b) reads a low hover as flown), the collective and pedal ramps as their own rows
(A3 and A4 give what the inherited loop needs).

**(8) Affected modules and files**

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`: `read_inputs` (λ, ground speeds);
  `M.speed_goal_bounded` (lower bound 0); `M.climb_open` (its own foot); `heading_row`, `speed_row`,
  `step_steered`, `step_references`, `step_wanted`, `step_pedal_pre`, `M.yaw_damping`, `step_bands`,
  `init_at_take` (the blends of D14-3 to D14-6); new pure functions `M.pedal_left`, `M.line_ped` (an entry in
  `M.collective_rates`), `M.yaw_out` (the trigger) and `M.drift_hold`; the trace fields. Each function stays
  under the file's local budget (section 5); the Implementer counts.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua`: the constants of D14-11; `min_take_ias_kmh` 0
  in the last commit.
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`: the status's `fc_pedal_binding` already reads
  either law's state (`:6167`, `:6597`); the speed goal's mirror into `flight_desired` when the law changes it
  (the path is found by the Implementer's grep; if none exists it is one call beside the hand-back's).
  **Today's law is not changed.**
- `aircraft-layer/dcs-export/Petrobrain/flight_desired.lua`: only if the mirror needs a setter.
- `aircraft-layer/dcs-export/Petrobrain/debug_api.lua`: the in-flight keys (testing aid).
- `aircraft-layer/tests/one_law_toy.lua`, `test_flight_law_one_lua.py` ((ck) to (cu)),
  `test_flight_control_one_law_seam.py`, `tools/replay_one_law.py`.
- `body-layer/src/belief/flight_authority.py`: the wording by ground speed and the carried speed with it
  (`decide_pedal_binding_speech`, `decide_carried_value_speech`); tests (cv), (cw). If (cw) fails:
  `body.py`'s edge check.
- `body-layer/tools/flight_test.py`: the guard additions (testing aid).
- **Not touched:** the wire and the schema (no new field: `fc_pedal_binding` and the speed goal exist),
  `body-layer/config/sequences/` (the stops are built), `body-layer/config/rules/flight.lua` and
  `rules/actions.py` (the hover words stay "not ready"), world-model, the estimator's λ.

**(9) Risks and unknowns**

- **"Unable to maintain hover. Speed six zero." needs the link to body-layer**, like the urgent line
  (amendment 11) and *"Speed two eight zero."* (D13-3): with the link down he hands back after 5 s and says
  nothing. (Main-loop note, plan check 2026-12-11, Finding 2.)
- **The stick's and the lift's cells are unmeasured under 50 km/h.** The solve has flown from 100 km/h up.
  If card 12 part A3 shows the cells off by more than the 0.7 to 1.5 window, part B waits for the fitted
  values; that is a one-value change per cell, as functions of speed.
- **The exported sideslip between 25 and 80 km/h** read +28° at 50 km/h once. It enters at weight λ, bounded
  to `beta_max_deg`. If A1 shows it meaningless under some speed, the sideslip content gets its own weight
  that reaches 0 there (one more function of speed). Named now so it is not a surprise.
- **The exported IAS near zero** is not known to be good. `v_m` uses it at weight λ only, and the sink
  bound, the gain schedule and the pedal line's fade read it. A1 prints IAS against ground speed.
- **The inherited yaw loop was once too slow** (2026-11-30) and then passed. In the one law the pedal also
  moves with the collective in the same step, which today's law had to add. If B1 or B4 shows the nose going
  left while slowing, `k_yaw_rate_i` is an in-flight key, and the yaw row is the designed next step.
- **The speed-up changes a goal the player set.** It is said aloud and is the goal he then holds (U104). If
  it fires when the player did not expect it, the answer is the trigger's three numbers, all first cuts.
- **A hover in front of rising ground** can be lifted toward 135 km/h by the ground's speed lift (D14-1), on
  top of the speed-up to 60 km/h. Both raise the same goal; the larger wins. Plan-aligner's whole-plan check
  reads this.
- **Three first cuts decide the pedal line** (`k_ped`, the 0.05, the fade to 80 km/h). B3 and B5 read them.
- **`ped_stop_test` is a way to make the law believe something false.** It is a testing aid, bounded 0 to
  0.15, reset by a take, and never in a profile.
- **The toy has no real tail.** (cr) and (cs) show the logic, not the aircraft. B5 and B6 are the flown proof.
- **The stops with the link down:** until (cw) is written it is not known whether the switch goes back on.
- **`[[BL-B151]]` (locals budget):** `M.update` gains inputs; the Implementer counts before and after.

**(10) Second-order effects**

- **Stage 5 (breaks)** is next. A break entered slow now has defined content under 80 km/h: the heading
  plan's top rate blends toward 8 °/s as λ falls, as today's law's break does (`flight_control.lua:1945`).
  The pedal line is silent from 80 km/h up, so a break at 150 km/h and above is untouched; a break at
  100 km/h still has no pedal bound (D12-1 parked there). Card 12's A3 gives Stage 5 the pedal's effect at
  100 km/h for the first time.
- **Stage 8 (removal)** can now delete today's law: nothing under 100 km/h needs it. What must **stay** in
  `flight_control.lua` as shared code, because the one law reads it: the estimator's λ (`law_lambda`), the
  pedal-stop learner, `M.get_take_speed_kmh`, the goal apply, the status's `fc_pedal_binding`. What goes with
  the law: the hover shaper, the pedal ease, both speed-up triggers, Y11's band, the yaw-hold band, and
  `min_take_ias_kmh` with the seam. OL21's table is re-flown against card 12 part A's numbers for the hover
  rows, so part A is Stage 8's reference too.
- **`[[BL-B144]]`** (hover words) builds on this: a spot hold is a position goal feeding the forward and
  sideways acceleration already blended here, and "move up" is a height rate goal bounded by the pedal line.
- **Stage 6a (SAU)**: B1's 60 s hover is its next trigger; no swing, no 6a.
- **Parked D12-1 at 100 to 135 km/h** is not answered by this stage (no yaw cell is built). Card 12's A3 at
  100 km/h is the measurement it was waiting for.

**(11) Decisions for the user (amendment 14)**

- **U104: After he has sped up to 60 km/h because the pedals could not hold the nose, what does he do?**
  recommend: **he keeps 60 km/h on your heading and says it once** (*"Unable to maintain hover. Speed six
  zero."*), until you give a speed; why: going back to the hover by himself meets the same pedal stop and
  he would cycle between the two, and a speed he flies that is not the speed he reads back is a hidden goal.
  The other way: he tries the hover again when the pedal has room.
- **U105: With the right pedal on its stop in a hover and height in hand, may he lower the collective a
  little while he speeds up?** Today's law eases the collective first and speeds up only with no height
  (your words of 2026-11-28: *"ease collective. That causes slight descent"*); your answer of 2026-12-11 says
  only *"speed up for control"*. recommend: **both at once, the lowering only inside the 10 % height band**;
  why: lowering the collective takes torque off within a second, the speed-up needs about 12 s, and the 10 %
  band is your normal altitude rule. The other way: never lower, speed up only.
- **U106: Stage 7 ships without "hold", "move left/right/forward/back" and "move up/down" in mode 1; they stay
  "Unable, not ready." and come with `[[BL-B144]]`, where the four questions today's law cannot answer are
  asked (a lower stop for a hover descent, which spot "hold" keeps, combining moves, park during a move).**
  recommend: yes; why: today's law, your reference, has none of them, and "speed 0" already holds zero ground
  speed (your answer 1).

**1.26 Amendment 15 (2026-12-11): what card 12's first flight found, and the fix**

DCS World video game add-on; the simulated Mi-24P. Architect pass on `feature/bl-b154-one-law` at `9e751bcd`.
Design only; no code is changed and nothing was run. A fix amendment: 1.25 stands except where a line below
says REVISED. Inputs: `diagnosis-card12.md` (root cause, file:line at `35112bf6`; the law files are unchanged
since), `docs/acceptance/2026-12-11-bl-b154-card12-flight.md`, the trace
`docs/acceptance/logs-2026-12-11/b154-card12a/trace.jsonl` (read for D15-6), and the user's answers of
2026-12-11. Numbers are **measured** (the trace), **read** (the code), **reckoned** (by hand, not benched),
**existing** or **first cut**. Code lines are `flight_law_one.lua` unless a file is named.

**(1) What happened, in one paragraph**

The learnt right pedal stop is empty until the pedal has once been pinned. The seam handed that empty value
to the one law, which read it two opposite ways: the pedal line as "no pedal left" (no raise of the
collective under 60 km/h) and the speed-up trigger as "pedal is fine" (never fires). So from 60 km/h down the
collective could not rise, nothing spoke, a player's "speed 100" was shared away to nothing, and the speed
plan, stopped while going down, could not turn round. He sank from 508 m to 286 m at 2.1 to 2.6 m/s. The real
pedal had 0.49 to 0.61 of its travel left (**measured**, law domain). Nothing in the aircraft was short.

**(2) What is built (D15-1 to D15-7)**

*What already governs this (step 3a; grep of `Petrobrain/` at `9e751bcd`).* `pedal_ceiling_seed_positive`
0.678 and `_negative` −0.678, `pedal_ceiling_margin` 0.05, `pedal_ceiling_tau_s` 5 s,
`pedal_recovery_speed_kmh` 60 km/h, `one_law.k_ped` 4.0 /s, `ped_fade_to_kmh` 80 km/h, `ped_sink_fade_mps`
0.5 m/s, `yaw_out_s` 1.0 s, `yaw_out_heading_deg` 5°, `yaw_up_accel_mps2` 1.7 m/s², `lead_speed_mps`
3.0 m/s, `lead_heading_deg` 5°, `lead_wait_from` 0.8, `k_heading_track` 0.3 /s, `k_yaw_rate_i` 0.03 /s per
°/s, `k_slip_pedal` 0.012 /s per °, `k_slip_pedal_p` 0.015 per °, `k_drift_hold` 0.3 /s, `drift_bank_max_deg`
5°, `beta_max_deg` 20°, `beta_rest_rate_deg_s` 0.5 °/s, the sink bound by speed (`height_row`: 2 m/s at
0 km/h, 3 m/s at 25 km/h, 4 m/s at 50 km/h, 8 m/s from 80 km/h up; today's law holds 4 m/s from 50 down to
25 km/h and reaches 2 m/s at 0 km/h, so the one law's is the tighter between and is kept), the hand-back
under 40 km/h sinking over 6 m/s. **Each is reused.** New: `yaw_out_fast_s`, `ped_margin_floor`,
`slip_rest_blend` (D15-7); no existing constant governs any of the three.

*D15-1. The stop is seeded at the seam, and "missing" has one meaning.*

- **The seam.** `flight_control.lua:5893`, `:5894`: `measured.pedal_ceiling_positive` and `_negative` take
  `fc_pedal_ceiling.positive or profile.pedal_ceiling_seed_positive` (and the negative pair), the expression
  `pedal_ceiling_gate` already uses (`:5684`). The comment at `:5890` becomes true. Today's law already seeds
  itself (`:1772` to `:1779`), so its output does not change (the bit-for-bit seam tests prove it). The trace's
  `p_ceil+` keeps reading the learner and stays empty until a stop is learnt: "learnt or not" stays visible.
- **In the law, one reader.** A new pure function `M.pedal_stop(measured, profile)` returns the measured stop
  when finite, else the profile's seed when finite, else nil. The take (`:1731`), each step (`:2503`) and the
  output's own bound (`:2599`, which already falls back to the seed) all read it. So the law holds the seed
  with or without the seam.
- **One meaning of missing.** If the stop is still nil (no finite measured value **and** no finite seed) or
  the pedal position is not finite, `ped_left` is nil and that means **"no pedal content"** for every reader:
  the pedal line is absent (not an entry in the collective's lines, so no bound), the trigger's pedal
  condition is false, the hover turn is not slowed (as built), `ol_ped_left` prints empty. The yaw hand-back
  (40 °/s for 2 s) and the output's travel bound stay. Why this meaning and not "pedal on its stop": a need
  must be real, and an unknown stop is not a pedal on its stop. A NaN or infinite stop takes the same path as
  an absent one, at `M.pedal_stop`.

***Decision REVISED 2026-12-11 (amendment 15), of D14-7:*** *"Missing pedal position or stop: the line is 0
under 60 km/h (no raise), as `line_left` does for a missing `left`."* What forced it: card 12. A missing
control-left reading is a fault in an aircraft limit; a missing learnt stop was the normal state of every
flight that had not pinned the pedal. `line_left` keeps its rule.

*D15-2. A pedal "no raise" never stands alone (the user: "If unable to maintain, speed up for control").*
The trigger of D14-8 keeps its precondition (IAS under 60 km/h, the stored speed goal under 60 km/h, pedal
left at or under 0.05) and its action. Its clauses become four, on one clock with two thresholds:

| Clause | True when | Fires after |
|---|---|---|
| (a) the nose | more than 5° left of the heading plan and still going (as built) | `yaw_out_s` 1.0 s (as built) |
| (b) the height | under the bottom of its 10 % band and sinking (as built) | `yaw_out_fast_s` **0.2 s** |
| (c) the floor | the floor's or the ground's need binds (as built) | 0.2 s |
| (d) the sink, **new** | the vertical speed is past the sink bound by speed (`−w > sink_max(V)`, the height plan's own bound) | 0.2 s |

`yaw_out_fast_s` 0.2 s is a **first cut** (range 0 to 1.0 s): "at once", less a flicker of one or two
samples (the law steps about 27 times a second, **measured**). The clock counts while any clause holds and
fires at the smallest threshold among the clauses that hold; non-finite `yaw_out_fast_s` reads as
`yaw_out_s`. Clause (d) reads the sink itself, not the sink the collective is heading for: the pedal line's
own lowering stops at the bound by `sink_room` (D14-7) and must not set the trigger off by itself. A missing
vertical speed or height makes its clause false, as built.

***Decision REVISED 2026-12-11 (amendment 15), of D14-8:*** *"for `yaw_out_s` 1.0 s ... without a break ...
one of (a) ... (b) ... (c)"*. Clauses (b), (c) and the new (d) fire after 0.2 s. What forced it: in card 12's
state clause (b) was true for 70 s with no other way out, and "Sane values, always" ranks a real pedal limit
first, so the answer to a "no raise" that costs height is the speed-up, at once.

**What this does not close (said plainly).** The trigger needs the stored goal under 60 km/h. At a goal of
exactly 60 km/h (the speed he holds after a speed-up, U104) with the pedal still on its stop, the line is
still shut (its fade starts at 60 km/h) and nothing more fires. In the two readings on file the pedal has
0.44 (hand-flown, 50 to 70 km/h) and 0.61 (card 12, 60 km/h) of travel left there, against the 0.05 where
the line shuts, so this state is far from anything flown. It is carried as a risk with a read-out on B6, not
built.

*D15-3. Is the raise released as well?* By rank (root `CLAUDE.md`): the pedal on its stop is
controllability, first; the floor is a protective need, second; the height band and the plan's sink bound
are the routine profile, third.

- **Height under its band, or the sink past its bound: no release.** The speed-up fires (D15-2) and the
  raise comes back as the pedal gets room, through the line as built (`k_ped × (pedal left − 0.05)`) and its
  fade from 60 to 80 km/h. No rule releases it. Speed is also the cure for the sink itself: the hand-flown
  collective is +0.50 in the hover and +0.25 at 50 to 70 km/h (**measured**, 1.24). The user's answers 3 and
  4 and their rule for a vortex ring (*"the only way out is lowering collective and accelerating"*) say the
  same. **Consequence:** with a real pedal-out the sink may pass its bound for some seconds while the speed
  builds. U105's *"keep the descend rate within limit"* is kept for what the law does on purpose (the line's
  lowering); it is not a promise the law can keep with no collective to raise. The hand-back under 40 km/h
  sinking over 6 m/s stays behind it.
- **The floor: the rank says no release, and the cost is the floor.** The speed-up takes about 12 s to
  60 km/h (**reckoned**, D14-8), and at a floor of 30 to 50 m a sink of 2 m/s uses 24 m in that time. The
  user's words of 2026-11-28 (*"if there's no altitude to spare, then speeding up is the only option"*) were
  about lowering the collective against speeding up, not about refusing a raise the floor needs; their
  floor rule allows a brief dip of 10 %. The two rules meet here and only the user can rank them: **U107**.
- **Built so the answer is one value.** While the floor's or the ground's need binds, the pedal line reads
  `k_ped × (pedal left − ped_margin_floor)` in place of `− 0.05`. `ped_margin_floor` **0.0** is the
  recommended answer: the floor may spend the pedal's last 0.05, never more, which is about 0.13 of
  collective (0.05 ÷ 0.37 of pedal per 1.0 of collective) and about 0.7 m/s² of lift (**reckoned** from
  2.2 m/s² per 0.4 of collective); the pedal is never asked past its stop, so the first rank holds. 0.05 is
  "no release" (the line as built). A non-finite value reads 0.05. The line's rate bound moves by 0.2 /s when
  the need starts to bind; that is a bound on a rate, not a step in the collective.

*D15-4. Any speed-up keeps its forward share while the pedal line is the limit.* In `slack_targets`
(`:961` to `:963`) the condition `nx.pedal_binding and a_f > 0` becomes `(nx.pedal_binding or nx.lim_reason
== "ped") and a_f > 0`; `lim_reason` is this step's, already computed before the call (`:2267`). So a speed
the player commands is not shared away when the collective cannot rise for the pedal, whoever asked. A
slowing (`a_f < 0`) still gives: slowing costs pedal and collective, and the plan waits as designed. Under
80 km/h more speed gives lift and pedal room, so keeping the forward share serves the height too.

*D15-5. A plan does not wait while its own rate points away from its goal.* The height plan's release
(D9-7, `:2146` to `:2148`) for the other two, with `slow` on (so `slow` 0 stays bit for bit):

- speed: `if nx.ref_spd.v * e_spd < 0 then wait.spd = 1 end`, before `advance_reference` (`:2040`);
- heading: `if nx.ref_hdg.v * (e + goal_rate) < 0 then wait.hdg = 1 end` (`:2167`). **Checked: the heading
  plan has the same defect** (the same `ahead_of` and the same clock; a reversed heading goal or a reversed
  turn while it waits 5° ahead keeps the old sign for good).
- The height plan keeps its `g.on` condition (the ground switch's off state must stay as built).

With the clock back at 1 the plan slows its old rate and turns round inside its own bounds, so nothing
steps. This is in force at every speed: a "speed 250" reversed to "speed 150" while the plan waits has the
same defect today.

*D15-6. The heading offset at 60 and 40 km/h: diagnosed, and fixed.* **Measured** (the trace, 12 s
samples):

| | 100 km/h | 80 km/h | 60 km/h | 40 km/h |
|---|---|---|---|---|
| λ | 1.0 | 0.96 | 0.62 | 0.28 |
| Nose's heading against a goal of 0° | 359.98° | 359.7° to 360.0° | 355.5° | 356.0° |
| Steered heading `ol_psi_s` | 359.97° | 359.7° | 353.7° | 351.4° |
| Exported sideslip | 16.4° | 18.8° | 15.8° | 2.4° |
| Sideslip at rest the law holds (`ol_beta_rest`) | 16.4° | 18.8° | 18.8° | 18.8° |
| Sideways ground speed | 8.0 m/s | 7.3 m/s | 4.6 m/s | 0.56 m/s |
| Wanted yaw rate `ol_yaw_star` | 0.0 °/s | 0.1 °/s | 1.9 °/s | 2.6 °/s |
| Yaw rate flown | 0.0 °/s | 0.0 °/s | 0.0 °/s | 0.0 °/s |

**Cause.** The sideslip at rest is learnt only at λ = 1 (D14-5) and so stands at its 80 km/h value, 18.8°,
all the way down. Under 80 km/h the drift hold takes over the bank and takes the sideways ground speed, and
with it the real sideslip, toward zero. Three readers then disagree about what "at rest" is:

- the steered heading is the nose plus `λ × (sideslip − 18.8°)`, so it reads 4.6° left of the nose at
  40 km/h, and the heading correction asks +2.6 °/s for good;
- the pedals' forward part still pushes the sideslip toward 18.8°: left pedal at
  `λ × k_slip_pedal × 16.3°`;
- the pedals' hover part pushes right at `(1 − λ) × k_yaw_rate_i × 2.6 °/s`.

Two integrators with opposite asks stop where the asks cancel, not where either is satisfied. **The numbers
close:** at 40 km/h 0.283 × 0.012 × 16.3 = 0.0554 /s against 0.717 × 0.03 × 2.58 = 0.0555 /s; at 60 km/h
0.62 × 0.012 × 2.95 = 0.0219 /s against 0.38 × 0.03 × 1.89 = 0.0215 /s. So the pedal stands still with the
nose 4° to 4.5° left, and `ol_yaw_star` is never flown. Not the pedal stop (the hover turn is not slowed by
a missing pedal left), and not a starved hover term.

**Fix: one sideslip at rest for every reader, as a function of λ.**

```
beta_use = clamp(λ × beta_rest, −beta_max_deg, +beta_max_deg)     (λ = 1: beta_rest as today; λ = 0: 0°)
steered heading = nose + λ × (sideslip − beta_use)                (D14-5's weight kept)
pedals' sideslip term reads (sideslip − beta_use)                 (`M.slip_off`, both gains)
drift hold asks −k_drift_hold × (sideways ground speed − forward ground speed × tan(beta_use))
```

At rest all three are then satisfied together at every speed: the nose on the heading, the sideslip at
`beta_use`, no pedal ask and no bank ask. **Reckoned** from this flight's 18.8°: 11.6° and 3.4 m/s sideways
at 60 km/h, 5.3° and 1.0 m/s at 40 km/h, 0° and 0 m/s at 25 km/h and under (OL10's zero drift at hover is
unchanged). It joins what he flies at 80 km/h without a step. The drift hold's ask keeps its bound
(`drift_bank_max_deg`). **Missing or non-finite:** `beta_rest` or λ not finite gives `beta_use` 0° (and λ
missing already reads 1.0, D14-2); the forward ground speed missing gives a drift goal of 0 m/s. Behind
`slip_rest_blend` (1 on; 0 is the law as built, for the bench diff and as an in-flight key). Trace:
`ol_beta_use` (°).

*Weighed and not taken.* Letting the trim learn under 80 km/h: it moves at 0.5 °/s at most and the rest
value changes by 16° between 80 and 40 km/h, so it would trail by half a minute at every rest. Giving the
sideslip content a weight that reaches 0 sooner (the risk line in 1.25 (9)): with zero drift the nose then
rests `λ × beta_rest` off the heading inside the band, which is worse than today. Moving along the nose
everywhere under 80 km/h: that needs the 80 to 100 km/h content changed too (**U108**).

**A finding in passing, for the user.** At 80 to 100 km/h he flies with the nose on the heading, wings
level, and moves 16° to 19° right of the nose (7 to 8 m/s sideways). That is what the ball rule of D10-8
learnt on this flight (trim +9.3° at 100 km/h, +11.7° at 80 km/h on a function value of 7.1°), and it was
flown on cards 9c and 10 down to 100 km/h. D15-6 inherits that value. Whether the Hind really rests there
is part of U108.

*D15-7. Constants, keys, trace.* New in `flight_profile.lua` under `one_law`: `yaw_out_fast_s` 0.2 s (0 to
1.0); `ped_margin_floor` 0.0 (0 to 0.05); `slip_rest_blend` 1. All three are in-flight keys (testing aid),
with the ranges above. Trace: `ol_beta_use`; `ol_ped_left` now a number on every row of an ordinary flight.
The replay tool passes the new field through.

**Diagram 18: the pedal line and its exits (replaces the question box of Diagram 16).**

```mermaid
flowchart TD
    S{"Right pedal stop known? (learnt, else the 0.678 seed)"}
    S -->|"no: not readable at all"| N0["No pedal content: no line, no trigger. Yaw hand-back stays."]
    S -->|yes| L{"Under 60 km/h and pedal left 0.05 or less?"}
    L -->|no| F["Line open in proportion to pedal left; gone by 80 km/h"]
    L -->|yes| Z["No raise of the collective"]
    Z --> Q{"Is it costing something?"}
    Q -->|"nothing getting away"| K["Stays. A commanded climb waits. Nothing said."]
    Q -->|"nose over 5 deg left and going, 1.0 s"| U
    Q -->|"height under its band and sinking, 0.2 s"| U
    Q -->|"sink past its bound by speed, 0.2 s"| U
    Q -->|"floor binds, 0.2 s"| FL["Line reads the pedal's last 0.05 (U107)"]
    FL --> U["Speed goal 60 km/h, said aloud. Forward share kept. Raise returns as the pedal gets room."]
    U --> HB["Behind it: hand-back at yaw 40 deg/s for 2 s, or under 40 km/h sinking over 6 m/s"]
```

**(3) Co-moving fields**

No new state field, so no new construction site: `M.pedal_stop` and `beta_use` are computed each step and
stored only as trace values. The rows of 1.25 (4) that change:

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `yaw_out` clock | internal | a fast clause (b, c, d) holds for 0.2 s; or only the nose clause for 1.0 s | fires once, clock zero; a clause dropping out does not reset the clock while another still holds |
| `yaw_out` clock | internal | every clause false; a new speed goal; take | zero (unchanged) |
| `pedal_binding` | internal | fires | true in that step; the forward share kept from that step (unchanged), and also kept whenever `lim_reason` is `ped` with `pedal_binding` false (D15-4) |
| `ped_left` | internal, each step and at the take | the learnt stop arrives (first pin) | moves from seed-based to learnt-based through the learner's own 5 s filter; `ped_stop_test` still applies on top; a take still clears `ped_stop_test` |
| law `speed_goal_mps`, `desired.ias_kmh`, body-layer's mirror | as 1.25 (4) | fires on (b), (c) or (d) | exactly as for (a): `max(goal, 60 km/h)` once, the same frame, said once |

The Implementer greps `yaw_out`, `pedal_binding` and `ped_left` again before building (`grep -n` over
`Petrobrain/*.lua`) and adds any writer this table missed.

**(4) Tests**

The toy gains one option: `learnt = false` hands the law no stop at all (the plant keeps its real stop at
0.678); the default is as now. It stays a sanity model.

- **(cx) the seam** (`test_flight_control_one_law_seam.py`): through `flight_control.lua`'s real path, the
  stop never learnt, the one law at 40 km/h: `ol_ped_left` is the seed less the pedal, `ol_lim` is not
  `ped`, `p_ceil+` is still empty. The existing bit-for-bit tests show today's law unchanged by the seed.
- **(cy) the ladder with no learnt stop** (toy, `learnt = false` for the whole run): 150, 100, 80, 60, 40,
  0 km/h, 20 s each: height inside 10 % and speed within 3 km/h at every rest. **Counterfactual:** on
  `9e751bcd` it leaves the band from 60 km/h down; the base-against-build difference is recorded.
- **(cz) the no-exit property.** With the pedal known on its stop and the line at or under 0, for each of:
  height under its band and sinking; sink past its bound; the floor binding: within 0.2 s plus two steps
  the speed-up has fired. Swept over IAS 0 to 59 km/h and goals 0 to 59 km/h: no run stays longer than that
  with the line shut, a clause true and nothing fired. With the floor binding and `ped_margin_floor` 0.0 the
  collective also rises while pedal left is above 0; with 0.05 it does not. Not fired: each clause for
  0.1 s; the line's own lowering holding the sink at its bound.
- **(da) the player's speed-up with the line shut:** at 40 km/h, the pedal read on its stop
  (`ped_stop_test`), height in its band: "speed 100": `ol_slack_f` goes to 0, the nose is asked down within
  2 s, the speed rises. **Counterfactual:** without D15-4 the forward acceleration asked is 0.
- **(db) a reversed goal while a plan waits:** the speed plan stopped 3 m/s ahead going down, the goal set
  above: the plan's rate points at the new goal within 1 s. The same for heading (5° ahead turning right,
  the goal set left; and a turn reversed). With `slow` 0: as built.
- **(dc) (ct) changed:** the learnt stop missing or NaN for one step and for 2 s: the run is the same as
  with it present (the seed equals the toy's stop). New case, the seed taken out of the profile as well, 12 s
  in a hover: `ol_ped_left` empty, no line (`ol_lim` never `ped`), nothing fires, every command finite,
  height inside 10 %. *Superseded: (ct)'s "the speed-up does not fire" as the whole assertion for a missing
  stop.*
- **(dd) the sideslip at rest:** `beta_use` is `λ × beta_rest`, bounded, 0° for a non-finite input. The
  rest state is a fixed point: with the sideslip at `beta_use`, the sideways ground speed at its goal, the
  nose on the heading and no rates, at 0, 25, 40, 60, 80 and 100 km/h: wanted yaw rate 0 °/s, pedal movement
  0, sideways acceleration asked 0. **Counterfactual** (`slip_rest_blend` 0, this flight's 40 km/h state:
  sideslip 2.4°, `beta_rest` 18.8°): wanted yaw rate 2.6 °/s with the nose 4° off. If the toy has a
  sideslip at rest, (cy) also asserts heading within 2° at every rest; if it has none, the Implementer says
  so and the flown proof is B1.
- **(cl) the digest:** `slow` 0 stays bit for bit. With `slow` 1, a case at or above 80 km/h that changes
  (only D15-5 can change one) is listed with its difference, not hidden.

Build order: D15-1 with (cx), (cy), (dc); D15-2 and D15-3 with (cz); D15-4 with (da); D15-5 with (db);
D15-6 with (dd); D15-7. Each closed loop is run on the toy before its assertions are written (implementer
memory, slow-flight traps). The Reviewer runs on the batch; plan-aligner checks 1.26 against the answers of
2026-12-11 and as a whole with 1.25.

**(5) Card 12 (revised by amendment 15; rows as in 1.25 (7))**

Flown again from the start. **Part A first, whole, without the flag file**: it is still the old-law
reference, and the first flight flew none of it. Before the take the main loop reads the trace's `law` and
stops if it is not the one the part needs (the first flight read `one` where part A was planned).

| Row | Change |
|---|---|
| A1 | printed also: sideways ground speed and the nose against the heading goal at every rest (the old law's yardstick for U108) |
| B0 | unchanged; the switch (arg 270) is read by the main loop from the trace if it is there, else by the user |
| B1 | go unchanged. Read-outs added: `ol_ped_left` is a number on every row (expected about 0.61 at 60 km/h and 0.49 at 40 km/h), `ol_lim` is not `ped` at any rest, `p_ceil+`, `ol_beta_use`, sideways ground speed; the collective moves at every rest. Heading within 2° is the proof of D15-6 |
| B4 | added: "speed 40" then, 5 s later, "speed 100" (a reversed goal): the speed plan turns round within 1 s |
| B6 | go unchanged (the line's lowering holds the sink at 2.0 m/s, so clause (d) stays quiet; the trigger fires on the band's bottom, now within 0.2 s). Read-out added: pedal left at 60 km/h after the speed-up (D15-2's open corner) |
| B2, B3, B5, B7, B8 | unchanged |

Guards unchanged. A row that misses its go still ends the card.

**(6) Affected modules and files**

- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`: `:5893`, `:5894` (the seed) and the comment at
  `:5890`. **Today's law and the learner are not changed.**
- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`: new `M.pedal_stop`, `M.beta_rest_used`;
  `M.line_ped` (absent for a nil pedal left; the floor's margin), `step_wanted` (the line's floor input),
  `slack_targets`, `step_references` (two releases), `step_yaw_out` (clause (d), two thresholds),
  `step_steered`, `step_pedal_pre`, `M.drift_hold`'s call, the trace. The locals budget is counted
  (`[[BL-B151]]`).
- `flight_profile.lua` (three constants), `debug_api.lua` (three keys, testing aid).
- `aircraft-layer/tests/one_law_toy.lua`, `test_flight_law_one_lua.py`,
  `test_flight_control_one_law_seam.py`, `tools/replay_one_law.py`.
- **Not touched:** body-layer (the line said and its gate are as built), the wire, the sequences.

**(7) Risks, unknowns, second-order effect**

- **D15-6 is reckoned from one flight and not benched.** The balance of the two integrators is measured;
  that the blended rest value removes it is reasoning. (dd) proves the fixed point, B1 the flight. If B1
  still shows an offset, `slip_rest_blend` 0 gives the old behaviour back in flight for comparison.
- **In wind the sideslip (through the air) and the drift (over the ground) differ by the wind**, so the
  three readers cannot all be satisfied and a smaller offset returns. Weather is ignored by the user's word;
  named so it is not a surprise.
- **`beta_rest` at 80 km/h is whatever the ball rule learnt** (18.8° here). If that value is wrong, D15-6
  is consistent around a wrong number (U108).
- **A goal of 60 km/h or more with the pedal still on its stop has no exit** (D15-2). Far from anything
  flown; B6 prints pedal left at 60 km/h.
- **Between a real pin and the learner following it (5 s)** the line reads the seed. With the stops on
  (0.566) and never learnt, pedal left reads 0.11 too much. The stops are off while he flies (D14-10), and
  B0 reads the switch.
- **With a real pedal-out the sink can pass its bound while the speed builds** (D15-3). The hand-back at
  6 m/s under 40 km/h is behind it.
- **0.2 s may be short enough to fire on a gust or a sample.** It is a first cut and an in-flight key.
- **D15-5 changes plans at every speed.** Any existing bench case that changes is listed in (cl).
- **Second-order.** Stage 5 (breaks): a break reversed mid-turn can no longer leave the heading plan
  waiting. Stage 8: the seam's seed is shared code and stays when today's law goes. `[[BL-B144]]`: "move
  up" bounded by the pedal line now has its exits defined, and a translate will read the same drift goal.
  No open plan elsewhere assumes the behaviour changed here (1.25 is the only reader).

**(8) Decisions for the user (amendment 15)**

- **U107: At the floor, sinking, with the right pedal on its stop: may the collective rise at all while he
  speeds up?** Your ranking puts control (the pedal) above the floor, and your words of 2026-11-28 say
  speeding up is the only option with no altitude to spare. But the speed-up takes about 12 s, and at a
  floor of 30 to 50 m a sink of 2 m/s uses 24 m of it. recommend: **yes, by the pedal's last 0.05 only**
  (`ped_margin_floor` 0.0: about 0.13 of collective, about 0.7 m/s² of lift), never past the stop; why: the
  pedal is still never asked beyond its stop, and the floor gets something during those 12 s. The other
  ways: no raise at all (0.05: he may go under the floor until the speed gives lift), or a free raise at the
  floor (not recommended: left yaw can run away, your words). The build does not wait: it is one value.
- **U108: Between 25 and 80 km/h with the nose on your heading, may he move a little sideways of the nose?**
  At 80 to 100 km/h he already flies nose on the heading, wings level, moving 16° to 19° right of the nose
  (7 to 8 m/s sideways); D15-6 fades that to nothing at 25 km/h (about 3.4 m/s at 60 km/h, 1 m/s at
  40 km/h). recommend: **yes for now**, and judge it on card 12 against part A, which prints what the old
  law did; why: it is the smallest change that puts the nose on your heading at every rest, and it joins
  80 km/h without a step. The other way: he moves along the nose at slow speeds, holding a little bank
  against the drift. That also changes what he does at 80 to 100 km/h (flown on cards 9c and 10), so it
  would be its own amendment. And tell us: with the ball centred at 80 to 100 km/h, does the Hind really
  fly that far off its nose?

**1.27 Stage 5 (2026-12-14): breaks (amendment 16)**

DCS World video game add-on; the simulated Mi-24P. Architect pass on `feature/bl-b154-one-law` at `937f55ef`.
Design only; no code is changed and nothing was run. Inputs: the user's four answers of 2026-12-14
(`explore-stage5.md`, verbatim), OL16 and OL11 (`alignment.md`), the stage table's row 5 with amendment 3's
notes, 1.13, `[[BL-B150]]` and `plans/flight-lift-vector/debug-2026-12-03-fast-break.md`, the explore of
2026-12-03 (`plans/flight-lift-vector/explore-notes.md`, "BL-B150 explore"), the law as built
(`flight_law_one.lua`, `flight_control.lua` at this commit), card 12's flight of 2026-12-14. Numbers are
**measured**, **read** (the code), **reckoned** (by hand, not benched), **existing** or **first cut**. Code
lines are `flight_law_one.lua` unless a file is named.

**(1) What a break is in the one law, and what the pilot gets**

A break is already there as targets: the simple break of 2026-12-03 is shared code and the one law reads it
(**read**: `flight_control.lua:1112` `law_break_goal`; `:1437` the 40° bank limit; `:1519` the break pace on
the heading row; `:1005` the slack row; `:2478` the marker cleared when the heading is within 5°). No break
has flown on the one law. So Stage 5 is not a new mechanism. It is four changes to the break's targets and
to its row of the slack table, each from one of the user's answers, a bench that enters the regime of 1.13 on
purpose, and card 13.

What the pilot gets, in his terms:

- "Break left": he rolls to 40° at the break pace and turns 90°, left and right alike, with no wobble.
- Called under 200 km/h, he speeds up to 200 km/h while he turns. Called faster, he keeps the speed he has.
- If the power runs short he lets the height go first, as far as there is height to spare, and keeps the
  bank and the speed. With no height left to spare he eases the bank. He never gives speed in a break,
  except to real ground.
- He never goes under 100 m above ground in a break called above it, and never under the ordinary floor.
- At the end he holds what he has: the new heading, the height he ended at, the break's speed. He does not
  climb back.

**(2) Design Overview (diagrams)**

**Diagram 19: a break through the law, and who owns what.**

```mermaid
flowchart LR
  subgraph BODY["body-layer: the rule and the voice"]
    V["'Break left', 'break right', 'break away'<br/>a heading 90 or 180 deg off<br/>and the break's turn rate"]
  end
  subgraph SEAM["flight_control.lua: the seam, shared by both laws"]
    BG["The break's three goals, set at once<br/>heading<br/>height: the height he has now<br/>speed: the set speed goal,<br/>raised to 200 km/h if lower, at most 280 km/h<br/>(U110)"]
    DES["Desired state: the same goals, same frame<br/>status, readback, unpark"]
    END["Break ends<br/>height goal becomes the height he has"]
  end
  subgraph LAW["flight_law_one.lua: the one law"]
    WHEN["The WHEN, in one place<br/>break marker set:<br/>heading row at the break pace<br/>bank limit 40 deg<br/>the break's row of the slack table<br/>the break's clearance in the floor"]
    GEN["Three smooth changes<br/>heading, speed, height"]
    WANT["Wanted acceleration<br/>forward, sideways, up"]
    SPARE["Height to spare, 0 to 1<br/>one pure function"]
    SHARE["Sharing when lift is short"]
    SOLVE["Direction and length of the lift,<br/>the solve, four controls at their paces"]
    PROT["Inputs, as in all flight<br/>floors, ground ahead, control left,<br/>rotor RPM, blade stall, pedal"]
  end
  V --> BG
  BG --> DES
  BG --> WHEN
  WHEN --> GEN --> WANT --> SHARE --> SOLVE
  SPARE --> SHARE
  PROT --> SHARE
  PROT --> SOLVE
  SOLVE -->|"heading within 5 deg: marker cleared"| END
  END --> DES
```

**Diagram 20: one break from call to hold.**

```mermaid
stateDiagram-v2
  [*] --> InBreak: break called, three goals set at once
  InBreak: IN THE BREAK
  InBreak: bank up to 40 deg at the break pace
  InBreak: speed toward 200 km/h, or held if he was faster
  InBreak: height goal is the height he had
  InBreak: power short - height gives, then bank
  InBreak --> InBreak: another break (new heading, the height he has now)
  InBreak --> After: heading within 5 deg
  InBreak --> After: a new heading or turn command
  InBreak --> [*]: hand-back or park
  After: AFTER THE BREAK
  After: ordinary pace and bank limit
  After: height goal is the height he has now, no climb back
  After: speed goal stands (still speeding up to 200 km/h if not there, U109)
  After: heading is the break's heading
  After --> [*]
```

**Diagram 21: what gives when the power runs short in a break.**

```mermaid
flowchart TD
  C["First, always: the collective goes only as far as<br/>control left, rotor RPM, blade stall and the pedal allow,<br/>at its own pace (aircraft limits and controllability)"]
  C --> A{"Lift enough for the turn,<br/>the speed and the height together?"}
  A -->|yes| ALL["All three as asked. Most breaks."]
  A -->|no| G{"Does a floor or the ground ahead<br/>need lift now?<br/>(ordinary floor, the break's 100 m, ground ahead)"}
  G -->|yes| P["Protective, as in all flight:<br/>the height keeps its demand,<br/>the bank eases, the speed lends"]
  G -->|no| S{"Height to spare?"}
  S -->|"yes"| H["HEIGHT GIVES.<br/>He sinks, at most the routine 8 m/s.<br/>Bank and speed are kept."]
  S -->|"running out"| M["Height gives less and the bank<br/>begins to ease, in proportion.<br/>No step between the two."]
  S -->|"none"| B["BANK GIVES.<br/>Height holds inside its 10 %.<br/>Speed is kept."]
  H --> BACK["Everything comes back by itself<br/>as lift returns. The bank does not<br/>return while there is still no height to spare."]
  M --> BACK
  B --> BACK
  P --> BACK
```

**Diagram 22: the lines in height, for three breaks.**

```mermaid
flowchart LR
  subgraph B300["Called at 300 m above ground"]
    direction TB
    a1["300 m: the height goal"]
    a2["300 to 200 m: height to spare<br/>(gentle: 100 m lost at most)"]
    a3["200 m: nothing more to spare, the bank gives"]
    a4["100 m: the break's clearance, firm<br/>(arrest ends by 95 m)"]
    a5["50 m: the ordinary floor, firm (47.5 m)"]
    a1 --- a2 --- a3 --- a4 --- a5
  end
  subgraph B150["Called at 150 m above ground"]
    direction TB
    b1["150 m: the height goal"]
    b2["150 to 100 m: height to spare<br/>(bounded by the clearance)"]
    b3["100 m: the break's clearance, firm (95 m)"]
    b4["50 m: the ordinary floor, firm (47.5 m)"]
    b1 --- b2 --- b3 --- b4
  end
  subgraph B60["Called at 60 m above ground"]
    direction TB
    c1["60 m: the height goal"]
    c2["60 to 54 m: his ordinary 10 %,<br/>the only height to spare"]
    c3["54 m: the break's firm line here (U111)<br/>(arrest ends by 51.3 m)"]
    c4["50 m: the ordinary floor, firm (47.5 m)"]
    c1 --- c2 --- c3 --- c4
  end
```

**(3) What is built (D16-0 to D16-7)**

*What already governs this (step 3a; grep of `Petrobrain/` and `flight_profile.lua` at `937f55ef`).*
`break_max_bank_deg` 40°, `break_omega_heading` 1.0 (the break pace on the heading row),
`break_speed_goal_kmh` 200 km/h, the rule's own `BREAK_TURN_RATE_DEG_S` 40 °/s
(`body-layer/config/rules/flight.lua`), `limits.heading_band_deg` 5° (what ends a break),
`one_law.deviation_frac` 0.10, `one_law.slack_rate_per_s` 2.0 /s, `limits.floor_agl_m` 50 m,
`floor_dip_tolerance_frac` 0.05, `alt_accel_cap_mps2` 1.0 m/s², `protective_accel_cap_mps2` 5.0 m/s²,
`a_u_d_down_max_g` 0.3, `routine_descent_rate_mps` 8 m/s and the sink bound by speed (`height_row`),
`one_law.ped_sink_fade_mps` 0.5 m/s (`M.sink_room`), `limits.max_ias_kmh` 280 km/h (D13-1), the collective's
pace 0.4 /s, `law_stopping_height` (`flight_control.lua:685`). **Each is reused.** New:
`break_clear_agl_m`, `break_loss_max_m`, `break_arrest_mps2`, `break_spare` (D16-6); no existing constant
governs any of the four (the 100 m line of 2026-12-03 was withdrawn with the simple break and its constant
is gone: grep for `clear`, `height_lost`: 0 hits).

*D16-0. Measured first, with the law unchanged.* Before any change, the bench flies the breaks the one law
already has and prints one table: a 90° break left and right at 100, 150, 200, 250 and 280 km/h from 500 m,
and at 60 m from 150 and 200 km/h. Per break: seconds to the heading band, seconds at 35° of bank or more,
the bank's top, the height's lowest, the speed's lowest and highest, the collective's top, control left's
lowest, the largest pitch rate, the rotor RPM's lowest. Stepped through the law and the toy, not reckoned
(architect memory: a turn's timing is stepped, not divided). Recorded as the base every later item is
compared with. **Reckoned, to be replaced by that table:** a 40° bank turns 11.3 °/s at 150 km/h, 8.5 °/s
at 200 km/h and 6.8 °/s at 250 km/h, and the roll-in takes 4.5 s and 3.5 s at 150 and 200 km/h (bench,
1.14), so 90° is about 12 s, 14 s and 17 s; 150 to 200 km/h takes about 10 s at the ordinary pace, so the
speed and the heading arrive about together from 150 km/h, and from 100 km/h the heading arrives first, at
about 145 km/h.

**Revised by U110 (2026-12-14, "keep the current set speed goal"): the break keeps the stored speed goal,
raised to 200 km/h if it is lower; the IAS argument below is used only when no speed goal is stored. See the
U110 answer in 1.27 (10). The text below is the design as first written.**

*D16-1. The break's speed goal (answer 2: "always accelerate to 200 km/h, if below it. If faster, keep
current speed").* `law_break_goal` gets the present IAS as one more argument, from the one law's call only:

```
speed goal of a break = clamp( max(break_speed_goal_kmh, IAS now), 0, limits.max_ias_kmh )      km/h
```

written when the message carries no speed of its own and it differs from the stored goal by more than
0.5 km/h; written to the desired state in the same frame, its stamp taken as applied (as built for the
200 km/h case, `flight_control.lua:5402` to `:5421`). So: called at 120 km/h, 200 km/h; at 230 km/h, 230
km/h; at 290 km/h, 280 km/h (the bound of D13-1, slowly, as any speed above it). **A speed he was still
changing toward is replaced** (called at 220 km/h on the way to a spoken 250 km/h: he holds 220 km/h):
that is the answer's words, and it is asked back as U110. **Missing or non-finite IAS:** the argument reads
as absent and the function does what it does today (200 km/h only when the stored goal is lower). Today's
law passes no IAS, so its break is unchanged, bit for bit.

How the speed-up and the turn share the time: they do not take turns. Both are smooth changes of the same
generator, started in the same step, each at its own pace (the heading at the break pace, the speed at the
ordinary one), and the sharing of 1.4 acts only if lift is short. Under 80 km/h the content is Stage 7's
(the heading plan's top rate blends toward the hover turn's 8 °/s, the bank toward the drift hold), so a
break from the hover is a pedal turn that becomes a banked turn as the speed comes; nothing is added for it.

***Decision REVISED 2026-12-14 (amendment 16), of the simple break's "a goal of this or more is left
alone" (`flight_profile.lua:349`), for the one law only.*** What forced it: answer 2.

*D16-2. Height to spare, one pure function.* `M.break_spare(h, w, goal, sink_room, cfg, limits)` returns a
number from 0 (none) to 1 (plenty). `h` is the height above ground, `w` the vertical speed, `goal` the
break's height goal above ground.

```
firm   = max( floor in force, min(break_clear_agl_m, goal × (1 − deviation_frac)) )     the break's firm line (D16-4)
L      = max( firm, goal − break_loss_max_m )                                           where the spare ends
need   = w² / (2 × (h − L))  when sinking, else 0                                        m/s², to stop at L
s_h    = 0 when h ≤ L, else 1 − clamp( need / break_arrest_mps2, 0, 1 )
spare  = min( s_h, sink_room )
```

- The spare ends at the nearer of two lines: the firm line under him, and 100 m under the height he had
  (the gentle limit: *"100-150 range is acceptable, 200 is getting to be quite a lot"*).
- It is measured by stopping, not by distance (architect memory: a height limit's onset is stopping-distance
  arithmetic). `break_arrest_mps2` **1.7 m/s²** is the arrest the pilot flew on the same sink (**measured**,
  explore notes of 2026-12-03); range 0.5 to 3.0. **Reckoned:** sinking 8 m/s the spare is gone 19 m above
  `L`, so a break from 300 m keeps its bank until about 81 m are lost; at 4 m/s, until about 95 m.
- `sink_room` is the pedal line's own function (`M.sink_room`, D14-7) read against the height plan's sink
  bound by speed (8 m/s from 80 km/h up): the spare closes over the last 0.5 m/s before the bound. So height
  is given at no more than the routine sink, by the same function that bounds it elsewhere (U112).
- **Missing or non-finite** `h`, `w`, `goal` (or a goal not above ground: a barometric goal spoken
  mid-break), `break_arrest_mps2`, `break_loss_max_m`, or `break_spare` off: spare is **0**. Unknown height
  is never read as height to spare; the break then shares as the ordinary turn does. A non-finite
  `break_clear_agl_m` leaves the firm line at the floor in force.
- Computed each step, stored only as the trace value `ol_spare`.

*D16-3. The break's row of the slack table (answer 1: "altitude gives first, if there is altitude to spare.
Bank second.").* In `slack_targets`, while the break marker is set and the floor's need does not bind:

| What is asked | Slack in a break | As built |
|---|---|---|
| The turn (bank) | `1 − spare` | 1 (U65: bank first) |
| The height's upward correction | `spare + (1 − spare) × the ordinary value` (a change in progress 1; a held height the unused share of its 10 %) | the ordinary value |
| The speed, speeding up to 200 km/h or held | 0 | 0 only while under 200 km/h; a held speed lent its 10 % |
| With the floor's or the ground's need binding | as built: the height 0, the bank and the speed 1 (a speed-up the ground asks to keep, and one the pedal needs, still 0) | same |

The stored slack values move toward these at `slack_rate_per_s` as built, so nothing steps when a break
begins, ends, or the spare runs out. Outside a break the table is as built, bit for bit.

How this gives the order, with no rule for it. With lift short and spare 1, the bank and the speed keep
their wanted acceleration and the height's correction is shared away: the collective stands at whatever its
lines allow, the lift vector stays banked, and he sinks. The bank limit stays 40°, so a shorter lift is not
answered with more bank; the turn is a little slower than the plan's and the heading plan waits for him by
its lead bound, as any plan does (1.2). As the spare falls the height's correction comes back and the bank
begins to give, in proportion. With the spare gone the bank gives fully and the height is held as in an
ordinary turn. The bank comes back only as lift does, and near the line the spare is still small, so it
does not ease and return in a cycle (the second raise of sortie 15 came from exactly that return).

Why the collective's raise is safe here: nothing in this row asks for it. The raise is the lift row's,
bounded by control left, the rotor line and the pace as in all flight, with the expected stick and pedal
going in with it (1.7a). When those lines stop the raise, the break spends height instead of control, which
is the user's ranking (limits and controllability, then a protective need, then the routine profile) and
his own technique (*"A break is allowed to sink because turn rate is prioritized"*).

***Decision REVISED 2026-12-14 (amendment 16), of U65 and 1.4's rows "A turn in progress ... in a break 1
(U65: bank gives first)" and "Break acceleration toward 200: 0 while under 200".*** What forced it:
answers 1 and 2. This is the re-examination the user asked for on 2026-12-04.

*D16-4. Both floors hold (answer 3: "both").* `floor_in_force` (`:918`), read by the floor's need under him
and by the need from the ground ahead (`:1979`), gets one more term while the break marker is set and the
height goal is above ground:

```
floor in force in a break = max( the floor in force as built, min(break_clear_agl_m, goal × (1 − deviation_frac)) )
```

- **Called at about 111 m or higher:** the firm line is **100 m** (the user: *"keep 100 m as the ground
  clearance in a break to avoid potential buildings and such"*). The floor's own 5 % dip tolerance applies
  as to every floor: the arrest ends by 95 m.
- **Called lower:** the firm line is the bottom of the 10 % band of the height he had (72 m for 80 m, 54 m
  for 60 m), never under the ordinary floor. He does not climb to 100 m first, and a break at 80 m does not
  get a protective line inside the band he is allowed anyway. Asked as U111; the other way (only the
  ordinary floor under 100 m) is one line less.
- **The ordinary floor line holds too, by construction:** the term only ever raises the floor in force.
- The floor's need stays what it is: the acceleration that stops the present sink at the line, exempt from
  pace and from nothing else, flown through the same solve under the same control bounds. So the break's
  clearance is a protection as an input, not a break rule. The ground ahead reads the same value, so a break
  toward rising ground is bounded by the same need (amendment 9's second-order note).
- **The low break at 60 m** (the strict xfail on `main`, 47.31 m against 47.5 m, on today's law). On the one
  law: test (dj) flies the same break. Its firm line is 51.3 m, 3.8 m above the ordinary one, the floor's
  need stops the sink there, and the bank gives before it. (Most of that dip in today's law was the 150 to
  200 km/h speed-up, 49.15 m with no turn at all; (de) prints what the one law does with it.)
  **Today's law and its xfail are not changed**: the xfail goes with today's law in Stage 8. If (dj) still
  reads under 47.5 m after D16-2 to D16-4, it comes back to the Architect with the bench's numbers; it is
  not tuned away on the toy and not accepted.
- A non-finite `break_clear_agl_m` or goal, or a goal not above ground: the floor in force as built.

*D16-5. Roll-out holds the end state (answer 4: "hold the state at end of break").* As built the height
goal stays the entry height (U62), so after a break that spent height he would climb back. Changed, in the
seam (`flight_control.lua`, the one law only):

- **When:** the break marker goes from set to clear while the law keeps flying: the heading came inside its
  band (`:6163`, where the settled heading is already written back), or a new heading or turn command ended
  the break (`apply_desired_changes_to_law`). Not at a hand-back or a park (the law state is gone).
- **What:** if the height goal is still the one the break itself set, the goal becomes
  `max(law_stopping_height(h, w, alt_accel_cap_mps2), the floor in force)`, above ground: the height at
  which the sink he has can be stopped, the take's own formula (`:1218`), so the plan levels off and does
  not come back up. It goes to the law by `law_apply_goal` (the height plan is carried, only its goal
  moves) and to the desired state in the same frame, stamp taken as applied.
- **"Still the break's own":** the seam keeps the stamp of the height the break wrote
  (`fc_break_stamp_alt`). A height spoken during the break has a newer stamp and is left alone (the old
  trap: a value spoken mid-break was overwritten). A break whose message carried a height wrote none.
- **Speed:** the break's speed goal stands. Called under 200 km/h and the heading reached first, he carries
  on to 200 km/h at the ordinary pace and holds it (U109). Called faster, he holds the entry speed.
- **Heading:** as built.
- **A break called during a break** sets the height he has now by `law_break_goal` as built, so breaks in a
  row never climb back between them.
- **Missing or non-finite** `h` or `w` at that moment: no height is written and the goal stands (no
  invented value); the next break or command sets one.

***Decision REVISED 2026-12-14 (amendment 16), of U62 ("the height and speed goals stand" at a break's
end), for the height, in the one law only.*** What forced it: answer 4, and D16-3 (a break may now end
lower than it began).

*D16-6. Constants, keys, trace.* New in `flight_profile.lua` under `one_law`, each with its bounds and a
comment in the profile's own pattern: `break_clear_agl_m` 100 m (50 to 200; the user's number);
`break_loss_max_m` 100 m (50 to 200; the user's *"about 100 m"*); `break_arrest_mps2` 1.7 m/s² (0.5 to
3.0; measured, hand-flown); `break_spare` 1 (0 is the break as built before this amendment, for the bench
difference). All four are in-flight keys (testing aid). Trace: `ol_spare`, `ol_floor_f` (the floor in
force, m), and the existing `ol_a_need`, slack values, `ol_lim`. The replay tool passes the new fields.

*D16-7. Testing aids (light path, main loop, before the card).* (1) An in-flight key `lift_short_test`
(0 off; 0.1 to 0.4): the collective's top is read that much lower by the collective's lines, so a power
shortage can be provoked at 600 m in calm air, as `ped_stop_test` provokes the pedal line. Cleared at every
take. (2) The debug tool sends a break through the voice path and prints, per break: seconds to the band,
the bank's top and its overshoot, the height at the call, the lowest and at 20 s after the end, the speed's
lowest and highest, the collective's top, control left's lowest, the largest pitch rate and nose swing,
pedal left's lowest, the rotor RPM's lowest, `ol_spare`'s lowest. (3) A guard for the card: control left
under 0.4 ends the row and the card (amendment 3's rule).

*Checked while designing, for the Implementer to confirm by grep before building:* nothing in body-layer
speaks on the height being out of its band (`in_band_altitude` is read into the status,
`belief/flight_control.py:519`; no line was found keyed to it). If a line is found, it must not fire for a
break that is spending height on purpose, and that comes back as a question.

**(4) Co-moving fields**

Step 6a's trigger fires: the break marker is written from outside (a command) and cleared inside (in
band), and the goals, the bank limit, the pace row, the slack row and now the floor in force follow it.
Built from the writers (`grep -n 'rate_override_deg_s *=' Petrobrain/*.lua`: `flight_control.lua:1008`,
`:1029`, `:1359`, `:3803`; `flight_law_one.lua:1696`, `:2479`), the writers of the height goal
(`flight_control.lua:1032`, `:1094`, `:1330`; `flight_law_one.lua:1697`), of the applied stamps
(`flight_control.lua:5380`, `:5388`, `:5417`, `:5418`, `:5629`, `:6041`, `:6145`, `:6673`) and every
`fc_law = ` site (`:5422`, `:5623`, `:5821`, `:5978`, `:6028`, `:6123`, `:6324`, `:6352`, `:6667`).
**The Implementer greps all four again before building and adds any site this table missed.**

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `rate_override_deg_s` (the break marker) | external (a break; a heading or turn command); internal (in band) | break begins | the bank limit, the heading row, the slack row's targets and the floor in force all read it in the same step; no second field records "in a break" |
| `rate_override_deg_s` | internal | heading in band | nil in that step; the height re-aim (D16-5) is applied by the seam in the same frame |
| `rate_override_deg_s` | external | a heading or turn command during a break | nil (as built); the height re-aim runs after `law_apply_goal`, unless that same command is a break |
| `alt_goal_m`, `alt_goal_ref`, `desired.alt_m` | external (a height; a break); **new: the seam at a break's end** | break ends, the break's stamp still the latest | the stopping height, not under the floor in force, above ground; law and desired state the same value in the same frame; the height plan carried, not rebuilt |
| `alt_goal_m`, `desired.alt_m` | external | break ends after a height was spoken during it | unchanged: the spoken height |
| `fc_break_stamp_alt` (new, `flight_control.lua`) | internal | a break writes its height | the stamp of that write |
| `fc_break_stamp_alt` | internal | break ends (either way); take; every clear of `fc_law` (five sites); the two stamp resets (`:5629`, `:6673`) | nil |
| `speed_goal_mps`, `desired.ias_kmh` | external; the seam at a break's start | break begins with no speed in the message | `max(200 km/h, stored speed goal)` (U110), at most 280 km/h; with no stored goal, `max(200 km/h, IAS now)`; same frame in both, stamp taken as applied; with no finite IAS and no stored goal, as built |
| `speed_goal_mps`, `desired.ias_kmh` | | break ends | unchanged |
| stored slack values | internal | break begins, ends; spare changes; a need binds or releases | move toward the row's targets at 2.0 /s; never rebuilt |
| floor in force (not stored) | internal, each step | break begins or ends | a function of the marker and the goal; the floor's need may appear in the step a break begins while sinking near the line, and is flown inside the controls' own paces |
| heading, speed and height plans | internal | break begins, ends, the height re-aim | carried, never rebuilt; only a goal or a row moves |
| a standing break carried through an unpark (`:6028`) | internal | unpark | as built: it is applied without `law_break_goal`, so it has no break stamp and its height is not re-aimed at the end (a risk, (9)) |

**(5) Tests**

The toy gains one option, sanity only: a collective top (`c_top`) that the lines read, for a shortage; and
it is flown with its bank's cost in lift as it already has (the load times the cosine). Each closed loop is
run on the toy before its assertions are written.

- **(de) the base table** (D16-0): printed and recorded with the law unchanged; nothing asserted.
- **(df) `M.break_spare`:** 1 when level and above the lines; 0 at or under `L`; the reckoned points
  (8 m/s: gone 19 m above `L`; 4 m/s: 4.7 m); the nearer of the two lines wins; closes with the sink room;
  0 for each missing or non-finite input, for a barometric goal, and with `break_spare` 0.
- **(dg) the row:** in a break with spare 1: bank 0, height 1, speed 0; with spare 0: bank 1, height its
  ordinary value, speed 0; with the floor's need binding: as built. The stored values never move faster
  than 2.0 /s through a break's start, its end and the spare running out. Outside a break: the digest (cl)
  bit for bit.
- **(dh) power short at height** (toy, `c_top` set so a 40° turn at 200 km/h cannot be held level, from
  500 m; left and right): the bank stays at 35° or more while height is given; the sink never passes the
  routine bound by more than 0.5 m/s; no more than 100 m are lost plus the stopping margin the bench
  prints; then the bank eases and the height holds; the speed never falls more than 3 % under the break's
  goal; control left stays above 0.4; the bank never passes 45°. **Counterfactual** (`break_spare` 0): the
  bank eases at once and no height is given.
- **(di) the clearance:** the same shortage from 150 m: never under 95 m. Called at 105 m sinking 5 m/s:
  no control moves more than its bound in a step, never under the line by more than the bench's base case
  for the ordinary floor (test (y)).
- **(dj) the low break:** at 60 m from 150 and from 200 km/h, left and right, the bank's cost on: the
  lowest height is at or above 47.5 m, and inside 10 % of 60 m at 20 s after the end. The one law's version
  of `test_a_break_at_60_m_stays_above_the_ordinary_floor_line`; no xfail. Also from 100 km/h, printed.
- **(dk) the speed goal:** called at 120 km/h: 200 km/h in the law and the desired state the same frame,
  stamp applied, not applied back the next frame. At 230 km/h with 250 km/h stored: 250 km/h (U110). At 220 km/h with
  150 km/h stored: 200 km/h. No stored goal: at 230 km/h, 230 km/h; at 290 km/h: 280 km/h. A speed in the message: left alone. IAS missing or NaN: as built. Through today's law: bit for
  bit (the seam tests).
- **(dl) the roll-out:** a break that lost 60 m ends: the height goal is the stopping height, in the law
  and the desired state the same frame; 30 s later he is within 10 % of it and has not climbed more than
  10 m; a height spoken mid-break is kept; a heading command mid-break re-aims the same way; a break called
  mid-break takes the height he has; with `h` or `w` missing nothing is written; called at 120 km/h for
  30°, the speed still goes to 200 km/h after the heading is reached. Through today's law: unchanged.
- **(dm) the regime of 1.13, the gate before the card** ((o4) P1 again with the values the cards tuned,
  amendment 3): a 40° break at 200, 250 and 280 km/h, left and right, on both settings of the toy's
  unstable nose (1.04 s at 0.92, measured; 0.65 s at 0.96, inferred): control left stays above 0.4, the
  nose inside ±20°, no hand-back. **A case that does not pass comes back to the user before anything
  flies.**
- **(dn) in a row, and calm both ways:** left, right, left at 200 km/h, each called as the last one ends;
  one reversed mid-turn (D15-5: the heading plan turns round); with the toy's pedal-moved nose on. No swing
  that keeps its size in pitch or bank; the left and the right break differ by no more than the bench
  prints for an ordinary turn's left and right.
- **(do) from slow:** called at 60 km/h and in the hover: every command finite, the pedal never past its
  stop, the speed-up for control and the pedal line as built, 200 km/h reached. Sanity, not a timing.
- **(cl) the digest:** every case with no break in it is bit for bit. Cases with a break that change are
  listed with their difference.

Build order: (de) first, alone. D16-2 with (df); D16-3 with (dg), (dh); D16-4 with (di), (dj); D16-1 with
(dk); D16-5 with (dl); D16-6; then (dm), (dn), (do); the replay tool; D16-7 by the main loop. The Reviewer
runs on the batch; plan-aligner checks 1.27 against the four answers, OL16 and OL11, and as a whole with
amendments 9, 10, 13 to 15 (what now moves a height goal, a speed goal, and the floor in force).
Performance, security, DoD and the merge stay once for the whole one-law change (user, 2026-12-04).

**(6) Card 13**

Branch `feature/bl-b154-one-law`: `git checkout feature/bl-b154-one-law` in the root. Mission started
**with** the flag file. Air start, the sea or flat ground, calm, SAU off. Flown by the main loop through the
debug API, the user in the cockpit; the user's rows are marked. Slowest first (amendment 3). Rows 1 to 6 at
**600 m above ground**. Every break is 90° unless the row says otherwise, and every row prints D16-7's
list.

| Row | Flown | Go |
|---|---|---|
| 1 | 150 km/h: break right; settle 20 s; break left | bank 35° to 45°, no swing in pitch or bank that keeps its size, the nose within ±20° and moving no faster than 6 °/s; height within 10 %; 200 km/h reached and held; at the end the heading within 2° inside 10 s of roll-out; **left and right alike** (seconds to the band within 15 % of each other, the same peaks within the printed spread); control left never under 0.4 |
| 2 | 200 km/h: break right; break left | as row 1; speed never under 190 km/h |
| 3 | 250 km/h: break right; break left (the regime of 1.13) | as row 1; speed 240 to 260 km/h throughout (he keeps 250 km/h); the collective's top, the pitch rate and control left read against (dm) |
| 4 | 200 km/h: break left, break right, break left, each called as the last one ends; then a break left reversed to a break right mid-turn | as row 1 for each; no growth from one to the next; the reversal turns round without a wait |
| 5 | 100 km/h: break left; then from 280 km/h (say "speed 280", hold 20 s): break right | 100 km/h: he speeds up to 200 km/h, pedal left never under 0.05 for more than 1 s (D12-1 is parked here), heading reached, then 200 km/h reached. 280 km/h: the speed goal never above 280 km/h; as row 3 |
| 6 Power short, provoked | 200 km/h; `lift_short_test` set from the bench's value so a 40° turn cannot be held level; break left 180° ("break away"); then `lift_short_test 0` | **height gives first**: the bank stays 35° or more while he sinks; sink never over 8.5 m/s; no more than 100 m lost plus the bench's stopping margin; then the bank eases and he holds; the speed never under 190 km/h; at the end he holds the height he has and does **not** climb back (within 10 % of it 30 s later); nothing oscillates |
| 7 Toward rising ground | card 8's leg off Polis, 200 km/h, 300 m over the sea: break toward the ridge | the ground's need is the same input as on card 8: never under the break's clearance over the ground he crosses; the bank eases for ground if it must; read: the climb the plan asks (it may ask 12 m/s, amendment 10) |
| 8 **Low breaks, the user's hand near the controls** (under the tool's 300 m guard, the user's to call off) | over the sea: (a) 150 m, 200 km/h, break left; (b) 60 m, 200 km/h, break right; (c) 60 m, 150 km/h, break left; (d) 60 m, 250 km/h, break right (U114) | (a) never under 95 m; (b) to (d) never under 47.5 m, height inside 10 % of 60 m at the end; otherwise as row 1 |
| 9 **The user's row** | front seat: call three breaks of your own, any speed from 100 to 280 km/h | your words: is this the break you want, left and right, alone and in a row? Written to `docs/acceptance/` |

*Guards.* The tool's own (nose beyond ±30°, bank beyond 60°, under 300 m above ground except row 8; a
manoeuvre starts only settled); control left under 0.4 ends the card; the law's own hand-backs stay behind
them. A row that misses its go ends the card. When the card is done the tool hands back and stops the
recorder by itself (user, 2026-12-06). Before the take the main loop reads the trace's `law` and stops if it
is not `one`.

*What the card closes.* Stage 5, and with it `[[BL-B150]]` (the fast break, the right-break wobble of
`[[BL-B146]]` folded into it, the 100 m of height, the roll-out).

**(7) Affected modules and files**

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`: new `M.break_spare`; `floor_in_force` (the
  break's term; it gets the profile); `slack_targets` (the break's row; it gets the spare); `step_wanted`
  (computes the spare, passes it); the trace. The locals budget is counted (`[[BL-B151]]`).
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, shared code, the one law's path only:
  `law_break_goal` (one optional argument); `apply_desired_changes_to_law` and the settle site at `:6163`
  (the height re-aim); one new module local `fc_break_stamp_alt` and its clears. **Today's law's output is
  not changed**; the seam's bit-for-bit tests prove it.
- `flight_profile.lua` (four constants), `debug_api.lua` (their keys and `lift_short_test`, testing aid).
- `aircraft-layer/tests/one_law_toy.lua`, `test_flight_law_one_lua.py`,
  `test_flight_control_one_law_seam.py`, `tools/replay_one_law.py`.
- `body-layer/tools/flight_test.py` (the break rows' print-out and the control-left guard; testing aid).
- **Not touched:** body-layer's rules and voice (the break words, `BREAK_TURN_RATE_DEG_S`, the readback),
  the wire, today's law and its tests (the strict xfail included), world-model.

**(8) Invariants**

- **Sane values, always.** The ranking is kept by construction: the collective's lines (limits and
  controllability) bound the lift before the sharing sees it; the floors and the ground ahead (protective)
  enter as the need, above the break's row; the break's own content (routine) is targets and a slack row.
  A need is real: unknown height is no spare; the break's clearance is a floor only for a break whose
  height goal is above ground. Every new number names its source (D16-6).
- **One law.** No break mode, no break rule: one pure function, one row of the existing "when" table, one
  term in the existing floor, two goal writes in the seam. Protections are inputs.
- **Actions, params, "when".** `M.break_spare` is a state param (a named read-only query with a declared
  range); the slack row is the "when", kept in `slack_targets`; the seam's goal writes are the action.
- **Tunables.** Outside body-layer the tuning loader does not exist; the four constants follow the law's
  own profile pattern (bounds, comment, in-flight key), as every one-law constant does.
- **Today's law is not changed.** Single-player, LAN only. Code owns the facts: the goals the law changes
  are written to the desired state, which is what the status and the readback read.

**(9) Risks, unknowns, second-order effect**

- **Nothing here is benched.** The times in D16-0 and the onsets in D16-2 are reckoned. (de) replaces them
  before anything else is built, and a table that disagrees with this section comes back before D16-2.
- **The toy is not the aircraft with the collective at its top under 1.3 g.** (dm) rests on one flight's
  growth and one flight's prevention (1.13). The card goes slowest first and control left under 0.4 ends
  it. This is the regime of sortie 15.
- **A real power shortage in a break has never been flown on the one law.** Row 6 provokes it with a test
  key at 600 m; a real one (heavy, hot, a break out of a full climb) may bring the rotor line and the
  control-left line in together, which the key does not reproduce.
- **With the bank at its limit and less lift, the turn is slower than the plan's** and the heading plan
  waits. A break that spends height therefore takes longer; (dh) prints by how much.
- **The floor in force steps when a break begins** (50 m to as much as 100 m). Called sinking just above
  the new line, the need appears in one step; the controls still move at their paces ((di)).
- **U111's firm line under 111 m is this pass's reading**, not the user's words; it is one line to remove.
- **`break_arrest_mps2` 1.7 m/s² is one hand-flown arrest.** Too large and the bank gives late and the firm
  line does the stopping (protective, the speed lends); too small and the bank gives early (the fault of
  the 2026-12-03 design, 23 m lost). `ol_spare` and `ol_a_need` on row 6 say which.
- **A break at 100 km/h has no pedal bound** (D12-1 parked). Row 5 reads pedal left; the tool's pedal
  guard ends the row.
- **A break parked and unparked mid-turn** is applied without `law_break_goal` and gets no re-aim at its
  end (as built; not flown, not changed here).
- **A break replaces a speed he was still changing toward** (U110).
- **Wind, weight and density** are not on the card (the user: ignore weather).
- **Second-order.** Stage 8 deletes today's law, and with it `law_break_goal`'s no-IAS branch, the simple
  break's tests and the strict xfail; the OL21 table's break rows are re-flown from card 13. Stage 6a (the
  SAU) reads rows 1 to 3 for any swing at rest after a roll-out. `[[BL-B150]]` and `[[BL-B146]]` close on
  card 13. An attack-run alignment built later on mode 1 inherits "break away" with a defined end state
  (heading, height he has, 200 km/h or more), which is what it will plan its run-in from. Open plans that
  assume a level break or U62's "goals stand" (`plans/flight-lift-vector/plan.md`, "simple break") are
  scanned when this merges (process step 10).

**(10) Decisions for the user (amendment 16)**

Already decided by your four answers and built into 1.27, not asked again: height gives first, then bank;
speed is not given in a break; the set speed goal, raised to 200 km/h if lower (U110); both floors hold; the
end state is held.

- **U109: A break called under 200 km/h reaches its heading before it reaches 200 km/h (from 100 km/h, at
  about 145 km/h). Does he carry on to 200 km/h and hold that, or hold the speed he had when the turn
  ended?** recommend: **carry on to 200 km/h**; why: *"always accelerate to 200 km/h"*, and the break's end
  state is then the same every time.
- **U110: A break called while he is still changing speed toward a speed you spoke (at 220 km/h on the way
  to 250 km/h): he holds 220 km/h and the 250 km/h is dropped. Is that what "keep current speed" means?**
  recommend: **yes**; why: your words, and speeding up costs the power the turn wants. The other way: a
  spoken speed above his present one is kept.
- **U111: A break called under about 110 m above ground: is its firm line 10 % under the height he had
  (72 m for a break at 80 m, 54 m at 60 m), never under the 50 m floor?** recommend: **yes**; why: he does
  not climb to 100 m first, the line never sits inside the 10 % he is allowed, and it joins the 100 m line
  with no step. The other way: under 100 m only the ordinary 50 m floor protects him.
- **U112: While a break gives height, may he sink faster than the routine 8 m/s?** recommend: **no,
  8 m/s**; why: it is the bound he has in all flight, and at 8 m/s the stop takes about 19 m. Your
  hand-flown breaks and the old law sank 10 to 13 m/s; a higher bound is one value if a break then feels
  held back.
- **U113: Are Diagrams 19 to 22 the design?** recommend: yes, or mark what is wrong on them.
- **U114: Card 13's low breaks: 150 m, then 60 m at 200, 150 and 250 km/h, flown by him with your hand near
  the controls. Do you want the 60 m break at 250 km/h on this card?** recommend: **yes, last**; why: it is
  the stage table's own row ("a low break at 250"), and rows 1 to 7 will have shown the regime first.

**Amendment 16 answered 2026-12-14 (user, verbatim):** *"U109 - yes / U110 - keep the current set speed goal /
U111 - as recommended / U112 - limit to normal 8 m/s / U113 - yes / U114 - ok"*.

So U109, U111, U112, U113 and U114 stand as recommended. **U110 is answered the other way, and it revises
D16-1** (main-loop wording, for the Implementer and plan-aligner to check against the user's words): a break
keeps the **set speed goal** (the stored goal), not the speed he is at when the break is called. With answer 2,
the break's speed goal is `clamp(max(break_speed_goal_kmh, stored speed goal), 0, limits.max_ias_kmh)`. That is
what `law_break_goal` already does today when no IAS is passed (*"200 km/h only when the stored goal is lower"*).
So D16-1's IAS argument is **not built**, unless there is no stored speed goal at all; in that case it reads
`max(200 km/h, IAS now)`. Worked: at 220 km/h on the way to a spoken 250 km/h he keeps 250 km/h; with the goal
set to 230 km/h he keeps 230 km/h; with the goal set to 150 km/h, slowing and at 220 km/h, he goes to 200 km/h
(answer 2's "always accelerate to 200 km/h, if below it", read against the set goal). Test (dk)'s cases and card
13's speed reads follow this. Today's law stays bit for bit either way.

**1.28 Stage 8 (2026-12-15): removal (amendment 17)**

DCS World video game add-on; the simulated Mi-24P. Architect pass on `feature/bl-b154-one-law` at `1317907a`.
Design only; no code is changed. Inputs: the user's word of 2026-12-15 (*"1 - yes, on to stage 8"*), OL21 and
OL22 with "Settled by the user, 2026-12-04" (`alignment.md`), the stage table's row 8, section 5, 1.26 (10),
1.27 (9), the code at this commit, cards 8, 12 and 13, `[[BL-B151]]`, `[[BL-B150]]`, `[[BL-B144]]`. Numbers
are **counted** (a script or `luac5.1 -p -l -l` this pass), **read** (the code), **reckoned** (by hand) or
**existing**. Counts by `grep` are the Implementer's to run again before deleting; a name here is a claim about
`1317907a`.

**(1) What goes, what stays, what moves**

In the pilot's terms nothing changes in how he flies. The second law, the choice between the two and
everything only the second law read are taken out. The one law, flown on cards 1 to 13, is not edited except
where it still reads the seam's number (2).

*`flight_control.lua`: goes (30 functions of today's law, about 2950 lines, and the seam; **counted**)*

| What | Functions | Why it can go |
|---|---|---|
| Today's law | `law_init_at_take`, `law_update`, `law_outputs` | called only through the seam; the one law has its own three |
| Its three shapers | `law_heading_shaper`, `law_altitude_shaper`, `law_speed_shaper` | called only by `law_update` |
| Its ground handling | `law_terrain_w_floor`, `law_terrain_rise_rate`, `law_terrain_follow`, `law_terrain_follow_deadband`, `law_terrain_follow_rise_ahead` | the one law has its own ground line (Decision REVISED, amendment 9); the relay and its numbers stay |
| Its routine and power rules | `law_routine_rate_band`, `law_routine_sink_cap`, `law_power_balance`, `law_speed_trim_rate`, `law_vff_target` | called only by today's law |
| Its pedal and collective rules | `law_pedal_margin`, `law_pedal_from_collective`, `law_pedal_feedforward_rate`, `law_stick_counter`, `law_raise_lag_s`, `law_lever_follow` | the hover shaper, the pedal ease, both speed-up triggers, Y11's band and the yaw-hold band of 1.26 (10) |
| Its small helpers | `law_tilt_ff_up`, `law_phi_ff_deg`, `law_theta_ff_deg`, `law_bank_target_limit_deg`, `law_ball_weight`, `law_lift_length_g`, `law_wrap180` | no other caller |
| The collective-step aid | `law_collective_step_cal`, `COLLECTIVE_STEP_CAL_ARMED` and its flag read, `cal_phase`, `cal_trim` | a testing aid of today's law only; the written-step aid (`flight_step_aid.lua`) and the debug API replaced it in Stage 0 |
| The seam | `law_call`, `ONE_LAW_ARMED` and its flag read, `fc_law_kind` (set at the take, reset at 5 sites, 8 readers) | (2) |
| The test exports of all of the above | the `M.law_*` lines at the end of the file | their tests go |

*`flight_control.lua`: stays, as the one law's frame (who reads it)*

| What stays | Read by |
|---|---|
| The frame loop, take, release, park and unpark, the lease and limits, link-lost hand-back, reset | every take; `flight_desired.lua` through `M.mode_info` |
| `read_measured`, the estimator (`est_*`, `read_estimator_raw`, `est_sample`), `law_lambda`, the rotor and engine RPM reads | the one law's `measured`; `flight_signals.lua`; `flight_desired.lua` through `M.get_lambda`, `M.get_phi_bar`, `M.get_take_speed_kmh`, `M.takeover_level_bank_deg` |
| Goals: `law_apply_goal`, `law_break_goal`, `law_break_roll_out`, `seam_break_roll_out`, `apply_desired_changes_to_law`, `build_take_seed`, with `law_h_ref_agl`, `law_turn_rate_at_bank`, `law_stopping_height` | the one law's state, each frame; body-layer's commands |
| The terrain relay (`parse_terrain_relay`, the projection in the frame, `terrain_max_age_s`) | the one law's ground line |
| The output stage: `law_domain`, `command_for`, `write_outputs`, `output_hold_axis`, the write-bias learner, the pedal-stop learner and its gate | every written control; the one law's pedal line reads the learnt stop |
| `law_due`, `law_clamp`, `law_is_finite`, `law_profile_num`, `law_wrap360` | the code above |
| The status line, with `fc_pedal_binding`, the bands and the floor and terrain marks | body-layer |
| The trace line's shared part and `flight_law_one.trace_fields` | the flight tool, the replay tool, every card |

**Nothing is renamed or moved between files.** `flight_law_one.lua`, the profile's `one_law` block, the
`ol_*` trace fields and the `one_law__KEY` debug keys keep their names: a rename would touch the 8496-line
toy suite, the cards and the skill for no change in flying. The shared `law_*` helpers stay in
`flight_control.lua` under their names. (Chosen here; local and reversible.)

*`flight_profile.lua` (**counted**: 154 top-level values and 155 in `one_law`)*

- **86 top-level values go**: every one whose only reader is a function in the first table (`omega_alt`,
  `k_theta`, `k_vff_climb`, `hover_pedal_band`, `stick_counter_*`, `routine_power_*`, `pedal_limit_positive`
  and the rest). The Implementer deletes by the rule, not by a list here: a value goes when, after the law is
  deleted, nothing in `Petrobrain/`, `Export.lua`, the tools or the tests reads it.
- **`ball_usable_range` goes**: nothing reads it today.
- **67 top-level values stay**: 48 the one law reads (`omega_heading`, `k_vs_error`, `break_max_bank_deg`,
  `routine_climb_rate_mps`, the terrain numbers, `k_yaw_damp`, the pedal-stop seeds) and 19 only the shared code
  reads (`law_hz`, the estimator's windows, `lambda_hover_kmh`, `lambda_forward_kmh`, the write-bias and
  pedal-stop learners, `output_hold_release_s`, `terrain_max_age_s`, `break_speed_goal_kmh`).
- In `one_law`: `min_take_ias_kmh` and `slow` go (2). 153 stay.

*Tests (`aircraft-layer/tests/`). Existing tests are rewritten here, not only extended or deleted; said
plainly because the escalation rule asks for it.*

| File | Tests | What happens |
|---|---|---|
| `test_flight_control_law.py` | 272 | **Deleted**: today's law on its toy plant. Before deletion its tests of functions that stay (`law_apply_goal`, `law_break_goal`, `law_lambda`, `law_turn_rate_at_bank`) are **moved** to a new `test_flight_control_goals.py`, seated on a state the one law's `init_at_take` makes |
| `test_flight_control_law_review_2026_12_01.py`, `..._s14_2026_12_01.py`, `..._simple_break_2026_12_03.py` | 26, 41, 17 | **Deleted** with their strict xfails, the 60 m break among them (the one law's own test of it has no xfail, 1.27 D16-4). Same move first for any test that calls only functions that stay (the simple break's pure `law_break_goal` cases) |
| `test_flight_control_lua.py` | 85 | **Rewritten in part.** It drives the frame loop with today's law flying. Its harness loads `flight_signals` and `flight_law_one`; tests of take, release, capture, refusal, pause, lease, terrain relay, learners and status keep their assertions; tests that assert today's law's own numbers (`test_arresting_a_climb_lowers_the_collective`, `test_pitch_below_theta_d_raises_the_written_command`, the trace-label order tests, the two collective-step flag tests) are rewritten on the one law or deleted with what they tested |
| `test_flight_control_one_law_seam.py` | 16 | **Rewritten.** The flag patch, the bit-for-bit digest of today's law and the "under 100 km/h is today's law" cases go. Kept without the patch: the real one law through the frame loop, the hand-back reasons, the speed-up for control, the stop seen. New: the one law's digest (5), and the take refused with no law (2) |
| `test_flight_control_break_roll_out_2026_12_14.py`, `test_flight_control_link_lost_lua.py` | 13, 6 | **Kept**, the flag patch and the today's-law halves of their parametrised cases removed |
| `test_flight_control_estimator.py`, `test_flight_control_pedal_ceiling_profile_lua.py`, `test_flight_signals_lua.py`, `test_flight_step_aid_lua.py`, `test_flight_desired_lua.py`, `test_flight_control_api.py` | 22, 2, 11, 9, 33, 67 | **Stay.** One field leaves `test_flight_control_api.py`'s sample (`fc_law_kind`) |
| `test_flight_law_one_lua.py`, `one_law_toy.lua` | 256 | **Stay**, untouched but for the `slow`-off and `min_take_ias_kmh` cases, which go with the switch. They never go through `flight_control.lua` |
| `test_replay_one_law_tool.py`, `test_debug_api_lua.py` | 27, 15 | **Stay**; the `min_take_ias_kmh` key's test goes |

The rule for sorting a test, which the Implementer applies one test at a time and writes down as a table
(file, kept, moved, rewritten, deleted) for the Reviewer: a test that calls only code that stays is kept or
moved; a test of shared behaviour that could only be reached with a law flying is rewritten on the one law; a
test of today's law's own behaviour is deleted. A deleted test that guarded shared behaviour by accident is the
loss this stage can make without anyone seeing it.

**(2) The default flip and what is retired**

| Thing | After Stage 8 |
|---|---|
| The flag file `Scripts\aircraft_layer_one_law.flag` | Nothing reads it. The user deletes it; one left on disk does nothing |
| The choice at the take | None. Every take calls `flight_law_one.init_at_take`. At hover, at 50 km/h and at 250 km/h alike (until now a take under 100 km/h was today's law's unless the key was set) |
| No law to fly (the module did not load, or the profile has no `one_law` block) | The take is refused before any control is captured, through `check_unpark_preconditions`, which both the voice take and the unpark already call. The status carries `fc_refuse_cause` `"no_law"`. He says what he says today for a refused take; nothing new to hear (OL18). Until now this case fell back to today's law without a word |
| IAS not readable at the take | As today: the envelope check ahead of the take releases with `"nan"`. The one law never starts on a speed it cannot read |
| `law=` in the trace | **Kept**, `one` while he flies and `nil` otherwise. Logs from before the removal say `rules` or `one`, so the field is what tells an old log from a new one, and the cards and the flight tool already read it |
| `fc_law_kind` on the status line | **Removed**, with `law_kind` in `aircraft-layer/src/schema/flight_control.py` and in body-layer's `belief/flight_control.py`. Body-layer must not act on which law flies when there is one |
| "Unable to maintain hover. Speed six zero." | Unchanged for the pilot. In `belief/flight_authority.py` the one law's wording becomes the only wording; the older branch (the bare line, silent above the hover boundary) goes with the law that needed it |
| `min_take_ias_kmh` | Removed from the profile, the take, the debug keys (`ONE_LAW_KEYS`), the flight tool's `law` keys and the replay tool (which then replays from the first step that has the signals) |
| The `slow` switch (`one_law.slow`, `M.slow_on`, 9 uses) | Removed with it, the on form kept as the only form. Its off form bounds the speed goal at `min_take_ias_kmh`, which no longer exists, and would let a key make him fly a hover with no hover content. The writes with `slow` on are unchanged (the digest of (5) shows it) |
| The other stage switches (`speed_lift`, `climb_by_speed`, `ground_perf`, the ground and slip switches, `slip_rest_blend`) | Stay for now: **U117** |
| The rules-only trace fields (about 55: `phi_d`, `theta_d`, `u_c`, `vff_*`, `stick_lead`, `tf_mode`, `cal_*`, `ias` and the rest) | Removed from the line. The one law never fills them, so each row carries them as `nil`. The tools read by name, not by position (**read**: `debug_buffer.py`, `flight_test.py`, `replay_one_law.py`); the flight tool takes the speed from `m_ias` alone |
| Status fields nothing fills or reads (`fc_terrain_w_floor`, `fc_speed_giving`) | Removed |
| The debug API | `profile set` on a value that no longer exists is refused as an unknown key (a test says so). The 49 other `one_law__` keys stay |
| `body-layer/tools/flight_test.py` | There is no "old law" code path in the tool: card 12's part A was flown by leaving the flag file out. What changes: the `law` key above; the error text that names "the flag file" (it means the debug API's flag, and says so); the comments that cite `law_routine_sink_cap` for the sink guard. **The guard's numbers stay** (8 m/s at 80 km/h and up, down to 2 m/s at 0 km/h, plus 2 m/s): they are the tool's own now, taken from card 12 |
| Limits only today's law read (`max_accel_mps2`, `rotor_rpm_floor_pct`, `vrs_tight_ias_kmh`) | **U116** (`min_ias_kmh` is already gone, removed before BL-16; plan-aligner amendment 17, finding 2) |
| `EXPORT_SCRIPT_VERSION` | Bumped, so a card can tell the deployed file is the one without the second law |

**The rule count, redone.** The inventory counted 114 rules in today's law and about 160 values. **Counted**
today: 154 + 155 = 309 values with both laws on the branch; after the removal 67 + 153 = 220. So the number of
values is higher than when this began, by about 60. What the user asked for was not fewer numbers but no rules
acting on each other, so the count that answers OL22 is the inventory's: for each of its seven groups (section
2's table), how many of the 114 are still a rule after the deletion, which became a number in a table, and
which are gone. The Implementer fills that table from the code as it stands after the last commit and it goes
to the user with the card. A first reading from section 2: the 15 limits stay as numbers, the lifecycle rules
stay as shared code, and the 36 "should disappear" are the ones to check one by one.

No new constant and no new value parsed from outside the process is added by this stage, so there is no new
bound to source and no new non-finite case; `"no_law"` is a fixed string.

**(3) Design Overview (diagrams)**

**Diagram 23: before. Two laws behind a choice made at the take.**

```mermaid
flowchart TB
  subgraph WIN["Saved Games, outside what is deployed"]
    FLAG["Flag file<br/>aircraft_layer_one_law.flag"]
  end
  subgraph FC["flight_control.lua (6966 lines)"]
    LOOP["Frame loop<br/>take, hand-back, park, lease, link lost"]
    EST["Measured state and estimator<br/>speeds, rates, ball, lambda, rotor RPM"]
    GOALS["Goals<br/>heading, height, speed, break"]
    SEAM{"The choice, at each take<br/>flag present AND<br/>100 km/h or faster?"}
    OLD["Today's law<br/>30 functions, about 2950 lines<br/>114 rules"]
    OUT["Output stage<br/>pedal stop and write bias learnt,<br/>rate limit, the four controls written"]
    STAT["Status line and trace<br/>law = rules or one"]
  end
  subgraph ONE["flight_law_one.lua (2915 lines)"]
    NEW["The one law"]
  end
  subgraph PROF["flight_profile.lua"]
    P1["154 values, 86 of them<br/>today's law's alone"]
    P2["one_law block, 155 values"]
  end
  subgraph BODY["body-layer"]
    SAY["Voice lines<br/>two wordings by which law flies"]
  end
  FLAG --> SEAM
  LOOP --> SEAM
  SEAM -->|"no"| OLD
  SEAM -->|"yes"| NEW
  EST --> OLD
  EST --> NEW
  GOALS --> OLD
  GOALS --> NEW
  P1 --> OLD
  P1 --> NEW
  P2 --> NEW
  OLD --> OUT
  NEW --> OUT
  OUT --> STAT
  STAT --> SAY
```

**Diagram 24: after. One law, and the frame around it.**

```mermaid
flowchart TB
  subgraph FC["flight_control.lua (about 4000 lines): the frame"]
    LOOP["Frame loop<br/>take, hand-back, park, lease, link lost"]
    EST["Measured state and estimator<br/>speeds, rates, ball, lambda, rotor RPM"]
    GOALS["Goals<br/>heading, height, speed, break"]
    OUT["Output stage<br/>pedal stop and write bias learnt,<br/>rate limit, the four controls written"]
    STAT["Status line and trace<br/>law = one"]
  end
  subgraph ONE["flight_law_one.lua: the law"]
    NEW["The one law<br/>owns: the smooth changes, the wanted lift<br/>and turning, sharing when short,<br/>the limits as inputs, the solve"]
  end
  subgraph PROF["flight_profile.lua"]
    P1["67 values<br/>48 the law reads, 19 the frame alone"]
    P2["one_law block, 153 values"]
  end
  subgraph BODY["body-layer"]
    SAY["Voice lines<br/>one wording"]
  end
  LOOP -->|"every take"| NEW
  EST --> NEW
  GOALS --> NEW
  P1 --> NEW
  P1 --> LOOP
  P2 --> NEW
  NEW -->|"four wanted controls,<br/>hand-back reason,<br/>speed-up for control"| OUT
  NEW --> LOOP
  OUT --> STAT
  STAT --> SAY
```

Who owns what, after: the frame owns **when** he flies and **what was asked** (take, hand-back, goals, limits
from body-layer, what the cockpit and the ground relay say). The law owns **how** the four controls move. The
output stage owns **what is written** to the cockpit and what it learnt about the pedals. Body-layer owns the
words.

**Diagram 25: a take and a hand-back, after the seam goes.**

```mermaid
flowchart TB
  ASK["'Take controls' by voice<br/>or the AI wheel is unparked"]
  PRE{"Clear to take?<br/>in the air<br/>lease fresh (unpark)<br/>the law is loaded"}
  REF["Refused. Controls untouched.<br/>He says what he says today<br/>for a refused take"]
  CAP["Capture the four controls<br/>as they are in the seat he flies"]
  ENV{"Aircraft alive,<br/>speed and bank readable?"}
  INIT["The one law starts from what it has:<br/>height, speed and heading held<br/>(a bank of 5 deg or more is kept),<br/>or the goals carried from mode 2"]
  FIRST["First frame writes the captured<br/>controls back unchanged:<br/>nothing jumps"]
  FLY["Each law step:<br/>goals in, four controls out,<br/>written through the output stage"]
  HB{"Hand back?"}
  WHY["Why:<br/>the pilot asks or parks<br/>abnormal attitude, vortex ring, yaw rate<br/>link to body-layer lost for 5 s<br/>aircraft dead or a value unreadable"]
  OFF["Mode off. No control written after it.<br/>'You have controls!' when it was his own decision.<br/>SAU channels and pedal stops set for the pilot"]
  ASK --> PRE
  PRE -->|"no"| REF
  PRE -->|"yes"| CAP --> ENV
  ENV -->|"no"| OFF
  ENV -->|"yes"| INIT --> FIRST --> FLY --> HB
  HB -->|"no"| FLY
  HB -->|"yes"| WHY --> OFF
```

The only box that is new is the third line of "Clear to take?". Everything else on Diagram 25 is as flown on
cards 1 to 13; what left the picture is the question "which law?" between "Capture" and "starts".

**(4) Co-moving fields**

Step 6a's trigger does not fire: no phase or mode is added. One co-moving field is **removed**, and the
construction sites were found by `grep` (**read**):

| Field | Sites | After |
|---|---|---|
| `fc_law_kind` | Reset beside `fc_law = nil` at 5 sites (release by request, `release_take`, the two mode-change resets in `run_flight_control`, `on_stop`); set at the take | Gone at all of them. `fc_law == nil` alone means "no law flying" |
| Its 8 readers | the hand-back reason, the speed-up for control, the break's roll-out, the break ending by command, the IAS passed to `law_break_goal`, the take's debug line, the trace, the status | Each becomes unconditional (the one law's path is the only path). The trace prints `one` when `fc_law ~= nil` |

`fc_break_stamp_alt`, `fc_law_last_update_t`, `fc_law_deferred_last_frame` and the applied stamps keep every
reset they have. The Implementer checks each `fc_law = nil` site keeps its other four resets after the edit.

**(5) Build order and the bench gate**

Each commit leaves `fast-tests.sh aircraft-layer` green (and body-layer's for commit 7); `luac5.1 -p` on every
Lua file after each.

1. **The gate, first, with no product change.** A new test records the SHA-256 of every control written
   through the whole frame loop with the one law flying (the existing digest driver, the flag patch on): a
   take at 200 km/h with a height, a speed and a heading change; a break; a take at 0 km/h and a hover turn
   (with `min_take_ias_kmh` 0); a hand-back and a second take. **This digest must not change in any later
   commit.** Also recorded: the locals of the main chunk and of every function (`luac5.1 -p -l -l`).
2. **Move the tests of what stays** into `test_flight_control_goals.py`, seated on the one law's state. The
   old copies still pass beside them.
3. **The harness loads the one law** in `test_flight_control_lua.py` (and in the link-lost and roll-out
   files), still unarmed. No behaviour change.
4. **The flip.** Every take is the one law's; the flag read, `law_call`'s choice and the 100 km/h test go;
   the `"no_law"` refusal comes in. The seam file and the harness tests are rewritten in this commit. Today's
   law is still in the file, reachable only by its own tests. The gate's scenario drops its flag patch and
   its key; its digest does not move.
5. **`min_take_ias_kmh` and `slow`** leave the law, the profile, the debug keys, the replay tool and their
   tests.
6. **Today's law is deleted**: the 30 functions, their exports, the collective-step aid, the four test files.
7. **Status and words**: `fc_law_kind` leaves the status line, the schema, body-layer's state and
   `flight_authority.py`; the two unread status fields go. Both subprojects' checks run.
8. **The profile**: the 87 values go.
9. **The trace**: the rules-only fields leave the line; the label tests are rewritten for the line as it is.
10. **U116's limits**, if the answer is yes.
11. **Tools and documents**: `flight_test.py`; `aircraft-layer/CLAUDE.md` (the seam paragraph and every
    "today's law" beside a one-law value); the debug-flight skill if it names the flag; `EXPORT_SCRIPT_VERSION`;
    the rule count table; `[[BL-B154]]`, `[[BL-B151]]` (the new counts) and `[[BL-B150]]` on the roadmap.

**The bench gate before card 14:** the digest of commit 1 unchanged at the last commit; the one law's toy
suite (256 tests) green and untouched but for the `slow`-off cases; the Reviewer's reading of the sorted test
table; and the locals counted again. Locals now (**counted**): main chunk 182 of 200 (`[[BL-B151]]`'s entry
says 175; it is 8 short of its 190 trigger), `law_update` 147, `run_active_frame` 37 with 44 of 60 upvalues.
After (**reckoned**): the main chunk about 146, since 30 functions and 6 other locals leave it and none is
added; `law_update` gone; the largest function left in either file is the one law's at 62.

**(6) Card 14**

OL21 as the user narrowed it (2026-12-04): **three things must be kept**, take and hand-back in the current
style, terrain avoidance with radar altitude following, and the SAU; the rest of the table is a reference,
*"maybe new is better than old"*. Stage 8 changes no line of how the one law flies, and the digest shows that
on the bench. So the card flies what a bench cannot show and what no card has flown, and does not measure
again what cards 1 to 13 closed (**U115**).

Flown by the debug tool (`body-layer/tools/flight_test.py`), the user in the cockpit. Branch
`feature/bl-b154-one-law`, pushed. **No flag file.** Calm air. About 40 minutes in two missions. Guards, the
tool's own: nose 30°, bank 60°, the sink limit by speed, yaw 30 °/s for 1 s, pedal on its stop for 3 s,
control left under 0.4 ends the row and the card. Floor 300 m in mission 1; mission 2 is flown with
`--floor 0` and the user's hand near the controls. No seat change while he flies (`[[BL-B160]]`). At the end
of the card, and on a lost link after 5 s, he hands back and the recorder stops.

*Mission 1: over the sea, air start at 500 m and 200 km/h.*

| Row | What | Met when |
|---|---|---|
| 1 The flip | Take at 200 km/h, hold 30 s | the trace says `law=one` with no flag file; nothing jumps; height, speed and heading inside 10 %, 10 % and 2° |
| 2 Take in a bank | The user holds 20° of bank, take; hand back; the user holds 3°, take | the 20° bank is kept and he keeps turning; the 3° bank is levelled (card 5) |
| 3 Hand-back and SAU | Hand back; read the SAU channels and the pedal-stops switch 5 s after a take and 5 s after a hand-back (from the trace if it is there, else the user looks) | channels off and stops off while he flies, on after the hand-back; no control written after "you have controls" |
| 4 Slow takes | "Speed 50", hand back, take at 50 km/h; "speed 0", hold 60 s; hand back in the hover, take at 0 km/h | `law=one` at both takes; nothing jumps; in the hover ground speed within 0.5 m/s of 0, bank within 1°, heading within 2°, height within 10 % (card 12 part A's hover: about 0 m/s, 0.1°, 503 to 507 m at a 500 m goal) |
| 5 One of each | Height 500 to 600 m; speed to 200 km/h; heading 90° right; break left | each as its own card found it; a check that nothing was lost, not a measurement |
| 6 Mode 2 to mode 1 in a turn (the user's hands) | The user turns with the AI wheel and unparks in the turn | he keeps turning to the heading the wheel had, without levelling first. Passed on today's law's flight 24 after a fix; no re-flight on record |

*Mission 2: card 8's air start off Polis, the legs of card 8.*

| Row | What | Met when |
|---|---|---|
| 7 Floor and radar height | "Altitude 50" at 200 km/h over the bay for 2 minutes, then across the coast | settles at 50 m; never under 45 m |
| 8 Ground ahead | "Altitude 100" at 150 km/h on heading 111 into the foothills | he climbs before the rise; no more than a brief dip under 90 m; never under 50 m |
| 9 Late ridge | "Altitude 50" at 200 km/h along the hills | never under 45 m; the collective at its paces |
| 10 Landing and take-off by commands (last; U115) | In the hover over flat ground, the user's hand on the controls | a reading, not a go: *"not asked for"* in the table, never flown on the one law |

**Not flown again, each closed on the one law:** turns of 30° and 90° and the holds (cards 1, 2, 5 to 7);
speed 150 to 250 km/h and back (cards 2, 6, 7); climbs, descents, level-offs and the reversal in a climb
(cards 2 to 4); 250 to 280 km/h and the take at 290 km/h (card 11); hover turns, hover climb and sink, out
and in (card 12, B2 to B7); every break, the low ones among them (card 13). **Not flown at all, on the user's
word:** heading in a crosswind (weather is ignored; Stage 0's wind leg was never flown) and the seat change
(2026-12-06).

**Go:** rows 1 to 4 and 7 to 9 met, row 5 no worse than its cards, row 6 keeps the turn. **No-go:** a jump at
a take, a take refused in the air, `law=` anything but `one`, or the floor broken by more than 10 %.

**(7) Second-order effects**

- **`[[BL-B151]]`** (group the module state before 190 locals): the main chunk falls from 182 to about 146
  of 200. The item's trigger is far away again; it can be closed or left parked with the new count, the
  user's or the main loop's call at the merge.
- **`[[BL-B150]]` and `[[BL-B146]]`**: closed by card 13; the simple break's tests and the strict xfail at
  60 m leave with this stage, and the roadmap entries say so.
- **`[[BL-B144]]`** (hover commands) is unblocked at the merge. A spot hold, "move" and "move up" become goal
  rows of the one law's generator; there is no second law to teach them to.
- **Open items that name today's law's code** are read again at the merge, not silently left:
  `[[AC-B17]]` (`law_update` copying its state each frame: its subject is deleted; does the one law's
  `update` do the same?), `[[AC-B24]]` (`law_clamp` passing NaN: `law_clamp` stays as shared code, its
  `u_c_rate` case goes), `[[BL-B149]]` (a 6 m step in the ground holding the descent bound: that was
  `law_terrain_w_floor`; is it a fault of the one law's ground line?), `[[BL-B152]]` (implausible values:
  the take-time reads it names are shared and stay).
- **`plans/flight-lift-vector/plan.md`** (process step 10, when this merges): its open **U60** (the
  "Stage 2 (a)" amendment, not built), its "Stage 2 seam (SAU), not built" and its simple-break section
  (U62's "goals stand") all assume today's law. Each gets a `Decision REVISED` pointer to this plan (U60 and
  the simple break: overtaken by the removal; the SAU: Stage 6a here), the original left in place.
- **Documents:** `aircraft-layer/CLAUDE.md` is the one that describes the seam, the flag and
  `min_take_ias_kmh` (its lines 45 to 50 and 154 to 185). `aircraft-layer/WORKFLOW.md` does not name the
  one-law flag (**read**); nothing to change there. The cards in `docs/acceptance/` are records and stay as
  written. Agent memory that names `min_take_ias_kmh` or the seam is corrected by whoever owns it.
- **A second helicopter** is now what section 5 promised: a profile block and the cells of the matrix, with
  no second rule stack to port.
- **The knowledge graph** indexes `law_update` and its helpers as live code; `/graph-refresh` after the merge.

**(8) Risks and unknowns**

- **A deleted test that guarded shared code.** The sorted table of (1) and the Reviewer's reading of it are
  the guard; the digest does not see it.
- **A profile value deleted that something still reads** fails as a `nil` in arithmetic at the first frame
  that reads it, which the frame-loop tests reach for the paths they fly. The one law's `valid()` reads would
  turn a missing value into "no input" quietly, so commit 8 is checked by the digest **and** by a test that
  every value the one law reads from the profile's top level is a number.
- **Nothing to fall back to in the air.** Until now a fault in choosing the one law left today's law flying.
  After, the take is refused. That is the point of OL22, and it is said here so it is chosen and not found.
- **The harness tests re-seated on the one law fly it in a mock with no aircraft.** They prove the frame,
  not the flying; the flying's proof stays the toy suite and the cards.
- **`[[BL-B160]]`** (the seat change while he flies) is open and is not this stage's; the card avoids it.
- **Row 6 has no reference trace** on either law; it is read against the user's own description of flight 24.
- **Version skew for one deploy:** body-layer without `law_kind` talking to an older `Export.lua` uses the
  one law's wording for a speed-up; an older body-layer with the new `Export.lua` says the bare "Unable to
  maintain hover." Both sides deploy together for card 14.
- **Not in this stage:** the stage switches inside the one law (U117), renaming `flight_law_one`, grouping
  the module state (`[[BL-B151]]`).

**(9) Decisions for the user (amendment 17)**

Already decided and not asked again: the old law goes when the new one is accepted (OL22); the three things
that must be kept (2026-12-04); weather ignored; no seat change on the card; Performance, Security and DoD
once, then the merge.

- **U115: Is card 14 the short card of 1.28 (6)?** recommend: yes; why: the removal changes no line of how
  he flies and the bench shows that bit for bit, so the flight is for the take with no flag file, the three
  things you said must be kept, and the two rows no card has flown on this law (the unpark in a turn; landing
  and take-off by commands, as a reading with your hand on the controls). The other way: every row of the
  table again, about three flights, measuring what cards 1 to 13 already closed. Say also if row 10 should be
  left out.
- **U116: Three tuning values in body-layer stop doing anything when today's law goes: the 1.4 m/s²
  acceleration limit (`MAX_ACCEL_MPS2`), the 85 % rotor RPM floor (`ROTOR_RPM_FLOOR_PCT`) and the 25 km/h
  tight vortex-ring speed (`VRS_TIGHT_IAS_KMH`). Remove them?** recommend: yes, in this stage; why: a value in
  `defaults.toml` that changes nothing misleads whoever tunes it. What it costs you: if your own tuning file
  sets one of them, body-layer will refuse to start until the line is removed. The other way: leave them and
  mark each "not read by the flight law".
- **U117: The one law has switches that turn a stage's content off again (the best-climb speed lift, the
  climb by speed, the ground's performance end, the ground line, the sideslip terms). They were for flying a
  stage with and without it. Keep them?** recommend: keep them in this stage and file one backlog item to take
  them out; why: each removal edits the law you have just flown and closed, on the last commit before the
  merge, for no change you would see. `slow` is the exception and goes now, because its off form cannot exist
  without the 100 km/h seam. The other way: all out now, with a longer card.
- **U118: Are Diagrams 23 to 25 the design?** recommend: yes, or mark what is wrong on them.

**Amendment 17 answered 2026-12-15 (user, verbatim):** *"U115 - skip completely. I will fly test and come back
with observations. / U116 - yes, remove / U117 - agreed / U118 - approved / go ahead"*. So: **no card 14**; the
user flies the merged law himself and brings observations back as flight feedback (captured, then explored).
U116 as recommended (the three body-layer values go in this stage). U117 as recommended (the stage switches stay;
`slow` goes; filed as `[[BL-B162]]`). U118: Diagrams 23 to 25 are the design. Section 1.28 (6) (card 14) is
superseded by U115 and is not flown.

### 2. What is not a rule any more

By the inventory's section 5 groups (114 rules; the break's own rules already left with the simple break).

| Group | Where it went |
|---|---|
| **Limits the law is given** (V24, V8, V43, V44, V45, P16, H17, V33, V16, V26, O1, Y8, Y9, Y11, Y13, 280) | Stay, as numbers in one limits table, each a bound on the generator, a ceiling on the collective, or a bound on a control. Y13's flags go: pedal margin becomes `left_yaw`. Y11 (hover pedal band) is re-examined in Stage 7 |
| **Lifecycle** (H4 to H7, O2 to O12, V17, V20, Y12) | Shared code, unchanged, except V17, V20, Y12, O11, which served rules that are gone |
| **Inputs to the required change** (V1, V2, V7, V9, V11, V12, V23, V5, V6, V10) | Section 3. V3 already gone |
| **The generator's parameters** (H1, H2, H3, H9, H10, H11, P2, P10, P11, P12, V31, H13, Y1, Y4) | The rows of `(v_max, a_max, j_max)` per goal and pace, and the low-speed schedule. P12, H13, Y1, Y4 are what "speed" and "heading" *mean* near hover and stay as the `λ` blend (Stage 7) |
| **Priority at a stop** (H15, H12, P3 to P8, V18, V19, V27, V48, V39, H16) | 1.4 (short of lift) and 1.8 (short of control). The four meanings of "out of power" become one: `n* > n_av`. P5 and P6 ("no height: speed up") are a slow-flight *strategy* and are listed under special cases |
| **Absorbed by the matrix** (Y6, P19, V47, P22, Y10, Y3) | The collective's expectation (1.7a) and the stick-to-lift cell. V47 (the raise lag) is not needed: nothing has to wait so that another control can lead. **Amendment 1:** the stick's expected movement is timed to the nose's own 0.3 to 0.5 s delay (`tau_c`); that is the expectation arriving on time, not the collective waiting |
| **Should disappear** (class e, and V34, P14, Y5, Y7, V42, P20) | Below |

**The 25 class (e) patches, one by one**

| ID | Rule | New law | Why |
|---|---|---|---|
| H8 | Turn mode near hover | gone | the heading rate bound by speed is a row of the generator |
| H14 | Tilt floor 0.7 g | **kept, one line** | a divisor needs a floor; it is a sane-values bound, in 1.5 |
| H18 | Bank trim hold | gone | no bank trim exists |
| H19 | Roll stick anti-windup | gone | the control position is measured |
| P1 | Speed braking ceiling | gone | the square-root profile |
| P9 | Break shortfall scale | already gone | simple break |
| P13 | Nose trim hold | gone | no nose trim exists |
| P15 | Speed integral freezes | gone | no speed integral exists |
| P17 | Pitch stick anti-windup | gone | measured position |
| P18 | Trim error clamp | gone | no trim |
| P21 | Counter bounds | gone | the per-step movement bound covers every control |
| V13 | Floor dip 5 % | **kept, a number** | the tolerance of the floor line, part of the user's 10 % rule |
| V14 | Protection only raises | gone | `max(routine, needed)` |
| V15 | Terrain trigger | gone | no trigger: the needed climb is computed every step and is continuous. To be shown by replay (it had 52 edges once) |
| V21 | Vertical braking ceiling | gone | the square-root profile |
| V22 | Band hands back real acceleration | gone | the generator's own `a_ref` is what was asked |
| V25 | Sink wall | gone | sink beyond the reference is unwanted movement, corrected at full strength |
| V28 | Governor in a break | already gone | simple break |
| V29 | Governor, low side | **kept as the lead bound** | one property, all three goals, both directions |
| V30 | Height reference follows | **kept as the lead bound** | the same property |
| V35 | Feed-forward gate | gone | no separate feed-forward to gate |
| V36 | Its re-base | gone | |
| V40 | Hold lowering bound | already gone | simple break |
| V46 | Collective anti-windup | gone | measured position |
| Y2 | Ball by load | **kept, in the estimator** | below 0.5 g the ball reads nothing; that is a fact about the instrument |

Twenty gone (four already), five survive as four things: a divisor floor, a tolerance number, the lead bound, an
instrument validity weight. V34, P14, Y5, V42 and P20 go for the reasons in 1.3, 1.7 and 1.8. **Amendment 1a: Y7 (slowing to pedal) is kept as an expectation, 1.7a.** *Superseded:* Y7 (slowing to pedal)
is covered by the ball movement and is to be *shown* in Stage 2, not assumed. **Each "gone" needs a test that
says so** (section 6).

**Still a special case, honestly**

| Special case | How it enters |
|---|---|
| Terrain: floor, ground ahead, radar altitude following | Three inputs (section 3). The hold-or-follow mode (V5, five ways out and one in) stays a small state machine inside the terrain helper; it changes a goal, never a control. **Amendment 9:** the two states live in `flight_law_one.lua` (1.19 D9-3), not in today's helper; still a goal and never a control |
| Engine spool, rotor RPM, blade stall | Three of the four terms of the collective ceiling |
| Take | The references start at the measured value, rate and acceleration; the controls start where they are; a take in over 5° of bank keeps it (H5), an inherited rate is not cut (H4) |
| Park, unpark, hand-back, SAU | Shared code, unchanged |
| Stops | The pedal's learnt stops and the written-against-shown offset, in the output stage |
| What speed and heading mean near hover | The `λ` blend: IAS or ground speed, bank or pedal for heading, drift hold |
| "No height: speed up" (P5, P6) | A change of the speed goal when `left_yaw` is out and there is no height. Stage 7, re-explored then |
| Turn mode and "level off" (H7) | A goal with a rate and no end value |
| Vortex ring | A table of sink bound by speed |
| The 280 cap | A bound on the speed goal wherever it comes from, a take at 290 included |
| Bad values | The existing hold and hand-back |

### 3. Protections as input

| Protection | What it hands the law | Why it does not kick |
|---|---|---|
| Floor (V1, V2, V12) | `a_need = w² / (2 * height left above the floor line)` when sinking, bounded by `protective_accel_cap_mps2` (5, **existing**) | Computed every step from the same formula, so it grows from zero as the floor nears; it enters as `max(a_u*, a_need)`, a meeting of two continuous values |
| Ground ahead (V11) | the climb rate that clears each point ahead, as an upward acceleration toward it, same bounds; relief under 10 % ignored (**existing**) | Same, and the look-ahead sees a hill seconds early, so the demand ramps |
| *Amendment 9 (1.19), for the row above and the row below* | **Ground ahead:** `need_ahead`, the upward acceleration that puts him on the floor line (the floor less 10 %) over each point when he gets there; zero until real; no trigger (D9-5). It also bounds the speed goal flown (D9-6). **Radar altitude following:** the goal is the ground line plus the set height, with the line's rate read 1 s ahead, the plan flown in sea-level height; hold and follow differ only in the goal (D9-2 to D9-4) | A need that is zero or real; a goal the S-curve follows; a bound on a goal, like 280 km/h |
| Radar altitude following (V5, V9, V23) | the height goal (frozen ground height inside 10 %, following outside) and its rise rate `goal_rate` | It only changes the goal the height S-curve is already following |
| Vortex ring (V24, V8) | sink bound by IAS: 2 m/s near 0, 4 at 50, 8 at 80 (**existing**) | A bound on `v_max`, approached at the generator's acceleration and jerk |
| Abnormal attitude or vortex ring (amendment 2c) | nose beyond ±30°, bank beyond 60°, or under 40 km/h sinking faster than 6 m/s (U71, first cuts). **Amendment 3 (U73, first cut): or a yaw rate beyond 40 °/s, either way, for 2.0 s without a break** (1.13: why, the replay, the non-finite case) | **Not an input to the law: the one place the new law stops.** It hands back at once and says "You have controls!" (the existing urgent line). No recovery is attempted (*"Recovery from abnormal situations is out of scope"*) |
| Rotor RPM (V43) | **amendment 2a:** `line_rpm`: `clamp( k_rpm * (rpm_ahead − rpm_zero), −0.4, +0.4 )` per second with `k_rpm` 0.4 /s per % and `rpm_zero` 88 %, and its raise side divided by the engine factor (1 at 86 % engine RPM and above, to 2 at 83.5 % and below, amendment 2b; was 4 at 78.5 %; 1.12). No line on the high side. *Superseded 2026-12-04 (amendment 2a), the amendment 2 text that follows (0.2 /s, 0.2 /s per %, and `line_rpm_high`):* **amendment 2:** `line_rpm_low = clamp( k_rpm * (rpm_ahead − rpm_zero), −0.2, +0.2 )` per second, `rpm_ahead` the RPM 1 s ahead, `k_rpm` 0.2 /s per %, `rpm_zero` 88 % (1.11); and on the lowering `line_rpm_high` against 101 %. *Superseded 2026-12-04 (amendment 2), the level-only line that follows:* **amendment 1a:** collective ceiling rate `clamp( k_rpm * (rpm − rpm_zero), −0.3, +0.8 )` per second, `rpm_zero` 88 % and the −0.3 /s both **existing**, `k_rpm` 0.8 /s per % (**first cut, replayed**): free at 89 % and above, slower in proportion down to no rise at 88 %, coming down in proportion below it, at the existing 0.3 /s from 87.6 %. *Superseded 2026-12-04: "moves down at 0.3 /s under 88 %"* | A ceiling moves in proportion to the margin; lift available shrinks; 1.4 shares it out smoothly |
| Engines spooling (V45) | **amendment 2a: withdrawn as a separate line in the new law** (U70: *"no special rule, let the rotor RPM law handle"*). Engine RPM enters the rotor RPM line as the engine factor (row above, 1.12). Today's law keeps its rule. *Superseded 2026-12-04 (amendment 2a), what follows:* **amendment 2:** unchanged, and no longer able to bind: its lowest value, 0.2 /s, is the collective's normal pace (U70). collective ceiling may rise at most 0.2 /s at 74 % to free at 93 % (**existing**) | Same |
| Blade stall (V44) | **amendment 2a:** the same line bounded to −0.4 to +0.4 /s with `k_stall` 0.02 /s per km/h: the same three points, full pace at 295 km/h and below, no rise at 315 km/h, the full 0.4 /s down from 335 km/h, the limit speed. *Superseded 2026-12-04 (amendment 2a): amendment 2's −0.2 to +0.2 /s and 0.01 /s per km/h, which follow.* **amendment 2:** the same line bounded to −0.2 to +0.2 /s with `k_stall` 0.01 /s per km/h: normal pace at 295 km/h and below (as before), no rise at 315 km/h, coming down in proportion above, at the full 0.2 /s from 335 km/h, the limit speed. *Superseded 2026-12-04 (amendment 2), the bounds and slope that follow:* **amendment 1a:** collective ceiling rate `clamp( k_stall * (V_stall_line − IAS), −0.3, +0.8 )` per second, `V_stall_line` 315 km/h (**existing**: 335 less the 20 km/h margin), `k_stall` 0.04 /s per km/h (**first cut, not replayable**: no sortie has passed 257 km/h): free at 295 and below, no rise at 315, coming down in proportion above it. *Superseded 2026-12-04: "no rise of the ceiling within 20 km/h of the limit speed"* | Same. It lies above the 280 cap, so it acts only in an excursion |
| Nose and bank limits (P16, H17) | **amendment 2:** nose −20° to +20°; wanted nose rate at most 6 °/s (U68, accepted 2026-12-04) changing by at most 8 °/s²; wanted bank rate at most 20 °/s changing by at most 25 °/s² (1.6, 1.11). bounds on `theta*`, `phi*`; rate bounds of U64 | The targets stop moving before the limit; `K_att` approaches it without overshoot by construction |
| 280 | bound on the speed goal | A goal changes; the S-curve does the rest. **Amendment 13 (1.23):** built in `step_references` for every source; the take stores the bounded goal (D13-1) |
| Control left | **amendment 2a:** bounded to −0.4 to +0.4 /s, `k_left` 2.0 /s (1.8, 1.12). *Superseded 2026-12-04 (amendment 2a): amendment 2's −0.2 to +0.2 /s and 1.0 /s.* **amendment 2:** bounded to −0.2 to +0.2 /s, `k_left` 1.0 /s (1.8). collective ceiling rate, pace and row weights, all continuous in the one quantity (1.8, amendment 1) | A ceiling that moves in proportion; no threshold to cross |

**The collective ceiling is one thing (amendment 1a, 2026-12-04).** Each step the ceiling's rate is the smallest of
four lines of the same form, each a rate in proportion to a margin: control left (1.8), rotor RPM, blade stall, and
the engines' spool ramp (0.2 /s at 74 % to free at 93 %, **existing**, unchanged). No line has a threshold; where two
cross, the smaller takes over without a step in the ceiling itself. The trace names which line is the smallest.
**Amendment 2, 2026-12-04:** every line is bounded to the collective's pace, −0.2 to +0.2 /s; the rotor RPM line
reads 1 s ahead; a fifth line, the rotor RPM's high side, bounds the lowering in the same form (1.11). The
figures in the three bullets below are for the amendment 1a slopes and stay as the record; the amendment 2 replay
is in section 6.
**Amendment 2a, 2026-12-04:** the lines are three: control left, rotor RPM (with the engine factor on its raise
side) and blade stall, each bounded to −0.4 to +0.4 /s. The high-side line and the engines' spool line are withdrawn
(1.12). *Superseded 2026-12-04 (amendment 2a): "four lines", "a fifth line, the rotor RPM's high side", and the
bound −0.2 to +0.2 /s.* The amendment 2a replay is in section 6.

- **Rotor RPM in the logs** (percent = argument 42 times 110, calibrated against the gauge on 2026-11-25:
  `aircraft-layer/research/2026-11-27-mi24p-rotor-engine-limits.md`; wording corrected by amendment 2). The flown collective
  rose faster than the smooth line allows for 0.04 % of s11, 0.07 % of s12b, 0.11 % of s14c (one moment, RPM 88.9 %),
  and 0.00 % of s12a, s12c, s14a, s14b and s15a. Today's threshold rule was itself active for 0.37 % of s11, 1.80 % of
  s12b, 0.18 % of s12c and 1.91 % of s15a. So the smooth line asks for no more than what was flown and passed, except
  a tenth of a second in s14c. With a gentler slope (0.3 or 0.4 per %) it would bind 0.2 to 0.9 % of s11 and s12b: not taken.
- **Sortie 15 is untouched by it.** In the upset (176 to 184 s) the rotor never went under 91.9 %, so neither the old
  rule nor the line acts there. What shaped that raise was the engines' spool ramp, and that stays exactly as it is.
  *(Superseded 2026-12-04 (amendment 2a): the spool ramp is not carried into the new law. In the upset the engines
  were at 91.8 to 97.3 % (**measured**), so the engine factor is 1 there and does not act either.)*
- **Blade stall cannot be sized from the logs.** Only the hand-flown "300" flights passed 295 km/h (2.5 to 4.5 % of
  three of them; one passed 315 for 1.5 %), and Petrovich's own sorties stopped at 257. First cut 0.04 /s per km/h,
  range 0.02 to 0.08. The lowering above the line is new (today's rule only stops a rise) and is bounded to the same
  0.3 /s as the RPM line; lowering the collective is what relieves a retreating blade, and at the 280 cap the line is
  35 km/h away.

Every protective demand passes through the same solve, with the balancing stick and pedal, under the same control
bounds. It is exempt from pace and from nothing else.

**Sortie 15 in the new form.** With the simple break the entry-minus-100 m line and the lowered collective no longer
exist, so the same event would be: a 40° break at 245 km/h, lift short. Step by step: `n*` at 40° of bank and level
is 1.31 g; at 245 km/h that is within the collective. If it were not, the bank eases first (slack 1), the speed lends
up to 10 %. Suppose a needed climb of 5.3 m/s² arrives as it did at 178.0 s: `n* = (9.81 + 5.3) / cos 40° / 9.81 =
2.0 g`. Not available (about 1.5 to 1.6 at that collective and ceiling), so the bank eases toward level, where 1.54 g
is needed. The collective rises at the engine ceiling's rate, at most 0.8 /s. With each 0.027 of collective per step
go 0.008 forward stick and 0.006 right pedal. The measured nose acceleration (it was +10 °/s² at 178.5 s) is answered
in the next step with 0.15 more forward stick: need was +0.05 to −0.04 at that time against the +0.2 flown. The nose
stays near its target, the angle of attack does not build, and control left stays above 0.8. **Amendment 1:** the
forward stick that goes with the collective is sized by the state: the aircraft was sinking with the angle of
attack near −4°, so about 0.7 of the level-flight amount (0.2 per 1.0, 0.006 per step) goes in, and the measured
nose supplies the rest. At a load of 1.3 to 1.6 g the stick cell is 68 to 77, not 65, so each correction is that
much smaller. Had control left fallen under 0.7 the raise would have slowed in proportion; under 0.4 the
collective would come down, in proportion. *(Superseded 2026-12-04: "Had it fallen under 0.5 the raise would hold;
under 0.3 it would come down.")* The one-way window, the engine schedule deciding the size of a
raise by accident, and the bank returning after protection are all absent: nothing holds the collective, and the
bank returns only as lift becomes available.

**Amendment 2, 2026-12-04, the same event at the gradual pace.** The collective rises at 0.2 /s, not 0.8 /s: 0.0067
per step, with 0.002 of forward stick and 0.0015 of right pedal going with it (superseded: "0.027 of collective per
step", "0.008 forward stick and 0.006 right pedal"). A correction of 0.15 of stick takes three steps (0.1 s) at the
stick's 1.5 /s (superseded: "in the next step"). Control left bounds would read: slowed in proportion under 0.6 left,
no rise at 0.4, coming down below, at 0.2 /s (superseded: "under 0.7", and the 0.8 /s). **Replayed, open loop**
(the aircraft would not have flown the same path): with the pace alone the collective stands at 0.43 at 178.43 s
where 0.55 was flown, 0.57 at 179.12 s (0.84 flown), 0.62 at 179.57 s (0.94 flown). The control-left line then
lowers it to 0.46 by 180.50 s, where the amendment 1 form (0.8 /s) had 0.35 and the flight 0.96. So most of what
kept the collective down in that second is the gradual raise, and the slower lowering costs 0.11 of collective at
180.50 s. With a lowering at 0.4 /s (the exception the user did not take) it would be 0.41.

**Amendment 2a, 2026-12-04, the same event at 0.4 /s.** The collective rises at 0.4 /s at most: 0.0133 per step, with
0.004 of forward stick and 0.003 of right pedal going with it (superseded: 0.0067, 0.002 and 0.0015). The control-left
points are unchanged (slowed under 0.6 left, no rise at 0.4, the full pace down at 0.2); the pace down is 0.4 /s.
**Replayed, open loop:** the flown raise was itself about 0.4 /s, so the pace alone leaves the collective at 0.51 at
178.43 s (0.57 flown), 0.79 at 179.12 s (0.85 flown) and 0.95 at 179.58 s (0.95 flown). The control-left line slows
the raise from 179.31 s and lowers from 179.57 s: 0.89 at 179.58 s, 0.76 at 180.00 s, 0.56 at 180.50 s, 0.36 at
181.00 s, where the flight held 0.96. *Superseded 2026-12-04 (amendment 2a): "most of what kept the collective down
in that second is the gradual raise".* At this pace the event is prevented, if it is, by the stick that goes with the
raise and answers the nose (the paragraph above), and the line is the backstop behind it.

### 4. Stop handling and priority, on paper

In order of action within each case. "With it" means in the same solved step.

| Case | Collective | Stick | Roll stick | Pedals | What gives |
|---|---|---|---|---|---|
| **Raise at 250 for a needed climb** | 1. up at the ceiling's rate (engines, at most 0.8 /s) | 1. forward 0.29 per 1.0 from level, more out of a climb, less while sinking (1.7a), with it. 2. more or less each step from the measured nose acceleration | holds bank; cancels the roll the stick brings (−20 per 1.0) | 1. right 0.23 per 1.0, with it. 2. ball | nothing, unless lift is short: then bank, then up to 10 % of speed |
| **Hill ahead at 250, forward stick already near its stop** | 1. rises only as fast as control left allows: full rate at 0.7 left, none at 0.4. 2. comes down below that, in proportion (amendment 1; superseded: "may not rise under 0.5, comes down under 0.3") | 1. holds the nose with what is left | bank eases to level (lift short and ground: slack 1) | follows the collective | the climb itself waits: controllable comes before ground. Speed lends: the nose target comes up within the nose limit, which also takes load off the forward stick. The hill is met as early as the look-ahead allows, so this state should not arise from the law's own doing |
| **Turn, climb and acceleration at the rotor RPM limit** | at the ceiling; the ceiling's rate follows the RPM margin: free at 89 %, none at 88 %, down in proportion below (amendment 1a; superseded: "moves down 0.3 /s if RPM falls under 88 %") | nose target from `a_f*` after sharing | bank from `a_r*` after sharing | balance and ball | all three changes slow together (slack 1 each); a held value among them lends up to 10 %; they resume as the ceiling rises. *"All at once. Full collective as near as rotor RPM limit allows"* |
| **Lowering from a climb** (amendment 1) | 1. down, at most 0.8 /s from 150 km/h | 1. aft 0.10 to 0.13 per 1.0, with it (the nose dips a little: 21 of 23 logged). 2. corrected from the measured nose | holds | 1. left 0.23 per 1.0, with it | nothing |
| **Lowering from level at 250** (amendment 1) | same | 1. almost none with it (0.03 to 0.09 aft per 1.0, less the larger the lowering). 2. forward as the angle of attack rises with the sink, and from the measured nose (it comes up, peak +7 °/s² hands-off) | holds | same | nothing. The nose-up of a large lowering is not anticipated, only followed; shown in Stage 2, measured in Stage 0 |
| *Superseded 2026-12-04: both lowering rows read "no lead; follows the measured nose" for the stick* | | | | | |
| **Left yaw at hover** (Stage 7) | 1. rises only as fast as the right pedal left allows. 2. comes down, in proportion, below 0.4 left (amendment 1) | holds, stable | holds, stable | 1. right, toward the learnt stop | the climb. With no height to give: the speed goal is raised (P5, P6, kept as a strategy) |
| **Raise out of a descent, engines spooled down** (amendment 2a) | 1. rises at the pace divided by the engine factor: 0.2 /s at 83.5 % engine RPM and below, rising to 0.4 /s at 86 % (amendment 2b; was 0.1 /s at 78.5 % and below). 2. frees as the engines come up (about 1.3 s from 78.5 % to 86 %, measured spool). 3. slows again if the rotor RPM 1 s ahead nears 88 % | forward with the collective, by what is expected (1.7a); nose target from `a_f*` after sharing: it comes up while lift is short | holds, or eases if lift is short | right with the collective | lift counted as available shrinks by the factor, so a held speed lends up to 10 % and changes in progress slow together; with ground the reason, height keeps its demand. All of it returns as the engines come up |
| *Withdrawn 2026-12-04 (amendment 2a), the row below: no high-side line* | | | | | |
| **Slowing down with the collective low, rotor RPM heading for 101 %** (amendment 2) | 1. lowers at 0.2 /s while the RPM 1 s ahead is at 100 % or less. 2. lowers more slowly, in proportion, to no lowering at 101 %. 3. comes up above that | nose target from `a_f*` after sharing: the nose comes up less | holds | follows the collective | the deceleration eases (slack 1), a held height lends up to 10 %; both return as the RPM comes back |
| **Vortex ring approach** (slow, sinking) | holds the sink at the bound (2 to 4 m/s) | accelerates if the speed goal says so | holds | balance | the descent rate: the bound is on the reference, so he never asks for the sink that leads there. Recovery is out of scope |

**Amendment 2, 2026-12-04, for the rows above.** Wherever a row says the collective moves "at most 0.8 /s" or "at
the ceiling's rate (engines, at most 0.8 /s)", read **0.2 /s, up or down**. "Full rate at 0.7 left, none at 0.4"
reads **normal pace at 0.6 left, none at 0.4, the full 0.2 /s down at 0.2**. "Free at 89 %, none at 88 %" now refers
to the rotor RPM 1 s ahead. Stick and pedal corrections move at most 1.5 /s and 0.8 /s.

**Amendment 2a, 2026-12-04, for the rows above.** Read **0.4 /s, up or down** for the collective wherever amendment 2
says 0.2 /s: the full pace at 0.6 left, none at 0.4, the full 0.4 /s down at 0.2. "At the ceiling's rate (engines)"
reads: at the pace, divided by the engine factor when the engines are under 86 %.

### 5. How it lives beside today's law

- **A second law in its own file**, `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`, exposing the same three
  functions as today's (`init_at_take`, `update`, `outputs`) over its own state table. Its own 200-local budget; each
  of its functions planned under 120 locals and 40 upvalues, so `[[BL-B151]]` is not made worse. `flight_control.lua`'s
  main chunk grows by at most 3 locals (175 → 178, under the 190 trigger): the module reference, the armed flag, the
  kind chosen at the take.
- **Selected before the flight by a flag file**, `Scripts\aircraft_layer_one_law.flag` in Saved Games, read once at
  load, the existing mechanism of the flight trace flag. It is persistent (not spent on reading): present means the
  new law for every take of that session. Chosen over a profile field because the user's deploy script copies
  `Petrobrain/` whole, so a profile edit would be overwritten or, worse, shipped; the flag file is outside what is
  deployed. **No flag, no new law**: the default path does not call into the new file at all.
- **Chosen at the take, never swapped in the air.** The kind is fixed for the whole take. Until Stage 7 a take below
  100 km/h IAS uses today's law even with the flag (U66). The status line and the trace carry `law=rules|one`.
- *Decision REVISED 2026-12-06 (amendment 9, 1.19 (4)): of the terrain items in the next bullet, the relay, its
  projection and its numbers are shared; the three helpers `law_terrain_w_floor`, `law_terrain_rise_rate` and
  `law_terrain_follow` are not called by the one law, which has its own ground line. The bullet stays as written.*
- **Shared, by reference, not copied:** the estimator (extended, below), `read_measured`, goals (`law_apply_goal`,
  `law_break_goal`, the desired stamps), `fc_limits`, the terrain relay and its helpers (`law_terrain_w_floor`,
  `law_terrain_rise_rate`, `law_terrain_follow`), take, release, park and SAU handling, and the output stage
  (`command_for`, the two learners, `write_outputs`). Helpers reach the new file through one table the way modules
  already reach each other under AC-B12; the goal fields keep their names so `law_apply_goal` works on either state.
- **The estimator gains signals; it loses none.** Angular acceleration, lift-row acceleration and the filtered
  control positions are added and are ignored by today's law. Proven by the existing bit-for-bit digest of today's
  law with the flag absent.
- **What `main` flies:** today's law, until Stage 8. Each stage merges at DoD as usual, flag-gated, so an unflown
  stage cannot be flown by accident.
- **Behaviour as actions and params.** Actions: `advance_reference`, `wanted_acceleration`, `share_lift`,
  `direction`, `wanted_turning`, `expected_movement` (amendment 1), `solve`. Each does one thing with explicit parameters. State params are named
  read-only queries: `load`, `angle_of_attack` (amendment 1), `control_left`, `lift_available`, `collective_ceiling` (with its reason, for the trace),
  `following`. The "when" is two tables kept together: slack (1.4) and the pace rows.
- **Constants.** `aircraft-layer` has no tuning loader (root `CLAUDE.md`); the new constants go in
  `flight_profile.lua` under a `one_law` block, each with a source comment and a stated range, and would want the
  X-T26 mechanism.

**New constants**

| Constant | First value | Source | Range |
|---|---|---|---|
| `G` cyclic cells (amendment 1): `a_p` 29, `b_p` 30 per g; `a_r` 60, `b_r` 92 per g; `k_V` 1.07 / 1.05 / 1.02 / 0.99 / 0.92 / 0.89 | | measured, hand-flown, block bootstrap: `b_p` ±5, `b_r` ±20 | each ±30 % |
| Load bound for the cells | 0.5 to 2.0 g | the range the fit covers | fixed |
| `G` other cells: lift 5.5; stick to lift `0.012 * V`; pedal table −47 / −31 / −27 / −18 / −21; torque −14 to −5 | | measured, hand-flown | ±30 % |
| Expectation (amendment 1): `rho_s` 0.09 to 0.29, `rho_d` 0.37 to 0.23 by speed | | measured, reference flights | 0 to 0.5 |
| `alpha_0`, `alpha_level(V)` | +2°; −5 / −3 / −2.5 / −4.5 / −6.5 / −9.5° | first cut from 294 events; measured before each clean step | −2 to +5°; ±2° |
| `d_down`, `tau_c`, `T_h` | 0.35, 0.25 s, 1.0 s | first cuts from the logs (1.7a). **`d_down` is a measured asymmetry, not physics**: a lowering has about a third of a raise's nose effect at the same angle of attack and nothing in the structure says why; kept as measured, to be re-measured in Stage 0 (d) | 0 to 1, 0 to 0.5 s, 0.5 to 2 s |
| Angle of attack bound for the expectation | −15° to +15°, `alpha_h` within ±6° of it | first cut: the range of the events | fixed |
| *Superseded 2026-12-04: "`G` main cells: 65, 160, 5.5" and "Collective balance" as matrix cells* | | | |
| `filter_n` | 3 steps | measured noise | 2 to 6 |
| lag alignment pitch / lift / roll, yaw | 2 / 1 / 0 steps | measured lag scan; Stage 0 confirms | 0 to 4 |
| `W` pitch / roll / lift | 1.0 / 0.7 / 0.5 | first cut; toy window 0.7 to 1.5 | 0.3 to 1.5 |
| `K_att`, `K_rate` | 1.0, 4.0 /s | first cut | 0.5 to 2, 2 to 6 |
| `k_v`, `k_w`, `k_h`, `k_psi` | 0.3, 0.3, 0.05, 0.3 | existing `k_speed_error`, `k_vs_error`, `k_alt_error`, `k_heading_track` | as today |
| `nose_rate_max`, `roll_rate_max` (amendments 2, 2a) | 6 °/s, 20 °/s | user, 2026-12-04 (U68: *"6 deg/s - OK"*), from the measured nose-rate table; U64 accepted | 4 to 10 °/s, 10 to 40 °/s |
| `nose_accel_max`, `roll_accel_max` (amendment 2) | 8 °/s², 25 °/s² | measured: pilot's nose changes peaking 4 to 8 °/s (median 8.9 °/s²); bank changes peaking 12 to 25 °/s (lower quartile 24.3 °/s²) | 5 to 15 °/s², 15 to 50 °/s² |
| `corr_max` pitch / roll (amendment 2) | 20 °/s², 60 °/s² | first cut: the pilot's 90th percentiles | 10 to 40 °/s², 30 to 100 °/s² |
| nose limits (amendment 2) | −20° to +20° | user, 2026-12-04 (U64) | fixed by the user |
| *Superseded 2026-12-04 (amendment 2): `nose_rate_max` 10 °/s; nose limits ±15° (today's law keeps ±15°)* | | | |
| pace rows: normal and break | existing caps; break `a_max`, `j_max` × 3.3 | existing `break_omega_heading` ÷ `omega_heading` | |
| `pace_min`, `pace_recover_per_s` | 0.3, 0.5 per second | first cut | 0.1 to 1, 0.1 to 2 per second |
| `pace_fall_per_s`, `slack_rate_per_s` (amendment 2) | 2.0 per second, 2.0 per second | first cut (the fastest fall of `left` in sortie 15 is a pace change of 0.8 per second) | 1 to 5 per second |
| reference jerk at speed: height / speed / turn (amendments 2, 2a) | 1.1 m/s³, 1.0 m/s³, 3.4 m/s³ sideways | derived: lift cell x **0.2 /s, the routine collective pace** (amendment 2a: no longer `c_pace`, which is the 0.4 /s top; 1.12); g x `nose_rate_max`; g x `roll_rate_max`. The existing value where smaller (0.5 m/s³ near hover) | height 0.6 to 2.2 m/s³; the others follow the rates |
| lead bounds speed / height rate / heading | 3 m/s, 2 m/s, 5° | height: existing `w_ref_lead_max_mps`; others first cut | *Superseded 2026-12-05 (amendment 6) for the one law: the height plan waits on height, `lead_height_m` 5 m, 1.16 D6-2* |
| `deviation_frac` | 0.10 | user, 2026-11-30 and 12-04 | fixed by the user |
| `left_zero`, `k_left`, `T_stop`, `left_pace` (amendments 1, 2, 2a) | 0.4, **2.0 /s**, 0.7 s, 0.6; line bounded to −0.4 to +0.4 /s | replayed over eight sorties (section 6, amendment 2a) | 0.3 to 0.5, 1.33 to 4.0 /s, 0.5 to 1.0 s, 0.4 to 0.8 |
| *Superseded 2026-12-04 (amendment 2): `k_left` 2.67 /s with bounds −0.8 to +0.8 /s. Superseded 2026-12-04 (amendment 2a): `k_left` 1.0 /s with bounds −0.2 to +0.2 /s* | | | |
| Row weight floor at a stop | `left_i` not under 0.1 | first cut (a divisor needs a floor) | 0.05 to 0.2 |
| `k_dV(V)`, pedal per km/h of speed reference change (amendment 1a) | 0.0018 at 100 and below to 0.0004 at 200 and above | measured: trim pedal in 1100 steady level windows, reference flights | 0 to 0.003 |
| `c_pace`, the collective's top pace both ways (amendment 2a) | **0.4 /s** (stop to stop in 5 s) | user, 2026-12-04 (*"5s is better"*); measured: 89 % of 265 pilot raises and 97 % of 265 lowerings peak at or under it | 0.2 to 0.6 /s |
| `k_rpm`; `rpm_zero`; `T_rpm`; bounds (amendments 2, 2a) | **0.4 /s per %**; 88 %; 1.0 s; −0.4 to +0.4 /s | first cut, replayed (keeps full pace at 89 %, none at 88 %); existing `rotor_rpm_warning_pct`, kept for the measured reason in 1.11; first cut, replayed; the pace | 0.2 to 0.8 /s per %; as today; 0.5 to 2.0 s; the pace |
| `eng_ref`; `eng_span`; `f_max`: the engine factor on the rotor RPM line's raise side (amendment 2a) | 86 %; 2.5 % of engine RPM per +1 of the factor; **2** (amendment 2b, user: *"use 0.2/s as starting value"*; was 4) | user, 2026-12-04 (U70) for the input; **direction measured** (32 matched hand-flown raises, ratio 1 : 1.15 : 2 : 3.5 by engine RPM; law-flown about 1.5); **size a first cut**; `f_max` at the lowest engine RPM with a logged raise (76.9 to 78.5 %). Stage 0 (g) measures it | 84 to 88 %; 1.5 to 5 %; 2 to 6 |
| engine RPM bound before the factor (amendment 2a) | 60 to 100 % | sane-value bound; the gauge's flight range | fixed |
| *Superseded 2026-12-04 (amendment 2a): `c_pace` 0.2 /s (range 0.1 to 0.4 /s); `k_rpm` 0.2 /s per % with bounds −0.2 to +0.2 /s* | | | |
| `rpm_rate` window and bound (amendment 2) | 0.4 s (12 steps); −5 to +5 % per second | first cut; measured range | 0.2 to 0.6 s; fixed |
| *Withdrawn 2026-12-04 (amendment 2a), the row below: no high-side line (user: "no, not a problem in DCS simulation")* | | | |
| `k_rpm_hi`; `rpm_top` (amendment 2) | 0.2 /s per %; 101 % | first cut (mirror of the low side), replayed; documented maximum, a reference | 0.1 to 0.4 /s per %; 100 to 103 % |
| `T_av`, horizon of a closing limit in "lift available" (amendment 2) | 1.0 s | first cut | 0.5 to 2 s |
| *Superseded 2026-12-04 (amendment 2): `k_rpm` 0.8 /s per % with a lower bound of −0.3 /s and no look-ahead* | | | |
| `k_stall`; `V_stall_line`; bounds (amendments 1a, 2, 2a) | **0.02 /s per km/h**; 315 km/h; −0.4 to +0.4 /s | first cut, not replayable (it keeps "full pace at 295 km/h and below"); existing (335 km/h − 20 km/h); the pace | 0.01 to 0.04 /s per km/h; as today; the pace |
| *Superseded 2026-12-04 (amendment 2): `k_stall` 0.04 /s per km/h with a lower bound of −0.3 /s. Superseded 2026-12-04 (amendment 2a): 0.01 /s per km/h with bounds −0.2 to +0.2 /s* | | | |
| *Superseded 2026-12-04: `left_hold`, `left_ease`, `T_stop`, `k_ease` = 0.5, 0.3, 1.0 s, 2.0 /s* | | | |
| movement bound: stick, roll stick / pedals / collective (amendments 2, 2a) | 1.5 /s / 0.8 /s / **0.4 /s** | measured: the pilot's 99.9th percentile over 0.2 s (stick 1.48 /s, pedal 0.78 /s; roll stick 1.02 /s at the 99th, 2.04 /s at the 99.9th); the collective's pace. Top rates only: no bound on the change of a stick or pedal rate (1.12) | 1.0 to 2.0 /s / 0.5 to 1.0 /s / 0.2 to 0.6 /s |
| *Not taken (amendment 2a), kept as the one-number remedy named in 1.12: a bound on the change of the asked nose and bank acceleration, 16 °/s³ and 50 °/s³* | | | |
| *Superseded 2026-12-04 (amendment 2): "per-step movement: sticks, pedals / collective, 2.0 /s / 0.8 /s"* | | | |
| `min_take_ias_kmh` (until Stage 7) | 100 | user, A4 | |
| **Amendment 3 (2026-12-04), rows that replace or add to the ones above; 1.13 has the reasons** | | | |
| `G` cyclic cells `a_p`, `b_p`, `a_r`, `b_r`, `k_V` | unchanged: 29, 30 per g, 60, 92 per g, the `k_V` table | hand-flown fit, **now checked on written steps at 1 g and 1.4 g** (0.78 to 1.24 stick, 0.69 to 1.06 roll stick) | each ±30 % |
| `G` lift cell | **6.5 m/s² per 1.0, times cos(bank) times cos(nose)**, the product not under 0.5 | measured, written steps: 6.2 to 7.0 level, 4.5 to 4.6 in a 43.6° bank; 6.5 a first cut. *Superseded 2026-12-04 (amendment 3): "lift 5.5"* | 5.0 to 8.0; the floor fixed |
| `G` pedal table and torque | unchanged, marked "hand-flown; written steps give about twice" | measured: pedal 42 to 58 °/s², torque −15 to −23 °/s² | to Stage 7's reference flight |
| `rho_s(V)` | 0.09 / 0.10 / 0.16 / 0.22 / 0.29 / **0.37** at 50 / 100 / 150 / 200 / 250 / **275** km/h, held above | reference flights; the 275 km/h point measured in flight 2 (0.34 to 0.40) | 0 to 0.5 |
| `alpha_level(V)` | −5 / −3 / **−0.7 / −2.3 / −4.5 / −6.9°** at 50 / 100 / 150 / 200 / 250 / 275 km/h, held above | 150 km/h and up measured in level flight in both Stage 0 flights; 50 and 100 km/h as before. *Superseded 2026-12-04 (amendment 3): −2.5 / −4.5 / −6.5 / −9.5°* | ±2° |
| `alpha_span`; bounds of `f` | **4.5°**; **−0.5 to 1.5** | first cuts: one measured raise while sinking (turn-round 4 to 5.4° above level), and the three measured lowerings out of a climb. *Superseded 2026-12-04 (amendment 3): `alpha_0` +2°; −0.5 to 2* | 3 to 8°; top 1 to 2 |
| `tau_c`, `d_down`, `T_h` | 0.25 s, 0.35, 1.0 s, unchanged | `tau_c` supported in flight 2; `d_down` within 20 to 40 % on flight 1's lowerings; `T_h` first cut | as before |
| lag alignment pitch / lift / roll, yaw | 2 / 1 / **2** steps of 0.038 s | measured, both flights; roll a first cut, the replay tool picks among 0 to 3. *Superseded 2026-12-04 (amendment 3): 0 for roll* | 0 to 4 |
| step time counted in a pace | the step's own `law_dt`, at most **0.05 s** | first cut: 95th percentile 0.040 s, longest met 0.202 s | 0.04 to 0.1 s |
| `T_rpm` | 1.0 s, unchanged | measured in both flights | **0.5 to 1.0 s** (superseded: "0.5 to 2.0 s") |
| `eng_ref`; `eng_span`; `f_max` | 86 %; 2.5 %; 2, unchanged | **`f_max` confirmed at 78 % engine RPM** (flight 2: 2.4 to 3 times by depth, 1.9 times by fall rate); the other two not sized closer; U75 | 84 to 90 %; 1.5 to 5 %; 2 to 3 |
| `handback_yaw_rate_deg_s`; `handback_yaw_rate_s` (U73) | 40 °/s; 2.0 s | the user, 2026-12-04, first cut; replayed silent in the six passed sorties and flight 2 | 30 to 60 °/s; 1 to 3 s |

### 6. Proof without flying, and what the log check showed

Scripts in the session scratchpad (`b154arch/`), world-model's numpy; logs read-only in the root checkout.

**Run in this pass**

| Check | Result |
|---|---|
| Effect matrix, fitted on four speeds, tested on the fifth (50 to 250, hand-flown) | Pitch 0.93 to 1.05 of the predicted effect, roll 0.88 to 1.07, lift 0.88 to 1.11. **Yaw 0.59 to 1.65: fails without the speed table** |
| The same at "300" | **Corrects the inventory.** Those flights have a median IAS of 273 to 276 km/h. Three of four files fit as well as 250 (R² 0.65 to 0.73, stick effect 57 to 65). The pooled R² of 0.00 came from one file's handful of samples at over 1000 °/s². The one-step form holds to about 275 IAS |
| Solved movement against the pilot's, held-out matrix | Stick: correlation 0.82 to 0.93, pilot moves 0.71 to 0.81 of the solved amount. Roll stick 0.67 to 0.73, 0.45 to 0.57. **Collective 0.56 to 0.62, 0.32 to 0.40. Pedal 0.30 to 0.58, 0.12 to 0.19.** So a full-strength solve suits pitch, is about twice the pilot in roll, three times in collective and five to eight times in pedal: hence `W` and the pedal treatment in 1.7 |
| Fore and aft stick, first effect | Equal, 60 to 70 both ways at every speed to 275 IAS |
| The airframe's own change over one window, in control units | Stick 0.02 to 0.03, roll 0.04, collective 0.04 to 0.07, pedal 0.03 to 0.09: what a one-step-late correction is always behind by |
| Noise with vibration (no "quiet" filter) | 0.0008 to 0.0026 of stick: not a limit |
| One-step fit on law-flown sorties (s11, s12c, s14b, s15a) | R² 0.76 to 0.85; stick effect **46 to 57 against 65**. With the reference matrix R² 0.68 to 0.73. The gap is unexplained (Euler against body rate, small inputs, or the collective moving with the stick) |
| Danger as "angle needed to stop against angle left to the nose limit" | **Rejected.** It exceeds 1 in 0.5 to 0.9 % of every passed sortie, whenever the nose target sits near ±12 to 15° |
| Control left (1.8), pitch and roll, eight sorties, 1541 s of mode 1 | Under 0.5: 0.00 % in s11, s12a, s12b, s14a, s14b; 0.48 % in s14c (one 0.6 s episode in a break, hold only); s12c only in its loss of control; s15a both upsets. Under 0.3: only s12c's loss of control and s15a's upsets |
| Sortie 15 timeline | Stick needed to hold the nose: +0.08 to −0.04 at 178.3 to 179.0 s while +0.23 to +0.12 was flown; −0.34 at 179.2; −0.5 at 179.4; beyond the stop from 180.35. Control left under 0.5 at 179.5, under 0.3 at 179.7 |
| Toy axis, pitch row, sanity only | Holds a 0.4 s growth time at 0.10 s transport delay with the effect right. Clean for an assumed effect between 0.7 and 1.5 of the truth; under 0.6 with the instability a slow wobble (4° at growth time 0.4 s); at 1.8 a fast buzz. At 0.15 s delay and half effect: diverges. Today's position form on the same toy diverges at any instability |

**Where it fails or is not shown:** yaw at speed as a solved row (replaced by the ball movement); the size of
collective and pedal movements at full strength; the 12 to 30 % effect gap on law-flown data; the closed loop.

**Amendment 1: what the log check showed (2026-12-04)**

Scripts in the session scratchpad (`b154amend/`, `p1.py` to `p9.py`), body-layer's numpy; logs read-only in the root
checkout. The main loop's check (`telemetry-analysis-scripts/phys.py`) was re-run and reproduces. Uncertainties are
block-bootstrap over manoeuvre minutes (56 blocks), not per sample.

| Question | Result | Verdict |
|---|---|---|
| Does the stick's nose effect grow with load? (main loop: 47.5 / 56 / 62 / 70 / 82 by load bin, held-out R² 0.725 to 0.749) | Reproduced exactly. With speed, collective position, stick position, angle of attack, pitch rate and the airframe's own terms in the same fit: **+29.8 ± 5.3 per g** (5.6 sd). Per speed folder: +41, +48, +30, +28, +20 per g at 50 to 250. Per phase of the minute: present in the axis window (47.9 to 81.8), the recovery (54 to 75) and the pilot flying (41.7 to 73.4). Per direction: aft movements 44.6 to 89.9, forward 56.9 to 78.5 | **Supported.** Not an artefact of where in a manoeuvre the load occurs |
| Is it speed, or collective position, in disguise? | Stick times speed: +1.3 ± 1.6. Stick times collective position: −1.2 ± 3.0. Neither adds held-out R² (0.7226, 0.7237 against 0.7247) | **Refuted** as explanations |
| The same in roll | Roll stick: 119.7 / 142.2 / 158.4 / 187.2 / 214.2 by load bin; **+92 ± 20 per g** with roll rate in the fit; held-out R² 0.544 to 0.558; per speed +64 to +137 (one folder, 275 IAS, +20 ± 39) | **Supported**, less sharply |
| Form `a + b * n` | Pitch: 29 + 30 n below 300 (58.6 ± 1.1 at 1 g). Zero-lift part 13 to 29 by speed folder. Roll: 60 + 92 n | Supported; the hub part is a remainder, not a measurement of the hub |
| Collective times stick position (the main loop: +0.002, positive, not monotonic) | Reproduced. With the airframe terms: the collective's one-step nose effect is −6 to +10 with no pattern in either direction | **Refuted** as the measure of off-CG pointing |
| Collective times angle of attack | One step: nothing (held-out R² 0.7235). At 0.4 to 1.4 s, 294 events: monotonic in the angle of attack, +10.4 to −4.9 (1.0). The coefficient has the same sign in 7 of 8 fits (−0.3 to −2.3 per degree). Leave-one-out R² 0.0 hand-flown, 0.16 to 0.32 law-flown | **Supported in sign and order; inconclusive in size** |
| Does the collective's nose effect have the same size up and down? | No. In the clean steps from level at 150 and above the nose comes **up** for both (nose rate at 1.5 s per 1.0: 4.4 and 2.9 at 150, 4.4 and 4.9 at 200, 9.1 and 8.3 at 250). In the 294 events a lowering has about a third of a raise's effect at the same angle of attack | A symmetric lead is **refuted** |
| The airframe's own response to the angle of attack, controls still (5737 windows) | +1.0 ± 0.4 °/s² per degree at 250 for −8 to −2°; −1.1 ± 0.5 at 275 below −8°; within one sd of zero in the other 14 cells | **Inconclusive** |
| Does load explain the law-flown stick gap? | At 1 g: 50 to 61 law-flown (68 in s14a) against 64 hand-flown, same pipeline. In the 0.9 to 1.1 g bin 56.6 against 64 to 66 | **Mostly not**: 10 to 13 % remains |
| Is the gap an effect of small movements? | Hand-flown effect by movement size: 66.6 / 64.9 / 65.8 / 64.5 | **Refuted** |
| Does the stick's effect fall with speed? | Same pipeline, 1 g, small movements: 69.5 / 68.3 / 66.4 / 64.1 / 59.8 / 57.7 at 50 to 275 | **Supported**; corrects "flat with speed" in the inventory and in the superseded table (a 17 % fall) |
| Yaw from collective, both ways | Opposite and near equal in the clean steps at every speed (1.0) | **Supported** |
| Exported angle of attack against the velocity vector | correlation 0.9987, sd 0.32°, pitch-rate arm 0.0 m | Same point; a usable signal |
| Control left, continuous form, eight sorties | Binds 0.00 % in five passed sorties, 0.11 % in s14c; sortie 15 lowering from 179.57 s (1.8) | Replaces the stepped form with the same evidence |
| Variants tried and not taken | `T_stop` 0.5 s: binds 0.26 to 0.48 % of s14c and eases for 0.04 % of s11. `left_zero` 0.5: binds 0.22 to 0.45 % of s14c. Fixed 65 in `need` with `T_stop` 1.0: about 0.1 s earlier in sortie 15 than the load-scaled form at 1.0, but inconsistent with the cells of 1.7 | |
| Control left measured to the nearer stop, no side test (amendment 1a) | Same as the side test: binds 0.00 % in s11, s12a, s12b, s14a, s14b, 0.11 % in s14c; sortie 15 slows from 179.3 s and lowers from 179.57 s. Resting `left` is then 0.6 to 0.8 at all times (the trim stick sits 0.2 to 0.4 off centre) | Taken. The away-from-target test remains **in this replay only** |
| Rotor RPM as a line (amendment 1a) | Binds 0.04 % of s11, 0.07 % of s12b, 0.11 % of s14c, 0.00 % elsewhere; today's rule was active 0.18 to 1.91 % of four sorties. Sortie 15's upset: RPM never under 91.9 % | Taken, slope 0.8 per % |
| Blade stall as a line (amendment 1a) | No law-flown sample above 257 km/h | **Not replayable**; first cut |
| Trim pedal by speed (amendment 1a) | `−0.057 + 0.00107 V − 0.55 c`, R² 0.89; slope 0.0018 per km/h below 160, 0.0004 above 125 | Source of `k_dV` |

**New in the data, not asked for:** the stick's effect also grows with the stick's own position (+30 per 1.0 aft,
6 sd), unexplained. And at low load an aft movement is weaker than a forward one (44.6 against 56.9) while at high
load it is stronger (89.9 against 78.5): consistent with the load that counts being the load *after* the movement.

**Amendment 2: what the log check showed (2026-12-04)**

Scripts in the session scratchpad (`b154amend2/`, `q1.py` to `q3.py`), world-model's numpy; logs read-only in the root
checkout. The main loop's `rpm.py` and `noserate.py` were re-run and reproduce. Rotor RPM % = argument 42 x 110.
A control's rate is in cockpit units per second (scale −1 to +1), over 1 s for raises and lowerings and over 0.2 s
for the fastest movements. As before: a replay is one step ahead, never the closed loop.

| Question | Result | Verdict |
|---|---|---|
| How fast does the pilot move the collective? | 265 raises: peak rate 0.07 / 0.11 / 0.21 / 0.42 /s at the 25th / 50th / 75th / 90th percentile; 71 % at or under 0.20 /s. 265 lowerings: 0.08 / 0.11 / 0.18 / 0.27 /s; 78 % at or under 0.20 /s | 0.2 /s is his normal pace both ways: **supported** |
| How fast did today's law move it? | Faster than 0.25 /s upward for 0.0 % (s12a), 0.7 % (s14a), 1.0 % (s14b), 1.6 % (s12c), 1.8 % (s11), 2.1 % (s12b), 6.7 % (s14c), 7.0 % (s15a) of mode-1 time | The new pace is slower than what was flown and passed, by that much |
| How fast does the rotor RPM fall in a raise? | Fastest fall within a raise, median (worst tenth): 0.5 (1.6) % per second for raises peaking 0.05 to 0.15 /s; 0.8 (2.4) at 0.15 to 0.25 /s; 1.7 (3.1) at 0.25 to 0.35 /s; 2.0 (2.8) at 0.35 to 0.5 /s. All RPM rates, hand-flown: −4.5 to +5.7 % per second (0.1th to 99.9th percentile) | Sizes `T_rpm` and the bound on `rpm_rate` |
| The look-ahead line (zero 88 %, 1.0 s, 0.2 /s per %) on the law-flown sorties | Below its top for 0.00 % (s12a, s14a), 1.4 % (s11), 2.3 % (s12c), 2.9 % (s15a), 3.7 % (s14b), 3.9 % (s14c), 4.3 % (s12b) of mode-1 time; asking the collective down for 0.0 to 2.6 %. A flown raise beyond the line, over what the 0.2 /s pace alone already refuses: 0.00 % in s11, s12a, s14a, s14b, s14c; 0.03 % s12c; 0.04 % s15a; 0.88 % s12b | Taken, first cut |
| The same on the pilot's own raises | Beyond the line for 26.1 % of his raising time, against 18.5 % for the 0.2 /s pace alone. He had the rotor under 88 % for 12.7 % of the reference flights (lowest 81 %) | Not a calibration: the reference flights pull the rotor on purpose |
| Should `rpm_zero` move from 88 %? | Rotor RPM at sustained full collective in passed sorties: 88.9 to 89.2 % (0.1th percentile of s14a, s14b, s14c). With zero at 90 % the line asks the collective down for 6.4 % (s12b) to 14.6 % (s15a) of mode-1 time, 0.0 % only in s12a. Hand-flown time under 92 %: 24 % | **Stays at 88 %** |
| Does the rotor overspeed in a gradual lowering? | 265 pilot lowerings: RPM rise +13.6 % per 1.0 lowered, −8 % per 1.0 /s of rate (confounded); 6 ended above 100 %, 5 above 101 %, all five at 0.25 /s or slower. Hand-flown: over 101 % for 0.25 % of the time, highest 106.2 %. Law-flown: s12b over 101 % for 6.1 % of mode-1 time, highest 103.1 %; the others highest 97.2 to 99.4 % | **Yes**: a high-side line is needed, and the pace does not replace it |
| The high-side line (top 101 %, 1.0 s, 0.2 /s per %) | Below its top for 0.00 % of s12a, s14a, s14b, s14c; 0.4 % s11 and s12c; 1.0 % s15a; 8.4 % s12b (at or under zero 6.2 %). Hand-flown 0.5 % of the time | Taken, first cut |
| Control left inside the 0.2 /s pace | `k_left` 1.0 /s (normal pace at 0.6 left): below its top 0.00 % in s11, s12a, s12b, s14a, s14b, s14c. `k_left` 0.67 /s (normal pace at 0.7 left): 1.27 % of s12b, withholding 0.11 of collective, and 0.33 % of s14c. `k_left` 2.67 /s: 0.00 % everywhere, but the whole line then lies between 0.33 and 0.48 left | 1.0 /s taken |
| Sortie 15 at the gradual pace, open loop | Collective 0.57 at 179.12 s (0.84 flown), 0.62 at 179.57 s (0.94 flown), 0.46 at 180.50 s (amendment 1 form 0.35, flown 0.96). With lowering at 0.4 /s: 0.41 at 180.50 s | The pace does most of the backstop's work; no exception taken, as the user said |
| How fast does the pilot move stick, roll stick and pedals? | Over 0.2 s, while moving, 50th / 90th / 99th / 99.9th percentile: stick 0.09 / 0.34 / 0.90 / 1.48 /s; roll stick 0.08 / 0.31 / 1.02 / 2.04 /s; pedal 0.07 / 0.25 / 0.62 / 0.78 /s | Sizes the movement bounds |
| Nose acceleration in the pilot's nose changes | Table in 1.11. Changes peaking at 4 to 8 °/s (145): 8.9 °/s² median, quartiles 7.2 and 12.2, 1.1 s to the peak rate | `nose_accel_max` 8 °/s² |
| How fast did today's law move the nose? | Over 6 °/s for 0.0 % (s12b), 1.2 % (s14a), 2.7 % (s12a), 5.5 % (s12c), 6.0 % (s14c), 7.2 % (s11), 11.4 % (s15a), 12.5 % (s14b) of mode-1 time | 6 °/s is slower than what was flown and passed |
| Bank acceleration in the pilot's bank changes | 226 changes of 10° or more. Peaking at 12 to 25 °/s (90): 29.8 °/s² median, quartiles 24.3 and 40.6, 1.2 s to the peak rate | `roll_accel_max` 25 °/s² |
| Blade stall line | No law-flown sample above 257 km/h | **Not replayable**, as before |

**Amendment 2a: what the log check showed (2026-12-04)**

Scripts in `body-layer/logs/telemetry-analysis-scripts/b154amend2a/` (git-ignored; `e1.py`, `e2.py`, `r1.py`, `r2.py`,
with amendment 2's `q1.py` to `q3.py` and the loader beside them), body-layer's numpy; logs read-only in the root
checkout. The main loop's `stickpace.py` was re-run and reproduces. Rotor and engine RPM % = argument x 110 (rotor
argument 42; engines 40 and 41, the lower of the two hand-flown, 40 law-flown). As before: a replay is one step
ahead or open loop, never the closed loop.

| Question | Result | Verdict |
|---|---|---|
| How much of the pilot's collective movement is inside 0.4 /s? | 265 raises: 71 % peak at or under 0.2 /s, 83 % at 0.3 /s, 89 % at 0.4 /s, 94 % at 0.5 /s, 99 % at 1.0 /s (fastest 1.28 /s). 265 lowerings: 78 %, 92 %, 97 %, 98 %, 99 % (fastest 1.19 /s) | 0.4 /s covers nine in ten of his raises; his 2 s move (1.0 /s) is the last 1 % |
| How fast did today's law move it, against 0.4 /s? | Up faster than 0.4 /s (over 1 s) for 0.0 % of mode-1 time in s12a, s12b, s12c, s14a, s14b; 0.2 % s11; 1.5 % s14c; 2.7 % s15a. Down faster than 0.4 /s for 0.0 to 2.6 % | The pace is slower than what was flown by that much |
| The rotor RPM line at `k_rpm` 0.4 /s per %, no engine factor | Under its top for 0.0 % (s12a, s14a), 1.4 % (s11), 2.3 % (s12c), 2.9 % (s15a), 3.7 % (s14b), 3.9 % (s14c), 4.3 % (s12b) of mode-1 time; asking the collective down for 0.0 to 2.6 %. Flown raise beyond it: 0.00 % in six sorties, 0.05 % s15a, 1.76 % s12b (0.57 of collective withheld in one episode: rotor 102.1 % to 87.5 % in a 13 s raise out of a descent) | Taken: the same three points as amendment 2 |
| The same at 0.2 /s per % (full pace only from 90 %) | Under its top for 6.4 to 14.6 % of mode-1 time in seven sorties, 0.0 % in s12a | **Not taken** |
| Does the rotor's droop after a raise depend on engine RPM? Hand-flown, matched (raises of 0.15 to 0.6 begun under −0.3 collective) | Droop per 1.0 raised: 6.4 % at 86 % engine RPM and above (15 raises), 7.4 % at 84 to 86 % (9), 12.6 % at 82 to 84 % (5), 22.6 % under 82 % (3). All 265 raises by engine RPM before: fastest rotor fall (median) −0.5 to −0.8 % per second at 86 % and above, −1.65 at 82 to 86 %, −3.1 under 82 % | **Direction supported**; this is where `eng_ref` 86 % and `eng_span` 2.5 % come from |
| Is that a fit or a handful of events? | Straight engine term over all raises: +0.02 % per 1.0 per % of engine, bootstrap interval −0.46 to +0.44. With a knee at 84 %: +2.3 (0.07 to 4.0), 26 raises under it. With a knee at 82 %: +8.9 (7.1 to 12.7), 8 raises under it. Engine RPM before a raise correlates 0.85 with the collective before it. Engines under 82 % for 1.7 % of the hand-flown time, under 86 % for 7.1 % | **The size is a first cut.** Not separable from collective position in these flights |
| The same in the law-flown sorties (95 raises, flown with today's spool rule) | Droop per 1.0 raised: 7.5 % under 80 % engine RPM (6 raises, median pace 0.16 /s), 7.0 % at 80 to 84 % (8), 2.0 % at 84 to 86 % (3), 4.5 % at 86 to 90 % (10), 5.4 % above (68). Engines rose at 2.1 to 11.4 % per second at their fastest in the 17 raises begun under 86 % (median 5.9) | Same direction, ratio about 1.5 with the raise already slowed |
| Engine factor as a steeper slope only | Changes nothing in any sortie, at `eng_span` 2.5 % or 1.25 %: with the engines down the rotor is at 96 to 102 % and the margin is 8 to 14 % | **Refuted** as a way to make the line predict |
| Engine factor dividing the raise side (`eng_ref` 86 %, `eng_span` 2.5 %, `f_max` 4) | Line under the full pace for 0.0 % (s14a), 2.7 % (s12a), 3.7 % (s15a), 3.9 % (s14c), 6.6 % (s14b), 7.1 % (s11), 12.9 % (s12c), 21.4 % (s12b). Flown raise beyond it, over what the rotor line alone refuses: 0.62 % of s11 (0.06 withheld), 1.45 % of s12c (0.25 withheld), nothing more elsewhere. With `eng_span` 5 %: 0.07 % and 0.62 % (0.01 and 0.10 withheld) | Taken at 2.5 % (what the matched raises give). **Stricter than today's rule in two sorties that passed**: said in 1.12 and Risks |
| Today's spool rule under a 0.4 /s pace | Would bind (engine RPM under 80.3 %) for 0.0 % (s14a, s14b, s14c, s15a), 1.1 to 1.3 % (s11, s12a), 6.9 % (s12c), 13.9 % (s12b) of mode-1 time | Amendment 2's "can no longer bind" does not hold at 0.4 /s; the rule is withdrawn, not kept idle |
| Control left inside the 0.4 /s pace | `k_left` 2.0 /s (full pace at 0.6 left): under its top 0.0 % (s12a, s12b, s14b), 1.0 % (s11), 2.4 % (s14c), 2.9 % (s14a); flown raise beyond it 0.00 % in all six; asking down 0.37 % of s14c only. `k_left` 1.33 /s (full pace at 0.7): under its top 20.4 % of s14a, 8.3 % of s12b. `k_left` 1.0 /s (0.8): 12 to 63 % | 2.0 /s taken |
| Sortie 15 at 0.4 /s, open loop | Pace alone: 0.51 at 178.43 s (0.57 flown), 0.79 at 179.12 s (0.85), 0.95 at 179.58 s (0.95). With control left: slows from 179.31 s, lowers from 179.57 s; 0.89 at 179.58 s, 0.76 at 180.00 s, 0.56 at 180.50 s, 0.36 at 181.00 s (flown 0.96). At 0.2 /s the same replay gives 0.43, 0.57, 0.66 for the pace alone and 0.62, 0.56, 0.46, 0.36 with the line. Engines 91.8 to 97.3 %, rotor not under 91.9 % | The pace no longer does the backstop's work; amendment 2's finding is withdrawn |
| How does the pilot move stick, roll stick and pedals, by size of movement? | Table in 1.12 (3997, 2607 and 1538 movements). Duration grows from 0.37 s to 1.15 s (stick) while the size grows 50 times; 58 % of stick movements are under 0.05 | Small quick, large gradual: **supported** |
| What would the law's asked changes do to the stick? | Derived, not replayed: 0.14 of stick over about 0.75 s, fastest 0.54 /s, for a 10° nose change; 0.16 of roll stick, fastest 0.66 /s, for a bank change. His movements of 0.1 to 0.2: 0.84 s and 0.39 /s (90th 0.66 /s); 0.92 s and 0.41 /s (0.64 /s) | Inside his range without a new bound; test (t) and Stage 2 check it on the real law |

**Amendment 3: what Stage 0 measured (2026-12-04)**

The tables are in `stage0-analysis.md` and are not copied here: flight 1 in its sections 1 to 5, flight 2 in F1 to
F5, and the state of every proposed change in F7. Scripts (git-ignored):
`body-layer/logs/telemetry-analysis-scripts/stage0/`. What the plan takes from them is 1.13. Two replays were run
for this amendment and are reported there: wider engine-factor values on the eight sorties (not taken), and the
four hand-back thresholds on the eight sorties and both Stage 0 flights (silent in every flight that passed).

**For the build (Stage 0 and on)**

1. **One-step replay tool** (`aircraft-layer/tools/`, a new directory; reads a trace path given on the command line; not part of the
   test suite because the logs are not in the repository): runs the new law's `update` on each logged step of every
   reference flight and sortie and reports, per control, the movement it would ask beside what the pilot or today's
   law did, and the acceleration change that followed. One flight held out of every fit.
   **Amendment 3:** `replay_one_law.py` reads only the step aid's fields (`sa_axis`, `sa_off`), so it found no
   steps in either Stage 0 flight, whose steps came through the debug API (`dbg_axis`, `dbg_off`). Stage 1 teaches
   it both, and dates a step from the row where the written command (`out_*`) changes: `dbg_off` shows one row
   (0.038 s) earlier. Whether `sa_off` leads the same way is checked when it is next used. It also reads a trace
   whose rows carry no `kind` field (flight 2's `trace.jsonl`). Test (x).
2. **Whole-sortie replay**: the same tool stepping through a sortie, plotting what the new law would ask beside what
   was asked, with control left, pace, slack and the collective ceiling's reason. One step ahead only; it is not a
   simulation.
3. **Unit tests** (real Lua, as today): the generator (S in value and rate, braking profile, lead bound, a new goal
   mid-change without a step, pace); sharing (each slack row); direction; the solve (identity on the matrix, each
   bound, each stop order, three passes at most); control left; every protection as a continuous input (no edge in
   `a_need` across a recorded terrain profile); non-finite in every signal gives zero movement and the hold.
4. **Off-values**: flag absent gives today's law bit for bit (the existing digest); each `W` at 0 freezes that
   control; `k_left` at 0 switches the ceiling off and `left_pace` at 0 the pace (amendment 1; superseded:
   "`left_hold` and `left_ease` at 0"); `b_p` and `b_r` at 0 with `a_p` 59 and `a_r` 152 give the fixed cells;
   `rho_s` and `rho_d` all zero give no expectation; `d_down` at 0 gives the superseded "no stick lead on a lowering".
   **Amendment 1 tests:** (a) the cyclic cells are monotonic in load, stay inside their bounds for any load from
   −5 to +10 g, and a non-finite load gives zero movement on both cyclic rows; (b) **no step anywhere in control
   left**: sweeping `left` from 1.2 to −0.5 in steps of 0.01, the ceiling rate, the pace and each row weight change
   by no more than a set small amount per step (this is the test that says "no edge"); (c) the expectation: a
   raise and a lowering each move stick and pedal in the same step as the lagged collective; its sign follows the
   table of 1.7a at an angle of attack of −10°, −5°, 0° and +8°; it never exceeds 0.5 of the collective's movement;
   a non-finite angle of attack gives zero expectation and leaves the measured correction running; (d) a wrong
   expectation is taken out: on the toy plant with the collective's nose effect set to zero, and to twice the
   expected, the nose excursion on a 0.5 raise stays within a stated bound; (e) the row weights: with the stick on
   its stop and roll steady, pitch gets the larger share, and the reverse.
   **Amendment 1a tests:** (f) the same "no step" sweep for the rotor RPM line (95 % down to 84 %) and the blade stall
   line (270 to 340 km/h), and for the ceiling as the smallest of the four lines while two of them cross; (g) control
   left has no sign test: sweeping the rate through the wanted rate, and `need` through zero, `left` changes by no more
   than a set small amount per step, and a rate equal to the wanted rate adds nothing to `need`; (h) the pedal moves
   with a speed reference change in the same step, left for speeding up, right for slowing, by `k_dV`, and not at all
   when the reference is still; (i) the wanted rate is in the trace on every law step.
   **Amendment 2 tests:** (j) **no large change in one step, on any path**: for a step in each input (a goal changed by
   its whole range, `a_need` from 0 to 5 m/s², `left` swept from 1.2 to −0.5, the rotor RPM swept from 95 % to 84 % and
   from 97 % to 104 %, a break begun and ended, a take at any state), no control command moves by more than its bound
   in a step (0.05 sticks, 0.027 pedals, 0.0067 collective), and no command of the new law ever reaches the output
   stage's 4.0 /s; (k) the rotor RPM look-ahead: steady at 90 % the line is at its top; falling at 2 % per second
   from 91 % it is below its top; sweeping the rate from −5 to +5 % per second changes the line by no more than a set
   small amount per step; a non-finite or invalid RPM gives zero collective movement and never the 90 % stand-in; a
   missing rate with a valid level uses the level; (l) the high-side line, the same tests in mirror, and with both
   sides asking at once the upper bound wins; (m) the wanted nose rate never passes 6 °/s and never changes by more
   than 8 °/s² for a 20° step of the nose target, and the same for bank with 20 °/s and 25 °/s²; an unasked nose rate
   of 18 °/s is met with the correction bound of 20 °/s², not slowed by the 6 °/s; (n) pace never falls faster than
   2.0 per second and a slack value never moves faster than 2.0 per second; (o) toy, sanity only: the pitch row with
   the stick's 1.5 /s bound still holds a growth time of 0.4 s at 0.10 s transport delay; (p) a routine climb and a
   150 to 250 km/h speed change on the toy plant do not bind the lead bound (the references do not ask faster than the
   controls' paces deliver); (q) "lift available" is continuous where `up_rate` passes zero and equals the lift at
   the travel stop with every line free.
   **Amendment 2a changes and tests.** In (j) the collective's bound per step is **0.0133** (superseded: 0.0067), and
   the sweep "from 97 % to 104 %" is withdrawn; engine RPM swept from 95 % to 60 % joins the inputs. In (k) "steady at
   90 % the line is at its top" stands with the top at 0.4 /s. **(l) is withdrawn** (no high-side line). (f) reads
   "the smallest of the three lines". New: (r) **the engine factor**: 1 at 86 % engine RPM and above, 2 at 83.5 %
   and at 60 % (amendment 2b; was 4 at 78.5 % and at 60 %); sweeping engine RPM from 95 % to 60 % changes `line_rpm` by no more than a set small
   amount per step, at a rotor RPM margin of +10 %, +0.5 %, 0 and −1 %; with the margin negative the factor changes
   nothing (a lowering is never slowed); a non-finite or invalid engine RPM gives no raise, leaves a lowering as it
   is, and never uses the 100 % stand-in; "lift available" shrinks with the factor and is continuous. (s) **the
   collective in a routine change**: a 50 m height change alone on the toy plant moves the collective at no more than
   0.25 /s; the same with a 40° bank going in reaches more than 0.25 /s and never more than 0.4 /s. (t) **the shape
   of stick movements** (replay tool and toy): for an asked 10° nose change at 1 g the stick moves 0.10 to 0.20 over
   0.5 s or more and never faster than 0.66 /s; for a 1 °/s unasked nose rate it moves within two steps; the replay
   tool prints the new law's movements by size (the run definition of `stickpace.py`) beside the pilot's table of
   1.12. (o) **is widened**: (o1) as written, the pitch row with the stick's 1.5 /s top rate and no bound on the
   change of rate holds a growth time of 0.4 s at 0.10 s transport delay; (o2) the same with the collective rising at
   0.4 /s and the expected stick going with it; (o3) recorded, not a gate: the same toy with the stick's rate held to
   a change of 1.0 /s², to put a number on why the movement itself is not shaped (expected: it does not hold).
   **Amendment 3 changes and tests (2026-12-04).** In (j) the bound per step is the rate times the step's time:
   0.0152 collective, 0.057 sticks, 0.030 pedals at 0.038 s, and 0.020, 0.075, 0.040 for any step of 0.05 s or
   longer (superseded: "0.05 sticks, 0.027 pedals, 0.0133 collective"); a step of 0.2 s moves nothing further
   than a step of 0.05 s. In (c) the signs are checked at 250 km/h at angles of attack of −10°, −4.5°, 0° and +5°:
   forward at 1.5 times the level amount, forward at the level amount, none, aft at half the level amount; and
   the same line at 150 km/h changes by no more than 0.25 per degree. (o1) to (o3) stand. New:
   **(o4), the bench gate of Stage 1, run before the others (U74).** The toy, sanity only, gets the measured
   pitch-up and nothing more: an unstable nose term that is zero with the lift at 0.6 and below and grows in a
   straight line to a growth time of 1.04 s at 0.92 (**measured**, flight 1), continued on that line to the top;
   a second, harsher setting with 0.65 s at 0.96 (**inferred**, sortie 15); and a raise's own nose-up of 23 °/s²
   per 1.0 arriving 0.3 s after the collective (**measured**, 275 km/h). Three cases, each on both settings:
   (P1) a 40° break at 200 km/h that takes the collective past 0.85 under 1.3 to 1.6 g (the turn of flight 1);
   (P2) a climb commanded from level at 275 km/h with the collective at 0.62 (the raise of flight 1);
   (P3) a take at 258 km/h with the nose at −19°, sinking 8 m/s, the collective at 1.00 (the hand-back of flight 1).
   **Pass:** in P1 and P2 control left stays above 0.4 and the nose inside ±20°; in P3 no hand-back threshold is
   reached. A case that does not pass comes back to the user before anything flies; it is not tuned away on the toy.
   **(o5)** the pitch row with the stick's true effect 1.6 times the assumed and 0.7 times the assumed (the two
   ends Stage 0 measured, the first from the damped fit): the same growth times hold with no buzz or wobble that
   keeps its size. **(o6)** the same as (P2) with the expected stick set to zero (`rho_s` all zero), recorded,
   not a gate: it puts a number on what the expectation is worth beside the correction alone.
   **(u)** a roll-in to a 20° bank and to a 40° bank on the toy at 150 and 200 km/h: the bank passes its target
   by less than 3°, the collective moves no faster than 0.4 /s, the wanted bank rate never passes 20 °/s.
   Recorded with the numbers of today's law beside it (10.5° past at 31 °/s). **(v)** hand-back: each of the four
   thresholds crossed once gives the hand-back in the same step and the urgent line once; a yaw rate of 39 °/s
   for 10 s gives none; 41 °/s for 1.9 s gives none; 41 °/s for 2.0 s gives it; 41 °/s for 1.5 s, 30 °/s for one
   step, 41 °/s for 1.5 s gives none; a non-finite yaw rate neither advances nor clears the count; the count is
   in seconds, the same at a step of 0.02 s and of 0.05 s. **(w)** the lift cell: 6.5 level, 0.77 of it at 40° of
   bank, never under half of it at any bank or nose angle, non-finite bank or nose gives zero movement on the
   lift row. **(x)** the replay tool on the two Stage 0 traces finds all 24 written steps (16 in flight 1, 8 in
   flight 2) and reproduces table 1's column A and table F1's within 10 % (a check run by hand at the Stage 1
   review: the traces are not in the repository).
   **Amendment 4 tests (2026-12-05; 1.14).** Every existing bench case is run again with `k_rate_pitch` 1.5 /s,
   the floor's `a_lo` and the stop-distance generator as the committed law. **(y)** heights, read as heights: a
   climb and a descent of 100 m at 200 km/h end within 10 m of the goal and stay there; a hold after a 5 m/s
   upward kick comes back within 10 m; a take at 80 m sinking 10 m/s holding 80 m does not go lower than it does
   today (47.5 m) and is back within 10 m at 20 s. **(z)** the generator alone: for height, speed, heading and
   the break row no change passes its goal by more than 2 % of the change, the reference's rate never passes
   `v_max`, and a row with `j_max` zero or non-finite moves nothing. **(aa)** heading on the toy with a nose
   (`bench/turns.lua`'s nose as an option of the toy, off by default; sanity only): 20°, 30° and 90° at 150, 200
   and 250 km/h, each way: the wanted bank never changes by more than 3° in one law step (5° on the slower
   nose); the nose ends inside 2° for good; furthest past the goal under 5° (under 8° on the slower nose of
   1.14's table). The same turns with the sideslip missing, non-finite, and dropping out mid-turn: no step of
   the wanted bank above 3°, and the law steers the nose. **(ab)** the wait is one-sided: with the reference at
   rest on its goal, put the nose 10° past it at 5 °/s: the reference does not move (as flown it is carried
   5° and takes the 5 °/s) and the wanted turn rate is 0.3 /s × the error, toward the goal. Recorded, not
   asserted: the same upset on the speed and height references, which keep the old bound. **(ac)** a
   flight-matched pitch case: fit the written steps flown at 1.5 /s with the replay tool, then set the toy's
   stick effect or delay so that 2.5 /s swings at about 1.3 Hz and 4.0 /s larger, as the aircraft did; on that
   setting 1.5 /s must be quiet with the stick's effect a further 1.3 times stronger. If no setting of the toy
   does that, say so with the numbers and leave the case recorded: it is not tuned to pass.

   **Amendment 5 tests (2026-12-05; 1.15).** The toy gets a second optional nose, off by default: the fitted
   one of 1.15 (2), moved by the pedals the law writes, with the ball from the sideslip (`bench/pedal_lead.lua`
   is the model; the stand-in nose of (aa) stays for (aa)). Every existing case is run again with the changes
   on; (aa), (ab) and (u) must still pass. **(ad)** turns on that nose: 20°, 30° and 90° at 150, 200 and
   250 km/h, each way, bank limit 30° and again at 40°: the nose at most 2° past the goal, inside 1° from 10 s
   after the roll-out, back through the goal by at most 0.5°; the direction of flight at most 1° past; the bank
   at most 1° past its limit; pedals never faster than 0.8 /s. The same with `turn_ped_scale` 0 and
   `bank_lead_share` 0 is the counterfactual and must go more than 4° past (card 1, on the bench). Recorded,
   not asserted: the two wrong-fit noses of 1.15 (4) (up to 3.3° and 3.6° past). **(ae)** the turn's pedal by
   itself: a take in a 20° bank moves no pedal; right pedal for a right turn and left for a left; 0.044 per °/s
   at 200 km/h and 0.055 at 250 km/h; never beyond `turn_ped_max`; with the bank or the speed missing, NaN or
   infinite it holds and moves nothing, and is never read as wings level; `turn_ped_scale` 0 writes what the
   law of 1.14 writes. **(af)** the bank's lead: zero wherever it would add bank; zero with the plan's clock
   stopped; scaled by what the sharing left; `bank_lead_share` 0 writes what 1.14 writes; the wanted roll rate
   stays inside 20 °/s and 25 °/s². **(ag)** the lift row's delivery (D5-5): on a 27 m and a 100 m climb the
   achieved upward acceleration over the asked one is printed; before any change it is recorded with its
   number; if a change is made it must read 0.95 to 1.05, and the 100 m climb then ends at most 2 m past. The
   replay tool prints the same ratio per height change. **(ah)** the sideslip at rest: it holds while the nose
   turns faster than 0.3 °/s or the ball is more than `beta_rest_ball` off centre; it follows at rest; a
   missing ball or turn rate holds it; a nose put 3° off at rest does not move it by more than 0.3°. **(ai)**
   the speed change at the collective's stop (D5-6), on the toy with lift that falls with the rotor RPM:
   first, as built, 200 → 250 km/h must reverse the nose by more than 5° at least twice, as the aircraft did
   (the gate: if it cannot be made to, stop and report); then with D5-6 the nose reverses by more than 2° at
   most once, the speed ends at most 3 km/h past, the height stays within 10 m, and the time to 250 km/h is
   recorded beside the as-built time.

   **Amendment 6 (1.16 (7)):** tests **(aj)** to **(ao)** are written out there: the counterfactual on a toy that
   loses lift to its vertical speed; height changes with the lift row's look-ahead at three speeds and with the
   loss wrong both ways; a plan that waits and still arrives; the floor gone; the height clock and the lift row's
   look-ahead by themselves. (ag) is folded into (ak). The toy's loss is on by default (D6-4), so every bench
   case from here on flies with it.
   **Amendment 7 (1.17 (4)):** tests **(ap)** to **(as)** are written out there: the nose at 150 km/h on a toy
   resting at 7.3° of sideslip; a sideslip at rest that starts wrong; the early nod of a speed-up with its
   counterfactual; and each new value by itself, with its off value writing what the law wrote before.
   **Amendment 8 (1.18 (6)):** tests **(at)** to **(aw)** are written out there: the function by itself with
   its bounds and its missing speed; speed changes and a turn with a speed-up on a toy whose sideslip at rest
   follows its speed, with the counterfactual; the trim on an aircraft the function is wrong for; the take at
   rest and with the ball out. The toy's pedal-moved nose gets two options, off by default (D8-4).

5. **"Gone" tests**: for each rule section 2 calls gone, the scenario that brought the rule, run on the new law
   without it (windup at a stop, the reference running away at full collective, sink beyond the band, the tilt at
   low g, the ball at low g).
6. **Toy plant**: sanity only, the user's rule. It gets the coupled raise and an unstable nose term so the tests
   above have something to hold; no tuning on it.

### 7. Stages and cards

Performance and security passes once per batch of stages built together, before DoD (root `CLAUDE.md`). Every card
names `main` and the flag file. Cards 1 to 3 are flown above 300 m over flat ground.

| Stage | Build | Card, and go or no-go |
|---|---|---|
| **0 Measure** | Estimator signals and trace fields (frame time, written command beside cockpit position, body rates, `law=`), the selection seam with no new law behind it, the replay tool, a written-step aid for all four controls (the existing collective-step aid's pattern, one-shot flag). **Amendment 2:** the rotor RPM's rate in the estimator and the trace; and the stale comment at `flight_control.lua` `read_rotor_rpm_pct` ("calibration unconfirmed -- owed by the next flight", with the "unconfirmed calibration" wording in the block above it) corrected to say the scale was calibrated on 2026-11-25 | One flight. (a) Hand-flown: collective steps of 0.3 at 250 and at 270 to 280, level and sinking, stick held and stick countering (the flight the diagnosis asked for). (b) Written steps of ±0.05 on each control at 150 and 250. **Amendment 1 adds:** (c) the written stick and roll-stick steps repeated in a steady 45° banked turn (1.4 g), to check the load term on written movements; (d) hand-flown, stick held: a collective lowering of 0.3 and of 0.6 from level and out of a steady climb at 150, 200 and 250 (the airframe's part, 1.7a); (e) one level leg at 200 in a set wind of 10 m/s, to see whether the exported angle of attack is against the air. **Amendment 2 adds:** (f) hand-flown at 200 km/h from the same level state each time: a collective raise of 0.4 in about 4 s, in about 2 s and in about 1 s, then the same three lowerings (this separates the size of a movement from its rate in the rotor RPM's droop and rise, which the logs confound); (g) one hand-flown deceleration from 250 km/h to 120 km/h holding height (the high-side case). **Amendment 2a:** in (f) the three raises are 0.4 in about 4 s, 2 s and 1 s (0.1, 0.2 and 0.4 /s) and the lowerings are dropped (*withdrawn: "then the same three lowerings", there is no high side to size*). **(g) is replaced** (*withdrawn: the deceleration for the high-side case*): (g) hand-flown at 200 km/h, engines spooled down: descend for 10 s or more with the collective under −0.6 until engine RPM is under 82 %, then raise 0.4 in about 4 s; repeat with the raise in about 2 s and in about 1 s (this sizes the engine factor: how much more rotor RPM the same raise costs with the engines down, and how fast they come up behind a slow raise). **Go** if: written-step effect within 0.7 to 1.5 of the matrix **at 1 g and at 1.4 g**; total delay under 0.2 s; frame rate known. **No-go** returns to path C. (c) to (g) add about 10 minutes; none of them is a go or no-go by itself: (d) and (e) decide whether the airframe's part enters the expectation, (f) and (g) size `T_rpm`, `k_rpm` and `k_rpm_hi` (amendment 2a: `T_rpm`, `k_rpm` and the engine factor `eng_ref`, `eng_span`, `f_max`; no `k_rpm_hi`). **Amendment 3, 2026-12-04: flown, in two flights through the debug API, and a GO on every criterion** (1.13; `stage0-analysis.md`). Flown: (a) with the stick held, with today's law countering, with a stick going in with the raise at 275 km/h, and while sinking 5.5 m/s at 250 km/h; (b); (c) at 150 km/h, bank 42° to 45°, 1.37 to 1.43 g, the roll-in slowed with `heading_accel_cap_deg_s2` 2 and `t_roll` 6 (*superseded: "a steady 45° banked turn" at the card's 200 km/h, where today's law upset in the roll-in*); (d); (f); (g) twice, the second time ending at lift +0.35 at two paces and from two engine RPM. **Not flown: (e), the wind leg.** It blocks nothing; cards are flown in calm air until it is |
| **1 Hold and take** | The whole law (all of section 1 **as amended by 1.13**), floor as input, flag-gated. **Amendment 3:** the hand-back's fourth threshold (U73); the replay tool reading the debug API's steps; the bench tests (o4) to (o6), (u), (v), (w) | Take level at 150, 200, 250; hold 60 s each; take in a 20° bank; hand back; seat change. **Go**: held within 10 %, any wobble dies out, controls nearly still, nothing jumps at take or hand-back. **Before the card (amendment 2b, reframed 2026-12-04 by the user's *"plan how not to end up in abnormal case. Recovery from abnormal situations is out of scope"*):** toy test (o) is a stated go/no-go **on prevention**: replaying a sortie 15-like raise at 250 km/h, the new law (expected stick with the collective, paces, control-left line slowing the raise) keeps control left above 0.4 and the nose inside its limits, so the abnormal state is never reached. How the lowering would recover from it is not tested or planned around. A no-go comes back to the user before anything flies. **Amendment 2c:** the hand-back in an abnormal attitude or vortex ring state (U71) is built in this stage and tested on the bench (each threshold crossed once: hand-back in the same step, the urgent line said once); it is not flown on purpose. **Amendment 3 (U72, U74):** the measuring flight this stage waited on is flown, so nothing measured blocks the build or the card. **The bench gate is test (o4), run first:** the three pitch-ups of flight 1 replayed on the toy (a 40° break at 200 km/h, a climb commanded at 275 km/h, a take in the hand-back state), then (o1), (o2) and (o5). The yaw-rate hand-back is tested on the bench with the other three (test (v)). The card is flown in the Stage 0 mission (the level angle of attack table is that aircraft's), in calm air; it adds one reading, not a go or no-go: the bank overshoot on the take in a 20° bank |
| **2 Single changes** | Tuning from card 1 only | Height ±100 m, speed 150 ↔ 250, heading 30° and 90°, one at a time, at 150 to 250. A lowering from level at 250, and (amendment 1) a level-off out of an 8 m/s climb at 200. **Go**: S-shaped, no nose kick on a raise or a lowering, ball near centre, 100 km/h in about 20 to 22 s (amendment 2: the nose takes about 3 s to get there), 8 m/s, the nose never asked faster than 6 °/s, the collective never faster than 0.4 /s and at about 0.2 /s in a height change flown alone (amendment 2a; superseded: "never faster than 0.2 /s"). Amendment 2a also reads the replay tool's table of stick movements by size against the pilot's (1.12): watched, not a go or no-go, unless asked changes move the stick faster than 0.66 /s. **Amendment 3** adds three readings, watched: the bank's overshoot in the 30° and 90° heading changes (under 3°; today's law went 10.5° past at 31 °/s); the ball on a raise at 250 km/h (the pedal with the collective may be up to 0.16 per 1.0 short there); the nose on a raise begun while sinking (the expectation turns round 4.5° above the level angle of attack, a first cut). Same mission as Stage 0 |
| **3 Together** | Sharing and pace exercised | Vignette B (three commands 2 s apart); a reversal mid-climb; held 250 with "altitude 500" (speed may sag 25 km/h and returns); turn, climb and acceleration at full collective (amendment 2: reached gradually; the rotor RPM stays at or above 88 % and the raise eases before it gets there). **Amendment 3:** test (o4) is run again before this card with the values cards 1 and 2 tuned; the turn with a climb at full collective reads the highest collective, the pitch rate and control left. In a full-power climb at 200 to 250 km/h the rotor rests at 89.2 to 89.5 % (measured), so the rotor line setting the top of the collective there is expected, not a fault |
| **4 Ground** | Ground ahead and radar altitude following as inputs. Amendment 2a: before the card, the recorded terrain profiles are replayed with the 0.4 /s pace and with the engine factor at 78.5 % engine RPM | Today's terrain rows: floor, look-ahead, the 10 % rule, early climb, "altitude 50", late ridge; then vignette A. Amendment 2a adds one row: a descent of 10 s or more with the collective low, toward rising ground, so that the climb the ground needs begins with the engines spooled down. **Amendment 9 (1.19):** the build is D9-1 to D9-7. *Superseded 2026-12-06 (amendment 9): "the recorded terrain profiles are replayed"*: no recorded profile with relief exists (1.19 (1)); toy profiles, the world model's ground on the card's legs and the card's own first leg take its place (1.19 (5)). The card is card 8, 1.19 (6): these rows laid on real ground off Polis, plus a height change near the floor |
| **5 Breaks** | The break pace and 40° | Breaks at 150, 200, 250, left and right, in a row; a low break at 250. **Amendment 3:** this is the card that enters the regime of 1.13 on purpose (1.3 g with the collective near the top from 200 km/h up). It is flown in that order, slowest first, the ordinary breaks above 500 m AGL (first cut: flight 1's upsets lost 80 to 210 m) and the low break last, and each break reads: the highest collective, the pitch rate, control left, the bank's overshoot. A break in which control left goes under 0.4 ends the card |
| **6 250 to 280** | The 280 bound everywhere | Hold 270; a take at 290; a raise at 270. **Amendment 3:** the raise at 270 km/h is the flown case of flight 2 (0.37 of forward stick per 1.0 going in with it); it reads the nose's largest movement, which with the stick held by hand at 0.33 per 1.0 was 0.9° in 3.8 s. **Amendment 13 (1.23):** the bound is built; the build is D13-1 and D13-2 (and D13-3 with U103) and tests (ce) to (cj); the card is card 11, 1.23 (5): 250, 260, then 270 km/h, the raise at 270 km/h after six other changes, a take at 290 km/h last |
| **6a SAU as stabiliser** (amendment 4; later, not built now) | Built only if a card still shows a swing at rest after 1.14's changes. Starts from the user's rule: a channel is on only while the law holds a reached, settled attitude; while it changes attitude on purpose the trimmer is held or the channel is off; H for a held heading only; a channel holds what it had at switch-on | Its own explore with the user and an investigator pass on the SAU first (1.14 (5), six open questions). No card is defined yet |
| **7 Slow flight and hover** | The `λ` content, yaw row, pedal authority, vortex ring; `min_take_ias_kmh` removed. **Amendment 14 (1.25):** today's law's slow-flight content behind λ; the yaw row is not built (Decision REVISED); the pedal line and the speed-up for control; `min_take_ias_kmh` kept for the take seam until card 12 part B, deleted in Stage 8. Build D14-1 to D14-12, tests (ck) to (cw) | Needs its own reference flight below 50 km/h first. Today's hover rows. Then `[[BL-B144]]` on top. **Amendment 14:** card 12, 1.25 (7): part A today's law as the reference, part B the one law on the same rows |
| **8 Removal** | Default flips, today's law and its tests deleted, the flag retired, the rule count redone | OL21 table re-flown row by row |

**2026-12-08, user (verbatim), on the stage order: *"take slow speed flight and hover before breaks. Breaks are
a special case of a turn, leave them after normal flight regime (including hover) is done."*** So the build order
after Stage 4 (and amendment 12) is: **6 (250 to 280), 7 (slow flight and hover), then 5 (breaks)**, then 6a if
needed, then 8. 6 is placed before 7 by the main loop as the remaining "normal regime" stage; the user named only
7 before 5. Stage numbers are kept, not renumbered. (Main-loop note.)

**Amendment 4, 2026-12-05: Stage 1 continues, and its card changes.** The values flight was not card 1; it was
a testing flight that found three values and two faults. Stage 1's build takes 1.14 (1) and (3), is reviewed
again, and then flies its card with Stage 2's heading changes read as well (1.14 (4) has the go). Stage 2's own
card then keeps height and speed changes and the lowering at 250 km/h. In Stage 2's row, "the bank's overshoot
in the 30° and 90° heading changes (under 3°)" is joined by 1.14 (4)'s numbers. The in-flight values aid on
`test/bl-b154-flight-values` (the `law KEY VALUE` command) is a testing aid and takes the light path; its list
gains `k_ball_pedal`, `rho_d_scale`, `lead_wait_from`, `gen_end_share` and `beta_rest_tau_s`.

**2026-12-06, user (verbatim), on card 5's take in a 20° bank (he held the bank and kept turning):** *"take in
bank: keep the bank, if it is over 4 deg. If bank <= +-4deg, level off. As it works with the main branch."* So
the take rule stands as built: both laws share `takeover_level_bank_deg` (`flight_control.lua`, 5.0 today) and
hold a bank at or over it, level one under it. The user's number was 4°, the code's 5°; answer (verbatim): *"keep 5 deg"*.
(Main-loop note.)

**2026-12-06, user (verbatim): *"Seat change has no effect unless coupled with Mode 2 change."*** So Stage 1's
card drops the seat change: in mode 1 he keeps flying across a seat swap; a seat change matters only together with
a change to mode 2, which is not this law's card. (Main-loop note, not an architect amendment.)

**Amendment 5, 2026-12-05: Stage 1 continues once more, and card 1 is flown again.** Card 1 found the turns'
last fault (the pedals and the bank follow behind at the roll-out, 1.15). Stage 1's build takes 1.15 (4), is
reviewed, and flies card 1 again with a 100 m height change and a 50 km/h speed change each way added, because
neither has flown on a card and U79 asks about all three. The go is 1.15 (6). The Reviewer runs on this
stage as on the others; performance, security, DoD and the merge stay once for the whole one-law change (user,
2026-12-04). The in-flight list gains `turn_ped_scale`, `turn_ped_lead_s`, `bank_lead_share`, `beta_rest_ball`
and `lift_wait_span_g`.

**Amendment 6, 2026-12-05: Stage 1 continues, and card 3 is height.** Card 2 passed turns, holds and speed
changes and failed its two height changes (1.16). Stage 1's build takes 1.16 (4), is reviewed, the plan is
checked, and card 3 flies height changes at 200 and at 250 km/h with a repeat of four turns (1.16 (8) has the
card and its go). The in-flight list gains `lead_height_m`, `lift_per_vs_scale` and `lift_ahead_s`; D5-6's
`lift_wait_span_g` was never built and is not on it. The Reviewer runs on this stage; performance, security, DoD
and the merge stay once for the whole one-law change (user, 2026-12-04).

**Amendment 7, 2026-12-06: Stage 1 continues, and card 5 closes Stages 1 and 2 if it passes.** Cards 3 and 4
met the go for height at every speed, for the lowering at 250 km/h, the level-off out of a full climb and the
speed changes' past and back. Left: the nose's heading at 150 km/h and the early nod (1.17), and Stage 1's three
takes, which need the user to fly the state (level at 150 and at 250 km/h, a 20° bank). Stage 1's build takes
1.17 (3), is reviewed, the plan is checked, and card 5 flies (1.17 (5) has the card and its go). The in-flight
list gains `accel_age_s` and `speed_trail_s`. The Reviewer runs on this stage; performance, security, DoD and the
merge stay once for the whole one-law change (user, 2026-12-04). **Parked by the user until normal cases fly
well, and not started here:** the user's own speed-up technique, the margin law and the flight modes.

**Amendment 8, 2026-12-06: Stage 3 continues, and card 7 closes it if it passes.** Card 5 met Stages 1 and
2 except three misses the user accepted (*"none of them are very important as long as the goal is reached"*).
Card 6 met Stage 3's go except the heading in a turn that ends during a speed change. The build takes 1.18 (3),
is reviewed, the plan is checked (per amendment and whole plan), and card 7 flies (1.18 (7) has the card and
its go). Nothing is added to the in-flight list. The Reviewer runs on this stage; performance, security, DoD
and the merge stay once for the whole one-law change (user, 2026-12-04).

**Amendment 9, 2026-12-06: Stage 4 is built, and card 8 flies it.** Card 7 closed Stage 3. Stage 4's build
takes 1.19 (3) once Diagram 11 is accepted (U88), is reviewed, the plan is checked (per amendment and whole
plan), and card 8 flies (1.19 (6) has the legs, the rows and the go). Stage 5 (breaks) follows; a break over
rising ground is on its card, not this one. The in-flight list gains `ground_ahead`, `ground_rise_share`,
`ground_rate_ahead_s` and `ground_need_lag_s`. The Reviewer runs on this stage; performance, security, DoD and
the merge stay once for the whole one-law change (user, 2026-12-04).

**Amendment 10, 2026-12-07: Stage 4 continues, and card 9 closes it if it passes.** Card 8 met rows 1 to 3;
rows 4 to 10 flew with the two faults of 1.20 and row 11 was not flown. The build takes 1.20 (3) once Diagram 12
is accepted and U94 to U96 are answered, in this order so each can be reviewed alone: D10-6 and D10-7 (stale
readings, the trim's gate), D10-4 and D10-5 (the pedals), D10-1 to D10-3 (ground). Test (bg)'s and (bl)'s
counterfactuals are go/no-go before anything flies. The plan is checked per amendment **and as a whole**
(amendments 9 and 10 meet in the height row, the speed goal flown and the slack table; amendments 5, 8 and 10
meet in the pedals and the sideslip at rest). Card 9 flies (1.20 (6)). The in-flight list gains `ground_perf`,
`perf_climb_rate_mps`, `perf_slow_accel_mps2`, `ground_slow_time_s`, `k_slip_pedal`, `k_slip_pedal_p`,
`cockpit_stale_s` and `stale_collective_max`. The Reviewer runs on this stage; performance, security, DoD and
the merge stay once for the whole one-law change (user, 2026-12-04).

*As built, 2026-12-07 (U94, U95 answered):* **D10-6 is parked** (U94: *"this is probably a Windows thing that
Player needs to handle, not Petrovich"*), so the build order is D10-7 without its "live readings" condition,
D10-4 and D10-5, D10-1 to D10-3, and test (bm) is not written. The in-flight list gains `ground_perf`,
`perf_slow_accel_mps2`, `ground_slow_time_s`, `slip_pedals` (new: the switch for D10-4, D10-5 and D10-7),
`k_slip_pedal` and `k_slip_pedal_p`; not `perf_climb_rate_mps` (U95 made it `climb_sane_max_mps`, a sane-values
ceiling, not a value to fly with) and not D10-6's two. Record: `implementation-stage1.md`, amendment 10.

**Amendment 10a, 2026-12-07:** one more build step before card 9, D10-8 (1.20 (8)): the learner in
`step_steered`, three profile values, tests (ap) and (aq) un-marked, the fourteen one-step cases restated, new
(bo). The Reviewer runs on it; plan-aligner checks 10a against U96 (a) and as a whole with amendments 5, 8 and
10 (the pedals and the sideslip at rest). Card 9's rows 0, 2 and 2b gain the read-outs of 1.20 (8g).

**Amendment 12a, 2026-12-08:** the build before card 10 is 1.22 (11): D12-8 and D12-9 first (one value, the
benches re-run at 135 km/h and every row that falls under its go reported before the card), then D12-10, then
D12-11, then the digest and the trace. Amendment 12's protections (D12-1 to D12-7) are parked and not part of
any stage. The Reviewer runs on it; plan-aligner checks 12a against the user's words of 2026-12-08 and as a
whole with amendments 9 and 10 (two bounds on one speed goal, and the climb's two ends). Card 10 is 1.22 (12).
The in-flight list gains `speed_lift`, `climb_by_speed`, `best_climb_kmh` and `lift_span_mps`.

**Amendment 13, 2026-12-08: Stage 6 is a small build and card 11.** Card 10 closed amendment 12a. The build is
1.23 (3): D13-1 with (ce), (cf), (ci); (cg), (ch); D13-2; D13-3 with (cj) only if U103 says so. The Reviewer
runs on it; plan-aligner checks 1.23 against OL15 and as a whole with amendment 12a. Card 11 is 1.23 (5), with
its guard. Stage 7 (slow flight and hover) follows, then Stage 5. Nothing is added to the in-flight list.
Performance, security, DoD and the merge stay once for the whole one-law change (user, 2026-12-04).

**Amendment 17, 2026-12-15: Stage 8, and card 14.** Cards 12 and 13 closed Stages 7 and 5; Stage 6a was not
triggered (no swing at rest on either card). Row 8's build is 1.28 (5), eleven small commits behind one bench
gate: the one law's control writes through the whole frame loop, recorded before the first deletion and bit
for bit after each commit. Row 8's card is **card 14**, 1.28 (6). *Superseded 2026-12-15 (amendment 17), for
the card only: "OL21 table re-flown row by row"*: the user narrowed OL21 on 2026-12-04 to three things that
must be kept, and cards 1 to 13 closed the other rows on the one law, so card 14 flies the take with no flag
file, those three, and the rows no card has flown (U115 asks). Then Performance, Security and DoD once for the
whole change, and the merge.

**Amendment 16, 2026-12-14: Stage 5 is built, and card 13 flies it.** Card 12 closed Stage 7. Row 5's
build ("the break pace and 40°") is already in the law; the build is 1.27 (3): the bench's base table
first, with the law unchanged ((de)); then D16-2 to D16-5 with (df) to (dl); D16-1; D16-6; the gate (dm)
before anything flies; D16-7 by the main loop. Row 5's card is **card 13**, 1.27 (6): amendment 3's order
and readings kept (slowest first, the highest collective, the pitch rate, control left, the bank's
overshoot; control left under 0.4 ends the card), the ordinary breaks at 600 m above ground, and added: a
break at 100 and at 280 km/h, breaks in a row and one reversed, a provoked power shortage, a break toward
rising ground, the low breaks, the user's own. Stage 6a if a card shows a swing at rest, then Stage 8.

**Measured first, and what blocks on it**

| Measurement | Blocks |
|---|---|
| The 250 and 270 to 280 collective-step flight (hand-flown, sinking included) | Stage 1's go; the collective column above 250; the answer to "does a prompt stick hold a raise" |
| Written steps on four controls at 150 and 250 | `W`, the lag alignment, the pedal's delay; Stage 1 |
| Frame rate and vibration in mode 1 | whether the angular rows must run every frame (the form allows it) |
| Slow-flight effect (reference flight below 50 km/h) | Stage 7 only |
| Raises at three paces, engines up and engines spooled down (amendment 2a; superseded: "Raises and lowerings at three paces, and one deceleration holding height") | the sizes of `T_rpm`, `k_rpm` and the engine factor (superseded: `k_rpm_hi`); blocks nothing (the first cuts fly), but Stage 4's card waits for (g). *Removed 2026-12-04 (amendment 2): the row "Rotor RPM calibration", which is confirmed (x 110, 2026-11-25)* |
| Written cyclic steps at 1.4 g (amendment 1) | whether the load term is kept; Stage 1 |
| Stick-held lowerings from level and from a climb, 150 to 250 (amendment 1) | whether the airframe's part enters the expectation; blocks nothing (Stage 2 flies without it) |
| Angle of attack in a set wind (amendment 1) | whether the expectation may use the angle of attack in wind; until then its weight is as designed and the card is flown in calm air |
| Which point the exported velocity refers to (amendment 1) | **nothing**: unknown, and under 1 m/s of difference at the rates met (1.0). Not measured |

**Amendment 3, 2026-12-04: where each row stands.** Measured, and nothing blocks on them any more: the
collective-step flight at 250 and 270 to 280 km/h (stick held, countering, and going in with the raise; sinking
at 250 km/h); the written steps at 150 and 250 km/h and at 1.4 g; frame rate and delay; the raises at three paces
with the engines up and spooled down; the stick-held lowerings. **Still not measured:** the angle of attack in a
set wind (blocks nothing; calm air until then); a raise from spooled-down engines to full collective (Stage 4's
card has it); the slow-flight effect and the pedal's effect (Stage 7). Vibration in the body rates in mode 1 was
not looked at separately; the step fits' remainders (R² 0.94 to 0.99 for the stick) leave little room for it.

### Affected Modules / Files

**Amendment 17 (1.28):** the inventory is 1.28 (1) and (2). `flight_control.lua` (today's law, the seam and
the collective-step aid out; the `"no_law"` refusal in), `flight_law_one.lua` (`slow` and `min_take_ias_kmh`
out, nothing else), `flight_profile.lua` (87 top-level values and 2 of `one_law` out), `debug_api.lua` (one
key out), `Export.lua` (`EXPORT_SCRIPT_VERSION`), `aircraft-layer/src/schema/flight_control.py` and
body-layer's `belief/flight_control.py` and `belief/flight_authority.py` (`law_kind` out, one wording),
`aircraft-layer/tools/replay_one_law.py`, `body-layer/tools/flight_test.py`, the tests of 1.28 (1),
`aircraft-layer/CLAUDE.md`, and with U116 body-layer's three tuning values, `config/defaults.toml` and
`aircraft-layer/src/api/server.py`'s bounds.

**Amendment 16 (1.27):** listed in 1.27 (7): `flight_law_one.lua` (new `M.break_spare`; `floor_in_force`,
`slack_targets`, `step_wanted`, the trace), `flight_control.lua` (shared code, the one law's path only:
`law_break_goal`'s optional IAS, the height re-aim at a break's end, `fc_break_stamp_alt`; today's law's
output unchanged), `flight_profile.lua` (four constants), `debug_api.lua`, the toy, the one-law tests and
the seam test, `tools/replay_one_law.py`, `body-layer/tools/flight_test.py` (testing aid). **Not touched:**
body-layer's rules and voice, the wire, today's law and its tests, world-model.

**Amendment 15 (1.26):** listed in 1.26 (6): `flight_control.lua` (the seam's seed, two lines; today's law
unchanged), `flight_law_one.lua`, `flight_profile.lua`, `debug_api.lua`, the toy, the one-law tests and the
seam test, `tools/replay_one_law.py`. **Not touched:** body-layer, the wire, the pedal-stop learner.

**Amendment 14 (1.25):** listed in 1.25 (8): `flight_law_one.lua`, `flight_profile.lua`, `flight_control.lua`
(the speed goal's mirror only; today's law unchanged), `debug_api.lua`, the toy and the one-law tests,
`tools/replay_one_law.py`, body-layer `flight_authority.py` and `tools/flight_test.py`. **Not touched:** the
wire, the stops' sequences, the hover words.

**Amendment 13 (1.23):** `flight_law_one.lua` (new pure function `M.speed_goal_bounded`, read by
`step_references`, `init_at_take` and the `in_band_speed` line; trace field `ol_goal_spd`),
`tests/test_flight_law_one_lua.py` (tests (ce) to (ci)), `tools/replay_one_law.py` (the new field),
`plans/flight-law-one-law/bench/stage6_toy.lua` (kept). With U103 yes: body-layer
`src/belief/flight_authority.py` (`decide_carried_value_speech`, `TAKE_OVER_CAP_SAID_KMH` through `tuning.py`),
`config/defaults.toml` (generated), its test (cj). **Not touched:** `flight_profile.lua` (no new value),
`debug_api.lua`, today's law and its unbounded take, the wire.

**Amendment 12a (1.22 (8) to (13)):** `flight_law_one.lua` (new pure functions `M.speed_lift` and
`M.climb_open`; `step_references`: D9-6 reads `best_climb_kmh`, the floor of D12-10 after it, `open` on D10-1's
upper rate; trace fields `ol_lift_w`, `ol_lift`, `ol_open`), `flight_profile.lua` (`one_law`: `best_climb_kmh`,
`lift_span_mps`, `speed_lift`, `climb_by_speed`; `one_law.speed_give_floor_kmh` removed), `debug_api.lua` (the
four names), `tests/test_flight_law_one_lua.py` (tests (bx) to (cd); (bb) and (bg) re-pinned by name),
`tools/replay_one_law.py`, `aircraft-layer/CLAUDE.md`, `plans/flight-law-one-law/bench/floor_135.py` (kept).
**Not touched:** today's law and its own `speed_give_floor_kmh`, body-layer, the wire. **Not built:** everything
1.22 (5) lists for the parked protections.

**Amendment 10a (1.20 (8)):** `flight_law_one.lua` (new pure function `M.ball_per_deg`; `M.beta_at_rest`: the
ball's own condition made the caller's choice; `step_steered`: D10-8 and the ball's live count; `init_at_take`:
`ball_seen`, `ball_age`; trace field `ol_ball_deg`), `flight_profile.lua` (`ball_per_deg_k`,
`beta_rest_rate_deg_s`, `beta_rest_ball_live_s`), `tests/test_flight_law_one_lua.py` ((ap), (aq), the restated
one-step cases, (bo)), `aircraft-layer/CLAUDE.md` (one sentence under amendment 10). `debug_api.lua`, the toy and
`tools/replay_one_law.py` (it already prints the trim per hold): no change.
*As built, 2026-12-07:* as listed, plus `Export.lua` and the collector's expected version `2026-12-07d`, and
(bl)'s `cyc` printing the trim's range for (bo) (4). (bo) (7) pins `ball_per_deg_k` 0 and `slip_pedals` 0 on a
second scenario with the pedal-moved nose (`_DIGEST10A`), because (bd)'s has no sideslip and cannot tell D10-8
from amendment 10. Record: `implementation-stage1.md`, amendment 10a.

**Amendment 10 (1.20):** `flight_law_one.lua` (new pure functions `M.ground_climb`, `M.slow_pace`,
`M.cockpit_stale`; `step_references`: the height row's upper rate and `goal_rate`'s bound, the speed plan's
deceleration bound; `slack_targets`: D10-3's row; `step_pedal_pre`: D10-5, the ball as fallback;
`step_steered` and `M.beta_at_rest`: D10-7's gate; `read_inputs` and the solve's `base`: D10-6;
`collective_rates`: the stale bound; `init_at_take`: `slip_p`, `stale_s` and the last readings; trace fields
`ol_perf_h`, `ol_perf_v`, `ol_climb_top`, `ol_slow_pace`, `ol_slip_p`, `ol_stale`), `flight_profile.lua`
(`one_law`: the values of 1.20 (3), `rho_d_table`), `debug_api.lua` (the eight names on the in-flight list),
`tests/one_law_toy.lua` (a recorded ground profile, a speed that lends height when it slows, the ball of 1.20
(2b), cockpit readings that can be held still), `tests/test_flight_law_one_lua.py` (tests (bf) to (bn)),
`tools/replay_one_law.py` (prints the new fields), `plans/flight-law-one-law/bench/ground_perf.py` and
`yaw_collective.py` (kept). **Not touched:** today's law in `flight_control.lua` (it reads the same cockpit
values and has the same exposure to a still ball; Risks), the estimator, the relay, body-layer, the collector.
*As built (D10-6 parked, U94): no `M.cockpit_stale`, `stale_s`, stale bound, `ol_stale` or held cockpit readings
in the toy, and no (bm). Added: `M.slip_on`, `M.slip_pedal`, `M.slip_off`, `M.ground_perf_on`; the switch
`slip_pedals` and `rho_d_table_ball` in the profile; six in-flight names (`ground_perf`, `perf_slow_accel_mps2`,
`ground_slow_time_s`, `slip_pedals`, `k_slip_pedal`, `k_slip_pedal_p`); the toy's `ball_c` and
`T.CARD8B_ROW10`; `Export.lua` and the collector's expected version `2026-12-07c`.*

**Amendment 9 (1.19):** `flight_law_one.lua` (new pure functions `M.track_points`, `M.ground_line`,
`M.need_ahead`, `M.speed_allowed`, `M.ground_mode`; `step_references`: the frame wanted, the goal and its rate,
the narrowed row, D9-7's line, the speed goal flown; `step_wanted`: the need; `init_at_take`: nothing new is
stored there beyond what it already builds; trace fields `ol_ground`, `ol_gline`, `ol_gdatum`, `ol_grate`,
`ol_tf`, `ol_need_now`, `ol_need_ahead`, `ol_v_allow`, `ol_gpts`), `flight_profile.lua` (`one_law`:
`ground_ahead`, `ground_rise_share`, `ground_rate_ahead_s`, `ground_need_lag_s`, each with range and source),
`debug_api.lua` (the four names on the in-flight list), `tests/one_law_toy.lua` (ground under the toy, the
grid as `run_active_frame` builds it, a speed that lends height when it slows),
`tests/test_flight_law_one_lua.py` (tests (ax) to (bd)), `tools/replay_one_law.py` and its test (the ground
field, test (be)), `plans/flight-law-one-law/bench/ground_line.py` (kept). **Not touched:**
`flight_control.lua`'s terrain relay, projection and helpers, today's law, and everything in body-layer and in
the collector (U92 is a value in the user's `tuning.toml`, not code). If `measured.terrain`'s third element or
the heading the projection used turns out not to reach the one law at the seam, that is reported, not worked
around.

**Amendment 8 (1.18):** `flight_law_one.lua` (new `M.beta_rest_fn(ias_kmh, cfg)` beside `M.lift_per_vs`, the
same shape; `init_at_take`: the trim at a take, D8-3; `step_steered`: the function each step, the trim through
the gate, `beta_rest` as their sum; the trace field `ol_beta_trim`), `flight_profile.lua` (`one_law`:
`beta_rest_a`, `beta_rest_b`, `beta_rest_v_lo_kmh`, `beta_rest_v_hi_kmh`, and the comment block above
`beta_max_deg`), `tests/one_law_toy.lua` (`yaw.rest_of`, `yaw.beta0`, off by default),
`tests/test_flight_law_one_lua.py` (tests (at) to (aw); the four places that write `st.beta_rest` directly
write the trim instead; `test_a_take_starts_the_sideslip_at_rest_at_the_sideslip` becomes the take at rest),
`tools/replay_one_law.py` and its test (the nose's distance from the heading after each speed change and
roll-out; the trim per hold), `aircraft-layer/CLAUDE.md` (the one-law paragraph). `debug_api.lua` is not
changed (no new in-flight name). `flight_control.lua`, today's law and body-layer are not touched.
`plans/flight-law-one-law/bench/`: `rest_sideslip_fit.py`, `rest_sideslip_speed.lua` and
`candidate-amendment8.diff` are this pass's scratch, kept as the record; the diff is not the implementation
(it carries a `beta_take_mode` switch for the bench's comparison, which the build does not have).
`bench/rest_sideslip.lua` (amendment 7) writes `st.beta_rest` and stays as the record of that pass; it reads
right only against the law of 1.17.

**Amendment 7 (1.17):** `flight_law_one.lua` (`M.direction`: the nose of the acceleration's moment;
`step_wanted`: the expected lag off the speed correction; `init_at_take` and `step_steered`: no bound on the
sideslip at rest; the trace field `ol_spd_trail`), `flight_profile.lua` (`one_law`: `accel_age_s`,
`speed_trail_s` in; `beta_rest_max_deg` out; `beta_max_deg` 20), `debug_api.lua` (`ONE_LAW_KEYS`: the two new
names with their ranges), `tests/test_flight_law_one_lua.py` (tests (ap) to (as)), `tools/replay_one_law.py` and
its test (the early nod per speed change), `aircraft-layer/CLAUDE.md` (the one-law paragraph). The toy is not
changed. `flight_control.lua`, today's law and body-layer are not touched. `plans/flight-law-one-law/bench/`:
`speed_nod.lua`, `rest_sideslip.lua`, `accel_age_fit.py` and `candidate-amendment7.diff` are this pass's
scratch, kept as the record; the diff is not the implementation.

**Amendment 6 (1.16):** `flight_law_one.lua` (the lower collective bound; the height clock's input; the lift
row's error), `flight_profile.lua` (`one_law`: `lead_height_m`, `lift_per_vs_table`, `lift_per_vs_scale`,
`lift_ahead_s` in; `lead_height_rate_mps` out; `routine_collective_min` untouched), `debug_api.lua`
(`ONE_LAW_KEYS`), `tests/one_law_toy.lua` (`lift_per_vs`), `tests/test_flight_law_one_lua.py`,
`tools/replay_one_law.py` and its test, `aircraft-layer/CLAUDE.md` (the one-law paragraph), `Export.lua`'s
version string. Today's law and `flight_control.lua` are not touched.

- `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua` — new: the law.
- `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` — the flag read, the kind chosen at take, dispatch of the
  three functions, estimator additions, trace and status fields, the helper table. Today's law untouched until Stage 8.
  Amendment 2: the rotor RPM's rate joins the estimator additions, and the stale calibration comment at
  `read_rotor_rpm_pct` is corrected in Stage 0 (a comment only). Amendment 2a: the estimator already carries
  `engine_rpm_pct` and `engine_rpm_valid`; the new law reads both (today's law reads only the first) through the
  common 3-step box, and both go in the trace with the engine factor.
- `aircraft-layer/dcs-export/Petrobrain/flight_profile.lua` — the `one_law` block.
- `aircraft-layer/dcs-export/Export.lua` — load the new module.
- `aircraft-layer/tests/` — new test files for the new law; the syntax, local-order and digest tests extended.
- `aircraft-layer/tools/` — new directory: the replay tool (a development tool, outside the test suite).
- `aircraft-layer/CLAUDE.md`, `body-layer/ROADMAP/BL-B154.md` — currency, per stage.
- `body-layer/src/belief/flight_authority.py` — only if U66 is accepted: a speed command under 100 km/h is refused
  with the existing "Unable" family of lines while the status line reports `law=one`. Removed again in Stage 7.
- **Amendment 3 (Stage 1's build):** `flight_law_one.lua` carries the hand-back's four thresholds and the
  yaw-rate count, and hands back through the existing `release_take(reason)` in `flight_control.lua` with a new
  reason per threshold (the urgent line is the existing one; whether a new reason needs a row in
  `flight_authority.py`'s reason-to-speech handling is checked by the Implementer by grep, not assumed here).
  `flight_profile.lua`'s `one_law` block takes the constants as 1.13 has them. `aircraft-layer/tools/
  replay_one_law.py` reads the debug API's step fields and traces without a `kind` field. The toy plant in
  `aircraft-layer/tests/` gets the collective-dependent unstable nose term of test (o4) and nothing else new.
  The estimator (`flight_signals.lua`) is not changed. In the profile's existing `one_law` block `lag_steps.roll`
  goes from 0 to 2 and the comments beside `filter_n`, `load_box_n` and `lag_steps` take the measured times.

- **Amendment 4 (Stage 1, continued):** `flight_law_one.lua`: the floor's `a_lo`; the stop-distance generator
  (no switch); `k_rate_pitch`; the heading reference's `wait` in place of `lead_bound_value`; the steered heading
  and `beta_rest`; its own ball pace and the expected pedal's scale; the new trace fields.
  `flight_control.lua`: `read_measured` hands over the sideslip (the estimator already exports it as `aoss` in
  the trace), checked finite there, and the replay path gets the same field. `flight_profile.lua`: the new
  `one_law` values of 1.14. `aircraft-layer/tests/one_law_toy.lua`: an optional nose (off by default), for test
  (aa) only. `aircraft-layer/tools/replay_one_law.py`: reads the sideslip and the new trace fields.
  `plans/flight-law-one-law/bench/`: `turns.lua` and `heading_candidate.py` are this pass's scratch, kept as the
  record; they are not the implementation. Nothing in body-layer changes.

- **Amendment 5 (Stage 1, continued again):** `flight_law_one.lua`: the turn's pedal (D5-1) in the pedals'
  movement and at the take; the bank's lead in the wanted roll rate (D5-2); the two further conditions on the
  sideslip at rest (D5-3); the lift left in the speed plan's clock (D5-6, only past its gate); the three trace
  fields. `flight_profile.lua`: `k_turn_table`, `turn_ped_lead_s`, `turn_ped_scale`, `turn_ped_max`,
  `bank_lead_share`, `beta_rest_ball`, `lift_wait_span_g`, and two values of `rho_d_table` (D5-4).
  `debug_api.lua`: the five names on `ONE_LAW_KEYS` with their ranges. `aircraft-layer/tests/one_law_toy.lua`:
  the fitted nose as a second option, and lift that falls with the rotor RPM as an option (both off by
  default). `aircraft-layer/tools/replay_one_law.py`: the achieved-over-asked line (D5-5) and the new fields.
  `flight_control.lua` and today's law are not touched. Nothing in body-layer changes.
  `plans/flight-law-one-law/bench/`: `pedal_lead.lua`, `yaw_fit.py`, `height_lag.py` and
  `candidate-amendment5.diff` are this pass's scratch, kept as the record; the diff shows D5-1 to D5-3 as they
  were benched (without `turn_ped_scale`) and is not the implementation.

### Implementation Plan

1. Stage 0: seam, signals, trace, tools; digest proves no change. Measurement card. **Done 2026-12-04: built,
   flown twice, a go (amendment 3).**
2. Stage 1: the whole law behind the flag; unit, off-value and "gone" tests; replay over all logs; card 1.
   **Amendment 3, the order inside Stage 1:** (a) the law with the constants of 1.13, and its unit tests;
   (b) the toy's unstable term and **test (o4) first**, then (o1), (o2), (o5); a case that does not pass stops
   the stage and goes to the user with its numbers, untuned; (c) the hand-back and test (v); (d) the remaining
   tests, (o3), (o6), (u), (w) among them; (e) the replay tool's change and check (x); (f) the replay over all
   logs; (g) the card, in the Stage 0 mission. **Nothing measured blocks any of it.** U75 is open and does not
   block: its recommended answer is the plan's present values.
3. Stages 2 to 6: one card each; changes between cards are values and the inputs named in the stage table.
4. Stage 7: slow flight, after its own explore and reference flight.
5. Stage 8: removal.

**Amendment 4, the order of Stage 1's continuation:** (a) the three flown changes as committed law, with their
guards, and the existing bench cases re-based on 1.5 /s; tests (y) and (z); (b) D4-1 and test (ab); (c) D4-2,
the toy's optional nose and test (aa); (d) D4-3's two values and D4-4's trace fields; (e) test (ac); (f) the
bench gate (o4) again; (g) the replay over the values flight's trace as a smoke run. A case that does not pass
stops the stage and comes to the user with its numbers, untuned, as before. Then the Reviewer, then the card.

**Amendment 5, the order of this continuation:** (a) D5-5's reading on the toy, before anything else is
changed, and test (ag) with the number it gives; (b) the toy's fitted nose and test (ad)'s counterfactual (the
law of 1.14 must go more than 4° past on it); (c) D5-1 and test (ae); (d) D5-2 and test (af); (e) D5-3 and
test (ah); (f) D5-4's two values; (g) test (ad) whole, and (aa), (ab), (u) and the bench gate (o4) again;
(h) the toy's lift option and D5-6's gate, then D5-6 and test (ai) only if the gate shows the fault; (i) the
trace fields, the in-flight names, the replay tool's line; (j) the replay over card 1's trace as a smoke run
(rows after the last time reset only). A case that does not pass stops the stage and comes to the user with
its numbers, untuned. Then the Reviewer, then the plan check, then card 1 again.

**Amendment 6, the order of this continuation:** (a) D6-4, the toy's loss, off, and test (aj) with the law
unchanged: it must go more than 2.5 m past with the loss at 0.5 /s, or the build stops and reports; (b) D6-3
and test (ao), then (ak); (c) D6-2 and tests (an), (al), and the height case of the "too far ahead" test
rewritten; (d) D6-1 and test (am), with today's law's digest read again; (e) the toy's loss on by default, the
whole bench run, (ag) and (o5)'s climb re-based as 1.16 (7) says, and any other case that moves brought back
with its numbers, untuned; (f) the trace fields, the in-flight names, the replay tool's lines; (g) the replay
over card 2's trace as a smoke run. Then the Reviewer, then the plan check, then card 3.

**Amendment 7, the order of this continuation:** (a) test (ar)'s counterfactual first, with the law unchanged:
the toy must nod more than 1.2° on 150 → 250 km/h, or the build stops and reports; (b) D7-2 and D7-3, each
with its off value, and tests (as), (ar); (c) D7-1 and tests (ap), (aq), with (aa), (ah) and the take cases run
again (they read the sideslip at rest); (d) the whole bench: a case that moves comes back with its numbers,
untuned (the candidate moved none); (e) the trace field, the two in-flight names, the replay tool's line;
(f) the replay over card 4's trace as a smoke run: it must print 2.1° to 2.2° of early nod for both speed-ups.
Then the Reviewer, then the plan check (per amendment and whole plan), then card 5.

**Amendment 8, the order of this continuation:** (a) the toy's two options, and test (au)'s counterfactual
first, with the law unchanged: on a toy whose sideslip at rest follows its speed the nose must be more than 3°
off after 150 → 250 km/h and more than 5° past after the turn with a speed-up, or the build stops and reports;
(b) D8-1 and D8-2 with the take still measuring, and tests (at), (au), (av): at this point, with
`beta_rest_a` and `beta_rest_b` at 0, every existing case must read what it read before; (c) D8-3 and test
(aw), **only once U87 is answered** (if the answer is "as today", the take keeps measuring and (aw) is its
first half); (d) the whole bench: a case that moves comes back with its numbers, untuned; (e) the trace field
and the replay tool's lines; (f) the replay over card 6's trace as a smoke run: it must print 8° to 10° for the
nose after the roll-out of rows 1 and 4 as flown. Then the Reviewer, then the plan check (per amendment and
whole plan), then card 7.

**Amendment 9, the order of this stage:** (a) the toy's ground, and the two counterfactuals first with the law
unchanged: test (ay) must read under 80 m on the 30 m rise and test (bb) under 20 m on the 15 % flank, or the
build stops and reports, because a toy that does not show the faults cannot show the cure; (b) D9-7 alone and
test (bc): no existing height case moves; (c) D9-1, D9-2, D9-3, D9-4 behind `ground_ahead`, tests (ax), (ay),
(az); (d) D9-5 and test (ba), with the half-pace case; (e) D9-6 and test (bb), **only as U90 and U91 are
answered** (answered "no": the function is not built and (bb) keeps its counterfactual as an xfail that names
the gap); (f) the whole bench, test (bd), flag off and on; (g) the trace fields, the in-flight names, the
replay tool and test (be); (h) `bench/ground_line.py store` run once more for the three legs, as a smoke
reading before the card. Then the Reviewer, then the plan check (per amendment and whole plan), then card 8.

### Co-moving Fields

**Amendment 17 (1.28 (4)):** step 6a's trigger does not fire. One co-moving field, `fc_law_kind`, is removed
at its 5 reset sites, its one set and its 8 readers; the other fields reset beside `fc_law` keep every reset.

**Amendment 16 (1.27 (4)):** step 6a's trigger fires for the break marker (written by a command, cleared
inside when the heading is in band): the bank limit, the heading row, the slack row, the floor in force and
now two goal writes follow it. One new stored value, `fc_break_stamp_alt` in `flight_control.lua`; no new
field in the law's state. The table, built from the grepped writers, is in 1.27 (4).

**Amendment 15 (1.26 (3)):** no new state field. The rows of 1.25 (4) that change (the `yaw_out` clock's two
thresholds, `pedal_binding`'s reach into the lift share) are in 1.26 (3).

**Amendment 14 (1.25 (4)):** the speed-up for control is the one place the law changes a goal the player set;
its table (the law's speed goal, `desired.ias_kmh`, body-layer's mirror, `pedal_binding`, the stops' switch) is
in 1.25 (4), built from the writers of the speed goal.

Built from the construction sites of the law state (`grep -n 'fc_law = '`: take 5791, goal apply 5280 and 5835,
update 5928, and the clears at 5481, 5662, 6066, 6093, 6396) and of `fc_mode`.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `fc_law_kind` (new) | internal, at take | take | set once from the flag and the take speed; never changes while `fc_law ~= nil` |
| `fc_law` (state shape differs by kind) | internal | take | built by the `init_at_take` of `fc_law_kind`, never the other |
| `fc_law`, `fc_law_kind`, `fc_law_last_update_t` | internal | every clear (release, reset, stop, re-arm: five sites) | all three cleared together; a state of one kind is never passed to the other kind's `update` or `outputs` |
| goal fields (`hdg_mode`, heading, `alt_goal_m`, `alt_goal_ref`, `speed_goal_mps`, `rate_override_deg_s`) | external (commands, via `law_apply_goal`) | any command | names and meaning identical in both kinds; the new law's references `(x_ref, v_ref, a_ref)` are **not** rebuilt, only `x_goal` moves |
| `rate_override_deg_s` (break marker) | external; cleared internally in band | break begins, break ends | the pace row and the bank limit both follow it in the same step; no third field records "in a break" |
| `alt_goal_ref` (agl or baro) | external | a height command changes the frame | the height reference is re-expressed in the new frame at the same height, rate and acceleration |
| terrain hold-or-follow mode | internal (terrain helper) | hold ↔ follow | only the height goal and `goal_rate` change; no control bound, pace or slack reads the mode. *Amendment 9: written out per field below* |
| references at take | internal | take, unpark take with a seed | start at measured value, rate, acceleration; a seeded goal sets `x_goal` only |
| pedal stops, write offset | internal (output stage) | every step | shared by both kinds; the new law reads them, never writes them |
| lagged collective `x_c` (amendment 1) | internal | take, unpark take | starts at the measured collective, so the expectation is zero at a take and nothing moves; built in the same place as the references, never in a second construction site |
| lagged collective `x_c` | internal | a step with a non-finite collective reading | holds its value (no movement expected from a reading that is missing) |
| collective ceiling from control left, `pace` (amendment 1) | internal | take | ceiling starts at the measured collective plus the free rate's step, pace at `clamp(left / left_pace)` of the first step: both are functions of the present `left`, with no stored mode to carry. *Superseded 2026-12-04 (amendment 2), the two rows below* |
| collective bounds `up_rate`, `down_rate`, `c_ceiling` (amendment 2) | internal | every step | computed from the present lines; **not stored**, so there is nothing to carry or to reset |
| `pace` (amendment 2: now stored, because its fall is bounded) | internal | take, unpark take | starts at `clamp(left / left_pace, pace_min, 1)` of the first step; afterwards moves by at most 2.0 per second down and 0.5 per second up |
| slack values (amendment 2: stored, because they ramp) | internal | take; a change ends; `a_need` binds or releases; break begins or ends | at a take they start at the table's values for the state at the take; at every other transition they move toward the table's value at 2.0 per second and are never rebuilt |
| wanted rates `theta_dot*`, `phi_dot*` (amendment 2: stored, because their change is bounded) | internal | take, unpark take | start at the measured nose and bank rate (an inherited rate is not cut), then come inside ±6 °/s and ±20 °/s at 8 °/s² and 25 °/s² |
| wanted rates `theta_dot*`, `phi_dot*` | internal | break begins, break ends, a new command, a limit changes | carried, never rebuilt; only the target they chase moves |
| `rpm_rate` (amendment 2) | internal (shared estimator, runs before a take) | take; a gap in the RPM samples | with under 0.4 s of samples the rate is missing and the lines use the level alone; a non-finite level gives zero collective movement |

| engine factor (amendment 2a) | internal | every step | computed from the present engine RPM; **not stored**. An invalid or non-finite engine RPM gives no raise for that step and is never replaced by a stand-in |

Amendment 2a adds no stored value: the engine factor and the three lines are functions of the present readings, and
no bound on the stick's rate of change was taken (which would have needed a stored rate per control).

**Amendment 3 adds one stored value, the yaw-rate hand-back's count (U73).** The construction sites were grepped
again at `e171a8fc`, after Stage 0's build moved the lines (`grep -n 'fc_law = '`: take 5927, goal apply 5386 and
5977, update 6072, and the same five clears, now at 5587, 5782, 6251, 6279, 6585, each clearing `fc_law_kind` on
the next line). The count lives in the new law's state table, so it is built in the one `init_at_take` and goes
with `fc_law` at every clear. A threshold hand-back goes through the existing `release_take(reason)` (5777).

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| yaw-rate count, in seconds (amendment 3) | internal | take, unpark take | zero, whatever the yaw rate at the take: an inherited yaw rate gets its full 2.0 s |
| yaw-rate count | internal | every step | grows by the step's time while the yaw rate is beyond 40 °/s, zero the step it is not; a non-finite yaw rate leaves it as it is |
| yaw-rate count | internal | hand-back (any of the four thresholds, or "I have controls") | gone with `fc_law`; the next take starts at zero. Nothing outside the new law reads it |
| yaw-rate count | external commands | a new command, a break begins or ends, park, unpark without a take | untouched: no goal or mode change clears or restarts it |
| `fc_law_kind` | internal | hand-back by a threshold | cleared with `fc_law` and `fc_law_last_update_t`, as at every other clear; the hand-back goes through the existing release, not a sixth clear site |

The lift cell's cosines, the state factor and the step time counted in a pace are functions of the present
readings and are not stored.

All of the amendment 2 state is built in the one `init_at_take` of the new law. The new law's state table has no
second construction site, and the Stage 1 review greps `flight_law_one.lua` for one before it reads anything else.

**Amendment 4 adds two stored values and removes one write.** Construction sites grepped at `b6bbdeb2`
(`grep -n 'ref_hdg' aircraft-layer/dcs-export/Petrobrain/*.lua`): the heading reference is built once, in the
new law's `init_at_take` (line 897), advanced in one place (`step_references`, lines 1011 to 1017) and read in
two (lines 497 and 1042 to 1044). There is no second construction site, and `flight_control.lua` does not touch
it. `wait` is computed and used inside one step and is not stored.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| heading reference `(x_ref, v_ref, a_ref)` (amendment 4) | internal, the generator only | every step | no value of it is set from a measurement after the take; when it waits, all three keep their values and only its clock slows |
| heading reference | external (a new heading, a break, "turn", a held bank) | any command | carried, never rebuilt; only the goal or the row moves (unchanged) |
| `beta_rest` (new) | internal | take, unpark take | `clamp(sideslip, ±3°)`, so the steered heading is the nose's heading and the take moves nothing; with the sideslip missing at the take, zero and the steered heading is the nose's |
| `beta_rest` | internal | reference at rest and bank under 5° | follows the sideslip with 5 s, inside ±3° |
| `beta_rest` | internal | a turn, a break, a held bank; a step with the sideslip missing | holds its value |
| the kept sideslip offset and its age (new; for a missing sideslip) | internal | take | offset zero, age zero |
| the kept sideslip offset | internal | a step with the sideslip missing or non-finite | held for 0.5 s, then to zero at 2 °/s; a good reading takes over again at no more than 2 °/s, so the steered heading never steps |
| heading goal | internal | a turn with no end value settles (`turn_mode` ends) | set to the reference's value, which is in steered terms; at rest that is the nose's heading |
| in-band flag for heading | internal | every step | reads the nose's heading against the goal, as today; it does not read the steered heading |

**Amendment 5 adds one stored position and one value read a step late.** Construction sites grepped at
`a621321a` (`grep -n 'yaw_damp' aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`): the yaw damping's
stored position, which the turn's pedal copies in form, is built in `init_at_take` (lines 970 and 993) and
written in one place (`step_pedal_pre`, line 1209). The state table still has one construction site (line 874
on); `M.update` copies it whole. The lift left of D5-6 is the existing `dbg_n_av` and `dbg_n_star` of the last
step; the build gives it its own name so that a debug field is not a law input.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `turn_ped` (new; the turn's pedal as a position) | internal | take, unpark take | its value for the bank at the take with the roll rate zero, so the first step moves no pedal for it |
| `turn_ped` | internal | every step with bank and speed | recomputed; the pedals move by the difference from the stored value, and by nothing else for this term |
| `turn_ped` | internal | a step with the bank or the speed missing or non-finite | holds; no pedal movement from it; the next good step moves by the difference from the held value, inside the pedals' 0.8 /s |
| `turn_ped` | external (`turn_ped_scale` set in flight) | the step after | the difference is taken off by movement inside 0.8 /s, never as a step |
| `beta_rest` | internal | plan at rest, bank under 5°, **and** nose under 0.3 °/s, **and** ball within 0.01 of centre | follows the sideslip with 5 s, inside ±3° (amendment 5 narrows the row above) |
| `beta_rest` | internal | any of those four not true, or the ball or the turn rate missing | holds its value |
| lift left (new name for the last step's `n_av − n*`) | internal | take | missing, so the speed plan's clock is whole |
| lift left | internal | every step, after the sharing | set from that step's `n_av` and `n*`; missing when `n_av` is |
| speed plan `(x_ref, v_ref, a_ref)` | internal, the generator only | a step with the lift left under `lift_wait_span_g` | its clock slows; no value of it is set from a measurement (D4-1's rule, unchanged) |

**Amendment 6.** Construction sites grepped in `flight_law_one.lua`: the three clocks are built in one place
(`local wait = { spd = 1.0, h = 1.0, hdg = 1.0 }` in `step_references`) and are never stored on the state; the
height plan `ref_h` is built at the take, re-expressed at a change of frame, and stepped by `advance_reference`,
nowhere else. D6-2 and D6-3 add no stored field.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `wait.h` (derived each step, not stored) | internal | every step | computed from the plan's height and the measured height **in the same frame**; never from the vertical speed |
| `ref_h`, `ref_h_frame` | internal | a height command changes the frame (AGL ↔ barometric) | the gap the clock reads is the same before and after: the plan and the measured height change frame in the same step |
| `ref_h` | internal | take | starts at the measured height and vertical speed, so the gap is zero and the clock is whole |
| `lead_height_m`, `lift_per_vs_scale`, `lift_ahead_s` | external (the in-flight values aid) | a value changed in flight | in a hold nothing moves (the gap and the wanted acceleration are near zero); during a change the clock or the row's error may change at once, bounded by the collective's pace, so the card changes them only in a hold |
| the solver's lower collective bound | internal | every step | the travel stop and the pace only; no branch reads `routine_collective_min` in the one law |

**Amendment 7.** Construction sites grepped in `flight_law_one.lua`: `beta_rest` is written in two places only,
`init_at_take` (line 992) and `step_steered` (line 1113), and both carry the ±3° clamp that D7-1 removes; no
other site builds or resets it. D7-2 and D7-3 store nothing: both are computed in the step from fields that
already exist (`ref_spd`, the measured pitch rate). The rows above that say `clamp(sideslip, ±3°)` and "inside
±3°" are superseded:

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `beta_rest` | internal | take, unpark take | the sideslip as measured (inside its own ±20°), so the steered heading is the nose's heading and the take moves nothing, at any speed; with the sideslip missing, zero |
| `beta_rest` | internal | gate of D5-3 open | follows the sideslip with 5 s; no other bound |
| `beta_rest` | internal | gate shut, or a signal missing | holds its value |
| `accel_age_s`, `speed_trail_s` | external (the in-flight values aid) | a value changed in flight | in a hold nothing moves (the plan's acceleration and the pitch rate are near zero); during a speed change the asked acceleration steps by up to 0.3 /s × the trail, so the card changes them only in a hold |

**Amendment 8.** Construction sites grepped in `flight_law_one.lua`: `beta_rest` is written in `init_at_take`
(lines 1023 to 1026, and the state table at 1059) and in `step_steered` (line 1145), nowhere else; the step
works on `copy(state)` (line 1415), so a new field carries forward by itself. Outside the law, `st.beta_rest`
is written directly in `tests/test_flight_law_one_lua.py` (four places) and in `bench/rest_sideslip.lua`; after
this amendment a write to `beta_rest` alone is overwritten on the next step, so those write the trim. The
three `beta_rest` rows of amendment 7 above are superseded:

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `beta_fn` (new) | internal | every step with a finite speed | the function at that speed, the speed taken inside 150 to 320 km/h; so inside −1.80° to +7.08° |
| `beta_fn` | internal | a step with the speed missing or non-finite | holds its last value; the trim is not learnt on that step |
| `beta_fn` | internal | take with a good speed | the function at the take's speed |
| `beta_fn` | internal | take with no good speed | 0, and the trim is the whole measured sideslip (the take measures, as built); on the first good speed after it, the trim is lowered by the function's value in the same step, so `beta_rest` does not step |
| `beta_trim` (new) | internal | take, unpark take, the gate's conditions true on that step (ball within `beta_rest_ball` of its centre, nose under 0.3 °/s, bank under 5°) | sideslip − `beta_fn`, so the steered heading is the nose's heading and the take moves nothing |
| `beta_trim` | internal | take, unpark take, any of those not true or missing (D8-3, U87) | 0 |
| `beta_trim` | internal | take with the sideslip missing | 0, so `beta_rest` is the function alone; `beta_off` 0 and the steered heading the nose's, as built; the first good reading joins at the fade rate |
| `beta_trim` | internal | gate of D5-3 open and the speed good | follows sideslip − `beta_fn` with 5 s; no other bound |
| `beta_trim` | internal | gate shut, or a signal missing | holds its value |
| `beta_rest` | internal | every step, and the take | `beta_fn` + `beta_trim`, computed after both; written nowhere else |
| `beta_off`, `ref_hdg.x` | internal | take | `beta_off` = sideslip − `beta_rest` (zero when the take measures); the reference starts at nose + `beta_off`, the steered heading, so the heading error is zero on the take's step whichever way the trim started |
| `heading_goal_deg` | internal | take | the nose's heading, as built (U77); with the ball out the heading plan then flies from the steered heading to it |

**Amendment 9.** The trigger of step 6a fires: the height frame and the ground mode move together, one side
written by a command (`alt_goal_ref`, `alt_goal_m`, through the shared `law_apply_goal`) and the other by the
law. Construction sites grepped at `018961ca`: the one law's state is built in **one** place
(`M.init_at_take`, `flight_law_one.lua` 1081 to 1100: `tf_mode = "follow"`, `tf_offset = 0.0`,
`terrain_binding = false`, `terrain_return = false`, `ref_h`, `ref_h_frame`); every step works on
`copy(state)` (1478), so nothing is rebuilt; `flight_control.lua`'s `law_apply_goal` writes `tf_mode`,
`ground_ref_asl`, `tf_offset` and `h_ref` on a new height goal (1080 to 1085) and reads `tf_mode` and
`tf_offset` through `law_h_ref_agl` (961 to 966) on either law's state.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `alt_goal_ref`, `alt_goal_m` | external (command) | a new height goal | `tf_mode` is `"follow"` and `ground_ref_asl` is nil in the same step (shared code, as today); the plan is **not** rebuilt, only its goal moves |
| the frame wanted (not stored: a function of `alt_goal_ref` and of whether sea-level and radar height are valid) | internal | every step | `"baro"` (sea-level height) for a barometric goal and for an AGL goal with both readings valid; `"agl"` otherwise |
| `ref_h_frame` | internal | the frame wanted changes | re-expressed at the same height, rate and acceleration by the existing offset, in the step it changes; **compared against the frame wanted, never against `alt_goal_ref`**, or an AGL goal would be converted back every step |
| `ref_h_frame` | internal | a reading goes missing | no conversion without the offset: the plan holds where it stands (existing fallback); the ground line, the mode and D9-6 are all "missing" in that same step |
| `tf_mode` | internal (`M.ground_mode`); external reset by `law_apply_goal` | follow → hold | `ground_ref_asl` set to `E(0)` in the same step, so the goal does not move |
| `tf_mode` | internal | hold → follow (the line leaves the band; the need binds; the goal turns barometric; the band is 0; no ground line) | `ground_ref_asl` nil in the same step; only the goal and its rate change |
| `ground_ref_asl` | internal | every step in hold | unchanged; never read in follow |
| `tf_offset` | never by the one law | always | 0.0, because `law_h_ref_agl` subtracts it in hold on either law's state |
| `h_ref` | internal | every step | the plan as a height above the ground under him now (`ref_h.x − offset` in the sea-level frame), in hold and in follow alike; this is what `law_apply_goal` and the status line read |
| `height_goal_frame`, `height_meas` | internal | every step | the **commanded** frame: the AGL goal and the radar height for an AGL goal, whatever frame the plan flies. Read by the held-height slack and by `in_band_altitude`, both of which scale a band by the goal's size (10 % of 600 m of sea-level height would be 60 m) |
| the plan's own goal and measured height (new, not stored) | internal | every step | the plan's frame; read only by `advance_reference`, the clock and the corrections |
| `terrain_binding` | internal | every step | true only while `need_ahead` is the larger need and binds; read by nothing but the trace and `tf_mode`'s exit |
| `terrain_return` | never | always | false (V23 is gone in the one law) |
| `speed_goal_flown_mps` | internal | every step | the commanded speed inside its existing bounds, then D9-6's bound **(amendment 12a, 2026-12-08, 1.22 (8): the bound is 135 km/h, and D12-10's floor is applied after it, so the value is never under the commanded speed's own 100 km/h, never above the larger of the commanded speed and 135 km/h, and computed afresh every step with nothing stored; *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*, the two "100 km/h" that follow)** (as answered, U90 and U91, answered again 2026-12-07: never brought under 100 km/h by ground, and a commanded speed at or under 100 km/h never slowed; *Superseded 2026-12-07 (U90, U91 answered again)*: ~~140 km/h both times~~); `speed_goal_mps` itself is never written by ground, so the speed returns by itself and `in_band_speed` keeps reading the command |
| slack values | internal | the need ahead binds or releases | the same row as the floor's need today (height 0, the rest 1), reached at 2.0 per second |

`M.ground_line`, `M.need_ahead`, `M.speed_allowed` and the points turned to the track are functions of the
present readings and store nothing.

**Amendment 13 (1.23).** The speed goal is three values that must agree. Writers of the stored one, grepped
at `a97bf591` (`speed_goal_mps`): the one law's `init_at_take`, and `law_apply_goal` in `flight_control.lua`
(shared; a spoken goal and the break's speed goal arrive through it). The take's seed (the unpark's carried
speed, already bounded where it is built, or a speed spoken with the take) enters `init_at_take`. No other site.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `speed_goal_mps` (stored) | internal at the take; external through `law_apply_goal` | a take above 280 km/h | D13-1: the bounded value, 280 km/h. A goal applied later may be stored above the bound (body-layer bounds what is spoken; the debug API need not); every reader goes through `M.speed_goal_bounded` |
| `speed_goal_flown_mps` | internal | every step | never above `limits.max_ias_kmh`; the bounded stored goal, then D9-6 and D12-10, which cannot pass it |
| `ref_spd` (the speed plan) | internal | a take above 280 km/h; the limit lowered in flight | starts at the speed flown and is never set to the goal: it reaches the bound by its own S-curve, so no control steps |
| `in_band_speed` | internal | every step | measured against the bounded stored goal, not the stored one and not the goal flown for ground |

**Amendment 10.** The trigger of step 6a fires for the stale state: it is written by the law, it moves together
with what the solve, the pedals, the trim and the collective's bound read, and two values that act on the same
paths are written from outside (the in-flight list). Construction sites grepped at `5c7dc821`: the one law's
state is still built in **one** place (`M.init_at_take`, `flight_law_one.lua` 1206; the take's pedal positions
`yaw_damp` and `turn_ped` at 1343 and 1346), every step works on `copy(state)` (1816), and `flight_control.lua`
calls the take at one site (5952). D10-1 to D10-3 store nothing: the climb bound, the slowing pace and the slack
row are functions of the present ground and speeds.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `slip_p` (new; D10-5's proportional pedal as a position) | internal | take, unpark take | its value for the sideslip off rest at the take, so the first step moves no pedal for it (as `turn_ped` and `yaw_damp` are built, in the same place) |
| `slip_p` | internal | every step with a good sideslip | recomputed; the pedals move by the difference from the stored value and by nothing else for this term |
| `slip_p` | internal | a step with the sideslip missing or non-finite | holds; no pedal movement from D10-5; the ball's term acts on that step if the ball is live |
| `slip_p` | external (`k_slip_pedal_p` set in flight) | the step after | the difference is taken off by movement inside the pedals' 0.8 /s, never as a step |
| *Superseded 2026-12-07 (U94: D10-6 parked)* `stale_s`, the last five readings (new) | internal | take, unpark take | 0, and the readings of the take's step |
| *Superseded 2026-12-07 (U94: D10-6 parked)* `stale_s` | internal | every step | +dt while all five readings equal the last step's to the last digit; 0 on the first step any one differs |
| *Superseded 2026-12-07 (U94: D10-6 parked)* stale (not stored: `stale_s ≥ cockpit_stale_s`) | internal | becomes true | in the **same** step: the solve's base positions and the lagged collective come from the last command; the ball is missing for the pedals and for the trim's gate; the collective's raise is bounded (0.2 /s, 0.8). No one of the four without the others |
| *Superseded 2026-12-07 (U94: D10-6 parked)* stale | internal | becomes false | in the same step all four return to the readings; the base moves from the command to the cockpit position, which are within what one step's movement allows (the cockpit follows in 0.09 s), and the test pins no step over 0.05 |
| `beta_trim` | internal | stale, or a climb or descent over `beta_rest_vs_mps`, or the collective moving | holds (D10-7); never learnt from a ball that stood still |
| *Superseded 2026-12-07 (U94: D10-6 parked)* `x_c` (lagged collective) | internal | stale | follows the command, so the expected stick and pedal keep describing the movement being made |
| *Superseded 2026-12-07 (U94: D10-6 parked)* `up_rate` and the collective's ceiling | internal | stale | computed each step from the stale bound **and** every existing line; the smallest wins; not stored |
| *Superseded 2026-12-07 (U94: D10-6 parked)* `cockpit_stale_s`, `stale_collective_max` | external (the in-flight list) | a value changed in flight | takes effect on the next step's test; nothing is rebuilt |
| `ground_perf` | external (the in-flight list) | switched in flight | the height row's upper rate and the slowing pace go to their routine ends on the next step; the plans are not rebuilt, their own S-curves carry the change |
| forward slack | internal | D10-2's condition begins or ends | moves toward its row at 2.0 per second like every slack; no step in the wanted acceleration |


### Risks & Unknowns

**Amendment 17, 2026-12-15 (Stage 8).** 1.28 (8) has the list. The three that matter most: a deleted test
that guarded shared code by accident (the sorted test table and its review are the guard; the digest does not
see it); a profile value deleted that something still reads; and that after this stage there is no second law
to fall back to in the air, so a take with no law is refused.

**Amendment 16, 2026-12-14 (Stage 5).** 1.27 (9) has the list. The three that matter most: nothing in 1.27
is benched (its times and onsets are reckoned, and (de) replaces them first); the toy is not the aircraft
with the collective at its top under 1.3 g, which is the regime of sortie 15 and the one this card enters
on purpose; and a real power shortage in a break has never flown on the one law (row 6 provokes one with a
test key).

**Amendment 13, 2026-12-08 (Stage 6).** 1.23 (6) has the list. The two that matter most: the toy is not the
aircraft at 270 km/h with the collective at its top (one flight measured the pitch-up there and one its
prevention), which is why card 11 steps the speed and carries a watch; and on the bench the lowering, not the
raise, runs the stick shortest at speed (control left 0.57 at 270 km/h), never read in flight.

- **Card 10 row 2 dipped to 36 m above ground over a short bump** (ground up 34 m in 6 s) that the ground line
  ahead did not show (`ol_gline` equal to the ground under him). **Noted by the user's decision, not worked**
  (*"note and go to stage 6"*, `docs/acceptance/2026-12-08-bl-b154-card10-flight.md`).

**Amendment 12a, 2026-12-08.** 1.22 (13) has the list. The two that matter most: the floor's need can still take
the collective to its top under 135 km/h (D12-11 bounds the plan, not the protective need), which is the corner
of card 9c with the parked pedal line as its written answer; and ground of 30 % to 35 % is given up with the
bound at 135 km/h (U102).

**Amendment 10, 2026-12-07.**
- **Why the cockpit readings stood still is inferred, not verified.** The design does not depend on it, but two
  things do: whether a live source exists for rotor RPM and the control positions (then D10-6's collective
  bound is not needed), and how often the user will be looking away. Card 9 row 0 tests the view; a desk and
  probe pass by the investigator on which export readings stay live is recommended before D10-6's collective
  part is built, and is the main loop's to dispatch.
- **Today's law reads the same still readings.** Its pedals follow the ball the same way and its rotor RPM
  guard reads the same value. Not changed here (the one law is the path forward); it wants its own backlog
  item, and until then mode 1 on today's law should not be flown from the map.
- **A first-rank limit that cannot see.** While stale, the rotor RPM line has no reading. The bound of D10-6 is
  a first cut on one flight's numbers; U94's other answer (hand back) is the safe one.
- **D10-5 changes the pedals in turns, and the bench has no turn.** At 150 km/h its integral is 3 to 4 times
  the ball's. Test (bl) and card 9 row 2b are the gate; halving `k_slip_pedal` in flight is the first remedy.
- **The nose is held, so the ball is not.** In a climb at 150 km/h the ball sits up to about 0.05 off centre and
  a small bank holds the direction of flight. If that feels like flying sideways, U96's other answer applies.
- **Slowing with the collective at its top enters 1.13's regime** (the pitch-up follows collective above 0.85
  under load, from 200 km/h up), now with the nose coming up at up to 1.5 m/s² by design. The pace row slows
  every asked change as control left falls and the turning rows keep first rank; test (bg) reads control left,
  and card 9 row 5 fails on control left under 0.4.
- **The benches are weaker or simpler than the aircraft.** `ground_perf.py` ends in the ground where the flight
  had 13 m; `yaw_collective.py` shows half to two thirds of the flown swing. Both give directions and
  sensitivities; the go is card 9's.
- **The climb the aircraft gives below 200 km/h is not measured**, and D9-6 still divides by 8 m/s. Card 9
  row 3 measures it. Until then the bench's steep rows (35 %) say nothing about where his limit is.
- *Superseded 2026-12-07 (U95):* ~~**12 m/s and 1.5 m/s² are bounds chosen for sanity, not performance
  figures.** The bench is flat across 10 to 15 m/s and 1.2 to 2.5 m/s²; U95 asks for the user's feel.~~ As
  answered: the climb has no performance top (only the sane-values ceiling `climb_sane_max_mps` 25 m/s on the
  quotient), and 1.5 m/s² stands as a first value. **The ceiling binds on real ground** (card 8b's row on the
  bench and the toy), and above 12 m/s the plan's own rate carries more height over the crest: bench, card 8b
  row 10, 48 m lowest at both, but highest 175 m against 134 m and slowest 187 km/h against 157 km/h (the plan
  climbing more, the speed lent less). Overshoots that reach the goal are acceptable (user, 2026-12-06); card 9
  row 5 reads the highest height too.
- **Found in the build (2026-12-07): with the pedals on the sideslip, the ball teaches nothing.** D10-5 holds the
  sideslip at the law's own sideslip at rest, and the trim (D5-3, D8-2) learns the sideslip while the ball is
  centred: held at a wrong rest the ball sits off centre by more than `beta_rest_ball` and the gate stays shut;
  held at the right one there is nothing to learn. On the toy a trim that starts 4.3° wrong stays wrong (tests
  (aq), (ap): strict xfails), the nose on its heading and the ball off centre in level flight. D10-7's purpose
  (*"the ball still teaches the sideslip at rest, in level flight only"*) needs a mechanism this amendment does
  not have; for the architect (`implementation-stage1.md`, amendment 10). In flight the trim measured at a take
  at rest stands, the function's own error is 0.6° at most (1.18 (2)), and a take with the ball out keeps the
  function alone. **Answered 2026-12-07 (amendment 10a, 1.20 (8), D10-8):** the trim follows the ball-centred
  sideslip, from the ball's offset in degrees. Left open by it: the ball per degree at 150 km/h is known only
  within about a factor of two (0.0082 level, up to 0.024 from short changes); that changes how fast the trim
  learns (toy: 11 s to 48 s for 4.3° across a factor of 0.31 to 5), not where it ends. And the live check rests
  on one measurement (a live ball never still for 0.5 s in 12 534 s); if a flight shows the trim not learning in
  a long, dead-calm level stretch with the ball off centre, that check is the first suspect.
- **D10-6 is parked (U94).** The four Risks above that concern stale readings describe the parked design;
  keeping DCS in front and the screen saver off is the player's job.

**Amendment 9, 2026-12-06.**
- **The bench is a point with a climb limit, not the aircraft.** It says how early and how low. It cannot say
  whether a nose that comes up for a ridge at 250 km/h with the collective rising stays inside what 1.13 found
  about that regime (the pitch-up follows collective above 0.85 under load). Card 8 rows 8 and 10 enter it at
  low height. They are flown last on their leg, and a row in which control left goes under 0.4 ends the card.
- **Slowing as the way to lend speed for height is first flown here.** D9-6 rests on physics the law does not
  model (the flight path follows the nose at speed). If the card shows the speed coming down and the climb not
  improving, D9-6 is the wrong lever and the question goes back to the user's own technique (U84, parked).
- **Ground he cannot out-climb.** Stretches of 30 % are on legs E and M; 8 m/s at 100 km/h is 29 %. **Amendment 12a (2026-12-08): the speed is given no further than 135 km/h, where 8 m/s is 21 % and the measured 12.3 m/s (peak, card 9c) is 33 %. Bench (`bench/floor_135.py`): a 30 % flank 43 m to 44 m lowest, a 35 % flank into the ground (U102). The 100 km/h numbers that follow are superseded and `bench/ground_line.py`'s legs are re-run in the build (1.22 (11)).** **As answered (U90, U91; user, 2026-12-06; carried here 2026-12-07 by the build):** with the
  speed given no further than 100 km/h, only the 25 % flank at 250 km/h (33 m lowest) and the 30 % stretches are ground he cannot
  out-climb, and legs E and M at "altitude 50" read 5 m to 42 m lowest (1.19 (5), the 100 km/h re-run); *Superseded 2026-12-07 (U90, U91 answered again)*: ~~with the speed given no further than 140 km/h, 8 m/s is 20.6 %: the bench's 25 % flank ended in the ground at every speed, and legs E and M at "altitude 50" read 5 m to 23 m lowest~~. More of card 8 is U93's case than
  amendment 9 sized; rows 7, 10 and 11 are where the pilot's hand is expected to be needed. Nothing in
  this stage turns him away or speaks (U93). The pilot owns navigation; the card says where to take over.
- **At "altitude 50" over real hills the floor's need flies him much of the time** (bench, heading 180: bound
  for 80 s to 120 s of a 26 km leg), because the set height and the floor line are 5 m apart. Each binding is a
  bounded input at the collective's pace, but many small ones may be felt. Card rows 3 and 7 read it. The cure
  tried (the hold band kept off the floor line) made it worse on rolling ground and is not built.
- **After a crest he is high**: 25 m to 50 m over a ridge, up to 100 m after a long steep flank, until the
  plan's 8 m/s catches the falling ground. Not led on purpose (he never starts down before a crest).
- **In a turn the straight grid leaves the track** (30° of bank at 200 km/h: after about 470 m). The floor line
  reads the whole width, so protection keeps most of its reach; the routine line shortens. Laying the grid along
  the turn is a body-layer change and is not in this stage.
- **1 km of look-ahead is 14 s at 250 km/h, less the relay's 1 s to 3 s.** Bench: a 150 m ridge at 250 km/h
  reads 41 m lowest with 1000 m and 48 m with 2000 m. U92.
- **The world model's ground is SRTM at 500 m**, smoother than DCS's. Card 8's distances and heights are a guide
  to where things are; every go is judged on the ground the trace records.
- **The plan now closes on sea-level height.** Cards 1 to 7 flew the AGL frame over the sea, where the two are
  the same. The frame change is the existing re-expression, exercised until now only by barometric goals; test
  (bd) runs the whole bench through it.
- **Two user numbers give the floor two edges**: the present floor line is 5 % under (47.5 m), the line ahead
  10 % under (45 m). Both are existing and the user's. U89 asks about the second.
- **D9-7 changes a clock that has flown five cards.** It acts only when the plan's rate points away from its
  goal; test (bc) holds every existing height case still, and card 8 rows 1 and 2 fly the plain height changes
  again.

**Amendment 8, 2026-12-06.**

- **One aircraft, one weight, calm air, 150 to 250 km/h.** The function is fitted on five cards of the same
  mission. A different weight or stores changes the torque and so `a`. The trim takes whatever is left at
  rest; what it cannot do is follow a wrong curve during a speed change (bench: a true rest of 1.3 × the
  function leaves 2.3° after slowing to 150 km/h, gone about 10 s after arrival). The card reads the trim in
  every hold; a trim that stands beyond ±1° at one speed says the fit needs another point.
- **The collective's part is measured and not understood** (about 1.8° per 1.0 at 200 km/h, with the sign
  opposite to what the torque alone would give). It leaves the nose up to about 1.4° off in the middle of a
  speed-up (replay). Not designed on; a second term if card 7 shows it matters.
- **The take (D8-3) is benched, not replayed**: the toy's pedal-moved nose was fitted on turns, not on a ball
  coming in from 0.09 out. The 15° of bank on a take with −5° of sideslip at 150 km/h is the toy's; the card
  reads it. If U87 is answered "as today", a take with the ball out leaves a trim of several degrees until the
  first rest, and a speed change begun in that time carries it; that is today's behaviour, not a new one.
- **The existing bench cases were not run on the candidate** in this pass (1.18 (4)). Step (b) of the build
  order is the check.
- **Above 250 km/h the function is the fitted curve carried on** (−1.0° at 280 km/h), unflown. The 280 km/h
  stage reads it; until then the trim covers it at rest.
- **Below 150 km/h** the function is flat at 7.08° and the law is as it is today there. Stage 7.
- **The left turn at 150 km/h** (4.4° past on card 5) is not touched and is expected to read about the same
  on card 7.
- **Wind** (1.18 (5)): unverified, calm-air cards only. If the exported sideslip is against the ground, a
  speed change in a crosswind brings part of the creep back, by the change in drift angle.

**Amendment 7, 2026-12-06.**

- **A sideslip at rest learnt wrong is no longer held to 3°.** The gate is the only guard. It opened for 15 s
  in the middle of the 150 → 250 km/h change and learnt the sideslip of the moment; that was right there (the
  nose arrived on the heading), and it is what a slow steady swing inside 0.3 °/s with the ball centred would
  also do. A wrong value puts the nose that far off the heading until the next rest, about 17 s for 4°. The
  card reads `ol_beta_rest` against the sideslip at every hold.
- **After a speed change the nose comes onto the heading late** (U86): 15 to 25 s for 4° to 7° on the bench. A
  table of the sideslip at rest by speed would start the value right; it is not built now.
- **The toy shows two thirds of the nod and has no drag of the aircraft's kind.** The aircraft gives 0.138 and
  0.087 m/s² per degree of nose where the toy gives 0.171, and the nose's own time may differ, so 1.0 s of
  trail is a first value; both numbers are on the in-flight list and row 4 of the card flies them off.
- **`speed_trail_s` too long reads as a late start, not a nod** (bench at 2.0 s: 0.00° of nod, inside 1 km/h
  at 39.1 s against 36.9 s, still sooner than as built). Too short leaves part of the nod. Neither goes past
  the goal by more than 1 km/h on the bench.
- **The speed held in a turn at 150 km/h sagged to 134 km/h and rose to 158 km/h** (card 4, the 90° turns).
  Not designed on in this pass; the card reads it, and it may be the next finding.
- **Below 150 km/h is unflown** for D4-2 as a whole (1.17 (3), D7-1's last point). Stage 7.
- **Wind.** Still calm-air only (1.14 (3)). With the bound gone, a crosswind's drift would be learnt as
  sideslip at rest if the exported sideslip turns out to be against the ground; the nose would still end on the
  heading, which is what U77 asks. Unverified.

**Amendment 6, 2026-12-05.**

- **One speed, one weight, one day.** The 0.50 m/s² per m/s is read at 200 km/h on three height changes. The
  table's other speeds are that number repeated. The user's own point is that it depends on the speed. The
  bench holds the 2 m go with the true value anywhere from 0 to 0.9; card 3 reads it at 250 km/h before the
  table is trusted there, and Stage 7 below 100 km/h.
- **The toy is now fitted, in one term, to the flight it is judged against.** It repeating card 2 (0.81 against
  0.78, 3.0 m against 3.7 m) is the evidence for the cause; the candidate then passing on that toy is weaker
  evidence, of the usual kind. The 0.03 to 0.06 of delivery not explained is named in 1.16 (2).
- **Amendment 5 wrote that a climb-rate loss "does not fit", and this amendment says it is the cause.** The
  earlier attempt is not on file; this one is (`bench/lift_per_vs_fit.py`, `bench/height_retime.lua`). If card
  3's row 2 and row 3 do not differ by about what the bench says (3 m past becoming under 1 m), the cause is
  not the whole story and the build stops there.
- **The look-ahead raises what the lift row asks by a fifth, for every wanted acceleration**, the corrections
  of a hold and the floor's bound included. On the bench the turns, holds and the floor's cases pass unchanged;
  a hold in rough air has no bench.
- **A climb at 250 km/h may ask more collective than there is.** On card 1 the collective reached 0.92 in level
  turns at 250 km/h. Then the plan waits and the climb is slow at the held speed (U84). The user's own way,
  nose up and speed given, is not in this amendment.
- **The collective may go lower than anyone has watched it go.** About −0.6 to −0.7 is expected at 200 km/h for
  8 m/s; a speed with a larger loss puts it on its stop for the length of the descent. The sink stays at the
  plan's 8 m/s; the card reads the lowest collective and the rotor RPM (96.6 % at the most on card 2; no guard,
  the user's decision).
- **A sink beyond the plan has no line of its own** (U83). Air that sinks, or a take in a fast descent, is
  arrested by the corrections alone: 12 m/s at a take was, on the bench.
- **The clock on the rate could stop for good, and it flew two cards.** Named so that the same shape is looked
  for elsewhere: a clock must read the value its plan moves, never that value's rate.
- **5 m of lead is one number at every height.** At the 50 m floor it is the whole of the user's ±10 %. No card
  has flown a height change that low on the one law; Stage 4 reads it.

**Amendment 5, 2026-12-05.**

- **One flight, two speeds, one bank.** The turn's pedal is measured at 200 and 250 km/h in 30° turns at
  500 m, in calm air, at one weight. 150 km/h and below is a line drawn through those two points. The card
  flies 200 and 250 km/h; a turn at 150 km/h is read before the number is trusted there.
- **A wrong sign doubles the fault.** If the turn's pedal went in the wrong way the nose would go further
  past, not less. Test (ae) pins the sign, the card's first turn is the 20° one, and `turn_ped_scale` 0 in
  flight is the law card 1 flew.
- **The bench was kinder to the ball's pace than the aircraft** (1.15 (4)), so its small numbers are not a
  promise. The go is 1.15 (6).
- **The lift row's 0.26 is not explained** (D5-5). If it is the aircraft's and not the law's, height changes
  keep a single overshoot of about 2 m in 27 m (measured) and perhaps 5 m in 100 m (measured on the older
  build) until a further design pass. Inside the user's ±10 % of height, outside U79's recommended 2 m.
- **D5-6 has no bench behind it yet.** It is built only past its gate. If it is not built, a 50 km/h
  speed-up at 250 km/h keeps nodding the nose twice; U80's answer (a gentler speed plan) would then be the
  simpler cure.
- **The sideslip at rest may stop learning** if the ball rests more than 0.01 from 0.03 at some speed. The
  trace shows it (`ol_beta_rest` flat through a 40 s hold with the nose off the heading); the remedy is
  `beta_rest_ball` wider, in flight.
- **Pedal with a raise at 250 km/h is now at its bound** (`expect_share` 0.5). If the card shows the nose
  still swinging with the collective there, the bound is the next number, not the scale.
- **Wind.** As 1.14: cards in calm air. The turn's pedal uses the bank and the airspeed, so wind does not
  enter it; the steered heading's question is unchanged.
- **At a 45° bank limit and in a break** the turn's pedal is bounded (0.5) and benched at 40° only by test
  (ad). Not flown.

**Amendment 4, 2026-12-05.**

- **The nose after a roll-out.** With the speed vector stopped on the heading, the nose can still pass it by 4°
  to 7.5° (measured sideslip on the far side) until the pedals are quicker. D4-3 finds that in flight; the bench
  cannot. If the two numbers do not do it, the pedal content of 1.7 is the next thing to design, and that is a
  new amendment, not a tuning.
- **The exported sideslip in wind: not known** whether it is against the air. In calm air it matches the ground
  track within 3°. Cards stay in calm air until the wind leg of Stage 0 is flown; if it turns out to be against
  the ground, `beta_rest`'s ±3° cannot take a crosswind's drift and D4-2 needs the air's direction from elsewhere.
- **`beta_rest` moves while a slow swing is on** (it follows whenever the reference is at rest and the bank is
  under 5°). With a 5 s time constant against a 15 s swing it could feed it. Test (aa)'s late swing reads zero on
  the toy; the card reads the swing after 20 s. The remedy, if it shows, is a longer time constant.
- **Speed and height references keep the old lead bound**, which also takes the aircraft's rate when the aircraft
  is ahead. Not seen as a fault in flight. Test (ab) records what an upset does to them; if it carries either
  past its goal, they take D4-1's form in the same build and the plan is told.
- **The toy's pitch loop is more forgiving than the aircraft's** (quiet at 2.5 /s where the aircraft circled).
  Until test (ac) has a flight-matched case, a bench pass does not clear a higher pitch gain.
- **The ordinary turn rides the collective's stop** at the 45° bank limit in the user's tuning file: rotor RPM
  89.3 to 89.6 % (floor 88 %), speed up to 17 km/h over, height within 6.4 m. Allowed by the user's rule, and the
  sharing held it. It is also where the pedals fall behind. U76.
- **A break was not flown.** D4-1 slows a break's roll-in on the bench by 0.15 s at 200 km/h. Stage 5 reads it.
- *Closed:* "Today's law overshoots its bank in a roll-in; not shown that the new law does not" (1.13): the new
  law's 7° was a step of the wanted bank, and with the wanted bank moving steadily the bank is 3.4° to 4.5°
  behind and does not pass it.

**Amendment 3, 2026-12-04: what Stage 0 closed, changed and added.**

- *Closed:* "The effect gap on law-flown data" (written steps are 0.78 to 1.24 of the stick's cell). "The load
  term comes from hand-flown data" (it shows on written steps; the fallback to fixed cells is gone). "The rotor
  RPM's rate is a difference of a gauge argument" (noise 0.01 to 0.08 %/s, measured). "Size against rate in the
  RPM droop is confounded" (separated: depth follows size and where the collective ends, fall rate follows
  pace). "Engine RPM and collective position cannot be told apart" (the same raise from the same position at
  78 % and 88 % engine RPM: 2.4 to 3 times the rotor cost). In "What would stop it", the Stage 0 no-go.
- *Changed:* "Delay margin is about 1.5": the delay is measured at 0.11 to 0.19 s, under the 0.2 s limit, and
  the stick is the control nearest to it (0.19 s at 250 km/h and at 1.4 g). The every-frame fallback is possible
  (6 frames per law step) and not taken. "A large lowering from level is followed, not anticipated": measured,
  the nose-up is 2 to 6 °/s² at 0.4 s and stops by itself within 3 s; it stays followed.
- **New: the pitch-up is a high-collective regime the law enters on purpose in a break.** 1.3 to 1.6 g with
  the collective at 0.85 and above, from 200 km/h up; once it runs, the whole forward stick does not stop it.
  Prevention is the expected stick, the pace and the control-left line; it is shown on the bench (test (o4))
  before Stage 1 flies. In the air it comes in steps: Stage 1's card stays at 1.00 to 1.06 g with the collective
  under 0.7; Stage 2's climbs at 200 to 250 km/h already take the collective near the top at 1 g (0.83 to 0.98
  in flight 1, steady there under today's law); Stage 3's turn with a climb at full collective adds load
  (1.06 g at 20° of bank); Stage 5's breaks add the rest (1.3 g). Stages 2, 3 and 5 each read the highest
  collective, the pitch rate and control left, and the bench gate is repeated before Stage 3 and Stage 5 with
  the values the earlier cards tuned.
- **New: the hand-back hands over a nose still rising.** In the measured pitch-ups +30° is crossed 0.4 to 0.5 s
  after the stick reached its stop, at 16 to 20 °/s. By U74 no threshold is moved for it.
- **New: the stick may be stronger in its first instant than the cell says** (1.5 to 1.6 of it at 1.4 g by the
  fit with damping). Test (o5) is the bench case. If a card shows a fast buzz in the nose under load, `W` for the
  pitch row comes down before anything else.
- **New: the level angle of attack table belongs to one load-out.** It moved 2° between the reference flights
  and Stage 0. It sizes an expectation that is bounded and corrected, so the cost of being wrong is a small nose
  movement on every raise, not a divergence. The cards say which mission.
- **New: the deepest rotor droop of a raise from spooled-down engines comes after the engine factor has let
  go** (3.4 to 4.5 s in, engines at 90 to 92 %). The rotor line's look-ahead is what is there. A raise from
  spooled-down engines to full collective is not measured; Stage 4's card has it.
- **New: the roll-in.** Today's law overshoots its bank by 10.5° at 31 °/s; the new law's 20 °/s is not shown to
  be free of it. Test (u) and the card readings; the remedy is one number.
- **New: three first cuts in the expectation rest on one run each** (`alpha_span`, the top of `f`, `rho_s` at
  275 km/h on two runs). Each is bounded and corrected; Stage 2's card reads the nose on a raise.

- **The closed loop is unproven until flown.** Everything measured here is one step ahead.
- **A needed climb out of a descent starts slowly (amendment 2a; amendment 2b: it starts at 0.2 /s, so the numbers
  that follow are the stricter amendment 2a case).** With the engines spooled down the engine factor
  holds a raise to 0.1 to 0.2 /s until they come up: about 0.35 to 0.4 of collective in the first 2.4 s from 74 %
  engine RPM, where today's rule gives about 0.75 (inferred). That is the state in which ground ahead is most likely
  to need the collective. The factor's size rests on 8 hand-flown raises under 84 %, and it withholds collective that
  was flown and passed in s11 (0.06) and s12c (0.25). Stage 0 (g) measures it before anything flies on it, and Stage
  4 has the case on its card. If it is too strict the remedy is `eng_span` (5 % halves the effect), not a second rule.
- **Engine RPM and collective position cannot be told apart in the logs (amendment 2a).** The engines are low when
  the collective has been low (correlation 0.85). The factor is the user's physics with a measured direction; (g)
  flies the same raise at different engine RPM to separate them.
- **The backstop lowers at 0.4 /s, and the pace no longer shields sortie 15 (amendment 2a).** At 0.4 /s the flown
  raise is barely slowed (0.79 against 0.85 at 179.12 s), so the open-loop comfort of amendment 2 is gone. Prevention
  rests on the stick that goes with the raise; if a flight shows the collective coming down too slowly with the stick
  running out, the exception is the lower bound of one line, as before.
- **Stick movements are checked against the pilot's, not bound to them (amendment 2a).** The derived movement for an
  asked change (0.14 over about 0.75 s, fastest 0.54 /s) is inside his range, but it is derived at 1 g with first-cut
  gains. If the real law is brisker, the one-number remedy costs 0.5 s on stopping an asked nose rate (1.12).
- **A needed climb builds more slowly (amendment 2).** *(Amendment 2a: read 0.4 /s, 2.2 m/s² each second, and 1.25 s
  for a raise of 0.5; U69 is answered.)* At 0.2 /s the lift from the collective grows by 1.1 m/s² each
  second; a raise of 0.5 takes 2.5 s where it took 0.6 s. The ground look-ahead and the floor line were sized by
  today's law with a faster collective. Stage 4 replays the recorded terrain profiles with the pace in them before
  its card, and U69 is the question. Until then the nose (speed lent for height) is what answers first.
- **The backstop lowers at 0.2 /s (amendment 2).** *(Superseded 2026-12-04 (amendment 2a) by the bullet above: 0.4 /s,
  and the replay no longer says the gradual raise makes up for it.)* By the user's decision. The replay says the gradual raise makes up
  most of it in sortie 15, but that is open loop. If a flight shows the collective coming down too slowly with the
  stick running out, the exception is the lower bound of one line.
- **The stick's movement bound eats delay margin (amendment 2).** 1.5 /s adds up to 0.1 s to a 0.15 correction. The
  margin of 1.10 was about 1.5 before it. Test (o) re-runs the toy with the bound; if it does not hold, the stick's
  bound goes back toward 2.0 /s (his roll stick's 99.9th percentile) before anything else is changed.
- **Slower than today in flights that passed (amendment 2).** The nose at 6 °/s and the collective at 0.2 /s are both
  under what today's law used for up to 12 % and 7 % of the time. *(Amendment 2a: the collective at 0.4 /s is under
  what today's law used for up to 2.7 % of the time; the nose figure stands.)* Level-offs are the place to watch: a late or soft
  level-off would show as an overshoot of height. Stage 2's card has it.
- **The rotor RPM's rate is a difference of a gauge argument (amendment 2).** Its noise is not measured separately.
  The 0.4 s window and the ±5 % per second bound are first cuts; the "no step" sweep covers the line, not the signal.
- **Size against rate in the RPM droop is confounded in the logs (amendment 2).** The droop follows the size of a
  raise (+16 % per 1.0) and the rate adds nothing measurable. So the gradual pace is the user's decision and the
  pilot's habit, not a measured cure; the look-ahead is what actually keeps the RPM off 88 %. Stage 0 (f) separates them.
- **Three new stored values (amendment 2):** pace, the slack values, the two wanted rates. Each is a place a take or
  a break could fail to carry state; the Co-moving Fields rows name them.
- **Delay margin is about 1.5, not 3.** A slow frame, or the pedal's 0.25 s lag, eats it. If Stage 0 shows more
  than 0.2 s, the angular rows move to every frame, or the plan stops.
- **The effect gap on law-flown data (46 to 57 against 65).** If the truth for small written movements is 50, the
  first values are 30 % strong; inside the toy's clean window, at its edge.
- **A large lowering from level at speed is still followed, not anticipated (amendment 1).** Stick and pedals now
  move with every lowering, but the nose-up that comes with the sink is the airframe's own part, which the logs do
  not size. The nose will start up before the stick goes forward. Whether that is small enough is for Stage 2;
  Stage 0 (d) measures the missing part. *(Superseded 2026-12-04: "A lowering at speed is one step late by design.")*
- **The expectation's state factor rests on events, not on a fit (amendment 1).** Sign and order are supported; the
  size is not (leave-one-out R² 0 to 0.3). It is bounded to half the collective's movement and corrected from the
  next measured step, so a wrong size costs a small transient, not a divergence; test (d) holds that.
- **The load term comes from hand-flown data (amendment 1).** On law-flown sorties it shows in five of seven. If
  written movements do not show it (Stage 0 (c)), `b_p` and `b_r` go to zero and the cells are the fixed 1 g values.
- **Pedals are the weakest part.** At speed the form adds little over today's; the right yaw at level-off may not improve.
- **Sharing by slack is new and untested against the pilot's expectation.** It is the part most likely to need a
  second conversation after Stage 3.
- **Hover is deferred, not solved.** Twelve of today's rules hang on the 25 to 80 km/h blend, and nothing is measured below 50.
- **Two laws for several weeks.** Today's law still gets fixes; each must be asked "does the new one need this as a
  rule, or is it already covered". Scope creep if not asked.
- **The flag is persistent.** A forgotten flag flies the new law on an ordinary sortie. Mitigation: `law=one` on the
  status line and in the trace; the card says to delete it.
- **`[[BL-B152]]` and `[[AC-B24]]`**: the new law bounds every solved movement per step and rejects non-finite
  values at the estimator, which covers its own paths; the take-time reads those entries name are shared code and stay open.
- **What would stop it:** Stage 0 no-go (effect or delay outside the window, at 1 g or at 1.4 g: amendment 1); Stage 2 showing a wobble that keeps
  its size at 250 with no value in range that removes it; or the user finding ordinary flight worse than today's
  after Stage 3 with no path to better.

### Second-order effect

**Amendment 17:** with today's law gone, `[[BL-B144]]` (hover commands) builds on one law and is unblocked at
the merge; `[[BL-B151]]`'s main chunk falls from 182 to about 146 of 200 locals; a second helicopter is a
profile block and a matrix with no rule stack to port; and the open items and the open decisions of
`plans/flight-lift-vector/plan.md` that name today's law are read again at the merge (1.28 (7)).

**Amendment 16:** card 13 closes `[[BL-B150]]` and the wobble of `[[BL-B146]]`; Stage 8 can then delete
today's law with its simple-break tests and the strict xfail at 60 m; a later attack-run alignment inherits
"break away" with a defined end state (the heading, the height he has, 200 km/h or more) to plan from
(1.27 (9)).

**Amendment 13:** card 11 gives Stage 5 (breaks) its first readings of the nose with the collective at its top
above 250 km/h and of control left in a descent at speed; Stage 6a (the SAU) reads its holds at 260 and
270 km/h (1.23 (6)).

**Amendment 12a:** Stage 7 (slow flight and hover) inherits a law that leaves 100 km/h upward when ground asks
and that never opens the climb's performance end under 100 km/h; and D9-6's missing climb-by-speed function now
has its low end at 135 km/h (1.22 (13)).

**Amendment 10:** the routine end and the performance end of a value are the seam the parked flight modes need
(1.20 (7)); a break (Stage 5) over rising ground now meets a plan that may climb at 12 m/s, which its card must
read; the stale state is the first place the one law knows it cannot see the cockpit, which the SAU stage (6a)
and any switch-reading behaviour will need as well; and a pedal loop in degrees removes the ball's
load-factor weighting from the fast loop, which Stage 7 (slow flight, where the ball means little) inherits.

`[[BL-B144]]` (hover commands) and rates as goals become goal rows of the generator, not new rules, but only after
Stage 7; until then they stay on today's law. `[[BL-B151]]` is relieved when Stage 8 deletes about 1200 lines. A
second helicopter becomes a matrix, a limits table and a pace table. The open amendments in
`plans/flight-lift-vector/plan.md` that assume today's form are to be scanned when this merges (process step 10).

**Amendment 5:** the fitted nose (how hard the fin resists a turn rate, pedal per turn rate, pedal per raise) is
a starting point for Stage 7's yaw row, which has only hand-flown cells today; and with the pedals leading,
Stage 6a (the SAU as a stabiliser) is less likely to be needed, which is what its entry condition already says.

**Amendment 9:** Stage 5 (breaks) inherits a floor that looks ahead, so a break toward rising ground is bounded
by the same need and no break-specific ground rule is wanted; its card needs one such break. Stage 7 (slow
flight) inherits `terrain_min_speed_mps` as the speed under which nothing ahead counts, and has to say what
"ahead" means near hover. Stage 8's row-by-row re-flight of the OL21 table gets its terrain rows from card 8.
Outside this plan: the trace's ground field makes every later low-level sortie a recorded terrain profile, and
`[[BL-B138]]` (the fog clip of the look-ahead) still narrows the grid in the composer only. A spoken warning
for ground he cannot out-climb (U93) would be a new backlog item, not part of this stage.

**Amendment 8:** Stage 7 (slow flight) inherits a function that is flat below 150 km/h and has to give it
its low-speed part together with the hand-over of the steered heading near the hover; `a` and `b` are two more
cells of the per-aircraft matrix, so a second helicopter fills them in from its own holds with
`bench/rest_sideslip_fit.py`. This is the second value of the law that is a function of speed and not a table
(after the lift lost to vertical speed); `rho_d_table`, `k_turn_table` and the level angle-of-attack table are
the remaining tables and are candidates for the same treatment when a card touches them, not before.

**Amendment 7:** Stage 7 (slow flight) inherits a sideslip at rest with no bound of its own and must decide
how the steered heading hands over to the nose near the hover; the per-speed table of U86 would be a cell of
the per-aircraft matrix. The expected lag of D7-3 is the first place a plan's correction discounts what the
aircraft is known to trail by; the user's flight modes (how fast a goal may change) change the plan's limits
and leave it alone. Stage 3's changes together start from speed changes that no longer dip the nose 2° at the
start.

**Amendment 6:** Stage 3 (changes together) and Stage 4 (ground) both raise the collective for a climb the
ground or a command needs; with the lift row giving what it is asked, the floor's bound and the look-ahead
climbs get the acceleration they are sized on, and the height clock is what flies a climb that power cannot
give. The user's flight modes (smooth, normal, performance: *"how fast the transitions to set goals should
be"*) become values of the plans' limits on goals, which is where D6-1 left the bounds. The lift lost per m/s
is a per-aircraft cell, so a second helicopter fills it in with the rest of its matrix.

### Decisions Requiring User Input

**Answered 2026-12-08 (user, verbatim):** *"The root cause seems to be max climb at 100 km/h. Solution: speed
130-140 km/h. Then maybe neither protection law is needed."*; then, to the main loop's proposals (1: the ground
slow-down stops at 135 km/h, not 100 km/h; 2: both protections of amendment 12 parked, not built; and the
question whether, under 130 km/h on a commanded speed with the ground asking for a full climb, he (a) speeds up
to about 135 km/h for the climb and back after or (b) stays and climbs what 100 km/h allows): *"proposal 1 and
2 accepted / option A"*. So:

- **U98: answered, neither.** Both the pedal bound (D12-1) and the stepped rotor rule (D12-2 to D12-6) are
  parked, not built (1.22 (3), (4)).
- **U99: answered, the speed rises.** Not "less collective": he flies the full climb at about 135 km/h (option
  A; 1.22 (8) D12-10, D12-11).
- **U100: not answered, parked with the rule it asks about.** It is asked again if the stepped rule is taken up.
- **U90, U91: answered a third time, 135 km/h** (1.22 (8) D12-9).

**Amendment 14, 2026-12-11 (open).** Already decided and not asked again: today's law is the reference for
slow flight and hover; height is radar by default and barometric when said; the nose to the player's heading,
and when the pedals cannot hold it he speeds up straight ahead to 60 km/h with no special case; the stops off
while he flies and on at hand-back; no SAU unless a card shows it is needed; weather ignored.

- **U104: After he has sped up to 60 km/h because the pedals could not hold the nose, what does he do?**
  recommend: he keeps 60 km/h on your heading and says it once (*"Unable to maintain hover. Speed six zero."*),
  until you give a speed; why: going back to the hover by himself meets the same pedal stop and he would cycle,
  and a speed he flies that is not the speed he reads back is a hidden goal. The other way: he tries the hover
  again when the pedal has room. (1.25 (3) D14-8.)
- **U105: With the right pedal on its stop in a hover and height in hand, may he lower the collective a little
  while he speeds up?** recommend: both at once, the lowering only inside the 10 % height band; why: lowering
  the collective takes torque off within a second, the speed-up needs about 12 s, and the 10 % band is your
  normal altitude rule. The other way: never lower, speed up only. (1.25 (3) D14-7.)
- **U106: Stage 7 ships without "hold", "move left/right/forward/back" and "move up/down" in mode 1; they stay
  "Unable, not ready." and come with `[[BL-B144]]`, where the four questions today's law cannot answer are
  asked.** recommend: yes; why: today's law, your reference, has none of them, and "speed 0" already holds
  zero ground speed. (1.25 (5).)

**Amendment 17, 2026-12-15 (open).** Already decided and not asked again: the old law goes when the new one
is accepted (OL22); take and hand-back, terrain with radar altitude following and the SAU must be kept
(2026-12-04); weather ignored; no seat change on a card. Full text with the other ways in 1.28 (9).

- **U115: Is card 14 the short card of 1.28 (6)?** recommend: yes; why: the removal changes no line of how
  he flies and the bench shows that bit for bit, so the flight is for the take with no flag file, the three
  things that must be kept, and the two rows no card has flown on this law. Say also if row 10 (landing and
  take-off by commands) should be left out.
- **U116: Remove the three body-layer tuning values only today's law read (the 1.4 m/s² acceleration limit,
  the 85 % rotor RPM floor, the 25 km/h tight vortex-ring speed)?** recommend: yes; why: a tuning value that
  changes nothing misleads; cost: a line for one of them in your own tuning file stops body-layer starting
  until it is removed.
- **U117: Keep the one law's stage switches for now, and file one backlog item to take them out?**
  recommend: yes; why: taking them out edits the law just flown and closed, on the last commit before the
  merge, for no change you would see. `slow` goes now with the 100 km/h seam.
- **U118: Are Diagrams 23 to 25 the design?** recommend: yes, or mark what is wrong on them.

**Amendment 16, 2026-12-14 (answered 2026-12-14; 1.27 (10)).** Already decided by the user's four answers of 2026-12-14
(`explore-stage5.md`) and built into 1.27, not asked again: height gives first and bank second; speed is not
given in a break; the set speed goal, raised to 200 km/h if lower (U110); both floors hold; the end state is
held. Full text with the other ways in 1.27 (10).

- **U109: A break called under 200 km/h reaches its heading before 200 km/h: does he carry on to 200 km/h,
  or hold the speed he had when the turn ended?** recommend: carry on to 200 km/h; why: *"always accelerate
  to 200 km/h"*, and the end state is then the same every time. (1.27 (3) D16-5.)
- **U110: A break called while he is still changing toward a speed you spoke (220 km/h on the way to
  250 km/h): he holds 220 km/h and the 250 km/h is dropped?** recommend: yes; why: *"If faster, keep current
  speed"*, and speeding up costs the power the turn wants. (1.27 (3) D16-1.) **Answered 2026-12-14 the other
  way: *"keep the current set speed goal"*; he keeps 250 km/h.**
- **U111: A break called under about 110 m above ground: its firm line is 10 % under the height he had,
  never under the 50 m floor?** recommend: yes; why: no climb to 100 m first, no protective line inside the
  10 % he is allowed, and no step where it joins the 100 m line. (1.27 (3) D16-4.)
- **U112: While a break gives height, the sink stays at the routine 8 m/s at most?** recommend: yes; why:
  the bound of all flight, and the stop from it takes about 19 m; a higher bound is one value. (1.27 (3)
  D16-2.)
- **U113: Are Diagrams 19 to 22 the design?** recommend: yes, or mark what is wrong on them. (1.27 (2).)
- **U114: The 60 m break at 250 km/h on card 13, last, your hand near the controls?** recommend: yes; why:
  it is the stage table's own row, flown after rows 1 to 7 have shown the regime. (1.27 (6).)

**Amendment 15 answered 2026-12-14 (user, verbatim):** *"U107 - yes / U108 - yes. Needs flight testing."* So U107 as recommended (the pedal's last 0.05, `ped_margin_floor` 0.0, as built); U108 as recommended (`slip_rest_blend` 1, as built), proven on card 12 (A1 against B1).

**Amendment 15, 2026-12-11 (answered 2026-12-14, above).** Full text in 1.26 (8).

- **U107: At the floor, sinking, with the right pedal on its stop: may the collective rise at all while he
  speeds up?** recommend: **yes, by the pedal's last 0.05 only** (about 0.13 of collective), never past the
  stop; why: the speed-up needs about 12 s and the floor is the ground's margin, while the pedal is never
  asked beyond its stop. (1.26 (2) D15-3.)
- **U108: Between 25 and 80 km/h with the nose on your heading, may he move a little sideways of the nose
  (about 1 m/s at 40 km/h, 3.4 m/s at 60 km/h), as he already does at 80 to 100 km/h (7 to 8 m/s)?**
  recommend: yes for now, and judge it against part A of card 12; why: it is the smallest change that puts the
  nose on the heading, and it joins what he flies at 80 km/h without a step. (1.26 (2) D15-6.)

**Amendment 13, 2026-12-08 (open).** Already decided and not asked again: he never aims above 280 km/h, a
take at 290 km/h included, and the excess returns slowly and smoothly (OL15); so the bound is on what he aims
at, and card 11 lets the speed itself pass it by up to 10 km/h for a moment (a first cut, row 5).

- **U103: When you hand over above 280 km/h, does he say the speed he will hold?** Today he says nothing: you
  hand over at 290 km/h and the nose comes up about 5° for 6 s while he slows to 280 km/h. On an unpark he
  already says *"Speed two eight zero."* when the carried speed is above the bound. recommend: yes, the same
  line, once, when the take is more than 5 km/h above the bound (D13-3); why: a nose that rises with nothing
  said reads as a fault, and the line and its place already exist. If no, D13-3 and test (cj) are not built and
  nothing else changes.

**Amendment 12a, 2026-12-08 (open).**

- **U101: The speed-up buys the nose, not a steeper path. Keep option A as decided, and fly card 10 row 2 both
  ways?** At 100 km/h the routine 8 m/s follows 29 % of slope; at 135 km/h your measured climb follows 25 %
  (mean) to 33 % (peak), and getting there costs about 32 m of height and 13 s. With `speed_lift` off he would
  stay at 100 km/h and climb the routine 8 m/s (the full climb is closed under 135 km/h either way, D12-11).
  recommend: yes, build A as decided and fly row 2 once with it and once without; why: it is two small
  functions, and the trace of the two runs shows which one clears the ridge higher. Where A clearly earns its
  place is a short hard climb (a ridge seen late), not a long flank.
- **U102: With the bound at 135 km/h, ground of about 30 % to 35 % is given up. Accepted as yours (U93)?** Bench:
  a 30 % flank 43 m to 44 m lowest; a 35 % flank into the ground, where the 100 km/h bound read 45 m on a climb
  (10 m/s at 106 km/h) that card 9c showed he does not hold with the nose. recommend: yes; why: the 100 km/h
  number was never real, and U93 already says ground beyond him is the player's.

*Superseded 2026-12-08 (answered above; kept for the record):* **Amendment 12, 2026-12-08 (open).** Already decided by the user's words and built into 1.22, not asked again:
the step is 20 % of the collective's travel and the checks are at 1 s, 2 s and 3 s; a rotor that keeps falling
with the collective lowered is an engine out and out of scope; the give-back is gradual and finds the
sustainable collective; the too-high value is cleared when the climb ends, read as a vertical speed of 3 m/s
or less outside hover.

- **U98: The break-offs were the pedals running out, not the rotor protection (1.22 (1)). The rotor line took
  back 0, 9 % and 11 % of the travel; your rule takes 20 % a step. Build your rule as well as the pedal bound?**
  - **(a) Both.** The pedal bound (D12-1) is what stops the break-offs. Your rule replaces the rotor line's
    take-back: firmer than today on the way down, much slower and steadier on the way back.
  - **(b) The pedal bound only**, the rotor line as it is.
  - recommend: **(a)**; why: today's line handed the collective back to the top in 3 s and the rotor sagged
    again 2.6 s later; your slow give-back is the part that fixes that. Its cost is a deeper first take (20 %
    where the line took about 10 %). It will act rarely: the rotor sits at 88.5 % to 89.6 % with the collective
    at its top at every speed flown.
- **U99: At 100 km/h in a full climb the right pedal runs out. He now takes a little collective off to keep the
  nose (D12-1). Is that what you would do, or would you let the speed rise toward 140 km/h instead?** recommend:
  less collective, as designed; why: it keeps the speed you set and it is the first-rank choice (the nose stays
  his). Letting the speed rise is the plan's parked hover strategy (P5, P6) and can be added to it in Stage 7.
- **U100: Two readings of your checks. (1) The 1 s, 2 s, 3 s clock starts when the collective has arrived at
  its lowered position (about 1 s after he starts lowering), because the rotor was measured to answer 1.3 to
  1.7 s after a lowering begins. (2) At 3 s a rotor that is already back at 89 % or more passes even if it has
  stopped rising. Both right?** recommend: yes; why: without (1) the first check fails on a rotor that is
  answering, and without (2) a recovered, level rotor costs another 20 %.


**Amendment 10, 2026-12-07 (open).** Already decided by the user's words and built into 1.20, not asked again:
the climb asked grows with what the ground needs and slowing for ground gets its own pace (*"approved."*); the
nose within a few degrees (*"A few degrees is ok"*); ground beyond him stays the player's (*"avoiding terrain
that is not within Petroviches capabilities remains Player's responsibility"*; U93); terrain flies the
performance end (*"terrain avoidance would fly performance"*); never under 100 km/h for ground (U90, U91; *Superseded 2026-12-08 (amendment 12a, 1.22 (8) D12-9)*: 135 km/h); the
collective's 0.4 /s (U69); functions, not fixed limits; a goal is not terrain; limits before protection before
routine.

- **U94: The cockpit readings stood still four times on card 8 (the ball, the control positions, rotor and
  engine RPM), for 9.5 s, 27 s, 77 s and 2 s. Were you looking away from the cockpit then (the F10 map, an
  outside view), around t 1064 s to 1122 s before "turn west"? And what should he do while he cannot read
  them?**
  - **(a) Fly on, bounded** (D10-6 as written): controls from his own last commands, pedals from the sideslip,
    no ball, and the collective raised at half pace and not above 0.8 because he cannot see the rotor RPM.
    Nothing spoken.
  - **(b) Hand back** with the existing line after a few seconds without readings.
  - recommend: **(a)**; why: you steer the route from the map while he flies, so (b) would end his flying
    every time you look. Its cost is a first-rank limit flown on a bound instead of a reading, on one flight's
    numbers; if a live source for rotor RPM is found (the investigator pass in Risks) the bound goes away. If
    you were **not** looking away, say so: then the readings stop for another reason and that is investigated
    first.
- **U95: On ground that needs it he may climb at up to 12 m/s and slow at up to 1.5 m/s² (about 5 km/h each
  second, the nose about 9° above its level attitude). Are those the right performance ends?** recommend: yes
  as first values; why: the bench reads the same lowest height from 10 to 15 m/s and from 1.2 to 2.5 m/s², so
  the choice is yours by feel, and 1.5 m/s² is the gentlest that still reads 48 m. Both are in-flight values.
- **U96: In a climb or a descent at 150 km/h, nose steady or ball centred?** The ball centres at a different
  sideslip for every collective position there (7° per 1.0). He can hold one, not both.
  - **(a) The nose holds its heading**; the ball sits up to about 0.05 off centre while he climbs or descends
    and returns in level flight (D10-5, D10-7 as written).
  - **(b) The ball stays centred**; the nose moves about 3° to 4° each way with the collective at 150 km/h
    (2° at 200 km/h, nothing at 250 km/h), smoothly, as a function of the collective.
  - recommend: **(a)**; why: your words were about the nose, and holding the nose with the pedals through a
    collective change is what a pilot does. (b) is one function added to the sideslip at rest, if the ball off
    centre bothers you in the cockpit.
- **U97: The parked flight modes (smooth, normal, performance): is this the reading you meant?** A mode sets
  how firmly a change **you command** is flown (the routine end). Ground does not pick a mode: it moves from
  that end toward the performance end only as far as the ground needs, and only for the climb and for slowing.
  recommend: yes; why: it keeps the modes item parked and unbuilt, gives it its seam (two named ends per
  value), and keeps hover and flat-ground flying exactly as they are.

**Amendment 9, 2026-12-06 (open).** Already decided by the user's words and built into 1.19, not asked again:
the collective keeps its 0.4 /s for a climb the ground needs (U69); no special rule for spooled-down engines,
the rotor RPM line reads engine RPM (U70); the 10 % rule for terrain following (2026-11-30); a need must be
real, and a goal is not terrain (2026-11-29); look ahead, not follow behind (2026-12-05); functions, not tables
or fixed limits (2026-12-06); overshoots that reach the goal are acceptable.

- **U88: Is Diagram 11 the design?** One ground line that the height plan follows; the floor line ahead as a
  need; the speed the ground allows. recommend: yes; why: each is one function of the ground ahead, each enters
  where an input already enters (a goal, the floor's bound, the speed cap), and nothing moves a control or
  switches on. The bench repeats sortie 14's 72 m with no look-ahead (75 m) and reads 91 m with the line.
- **U89: Ahead of him the floor protects 45 m at a 50 m floor (the floor less 10 %), with no trigger. Agreed?**
  Today's law ignores a rise under 10 % and, once it fires, climbs for the full 50 m. Here the routine plan
  aims at the full set height and the protection behind it is one continuous line at 45 m. recommend: yes; why:
  it is your *"10% also for the floor, temporarily"* without a trigger to tune (the trigger had 52 edges once),
  and the present-floor line stays at 47.5 m. It does narrow what protection alone guarantees from 50 m to
  45 m ahead of him, which is why it is asked and not assumed.
- *U90 and U91 below: answered 2026-12-06 (140 km/h), again 2026-12-07 (100 km/h), and a third time 2026-12-08 (135 km/h, amendment 12a; the note at the head of this section and 1.22 (8) D12-9).*
- **U90: On ground steeper than his climb, he slows by up to 50 km/h to keep the set height. Agreed?** At
  250 km/h the collective gives 6.2 m/s (card 3): ground steeper than 9 % cannot be followed there. With this,
  "altitude 100" at 250 km/h up a 15 % flank reads 69 m lowest and 61 s low on the bench; without it, 49 m and
  104 s. recommend: yes; why: it is your *"slow down enough to get lift, but speed delta should typically not
  exceed 50 km/h"*, as a function of the ground ahead. It differs from U84 (a commanded climb at 250 km/h is
  flown slower in climb, speed held): this applies only when real ground asks, never for a commanded height.
- **U91: To keep the floor itself he slows further, as far as 100 km/h. Agreed?** Your words were "typically"
  50 km/h and "slowing to 100 km/h is overkill". On the bench a 15 % flank at 250 km/h with the give capped at
  50 km/h leaves him 26 m above ground and under the floor line for 66 s; a 25 % flank ends in the ground.
  Uncapped (never under 100 km/h): 47 m, and 33 m on the 25 % flank. recommend: yes; why: the floor is the
  untypical case, and rank 2 (a real protective need) comes before the routine speed. The alternative is to
  keep the 50 km/h cap and take over by hand on steep ground.
- **U92: For the mountain legs, 2000 m of look-ahead?** It is your tuning value
  (`belief.terrain_ahead.TERRAIN_LOOKAHEAD_M`; 10 rows of 3 plus the point beneath is 31 points, inside the 32
  the wire carries), no code. Bench at 250 km/h: a 150 m ridge 41 m → 48 m lowest; the world model's heading
  105 at "altitude 100", 25 m → 76 m, and 46 s → 8 s low. recommend: fly rows 1 to 9 at your 1000 m, then set
  2000 m for rows 10 and 11; why: the card then shows both, and 1000 m is what today's law was accepted with.
- **U93: Ground he cannot out-climb even slowed to 100 km/h: for now he flies what he has and says nothing
  new. Agreed?** Stretches of 30 % are on two of the card's legs. recommend: yes for this stage; why: you own
  navigation, the priority is a working mode 1, and a warning ("terrain", or the hand-back line) is a callout
  to design with you, not a flight-law input. If you want it now, say so and it becomes its own small item.

**Amendment 8, 2026-12-06 (open).** Already decided by the user's words and built into 1.18, not asked again:
the sideslip at rest is a function, not a table (*"Yes, I agree to functions ... Highly recommended."*;
*"Don't build the table."*); no fixed limit on the learnt part (*"a fixed limit like this will sometimes be
appropriate and sometimes cause unwanted behaviour"*); on heading means the nose (U77); below 150 km/h is
Stage 7's.

- **U87: When he takes the aircraft with the ball out, should he fly a small heading change straight away to
  put the nose back on the heading it had?** Hand-flown, the ball is usually out at a take (five of six takes
  on cards 2 to 6; by up to 12° of sideslip). The pedals then centre the ball within a few seconds, and the
  nose swings by that much; that part is the aircraft's and happens whatever the law does. What differs is how
  the nose gets back to the heading it had at the take:
  - **(a) A small planned change at once** (D8-3 as written). He knows from the function where the aircraft
    rests, so he turns the flight path by the difference as an ordinary S-shaped heading change. Bench: nose
    back inside 1° in 6 to 12 s, with 6° to 15° of bank for a few seconds right after the take.
  - **(b) Keep the flight path.** No bank at all; the nose swings and stays, and the heading he then holds and
    reads back is up to 12° from the one the nose showed at the take.
  - **(c) As today.** No bank to speak of (2° to 4°); the nose swings 8° to 12° off and creeps back over 30 to
    65 s (cards 4 and 5). You called card 5's take acceptable (*"If the desired 150 km/h and alt was
    maintained, then that is ok."*).
  - recommend: **(a)**; why: the goal stays the heading the nose had (U77), it is reached in about 10 s where
    it took 30 to 65 s, and the learnt part then stays small at every take, which is what lets a speed change
    right after a take start from the right value. Its cost is a visible bank of up to about 15° in the first
    seconds after a take made with the ball far out. If that reads as "something jumps at the take", (c) is
    one line different and costs nothing else in 1.18.

**Amendment 7, 2026-12-06 (open).** Already decided by the user's standing words and built into 1.17, not asked
again: no fixed limit on the sideslip at rest (*"a fixed limit like this will sometimes be appropriate and
sometimes cause unwanted behaviour"*); on heading means the nose (U77); the plan is not chased when the aircraft
trails it as expected (*"do not overcorrect"*).

**Main-loop addition 2026-12-06 (not the architect's text): the lift lost to vertical speed as a function of
speed.** User, verbatim, on the main loop's proposal to set `lift_per_vs_table` from cards 3 and 4: *"take the
lift loss in. That too is really a function of speed, not a table."* Measured (`replay_one_law.py` per-change
fits): 0.42 and 0.43 at 150 km/h (card 4), about 0.50 at 200 km/h (0.42 to 0.67, cards 2 to 4), 0.57 to 0.97 at
250 km/h (cards 3, 4; about 0.8 on descents). `aircraft-layer/research/2026-12-06-mi24-wing-lift-share.md` gives
the physical shape: a rotor part plus a wing part that grows about with airspeed (the wing's angle-of-attack
change is about `vs / V` while its lift slope grows with `V^2`). So the build replaces `lift_per_vs_table` with a
function of indicated airspeed of that form, `rotor + wing_per_kmh x V`, both coefficients fitted to cards 2 to 4
(the fit and its residual stated), bounded to a stated sane range, the same `lift_per_vs_scale` on top, and 0 for
a missing or non-finite speed (as `lift_ahead` already does). Above 250 km/h nothing is measured; the function is
used there as fitted and the 280 km/h stage reads it.

**U86 answered 2026-12-06 (user, verbatim): *"U86, seems acceptable as long as the heading first stabilizes close
to the goal."*** So the slow creep is accepted only after the nose has first settled close to the goal. Main-loop
reading, for card 5's go: after a speed change the nose first settles within 2° of the goal heading (U79's 2°),
then creeps in. Speeding up meets that (card 4: on the heading at arrival). **Slowing from 250 to 150 km/h is
expected not to**: the learnt value starts from 250 km/h's 0° while the aircraft rests at 7.3°, so the nose first
settles up to about 7° off. Whether the per-aircraft seed table is built now or after card 5 went back to the
user the same day, and the answer (verbatim): *"for U86 I meant "I recommend accepting the 15–20 s for now".
Don't build the table."* So **no table**; the creep after a slowing-down is accepted as it is, and card 5 reads it.

- **U86: After a speed change at low speed, the nose comes onto the heading over about 15 to 20 s. Is that
  acceptable for now?** At 150 km/h the aircraft flies 7° sideways, at 250 km/h none, so a speed change moves
  the nose's resting place by up to 7°. Today he ends 4° off and stays there. With 1.17 he ends on the heading,
  but only after he has re-learnt the sideslip at rest, which he does at rest: about 17 s for 4° (flown), up to
  25 s for 7° (bench). Speeding up it is quicker, because he already learns on the way (card 4: on the heading
  at arrival). The alternative is a per-aircraft table of the sideslip at rest by speed (three values measured:
  7.3° at 150, 1.7° at 200, 0° at 250 km/h), so the nose stays on the heading through the change and the
  learning only trims what is left. recommend: accept for now, and add the table only if card 5 reads the nose
  more than 2° off the heading for longer than 20 s after a speed change; why: the table needs values below
  150 km/h that nothing has measured, it is the smaller fault of the two, and the card reads exactly this.

**Amendment 6, 2026-12-05 (answered the same day, user verbatim: *"diagram accepted. Questions - as recommended."*).** So Diagram 10 is accepted and U81 to U85 are as recommended below: U81 yes, U82 yes (no learning), U83 not now, U84 yes, U85 yes. Already decided by the user and built into 1.16, not asked again: no fixed
collective floor in the one law; no rotor overspeed guard; the plan re-timed to what the aircraft gives, not
lazy.

- **U81: Is this what "not lazy" means, as the card's go?** A 100 m height change at 200 km/h is inside 2 m of
  its goal, for good, within **22 s** when he can give the planned 8 m/s, with the plan never slowed; and when
  he cannot, it arrives **no more than 3 s after** a plan drawn from the start for the rate he actually held.
  recommend: yes; why: the plan alone takes 19.5 s and the bench flies 19.5 s to 19.7 s, so 22 s leaves the
  aircraft 2.5 s; waiting costs 0.9 s to 2.4 s on the bench against knowing the rate beforehand. Speed and
  heading keep the goes card 2 met.
- **U82: Nothing is learnt in flight. Agreed?** The main loop's (3) said "learnt in flight" and you answered
  *"3 - yes"* with *"dynamically in the air"*; on 2026-12-04 you said *"drop the idea about learing during
  flight and the aircraft memory."* This design follows the second: the plan waits step by step from the gap it
  sees, and the lift the vertical speed takes is one measured per-aircraft value by speed. Nothing is carried
  from one change to the next. recommend: yes, no learning; why: it does what you asked for and has no memory
  to go stale; a learnt rate would save at most about 2 s on a change the aircraft cannot keep up with.
- **U83: A line at your 10 m/s of sink, now or when a card shows the need?** With the floor gone, a descent is
  bounded by the plan (8 m/s), its build-up, and the collective's pace. A further line would stop the law
  asking downward at all once the measured sink reaches 10 m/s. recommend: not now; why: on the bench the sink
  never passes 8.1 m/s in any case tried, so the line changes nothing; card 3 prints the largest sink, and the
  line is one small addition the day it reads over 8.5 m/s.
- **U84: At 250 km/h a 100 m climb may want more collective than there is. For card 3, is a slower climb at the
  held speed acceptable?** You described your own way: *"If climbing at fast speed, collective may not be
  enough, so pitch up a bit, allow speed to bleed off a little, then reaccelerate once at desired alt."* This
  amendment does not build that. He would climb at what the collective gives, the plan waiting, speed held.
  recommend: yes for card 3; why: you set the order (*"Priority is getting a working mode 1 ... then we can
  tune what the limits are"*), and the card will show how much climb 250 km/h leaves, which is the number the
  later change needs.
- **U85: Does the routine descent stay 8 m/s, with the collective wherever that needs it?** Your figure was 8
  to 10 m/s at about 30 % of collective. Card 2 measured 6.1 to 7.0 m/s at 25 % (200 km/h); 8 m/s is expected
  to need about 15 % to 20 %. recommend: yes, keep 8 m/s as the goal and let the collective follow; why: it is
  the limit on the goal you agreed to, and card 3 prints the collective it took at 200 and at 250 km/h, so you
  can change the rate with the number in front of you.

**Amendment 5, 2026-12-05 (answered the same day, user verbatim: *"Diagram accepted. U79, U80 as recommended"*).**
So: Diagram 9 is accepted; **U79** yes, the numbers below are the next card's go (1.15 (6)), replacing U77's 5° and
2°; **U80** yes, a routine speed change puts the nose at most 10° below the horizon, so `speed_accel_cap_mps2` goes
from 1.4 to about 0.9 m/s² (the build sets the exact value so the total with the speed correction stays inside 10°).

- **U79: Is this what "S-curve without oscillation" means, for the next card?** Past the goal at most once and
  by at most: **2° of nose** for a heading; **2 m, or 2 % of the change if that is more,** for a height;
  **3 km/h** for a speed. After that, back through the goal by at most **0.5°, 1 m, 1 km/h**. The nose inside
  1° from 10 s after the roll-out. On a speed change the nose itself reverses by more than 2° at most once on
  the way. recommend: yes, as the card's go; why: your words ask for no back-and-forth, and a single small
  pass with no return is the nearest thing a flying aircraft gives; the sizes are what the bench reaches with
  room to spare for heading (under 1°), what the speed already does (0.5 km/h past), and what the height does
  once the lift row gives what it is asked (0.4 m past on the replay; 1.9 m as flown). It replaces U77's 5°
  and 2°. If you would rather have **nothing** past the goal at all, say so: the plans would then stop short
  on purpose and creep in, which is slower by a few seconds on every change.
- **U80: For a routine 50 km/h speed-up at 200 to 250 km/h, how far down do you put the nose yourself?** Today
  the speed plan asks 1.7 to 2.1 m/s², which is the nose 14° down and the whole collective at 250 km/h.
  recommend: no more than 10° below the horizon for a routine speed change (about 1.2 m/s² in all; 200 to
  250 km/h in about 20 s, where card 1 took 18 s with the nodding); why: at 14° the collective reaches its stop
  and the rotor 88.6 %, and D5-6 then has to ease the plan anyway. Your number sets the speed plan's top
  acceleration, an existing value (`speed_accel_cap_mps2`, 1.4 m/s² today, to which the speed correction adds
  0.4 to 0.8 m/s²; it would become about 0.9 m/s²), not a new rule. Nothing is changed until you answer.

**Not a question, said once:** the lift row gives 0.74 of the upward acceleration it asks for (D5-5). It was
found in this pass, it is the whole of the height overshoot, and its cause is not known yet. The build finds it
first; if it turns out to be the aircraft and not the law, it comes back to you as its own design question.

**Amendment 4 answered 2026-12-05 (user, verbatim):** *"U76 - yes. And I can change the tuning.toml values to whatever
is needed during BL-B154."*; *"U77 - yes for \*nose\*. Note that with cross wind the actual velocity vector may not have
the same heading."*; *"U78 - yes, let's first see how flight law behaves and SAU stage only if needed"*. So:
**U76** yes: the next one-law card flies with `MAX_TURN_BANK_DEG` 30° (the card names the `tuning.toml` line; the user
sets tuning values as BL-B154 needs). **U77** yes **for the nose only**: nose at most 5° past and inside 2° from 10 s
after the roll-out, no swing over ±1° after 20 s; **the "direction of flight at most 3° past" criterion is dropped**,
because in a crosswind the velocity vector's heading differs from the nose's at rest. D4-2 must hold that in mind:
the steered heading is the air-relative direction (nose + sideslip − sideslip at rest), never the ground track, and
whether the exported sideslip is air-relative in wind stays unverified (cards in calm air until it is). **U78** yes:
the SAU stage only if a swing is still there once the law has flown.

**The plan check's carried question (speed and height share the heading's follow-behind lead bound), answered
2026-12-05 (user, verbatim):** *"Speed and height change slower, so it may be alright because of that. But it should
still use the look ahead rather that follow behind logic. Everything really, should use look ahead logic, that's how a
human is supposed to fly as well, anticipating what is going to happen and reacting early."* So D4-1 is built for
**speed and height too**, not heading only (the Risks entry that kept their old bound is superseded), and **look ahead,
not follow behind, is a standing principle of the law**: where a predicted value is available, the law acts on it, not
on the measured one after the fact. The Stage 1 continuation's implementation note lists the places that still follow
behind, for the next design pass.

**Amendment 4, 2026-12-05 (as asked). None of the three blocks the build; the recommended answers are what the plan
has. The hand-back at the end of the flight is not a question: answered 2026-12-05 (user, verbatim): *"I was not
paying attention and had my joystick in a bad position, that caused it. No need for actions."***

- **U76: Your tuning file sets the ordinary turn's bank limit to 45° (the default is 20°; a break is 40°). Fly
  the next card with it at 30°?** recommend: yes, 30° for the one-law cards, and decide the lasting value after
  that card; why: at 250 km/h the aircraft held 21° to 26° level with the collective on its stop and the rotor
  at 89.3 %, so 45° does not turn it faster there, it only decides how far the roll-in goes past what can be
  held, and the pedals fall behind while the collective is on the stop. The law must fly sanely at 45° as well;
  the bench runs it at 40°.
- **U77: Is this what "on the heading" means after a turn: the direction of flight no more than 3° past, the
  nose no more than 5° past and inside 2° from ten seconds after the roll-out, no swing over ±1° after 20 s?**
  recommend: yes for the next card; why: the nose's 5° is what the pedals leave today (4° to 7.5° measured), and
  the card finds the pedal numbers; your *"Heading I'd like to keep quite stable"* is the 2° and the ±1°.
- **U78: The SAU stage sits after the 250 to 280 stage, and is built only if a swing at rest is still there
  once these changes have flown?** recommend: yes; why: *"First priority is to get the Mode 1 fying to work"*,
  and with a channel on, the hold was worse than with all off (bank sd 3.67° against 0.33°), so it is its own
  piece of work with its own measurements.

**Answered 2026-12-04 (user, verbatim):** *"U75 - yes"* and, on the plan check's carried question (the sortie-15-magnitude raise checked on the bench only, before Stage 1 flies): *"The worst pitch-up case - use the bench"*. So the engine factor stays as 1.13 has it, and that case is checked by toy test (o4) only; it is not flown on purpose.

**Amendment 3, 2026-12-04 (answered above). It did not block Stage 1's build: the recommended answer is what the plan
already has.**

- **U75: The engine factor, now that the flight has shown how it works: keep it as it is (a raise starts at
  0.2 /s with the engines at 83.5 % and below, and has the full 0.4 /s from 86 %)?** recommend: yes, keep; why:
  from 78 % engine RPM a raise of 1.0 at 0.4 /s cost 4.2 % of rotor RPM and was still falling at 1.47 %/s, where
  from 88 % it cost 1.7 % at 0.78 %/s; at 0.2 /s it cost 2.5 % at 0.59 %/s. So half the pace does what you asked
  of it. The two other ways, and what each costs: **stricter** (the factor reaching to 90 to 92 % engine RPM)
  would cover the later, deeper part of the droop, but slows 8 to 61 % of ordinary flying time in the passed
  sorties and takes a pull-out from 3.3 s to about 4 s for the same raise; **none** would be fair on these three
  raises alone (the rotor never went under 93.6 %, with the line's zero at 88 %), but none of them went to full
  collective.

**U72 to U74** (Stage 0 analysis, `stage0-analysis.md`): answered 2026-12-04 (user, verbatim): *"as recommended."* So: U72 yes (Stage 1 may be built now; flight 2
is flown before Stage 1's card); U73 yes (U71's hand-back list gains "yaw rate beyond 40 °/s for 2 s", first cut);
U74 no new rule (Stage 1's toy test (o) replays the three pitch-ups first). **Folded in by amendment 3:** U72 in
section 7 (and flight 2 is flown: *"flight available, proceed"*); U73 in section 3, U71, 1.13, the Co-moving
Fields and test (v); U74 in 1.13 and test (o4). *(Superseded 2026-12-04 (amendment 3): "To be folded into the plan
by the next amendment.")*

*Text of U72 to U74 as asked (`stage0-analysis.md`):*

- **U72: May Stage 1 be built now, with flight 2 flown before Stage 1's card?** recommend: yes; why: the bench
  work flies nothing and the card stays at 1.00 to 1.06 g, but the plan names the 1.4 g steps as blocking Stage 1.
- **U73: Should U71's hand-back list gain a yaw-rate threshold?** recommend: yes, as a first cut "yaw rate beyond
  40 °/s for 2 s"; why: the state that ended the first flight (yaw spin at 56 to 81 °/s, nose and bank inside
  limits, sink under 6 m/s) crosses none of the three thresholds.
- **U74: Should the control-left line, or the pace, treat the collective above about 0.85 at 200 km/h and above
  as its own input?** recommend: no new rule; first let Stage 1's toy test (o) replay the three pitch-ups beside
  sortie 15; why: one law, and the plan's existing parts are meant to cover it.

**Answered 2026-12-04 (user, verbatim):** *"U63 - as recommended"*, *"U64 - Nose between +-20 deg. ... Look at the logs
and suggest a value. Bank limits ok."*, *"U65 - as recommended"*, *"U66 - as recommended"*, *"U67 - as recommended"*
(in full in Part 1).

**Answered 2026-12-04 (user, verbatim):** *"6 deg/s - OK"* (U68); *"U69 - see above"*, the above being *"10s for 100%
does sound very slow though. 5s is better."* with the 2 s move *"rare and should not be part of Petrovich normal
flight"* (U69); *"U70 - no special rule, let the rotor RPM law handle. Rotor RPM rule must take the engine RPM value as
input"* (U70; in full in Part 1).

U63 to U70 are answered: U68 yes (6 °/s); U69 the same pace, 0.4 /s at most, no faster exception for ground; U70 no
separate rule, engine RPM is an input of the rotor RPM line. **Amendment 2a adds no decision.** Its local choices are
stated where they are made (1.12): the height reference's jerk kept at 0.2 /s of collective under the 0.4 /s top; the
engine factor dividing the whole raise side; no bound on the stick's rate of change.

U63 to U67 are answered. Amendment 1 added none. **Amendment 2 added three, written out in Part 1 and answered above:**

- **U68: nose rate at most 6 °/s, changing by at most 8 °/s²?** recommend: yes; why: from his own nose changes.
- **U69: a climb the ground needs keeps the collective's 0.2 /s pace?** recommend: yes for now; why: no protective
  exception yet, and Stage 4 shows whether the look-ahead is early enough.
- **U70: no slower raise for spooled-down engines?** recommend: none; why: 0.2 /s was that rule's slowest pace, and
  the rotor RPM look-ahead reads the effect directly.

### 8. The rest of the plan against the user's words, once more (amendment 1, 2026-12-04; amendment 2 rows 24 to 37)

Asked of every part: is this a rule with a threshold where he wants the law itself, or an action with no lead
where he wants an expectation? Everything found is listed, including what is left as it is.

| # | Where | What it is | Verdict |
|---|---|---|---|
| 1 | 1.8, control left 0.5 and 0.3 | two thresholds and a dead band | **changed**: one line (1.8) |
| 2 | 1.2, pace "under the hold threshold" | a threshold | **changed**: in proportion to control left (1.2) |
| 3 | 1.8, row order pitch, roll, yaw, lift | a fixed order where he said there is none | **changed** among the turning rows; lift stays after them (sane values, rank 1) |
| 4 | 1.7 and section 4, stick on a lowering | "no lead" | **changed**: expectation by state (1.7a); the airframe's part is still followed, and said so |
| 5 | 1.7, fixed cells | fixed values where he doubted fixed values | **changed**: sized by load and speed |
| 6 | 1.8, "unwanted" = moving away from the target, and "the stop on the correcting side" | two sign tests | **changed (amendment 1a)**: the unwanted rate is the rate less the law's own wanted rate, and `left` is measured to the nearer stop. The away-from-target test is used only in the replay over today's logs, labelled. *(First verdict, superseded: "left, flagged".)* |
| 7 | Section 3, rotor RPM ceiling "down at 0.3 /s under 88 %" | a threshold of the same kind as 1 | **changed (amendment 1a)**: a line in the RPM margin, same form as control left; replayed. *(First verdict, superseded: "left, flagged".)* **Amendment 2:** the line now reads the RPM 1 s ahead and is bounded to the pace (0.2 /s per %, −0.2 to +0.2 /s). |
| 8 | Section 3, blade stall "no rise within 20 km/h of the limit" | an edge | **changed (amendment 1a)**: a line in the speed margin; first cut, the logs cannot size it. *(First verdict, superseded: "left, flagged".)* **Amendment 2:** slope 0.01 /s per km/h, bounded to the pace. |
| 9 | Section 3, engines spooling, 0.2 /s at 74 % to free at 93 % | a ramp between two numbers | left: continuous already |
| 10 | 1.4, held heading slack 0; break acceleration slack 0 under 200 | hard zeros | left: the first is his words (*"Heading I'd like to keep quite stable"*), the second is U65, open **Amendment 2:** U65 is answered yes. |
| 11 | 1.4, held speed or height: slack falls from 1 to 0 over 10 % | a ramp | left: his number, continuous |
| 12 | 1.2, lead bound: the reference waits when it is too far ahead | a clamp | left: a limit on the reference, approached smoothly by the square-root profile  **Amendment 4 (2026-12-05): changed for heading.** As built the clamp also copied the measured rate into the reference, which stepped the wanted bank by 20° to 25° and carried the reference past its goal. Now the reference's clock slows and nothing is copied (1.14, D4-1) |
| 13 | 1.7, pedals at speed: ball and damping, no expectation against speed | an action with no lead: slowing down needs right pedal, speeding up left, and he knows it before the ball shows it | **changed (amendment 1a)**: an expected pedal movement with the speed reference, sized by the measured trim pedal by speed (1.7a). *(First verdict, superseded: "left, flagged".)* |
| 14 | 1.7, roll row: no expectation of the roll a collective movement brings | no lead | left: the cell is 0 in the fits; nothing to expect |
| 15 | 1.5, stick moving the lift and the lift moving with nose and bank | the reverse of 4 | left: already in the solve (1.7a, last paragraph) |
| 16 | Section 3, terrain "relief under 10 % ignored", hold-or-follow mode | a threshold and a small state machine | left: his rule (the 10 %), and it changes a goal, never a control |
| 17 | Section 2, a take in over 5° of bank keeps it (H5) | a threshold | left: his words (2026-11-24) |
| 18 | 1.2, low-speed schedule to 150; near-hover blend 25 to 80 km/h | ramps | left: continuous; Stage 7 re-examines the blend |
| 19 | Section 5, a take below 100 km/h uses today's law | a threshold | left: his decision (A4), U66 open **Amendment 2:** U66 is answered yes. |
| 20 | Section 3, vortex ring sink by speed; nose, bank, rate limits; 280 | limits | left: *"We can define numeric limits"* |
| 21 | Section 2, ball below 0.5 g reads nothing | a validity weight, 0.5 to 0.7 g | left: a fact about the instrument, continuous |
| 22 | 1.7a, `d_down`: a lowering's expectation is a third of a raise's | two values by direction | left: it multiplies a movement so nothing steps. It is a measured asymmetry with no physics behind it, and the constants table says so |
| 23 | 1.7a, `f` bounded to −0.5 to 2; load bounded to 0.5 to 2 g | clamps | left: sane-value bounds with stated sources |

Amendment 2, 2026-12-04. Asked of every part this time: can this path move a control, or a wanted rate, by a large
amount in one step, or faster than the user would?

| # | Where | What it is | Verdict |
|---|---|---|---|
| 24 | 1.8, collective bound 0.8 /s; Diagram 2 "the collective is free" | a rate four times the pilot's normal one | **changed**: one pace, 0.2 /s, both ways (1.11) |
| 25 | Section 3, the rotor RPM line reads the level only | a limit that reacts after the RPM has gone | **changed**: reads 1 s ahead, same form |
| 26 | Section 3, no bound on the rotor RPM's high side | a missing limit; a gradual lowering reaches 101 % too (measured) | **added**: a line of the same form on the lowering |
| 27 | Section 3, the lower bounds −0.8 /s (control left) and −0.3 /s (rotor RPM, blade stall) | a faster protective lowering | **changed**: −0.2 /s, the user's decision; the exception is one number if a flight asks for it |
| 28 | 1.8, movement bound 2.0 /s for sticks and pedals | above the pilot's fastest (1.48 /s stick, 0.78 /s pedal) | **changed**: 1.5 /s and 0.8 /s |
| 29 | 1.6, "bounded per axis" with no number; no bound on the change of a wanted rate | a missing bound: a target step asked the full rate in one step | **changed**: 8 °/s² and 25 °/s² on the asked rate, 20 °/s² and 60 °/s² on the correction |
| 30 | 1.6, U64: nose rate 10 °/s, nose ±15° | the user's numbers differ | **changed**: ±20°; 6 °/s pending his word (U68) |
| 31 | 1.2, "pace falls at once" | a step in the asked rate | **changed**: falls at most 2.0 per second |
| 32 | 1.4, slack values switch with the state | a step in the shares while lift is short | **changed**: move at 2.0 per second |
| 33 | 1.2, the references' jerk at speed (existing 5 m/s³) | asks lift and nose faster than the paces deliver; the reference would run ahead and wait | **changed**: 1.1 / 1.0 / 3.4 m/s³ from the paces |
| 34 | 1.4, `c_ceiling` not defined once the ceiling is a rate | a gap: with a paced collective, "short" could have meant "not there yet" | **defined** (1.11): the pace is not a shortage |
| 35 | Section 3, engines' spool line, 0.2 /s at 74 % to free at 93 % | continuous already | left; it can no longer bind. U70 |
| 36 | Shared output stage, 4.0 /s | a rate above every bound of the new law | left: shared with today's law and never reached by the new one (test (j)) |
| 37 | Section 3, `a_need` up to 5 m/s²; 1.7a "at full strength"; row weights `1 / max(left_i, 0.1)` | large demands | left: each is delivered through the bounded controls. `a_need` at the collective's pace is U69 |

Amendment 2a, 2026-12-04. Rows above that it changes: 24 (the pace is 0.4 /s at most, about 0.2 /s in a routine
change), 26 (**withdrawn**: no high-side line), 27 (the lower bounds are −0.4 /s), 30 (6 °/s accepted), 33 (the
height jerk stays 1.1 m/s³ and now stands for the routine pace, not the top), 35 (**withdrawn** from the new law;
see 40), 37 (U69 answered: the same pace). Asked of every part this time: is this a separate rule where he wants an
input to the law, and does a small change move a control as fast as a large one?

| # | Where | What it is | Verdict |
|---|---|---|---|
| 38 | 1.11, one collective pace for every size of change | a small height correction would open at the same rate as a full raise | **changed**: the top is 0.4 /s, a routine height change asks about 0.2 /s through its jerk (1.12). No new mechanism |
| 39 | 1.11, rotor RPM line blind to engine RPM | a prediction that leaves out what he says decides it | **changed**: the engine factor divides the raise side (1.12) |
| 40 | Section 3, engines' spool line (row 35) | a special rule beside the rotor RPM line; at 0.4 /s it would bind again below 80.3 % | **withdrawn** from the new law; 39 does its work |
| 41 | The engine factor's two ends, 86 % and 83.5 % (amendment 2b; was 78.5 %) | a ramp between two numbers, of the same kind as row 9 | left: continuous, one straight line; the ends are the range of the data |
| 42 | `line_rpm` divided by the factor only while it is positive | two branches by sign | left: both are zero where they meet, so nothing steps; a lowering must not be slowed by the engines |
| 43 | 1.8, stick and pedal movement bounds 1.5 /s and 0.8 /s, the same for a small and a large movement | he says small ones are fast and large ones gradual | left as top rates. The shape comes from what is asked (8 °/s², 25 °/s², `K_rate`), derived inside his range; a bound on the stick's own rate of change is **not taken**, for the delay margin (1.12). Test (t) and Stage 2 check it |
| 44 | Section 6, test (o), the toy check with the stick's bound | did not cover the collective moving at the same time, or say why the stick's rate of change is free | **widened**: (o1) to (o3) |
| 45 | 1.11, rotor RPM high side | a line the game does not need | **withdrawn**, his word |

### Appendix: diagrams superseded by amendment 1 (2026-12-04)

Kept for the record. Diagram 2 led only on a raise and held or lowered the collective at two thresholds. Diagram 3
had the two thresholds as branches.

*Diagram 2 as first reviewed:*

```mermaid
sequenceDiagram
  participant G as Goal
  participant L as Law
  participant C as Controls
  participant A as Aircraft
  G->>L: more lift wanted, for example ground ahead
  L->>L: lift short by X, solve the movement
  L->>C: collective up a little, stick forward 0.29 of it, right pedal 0.23 of it
  C->>A: all three move in the same step
  A-->>L: nose acceleration, lift gained, yaw, 0.1 s later
  L->>L: nose rising faster than wanted? add forward stick now
  L->>L: forward stick left over 0.5? keep raising
  L->>C: next small movement
  Note over L,C: stick left under 0.5, the raise holds
  Note over L,C: stick left under 0.3, the collective comes down
```

*Diagram 3 as first reviewed:*

```mermaid
flowchart TD
  S["Each step"] --> Q1{"Enough stick and pedal left<br/>to stop what is going wrong?"}
  Q1 -->|"no, under 0.3 left"| DOWN["Collective comes down<br/>changes wait"]
  Q1 -->|"marginal, under 0.5"| HOLD["Collective may not rise<br/>changes slow"]
  Q1 -->|yes| Q2{"Enough lift for everything asked?"}
  Q2 -->|yes| ALL["All changes proceed<br/>at their pace"]
  Q2 -->|no| Q3{"Is the ground the reason?"}
  Q3 -->|yes| GRD["Height keeps its demand<br/>bank eases, speed lends up to 10 %"]
  Q3 -->|no| RTN["Held values lend up to 10 %<br/>changes in progress slow together<br/>heading hold does not give"]
  DOWN --> BACK["Comes back by itself<br/>when the shortage ends"]
  HOLD --> BACK
  GRD --> BACK
  RTN --> BACK
```

### Appendix: diagram superseded by amendment 2 (2026-12-04)

Diagram 2 as reviewed with amendments 1 and 1a. The user objected to "plenty of stick left, the collective is free":
the collective is bound by the rotor RPM as well, and moves gradually. Diagram 3's box read "up freely with plenty
left", and Diagram 4's third group was "Collective ceiling" with four lines and no pace; both were edited in place.

**Amendment 2a (2026-12-04) edited Diagrams 2 and 4 in place, after "Diagrams OK".** No diagram was redrawn, so none
is copied here. Diagram 2: "at most 0.2 per second" and "keeps its normal pace, 0.2 per second" became 0.4 per second;
"engine RPM" joined the state that is read; the note "engines spooled down, the raise starts more slowly and frees as
they come up" came in; the note "on a lowering, rotor RPM heading for 101 percent, the lowering slows" went out.
Diagram 4: the box "Normal pace, up and down, 0.2 per second" became "Pace, up and down, at most 0.4 per second, stop
to stop in 5 s"; the rotor RPM box lost "low side" and gained "a raise counts for more with engines spooled down"; the
boxes "Engines spooling, as today, now never under the normal pace" and "Rotor RPM, high side, a lowering slows as the
RPM heads for 101 %" went out. Diagram 3: caption only.

```mermaid
sequenceDiagram
  participant G as Goal
  participant L as Law
  participant C as Controls
  participant A as Aircraft
  G->>L: more lift wanted, or less
  L->>L: read the state, speed, load, angle of attack, climb or sink
  L->>L: expect what this collective movement does to nose and yaw in this state
  L->>C: collective moves a little, stick and pedal move with it by what is expected
  Note over L,C: raise from level at 250, stick forward about 0.29 of it, right pedal 0.23 of it
  Note over L,C: lowering out of a climb, stick a little aft, left pedal 0.23 of it
  Note over L,C: lowering from level, pedal with it, stick forward as the sink builds
  C->>A: all three move in the same step
  A-->>L: nose acceleration, lift, yaw, 0.1 s later
  L->>L: nose not doing what was expected? correct the stick now, at full strength
  L->>L: stick left to stop it, much, some, little?
  L->>C: next small movement, collective as fast as the stick left allows
  Note over L,C: plenty of stick left, the collective is free
  Note over L,C: less left, it rises more slowly, in proportion
  Note over L,C: less still, it comes down, in proportion
```
