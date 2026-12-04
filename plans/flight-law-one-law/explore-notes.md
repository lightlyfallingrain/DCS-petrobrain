# BL-B154 explore notes: one flight law (2026-12-03 and 04)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight simulator; the aircraft and
its controls are simulated.

The user's words in full, verbatim, are in `docs/acceptance/2026-12-03-sortie-feedback.md`, from "Step back" to the
end. That file is the specification; the quotes below are pointers into it. Analysis: `inventory.md` in this folder.

## What the user said, by subject

| subject | quote |
|---|---|
| no stack of rules | *"The behaviour should come from the physics and the flight control law."* / *"multiple rules overlap and interact in ways that make it difficult to predict what happens"* |
| what drives it | *"it should come from the required change in speed, alt, heading and the rate of change. Any change is S-curve, both absolute value change and rate change."* |
| the mechanism | *"cyclic control lift vector direction, collective controls lift vector length, pedals control yaw"* / *"we can control the deltas and read the current telemetry"* |
| at rest | *"to reach a stable state, ie level flight at zero bank"* |
| protections | *"even then that would be just input to the control law"* |
| pitch-up | *"under normal conditions the flight control law should handle that and never let it rise so fast that it causes problems"* / *"even without any extra guardrails"* |
| recovery | *"Recovery from such attitudes is out of scope, not ending up in them is in scope."* |
| balancing other axes | *"must be part of the control law"* / *"can be proactively adjusted early instead of just reacting to it late"* |
| no fixed amounts | *"I'm not so sure fixed values are the way to write the law"* / *"what amount approximately and then I have a feedback loop from what I \*see\* happen and then I adjust"* |
| limits | *"We can define numeric limits on what are allowed attitude angles, speeds, altitudes, etc. But within them, things are fluid and changing"* |
| how a pitch-up works | *"Lowering collective makes the lift vector short and therefore the resulting forces from incorrectly aligned lift vector are diminished."* (the mechanism, not to be built as a recovery) |
| pace | yes to: the pace of any change slows when the aircraft is not following and picks up when it is (*"that is a good general guideline"*) |
| what goes wrong first | *"undesired movent and rate of movement. Fast rate means a fast correction is needed. Small amount of undesired movement is not critical as long as it eventually stabilizes."* |
| pace at the start | *"by what is pressing. For Petrovich we have practically two: normal flight and break turns."* |
| starting values | *"keep the per aircraft values. drop the idea about learing during flight and the aircraft memory."* |
| the simple break | a level turn at 40 degrees, at least 200 km/h, bank gives first; the order when power runs out slowly is re-examined here |

## Main-loop readings, not the user's words

- "Direction before length": the collective lengthens the lift only as fast as the cyclic holds its direction. Offered to
  the user as the law's priority, built from their pitch-up explanation; they have not objected, and have not said yes.
- One-step check on the logs: a control's first effect is near constant from 50 to 250 km/h; what varies is what the
  airframe does after it. Adapting in flight did not predict better than a table from other speeds.

## Answers, 2026-12-04 (verbatim in the feedback file)

| question | answer |
|---|---|
| what gives first | *"The axis (or other value) that is most in danger of becoming out of control is priority. What is in control/stable gives."* No fixed order. Pitch before the rest when abnormal (it makes speed); excessive bank next (it costs height that collective cannot make up); left yaw at hover. |
| collective against a fast movement | *"if/when rate of change exceeds what cyclic/pedals can compensate, collective must come down since it controls the magnitude of forces affecting the aircraft."* This answers the goal check's A1 in general terms. |
| lowering the collective at speed | cyclic and pedals at the same time by what he expects is needed, then watch and correct (so W1: no waiting) |
| turn, climb, acceleration | *"All at once. Full collective as near as rotor RPM limit allows."* |
| low and slow, full collective, sinking | VRS: *"design Petrobrain so that we do not end up in VRS"*, recovery out of scope |

