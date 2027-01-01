# Gazelle Mode 1 probe: investigation

DCS World video game add-on; simulated SA342 Gazelle, no real hardware.

**Role:** investigator. **Revision:** the commit holding this file. **Verdict:** probe ready; one ground start so far.
No Mode 1 mechanism or values before its data.

## What the probe settles

`aircraft-layer/dcs-export/Export.probe-sa342-mode1.lua`. Hot start on the ground flies both parts; an
air start skips every nudge and the climb, as it has no ground fit.

1. Which argument follows each axis command, sign and scale. Commands 2013 / 2014 / 2015 / 2087;
   2001 to 2003 are tried when the first three move nothing or run away. Every argument 0-600 that
   moves is fitted; the named candidates win.
2. Slip ball sign against sideslip.
3. Level trims at 150, 180, 100, 50 km/h and hover; nudges at 100, 150, 180. 180 because the manual
   gives the armed M a top speed of 180 to 200.
4. Rotor, turbine, torque and lamps, every sample; one climb with the collective raised by the probe.
5. Eye position in both seats.

PA master must be off before either part starts.

## Facts from the SA342M flight manual and module files

- Regulated speeds: rotor 387 rpm, turbine 43500; the two are mechanically bound.
- RLT lamp, argument 301: lit below 41500 turbine rpm, so about 369 rotor rpm. Candidate for the
  user's low-rpm light. The module also has a rotor rpm alarm sound.
- LIM (12) is not simulated. The alarm lamp (303) includes turbine overspeed, not low rotor rpm.
- Torque lamp (17) blinks at 95 %, steady at 100 %; the engine breaks after 8 to 12 s there.
- VNE of the M with Viviane: 280 km/h.

## Seen on the ground, 2027-01-01 (no command written yet)

- Collective is argument 104: it followed the lever, 0 fully down. 411 and 407 stood still at 1.0 and 0.5.
- 74 and 266 change slightly all the time, at -0.88 and -0.48; 71 stood at 0. Not yet tied to a control.
- Rotor 382 rpm, turbine 42700 with the collective down. RLT (301) was lit throughout, above the
  manual's 41500, so its meaning is open.
- PA master, pitch, roll and yaw read 1.

## Guards

- Climb: collective raised 0.1 per second to at most 0.7, lowered to where it was on rotor below
  361 rpm, RLT lamp, torque above 92 %, torque lamp, bank 25 deg or nose 12 deg.
- Other air stages stop below 340 rotor rpm.
- Skip / stop: gyro test switch (arg 198, under a cover); under 1.5 s skips, longer stops.

## Checks

Export Lua syntax and local-order tests pass. A throwaway simulated aircraft ran all stages with
different argument sets, both collective directions, accumulating commands, dead commands, rotor sag
and high torque. It proves the probe's logic, nothing about DCS.

## Next action

Fly it and read `Saved Games\DCS\Logs\petrobrain-probe-sa342-mode1.log`.
