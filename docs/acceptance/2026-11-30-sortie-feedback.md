# Sortie feedback — 2026-11-30 (BL-16 re-fly card v3)

Branch flown: `feature/bl16-lift-vector-law` @ `78d9c0cc` (root checkout at the time of the
logs; card https://claude.ai/artifact/Gr5e3whH5tefWkWiyvqaQ6, source
`docs/acceptance/2026-11-30-bl16-refly-card.md`).

Logs (gitignored, kept locally): `docs/acceptance/logs-2026-11-30/s6-aircraft_layer_debug.log`,
`s6-aircraft_layer_flight_trace.log` (one flight, sim t = 0–246.6 s).

## Sortie 6 — user's words, verbatim

> Break turns: still significant pitch wobble

## Reading (main loop, before exploring — a reading, not a diagnosis)

Four turns in the log, all mode 1, two takes (t=16.9, t=65.8) with one hand-back between
(t=55.8). Each SAU button was pressed and released once per take/hand-back (debug log, device
10 press/release pairs) — consistent with A1, though the user did not report on A1.

| turn | start | ground speed | bank peak | pitch range | pitch error (pitch − `theta_d`) | collective `u_c` | sink |
|---|---|---|---|---|---|---|---|
| left | t=87.8 | 143 km/h | 52° | −10.7 … +3.8 | −6.4 … +5.5 | −0.10 … 0.45 | −4.8 |
| right | t=111.8 | 140 km/h | 56° | −5.3 … +11.2 | −7.2 … +10.4 | −0.07 … 0.53 | −7.6 |
| right break | t=166 | 224 km/h | 57° | −14.8 … +10.3 | −12.9 … +13.9 | −0.23 … 0.55 | −9.9 |
| left break | t=228 | 227 km/h | 52° | −7.2 … −0.1 | −4.3 … +3.8 | −0.37 … 0.47 | −8.4 |

**The BL-B146 gate split did not fix it.** The right break at 224 km/h rings with pitch ±13°,
period ~4.5 s, three or more cycles, and keeps ringing after the roll-out at bank < 8°
(t=179–185, pitch −12 → +4 → −7). The sortie-4 break before the fix was ±10° at 189 km/h.
`theta_i` (the pitch trim) only drifts 0.16 → 0.08 through the whole break, so the integrator
freeze was not what drove the wobble. The 2026-11-30 root cause in `BL-B146.md` was wrong or
at best minor.

**What moves together, right break** (trace, t=166–185):

- Collective `u_c` swings 0 ↔ 0.5 with the same ~4.5 s period, **in phase with the sink**
  (`u_c` peaks 0.43 / 0.47 at the sink peaks −9.1 / −9.8 m/s).
- Pitch follows collective about 1.4 s later: collective up → nose up; collective down → nose
  down (`u_c` 0.43 at t=170.1 → pitch +8.5 at 171.4; `u_c` 0.01 at 172.4 → pitch −14.6 at
  173.9).
- At 224 km/h (62 m/s) each degree of pitch is ~1 m/s of vertical speed, so the pitch swing
  itself makes the sink swing.
- Yaw rate swings 0 ↔ 18 °/s against a coordinated ~10 °/s, sideslip to 8.5° (left break:
  ±2°). The bank target `phi_d` swings 28 ↔ 49° with it, because the heading-track term
  (`k_heading_track` × heading lag) feeds the turn rate `r_d`, and `phi_d` follows `r_d`.

**Candidate loop** (to verify): roll-in drops the nose → sink → collective up → nose up (1.4 s
later) → climb rate → collective down → nose down → sink … Collective in a break chases the
measured vertical acceleration: `a_u_d` is released to 0 (`(1 − break_release) × …`), but the
collective law still runs `c_dot = k_collective × (a_u_d − a_u)`, so "release" means "hold
vertical speed", not "leave the collective alone". The lift feed-forward `u_c_ff` also follows
`r_d`, which swings with the heading-track term. The higher the speed, the stronger the
pitch → sink link, which fits 224 km/h ringing more than 189 km/h did.