Main-loop reading of "most in danger": how fast a movement is going wrong against how much control is left to stop it.

## Second answers, 2026-12-04 (verbatim in the feedback file)

| question | answer |
|---|---|
| ground close | as quick as he can keep in hand, no easing when the climb lags (*"as suggested"*) |
| a temporary deviation | The earlier rule, **10 %** (2026-11-30: *"up to 10% temporary deviation is allowed"*, floor included). It holds for speed and other parameters: a temporary deviation of 10 % in one is allowed to reach a new set target in another, and it returns (*"accelerate back to speed when able"*). *"Heading I'd like to keep quite stable though."* So at a held 250 climbing to 500, speed may sag about 25 km/h and come back. This replaces the main loop's "climb slower, hold 250" and the goal check's "at most about 50". |
| new law first above about 100 km/h | *"yes."* (law chosen before the flight, slow flight and hover last) |
| what to keep | Take over and hand back in the current style, holding the flight state; terrain avoidance and radar altitude following; SAU on and off. Everything else is expected to work eventually; *"maybe new is better than old"*. Landing and take-off are out of scope. |
| order | *"prioritize aircraft control in normal flight"*; break turns then are *"a faster turn"*; hover may need extra attention and is needed. |
| protections | protection against terrain and departure from controlled flight is part of normal control, *"preferably as aspects of the control law, not something that slaps on to it"* |
| coupling both ways | raising collective too; and pitch up or down for deceleration or acceleration moves the collective at the same time *"by an appropriate amount"* |

"Most in danger" is how fast it is going wrong against how much control is left to stop it: **confirmed** (*"yes you read it correcly"*).

## How the lift vector turns the airframe (user, verbatim, 2026-12-04)

> clarification of helicopter physics:
> The airframe *hangs from* the rotor disc. I'm not exactly sure where CG is, but it's about direcly below the rotor axel in direction of airframe coordinate vertical. Lift acts on the rotor blades, ie. the rotor disc if we simplify a bit. Therefore lift vector is 'attached' to the center of the rotor disc.
> Center of Gravity (CG) is the pivot point around which all the forces affect. Wherever lift vector is pointing and how long it is, causes momentum on the aircraft frame with CG as pivot point. Similarly rotor induced rotation momentum acts around CG and the tail rotor (far back so that it creates enough momentum force) counters it or controls the yaw force.
> The lift vector always affects the forces on the *rotor disk*. Since rotor disc is on top of the aircraft and both are connected, the airframe follows wherever the rotor disc goes. The airframe does induce drag and other aerodynaical forces. The Hind does have stub wings that create some lift, especially at high speed.
> So the lift vector law must control the lift vector in order to conrol the forces it effects on the airframe and the airframe pivots around its CG.
> From these dynamics in physics follow how the control axis must move in order to achieve desired lift vector and from that forces that cause the airframe to rotate around it's axises in a desired way. Of cource lift vector also couses vertical speed depending on how much vertical componen it has as opposed to gravitational force.

Added by the user shortly after:

> Speed vector is attached to CG

## Gradual collective; RPM bounds it too (user, verbatim, 2026-12-04)

> "plenty of stick left, the collective is free" -> rapid collective increases lead to rapid rise of rotor blade
> load, that leads to drag on the blades slowing down the rotor -> rotor RPM limit. So, collective is not bound by
> cyclic only, but also by the engines capability to maintain rotor RPM. Petrobrain should aim for gradual collective
> movements, we're building for normal flight, hard manouvres are left for the player to fly.

