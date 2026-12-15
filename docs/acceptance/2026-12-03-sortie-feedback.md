# Reference flights 2026-12-03: one axis at a time, and breaks, hand-flown (BL-B150)

Petrobrain is a hobby add-on for the DCS World video game. Single-player.

Branch flown: `chore/ref-flight-telemetry` (logging only, Petrovich not flying). Logs, in the root
checkout and git-ignored: `body-layer/logs/telemetry-axis-and-breaks/<speed>kmh/`.

## The user's account, verbatim

> Folder name is speed I flew.
>
> First minute of every log file is flight setup. After that every even minute (about), I flew a
> manouvre (see below). I was late a couple of times, but even minute -00:05..+00:20 gets you all the
> per axis data. After every manouvre, I first recovered from the unusual attitude and then returned to
> desired flight state. That telemetry too can be valuable data on my control inputs, but the unsual
> attitude recovery must be separated and pretty much ignored, since that is not in Petrobrain scope.
>
> 50 km/h and 300 km/h logs are separeted into several flights. 50 km/h pitch caused such attitudes that
> I could not recover at slow speed. 300 km/h is at the limits on the Hind's performance and recovery
> from unusual attutudes pushes it too far.
>
> For every speed I flew, in order (unless I made a mistake in some flight):
> - cyclic back
> - cyclic forward
> - cyclic left
> - cyclic right
> - pedals left
> - pedals right
> - collective up
> - collective down
> - left break
> - right break
>
> Between all of them, first recovery to sane flight typically up to +00:30 then gaining altitude and
> returning to set speed.
>
> SAU was off.
>
> There's lots of good data here, both of the effects of each axis adjustment at different speeds and
> during the even minute +00:30..00:55 of me controlling the helicopter. Note on that, I did often climb
> fairly aggressively to get enough altitude back in that half a minute. Normally I would not climb quite
> that fast.

## Rules this sets for reading the logs

- Per-axis data: each even minute, −5 s to +20 s.
- Unusual-attitude recovery (up to about +30 s): separated and left out; out of Petrobrain's scope.
- +30 s to +55 s: the pilot flying, usable, but the climbs are steeper than the pilot's normal.

## Follow-up answers, verbatim (2026-12-03; 3 is the adjustable pedal stops)

> 1 - when I fly breaks, it's largely by feel and looking outside. There's no definite numbers to go by. On thing I noticed myself is that in slow speed breaks, I always accelerated to 200+ km/h. That is intentional in my flying, I had not thought of that before. For the altitude loss, let's say one third of AGL altitude at start of break is acceptable.
> 3 - they were off.
> 2 - the axis effects are pretty much the same in banks and climb/descend, just affects the transtaled coordinate frame. What more data do you need?

## Second follow-up, verbatim (2026-12-03)

1 is a slow break aiming for 200+ within the height allowance; 2 is the speed after a break; 3 is the
speed gain in a 250 km/h break.

> 1 - yes.
> 2 - hold the new speed.
> 3 - those are fine. From this flight test the Hind is controllable at 300+ km/h. We don't want to try and maintain anything above 280 km/h as such speeds are near the performance limits and I'd rather not have Petrovich fly those. So cap Petrovich controlled desired speed to 280 km/h IAS. Temporary faster speed is allowed, but the goal is to smoothly (slowly) return back to max 280 km/h.

## Third follow-up, verbatim (2026-12-03)

1 is a break that ends slower than the speed set before; 2 is an entry below 100 m AGL; 3 is taking the bank off
further against real ground.

> 1 - hold whatever we end up, I can always command a new speed
> 2 - yes.
> 3 - yes, urgent terrain avoidance wins always

## Plan decisions, verbatim (2026-12-03)

6 asks whether the roll-in collective drop should be smaller at 250 (recommendation given: keep it for now).

> U54 - ease bank first
> U55 - ok
> U56 - yes
> U57 - start flying to it during roll-out, but not before roll-out
> U58 - yes
> 6 - yes

