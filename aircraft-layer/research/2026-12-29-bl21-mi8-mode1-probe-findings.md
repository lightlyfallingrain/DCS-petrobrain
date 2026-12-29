# Mi-8 controls, trims and vortex ring: measured (BL-21 stage 3)

DCS World video game add-on; simulated Mi-8MTV2, no real hardware. One flight, 2026-12-29, hot start,
`aircraft-layer/dcs-export/Export.probe-mi8-mode1.lua`. All 12 nudges ran without a guard stop.
Loaded weight was not logged. **Flown with the SAU without power** (user: the inverters were tripped
to get pitch and roll off). In normal flight SAU pitch and roll are always on, so the pitch and roll
effects and trims below are the bare aircraft's.

## Controls (settled)

`argument = k * command + b`, exact to 0.0001 on the ground. In flight a write landed on the
player's own position within 0.0001 on all axes; the Mi-24P's pedals land about 0.32 off.

| Axis | Command | Argument | k | b | Positive argument |
| --- | --- | --- | --- | --- | --- |
| Pitch | 2001 | 180 | 1 | 0 | nose up |
| Roll | 2002 | 181 | 1 | 0 | right bank |
| Pedals | 2003 | 266 | -1 | 0 | nose left |
| Collective | 2087 | 191 | -0.5 | 0.5 | up |

Signs match the Mi-24P's. The collective is `command = 1 - 2 * argument`. The ground sweep covered
±0.15 of stick and pedals and 0 to 0.2 of collective; the air nudges wrote up to 0.52 of collective.
Without hydraulic pressure the controls do not move (user, 2026-12-29).

## Effect of each control, per 1.0 of argument

First-order fit to nudges of 0.05 (collective 0.03), one per speed.

| Axis | 100 km/h | 150 | 200 | Damping, 1/s | Fit |
| --- | --- | --- | --- | --- | --- |
| Pitch, rad/s² | 1.30 | 1.52 | 1.65 | 1.0 to 1.6 | R² 0.997+, delay about 0.1 s |
| Roll, rad/s² | 3.9 | 3.8 | 4.3 | 4.5 to 5.3 | R² 0.98 |
| Pedals, rad/s² | 2.1 | 2.8 | 3.6 | 2.3 to 5.9 | R² 0.84 to 0.97, rough |
| Collective, m/s² | 15.0 | 16.8 | 14.0 | about 0 | R² 0.99 |

In command units the collective gives half: 7 to 8.4 m/s² per 1.0 (Mi-24P `lift_cell` 6.5). More
collective also raised the nose and yawed left.

## Level trim (means over 8 s, arguments)

| Speed km/h | Pitch | Roll | Pedals | Collective | Nose ° | Rotor % | Engines % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Hover | 0.23 | 0.21 | -0.35 | 0.53 | 5.3 | 96.2 | 92.8 |
| 56 | 0.05 | 0.19 | -0.15 | 0.39 | 5.6 | 96.8 | 89.6 |
| 103 | 0.05 | 0.09 | 0.03 | 0.30 | 5.3 | 97.0 | 88.3 |
| 147 | 0.00 | 0.00 | -0.07 | 0.36 | 0.4 | 96.6 | 89.5 |
| 194 | -0.13 | -0.06 | -0.12 | 0.49 | -1.8 | 96.2 | 91.9 |
| 232 | -0.21 | -0.09 | -0.18 | 0.60 | -3.6 | 95.7 | 94.0 |

Hover bank was 3.7° right and unsteady. Descent at 115 km/h and 7.8 m/s sink: collective 0.03,
rotor 99.6 %.

## Power

Climb at about 120 km/h. Collective 0.80 gave 9 to 10 m/s with the rotor falling through 94 to 91 %.
Full collective gave up to 15.6 m/s, but the rotor fell to 84.6 %, below the manual's 88 % minimum,
with the pedals at -0.97, almost at the stop. The generators tripped off line (user). At 0.75 in fast level flight the rotor held 94 %.

## Vortex ring

From a hover near 980 m above ground, collective lowered slowly, one entry:

- To about 6 m/s sink the build-up was gradual. Then, with horizontal speed 7 to 10 km/h and the
  collective lowered only a little further, sink went from 7 to 36 m/s in about 6 s, 39 at worst.
- Recovery by nose down and speed. From 6 m/s sink to level: 367 m lost in 18 s.
- **Airspeed is correct but does not mean forward flight here.** It read 116 km/h at 36 m/s sink:
  nearly all of the speed was downward, about 10 km/h was horizontal. A VRS limit keyed on indicated
  airspeed loosens as the aircraft falls. The law keys on it today (`flight_law_one.lua`, sink bound
  by `ias_kmh`).

