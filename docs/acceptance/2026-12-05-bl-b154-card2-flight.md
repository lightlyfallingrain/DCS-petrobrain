# BL-B154 card 2 flight: the one law after amendment 5 (2026-12-05)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user in the
cockpit. Code: `feature/bl-b154-one-law` at `3d53c1ef` (root detached there; export version `2026-12-05b`, confirmed
in flight by the new `one_law__turn_ped_scale` and `one_law__speed_accel_cap_mps2` keys being accepted). Mission:
over the sea (500 m AGL = MSL), calm air, all SAU channels off, `MAX_TURN_BANK_DEG` 30 (U76). Recorder session
`b154-card2` (repo root `docs/acceptance/logs-2026-12-05/b154-card2/`, git-ignored), one mission, t 0 to about
1180 s. Each goal was sent with `--wait`, then held 45 s.

## The user's words, verbatim

- *"windows up"*
- *"stop flight"* (after the readings below were reported; the hand-back got no reply and the trace had stopped,
  so the mission was likely already stopped)

## Readings (main loop, from the trace)

Go = 1.15 (6) with U79 answered. "Past" = furthest beyond the goal; "+10 s" = largest |error| from 10 s after the
roll-out (|bank| < 5 deg) to the next command.

**Turns** (bank limit 30 deg)

| | 200 km/h | 250 km/h |
|---|---|---|
| 20 deg each way | -0.22 (short) / 0.11 past; +10 s 0.29 / 0.43 | 0.63 / 0.97 past; +10 s 0.45 / 0.46 |
| 30 deg each way | -0.26 / 0.04; +10 s 0.38 / 0.53 | 0.83 / 0.98; +10 s 0.49 / 0.46 |
| 90 deg each way | -0.25 / -0.17; +10 s 0.42 / 0.41 | 0.77 / 1.21; +10 s 0.49 / 1.06 (last turn cut at 48 s by the speed change) |
| Back through goal | 0.29 to 0.54 | 0.45 to 0.49 |
| Height in turns | 498-502 m | 497-504 m |

Card 1 (same turns): 5.4 to 8.3 deg past, +10 s 1.4 to 3.3 deg.

**Holds** (last 25-35 s before the next command): bank sd 0.02 to 0.09 deg, heading within 0.2 deg, stick still
(pitch output sd 0.0003 to 0.0006). One window at 250 km/h, 0-26 s after the last 90 deg turn, bank sd 1.7 deg
(not a 40 s hold).

**Height changes** (200 km/h)

| | past (go 2 m) | back | to within 2 m | nose | rotor RPM min | achieved / asked up-accel |
|---|---|---|---|---|---|---|
| 500 -> 600 m | **3.66 m** | 0.45 m | 18.4 s | -2.9..-1.1 deg | 92.2 % | 0.78, 0.27 s later |
| 600 -> 500 m | **2.83 m** | 0.35 m | 20.4 s | -2.1..+1.4 deg | 95.6 % | 0.69, 0.08 s later |

**Speed changes** (500 m)

| | past (go 3 km/h) | back (go 1) | to within 1 km/h | lowest nose (go -10 deg) | nose reversals > 2 deg | height |
|---|---|---|---|---|---|---|
| 200 -> 250 km/h | 1.50 | 0.00 | 18.6 s | -9.7 deg | 1 | 496.0-503.2 m |
| 250 -> 200 km/h | 2.00 | 0.20 | 18.7 s | -4.7 (up to +5.4) | 1 | 496.8-504.0 m |

Card 1's 200 -> 250 km/h: nose -14, -4, -14, -7 deg, collective to its stop, rotor 88.6 %.

## What held the collective on the descent (main loop, from the trace and the code)

600 -> 500 m, t 472-478 s: the collective output sat at exactly -0.50 (`u_c`; trace `out_collective` +0.50 in the
inverted cockpit domain, `ol_xc` -0.5002) while the law asked -0.6 to -1.0 m/s^2 and got about -0.2; sink 6.1 to
7.0 m/s against the plan's 7.8 m/s, 9 m behind the plan at 10-12 s. The bound is `routine_collective_min = -0.5`
(`flight_profile.lua`, shared with today's law), applied as the solver's lower collective bound in
`flight_law_one.lua` (`floor_c = math.min(prev.c, profile.routine_collective_min)`). Its source, in the profile
comment: the user's *"I fly about 8-10 m/s at 200 km/h. That's about 30% of collective"* (= -0.4) plus 0.1 of room
(U35, debug-2026-11-30-s12.md); the comment equates -0.5 to 25 % of collective. On card 2, at 200 km/h at sea
level, -0.5 gave 6.1-7.0 m/s. The height plan does not know this bound, so it plans a sink the collective is not
allowed to give. The climb hit no hard bound (the collective's 0.4 /s raise pace at the start only).

**User, verbatim, on this finding:** *"You said about 30 % collective gives 8–10 m/s. -> speed dependent. This is
again why I resist fixed numeric limits. In helicopter everything affects everything else and a fixed limit like
this will sometimes be appropriate and sometimes cause unwanted behaviour."*

Origin of the floor, for the design pass: sortie 12 (2026-11-30) Petrovich dropped the collective to minimum for
seconds; the user then gave the routine rate (*"descend rate - I fly about 8-10 m/s at 200 km/h. That's about 30%
of collective that I use."*, `docs/acceptance/2026-11-30-sortie-feedback.md`), and the floor was built from it.

**Proposal put to the user** (main loop): limits on goals (how fast a goal may change), margins on controls (no
fixed control positions); for amendment 6: (1) drop the fixed collective floor from the one law (today's law keeps
it, U71); (2) a rotor overspeed guard instead; (3) the height plan built from what the collective actually delivers,
learnt in flight.

**User, verbatim, 2026-12-05:** *"1 - yes. 2 - no, DCS does not simulate rotor overpeed adverce effects. Therefore
we do not need to guard against it. Keeping it a little bit simpler. 3 - yes. If the aircraft lags behind the
S-curve, do not overcorrect, instead shift the S-curve end time forward so that it matches what the aircraft is
giving. Once the actual performance and the goal S-curve align, then the rest of the climb/turn/acceleration can be
flown smoothly. Chasing a curve the aircraft is behind on will lead to overshoots and oscillations easily. This must
not cause lazy changes where reaching a goal is overly slow, but aligning the curve to what the aircraft cna
actually provide, dynamically in the air."*

Trace note for the design pass: the height reference's wait clock (D4-1, `ol_wait_h`) stayed at 1.0 for the whole
flight ("height clock slowed 0.00 % of steps", replay tool), although the aircraft ran up to 4 m (climb) and 9 m
(descent) behind the plan.

## Verdict against the go

- Turns, holds and speed changes: **met**.
- Height changes: **not met** (2.8 and 3.7 m past against 2 m), well inside the user's +-10 % of height. The lift
  row again delivered 0.69 to 0.78 of the upward acceleration asked (card 1: 0.74); the amendment 5 build found the
  toy delivers about 0.97 with the same law (D5-5: not the law's arithmetic). Cause still open: the next design item.