Diagrams: *"diagrams approved"*. Question 6 was asked back as A (yes, smaller drop at 250) or B (keep today's):

> 6 - A

## On break height loss, verbatim (2026-12-03)

> Much of the break altitude loss comes from trading alt for speed. At 250 km/h, there's no need to accelerate, we're fast already.

## Plan-check answers, verbatim (2026-12-03)

1 is the fast-break nose limit (A: −15° at 200 and above); 2 is the 30° eased bank at every speed as a first cut; 3
is the roll-out edge for a mid-break command.

> 1 - A
> 2 - ok
> 3 - ok

## Stage 1 merge answer, verbatim (2026-12-03)

Asked: is up to about 107 m after a break near the 50 m floor acceptable until Stage 3 re-measures it? (A toy-plant
figure, high rather than low: 106.7 m with the counter on and a coupling of -0.1.)

> Yes. Ok to merge

## Card A (stage 1, `main`) and U61, verbatim (2026-12-03)

U61 asks whether one existing test may keep its changed test aircraft. U60 (a nose-up limit outside a lever raise)
was asked in the same message and is not answered in this reply.

> U61 - ok to rewrite.
>
>
> Normal flight after Stage 1 PASSES.

Not said: which card rows were flown. The speech log of the flight (root `body-layer/logs/speech-20261203-221930.jsonl`)
has, in order: speed 150, turns of 30 degrees, altitude 200, speed 100, speed 50, speed 250, speed 280, speed 150,
altitude 300, altitude 100, speed 200, one "break turn right". No flight trace has come back, so it is not confirmed
from a log that the deployed Lua was Stage 1 (a Stage 1 trace has `stick_lead=`). Not in the log: a direct
250 to 150 or 150 to 250 (A1), a hover, a left break, climb and speed together.

## Step back, verbatim (2026-12-03)

> hold, don't build yet

> Let's take a step back.
>
> We have the flight law.
> We have rules that guard against exceeding the aircraft limitations.
> We have rules that guard against flying into terrain.
>
> I'm not sure we need more rules. The behaviour should come from the physics and the flight control law. A break is not really a different rule set, it's just a faster turn with acceleration when needed.

## Simple break, and what the law must be, verbatim (2026-12-03)

Word choice from here on: "collective", not "lever".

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

## Balancing the other axes is part of the law, verbatim (2026-12-03)

The first line quotes the main loop's reply on the law.

> "Incremental control is sensitive to delay and noisy signals, and the nose diverges with aft stick at 250 and above."
> We also know what tends to happen when an axis value changes and what it needs for a balancing correction on the other axises. That must be part of the control law. And that too, does come from the lift vector direction, length and the gyroscopic forces caused by the rotor disc. The more blade angle, the more rotational torque it creates requiring tail rotor (pedals) to counteract it.
> This should not need extra logic, it comes straight from physics and therefore can be proactively adjusted early instead of just reacting to it late.

## Simple break: U62, the build and the tests, verbatim (2026-12-03)

> U62 - yes. OK to build break.
> OK to modify and remove related tests.

## A fluid law, not a fixed table, verbatim (2026-12-03)

> Control law. A table of data can be a good starting point for designing it, but I'm not so sure fixed values are the way to write the law.
> Through flying the Mi-24 in DCS I have learned a feel for what control movements are required. Nothing is ever exact, it all depends on flight state, surrounding terrain, what I need to do, how fast I need to change flight state. The are no fixed numbers that cna cover all this.
>
> I have learned how to move the controls to counter the effects. When I increase collective, I know how to move cyclic and pedals, but what amount approximately and then I have a feedback loop from what I *see* happen and then I adjust. The amounts how much each control must be moved varies by speed, attitude, what I state I want to reach and how quickly. Part of all this is that I don't let the attitude become uncontrollable. We can define numeric limits on what are allowed attitude angles, speeds, altitudes, etc. But within them, things are fluid and changing, and I'd rather have control law that handles a fluid and changing situation and adjusts to whatever the current flight state requires for smooth control. That way a sudden and fast pitch up (for example) is something that the control law should never allow to happen, even without any extra guardrails.
>
> For reference, if I accidentally cause sudden pitch up, then I immeaditely push the cyclic forward, by a lot, and lower collective. Lowering collective makes the lift vector short and therefore the resulting forces from incorrectly aligned lift vector are diminished. Cyclic forward in this situation is the corrective action to return to normal flight attitudes. Once attitude is normalized, I can then resume to manouvre to whatever values I was aiming for, now with more care. I don't mean we need to build this, rather that this is the mechanism how the lift vector affects the airframe.

## Pace, what goes wrong first, and learned constants, verbatim (2026-12-03)

Asked: (1) is *"now with more care"* the general rule: the pace of any change slows when the aircraft is not following as
expected, and picks up when it is; (2) what he notices first when it starts to go wrong; (3) what sets the pace at the start.

> 1 - yes, that is a good general guideline
> 2 - undesired movent and rate of movement. Fast rate means a fast correction is needed. Small amount of undesired movement is not critical as long as it eventually stabilizes.
> 3 - by what is pressing. For Petrovich we have practically two: normal flight and break turns.
>
> Additional point. We *can* gain some values and data to base the changes on. It could be a good idea to keep per aircraft type constants in persistent memory (BL-8 stuff). Ones that could change (be overwritten) over time as the control law "learns" and obviously read at mission start into the law. This would be a backlog item. But do give you opition on this first.

## Learned constants dropped, verbatim (2026-12-04)

> alright, keep the per aircraft values. drop the idea about learing during flight and the aircraft memory.

## Acceleration eases before the bank in a slow shortage, verbatim (2026-12-04)

Asked: is it acceptable for the simple break that, when power runs out slowly, the acceleration eases before the bank?

> is acceptable. let's re-examine after we get the control law fixed.

## Start the law change, verbatim (2026-12-04)

> while the simple break is being done, start the workflow for the lift vector law change. It needs an ID too, Stage X or backlog id.

Main loop: the ID is `BL-B154`, filed 2026-12-03.

## What gives first, and hands, verbatim (2026-12-04)

The numbers are those of the four questions asked with the start of the law change (explore notes, "Not answered yet"):
1 what gives when everything cannot be had; 2 lowering the collective at speed; 3 turn, climb and acceleration together;
4 what Petrovich does now that must not be lost (to be rephrased).

> 1 - The axis (or other value) that is most in danger of becoming out of control is priority. What is in control/stable gives.
>   - full collective and still sinking: the real question is altitude and speed.
>     - At low speed full collective and sinking is VRS and the only way out is lowering collective and accelerating. Intention here is to design Petrobrain so that we do not end up in VRS and recovery from it is out of scope.
>     - At not-low-speed full collective and sinking is either too much pitch down or too much bank, either of which can tilt the lift vector so much that the vertical componen cannot overcome gravity. Inertia is a possibility when arresting a fast descend.
>   - pitch controls speed (together with collective) so abnormal pitch correction is priority. Without speed correcting anything else becomes much more difficult and potentially impossible.
>   - excessive bank can cause significant loss of altitude and therefore must be corrected. Collective cannot compensate lift from altitude when lift vector is tilted so much that the vertical component cannot change much.
>   - at hover, (left) yaw can easily run away and must be arrested before it does. At hover pitch and bank are stable.
>   - if/when rate of change exceeds what cyclic/pedals can compensate, collective must come down since it controls the magnitude of forces affecting the aircraft.
>
> 2 - I correct simultanously with cyclic and pedals by what I expect is needed. Then I observe and correct by how I see the aircraft behave.
>
> 3 - All at once. Full collective as near as rotor RPM limit allows.
>
> 4 - I dont' understand the question, rephrase

## Pace near ground, deviation allowed, what to keep, verbatim (2026-12-04)

Asked: (1) ground close, which pace (suggested: as quick as he can keep in hand, no easing when the climb lags); (2) held 250,
"altitude 500", collective at the rotor RPM limit: speed sags, or climbs slower and holds 250; (3) the new law first only
above about 100 km/h, chosen before the flight, slow flight and hover last; (4) which of today's flying must be at least
as good; (5) the reading of "most in danger" (not answered). The last paragraph answers the main loop's "lowering" line.

> 1 - as suggested
> 2 - we had an earlier rule about allowed temporary x % deviation. (10%? 20%?) use that here. speed is allowed to drop by that amount temporarily, accelerate back to speed when able. This goes for other things too, a temporary deviation of x % in an another parameter is allowed to reach a new set target. Heading I'd like to keep quite stable though.
> 3 - yes.
>
> 4 what I especially like currently
> - take over and hand back - current style, hold flight state
> - terrain avoidance and radar altitude following
> - SAU on/off
> - I expect everything else to work too, eventually, behaviour wise. But the underlying logic changes and that is fine, I will re-examine and give feedback and maybe new is better than old.
> - landing/takeoff are out of scope. It is pretty cool it worked, though.
>
> Generally, prioritize aircraft control in normal flight. Once that's ok, break turns are just a special case, a faster turn. Hover may need extra attention, we need it too. Normal aircraft control includes protection against terrain and departure from controlled flight, but preferably as aspects of the control law, not something that slaps on to it.
>
>
> "Lowering the collective: cyclic and pedals move with it by what's expected, then watch and correct. No waiting." -> raising collective as well, just to be clear. And in the other direction too, pitch up/down for deceleration/acceleration moves the collective at the same time by an appropriate amount.

Question 5 ("most in danger": how fast it is going wrong, against how much control is left to stop it), answered after the rest:

> 5 - yes you read it correcly

## Simple break paused, 60 m test, verbatim (2026-12-04)

> put the simple break on pause. I'll come back to it once the control law is rewritten and we get to break behaviour with it.
> What did that test test?

> mark know failure and let's re-examine with the rewritten control law once we get to break behaviour

## How the lift vector turns the airframe, verbatim (2026-12-04)

> clarification of helicopter physics:
> The airframe *hangs from* the rotor disc. I'm not exactly sure where CG is, but it's about direcly below the rotor axel in direction of airframe coordinate vertical. Lift acts on the rotor blades, ie. the rotor disc if we simplify a bit. Therefore lift vector is 'attached' to the center of the rotor disc.
> Center of Gravity (CG) is the pivot point around which all the forces affect. Wherever lift vector is pointing and how long it is, causes momentum on the aircraft frame with CG as pivot point. Similarly rotor induced rotation momentum acts around CG and the tail rotor (far back so that it creates enough momentum force) counters it or controls the yaw force.
> The lift vector always affects the forces on the *rotor disk*. Since rotor disc is on top of the aircraft and both are connected, the airframe follows wherever the rotor disc goes. The airframe does induce drag and other aerodynaical forces. The Hind does have stub wings that create some lift, especially at high speed.
> So the lift vector law must control the lift vector in order to conrol the forces it effects on the airframe and the airframe pivots around its CG.
> From these dynamics in physics follow how the control axis must move in order to achieve desired lift vector and from that forces that cause the airframe to rotate around it's axises in a desired way. Of cource lift vector also couses vertical speed depending on how much vertical componen it has as opposed to gravitational force.

Added by the user shortly after:

> Speed vector is attached to CG

## Gradual collective, rotor RPM, verbatim (2026-12-04)

On Diagram 2 of the review page ("plenty of stick left, the collective is free"):

> "plenty of stick left, the collective is free" -> rapid collective increases lead to rapid rise of rotor blade
> load, that leads to drag on the blades slowing down the rotor -> rotor RPM limit. So, collective is not bound by
> cyclic only, but also by the engines capability to maintain rotor RPM. Petrobrain should aim for gradual collective
> movements, we're building for normal flight, hard manouvres are left for the player to fly.

## Gradual on every axis; U63 to U67, verbatim (2026-12-04)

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

## Overspeed, nose rate, flying questions, verbatim (2026-12-04)

Answers to: whether the law needs a rotor overspeed limit (amendment 2 had added a high-side line at 101 %); U68's
nose rate of 6 deg/s; the four flying questions (the nose dips slightly lowering out of a climb and comes up from level
after 0.5 to 1.5 s; any curve on the DCS axes; calm air in the reference flights).

> "whether the law also needs a limit for the rotor running too fast." -> no, not a problem in DCS simulation.
> 6 deg/s - OK
> lowering feel - that is acceptable
> axis setup id DCS - pitch, bank, pedals and collective are all linear in my setup.
> calm air - it was snowfall, -10 deg C. But how much that affects things in DCS is unknown. Presume data is valid for
> normal flight.

## Collective pace 5 s, U69, U70, diagrams OK, verbatim (2026-12-04)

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

## Cyclic pace, verbatim (2026-12-04)

> For cyclic change rate, I cannot give a definitive value. Investigate the logs for how I move the cyclic during normal
> flight. I typically do many fast and small corrections while larges movemnts are more gradual.

## Engine factor start, top pace use, verbatim (2026-12-04)

Answers to: (1) with the engines spooled down a raise out of a descent would start at 0.1 to 0.2 /s; is that the
"far greater effect" meant, or too timid? (2) an ordinary height change asks about 0.2 /s and 0.4 /s only when
several demands add up; right, or every collective movement free to use 0.4 /s? Not answered: whether the toy
check of the backstop at 0.4 /s should be a stated go/no-go before Stage 1 (main loop recommended yes; taken).

> 1 - use 0.2/s as starting value, test flight shows how it works. As engine RPM spools up, faster rate is allowed.
> 2 - everything free to use 0.4/s, but only us what is needed, not all changes need max rate

## Prevent, do not recover, verbatim (2026-12-04)

Said after the plan check's finding that the control-left backstop (built at 0.8 /s for the sortie 15 nose-up) now
lowers at the 0.4 /s pace, and the main loop's amendment 2b making a toy test of that backstop a go/no-go before
Stage 1.

> The abnormal case - instead of planning options for recovery, let's plan how not to end up in abnormal case. Recovery
> from abnormal situations is out of scope.

## Abnormal attitude or VRS: hand back, verbatim (2026-12-04)

Answer to: if he ends up in an abnormal state anyway (nose well beyond its limits, stick used up), hand back with
"your controls" and no recovery attempt, or keep flying the normal law?

> in abnormal attitude, VRS, hand back control immediately and say it aloud

## U71, today's law unchanged, verbatim (2026-12-04)

Answers to U71 (hand back at nose beyond ±30°, bank beyond 60°, or under 40 km/h sinking faster than 6 m/s) and
whether today's law should get the same hand-back while it is still the default.

> U71 - OK
> today's law - leave it as it is
