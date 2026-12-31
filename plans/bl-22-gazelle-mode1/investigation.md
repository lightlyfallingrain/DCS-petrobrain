# Gazelle Mode 1 probe: investigation

DCS World video game add-on; simulated SA342 Gazelle, no real hardware.

**Role:** investigator. **Revision:** probe only, nothing flown yet (step 1 of probe -> mechanism ->
values -> flights). **Verdict:** probe ready.

## What the probe settles

`aircraft-layer/dcs-export/Export.probe-sa342-mode1.lua`, same shape as
`Export.probe-mi8-mode1.lua` (BL-21). Two parts, ground then air, hot-start-in-one-mission or
air-start-only.

1. **Which argument follows each axis command (2013/2014/2015/2087).** The ground sweep fits the
   named candidates (gauge args 74/71/266/104, commented out; per-seat 412/413/414/411 pilot,
   408/409/410/407 copilot) and separately takes a wide diff scan of every argument 0-600
   before/after, logging any that moved (`WIDESCAN` lines) -- not only the candidates. An axis with
   no confirmed argument is skipped in the air part, not nudged blind.
2. **Slip ball sign**, logged every sample (arg 20 plus `LoGetAngleOfSideSlip`); `SLIP_BALL` asks
   for sideslip each way before any nudge.
3. **Rotor/turbine/torque, raw and converted** through the piecewise tables in
   `aircraft-layer/research/2026-12-30-bl22-gazelle-gauge-table.md`, every sample throughout.
4. **Air part, PA off.** `SETUP` refuses to proceed while `PA_MASTER_PTR` (arg 31) reads on; PA
   args 31-35, TRIM 60 and the fault lamp (arg 8) log every sample. Nudges at 100/150/200 km/h,
   level trims hover/50/100/150/200 km/h, one climb.
5. **Camera/eye, both seats** (`SEAT_LEFT`/`SEAT_RIGHT`): the lateral offset the Mi-8's
   forward-offset test could not separate.

## Decisions

- **Control:** the Gazelle has no stick-trigger argument (AC-9 found none moved across 0-1215).
  Chosen instead: the SA342 Gyro Test Switch, device 7 AUTOPILOT panel, cmd 3015, arg 198
  (`switch-reference.md`) -- a latching 0/1 tumbler with no flight effect. It does not spring back,
  so skip/stop is timed: click ON then OFF within 1.5 s to skip, leave ON past 1.5 s to stop. Every
  write ends itself on finish, stop, error, skip and guard.
- **Owner's flight knowledge (2026-12-31):** the Gazelle is lighter and faster-responding than the
  Mi-8/Mi-24P and a bit underpowered -- rotor rpm sags easily under high collective, recovers
  quickly once it comes back down, and there is a low-rotor-rpm warning lamp. Folded in: nudges
  smaller/shorter than the Mi-8's (0.03-0.04 vs 0.05, pulses 0.6-1.2 s vs 1-3 s), guards tighter
  (bank 25 deg, nose 12 deg, vs 6 m/s vs the Mi-8's 25/15/8), sampling at 50/s (was 25/s) to see the
  onset of a sag, and a `CLIMB` step that writes the collective itself toward argument 0.7 and lowers
  it back the instant rotor rpm drops below 262 or the candidate lamp (below) lights, logging the
  time to recover.
- **Low-rotor-rpm lamp: not confirmed.** No DCS install was reachable this session
  (`DCS_INSTALL_PATH` unset) to grep the live module. Best match from the already-read gauge table:
  `TA_LIM` (arg 12, alarm-panel "limiter" lamp) -- logged every sample as `rotor_lamp_candidate`,
  separate from the torque limit lamp (`Voyant_Torque`, arg 17). Inference from a name and a prior
  static-read note, not a sourced claim; the flight log is the check. If it never lights while the
  rotor visibly sags, say so rather than assume it is this lamp.
- **The rotor floor (262 rpm)** is the one non-round point in the calibration table
  (`2026-12-30-bl22-gazelle-gauge-table.md`), taken cautiously as this probe's own stop/back-off
  threshold, not a confirmed module limit or a Mode 1 design value.
- Mode 1 mechanism/values are out of scope here (next step after this probe).

## Checks run

- `pytest aircraft-layer/tests/test_dcs_export_lua_syntax.py test_dcs_export_lua_local_order.py`:
  218 passed.
- `luac -p`: no syntax errors.
- `dry_run.py`: reaches the first ground-sweep message cleanly, then stops with "no flight data" --
  the stub has no `Lo*` telemetry, the same limitation the already-merged Mi-8 probe hits at the same
  point (checked side by side); it proves message wording and timing up to that point, nothing about
  DCS itself. Separately confirmed the skip/stop switch timing (holding arg 198 triggers "stopped" at
  ~1.5 s as designed).

## Run instructions

1. Copy `aircraft-layer/dcs-export/Export.probe-sa342-mode1.lua` to
   `Saved Games\DCS\Scripts\Export.lua`, and `aircraft-layer/dcs-export/petrobrain-probe-messages-hook.lua`
   to `Saved Games\DCS\Scripts\Hooks\` if not already there.
2. Restart the mission (or DCS, if the hook wasn't already deployed).
3. SA342M, hot start on the ground (flies both parts) -- or an air start, straight and level, PA
   master/pitch/roll/yaw OFF, for the air part only.
4. Follow the on-screen messages. Click the SA342 Gyro Test Switch (device 7, AUTOPILOT panel) ON
   then OFF within 1.5 s to skip a step that's going wrong; leave it ON over 1.5 s to stop the probe
   and get the controls back. Wait for "finished, you can quit".
5. Send back `Saved Games\DCS\Logs\petrobrain-probe-sa342-mode1.log`.
6. Afterwards, copy the repository's `aircraft-layer/dcs-export/Export.lua` back over
   `Saved Games\DCS\Scripts\Export.lua` so Petrovich works again.

## Next action

Fly it; then mechanism (BL-22 stage 3, `flight_profile.lua`/`mode1_axes` entry) from whatever the
log settles, per `plans/bl-22-gazelle-mode1/notes.md`'s order.
