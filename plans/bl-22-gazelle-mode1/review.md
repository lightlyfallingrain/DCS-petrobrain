# BL-22 stage 3: review, stage 2 (first values), before the measuring flight

DCS World video game add-on; simulated SA342, no real hardware. **Role:** reviewer. **Revision:** `525296ec2`.
**Verdict: APPROVED for the measuring flight at 100 to 150 km/h**, with `goal`, `goal --hold` and the
default `steps`. T1 and T2 are in the test tool only: fix each before the use it names.

## Required, before the named use

**T1. The Gazelle guard does not watch torque** (`body-layer/tools/flight_test.py`, `Guard._run`).
- *Before:* `move collective`, `spooldown`, or `steps` larger than the default.
- *Consequence:* a held collective replaces the law's output after the torque line
  (`debug_api.apply`), so neither line nor lamp acts. The engine breaks after 8 to 12 s at 100 %; a
  hold may last 60 s.
- *Outcome:* with `--gazelle`, trip on `tq` or `tq_lamp` (both are in the trace), below the lamp's 95 %.

**T2. A goal watch's recovery can be overwritten** (`send_goal` in `goal_held`).
- *Before:* goals under 100 km/h.
- *Consequence:* a trip while the phrases are being sent does not stop them, and then nobody watches.
  Reproduced with 35° of bank at the start: said "heading", **"speed one zero zero"**, "altitude",
  **"speed six zero"**, exit 3. He goes on to 60.
- *Outcome:* no goal phrase after a trip; the recovery speed is the last one sent.

## Checked

| Question | Result |
|---|---|
| Signs, units, tables | Agree with the findings. Recomputed from the probe log: body rates, sideslip, pedals right = nose right, ball 1.8 to 2.2e-6 per degree per (km/h)² (shipped 2.0e-6), more collective needs right pedal |
| Runs in DCS | Real `Export.lua`, all modules, commands on the wire, rough plant: the three variants take, turn 30°, climb 50 m, change speed and hand back, from 100, 130 and 150 km/h. No Lua error; works with the player's seat unknown |
| PA | Off before the first axis write, on at the hand-back; untouched if it was off |
| Mi-24P yaw numbers | Steady in the bench with a pedal effect of 35 to 400°/s² (log nudges suggest 70 to 300) |
| Limits | SA342's own, inside the Lua bounds, no fallback |
| Mi-24P, Mi-8 | Profiles identical field by field to `8a24d8d35`; limits only gain an SA342 entry |

## Before the flight

- Copy the whole `Petrobrain/` folder with `profiles/sa342.lua`. `EXPORT_SCRIPT_VERSION` is unchanged
  from `main`, so the collector cannot report an old copy; without the file every take is refused.
- First take: argument 31 must fall within 0.5 s. Slower, the take is refused and the player keeps
  the controls.

## Later

- A trip leaves about 2 s to send the recovery before the tool exits.
- Collective to pedal at 100 km/h fits nearer 0.4 than 0.30 per command.

## Limits

Pitch rests on one fit; this plant is as rough as the bench's. Flight control set and body-layer quick
checks: run by the coordinator. Full suites wait (user decision).
