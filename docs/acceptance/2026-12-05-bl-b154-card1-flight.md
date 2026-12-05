# BL-B154 card 1 flight: the one law after amendment 4 (2026-12-05)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user in the
cockpit. Code: `feature/bl-b154-one-law` at `de21c267` (root detached there; `f57469cd` adds only the review).
Mission: over the sea (500 m AGL = 500 m MSL), calm air, all SAU channels off, `MAX_TURN_BANK_DEG` 30 (U76).
Recorder session `b154-card1` (repo root `docs/acceptance/logs-2026-12-05/b154-card1/`, git-ignored). The session's
files hold two missions: the first (t restarts) ran the old test-branch Lua because Windows was on the wrong branch;
only the second mission is the new law. Readings below are the second mission only.

## The user's words, verbatim

- *"windows was on wrong branch. Corrected. Mission restarted, try again."*
- *"5 deg overshoot is not bad, but it does cause a little bit of oscillation back and forth before stabilizing.
  Acceptable, but I'd prefer S-curve without oscillation for all the alt,speed,heading goals."*

## Readings (main loop, from the trace)

"Past goal" = furthest the nose went beyond the goal heading; settling = largest |error| from 10 s and 20 s after
the roll-out (|bank| < 5 deg).

| | 200 km/h | 250 km/h |
|---|---|---|
| Hold (30 s / 25 s) | bank sd 2.9 deg, heading -3.5..+5.2 deg, stick still (+-0.004) | bank sd 0.22 deg, heading -0.6..+0.1 deg |
| 20 deg turn | 6.8 past; 3.3 / 1.4 | 8.3 past; 2.5 / 1.2 |
| 30 deg turn | 5.6 past; 2.4 / 1.3 | 5.4 past; 2.3 / 1.4 |
| 90 deg turn, each way | 7.9 and 7.7 past; 3.3 / 1.5, 3.1 / 1.8 | 6.6 and 6.3 past; 1.8 / 0.9, 2.6 / 1.6 |
| Height during turns | 497-502 m | 496-502 m |
| Collective (lift) max; rotor RPM min | +0.49; 94.3 % | +0.92; 90.0 % |

Old law on the same morning: 43 deg past on a 90 deg turn, 9-13 deg on 20-30 deg turns.

**Where the overshoot is (90 deg turn 100 -> 190 at 200 km/h, t 212-262 s):** the heading reference ended 0.3 deg
past (190.3); the steered heading (direction of flight) 3.3 deg past (193.3); the nose 7.9 deg past (197.9). The
pedals stayed at +0.35 while the bank came off (t 226-230) and eased only as the ball moved: the nose overruns the
direction of flight at roll-out. The reference is a clean S-curve; the remaining swing is the yaw side.

**`k_ball_pedal` tried in flight (90 deg turns at 200 km/h):** 0.3 -> 7.9/7.7 past, settle +20 s 1.5/1.8; 0.6 ->
6.4/7.0, 2.2/2.0; 1.0 -> 9.6/6.4, 3.7/2.1. Not the lever; left at 0.3. `rho_d_scale` not tried (pedal with
collective is asymmetric left/right turns, so it cannot cure a symmetric overrun).

**After amendment 5, on U80 and how he speeds up (user, verbatim, 2026-12-05):** *"Let that 10 deg nose down
for accel build, test will tell how it behaves. For information, I might fly it like this: acceleration 200 to 250
km/h, push nose down, at the same time pull full collective, adjust vertical speed with pitch while maintaining
full collective, ease off pitch and collective smoothly to maintain 250."* So the 10° cap is built and the next
card judges it. Not yet in the plan: in his technique the collective is held at full **on purpose** and the
height is flown with the nose during the speed-up, where card 1's law, with the collective on its stop, took
the forward acceleration away and handed it back (the two nods). For the design pass after the next card.

**Then, on fixed limits (user, verbatim, 2026-12-05, after the amendment 5 build):**

> From what I said would follow:
> - at fast speed, there's not much additional collective range left, so full collective gives best acceleration
>   and pitch controls altitude.
> - at slow speed, acceleration can be fast if using lots of collective (rpm allowing) and pitching nose down to
>   control alt. Speed vector will then get significant forward component. To get going from a slow speed, I might
>   pull full or near full collective while pushing nose down to -30 deg. Once speed builds up, bringing nose up
>   and reducing collective and then smooth accel to desired speed. In this case, speed change is the goal, so alt
>   may vary the specified 10%.
>
> If climbing at fast speed, collective may not be enough, so pitch up a bit, allow speed to bleed off a little,
> then reaccelerate once at desired alt.
>
> With this I'm trying to demonstrate that fixed values and limits are not the best solution. There are situations
> where more than -10 deg pitch down makes sense. Or full collective. Or 60 deg bank. On the other hand pitch over
> 50, bank over 80 likely causes loss of control, so some limits are necessary.
>
> I still emphasise that we need to control the lift vector as it affects the speed vector. And instead of fixed
> limits on anything I'd prefer smooth controlling towards set goals. If one param/axis starts to lose
> controllability the others compensate by easing off the load.
>
> You can offer counter opinions and other options.

**Answer (user, verbatim, 2026-12-05):** *"Option A. Priority is getting a working mode 1. Once the law is proven to
work in normal cases, we can tune what the limits are and how they are handled. We might have flight modes: smooth,
normal, performance. That'd make a lot of sense. That would then decide how fast the transitions to set goals
should be. Using those, hover would always be smooth."* So: card 2 flies today's amendment 5 build; the margin law
and the flight modes (smooth / normal / performance, setting how fast transitions to goals are; hover always
smooth) come after the law is proven in normal cases.

**For the next design pass:** the pedals in a turn follow behind (the build's list); with the user's look-ahead
principle and *"S-curve without oscillation for all the alt,speed,heading goals"*, the pedals should lead the
roll-out (expected pedal from the wanted turn rate's change), not wait for the ball.
