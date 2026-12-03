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
  within −15°..+15° (−15: user, 24; +15: today's limit), and the stick never sits on its stop while the nose still moves away.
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
