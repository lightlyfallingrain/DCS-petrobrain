# Cockpit readings stand still (BL-B154 card 8)

DCS World video game add-on: the simulated Mi-24P; nothing here controls real hardware.

**Date:** 2026-12-07
**DCS version:** not verified locally. No DCS install or `dcs.log` was reachable from this Mac session; the last
version recorded in this directory is 2.9.30.28738 (`2026-11-28-mi24p-pedal-stops.md`, itself second-hand).
**Theatre:** Syria (air start off Polis, Cyprus), from the card's own note.
**Code read:** `feature/bl-b154-one-law` at `3c57486b` (snapshot, not a checkout).
**Scope:** cut short by user direction the same day (*"Let's not pay much attention to that now, this is probably
a Windows thing that Player needs to handle, not Petrovich."*). Desk analysis of the traces only; no probe run.

### Question

On card 8 flight 1 the ball, the four control positions, rotor RPM and engine RPM were bit-identical for 77 s,
9.5 s, 27 s and 2 s while heading, sideslip, speeds and heights kept moving. Did the aircraft freeze, did DCS
return stale values, or is it our code? Did the law fly on the stale values?

### Findings

- **The simulation did not freeze.** Sim time runs on through all four windows with a trace row every 0.035 s to
  0.039 s, no gap; every flight-model field changes on every row (inside the 77 s window: 2069 rows, 2069
  distinct sideslip values, height 50 m to 80 m). **evidence:** reproduced-locally (trace) **source:**
  `docs/acceptance/logs-2026-12-07/b154-card8/trace.jsonl` (git-ignored, repo root).
- **Every frozen field is a cockpit device argument; every moving field is a flight-model call.** Frozen:
  `GetDevice(0):get_argument_value` of the slip ball arg (`SLIP_BALL_ARGS.pilot`), 1100 to 1103 (control
  positions; `ck_*`, `cf_*` and `ol_xc` derive from them), 40, 41, 838, 839 (engine RPM; `eng` derives), 42, 845
  (rotor RPM; `rpm` derives). Moving: `LoGetSelfData`, `LoGetADIPitchBankYaw`, `LoGetAngularVelocity`,
  `LoGetVectorVelocity`, `LoGetAccelerationUnits`, `LoGetAngleOfAttack`, `LoGetAngleOfSideSlip`,
  `LoGetIndicatedAirSpeed`, `LoGetTrueAirSpeed`, `LoGetAltitudeAboveGroundLevel`. The split is exact: no
  argument-sourced field moved, no `LoGet*` field stood still. **evidence:** reproduced-locally (code read plus
  trace) **source:** `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, the raw-read function (about
  lines 4860 to 4965), `read_axis`, `read_rotor_rpm_pct`, `read_engine_rpm_pct`.
- **It is not our code.** Each of those arguments is read with its own fresh call every frame; there is no cache,
  guard or decimation between the call and the trace line. Eleven independent reads stopping on the same frame
  and resuming on the same frame cannot come from one of our paths. The ball's trace value stops about 0.2 s
  after the others only because it is a ring mean (`est_ring_update_mean`), which is what a constant input to a
  short mean looks like. **evidence:** reproduced-locally (code read) and inferred (the "cannot" step).
- **Not trace-only: the law read the stale values.** While `ck_*` stood still the law's commands kept moving
  (77 s window: `out_pedals` 0.05 to 0.18, `out_collective` −0.15 to 0.19, about 2060 distinct values each) and
  the aircraft followed them, so the real controls moved and only the readback stood. In the 9.5 s and 27 s
  windows the pedals ran 0.32 → 0.53 and 0.21 → 0.40 against a ball standing at 0.125 and 0.052, sideslip went
  +8.6° → −3.1° and +4.7° → −9.1°, heading 176° → 191° and 180° → 198°. This confirms the plan's section 1.20
  (2a) table. The rotor and engine RPM lines read values up to 77 s old. **evidence:** reproduced-locally (trace).
- **The frame rate changes at the window edges, which says DCS's drawing changed, not only the readings.** Frame
  time outside the windows: median 0.007 s to 0.008 s, 5 frames per trace row. Inside all four: median 0.006 s
  (0.005 s common), 6 to 7 frames per row, and unusually even. A single long frame marks an edge (0.096 s
  entering at t 204.46 s; 0.033 s leaving at t 1122.19 s) and several 0.016 s to 0.020 s frames follow each
  return. So in the windows DCS was drawing something lighter than the cockpit, or not drawing it.
  **evidence:** reproduced-locally (trace fields `fdt`, `nfr`).
- **Leading explanation: the cockpit was not being drawn, so its arguments were not updated** (the DCS window
  covered, out of focus or minimised, the Windows screen saver, or the F10 map), while the flight model ran on.
  The user's own later word: *"might be a windows thing. Screen saver. Be looking at another window."*
  **evidence:** inferred, **not verified**; that cockpit arguments update only while the cockpit is drawn is
  recalled community lore, not something this project has measured.
- **What the timing does and does not fit** (inferred): the 77 s window starts 204 s into the mission with
  nobody touching the Windows keyboard or mouse (the main loop flies, the user talks to it elsewhere), which a
  short screen-saver timeout would fit. The other three (9.5 s, back 22 s, 27 s, back 40 s, 2 s) are too close
  together for a screen-saver timeout and look like someone switching view or window on purpose in the minute
  before *"turn west"* (command sent at t 1136.7 s). No window precedes *"coast coming up, turn east"*
  (t about 1400 s). Two different triggers with the same effect is consistent with one mechanism (cockpit not
  drawn).
- **It happened on this one flight only, and five times, not four.** The test below finds no window in cards 1
  to 7, the 2026-12-05 values flight, Stage 0 flight 2 (2026-12-04) or card 8 flight 2 (ten traces, about
  4.6 h of flying), and five in card 8 flight 1. The fifth is 1214.64 to 1216.02 s (1.4 s), which the plan's
  section 1.20 (2a) lists as the one honest standstill "but once": it carries the same frame-time signature
  (median 0.006 s, 7 frames per row) and is a fifth window. So the plan's "no control reading stood still
  0.25 s outside the windows" is true without exception. **evidence:** reproduced-locally (traces).

### Reproducible Test

A window is a run of trace rows where `a1100`, `a1101`, `a1102`, `a1103`, `eng40`, `eng41` and `rot42` all equal
the previous row's values for 0.5 s or more. Inside it, compare `fdt`/`nfr` with the 10 s either side, and count
distinct values of `out_pedals`, `out_collective`, `aoss`, `psi`. A single field standing still alone is not a
window (the player's untouched collective before the take, or a governed rotor, do that honestly). On flight 1
this gives exactly: 204.46 to 281.24 s, 1063.46 to 1073.20 s, 1094.92 to 1122.14 s, 1162.29 to 1164.48 s,
1214.64 to 1216.02 s. The scripts used were scratch files and are not kept; the paragraph above is the whole
method.

### Possible Approaches

For the Architect; nothing decided here.

- **D10-6's detector is sound against this evidence.** All five of its inputs stop on the same frame, and
  outside the windows no such joint standstill of 0.25 s or more occurs with the law flying, so a 0.3 s
  threshold separates the two cleanly on this flight.
- **A cheaper independent sign exists:** the frame time drops and evens out in every window. It is a hint, not a
  detector (it depends on the user's machine).
- **A flight-model source would remove the exposure for RPM** if one exists (`LoGetEngineInfo` and
  `LoGetMechInfo` are not called anywhere in the export today, and `2026-10-26-bl16-flight-control-desk-recon.md`
  lists only three `LoGet*` shapes as confirmed live). Unverified whether they return anything for the Mi-24P.
- **By the user's direction this is the player's to handle** (keep DCS in front, screen saver off), so the
  minimum is that Petrovich does not act on a reading that stands still; how far to go beyond that is the
  Architect's and the user's call. The pedals already move off the ball under D10-5.

### Unresolved

- Which condition stops the arguments (window covered or unfocused, minimised, screen saver, F10 map, outside
  view) and whether all of them do. Not settled by any trace.
- Probe, if ever wanted (two lines): level flight with the law on, then one at a time for 20 s each, saying
  which on the voice channel: F10 map, an outside view, click another window, let the screen saver start.
  Read the trace with the test above; DCS version from `dcs.log`'s header goes in the result.