**Right vs left:** the left break at the same speed shows one small cycle (±4°), sideslip
±2°. The right break adds a large sideslip/yaw-rate swing. Same law both ways, so the
difference comes from the aircraft (torque, collective → yaw). Not explained yet.

**Card note:** both breaks were flown at ~225 km/h, not the card's ~190 km/h.

## Sortie 7 — user's words, verbatim

Logs: `docs/acceptance/logs-2026-11-30/s7-aircraft_layer_debug.log`,
`s7-aircraft_layer_flight_trace.log` (one Export session, sim t = 0–266 s).

> Petrobrain feature/bl16-lift-vector-law @ 78d9c0cc
>
> SAU - seems to work on first flight. If mission resets, need to restart body layer for SAU
> toggling to work. Should not need to restart body layer.
>
> Hover - FAIL. slowing to 30 km/h causes descend. When slowing down right pedal is added too
> slowly -> left yaw for a while. Pedal response seems way too slow in slow flight. Did not test
> hover since 30 km/h already induced descent.

## Reading, sortie 7 (main loop, before exploring)

**1. Descent at 30 km/h: a phantom pedal stop at about half the real travel (strong evidence).**
Twice (t=147–169 and t=253–266) at 30 km/h: sink −2.6 m/s, `h_ref` following the aircraft
down (172 → 117 m), collective frozen at 0.31, `pedal_binding` true. No speed-up. The numbers
at t=160:

| quantity | value | domain |
|---|---|---|
| law pedal `pedal_total` | 0.306 | law (pre-bias) |
| write `out_pedals` | 0.628 | write = law + bias |
| arg 1103 | −0.306 → `p_meas = SIGN.pedals × arg` = **0.306** | arg |
| learnt write bias | 0.322 | — |
| ceiling seed (stops off, measured on the arg) | 0.678 | arg |

`p_meas` equals the law pedal, not the write: `learn_write_bias` defines `bias = written −
SIGN × arg`, so the arg domain is the law domain. The 2026-11-28 "Pedal-ceiling domain
correction" (`plan.md`) assumed the opposite ("the ceiling is measured at the arg, i.e. after
the bias") and adds the bias a second time:

- the near-ceiling test uses `pedal_total + bias` = 0.628 against 0.678 − 0.05 = 0.628, so
  "near the ceiling" is true at 45 % of the real travel;
- `pedal_margin_frac` reads 7 % when the real margin is 55 %;
- the integrator clamp is `ceiling − bias` = 0.358 in the law domain, when the reachable
  ceiling is 0.678 (write 1.0 − bias 0.32 = 0.68, which is also why the stops-off pin reads
  −0.678 on the arg).

So the ease holds collective down to keep the pedal on a stop that is not there, and he sinks.
The speed-up trigger needs margin ≤ 2 %, the phantom reads 7 %, so it never fires. This
probably also explains sortie 3's C1 failure.

**2. Left yaw while slowing (100 → 55 km/h, t=100–117).** Yaw rate −0.5 to −2.8 °/s for ~13 s
while the heading loop's `r_d` asks +1 to +6.7 °/s to the right. Sideslip (`aoss`) grows to
38°. The ball stays centred. The pedal integrator `t_y` climbs only −0.34 → +0.27 in 15 s
(~0.04 /s). It is not at its clamp (0.358), so this is a separate defect from 1: in
transition the yaw channel follows the ball, and the heading demand reaches the pedal only
weakly (`(1 − lambda)` weighting and `turn_coord_pedal`).

**3. SAU after a mission restart.** Debug log: the first take after the mission started
(t=11.1) sent **no** SAU switch commands. The hand-back at t=26.1 sent 3005 press/release and
then 3001 press, with no release. Then a body-layer restart (`flight reset epoch`, 10:36:54).
After that, every take and hand-back sent all channels, pressed and released. So body-layer
keeps state across a mission restart that stops the SAU sequence, and a sequence can stall
mid-way with a button held down.

## Sortie 8 — user's words, verbatim