## Seats (settled)

Both seats sit 4.0 m ahead of the aircraft's reference point; left is 0.6 m to the left, right 0.6 m
to the right. The lateral offset separates them; the forward offset cannot.

## SAU (AP-34B)

- Pitch and roll are one channel. Its panel has an ON button and no OFF button (user, `clickabledata.lua`).
  The module also defines an "Autopilot Off" button on each stick (args 183, 226); not tried.
- The manual (7.11): the SAU adds its own movement, up to 20 % of travel, without moving the stick.
  Moving the stick moves the attitude it holds. The IN-4 needles (args 122 to 125) show what it uses.
- It needs 36 V AC, so a generator trip also takes the SAU away.
- **Argument 783 (`lamp_AP_pitch_roll_on`) is the pitch/roll ON lamp, confirmed power-loss signal**
  (user from the cockpit, cross-checked against ED's `Devices_specs/MainPanel/lamps.lua`): lit
  when the SAU pitch and bank channels are on, dark when they are off. Its brightness knob
  (argument 870) is probably a float scale; a dimmed-but-nonzero reading still counts as lit.

## Second flight: SAU pitch and roll on (same day, air start)

The IN-4 roll and pitch needles moved, heading and altitude stayed at 0. No nudges: DCS did not load
the saved ground fit and the probe skipped them. Means over 8 s:

| Speed km/h | Pitch | Roll | Pedals | Collective | Nose ° | Bank ° | Sideslip ° | Ball | Rotor % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hover | 0.25 | 0.24 | -0.49 | 0.66 | 1.4 | 1.9 | - | -0.26 | 95.8 |
| 63 | 0.04 | 0.26 | -0.18 | 0.47 | 3.5 | 0.4 | -15.1 | -0.04 | 96.7 |
| 103 | 0.06 | 0.10 | 0.01 | 0.41 | 4.5 | 0.2 | -7.0 | -0.02 | 97.0 |
| 153 | -0.03 | 0.10 | -0.01 | 0.44 | 1.5 | 0.5 | -5.8 | 0.00 | 96.8 |
| 202 | -0.10 | 0.02 | -0.15 | 0.55 | -2.8 | -0.6 | -6.7 | 0.07 | 96.2 |
| 233 | -0.23 | -0.02 | -0.25 | 0.71 | -4.6 | 1.1 | -2.9 | -0.04 | 95.3 |

- The collective is 0.05 to 0.13 higher than in the first flight at every speed. A heavier aircraft
  would explain it; neither weight is known.
- **Sideslip with the ball centred (within 0.03):** about -8° at 100 km/h, -5 at 150 and 200, -3.5 at 230.
- **Climb at the rotor limit:** collective 0.92 held the rotor steady at 90.7 % for 10 s, climbing
  12 m/s at 120 km/h, pedals -0.87. So most of the collective is usable when raised slowly.

## Third flight: nudges with SAU pitch and roll on (same day, air start)

All 12 nudges ran. Weight not known.

- **A held stick settles at an attitude, not at a rate.** Stick moved 0.05 and held 3 s: the rate peaked
  after about 1 s (pitch 2 to 3 °/s, roll 2 °/s) and fell to about 1 °/s by 2.5 s, at every speed.
- Fit `rate' = a * stick + d * rate + h * attitude change`, about 0.15 to 0.2 s delay, per 1.0 of argument:

| Axis | Speed | a, rad/s² | d, 1/s | h, 1/s² | Attitude held per 0.05 stick | R² |
| --- | --- | --- | --- | --- | --- | --- |
| Pitch | 100 / 150 / 200 | 2.6 / 2.6 / 2.2 | -2.5 / -3.0 / -2.8 | -1.6 / -2.1 / -1.8 | 4.7° / 3.6° / 3.5° | 0.93 to 0.98 |
| Roll | 100 / 150 / 200 | 2.6 / 4.7 / 4.9 | -2.4 / -4.8 / -4.9 | -2.1 / -3.4 / -3.7 | 3.4° / 4.0° / 3.8° | 0.96 to 0.99 |

  Without the `h` term the fit fails (R² 0.71 to 0.85, wrong sign). The held attitude is extrapolated:
  after 3 s it was still moving slowly. The pitch row at 100 km/h slowed from 98 to 71 km/h meanwhile.
- Pedals and collective are as in the first flight: collective 14.7 to 15.4 m/s² per 1.0 (R² 0.998+).
- **Writes land off the command by the trim:** pitch 0.046, roll 0.008, the same at every speed; pedals
  and collective 0. After the hot start on the ground all four were 0.

## Not settled

- Effects at other weights, at bank, and in the hover (no nudges there).
