# BL-B154 flight: law values in flight (2026-12-05)

DCS World video game add-on: the simulated Mi-24P. Branch `test/bl-b154-flight-values` (+ tool fix on
`test/bl-b154-flight-tool`), recorder session `b154-values` (root `docs/acceptance/logs-2026-12-05/b154-values/`).

## The user's words, verbatim

- *"cyclic keeps moving in a circular fashion *constantly*, not good"* (set 1: k_rate_pitch 2.5 /s, stop-distance
  generator, stick bound 1.5 /s, w_pitch 1.0; 200 km/h, 500 m AGL, after the climb from 330 m).
- On k_rate_pitch 1.5 /s: *"about still, acceptable."*

- On the main loop calling a full-collective climb a "sane values" breach: *"not necessarily. 100% colletive can be
  used, if it does not interfere with other aircraft parameters. Seek to previously set vertical speed target and that
  determines used collective. 100% is ok as long as it does not lead to other problems like rotor RPM dropping too
  low, or the other axises going out of control."*
- On 89.1 % rotor RPM in that climb: *"89% rotor RPM is fine. Keep the current RPM floor (I think it was 88%)."*
  (It is: the one law's rotor RPM line `rpm_zero_pct` = 88.0 %, `flight_profile.lua` one_law.)
- On the turn overshoots and wander: *"We are getting some pilot induced oscillation
  (https://en.wikipedia.org/wiki/Pilot-induced_oscillation). SAU would be excellent at dampening and stabilizing that.
  Do a small test of that, turn on/off individual SAU channels and see what the effect is."*
- *"H channel is for holding a *heading*, cannot be used in turns."*
- *"note that each channel tries to stabilize to the setting it was at when turned on."*

- On the hand-back at the end (t about 2133 s: bank to 49°, nose to +27° then −20° within 4 s of "You have
  controls"): *"I was not paying attention and had my joystick in a bad position, that caused it. No need for
  actions."* (The trace agrees: the roll stick reads 0.305 in the first row after the hand-back, where the law
  had held 0.004.)

## Readings (main loop, from the trace)

- Take at 166 km/h, 323 m AGL, climbing +3.4 m/s: level within about 4 s (floor fix: the law can ask down).
- Goal 500 m / 200 km/h: settled at t=191 s (498 m, 200 km/h).
- Set 1, last 20 s to t=197.5 s: stick pitch and roll both carry a 1.3 Hz component (pitch dominant, travel
  0.031 /s; roll 0.020 /s); pitch-roll correlation 0.37. Bank wanders -4.8 to +8.7 deg at 0.05 Hz.
- Stick circle by pitch rate gain (15 s windows, 200 km/h, 500 m): 4.0 /s -> pitch stick fast part +-0.25 at 1.13 Hz,
  travel 0.98 /s, nose rate sd 1.24 deg/s; 2.5 /s -> +-0.05 at 1.33 Hz, 0.20 /s, 0.21 deg/s; 1.5 /s -> +-0.001,
  0.006 /s, 0.01 deg/s. Roll stick follows pitch's frequency (coupled). Kept at 1.5 /s.
- Steps (0.05) at 1.5 /s: ok, t 305.8-348.1.
- Heading 51 -> 141 (stop-distance generator): heading reached 184 (43 deg past), bank to 38 deg, back to 132, then
  settled within +-4 deg. At the goal the law still asked 36 deg bank and 4.9 deg/s: the reference ran past the goal.
- Heading 141 -> 51 with the committed generator (gen_stop_distance 0): 29 deg past, then a sustained swing of about
  +-35 deg (period ~28 s), bank to 43.7 deg (over the 40 deg limit). Switched back to 1 at t=511: two more swings
  (86, 43) then within +-5 deg by t=550.
- Height 500 -> 600 -> 500 (stop-distance generator): 605 m peak (+5 m), 496 m low (-4 m), each ~25 s, climb and
  descent ~6.5-7.4 m/s. Collective (lift terms) reached +1.00, its stop, for ~6 s in the climb.
- In that climb (t 579-592): rotor RPM 95.8 % before, low 89.1 %; the law's limiter switched from pace to the rpm
  line; nose -3.1 to -1.3 deg, nose rate within +-0.9 deg/s, bank -4.3 to +10.9 deg, speed 200-203 km/h; vertical
  speed 3.6-7.0 m/s.
- 250 km/h, 500 m (k_rate_pitch 1.5, stop-distance generator): hold, 15 s: stick +-0.001, nose rate sd 0.04 deg/s.
  Steps t 1112.6-1155.2 ok: nose -6.5 to -4.1 deg, bank +-2.5 deg, height 500.6-502.5 m.
- Heading 51 -> 81 at 250 km/h: 93.8 (12.8 deg past), bank to 34.9 deg; roll-in 7 deg past the wanted bank (32.7
  vs 25.6 at t=1169). Unlike the 90 deg turn, the wanted bank came off at the goal (1.9 deg at 82.9); the aircraft's
  bank lagged (11 deg at 83, 6.8 deg at 92). Then +-3 deg swings, period ~15 s, dying slowly; height 495-503 m.

### SAU channel test (250 km/h, 500 m, k_rate_pitch 1.5, stop-distance generator; B off throughout)

Buttons pressed through `/command/cockpit_switch` (device 10, autopilot_commands 3001-3015). 20 s hold after 8 s
settling; 20 deg turn, 35 s window. "Stick fast" = stick movement faster than 1 s, amplitude.

| SAU | hold: bank sd, deg | hold: stick fast pitch / roll | turn: past goal, deg | turn: stick fast pitch / roll |
|---|---|---|---|---|
| off | 0.33 | 0.001 / 0.001 | 12.1 | 0.005 / 0.015 |
| K | 3.67 | 0.005 / 0.009 | 4.0 | 0.042 / 0.076 |
| T | 2.27 (after the turn before) | 0.001 / 0.001 | 14.6 | 0.027 / 0.021 |
| H (hold only) | 1.09 | 0.001 / 0.001 | - | - |
| K+T | 1.56; roll rate sd 5.51 deg/s | **0.180 / 0.255** | 3.5 | **0.204 / 0.276** |

K+T made the stick shake (roll stick travel 1.0-1.2 /s); all channels off at t~1715, stick back to 0.001-0.002.
Reading: each channel holds the attitude it had when switched on (the user), so in a turn K resists the law's new
bank: overshoot smaller, stick busier. With K+T the two loops fight. As a damper the SAU's reference would have to
follow the law (trimmer press or re-engage at the new attitude); not tried.

### The user on the SAU's place in mode 1 (verbatim, after the channel test)

*"The real use case for SAU in Mode 1 is satabilization of current attitude, removal of the pilot induced
oscillation. But for that to work, the controls must we fairly static, certainly not oscillating like the cyclic was in
the test. Therefore, when changing attitude deliberately, either the trimmer must be kept pressed, or the channel
swithced off. When desired attitude/heading is reached and is fairly stable, then SAU can stabilize it (if the contorl
axises are fairly stable so that SAU and the law do not fight each other).*

*First priority is to get the Mode 1 fying to work. SAU would be usefull for reducing pilot induced oscillation without
us having to build that into the law."*

### Altitude of this flight, and the next mission (user, 2026-12-05, verbatim)

*"I just realized that the test mission was about 500 m AGL, but about 1500 m MSL. I moved the starting point over sea,
so next time AGL will equal MSL. I'm expecting there may be some effect from the altitude change, but not significant.
This is for information so that if there is unexpected difference in the values, this is one probable cause. No need
for actions now, information for future."*

So every number above was flown at about 1500 m MSL (trace `m_alt`); the next flight is over the sea, at about 500 m
MSL. A difference between the two flights (power margin, collective on its stop, rotor RPM, stick effect) has this as
one probable cause.
