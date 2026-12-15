# Alignment: BL-B154, one flight law for mode 1

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its controls and
its flight law are simulated game systems; nothing here touches real hardware.

## Goal check — 2026-12-04

**Verdict:** CONCERNS. The goal makes sense and the why is clear. Three fillings a planner would reach for
first would each break a named expectation (findings 1, 2 and 3). Four answers are needed from the user
before an architect pass.

Branch `feature/bl-b154-one-law` at `be4cf643`. Sources: **FB3** = `docs/acceptance/2026-12-03-sortie-feedback.md`
(the specification), **S11..S15** = the sorties in `2026-11-30-sortie-feedback.md`, **24** = `2026-11-24-sortie-feedback.md`,
**FC** = `plans/flight-control/explore-notes.md`, **LV** = `plans/flight-lift-vector/explore-notes.md`, **INV** =
`inventory.md`. No technique is chosen or judged here.

### Why

The pilot hands Petrovich the controls to do something else: *"look out, map, radios, navigation"*, and the 9K113
(FC, 2026-10-31). He can only look away from a Petrovich whose flying he can predict. Today neither he nor the
builders can predict it: *"multiple rules overlap and interact in ways that make it difficult to predict what
happens and make it difficult to build the wanted behaviour"* (FB3). Sortie 15 is the proof: every rule was right
and together they put the nose at +48°.

Asked once more: the purpose is not fewer rules. It is **flying the pilot need not watch, and a law where the next
wish (a better break, hover commands, another helicopter) is a new target and not a new rule.** A law with one
formula that still surprises the pilot has missed the why. So has a predictable one that flies worse than today's
ordinary flight, which he has passed.

### Player expectations

Mode 1, Petrovich flying, SAU off. `(derived)` = from logs, physics or this check, not the user's words: a first
cut to ask about, not a contract.

**Never violent**

- **OL1 — Never out of hand by his own doing.** In any ordinary manoeuvre, break or ground avoidance from 0 to 280,
  no control he moves leads to a violent or extreme attitude, with no special rule catching it. *"never let it rise
  so fast that it causes problems"*, *"even without any extra guardrails"* (FB3). Log, `(derived)` first cuts: nose
  within −20°..+20° (user, U64, 2026-12-04, superseding the −15°..+15° first cut above), and the stick never sits on
  its stop while the nose still moves away.
- **OL2 — It dies out.** Unwanted movement is small, each swing is smaller than the one before, and it ends.
  *"Small amount of undesired movement is not critical as long as it eventually stabilizes"* (FB3);
  *"oscillation is to be avoided"* (LV, 2026-12-03). A wobble that keeps its size fails, however small.
- **OL3 — Fast movement gets a fast correction.** *"Fast rate means a fast correction is needed"* (FB3). Seen:
  the stick moves as the nose starts, not after it has gone. Log: correction in before the angle is large.

**The controls, as seen from the seat**

- **OL4 — The other controls move with the one that moves, not after.** Collective up: stick and pedals go in with
  it, from 50 to 280. *"must be part of the control law ... proactively adjusted early instead of just reacting to it
  late"* (FB3); *"always"* (LV, 2026-12-03). Seen: no nose kick, no heading swing, ball near centre, in climbs, level-offs,
  speed changes, turns and breaks. It covers the open *"right yaw"* at level-off (S13).
- **OL5 — Smooth hands.** *"Smooth control inputs beat fast and jerky ones"* (FC, 2026-10-26). Movements may be quick;
  never *"a lot of delta at fast rate"* (24); a large collective raise is spread out, slower when the engines are
  spooled down (24). `(derived)` In steady level flight stick, pedals and collective are nearly still: no visible twitch.
- **OL6 — The same stick does more at speed.** The size of a movement shrinks with speed, *"the faster speed the less
  change in collective and cyclic is needed to cause G forces"* (LV, 2026-12-03). The pace of a change is gentler when slow (OL11).

**The change of state**

- **OL7 — Every change is an S.** Speed, height, heading: eases in, steadies, eases out, in value and in rate
  (FB3; FC page 3). A new command mid-change starts from what he is doing then: no step, no level-off first.
  *"Latest player command always wins"* (2026-11-20); the sortie 12 reversal (climbing to 500, "altitude 300") stays calm.
- **OL8 — But not slow.** 100 km/h in about 20 s at speed (24, the user's own; *"Way too slow"* was a fail, 24 and its
  re-fly). Climb and descent about 8 m/s, never over 10 in routine (S12, S13 notes). A break is clearly faster than a turn.
- **OL9 — Any combination.** Turn, climb and speed change together, all progress together and all are reached: *"any
  combination of those, then the conrol law handles it"* (FB3); *"good climb and good acceleration at the same time"*
  (S12). No extra pitch swing because two things change at once (S11 failed on that).
- **OL10 — At rest: level, wings level, ball centred,** on the commanded heading, height and speed, when no turn is
  wanted. *"level flight at zero bank"* (FB3). Near hover and in a held bank see finding 5.