Also from the same day: every number to the user carries its unit (*"when mentioning numbers like 250, do add
the unit so that it's clear whether its km/h, m, degrees, etc."*).

**Measured the same day** (main loop, reference flights 50 to 300 km/h, `body-layer/logs/telemetry-analysis-scripts/rpm.py`,
265 raises; rotor RPM % = argument 42 x 110, calibration unconfirmed): 210 of 265 pilot raises peaked at 0.25 /s or
less. Rotor RPM droop within 4 s after the raise, by peak raise rate: 1.2 % (0.05 to 0.15 /s), 1.7 % (0.15 to 0.25),
3.6 % (0.25 to 0.35), 4.4 % (0.35 to 0.5), 4.2 % (0.5 to 1.0); worst single droop 13.2 %. Fitted on size and rate
together, the droop follows the **size** of the raise (+16 % per 1.0 of collective) and rate adds nothing on its own:
the two are confounded in these flights (few fast raises, and those short). Either way the RPM line as planned reads
only the RPM's level, so a 0.8 /s raise can pull several % before it reacts.

## Gradual on every axis; U63 to U67 (user, verbatim, 2026-12-04)

The questions answered (main loop, same day): Q1 should lowering be gradual too, with the protective lowering
when stick runs out perhaps faster; Q2 does *"All at once. Full collective as near as rotor RPM limit allows"* still
mean all three changes together, with full collective reached gradually; Q3 is 0.2 of travel per second about how
the user raises. The note the user means is `aircraft-layer/research/2026-11-27-mi24p-rotor-engine-limits.md`
("gauge % = draw arg x 110, calibrated 2026-11-25", against gauge readings in
`docs/acceptance/2026-11-24-sortie-feedback.md`); the main loop had taken the stale code comment in
`flight_control.lua` ("calibration unconfirmed -- owed by the next flight") over it.

> how the RPM reading converts to percent is still unconfirmed -> this was measured during BL-16, there's supposed to
> be a note written down about that.
>
> "Normal raise pace: about 0.2 /s" - OK
> "The RPM limit looks ahead." -> OK
>
> Q1 - lowering gradual as well. Let's not yet add the protective exception, only if flights show we need it.
> Q2 - yes. All the axises should really move gradually, that is what the S-curves are about. Some can be faster that
> others, but instantanous large changes are unrealistic and would cause jerky flight behaviour.
> Q3 - I cannot tell a raise rate, the logs show what I usually do.
>
> U63 - as recommended
> U64 - Nose between +-20 deg. For nose movement 10 deg/s is a lot, it's just 3 s to move 30 deg and a correction then
> is fighting a lot of momentum. I'm not sure if 5 deg/s is too slow. Look at the logs and suggest a value.
> Bank limits ok.
> U65 - as recommended
> U66 - as recommended
> U67 - as recommended

**Nose rates measured for U64** (main loop, `body-layer/logs/telemetry-analysis-scripts/noserate.py`, reference
flights 50 to 300 km/h, 341 nose changes of 5 deg or more; the flights include axis tests and recoveries, so the
large changes are not normal flight):

| nose change | changes | peak nose rate, median / 90th | average rate, median |
|---|---|---|---|
| 5-10 deg | 142 | 4.9 / 8.0 deg/s | 3.3 deg/s |
| 10-20 deg | 94 | 8.2 / 13.3 deg/s | 5.0 deg/s |
| 20-40 deg | 62 | 10.3 / 17.0 deg/s | 6.4 deg/s |
| 40-90 deg | 36 | 20.4 / 29.6 deg/s | 10.8 deg/s |

Suggested to the user: 6 deg/s peak nose rate, reached through the S-curve, so a 10 deg change takes about 3 s.

## Overspeed, nose rate, flying questions (user, verbatim, 2026-12-04)

Answers to: whether the law needs a rotor overspeed limit (amendment 2 had added a high-side line at 101 %); U68's
nose rate of 6 deg/s; the four flying questions (the nose dips slightly lowering out of a climb and comes up from level
after 0.5 to 1.5 s; any curve on the DCS axes; calm air in the reference flights).

> "whether the law also needs a limit for the rotor running too fast." -> no, not a problem in DCS simulation.
> 6 deg/s - OK
> lowering feel - that is acceptable
> axis setup id DCS - pitch, bank, pedals and collective are all linear in my setup.
> calm air - it was snowfall, -10 deg C. But how much that affects things in DCS is unknown. Presume data is valid for
> normal flight.

So: no high-side rotor RPM line (amendment 2's is withdrawn); U68 yes at 6 deg/s; the lowering feel matches; all
four axes linear (no curve to undo); reference flights in snowfall at -10 deg C, taken as valid for normal flight.

## Collective pace 5 s, U69, U70, diagrams OK (user, verbatim, 2026-12-04)

Answer to the main loop's correction that 0.2 /s on the cockpit scale (-1 to +1) is stop to stop in 10 s, and to
U69 (ground needs a climb: same pace?) and U70 (slower raise with engines spooled down?). Read by the main loop as: the
collective's top pace is full travel in about 5 s (0.4 /s on the -1 to +1 scale), small corrections slower within it;
a 2 s full-travel move is the pilot's, rare, and not Petrovich's normal flight, so U69 is the same pace with no
faster exception for ground; U70 no special rule, and the rotor RPM look-ahead takes engine RPM as an input.

> collective pace:
> - in normal flight small corrections and gradual changes, 0.2/s sounds reasonable. However if/when there is need for a
> quick response, I may move the collective 100% in about 2s. But that is rare and should not be part of Petrovich
> normal flight. 10s for 100% does sound very slow though. 5s is better.
>
> U69 - see above
> U70 - no special rule, let the rotor RPM law handle. Rotor RPM rule must take the engine RPM value as input, since that
> directly influences how much torque is applied to the rotor disc. If engine RPM is low, then rotor RPM protection
> needs to predict that a collective increase would have a far greater affect on rotor RPM than when engine RPM is
> normal/high.
>
> Diagrams OK.

## Cyclic pace (user, verbatim, 2026-12-04)

> For cyclic change rate, I cannot give a definitive value. Investigate the logs for how I move the cyclic during normal
> flight. I typically do many fast and small corrections while larges movemnts are more gradual.

## Engine factor start, top pace use (user, verbatim, 2026-12-04)

Answers to: (1) with the engines spooled down a raise out of a descent would start at 0.1 to 0.2 /s; is that the
"far greater effect" meant, or too timid? (2) an ordinary height change asks about 0.2 /s and 0.4 /s only when
several demands add up; right, or every collective movement free to use 0.4 /s? Not answered: whether the toy
check of the backstop at 0.4 /s should be a stated go/no-go before Stage 1 (main loop recommended yes; taken).

> 1 - use 0.2/s as starting value, test flight shows how it works. As engine RPM spools up, faster rate is allowed.
> 2 - everything free to use 0.4/s, but only us what is needed, not all changes need max rate

## Prevent, do not recover (user, verbatim, 2026-12-04)

Said after the plan check's finding that the control-left backstop (built at 0.8 /s for the sortie 15 nose-up) now
lowers at the 0.4 /s pace, and the main loop's amendment 2b making a toy test of that backstop a go/no-go before
Stage 1.

> The abnormal case - instead of planning options for recovery, let's plan how not to end up in abnormal case. Recovery
> from abnormal situations is out of scope.

## Abnormal attitude or VRS: hand back (user, verbatim, 2026-12-04)

Answer to: if he ends up in an abnormal state anyway (nose well beyond its limits, stick used up), hand back with
"your controls" and no recovery attempt, or keep flying the normal law?

> in abnormal attitude, VRS, hand back control immediately and say it aloud

## U71, today's law unchanged (user, verbatim, 2026-12-04)

Answers to U71 (hand back at nose beyond ±30°, bank beyond 60°, or under 40 km/h sinking faster than 6 m/s) and
whether today's law should get the same hand-back while it is still the default.

> U71 - OK
> today's law - leave it as it is
