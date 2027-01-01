# Gazelle Mode 1: first flight by Petrovich (BL-22 stage 3)

DCS World video game add-on; simulated SA342M, no real hardware. Flown 2027-01-01 at `32f20ef97`,
same mission and load as the [probe flight](2027-01-01-bl22-gazelle-mode1-probe-findings.md), 434 to
500 m AGL, 97 to 153 km/h, 401 s with the PA off. Raw data: root checkout,
`docs/acceptance/logs-2027-01-01/gazelle-first-flight/` (git-ignored).

## How it flew

- No guard trip, no torque lamp; torque at most 80 %, rotor 99.1 to 100.2 %.
- **Hold:** at 120 km/h within 0.2 m and 1 km/h over 20 s. At 150 km/h the nose rocks ±0.5° every 4 s,
  ±1° during the nudges. The user: *"so small that it's not significant"*. Not to be tuned for.
- **Turns:** 30° right with 19° of bank while climbing 65 m at 5 m/s, torque 78 %; 180° left at 20°
  while slowing from 150 to 97 km/h, height within about 1 m.
- **PA switch (argument 31):** read off in the first trace row of the take, and on 0.04 s after the
  hand-back. The user: *"PA at hand back worked"*.
- **Hand-back:** the stick went from his trimmed position (roll -0.08) to centre, and with the PA on
  the aircraft rolled 18° right in 1.8 s and pitched up 4°, until roll stick was applied. The PA
  does not hold the aircraft against an off-trim stick.

## Level trim (arguments)

| Speed km/h | Pitch | Roll | Pedals | Collective | Nose ° | Torque % |
| --- | --- | --- | --- | --- | --- | --- |
| 100 | 0.04 | -0.08 | 0.10 | 0.40 | -1.5 | 53 |
| 120 | 0.04 | -0.09 | 0.02 | 0.40 | -1.6 | 52 |
| 150 | 0.10 | -0.11 | -0.05 | 0.43 | -3.1 | 54 |

## Effect of each control, against the shipped values

Nudges of 0.05 under his own closed loop. Roll and pedals: mean over the first 0.30 and 0.15 s, damping
not removed, so these read **low**. Pitch: fit over the pitch nudges, R² 0.88. Collective: R² 0.97 to 1.00.

| Axis | 100 km/h | 120 | 150 | Shipped |
| --- | --- | --- | --- | --- |
| Pitch, deg/s² per 1.0 of stick | 123 | 108 | 73 | 155 |
| Roll, deg/s² per 1.0 of stick | 306 to 321 | 247 to 330 | 225 to 246 | 585 |
| Pedals, deg/s² per 1.0 | 60 to 69 | 69 to 113 | 189 to 353 | not measured |
| Collective, m/s² per 1.0 of command | 4.1 | 4.1 | 3.7 | 4.0 |

Pitch damping 1.1 to 1.4 /s. **Collective is right. Pitch is set too high** and falls with speed. Roll
is probably fine: with the probe's damping of 4.5 to 5 /s the low reading is expected.

## Still to measure

Everything below 97 km/h, and the climb up to the torque line.