- **OL11 — Two paces, and he slows down when it is not following.** Normal and break (*"practically two"*, FB3). The
  pace of any change eases when the aircraft is not doing what was asked and picks up when it is (*"a good general
  guideline"*). Slow flight is gentler at either pace (*"move calmly"*, hover 45° within 10 s; LV, 2026-11-27).
- **OL12 — Held values.** ±10 %, temporarily, height and floor; speed ±10 %; a sustained offset fails (2026-10-31,
  2026-11-30). Smoothness outranks exactness (FC). Terrain following: up to 10 % is ignored, beyond it he follows, starting in time (S11, S14).

**Limits and ground**

- **OL13 — Limits are numbers he stays inside, not behaviours that switch on.** *"We can define numeric limits ...
  But within them, things are fluid"* (FB3). Nothing changes character at a speed or a height: flying slowly
  through 50–280 and 30–300 m AGL, no step in how he flies.
- **OL14 — Protection only adds a demand.** *"even then that would be just input to the control law"* (FB3). When
  ground avoidance or a limit comes on or off, the pilot sees a climb start or a raise ease, never a kick, and the
  rest of the flying (heading, bank, nose) keeps its character. Order: controllable, then ground, then the rest (2026-11-29).
- **OL15 — 280 everywhere.** He never aims above 280 km/h IAS, whatever set it, a take at 290 included; excess
  returns slowly and smoothly (FB3). **Not built:** a take with no speed spoken is uncapped today, and the BL-B150
  stage that had it is withdrawn, so it has no home but here.

**Break, take, hand-back, silence**

- **OL16 — A break is a turn with 40° of bank,** level, at least 200 km/h, *"just a faster turn"* (FB3), by targets and
  the break pace alone. Left and right equally calm (BL-B146), alone and in a row, 100–280 km/h, *"200-250 km/h range is normal"*.
- **OL17 — Take and hand-back.** On "you have controls" (or an unpark) nothing jumps. Under 5° of bank he holds the
  heading; over it he keeps the bank, and never levels first (24). He never writes a control after "you have controls" (2026-11-23).
- **OL18 — Nothing new to hear.** No callout for easing, slowing the pace, or giving something up (2026-10-31: *"just
  fly within parameters"*). The existing lines stay.

**The law as a whole**

- **OL19 — Predictable.** Same state and same command, same flying; the same log gives the same control moves.
  *"deterministic"* (FB3). Nothing remembered from earlier manoeuvres or flights changes it (*"drop ... learing"*).
- **OL20 — Rough values are enough.** The kept per-aircraft values may be somewhat wrong and it still flies: *"what
  amount approximately and then ... I adjust"* (FB3). `(derived)` light and heavy loads, hot and high, fly alike.
- **OL21 — Ordinary flight flies no worse** than the list below, row by row.
- **OL22 — The stack is gone at the end.** When the law is accepted, the rules it replaces are out. `(derived)` A new
  law with the old rules kept around it as insurance has not delivered the why.

### What "normal flight" covers, and what is passed

| part | state | source |
|---|---|---|
| Level take, bank take, hand-back, seat change | passed, small wobble *"It'll do for now"* | 24 and re-fly |
| Mode 2 → mode 1 mid-turn (keeps the turn) | must hold; flown as a fail, fixed after; a re-fly of this row was not found | 24 |
| Turns 30° and 90°, 120–220 | *"Turns OK, accepted"*; again S11 | 24, S11 |
| Heading in a crosswind, wings about level | passed | 24, 2026-11-20 |
| Speed 150 ↔ 250, IAS (ground speed near hover) | passed; −10° nose down, about +8° nose up | S12, S15 (S2) |
| Climb, descent, level-off | passed | S13 to S15; BL-B148 is one unreproduced overshoot, watched |
| Goal reversal in a climb | passed (was a loss of control) | S13 (R) |
| Hover, hover turn, slow flight, slow descent | passed | S11 |
| Terrain: floor, look-ahead, 10 % rule, early climb, "altitude 50", late ridge | passed | S11 (M3), S14 (H), S15 |
| SAU off at take, on at hand-back | passed | S12 |
| Landing and take-off by commands alone | not asked for, *"pretty impressive"*; worth keeping | S15 |
| Ordinary flight, 50 to 280, after Stage 1 | *"Normal flight after Stage 1 PASSES"*; no trace, rows not named | FB3 |
| Not passed: fast break, right-break wobble, right yaw at level-off | open | S13 to S15 |
| Not flown: simple break; 280 cap on a take; a low break at 250 | open | BL-B150 |
| Not built, must fit: hover commands, rates as goals (*"turn rate ... Climb rate similarly, and acceleration"*) | open | BL-B144; FC 2026-11-18 |

Out: recovery from an upset, landing as a manoeuvre, mode 2.

### Where the words pull against each other

| pair | reading that fits all the words | settled by |
|---|---|---|
| deterministic / fluid | Same inputs, same answer; the answer varies smoothly with the state. No conflict | FB3 |
| no fixed numbers / per-aircraft values kept | Values are where each correction starts; what he sees decides. Limits stay numbers | FB3, 2026-12-04 |
| no learning / a loop that adjusts | Adjusting to the present flight is the loop. What is dropped is changing the kept values. See finding 6 | 2026-12-04 |
| never violent / no guardrails | Prevention is in how he moves the controls; numeric limits remain. Only special rules go | FB3 |
| protections are input / *"urgent terrain avoidance wins always"* | It wins over bank, speed and the routine targets, not over staying in control (2026-11-29). **A1 confirms the sharp case** | partly |
| S-curves / *"input changes themselves can be fast always"* (24) | The S is on the aircraft's speed, height and heading, not a slowing of the hands | 24 |
| gentle when slow / less needed when fast | Pace gentler when slow, size smaller when fast: two things, not one schedule | LV |
| two paces / ground coming up | No pace was named for it. **A2** | open |
| *"trade speed for lift"* in a normal climb (2026-11-28) / *"in terrain avoidace case, yes ... normal flight law, both"* (S12) | The later words were about accelerating while climbing. Whether a climb at a held 250 may cost speed is not answered. **A3** | open |
| *"bank gives first"* / acceleration eases first | Accepted for the simple break, to re-examine here | 2026-12-04; A3 |
| zero bank / hover in wind, held bank | Zero bank is what no-turn forward flight settles to. Finding 5 | LV 2026-11-27, 24 |
| hold the height in a break / height is what a break spends (2026-11-28, 12-03) | Level is *"this simple version now, refine later"* | FB3; W5 |

### Open assumptions

- **What "not following" means** — serves: the aircraft moves away from, or faster than, what was asked. Would not:
  "target not reached yet", which is true of a heavy climb at full collective and would slow a healthy one.
- **Which stays gentle when slow** — serves: OL6 and OL11 apart. Would not: one scale from hover to 150, flat above.
- **Priority when a control is on its stop** — A1 and A3. Slow flight is already answered: no climb on a capped right
  pedal, speed first; ease the collective unless there is no height; hold and sink arrest keep full collective;
  low and slow with rotor RPM dropping, accelerate (FC 2026-11-19; LV 2026-11-28, 11-29).
- **Limits** — serves: one list of number and direction, with sources (15 nose, 20/40 bank, 280, 8 and 10 m/s, 4 and
  2 m/s slow sink, 85 % rotor, 50 m or commanded floor, at most about 50 km/h traded for lift). Would not: numbers
  derived from what the new law happens to fly. The nose-up figure and any nose speed have no user number (W3).
- **Commanded values stay the player's** — 280 cap apart, whatever he gives up on the way (2026-11-20: *"the desired
  value must be correct"*). Giving bank or speed must come back by itself when the shortage ends, calmly.
- **Break content** — serves: the simple break as targets (OL16). Would not: rebuilding the lowered collective,
  one-third height and 100 m line inside the new law unasked.

### Findings

1. **"The pace slows when not following", applied to everything, breaks OL3 and the ground.** Lens: purpose /
   non-obvious case.
   - Assumption: one pace factor scales all of the law's moves.
   - In the sim: the nose runs up at 18 °/s at 250 (S15). "Not following" is true, so the correction slows exactly
     when it must be fast. Or: low, hill ahead, engines spooled down, the climb lags; the pace eases and he flies into it.
   - The pilot would see: a lazy stick while the nose goes; a climb that softens as the hill comes.
   - Grounded in: *"Fast rate means a fast correction is needed"*, said in the same message.
   - Suggests: the pace is of the change asked for; stopping unwanted movement is never slowed. For ground, A2.
2. **Protection as "just an input" at today's size still makes sortie 15; against OL1 and OL14.** Lens: world truth.
   - Assumption: the fifteen rules it flips go away and the same urgent demand enters the law.
   - In the sim: the demand asks near-full collective at 245 km/h in a bank. INV section 4: a prompter stick alone is **not
     shown** to hold it; every logged recovery had the collective come down.
   - The pilot would see: the same pitch-up, now from a single law.
   - Grounded in: the S15 log; *"a more pressing need is not to exceed aircraft limits or controllability"* (2026-11-29).
   - Suggests: an input is a wish, and the law delivers as much as it can keep in hand. The main loop's "direction before
     length" is this idea, but the user has not said yes. A1.
3. **Replacing one control at a time, or the new law at some speeds and the old at others, cannot show the why and
   recreates it; against OL13, OL21.** Lens: purpose.
   - Assumption: smaller steps are safer (one axis new, three old; or new above 100 km/h, old below, swapped in the air).
   - In the sim: two laws both answer one collective raise; a "speed 50" crosses from one to the other mid-slow-down, in
     the transition where right pedal runs out. And a feature merges to `main` unflown (root `CLAUDE.md`), so an
     unproven law could become the one that flies a passed flight.
   - The pilot would see: a new kick where they meet, or yesterday's good flying gone after a merge.
   - Grounded in: FB3 *"rules overlap and interact"*; *"Normal flight after Stage 1 PASSES"*.
   - Suggests: each flight has **the whole law in a small part of the flying, not a part of the law in all of it**; the
     pilot picks the law before the flight, the passed one is the default until OL21 is flown; then the old goes (OL22).
     A4 for slow flight.
4. **All at once as one aim: yes. As one flight: no.** Lens: envelope.
   - What the pilot would want first is the band he fights in, 150–280 km/h (*"200-250 km/h range is normal in combat
     flight"*), where today's law fails. Suggested order: hold level and take/hand back; single changes of height,
     speed and heading at 150–250; two or three together; ground avoidance; the simple break at 150, 200, 250;
     then 250–280; then slow flight and hover. Ground avoidance before breaks, since it was ground avoidance in a break that failed.
   - Slow flight last: it passes today, no flight under 50 km/h has been measured (INV section 6), and its scarce control is
     the pedal rather than the stick, so "direction" must include where the nose points sideways.
5. **"Zero bank" taken literally is wrong in two places; against OL10, OL17.** Lens: world truth.
   - Hover and sideways translate need bank (*"Countering cross wind requires bank ... Do not bank to turn to heading"*,
     LV 2026-11-27); a take in over 5° of bank keeps it until told otherwise (24).
   - Suggests: rest is "no unwanted movement on the target's state". In forward flight with no turn that is zero bank with the ball
     centred and the nose on the heading (*"nose heading"*, LV 2026-11-20). Near hover it is zero drift. No question; the user has answered each.
6. **"No learning" read too widely takes away holding; against OL12.** Lens: non-obvious case.
   - Assumption: nothing may build up in flight. Then he cannot find the stick and collective that hold 250 heavy on
     a hot day, and sits off speed. The pilot would see a standing offset.
   - Suggests: finding the balance for the present flight is the pilot's *"feedback loop"* and stays, as do the two things he
     measures about the game (where the pedal stops are, the offset between written and shown control). Kept values do not change.
7. **The law cannot know which way the nose goes when the collective comes down at speed.** Lens: world truth.
   - The user: balance *"comes straight from physics"*. His flights: from level at 150 and above the nose comes **up** for
     2–3 s; from a climb it does not. Not a contradiction of OL4 (same aircraft, different state), but a fixed push would be wrong half the time.
   - Suggests: lead where the direction is known (pedals always, stick on a raise), see and correct where it is not. W1.

**Vignette A, hill at 250.** 60 m AGL, 250 km/h, 10° bank turning, hill 800 m ahead, engines spooled down after a descent. Wanted: bank eases, nose
a little up by his choice, collective up as fast as engines and nose allow, speed down by at most about 50; heading and 250
come back after the crest. The pilot hears nothing and is never pushed by a kick (OL13, OL14, OL18).

**Vignette B, "altitude 300, speed 250, heading 090" at 150 km/h, 100 m, called as three commands 2 s apart.** Wanted: one
blended manoeuvre, each S beginning when its command comes, none restarting another (OL7, OL9). Wrong: three visible starts, or the climb
pausing the acceleration (S12).

**Vignette C, the aircraft is already wild at the take** (60° bank, nose +25°, 120 km/h). Recovery is out of scope, but he must
still send only sane control movements; today he has no bank or speed limit that hands back (2026-11-19, 11-20). W4.

### Already answered, do not ask again

- Turn, climb and acceleration together: all at once, balanced (FB3, S12). Only the case near full power is open (A3).
- Paces: normal and break. Pace eases when not following. First sign of trouble: unwanted movement and its speed (FB3).
- Eased bank, collective ceiling, the counter always, 10 %, floor, 8 m/s, spoken callouts: 2026-11-28 to 12-03.
- Building a pitch-up recovery: no (FB3). Learning: no. Felt load as an input: no (2026-11-20).
- Order in slow flight (pedal, speed, collective): see open assumptions.

### Questions for the user

Four for the architect pass; the rest can wait. Word choice: collective.

**Needed first**

- **A1.** Low at 250, a hill coming, collective going up, and the nose starts to come up by itself with a good deal of forward
  stick already in: do you keep raising the collective, hold it, or take some off until the nose obeys? (Suggest: hold it, and take
  some off if the nose keeps coming. In general the collective goes up only as fast as stick and pedals keep the nose where you want it. This
  fits *"a more pressing need is not to exceed aircraft limits or controllability"*. Explore question 1, "does the nose always come first?")
- **A2.** Ground is close: which pace, normal, break, or as quick as he can keep in hand? And if the climb lags, he
  does not ease off as he would in ordinary flight? (Suggest: as quick as he can keep in hand, and yes.)
- **A3.** Ordinary flight, full collective and still sinking, or not climbing. What gives, in what order? At a held 250 with "altitude
  500", may speed sag (at most about 50 km/h, as you said 2026-11-28) or must he hold 250 and climb slower? (Suggest: an acceleration still
  under way eases together with the climb, as in S12; then bank, but a turn never goes flat except for ground; then the climb gets slower;
  then speed, at most about 50; held height last. In a break bank first, and acceleration before it only if you still like what you accepted.)
- **A4.** Slow flight and hover pass now. May the new law be flown first only above about 100 km/h, with you choosing before the flight
  which law he uses, and slow flight and hover coming to the new one last? Until then, with the new law chosen, you would not command below 100.
  (Suggest: yes. Is slow flight to you the same flying with smaller movements, or another way of flying?)

**Can wait**

- **W1.** Lowering the collective at speed: what do stick and pedals do, and do you wait to see which way the nose goes? (Until answered: pedals with it, stick as the nose shows.)
- **W2.** Is anything missing from the "passed" table, or is any row a "passed, but I would like it better"? (Before the first card.)
- **W3.** Limits: the most nose-up you want to see in ordinary flight and in a break, and is there a speed of nose movement that is
  "too fast" whatever the angle? (Before the first card. First cut +15°.)
- **W4.** If he is handed an aircraft already wild, or it gets wild anyway: keep flying and say nothing, as now, or "You have controls!"? (Suggest: as now.)
- **W5.** After the law works: do you want the break to spend height again, as you fly it, or stay level? And the low break at 250?
- **W6.** Do you fly heavy and light, hot and high enough that the first card should carry both? (Suggest: one heavy row.)

## Settled by the user, 2026-12-04

A1: the collective comes down when the rate of change exceeds what cyclic and pedals can compensate. A2: as suggested.
A3: no fixed order; the axis most in danger gets control, what is stable gives; a temporary deviation of 10 % in speed or another
parameter is allowed to reach a new set target and it returns; heading stays quite stable. A4: yes. W1: no waiting, both directions,
pitch for speed moves the collective at the same time. What must be kept: take and hand-back in the current style, terrain
avoidance and radar altitude following, SAU. The rest of OL21 is *"maybe new is better than old"*: the passed table is a
reference, not a bound, except for those three. Words in `docs/acceptance/2026-12-03-sortie-feedback.md`.

## Plan check — 2026-12-04

**Verdict:** ALIGNED.

Checked against `plans/flight-law-one-law/plan.md` at `e976a1eb` (Part 1, Part 2, amendments 1, 1a, 2, 2a). OL1 above
is corrected to −20°..+20° (was the stale −15°..+15° first cut; U64 superseded it the same day as the goal check).
The plan carries its own section 8 traceability ("Asked of every part: is this a rule with a threshold where he wants
the law itself, or an action with no lead where he wants an expectation?", 45 rows across three amendments) and a
"where the answers pull against an earlier decision" table in 1.11/1.12 — most of the tracing below only confirms
what the plan already says of itself against the log.

| expectation | stage | status |
|---|---|---|
| OL1 (never violent, nose −20°..+20°) | 1 (limits), throughout (1.6, 1.8) | met — nose rate 6 °/s (U68), accel bound 8 °/s², stick movement bound 1.5 /s, control-left ceiling (1.8). Stage 2 card's go criterion is exactly this |
| OL2 (dies out) | 1 (K_att 1.0 /s, K_rate 4.0 /s, "natural frequency 2 rad/s, damping 1") | met — Stage 1 card: "any wobble dies out" |
| OL3 (fast movement, fast correction) | 1.2, 1.3 | met — pace (1.2) scales only the *change asked for*; the correction of unwanted movement (1.3) is "never pace-scaled". This is Finding 1 of the goal check, resolved explicitly |
| OL4 (other controls move with the one that moves) | 1.7a, Diagram 2 | met — bidirectional collective expectation (amendment 1), "raising collective as well" |
| OL5 (smooth hands) | 1.8, 1.11/1.12 | met — collective pace, stick/pedal bounds, S-curves. Stage 1 card: "controls nearly still" |
| OL6 (same stick does more at speed) | 1.7 (`k_V` by speed) | met |
| OL7 (every change is an S, no restart mid-change) | 1.2 | met — references carry on across a new command (Co-moving Fields) |
| OL8 (not slow) | 1.11/1.12 (nose rate), 1.2 | met, narrowed by U68 — 100 km/h now ~22 s where the goal check's figure was ~20 s, because the nose rate cap (6 °/s) is slower than today's law for up to 12 % of mode-1 time. Disclosed in Part 1 ("What will be slower than today") and Stage 2's go criterion is updated to match. The break portion (clearly faster than a turn) is deferred: the simple break is paused, explicitly to be re-examined at Stage 5 — the target names the stage and Stage 5's own card ("Breaks at 150, 200, 250... a low break") delivers it |
| OL9 (any combination) | 1.4 (sharing) | met — Stage 3 card: "turn, climb and acceleration at full collective" |
| OL10 (at rest: level, wings level, ball centred) | 1.9 (resting trim), 1.3/1.5 | met for forward flight; near-hover zero-drift reading is explicitly deferred → Stage 7, which the alignment's own Finding 5 already settled and the plan's "still a special case" table (section 2) names as the `λ` blend |
| OL11 (two paces; gentler when slow) | 1.2 (pace scoped to changes; low-speed schedule) | met — the low-speed schedule (`schedule_gain_min`..`schedule_full_speed_kmh`) is existing and reused, not deferred |
| OL12 (held values ±10 %, terrain 10 %) | 1.4 (`deviation_frac` 0.10), section 3 (floor tolerance) | met |
| OL13 (limits are numbers, not switching behaviours) | section 8 (whole table), 1.8, 1.11/1.12 | met — this is the plan's central and most heavily audited claim; every former threshold is walked to a continuous line or left as the user's own stated numeric limit |
| OL14 (protection only adds a demand; order controllable, ground, rest) | 1.4 (`a_u* = max(a_u*, a_need)`), 1.8 ("the three turning rows... before the lift row: rank 1") | met — `a_need` is capped (`protective_accel_cap_mps2`, existing) and delivered at the collective's rate-limited pace, never bypassing the aircraft-limit rank. See the whole-plan check below for the amendment-2a interaction this expectation sits on top of |
| OL15 (280 everywhere, including an unspoken take) | section 3 (speed goal bound), Stage 6 card | met — Stage 6's card explicitly flies "a take at 290", closing the gap the goal check marked "not built" |
| OL16 (break: 40° bank, targets alone) | deferred → Stage 5 | deferred correctly: the simple break is paused by the user's own word ("re-examine once we get to break behaviour with it"), and Stage 5's card and build row name exactly this content |
| OL17 (take and hand-back) | shared code, unchanged | met — Stage 1 card: take in a 20° bank, hand back, seat change |
| OL18 (nothing new to hear) | no callouts added anywhere in the plan | met by absence |
| OL19 (predictable, deterministic) | 1.9 (no integrator but the three references) | met — "no learning" is an explicit settled decision, not a planner's assumption |
| OL20 (rough values enough) | every new constant carries a ±30 % (or similar) range | met |
| OL21 (ordinary flight no worse) | narrowed by the user to three items (take/hand-back style, terrain avoidance + radar altitude following, SAU); Stage 8 card ("OL21 table re-flown row by row") | met, narrowed by the user's own settled answer, not the plan's choice |
| OL22 (old stack gone at the end) | Stage 8 | met |

### Findings

1. **Withdrawing the spool line and the overspeed line: checked for a gap, none found.** Lens: world truth.
   - Assumption to check: a withdrawn protective line leaves a state uncovered.
   - In the sim: the spool line (engine-RPM-gated, independent of rotor RPM) is replaced by the engine factor inside
     the rotor-RPM line, and the plan computes the comparison directly ("Against today's rule, in numbers", 1.12):
     the new path is *more* restrictive at low engine RPM (0.1 /s against 0.2 /s at ~74–78 %) and the difference is
     named as a Risk with a Stage 0(g) measurement and a Stage 4 card row. The overspeed line (101 %) is withdrawn on
     the user's direct word (*"no, not a problem in DCS simulation"*), not a planning gap.
   - The pilot would see: a slower raise out of a spooled-down descent than today's law gives, which the plan
     already discloses in "What you will notice" and the Risks section.
   - Grounded in: 1.12's "Against today's rule, in numbers" and the measured droop table.
   - Suggests: no action needed; this is disclosed and tracked, not silent.
2. **Whole-plan interaction: the safety backstop for the sortie-15 upset moved from a fast protective exception to
   the collective's ordinary gradual pace, across amendments 2 and 2a, and the plan says so itself.** Lens: world
   truth / non-obvious case. See the whole-plan check below for the full trace; surfaced here because it is the
   single highest-stakes case in the project (the upset the whole law exists to prevent) and the toy test that
   checks it (section 6, test (o1)–(o3)) has not yet been run against real flight.

### Questions for the user

- Stage 0's toy test (o1)–(o3) is the only check, before any flight, that the stick-leading mechanism (1.7a/1.10)
  actually holds the sortie-15 case now that the collective's own fast-lowering backstop is gone (1.8, amendment 2:
  *"Let's not yet add the protective exception, only if flights show we need it"*). Are you comfortable treating
  that toy result as the Stage 0 go/no-go for this specific risk, or do you want it named explicitly in Stage 0's
  go criteria rather than left inside the risk list?

## Whole-plan check — 2026-12-04

**Verdict:** ALIGNED. The plan's four amendments were each checked against the user's words at the point they were
made, and section 8 of the plan already re-audits every earlier row after each amendment. This pass reads the
amendments against each other, in the shape of the BL-16 retro (two amendments each sound alone, combined into an
upset the per-amendment checks could not see).

**User decisions and mechanisms, in order:** U62 (simple break approved, later paused) → amendment 1 (physics-based
effect matrix; bidirectional 1.7a collective expectation; continuous control-left dial and row weights, no fixed
order) → amendment 1a (rotor RPM and blade-stall lines in the same continuous form as control left; no sign test;
pedal-vs-speed expectation) → U63–U67 (two laws by flag; nose/bank limits; break bank-gives-first; speed floor 100
km/h; measurement flight first) → amendment 2 (collective made gradual both ways, 0.2 /s, removing the fast
protective lowering; rotor-RPM look-ahead; a high-side RPM line added; every bound tabulated; U68–U70 asked) →
amendment 2a (U68–U70 answered: collective pace raised to 0.4 /s top with ~0.2 /s routine; high-side RPM line and
the engines' spool line withdrawn; engine RPM enters the rotor-RPM line as a dividing factor on its raise side).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 1 (continuous control-left dial, row weights, physics matrix) | U63 (two laws); 1.8's and 1.7's earlier fixed-table/fixed-order design | yes — "priority at a stop" becomes a continuous weighting instead of a stepped order, exactly as the user asked | none; this is the change the user asked for, replayed before being written in (architect memory: `danger-measure-by-control-left-not-limit-room`) |
| 1a (rotor RPM, blade stall as lines like control left; no sign test) | section 3's protections; amendment 1's control-left line | yes — rotor RPM and blade stall (aircraft-limit, rank 1) now share the identical mechanism as control left (also rank 1) | none; this is a rank-1-to-rank-1 merge, not a rank violation |
| 2 (collective gradual both ways, 0.2 /s; no fast protective lowering) | 1.10's stated need (4), "a backstop that takes lift off when the stick is running out", originally built at 0.8 /s; U65/A1 | **yes.** The mechanism built specifically for the sortie-15 emergency is now paced identically to an ordinary height correction. The user's words that justify the gradual pace are about normal-flight comfort (*"we're building for normal flight, hard manoeuvres are left for the player to fly"*); the backstop fires precisely in the abnormal case | **this is the interaction the whole-plan check exists to catch** — but the plan catches it itself: amendment 2's own Risk list says "the backstop lowers at 0.2 /s... if a flight shows it is needed, the exception is one number", and amendment 2a's own finding says "the pace no longer shields sortie 15... prevention rests on the stick". Carried into the plan check's Finding 2 above, not re-raised as a new one |
| 2a (pace to 0.4 /s top, ~0.2 /s routine; engine factor on rotor-RPM raise side; high-side and spool lines withdrawn) | amendment 2's weakened backstop; U69 (ground pace, "as quick as he can keep in hand"); U70 (spool rule) | yes, two ways: (a) partially restores backstop strength (0.4 vs 0.2 /s) but the plan's own replay still finds it does not shield sortie 15 as amendment 1's 0.8 /s did; (b) in the specific combination of ground ahead + engines spooled down (alignment's Vignette A), the aircraft-limit engine factor now overrides the ground-urgency wish from A2, slowing the raise to 0.1–0.2 /s | **checked, no violation.** This is the opposite of the BL-16 shape: a protective (ground) need is being bounded *by* an aircraft limit, which is exactly rank 1 over rank 2 in "Sane values, always". The plan computes the conflict explicitly (1.12's "where the answers pull against an earlier decision") and resolves it by the stated rank, with Stage 0(g) and Stage 4's card as the test |

### Checking "ground avoidance" and "control left" against their own names

- **`a_need` (ground avoidance).** Its inputs are height above the floor line and the look-ahead terrain profile —
  real environmental state, never a routine goal. It is capped (`protective_accel_cap_mps2`, existing) and delivered
  at the collective's rate-limited pace, never bypassing the aircraft-limit rank. No uncapped branch found; this is
  the opposite of the BL-16 cause (an uncapped terrain branch taking a routine climb as unlimited need).
- **`left_i` (control left, the aircraft-limit ceiling).** Its "unwanted" term is `omega_i − omega_i*`, where
  `omega_i*` is the law's own wanted rate — which includes the rate a routine command (a turn, a climb) is asking
  for. This looked, on first read, like exactly the shape the retro warns against ("a protective mechanism whose
  input includes a routine goal"). It is not: because the wanted rate is subtracted out, flying a large routine
  manoeuvre that tracks its own reference well does not consume "control left" — only a *deviation* from what was
  asked does. The architect's own replay (binds ≈0 % of five passed sorties) and memory note
  (`danger-measure-by-control-left-not-limit-room`) already verify this reads correctly rather than merely assuming
  it from the formula.

### Sane values, always

Checked against root `CLAUDE.md`: every control and every wanted rate carries a stated bound with a source (1.11,
1.12's "every bound in one table"); the three turning rows rank before the lift row by construction (1.8); `a_need`
and the rotor-RPM/engine-factor ceiling are both capped and rate-limited, never bypassing the collective's physical
pace. No branch found that removes a cap in the name of "need" — the one place a protective-shaped signal (ground)
competes with an aircraft-limit signal (engine RPM), the aircraft limit wins by construction, matching the stated
rank order.

## Amendment 2b check — 2026-12-04

**Verdict:** CONCERNS

Checked amendment 2b (main loop, `563f1e0a`) against `docs/acceptance/2026-12-03-sortie-feedback.md`, "Engine
factor start, top pace use", and against the plan's own prior text.

| point | says what the user said? | status |
|---|---|---|
| Spooled-down raise starts at 0.2 /s (not 0.1 /s), rising to 0.4 /s at 86 % engine RPM | yes — matches *"use 0.2/s as starting value ... as engine RPM spools up, faster rate is allowed"* | met |
| `f_max` 4 → 2 (factor 1 at 86 %+, 2 at 83.5 % and below), as a first value pending flight data | yes — matches *"a first value; the flight shows how it works"* | met |
| Every collective movement may use the 0.4 /s top pace; shaping asks only what is needed (confirms 1.12, no mechanism change) | yes — matches *"everything free to use 0.4/s, but only us what is needed"*; consistent with the jerk argument already in 1.12 (1.1 m/s³ keeps routine changes at ~0.2 /s without a new bound) | met |
| Backstop-at-0.4-/s go/no-go before Stage 1 | yes — wired into Stage 1's card ("Before the card (amendment 2b): toy test (o) with the control-left backstop lowering at 0.4 /s in it is a stated go/no-go; a no-go comes back to the user before anything flies", line 1913) | met |

**The formula, the bounds table and test (r) were correctly updated** (1.12 formula line 1250: `f_max 2 (amendment
2b; was 4)`; bounds table lines 1438, 1712; test (r) line 1886). These are what an implementer would actually build
from, and they are right.

### Findings

1. **`f_max`'s own explanatory prose, immediately below the corrected formula, was not updated and still asserts
   the old value — grep for "78.5" and "0.1 /s" finds it.** Lens: grounded in / the pilot would see.
   - In section 1.12, right after the formula box (which correctly says `f_max 2`), the "What it says" bullet still
     reads *"1 at 86 % ... 2 at 83.5 % (0.2 /s at most); 3 at 81 % (0.13 /s); 4 at 78.5 % and below (0.1 /s)"*
     (lines 1256–1258) — three and four are impossible once `f_max` is 2. "No threshold, no step" (line 1259)
     still says the factor ramps "between 86 % and 78.5 %" (should be 86 % to 83.5 %). "One engine out" (lines
     1279–1280) still says *"the factor is 4 and a raise is at most 0.1 /s"*. The "Against today's rule, in
     numbers" paragraph (lines 1309–1311) and its `f_max` rationale (line 1298, *"`f_max` 4 because no raise was
     logged from under 76.9 % hand-flown"*) are likewise unmarked and stale.
   - Outside 1.12: section 3's Protections table, the live (unsuperseded) "amendment 2a" entry for Rotor RPM (V43,
     line 1541) still reads *"1 ... to 4 at 78.5 % and below"*. The decision log's row 41 (line 2158, "The engine
     factor's two ends, 86 % and 78.5 %") is also unmarked.
   - None of these five spots is in a dated before/after comparison table (those exist elsewhere, e.g. the
     "Re-derived from the pace, old beside new" table at ~1341, and are fine left as history) — they are all live,
     unqualified design prose, sitting one paragraph from text that gives the opposite number. A reader working
     from 1.12 top-to-bottom, or from the Protections table, hits the old value with nothing marking it superseded.
   - Not a finding: Stage 4's card (line 1916, "the engine factor at 78.5 % engine RPM") is stale as a label but not
     wrong as a test point — 78.5 % still sits inside the new plateau (factor = 2 from 83.5 % down), so replaying
     there still exercises `f_max` 2's ceiling. Also not a finding: the Risks section's amendment-2a numbers (line
     1998) are explicitly annotated as "the stricter amendment 2a case", kept on purpose.
   - **Why this matters**: amendment 2b's own "Where" column names "1.12 formula; constants; bounds table; section
     4 row; test (r); Risks" as what it touched, and all of those are in fact correct — but the explanatory prose
     bound to the same formula, and a second summary table describing the same mechanism, were not in that list and
     were not touched. This is the same shape as the plan-aligner's own prior catches on this feature (a corrected
     value landing in the formula/table but not every prose location that states it) — which is exactly why the
     brief asked for a grep rather than trusting the amendment's own "Where" column.

### Recommendation

Before Stage 1 implementation, correct lines 1256–1260, 1279–1280, 1298, 1309–1311 (section 1.12), line 1541 (V43,
Protections table), and line 2158 (decision log row 41) to say `f_max` 2, "2 at 83.5 % and below (0.2 /s at most)",
and the range "86 % to 83.5 %" — or mark each explicitly `Superseded 2026-12-04 (amendment 2b)` if any is meant to
stay as history. This is a documentation-consistency fix, not a design change: the formula, bounds table, test (r)
and Stage 1 card already carry the right numbers, so no behaviour the plan commits to building is wrong — only what
a reader or implementer might carry away from the surrounding prose.

### Questions for the user

- None — this is editorial, not a decision; flagging for correction before Stage 0/1 build rather than asking.

## Plan check (amendment 3) — 2026-12-04

**Verdict:** ALIGNED.

Checked amendment 3 (section 1.13, and the stage-order/Diagram 2/6 edits it made) against the goal check's OL1–OL22,
`plans/flight-law-one-law/stage0-analysis.md` F1–F7, and the two acceptance records (`2026-12-04-bl-b154-stage0-flight2.md`,
`2026-12-04-bl-b154-stage0-debug-flight.md`). Amendment 3 is a measuring flight landing on the plan's own numbers, not
a new mechanism; most rows below carry forward the ALIGNED verdict of the whole-plan check and amendment 2b check,
re-checked against real flight rather than left as projection.

| expectation | stage | status |
|---|---|---|
| OL1 (never violent) | 1.13 (matrix confirmed in flight), hand-back list (U73, fourth threshold) | met, strengthened — the yaw-rate threshold closes the exact gap flight 1's loss of control exposed (nose/bank/sink all inside the first three thresholds while yaw reached 56–81 °/s); replayed silent on six passed sorties and both Stage 0 flights |
| OL2 (dies out) | 1.13 ("Today's law in a turn roll-in"), test (u) | **deferred → test (u) (Stage 1 bench) and Stage 5's card.** The plan states plainly it has not shown the new law's 20 °/s roll-in avoids the 3.8–10.5° overshoot measured in today's law (F5); this is honestly disclosed as open, not assumed closed |
| OL3 (fast movement, fast correction) | 1.13 (matrix unchanged) | met, confirmed in flight (stick 0.78–1.24 of the matrix across both g levels) |
| OL4 (other controls move with the one that moves) | 1.13 (`rho_s`, Diagram 2) | met, now with real-flight confirmation: a forward stick going in with a 275 km/h raise held the nose within 0.9° where the same raise with the stick held reached +47 °/s |
| OL5 (smooth hands) | 1.13 ("the law step is 0.038 s... a pace is a rate, the movement allowed is the rate times the step's own time, capped 0.05 s") | met, and this is amendment 3's own direct "sane values" fix: a long frame can no longer buy an oversized step |
| OL6 (same stick does more at speed) | 1.13 (`rho_s` extended to 275 km/h, held constant above) | met |
| OL13 (limits are numbers, not switching behaviour) | 1.13 (state factor `f` rewritten as a fixed-span linear form) | met, strengthened — this is the amendment's second direct "sane values" fix: the old `f = (alpha_0 − alpha_h)/(alpha_0 − alpha_level(V))` would have divided by 0.7° at 150 km/h once the measured level table replaced the first-cut one; the new `f = 1 + (alpha_level(V) − alpha_h)/alpha_span` is linear in a fixed 4.5° span, never a division by a state-dependent denominator |
| OL14 (protection only adds a demand; order controllable, ground, rest) | 1.13 (engine factor `f_max` 2 confirmed at 78 % engine RPM) | met, confirmed in flight — flight 2 item 4 shows the factor does exactly what it is defined to do (same raise falls no faster at half pace from 78 % than at full pace from 88 %), without changing the rank order settled in the whole-plan check below |
| OL21 (ordinary flight no worse) | section 7 ("Stage 0's verdict: go") | met, now on measured flight data rather than the architect's projection — every go criterion (written-step effect at 1 g and 1.4 g, total delay, frame rate) is in, confirmed by two flights |
| OL1/world truth (the sortie-15 case, carried from the prior Plan check's open Question) | 1.10 ("Prevention works where it was tried"), F6, test (o4) | **unchanged status — still open, see Finding 1.** Flight 2 strengthens the mechanism's direction and the 275 km/h/0.88-collective case, but the sortie-15 magnitude itself (a raise ending above 0.85 while sinking) is, by the plan's own words, "not to be flown on purpose"; the bench gate (toy test (o4), replaying the three measured pitch-ups) is still the only check at that magnitude |
| All other OL rows | unaffected by amendment 3 | unchanged from the 2026-12-04 whole-plan check above |

### Findings

1. **The sortie-15-magnitude case is still bench-only; the prior plan check's open Question is not superseded by flight
   2, only partly de-risked.** Lens: world truth / grounded in.
   - Flight 2 tested the stick-leading mechanism's *direction and sign* at 275 km/h (0.88 collective, level and
     sinking at modest collective movement, ±0.15 to ±0.3) — real flight, real evidence, and it held the nose
     within 0.9–1° where the stick-held case diverged. That is good evidence the mechanism works.
   - It did not test a raise ending above 0.85 while sinking, which is the actual sortie-15 shape. `stage0-analysis.md`
     F6 states this directly: *"A raise while sinking that ends above 0.85 (the sortie 15 state) with the stick
     countering | Not to be flown on purpose. Bench gate (o)."*
   - The pilot would see: if the bench's toy model is wrong about this one case, the first time the real aircraft
     meets it is in Stage 1 or later flight, not before.
   - Suggests: this is not a new problem amendment 3 created — the prior Plan check already asked this question and
     it is still live. Carried forward below rather than re-opened as a new Finding each pass.
2. **Turn roll-in overshoot: honestly unresolved, correctly deferred.** Lens: non-obvious case.
   - `stage0-analysis.md` F5 measured today's law overshooting its commanded bank by 3.8° to 10.5° in a roll-in, and
     the plan states plainly that its own bank-rate bound (20 °/s, building at 25 °/s²) sits between the two measured
     settings and "whether that leaves an overshoot is not shown by either." Test (u) on the bench and the turn/break
     cards (Stage 1, Stage 5) are where this is checked.
   - Not a Finding against the plan: the alternative (asserting it is fine without measurement) is exactly the shape
     this project's goal check warns against. Disclosed and scheduled, not assumed.
3. **Diagram 6's "run again before cards 3 and 5" is loose for card 5.** Lens: grounded in.
   - Card 3's build row (section 7) says explicitly "test (o4) is run again before this card." Card 5's build row
     does not name (o4) again — it instead gives card 5 its own live abort criterion ("A break in which control left
     goes under 0.4 ends the card"), which covers the same risk a different way.
   - Not blocking: card 5's own criterion is a real safety gate, not a silent gap. But the diagram's caption claims a
     specific mechanism (the bench gate re-run) that the text does not actually give that card — a reader checking
     only the diagram would expect (o4) to run again there and not find it.
   - Suggests: either add "(o4) run again" to card 5's build row, or soften the diagram caption to say card 5 has its
     own live gate instead of implying the same re-run.

### Questions for the user

- **Carried forward from the Plan check of 2026-12-04:** now that two real flights are in, are you still comfortable
  with the sortie-15 magnitude case (a raise ending above 0.85 while sinking) being checked only on the bench's toy
  model (test o4) before Stage 1 flies, or do you want a real flight at that magnitude added before Stage 1's card?
  (Recommend: keep it bench-only for Stage 1 — flying a known-dangerous case for its own sake is a cost the toy
  replay already avoids — but say so explicitly in section 7 rather than leaving it implied by "not to be flown on
  purpose.")
- **U75** (keep the engine factor as it stands) has the plan's own recommendation but no "as recommended" from you
  yet, unlike U72–U74 on the same page. It does not block Stage 1's build, but confirming it before Stage 1 closes
  keeps the decision log honest.

## Whole-plan check — 2026-12-04 (amendments 2b and 3)

**Verdict:** ALIGNED. Two amendments (2b, 3) landed since the whole-plan check above, which covered amendments 1
through 2a — the trigger condition for a fresh pass. Both are confirmations/measurements against already-settled
mechanisms, not new ones, so the interaction surface is smaller than the 1→2a pass.

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 2b (`f_max` 4 → 2, spooled-down raise floor 0.1 → 0.2 /s) | amendment 2a's engine factor; the rank order (aircraft-limit engine factor over A2's ground-urgency wish) already checked in the prior whole-plan pass | no — same mechanism, a gentler first value. The rank-order finding from the 2a pass (aircraft limit overriding ground urgency in the Vignette A combination) is unchanged by a smaller factor; it is simply less restrictive than before | none new; already covered by the plan-aligner's own memory note on the stale-prose grep, applied and fixed before amendment 3 landed (verified: "78.5"/"83.5"/"f_max" are consistent across 1.12, the Protections table and the decision log as of this check) |
| 3 (lift cell → `6.5 * cos(bank) * cos(nose)`, floored at 0.5; state factor `f` rewritten as a fixed-span linear form; `rho_s` extended to 275; step pacing as rate × step time, capped 0.05 s; yaw-rate hand-back; engine factor confirmed) | the lift-available formula (1.4, `n_av = n̂ + G_lift * (c_ceiling − ĉ) / g`) and `alpha_h` (1.7a), both of which now read a bank/nose-dependent `G_lift` instead of a fixed 5.5; the height reference's jerk, which stays at the old fixed-cell derivation on purpose | **yes, in one place, disclosed.** `G_lift` becoming state-dependent means "lift available" now shrinks with bank — a deeper break or turn gets less vertical acceleration per unit of remaining collective room than a fixed-cell law would have given it. The height reference's jerk is explicitly *not* re-derived to match (1.13: "stays 1.1 m/s³ (not re-derived to 1.3)"), so routine height-change jerk and the state-dependent lift cell now disagree by about 15 % in level flight on purpose | **checked, no violation — the two directions it moves are both toward caution, not away from it.** A shrinking `G_lift` in a bank makes the law *more* conservative about how much lift it believes a given collective movement buys (same shape as "the aircraft-limit factor wins" from the 2a pass), and the under-sized jerk keeps routine height corrections gentle rather than letting them run at the now-larger nominal lift cell. Neither can divide by zero (the product floor is 0.5) and neither removes a cap. This is the opposite of the BL-16 shape (an uncapped branch reading a routine goal as unlimited need) |
| 3 (hand-back: yaw rate beyond 40 °/s for 2.0 s) | U71's existing three-threshold list (nose, bank, sink); the "not an input to the law" rule that list sits under | yes, but as intended — a fourth, independent threshold added to a rule that was already "hand back at once, no recovery attempted." It does not interact with the law's control inputs (it is the one place the law stops), so it cannot create the BL-16 shape (a protective mechanism whose input is a routine goal) | none; checked against U71's own wording, which the fourth threshold matches exactly in form |
| 3 (step pacing: rate × the step's own time, capped at 0.05 s) | every existing rate bound in the plan (collective pace, control-left line, rotor-RPM line, nose/bank rate caps) | yes, uniformly — every rate bound that was implicitly "per 1/30 s" is now explicitly "per the measured 0.038 s, capped 0.05 s for a long frame." This tightens every bound's worst case (a long step can no longer move further) rather than loosening any of them | none; this is a pure sane-values hardening, the same direction as the BL-152 "finite-but-implausible values" backlog item this project already tracks |

### Checking "ground avoidance", "lift available" and "control left" against their own names (again, after amendment 3)

- **`a_need` (ground avoidance).** Unchanged by amendment 3: still real terrain/height state in, capped, delivered at
  the collective's rate-limited (now explicitly time-based) pace. No change to this finding from the prior pass.
- **`G_lift` / "lift available" (new this pass).** Its inputs are the present bank and nose — real aircraft state,
  not a routine goal — and it is floored (the cosine product never below 0.5), so it cannot divide anything into an
  unbounded value and cannot reach zero. It makes the law *more* cautious about available lift as bank or nose angle
  grows, which is the right direction for a quantity feeding a limit, not a need.
- **`left_i` (control left).** Unchanged by amendment 3; the subtraction of the law's own wanted rate (verified in
  the prior pass) is untouched by anything in section 1.13.

### Sane values, always (amendment 3's own two fixes, checked)

Amendment 3 makes two changes whose entire stated purpose is root `CLAUDE.md`'s "Sane values, always":

1. **The state factor `f`** was rewritten specifically because the old form (`alpha_0 − alpha_h` over `alpha_0 −
   alpha_level(V)`) would divide by 0.7° at 150 km/h once the measured level-angle table replaced the first-cut one —
   exactly the "unbounded ratio" this rule names. The new linear form has a fixed 4.5° denominator at every speed and
   cannot do this. Checked against the formula directly, not the plan's own description of it.
2. **The step-pacing rule** (rate × the step's own time, capped at 0.05 s) exists because "every pace is a rate" and
   a long frame must not "buy a large movement" — the plan's own words. This closes a real gap: without the cap, a
   65 ms step (the longest measured) would have let every rate-bounded control move 1.7× its nominal per-step amount.
   The cap is a first cut (95th percentile step is 0.040 s) with a named source, not an arbitrary round number.

No branch found in amendment 3 that removes a cap in the name of "need," and the one new state-dependent quantity
(`G_lift`) tightens rather than loosens the limit it feeds. Both of amendment 3's own "sane values" fixes close gaps
this check would otherwise have had to raise itself.

## Plan check, amendment 4 (2026-12-05)

**Verdict:** ALIGNED.

Checked amendment 4 (section 1.14, Diagram 8, the "What you must do" rewrite, Stage 6a, U76–U78) against
`docs/acceptance/2026-12-05-bl-b154-values-flight.md` (the user's words are the specification) and the goal
check's OL1–OL22. Amendment 4 is itself a diagnosis-and-fix pass on the first real flight of the law, carrying
the same self-audit habit as amendments 2b and 3 (its own "what the trace shows", "what the bench shows" and
"what is not" sections) — most rows below confirm the plan's own account against the log rather than finding
something new.

| expectation | stage | status |
|---|---|---|
| OL1 (never violent) | 1.14 (2)(c), (3) D4-1/D4-2; Stage 1 go criteria | met, self-corrected — the flight itself found a violation (steps of 20°–25° in the wanted bank, bank to 43.7°, past the 40° break limit, named explicitly as "outside 'nothing jumps' and 'sane values, always'" in the plan's own words) and the fix (D4-1, D4-2) is bench-shown to cut the heading overshoot from 17°–30° to 2°–4°. Not yet flown; gated by Stage 1's own go criteria (wanted bank ≤3° per step, bank ≤3° past wanted, nose ≤5° past) before it counts as met in the air |
| OL2 (dies out) | 1.14 (1) `k_rate_pitch` 1.5 /s; (2)(b) heading hunting | met — the pitch circling that prompted this amendment is gone (stick sd 0.001 at rest, user: *"about still, acceptable"*); the heading's own hunting at rest already dies out on the flown data (±2°–4°, each swing 22 % smaller than the last) |
| OL3 (fast correction) | unaffected by amendment 4 | met, carried from the prior check |
| OL7 (every change is an S) | 1.14 (1), the stop-distance generator replacing the square-root braking line | met — still a continuous value/rate/acceleration profile bounded by `v_max`; bench test (z) asserts no goal is passed by more than 2 % and a non-finite/zero `j_max` row moves nothing |
| OL13 (limits are numbers, not switching behaviour) | U76 (ordinary-turn bank limit) open | met, pending — 30° is proposed as a tunable first value for the next card, not a new behavioural branch; see Finding 1 below on how it sits next to the break's 40° |
| OL14 (protection only adds a demand) | 1.14 (1), the floor's `a_lo` | met, and this is itself a "sane values" fix in the other direction from the usual case — the old `max(a_u*, a_need)` could *never* ask the collective down, even with zero protective need, which is a routine behaviour silently gated by a protective-shaped formula that never released. `a_lo` is bounded between `−a_free` (existing downward cap) and `a_need` itself, so when need is real it is undiminished and when need is zero the floor no longer blocks an ordinary descent |
| OL14 / rank order (aircraft limit before protective, before routine) | 1.14 (2)(c) | met, re-confirmed in flight, not just design — the collective sat at its stop in both measured turns and the trace shows "the limiter switched from pace to the rpm line" exactly at 89.1–89.3 % rotor RPM, i.e. the aircraft-limit line (rank 1) bound before the turn's own demand (rank 3) got everything it asked for, as designed since the amendment 2a/2b whole-plan check |
| OL19 (predictable, no learning) | 1.14 (3) D4-2, new `beta_rest` state | met, narrowed — `beta_rest` only moves while the aircraft is near rest (`turn_settle_deg_s`, `takeover_level_bank_deg`, both existing) and is explicitly placed in the same category as 1.9's resting trim, not a cross-flight memory; it is reset at every take |
| OL21 (ordinary flight no worse) | deferred → Stage 1's card (section 7, "Amendment 4: Stage 1 continues, and its card changes") | deferred correctly — the named target states its own go criteria for the heading content this amendment exists to fix, and the target entry explicitly carries this expectation forward ("Stage 2's own card then keeps height and speed changes...") |

**The three things this check was specifically asked to trace:**

1. **Does D4-2's steering by the speed vector still serve "heading 141 = the nose"?** Yes, by construction, checked
   against the formula, not the plan's description of it. `psi_s = psi + beta − beta_rest`, and `beta_rest` only
   tracks while `|v_ref| < 0.3 °/s` and `|bank| < 5°` — so at rest `psi_s` equals the nose's heading exactly, and a
   take resets `beta_rest` to the present sideslip. The commanded goal (Diagram 8's `G` node) is labelled "the
   nose's heading," and 1.14 (3) states plainly: "the in-band flag, the status line, the spoken readback and the
   yaw damping keep reading the nose." The speed-vector steering is an *internal* feedback variable used only to
   decide how hard to bank mid-turn — it never substitutes for the nose in what the pilot is told or what the law
   reports as reached.
2. **Does Stage 6a (1.14 (5)) read the user's words on the SAU faithfully?** Yes, checked clause by clause against
   the flight file's verbatim quote. "A channel is on only while the law holds a reached, settled attitude" matches
   *"when desired attitude/heading is reached and is fairly stable, then SAU can stabilize it"*; "while it changes
   attitude on purpose the trimmer is held or the channel is off" matches *"when changing attitude deliberately,
   either the trimmer must be kept pressed, or the channel switched off"*; "H for a held heading only" matches *"H
   channel is for holding a heading, cannot be used in turns"*; "a channel holds what it had at switch-on" matches
   *"each channel tries to stabilize to the setting it was at when turned on."* The stage's placement (after Stage
   6, built only if a swing at rest remains, with its own explore first) matches *"First priority is to get the
   Mode 1 flying to work"* — the SAU stage is explicitly not required for Mode 1 to work, only for comfort on top
   of it.
3. **Does the full-collective rule avoid a false "sane values" breach for a control on its stop alone?** Yes. 1.14
   (2)(c) quotes the user's rule directly ("100 % is ok as long as it does not lead to other problems like rotor
   RPM dropping too low, or the other axises going out of control") and its own reading of the turns concludes "the
   collective and the rotor are inside what is allowed. The axis that was not in hand is yaw" — the plan correctly
   locates the real gap (pedal authority, deferred to D4-3 and the next card) rather than flagging the collective's
   own position. This matches the CLAUDE.md "Sane values, always" rule's shape exactly: a control sitting on its
   physical stop is not itself the violation; an uncontrolled axis elsewhere is.

### Findings

1. **An ordinary turn's bank limit (45° in the user's own tuning file) can now exceed a break's defining 40° — the
   plan names the number but not the tension with OL16's wording.** Lens: non-obvious case / grounded in.
   - OL16 reads *"A break is a turn with 40° of bank... just a faster turn"*, and says the distinguishing feature
     is *"by targets and the break pace alone"* — not bank magnitude. So this is not a contradiction of what OL16
     actually asserts.
   - In the sim: with the tuning file as it stands, an "ordinary" turn can bank 5° deeper than a break, and U76's
     own text acknowledges both numbers side by side (*"Your tuning file sets the ordinary turn's bank limit to
     45° (the default is 20°; a break is 40°)"*) without discussing whether that is the intended relationship.
   - The pilot would see: an ordinary turn holding more bank than the break he last flew, which may read as
     "turns are breaks now" even though the law distinguishes them by pace and target, not bank.
   - Suggests: confirm with U76 whether an ordinary turn should ever be allowed to out-bank a break, or whether the
     ordinary-turn limit should be capped at or below 40° regardless of the tuning file's current value. Not
     blocking — the tuning file is the pilot's own setting, not something the plan introduced.

### Questions for the user

- Folded into U76 above: should an ordinary turn's bank cap be bounded at or below the break's 40°, independent
  of whatever the tuning file currently holds, so "break" keeps bank as one of its distinguishing marks even
  though OL16 does not require it?
- U77 and U78 are unresolved too, but neither changes what gets built; U76 is the one that sizes the next card
  directly ("fly the next card at 30°") and is worth settling before that flight, not just before the build.

## Whole-plan check — 2026-12-05 (amendment 4)

**Verdict:** ALIGNED. Triggered by AGENTS.md's "before each flight card" rule (amendment 4's own "What you must
do" names one flight next), not by amendment count — only one amendment (4) has landed since the last whole-plan
check (2026-12-04, amendments 2b and 3).

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 4's own:**
U62–U78 as listed above, through amendment 3's confirmed rank order (aircraft limit, then protective, then
routine) and amendment 4's: `k_rate_pitch` split from roll's gain; the floor's `a_lo` (bounded downward ask); the
stop-distance generator; D4-1 (reference waits by its own clock, never copies the aircraft's rate); D4-2 (bank
steers the speed vector, pedals bring the nose, `psi_s` used only internally); D4-3 (yaw numbers deferred to
flight); Stage 6a named and deferred.

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 4, `a_lo` (floor's downward bound) | 1.3/section 3's `a_u* = max(a_u*, a_need)`, the rank-order check from the amendment 2a/2b whole-plan pass | yes, but in the safe direction — the floor line can now ask the collective down, where before it could only ever ask up or do nothing. Checked against the formula: when `a_need` is real (close to a_ref or above), `a_lo → a_need`, identical to before; when `a_need` is zero, `a_lo` is bounded at `−a_free`, an *existing* downward-acceleration cap, not a new unbounded release | none — this closes a real "a need must be real before it is acted on" gap (CLAUDE.md) rather than opening one. It is the opposite of the BL-16 shape: a protective-shaped formula that used to silently restrict routine flight (never allowed a descent) now correctly stands aside when there is no real need, and still binds at full strength when there is |
| 4, `k_rate_pitch` split to 1.5 /s | amendment 1a's shared `K_rate` 4.0 /s (pitch and roll together), carried through every stage-table go criterion that reads nose rate | yes — pitch is now its own, slower number; roll is unchanged and separately re-measured (3.4°–4.5° lag at 8.5 °/s, judged fine). No interaction found with the rank order or any protective line: this is purely the inner rate loop's own gain, the same class of change as amendment 3's `rho_s`/`alpha_span` re-measurements | none |
| 4, D4-1 (reference waits by its own clock) applied to heading only | 1.2's existing lead-bound mechanism, shared code with speed and height references | **yes, and this is the interaction this check exists to catch.** The defect D4-1 fixes (the reference copying the aircraft's own rate once 5° ahead, which let the heading step the wanted bank by 20°–25° and carry the reference past the goal) lived in code speed and height references still use. The plan does not silently assume they are fine: 1.14 (3) says so itself — *"Speed and height keep theirs for now (not flown as a fault: both heights ended within 5 m). They have the same property and it is a named risk with a bench case."* So the same latent defect is left in two sibling mechanisms, disclosed rather than hidden, but not yet fixed or even bench-tested for the equivalent fault (a height or speed goal set far enough ahead, with the aircraft briefly running ahead of its own reference, stepping the wanted climb or acceleration the way the heading case stepped the wanted bank) | **carried as a question below, not a blocking Finding** — disclosed and risk-tracked, the same shape the plan-aligner has repeatedly found acceptable (amendment 3's Finding 2, the lift-vector memory notes) when a gap is named rather than silent. The size of the gap for speed/height is unmeasured, unlike heading's, which was measured directly from a real upset |
| 4, D4-2 (`psi_s` replaces `psi` in 1.2/1.3's heading error) | nothing downstream of the heading-rate formula changes reference — hand-back's yaw-rate threshold (U73), the in-band flag, readback, and `left_i`'s wanted-rate subtraction all still read the raw nose/measured rate, not `psi_s` | no — `psi_s` is scoped to exactly the one formula (wanted turn rate) that needed the earlier feedback fixed; every other consumer of heading state is unchanged, checked directly against 1.14 (3)'s own list of what still reads the nose | none |
| 4, Stage 6a (SAU) | nothing yet — no mechanism built, only named and deferred behind its own six open questions and an explore | no | none; this is scheduling, not a mechanism |

### Checking "ground avoidance", "control left" and the floor against their own names (again, after amendment 4)

- **`a_need` (ground avoidance).** Unchanged by amendment 4: still real terrain/height state in, capped at
  `protective_accel_cap_mps2`, delivered at the collective's rate-limited pace.
- **`a_lo` (floor, new this pass).** Its two terms are `a_need` (real state) and a fixed existing downward cap
  (`a_free`) scaled by how far `a_need` is from its own reference (`a_ref`) — both existing constants, no new
  state-dependent multiplier that could grow unbounded. It takes no routine goal as an input; it only widens or
  narrows how much routine descent the floor permits, and only when there is genuinely little protective need.
- **`left_i` (control left).** Unchanged by amendment 4; still subtracts the law's own wanted rate before measuring
  deviation (verified in the prior two passes), and amendment 4 does not touch it.

### Sane values, always

Checked against root `CLAUDE.md`. The one real cross-mechanism interaction amendment 4 introduces (`a_lo`) moves
in the safe direction and stays inside existing, named caps. The rank order (aircraft limit before protective
before routine) was not just asserted but *measured* in this amendment's own flight — the rotor-RPM line visibly
took over from the pace line at 89.1–89.3 % in both turns, exactly where it should. The one open item (speed and
height keeping the un-fixed lead-bound behaviour D4-1 replaced for heading) is disclosed by the plan itself, not
silently carried, and is recorded below as a question rather than a Finding because the plan already names it as
a risk with a bench case rather than treating it as closed.

### Questions for the user

- D4-1's fix removed a measured defect for heading (a 20°–25° step in the wanted bank). Speed and height share the
  same underlying lead-bound code and, by the plan's own words, "have the same property." Do you want the
  equivalent bench case built and run for speed and height before Stage 2's card, rather than carrying the same
  class of defect forward on the strength that it "was not flown as a fault" so far?
- Carried from the per-amendment check: should the ordinary-turn bank cap (U76) ever be allowed to exceed the
  break's 40°, independent of the tuning file's current 45°?

### Note: U76–U78 answered, 2026-12-05 (`ab831daf` on the feature branch, not merged into this worktree)

The user answered all three (verbatim): *"U76 - yes. And I can change the tuning.toml values to whatever is
needed during BL-B154."* / *"U77 - yes for nose. Note that with cross wind the actual velocity vector may not
have the same heading."* / *"U78 - yes, let's first see how flight law behaves and SAU stage only if needed."*
Recorded on `ab831daf` (`plan.md`, Part 2): U77's "direction of flight ≤ 3° past" go criterion is dropped from
Stage 1 (4)'s list — "the speed vector's heading goes at most 3° past the goal" above — the nose criteria (≤5°
past, inside 2° at 10 s, no swing over ±1° after 20 s) stand alone; D4-2's steered heading must be air-relative,
never the ground track.

**Effect on this check: none of it changes the verdict, and two of the three strengthen it.**

- **U77 confirms, in the user's own words, exactly what the per-amendment check above verified against the
  formula:** "heading 141" means the nose, not the speed vector — *"yes for nose"* — and the reason given
  (crosswind can separate the velocity vector's heading from the nose's) is the same reason D4-2 scopes `psi_s`
  to one internal formula and leaves readback, status and the in-band flag reading the raw nose. Dropping the
  speed-vector-proximity criterion from Stage 1's go list removes a proxy measure, not the real one; the
  expectation this check traced (OL17's "heading 141 still means the nose") is, if anything, now more squarely
  the card's actual gate rather than shared with an intermediate variable.
- **"Air-relative, never ground track" directly answers the open risk D4-2 already carried** (1.14 (3): *"In
  wind it is not known whether the exported sideslip is against the air"*, cards held to calm air until it is).
  This is now a stated design requirement rather than an open question — before Stage 1's card can fly in any
  wind, the exported sideslip signal (or `beta`'s source) must be confirmed or made air-relative, not derived
  from ground track. That confirmation is still outstanding (the wind leg, 1.13's item (e), has still not been
  flown), so the calm-air gate on every card stands exactly as this check already read it; nothing here is newly
  at risk, and the requirement narrows how Stage 1 may later be extended to wind rather than loosening anything
  that was checked above.
- **U76 answered "yes" and explicitly keeps the tuning value in the user's own hands** ("I can change the
  tuning.toml values to whatever is needed"), which is a direct answer to this check's Finding 1 and first
  Question: the user has chosen to own the ordinary-turn/break bank relationship as a tuning decision for the
  duration of BL-B154 rather than have the plan fix a rule for it. Finding 1 is resolved, not outstanding — not
  because the tension disappeared, but because the user has said who decides it and how.
- **U78 confirms Stage 6a's placement and condition exactly as the per-amendment check traced it** ("SAU stage
  only if needed," after seeing how the law behaves) — no change to that row.

The one question this check still carries forward unresolved is the D4-1 sibling-mechanism question (speed and
height keeping heading's un-fixed lead-bound property) — none of U76–U78 touches it.

### Note: the D4-1 sibling-mechanism question is closed, 2026-12-05 (Stage 1 continuation, amendment 4 build)

`implementation-stage1.md`, "Stage 1 continuation (amendment 4)": during the build the user said, verbatim,
*"Speed and height change slower, so it may be alright because of that. But it should still use the look ahead
rather that follow behind logic. Everything really, should use look ahead logic... anticipating what is going to
happen and reacting early."* So D4-1 (every reference waits by its own clock) was built for speed and height as
well as heading, and the old lead-bound code is gone. This answers the question this file carried forward above
— no separate action needed.

## Plan check, amendment 5 (2026-12-05)

**Verdict:** ALIGNED, with one gap worth fixing before the next card flies.

Checked amendment 5 (the header table, Part 1's "What you must do", Diagram 9, section 1.15, tests (ad)–(ai),
U79/U80) against the goal check's OL1–OL22 and `docs/acceptance/2026-12-05-bl-b154-card1-flight.md` (the user's
words are the specification: *"5 deg overshoot is not bad, but it does cause a little bit of oscillation back
and forth before stabilizing. Acceptable, but I'd prefer S-curve without oscillation for all the alt,speed,
heading goals."*). Amendment 5 is, like 2b/3/4, a diagnosis-and-fix pass on a real flight, and most rows below
confirm the plan's own account against the trace rather than find something new.

| expectation | stage | status |
|---|---|---|
| OL1 (never violent) | 1.15 (4) D5-1–D5-4; Diagram 9 | met, bench only — the bench (built to reproduce card 1 within 0.5°) shows the nose past the goal falling from 4.6°–9.1° (as built) to 0.1°–0.9° with all four changes; not yet flown. Gated by card 1's own re-flight and 1.15 (6)'s go criteria |
| OL2 (dies out) | 1.15 (1)–(4) | met, and this is the amendment's own reason for existing — the card's measured swing (one every 22 s, each 0.34–0.48 of the one before) is traced to a specific cause (the pedal trailing the roll-out by the ball's 10 s) and the fix (D5-1, D5-3) targets that cause directly, not a general damping term |
| OL3 (fast correction) | unaffected by amendment 5 | met, carried |
| OL7 (every change is an S) | 1.15 (4) D5-6 (`lift_wait`) | met — D5-6 is a continuous input on the speed plan's own clock (`wait_spd = min(wait_spd, lift_wait)`), the same form as 1.8's control-left pace; no new case or switching branch |
| OL13 (limits are numbers, not switching behaviour) | 1.15 (4): `k_turn_table`, `turn_ped_lead_s`, `turn_ped_scale`, `turn_ped_max`, `bank_lead_share`, `beta_rest_ball`, `lift_wait_span_g` | met — seven new values, each with a source and a range, on the in-flight tuning list; none is a new behavioural branch |
| OL14 (protection only adds a demand; rank order) | D5-2's lead scaled by `share` (1.4's existing lift-sharing allowance); D5-6's `lift_wait` | met — D5-2's bank lead is reduced, never amplified, by how much lift-sharing allowance the turn has left, so when an aircraft limit is binding the look-ahead refinement backs off toward the plainer `k_att`-alone behaviour (the conservative case), not the other way round. D5-6 throttles the **routine** speed plan by the real lift shortfall the law's own last step measured (`n_av - n*`, same shape as 1.8's `left_i`, not a routine goal leaking into a protective term) |
| OL19 (predictable, no learning) | D5-3 narrows `beta_rest`'s "at rest" gate (adds nose rate < 0.3 °/s and ball within 0.01 of centre) | met, narrowed further — still a resting trim reset at every take, now gated more strictly so it cannot update mid-swing (card 1's own measured failure mode) |
| OL21 (ordinary flight no worse) | deferred → 1.15 (6), the next card's go criteria | deferred correctly — 1.15 (6) is a complete, numbered go list (heading, bank, hold, height, speed) for exactly the behaviour this amendment changes |

### The four pairs this check was asked to trace

1. **D5-1 (pedal 0.5 s ahead of the bank) and the yaw damping / D4-3's ball pedal.** No conflict. D5-1 is a new
   **feed-forward position** term ("only its change moves the pedals, as the yaw damping already works," 1.15
   (4)) added to the existing pedal content (expected pedal with the collective, pedal against speed, the ball's
   slow 0.3 /s correction, and damping of yaw the bank does not explain) — it replaces none of them. The target
   stays a centred ball; D5-1 only changes how much residual the ball's slow correction has to find. Card 1's own
   trace supports this reading directly: the turn's pedal (0.26 right of level) was previously found *only*
   through the ball, over 8 s; D5-1 supplies that same pedal position up front, from the bank the law is already
   asking for, so the ball is left with "the small remainder" (Diagram 9's own words). This is ordinary
   feed-forward-plus-feedback, not double-counting.
2. **D5-2 (roll rate leads the roll-out only) and the bank limits / D4-1's wait clock.** Checked and found
   deliberately asymmetric, which is the right shape. The plan tried the symmetric version and rejected it on
   exactly this ground: *"the same lead toward more bank took the bank 3.4° to 4.1° past its limit... so it is
   not used there; the roll-in keeps D4-1's waiting clock"* (D5-2's own text). So the lead only ever shortens a
   turn's exit, never lengthens its entry past the 30°/40° limit (U76/U78), and the roll rate keeps its existing
   20 °/s / 25 °/s² bounds regardless — "nothing can move faster than before" (D5-2's own words). No finding.
3. **D5-6 (speed plan eases as lift margin falls) and U80's lower `speed_accel_cap_mps2` / the rotor-RPM line.**
   **Finding 1, below** — U80 was answered "yes" but the constant change it names is not in amendment 5's own
   build order, Files Changed list, or the next card's go criteria.
4. **D5-5 (the lift row's 0.74 shortfall) and anything that already assumes full delivery.** U79's recommended
   2 m / 2 % height go-criterion for the next card is explicitly sized on the assumption the shortfall gets fixed
   ("why: ... what the height does once the lift row gives what it is asked"). This is **not** a silent
   assumption: the plan's own Risks section states the failure mode by name and with numbers — *"If it is [the
   aircraft's and not the law's], height changes keep a single overshoot of about 2 m in 27 m... until a further
   design pass. Inside the user's ±10 % of height, outside U79's recommended 2 m."* Checked and disclosed, not a
   Finding — the same shape this check has repeatedly accepted (amendment 3's Finding 2; the amendment 4 D4-1
   sibling question, closed above) when a gap is named with its consequence rather than carried silently.

### Findings

1. **U80 was answered "yes," but nothing in amendment 5's own build steps, Files Changed list, or the next
   card's go criteria changes `speed_accel_cap_mps2`.** Lens: grounded in / world truth.
   - The Decisions text states the action plainly: *"U80 yes, a routine speed change puts the nose at most 10°
     below the horizon, so `speed_accel_cap_mps2` goes from 1.4 to about 0.9 m/s² (the build sets the exact
     value..."* and *"Nothing is changed until you answer"* (now answered).
   - In the plan: "Amendment 5, the order of this continuation" ((a) through (j)) has no step for it; the Files
     Changed list for "Amendment 5 (Stage 1, continued again)" names seven new `flight_profile.lua` constants and
     two `rho_d_table` values (D5-4) but not `speed_accel_cap_mps2`; 1.15 (6)'s go criteria for a speed change
     check overshoot, back-through and "the nose reversing by more than 2° at most once" — none checks the peak
     nose angle itself, which is what U80 actually answered.
   - The plan's own Risks section even treats U80 as a safety net for D5-6: *"If [D5-6] is not built, a 50 km/h
     speed-up at 250 km/h keeps nodding the nose twice; U80's answer (a gentler speed plan) would then be the
     simpler cure."* If U80's change is never wired in, that net does not exist — regardless of whether D5-6's
     bench gate (ai) passes or fails, the user's accepted 10°-nose recommendation has no path into the build.
   - `speed_accel_cap_mps2` is also **not** scoped to `one_law`: it lives at the top level of `flight_profile.lua`
     (line 120) and is read by both `flight_control.lua` (today's law, line 2882) and `flight_law_one.lua` (the
     new law, line 825) — a change made for BL-B154 reaches today's default, still-flying law too, which the
     Decisions text does not mention.
   - The pilot would see: a routine 50 km/h speed-up still asking the nose 14° down and the whole collective at
     250 km/h — exactly what card 1 showed and what U80 was answered to fix — with no go-criterion in place to
     catch it on the next card.
   - Suggests: add the `speed_accel_cap_mps2` change to amendment 5's build steps and Files Changed, and add a
     peak-nose-angle check (≤10°, U80) to 1.15 (6)'s speed-change go criteria; and confirm with the user whether
     retuning this shared constant for today's law too (not just `one_law`) is intended or should be scoped to
     the `one_law` block only.

### Questions for the user

- Folded into Finding 1: should `speed_accel_cap_mps2` (shared between today's law and the new one) actually be
  lowered for **both** laws, or only for `one_law`'s own speed plan? The Decisions text names the shared
  constant without saying.
- Carried, unresolved: none — the D4-1 sibling question is closed (note above); U76–U78 are answered.

## Whole-plan check — 2026-12-05 (amendment 5)

**Verdict:** ALIGNED, with Finding 1 above carried in. Triggered by AGENTS.md's "before each flight card" rule:
amendment 5's own "What you must do" names card 1 again, plus two kinds of change (100 m height, 50 km/h speed)
not flown on a card before.

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 5's own:**
U62–U80 as listed above, through amendment 4's rank order, `a_lo`, D4-1 (now built for all three references),
D4-2, D4-3, Stage 6a; and amendment 5's D5-1 (turn pedal, feed-forward), D5-2 (bank lead, one-sided), D5-3
(narrowed `beta_rest` gate), D5-4 (two `rho_d_table` values), D5-5 (lift-row shortfall, measured, not yet
designed on), D5-6 (speed-plan easing on lift margin, behind its own bench gate).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 5, D5-1 (turn pedal, feed-forward) | the pedal content of 1.7 ("Pedals": expected pedal with the collective, pedal against speed, the ball's slow 0.3 /s correction, damping of yaw the bank does not explain) | yes, additively — a fourth, new term, not a replacement of any of the other three. Checked against the formula: it is a position, so only its *change* moves the pedals, the same convention the existing damping term already uses; a take in a bank moves nothing (roll rate zero at a take) | none — feed-forward reduces what the slow ball-centring feedback has to find; it does not compete with it (pair 1 above) |
| 5, D5-2 (bank lead, roll rate) | the 30°/40° bank limit (U76/U78); D4-1's roll-in wait clock | yes, but bounded by construction and tested against the limit directly — the symmetric (both-directions) version was tried on the bench, found to push the bank 3.4°–4.1° past its limit, and rejected for exactly that reason. The shipped form only ever reduces bank (`lead * phi > 0` zeroes it), so it cannot interact with the bank-limit rank the way an unbounded lead could | none (pair 2 above) |
| 5, D5-3 (narrower `beta_rest` gate) | 1.14's existing "at rest" condition (heading reference under 0.3 °/s, bank under 5°) | yes, narrowing only — two conditions added (nose's own turn rate < 0.3 °/s, ball within 0.01 of centre), none removed. Still a resting trim, reset at every take (OL19) | none |
| 5, D5-6 (speed-plan `lift_wait`) | 1.8's `left_i` (control left, the same `n_av`/`n*` shape); U80's `speed_accel_cap_mps2` recommendation; the floor's `a_lo` (amendment 4) | **yes, and incompletely carried through** — D5-6 is itself gated (built only if its own bench test shows the fault) and, if built, is the structural fix for the same symptom U80's cap reduction was recommended to fix as "the simpler cure." Neither mechanism's presence is conditioned on the other in the plan, and U80's half of the pair is not wired into any build step at all (Finding 1) | **Finding 1** |
| 5, D5-5 (lift-row shortfall, measured only) | U79's 2 m / 2 % height go-criterion for the next card | yes, and disclosed — the go-criterion's size assumes the shortfall is fixed; the Risks section states the alternative outcome and its number if it is the aircraft's and not the law's | none (pair 4 above; disclosed, not silent) |

### Checking "ground avoidance", "control left" and the floor against their own names (again, after amendment 5)

- **`a_need` (ground avoidance).** Untouched by amendment 5.
- **`a_lo` (floor).** Untouched by amendment 5.
- **`left_i` (control left).** Untouched directly, but amendment 5 adds a sibling of the same shape, `lift_wait`
  (D5-6): `lift_left = n_av - n*`, i.e. the real shortfall between what the lift row delivered and what the law's
  own last step asked for — not a routine goal read as if it were a need (the BL-16 retro's warning shape). It is
  bounded to `[0, 1]` by `lift_wait_span_g` and only ever **throttles down** the routine speed plan's own clock,
  never up, and never touches the floor or ground-avoidance paths. Consistent with `left_i`'s own shape (verified
  in the amendment 2a/2b whole-plan check) and with CLAUDE.md's rank order: a real aircraft-limit shortfall
  tempering a routine ambition, not the reverse.

### Sane values, always

Checked against root `CLAUDE.md`. Every new amendment-5 mechanism is bounded: D5-1 by `turn_ped_max`; D5-2's lead
is one-sided and the roll rate keeps its existing 20 °/s / 25 °/s² bounds; D5-3 only narrows an existing gate;
D5-6's `lift_wait` is clamped to `[0, 1]` and only reduces a routine demand. No new mechanism can move a control
faster or further than before amendment 5. The one gap (Finding 1) is not a "sane values" violation in the sense
of an unbounded or unphysical output — it is an accepted user recommendation (a tighter nose-angle bound, itself
a safety-flavoured tightening) that the plan's own build steps do not yet carry out, so the aircraft would simply
keep doing what it did on card 1 rather than what the user asked for.

### Questions for the user

- Carried from the per-amendment check: should `speed_accel_cap_mps2` be lowered for both laws or for `one_law`
  only, now that U80 is answered (Finding 1)?

**Note, closed before amendment 6: Finding 1 (U80 unwired) fixed.** `plan.md` 1.15 (7), "U80, wired into the
build (main-loop addition, 2026-12-05, after the plan check found it unwired)": `one_law.speed_accel_cap_mps2`
added to the one law's own profile table (scoped, not shared with `flight_control.lua`), a toy test and a card
go-criterion added. Verified in code: `flight_law_one.lua:872` reads `cfg.speed_accel_cap_mps2`,
`flight_profile.lua:1278` sets `one_law.speed_accel_cap_mps2 = 0.8` separately from the top-level `1.4` at line
120 that `flight_control.lua:2882` still reads. The question above (both laws or `one_law` only) is answered in
the doing: `one_law` only.

## Plan check, amendment 6 (2026-12-05)

**Verdict:** ALIGNED.

Checked amendment 6 (the header table, Diagram 10, section 1.16 (1)–(8), U81–U85) against the goal check's
OL1–OL22 and `docs/acceptance/2026-12-05-bl-b154-card2-flight.md` (the user's words are the specification:
*"shift the S-curve end time forward so that it matches what the aircraft is giving ... This must not cause
lazy changes ... but aligning the curve to what the aircraft can actually provide, dynamically in the air"*;
*"DCS does not simulate rotor overpeed adverce effects"*; *"speed dependent. This is again why I resist fixed
numeric limits"*). Design only — no law code changes in this pass (confirmed: `grep` for `lead_height_m`,
`lift_per_vs`, and `wait_h`'s formula in `flight_law_one.lua` shows the pre-amendment-6 code still in place,
e.g. `floor_c = math.min(prev.c, profile.routine_collective_min)` at line 1418, and `wait.h` still built on
`cfg.lead_height_rate_mps` at line 1154–1155). Amendment 6 continues the same diagnosis-and-fix habit as 2b/3/4/5
— most of what follows confirms the plan's own account against the trace and the bench rather than finding
something new.

| expectation | stage | status |
|---|---|---|
| OL1 (never violent, no special rule catches it) | D6-1, D6-3 | met, bench only — no new behavioural branch; `lo_c` is still only the travel stop and the pace (1.16 (4)); the lift row's look-ahead is bounded at ×1.5 (`min(..., 0.5)`) and is zero at rest. Not yet flown; gated by card 3 |
| OL2 (dies out) | D6-2, D6-3 | met, bench only — the two overruns (3.66 m, 2.83 m) fall to 0.31 m / 0.18 m on the bench with no new oscillation introduced; the fault that could have made it worse (a clock stuck for good, found in (1)) is the thing D6-2 removes, not adds |
| OL7 (every change is an S) | D6-2 (`wait_h`) | met — `wait_h` is `wait_factor`, the same continuous function speed and heading already use, applied to height's own value; no new case or switching branch |
| OL8 (not slow; climb/sink about 8 m/s) | D6-1, (5) | met, and improved — the removed fixed floor was *under*-delivering the user's own 8–10 m/s figure (6.1–7.0 m/s at −0.5); D6-1 lets the plan's existing 8 m/s cap (`routine_descent_rate_mps`, untouched) actually reach the collective, rather than being silently capped below it by a position-based proxy |
| OL13 (limits are numbers, margins on controls, not switching behaviour) | D6-1 | met, squarely — this is the amendment's own stated frame (header: "limits on goals ... margins on controls ... no fixed control positions") and directly answers the user's *"speed dependent ... I resist fixed numeric limits"*; the removed `routine_collective_min` was exactly a fixed control position |
| OL14 (protection only adds a demand; rank order: aircraft limit, then protective, then routine) | D6-1, D6-2 | met, verified in code, not just the plan's description — `a_need`/`a_lo` (the floor's protective line, `flight_law_one.lua:1212-1217`) is computed independently of `wait.h` and is never multiplied by it; only `nx.ref_h.a` (the routine plan's own acceleration, line 1198) is scaled by the clock. So D6-2's new wait mechanism throttles the routine height plan only and cannot be read by ground avoidance or the floor — the opposite of the BL-16 "uncapped terrain branch fed by a routine goal" shape |
| OL19 (predictable, no learning) | U82; D6-2, D6-4 | met — U82's own text quotes both the proposal's "learnt in flight" wording and the user's 2026-12-04 "drop... learning... aircraft memory" and states which one the design follows (the second); D6-2's clock and D6-4's toy loss are both pure functions of the present state, nothing carried between changes |
| OL20 (rough values are enough) | D6-3's `lift_per_vs_table` | met, with disclosed uncertainty — one speed (200 km/h) is measured, the other three entries are the same value repeated and named as inferred in the table itself; the bench shows the 2 m go holds for any true loss from 0 to 0.9 m/s² per m/s, which is the margin the "rough value" expectation needs |
| OL21 (ordinary flight no worse) | deferred → (8), card 3's go | deferred correctly — (8) is a complete, numbered go list (height, and a repeat of card 2's turns/holds/speed) and explicitly carries forward 1.15 (6)'s criteria for everything amendment 6 does not touch |

### The four interactions this check was asked to trace

1. **D6-2 (height clock waits on height, 5 m lead) against D4-1's speed/heading clocks and the clock-restart
   fault.** Consistent, and D6-2 is the fix for a real fault, not a cosmetic change. Before this amendment,
   height's clock waited on the climb *rate* (`lead_height_rate_mps`, the quantity 1.14's D4-1 note says height
   "kept... the quantity its lead has always bounded" rather than switching to the value, unlike heading and
   speed which already waited on their own planned value). The plan's own bench finding: a clock built on the
   rate can stop for good — once the plan's vertical speed is far enough ahead, the clock halts, the aircraft
   flies to a plan that no longer moves, closes the gap in rate but never in height, and the clock never
   restarts (1.16 (1): "a clock on the value cannot do this: an aircraft flying to a stopped plan closes the gap,
   and the clock runs again"). Card 2 was 0.24 m/s from the start of exactly that failure (1.36 against a 1.6 m/s
   stop point). D6-2 switches height to wait on the height gap itself, the same form `wait_factor` already gives
   speed (3 m/s lead) and heading (5° lead) — "after D6-2 all three plans wait the same way, on the thing they
   plan" (1.16 (3)). This also closes a loose end from the amendment-4 whole-plan check's own carried question
   (whether speed and height share heading's "copies the aircraft's rate" defect) in a way that check did not
   anticipate: the 2026-12-05 "Stage 1 continuation" note said D4-1 was "built for speed and height... as well as
   heading," but height's *lead quantity* stayed the rate, not the value — a real, if narrow, gap between what
   was reported closed and what the code did. Amendment 6 finds this itself (self-audited) and fixes it; no
   finding needed here, same shape the prior checks have repeatedly accepted when the plan catches its own gap.
2. **D6-3 (lift row counts the loss ahead of it, ×1.2 at 200 km/h, bounded ×1.5) against the floor's `a_lo`, the
   rotor RPM line, the sharing at the collective stop, and amendment 5's U80 speed cap.** No conflict found.
   `a_lo` (the floor's protective bound, D4-1 era): D6-3's `e_lift` term is computed from `a_u*`, the *wanted*
   upward acceleration the row already has "after the sharing and the floor's bound" (1.16 (4)) — it adds a
   look-ahead on top of what the floor already decided, never bypasses it. The rotor RPM line: unaffected: it
   still bounds how fast the collective's *rise* may go by where the RPM will be in 1 s; D6-3 changes what
   acceleration is asked for, not how fast the collective is allowed to answer it, so the existing pace/RPM
   bounds apply to the result exactly as before. The sharing at a collective stop (Diagram 3's "one dial, least
   left of the three"): D6-3's term still goes through the ordinary solve and "the wanted acceleration keeps its
   own bounds (−0.3 g, +1.0 g) and the collective its pace" (1.16 (4)) — it is not a side-channel write.
   U80's speed cap (`one_law.speed_accel_cap_mps2`): a different axis (forward acceleration/pitch vs. upward
   acceleration/collective), solved together in the same step (1.7) as before; nothing in D6-3's text or formula
   reads or changes the speed cap, and the two are independent inputs into the same unchanged multi-axis solve
   that amendment 2a's whole-plan check already verified. No new coupling.
3. **D6-1 (no fixed collective floor) against what stops the sortie-12 "collective to minimum" lurch.** Answered
   directly by 1.16 (5), with bench cases for exactly the failure shape. What replaces the removed position floor
   is not one thing but a stack of bounds that are each a real limit, not an approximation: the plan's own 8 m/s
   descent cap (`routine_descent_rate_mps`, a limit on the *goal*, unchanged), how fast that builds
   (`alt_accel_cap_fast_mps2`, `jerk_height_mps3`), the collective's pace (0.4 /s both ways, unchanged), D6-2 (the
   plan waits once the aircraft falls behind), and D6-3 (the collective is moved for the sink as it builds, not
   after). On the bench this combination settles a descent at about −0.6 to −0.7, reached gradually (0.3–0.4 /s),
   never the lurch's "sits on the bottom stop for several seconds while the sink passes 10 m/s." Table (5)'s own
   worst row ("a take sinking 12 m/s, told to hold") is the sortie-12 shape directly: on the bench it is "arrested;
   no hand-back," collective recovering through −0.51 up to +0.56, not pinned at the bottom. The one caveat the
   plan names itself: at a higher per-aircraft lift loss (0.9 /s, untested in flight) "both stops are reached for
   a moment," and the bottom-stop case *is* allowed — but bounded, because "the sink is still at most the plan's
   8 m/s, which is what made sortie 12 a lurch" (1.16 (5)) was a sink well past that, with no plan governing it at
   all. The lurch's actual cause (an unbounded demand with no goal-level cap) is removed; the position floor that
   had stood in for that cap is retired only once its job is done by real limits elsewhere.
4. **Card 3's off/on pair (rows 2 and 3) as the real test of the cause.** Correctly isolates the claim. Row 2
   (`lift_per_vs_scale` 0, D6-1 and D6-2 only) and row 3 (`lift_per_vs_scale` 1, D6-3 added) fly the identical
   height change with only D6-3 toggled — exactly the controlled pair the bench table in (4) needs a flight
   counterpart for: the bench shows D6-1 alone barely changes (or, for the descent, slightly worsens) the
   overshoot (2.78 m past vs. the as-built 2.45 m), while D6-1+D6-3 together bring it to 0.18–0.31 m. If card 3's
   row 2 and row 3 do not differ by about what the bench says, the plan says so itself: "the cause is not the
   whole story and the build stops there" (Risks). The card is the right instrument for the claim it is testing.

### Findings

None blocking. One self-found-and-fixed gap is noted above (interaction 1) rather than raised as a finding, per
the standing practice of not re-raising what the plan's own pass already caught and closed.

### Questions for the user

- `lead_height_m` (5 m) is one number at every height, and the plan says so itself: at the 50 m floor it is the
  whole of your ±10 % tolerance, and no card has yet flown a height change that low on the one law. Stage 4
  (ground) is named as where this gets read — worth confirming that Stage 4's card will in fact test a height
  change starting near the floor, not only ground-avoidance climbs, since that is the case this number is
  tightest on.
- U84 (a climb at 250 km/h the collective cannot give is flown slower, speed held, for card 3) defers the user's
  own stated technique (nose up, let speed bleed, reaccelerate at altitude) past this amendment. Confirm this
  stays deferred rather than becoming a silent permanent answer once card 3 passes.

## Whole-plan check — 2026-12-05 (amendment 6)

**Verdict:** ALIGNED. Triggered by AGENTS.md's "before each flight card" rule: amendment 6's own header names
card 3 next, and two amendments (5, 6) have landed since the last whole-plan check.

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 6's own:**
U62–U85 as listed above, through amendment 5's D5-1–D5-6 and the main-loop's U80 wiring fix; and amendment 6's
D6-1 (no fixed collective floor), D6-2 (height clock waits on height), D6-3 (lift row's look-ahead), D6-4 (toy
loses lift to vertical speed), D6-5 (trace/replay additions).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 6, D6-1 (no fixed collective floor) | `routine_collective_min` / U71 ("today's law — leave it as it is") | yes for the one law's descent only — the one law no longer reads the constant at all; `flight_control.lua` and today's law are untouched, and this is not merely asserted: test (am) sets `routine_collective_min` to −0.2 in the shared profile and asserts the one law's step-by-step writes and today's law's pinned digest both do not move. The lower collective bound becomes the travel stop and the pace alone | none — scope is proven, not assumed, the same discipline applied after the amendment-5 `speed_accel_cap_mps2` scoping gap was caught |
| 6, D6-2 (height clock waits on height, not rate) | D4-1 (speed/heading wait on their own value); the "Stage 1 continuation" note that said D4-1 was built for height too | yes, and this is the real whole-plan catch of this pass (interaction 1 above) — height's *lead quantity* had stayed the rate through amendment 4 and 5 despite the note saying D4-1 covered it; amendment 6 finds and fixes this itself, closing a latent "clock stuck for good" fault that card 2 came within 0.24 m/s of hitting | none to raise — self-found and self-fixed within the same pass, before this check |
| 6, D6-3 (lift row's look-ahead) | `a_lo` (floor), the rotor RPM line, the collective-stop sharing, U80's `speed_accel_cap_mps2` | no — checked against each formula directly (interaction 2 above); D6-3 adds an anticipation term on top of the wanted acceleration the floor and sharing already bound, through the unchanged solve; it does not read or alter the speed axis's own cap | none |
| 6, D6-1 and D6-2 and D6-3 together | the sortie-12 lurch (collective pinned at the bottom stop for seconds, sink past 10 m/s) | yes, and this is the pair the retro warned about ("two amendments each sound alone... together flew an unlimited need") — checked directly (interaction 3 above) and found to be the opposite shape: the fixed position floor is retired only because real, bounded limits (the goal's 8 m/s cap, the collective's pace, D6-2's wait, D6-3's anticipation) now do the job it stood in for, each named with its own source. No mechanism here was uncapped by a later amendment — D6-1 removes a cap, but what replaces it is itself capped at every one of its own layers | none |
| 6, no rotor overspeed guard | 1.12's earlier withdrawal of the 101 % high-side rotor line, on the same stated ground | no — same user-given reason repeated (*"DCS does not simulate rotor overpeed adverce effects"*), consistent with the earlier withdrawal rather than a new, separate relaxation | none |

### Checking "ground avoidance", "control left" and the floor against their own names (again, after amendment 6)

- **`a_need` (ground avoidance).** Unchanged by amendment 6 in form; verified directly in code (not just the
  plan's text) that it is computed independently of D6-2's new `wait.h` and is never scaled by it (see OL14
  above) — it still takes real terrain/height state in, capped and rate-limited, never a routine goal's input.
- **`a_lo` (floor).** Unchanged in form. D6-1 removes the old *control-position* floor (`routine_collective_min`)
  entirely from the one law, which is a different thing from `a_lo` (the acceleration-domain floor built in
  amendment 4) — the two were never the same mechanism, and the plan does not conflate them.
- **`left_i` (control left).** Unchanged by amendment 6.
- **D6-2's `wait_h` (the new mechanism this pass adds).** Takes only the routine height plan's own gap against
  the aircraft as input (`gap_h`, `x_ref_h`, `h`) — never `a_need`, never a protective quantity. Bounded to
  `[0, 1]`. This is the same shape `left_i` and `lift_wait` already have, checked against the BL-16 retro's
  warning (a protective mechanism whose input includes a routine goal) by reading the formula rather than the
  name: `wait_h` is not protective at all, it only ever slows a *routine* plan, and it cannot be read by anything
  upstream of the routine acceleration term (verified above).

### Sane values, always

Checked against root `CLAUDE.md`. D6-1 removes a bound but does not leave the descent unbounded: the goal's own
8 m/s cap, the collective's pace, D6-2's wait and D6-3's anticipation each name their own source (the user's "8
m/s in general," the user's "5 s stop to stop," a bench measurement, a bench measurement) and the bench shows the
combination never reaches the lurch's shape. D6-3's look-ahead is clamped at ×1.5 of the wanted acceleration,
which itself keeps its existing −0.3 g/+1.0 g bounds. The declined rotor-overspeed guard is not a "sane values"
gap: the user's own stated reason is that DCS does not simulate the adverse effect, so there is no real aircraft
limit being left unguarded — consistent with "a need must be real before it is acted on." The rank order (aircraft
limit, then protective, then routine) is preserved and, for this amendment, verified directly in the code rather
than only in the plan's prose (OL14, interaction 2 above).

### Questions for the user

- Carried from the per-amendment check: confirm Stage 4's card will fly a height change starting near the 50 m
  floor, where `lead_height_m`'s fixed 5 m is tightest against the ±10 % tolerance.
- Carried from the per-amendment check: confirm U84's "slower climb at the held speed" is a card-3 answer only,
  not a standing substitute for the user's own nose-up/speed-bleed technique.

## Plan check, amendment 7 (2026-12-06)

**Verdict:** ALIGNED.

Checked amendment 7 (section 1.17 (1)–(5), U86) against `docs/acceptance/2026-12-06-bl-b154-card4-flight.md` and
`docs/acceptance/2026-12-06-bl-b154-card3-flight.md` (the user's words and the readings are the specification) and
the goal check's OL1–OL22. Amendment 7 continues the same diagnosis-and-fix habit as 2b/3/4/5/6 — card 4's own
"Verdict" names both faults this amendment exists to fix ("heading at 150 km/h… not met"; "the 150→250 km/h
speed-up's nose reverses three times… not met, U79") and 1.17 (1)/(2) traces each to its cause by measurement
before building anything. Most rows below confirm the plan's own account against the trace and bench rather than
finding something new.

| expectation | stage | status |
|---|---|---|
| OL1 (never violent, no special rule catches it) | D7-1 (`beta_max_deg` 15°→20°) | met — this is a bound on an *input* (sideslip), not a new behavioural branch, and the plan's own number (20°) was sized against card 4's own worst measured case (16.2°, a 30° turn sagging through 134 km/h), not a round figure. The 20° bound still exists, so an upset's sideslip cannot drive the steered-heading formula unboundedly — the plan states this itself ("the value is a slow copy of a bounded input, so it cannot leave ±20°") |
| OL3 (fast movement gets a fast correction) | D7-2 (`accel_age_s`, bounded to the largest asked nose rate × its own age, 0.9°) | met — the shift is capped so an upset's pitch rate cannot move the wanted nose by more than 0.9°; test (as) asserts this directly. A genuine fast correction is not slowed by this change — only the nose's *dating* of an already-measured acceleration is corrected |
| OL3 / OL7 (every change is an S; U79's "nose turns by more than 2° at most once") | D7-2, D7-3 | met, measured — card 4's own fault ("the 150→250 km/h speed-up's nose reverses three times") is exactly what the bench isolates and fixes: the toy's 1.44° nod (two reversals' worth) falls to 0.24° with both D7-2 and D7-3, and the counterfactual (both at 0) reproduces the card's fault at over 1.2° in the same test (ar). Nothing is made slower: the bench shows 2.7 s sooner inside 1 km/h on every other speed-up read |
| OL10 (at rest: on the commanded heading) / U77 (on heading means the nose) | D7-1 | met, with a named transient — card 4's fault ("nose settles about 4 deg short of the goal heading") was a *sustained* offset (the ±3° bound never let it close); D7-1 removes the extra bound so the learnt value can reach the true rest value, and bench (`rest_sideslip.lua`) shows it converges to within 1° of the goal in 16.9–24.6 s rather than staying off forever. The transient itself (15–20 s after a speed change before the nose is on the heading) is **U86, open** — see below |
| OL12 (held values; a sustained offset fails) | D7-1 | met — this closes exactly the sustained-offset shape OL12 forbids: before, the nose stood 4° off the heading at every 150 km/h hold indefinitely; after, it is a transient that clears within the measured/benched window, not a standing error |
| OL13 (limits are numbers he stays inside, not behaviours that switch on) | D7-1 (`beta_max_deg` 20°), D7-3 (`speed_trail_s`), D7-2 (`accel_age_s`) | met — all three are numbers on the existing tuning list with a stated source and range (measured, 1/k_att, bench-fitted), none is a new switching branch, and D7-2/D7-3 both write 0 as "the law as built" so they are pure extensions of the existing formulas, not new cases |
| OL19 (predictable, no learning) | D7-1's `beta_rest` (unchanged mechanism, only its bound relaxed) | met, narrowed, carried from the amendment-4/5 reading — `beta_rest` is still a resting-trim state, reset at every take, gated by the unchanged D5-3 "at rest" condition; D7-1 changes only the ceiling it may reach, not the gate or the reset. OL19's "no learning" reading (finding 6: a loop that adjusts to the present flight is not memory) applies unchanged |
| OL21 (ordinary flight no worse) | deferred → 1.17 (5), card 5's go | deferred correctly — (5) is a complete, numbered go list naming its own criteria for exactly the content this amendment touches (turns at 150 km/h, the early nod at most 1°) and explicitly keeps 1.15 (6)'s criteria for what amendment 7 does not touch |

### The three things this check was asked to trace

1. **D7-1 (rest-sideslip bound removed, `beta_max_deg` 15°→20°) against D4-2's steered heading, D5-3's learning
   gate, D5-1's turn pedal, and U77.** No conflict. D4-2's formula (`psi_s = psi + beta − beta_rest`) is untouched;
   D7-1 only widens the input clamp on `beta` and removes the second clamp on `beta_rest`, so `psi_s` is computed
   exactly as before, from a wider-but-still-bounded sideslip. D5-3's gate (nose rate < 0.3 °/s, ball within 0.01 of
   centre) is unchanged — 1.17 (1) itself measures that the gate, not the bound, was already open through every
   150 km/h hold ("only the bound binds"), so removing the bound lets the gate's own output through rather than
   changing when the gate opens. D5-1 (turn pedal, feed-forward) is a mid-turn mechanism and is not read by
   `beta_rest`, which only updates at rest. U77 ("on heading means the nose") is the expectation D7-1 exists to
   serve, and is served more completely than before (OL10 row above) — the steered heading (the air-relative
   quantity U77's crosswind caveat is about) was already on the goal throughout; what was wrong was the nose's own
   convergence, which D7-1 fixes.
2. **D7-2/D7-3 (acceleration dated to its own moment; speed correction reads the plan trailed by `speed_trail_s`)
   against D4-1's speed clock, U80's own-speed cap, D5-6's ungated sharing, D6's height row, and the 6 °/s nose
   bound.** No conflict, each checked against its formula. D4-1 (the speed reference waits on its own value, not
   the aircraft's rate, `wait_factor`) is untouched by D7-3: `a_plan` is still `ref_spd.v × wait_spd` exactly as
   built; D7-3 only changes what the *measured* side of the error is compared against (the plan trailed by 1.0 s),
   not how the plan itself advances. U80's `speed_accel_cap_mps2` (the own-speed cap at 0.8 m/s²) is read by D7-3's
   `a_plan` term unchanged — the plan's own acceleration is still asked in full, and 1.17 (3) explicitly says so
   ("it is not lazy, because the plan's own acceleration is still asked in full"). D5-6 (ungated sharing at the
   stop) stays unbuilt, and 1.17 (2) measures it is not the cause ("share 0.000… D5-6 stays unbuilt") — D7-2/D7-3
   do not touch it. D6's height row shares the same "expected lag, do not overcorrect" shape and 1.17 (3) states
   it explicitly ("The height row has the same shape… It met its go on cards 3 and 4 and is not changed") — the
   two rows are analogous by design, not coupled. The 6 °/s nose-rate bound bounds D7-2's shift (`accel_age_s ×
   nose_rate_max`), so a pitch-rate reading cannot move the wanted nose past what the aircraft's own rate limit
   would allow in that time; test (as) asserts the 0.9° ceiling directly.
3. **U86 (open): is the 15–20 s re-learning transient after a low-speed change acceptable for now?** Correctly
   left open rather than silently built as a permanent answer — 1.17's "Decisions Requiring User Input" lists it
   as open, not folded into "already decided," and the recommendation (accept for now, add a per-speed table only
   if card 5 reads the nose more than 2° off the heading for longer than 20 s) is stated with its own reasons and
   its own falsifying condition on the next card, the same shape U81–U85 were answered in. This is consistent with
   the user's standing direction against fixed per-speed tables ("a fixed limit like this will sometimes be
   appropriate and sometimes cause unwanted behaviour") being read as a reason to try the simpler mechanism first,
   not as a reason to avoid asking.

### Findings

None blocking.

### Questions for the user

- **U86** itself (plan's own wording, repeated here since it is the one open item this amendment carries): after a
  speed change at low speed, is the nose taking about 15–20 s to settle onto the heading acceptable for now, or
  should a per-aircraft sideslip-at-rest table be built ahead of card 5 rather than waiting to see whether the
  card reads it worse than 2° off for more than 20 s?
- Carried, unanswered: Stage 4's card flying a height change near the 50 m floor; U84's "slower climb" staying a
  card-3-only answer.

## Whole-plan check — 2026-12-06 (amendment 7)

**Verdict:** ALIGNED. Triggered both by AGENTS.md's "before each flight card" rule (1.17 (5) names card 5 next)
and by the stated two-or-more-amendments trigger: amendments 6 and 7 have landed since the last whole-plan check
(2026-12-05, amendment 6).

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 7's own:**
U62–U86 as listed above, through amendment 6's D6-1–D6-5; and amendment 7's D7-1 (rest-sideslip bound removed,
`beta_max_deg` 15°→20°), D7-2 (wanted nose dated to the acceleration's own moment, `accel_age_s`), D7-3 (speed
correction reads the plan trailed by `speed_trail_s`), D7-4 (trace/in-flight-list additions).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 7, D7-1 (`beta_max_deg` 15°→20°, `beta_rest_max_deg` removed) | D4-2's `psi_s` formula; D5-3's "at rest" gate (nose rate < 0.3 °/s, ball within 0.01 of centre); U77 | no to the gate or the formula, yes to what the bound alone used to suppress — checked against the formula (interaction 1 above): `psi_s` is unchanged, the gate is unchanged, and 1.17 (1)'s own measurement shows the gate was already open through every 150 km/h hold, so removing the second clamp lets an already-gated, already-bounded value through rather than opening a new path. The 20° ceiling is itself sized from card 4's own worst measured sideslip (16.2°), not left unbounded | none — this is the inverse of the BL-16 shape (a cap removed that turns out to feed an uncapped protective branch): `beta`/`beta_rest` feed only the steered-heading formula, never a protective or ground-avoidance line, and the new ceiling (20°) is still a real, named bound, not "needed means needed" |
| 7, D7-2 (`accel_age_s`) and D7-3 (`speed_trail_s`) | U80's forward-speed cap (0.8 m/s²); D6's height-row "expected lag" shape; the 6 °/s nose-rate bound; D5-6 (unbuilt) | no — each checked against its own formula (interaction 2 above). `a_plan` (U80's cap) is read unchanged by D7-3; the height row is explicitly stated as sharing the same shape and is explicitly not touched; D7-2's shift is bounded by the existing 6 °/s nose-rate limit so it cannot itself become an unbounded demand | none — both new terms are zero at the goal and in a hold (1.17 (3)), so they cannot become a standing offset, and both default to the pre-amendment-7 behaviour at their 0 setting (tested directly, (as)) |
| 7, D7-1 together with U86 (open) | OL10/OL12 (on the heading at rest; a sustained offset fails) | yes, in the direction the goal check wants — the sustained 4° offset OL12 forbids is replaced by a bounded, falsifiable transient (15–20 s), with its own card-5 test (U86's "add the table only if card 5 reads the nose more than 2° off... for longer than 20 s") rather than a silent acceptance | none — carried as the single open question above, not a Finding, because the plan names its own falsifying condition on the very next card rather than treating "accept for now" as closed |

### Checking "ground avoidance", "control left" and the floor against their own names (again, after amendment 7)

- **`a_need` (ground avoidance).** Untouched by amendment 7; nothing in D7-1/D7-2/D7-3 reads or writes it.
- **`a_lo` (floor).** Untouched; amendment 7 is entirely on the heading/pitch and forward-speed axes.
- **`left_i` (control left).** Untouched.
- **`beta`/`beta_rest` (the new/changed mechanism this pass touches).** Takes only the measured sideslip as input,
  gated by D5-3's unchanged "at rest" condition; it feeds only `psi_s` (an internal steering quantity for the
  heading-rate formula, per the amendment-4 whole-plan check) and never a protective or ground-avoidance line.
  Widening its bound (15°→20°) therefore cannot make a protective demand larger — the BL-16 retro's warning shape
  (a protective mechanism whose input includes a routine goal, made worse by an uncapped branch) does not apply
  here: this is a routine mechanism's own input bound, raised because the old one was too tight for what the
  mechanism is allowed to measure, not a protective cap being removed.

### Sane values, always

Checked against root `CLAUDE.md`. D7-1's relaxed bound (15°→20°) is itself sized from a measurement (card 4's
16.2°), not left open-ended, and it bounds an input to a routine steering formula, not a control output or a
protective demand — so it does not touch the rank order (aircraft limits, then protective need, then routine).
D7-2's shift is explicitly bounded to what the aircraft's own 6 °/s nose-rate limit allows in `accel_age_s`
seconds (0.9°), named as such in the plan ("so an upset's pitch rate cannot move the wanted nose by more"). D7-3's
term is bounded (at most 2 s × 1.4 m/s² = 2.8 m/s) and is zero at rest and at the goal, so it cannot become a
standing bias. No new mechanism in this amendment is uncapped, and none reads a protective quantity.

### Questions for the user

- Carried from the per-amendment check: **U86** — accept the 15–20 s re-learning transient for now, or build the
  per-speed table ahead of card 5?
- Carried, unanswered: Stage 4's card flying a height change near the 50 m floor; U84's "slower climb" staying a
  card-3-only answer.

## Plan check, amendment 8 (2026-12-06)

**Verdict:** ALIGNED.

Checked amendment 8 (section 1.18 (1)–(7), D8-1 to D8-4, U87) against `docs/acceptance/2026-12-06-bl-b154-card5-flight.md`
and `docs/acceptance/2026-12-06-bl-b154-card6-flight.md` (the user's words and readings are the specification) and
the goal check's OL1–OL22. No law code is changed by this pass (design only; confirmed — `beta_fn`/`beta_trim` do
not exist yet in `flight_law_one.lua`, only `beta_rest_ball` from amendment 5). U86 was answered 2026-12-06
(*"accepting the 15–20 s for now. Don't build the table"*) before this amendment, and amendment 8 is not a reopening
of it: card 5/6 triggered U86's own falsifying condition (nose more than 2° off for longer than 20 s, both after
slowing to 150 km/h and after a turn ending in a speed-up), but the fix built is the function the user separately
and generally directed (*"Yes, I agree to functions... Highly recommended"*; *"That too is really a function of
speed, not a table"*), not the per-speed table U86's own recommendation named as the alternative. Both of the
user's directions are satisfied by the same mechanism, which is why this reads as resolving U86's symptom rather
than overriding its answer.

| expectation | stage | status |
|---|---|---|
| D8-1 against U86 ("Don't build the table") | D8-1 (`beta_fn = a/V² + b`, fitted on 68 holds, 0.21° rms / 0.60° max residual) | met — a function, not a table, exactly the form the user asked for twice in the same session; the plan's own comparison of forms (a/V, a/V³, a/V⁴, a straight line) shows the chosen V² form is within 0.02° of the best fit, so the shape was picked by measurement, not convenience |
| D8-1 against U77 (on heading means the nose; crosswind may differ) | 1.18 (5), Risks | met, narrowed — the function reads indicated airspeed and gives a sideslip against the air; if the export is against the air (suggested, not shown, by a 0°–3° match to ground track in calm air) nothing changes at all in a crosswind. If it turns out to be against the ground the plan states the consequence plainly (a speed change in a crosswind brings part of the creep back) and names where this is settled: "Cards stay in calm air until Stage 0's wind leg is flown" — a real, already-tracked item (1.13; Stage 0 table, item (e), "not flown: the wind leg. It blocks nothing"), not a dangling reference. **Deferred correctly** to Stage 0 (e) |
| D8-2 (`beta_rest = beta_fn + beta_trim`) against D5-3's gate | D8-2 | met — the gate (nose under 0.3°/s, ball within `beta_rest_ball` of centre, bank under 5°, plan at rest) is stated unchanged and reused verbatim; 1.18 (2) explicitly re-measured that the gate, not a bound, was already open through every hold, same habit as amendment 7's check on D7-1 |
| D8-2 against D7-1 (no fixed limit on the learnt part) | D8-2 | met — the trim inherits D7-1's "no bound of its own" by name, and the plan derives its actual bound from the formula rather than asserting it: input `beta` clamped to ±20° (`beta_max_deg`, unchanged from amendment 7), `beta_fn` bounded to −1.80°..+7.08° inside the 150–320 km/h window, so `beta_trim = beta − beta_fn` cannot exceed ±(20 + 7.08) ≈ ±27.1°, exactly the figure the plan states |
| D8-3 (take with ball out) against U77 | 1.18 (3); open as **U87** | met for recommendation (a), open for the decision — the plan is explicit that D8-3 "is what the plan builds unless the user answers otherwise," and recommendation (a) is argued on U77 directly ("the goal stays the heading the nose had"). This is the right shape: a recommendation stated and argued, not silently built as settled |
| OL10 / OL12 (on heading at rest; sustained offset fails) | D8-1, D8-2 | met, improved over amendment 7 — the replay table in 1.18 (4) shows the amendment-7 transient (card 6: 8.1°–8.6° for 28–31 s; card 5: 6.1°–6.9° for 28–33 s) falling to 1.0°–1.9° for 0–18 s under the rule, and the bench shows some cases (150→250, 90° turns) never leaving 1° at all. No new sustained offset is introduced |
| OL13 (limits are numbers, not switching behaviours) | D8-1's 150–320 km/h window, D8-2's gate | met — the speed window is a plain clamp with a stated held-last-value behaviour outside it (no new case/branch), and the "missing or non-finite speed" handling is checked with `math.isfinite()`, matching the existing `lift_per_vs` pattern rather than inventing a new one |
| OL19 (predictable, no learning) | D8-2 (trim) | met, narrowed, carried from the amendment-7 reading — the trim is still a resting-adjustment loop gated by the unchanged "at rest" condition (finding 6 of the goal check: adjusting to the present flight is not memory); what moved is only how much of `beta_rest` the loop has to cover (7° down to ±0.6° on the flown holds), which makes the loop's job smaller, not different in kind |
| OL20 (rough values are enough) | D8-1 (`a`, `b` fitted on one aircraft, one weight) | met, with a disclosed limit, not a silent one — Risks states plainly that a different weight/stores changes `a` and the trim "cannot follow a wrong curve during a speed change" (bench: 2.3° residual, gone ~10 s after arrival at a 1.3× mismatch), and names the card's own tell (a trim standing beyond ±1° at one speed says the fit needs another point) |
| OL21 (ordinary flight no worse) | deferred → 1.18 (7), card 7's go | deferred correctly — (7) names its own next card (card 6's two turns-with-speed-up repeated, a 250→150 slow-down with heading held, a hand-flown take at 150 km/h, a 90° left turn) and that card's own criteria carry forward 1.17 (5)'s unchanged go for what amendment 8 does not touch |
| OL22 (the stack is gone at the end) | not touched by this amendment | not applicable — amendment 8 only changes how `beta_rest` is computed inside the one law; it adds no parallel rule and removes none |

### What this check was asked to trace

1. **D8-1 against U86 and U77.** Covered in the table above. One more check worth stating: the function's own
   stated form (tail-rotor side thrust over dynamic pressure, less the fin's share) is not asserted as physics —
   the plan calls it "inferred" and backs the choice with the comparison-of-forms table, so the V² shape is a
   measured pick, not an assumed one dressed as a derivation.
2. **D8-2 against D5-3's gate and D7-1.** Covered above. Also checked: D8-2's "not learning while the plan moves
   was replayed and is worse" line (59 s vs 73 s over 1° on card 5) is a real counterfactual run on the flown
   traces, not an assertion — the plan states the replayed numbers for the rejected alternative, the same habit as
   amendment 7's rejected alternatives (gentler plan start, read-ahead).
3. **D8-3's take behaviour and U87.** The three options (a/b/c) are argued against the same measurements (six level
   takes, up to 12.1° of sideslip at the take, every one resting within 0.6° of the function after relearning), and
   the recommendation names its own cost plainly (up to ~15° of bank for a few seconds right after a take with the
   ball far out) rather than only its benefit. Option (c), "as today," is offered as a one-line change back if the
   visible bank reads as "something jumps at the take" — this is the same shape as U86's own falsifying condition,
   a named way the recommendation could be wrong, checked by the next card rather than assumed right.
4. **The collective-coupling finding (not designed on).** Properly disclosed, not silently dropped: 1.18 (2) states
   the measurement (≈1.8° per 1.0 collective at 200 km/h, sign not understood), 1.18's "read, not designed on" line
   and the Risks entry both name it, and both state the trigger for acting on it ("a second term if card 7 shows it
   matters"). This is the same shape as amendment 8's own habit elsewhere of naming a falsifying condition rather
   than building ahead of the evidence.

### Findings

None blocking.

### Questions for the user

- **U87** (plan's own wording): when he takes the aircraft with the ball out, should he fly a small heading change
  straight away to put the nose back on the heading it had (recommended, (a)), keep the flight path with no bank
  ((b)), or stay as today, a slow creep back over 30–65 s ((c), which you called card 5's instance of acceptable)?
- Carried, unanswered: Stage 4's card flying a height change near the 50 m floor; U84's "slower climb" staying a
  card-3-only answer; U86's own per-speed-table alternative, now effectively superseded by the function rather than
  separately withdrawn — worth a one-line confirmation that the function is accepted in its place.

## Whole-plan check — 2026-12-06 (card 7 follows)

**Verdict:** ALIGNED. Triggered by the stated two-or-more-amendments-since-the-last-whole-plan-check rule
(amendments 7 and 8 have landed since the 2026-12-06 amendment-7 whole-plan check) and by AGENTS.md's "before each
flight card" rule (1.18 (7) names card 7 next).

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 8's own:**
U62–U87 as listed above (U87 open), through amendment 7's D7-1–D7-4; and amendment 8's D8-1 (`beta_fn`, the
sideslip-at-rest function of speed), D8-2 (`beta_trim`, the learning that trims what the function leaves), D8-3
(take behaviour, open as U87), D8-4 (trace/toy additions).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 8, D8-1/D8-2 (`beta_rest` = `beta_fn` + `beta_trim`, replacing "one learnt number") | D4-2's `psi_s` formula (`psi + beta − beta_rest`); D7-1's input clamp (`beta_max_deg` 20°, unchanged); D5-3's gate (unchanged) | no to the formula, the clamp or the gate — all three are read and reused exactly as before (checked against the formula, not the plan's framing: `psi_s` is computed from whatever `beta_rest` now is, and nothing downstream of it changed). What changed is only how `beta_rest` itself is assembled, and the plan states this as "Superseded," not as a silent reinterpretation | none — `beta_rest`'s derived bound (±27.1°, worked out above) is tighter than D7-1's own stated "cannot leave ±20°" framing only in the sense that it is now two summed bounded terms instead of one; neither term is uncapped |
| 8, D8-1 against U77 (crosswind) | the steered-heading formula's use of sideslip "against the air" | not yet — correctly left as an open, named unknown (Stage 0's wind leg), not assumed either way; the plan states the consequence of being wrong (creep returns, scaled by drift angle) rather than asserting the assumption holds | none — this is a disclosed unknown with a named resolution point, not a gap |
| 8, D8-3 (take behaviour) | U77 (on heading means the nose); the take's existing `beta_off`/`ref_hdg.x` mechanism (unchanged formula, new input) | yes, pending U87 — which of (a)/(b)/(c) ships changes how visibly the aircraft moves right after a take with the ball out (0 to ~15° of bank). This is squarely a routine-flying decision, not a protective one, and the plan does not build ahead of the answer where it would commit to a specific visible behaviour | none — correctly held open, with its own cost named per option, same as U86 was |

### Checking "ground avoidance", "control left" and the floor against their own names (again, after amendment 8)

- **`a_need` (ground avoidance).** Untouched. Grepped: amendment 8's full text (1.18) contains no reference to
  `a_need`.
- **`a_lo` (floor).** Untouched; same grep, no reference.
- **`left_i` (control left).** Untouched; same grep, no reference.
- **`beta`/`beta_rest`/`beta_fn`/`beta_trim` (the mechanism this pass touches).** Feed only `psi_s`, the internal
  heading-steering quantity (confirmed again, carried from the amendment-4/7 whole-plan checks) — never a
  protective or ground-avoidance line. Amendment 8 does not widen or remove any protective cap; it restructures a
  routine mechanism's own internal computation. The BL-16 retro's warning shape (a protective mechanism whose input
  quietly grows to include a routine goal, worsened by an uncapped branch) does not apply: nothing here is
  protective, and nothing here is uncapped — the new derived bound (±27.1°) is tighter in form than "no bound
  stated" would be, since it is now visibly the sum of two named bounded terms.

### Sane values, always

Checked against root `CLAUDE.md`. `beta_fn` is bounded by its own stated speed window (150–320 km/h) with a
held-last-value behaviour outside it and on a missing/non-finite speed (checked with `math.isfinite()`), so it
cannot itself produce an unbounded or NaN/inf value. `beta_trim` is a slow (5 s) copy of a bounded difference, with
its bound derived rather than asserted (±27.1°, worked out above) — matching the rule that "each bound names where
its number comes from" (here: a measurement, `beta_max_deg`, plus the function's own fitted range). Neither new
mechanism is a control output or a protective demand, so the rank order (aircraft limits, then protective need,
then routine) is untouched, consistent with every prior whole-plan check on this plan.

### Questions for the user

- Carried from the per-amendment check: **U87** — on a take with the ball out, fly a small heading change at once
  ((a), recommended), keep the flight path ((b)), or stay as today ((c))?
- Carried, unanswered: Stage 4's card flying a height change near the 50 m floor; U84's "slower climb" staying a
  card-3-only answer; a one-line confirmation that the function (D8-1/D8-2) is accepted in place of U86's own
  per-speed-table alternative.

## Plan check, amendment 9 (2026-12-07)

**Verdict:** CONCERNS.

Checked amendment 9 (1.19 (1)–(6), D9-1 to D9-7, Diagram 11, U88–U93) against `plan.md` at `dbe35d15`, the goal
check's OL1–OL22, and root `CLAUDE.md`'s "Sane values, always". Design only; no law code is changed by this pass.
U87 (carried open from the amendment-8 check) was answered 2026-12-06 before this amendment (*"U87 - A"*) and
Stage 4's card now flies the height-change-near-the-floor item the last two whole-plan checks carried as open
(card 8 row 2) — both close cleanly, so this check is free to focus on amendment 9's own content.

| expectation | stage | status |
|---|---|---|
| OL14 / U89 (floor's need looks ahead, protective, capped, rate-limited) | D9-5 | met — `need_ahead` is zero while already clear ("a need is real or it is zero"), capped at `protective_accel_cap_mps2` (5 m/s²), delivered at the collective's existing 0.4 /s and through the unchanged rotor/engine RPM lines (rank 1 untouched). "Routine and protective never share a formula" is stated once and checked: D9-2–D9-4 (routine) and D9-5 (protective) meet only at `max(a_u*, a_lo)` |
| OL13 (limits are numbers, not switching behaviours) / D9-3 (10 % rule on the line) | D9-3 | met — hold/follow is a plain two-state mode changing only a goal, never a control; the plan states the frame-change bumplessness today's helper needed is no longer needed, since both modes fly sea-level height |
| OL12 (held values, floor) / U89 | D9-4, D9-5 | met, disclosed — the Risk list names the two edges (47.5 m present floor, 45 m floor line ahead) as the user's own two numbers, not a planning gap |
| OL19 (predictable; "a need must be real") | D9-2, D9-5 | met — both are pure functions of present readings; nothing is stored beyond the existing law state, and the toy's non-finite handling (test (ax)) returns "missing," never a stand-in |
| U93 (ground he cannot out-climb: fly what he has, say nothing new) | not built, by design | met by absence — OL18 ("nothing new to hear") is respected; the Risk list names it and the card says where the pilot takes over |
| U92 (2 km look-ahead for the mountain legs) | D9-5's `ground_need_lag_s` path; card 8 row 10/11 | met |
| **U90 / U91, as answered (ground steeper than his climb: speed goal flown may come down as far as 140 km/h, never below it, the same rule for set height and floor; already under 140 is not slowed further)** | D9-6 | **contradicted** — the only place "140 km/h" appears in the whole file is the one-paragraph decision note (lines 823–830). D9-6's actual formula (1.19 (3)), the "New values"/existing-constants list, the bench table's own column headers ("capped 50"), Diagram 11 (both the flowchart edge label and "What you will notice"), the Risks list for this amendment, the Co-moving Fields row for `speed_goal_flown_mps`, test (bb)'s assertion ("speed never under 100 km/h"), and card 8's own go criteria (row 10: "down by 50 km/h at most"; row 11: "never under 100 km/h") all still state the superseded `speed_give_max_delta_kmh` (50) / `speed_give_floor_kmh` (100) figures as what is built and tested. The note that the build uses 140 is not the same document as the one the Implementer would read for the formula, the tests, or the card's pass/fail numbers |
| OL1 / "sane values, always" (a bound's number is named and current) | D9-6 | **concerns** — the 140 km/h bound is itself well-sourced (the user's own measured best-climb speed) and is a tighter, simpler rule than the two it replaces, but a bound that is right in one place and stale in six others is not yet a bound the Implementer can build from without re-deriving the user's answer themselves |

### Findings

1. **U90/U91's answer is not backpropagated into the design it changes.** Lens: world truth.
   - Assumption to check (per the retro this role carries in memory): an answered `U<n>` that changes a number
     reaches every place that number governs behaviour or is tested.
   - In the sim: card 8 is about to fly real 15–31 % mountain grades off Polis (rows 7, 8, 10, 11) specifically
     to exercise D9-6. If Stage 4 is built from 1.19 (3)'s literal formula, the speed-for-ground mechanism keeps
     its old two-part shape (delta-capped 50 km/h for the routine line, an absolute 100 km/h floor for the
     protective line) instead of the single 140 km/h floor the user asked for on both. Test (bb) and card 8 row
     11 would then both *pass* a speed reading between 100 and 140 km/h — exactly the band the user said must
     never be flown.
   - The pilot would see: on the mountain leg (row 11, hand on the controls), the aircraft slowing further than
     the user just said was ever acceptable, with the written test unable to catch it because it still checks
     against the old number.
   - Grounded in: the user's own words ("the 50 km/h and 100 km/h numbers are superseded"), present in the plan
     one paragraph above every place that still uses them.
   - Suggests: before Stage 4's build starts, rewrite D9-6 (1.19 (3)) as the single 140 km/h floor, and carry
     the number into the bench table headers, Diagram 11 (both the flowchart label and "What you will notice"),
     the Risks entry, test (bb), and card 8's rows 10 and 11. This is a mechanical pass, not a design change —
     the design decision is already made and is exactly what the note at lines 827–830 says to build.

### Questions for the user

None — U90/U91 are already answered; the finding above is a plan-document gap, not an open decision. Fix it and
proceed.

## Whole-plan check — 2026-12-07 (card 8 follows)

**Verdict:** CONCERNS, carried from the per-amendment check above. Triggered by the stated
two-or-more-amendments-since-the-last-whole-plan-check rule (amendments 8 and 9 have landed since the
2026-12-06 amendment-8 whole-plan check) and by AGENTS.md's "before each flight card" rule (1.19 (6) names
card 8 next, and it is this plan's first card over real, varied terrain rather than the sea or flat ground).

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 9's own:**
U62–U87 (all closed) through amendment 8's D8-1–D8-4; and amendment 9's D9-1 (ahead = along the track, using
the law's own sideslip), D9-2 (the ground line), D9-3 (10 % rule on the line), D9-4 (height plan flies
sea-level height toward the line), D9-5 (floor's need looks ahead), D9-6 (the speed the ground allows,
**U90/U91 changed**), D9-7 (a plan whose rate points away from its goal does not wait).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 9, D9-5 (floor's need looks ahead) | the existing floor need (`M.floor_need`, `a_lo = M.floor_bound(...)`); `protective_accel_cap_mps2`; the collective's rank-1 rate limit and rotor/engine RPM lines | no — checked against the formula, not the plan's framing: `need_ahead` enters exactly where today's floor need enters (`max(a_u*, a_lo)`), is capped the same way, and is paced and RPM-bound the same way. What changed is only *when* a real need is computed (ahead of the point, not only at it) | none — this is the plan's own stated "routine and protective never share a formula" line, checked directly: D9-5 reads the grid and his real height only, never a goal or the plan |
| 9, D9-2–D9-4 (the ground line; the height plan flies sea-level height) | the height S-curve (1.2/1.3); D6-2's clock; D6-3's lift look-ahead; the existing frame re-expression (used until now only by barometric goals) | no to the generator or the clocks (D9-4 states this is "the existing row... not changed"); yes to which frame the plan closes on (sea-level, not AGL, whenever a ground line exists) — a real but disclosed change, with its own Risk entry and test (bd) | none — the commanded frame (`height_goal_frame`, `height_meas`) is kept separate from the plan's working frame by name, so the held-height slack and `in_band_altitude` read what the pilot asked for either way |
| 9, D9-6 (the speed the ground allows) **as answered (U90/U91)** | U80's forward-speed cap (0.8 m/s², still read unchanged); U66 (speed under 100 km/h flown as 100 silently — 140 km/h sits above it, no overlap); the 2026-11-28 "typically not exceed 50 km/h" figure (explicitly superseded by this same amendment) | yes, and only partly carried into the document — the mechanism itself (a bound on the speed goal, at the existing 0.8 m/s², "a goal is not terrain") is unchanged in kind, but the number governing it changed from two figures (50/100) to one (140), and six places that state the old figures were not updated (Finding 1 above) | **the backpropagation gap is itself the whole-plan-check finding**: an amendment that changes a number mid-document, the same day, is exactly the shape the retro's `grep -l 'deferred'` check was built to catch, except here the gap has no `deferred` tag to find — it is a plain stale repetition, caught only by reading the design math, the Risks, the tests and the card rows against the decision note rather than trusting any one of them |
| 9, D9-7 (a plan whose rate points away from its goal does not wait) | D6-2's clock (unchanged in every other case); OL12 ("a sustained offset fails") | yes, in the direction the goal check wants, and self-disclosed: "the same shape as 1.16's finding, one level further" — the only new case is a plan stopped while the floor's need holds the aircraft above a rising goal, which test (bc) pins against every existing height case so it cannot move a result that already passed (*addendum 2026-12-07: three cases did move, each one a plan whose rate points away from its goal, D9-7's own target; recorded as strict xfails with numbers in `implementation-stage1.md`, all still pass their own tests (am), (y)*) | none |

### Checking "ground avoidance", "control left" and the floor against their own names (again, after amendment 9)

- **`a_need` / `a_lo` (ground avoidance, floor).** Now fed by `need_ahead` as well as the present-sink need, but
  the input is still only real terrain and real height — never a routine goal, never the plan's own rate. Capped
  at `protective_accel_cap_mps2` and rate-limited by the collective's existing lines. This is the opposite of
  the BL-16 shape (an uncapped branch fed by a routine quantity): the branch stays capped and its input stays
  real ground.
- **`left_i` (control left).** Untouched by amendment 9; grepped, no reference in 1.19.
- **The ground line / speed-the-ground-allows (the new routine mechanism).** Reads only the track and his real
  height/speed; changes only a goal (height) or a bound on a goal (speed), never a control output directly. The
  routine/protective separation is stated once in the plan and holds on inspection (D9-5's note above).

### Sane values, always

Checked against root `CLAUDE.md`. Every new quantity is capped and sourced: `need_ahead` at
`protective_accel_cap_mps2`, `ground_rise_share`/`ground_rate_ahead_s`/`ground_need_lag_s` as first cuts with
stated ranges and off-values, and D9-6's bound is a real, named number (140 km/h, the user's own measured
best-climb speed) — the rank order (aircraft limits, then protective need, then routine) is preserved throughout
D9-1–D9-7. The one place this check does not pass cleanly is the "named" half of "each bound names where its
number comes from": D9-6's number is named correctly in one paragraph of the plan and left as two different,
superseded numbers everywhere else the plan states what will be built or tested. A bound that is sourced but
inconsistently stated is not yet a bound the Implementer can build from reliably.

### Questions for the user

None — this is a plan-document fix, not a decision. Carried, unanswered from before: U84's "slower climb" staying
a card-3-only answer rather than a standing substitute for the user's own speed-bleed technique.

## Plan check, amendment 10 (2026-12-07)

**Verdict:** CONCERNS.

Checked amendment 10 (1.20 (1)–(7), D10-0 to D10-7, Diagram 12, U94–U97) against `plan.md` at
`3c57486b23ac53b7943ac589e1312ea5b3a45110`, the goal check's OL1–OL22, `docs/acceptance/2026-12-07-bl-b154-card8-flight.md`
(the user's words), and root `CLAUDE.md`'s "Sane values, always". Design only; no law code is changed by this
pass.

| expectation | stage | status |
|---|---|---|
| "approved" (D10-0/D10-1/D10-2: ground that needs it flies the performance end, a blend) | 1.20 (3) D10-0, D10-1, D10-2 | met — no flag, no mode; `w_g` and the speed-allowed gap are read from real ground only, flat ground gives the routine ends (test (bh): "a goal is not terrain"), the bench (5) shows 48 m lowest and 7 s floor-bound against "in the ground" as built |
| "nose swang left/right... needs fixing. A few degrees is ok" (U96(a)) | D10-4, D10-5, D10-6, D10-7 | met — card 9 row 2's go is literally "never more than 3° from its heading and never moving more than 4° in 10 s", matching the user's own words; the bench (`yaw_collective.py`) shows the two measured causes (pedal ratio, ball-vs-sideslip) each contributing, and D10-4+D10-5 together cut the fitted swing from 5–5.6° to 0.8–1.8° |
| "avoiding terrain that is not within Petroviches capabilities remains Player's responsibility. We do need that fix you proposed" (U93 stands; D10-1/D10-2 built) | D10-1, D10-2; U93 unchanged | met — U93 is carried forward untouched ("(4) What is not changed"), card 9 row 7 still hands ground past 100 km/h-at-full-collective to the pilot |
| "one idea: ... terrain avoidance would fly performance" (U97) | D10-0; (7) | met — D10-0 is built as the general shape (named routine/performance ends per value) with no flag; (7) states explicitly how a later flight-modes item would reuse the same two ends, and U97's answer ("yes... when safe, come back to the earlier style") is traced to D10-2's own "How slowing lends height, and how it returns" paragraph, which returns the speed goal to the routine pace by itself as the ground need falls — no separate "return" rule is needed, consistent with the blend's own shape |
| **U94 ("map for a moment, mostly in cockpit... the freeze is not the map... what should he do")** | D10-6; Risks; Decisions | **contradicted** — the Decisions section's own reading of U94 says the cause is "investigated before D10-6 is built (investigator pass, Risks)" and that D10-6's actual question (fly-on-bounded vs hand-back) "is not answered by this; it waits on the cause." But section 7's build order for this amendment lists "D10-6 and D10-7 (stale readings, the trim's gate)" as the **first** sub-step to build, before D10-1 to D10-3, and the Co-moving Fields table (Amendment 10) already specifies D10-6's full mechanics (stale detection, the 0.2 /s / 0.8 collective cap) as settled, ready-to-build fields — with no gate on the investigator pass named in either place. Risks softens this further to "recommended… before D10-6's collective part is built", not required. Three documents disagree on whether D10-6 may be built now |
| **U95 ("whatever climb the aircraft can deliver... other values ok as first values")** | D10-1; Diagram 12; values table; Risks | **contradicted** — the Decisions section's reading reframes `perf_climb_rate_mps` 12.0 as "a sane-values ceiling above what the Mi-24P can climb, named as such, not a performance limit", i.e. it should never bind. But (a) the same pass's own measured data has the aircraft already climbing 12.4 m/s (card 8b, exceeding 12); (b) Diagram 12, the values table, test (bf)/(bg)'s assertions, and the pre-answer Decisions-as-asked wording (6068) all still state 12 m/s as *the* performance end with no "ceiling, not a limit" qualification; (c) Risks (5729–5730) is the pre-answer sentence verbatim ("U95 asks for the user's feel"), never updated after the answer landed |
| U96(a) (nose holds heading; ball off-centre in climb/descent) | D10-5, D10-7 | met — D10-7's gate (level flight only, collective at rest) is exactly "(a)"; card 9 row 2 prints the ball's offset for the user to see, not judges it |

### Findings

1. **D10-6 is scheduled to build before the cause it depends on is known.** Lens: world truth / grounded in.
   - Assumption to check: an `U<n>` answer that explicitly defers a design choice ("it waits on the cause")
     is not then scheduled as the first thing built.
   - In the sim: D10-6 replaces a first-rank limit (rotor RPM) with a flat positional cap (0.8, half pace)
     whenever the cockpit read is stale — precisely because nobody yet knows whether the stale windows are
     caused by something that also makes other readings unreliable in ways D10-6 does not anticipate.
   - The pilot would see: if card 9 row 0 (the probe that is supposed to test U94's "why") is flown with
     D10-6 already built and live, the diagnostic row and the live mechanism are no longer independent — a
     wrong guess about the cause ships as working flight law before it is checked, not after.
   - Grounded in: the Decisions section's own words ("D10-6's question... is not answered by this; it waits
     on the cause") against section 7's build order ("The build takes 1.20 (3)... D10-6 and D10-7... [first]")
     and the Co-moving Fields table, which treats D10-6 as fully specified with no investigator gate.
   - Suggests: either move D10-6 to the end of this amendment's build order, explicitly gated on the
     investigator pass's result, or state plainly (if this is what is intended) that D10-6 is being built as
     the safe default *regardless* of cause, and update the Decisions section's "waits on the cause" sentence
     to say so instead of leaving two contradicting statements on file.

2. **U95's answer is not carried into the places that state and test the number it changes — the same shape as the 2026-12-07 amendment-9 finding on U90/U91.** Lens: sane values, always.
   - Assumption to check: a bound's number is "named" (CLAUDE.md) consistently, not correctly reframed once
     and left as a plain figure everywhere else.
   - In the sim: if card 9 row 3 (or a later flight) measures the Mi-24P delivering more than 12 m/s of
     sustained climb at some speed below 200 km/h — plausible for a helicopter, and explicitly unmeasured per
     this amendment's own Risks line ("the climb the aircraft gives below 200 km/h is not measured") —
     `perf_climb_rate_mps`'s literal clamp in D10-1's formula caps the plan's asked rate at 12 regardless,
     which is exactly the "fixed 12 m/s top" the user said not to have.
   - The pilot would see: on a slow, steep climb the aircraft visibly has collective and rotor RPM to spare
     (as D10-1 intends) but the height plan still will not ask for more than 12 m/s, because nothing in the
     build order or the tests distinguishes "ceiling that never binds" from "the number the generator uses."
   - Grounded in: the Decisions section's own words ("no fixed 12 m/s top... any number left in that place is
     a sane-values ceiling... not a performance limit") against Diagram 12's label ("performance 12 m/s"),
     the values table's "First value 12.0 m/s... the performance end", test (bf)/(bg)'s literal assertions
     ("never above `perf_climb_rate_mps`"), and the pre-answer Decisions-as-asked paragraph, none revised.
   - Suggests: before Stage 4 continues, either (a) write the reframing into D10-1's formula itself — e.g.
     bound by the collective/RPM lines alone, with 12 only as an unreachable sanity cap well above the
     aircraft's measured ceiling once card 9 row 3 measures it — or (b) if 12 is meant to be a real behavioural
     ceiling after all (not just "sanity"), say so plainly and drop the "whatever the aircraft can deliver"
     framing from the Decisions section so the document does not say two different things.

### Questions for the user

- D10-6 (what to do while the cockpit freezes): should it go ahead and build now as the safe default, or
  should it wait for the investigator pass on why the readings freeze, as the Decisions section's own
  wording says? (This is a scheduling question the main loop can likely resolve without you, but the plan's
  two sections disagree, so it is named here rather than assumed.)

## Whole-plan check — 2026-12-07 (card 9 follows)

**Verdict:** CONCERNS, carried from the per-amendment check above. Triggered by the stated
two-or-more-amendments-since-the-last-whole-plan-check rule (amendments 9 and 10 have both landed since the
2026-12-06 amendment-8 whole-plan check) and by AGENTS.md's "before each flight card" rule (1.20 (6) names
card 9 next, the first to fly the performance-end blend and the stale-reading mechanism together).

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 10's own:**
U62–U93 (closed) through amendment 9's D9-1–D9-7; amendment 10's D10-0 (blend, two named ends per value),
D10-1 (climb the ground needs, clamped 8–12 m/s), D10-2 (slowing pace, clamped 0.8–1.5 m/s²), D10-3 (a ground
deceleration is not taken away when lift is short — one new slack row), D10-4 (pedal-per-raise ratio, 0.45
flat), D10-5 (pedals close on sideslip off rest, in degrees), D10-6 (stale-cockpit handling), D10-7 (ball
teaches trim in level flight only).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 10, D10-1 (climb bound 8→12 m/s) | D9-4's height-plan generator; `protective_w_cap_mps` (12, existing, "the climb above which the floor asks nothing"); D6-2's clock (5 m slack) | narrowed, not changed in kind — the routine plan's own ceiling can now reach the same number the protective side already used as its own "satisfied" threshold, but the input (`w_g`) stays real ground only, never a goal (test (bh) pins this) | none, on the "a goal is not terrain" check — but see Finding 2 above: the ceiling itself may not mean what the Decisions section says it means |
| 10, D10-2/D10-3 (slowing pace up to 1.5 m/s²; a ground deceleration is not taken away) | 1.4's existing `a_need`-binds slack row ("height 0, the rest 1" — forward gives everything to height when the floor's need binds); D9-6 (speed the ground allows, 100 km/h floor, U90/U91) | yes, on purpose, and tested: D10-3 adds a row that holds forward slack at 0 (protected) in exactly the state the existing row would otherwise set it to 1 (given away) — collective at its line **and** the floor's need bound **and** ground wants to decelerate. This is the measured card 8b gap (1.19 (2) named it, D9-6 alone did not close it) | none — test (bi) is a dedicated counterfactual for this exact overlap ("on a flank with the collective at its line and the floor's need bound, the wanted deceleration after the sharing equals the one before it"), so the conflict is named and gated, not silent |
| 10, D10-4/D10-5/D10-7 (pedal ratio; sideslip-off-rest pedal term; ball gated to level flight) | amendment 5's `turn_ped` (the turn's own pedal term); amendment 8's `beta_fn`/`beta_trim` (the sideslip-at-rest function and its learnt trim) | yes — a second, larger pedal term (D10-5) now runs beside `turn_ped` with no bench evidence in a turn, and D10-7 narrows when the ball may update the same trim D10-5 reads | disclosed, not silent: Risks states the gap in its own words ("D10-5 changes the pedals in turns, and the bench has no turn… 3 to 4 times the ball's") and names the gate (test (bl), card 9 row 2b) and the first remedy (halve `k_slip_pedal` in flight) before the build is accepted |
| 10, D10-6 (stale-cockpit fly-on, collective capped at 0.8/half pace) | amendment 1/2's collective ceiling and pace mechanism; the rotor-RPM rank-1 limit itself | yes, and this is the amendment's own open question, not a side effect: while stale, rank 1 (aircraft limits) stops reading the aircraft and reads a flat number instead. The Decisions section says this is unauthorized until the cause is found; two other sections of the same amendment (build order, Co-moving Fields) already treat it as settled | **the scheduling contradiction is itself the whole-plan-check finding**, parallel to the backpropagation gap the 2026-12-07 amendment-9 check found for U90/U91: an amendment that defers a decision in one place and builds it in another, the same day, is exactly the shape the retro's `grep -l 'deferred'` check exists to catch — except here there is no `deferred` tag to find, because the Decisions section reads as answered ("The cause is investigated before D10-6 is built") while the build order reads as unconditional |

### Checking "ground avoidance", "stale", and "performance end" against their own names (again, after amendment 10)

- **`need_ahead` / `a_lo` (ground avoidance, floor).** Untouched by amendment 10 except through D10-3's slack
  row, which protects the floor's existing claim on the forward dimension rather than weakening it. Input
  stays real terrain and real height, never a goal or the routine plan's own rate — the BL-16 shape (an
  uncapped protective branch fed by a routine quantity) does not recur here.
- **"Stale" (D10-6).** By its own name this is meant to mean "the instrument cannot be trusted right now," and
  the mechanism correctly stops reading the ball and the RPM lines while it holds. But the mechanism's
  *authorization to exist in this form* is still an open question (Finding 1): "stale" handling being built
  does not, on its own, mean the chosen handling is the right one — that is exactly what U94 left open.
- **"Performance end" (D10-0, D10-1).** By name this should mean "as much as the aircraft can give." For
  D10-2 (slowing pace) the clamp (1.5 m/s²) is explicitly a first cut with the bench showing it is
  insensitive across 1.2–2.5 m/s², consistent with "first values, tune later." For D10-1 (climb), the same
  framing is claimed in the Decisions section but not in the mechanism itself (Finding 2) — the two values
  that D10-0 introduces as a pair are, after amendment 10, answered to two different standards.

### Sane values, always

Checked against root `CLAUDE.md`. The rank order (aircraft limits, then protective need, then routine) holds
everywhere **except** the one place amendment 10 touches it on purpose: D10-6, while stale, substitutes a
flat number for the rotor-RPM line's own reading — not a new routine quantity leaking into a protective
branch (the Cause-A shape this project has been burned by before), but the rank-1 limit itself running
without its usual input, for a reason that is not yet established. The plan is honest about this ("a
first-rank limit that cannot see… the bound of D10-6 is a first cut on one flight's numbers; U94's other
answer (hand back) is the safe one") — but "honest about the risk" and "authorized to ship" are different
things, and the build order currently treats this amendment's own open question as closed. D10-1's 12 m/s
is sourced (`protective_w_cap_mps`, card 8b's own measured largest climb) but, per Finding 2, is not
consistently *named* as what the Decisions section says it is.

### Questions for the user

- None beyond the one carried from the per-amendment check above (D10-6's scheduling). Both findings here are
  plan-document and build-order gaps the main loop can fix mechanically before Stage 4 continues, not open
  design decisions for you — U94, U95, U96 and U97 are all already answered; the plan just has not been made
  to agree with itself about what those answers were.

**Main loop, after this check (2026-12-07):** finding 1 (D10-6 first in the build order while its cause was open)
is settled by the user: *"Let's not pay much attention to that now, this is probably a Windows thing that Player
needs to handle, not Petrovich."* D10-6 is parked and not built in this amendment (plan, U94 note). Finding 2
(12 m/s still the climb's top in Diagram 12, the values table, tests (bf)/(bg) and Risks) is carried by the build:
the climb's performance end is what the aircraft delivers (U95); any number left there is a sane-values ceiling
above the Mi-24P's climb, named as such. No question for the user remains.

## Plan check, amendment 10a (2026-12-07)

**Verdict:** ALIGNED.

Checked amendment 10a (1.20 (8), D10-8, new 1.20 (8a)-(8g)) against `plan.md` at `9c16a2de968a71bd3313874041531409ba95692a`,
U96(a) ("the nose holds its heading; the ball may sit off centre in a climb or descent" — line 980), the
"what you will notice" text's own operationalisation ("the ball... comes back in level flight, within about
half a minute", line 955), D10-5/D10-7 (1.20 (3)), `review-stage1-amendment10.md` (which flagged D10-7's own
purpose as having no mechanism once D10-5 shipped), and root `CLAUDE.md`'s "Sane values, always". Design
only — confirmed by grep: `flight_law_one.lua` has no `ball_per_deg`, `ball_seen`, `ball_age`,
`beta_rest_rate_deg_s` or `beta_rest_ball_live_s`; `M.beta_at_rest` (line 1137) still carries the pre-10a
ball-centred dead zone the plan's own (8a) names as the bug. No law code is changed by this pass.

| expectation | stage | status |
|---|---|---|
| U96(a): ball comes back to centre in level flight, within about half a minute, without the pedals steering the nose off its heading to do it | D10-8 (8b), (8d) | met — `centred` (where the ball would sit at the current sideslip) feeds only `beta_trim`, never the pedal command directly; `beta_rest`'s own change is rate-bounded to `beta_rest_rate_deg_s` 0.5 °/s and the toy shows the nose moving at most 1.1° in 10 s while the trim learns (8b); card 9 row 2's new go line is literally "the ball is back within 0.01 of its centre inside 30 s" — the half-minute figure, now a tested criterion, not just prose |
| D10-7's own purpose ("the ball still teaches the sideslip at rest, in level flight") — the gap amendment 10 shipped with D10-5 and disclosed as a Risk (five strict xfails, (ap)/(aq)) | D10-8 (8a), (8b) | met — (8a) names the exact mechanism of the gap (the old dead zone only opens when the trim is already wrong *and* the ball happens to centre by coincidence) and (8b)'s `centred = sideslip − (ball − ball_centre)/g` removes that dead zone from the learner while keeping it for the take (D8-3, U87, unchanged); (ap)/(aq) pass on the candidate (8e) |
| can it learn in a climb, a descent, or a turn? (U96(a)'s own boundary — it must not) | D10-7 (vertical speed/collective-steady, unchanged), D5-3 (turn-rate/bank, unchanged) | met — neither gate condition is touched by D10-8, only the ball-related condition is swapped (ball-centred removed, ball-live added); toy's collective cycle (climb/descent, 80 s) shows the trim moving 0.00°, and D5-3's bank/turn-rate condition is carried unchanged into the same `all of these hold` list (8b) |
| the new "ball live within 0.6 s" check does not quietly reopen D10-6 or U94's "Windows thing, Player's job" (U94, later answer) | D10-8 (8d) | met, and the plan says so itself: "This is not D10-6 (no control position, no RPM, no collective bound): two stored numbers for one reader" — the check only withholds *learning* from one quantity when its own input is provably frozen (measured: a live ball never read the same value for >0.47 s in 12 534 s of flight, so the check can only ever trip on a genuinely dead signal); it does not fly the controls differently, read the rotor RPM, or cap the collective, which is what D10-6 and the parked decision were about. The sideslip pedals themselves (D10-5) already stopped reading the ball at all (amendment 10), so this is the one place amendment 10a reads it again, and only to decide whether to teach from it |
| sane values: the trim's own rate and range stay physically bounded regardless of a wrong `ball_per_deg_k` | D10-8 (8d) | met — rate-bounded (0.5 °/s, toy across a ×0.31 to ×5.0 gain error: no swing, 10.9 s to 48 s to converge), `centred` clamped to ±`beta_max_deg` 20° same as the sideslip itself, non-finite ball/speed/gain all hold rather than propagate |

### Findings

1. **A leftover, unrevised block of Co-moving Fields rows describes the parked D10-6 as if it were built, immediately beside the row 10a correctly updated.** Lens: grounded in / the pilot would see.
   - Assumption to check: a row updated for 10a (`beta_trim`'s transition, "never learnt from a ball that
     stood still") sits in a table whose neighbouring rows (`stale_s`, `stale`, `cockpit_stale_s`,
     `stale_collective_max`, "`up_rate` and the collective's ceiling... computed... from the stale bound")
     still describe D10-6's mechanics as live state transitions.
   - Grounded in: `flight_law_one.lua` has no `stale_s`/`cockpit_stale_s` at all (grepped), matching the
     "Affected Modules" section's own "As built (D10-6 parked, U94): no `M.cockpit_stale`, `stale_s`..." note
     a few hundred lines later in the same file — so the behaviour is correctly absent, only this one table
     was not marked superseded when D10-6 was parked.
   - The pilot would see: nothing — this is pure documentation staleness, not a behaviour gap. It predates
     10a (it is amendment 10's own leftover from the same-day U94 parking) and 10a's own row is the one that
     *is* correct.
   - Suggests: mark the stale-cockpit rows of the "Amendment 10" Co-moving Fields subsection superseded
     (D10-6 parked, U94), the same way the Decisions, Risks and Affected Modules sections already were — a
     one-line housekeeping fix, not a required fix for this amendment, and not blocking.

### Whole-plan check — 2026-12-07 (amendments 5, 8, 10 and 10a, the pedals and the sideslip at rest)

**Verdict:** ALIGNED.

| mechanism | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 10a, D10-8 (trim chases the ball-centred sideslip, not the sideslip flown) | 8, D8-2 (trim chases `sideslip − beta_fn` when the ball happens to be centred) | yes, on purpose, and it is the fix for a disclosed regression: D10-8 replaces D8-2's dead zone (removed from the learner, kept for the take) with a ball-offset-to-degrees conversion, so the trim can learn again once D10-5 (amendment 10) stopped the pedals from ever driving the ball to centre | none — (8a) states the old mechanism's failure mode in the code, not just in prose, and the toy reproduces both the failure (xfails pass unmodified) and the fix |
| 10a, D10-8 | 5, D5-3 (turn/roll-out gate: bank <5°, turn rate <0.3 °/s) | no — D5-3's gate is explicitly carried unchanged into D10-8's own condition list (8b); `turn_ped` (5's own pedal term) is never read or written by D10-8 | none |
| 10a, D10-8 | 10, D10-5/D10-7 (pedals close on sideslip off rest in degrees; ball teaches trim in level flight, collective steady) | yes, narrowly: D10-7's "ball within `beta_rest_ball` of centre" condition is removed from the learner (kept for the take only); D10-7's other two conditions (vertical speed, collective steadiness) are unchanged | none — (8b)'s table marks each surviving condition "unchanged" against its own amendment, and the removed one is the dead zone (8a) names as the actual cause of the regression, not a protective bound |
| 10a, D10-8 | any protective branch (`a_need`, `left_i`, a collective cap) | no | none — grepped 1.20 (8)'s full text (lines 4732-4897): zero hits for `a_need`, `left_i`, `a_lo`; D10-8 is a routine learner (the sideslip-at-rest trim) with no path into a protective branch, the same conclusion reached for every prior amendment on this plan |

**Checking "the ball teaches the sideslip at rest" and "stale" against their own names, once more.** D10-8 keeps
the name's promise (the ball, when live, is again what moves the learnt value) without reopening "stale" —
U94's "Windows thing, Player's job" parking of D10-6 is about *flying through* a frozen cockpit, which D10-8
does not attempt; it only withholds one piece of learning from a frozen input, the narrower and more
defensible claim. No Cause-A shape (a protective mechanism whose input quietly includes a routine goal, or an
uncapped protective branch): D10-8 touches neither a protective branch nor any cap.

### Questions for the user

- None. U96 is answered and D10-8 delivers (a) as answered; the one residual risk the plan discloses itself
  (the ball-per-degree function is known only within about a factor of two at 150 km/h, which changes how fast
  the trim learns but not where it ends, per (8b)'s own toy table) is a flight-test item for card 9, not a
  decision for you now.

## Plan check — 2026-12-08 (amendment 11)

**No goal check covers this amendment** — it is a direct build of the user's own sentence (2026-12-08:
*"Additional hand back rule: if connection to body layer is lost (for more than ~5 s), hand back
immediately"*), captured straight into 1.21 without a goal-aligner pass. The expectation checked here is
the sentence itself plus the player expectations already on file for hand-back (OL17; U71/U73's "four
attitude hand-backs," 2.3).

**Verdict:** ALIGNED, one documentation gap.

| expectation | stage | status |
|---|---|---|
| E1 (the rule itself): link to body-layer silent for ~5 s → hand back immediately | 1.21, D11-1 | met — `t - fc_arm_last_t > link_lost_handback_s` (default 5.0 s, bounds 2.0–30.0 s, a settable `fc_limits` value) triggers `release_take` with reason `"link_lost"`, for either law, while a take is active |
| E2: a take that never saw a lease counts as lost, not as "fine" | D11-1 | met — `fc_arm_last_t` nil counts as lost |
| E3: does not fire on a paused mission | D11-1 | met — model time, the same clock `arm_lease_s` already uses |
| E4: stays distinct from the four attitude hand-backs (U71/U73), doesn't dilute or replace them | D11-1, its own text | met — explicitly scoped as "not part of the four attitude hand-backs; it is the take's own precondition (the lease) held for the whole take instead of only at its start" |
| E5: the pilot learns the hand-back happened, even with the link down | D11-1 bullets | met, with an honest limit — the spoken "You have controls!" line cannot be heard over a dead link; the release reason is still recorded in the Windows trace and the status once the link returns. The plan says this plainly rather than claiming the callout works |
| E6: the pilot is told, in the plan's own pilot-facing section, that this new behaviour exists | Part 1 ("What you will notice" / "What you must do") | **missing** — the changelog row (pre-Part-1 table) names "new 1.21" as the row's destination, not "Part 1," and grep for "Amendment 11" / "link" in Part 1's prose (lines 304–470ish) finds nothing added. A pilot reading only Part 1 — the section this project treats as the contract for what changes in the cockpit — would not learn that a silent, unannounced hand-back can now happen mid-flight whenever the LAN link drops for 5 s |

### Findings

1. **The rule's own behaviour is sound and correctly scoped; its disclosure to the pilot is not.** Lens: the
   pilot would see.
   - In the sim: on a dropped link during a take, control reverts to the player after ~5 s with no voice
     cue (the cue is lost with the link) and no on-screen note — only a trace entry the pilot can read
     later. This is a real, user-visible behaviour change (root `CLAUDE.md` "Sane values, always" and
     "Talking to the user" both treat "what changes in the cockpit" as something the pilot must be told,
     not something to discover mid-flight).
   - Grounded in: every other amendment in this plan carries a "Where" of "Part 1" when it changes what the
     pilot notices (e.g. amendment 2a's diagram approvals, row "Diagrams approved … | Part 1; appendix
     note |", line 82). Amendment 11's row names only "new 1.21" — the technical section — breaking that
     pattern.
   - Suggests: add one line to Part 1 ("What you will notice" or a new bullet): if the link to the Windows
     side drops for about 5 s during a take, control comes back to you with no spoken warning; check the
     connection. This is a documentation gap, not a behaviour gap — it does not block flying, since the
     mechanism itself is correct and the only consequence of skipping it is that the pilot's first encounter
     with this rule is live rather than read beforehand.

### Questions for the user

- Should Part 1 get the one-line disclosure above before this ships, or is it acceptable that the pilot
  learns about the link-lost hand-back from the trace/status after the fact (as D11-1's own text already
  plans for)? Either answer is consistent with the rule as built; this only changes when the pilot finds out.

## Plan check — 2026-12-08 (amendment 12a)

Checked against `plans/flight-law-one-law/plan.md` at `d40b77e2`, section 1.22 (8)–(13), Diagram 13, the
change-table rows (289–291), and the Decisions block "Amendment 12a answered 2026-12-08." The expectation
checked is the user's own purpose, stated verbatim in that Decisions block: *"The goal here is to avoid the
rotor RPM drop. Very steep terrain avoidance remains Players responsibility."* — plus OL12, OL14 and A1 from
the 2026-12-04 goal check, since 12a touches exactly the mechanism A1 settled.

**Verdict:** CONCERNS. The design is well-grounded in the card 9c/9d trace and does what the user asked for
the case that was measured; two of its effects reach past that case without being named as touching an
earlier decision.

| expectation | stage | status |
|---|---|---|
| E1: the ground's slow-down floor moves from 100 to 135 km/h, both set-height and floor cases (U90/U91 answered a third time) | D9-6 via D12-9, 1.19(3) | met — grep across the whole plan finds every prior "100 km/h"/"140 km/h" occurrence in D9-6's role (Diagrams 11–13, test (bb), Co-moving Fields, limits table, "what you will notice") marked `*Superseded 2026-12-08*` in place, not just the Decisions note. This is the exact backpropagation gap amendment 9's own check found missing, and it is not repeated here |
| E2: a speed floor lifts a commanded speed under 135 km/h toward 135 when the ground genuinely needs more than the routine climb, and returns when it stops (option A) | D12-10 | met — mirrors D9-6, ends on the same value, tested (by)/(bz)/(cc), pace is the existing 0.8 m/s² speed-up (U80) |
| E3: a goal is not terrain — a commanded climb/height change at 100 km/h over flat ground is still flown at 100 km/h, no speed lift | D12-10's own bullet; test (cb) | met |
| E4: neither protection of amendment 12 (pedal bound D12-1, stepped rotor rule D12-2–D12-6) is built | 1.22 (3), (4), marked "Parked 2026-12-08" | met |
| E5: ground steeper than about 30–35 % at the 135 km/h bound is the player's (U93, U102) | Risks (13), bench `floor_135.py` | met — disclosed with numbers (30 % flank 43–44 m lowest; 35 % into the ground) |
| E6 (A1, settled 2026-12-04): "the collective comes down when the rate of change exceeds what cyclic and pedals can compensate" — the rank-1 aircraft-controllability check that OL14 ranks before any protective or routine demand | D12-1, the pedal-exhaustion line that is A1's own build | **contradicted for the floor's protective need under 135 km/h** — D12-1 is parked, and D9-5 (the floor's need) is explicitly *not* bounded by `open`, so it can still drive the collective to its top under 135 km/h with no proactive pedal/yaw check; only the existing control-left line (pitch/roll, not yaw) catches it, reactively, after the nose has already gone — the same chain amendment 12's own trace (1) measured (45–57° off before control-left acted). Disclosed as Risk (13) item 1 and tested with a hand near the controls (card 10 row 2), but the deferral's target is "D12-1 … parked … for a later card" with no card number, and the one named stage (Stage 7, "the at-speed half of Stage 7's `left_yaw`," 1.22 end-of-(4) note) is titled "slow flight and hover" — nothing in the plan confirms Stage 7's `left_yaw` will actually cover the at-speed (100–135 km/h) case this risk lives in, as opposed to only the near-hover case it is being built for |
| E7 (U95/U97, settled 2026-12-07): ground avoidance (the height plan's climb for ground, D10-1) "may use whatever climb the aircraft can deliver," full performance when needed, no performance top | D12-11, `open` gates D10-1's upper rate by speed | **narrowed, undisclosed as a revision** — at 100 km/h `open` is 0, so the height plan's climb for ground is capped at the routine 8 m/s regardless of how much the ground actually needs, directly where U95 said "no performance top." The cap is well-grounded (amendment 12a's own finding (1) shows the rank-1 lines U95 relied on — rotor RPM, engine RPM, control left — did not in fact bound the climb safely at 100 km/h, because D12-1 was never built) but no part of the plan says "this narrows U95/U97's answer below 135 km/h"; a reader checking only the Decisions block would still believe ground avoidance has no performance top at any speed |

### Findings

1. **D12-11 narrows an already-answered decision (U95/U97) without naming it as a narrowing.** Lens: world
   truth / the pilot would see.
   - Assumption: capping the height plan's ground-climb by speed is purely new behaviour, not a change to
     something already settled.
   - In the sim: below 135 km/h, ground that needs a 15 m/s climb now gets 8 m/s from the height plan (D10-1),
     not "whatever the aircraft can deliver" — the opposite of what U95 said in as many words.
   - The pilot would see: a climb for genuinely rising ground that stays gentle below 135 km/h, where the
     amendment-10 plan told them it would be as hard as the aircraft allows.
   - Grounded in: U95 (*"I'd allow whatever climb the aircraft can deliver"*), U97 (*"Terrain avoidance is
     allowed to use full performance when needed"*), D12-11's text (which cites only "the user's root cause
     taken literally," not U95/U97).
   - Suggests: say so explicitly — one line stating that D12-11 re-scopes U95/U97 to apply at or above
     135 km/h, grounded in the finding that the rank-1 lines alone did not bound the climb safely at 100 km/h.
     The correction itself looks right; it is the silent scope change on a settled decision that is the
     finding, the same shape the whole-plan check exists to catch.
2. **D12-1's parking removes A1's own build from the one case A1 was written for, and its replacement is not
   verified to reach there.** Lens: world truth.
   - Assumption: the existing control-left line (pitch/roll) plus the speed changes of 12a are enough to keep
     A1's promise under 135 km/h.
   - In the sim: card 9c's own trace (used to justify parking D12-1) shows control-left did act, but only
     after the nose was already 45–57° off and the pedal had sat on its stop for 13 s — exactly the "catches it
     late" failure A1 was meant to prevent by moving on the pedal, not the stick.
   - The pilot would see: the same late, deep correction on a ridge seen late at 100 km/h that card 10 row 2 is
     flown with a hand on the controls specifically because of this.
   - Grounded in: A1 (2026-12-04, *"the collective comes down when the rate of change exceeds what cyclic and
     pedals can compensate"*), 1.22 (1)'s own measured chain, Risk (13) item 1.
   - Suggests: this is user-accepted for now (U98 "neither," "proposal 1 and 2 accepted") and already flown
     cautiously, so not a blocker — but the plan should name a card number or stage entry (not "a later card")
     for D12-1, and Stage 7's roadmap entry should say in as many words whether its `left_yaw` cell covers the
     at-speed case or only near-hover, before this risk is treated as closed rather than open.

### Whole-plan check — 2026-12-08 (amendments 9, 10, 12a)

| amendment | earlier decision/mechanism touched | meaning changed in flight? | finding |
|---|---|---|---|
| 9 (D9-6, ground line, the speed the ground allows) | none from before amendment 9 | no — 12a only moves D9-6's own bound (100→135 km/h), which amendment 9's own U90/U91 already anticipated being revisited | none |
| 10 (D10-1..D10-3, performance blend; U95/U97) | U95/U97's "no performance top for ground need" | **yes** — D12-11 makes that "no top" conditional on flying at or above 135 km/h; below it, the ground-need climb is capped at the routine end regardless of what the ground asks | Finding 1 above |
| 12a (D12-9/D12-10, the speed bounds) | D9-6 and D12-10 are each other's mirror; neither can push past 135 km/h | no — the plan itself proves this algebraically (one `max`, one `min`, both ending at the same value) and tests it (cc) | none |
| 12a (D12-1 parked) | A1 (2026-12-04): collective comes down on pedal/cyclic exhaustion, the rank-1 check OL14 puts before any protective or routine demand | **yes** — under 135 km/h, A1's own mechanism is absent; the floor's need (D9-5, rank 2, uncapped by design) is the only thing that can still drive the collective to its top there, with nothing at rank 1 bounding it proactively | Finding 2 above |

**Checking "ground avoidance" and "the floor's need" against their own names, per the BL-16 retro's step 3:**
D9-5 (the floor's need) still takes only real terrain/height state as input, is capped at 5 m/s² and the
collective's 0.4 /s, and amendment 12a does not add a routine goal to its input — it stays the protective
mechanism its name says, not the Cause A shape. What amendment 12a changes is not the floor's own input but
the *rank-1 bound that was supposed to sit above it* (D12-1, parked). The CLAUDE.md order — aircraft limits
and controllability first, then protective need, then routine — is still the order built; the gap is that
one of the rank-1 checks that order depends on (pedal exhaustion) is not there yet, a known and disclosed gap,
not an inversion of the order.

**Why this is CONCERNS, not MISALIGNED:** both findings describe a real, disclosed, user-accepted residual
(card 10 row 2 is flown specifically to probe it, hand near the controls) rather than a hidden defect — the
purpose stated in the Decisions block ("avoid the rotor RPM drop") is delivered for the measured case (a
commanded full climb at 100 km/h, now capped by D12-11) and left open, on the user's own acceptance, for the
unmeasured one (the floor's own protective need on a ridge seen late). What is missing is the plan saying so
in the places that state U95/U97 and A1, not a wrong design choice.

### Questions for the user

- U95 and U97 said ground avoidance may use "whatever climb the aircraft can deliver" with no performance top.
  Amendment 12a's D12-11 makes that true only at or above 135 km/h; below it, the height plan's climb for
  ground is capped at the routine 8 m/s. Is that the behaviour you want for genuinely steep ground met at a
  commanded 100 km/h (not just the measured vertical-climb case), or should the floor's own need (not the
  routine ground-following climb) be the only place "no performance top" still applies?
- D12-1 (the pedal-exhaustion line that was your own answer to A1) is parked "for a later card," and its named
  home is Stage 7's `left_yaw`, which is scoped to slow flight and hover. Should Stage 7's entry say explicitly
  whether that cell will also cover the at-speed case (100–135 km/h) that card 10 row 2 is testing cautiously,
  or does the pedal line (D12-1) need its own stage/card number instead of riding on Stage 7?

## Amendment 13, 2026-12-11

Checked against `plans/flight-law-one-law/plan.md` section 1.23 (Stage 6, 250–280 km/h) at the branch tip,
U103 ("U103 - yes", answered 2026-12-11), and the Decisions block's "Amendment 13, 2026-12-08 (open)" note.
The expectation checked is **OL15** — *"He never aims above 280 km/h IAS, whatever set it, a take at 290
included; excess returns slowly and smoothly"* — which this goal check's own text already marked as having
"no home but here" for the one unbuilt case (an unspoken take).

**Verdict:** ALIGNED.

| expectation | stage | status |
|---|---|---|
| OL15: never aims above 280 km/h, whatever set it | 1.23 (3) D13-1, `M.speed_goal_bounded` read by `step_references` (every step, every source), `init_at_take` (a take's seed), `in_band_speed` | met — one function, three readers, no second copy of the bound (grepped at `a97bf591`: the stored goal's only writers are `init_at_take` and the shared `law_apply_goal`). Test (ce) sweeps every source (stored goal, take, unpark seed, the break's speed goal, `speed_lift` with ground asking) and pins "at or under 280 km/h on every step," with a counterfactual that fails if the bound line is removed |
| OL15: a take at 290 km/h included | 1.23 (3), (4), (5) row 6; test (cf) | met — `init_at_take` stores the bounded 280 km/h goal from the take's first step; test (cf) takes at 290, 300 and 320 km/h; card 11 row 6 flies it live, the user holding 285–295 km/h before handing over |
| OL15: excess returns slowly and smoothly | D13-1 (`ref_spd` row: "starts at the speed flown... reaches the bound by its own S-curve, so no control steps") | met — the existing `speed_accel_cap_mps2` (0.8 m/s², U80) is reused, not a new pace; bench measured 290→281 km/h in 5.7 s, nose 4.6° up at most, no control step; card 11's go criteria (row 6) pin the same shape in flight (slowing at no more than 0.8 m/s², not under 275 km/h after) |
| OL15's own "not built" gap (an unspoken take is uncapped today) | D13-1 | met — the bound is on `init_at_take` itself, so it applies to the speed flown at the moment of hand-over regardless of whether a speed was ever spoken; this is the exact case the 2026-12-04 goal check flagged as homeless |
| U103 (does he say the speed on a take above the bound) | D13-3, test (cj); body-layer `decide_carried_value_speech`, `TAKE_OVER_CAP_SAID_KMH` | met — answered yes 2026-12-11, built behind the answer, reuses the existing unpark line verbatim, gated at 5 km/h above the bound (declared through `tuning.py`, range stated), fires once, and is silent on a missing/non-finite measured speed |

### How amendment 13 interacts with amendment 12a (the 135 km/h floor and lift)

Amendment 12a's D9-6 (the ground's floor, now 135 km/h) and D12-10 (the ground's speed lift, raising toward
`best_climb_kmh` = 135 km/h) both write `speed_goal_flown_mps`, never `speed_goal_mps` (the stored goal).
Amendment 13's D13-1 bounds the stored goal first, in `step_references`'s first line, before either of those
reads it. The plan states the two cannot collide algebraically — D9-6 only lowers, D12-10 only raises toward
135 km/h, and 135 is far inside the 280 km/h ceiling — and 1.23 (1)'s own table says so in as many words
("neither can pass the bound"). Test (ce) exercises this directly: `speed_lift` on with a command of
100 km/h and `best_climb_kmh` at 280 km/h on ground that asks, checked against the same 280 km/h bound. No
finding: the two bounds sit on opposite, non-overlapping ends of the speed range, and the plan proves rather
than asserts the non-interaction.

### How amendment 13 interacts with amendment 11 (link-lost hand-back)

Amendment 11's D11-1 hands back control (`release_take("link_lost")`) when a take is active and the lease
from body-layer is stale for more than `link_lost_handback_s` (5 s). Amendment 13's bound lives entirely in
`flight_law_one.lua` on the aircraft-layer side and reads no link-dependent state (`cfg`, `limits`, the
stored goal are all local); D11-1 reads only the lease timestamp. The two mechanisms do not share a variable
or a branch, and neither changes what the other means.

One scenario is worth naming rather than treating as covered by silence: card 11 row 6 has the user hand
over above 280 km/h, which starts the bounded S-curve deceleration (up to 15 s, D13-1/test (cf)). If the
link drops for more than 5 s during that window, D11-1 fires mid-deceleration and hands back to the player
while the aircraft is still slowing toward 280 km/h. This is not a defect — the controls are mid-S-curve, not
mid-step (D13-1's own "no control steps" holds throughout), and OL17 already covers what a hand-back may do
to the nose and bank, independent of what speed change is in progress. It is the same shape amendment 11
already disclosed for the urgent line ("cannot be heard with the link down... said here so nobody expects to
hear it"): D13-3's new *"Speed two eight zero"* line depends on the same link to be spoken at all, and 1.23's
own Risks (6) does not name this parallel. Not a finding against OL15 or U103 — the line is cosmetic, not a
control input — but the plan's silence here is the same shape the parked-mechanism findings in the amendment
12a check were raised for, so it is flagged as a one-line gap rather than let through as "obviously fine."

| amendment | earlier decision/mechanism touched | meaning changed in flight? | finding |
|---|---|---|---|
| 13 (D13-1, the 280 km/h bound on `speed_goal_mps`) | 12a's D9-6/D12-10 (135 km/h floor and lift on `speed_goal_flown_mps`) | no — different field, non-overlapping ranges, proven and tested (ce) | none |
| 13 (D13-1) | 11's D11-1 (link-lost hand-back on the lease timestamp) | no — no shared state; a take above 280 is just one more "take active" case D11-1 already covers generically | none |
| 13 (D13-3, the new speech line) | 11's own disclosed limitation (the urgent line is silent with the link down) | no behaviour change, but the same limitation now applies to a second line without being named alongside it | Finding 1 below (minor) |

### Findings

1. **D13-3's speech line shares the urgent line's link-dependency, undisclosed.** Lens: non-obvious case.
   - Assumption: a new voice line added in body-layer behaves independently of amendment 11's link-loss
     disclosure, which named only the existing urgent line ("You have controls!").
   - In the sim: if the link is down when the player hands over above 280 km/h, body-layer cannot receive the
     telemetry that would trigger *"Speed two eight zero"* any more than it could speak the urgent line — the
     same silent gap, on a second line.
   - The pilot would see: nothing said, same as if the link were healthy and the take were under 5 km/h above
     the bound — indistinguishable from the ordinary "no line needed" case, which is the point of the urgent
     line's own disclosure ("said here so nobody expects to hear it").
   - Grounded in: 1.21's own text; D13-3's text, which does not mention the link at all.
   - Suggests: one line in 1.23 (6) or in D13-3 itself, noting the line is link-dependent like the urgent line
     — cheap, and keeps the two disclosures in the same place a reader would look for them.

### Questions for the user

- None — U103 is answered and OL15 traces cleanly. The link-dependency gap above is a documentation note, not
  a decision point.

## Amendment 14, 2026-12-11

DCS World video game add-on; the simulated Mi-24P. Checked against `plans/flight-law-one-law/plan.md` section
1.25 (Stage 7, slow flight and hover) at `9cc81f45`, the "Explore answers, 2026-12-11" block (1.24), the
Decisions block's "Amendment 14 answered 2026-12-11" note (U104, U105, U106), and the goal check's OL10, OL11,
OL12. No code is changed by this pass (design only); `aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua`
was read at this tip to check how `M.collective_rates` actually combines its lines (confirmed: `up` is the
minimum of `left`/`rpm`/`stall`, each a bound on the collective's own rate of change, resolved before any
height-plan reference — not a sink-rate bound on the aircraft).

**Verdict:** CONCERNS. The stage faithfully carries today's law's content and the user's explore answers into
the one law, each piece traced to its source with no silent narrowing. One user decision (U105) is answered
with an addition the recommended text did not contain, and the plan's own gloss on that addition asserts an
equivalence the mechanism's structure does not establish.

| expectation | stage | status |
|---|---|---|
| Decision: carry today's law's slow-flight/hover content behind λ, no second law, no hover mode | 1.25 (1); Diagrams 14, 15 | met — three ways weighed, C chosen and built; every inherited item is a read with file:line, not a re-derivation |
| Answer 1 (stability: pitch, bank, yaw, alt; ground speed per the goal) | D14-9 | met — pitch/bank flown by the same solve as at speed; card 12's B1 is the first measurement of whether that solve's cells hold under 50 km/h |
| Answer 2 (height reference: radar by default, barometric if said) | not contradicted; existing altitude-reference behaviour is unchanged by this stage | met — nothing in 1.25 touches `alt_goal_ref`; Co-moving Fields (4) lists it as unchanged across every transition this stage adds |
| Answer 3 (nose to heading; if unable, speed up) / Answer 4 (leaving a hover: speed up for control) | D14-8; Diagram 16 | met — one trigger, one action, matches the verbatim answers and their follow-ups (a, b) exactly: straight ahead, 60 km/h, no special case |
| Answer 5 / "everything slow: use the older behaviour as reference" | 1.25 (1)'s "Inherited as it is" and "Re-expressed" tables | met — every item in both tables cites the specific line in today's law it is read from, not a paraphrase |
| Answer 6 (acceleration: use older model as reference) | D14-3 | met — the one law's 0.8 m/s² (U80) and today's law's 1.4 m/s² are blended by λ, not replaced; reckoned times are stated as reckoned, not claimed as measured |
| Answer 7 (slow descent: rarely) / c (stops switch; main-loop note on the switch) | D14-10; row B7 | met — B7 kept but flown only on the user's word, last; D14-10 is read as already built, with one gap named and tested (cw) |
| Hover-command questions of 2026-11-29 (`[[BL-B144]]`) | 1.25 (5) | met, narrowed correctly — each of the 8 questions is answered from today's law's actual code (a grep, not an assumption) or named "no answer" and parked to `[[BL-B144]]`, per U106 |
| U104 (after speed-up, hold 60 km/h until the player gives a speed) | D14-8 | met verbatim |
| U105 (lower the collective a little while speeding up, inside the height band) | D14-7 `hold` factor | met for the "inside the band" half; **the added half ("keep the descend rate within limit") is not built as a named bound — see Finding 1** |
| U106 (ship without "hold"/"move"/"move up-down" in mode 1; ask with `[[BL-B144]]`) | 1.25 (5), (10) | met |
| OL10 (at rest: level, wings level, ball centred; near-hover reading is zero drift, not zero bank, per Finding 5 of the goal check) | D14-4; Diagram 15 "W" node | met — the sideways sum is drift-hold weighted `(1-λ)` plus the turn's bank weighted λ, the same split Finding 5 settled, not re-opened |
| OL11 (two paces; slow flight gentler at either pace; hover 45° within 10 s) | D14-5; D14-3 | met — reckoned 45° in about 8.6 s, inside the 10 s bound; the goal-jerk schedule is already gentler than today's at rest, not a new number |
| OL12 (±10 %, temporarily; a sustained offset fails) | D14-7's `hold`; B1/B2/B3/B4 go criteria | met — every go criterion in card 12 part B reuses the existing 10 % band, not a new tolerance |

### Findings

1. **U105's "keep the descend rate within limit" is answered with a height-band gate, not a rate bound, and
   the plan's own gloss on this asserts an equivalence the code's structure does not show.** Lens: world truth.
   - Assumption (stated in the Decisions block, main-loop note): *"the lowering is bounded by the existing sink
     bound, card 12 row B6's 'sink never over 2.5 m/s' is that bound at hover"* — i.e. that D14-7's forced
     lowering of the collective is already governed by the height row's existing "sink bound by speed" table
     (2 m/s at rest, 1.25 (1), "already in the one law's height row... nothing to build").
   - In the sim: `M.collective_rates` (read at `9cc81f45`, `flight_law_one.lua:294`–`:313`) resolves `up` as the
     **minimum of three rate-of-change lines** (`left`, `rpm`, `stall`) on the collective itself, independent
     of what the height plan's own vertical-rate reference asked for. D14-7 adds `line_ped` as a fourth such
     line, gated only by `hold` (height inside its 10 % band) and `fade` (under 80 km/h). None of these four
     lines is a bound on the *resulting* vertical speed of the aircraft — the sink-bound-by-speed table (2 m/s
     at rest) is a property of the height plan's own reference, computed upstream of `collective_rates`, and
     D14-7 can push the collective down by up to `c_pace` beyond whatever that reference asked, because the
     pedal line's whole purpose is to override the height plan's demand when the pedal is exhausted.
   - The pilot would see: the collective easing down near a hover at a rate set by `k_ped` and `c_pace` (two
     first cuts, D14-11), with no stated ceiling on how fast that easing may descend him — only a flown go
     criterion (B6: "sink never over 2.5 m/s") that exists to *discover* the number, not a built bound that
     *guarantees* it. If B6 fails, there is no named constant to tighten; `k_ped` and `c_pace` would need
     re-deriving from a different starting point.
   - Grounded in: the user's own words (*"yes, but keep the descend rate within limit"*), D14-7's text (which
     names only `hold`, not a rate), `M.collective_rates`'s read structure above, and this plan's own precedent
     (D10-1/D10-2's ground-slow-down and D9-5's floor-need are each a named, bounded rate — `ground_slow_time_s`,
     `perf_slow_accel_mps2` — not an emergent one).
   - Suggests: either (a) add a named bound — a new constant, e.g. a maximum sink while `line_ped` is active,
     read the same way `vrs_max_descent_mps`/`vrs_tight_max_descent_mps` already are, with B6's 2.5 m/s as its
     first-cut value — or (b) if the height row's sink-by-speed table is meant to already cover this, show the
     path: where in `step_wanted`/`step_pedal_pre` the pedal line's effect is capped by that reference rather
     than applied to the collective directly. Either closes the gap between what U105 asked for and what is
     named as built; right now only a card result will tell us which is true.

2. **D14-8's new spoken line shares amendment 13's own disclosed link-dependency gap, again undisclosed.**
   Lens: non-obvious case (an echo of the amendment-13 check's Finding 1, same shape, a second line).
   - Assumption: a new voice line built in this amendment behaves independently of amendment 11's link-loss
     disclosure and amendment 13's own finding about it.
   - In the sim: *"Unable to maintain hover. Speed six zero."* (D14-8) depends on body-layer receiving the
     `pedal_binding` status field to speak it, exactly as D13-3's *"Speed two eight zero."* depends on the
     mirrored speed goal — both silent if the link is down when the condition fires, the same gap amendment 11
     disclosed only for the urgent line.
   - The pilot would see: nothing said on a speed-up that happened while the link was down, indistinguishable
     from the no-op case.
   - Grounded in: 1.21's text; amendment 13's own Finding 1, which asked for exactly this kind of note and was
     not carried forward to this amendment's Risks list (1.25 (9) does not mention it).
   - Suggests: one line in 1.25 (9) or D14-8 itself, as amendment 13's finding recommended for D13-3 — now two
     lines share the same documented gap, which is the easiest place for a reader to miss it twice.

### Whole-plan check — 2026-12-11 (amendments 11, 12a, 13, 14)

| amendment | earlier decision/mechanism touched | meaning changed in flight? | finding |
|---|---|---|---|
| 14 (D14-8, speed-up to 60 km/h, writes the stored goal) | 13 (D13-1, 280 km/h bound on the stored goal) | no — 60 km/h is far inside 280; the bound still applies first, in `step_references`, as 13's own whole-plan check established for 12a's lift | none |
| 14 (D12-10's speed lift to 135 km/h, reused as-is near hover per D14-1) | 14 (D14-8, speed-up to 60 km/h) | **yes, disclosed by the plan itself** — Risk (9): "a hover in front of rising ground can be lifted toward 135 km/h ... on top of the speed-up to 60 km/h. Both raise the same goal; the larger wins." Checked: the two write different things (D12-10 the *flown* goal, D14-8 the *stored* goal, the same split 13's check used for 12a) and both are bounded (60, 135), so no runaway — the BL-16 "needed means needed" shape (an uncapped branch fed a routine goal) does not appear here | none — correctly disclosed and bounded |
| 14 (D12-1, parked at 100–135 km/h, amendment 12a's open question: does Stage 7's `left_yaw` cover it) | 12a (D12-1 parked; amendment-12a check's Question 2) | no new behaviour, but **the open question is now answered in writing** — 1.25 (1) Decision REVISED and 1.25 (10) both state no yaw cell is built in this stage and the at-speed case stays open, with card 12's A3 named as the next measurement | none — the amendment-12a whole-plan check's own open question is closed with disclosure, not left to be inferred |
| 14 (D14-10, read as already built; D14-7, the pedal line, new) | 11 (D11-1, link-lost hand-back; the pedal-stops switch) | no — D14-10 is unchanged, tested (cw) for the exact link-lost edge amendment 11's diagram names; D14-7 reads only local pedal/stop state, no link dependency | none |
| 14 (D14-8, new speech line) | 11 (disclosed link-silence of the urgent line); 13 (D13-3, same gap, disclosed) | no behaviour change, but the same undisclosed-twice pattern as 13's own check flagged | Finding 2 above (minor) |

**Checking "the pedal line" and "speed-up for control" against their own names, per the BL-16 retro's step 3:**
`pedal_left` (D14-7's input) is derived only from the pedal's real position and its learnt stop — no routine
goal is wired into it, and `hold` (the height-band gate) narrows when it may act rather than widening it. The
trigger in D14-8 reads only pedal left, heading error, height-band position and the floor's own need — again
no routine goal feeds a protective branch. Neither mechanism has the BL-16 shape (an uncapped protective
branch fed by a routine want). What is unresolved is narrower and already named in Finding 1: whether the
*rate* at which the protective line may lower the collective is itself bounded, not whether its *trigger* is
contaminated by routine state.

**Why this is CONCERNS, not MISALIGNED:** the gap in Finding 1 is a missing bound on a mechanism's own
magnitude, not a wrong design or a hidden behaviour — the card that would surface it (B6) is already written
into this same amendment, and the plan's history on this exact feature (amendments 9, 10, 12a) treats "name
the bound once card N measures it" as the normal next step, not a blocker. Finding 2 is documentation-only,
as amendment 13's matching finding was.

### Questions for the user

- U105 asked whether he may lower the collective while speeding up, and you added "keep the descend rate
  within limit." The plan's D14-7 only gates the lowering to inside the 10 % height band; no constant bounds
  its *rate*, and the main-loop's note that the existing sink-by-speed table already covers this does not
  match how `M.collective_rates` is structured (the pedal line and the height plan's sink bound are two
  separate mechanisms). Should the Implementer add a named sink-rate cap to D14-7 itself (first cut: B6's
  2.5 m/s), or is "inside the 10 % band" the limit you meant, with the rate left to whatever that produces?

**Resolved before amendment 15, by the plan itself.** `D14-7` (plan.md line 6485) now carries `sink_room =
clamp((sink_max(V) − sink_now) ÷ sink_fade, 0, 1)` on the lowering side, cited as "main-loop note after the
plan check of 2026-12-11, alignment Finding 1", with a built test and a counterfactual. Finding 1 above is
closed; this is not re-opened by amendment 15.

## Amendment 15, 2026-12-11

DCS World video game add-on; the simulated Mi-24P. Checked against `plans/flight-law-one-law/plan.md`
section 1.26 (`9e751bcd`), `diagnosis-card12.md` (`35112bf6`), `docs/acceptance/2026-12-11-bl-b154-card12-flight.md`,
the goal check's OL1, OL2, OL3, OL9, OL10, OL12, OL13, OL14, and root `CLAUDE.md` "Sane values, always". No
code is changed by this pass (design only).

**Verdict:** ALIGNED. Every one of D15-1 to D15-7 traces to a named symptom in `diagnosis-card12.md`, every
new or changed threshold is a first cut with a stated range, and the one ranking decision this amendment
makes (D15-3) states the "sane values" order from root `CLAUDE.md` explicitly and builds to it. Two
decisions are open (U107, U108); both recommended answers and their alternatives are checked below and
neither direction moves the verdict.

| expectation | stage | status |
|---|---|---|
| OL1 (never out of hand by his own doing) | D15-1 to D15-3 | met — closes the measured failure (card 12: sank 508→286 m at 2.1–2.6 m/s with no exit); the seed fix (D15-1) removes this flight's exact cause, D15-2/D15-3 give the real pedal-out case the exit it lacked |
| OL2 (unwanted movement dies out) | D15-6 | met — the sideslip-at-rest fix is a fixed point (dd), not a new oscillation; the drift-hold's bound (`drift_bank_max_deg`) is unchanged |
| OL3 (fast movement gets a fast correction) | D15-2 | met — clauses (b), (c), (d) move from 1.0 s to 0.2 s; a first cut with a stated range, named as "at once, less a flicker" |
| OL9 (any combination progresses) | D15-5 | met — fixes the measured case (symptom 3b) where a reversed speed goal could not be flown at all while the plan waited; checked and fixed for heading too, "in force at every speed" |
| OL10 (at rest: ball centred, no turn wanted) | D15-6 | met, narrowed as already settled — `beta_use` fades toward 0° as λ falls, so the ball is *not* centred at 60–100 km/h by design (inherited from today's law, Finding 5 of the goal check); the plan discloses this residual sideslip as "a finding in passing" and asks U108 rather than asserting it is right |
| OL12 (±10 %, temporarily; sustained offset fails) | D15-2 clause (b); D15-3 | met — the band gate is unchanged, only the exit from a band violation is made faster; D15-3's floor exception is bounded to the pedal's last 0.05, not a new tolerance |
| OL13 (limits are numbers he stays inside, not switches) | D15-2, D15-3 | met — every new threshold (0.2 s, `ped_margin_floor`, `yaw_out_fast_s`) is a named, bounded constant with a range; no new behaviour mode is introduced, only faster exits from the existing ones |
| OL14 (protection only adds a demand; order controllable, ground, routine) | D15-3 | met, and the clearest trace in this amendment — D15-3 states the rank from root `CLAUDE.md` by name ("the pedal on its stop is controllability, first; the floor is a protective need, second; the height band and the plan's sink bound are the routine profile, third") and builds exactly to it: the pedal stop is never exceeded under any clause |
| U104 (hold 60 km/h after speed-up) | unchanged by 1.26 | met (carried, not touched) |
| U105 (keep the descend rate within limit) | D14-7's `sink_room`, pre-dating 1.26 | met (resolved before this amendment; see above) |
| U107 (open — may the collective rise at the floor while the pedal is on its stop?) | D15-3 | deferred → U107 (plan's own Decisions block, 1.26 (8)); recommended answer (0.0, the pedal's last 0.05) keeps the first rank (never past the stop) and gives the floor something during the 12 s speed-up takes; the "0.05, no release" alternative is also named and does not change this verdict — it leaves the floor to the existing 10 % dip and the 6 m/s hand-back, both already-accepted bounds, for up to 12 s rather than indefinitely as card 12 showed |
| U108 (open — sideways-of-nose rest between 25 and 80 km/h) | D15-6 | deferred → U108 (1.26 (8)); the recommended "yes for now" is the smallest change that gives OL10's "nose on heading" everywhere and is explicitly judged against part A's reference on card 12, not asserted as correct; the alternative ("moves along the nose, holding bank") is named as its own future amendment, so neither answer leaves anything undisclosed |

### Findings

None. The amendment's own "Weighed and not taken" (D15-6), "What this does not close" (D15-2) and Risks
(1.26 (7)) sections already carry the residual gaps a plan-aligner pass would otherwise raise — each is
named, bounded or has a named test, and none is a silent narrowing of an OL or a U-decision.

### Whole-plan check — 2026-12-11 (amendment 15 against 13 and 14)

Only one amendment (15) since the last whole-plan check (amendments 11, 12a, 13, 14, above), so the
two-amendments trigger is not yet met; this section is produced because it was asked for directly, scoped
to 15 against 13 and 14 only.

| amendment | earlier decision/mechanism touched | meaning changed in flight? | finding |
|---|---|---|---|
| 15 (D15-5, speed/heading plan wait-release, "in force at every speed") | 13 (D13-1/D13-2, the 280 km/h bound built in `step_references`) | no — D15-5 unsticks the reference's *rate* when it points away from the goal; it does not touch the bound that clamps the *goal* itself. A reversed goal still clamps at 280 first, exactly as 13's own tests prove | none |
| 15 (D15-5) | 14 (D14-8, speed-up writes the stored goal to `max(goal, 60)` once) | **yes, and the dependency runs the other way round from amendment 14's own whole-plan check:** card 12 symptom 3b showed that *without* D15-5 a goal written by D14-8 (or by the player) can arrive while the plan is still waiting on an old, wrong-signed rate and never take effect. D15-5 is the fix that lets D14-8's own write actually reach the aircraft. Checked: D15-5 only releases the wait "inside its own bounds" (the plan's existing S-curve), so it does not let D14-8's write overshoot — it makes the write effective, not larger | none — a dependency disclosed by diagnosis, not a new risk |
| 15 (D15-6, one `beta_use` for every reader, λ-blended) | 14 (D14-4/D14-5, the λ blend and `beta_rest` learnt only at λ = 1) | no new input wired in — `beta_use` is a pure function of `beta_rest` and λ, both already read by amendment 14's mechanisms; the plan states explicitly that D14-4's zero-drift-at-hover guarantee (OL10, Finding 5) is unchanged, and this check confirms no new input to the drift-hold's goal besides the existing `beta_use` substitution | none |
| 15 (D15-3, the floor may spend the pedal's last 0.05) | 14 (D14-7, the pedal line's own `hold`/`sink_room` gating) | no — D15-3 adds a one-step margin change (`ped_margin_floor` in place of the fixed 0.05) to the same line, read only when `floor_binding`/`terrain_binding` is true (protective, not routine); it does not widen when the line may act, only how much pedal room the floor's protective need may spend inside the existing controllability bound | none — checked against the BL-16 shape (an uncapped protective branch fed by a routine want): the branch's input is still only the floor's own protective flags, and its output is capped at a named margin, never past the stop |

**Checking "the speed-up for control" and "the floor's need" against their own names, per the BL-16 retro's
step 3 (again, after amendment 15):** D15-2's four clauses all read state that is either an aircraft limit
(pedal left), a routine goal's own band/bound (height, sink), or a protective flag (floor/ground need) —
no clause reads a routine *want* (a player-commanded climb or speed, as distinct from the aircraft's state
relative to that want). D15-3's floor exception reads only `floor_binding`/`terrain_binding`, the same
protective flags D9-5 already used, not a routine goal. Neither mechanism takes the BL-16 shape.

**Sane values, always — checked against root `CLAUDE.md`.** D15-3 is the one place this amendment ranks
demands, and it names the rank in the same order the root file gives (controllability, then protective,
then routine) rather than inventing its own. Every new constant (`yaw_out_fast_s`, `ped_margin_floor`,
`slip_rest_blend`) carries a range and a reckoned physical consequence (D15-3's 0.0: "about 0.13 of
collective, about 0.7 m/s² of lift"), not a bare number.

### Questions for the user

- U107 and U108 are open in the plan itself (1.26 (8)) and not duplicated here. For U107, one framing this
  check adds: the recommended answer (0.0) means the floor gets about 0.7 m/s² of lift for up to 12 s while
  the pedal is on its stop; the alternative (0.05, no release at all) means the floor relies solely on the
  existing 10 % dip and the 6 m/s hand-back for that same 12 s. Both are bounded and neither breaks OL1 or
  OL14's rank — the choice is how much the floor may draw on the pedal's very last margin, not whether the
  stop itself may be exceeded (it may not, either way).

## Amendment 16, 2026-12-14 (Stage 5, breaks)

DCS World video game add-on; the simulated Mi-24P. Checked against `plans/flight-law-one-law/plan.md`
section 1.27 at `937f55ef`, the user's four Stage-5 answers (`explore-stage5.md`, verbatim), the "Amendment
16 answered 2026-12-14" note that revises D16-1 (U109–U114), and the goal check's OL1, OL2, OL11, OL16 and
the "to re-examine here" row ("bank gives first" / acceleration eases first, paired with OL16). Design only;
no law code is changed by this pass.

**Verdict:** CONCERNS. The design itself traces cleanly to all four explore answers and to U109–U112,
U114; the "to re-examine here" pairing is resolved exactly as the explore answers settle it. One finding:
U110's revision of D16-1 is stated once and left stale in three other places in the same section, one of
them the diagram U113 approved in the same breath.

| expectation | stage | status |
|---|---|---|
| Explore answer 1 (power short: height gives first if spare, bank second, speed never) | D16-2 (`M.break_spare`), D16-3 (slack row) | met — the row gives the height's correction away first (`spare + (1−spare)×ordinary`), the bank second (`1−spare`), the speed 0 slack always; matches section (1)'s own pilot-facing summary |
| Explore answer 2 (accelerate to 200 km/h if below; hold if faster) | D16-1, as revised by U110 | met in substance; see Finding 1 for where the revision is not carried |
| Explore answer 3 (both floors hold: the 100 m clearance and the ordinary 50 m floor) | D16-4 (`floor_in_force`) | met — the break's term only ever raises the floor in force, the ordinary floor holds "by construction"; fixes the strict xfail the explore itself named (47.31 m vs 47.5 m) |
| Explore answer 4 (roll-out holds the end state, no climb back) | D16-5 | met — height goal becomes the stopping height above ground, not the entry height; speed goal stands; a break called during a break takes the height he has now |
| U109 (carry on to 200 km/h once the heading arrives first) | D16-5 | met — stated verbatim in D16-5's "Speed" bullet |
| U110 (keep the *set* speed goal, not the instantaneous IAS, "If faster, keep current speed" read as the stored goal) | D16-1 revision | **met, but not propagated** — see Finding 1 |
| U111 (under ~110 m, firm line is 10 % under the height he had, never under the 50 m floor) | D16-4 | met — built exactly as answered; the plan's own Risk names the 111 m figure as "this pass's reading", disclosed, not re-opened here |
| U112 (height-giving sink stays at the routine 8 m/s, no higher) | D16-2 (`sink_room` closes over the last 0.5 m/s before the bound) | met — the closing margin is a smooth approach to the existing bound, the same shape OL12's "±10 %, temporarily" already uses elsewhere in this plan for a transient, not a standing excess |
| U113 (are Diagrams 19–22 the design) | 1.27 (2) | met as answered ("yes"), but the diagram approved is already stale on one point — Finding 1 |
| U114 (fly the 60 m/250 km/h break last on card 13) | card 13 row 8(d) | met — last of row 8's low breaks, before row 9 (the user's own row) |
| OL16 (break = 40° bank, level, by targets and the break pace alone, left/right equal, 100–280 km/h) | (1); D16-1 to D16-5 | met, with "level" narrowed by the user's own four answers, exactly as the goal check flagged it would need to be ("Level is 'this simple version now, refine later'") — not a silent departure |
| OL11 (two paces; gentler when slow) | D16-1's own text ("under 80 km/h the content is Stage 7's... nothing is added for it") | met — the break pace is fixed, slow-entry gentleness is left to the existing λ blend, undisturbed by this amendment; tested by (do) |
| OL1 (never out of hand by his own doing) | test (dm), gate before the card | met — explicitly gates the regime of 1.13 (control left above 0.4, nose inside ±20°, no hand-back) before anything flies, and a failing case "comes back to the user before anything flies" |
| "to re-examine here" (bank-first / acceleration-eases-first, paired at the simple break) | D16-3, decision REVISED | met — resolved by the explore answers themselves (height first, bank second, speed never), named as the re-examination the user asked for on 2026-12-04 |

### Findings

1. **U110's revision of D16-1 is stated once and left stale in three other places in the same section,
   including the one U113 approved.** Lens: world truth / grounded in (the exact shape this role's memory
   carries for U90/U91 and D14-7: an answered `U<n>` that changes a number or a formula reaches every place
   that formula is stated or tested).
   - Assumption: the trailing "Amendment 16 answered 2026-12-14" paragraph, which rewrites D16-1 from
     `clamp(max(break_speed_goal_kmh, IAS now), ...)` to `clamp(max(break_speed_goal_kmh, stored speed
     goal), ...)`, is the only place in 1.27 that states what the break's speed goal does.
   - In the sim: it is not. **Diagram 19**'s `BG` node still reads *"speed: 200 km/h or his speed now, the
     larger, at most 280 km/h"* — his speed *now* (IAS), the pre-revision rule. The **Decisions-block
     preamble**, in both places it appears (1.27 (10)'s own header and the near-duplicate summary later in
     the file), still reads *"up to 200 km/h if slower, the present speed if faster"* — again IAS, not the
     stored goal. **Test (dk)**'s own text is the sharpest case: *"At 230 km/h with 250 km/h stored: 230
     km/h"* is the pre-revision answer (built from instantaneous IAS); under the revision the same case
     reads `max(200, 250) = 250` km/h, the stored goal, not 230. **U113** ("are Diagrams 19 to 22 the
     design?") was answered "yes" in the same verbatim block that revised D16-1, so the diagram just
     approved is already wrong on the one point that answer block changed.
   - The pilot would see: nothing wrong in the air if the Implementer reads only the trailing paragraph —
     but an Implementer who builds test (dk) as literally written would ship the pre-revision formula, bit
     for bit, and the plan's own text would make that look correct, since three of four places describing
     the rule still agree with each other (and disagree with the fifth, correct one).
   - Grounded in: the plan's own text at both sites named above, read side by side; the project's standing
     pattern for this exact failure shape (amendment 9's U90/U91, amendment 10's U95, amendment 14's D14-7).
   - Suggests: before the Implementer builds D16-1/test (dk), rewrite Diagram 19's `BG` node, both
     Decisions-block preamble lines, and test (dk)'s own worked cases to the stored-goal formula — a
     mechanical pass; the design decision is already made and is exactly what the trailing paragraph says to
     build.

### Whole-plan check — 2026-12-14 (amendment 16 against 9, 13, 14, 15)

Three amendments (13, 14, 15) have landed since the last whole-plan check covering 9/10 — triggering the
two-or-more rule — and amendment 16 is itself new; run together here since 16 is the first to touch the
floor/ground-ahead input (9) and the pedal-line/λ-blend/drift-hold mechanisms (14, 15) from a different
direction (a break, not slow flight or a climb).

| amendment 16 mechanism | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| D16-4 (a break raises `floor_in_force` to as much as 100 m) | 9's D9-5 (`need_ahead`, the ground-ahead need, reads `floor_in_force`) | no — `floor_in_force` is read generically by both; a break toward rising ground gets the same protective need D9-5 already computes, only measured from a higher line. Disclosed by the plan itself ("the ground ahead reads the same value... amendment 9's second-order note") and exercised by card 13 row 7 | none |
| D16-2 (`break_spare` reads `M.sink_room`, D14-7's function) | 14's D14-7 (the pedal line's collective-lowering near hover, same `sink_room`) | no — both read the same measured vertical speed `w` as feedback, not two independent budgets drawn from the same allowance. If D14-7's lowering raises the real sink, `sink_room` shrinks for both readers at once (the real rate, not a stacked one); this is the closed-loop shape, not the BL-16 shape (an open-loop allowance spent twice) | none |
| D16-1 (speed goal) / D16-5 (roll-out height goal) | 13's D13-1 (280 km/h ceiling on `speed_goal_mps`, read first in `step_references`); 14's D14-8 (speed-up to 60 km/h writes the stored goal) | no — the 280 ceiling still reads before either writer, the same precedent amendment 13's and 14's own whole-plan checks established for 12a's lift and 14's speed-up | none |
| D16-1 at low entry speed ("under 80 km/h... nothing is added for it") | 14's D14-1 (λ blend), D14-4 (drift hold) | no new mechanism — explicitly disclosed in the plan's own text, exercised by test (do); a break from the hover rides the existing blend rather than getting a break-specific low-speed rule | none |
| D16-3 (the break's row of the slack table) | 15's D15-5 (a plan whose rate points away from its goal does not wait, "in force at every speed") | no — D16-3 only changes which row of `slack_targets` is read while the break marker is set; D15-5 acts on the generator's own reference regardless of which row is in force, and 1.27's own text states the table is "as built, bit for bit" outside a break | none |
| D16-1 (U110, revised) | itself — Diagram 19, the Decisions-block preamble, test (dk) | **yes, and only one of four places carries it** | **Finding 1 above** |

**Checking "both floors hold" and "height to spare" against their own names, per the retro's step 3:**
`floor_in_force` in a break still takes only real terrain and the height goal above ground as input — never
a routine want — and the term only ever raises it (checked against the formula, not the prose). `break_spare`
takes only real height, real vertical speed and the break's own height goal; its zero case ("unknown height
is never read as height to spare") matches D9-2's own "a need is real or it is zero" rule from amendment 9's
check. Neither mechanism takes the BL-16 shape (an uncapped protective branch fed a routine goal); if
anything the direction here is the reverse and safe — a routine decision (how much height a break gives)
reads a protective-adjacent state param (`sink_room`), not the other way round.

**Sane values, always — checked against root `CLAUDE.md`.** The rank (aircraft limits/controllability,
then protective, then routine) is kept by construction and stated once in (8): the collective's lines bound
the lift before the sharing sees it; the floors and ground ahead enter as the need, above the break's row;
the break's own content is targets and a slack row alone. `break_arrest_mps2` (1.7 m/s², measured),
`break_clear_agl_m` and `break_loss_max_m` (100 m, the user's own numbers) each name their source in D16-6.
No new number is unbounded or unsourced.

### Questions for the user

None beyond Finding 1, which is a plan-document fix, not a decision — U110 is answered, and the fix is
mechanical (rewrite Diagram 19, the two Decisions-block preamble lines, and test (dk) to the stored-goal
formula before the Implementer builds D16-1).

## Amendment 17, 2026-12-15 (Stage 8, removal)

DCS World video game add-on; the simulated Mi-24P. Checked against `plans/flight-law-one-law/plan.md`
section 1.28 at `d8ae1572` (architect pass at `1317907a`, design only), the goal check's OL1–OL22, OL21's
2026-12-04 narrowing to three items (take/hand-back style, terrain avoidance with radar altitude following,
SAU), OL22, `docs/acceptance/2026-12-14-bl-b154-card12-r3-flight.md`, `docs/acceptance/2026-12-15-bl-b154-card13-flight.md`
and `body-layer/ROADMAP/BL-B154.md`. No code is changed by this pass. Grepped at this tip to check three of
the plan's own claims: `max_accel_mps2`, `rotor_rpm_floor_pct` and `vrs_tight_ias_kmh` are each read only
inside `law_speed_shaper`, `law_altitude_shaper` and `law_update` — all three in the "goes" list — confirming
U116's "today's law alone reads these" claim against the code, not just the plan's say-so; `law_stopping_height`
(a "stays" function) takes a `max_accel_mps2` parameter but every caller passes `profile.alt_accel_cap_mps2`,
a different, one-law-owned value, so the name collision does not mean the shared code secretly depends on the
wire value U116 proposes to remove.

**Verdict:** ALIGNED. The removal changes no line of how the one law flies (the bench digest is the proof,
not an assertion), the "three things that must be kept" all land on card 14, the silent fallback OL22
exists to end becomes a refused take with a named cause and no new callout (OL18), and the amendment
discloses its own biggest departure (the 2.5x line-count overrun) in the open rather than in a footnote.
Two minor findings, neither behavioural.

| expectation | stage | status |
|---|---|---|
| OL21, narrowed to take/hand-back style | card 14 rows 1, 2, 6 | met — row 1 (the flip, no flag file), row 2 (take in a bank, hand-back), row 6 (mode 2 to mode 1 mid-turn) are exactly the narrowed item; row 6's own entry discloses it has no fresh reference trace, read against the user's account of flight 24 instead (named in Risks (8)) |
| OL21, narrowed to SAU | card 14 row 3 | met — reads the SAU channels and pedal-stops switch 5 s after a take and after a hand-back, the exact mechanism (D14-10) amendment 14 already verified as built |
| OL21, narrowed to terrain avoidance + radar altitude following | card 14 rows 7, 8, 9 | met — floor/radar height, ground ahead, late ridge, all flown fresh on this removal even though cards 8 and 13 already exercised most of this content; re-flying it anyway for exactly the three "must keep" items is the stricter reading of OL21, not a shortcut |
| OL22 (the stack is gone at the end) | 1.28 (1), (2); the seam, `fc_law_kind` and all 8 of its readers removed | met — the inventory's own rule count (309 values with both laws, 220 after) is the derived expectation's own check: "no rules acting on each other" is answered group by group (section 2's table), not by the value count alone, which the plan is explicit rises rather than falls |
| OL18 (nothing new to hear) on the new "no_law" refusal | 1.28 (2) | met — "He says what he says today for a refused take; nothing new to hear." The refusal uses the existing refused-take line, not a new callout |
| "The silent fallback to today's law becomes a refused take" (this task's own framing) | 1.28 (2), Diagram 25 | met — explicitly named as the one new box on Diagram 25 and as Risk (8)'s first item ("Nothing to fall back to in the air... That is the point of OL22, and it is said here so it is chosen and not found") |
| `slow`/`min_take_ias_kmh` retired together | 1.28 (2) | met — the off form of `slow` has no meaning without the 100 km/h seam it bounded against; the on form (the only form kept) is proven unchanged by the same digest, so nothing a card has flown on `slow=on` moves |
| Card 14 covers every row today's law served that no one-law card has flown, or defers it with a named reason | 1.28 (6) and its "Not flown again" / "Not flown at all" lists | met, with one open item — row 10 (landing and take-off by commands) stays a reading, not a go, pending **U115**; everything else either has a card number already flown (cards 1–13, listed by name) or a user-accepted reason not to fly it (crosswind weather ignored; the seat change parked to `[[BL-B160]]`, named and not silently dropped) |
| U116 (three body-layer tuning values retired) | 1.28 (2), Decisions (9) | met against the code — grepped and confirmed above; see Finding 2 for a scope mismatch in how the table states it |
| U117 (stage switches stay, filed as a backlog item) | 1.28 (2), (8) | met — no behaviour change claimed or needed; `slow` is named as the one exception and the plan gives the reason it differs (its off form cannot exist post-removal) |
| Sane values, always (root `CLAUDE.md`) | 1.28, throughout | met — no new constant and no value parsed from outside the process is added by this stage (stated explicitly), so there is no new bound to source and nothing for this check to verify against a measurement; the rank (aircraft limits, then protective, then routine) is unchanged because no law code changes |

### Findings

1. **Row 10 left as a reading rather than a go is consistent with the narrowed OL21, not a gap.** Lens:
   purpose.
   - Landing and take-off by commands was never one of the three things 2026-12-04 said must be kept — it
     was "not asked for... worth keeping" in the goal check's own table (S15). U115 asks the user directly
     whether that's still the right call for this stage, with the cost of the alternative (about three more
     flights re-measuring what cards 1–13 already closed) stated plainly. Not a finding; flagged only to
     show the trace was checked, not assumed.

2. **U116's own text names three tuning values; the table row that cites it lists a fourth (`min_ias_kmh`)
   that does not exist in body-layer any more.** Lens: grounded in / world truth.
   - Assumption: the table row "Limits only today's law read (`max_accel_mps2`, `rotor_rpm_floor_pct`,
     `vrs_tight_ias_kmh`, `min_ias_kmh`) | **U116**" (1.28 (2)) and U116's own text (1.28 (9): "Three tuning
     values in body-layer stop doing anything... (`MAX_ACCEL_MPS2`, `ROTOR_RPM_FLOOR_PCT`,
     `VRS_TIGHT_IAS_KMH`). Remove them?") name the same set.
   - In the sim: they do not. `body-layer/src/belief/flight_control.py`'s `MIN_IAS_KMH` was already removed
     entirely under BL-16 lift-vector's Stage LV-1 (U1/U8, "the lower bound is gone entirely, not lowered"),
     and no `min_ias_kmh` field appears anywhere in `flight_profile.lua` or the current
     `flight_control_limits` wire bundle — only two stale comments mention the name. So the fourth item in
     the table row is dead already, outside this stage's scope, and U116 as actually asked covers only
     three values, correctly.
   - The pilot would see: nothing — this changes no line of flying. The risk is to the Implementer, who
     could go looking for a fourth live value to retire in commit 10 (1.28 (5)) and find none, or worse,
     could misread `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`'s own local `min_ias_kmh`
     references (lines 234, 5565 — comments only, about a *different*, already-withdrawn bound) as the
     thing U116 means.
   - Grounded in: `body-layer/src/belief/flight_control.py:88` and `:602` (the BL-16/LV-1 removal note); a
     grep of `flight_profile.lua` and `flight_control_limits` finding no live `min_ias_kmh` field; 1.28 (2)'s
     table row against 1.28 (9)'s own U116 text, read side by side.
   - Suggests: drop `min_ias_kmh` from the table row in 1.28 (2) (or mark it "already gone, pre-BL-16," as
     the row does for other superseded items elsewhere in this plan) so commit 10 has exactly the three
     names U116 actually asks about.

### Whole-plan check — 2026-12-15 (amendment 17 against the full plan)

This plan has run a whole-plan check at or after every amendment since 2026-12-04 (13 and 16 each carry one
inline; 14's covers 11–14; 15's covers 13–15), so there is no backlog of un-audited amendments to catch up
on. Amendment 17 is a removal, not a new mechanism, so the question this check asks is narrower than usual:
does deleting the second law and its seam change what any earlier decision *means* for the one law that
keeps flying?

| amendment / decision touched | what amendment 17 does to it | meaning changed in flight? | finding |
|---|---|---|---|
| The seam (`fc_law_kind`, `ONE_LAW_ARMED`, the 100 km/h test) | Removed; every take is the one law's | no — cards 1–13 already flew the one law with the flag set; the seam's only remaining job was choosing which law, which removal makes moot. The bench digest (1.28 (5)) is the plan's own proof that nothing the one law writes moves | none |
| `slow` / `min_take_ias_kmh` (D14-1 and earlier) | The off form (bounding the speed goal at a value that no longer exists) is removed; the on form, already the only form any card flew, is kept | no — the digest covers `slow=on` through a hover take explicitly (1.28 (5), step 1: "a take at 0 km/h and a hover turn (with `min_take_ias_kmh` 0)") | none |
| D13-1 (280 km/h ceiling on the stored goal), D12-10/D9-6 (135 km/h floor and lift), D16-1 (break speed goal), D14-8 (speed-up to 60 km/h) — the whole speed-goal stack audited across amendments 12a–16 | Untouched; 1.28 (1) states the one law "is not edited except where it still reads the seam's number" | no — none of these read `fc_law_kind`, `ONE_LAW_ARMED` or the flag; they are pure functions of `limits`, `profile` and the stored state, already proven not to interact by amendments 13's, 14's, 15's and 16's own whole-plan checks | none |
| D15-3 (the "sane values" rank: controllability, then protective, then routine) and D16-4's `floor_in_force` (protective, break-raised) | Untouched by this stage; no new protective or routine mechanism is added | no — a removal stage, by the plan's own statement, adds "no new constant and no new value parsed from outside the process," so there is nothing for a BL-16-shaped interaction (an uncapped protective branch fed a routine want) to attach to | none |
| `fc_law_kind`'s 8 readers (hand-back reason, speed-up for control, break roll-out, break-ending-by-command, the IAS passed to `law_break_goal`, the take's debug line, the trace, the status) | Each becomes unconditional | no — each reader's *other* condition (the real precondition it was combined with via `and`) is unchanged; removing the `fc_law_kind == "one"` half of an `and` where the other half is already always true in practice (since every take flies the one law from card 1 onward) does not widen any of the eight — confirmed by reading 1.28 (4)'s table, which names each reader and each one's remaining precondition explicitly, not just "becomes unconditional" |
| OL21's narrowing (2026-12-04) and OL22 (2026-12-04 goal check; Stage 8 target since the first plan check) | Card 14 is this amendment's build of both | no new interaction — these are the two decisions this entire stage exists to deliver, not a side effect of it |

**Checking "the refusal" against its own name, per the BL-16 retro's step 3:** the new `"no_law"` refusal
cause fires only when the module failed to load or the profile has no `one_law` block — a load-time fact,
not a flight-state demand, and it fires through the existing `check_unpark_preconditions` path both the
voice take and the unpark already call, not a new gate with its own trigger logic. There is no protective
or routine quantity feeding it, so it cannot take on the Cause A shape (a protective branch widened by a
routine want): it is closer to the opposite case, a precondition becoming stricter in a way that only ever
refuses, never acts on the aircraft.

**Sane values, always — checked against root `CLAUDE.md`.** No new constant is introduced by this stage, so
there is nothing new to bound or source; the rank (aircraft limits/controllability, then protective, then
routine) is unchanged because the code that embodies it (D9-5, D12-1/D15-3, D16-2 to D16-5, etc.) is not
touched here — this stage's only product changes are the seam's removal and the two retired switches, none
of which sit in that rank at all.

### Questions for the user

- **U115** (recommended: yes — card 14 is the short card, row 10 stays a reading). Named here because it is
  the one place this stage's own scope still depends on the user's word before the Implementer builds the
  card.
- **U116** (recommended: yes, remove the three values — `MAX_ACCEL_MPS2`, `ROTOR_RPM_FLOOR_PCT`,
  `VRS_TIGHT_IAS_KMH`). Grepped and confirmed as the right three; Finding 2 above asks for the table row
  that cites U116 to drop the fourth, already-dead name so the Implementer isn't sent looking for it.
- **U117** (recommended: keep the stage switches, file one backlog item). No alignment concern either way.
- **U118** (are Diagrams 23–25 the design). Diagram 25's refusal box and the "which law?" removal between
  Capture and the law starting are the only new content; everything else matches cards 1–13 as flown.
