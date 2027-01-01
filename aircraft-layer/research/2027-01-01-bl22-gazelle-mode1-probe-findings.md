# Gazelle controls, trims and rotor: first measurements (BL-22 stage 3)

DCS World video game add-on; simulated SA342M, no real hardware. One flight, 2027-01-01, hot start,
PA channels off, TRIM switch on, `aircraft-layer/dcs-export/Export.probe-sa342-mode1.lua`. Loaded
weight was not logged. Probably the module's quick start `Tanks_static_en.miz`, whose start point is
18 m from the logged one: SA342M with 4 HOT3 and the IR deflector, 291 kg of fuel at the start, 20 °C,
no wind or turbulence.

**Quality:** first data. The user: *"the Gazelle is so finiccy that keeping it stable without autopilot
is difficult. Good enough for first data, but needs more measurements that you can fly and control."*
Controls, seats and lamp behaviour are settled; trims and control effects are rough.

## Controls (settled)

Ground fit exact to 0.00001. In flight all 12 writes landed on the commanded position, no offset.

| Axis | Command | Argument | k | b | Positive argument |
| --- | --- | --- | --- | --- | --- |
| Pitch | 2013 | 74 | -1 | 0 | nose **down** |
| Roll | 2014 | 71 | 1 | 0 | right bank |
| Pedals | 2015 | 266 | 1 | 0 | nose right |
| Collective | 2087 | 104 | -0.5 | 0.5 | up |

Pitch and pedals are opposite to the Mi-8's arguments. 407 to 414 do not move. The sweep covered
0.12 of stick and pedals and 0 to 0.15 of collective.

## Seats (settled)

Pilot sits **right** (0.29 m), copilot left (0.30 m), 1.55 to 1.65 m ahead of the reference point.
The lateral offset separates them.

## Slip ball (argument 20)

Follows lateral acceleration: `ball = -5.3 * nz`, r -0.97. Against sideslip +0.035 per degree, r 0.75.

## Level trim (means over 8 s, arguments)

| Speed km/h | Pitch | Roll | Pedals | Collective | Nose ° | Bank ° | Sideslip ° | Rotor rpm | Torque % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100 | 0.02 | -0.09 | 0.04 | 0.40 | -0.6 | -1.7 | 4.6 | 384.9 | 52 |
| 151 | 0.07 | -0.12 | -0.05 | 0.40 | -1.9 | -1.2 | -1.8 | 385.0 | 52 |
| 177 | 0.19 | -0.10 | 0.00 | 0.61 | -5.2 | -1.7 | -4.2 | 380.0 | 69 |

50 km/h and the hover never held for 8 s. Scattered calm moments only: about 46 km/h pedals 0.56,
collective 0.50; about 21 km/h pedals 0.53, collective 0.66, torque 78 %.

## Effect of each control, per 1.0 of argument

Nudges of 0.03 (pedals 0.04, collective 0.02). First-order fit, kept only where physical.

| Axis | 100 km/h | 150 | 180 | Damping, 1/s |
| --- | --- | --- | --- | --- |
| Roll, rad/s² | 10.4 | 10.0 | 6.2 | 4.5 / 5.0 / 3.7 |
| Pitch, rad/s² | -2.7 | not settled | not settled | 3.5 |
| Pedals | not settled | not settled | not settled | - |
| Collective, m/s² | 7.9 | 8.2 | 6.0 | 0.1 to 0.4 |

Roll is about 2.5 times the Mi-8's. Every pitch and pedal pulse moved the right way, but the aircraft
was not steady enough beforehand for a fit.

## Rotor, torque and lamps

- **The rotor did not sag.** 378 to 389 rpm in the whole air part, 71 s of it above 85 % torque, with
  the collective up to 0.90. Full collective was not tried.
- **Torque is the limit that came first:** 75 % at collective 0.65, 83 % at 0.75, 92 % at 0.85, peak
  104 %. The engine breaks after 8 to 12 s at 100 % (manual).
- Climb at collective 0.70, 150 km/h: 5 m/s and still rising after 8 s, torque 76 %, pedals about 0.
- **RLT lamp (301)** is lit below 43120 turbine rpm, which happens at low collective (below about
  0.36). It is no low-rotor warning.
- **Torque lamp (17)** is the warning to watch (user). It blinks from about 95 % torque and is steady
  from 100 %: four spells, collective 0.83 to 0.90.
- **Alarm lamp (303)** came on twice, both at 102 to 104 % torque with the turbine above 44200 rpm.

## Still to measure, flown by Petrobrain

Hover and 50 km/h trims; pitch and pedal effects from a steady start; larger and longer steps; rotor
at high collective, kept under 95 % torque.
