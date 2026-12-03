# BL-16 mode 1 lift-vector law — explore notes

The user's founding words for this law are on `feature/bl16-desired-state-s34`,
`plans/flight-desired-state/explore-notes.md` ("Mode 1 control principles", the "lift vector can
never be known, only steered" note, "raw telemetry, what a pilot feels") and in
`body-layer/ROADMAP/BL-16.md` (lift-vector item, per-aircraft profile, rotor direction). Goal check:
`alignment.md` (this directory). Telemetry recon:
`aircraft-layer/research/2026-11-20-motion-telemetry-frames.md`.

## Answers to the goal check's questions (user, 2026-11-20, verbatim)

> 1 - remove the limit. Any speed. What does not work, I will bring back and we fix.
> 2 - speed
> 3 - it is usually ON. I'll write more about that in a moment.
> 4 - north/east velocity ?? If you mean that telemetry of x,y,z and a running delta on them would
>     allow calculation of position delta -> speed -> acceleration in 3D. That is approved.
> 5 - nose heading
> 6 - deliberate extra in hard turns

Settled:
- **Q1:** no minimum speed for the law; hover and low speed are in scope. The 80 km/h IAS hand-back
  goes. What fails in flight the user brings back and it gets fixed then.
- **Q2:** in an ordinary turn at the rotor limits, **speed gives first** (turn rate and altitude
  are kept as long as possible). Breaks keep the earlier answer: height gives within its 100 m
  budget.
- **Q3:** the SAU is usually on at handover; more from the user to follow.
- **Q4:** derive the 3D trajectory from the aircraft's own world position (x, y, z) over time:
  position delta → velocity → acceleration, world frame. This sidesteps the unconfirmed
  `LoGetVectorVelocity` horizontal axes; no separate probe is needed for them. The felt-load reading
  (`LoGetAccelerationUnits`) still serves lift length and coordination (goal check finding 1).
- **Q5:** hold nose heading in crosswind (drift with the wind), not ground track.
- **Q6:** in hard turns and breaks, a deliberate extra pedal into the turn beyond ball-centred; in
  ordinary flight the pedal centres the ball.

## Staging (user, 2026-11-20, verbatim)

> plan lift vector 1st stage without SAU. Go ahead with architecht.
> 2nd stage will use SAU.

So the first lift-vector stage neither uses nor depends on the SAU; using the SAU (usually on at
handover, Q3) is a second stage, planned once the user's SAU notes arrive.

## SAU in mode 1 (user, 2026-11-20, verbatim)

> # SAU in mode 1
>
> SAU has pitch, bank and heading stabilization channels. Each can be turned on/off by pilot (or
> Petrobrain regardless of seat).
> Mode 1 must work without SAU, but it can use SAU and can toggle channels on/off as needed. On
> handover to player (mode off), set pitch, bank and heading channels ON.
>
> ## What SAU does
>
> Each channel stabilizes flight on that axis: pitch, bank, yaw.
> When channel is turned on or trimmer is pressed, SAU then tries to stabilize the pitch/bank/heading
> value of that moment.
> SAU works by inducing "corrections" on pitch, bank, yaw controls. Not the cyclic axis, but Mi-24
> hydraulics. The effect is limited and player (or Petrobarin) control input will override it
> easily, but it does help stabilize attitude.
> Pressing cyclic trim button (DCS: 'Trim Button - press') resets the SAU pitch and bank channels to
> hold current pitch and bank on trim button release. While trim button is pressed, SAU does not
> stabilize the channel.
> Similarly for heading channel and pedals trim button (DCS: 'Pedals Microswitch, button - ON').
>
> ## SAU channels
>
> 'H' - heading
> 'K' - bank
> 'T' - pitch
> 'B' - adjustable stops cahnnel. Just keep it turned ON, needs no other actions. Affects pedals to
> tail rotor force stabilization.
>
> ## Using SAU and trim
>
> SAU is used to help maintain and stabilize current attitude (pitch and bank channels) and/or
> heading (heading channel).
> How I use it:
> - in stable flight, press trim to reset SAU to current attitude value, then SAU stabilizes
>   aircraft without need for player (or Petrovich) to do constant small cyclic adjustments. Same
>   thing for pedals trim and heading.
> - when changing attitude or heading, press and hold trim (cyclic trim for attitude change and/or
>   pedal trim for heading change) during the change. When stabilized on the desired
>   attitude/heading, release trim. Then SAU stabilizes to new attitude/heading.
> - Heading channel may disconnect automatically if aircraft turns too far for the heading it was
>   set on. Petrobarin can turn the channel back ON.
> - If rotor rpm drops too much -> generator drops -> loss of electrical power until rotor rpm rises
>   and generator trips back on. Loss of electrical power caues SAU channels to go OFF. Petrobrain ok
>   to turn back ON. This is s special case and would first need detection of loss of generators.
>   Defer.
>
> Not all helicotpers have SAU or similar system. Therefore mode 1 must work with and without SAU.
> In case of Mi-24 (and Mi-8) SAU is available and can be used.

Main-loop reading:
- **Handover rule, independent of the law:** whenever mode 1 hands the controls to the player
  (mode off), switch SAU H, K and T ON (and B ON). This doesn't wait for SAU stage 2; it fits the
  existing effector-sequence mechanism (a sequence file on a handover-to-player trigger). Any
  trigger that already exists for it should be reused.
- **B (adjustable stops):** always ON, no other action. **Superseded 2026-11-28:** B is the
  **altitude** channel (user: *"B is altitude channel"*); off on take, left off at hand-back. The
  adjustable stops are SPUU-52 (device 19), switched ON by `seat-pilot.md`
  (`docs/acceptance/2026-11-28-sortie-feedback.md`, `aircraft-layer/research/2026-11-28-mi24p-pedal-stops.md`).
- **Stage 2 (using the SAU):** an aircraft-specific helper behind the per-aircraft profile (the
  Mi-24/Mi-8 have it, others don't). The law runs with it off and may switch channels and hold or
  release trim: trim held during an attitude or heading change, released once stable, so the SAU
  holds the new value. The heading channel can drop out on a large turn; Petrovich may switch it
  back on. Detecting and recovering from a generator drop is deferred.

SAU effectors (user, verbatim): *"In @body-layer/config/sequences/mi-24p/switch-reference.md there
are SAU-H-* SAU-K-* SAU-T-* and SAU-B-* , those are the effectors."*

## Answers to the plan's U1–U7 (user, 2026-11-20, verbatim)

> "filtered felt load" -> consider just using raw velocity and acceleration. No need to model how
> pilot would feel it. For flight control, code is allowed to know and act on raw telemetry data.
> Deltas probably need to be a running average to filter out vibration.
>
> Q1 - LV-1
> Q2 - yes. Minimun value on pitot based airspeed indicator is 50 km/h. Doppler based speed
> indicator has up to 45 km/h forward, up to 25 km/h back, left, right. Doppler speed is ground
> speed. There is also doppler vertical speed -10..+10 m/s. These are pilot instruments. Copilot
> does not have the doppler instrument, but does have pitot based airpeed and VSI. Regardless,
> Petrobarin is to use raw telemetry data to calculate speeds and accelerations and control inputs
> from that.
> Q3 - yes
> Q4 - yes, SAU after all this works without SAU
> Q5 - revert my idea about extra pedal. Just fly the slip ball.
> Q6 - yes
> Q7 - yes. I just tested DCS velocity is 3D, so sideways movement is reported as velocity. In all
> likelihood it is the 3D velocity vector length.

Settled:
- **No felt-load modelling.** The law steers on raw velocity and acceleration from telemetry,
  with deltas as running averages to filter vibration. `LoGetAccelerationUnits` is not needed as
  a "felt" channel. (This supersedes the plan's felt-load collective loop.)
- **U1:** remove the 80 km/h hand-back in **LV-1**, not LV-3.
- **U2:** yes: below 25 km/h "speed" is ground speed along the nose, blended to IAS above 50 km/h.
  Instruments for context: pitot IAS reads down to 50 km/h; the pilot's Doppler shows ground speed
  up to 45 km/h forward, 25 km/h back, left and right, plus Doppler vertical speed −10..+10 m/s (the
  copilot has only pitot IAS and VSI). The law uses raw telemetry regardless.
- **U3:** yes (ordinary turn: speed, then turn rate, then height; break: height, then speed, then
  turn rate).
- **U4:** SAU off on all LV cards; the SAU stage comes after the law works without it.
- **U5 reverted:** no deliberate extra pedal in hard turns or breaks. Pedals fly the slip ball,
  always. (Supersedes the goal-check Q6 answer.)
- **U6:** yes: a slow break turns more gently.
- **U7:** yes: use `LoGetVectorVelocity` if LV-0 confirms it matches the position deltas. User
  test: DCS's velocity is 3D (sideways movement shows), most likely the 3D vector's length.

## Slowing down (user, 2026-11-20, verbatim, on diagram 4's "1. speed gives: tilt back, trade speed for lift")

> Also needs less collective so that load on rotor blades decreaes. Rotor blade load is what causes
> both RPM drop and reatreating blade stall.
> Slowing down is always pitch back and also less collective.

So every deceleration (the "speed gives" step under limits, and any ordinary speed reduction) is
pitch back plus less collective, never pitch back alone. Blade load drives both rotor-RPM droop
and retreating-blade stall. Plan diagram 4 and "speed gives" amended.

## Diagrams approved (user, 2026-11-20)

Amended diagrams (after U1–U8 and the slowing-down note) shown as a throwaway artifact. User,
verbatim: *"diagrams ok, proceed"*. U8 answered *"no floor"* (plan.md). On the SAU: *"The DCS mi-24
PDF is the only source on the SAU we have. Not likely anything new there."* The user's own SAU
description above is the reference.

## LV-2 explore — breaks (2026-11-27)

Inputs put to the user: the fourth re-fly's break note (*"Break turn starts fine, but then nose rises
too much and bank smooths soon. Could fly breaks more agressively, it is an escape manouvre."*), the
plan's E5 target (60–80° bank, ≤ 100 m height loss), and the G limits from
`aircraft-layer/research/2026-11-27-mi24p-rotor-engine-limits.md` (1.8 G light / 1.5–1.6 G combat
above 200 km/h). Shown: level-turn bank and 180° time by G (1.5 G → 48°, 1.8 G → 56°, 2.0 G → 60°,
2.5 G → 66°; at 250 km/h a 180° takes 20 / 15 / 13 / 10 s), and that 70° bank at 1.8 G sinks
~3.8 m/s² and spends 100 m in ~7 s. Questions: G pulled and for how long; what "more aggressive"
means; what gives when it cannot be level; how a break ends.

User, verbatim:

> 1 - momentary overload accepted, I seem to go to about 2 G.
>
> 2 - with latest changes, roll-in is good, pull back is too much and causes too much nose up and
> resulting violent correction oscillation. So, less and smoother pull back than currently. Should
> not need much cyclic back, instead steep bank angle and some collective to get a fast turn rate.
>
> 3 - height gives first, as long as we're above 50 m AGL
>
> 4 - a break turn should be 90 degrees from the original heading. Or 180 in case of break away.
> Therefore, just set desired heading as usual and fly to it. The difference of break turn is faster
> turn rate, more aggressive manouvre to heading than normal turn.

Reading, for the LV-2 amendment:

- **G:** ~2 G momentarily in a break is accepted (above the 1.8 G reference); the reference limits
  still bound ordinary flight.
- **Shape:** roll-in already good. Less and smoother aft cyclic — the turn comes from steep bank plus
  some collective, not from pulling the nose. The current pull drives nose-up and a violent
  corrective oscillation.
- **What gives:** height first, down to 50 m AGL. (Plan had "within 100 m of entry, never below 40 m
  AGL" — the user's floor is 50 m and names no 100 m budget; the amendment must say which stands.)
- **Height budget, settled (user, verbatim, 2026-11-27):** *"In a break turn, we should not lose
  more than 100 m of altitude. The 50 m AGL is the safety floor below which we must not descend in a
  break."* Both stand: ≤ 100 m loss from entry, and never below 50 m AGL (replaces the plan's 40 m).
  The main loop's earlier reading ("50 m replaces both") was wrong.
- **End:** a break is an ordinary heading goal — entry +90° (break), +180° (break away) — flown with
  a faster turn rate and more aggressive capture than a normal turn. No separate end condition.
- **Roll-out overshoot, settled (user, verbatim, 2026-11-27):** *"break turn: overshoot is
  acceptable"* — the fix pass's ~5° (90° break) / ~7–10° (break away) single overshoot-and-settle
  stands; the card still asks for hunting or more than one correction to be reported.

## LV-3 explore (2026-11-27) — low speed and hover

Questions asked (main loop): (1) slowing through 80 → 60 km/h, what do your feet react to — ball,
nose movement, something else; lead or follow? Start the blend higher, or keep the ball loop and add
a damper for yaw the bank does not explain? (2) heading change at speed 0 — how fast, how soft?
(3) what a good stop from 150 to 0 looks like — nose-up, time, height? (4) drift at speed 0 with no
fixed-spot hold — acceptable for this stage? Context given: the sixth re-fly's 60 km/h left-yaw
runaway sits above the planned 25–50 km/h λ blend, where the plan keeps the pure forward law.

Answers (user, verbatim, 2026-11-27):

> 1 - nose moving sideways. Not the ball, but the yaw movement. I lead since I know more right pedal
> will be required. Start the blend higher. Would be a good idea to have some of that yaw based
> pedal in all flight, that's damped yaw oscillation that happens even when flying the ball.
>
> 2 - In hover, move calmly. Softer is better. But still not awfully slow, 45 degree turn can take
> some seconds, but not more than 10 s. Let's start by offsetting the pedals no more than 30% of
> pedal axis from the value where hover is stable.
>
> 3 - hold altitude, yes. Down to 80 km/h as implemented now. Below that, more gentle movements.
> It's not the pitch/bank angles themselves but how fast they change. Same for collective and
> pedals. While fast response may be needed to correct and stabilize, flight state changes should
> be more gradual than in fast flight. When changing collective pedals must also lead at the same
> time. In transitional lift and slower the need for collective and right pedal increases, but this
> can be done with the control law from vertical speed and yaw. In ground effect, very low AGL,
> rotor creates more lift, so less collective is needed. Again, control law can handle from
> telemetry data.
>
> 4 - this is acceptable

Reading, for the LV-3 amendment (main loop; each point to be confirmed where marked):

- **Yaw cue is nose movement, not the ball.** The pilot's feet answer the yaw *rate*. So:
  - **A yaw-rate damper in all flight**, on yaw the bank does not explain (`ψ̇` minus the
    coordinated-turn rate), alongside the ball loop. It damps the yaw oscillation seen "even when
    flying the ball". **Departs from plan F / finding 2** ("never a heading loop in forward
    flight"): a rate damper holds no heading, so the finding's reason (bank owns heading in forward
    flight) still stands; recorded as a deliberate change, not a reversal.
  - **The blend starts higher.** The user's own boundary in answer 3 is 80 km/h ("down to 80 km/h
    as implemented now"), so the reading is a λ blend from 80 down to 25 km/h (was 50 → 25). The
    60 km/h runaway then falls inside the blend.
  - **The pedal leads the collective, at the same moment** (answers 1 and 3). The existing
    collective-rate → pedal feed-forward (`k_pedal_from_collective_rate`) is that lead; the
    growing right-pedal need in transitional lift and below is left to the feedback loops (yaw rate,
    ball), per *"this can be done with the control law from vertical speed and yaw"* — no
    speed-scheduled pedal trim.
- **Hover heading change:** calm and soft, a 45° turn in no more than 10 s (≥ 4.5 °/s on average;
  a soft S-curve peaks higher). **Pedal authority: at most 30 % of the pedal axis away from the
  pedal value where the hover is stable** — a deflection bound around the learnt hover trim, not an
  absolute limit. *To confirm: 30 % of full stop-to-stop travel, or 30 % of centre-to-stop
  (`±0.3` in the command domain, −1…+1)?*
- **Below 80 km/h, slower rates of change, not smaller angles.** Above 80 km/h the current
  behaviour stands. Below it, the rate at which pitch, bank, collective and pedal *targets* change
  for a commanded change of flight state is lowered; the stabilising feedback may still act fast.
  In the law's terms: the shapers' rate/accel caps (and output rate limits for goal-driven moves)
  scale down below 80 km/h; the inner loops are not slowed. Height is held through the stop.
- **Transitional lift and ground effect need no model.** More collective and right pedal at low
  speed, less collective in ground effect — both left to the integrators on vertical acceleration
  and yaw, from telemetry (consistent with "feedback, not a model", 2026-10-26).
- **Drift at speed 0 accepted** for this stage; fixed-spot hold stays in BL-16 "Later — mode 1
  hover".

**Reading confirmed (user, verbatim, 2026-11-27):** *"looks good, go ahead. +-0.3 for the pedals,
we'll refine after testing if necessary"* — so: λ blend 80 → 25 km/h; a yaw-rate damper on
unexplained yaw at all speeds alongside the ball loop; pedal lead from the existing collective-rate
feed-forward, low-speed pedal need left to feedback; hover pedal bounded to **±0.3 in the command
domain (−1…+1) around the learnt hover-stable pedal value** (the existing absolute limits, right
+0.5, still apply on top); first cut, to be refined from the card.

## M4 SAU explore (2026-11-28)

Main loop opened with what was already on file (the 2026-11-20 "SAU in mode 1" section above, the
2026-10-26 addendum in `plans/flight-control/explore-notes.md`, M0-H unflown, the hand-back
sequence `controls-to-player.md` already built), a mock 90° turn with trim held through the change,
and five questions: (1) what the SAU should change in the cockpit when Petrovich flies; (2) take
with the channels as the player left them?; (3) trim held through a sustained turn, or trimmed in
the bank?; (4) does pedal movement release heading hold without the microswitch, given LV-3's yaw
damper moves the pedals constantly?; (5) lean on the SAU at hover?

Answers (user, verbatim, 2026-11-28):

> - " Trim: pressing trim stops the SAU holding while pressed, and on release it holds whatever
>   attitude or heading the aircraft has at that moment." -> Cyclic trim affects aircraft pitch and
>   bank channels, *not* heading channel. Pedal microswitch affects heading channel. On cyclic trim
>   release, SAU stabilizes (stabilize != hold, aerodynamics or cyclic movement overpowers SAU)
>   aircraft pitch and bank, not heading. On release of pedal microswitch SAU stabilizes current
>   heading. Each appropriate SAU channel must be ON, otherwise there is no stabilization of that
>   pitch/bank/heading.
>
> - "whether the SAU fights Petrovich's control writes" -> most likely yes. SAU fight Players
>   inputs too. Not by much, it will allow control movement to affect aircraft, but it stabilizes
>   the movements. SAU really is a stabilizer, not a full control autopilot.
>
> 1 - SAU adds a bit of stabilization that we don't then need to build in the control law.
> Alternative solution: when Petrovich has controls, turn off all SAU channels (not B) and when
> Player is handed conrols back, turn SAU channels back on.
> 2 - I normally fly with SAU on. On take, Petrovich can decide what SAU to use/not use. Do not
> assume any channel state set by Player.
> 3 - I stabilize pitch and bank and release trim -> SAU keeps the attitude stable. (Heading
> channel must be OFF or pedals microswitch pressed while turning.)
> 4 - I need to press the microswitch button (key 'Y' by default, I've mapped it to joystick
> button). It needs to be pressed for a moment while the SAU adjust, 1 s is enough. SAU heading
> hold might actually achieve that yaw dampening for us.
> 5 - There's hover mode in SAU, but holding 'well' is not certain at all.
>
> All this kinda leans towards option: not using SAU, since we have calculation based control law,
> not human moving stick.

Reading (main loop):

- **Corrections to the 2026-11-20 model:** cyclic trim re-references **pitch and bank only**;
  the pedal microswitch re-references **heading only** (pressed ~1 s, not by pedal movement). The
  SAU **stabilises, it does not hold** — aerodynamics or control movement overpower it. A channel
  stabilises nothing unless it is ON.
- **It fights control inputs, mildly** — the player's and, most likely, Petrovich's (M0-H's first
  question, answered from experience rather than a probe).
- **Direction, leaning: do not use the SAU in mode 1.** The law is computed, not a hand on a
  stick; the SAU's stabilisation duplicates what the law already does and mildly fights it. So:
  on take, switch **H, K, T OFF** (B stays ON); on hand-back, H, K, T ON (already built,
  `controls-to-player.md`). Never assume the channel state the player left.
- **Consequence for the LV cards:** the "switch SAU H, K, T off before every take" step becomes
  Petrovich's job once built.
- **Open, main loop's own concern, not the user's:** mode 2 (parked) flies through ED's AI, which
  is linked to the SAU device (`aircraft-layer/research/2026-10-31-mi24p-park-controls-ai-pilot.md`
  §2/§4, path (a) unresolved). The switch-off must apply to a **mode-1 take only**, including the
  unpark mode 2 → mode 1 take, and never while ED's AI is flying.

**Settled (user, verbatim, 2026-11-28):**

> M4 SAU
> 1 - yes, drop SAU usage from BL-16, build that handover SAU channels on/off as suggested.
> 2 - ED AI does *not* use SAU. Let ED AI do whatever it does with SAU, it may or may not flip
> switches. We're only concerned about Mode 1 and handing controls back to player from any mode.

So M4 is: **on entering mode 1** (voice take or unpark m2 → m1), SAU **H, K, T OFF**, B ON; **on
controls to the player from any mode**, H, K, T, B ON — already built (`controls-to-player.md`,
`controls_to_player_edge` covers `taking`/`m1`/`m2` → `off`). No SAU action on mode 2 entry; the law
never uses the SAU (no trim, no stage 2). The main loop's mode-2 concern above is answered: ED's AI
does not use the SAU.

**SAU switch timing (user, verbatim, 2026-11-28):** *"for the SAU channel on/off changes, do not
wait between them, just turn all on right away. (referring to the general rule of 1 s between
effector writes, this case is exception.)"* — applies to both the take-side (off) and hand-back
(on) SAU rows; the ~1 s default spacing stays for every other sequence.

## LV-3 diagram review corrections (user, verbatim, 2026-11-28)

> "speed = ground speed along the nose pedal owns heading, never bank" -> not "never bank".
> Countering cross wind requires bank. Sideways hover translate requires bank. Do not bank to turn
> to heading, use pedals, that is true.
> "pedal within +-0.3 of hover pedal" -> applies to commanded heading change. To maintain current
> heading in hover, any pedal settingn is allowed.

Carried into `plan.md` LV-3 sections C and E ("Corrected 2026-11-28").

## M3 terrain floor explore (2026-11-28)

**What was found first (main loop):** the AGL hold already follows the ground directly below (goal is
AGL, so rising ground lowers measured AGL and the law climbs), but nothing looks ahead. A spoken AGL
height is clamped at 40 m in body-layer (`flight_control.py` `FLOOR_AGL_M`). A barometric goal has no
floor outside a break (converted to AGL every frame, `flight_control.lua` ~L1104). The break floor is
50 m / ≤100 m loss (Decision 29 / LV-2 D). `LoGetRadarAltimeter` = `LoGetAltitudeAboveGroundLevel`
within 0.4 m over open ground (M0-A, `aircraft-layer/research/2026-11-18-bl16-m0-flight-axes-findings.md`);
forest/town never flown. `max_climb_vs_mps` 5.0 clamps the reference vertical speed both ways
(`flight_control.lua` L1133). Worked table shown: climb needed = speed × slope ahead; at 200 km/h a
10 % slope already needs 5.6 m/s. Old plan M3 (`plans/flight-control/plan.md` L3045) used only the
AGL trend × 5 s look-ahead.

`Export.LoGetAltitude` (always available) and `Export.LoGetHeightWithObjects` appear in
`aircraft-layer/research/reference/Sim_ControlAPI.md` L550–557 — signature and semantics unverified.

**User, verbatim:**

> - Allow player to command any altitude and then accept it.
> - the 40 m floor is especially for barometric mode, we don't want to fly to terrain
> - for radar alt, use the telemetry AGL
> - climb limit: no number limit, limit comes from available power. Fly the lift vector.
>
> 1 - climb early. Slow down a bit if necessary so that we can climb faster.
>
> 2 - yes, Petrovich should poll the terrain elevation ahead. Let's say 1 km ahead in 200 m steps.
> Even better, poll a rectangular shaped grid:1 km ahead of aircraft, 200 m to both sides. Slow poll
> rate is ok here.
>
> 3 - with what I said above, the 5 m/s limit is scrapped. But there's still aircraft limits to how
> fast we can climb. Speed gives first. The helicopter at full speed does not climb well, slowing
> down and pulling back on cyclic creates more lift. No need to say anything.
>
> 4 - 40 m from bare ground. My 40 m floor includes tree avoidance.
>
> 5 - one floor is better, use 50 m

**Readings (main loop, to confirm where marked):**

- The spoken-height clamp goes: "height 20" AGL is accepted and flown at 20 m.
- One terrain floor, **50 m above bare ground**, replacing both 40 m (`FLOOR_AGL_M`/`floor_agl_m`) and
  the break's separate 50 m. It exists chiefly so a barometric hold never flies into terrain.
- AGL source unchanged: telemetry AGL (`LoGetAltitudeAboveGroundLevel`, = "radar" read).
- Terrain ahead: a grid 1 km ahead × ±200 m, 200 m steps (5 rows × 3 columns = 15 points, or 18 with
  a row at 0 m), polled slowly. Climb early against the highest point ahead.
- No numeric climb-rate cap; the limit is available power (the existing RPM/collective guards). When
  the climb does not fit, **speed gives first** — slow down and pull back to climb harder. **No
  callout** — this withdraws the old plan's settled "Climbing for terrain." (E7) line. *(to confirm)*
- Open: does the floor/look-ahead also bound a **low AGL goal** (e.g. "height 20" over rising ground
  — fly 20 m over the terrain ahead, or floor at 50)? Does the cap removal cover **descent** too?

**Follow-up, user verbatim (2026-11-28):**

> 1 - use the floor for normal flight as floor, but if player explicitly commands lower altitude it
> is allowed.
>
> 2 - there is separate rules about slow speed descent, I believe. At faster speeds there is no
> descent rate limit.
>
> 3 - drop all call-outs, the player can see the terrain just as well
>
> - terrain polling: up to 1 km (configurable) AND no further than atmospheric visibility (ie fog)
>
> 4 - for simplicity use boresight as ahead

**Settled readings:**

- **Floor:** 50 m above bare ground in normal flight, for every goal (barometric hold, default hold at
  take, seeds). An **explicitly commanded** lower AGL height lowers it to that height — effective
  floor = min(50 m, explicit AGL goal). The terrain look-ahead protects the effective floor.
- **Vertical speed:** `max_climb_vs_mps` scrapped both ways. The slow-speed descent rule that exists
  is Decision 31's VRS guard (`vrs_ias_threshold_kmh` 50, `vrs_max_descent_mps` 4.0) — kept as is.
- **Callouts:** none. The old plan's "Climbing for terrain." (E7) is withdrawn.
- **Look-ahead:** along the **nose (boresight)**, grid ±200 m × up to 1 km (configurable), 200 m
  steps, slow poll, **clipped to atmospheric visibility (fog)**. No weather/visibility input exists in
  the code today (`body-layer/src/perception/visibility.py` L120 says so) — needs recon.
- **When the climb does not fit:** speed gives first (slow down, cyclic back), commanded speed
  resumes after. No numeric climb cap; available power is the limit.

**Goal-check questions (alignment.md, M3 section), user verbatim (2026-11-28):**

> 1 - option A
> 2 - yes
> 3 - maintain current altitude
> 4 - ease down
> 5 - there's a backlog item for effects of weather on perception. Tie this to that item. Defer
> until weather stuff is figured out.
> 6 - using the naked eye perception at light levels logic that was added to main, when it is dark
> outside, terrain is invisible. NVG is there for that reason, it allows for terrain avoidance at
> night. -> let's simplify: use the same polling regardless of light level. A pilot would use NVGs at
> night to see terrain. We'll just do the polling.

**Settled:**

- **Q1 → A:** clear each grid point by the time he reaches it, with an early start (climb needed ≈
  speed × slope), not "climb now for the highest point within 1 km". A hill he is not moving toward
  does not lift him; a hover behind a ridge stays behind it.
- **Q2 → yes:** "hold altitude" below 50 m and a relative "descend <n>" ending below 50 m count as
  explicitly commanding that height (effective floor = that height).
- **Q3 → keep current height:** a take below 50 m with no height spoken holds the current AGL (it
  counts as the explicit height), no pop-up to 50 m.
- **Q4 → ease down** over a crest at cruise, not straight down the far slope.
- **Q5 → fog clipping deferred to `[[BL-B138]]`** (weather → perception). M3 polls the configured
  range (1 km default) regardless of weather; BL-B138 adds the fog clip when weather is figured out.
  Recon: `world.weather.getFogVisibilityDistance()` is readable via the Hook `"mission"` bridge
  (`aircraft-layer/research/2026-11-28-bl16-m3-terrain-ahead-and-visibility.md`).
- **Q6 → same polling regardless of light level** (the pilot would use NVG at night).
- **Applied without objection (main loop):** barometric goal always floored at 50 m; floor and
  look-ahead are mode 1 only; a low height commanded in mode 2 carries through the unpark take.
- **Open (user's Windows grep):** whether `LoGetAltitude(x, z)` returns bare terrain height at a
  point — decides grid in Export.lua (preferred) vs body-layer via the BL-B111 `probe_points` Hook.

**Poll rate, user verbatim (2026-11-28):** *"Even if I fly at 200 km/h, it takes a couple of seconds
to travel 200m. Elevation polling can be 1 Hz or even 0.5 Hz."* (200 km/h = 55.6 m/s → 200 m in
3.6 s.) So the routing latency of the proven `land.getHeight` route (Hook → collector → body-layer →
goal message → Lua, ~1–2 s) is acceptable; the `LoGetAltitude` grep is no longer blocking. Prior
evidence: `land.getHeight` flown via the Hook bridge, 1.3 µs/point warm, 9.2 µs cold peak
(`aircraft-layer/research/2026-10-05-elevation-cost-probe-results.md`); `LoGetAltitude` never used
in this repo.

**M3 diagram review, user verbatim (2026-11-28):** *"U20, put it at most 10. Slow speed limits
apply. U22 - if we do not get climb rate at current speed, then change speed. Others as recommended.
I'll update the deploy script."* Carried into `plan.md`, M3 "Decisions" ("Answered 2026-11-28").

**U19 revised after M3 was built, user verbatim (2026-11-28, before any M3 flight):** *"About climb
in normal flight. Trade speed for lift when necessary, but slowing to 100 km/h is overkill. Instead
slow down enough to get lift, but speed delta should typically not exceed 50 km/h."* Same message:
*"Do the efficiency clean ups."* Carried into `plan.md`, "M3 revision R1 (2026-11-28)".

## LV-2 re-explore — what a break turn actually needs (user, verbatim, 2026-11-28)

After the failed LV-2 break flight (`docs/acceptance/2026-11-28-sortie-feedback.md`: collective
went full up chasing height at 60°+ bank, nose rose against full forward cyclic, 213 → 81 km/h):

> # what a break turn actually needs
>
> When I fly it:
> - start with bank, 30-60 degrees, increase pedal with bank
> - nose down to about -10 degrees
> - *less* collective, maybe 20-30% less
>
> From this follows
> - steep bank turns aircraft fast
> - coordinated turn
> - nose low keeps speed up
> - low collective unloads the rotor -> no RPM drop, no sudden slow down
> - altitude drop is unavoidable. If there is no altitude to spare, fly a more normal turn, just
>   command more turn rate.

Main-loop reading: the break becomes an **attitude manoeuvre**, not trajectory tracking — bank,
pitch and collective are set (bank 30–60°, pitch ≈ −10°, collective 20–30 % below entry), pedal
keeps it coordinated, and height is *not* held: the vertical channel is released, which removes
the sortie's root cause (collective chasing a sinking height reference). With no height to spare,
the break degrades to an ordinary height-holding turn at a higher commanded turn rate.

**Answers to the main loop's five follow-up questions (user, verbatim, 2026-11-28):**

> Break
>
> 1 - let's settle for 30 degree bank for now
> 2 - depend on speed. goal is to maintain speed
> 3 - 20-30% of the collective travel. That's just my feeling of how much I pushed it down. On roll
> out, restore to whatever is needed for level flight.
> 4 - agreed.
> 5 - more collective, slower turn. Not hitting the ground is priority.

The questions, for reading the numbers: (1) what picks 30 vs 60° bank; (2) −10° pitch at every
speed, or speed-dependent; (3) 20–30 % of what, and when the collective is restored; (4) keep the
existing budgets (≤ 100 m lost, never below 50 m AGL) and fly the faster ordinary turn when they
cannot cover a break; (5) what he does on reaching the floor mid-break.

Main-loop reading:
- **Bank 30°** (a profile value, "for now").
- **Pitch is whatever holds entry speed** — the speed loop keeps its job; −10° is the user's
  typical result, not a target.
- **Collective: lowered by 20–30 % of lever travel at break entry** (first cut 25 %), held for the
  turn; **on roll-out, back to the ordinary level-flight law**, which finds what is needed.
- **Height is let go**, inside the existing budgets (≤ 100 m from entry, ≥ 50 m AGL); if they
  cannot cover the break at entry, fly the ordinary height-holding turn at a higher turn rate.
- **At the floor mid-break: collective comes back up and the turn slows** — ground clearance
  outranks turn rate.

**Goal check's six questions (`alignment.md`, "Goal check — 2026-11-28 — LV-2 rework"), user,
verbatim (2026-11-28):** *"break questions: as recommended"*. So:
1. After roll-out: **level at the height reached** (no climb back to the pre-break height).
2. No height to spare: **level turn at 30° bank**, steeper than the ordinary 20° cap, height held.
3. **The collective drop shrinks continuously as the height left to spend shrinks** — "no altitude
   to spare → normal turn" and "more collective, slower turn" are the two ends of one rule.
4. Slow entry (100–120 km/h): **about half the collective drop.**
5. Pedal in the break: **ball centred** (coordinated turn), not the 2026-11-20 extra pedal.
6. Break away: **30° for now**, decide after the flight.

## Low-speed yaw authority explore (2026-11-28)

Inputs already captured in `docs/acceptance/2026-11-28-sortie-feedback.md` (sorties 2–3, the user's
answers on the pedal cap, the stops decision "2") and the two research notes of the same date
(hand-flown trim; SPUU-52 probes). Goal check: `alignment.md`, "Goal check — 2026-11-28 — low-speed
yaw authority" (CONCERNS, five questions).

**The five questions, as put by the main loop, with its recommendations:**
1. Sideways slide at low forward speed: count it as slow, so hover yaw handling stays on (λ by forward
   speed only; sideways translate at hover still counts as slow)? *Rec: yes.*
2. Build "speed up when there's no height" now, as one mechanism with the deferred U17 "accelerate
   out of it", limited to ~60 km/h with the terrain floor and look-ahead in force? *Rec: yes.*
3. A hot/high check of the stops-off ceiling? *Rec: no separate flight; he measures where the pedal
   pins and corrects from it.*
4. Hand-back near hover: stops back on only once the pedal is inside the stops-on cap? *Rec: yes.*
5. Speech when he gives up height or speeds up against "speed 0"? *Rec: one short line.*

**User, verbatim (2026-11-28):**

> *1 - yes*
> *2 - yes*
> *3 - as recommended*
> *4 - turn stops on regardless*
> *5 - "unable to maintain hover"*

So: (1) λ from forward speed only; (2) the speed-up fallback is built now, one mechanism with U17's
"accelerate out of it"; (3) the ceiling is a profile value corrected live from the observed pin, no
extra flight; (4) **the hand-back turns the stops on unconditionally**, as `controls-to-player.md`
already does — the main loop's conditional rec is declined; (5) the line is **"Unable to maintain
hover."** (fits the project's "unable" = action unavailable convention).

## Floor fix and the acceleration caps (2026-11-28)

Context: the established-sink floor fix (`plan.md`, "### LV-2 rework — established-sink floor
fix"). The main loop put it to the user as: *"in any flight, Petrovich never asks for more than
1 m/s² of extra upward acceleration. That's a comfort limit."* — proposing an emergency ceiling of
5 m/s² (~1.5 G) only when the floor is at risk, plus U26.

**User, verbatim (2026-11-28):**

> *"in any flight, Petrovich never asks for more than 1 m/s² of extra upward acceleration. That's a
> comfort limit." -> nope, remove that limit. Ask for *needed* acceleration/lift, in any direction
> and in any situation.*
> *1 - ok*
> *2 - yes, accept*

(1 = the emergency pull of about 1.5 G in any flight when the floor is at risk: ok. 2 = U26, accept
the sub-metre residual and the physical-limit case: accept.)

Existing caps the direction touches (`flight_profile.lua`): `alt_accel_cap_mps2` 1.0 (first cut,
"owed by M0-E"); `speed_accel_cap_mps2` 1.9 (from the user's own 150→250 km/h in ~20 s, LV-1);
`heading_accel_cap_deg_s2` 6.0 (first cut); the low-speed `schedule_gain_min` 0.3 multiplying all
three (from the user's 2026-11-20 "gentlest at the low end", U1/U8); body-layer `MAX_ACCEL_MPS2`.
Open: whether "any direction, any situation" lifts all of these or the vertical ones — being asked.

**Asked (main loop):** (a) envelope only, everywhere — routine commands flown as hard as the
aircraft allows; (b) *needed means needed* — routine commands keep a brisk, pilot-like profile
(e.g. the user's 150→250 km/h in ~20 s); anything protecting the aircraft (floor, terrain, recovery,
pedal ceiling) gets whatever acceleration it needs, in any direction, bounded only by the physical
envelope; (c) something else. Also: the low-speed 0.3× scaling would stay for routine commands only
under (b). Recommended (b).

**User, verbatim (2026-11-28):** *"(b) Needed means needed <- this"*.

So: the shaper caps (`alt_accel_cap_mps2`, `speed_accel_cap_mps2`, `heading_accel_cap_deg_s2`, the
low-speed schedule) remain the *routine* profile; **every protective demand bypasses them** and is
bounded only by the physical envelope guards (rotor RPM, blade stall, pedal ceiling, collective
travel) — no separate "emergency" ceiling such as the floor fix's first-cut 5 m/s².

## "What is actually needed" — after two upsets (user, verbatim, 2026-11-29)

Context (`docs/acceptance/2026-11-29-sortie-feedback.md`): on flat terrain the terrain branch
demanded 40–89 m/s of climb and, uncapped since (b) above, a one-frame 1458 m/s². That flipped
collective full up then full down, in a right break and in an ordinary climb. Both ended out of
control.

> *"\"needed means needed\" still holds, but I believe there's a significant error on what is
> actually needed.*
>
> *In the last flight, no terrain avoidance was needed. When terrain avoidance is needed, a more
> pressing need is not to exceed aircraft limits or controllability. Sane values, always."*

So (b) stands, and the need itself must be right:

- **The need must be real.** No terrain ahead means no terrain demand. A goal altitude is not
  terrain.
- **Priority: aircraft limits and controllability first, then the protective need, then the
  routine profile.** A protective demand may bypass the routine caps. It never bypasses what keeps
  the aircraft within limits and controllable.
- **"Sane values, always."** Every demand passed down the chain is physically plausible.
  Physically plausible means a climb rate and acceleration the Mi-24P can actually produce, not
  the raw ratio of an error to one frame's `dt`.

## Ground avoidance is ground avoidance — U21 revised (user, verbatim, 2026-11-29)

Mechanism found by the main loop:
- **U21 made the commanded height part of the look-ahead.** U21 set `c = AGL goal`, so the
  look-ahead target was each point ahead plus the commanded height.
- **On flat ground that target is the goal itself.** With `tau_min` 1 s the demand became
  (goal − height) / 1 s, for example 89 m/s.
- **The cap had hidden it.** While capped this read as a normal climb. Uncapped since
  `bd9a29b3`, the ordinary climb became a "protective" need.

> *"How did this get built and through? This makes no sense. Ground avoidance is \*ground\*
> avoidance. My commanded altitude is something different."*

Asked (main loop): with the commanded height out of ground avoidance, what about "altitude 100" over
rising ground (the U21 sag, ~67 m up a 10 % slope at 200 km/h)? (a) the altitude hold looks ahead
too, climbing early for rising ground within its routine limits, and ground avoidance protects only
the floor; (b) accept the sag; (c) something else. Recommended (a).

**User, verbatim:** *"a"*

So:
- **Ground avoidance** (protective, uncapped but sane, ranked below aircraft limits and
  controllability) uses `c = F_eff` only, from ground ahead.
- **Terrain-following of an AGL goal** is part of the routine altitude hold. It uses the same grid,
  `c = AGL goal`, and keeps the routine caps (`alt_accel_cap_mps2`, the schedule).
- U21's "clear the commanded AGL height" is kept as a routine behaviour, no longer a protective one.

## Pedal capped: speed first, then climb (user, verbatim, 2026-11-29)

Context: the whole-plan check (`alignment.md`, "Whole-plan check — 2026-11-29") found that the
low-speed yaw speed-up (section C, to 60 km/h) is not gated against `terrain_binding` /
`floor_binding`. So "speed up" and "climb hard" could act together low over the ground.

> *"in state where pedal is capped and therefore acceleration is needed, there can be no
> significant climb before sufficient (50-60 km/h) forward speed is achieved. Commanding a climb
> would add collective when right pedal is already capped leading into uncontrollable left yaw and
> loss of control."*

So, as an application of "aircraft limits and controllability first":

- **While the right pedal is capped below ~50–60 km/h forward speed, controllability wins.** The
  speed-up runs. No demand (terrain, floor, commanded climb, or recovery) may add significant
  collective until that speed is reached.
- **Climb comes after speed.** Once forward speed gives pedal authority back, the climb demand
  resumes.
- **Why:** more collective means more torque. With the right pedal already at its stop, the left
  yaw cannot be held.

**Follow-up, the speed-up trigger (2026-11-29).** The fix batch widened the speed-up (section C,
`pedal_capped_low_speed`) to fire whenever the pedal is capped below 60 km/h at any height. The
plan check flagged it. Asked: (a) keep the 2026-11-28 order, ease collective first (a slight sink)
and speed up only when there is no height to spare (*"ease collective. That causes slight descent
-> if there's no altitude to spare, then speeding up is the only option."*); or (b) speed up at any
height, as built. Recommended (a).

**User, verbatim:** *"a"*

So the speed-up keeps its "no height to spare" condition. Either way there is no climb while the
pedal is capped, and the collective rise is graded by the remaining pedal margin.

## Pedal limit applies to climbs only; VRS by speed; SAU press-and-release (user, 2026-11-29)

**Context:** sortie 3 (`docs/acceptance/2026-11-29-sortie-feedback.md`, "Sortie 3 — log
analysis"). The pedal-margin grading built that day scaled **every** upward demand below 60 km/h,
linearly from zero pedal. That included holding altitude, arresting a sink and floor protection.
Result: a steady sink through the floor at 30 km/h (C1), and a commanded descent at 40–45 km/h
that ran past 4 m/s into VRS. The main loop asked four questions:

1. Should the pedal limit apply only to climbs (commanded climb, "move up"), with altitude hold,
   sink arrest and floor protection keeping full collective, and a speed-up for translational
   lift (even with height to spare) if the pedal is truly at the stop and altitude cannot be held?
   Recommended yes.
2. Should the climb limit bite only near the stop (e.g. within 0.1 of it), not linearly from zero?
3. Is 4 m/s the right VRS descent limit at 40–45 km/h, or lower toward a hover?
4. SAU: press, hold briefly, release, once per channel per take/hand-back, no repeats; hold 0.5 s
   as the launch command does?

**User, verbatim:**

> *"1 - as recommended*
> *2 - accepted*
> *3 - 4 m/s should be safe down to 25 km/h, 2 m/s between 0-25 km/h. You can make it a gradual
> transition.*
> *4 - yes, that's good"*

So:

- **The pedal-margin limit applies to climbs only:** a commanded climb, and later "move up".
  - Altitude hold, sink arrest, floor and terrain protection, and recovery keep full collective.
  - If the pedal is at its stop and altitude cannot be held, Petrovich speeds up for translational
    lift, at any height.
- **The climb limit bites only near the stop,** within ~0.1 of the learned ceiling. It is not
  linear from zero pedal.
- **VRS descent limit by speed:** 4 m/s down to 25 km/h, 2 m/s from 25 km/h to 0, with a gradual
  transition between them. Keyed on **airspeed** (user, verbatim, follow-up: *"vortex ring
  protection on airspeed"*).
- **SAU buttons:** press, hold 0.5 s, release. Once per channel per take and per hand-back; no
  repeats.


## Fly it like the pilot: break collective, collective coupling, yaw while slowing (2026-11-30)

Sources: `docs/acceptance/2026-11-30-sortie-feedback.md`, sorties 6–9. Sortie 9 is a reference
flight the user hand-flew to show the technique (user, verbatim: *"Reference logs of me hand
flying"*, *"break turns left and right as I'd fly them"*).

**What the aircraft does** (sortie 9, collective alone, stick and pedals held): raising the
collective yaws the nose left at once, pitches it up (about three times as hard at 227 km/h as at
150), and rolls left about 1 s later. Lowering it does the mirror image.

**How the pilot flies it** (sortie 9):
- **Break:** collective **lowered** at roll-in (by ~0.4–0.7 at ~225 km/h) and **held** through the
  turn. The nose is allowed to drop ~8° and the sink to reach ~12 m/s. Collective goes back up on
  roll-out. One slow pitch swing, no wobble.
- **Any collective change at speed:** stick and pedal go in **with** it. About 0.3 forward stick
  and 0.35 right pedal per unit collective up at ~210 km/h; the reverse coming down.

**Yaw while slowing from 100 to 50 km/h**, the main loop's question and the user's answer,
verbatim:

> In the Mi-24P, when you slow from 100 to 50 km/h and the nose wants to go left, how do you fly
> it? ->
>
> * a) Feed right pedal in together with the collective as you slow, before the nose moves. <- this
>   preemptively
> * b) Hold the nose on a point with your feet and correct as soon as it moves. <- this reactively to
>   correct

So both: a **feed-forward** (pedal with the collective, ahead of the drift) and a **feedback**
(heading held with the feet when the nose moves anyway). Today's law has neither in that speed
band: the ball-centring integrator plus a weak yaw-rate damper (`debug-2026-11-30-s7.md`, defect 2).

**Main loop's proposals, put to the user with the reference reading (2026-11-30):**
1. **Break:** lower the collective at roll-in (more at higher speed) and hold it. No chasing sink
   while banked; the floor and the break height-loss budget still protect. Restore on roll-out.
2. **Every collective move at speed:** stick forward and pedal right go in at the same moment,
   sized from the reference (more stick at higher speed); the reverse coming down.
3. **Slowing from 100 to 50 km/h:** pedal goes in with the collective (as 2), plus the feet hold
   the nose on its heading.

The user answered 3 explicitly (above). **All three confirmed**, user, verbatim (2026-11-30), quoting
the three proposals back: *"Yes for this. I'll get you slow flight logs, me hand flying, in a
moment."* The slow-flight reference (100 → 50 km/h and below) is still to come; until then item 3's
numbers are extrapolated from the 240 → 220 km/h reference.

### Break-turn answers and combat speed (user, verbatim, 2026-11-30)

The three break questions (sortie-6 reading): what the pilot does with the collective in a hard
break at 200+ km/h; whether the nose comes up when the collective is raised at that speed and is
countered with forward stick; whether the wobble was up-and-down only or sideways too.

> break turn questions:
> 1 - collective: when I fly I lower it, leave it and then bring back when leveling off. If need
> be, I may raise it during the break turn to avoid sinking too much, but I don't oscillate it.
> 2 - yes
> 3 - up and down, I was not really paying attention to sideways
>
> BTW, 200-250 km/h range is normal in combat flight.

What this settles or adds:
- **Break collective:** confirms set-and-hold. New: **a raise during the turn is allowed when the
  sink is too much, but the collective never oscillates.** A mid-break correction is one-way (up),
  not a loop that can lower it again before roll-out.
- **Collective → nose-up, countered with forward stick:** confirmed (item 2).
- **Wobble:** seen as pitch. Sideways not observed either way.
- **200–250 km/h is the normal combat band.** Breaks, collective feed-forwards and their tests
  should be sized and checked across that band, not only at ~210–225 km/h.

## BL-B150 explore — fast breaks (2026-12-03)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight simulator; the aircraft and
its controls are simulated.

### The user's answers, verbatim

The questions asked: (1) what tells you "I'm sinking too much" in a break, and what do your hands do
first; (2) how firm is the 100 m height budget; (3) at 250 km/h, do you break at that speed or bleed
it first, and would you ever pull full collective there; (4) if the ground really is close mid-break
at 250, what do you do.

> 1 - I look outside and see the terrain. That is my primary guide, not the instruments. Not something we can base Petrovich on, though.
> 2 - it's an approximation. Mainly to have some sane value so a break does not drop hundreds of meters. 100-150 range is acceptable, 200 is getting to be quite a lot
> 3 - I break at that speed and keep the speed up during the break. Never full collective, that would cause a lot of force on the rotor dics and the kind of rapid attitude changes we saw in the Petrovich logs
> 4 - turn at lower rate. Ease the bank first, then raise collective up to maintain altitude.
>
> I wider answer to how I fly when I ground gets too close in a break.
> In break I typically want to maintain high speed since it is an escape manouvre.
> I correct by easing off the bank. That brings the lift vector more vertical and helps me control descend rate. Not to level bank, I still want to turn, but less so that vertical speed control is effective. I also raise the collective, to create more lift, but not in a fast jerk. Smooth fast so that I have time to counter the effects it causes. I may raise the nose a few degrees for more lift, but not much. If the nose raises too much, we easily get into unconrtollable state and lose a lot of speed. At lower speed I may use full collective if needed, at faster speeds (250 and above) it's still an option but needs to be more carefull to avoid retreating blade stall. Especially to be avoided is fast pitch swings and oscillations in anything. Adjusrments and corrections are fine and expected, oscillation is to be avoided.

### What the logs show (main-loop reading, not a diagnosis)

Petrovich: sortie 15 (`logs-2026-12-01/s15a-*`). Pilot by hand: sortie 9 (`logs-2026-11-30/s9-ref-*`)
and sortie 10 (`logs-2026-11-30/reference_log_player_flight_*`).

- **Both lose about the same height.** Right break: pilot 96 m at 229 km/h (71°); Petrovich 100 m at
  250 km/h (84°). Pilot's left break lost about 139 m by the end of the log.
- **Protection starts early.** It fires with 23 m lost and about 77 m of the 100 m budget left,
  because it assumes a 1 m/s² arrest (`alt_accel_cap_mps2`): 13.1²/2 = 86 m. The pilot arrested the
  same sink at about 1.7 m/s². The line it protects is `max(real floor, entry height − 100 m)`, so the
  100 m budget, which the user calls an approximation, gets the same treatment as real ground.
- **The bank is eased and then comes back** (53° → 34° → 51°), and a second raise follows.
- **Rate of the raise is not the difference.** Over 1 s, above 200 km/h: pilot up to 0.65 /s;
  Petrovich 0.56 and 0.66 /s in the two 250 km/h breaks. The pilot also held 0.89–1.0 collective at
  211–233 km/h for several seconds in banked turns, nose within about ±5°, stick near neutral.
- **The forward stick that should go in with the collective is dropped in the raises.** The
  `stick_ff_oppose_err_deg` rule (sortie 12 batch, `c79f4f24`, for pitch on deceleration) zeroes it
  when the nose is more than 2° below its target, and does not make it up. In the raise it
  happened like this: nose −12°, target −6°, the stick aft (+0.2) while the collective went up.

  | raise | size | stick feed-forward dropped | nose afterwards |
  |---|---|---|---|
  | s15a t=178 (250 km/h, 2nd) | 0.40 → 0.96 | 70 % of the raise | +48° |
  | s15a t=248 (250 km/h, 2nd) | 0.33 → 1.00 | 47 % | +45° |
  | s14c t=132 (211 km/h, 2nd) | 0.22 → 0.96 | 79 % | +13° (the BL-B146 wobble) |
  | s15a t=115 (200 km/h, 2nd) | 0.20 → 0.72 | 69 % | +7° |
  | s15a t=173, 243 (250 km/h, 1st) | +0.5 | 70 %, 0 % | +3°, +2° |

  Correlation only: the first raises at 250 km/h stay calm with the term dropped or not. The size of
  the raise from an already-raised collective, the nose-low start and the speed matter too. The
  diagnosis has to separate them.
- **Then U50 keeps the collective up** (it comes off only when the break ends), while the stick
  saturates full forward, and the nose passes 20°.
- **At the end the collective drops 1.0 → −0.26 in about 2.5 s** with the stick still full forward: nose −33° to −42°.

### Second round (user, verbatim, 2026-12-03)

Asked: (1) split the height limit in two: height lost (100–150 m) handled gently, real ground (50 m
floor and terrain ahead) firmly but in the pilot's order; (2) does the eased bank stay eased until
the turn ends, and to about 30° at 250; (3) collective normally up to about 0.9 at 200–230 km/h and
less at 250, full only as a last resort against real ground.

> 1 - yes, but keep 100 m as the ground clearance in a break to avoid potential buildings and such.
> 2 - stay. 30 degrees sounds good.
> 3 - I might fly a flat turn at full collective at those speeds to maintain altitude. A break is allowed to sink because turn rate is prioritized. If a break needs to hold altitude or arrest descent, full collective can be used. But the resulting forces on the aircraft must be correctly countered with cyclic and pedals, otherwise it will result in loss of control.

What this settles:
- **Two levels.** Height lost since entry (100–150 m, *"200 is getting to be quite a lot"*) is a gentle
  limit. Real ground is the firm one, and in a break the clearance is **100 m AGL**. This reverses,
  for breaks, the M3 answer *"one floor is better, use 50 m"*.
- **Order of a correction:** bank eased first, to about 30°, and it stays there until the turn ends;
  then the collective, smoothly. A few degrees of nose at most.
- **No collective ceiling in a break.** Full is allowed to hold height or arrest a descent. The
  requirement is the counter: cyclic and pedals go in with it. This withdraws the main loop's
  reading of a ceiling by speed, and first-round answer 3 (*"Never full collective"*) reads as no
  uncountered pull to full.
- **No oscillation** in anything; adjustments and corrections are fine.

Main-loop assumption, not asked: a break entered below 100 m AGL is the ordinary height-holding turn
at the height he has (no climb to 100 m first), as the earlier "no height to spare" answer says; the
50 m floor still protects it.

### After the diagnosis (user, verbatim, 2026-12-03)

Asked: (1) after a big speed loss at full collective, height or speed first (fix shape G); (2) fly a
hand-flown probe at 250 km/h and above.

> 1 - a big speed loss is a symptom of too much pitch up, or high G in a turn. Neither should happen in a turn where the aim is to maintain speed. This question is fix for situation that should not happen in the first place.
> 2 - later, yes

What this settles:
- **Shape G is dropped.** No height-or-speed-first rule for the recovery. The existing speed loop is
  left as it is.
- **In its place, a requirement on the fix:** a break meant to keep its speed has no large nose-up and
  no high G, so it has no big speed loss. A build that loses a lot of speed in a break has failed at
  the cause. The numbers for "large", "high" and "big" are not set.
- **The probe is flown later.** (Superseded the same day: see "Measure before building" below.)

### How G, collective and cyclic belong together (user, verbatim, 2026-12-03)

> Excessive G force comes from combination of too much collective and too much cyclic back at sufficient speed. The faster speed the less change in collective and cyclic is needed to cause G forces. That leads to a rapid deceleration. Therefore changes in collective always need corrective adjustmens in cyclic pitch control (and pedals). The amount changes with speed. At very low speed the required correction can be small, at faster speeds significant, also depending on whether the aircraft is turing of climbing/descending.

What this settles:
- **Every collective change carries a cyclic correction (and pedals).** Always, not only when
  protection acts, and not dropped when it disagrees with the pitch target.
- **Its size depends on** speed (small when slow, significant when fast), and on whether the aircraft
  is turning, climbing or descending.

Checked by the main loop against the logs (`au_y` = body vertical load factor; "coll" = `u_c`, the
commanded collective, or the pilot's arg 1102; stick = arg 1100, negative forward):

- The chain is visible in the sortie 15 upsets. t=178.3–179.2: 257 km/h, aft stick +0.22…+0.04 while
  the collective goes 0.59 → 0.90; load factor 1.08 → 1.60 in 1.3 s with the nose still below
  the horizon. Speed holds (256–258) until the nose passes level at t≈179.6, then goes 254 → 147 km/h
  in under 4 s with the nose at +48° and load factor peaking at 1.85–1.89. The second upset is the
  same (load factor 1.96).
- Load factor alone does not mark the upset. The pilot's hand-flown episodes above 170 km/h peak at 1.36–1.70
  (turns up to 1.64; the 227 km/h probe, 1.88, is the exception), and one turn at up to 57° of bank
  ran 12 s at up to 1.55 for 232 → 222 km/h. Petrovich's
  calm first raises at 250 km/h reach 1.70–1.79 and lose 11–16 km/h. The separation is at the nose
  passing level while the collective is still high. Where 1.8–1.9 is reached, the nose is already
  high, so G and pitch cannot be told apart as causes there.
- The code has a speed-scheduled correction (`k_stick_from_collective` 0.1 × (IAS − 120)/90, capped
  at 1.33, i.e. at 240 km/h). It is zero below 120 km/h, flat above 240 (where it matters most, and
  where the cap says "nothing measured above 241"), about a third of the pilot's size, and has no
  term for turning or climbing/descending. The pedal correction follows collective and speed.

### All four axes affect each other (user, verbatim, 2026-12-03)

> I stated somewhere during BL-16 that in helicopter flight all the control axises (pitch, bank, pedals and collective) affect each other. When one changes it causes forces on the aircraft that due to the nature of the gyroscopic forces in the rotor disc, affect all the other axises to varying degrees. Therefore change to cotrols on one axis results in a need for a corrective balancing change in one or more of the other axises, to a varying degree per axis.

The earlier statement, found: `plans/flight-control/explore-notes.md`, "Direction, 2026-10-26" (*"Because
everything affects everything else, we can't just use collective for altitude, pitch for speed"*), and
its pair the same day (*"what needs to change compared to what is current state ... Feedback loops"*);
also the 2026-11-20 control principles (*"more collective causes more yaw force from rotor -> ... pedals
to counteract"*). The gyroscopic wording itself was not found. `aircraft-layer/research/2026-11-20-helicopter-flight-dynamics.md`
finding 2 attributes the rotor's lag to blade flapping, not gyroscopic precession. The name of the
cause does not change the rule.

What Petrovich does today, by control moved (read from the code and the sortie 9 probes):

| moved | pitch stick | roll stick | pedals | collective |
|---|---|---|---|---|
| collective | partial: see above | **none** (measured: left roll ~1 s late, −18 °/s at 150 km/h, −8 at 227; "Roll: not built", plan.md section B) | yes, by speed and collective | n/a |
| pitch stick (nose/speed) | n/a | none | speed drop only | partial, through the lift demand and the speed nudge |
| roll stick (bank) | none | n/a | partial, from turn rate | partial, through the lift demand (held down in a break) |
| pedals | none | none | n/a | only at the pedal limit (the collective eases) |

"None" means no anticipating term; the axis loop still corrects after the error appears. The
stick and pedal rows are unmeasured: the only clean single-control probes are the two collective ones.

### Measure before building (user, verbatim, 2026-12-03)

> Collective -> roll: it's slow enough that the normal bank loop catches and corrects. However, it is an effect that can be anticipated and proactively countered.
>
> I should really fly measured telemetry for both the fast bank and single axis changes before we implement any more flight control changes.

What this settles:
- **Collective to roll** gets an anticipating correction; the bank loop already covers the rest, so it
  is an improvement, not a cause of the defect.
- **No flight-law change is implemented until the reference flight is flown and read.** This replaces
  "the plan does not wait" above. Card: `docs/acceptance/2026-12-03-bl-b150-reference-flight-card.md`
  on `chore/ref-flight-telemetry` (with the logging it needs: speed, height, body rates in mode off).
- "Fast bank" is read as the fast break turn (main-loop assumption).

### After the reference flights (user, verbatim, 2026-12-03)

Asked: (1) the breaks lost 160-270 m against 100-150 m accepted, was that height to spare; (2) card
blocks 3 and 5 were not flown, can planning start without them; (3) were the pedal stops off.

> 1 - when I fly breaks, it's largely by feel and looking outside. There's no definite numbers to go by. On thing I noticed myself is that in slow speed breaks, I always accelerated to 200+ km/h. That is intentional in my flying, I had not thought of that before. For the altitude loss, let's say one third of AGL altitude at start of break is acceptable.
> 3 - they were off.
> 2 - the axis effects are pretty much the same in banks and climb/descend, just affects the transtaled coordinate frame. What more data do you need?

What this settles:
- **Height loss in a break: one third of the AGL height at its start.** Replaces 100-150 m as the gentle
  limit. The firm 100 m AGL clearance stands (not reopened); the two meet at 150 m AGL at entry, below
  which the 100 m clearance is the tighter one. Assumption: measured to the lowest point, pull-out
  included. The user's twelve breaks lost 27-58 % that way, ten of them over a third; to the rollout
  18-45 %.
- **A slow break accelerates to 200+ km/h.** Intentional. In the logs: from about 100 and 150 km/h the
  four breaks peaked at 202, 221, 240, 229 km/h; the two from about 70 km/h reached 163 and 195. It is
  bought with height (nose 20-35 degrees down, 46 in the discarded 150 left), not with a large raise.
  This reverses, below 200, the recorded "speed stays near entry" (BE2) and "same at every entry speed"
  (BE9). For the goal check.
- **The axis effects are taken as body-frame effects, the same in banks, climbs and descents.** Speed is
  what sizes them. Block 5 is not needed.
- **No more hand-flown data before the plan.** Block 3 (countered raise) is dropped as a precondition:
  the first build's own flight shows it. Pedal stops were off.

Main-loop check of the body-frame claim, from the logs: at 200 km/h a model fitted on the level steps
predicts the banked roll acceleration (correlation 0.83) and yaw (0.81) in shape, with collective to yaw
-16 (level) against -20 (banked) and collective to pitch +5.8 against +4.4. Not conclusive: its fit
was chosen for lag on the same steps, yaw size and bias are off, and pitch correlates only 0.50. At 250
and above the same model is too poor to say anything, level flight included. Nothing contradicts the claim.

### Speed in and after a break (user, verbatim, 2026-12-03)

Asked: (1) below 200 km/h, aim for at least 200, nose down, while the height allowance lasts, and when
it runs out height wins and he arrives slower; (2) after the break, hold the gained speed or go back
to the one set before; (3) the 250 km/h breaks ran to 281-287, is that gain fine.

> 1 - yes.
> 2 - hold the new speed.
> 3 - those are fine. From this flight test the Hind is controllable at 300+ km/h. We don't want to try and maintain anything above 280 km/h as such speeds are near the performance limits and I'd rather not have Petrovich fly those. So cap Petrovich controlled desired speed to 280 km/h IAS. Temporary faster speed is allowed, but the goal is to smoothly (slowly) return back to max 280 km/h.

What this settles:
- **Slow break:** aim for at least 200 km/h IAS, nose down, within the height allowance; height ranks first.
- **After a break the speed he has becomes the speed he holds,** up to the cap. Reverses PE7 ("no escape
  acceleration") where it conflicts.
- **Speed gain in a fast break is fine.** Reverses BE2's "250 km/h does not become 280".
- **Cap: desired speed never above 280 km/h IAS,** in all Petrovich-controlled flight, not only breaks. Going
  over for a time is allowed; the return is smooth and slow. It is a cap on the goal, not a hard limiter, so
  it must not be a nose-up or a G pull. A break that gained 287 ends by holding 280.

### Goal-check questions (user, verbatim, 2026-12-03)

Asked: (1) if he ends a break slower than the speed set before, aim for whichever is faster, and a speed
named during the break wins; (2) entry below 100 m AGL: no climb to 100, a level, steeper-than-ordinary
turn at the height he has, protected by the 50 m floor or the commanded height if lower, and entry at
100-150 may only sink to 100; (3) real ground close and 30 degrees with full collective not enough: may the bank come
off further, even to level, against real ground only.

> 1 - hold whatever we end up, I can always command a new speed
> 2 - yes.
> 3 - yes, urgent terrain avoidance wins always

What this settles:
- **The held speed is whatever he ends the break with, slower or faster,** capped at 280. The main loop's
  "whichever is faster" is declined.
- Low entry as asked. **Against real ground the bank may come off to level, and urgent terrain avoidance
  wins always** over the turn, the speed and the allowance. Main-loop reading: still under "Sane values, always"
  (2026-11-29: *"a more pressing need is not to exceed aircraft limits or controllability"*).

Stated to the user as plan assumptions, not objected to (so assumptions, not the user's words): the third is
taken once from AGL at entry and counted as height he himself loses; a plain third (267 m from 800); 100 m to
the ground under and ahead on the curved path; a slow break with no height to spend gets what power gives
while height holds; below 100 km/h as today; he says nothing new; the collective counter is its own stage
with a re-fly of the rows it touches; break entry bank stays 40 degrees; a take above 280 with no speed
spoken is brought under the cap; a speed or height named during a break wins (the user was asked; the
answer was "I can always command a new speed").

### Plan decisions after the diagram review (user, verbatim, 2026-12-03)

Asked: U54-U58 as in `plan.md`, each with its recommendation; and 6, from the main loop: "should the roll-in
collective drop be smaller at 250? He'd sink slower and hold the steep bank longer. I'd keep it for now and
decide from the break flight, so that flight tests one change less."

> U54 - ease bank first
> U55 - ok
> U56 - yes
> U57 - start flying to it during roll-out, but not before roll-out
> U58 - yes
> 6 - yes

What this settles: U54, U55, U56, U58 as recommended. **U57 is sharper than asked:** a height or speed spoken
mid-break is flown from the start of the roll-out, not after it has finished, and never before it. **6 is ambiguous**
("yes, smaller" or "yes, keep it for now"): asked back. Until answered the drop stays as today, as one constant.

Main-loop corrections to the plan from the review: "its last third at 30 degrees" (3.2, U54, FB7 arithmetic) is
about 9 of 15 s for a 90 degree break at 250 from 300 m, given its own onset at about 5 s. Evidence on the
roll-in drop: the user's 250 left break did not drop the lever (0.37 in, up to 0.55 while banked); the 250 right and both
200 breaks did lower it while banked.

### Roll-in drop and speed at 250 (user, verbatim, 2026-12-03)

Diagrams: *"diagrams approved"*. Question 6, asked back as A (yes, smaller drop at 250) or B (keep today's):

> 6 - A

Then, unasked:

> Much of the break altitude loss comes from trading alt for speed. At 250 km/h, there's no need to accelerate, we're fast already.

What this settles: the roll-in drop is smaller at 250 (U59). A fast break does not seek speed or spend height on it;
a slow one still aims for 200+; a gain that happens is still fine. Main-loop reading: "fast" from 200 up.

Main-loop check (TAS energy at the lowest point, share of height lost that became speed): 250 L 33 %, 250 R 25 %,
200 L 10 %, 200 R 42 %, 150 R 71 %, 100 L 33 %, 100 R 97 %, 300 about none. Petrovich, sortie 15 at 250: 78 m
lost in 9.8 s with speed flat, so his loss there was not traded for speed.

### Plan-check questions (user, verbatim, 2026-12-03)

Asked: (1) nose limit in a fast break: A, −15° at 200 and above, or B, the original −25° at every speed; (2) 30
degrees eased bank at every speed as a first cut, judged on the break flight at 150 and 200 as well as 250; (3) a
mid-break height or speed starts 1–2 s into the roll-out.

> 1 - A
> 2 - ok
> 3 - ok

### Stage 1 merge question (user, verbatim, 2026-12-03)

Asked: up to about 107 m after a break near the 50 m floor (toy plant, 106.7 m), acceptable until Stage 3
re-measures it?

> Yes. Ok to merge

### Step back (user, verbatim, 2026-12-03; the Stage 2 (a) amendment build is stopped)

> hold, don't build yet

> Let's take a step back.
>
> We have the flight law.
> We have rules that guard against exceeding the aircraft limitations.
> We have rules that guard against flying into terrain.
>
> I'm not sure we need more rules. The behaviour should come from the physics and the flight control law. A break is not really a different rule set, it's just a faster turn with acceleration when needed.

Open: explored with the user, not decided. Nothing in Stages 2-6 is built further until it is.

### Simple break, and what the law must be (user, verbatim, 2026-12-03)

> s/lever/collective/g
>
> Let's simplify and build break as a level turn with 40 deg bank and acceleration to 200 km/h. If not able to maintain, bank gives first. This simple version now, refine later.
>
> Then the more important aspect: apart from terrain avoidance and aircraft limitations avoidance, flight law should really cover everything else. Pitch up protection should not need a special rule, under normal conditions the flight control law should handle that and never let it rise so fast that it causes problems.
>
> I see the danger that multiple rules overlap and interact in ways that make it difficult to predict what happens and make it difficult to build the wanted behaviour because of that.
>
> Helicopter control physics are not exactly simple, they are very inter-dependend, but nevertheless we should come up with deterministic control law that handles normal flight manouvres and prevents the aircraft from becoming uncotrollable due to contorl inputs that cause violent attitude changes or extreme attitudes. Recovery from such attitudes is out of scope, not ending up in them is in scope.
>
> We know the physics of helicopter flight and can investigate more. We have the lift vector law and that really is how to affect what happens to airframe attitude and what the forces are. Breaking lift vector into x,y,z components we get directional forces, even if we don't know its exact numbers. F=ma and there's drag on airframe and it's way more complex than I can explain, but still, the lift vector creates the main controlling force. Cyclic is what control the *direction* of lift vector, collective controls it's length. And aerodynamics affects everything in ways I cannot explain.
> What the law must be based on is that cyclic control lift vector direction, collective controls lift vector length, pedals control yaw. We do not know the exact values and they change in ways we cannot always predict, but we can control how we drive the control axises and those directly affect the lift vector and yaw force.
>
> Instead of rules like how much to pitch or how fast, it should come from the required change in speed, alt, heading and the rate of change. Any change is S-curve, both absolute value change and rate change. From this we get how the lift vector and yaw force need to change and from that we get to control axis change. Again, we rarely know exact values of anything else than the desired speed, alt, heading, but we can control the deltas and read the current telemetry.
>
> I'd prefer flight law that dynamically acts on telemetry data to control all the axises (by delta movements) to reach a stable state, ie level flight at zero bank. If the target the player set requires turn, climb, acceleration/deceleration or any combination of those, then the conrol law handles it. The special protection laws handle the aircraft limitation and terrain avoidance protection, but even then that would be just input to the control law.

What this settles: the simple break is built now (level turn, 40 degrees of bank, speed goal at least 200 km/h,
bank gives first). Stages 2-6 of the BL-B150 plan are withdrawn: no nose-up bound, no nose guard, no break rules.
Stage 1 stays (merged). The earlier break answers (height allowance, 100 m clearance, eased 30 degree bank, the
lowered collective) are replaced by the simple version for now, and can come back as refinements.
Main-loop reading, not the user's words: "not able to maintain" means the height; bank gives before height, and
height before the acceleration is a question the plan leaves to the existing power share.

Open, to be explored with the user before any design: the law itself (second half of the message).

### Balancing the other axes is part of the law (user, verbatim, 2026-12-03; BL-B154)

> "Incremental control is sensitive to delay and noisy signals, and the nose diverges with aft stick at 250 and above."
> We also know what tends to happen when an axis value changes and what it needs for a balancing correction on the other axises. That must be part of the control law. And that too, does come from the lift vector direction, length and the gyroscopic forces caused by the rotor disc. The more blade angle, the more rotational torque it creates requiring tail rotor (pedals) to counteract it.
> This should not need extra logic, it comes straight from physics and therefore can be proactively adjusted early instead of just reacting to it late.

### A fluid law, not a fixed table (user, verbatim, 2026-12-03; BL-B154)

> Control law. A table of data can be a good starting point for designing it, but I'm not so sure fixed values are the way to write the law.
> Through flying the Mi-24 in DCS I have learned a feel for what control movements are required. Nothing is ever exact, it all depends on flight state, surrounding terrain, what I need to do, how fast I need to change flight state. The are no fixed numbers that cna cover all this.
>
> I have learned how to move the controls to counter the effects. When I increase collective, I know how to move cyclic and pedals, but what amount approximately and then I have a feedback loop from what I *see* happen and then I adjust. The amounts how much each control must be moved varies by speed, attitude, what I state I want to reach and how quickly. Part of all this is that I don't let the attitude become uncontrollable. We can define numeric limits on what are allowed attitude angles, speeds, altitudes, etc. But within them, things are fluid and changing, and I'd rather have control law that handles a fluid and changing situation and adjusts to whatever the current flight state requires for smooth control. That way a sudden and fast pitch up (for example) is something that the control law should never allow to happen, even without any extra guardrails.
>
> For reference, if I accidentally cause sudden pitch up, then I immeaditely push the cyclic forward, by a lot, and lower collective. Lowering collective makes the lift vector short and therefore the resulting forces from incorrectly aligned lift vector are diminished. Cyclic forward in this situation is the corrective action to return to normal flight attitudes. Once attitude is normalized, I can then resume to manouvre to whatever values I was aiming for, now with more care. I don't mean we need to build this, rather that this is the mechanism how the lift vector affects the airframe.

### Pace, what goes wrong first, and learned constants (user, verbatim, 2026-12-03; BL-B154)

Asked: (1) is *"now with more care"* the general rule: the pace of any change slows when the aircraft is not following as
expected, and picks up when it is; (2) what he notices first when it starts to go wrong; (3) what sets the pace at the start.

> 1 - yes, that is a good general guideline
> 2 - undesired movent and rate of movement. Fast rate means a fast correction is needed. Small amount of undesired movement is not critical as long as it eventually stabilizes.
> 3 - by what is pressing. For Petrovich we have practically two: normal flight and break turns.
>
> Additional point. We *can* gain some values and data to base the changes on. It could be a good idea to keep per aircraft type constants in persistent memory (BL-8 stuff). Ones that could change (be overwritten) over time as the control law "learns" and obviously read at mission start into the law. This would be a backlog item. But do give you opition on this first.

Main-loop check (scratch script on the 50-250 km/h reference flights, one step of 0.18 s, R2 of the change in
acceleration when a control moved): a fixed table from the other speeds predicts as well as one adapted in flight
(pitch 0.71 / 0.71, roll 0.52 / 0.52, yaw 0.18 / 0.20, lift 0.41 / 0.42), and adding how the rotation is changing
helps (0.76 / 0.70 / 0.31 / 0.41). So the immediate bite of a control is near constant; what varies is what the
airframe does after it. Predicts one step only.

### Learned constants dropped (user, verbatim, 2026-12-04; BL-B154)

> alright, keep the per aircraft values. drop the idea about learing during flight and the aircraft memory.

### For the plan to answer

- The size of the cyclic correction against speed, and how bank/turn and climb/descent enter it, from
  the reference logs where they reach, stated as a first cut where they do not (below
  120 km/h, and at 250 km/h and above). It must reach low speed as a small correction, not as zero by a gate.
- The aft stick at the start of a raise (+0.2 in both upsets): it must not add to the raise.
- Every cell of the four-axis table above: anticipated, left to the axis loop (with the reason), or
  waiting on a measurement. No cell silently empty. The collective row is in this item, including the
  roll term the 2026-11-30 plan left out. Main-loop recommendation: the stick and pedal rows wait for
  single-control steps added to the hand-flown probe (stick, roll, pedals, at about 150, 200 and
  250 km/h), so no size is invented.
- Bounds for speed kept, nose-up and G in a break, each with its source (the user's hand-flown breaks
  are the reference).
- Whether the terrain-ahead samples cover the curved path of a break.
- Where the gentle height limit starts to act, so it is not a wall at 100 or 150 m.