Logs: `docs/acceptance/logs-2026-11-30/s8-aircraft_layer_debug.log`,
`s8-aircraft_layer_flight_trace.log` (one Export session after another mission restart,
sim t = 0–270 s; the user's words arrived before the logs, as "climb/descent logs").

> Climb and descend - FAIL
>
> * collective response is very very slow leading to significant overshoot and oscillating
>   correction
> * at end of flight 80 km/h descend from 300 m AGL to 200 m AGL, got only 1-2 m/s descend. That
>   is much too slow, it takes forever to reach desired alt. 80 km/h is not hover speed, not
>   vortex ring territory yet either.

## Reading, sortie 8 (main loop, before exploring)

- **The SAU take after this mission restart worked** (10:45:09: all four channels and the stops
  pressed and released) without a body-layer restart. Body-layer's epoch did not change. So the
  sortie-7 failure is not "every mission restart"; whatever differs between the two is for the
  SAU debugger.
- **Climbs and descents at ~150 km/h (t=21–175) overshoot by tens of metres and swing back.**
  The first climb (t=21.6) runs `h_ref` 128 → 265 m, then back down to ~186 m, then up again
  (216), a ~60 s swing. Later moves show the same pattern. `w_ref` reaches ±11 m/s.
  Collective moves at only ~0.05–0.1 per second: `u_c_rate ≈ k_collective (0.08) × (a_u_d −
  a_u)`, and `a_u` lags `a_u_d` by about half. Climb rate lags the reference by ~2 s.
- **Descent at 80 km/h (t=235–270): `w_ref` is −2 m/s and decays in proportion to the height
  still to go** (about `err / 46 s`). That is a first-order creep, not a capped descent rate.
  At 85 km/h IAS the vortex-ring limit (4 m/s, applied only below its IAS threshold) should not
  be what binds. Not explained yet.

## Sortie 9 — reference flight, hand-flown by the user (mode off)

Logs: `docs/acceptance/logs-2026-11-30/s9-ref-aircraft_layer_debug.log`,
`s9-ref-aircraft_layer_flight_trace.log`. The trace holds four Export sessions (sim clock
resets); the first three are near-identical (same flight replayed), so the reading uses the first
(t = 0–320 s). Stick/pedal/collective positions are the cockpit args: `a1100` pitch stick
(negative = forward), `a1101` roll stick, `a1102` collective (law domain, + = up), `a1103` pedal
arg (negative = right pedal, `p_meas = −arg`).

User, verbatim:

> Reference logs of me hand flying.
>
> * SAU off, so a bit wobbly on my side
>
> first, 150 km/h, sharp collective increase and decrease while holding cyclic and pedals still.
> This shows what the aircraft naturally tends to do when collective is rapidly (or not rapidly,
> then just calmer effects) chnged.
>
> Then same at about 220 km/h.
>
> Then with proper (if a bit wobbly on my part) flight controlling:
>
> * accelerating ~200 to ~230 km/h
> * decelerating ~230 to ~200 km/h
> * break turns left and right as I'd fly them

## Reading, sortie 9 (main loop)

**What collective alone does, stick and pedals held** (t=12.1 at 150 km/h, t=110.5 at 227 km/h;
collective ~0.05 → ~0.95 in under 1 s, held ~2 s, then lowered):

| | 150 km/h | 227 km/h |
|---|---|---|
| yaw | nose **left** at once (−2.8 °/s at 0.1 s, −10.6 °/s at 2.5 s) | nose left at once (−4.2 °/s) |
| pitch | nose **up**, rate +5 °/s at 0.6 s, +10 °/s at 1.6 s; 0 → +26° in 4 s | nose up, +11 °/s at 0.5 s, +31 °/s at 2 s; −3 → +45° in 3 s |
| roll | **left**, starts ~1 s late, −18 °/s at 2.5 s; to −33° | left, ~1 s late, −8 °/s |
| speed | 148 → 102 km/h in 4 s | 227 → 128 km/h in 6 s |

Lowering the collective does the mirror image: nose down, roll right, yaw right. **Collective →
pitch roughly triples from 150 to 227 km/h.** This is the coupling the sortie-6 break wobble rides
on: Petrovich's collective swung 0 ↔ 0.5 at 225 km/h.

**How the pilot changes speed** (t=175–199):
- Accelerating 207 → 241 km/h: collective to full (+0.97) **and, at the same moment, stick forward
  ~0.3 and right pedal ~0.35** (pedal arg 0.09 → −0.26). Nose −2 → −11°, yaw within ±2 °/s.
- Decelerating 241 → 221 km/h: collective down to −0.94 (Δ −1.9) with **left pedal fed in together**
  (arg −0.26 → +0.42, ~0.35 per unit collective). Nose up to +10°.
- So pedal and stick go in **with** the collective, not after the nose moves: about 0.35 pedal and
  0.3 forward stick per unit collective at ~210 km/h.

**How the pilot flies a break** (right t=258.7 at 229 km/h, left t=301 at 222 km/h):

| | right | left |
|---|---|---|
| roll-in | 0 → 50° in ~1.5 s | 0 → −64° in ~1.5 s |
| collective | **lowered** 0.35 → −0.38 over ~3 s, then **held** | **lowered** 0.39 → 0.0, then **held** |
| pedal | right, arg −0.20 | left, arg up to +0.72 |
| pitch | −4 → −14°, one slow swing, no wobble | −5 → −12°, one slow swing, no wobble |
| sink | to −13 m/s, accepted | to −12 m/s, accepted |
| speed | 229 → 211 km/h | held ~223 km/h |
| roll-out | collective back up to ~0.6 | collective back up to ~0.5 |

**The pilot lowers the collective at roll-in and leaves it there; Petrovich raises it and keeps
working it.** Petrovich's break adds lift feed-forward for the bank (`u_c_ff` from `1/cos`), and
its collective chases the vertical acceleration through the turn. Collective swings 0 ↔ 0.5, and
at 225 km/h that swings the nose ±13°. The pilot's set-and-hold collective, with the nose allowed
to drop ~8° and ~12 m/s sink, gives one slow pitch swing and no wobble.

## Sortie 10 — second reference flight, hand-flown by the user (SAU off)

Logs (user put them in the root checkout's gitignored `body-layer/logs/`; copied here):
`docs/acceptance/logs-2026-11-30/reference_log_player_flight_2026-11-30-12-14.aircraft_layer_debug.log`
and `...aircraft_layer_flight_trace.log` (two Export sessions; the second runs t = 0–770 s). The
user's message named the files `...2026-11-20-12-14.*`; the files on disk are `...2026-11-30-12-14.*`.

User, verbatim:

> More reference logs. Me hand flying, SAU off.
>
> Log files body-layer/logs/reference_log_player_flight_2026-11-20-12-14.*
>
> T+mm:ss is mission start time plus. Approximate times, not to exact second.
>
> * T+1:00 left break at 150 km/h with altitude to spare
> * T+1:55 right brak at 150 km/h, low altitude cannot sink much
> * T+2:25 left break at low alt. I sank a bit too much at the end.
> * T+2:40 climb at 200 km/h
> * T+2:55 right break with alt to spare, ~200 km/h
> * T+3:30 left break, low alt, 200 km/h
> * T+3:52 right break, low alt, 220 km/h
> * T+4:10 fast climb, sacrificing speed for alt
> * T+4:45 slow down to 100 km/h
> * T+5:05 left break with alt to spare from 110 km/h
>    * accelerated to 170 km/h, which is what I'd do in escape manouvre, but let's not build that.
> * T+5:40 right break and acceleration with alt to spare
> * T+6:10-7:45 deceleration, descent to very low alt, transition to hover
> * T+7:50 hover right turn
> * T+8:05 hover left turn
> * T+9:30-10:10 bad and wobbly fying, ignore
> * T+10:10 hover translate right
> * T+10:22 hover translate left
> * T+10:50 hover translate back
> * T+11:10 acceleration from hover to 140 km/h, then fast acceleration to 200 km/h
> * T+11:45 normal turn left
> * T+12:15 climb to ~350 m AGL while maintaining speed
> * T+12:55 descent while maintaining speed
> * T+13:25 normal turn right at fast speed
>
> Breaks are normally flown when breaking off an attack run, therefore at higher speeds >= 200
> km/h. Possibly at slower speeds as well, but not below 100 km/h.
>
> I normally fly with SAU on. Especially  my hover is wobbly without SAU.
>
> The Mi-24 is made to fly fast. Normal speed is >=200 km/h. Fast cruise about 280 km/h. 100-200
> km/h is mostly when intentionally flying slower to observe what is ahead and not run headfirst
> into danger. Approach to landing and such are slow as well, but Petrovich need to fly approaches
> or landings.

Main-loop notes, before analysis:
- **Speed bands, from the user:** normal ≥ 200 km/h, fast cruise ~280 km/h, 100–200 km/h is
  deliberate slow observation flight, breaks at ≥ 200 km/h (possibly slower, never below 100).
- **Approaches and landings are out of scope for Petrovich.** The sentence *"but Petrovich need
  to fly approaches or landings"* was ambiguous; user, verbatim, correction: *""but Petrovich need
  to fly approaches or landings." correction: *need not*"*.
- **Escape acceleration after a break:** user, *"let's not build that"*.

**Hover data is guidance, not noise** (user, verbatim, 2026-11-30, after the investigator called the
sortie-10 hover section low-confidence and unusable for sizing):

> I think that my hover data could be valueble information for what control inputs are needed to
> maintain hover, as well as how I fly the hover heading turns. My control inputs are a bit erratic
> that is true, but they do present a guideline of what is needed, even if it should be smoother
> (as it is with SAU) when Petrovich flies.

So: read the hover block for the **inputs needed** (trim levels and how they move in a hover turn),
smoothed, and use them as guidelines for Petrovich's hover, who should fly it smoother.

**Leaving the hover needs full right pedal** (user, verbatim, 2026-11-30, on the v3 diagrams):

> Acceleration from hover - this is case where collective is raised and therefore more torque is
> created. Full right pedal is often needed and must be available to Petrovich.

Taken into the plan as the "F-addendum": the speed-pedal term applies on slowing only, and nothing
in the law may stop right pedal short of the real stop during a departure.

## Sortie 11 — "Fly it like the pilot" card (2026-11-30 evening)

Card https://claude.ai/artifact/L9SrmFg2e8ixSCM4yGN1fm v2, branch `feature/bl16-lift-vector-law`
(tip `6f1e68a1` or later). Logs: `logs-2026-11-30/s11-aircraft_layer_debug.log`,
`s11-aircraft_layer_flight_trace.log`.

User, verbatim:

> Only a couple of problems remain
>
> * SAU after mission restart/new mission - if body layer is not restarted SAU off/on does not work
> * climbs tend to overshoot by quite a lot (50-100m)
> * Accelerating and decelerating tends to cause pitch oscillation. Much more pronounced oscillation
>   when simultanously in climb or descend
>
> Breaks, turns, hover, slow speed descend - PASS.

Main-loop reading, before analysis:
- **Passed:** blocks A–D (breaks, turns), G/H/J (slowing, hover), E2 (slow descent).
- **K failed again:** SAU after a mission restart. The blind-write fix (`886efa6a`) did not
  close it. A new mission fails the same way.
- **E failed:** a 50–100 m climb overshoot is beyond the 10 % rule at any height in the
  50–800 m envelope.
- **F failed:** pitch oscillates on speed changes, worse when combined with a climb or descent.

User, verbatim, same evening: *"M3 has not been tested, that remains open"*. M3 is the terrain
floor and look-ahead (built 2026-11-28). It was not flown on sortie 11 (flat ground), so it stays
`#needs-flight`. Its passes on this card do not cover terrain.

User, verbatim, later the same evening: *"M3 - PASS"*. M3 (terrain floor and look-ahead) has now
been flown and passed, which closes the `#needs-flight` noted just above. No logs came with it.

**SAU restart evidence (user, 2026-11-30 evening, body-layer terminal, verbatim excerpts).** User:
*"just restarted mission"*, and *"also, if I stay in the mission start dialog longer without
clicking Start in DCS"*. Each mission restart, with body-layer still running, printed:

```
mission (re)start detected (sequence 4 -> 5) -- resetting belief/mission memory
watched-args feed unavailable -- collector older than this body-layer?
BL-B124: mission date/clock unreadable for 5.1s -- forcing Petrovich's ambient light factor to full dark ...
```

After lingering in the start dialog it also printed:

```
mission-start resolving window hit its 30s fallback with no fresh t_sim (baseline=24.902) -- firing MISSION_START anyway, but dropping the MISSION_START_IN_AIR check ...
```

Main-loop reading: "watched-args feed unavailable" appears at every restart, so it is a candidate
for a latched state that only a body-layer restart clears. Passed to the SAU debugger.

**Terrain-following deadband (user, 2026-11-30 evening, verbatim):**

> for terrain following, apply the 10% rule. If terrain elevation change affects desired AGL by
> <=10%, ignore it. When the effect passes 10%, then climb/descend to match the desired alt. Since
> terrain is not completely flat, this should be smoothed out with the probe ahead behaviour,
> trying to maintain set AGL, but up to 10% temporary deviation is allowed.
>
> I'll fly the test first, wait for results before building terrain following change

Recorded in the plan, "Altitude tolerance". Not built until the sortie-12 results are in.

## Sortie 12 — sortie-11 fixes card (2026-11-30, late evening)

Card https://claude.ai/artifact/44x7yTUvo3385XV6uXofep, branch `feature/bl16-lift-vector-law`
(tip `0f8f9133` or later). First logs: `logs-2026-11-30/s12a-aircraft_layer_flight_trace.log`,
`s12a-aircraft_layer_debug.log`.

User, verbatim:

> plain speed changes:
> 150 to 250 - OK
> 250 to 150 - initial pitch up is too strong
>
> One thing I may not have realized to specify: speeds (except hover) are IAS, not TAS or ground
> speed.
>
> More logs and observations follow...

Main-loop note: on sortie 11 the speed loop settled with ground speed on the target (v_ref 250,
vg 253, IAS 240), so mode 1 holds **ground speed**, not IAS. Per the user, commanded speeds are
IAS, except in hover.

**Sortie 12, part 2** (logs `logs-2026-11-30/s12b-aircraft_layer_flight_trace.log`,
`s12b-aircraft_layer_debug.log`). User, verbatim:

> Climb to 300 m
>
> * slight overshoot, but acceptable
>
> * on arresting climb, pedal reacts too slow -> right yaw and left bank are induced
>
>
> Descend to 100 m
>
> * collective drop to minimum for several seconds. That gets us a really fast descend rate (too
>   fast). But arresting such a descend rate takes time and altitude. Raising collective, engine
>   spool up, aircraft momentum. Result is bad overshoot. In normal flight descend rate should be
>   capped to something sensible that can be easily recovered from. Definately not more than
>   10 m/s.
>
>
> Accel/decel while climbing/descending next...

User direction, part 1, also in force: *"don't debug/fix yes, wait for all my observations"*.

**Sortie 12, part 3** (logs `logs-2026-11-30/s12c-aircraft_layer_flight_trace.log`,
`s12c-aircraft_layer_debug.log`). User, verbatim:

> SAU fix works - PASS
>
> Climb to 500, accel to 250
>
> * Climb goes ok
> * There's initial nose drop for accel, but then it resets near 0 pitch
> * Practically no accel until alt reached
> * expected: acceleration to 250 while climbing
>
>
> Climb to 500, decel to 130 - fairly ok
>
> descend 500 to 300 and accel to 200 km/h
>
> * again, accel stops like with climb
>
>
> descend from 300 to 200
>
> * starts with weird nose push and slight wobble
>
>
> climbing 500, almost there, set alt 300 -> loss of control. Did recover, but no good.

**Sortie 12 summary (main loop):**
- PASS: SAU after a mission restart; 150 → 250 km/h; climb overshoot (slight, acceptable); climb
  plus decel to 130 (fairly OK).
- Open:
  1. 250 → 150: initial pitch-up too strong.
  2. Climb level-off: pedal too slow, giving right yaw and left bank.
  3. Descent: collective to minimum for seconds, sink too fast, then a bad overshoot. Cap the
     routine descent at ≤ 10 m/s.
  4. Accel during a climb or descent: the nose drops, then resets to ~0, and there is almost no
     acceleration until the altitude is reached. Expected: accelerate while climbing.
  5. Descent 300 → 200: an odd nose push and a slight wobble at the start.
  6. **Loss of control**: a goal reversal near the top of a climb (climbing to 500, almost there,
     set 300). Recovered.
  7. Commanded speeds are IAS (except hover); the law appears to hold ground speed.

**Explore answers (user, verbatim, after sortie 12):**

On accelerating while climbing (Q: when power can't give both, which gives first?):

> in terrain avoidace case, yes. But there was no terrain to avoid here. In normal flight law,
> both. It's a balance of course, you can't have max climb and max acceleration, but you can have
> good climb and good acceleration at the same time. Max is not the point, balance is and reaching
> derired values.

On the routine descent rate (Q: what rate would you fly for a 200 m descent at 200 km/h?):

> I have to measure it, I'll come back with a number.

On how to approach it:

> Now, it's very important to get the control law for Mode 1 correct. Use a more capable model,
> Opus, or even Fable if you judge it worth it.

Main-loop reading:
- Trading speed for climb (the M3 power governor) is for terrain avoidance only, a protective
  need. In routine flight, climb and speed change share the power in a balance aimed at reaching
  both commanded values.
- The descent cap is ≤ 10 m/s, from part 2. The typical routine rate is pending the user's
  measurement.

**Routine descent rate, measured (user, verbatim):** *"descend rate - I fly about 8-10 m/s at 200 km/h.
That's about 30% of collective that I use."* So the routine descent at 200 km/h is 8–10 m/s, with
the collective held at about 30 %, not dropped to minimum (sortie 12: Petrovich went to minimum
for seconds). The 10 m/s ceiling stands. "30 %" is taken as the collective lever position; the
debugger is to confirm its mapping to `u_c`.

**Collective scale (user, verbatim):** *"For me collective goes from min to max, so 0-100%. The actual
values seem to be -1..+1, so 30% would be -1+0.3*2"*. So 30 % lever = **−0.4** on the −1..+1 axis
(min = −1, max = +1). Which internal value carries that sign (the arg-1102 readback, the law's
`u_c` or the command write; the take log shows the command and arg with opposite signs) is for
the debugger to confirm.

**Routine descent rate, scope (user, verbatim, on the diagnosis's "8 m/s at ≥ 200 km/h"):**

> 8 m/s at 200 km/h and above -> 8 m/s *in general* unless slow speed regime rules override it.
> Break turn is allowed to break this rule momentarily.

So: routine sink target **8 m/s at every speed**, unless the slow-speed rules (VRS: 4 m/s to
25 km/h IAS, 2 m/s below) set a lower limit. A break may exceed it momentarily. The 10 m/s hard
ceiling stands for routine flight. Protective needs keep their own rank.

## Sortie 13 — safety fixes card (2026-12-01)

Card https://claude.ai/artifact/DoctrbonDNRc9o5G361A7v, branch `feature/bl16-lift-vector-law`
(tip `64ae8c01` or later). User, verbatim:

> # safety fixes flight
>
> R - OK
> D - from 500 m to 300 m
>
> * peak sink ~15 m/s
> * overshot to ~40 m AGL
>
> L - climb settles decently on altitude. There is some right yaw, though.
> B - breaks still OK

Main-loop reading:
- R (the goal reversal, the loss-of-control case): PASS. B (breaks): PASS.
- D: peak sink ~15 m/s. This is the expected gap until the design batch's 8 m/s band.
- "Overshot to ~40 m AGL" is ambiguous: 40 m below 300, or down to 40 m AGL. Asked.
- L: settles on altitude; the right yaw at level-off remains (design batch item 4, pedal slope).

**Answer on the descent overshoot (user, verbatim):** *"all the to 40 m above ground, when target was
300 m AGL. I no longer have the logs and I could not reproduce it. Subsequent flight did get
arrested around 300 m with not bad overshoot. Let's file this as single occurence and come back if
it happens again. Ignore if it does not."* Filed as `[[BL-B148]]` (watch item, deferred).

**Routine climb rate (user, verbatim, 2026-12-01):** *"Last I checked, I climbed at 8-10 m/s at
~220 km/h. You can use that as general guideline."* Recorded against U34 in the plan.


## Sortie 14 (2026-12-01): design batch + review fixes + U42–U44

Card: https://claude.ai/artifact/6xnoFn2Ud4N6PtXSwTWCnG (v2), branch `feature/bl16-lift-vector-law`.
Logs (gitignored): `docs/acceptance/logs-2026-12-01/s14a-*`.

**Part 1 (user, verbatim):** *"The slower the speed the more descend overshoots. Should start
leveling off a bit sooner."*

**Part 2 (user, verbatim; logs `s14b-*`):** *"Accelerating bounces pitch up and down"*

**Part 3 (user, verbatim; logs `s14c-*`):** *"right break gets into pitch wobble"*

Main-loop reading of part 3: right break pitch −13° … +12° with a collective 0.96 → −0.24 step;
left break calm. Both breaks lost ~100 m from 300; after each, the altitude goal became the
height reached (~205 m). Asked about both.

**Answers (user, verbatim):** *"1 - acceptable 2 - that is ok"* — ~100 m lost in a break is
acceptable; the goal staying at the post-break height is fine. *"I'll check the terrain rule
still"* — block H to follow.

**Part 4 (user, verbatim):** *"H - PASS"* — terrain 10 % rule (block H) passes in DCS, despite the
review's toy-plant finding 2 (late early-climb on a slope).

**Sortie 14 summary, main loop:** open from this sortie: (1) slow-speed descent overshoot, 15 % at
100 km/h vs 7 % at 220 (part 1); (2) pitch bounce while accelerating, `accel_scale` toggling
1.0 ↔ 0.2 with the collective on its stop (part 2); (3) right-break pitch wobble with a collective
step (part 3). Passed: H, sink band ≤ 8.8 m/s, lever floor held.

**Terrain early climb (review finding 2), user, verbatim:** *"terrain late climb - just in time
climb to anticipated alt worked well before, I'd like it to work again. The "late climb" was okay
for testing H, but should be fixed."* — finding 2 stays a fix before DoD. The reference behaviour is
the "just in time" climb to the anticipated altitude that passed M3 (law at `6f77c712`, before the
`a_ref_h >= 0` gate of `8014631a`).

**Pitch bounce while accelerating (part 2) — decisions.** Asked: (1) start easing the climb/speed
power share at 0.8 of collective travel (recommended; from the user's own "climb with collective at
0.8–0.9"); (2) lower routine acceleration from 2 m/s² to about 1.3–1.5 m/s², what the aircraft
delivered level in DCS (~1.3), for a gentler nose (recommended). User, verbatim, 2026-12-01:
*"as recommeded"*. Recorded as plan U46 (0.8 soft start) and U47 (routine acceleration 1.4 m/s²,
the middle of the recommended range).


## Sortie 15 (2026-12-01 evening): sortie-14 fixes and design pass

Card: https://claude.ai/artifact/PQft9fHSAXu9wtDBuLUCUL, branch `feature/bl16-lift-vector-law`
(tip `2e8af08d`). Logs (gitignored): `docs/acceptance/logs-2026-12-01/s15a-*`.

**User, verbatim:** *"Breaks at fast speed fail (log files). Create a backlog item about that, to be
fixed after BL-16 merges."* Then: *"queue the item after all the other tasks that are already
queued"*. Filed as `[[BL-B150]]`, which carries the log reading. Not diagnosed: deferred by the user.

**Rest of the card (user, verbatim):** *"Except for the break turns, all other checks PASS.
BTW, I managed to land and take off by issuing speed and altitude commands to Petrivich, that is
pretty impresive."* So H2 (early terrain climb), S1 (slow descent), S2 (speed changes), S4
("altitude 50"), S5 (late ridge, climb toward a ridge) and W (`w_tf` on flat ground): PASS. S3
breaks: FAIL at fast speed (`[[BL-B150]]`). Unplanned: a landing and a take-off flown through speed
and altitude commands alone. Then: *"Next, DoD on BL-16."*
